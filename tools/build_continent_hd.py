#!/usr/bin/env python3
"""Build Starfire Phase 2 True-Color HD 1280x720 L1 Continent / Deep-Sea Basin Maps.

Produces 1:1 geographically locked Crusader Kings III (CK3) style 3D relief L1 world maps:
  - assets/hd_masters/world_continent_land.webp   (full-res lossless exact=True HD master)
  - assets/hd_masters/world_continent_ocean.webp  (full-res lossless exact=True HD master)
  - assets/maps/world_continent_land.webp         (1280x720 true-color HD WebP, q=93, m=6)
  - assets/maps/world_continent_ocean.webp        (1280x720 true-color HD WebP, q=93, m=6)

Pipeline:
  1. Optionally import newly generated full-resolution HD masters and save lossless
     exact=True WebP copies into assets/hd_masters/ (applying silky cool-channel
     aquatic purity clamping on Ocean only if any pixel deviates from pure aquatic).
  2. Resize full-resolution masters cleanly (Lanczos) to exact 1280x720 full-bleed.
  3. Enforce strict 100% aquatic purity on Ocean (warm_pct == 0.0000%, grass_pct == 0.0000%,
     red_bias_pct == 0.0000%) with silky hue-preserving clamping that leaves already-pure
     pixels 100% untouched.
  4. Export 24-bit true-color HD WebP (quality=93, method=6; auto-stepping quality /
     safety margin on Ocean if WebP YUV subsampling ever introduces warm drift) and
     verify dimensions, color richness, aquatic purity, and alignment on the RELOADED files.
  5. Generate a 2x2 alignment QA sheet overlaying assets/maps/world_continent_regions.json
     (4 nations, capitals, ports, roads, sea routes, and eastern ocean zone) onto both
     reloaded 1280x720 maps.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
REGIONS_PATH = MAPS_DIR / "world_continent_regions.json"

DEFAULT_QA_OUT = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "953f7772-6f96-4acf-81b6-9ac082d401ec/scratch/phase2_qa/l1_alignment_qa.png"
)

TARGET_W, TARGET_H = 1280, 720
WEBP_QUALITY = 93
WEBP_FALLBACK_QUALITY = 96
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 50000


def count_unique_colors(rgb: np.ndarray) -> int:
    """Count exact unique 24-bit RGB colors in an HxWx3 uint8 array."""
    packed = (
        (rgb[:, :, 0].astype(np.uint32) << 16)
        | (rgb[:, :, 1].astype(np.uint32) << 8)
        | rgb[:, :, 2].astype(np.uint32)
    )
    return int(np.unique(packed).size)


def compute_aquatic_purity(rgb: np.ndarray) -> Dict[str, float]:
    """Verify strict 100% aquatic color purity on Ocean L1 map."""
    arr = rgb.astype(np.float32) / 255.0
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    diff = mx - mn
    sat = np.where(mx > 1e-6, diff / mx, 0.0)

    hue = np.zeros_like(mx)
    m_r = (mx == r) & (diff > 1e-6)
    m_g = (mx == g) & (diff > 1e-6)
    m_b = (mx == b) & (diff > 1e-6)
    hue[m_r] = (60.0 * ((g[m_r] - b[m_r]) / diff[m_r])) % 360.0
    hue[m_g] = (60.0 * ((b[m_g] - r[m_g]) / diff[m_g]) + 120.0) % 360.0
    hue[m_b] = (60.0 * ((r[m_b] - g[m_b]) / diff[m_b]) + 240.0) % 360.0

    # Warm red/orange/yellow/brown/tan/pink/magenta pixels
    warm = ((hue < 70.0) | (hue > 310.0)) & (sat > 0.12) & (mx > 0.12)
    # Terrestrial warm yellow-green grass
    grass = (hue >= 70.0) & (hue < 115.0) & (sat > 0.18) & (mx > 0.12)
    # Red exceeding blue noticeably
    red_bias = (r - b) > (8.0 / 255.0)

    return {
        "warm_pct": float(warm.mean() * 100.0),
        "grass_pct": float(grass.mean() * 100.0),
        "red_bias_pct": float(red_bias.mean() * 100.0),
        "max_r_minus_b": float((r - b).max()),
    }


def is_aquatic_pure(purity: Dict[str, float]) -> bool:
    """Return True iff Ocean map has 0.0000% warm, grass, and red-bias pixels."""
    return (
        purity["warm_pct"] == 0.0
        and purity["grass_pct"] == 0.0
        and purity["red_bias_pct"] == 0.0
    )


def enforce_aquatic_purity(
    img: Image.Image, min_b_minus_r: float = 0.0
) -> Tuple[Image.Image, int]:
    """Silky hue-preserving cool-channel clamp for Ocean HD maps.

    Leaves already-pure aquatic pixels completely untouched (0-pixel no-op when clean)
    and smoothly shifts any stray warm/yellow-green/red-biased pixel into cool
    oceanic turquoise / pearl-slate without damaging texture richness.
    """
    src = np.asarray(img.convert("RGB"), dtype=np.uint8)
    arr = src.astype(np.float32) / 255.0
    r = arr[:, :, 0].copy()
    g = arr[:, :, 1].copy()
    b = arr[:, :, 2].copy()

    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    diff = mx - mn
    sat = np.where(mx > 1e-6, diff / mx, 0.0)

    hue = np.zeros_like(mx)
    m_r = (mx == r) & (diff > 1e-6)
    m_g = (mx == g) & (diff > 1e-6)
    m_b = (mx == b) & (diff > 1e-6)
    hue[m_r] = (60.0 * ((g[m_r] - b[m_r]) / diff[m_r])) % 360.0
    hue[m_g] = (60.0 * ((b[m_g] - r[m_g]) / diff[m_g]) + 120.0) % 360.0
    hue[m_b] = (60.0 * ((r[m_b] - g[m_b]) / diff[m_b]) + 240.0) % 360.0

    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Cool any warm red/orange/yellow/beige/magenta pixels into oceanic pearl-slate
    warm_mask = ((hue < 72.0) | (hue > 308.0)) & (sat > 0.10) & (mx > 0.10)
    if np.any(warm_mask):
        w_lum = lum[warm_mask]
        cool_r = np.clip(w_lum * 0.86, 0.0, 1.0)
        cool_g = np.clip(w_lum * 0.99, 0.0, 1.0)
        cool_b = np.clip(w_lum * 1.08, 0.0, 1.0)
        blend = np.clip((sat[warm_mask] - 0.08) / 0.12, 0.5, 1.0)
        r[warm_mask] = r[warm_mask] * (1.0 - blend) + cool_r * blend
        g[warm_mask] = g[warm_mask] * (1.0 - blend) + cool_g * blend
        b[warm_mask] = b[warm_mask] * (1.0 - blend) + cool_b * blend

    # 2. Shift any terrestrial yellow-green grass into cool oceanic turquoise
    grass_mask = (hue >= 68.0) & (hue < 118.0) & (sat > 0.16) & (mx > 0.10)
    if np.any(grass_mask):
        gg = g[grass_mask]
        r[grass_mask] = np.minimum(r[grass_mask], gg * 0.72)
        b[grass_mask] = np.maximum(b[grass_mask], gg * 0.94)

    # 3. Clamp R <= max(G, B) and R <= B - min_b_minus_r while conserving luminance
    r_cap = np.minimum(np.maximum(g, b), np.maximum(0.0, b - min_b_minus_r))
    excess = np.maximum(0.0, r - r_cap)
    if np.any(excess > 0.0):
        r = r - excess
        b = np.clip(b + excess * 0.65, 0.0, 1.0)
        g = np.clip(g + excess * 0.35, 0.0, 1.0)
        r = np.minimum(
            r, np.minimum(np.maximum(g, b), np.maximum(0.0, b - min_b_minus_r))
        )

    out = np.stack([r, g, b], axis=2)
    out_u8 = np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)
    modified = int(np.any(out_u8 != src, axis=2).sum())
    if modified == 0:
        return img.convert("RGB"), 0
    return Image.fromarray(out_u8, mode="RGB"), modified


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify bit-exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=WEBP_METHOD)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless exact=True WebP round-trip mismatch: {path}")
    return path.stat().st_size


def save_hd_webp(
    img: Image.Image,
    path: Path,
    quality: int = WEBP_QUALITY,
    method: int = WEBP_METHOD,
    lossless: bool = False,
) -> Tuple[int, Image.Image]:
    """Save full-color 1280x720 HD WebP and return (size_bytes, reloaded_rgb)."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    if lossless:
        rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=method)
    else:
        rgb.save(path, "WEBP", lossless=False, quality=quality, method=method)
    reloaded = Image.open(path).convert("RGB")
    if reloaded.size != rgb.size:
        raise AssertionError(
            f"Reloaded WebP size mismatch for {path}: {reloaded.size} != {rgb.size}"
        )
    return path.stat().st_size, reloaded


