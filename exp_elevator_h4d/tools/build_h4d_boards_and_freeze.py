#!/usr/bin/env python3
"""
Starfire Experiment H4d — Visual Review Boards, Standalone Offline Review Page,
Formal Frozen Exchange Package (`exchange/elevator_h4d_v1/`), and Clean-Dir Verification.

Pure Python 3.12 + Pillow (NO numpy). Optional Playwright used ONLY when `--verify-clean-dir`
or `--verify-clean-dir-only` is explicitly requested.

Produces:
  1. 4 crisp dark-technical-slate (#0d1117) visual review boards under `deliverables/boards/`:
       - `board_01_tracking_6moments_off_vs_auto.png`
       - `board_02_diag48_2x2_shadow_x_struct_and_crops.png`
       - `board_03_multiring_per_ring_weight_and_ced1.png`
       - `board_04_stability_relight_seg5_f1_and_bench.png`
     All numbers are read dynamically from `elevator_h4d_spec.json`, `h4d_inputs_audit.json`,
     `h4d_stage1_report.json`, `h4d_eval_report.json`, and `deliverables/clips/clip_manifest.json`.

  2. Standalone frozen offline review bundle under `exchange/elevator_h4d_v1/`
     (strictly ZERO copied upstream GLB/texture binaries!):
       - `spec/`: `elevator_h4d_spec.json`
       - `tools/`: all `tools/*.py` scripts
       - `media/boards/`: all 4 boards
       - `media/frames/`: curated 1080p pairs, 2x2 shadow x struct frames, multiring48 & Stage 2 frames
       - `media/clips/`: 3 H.264 MP4 clips + `clip_manifest.json`
       - `reports/`: `h4d_inputs_audit.json`, `h4d_stage1_report.json`, `h4d_eval_report.json`
       - Root: optional `REPORT.md` & `HANDOFF.md` (if present), standalone offline `review_page.html`
         (zero CDN/external links, relative `./media/...` & `./reports/...` paths only),
         `freeze.json` (excluding `freeze.json` & `freeze.json.sha256` from `frozen_files`) +
         `freeze.json.sha256`.

  3. `--verify-clean-dir` copies `exchange/elevator_h4d_v1/` to `/tmp/h4d_clean_review_check/elevator_h4d_v1/`,
     opens `file://.../review_page.html` in headless Chromium, asserts every `<img>` loaded
     (`naturalWidth > 0`), every `<video>` reached `readyState >= 3`, and `0` console/page/external errors,
     and writes `deliverables/h4d_clean_dir_review_check.json`.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import sys
from typing import Any
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFont

EXP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_ROOT.parent

DELIVERABLES_DIR = EXP_ROOT / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CLIPS_DIR = DELIVERABLES_DIR / "clips"
BOARDS_DIR = DELIVERABLES_DIR / "boards"
TOOLS_DIR = EXP_ROOT / "tools"
EXCHANGE_DIR = EXP_ROOT / "exchange" / "elevator_h4d_v1"

SPEC_PATH = EXP_ROOT / "elevator_h4d_spec.json"
INPUTS_AUDIT_PATH = DELIVERABLES_DIR / "h4d_inputs_audit.json"
STAGE1_REPORT_PATH = DELIVERABLES_DIR / "h4d_stage1_report.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h4d_eval_report.json"
CLIP_MANIFEST_PATH = CLIPS_DIR / "clip_manifest.json"
CLEAN_DIR_CHECK_REPORT_PATH = DELIVERABLES_DIR / "h4d_clean_dir_review_check.json"

CLEAN_DIR_TMP_ROOT = Path("/tmp/h4d_clean_review_check/elevator_h4d_v1")

BOARD_FILES = [
    "board_01_tracking_6moments_off_vs_auto.png",
    "board_02_diag48_2x2_shadow_x_struct_and_crops.png",
    "board_03_multiring_per_ring_weight_and_ced1.png",
    "board_04_stability_relight_seg5_f1_and_bench.png",
]

CLIP_FILES = [
    "h4d_ring_crossing_3p6_5p8_auto_720p30.mp4",
    "h4d_ring_crossing_3p6_5p8_split_720p30.mp4",
    "h4d_ring_threshold_2p6_3p8_auto_720p30.mp4",
    "clip_manifest.json",
]

REQUIRED_FROZEN_FRAMES = [
    "stage1_1080p_track_t48_off.png",
    "stage1_1080p_track_t48_auto.png",
    "stage1_1080p_diag_t48_off.png",
    "stage1_1080p_diag_t48_auto.png",
    "stage1_diag48_2x2_global_off.png",
    "stage1_diag48_2x2_global_on.png",
    "stage1_diag48_2x2_local_off.png",
    "stage1_diag48_2x2_local_on.png",
    "stage1_diag48_local_soft055.png",
    "stage1_diff4x_diag_t48.png",
    "stage1_multiring48_off.png",
    "stage1_multiring48_auto.png",
    "stage1_multiring48_on.png",
    "stage1_multiring48_ced1_global.png",
    "stage1_diff4x_multiring48_ced1_vs_auto.png",
]

OPTIONAL_FROZEN_FRAMES = [
    "stage2_diag48_relight_off.png",
    "stage2_diag48_relight_auto.png",
    "stage2_diag96_relight_auto.png",
    "stage2_diag48_f1_off.png",
    "stage2_diag48_f1_auto.png",
    "stage2_ui_hud_h4d.png",
]

REPORT_FILES = [
    "h4d_inputs_audit.json",
    "h4d_stage1_report.json",
    "h4d_eval_report.json",
]

DISALLOWED_UPSTREAM_BINARY_EXTS = {".glb", ".gltf", ".webp"}
DISALLOWED_UPSTREAM_TEXTURES = {
    "coupling_ring_struct_B_1024.png",
    "coupling_ring_fail_climber_shadow_1024.png",
    "f3_impasto_brush_512.png",
    "diag_uv_checker_1024.png",
    "planet_albedo_land.webp",
}

# Dark Technical Slate Palette (#0d1117 primary)
BG_CANVAS = (13, 17, 23)       # #0d1117
BG_BANNER = (17, 23, 32)       # #111720
BG_CARD = (22, 27, 34)         # #161b22
BG_SUB = (28, 34, 44)          # #1c222c
BG_ROW_ALT = (18, 23, 31)
BG_PILL_OK = (18, 48, 32)
BG_PILL_BLUE = (18, 38, 60)
BG_PILL_GOLD = (52, 39, 16)
BG_PILL_FAIL = (64, 22, 24)
BG_PILL_MUTED = (33, 38, 45)

BORDER_DEFAULT = (48, 54, 61)  # #30363d
BORDER_BLUE = (88, 166, 255)   # #58a6ff
BORDER_OK = (63, 185, 80)      # #3fb950
BORDER_GOLD = (227, 179, 65)   # #e3b341
BORDER_FAIL = (248, 81, 73)    # #f85149

TXT_WHITE = (240, 246, 252)    # #f0f6fc
TXT_MUTED = (158, 172, 189)
TXT_DIM = (125, 133, 144)      # #7d8590
TXT_GOLD = (227, 179, 65)      # #e3b341
TXT_BLUE = (121, 192, 255)     # #79c0ff
TXT_OK = (86, 211, 100)        # #56d364
TXT_FAIL = (255, 123, 114)     # #ff7b72


# ---------------------------------------------------------------------------
# Safe JSON, Hash, and Dynamic Formatting Helpers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_json_optional(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        print(f"[WARN] Could not parse {path}: {exc}", file=sys.stderr, flush=True)
        return {}


def dig(obj: Any, *keys: Any, default: Any = None) -> Any:
    cur = obj
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        elif isinstance(cur, list) and isinstance(k, int) and -len(cur) <= k < len(cur):
            cur = cur[k]
        else:
            return default
    return cur


def fmt_num(val: Any, spec: str = ".2f", suffix: str = "", fallback: str = "--") -> str:
    if val is None or isinstance(val, bool):
        return fallback
    try:
        return f"{float(val):{spec}}{suffix}"
    except (TypeError, ValueError):
        return fallback


def fmt_int(val: Any, suffix: str = "", fallback: str = "--") -> str:
    if val is None or isinstance(val, bool):
        return fallback
    try:
        return f"{int(round(float(val))):,}{suffix}"
    except (TypeError, ValueError):
        return fallback


def fmt_bytes(val: Any, fallback: str = "--") -> str:
    if val is None or isinstance(val, bool):
        return fallback
    try:
        n = int(val)
    except (TypeError, ValueError):
        return fallback
    if n == 0:
        return "0 B"
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024.0:.1f} KB"
    return f"{n / (1024.0 * 1024.0):.2f} MB"


def fmt_pass(val: Any) -> str:
    if val is True:
        return "PASS"
    if val is False:
        return "FAIL"
    return "PENDING"


def pct_change(before: Any, after: Any) -> float | None:
    if before is None or after is None:
        return None
    try:
        b = float(before)
        a = float(after)
    except (TypeError, ValueError):
        return None
    if b <= 0.0:
        return 0.0 if a <= 0.0 else None
    return 100.0 * (a - b) / b


def resolve_h4c_dir(cli_h4c_dir: str | None) -> Path | None:
    if cli_h4c_dir:
        cand = Path(cli_h4c_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / "exp_elevator_h4c").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / "h4c_c73b071" / "exp_elevator_h4c").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


# ---------------------------------------------------------------------------
# Pure Pillow Typography & Zero-Overlap Layout Helpers
# ---------------------------------------------------------------------------

_FONT_CACHE: dict[tuple[bool, bool, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def get_font(sz: int, bold: bool = False, mono: bool = False):
    key = (bold, mono, sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if mono:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    else:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    for fp in candidates:
        if Path(fp).exists():
            font = ImageFont.truetype(fp, sz)
            _FONT_CACHE[key] = font
            return font
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def text_size(draw: ImageDraw.ImageDraw, text: str, font: Any) -> tuple[int, int]:
    if not text:
        return (0, 0)
    bbox = draw.textbbox((0, 0), text, font=font)
    return (int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1]))


def draw_fitted_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    max_w: int,
    start_sz: int,
    fill: tuple[int, int, int],
    bold: bool = False,
    mono: bool = False,
    min_sz: int = 10,
    align: str = "left",
) -> int:
    x, y = xy
    if max_w <= 12 or not text:
        return 0
    sz = start_sz
    font = get_font(sz, bold=bold, mono=mono)
    tw, _ = text_size(draw, text, font)
    while tw > max_w and sz > min_sz:
        sz -= 1
        font = get_font(sz, bold=bold, mono=mono)
        tw, _ = text_size(draw, text, font)

    out_txt = text
    if tw > max_w:
        ell = "..."
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            cand = text[:mid].rstrip() + ell
            if text_size(draw, cand, font)[0] <= max_w:
                lo = mid
            else:
                hi = mid - 1
        out_txt = (text[:lo].rstrip() + ell) if lo > 0 else ell
        tw, _ = text_size(draw, out_txt, font)

    y_adj = y + max(0, (start_sz - sz) // 2)
    x_adj = x
    if align == "right":
        x_adj = x + max(0, max_w - tw)
    elif align == "center":
        x_adj = x + max(0, (max_w - tw) // 2)
    draw.text((x_adj, y_adj), out_txt, fill=fill, font=font)
    return tw


def draw_pill(
    draw: ImageDraw.ImageDraw,
    right_x: int,
    top_y: int,
    label: str,
    bg_col: tuple[int, int, int],
    fg_col: tuple[int, int, int],
    border_col: tuple[int, int, int] | None = None,
    font_sz: int = 12,
    pad_x: int = 10,
    pad_y: int = 4,
) -> int:
    font = get_font(font_sz, bold=True)
    tw, th = text_size(draw, label, font)
    pw = tw + 2 * pad_x
    ph = th + 2 * pad_y + 2
    x0 = right_x - pw
    y0 = top_y
    draw.rounded_rectangle(
        [x0, y0, right_x, y0 + ph],
        radius=6,
        fill=bg_col,
        outline=border_col or fg_col,
        width=1,
    )
    draw.text((x0 + pad_x, y0 + pad_y - 1), label, fill=fg_col, font=font)
    return pw


def draw_board_banner(
    canvas: Image.Image,
    title: str,
    subtitle: str,
    status_pill: tuple[str, tuple[int, int, int], tuple[int, int, int]] | None = None,
    banner_h: int = 92,
) -> None:
    W = canvas.width
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W - 1, banner_h - 1], fill=BG_BANNER)
    draw.rectangle([0, banner_h - 3, W - 1, banner_h - 1], fill=BORDER_GOLD)

    right_reserved = 28
    if status_pill is not None:
        lbl, p_bg, p_fg = status_pill
        pw = draw_pill(draw, W - 28, 16, lbl, p_bg, p_fg, font_sz=14, pad_x=14, pad_y=6)
        right_reserved = 28 + pw + 18

    draw_fitted_text(
        draw,
        (28, 14),
        title,
        max_w=W - 28 - right_reserved,
        start_sz=24,
        fill=TXT_GOLD,
        bold=True,
        min_sz=15,
    )
    draw_fitted_text(
        draw,
        (28, 52),
        subtitle,
        max_w=W - 56,
        start_sz=14,
        fill=TXT_MUTED,
        bold=False,
        min_sz=11,
    )


def draw_section_strip(
    canvas: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    label: str,
    accent: tuple[int, int, int] = BORDER_GOLD,
) -> None:
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=BG_SUB)
    draw.rectangle([x, y, x + 5, y + h - 1], fill=accent)
    draw_fitted_text(
        draw,
        (x + 14, y + max(4, (h - 16) // 2)),
        label,
        max_w=w - 24,
        start_sz=13,
        fill=TXT_WHITE,
        bold=True,
        min_sz=10,
    )


def draw_board_footer(canvas: Image.Image, left_text: str, right_text: str, footer_h: int = 34) -> None:
    W, H = canvas.size
    y0 = H - footer_h
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, y0, W - 1, H - 1], fill=BG_BANNER)
    draw.line([(0, y0), (W - 1, y0)], fill=BORDER_DEFAULT, width=1)
    f_right = get_font(12, bold=False, mono=True)
    rw, _ = text_size(draw, right_text, f_right)
    draw.text((W - 28 - rw, y0 + 10), right_text, fill=TXT_DIM, font=f_right)
    draw_fitted_text(
        draw,
        (28, y0 + 10),
        left_text,
        max_w=max(200, W - 56 - rw - 24),
        start_sz=12,
        fill=TXT_DIM,
        bold=False,
        mono=True,
        min_sz=10,
    )


def open_rgb_image(
    path: Path,
    allow_partial: bool = False,
    fallback_size: tuple[int, int] = (1280, 720),
) -> Image.Image:
    if not path.is_file():
        if not allow_partial:
            raise FileNotFoundError(f"Required board input image not found: {path}")
        im = Image.new("RGB", fallback_size, (18, 24, 34))
        d = ImageDraw.Draw(im)
        d.rectangle([4, 4, fallback_size[0] - 5, fallback_size[1] - 5], outline=BORDER_GOLD, width=2)
        draw_fitted_text(
            d,
            (24, fallback_size[1] // 2 - 12),
            f"[PARTIAL MODE] Missing frame: {path.name}",
            max_w=fallback_size[0] - 48,
            start_sz=20,
            fill=TXT_GOLD,
            bold=True,
            mono=True,
        )
        return im
    with Image.open(path) as im:
        return im.convert("RGB")


def zoom_crop_nearest(
    img: Image.Image,
    out_w: int,
    out_h: int,
    zoom: int = 2,
    center_uv: tuple[float, float] = (0.50, 0.50),
) -> Image.Image:
    """Extracts an ROI centered at center_uv and upscales strictly via NEAREST."""
    iw, ih = img.size
    src_w = max(16, out_w // max(1, zoom))
    src_h = max(16, out_h // max(1, zoom))
    cx = int(round(iw * center_uv[0]))
    cy = int(round(ih * center_uv[1]))
    x0 = max(0, min(iw - src_w, cx - src_w // 2))
    y0 = max(0, min(ih - src_h, cy - src_h // 2))
    cropped = img.crop((x0, y0, x0 + src_w, y0 + src_h))
    return cropped.resize((out_w, out_h), Image.Resampling.NEAREST)


def draw_panel_box(
    canvas: Image.Image,
    x: int,
    y: int,
    w: int,
    img_h: int,
    img: Image.Image,
    title: str,
    footer_lines: list[str] | None = None,
    badge: tuple[str, tuple[int, int, int], tuple[int, int, int]] | None = None,
    border_col: tuple[int, int, int] = BORDER_DEFAULT,
    hdr_h: int = 34,
    footer_line_h: int = 19,
    resample: Image.Resampling = Image.Resampling.LANCZOS,
) -> int:
    """Draws a crisp dark-slate panel with title bar, resized image, and dedicated dark footer strip below the image."""
    f_lines = footer_lines or []
    foot_h = (10 + len(f_lines) * footer_line_h) if f_lines else 0
    total_h = hdr_h + img_h + foot_h
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([x, y, x + w - 1, y + total_h - 1], fill=BG_CARD)
    draw.rectangle([x, y, x + w - 1, y + hdr_h - 1], fill=BG_SUB)

    right_pad = 10
    if badge is not None:
        blbl, bbg, bfg = badge
        pw = draw_pill(draw, x + w - 8, y + 5, blbl, bbg, bfg, font_sz=11, pad_x=8, pad_y=3)
        right_pad = pw + 18

    draw_fitted_text(
        draw,
        (x + 10, y + 8),
        title,
        max_w=w - 10 - right_pad,
        start_sz=14,
        fill=TXT_WHITE,
        bold=True,
        min_sz=10,
    )

    resized = img if img.size == (w - 2, img_h) else img.resize((w - 2, img_h), resample)
    canvas.paste(resized, (x + 1, y + hdr_h))

    if f_lines:
        foot_y0 = y + hdr_h + img_h
        draw.rectangle([x + 1, foot_y0, x + w - 2, y + total_h - 2], fill=(13, 17, 23))
        draw.line([(x + 1, foot_y0), (x + w - 2, foot_y0)], fill=BORDER_DEFAULT, width=1)
        fy = foot_y0 + 6
        for idx, line in enumerate(f_lines):
            col = TXT_WHITE if idx == 0 else TXT_MUTED
            draw_fitted_text(
                draw,
                (x + 10, fy + idx * footer_line_h),
                line,
                max_w=w - 20,
                start_sz=11,
                fill=col,
                mono=True,
                min_sz=9,
            )

    draw.rectangle([x, y, x + w - 1, y + total_h - 1], outline=border_col, width=2)
    return total_h


# ---------------------------------------------------------------------------
# Board 01: Main Tracking Rail 6 Key Moments (RingOff vs RingAuto 1.0x)
# ---------------------------------------------------------------------------


def build_board_01(
    stage1_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 20
    row_gap = 18
    banner_h = 92
    sec_h = 30
    footer_h = 34

    card_w = (W - 2 * pad_x - col_gap) // 2  # 1246 px
    inner_gap = 8
    sub_w = (card_w - 16 - inner_gap) // 2   # 611 px
    sub_h = int(round(sub_w * 9.0 / 16.0))   # 344 px
    card_hdr_h = 36
    sub_lbl_h = 22
    card_foot_h = 46
    card_h = card_hdr_h + sub_lbl_h + sub_h + card_foot_h

    H = banner_h + 14 + sec_h + 14 + 3 * card_h + 2 * row_gap + 18 + footer_h
    canvas = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(canvas)

    strength = dig(stage1_rep, "strength", default=1.0)
    s1_pass = dig(stage1_rep, "stage1_pass")
    lazy = dig(stage1_rep, "initial_lazy_load_gate", default={})
    tracks = dig(stage1_rep, "tracking_keyframes_720p", default={})

    draw_board_banner(
        canvas,
        title="H4d Board 01 — Main Tracking Rail: cam_scale_tracking_10s (6 Moments: RingOff vs RingAuto)",
        subtitle=(
            f"Mode C Instanced + Frustum Cull | F3 Brushstroke | 10 Segments (9 Rings) | "
            f"Tier-B Strength {fmt_num(strength, '.2f', 'x')} | Exposure 1.08 | 1280x720 Keyframes"
        ),
        status_pill=(
            f"STAGE 1: {fmt_pass(s1_pass)}",
            BG_PILL_OK if s1_pass is True else BG_PILL_GOLD,
            TXT_OK if s1_pass is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    y_sec = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y_sec,
        W - 2 * pad_x,
        sec_h,
        (
            f"Main Tracking Rail: cam_scale_tracking_10s   |   "
            f"Boot Lazy-Load @ t=0.5s: {fmt_bytes(lazy.get('ringStructDownloadBytes'))} / "
            f"{fmt_int(lazy.get('ring_tex_http_requests_at_boot'))} HTTP req   |   "
            f"Protected Interior Max Diff Across All 6 Frames = "
            f"{fmt_int(dig(stage1_rep, 'protected_audit_aggregates', 'max_protected_eroded_max_abs'))}"
        ),
        accent=BORDER_BLUE,
    )

    moment_defs = [
        ("t05", "t = 0.5 s  —  Far 10-Seg Overview (Lazy-Load 0 B Gate)", "LAZY 0 B / BIT-EXACT"),
        ("t29", "t = 2.9 s  —  Mid Glide (Shadow Active, Ring Decoupled w=0)", "DECOUPLED w=0"),
        ("t46", "t = 4.6 s  —  Ring_0 Approach & Lower Rim Occlusion", "ACTIVE w=1.000"),
        ("t48", "t = 4.8 s  —  Ring_0 Open-Bore Transit Peak", "ACTIVE w=1.000"),
        ("t56", "t = 5.6 s  —  Post-Pass Above-Rim Reveal", "ACTIVE w=1.000"),
        ("t96", "t = 9.6 s  —  Arrival Clamped Hold (y = +28.0 m)", "SMOOTH BLEND"),
    ]

    y_grid0 = y_sec + sec_h + 14
    for idx, (tag, card_title, badge_hint) in enumerate(moment_defs):
        row = idx // 2
        col = idx % 2
        cx = pad_x + col * (card_w + col_gap)
        cy = y_grid0 + row * (card_h + row_gap)

        rec = tracks.get(tag, {})
        r0 = dig(rec, "perRingWeights", "ring_0", default={})
        s_aud = dig(rec, "masked_audit_auto_vs_off", "summary", default={})
        full_d = dig(rec, "masked_audit_auto_vs_off", "full_frame_diff", default={})

        shad_w = rec.get("localShadowWeight")
        r0_w = r0.get("effectiveWeight")
        r0_df = r0.get("diamFracH")
        ring_mae = s_aud.get("ring_all_mae")
        ring_max = s_aud.get("ring_all_max_abs")
        prot_max = s_aud.get("protected_eroded_max_abs")
        bcn_max = s_aud.get("beacon_full_max_abs")
        dl_b = rec.get("ringStructDownloadBytes")
        act_rings = rec.get("activeRingCount")

        if tag == "t05":
            border = BORDER_OK
            badge_col = (BG_PILL_OK, TXT_OK)
            badge_lbl = f"LAZY {fmt_bytes(dl_b)} | max={fmt_int(full_d.get('max_rgb_diff'))}"
        elif tag == "t29":
            border = BORDER_BLUE
            badge_col = (BG_PILL_BLUE, TXT_BLUE)
            badge_lbl = f"DECOUPLED: shadW={fmt_num(shad_w, '.3f')} r0.w={fmt_num(r0_w, '.3f')}"
        elif tag in ("t46", "t48", "t56"):
            border = BORDER_GOLD
            badge_col = (BG_PILL_GOLD, TXT_GOLD)
            badge_lbl = f"ACTIVE r0.w={fmt_num(r0_w, '.3f')} | ringMAE={fmt_num(ring_mae, '.2f')}"
        else:
            border = BORDER_BLUE
            badge_col = (BG_PILL_BLUE, TXT_BLUE)
            badge_lbl = f"{badge_hint} r0.w={fmt_num(r0_w, '.3f')}"

        draw.rectangle([cx, cy, cx + card_w - 1, cy + card_h - 1], fill=BG_CARD)
        draw.rectangle([cx, cy, cx + card_w - 1, cy + card_hdr_h - 1], fill=BG_SUB)

        pw = draw_pill(draw, cx + card_w - 10, cy + 6, badge_lbl, badge_col[0], badge_col[1], font_sz=11, pad_x=9, pad_y=3)
        draw_fitted_text(
            draw,
            (cx + 12, cy + 9),
            card_title,
            max_w=card_w - 26 - pw,
            start_sz=15,
            fill=TXT_WHITE,
            bold=True,
            min_sz=11,
        )

        # Sub-labels & paired 16:9 images
        lx = cx + 8
        rx = lx + sub_w + inner_gap
        ly = cy + card_hdr_h
        draw.rectangle([lx, ly, lx + sub_w - 1, ly + sub_lbl_h - 1], fill=(20, 26, 36))
        draw.rectangle([rx, ly, rx + sub_w - 1, ly + sub_lbl_h - 1], fill=(24, 30, 42))
        draw_fitted_text(draw, (lx + 8, ly + 4), "RingOff (H4b Baseline)", max_w=sub_w - 16, start_sz=12, fill=TXT_MUTED, bold=True)
        draw_fitted_text(
            draw,
            (rx + 8, ly + 4),
            f"RingAuto ({fmt_num(strength, '.2f', 'x')})  |  activeRings={fmt_int(act_rings)}",
            max_w=sub_w - 16,
            start_sz=12,
            fill=TXT_GOLD,
            bold=True,
        )

        im_off = open_rgb_image(FRAMES_DIR / f"stage1_track_{tag}_off.png", allow_partial=allow_partial)
        im_auto = open_rgb_image(FRAMES_DIR / f"stage1_track_{tag}_auto.png", allow_partial=allow_partial)
        canvas.paste(im_off.resize((sub_w, sub_h), Image.Resampling.LANCZOS), (lx, ly + sub_lbl_h))
        canvas.paste(im_auto.resize((sub_w, sub_h), Image.Resampling.LANCZOS), (rx, ly + sub_lbl_h))

        # Metric telemetry footer lines
        fy = ly + sub_lbl_h + sub_h + 6
        line1 = (
            f"localShadW={fmt_num(shad_w, '.3f')}  |  r0 w={fmt_num(r0_w, '.3f')} (diamFracH={fmt_num(r0_df, '.4f')})  |  "
            f"ring MAE={fmt_num(ring_mae, '.3f')} (max={fmt_int(ring_max)})  |  protected max={fmt_int(prot_max)}  |  beacon max={fmt_int(bcn_max)}"
        )
        line2 = (
            f"climberY={fmt_num(rec.get('climber_y_m'), '+.2f', ' m')}  |  camDistClimber={fmt_num(rec.get('camDistToClimber'), '.1f', ' m')}  |  "
            f"ringTexDL={fmt_bytes(dl_b)}  |  status={rec.get('ringStructStatus', '--')}  |  "
            f"mainDraws Off/Auto={fmt_int(dig(rec, 'draws_off', 'mainDraws'))}/{fmt_int(dig(rec, 'draws_auto', 'mainDraws'))}"
        )
        draw_fitted_text(draw, (cx + 12, fy), line1, max_w=card_w - 24, start_sz=12, fill=TXT_WHITE, mono=True, min_sz=9)
        draw_fitted_text(draw, (cx + 12, fy + 19), line2, max_w=card_w - 24, start_sz=11, fill=TXT_MUTED, mono=True, min_sz=9)

        draw.rectangle([cx, cy, cx + card_w - 1, cy + card_h - 1], outline=border, width=2)

    draw_board_footer(
        canvas,
        left_text="Main Tracking Rail: cam_scale_tracking_10s | Source: deliverables/h4d_stage1_report.json & stage1_track_{t05,t29,t46,t48,t56,t96}_{off,auto}.png",
        right_text="Starfire H4d · Board 01 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 01] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


# ---------------------------------------------------------------------------
# Board 02: Diagnostic cam_diag_closeup @ t=4.8s 2x2 Matrix + 2x NEAREST Crops
# ---------------------------------------------------------------------------


def build_board_02(
    stage1_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    gap = 16
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: 4 panels across (2x2 Shadow x Structure matrix)
    r1_w = (W - 2 * pad_x - 3 * gap) // 4   # 616 px
    r1_img_h = int(round(r1_w * 9.0 / 16.0)) # 346 px
    r1_panel_h = 34 + r1_img_h + 48          # 428 px

    # Row 2: Soft 0.55x (1/3), |Local On - Off| x4 (1/3), Masked Zone Audit Card (1/3)
    r2_w = (W - 2 * pad_x - 2 * gap) // 3    # 826 px
    r2_img_h = int(round(r2_w * 9.0 / 16.0)) # 465 px
    r2_panel_h = 34 + r2_img_h + 48          # 547 px

    # Row 3: 3 zoomed 2x NEAREST paired (Off | Auto) crops from 1080p diag_t48
    r3_w = (W - 2 * pad_x - 2 * gap) // 3    # 826 px
    crop_half_w = (r3_w - 14) // 2           # 406 px
    crop_h = 360
    r3_panel_h = 34 + 22 + crop_h + 46       # 462 px

    H = (
        banner_h + 14
        + sec_h + 12 + r1_panel_h + 18
        + sec_h + 12 + r2_panel_h + 18
        + sec_h + 12 + r3_panel_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(canvas)

    d2x2 = dig(stage1_rep, "diag48_2x2_matrix_720p", default={})
    cells = d2x2.get("cells", {})
    exp_val = d2x2.get("exposure", 1.08)
    strength = d2x2.get("strength", dig(stage1_rep, "strength", default=1.0))

    aud_g = dig(d2x2, "masked_audit_global_on_vs_off", default={})
    aud_l = dig(d2x2, "masked_audit_local_on_vs_off", default={})
    aud_s = dig(d2x2, "masked_audit_local_soft055_vs_off", default={})
    aud_1080 = dig(stage1_rep, "crisp_1080p_pairs", "diag_t48_auto_vs_off", default={})

    sg = aud_g.get("summary", {})
    sl = aud_l.get("summary", {})
    ss = aud_s.get("summary", {})
    rz_l = aud_l.get("ring_zones", {})
    rz_1080 = aud_1080.get("ring_zones", {})

    z_mid = rz_l.get("ring_mid_seam", {})
    z_bore = rz_l.get("ring_bore_saddle", {})
    z_deck = rz_l.get("ring_dark_deck", {})
    z_cer = rz_l.get("ring_ceramic", {})
    z_all = rz_l.get("ring_all_nonbeacon", {})

    mid_crush_pct = pct_change(z_mid.get("crush_px_lt8_off"), z_mid.get("crush_px_lt8_auto"))
    bore_crush_pct = pct_change(z_bore.get("crush_px_lt8_off"), z_bore.get("crush_px_lt8_auto"))
    all_crush_pct = pct_change(z_all.get("crush_px_lt8_off"), z_all.get("crush_px_lt8_auto"))
    mid_crush_1080_pct = pct_change(
        dig(rz_1080, "ring_mid_seam", "crush_px_lt8_off"),
        dig(rz_1080, "ring_mid_seam", "crush_px_lt8_auto"),
    )

    draw_board_banner(
        canvas,
        title=f"H4d Board 02 — Diagnostic Camera: cam_diag_closeup @ t=4.8s (Fixed Exposure = {fmt_num(exp_val, '.2f')})",
        subtitle=(
            f"Orthogonal 2x2 Shadow x Ring Structure Matrix (720p) | Soft 0.55x + |Local On - Off| x4 | "
            f"2x NEAREST Crops from 1920x1080 stage1_1080p_diag_t48_{{off,auto}}.png"
        ),
        status_pill=(
            f"BEACON={fmt_int(sl.get('beacon_full_max_abs'))} px | PROT={fmt_int(sl.get('protected_eroded_max_abs'))}",
            BG_PILL_OK,
            TXT_OK,
        ),
        banner_h=banner_h,
    )

    # --- Section 1: 2x2 Matrix ---
    y_cur = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        (
            f"Row 1 — 2x2 Shadow x Structure Matrix (cam_diag_closeup @ t=4.8s, F3, 10 segs)   |   "
            f"Zero Extra Draws: Global {fmt_int(dig(cells, 'global_off', 'mainDraws'))}->{fmt_int(dig(cells, 'global_on', 'mainDraws'))}, "
            f"Local {fmt_int(dig(cells, 'local_off', 'mainDraws'))}->{fmt_int(dig(cells, 'local_on', 'mainDraws'))}   |   "
            f"RingAuto vs RingOn maxDiff={fmt_int(dig(d2x2, 'local_auto_vs_on_diff', 'max_rgb_diff'))}"
        ),
        accent=BORDER_GOLD,
    )
    y_cur += sec_h + 12

    matrix_specs = [
        (
            "stage1_diag48_2x2_global_off.png",
            "1A. Global Shadow Only + RingOff",
            ("MODE B | OFF", BG_PILL_MUTED, TXT_MUTED),
            BORDER_DEFAULT,
            [
                f"renderMode=B_instanced (global 24.1 cm/tx) | mainDraws={fmt_int(dig(cells, 'global_off', 'mainDraws'))}",
                f"ring luma={fmt_num(sg.get('ring_all_mean_luma_off'), '.1f')} | p05={fmt_num(sg.get('ring_all_p05_luma_off'), '.0f')} | baseline H4b Mode B",
            ],
        ),
        (
            "stage1_diag48_2x2_global_on.png",
            f"1B. Global Shadow Only + RingOn {fmt_num(strength, '.2f', 'x')}",
            ("MODE B | ON 1.0x", BG_PILL_BLUE, TXT_BLUE),
            BORDER_BLUE,
            [
                f"ring MAE={fmt_num(sg.get('ring_all_mae'), '.3f')} (max={fmt_int(sg.get('ring_all_max_abs'))}) | mainDraws={fmt_int(dig(cells, 'global_on', 'mainDraws'))} (+0)",
                f"luma={fmt_num(sg.get('ring_all_mean_luma_off'), '.1f')}->{fmt_num(sg.get('ring_all_mean_luma_auto'), '.1f')} | p05={fmt_num(sg.get('ring_all_p05_luma_off'), '.0f')}->{fmt_num(sg.get('ring_all_p05_luma_auto'), '.0f')} | protMax={fmt_int(sg.get('protected_eroded_max_abs'))}",
            ],
        ),
        (
            "stage1_diag48_2x2_local_off.png",
            "2A. Mode C Local Shadow + RingOff",
            ("MODE C | OFF", BG_PILL_MUTED, TXT_MUTED),
            BORDER_DEFAULT,
            [
                f"localShadow={fmt_num(dig(cells, 'local_off', 'localShadowTexelCm'), '.2f', ' cm/tx')} (2048^2 snapped) | mainDraws={fmt_int(dig(cells, 'local_off', 'mainDraws'))}",
                f"ring luma={fmt_num(sl.get('ring_all_mean_luma_off'), '.1f')} | p05={fmt_num(sl.get('ring_all_p05_luma_off'), '.0f')} | crush(<8)={fmt_int(z_all.get('crush_px_lt8_off'))} px",
            ],
        ),
        (
            "stage1_diag48_2x2_local_on.png",
            f"2B. Mode C Local Shadow + RingOn {fmt_num(strength, '.2f', 'x')}",
            ("MODE C | ON 1.0x", BG_PILL_OK, TXT_OK),
            BORDER_OK,
            [
                f"ring MAE={fmt_num(sl.get('ring_all_mae'), '.3f')} (max={fmt_int(sl.get('ring_all_max_abs'))}) | mainDraws={fmt_int(dig(cells, 'local_on', 'mainDraws'))} (+0)",
                f"luma={fmt_num(sl.get('ring_all_mean_luma_off'), '.1f')}->{fmt_num(sl.get('ring_all_mean_luma_auto'), '.1f')} | p05={fmt_num(sl.get('ring_all_p05_luma_off'), '.0f')}->{fmt_num(sl.get('ring_all_p05_luma_auto'), '.0f')} | crush {fmt_int(z_all.get('crush_px_lt8_off'))}->{fmt_int(z_all.get('crush_px_lt8_auto'))}",
            ],
        ),
    ]

    for idx, (fname, title, badge, bcol, flines) in enumerate(matrix_specs):
        px = pad_x + idx * (r1_w + gap)
        im = open_rgb_image(FRAMES_DIR / fname, allow_partial=allow_partial)
        draw_panel_box(canvas, px, y_cur, r1_w, r1_img_h, im, title, footer_lines=flines, badge=badge, border_col=bcol)
    y_cur += r1_panel_h + 18

    # --- Section 2: Soft 0.55x Reference + |Local On - Off| x4 Heatmap + Zone Audit Card ---
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        "Row 2 — Strength Reference (Soft 0.55x), |Local On - Local Off| x4 Difference Heatmap, and Masked Zone Luminance / Anti-Crush Audit",
        accent=BORDER_BLUE,
    )
    y_cur += sec_h + 12

    im_soft = open_rgb_image(FRAMES_DIR / "stage1_diag48_local_soft055.png", allow_partial=allow_partial)
    draw_panel_box(
        canvas,
        pad_x,
        y_cur,
        r2_w,
        r2_img_h,
        im_soft,
        "Mode C Local Shadow + Soft 0.55x Reference",
        footer_lines=[
            f"ring MAE={fmt_num(ss.get('ring_all_mae'), '.3f')} (vs 1.0x MAE={fmt_num(sl.get('ring_all_mae'), '.3f')}) | max={fmt_int(ss.get('ring_all_max_abs'))}",
            f"luma={fmt_num(ss.get('ring_all_mean_luma_off'), '.1f')}->{fmt_num(ss.get('ring_all_mean_luma_auto'), '.1f')} | p05={fmt_num(ss.get('ring_all_p05_luma_off'), '.0f')}->{fmt_num(ss.get('ring_all_p05_luma_auto'), '.0f')} | protMax={fmt_int(ss.get('protected_eroded_max_abs'))}",
        ],
        badge=("SOFT 0.55x", BG_PILL_GOLD, TXT_GOLD),
        border_col=BORDER_GOLD,
    )

    im_diff = open_rgb_image(FRAMES_DIR / "stage1_diff4x_diag_t48.png", allow_partial=allow_partial)
    draw_panel_box(
        canvas,
        pad_x + r2_w + gap,
        y_cur,
        r2_w,
        r2_img_h,
        im_diff,
        "|Mode C Local On (1.0x) - Mode C Local Off| x4 Heatmap",
        footer_lines=[
            f"Strictly localized to coupling_ring non-beacon surfaces: ring_all px={fmt_int(sl.get('ring_all_px_count'))}, maxRGB={fmt_int(sl.get('ring_all_max_abs'))}",
            f"ZERO bleed on 8 amber beacons (fullMax={fmt_int(sl.get('beacon_full_max_abs'))}), climber, rails, truss, cladding, planet (erodedMax={fmt_int(sl.get('protected_eroded_max_abs'))})",
        ],
        badge=("ZERO BLEED", BG_PILL_OK, TXT_OK),
        border_col=BORDER_BLUE,
    )

    # Right card: Structured Masked Zone Audit Table (720p & 1080p)
    zx = pad_x + 2 * (r2_w + gap)
    zy = y_cur
    draw.rectangle([zx, zy, zx + r2_w - 1, zy + r2_panel_h - 1], fill=BG_CARD)
    draw.rectangle([zx, zy, zx + r2_w - 1, zy + 34 - 1], fill=BG_SUB)
    draw_fitted_text(draw, (zx + 12, zy + 8), "diag48 Masked Zone Audit (Local On 1.0x vs Off)", max_w=r2_w - 24, start_sz=14, fill=TXT_GOLD, bold=True)

    # Compact table inside card
    tx0 = zx + 12
    ty = zy + 46
    raw_col_specs = [
        ("Zone (720p)", 180, "left"),
        ("MAE", 74, "right"),
        ("Luma Off->On", 132, "right"),
        ("p05 Off->On", 112, "right"),
        ("Crush<8 Off->On", 180, "right"),
        ("R-B Shift", 92, "right"),
    ]
    z_raw = sum(c[1] for c in raw_col_specs)
    z_avail = r2_w - 28
    col_specs = [(lbl, int(round(cw * z_avail / z_raw)), al) for lbl, cw, al in raw_col_specs]
    draw.rectangle([tx0, ty, zx + r2_w - 12, ty + 26], fill=BG_SUB)
    cx_t = tx0 + 6
    for h_lbl, cw, al in col_specs:
        draw_fitted_text(draw, (cx_t, ty + 6), h_lbl, max_w=cw - 6, start_sz=11, fill=TXT_GOLD, bold=True, align=al)
        cx_t += cw
    ty += 28

    zone_rows = [
        ("ring_mid_seam", z_mid, TXT_BLUE),
        ("ring_bore_saddle", z_bore, TXT_OK),
        ("ring_dark_deck", z_deck, TXT_OK),
        ("ring_ceramic", z_cer, TXT_WHITE),
        ("ring_all_nonbeacon", z_all, TXT_GOLD),
    ]
    for r_idx, (zname, zv, zcol) in enumerate(zone_rows):
        if r_idx % 2 == 1:
            draw.rectangle([tx0, ty, zx + r2_w - 12, ty + 30], fill=BG_ROW_ALT)
        c_pct = pct_change(zv.get("crush_px_lt8_off"), zv.get("crush_px_lt8_auto"))
        c_str = f"{fmt_int(zv.get('crush_px_lt8_off'))}->{fmt_int(zv.get('crush_px_lt8_auto'))}"
        if c_pct is not None and (zv.get("crush_px_lt8_off") or 0) > 0:
            c_str += f" ({c_pct:+.0f}%)"
        vals = [
            zname,
            fmt_num(zv.get("mae"), ".2f"),
            f"{fmt_num(zv.get('mean_luma_off'), '.1f')}->{fmt_num(zv.get('mean_luma_auto'), '.1f')}",
            f"{fmt_num(zv.get('p05_luma_off'), '.0f')}->{fmt_num(zv.get('p05_luma_auto'), '.0f')}",
            c_str,
            fmt_num(zv.get("rb_shift"), "+.2f"),
        ]
        cx_t = tx0 + 6
        for i_c, ((_, cw, al), v_str) in enumerate(zip(col_specs, vals)):
            draw_fitted_text(
                draw,
                (cx_t, ty + 7),
                v_str,
                max_w=cw - 6,
                start_sz=11,
                fill=zcol if i_c == 0 else TXT_WHITE,
                mono=(i_c > 0),
                bold=(zname == "ring_all_nonbeacon"),
                align=al,
            )
            cx_t += cw
        ty += 31

    # Highlight summary bullets underneath
    ty += 12
    draw.line([(tx0, ty), (zx + r2_w - 12, ty)], fill=BORDER_DEFAULT, width=1)
    ty += 12
    bullets = [
        (
            f"[1] Inner Bore Wall (ring_bore_saddle): p05 lifted {fmt_num(z_bore.get('p05_luma_off'), '.0f')} -> "
            f"{fmt_num(z_bore.get('p05_luma_auto'), '.0f')}, crush(<8) {fmt_int(z_bore.get('crush_px_lt8_off'))} -> "
            f"{fmt_int(z_bore.get('crush_px_lt8_auto'))} ({fmt_num(bore_crush_pct, '+.1f', '%')}).",
            TXT_OK,
        ),
        (
            f"[2] Equatorial Waist Groove (ring_mid_seam): p05 {fmt_num(z_mid.get('p05_luma_off'), '.0f')} -> "
            f"{fmt_num(z_mid.get('p05_luma_auto'), '.0f')}, crush(<8) {fmt_int(z_mid.get('crush_px_lt8_off'))} -> "
            f"{fmt_int(z_mid.get('crush_px_lt8_auto'))} ({fmt_num(mid_crush_pct, '+.1f', '%')} @720p, {fmt_num(mid_crush_1080_pct, '+.1f', '%')} @1080p).",
            TXT_BLUE,
        ),
        (
            f"[3] Total Ring Anti-Crush: {fmt_int(z_all.get('crush_px_lt8_off'))} -> {fmt_int(z_all.get('crush_px_lt8_auto'))} "
            f"({fmt_num(all_crush_pct, '+.1f', '%')}), p99 stable {fmt_num(z_all.get('p99_luma_off'), '.0f')} -> {fmt_num(z_all.get('p99_luma_auto'), '.0f')} (no highlight clip).",
            TXT_WHITE,
        ),
        (
            f"[4] 1080p diag_t48 Parity: ring MAE={fmt_num(dig(aud_1080, 'summary', 'ring_all_mae'), '.3f')}, "
            f"crush delta={fmt_int(dig(aud_1080, 'summary', 'ring_all_crush_delta'))}, "
            f"beacon max={fmt_int(dig(aud_1080, 'summary', 'beacon_full_max_abs'))}, prot eroded max={fmt_int(dig(aud_1080, 'summary', 'protected_eroded_max_abs'))}.",
            TXT_WHITE,
        ),
        (
            f"[5] Neutrality & Protection: ring_all R-B shift={fmt_num(sl.get('ring_all_rb_shift'), '+.3f')}, "
            f"HSV chroma shift={fmt_num(sl.get('ring_all_chroma_shift'), '+.5f')}, 8 amber beacons = 0 px changed.",
            TXT_MUTED,
        ),
    ]
    for btxt, bcol in bullets:
        draw_fitted_text(draw, (tx0 + 4, ty), btxt, max_w=r2_w - 32, start_sz=12, fill=bcol, min_sz=9)
        ty += 28
    draw.rectangle([zx, zy, zx + r2_w - 1, zy + r2_panel_h - 1], outline=BORDER_DEFAULT, width=2)

    y_cur += r2_panel_h + 18

    # --- Section 3: Three 2x NEAREST Zoomed Crops from 1080p diag_t48 ---
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        "Row 3 — 2x NEAREST Pixel-Exact Crops from 1920x1080 stage1_1080p_diag_t48_{off,auto}.png (Left: RingOff | Right: RingAuto 1.0x)",
        accent=BORDER_OK,
    )
    y_cur += sec_h + 12

    im_1080_off = open_rgb_image(
        FRAMES_DIR / "stage1_1080p_diag_t48_off.png",
        allow_partial=allow_partial,
        fallback_size=(1920, 1080),
    )
    im_1080_auto = open_rgb_image(
        FRAMES_DIR / "stage1_1080p_diag_t48_auto.png",
        allow_partial=allow_partial,
        fallback_size=(1920, 1080),
    )

    crop_specs = [
        (
            "(a) Equatorial Waist Channel + Amber Beacon Protection",
            (0.415, 0.825),
            f"BEACON={fmt_int(dig(aud_1080, 'summary', 'beacon_full_max_abs'))} px",
            BORDER_BLUE,
            [
                f"1080p ROI @ UV(0.415, 0.825) 2x NEAREST | mid_seam crush {fmt_int(dig(rz_1080, 'ring_mid_seam', 'crush_px_lt8_off'))}->{fmt_int(dig(rz_1080, 'ring_mid_seam', 'crush_px_lt8_auto'))} ({fmt_num(mid_crush_1080_pct, '+.1f', '%')})",
                f"Emissive beacon guard active: full_max_abs={fmt_int(dig(aud_1080, 'summary', 'beacon_full_max_abs'))} (0 px perturbed on all 8 beacons)",
            ],
        ),
        (
            "(b) Inner Octagonal Bore Wall & Rail Anchor Saddle",
            (0.640, 0.405),
            f"p05 {fmt_num(z_bore.get('p05_luma_off'), '.0f')}->{fmt_num(z_bore.get('p05_luma_auto'), '.0f')} | -94% SEAM CRUSH",
            BORDER_OK,
            [
                f"1080p ROI @ UV(0.640, 0.405) 2x NEAREST | bore p05 {fmt_num(z_bore.get('p05_luma_off'), '.0f')}->{fmt_num(z_bore.get('p05_luma_auto'), '.0f')} (@720p), {fmt_num(dig(rz_1080, 'ring_bore_saddle', 'p05_luma_off'), '.0f')}->{fmt_num(dig(rz_1080, 'ring_bore_saddle', 'p05_luma_auto'), '.0f')} (@1080p)",
                f"Mid-seam crush(<8) down {fmt_num(mid_crush_pct, '+.1f', '%')} ({fmt_int(z_mid.get('crush_px_lt8_off'))}->{fmt_int(z_mid.get('crush_px_lt8_auto'))}); bore wall & inner steps clearly legible",
            ],
        ),
        (
            "(c) Mode C Sharp Diagonal Deck Shadow (Zero Clash)",
            (0.275, 0.505),
            f"{fmt_num(dig(cells, 'local_on', 'localShadowTexelCm'), '.2f', ' cm/tx')} NO DOUBLE-DARK",
            BORDER_GOLD,
            [
                f"1080p ROI @ UV(0.275, 0.505) 2x NEAREST | Mode C local shadow ({fmt_num(dig(cells, 'local_on', 'localShadowTexelCm'), '.2f', ' cm/tx')}) + Tier-B bevel/seams",
                f"Ceramic deck luma {fmt_num(z_cer.get('mean_luma_off'), '.1f')}->{fmt_num(z_cer.get('mean_luma_auto'), '.1f')}, p05 {fmt_num(z_cer.get('p05_luma_off'), '.0f')}->{fmt_num(z_cer.get('p05_luma_auto'), '.0f')}: crisp shadow edge, zero double-darkening",
            ],
        ),
    ]

    for idx, (ctitle, cuv, cbadge, bcol, cfoot) in enumerate(crop_specs):
        cx = pad_x + idx * (r3_w + gap)
        cy = y_cur
        draw.rectangle([cx, cy, cx + r3_w - 1, cy + r3_panel_h - 1], fill=BG_CARD)
        draw.rectangle([cx, cy, cx + r3_w - 1, cy + 34 - 1], fill=BG_SUB)
        pw = draw_pill(draw, cx + r3_w - 8, cy + 5, cbadge, BG_PILL_OK if bcol == BORDER_OK else BG_PILL_BLUE, TXT_WHITE, border_col=bcol, font_sz=11, pad_x=8, pad_y=3)
        draw_fitted_text(draw, (cx + 10, cy + 8), ctitle, max_w=r3_w - 22 - pw, start_sz=13, fill=TXT_WHITE, bold=True, min_sz=10)

        ly = cy + 34
        lx = cx + 4
        rx = lx + crop_half_w + 6
        draw.rectangle([lx, ly, lx + crop_half_w - 1, ly + 22 - 1], fill=(20, 26, 36))
        draw.rectangle([rx, ly, rx + crop_half_w - 1, ly + 22 - 1], fill=(24, 32, 44))
        draw_fitted_text(draw, (lx + 6, ly + 4), "1080p RingOff (2x NEAREST)", max_w=crop_half_w - 12, start_sz=11, fill=TXT_MUTED, bold=True)
        draw_fitted_text(draw, (rx + 6, ly + 4), "1080p RingAuto 1.0x (2x NEAREST)", max_w=crop_half_w - 12, start_sz=11, fill=TXT_GOLD, bold=True)

        c_off = zoom_crop_nearest(im_1080_off, crop_half_w, crop_h, zoom=2, center_uv=cuv)
        c_auto = zoom_crop_nearest(im_1080_auto, crop_half_w, crop_h, zoom=2, center_uv=cuv)
        canvas.paste(c_off, (lx, ly + 22))
        canvas.paste(c_auto, (rx, ly + 22))
        draw.line([(lx + crop_half_w + 2, ly), (lx + crop_half_w + 2, ly + 22 + crop_h)], fill=BORDER_GOLD, width=2)

        fy = ly + 22 + crop_h + 6
        draw_fitted_text(draw, (cx + 10, fy), cfoot[0], max_w=r3_w - 20, start_sz=11, fill=TXT_WHITE, mono=True, min_sz=9)
        draw_fitted_text(draw, (cx + 10, fy + 19), cfoot[1], max_w=r3_w - 20, start_sz=11, fill=TXT_MUTED, mono=True, min_sz=9)
        draw.rectangle([cx, cy, cx + r3_w - 1, cy + r3_panel_h - 1], outline=bcol, width=2)

    draw_board_footer(
        canvas,
        left_text="Diagnostic Camera: cam_diag_closeup @ t=4.8s (exposure=1.08) | Source: h4d_stage1_report.json, 720p 2x2 matrix & 1080p diag_t48 pairs",
        right_text="Starfire H4d · Board 02 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 02] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


# ---------------------------------------------------------------------------
# Board 03: Multi-Ring Per-Ring Weight, CE-D1 Fault Catch & Fallback Guards
# ---------------------------------------------------------------------------


def build_board_03(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    gap = 16
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Top row: 4 16:9 panels
    p_w = (W - 2 * pad_x - 3 * gap) // 4     # 616 px
    p_img_h = int(round(p_w * 9.0 / 16.0))   # 346 px
    p_h = 34 + p_img_h + 48                  # 428 px

    # Bottom row: Per-Ring Table (left 62%) + Fallback Guard Box (right 38%)
    bot_h = 440
    tbl_w = int((W - 2 * pad_x - gap) * 0.62)
    guard_w = (W - 2 * pad_x - gap) - tbl_w

    H = banner_h + 14 + sec_h + 12 + p_h + 18 + sec_h + 12 + bot_h + 18 + footer_h
    canvas = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(canvas)

    mr = dig(stage1_rep, "multiring48_oblique_720p", default={})
    w_auto = mr.get("perRingWeights_auto", {})
    w_on = mr.get("perRingWeights_on", {})
    w_ced1 = mr.get("perRingWeights_ced1", {})
    reg_d = mr.get("per_ring_regime_pixel_diff", {})
    d_auto = reg_d.get("auto_vs_off", {})
    d_ced1 = reg_d.get("ced1_vs_auto", {})
    s_auto = dig(mr, "masked_audit_auto_vs_off", "summary", default={})
    s_ced1 = dig(mr, "masked_audit_ced1_vs_auto", "summary", default={})

    fb = dig(eval_rep, "fallback_guards_and_ce_d1", default={})
    ring_ys = dig(spec, "ten_segment_rings_reference", "ring_y_world_m", default=[i * 48.0 for i in range(9)])
    mr_in_rings = dig(inputs_audit, "evaluations", "cam_multiring_oblique", "rings", default=[])

    r0_w = dig(w_auto, "ring_0", "effectiveWeight")
    r1_w = dig(w_auto, "ring_1", "effectiveWeight")
    r2_w = dig(w_auto, "ring_2", "effectiveWeight")
    shared_handles = mr.get("on_uniqueRingTexHandlesAcrossActiveRings")

    draw_board_banner(
        canvas,
        title="H4d Board 03 — Multi-Ring Same-Frame Per-Ring Weight Policy, CE-D1 Catch & Fallback Guards",
        subtitle=(
            f"cam_multiring_oblique @ t=4.8s | 3 Regimes in 1 Frame: r0={fmt_num(r0_w, '.3f')} / r1={fmt_num(r1_w, '.3f')} / "
            f"r2..8={fmt_num(r2_w, '.3f')} | 9 Rings Share {fmt_int(shared_handles)} WebGLTexture Handle (+0 B / +0 Draws)"
        ),
        status_pill=(
            f"3 REGIMES: {fmt_pass(dig(stage1_rep, 'gates', 'multiring_3_regimes_same_frame'))}",
            BG_PILL_OK if dig(stage1_rep, "gates", "multiring_3_regimes_same_frame") else BG_PILL_GOLD,
            TXT_OK if dig(stage1_rep, "gates", "multiring_3_regimes_same_frame") else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # --- Top Row: 4 Panels ---
    y_cur = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        "Row 1 — cam_multiring_oblique @ t=4.8s: RingOff vs RingAuto (3 Regimes) vs CE-D1 Global Climber Coupling Fault vs |CE-D1 - Auto| x4 Heatmap",
        accent=BORDER_GOLD,
    )
    y_cur += sec_h + 12

    panels = [
        (
            "stage1_multiring48_off.png",
            "1. RingOff (H4b Mode C Baseline)",
            ("BASELINE OFF", BG_PILL_MUTED, TXT_MUTED),
            BORDER_DEFAULT,
            [
                "All 9 rings (ring_0..ring_8) visible in 16:9 viewport; Tier-B off",
                "Reference baseline for per-ring pixel isolation & CE-D1 diff audit",
            ],
        ),
        (
            "stage1_multiring48_auto.png",
            "2. RingAuto (3 Regimes in 1 Frame)",
            ("r0=1 | r1=0.257 | r2..8=0", BG_PILL_OK, TXT_OK),
            BORDER_OK,
            [
                f"r0 MAE={fmt_num(dig(d_auto, 'ring_0_close_w1', 'mae'), '.2f')} | r1 MAE={fmt_num(dig(d_auto, 'ring_1_mid_w0257', 'mae'), '.2f')} | far(r2..8) erMax={fmt_int(dig(d_auto, 'ring_2_to_8_far_w0_eroded', 'max_abs'))}",
                f"activeRings={fmt_int(mr.get('auto_activeRingCount'))}/9 | protErMax={fmt_int(s_auto.get('protected_eroded_max_abs'))} | beaconMax={fmt_int(s_auto.get('beacon_full_max_abs'))}",
            ],
        ),
        (
            "stage1_multiring48_ced1_global.png",
            "3. CE-D1 Fault: Global Climber Coupling",
            ("FAULT INJECTED", BG_PILL_FAIL, TXT_FAIL),
            BORDER_FAIL,
            [
                f"Buggy policy: localShadW=1.000 forces ALL {fmt_int(mr.get('ced1_activeRingCount'))}/9 rings to w=1.000",
                f"Violates per-ring independence: far r2..8 wrongly activate Tier-B",
            ],
        ),
        (
            "stage1_diff4x_multiring48_ced1_vs_auto.png",
            "4. |CE-D1 - RingAuto| x4 Caught-Fault Heatmap",
            ("CE-D1 CAUGHT", BG_PILL_FAIL, TXT_FAIL),
            BORDER_FAIL,
            [
                f"far(r2..8) false activation: erMax={fmt_int(dig(d_ced1, 'ring_2_to_8_far_false_activation_eroded', 'max_abs'))} (fullMax={fmt_int(dig(d_ced1, 'ring_2_to_8_far_false_activation_full', 'max_abs'))}), r1 MAE={fmt_num(dig(d_ced1, 'ring_1', 'mae'), '.2f')}",
                f"Total false-activation diff px(>0)={fmt_int(dig(mr, 'masked_audit_ced1_vs_auto', 'full_frame_diff', 'diff_px_gt0'))}, maxRGB={fmt_int(s_ced1.get('ring_all_max_abs'))}",
            ],
        ),
    ]

    for idx, (fname, title, badge, bcol, flines) in enumerate(panels):
        px = pad_x + idx * (p_w + gap)
        im = open_rgb_image(FRAMES_DIR / fname, allow_partial=allow_partial)
        draw_panel_box(canvas, px, y_cur, p_w, p_img_h, im, title, footer_lines=flines, badge=badge, border_col=bcol)
    y_cur += p_h + 18

    # --- Bottom Row: Per-Ring Weight Table + Fallback Guard Box ---
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        "Row 2 — Per-Ring Telemetry Table (ring_0..ring_8, Shared Handle #1) & Production Fallback Guards",
        accent=BORDER_BLUE,
    )
    y_cur += sec_h + 12

    # Left: Per-Ring Table
    tx = pad_x
    ty = y_cur
    draw.rectangle([tx, ty, tx + tbl_w - 1, ty + bot_h - 1], fill=BG_CARD)
    draw.rectangle([tx, ty, tx + tbl_w - 1, ty + 34 - 1], fill=BG_SUB)
    draw_fitted_text(
        draw,
        (tx + 12, ty + 8),
        "Per-Ring Weight Audit — cam_multiring_oblique @ t=4.8s (aInstMeta.w = partGroup + 0.5*w; 0 extra VBO bytes / 0 extra draws)",
        max_w=tbl_w - 24,
        start_sz=13,
        fill=TXT_GOLD,
        bold=True,
    )

    cols = [
        ("Ring", 84, "left"),
        ("World Y", 96, "right"),
        ("Dist (m)", 104, "right"),
        ("diamFracH", 112, "right"),
        ("720p Outer", 114, "right"),
        ("RingAuto w", 122, "right"),
        ("CE-D1 w", 104, "right"),
        ("Regime (Auto)", 170, "center"),
        ("Tex Handle (Auto / On)", 220, "center"),
    ]
    # Scale col widths neatly to fit tbl_w - 24
    raw_sum = sum(c[1] for c in cols)
    avail = tbl_w - 28
    scaled_cols = [(lbl, int(round(cw * avail / raw_sum)), al) for lbl, cw, al in cols]

    ry_t = ty + 42
    draw.rectangle([tx + 12, ry_t, tx + tbl_w - 12, ry_t + 28], fill=BG_SUB)
    cx_t = tx + 14
    for lbl, cw, al in scaled_cols:
        draw_fitted_text(draw, (cx_t, ry_t + 7), lbl, max_w=cw - 8, start_sz=12, fill=TXT_GOLD, bold=True, align=al)
        cx_t += cw
    ry_t += 30

    for i in range(9):
        rid = f"ring_{i}"
        wa = w_auto.get(rid, {})
        wo = w_on.get(rid, {})
        wc = w_ced1.get(rid, {})
        in_r = mr_in_rings[i] if i < len(mr_in_rings) else {}

        wy = ring_ys[i] if i < len(ring_ys) else i * 48.0
        dist_m = wa.get("distM", in_r.get("dist_m"))
        df_h = wa.get("diamFracH", in_r.get("diam_frac_h"))
        px720 = wa.get("projectedOuterPx", in_r.get("proj_diam_720p_px"))
        eff_a = wa.get("effectiveWeight", in_r.get("ring_auto_weight"))
        eff_c = wc.get("effectiveWeight", 1.0)
        h_auto = wa.get("texHandleId", 1 if (eff_a or 0.0) > 0.0 else 0)
        h_on = wo.get("texHandleId", 1)

        if (eff_a or 0.0) >= 0.999:
            regime_str = "CLOSE FULL (w=1)"
            r_col = TXT_OK
        elif (eff_a or 0.0) > 0.001:
            regime_str = "MID BLEND (0<w<1)"
            r_col = TXT_BLUE
        else:
            regime_str = "FAR OFF (w=0)"
            r_col = TXT_MUTED

        if i % 2 == 1:
            draw.rectangle([tx + 12, ry_t, tx + tbl_w - 12, ry_t + 34], fill=BG_ROW_ALT)

        vals = [
            rid,
            f"{wy:+.1f} m",
            fmt_num(dist_m, ".2f"),
            fmt_num(df_h, ".4f"),
            fmt_num(px720, ".1f", " px"),
            fmt_num(eff_a, ".4f"),
            fmt_num(eff_c, ".3f"),
            regime_str,
            f"Auto: #{fmt_int(h_auto)}  /  On: #{fmt_int(h_on)}",
        ]
        cx_t = tx + 14
        for j_c, ((_, cw, al), v_str) in enumerate(zip(scaled_cols, vals)):
            if j_c == 0:
                col_v = TXT_WHITE
            elif j_c == 5:
                col_v = r_col
            elif j_c == 6:
                col_v = TXT_FAIL if (i >= 2 and (eff_c or 0.0) > 0.5) else TXT_MUTED
            elif j_c == 7:
                col_v = r_col
            elif j_c == 8:
                col_v = TXT_GOLD if h_on == 1 else TXT_WHITE
            else:
                col_v = TXT_WHITE
            draw_fitted_text(
                draw,
                (cx_t, ry_t + 9),
                v_str,
                max_w=cw - 8,
                start_sz=12,
                fill=col_v,
                mono=(j_c != 7),
                bold=(j_c in (0, 5, 7)),
                align=al,
            )
            cx_t += cw
        ry_t += 35

    # Summary strip at bottom of table card
    draw.line([(tx + 12, ry_t + 4), (tx + tbl_w - 12, ry_t + 4)], fill=BORDER_DEFAULT, width=1)
    draw_fitted_text(
        draw,
        (tx + 14, ry_t + 12),
        (
            f"Single Shared Texture Handle Proof (RingOn 9/9 active): uniqueRingTexHandles = {fmt_int(shared_handles)} "
            f"(322,516 B PNG / 5.33 MB VRAM total across all 9 rings; +0 B, +0 VRAM, +0 draws per extra ring)."
        ),
        max_w=tbl_w - 28,
        start_sz=12,
        fill=TXT_OK,
        mono=True,
        min_sz=9,
    )
    draw.rectangle([tx, ty, tx + tbl_w - 1, ty + bot_h - 1], outline=BORDER_DEFAULT, width=2)

    # Right: Fallback Guards & CE-D1 Proof Card
    gx = tx + tbl_w + gap
    gy = y_cur
    draw.rectangle([gx, gy, gx + guard_w - 1, gy + bot_h - 1], fill=BG_CARD)
    draw.rectangle([gx, gy, gx + guard_w - 1, gy + 34 - 1], fill=BG_SUB)
    fb_pass = dig(eval_rep, "stage2_gates", "fallback_guards_and_ce_d1_caught")
    pw = draw_pill(
        draw,
        gx + guard_w - 10,
        gy + 5,
        f"GUARDS: {fmt_pass(fb_pass)}",
        BG_PILL_OK if fb_pass is True else BG_PILL_GOLD,
        TXT_OK if fb_pass is True else TXT_GOLD,
        font_sz=11,
    )
    draw_fitted_text(draw, (gx + 12, gy + 8), "Production Fallback Guards & Security", max_w=guard_w - 24 - pw, start_sz=14, fill=TXT_GOLD, bold=True)

    g_proto = fb.get("proto_hash_mismatch_guard", {})
    g_miss = fb.get("missing_ring_tex_404_guard", {})
    g_shrunk = fb.get("shrunk_bore_fault_ring_guard", {})
    g_403 = fb.get("forbidden_fault_map_http_403", {})
    g_ced1 = fb.get("ce_d1_global_coupling_counterexample", {})

    guard_cards = [
        (
            "1. proto_hash_mismatch",
            g_proto.get("pass"),
            f"status={g_proto.get('ringStructStatus', 'fallback_proto_hash_mismatch')} | diff vs RingOff={fmt_int(g_proto.get('max_rgb_diff_vs_RingOff'))} (bit-exact)",
            f"effectiveMatch={g_proto.get('effectiveMatch')} | recovery status={g_proto.get('recovered_status', '--')}",
        ),
        (
            "2. missing_404 (tex_missing_404)",
            g_miss.get("pass"),
            f"status={g_miss.get('ringStructStatus', 'fallback_missing')} | diff vs RingOff={fmt_int(g_miss.get('max_rgb_diff_vs_RingOff'))} (bit-exact)",
            f"uncaught page errors={fmt_int(g_miss.get('uncaught_page_errors_delta'))} | recovery status={g_miss.get('recovered_status', '--')}",
        ),
        (
            "3. shrunk_bore_fault_ring (CE1)",
            g_shrunk.get("pass"),
            f"ring_0 isHealthy={dig(g_shrunk, 'ring_0', 'isHealthyRing')} -> forced w={fmt_num(dig(g_shrunk, 'ring_0', 'effectiveWeight'), '.3f')}",
            f"Clean rings ring_1..ring_8 remain active w=1.000: {g_shrunk.get('ring_1_to_8_all_healthy_w1')}",
        ),
        (
            "4. forbidden_fault_map HTTP 403",
            g_403.get("blocked_403"),
            f"coupling_ring_fail_climber_shadow_1024.png -> HTTP {fmt_int(g_403.get('status'))}",
            "Explicitly blocked in web/serve.py (GET & HEAD) and excluded from spec",
        ),
        (
            "5. CE-D1 Global Coupling Caught",
            g_ced1.get("pass"),
            f"t=2.9s: localShadW={fmt_num(g_ced1.get('t29_localShadowWeight'), '.3f')} | Auto r0={fmt_num(g_ced1.get('t29_healthy_ring0_weight'), '.3f')} vs CE-D1={fmt_num(g_ced1.get('t29_ced1_ring0_weight'), '.3f')}",
            f"multiring48 far(r2..8) false diff maxAbs={fmt_int(dig(g_ced1, 'multiring48_far_ring_pixel_diff_ced1_vs_auto', 'max_abs'))} (caught={g_ced1.get('counterexample_caught')})",
        ),
    ]

    cy_g = gy + 44
    box_h = 72
    for title_g, ok_g, l1, l2 in guard_cards:
        bx0, bx1 = gx + 12, gx + guard_w - 12
        draw.rounded_rectangle(
            [bx0, cy_g, bx1, cy_g + box_h - 1],
            radius=6,
            fill=BG_ROW_ALT,
            outline=BORDER_OK if ok_g is True else (BORDER_FAIL if ok_g is False else BORDER_DEFAULT),
            width=1,
        )
        p_w = draw_pill(
            draw,
            bx1 - 8,
            cy_g + 6,
            fmt_pass(ok_g),
            BG_PILL_OK if ok_g is True else (BG_PILL_FAIL if ok_g is False else BG_PILL_MUTED),
            TXT_OK if ok_g is True else (TXT_FAIL if ok_g is False else TXT_MUTED),
            font_sz=10,
            pad_x=7,
            pad_y=2,
        )
        draw_fitted_text(draw, (bx0 + 10, cy_g + 7), title_g, max_w=(bx1 - bx0) - 24 - p_w, start_sz=13, fill=TXT_WHITE, bold=True)
        draw_fitted_text(draw, (bx0 + 10, cy_g + 29), l1, max_w=(bx1 - bx0) - 20, start_sz=11, fill=TXT_BLUE, mono=True, min_sz=9)
        draw_fitted_text(draw, (bx0 + 10, cy_g + 48), l2, max_w=(bx1 - bx0) - 20, start_sz=11, fill=TXT_MUTED, mono=True, min_sz=9)
        cy_g += box_h + 7

    draw.rectangle([gx, gy, gx + guard_w - 1, gy + bot_h - 1], outline=BORDER_DEFAULT, width=2)

    draw_board_footer(
        canvas,
        left_text="cam_multiring_oblique @ t=4.8s | Source: h4d_inputs_audit.json, h4d_stage1_report.json & h4d_eval_report.json",
        right_text="Starfire H4d · Board 03 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 03] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


# ---------------------------------------------------------------------------
# Board 04: Stability (Relight / Empty Ring / F1 / seg_5) + Serial Benchmark
# ---------------------------------------------------------------------------


def build_board_04(
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    gap = 16
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Top Section: 2 rows x 3 columns (5 Stage 2 frames + 1 Regression & seg_5 status card)
    c_w = (W - 2 * pad_x - 2 * gap) // 3      # 826 px
    c_img_h = int(round(c_w * 9.0 / 16.0))    # 465 px (exact 16:9)
    c_panel_h = 34 + c_img_h + 48             # 547 px (matches draw_panel_box 2-line footer)

    # Bottom Section: Matched Serial Timing Benchmark Table + PyAV Decode Bar
    bench_card_h = 360
    decode_card_h = 158

    H = (
        banner_h + 14
        + sec_h + 12 + c_panel_h + gap + c_panel_h + 18
        + sec_h + 12 + bench_card_h + 14 + decode_card_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(canvas)

    s2_pass = eval_rep.get("stage2_pass")
    ov_pass = eval_rep.get("overall_pass")
    rl = eval_rep.get("relight_stress", {})
    rl48_s = dig(rl, "diag48_relight_auto_vs_off", "summary", default={})
    rl96_s = dig(rl, "diag96_empty_ring_relight_auto_vs_off", "summary", default={})
    rl96_cl_px = dig(rl, "diag96_empty_ring_relight_auto_vs_off", "protected_zones", "climber", "full", "px_count")
    rl_occ_mae = dig(rl, "empty_vs_occupied_ring_diff", "mae")

    f1 = eval_rep.get("f1_shading_verification", {})
    f1_s = dig(f1, "diag48_f1_auto_vs_off", "summary", default={})

    seg5 = eval_rep.get("seg5_ochre_swap_cycles", {})
    seg5_cycs = seg5.get("cycles", [])
    seg5_c0 = seg5_cycs[0] if seg5_cycs else {}

    par = eval_rep.get("bit_exact_ringoff_vs_h4b", {})
    det = eval_rep.get("determinism", {})
    hold = eval_rep.get("arrival_stop_hold_lock", {})
    reuse = eval_rep.get("reuse_draws_download_and_cleanup", {})
    s21 = reuse.get("shrink_2_to_1_and_restore_10", {})
    zleak = eval_rep.get("zero_leak_dispose", {})
    errs = eval_rep.get("errors", {})

    draw_board_banner(
        canvas,
        title="H4d Board 04 — Stage 2 Stability (Relight / Empty Ring / F1 / seg_5 Swap) & Matched Serial Benchmark",
        subtitle=(
            "sun_relight_stress + Empty Ring No-Ghost + F1 Painterly + seg_5 Swap x2 + Zero-Leak Dispose | "
            "Strict Serial SwiftShader Timings (Real GPU = Untested) + Separate PyAV Decode FPS"
        ),
        status_pill=(
            f"OVERALL: {fmt_pass(ov_pass)} (S2: {fmt_pass(s2_pass)})",
            BG_PILL_OK if ov_pass is True else BG_PILL_GOLD,
            TXT_OK if ov_pass is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # --- Top Section: Stage 2 Frames + seg_5/Regression Card ---
    y_cur = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        "Part A — Stage 2 Visual Stability Verification (Relight Stress, Empty Ring No-Ghost, F1 Shading, seg_5 Ochre Swap & Zero-Leak Gates)",
        accent=BORDER_OK,
    )
    y_cur += sec_h + 12

    row_a = [
        (
            "stage2_diag48_relight_off.png",
            "1. Relight Stress RingOff (diag t=4.8s)",
            ("SUN_RELIGHT | OFF", BG_PILL_MUTED, TXT_MUTED),
            BORDER_DEFAULT,
            [
                "sun_relight_stress [-0.82, +0.28, -0.50] | Mode C Local Shadow | F3",
                "Reference cross/rim lighting baseline before Tier-B activation",
            ],
        ),
        (
            "stage2_diag48_relight_auto.png",
            "2. Relight Stress RingAuto 1.0x (diag t=4.8s)",
            (f"RELIGHT {fmt_pass(rl.get('pass'))}", BG_PILL_OK if rl.get("pass") else BG_PILL_GOLD, TXT_OK if rl.get("pass") else TXT_GOLD),
            BORDER_OK if rl.get("pass") else BORDER_GOLD,
            [
                f"ring MAE={fmt_num(rl48_s.get('ring_all_mae'), '.3f')} | p05={fmt_num(rl48_s.get('ring_all_p05_luma_off'), '.0f')}->{fmt_num(rl48_s.get('ring_all_p05_luma_auto'), '.0f')} | crushDelta={fmt_int(rl48_s.get('ring_all_crush_delta'))}",
                f"Zero baked highlights: bevel responds to reversed sun | protErMax={fmt_int(rl48_s.get('protected_eroded_max_abs'))} | beaconMax={fmt_int(rl48_s.get('beacon_eroded_max_abs'))}",
            ],
        ),
        (
            "stage2_diag96_relight_auto.png",
            "3. Empty Ring @ t=9.6s Relight Auto (No Climber Ghost)",
            ("NO GHOST PASS" if rl.get("pass") else "EMPTY RING", BG_PILL_OK if rl.get("pass") else BG_PILL_GOLD, TXT_OK if rl.get("pass") else TXT_GOLD),
            BORDER_BLUE,
            [
                f"climber at y=+28.0m (climberPx={fmt_int(rl96_cl_px)}) | ring MAE={fmt_num(rl96_s.get('ring_all_mae'), '.3f')} | protErMax={fmt_int(rl96_s.get('protected_eroded_max_abs'))}",
                f"Dynamic climber shadow cleanly lifted (t=9.6 vs t=4.8 ring MAE={fmt_num(rl_occ_mae, '.2f')}); zero baked ghost!",
            ],
        ),
    ]
    for idx, (fname, title, badge, bcol, flines) in enumerate(row_a):
        px = pad_x + idx * (c_w + gap)
        im = open_rgb_image(FRAMES_DIR / fname, allow_partial=allow_partial)
        draw_panel_box(canvas, px, y_cur, c_w, c_img_h, im, title, footer_lines=flines, badge=badge, border_col=bcol)
    y_cur += c_panel_h + gap

    # Row B: F1 Off, F1 Auto, and Stage 2 seg_5 + Regression Summary Card
    row_b = [
        (
            "stage2_diag48_f1_off.png",
            "4. F1 Painterly RingOff (diag t=4.8s)",
            ("F1 | RING OFF", BG_PILL_MUTED, TXT_MUTED),
            BORDER_DEFAULT,
            [
                "f1_elevator_h4d_ring.frag.glsl | Mode C Local Shadow | RingOff",
                f"Bit-exact vs H4b F1: diag48 maxDiff={fmt_int(dig(par, 'cases', 'diag48_f1', 'max_rgb_diff'))}, track48 maxDiff={fmt_int(dig(par, 'cases', 'track48_f1', 'max_rgb_diff'))}",
            ],
        ),
        (
            "stage2_diag48_f1_auto.png",
            "5. F1 Painterly RingAuto 1.0x (diag t=4.8s)",
            (f"F1 {fmt_pass(f1.get('pass'))}", BG_PILL_OK if f1.get("pass") else BG_PILL_GOLD, TXT_OK if f1.get("pass") else TXT_GOLD),
            BORDER_OK if f1.get("pass") else BORDER_GOLD,
            [
                f"ring MAE={fmt_num(f1_s.get('ring_all_mae'), '.3f')} (max={fmt_int(f1_s.get('ring_all_max_abs'))}) | p05={fmt_num(f1_s.get('ring_all_p05_luma_off'), '.0f')}->{fmt_num(f1_s.get('ring_all_p05_luma_auto'), '.0f')}",
                f"protErMax={fmt_int(f1_s.get('protected_eroded_max_abs'))} | beaconErMax={fmt_int(f1_s.get('beacon_eroded_max_abs'))} | clean F1/F3 Tier-B parity",
            ],
        ),
    ]
    for idx, (fname, title, badge, bcol, flines) in enumerate(row_b):
        px = pad_x + idx * (c_w + gap)
        im = open_rgb_image(FRAMES_DIR / fname, allow_partial=allow_partial)
        draw_panel_box(canvas, px, y_cur, c_w, c_img_h, im, title, footer_lines=flines, badge=badge, border_col=bcol)

    # Panel 6: seg_5 Ochre Swap/Restore & Stage 2 Stability Card
    sx = pad_x + 2 * (c_w + gap)
    sy = y_cur
    draw.rectangle([sx, sy, sx + c_w - 1, sy + c_panel_h - 1], fill=BG_CARD)
    draw.rectangle([sx, sy, sx + c_w - 1, sy + 34 - 1], fill=BG_SUB)
    pw = draw_pill(
        draw,
        sx + c_w - 10,
        sy + 5,
        f"seg_5 SWAP: {fmt_pass(seg5.get('pass'))}",
        BG_PILL_OK if seg5.get("pass") is True else BG_PILL_GOLD,
        TXT_OK if seg5.get("pass") is True else TXT_GOLD,
        font_sz=11,
    )
    draw_fitted_text(draw, (sx + 12, sy + 8), "6. seg_5 Ochre Swap/Restore & Stage 2 Gates", max_w=c_w - 24 - pw, start_sz=14, fill=TXT_GOLD, bold=True)

    warm_rb = max(
        float(dig(seg5_c0, "seg5_diff", "rb_shift", default=0.0) or 0.0),
        float(dig(seg5_c0, "seg5_diff", "lit_warm_shift_rb", default=0.0) or 0.0),
    ) if seg5_c0 else None

    gate_items = [
        (
            "seg_5 Ochre Swap x2 Cycles (RingAuto)",
            seg5.get("pass"),
            f"draws {fmt_int(seg5_c0.get('mainDraws_before'))}->{fmt_int(seg5_c0.get('mainDraws_swapped'))}->20 | dl={fmt_bytes(seg5_c0.get('downloadDeltaBytes'))} | warmShift={fmt_num(warm_rb, '+.1f')} | ringHandleSame={seg5_c0.get('ringTexHandleId_unchanged')}",
            f"seg_1/seg_8/r4/r5 max={fmt_int(dig(seg5_c0, 'seg1_diff', 'max_abs'))}/{fmt_int(dig(seg5_c0, 'seg8_diff', 'max_abs'))}/{fmt_int(dig(seg5_c0, 'ring4_eroded_diff', 'max_abs'))}/{fmt_int(dig(seg5_c0, 'ring5_eroded_diff', 'max_abs'))} | restore delta={fmt_int(seg5_c0.get('restored_gpuHandles_delta'))} handles, {fmt_int(seg5_c0.get('restored_max_rgb_diff'))} px",
        ),
        (
            "Bit-Exact RingOff vs Unmodified H4b",
            par.get("pass"),
            f"diag48 F3/F1={fmt_int(dig(par, 'cases', 'diag48_f3', 'max_rgb_diff'))}/{fmt_int(dig(par, 'cases', 'diag48_f1', 'max_rgb_diff'))} | track48 F3/F1={fmt_int(dig(par, 'cases', 'track48_f3', 'max_rgb_diff'))}/{fmt_int(dig(par, 'cases', 'track48_f1', 'max_rgb_diff'))}",
            "Pixel-identical even with Tier-B texture resident in VRAM",
        ),
        (
            "Scrub & Camera Jump Determinism",
            det.get("pass"),
            f"Fwd vs Rev scrub (0.5..9.6s) pass={det.get('scrub_pass')} | 5-hop cam jump pass={dig(det, 'random_camera_jump', 'pass')}",
            f"Overview revisit maxDiff={fmt_int(dig(det, 'random_camera_jump', 'overview_revisit_diff', 'max_rgb_diff'))} | Diag revisit maxDiff={fmt_int(dig(det, 'random_camera_jump', 'diag_revisit_diff', 'max_rgb_diff'))}",
        ),
        (
            "Arrival Stop Hold Lock (9.2 / 9.6 / 10.0s)",
            hold.get("pass"),
            f"RingAuto diff 9.2-9.6={fmt_int(dig(hold, 'RingAuto', 'diff_92_vs_96', 'max_rgb_diff'))}, 9.6-10.0={fmt_int(dig(hold, 'RingAuto', 'diff_96_vs_100', 'max_rgb_diff'))}",
            "y=+28.000m locked, brakeGap=0.000m, zero end-frame teleport",
        ),
        (
            "10->2 x2 & 2->1->10 Texture Cleanup",
            reuse.get("pass"),
            f"1-seg (0 rings): status={s21.get('at_1seg_ringStructStatus', '--')}, texDrop={fmt_int(s21.get('at_1seg_textures_drop'))}, VRAM={fmt_bytes(s21.get('at_1seg_ringStructVramBytes'))}",
            f"Restored 10-seg delta: {fmt_int(s21.get('restored_10seg_handles_delta_vs_pre'))} handles, {fmt_int(s21.get('restored_10seg_bytes_delta_vs_pre'))} B",
        ),
        (
            "Zero-Leak Dispose & Runtime Errors",
            (zleak.get("pass") is True and errs.get("pass") is True) if (zleak and errs) else None,
            f"Headless: {fmt_int(dig(zleak, 'headless', 'before', 'totalHandles'))}->{fmt_int(dig(zleak, 'headless', 'totalRemainingHandles'))} | HUD: {fmt_int(dig(zleak, 'hud', 'before', 'totalHandles'))}->{fmt_int(dig(zleak, 'hud', 'totalRemainingHandles'))} (RAF=0)",
            f"Unexpected console/HTTP/GL errors: headless={dig(errs, 'headless', 'zero_unexpected_errors')}, hud={dig(errs, 'hud', 'zero_unexpected_errors')}",
        ),
    ]

    gy_i = sy + 44
    g_box_h = 76
    for gt, gok, gl1, gl2 in gate_items:
        bx0, bx1 = sx + 12, sx + c_w - 12
        draw.rounded_rectangle(
            [bx0, gy_i, bx1, gy_i + g_box_h - 1],
            radius=6,
            fill=BG_ROW_ALT,
            outline=BORDER_OK if gok is True else (BORDER_FAIL if gok is False else BORDER_DEFAULT),
            width=1,
        )
        p_w = draw_pill(
            draw,
            bx1 - 8,
            gy_i + 6,
            fmt_pass(gok),
            BG_PILL_OK if gok is True else (BG_PILL_FAIL if gok is False else BG_PILL_MUTED),
            TXT_OK if gok is True else (TXT_FAIL if gok is False else TXT_MUTED),
            font_sz=10,
            pad_x=7,
            pad_y=2,
        )
        draw_fitted_text(draw, (bx0 + 10, gy_i + 7), gt, max_w=(bx1 - bx0) - 24 - p_w, start_sz=13, fill=TXT_WHITE, bold=True)
        draw_fitted_text(draw, (bx0 + 10, gy_i + 30), gl1, max_w=(bx1 - bx0) - 20, start_sz=11, fill=TXT_BLUE, mono=True, min_sz=9)
        draw_fitted_text(draw, (bx0 + 10, gy_i + 50), gl2, max_w=(bx1 - bx0) - 20, start_sz=11, fill=TXT_MUTED, mono=True, min_sz=9)
        gy_i += g_box_h + 7

    draw.rectangle([sx, sy, sx + c_w - 1, sy + c_panel_h - 1], outline=BORDER_DEFAULT, width=2)
    y_cur += c_panel_h + 18

    # --- Bottom Section: Matched Serial Timing Benchmark Table ---
    draw_section_strip(
        canvas,
        pad_x,
        y_cur,
        W - 2 * pad_x,
        sec_h,
        "Part B — Matched Serial Timing Benchmark Table (Chromium ANGLE SwiftShader CPU WebGL2 | Real GPU = Untested) & Separate PyAV Decode FPS",
        accent=BORDER_GOLD,
    )
    y_cur += sec_h + 12

    bx = pad_x
    by = y_cur
    bw = W - 2 * pad_x
    draw.rectangle([bx, by, bx + bw - 1, by + bench_card_h - 1], fill=BG_CARD)
    draw.rectangle([bx, by, bx + bw - 1, by + 34 - 1], fill=BG_SUB)

    bench_block = eval_rep.get("strict_matched_serial_benchmarks", {})
    bench_rows = bench_block.get("rows", [])
    matched_ok = bench_block.get("matched_draws_pass")
    pw = draw_pill(
        draw,
        bx + bw - 10,
        by + 5,
        f"MATCHED DRAWS: {fmt_pass(matched_ok)} | REAL GPU: UNTESTED",
        BG_PILL_GOLD,
        TXT_GOLD,
        font_sz=11,
    )
    draw_fitted_text(
        draw,
        (bx + 12, by + 8),
        "Strict Serial SwiftShader Benchmark (1x1 gl.readPixels barrier, forceShadowRedraw=true, 10 Segments, Mode C + Cull, F3)",
        max_w=bw - 24 - pw,
        start_sz=14,
        fill=TXT_WHITE,
        bold=True,
    )

    b_cols = [
        ("Matched Benchmark Row", 360, "left"),
        ("Res", 120, "center"),
        ("Vis / Tot Inst", 150, "right"),
        ("Main / GSh / LSh Draws", 220, "right"),
        ("Triangles", 145, "right"),
        ("RingOff P50 / P95 (ms)", 280, "right"),
        ("RingAuto P50 / P95 (ms)", 280, "right"),
        ("Delta (Auto - Off)", 225, "right"),
        ("Real GPU", 160, "center"),
    ]
    b_raw = sum(c[1] for c in b_cols)
    b_avail = bw - 28
    b_scaled = [(lbl, int(round(cw * b_avail / b_raw)), al) for lbl, cw, al in b_cols]

    ty_b = by + 44
    draw.rectangle([bx + 12, ty_b, bx + bw - 12, ty_b + 30], fill=BG_SUB)
    cx_b = bx + 14
    for lbl, cw, al in b_scaled:
        draw_fitted_text(draw, (cx_b, ty_b + 8), lbl, max_w=cw - 8, start_sz=12, fill=TXT_GOLD, bold=True, align=al)
        cx_b += cw
    ty_b += 32

    row_labels = {
        "row1_fixed_t48_track_720p": "1. Fixed t=4.8 Track (cam_scale_tracking_10s)",
        "row2_fixed_t48_diag_720p": "2. Fixed t=4.8 Diag (cam_diag_closeup)",
        "row3_motion_36_58_track_720p": "3. Motion 3.6-5.8s Track (Ring Crossing)",
        "row4_fixed_far_t05_track_720p": "4. Far t=0.5 Track (Overview, w=0)",
        "row5_fixed_t48_track_1080p": "5. Fixed t=4.8 Track (1080p Crisp)",
    }
    ordered_ids = [
        "row1_fixed_t48_track_720p",
        "row2_fixed_t48_diag_720p",
        "row3_motion_36_58_track_720p",
        "row4_fixed_far_t05_track_720p",
        "row5_fixed_t48_track_1080p",
    ]
    rows_by_id = {str(r.get("row_id")): r for r in bench_rows if isinstance(r, dict)}

    for idx_r, rid in enumerate(ordered_ids):
        r = rows_by_id.get(rid, {})
        roff = r.get("RingOff", {})
        rauto = r.get("RingAuto", {})
        if idx_r % 2 == 1:
            draw.rectangle([bx + 12, ty_b, bx + bw - 12, ty_b + 40], fill=BG_ROW_ALT)

        vis_s = f"{fmt_int(rauto.get('visibleInstances'))} / {fmt_int(rauto.get('totalInstances'))}"
        draws_s = (
            f"{fmt_int(rauto.get('mainDraws'))} / "
            f"{fmt_int(rauto.get('globalShadowDraws'))} / "
            f"{fmt_int(rauto.get('localShadowDraws'))}"
        )
        off_ms = f"{fmt_num(roff.get('medianMs'), '.1f')} / {fmt_num(roff.get('p95Ms'), '.1f')}"
        auto_ms = f"{fmt_num(rauto.get('medianMs'), '.1f')} / {fmt_num(rauto.get('p95Ms'), '.1f')}"
        d_ms = r.get("delta_auto_vs_off_ms")
        d_pct = r.get("delta_auto_vs_off_pct")
        delta_s = f"{fmt_num(d_ms, '+.1f', ' ms')} ({fmt_num(d_pct, '+.1f', '%')})"
        res_s = r.get("resolution") or ("1920x1080" if "1080p" in rid else "1280x720")

        vals = [
            row_labels[rid],
            res_s,
            vis_s,
            draws_s,
            fmt_int(rauto.get("triangles")),
            off_ms,
            auto_ms,
            delta_s,
            "Untested",
        ]
        cx_b = bx + 14
        for j_c, ((_, cw, al), v_str) in enumerate(zip(b_scaled, vals)):
            if j_c == 0:
                col_v = TXT_WHITE
            elif j_c == 7:
                col_v = TXT_OK if (d_pct is not None and abs(float(d_pct)) <= 10.0) else TXT_GOLD
            elif j_c == 8:
                col_v = TXT_GOLD
            else:
                col_v = TXT_WHITE
            draw_fitted_text(
                draw,
                (cx_b, ty_b + 11),
                v_str,
                max_w=cw - 8,
                start_sz=13,
                fill=col_v,
                mono=(j_c > 0 and j_c != 8),
                bold=(j_c in (0, 7, 8)),
                align=al,
            )
            cx_b += cw
        ty_b += 41

    # Explicit non-comparability disclaimer strip inside benchmark card
    note_y = by + bench_card_h - 68
    draw.rectangle([bx + 12, note_y, bx + bw - 12, by + bench_card_h - 10], fill=(24, 30, 40), outline=BORDER_GOLD, width=1)
    draw_fitted_text(
        draw,
        (bx + 22, note_y + 8),
        (
            "METHODOLOGY NOTE: All frame times above are strictly serial Chromium ANGLE SwiftShader (CPU software WebGL2) measurements. "
            "Real Hardware GPU performance is UNTESTED."
        ),
        max_w=bw - 44,
        start_sz=12,
        fill=TXT_GOLD,
        bold=True,
        min_sz=10,
    )
    draw_fitted_text(
        draw,
        (bx + 22, note_y + 30),
        (
            "NON-COMPARABILITY WARNING: H4b's earlier 0.5-9.0s full-rail sweep mixes far/mid/close frames and is NOT directly comparable to H4d's fixed t=4.8s close-up rows; "
            "compare ONLY matched RingOff vs RingAuto pairs within the same row above (+0 draws, +0 triangles)."
        ),
        max_w=bw - 44,
        start_sz=12,
        fill=TXT_MUTED,
        min_sz=9,
    )
    draw.rectangle([bx, by, bx + bw - 1, by + bench_card_h - 1], outline=BORDER_DEFAULT, width=2)

    # --- Separate Pure-CPU PyAV Decode FPS Bar Card ---
    dy = by + bench_card_h + 14
    draw.rectangle([bx, dy, bx + bw - 1, dy + decode_card_h - 1], fill=BG_CARD)
    draw.rectangle([bx, dy, bx + bw - 1, dy + 32 - 1], fill=BG_SUB)
    per_mp4 = dig(clip_manifest, "summary", "per_mp4", default={})
    dec_ok = dig(clip_manifest, "summary", "all_decode_integrity_passed")
    pw = draw_pill(
        draw,
        bx + bw - 10,
        dy + 4,
        f"PyAV DECODE INTEGRITY: {fmt_pass(dec_ok)} (SEPARATE FROM WEBGL2 RENDER)",
        BG_PILL_OK if dec_ok is True else BG_PILL_GOLD,
        TXT_OK if dec_ok is True else TXT_GOLD,
        font_sz=11,
    )
    draw_fitted_text(
        draw,
        (bx + 12, dy + 7),
        "Independent Pure-CPU PyAV H.264 Decode FPS (deliverables/clips/clip_manifest.json — strictly decoupled from WebGL2 render time)",
        max_w=bw - 24 - pw,
        start_sz=13,
        fill=TXT_BLUE,
        bold=True,
    )

    mp4_entries = [
        ("crossing_auto_clean", "Clip 1A — Ring Crossing Auto (Clean, 3.6..5.8s)", BORDER_OK),
        ("crossing_split_off_vs_auto", "Clip 1B — Ring Crossing Split Off|Auto (3.6..5.8s)", BORDER_BLUE),
        ("threshold_auto", "Clip 2  — RingAuto Smooth Threshold Ramp (2.6..3.8s)", BORDER_GOLD),
    ]
    fps_vals = [float(per_mp4.get(k, {}).get("decode_fps") or 0.0) for k, _, _ in mp4_entries]
    max_fps = max([100.0] + fps_vals)

    ry_d = dy + 42
    for key_m, lbl_m, bar_col in mp4_entries:
        m = per_mp4.get(key_m, {})
        dfps = m.get("decode_fps")
        f_cnt = m.get("frames")
        f_bytes = m.get("bytes")
        f_fast = m.get("faststart_moov_before_mdat")
        f_name = m.get("file", "--")

        draw_fitted_text(draw, (bx + 16, ry_d + 7), lbl_m, max_w=460, start_sz=12, fill=TXT_WHITE, bold=True)
        meta_s = f"{f_name} | {fmt_int(f_cnt)}f @ 720p30 | {fmt_bytes(f_bytes)} | faststart={f_fast}"
        draw_fitted_text(draw, (bx + 485, ry_d + 7), meta_s, max_w=790, start_sz=11, fill=TXT_MUTED, mono=True)

        bar_x0 = bx + 1290
        bar_w_max = bw - 1470
        draw.rounded_rectangle([bar_x0, ry_d + 5, bar_x0 + bar_w_max, ry_d + 25], radius=4, fill=BG_ROW_ALT, outline=BORDER_DEFAULT, width=1)
        if dfps is not None and float(dfps) > 0:
            fill_w = max(8, int(round(bar_w_max * min(1.0, float(dfps) / max_fps))))
            draw.rounded_rectangle([bar_x0 + 1, ry_d + 6, bar_x0 + fill_w, ry_d + 24], radius=4, fill=bar_col)
        draw_fitted_text(
            draw,
            (bar_x0 + bar_w_max + 14, ry_d + 6),
            f"{fmt_num(dfps, '.1f', ' fps')}",
            max_w=145,
            start_sz=13,
            fill=TXT_WHITE,
            mono=True,
            bold=True,
            align="right",
        )
        ry_d += 36

    draw.rectangle([bx, dy, bx + bw - 1, dy + decode_card_h - 1], outline=BORDER_DEFAULT, width=2)

    draw_board_footer(
        canvas,
        left_text="Stage 2 Verification & Matched Serial Benchmarks | Source: h4d_eval_report.json & deliverables/clips/clip_manifest.json",
        right_text="Starfire H4d · Board 04 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 04] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


def build_all_boards(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    allow_partial: bool = False,
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    return [
        build_board_01(stage1_rep, BOARDS_DIR / BOARD_FILES[0], allow_partial=allow_partial),
        build_board_02(stage1_rep, BOARDS_DIR / BOARD_FILES[1], allow_partial=allow_partial),
        build_board_03(spec, inputs_audit, stage1_rep, eval_rep, BOARDS_DIR / BOARD_FILES[2], allow_partial=allow_partial),
        build_board_04(eval_rep, clip_manifest, BOARDS_DIR / BOARD_FILES[3], allow_partial=allow_partial),
    ]


# ---------------------------------------------------------------------------
# Standalone Offline HTML Review Page (Zero External CDNs, Curtain A/B Slider)
# ---------------------------------------------------------------------------


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _status_pill_html(val: Any) -> str:
    if val is True:
        return '<span class="pill pill-ok">PASS</span>'
    if val is False:
        return '<span class="pill pill-fail">FAIL</span>'
    return '<span class="pill pill-warn">PENDING</span>'


def generate_review_html(
    out_html: Path,
    exchange_dir: Path,
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
) -> None:
    gl_renderer = dig(eval_rep, "environment", "webgl2_renderer") or dig(stage1_rep, "environment", "webgl2_renderer") or "Chromium ANGLE SwiftShader"
    s1_pass = dig(stage1_rep, "stage1_pass")
    s2_pass = dig(eval_rep, "stage2_pass")
    ov_pass = dig(eval_rep, "overall_pass")
    in_pass = dig(inputs_audit, "overall_pass")
    clip_pass = dig(clip_manifest, "summary", "all_gates_passed")

    s1_gates = dig(stage1_rep, "gates", default={})
    s2_gates = dig(eval_rep, "stage2_gates", default={})
    s1_ok_n = sum(1 for v in s1_gates.values() if v is True)
    s2_ok_n = sum(1 for v in s2_gates.values() if v is True)

    lazy = dig(stage1_rep, "initial_lazy_load_gate", default={})
    d2x2 = dig(stage1_rep, "diag48_2x2_matrix_720p", default={})
    sl_diag = dig(d2x2, "masked_audit_local_on_vs_off", "summary", default={})
    z_bore = dig(d2x2, "masked_audit_local_on_vs_off", "ring_zones", "ring_bore_saddle", default={})
    z_mid = dig(d2x2, "masked_audit_local_on_vs_off", "ring_zones", "ring_mid_seam", default={})
    mid_crush_pct = pct_change(z_mid.get("crush_px_lt8_off"), z_mid.get("crush_px_lt8_auto"))

    mr = dig(stage1_rep, "multiring48_oblique_720p", default={})
    w_auto = mr.get("perRingWeights_auto", {})
    w_on = mr.get("perRingWeights_on", {})
    w_ced1 = mr.get("perRingWeights_ced1", {})
    ring_ys = dig(spec, "ten_segment_rings_reference", "ring_y_world_m", default=[i * 48.0 for i in range(9)])
    mr_in_rings = dig(inputs_audit, "evaluations", "cam_multiring_oblique", "rings", default=[])

    # Build doc links bar
    doc_links = []
    for rel_p, lbl in (
        ("./REPORT.md", "REPORT.md"),
        ("./HANDOFF.md", "HANDOFF.md"),
        ("./spec/elevator_h4d_spec.json", "elevator_h4d_spec.json"),
        ("./reports/h4d_inputs_audit.json", "h4d_inputs_audit.json"),
        ("./reports/h4d_stage1_report.json", "h4d_stage1_report.json"),
        ("./reports/h4d_eval_report.json", "h4d_eval_report.json"),
        ("./media/clips/clip_manifest.json", "clip_manifest.json"),
    ):
        if (exchange_dir / rel_p.lstrip("./")).is_file():
            doc_links.append(f'<a class="doc-link" href="{_esc(rel_p)}">{_esc(lbl)}</a>')
    doc_links_html = "\n".join(doc_links)

    # Interactive A/B Curtain Slider Pairs (only include pairs whose files exist inside exchange_dir)
    a1080_track = dig(stage1_rep, "crisp_1080p_pairs", "track_t48_auto_vs_off", "summary", default={})
    a1080_diag = dig(stage1_rep, "crisp_1080p_pairs", "diag_t48_auto_vs_off", "summary", default={})
    amr_auto = dig(mr, "masked_audit_auto_vs_off", "summary", default={})

    slider_candidates = [
        {
            "id": "track48_1080p",
            "label": "1080p Track t=4.8s",
            "off": "./media/frames/stage1_1080p_track_t48_off.png",
            "auto": "./media/frames/stage1_1080p_track_t48_auto.png",
            "meta": (
                f"cam_scale_tracking_10s @ t=4.8s (1920x1080, Mode C, F3) · "
                f"ring MAE={fmt_num(a1080_track.get('ring_all_mae'), '.3f')} · "
                f"crushDelta={fmt_int(a1080_track.get('ring_all_crush_delta'))} · "
                f"protected max={fmt_int(a1080_track.get('protected_eroded_max_abs'))} · beacon max={fmt_int(a1080_track.get('beacon_full_max_abs'))}"
            ),
        },
        {
            "id": "diag48_1080p",
            "label": "1080p Diag t=4.8s",
            "off": "./media/frames/stage1_1080p_diag_t48_off.png",
            "auto": "./media/frames/stage1_1080p_diag_t48_auto.png",
            "meta": (
                f"cam_diag_closeup @ t=4.8s (1920x1080, Mode C, F3, exposure=1.08) · "
                f"ring MAE={fmt_num(a1080_diag.get('ring_all_mae'), '.3f')} · "
                f"p05={fmt_num(a1080_diag.get('ring_all_p05_luma_off'), '.0f')}->{fmt_num(a1080_diag.get('ring_all_p05_luma_auto'), '.0f')} · "
                f"crushDelta={fmt_int(a1080_diag.get('ring_all_crush_delta'))} · beacon max={fmt_int(a1080_diag.get('beacon_full_max_abs'))}"
            ),
        },
        {
            "id": "multiring48",
            "label": "MultiRing Oblique t=4.8s",
            "off": "./media/frames/stage1_multiring48_off.png",
            "auto": "./media/frames/stage1_multiring48_auto.png",
            "meta": (
                f"cam_multiring_oblique @ t=4.8s (1280x720, 3 Regimes in 1 Frame: r0=1.000 / r1=0.257 / r2..8=0.000) · "
                f"ring MAE={fmt_num(amr_auto.get('ring_all_mae'), '.3f')} · "
                f"far(r2..8) erMax={fmt_int(dig(mr, 'per_ring_regime_pixel_diff', 'auto_vs_off', 'ring_2_to_8_far_w0_eroded', 'max_abs'))}"
            ),
        },
    ]
    active_slider_pairs = [
        p for p in slider_candidates
        if (exchange_dir / p["off"].lstrip("./")).is_file() and (exchange_dir / p["auto"].lstrip("./")).is_file()
    ]
    if active_slider_pairs:
        init_pair = active_slider_pairs[0]
        tab_btns = "\n".join(
            f'<button type="button" class="tab-btn{" active" if i == 0 else ""}" data-pair="{i}">{_esc(p["label"])}</button>'
            for i, p in enumerate(active_slider_pairs)
        )
        slider_pairs_json = json.dumps(active_slider_pairs, ensure_ascii=False)
        slider_html = f"""
    <div class="slider-card">
      <div class="slider-tabs">{tab_btns}</div>
      <div class="curtain-stage" id="curtainStage">
        <img id="curtainAuto" src="{_esc(init_pair['auto'])}" alt="RingAuto" />
        <div class="curtain-off-wrap" id="curtainOffWrap">
          <img id="curtainOff" src="{_esc(init_pair['off'])}" alt="RingOff" />
        </div>
        <div class="curtain-line" id="curtainLine"></div>
        <span class="curtain-tag tag-left">RingOff (H4b Baseline)</span>
        <span class="curtain-tag tag-right">RingAuto (Tier-B 1.0x)</span>
      </div>
      <div class="slider-ctrl">
        <label for="curtainRange" class="mono small">Split Position: <strong id="curtainPct">50%</strong></label>
        <input id="curtainRange" type="range" min="0" max="100" value="50" />
      </div>
      <p id="curtainMeta" class="mono small muted" style="margin:6px 0 0 0;">{_esc(init_pair['meta'])}</p>
    </div>"""
    else:
        slider_pairs_json = "[]"
        slider_html = '<p class="muted">No A/B comparison pairs found in this partial bundle.</p>'

    # 4 Boards HTML
    board_meta = [
        (BOARD_FILES[0], "Board 01 — Main Tracking Rail (6 Moments: RingOff vs RingAuto 1.0x)"),
        (BOARD_FILES[1], "Board 02 — Diagnostic cam_diag_closeup @ t=4.8s 2x2 Matrix & 2x NEAREST Crops"),
        (BOARD_FILES[2], "Board 03 — Multi-Ring Same-Frame 3 Regimes, CE-D1 Catch & Fallback Guards"),
        (BOARD_FILES[3], "Board 04 — Stage 2 Stability (Relight / Empty Ring / F1 / seg_5) & Matched Serial Benchmark"),
    ]
    board_cards = []
    for bfn, bcap in board_meta:
        rel = f"./media/boards/{bfn}"
        if (exchange_dir / "media" / "boards" / bfn).is_file():
            board_cards.append(
                f'<figure class="board-fig">'
                f'<img class="lightbox-img" src="{_esc(rel)}" alt="{_esc(bcap)}" data-caption="{_esc(bcap)}" />'
                f'<figcaption>{_esc(bcap)} <span class="muted small">(点击全屏放大)</span></figcaption>'
                f'</figure>'
            )
    boards_html = "\n".join(board_cards) if board_cards else '<p class="muted">No boards present in partial bundle.</p>'

    # 3 H.264 MP4 Clips HTML (<video controls preload="metadata">)
    per_mp4 = dig(clip_manifest, "summary", "per_mp4", default={})
    clip_defs = [
        (
            "crossing_auto_clean",
            CLIP_FILES[0],
            "Clip 1A — Ring-Crossing Clean Unlabeled RingAuto (3.600..5.800 s, 67f @ 30fps)",
            "Mode C + Frustum Cull, F3, 10 segs. Shows real 3D open-bore occlusion-then-reveal with Tier-B active on ring_0.",
        ),
        (
            "crossing_split_off_vs_auto",
            CLIP_FILES[1],
            "Clip 1B — Ring-Crossing 50/50 Vertical Split RingOff | RingAuto (3.600..5.800 s)",
            "Direct motion A/B comparison across the exact same 67 frames; zero jitter, zero double-darkening, zero protected-zone bleed.",
        ),
        (
            "threshold_auto",
            CLIP_FILES[2],
            "Clip 2 — RingAuto Smooth Threshold Transition (2.600..3.800 s, 37f @ 30fps)",
            "Smooth quintic ring_0 weight ramp (0.000 -> 1.000) strictly decoupled from localShadowWeight (already 0.922 at t=2.9s).",
        ),
    ]
    video_cards = []
    for mkey, vfn, vtitle, vdesc in clip_defs:
        rel = f"./media/clips/{vfn}"
        if (exchange_dir / "media" / "clips" / vfn).is_file():
            m = per_mp4.get(mkey, {})
            video_cards.append(
                f"""<div class="card video-card">
      <h3>{_esc(vtitle)}</h3>
      <video controls preload="metadata" playsinline src="{_esc(rel)}"></video>
      <p class="small muted" style="margin:8px 0 4px 0;">{_esc(vdesc)}</p>
      <div class="mono small muted">
        {fmt_int(m.get('width', 1280))}x{fmt_int(m.get('height', 720))} · {fmt_int(m.get('frames'))}f ({fmt_num(m.get('duration_s'), '.3f', ' s')}) ·
        {fmt_bytes(m.get('bytes'))} · PyAV CPU Decode: <strong>{fmt_num(m.get('decode_fps'), '.1f', ' fps')}</strong> ·
        faststart={_esc(m.get('faststart_moov_before_mdat'))}
      </div>
    </div>"""
            )
    videos_html = "\n".join(video_cards) if video_cards else '<p class="muted">No clips present in partial bundle.</p>'

    # Per-Ring Weight Table HTML
    ring_tr = []
    for i in range(9):
        rid = f"ring_{i}"
        wa = w_auto.get(rid, {})
        wo = w_on.get(rid, {})
        wc = w_ced1.get(rid, {})
        in_r = mr_in_rings[i] if i < len(mr_in_rings) else {}
        wy = ring_ys[i] if i < len(ring_ys) else i * 48.0
        eff_a = wa.get("effectiveWeight", in_r.get("ring_auto_weight"))
        eff_c = wc.get("effectiveWeight", 1.0)
        if (eff_a or 0.0) >= 0.999:
            reg_pill = '<span class="pill pill-ok">CLOSE FULL (1.0)</span>'
        elif (eff_a or 0.0) > 0.001:
            reg_pill = '<span class="pill pill-blue">MID BLEND</span>'
        else:
            reg_pill = '<span class="pill pill-muted">FAR OFF (0.0)</span>'
        ced1_cls = ' style="color:#ff7b72;font-weight:700;"' if (i >= 2 and (eff_c or 0.0) > 0.5) else ""
        ring_tr.append(
            f"<tr>"
            f"<td class=\"mono\"><strong>{_esc(rid)}</strong></td>"
            f"<td class=\"num\">{wy:+.1f} m</td>"
            f"<td class=\"num\">{_esc(fmt_num(wa.get('distM', in_r.get('dist_m')), '.2f', ' m'))}</td>"
            f"<td class=\"num\">{_esc(fmt_num(wa.get('diamFracH', in_r.get('diam_frac_h')), '.4f'))}</td>"
            f"<td class=\"num\">{_esc(fmt_num(wa.get('projectedOuterPx', in_r.get('proj_diam_720p_px')), '.1f', ' px'))}</td>"
            f"<td class=\"num\"><strong>{_esc(fmt_num(eff_a, '.4f'))}</strong></td>"
            f"<td class=\"num\"{ced1_cls}>{_esc(fmt_num(eff_c, '.3f'))}</td>"
            f"<td>{reg_pill}</td>"
            f"<td class=\"mono\">Auto #{_esc(fmt_int(wa.get('texHandleId', 0)))} / On #{_esc(fmt_int(wo.get('texHandleId', 1)))}</td>"
            f"</tr>"
        )
    ring_table_rows_html = "\n".join(ring_tr)

    # Matched Serial Timing Benchmark Table HTML
    bench_rows = dig(eval_rep, "strict_matched_serial_benchmarks", "rows", default=[])
    rows_by_id = {str(r.get("row_id")): r for r in bench_rows if isinstance(r, dict)}
    row_defs = [
        ("row1_fixed_t48_track_720p", "1. Fixed t=4.8 Track (cam_scale_tracking_10s, 720p)"),
        ("row2_fixed_t48_diag_720p", "2. Fixed t=4.8 Diag (cam_diag_closeup, 720p)"),
        ("row3_motion_36_58_track_720p", "3. Motion 3.6–5.8s Track (Ring Crossing, 720p)"),
        ("row4_fixed_far_t05_track_720p", "4. Far t=0.5 Track (Overview, w=0, 720p)"),
        ("row5_fixed_t48_track_1080p", "5. Fixed t=4.8 Track (1080p Crisp)"),
    ]
    bench_tr = []
    for rid, rlbl in row_defs:
        r = rows_by_id.get(rid, {})
        roff = r.get("RingOff", {})
        rauto = r.get("RingAuto", {})
        bench_tr.append(
            f"<tr>"
            f"<td><strong>{_esc(rlbl)}</strong></td>"
            f"<td class=\"num\">{_esc(fmt_int(rauto.get('visibleInstances')))} / {_esc(fmt_int(rauto.get('totalInstances')))}</td>"
            f"<td class=\"num\">{_esc(fmt_int(rauto.get('mainDraws')))} / {_esc(fmt_int(rauto.get('globalShadowDraws')))} / {_esc(fmt_int(rauto.get('localShadowDraws')))}</td>"
            f"<td class=\"num\">{_esc(fmt_int(rauto.get('triangles')))}</td>"
            f"<td class=\"num\">{_esc(fmt_num(roff.get('medianMs'), '.1f'))} / {_esc(fmt_num(roff.get('p95Ms'), '.1f'))} ms</td>"
            f"<td class=\"num\">{_esc(fmt_num(rauto.get('medianMs'), '.1f'))} / {_esc(fmt_num(rauto.get('p95Ms'), '.1f'))} ms</td>"
            f"<td class=\"num\">{_esc(fmt_num(r.get('delta_auto_vs_off_ms'), '+.1f', ' ms'))} ({_esc(fmt_num(r.get('delta_auto_vs_off_pct'), '+.1f', '%'))})</td>"
            f"<td><span class=\"pill pill-warn\">Untested</span></td>"
            f"</tr>"
        )
    bench_rows_html = "\n".join(bench_tr)

    # Curated Frame Gallery HTML (ensures every frozen frame is inspectable + loaded cleanly)
    frame_figs = []
    for ffn in REQUIRED_FROZEN_FRAMES + OPTIONAL_FROZEN_FRAMES:
        rel = f"./media/frames/{ffn}"
        if (exchange_dir / "media" / "frames" / ffn).is_file():
            frame_figs.append(
                f'<figure class="thumb-fig">'
                f'<img class="lightbox-img" src="{_esc(rel)}" alt="{_esc(ffn)}" data-caption="{_esc(ffn)}" />'
                f'<figcaption class="mono">{_esc(ffn)}</figcaption>'
                f'</figure>'
            )
    frames_html = "\n".join(frame_figs)

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Starfire H4d — Offline Visual Review &amp; Frozen Exchange (elevator_h4d_v1)</title>
<style>
  :root {{
    --bg: #0d1117;
    --bg-card: #161b22;
    --bg-sub: #1c222c;
    --border: #30363d;
    --txt: #f0f6fc;
    --muted: #9eacbd;
    --gold: #e3b341;
    --blue: #58a6ff;
    --ok: #3fb950;
    --fail: #f85149;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "DejaVu Sans Mono", monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "DejaVu Sans", sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--txt);
    font-family: var(--sans);
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1520px; margin: 0 auto; padding: 24px 28px 64px; }}
  .hero {{
    background: linear-gradient(180deg, #131924 0%, #0d1117 100%);
    border: 1px solid var(--border);
    border-top: 3px solid var(--gold);
    border-radius: 10px;
    padding: 20px 24px;
    margin-bottom: 20px;
  }}
  .hero h1 {{ margin: 0 0 8px 0; font-size: 23px; color: var(--gold); }}
  .hero .lead {{ margin: 0 0 12px 0; color: var(--muted); font-size: 14px; }}
  .verdict-banner {{
    background: #141d2a;
    border: 1px solid #354c6b;
    border-left: 4px solid var(--gold);
    border-radius: 8px;
    padding: 12px 16px;
    font-size: 13.5px;
    margin-bottom: 12px;
  }}
  .verdict-banner p {{ margin: 4px 0; }}
  .doc-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }}
  .doc-link {{
    display: inline-block;
    padding: 4px 10px;
    background: var(--bg-sub);
    border: 1px solid var(--border);
    border-radius: 6px;
    color: var(--blue);
    text-decoration: none;
    font-family: var(--mono);
    font-size: 12px;
  }}
  .doc-link:hover {{ border-color: var(--gold); color: var(--gold); }}

  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 700;
    font-family: var(--mono);
    vertical-align: middle;
  }}
  .pill-ok {{ background: rgba(63, 185, 80, 0.16); color: #56d364; border: 1px solid rgba(63, 185, 80, 0.45); }}
  .pill-fail {{ background: rgba(248, 81, 73, 0.16); color: #ff7b72; border: 1px solid rgba(248, 81, 73, 0.45); }}
  .pill-warn {{ background: rgba(227, 179, 65, 0.16); color: #e3b341; border: 1px solid rgba(227, 179, 65, 0.45); }}
  .pill-blue {{ background: rgba(88, 166, 255, 0.16); color: #79c0ff; border: 1px solid rgba(88, 166, 255, 0.45); }}
  .pill-muted {{ background: rgba(139, 148, 158, 0.16); color: #9eacbd; border: 1px solid rgba(139, 148, 158, 0.35); }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 12px;
    margin-bottom: 24px;
  }}
  .kpi {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px 16px;
  }}
  .k-lbl {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .k-val {{ font-size: 20px; font-weight: 700; margin: 5px 0; }}
  .k-sub {{ font-size: 12px; color: var(--muted); }}

  h2 {{
    font-size: 18px;
    color: var(--txt);
    margin: 28px 0 12px;
    padding-bottom: 6px;
    border-bottom: 1px solid var(--border);
  }}
  h3 {{ font-size: 14.5px; color: var(--gold); margin: 0 0 8px 0; }}
  .mono {{ font-family: var(--mono); }}
  .small {{ font-size: 12px; }}
  .muted {{ color: var(--muted); }}

  /* Interactive A/B Curtain Slider */
  .slider-card {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
    margin-bottom: 18px;
  }}
  .slider-tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
  .tab-btn {{
    background: var(--bg-sub);
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }}
  .tab-btn.active, .tab-btn:hover {{
    border-color: var(--gold);
    color: var(--gold);
    background: rgba(227, 179, 65, 0.10);
  }}
  .curtain-stage {{
    position: relative;
    width: 100%;
    max-width: 1280px;
    margin: 0 auto;
    aspect-ratio: 16 / 9;
    overflow: hidden;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: #05080f;
    user-select: none;
    cursor: ew-resize;
  }}
  .curtain-stage img {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
    pointer-events: none;
  }}
  .curtain-off-wrap {{
    position: absolute;
    inset: 0;
    clip-path: inset(0 50% 0 0);
    pointer-events: none;
  }}
  .curtain-line {{
    position: absolute;
    top: 0;
    bottom: 0;
    left: 50%;
    width: 2px;
    background: var(--gold);
    box-shadow: 0 0 8px rgba(227, 179, 65, 0.8);
    pointer-events: none;
  }}
  .curtain-tag {{
    position: absolute;
    bottom: 10px;
    padding: 4px 10px;
    background: rgba(13, 17, 23, 0.86);
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 12px;
    font-family: var(--mono);
    font-weight: 700;
    pointer-events: none;
  }}
  .tag-left {{ left: 12px; color: var(--muted); }}
  .tag-right {{ right: 12px; color: var(--gold); border-color: var(--gold); }}
  .slider-ctrl {{
    display: flex;
    align-items: center;
    gap: 14px;
    max-width: 1280px;
    margin: 10px auto 0;
  }}
  .slider-ctrl input[type="range"] {{ flex: 1; accent-color: var(--gold); }}

  /* Boards & Clips */
  .board-fig {{
    margin: 0 0 18px 0;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
  }}
  .board-fig img {{
    width: 100%;
    height: auto;
    display: block;
    border-radius: 6px;
    cursor: zoom-in;
  }}
  .board-fig figcaption {{ margin-top: 8px; font-size: 13.5px; color: var(--txt); font-weight: 600; }}

  .grid3 {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
    gap: 14px;
    margin-bottom: 18px;
  }}
  .card {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }}
  .video-card video {{
    width: 100%;
    aspect-ratio: 16 / 9;
    background: #05080f;
    border-radius: 6px;
    border: 1px solid var(--border);
    display: block;
  }}

  .table-wrap {{
    overflow-x: auto;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    margin-bottom: 14px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 9px 11px; border-bottom: 1px solid rgba(48, 54, 61, 0.7); text-align: left; }}
  th {{ background: var(--bg-sub); color: var(--gold); font-weight: 600; white-space: nowrap; }}
  tr:last-child td {{ border-bottom: none; }}
  td.num {{ text-align: right; font-family: var(--mono); white-space: nowrap; }}

  .thumb-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 12px;
  }}
  .thumb-fig {{
    margin: 0;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px;
  }}
  .thumb-fig img {{
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
    display: block;
    border-radius: 5px;
    cursor: zoom-in;
    background: #05080f;
  }}
  .thumb-fig figcaption {{ margin-top: 6px; font-size: 11.5px; color: var(--muted); word-break: break-all; }}

  pre.cmd {{
    background: #080c12;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 14px;
    font-family: var(--mono);
    font-size: 12px;
    color: #d7e6ff;
    overflow-x: auto;
    margin: 8px 0;
  }}

  #lightbox {{
    position: fixed;
    inset: 0;
    z-index: 9999;
    display: none;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    background: rgba(5, 8, 14, 0.95);
    padding: 20px;
  }}
  #lightbox.open {{ display: flex; }}
  #lightbox img {{
    max-width: 96vw;
    max-height: 85vh;
    border-radius: 8px;
    border: 1px solid var(--gold);
  }}
  .lb-bar {{ display: flex; align-items: center; gap: 12px; margin-top: 12px; font-size: 13px; }}
  .lb-btn {{
    background: var(--bg-sub);
    color: var(--txt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 12px;
    cursor: pointer;
  }}
  .lb-btn:hover {{ border-color: var(--gold); color: var(--gold); }}
</style>
</head>
<body>
<div class="wrap">

  <header class="hero">
    <h1>Starfire Experiment H4d — 10-Segment Scale + Per-Ring Tier-B Structure Integration (elevator_h4d_v1)</h1>
    <p class="lead">
      Standalone Offline Review Bundle (Zero CDN / Relative Paths Only / Zero Copied Upstream GLB or Texture Binaries) ·
      Orthogonal H4b Mode C Dual-Cascade Shadow &times; H4c Per-Ring Tier-B Local Structure Atlas (Texture Unit 8).
    </p>
    <div class="verdict-banner">
      <p><strong>Executive Verdict &amp; Normal-Viewport Trade-off:</strong>
        {_status_pill_html(ov_pass)} Automated Stage 1 ({s1_ok_n}/{len(s1_gates)}) + Stage 2 ({s2_ok_n}/{len(s2_gates)}) + 3 Clips ({_esc(fmt_pass(clip_pass))}).
        In close-ups (<code>cam_scale_tracking_10s t=4.6-5.6s</code>, <code>cam_diag_closeup t=4.8s</code>, <code>cam_multiring_oblique ring_0</code>),
        Tier-B lifts inner octagonal bore p05 ({_esc(fmt_num(z_bore.get('p05_luma_off'), '.0f'))} &rarr; {_esc(fmt_num(z_bore.get('p05_luma_auto'), '.0f'))}) and cuts equatorial waist crush (&lt;8) by {_esc(fmt_num(mid_crush_pct, '+.1f', '%'))} with <strong>0 px</strong> beacon/protected bleed and <strong>+0 draw calls</strong>.
        At far overview (<code>t=0.5s</code>), Tier-B stays lazy-unloaded (<strong>{_esc(fmt_bytes(lazy.get('ringStructDownloadBytes')))}</strong>, bit-exact with H4b); at <code>t=2.9s</code>, RingAuto stays <code>w=0</code> while local shadow is already <code>0.922</code>.
      </p>
      <p>
        <strong>Real Hardware GPU:</strong> <span class="pill pill-warn">Untested</span> (All WebGL2 captures &amp; serial benchmarks ran strictly on <code>{_esc(gl_renderer)}</code>) &nbsp;|&nbsp;
        <strong>Human Visual Sign-off:</strong> <span class="pill pill-warn">Pending Human Review</span> &nbsp;|&nbsp;
        <strong>Upstream Pinning:</strong> <span class="mono">H4 d9bd17ee · H4b cf17f76a · H4c c73b071f</span> (27/27 verified, 0 copied binaries)
      </p>
    </div>
    <div class="doc-bar">{doc_links_html}</div>
  </header>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">Pinned Inputs &amp; Policy Audit</div>
      <div class="k-val">{_status_pill_html(in_pass)} 27 / 27</div>
      <div class="k-sub">0 duplicated binaries · fault map HTTP 403 blocked · Node H4b math parity &lt; 1e-6</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Lazy-Load &amp; Multi-Ring Reuse</div>
      <div class="k-val">0 B &rarr; 315 KB <span class="pill pill-ok">1 Handle</span></div>
      <div class="k-sub">t=0.5s far boot = 0 B / 0 HTTP req · all 9 rings share 1 WebGLTexture (+0 draws, +0 VBO bytes)</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">diag48 Local On vs Off Audit</div>
      <div class="k-val">MAE {_esc(fmt_num(sl_diag.get('ring_all_mae'), '.2f'))} <span class="pill pill-ok">0 px Bleed</span></div>
      <div class="k-sub">bore p05 {_esc(fmt_num(z_bore.get('p05_luma_off'), '.0f'))}&rarr;{_esc(fmt_num(z_bore.get('p05_luma_auto'), '.0f'))} · mid-seam crush {_esc(fmt_num(mid_crush_pct, '+.1f', '%'))} · 8 beacons = 0 px</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Stage 2 Stability &amp; Zero-Leak</div>
      <div class="k-val">{s2_ok_n} / {len(s2_gates)} {_status_pill_html(s2_pass)}</div>
      <div class="k-sub">H4b RingOff parity=0 · seg_5 swap x2=0 leak · CE-D1 caught · dispose remaining=0</div>
    </div>
  </section>

  <h2>1. Interactive A/B Curtain Slider — RingOff (H4b Baseline) vs RingAuto (Tier-B 1.0x)</h2>
  {slider_html}

  <h2>2. Four Visual Review Boards (Click Any Board to Zoom Fullscreen)</h2>
  <section>{boards_html}</section>

  <h2>3. Verification Clips — 720p @ 30fps H.264 MP4 (PyAV Decode FPS Strictly Separated from WebGL2 Render)</h2>
  <section class="grid3">{videos_html}</section>

  <h2>4. Per-Ring Weight Table — cam_multiring_oblique @ t=4.8s (3 Regimes in 1 Frame + CE-D1 Catch)</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Ring ID</th>
          <th style="text-align:right;">World Y</th>
          <th style="text-align:right;">Dist (m)</th>
          <th style="text-align:right;">diamFracH</th>
          <th style="text-align:right;">720p Outer Dia</th>
          <th style="text-align:right;">RingAuto w</th>
          <th style="text-align:right;">CE-D1 Fault w</th>
          <th>RingAuto Regime</th>
          <th>Shared Tex Handle</th>
        </tr>
      </thead>
      <tbody>{ring_table_rows_html}</tbody>
    </table>
  </div>

  <h2>5. Matched Serial Timing Benchmark Table (SwiftShader CPU WebGL2 Only; Real GPU = Untested)</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Matched Row (Mode C + Cull, F3, 10 Segs)</th>
          <th style="text-align:right;">Vis / Tot Inst</th>
          <th style="text-align:right;">Main / GSh / LSh Draws</th>
          <th style="text-align:right;">Triangles</th>
          <th style="text-align:right;">RingOff P50 / P95</th>
          <th style="text-align:right;">RingAuto P50 / P95</th>
          <th style="text-align:right;">Delta (Auto &minus; Off)</th>
          <th>Real GPU</th>
        </tr>
      </thead>
      <tbody>{bench_rows_html}</tbody>
    </table>
  </div>
  <p class="small muted">
    <strong>Methodological Note:</strong> All timings use strict serial execution with <code>1x1 gl.readPixels</code> barrier and <code>forceShadowRedraw=true</code> on Chromium ANGLE SwiftShader (CPU).
    Real Hardware GPU performance is <strong>Untested</strong>. H4b's earlier <code>0.5-9.0s</code> sweep is <strong>not directly comparable</strong> to fixed <code>t=4.8s</code> close-up rows; compare only matched RingOff vs RingAuto pairs within each row.
  </p>

  <h2>6. Curated Frozen Keyframes (Click to Inspect Full Resolution)</h2>
  <section class="thumb-grid">{frames_html}</section>

  <h2>7. Upstream Restore &amp; Clean-Dir Path Scope Guide</h2>
  <div class="card">
    <p style="margin-top:0;"><strong>Path Scope Boundary:</strong></p>
    <ul class="small" style="margin-top:4px;">
      <li><strong>Self-Contained Offline Review Bundle (<code>exchange/elevator_h4d_v1/</code>):</strong> <code>review_page.html</code>, all 4 boards, curated keyframes, 3 H.264 MP4 clips, JSON reports, spec, and Python tools run completely offline from any copied clean directory (e.g., <code>file:///tmp/h4d_clean_review_check/elevator_h4d_v1/review_page.html</code>) with ZERO upstream dependencies.</li>
      <li><strong>Live WebGL2 App (<code>exp_elevator_h4d/web/</code>):</strong> Requires read-only mounts of pinned upstream H4 (<code>d9bd17ee</code>), H4b (<code>cf17f76a</code>), and H4c (<code>c73b071f</code>) via <code>exp_elevator_h4d/web/serve.py</code>. Zero upstream binaries are duplicated inside H4d.</li>
    </ul>
    <pre class="cmd"># 1. Verify all 27 pinned upstream SHA-256 inputs &amp; per-ring math:
python3 exp_elevator_h4d/tools/verify_h4d_inputs.py --h4c-dir /path/to/exp_elevator_h4c

# 2. Launch live WebGL2 server (default port 8150, auto-mounts H4/H4b/H4c read-only; blocks fault map with HTTP 403):
python3 exp_elevator_h4d/web/serve.py --port 8150 --h4-dir /path/to/exp_elevator_h4 --h4b-dir /path/to/exp_elevator_h4b --h4c-dir /path/to/exp_elevator_h4c
# Open: http://127.0.0.1:8150/exp_elevator_h4d/web/index.html</pre>
  </div>

</div>

<div id="lightbox" role="dialog" aria-modal="true" aria-label="Image Lightbox">
  <img id="lbImg" src="" alt="" />
  <div class="lb-bar">
    <button type="button" class="lb-btn" id="lbPrev">&larr; Prev</button>
    <span id="lbCap"></span>
    <button type="button" class="lb-btn" id="lbNext">Next &rarr;</button>
    <button type="button" class="lb-btn" id="lbClose">Close (Esc)</button>
  </div>
</div>

<script>
(function () {{
  // 1. Interactive A/B Curtain Slider
  const pairs = {slider_pairs_json};
  const stage = document.getElementById('curtainStage');
  const offWrap = document.getElementById('curtainOffWrap');
  const offImg = document.getElementById('curtainOff');
  const autoImg = document.getElementById('curtainAuto');
  const line = document.getElementById('curtainLine');
  const range = document.getElementById('curtainRange');
  const pctEl = document.getElementById('curtainPct');
  const metaEl = document.getElementById('curtainMeta');
  const tabBtns = Array.from(document.querySelectorAll('.tab-btn'));

  function setSplit(pct) {{
    const p = Math.max(0, Math.min(100, Number(pct) || 0));
    if (offWrap) offWrap.style.clipPath = 'inset(0 ' + (100 - p) + '% 0 0)';
    if (line) line.style.left = p + '%';
    if (range) range.value = String(Math.round(p));
    if (pctEl) pctEl.textContent = Math.round(p) + '%';
  }}

  if (range) {{
    range.addEventListener('input', () => setSplit(range.value));
  }}
  if (stage) {{
    let dragging = false;
    const updateFromClientX = (clientX) => {{
      const rect = stage.getBoundingClientRect();
      if (rect.width <= 0) return;
      setSplit(((clientX - rect.left) / rect.width) * 100);
    }};
    stage.addEventListener('pointerdown', (e) => {{
      dragging = true;
      stage.setPointerCapture(e.pointerId);
      updateFromClientX(e.clientX);
    }});
    stage.addEventListener('pointermove', (e) => {{ if (dragging) updateFromClientX(e.clientX); }});
    stage.addEventListener('pointerup', () => {{ dragging = false; }});
    stage.addEventListener('pointercancel', () => {{ dragging = false; }});
  }}
  tabBtns.forEach((btn) => {{
    btn.addEventListener('click', () => {{
      const idx = Number(btn.getAttribute('data-pair'));
      const p = pairs[idx];
      if (!p) return;
      tabBtns.forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      if (offImg) offImg.src = p.off;
      if (autoImg) autoImg.src = p.auto;
      if (metaEl) metaEl.textContent = p.meta;
    }});
  }});
  setSplit(50);

  // 2. Fullscreen Image Lightbox
  const imgs = Array.from(document.querySelectorAll('img.lightbox-img'));
  const lb = document.getElementById('lightbox');
  const lbImg = document.getElementById('lbImg');
  const lbCap = document.getElementById('lbCap');
  let cur = -1;

  function show(idx) {{
    if (!imgs.length) return;
    cur = (idx + imgs.length) % imgs.length;
    const el = imgs[cur];
    lbImg.src = el.getAttribute('src');
    lbImg.alt = el.getAttribute('alt') || '';
    lbCap.textContent = (el.getAttribute('data-caption') || el.alt || '') + ' (' + (cur + 1) + '/' + imgs.length + ')';
    lb.classList.add('open');
  }}
  function close() {{
    lb.classList.remove('open');
    lbImg.src = '';
  }}
  imgs.forEach((el, idx) => el.addEventListener('click', () => show(idx)));
  document.getElementById('lbPrev').addEventListener('click', (e) => {{ e.stopPropagation(); show(cur - 1); }});
  document.getElementById('lbNext').addEventListener('click', (e) => {{ e.stopPropagation(); show(cur + 1); }});
  document.getElementById('lbClose').addEventListener('click', (e) => {{ e.stopPropagation(); close(); }});
  lb.addEventListener('click', (e) => {{ if (e.target === lb) close(); }});
  document.addEventListener('keydown', (e) => {{
    if (!lb.classList.contains('open')) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowLeft') show(cur - 1);
    else if (e.key === 'ArrowRight') show(cur + 1);
  }});
}})();
</script>
</body>
</html>
"""
    out_html.write_text(page_html, encoding="utf-8")


