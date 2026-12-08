#!/usr/bin/env python3
"""
Starfire Wave 1F — Option-A Age of Empires II: DE Sprite Harmonizer

Re-processes all non-building creature, species, hero, encounter, ancient fauna,
ship, caravan, wildlife, raider, and pest sprites in assets/sprites/*.webp into
Option-A AoE2:DE no-black-outline micro-pixel fidelity directly from their high-res
RGBA masters in assets/hd_masters/*.webp:

  - Leaves all bld_* building sprites completely untouched!
  - Preserves exact original sprite canvas dimensions (origW x origH) for 100%
    zero-regression atlas packing & animation bounding boxes.
  - NO PixelOE black outline expansion and NO 1px black Sel-Out comic border!
  - Softens baked-in harsh dark outer ink borders on HD masters into directional
    NW-sunlit / SE-shaded local-hue micro-pixel shading (luminance >= 0.14 on
    bright-interior rims, monotonic shadow toe on genuinely dark materials like
    obsidian geodes, raven wings, and dark mahogany ship hulls so zero inverted
    light halos occur).
  - Clean RGB-bled + Lanczos downsampling with crisp Option-A foreground alpha
    (preserving natural translucency on bioluminescent jellyfish).
  - Rich 64–96 adaptive FASTOCTREE palette quantization (dither=NONE), preserving
    fur, scales, sails, feathers, wood grain, fins, and bioluminescent accents.
  - Strictly zeroed RGB on all fully transparent pixels (rgba(0,0,0,0)), lossless
    exact=True WebP output.
  - Clean fallback path for any future non-building sprite lacking an HD master:
    softens pure-black outer 1px outline pixels by blending 55% toward 0.55x
    nearest opaque interior color.

Usage:
    python3 tools/upgrade_sprites_optionA.py [--dry-run] [--qa-out PATH]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SPRITES_DIR = ROOT / "assets" / "sprites"
HD_DIR = ROOT / "assets" / "hd_masters"

# Sprites that naturally possess luminous translucent membranes/tentacles
TRANSLUCENT_SPRITES = frozenset({"jellyfish", "spr_jelly_glow"})


def rgb_luminance(rgb_f: np.ndarray) -> np.ndarray:
    """Rec.709 relative luminance in [0, 1] from float32 RGB in [0, 255]."""
    return (
        0.2126 * rgb_f[..., 0]
        + 0.7152 * rgb_f[..., 1]
        + 0.0722 * rgb_f[..., 2]
    ) / 255.0


def boost_chroma(rgb_f: np.ndarray, factor: float) -> np.ndarray:
    """Slightly boost color saturation around Rec.709 luminance."""
    lum = (
        0.2126 * rgb_f[..., 0:1]
        + 0.7152 * rgb_f[..., 1:2]
        + 0.0722 * rgb_f[..., 2:3]
    )
    return np.clip(lum + (rgb_f - lum) * factor, 0.0, 255.0)


def diffuse_rgb_from_mask(
    rgb_f: np.ndarray,
    known_mask: np.ndarray,
    target_mask: np.ndarray,
    iters: int = 16,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Fast vectorized weighted 8-neighbor diffusion of RGB values from `known_mask`
    outward into `target_mask`.
    """
    H, W = known_mask.shape
    out = rgb_f.copy()
    known = known_mask.copy()

    for _ in range(iters):
        need = target_mask & (~known)
        if not np.any(need):
            break
        acc = np.zeros_like(out)
        cnt = np.zeros((H, W), dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                w = 1.0 if (dy == 0 or dx == 0) else 0.7071
                sy0, sy1 = max(0, -dy), H - max(0, dy)
                sx0, sx1 = max(0, -dx), W - max(0, dx)
                ty0, ty1 = max(0, dy), H - max(0, -dy)
                tx0, tx1 = max(0, dx), W - max(0, -dx)
                ks = known[sy0:sy1, sx0:sx1]
                acc[ty0:ty1, tx0:tx1] += out[sy0:sy1, sx0:sx1] * (ks[:, :, None] * w)
                cnt[ty0:ty1, tx0:tx1] += ks.astype(np.float32) * w
        newly = need & (cnt > 0.0)
        if not np.any(newly):
            break
        out[newly] = acc[newly] / cnt[newly, None]
        known[newly] = True

    return out, known


def bleed_rgb_into_transparent(
    rgba_f: np.ndarray, alpha_thr: float = 100.0, iters: int = 10
) -> np.ndarray:
    """
    Extend foreground RGB outward into transparent pixels before Lanczos resize so
    negative filter sidelobes NEVER pull (0, 0, 0) black into sprite edges.
    """
    H, W = rgba_f.shape[:2]
    known = rgba_f[:, :, 3] >= alpha_thr
    if not np.any(known):
        known = rgba_f[:, :, 3] > 0
    if not np.any(known):
        return rgba_f[:, :, :3].copy()
    target = np.ones((H, W), dtype=bool)
    bled, _ = diffuse_rgb_from_mask(rgba_f[:, :, :3], known, target, iters=iters)
    return bled


def apply_monotonic_shadow_toe(rgb_f: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """
    Smoothly lift dead pitch-black shadow pixels (lum < 0.16) using a strictly
    monotonic toe curve tinted gently with local hue (warm umber or cool slate).
    Preserves luminance ordering so dark hulls/obsidian rock never get bright halos!
    """
    out = rgb_f.copy()
    if not np.any(mask):
        return out

    lum = rgb_luminance(out)
    toe_zone = mask & (lum < 0.16)
    if not np.any(toe_zone):
        return out

    l_z = lum[toe_zone]
    # Smooth C1 monotonic toe: 0.00 -> 0.065, 0.08 -> 0.096, 0.16 -> 0.160
    t = 1.0 - (l_z / 0.16)
    l_new = l_z + 0.065 * (t * t)
    deficit = (l_new - l_z) * 255.0

    # Local hue tint: cool slate-teal if blue dominates, warm umber otherwise
    r_z = out[toe_zone, 0]
    g_z = out[toe_zone, 1]
    b_z = out[toe_zone, 2]
    is_cool = b_z > (r_z + 5.0)
    tr = np.where(is_cool, 0.86, 1.12)
    tg = np.where(is_cool, 0.98, 0.98)
    tb = np.where(is_cool, 1.16, 0.84)

    # First scale existing chroma up moderately, then fill remaining deficit with tinted tone
    scale = np.minimum(l_new / np.maximum(l_z, 0.025), 1.85)
    scaled = out[toe_zone] * scale[:, None]
    s_lum = rgb_luminance(scaled)
    rem = np.maximum(0.0, (l_new - s_lum) * 255.0)
    scaled[:, 0] += rem * tr
    scaled[:, 1] += rem * tg
    scaled[:, 2] += rem * tb

    out[toe_zone] = np.clip(scaled, 0.0, 255.0)
    return out


def soften_hd_ink_border(hd_rgba: np.ndarray, target_wh: Tuple[int, int]) -> np.ndarray:
    """
    Stage 1 (HD resolution): Detect baked-in harsh black cartoon ink outlines along
    the outer rim of HD masters and replace them with directional NW-sunlit /
    SE-shaded local-hue shading derived from clean interior colors.

    Crucially, checks the luminance gap between interior and rim so genuinely dark
    shaded materials (mahogany ship keels, basalt geodes, raven feathers) stay deep
    and volumetric without ever developing an inverted bright rim halo!
    """
    arr = hd_rgba.astype(np.float32)
    H, W = arr.shape[:2]
    rgb = arr[:, :, :3].copy()
    alpha = arr[:, :, 3]
    opaque = alpha >= 96.0
    if not np.any(opaque):
        return hd_rgba

    dist = cv2.distanceTransform(opaque.astype(np.uint8), cv2.DIST_L2, 5)
    scale_ratio = max(W / max(1, target_wh[0]), H / max(1, target_wh[1]))
    rim_width = max(2.5, min(7.0, scale_ratio * 1.45))

    lum = rgb_luminance(rgb)
    cmax = np.max(rgb, axis=-1)
    cmin = np.min(rgb, axis=-1)
    sat = np.where(cmax > 1.0, (cmax - cmin) / np.maximum(cmax, 1.0), 0.0)

    in_rim = opaque & (dist <= rim_width)
    is_dark_ink = in_rim & ((lum < 0.21) | ((lum < 0.26) & (sat < 0.34)))

    if np.any(is_dark_ink):
        clean_core = opaque & (~is_dark_ink) & ((dist > 1.5) | (lum >= 0.22))
        if not np.any(clean_core):
            clean_core = opaque & (~is_dark_ink)

        if np.any(clean_core):
            inner_rgb, reached = diffuse_rgb_from_mask(rgb, clean_core, is_dark_ink, iters=18)
            inner_lum = rgb_luminance(inner_rgb)

            # Outward silhouette normal via Sobel gradient of distance transform:
            # NW sunlight = (-0.707, -0.707) -> sunlit NW edges (~0.76x), shaded SE edges (~0.50x)
            gx = cv2.Sobel(dist, cv2.CV_32F, 1, 0, ksize=5)
            gy = cv2.Sobel(dist, cv2.CV_32F, 0, 1, ksize=5)
            gnorm = np.sqrt(gx * gx + gy * gy) + 1e-5
            nw_dot = ((-gx / gnorm) * (-0.7071) + (-gy / gnorm) * (-0.7071))
            shade_mult = np.clip(0.62 + 0.15 * nw_dot, 0.48, 0.78)

            # Enrich local hue saturation slightly so shaded rims glow like AoE2 oil paint
            target_rgb = boost_chroma(inner_rgb * shade_mult[:, :, None], 1.10)

            # Enforce floor >= 0.145 ONLY up to 0.90 * inner_lum (never brighter than interior!)
            t_lum = rgb_luminance(target_rgb)
            desired_floor = np.minimum(inner_lum * 0.90, np.where(inner_lum >= 0.22, 0.155, 0.145))
            need_lift = t_lum < desired_floor
            if np.any(need_lift):
                boost = np.minimum(desired_floor / np.maximum(t_lum, 0.03), 2.8)
                target_rgb = np.where(
                    need_lift[:, :, None],
                    np.clip(target_rgb * boost[:, :, None], 0.0, 255.0),
                    target_rgb,
                )

            # Only treat as harsh cartoon ink outline where interior is genuinely brighter
            # than the dark rim pixel (prevents artificial lightening on dark hulls/rock!)
            lum_gap = inner_lum - lum
            gap_conf = np.clip((lum_gap - 0.045) / 0.13, 0.0, 1.0)
            dark_conf = np.clip((0.23 - lum) / 0.14, 0.0, 1.0)
            w = np.where(is_dark_ink & reached, 0.94 * gap_conf * dark_conf, 0.0)[:, :, None]
            rgb = rgb * (1.0 - w) + target_rgb * w

    # Gentle monotonic shadow toe on rim + near-rim dark surfaces (eliminates pure #000
    # while keeping interior eyes and dark crevices crisp and luminance-monotonic)
    toe_mask = opaque & (dist <= rim_width * 1.4)
    rgb = apply_monotonic_shadow_toe(rgb, toe_mask)

    out = arr.copy()
    out[:, :, :3] = np.clip(rgb, 0.0, 255.0)
    return out.astype(np.uint8)


def pick_palette_size(tw: int, th: int) -> int:
    """Rich Option-A adaptive palette budget (64-96 colors) scaled to sprite size."""
    m = max(tw, th)
    if m <= 24:
        return 64
    if m <= 42:
        return 80
    return 96


def quantize_option_a(rgb_u8: np.ndarray, vis_mask: np.ndarray, n_colors: int) -> np.ndarray:
    """
    Option-A adaptive FASTOCTREE palette quantization (dither=NONE) strictly over
    visible foreground pixels (transparent pixels filled with foreground median RGB
    during palette construction so black never steals palette slots).
    """
    if not np.any(vis_mask):
        return rgb_u8
    med = np.median(rgb_u8[vis_mask], axis=0).astype(np.uint8)
    q_in = rgb_u8.copy()
    q_in[~vis_mask] = med
    q_out = Image.fromarray(q_in, mode="RGB").quantize(
        colors=n_colors,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    return np.array(q_out, dtype=np.uint8)


def upgrade_from_hd_master(
    name: str, hd_path: Path, target_wh: Tuple[int, int]
) -> Image.Image:
    """Upgrade a sprite directly from its RGBA HD master to Option-A AoE2:DE fidelity."""
    tw, th = target_wh
    hd = Image.open(hd_path).convert("RGBA")
    hd_arr = np.array(hd, dtype=np.uint8)

    # Clean only tiny 1-2px detached stray cutout noise while preserving intentional spores/particles
    a_bin = (hd_arr[:, :, 3] > 24).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(a_bin)
    if n_lbl > 2:
        max_area = max(int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, n_lbl))
        if max_area > 500:
            for i in range(1, n_lbl):
                if int(stats[i, cv2.CC_STAT_AREA]) <= 2:
                    hd_arr[lbls == i, 3] = 0
    hd_arr[hd_arr[:, :, 3] == 0, :3] = 0

    hd_clean = Image.fromarray(hd_arr, mode="RGBA")
    bbox = hd_clean.getbbox()
    if bbox:
        hd_clean = hd_clean.crop(bbox)

    iw, ih = hd_clean.size
    scale = min(tw / max(1, iw), th / max(1, ih))
    nw = max(4, min(tw, int(round(iw * scale))))
    nh = max(4, min(th, int(round(ih * scale))))

    # Stage 1: HD-stage outer ink border softening
    hd_soft = soften_hd_ink_border(np.array(hd_clean, dtype=np.uint8), (nw, nh))

    # Stage 2: RGB bleed + Lanczos downsampling (zero dark halo ringing!)
    work_f = hd_soft.astype(np.float32)
    bled_rgb = bleed_rgb_into_transparent(work_f, alpha_thr=96.0, iters=10)
    rgb_im = Image.fromarray(np.clip(np.round(bled_rgb), 0, 255).astype(np.uint8), mode="RGB")
    a_im = Image.fromarray(hd_soft[:, :, 3], mode="L")

    rgb_sm = np.array(rgb_im.resize((nw, nh), Image.Resampling.LANCZOS), dtype=np.float32)
    a_sm = np.array(a_im.resize((nw, nh), Image.Resampling.LANCZOS), dtype=np.float32)

    is_translucent = name in TRANSLUCENT_SPRITES
    if is_translucent:
        # Preserve soft glowing bell/tentacle translucency over ocean seabed
        out_a = np.where(a_sm >= 20.0, np.clip(a_sm * 1.06, 0.0, 255.0), 0.0)
    else:
        # Crisp Option-A micro-pixel foreground alpha (zero fuzzy outer smudge!)
        out_a = np.where(a_sm >= 96.0, 255.0, 0.0)
        # Drop single isolated orphan pixel (0 8-neighbors) if body is substantial
        vis_b = (out_a > 0).astype(np.uint8)
        if int(vis_b.sum()) > 30:
            nb_sum = cv2.filter2D(vis_b, cv2.CV_16S, np.ones((3, 3), dtype=np.int16)) - vis_b
            out_a[(vis_b > 0) & (nb_sum == 0)] = 0.0

    # Stage 3: Post-downsample outer rim audit & subtle interior micro-sharpening
    vis = out_a > 0
    if np.any(vis):
        eroded = cv2.erode(vis.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        border = vis & (~eroded)
        lum_sm = rgb_luminance(rgb_sm)

        # Compute local interior neighbor color for every outer border pixel
        if np.any(eroded):
            ref_rgb, reached = diffuse_rgb_from_mask(rgb_sm, eroded, border, iters=4)
        else:
            ref_rgb, reached = rgb_sm.copy(), np.zeros_like(border)
        ref_lum = rgb_luminance(ref_rgb)

        # Soften any residual harsh dark comic border pixel where interior is brighter
        bad_border = border & reached & (lum_sm < 0.145) & (ref_lum > lum_sm + 0.04)
        if np.any(bad_border):
            shaded = boost_chroma(ref_rgb * 0.62, 1.08)
            s_lum = rgb_luminance(shaded)
            desired = np.minimum(ref_lum * 0.90, 0.15)
            need = s_lum < desired
            if np.any(need):
                boost = np.minimum(desired / np.maximum(s_lum, 0.03), 2.8)
                shaded = np.where(
                    need[:, :, None],
                    np.clip(shaded * boost[:, :, None], 0.0, 255.0),
                    shaded,
                )
            rgb_sm[bad_border] = rgb_sm[bad_border] * 0.18 + shaded[bad_border] * 0.82

        # Final monotonic shadow-toe polish on border & dark rim tones (never inverts dark hulls!)
        rgb_sm = apply_monotonic_shadow_toe(rgb_sm, vis & (~cv2.erode(eroded.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)))

        # Subtle interior-only micro-detail unsharp mask (AoE2:DE crispness, zero outline!)
        if np.any(eroded):
            rgb_tmp = np.clip(np.round(rgb_sm), 0, 255).astype(np.uint8)
            blur = np.array(
                Image.fromarray(rgb_tmp, mode="RGB").filter(ImageFilter.GaussianBlur(radius=0.75)),
                dtype=np.float32,
            )
            sharp = np.clip(rgb_sm + 0.14 * (rgb_sm - blur), 0.0, 255.0)
            rgb_sm[eroded] = sharp[eroded]

    # Stage 4: Rich 64-96 color adaptive FASTOCTREE quantization
    n_colors = pick_palette_size(tw, th)
    rgb_u8 = np.clip(np.round(rgb_sm), 0, 255).astype(np.uint8)
    rgb_q = quantize_option_a(rgb_u8, vis, n_colors=n_colors)

    # Center into exact original canvas (tw x th) with strictly zeroed transparent RGB
    canvas = np.zeros((th, tw, 4), dtype=np.uint8)
    ox = (tw - nw) // 2
    oy = (th - nh) // 2
    canvas[oy : oy + nh, ox : ox + nw, :3] = rgb_q
    canvas[oy : oy + nh, ox : ox + nw, 3] = np.clip(np.round(out_a), 0, 255).astype(np.uint8)
    canvas[canvas[:, :, 3] == 0, :3] = 0
    return Image.fromarray(canvas, mode="RGBA")


def upgrade_without_hd_master(sprite_path: Path) -> Image.Image:
    """
    Fallback harmonizer for any non-building sprite without an HD master:
    Softens harsh pure-black outer 1px outline pixels by blending 55% toward
    their nearest opaque interior pixel color darkened to 0.55x value (natural
    ambient occlusion instead of pure #000 marker ink), preserving crisp
    silhouette readability over sunlit grass & turquoise water.
    """
    im = Image.open(sprite_path).convert("RGBA")
    arr = np.array(im, dtype=np.float32)
    vis = arr[:, :, 3] > 0
    if not np.any(vis):
        return im

    rgb = arr[:, :, :3].copy()
    eroded = cv2.erode(vis.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    border = vis & (~eroded)
    lum = rgb_luminance(rgb)
    harsh_black = border & (lum < 0.145)

    if np.any(harsh_black) and np.any(eroded):
        inner_rgb, reached = diffuse_rgb_from_mask(rgb, eroded, harsh_black, iters=6)
        ao_col = boost_chroma(inner_rgb * 0.55, 1.08)
        ao_lum = rgb_luminance(ao_col)
        in_lum = rgb_luminance(inner_rgb)
        desired = np.minimum(in_lum * 0.90, 0.145)
        need = ao_lum < desired
        if np.any(need):
            boost = np.minimum(desired / np.maximum(ao_lum, 0.03), 2.5)
            ao_col = np.where(
                need[:, :, None],
                np.clip(ao_col * boost[:, :, None], 0.0, 255.0),
                ao_col,
            )
        upd = harsh_black & reached
        rgb[upd] = rgb[upd] * 0.45 + ao_col[upd] * 0.55

    rgb = apply_monotonic_shadow_toe(rgb, border)
    tw, th = im.size
    rgb_u8 = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    rgb_q = quantize_option_a(rgb_u8, vis, n_colors=pick_palette_size(tw, th))

    out = np.zeros((th, tw, 4), dtype=np.uint8)
    out[:, :, :3] = rgb_q
    out[:, :, 3] = arr[:, :, 3].astype(np.uint8)
    out[out[:, :, 3] == 0, :3] = 0
    return Image.fromarray(out, mode="RGBA")


def inspect_sprite_metrics(im: Image.Image) -> Dict[str, float]:
    """Compute QA metrics: unique colors, border dark-pixel %, transparent RGB max."""
    arr = np.array(im.convert("RGBA"), dtype=np.uint8)
    vis = arr[:, :, 3] > 0
    trans = ~vis
    trans_rgb_max = int(arr[trans, :3].max()) if np.any(trans) else 0
    uniq_colors = len(np.unique(arr[vis, :3].reshape(-1, 3), axis=0)) if np.any(vis) else 0

    eroded = cv2.erode(vis.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    border = vis & (~eroded)
    if np.any(border):
        b_lum = rgb_luminance(arr[border, :3].astype(np.float32))
        pct_pure_black = float((b_lum < 0.07).mean() * 100.0)
        pct_sub_14 = float((b_lum < 0.14).mean() * 100.0)
        med_border_lum = float(np.median(b_lum))
    else:
        pct_pure_black = 0.0
        pct_sub_14 = 0.0
        med_border_lum = 0.0

    return {
        "colors": uniq_colors,
        "trans_rgb_max": trans_rgb_max,
        "border_lt_07": pct_pure_black,
        "border_lt_14": pct_sub_14,
        "med_border_lum": med_border_lum,
    }


def list_target_sprites() -> List[Path]:
    """Return all non-building sprites in assets/sprites/*.webp (excludes bld_*)."""
    return sorted(
        p for p in SPRITES_DIR.glob("*.webp") if not p.stem.startswith("bld_")
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upgrade all non-building Starfire sprites to Option-A AoE2:DE fidelity."
    )
    parser.add_argument("--dry-run", action="store_true", help="Compute stats without overwriting files.")
    parser.add_argument("--only", nargs="*", help="Optional subset of sprite stems to process.")
    args = parser.parse_args()

    targets = list_target_sprites()
    if args.only:
        want = set(args.only)
        targets = [p for p in targets if p.stem in want]

    if not targets:
        print("No target sprites found!", file=sys.stderr)
        return 1

    hd_count = 0
    fallback_count = 0
    total_before_blk = []
    total_after_blk = []
    total_colors = []

    for sp_path in targets:
        name = sp_path.stem
        orig_im = Image.open(sp_path).convert("RGBA")
        orig_wh = orig_im.size
        before_m = inspect_sprite_metrics(orig_im)

        hd_path = HD_DIR / f"{name}.webp"
        if hd_path.is_file():
            upgraded = upgrade_from_hd_master(name, hd_path, orig_wh)
            hd_count += 1
            mode_tag = "HD"
        else:
            upgraded = upgrade_without_hd_master(sp_path)
            fallback_count += 1
            mode_tag = "FB"

        # Strict assertions before write
        assert upgraded.size == orig_wh, f"Dimension mismatch for {name}: {upgraded.size} != {orig_wh}"
        after_m = inspect_sprite_metrics(upgraded)
        assert after_m["trans_rgb_max"] == 0, f"Non-zero transparent RGB in {name}!"

        total_before_blk.append(before_m["border_lt_07"])
        total_after_blk.append(after_m["border_lt_07"])
        total_colors.append(after_m["colors"])

        if not args.dry_run:
            upgraded.save(
                sp_path,
                format="WEBP",
                lossless=True,
                exact=True,
                quality=100,
                method=6,
            )

        print(
            f"  [{mode_tag}] {name:24s} {orig_wh[0]:2d}x{orig_wh[1]:<2d}  "
            f"colors:{before_m['colors']:2d}->{after_m['colors']:2d}  "
            f"rim<0.07:{before_m['border_lt_07']:5.1f}%->{after_m['border_lt_07']:4.1f}%  "
            f"med_rim_lum:{before_m['med_border_lum']:.2f}->{after_m['med_border_lum']:.2f}"
        )

    print(
        f"\nUpgraded {len(targets)} non-building sprites "
        f"({hd_count} from HD masters, {fallback_count} fallback) | "
        f"avg pure-black rim: {np.mean(total_before_blk):.1f}% -> {np.mean(total_after_blk):.1f}% | "
        f"avg colors: {np.mean(total_colors):.1f}"
    )
    if args.dry_run:
        print("(Dry-run mode: no files modified.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
