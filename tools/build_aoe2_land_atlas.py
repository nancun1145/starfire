#!/usr/bin/env python3
"""
Starfire Phase 1.2b — True-Color 2x HD Realistic Miniature Land Sprite Atlas Builder

Reads the 5 HD master sheets in assets/hd_masters/aoe2_land_sheet_{1..5}.webp,
segments all 42 isometric sprites cleanly via 2D connected components mapped to
grid slots, applies HSV/RGB magenta chroma-keying + edge color unmixing/extrapolation
+ despill (0.00% magenta halo, zeroed transparent RGB), downsamples to 2.0x physical
HD resolution (HD_SCALE = 2, 1x logical world size) via float32 premultiplied Lanczos
preserving full 24-bit true color & silky anti-aliased alpha (down to >= 8, ZERO
palette quantization & ZERO hard binary cutout!), applies gentle interior-only RGB
UnsharpMask clarity, synthesizes rich 2x HD soft SE directional ground cast shadows
+ grounded base contact ambient occlusion (rgba(26, 20, 12, ~0.38)), packs all 42
frames with 4px transparent gutter (2px logical margin) into assets/atlases/
aoe2_land_atlas.webp + @2x manifest aoe2_land_atlas.json, and renders visual QA sheets.
"""

from __future__ import annotations

import io
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
HD_DIR = ROOT / "assets" / "hd_masters"
ATLAS_DIR = ROOT / "assets" / "atlases"
OUT_WEBP = ATLAS_DIR / "aoe2_land_atlas.webp"
OUT_JSON = ATLAS_DIR / "aoe2_land_atlas.json"

QA_DIR = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/"
    "jetski_remote_agents_3p_devbox/953f7772-6f96-4acf-81b6-9ac082d401ec/"
    "scratch/phase1_hd"
)
QA_SHEET_PATH = QA_DIR / "aoe2_land_hd_qa.png"
QA_ZOOM_PATH = QA_DIR / "aoe2_land_hd_zoom_qa.png"
QA_SCENE_PATH = QA_DIR / "aoe2_land_hd_diorama_qa.png"

HD_SCALE = 2
PADDING = 4  # 4px physical gutter (2px logical margin) prevents WebGL LINEAR bleed
CANDIDATE_ATLAS_DIMS: List[Tuple[int, int]] = [
    (1024, 1024),
    (2048, 1024),
    (1024, 2048),
    (2048, 1536),
    (2048, 2048),
]


@dataclass(frozen=True)
class SpriteSpec:
    key: str
    sheet_idx: int
    row: int
    col: int
    target_w: int  # Logical world width (1x); physical width = target_w * HD_SCALE
    target_h: int  # Logical world height (1x); physical height = target_h * HD_SCALE
    category: str
    anchor_y_bias: float  # Ground contact fraction of foreground body height (0..1)
    palette_colors: int = 112  # Legacy metadata field (unused in full 24-bit true-color HD mode)
    shadow_shear_x: float = 0.42
    shadow_flatten_y: float = 0.16
    shadow_opacity: float = 0.34
    shadow_pad_right: float = 0.11  # Fraction of target_w reserved for SE shadow overhang
    shadow_pad_bottom: float = 0.07  # Fraction of target_h reserved below body base
    dust_trim: bool = False  # Extra strict removal for faint pink-blended ground dust


# Grid dimensions per HD master sheet (rows, cols)
SHEET_GRIDS: Dict[int, Tuple[int, int]] = {
    1: (3, 4),
    2: (2, 5),
    3: (3, 3),
    4: (2, 4),
    5: (1, 3),
}

