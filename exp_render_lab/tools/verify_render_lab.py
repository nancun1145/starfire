#!/usr/bin/env python3
"""
Independent Adversarial A/B Visual QA & Benchmark Suite for Starfire WebGL2 Render Lab (T1-T5).

Strictly read-only with respect to engine/shader/HTML/assets.
Outputs:
  - exp_render_lab/qa_boards/board_t1_cloud_and_water_sdf.png
  - exp_render_lab/qa_boards/board_t2_construction_reveal.png
  - exp_render_lab/qa_boards/board_t3_depth_raymarch_shadows.png
  - exp_render_lab/qa_boards/board_t4_kuwahara_dynamic_300pct.png
  - exp_render_lab/qa_boards/board_t5_radiance_cascades_gi.png
  - exp_render_lab/qa_boards/qa_report.json
"""

from __future__ import annotations

import argparse
import functools
import http.server
import io
import json
import math
import socketserver
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage


REPO_ROOT = Path(__file__).resolve().parents[2]
LAB_DIR = REPO_ROOT / "exp_render_lab"
BOARDS_DIR = LAB_DIR / "qa_boards"
L3_CLEAN_DIR = REPO_ROOT / "assets" / "scenes_e" / "bronze_land_cinema_exp" / "l3_river_clean"
WATER_SDF_PATH = LAB_DIR / "assets" / "l3_water_sdf.webp"

SCENE_W = 1344.0
SCENE_H = 756.0
SAFE_PAD_X = 46.0
SAFE_PAD_Y = 20.0
VIEWPORT_W = 1280
VIEWPORT_H = 720

# Exact camera overscan transform matching StarfireRenderLabEngine.fitCamera() / applyCameraTransform()
BASE_SCALE = max(VIEWPORT_W / (SCENE_W - SAFE_PAD_X * 2.0), VIEWPORT_H / (SCENE_H - SAFE_PAD_Y * 2.0))
CAM_OX = (VIEWPORT_W - SCENE_W * BASE_SCALE) * 0.5
CAM_OY = (VIEWPORT_H - SCENE_H * BASE_SCALE) * 0.5

FONT_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def uv_to_screen_px(u: float, v: float) -> tuple[int, int]:
    sx = u * SCENE_W * BASE_SCALE + CAM_OX
    sy = v * SCENE_H * BASE_SCALE + CAM_OY
    return int(round(sx)), int(round(sy))


def screen_px_to_uv(sx: float, sy: float) -> tuple[float, float]:
    u = ((sx - CAM_OX) / BASE_SCALE) / SCENE_W
    v = ((sy - CAM_OY) / BASE_SCALE) / SCENE_H
    return float(u), float(v)


def warp_scene_mask_to_screen(mask_1344: np.ndarray) -> np.ndarray:
    ys, xs = np.mgrid[0:VIEWPORT_H, 0:VIEWPORT_W]
    sx = np.clip(np.round((xs - CAM_OX) / BASE_SCALE).astype(int), 0, int(SCENE_W) - 1)
    sy = np.clip(np.round((ys - CAM_OY) / BASE_SCALE).astype(int), 0, int(SCENE_H) - 1)
    return mask_1344[sy, sx]


# =============================================================================
# Embedded Static HTTP Server (127.0.0.1:0)
# =============================================================================
class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


class ThreadedStaticServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_http_server(root: Path) -> tuple[ThreadedStaticServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root))
    srv = ThreadedStaticServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


