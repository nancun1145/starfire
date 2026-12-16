#!/usr/bin/env python3
"""
M6b Step 0: Pack upstream E7 Role 2 dual-camera assets (role2_work + role2_lookback,
60 frames each x 3 layers: rgba + rg16_id + deck_t3_alpha = 360 PNGs) into lossless
M3PK v1 frame-window chunks under exp_harbor_m6b/packs_e7/.

Format (`M3PK` v1, 100% identical to M3b):
  [0..4]   ASCII magic "M3PK"
  [4..8]   uint32 little-endian header_len
  [8..8+H] UTF-8 JSON directory: {"schema", "pack_id", "cam", "frames", "entries": [{"rel","offset","bytes","sha256"}]}
  [8+H..]  Raw UNMODIFIED E7 PNG bytes concatenated back-to-back (zero re-encoding, strict 0 LSB!).

Also verifies all 360 entries round-trip byte-for-byte identical to exp_harbor_e7/layers/.
Outputs:
  - exp_harbor_m6b/packs_e7/role2_{work,lookback}_g0{0..3}_f*.m3pack (8 chunks)
  - exp_harbor_m6b/replay/m6b_pack_e7_index.js
  - exp_harbor_m6b/qa/m6b_pack_e7_manifest.json
"""
from __future__ import annotations

import hashlib
import json
import struct
import time
from datetime import datetime, timezone
from pathlib import Path