def save_ocean_hd_webp_verified(
    img: Image.Image, path: Path, quality: int = WEBP_QUALITY, method: int = WEBP_METHOD
) -> Tuple[int, Image.Image, Dict[str, float], str]:
    """Save Ocean HD WebP and verify 0.0000% warm/grass/red-bias on RELOADED pixels."""
    attempts = [
        (f"q={quality}, method={method}", img, quality, False),
        (f"q={WEBP_FALLBACK_QUALITY}, method={method}", img, WEBP_FALLBACK_QUALITY, False),
    ]
    for label, candidate, q, lossless in attempts:
        sz, reloaded = save_hd_webp(candidate, path, quality=q, method=method, lossless=lossless)
        pur = compute_aquatic_purity(np.asarray(reloaded))
        if is_aquatic_pure(pur):
            return sz, reloaded, pur, label

    # Safety margin R <= B - 2/255 before lossy YUV WebP encoding
    margined, _ = enforce_aquatic_purity(img, min_b_minus_r=2.0 / 255.0)
    sz, reloaded = save_hd_webp(
        margined, path, quality=WEBP_FALLBACK_QUALITY, method=method, lossless=False
    )
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if is_aquatic_pure(pur):
        return sz, reloaded, pur, f"q={WEBP_FALLBACK_QUALITY}, method={method}, R<=B-2"

    # Final fallback: lossless exact=True WebP
    sz, reloaded = save_hd_webp(img, path, quality=100, method=method, lossless=True)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if not is_aquatic_pure(pur):
        raise AssertionError(
            f"Reloaded Ocean WebP failed aquatic purity even lossless: {path} -> {pur}"
        )
    return sz, reloaded, pur, "lossless exact=True"


