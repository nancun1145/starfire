#!/usr/bin/env python3
"""
Build Starfire's Phase 1.2c 2x HD Full True-Color Pure Aquatic Ocean Sprite Atlas.

Reads the 4 HD master sprite sheets on pure #FF0000 chroma-key backgrounds:
  - assets/hd_masters/aoe2_ocean_sheet_1.webp
  - assets/hd_masters/aoe2_ocean_sheet_2.webp
  - assets/hd_masters/aoe2_ocean_sheet_3.webp
  - assets/hd_masters/aoe2_ocean_sheet_4.webp

Pipeline:
  1. Connected-component isolation per 3x3 sprite sheet (zero clipping across cell borders).
  2. Closed-form foreground-propagated red chroma-key alpha matting + red-channel despill
     + 100% Pure Aquatic color-purity enforcement (zero red halo, zero warm orange/red/brown/
     yellow/terrestrial grass).
  3. Full 24-bit true-color premultiplied-alpha Lanczos resize to 2x HD physical dimensions
     (phys_w = spec.w * HD_SCALE, phys_h = spec.h * HD_SCALE) with silky smooth anti-aliased
     alpha edges, subtle interior micro-detail crispness, and post-resize aquatic purity clamp.
  4. Enhanced silky SE directional seabed cast shadow + grounded foundation contact AO
     peaking at rgba(4, 18, 30, 0.42) scaled cleanly for HD_SCALE = 2.
  5. MaxRects BSSF packing with strict 4px physical (2px logical) transparent gutter &
     zeroed transparent RGB into:
       - assets/atlases/aoe2_ocean_atlas.webp
       - assets/atlases/aoe2_ocean_atlas.json (with @2x meta resolution/scale + logicalW/H)
  6. Automated reloaded-WebP pixel, gutter, chroma-halo, outline, and 0.00% warm-pixel purity
     QA audit, plus a labeled native 2x HD visual QA sheet over a sunlit turquoise-teal seabed.
"""

from __future__ import annotations

import argparse
import io
import json
import math
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_DIR = REPO_ROOT / "assets" / "hd_masters"
ATLAS_DIR = REPO_ROOT / "assets" / "atlases"
OUT_WEBP = ATLAS_DIR / "aoe2_ocean_atlas.webp"
OUT_JSON = ATLAS_DIR / "aoe2_ocean_atlas.json"

DEFAULT_QA_PATH = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "953f7772-6f96-4acf-81b6-9ac082d401ec/scratch/phase1_hd/aoe2_ocean_hd_qa.png"
)

HD_SCALE = 2
PADDING = 4                 # 4px physical (2px logical) transparent gutter for WebGL LINEAR
MAX_ATLAS_SIZE = 2048
SHADOW_RGB = (3, 18, 30)
SHADOW_ALPHA = 0.64         # Razor-tight zero-gap grounded contact AO crease directly beneath coral/basalt foundations
CAST_SHADOW_ALPHA = 0.38    # True zero-gap ground-plane SE seabed cast shadow emerging directly from footprint


@dataclass(frozen=True)
class SpriteSpec:
    key: str
    w: int
    h: int
    sheet: int      # 1..4
    row: int        # 0..2
    col: int        # 0..2
    group: str
    anchor_y: float
    shadow_strength: float = 1.0
    low_profile: bool = False


# Exact 36 required pure-aquatic AoE2 frames across the 4 3x3 HD master sheets
SPRITE_SPECS: List[SpriteSpec] = [
    # Sheet 1 — Reef Groves, Kelp, Corals, Cleared Reef, Day-1 Vent & Conduit
    SpriteSpec("aoe_o_grove_1",   124,  96, 1, 0, 0, "Reef Groves, Kelp & Corals", 0.85, 0.95),
    SpriteSpec("aoe_o_grove_2",   124,  96, 1, 0, 1, "Reef Groves, Kelp & Corals", 0.85, 0.95),
    SpriteSpec("aoe_o_kelp_1",     54,  74, 1, 0, 2, "Reef Groves, Kelp & Corals", 0.89, 0.85),
    SpriteSpec("aoe_o_kelp_2",     58,  78, 1, 1, 0, "Reef Groves, Kelp & Corals", 0.89, 0.85),
    SpriteSpec("aoe_o_coral_1",    56,  54, 1, 1, 1, "Reef Groves, Kelp & Corals", 0.86, 0.90),
    SpriteSpec("aoe_o_coral_2",    54,  60, 1, 1, 2, "Reef Groves, Kelp & Corals", 0.86, 0.90),
    SpriteSpec("aoe_o_cleared_1",  38,  24, 1, 2, 0, "Reef Groves, Kelp & Corals", 0.78, 0.65, low_profile=True),
    SpriteSpec("aoe_o_hearth",     68,  52, 1, 2, 1, "Reef Groves, Kelp & Corals", 0.84, 0.90),
    SpriteSpec("aoe_o_conduit",    76,  56, 1, 2, 2, "Basalt Walls, Gates & Conduit", 0.84, 1.00),

    # Sheet 2 — Basalt Walls, Gates, Watchtower, Rift Mine & Layer-1 Map Cities
    SpriteSpec("aoe_o_wall_ne",    60,  44, 2, 0, 0, "Basalt Walls, Gates & Conduit", 0.78, 0.95),
    SpriteSpec("aoe_o_wall_nw",    60,  44, 2, 0, 1, "Basalt Walls, Gates & Conduit", 0.78, 0.95),
    SpriteSpec("aoe_o_tower",      54,  84, 2, 0, 2, "Basalt Walls, Gates & Conduit", 0.89, 1.00),
    SpriteSpec("aoe_o_gate_ne",    88,  78, 2, 1, 0, "Basalt Walls, Gates & Conduit", 0.84, 1.00),
    SpriteSpec("aoe_o_gate_nw",    88,  78, 2, 1, 1, "Basalt Walls, Gates & Conduit", 0.84, 1.00),
    SpriteSpec("aoe_o_e3_mine",    78,  64, 2, 1, 2, "Era 2/3 Landmarks & Industry", 0.84, 1.00),
    SpriteSpec("aoe_o_map_city_1", 44,  34, 2, 2, 0, "Layer 1 Miniature Map Cities", 0.84, 0.80, low_profile=True),
    SpriteSpec("aoe_o_map_city_2", 54,  40, 2, 2, 1, "Layer 1 Miniature Map Cities", 0.85, 0.85, low_profile=True),
    SpriteSpec("aoe_o_map_city_3", 64,  48, 2, 2, 2, "Layer 1 Miniature Map Cities", 0.86, 0.90),

    # Sheet 3 — Era 1 & Era 2 Monumental Reef Architecture
    SpriteSpec("aoe_o_e1_hut",     56,  48, 3, 0, 0, "Era 1 & Era 2 Reef Architecture", 0.84, 0.95),
    SpriteSpec("aoe_o_e1_hall",    76,  58, 3, 0, 1, "Era 1 & Era 2 Reef Architecture", 0.84, 0.95),
    SpriteSpec("aoe_o_e1_granary", 64,  58, 3, 0, 2, "Era 1 & Era 2 Reef Architecture", 0.85, 0.95),
    SpriteSpec("aoe_o_e1_workshop",72,  56, 3, 1, 0, "Era 1 & Era 2 Reef Architecture", 0.84, 0.95),
    SpriteSpec("aoe_o_e2_house",   68,  58, 3, 1, 1, "Era 1 & Era 2 Reef Architecture", 0.85, 1.00),
    SpriteSpec("aoe_o_e2_villa",   88,  74, 3, 1, 2, "Era 1 & Era 2 Reef Architecture", 0.84, 1.00),
    SpriteSpec("aoe_o_e2_turbine", 68,  78, 3, 2, 0, "Era 1 & Era 2 Reef Architecture", 0.88, 1.00),
    SpriteSpec("aoe_o_e2_market", 104,  82, 3, 2, 1, "Era 1 & Era 2 Reef Architecture", 0.84, 1.00),
    SpriteSpec("aoe_o_e2_foundry", 92,  76, 3, 2, 2, "Era 1 & Era 2 Reef Architecture", 0.85, 1.00),

    # Sheet 4 — Era 2/3 Monumental Landmarks & Aquatic Wonders
    SpriteSpec("aoe_o_e2_temple",   96,  84, 4, 0, 0, "Era 2/3 Landmarks & Industry", 0.85, 1.00),
    SpriteSpec("aoe_o_e2_port",     96,  74, 4, 0, 1, "Era 2/3 Landmarks & Industry", 0.84, 1.00),
    SpriteSpec("aoe_o_e3_insula",   88,  86, 4, 0, 2, "Era 2/3 Landmarks & Industry", 0.88, 1.00),
    SpriteSpec("aoe_o_e3_furnace", 102,  88, 4, 1, 0, "Era 2/3 Landmarks & Industry", 0.86, 1.00),
    SpriteSpec("aoe_o_e3_academy", 118,  96, 4, 1, 1, "Era 2/3 Landmarks & Industry", 0.85, 1.00),
    SpriteSpec("aoe_o_e3_fortress",124, 104, 4, 1, 2, "Era 2/3 Landmarks & Industry", 0.85, 1.00),
    SpriteSpec("aoe_o_wonder_1",   112,  92, 4, 2, 0, "Monumental Aquatic Wonders", 0.85, 1.00),
    SpriteSpec("aoe_o_wonder_2",   124, 104, 4, 2, 1, "Monumental Aquatic Wonders", 0.86, 1.00),
    SpriteSpec("aoe_o_wonder_3",   144, 126, 4, 2, 2, "Monumental Aquatic Wonders", 0.86, 1.00),
]

