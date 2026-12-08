#!/usr/bin/env python3
"""
Starfire Wave A2 — AoE2:DE Option-A No-Outline Micro-Pixel Land Sprite Atlas Builder

Reads the 5 HD master sheets in assets/hd_masters/aoe2_land_sheet_{1..5}.webp,
segments all 42 isometric sprites cleanly via 2D connected components mapped to
grid slots, applies HSV/RGB magenta chroma-keying + edge despill (0% magenta halo,
zeroed transparent RGB), performs Option-A micro-pixel Lanczos downsampling +
adaptive FASTOCTREE palette quantization (96-128 colors, ZERO black cartoon
outline pass!), synthesizes soft translucent AoE2:DE SE directional ground cast
shadows (rgba(28, 22, 14, 0.34)), packs all 42 frames with 2px transparent gutter
into lossless WebP assets/atlases/aoe2_land_atlas.webp + aoe2_land_atlas.json,
and renders a sunlit golden-ochre meadow visual QA verification sheet.
"""

from __future__ import annotations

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
    "scratch/v8_aoe2"
)
QA_SHEET_PATH = QA_DIR / "aoe2_land_atlas_qa.png"
QA_ZOOM_PATH = QA_DIR / "aoe2_land_atlas_qa_zoom.png"
QA_SCENE_PATH = QA_DIR / "aoe2_land_atlas_qa_diorama.png"

PADDING = 2
CANDIDATE_ATLAS_DIMS: List[Tuple[int, int]] = [
    (512, 512),
    (1024, 512),
    (512, 1024),
    (1024, 768),
    (1024, 1024),
    (2048, 1024),
]