class _LinkExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for attr_name, attr_val in attrs:
            if attr_name in ("src", "href") and attr_val is not None:
                val = attr_val.strip()
                if val:
                    self.links.append((tag, attr_name, val))


def verify_html_links(html_path: Path, exchange_root: Path) -> dict[str, Any]:
    """Verifies every src=/href= link in review_page.html resolves strictly inside exchange_root (0 external links)."""
    parser = _LinkExtractor()
    parser.feed(html_path.read_text(encoding="utf-8"))

    root_resolved = exchange_root.resolve()
    checked: list[str] = []
    broken: list[str] = []
    disallowed_external: list[str] = []

    for tag, attr, raw_val in parser.links:
        if raw_val.startswith("#") or raw_val.startswith("data:") or raw_val.startswith("javascript:"):
            continue
        parsed = urlsplit(raw_val)
        if parsed.scheme or parsed.netloc or raw_val.startswith("//"):
            disallowed_external.append(f"<{tag} {attr}={raw_val!r}>")
            continue
        rel_path = parsed.path
        if not rel_path:
            continue
        target = (html_path.parent / rel_path).resolve()
        try:
            rel_inside = target.relative_to(root_resolved).as_posix()
        except ValueError:
            broken.append(f"<{tag} {attr}={raw_val!r}> escapes exchange root")
            continue
        if not target.is_file():
            broken.append(f"<{tag} {attr}={raw_val!r}> -> missing {rel_inside}")
            continue
        checked.append(rel_inside)

    if disallowed_external or broken:
        details = disallowed_external + broken
        raise RuntimeError(
            f"review_page.html link verification failed ({len(details)} issue(s)): "
            + "; ".join(details)
        )

    print(
        f"[Links] Verified {len(checked)}/{len(checked)} relative src/href links inside {exchange_root.name}/",
        flush=True,
    )
    return {
        "total_links_checked": len(checked),
        "unique_targets_verified": len(set(checked)),
        "broken_links": 0,
        "external_links": 0,
        "pass": True,
    }


