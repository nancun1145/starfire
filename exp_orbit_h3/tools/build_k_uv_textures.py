#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Genuine UV/Object-Space Painterly Impasto Texture Authoring Pipeline for Dynamic & Static K.

Uses our 4 real oil-on-canvas impasto material studies and 16 isolated hog-bristle /
palette-knife brush stamps (`paint_sources/impasto_*.jpg`) together with the frozen H2A
structural panel seams/grooves (`readonly_h2a/exp_orbit_h2a/assets/textures/`) to author
2048x2048 UV-bound impasto albedo, tactile brush-ridge normal maps, and cavity-glaze
metallicRoughness maps.

Zero geometry change! Every stroke is permanently anchored to 3D UV0 so dynamic rotating
ring & shuttle surfaces exhibit zero sliding, zero shower-door swimming, and zero stretching
when rotating out from behind occlusion.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
from PIL import Image

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
PAINT_SRC = H3_DIR / "paint_sources"
OUT_TEX = H3_DIR / "paint_sources" / "k_uv_textures"
H2A_TEX = H3_DIR / "inputs" / "h2a_base_textures"


def make_seamless_tile(img_rgb: np.ndarray, out_size: int = 1024, crop_frac: float = 0.68) -> np.ndarray:
    """Create a bold macro-scale toroidal seamless tile from an impasto oil-painting scan."""
    oh, ow = img_rgb.shape[:2]
    ch, cw = int(oh * crop_frac), int(ow * crop_frac)
    y0, x0 = (oh - ch) // 2, (ow - cw) // 2
    cropped = img_rgb[y0:y0 + ch, x0:x0 + cw]
    im = cv2.resize(cropped, (out_size, out_size), interpolation=cv2.INTER_LANCZOS4).astype(np.float32) / 255.0
    # Shift by half width/height and blend edges with smooth cosine diamond weight so seams vanish cleanly
    shifted = np.roll(np.roll(im, out_size // 2, axis=0), out_size // 2, axis=1)
    u = np.linspace(0.0, 1.0, out_size, endpoint=False, dtype=np.float32)
    wx = 0.5 - 0.5 * np.cos(2.0 * math.pi * u)
    wy = wx[:, None]
    w_center = (wy * wx[None, :]) ** 0.75
    w_shift = ((1.0 - wy) * (1.0 - wx[None, :])) ** 0.75
    ws = w_center + w_shift
    blend = (im * w_center[:, :, None] + shifted * w_shift[:, :, None]) / np.maximum(ws[:, :, None], 1e-5)
    dom_orig = (w_center >= w_shift)[:, :, None]
    dom = np.where(dom_orig, im, shifted)
    hp = dom - cv2.GaussianBlur(dom, (0, 0), 13.0)
    # Boost impasto brushstroke micro-contrast cleanly so brush tracks stay readable at 720p/1080p
    res = np.clip(blend + hp * 0.72, 0.0, 1.0)
    return res


def extract_bristle_stamps(sheet_path: Path) -> List[np.ndarray]:
    """Extract 16 clean monochrome oil-bristle / palette-knife brush alpha stamps from the 4x4 grid."""
    raw = np.asarray(Image.open(sheet_path).convert("L"), dtype=np.float32) / 255.0
    H, W = raw.shape
    ch, cw = H // 4, W // 4
    stamps = []
    for r in range(4):
        for c in range(4):
            cell = raw[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            s = np.clip((cell - 0.08) / 0.92, 0.0, 1.0)
            ys, xs = np.nonzero(s > 0.05)
            if len(xs) < 40:
                continue
            y0, y1 = max(0, ys.min() - 2), min(ch, ys.max() + 3)
            x0, x1 = max(0, xs.min() - 2), min(cw, xs.max() + 3)
            stamps.append(s[y0:y1, x0:x1])
    return stamps


def stamp_toroidal_brushstrokes(
    canvas_rgb: np.ndarray,
    height_buf: np.ndarray,
    stamps: List[np.ndarray],
    palette_rgbs: List[Tuple[float, float, float]],
    count: int,
    scale_range: Tuple[float, float],
    angle_deg_choices: List[float],
    angle_jitter_deg: float,
    alpha_range: Tuple[float, float],
    seed: int,
) -> Tuple[np.ndarray, np.ndarray]:
    """Stamp authentic hog-bristle / palette-knife strokes seamlessly across a toroidal UV canvas."""
    rng = np.random.default_rng(seed)
    H, W = canvas_rgb.shape[:2]
    out_c = canvas_rgb.copy()
    out_h = height_buf.copy()

    for _ in range(count):
        st = stamps[int(rng.integers(0, len(stamps)))]
        sc = float(rng.uniform(scale_range[0], scale_range[1]))
        sh = max(14, int(st.shape[0] * sc))
        sw = max(20, int(st.shape[1] * sc))
        st_r = cv2.resize(st, (sw, sh), interpolation=cv2.INTER_AREA)

        ang = float(rng.choice(angle_deg_choices)) + float(rng.uniform(-angle_jitter_deg, angle_jitter_deg))
        pad = int(math.hypot(sw, sh)) + 4
        sq = np.zeros((pad, pad), dtype=np.float32)
        y0 = (pad - sh) // 2
        x0 = (pad - sw) // 2
        sq[y0:y0 + sh, x0:x0 + sw] = st_r
        M = cv2.getRotationMatrix2D((pad * 0.5, pad * 0.5), ang, 1.0)
        rot = cv2.warpAffine(sq, M, (pad, pad), flags=cv2.INTER_LINEAR, borderValue=0.0)
        ys, xs = np.nonzero(rot > 0.03)
        if len(xs) == 0:
            continue
        ry0, ry1 = ys.min(), ys.max() + 1
        rx0, rx1 = xs.min(), xs.max() + 1
        mask = rot[ry0:ry1, rx0:rx1]
        mh, mw = mask.shape

        cx = int(rng.integers(0, W))
        cy = int(rng.integers(0, H))
        op = float(rng.uniform(alpha_range[0], alpha_range[1]))
        col = np.array(palette_rgbs[int(rng.integers(0, len(palette_rgbs)))], dtype=np.float32)
        col = np.clip(col * float(rng.uniform(0.91, 1.09)), 0.0, 1.0)

        wy = (np.arange(mh) + cy - mh // 2) % H
        wx = (np.arange(mw) + cx - mw // 2) % W
        yy, xx = np.meshgrid(wy, wx, indexing="ij")

        a = np.clip(mask * op, 0.0, 0.94)
        out_c[yy, xx] = out_c[yy, xx] * (1.0 - a[:, :, None]) + col[None, None, :] * a[:, :, None]
        h_val = 0.5 + (mask - 0.32) * 0.68
        out_h[yy, xx] = out_h[yy, xx] * (1.0 - a * 0.75) + h_val * (a * 0.75)

    return out_c, out_h


def height_to_normal_rgb(h_field: np.ndarray, strength: float = 4.2) -> np.ndarray:
    """OpenGL tangent-space RGB8 normal map (+X right, +Y up, +Z out)."""
    hL = np.roll(h_field, 1, axis=1)
    hR = np.roll(h_field, -1, axis=1)
    hU = np.roll(h_field, 1, axis=0)
    hD = np.roll(h_field, -1, axis=0)
    gx = (hR - hL) * 0.5 * strength
    gy = (hU - hD) * 0.5 * strength
    nx, ny, nz = -gx, -gy, np.ones_like(h_field, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def blend_normal_maps(n_struct_u8: np.ndarray, n_paint_u8: np.ndarray, paint_weight: float = 0.85) -> np.ndarray:
    """Whiteout normal blending keeping structural panel bevels + tactile impasto brush ridges."""
    ns = (n_struct_u8.astype(np.float32) / 255.0) * 2.0 - 1.0
    npn = (n_paint_u8.astype(np.float32) / 255.0) * 2.0 - 1.0
    rx = ns[:, :, 0] + npn[:, :, 0] * paint_weight
    ry = ns[:, :, 1] + npn[:, :, 1] * paint_weight
    rz = np.maximum(ns[:, :, 2] * npn[:, :, 2], 0.08)
    inv = 1.0 / np.sqrt(rx * rx + ry * ry + rz * rz + 1e-12)
    rgb = np.stack([rx * inv * 0.5 + 0.5, ry * inv * 0.5 + 0.5, rz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def build_material_set(
    out_prefix: str,
    h2a_prefix: str,
    paint_sheet_path: Path,
    stamps: List[np.ndarray],
    target_mean_rgb: Tuple[float, float, float],
    stroke_palette: List[Tuple[float, float, float]],
    umber_seam_rgb: Tuple[float, float, float],
    rough_range: Tuple[float, float],
    metallic_val: float,
    paint_mix: float,
    seed: int,
    size: int = 1024,
) -> Dict:
    h2a_bc = np.asarray(Image.open(H2A_TEX / f"{h2a_prefix}_baseColor.png").convert("RGB").resize((size, size), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    h2a_mr = np.asarray(Image.open(H2A_TEX / f"{h2a_prefix}_metallicRoughness.png").convert("RGB").resize((size, size), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    h2a_nm = np.asarray(Image.open(H2A_TEX / f"{h2a_prefix}_normal.png").convert("RGB").resize((size, size), Image.Resampling.LANCZOS))

    h2a_ao = h2a_mr[:, :, 0]
    seam_mask = np.clip((0.89 - h2a_ao) / 0.34, 0.0, 1.0)
    # Wider burnt-umber oil wash halo around every structural panel seam so seams read like concept_art_hero!
    seam_wash = cv2.GaussianBlur(seam_mask, (0, 0), 11.0)
    seam_wash = np.clip(seam_wash * 1.9, 0.0, 1.0)

    raw_sheet = np.asarray(Image.open(paint_sheet_path).convert("RGB"))
    tile = make_seamless_tile(raw_sheet, out_size=size, crop_frac=0.66)

    cur_mean = tile.mean(axis=(0, 1))
    tgt = np.array(target_mean_rgb, dtype=np.float32)
    tile_cal = np.clip(tile * (tgt / np.maximum(cur_mean, 0.05))[None, None, :], 0.0, 1.0)

    # Enhance tonal richness (warm/cool plate variation) of genuine painting sheet
    tile_mean_img = cv2.GaussianBlur(tile_cal, (0, 0), 35.0)
    tile_cal = np.clip(tile_mean_img + (tile_cal - tile_mean_img) * 1.38, 0.0, 1.0)

    base = h2a_bc * (1.0 - paint_mix) + tile_cal * paint_mix

    sheet_luma = 0.299 * tile[:, :, 0] + 0.587 * tile[:, :, 1] + 0.114 * tile[:, :, 2]
    hp_luma = sheet_luma - cv2.GaussianBlur(sheet_luma, (0, 0), 25.0)
    impasto_h = np.clip(0.5 + hp_luma * 2.8, 0.0, 1.0)

    # Stamp bold directional hog-bristle / palette-knife strokes clearly visible at hero viewing distance!
    base, impasto_h = stamp_toroidal_brushstrokes(
        base, impasto_h, stamps,
        palette_rgbs=stroke_palette,
        count=165,
        scale_range=(0.35, 0.88),
        angle_deg_choices=[0.0, 90.0, 180.0, 270.0],
        angle_jitter_deg=8.5,
        alpha_range=(0.24, 0.54),
        seed=seed,
    )

    # Rich burnt-umber / raw-sienna oil glazing pooled in panel seams & weathered borders
    umber = np.array(umber_seam_rgb, dtype=np.float32)[None, None, :]
    base = base * (1.0 - seam_wash[:, :, None] * 0.65) + (base * umber * 1.15) * (seam_wash[:, :, None] * 0.65)
    base = base * (1.0 - seam_mask[:, :, None] * 0.78) + (umber * 0.38) * (seam_mask[:, :, None] * 0.78)
    base = np.clip(base, 0.0, 1.0)

    # Pre-filter impasto height to broad macro oil ridges (sigma=4.0) so distant 670m Cycles rays
    # never suffer 1-texel normal-map aliasing / glossy sparkle without OIDN!
    impasto_h_macro = cv2.GaussianBlur(impasto_h, (0, 0), 4.0)
    n_paint = height_to_normal_rgb(impasto_h_macro, strength=1.35)
    n_combined = blend_normal_maps(h2a_nm, n_paint, paint_weight=0.38)

    # Gently calm sub-pixel 1px albedo grain while keeping bold macro brushstrokes and seam washes crisp
    base = cv2.GaussianBlur(base, (0, 0), 1.0)
    base = np.clip(base, 0.0, 1.0)

    r_ao = np.clip(h2a_ao * (1.0 - seam_wash * 0.28), 0.22, 1.0)
    r_rough = rough_range[0] + (rough_range[1] - rough_range[0]) * np.clip(1.0 - impasto_h_macro * 0.65 + seam_wash * 0.35, 0.0, 1.0)
    r_metal = np.clip(h2a_mr[:, :, 2] * 0.35 + metallic_val * 0.65 * (1.0 - seam_mask * 0.35), 0.0, 1.0)
    mr_u8 = np.clip(np.round(np.stack([r_ao, r_rough, r_metal], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    OUT_TEX.mkdir(parents=True, exist_ok=True)
    bc_u8 = np.clip(np.round(base * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(bc_u8, "RGB").save(OUT_TEX / f"{out_prefix}_baseColor.png")
    Image.fromarray(n_combined, "RGB").save(OUT_TEX / f"{out_prefix}_normal.png")
    Image.fromarray(mr_u8, "RGB").save(OUT_TEX / f"{out_prefix}_metallicRoughness.png")

    return {
        "prefix": out_prefix,
        "source_sheet": paint_sheet_path.name,
        "size": size,
        "mean_srgb": [round(float(bc_u8[:, :, c].mean()), 1) for c in range(3)],
    }


def main() -> None:
    stamps = extract_bristle_stamps(PAINT_SRC / "impasto_bristle_stamps.jpg")
    print(f"Extracted {len(stamps)} authentic oil bristle/knife brush stamps.", flush=True)

    manifest = {"stamps_extracted": len(stamps), "materials": []}

    # 1. Warm Bone-White Ceramic (matching concept_art_hero creamy bone-ivory + umber patina!)
    manifest["materials"].append(build_material_set(
        out_prefix="k_ceramic",
        h2a_prefix="ceramic",
        paint_sheet_path=PAINT_SRC / "impasto_ceramic_sheet.jpg",
        stamps=stamps,
        target_mean_rgb=(0.87, 0.82, 0.71),
        stroke_palette=[
            (0.95, 0.91, 0.81),  # creamy bone-ivory knife highlight
            (0.86, 0.80, 0.68),  # warm parchment ceramic
            (0.75, 0.71, 0.64),  # weathered stone ceramic
            (0.58, 0.46, 0.33),  # raw-umber weathering stroke
        ],
        umber_seam_rgb=(0.34, 0.22, 0.13),
        rough_range=(0.72, 0.95),
        metallic_val=0.04,
        paint_mix=0.88,
        seed=701,
    ))

    # 2. Cowl-specific Ceramic (strictly aligned to cowl_v1 UV atlas)
    manifest["materials"].append(build_material_set(
        out_prefix="k_cowl_ceramic",
        h2a_prefix="_cowl_ceramic",
        paint_sheet_path=PAINT_SRC / "impasto_ceramic_sheet.jpg",
        stamps=stamps,
        target_mean_rgb=(0.87, 0.82, 0.71),
        stroke_palette=[
            (0.94, 0.90, 0.80),
            (0.85, 0.79, 0.68),
            (0.74, 0.71, 0.65),
            (0.56, 0.44, 0.31),
        ],
        umber_seam_rgb=(0.32, 0.21, 0.12),
        rough_range=(0.72, 0.95),
        metallic_val=0.04,
        paint_mix=0.86,
        seed=702,
    ))

    # 3. Forged Dark Graphite Structural Metal (satin painted steel — clean contrast without metallic noise)
    manifest["materials"].append(build_material_set(
        out_prefix="k_graphite",
        h2a_prefix="graphite",
        paint_sheet_path=PAINT_SRC / "impasto_graphite_sheet.jpg",
        stamps=stamps,
        target_mean_rgb=(0.24, 0.25, 0.28),
        stroke_palette=[
            (0.44, 0.45, 0.48),  # brushed dry-brush edge steel
            (0.25, 0.27, 0.30),  # cool forged graphite
            (0.14, 0.15, 0.18),  # deep charcoal oil shadow
            (0.34, 0.28, 0.22),  # warm oxidized bronze-umber grime
        ],
        umber_seam_rgb=(0.22, 0.16, 0.11),
        rough_range=(0.58, 0.82),
        metallic_val=0.45,
        paint_mix=0.85,
        seed=703,
    ))

    # 4. Weathered Ochre-Gold Maintenance Sector (satin-matte amber-ochre enamel like concept_art_hero)
    manifest["materials"].append(build_material_set(
        out_prefix="k_ochre",
        h2a_prefix="ochre",
        paint_sheet_path=PAINT_SRC / "impasto_ochre_sheet.jpg",
        stamps=stamps,
        target_mean_rgb=(0.78, 0.54, 0.19),
        stroke_palette=[
            (0.95, 0.75, 0.34),  # warm gold palette-knife ridge
            (0.80, 0.54, 0.19),  # rich ochre-gold body
            (0.58, 0.35, 0.12),  # burnt-sienna patina
            (0.36, 0.22, 0.09),  # deep umber scorch
        ],
        umber_seam_rgb=(0.28, 0.16, 0.07),
        rough_range=(0.58, 0.82),
        metallic_val=0.18,
        paint_mix=0.88,
        seed=704,
    ))

    (OUT_TEX / "k_uv_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Built all UV-bound painterly K textures:", json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
