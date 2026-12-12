#!/usr/bin/env python3
"""Build exact Euclidean Water SDF + clean coverage mask for Starfire L3 River Harbor.

Reads (read-only):
  - git show origin/exp/concept-first-3d-proxy:exp_concept_proxy/assets/l3/l3_water_mask_3d.webp
  - assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/l3_occluder_masks.webp
  - assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/water_mask.webp
  - assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp

Outputs:
  - exp_render_lab/assets/l3_water_sdf.webp (1344x756 opaque LOSSLESS RGB WebP)
      R: clamp(dist_px / 24.0, 0, 1) * 255   (sub-pixel precision for 0-10px foam)
      G: clamp(dist_px / 120.0, 0, 1) * 255  (shallow-to-deep Beer-Lambert absorption)
      B: clean water coverage (255 inside water_clean, 1px AA outside dockB, strictly 0 on dockB)
  - exp_render_lab/assets/l3_water_sdf_meta.json
"""

from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


REPO_ROOT = Path(__file__).resolve().parents[2]
L3_CLEAN_DIR = REPO_ROOT / "assets" / "scenes_e" / "bronze_land_cinema_exp" / "l3_river_clean"
OUT_DIR = REPO_ROOT / "exp_render_lab" / "assets"
OUT_WEBP = OUT_DIR / "l3_water_sdf.webp"
OUT_META = OUT_DIR / "l3_water_sdf_meta.json"

GIT_WATER_3D_SPEC = "origin/exp/concept-first-3d-proxy:exp_concept_proxy/assets/l3/l3_water_mask_3d.webp"


def load_git_image(git_spec: str) -> np.ndarray:
    raw = subprocess.check_output(["git", "show", git_spec], cwd=str(REPO_ROOT))
    return np.array(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)


