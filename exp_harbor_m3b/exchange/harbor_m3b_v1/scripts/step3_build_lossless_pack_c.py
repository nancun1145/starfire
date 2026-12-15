#!/usr/bin/env python3
"""
M3b Step 3: Build Lossless Random-Access Small-Pack (Variant C — `.m3pack`)
grouped by camera and short time windows (static pack + 16-frame GOP chunks + stills pack).

Format (`M3PK` v1):
  [0..4]   ASCII magic "M3PK"
  [4..8]   uint32 little-endian header_len
  [8..8+H] UTF-8 JSON directory: {"pack_id", "cam", "frames", "entries": [{"rel", "offset", "bytes", "sha256"}, ...]}
  [8+H..]  Raw UNMODIFIED M3 PNG bytes concatenated back-to-back (0 re-encoding, 100% exact RG16/Depth/ID/Alpha!).

Every entry can be randomly sliced in O(1) directly from the fetched chunk (or via HTTP Range)
with zero decompression overhead and automatic per-file fallback to loose M3 PNGs if a pack fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import time
from datetime import datetime, timezone
from pathlib import Path

GOP_SIZE = 16
LOADING_105 = list(range(60, 165))
STILLS_4 = [0, 30, 204, 239]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_m3pack(pack_path: Path, pack_id: str, cam: str, frames: list[int], rel_list: list[str], runtime_dir: Path) -> dict:
    # Deduplicate rels inside this chunk while preserving order
    unique_rels = []
    seen = set()
    for r in rel_list:
        if r not in seen:
            seen.add(r)
            unique_rels.append(r)

    payloads = []
    entries = []
    cursor = 0
    for rel in unique_rels:
        raw = (runtime_dir / rel).read_bytes()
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
        "rels": unique_rels,
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m3-dir", type=Path, required=True)
    ap.add_argument("--m3b-dir", type=Path, required=True)
    ap.add_argument("--pack-out-dir", type=Path, required=True)
    args = ap.parse_args()

    m3_dir = args.m3_dir.resolve()
    m3b_dir = args.m3b_dir.resolve()
    pack_dir = args.pack_out_dir.resolve()
    runtime_dir = m3_dir / "layers" / "runtime"

    idx = json.loads((m3b_dir / "data" / "m3b_asset_index.json").read_text(encoding="utf-8"))

    packs = []
    rel_to_pack: dict[str, str] = {}
    frame_to_pack: dict[str, dict[str, str]] = {"Cam_E0_Work": {}, "Cam_M1_Lookback": {}}
    static_pack_by_cam: dict[str, str] = {}

    for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
        short = "work" if cam == "Cam_E0_Work" else "lookback"
        st_cfg = idx["staticInputs"][cam]
        # 1. Static + pinned reusable end-poses (ship f092, crate f136) in ONE small static+shared pack!
        st_rels = [st_cfg["plate"], st_cfg["staticRg16"], st_cfg["receiverDeck"], st_cfg["staticShadowMask"], st_cfg["waterMask"]]
        # Also include pinned end-poses (ship f092 & crate f136) in static_shared pack so every GOP >= f092 reuses them with 0 duplication!
        f164_refs = idx["frames"]["164"]["assets"][cam]
        pinned_rels = [f164_refs["ship_rgba"], f164_refs["ship_rg16"], f164_refs["crate_rgba"], f164_refs["crate_rg16"]]
        st_pack_id = f"{short}_static_shared"
        st_meta = write_m3pack(pack_dir / f"{st_pack_id}.m3pack", st_pack_id, cam, [], st_rels + pinned_rels, runtime_dir)
        packs.append(st_meta)
        static_pack_by_cam[cam] = st_pack_id
        for r in st_meta["rels"]:
            rel_to_pack[r] = st_pack_id

        # 2. Continuous 105f grouped into short 16-frame GOP chunks (excluding already-shared pinned end-poses!)
        pinned_set = set(st_meta["rels"])
        for g_idx, start in enumerate(range(0, len(LOADING_105), GOP_SIZE)):
            chunk_frames = LOADING_105[start:start + GOP_SIZE]
            f_lo, f_hi = chunk_frames[0], chunk_frames[-1]
            chunk_rels = []
            for f in chunk_frames:
                refs = idx["frames"][str(f)]["assets"][cam]
                for r in refs.values():
                    if r not in pinned_set:
                        chunk_rels.append(r)
            pid = f"{short}_g{g_idx:02d}_f{f_lo:03d}_{f_hi:03d}"
            pm = write_m3pack(pack_dir / f"{pid}.m3pack", pid, cam, chunk_frames, chunk_rels, runtime_dir)
            packs.append(pm)
            for f in chunk_frames:
                frame_to_pack[cam][str(f)] = pid
            for r in pm["rels"]:
                if r not in rel_to_pack:
                    rel_to_pack[r] = pid

        # 3. Off-segment 4 stills pack (f000, f030, f204, f239)
        still_rels = []
        for f in STILLS_4:
            refs = idx["frames"][str(f)]["assets"][cam]
            for r in refs.values():
                if r not in pinned_set:
                    still_rels.append(r)
        spid = f"{short}_stills"
        sm = write_m3pack(pack_dir / f"{spid}.m3pack", spid, cam, STILLS_4, still_rels, runtime_dir)
        packs.append(sm)
        for f in STILLS_4:
            frame_to_pack[cam][str(f)] = spid
        for r in sm["rels"]:
            if r not in rel_to_pack:
                rel_to_pack[r] = spid

    tot_bytes = sum(p["total_bytes"] for p in packs)
    tot_hdr = sum(p["header_bytes"] for p in packs)
    tot_payload = sum(p["payload_bytes"] for p in packs)

    pack_index = {
        "schema": "starfire.m3b_pack_c_index.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "gop_size_frames": GOP_SIZE,
        "lossless_raw_png_concat": True,
        "pack_count": len(packs),
        "total_pack_bytes": tot_bytes,
        "total_pack_mib": round(tot_bytes / 1048576.0, 3),
        "total_header_overhead_bytes": tot_hdr,
        "total_payload_bytes": tot_payload,
        "static_pack_by_cam": static_pack_by_cam,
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
                "sha256": p["sha256"],
            }
            for p in packs
        },
    }

    (m3b_dir / "data" / "m3b_pack_c_index.json").write_text(json.dumps(pack_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (m3b_dir / "replay" / "m3b_pack_c_index.js").write_text(
        "window.__M3B_PACK_C_INDEX__ = " + json.dumps(pack_index, separators=(",", ":"), ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    print(json.dumps({
        "status": "OK",
        "elapsed_s": pack_index["elapsed_s"],
        "pack_count": pack_index["pack_count"],
        "total_pack_mib": pack_index["total_pack_mib"],
        "header_overhead_kb": round(tot_hdr / 1024.0, 2),
        "packs_summary": [
            {"id": p["pack_id"], "entries": p["entry_count"], "mib": round(p["total_bytes"] / 1048576.0, 2)}
            for p in packs
        ],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
