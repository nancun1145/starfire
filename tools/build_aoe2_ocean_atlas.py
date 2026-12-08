#!/usr/bin/env python3
"""
Build Starfire's Wave A3 100% Pure Aquatic AoE2-Grade No-Outline Sprite Atlas.

Reads the 4 HD master sprite sheets on pure #FF0000 chroma-key backgrounds:
  - assets/hd_masters/aoe2_ocean_sheet_1.webp
  - assets/hd_masters/aoe2_ocean_sheet_2.webp
  - assets/hd_masters/aoe2_ocean_sheet_3.webp
  - assets/hd_masters/aoe2_ocean_sheet_4.webp

Pipeline:
  1. Connected-component isolation per 3x3 sprite sheet (zero clipping across cell borders).
  2. Closed-form foreground-propagated red chroma-key alpha matting + red-channel despill
     + 100% Pure Aquatic color-purity enforcement (zero red halo, zero warm orange/fire/wood).
  3. Premultiplied-alpha Lanczos resize to exact target dimensions with subtle micro-detail
     crispness (ZERO thick black cartoon outlines).
  4. Option A Micro-Pixel Quantization (112-color adaptive FASTOCTREE on visible foreground RGB).
  5. Crisp soft translucent SE directional seabed cast shadow rgba(4, 18, 30, 0.38).
  6. MaxRects BSSF packing with strict 2px transparent gutter & zeroed transparent RGB into:
       - assets/atlases/aoe2_ocean_atlas.webp
       - assets/atlases/aoe2_ocean_atlas.json
  7. Automated pixel-exact, gutter, chroma-halo, outline, and 0% warm-pixel purity QA audit,
     plus a labeled visual QA sheet over a sunlit turquoise-teal seabed backdrop.
"""

from __future__ import annotations

import argparse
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
    "953f7772-6f96-4acf-81b6-9ac082d401ec/scratch/v8_aoe2/aoe2_ocean_atlas_qa.png"
)