def find_interior_holes(mask: np.ndarray) -> list[tuple[int, np.ndarray]]:
    """Return list of (size, bool_mask) for non-water components strictly enclosed by water."""
    inv = ~mask
    lbl, count = ndimage.label(inv)
    border_labels = (
        set(np.unique(lbl[0, :]))
        | set(np.unique(lbl[-1, :]))
        | set(np.unique(lbl[:, 0]))
        | set(np.unique(lbl[:, -1]))
    )
    holes: list[tuple[int, np.ndarray]] = []
    for cid in range(1, count + 1):
        if cid in border_labels:
            continue
        cm = lbl == cid
        holes.append((int(cm.sum()), cm))
    return holes


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    w3d = load_git_image(GIT_WATER_3D_SPEC)
    wcl = np.array(Image.open(L3_CLEAN_DIR / "water_mask.webp").convert("RGB"), dtype=np.uint8)
    occ = np.array(Image.open(L3_CLEAN_DIR / "l3_occluder_masks.webp").convert("RGB"), dtype=np.uint8)
    base = np.array(Image.open(L3_CLEAN_DIR / "base.webp").convert("RGB"), dtype=np.uint8)

    h, w = base.shape[:2]
    assert (w, h) == (1344, 756), f"Unexpected resolution {(w, h)}"
    assert w3d.shape == (h, w, 3) and wcl.shape == (h, w, 3) and occ.shape == (h, w, 3)

    # Exact foreground wooden dock + pilings + bollard mask (channel B > 128)
    dock_b = occ[..., 2] > 128
    dock_any = occ[..., 2] > 0

    w3d_mask = w3d[..., 0] > 128
    wcl_mask = wcl[..., 0] > 128

    # Union genuine river water from wcl outside w3d_mask (left/center arches & left bank),
    # excluding warm brown dry stone and warm-grey stone bridge pier shadow.
    r = base[..., 0].astype(np.int16)
    g = base[..., 1].astype(np.int16)
    b = base[..., 2].astype(np.int16)
    warm_stone = ((r - b > 35) & (g < r)) | ((r - b > 12) & (r - g > 3))

    wcl_extra = wcl_mask & (~w3d_mask) & (~dock_b) & (~warm_stone)
    water_clean = (w3d_mask | wcl_extra) & (~dock_b)

    # Remove tiny isolated disconnected water speckles (< 128 px) that did not originate from w3d_mask
    wlbl, wcount = ndimage.label(water_clean)
    removed_speckles_px = 0
    for cid in range(1, wcount + 1):
        cm = wlbl == cid
        sz = int(cm.sum())
        if sz < 128 and not np.any(cm & w3d_mask):
            water_clean[cm] = False
            removed_speckles_px += sz

    # Fill ONLY small interior pinholes (< 64 px) inside water (never piers, dock, or pilings)
    pinholes_filled_count = 0
    pinholes_filled_px = 0
    for sz, cm in find_interior_holes(water_clean):
        if sz < 64:
            water_clean[cm] = True
            pinholes_filled_count += 1
            pinholes_filled_px += sz

    # Strictly enforce ZERO overlap with foreground wooden dock + pilings + bollard
    water_clean[dock_b] = False

    # Re-verify zero small interior pinholes after final dock subtraction
    remaining_holes = find_interior_holes(water_clean)
    interior_pinholes = sum(1 for sz, _ in remaining_holes if sz < 64)

    # Exact Euclidean distance transform in pixels to nearest non-water pixel
    dist_px = ndimage.distance_transform_edt(water_clean).astype(np.float32)

    # Pack opaque RGB channels
    ch_r = np.round(np.clip(dist_px / 24.0, 0.0, 1.0) * 255.0).astype(np.uint8)
    ch_g = np.round(np.clip(dist_px / 120.0, 0.0, 1.0) * 255.0).astype(np.uint8)

    # Channel B: 255 inside water_clean, smooth 1px anti-aliased outer edge strictly outside dockB/dock_any
    aa_kernel = np.array([[1.0, 2.0, 1.0], [2.0, 4.0, 2.0], [1.0, 2.0, 1.0]], dtype=np.float32) / 16.0
    blurred = ndimage.convolve(water_clean.astype(np.float32), aa_kernel, mode="nearest")
    outer_1px = ndimage.binary_dilation(water_clean, structure=np.ones((3, 3), dtype=bool)) & (~water_clean) & (~dock_any)

    ch_b = np.zeros((h, w), dtype=np.uint8)
    ch_b[outer_1px] = np.round(np.clip(blurred[outer_1px], 0.0, 1.0) * 255.0).astype(np.uint8)
    ch_b[water_clean] = 255
    ch_b[dock_b] = 0
    ch_r[dock_b] = 0
    ch_g[dock_b] = 0

    sdf_rgb = np.stack([ch_r, ch_g, ch_b], axis=-1)

    # Save opaque LOSSLESS RGB WebP (no alpha -> WebGL/PixiJS never premultiplies RGB)
    Image.fromarray(sdf_rgb, mode="RGB").save(
        OUT_WEBP,
        format="WEBP",
        lossless=True,
        quality=100,
        method=6,
    )

    # Reload and verify bit-exact roundtrip & all required assertions
    reloaded_img = Image.open(OUT_WEBP)
    assert reloaded_img.mode == "RGB", f"Expected opaque RGB WebP, got mode={reloaded_img.mode}"
    assert reloaded_img.size == (1344, 756), f"Unexpected size {reloaded_img.size}"
    reloaded = np.array(reloaded_img, dtype=np.uint8)
    assert np.array_equal(reloaded, sdf_rgb), "Lossless WebP roundtrip mismatch!"

    dock_overlap_px = int(np.sum(water_clean & dock_b))
    dock_b_nonzero_px = int(np.sum((reloaded[..., 2] > 0) & dock_b))
    near_shore_0_10px_count = int(np.sum(water_clean & (dist_px > 0.0) & (dist_px <= 10.0)))
    shallow_0_24px_count = int(np.sum(water_clean & (dist_px <= 24.0)))
    deep_gt_60px_count = int(np.sum(water_clean & (dist_px > 60.0)))

    assert dock_overlap_px == 0, f"dock_overlap_px must be 0, got {dock_overlap_px}"
    assert dock_b_nonzero_px == 0, f"Channel B must be 0 everywhere on dockB, got {dock_b_nonzero_px}"
    assert interior_pinholes == 0, f"interior_pinholes must be 0, got {interior_pinholes}"
    assert near_shore_0_10px_count > 10000, f"near_shore_0_10px_count too low: {near_shore_0_10px_count}"

    # Connected component summary of final water_clean
    flbl, fcount = ndimage.label(water_clean)
    comp_sizes = sorted([int(np.sum(flbl == cid)) for cid in range(1, fcount + 1)], reverse=True)

    meta = {
        "asset": "l3_water_sdf.webp",
        "resolution": [w, h],
        "format": "WEBP",
        "mode": "RGB",
        "lossless": True,
        "premultipliedAlphaRisk": False,
        "fileSizeBytes": os.path.getsize(OUT_WEBP),
        "sources": {
            "waterMask3dGitSpec": GIT_WATER_3D_SPEC,
            "waterMaskClean": "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/water_mask.webp",
            "occluderMasks": "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/l3_occluder_masks.webp",
            "baseAlbedo": "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp",
        },
        "channels": {
            "R": "clamp(dist_px / 24.0, 0, 1) * 255 (sub-pixel 0..24px shoreline/pier/piling foam SDF)",
            "G": "clamp(dist_px / 120.0, 0, 1) * 255 (shallow-to-deep 0..120px Beer-Lambert absorption SDF)",
            "B": "clean water coverage (255 inside water_clean, 1px AA outer fringe strictly outside dockB, 0 on dockB)",
        },
        "stats": {
            "w3d_mask_px": int(np.sum(w3d_mask)),
            "w3d_dock_overlap_removed_px": int(np.sum(w3d_mask & dock_b)),
            "wcl_genuine_water_added_px": int(np.sum(wcl_extra)),
            "removed_speckles_px": int(removed_speckles_px),
            "pinholes_filled_count": int(pinholes_filled_count),
            "pinholes_filled_px": int(pinholes_filled_px),
            "water_clean_px": int(np.sum(water_clean)),
            "water_coverage_pct": round(100.0 * float(np.sum(water_clean)) / float(w * h), 2),
            "aa_fringe_px": int(np.sum(outer_1px & (ch_b > 0))),
            "dock_overlap_px": dock_overlap_px,
            "dock_b_nonzero_px": dock_b_nonzero_px,
            "interior_pinholes": interior_pinholes,
            "remaining_large_interior_holes": [sz for sz, _ in remaining_holes],
            "near_shore_0_10px_count": near_shore_0_10px_count,
            "shallow_0_24px_count": shallow_0_24px_count,
            "deep_gt_60px_count": deep_gt_60px_count,
            "max_dist_px": round(float(dist_px.max()), 3),
            "mean_dist_px": round(float(dist_px[water_clean].mean()), 3),
            "water_component_count": int(fcount),
            "water_component_sizes": comp_sizes,
        },
        "assertions": {
            "dock_overlap_px_eq_0": dock_overlap_px == 0,
            "dock_b_nonzero_px_eq_0": dock_b_nonzero_px == 0,
            "interior_pinholes_eq_0": interior_pinholes == 0,
            "near_shore_0_10px_count_gt_10000": near_shore_0_10px_count > 10000,
            "opaque_rgb_lossless_roundtrip": True,
        },
    }

    with open(OUT_META, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")

    print(f"Wrote {OUT_WEBP} ({meta['fileSizeBytes']} bytes)")
    print(f"Wrote {OUT_META}")
    print(json.dumps(meta["stats"], indent=2))


if __name__ == "__main__":
    main()