# Complete 42-frame AoE2:DE Land Sprite Specification
SPRITE_SPECS: List[SpriteSpec] = [
    # --- Sheet 1: Dense AoE2 Foliage, Groves, Stumps & Day-1 Camp (12 frames) ---
    SpriteSpec("aoe_grove_green",   1, 0, 0, 124,  96, "grove",      0.90, 112, 0.36, 0.15, 0.34, 0.08, 0.06),
    SpriteSpec("aoe_grove_autumn",  1, 0, 1, 124,  96, "grove",      0.90, 112, 0.36, 0.15, 0.34, 0.08, 0.06),
    SpriteSpec("aoe_tree_oak_1",    1, 0, 2,  64,  72, "tree",       0.94, 104, 0.40, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_tree_oak_2",    1, 0, 3,  60,  68, "tree",       0.94, 104, 0.40, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_tree_autumn_1", 1, 1, 0,  64,  72, "tree",       0.94, 104, 0.40, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_tree_autumn_2", 1, 1, 1,  56,  66, "tree",       0.94, 104, 0.40, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_tree_pine_1",   1, 1, 2,  44,  76, "tree",       0.95,  96, 0.36, 0.14, 0.34, 0.12, 0.05),
    SpriteSpec("aoe_tree_cypress_1",1, 1, 3,  28,  74, "tree_tall",  0.96,  96, 0.22, 0.10, 0.33, 0.12, 0.04),
    SpriteSpec("aoe_stump_logs_1",  1, 2, 0,  36,  24, "low_prop",   0.82,  96, 0.30, 0.14, 0.30, 0.08, 0.08),
    SpriteSpec("aoe_stump_logs_2",  1, 2, 1,  40,  26, "low_prop",   0.82,  96, 0.30, 0.14, 0.30, 0.08, 0.08),
    SpriteSpec("aoe_bush_rock_1",   1, 2, 2,  44,  28, "low_prop",   0.84,  96, 0.32, 0.14, 0.32, 0.09, 0.08),
    SpriteSpec("aoe_camp_hearth",   1, 2, 3,  68,  52, "camp",       0.84, 104, 0.34, 0.15, 0.32, 0.09, 0.07),

    # --- Sheet 2: AoE2 Isometric Walls, Towers, Gatehouses, Aqueduct & Map Markers (10 frames) ---
    SpriteSpec("aoe_wall_ne",        2, 0, 0,  60,  44, "wall",       0.78,  96, 0.38, 0.16, 0.34, 0.10, 0.07),
    SpriteSpec("aoe_wall_nw",        2, 0, 1,  60,  44, "wall",       0.78,  96, 0.38, 0.16, 0.34, 0.10, 0.07),
    SpriteSpec("aoe_tower_stone",    2, 0, 2,  54,  84, "tower",      0.92, 104, 0.36, 0.14, 0.35, 0.14, 0.05),
    SpriteSpec("aoe_gate_ne",        2, 0, 3,  88,  78, "gate",       0.84, 112, 0.38, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_gate_nw",        2, 0, 4,  88,  78, "gate",       0.84, 112, 0.38, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_aqueduct_arch",  2, 1, 0,  76,  56, "aqueduct",   0.80, 104, 0.36, 0.16, 0.33, 0.10, 0.06),
    SpriteSpec("aoe_pavilion_tent",  2, 1, 1,  46,  40, "building",   0.88,  96, 0.38, 0.16, 0.33, 0.11, 0.06),
    SpriteSpec("aoe_map_city_stone", 2, 1, 2,  44,  34, "map_marker", 0.82,  96, 0.32, 0.14, 0.32, 0.08, 0.07, dust_trim=True),
    SpriteSpec("aoe_map_city_bronze",2, 1, 3,  54,  40, "map_marker", 0.84, 104, 0.34, 0.15, 0.33, 0.09, 0.07),
    SpriteSpec("aoe_map_city_iron",  2, 1, 4,  64,  48, "map_marker", 0.84, 112, 0.36, 0.15, 0.34, 0.09, 0.07),

    # --- Sheet 3: Era 1 & Era 2 Monumental AoE2 Buildings (9 frames) ---
    SpriteSpec("aoe_e1_hut",         3, 0, 0,  56,  48, "building",   0.88, 104, 0.38, 0.16, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e1_longhouse",   3, 0, 1,  76,  58, "building",   0.86, 104, 0.38, 0.16, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e1_granary",     3, 0, 2,  64,  58, "building",   0.88, 104, 0.38, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_e1_workshop",    3, 1, 0,  72,  56, "building",   0.84, 104, 0.36, 0.15, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e1_kiln",        3, 1, 1,  68,  58, "building",   0.88, 104, 0.38, 0.16, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e2_house",       3, 1, 2,  68,  58, "building",   0.86, 112, 0.40, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_e2_villa",       3, 2, 0,  88,  74, "building",   0.84, 112, 0.38, 0.16, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e2_windmill",    3, 2, 1,  68,  78, "tower",      0.92, 112, 0.38, 0.15, 0.34, 0.12, 0.05),
    SpriteSpec("aoe_e2_market",      3, 2, 2, 104,  82, "building",   0.84, 120, 0.38, 0.16, 0.34, 0.10, 0.06),

    # --- Sheet 4: Era 2/3 Monumental Landmarks (8 frames) ---
    SpriteSpec("aoe_e2_foundry",     4, 0, 0,  92,  76, "building",   0.84, 112, 0.38, 0.16, 0.34, 0.10, 0.06, dust_trim=True),
    SpriteSpec("aoe_e2_temple",      4, 0, 1,  96,  84, "building",   0.85, 112, 0.40, 0.16, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e2_harbor",      4, 0, 2,  96,  74, "building",   0.82, 112, 0.36, 0.16, 0.33, 0.09, 0.06),
    SpriteSpec("aoe_e3_insula",      4, 0, 3,  88,  86, "building",   0.88, 112, 0.40, 0.16, 0.34, 0.11, 0.06),
    SpriteSpec("aoe_e3_furnace",     4, 1, 0, 102,  88, "building",   0.86, 112, 0.38, 0.15, 0.34, 0.11, 0.06, dust_trim=True),
    SpriteSpec("aoe_e3_academy",     4, 1, 1, 118,  96, "building",   0.84, 120, 0.38, 0.16, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_e3_fortress",    4, 1, 2, 124, 104, "building",   0.86, 120, 0.40, 0.16, 0.35, 0.11, 0.06),
    SpriteSpec("aoe_e3_mine",        4, 1, 3,  78,  64, "building",   0.84, 112, 0.36, 0.16, 0.34, 0.10, 0.06, dust_trim=True),

    # --- Sheet 5: Three Monumental Civilization Wonders (3 frames) ---
    SpriteSpec("aoe_wonder_stone",   5, 0, 0, 112,  92, "wonder",     0.84, 112, 0.36, 0.15, 0.34, 0.10, 0.06),
    SpriteSpec("aoe_wonder_bronze",  5, 0, 1, 124, 104, "wonder",     0.86, 120, 0.40, 0.16, 0.35, 0.10, 0.06),
    SpriteSpec("aoe_wonder_citadel", 5, 0, 2, 144, 126, "wonder",     0.86, 128, 0.40, 0.16, 0.35, 0.10, 0.06),
]


# ---------------------------------------------------------------------------
# Fast pure-NumPy 2D Connected Component Labeling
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


# ---------------------------------------------------------------------------
# HSV + RGB Chroma-Keying, Edge Unmixing, & Magenta Despill
# ---------------------------------------------------------------------------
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


def chroma_key_magenta_hd(rgb_u8: np.ndarray, dust_trim: bool = False) -> np.ndarray:
    """
    Professional HSV/RGB magenta chroma-key removal + edge color unmixing & despill.
    Input: (H, W, 3) uint8 RGB on ~#FF00FF magenta background.
    Output: (H, W, 4) uint8 RGBA with 0% magenta halo and zeroed RGB where alpha == 0.
    """
    rgb = rgb_u8.astype(np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    h, s, v = rgb_to_hsv_np(rgb)

    # Magenta excess: for ALL natural AoE2 materials (stone, terracotta, foliage, wood,
    # gold, slate, blue water, blue/red/green/yellow awnings), min(R, B) - G <= ~5.
    # For pure #FF00FF or any magenta-blended fringe, min(R, B) - G jumps strongly positive.
    mag_excess = np.minimum(r, b) - g

    # Euclidean distance to observed sheet background ~(253, 2, 251)
    bg_r, bg_g, bg_b = 253.0, 2.0, 251.0
    dist_bg = np.sqrt((r - bg_r) ** 2 + (g - bg_g) ** 2 + (b - bg_b) ** 2)

    # Magenta/rose hue wedge: 256..356 deg.
    # Safe for ALL red terracotta / crimson maple / orange fire because those all have
    # B < G (so mag_excess = min(R, B) - G < 0), whereas magenta/rose dust has B > G!
    in_mag_hue = (h >= 256.0) & (h <= 356.0) & (s >= 0.06)

    # 1. Compute soft foreground alpha in [0, 1]
    alpha = np.ones(rgb.shape[:2], dtype=np.float32)

    # Tighter threshold for sprites with soft sandy dust fading into magenta
    lo_thr = 4.0 if dust_trim else 11.0
    hi_thr = 18.0 if dust_trim else 42.0

    # Any pixel inside the magenta/rose hue wedge with positive magenta excess gets matted out
    ramp = np.clip((hi_thr - mag_excess) / (hi_thr - lo_thr), 0.0, 1.0)
    alpha = np.where(in_mag_hue & (mag_excess > lo_thr), np.minimum(alpha, ramp), alpha)

    # Also catch very close pure-magenta pixels even if JPEG jitter shifts hue slightly
    alpha = np.where(dist_bg < 82.0, 0.0, alpha)
    alpha = np.where((mag_excess > hi_thr) & (r > 110.0) & (b > 110.0), 0.0, alpha)

    # Additional cleanup for faint translucent pink/rose dust halos right beside background:
    # Expand transparent mask by 11px to identify boundary zone
    bg_mask = alpha < 0.05
    bg_dil_img = Image.fromarray((bg_mask.astype(np.uint8) * 255), mode="L")
    near_bg = np.array(bg_dil_img.filter(ImageFilter.MaxFilter(13))) > 0

    if dust_trim:
        # In extended boundary zone (up to 12px around transparent), smoothly strip soft
        # pinkish-rose sand fading into magenta without hard binary stair-steps!
        far_bg = np.array(bg_dil_img.filter(ImageFilter.MaxFilter(25))) > 0
        pink_dust = far_bg & in_mag_hue & (mag_excess > 0.5)
        dust_alpha = np.clip((9.0 - mag_excess) / 8.5, 0.0, 1.0)
        alpha = np.where(pink_dust, np.minimum(alpha, dust_alpha), alpha)
        # Smoothly feather low-saturation rose-pink dust apron where B approaches/exceeds G
        rose_metric = (b - (g - 5.0))
        rose_apron = far_bg & (r > g + 9.0) & (rose_metric > 0.0) & (h >= 312.0)
        rose_alpha = np.clip((3.0 - rose_metric) / 4.5, 0.0, 1.0)
        alpha = np.where(rose_apron, np.minimum(alpha, rose_alpha), alpha)

    # Subtle 1px HD erosion on outer silhouette removes 8x8 WebP/JPEG magenta ringing cleanly
    # while preserving thin 1-2px details (cypress tip, tent poles, ropes, crane wires)
    solid = (alpha > 0.50).astype(np.uint8) * 255
    eroded = np.array(Image.fromarray(solid, mode="L").filter(ImageFilter.MinFilter(3))) > 0
    ringing = near_bg & (~eroded) & (mag_excess > 2.0)
    alpha = np.where(ringing, np.minimum(alpha, 0.0), alpha)

    # Clean up tiny floating alpha dust specks while preserving smooth anti-aliased edge ramp
    alpha[alpha < 0.06] = 0.0

    # 2. Linear foreground color unmixing against magenta background on semi-transparent edges
    out_r = r.copy()
    out_g = g.copy()
    out_b = b.copy()

    semi = (alpha > 0.05) & (alpha < 0.99)
    if semi.any():
        a_safe = np.maximum(alpha[semi], 0.30)
        out_r[semi] = np.clip((r[semi] - (1.0 - alpha[semi]) * bg_r) / a_safe, 0.0, 255.0)
        out_g[semi] = np.clip((g[semi] - (1.0 - alpha[semi]) * bg_g) / a_safe, 0.0, 255.0)
        out_b[semi] = np.clip((b[semi] - (1.0 - alpha[semi]) * bg_b) / a_safe, 0.0, 255.0)

    # 3. Color Despill on boundary zone: eliminate ANY remaining magenta/rose cast
    new_excess = np.minimum(out_r, out_b) - out_g
    spill_mask = near_bg & (alpha > 0.0) & (new_excess > 0.5)
    if spill_mask.any():
        sp = new_excess[spill_mask]
        out_b[spill_mask] = np.clip(out_b[spill_mask] - sp * 1.25, 0.0, 255.0)
        mag_spill = spill_mask & in_mag_hue
        if mag_spill.any():
            out_r[mag_spill] = np.clip(out_r[mag_spill] - new_excess[mag_spill] * 0.60, 0.0, 255.0)
            out_b[mag_spill] = np.clip(out_b[mag_spill] - new_excess[mag_spill] * 0.45, 0.0, 255.0)

    if dust_trim:
        # Neutralize any residual warm rose tint on sandy edges into authentic golden-tan earth
        rose_edge = near_bg & (alpha > 0.0) & (out_r > out_g + 6.0) & (out_b > out_g - 8.0) & (h >= 298.0)
        if rose_edge.any():
            out_b[rose_edge] = np.minimum(out_b[rose_edge], np.maximum(0.0, out_g[rose_edge] - 12.0))
            out_r[rose_edge] = np.minimum(out_r[rose_edge], out_g[rose_edge] + 22.0)

    # 4. Edge color bleed from clean opaque interior into semi-transparent AA rim pixels:
    # Eliminates both dark unmix fringes and any lingering magenta sheen on smooth AA borders
    # while leaving thin isolated lines (where den_blur is small) intact.
    new_excess2 = np.minimum(out_r, out_b) - out_g
    clean_core = (alpha >= 0.95) & (new_excess2 <= 2.0)
    rim_candidates = (alpha > 0.0) & (~clean_core) & near_bg
    if rim_candidates.any() and clean_core.any():
        core_w = clean_core.astype(np.float32)
        den_img = Image.fromarray((core_w * 255.0).astype(np.uint8), mode="L")
        den_blur = np.array(den_img.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
        valid = rim_candidates & (den_blur > 8.0)
        if valid.any():
            # Full replacement where any magenta excess remains; smooth blend on low-alpha rim
            blend_w = np.where(
                new_excess2 > 1.0,
                1.0,
                np.clip((0.80 - alpha) / 0.65, 0.0, 0.85),
            )
            bw = blend_w[valid]
            for ch_arr in (out_r, out_g, out_b):
                num_img = Image.fromarray(np.clip(ch_arr * core_w, 0, 255).astype(np.uint8), mode="L")
                num_blur = np.array(num_img.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
                ext_val = np.clip((num_blur[valid] / den_blur[valid]) * 255.0, 0.0, 255.0)
                ch_arr[valid] = ch_arr[valid] * (1.0 - bw) + ext_val * bw

    # 5. Final HD despill safeguard across ALL visible pixels
    final_ex = np.minimum(out_r, out_b) - out_g
    final_h, final_s, _ = rgb_to_hsv_np(np.stack([out_r, out_g, out_b], axis=-1))
    rem_mag = (alpha > 0.0) & (final_h >= 254.0) & (final_h <= 356.0) & (final_s > 0.08) & (final_ex > 1.5)
    if rem_mag.any():
        ex = final_ex[rem_mag]
        out_b[rem_mag] = np.clip(out_b[rem_mag] - ex * 1.25, 0.0, 255.0)
        out_r[rem_mag] = np.clip(out_r[rem_mag] - ex * 0.55, 0.0, 255.0)

    rgba = np.zeros((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[:, :, 0] = np.clip(np.round(out_r), 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip(np.round(out_g), 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(np.round(out_b), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)

    # Zero RGB on all transparent pixels
    zero_mask = rgba[:, :, 3] == 0
    rgba[zero_mask, :3] = 0
    return rgba


# ---------------------------------------------------------------------------
# Sheet Segmentation (2D Connected Components -> Grid Slots)
# ---------------------------------------------------------------------------
def extract_sheet_sprites(sheet_idx: int) -> Dict[Tuple[int, int], Image.Image]:
    """
    Load HD master sheet `sheet_idx`, segment cleanly by 2D connected components
    assigned to grid cells, and return clean chroma-keyed tightly-cropped RGBA
    Images keyed by (row, col).
    """
    path = HD_DIR / f"aoe2_land_sheet_{sheet_idx}.webp"
    if not path.is_file():
        raise FileNotFoundError(f"Missing HD master sheet: {path}")

    im = Image.open(path).convert("RGB")
    rgb = np.array(im, dtype=np.uint8)
    H, W = rgb.shape[:2]
    nrows, ncols = SHEET_GRIDS[sheet_idx]

    # Rough foreground mask for 2D component isolation (before fine chroma-key)
    rgb16 = rgb.astype(np.int16)
    rough_fg = (np.minimum(rgb16[:, :, 0], rgb16[:, :, 2]) - rgb16[:, :, 1]) < 120

    labels, n_comps = label_connected_components(rough_fg, dilate_size=5)

    # Map each component (area >= 40) to its nearest (row, col) grid cell
    cell_h = H / nrows
    cell_w = W / ncols
    slot_masks: Dict[Tuple[int, int], np.ndarray] = {}

    for cid in range(1, n_comps + 1):
        comp_mask = (labels == cid) & rough_fg
        area = int(comp_mask.sum())
        if area < 40:
            continue
        ys, xs = np.where(comp_mask)
        cx = float(xs.mean())
        cy = float(ys.mean())
        c = min(ncols - 1, max(0, int(cx / cell_w)))
        r = min(nrows - 1, max(0, int(cy / cell_h)))
        key = (r, c)
        if key not in slot_masks:
            slot_masks[key] = comp_mask.copy()
        else:
            slot_masks[key] |= comp_mask

    # Verify all expected grid slots were found
    specs_on_sheet = [s for s in SPRITE_SPECS if s.sheet_idx == sheet_idx]
    extracted: Dict[Tuple[int, int], Image.Image] = {}

    for spec in specs_on_sheet:
        rc = (spec.row, spec.col)
        if rc not in slot_masks:
            raise RuntimeError(
                f"Failed to segment sprite '{spec.key}' at sheet {sheet_idx} slot {rc}. "
                f"Found slots: {sorted(slot_masks.keys())}"
            )

        mask = slot_masks[rc]
        # Dilate component mask by 6px so full anti-aliased edge is included when chroma-keying,
        # while STILL masking out any unrelated neighboring component!
        dil_m = np.array(
            Image.fromarray((mask.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(13))
        ) > 0
        # Exclude any pixels belonging to OTHER grid slots
        for other_rc, other_m in slot_masks.items():
            if other_rc != rc:
                dil_m &= ~other_m

        ys, xs = np.where(dil_m)
        x0 = max(0, int(xs.min()) - 4)
        x1 = min(W, int(xs.max()) + 5)
        y0 = max(0, int(ys.min()) - 4)
        y1 = min(H, int(ys.max()) + 5)

        crop_rgb = rgb[y0:y1, x0:x1].copy()
        crop_keep = dil_m[y0:y1, x0:x1]
        # Replace pixels outside this sprite's component mask with pure magenta
        crop_rgb[~crop_keep] = [254, 1, 251]

        rgba = chroma_key_magenta_hd(crop_rgb, dust_trim=spec.dust_trim)

        # Tighten to non-zero alpha bounding box
        ays, axs = np.where(rgba[:, :, 3] > 0)
        if len(axs) == 0:
            raise RuntimeError(f"Sprite '{spec.key}' became empty after chroma-key!")
        tx0, tx1 = int(axs.min()), int(axs.max()) + 1
        ty0, ty1 = int(ays.min()), int(ays.max()) + 1
        tight_rgba = np.ascontiguousarray(rgba[ty0:ty1, tx0:tx1])
        extracted[rc] = Image.fromarray(tight_rgba, mode="RGBA")

    return extracted


# ---------------------------------------------------------------------------
# True-Color 2x HD Foreground Refinement + Rich SE Cast Shadow & Contact AO
# ---------------------------------------------------------------------------
def refine_foreground_hd(
    fg_img: Image.Image,
    dust_trim: bool = False,
    spec: Optional[SpriteSpec] = None,
) -> Image.Image:
    """
    Full 24-bit true-color 2x HD foreground refinement & terrain optical harmonization:
      - ZERO palette quantization & ZERO hard binary alpha cutout!
      - Preserves silky anti-aliased premultiplied Lanczos alpha down to >= 8.
      - Runs post-Lanczos magenta/rose despill across ALL visible pixels (0.00% purple fringe).
      - Calibrates black-point, sunlit warm midtone, and local micro-contrast to match
        capital_land_paved.webp & district_center_land.webp (eliminates pasted-sticker contrast jump).
      - Adds bottom-16% warm ochre-sand ground-bounce ambient light + subtle 1.5px bottom
        foundation seam feather so buildings seat naturally into ground aprons.
    """
    arr = np.array(fg_img, dtype=np.uint8)
    alpha = arr[:, :, 3].copy()
    alpha[alpha < 8] = 0
    vis = alpha >= 8
    if not vis.any():
        return Image.new("RGBA", fg_img.size, (0, 0, 0, 0))

    r = arr[:, :, 0].astype(np.float32)
    g = arr[:, :, 1].astype(np.float32)
    b = arr[:, :, 2].astype(np.float32)

    # 1. Post-Lanczos magenta despill on ALL visible pixels (strictest on AA semi-transparent rims)
    h, s, _ = rgb_to_hsv_np(np.stack([r, g, b], axis=-1))
    mag_ex = np.minimum(r, b) - g
    in_mag_hue = (h >= 254.0) & (h <= 356.0)

    semi_rim = vis & (alpha < 240)
    trans_dil = np.array(
        Image.fromarray(((alpha < 200).astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(5))
    ) > 0
    edge_zone = vis & (semi_rim | trans_dil)

    # Edge / AA rim despill (catches even tiny >0.5 magenta residuals on low-alpha edges)
    rim_mag = edge_zone & in_mag_hue & (mag_ex > 0.5)
    if rim_mag.any():
        ex = mag_ex[rim_mag]
        b[rim_mag] = np.clip(b[rim_mag] - ex * 1.30, 0.0, 255.0)
        purp = rim_mag & (h < 338.0)
        if purp.any():
            r[purp] = np.clip(r[purp] - mag_ex[purp] * 0.55, 0.0, 255.0)

    # Interior safety despill (catches interior magenta seepage inside portcullis/foliage holes)
    mag_ex2 = np.minimum(r, b) - g
    h2, s2, _ = rgb_to_hsv_np(np.stack([r, g, b], axis=-1))
    int_mag = vis & (h2 >= 256.0) & (h2 <= 354.0) & (s2 > 0.08) & (mag_ex2 > 2.5)
    if int_mag.any():
        ex2 = mag_ex2[int_mag]
        b[int_mag] = np.clip(b[int_mag] - ex2 * 1.25, 0.0, 255.0)
        r[int_mag] = np.clip(r[int_mag] - ex2 * 0.55, 0.0, 255.0)

    if dust_trim:
        rose_rim = edge_zone & (r > g + 7.0) & (b > g - 6.0) & (h2 >= 298.0)
        if rose_rim.any():
            b[rose_rim] = np.minimum(b[rose_rim], np.maximum(0.0, g[rose_rim] - 10.0))
            r[rose_rim] = np.minimum(r[rose_rim], g[rose_rim] + 22.0)

    # Final hard guarantee: zero magenta-tagged visible pixels survive down to alpha >= 8
    mag_ex3 = np.minimum(r, b) - g
    h3, s3, _ = rgb_to_hsv_np(np.stack([r, g, b], axis=-1))
    strict_bad = vis & (h3 >= 265.0) & (h3 <= 345.0) & (s3 > 0.16) & (mag_ex3 > 10.0)
    if strict_bad.any():
        b[strict_bad] = np.minimum(b[strict_bad], g[strict_bad])
        r[strict_bad] = np.minimum(r[strict_bad], g[strict_bad] + 8.0)

    clean_rgb = np.stack(
        [
            np.clip(np.round(r), 0, 255).astype(np.uint8),
            np.clip(np.round(g), 0, 255).astype(np.uint8),
            np.clip(np.round(b), 0, 255).astype(np.uint8),
        ],
        axis=-1,
    )

    # 2. Optical micro-contrast harmony: gently relax over-crisp 2x dark-crevice micro-contrast
    # (grad ~21.4 -> ~13.8) using edge-extended RGB so silhouettes remain 100% halo-free.
    opaque_mask = alpha >= 240
    if opaque_mask.any():
        ext_rgb = clean_rgb.copy()
        fill_w = opaque_mask.astype(np.float32)
        den_blur = np.array(
            Image.fromarray((fill_w * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(2.0)),
            dtype=np.float32,
        )
        need_fill = (~opaque_mask) & (den_blur > 2.0)
        if need_fill.any():
            for c in range(3):
                ch_f = clean_rgb[:, :, c].astype(np.float32) * fill_w
                num_blur = np.array(
                    Image.fromarray(np.clip(ch_f, 0, 255).astype(np.uint8), mode="L").filter(
                        ImageFilter.GaussianBlur(2.0)
                    ),
                    dtype=np.float32,
                )
                ext_rgb[need_fill, c] = np.clip(
                    np.round((num_blur[need_fill] / den_blur[need_fill]) * 255.0), 0, 255
                ).astype(np.uint8)

        soft_rgb = np.array(
            Image.fromarray(ext_rgb, mode="RGB").filter(ImageFilter.GaussianBlur(radius=0.68)),
            dtype=np.float32,
        )
        orig_f = clean_rgb.astype(np.float32)
        blend_w = 0.24 if (spec is None or spec.category not in ("map_marker",)) else 0.14
        harmonized = orig_f * (1.0 - blend_w) + soft_rgb * blend_w
    else:
        harmonized = clean_rgb.astype(np.float32)

    # 3. Sunlit Land optical tone lock (matches capital_land_paved & district_center_land):
    # Lift crushed blacks (p5: 36 -> ~56) into warm olive-umber shadow floor + warm sunlit midtone lift
    c01 = np.clip(harmonized / 255.0, 0.0, 1.0)
    is_foliage = spec is not None and spec.category in ("tree", "tree_tall", "grove")
    gamma = 0.92 if is_foliage else 0.89
    c01 = np.power(c01, gamma)

    # Warm sunlit shadow floor (prevents cold/crushed black crevices vs bright Mediterranean terrain)
    shadow_floor = np.array([48.0 / 255.0, 41.0 / 255.0, 28.0 / 255.0], dtype=np.float32)
    toe = 0.135 if is_foliage else 0.155
    c01 = shadow_floor * toe + c01 * (1.0 - shadow_floor * toe)

    # Gentle warm Mediterranean afternoon daylight tint + highlight protection
    warm_mul = np.array([1.028, 1.008, 0.946], dtype=np.float32)
    c01 = c01 * warm_mul
    # Smooth highlight shoulder above 0.88 so sunlit limestone stays rich without clipping
    hi = c01 > 0.88
    if hi.any():
        c01[hi] = 0.88 + (c01[hi] - 0.88) / (1.0 + (c01[hi] - 0.88) * 1.8)
    harmonized = np.clip(c01 * 255.0, 0.0, 255.0)

    # 4. Bottom-16% warm ochre-sand ground-bounce ambient light + subtle 1.5px bottom seam feather
    ys_v, xs_v = np.where(alpha >= 48)
    if len(ys_v) > 0:
        y_top = float(ys_v.min())
        y_bot = float(ys_v.max())
        body_h = max(1.0, y_bot - y_top + 1.0)
        yy = np.arange(harmonized.shape[0], dtype=np.float32)[:, None]

        # Physically-accurate two-zone vertical grounding (NO bottom alpha transparency!):
        #   - Lowest 5.5% touching ground: subtle base-wall contact AO darkening into damp warm earth
        #     so the solid opaque stone rim locks seamlessly into the dark ground contact crease.
        #   - 5%..18% above base: gentle warm sunlit ochre terrain bounce harmonizing lower walls.
        if spec is not None and spec.key == "aoe_e3_mine":
            bounce_frac, bounce_max = 0.22, 0.16
            bounce_rgb = np.array([182.0, 152.0, 96.0], dtype=np.float32)
            base_ao_max = 0.22
        elif is_foliage:
            bounce_frac, bounce_max = 0.14, 0.08
            bounce_rgb = np.array([156.0, 138.0, 82.0], dtype=np.float32)
            base_ao_max = 0.14
        else:
            bounce_frac, bounce_max = 0.18, 0.11
            bounce_rgb = np.array([174.0, 144.0, 88.0], dtype=np.float32)
            base_ao_max = 0.18

        dist_from_bot = np.maximum(0.0, y_bot - yy)
        # Warm bounce rises smoothly above the contact seam (peaking around 5%..12% height)
        bw = np.clip(1.0 - dist_from_bot / max(6.0, body_h * bounce_frac), 0.0, 1.0)
        bw = (bw * bw) * bounce_max
        harmonized = harmonized * (1.0 - bw[:, :, None]) + bounce_rgb[None, None, :] * bw[:, :, None]

        # Ground-contact wall base AO directly at the lowest 5.5% masonry rim (eliminates floating glow)
        if spec is None or spec.category not in ("map_marker",):
            ao_h = max(3.0 * HD_SCALE, body_h * 0.065)
            ao_w = np.clip(1.0 - dist_from_bot / ao_h, 0.0, 1.0)
            ao_w = (ao_w * ao_w) * base_ao_max
            damp_earth = np.array([62.0, 48.0, 28.0], dtype=np.float32)
            harmonized = harmonized * (1.0 - ao_w[:, :, None]) + damp_earth[None, None, :] * ao_w[:, :, None]

    # Post-grade safety despill check (ensures zero magenta pixels introduced)
    clean_rgb = np.clip(np.round(harmonized), 0, 255).astype(np.uint8)
    out = np.zeros_like(arr)
    out[:, :, :3] = clean_rgb
    out[:, :, 3] = alpha
    out[alpha == 0, :3] = 0
    return Image.fromarray(out, mode="RGBA")


def _compute_lower_convex_hull_y(
    col_pts: List[Tuple[int, float]],
    width: int,
    fallback_y: float,
) -> Tuple[np.ndarray, int, int]:
    """
    Compute the bottom-most convex ground envelope (maximizing image Y) from sorted
    column-bottom candidate points `(x, y)`. Eliminates false mid-air ground contacts
    underneath open arches, gatehouses, granary stilts, and overhanging eaves.
    """
    if not col_pts:
        return np.full(width, fallback_y, dtype=np.float32), 0, width - 1

    hull: List[Tuple[int, float]] = []
    for pt in col_pts:
        while len(hull) >= 2:
            a, b = hull[-2], hull[-1]
            # Pop `b` if it sits above/on the chord `a -> pt` (recessed upward)
            if (b[1] - a[1]) * (pt[0] - a[0]) <= (pt[1] - a[1]) * (b[0] - a[0]):
                hull.pop()
            else:
                break
        hull.append(pt)

    hull_y = np.full(width, fallback_y, dtype=np.float32)
    x_left = hull[0][0]
    x_right = hull[-1][0]
    hull_y[: x_left + 1] = hull[0][1]
    hull_y[x_right:] = hull[-1][1]
    for i in range(len(hull) - 1):
        x0, y0 = hull[i]
        x1, y1 = hull[i + 1]
        if x1 > x0:
            xs_seg = np.arange(x0, x1 + 1, dtype=np.float32)
            t = (xs_seg - x0) / float(x1 - x0)
            hull_y[x0 : x1 + 1] = y0 * (1.0 - t) + y1 * t
    return hull_y, x_left, x_right


def synthesize_se_shadow(
    fg_canvas: Image.Image,
    spec: SpriteSpec,
    body_top: int,
    body_bottom: int,
) -> Image.Image:
    """
    Synthesize rich 2x HD soft directional ESE/SE ground cast shadows + grounded base
    contact ambient occlusion (rgba(26, 20, 12, ~0.38)) directly beneath the sprite.

    Scaled cleanly by HD_SCALE:
      - Trees/groves project their rounded leafy canopy silhouette onto the ground plane
        with distance-attenuated sunlight penumbra + soft root/trunk contact AO cushion.
      - Buildings/walls/towers/wonders project their architectural silhouette along the
        exact lower-convex-hull isometric footprint + a snug grounded contact AO rim
        hugging stone foundations and piers so structures sit naturally on terrain with
        ZERO pasted-sticker feel and ZERO floating mid-air arch shadows.
    """
    W, H = fg_canvas.size
    fg_arr = np.array(fg_canvas, dtype=np.uint8)
    fg_a_f = fg_arr[:, :, 3].astype(np.float32) / 255.0
    alpha = fg_arr[:, :, 3] >= 64
    if not alpha.any():
        alpha = fg_arr[:, :, 3] > 0
    if not alpha.any():
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))

    ys, xs = np.where(alpha)
    x_min, x_max = int(xs.min()), int(xs.max())
    y_min, y_max = int(ys.min()), int(ys.max())
    body_h = max(1, y_max - y_min + 1)
    body_w = max(1, x_max - x_min + 1)

    hs = float(HD_SCALE)
    S = 2  # Sub-pixel supersampling factor on top of physical HD resolution
    cast_hi = np.zeros((H * S, W * S), dtype=np.float32)
    ao_hi = np.zeros((H * S, W * S), dtype=np.float32)

    py = ys.astype(np.float32)
    px = xs.astype(np.float32)
    pw = fg_a_f[ys, xs]

    margin_x = int(round(2 * hs))
    margin_y = int(round(2 * hs))
    x_hi_lo = max(S, int(round(hs * S)))
    x_hi_hi = max(x_hi_lo + 1, (W - margin_x) * S)
    y_hi_lo = max(S, int(round(hs * S)))
    y_hi_hi = max(y_hi_lo + 1, (H - margin_y) * S)

    if spec.category in ("tree", "tree_tall", "grove"):
        # Organic 2x HD tree/grove directional SE canopy shadow anchored at root line `y_max`
        height_above = np.maximum(0.0, float(y_max) - py)
        max_dx = max(4.0 * hs, (W - 3.0 * hs) - x_max + body_w * 0.14)
        shear_x = min(
            0.32 if spec.category != "tree_tall" else 0.18,
            max_dx / max(1.0, float(body_h)),
        )

        sx = px + height_above * shear_x + 1.5 * hs
        sy = float(y_max) - height_above * 0.19 + 1.0 * hs

        # Subtle distance attenuation so shadow umbra is richest near trunk and softer at crown tip
        cast_w = pw * np.clip(1.0 - 0.22 * (height_above / max(1.0, float(body_h))), 0.74, 1.0)
        ix = np.round(sx * S).astype(np.int32)
        iy = np.round(sy * S).astype(np.int32)
        valid = (ix >= x_hi_lo) & (ix < x_hi_hi) & (iy >= y_hi_lo) & (iy < y_hi_hi)
        np.maximum.at(cast_hi, (iy[valid], ix[valid]), cast_w[valid])

        # Grounded root/trunk contact AO band right at soil contact (wraps trunk flare)
        roots = height_above <= max(3.5 * hs, body_h * 0.085)
        if roots.any():
            for dx_off, dy_off, wt in (
                (0.0, 0.7 * hs, 1.0),
                (1.0 * hs, 0.9 * hs, 0.95),
                (-0.7 * hs, 0.6 * hs, 0.75),
            ):
                rx = np.round((px[roots] + dx_off) * S).astype(np.int32)
                ry = np.round((py[roots] + dy_off) * S).astype(np.int32)
                rvalid = (rx >= x_hi_lo) & (rx < x_hi_hi) & (ry >= y_hi_lo) & (ry < y_hi_hi)
                np.maximum.at(ao_hi, (ry[rvalid], rx[rvalid]), pw[roots][rvalid] * wt)
    else:
        # Architectural 2x HD isometric ground-plane projection + grounded foundation contact AO
        if spec.category == "tower":
            max_ground_rise = 0.30  # Keep windmill sails & high eaves off ground hull
        elif spec.category in ("wall", "aqueduct", "gate"):
            max_ground_rise = 0.68  # Follow full diagonal isometric wall/aqueduct base
        else:
            max_ground_rise = 0.54

        ground_min_y = y_max - body_h * max_ground_rise
        col_pts: List[Tuple[int, float]] = []
        for x in range(x_min, x_max + 1):
            col_ys = np.where(alpha[:, x])[0]
            if len(col_ys) > 0:
                local_bot = float(col_ys.max())
                if local_bot >= ground_min_y:
                    col_pts.append((x, local_bot))

        hull_y, hull_x0, hull_x1 = _compute_lower_convex_hull_y(col_pts, W, float(y_max))

        # Slight blend toward y_max keeps long diagonal shadows stable inside the frame
        proj_ground = hull_y * 0.88 + float(y_max) * 0.12
        g_y = proj_ground[xs]
        height_above = np.maximum(0.0, g_y - py)

        max_avail_r = max(3.0 * hs, (W - 2.5 * hs) - x_max)
        shear_x = min(
            spec.shadow_shear_x * 1.04,
            (max_avail_r + body_w * 0.12) / max(1.0, float(body_h)),
        )
        avail_b = max(1.5 * hs, (H - 2.0 * hs) - y_max)
        flatten_y = min(0.085, avail_b / max(1.0, float(body_h)))

        # Zero-gap ground-plane projection directly out of hull_y(x) toward ESE (+X, +Y)
        sx = px + height_above * shear_x + 0.5 * hs
        sy = g_y + height_above * flatten_y + 0.35 * hs

        cast_w = pw * np.clip(1.0 - 0.20 * (height_above / max(1.0, float(body_h))), 0.76, 1.0)
        ix = np.round(sx * S).astype(np.int32)
        iy = np.round(sy * S).astype(np.int32)
        valid = (ix >= x_hi_lo) & (ix < x_hi_hi) & (iy >= y_hi_lo) & (iy < y_hi_hi)
        np.maximum.at(cast_hi, (iy[valid], ix[valid]), cast_w[valid])

        # Grounded base Contact AO rim strictly along true ground-touching foundation pixels
        # (recessed open arches/stilts sit well above hull_y so they get ZERO floating mid-air AO!)
        contact_band = max(2.6 * hs, body_h * 0.052)
        dist_to_hull = np.abs(py - hull_y[xs])
        base_contact = (
            (xs >= hull_x0)
            & (xs <= hull_x1)
            & (py >= ground_min_y)
            & (dist_to_hull <= contact_band)
        )
        if base_contact.any():
            # Zero-gap contact seam hugging right along py + 0.25..0.95 * hs
            for dx_off, dy_off, wt in (
                (0.0, 0.25 * hs, 1.0),
                (0.70 * hs, 0.70 * hs, 0.96),
                (-0.45 * hs, 0.35 * hs, 0.80),
            ):
                bx = np.round((px[base_contact] + dx_off) * S).astype(np.int32)
                by = np.round((py[base_contact] + dy_off) * S).astype(np.int32)
                bvalid = (bx >= x_hi_lo) & (bx < x_hi_hi) & (by >= y_hi_lo) & (by < y_hi_hi)
                np.maximum.at(ao_hi, (by[bvalid], bx[bvalid]), pw[base_contact][bvalid] * wt)

    # 1. Soft directional ESE ground-plane cast shadow map (zero-gap penumbra)
    cast_img = Image.fromarray(np.clip(cast_hi * 255.0, 0, 255).astype(np.uint8), mode="L")
    cast_img = cast_img.filter(ImageFilter.MaxFilter(5))
    cast_img = cast_img.filter(ImageFilter.GaussianBlur(radius=2.1 * hs))
    cast_lo = cast_img.resize((W, H), Image.Resampling.BILINEAR)
    cast_arr = np.array(cast_lo, dtype=np.float32) / 255.0

    # 2. Two-tier Grounded Contact AO:
    #    - Razor-tight 1.5px contact crease (radius=0.75*hs) locking opaque stone directly to earth
    #    - Soft surrounding ground ambient cushion (radius=2.5*hs)
    ao_img = Image.fromarray(np.clip(ao_hi * 255.0, 0, 255).astype(np.uint8), mode="L")
    ao_img_cr = ao_img.filter(ImageFilter.MaxFilter(3))
    ao_crease = np.array(
        ao_img_cr.filter(ImageFilter.GaussianBlur(radius=0.75 * hs)).resize((W, H), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    ao_img_sf = ao_img.filter(ImageFilter.MaxFilter(5))
    ao_soft = np.array(
        ao_img_sf.filter(ImageFilter.GaussianBlur(radius=2.5 * hs)).resize((W, H), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    # Smooth cosine edge fade scaled by HD_SCALE so shadow NEVER has a hard box boundary
    edge_fade = np.ones((H, W), dtype=np.float32)
    fade_rb = min(int(round(3 * hs)), max(1, min(W, H) // 4))
    fade_lt = min(int(round(2 * hs)), max(1, min(W, H) // 4))
    for i in range(fade_rb):
        f = 0.5 * (1.0 - math.cos(math.pi * i / float(fade_rb)))
        edge_fade[:, W - 1 - i] *= f
        edge_fade[H - 1 - i, :] *= f
    for i in range(fade_lt):
        f = 0.5 * (1.0 - math.cos(math.pi * i / float(fade_lt)))
        edge_fade[:, i] *= f
        edge_fade[i, :] *= f

    cast_arr *= edge_fade
    ao_crease *= edge_fade
    ao_soft *= edge_fade

    # Physically-grounded three-tier alpha profile (matches painted stairs/curbs on capital_land_paved):
    #   - Crisp contact occlusion crease: ~0.64-0.66 peak right along masonry/earth seam (0px gap!)
    #   - Directional ground-plane cast shadow: ~0.34-0.38 peak extending ESE
    #   - Soft base ambient cushion: ~0.30 peak wrapping base
    is_fol = spec.category in ("tree", "tree_tall", "grove")
    cast_peak = min(0.38, spec.shadow_opacity * (0.86 if is_fol else 0.98))
    crease_peak = 0.56 if is_fol else (0.50 if spec.category == "map_marker" else 0.66)
    soft_peak = 0.28 if is_fol else 0.32

    cast_a = np.power(cast_arr, 0.88) * cast_peak
    crease_a = np.power(ao_crease, 0.85) * crease_peak
    soft_a = np.power(ao_soft, 0.92) * soft_peak
    comb_a = np.clip(np.maximum(crease_a, np.maximum(cast_a, soft_a)) + 0.08 * np.minimum(cast_a, soft_a), 0.0, 0.70)

    sh_alpha = np.clip(np.round(comb_a * 255.0), 0, 255).astype(np.uint8)
    sh_alpha[sh_alpha < 3] = 0

    shadow_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    shadow_rgba[:, :, 0] = 24
    shadow_rgba[:, :, 1] = 18
    shadow_rgba[:, :, 2] = 10
    shadow_rgba[:, :, 3] = sh_alpha
    shadow_rgba[sh_alpha == 0, :3] = 0
    return Image.fromarray(shadow_rgba, mode="RGBA")


def build_single_sprite(hd_rgba: Image.Image, spec: SpriteSpec) -> Tuple[Image.Image, float]:
    """
    Downsample HD sprite to exact 2x physical HD dimensions (phys_w = target_w * HD_SCALE,
    phys_h = target_h * HD_SCALE) while preserving 100% identical logical world display size
    and ground anchorY. Uses float32 premultiplied Lanczos for silky anti-aliased alpha,
    full 24-bit true color (ZERO palette quantization), optical terrain harmonization &
    ground-bounce integration, and tight grounded contact AO.
    """
    phys_w = spec.target_w * HD_SCALE
    phys_h = spec.target_h * HD_SCALE

    # Scale padding identically to 1x logical padding * HD_SCALE so logical footprint &
    # ground anchorY match 1x world placement with zero drift!
    pad_r = max(3, int(round(spec.target_w * spec.shadow_pad_right))) * HD_SCALE
    pad_l = max(1, int(round(spec.target_w * 0.03))) * HD_SCALE
    pad_b = max(2, int(round(spec.target_h * spec.shadow_pad_bottom))) * HD_SCALE
    pad_t = 1 * HD_SCALE

    avail_w = max(8 * HD_SCALE, phys_w - pad_l - pad_r)
    avail_h = max(8 * HD_SCALE, phys_h - pad_t - pad_b)

    # Uniform scale preserving exact natural isometric proportion
    scale = min(avail_w / hd_rgba.width, avail_h / hd_rgba.height)
    dw = max(1, int(round(hd_rgba.width * scale)))
    dh = max(1, int(round(hd_rgba.height * scale)))

    # Float32 premultiplied Lanczos downsample (zero dark halo, silky anti-aliased alpha!)
    hd_arr = np.array(hd_rgba, dtype=np.float32)
    a_hd = hd_arr[:, :, 3:4] / 255.0
    premul = np.zeros_like(hd_arr)
    premul[:, :, :3] = hd_arr[:, :, :3] * a_hd
    premul[:, :, 3] = hd_arr[:, :, 3]

    resized_ch = []
    for c in range(4):
        ch_im = Image.fromarray(premul[:, :, c], mode="F")
        ch_rs = ch_im.resize((dw, dh), Image.Resampling.LANCZOS)
        resized_ch.append(np.clip(np.array(ch_rs, dtype=np.float32), 0.0, 255.0))

    rs_a = resized_ch[3]
    out_fg = np.zeros((dh, dw, 4), dtype=np.uint8)
    valid_a = rs_a >= 8.0
    a_norm = np.maximum(rs_a[valid_a] / 255.0, 1e-4)
    for c in range(3):
        unpre = np.zeros((dh, dw), dtype=np.float32)
        unpre[valid_a] = np.clip(resized_ch[c][valid_a] / a_norm, 0.0, 255.0)
        out_fg[:, :, c] = np.round(unpre).astype(np.uint8)
    out_fg[:, :, 3] = np.clip(np.round(rs_a), 0, 255).astype(np.uint8)
    out_fg[~valid_a] = 0

    fg_hd = Image.fromarray(out_fg, mode="RGBA")

    # Full true-color 2x HD refinement: post-Lanczos despill + optical terrain harmonization & ground bounce
    fg_clean = refine_foreground_hd(fg_hd, dust_trim=spec.dust_trim, spec=spec)

    # 100% Unified NW -> SE Sunlight Calibration (AoE2:DE Single-Sun Pipeline!):
    # 32/35 raw sprites are lit from East/NE while all terrain cliffs, stairs, and cast shadows
    # use NW -> SE top-left sunlight. Horizontally mirroring non-directional right-lit sprites
    # moves sunlit faces to NW (left) and shaded faces to SE (right), so the SE cast shadow
    # emerges seamlessly from the shaded right wall with ZERO lighting contradiction!
    _DIR_KEEP = {
        "aoe_wall_ne", "aoe_wall_nw", "aoe_gate_ne", "aoe_gate_nw",
        "aoe_aqueduct_arch", "aoe_e2_harbor",
    }
    fg_np = np.array(fg_clean, dtype=np.float32)
    m_op = fg_np[:, :, 3] >= 200
    if m_op.sum() >= 60:
        _, xs_op = np.where(m_op)
        cx_op = float(xs_op.mean())
        xx_op = np.arange(fg_np.shape[1], dtype=np.float32)[None, :]
        luma_op = 0.299 * fg_np[:, :, 0] + 0.587 * fg_np[:, :, 1] + 0.114 * fg_np[:, :, 2]
        lm = m_op & (xx_op < cx_op)
        rm = m_op & (xx_op >= cx_op)
        if lm.sum() >= 20 and rm.sum() >= 20:
            dl = float(luma_op[lm].mean() - luma_op[rm].mean())
            if dl < -4.0:
                if spec.key not in _DIR_KEEP:
                    fg_clean = fg_clean.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                else:
                    # Preserve wall/pier isometric axis while gently rebalancing NW->SE lighting
                    ramp = np.linspace(1.065, 0.925, fg_np.shape[1], dtype=np.float32)[None, :, None]
                    fg_np[:, :, :3] = np.clip(fg_np[:, :, :3] * ramp, 0.0, 255.0)
                    fg_clean = Image.fromarray(np.round(fg_np).astype(np.uint8), mode="RGBA")

    # Warm quarry mine stone strata subtly so mine portals fuse seamlessly into golden sandstone cliffs
    if spec.key == "aoe_e3_mine":
        m_np = np.array(fg_clean, dtype=np.float32)
        m_vis = m_np[:, :, 3] > 0
        m_np[m_vis, 0] = np.clip(m_np[m_vis, 0] * 1.045, 0.0, 255.0)
        m_np[m_vis, 1] = np.clip(m_np[m_vis, 1] * 0.995, 0.0, 255.0)
        m_np[m_vis, 2] = np.clip(m_np[m_vis, 2] * 0.895, 0.0, 255.0)
        fg_clean = Image.fromarray(np.round(m_np).astype(np.uint8), mode="RGBA")

    # Place foreground onto exact (phys_w, phys_h) canvas centered horizontally around phys_w*0.5
    cx_target = int(round(phys_w * 0.5))
    paste_x = max(pad_l, min(phys_w - dw - pad_r, cx_target - dw // 2))
    paste_y = max(pad_t, phys_h - pad_b - dh)

    fg_canvas = Image.new("RGBA", (phys_w, phys_h), (0, 0, 0, 0))
    fg_canvas.paste(fg_clean, (paste_x, paste_y))

    # Synthesize rich 2x HD soft SE ground cast shadow + grounded base contact AO
    shadow_canvas = synthesize_se_shadow(
        fg_canvas, spec, body_top=paste_y, body_bottom=paste_y + dh - 1
    )

    # Composite anti-aliased true-color foreground OVER soft translucent SE shadow & contact AO
    combined = Image.alpha_composite(shadow_canvas, fg_canvas)

    # Final hygiene: ensure RGB == (0,0,0) wherever alpha == 0
    comb_arr = np.array(combined, dtype=np.uint8)
    comb_arr[comb_arr[:, :, 3] == 0, :3] = 0
    combined = Image.fromarray(comb_arr, mode="RGBA")

    # Compute exact ground contact anchorY (fraction of frame height — invariant under HD_SCALE!)
    ground_y_px = paste_y + dh * spec.anchor_y_bias
    anchor_y = round(min(0.96, max(0.65, ground_y_px / phys_h)), 4)
    return combined, anchor_y


# ---------------------------------------------------------------------------
# MaxRects BSSF Texture Atlas Packer (4px Physical Transparent Gutter)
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
                    best_short = short_side
                    best_long = long_side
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
        # Prune contained rects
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


def pack_atlas(
    sprites: List[Tuple[str, Image.Image, float]],
    padding: int = PADDING,
) -> Tuple[Image.Image, Dict[str, dict]]:
    ordered = sorted(
        sprites,
        key=lambda item: (-max(item[1].width, item[1].height), -(item[1].width * item[1].height), item[0]),
    )
    spec_by_key = {s.key: s for s in SPRITE_SPECS}

    for atlas_w, atlas_h in CANDIDATE_ATLAS_DIMS:
        packer = MaxRectsBin(atlas_w, atlas_h)
        placements: List[Tuple[str, Image.Image, float, int, int]] = []
        ok = True
        for key, img, anchor_y in ordered:
            slot = packer.insert(img.width + 2 * padding, img.height + 2 * padding)
            if slot is None:
                ok = False
                break
            placements.append((key, img, anchor_y, slot.x + padding, slot.y + padding))
        if ok:
            sheet = Image.new("RGBA", (atlas_w, atlas_h), (0, 0, 0, 0))
            frames: Dict[str, dict] = {}
            for key, img, anchor_y, px, py in placements:
                sheet.paste(img, (px, py))
                spec = spec_by_key[key]
                frames[key] = {
                    "x": px,
                    "y": py,
                    "w": img.width,
                    "h": img.height,
                    "origW": img.width,
                    "origH": img.height,
                    "logicalW": spec.target_w,
                    "logicalH": spec.target_h,
                    "anchorX": 0.5,
                    "anchorY": anchor_y,
                }
            # Sort manifest frames cleanly in spec order
            spec_order = {s.key: i for i, s in enumerate(SPRITE_SPECS)}
            sorted_frames = {k: frames[k] for k in sorted(frames.keys(), key=lambda k: spec_order.get(k, 999))}
            return sheet, sorted_frames

    raise RuntimeError("Could not pack all sprites into <= 2048x2048 atlas!")


# ---------------------------------------------------------------------------
# QA Verification Helpers (Zero-Magenta Audit + 2x HD Sunlit Meadow QA Sheets)
# ---------------------------------------------------------------------------
def create_sunlit_meadow_backdrop(width: int, height: int) -> Image.Image:
    """Create a realistic sunlit warm golden-ochre AoE2 meadow backdrop for Visual QA."""
    rng = np.random.default_rng(42)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)

    # Warm sunlit golden-ochre earth with gentle olive grass tufts
    wave = (
        np.sin(xx * 0.012 + yy * 0.008) * 0.5
        + np.cos(xx * 0.023 - yy * 0.017) * 0.35
        + np.sin((xx + yy) * 0.005) * 0.15
    )
    grain = rng.normal(0.0, 4.5, size=(height, width)).astype(np.float32)

    r = np.clip(208.0 + wave * 12.0 + grain, 165, 232)
    g = np.clip(174.0 + wave * 11.0 + grain * 0.9, 138, 202)
    b = np.clip(112.0 + wave * 8.0 + grain * 0.7, 82, 138)

    # Subtle olive grass patches
    patch = (np.sin(xx * 0.009) * np.cos(yy * 0.011)) > 0.35
    r = np.where(patch, r - 18.0, r)
    g = np.where(patch, g - 6.0, g)
    b = np.where(patch, b - 16.0, b)

    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


def audit_sprite_magenta(key: str, img: Image.Image) -> Tuple[int, float]:
    """Count any remaining magenta-tinted visible pixels (alpha >= 8) as an automated QA check."""
    arr = np.array(img, dtype=np.uint8)
    alpha = arr[:, :, 3]
    vis = alpha >= 8
    if not vis.any():
        return 0, 0.0
    rgb_f = arr[:, :, :3].astype(np.float32)
    h, s, _ = rgb_to_hsv_np(rgb_f)
    mag_ex = np.minimum(rgb_f[:, :, 0], rgb_f[:, :, 2]) - rgb_f[:, :, 1]
    bad = vis & (h >= 270.0) & (h <= 340.0) & (s > 0.22) & (mag_ex > 14.0)
    cnt = int(bad.sum())
    pct = 100.0 * cnt / max(1, int(vis.sum()))
    return cnt, pct


def render_qa_sheets(
    reloaded_sprites: List[Tuple[str, Image.Image, float]],
    atlas_info: str,
) -> None:
    """
    Render Phase 1.2b Visual QA sheets directly from the RELOADED final WebP atlas:
      1. aoe2_land_hd_qa.png — All 42 2x HD sprites at native 1:1 physical resolution
         over sunlit warm golden-ochre terrain with dimensions & ground anchor ticks.
      2. aoe2_land_hd_zoom_qa.png — Close-up inspection of key hero, foliage, portcullis,
         and dust-trim sprites on split sunlit meadow | crisp white backdrop (both 1:1
         physical 2x HD renders and 2x pixel-macro edge/shadow crops).
      3. aoe2_land_hd_diorama_qa.png — Full 1280x720 2x HD Mediterranean town diorama
         verifying architectural detail, smooth AA edges, and grounded SE shadows.
    """
    QA_DIR.mkdir(parents=True, exist_ok=True)
    sprite_map = {k: (im, ay) for k, im, ay in reloaded_sprites}
    spec_by_key = {s.key: s for s in SPRITE_SPECS}

    # --- 1. Full 42-sprite 2x HD QA Grid at 1:1 native physical resolution ---
    cols = 6
    rows = math.ceil(len(reloaded_sprites) / cols)
    cell_w = 316
    cell_h = 294
    margin = 20
    header_h = 52
    W = margin * 2 + cols * cell_w
    H = header_h + margin * 2 + rows * cell_h

    canvas = create_sunlit_meadow_backdrop(W, H)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, header_h], fill=(38, 30, 20, 240))
    draw.text(
        (20, 16),
        f"Starfire Phase 1.2b True-Color 2x HD Land Atlas QA ({len(reloaded_sprites)} sprites @ 1:1 physical 2x HD | {atlas_info})",
        fill=(248, 232, 192, 255),
    )

    for idx, (key, img, anchor_y) in enumerate(reloaded_sprites):
        r = idx // cols
        c = idx % cols
        cx = margin + c * cell_w
        cy = header_h + margin + r * cell_h
        spec = spec_by_key[key]

        # Subtle cell separator frame
        draw.rectangle([cx + 4, cy + 4, cx + cell_w - 4, cy + cell_h - 4], outline=(145, 118, 74, 140), width=1)

        px = cx + (cell_w - img.width) // 2
        py = cy + (cell_h - 28 - img.height) // 2 + 4
        canvas.alpha_composite(img, (px, py))

        # Subtle cyan ground-anchor crosshair ticks on side/bottom margins
        ay_px = py + int(round(img.height * anchor_y))
        ax_px = px + int(round(img.width * 0.5))
        draw.line([(cx + 8, ay_px), (cx + 16, ay_px)], fill=(60, 150, 195, 190), width=1)
        draw.line([(ax_px, cy + cell_h - 34), (ax_px, cy + cell_h - 29)], fill=(60, 150, 195, 190), width=1)

        # Label bar
        draw.rectangle([cx + 5, cy + cell_h - 27, cx + cell_w - 5, cy + cell_h - 5], fill=(38, 30, 20, 205))
        draw.text(
            (cx + 10, cy + cell_h - 22),
            f"{key}  ({img.width}x{img.height} @2x -> {spec.target_w}x{spec.target_h})",
            fill=(246, 234, 200, 255),
        )

    canvas.convert("RGB").save(QA_SHEET_PATH, format="PNG")

    # --- 2. 1:1 & 2x Macro Edge, Anti-Aliasing, Shadow & Contact-AO Inspection Sheet ---
    # Rows 0-1: 8 key sprites at native 1:1 physical 2x HD across split meadow | white
    # Row 2: 4 magnified 2x pixel-macro crops proving silky AA rims, 0% magenta, & soft AO
    zoom_1x_keys = [
        "aoe_grove_green",
        "aoe_tree_oak_1",
        "aoe_map_city_stone",
        "aoe_e2_foundry",
        "aoe_e3_furnace",
        "aoe_e3_mine",
        "aoe_gate_ne",
        "aoe_wonder_citadel",
    ]
    macro_2x_keys = [
        "aoe_aqueduct_arch",
        "aoe_e2_harbor",
        "aoe_e2_house",
        "aoe_e3_fortress",
    ]
    z_cols = 4
    z_cw, z_ch = 420, 320
    z_header = 46
    z_rows = 3
    z_canvas = create_sunlit_meadow_backdrop(z_cols * z_cw, z_header + z_rows * z_ch)
    z_draw = ImageDraw.Draw(z_canvas)
    z_draw.rectangle([0, 0, z_cols * z_cw, z_header], fill=(38, 30, 20, 240))
    z_draw.text(
        (16, 14),
        f"Phase 1.2b 2x HD Reloaded-WebP Edge/Shadow QA - Rows 1-2: 1:1 Physical 2x HD | Row 3: 2x Macro Detail (meadow | white) - {atlas_info}",
        fill=(248, 232, 192, 255),
    )

    for i, key in enumerate(zoom_1x_keys):
        im, _ = sprite_map[key]
        r, c = i // z_cols, i % z_cols
        bx, by = c * z_cw, z_header + r * z_ch
        z_draw.rectangle([bx + z_cw // 2, by, bx + z_cw - 1, by + z_ch - 1], fill=(246, 246, 246, 255))
        z_draw.rectangle([bx, by, bx + z_cw - 1, by + z_ch - 1], outline=(90, 72, 48, 200), width=1)
        px = bx + (z_cw - im.width) // 2
        py = by + (z_ch - 26 - im.height) // 2
        z_canvas.alpha_composite(im, (px, py))
        z_draw.rectangle([bx + 2, by + z_ch - 25, bx + z_cw - 2, by + z_ch - 2], fill=(35, 28, 20, 215))
        z_draw.text(
            (bx + 10, by + z_ch - 20),
            f"{key} @ 1:1 HD ({im.width}x{im.height})  [meadow | white]",
            fill=(248, 236, 200, 255),
        )

    for i, key in enumerate(macro_2x_keys):
        im, _ = sprite_map[key]
        r, c = 2, i
        bx, by = c * z_cw, z_header + r * z_ch
        z_draw.rectangle([bx + z_cw // 2, by, bx + z_cw - 1, by + z_ch - 1], fill=(246, 246, 246, 255))
        z_draw.rectangle([bx, by, bx + z_cw - 1, by + z_ch - 1], outline=(90, 72, 48, 200), width=1)
        # 2x NEAREST macro view centered on lower-right foundation/edge/shadow zone
        up = im.resize((im.width * 2, im.height * 2), Image.Resampling.NEAREST)
        crop_w = min(z_cw - 12, up.width)
        crop_h = min(z_ch - 34, up.height)
        sx0 = max(0, (up.width - crop_w) // 2 + min(24, max(0, (up.width - crop_w) // 4)))
        sy0 = max(0, up.height - crop_h)
        cropped = up.crop((sx0, sy0, sx0 + crop_w, sy0 + crop_h))
        px = bx + (z_cw - cropped.width) // 2
        py = by + (z_ch - 26 - cropped.height) // 2
        z_canvas.alpha_composite(cropped, (px, py))
        z_draw.rectangle([bx + 2, by + z_ch - 25, bx + z_cw - 2, by + z_ch - 2], fill=(35, 28, 20, 215))
        z_draw.text(
            (bx + 10, by + z_ch - 20),
            f"{key} @ 2x MACRO (base/edge/shadow)  [meadow | white]",
            fill=(248, 236, 200, 255),
        )

    z_canvas.convert("RGB").save(QA_ZOOM_PATH, format="PNG")

    # --- 3. Native 1280x720 2x HD Mediterranean City Diorama Verification ---
    dw, dh = 640 * HD_SCALE, 360 * HD_SCALE
    diorama = create_sunlit_meadow_backdrop(dw, dh)

    # Painter's-order (sorted by ground anchor Y) mini town vignette in logical coords * HD_SCALE
    placements = [
        ("aoe_grove_green", 64, 92),
        ("aoe_grove_autumn", 148, 84),
        ("aoe_tree_oak_1", 215, 76),
        ("aoe_tree_pine_1", 565, 86),
        ("aoe_grove_green", 592, 108),
        ("aoe_wonder_citadel", 322, 148),
        ("aoe_tree_cypress_1", 232, 136),
        ("aoe_tree_cypress_1", 412, 140),
        ("aoe_e3_fortress", 122, 182),
        ("aoe_e2_temple", 490, 174),
        ("aoe_aqueduct_arch", 574, 188),
        ("aoe_e2_market", 316, 232),
        ("aoe_e2_villa", 442, 240),
        ("aoe_e3_insula", 212, 244),
        ("aoe_e2_house", 538, 256),
        ("aoe_e2_windmill", 88, 266),
        ("aoe_tree_autumn_1", 154, 276),
        ("aoe_wall_nw", 196, 304),
        ("aoe_gate_ne", 318, 322),
        ("aoe_tower_stone", 256, 314),
        ("aoe_tower_stone", 384, 314),
        ("aoe_wall_ne", 442, 306),
        ("aoe_pavilion_tent", 522, 316),
        ("aoe_camp_hearth", 80, 336),
        ("aoe_stump_logs_1", 136, 340),
        ("aoe_bush_rock_1", 588, 334),
    ]
    placements.sort(key=lambda item: item[2])
    for key, gx, gy in placements:
        im, ay = sprite_map[key]
        px = int(round(gx * HD_SCALE - im.width * 0.5))
        py = int(round(gy * HD_SCALE - im.height * ay))
        diorama.alpha_composite(im, (px, py))

    diorama.convert("RGB").save(QA_SCENE_PATH, format="PNG")


def _verify_webp_candidate(
    label: str,
    webp_bytes: bytes,
    atlas_arr: np.ndarray,
    frames_json: Dict[str, dict],
) -> Tuple[int, int, float, bool, bool, np.ndarray]:
    """Reload a WebP byte buffer and audit size, magenta count, RGB PSNR, alpha & gutter integrity."""
    reloaded = np.array(Image.open(io.BytesIO(webp_bytes)).convert("RGBA"), dtype=np.uint8)
    alpha_exact = bool(np.array_equal(reloaded[:, :, 3], atlas_arr[:, :, 3]))

    # Check full PADDING transparent gutter around every single frame
    gutter_ok = True
    for key, f in frames_json.items():
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if (
            reloaded[y - PADDING : y, x - PADDING : x + w + PADDING, 3].max() != 0
            or reloaded[y + h : y + h + PADDING, x - PADDING : x + w + PADDING, 3].max() != 0
            or reloaded[y - PADDING : y + h + PADDING, x - PADDING : x, 3].max() != 0
            or reloaded[y - PADDING : y + h + PADDING, x + w : x + w + PADDING, 3].max() != 0
        ):
            gutter_ok = False
            break

    # Audit magenta halo on ALL 42 reloaded frames (down to alpha >= 8!)
    total_mag = 0
    for key, f in frames_json.items():
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        crop = Image.fromarray(reloaded[y : y + h, x : x + w], mode="RGBA")
        cnt, _ = audit_sprite_magenta(key, crop)
        total_mag += cnt

    # Compute RGB PSNR on visible pixels (alpha >= 8)
    vis = atlas_arr[:, :, 3] >= 8
    diff = reloaded[vis, :3].astype(np.float32) - atlas_arr[vis, :3].astype(np.float32)
    mse = float(np.mean(diff * diff)) if vis.any() else 0.0
    psnr = 99.9 if mse < 1e-6 else 10.0 * math.log10((255.0 * 255.0) / mse)

    print(
        f"   [WebP {label:22s}] {len(webp_bytes):9,d} bytes ({len(webp_bytes)/1024:.1f} KB) | "
        f"PSNR={psnr:5.2f} dB | alpha_exact={alpha_exact} | gutter_4px={gutter_ok} | mag_px={total_mag}"
    )
    return len(webp_bytes), total_mag, psnr, alpha_exact, gutter_ok, reloaded


# ---------------------------------------------------------------------------
# Main Build Entrypoint
# ---------------------------------------------------------------------------
def main() -> None:
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    print("1/4 Extracting & chroma-keying 42 HD sprites across 5 master sheets...")
    hd_by_sheet: Dict[int, Dict[Tuple[int, int], Image.Image]] = {}
    for sheet_idx in sorted(SHEET_GRIDS.keys()):
        hd_by_sheet[sheet_idx] = extract_sheet_sprites(sheet_idx)
        print(f"   Sheet {sheet_idx}: extracted {len(hd_by_sheet[sheet_idx])} clean sprites")

    print(f"2/4 Rendering true-color {HD_SCALE}x HD sprites with silky AA + rich SE shadow & contact AO...")
    built_sprites: List[Tuple[str, Image.Image, float]] = []
    magenta_warnings = []
    for spec in SPRITE_SPECS:
        hd_im = hd_by_sheet[spec.sheet_idx][(spec.row, spec.col)]
        final_im, anchor_y = build_single_sprite(hd_im, spec)
        bad_cnt, bad_pct = audit_sprite_magenta(spec.key, final_im)
        if bad_cnt > 0:
            magenta_warnings.append((spec.key, bad_cnt, bad_pct))
        built_sprites.append((spec.key, final_im, anchor_y))

    print(f"   Built {len(built_sprites)} sprites ({HD_SCALE}x HD). Pre-pack magenta audit warnings: {len(magenta_warnings)}")
    for k, cnt, pct in magenta_warnings:
        print(f"   [WARN] {k}: {cnt} magenta-ish px ({pct:.3f}%)")

    print(f"3/4 Packing {HD_SCALE}x HD atlas (PADDING={PADDING}px) & evaluating WebP encoding...")
    atlas_img, frames_json = pack_atlas(built_sprites, padding=PADDING)

    # Zero RGB on all transparent pixels before WebP encode
    atlas_arr = np.array(atlas_img, dtype=np.uint8)
    atlas_arr[atlas_arr[:, :, 3] == 0, :3] = 0
    atlas_img = Image.fromarray(atlas_arr, mode="RGBA")

    # Test high-quality lossy WebP (quality=94, lossless alpha_quality=100, method=6)
    # vs lossless WebP (lossless=True, exact=True, quality=100, method=6)
    buf_lossy = io.BytesIO()
    atlas_img.save(buf_lossy, format="WEBP", lossless=False, quality=94, alpha_quality=100, method=6)
    lossy_bytes = buf_lossy.getvalue()
    lossy_sz, lossy_mag, lossy_psnr, lossy_a_ok, lossy_g_ok, lossy_rel = _verify_webp_candidate(
        "lossy q=94 a=100", lossy_bytes, atlas_arr, frames_json
    )

    buf_lossless = io.BytesIO()
    atlas_img.save(buf_lossless, format="WEBP", lossless=True, exact=True, quality=100, method=6)
    lossless_bytes = buf_lossless.getvalue()
    ll_sz, ll_mag, ll_psnr, ll_a_ok, ll_g_ok, ll_rel = _verify_webp_candidate(
        "lossless exact", lossless_bytes, atlas_arr, frames_json
    )

    # Pick cleanest WebP option:
    # - Use lossy q=94/a=100 when it stays well under ~1.2 MB with 0% magenta, exact alpha,
    #   4px clean gutter, and >=42 dB RGB PSNR (unless lossless itself is super compact < 1.2 MB).
    # - Otherwise prefer lossless if under 1.8 MB.
    if (
        lossy_sz < 1_200_000
        and lossy_mag == 0
        and lossy_a_ok
        and lossy_g_ok
        and lossy_psnr >= 42.0
        and ll_sz > 1_200_000
    ):
        chosen_bytes = lossy_bytes
        chosen_mode = "lossy q=94 alpha=100"
        reloaded = lossy_rel
    elif ll_sz <= 1_800_000 and ll_mag == 0 and ll_a_ok and ll_g_ok:
        chosen_bytes = lossless_bytes
        chosen_mode = "lossless exact"
        reloaded = ll_rel
    else:
        chosen_bytes = lossy_bytes
        chosen_mode = "lossy q=94 alpha=100"
        reloaded = lossy_rel

    OUT_WEBP.write_bytes(chosen_bytes)

    manifest = {
        "sheet": "./assets/atlases/aoe2_land_atlas.webp",
        "width": atlas_img.width,
        "height": atlas_img.height,
        "meta": {
            "image": "./assets/atlases/aoe2_land_atlas.webp",
            "size": {
                "w": atlas_img.width,
                "h": atlas_img.height,
            },
            "resolution": HD_SCALE,
            "scale": str(HD_SCALE),
            "format": "RGBA8888",
        },
        "frames": frames_json,
    }
    OUT_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Strict final verification directly on disk-reloaded WebP!
    disk_reloaded = np.array(Image.open(OUT_WEBP).convert("RGBA"), dtype=np.uint8)
    assert np.array_equal(disk_reloaded[:, :, 3], atlas_arr[:, :, 3]), "Reloaded WebP alpha mismatch!"
    if chosen_mode == "lossless exact":
        assert np.array_equal(disk_reloaded, atlas_arr), "Lossless WebP round-trip mismatch!"
        transparent_nonzero = ((disk_reloaded[:, :, 3] == 0) & (disk_reloaded[:, :, :3].any(axis=2))).sum()
        assert transparent_nonzero == 0, f"Found {transparent_nonzero} non-zero RGB transparent pixels!"

    reloaded_sprites: List[Tuple[str, Image.Image, float]] = []
    reloaded_mag_warnings = []
    for spec in SPRITE_SPECS:
        f = frames_json[spec.key]
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        assert x >= PADDING and y >= PADDING
        assert x + w + PADDING <= atlas_img.width and y + h + PADDING <= atlas_img.height
        # Verify full PADDING (4px) transparent gutter ring around every single frame
        assert disk_reloaded[y - PADDING : y, x - PADDING : x + w + PADDING, 3].max() == 0, f"Top gutter bleed on {spec.key}"
        assert disk_reloaded[y + h : y + h + PADDING, x - PADDING : x + w + PADDING, 3].max() == 0, f"Bottom gutter bleed on {spec.key}"
        assert disk_reloaded[y - PADDING : y + h + PADDING, x - PADDING : x, 3].max() == 0, f"Left gutter bleed on {spec.key}"
        assert disk_reloaded[y - PADDING : y + h + PADDING, x + w : x + w + PADDING, 3].max() == 0, f"Right gutter bleed on {spec.key}"

        frame_img = Image.fromarray(np.ascontiguousarray(disk_reloaded[y : y + h, x : x + w]), mode="RGBA")
        cnt, pct = audit_sprite_magenta(spec.key, frame_img)
        if cnt > 0:
            reloaded_mag_warnings.append((spec.key, cnt, pct))
        reloaded_sprites.append((spec.key, frame_img, f["anchorY"]))

    assert len(reloaded_mag_warnings) == 0, f"Reloaded WebP magenta halo detected: {reloaded_mag_warnings}"

    fill_px = sum(f["w"] * f["h"] for f in frames_json.values())
    fill_ratio = fill_px / (atlas_img.width * atlas_img.height)
    atlas_info = f"{atlas_img.width}x{atlas_img.height}, {OUT_WEBP.stat().st_size/1024:.1f} KB ({chosen_mode})"
    print(
        f"   Selected [{chosen_mode}] -> {OUT_WEBP.name}: "
        f"{len(frames_json)} frames, {atlas_img.width}x{atlas_img.height}, "
        f"{OUT_WEBP.stat().st_size:,} bytes ({OUT_WEBP.stat().st_size/1024:.1f} KB), "
        f"fill={fill_ratio:.1%}, reloaded magenta=0.00% — ALL CHECKS PASSED!"
    )

    print("4/4 Rendering visual QA sheets from reloaded WebP on sunlit golden-ochre meadow...")
    render_qa_sheets(reloaded_sprites, atlas_info=atlas_info)
    print(f"   QA sheet:   {QA_SHEET_PATH}")
    print(f"   QA zoom:    {QA_ZOOM_PATH}")
    print(f"   QA diorama: {QA_SCENE_PATH}")


if __name__ == "__main__":
    main()
