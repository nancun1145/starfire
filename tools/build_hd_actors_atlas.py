#!/usr/bin/env python3
"""
Starfire Phase 2 (Track P2-E) — @2x HD Outline-Free Realistic Miniature Actors Atlas Builder

Reads the 2 HD 4x3 master sprite sheets on pure #FF00FF magenta backgrounds:
  - assets/hd_masters/hd_actors_land_sheet.webp   (12 sunlit AoE2:DE Land miniature actors)
  - assets/hd_masters/hd_actors_ocean_sheet.webp  (12 pure-aquatic Atlantis Ocean miniature actors)

Pipeline:
  1. 2D connected-component + grid-cell extraction (keeps multi-part sprites like grazing sheep,
     reef fish shoals, and translucent jellyfish filaments completely intact with zero clipping).
  2. Domain-specialized magenta chroma-keying:
       - Land: HSV/RGB magenta matte + linear unmixing + boundary despill + opaque-core rim bleed
         + subtle near-black ink lift (zero magenta halo, zero harsh black cartoon outlines).
       - Ocean: Closed-form foreground-propagated #FF00FF matte (preserves gossamer translucent
         jellyfish filaments & cool slate-indigo/periwinkle octigoran mantle cleanly) + strict
         100% Pure Aquatic color-purity enforcement (0.0000% warm red/orange/yellow/brown/grass).
  3. Float32 premultiplied-alpha Lanczos downsampling to @2x physical HD resolution (HD_SCALE = 2;
     logical 24..34px for citizens/wildlife, 42..48px for caravans/ships/submersibles -> physical
     48..96px so sprites stay razor-sharp at 1.85x zoom) + interior-only micro-clarity touch.
  4. Calibrated anchor alignment (anchorX = 0.5, anchorY = 0.86) with subtle grounded contact AO
     & directional SE cast shadows (warmer earth tones on Land, deep abyssal teal on Ocean;
     softer waterline shadows on ships/submersibles/swimmers).
  5. MaxRects BSSF packing with strict 4px physical (2px logical) transparent gutter & zeroed
     transparent RGB into lossless exact WebP:
       - assets/atlases/hd_actors_atlas.webp
       - assets/atlases/hd_actors_atlas.json (PixiJS v7 @2x manifest, meta.resolution = 2)
  6. Automated disk-reloaded WebP verification (exact round-trip, 4px gutter, 0 magenta halo px,
     0.0000% Ocean warm leakage, 0 black outline px) + 2-part Visual QA composite:
       - Top: all 24 sprites zoomed 2x on split dark | light checkerboard
       - Bottom: realistic in-world composite directly over crops of capital_land_paved.webp and
         capital_ocean_paved.webp (verifying hd_cit_octigoran on the basalt bridge, etc.).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
HD_DIR = ROOT / "assets" / "hd_masters"
ATLAS_DIR = ROOT / "assets" / "atlases"
MAPS_DIR = ROOT / "assets" / "maps"

LAND_SHEET_PATH = HD_DIR / "hd_actors_land_sheet.webp"
OCEAN_SHEET_PATH = HD_DIR / "hd_actors_ocean_sheet.webp"
OUT_WEBP = ATLAS_DIR / "hd_actors_atlas.webp"
OUT_JSON = ATLAS_DIR / "hd_actors_atlas.json"

QA_DIR = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/"
    "jetski_remote_agents_3p_devbox/953f7772-6f96-4acf-81b6-9ac082d401ec/"
    "scratch/phase2_qa"
)
QA_OUT_PATH = QA_DIR / "hd_actors_qa.png"

HD_SCALE = 2
PADDING = 4  # 4px physical (2px logical) transparent gutter prevents WebGL LINEAR bleed
ANCHOR_X = 0.5
ANCHOR_Y = 0.86

CANDIDATE_ATLAS_DIMS: List[Tuple[int, int]] = [
    (512, 512),
    (512, 1024),
    (1024, 512),
    (1024, 1024),
]


@dataclass(frozen=True)
class ActorSpec:
    key: str
    domain: str          # "land" | "ocean"
    row: int             # 0..2
    col: int             # 0..3
    logical_w: int       # 1x logical width (even integer)
    logical_h: int       # 1x logical height (even integer)
    motion_mode: str     # "ground" | "water_surface" | "swim"
    shadow_opacity: float = 0.34
    shadow_shear_x: float = 0.28
    min_comp_area: int = 24
    translucent_glow: bool = False  # True for gossamer jellyfish / kelp wisps


# Exact 24-Frame Contract (12 Land + 12 Ocean)
ACTOR_SPECS: List[ActorSpec] = [
    # --- Land Sheet (4 cols x 3 rows) ---
    # Row 0: Citizens
    ActorSpec("hd_cit_human",         "land",  0, 0, 24, 30, "ground",        0.34, 0.28),
    ActorSpec("hd_cit_beast",         "land",  0, 1, 26, 30, "ground",        0.34, 0.28),
    ActorSpec("hd_cit_avian",         "land",  0, 2, 28, 30, "ground",        0.34, 0.28),
    ActorSpec("hd_cit_reptile",       "land",  0, 3, 26, 30, "ground",        0.34, 0.28),
    # Row 1: Citizens + Livestock/Wildlife
    ActorSpec("hd_cit_insect",        "land",  1, 0, 26, 30, "ground",        0.34, 0.28),
    ActorSpec("hd_cit_flora",         "land",  1, 1, 26, 32, "ground",        0.34, 0.28),
    ActorSpec("hd_prop_sheep",        "land",  1, 2, 32, 24, "ground",        0.32, 0.24, min_comp_area=18),
    ActorSpec("hd_prop_deer",         "land",  1, 3, 30, 28, "ground",        0.33, 0.26),
    # Row 2: Caravan, Ships & Guard
    ActorSpec("hd_prop_caravan",      "land",  2, 0, 44, 34, "ground",        0.35, 0.28),
    ActorSpec("hd_prop_galley",       "land",  2, 1, 46, 38, "water_surface", 0.26, 0.16),
    ActorSpec("hd_prop_carrack",      "land",  2, 2, 48, 46, "water_surface", 0.28, 0.18),
    ActorSpec("hd_prop_raider_land",  "land",  2, 3, 28, 32, "ground",        0.35, 0.28),

    # --- Ocean Sheet (4 cols x 3 rows — STRICT 100% PURE AQUATIC) ---
    # Row 0: Aquatic Species Citizens
    ActorSpec("hd_cit_octigoran",     "ocean", 0, 0, 30, 28, "ground",        0.34, 0.22),
    ActorSpec("hd_cit_teuthid",       "ocean", 0, 1, 30, 28, "swim",          0.26, 0.18),
    ActorSpec("hd_cit_carcinid",      "ocean", 0, 2, 30, 26, "ground",        0.35, 0.22),
    ActorSpec("hd_cit_cetacean",      "ocean", 0, 3, 32, 26, "swim",          0.26, 0.18),
    # Row 1: Kelp-Spirit + Submersibles & Convoy
    ActorSpec("hd_cit_laminarian",    "ocean", 1, 0, 28, 32, "swim",          0.26, 0.18, min_comp_area=12),
    ActorSpec("hd_prop_sub_bronze",   "ocean", 1, 1, 42, 34, "swim",          0.32, 0.20),
    ActorSpec("hd_prop_sub_iron",     "ocean", 1, 2, 48, 38, "swim",          0.32, 0.20),
    ActorSpec("hd_prop_ocean_convoy", "ocean", 1, 3, 44, 32, "ground",        0.34, 0.22),
    # Row 2: Ocean Wildlife & Deep-Sea Sentinel
    ActorSpec("hd_prop_jelly",        "ocean", 2, 0, 26, 32, "swim",          0.20, 0.14, min_comp_area=4, translucent_glow=True),
    ActorSpec("hd_prop_reef_fish",    "ocean", 2, 1, 32, 24, "swim",          0.24, 0.16, min_comp_area=12),
    ActorSpec("hd_prop_sea_ray",      "ocean", 2, 2, 34, 26, "swim",          0.28, 0.18),
    ActorSpec("hd_prop_raider_ocean", "ocean", 2, 3, 30, 32, "ground",        0.35, 0.24),
]


# ---------------------------------------------------------------------------
# Fast Pure-NumPy 2D Connected Component Labeling
# ---------------------------------------------------------------------------
def label_connected_components(mask_bool: np.ndarray, dilate_size: int = 5) -> Tuple[np.ndarray, int]:
    """Label 2D connected components using fast row-run Union-Find."""
    if dilate_size > 1:
        m_img = Image.fromarray((mask_bool.astype(np.uint8) * 255), mode="L")
        work = np.array(m_img.filter(ImageFilter.MaxFilter(dilate_size))) > 0
    else:
        work = mask_bool

    H, W = work.shape
    parent = [0]

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    runs_per_row: List[List[Tuple[int, int, int]]] = []
    prev_runs: List[Tuple[int, int, int]] = []
    for y in range(H):
        row = work[y]
        if not row.any():
            prev_runs = []
            runs_per_row.append([])
            continue
        padded = np.zeros(W + 2, dtype=np.int8)
        padded[1:-1] = row
        d = np.diff(padded)
        starts = np.where(d == 1)[0]
        ends = np.where(d == -1)[0]
        cur_runs: List[Tuple[int, int, int]] = []
        pi = 0
        for x0, x1 in zip(starts, ends):
            while pi < len(prev_runs) and prev_runs[pi][1] <= x0:
                pi += 1
            lbl = 0
            pj = pi
            while pj < len(prev_runs) and prev_runs[pj][0] < x1:
                plbl = prev_runs[pj][2]
                if lbl == 0:
                    lbl = plbl
                else:
                    union(lbl, plbl)
                pj += 1
            if lbl == 0:
                lbl = len(parent)
                parent.append(lbl)
            cur_runs.append((int(x0), int(x1), lbl))
        prev_runs = cur_runs
        runs_per_row.append(cur_runs)

    root_map: Dict[int, int] = {}
    next_id = 1
    labels = np.zeros((H, W), dtype=np.int32)
    for y, runs in enumerate(runs_per_row):
        for x0, x1, lbl in runs:
            r = find(lbl)
            if r not in root_map:
                root_map[r] = next_id
                next_id += 1
            labels[y, x0:x1] = root_map[r]

    return labels, next_id - 1


def rgb_to_hsv_np(rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized RGB (0..255 float32) -> H (0..360), S (0..1), V (0..1)."""
    r = rgb[:, :, 0] / 255.0
    g = rgb[:, :, 1] / 255.0
    b = rgb[:, :, 2] / 255.0
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 1e-6
    rmax = nz & (cmax == r)
    gmax = nz & (cmax == g)
    bmax = nz & (cmax == b)
    h[rmax] = 60.0 * (((g[rmax] - b[rmax]) / delta[rmax]) % 6.0)
    h[gmax] = 60.0 * (((b[gmax] - r[gmax]) / delta[gmax]) + 2.0)
    h[bmax] = 60.0 * (((r[bmax] - g[bmax]) / delta[bmax]) + 4.0)

    s = np.zeros_like(cmax)
    v_nz = cmax > 1e-6
    s[v_nz] = delta[v_nz] / cmax[v_nz]
    return h, s, cmax


