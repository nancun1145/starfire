#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Export compact web-ready independent layers (tightly cropped Premultiplied-Safe RGBA WebP +
shared metric Depth maps + static aft/cowl PNGs + manifest.json) from Cycles EXRs & K static overpaint
so `exp_orbit_h3/index.html` can composite O and K live in WebGL2 on the exact same 10s timeline as P,
while keeping package size tightly controlled (no giant EXR sequences shipped in repo/ZIP!).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image

from build_k_uv_textures import extract_bristle_stamps
from compose_layers import aces_tonemap, linear_to_srgb, load_multilayer_exr
from paint_k_static import overpaint_static_exr

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
STATION_V1 = H3_DIR / "inputs" / "station_v1"
PAINT_SRC = H3_DIR / "paint_sources"

DEPTH_MIN_M = 200.0
DEPTH_MAX_M = 1200.0


def encode_depth_u8(depth_m: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Encode metric depth [DEPTH_MIN_M..DEPTH_MAX_M] into 0..254 (255 = empty/infinity)."""
    valid = (alpha > 0.005) & np.isfinite(depth_m) & (depth_m > 0.0) & (depth_m < 1.0e5)
    norm = np.clip((depth_m - DEPTH_MIN_M) / (DEPTH_MAX_M - DEPTH_MIN_M), 0.0, 1.0)
    u8 = np.round(norm * 254.0).astype(np.uint8)
    return np.where(valid, u8, 255).astype(np.uint8)


def encode_depth_rg16(depth_m: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Encode metric depth [DEPTH_MIN_M..DEPTH_MAX_M] into 16-bit RG channels (RGB PNG, B=0; 65535=empty)."""
    valid = (alpha > 0.005) & np.isfinite(depth_m) & (depth_m > 0.0) & (depth_m < 1.0e5)
    norm = np.clip((depth_m - DEPTH_MIN_M) / (DEPTH_MAX_M - DEPTH_MIN_M), 0.0, 1.0)
    u16 = np.round(norm * 65534.0).astype(np.uint16)
    u16 = np.where(valid, u16, 65535).astype(np.uint16)
    hi = (u16 >> 8).astype(np.uint8)
    lo = (u16 & 0xFF).astype(np.uint8)
    z = np.zeros_like(hi)
    return np.stack([hi, lo, z], axis=-1)


def exr_to_straight_rgba_u8(exr_data: Dict[str, np.ndarray], exposure: float = 1.00) -> np.ndarray:
    a = np.clip(exr_data["alpha"].astype(np.float32), 0.0, 1.0)
    safe_a = np.maximum(a, 1e-5)[:, :, None]
    straight_lin = np.where(a[:, :, None] > 1e-5, exr_data["rgb_premul"] / safe_a, 0.0)
    srgb = linear_to_srgb(aces_tonemap(straight_lin, exposure=exposure))
    rgb_u8 = np.clip(np.round(srgb * 255.0), 0, 255).astype(np.uint8)
    a_u8 = np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)
    return np.dstack([rgb_u8, a_u8])