def resize_to_target(img: Image.Image, width: int = TARGET_W, height: int = TARGET_H) -> Image.Image:
    """Resize full-bleed HD master cleanly to exact 1280x720 using Lanczos resampling.

    If aspect ratio differs by >2%, center-crops gently to match target aspect first;
    for standard 1376x768 full-bleed generation masters (<0.8% aspect delta), direct
    Lanczos resize preserves exact 1:1 edge-to-edge coordinate lock with regions JSON.
    """
    rgb = img.convert("RGB")
    if rgb.size == (width, height):
        return rgb
    src_ar = rgb.width / rgb.height
    dst_ar = width / height
    if abs(src_ar - dst_ar) / dst_ar > 0.02:
        if src_ar > dst_ar:
            crop_w = round(rgb.height * dst_ar)
            x0 = (rgb.width - crop_w) // 2
            rgb = rgb.crop((x0, 0, x0 + crop_w, rgb.height))
        else:
            crop_h = round(rgb.width / dst_ar)
            y0 = (rgb.height - crop_h) // 2
            rgb = rgb.crop((0, y0, rgb.width, y0 + crop_h))
    return rgb.resize((width, height), Image.Resampling.LANCZOS)


def measure_twin_alignment(
    land_img: Image.Image, ocean_img: Image.Image, max_shift: int = 4
) -> Tuple[float, int, int, float]:
    """Compute structural edge correlation and optimal (dx, dy) shift between Land and Ocean."""
    a = np.asarray(land_img.convert("L"), dtype=np.float32)
    b = np.asarray(ocean_img.convert("L"), dtype=np.float32)
    ga = np.hypot(np.diff(a, axis=1)[:-1, :], np.diff(a, axis=0)[:, :-1])
    gb = np.hypot(np.diff(b, axis=1)[:-1, :], np.diff(b, axis=0)[:, :-1])
    h, w = ga.shape
    sa = ga[max_shift : h - max_shift, max_shift : w - max_shift]
    c0 = float(np.corrcoef(sa.ravel(), gb[max_shift : h - max_shift, max_shift : w - max_shift].ravel())[0, 1])
    best_c, best_dx, best_dy = c0, 0, 0
    for dy in range(-max_shift, max_shift + 1):
        for dx in range(-max_shift, max_shift + 1):
            sb = gb[max_shift + dy : h - max_shift + dy, max_shift + dx : w - max_shift + dx]
            c = float(np.corrcoef(sa.ravel(), sb.ravel())[0, 1])
            if c > best_c:
                best_c, best_dx, best_dy = c, dx, dy
    return c0, best_dx, best_dy, best_c