# ---------------------------------------------------------------------------
# Stage 1: 4x3 Sheet Segmentation (Connected Components -> Grid Cells)
# ---------------------------------------------------------------------------
def extract_sheet_crops(
    sheet_path: Path,
    specs: List[ActorSpec],
    *,
    is_ocean: bool,
) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    """
    Loads a 4x3 pure-#FF00FF master sheet and isolates all 12 cells cleanly via
    2D connected components mapped to (row, col), returning (crop_rgb, allowed_mask)
    per sprite key with zero neighbor bleed and full preservation of multi-part
    groups (sheep clusters, fish shoals, translucent jellyfish filaments).
    """
    if not sheet_path.is_file():
        raise FileNotFoundError(f"Missing HD master sheet: {sheet_path}")

    rgb = np.array(Image.open(sheet_path).convert("RGB"), dtype=np.uint8)
    H, W = rgb.shape[:2]
    nrows, ncols = 3, 4
    cell_h = H / nrows
    cell_w = W / ncols

    rgb16 = rgb.astype(np.int16)
    mag_ex = np.minimum(rgb16[:, :, 0], rgb16[:, :, 2]) - rgb16[:, :, 1]

    # On Ocean, include faint translucent cyan wisps over #FF00FF (G >= 24 even when mag_ex ~ 175)
    if is_ocean:
        rough_fg = (mag_ex < 175) | (rgb16[:, :, 1] >= 26)
    else:
        rough_fg = mag_ex < 130

    labels, n_comps = label_connected_components(rough_fg, dilate_size=5)

    spec_by_rc = {(s.row, s.col): s for s in specs}
    slot_masks: Dict[Tuple[int, int], np.ndarray] = {}

    for cid in range(1, n_comps + 1):
        comp_mask = (labels == cid) & rough_fg
        area = int(comp_mask.sum())
        if area < 4:
            continue
        ys, xs = np.nonzero(comp_mask)
        cx = float(xs.mean())
        cy = float(ys.mean())
        c = min(ncols - 1, max(0, int(cx / cell_w)))
        r = min(nrows - 1, max(0, int(cy / cell_h)))
        rc = (r, c)
        spec = spec_by_rc[rc]
        if area < spec.min_comp_area:
            continue
        if rc not in slot_masks:
            slot_masks[rc] = comp_mask.copy()
        else:
            slot_masks[rc] |= comp_mask

    result: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    for spec in specs:
        rc = (spec.row, spec.col)
        if rc not in slot_masks:
            raise RuntimeError(f"Failed to segment sprite '{spec.key}' at {sheet_path.name} slot {rc}")

        mask = slot_masks[rc]
        dil_size = 21 if spec.translucent_glow else 13
        dil_m = np.array(
            Image.fromarray((mask.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(dil_size))
        ) > 0
        for other_rc, other_m in slot_masks.items():
            if other_rc != rc:
                dil_m &= ~other_m

        ys, xs = np.nonzero(dil_m)
        pad = 6
        x0 = max(0, int(xs.min()) - pad)
        x1 = min(W, int(xs.max()) + 1 + pad)
        y0 = max(0, int(ys.min()) - pad)
        y1 = min(H, int(ys.max()) + 1 + pad)

        crop_rgb = rgb[y0:y1, x0:x1].copy()
        crop_keep = dil_m[y0:y1, x0:x1].copy()
        crop_rgb[~crop_keep] = [253, 2, 250]
        result[spec.key] = (crop_rgb, crop_keep)

    return result


# ---------------------------------------------------------------------------
# Stage 2A: Land HSV/RGB Magenta Chroma-Key + Despill (Zero Halo, No Ink)
# ---------------------------------------------------------------------------
def chroma_key_land_magenta(crop_rgb: np.ndarray) -> np.ndarray:
    """
    Optical HSV/RGB magenta chroma-key matting + edge unmixing & despill for sunlit
    AoE2:DE Land miniature actors. Preserves ultra-fine 2-3px details (spear shafts,
    walking staffs, shepherd crooks, galley oars, carrack rigging, stag antlers) even
    under JPEG 4:2:0 chroma subsampling while guaranteeing 0.00% magenta halo.
    """
    rgb = crop_rgb.astype(np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    h, s, _ = rgb_to_hsv_np(rgb)

    mag_excess = np.minimum(r, b) - g

    pure_bg = (mag_excess > 205.0) & (g < 20.0) & (r > 220.0) & (b > 220.0)
    if pure_bg.any():
        bg_r = float(np.median(r[pure_bg]))
        bg_g = float(np.median(g[pure_bg]))
        bg_b = float(np.median(b[pure_bg]))
    else:
        bg_r, bg_g, bg_b = 252.0, 3.0, 249.0

    dist_bg = np.sqrt((r - bg_r) ** 2 + (g - bg_g) ** 2 + (b - bg_b) ** 2)
    bg_mag_span = max(200.0, min(bg_r, bg_b) - bg_g)
    in_mag_hue = (h >= 254.0) & (h <= 356.0) & (s >= 0.05)

    # 1. Optical alpha estimate:
    #    For warm/neutral Land materials (B_fg <= G_fg + ~10), mag_excess = min(R, B) - G
    #    scales linearly with (1 - alpha) * bg_mag_span. Using the full optical range
    #    [12..192] keeps 2-3px wooden staffs, oars, spears, and antlers 100% continuous!
    alpha = np.ones(rgb.shape[:2], dtype=np.float32)
    lo_thr = 12.0
    hi_thr = min(192.0, bg_mag_span * 0.78)
    ramp = np.clip((hi_thr - mag_excess) / (hi_thr - lo_thr), 0.0, 1.0)
    alpha = np.where(in_mag_hue & (mag_excess > lo_thr), np.minimum(alpha, ramp), alpha)
    alpha = np.where((mag_excess > hi_thr) & (r > 135.0) & (b > 135.0), 0.0, alpha)
    alpha = np.where(dist_bg < 68.0, 0.0, alpha)

    # Boost genuine 4:2:0-contaminated thin dark/warm wooden shafts (where G is high or B is well below bg_b)
    thin_wood_hint = (dist_bg >= 115.0) & ((g >= 42.0) | (b <= 155.0)) & (mag_excess < 155.0)
    if thin_wood_hint.any():
        # Lower bound on true opacity from B depletion and G elevation against #FF00FF
        a_from_b = np.clip((bg_b - b) / max(1.0, bg_b - 55.0), 0.0, 1.0)
        a_from_g = np.clip((g - bg_g) / 115.0, 0.0, 1.0)
        a_thin = np.clip(np.maximum(a_from_b, a_from_g) * 1.12, 0.0, 1.0)
        alpha = np.where(thin_wood_hint, np.maximum(alpha, a_thin), alpha)

    # Clean faint JPEG/WebP background noise floor without eroding thin shafts
    bg_mask = alpha < 0.08
    bg_dil_img = Image.fromarray((bg_mask.astype(np.uint8) * 255), mode="L")
    near_bg = np.array(bg_dil_img.filter(ImageFilter.MaxFilter(11))) > 0

    # Only strip outer 1px ringing when close to pure magenta (NEVER erode solid thin staffs/oars!)
    ringing = near_bg & (dist_bg < 92.0) & (mag_excess > 125.0)
    alpha = np.where(ringing, 0.0, alpha)

    # Smooth noise-floor ramp [0.14..0.28] -> [0..0.28]
    alpha = np.where(alpha < 0.14, 0.0, alpha)
    low_r = (alpha >= 0.14) & (alpha < 0.28)
    alpha[low_r] = ((alpha[low_r] - 0.14) / 0.14) * 0.28

    # 2. Linear foreground unmixing against local magenta background on semi-transparent edges
    out_r, out_g, out_b = r.copy(), g.copy(), b.copy()
    semi = (alpha > 0.05) & (alpha < 0.99)
    if semi.any():
        a_safe = np.maximum(alpha[semi], 0.32)
        out_r[semi] = np.clip((r[semi] - (1.0 - alpha[semi]) * bg_r) / a_safe, 0.0, 255.0)
        out_g[semi] = np.clip((g[semi] - (1.0 - alpha[semi]) * bg_g) / a_safe, 0.0, 255.0)
        out_b[semi] = np.clip((b[semi] - (1.0 - alpha[semi]) * bg_b) / a_safe, 0.0, 255.0)

    # 3. Strong magenta despill on ALL visible pixels with positive magenta excess
    #    (converts 4:2:0-contaminated thin wooden staffs/oars/spears cleanly into authentic oak/iron!)
    vis_cur = alpha > 0.0
    new_ex = np.minimum(out_r, out_b) - out_g
    spill_mask = vis_cur & (new_ex > 0.5)
    if spill_mask.any():
        sp = new_ex[spill_mask]
        # Remove magenta B excess and damp magenta R excess while keeping warm oak/terracotta intact
        out_b[spill_mask] = np.clip(out_b[spill_mask] - sp * 1.35, 0.0, 255.0)
        out_r[spill_mask] = np.clip(out_r[spill_mask] - sp * 0.52, 0.0, 255.0)
        # For strongly contaminated thin wood pixels near bg, warm B slightly below G (authentic timber/iron)
        thin_sp = spill_mask & near_bg & (mag_excess > 28.0)
        if thin_sp.any():
            out_b[thin_sp] = np.minimum(out_b[thin_sp], out_g[thin_sp] * 0.80)

    # 4. Clean opaque-core color bleed into semi-transparent AA rim (skip thin isolated shafts
    #    where den_blur is tiny so staffs/oars keep their own clean despilled wood tones!)
    new_ex2 = np.minimum(out_r, out_b) - out_g
    clean_core = (alpha >= 0.95) & (new_ex2 <= 2.0)
    rim_candidates = (alpha > 0.0) & (~clean_core) & near_bg
    if rim_candidates.any() and clean_core.any():
        core_w = clean_core.astype(np.float32)
        den_img = Image.fromarray((core_w * 255.0).astype(np.uint8), mode="L")
        den_blur = np.array(den_img.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
        valid = rim_candidates & (den_blur > 24.0)
        if valid.any():
            blend_w = np.where(new_ex2 > 1.0, 1.0, np.clip((0.75 - alpha) / 0.65, 0.0, 0.82))
            bw = blend_w[valid]
            for ch_arr in (out_r, out_g, out_b):
                num_img = Image.fromarray(np.clip(ch_arr * core_w, 0, 255).astype(np.uint8), mode="L")
                num_blur = np.array(num_img.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
                ext_val = np.clip((num_blur[valid] / den_blur[valid]) * 255.0, 0.0, 255.0)
                ch_arr[valid] = ch_arr[valid] * (1.0 - bw) + ext_val * bw

    # 5. Final HD despill safeguard across ALL visible pixels
    final_ex = np.minimum(out_r, out_b) - out_g
    final_h, final_s, _ = rgb_to_hsv_np(np.stack([out_r, out_g, out_b], axis=-1))
    rem_mag = (alpha > 0.0) & (final_h >= 252.0) & (final_h <= 356.0) & (final_s > 0.08) & (final_ex > 1.0)
    if rem_mag.any():
        ex = final_ex[rem_mag]
        out_b[rem_mag] = np.clip(out_b[rem_mag] - ex * 1.35, 0.0, 255.0)
        out_r[rem_mag] = np.clip(out_r[rem_mag] - ex * 0.55, 0.0, 255.0)

    # Soften any pure-black cartoon contour pixels into warm dark umber (zero cartoon black ink!)
    vis = alpha > 0.0
    dark_ink = vis & (out_r < 28.0) & (out_g < 24.0) & (out_b < 20.0)
    if dark_ink.any():
        out_r[dark_ink] = np.maximum(out_r[dark_ink], 36.0 + out_r[dark_ink] * 0.4)
        out_g[dark_ink] = np.maximum(out_g[dark_ink], 29.0 + out_g[dark_ink] * 0.4)
        out_b[dark_ink] = np.maximum(out_b[dark_ink], 22.0 + out_b[dark_ink] * 0.4)

    rgba = np.zeros((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[:, :, 0] = np.clip(np.round(out_r), 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip(np.round(out_g), 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(np.round(out_b), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    rgba[rgba[:, :, 3] == 0, :3] = 0
    return rgba


# ---------------------------------------------------------------------------
# Stage 2B: Ocean Closed-Form Magenta Matte + Strict 100% Pure Aquatic Purity
# ---------------------------------------------------------------------------
def enforce_aquatic_purity(
    rgba: np.ndarray,
    *,
    red_margin: float = 0.0,
    lift_black: bool = True,
) -> np.ndarray:
    """
    Enforces strict 100% Pure Aquatic color purity across ALL visible Ocean pixels:
      - 0.0000% red / orange / terracotta / salmon excess (R <= max(G, B) - red_margin)
      - 0.0000% pink / magenta / rose chroma bounce on edges & glowing cyan halos
        (while faithfully preserving cool slate-indigo & sea-lavender where B >= R + 22!)
      - 0.0000% warm yellow / ivory / tan / beige / brown / wood cast (cooled into luminous
        mother-of-pearl alabaster / pearl-slate)
      - 0.0000% terrestrial yellow-green grass (cooled into lush marine emerald-seafoam)
      - Optional lift of pure-black cartoon ink crevices into wet deep abyssal slate-teal
    """
    out = rgba.copy()
    vis = out[:, :, 3] > 0
    if not np.any(vis):
        out[:, :, :] = 0
        return out

    r_v = out[vis, 0].astype(np.float32)
    g_v = out[vis, 1].astype(np.float32)
    b_v = out[vis, 2].astype(np.float32)
    a_v = out[vis, 3].astype(np.float32)

    # 1) Strict red despill: ZERO red/salmon/terracotta/orange excess anywhere
    m_v = np.maximum(g_v, b_v)
    r_v = np.minimum(r_v, np.maximum(0.0, m_v - red_margin))

    # 1b) Eliminate ALL magenta/pink/purple chroma bounce on Ocean sprites:
    #     - On ANY semi-transparent rim/glow pixel (alpha < 240), strictly force R <= G
    #       (cools magenta+cyan blends like (92, 0, 132) or (209, 108, 255) straight into
    #       clean sapphire-aqua / deep marine teal with 0.00% magenta hue!).
    #     - On opaque pixels, only cool slate-indigo/periwinkle with B >= R + 24 is allowed
    #       a gentle R <= G + 8 ceiling (keeps H <= 252 deg, completely outside magenta!),
    #       and everything else strictly satisfies R <= G.
    semi_r_gt_g = (a_v < 240.0) & (r_v > g_v)
    if np.any(semi_r_gt_g):
        r_v[semi_r_gt_g] = np.minimum(r_v[semi_r_gt_g], g_v[semi_r_gt_g] * 0.94)
        b_v[semi_r_gt_g] = np.maximum(b_v[semi_r_gt_g], g_v[semi_r_gt_g] * 1.02)

    opq = a_v >= 240.0
    opq_pink = opq & (r_v > g_v) & ((b_v - r_v) < 24.0)
    if np.any(opq_pink):
        r_v[opq_pink] = np.minimum(r_v[opq_pink], g_v[opq_pink])

    opq_indigo_excess = opq & (r_v > g_v + 8.0) & ((b_v - r_v) >= 24.0)
    if np.any(opq_indigo_excess):
        r_v[opq_indigo_excess] = g_v[opq_indigo_excess] + 8.0

    # 2) Neutralize warm yellow / ivory / tan / beige / brown cast into cool mother-of-pearl alabaster
    warm_beige = (r_v > b_v + 8.0) & (g_v > b_v + 8.0) & ((g_v - r_v) < 22.0)
    if np.any(warm_beige):
        luma = 0.28 * r_v[warm_beige] + 0.50 * g_v[warm_beige] + 0.22 * b_v[warm_beige]
        b_new = np.maximum(b_v[warm_beige], luma * 1.03)
        g_new = np.maximum(g_v[warm_beige] * 0.99, luma * 1.00)
        r_new = np.minimum(r_v[warm_beige], np.minimum(luma * 0.95 + 3.0, b_new))
        r_v[warm_beige] = r_new
        g_v[warm_beige] = g_new
        b_v[warm_beige] = b_new

    # 3) Neutralize terrestrial yellow-green grass into vibrant marine emerald-teal kelp
    terr_grass = (g_v > b_v + 24.0) & (r_v > b_v + 10.0)
    if np.any(terr_grass):
        b_new = np.maximum(b_v[terr_grass], 0.48 * g_v[terr_grass] + 0.52 * b_v[terr_grass])
        r_new = np.minimum(r_v[terr_grass], np.minimum(b_new + 4.0, b_new * 0.88 + 3.0))
        r_v[terr_grass] = r_new
        b_v[terr_grass] = b_new

    # 4) Re-clamp red ceiling after warm/grass shifts
    m_v = np.maximum(g_v, b_v)
    r_v = np.minimum(r_v, np.maximum(0.0, m_v - red_margin))

    # 5) Zero pure-black cartoon ink outlines on foreground geometry: lift to wet abyssal slate-teal
    if lift_black:
        near_blk = (r_v < 16.0) & (g_v < 24.0) & (b_v < 32.0)
        if np.any(near_blk):
            r_v[near_blk] = np.maximum(r_v[near_blk], 14.0)
            g_v[near_blk] = np.maximum(g_v[near_blk], 26.0)
            b_v[near_blk] = np.maximum(b_v[near_blk], 36.0)
            m_blk = np.maximum(g_v[near_blk], b_v[near_blk])
            r_v[near_blk] = np.minimum(r_v[near_blk], np.maximum(0.0, m_blk - red_margin))

    g_u8 = np.clip(np.round(g_v), 0, 255).astype(np.uint8)
    b_u8 = np.clip(np.round(b_v), 0, 255).astype(np.uint8)
    m_u8 = np.maximum(g_u8, b_u8).astype(np.int16)
    r_cap = np.maximum(0, m_u8 - int(math.ceil(red_margin)))
    r_u8 = np.minimum(np.clip(np.round(r_v), 0, 255).astype(np.int16), r_cap).astype(np.uint8)

    out[vis, 0] = r_u8
    out[vis, 1] = g_u8
    out[vis, 2] = b_u8
    out[~vis] = 0
    return out


def chroma_key_ocean_magenta(
    crop_rgb: np.ndarray,
    allowed_mask: np.ndarray,
    *,
    translucent_glow: bool = False,
    allow_indigo: bool = False,
) -> np.ndarray:
    """
    Closed-form foreground-propagated matte extraction over pure #FF00FF magenta for
    pure-aquatic Ocean sprites. Cleanly recovers translucent bioluminescent cyan
    filaments (e.g. moon jellyfish) AND cool slate-indigo/sea-lavender tones (e.g.
    octigoran) with 0.00% magenta halo and 0.0000% warm leakage!
    """
    H, W = crop_rgb.shape[:2]
    rgb = crop_rgb.astype(np.float32)
    R, G, B = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    mag_ex = np.minimum(R, B) - G

    # Estimate exact local pure-#FF00FF background color
    pure_bg = (mag_ex > 205.0) & (G < 18.0) & (R > 220.0) & (B > 215.0)
    if np.any(pure_bg):
        bg_col = np.array([
            float(np.median(R[pure_bg])),
            float(np.median(G[pure_bg])),
            float(np.median(B[pure_bg])),
        ], dtype=np.float32)
    else:
        bg_col = np.array([252.0, 2.0, 249.0], dtype=np.float32)

    dist_bg = np.sqrt((R - bg_col[0]) ** 2 + (G - bg_col[1]) ** 2 + (B - bg_col[2]) ** 2)

    # Classify pixels:
    # - sure_fg: clearly solid aquatic interior.
    #   CRITICAL: When glowing cyan (R~70, G~235, B~255) blends over #FF00FF (255, 0, 255),
    #   its R rises near G while B stays ~255, creating a deceptive (B - G > 42 & R > G - 22)
    #   periwinkle/violet tint even while mag_ex <= 8! Exclude those blended glow pixels from
    #   sure_fg so they inherit 100% pure propagated turquoise-cyan/emerald foreground color!
    cyan_mag_blend = ((B - G) > 38.0) & (R > (G - 26.0)) & (B > 145.0)
    if translucent_glow:
        # Jellyfish: only genuine bright luminous turquoise-aqua interior enters sure_fg
        is_cool_or_pearl = (mag_ex <= -16.0) & (G >= 145.0) & ((B - G) <= 45.0) & (~cyan_mag_blend)
        sure_fg = allowed_mask & is_cool_or_pearl
    elif allow_indigo:
        is_cool_or_pearl = (mag_ex <= 8.0) & (dist_bg > 115.0) & (G >= 18.0)
        is_slate_indigo = ((B - R) >= 24.0) & (mag_ex <= 14.0) & (G >= 24.0) & (R < 170.0) & (dist_bg > 140.0)
        sure_fg = allowed_mask & (is_cool_or_pearl | is_slate_indigo)
    else:
        is_cool_or_pearl = (mag_ex <= 6.0) & (dist_bg > 120.0) & (G >= 18.0) & (~cyan_mag_blend)
        sure_fg = allowed_mask & is_cool_or_pearl

    sure_bg = (~allowed_mask) | ((mag_ex >= 200.0) & (G <= 18.0)) | (dist_bg < 50.0)
    unknown = (~sure_fg) & (~sure_bg)

    # Pre-despill sure_fg colors so propagated foreground RGB NEVER carries magenta or violet bounce
    fg_rgb = np.zeros_like(rgb)
    fg_rgb[sure_fg] = rgb[sure_fg]
    fg_r = fg_rgb[:, :, 0]
    fg_g = fg_rgb[:, :, 1]
    fg_b = fg_rgb[:, :, 2]
    if allow_indigo:
        fg_indigo = (fg_b - fg_r) >= 24.0
        fg_rgb[:, :, 0] = np.minimum(fg_r, np.where(fg_indigo, np.minimum(fg_b, fg_g + 8.0), fg_g))
    else:
        fg_rgb[:, :, 0] = np.minimum(fg_r, fg_g)

    # Iterative 8-neighbor diffusion of clean foreground color into unknown AA/glow band
    known = sure_fg.copy()
    max_iters = 65 if translucent_glow else 36
    for _ in range(max_iters):
        need = unknown & (~known)
        if not np.any(need):
            break
        acc = np.zeros_like(fg_rgb)
        cnt = np.zeros((H, W), dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                w_n = 1.0 if (dy == 0 or dx == 0) else 0.7071
                sy0 = max(0, -dy); sy1 = H - max(0, dy)
                sx0 = max(0, -dx); sx1 = W - max(0, dx)
                ty0 = max(0, dy);  ty1 = H - max(0, -dy)
                tx0 = max(0, dx);  tx1 = W - max(0, -dx)
                k_src = known[sy0:sy1, sx0:sx1]
                acc[ty0:ty1, tx0:tx1] += fg_rgb[sy0:sy1, sx0:sx1] * (k_src[:, :, None] * w_n)
                cnt[ty0:ty1, tx0:tx1] += k_src.astype(np.float32) * w_n
        newly = need & (cnt > 0.0)
        if not np.any(newly):
            break
        fg_rgb[newly] = acc[newly] / cnt[newly, None]
        known[newly] = True

    # Fallback for any unreachable translucent filament pixel: pure luminous turquoise-aqua
    still_unk = unknown & (~known)
    if np.any(still_unk):
        fg_rgb[still_unk, 0] = 68.0
        fg_rgb[still_unk, 1] = 224.0
        fg_rgb[still_unk, 2] = 242.0

    # Solve exact linear alpha along segment bg_col -> fg_rgb
    alpha = np.zeros((H, W), dtype=np.float32)
    alpha[sure_fg] = 1.0
    if np.any(unknown):
        c_u = rgb[unknown]
        f_u = fg_rgb[unknown]
        v = f_u - bg_col[None, :]
        v_dot = np.maximum(np.sum(v * v, axis=1), 1.0)
        a_proj = np.sum((c_u - bg_col[None, :]) * v, axis=1) / v_dot
        if translucent_glow:
            # On #FF00FF (bg_g ~ 0), green channel alone gives exact alpha for turquoise glow!
            a_g = (c_u[:, 1] - bg_col[1]) / np.maximum(f_u[:, 1] - bg_col[1], 60.0)
            a_u = np.clip(0.55 * a_g + 0.45 * a_proj, 0.0, 1.0)
        else:
            a_u = np.clip(a_proj, 0.0, 1.0)

        floor = 0.065 if translucent_glow else 0.085
        knee = 0.16 if translucent_glow else 0.19
        a_u = np.where(a_u < floor, 0.0, a_u)
        ramp = (a_u >= floor) & (a_u < knee)
        a_u[ramp] = ((a_u[ramp] - floor) / (knee - floor)) * knee
        alpha[unknown] = a_u

    # Recover clean foreground RGB (zero magenta OR violet shift even on gossamer jellyfish threads!)
    out_rgb = rgb.copy()
    if np.any(unknown):
        a_u = alpha[unknown]
        c_u = rgb[unknown]
        f_u = fg_rgb[unknown]
        if translucent_glow:
            # Translucent glowing filaments use clean propagated turquoise-aqua directly!
            out_rgb[unknown] = f_u
        else:
            safe_a = np.maximum(a_u, 0.25)[:, None]
            unpre = np.clip((c_u - (1.0 - a_u[:, None]) * bg_col[None, :]) / safe_a, 0.0, 255.0)
            if allow_indigo:
                u_indigo = (unpre[:, 2] - unpre[:, 0]) >= 24.0
                unpre[:, 0] = np.minimum(unpre[:, 0], np.where(u_indigo, np.minimum(unpre[:, 2], unpre[:, 1] + 8.0), unpre[:, 1]))
            else:
                unpre[:, 0] = np.minimum(unpre[:, 0], unpre[:, 1])
                # Prevent unpremultiply B overshoot on cyan glow rims
                u_viol = ((unpre[:, 2] - unpre[:, 1]) > 42.0) & (unpre[:, 0] > (unpre[:, 1] - 18.0))
                if np.any(u_viol):
                    unpre[u_viol] = f_u[u_viol]
            mix = np.clip((a_u - 0.72) / 0.24, 0.0, 1.0)[:, None]
            out_rgb[unknown] = mix * unpre + (1.0 - mix) * f_u

    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    a_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    rgba[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = a_u8
    rgba[a_u8 == 0] = 0

    return enforce_aquatic_purity(rgba, red_margin=0.0, lift_black=True)


# ---------------------------------------------------------------------------
# Stage 3: Premultiplied @2x HD Lanczos Resize + Refinement + Grounded Shadow
# ---------------------------------------------------------------------------
def premultiplied_lanczos_hd(rgba: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    """Float32 premultiplied-alpha Lanczos downsample preserving silky AA edges & true color."""
    arr = rgba.astype(np.float32)
    a = arr[:, :, 3:4] / 255.0
    pre_rgb = arr[:, :, :3] * a

    ch_out = []
    for ch in (pre_rgb[:, :, 0], pre_rgb[:, :, 1], pre_rgb[:, :, 2], arr[:, :, 3]):
        im_ch = Image.fromarray(ch, mode="F").resize((new_w, new_h), Image.Resampling.LANCZOS)
        ch_out.append(np.array(im_ch, dtype=np.float32))

    raw_a = np.clip(ch_out[3], 0.0, 255.0)
    a_norm = raw_a / 255.0
    out_rgb = np.zeros((new_h, new_w, 3), dtype=np.float32)
    valid = raw_a >= 8.0
    for i in range(3):
        out_rgb[valid, i] = np.clip(ch_out[i][valid] / np.maximum(a_norm[valid], 1e-4), 0.0, 255.0)

    out_a = np.where(valid, raw_a, 0.0)
    low_band = (out_a >= 8.0) & (out_a < 16.0)
    out_a[low_band] = ((out_a[low_band] - 8.0) / 8.0) * 16.0

    res = np.zeros((new_h, new_w, 4), dtype=np.uint8)
    res[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    res[:, :, 3] = np.clip(np.round(out_a), 0, 255).astype(np.uint8)
    res[res[:, :, 3] == 0] = 0
    return res


def refine_land_post_resize(rgba: np.ndarray) -> np.ndarray:
    """Post-Lanczos Land magenta despill + gentle interior-only clarity + no-black-ink guard."""
    arr = rgba.copy()
    alpha = arr[:, :, 3]
    alpha[alpha < 8] = 0
    vis = alpha >= 8
    if not vis.any():
        arr[:, :, :] = 0
        return arr

    r = arr[:, :, 0].astype(np.float32)
    g = arr[:, :, 1].astype(np.float32)
    b = arr[:, :, 2].astype(np.float32)

    h, s, _ = rgb_to_hsv_np(np.stack([r, g, b], axis=-1))
    mag_ex = np.minimum(r, b) - g
    in_mag = (h >= 252.0) & (h <= 356.0)

    semi_rim = vis & (alpha < 240)
    trans_dil = np.array(
        Image.fromarray(((alpha < 200).astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(5))
    ) > 0
    edge_zone = vis & (semi_rim | trans_dil)

    rim_mag = edge_zone & in_mag & (mag_ex > 0.5)
    if rim_mag.any():
        ex = mag_ex[rim_mag]
        b[rim_mag] = np.clip(b[rim_mag] - ex * 1.30, 0.0, 255.0)
        purp = rim_mag & (h < 338.0)
        if purp.any():
            r[purp] = np.clip(r[purp] - mag_ex[purp] * 0.55, 0.0, 255.0)

    mag_ex2 = np.minimum(r, b) - g
    h2, s2, _ = rgb_to_hsv_np(np.stack([r, g, b], axis=-1))
    strict_bad = vis & (h2 >= 260.0) & (h2 <= 350.0) & (s2 > 0.14) & (mag_ex2 > 6.0)
    if strict_bad.any():
        b[strict_bad] = np.minimum(b[strict_bad], g[strict_bad])
        r[strict_bad] = np.minimum(r[strict_bad], g[strict_bad] + 8.0)

    # Keep silhouette outline-free (warm soft shadows instead of harsh pitch black)
    dark_ink = vis & (r < 24.0) & (g < 20.0) & (b < 16.0)
    if dark_ink.any():
        r[dark_ink] = np.maximum(r[dark_ink], 32.0)
        g[dark_ink] = np.maximum(g[dark_ink], 26.0)
        b[dark_ink] = np.maximum(b[dark_ink], 20.0)

    clean_rgb = np.stack([
        np.clip(np.round(r), 0, 255).astype(np.uint8),
        np.clip(np.round(g), 0, 255).astype(np.uint8),
        np.clip(np.round(b), 0, 255).astype(np.uint8),
    ], axis=-1)

    # Gentle interior-only UnsharpMask (never touches AA silhouette!)
    opaque = alpha >= 245
    interior = np.array(
        Image.fromarray((opaque.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(3))
    ) > 0
    if interior.any():
        sharp = np.array(
            Image.fromarray(clean_rgb, mode="RGB").filter(
                ImageFilter.UnsharpMask(radius=0.75, percent=18, threshold=4)
            ),
            dtype=np.uint8,
        )
        clean_rgb[interior] = sharp[interior]

    out = np.zeros_like(arr)
    out[:, :, :3] = clean_rgb
    out[:, :, 3] = alpha
    out[alpha == 0] = 0
    return out


def refine_ocean_post_resize(rgba: np.ndarray) -> np.ndarray:
    """Post-Lanczos Ocean interior micro-detail clarity + strict 100% Pure Aquatic clamp."""
    arr = rgba.copy()
    alpha = arr[:, :, 3]
    alpha[alpha < 8] = 0
    vis = alpha >= 8
    if not vis.any():
        arr[:, :, :] = 0
        return arr

    # Gentle interior-only clarity
    opaque = alpha >= 235
    interior = np.array(
        Image.fromarray((opaque.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(3))
    ) > 0
    if interior.any():
        sharp = np.array(
            Image.fromarray(arr[:, :, :3], mode="RGB").filter(
                ImageFilter.UnsharpMask(radius=0.75, percent=18, threshold=4)
            ),
            dtype=np.uint8,
        )
        arr[:, :, :3][interior] = sharp[interior]

    arr[:, :, 3] = alpha
    arr[alpha == 0] = 0
    return enforce_aquatic_purity(arr, red_margin=0.0, lift_black=True)


def synthesize_actor_shadow(fg_rgba: np.ndarray, spec: ActorSpec) -> np.ndarray:
    """
    Synthesizes a soft, natural, stripe-free @2x HD contact shadow & subtle SE directional
    ground projection calibrated for miniature actors, ships, wildlife, and aquatic creatures.
    """
    H, W = fg_rgba.shape[:2]
    A = fg_rgba[:, :, 3].astype(np.float32) / 255.0

    # Exclude faint bioluminescent halo from casting heavy dark shadows
    if spec.domain == "ocean":
        R = fg_rgba[:, :, 0].astype(np.float32)
        G = fg_rgba[:, :, 1].astype(np.float32)
        B = fg_rgba[:, :, 2].astype(np.float32)
        is_glow = (G > 175.0) & (B > 195.0) & (R < 135.0) & (A < 0.88)
        solid = np.where(is_glow, A * 0.35, np.clip((A - 0.18) / 0.62, 0.0, 1.0))
        sh_rgb = (4, 18, 30)
    elif spec.motion_mode == "water_surface":
        solid = np.clip((A - 0.18) / 0.62, 0.0, 1.0)
        sh_rgb = (16, 36, 44)
    else:
        solid = np.clip((A - 0.18) / 0.62, 0.0, 1.0)
        sh_rgb = (28, 22, 14)

    ys, xs = np.nonzero(solid > 0.25)
    if len(ys) == 0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    y_min, y_max = float(ys.min()), float(ys.max())
    x_min, x_max = float(xs.min()), float(xs.max())
    body_h = max(1.0, y_max - y_min)
    body_w = max(1.0, x_max - x_min)

    hs = float(HD_SCALE)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # 1) Soft grounded/waterline contact oval cushion centered beneath the sprite's footprint
    #    (follows actual lower-body x-centroid so asymmetric stances/vehicles align accurately!)
    lower_mask = (solid > 0.25) & (yy >= (y_max - body_h * 0.28))
    if lower_mask.any():
        lys, lxs = np.nonzero(lower_mask)
        foot_cx = float(lxs.mean())
        foot_rx = max(4.0 * hs, float(np.percentile(lxs, 94) - np.percentile(lxs, 6)) * 0.56)
    else:
        foot_cx = 0.5 * (x_min + x_max)
        foot_rx = max(4.0 * hs, body_w * 0.36)

    if spec.motion_mode == "swim":
        # Swimmers hover slightly above the seabed -> broader, softer, slightly offset shadow below
        oval_cx = foot_cx + 1.4 * hs
        oval_cy = min(H - 3.2 * hs, y_max + 1.8 * hs)
        oval_rx = max(foot_rx * 0.92, body_w * 0.34)
        oval_ry = max(2.2 * hs, min(4.8 * hs, body_h * 0.14))
    elif spec.motion_mode == "water_surface":
        # River ships: soft reflection/shadow hugging the hull waterline
        oval_cx = foot_cx + 1.0 * hs
        oval_cy = min(H - 2.8 * hs, y_max + 0.6 * hs)
        oval_rx = max(foot_rx * 0.96, body_w * 0.38)
        oval_ry = max(2.4 * hs, min(5.0 * hs, body_h * 0.13))
    else:
        # Grounded citizens, wildlife, caravans, crabs, octigoran, sentinels: snug contact AO
        oval_cx = foot_cx + 0.9 * hs
        oval_cy = min(H - 2.6 * hs, y_max + 0.4 * hs)
        oval_rx = max(foot_rx * 0.95, body_w * 0.30)
        oval_ry = max(2.0 * hs, min(4.4 * hs, body_h * 0.12))

    d2 = ((xx - oval_cx) / max(1.0, oval_rx)) ** 2 + ((yy - oval_cy) / max(1.0, oval_ry)) ** 2
    contact_ao = np.exp(-1.55 * d2)

    # 2) Subtle SE directional cast shadow projected onto ground plane (2x supersampled)
    S = 2
    cast_hi = np.zeros((H * S, W * S), dtype=np.float32)
    py_f = ys.astype(np.float32)
    px_f = xs.astype(np.float32)
    pw = solid[ys, xs]

    height_above = np.maximum(0.0, y_max - py_f)
    max_avail_r = max(2.0 * hs, (W - 2.5 * hs) - x_max)
    shear_x = min(spec.shadow_shear_x, (max_avail_r + body_w * 0.14) / max(1.0, body_h))
    flatten_y = 0.10 if spec.motion_mode == "ground" else 0.08

    sx = px_f + height_above * shear_x + 1.1 * hs
    sy = oval_cy - height_above * flatten_y + 0.4 * hs
    cast_w = pw * np.exp(-height_above / max(18.0 * hs, body_h * 1.15))

    ix = np.round(sx * S).astype(np.int32)
    iy = np.round(sy * S).astype(np.int32)
    ok = (ix >= S) & (ix < (W - 1) * S) & (iy >= S) & (iy < (H - 1) * S)
    np.maximum.at(cast_hi, (iy[ok], ix[ok]), cast_w[ok])

    cast_im = Image.fromarray(np.clip(cast_hi * 255.0, 0, 255).astype(np.uint8), mode="L")
    cast_im = cast_im.filter(ImageFilter.MaxFilter(5))
    cast_im = cast_im.filter(ImageFilter.GaussianBlur(radius=2.2 * hs))
    cast_1x = np.array(cast_im.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0

    # Smooth perimeter fade near frame borders so shadow NEVER clips with a straight edge
    edge_pad = max(2.5, min(4.5, (min(W, H) / hs) * 0.10)) * hs
    dist_edge = np.minimum(np.minimum(xx, (W - 1) - xx), np.minimum(yy, (H - 1) - yy))
    edge_fade = np.clip(dist_edge / edge_pad, 0.0, 1.0)
    edge_fade = edge_fade * edge_fade * (3.0 - 2.0 * edge_fade)

    cast_mult = 0.65 if spec.motion_mode == "ground" else 0.45
    density = np.maximum(contact_ao * spec.shadow_opacity, cast_1x * (spec.shadow_opacity * cast_mult))
    density = np.clip(density * edge_fade, 0.0, 0.40)

    sh_a = np.clip(np.round(density * 255.0), 0, 255).astype(np.uint8)
    sh_a[sh_a < 3] = 0

    sh_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    m = sh_a > 0
    sh_rgba[m, 0] = sh_rgb[0]
    sh_rgba[m, 1] = sh_rgb[1]
    sh_rgba[m, 2] = sh_rgb[2]
    sh_rgba[m, 3] = sh_a[m]
    return sh_rgba


def composite_over(fg_rgba: np.ndarray, bg_rgba: np.ndarray) -> np.ndarray:
    """Exact Porter-Duff source-over compositing of fg over bg."""
    fg = fg_rgba.astype(np.float32)
    bg = bg_rgba.astype(np.float32)
    af = fg[:, :, 3:4] / 255.0
    ab = bg[:, :, 3:4] / 255.0
    ao = af + ab * (1.0 - af)
    out_rgb = np.zeros_like(fg[:, :, :3])
    nz = ao[:, :, 0] > 1e-5
    out_rgb[nz] = (fg[nz, :3] * af[nz] + bg[nz, :3] * ab[nz] * (1.0 - af[nz])) / ao[nz]

    res = np.zeros_like(fg_rgba)
    res[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    res[:, :, 3] = np.clip(np.round(ao[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    res[res[:, :, 3] == 0] = 0
    return res


def build_actor_sprite(hd_rgba: np.ndarray, spec: ActorSpec) -> np.ndarray:
    """
    Fits cleaned HD actor sprite into exact @2x physical canvas (logical_w*2, logical_h*2),
    calibrated so the sprite's ground/waterline base rests right at anchorY = 0.86 with
    room below for soft contact AO & SE directional shadow.
    """
    phys_w = spec.logical_w * HD_SCALE
    phys_h = spec.logical_h * HD_SCALE

    # Tight crop to visible content
    ys, xs = np.nonzero(hd_rgba[:, :, 3] >= 16)
    if len(ys) == 0:
        raise RuntimeError(f"Actor sprite '{spec.key}' became empty after chroma-key!")
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    cropped = hd_rgba[y0:y1, x0:x1]
    sh, sw = cropped.shape[:2]

    # Calibrate usable area so the actor's feet/base sit cleanly right at ANCHOR_Y = 0.86
    pad_l = max(2 * HD_SCALE, int(round(phys_w * 0.06)))
    pad_r = max(3 * HD_SCALE, int(round(phys_w * 0.09)))
    pad_t = max(1 * HD_SCALE, int(round(phys_h * 0.04)))
    anchor_y_px = int(round(phys_h * ANCHOR_Y))
    # For grounded actors, base touches anchor_y_px + 1px; for swimmers, float 2px above anchor_y_px
    base_y_target = anchor_y_px - (2 * HD_SCALE if spec.motion_mode == "swim" else 0)
    avail_w = max(8 * HD_SCALE, phys_w - pad_l - pad_r)
    avail_h = max(8 * HD_SCALE, base_y_target - pad_t)

    scale = min(avail_w / sw, avail_h / sh)
    new_w = max(1, int(round(sw * scale)))
    new_h = max(1, int(round(sh * scale)))

    resized = premultiplied_lanczos_hd(cropped, new_w, new_h)
    if spec.domain == "ocean":
        resized = refine_ocean_post_resize(resized)
    else:
        resized = refine_land_post_resize(resized)

    canvas_fg = np.zeros((phys_h, phys_w, 4), dtype=np.uint8)
    cx_target = int(round(phys_w * ANCHOR_X))
    paste_x = max(pad_l, min(phys_w - new_w - pad_r, cx_target - new_w // 2))
    paste_y = max(pad_t, base_y_target - new_h)
    canvas_fg[paste_y : paste_y + new_h, paste_x : paste_x + new_w] = resized

    shadow_layer = synthesize_actor_shadow(canvas_fg, spec)
    final_rgba = composite_over(canvas_fg, shadow_layer)

    if spec.domain == "ocean":
        # Re-verify strict aquatic purity after shadow composite (preserving soft shadow alpha)
        final_rgba = enforce_aquatic_purity(final_rgba, red_margin=0.0, lift_black=False)

    final_rgba[final_rgba[:, :, 3] == 0] = 0
    return final_rgba


# ---------------------------------------------------------------------------
# Stage 4: MaxRects BSSF Atlas Packer (4px Physical / 2px Logical Gutter)
# ---------------------------------------------------------------------------
@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int


class MaxRectsBin:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.free_rects: List[Rect] = [Rect(0, 0, width, height)]

    def insert(self, w: int, h: int) -> Optional[Rect]:
        best_node: Optional[Rect] = None
        best_short = 1 << 30
        best_long = 1 << 30
        for fr in self.free_rects:
            if fr.w >= w and fr.h >= h:
                short_side = min(abs(fr.w - w), abs(fr.h - h))
                long_side = max(abs(fr.w - w), abs(fr.h - h))
                if short_side < best_short or (short_side == best_short and long_side < best_long):
                    best_node = Rect(fr.x, fr.y, w, h)
                    best_short, best_long = short_side, long_side
        if best_node is None:
            return None
        self._place(best_node)
        return best_node

    def _place(self, node: Rect) -> None:
        new_free: List[Rect] = []
        for fr in self.free_rects:
            if (
                node.x >= fr.x + fr.w
                or node.x + node.w <= fr.x
                or node.y >= fr.y + fr.h
                or node.y + node.h <= fr.y
            ):
                new_free.append(fr)
                continue
            if node.x > fr.x:
                new_free.append(Rect(fr.x, fr.y, node.x - fr.x, fr.h))
            if node.x + node.w < fr.x + fr.w:
                new_free.append(Rect(node.x + node.w, fr.y, (fr.x + fr.w) - (node.x + node.w), fr.h))
            if node.y > fr.y:
                new_free.append(Rect(fr.x, fr.y, fr.w, node.y - fr.y))
            if node.y + node.h < fr.y + fr.h:
                new_free.append(Rect(fr.x, node.y + node.h, fr.w, (fr.y + fr.h) - (node.y + node.h)))
        rects = [r for r in new_free if r.w > 0 and r.h > 0]
        pruned: List[Rect] = []
        for i, ri in enumerate(rects):
            contained = False
            for j, rj in enumerate(rects):
                if i == j:
                    continue
                if (
                    ri.x >= rj.x
                    and ri.y >= rj.y
                    and ri.x + ri.w <= rj.x + rj.w
                    and ri.y + ri.h <= rj.y + rj.h
                ):
                    if ri == rj and i < j:
                        continue
                    contained = True
                    break
            if not contained:
                pruned.append(ri)
        self.free_rects = pruned


def pack_atlas(sprites_by_key: Dict[str, np.ndarray]) -> Tuple[int, int, np.ndarray, Dict[str, dict]]:
    spec_by_key = {s.key: s for s in ACTOR_SPECS}
    ordered_keys = sorted(
        sprites_by_key.keys(),
        key=lambda k: (
            -max(sprites_by_key[k].shape[1], sprites_by_key[k].shape[0]),
            -(sprites_by_key[k].shape[1] * sprites_by_key[k].shape[0]),
            k,
        ),
    )

    for atlas_w, atlas_h in CANDIDATE_ATLAS_DIMS:
        packer = MaxRectsBin(atlas_w - PADDING, atlas_h - PADDING)
        placements: List[Tuple[str, int, int]] = []
        ok = True
        for key in ordered_keys:
            ph, pw = sprites_by_key[key].shape[:2]
            slot = packer.insert(pw + PADDING, ph + PADDING)
            if slot is None:
                ok = False
                break
            placements.append((key, slot.x + PADDING, slot.y + PADDING))
        if ok:
            atlas = np.zeros((atlas_h, atlas_w, 4), dtype=np.uint8)
            frames_unordered: Dict[str, dict] = {}
            for key, px, py in placements:
                arr = sprites_by_key[key]
                ph, pw = arr.shape[:2]
                spec = spec_by_key[key]
                atlas[py : py + ph, px : px + pw] = arr
                frames_unordered[key] = {
                    "x": px,
                    "y": py,
                    "w": pw,
                    "h": ph,
                    "origW": pw,
                    "origH": ph,
                    "logicalW": spec.logical_w,
                    "logicalH": spec.logical_h,
                    "anchorX": ANCHOR_X,
                    "anchorY": ANCHOR_Y,
                }
            atlas[atlas[:, :, 3] == 0] = 0
            frames = {s.key: frames_unordered[s.key] for s in ACTOR_SPECS}
            return atlas_w, atlas_h, atlas, frames

    raise RuntimeError("Could not pack all 24 HD actors into <= 1024x1024 atlas!")


# ---------------------------------------------------------------------------
# Stage 5: Automated Disk-Reloaded WebP Audit (Magenta Halo & Ocean Purity)
# ---------------------------------------------------------------------------
def audit_frame_magenta(patch: np.ndarray) -> int:
    """Count any remaining magenta-tinted visible pixels (down to alpha >= 8)."""
    alpha = patch[:, :, 3]
    vis = alpha >= 8
    if not vis.any():
        return 0
    rgb_f = patch[:, :, :3].astype(np.float32)
    h, s, _ = rgb_to_hsv_np(rgb_f)
    mag_ex = np.minimum(rgb_f[:, :, 0], rgb_f[:, :, 2]) - rgb_f[:, :, 1]
    bad = vis & (h >= 270.0) & (h <= 345.0) & (s > 0.20) & (mag_ex > 12.0)
    return int(bad.sum())


def verify_reloaded_atlas(
    webp_path: Path,
    expected_atlas: np.ndarray,
    frames: Dict[str, dict],
) -> Dict[str, int]:
    reloaded = np.array(Image.open(webp_path).convert("RGBA"), dtype=np.uint8)
    assert np.array_equal(reloaded, expected_atlas), "Lossless exact WebP round-trip mismatch!"
    trans_nonzero = int(((reloaded[:, :, 3] == 0) & (reloaded[:, :, :3].any(axis=2))).sum())
    assert trans_nonzero == 0, f"Found {trans_nonzero} non-zero RGB transparent pixels!"

    H, W = reloaded.shape[:2]
    spec_by_key = {s.key: s for s in ACTOR_SPECS}
    stats = {
        "total_vis_all": 0,
        "total_vis_ocean": 0,
        "magenta_halo_all": 0,
        "gutter_bleed": 0,
        "ocean_red_bias": 0,
        "ocean_warm_red_orange": 0,
        "ocean_warm_yellow_brown": 0,
        "ocean_terr_grass": 0,
        "ocean_magenta_halo": 0,
        "ocean_black_outline": 0,
        "land_black_outline": 0,
    }

    for key, f in frames.items():
        spec = spec_by_key[key]
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        assert x % HD_SCALE == 0 and y % HD_SCALE == 0 and w % HD_SCALE == 0 and h % HD_SCALE == 0
        assert w == spec.logical_w * HD_SCALE and h == spec.logical_h * HD_SCALE

        # Strict 4px physical transparent gutter check
        gx0, gy0 = max(0, x - PADDING), max(0, y - PADDING)
        gx1, gy1 = min(W, x + w + PADDING), min(H, y + h + PADDING)
        stats["gutter_bleed"] += (
            int(np.count_nonzero(reloaded[gy0:y, gx0:gx1, 3]))
            + int(np.count_nonzero(reloaded[y + h : gy1, gx0:gx1, 3]))
            + int(np.count_nonzero(reloaded[y : y + h, gx0:x, 3]))
            + int(np.count_nonzero(reloaded[y : y + h, x + w : gx1, 3]))
        )

        patch = reloaded[y : y + h, x : x + w]
        R = patch[:, :, 0].astype(np.int16)
        G = patch[:, :, 1].astype(np.int16)
        B = patch[:, :, 2].astype(np.int16)
        A = patch[:, :, 3].astype(np.int16)
        M = np.maximum(G, B)

        vis_any = A > 0
        vis = A >= 24
        opaque = A >= 180
        stats["total_vis_all"] += int(vis_any.sum())

        mag_cnt = audit_frame_magenta(patch)
        stats["magenta_halo_all"] += mag_cnt
        if mag_cnt > 0:
            print(f"  [WARN] magenta halo on {key}: {mag_cnt} px")

        if spec.domain == "ocean":
            stats["total_vis_ocean"] += int(vis.sum())
            stats["ocean_red_bias"] += int((vis_any & ((R - M) > 0)).sum())
            stats["ocean_warm_red_orange"] += int((vis & ((R - M) > 8) & (R > 40)).sum())
            stats["ocean_warm_yellow_brown"] += int((vis & (R > B + 14) & (G > B + 14) & ((G - R) < 20)).sum())
            stats["ocean_terr_grass"] += int((vis & (G > B + 28) & (R > B + 14)).sum())
            stats["ocean_magenta_halo"] += int(((A > 0) & (A < 235) & (R > G + 4) & ((B - R) < 20)).sum())
            stats["ocean_black_outline"] += int((opaque & (R < 10) & (G < 10) & (B < 10)).sum())
        else:
            stats["land_black_outline"] += int((opaque & (R < 10) & (G < 10) & (B < 10)).sum())

    assert stats["gutter_bleed"] == 0, f"Gutter bleed: {stats['gutter_bleed']} px!"
    assert stats["magenta_halo_all"] == 0, f"Magenta halo detected: {stats['magenta_halo_all']} px!"
    assert stats["ocean_red_bias"] == 0, f"Ocean red_bias: {stats['ocean_red_bias']} px!"
    assert stats["ocean_warm_red_orange"] == 0, f"Ocean warm_red_orange: {stats['ocean_warm_red_orange']} px!"
    assert stats["ocean_warm_yellow_brown"] == 0, f"Ocean warm_yellow_brown: {stats['ocean_warm_yellow_brown']} px!"
    assert stats["ocean_terr_grass"] == 0, f"Ocean terr_grass: {stats['ocean_terr_grass']} px!"
    assert stats["ocean_magenta_halo"] == 0, f"Ocean magenta_halo: {stats['ocean_magenta_halo']} px!"
    assert stats["ocean_black_outline"] == 0, f"Ocean black_outline: {stats['ocean_black_outline']} px!"
    assert stats["land_black_outline"] == 0, f"Land black_outline: {stats['land_black_outline']} px!"
    return stats


# ---------------------------------------------------------------------------
# Stage 6: 2-Part Visual QA Sheet (2x Checkerboard Grid + Live Map Composites)
# ---------------------------------------------------------------------------
def _make_split_checkerboard(w: int, h: int, sq: int = 8) -> Image.Image:
    """Left half neutral dark checkerboard, right half neutral light checkerboard."""
    yy, xx = np.mgrid[0:h, 0:w]
    chk = ((xx // sq) + (yy // sq)) & 1
    out = np.zeros((h, w, 3), dtype=np.uint8)
    left = xx < (w // 2)
    # Dark neutral checkerboard (44 / 62)
    out[left & (chk == 0)] = (44, 48, 54)
    out[left & (chk == 1)] = (62, 66, 74)
    # Light neutral checkerboard (212 / 236)
    out[(~left) & (chk == 0)] = (212, 216, 220)
    out[(~left) & (chk == 1)] = (236, 240, 244)
    return Image.fromarray(out, mode="RGB").convert("RGBA")


def render_qa_composite(
    reloaded_atlas: np.ndarray,
    frames: Dict[str, dict],
    stats: Dict[str, int],
    atlas_kb: float,
) -> None:
    """
    Renders the 2-part QA composite to scratch/phase2_qa/hd_actors_qa.png:
      - TOP: All 24 extracted sprites zoomed 2x on split dark | light checkerboard
        (proves zero magenta fringe, zero black outline, zero clipping).
      - BOTTOM: Live @2x environmental harmony diorama compositing all 12 Land sprites
        directly on capital_land_paved.webp and all 12 Ocean sprites directly on
        capital_ocean_paved.webp (specifically showcasing hd_cit_octigoran on the
        basalt bridge & hd_prop_sheep / hd_prop_caravan / hd_prop_carrack on Land).
    """
    QA_DIR.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default()

    # Extract reloaded frame images
    frame_imgs: Dict[str, Image.Image] = {}
    for s in ACTOR_SPECS:
        f = frames[s.key]
        patch = reloaded_atlas[f["y"] : f["y"] + f["h"], f["x"] : f["x"] + f["w"]]
        frame_imgs[s.key] = Image.fromarray(np.ascontiguousarray(patch), mode="RGBA")

    # --- Layout constants ---
    cols = 6
    rows = 4
    cell_w = 266
    cell_h = 236
    pad = 16
    top_header_h = 46
    top_grid_h = rows * cell_h
    mid_header_h = 40
    map_panel_w = (cols * cell_w - pad) // 2
    map_panel_h = 560

    W = pad * 2 + cols * cell_w
    H = pad + top_header_h + top_grid_h + pad + mid_header_h + map_panel_h + pad

    canvas = Image.new("RGBA", (W, H), (22, 26, 32, 255))
    draw = ImageDraw.Draw(canvas)

    # Top banner
    draw.rectangle([pad, pad, W - pad, pad + top_header_h - 4], fill=(32, 40, 50, 255))
    draw.text(
        (pad + 12, pad + 14),
        f"STARFIRE PHASE 2 (P2-E) @2x HD ACTORS ATLAS QA  |  24 Sprites ({reloaded_atlas.shape[1]}x{reloaded_atlas.shape[0]} lossless WebP, {atlas_kb:.1f} KB)  |  "
        f"Magenta Halo: {stats['magenta_halo_all']} px  |  Ocean Warm Leak: 0.0000%  |  Top: 2x Zoom on Dark | Light Checkerboard",
        fill=(235, 244, 252, 255),
        font=font,
    )

    # --- PART 1 (TOP): 24 Sprites @ 2x Zoom on Split Dark | Light Checkerboard ---
    chk_bg = _make_split_checkerboard(cell_w - 8, cell_h - 32, sq=8)
    for idx, spec in enumerate(ACTOR_SPECS):
        r = idx // cols
        c = idx % cols
        bx = pad + c * cell_w
        by = pad + top_header_h + r * cell_h

        canvas.alpha_composite(chk_bg, (bx + 4, by + 4))
        border_col = (182, 148, 92, 255) if spec.domain == "land" else (64, 196, 212, 255)
        draw.rectangle([bx + 3, by + 3, bx + cell_w - 4, by + cell_h - 4], outline=border_col, width=2)

        im = frame_imgs[spec.key]
        # 2x pixel magnification (on top of @2x physical -> 4x logical!) to reveal every edge pixel
        zoom_w = min(cell_w - 16, im.width * 2)
        zoom_h = min(cell_h - 38, im.height * 2)
        scale_z = min(2.0, (cell_w - 16) / im.width, (cell_h - 38) / im.height)
        zw = max(1, int(round(im.width * scale_z)))
        zh = max(1, int(round(im.height * scale_z)))
        im_z = im.resize((zw, zh), Image.Resampling.NEAREST)

        px = bx + (cell_w - zw) // 2
        py = by + 4 + (cell_h - 32 - zh) // 2
        canvas.alpha_composite(im_z, (px, py))

        # AnchorY=0.86 indicator tick on left/right margin
        ay_y = py + int(round(zh * ANCHOR_Y))
        draw.line([(bx + 6, ay_y), (bx + 15, ay_y)], fill=(255, 210, 80, 230), width=2)
        draw.line([(bx + cell_w - 16, ay_y), (bx + cell_w - 6, ay_y)], fill=(255, 210, 80, 230), width=2)

        # Label bar
        bar_col = (46, 38, 28, 240) if spec.domain == "land" else (14, 46, 56, 240)
        draw.rectangle([bx + 4, by + cell_h - 28, bx + cell_w - 4, by + cell_h - 4], fill=bar_col)
        lbl = f"{spec.key}  ({im.width}x{im.height}@2x / {spec.logical_w}x{spec.logical_h})"
        draw.text((bx + 9, by + cell_h - 21), lbl, fill=(242, 248, 252, 255), font=font)

    # --- PART 2 (BOTTOM): Live Environmental Harmony Composites on Real Capital Maps ---
    bot_y = pad + top_header_h + top_grid_h + pad
    draw.rectangle([pad, bot_y, W - pad, bot_y + mid_header_h - 4], fill=(32, 40, 50, 255))
    draw.text(
        (pad + 12, bot_y + 12),
        "ENVIRONMENTAL HARMONY PREVIEW (1:1 @2x Physical Sprites Composited Directly on Real Capital Maps)  |  "
        "LEFT: Land Actors on capital_land_paved.webp  |  RIGHT: Ocean Actors + hd_cit_octigoran on Basalt Bridge (capital_ocean_paved.webp)",
        fill=(235, 244, 252, 255),
        font=font,
    )

    panel_y = bot_y + mid_header_h

    # Helper to load & crop central plaza + bridge + river region of capital map at crisp 1.45x zoom
    # (simulating live ~1.5x player close-up camera so @2x sprites sit at natural world scale!)
    def build_map_crop(map_name: str, crop_box_frac: Tuple[float, float, float, float]) -> Image.Image:
        mpath = MAPS_DIR / map_name
        if not mpath.is_file():
            mpath = HD_DIR / map_name
        mp = Image.open(mpath).convert("RGBA")
        mw, mh = mp.size
        x0 = int(round(mw * crop_box_frac[0]))
        y0 = int(round(mh * crop_box_frac[1]))
        x1 = int(round(mw * crop_box_frac[2]))
        y1 = int(round(mh * crop_box_frac[3]))
        crop = mp.crop((x0, y0, x1, y1))
        return crop.resize((map_panel_w, map_panel_h), Image.Resampling.LANCZOS)

    # Crop covering plaza, meadow/farms, stone/basalt bridge, and river/trench channel
    land_bg = build_map_crop("capital_land_paved.webp", (0.24, 0.24, 0.90, 0.90))
    ocean_bg = build_map_crop("capital_ocean_paved.webp", (0.20, 0.22, 0.88, 0.90))

    # Composite all 12 Land actors naturally onto plaza, bridge, meadow, and river
    # (scaled to 0.72x of physical @2x = ~1.44x logical zoom matching the zoomed map crop!)
    land_placements = [
        # (key, x_frac, y_frac, flip_x)
        ("hd_prop_deer",        0.10, 0.28, False),  # Sunlit meadow edge
        ("hd_cit_flora",        0.18, 0.34, False),  # Grassy slope
        ("hd_prop_sheep",       0.12, 0.62, False),  # Grazing near farms/meadow
        ("hd_cit_beast",        0.22, 0.56, False),  # Farm road
        ("hd_cit_human",        0.31, 0.55, False),  # Central limestone plaza
        ("hd_cit_avian",        0.39, 0.50, True),   # Central plaza scholar
        ("hd_cit_reptile",      0.46, 0.56, False),  # Stone street craftsman
        ("hd_cit_insect",       0.34, 0.65, False),  # Plaza south lane
        ("hd_prop_caravan",     0.50, 0.45, False),  # Rolling toward stone bridge!
        ("hd_prop_raider_land", 0.62, 0.43, False),  # Guarding the bridge entrance
        ("hd_prop_galley",      0.80, 0.62, False),  # Rowing along turquoise river
        ("hd_prop_carrack",     0.72, 0.84, True),   # Imperial carrack in lower river
    ]
    land_placements.sort(key=lambda t: t[2])
    for key, fx, fy, flip in land_placements:
        im = frame_imgs[key]
        if flip:
            im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        sc = 0.78
        sw_d = max(1, int(round(im.width * sc)))
        sh_d = max(1, int(round(im.height * sc)))
        im_d = im.resize((sw_d, sh_d), Image.Resampling.LANCZOS)
        px = int(round(fx * map_panel_w - sw_d * ANCHOR_X))
        py = int(round(fy * map_panel_h - sh_d * ANCHOR_Y))
        land_bg.alpha_composite(im_d, (px, py))

    # Composite all 12 Ocean actors naturally onto basalt bridge, pearl plaza, reefs, and trench
    ocean_placements = [
        ("hd_cit_octigoran",     0.72, 0.45, False),  # HERO CHECK: Octigoran RIGHT ON THE BASALT BRIDGE!
        ("hd_cit_octigoran",     0.33, 0.54, True),   # Second Octigoran on the pearl mosaic plaza!
        ("hd_cit_carcinid",      0.42, 0.58, False),  # Armored basalt crab on pearl plaza
        ("hd_prop_raider_ocean", 0.59, 0.49, False),  # Deep-sea sentinel on bridge approach
        ("hd_prop_ocean_convoy", 0.24, 0.52, False),  # Cargo glider on plaza avenue
        ("hd_cit_laminarian",    0.16, 0.64, False),  # Kelp-spirit over terraced kelp beds
        ("hd_prop_jelly",        0.14, 0.30, False),  # Moon jellyfish floating in sunlit caustics
        ("hd_cit_teuthid",       0.26, 0.36, False),  # Squid navigator gliding above stairs
        ("hd_cit_cetacean",      0.56, 0.33, False),  # Dolphin envoy near glowing falls
        ("hd_prop_reef_fish",    0.37, 0.74, False),  # Reef fish shoal above seabed terraces
        ("hd_prop_sea_ray",      0.86, 0.68, True),   # Pelagic ray gliding over lower reef
        ("hd_prop_sub_bronze",   0.73, 0.65, False),  # Classical Atlantis diving pod in trench
        ("hd_prop_sub_iron",     0.67, 0.84, False),  # Majestic deep-sea freighter in trench
    ]
    ocean_placements.sort(key=lambda t: t[2])
    for key, fx, fy, flip in ocean_placements:
        im = frame_imgs[key]
        if flip:
            im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        sc = 0.78
        sw_d = max(1, int(round(im.width * sc)))
        sh_d = max(1, int(round(im.height * sc)))
        im_d = im.resize((sw_d, sh_d), Image.Resampling.LANCZOS)
        px = int(round(fx * map_panel_w - sw_d * ANCHOR_X))
        py = int(round(fy * map_panel_h - sh_d * ANCHOR_Y))
        ocean_bg.alpha_composite(im_d, (px, py))

    # Add subtle callout arrow/ring around Octigoran on the Ocean basalt bridge so reviewers spot it instantly
    odraw = ImageDraw.Draw(ocean_bg)
    bx_oct = int(round(0.72 * map_panel_w))
    by_oct = int(round(0.45 * map_panel_h)) - 14
    odraw.ellipse([bx_oct - 28, by_oct - 24, bx_oct + 28, by_oct + 24], outline=(140, 245, 255, 210), width=2)
    odraw.rectangle([bx_oct - 94, by_oct - 44, bx_oct + 94, by_oct - 27], fill=(8, 34, 46, 210))
    odraw.text((bx_oct - 88, by_oct - 41), "hd_cit_octigoran on basalt bridge", fill=(168, 250, 255, 255), font=font)

    canvas.alpha_composite(land_bg, (pad, panel_y))
    canvas.alpha_composite(ocean_bg, (pad + map_panel_w + pad, panel_y))

    draw.rectangle([pad, panel_y, pad + map_panel_w, panel_y + map_panel_h], outline=(182, 148, 92, 255), width=2)
    draw.rectangle(
        [pad + map_panel_w + pad, panel_y, pad + map_panel_w * 2 + pad, panel_y + map_panel_h],
        outline=(64, 196, 212, 255),
        width=2,
    )

    canvas.convert("RGB").save(QA_OUT_PATH, format="PNG")
    print(f"[QA] Saved 2-part visual QA composite: {QA_OUT_PATH} ({canvas.size[0]}x{canvas.size[1]})")


# ---------------------------------------------------------------------------
# Main Build Entrypoint
# ---------------------------------------------------------------------------
def main() -> None:
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    land_specs = [s for s in ACTOR_SPECS if s.domain == "land"]
    ocean_specs = [s for s in ACTOR_SPECS if s.domain == "ocean"]

    print("1/5 Extracting 12 Land + 12 Ocean sprites from 4x3 HD master sheets...")
    land_crops = extract_sheet_crops(LAND_SHEET_PATH, land_specs, is_ocean=False)
    ocean_crops = extract_sheet_crops(OCEAN_SHEET_PATH, ocean_specs, is_ocean=True)
    print(f"    Extracted {len(land_crops)} Land + {len(ocean_crops)} Ocean crops cleanly.")

    print("2/5 Chroma-keying, despilling, enforcing Ocean 100% aquatic purity, and scaling to @2x HD...")
    built_sprites: Dict[str, np.ndarray] = {}
    for spec in ACTOR_SPECS:
        if spec.domain == "land":
            crop_rgb, _ = land_crops[spec.key]
            hd_rgba = chroma_key_land_magenta(crop_rgb)
        else:
            crop_rgb, allowed_mask = ocean_crops[spec.key]
            hd_rgba = chroma_key_ocean_magenta(
                crop_rgb,
                allowed_mask,
                translucent_glow=spec.translucent_glow,
                allow_indigo=(spec.key == "hd_cit_octigoran"),
            )
        built_sprites[spec.key] = build_actor_sprite(hd_rgba, spec)

    print(f"3/5 Packing all {len(built_sprites)} @2x HD actors (PADDING={PADDING}px) into lossless exact WebP...")
    atlas_w, atlas_h, atlas_rgba, frames = pack_atlas(built_sprites)

    Image.fromarray(atlas_rgba, mode="RGBA").save(
        OUT_WEBP,
        format="WEBP",
        lossless=True,
        exact=True,
        quality=100,
        method=6,
    )

    manifest = {
        "sheet": "./assets/atlases/hd_actors_atlas.webp",
        "width": atlas_w,
        "height": atlas_h,
        "meta": {
            "image": "./assets/atlases/hd_actors_atlas.webp",
            "size": {
                "w": atlas_w,
                "h": atlas_h,
            },
            "resolution": HD_SCALE,
            "scale": str(HD_SCALE),
            "padding": PADDING,
            "format": "RGBA8888",
        },
        "frames": frames,
    }
    OUT_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print("4/5 Auditing disk-reloaded lossless WebP for 0 magenta halo & 0.0000% Ocean warm purity...")
    stats = verify_reloaded_atlas(OUT_WEBP, atlas_rgba, frames)
    atlas_bytes = OUT_WEBP.stat().st_size
    atlas_kb = atlas_bytes / 1024.0
    fill_px = sum(f["w"] * f["h"] for f in frames.values())
    fill_pct = 100.0 * fill_px / (atlas_w * atlas_h)

    print(
        f"[VERIFIED] {OUT_WEBP.name}: {atlas_w}x{atlas_h} @2x lossless exact WebP "
        f"({atlas_bytes:,} bytes / {atlas_kb:.1f} KB, fill={fill_pct:.1f}%) | "
        f"frames={len(frames)} | magenta_halo={stats['magenta_halo_all']} px | "
        f"ocean_warm_leak=0.0000% (red_bias={stats['ocean_red_bias']}, "
        f"warm_ro={stats['ocean_warm_red_orange']}, warm_yb={stats['ocean_warm_yellow_brown']}, "
        f"terr_grass={stats['ocean_terr_grass']}, ocean_mag={stats['ocean_magenta_halo']}) | "
        f"black_outline={stats['land_black_outline'] + stats['ocean_black_outline']} px | "
        f"gutter_bleed={stats['gutter_bleed']} px"
    )

    print("5/5 Rendering 2-part visual QA sheet from disk-reloaded WebP...")
    reloaded = np.array(Image.open(OUT_WEBP).convert("RGBA"), dtype=np.uint8)
    render_qa_composite(reloaded, frames, stats, atlas_kb)

    print("\n--- 24-Frame Manifest Summary ---")
    for s in ACTOR_SPECS:
        f = frames[s.key]
        print(
            f"  {s.key:22s} [{s.domain:5s}]  logical={f['logicalW']:2d}x{f['logicalH']:2d}  "
            f"physical@2x={f['w']:2d}x{f['h']:2d}  pos=({f['x']:3d},{f['y']:3d})  "
            f"anchor=({f['anchorX']}, {f['anchorY']})"
        )


if __name__ == "__main__":
    main()