# Preserve canonical ordering matching the prompt specification for JSON manifest
CANONICAL_ORDER: List[str] = [
    "aoe_o_grove_1", "aoe_o_grove_2", "aoe_o_kelp_1", "aoe_o_kelp_2",
    "aoe_o_coral_1", "aoe_o_coral_2", "aoe_o_cleared_1", "aoe_o_hearth",
    "aoe_o_wall_ne", "aoe_o_wall_nw", "aoe_o_tower", "aoe_o_gate_ne",
    "aoe_o_gate_nw", "aoe_o_conduit",
    "aoe_o_e1_hut", "aoe_o_e1_hall", "aoe_o_e1_granary", "aoe_o_e1_workshop",
    "aoe_o_e2_house", "aoe_o_e2_villa", "aoe_o_e2_turbine", "aoe_o_e2_market",
    "aoe_o_e2_foundry",
    "aoe_o_e2_temple", "aoe_o_e2_port", "aoe_o_e3_insula", "aoe_o_e3_furnace",
    "aoe_o_e3_academy", "aoe_o_e3_fortress", "aoe_o_e3_mine",
    "aoe_o_wonder_1", "aoe_o_wonder_2", "aoe_o_wonder_3",
    "aoe_o_map_city_1", "aoe_o_map_city_2", "aoe_o_map_city_3",
]


# ============================================================================
# Stage 1: Fast Connected-Component 3x3 Sheet Extraction
# ============================================================================