def compute_union_bbox(exr_paths, pad: int = 8, W: int = 1280, H: int = 720) -> Tuple[int, int, int, int]:
    """Compute a tight 4-px-aligned union bounding box across a sequence of EXRs."""
    x0, y0, x1, y1 = W, H, 0, 0
    idxs = sorted(set(list(range(0, len(exr_paths), 15)) + [0, len(exr_paths) - 1]))
    for i in idxs:
        exr = load_multilayer_exr(exr_paths[i], passes=("rgba",))
        ys, xs = np.nonzero(exr["alpha"] > 0.005)
        if len(xs) == 0:
            continue
        x0 = min(x0, int(xs.min()))
        y0 = min(y0, int(ys.min()))
        x1 = max(x1, int(xs.max()) + 1)
        y1 = max(y1, int(ys.max()) + 1)
    if x1 <= x0 or y1 <= y0:
        return (0, 0, W, H)
    x0 = max(0, (x0 - pad) & ~3)
    y0 = max(0, (y0 - pad) & ~3)
    x1 = min(W, ((x1 + pad + 3) & ~3))
    y1 = min(H, ((y1 + pad + 3) & ~3))
    return (x0, y0, x1, y1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--o-dir", required=True)
    parser.add_argument("--k-dir", required=True)
    parser.add_argument("--states-dir", default="")
    parser.add_argument("--out-dir", default=str(H3_DIR / "web_layers"))
    parser.add_argument("--frame-start", type=int, default=0)
    parser.add_argument("--frame-end", type=int, default=299)
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args()

    t0 = time.perf_counter()
    o_dir = Path(args.o_dir)
    k_dir = Path(args.k_dir)
    out_dir = Path(args.out_dir)
    for sub in ["o/static", "o/ring", "o/shuttle", "k/static", "k/ring", "k/shuttle", "shared_depth/ring", "shared_depth/shuttle", "states_rep"]:
        (out_dir / sub).mkdir(parents=True, exist_ok=True)

    stamps = extract_bristle_stamps(PAINT_SRC / "impasto_bristle_stamps.jpg")
    transforms = json.loads((STATION_V1 / "transforms_300f.json").read_text(encoding="utf-8"))

    # 1. Export Static Layers (full 1280x720 lossless RGBA PNG + 16-bit RG Depth PNG)
    for lyr_name, seed in [("fixed_aft", 2026071), ("fixed_cowl", 2026072)]:
        o_png = out_dir / "o" / "static" / f"{lyr_name}_rgba.png"
        k_png = out_dir / "k" / "static" / f"{lyr_name}_rgba.png"
        d_png = out_dir / "shared_depth" / f"static_{lyr_name}_depth16.png"
        if args.skip_existing and o_png.exists() and k_png.exists() and d_png.exists():
            continue
        o_exr = load_multilayer_exr(o_dir / f"static_{lyr_name}.exr")
        k_exr = load_multilayer_exr(k_dir / f"static_{lyr_name}.exr")
        k_paint = overpaint_static_exr(k_exr, stamps=stamps, exposure=1.00, seed=seed)

        o_rgba = exr_to_straight_rgba_u8(o_exr, exposure=1.00)
        Image.fromarray(o_rgba, "RGBA").save(o_png, optimize=True)

        a = k_paint["alpha"]
        safe_a = np.maximum(a, 1e-5)[:, :, None]
        k_straight = np.where(a[:, :, None] > 1e-5, k_paint["k_srgb_premul"] / safe_a, 0.0)
        k_rgba = np.dstack([
            np.clip(np.round(k_straight * 255.0), 0, 255).astype(np.uint8),
            np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8),
        ])
        Image.fromarray(k_rgba, "RGBA").save(k_png, optimize=True)

        # Shared 16-bit metric depth PNG
        d16 = encode_depth_rg16(o_exr["depth"], o_exr["alpha"])
        Image.fromarray(d16, "RGB").save(d_png, optimize=True)

    # 2. Export Dynamic Ring frames (tight union bbox across FULL 0..299, WebP RGBA q=90 + shared 8-bit Depth PNG)
    ring_exrs_all = [o_dir / "ring" / f"ring_{fi:04d}.exr" for fi in range(0, 300) if (o_dir / "ring" / f"ring_{fi:04d}.exr").exists()]
    ring_bbox = compute_union_bbox(ring_exrs_all, pad=12)
    rx0, ry0, rx1, ry1 = ring_bbox
    print(f"Ring union bbox: {ring_bbox} ({rx1-rx0}x{ry1-ry0})", flush=True)

    ring_frames = []
    for fi in range(args.frame_start, args.frame_end + 1):
        po = o_dir / "ring" / f"ring_{fi:04d}.exr"
        pk = k_dir / "ring" / f"ring_{fi:04d}.exr"
        if not (po.exists() and pk.exists()):
            continue
        out_o = out_dir / "o" / "ring" / f"ring_{fi:04d}.webp"
        out_k = out_dir / "k" / "ring" / f"ring_{fi:04d}.webp"
        out_d = out_dir / "shared_depth" / "ring" / f"ring_{fi:04d}.png"
        if not (args.skip_existing and out_o.exists() and out_k.exists() and out_d.exists()):
            eo = load_multilayer_exr(po, passes=("rgba", "depth"))
            ek = load_multilayer_exr(pk, passes=("rgba", "depth"))
            rgba_o = exr_to_straight_rgba_u8(eo, exposure=1.00)[ry0:ry1, rx0:rx1]
            rgba_k = exr_to_straight_rgba_u8(ek, exposure=1.00)[ry0:ry1, rx0:rx1]
            d8 = encode_depth_u8(eo["depth"][ry0:ry1, rx0:rx1], eo["alpha"][ry0:ry1, rx0:rx1])
            Image.fromarray(rgba_o, "RGBA").save(out_o, format="WEBP", quality=90, method=4)
            Image.fromarray(rgba_k, "RGBA").save(out_k, format="WEBP", quality=90, method=4)
            Image.fromarray(d8, "L").save(out_d, optimize=True)
        ring_frames.append(fi)
        if len(ring_frames) % 50 == 0:
            print(f"  [WEB RING] {len(ring_frames)} frames ({time.perf_counter()-t0:.1f}s)", flush=True)

    # 3. Export Dynamic Shuttle frames (tight union bbox across FULL 0..299, WebP RGBA q=92 + shared 8-bit Depth PNG)
    sh_exrs_all = [o_dir / "shuttle" / f"shuttle_{fi:04d}.exr" for fi in range(0, 300) if (o_dir / "shuttle" / f"shuttle_{fi:04d}.exr").exists()]
    sh_bbox = compute_union_bbox(sh_exrs_all, pad=12) if sh_exrs_all else (0, 0, 1280, 720)
    sx0, sy0, sx1, sy1 = sh_bbox
    print(f"Shuttle union bbox: {sh_bbox} ({sx1-sx0}x{sy1-sy0})", flush=True)

    sh_frames = []
    for fi in range(args.frame_start, args.frame_end + 1):
        po = o_dir / "shuttle" / f"shuttle_{fi:04d}.exr"
        pk = k_dir / "shuttle" / f"shuttle_{fi:04d}.exr"
        if not (po.exists() and pk.exists()):
            continue
        out_o = out_dir / "o" / "shuttle" / f"shuttle_{fi:04d}.webp"
        out_k = out_dir / "k" / "shuttle" / f"shuttle_{fi:04d}.webp"
        out_d = out_dir / "shared_depth" / "shuttle" / f"shuttle_{fi:04d}.png"
        if not (args.skip_existing and out_o.exists() and out_k.exists() and out_d.exists()):
            eo = load_multilayer_exr(po, passes=("rgba", "depth"))
            ek = load_multilayer_exr(pk, passes=("rgba", "depth"))
            rgba_o = exr_to_straight_rgba_u8(eo, exposure=1.00)[sy0:sy1, sx0:sx1]
            rgba_k = exr_to_straight_rgba_u8(ek, exposure=1.00)[sy0:sy1, sx0:sx1]
            d8 = encode_depth_u8(eo["depth"][sy0:sy1, sx0:sx1], eo["alpha"][sy0:sy1, sx0:sx1])
            Image.fromarray(rgba_o, "RGBA").save(out_o, format="WEBP", quality=92, method=4)
            Image.fromarray(rgba_k, "RGBA").save(out_k, format="WEBP", quality=92, method=4)
            Image.fromarray(d8, "L").save(out_d, optimize=True)
        sh_frames.append(fi)

    # 4. Optional representative state frames (for 8-state O preview & explicit K invalidation proof)
    rep_states = {}
    if args.states_dir and Path(args.states_dir).exists():
        st_dir = Path(args.states_dir)
        for p in sorted(st_dir.glob("S*_t3.5_full.exr")):
            sid = p.name.replace("_t3.5_full.exr", "")
            e = load_multilayer_exr(p)
            rgba = exr_to_straight_rgba_u8(e, exposure=1.00)
            out_p = out_dir / "states_rep" / f"o_{sid}_t3.5_rgba.webp"
            Image.fromarray(rgba, "RGBA").save(out_p, format="WEBP", quality=92, method=4)
            rep_states[sid] = str(out_p.relative_to(out_dir))

        for p in sorted(st_dir.glob("S*_fixed.exr")):
            sid = p.name.replace("_fixed.exr", "")
            e = load_multilayer_exr(p)
            # Locked exposure 1.12 matching H2A fixedOnly relight test!
            rgba = exr_to_straight_rgba_u8(e, exposure=1.12)
            out_p = out_dir / "states_rep" / f"o_{sid}_fixed_rgba.png"
            Image.fromarray(rgba, "RGBA").save(out_p, optimize=True)
            rep_states[f"{sid}_fixed"] = str(out_p.relative_to(out_dir))

    # Measure total exported bytes
    total_bytes = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
    o_bytes = sum(f.stat().st_size for f in (out_dir / "o").rglob("*") if f.is_file())
    k_bytes = sum(f.stat().st_size for f in (out_dir / "k").rglob("*") if f.is_file())
    d_bytes = sum(f.stat().st_size for f in (out_dir / "shared_depth").rglob("*") if f.is_file())

    manifest = {
        "schema_version": "1.0.0",
        "approved_full_sequence_state": {
            "camera_id": "camera_A",
            "sun_preset": "sun_default",
            "cargo_installed": False,
        },
        "uncovered_full_sequence_policy": "NEVER silently fall back to wrong painted plate; show explicit uncovered state or representative t=3.5s re-render.",
        "canvas_native": [1280, 720],
        "fps": 30,
        "duration_s": 10.0,
        "depth_range_m": [DEPTH_MIN_M, DEPTH_MAX_M],
        "ring_bbox": list(ring_bbox),
        "shuttle_bbox": list(sh_bbox),
        "ring_frame_indices": ring_frames,
        "shuttle_frame_indices": sh_frames,
        "shuttle_alpha_by_frame": [round(float(transforms["frames"][i]["cargo_shuttle_01"]["alpha"]), 5) for i in range(300)],
        "representative_8state_o": rep_states,
        "storage_bytes": {
            "o_layers": o_bytes,
            "k_layers": k_bytes,
            "shared_depth": d_bytes,
            "total_web_layers": total_bytes,
        },
        "export_elapsed_s": round(time.perf_counter() - t0, 2),
    }
    (out_dir / "layers_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Exported web layers in {manifest['export_elapsed_s']}s | total={total_bytes/1e6:.2f} MB (O={o_bytes/1e6:.2f}MB, K={k_bytes/1e6:.2f}MB, depth={d_bytes/1e6:.2f}MB)", flush=True)


if __name__ == "__main__":
    main()