PADDING = 2
MAX_ATLAS_SIZE = 1024
QUANT_COLORS = 112  # Option A sweet spot (96-128 adaptive FASTOCTREE, zero black outlines)
SHADOW_RGB = (4, 18, 30)
SHADOW_ALPHA = 0.38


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
    # - sure_fg: inside allowed_mask and clearly non-red (cool aquatic or neutral pearl)
    # - sure_bg: outside allowed_mask OR clearly flat chroma red
    sure_fg = allowed_mask & (
        ((s <= 14.0) & ~((R > 190.0) & (M < 40.0)))
        | ((M >= 195.0) & (s <= 24.0))
    )
    sure_bg = (~allowed_mask) | ((s >= 224.0) & (M <= 16.0))
    unknown = (~sure_fg) & (~sure_bg)

    # Propagate nearest sure-foreground RGB outward into the unknown edge/glow band
    fg_rgb = np.zeros_like(rgb)
    fg_rgb[sure_fg] = rgb[sure_fg]
    # Pre-despill sure_fg reference so propagated colors never carry red bounce
    fg_m = np.maximum(fg_rgb[:, :, 1], fg_rgb[:, :, 2])
    fg_rgb[:, :, 0] = np.minimum(fg_rgb[:, :, 0], fg_m + 2.0)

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
        fg_rgb[still_unk, 0] = np.minimum(R[still_unk], M[still_unk])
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
        # Clean faint background JPEG noise floor
        a_u = np.where(a_u < 0.075, 0.0, a_u)
        # Smoothly remap [0.075..0.16] -> [0..0.16] to avoid hard step in soft plumes
        ramp = (a_u >= 0.075) & (a_u < 0.16)
        a_u[ramp] = ((a_u[ramp] - 0.075) / (0.16 - 0.075)) * 0.16
        alpha[unknown] = a_u

    # Recover clean foreground RGB (zero red contamination!)
    out_rgb = rgb.copy()
    if np.any(unknown):
        a_u = alpha[unknown]
        c_u = rgb[unknown]
        f_u = fg_rgb[unknown]
        # Safe unpremultiply where alpha is strong, blend seamlessly into clean propagated fg_rgb where translucent
        safe_a = np.maximum(a_u, 0.18)[:, None]
        unpre = np.clip((c_u - (1.0 - a_u[:, None]) * bg_col[None, :]) / safe_a, 0.0, 255.0)
        # Despill unpremultiplied color
        um = np.maximum(unpre[:, 1], unpre[:, 2])
        unpre[:, 0] = np.minimum(unpre[:, 0], um + 2.0)
        # Blend weight: 100% clean propagated fg_rgb below alpha 0.55, smoothly mixing to unpre above 0.85
        mix = np.clip((a_u - 0.55) / 0.30, 0.0, 1.0)[:, None]
        rec = mix * unpre + (1.0 - mix) * f_u
        out_rgb[unknown] = rec

    # Enforce strict 100% Pure Aquatic Color Purity on all visible pixels:
    vis = alpha > 0.0
    if np.any(vis):
        r_v = out_rgb[vis, 0]
        g_v = out_rgb[vis, 1]
        b_v = out_rgb[vis, 2]
        m_v = np.maximum(g_v, b_v)

        # 1) Strict red despill: ZERO red/salmon/terracotta/orange excess anywhere!
        r_v = np.minimum(r_v, m_v + 1.0)

        # 2) Neutralize any warm yellow-tan/beige/wood cast (R & G notably above B with R ~ G):
        #    Keep sunlit emerald-teal kelp (where G > R + 18) untouched and lush!
        warm_beige = (r_v > b_v + 16.0) & (g_v > b_v + 14.0) & ((g_v - r_v) < 16.0)
        if np.any(warm_beige):
            # Shift warm ivory/tan toward cool luminous mother-of-pearl alabaster
            luma = 0.30 * r_v[warm_beige] + 0.50 * g_v[warm_beige] + 0.20 * b_v[warm_beige]
            r_v[warm_beige] = np.minimum(r_v[warm_beige], luma * 0.94 + 3.0)
            g_v[warm_beige] = np.maximum(g_v[warm_beige] * 0.98, luma * 0.99)
            b_v[warm_beige] = np.maximum(b_v[warm_beige], luma * 1.02)

        # 3) No pitch-black cartoon ink edges: gently lift ultra-dark abyss floor to wet deep slate-teal
        near_blk = (r_v < 12.0) & (g_v < 18.0) & (b_v < 24.0)
        if np.any(near_blk):
            r_v[near_blk] = np.maximum(r_v[near_blk], 10.0)
            g_v[near_blk] = np.maximum(g_v[near_blk], 20.0)
            b_v[near_blk] = np.maximum(b_v[near_blk], 28.0)

        out_rgb[vis, 0] = np.clip(r_v, 0.0, 255.0)
        out_rgb[vis, 1] = np.clip(g_v, 0.0, 255.0)
        out_rgb[vis, 2] = np.clip(b_v, 0.0, 255.0)

    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    a_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    rgba[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = a_u8
    rgba[a_u8 == 0] = 0
    return rgba


# ============================================================================
# Stage 3 & 4: Premultiplied Lanczos Resize + Option A Quantization + SE Shadow
# ============================================================================

def _premultiplied_lanczos(rgba: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    """Premultiplied-alpha Lanczos downsampling to prevent edge halo bleeding."""
    arr = rgba.astype(np.float32)
    a = arr[:, :, 3:4] / 255.0
    pre_rgb = arr[:, :, :3] * a

    ch_out = []
    for ch in (pre_rgb[:, :, 0], pre_rgb[:, :, 1], pre_rgb[:, :, 2], arr[:, :, 3]):
        im_ch = Image.fromarray(ch, mode="F").resize((new_w, new_h), Image.Resampling.LANCZOS)
        ch_out.append(np.array(im_ch, dtype=np.float32))

    out_a = np.clip(ch_out[3], 0.0, 255.0)
    a_norm = out_a / 255.0
    out_rgb = np.zeros((new_h, new_w, 3), dtype=np.float32)
    valid = out_a >= 14.0
    for i in range(3):
        out_rgb[valid, i] = np.clip(ch_out[i][valid] / np.maximum(a_norm[valid], 1e-4), 0.0, 255.0)

    out_a = np.where(valid, out_a, 0.0)
    # Subtle micro-detail crispness (unsharp mask on RGB only, never creating black outlines)
    rgb_im = Image.fromarray(np.clip(np.round(out_rgb), 0, 255).astype(np.uint8), mode="RGB")
    blur_im = rgb_im.filter(ImageFilter.GaussianBlur(radius=0.8))
    sharp = np.clip(
        out_rgb + 0.16 * (out_rgb - np.array(blur_im, dtype=np.float32)),
        0.0,
        255.0,
    )
    # Only apply sharpening inside interior opaque pixels to keep outer edges velvety & outline-free
    interior = out_a >= 220.0
    out_rgb[interior] = sharp[interior]

    res = np.zeros((new_h, new_w, 4), dtype=np.uint8)
    res[:, :, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    res[:, :, 3] = np.clip(np.round(out_a), 0, 255).astype(np.uint8)
    res[res[:, :, 3] == 0] = 0
    return res


def _option_a_quantize(rgba: np.ndarray, num_colors: int = QUANT_COLORS) -> np.ndarray:
    """
    Option A Micro-Pixel Quantization: 96-128 color adaptive FASTOCTREE with ZERO dither
    and ZERO thick black outlines. Transparent pixels are filled with median foreground RGB
    during palette building so black never steals palette slots.
    """
    out = rgba.copy()
    vis = out[:, :, 3] > 0
    if not np.any(vis):
        return out

    rgb_work = out[:, :, :3].copy()
    med = np.median(rgb_work[vis], axis=0).astype(np.uint8)
    rgb_work[~vis] = med

    pil_rgb = Image.fromarray(rgb_work, mode="RGB")
    q_rgb = pil_rgb.quantize(
        colors=num_colors,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    q_arr = np.array(q_rgb, dtype=np.uint8)

    # Re-enforce strict aquatic purity after quantization (FASTOCTREE bin averaging can shift +-1)
    r = q_arr[:, :, 0].astype(np.int16)
    g = q_arr[:, :, 1].astype(np.int16)
    b = q_arr[:, :, 2].astype(np.int16)
    m = np.maximum(g, b)
    r = np.minimum(r, m + 1)
    q_arr[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)

    out[:, :, :3] = q_arr
    out[~vis] = 0
    return out


def _synthesize_se_seabed_shadow(
    sprite_rgba: np.ndarray,
    strength: float = 1.0,
    low_profile: bool = False,
) -> np.ndarray:
    """
    Synthesizes a silky, stripe-free, soft translucent SE directional seabed cast shadow
    rgba(4, 18, 30, 0.38) projected onto the isometric ground plane from NW sunlight.
    Uses 2x supersampled projection + gentle Gaussian feather + smooth border fade so
    zero shadows ever stripe or clip harshly against the sprite frame edge.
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

    # Compute smooth per-column ground contact row foot_y(x)
    foot_y = np.full(W, -1.0, dtype=np.float32)
    for x in range(W):
        col_y = np.nonzero(solid[:, x] > 0.25)[0]
        if len(col_y) > 0:
            foot_y[x] = float(col_y.max())

    valid_x = np.nonzero(foot_y >= 0)[0]
    foot_interp = np.interp(np.arange(W), valid_x, foot_y[valid_x])
    kernel = np.array([0.10, 0.20, 0.40, 0.20, 0.10], dtype=np.float32)
    foot_smooth = np.convolve(np.pad(foot_interp, 2, mode="edge"), kernel, mode="valid")

    # Project onto a 2x supersampled shadow buffer using continuous inverse-style dense sampling
    # so there are ZERO 1px comb/stripe gaps!
    H2, W2 = H * 2, W * 2
    sh2 = np.zeros((H2, W2), dtype=np.float32)

    sh_dx = 0.16 if low_profile else 0.21
    sh_dy = 0.06 if low_profile else 0.08
    max_h = float(H) * (0.34 if low_profile else 0.50)

    # Supersample source solid mask 2x for dense gap-free projection
    solid_2x = np.array(
        Image.fromarray(np.clip(solid * 255.0, 0, 255).astype(np.uint8), mode="L").resize(
            (W2, H2), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    ) / 255.0
    foot_2x = np.interp(np.linspace(0, W - 1, W2), np.arange(W), foot_smooth) * 2.0

    py2, px2 = np.nonzero(solid_2x > 0.18)
    heights2 = np.maximum(0.0, foot_2x[px2] - py2.astype(np.float32))
    eff_h2 = np.minimum(heights2, max_h * 2.0)

    sx2 = np.round(px2.astype(np.float32) + sh_dx * eff_h2 + 2.0).astype(np.int32)
    sy2 = np.round(foot_2x[px2] + sh_dy * eff_h2 + 0.6).astype(np.int32)
    att2 = solid_2x[py2, px2] * np.exp(-eff_h2 / max(24.0, float(H2) * 0.90))

    # Fill 2x2 splat per projected supersampled texel to guarantee 100% solid stripe-free shadow body
    for ody in (0, 1):
        for odx in (0, 1):
            tx = sx2 + odx
            ty = sy2 + ody
            ok = (tx >= 0) & (tx < W2) & (ty >= 0) & (ty < H2)
            np.maximum.at(sh2, (ty[ok], tx[ok]), att2[ok])

    # Subtle ambient-occlusion contact band directly beneath the isometric footprint
    for x in valid_x:
        fy2 = int(round(foot_smooth[x] * 2.0))
        x2 = int(x * 2)
        for dy in range(-2, 4):
            for dx in range(-1, 5):
                ny, nx = fy2 + dy, x2 + dx
                if 0 <= ny < H2 and 0 <= nx < W2:
                    dist = math.hypot(dx * 0.35, dy * 0.55)
                    w_ao = max(0.0, 0.80 - dist * 0.24)
                    if w_ao > sh2[ny, nx]:
                        sh2[ny, nx] = w_ao

    # Smooth feather at 2x then downsample smoothly to 1x
    blur_rad2 = 2.0 if low_profile else 2.6
    sh2_im = Image.fromarray(np.clip(sh2 * 255.0, 0, 255).astype(np.uint8), mode="L")
    sh2_blur = sh2_im.filter(ImageFilter.GaussianBlur(radius=blur_rad2))
    sh_1x = np.array(sh2_blur.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0

    # Smooth perimeter fade near the 4 frame edges so shadows NEVER show a straight clipped boundary
    edge_pad = max(3.0, min(5.5, min(W, H) * 0.08))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist_edge = np.minimum(np.minimum(xx, (W - 1) - xx), np.minimum(yy, (H - 1) - yy))
    edge_fade = np.clip(dist_edge / edge_pad, 0.0, 1.0)
    # Cubic smoothstep
    edge_fade = edge_fade * edge_fade * (3.0 - 2.0 * edge_fade)

    sh_density = np.clip(sh_1x * 1.25, 0.0, 1.0) * edge_fade * (SHADOW_ALPHA * strength)
    sh_a_u8 = np.clip(np.round(sh_density * 255.0), 0, 255).astype(np.uint8)
    sh_a_u8[sh_a_u8 < 4] = 0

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


def process_sprite(hd_rgba: np.ndarray, spec: SpriteSpec) -> Tuple[np.ndarray, float, float]:
    """
    Fits cleaned HD RGBA sprite into exact (spec.w, spec.h) canvas with
    Option A quantization + SE directional seabed shadow + calibrated anchor.
    """
    # Tight crop to visible non-trivial pixels
    ys, xs = np.nonzero(hd_rgba[:, :, 3] >= 20)
    if len(ys) == 0:
        raise RuntimeError(f"Sprite {spec.key} extracted empty!")
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    cropped = hd_rgba[y0:y1, x0:x1]
    sh, sw = cropped.shape[:2]

    # Reserve balanced left/right margin so the sprite stays centered at anchorX=0.5
    # while leaving comfortable room on the right & bottom for the SE seabed cast shadow.
    side_margin = max(2, int(round(spec.w * (0.055 if spec.low_profile else 0.068))))
    top_margin = 1
    bot_margin = max(2, int(round(spec.h * (0.045 if spec.low_profile else 0.055))))

    usable_w = max(8, spec.w - 2 * side_margin)
    usable_h = max(8, spec.h - top_margin - bot_margin)
    scale = min(usable_w / sw, usable_h / sh)
    new_w = max(1, int(round(sw * scale)))
    new_h = max(1, int(round(sh * scale)))

    resized = _premultiplied_lanczos(cropped, new_w, new_h)
    quantized = _option_a_quantize(resized, num_colors=QUANT_COLORS)

    # Place sprite centered horizontally at x = spec.w / 2, bottom aligned above bot_margin
    canvas_fg = np.zeros((spec.h, spec.w, 4), dtype=np.uint8)
    paste_x = (spec.w - new_w) // 2
    paste_y = spec.h - bot_margin - new_h
    if paste_y < top_margin:
        paste_y = top_margin
    canvas_fg[paste_y : paste_y + new_h, paste_x : paste_x + new_w] = quantized

    # Synthesize directional SE seabed cast shadow and composite sprite over shadow
    shadow_layer = _synthesize_se_seabed_shadow(
        canvas_fg,
        strength=spec.shadow_strength,
        low_profile=spec.low_profile,
    )
    final_rgba = _composite_over(canvas_fg, shadow_layer)
    final_rgba[final_rgba[:, :, 3] == 0] = 0

    # Anchor calibration: exact 0.5 horizontally, isometric footprint baseline vertically
    anchor_x = 0.5
    anchor_y = round(spec.anchor_y, 4)
    return final_rgba, anchor_x, anchor_y


# ============================================================================
# Stage 5: MaxRects BSSF Atlas Packer (2px Transparent Gutter, Zeroed RGB)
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
    ]
    ordered = sorted(items, key=lambda it: (max(it.spec.w, it.spec.h), it.spec.w * it.spec.h), reverse=True)

    for cand_w, cand_h in candidates:
        bin_pack = MaxRectsBin(cand_w - PADDING, cand_h - PADDING)
        placements: List[Tuple[RenderedSprite, Rect]] = []
        ok = True
        for item in ordered:
            rect = bin_pack.insert(item.spec.w + PADDING, item.spec.h + PADDING)
            if rect is None:
                ok = False
                break
            placements.append((item, rect))
        if ok:
            atlas = np.zeros((cand_h, cand_w, 4), dtype=np.uint8)
            frames_unordered: Dict[str, dict] = {}
            for item, rect in placements:
                fx = rect.x + PADDING
                fy = rect.y + PADDING
                atlas[fy : fy + item.spec.h, fx : fx + item.spec.w] = item.rgba
                frames_unordered[item.spec.key] = {
                    "x": fx,
                    "y": fy,
                    "w": item.spec.w,
                    "h": item.spec.h,
                    "anchorX": item.anchor_x,
                    "anchorY": item.anchor_y,
                }
            # Enforce zeroed RGB on all transparent pixels
            atlas[atlas[:, :, 3] == 0] = 0
            frames = {k: frames_unordered[k] for k in CANONICAL_ORDER}
            return cand_w, cand_h, atlas, frames

    raise RuntimeError("Could not pack all 36 ocean sprites within 1024x1024!")


# ============================================================================
# Stage 6: Automated Pixel-Exact, Gutter, Purity & No-Outline Verification
# ============================================================================

def verify_atlas(
    webp_path: Path,
    expected_atlas: np.ndarray,
    frames: Dict[str, dict],
    items_by_key: Dict[str, RenderedSprite],
) -> None:
    reloaded = np.array(Image.open(webp_path).convert("RGBA"))
    assert reloaded.shape == expected_atlas.shape, f"Shape mismatch: {reloaded.shape} vs {expected_atlas.shape}"
    assert reloaded.shape[0] <= MAX_ATLAS_SIZE and reloaded.shape[1] <= MAX_ATLAS_SIZE
    assert np.array_equal(reloaded, expected_atlas), "Lossless WebP exact=True round-trip mismatch!"

    # Zeroed transparent RGB check
    trans = reloaded[:, :, 3] == 0
    assert not np.any(reloaded[trans, :3] != 0), "Non-zero RGB found in transparent pixels!"

    h_sheet, w_sheet = reloaded.shape[:2]
    total_warm = 0
    total_red_halo = 0
    total_black_outline = 0
    total_fg = 0

    for key, f in frames.items():
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        patch = reloaded[y : y + h, x : x + w]
        assert np.array_equal(patch, items_by_key[key].rgba), f"Frame mismatch for {key}"

        # Strict 2px gutter check on all 4 sides
        gx0 = max(0, x - PADDING)
        gy0 = max(0, y - PADDING)
        gx1 = min(w_sheet, x + w + PADDING)
        gy1 = min(h_sheet, y + h + PADDING)
        assert np.all(reloaded[gy0:y, gx0:gx1, 3] == 0), f"Top gutter bleed on {key}"
        assert np.all(reloaded[y + h : gy1, gx0:gx1, 3] == 0), f"Bottom gutter bleed on {key}"
        assert np.all(reloaded[y : y + h, gx0:x, 3] == 0), f"Left gutter bleed on {key}"
        assert np.all(reloaded[y : y + h, x + w : gx1, 3] == 0), f"Right gutter bleed on {key}"

        # Purity checks on visible non-shadow pixels
        R = patch[:, :, 0].astype(np.int16)
        G = patch[:, :, 1].astype(np.int16)
        B = patch[:, :, 2].astype(np.int16)
        A = patch[:, :, 3].astype(np.int16)
        vis = A >= 24
        fg_cnt = int(vis.sum())
        total_fg += fg_cnt

        # 0% warm orange/red/terracotta pixels
        warm = vis & ((R - np.maximum(G, B)) > 8) & (R > 40)
        warm_cnt = int(warm.sum())
        total_warm += warm_cnt

        # 0% red chroma fringe on semi-transparent edges
        red_halo = (A > 0) & (A < 220) & ((R - np.maximum(G, B)) > 10)
        halo_cnt = int(red_halo.sum())
        total_red_halo += halo_cnt

        # 0% thick pure-black cartoon outlines on opaque silhouette
        opaque = A >= 180
        near_black = opaque & (R < 8) & (G < 8) & (B < 8)
        blk_cnt = int(near_black.sum())
        total_black_outline += blk_cnt

        assert warm_cnt == 0, f"Purity failure on {key}: {warm_cnt} warm orange/red pixels!"
        assert halo_cnt == 0, f"Chroma halo failure on {key}: {halo_cnt} red fringe pixels!"
        assert blk_cnt == 0, f"Black outline failure on {key}: {blk_cnt} pure-black pixels!"

    print(
        f"[VERIFIED] {len(frames)} frames | {w_sheet}x{h_sheet} lossless WebP | "
        f"fg={total_fg:,} px | warm_red/orange={total_warm} (0.00%) | "
        f"red_halo={total_red_halo} (0.00%) | black_outline={total_black_outline} (0.00%)"
    )


# ============================================================================
# Stage 7: Visual QA Sheet Over Sunlit Turquoise-Teal Seabed Backdrop
# ============================================================================

def _make_seabed_backdrop(w: int, h: int) -> Image.Image:
    """Generates a sunlit turquoise-teal underwater seabed with subtle caustic ripples."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Smooth layered underwater caustics + gentle seabed depth variation
    w1 = np.sin(xx * 0.045 + yy * 0.025) * np.cos(xx * 0.020 - yy * 0.055)
    w2 = np.sin(xx * 0.11 - yy * 0.08 + 1.4) * 0.5 + np.cos(xx * 0.07 + yy * 0.13) * 0.5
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


def build_qa_sheet(items: List[RenderedSprite], out_path: Path, zoom: int = 2) -> None:
    """
    Renders a comprehensive visual QA showcase placing ALL 36 extracted sprites
    over a sunlit turquoise-teal seabed at 2x nearest zoom + a 1x native-scale seabed diorama strip!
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
    cell_w = 310
    cell_h = 285
    header_h = 34
    pad_x = 20
    pad_y = 18
    sheet_w = pad_x * 2 + max_cols * cell_w

    # 1x native-scale composition diorama banner at top
    diorama_h = 260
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

    # --- Top Banner: 1x Native-Scale Sunlit Underwater Reef Settlement Diorama ---
    draw.rectangle([pad_x, pad_y, sheet_w - pad_x, pad_y + header_h - 2], fill=(12, 56, 70))
    draw.text(
        (pad_x + 12, pad_y + 10),
        "WAVE A3 — 100% PURE AQUATIC AoE2 OPTION-A ATLAS QA (36 SPRITES, 0% RED HALO, 0% WARM LEAK, 0% BLACK OUTLINE) — 1x NATIVE SEABED PREVIEW",
        fill=(158, 246, 255),
        font=font,
    )
    body_w = sheet_w - pad_x * 2
    diorama_bg = _make_seabed_backdrop(body_w, diorama_h)
    sheet.paste(diorama_bg, (pad_x, pad_y + header_h))

    by_key = {it.spec.key: it for it in items}
    diorama_layout = [
        ("aoe_o_grove_1",   110, 145),
        ("aoe_o_kelp_1",     60, 185),
        ("aoe_o_coral_1",   185, 195),
        ("aoe_o_hearth",    265, 190),
        ("aoe_o_e1_hut",    340, 165),
        ("aoe_o_e1_hall",   425, 180),
        ("aoe_o_e2_turbine",515, 185),
        ("aoe_o_e2_house",  595, 165),
        ("aoe_o_e2_market", 690, 195),
        ("aoe_o_e2_temple", 815, 180),
        ("aoe_o_e3_academy",945, 185),
        ("aoe_o_e3_fortress",1085, 195),
        ("aoe_o_wonder_3", 1245, 200),
        ("aoe_o_tower",    1360, 190),
        ("aoe_o_gate_ne",  1435, 195),
        ("aoe_o_grove_2",  1505, 165),
    ]
    for k, dx_pos, dy_base in diorama_layout:
        it = by_key[k]
        sp_im = Image.fromarray(it.rgba, mode="RGBA")
        px = pad_x + int(round(dx_pos - it.spec.w * it.anchor_x))
        py = pad_y + header_h + int(round(dy_base - it.spec.h * it.anchor_y))
        sheet.paste(sp_im, (px, py), sp_im)

    # --- Per-Category 2x Crisp Nearest Audit Grid ---
    for gname, sy, sec_h, gitems in sections:
        draw.rectangle([pad_x, sy, sheet_w - pad_x, sy + header_h - 2], fill=(14, 62, 76))
        draw.text(
            (pad_x + 12, sy + 10),
            f"[PURE AQUATIC SEABED]  {gname} ({len(gitems)} sprites) — {zoom}x Nearest Option-A Micro-Pixel Inspection",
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
            z_w = item.spec.w * zoom
            z_h = item.spec.h * zoom
            # Keep inside cell if a huge wonder at 2x slightly exceeds cell height
            eff_scale = min(1.0, (cell_w - 16) / max(1, z_w), (cell_h - 38) / max(1, z_h))
            draw_w = max(1, int(round(z_w * eff_scale)))
            draw_h = max(1, int(round(z_h * eff_scale)))
            sp_scaled = sp_im.resize((draw_w, draw_h), Image.Resampling.NEAREST)

            cx = (bx0 + bx1) // 2
            anchor_line_y = by1 - 44
            paste_x = int(round(cx - draw_w * item.anchor_x))
            paste_y = int(round(anchor_line_y - draw_h * item.anchor_y))
            if paste_y < by0 + 4:
                paste_y = by0 + 4

            # Subtle anchor guide ticks
            draw.line([(bx0 + 6, anchor_line_y), (bx0 + 16, anchor_line_y)], fill=(96, 224, 238))
            draw.line([(bx1 - 16, anchor_line_y), (bx1 - 6, anchor_line_y)], fill=(96, 224, 238))
            sheet.paste(sp_scaled, (paste_x, paste_y), sp_scaled)

            # Label plate
            draw.rectangle([bx0 + 2, by1 - 24, bx1 - 2, by1 - 2], fill=(8, 30, 38))
            lbl = f"{item.spec.key}  ({item.spec.w}x{item.spec.h}  ay={item.anchor_y:.2f})"
            draw.text((bx0 + 8, by1 - 18), lbl, fill=(224, 250, 255), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    print(f"[QA SHEET] Saved {out_path} ({sheet.size[0]}x{sheet.size[1]})")


# ============================================================================
# Main Entrypoint
# ============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Build Starfire Wave A3 Pure Aquatic AoE2 Option-A Sprite Atlas.")
    parser.add_argument("--qa", type=Path, default=DEFAULT_QA_PATH, help="Output path for visual QA PNG")
    parser.add_argument("--no-qa", action="store_true", help="Skip generating visual QA PNG")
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

    rendered: List[RenderedSprite] = []
    for spec in SPRITE_SPECS:
        crop_rgb, allowed_mask = extracted_cells[spec.sheet][(spec.row, spec.col)]
        hd_rgba = chroma_key_red_aquatic(crop_rgb, allowed_mask)
        final_rgba, ax, ay = process_sprite(hd_rgba, spec)
        assert final_rgba.shape == (spec.h, spec.w, 4), (
            f"Size mismatch for {spec.key}: got {final_rgba.shape}, expected ({spec.h}, {spec.w}, 4)"
        )
        rendered.append(RenderedSprite(spec=spec, rgba=final_rgba, anchor_x=ax, anchor_y=ay))

    items_by_key = {it.spec.key: it for it in rendered}
    atlas_w, atlas_h, atlas_rgba, frames = pack_atlas(rendered)

    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    Image.fromarray(atlas_rgba, mode="RGBA").save(
        OUT_WEBP,
        format="WEBP",
        lossless=True,
        exact=True,
        quality=100,
        method=6,
    )

    manifest = {
        "sheet": "./assets/atlases/aoe2_ocean_atlas.webp",
        "width": atlas_w,
        "height": atlas_h,
        "frames": frames,
    }
    OUT_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    verify_atlas(OUT_WEBP, atlas_rgba, frames, items_by_key)
    print(f"[ATLAS] Wrote {OUT_WEBP} ({OUT_WEBP.stat().st_size:,} bytes) & {OUT_JSON} ({len(frames)} frames)")

    if not args.no_qa:
        build_qa_sheet(rendered, args.qa, zoom=2)


if __name__ == "__main__":
    main()