def _dilate_binary(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy == 0 and dx == 0:
                continue
            sy0 = max(0, -dy)
            sy1 = h - max(0, dy)
            sx0 = max(0, -dx)
            sx1 = w - max(0, dx)
            ty0 = max(0, dy)
            ty1 = h - max(0, -dy)
            tx0 = max(0, dx)
            tx1 = w - max(0, -dx)
            out[ty0:ty1, tx0:tx1] |= mask[sy0:sy1, sx0:sx1]
    return out


def _connected_components_2d(mask: np.ndarray) -> Tuple[np.ndarray, List[dict]]:
    """Fast 8-connected components on a small binary mask (e.g. 256x256 or 512x512)."""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    comps: List[dict] = []
    cur = 0
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if labels[y0, x0] != 0:
            continue
        cur += 1
        q = deque([(y0, x0)])
        labels[y0, x0] = cur
        min_x = max_x = x0
        min_y = max_y = y0
        sum_x = 0.0
        sum_y = 0.0
        cnt = 0
        while q:
            cy, cx = q.popleft()
            cnt += 1
            sum_x += cx
            sum_y += cy
            if cx < min_x: min_x = cx
            if cx > max_x: max_x = cx
            if cy < min_y: min_y = cy
            if cy > max_y: max_y = cy
            y_lo = cy - 1 if cy > 0 else 0
            y_hi = cy + 2 if cy + 1 < h else h
            x_lo = cx - 1 if cx > 0 else 0
            x_hi = cx + 2 if cx + 1 < w else w
            for ny in range(y_lo, y_hi):
                for nx in range(x_lo, x_hi):
                    if mask[ny, nx] and labels[ny, nx] == 0:
                        labels[ny, nx] = cur
                        q.append((ny, nx))
        comps.append({
            "id": cur,
            "area": cnt,
            "cx": sum_x / cnt,
            "cy": sum_y / cnt,
            "bbox": (min_x, min_y, max_x + 1, max_y + 1),
        })
    return labels, comps


def extract_sheet_cells(sheet_rgb: np.ndarray) -> Dict[Tuple[int, int], Tuple[np.ndarray, np.ndarray]]:
    """
    Isolates all 9 sprites on a 3x3 pure-#FF0000 sheet using solid-core connected
    components plus non-overlapping competitive territory expansion for soft glow halos.
    Returns dict[(row, col)] = (crop_rgb, crop_allowed_mask).
    """
    H, W = sheet_rgb.shape[:2]
    R = sheet_rgb[:, :, 0].astype(np.int16)
    G = sheet_rgb[:, :, 1].astype(np.int16)
    B = sheet_rgb[:, :, 2].astype(np.int16)
    M = np.maximum(G, B)
    s = R - M

    # Solid core mask (excludes ultra-faint outer glow wisps so adjacent cells never bridge)
    core_full = (s < 145) & ~((R > 195) & (M < 45))

    # Downsample 2x via max pooling for fast connected components
    h2, w2 = H // 2, W // 2
    core_small = core_full[: h2 * 2, : w2 * 2].reshape(h2, 2, w2, 2).any(axis=(1, 3))
    core_closed = _dilate_binary(core_small, radius=1)

    labels, comps = _connected_components_2d(core_closed)
    comps.sort(key=lambda c: c["area"], reverse=True)
    if len(comps) < 9:
        raise RuntimeError(f"Expected 9 sprite components on sheet, found {len(comps)}")

    major = comps[:9]
    minor = comps[9:]

    # Assign each of the 9 major components to its (row, col) cell via global shortest distance
    cell_centers = [((r + 0.5) * h2 / 3.0, (c + 0.5) * w2 / 3.0, r, c) for r in range(3) for c in range(3)]
    assigned: Dict[Tuple[int, int], dict] = {}
    used_ids = set()
    pairs = []
    for cy_t, cx_t, r, c in cell_centers:
        for comp in major:
            d = math.hypot(comp["cx"] - cx_t, comp["cy"] - cy_t)
            pairs.append((d, r, c, comp))
    pairs.sort(key=lambda t: t[0])
    for d, r, c, comp in pairs:
        if (r, c) in assigned or comp["id"] in used_ids:
            continue
        assigned[(r, c)] = comp
        used_ids.add(comp["id"])

    if len(assigned) != 9:
        raise RuntimeError(f"Failed to assign all 9 cells cleanly: got {len(assigned)}")

    # Map each assigned (row, col) to integer cell index 1..9
    rc_list = sorted(assigned.keys())
    rc_to_idx = {rc: i + 1 for i, rc in enumerate(rc_list)}

    owner = np.zeros((h2, w2), dtype=np.int16)
    for rc, comp in assigned.items():
        owner[labels == comp["id"]] = rc_to_idx[rc]

    # Merge any minor detached core bits (e.g. kelp tip or plume core) into nearest major component
    for m in minor:
        if m["area"] < 2:
            continue
        best_rc = min(
            assigned.keys(),
            key=lambda rc: math.hypot(m["cx"] - assigned[rc]["cx"], m["cy"] - assigned[rc]["cy"]),
        )
        bx0, by0, bx1, by1 = assigned[best_rc]["bbox"]
        mx0, my0, mx1, my1 = m["bbox"]
        dist_x = max(0, bx0 - mx1, mx0 - bx1)
        dist_y = max(0, by0 - my1, my0 - by1)
        if math.hypot(dist_x, dist_y) <= 26:
            owner[labels == m["id"]] = rc_to_idx[best_rc]

    # Competitive Voronoi expansion (up to 10 small-px = 20 full-px) to capture soft glow halos
    # cleanly without EVER overlapping or stealing from an adjacent sprite's territory!
    for _ in range(10):
        unowned = owner == 0
        if not np.any(unowned):
            break
        nxt = owner.copy()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sy0 = max(0, -dy); sy1 = h2 - max(0, dy)
            sx0 = max(0, -dx); sx1 = w2 - max(0, dx)
            ty0 = max(0, dy);  ty1 = h2 - max(0, -dy)
            tx0 = max(0, dx);  tx1 = w2 - max(0, -dx)
            src_o = owner[sy0:sy1, sx0:sx1]
            dst_o = nxt[ty0:ty1, tx0:tx1]
            fill = (dst_o == 0) & (src_o > 0)
            dst_o[fill] = src_o[fill]
        owner = nxt

    owner_full = np.repeat(np.repeat(owner, 2, axis=0), 2, axis=1)
    # Include soft glow regions in bounding calculation
    halo_full = (s < 224) | (M >= 16)

    result: Dict[Tuple[int, int], Tuple[np.ndarray, np.ndarray]] = {}
    for rc in rc_list:
        cidx = rc_to_idx[rc]
        allowed = owner_full == cidx
        active = allowed & halo_full
        ys, xs = np.nonzero(active)
        pad = 6
        y0 = max(0, int(ys.min()) - pad)
        y1 = min(H, int(ys.max()) + 1 + pad)
        x0 = max(0, int(xs.min()) - pad)
        x1 = min(W, int(xs.max()) + 1 + pad)
        result[rc] = (sheet_rgb[y0:y1, x0:x1].copy(), allowed[y0:y1, x0:x1].copy())

    return result


# ============================================================================
# Stage 2: Closed-Form Foreground-Propagated Red Chroma-Key + Aquatic Purity
# ============================================================================

def chroma_key_red_aquatic(crop_rgb: np.ndarray, allowed_mask: np.ndarray) -> np.ndarray:
    """
    High-precision closed-form matte extraction over pure #FF0000 chroma-key red,
    preserving luminous cyan plumes and lacy fan corals with 0% red halo.
    """
    H, W = crop_rgb.shape[:2]
    rgb = crop_rgb.astype(np.float32)
    R, G, B = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    M = np.maximum(G, B)
    s = R - M

    # Estimate exact local red background color from pure-red pixels in the crop
    pure_bg = (R > 225) & (M < 12) & (s > 215)
    if np.any(pure_bg):
        bg_col = np.array([
            float(np.median(R[pure_bg])),
            float(np.median(G[pure_bg])),
            float(np.median(B[pure_bg])),
        ], dtype=np.float32)
    else:
        bg_col = np.array([252.0, 1.5, 0.5], dtype=np.float32)

    # Classify regions:
    # - sure_fg: inside allowed_mask and clearly non-red/non-pink (cool aquatic or neutral pearl)
    # - sure_bg: outside allowed_mask OR clearly flat chroma red
    is_pink_bloom = (R > G + 8.0) & ((B - R) < 22.0)
    sure_fg = allowed_mask & (~is_pink_bloom) & (
        ((s <= 14.0) & ~((R > 190.0) & (M < 40.0)))
        | ((M >= 195.0) & (s <= 18.0))
    )
    sure_bg = (~allowed_mask) | ((s >= 224.0) & (M <= 16.0))
    unknown = (~sure_fg) & (~sure_bg)

    # Propagate nearest sure-foreground RGB outward into the unknown edge/glow band
    fg_rgb = np.zeros_like(rgb)
    fg_rgb[sure_fg] = rgb[sure_fg]
    # Pre-despill sure_fg reference so propagated colors never carry red or pink/magenta bounce
    fg_g = fg_rgb[:, :, 1]
    fg_b = fg_rgb[:, :, 2]
    fg_m = np.maximum(fg_g, fg_b)
    fg_cobalt = (fg_b - fg_rgb[:, :, 0]) >= 22.0
    fg_rgb[:, :, 0] = np.minimum(fg_rgb[:, :, 0], np.where(fg_cobalt, fg_m, fg_g))

    known = sure_fg.copy()
    # Iterative 8-neighbor diffusion (fast vectorized numpy slicing)
    for _ in range(30):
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

    # Fallback for any tiny unreachable unknown pixel: cool cyan-slate estimate
    still_unk = unknown & (~known)
    if np.any(still_unk):
        fg_rgb[still_unk, 0] = np.minimum(R[still_unk], G[still_unk])
        fg_rgb[still_unk, 1] = G[still_unk]
        fg_rgb[still_unk, 2] = B[still_unk]

    # Solve exact linear alpha along line from bg_col -> fg_rgb
    alpha = np.zeros((H, W), dtype=np.float32)
    alpha[sure_fg] = 1.0
    if np.any(unknown):
        c_u = rgb[unknown]
        f_u = fg_rgb[unknown]
        v = f_u - bg_col[None, :]
        v_dot = np.maximum(np.sum(v * v, axis=1), 1.0)
        a_u = np.sum((c_u - bg_col[None, :]) * v, axis=1) / v_dot
        a_u = np.clip(a_u, 0.0, 1.0)
        # Clean faint background WebP noise floor
        a_u = np.where(a_u < 0.075, 0.0, a_u)
        # Smoothly remap [0.075..0.16] -> [0..0.16] to avoid hard step in soft plumes
        ramp = (a_u >= 0.075) & (a_u < 0.16)
        a_u[ramp] = ((a_u[ramp] - 0.075) / (0.16 - 0.075)) * 0.16
        alpha[unknown] = a_u

    # Recover clean foreground RGB (zero red or pink/magenta contamination!)
    out_rgb = rgb.copy()
    if np.any(unknown):
        a_u = alpha[unknown]
        c_u = rgb[unknown]
        f_u = fg_rgb[unknown]
        # Safe unpremultiply where alpha is strong, blend seamlessly into clean propagated fg_rgb where translucent
        safe_a = np.maximum(a_u, 0.18)[:, None]
        unpre = np.clip((c_u - (1.0 - a_u[:, None]) * bg_col[None, :]) / safe_a, 0.0, 255.0)
        # Despill unpremultiplied color strictly (eliminate red & pink-magenta bounce)
        um = np.maximum(unpre[:, 1], unpre[:, 2])
        u_cobalt = (unpre[:, 2] - unpre[:, 0]) >= 22.0
        unpre[:, 0] = np.minimum(unpre[:, 0], np.where(u_cobalt, um, unpre[:, 1]))
        # Blend weight: 100% clean propagated fg_rgb below alpha 0.55, smoothly mixing to unpre above 0.85
        mix = np.clip((a_u - 0.55) / 0.30, 0.0, 1.0)[:, None]
        rec = mix * unpre + (1.0 - mix) * f_u
        out_rgb[unknown] = rec

    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    a_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    rgba[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = a_u8
    rgba[a_u8 == 0] = 0

    # Pre-resize 100% Pure Aquatic Color Purity Enforcement
    return _enforce_aquatic_purity(rgba, red_margin=0.0, lift_black=True)


def _enforce_aquatic_purity(
    rgba: np.ndarray,
    *,
    red_margin: float = 0.0,
    lift_black: bool = True,
) -> np.ndarray:
    """
    Enforces strict 100% Pure Aquatic color purity across all visible pixels:
      - 0.00% red / orange / terracotta / salmon excess (R <= max(G, B) - red_margin)
      - 0.00% pink / magenta / lavender chroma-red spill on edges & glowing crystal halos
      - 0.00% warm yellow / tan / beige / brown / wood cast (cooled into luminous mother-of-pearl / slate)
      - 0.00% terrestrial yellow-green grass (cooled smoothly into lush marine emerald-seafoam)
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

    # 1b) Eliminate pink/magenta/lavender red-chroma bounce (R > G without deep cobalt blue B >> R)
    #     Preserves deep sapphire/cobalt coral (where B >= R + 22) and neutral pearl (where R <= G).
    pink_magenta = (r_v > g_v) & ((b_v - r_v) < 22.0)
    if np.any(pink_magenta):
        # On translucent edges/glows, cool slightly further below G so blooms read pure luminous aqua
        semi_pm = pink_magenta & (a_v < 235.0)
        if np.any(semi_pm):
            r_v[semi_pm] = np.minimum(r_v[semi_pm], g_v[semi_pm] * 0.92)
            b_v[semi_pm] = np.maximum(b_v[semi_pm], g_v[semi_pm] * 1.03)
        opq_pm = pink_magenta & (~semi_pm)
        if np.any(opq_pm):
            r_v[opq_pm] = np.minimum(r_v[opq_pm], g_v[opq_pm])

    # 2) Neutralize warm yellow / ivory / tan / beige / brown / wood cast into cool mother-of-pearl alabaster
    warm_beige = (r_v > b_v + 10.0) & (g_v > b_v + 10.0) & ((g_v - r_v) < 20.0)
    if np.any(warm_beige):
        luma = 0.28 * r_v[warm_beige] + 0.50 * g_v[warm_beige] + 0.22 * b_v[warm_beige]
        b_new = np.maximum(b_v[warm_beige], luma * 1.015)
        g_new = np.maximum(g_v[warm_beige] * 0.99, luma * 0.995)
        r_new = np.minimum(r_v[warm_beige], np.minimum(luma * 0.96 + 4.0, b_new))
        r_v[warm_beige] = r_new
        g_v[warm_beige] = g_new
        b_v[warm_beige] = b_new

    # 3) Neutralize terrestrial yellow-green grass into vibrant marine emerald-teal kelp
    terr_grass = (g_v > b_v + 24.0) & (r_v > b_v + 10.0)
    if np.any(terr_grass):
        b_new = np.maximum(b_v[terr_grass], 0.48 * g_v[terr_grass] + 0.52 * b_v[terr_grass])
        r_new = np.minimum(r_v[terr_grass], np.minimum(b_new + 6.0, b_new * 0.90 + 4.0))
        r_v[terr_grass] = r_new
        b_v[terr_grass] = b_new

    # 4) Re-clamp red ceiling after warm/grass shifts so R <= max(G, B) - red_margin is guaranteed
    m_v = np.maximum(g_v, b_v)
    r_v = np.minimum(r_v, np.maximum(0.0, m_v - red_margin))

    # 5) No pitch-black cartoon ink edges on foreground geometry: lift to wet abyssal slate-teal
    if lift_black:
        near_blk = (r_v < 12.0) & (g_v < 18.0) & (b_v < 24.0)
        if np.any(near_blk):
            r_v[near_blk] = np.maximum(r_v[near_blk], 10.0)
            g_v[near_blk] = np.maximum(g_v[near_blk], 20.0)
            b_v[near_blk] = np.maximum(b_v[near_blk], 28.0)
            # Re-respect red_margin even on lifted near-black
            m_blk = np.maximum(g_v[near_blk], b_v[near_blk])
            r_v[near_blk] = np.minimum(r_v[near_blk], np.maximum(0.0, m_blk - red_margin))

    # Floor R instead of round when enforcing exact <= max(G, B) - red_margin in uint8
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


# ============================================================================
# Stage 3 & 4: Full True-Color 2x HD Premultiplied Lanczos + SE Seabed Shadow
# ============================================================================

def _premultiplied_lanczos(rgba: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    """
    Full 24-bit true-color premultiplied-alpha Lanczos downsampling with silky smooth
    anti-aliased alpha edges and gentle interior micro-detail crispness (zero black outlines).
    """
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
    valid = raw_a >= 4.0
    for i in range(3):
        out_rgb[valid, i] = np.clip(ch_out[i][valid] / np.maximum(a_norm[valid], 1e-4), 0.0, 255.0)

    # Silky anti-aliased alpha feather at the lowest ringing band [4..12] -> [0..12]
    out_a = np.where(valid, raw_a, 0.0)
    low_band = (out_a >= 4.0) & (out_a < 12.0)
    out_a[low_band] = ((out_a[low_band] - 4.0) / 8.0) * 12.0

    # Optical micro-contrast harmony (relaxes hyper-crisp 2x dark crevices to match seabed texture frequency)
    # Computed via alpha-weighted blur so silhouettes stay 100% halo-free
    a_w = np.clip(out_a / 255.0, 0.0, 1.0)
    den_im = Image.fromarray(np.clip(a_w * 255.0, 0, 255).astype(np.uint8), mode="L").filter(
        ImageFilter.GaussianBlur(radius=0.72)
    )
    den = np.maximum(np.array(den_im, dtype=np.float32) / 255.0, 1e-4)
    soft_rgb = np.zeros_like(out_rgb)
    for i in range(3):
        num_im = Image.fromarray(np.clip(out_rgb[:, :, i] * a_w, 0, 255).astype(np.uint8), mode="L").filter(
            ImageFilter.GaussianBlur(radius=0.72)
        )
        soft_rgb[:, :, i] = np.clip(np.array(num_im, dtype=np.float32) / den, 0.0, 255.0)
    relax_w = np.clip((out_a - 160.0) / 80.0, 0.0, 1.0)[:, :, None] * 0.25
    out_rgb = relax_w * soft_rgb + (1.0 - relax_w) * out_rgb

    res = np.zeros((new_h, new_w, 4), dtype=np.uint8)
    res[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    res[:, :, 3] = np.clip(np.round(out_a), 0, 255).astype(np.uint8)
    res[res[:, :, 3] == 0] = 0
    return res


def _harmonize_ocean_underwater_integration(rgba: np.ndarray, spec: SpriteSpec) -> np.ndarray:
    """
    Physically submerges Ocean building/reef sprites into the exact pelagic water-column
    colorimetry of capital_ocean_paved.webp & district_center_ocean.webp:
      - Lifts charcoal blacks (p5: 26 -> ~40) into rich pelagic teal-indigo (10, 44, 62)
      - Compresses over-bright dry white pearl peaks (p95: 219 -> ~192) into luminous aqua-pearl
      - Shifts dry desaturated grey-red (R=65) into submerged cyan-teal harmony (R~46, G~136, B~148)
      - Blends bottom-18% luminous aquamarine seabed bounce light + 1.5px bottom seam feather
    """
    out = rgba.copy()
    alpha = out[:, :, 3].copy()
    vis = alpha >= 4
    if not vis.any():
        return out

    rgb = out[:, :, :3].astype(np.float32)
    c01 = np.clip(rgb / 255.0, 0.0, 1.0)

    is_flora = spec.group == "Reef Groves, Kelp & Corals" and spec.key not in ("aoe_o_hearth", "aoe_o_conduit")
    is_map = spec.group == "Layer 1 Miniature Map Cities"

    # 1. Pelagic midtone lift & underwater red-wavelength attenuation
    gamma = 0.93 if is_flora else 0.90
    c01 = np.power(c01, gamma)

    # Underwater light absorption (absorbs dry red/grey, enriches turquoise-cerulean scatter)
    water_mul = np.array([0.82, 1.065, 1.085], dtype=np.float32) if not is_flora else np.array([0.88, 1.045, 1.055], dtype=np.float32)
    c01 = c01 * water_mul

    # 2. Lift neutral charcoal shadows into rich pelagic teal shadow floor
    pelagic_floor = np.array([10.0 / 255.0, 46.0 / 255.0, 64.0 / 255.0], dtype=np.float32)
    toe = 0.14 if is_flora else 0.19
    c01 = pelagic_floor * toe + c01 * (1.0 - pelagic_floor * toe)

    # 3. Compress over-bright dry white peaks into luminous submerged aqua-pearl (p95 ~192)
    # Soft roll-off starting at 0.72 so pearl domes stay gleaming yet clearly underwater
    hi_knee = 0.74
    hi = c01 > hi_knee
    if hi.any():
        ex = c01[hi] - hi_knee
        c01[hi] = hi_knee + ex / (1.0 + ex * 2.1)

    # Gentle aqua-pearl highlight tint (removes dry paper-white sheen)
    luma = 0.299 * c01[:, :, 0] + 0.587 * c01[:, :, 1] + 0.114 * c01[:, :, 2]
    hi_w = np.clip((luma - 0.58) / 0.35, 0.0, 1.0) * (0.14 if not is_flora else 0.08)
    pearl_aqua = np.array([0.52, 0.90, 0.94], dtype=np.float32)
    c01 = c01 * (1.0 - hi_w[:, :, None]) + pearl_aqua[None, None, :] * hi_w[:, :, None]

    harmonized = np.clip(c01 * 255.0, 0.0, 255.0)

    # 4. Bottom-18% luminous turquoise seabed bounce light + 1.5px soft foundation seam feather
    ys_v, _ = np.where(alpha >= 48)
    if len(ys_v) > 0:
        y_top = float(ys_v.min())
        y_bot = float(ys_v.max())
        body_h = max(1.0, y_bot - y_top + 1.0)
        yy = np.arange(harmonized.shape[0], dtype=np.float32)[:, None]

        if spec.key == "aoe_o_e3_mine":
            bounce_frac, bounce_max = 0.22, 0.18
            bounce_rgb = np.array([34.0, 140.0, 158.0], dtype=np.float32)
            base_ao_max = 0.22
        elif is_flora:
            bounce_frac, bounce_max = 0.15, 0.09
            bounce_rgb = np.array([28.0, 136.0, 152.0], dtype=np.float32)
            base_ao_max = 0.14
        else:
            bounce_frac, bounce_max = 0.18, 0.13
            bounce_rgb = np.array([40.0, 152.0, 168.0], dtype=np.float32)
            base_ao_max = 0.18

        dist_from_bot = np.maximum(0.0, y_bot - yy)
        bw = np.clip(1.0 - dist_from_bot / max(6.0, body_h * bounce_frac), 0.0, 1.0)
        bw = (bw * bw) * bounce_max
        harmonized = harmonized * (1.0 - bw[:, :, None]) + bounce_rgb[None, None, :] * bw[:, :, None]

        # Physically-accurate base-wall seabed contact AO (NO bottom alpha transparency!)
        if not is_map:
            ao_h = max(3.0 * HD_SCALE, body_h * 0.065)
            ao_w = np.clip(1.0 - dist_from_bot / ao_h, 0.0, 1.0)
            ao_w = (ao_w * ao_w) * base_ao_max
            wet_basalt = np.array([8.0, 48.0, 64.0], dtype=np.float32)
            harmonized = harmonized * (1.0 - ao_w[:, :, None]) + wet_basalt[None, None, :] * ao_w[:, :, None]

    out[:, :, :3] = np.clip(np.round(harmonized), 0, 255).astype(np.uint8)
    out[:, :, 3] = alpha
    out[alpha == 0] = 0
    return out


def _lower_ground_hull(valid_x: np.ndarray, foot_y_valid: np.ndarray, width: int) -> np.ndarray:
    """
    Computes the lower isometric seabed envelope (max-y convex hull in image coordinates)
    over solid sprite columns so elevated arches/canopies don't receive mid-water contact AO.
    """
    if len(valid_x) <= 2:
        return np.interp(np.arange(width), valid_x, foot_y_valid).astype(np.float32)

    hull: List[Tuple[float, float]] = []
    for xv, yv in zip(valid_x.tolist(), foot_y_valid.tolist()):
        pt = (float(xv), float(yv))
        while len(hull) >= 2:
            x1, y1 = hull[-2]
            x2, y2 = hull[-1]
            # Keep upper hull in y (largest y = lowest on screen = seabed contact plane)
            cross = (x2 - x1) * (pt[1] - y1) - (y2 - y1) * (pt[0] - x1)
            if cross >= 0.0:
                hull.pop()
            else:
                break
        hull.append(pt)

    hx = np.array([p[0] for p in hull], dtype=np.float32)
    hy = np.array([p[1] for p in hull], dtype=np.float32)
    return np.interp(np.arange(width, dtype=np.float32), hx, hy).astype(np.float32)


def _synthesize_se_seabed_shadow(
    sprite_rgba: np.ndarray,
    strength: float = 1.0,
    low_profile: bool = False,
) -> np.ndarray:
    """
    Synthesizes a zero-gap, silky, stripe-free SE directional seabed cast shadow (0.38)
    plus a razor-tight grounded foundation contact occlusion crease (0.64) and soft
    ambient cushion directly beneath coral/basalt bases at HD_SCALE = 2.
    """
    H, W = sprite_rgba.shape[:2]
    R = sprite_rgba[:, :, 0].astype(np.float32)
    G = sprite_rgba[:, :, 1].astype(np.float32)
    B = sprite_rgba[:, :, 2].astype(np.float32)
    A = sprite_rgba[:, :, 3].astype(np.float32) / 255.0

    # Identify solid shadow-casting pixels (exclude bioluminescent cyan steam/plumes)
    is_glow = (G > 175.0) & (B > 190.0) & (R < 140.0) & (A < 0.94)
    solid = np.where(is_glow, 0.0, np.clip((A - 0.25) / 0.55, 0.0, 1.0))

    ys, xs = np.nonzero(solid > 0.25)
    if len(ys) == 0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    y_min = float(ys.min())
    y_max = float(ys.max())
    y_span = max(1.0, y_max - y_min)

    # Compute smooth per-column ground contact row foot_y(x)
    foot_y = np.full(W, -1.0, dtype=np.float32)
    for x in range(W):
        col_y = np.nonzero(solid[:, x] > 0.25)[0]
        if len(col_y) > 0:
            foot_y[x] = float(col_y.max())

    valid_x = np.nonzero(foot_y >= 0)[0]
    foot_interp = np.interp(np.arange(W), valid_x, foot_y[valid_x]).astype(np.float32)

    # 9-tap smooth kernel scaled cleanly for HD_SCALE = 2
    kernel = np.array([0.03, 0.07, 0.12, 0.18, 0.20, 0.18, 0.12, 0.07, 0.03], dtype=np.float32)
    foot_smooth = np.convolve(np.pad(foot_interp, 4, mode="edge"), kernel, mode="valid")
    hull_y = _lower_ground_hull(valid_x, foot_y[valid_x], W)

    # --- 1) Zero-Gap SE Directional Cast Shadow (2x supersampled over physical HD canvas) ---
    H2, W2 = H * 2, W * 2
    sh2 = np.zeros((H2, W2), dtype=np.float32)

    sh_dx = 0.26 if low_profile else 0.34
    sh_dy = 0.08 if low_profile else 0.11
    max_h = float(H) * (0.38 if low_profile else 0.56)

    solid_2x = np.array(
        Image.fromarray(np.clip(solid * 255.0, 0, 255).astype(np.uint8), mode="L").resize(
            (W2, H2), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    ) / 255.0
    # Project elevated arch/overhang spans onto seabed receiver plane near hull_y
    receiver_y = np.where((hull_y - foot_smooth) > (5.0 * HD_SCALE), hull_y, foot_smooth)
    foot_2x = np.interp(np.linspace(0, W - 1, W2), np.arange(W), receiver_y) * 2.0

    py2, px2 = np.nonzero(solid_2x > 0.18)
    heights2 = np.maximum(0.0, foot_2x[px2] - py2.astype(np.float32))
    eff_h2 = np.minimum(heights2, max_h * 2.0)

    # Start right at footprint (0.6*HD_SCALE X, 0.3*HD_SCALE Y) so ZERO floating gap can appear
    sx2 = np.round(px2.astype(np.float32) + sh_dx * eff_h2 + 0.6 * HD_SCALE).astype(np.int32)
    sy2 = np.round(foot_2x[px2] + sh_dy * eff_h2 + 0.3 * HD_SCALE).astype(np.int32)
    att2 = solid_2x[py2, px2] * np.exp(-eff_h2 / max(28.0 * HD_SCALE, float(H2) * 0.96))

    # Fill 2x2 splat per projected supersampled texel for 100% stripe-free shadow body
    for ody in (0, 1):
        for odx in (0, 1):
            tx = sx2 + odx
            ty = sy2 + ody
            ok = (tx >= 0) & (tx < W2) & (ty >= 0) & (ty < H2)
            np.maximum.at(sh2, (ty[ok], tx[ok]), att2[ok])

    blur_rad2 = (1.7 if low_profile else 2.2) * HD_SCALE
    sh2_im = Image.fromarray(np.clip(sh2 * 255.0, 0, 255).astype(np.uint8), mode="L")
    sh2_blur = sh2_im.filter(ImageFilter.GaussianBlur(radius=blur_rad2))
    cast_1x = np.array(sh2_blur.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0

    # --- 2) Two-tier Grounded Foundation Contact AO directly beneath coral/basalt bases ---
    has_col = (foot_y >= 0).astype(np.float32)
    hull_gap = np.maximum(0.0, hull_y - foot_smooth)
    hull_weight = np.exp(-hull_gap / (4.0 * HD_SCALE))
    base_frac = (y_max - foot_smooth) / y_span
    max_base_frac = 0.56 if low_profile else 0.46
    base_weight = np.clip((max_base_frac + 0.12 - base_frac) / 0.16, 0.0, 1.0)
    col_ao_w = has_col * hull_weight * base_weight

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x_se = np.clip(xx - 0.35 * HD_SCALE, 0.0, float(W - 1))
    x0_i = np.floor(x_se).astype(np.int32)
    x1_i = np.minimum(W - 1, x0_i + 1)
    xf = x_se - x0_i
    foot_se = foot_smooth[x0_i] * (1.0 - xf) + foot_smooth[x1_i] * xf
    w_se = col_ao_w[x0_i] * (1.0 - xf) + col_ao_w[x1_i] * xf

    # Tier A: Razor-tight zero-gap contact crease right at seabed/masonry seam
    dy_cr = yy - (foot_se + 0.30 * HD_SCALE)
    sig_cr = np.where(dy_cr < 0.0, 0.85 * HD_SCALE, (1.20 if low_profile else 1.40) * HD_SCALE)
    cr_raw = w_se * np.exp(-0.5 * (dy_cr / sig_cr) ** 2)
    cr_im = Image.fromarray(np.clip(cr_raw * 255.0, 0, 255).astype(np.uint8), mode="L")
    cr_1x = np.array(cr_im.filter(ImageFilter.GaussianBlur(radius=0.65 * HD_SCALE)), dtype=np.float32) / 255.0
    cr_peak = float(cr_1x.max())
    if cr_peak > 0.05:
        cr_1x = np.clip(cr_1x / max(cr_peak, 0.78), 0.0, 1.0)

    # Tier B: Soft seabed ambient cushion gently extending SE downward
    dy_ao = yy - (foot_se + 0.70 * HD_SCALE)
    sigma_y = np.where(dy_ao < 0.0, 1.20 * HD_SCALE, (2.20 if low_profile else 2.85) * HD_SCALE)
    ao_raw = w_se * np.exp(-0.5 * (dy_ao / sigma_y) ** 2)
    ao_im = Image.fromarray(np.clip(ao_raw * 255.0, 0, 255).astype(np.uint8), mode="L")
    ao_1x = np.array(ao_im.filter(ImageFilter.GaussianBlur(radius=1.35 * HD_SCALE)), dtype=np.float32) / 255.0
    ao_peak = float(ao_1x.max())
    if ao_peak > 0.05:
        ao_1x = np.clip(ao_1x / max(ao_peak, 0.74), 0.0, 1.0)

    # Smooth perimeter fade near all 4 frame edges so shadows NEVER show a straight clipped boundary
    edge_pad = max(3.0, min(5.5, (min(W, H) / HD_SCALE) * 0.08)) * HD_SCALE
    dist_edge = np.minimum(np.minimum(xx, (W - 1) - xx), np.minimum(yy, (H - 1) - yy))
    edge_fade = np.clip(dist_edge / edge_pad, 0.0, 1.0)
    edge_fade = edge_fade * edge_fade * (3.0 - 2.0 * edge_fade)

    cast_alpha = np.clip(cast_1x * 1.18, 0.0, 1.0) * (CAST_SHADOW_ALPHA * strength)
    crease_alpha = cr_1x * (SHADOW_ALPHA * strength)
    soft_alpha = ao_1x * (0.34 * strength)
    sh_density = np.clip(np.maximum(crease_alpha, np.maximum(cast_alpha, soft_alpha)), 0.0, 0.68) * edge_fade
    sh_a_u8 = np.clip(np.round(sh_density * 255.0), 0, 255).astype(np.uint8)
    sh_a_u8[sh_a_u8 < 3] = 0

    sh_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    mask_sh = sh_a_u8 > 0
    sh_rgba[mask_sh, 0] = SHADOW_RGB[0]
    sh_rgba[mask_sh, 1] = SHADOW_RGB[1]
    sh_rgba[mask_sh, 2] = SHADOW_RGB[2]
    sh_rgba[mask_sh, 3] = sh_a_u8[mask_sh]
    return sh_rgba


def _composite_over(fg_rgba: np.ndarray, bg_rgba: np.ndarray) -> np.ndarray:
    """Exact Porter-Duff source-over compositing of fg over bg."""
    fg = fg_rgba.astype(np.float32)
    bg = bg_rgba.astype(np.float32)
    af = fg[:, :, 3:4] / 255.0
    ab = bg[:, :, 3:4] / 255.0
    ao = af + ab * (1.0 - af)
    out_rgb = np.zeros_like(fg[:, :, :3])
    nz = ao[:, :, 0] > 1e-5
    out_rgb[nz] = (
        fg[nz, :3] * af[nz] + bg[nz, :3] * ab[nz] * (1.0 - af[nz])
    ) / ao[nz]

    res = np.zeros_like(fg_rgba)
    res[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    res[:, :, 3] = np.clip(np.round(ao[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    res[res[:, :, 3] == 0] = 0
    return res


def process_sprite(
    hd_rgba: np.ndarray,
    spec: SpriteSpec,
    *,
    red_margin: float = 0.0,
) -> Tuple[np.ndarray, float, float]:
    """
    Fits cleaned HD RGBA sprite into exact 2x HD physical canvas (spec.w * HD_SCALE, spec.h * HD_SCALE)
    in full 24-bit true-color with smooth AA edges, pre/post pure-aquatic enforcement,
    enhanced SE seabed cast shadow + grounded contact AO, and calibrated normalized anchor.
    """
    phys_w = spec.w * HD_SCALE
    phys_h = spec.h * HD_SCALE

    # Tight crop to visible non-trivial pixels
    ys, xs = np.nonzero(hd_rgba[:, :, 3] >= 20)
    if len(ys) == 0:
        raise RuntimeError(f"Sprite {spec.key} extracted empty!")
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    cropped = hd_rgba[y0:y1, x0:x1]
    sh, sw = cropped.shape[:2]

    # Reserve balanced left/right margin (proportional to phys_w, phys_h so anchor fractions stay identical)
    # while leaving comfortable room on the right & bottom for the SE seabed cast shadow & contact AO.
    side_margin = max(2 * HD_SCALE, int(round(phys_w * (0.055 if spec.low_profile else 0.068))))
    top_margin = 1 * HD_SCALE
    bot_margin = max(2 * HD_SCALE, int(round(phys_h * (0.045 if spec.low_profile else 0.055))))

    usable_w = max(8 * HD_SCALE, phys_w - 2 * side_margin)
    usable_h = max(8 * HD_SCALE, phys_h - top_margin - bot_margin)
    scale = min(usable_w / sw, usable_h / sh)
    new_w = max(1, int(round(sw * scale)))
    new_h = max(1, int(round(sh * scale)))

    # Full 24-bit true-color premultiplied Lanczos + underwater optical integration + NW->SE light lock + Pure Aquatic enforcement
    resized = _premultiplied_lanczos(cropped, new_w, new_h)
    resized = _harmonize_ocean_underwater_integration(resized, spec)

    # 100% Unified NW -> SE Underwater God-Ray Lighting Calibration (AoE2:DE Single-Sun Pipeline!):
    # 29/32 raw Ocean sprites were right-lit while all Ocean terrains pour NW->SE turquoise light rays
    # and cast SE seabed shadows. Horizontally mirroring non-directional right-lit sprites aligns
    # every sunlit dome & wall face with the NW rays so SE shadows emerge naturally from shaded walls!
    _DIR_KEEP_OCEAN = {
        "aoe_o_wall_ne", "aoe_o_wall_nw", "aoe_o_gate_ne", "aoe_o_gate_nw",
        "aoe_o_conduit", "aoe_o_e2_port",
    }
    m_op = resized[:, :, 3] >= 200
    if m_op.sum() >= 60:
        _, xs_op = np.where(m_op)
        cx_op = float(xs_op.mean())
        xx_op = np.arange(resized.shape[1], dtype=np.float32)[None, :]
        r_f = resized[:, :, :3].astype(np.float32)
        luma_op = 0.299 * r_f[:, :, 0] + 0.587 * r_f[:, :, 1] + 0.114 * r_f[:, :, 2]
        lm = m_op & (xx_op < cx_op)
        rm = m_op & (xx_op >= cx_op)
        if lm.sum() >= 20 and rm.sum() >= 20:
            dl = float(luma_op[lm].mean() - luma_op[rm].mean())
            if dl < -4.0:
                if spec.key not in _DIR_KEEP_OCEAN:
                    resized = np.ascontiguousarray(resized[:, ::-1, :])
                else:
                    ramp = np.linspace(1.06, 0.925, resized.shape[1], dtype=np.float32)[None, :, None]
                    r_f = np.clip(r_f * ramp, 0.0, 255.0)
                    resized = resized.copy()
                    resized[:, :, :3] = np.round(r_f).astype(np.uint8)

    resized = _enforce_aquatic_purity(resized, red_margin=red_margin, lift_black=True)

    # Place sprite centered horizontally at x = phys_w / 2, bottom aligned above bot_margin
    canvas_fg = np.zeros((phys_h, phys_w, 4), dtype=np.uint8)
    paste_x = (phys_w - new_w) // 2
    paste_y = phys_h - bot_margin - new_h
    if paste_y < top_margin:
        paste_y = top_margin
    canvas_fg[paste_y : paste_y + new_h, paste_x : paste_x + new_w] = resized

    # Synthesize enhanced SE seabed cast shadow + grounded contact AO and composite sprite over shadow
    shadow_layer = _synthesize_se_seabed_shadow(
        canvas_fg,
        strength=spec.shadow_strength,
        low_profile=spec.low_profile,
    )
    final_rgba = _composite_over(canvas_fg, shadow_layer)
    # Final post-composite purity clamp (preserve translucent shadow RGB, guarantee zero rounding drift)
    final_rgba = _enforce_aquatic_purity(final_rgba, red_margin=red_margin, lift_black=False)
    final_rgba[final_rgba[:, :, 3] == 0] = 0

    # Anchor calibration: exact 0.5 horizontally, isometric footprint baseline vertically
    anchor_x = 0.5
    anchor_y = round(spec.anchor_y, 4)
    return final_rgba, anchor_x, anchor_y


# ============================================================================
# Stage 5: MaxRects BSSF Atlas Packer (4px Physical / 2px Logical Gutter)
# ============================================================================

@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int


@dataclass
class RenderedSprite:
    spec: SpriteSpec
    rgba: np.ndarray
    anchor_x: float
    anchor_y: float


class MaxRectsBin:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.free_rects: List[Rect] = [Rect(0, 0, width, height)]

    def insert(self, w: int, h: int) -> Optional[Rect]:
        best: Optional[Rect] = None
        best_short = 1 << 30
        best_long = 1 << 30
        for fr in self.free_rects:
            if fr.w >= w and fr.h >= h:
                lh = abs(fr.w - w)
                lv = abs(fr.h - h)
                ss, ls = min(lh, lv), max(lh, lv)
                if ss < best_short or (ss == best_short and ls < best_long):
                    best = Rect(fr.x, fr.y, w, h)
                    best_short, best_long = ss, ls
        if best is None:
            return None
        self._place(best)
        return best

    def _place(self, node: Rect) -> None:
        new_free: List[Rect] = []
        for fr in self.free_rects:
            if not self._intersects(fr, node):
                new_free.append(fr)
                continue
            if node.x > fr.x and node.x < fr.x + fr.w:
                new_free.append(Rect(fr.x, fr.y, node.x - fr.x, fr.h))
            if node.x + node.w < fr.x + fr.w:
                new_free.append(Rect(node.x + node.w, fr.y, fr.x + fr.w - (node.x + node.w), fr.h))
            if node.y > fr.y and node.y < fr.y + fr.h:
                new_free.append(Rect(fr.x, fr.y, fr.w, node.y - fr.y))
            if node.y + node.h < fr.y + fr.h:
                new_free.append(Rect(fr.x, node.y + node.h, fr.w, fr.y + fr.h - (node.y + node.h)))
        pruned: List[Rect] = []
        for i, a in enumerate(new_free):
            contained = False
            for j, b in enumerate(new_free):
                if i != j and b.x <= a.x and b.y <= a.y and b.x + b.w >= a.x + a.w and b.y + b.h >= a.y + a.h:
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        self.free_rects = pruned

    @staticmethod
    def _intersects(a: Rect, b: Rect) -> bool:
        return not (a.x >= b.x + b.w or a.x + a.w <= b.x or a.y >= b.y + b.h or a.y + a.h <= b.y)


def pack_atlas(items: List[RenderedSprite]) -> Tuple[int, int, np.ndarray, Dict[str, dict]]:
    candidates = [
        (512, 512),
        (512, 1024),
        (1024, 512),
        (1024, 1024),
        (2048, 1024),
        (2048, 1536),
        (2048, 2048),
    ]
    ordered = sorted(
        items,
        key=lambda it: (max(it.rgba.shape[1], it.rgba.shape[0]), it.rgba.shape[1] * it.rgba.shape[0]),
        reverse=True,
    )

    for cand_w, cand_h in candidates:
        bin_pack = MaxRectsBin(cand_w - PADDING, cand_h - PADDING)
        placements: List[Tuple[RenderedSprite, Rect]] = []
        ok = True
        for item in ordered:
            phys_h, phys_w = item.rgba.shape[:2]
            rect = bin_pack.insert(phys_w + PADDING, phys_h + PADDING)
            if rect is None:
                ok = False
                break
            placements.append((item, rect))
        if ok:
            atlas = np.zeros((cand_h, cand_w, 4), dtype=np.uint8)
            frames_unordered: Dict[str, dict] = {}
            for item, rect in placements:
                phys_h, phys_w = item.rgba.shape[:2]
                fx = rect.x + PADDING
                fy = rect.y + PADDING
                atlas[fy : fy + phys_h, fx : fx + phys_w] = item.rgba
                frames_unordered[item.spec.key] = {
                    "x": fx,
                    "y": fy,
                    "w": phys_w,
                    "h": phys_h,
                    "origW": phys_w,
                    "origH": phys_h,
                    "logicalW": item.spec.w,
                    "logicalH": item.spec.h,
                    "anchorX": item.anchor_x,
                    "anchorY": item.anchor_y,
                }
            # Enforce zeroed RGB on all transparent pixels
            atlas[atlas[:, :, 3] == 0] = 0
            frames = {k: frames_unordered[k] for k in CANONICAL_ORDER}
            return cand_w, cand_h, atlas, frames

    raise RuntimeError(f"Could not pack all 36 ocean sprites within {MAX_ATLAS_SIZE}x{MAX_ATLAS_SIZE}!")


# ============================================================================
# Stage 6: Automated Reloaded-WebP Gutter, Purity & No-Outline Verification
# ============================================================================

def audit_reloaded_rgba(
    reloaded: np.ndarray,
    expected_atlas: np.ndarray,
    frames: Dict[str, dict],
    items_by_key: Dict[str, RenderedSprite],
    *,
    is_lossless: bool,
) -> Dict[str, int]:
    """Audits a reloaded WebP atlas array for geometry, gutters, and 0.00% aquatic purity."""
    assert reloaded.shape == expected_atlas.shape, f"Shape mismatch: {reloaded.shape} vs {expected_atlas.shape}"
    assert reloaded.shape[0] <= MAX_ATLAS_SIZE and reloaded.shape[1] <= MAX_ATLAS_SIZE
    if is_lossless:
        assert np.array_equal(reloaded, expected_atlas), "Lossless WebP exact=True round-trip mismatch!"
        trans = reloaded[:, :, 3] == 0
        assert not np.any(reloaded[trans, :3] != 0), "Non-zero RGB found in transparent pixels!"

    h_sheet, w_sheet = reloaded.shape[:2]
    stats = {
        "total_fg": 0,
        "total_vis_any": 0,
        "red_bias": 0,
        "warm_red_orange": 0,
        "red_halo": 0,
        "magenta_halo": 0,
        "warm_yellow_brown": 0,
        "terr_grass": 0,
        "black_outline": 0,
        "gutter_bleed": 0,
    }

    for key, f in frames.items():
        spec = items_by_key[key].spec
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        assert w == spec.w * HD_SCALE and h == spec.h * HD_SCALE, f"Physical size mismatch on {key}"
        assert f["origW"] == w and f["origH"] == h, f"origW/origH mismatch on {key}"
        assert f["logicalW"] == spec.w and f["logicalH"] == spec.h, f"logicalW/logicalH mismatch on {key}"

        patch = reloaded[y : y + h, x : x + w]
        if is_lossless:
            assert np.array_equal(patch, items_by_key[key].rgba), f"Frame mismatch for {key}"

        # Strict PADDING (4px physical / 2px logical) transparent gutter check on all 4 sides
        gx0 = max(0, x - PADDING)
        gy0 = max(0, y - PADDING)
        gx1 = min(w_sheet, x + w + PADDING)
        gy1 = min(h_sheet, y + h + PADDING)
        gutter_bad = (
            int(np.count_nonzero(reloaded[gy0:y, gx0:gx1, 3]))
            + int(np.count_nonzero(reloaded[y + h : gy1, gx0:gx1, 3]))
            + int(np.count_nonzero(reloaded[y : y + h, gx0:x, 3]))
            + int(np.count_nonzero(reloaded[y : y + h, x + w : gx1, 3]))
        )
        stats["gutter_bleed"] += gutter_bad

        R = patch[:, :, 0].astype(np.int16)
        G = patch[:, :, 1].astype(np.int16)
        B = patch[:, :, 2].astype(np.int16)
        A = patch[:, :, 3].astype(np.int16)
        M = np.maximum(G, B)

        vis_any = A > 0
        vis = A >= 24
        stats["total_vis_any"] += int(vis_any.sum())
        stats["total_fg"] += int(vis.sum())

        # Strict 0.00% red bias (R > max(G, B)) on any visible pixel
        stats["red_bias"] += int((vis_any & ((R - M) > 0)).sum())

        # 0.00% warm orange/red/terracotta pixels
        stats["warm_red_orange"] += int((vis & ((R - M) > 8) & (R > 40)).sum())

        # 0.00% red chroma fringe on semi-transparent AA edges
        stats["red_halo"] += int(((A > 0) & (A < 220) & ((R - M) > 4)).sum())

        # 0.00% pink/magenta chroma-spill halo on translucent edges & glowing crystal spires
        stats["magenta_halo"] += int(((A > 0) & (A < 235) & (R > G + 4) & ((B - R) < 20)).sum())

        # 0.00% warm yellow / tan / beige / brown / wood pixels
        stats["warm_yellow_brown"] += int((vis & (R > B + 14) & (G > B + 14) & ((G - R) < 20)).sum())

        # 0.00% terrestrial yellow-green grass pixels
        stats["terr_grass"] += int((vis & (G > B + 28) & (R > B + 14)).sum())

        # 0.00% pure-black cartoon outlines on opaque silhouette
        opaque = A >= 180
        stats["black_outline"] += int((opaque & (R < 8) & (G < 8) & (B < 8)).sum())

    return stats


def verify_atlas(
    webp_path: Path,
    expected_atlas: np.ndarray,
    frames: Dict[str, dict],
    items_by_key: Dict[str, RenderedSprite],
    *,
    is_lossless: bool,
) -> Dict[str, int]:
    reloaded = np.array(Image.open(webp_path).convert("RGBA"))
    stats = audit_reloaded_rgba(
        reloaded,
        expected_atlas,
        frames,
        items_by_key,
        is_lossless=is_lossless,
    )
    assert stats["gutter_bleed"] == 0, f"Gutter bleed detected: {stats['gutter_bleed']} px!"
    assert stats["red_bias"] == 0, f"Reloaded WebP red_bias failure: {stats['red_bias']} px!"
    assert stats["warm_red_orange"] == 0, f"Reloaded WebP warm_red_orange failure: {stats['warm_red_orange']} px!"
    assert stats["red_halo"] == 0, f"Reloaded WebP red_halo failure: {stats['red_halo']} px!"
    assert stats["magenta_halo"] == 0, f"Reloaded WebP magenta_halo failure: {stats['magenta_halo']} px!"
    assert stats["warm_yellow_brown"] == 0, f"Reloaded WebP warm_yellow_brown failure: {stats['warm_yellow_brown']} px!"
    assert stats["terr_grass"] == 0, f"Reloaded WebP terr_grass failure: {stats['terr_grass']} px!"
    assert stats["black_outline"] == 0, f"Reloaded WebP black_outline failure: {stats['black_outline']} px!"

    h_sheet, w_sheet = reloaded.shape[:2]
    mode_lbl = "lossless WebP (exact=True)" if is_lossless else "lossy WebP (q=94)"
    print(
        f"[VERIFIED] {len(frames)} frames | {w_sheet}x{h_sheet} @2x {mode_lbl} | "
        f"fg={stats['total_fg']:,} px | red_bias={stats['red_bias']} (0.00%) | "
        f"warm_red/orange={stats['warm_red_orange']} (0.00%) | "
        f"warm_yellow/brown={stats['warm_yellow_brown']} (0.00%) | "
        f"terr_grass={stats['terr_grass']} (0.00%) | "
        f"red_halo={stats['red_halo']} (0.00%) | magenta_halo={stats['magenta_halo']} (0.00%) | "
        f"black_outline={stats['black_outline']} (0.00%)"
    )
    return stats


# ============================================================================
# Stage 7: Visual QA Sheet Over Sunlit Turquoise-Teal Seabed Backdrop
# ============================================================================

def _make_seabed_backdrop(w: int, h: int) -> Image.Image:
    """Generates a sunlit turquoise-teal underwater seabed with subtle caustic ripples."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Smooth layered underwater caustics + gentle seabed depth variation
    w1 = np.sin(xx * 0.032 + yy * 0.018) * np.cos(xx * 0.015 - yy * 0.040)
    w2 = np.sin(xx * 0.075 - yy * 0.055 + 1.4) * 0.5 + np.cos(xx * 0.05 + yy * 0.09) * 0.5
    caustic = np.clip((w1 * 0.55 + w2 * 0.45) * 0.5 + 0.5, 0.0, 1.0)
    caustic_hi = np.power(caustic, 3.0)

    # Rich sunlit turquoise-teal seabed (#156b76 -> #1c838a -> #2ea4a6 -> pale aqua caustics)
    r = 21.0 + 22.0 * caustic + 36.0 * caustic_hi
    g = 108.0 + 40.0 * caustic + 42.0 * caustic_hi
    b = 118.0 + 36.0 * caustic + 38.0 * caustic_hi

    bg = np.stack([
        np.clip(r, 0, 255).astype(np.uint8),
        np.clip(g, 0, 255).astype(np.uint8),
        np.clip(b, 0, 255).astype(np.uint8),
    ], axis=-1)
    return Image.fromarray(bg, mode="RGB")


def build_qa_sheet(items: List[RenderedSprite], out_path: Path) -> None:
    """
    Renders a comprehensive native 2x HD visual QA showcase placing ALL 36 full true-color
    sprites at 1:1 physical 2x HD pixels over a sunlit turquoise-teal seabed, plus a native
    2x HD sunlit underwater diorama banner showing grounded contact AO and SE cast shadows.
    """
    groups_order = [
        "Reef Groves, Kelp & Corals",
        "Basalt Walls, Gates & Conduit",
        "Era 1 & Era 2 Reef Architecture",
        "Era 2/3 Landmarks & Industry",
        "Monumental Aquatic Wonders",
        "Layer 1 Miniature Map Cities",
    ]
    by_group: Dict[str, List[RenderedSprite]] = {g: [] for g in groups_order}
    for it in items:
        by_group[it.spec.group].append(it)

    max_cols = 5
    cell_w = 324
    cell_h = 308
    header_h = 34
    pad_x = 20
    pad_y = 18
    sheet_w = pad_x * 2 + max_cols * cell_w

    # Native 2x HD composition diorama banner at top
    diorama_h = 330
    sections = []
    cur_y = pad_y + header_h + diorama_h + 18
    for gname in groups_order:
        gitems = by_group[gname]
        rows = (len(gitems) + max_cols - 1) // max_cols
        sec_h = header_h + rows * cell_h + 10
        sections.append((gname, cur_y, sec_h, gitems))
        cur_y += sec_h + 14
    sheet_h = cur_y + pad_y

    sheet = Image.new("RGB", (sheet_w, sheet_h), (10, 26, 34))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    # --- Top Banner: 1:1 Physical 2x HD Sunlit Underwater Reef Settlement Diorama ---
    draw.rectangle([pad_x, pad_y, sheet_w - pad_x, pad_y + header_h - 2], fill=(12, 56, 70))
    draw.text(
        (pad_x + 12, pad_y + 10),
        "PHASE 1.2c - 2x HD FULL TRUE-COLOR PURE AQUATIC ATLAS QA (36 SPRITES, 0.00% RED/PINK HALO & WARM LEAK, SILKY SE SHADOW + 0.42 CONTACT AO) - 1:1 NATIVE 2x HD DIORAMA",
        fill=(158, 246, 255),
        font=font,
    )
    body_w = sheet_w - pad_x * 2
    diorama_bg = _make_seabed_backdrop(body_w, diorama_h)
    sheet.paste(diorama_bg, (pad_x, pad_y + header_h))

    by_key = {it.spec.key: it for it in items}
    diorama_layout = [
        ("aoe_o_grove_1",     135, 225),
        ("aoe_o_kelp_1",       60, 275),
        ("aoe_o_coral_1",     225, 285),
        ("aoe_o_hearth",      330, 275),
        ("aoe_o_e1_hut",      445, 235),
        ("aoe_o_e2_market",   595, 275),
        ("aoe_o_e2_temple",   790, 255),
        ("aoe_o_e3_academy",  995, 270),
        ("aoe_o_wonder_3",   1230, 285),
        ("aoe_o_tower",      1395, 265),
        ("aoe_o_gate_ne",    1505, 280),
    ]
    for k, dx_pos, dy_base in diorama_layout:
        it = by_key[k]
        sp_im = Image.fromarray(it.rgba, mode="RGBA")
        phys_w, phys_h = sp_im.size
        px = pad_x + int(round(dx_pos - phys_w * it.anchor_x))
        py = pad_y + header_h + int(round(dy_base - phys_h * it.anchor_y))
        sheet.paste(sp_im, (px, py), sp_im)

    # --- Per-Category 1:1 Native 2x HD True-Color Audit Grid ---
    for gname, sy, sec_h, gitems in sections:
        draw.rectangle([pad_x, sy, sheet_w - pad_x, sy + header_h - 2], fill=(14, 62, 76))
        draw.text(
            (pad_x + 12, sy + 10),
            f"[PURE AQUATIC SEABED]  {gname} ({len(gitems)} sprites) - 1:1 Physical 2x HD Full True-Color Inspection",
            fill=(156, 245, 255),
            font=font,
        )
        body_y = sy + header_h
        body_h = sec_h - header_h
        bg_small = _make_seabed_backdrop(body_w // 2, body_h // 2)
        bg_img = bg_small.resize((body_w, body_h), Image.Resampling.BILINEAR)
        sheet.paste(bg_img, (pad_x, body_y))

        for idx, item in enumerate(gitems):
            r = idx // max_cols
            c = idx % max_cols
            bx0 = pad_x + c * cell_w + 3
            by0 = body_y + r * cell_h + 3
            bx1 = bx0 + cell_w - 6
            by1 = by0 + cell_h - 6
            draw.rectangle([bx0, by0, bx1, by1], outline=(18, 92, 104), width=1)

            sp_im = Image.fromarray(item.rgba, mode="RGBA")
            phys_w, phys_h = sp_im.size
            # Render at exact 1:1 native 2x HD physical pixels (only scale down if ever exceeding cell)
            eff_scale = min(1.0, (cell_w - 16) / max(1, phys_w), (cell_h - 38) / max(1, phys_h))
            draw_w = max(1, int(round(phys_w * eff_scale)))
            draw_h = max(1, int(round(phys_h * eff_scale)))
            sp_draw = sp_im if (draw_w == phys_w and draw_h == phys_h) else sp_im.resize(
                (draw_w, draw_h), Image.Resampling.LANCZOS
            )

            cx = (bx0 + bx1) // 2
            anchor_line_y = by1 - 44
            paste_x = int(round(cx - draw_w * item.anchor_x))
            paste_y = int(round(anchor_line_y - draw_h * item.anchor_y))
            if paste_y < by0 + 4:
                paste_y = by0 + 4

            # Subtle anchor guide ticks
            draw.line([(bx0 + 6, anchor_line_y), (bx0 + 16, anchor_line_y)], fill=(96, 224, 238))
            draw.line([(bx1 - 16, anchor_line_y), (bx1 - 6, anchor_line_y)], fill=(96, 224, 238))
            sheet.paste(sp_draw, (paste_x, paste_y), sp_draw)

            # Label plate
            draw.rectangle([bx0 + 2, by1 - 24, bx1 - 2, by1 - 2], fill=(8, 30, 38))
            lbl = f"{item.spec.key}  ({phys_w}x{phys_h} @2x | {item.spec.w}x{item.spec.h} ay={item.anchor_y:.2f})"
            draw.text((bx0 + 8, by1 - 18), lbl, fill=(224, 250, 255), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    print(f"[QA SHEET] Saved {out_path} ({sheet.size[0]}x{sheet.size[1]})")


# ============================================================================
# Main Entrypoint
# ============================================================================

def _encode_webp_bytes(atlas_rgba: np.ndarray, *, lossless: bool, quality: int = 94) -> bytes:
    buf = io.BytesIO()
    im = Image.fromarray(atlas_rgba, mode="RGBA")
    if lossless:
        im.save(buf, format="WEBP", lossless=True, exact=True, quality=100, method=6)
    else:
        im.save(buf, format="WEBP", lossless=False, quality=quality, method=6)
    return buf.getvalue()


def _render_all_sprites(
    hd_by_key: Dict[str, np.ndarray],
    *,
    red_margin: float = 0.0,
) -> List[RenderedSprite]:
    rendered: List[RenderedSprite] = []
    for spec in SPRITE_SPECS:
        phys_w = spec.w * HD_SCALE
        phys_h = spec.h * HD_SCALE
        final_rgba, ax, ay = process_sprite(hd_by_key[spec.key], spec, red_margin=red_margin)
        assert final_rgba.shape == (phys_h, phys_w, 4), (
            f"Size mismatch for {spec.key}: got {final_rgba.shape}, expected ({phys_h}, {phys_w}, 4)"
        )
        rendered.append(RenderedSprite(spec=spec, rgba=final_rgba, anchor_x=ax, anchor_y=ay))
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Starfire Phase 1.2c 2x HD Full True-Color Pure Aquatic Ocean Sprite Atlas."
    )
    parser.add_argument(
        "--qa-out",
        "--qa",
        dest="qa_out",
        type=Path,
        default=DEFAULT_QA_PATH,
        help="Output path for visual QA PNG",
    )
    parser.add_argument("--no-qa", action="store_true", help="Skip generating visual QA PNG")
    parser.add_argument(
        "--webp-mode",
        choices=("auto", "lossless", "lossy"),
        default="auto",
        help="WebP compression mode (auto benchmarks lossless vs lossy q=94 and guarantees 0.00% purity)",
    )
    args = parser.parse_args()

    # Load all 4 HD master sheets and isolate their 3x3 cells via connected components
    extracted_cells: Dict[int, Dict[Tuple[int, int], Tuple[np.ndarray, np.ndarray]]] = {}
    for sheet_idx in (1, 2, 3, 4):
        sheet_path = HD_DIR / f"aoe2_ocean_sheet_{sheet_idx}.webp"
        if not sheet_path.exists():
            raise FileNotFoundError(f"Missing HD master sheet: {sheet_path}")
        sheet_rgb = np.array(Image.open(sheet_path).convert("RGB"))
        extracted_cells[sheet_idx] = extract_sheet_cells(sheet_rgb)
        print(f"[SHEET {sheet_idx}] Loaded {sheet_path.name} ({sheet_rgb.shape[1]}x{sheet_rgb.shape[0]}) -> 9 cells isolated")

    hd_by_key: Dict[str, np.ndarray] = {}
    for spec in SPRITE_SPECS:
        crop_rgb, allowed_mask = extracted_cells[spec.sheet][(spec.row, spec.col)]
        hd_by_key[spec.key] = chroma_key_red_aquatic(crop_rgb, allowed_mask)

    rendered = _render_all_sprites(hd_by_key, red_margin=0.0)
    items_by_key = {it.spec.key: it for it in rendered}
    atlas_w, atlas_h, atlas_rgba, frames = pack_atlas(rendered)

    # Benchmark lossless vs lossy q=94 WebP and verify reloaded aquatic purity
    ll_bytes = _encode_webp_bytes(atlas_rgba, lossless=True)
    ll_reloaded = np.array(Image.open(io.BytesIO(ll_bytes)).convert("RGBA"))
    ll_stats = audit_reloaded_rgba(ll_reloaded, atlas_rgba, frames, items_by_key, is_lossless=True)

    ly_bytes = _encode_webp_bytes(atlas_rgba, lossless=False, quality=94)
    ly_reloaded = np.array(Image.open(io.BytesIO(ly_bytes)).convert("RGBA"))
    ly_stats = audit_reloaded_rgba(ly_reloaded, atlas_rgba, frames, items_by_key, is_lossless=False)

    print(
        f"[WEBP BENCH] lossless={len(ll_bytes):,} bytes ({len(ll_bytes) / (1024 * 1024):.2f} MB) "
        f"red_bias={ll_stats['red_bias']} | "
        f"lossy_q94={len(ly_bytes):,} bytes ({len(ly_bytes) / (1024 * 1024):.2f} MB) "
        f"red_bias={ly_stats['red_bias']} red_halo={ly_stats['red_halo']} "
        f"warm_yb={ly_stats['warm_yellow_brown']} terr_grass={ly_stats['terr_grass']}"
    )

    # Prefer lossless WebP when compact (<= 1.6 MB) for exact pixel fidelity & 0.00% purity;
    # otherwise use lossy q=94 with an automatic R safety margin if YUV nudges any pixel > 0.
    use_lossless = args.webp_mode == "lossless" or (
        args.webp_mode == "auto" and len(ll_bytes) <= 1_650_000
    )

    if use_lossless:
        chosen_bytes = ll_bytes
    else:
        chosen_bytes = ly_bytes
        if any(
            ly_stats[k] > 0
            for k in ("red_bias", "warm_red_orange", "red_halo", "magenta_halo", "warm_yellow_brown", "terr_grass", "black_outline")
        ):
            for safety_margin in (2.0, 4.0, 6.0):
                rendered_safe = _render_all_sprites(hd_by_key, red_margin=safety_margin)
                items_safe = {it.spec.key: it for it in rendered_safe}
                atlas_w, atlas_h, atlas_rgba, frames = pack_atlas(rendered_safe)
                cand_bytes = _encode_webp_bytes(atlas_rgba, lossless=False, quality=94)
                cand_reloaded = np.array(Image.open(io.BytesIO(cand_bytes)).convert("RGBA"))
                cand_stats = audit_reloaded_rgba(
                    cand_reloaded, atlas_rgba, frames, items_safe, is_lossless=False
                )
                print(
                    f"[WEBP LOSSY RETRY red_margin={safety_margin:.0f}] "
                    f"size={len(cand_bytes):,} bytes red_bias={cand_stats['red_bias']} "
                    f"red_halo={cand_stats['red_halo']} magenta_halo={cand_stats['magenta_halo']}"
                )
                if all(
                    cand_stats[k] == 0
                    for k in ("red_bias", "warm_red_orange", "red_halo", "magenta_halo", "warm_yellow_brown", "terr_grass", "black_outline", "gutter_bleed")
                ):
                    rendered = rendered_safe
                    items_by_key = items_safe
                    chosen_bytes = cand_bytes
                    break
            else:
                # Fall back to lossless rather than EVER violating 0.00% aquatic purity
                print("[WEBP FALLBACK] Lossy WebP introduced YUV chroma drift; switching to exact lossless WebP.")
                rendered = _render_all_sprites(hd_by_key, red_margin=0.0)
                items_by_key = {it.spec.key: it for it in rendered}
                atlas_w, atlas_h, atlas_rgba, frames = pack_atlas(rendered)
                chosen_bytes = _encode_webp_bytes(atlas_rgba, lossless=True)
                use_lossless = True

    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_WEBP.write_bytes(chosen_bytes)

    manifest = {
        "sheet": "./assets/atlases/aoe2_ocean_atlas.webp",
        "width": atlas_w,
        "height": atlas_h,
        "meta": {
            "image": "./assets/atlases/aoe2_ocean_atlas.webp",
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

    verify_atlas(OUT_WEBP, atlas_rgba, frames, items_by_key, is_lossless=use_lossless)
    print(
        f"[ATLAS] Wrote {OUT_WEBP} ({OUT_WEBP.stat().st_size:,} bytes, "
        f"{OUT_WEBP.stat().st_size / (1024 * 1024):.2f} MB) & {OUT_JSON} ({len(frames)} frames)"
    )

    if not args.no_qa:
        # Render QA sheet from the exact final sprites verified in the atlas
        reloaded_final = np.array(Image.open(OUT_WEBP).convert("RGBA"))
        qa_sprites: List[RenderedSprite] = []
        for spec in SPRITE_SPECS:
            f = frames[spec.key]
            patch = reloaded_final[f["y"] : f["y"] + f["h"], f["x"] : f["x"] + f["w"]].copy()
            qa_sprites.append(
                RenderedSprite(spec=spec, rgba=patch, anchor_x=f["anchorX"], anchor_y=f["anchorY"])
            )
        build_qa_sheet(qa_sprites, args.qa_out)


if __name__ == "__main__":
    main()
