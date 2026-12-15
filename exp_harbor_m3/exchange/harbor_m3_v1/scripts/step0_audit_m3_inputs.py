#!/usr/bin/env python3
"""
exp_harbor_m3 / scripts / step0_audit_m3_inputs.py
Verifies all 5 read-only upstream fixed-commit inputs (M2, M1b, M1, E6, plate_v1),
reads real PNG/EXR file headers for M1b & M1 static channel sets, verifies both
cameras' intrinsics/extrinsics, and records SHA-256 checksums for provenance.
"""
import argparse
import hashlib
import json
import struct
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

PNG_COLORTYPE_NAMES = {0: "Grayscale(L)", 2: "RGB", 3: "Indexed", 4: "GrayscaleAlpha", 6: "RGBA"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_real_header(p: Path) -> dict:
    b = p.read_bytes()
    info = {"file": p.name, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        w, h, bd, ct = struct.unpack(">IIBB", b[16:26])
        im = Image.open(p)
        arr = np.asarray(im)
        uniq = np.unique(arr)
        info.update({
            "format": "PNG",
            "width": w,
            "height": h,
            "bit_depth": bd,
            "color_type_code": ct,
            "color_type": PNG_COLORTYPE_NAMES.get(ct, str(ct)),
            "pil_mode": im.mode,
            "shape": list(arr.shape),
            "dtype": str(arr.dtype),
            "min": int(arr.min()),
            "max": int(arr.max()),
            "unique_count": int(len(uniq)),
            "unique_sample": [int(x) for x in uniq[:12]],
        })
    elif b[:4] == b"\x76\x2f\x31\x01":
        # Parse minimal OpenEXR header attributes (null-terminated attr name, type, int32 size, value)
        pos = 8
        attrs = {}
        while pos < min(len(b), 4096):
            end_name = b.find(b"\x00", pos)
            if end_name <= pos:
                break
            name = b[pos:end_name].decode("ascii", errors="replace")
            pos = end_name + 1
            end_type = b.find(b"\x00", pos)
            atype = b[pos:end_type].decode("ascii", errors="replace")
            pos = end_type + 1
            asize = struct.unpack("<i", b[pos:pos + 4])[0]
            pos += 4
            aval = b[pos:pos + asize]
            pos += asize
            if name == "dataWindow" and asize == 16:
                x0, y0, x1, y1 = struct.unpack("<iiii", aval)
                attrs["dataWindow"] = [x0, y0, x1, y1]
                attrs["resolution"] = [x1 - x0 + 1, y1 - y0 + 1]
            elif name == "channels":
                chs = []
                cp = 0
                while cp < len(aval) - 1:
                    ce = aval.find(b"\x00", cp)
                    if ce <= cp:
                        break
                    cname = aval[cp:ce].decode("ascii", errors="replace")
                    ptype = struct.unpack("<i", aval[ce + 1:ce + 5])[0]
                    chs.append({"name": cname, "pixel_type": {0: "UINT", 1: "HALF", 2: "FLOAT"}.get(ptype, str(ptype))})
                    cp = ce + 17
                attrs["channels"] = chs
            elif name == "compression" and asize == 1:
                attrs["compression_code"] = aval[0]
        info.update({"format": "OpenEXR", "magic_hex": b[:4].hex(), "exr_header": attrs})
    else:
        info.update({"format": "OTHER", "magic_hex": b[:8].hex()})
    return info


def verify_freeze(v1_dir: Path, freeze_p: Path) -> dict:
    fd = json.loads(freeze_p.read_text(encoding="utf-8"))
    files = fd["files"]
    items = (
        [(k, v["sha256"], v["bytes"]) for k, v in files.items()]
        if isinstance(files, dict)
        else [(e["path"], e["sha256"], e["bytes"]) for e in files]
    )
    ok = 0
    mismatches = []
    for rel, exp_sha, exp_bytes in items:
        fp = v1_dir / rel
        if not fp.exists() or fp.stat().st_size != exp_bytes or sha256_file(fp) != exp_sha:
            mismatches.append(rel)
        else:
            ok += 1
    return {
        "freeze_sha256": sha256_file(freeze_p),
        "verified_files": ok,
        "total_files": len(items),
        "mismatches": mismatches,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m2-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--plate-v1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    m2_dir = args.m2_dir.resolve()
    m1b_dir = args.m1b_dir.resolve()
    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    plate_v1 = args.plate_v1_dir.resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "qa").mkdir(parents=True, exist_ok=True)

    m2_v1 = m2_dir / "exchange/dual_motion_m2_v1"
    m1b_v1 = m1b_dir / "exchange/work_bridge_m1b_v1"
    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    e6_v1 = e6_dir / "exchange/motion_e6_v1"

    checks = {
        "m2": verify_freeze(m2_v1, m2_v1 / "freeze.json"),
        "m1b": verify_freeze(m1b_v1, m1b_v1 / "freeze.json"),
        "m1": verify_freeze(m1_v1, m1_v1 / "freeze.json"),
        "e6": verify_freeze(e6_v1, e6_v1 / "freeze.json"),
    }
    for k, v in checks.items():
        assert not v["mismatches"], f"{k} freeze mismatch: {v['mismatches']}"

    # Inspect real file headers for M1b static set, plate_v1 receiver_deck & fallback plate, and M1 lookback static set
    m1b_static_headers = {}
    for name in [
        "work_bridge_plate.png",
        "orig_plate.png",
        "static_rg16_id.png",
        "id.png",
        "depth_m.exr",
        "static_shadow_mask.png",
        "water.png",
        "e0_bridge_painted_stone_mask.png",
    ]:
        m1b_static_headers[name] = inspect_real_header(m1b_v1 / "static" / name)

    plate_v1_headers = {
        "plate.png": inspect_real_header(plate_v1 / "plate.png"),
        "water.png": inspect_real_header(plate_v1 / "water.png"),
        "receiver_deck.png": inspect_real_header(plate_v1 / "receiver_deck.png"),
        "static_shadow_mask.png": inspect_real_header(plate_v1 / "occlusion/static_shadow_mask.png"),
    }
    assert m1b_static_headers["orig_plate.png"]["sha256"] == plate_v1_headers["plate.png"]["sha256"]

    m1_lookback_headers = {}
    for name in ["m1_plate.png", "static_rg16_id.png", "id.png", "depth_m.exr", "static_shadow_mask.png", "water.png", "receiver_deck.png"]:
        m1_lookback_headers[name] = inspect_real_header(m1_v1 / "m1_static" / name)

    # Verify M1b cameras vs M2 & plate_v1 cameras
    cam_e0_m1b = json.loads((m1b_v1 / "meta/camera_e0_work.json").read_text(encoding="utf-8"))
    cam_e0_p1 = json.loads((plate_v1 / "camera.json").read_text(encoding="utf-8"))
    cam_lb_m1b = json.loads((m1b_v1 / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))
    cam_lb_m2 = json.loads((m2_v1 / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))
    m1b_compat = json.loads((m1b_v1 / "meta/m1b_e6_compat_audit.json").read_text(encoding="utf-8"))

    # Verify water.png pier cutout vs painted stone mask (0 px overlap!) and receiver_deck & ~static_shadow_mask parity
    m1b_water = np.asarray(Image.open(m1b_v1 / "static/water.png").convert("L")) > 127
    p1_water = np.asarray(Image.open(plate_v1 / "water.png").convert("L")) > 127
    stone_m = np.asarray(Image.open(m1b_v1 / "static/e0_bridge_painted_stone_mask.png").convert("L")) > 127
    deck_m = np.asarray(Image.open(plate_v1 / "receiver_deck.png").convert("L")) > 127
    m1b_shd = np.asarray(Image.open(m1b_v1 / "static/static_shadow_mask.png").convert("L")) > 127
    p1_shd = np.asarray(Image.open(plate_v1 / "occlusion/static_shadow_mask.png").convert("L")) > 127

    water_pier_overlap_m1b = int(np.sum(m1b_water & stone_m))
    water_pier_overlap_legacy = int(np.sum(p1_water & stone_m))
    deck_allowed_diff_px = int(np.sum((deck_m & (~m1b_shd)) != (deck_m & (~p1_shd))))
    assert water_pier_overlap_m1b == 0
    assert deck_allowed_diff_px == 0

    # Check static_rg16_id B-channel IDs inside M1b static_rg16_id.png
    rg16_m1b = np.asarray(Image.open(m1b_v1 / "static/static_rg16_id.png").convert("RGBA"))
    rg16_b_ids = sorted(int(x) for x in np.unique(rg16_m1b[..., 2]))

    # Check Cam_E0_Work matrix parity M1b vs plate_v1
    def mat_diff(a, b):
        return max(abs(a[r][c] - b[r][c]) for r in range(len(a)) for c in range(len(a[0])))

    cam_e0_loc_diff = max(abs(cam_e0_m1b["cam_loc"][i] - cam_e0_p1["cam_loc"][i]) for i in range(3))
    cam_lb_exact_match = (cam_lb_m1b == cam_lb_m2)

    report = {
        "schema": "starfire_m3_input_and_header_audit_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "upstream_fixed_commits": {
            "exp_harbor_m2": {"commit": "557fe282e9ff2b288d44a83672796771fbd82d71", "freeze": checks["m2"]},
            "exp_harbor_m1b": {"commit": "58be51168c2d30f4ef295117f5536641922d4895", "freeze": checks["m1b"]},
            "exp_harbor_m1": {"commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431", "freeze": checks["m1"]},
            "exp_harbor_e6": {"commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1", "freeze": checks["e6"]},
            "exp_harbor_work_art": {
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "plate_png_sha256": plate_v1_headers["plate.png"]["sha256"],
                "camera_json_sha256": sha256_file(plate_v1 / "camera.json"),
            },
        },
        "camera_parity": {
            "Cam_E0_Work_m1b": {
                "resolution": cam_e0_m1b["resolution"],
                "lens_mm": cam_e0_m1b["lens_mm"],
                "cam_loc": cam_e0_m1b["cam_loc"],
                "max_loc_diff_vs_plate_v1_m": round(cam_e0_loc_diff, 8),
                "focal_px_m1b": cam_e0_m1b["focal_px"],
                "focal_px_plate_v1": cam_e0_p1["focal_px"],
            },
            "Cam_M1_Lookback_m1b_vs_m2": {
                "exact_json_equal": cam_lb_exact_match,
                "cam_loc": cam_lb_m1b["cam_loc"],
                "lens_mm": cam_lb_m1b["lens_mm"],
                "yaw_deg": cam_lb_m1b["yaw_deg"],
                "pitch_down_deg": cam_lb_m1b["pitch_down_deg"],
            },
        },
        "m1b_channel_sanity": {
            "water_vs_painted_stone_overlap_m1b_px": water_pier_overlap_m1b,
            "water_vs_painted_stone_overlap_legacy_plate_v1_px": water_pier_overlap_legacy,
            "deck_allowed_diff_vs_legacy_px": deck_allowed_diff_px,
            "static_rg16_b_channel_unique_ids": rg16_b_ids,
            "m1b_compat_240f_max_alpha_overlap_with_stone_px": {
                "worker": m1b_compat["full_240f_bounds_audit"]["max_worker_alpha_overlap_with_painted_stone_px"],
                "crate": m1b_compat["full_240f_bounds_audit"]["max_crate_alpha_overlap_with_painted_stone_px"],
                "ship": m1b_compat["full_240f_bounds_audit"]["max_ship_alpha_overlap_with_painted_stone_px"],
            },
            "m1b_available_lossless_e6_after_keyframes": sorted(
                p.name for p in (m1b_dir / "qa/e6_compat_keyframes").glob("e6_B_after_*.png")
            ),
        },
        "real_file_headers": {
            "m1b_work_static": m1b_static_headers,
            "plate_v1_fallback": plate_v1_headers,
            "m1_lookback_static": m1_lookback_headers,
        },
    }
    out_p = out_dir / "qa/m3_input_and_header_audit.json"
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "OK",
        "freezes": {k: f"{v['verified_files']}/{v['total_files']} ({v['freeze_sha256'][:12]})" for k, v in checks.items()},
        "cam_e0_loc_diff": report["camera_parity"]["Cam_E0_Work_m1b"]["max_loc_diff_vs_plate_v1_m"],
        "cam_lb_exact_equal": cam_lb_exact_match,
        "water_stone_overlap_m1b": water_pier_overlap_m1b,
        "water_stone_overlap_legacy": water_pier_overlap_legacy,
        "deck_allowed_diff_px": deck_allowed_diff_px,
        "rg16_b_ids": rg16_b_ids,
        "depth_exr_header": m1b_static_headers["depth_m.exr"].get("exr_header"),
        "m1b_lossless_after_kfs": report["m1b_channel_sanity"]["m1b_available_lossless_e6_after_keyframes"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