GOP_SIZE = 15
N_FRAMES = 60


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_m3pack(pack_path: Path, pack_id: str, cam: str, frames: list[int], rel_list: list[str], e7_layers_dir: Path) -> dict:
    payloads = []
    entries = []
    cursor = 0
    for rel in rel_list:
        raw = (e7_layers_dir / rel).read_bytes()
        entries.append({
            "rel": rel,
            "offset": cursor,
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
        })
        payloads.append(raw)
        cursor += len(raw)

    hdr_obj = {
        "schema": "starfire.m3pack.v1",
        "pack_id": pack_id,
        "cam": cam,
        "frames": frames,
        "entry_count": len(entries),
        "payload_bytes": cursor,
        "entries": entries,
    }
    hdr_bytes = json.dumps(hdr_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    pack_path.parent.mkdir(parents=True, exist_ok=True)
    with pack_path.open("wb") as f:
        f.write(b"M3PK")
        f.write(struct.pack("<I", len(hdr_bytes)))
        f.write(hdr_bytes)
        for p in payloads:
            f.write(p)

    full_bytes = pack_path.read_bytes()
    return {
        "pack_id": pack_id,
        "file": pack_path.name,
        "cam": cam,
        "frames": frames,
        "entry_count": len(entries),
        "header_bytes": 8 + len(hdr_bytes),
        "payload_bytes": cursor,
        "total_bytes": len(full_bytes),
        "sha256": sha256_bytes(full_bytes),
        "rels": rel_list,
    }


def verify_m3pack_roundtrip(pack_path: Path, e7_layers_dir: Path) -> int:
    raw = pack_path.read_bytes()
    assert raw[:4] == b"M3PK", f"Bad magic in {pack_path.name}"
    hdr_len = struct.unpack("<I", raw[4:8])[0]
    hdr = json.loads(raw[8:8 + hdr_len].decode("utf-8"))
    payload = raw[8 + hdr_len:]
    checked = 0
    for e in hdr["entries"]:
        sliced = payload[e["offset"]:e["offset"] + e["bytes"]]
        orig = (e7_layers_dir / e["rel"]).read_bytes()
        assert sliced == orig, f"Byte mismatch for {e['rel']} in {pack_path.name}"
        assert sha256_bytes(sliced) == e["sha256"], f"SHA mismatch for {e['rel']}"
        checked += 1
    return checked


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    e7_layers_dir = repo_root / "exp_harbor_e7" / "layers"
    m6b_root = repo_root / "exp_harbor_m6b"
    pack_dir = m6b_root / "packs_e7"
    qa_dir = m6b_root / "qa"
    replay_dir = m6b_root / "replay"
    pack_dir.mkdir(parents=True, exist_ok=True)
    qa_dir.mkdir(parents=True, exist_ok=True)
    replay_dir.mkdir(parents=True, exist_ok=True)

    assert (e7_layers_dir / "role2_work").is_dir() and (e7_layers_dir / "role2_lookback").is_dir(), (
        "Missing upstream exp_harbor_e7/layers/{role2_work,role2_lookback}. Recover E7 via git archive first."
    )

    packs = []
    rel_to_pack: dict[str, str] = {}
    frame_to_pack: dict[str, dict[str, str]] = {"Cam_E0_Work": {}, "Cam_M1_Lookback": {}}
    verified_entries = 0

    for cam, sub_dir in [("Cam_E0_Work", "role2_work"), ("Cam_M1_Lookback", "role2_lookback")]:
        for g_idx, start in enumerate(range(0, N_FRAMES, GOP_SIZE)):
            frames = list(range(start, min(N_FRAMES, start + GOP_SIZE)))
            f_lo, f_hi = frames[0], frames[-1]
            rels = []
            for f in frames:
                rels.append(f"{sub_dir}/rgba/f{f:03d}.png")
                rels.append(f"{sub_dir}/rg16_id/f{f:03d}.png")
                rels.append(f"{sub_dir}/deck_t3_alpha/f{f:03d}.png")
            pid = f"{sub_dir}_g{g_idx:02d}_f{f_lo:03d}_{f_hi:03d}"
            pp = pack_dir / f"{pid}.m3pack"
            pm = write_m3pack(pp, pid, cam, frames, rels, e7_layers_dir)
            verified_entries += verify_m3pack_roundtrip(pp, e7_layers_dir)
            packs.append(pm)
            for f in frames:
                frame_to_pack[cam][str(f)] = pid
            for r in rels:
                rel_to_pack[r] = pid

    assert verified_entries == 360, f"Expected 360 verified entries, got {verified_entries}"
    tot_bytes = sum(p["total_bytes"] for p in packs)
    tot_hdr = sum(p["header_bytes"] for p in packs)
    tot_payload = sum(p["payload_bytes"] for p in packs)

    pack_index = {
        "schema": "starfire.m6b_pack_e7_index.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 3),
        "source_commit": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
        "gop_size_frames": GOP_SIZE,
        "lossless_raw_png_concat": True,
        "verified_byte_identical_entries": verified_entries,
        "pack_count": len(packs),
        "total_pack_bytes": tot_bytes,
        "total_pack_mib": round(tot_bytes / 1048576.0, 3),
        "total_header_overhead_bytes": tot_hdr,
        "total_payload_bytes": tot_payload,
        "frame_to_pack": frame_to_pack,
        "rel_to_pack": rel_to_pack,
        "packs": {
            p["pack_id"]: {
                "file": p["file"],
                "cam": p["cam"],
                "frames": p["frames"],
                "entry_count": p["entry_count"],
                "total_bytes": p["total_bytes"],
                "header_bytes": p["header_bytes"],
                "payload_bytes": p["payload_bytes"],
                "sha256": p["sha256"],
            }
            for p in packs
        },
    }

    (qa_dir / "m6b_pack_e7_manifest.json").write_text(json.dumps(pack_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (replay_dir / "m6b_pack_e7_index.js").write_text(
        "window.__M6B_PACK_E7_INDEX__ = " + json.dumps(pack_index, separators=(",", ":"), ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    print(json.dumps({
        "status": "OK",
        "verified_entries": verified_entries,
        "pack_count": len(packs),
        "total_payload_bytes": tot_payload,
        "total_header_overhead_bytes": tot_hdr,
        "total_pack_bytes": tot_bytes,
        "overhead_pct": round(100.0 * tot_hdr / tot_payload, 2),
        "packs": [{"id": p["pack_id"], "entries": p["entry_count"], "bytes": p["total_bytes"]} for p in packs],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