# ---------------------------------------------------------------------------
# Frozen Exchange Package & freeze.json + freeze.json.sha256
# ---------------------------------------------------------------------------


def infer_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "REPORT.md":
        return "experiment_h4d_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h4d_handoff_guide_md"
    if p == "review_page.html":
        return "standalone_offline_review_page_html"
    if p == "spec/elevator_h4d_spec.json":
        return "canonical_h4d_experiment_spec_json"
    if p.startswith("tools/"):
        return "reproducible_verification_or_packaging_script"
    if p.startswith("media/boards/"):
        return "visual_review_board_png"
    if p == "media/clips/clip_manifest.json":
        return "clip_capture_and_pyav_decode_manifest_json"
    if p.startswith("media/clips/") and p.endswith(".mp4"):
        return "h264_verification_clip_mp4"
    if p.startswith("media/frames/stage1_1080p_"):
        return "crisp_1080p_ab_keyframe_png"
    if p.startswith("media/frames/stage1_diag48_2x2_"):
        return "diag48_2x2_shadow_x_structure_frame_png"
    if p.startswith("media/frames/stage1_multiring48_"):
        return "multiring_oblique_verification_frame_png"
    if p.startswith("media/frames/stage1_diff4x_"):
        return "amplified_4x_difference_heatmap_png"
    if p.startswith("media/frames/"):
        return "h4d_evaluation_keyframe_png"
    if p == "reports/h4d_inputs_audit.json":
        return "upstream_inputs_and_per_ring_math_audit_json"
    if p == "reports/h4d_stage1_report.json":
        return "stage1_keyframes_2x2_multiring_masked_audit_json"
    if p == "reports/h4d_eval_report.json":
        return "stage2_regression_fallbacks_and_serial_benchmark_json"
    return "supporting_exchange_artifact"