@dataclass(frozen=True)
class SpriteSpec:
    key: str
    sheet_idx: int
    row: int
    col: int
    target_w: int
    target_h: int
    category: str
    anchor_y_bias: float  # Ground contact fraction of foreground body height (0..1)
    palette_colors: int = 112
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
        # In extended boundary zone (up to 16px around transparent), aggressively strip soft
        # pinkish-rose sand fading into magenta!
        far_bg = np.array(bg_dil_img.filter(ImageFilter.MaxFilter(25))) > 0
        pink_dust = far_bg & in_mag_hue & (mag_excess > 1.0)
        dust_alpha = np.clip((10.0 - mag_excess) / 9.0, 0.0, 1.0)
        alpha = np.where(pink_dust, np.minimum(alpha, dust_alpha), alpha)
        # Also strip low-saturation rose-pink dust where B > G - 2 and R > G + 12 in outer apron
        rose_apron = far_bg & (r > g + 10.0) & (b > g - 2.0) & (h >= 315.0)
        alpha = np.where(rose_apron, 0.0, alpha)

    # Subtle 1px HD erosion on outer silhouette removes 8x8 JPEG magenta ringing cleanly
    # (1px at 350-450px HD is only ~0.2px at final game resolution!)
    solid = (alpha > 0.50).astype(np.uint8) * 255
    eroded = np.array(Image.fromarray(solid, mode="L").filter(ImageFilter.MinFilter(3))) > 0
    # Preserve thin 1-2px details (like cypress tip, tent poles, ropes, crane wires) by
    # only eroding pixels that ALSO show magenta contamination (mag_excess > 2.0)
    ringing = near_bg & (~eroded) & (mag_excess > 2.0)
    alpha = np.where(ringing, np.minimum(alpha, 0.0), alpha)

    # Clean up tiny floating alpha dust specks
    alpha[alpha < 0.10] = 0.0

    # 2. Linear foreground color unmixing against magenta background on semi-transparent edges
    out_r = r.copy()
    out_g = g.copy()
    out_b = b.copy()

    semi = (alpha > 0.05) & (alpha < 0.99)
    if semi.any():
        a_safe = np.maximum(alpha[semi], 0.28)
        out_r[semi] = np.clip((r[semi] - (1.0 - alpha[semi]) * bg_r) / a_safe, 0.0, 255.0)
        out_g[semi] = np.clip((g[semi] - (1.0 - alpha[semi]) * bg_g) / a_safe, 0.0, 255.0)
        out_b[semi] = np.clip((b[semi] - (1.0 - alpha[semi]) * bg_b) / a_safe, 0.0, 255.0)

    # 3. Color Despill on boundary zone: eliminate ANY remaining magenta/rose cast
    new_excess = np.minimum(out_r, out_b) - out_g
    spill_mask = near_bg & (alpha > 0.0) & (new_excess > 1.0)
    if spill_mask.any():
        sp = new_excess[spill_mask]
        out_b[spill_mask] = np.clip(out_b[spill_mask] - sp * 1.25, 0.0, 255.0)
        mag_spill = spill_mask & in_mag_hue
        if mag_spill.any():
            out_r[mag_spill] = np.clip(out_r[mag_spill] - new_excess[mag_spill] * 0.60, 0.0, 255.0)
            out_b[mag_spill] = np.clip(out_b[mag_spill] - new_excess[mag_spill] * 0.45, 0.0, 255.0)

    if dust_trim:
        # Neutralize any residual warm rose tint on sandy edges into authentic golden-tan earth
        rose_edge = near_bg & (alpha > 0.0) & (out_r > out_g + 6.0) & (out_b > out_g - 8.0) & (h >= 300.0)
        if rose_edge.any():
            out_b[rose_edge] = np.minimum(out_b[rose_edge], np.maximum(0.0, out_g[rose_edge] - 12.0))
            out_r[rose_edge] = np.minimum(out_r[rose_edge], out_g[rose_edge] + 22.0)

    # 4. Edge color bleed from clean opaque interior into remaining semi-transparent rim pixels
    clean_core = (alpha >= 0.96) & (new_excess <= 2.0)
    rim_fix = (alpha > 0.0) & (~clean_core) & near_bg & (new_excess > 3.0)
    if rim_fix.any() and clean_core.any():
        core_w = clean_core.astype(np.float32)
        for ch_arr in (out_r, out_g, out_b):
            num_img = Image.fromarray(np.clip(ch_arr * core_w, 0, 255).astype(np.uint8), mode="L")
            den_img = Image.fromarray((core_w * 255).astype(np.uint8), mode="L")
            num_blur = np.array(num_img.filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
            den_blur = np.array(den_img.filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
            valid = rim_fix & (den_blur > 8.0)
            ch_arr[valid] = np.clip((num_blur[valid] / den_blur[valid]) * 255.0, 0.0, 255.0)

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
# Option A Micro-Pixel Quantization + AoE2:DE SE Ground Cast Shadow
# ---------------------------------------------------------------------------
def quantize_foreground_option_a(fg_img: Image.Image, n_colors: int) -> Image.Image:
    """
    Option A Micro-Pixel Quantization:
      - ZERO black cartoon outline pass!
      - Crisp adaptive FASTOCTREE palette quantization (96-128 colors, no noisy dither)
        applied strictly to foreground opaque RGB pixels, preserving sunlit limestone,
        terracotta tiles, and dappled oak/autumn foliage clarity.
    """
    arr = np.array(fg_img, dtype=np.uint8)
    alpha = arr[:, :, 3]
    fg_mask = alpha > 0
    if not fg_mask.any():
        return fg_img

    # Crisp pixel alpha on foreground body (zero fuzzy outer rim!)
    hard_alpha = np.where(alpha >= 92, 255, 0).astype(np.uint8)

    # Extra safety despill check AFTER Lanczos downsampling (prevents any residual tint)
    r = arr[:, :, 0].astype(np.float32)
    g = arr[:, :, 1].astype(np.float32)
    b = arr[:, :, 2].astype(np.float32)
    h, s, _ = rgb_to_hsv_np(arr[:, :, :3].astype(np.float32))
    mag_ex = np.minimum(r, b) - g
    bad_mag = (hard_alpha > 0) & (h >= 258.0) & (h <= 355.0) & (s > 0.10) & (mag_ex > 4.0)
    if bad_mag.any():
        arr[bad_mag, 2] = np.clip(b[bad_mag] - mag_ex[bad_mag] * 1.2, 0, 255).astype(np.uint8)
        arr[bad_mag, 0] = np.clip(r[bad_mag] - mag_ex[bad_mag] * 0.5, 0, 255).astype(np.uint8)

    # Fill transparent pixels with median foreground color before FASTOCTREE so black (0,0,0)
    # doesn't waste a palette slot or bias octree leaf centroids!
    fg_pixels = arr[hard_alpha > 0, :3]
    med_rgb = np.median(fg_pixels, axis=0).astype(np.uint8)
    rgb_for_q = arr[:, :, :3].copy()
    rgb_for_q[hard_alpha == 0] = med_rgb

    q_pil = Image.fromarray(rgb_for_q, mode="RGB").quantize(
        colors=n_colors,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    q_rgb = np.array(q_pil, dtype=np.uint8)

    out = np.zeros_like(arr)
    out[:, :, :3] = q_rgb
    out[:, :, 3] = hard_alpha
    out[hard_alpha == 0, :3] = 0
    return Image.fromarray(out, mode="RGBA")


def synthesize_se_shadow(
    fg_canvas: Image.Image,
    spec: SpriteSpec,
    body_top: int,
    body_bottom: int,
) -> Image.Image:
    """
    Synthesize a crisp, natural AoE2:DE soft translucent ESE/SE directional ground cast
    shadow (rgba(28, 22, 14, ~0.34)) directly beneath the sprite's footprint.

    Uses true 2:1 isometric ground-plane shadow projection:
      - Trees/groves project their rounded leafy canopy silhouette onto the ground plane
        extending cleanly to the right and slightly behind/beside the trunk base (organic
        dappled AoE2 canopy shadow, NEVER clipped flat at the bottom border!).
      - Buildings/walls/towers/wonders project their architectural silhouette cleanly along
        the isometric right-bottom ground faces + a subtle grounded base contact shadow.
    """
    W, H = fg_canvas.size
    fg_arr = np.array(fg_canvas, dtype=np.uint8)
    alpha = fg_arr[:, :, 3] > 0
    if not alpha.any():
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))

    ys, xs = np.where(alpha)
    x_min, x_max = int(xs.min()), int(xs.max())
    y_min, y_max = int(ys.min()), int(ys.max())
    body_h = max(1, y_max - y_min + 1)
    body_w = max(1, x_max - x_min + 1)

    S = 2
    sh_hi = np.zeros((H * S, W * S), dtype=np.float32)

    py = ys.astype(np.float32)
    px = xs.astype(np.float32)

    if spec.category in ("tree", "tree_tall", "grove"):
        # Organic AoE2 tree/grove shadow anchored at root line `y_max`:
        # Flatten tree height onto the isometric ground plane (24% vertical depth) and
        # shear cleanly to the East-Southeast (+x, centered right around the root base).
        height_above = np.maximum(0.0, float(y_max) - py)
        max_dx = max(4.0, (W - 3) - x_max + body_w * 0.14)
        shear_x = min(0.32 if spec.category != "tree_tall" else 0.18, max_dx / max(1.0, float(body_h)))

        # Canopy projects onto ground right around root line: bottom of canopy near y_max,
        # crown extending slightly up-right (-0.18 * height) and right (+shear_x * height)
        # so the rounded canopy silhouette rests naturally on the sunlit meadow!
        sx = px + height_above * shear_x + 1.5
        sy = float(y_max) - height_above * 0.19 + 1.0

        ix = np.round(sx * S).astype(np.int32)
        iy = np.round(sy * S).astype(np.int32)
        valid = (ix >= S) & (ix < (W - 2) * S) & (iy >= S) & (iy < (H - 2) * S)
        sh_hi[iy[valid], ix[valid]] = 1.0

        # Grounded root contact shadow right at trunk base
        roots = height_above <= max(3.0, body_h * 0.08)
        rx = np.round((px[roots] + 1.0) * S).astype(np.int32)
        ry = np.round((py[roots] + 0.8) * S).astype(np.int32)
        rvalid = (rx >= S) & (rx < (W - 2) * S) & (ry >= S) & (ry < (H - 2) * S)
        sh_hi[ry[rvalid], rx[rvalid]] = 1.0
    else:
        # Architectural isometric ground-plane projection:
        # Follow each column's actual isometric base footprint so diamond/diagonal bases
        # cast true 2:1 isometric SE shadows hugging the stone walls!
        col_bottom = np.full(W, float(y_max), dtype=np.float32)
        for x in range(x_min, x_max + 1):
            col_ys = np.where(alpha[:, x])[0]
            if len(col_ys) > 0:
                local_bot = float(col_ys.max())
                clamped = max(local_bot, y_max - body_h * 0.42)
                col_bottom[x] = clamped * 0.82 + y_max * 0.18

        g_y = col_bottom[xs]
        height_above = np.maximum(0.0, g_y - py)

        # Keep projected shadow comfortably inside the right/bottom margins (zero hard clip!)
        max_avail_r = max(3.0, (W - 3) - x_max)
        shear_x = min(spec.shadow_shear_x * 0.78, (max_avail_r + body_w * 0.08) / max(1.0, float(body_h)))
        # Very slight upward-right or nearly horizontal ESE projection (-0.06..+0.03) so
        # the shadow stretches cleanly along the SE ground beside the walls without hitting H-1!
        avail_b = max(1.5, (H - 2.5) - y_max)
        flatten_y = min(0.04, avail_b / max(1.0, float(body_h)))

        sx = px + height_above * shear_x + 1.2
        sy = g_y - height_above * 0.05 + height_above * flatten_y + 1.0

        ix = np.round(sx * S).astype(np.int32)
        iy = np.round(sy * S).astype(np.int32)
        valid = (ix >= S) & (ix < (W - 2) * S) & (iy >= S) & (iy < (H - 2) * S)
        sh_hi[iy[valid], ix[valid]] = 1.0

        # Grounded base ambient occlusion along lower foundation perimeter
        base_band = height_above <= max(2.5, body_h * 0.07)
        bx = np.round((px[base_band] + 0.9) * S).astype(np.int32)
        by = np.round((py[base_band] + 1.0) * S).astype(np.int32)
        bvalid = (bx >= S) & (bx < (W - 2) * S) & (by >= S) & (by < (H - 2) * S)
        sh_hi[by[bvalid], bx[bvalid]] = 1.0

    # Bridge sparse projection pixels at 2x, soften gently, downsample to 1x
    sh_img = Image.fromarray((sh_hi * 255).astype(np.uint8), mode="L")
    sh_img = sh_img.filter(ImageFilter.MaxFilter(5))
    sh_img = sh_img.filter(ImageFilter.GaussianBlur(radius=2.4))
    sh_lo = sh_img.resize((W, H), Image.Resampling.BILINEAR)
    sh_arr = np.array(sh_lo, dtype=np.float32) / 255.0

    # Smooth feather fade across outer 3px of canvas so shadow NEVER has a hard box boundary
    edge_fade = np.ones((H, W), dtype=np.float32)
    edge_fade[0, :] = 0.0
    edge_fade[-1, :] = 0.0
    edge_fade[:, 0] = 0.0
    edge_fade[:, -1] = 0.0
    if W > 6:
        edge_fade[:, -2] *= 0.35
        edge_fade[:, -3] *= 0.72
        edge_fade[:, 1] *= 0.50
    if H > 6:
        edge_fade[-2, :] *= 0.35
        edge_fade[-3, :] *= 0.72
    sh_arr *= edge_fade

    # Shape opacity smoothly with peak = spec.shadow_opacity (~0.34 -> alpha 87)
    sh_alpha = np.clip(np.power(sh_arr, 0.88) * spec.shadow_opacity * 255.0, 0, 255).astype(np.uint8)
    sh_alpha[sh_alpha < 5] = 0

    shadow_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    shadow_rgba[:, :, 0] = 28
    shadow_rgba[:, :, 1] = 22
    shadow_rgba[:, :, 2] = 14
    shadow_rgba[:, :, 3] = sh_alpha
    shadow_rgba[sh_alpha == 0, :3] = 0
    return Image.fromarray(shadow_rgba, mode="RGBA")


def build_single_sprite(hd_rgba: Image.Image, spec: SpriteSpec) -> Tuple[Image.Image, float]:
    """
    Downsample HD sprite to exact target dimensions (preserving exact aspect ratio),
    apply Option A micro-pixel quantization (NO black outline!), synthesize AoE2 SE
    cast shadow underneath, and compute exact ground anchorY (with anchorX = 0.5).
    """
    tw, th = spec.target_w, spec.target_h

    # Reserve room for SE cast shadow while keeping building/tree generous & crisp
    pad_r = max(3, int(round(tw * spec.shadow_pad_right)))
    pad_l = max(1, int(round(tw * 0.03)))
    pad_b = max(2, int(round(th * spec.shadow_pad_bottom)))
    pad_t = 1

    avail_w = max(8, tw - pad_l - pad_r)
    avail_h = max(8, th - pad_t - pad_b)

    # Uniform scale preserving exact natural isometric proportion
    scale = min(avail_w / hd_rgba.width, avail_h / hd_rgba.height)
    dw = max(1, int(round(hd_rgba.width * scale)))
    dh = max(1, int(round(hd_rgba.height * scale)))

    # Crisp Lanczos downsample (separately on premultiplied RGBA so transparent pixels never bleed dark!)
    hd_arr = np.array(hd_rgba, dtype=np.float32)
    a_hd = hd_arr[:, :, 3:4] / 255.0
    premul = np.zeros_like(hd_arr)
    premul[:, :, :3] = hd_arr[:, :, :3] * a_hd
    premul[:, :, 3] = hd_arr[:, :, 3]

    # Resize each channel with LANCZOS for artifact-free premultiplied downsampling
    resized_ch = []
    for c in range(4):
        ch_im = Image.fromarray(np.clip(np.round(premul[:, :, c]), 0, 255).astype(np.uint8), mode="L")
        ch_rs = ch_im.resize((dw, dh), Image.Resampling.LANCZOS)
        resized_ch.append(np.array(ch_rs, dtype=np.float32))

    rs_a = resized_ch[3]
    out_fg = np.zeros((dh, dw, 4), dtype=np.uint8)
    valid_a = rs_a > 12.0
    for c in range(3):
        unpre = np.zeros((dh, dw), dtype=np.float32)
        unpre[valid_a] = np.clip((resized_ch[c][valid_a] / (rs_a[valid_a] / 255.0)), 0.0, 255.0)
        out_fg[:, :, c] = np.round(unpre).astype(np.uint8)
    out_fg[:, :, 3] = np.clip(np.round(rs_a), 0, 255).astype(np.uint8)
    out_fg[~valid_a] = 0

    fg_small = Image.fromarray(out_fg, mode="RGBA")

    # Gentle micro-sharpen on RGB BEFORE quantization so limestone blocks, terracotta tile
    # courses, and oak leaf clusters read crisply at game resolution (Option A micro-pixel feel!)
    fg_rgb = fg_small.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.7, percent=32, threshold=3))
    fg_sharp_arr = np.array(fg_small, dtype=np.uint8)
    fg_sharp_arr[:, :, :3] = np.array(fg_rgb, dtype=np.uint8)
    fg_sharp_arr[fg_sharp_arr[:, :, 3] == 0, :3] = 0
    fg_small = Image.fromarray(fg_sharp_arr, mode="RGBA")

    # Option A adaptive FASTOCTREE quantization (ZERO black cartoon outline!)
    fg_quant = quantize_foreground_option_a(fg_small, n_colors=spec.palette_colors)

    # Place foreground onto exact (tw, th) canvas:
    # Center horizontally around tw*0.5 (with tiny nudge if needed so SE shadow stays unclipped)
    cx_target = int(round(tw * 0.5))
    paste_x = max(pad_l, min(tw - dw - pad_r, cx_target - dw // 2))
    # Align bottom of foreground near th - pad_b so ground sits predictably near bottom
    paste_y = max(pad_t, th - pad_b - dh)

    fg_canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    fg_canvas.paste(fg_quant, (paste_x, paste_y))

    # Synthesize crisp soft translucent SE ground cast shadow directly beneath sprite
    shadow_canvas = synthesize_se_shadow(
        fg_canvas, spec, body_top=paste_y, body_bottom=paste_y + dh - 1
    )

    # Composite quantized foreground OVER smooth translucent SE cast shadow
    combined = Image.alpha_composite(shadow_canvas, fg_canvas)

    # Final hygiene: ensure RGB == (0,0,0) wherever alpha == 0
    comb_arr = np.array(combined, dtype=np.uint8)
    comb_arr[comb_arr[:, :, 3] == 0, :3] = 0
    combined = Image.fromarray(comb_arr, mode="RGBA")

    # Compute exact ground contact anchorY (fraction of frame height)
    ground_y_px = paste_y + dh * spec.anchor_y_bias
    anchor_y = round(min(0.96, max(0.65, ground_y_px / th)), 4)
    return combined, anchor_y


# ---------------------------------------------------------------------------
# MaxRects BSSF Texture Atlas Packer (2px Transparent Padding)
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
    ordered = sorted(sprites, key=lambda item: (-max(item[1].width, item[1].height), -(item[1].width * item[1].height), item[0]))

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
                frames[key] = {
                    "x": px,
                    "y": py,
                    "w": img.width,
                    "h": img.height,
                    "anchorX": 0.5,
                    "anchorY": anchor_y,
                }
            # Sort manifest frames cleanly in spec order
            spec_order = {s.key: i for i, s in enumerate(SPRITE_SPECS)}
            sorted_frames = {k: frames[k] for k in sorted(frames.keys(), key=lambda k: spec_order.get(k, 999))}
            return sheet, sorted_frames

    raise RuntimeError("Could not pack all sprites into <= 2048x1024 atlas!")


# ---------------------------------------------------------------------------
# QA Verification Helpers (Zero-Magenta Audit + Sunlit Meadow QA Sheets)
# ---------------------------------------------------------------------------
def create_sunlit_meadow_backdrop(width: int, height: int) -> Image.Image:
    """Create a realistic sunlit warm golden-ochre AoE2 meadow backdrop for Visual QA."""
    rng = np.random.default_rng(42)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)

    # Warm sunlit golden-ochre earth with gentle olive grass tufts matching Panel A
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
    """Count any remaining magenta-tinted opaque/semi-opaque pixels as an automated QA check."""
    arr = np.array(img, dtype=np.uint8)
    alpha = arr[:, :, 3]
    vis = alpha > 20
    if not vis.any():
        return 0, 0.0
    rgb_f = arr[:, :, :3].astype(np.float32)
    h, s, _ = rgb_to_hsv_np(rgb_f)
    mag_ex = np.minimum(rgb_f[:, :, 0], rgb_f[:, :, 2]) - rgb_f[:, :, 1]
    bad = vis & (h >= 270.0) & (h <= 340.0) & (s > 0.22) & (mag_ex > 16.0)
    cnt = int(bad.sum())
    pct = 100.0 * cnt / max(1, int(vis.sum()))
    return cnt, pct


def render_qa_sheets(sprites: List[Tuple[str, Image.Image, float]]) -> None:
    """
    Render:
      1. aoe2_land_atlas_qa.png — All 42 sprites at 2x crisp pixel scale on sunlit warm
         golden-ochre AoE2 meadow with labels, dimensions, and ground anchor ticks!
      2. aoe2_land_atlas_qa_diorama.png — Mini AoE2 Mediterranean town diorama test
         verifying walls, gates, tower, trees, groves, houses, windmill, temple, fortress,
         and golden Acropolis Wonder harmonizing together on sunlit grass!
    """
    QA_DIR.mkdir(parents=True, exist_ok=True)
    sprite_map = {k: (im, ay) for k, im, ay in sprites}

    # --- 1. Full 42-sprite QA Grid at 2x nearest-neighbor scale ---
    cols = 6
    rows = math.ceil(len(sprites) / cols)
    scale = 2
    cell_w = 310
    cell_h = 285
    margin = 20
    header_h = 48
    W = margin * 2 + cols * cell_w
    H = header_h + margin * 2 + rows * cell_h

    canvas = create_sunlit_meadow_backdrop(W, H)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, header_h], fill=(42, 34, 24, 235))
    draw.text(
        (20, 14),
        f"AoE2:DE Option-A No-Outline Land Sprite Atlas QA ({len(sprites)} sprites @ 2x NEAREST on sunlit meadow)",
        fill=(248, 232, 192, 255),
    )

    for idx, (key, img, anchor_y) in enumerate(sprites):
        r = idx // cols
        c = idx % cols
        cx = margin + c * cell_w
        cy = header_h + margin + r * cell_h

        # Subtle cell separator frame
        draw.rectangle([cx + 4, cy + 4, cx + cell_w - 4, cy + cell_h - 4], outline=(145, 118, 74, 140), width=1)

        # Crisp 2x NEAREST upscale so every single pixel & edge is exposed!
        up = img.resize((img.width * scale, img.height * scale), Image.Resampling.NEAREST)
        px = cx + (cell_w - up.width) // 2
        py = cy + (cell_h - 26 - up.height) // 2 + 4
        canvas.alpha_composite(up, (px, py))

        # Tiny subtle cyan crosshair tick at (anchorX, anchorY) on the side margins
        ay_px = py + int(round(up.height * anchor_y))
        ax_px = px + int(round(up.width * 0.5))
        draw.line([(cx + 8, ay_px), (cx + 15, ay_px)], fill=(60, 150, 195, 180), width=1)
        draw.line([(ax_px, cy + cell_h - 32), (ax_px, cy + cell_h - 27)], fill=(60, 150, 195, 180), width=1)

        # Label bar
        draw.rectangle([cx + 5, cy + cell_h - 26, cx + cell_w - 5, cy + cell_h - 5], fill=(40, 32, 22, 195))
        draw.text(
            (cx + 10, cy + cell_h - 22),
            f"{key}  ({img.width}x{img.height})",
            fill=(246, 234, 200, 255),
        )

    canvas.convert("RGB").save(QA_SHEET_PATH, format="PNG")

    # --- 2. Mini AoE2 Mediterranean City Diorama Verification (2x crisp) ---
    dw, dh = 640, 360
    diorama = create_sunlit_meadow_backdrop(dw, dh)

    # Painter's-order (sorted by ground anchor Y) mini town vignette
    placements = [
        # Background forest band
        ("aoe_grove_green", 64, 92),
        ("aoe_grove_autumn", 148, 84),
        ("aoe_tree_oak_1", 215, 76),
        ("aoe_tree_pine_1", 565, 86),
        ("aoe_grove_green", 592, 108),
        # Acropolis Wonder crowning top center
        ("aoe_wonder_citadel", 322, 148),
        ("aoe_tree_cypress_1", 232, 136),
        ("aoe_tree_cypress_1", 412, 140),
        # Midground civic district & fortress
        ("aoe_e3_fortress", 122, 182),
        ("aoe_e2_temple", 490, 174),
        ("aoe_aqueduct_arch", 574, 188),
        ("aoe_e2_market", 316, 232),
        ("aoe_e2_villa", 442, 240),
        ("aoe_e3_insula", 212, 244),
        ("aoe_e2_house", 538, 256),
        ("aoe_e2_windmill", 88, 266),
        ("aoe_tree_autumn_1", 154, 276),
        # Foreground city wall + gate + tower + pioneer camp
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
        px = int(round(gx - im.width * 0.5))
        py = int(round(gy - im.height * ay))
        diorama.alpha_composite(im, (px, py))

    # Save at 2x crisp NEAREST (1280x720) to match Starfire viewport pixel scale!
    diorama_2x = diorama.resize((dw * 2, dh * 2), Image.Resampling.NEAREST)
    diorama_2x.convert("RGB").save(QA_SCENE_PATH, format="PNG")

    # --- 3. 4x Macro Edge & Shadow Inspection Strip (on meadow + white) ---
    zoom_keys = [
        "aoe_grove_green",
        "aoe_map_city_stone",
        "aoe_e2_foundry",
        "aoe_e3_furnace",
        "aoe_e3_mine",
        "aoe_gate_ne",
        "aoe_aqueduct_arch",
        "aoe_wonder_citadel",
    ]
    z_scale = 3
    z_cols = 4
    z_rows = 2
    z_cw, z_ch = 460, 410
    z_canvas = create_sunlit_meadow_backdrop(z_cols * z_cw, z_rows * z_ch)
    z_draw = ImageDraw.Draw(z_canvas)
    for i, key in enumerate(zoom_keys):
        im, _ = sprite_map[key]
        r, c = i // z_cols, i % z_cols
        bx, by = c * z_cw, r * z_ch
        # Right half of each cell shows crisp white backdrop to expose ANY residual pink fringe!
        z_draw.rectangle([bx + z_cw // 2, by, bx + z_cw - 1, by + z_ch - 1], fill=(246, 246, 246, 255))
        z_draw.rectangle([bx, by, bx + z_cw - 1, by + z_ch - 1], outline=(90, 72, 48, 200), width=1)
        up = im.resize((im.width * z_scale, im.height * z_scale), Image.Resampling.NEAREST)
        px = bx + (z_cw - up.width) // 2
        py = by + (z_ch - 26 - up.height) // 2
        z_canvas.alpha_composite(up, (px, py))
        z_draw.rectangle([bx + 2, by + z_ch - 24, bx + z_cw - 2, by + z_ch - 2], fill=(35, 28, 20, 210))
        z_draw.text((bx + 10, by + z_ch - 20), f"{key} @ 3x (meadow | white)", fill=(248, 236, 200, 255))
    z_canvas.convert("RGB").save(QA_ZOOM_PATH, format="PNG")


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

    print("2/4 Applying Option-A micro-pixel quantization & AoE2 SE shadow synthesis...")
    built_sprites: List[Tuple[str, Image.Image, float]] = []
    magenta_warnings = []
    for spec in SPRITE_SPECS:
        hd_im = hd_by_sheet[spec.sheet_idx][(spec.row, spec.col)]
        final_im, anchor_y = build_single_sprite(hd_im, spec)
        bad_cnt, bad_pct = audit_sprite_magenta(spec.key, final_im)
        if bad_cnt > 0:
            magenta_warnings.append((spec.key, bad_cnt, bad_pct))
        built_sprites.append((spec.key, final_im, anchor_y))

    print(f"   Built {len(built_sprites)} sprites. Magenta-halo audit warnings: {len(magenta_warnings)}")
    for k, cnt, pct in magenta_warnings:
        print(f"   [WARN] {k}: {cnt} magenta-ish px ({pct:.3f}%)")

    print("3/4 Packing lossless WebP atlas & writing manifest JSON...")
    atlas_img, frames_json = pack_atlas(built_sprites, padding=PADDING)

    # Verify zeroed transparent RGB across entire atlas
    atlas_arr = np.array(atlas_img, dtype=np.uint8)
    atlas_arr[atlas_arr[:, :, 3] == 0, :3] = 0
    atlas_img = Image.fromarray(atlas_arr, mode="RGBA")

    atlas_img.save(OUT_WEBP, format="WEBP", lossless=True, exact=True, quality=100, method=6)

    manifest = {
        "sheet": "./assets/atlases/aoe2_land_atlas.webp",
        "width": atlas_img.width,
        "height": atlas_img.height,
        "frames": frames_json,
    }
    OUT_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Round-trip lossless pixel-exact + gutter verification
    reloaded = np.array(Image.open(OUT_WEBP).convert("RGBA"), dtype=np.uint8)
    assert np.array_equal(reloaded, atlas_arr), "Lossless WebP round-trip mismatch!"
    transparent_nonzero = ((reloaded[:, :, 3] == 0) & (reloaded[:, :, :3].any(axis=2))).sum()
    assert transparent_nonzero == 0, f"Found {transparent_nonzero} non-zero RGB transparent pixels!"

    # Verify 2px transparent border around every single packed frame
    for key, f in frames_json.items():
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        assert x >= PADDING and y >= PADDING
        assert x + w + PADDING <= atlas_img.width and y + h + PADDING <= atlas_img.height
        # Check 1px immediate outer gutter ring is strictly transparent
        assert reloaded[y - 1, x - 1 : x + w + 1, 3].max() == 0, f"Top gutter bleed on {key}"
        assert reloaded[y + h, x - 1 : x + w + 1, 3].max() == 0, f"Bottom gutter bleed on {key}"
        assert reloaded[y - 1 : y + h + 1, x - 1, 3].max() == 0, f"Left gutter bleed on {key}"
        assert reloaded[y - 1 : y + h + 1, x + w, 3].max() == 0, f"Right gutter bleed on {key}"

    fill_px = sum(f["w"] * f["h"] for f in frames_json.values())
    fill_ratio = fill_px / (atlas_img.width * atlas_img.height)
    print(
        f"   Packed {len(frames_json)} frames into {OUT_WEBP.name} "
        f"({atlas_img.width}x{atlas_img.height}, {OUT_WEBP.stat().st_size:,} bytes, "
        f"fill={fill_ratio:.1%}) — round-trip & gutter checks PASSED!"
    )

    print("4/4 Rendering visual QA sheets on sunlit warm golden-ochre meadow...")
    render_qa_sheets(built_sprites)
    print(f"   QA sheet:   {QA_SHEET_PATH}")
    print(f"   QA diorama: {QA_SCENE_PATH}")


if __name__ == "__main__":
    main()