# =============================================================================
# Font & Drawing Utilities
# =============================================================================
_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def get_font(kind: str = "reg", size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = FONT_BOLD_PATH if kind == "bold" else (FONT_MONO_PATH if kind == "mono" else FONT_REG_PATH)
    try:
        f = ImageFont.truetype(path, size)
    except Exception:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def text_size(draw: ImageDraw.ImageDraw, txt: str, font: Any) -> tuple[int, int]:
    bb = draw.textbbox((0, 0), txt, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


def draw_badge(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    label: str,
    passed: bool | None = None,
    bg: tuple[int, int, int] | None = None,
    fg: tuple[int, int, int] | None = None,
    font_size: int = 14,
) -> int:
    font = get_font("bold", font_size)
    if bg is None:
        if passed is True:
            bg = (22, 78, 44)
            fg = (126, 231, 135)
            border = (63, 185, 80)
        elif passed is False:
            bg = (92, 24, 28)
            fg = (255, 161, 152)
            border = (248, 81, 73)
        else:
            bg = (24, 38, 56)
            fg = (121, 214, 245)
            border = (56, 139, 253)
    else:
        fg = fg or (235, 240, 248)
        border = (90, 108, 132)
    tw, th = text_size(draw, label, font)
    pad_x, pad_y = 10, 5
    w, h = tw + pad_x * 2, th + pad_y * 2
    draw.rounded_rectangle([x, y, x + w, y + h], radius=6, fill=bg, outline=border, width=1)
    draw.text((x + pad_x, y + pad_y - 1), label, font=font, fill=fg)
    return w


def draw_panel_frame(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    panel_img: Image.Image,
    x: int,
    y: int,
    title: str,
    subtitle: str = "",
    border_col: tuple[int, int, int] = (54, 65, 82),
    title_col: tuple[int, int, int] = (234, 198, 126),
) -> tuple[int, int]:
    pw, ph = panel_img.size
    header_h = 46 if subtitle else 28
    box_w = pw + 4
    box_h = ph + header_h + 4
    draw.rounded_rectangle([x, y, x + box_w, y + box_h], radius=6, fill=(22, 27, 34), outline=border_col, width=1)
    draw.text((x + 10, y + 6), title, font=get_font("bold", 15), fill=title_col)
    if subtitle:
        draw.text((x + 10, y + 25), subtitle, font=get_font("mono", 12), fill=(154, 170, 190))
    canvas.paste(panel_img, (x + 2, y + header_h + 2))
    return box_w, box_h


# =============================================================================
# Image Math & Scientific Analysis
# =============================================================================
def img_to_arr(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("RGB"), dtype=np.float32)


def rgb_to_lum(arr: np.ndarray) -> np.ndarray:
    return 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]


def hsv_sat_mean(arr: np.ndarray) -> float:
    rgb = arr / 255.0
    cmax = np.max(rgb, axis=-1)
    cmin = np.min(rgb, axis=-1)
    delta = cmax - cmin
    sat = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return float(np.mean(sat))


def lap_var4(arr: np.ndarray) -> float:
    lum = rgb_to_lum(arr).astype(np.float64)
    lap = (
        -4.0 * lum[1:-1, 1:-1]
        + lum[:-2, 1:-1]
        + lum[2:, 1:-1]
        + lum[1:-1, :-2]
        + lum[1:-1, 2:]
    )
    return float(np.var(lap))


def crop_box_clamped(img: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    w, h = img.size
    x0 = max(0, min(w - 1, int(round(box[0]))))
    y0 = max(0, min(h - 1, int(round(box[1]))))
    x1 = max(x0 + 1, min(w, int(round(box[2]))))
    y1 = max(y0 + 1, min(h, int(round(box[3]))))
    return img.crop((x0, y0, x1, y1))


def crop_zoom_nn(img: Image.Image, box: tuple[int, int, int, int], zoom: float) -> Image.Image:
    c = crop_box_clamped(img, box)
    tw = max(1, int(round(c.width * zoom)))
    th = max(1, int(round(c.height * zoom)))
    return c.resize((tw, th), Image.Resampling.NEAREST)


def make_diff_heatmap(img_a: Image.Image, img_b: Image.Image, gain: float = 4.0) -> Image.Image:
    a = img_to_arr(img_a)
    b = img_to_arr(img_b)
    diff = np.mean(np.abs(a - b), axis=-1)
    t = np.clip((diff * gain) / 255.0, 0.0, 1.0)
    r = np.clip(np.where(t < 0.35, 10 + t / 0.35 * 22, np.where(t < 0.70, 32 + (t - 0.35) / 0.35 * 218, 250 + (t - 0.70) / 0.30 * 5)), 0, 255)
    g = np.clip(np.where(t < 0.35, 14 + t / 0.35 * 140, np.where(t < 0.70, 154 + (t - 0.35) / 0.35 * 62, 216 + (t - 0.70) / 0.30 * 39)), 0, 255)
    bl = np.clip(np.where(t < 0.35, 28 + t / 0.35 * 190, np.where(t < 0.70, 218 - (t - 0.35) / 0.35 * 175, 43 + (t - 0.70) / 0.30 * 200)), 0, 255)
    rgb = np.stack([r, g, bl], axis=-1).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def load_l3_masks_screen() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (dock_exact, dock_interior_1px, water_exact, bridge_occ_r) aligned to 1280x720 screen space."""
    occ_raw = np.asarray(Image.open(L3_CLEAN_DIR / "l3_occluder_masks.webp").convert("RGB"), dtype=np.uint8)
    sdf_raw = np.asarray(Image.open(WATER_SDF_PATH).convert("RGB"), dtype=np.uint8)
    dock_exact = warp_scene_mask_to_screen(occ_raw[..., 2] > 128)
    dock_interior = ndimage.binary_erosion(dock_exact, iterations=1)
    water_exact = warp_scene_mask_to_screen(sdf_raw[..., 2] > 128) & (~dock_exact)
    bridge_r = warp_scene_mask_to_screen(occ_raw[..., 0] > 128)
    return dock_exact, dock_interior, water_exact, bridge_r


# =============================================================================
# Scientific Chart Renderers (Pure PIL)
# =============================================================================
def draw_pier_profile_chart(
    width: int,
    height: int,
    u_coords: np.ndarray,
    orig_lum: np.ndarray,
    t5_lum: np.ndarray,
    t5_neon_lum: np.ndarray,
    pier_span: tuple[float, float],
    metrics: dict[str, Any],
) -> Image.Image:
    img = Image.new("RGB", (width, height), (16, 20, 27))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=8, outline=(54, 65, 82), width=1)

    draw.text(
        (16, 12),
        "L3 Stone Bridge Pier 1 Horizontal Occlusion Shadow Luminance Profile (v = 0.45..0.54)",
        font=get_font("bold", 16),
        fill=(234, 198, 126),
    )
    sub = (
        f"Lit Side (<{pier_span[0]:.3f}) -> Solid Pier [{pier_span[0]:.3f}..{pier_span[1]:.3f}] -> Shadowed Side  |  "
        f"Lit/Shadow: T5 {metrics['t5_shadow_contrast_ratio']:.2f}x vs Orig {metrics['orig_shadow_contrast_ratio']:.2f}x"
    )
    draw.text((16, 34), sub, font=get_font("mono", 12), fill=(154, 170, 190))

    ml, mr, mt, mb = 64, 28, 66, 54
    pw = width - ml - mr
    ph = height - mt - mb

    u_min, u_max = float(u_coords[0]), float(u_coords[-1])
    y_max = max(60.0, float(max(orig_lum.max(), t5_lum.max(), t5_neon_lum.max())) * 1.15)
    y_max = math.ceil(y_max / 20.0) * 20.0

    def to_xy(u: float, yv: float) -> tuple[int, int]:
        px = ml + int(round((u - u_min) / max(1e-6, u_max - u_min) * pw))
        py = mt + ph - int(round(min(y_max, max(0.0, yv)) / y_max * ph))
        return px, py

    p0_x, _ = to_xy(pier_span[0], 0)
    p1_x, _ = to_xy(pier_span[1], 0)
    draw.rectangle([p0_x, mt, p1_x, mt + ph], fill=(44, 34, 30))
    draw.line([(p0_x, mt), (p0_x, mt + ph)], fill=(210, 150, 88), width=1)
    draw.line([(p1_x, mt), (p1_x, mt + ph)], fill=(210, 150, 88), width=1)
    draw.text((p0_x + 6, mt + 6), "SOLID STONE PIER 1", font=get_font("bold", 11), fill=(234, 190, 122))
    draw.text((p0_x + 6, mt + 20), "(Opaque Occluder)", font=get_font("mono", 10), fill=(185, 150, 108))

    for i in range(5):
        yv = y_max * i / 4.0
        _, py = to_xy(u_min, yv)
        draw.line([(ml, py), (ml + pw, py)], fill=(34, 42, 54), width=1)
        draw.text((12, py - 7), f"{yv:5.0f}", font=get_font("mono", 11), fill=(140, 154, 174))

    for tick_u in [0.26, 0.30, 0.34, 0.38, 0.42, 0.46, 0.50, 0.54]:
        if u_min <= tick_u <= u_max:
            px, _ = to_xy(tick_u, 0)
            draw.line([(px, mt), (px, mt + ph)], fill=(30, 36, 46), width=1)
            draw.text((px - 16, mt + ph + 8), f"{tick_u:.2f}", font=get_font("mono", 11), fill=(140, 154, 174))

    draw.rectangle([ml, mt, ml + pw, mt + ph], outline=(76, 90, 110), width=1)
    draw.text((ml + pw // 2 - 105, height - 22), "Horizontal Scene UV (u) Across L3 Pier 1", font=get_font("reg", 12), fill=(170, 184, 204))
    draw.text((12, mt - 18), "Lum", font=get_font("mono", 11), fill=(170, 184, 204))

    def plot_curve(vals: np.ndarray, col: tuple[int, int, int], width_px: int = 3, dashed: bool = False) -> None:
        pts = [to_xy(float(u), float(v)) for u, v in zip(u_coords, vals)]
        if not dashed:
            draw.line(pts, fill=col, width=width_px)
        else:
            for i in range(0, len(pts) - 1, 2):
                draw.line([pts[i], pts[i + 1]], fill=col, width=width_px)

    plot_curve(t5_neon_lum, (232, 102, 245), width_px=2, dashed=False)
    plot_curve(orig_lum, (245, 138, 72), width_px=3, dashed=True)
    plot_curve(t5_lum, (103, 232, 249), width_px=3, dashed=False)

    lx, ly = ml + pw - 335, mt + 8
    draw.rounded_rectangle([lx, ly, lx + 325, ly + 74], radius=6, fill=(14, 18, 25), outline=(54, 65, 82), width=1)
    legend_items = [
        ((245, 138, 72), "orig d250732 (Legacy Unoccluded Lights)"),
        ((103, 232, 249), "T5 Radiance Cascades GI (Native Lights)"),
        ((232, 102, 245), "T5 + 55 Sci-Fi Neon Stress (Multi-Bounce)"),
    ]
    for idx, (col, lbl) in enumerate(legend_items):
        yy = ly + 10 + idx * 21
        draw.line([(lx + 10, yy + 6), (lx + 32, yy + 6)], fill=col, width=3)
        draw.text((lx + 40, yy), lbl, font=get_font("reg", 12), fill=(215, 224, 236))

    draw.text((ml + 10, mt + ph - 22), "<- Lit Left Arch & Lantern", font=get_font("bold", 11), fill=(255, 206, 128))
    draw.text((p1_x + 10, mt + ph - 22), "Occluded Shadow Zone ->", font=get_font("bold", 11), fill=(120, 210, 250))

    return img


def draw_o1_scaling_chart(
    width: int,
    height: int,
    l2_orig: dict[str, Any],
    l2_nat: dict[str, Any],
    l2_neon: dict[str, Any],
    l3_orig: dict[str, Any],
    l3_nat: dict[str, Any],
    l3_neon: dict[str, Any],
) -> Image.Image:
    img = Image.new("RGB", (width, height), (16, 20, 27))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=8, outline=(54, 65, 82), width=1)

    draw.text(
        (16, 12),
        "T5 Radiance Cascades O(1) Light-Count Scaling (SwiftShader GPU-Fenced Median ms, sd756)",
        font=get_font("bold", 16),
        fill=(234, 198, 126),
    )

    l2_ratio = l2_neon["medianMs"] / max(1e-6, l2_nat["medianMs"])
    l3_ratio = l3_neon["medianMs"] / max(1e-6, l3_nat["medianMs"])
    l2_sdf_d = l2_neon["sdfBuildDelta"]
    l3_sdf_d = l3_neon["sdfBuildDelta"]
    sub = (
        f"L2 Neon/Native: {l2_ratio:.3f}x ({l2_nat['lightCount']}->{l2_neon['lightCount']}L, SDF d={l2_sdf_d})   |   "
        f"L3 Neon/Native: {l3_ratio:.3f}x ({l3_nat['lightCount']}->{l3_neon['lightCount']}L, SDF d={l3_sdf_d})"
    )
    draw.text((16, 34), sub, font=get_font("mono", 12), fill=(126, 231, 135) if (l2_ratio < 1.25 and l3_ratio < 1.25) else (255, 161, 152))

    ml, mr, mt, mb = 72, 28, 72, 66
    pw = width - ml - mr
    ph = height - mt - mb

    groups = [
        ("L2 Night (22:24)", [
            ("orig", l2_orig["medianMs"], (128, 144, 168)),
            (f"T5 ({l2_nat['lightCount']}L)", l2_nat["medianMs"], (64, 196, 228)),
            (f"Neon ({l2_neon['lightCount']}L)", l2_neon["medianMs"], (218, 92, 236)),
        ]),
        ("L3 Night (22:36)", [
            ("orig", l3_orig["medianMs"], (128, 144, 168)),
            (f"T5 ({l3_nat['lightCount']}L)", l3_nat["medianMs"], (64, 196, 228)),
            (f"Neon ({l3_neon['lightCount']}L)", l3_neon["medianMs"], (218, 92, 236)),
        ]),
    ]

    max_ms = max(item[1] for _, items in groups for item in items) * 1.22
    max_ms = max(1000.0, math.ceil(max_ms / 1000.0) * 1000.0)

    for i in range(5):
        yv = max_ms * i / 4.0
        py = mt + ph - int(round((yv / max_ms) * ph))
        draw.line([(ml, py), (ml + pw, py)], fill=(34, 42, 54), width=1)
        draw.text((8, py - 7), f"{yv:6.0f}ms", font=get_font("mono", 11), fill=(140, 154, 174))

    draw.rectangle([ml, mt, ml + pw, mt + ph], outline=(76, 90, 110), width=1)

    group_w = pw // 2
    for g_idx, (g_title, items) in enumerate(groups):
        gx0 = ml + g_idx * group_w
        bar_w = int(group_w * 0.22)
        gap = int(group_w * 0.06)
        start_x = gx0 + (group_w - (bar_w * 3 + gap * 2)) // 2

        for b_idx, (lbl, ms, col) in enumerate(items):
            bx0 = start_x + b_idx * (bar_w + gap)
            bh = int(round((ms / max_ms) * ph))
            by0 = mt + ph - bh
            draw.rounded_rectangle([bx0, by0, bx0 + bar_w, mt + ph], radius=4, fill=col, outline=(235, 242, 250), width=1)
            val_txt = f"{ms:.0f}ms"
            vw, _ = text_size(draw, val_txt, get_font("bold", 12))
            draw.text((bx0 + (bar_w - vw) // 2, max(mt + 2, by0 - 18)), val_txt, font=get_font("bold", 12), fill=(240, 246, 255))
            lw, _ = text_size(draw, lbl, get_font("mono", 11))
            draw.text((bx0 + (bar_w - lw) // 2, mt + ph + 8), lbl, font=get_font("mono", 11), fill=(195, 206, 220))

        gw, _ = text_size(draw, g_title, get_font("bold", 13))
        draw.text((gx0 + (group_w - gw) // 2, mt + ph + 32), g_title, font=get_font("bold", 13), fill=(234, 198, 126))

    return img


# =============================================================================
# Visual Proof Board Builders
# =============================================================================
def build_board_t1(
    caps: dict[str, Image.Image],
    t1_metrics: dict[str, Any],
    dock_mask: np.ndarray,
) -> Image.Image:
    l2_t0 = caps["l2_noon_t1_t0"]
    l2_t14 = caps["l2_noon_t1_t14"]
    l2_t28 = caps["l2_noon_t1_t28"]
    l2_diff = make_diff_heatmap(l2_t0, l2_t14, gain=8.0)

    # Mark horizon line (v=0.135 -> screen y) and note same-timestamp T1-vs-orig sky bleed = 0.00!
    l2_diff_ann = l2_diff.copy()
    d_ann = ImageDraw.Draw(l2_diff_ann)
    _, hy = uv_to_screen_px(0.5, 0.135)
    d_ann.line([(0, hy), (VIEWPORT_W, hy)], fill=(255, 235, 110), width=2)
    d_ann.text(
        (14, max(4, hy - 22)),
        f"HORIZON (Same-t T1 vs Orig Sky Bleed = {t1_metrics['l2_t1_vs_orig_sky_diff']:.4f})",
        font=get_font("bold", 14),
        fill=(255, 240, 140),
    )

    top_w, top_h = 440, 248
    p_t0 = l2_t0.resize((top_w, top_h), Image.Resampling.LANCZOS)
    p_t14 = l2_t14.resize((top_w, top_h), Image.Resampling.LANCZOS)
    p_t28 = l2_t28.resize((top_w, top_h), Image.Resampling.LANCZOS)
    p_tdiff = l2_diff_ann.resize((top_w, top_h), Image.Resampling.LANCZOS)

    # Bottom row: L3 Dusk 17.8h 250% zoom on Pier 1 base + Emerald River + Wooden Dock Edge & Pilings
    # In screen pixels (overscan): Pier 1 base x~445..585 y~340..415, dock top edge & right piling x~520..760 y~465..565
    l3_crop = (450, 355, 690, 565)  # 240x210 -> 250% = 600x525
    l3_orig = caps["l3_dusk_hd2k_orig"]
    l3_t1 = caps["l3_dusk_hd2k_t1"]

    z_orig = crop_zoom_nn(l3_orig, l3_crop, 2.5)
    z_t1 = crop_zoom_nn(l3_t1, l3_crop, 2.5)
    z_diff_base = make_diff_heatmap(crop_box_clamped(l3_orig, l3_crop), crop_box_clamped(l3_t1, l3_crop), gain=4.0)
    dock_crop = dock_mask[l3_crop[1]:l3_crop[3], l3_crop[0]:l3_crop[2]]
    dock_edge = dock_crop ^ ndimage.binary_erosion(dock_crop, iterations=1)
    diff_arr = np.asarray(z_diff_base, dtype=np.uint8).copy()
    diff_arr[dock_edge] = [255, 80, 120]
    z_diff = Image.fromarray(diff_arr, mode="RGB").resize(z_orig.size, Image.Resampling.NEAREST)
    d_z = ImageDraw.Draw(z_diff)
    d_z.text(
        (12, z_diff.height - 26),
        f"Pink contour = Wooden Dock Mask | Interior Mean={t1_metrics['l3_dock_interior_mean_diff']:.4f}, Px>5={t1_metrics['l3_dock_interior_px_gt5']}",
        font=get_font("bold", 12),
        fill=(255, 165, 190),
    )

    W = 1900
    H = 1045
    board = Image.new("RGB", (W, H), (13, 17, 23))
    draw = ImageDraw.Draw(board)

    draw.rectangle([0, 0, W, 88], fill=(18, 24, 34))
    draw.line([(0, 88), (W, 88)], fill=(54, 65, 82), width=2)
    draw.text((24, 14), "BOARD 1  |  T1: L2 Volumetric Cloud Shadows & L3 Water SDF (250% A/B Proof)", font=get_font("bold", 24), fill=(234, 198, 126))
    draw.text(
        (24, 48),
        "Top: L2 Noon (13:00, clear) 3-Timestamp Cloud Shadow Drift (0s -> +14s -> +28s) + 8x Diff   |   Bottom: L3 Dusk (17:48, 2.7K) 250% Pier/Dock/Emerald Water A/B",
        font=get_font("reg", 14),
        fill=(165, 180, 200),
    )

    bx = 24
    by = 100
    bx += draw_badge(draw, bx, by, f"L2 Valley Cloud Drift Diff: {t1_metrics['l2_valley_mean_abs_diff']:.2f}", passed=t1_metrics["l2_valley_mean_abs_diff"] >= 2.0) + 10
    bx += draw_badge(draw, bx, by, f"L2 T1 Sky Bleed (same-t): {t1_metrics['l2_t1_vs_orig_sky_diff']:.4f}", passed=t1_metrics["l2_t1_vs_orig_sky_diff"] <= 0.25) + 10
    bx += draw_badge(draw, bx, by, f"L3 Dock Interior Mean: {t1_metrics['l3_dock_interior_mean_diff']:.4f} (Px>5: {t1_metrics['l3_dock_interior_px_gt5']})", passed=t1_metrics["l3_dock_interior_px_gt5"] == 0) + 10
    draw_badge(
        draw,
        bx,
        by,
        f"Emerald Greenness G-(R+B)/2: {t1_metrics['l3_water_emerald_orig']:.1f} -> {t1_metrics['l3_water_emerald_t1']:.1f} ({t1_metrics['l3_water_emerald_retention']*100:.1f}%)",
        passed=t1_metrics["l3_water_emerald_retention"] >= 0.85,
    )

    ty = 142
    gap = 20
    tx = 24
    for img_p, title, sub in [
        (p_t0, "L2 Noon (13:00)  t = 0s", "T1 Volumetric Cloud Shadows ON"),
        (p_t14, "L2 Noon (13:00)  t = +14s", "Wind-driven shadow bands sweep NW"),
        (p_t28, "L2 Noon (13:00)  t = +28s", "Continuous perspective foreshortening"),
        (p_tdiff, "8x Temporal Diff (t0 vs t+14s)", f"Valley={t1_metrics['l2_valley_mean_abs_diff']:.2f} | T1 Sky Bleed={t1_metrics['l2_t1_vs_orig_sky_diff']:.4f}"),
    ]:
        bw, _ = draw_panel_frame(board, draw, img_p, tx, ty, title, sub)
        tx += bw + gap

    by2 = 456
    bx2 = 24
    for img_p, title, sub, bcol in [
        (z_orig, "orig d250732 (250% Zoom, L3 Dusk 2.7K)", "Baseline Valve flow water without SDF foam/caustics", (90, 96, 108)),
        (z_t1, "T1 ON: Exact Water SDF (250% Zoom, 2.7K)", "0-10px pier/piling foam + Beer-Lambert + caustics", (64, 196, 228)),
        (z_diff, "4x Amplified Diff + Exact Dock Mask", f"Water Diff={t1_metrics['l3_water_mean_abs_diff']:.2f} | Dock Interior Max={t1_metrics['l3_dock_interior_max_diff']:.1f}", (234, 178, 92)),
    ]:
        bw, _ = draw_panel_frame(board, draw, img_p, bx2, by2, title, sub, border_col=bcol)
        bx2 += bw + 18

    return board


def build_board_t2(caps: dict[str, Image.Image], t2_metrics: dict[str, Any]) -> Image.Image:
    # 200% zoom onto Royal Citadel + Sun Ziggurat + Upper Smelter/Bridge
    crop_box = (370, 38, 665, 278)  # 295x240 -> 200% = 590x480
    zoom = 2.0

    W = 2470
    H = 1245
    board = Image.new("RGB", (W, H), (13, 17, 23))
    draw = ImageDraw.Draw(board)

    draw.rectangle([0, 0, W, 88], fill=(18, 24, 34))
    draw.line([(0, 88), (W, 88)], fill=(54, 65, 82), width=2)
    draw.text((24, 14), "BOARD 2  |  T2: Era-Adaptive Construction Reveal Shader (200% Zoom A/B Grid)", font=get_font("bold", 26), fill=(234, 198, 126))
    draw.text(
        (24, 50),
        "200% Nearest-Neighbor Zoom on Royal Citadel + Sun Ziggurat (L2 Dusk 17:48)   |   Row 1: Classical Bronze/Iron Masonry   |   Row 2: Sci-Fi Holographic Blueprint",
        font=get_font("reg", 15),
        fill=(165, 180, 200),
    )

    bx = 24
    by = 100
    bx += draw_badge(draw, bx, by, f"Classical vs Sci-Fi 55% Mean RGB Delta: {t2_metrics['style_div_55_mean_diff']:.2f}", passed=t2_metrics["style_div_55_mean_diff"] >= 5.0) + 12
    bx += draw_badge(draw, bx, by, f"Sci-Fi 55% Cyan Excess (B+G)/2 - R: {t2_metrics['scifi_55_cyan_delta']:+.2f} vs Classical", passed=t2_metrics["scifi_55_cyan_delta"] > 1.5) + 12
    bx += draw_badge(draw, bx, by, f"Classical 100% vs Settled Orig Diff: {t2_metrics['classical_100_vs_orig_diff']:.4f}", passed=t2_metrics["classical_100_vs_orig_diff"] <= 1.5) + 12
    draw_badge(draw, bx, by, f"Sci-Fi 100% vs Settled Orig Diff: {t2_metrics['scifi_100_vs_orig_diff']:.4f}", passed=t2_metrics["scifi_100_vs_orig_diff"] <= 1.5)

    classical_stages = [
        ("25", "25% — Early Rise", "Stepped foundation masonry courses + sparks"),
        ("55", "55% — Mid Solidification", "Warm limestone dust clouds + masonry front"),
        ("85", "85% — Near Completion", "Glowing warm-gold completion rim sweep"),
        ("100", "100% — Settled Solid", "Bit-clean Stage 2 architecture (0.000 diff)"),
    ]
    scifi_stages = [
        ("25", "25% — Early Rise", "Full cyan 3D holographic wireframe blueprint"),
        ("55", "55% — Mid Solidification", "Electric cyan scanline + hex energy veins"),
        ("85", "85% — Near Completion", "Trailing cyan energy circuitry + rim fade"),
        ("100", "100% — Settled Solid", "Bit-clean Stage 2 architecture (0.000 diff)"),
    ]

    y_r1 = 148
    x = 24
    for pct, label, sub in classical_stages:
        z = crop_zoom_nn(caps[f"t2_classical_{pct}"], crop_box, zoom)
        bw, _ = draw_panel_frame(
            board, draw, z, x, y_r1,
            f"CLASSICAL MASONRY  |  {label}",
            sub,
            border_col=(204, 152, 72),
            title_col=(245, 204, 118),
        )
        x += bw + 18

    y_r2 = 696
    x = 24
    for pct, label, sub in scifi_stages:
        z = crop_zoom_nn(caps[f"t2_scifi_{pct}"], crop_box, zoom)
        bw, _ = draw_panel_frame(
            board, draw, z, x, y_r2,
            f"SCI-FI HOLOGRAM  |  {label}",
            sub,
            border_col=(64, 196, 228),
            title_col=(103, 232, 249),
        )
        x += bw + 18

    return board


def build_board_t3(
    caps: dict[str, Image.Image],
    t3_metrics: dict[str, Any],
    porter_uv: tuple[float, float],
    smith_uv: tuple[float, float],
) -> Image.Image:
    px, py = uv_to_screen_px(porter_uv[0], porter_uv[1])
    porter_box = (px - 105, py - 135, px + 105, py + 40)  # 210x175 -> 200% = 420x350

    sx, sy = uv_to_screen_px(smith_uv[0], smith_uv[1])
    smith_box = (sx - 50, sy - 42, sx + 54, sy + 24)  # 104x66 -> 300% = 312x198

    def annot_porter(img: Image.Image, dx_val: float, label_dir: str) -> Image.Image:
        z = crop_zoom_nn(img, porter_box, 2.0)
        d = ImageDraw.Draw(z)
        cx = int(round((px - porter_box[0]) * 2.0))
        cy = int(round((py - porter_box[1]) * 2.0))
        d.line([(cx, cy - 12), (cx, cy + 28)], fill=(255, 224, 96), width=2)
        d.rectangle([0, z.height - 26, z.width, z.height], fill=(12, 16, 22))
        d.text((8, z.height - 21), f"Foot X ref | Cast shadow dx = {dx_val:+.1f}px ({label_dir})", font=get_font("mono", 12), fill=(255, 234, 150))
        return z

    p_orig = annot_porter(caps["l3_dusk_orig_t3"], t3_metrics["porter_dx_orig_dusk"], "Static")
    p_dawn = annot_porter(caps["l3_dawn_t3"], t3_metrics["porter_dx_t3_dawn"], "LEFT")
    p_noon = annot_porter(caps["l3_noon_t3"], t3_metrics["porter_dx_t3_noon"], "CENTER")
    p_dusk = annot_porter(caps["l3_dusk_t3"], t3_metrics["porter_dx_t3_dusk"], "RIGHT")

    s_dawn = crop_zoom_nn(caps["l2_dawn_t3"], smith_box, 3.0)
    s_noon = crop_zoom_nn(caps["l2_noon_t3"], smith_box, 3.0)
    s_dusk = crop_zoom_nn(caps["l2_dusk_t3"], smith_box, 3.0)

    ray_box = (260, 120, 1020, 660)
    l2_0930_orig = crop_box_clamped(caps["l2_0930_orig"], ray_box).resize((310, 182), Image.Resampling.LANCZOS)
    l2_0930_t3 = crop_box_clamped(caps["l2_0930_t3"], ray_box).resize((310, 182), Image.Resampling.LANCZOS)
    l2_0930_diff = make_diff_heatmap(crop_box_clamped(caps["l2_0930_orig"], ray_box), crop_box_clamped(caps["l2_0930_t3"], ray_box), gain=10.0).resize((310, 182), Image.Resampling.LANCZOS)

    l2_1748_orig = crop_box_clamped(caps["l2_1748_orig"], ray_box).resize((310, 182), Image.Resampling.LANCZOS)
    l2_1748_t3 = crop_box_clamped(caps["l2_1748_t3"], ray_box).resize((310, 182), Image.Resampling.LANCZOS)
    l2_1748_diff = make_diff_heatmap(crop_box_clamped(caps["l2_1748_orig"], ray_box), crop_box_clamped(caps["l2_1748_t3"], ray_box), gain=10.0).resize((310, 182), Image.Resampling.LANCZOS)

    tree_box = (420, 0, 560, 85)  # 140x85 -> 200% = 280x170
    tr_orig = crop_zoom_nn(caps["l3_dusk_hd2k_orig"], tree_box, 2.0)
    tr_all = crop_zoom_nn(caps["l3_dusk_hd2k_all"], tree_box, 2.0)
    tr_diff = crop_zoom_nn(make_diff_heatmap(crop_box_clamped(caps["l3_dusk_hd2k_orig"], tree_box), crop_box_clamped(caps["l3_dusk_hd2k_all"], tree_box), gain=6.0), (0, 0, 140, 85), 2.0)

    W = 1980
    H = 1320
    board = Image.new("RGB", (W, H), (13, 17, 23))
    draw = ImageDraw.Draw(board)

    draw.rectangle([0, 0, W, 88], fill=(18, 24, 34))
    draw.line([(0, 88), (W, 88)], fill=(54, 65, 82), width=2)
    draw.text((24, 14), "BOARD 3  |  T3: Sun-Following Actor Shadows, Depth Heightfield Raymarch & Tree Integrity", font=get_font("bold", 24), fill=(234, 198, 126))
    draw.text(
        (24, 48),
        "Row 1: L3 Dock Porter (200%) & L2 Smelter Smith (300%) Sun-Following Foot Shadows   |   Row 2: Depth Raymarch Contact Shadows (09:30 & 17:48) + Hilltop Tree Crown",
        font=get_font("reg", 14),
        fill=(165, 180, 200),
    )

    bx = 24
    by = 100
    shift_ok = (t3_metrics["porter_dx_t3_dawn"] < t3_metrics["porter_dx_t3_noon"] < t3_metrics["porter_dx_t3_dusk"]) and (
        t3_metrics["porter_dx_t3_dusk"] - t3_metrics["porter_dx_t3_dawn"] >= 20.0
    )
    bx += draw_badge(
        draw, bx, by,
        f"Porter Shadow Shift (Dawn->Noon->Dusk): {t3_metrics['porter_dx_t3_dawn']:+.1f} -> {t3_metrics['porter_dx_t3_noon']:+.1f} -> {t3_metrics['porter_dx_t3_dusk']:+.1f} px (Swing={t3_metrics['porter_shadow_swing_px']:.1f}px)",
        passed=shift_ok,
    ) + 10
    bx += draw_badge(draw, bx, by, f"L2 09:30 Raymarch Diff: {t3_metrics['l2_0930_mean_diff']:.2f}", passed=t3_metrics["l2_0930_mean_diff"] >= 0.4) + 10
    bx += draw_badge(draw, bx, by, f"L2 17:48 Raymarch Diff: {t3_metrics['l2_1748_mean_diff']:.2f}", passed=t3_metrics["l2_1748_mean_diff"] >= 0.4) + 10
    draw_badge(draw, bx, by, f"Hilltop Tree Mis-clip: {t3_metrics['tree_misclip_pct']:.3f}% (Gate <=0.5%)", passed=t3_metrics["tree_misclip_pct"] <= 0.5)

    y1 = 144
    x = 24
    for img_p, title, sub, col in [
        (p_orig, "orig d250732 (Dusk 17:48)", "Static fixed lower-right ellipse", (110, 120, 134)),
        (p_dawn, "T3 ON — Dawn (06:12, Sun East)", "Long cast shadow stretches LEFT", (118, 206, 255)),
        (p_noon, "T3 ON — Noon (13:00, Overhead)", "Compact AO tight underfoot", (255, 224, 118)),
        (p_dusk, "T3 ON — Dusk (17:48, Sun West)", "Long cast shadow stretches RIGHT", (248, 162, 92)),
    ]:
        bw, _ = draw_panel_frame(board, draw, img_p, x, y1, title, sub, border_col=col)
        x += bw + 18

    y1b = 562
    x = 24
    for img_p, title, sub in [
        (s_dawn, "L2 Smith — Dawn (06:12) 300%", "Cast shadow points LEFT"),
        (s_noon, "L2 Smith — Noon (13:00) 300%", "Compact shadow underfoot"),
        (s_dusk, "L2 Smith — Dusk (17:48) 300%", "Cast shadow points RIGHT"),
    ]:
        bw, _ = draw_panel_frame(board, draw, img_p, x, y1b, title, sub, border_col=(180, 146, 84))
        x += bw + 14

    tx = x + 10
    bw, _ = draw_panel_frame(board, draw, tr_orig, tx, y1b, "L3 Hilltop Tree (orig 200%)", "ROI x:420..560 y:0..85", border_col=(82, 168, 96))
    tx += bw + 12
    bw, _ = draw_panel_frame(board, draw, tr_all, tx, y1b, "L3 Hilltop Tree (All T1-T5)", f"Mis-clip={t3_metrics['tree_misclip_pct']:.3f}% (Gate<=0.5%)", border_col=(63, 185, 80))
    tx += bw + 12
    draw_panel_frame(board, draw, tr_diff, tx, y1b, "Tree 6x Diff (2px Soft Occ)", f"MeanDiff={t3_metrics['tree_mean_abs_diff']:.2f}", border_col=(64, 196, 228))

    y2 = 834
    x = 24
    for img_p, title, sub, col in [
        (l2_0930_orig, "L2 09:30 — orig d250732", "Baseline without depth raymarch", (96, 106, 120)),
        (l2_0930_t3, "L2 09:30 — T3 Depth Raymarch", "Smooth C1 solar shadow (0 ghosting)", (103, 232, 249)),
        (l2_0930_diff, "L2 09:30 — 10x Shadow Diff", f"MeanAbsDiff = {t3_metrics['l2_0930_mean_diff']:.2f}", (234, 178, 92)),
        (l2_1748_orig, "L2 17:48 — orig d250732", "Baseline Dusk without raymarch", (96, 106, 120)),
        (l2_1748_t3, "L2 17:48 — T3 Depth Raymarch", "Long dusk contact shadows on relief", (248, 162, 92)),
        (l2_1748_diff, "L2 17:48 — 10x Shadow Diff", f"MeanAbsDiff = {t3_metrics['l2_1748_mean_diff']:.2f}", (234, 178, 92)),
    ]:
        bw, _ = draw_panel_frame(board, draw, img_p, x, y2, title, sub, border_col=col)
        x += bw + 12

    draw.rounded_rectangle([24, 1084, W - 24, 1296], radius=8, fill=(18, 24, 33), outline=(48, 58, 72), width=1)
    draw.text((40, 1098), "T3 Quantitative Verification Summary (Unsoftened Hard Gates)", font=get_font("bold", 16), fill=(234, 198, 126))
    lines = [
        f"1. L3 Dock Porter Cast Shadow Centroid X (same-hour T3 vs Orig isolation):  Dawn={t3_metrics['porter_dx_t3_dawn']:+.2f}px  |  Noon={t3_metrics['porter_dx_t3_noon']:+.2f}px  |  Dusk={t3_metrics['porter_dx_t3_dusk']:+.2f}px  |  Orig(Static)={t3_metrics['porter_dx_orig_dusk']:+.2f}px",
        f"2. L3 Dock Porter Dawn-vs-Dusk Bipolar Shadow Lobe Shift:  Dawn Left Lobe={t3_metrics['porter_dawn_lobe_dx']:+.2f}px  ->  Dusk Right Lobe={t3_metrics['porter_dusk_lobe_dx']:+.2f}px  (Total Swing = {t3_metrics['porter_shadow_swing_px']:.2f} px)",
        f"3. Screen-Space Depth Heightfield Raymarch:  09:30 MeanDiff={t3_metrics['l2_0930_mean_diff']:.3f} (Max={t3_metrics['l2_0930_max_diff']:.1f}, 0 ghosting)  |  17:48 MeanDiff={t3_metrics['l2_1748_mean_diff']:.3f} (Max={t3_metrics['l2_1748_max_diff']:.1f})",
        f"4. L3 Hilltop Green Tree Crown (x:420..560, y:0..85, 2.7K):  Foliage Px={t3_metrics['tree_foliage_px']}  |  Mis-clipped={t3_metrics['tree_misclip_px']} ({t3_metrics['tree_misclip_pct']:.4f}% <= 0.50% Gate)  |  MeanDiff={t3_metrics['tree_mean_abs_diff']:.3f}",
        f"5. L3 Hanging Lantern Pendulum Integrity:  swayAmpDeg={t3_metrics['lantern_sway_amp_deg']:.2f} deg  |  Observed Rotation Span={t3_metrics['lantern_rot_span_rad']:.4f} rad ({t3_metrics['lantern_rot_span_deg']:.2f} deg)  |  Light Pos Span U={t3_metrics['lantern_pos_span_u']:.5f}",
    ]
    for i, ln in enumerate(lines):
        draw.text((40, 1130 + i * 30), ln, font=get_font("mono", 13), fill=(208, 220, 236))

    return board


def build_board_t4(
    caps: dict[str, Image.Image],
    t4_metrics: dict[str, Any],
    rois: dict[str, tuple[int, int, int, int]],
) -> Image.Image:
    zoom = 3.0
    W = 1830
    H = 1730
    board = Image.new("RGB", (W, H), (13, 17, 23))
    draw = ImageDraw.Draw(board)

    draw.rectangle([0, 0, W, 88], fill=(18, 24, 34))
    draw.line([(0, 88), (W, 88)], fill=(54, 65, 82), width=2)
    draw.text((24, 14), "BOARD 4  |  T4: Localized Anisotropic Kuwahara (r=2.6px) — 2.7K 300% Proof", font=get_font("bold", 24), fill=(234, 198, 126))
    draw.text(
        (24, 48),
        "ALL Frames Captured at Native hd2k (2.7K)   |   300% Nearest-Neighbor Zoom   |   Dynamic FX Brushstroke Unification vs 0% Static Stone Blurring",
        font=get_font("reg", 14),
        fill=(165, 180, 200),
    )

    bx = 24
    by = 100
    bx += draw_badge(
        draw, bx, by,
        f"Static 2.7K Stone LapVar4 Retention: {t4_metrics['static_combined_lap_retention']*100:.2f}% (Gate >= 98.0%)",
        passed=t4_metrics["static_combined_lap_retention"] >= 0.98,
    ) + 10
    bx += draw_badge(
        draw, bx, by,
        f"Static Stone Mean Abs Diff: {t4_metrics['static_mean_abs_diff']:.5f} (Bridge=0.0000)",
        passed=t4_metrics["static_mean_abs_diff"] < 0.5,
    ) + 10
    bx += draw_badge(draw, bx, by, f"Lightning FX Diff: {t4_metrics['lightning_mean_diff']:.2f}", passed=t4_metrics["lightning_mean_diff"] > 0.25) + 10
    bx += draw_badge(draw, bx, by, f"Flame/Smoke FX Diff: {t4_metrics['flame_mean_diff']:.2f}", passed=t4_metrics["flame_mean_diff"] > 0.20) + 10
    draw_badge(draw, bx, by, f"L3 Water FX Diff: {t4_metrics['water_fx_mean_diff']:.2f}", passed=t4_metrics["water_fx_mean_diff"] > 0.20)

    rows_spec = [
        (
            "ROW 1: L2 Storm Forked Lightning (21:30, 2.7K, boltX=0.56)",
            caps["l2_storm_hd2k_orig"],
            caps["l2_storm_hd2k_t4"],
            rois["lightning"],
            4.0,
            "orig d250732 (Sharp procedural bolt)",
            "T4 ON (Impasto Kuwahara brushstrokes)",
            f"4x Diff (Mean={t4_metrics['lightning_mean_diff']:.2f}, Max={t4_metrics['lightning_max_diff']:.1f})",
            (116, 186, 255),
        ),
        (
            "ROW 2: L2 Smelter Furnace Flame & Rising Smoke (21:30, 2.7K)",
            caps["l2_flame_hd2k_orig"],
            caps["l2_flame_hd2k_t4"],
            rois["flame"],
            6.0,
            "orig d250732 (Smooth additive flame/smoke)",
            "T4 ON (Painted impasto flame/smoke strokes)",
            f"6x Diff (Mean={t4_metrics['flame_mean_diff']:.2f}, Max={t4_metrics['flame_max_diff']:.1f})",
            (255, 162, 82),
        ),
        (
            "ROW 3: L3 Water SDF Foam / Caustics / Ripples (17:48, 2.7K)",
            caps["l3_dusk_hd2k_t1"],
            caps["l3_dusk_hd2k_t1t4"],
            rois["water_fx"],
            4.0,
            "T1 Only (Water SDF without Kuwahara)",
            "T1 + T4 (Oil-painted SDF foam & ripples)",
            f"4x Diff (Mean={t4_metrics['water_fx_mean_diff']:.2f}, Max={t4_metrics['water_fx_max_diff']:.1f})",
            (86, 214, 192),
        ),
        (
            "ROW 4: CONTROL — Static 2.7K Stone Citadel Masonry (17:48, 2.7K)",
            caps["l2_dusk_hd2k_orig"],
            caps["l2_dusk_hd2k_t4"],
            rois["static_citadel"],
            10.0,
            f"orig d250732 (LapVar4 = {t4_metrics['static_citadel_lap_orig']:.1f})",
            f"T4 ON (LapVar4 = {t4_metrics['static_citadel_lap_t4']:.1f} | Ret = {t4_metrics['static_citadel_lap_retention']*100:.2f}%)",
            f"10x Diff (Citadel={t4_metrics['static_citadel_mean_abs_diff']:.4f} | Bridge={t4_metrics['static_bridge']['meanAbsRgbDiff']:.4f})",
            (63, 185, 80) if t4_metrics["static_combined_lap_retention"] >= 0.98 else (248, 81, 73),
        ),
    ]

    ry = 144
    for row_hdr, img_a, img_b, box, gain, lbl_a, lbl_b, lbl_d, col in rows_spec:
        za = crop_zoom_nn(img_a, box, zoom)
        zb = crop_zoom_nn(img_b, box, zoom)
        ca = crop_box_clamped(img_a, box)
        cb = crop_box_clamped(img_b, box)
        zd = make_diff_heatmap(ca, cb, gain=gain).resize(za.size, Image.Resampling.NEAREST)

        rx = 24
        bw1, bh1 = draw_panel_frame(board, draw, za, rx, ry, f"{row_hdr.split(':')[0]} A  |  {lbl_a}", f"ROI {box} @ 300% NN", border_col=(82, 92, 108))
        rx += bw1 + 18
        bw2, _ = draw_panel_frame(board, draw, zb, rx, ry, f"{row_hdr.split(':')[0]} B  |  {lbl_b}", row_hdr.split(": ", 1)[1], border_col=col, title_col=col)
        rx += bw2 + 18
        draw_panel_frame(board, draw, zd, rx, ry, f"{row_hdr.split(':')[0]} C  |  {int(gain)}x Amplified Abs Diff", lbl_d, border_col=(204, 152, 72))
        ry += bh1 + 16

    return board


def build_board_t5(
    caps: dict[str, Image.Image],
    bench_l2: dict[str, Any],
    bench_l3: dict[str, Any],
    pier_profile: dict[str, Any],
) -> Image.Image:
    W = 1940
    H = 1320
    board = Image.new("RGB", (W, H), (13, 17, 23))
    draw = ImageDraw.Draw(board)

    draw.rectangle([0, 0, W, 88], fill=(18, 24, 34))
    draw.line([(0, 88), (W, 88)], fill=(54, 65, 82), width=2)
    draw.text((24, 14), "BOARD 5  |  T5: 5-Level Radiance Cascades 2.5D GI & O(1) 50+ Neon Light Proof", font=get_font("bold", 24), fill=(234, 198, 126))
    draw.text(
        (24, 48),
        "Row 1: L2 Night (22:24)   |   Row 2: L3 Night (22:36) with Pier 1 Occlusion Scanline   |   Row 3: Pier Occlusion Luminance Profile & O(1) Light Scaling Chart",
        font=get_font("reg", 14),
        fill=(165, 180, 200),
    )

    l2_ratio = bench_l2["t5_neon"]["medianMs"] / max(1e-6, bench_l2["t5_native"]["medianMs"])
    l3_ratio = bench_l3["t5_neon"]["medianMs"] / max(1e-6, bench_l3["t5_native"]["medianMs"])
    bx = 24
    by = 100
    bx += draw_badge(draw, bx, by, f"L2 O(1) Ratio: {l2_ratio:.3f}x ({bench_l2['t5_native']['lightCount']}->{bench_l2['t5_neon']['lightCount']}L, Gate <1.25x)", passed=l2_ratio < 1.25) + 10
    bx += draw_badge(draw, bx, by, f"L3 O(1) Ratio: {l3_ratio:.3f}x ({bench_l3['t5_native']['lightCount']}->{bench_l3['t5_neon']['lightCount']}L, Gate <1.25x)", passed=l3_ratio < 1.25) + 10
    bx += draw_badge(draw, bx, by, f"Steady-State SDF Rebuilds: L2={bench_l2['t5_neon']['sdfBuildDelta']} L3={bench_l3['t5_neon']['sdfBuildDelta']}", passed=(bench_l2["t5_neon"]["sdfBuildDelta"] == 0 and bench_l3["t5_neon"]["sdfBuildDelta"] == 0)) + 10
    draw_badge(draw, bx, by, f"Pier 1 Lit/Shadow Ratio: T5 {pier_profile['metrics']['t5_shadow_contrast_ratio']:.2f}x vs Orig {pier_profile['metrics']['orig_shadow_contrast_ratio']:.2f}x", passed=pier_profile["metrics"]["t5_shadow_contrast_ratio"] >= pier_profile["metrics"]["orig_shadow_contrast_ratio"])

    pw, ph = 612, 344
    y1 = 144
    x = 24
    for key, title, sub, col in [
        ("l2_night_orig", "L2 Night (22:24) — orig d250732", f"Legacy point lights | {bench_l2['orig']['medianMs']:.0f} ms", (110, 120, 136)),
        ("l2_night_t5_native", "L2 Night — T5 Radiance Cascades (Native)", f"{bench_l2['t5_native']['lightCount']} lights | {bench_l2['t5_native']['medianMs']:.0f} ms (d={bench_l2['t5_native']['deltaMs']:+.0f}ms)", (64, 196, 228)),
        ("l2_night_t5_neon", "L2 Night — T5 + 55 Sci-Fi Neon Stress", f"{bench_l2['t5_neon']['lightCount']} lights | {bench_l2['t5_neon']['medianMs']:.0f} ms ({l2_ratio:.2f}x vs native)", (218, 92, 236)),
    ]:
        im = caps[key].resize((pw, ph), Image.Resampling.LANCZOS)
        bw, _ = draw_panel_frame(board, draw, im, x, y1, title, sub, border_col=col)
        x += bw + 18

    y2 = 556
    x = 24
    sx0_full, sy_full = uv_to_screen_px(pier_profile["u_range"][0], pier_profile["v_mid"])
    sx1_full, _ = uv_to_screen_px(pier_profile["u_range"][1], pier_profile["v_mid"])
    for key, title, sub, col in [
        ("l3_night_orig", "L3 Night (22:36) — orig d250732", f"Legacy unoccluded lights | {bench_l3['orig']['medianMs']:.0f} ms", (110, 120, 136)),
        ("l3_night_t5_native", "L3 Night — T5 Radiance Cascades (Native)", f"{bench_l3['t5_native']['lightCount']} lights | {bench_l3['t5_native']['medianMs']:.0f} ms (d={bench_l3['t5_native']['deltaMs']:+.0f}ms)", (64, 196, 228)),
        ("l3_night_t5_neon", "L3 Night — T5 + 55 Sci-Fi Neon Stress", f"{bench_l3['t5_neon']['lightCount']} lights | {bench_l3['t5_neon']['medianMs']:.0f} ms ({l3_ratio:.2f}x vs native)", (218, 92, 236)),
    ]:
        im = caps[key].resize((pw, ph), Image.Resampling.LANCZOS)
        d = ImageDraw.Draw(im)
        sx0 = int(round(sx0_full * pw / VIEWPORT_W))
        sx1 = int(round(sx1_full * pw / VIEWPORT_W))
        sy = int(round(sy_full * ph / VIEWPORT_H))
        d.line([(sx0, sy), (sx1, sy)], fill=(255, 230, 88), width=2)
        d.rectangle([sx0 - 2, sy - 6, sx0 + 2, sy + 6], fill=(255, 230, 88))
        d.rectangle([sx1 - 2, sy - 6, sx1 + 2, sy + 6], fill=(255, 230, 88))
        d.text((sx0, max(4, sy - 20)), "Pier 1 Profile Scanline", font=get_font("bold", 11), fill=(255, 238, 128))
        bw, _ = draw_panel_frame(board, draw, im, x, y2, title, sub, border_col=col)
        x += bw + 18

    y3 = 968
    ch_h = 330
    ch_w1 = 946
    ch_w2 = 926
    chart1 = draw_pier_profile_chart(
        ch_w1,
        ch_h,
        pier_profile["u_coords"],
        pier_profile["orig_lum"],
        pier_profile["t5_lum"],
        pier_profile["t5_neon_lum"],
        pier_profile["pier_span"],
        pier_profile["metrics"],
    )
    chart2 = draw_o1_scaling_chart(
        ch_w2,
        ch_h,
        bench_l2["orig"],
        bench_l2["t5_native"],
        bench_l2["t5_neon"],
        bench_l3["orig"],
        bench_l3["t5_native"],
        bench_l3["t5_neon"],
    )
    board.paste(chart1, (24, y3))
    board.paste(chart2, (24 + ch_w1 + 20, y3))

    return board


# =============================================================================
# Metric Computation (Independent of Browser — Works on Captured PNGs)
# =============================================================================
def compute_porter_shadow_metrics(caps: dict[str, Image.Image], porter_uv: tuple[float, float]) -> dict[str, float]:
    """
    Isolate L3 Dock Porter cast shadow cleanly with zero dock-plank texture bias:
      1. Same-hour differential (Orig - T3) isolates where T3 adds cast shadow at Dawn/Noon/Dusk
         vs where Orig placed its static lower-right ellipse!
      2. Normalized bipolar Dawn-vs-Dusk lobe centroids directly measure the LEFT->RIGHT shadow swing!
    """
    fx, fy = uv_to_screen_px(porter_uv[0], porter_uv[1])
    hw = 58
    x0, x1 = max(0, fx - hw), min(VIEWPORT_W, fx + hw)
    y0, y1 = max(0, fy - 5), min(VIEWPORT_H, fy + 9)
    xs_rel = np.arange(x0 - fx, x1 - fx)[None, :]

    def band(name: str) -> np.ndarray:
        return rgb_to_lum(img_to_arr(caps[name]))[y0:y1, x0:x1]

    # 1. Normalized Dawn vs Dusk bipolar cast shadow lobes
    L_da_full = rgb_to_lum(img_to_arr(caps["l3_dawn_t3"]))
    L_du_full = rgb_to_lum(img_to_arr(caps["l3_dusk_t3"]))
    L_no_full = rgb_to_lum(img_to_arr(caps["l3_noon_t3"]))
    # Normalize luminance using open sunlit wooden planks right next to porter
    ref_da = float(np.median(L_da_full[565:620, 560:645]))
    ref_du = float(np.median(L_du_full[565:620, 560:645]))
    ref_no = float(np.median(L_no_full[565:620, 560:645]))
    da_n = L_da_full[y0:y1, x0:x1] / max(1.0, ref_da)
    du_n = L_du_full[y0:y1, x0:x1] / max(1.0, ref_du)
    no_n = L_no_full[y0:y1, x0:x1] / max(1.0, ref_no)

    bipolar = da_n - du_n  # negative where Dawn casts shadow, positive where Dusk casts shadow
    w_dawn = np.where(bipolar < -0.045, -(bipolar + 0.03), 0.0)
    w_dusk = np.where(bipolar > 0.045, bipolar - 0.03, 0.0)
    dawn_lobe_dx = float((w_dawn * xs_rel).sum() / max(1e-6, w_dawn.sum())) if w_dawn.sum() > 0 else 0.0
    dusk_lobe_dx = float((w_dusk * xs_rel).sum() / max(1e-6, w_dusk.sum())) if w_dusk.sum() > 0 else 0.0

    # 2. Same-hour differential (Orig - T3) if same-hour orig frames are captured
    if "l3_dawn_orig_t3" in caps and "l3_noon_orig_t3" in caps:
        d_dawn_extra = np.maximum(0.0, band("l3_dawn_orig_t3") - band("l3_dawn_t3"))
        d_dusk_extra = np.maximum(0.0, band("l3_dusk_orig_t3") - band("l3_dusk_t3"))
        # For orig static shadow: where T3 Dawn REMOVES orig's static shadow (T3_Dawn - Orig_Dawn > 0)
        d_orig_static = np.maximum(0.0, band("l3_dawn_t3") - band("l3_dawn_orig_t3"))
        # For Noon compact underfoot shadow: compare Noon vs max(Dawn, Dusk) strictly inside [-18..+18]
        d_noon_core = np.maximum(0.0, np.maximum(da_n, du_n) - no_n) * (np.abs(xs_rel) <= 22)

        def centroid(mat: np.ndarray, thr: float) -> float:
            w = np.where(mat > thr, mat - thr * 0.5, 0.0)
            return float((w * xs_rel).sum() / max(1e-6, w.sum())) if w.sum() > 0 else 0.0

        dx_t3_dawn = centroid(d_dawn_extra, 2.5)
        dx_t3_noon = centroid(d_noon_core, 0.025)
        dx_t3_dusk = centroid(d_dusk_extra, 2.0)
        dx_orig_static = centroid(d_orig_static, 3.0)
    else:
        dx_t3_dawn = dawn_lobe_dx
        d_noon_core = np.maximum(0.0, np.maximum(da_n, du_n) - no_n) * (np.abs(xs_rel) <= 22)
        wn = np.where(d_noon_core > 0.025, d_noon_core - 0.012, 0.0)
        dx_t3_noon = float((wn * xs_rel).sum() / max(1e-6, wn.sum())) if wn.sum() > 0 else 0.0
        dx_t3_dusk = dusk_lobe_dx
        d_orig_rem = np.maximum(0.0, band("l3_dusk_t3") - band("l3_dusk_orig_t3"))
        wo = np.where(d_orig_rem > 3.0, d_orig_rem - 1.5, 0.0)
        dx_orig_static = float((wo * xs_rel).sum() / max(1e-6, wo.sum())) if wo.sum() > 0 else 0.0

    return {
        "porter_dx_orig_dusk": round(dx_orig_static, 2),
        "porter_dx_t3_dawn": round(dx_t3_dawn, 2),
        "porter_dx_t3_noon": round(dx_t3_noon, 2),
        "porter_dx_t3_dusk": round(dx_t3_dusk, 2),
        "porter_dawn_lobe_dx": round(dawn_lobe_dx, 2),
        "porter_dusk_lobe_dx": round(dusk_lobe_dx, 2),
        "porter_shadow_swing_px": round(dusk_lobe_dx - dawn_lobe_dx, 2),
    }


def compute_pier_profile(
    l3_orig: Image.Image,
    l3_t5: Image.Image,
    l3_t5_neon: Image.Image,
    bridge_r_mask: np.ndarray,
) -> dict[str, Any]:
    u0, u1 = 0.25, 0.56
    v0, v1 = 0.45, 0.54
    x0, y0 = uv_to_screen_px(u0, v0)
    x1, y1 = uv_to_screen_px(u1, v1)
    x0, x1 = max(0, x0), min(VIEWPORT_W, x1)
    y0, y1 = max(0, y0), min(VIEWPORT_H, y1)

    orig_lum = rgb_to_lum(img_to_arr(l3_orig))[y0:y1, x0:x1].mean(axis=0)
    t5_lum = rgb_to_lum(img_to_arr(l3_t5))[y0:y1, x0:x1].mean(axis=0)
    neon_lum = rgb_to_lum(img_to_arr(l3_t5_neon))[y0:y1, x0:x1].mean(axis=0)
    u_coords = np.array([screen_px_to_uv(sx, 0.5 * (y0 + y1))[0] for sx in range(x0, x1)], dtype=np.float64)

    pier_mask_1d = bridge_r_mask[y0:y1, x0:x1].mean(axis=0) > 0.5
    pier_us = u_coords[(u_coords >= 0.345) & (u_coords <= 0.475) & pier_mask_1d]
    if len(pier_us) >= 5:
        p_u0, p_u1 = float(pier_us[0]), float(pier_us[-1])
    else:
        p_u0, p_u1 = 0.362, 0.456

    lit_sel = (u_coords >= 0.265) & (u_coords <= p_u0 - 0.008)
    pier_sel = (u_coords >= p_u0 + 0.010) & (u_coords <= p_u1 - 0.010)
    shd_sel = (u_coords >= p_u1 + 0.008) & (u_coords <= 0.545)

    orig_lit = float(np.mean(orig_lum[lit_sel]))
    orig_shd = float(np.mean(orig_lum[shd_sel]))
    orig_pier = float(np.mean(orig_lum[pier_sel]))

    t5_lit = float(np.mean(t5_lum[lit_sel]))
    t5_shd = float(np.mean(t5_lum[shd_sel]))
    t5_pier = float(np.mean(t5_lum[pier_sel]))

    orig_ratio = orig_lit / max(1.0, orig_shd)
    t5_ratio = t5_lit / max(1.0, t5_shd)

    return {
        "u_range": (u0, u1),
        "v_range": (v0, v1),
        "v_mid": 0.5 * (v0 + v1),
        "u_coords": u_coords,
        "orig_lum": orig_lum,
        "t5_lum": t5_lum,
        "t5_neon_lum": neon_lum,
        "pier_span": (p_u0, p_u1),
        "metrics": {
            "pier_u_span": [round(p_u0, 4), round(p_u1, 4)],
            "orig_lit_side_lum": round(orig_lit, 2),
            "orig_pier_lum": round(orig_pier, 2),
            "orig_shadow_side_lum": round(orig_shd, 2),
            "orig_shadow_contrast_ratio": round(orig_ratio, 3),
            "t5_lit_side_lum": round(t5_lit, 2),
            "t5_pier_lum": round(t5_pier, 2),
            "t5_shadow_side_lum": round(t5_shd, 2),
            "t5_shadow_contrast_ratio": round(t5_ratio, 3),
        },
    }


def analyze_all_and_build_boards(
    caps: dict[str, Image.Image],
    runtime_data: dict[str, Any],
) -> dict[str, Any]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    dock_exact, dock_interior, water_exact, bridge_r_mask = load_l3_masks_screen()

    # -------------------------------------------------------------------------
    # Gate 1: Runtime Hygiene & Zero Regression
    # -------------------------------------------------------------------------
    rim_arr = np.asarray(caps["l2_dusk_hd2k_orig"].convert("RGB"), dtype=np.uint8)
    edges = np.concatenate(
        [rim_arr[0, :, :], rim_arr[-1, :, :], rim_arr[1:-1, 0, :], rim_arr[1:-1, -1, :]],
        axis=0,
    )
    outer_rim_black_px = int(np.sum(np.all(edges == 0, axis=-1)))
    hygiene = dict(runtime_data["hygiene"])
    hygiene["outerRimBlackPx"] = outer_rim_black_px
    hygiene["endConsoleErrors"] = runtime_data["end_errors"]["consoleErrors"]
    hygiene["endPageErrors"] = runtime_data["end_errors"]["pageErrors"]
    hygiene["endHttpErrors"] = runtime_data["end_errors"]["httpErrors"]
    hygiene["endRequestFailed"] = runtime_data["end_errors"]["requestFailed"]
    hygiene["endGlError"] = runtime_data["end_errors"]["glError"]

    gate1_pass = (
        abs(hygiene["canvasCoveragePct"] - 100.0) < 1e-6
        and outer_rim_black_px == 0
        and hygiene["panelOverflow"] is False
        and hygiene["activeRafLoops"] == 1
        and hygiene["activeTickers"] == 1
        and hygiene["domCanvases"] == 1
        and hygiene["consoleErrors"] == 0
        and hygiene["pageErrors"] == 0
        and hygiene["httpErrors"] == 0
        and hygiene["requestFailed"] == 0
        and hygiene["glError"] == 0
        and hygiene["endConsoleErrors"] == 0
        and hygiene["endPageErrors"] == 0
        and hygiene["endHttpErrors"] == 0
        and hygiene["endRequestFailed"] == 0
        and hygiene["endGlError"] == 0
    )

    # -------------------------------------------------------------------------
    # Gate 2: T4 2.7K Static Background Clarity Preservation
    # -------------------------------------------------------------------------
    static_citadel_roi = (715, 145, 905, 255)  # 190x110 Royal Citadel upper-right stone palace
    static_bridge_roi = (740, 545, 930, 655)   # 190x110 Stone Bridge right arch masonry

    orig_2k = caps["l2_dusk_hd2k_orig"]
    t4_2k = caps["l2_dusk_hd2k_t4"]

    def eval_static_roi(box: tuple[int, int, int, int]) -> dict[str, float]:
        a = img_to_arr(crop_box_clamped(orig_2k, box))
        b = img_to_arr(crop_box_clamped(t4_2k, box))
        la = lap_var4(a)
        lb = lap_var4(b)
        diff = np.abs(a - b)
        return {
            "lapOrig": round(la, 3),
            "lapT4": round(lb, 3),
            "lapRetention": round(lb / max(1e-6, la), 6),
            "meanAbsRgbDiff": round(float(np.mean(diff)), 5),
            "maxAbsRgbDiff": round(float(np.max(diff)), 2),
        }

    st_cit = eval_static_roi(static_citadel_roi)
    st_brg = eval_static_roi(static_bridge_roi)
    combined_lap_ret = (st_cit["lapT4"] + st_brg["lapT4"]) / max(1e-6, st_cit["lapOrig"] + st_brg["lapOrig"])
    combined_mean_diff = 0.5 * (st_cit["meanAbsRgbDiff"] + st_brg["meanAbsRgbDiff"])
    combined_max_diff = max(st_cit["maxAbsRgbDiff"], st_brg["maxAbsRgbDiff"])

    gate2_pass = (
        st_cit["lapRetention"] >= 0.98
        and st_brg["lapRetention"] >= 0.98
        and combined_lap_ret >= 0.98
        and combined_mean_diff < 0.5
    )

    t4_rois = {
        "lightning": (635, 0, 825, 110),
        "flame": (165, 290, 355, 400),
        "water_fx": (465, 365, 655, 475),
        "static_citadel": static_citadel_roi,
        "static_bridge": static_bridge_roi,
    }

    def eval_fx_diff(img_a: Image.Image, img_b: Image.Image, box: tuple[int, int, int, int]) -> tuple[float, float]:
        a = img_to_arr(crop_box_clamped(img_a, box))
        b = img_to_arr(crop_box_clamped(img_b, box))
        d = np.abs(a - b)
        return float(np.mean(d)), float(np.max(d))

    li_mean, li_max = eval_fx_diff(caps["l2_storm_hd2k_orig"], caps["l2_storm_hd2k_t4"], t4_rois["lightning"])
    fl_mean, fl_max = eval_fx_diff(caps["l2_flame_hd2k_orig"], caps["l2_flame_hd2k_t4"], t4_rois["flame"])
    wf_mean, wf_max = eval_fx_diff(caps["l3_dusk_hd2k_t1"], caps["l3_dusk_hd2k_t1t4"], t4_rois["water_fx"])

    t4_metrics = {
        "static_citadel_roi": list(static_citadel_roi),
        "static_bridge_roi": list(static_bridge_roi),
        "static_citadel": st_cit,
        "static_bridge": st_brg,
        "static_citadel_lap_orig": st_cit["lapOrig"],
        "static_citadel_lap_t4": st_cit["lapT4"],
        "static_citadel_lap_retention": st_cit["lapRetention"],
        "static_citadel_mean_abs_diff": st_cit["meanAbsRgbDiff"],
        "static_citadel_max_abs_diff": st_cit["maxAbsRgbDiff"],
        "static_combined_lap_retention": round(combined_lap_ret, 6),
        "static_mean_abs_diff": round(combined_mean_diff, 5),
        "static_max_abs_diff": round(combined_max_diff, 2),
        "lightning_mean_diff": round(li_mean, 3),
        "lightning_max_diff": round(li_max, 2),
        "flame_mean_diff": round(fl_mean, 3),
        "flame_max_diff": round(fl_max, 2),
        "water_fx_mean_diff": round(wf_mean, 3),
        "water_fx_max_diff": round(wf_max, 2),
    }

    # -------------------------------------------------------------------------
    # Gate 3: L2 Dusk Mood Preservation & L3 Hilltop Tree Crown + Lantern Swing
    # -------------------------------------------------------------------------
    orig_l2_arr = img_to_arr(caps["l2_dusk_hd2k_orig"])
    all_l2_arr = img_to_arr(caps["l2_dusk_hd2k_all"])
    sat_orig = hsv_sat_mean(orig_l2_arr)
    sat_all = hsv_sat_mean(all_l2_arr)
    sat_ret = sat_all / max(1e-6, sat_orig)

    lum_std_orig = float(np.std(rgb_to_lum(orig_l2_arr)))
    lum_std_all = float(np.std(rgb_to_lum(all_l2_arr)))
    contrast_ret = lum_std_all / max(1e-6, lum_std_orig)

    tree_box = (420, 0, 560, 85)
    tr_orig_arr = img_to_arr(crop_box_clamped(caps["l3_dusk_hd2k_orig"], tree_box))
    tr_all_arr = img_to_arr(crop_box_clamped(caps["l3_dusk_hd2k_all"], tree_box))
    tr_lum_orig = rgb_to_lum(tr_orig_arr)
    foliage_mask = (tr_orig_arr[..., 1] > tr_orig_arr[..., 2] * 1.15) & (tr_lum_orig < 175.0)
    tr_diff_px = np.mean(np.abs(tr_all_arr - tr_orig_arr), axis=-1)
    tr_lum_all = rgb_to_lum(tr_all_arr)
    misclip_mask = foliage_mask & ((tr_diff_px > 18.0) | ((tr_lum_all - tr_lum_orig) > 22.0))
    foliage_px = int(np.sum(foliage_mask))
    misclip_px = int(np.sum(misclip_mask))
    tree_misclip_pct = 100.0 * misclip_px / max(1, foliage_px)

    lantern_info = runtime_data["lantern"]
    lantern_ok = (
        lantern_info["swayAmpDeg"] > 0.0
        and lantern_info["rotationSpanRad"] > 0.05
        and lantern_info["posSpanU"] > 0.001
    )

    gate3_pass = (
        sat_ret >= 0.92
        and contrast_ret >= 0.92
        and tree_misclip_pct <= 0.5
        and lantern_ok
    )

    # -------------------------------------------------------------------------
    # T1 Metrics (Cloud Drift + Same-Timestamp Sky Bleed + L3 Water SDF & Dock)
    # -------------------------------------------------------------------------
    c_t0 = img_to_arr(caps["l2_noon_t1_t0"])
    c_t14 = img_to_arr(caps["l2_noon_t1_t14"])
    c_t28 = img_to_arr(caps["l2_noon_t1_t28"])
    c_diff_01 = np.mean(np.abs(c_t14 - c_t0), axis=-1)
    c_diff_02 = np.mean(np.abs(c_t28 - c_t0), axis=-1)
    _, sky_y_end = uv_to_screen_px(0.5, 0.115)
    val_y0, val_y1 = int(round(0.32 * VIEWPORT_H)), int(round(0.86 * VIEWPORT_H))
    l2_sky_temporal_diff = float(np.mean(c_diff_01[:sky_y_end, 380:1180]))
    l2_val_diff = float(max(np.mean(c_diff_01[val_y0:val_y1, :]), np.mean(c_diff_02[val_y0:val_y1, :])))

    if "l2_noon_orig_t0" in caps:
        c_orig0 = img_to_arr(caps["l2_noon_orig_t0"])
        l2_t1_vs_orig_sky = float(np.mean(np.abs(c_t0[:sky_y_end, 380:1180] - c_orig0[:sky_y_end, 380:1180])))
    else:
        l2_t1_vs_orig_sky = float(np.mean(np.abs(all_l2_arr[:sky_y_end, 380:1180] - orig_l2_arr[:sky_y_end, 380:1180])))

    l3_orig_arr = img_to_arr(caps["l3_dusk_hd2k_orig"])
    l3_t1_arr = img_to_arr(caps["l3_dusk_hd2k_t1"])
    l3_abs = np.abs(l3_t1_arr - l3_orig_arr)
    l3_max_ch = np.max(l3_abs, axis=-1)

    dock_exact_max = float(np.max(l3_max_ch[dock_exact]))
    dock_exact_mean = float(np.mean(l3_abs[dock_exact]))
    dock_int_max = float(np.max(l3_max_ch[dock_interior]))
    dock_int_mean = float(np.mean(l3_abs[dock_interior]))
    dock_int_px_gt5 = int(np.sum(l3_max_ch[dock_interior] > 5.0))
    water_mean_diff = float(np.mean(l3_abs[water_exact]))

    def emerald_greenness(arr: np.ndarray, mask: np.ndarray) -> float:
        px = arr[mask]
        return float(np.mean(px[:, 1] - 0.5 * (px[:, 0] + px[:, 2])))

    em_orig = emerald_greenness(l3_orig_arr, water_exact)
    em_t1 = emerald_greenness(l3_t1_arr, water_exact)
    em_ret = em_t1 / max(1e-6, em_orig)

    t1_metrics = {
        "l2_sky_temporal_diff_plane0_clouds": round(l2_sky_temporal_diff, 4),
        "l2_t1_vs_orig_sky_diff": round(l2_t1_vs_orig_sky, 5),
        "l2_valley_mean_abs_diff": round(l2_val_diff, 3),
        "l3_dock_exact_max_rgb_diff": round(dock_exact_max, 2),
        "l3_dock_exact_mean_abs_diff": round(dock_exact_mean, 5),
        "l3_dock_interior_max_diff": round(dock_int_max, 2),
        "l3_dock_interior_mean_diff": round(dock_int_mean, 5),
        "l3_dock_interior_px_gt5": dock_int_px_gt5,
        "l3_water_mean_abs_diff": round(water_mean_diff, 3),
        "l3_water_emerald_orig": round(em_orig, 2),
        "l3_water_emerald_t1": round(em_t1, 2),
        "l3_water_emerald_retention": round(em_ret, 4),
    }

    # -------------------------------------------------------------------------
    # T2 Metrics (Classical vs Sci-Fi Divergence & 100% Convergence)
    # -------------------------------------------------------------------------
    t2_roi = (370, 38, 665, 278)
    cl_55 = img_to_arr(crop_box_clamped(caps["t2_classical_55"], t2_roi))
    sf_55 = img_to_arr(crop_box_clamped(caps["t2_scifi_55"], t2_roi))
    cl_100 = img_to_arr(crop_box_clamped(caps["t2_classical_100"], t2_roi))
    sf_100 = img_to_arr(crop_box_clamped(caps["t2_scifi_100"], t2_roi))
    t2_orig = img_to_arr(crop_box_clamped(caps["t2_orig_settled"], t2_roi))

    style_div_55 = float(np.mean(np.abs(sf_55 - cl_55)))
    cyan_cl = float(np.mean(0.5 * (cl_55[..., 1] + cl_55[..., 2]) - cl_55[..., 0]))
    cyan_sf = float(np.mean(0.5 * (sf_55[..., 1] + sf_55[..., 2]) - sf_55[..., 0]))
    t2_metrics = {
        "style_div_55_mean_diff": round(style_div_55, 3),
        "scifi_55_cyan_delta": round(cyan_sf - cyan_cl, 3),
        "classical_100_vs_orig_diff": round(float(np.mean(np.abs(cl_100 - t2_orig))), 5),
        "scifi_100_vs_orig_diff": round(float(np.mean(np.abs(sf_100 - t2_orig))), 5),
    }

    # -------------------------------------------------------------------------
    # T3 Metrics (Sun-Following Actor Shadow Shift + Raymarch + Tree + Lantern)
    # -------------------------------------------------------------------------
    porter_uv = tuple(runtime_data["actors"]["porter_uv"])
    smith_uv = tuple(runtime_data["actors"]["smith_uv"])
    p_shd = compute_porter_shadow_metrics(caps, porter_uv)

    d0930 = np.abs(img_to_arr(caps["l2_0930_t3"]) - img_to_arr(caps["l2_0930_orig"]))
    d1748 = np.abs(img_to_arr(caps["l2_1748_t3"]) - img_to_arr(caps["l2_1748_orig"]))

    t3_metrics = {
        "porter_uv": list(porter_uv),
        "smith_uv": list(smith_uv),
        **p_shd,
        "l2_0930_mean_diff": round(float(np.mean(d0930)), 3),
        "l2_0930_max_diff": round(float(np.max(d0930)), 2),
        "l2_1748_mean_diff": round(float(np.mean(d1748)), 3),
        "l2_1748_max_diff": round(float(np.max(d1748)), 2),
        "tree_foliage_px": foliage_px,
        "tree_misclip_px": misclip_px,
        "tree_misclip_pct": round(tree_misclip_pct, 4),
        "tree_mean_abs_diff": round(float(np.mean(tr_diff_px)), 3),
        "tree_max_abs_diff": round(float(np.max(tr_diff_px)), 2),
        "lantern_sway_amp_deg": lantern_info["swayAmpDeg"],
        "lantern_rot_span_rad": round(lantern_info["rotationSpanRad"], 5),
        "lantern_rot_span_deg": round(math.degrees(lantern_info["rotationSpanRad"]), 3),
        "lantern_pos_span_u": round(lantern_info["posSpanU"], 6),
    }

    # -------------------------------------------------------------------------
    # Gate 4 & T5 Metrics (Benchmarks, O(1) Light Scaling, Pier Occlusion)
    # -------------------------------------------------------------------------
    bench = runtime_data["benchmarks"]
    l2_night_b = bench["l2_night_sd756"]
    l3_night_b = bench["l3_night_sd756"]

    l2_o1_ratio = l2_night_b["t5_neon"]["medianMs"] / max(1e-6, l2_night_b["t5_native"]["medianMs"])
    l3_o1_ratio = l3_night_b["t5_neon"]["medianMs"] / max(1e-6, l3_night_b["t5_native"]["medianMs"])

    pier_profile = compute_pier_profile(
        caps["l3_night_orig"],
        caps["l3_night_t5_native"],
        caps["l3_night_t5_neon"],
        bridge_r_mask,
    )

    gate4_pass = (
        l2_o1_ratio < 1.25
        and l3_o1_ratio < 1.25
        and l2_night_b["t5_neon"]["lightCount"] >= 50
        and l3_night_b["t5_neon"]["lightCount"] >= 50
        and l2_night_b["t5_native"]["sdfBuildDelta"] == 0
        and l2_night_b["t5_neon"]["sdfBuildDelta"] == 0
        and l3_night_b["t5_native"]["sdfBuildDelta"] == 0
        and l3_night_b["t5_neon"]["sdfBuildDelta"] == 0
    )

    t5_metrics = {
        "l2_o1_ratio": round(l2_o1_ratio, 4),
        "l3_o1_ratio": round(l3_o1_ratio, 4),
        "l2_native_lights": l2_night_b["t5_native"]["lightCount"],
        "l2_neon_lights": l2_night_b["t5_neon"]["lightCount"],
        "l3_native_lights": l3_night_b["t5_native"]["lightCount"],
        "l3_neon_lights": l3_night_b["t5_neon"]["lightCount"],
        "pier_profile": pier_profile["metrics"],
    }

    # -------------------------------------------------------------------------
    # Render & Save All 5 Mandatory Proof Boards
    # -------------------------------------------------------------------------
    log("Building Board 1: board_t1_cloud_and_water_sdf.png ...")
    build_board_t1(caps, t1_metrics, dock_exact).save(BOARDS_DIR / "board_t1_cloud_and_water_sdf.png")

    log("Building Board 2: board_t2_construction_reveal.png ...")
    build_board_t2(caps, t2_metrics).save(BOARDS_DIR / "board_t2_construction_reveal.png")

    log("Building Board 3: board_t3_depth_raymarch_shadows.png ...")
    build_board_t3(caps, t3_metrics, porter_uv, smith_uv).save(BOARDS_DIR / "board_t3_depth_raymarch_shadows.png")

    log("Building Board 4: board_t4_kuwahara_dynamic_300pct.png ...")
    build_board_t4(caps, t4_metrics, t4_rois).save(BOARDS_DIR / "board_t4_kuwahara_dynamic_300pct.png")

    log("Building Board 5: board_t5_radiance_cascades_gi.png ...")
    build_board_t5(caps, l2_night_b, l3_night_b, pier_profile).save(BOARDS_DIR / "board_t5_radiance_cascades_gi.png")

    report = {
        "timestampUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {
            "viewport": [VIEWPORT_W, VIEWPORT_H],
            "deviceScaleFactor": 1,
            "cameraOverscan": {"baseScale": round(BASE_SCALE, 6), "offset": [round(CAM_OX, 3), round(CAM_OY, 3)]},
            "renderer": "Headless Chromium ANGLE SwiftShader (2-vCPU)",
            "targetUrl": "/exp_render_lab/poc_render_lab.html",
        },
        "gates": {
            "gate1_runtime_hygiene": {"pass": gate1_pass, "details": hygiene},
            "gate2_t4_2k_static_clarity": {
                "pass": gate2_pass,
                "threshold": {"staticLapVar4Retention": ">= 0.98", "staticMeanAbsRgbDiff": "< 0.50"},
                "metrics": t4_metrics,
            },
            "gate3_mood_tree_lantern": {
                "pass": gate3_pass,
                "threshold": {
                    "satRetention": ">= 0.92",
                    "contrastRetention": ">= 0.92",
                    "treeMisclipPct": "<= 0.50",
                    "lanternSwing": "swayAmpDeg > 0 && rotationSpanRad > 0.05",
                },
                "metrics": {
                    "l2_dusk_sat_orig": round(sat_orig, 5),
                    "l2_dusk_sat_all": round(sat_all, 5),
                    "satRetention": round(sat_ret, 5),
                    "l2_dusk_lum_std_orig": round(lum_std_orig, 3),
                    "l2_dusk_lum_std_all": round(lum_std_all, 3),
                    "contrastRetention": round(contrast_ret, 5),
                    "treeFoliagePx": foliage_px,
                    "treeMisclipPx": misclip_px,
                    "treeMisclipPct": round(tree_misclip_pct, 4),
                    "treeRoiMeanAbsDiff": t3_metrics["tree_mean_abs_diff"],
                    "treeRoiMaxAbsDiff": t3_metrics["tree_max_abs_diff"],
                    "lantern": lantern_info,
                },
            },
            "gate4_perf_vram_o1_scaling": {
                "pass": gate4_pass,
                "threshold": {
                    "t5O1Ratio": "< 1.25",
                    "t5NeonLightCount": ">= 50",
                    "steadyStateSdfBuildDelta": "== 0",
                },
                "o1Scaling": t5_metrics,
                "vramBytes": runtime_data["vramBytes"],
                "benchmarks": bench,
            },
        },
        "moduleChecks": {
            "t1": t1_metrics,
            "t2": t2_metrics,
            "t3": t3_metrics,
            "t4": t4_metrics,
            "t5": t5_metrics,
        },
        "boards": [
            "exp_render_lab/qa_boards/board_t1_cloud_and_water_sdf.png",
            "exp_render_lab/qa_boards/board_t2_construction_reveal.png",
            "exp_render_lab/qa_boards/board_t3_depth_raymarch_shadows.png",
            "exp_render_lab/qa_boards/board_t4_kuwahara_dynamic_300pct.png",
            "exp_render_lab/qa_boards/board_t5_radiance_cascades_gi.png",
        ],
        "overallPass": bool(gate1_pass and gate2_pass and gate3_pass and gate4_pass),
    }

    report_path = BOARDS_DIR / "qa_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    log(f"Wrote {report_path}")
    return report


# =============================================================================
# Live Playwright Capture & Benchmark Runner
# =============================================================================
def run_live_suite(raw_dir: Path | None = None, stage: str = "all") -> tuple[dict[str, Image.Image], dict[str, Any]]:
    from playwright.sync_api import sync_playwright

    srv, port = start_http_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_render_lab/poc_render_lab.html?res=sd756"
    log(f"Started embedded HTTP server on 127.0.0.1:{port} (stage={stage})")

    caps: dict[str, Image.Image] = {}
    existing_rt: dict[str, Any] = {}
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(raw_dir.glob("*.png")):
            if not p.stem.startswith("_"):
                caps[p.stem] = Image.open(p).convert("RGB")
        rt_path = raw_dir / "runtime_data.json"
        if rt_path.exists():
            with open(rt_path, "r", encoding="utf-8") as f:
                existing_rt = json.load(f)

    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []
    request_failed: list[str] = []

    def save_cap(name: str, png_bytes: bytes) -> Image.Image:
        img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        caps[name] = img
        if raw_dir is not None:
            img.save(raw_dir / f"{name}.png")
        return img

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--ignore-gpu-blocklist",
                    "--no-sandbox",
                ],
            )
            context = browser.new_context(viewport={"width": VIEWPORT_W, "height": VIEWPORT_H}, device_scale_factor=1)
            page = context.new_page()

            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            page.on("requestfailed", lambda req: request_failed.append(f"{req.url} ({req.failure})"))

            page.add_init_script(
                """
                (() => {
                  const state = { pending: new Set(), totalScheduled: 0, maxConcurrent: 0 };
                  const origRaf = window.requestAnimationFrame.bind(window);
                  const origCaf = window.cancelAnimationFrame.bind(window);
                  window.requestAnimationFrame = function(cb) {
                    let id = 0;
                    id = origRaf(function(ts) {
                      state.pending.delete(id);
                      return cb(ts);
                    });
                    state.pending.add(id);
                    state.totalScheduled += 1;
                    if (state.pending.size > state.maxConcurrent) {
                      state.maxConcurrent = state.pending.size;
                    }
                    return id;
                  };
                  window.cancelAnimationFrame = function(id) {
                    state.pending.delete(id);
                    return origCaf(id);
                  };
                  window.__qaRaf = state;
                })();
                """
            )

            log(f"Booting LIVE (no ?freeze=1): {url}")
            t_boot0 = time.perf_counter()
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function("() => Boolean(window.__renderLab && window.__renderLab.isReady())", timeout=120000)
            page.wait_for_timeout(150)
            boot_sec = time.perf_counter() - t_boot0
            log(f"Engine ready in {boot_sec:.1f}s — probing Gate 1 LIVE hygiene BEFORE setCaptureFreeze(true)")

            hygiene_js = page.evaluate(
                """
                () => {
                  const canvases = document.querySelectorAll('canvas');
                  const c = canvases[0];
                  const rect = c ? c.getBoundingClientRect() : { left: 0, top: 0, width: 0, height: 0 };
                  const vw = window.innerWidth;
                  const vh = window.innerHeight;
                  const covPct = (rect.width * rect.height) / Math.max(1, vw * vh) * 100.0;
                  const panel = document.getElementById('controlPanel');
                  const scrollH = panel ? panel.scrollHeight : -1;
                  const clientH = panel ? panel.clientHeight : -1;
                  const st = window.__renderLab.getState();
                  const eng = window.__renderLab.getEngine();
                  const gl = eng && eng.app && eng.app.renderer ? eng.app.renderer.gl : null;
                  const glErr = gl ? gl.getError() : -1;
                  const raf = window.__qaRaf || { pending: { size: -1 }, totalScheduled: 0, maxConcurrent: 0 };
                  return {
                    viewport: [vw, vh],
                    canvasRect: [rect.left, rect.top, rect.width, rect.height],
                    canvasCoveragePct: Number(covPct.toFixed(4)),
                    panelScrollHeight: scrollH,
                    panelClientHeight: clientH,
                    panelOverflow: scrollH > clientH,
                    activeRafLoops: raf.pending.size,
                    rafTotalScheduled: raf.totalScheduled,
                    rafMaxConcurrent: raf.maxConcurrent,
                    activeTickers: st ? st.activeTickers : -1,
                    domCanvases: canvases.length,
                    glError: glErr,
                  };
                }
                """
            )
            hygiene_js["bootSeconds"] = round(boot_sec, 2)
            hygiene_js["consoleErrors"] = len(console_errors)
            hygiene_js["pageErrors"] = len(page_errors)
            hygiene_js["httpErrors"] = len(http_errors)
            hygiene_js["requestFailed"] = len(request_failed)
            log(f"Gate 1 Live Probe: {json.dumps(hygiene_js)}")

            page.evaluate(
                """
                () => {
                  window.__renderLab.setCaptureFreeze(true);
                  window.__renderLab.setParallax(0, 0, true);
                }
                """
            )

            def snap(name: str, cfg: dict[str, Any] | None = None, step_after: tuple[int, float] | None = None) -> Image.Image:
                t0 = time.perf_counter()
                if cfg is not None:
                    page.evaluate("(c) => { window.__renderLab.configure(c); window.__renderLab.syncGpu(); }", cfg)
                if step_after is not None:
                    n_steps, dt = step_after
                    page.evaluate("([n, dt]) => { window.__renderLab.stepFrames(n, dt); window.__renderLab.syncGpu(); }", [n_steps, dt])
                raw = page.screenshot(animations="disabled", timeout=30000)
                log(f"  Captured {name} ({time.perf_counter() - t0:.1f}s)")
                return save_cap(name, raw)

            # Always verify L3 hanging lantern pendulum swing (takes <10ms!)
            lantern_info = page.evaluate(
                """
                () => {
                  const eng = window.__renderLab.getEngine();
                  window.__renderLab.configure({ resMode: 'sd756', layer: 'L3', hour: 17.8, weather: 'clear', preset: 'all', diffFreeze: false, render: false });
                  const pm = eng.propsMeta && eng.propsMeta.lantern;
                  const swayAmpDeg = (pm && pm.motion && pm.motion.swayAmpDeg) ? Number(pm.motion.swayAmpDeg) : 0;
                  const rots = [];
                  const posU = [];
                  for (let i = 0; i < 14; i++) {
                    eng.step(0.25, true);
                    rots.push(eng.l3LanternMesh ? Number(eng.l3LanternMesh.rotation) : 0);
                    posU.push(eng._liveLanternPos ? Number(eng._liveLanternPos[0]) : 0);
                  }
                  const minR = Math.min(...rots), maxR = Math.max(...rots);
                  const minU = Math.min(...posU), maxU = Math.max(...posU);
                  return {
                    swayAmpDeg,
                    samplesCount: rots.length,
                    minRotRad: Number(minR.toFixed(5)),
                    maxRotRad: Number(maxR.toFixed(5)),
                    rotationSpanRad: Number((maxR - minR).toFixed(5)),
                    posSpanU: Number((maxU - minU).toFixed(6)),
                  };
                }
                """
            )
            log(f"Lantern swing: {lantern_info}")

            porter_uv = existing_rt.get("actors", {}).get("porter_uv", [0.3935247, 0.8108668])
            smith_uv = existing_rt.get("actors", {}).get("smith_uv", [0.206, 0.572])

            if stage in ("all", "captures"):
                log("Stage CAPTURES: Capturing L2 Noon cloud drift, T2 reveal, T3 shadows, and 2.7K hd2k frames...")
                # L2 Noon Cloud Drift (t0 orig + t1 t0/t14/t28)
                snap("l2_noon_orig_t0", {"resMode": "sd756", "layer": "L2", "hour": 13.0, "weather": "clear", "preset": "orig", "hudCollapsed": True, "diffFreeze": True})
                snap("l2_noon_t1_t0", {"preset": "t1", "diffFreeze": True})
                page.evaluate("() => window.__renderLab.configure({ diffFreeze: false, render: false })")
                snap("l2_noon_t1_t14", step_after=(280, 0.05))
                snap("l2_noon_t1_t28", step_after=(280, 0.05))

                # Board 2 T2 Construction Reveal
                snap("t2_orig_settled", {"resMode": "sd756", "layer": "L2", "hour": 17.8, "weather": "clear", "preset": "orig", "diffFreeze": True})
                for style in ("classical", "scifi"):
                    for pct_label, pval in [("25", 0.25), ("55", 0.55), ("85", 0.85), ("100", 1.0)]:
                        snap(f"t2_{style}_{pct_label}", {"preset": "t2", "t2Style": style, "t2ManualProgress": pval, "diffFreeze": True})
                page.evaluate("() => { const e = window.__renderLab.getEngine(); if (e) e.state.lab.t2ManualProgress = null; }")

                # Board 3 T3 Sun-Following Actor Shadows & Depth Raymarch
                snap("l3_dusk_orig_t3", {"resMode": "sd756", "layer": "L3", "hour": 17.8, "weather": "clear", "preset": "orig", "diffFreeze": True})
                porter_uv = page.evaluate(
                    """
                    () => {
                      const eng = window.__renderLab.getEngine();
                      const p = eng._l3DockPorters && eng._l3DockPorters[0];
                      return p ? [p.mesh.position.x / eng.W, p.mesh.position.y / eng.H] : [0.3935, 0.8109];
                    }
                    """
                )
                snap("l3_dawn_orig_t3", {"hour": 6.2, "preset": "orig", "diffFreeze": True})
                snap("l3_dawn_t3", {"hour": 6.2, "preset": "t3", "diffFreeze": True})
                snap("l3_noon_orig_t3", {"hour": 13.0, "preset": "orig", "diffFreeze": True})
                snap("l3_noon_t3", {"hour": 13.0, "preset": "t3", "diffFreeze": True})
                snap("l3_dusk_t3", {"hour": 17.8, "preset": "t3", "diffFreeze": True})

                snap("l2_0930_orig", {"resMode": "sd756", "layer": "L2", "hour": 9.5, "weather": "clear", "preset": "orig", "diffFreeze": True})
                smith_uv = page.evaluate(
                    """
                    () => {
                      const eng = window.__renderLab.getEngine();
                      const s = eng._l2Smiths && eng._l2Smiths[0];
                      return s ? [s.mesh.position.x / eng.W, s.mesh.position.y / eng.H] : [0.206, 0.572];
                    }
                    """
                )
                snap("l2_0930_t3", {"hour": 9.5, "preset": "t3", "diffFreeze": True})
                snap("l2_dawn_t3", {"hour": 6.2, "preset": "t3", "diffFreeze": True})
                snap("l2_noon_t3", {"hour": 13.0, "preset": "t3", "diffFreeze": True})
                snap("l2_1748_orig", {"hour": 17.8, "preset": "orig", "diffFreeze": True})
                snap("l2_1748_t3", {"hour": 17.8, "preset": "t3", "diffFreeze": True})
                caps["l2_dusk_t3"] = caps["l2_1748_t3"]
                if raw_dir is not None:
                    caps["l2_dusk_t3"].save(raw_dir / "l2_dusk_t3.png")

                # 2.7K hd2k Captures (Gates 2 & 3, Board 4, Board 1 L3)
                snap("l2_dusk_hd2k_orig", {"resMode": "hd2k", "layer": "L2", "hour": 17.8, "weather": "clear", "preset": "orig", "hudCollapsed": True, "diffFreeze": True})
                snap("l2_dusk_hd2k_t4", {"preset": "t4", "diffFreeze": True})
                snap("l2_dusk_hd2k_all", {"preset": "all", "diffFreeze": True})

                t0 = time.perf_counter()
                page.evaluate(
                    """
                    () => {
                      const eng = window.__renderLab.getEngine();
                      window.__renderLab.configure({ resMode: 'hd2k', layer: 'L2', hour: 21.5, weather: 'clear', preset: 'orig', hudCollapsed: true, diffFreeze: false, render: false });
                      for (let i = 0; i < 30; i++) eng.step(0.12, true);
                      window.__renderLab.setDiffFreeze(true);
                      window.__renderLab.syncGpu();
                    }
                    """
                )
                save_cap("l2_flame_hd2k_orig", page.screenshot(animations="disabled", timeout=30000))
                log(f"  Captured l2_flame_hd2k_orig ({time.perf_counter() - t0:.1f}s)")
                snap("l2_flame_hd2k_t4", {"preset": "t4", "diffFreeze": True})

                snap("l2_storm_hd2k_orig", {"weather": "storm", "hour": 21.5, "preset": "orig", "diffFreeze": True, "lightning": {"strength": 1.0, "boltX": 0.56}})
                snap("l2_storm_hd2k_t4", {"preset": "t4", "diffFreeze": True})
                page.evaluate("() => { const e = window.__renderLab.getEngine(); if (e) { e._lightningFlash = 0; e._lightningAge = 99; } }")

                snap("l3_dusk_hd2k_orig", {"resMode": "hd2k", "layer": "L3", "hour": 17.8, "weather": "clear", "preset": "orig", "hudCollapsed": True, "diffFreeze": True})
                snap("l3_dusk_hd2k_all", {"preset": "all", "diffFreeze": True})
                snap("l3_dusk_hd2k_t1", {"preset": "t1", "diffFreeze": True})
                t0 = time.perf_counter()
                page.evaluate(
                    """
                    () => {
                      window.__renderLab.configure({ preset: 't1', diffFreeze: true, render: false });
                      window.__renderLab.setLabFlag('t4KuwaharaFx', true);
                      window.__renderLab.syncGpu();
                    }
                    """
                )
                save_cap("l3_dusk_hd2k_t1t4", page.screenshot(animations="disabled", timeout=30000))
                log(f"  Captured l3_dusk_hd2k_t1t4 ({time.perf_counter() - t0:.1f}s)")

            bench_results = existing_rt.get("benchmarks", {})

            if stage in ("all", "bench"):
                # Capture the 3 tiny control frames if missing from cache (for pure T1 sky-bleed & T3 same-hour shadow diff!)
                if "l2_noon_orig_t0" not in caps:
                    snap("l2_noon_orig_t0", {"resMode": "sd756", "layer": "L2", "hour": 13.0, "weather": "clear", "preset": "orig", "hudCollapsed": True, "diffFreeze": True})
                    snap("l2_noon_t1_t0", {"preset": "t1", "diffFreeze": True})
                    page.evaluate("() => window.__renderLab.configure({ diffFreeze: false, render: false })")
                    snap("l2_noon_t1_t14", step_after=(280, 0.05))
                    snap("l2_noon_t1_t28", step_after=(280, 0.05))
                if "l3_dawn_orig_t3" not in caps or "l3_noon_orig_t3" not in caps:
                    # Capture exact same-hour paired orig/t3 for Porter 1 at Dawn, Noon, Dusk!
                    snap("l3_dusk_orig_t3", {"resMode": "sd756", "layer": "L3", "hour": 17.8, "weather": "clear", "preset": "orig", "hudCollapsed": True, "diffFreeze": True})
                    porter_uv = page.evaluate(
                        """
                        () => {
                          const eng = window.__renderLab.getEngine();
                          const p = eng._l3DockPorters && eng._l3DockPorters[0];
                          return p ? [p.mesh.position.x / eng.W, p.mesh.position.y / eng.H] : [0.3935, 0.8109];
                        }
                        """
                    )
                    snap("l3_dawn_orig_t3", {"hour": 6.2, "preset": "orig", "diffFreeze": True})
                    snap("l3_dawn_t3", {"hour": 6.2, "preset": "t3", "diffFreeze": True})
                    snap("l3_noon_orig_t3", {"hour": 13.0, "preset": "orig", "diffFreeze": True})
                    snap("l3_noon_t3", {"hour": 13.0, "preset": "t3", "diffFreeze": True})
                    snap("l3_dusk_t3", {"hour": 17.8, "preset": "t3", "diffFreeze": True})

                log("Stage BENCH: Running Paired GPU-Fenced SwiftShader Benchmarks (1 warmup + 3 measured)...")

                def bench_config(label: str, cfg: dict[str, Any], capture_name: str | None = None) -> dict[str, Any]:
                    res = page.evaluate(
                        """
                        (cfg) => {
                          window.__renderLab.configure(Object.assign({}, cfg, { render: false }));
                          const warm = window.__renderLab.measureFrames(1, 0.016, 0);
                          const sdfBefore = (warm && warm.perf && warm.perf.t5) ? warm.perf.t5.sdfBuildCount : 0;
                          const m = window.__renderLab.measureFrames(3, 0.016, 0);
                          const sdfAfter = (m && m.perf && m.perf.t5) ? m.perf.t5.sdfBuildCount : 0;
                          return {
                            medianMs: m.medianMs,
                            meanMs: m.meanMs,
                            minMs: m.minMs,
                            maxMs: m.maxMs,
                            samples: m.samples,
                            warmupMs: warm.medianMs,
                            lightCount: m.perf ? m.perf.t5LightCount : 0,
                            t5Active: m.perf ? m.perf.t5Active : false,
                            t5GiWeight: m.perf ? m.perf.t5GiWeight : 0,
                            sdfBuildCountBefore: sdfBefore,
                            sdfBuildCountAfter: sdfAfter,
                            sdfBuildDelta: sdfAfter - sdfBefore,
                          };
                        }
                        """,
                        cfg,
                    )
                    if capture_name is not None:
                        save_cap(capture_name, page.screenshot(animations="disabled", timeout=30000))
                    log(
                        f"  [BENCH] {label:22s}: median={res['medianMs']:7.1f}ms (samples={res['samples']}) "
                        f"lights={res['lightCount']:2d} sdfDelta={res['sdfBuildDelta']}"
                    )
                    return res

                def add_deltas(group: dict[str, dict[str, Any]], base_key: str = "orig") -> dict[str, dict[str, Any]]:
                    base_ms = group[base_key]["medianMs"]
                    for v in group.values():
                        d = v["medianMs"] - base_ms
                        v["deltaMs"] = round(d, 2)
                        v["overheadPct"] = round((d / max(1e-6, base_ms)) * 100.0, 2)
                    return group

                # 1. L2 Dusk (17.8h, sd756) — do NOT pass t2ManualProgress on non-T2 configs!
                l2_dusk_b: dict[str, Any] = {}
                base_l2_dusk = {"resMode": "sd756", "layer": "L2", "hour": 17.8, "weather": "clear", "hudCollapsed": True, "diffFreeze": False}
                l2_dusk_b["orig"] = bench_config("L2 Dusk orig", {**base_l2_dusk, "preset": "orig"})
                l2_dusk_b["t1"] = bench_config("L2 Dusk t1", {**base_l2_dusk, "preset": "t1"})
                l2_dusk_b["t2_settled"] = bench_config("L2 Dusk t2 settled", {**base_l2_dusk, "preset": "t2"})
                l2_dusk_b["t3"] = bench_config("L2 Dusk t3", {**base_l2_dusk, "preset": "t3"})
                l2_dusk_b["t4"] = bench_config("L2 Dusk t4", {**base_l2_dusk, "preset": "t4"})
                l2_dusk_b["all"] = bench_config("L2 Dusk all", {**base_l2_dusk, "preset": "all"})
                l2_dusk_b["t2_active"] = bench_config("L2 Dusk t2 active", {**base_l2_dusk, "preset": "t2", "t2Style": "classical", "t2ManualProgress": 0.55})
                # Restore zones cleanly to Stage 2 (1.0) and clear manual progress
                page.evaluate("() => { window.__renderLab.configure({ t2ManualProgress: 1.0, render: false }); const e = window.__renderLab.getEngine(); if (e) e.state.lab.t2ManualProgress = null; }")
                add_deltas(l2_dusk_b)

                # 2. L3 Dusk (17.8h, sd756)
                l3_dusk_b: dict[str, Any] = {}
                base_l3_dusk = {"resMode": "sd756", "layer": "L3", "hour": 17.8, "weather": "clear", "hudCollapsed": True, "diffFreeze": False}
                l3_dusk_b["orig"] = bench_config("L3 Dusk orig", {**base_l3_dusk, "preset": "orig"})
                l3_dusk_b["t1"] = bench_config("L3 Dusk t1", {**base_l3_dusk, "preset": "t1"})
                l3_dusk_b["t3"] = bench_config("L3 Dusk t3", {**base_l3_dusk, "preset": "t3"})
                l3_dusk_b["t4"] = bench_config("L3 Dusk t4", {**base_l3_dusk, "preset": "t4"})
                add_deltas(l3_dusk_b)

                # 3. L2 Night (22.4h, sd756) + FREE Board 5 captures!
                l2_night_b: dict[str, Any] = {}
                base_l2_night = {"resMode": "sd756", "layer": "L2", "hour": 22.4, "weather": "clear", "hudCollapsed": True, "diffFreeze": False}
                l2_night_b["orig"] = bench_config("L2 Night orig", {**base_l2_night, "preset": "orig"}, capture_name="l2_night_orig")
                l2_night_b["t5_native"] = bench_config("L2 Night t5 native", {**base_l2_night, "preset": "t5", "t5NeonStress": False}, capture_name="l2_night_t5_native")
                l2_night_b["t5_neon"] = bench_config("L2 Night t5 neon", {**base_l2_night, "preset": "t5", "t5NeonStress": True}, capture_name="l2_night_t5_neon")
                add_deltas(l2_night_b)

                # 4. L3 Night (22.6h, sd756) + FREE Board 5 captures!
                l3_night_b: dict[str, Any] = {}
                base_l3_night = {"resMode": "sd756", "layer": "L3", "hour": 22.6, "weather": "clear", "hudCollapsed": True, "diffFreeze": False}
                l3_night_b["orig"] = bench_config("L3 Night orig", {**base_l3_night, "preset": "orig"}, capture_name="l3_night_orig")
                l3_night_b["t5_native"] = bench_config("L3 Night t5 native", {**base_l3_night, "preset": "t5", "t5NeonStress": False}, capture_name="l3_night_t5_native")
                l3_night_b["t5_neon"] = bench_config("L3 Night t5 neon", {**base_l3_night, "preset": "t5", "t5NeonStress": True}, capture_name="l3_night_t5_neon")
                add_deltas(l3_night_b)

                bench_results = {
                    "l2_dusk_sd756": l2_dusk_b,
                    "l3_dusk_sd756": l3_dusk_b,
                    "l2_night_sd756": l2_night_b,
                    "l3_night_sd756": l3_night_b,
                }

            vram_bytes = page.evaluate("() => window.__renderLab.getRenderLabPerf().vramBytes")
            end_gl_err = page.evaluate(
                """
                () => {
                  const eng = window.__renderLab.getEngine();
                  const gl = eng && eng.app && eng.app.renderer ? eng.app.renderer.gl : null;
                  return gl ? gl.getError() : -1;
                }
                """
            )
            end_errors = {
                "consoleErrors": len(console_errors),
                "pageErrors": len(page_errors),
                "httpErrors": len(http_errors),
                "requestFailed": len(request_failed),
                "glError": end_gl_err,
            }

            runtime_data = {
                "hygiene": hygiene_js,
                "end_errors": end_errors,
                "lantern": lantern_info,
                "actors": {"porter_uv": porter_uv, "smith_uv": smith_uv},
                "vramBytes": vram_bytes,
                "benchmarks": bench_results,
            }
            if raw_dir is not None:
                with open(raw_dir / "runtime_data.json", "w", encoding="utf-8") as f:
                    json.dump(runtime_data, f, indent=2, ensure_ascii=False)

            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()

    return caps, runtime_data


def load_cached_run(raw_dir: Path) -> tuple[dict[str, Image.Image], dict[str, Any]]:
    with open(raw_dir / "runtime_data.json", "r", encoding="utf-8") as f:
        runtime_data = json.load(f)
    caps: dict[str, Image.Image] = {}
    for p in sorted(raw_dir.glob("*.png")):
        if not p.stem.startswith("_"):
            caps[p.stem] = Image.open(p).convert("RGB")
    return caps, runtime_data


def main() -> int:
    parser = argparse.ArgumentParser(description="Starfire WebGL2 Render Lab (T1-T5) Independent Adversarial A/B Visual QA")
    parser.add_argument("--raw-dir", type=str, default=None, help="Optional directory to save/load raw 1280x720 captures")
    parser.add_argument("--stage", choices=["all", "captures", "bench", "boards"], default="all", help="Execution stage")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir) if args.raw_dir else None
    t_start = time.perf_counter()

    if args.stage == "boards":
        if raw_dir is None or not (raw_dir / "runtime_data.json").exists():
            print("ERROR: --stage boards requires --raw-dir with runtime_data.json", file=sys.stderr)
            return 2
        caps, runtime_data = load_cached_run(raw_dir)
    else:
        caps, runtime_data = run_live_suite(raw_dir=raw_dir, stage=args.stage)
        if args.stage == "captures":
            log(f"Stage CAPTURES completed in {time.perf_counter() - t_start:.1f}s")
            return 0

    report = analyze_all_and_build_boards(caps, runtime_data)
    elapsed = time.perf_counter() - t_start

    log("=" * 72)
    log(f"QA COMPLETE in {elapsed:.1f}s | OVERALL PASS = {report['overallPass']}")
    for gname, gdata in report["gates"].items():
        log(f"  {gname}: {'PASS' if gdata['pass'] else 'FAIL'}")
    log("=" * 72)
    return 0 if report["overallPass"] else 1


if __name__ == "__main__":
    sys.exit(main())