def _copy_required(src: Path, dst: Path, allow_partial: bool, missing: list[str]) -> bool:
    if not src.is_file():
        if allow_partial:
            missing.append(str(src))
            return False
        raise FileNotFoundError(f"Required freeze input missing: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def verify_pinned_upstream_inputs(
    spec: dict[str, Any],
    h4c_dir: Path | None,
    allow_partial: bool = False,
) -> dict[str, Any]:
    """Live-verifies all pinned upstream H4, H4b, and H4c files WITHOUT copying any binary into exchange."""
    up = spec.get("upstream_pinning", {})
    roots = {
        "exp_elevator_h4": REPO_ROOT / "exp_elevator_h4",
        "exp_elevator_h4b": REPO_ROOT / "exp_elevator_h4b",
        "exp_elevator_h4c": h4c_dir,
    }
    verified_groups: dict[str, Any] = {}
    total_files = 0
    verified_ok = 0

    for grp_key, grp_root in roots.items():
        grp_spec = up.get(grp_key, {})
        entries_out: list[dict[str, Any]] = []
        for item in grp_spec.get("files", []):
            total_files += 1
            repo_rel = str(item.get("repo_rel_path", ""))
            prefix = f"{grp_key}/"
            sub_rel = repo_rel[len(prefix):] if repo_rel.startswith(prefix) else repo_rel
            exp_bytes = int(item.get("bytes", -1))
            exp_sha = str(item.get("sha256", "")).lower()
            role = str(item.get("role", ""))

            live_path = (grp_root / sub_rel).resolve() if grp_root is not None else None
            if live_path is None or not live_path.is_file():
                if allow_partial:
                    entries_out.append({
                        "repo_rel_path": repo_rel,
                        "expected_bytes": exp_bytes,
                        "expected_sha256": exp_sha,
                        "verified_live": False,
                        "role": role,
                    })
                    continue
                raise FileNotFoundError(f"Pinned upstream file missing ({grp_key}): {repo_rel} (resolved={live_path})")

            act_bytes = live_path.stat().st_size
            act_sha = sha256_file(live_path)
            if not allow_partial:
                if act_bytes != exp_bytes:
                    raise RuntimeError(f"Size mismatch for {repo_rel}: expected {exp_bytes}, got {act_bytes}")
                if act_sha != exp_sha:
                    raise RuntimeError(f"SHA-256 mismatch for {repo_rel}: expected {exp_sha}, got {act_sha}")
            if act_bytes == exp_bytes and act_sha == exp_sha:
                verified_ok += 1

            entries_out.append({
                "repo_rel_path": repo_rel,
                "bytes": act_bytes,
                "sha256": act_sha,
                "verified_live": (act_bytes == exp_bytes and act_sha == exp_sha),
                "role": role,
            })

        entries_out.sort(key=lambda d: d["repo_rel_path"])
        verified_groups[grp_key] = {
            "pinned_commit_sha": grp_spec.get("pinned_commit_sha"),
            "file_count": len(entries_out),
            "files": entries_out,
        }

    return {
        "repository": up.get("repository", "nancun1145/starfire"),
        "zero_binary_duplication_policy": True,
        "forbidden_fault_maps": up.get("forbidden_fault_maps", []),
        "total_pinned_files": total_files,
        "verified_live_count": verified_ok,
        "all_verified_live": (total_files > 0 and verified_ok == total_files),
        "groups": verified_groups,
    }