def audit_landmarks(
    land_img: Image.Image, ocean_img: Image.Image, regions: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Sample RGB terrain colors around every nation capital, port, and ocean center."""
    la = np.asarray(land_img, dtype=np.float32)
    oa = np.asarray(ocean_img, dtype=np.float32)
    rows: List[Dict[str, Any]] = []

    def sample(arr: np.ndarray, x: int, y: int, r: int = 4) -> Tuple[float, float, float]:
        patch = arr[max(0, y - r) : min(arr.shape[0], y + r + 1), max(0, x - r) : min(arr.shape[1], x + r + 1)]
        m = patch.mean(axis=(0, 1))
        return (float(m[0]), float(m[1]), float(m[2]))

    for n in regions["nations"]:
        cx, cy = n["capital"]
        px, py = n["port"]
        l_cap = sample(la, cx, cy)
        o_cap = sample(oa, cx, cy)
        l_port = sample(la, px, py)
        o_port = sample(oa, px, py)
        # On Land, habitable ground is warm/green (not deep blue ocean: B <= R + 15)
        cap_on_land = not (l_cap[2] > l_cap[0] + 20 and l_cap[2] > 105)
        rows.append(
            {
                "id": n["id"],
                "capital": (cx, cy),
                "port": (px, py),
                "land_cap_rgb": l_cap,
                "ocean_cap_rgb": o_cap,
                "land_port_rgb": l_port,
                "ocean_port_rgb": o_port,
                "cap_on_land": cap_on_land,
            }
        )
    ocx, ocy = regions["ocean"]["center"]
    l_oc = sample(la, ocx, ocy)
    o_oc = sample(oa, ocx, ocy)
    rows.append(
        {
            "id": "ocean",
            "capital": (ocx, ocy),
            "port": None,
            "land_cap_rgb": l_oc,
            "ocean_cap_rgb": o_oc,
            "cap_on_ocean": bool(l_oc[2] > l_oc[0] + 35 and o_oc[2] > o_oc[0] + 35),
        }
    )
    return rows


def _load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _hex_to_rgba(hex_color: str, alpha: int) -> Tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def render_region_overlay(
    base_img: Image.Image, regions: Dict[str, Any], is_ocean: bool
) -> Image.Image:
    """Overlay nation polygons, ocean zone, roads, sea routes, capitals, and ports."""
    out = base_img.convert("RGBA")
    overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    font_sm = _load_font(15)

    # 1. Ocean zone polygon
    oc = regions["ocean"]
    oc_pts = [tuple(p) for p in oc["poly"]]
    oc_stroke = (90, 220, 255, 225) if not is_ocean else (160, 245, 255, 225)
    draw.polygon(oc_pts, fill=(20, 120, 230, 32), outline=None)
    draw.line(oc_pts + [oc_pts[0]], fill=oc_stroke, width=2)

    # 2. Nation polygons
    nation_strokes = {
        "player": (120, 255, 140, 235),
        "neighbor_0": (255, 200, 95, 235),
        "neighbor_1": (255, 120, 105, 235),
        "neighbor_2": (135, 195, 255, 235),
    }
    for n in regions["nations"]:
        pts = [tuple(p) for p in n["poly"]]
        fill_hex = n["oceanColor"] if is_ocean else n["color"]
        draw.polygon(pts, fill=_hex_to_rgba(fill_hex, 34), outline=None)
        stroke = nation_strokes.get(n["id"], (255, 230, 100, 235))
        draw.line(pts + [pts[0]], fill=stroke, width=3)

    # 3. Roads & Sea Routes
    for road in regions.get("roads", []):
        pts = [tuple(p) for p in road["points"]]
        draw.line(pts, fill=(255, 235, 130, 205), width=2)
    for route in regions.get("seaRoutes", []):
        pts = [tuple(p) for p in route["points"]]
        draw.line(pts, fill=(110, 248, 255, 210), width=2)

    # 4. Ocean waypoints & center
    for wx, wy in oc.get("waypoints", []):
        draw.ellipse(
            (wx - 4, wy - 4, wx + 4, wy + 4),
            fill=(80, 230, 255, 210),
            outline=(10, 25, 40, 230),
            width=1,
        )
    ocx, ocy = oc["center"]
    draw.ellipse(
        (ocx - 8, ocy - 8, ocx + 8, ocy + 8),
        fill=(40, 180, 255, 230),
        outline=(255, 255, 255, 255),
        width=2,
    )
    draw.text(
        (ocx + 12, ocy - 10),
        f"OCEAN ({ocx},{ocy})",
        fill=(220, 250, 255, 255),
        font=font_sm,
        stroke_width=2,
        stroke_fill=(0, 0, 0, 220),
    )

    # 5. Capitals & Ports
    for n in regions["nations"]:
        cx, cy = n["capital"]
        px, py = n["port"]
        # Capital marker (red circle + white ring)
        draw.ellipse(
            (cx - 10, cy - 10, cx + 10, cy + 10),
            fill=(245, 58, 58, 240),
            outline=(255, 255, 255, 255),
            width=3,
        )
        draw.text(
            (cx + 13, cy - 11),
            f"{n['id']} ({cx},{cy})",
            fill=(255, 255, 255, 255),
            font=font_sm,
            stroke_width=2,
            stroke_fill=(0, 0, 0, 235),
        )
        # Port marker (cyan diamond/square)
        draw.rectangle(
            (px - 7, py - 7, px + 7, py + 7),
            fill=(45, 235, 255, 245),
            outline=(0, 0, 0, 255),
            width=2,
        )
        draw.text(
            (px + 10, py - 9),
            f"P({px},{py})",
            fill=(170, 250, 255, 255),
            font=font_sm,
            stroke_width=2,
            stroke_fill=(0, 0, 0, 235),
        )

    return Image.alpha_composite(out, overlay).convert("RGB")


def build_alignment_qa_sheet(
    land_img: Image.Image,
    ocean_img: Image.Image,
    regions: Dict[str, Any],
    stats: Dict[str, Any],
    out_path: Path,
) -> None:
    """Build a 2x2 full-resolution alignment QA sheet (2560x1520 with title headers)."""
    header_h = 40
    pw, ph = TARGET_W, TARGET_H
    sheet = Image.new("RGB", (pw * 2, (ph + header_h) * 2), (14, 18, 24))
    draw = ImageDraw.Draw(sheet)
    font = _load_font(19)

    land_ov = render_region_overlay(land_img, regions, is_ocean=False)
    ocean_ov = render_region_overlay(ocean_img, regions, is_ocean=True)

    op = stats["ocean_purity"]
    panels = [
        (
            0,
            0,
            land_img,
            f"1. LAND L1 HD CLEAN (1280x720 | {stats['land_colors']:,} colors | {stats['land_bytes'] // 1024} KB WebP)",
            (38, 32, 20),
            (255, 235, 185),
        ),
        (
            pw,
            0,
            land_ov,
            f"2. LAND L1 + world_continent_regions.json OVERLAY (4 Nations, Capitals [Red], Ports [Cyan], Ocean)",
            (38, 32, 20),
            (255, 235, 185),
        ),
        (
            0,
            ph + header_h,
            ocean_img,
            f"3. OCEAN L1 HD CLEAN (1280x720 | {stats['ocean_colors']:,} colors | warm={op['warm_pct']:.4f}% redBias={op['red_bias_pct']:.4f}% maxR-B={op['max_r_minus_b']:+.3f})",
            (10, 28, 44),
            (165, 242, 255),
        ),
        (
            pw,
            ph + header_h,
            ocean_ov,
            f"4. OCEAN L1 + world_continent_regions.json OVERLAY (Land<->Ocean edge corr={stats['twin_corr']:.4f}, shift=({stats['twin_dx']},{stats['twin_dy']}))",
            (10, 28, 44),
            (165, 242, 255),
        ),
    ]

    for x, y, panel, title, bg, fg in panels:
        draw.rectangle((x, y, x + pw - 1, y + header_h - 1), fill=bg)
        draw.text((x + 16, y + 9), title, fill=fg, font=font)
        sheet.paste(panel, (x, y + header_h))

    # Subtle 2px divider lines between quadrants
    draw.line([(pw, 0), (pw, sheet.height)], fill=(80, 95, 115), width=2)
    draw.line([(0, ph + header_h), (sheet.width, ph + header_h)], fill=(80, 95, 115), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG", optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Starfire Phase 2 HD 1280x720 L1 Continent & Deep-Sea Basin maps."
    )
    parser.add_argument(
        "--land-src",
        type=Path,
        default=None,
        help="Optional raw generated Land HD master to import into assets/hd_masters/world_continent_land.webp",
    )
    parser.add_argument(
        "--ocean-src",
        type=Path,
        default=None,
        help="Optional raw generated Ocean HD master to import into assets/hd_masters/world_continent_ocean.webp",
    )
    parser.add_argument(
        "--qa-out",
        type=Path,
        default=DEFAULT_QA_OUT,
        help="Output path for the 2x2 alignment QA PNG sheet.",
    )
    parser.add_argument("--quality", type=int, default=WEBP_QUALITY, help="Runtime HD WebP quality (default: 93)")
    parser.add_argument("--method", type=int, default=WEBP_METHOD, help="WebP encoder method (default: 6)")
    args = parser.parse_args()

    land_master_path = HD_MASTERS_DIR / "world_continent_land.webp"
    ocean_master_path = HD_MASTERS_DIR / "world_continent_ocean.webp"
    land_map_path = MAPS_DIR / "world_continent_land.webp"
    ocean_map_path = MAPS_DIR / "world_continent_ocean.webp"

    print("=== Starfire Phase 2 L1 Continent HD Builder ===")

    # Step 1: Import or load full-res HD masters
    if args.land_src is not None:
        if not args.land_src.exists():
            raise FileNotFoundError(f"Land source not found: {args.land_src}")
        land_master = Image.open(args.land_src).convert("RGB")
        sz_lm = save_lossless_webp(land_master, land_master_path)
        print(
            f"[HD Master Saved] {land_master_path.relative_to(REPO_ROOT)} "
            f"{land_master.size[0]}x{land_master.size[1]}  {sz_lm:,} bytes (lossless exact=True)"
        )
    else:
        land_master = Image.open(land_master_path).convert("RGB")
        sz_lm = land_master_path.stat().st_size
        print(
            f"[HD Master Loaded] {land_master_path.relative_to(REPO_ROOT)} "
            f"{land_master.size[0]}x{land_master.size[1]}  {sz_lm:,} bytes"
        )

    if args.ocean_src is not None:
        if not args.ocean_src.exists():
            raise FileNotFoundError(f"Ocean source not found: {args.ocean_src}")
        ocean_raw = Image.open(args.ocean_src).convert("RGB")
        raw_pur = compute_aquatic_purity(np.asarray(ocean_raw))
        ocean_master, clamped_master_px = enforce_aquatic_purity(ocean_raw)
        sz_om = save_lossless_webp(ocean_master, ocean_master_path)
        master_pur = compute_aquatic_purity(np.asarray(ocean_master))
        print(
            f"[HD Master Saved] {ocean_master_path.relative_to(REPO_ROOT)} "
            f"{ocean_master.size[0]}x{ocean_master.size[1]}  {sz_om:,} bytes (lossless exact=True) | "
            f"raw warm={raw_pur['warm_pct']:.4f}% clamped_px={clamped_master_px} -> "
            f"warm={master_pur['warm_pct']:.4f}% grass={master_pur['grass_pct']:.4f}% redBias={master_pur['red_bias_pct']:.4f}%"
        )
    else:
        ocean_master = Image.open(ocean_master_path).convert("RGB")
        sz_om = ocean_master_path.stat().st_size
        print(
            f"[HD Master Loaded] {ocean_master_path.relative_to(REPO_ROOT)} "
            f"{ocean_master.size[0]}x{ocean_master.size[1]}  {sz_om:,} bytes"
        )

    # Step 2: Lanczos resize cleanly to 1280x720
    land_1280 = resize_to_target(land_master, TARGET_W, TARGET_H)
    ocean_1280_raw = resize_to_target(ocean_master, TARGET_W, TARGET_H)

    # Step 3: Strict aquatic purity clamp on 1280x720 Ocean
    ocean_1280, clamped_1280_px = enforce_aquatic_purity(ocean_1280_raw)
    pre_enc_pur = compute_aquatic_purity(np.asarray(ocean_1280))
    if not is_aquatic_pure(pre_enc_pur):
        raise AssertionError(f"Pre-encode Ocean failed aquatic purity: {pre_enc_pur}")

    # Step 4: Save true-color HD WebP & audit RELOADED assets
    land_bytes, land_reloaded = save_hd_webp(
        land_1280, land_map_path, quality=args.quality, method=args.method, lossless=False
    )
    ocean_bytes, ocean_reloaded, ocean_purity, ocean_enc_label = save_ocean_hd_webp_verified(
        ocean_1280, ocean_map_path, quality=args.quality, method=args.method
    )

    land_colors = count_unique_colors(np.asarray(land_reloaded))
    ocean_colors = count_unique_colors(np.asarray(ocean_reloaded))
    assert land_reloaded.size == (TARGET_W, TARGET_H), f"Unexpected land size: {land_reloaded.size}"
    assert ocean_reloaded.size == (TARGET_W, TARGET_H), f"Unexpected ocean size: {ocean_reloaded.size}"
    assert land_colors >= MIN_HD_UNIQUE_COLORS, f"Land color count too low: {land_colors}"
    assert ocean_colors >= MIN_HD_UNIQUE_COLORS, f"Ocean color count too low: {ocean_colors}"
    assert is_aquatic_pure(ocean_purity), f"Ocean reloaded WebP failed purity: {ocean_purity}"

    twin_corr, twin_dx, twin_dy, twin_best_c = measure_twin_alignment(land_reloaded, ocean_reloaded)

    print(
        f"[Runtime HD WebP] {land_map_path.relative_to(REPO_ROOT)}  "
        f"{land_reloaded.size[0]}x{land_reloaded.size[1]}  {land_bytes:,} bytes  "
        f"{land_colors:,} unique colors  (q={args.quality}, m={args.method})"
    )
    print(
        f"[Runtime HD WebP] {ocean_map_path.relative_to(REPO_ROOT)}  "
        f"{ocean_reloaded.size[0]}x{ocean_reloaded.size[1]}  {ocean_bytes:,} bytes  "
        f"{ocean_colors:,} unique colors  ({ocean_enc_label}, clamped_px={clamped_1280_px})"
    )
    print(
        f"[Ocean Purity RELOADED] warm={ocean_purity['warm_pct']:.4f}%  "
        f"grass={ocean_purity['grass_pct']:.4f}%  red_bias={ocean_purity['red_bias_pct']:.4f}%  "
        f"max(R-B)={ocean_purity['max_r_minus_b']:+.4f}"
    )
    print(
        f"[Land<->Ocean Alignment] zero-shift edge_corr={twin_corr:.4f}  "
        f"best_corr={twin_best_c:.4f} at (dx={twin_dx}, dy={twin_dy})"
    )

    # Step 5: Landmark verification & 2x2 QA Sheet
    regions = json.loads(REGIONS_PATH.read_text(encoding="utf-8"))
    landmarks = audit_landmarks(land_reloaded, ocean_reloaded, regions)
    print("\n[Landmark Alignment Audit]")
    for row in landmarks:
        if row["id"] == "ocean":
            print(
                f"  ocean      center {row['capital']} | "
                f"Land RGB=({row['land_cap_rgb'][0]:5.1f},{row['land_cap_rgb'][1]:5.1f},{row['land_cap_rgb'][2]:5.1f}) | "
                f"Ocean RGB=({row['ocean_cap_rgb'][0]:5.1f},{row['ocean_cap_rgb'][1]:5.1f},{row['ocean_cap_rgb'][2]:5.1f}) | "
                f"deep_sea={row['cap_on_ocean']}"
            )
            assert row["cap_on_ocean"], f"Ocean center is not deep sea: {row}"
        else:
            print(
                f"  {row['id']:10s} cap={str(row['capital']):10s} port={str(row['port']):10s} | "
                f"LandCap=({row['land_cap_rgb'][0]:5.1f},{row['land_cap_rgb'][1]:5.1f},{row['land_cap_rgb'][2]:5.1f}) "
                f"OceanCap=({row['ocean_cap_rgb'][0]:5.1f},{row['ocean_cap_rgb'][1]:5.1f},{row['ocean_cap_rgb'][2]:5.1f}) | "
                f"habitable={row['cap_on_land']}"
            )
            assert row["cap_on_land"], f"Capital {row['id']} appears submerged in deep ocean: {row}"

    stats = {
        "land_bytes": land_bytes,
        "ocean_bytes": ocean_bytes,
        "land_colors": land_colors,
        "ocean_colors": ocean_colors,
        "ocean_purity": ocean_purity,
        "twin_corr": twin_corr,
        "twin_dx": twin_dx,
        "twin_dy": twin_dy,
    }
    build_alignment_qa_sheet(land_reloaded, ocean_reloaded, regions, stats, args.qa_out)
    print(f"\n[QA Sheet Saved] {args.qa_out}  ({args.qa_out.stat().st_size:,} bytes)")
    print("=== DONE: ALL CHECKS PASSED ===")


if __name__ == "__main__":
    main()