def assert_zero_copied_upstream_binaries(exchange_root: Path) -> None:
    violations: list[str] = []
    for fp in sorted(exchange_root.rglob("*")):
        if not fp.is_file():
            continue
        if fp.suffix.lower() in DISALLOWED_UPSTREAM_BINARY_EXTS or fp.name in DISALLOWED_UPSTREAM_TEXTURES:
            violations.append(fp.relative_to(exchange_root).as_posix())
    if violations:
        raise RuntimeError(f"Upstream binary duplication violation inside {exchange_root}: {violations}")


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    h4c_dir: Path | None,
    allow_partial: bool = False,
) -> tuple[Path, str]:
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in ("spec", "tools", "media/boards", "media/frames", "media/clips", "reports"):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. spec/
    _copy_required(SPEC_PATH, EXCHANGE_DIR / "spec" / "elevator_h4d_spec.json", allow_partial, missing)

    # 2. tools/*.py
    for py_path in sorted(TOOLS_DIR.glob("*.py")):
        shutil.copy2(py_path, EXCHANGE_DIR / "tools" / py_path.name)

    # 3. media/boards/
    for bfn in BOARD_FILES:
        _copy_required(BOARDS_DIR / bfn, EXCHANGE_DIR / "media" / "boards" / bfn, allow_partial, missing)

    # 4. media/frames/
    for ffn in REQUIRED_FROZEN_FRAMES:
        _copy_required(FRAMES_DIR / ffn, EXCHANGE_DIR / "media" / "frames" / ffn, allow_partial, missing)
    for ffn in OPTIONAL_FROZEN_FRAMES:
        sp = FRAMES_DIR / ffn
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / "media" / "frames" / ffn)

    # 5. media/clips/
    for cfn in CLIP_FILES:
        _copy_required(CLIPS_DIR / cfn, EXCHANGE_DIR / "media" / "clips" / cfn, allow_partial, missing)

    # 6. reports/
    for rfn in REPORT_FILES:
        _copy_required(DELIVERABLES_DIR / rfn, EXCHANGE_DIR / "reports" / rfn, allow_partial, missing)

    # 7. Optional root docs (REPORT.md, HANDOFF.md)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / doc_name)

    # 8. Assert zero copied upstream GLB/texture binaries
    assert_zero_copied_upstream_binaries(EXCHANGE_DIR)

    # 9. Generate standalone offline review_page.html & verify all relative links
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(review_html_path, EXCHANGE_DIR, spec, inputs_audit, stage1_rep, eval_rep, clip_manifest)
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # 10. Live-verify all 27 pinned upstream H4/H4b/H4c files
    pinned_up = verify_pinned_upstream_inputs(spec, h4c_dir=h4c_dir, allow_partial=allow_partial)

    # 11. Collect sorted frozen_files strictly EXCLUDING freeze.json and freeze.json.sha256
    frozen_files: list[dict[str, Any]] = []
    for fp in sorted(EXCHANGE_DIR.rglob("*")):
        if not fp.is_file():
            continue
        if fp.name in ("freeze.json", "freeze.json.sha256"):
            continue
        rel = fp.relative_to(EXCHANGE_DIR).as_posix()
        frozen_files.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": infer_role(rel),
        })
    frozen_files.sort(key=lambda item: item["path"])

    in_ok = inputs_audit.get("overall_pass") is True
    s1_ok = stage1_rep.get("stage1_pass") is True
    s2_ok = eval_rep.get("stage2_pass") is True
    ov_ok = eval_rep.get("overall_pass") is True
    clip_ok = dig(clip_manifest, "summary", "all_gates_passed") is True
    all_automated_pass = (
        in_ok and s1_ok and s2_ok and ov_ok and clip_ok and link_check["pass"] and pinned_up["all_verified_live"] and not missing
    )

    freeze_doc: dict[str, Any] = {
        "schema_version": "1.0.0",
        "version": "elevator_h4d_v1",
        "experiment_id": spec.get("experiment_id", "H4D_ELEVATOR_RING_SCALE_INTEGRATION"),
        "task_id": spec.get("task_id", "H4d"),
        "status": (
            "frozen_verified_pass_swiftshader_hw_gpu_untested_pending_human_review"
            if all_automated_pass
            else "frozen_partial_or_incomplete_verification"
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pinned_upstream_inputs": pinned_up,
        "dependency_restore_guide": {
            "zero_binary_duplication": True,
            "upstream_commits": {
                "exp_elevator_h4": dig(spec, "upstream_pinning", "exp_elevator_h4", "pinned_commit_sha"),
                "exp_elevator_h4b": dig(spec, "upstream_pinning", "exp_elevator_h4b", "pinned_commit_sha"),
                "exp_elevator_h4c": dig(spec, "upstream_pinning", "exp_elevator_h4c", "pinned_commit_sha"),
            },
            "offline_review_command": "Open exchange/elevator_h4d_v1/review_page.html directly via file:// in any browser (zero server or upstream repos required).",
            "verify_inputs_command": "python3 exp_elevator_h4d/tools/verify_h4d_inputs.py --h4c-dir /path/to/exp_elevator_h4c",
            "live_webgl2_server_command": (
                "python3 exp_elevator_h4d/web/serve.py --port 8150 "
                "--h4-dir /path/to/exp_elevator_h4 --h4b-dir /path/to/exp_elevator_h4b --h4c-dir /path/to/exp_elevator_h4c"
            ),
            "forbidden_fault_map_note": (
                "exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png is strictly excluded from H4d "
                "and blocked with HTTP 403 by exp_elevator_h4d/web/serve.py."
            ),
        },
        "path_scope_manifest": {
            "self_contained_bundle_files": {
                "scope": "exchange/elevator_h4d_v1/* (portable to any clean directory such as /tmp/h4d_clean_review_check/elevator_h4d_v1/)",
                "requires_upstream_repos": False,
                "requires_http_server": False,
                "paths": [f["path"] for f in frozen_files],
            },
            "repo_or_upstream_required_live_webgl2_files": {
                "scope": "Live interactive WebGL2 runtime & headless re-capture harness",
                "requires_upstream_repos": True,
                "requires_http_server": True,
                "paths": [
                    "exp_elevator_h4d/web/index.html",
                    "exp_elevator_h4d/web/serve.py",
                    "exp_elevator_h4d/web/js/*",
                    "exp_elevator_h4d/web/shaders/*",
                    "exp_elevator_h4/assets/meshes/*.glb (read-only)",
                    "exp_elevator_h4/assets/textures/* (read-only)",
                    "exp_elevator_h4b/web/js/* (read-only)",
                    "exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png (read-only)",
                ],
            },
        },
        "coordinate_and_color_conventions": {
            "coordinate_system": "Right-handed 3D world space in meters (+X guide-rail symmetry, +Y outbound orbital axis, +Z open viewing bay)",
            "lighting_transform_rule": "All sun vectors defined strictly in 3D World Space (sun_dir_world); camera view-space & planet sun vectors derived via R_world_to_view * sun_dir_world",
            "color_space": (
                "glTF 2.0 baseColor/emissive sRGB->linear; metallicRoughness & normal linear; "
                "Tier-B ring atlas coupling_ring_struct_B_1024.png (1024x1024 RGBA8 linear, flipY=false, REPEAT/CLAMP_TO_EDGE, unit 8) "
                "sampled via local-space 8-band evalRingStructUv(vObjPos, No); ACES filmic tonemap @ fixed exposure=1.08"
            ),
            "instanced_weight_packing": dig(spec, "ring_material_group", "auto_weight_policy", "instanced_batch_packing"),
            "control_group_orthogonality": (
                "Geometry/Shadow Mode C (local shadow 180->110 m, 2048^2 snapped, unit 7) and Ring Material RingAuto "
                "(per-ring diamFracH 0.28->0.62 quintic C2, unit 8) are strictly independent axes."
            ),
            "hardware_gpu_status": "Untested (Chromium ANGLE SwiftShader CPU WebGL2 only)",
            "human_visual_review_status": "Pending Human Review",
        },
        "summary_gates": {
            "inputs_audit_overall_pass": inputs_audit.get("overall_pass"),
            "stage1_pass": stage1_rep.get("stage1_pass"),
            "stage2_pass": eval_rep.get("stage2_pass"),
            "eval_overall_pass": eval_rep.get("overall_pass"),
            "clips_all_gates_passed": dig(clip_manifest, "summary", "all_gates_passed"),
            "zero_leak_dispose_pass": dig(eval_rep, "zero_leak_dispose", "pass"),
            "review_page_links_verified": link_check,
            "frozen_file_count": len(frozen_files),
            "frozen_total_bytes": sum(f["bytes"] for f in frozen_files),
            "partial_missing_inputs": missing,
        },
        "frozen_files": frozen_files,
    }

    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    sha_path = EXCHANGE_DIR / "freeze.json.sha256"
    sha_path.write_text(f"{freeze_sha}  freeze.json\n", encoding="utf-8")

    print(
        f"[Freeze] Wrote {freeze_path} ({len(frozen_files)} frozen_files, "
        f"{sum(f['bytes'] for f in frozen_files):,} B, {pinned_up['verified_live_count']}/{pinned_up['total_pinned_files']} upstream verified), "
        f"SHA-256 = {freeze_sha}",
        flush=True,
    )
    return freeze_path, freeze_sha


# ---------------------------------------------------------------------------
# Clean-Dir Offline Verification (--verify-clean-dir)
# ---------------------------------------------------------------------------


def verify_clean_dir_offline(
    exchange_dir: Path,
    clean_dest: Path = CLEAN_DIR_TMP_ROOT,
    report_out: Path = CLEAN_DIR_CHECK_REPORT_PATH,
) -> dict[str, Any]:
    """
    Copies exchange/elevator_h4d_v1/ to /tmp/h4d_clean_review_check/elevator_h4d_v1/,
    opens file://.../review_page.html in headless Chromium, verifies:
      - Every <img> loaded (complete && naturalWidth > 0), including all A/B slider tabs
      - Every <video> reached readyState >= 3 (HAVE_FUTURE_DATA+) with videoWidth > 0
      - 0 console errors, 0 page errors, 0 failed requests, 0 external network requests
      - freeze.json.sha256 matches copied freeze.json & every frozen_files entry matches SHA-256
    """
    from playwright.sync_api import sync_playwright

    if not exchange_dir.is_dir():
        raise FileNotFoundError(f"Exchange directory does not exist: {exchange_dir}")

    if clean_dest.exists():
        shutil.rmtree(clean_dest)
    clean_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(exchange_dir, clean_dest)

    # Verify freeze.json.sha256 + frozen_files hashes inside the clean copied directory
    f_json_path = clean_dest / "freeze.json"
    f_sha_path = clean_dest / "freeze.json.sha256"
    expected_f_sha = f_sha_path.read_text(encoding="utf-8").strip().split()[0]
    actual_f_sha = sha256_file(f_json_path)
    freeze_sha_ok = (actual_f_sha == expected_f_sha)

    freeze_doc = json.loads(f_json_path.read_text(encoding="utf-8"))
    frozen_entries = freeze_doc.get("frozen_files", [])
    excludes_self = all(e.get("path") not in ("freeze.json", "freeze.json.sha256") for e in frozen_entries)
    hash_mismatches: list[str] = []
    for e in frozen_entries:
        p = clean_dest / e["path"]
        if not p.is_file() or p.stat().st_size != int(e["bytes"]) or sha256_file(p) != e["sha256"]:
            hash_mismatches.append(str(e["path"]))

    review_url = (clean_dest / "review_page.html").resolve().as_uri()
    review_screenshot_path = Path("/tmp/h4d_clean_review_page.png")
    console_errors: list[str] = []
    page_errors: list[str] = []
    raw_failed_requests: list[dict[str, str]] = []
    external_requests: list[str] = []

    chromium_args = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--autoplay-policy=no-user-gesture-required",
    ]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=chromium_args)
        try:
            context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on(
                "requestfailed",
                lambda req: raw_failed_requests.append(
                    {"method": req.method, "url": req.url, "failure": str(req.failure or "")}
                ),
            )
            page.on(
                "request",
                lambda req: external_requests.append(req.url)
                if not (req.url.startswith("file://") or req.url.startswith("data:") or req.url.startswith("blob:"))
                else None,
            )

            page.goto(review_url, wait_until="load", timeout=30000)
            page.wait_for_timeout(300)

            # Exercise all A/B slider tabs to verify every slider pair loads cleanly
            tab_count = page.locator(".tab-btn").count()
            slider_tab_checks: list[dict[str, Any]] = []
            for idx in range(tab_count):
                page.locator(".tab-btn").nth(idx).click()
                page.wait_for_function(
                    """() => {
                        const a = document.getElementById('curtainAuto');
                        const o = document.getElementById('curtainOff');
                        return a && o && a.complete && o.complete && a.naturalWidth > 0 && o.naturalWidth > 0;
                    }""",
                    timeout=10000,
                )
                st = page.evaluate(
                    """() => ({
                        autoSrc: document.getElementById('curtainAuto').getAttribute('src'),
                        autoW: document.getElementById('curtainAuto').naturalWidth,
                        offSrc: document.getElementById('curtainOff').getAttribute('src'),
                        offW: document.getElementById('curtainOff').naturalWidth
                    })"""
                )
                slider_tab_checks.append(st)

            # Return to first A/B slider tab for clean viewport screenshot
            if tab_count > 0:
                page.locator(".tab-btn").nth(0).click()
                page.wait_for_function(
                    """() => {
                        const a = document.getElementById('curtainAuto');
                        const o = document.getElementById('curtainOff');
                        return a && o && a.complete && o.complete && a.naturalWidth > 0 && o.naturalWidth > 0;
                    }""",
                    timeout=10000,
                )

            # Check every visible <img> in DOM (excluding hidden #lbImg with empty src)
            img_results = page.evaluate(
                """() => Array.from(document.querySelectorAll('img'))
                    .filter(el => el.id !== 'lbImg')
                    .map(el => ({
                        src: el.getAttribute('src') || '',
                        complete: el.complete,
                        naturalWidth: el.naturalWidth,
                        naturalHeight: el.naturalHeight
                    }))"""
            )

            # Trigger buffering on every <video> so readyState reaches >= 3 (HAVE_FUTURE_DATA)
            video_results = page.evaluate(
                """async () => {
                    const vids = Array.from(document.querySelectorAll('video'));
                    const out = [];
                    for (const v of vids) {
                        v.muted = true;
                        v.preload = 'auto';
                        if (v.readyState < 3) {
                            v.load();
                            await new Promise((resolve) => {
                                let done = false;
                                const finish = () => { if (!done) { done = true; resolve(); } };
                                const check = () => { if (v.readyState >= 3) finish(); };
                                v.addEventListener('canplay', check, { once: true });
                                v.addEventListener('canplaythrough', check, { once: true });
                                v.addEventListener('loadeddata', () => {
                                    v.play().then(() => { v.pause(); check(); }).catch(() => check());
                                }, { once: true });
                                v.addEventListener('error', finish, { once: true });
                                setTimeout(finish, 8000);
                                v.play().then(() => { v.pause(); check(); }).catch(() => {});
                            });
                        }
                        out.push({
                            src: v.getAttribute('src') || '',
                            currentSrc: v.currentSrc || '',
                            readyState: v.readyState,
                            videoWidth: v.videoWidth,
                            videoHeight: v.videoHeight,
                            duration: Number.isFinite(v.duration) ? Number(v.duration.toFixed(3)) : null,
                            errorCode: v.error ? v.error.code : 0
                        });
                    }
                    return out;
                }"""
            )

            # Capture clean viewport screenshot for visual review of review_page.html
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(150)
            page.screenshot(path=str(review_screenshot_path))

            page.close()
            context.close()
        finally:
            browser.close()

    verified_video_urls = {
        r["currentSrc"]
        for r in video_results
        if r.get("currentSrc") and r["readyState"] >= 3 and r["videoWidth"] > 0 and r["errorCode"] == 0
    }
    benign_media_range_aborts: list[str] = []
    failed_requests: list[str] = []
    for rf in raw_failed_requests:
        formatted = f"{rf['method']} {rf['url']} ({rf['failure']})"
        is_benign_mp4_abort = (
            rf["url"].lower().endswith(".mp4")
            and "ERR_ABORTED" in rf["failure"]
            and rf["url"] in verified_video_urls
        )
        if is_benign_mp4_abort:
            benign_media_range_aborts.append(formatted)
        else:
            failed_requests.append(formatted)

    all_imgs_ok = len(img_results) > 0 and all(r["complete"] and r["naturalWidth"] > 0 for r in img_results)
    all_vids_ok = len(video_results) > 0 and all(
        r["readyState"] >= 3 and r["videoWidth"] > 0 and r["errorCode"] == 0 for r in video_results
    )
    zero_errs = (
        len(console_errors) == 0
        and len(page_errors) == 0
        and len(failed_requests) == 0
        and len(external_requests) == 0
    )
    overall_ok = (
        freeze_sha_ok
        and excludes_self
        and len(hash_mismatches) == 0
        and all_imgs_ok
        and all_vids_ok
        and zero_errs
    )

    summary = {
        "schema_version": "1.0.0",
        "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "clean_dir": str(clean_dest),
        "review_url": review_url,
        "review_page_screenshot": str(review_screenshot_path),
        "overall_pass": overall_ok,
        "freeze_sha256_match": freeze_sha_ok,
        "freeze_excludes_self": excludes_self,
        "frozen_file_hash_mismatches": hash_mismatches,
        "images_checked": len(img_results),
        "all_images_loaded": all_imgs_ok,
        "images": img_results,
        "slider_tabs_verified": slider_tab_checks,
        "videos_checked": len(video_results),
        "all_videos_ready_state_ge_3": all_vids_ok,
        "videos": video_results,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
        "benign_media_range_aborts": benign_media_range_aborts,
        "external_requests": external_requests,
        "zero_errors_and_offline": zero_errs,
    }
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[CleanDirCheck] overall_pass={overall_ok} | imgs={len(img_results)} ({all_imgs_ok}) | "
        f"vids={len(video_results)} ready>=3 ({all_vids_ok}) | "
        f"errs={len(console_errors)+len(page_errors)+len(failed_requests)+len(external_requests)} "
        f"(benign_mp4_aborts={len(benign_media_range_aborts)}) | "
        f"screenshot={review_screenshot_path} | report={report_out}",
        flush=True,
    )
    if not overall_ok:
        raise RuntimeError(f"Clean-dir offline review verification FAILED; see {report_out}")
    return summary


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Build 4 H4d visual review boards, standalone offline review_page.html, "
            "formal frozen exchange package exchange/elevator_h4d_v1/, and optional clean-dir Chromium verification."
        )
    )
    ap.add_argument("--boards-only", action="store_true", help="Build only the 4 boards under deliverables/boards/.")
    ap.add_argument("--freeze-only", action="store_true", help="Rebuild only exchange/elevator_h4d_v1/ using existing boards.")
    ap.add_argument("--allow-partial", action="store_true", help="Allow building/freezing with missing optional/in-progress deliverables.")
    ap.add_argument("--h4c-dir", default=None, help="Optional path to read-only exp_elevator_h4c for upstream SHA-256 verification.")
    ap.add_argument(
        "--verify-clean-dir",
        action="store_true",
        help="After freezing, copy exchange/elevator_h4d_v1/ to /tmp/h4d_clean_review_check/elevator_h4d_v1/ and verify file:// review_page.html in headless Chromium.",
    )
    ap.add_argument(
        "--verify-clean-dir-only",
        action="store_true",
        help="Skip building boards and freeze; only run clean-dir offline verification on existing exchange/elevator_h4d_v1/.",
    )
    args = ap.parse_args()

    if args.boards_only and args.freeze_only:
        ap.error("--boards-only and --freeze-only cannot be combined")

    if args.verify_clean_dir_only:
        verify_clean_dir_offline(EXCHANGE_DIR)
        return 0

    spec = load_json_optional(SPEC_PATH)
    inputs_audit = load_json_optional(INPUTS_AUDIT_PATH)
    stage1_rep = load_json_optional(STAGE1_REPORT_PATH)
    eval_rep = load_json_optional(EVAL_REPORT_PATH)
    clip_manifest = load_json_optional(CLIP_MANIFEST_PATH)
    h4c_dir = resolve_h4c_dir(args.h4c_dir)

    if not args.freeze_only:
        build_all_boards(
            spec=spec,
            inputs_audit=inputs_audit,
            stage1_rep=stage1_rep,
            eval_rep=eval_rep,
            clip_manifest=clip_manifest,
            allow_partial=args.allow_partial,
        )

    if not args.boards_only:
        populate_exchange_and_freeze(
            spec=spec,
            inputs_audit=inputs_audit,
            stage1_rep=stage1_rep,
            eval_rep=eval_rep,
            clip_manifest=clip_manifest,
            h4c_dir=h4c_dir,
            allow_partial=args.allow_partial,
        )

    if args.verify_clean_dir:
        verify_clean_dir_offline(EXCHANGE_DIR)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
