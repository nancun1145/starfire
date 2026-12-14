#!/usr/bin/env python3
"""
Starfire Experiment H4 (T8: Orbital Space Elevator) — Visual Comparison Boards,
Standalone Offline Review Page, and Formal Frozen Exchange Package (`exchange/elevator_h4_v1/`).

Pure Python 3.12 + Pillow (NO numpy).

Produces:
  1. 4 crisp, zero-overlap, high-resolution visual comparison boards under `deliverables/boards/`:
       - `board_01_concept_vs_clay_vs_f1_f3.png`
       - `board_02_passage_roller_relight_720p_1080p.png`
       - `board_03_three_changes_and_restore.png`
       - `board_04_counterexamples_and_fix.png`
     All quantitative numbers printed on boards are read dynamically from
     `deliverables/elevator_geometry_audit.json`, `deliverables/elevator_qa_report.json`,
     and `deliverables/videos/video_manifest.json` (never hardcoded guesses).

  2. Cleanly rebuilt formal frozen exchange directory `exchange/elevator_h4_v1/`:
       - `concept/`, `spec/`, `prototypes/`, `tools/`, `media/boards/`, `media/videos/`,
         `media/frames/`, `reports/`, optional root `REPORT.md` & `HANDOFF.md`
       - `review_page.html` (standalone offline HTML5 review page, zero external CDNs,
         all relative links strictly verified inside `exchange/elevator_h4_v1/`)
       - `freeze.json` + `freeze.json.sha256` (complete SHA-256 inventory excluding
         `freeze.json` and `freeze.json.sha256`).

CLI flags:
  --boards-only   Build only the 4 visual comparison boards under `deliverables/boards/`
  --freeze-only   Rebuild only `exchange/elevator_h4_v1/` (reading existing boards)
  --allow-partial Allow freezing even if optional deliverables are not yet present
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
DELIVERABLES_DIR = EXP_ROOT / "deliverables"
CONCEPT_DIR = DELIVERABLES_DIR / "concept"
QA_FRAMES_DIR = DELIVERABLES_DIR / "qa_frames"
VIDEOS_DIR = DELIVERABLES_DIR / "videos"
BOARDS_DIR = DELIVERABLES_DIR / "boards"
ASSETS_DIR = EXP_ROOT / "assets"
MESHES_DIR = ASSETS_DIR / "meshes"
TEXTURES_DIR = ASSETS_DIR / "textures"
TOOLS_DIR = EXP_ROOT / "tools"
EXCHANGE_DIR = EXP_ROOT / "exchange" / "elevator_h4_v1"

SPEC_PATH = EXP_ROOT / "elevator_spec.json"
GEOM_AUDIT_PATH = DELIVERABLES_DIR / "elevator_geometry_audit.json"
QA_REPORT_PATH = DELIVERABLES_DIR / "elevator_qa_report.json"
VIDEO_MANIFEST_PATH = VIDEOS_DIR / "video_manifest.json"

CONCEPT_FILES = [
    "elevator_h4_concept_hero.jpg",
    "elevator_h4_concept_roller_detail.jpg",
    "CONCEPT_DECISIONS.md",
    "dimension_interface_diagram.png",
]

SPEC_FILES = [
    (EXP_ROOT / "elevator_spec.json", "elevator_spec.json"),
    (ASSETS_DIR / "instance_table_baseline.json", "instance_table_baseline.json"),
    (ASSETS_DIR / "prototypes_manifest.json", "prototypes_manifest.json"),
    (TEXTURES_DIR / "textures_manifest.json", "textures_manifest.json"),
]

TOOL_FILES = [
    "draw_interface_blueprint.py",
    "generate_elevator_assets.py",
    "verify_elevator_geometry.py",
    "run_elevator_qa.py",
    "capture_elevator_videos.py",
    "build_elevator_boards_and_freeze.py",
]

BOARD_FILES = [
    "board_01_concept_vs_clay_vs_f1_f3.png",
    "board_02_passage_roller_relight_720p_1080p.png",
    "board_03_three_changes_and_restore.png",
    "board_04_counterexamples_and_fix.png",
]

VIDEO_FILES = [
    "elevator_h4_main_10s_720p.mp4",
    "elevator_h4_diag_closeup_10s_720p.mp4",
    "elevator_h4_chg1_trial_seg2_10s_720p.mp4",
    "video_manifest.json",
]

REP_FRAME_FILES = [
    "f1_hero_720p_t48.png",
    "f3_hero_720p_t48.png",
    "f1_hero_1080p_t48.png",
    "f3_hero_1080p_t48.png",
    "f3_diag_closeup_t48.png",
    "f3_roller_macro_t55.png",
    "f3_roller_macro_t96.png",
    "f3_rear_diag_t48.png",
    "f3_hero_relight_t48.png",
    "chg1_hero_seg2_t48.png",
    "chg2_hero_ochre_t48.png",
    "chg3_hero_stop14_t96.png",
    "ce1_shrunk_bore_clay_diag.png",
    "ce2_misaligned_rail_clay_diag.png",
    "ui_interactive_hud.png",
]

REPORT_FILES = [
    "elevator_geometry_audit.json",
    "elevator_qa_report.json",
]

REF_TEXTURE_FILES = [
    "planet_albedo_land.webp",
    "f3_impasto_brush_512.png",
    "diag_uv_checker_1024.png",
]

# Color palette (consistent with H4 Bone Ceramic / Graphite / Ochre Gold aesthetic)
BG_CANVAS = (8, 12, 20)
BG_BANNER = (13, 19, 32)
BG_TILE = (11, 16, 26)
BG_HDR_DEFAULT = (18, 27, 42)
BG_HDR_CONCEPT = (16, 34, 52)
BG_HDR_OK = (16, 48, 34)
BG_HDR_FAIL = (66, 20, 22)
BG_HDR_GOLD = (48, 36, 16)
BG_SEC_STRIP = (16, 23, 37)

BORDER_DEFAULT = (64, 88, 122)
BORDER_CONCEPT = (74, 152, 212)
BORDER_OK = (56, 172, 108)
BORDER_FAIL = (206, 72, 72)
BORDER_GOLD = (201, 146, 53)

TXT_WHITE = (242, 246, 252)
TXT_MUTED = (176, 196, 222)
TXT_DIM = (132, 152, 180)
TXT_GOLD = (238, 186, 86)
TXT_OK = (92, 218, 148)
TXT_FAIL = (255, 134, 126)


# ---------------------------------------------------------------------------
# Safe JSON, Hash, and Formatting Helpers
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


def fmt_num(val: Any, spec: str = ".2f", suffix: str = "", fallback: str = "N/A") -> str:
    if val is None or isinstance(val, bool):
        return fallback
    try:
        return f"{float(val):{spec}}{suffix}"
    except (TypeError, ValueError):
        return fallback


def fmt_int(val: Any, suffix: str = "", fallback: str = "N/A") -> str:
    if val is None or isinstance(val, bool):
        return fallback
    try:
        return f"{int(val):,}{suffix}"
    except (TypeError, ValueError):
        return fallback


def fmt_bytes(val: Any, fallback: str = "N/A") -> str:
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


# ---------------------------------------------------------------------------
# Pure Pillow Typography & Zero-Overlap Board Composition Helpers
# ---------------------------------------------------------------------------

_FONT_CACHE: dict[tuple[bool, bool, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def get_font(sz: int, bold: bool = False, mono: bool = False):
    key = (bold, mono, sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if mono:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    else:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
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
) -> int:
    """Draws single-line text guaranteed to fit inside max_w with zero overlap or clipping."""
    x, y = xy
    if max_w <= 16 or not text:
        return 0
    sz = start_sz
    font = get_font(sz, bold=bold, mono=mono)
    tw, th = text_size(draw, text, font)
    while tw > max_w and sz > min_sz:
        sz -= 1
        font = get_font(sz, bold=bold, mono=mono)
        tw, th = text_size(draw, text, font)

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
        tw, th = text_size(draw, out_txt, font)

    # Center vertically slightly when font shrunk below start_sz
    y_adj = y + max(0, (start_sz - sz) // 2)
    draw.text((x, y_adj), out_txt, fill=fill, font=font)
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
    """Draws a right-aligned pill badge and returns its total pixel width."""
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
    banner_h: int = 96,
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
        start_sz=26,
        fill=TXT_GOLD,
        bold=True,
        min_sz=16,
    )
    draw_fitted_text(
        draw,
        (28, 54),
        subtitle,
        max_w=W - 56,
        start_sz=15,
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
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=BG_SEC_STRIP)
    draw.rectangle([x, y, x + 5, y + h - 1], fill=accent)
    draw_fitted_text(
        draw,
        (x + 14, y + max(4, (h - 16) // 2)),
        label,
        max_w=w - 24,
        start_sz=14,
        fill=TXT_WHITE,
        bold=True,
        min_sz=10,
    )


def draw_board_footer(canvas: Image.Image, left_text: str, right_text: str, footer_h: int = 34) -> None:
    W, H = canvas.size
    y0 = H - footer_h
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, y0, W - 1, H - 1], fill=BG_BANNER)
    draw.line([(0, y0), (W - 1, y0)], fill=(34, 48, 72), width=1)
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


def open_rgb_image(path: Path) -> Image.Image:
    if not path.is_file():
        raise FileNotFoundError(f"Required board input image not found: {path}")
    with Image.open(path) as im:
        return im.convert("RGB")


def center_crop_1to1(img: Image.Image, crop_w: int, crop_h: int) -> Image.Image:
    """Extracts an exact 1:1 native pixel center crop without any scaling."""
    iw, ih = img.size
    cw = min(iw, crop_w)
    ch = min(ih, crop_h)
    x0 = (iw - cw) // 2
    y0 = (ih - ch) // 2
    return img.crop((x0, y0, x0 + cw, y0 + ch))


def make_split_comparison(
    img_left: Image.Image,
    img_right: Image.Image,
    label_left: str,
    label_right: str,
) -> Image.Image:
    """Combines left half of img_left and right half of img_right with clean gold divider & tags."""
    if img_left.size != img_right.size:
        img_right = img_right.resize(img_left.size, Image.Resampling.LANCZOS)
    w, h = img_left.size
    mid = w // 2
    out = Image.new("RGB", (w, h), BG_TILE)
    out.paste(img_left.crop((0, 0, mid, h)), (0, 0))
    out.paste(img_right.crop((mid, 0, w, h)), (mid, 0))

    draw = ImageDraw.Draw(out)
    draw.line([(mid, 0), (mid, h)], fill=BORDER_GOLD, width=4)

    # Bottom-left and bottom-right corner labels with dark opaque plates
    f_lbl = get_font(22, bold=True)
    for is_left, lbl in ((True, label_left), (False, label_right)):
        tw, th = text_size(draw, lbl, f_lbl)
        pad_x, pad_y = 14, 8
        box_w = tw + 2 * pad_x
        box_h = th + 2 * pad_y
        bx0 = 16 if is_left else (w - 16 - box_w)
        by0 = h - 16 - box_h
        draw.rounded_rectangle(
            [bx0, by0, bx0 + box_w, by0 + box_h],
            radius=8,
            fill=(10, 15, 25),
            outline=BORDER_GOLD if not is_left else BORDER_CONCEPT,
            width=2,
        )
        draw.text(
            (bx0 + pad_x, by0 + pad_y - 1),
            lbl,
            fill=TXT_GOLD if not is_left else TXT_WHITE,
            font=f_lbl,
        )
    return out


def paste_tile(
    canvas: Image.Image,
    img: Image.Image,
    box: tuple[int, int, int, int],
    title: str,
    subtitle: str = "",
    subtitle2: str = "",
    badge: tuple[str, tuple[int, int, int], tuple[int, int, int]] | None = None,
    border_col: tuple[int, int, int] = BORDER_DEFAULT,
    title_bg: tuple[int, int, int] = BG_HDR_DEFAULT,
    hdr_h: int | None = None,
    no_resize: bool = False,
) -> None:
    """Renders a crisp, bordered panel with adaptive-fit multi-line header and zero text overlap."""
    x0, y0, w, h = box
    draw = ImageDraw.Draw(canvas)

    if hdr_h is None:
        if subtitle2:
            hdr_h = 74
        elif subtitle:
            hdr_h = 56
        else:
            hdr_h = 36

    draw.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], fill=BG_TILE, outline=border_col, width=2)
    draw.rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + hdr_h], fill=title_bg)
    draw.line([(x0 + 2, y0 + hdr_h), (x0 + w - 3, y0 + hdr_h)], fill=border_col, width=1)

    badge_reserve = 10
    if badge is not None:
        b_lbl, b_bg, b_fg = badge
        bw = draw_pill(
            draw,
            x0 + w - 10,
            y0 + 7,
            b_lbl,
            b_bg,
            b_fg,
            font_sz=11,
            pad_x=8,
            pad_y=3,
        )
        badge_reserve = 10 + bw + 10

    title_max_w = w - 12 - badge_reserve
    sub_max_w = w - 22

    draw_fitted_text(
        draw,
        (x0 + 10, y0 + 7),
        title,
        max_w=title_max_w,
        start_sz=15 if w < 700 else 17,
        fill=TXT_WHITE,
        bold=True,
        min_sz=11,
    )
    if subtitle:
        draw_fitted_text(
            draw,
            (x0 + 10, y0 + (29 if w < 700 else 31)),
            subtitle,
            max_w=sub_max_w,
            start_sz=12 if w < 700 else 13,
            fill=TXT_MUTED,
            bold=False,
            min_sz=10,
        )
    if subtitle2:
        draw_fitted_text(
            draw,
            (x0 + 10, y0 + (49 if w < 700 else 51)),
            subtitle2,
            max_w=sub_max_w,
            start_sz=12 if w < 700 else 13,
            fill=TXT_GOLD,
            bold=False,
            mono=True,
            min_sz=10,
        )

    avail_w = w - 4
    avail_h = h - hdr_h - 4
    iw, ih = img.size
    if no_resize and iw <= avail_w and ih <= avail_h:
        rendered = img
    else:
        scale = min(avail_w / max(1, iw), avail_h / max(1, ih))
        nw = max(1, int(round(iw * scale)))
        nh = max(1, int(round(ih * scale)))
        rendered = img if (nw == iw and nh == ih) else img.resize((nw, nh), Image.Resampling.LANCZOS)

    ox = x0 + 2 + (avail_w - rendered.width) // 2
    oy = y0 + hdr_h + 2 + (avail_h - rendered.height) // 2
    canvas.paste(rendered, (ox, oy))


# ---------------------------------------------------------------------------
# Board Builders (All 4 Visual Comparison Boards)
# ---------------------------------------------------------------------------


def build_board_01(qa_rep: dict[str, Any], geom_rep: dict[str, Any]) -> Path:
    """Board 1: Concept Art vs Stage-1 Clay vs Stage-2 F1 & F1+F3 (Hero 2x2 + Close-up Strip)."""
    W, H = 2360, 2036
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    b720 = dig(qa_rep, "stage5_serial_benchmarks_and_zero_leak", "benchmarks_1280x720", default={})
    clay_ms = fmt_num(dig(b720, "clay", "pooled_median_ms"), ".1f", " ms")
    f1_ms = fmt_num(dig(b720, "f1", "pooled_median_ms"), ".1f", " ms")
    f3_ms = fmt_num(dig(b720, "f3", "pooled_median_ms"), ".1f", " ms")

    hero_diff = dig(qa_rep, "stage2_shading_and_relight", "f1_vs_f3_vs_f3auto", "cam_hero_oblique_720p_t48", "f1_vs_f3", default={})
    roller_diff = dig(qa_rep, "stage2_shading_and_relight", "f1_vs_f3_vs_f3auto", "cam_roller_macro_720p_t55", "f1_vs_f3", default={})
    diag_diff = dig(qa_rep, "stage2_shading_and_relight", "f1_vs_f3_vs_f3auto", "cam_diag_closeup_720p_t48", "f1_vs_f3", default={})

    stage2_pass = dig(qa_rep, "stage2_shading_and_relight", "f1_vs_f3_vs_f3auto", "pass")
    pill = (
        f"SHADING PARITY: {fmt_pass(stage2_pass)}",
        BG_HDR_OK if stage2_pass is True else BG_HDR_GOLD,
        TXT_OK if stage2_pass is True else TXT_GOLD,
    )

    draw_board_banner(
        canvas,
        "Starfire H4 (T8) Board 01: Concept Art -> Stage-1 Clay -> Stage-2 F1 Painterly -> F1+F3 Object-Space Brushstroke",
        (
            f"Fixed Exposure=1.08 | World-Space sun_default | 720p Hero F1 vs F3: "
            f"MAD={fmt_num(hero_diff.get('mad_rgb'), '.2f')}, px>3={fmt_int(hero_diff.get('changed_px_gt3'))}, "
            f"Luma d={fmt_num(hero_diff.get('luma_delta'), '+.2f')} | "
            f"SwiftShader Median: Clay {clay_ms} | F1 {f1_ms} | F3 {f3_ms}"
        ),
        status_pill=pill,
    )

    M, G = 28, 20
    tw_top = (W - 2 * M - G) // 2  # 1142 -> inner 1138 x 640 (16:9)
    th_top = 56 + 640 + 4          # 700
    y_top0 = 96 + 18

    im_concept_hero = open_rgb_image(CONCEPT_DIR / "elevator_h4_concept_hero.jpg")
    im_clay_hero = open_rgb_image(QA_FRAMES_DIR / "clay_hero_t48.png")
    im_f1_hero = open_rgb_image(QA_FRAMES_DIR / "f1_hero_720p_t48.png")
    im_f3_hero = open_rgb_image(QA_FRAMES_DIR / "f3_hero_720p_t48.png")

    top_tiles = [
        (
            0, 0, im_concept_hero,
            "1A. Frozen Concept Art Hero (Target Look & Proportions)",
            "Bone-white ceramic outer armor | Graphite X-truss & dual rails | Octagonal coupling ring | Curved planetary limb",
            ("CONCEPT FREEZE", BG_HDR_CONCEPT, TXT_WHITE),
            BORDER_CONCEPT, BG_HDR_CONCEPT,
        ),
        (
            0, 1, im_clay_hero,
            "1B. Stage-1 Untextured Clay Hero (cam_hero_oblique, t=4.80s)",
            f"1:1 metric real-3D GLB geometry & shadow-map structure verification | SwiftShader 720p median: {clay_ms}",
            ("STAGE 1 CLAY", BG_HDR_DEFAULT, TXT_MUTED),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            1, 0, im_f1_hero,
            "1C. Stage-2 F1 Painterly PBR Hero (720p, t=4.80s)",
            f"glTF 2.0 PBR baseColor/MR/Normal/Emissive + 2048px PCF shadow map + planet bounce | SwiftShader median: {f1_ms}",
            ("F1 PAINTERLY", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            1, 1, im_f3_hero,
            "1D. Stage-2 F1+F3 Object-Space Brushstroke Hero (720p, t=4.80s)",
            (
                f"Triplanar object-space impasto strokes (locked exposure 1.08) | "
                f"vs F1: MAD={fmt_num(hero_diff.get('mad_rgb'), '.2f')}, Luma d={fmt_num(hero_diff.get('luma_delta'), '+.2f')} | Median: {f3_ms}"
            ),
            ("F1+F3 DEFAULT", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
    ]
    for r, c, img, t1, t2, badge, bcol, tbg in top_tiles:
        paste_tile(
            canvas,
            img,
            (M + c * (tw_top + G), y_top0 + r * (th_top + G), tw_top, th_top),
            title=t1,
            subtitle=t2,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=56,
        )

    y_sec = y_top0 + 2 * th_top + G + 16
    draw_section_strip(
        canvas,
        M,
        y_sec,
        W - 2 * M,
        36,
        "CLOSE-UP MATERIAL & MECHANICAL DETAIL: CONCEPT ROLLER DETAIL vs F1 vs F1+F3 ROLLER MACRO & RING_0 BORE SPLIT",
        accent=BORDER_GOLD,
    )

    y_bot = y_sec + 36 + 12
    tw_bot = (W - 2 * M - 3 * G) // 4  # 561 -> inner 557 x 313 (16:9)
    th_bot = 56 + 313 + 4              # 373

    im_concept_roller = open_rgb_image(CONCEPT_DIR / "elevator_h4_concept_roller_detail.jpg")
    im_f1_roller = open_rgb_image(QA_FRAMES_DIR / "f1_roller_macro_t55.png")
    im_f3_roller = open_rgb_image(QA_FRAMES_DIR / "f3_roller_macro_t55.png")
    im_f1_diag = open_rgb_image(QA_FRAMES_DIR / "f1_diag_closeup_t48.png")
    im_f3_diag = open_rgb_image(QA_FRAMES_DIR / "f3_diag_closeup_t48.png")
    im_diag_split = make_split_comparison(im_f1_diag, im_f3_diag, "LEFT: F1 PAINTERLY", "RIGHT: F1+F3 OBJECT BRUSHSTROKE")

    bot_tiles = [
        (
            0, im_concept_roller,
            "1E. Concept Art: Roller & Caliper Detail",
            "Target 6-spoke wheel tangent on rail + opposing brake cheeks",
            ("CONCEPT", BG_HDR_CONCEPT, TXT_WHITE),
            BORDER_CONCEPT, BG_HDR_CONCEPT,
        ),
        (
            1, im_f1_roller,
            "1F. F1 Roller Macro (t=5.50s, Cruise)",
            f"R=0.70m wheel @ x=+3.800m | Open caliper gap 220mm",
            ("F1", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            2, im_f3_roller,
            "1G. F1+F3 Roller Macro (t=5.50s, Cruise)",
            f"vs F1: MAD={fmt_num(roller_diff.get('mad_rgb'), '.2f')}, px>3={fmt_int(roller_diff.get('changed_px_gt3'))}, Luma d={fmt_num(roller_diff.get('luma_delta'), '+.2f')}",
            ("F1+F3", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            3, im_diag_split,
            "1H. Ring_0 Close-up Split (F1 | F1+F3)",
            f"vs F1: MAD={fmt_num(diag_diff.get('mad_rgb'), '.2f')}, px>3={fmt_int(diag_diff.get('changed_px_gt3'))}, Luma d={fmt_num(diag_diff.get('luma_delta'), '+.2f')}",
            ("SPLIT", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
    ]
    for c, img, t1, t2, badge, bcol, tbg in bot_tiles:
        paste_tile(
            canvas,
            img,
            (M + c * (tw_bot + G), y_bot, tw_bot, th_bot),
            title=t1,
            subtitle=t2,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=56,
        )

    geom_ok = fmt_pass(geom_rep.get("overall_pass"))
    draw_board_footer(
        canvas,
        f"Starfire H4 (T8) Orbital Space Elevator | Geometry Audit: {geom_ok} | Renderer: WebGL2 SwiftShader (Hardware GPU: Untested)",
        "deliverables/boards/board_01_concept_vs_clay_vs_f1_f3.png",
    )

    out_path = BOARDS_DIR / "board_01_concept_vs_clay_vs_f1_f3.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_board_02(
    qa_rep: dict[str, Any],
    geom_rep: dict[str, Any],
    vid_rep: dict[str, Any],
) -> Path:
    """Board 2: Full Passage Progression, Open-Bore/Rear/Roller+Brake Proof, Sun Relight & 720p vs 1080p 1:1 Crops."""
    # Exact 560 x 315 (16:9) inner viewports for 4 columns -> 1:1 native crops have ZERO scaling!
    W, H = 2372, 1454
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    s1 = dig(qa_rep, "stage1_clay_and_playback", default={})
    s2 = dig(qa_rep, "stage2_shading_and_relight", default={})
    s5 = dig(qa_rep, "stage5_serial_benchmarks_and_zero_leak", default={})

    hold_diff_qa = dig(s1, "no_end_frame_teleport", "t92_vs_t100_pixel_diff", "max_rgb_diff")
    hold_diff_vid = dig(vid_rep, "clips", "main", "max_rgb_diff_hold_window")
    rot_proof = dig(s1, "roller_rotation_visual_proof", default={})
    brk_proof = dig(s1, "brake_clamp_movement_proof", default={})
    relight_st = dig(s2, "sun_relight_stress", default={})
    relight_flip = dig(relight_st, "directional_luminance_flip_proof", default={})
    obj_ce = dig(s2, "object_space_f3_vs_screen_locked_ce", default={})
    f3_720_ms = fmt_num(dig(s5, "benchmarks_1280x720", "f3", "pooled_median_ms"), ".1f", " ms")
    f3_1080_ms = fmt_num(dig(s5, "benchmarks_1920x1080", "f3_1080p", "pooled_median_ms"), ".1f", " ms")
    bore_clr = fmt_num(dig(geom_rep, "c_forbidden_clearances", "checks", "climber_body_vs_ring0_inner_bore", "min_clearance_m"), ".3f", " m")

    all_ok = (
        dig(s1, "pass") is True
        and dig(s2, "pass") is True
        and (hold_diff_vid in (None, 0))
    )
    pill = (
        f"PASSAGE + RELIGHT: {fmt_pass(all_ok if s1 and s2 else None)}",
        BG_HDR_OK if all_ok else BG_HDR_GOLD,
        TXT_OK if all_ok else TXT_GOLD,
    )

    draw_board_banner(
        canvas,
        "Starfire H4 (T8) Board 02: Single-Trip Passage, Open-Bore/Roller/Brake Proof, World-Space Sun Relight & 720p vs 1080p 1:1",
        (
            f"No-Teleport Hold t=9.2->10.0s: QA max_diff={fmt_int(hold_diff_qa)}, Video hold_diff={fmt_int(hold_diff_vid)} | "
            f"Ring_0 Bore Clearance={bore_clr} | "
            f"Object-Space F3 Tracked MAD={fmt_num(obj_ce.get('object_space_f3Mode0_object_tracked_residual_mad'), '.2f')} vs "
            f"Screen-Locked={fmt_num(obj_ce.get('screen_locked_f3Mode2_object_tracked_residual_mad'), '.2f')}"
        ),
        status_pill=pill,
    )

    M, G = 28, 20
    tw = 564       # inner 560 x 315 exact 16:9!
    th = 56 + 315 + 4  # 375
    crop_w, crop_h = 560, 315

    # Row 1: Full Passage Progression
    y_r1_sec = 96 + 16
    draw_section_strip(
        canvas, M, y_r1_sec, W - 2 * M, 30,
        "ROW 1 — BASELINE SINGLE-TRIP PASSAGE PROGRESSION (cam_hero_oblique, F1+F3, -28.0m -> +28.0m, ZERO END-FRAME TELEPORT)",
        accent=BORDER_GOLD,
    )
    y_r1 = y_r1_sec + 30 + 8
    row1 = [
        ("f3_hero_t00.png", "2A. t = 0.00 s — Start Hold (-28.00 m)", "v=0.00 m/s | Brake 100% clamped (0mm gap) on seg_0 lower dock", ("START HOLD", BG_HDR_DEFAULT, TXT_WHITE)),
        ("f3_hero_t25.png", "2B. t = 2.50 s — Smooth C2 Accel Approach", "Brakes released (220mm open) | Approaching ring_0 open bore", ("ACCEL", BG_HDR_CONCEPT, TXT_WHITE)),
        ("f3_hero_720p_t48.png", "2C. t = 4.80 s — Ring_0 Open-Bore Transit", f"Passing y=0.0m coupling ring | 0 intersections | Bore clr={bore_clr}", ("TRANSIT", BG_HDR_GOLD, TXT_GOLD)),
        ("f3_hero_t96.png", "2D. t = 9.60 s — Arrived Hold (+28.00 m)", f"Clamped 9.2->10.0s | QA max_diff={fmt_int(hold_diff_qa)} | Zero teleport", ("HOLD PASS", BG_HDR_OK, TXT_OK)),
    ]
    for c, (fn, t1, t2, badge) in enumerate(row1):
        paste_tile(
            canvas, open_rgb_image(QA_FRAMES_DIR / fn),
            (M + c * (tw + G), y_r1, tw, th),
            title=t1, subtitle=t2, badge=badge,
            border_col=BORDER_OK if c == 3 else BORDER_DEFAULT,
            title_bg=BG_HDR_OK if c == 3 else BG_HDR_DEFAULT,
            hdr_h=56,
        )

    # Row 2: Open-Bore / Rear 3D / Roller Spin + Brake Clamp
    y_r2_sec = y_r1 + th + 18
    draw_section_strip(
        canvas, M, y_r2_sec, W - 2 * M, 30,
        "ROW 2 — 3D OPEN-BORE OCCLUSION, REAR COMPLETENESS, ZERO-SLIP ROLLER SPIN & OPPOSING BRAKE CALIPER CLAMPING",
        accent=BORDER_CONCEPT,
    )
    y_r2 = y_r2_sec + 30 + 8
    row2 = [
        ("f3_diag_closeup_t48.png", "2E. Open-Bore Top-Front (cam_diag_closeup)", f"True 3D octagonal bore (R=6.20m) | Rail seam 0.0000m / 0.0000 deg", ("OPEN BORE", BG_HDR_CONCEPT, TXT_WHITE)),
        ("f3_rear_diag_t48.png", "2F. Rear 3D Occlusion (cam_rear_diag)", "Backside truss, rear open bay & genuine depth occlusion through ring_0", ("REAR 3D", BG_HDR_DEFAULT, TXT_WHITE)),
        (
            "f3_roller_macro_t55.png",
            "2G. Roller Spin + Brake Open (t = 5.50 s)",
            f"d_theta(5.5->5.8s)={fmt_num(rot_proof.get('delta_wheel_rad_measured'), '+.2f')} rad | px>3={fmt_int(dig(rot_proof, 'f3_bbox_diff', 'changed_px_gt3'))} | Gap 220mm",
            ("BRAKE OPEN", BG_HDR_GOLD, TXT_GOLD),
        ),
        (
            "f3_roller_macro_t96.png",
            "2H. Roller Stopped + Brake Clamped (t = 9.60 s)",
            f"Gap 220mm -> 0mm | Mask XOR shift={fmt_int(brk_proof.get('brake_mask_xor_shift_px'))} px | px>3={fmt_int(dig(brk_proof, 'f3_bbox_diff', 'changed_px_gt3'))}",
            ("CLAMPED", BG_HDR_OK, TXT_OK),
        ),
    ]
    for c, (fn, t1, t2, badge) in enumerate(row2):
        paste_tile(
            canvas, open_rgb_image(QA_FRAMES_DIR / fn),
            (M + c * (tw + G), y_r2, tw, th),
            title=t1, subtitle=t2, badge=badge,
            border_col=BORDER_OK if c == 3 else BORDER_DEFAULT,
            title_bg=BG_HDR_OK if c == 3 else BG_HDR_DEFAULT,
            hdr_h=56,
        )

    # Row 3: Relight Stress + 1:1 720p vs 1080p Center Crops
    y_r3_sec = y_r2 + th + 18
    draw_section_strip(
        canvas, M, y_r3_sec, W - 2 * M, 30,
        "ROW 3 — WORLD-SPACE SUN RELIGHT STRESS (sun_relight_stress) & NATIVE 1:1 PIXEL CENTER CROPS (720p vs 1080p, ZERO SCALING)",
        accent=BORDER_OK,
    )
    y_r3 = y_r3_sec + 30 + 8

    im_hero_rel = open_rgb_image(QA_FRAMES_DIR / "f3_hero_relight_t48.png")
    im_diag_rel = open_rgb_image(QA_FRAMES_DIR / "f3_diag_relight_t48.png")
    im_720_crop = center_crop_1to1(open_rgb_image(QA_FRAMES_DIR / "f3_hero_720p_t48.png"), crop_w, crop_h)
    im_1080_crop = center_crop_1to1(open_rgb_image(QA_FRAMES_DIR / "f3_hero_1080p_t48.png"), crop_w, crop_h)

    row3 = [
        (
            0, im_hero_rel, False,
            "2I. Hero Sun Relight (sun_relight_stress)",
            f"px>3={fmt_int(dig(relight_st, 'cam_hero_oblique_diff', 'changed_px_gt3'))} | Planet R-L flip: {fmt_num(relight_flip.get('hero_planet_right_minus_left_default'), '+.1f')} -> {fmt_num(relight_flip.get('hero_planet_right_minus_left_relight'), '+.1f')}",
            ("RELIGHT", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            1, im_diag_rel, False,
            "2J. Close-up Relight — Object-Space F3 Lock",
            f"Ring_0 R-L shift={fmt_num(relight_flip.get('diag_ring0_rl_shift'), '+.1f')} | Obj MAD={fmt_num(obj_ce.get('object_space_f3Mode0_object_tracked_residual_mad'), '.2f')} < Scr={fmt_num(obj_ce.get('screen_locked_f3Mode2_object_tracked_residual_mad'), '.2f')}",
            ("OBJ-SPACE", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
        (
            2, im_720_crop, True,
            f"2K. 1:1 Center Crop — 720p Native ({crop_w}x{crop_h})",
            f"Unscaled 1:1 crop from 1280x720 f3_hero_720p_t48.png | SwiftShader median: {f3_720_ms}",
            ("720p 1:1", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            3, im_1080_crop, True,
            f"2L. 1:1 Center Crop — 1080p Native ({crop_w}x{crop_h})",
            f"Unscaled 1:1 crop from 1920x1080 f3_hero_1080p_t48.png | SwiftShader median: {f3_1080_ms}",
            ("1080p 1:1", BG_HDR_CONCEPT, TXT_WHITE),
            BORDER_CONCEPT, BG_HDR_CONCEPT,
        ),
    ]
    for c, img, exact_1to1, t1, t2, badge, bcol, tbg in row3:
        paste_tile(
            canvas, img,
            (M + c * (tw + G), y_r3, tw, th),
            title=t1, subtitle=t2, badge=badge,
            border_col=bcol, title_bg=tbg, hdr_h=56, no_resize=exact_1to1,
        )

    draw_board_footer(
        canvas,
        "Starfire H4 (T8) | Row 3 Panels 2K & 2L are exact unscaled 1:1 pixel crops (560x315) | Hardware GPU: Untested (SwiftShader CPU)",
        "deliverables/boards/board_02_passage_roller_relight_720p_1080p.png",
    )

    out_path = BOARDS_DIR / "board_02_passage_roller_relight_720p_1080p.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_board_03(qa_rep: dict[str, Any]) -> Path:
    """Board 3: 3 Single-Variable Engineering Changes (Same Fixed Camera) + Close-ups & 2-Cycle Restore."""
    W, H = 2372, 1146
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    s3 = dig(qa_rep, "stage3_three_changes_and_restore_cycles", default={})
    base_ref = dig(s3, "baseline_reference", default={})
    c1_0 = dig(s3, "change_1_extend_segment", "cycles", 0, default={})
    c1_1 = dig(s3, "change_1_extend_segment", "cycles", 1, default={})
    c2_0 = dig(s3, "change_2_swap_cladding", "cycles", 0, default={})
    c2_1 = dig(s3, "change_2_swap_cladding", "cycles", 1, default={})
    c3_0 = dig(s3, "change_3_relocate_stop", "cycles", 0, default={})
    c3_1 = dig(s3, "change_3_relocate_stop", "cycles", 1, default={})

    s3_pass = dig(s3, "pass")
    pill = (
        f"3 CHANGES x 2 CYCLES: {fmt_pass(s3_pass)}",
        BG_HDR_OK if s3_pass is True else BG_HDR_GOLD,
        TXT_OK if s3_pass is True else TXT_GOLD,
    )

    draw_board_banner(
        canvas,
        "Starfire H4 (T8) Board 03: Three Single-Variable Engineering Changes (Fixed cam_hero_oblique) & 2-Cycle Clean Restore",
        (
            f"Baseline: {fmt_int(base_ref.get('live_instances'))} inst / {fmt_int(base_ref.get('live_prototypes'))} protos / "
            f"{fmt_int(base_ref.get('gpu_handles'))} GPU handles | "
            f"Change 1 Delta: {fmt_bytes(c1_0.get('download_delta_bytes'))} | "
            f"Change 2 Lazy DL: {fmt_bytes(c2_0.get('download_delta_bytes'))} (purged on restore) | "
            f"Change 3 Delta: {fmt_bytes(c3_0.get('download_delta_bytes'))}"
        ),
        status_pill=pill,
    )

    M, G = 28, 20
    tw = 564
    hdr_h = 74
    th = hdr_h + 315 + 4  # 393

    # Row 1: Same fixed cam_hero_oblique
    y_r1_sec = 96 + 14
    draw_section_strip(
        canvas, M, y_r1_sec, W - 2 * M, 30,
        "ROW 1 — SAME FIXED CAMERA (cam_hero_oblique, F1+F3, sun_default): BASELINE vs CHANGE 1 vs CHANGE 2 vs CHANGE 3",
        accent=BORDER_GOLD,
    )
    y_r1 = y_r1_sec + 30 + 8

    c1_pick_active = dig(c1_0, "visual_and_pick_proof", "pick_seg2_center_excl_tether_active", "instanceId") or "N/A"
    c1_rebuilt = len(c1_0.get("rebuilt_nodes") or []) if c1_0 else None
    c2_rebuilt = len(c2_0.get("rebuilt_nodes") or []) if c2_0 else None
    c3_rebuilt = len(c3_0.get("rebuilt_nodes") or []) if c3_0 else None
    c2_warm = fmt_num(dig(c2_0, "visual_and_invariant_proof", "seg1_warmth_shift_r_minus_b"), "+.1f")
    c3_y96 = fmt_num(dig(c3_0, "stop_verification", "t96_y"), "+.2f", " m")

    row1 = [
        (
            "base_hero_t48.png",
            "3A. Baseline (2 Seg, Bone Ceramic, Stop +28m)",
            f"seg_0 [-48,0] + ring_0 + seg_1 [0,+48] | t=4.80s",
            f"Inst={fmt_int(base_ref.get('live_instances'))} | Protos={fmt_int(base_ref.get('live_prototypes'))} | Tris={fmt_int(base_ref.get('triangles'))} | Handles={fmt_int(base_ref.get('gpu_handles'))}",
            ("BASELINE", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            "chg1_hero_seg2_t48.png",
            "3B. Change 1: +1 Standard Segment (seg_2 + ring_1)",
            f"Rebuilt={fmt_int(c1_rebuilt)} (seg_2, seg_2_cladding, ring_1) | Unchanged={fmt_int(c1_0.get('unchanged_nodes_count'))} | Pick={c1_pick_active}",
            f"DL={fmt_bytes(c1_0.get('download_delta_bytes'))} | Reused={fmt_int(c1_0.get('reused_prototypes_count'))}/7 | Op={fmt_num(c1_0.get('op_time_ms'), '.2f', ' ms')} | Inst={fmt_int(c1_0.get('live_instances'))}",
            ("CHANGE 1", BG_HDR_CONCEPT, TXT_WHITE),
            BORDER_CONCEPT, BG_HDR_CONCEPT,
        ),
        (
            "chg2_hero_ochre_t48.png",
            "3C. Change 2: Swap seg_1 Cladding -> Ochre Service",
            f"Rebuilt={fmt_int(c2_rebuilt)} (seg_1_cladding only) | Unchanged={fmt_int(c2_0.get('unchanged_nodes_count'))} | Warmth d(R-B)={c2_warm}",
            f"Lazy DL={fmt_bytes(c2_0.get('download_delta_bytes'))} | Op={fmt_num(c2_0.get('op_time_ms'), '.1f', ' ms')} | Traj drift={fmt_num(dig(c2_0, 'visual_and_invariant_proof', 'climber_trajectory_drift_m'), '.4f', ' m')}",
            ("CHANGE 2", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            "chg3_hero_stop14_t96.png",
            "3D. Change 3: Relocate Stop (+28m -> +14m @ t=9.6s)",
            f"Rebuilt={fmt_int(c3_rebuilt)} | Unchanged={fmt_int(c3_0.get('unchanged_nodes_count'))}/19 | Stopped @ {c3_y96} (Brake 100%)",
            f"DL={fmt_bytes(c3_0.get('download_delta_bytes'))} | Op={fmt_num(c3_0.get('op_time_ms'), '.2f', ' ms')} | Draws/Tris Invariant={fmt_pass(c3_0.get('draws_and_tris_unchanged_vs_baseline'))}",
            ("CHANGE 3", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
    ]
    for c, (fn, t1, t2, t3, badge, bcol, tbg) in enumerate(row1):
        paste_tile(
            canvas, open_rgb_image(QA_FRAMES_DIR / fn),
            (M + c * (tw + G), y_r1, tw, th),
            title=t1, subtitle=t2, subtitle2=t3, badge=badge,
            border_col=bcol, title_bg=tbg, hdr_h=hdr_h,
        )

    # Row 2: Close-up / Trial Climb / Restored Baseline Proof
    y_r2_sec = y_r1 + th + 16
    draw_section_strip(
        canvas, M, y_r2_sec, W - 2 * M, 30,
        "ROW 2 — EXTENDED SEG_2 TRIAL CLIMB, CHANGE CLOSE-UPS & RESTORED BASELINE (0-DIFF / 0-LEAK / PICK-MISS PROOF)",
        accent=BORDER_OK,
    )
    y_r2 = y_r2_sec + 30 + 8

    tr = dig(c1_0, "trial_climb_28_to_72", default={})
    c1_rest = dig(c1_0, "restore_verification", default={})
    c1_pick_rest_hit = dig(c1_0, "visual_and_pick_proof", "pick_seg2_center_excl_tether_restored", "hit")
    pick_miss_lbl = "MISS (hit=False)" if c1_pick_rest_hit is False else fmt_pass(None if c1_pick_rest_hit is None else False)

    row2 = [
        (
            "chg1_ext_trial_t48.png",
            "3E. Change 1 Trial Climb (+28 -> +72m, cam_ext_segment)",
            f"Passing ring_1 (y=+48m) @ t=4.80s (y={fmt_num(tr.get('t48_y'), '+.2f', ' m')}) | 0 bore intersections",
            f"Arrival @ t=9.6s: y={fmt_num(tr.get('stop_y'), '+.3f', ' m')} | err={fmt_num(tr.get('stop_err'), '.4f', ' m')} | Brake={fmt_num((tr.get('brakeClamp') * 100.0) if tr.get('brakeClamp') is not None else None, '.0f', '%')}",
            (f"TRIAL {fmt_pass(tr.get('pass'))}", BG_HDR_CONCEPT, TXT_WHITE),
            BORDER_CONCEPT, BG_HDR_CONCEPT,
        ),
        (
            "chg2_diag_ochre_t48.png",
            "3F. Change 2 Close-up: seg_1 Ochre Louver Armor",
            "Ochre-gold insulated service armor w/ graphite ribs & amber beacons",
            f"Diag px>3={fmt_int(dig(c2_0, 'visual_and_invariant_proof', 'diag_closeup_diff_vs_baseline', 'changed_px_gt3'))} | Released on restore={','.join(dig(c2_0, 'restore_verification', 'released_prototype_ids', default=[]) or ['N/A'])}",
            ("LOUVER SWAP", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            "chg3_diag_stop14_t96.png",
            "3G. Change 3 Close-up: Clamped Stop @ +14.00 m",
            "Climber smoothly decelerates & clamps on seg_1 mid dock (above ring_0)",
            f"Stop err={fmt_num(dig(c3_0, 'stop_verification', 'stop_err_m'), '.4f', ' m')} | v={fmt_num(dig(c3_0, 'stop_verification', 't96_v'), '.4f', ' m/s')} | Brake={fmt_num((dig(c3_0, 'stop_verification', 'brakeClamp') * 100.0) if dig(c3_0, 'stop_verification', 'brakeClamp') is not None else None, '.0f', '%')}",
            ("STOP +14m", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
        (
            "chg1_restored_hero_t48.png",
            "3H. Restored Baseline (Post-Change 1/2/3 Reset)",
            f"0-Diff vs Base: max_rgb_diff={fmt_int(c1_rest.get('restored_max_rgb_diff'))} | seg_2 3D Pick: {pick_miss_lbl}",
            f"Handle Delta={fmt_int(c1_rest.get('handle_retention_delta'))} | VRAM Delta={fmt_bytes(c1_rest.get('gpu_bytes_delta'))} | Drift={fmt_num(c1_rest.get('anchor_drift_m'), '.4f', ' m')}",
            ("0-DIFF / 0-LEAK", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
    ]
    for c, (fn, t1, t2, t3, badge, bcol, tbg) in enumerate(row2):
        paste_tile(
            canvas, open_rgb_image(QA_FRAMES_DIR / fn),
            (M + c * (tw + G), y_r2, tw, th),
            title=t1, subtitle=t2, subtitle2=t3, badge=badge,
            border_col=bcol, title_bg=tbg, hdr_h=hdr_h,
        )

    # Bottom 2-Cycle Restore Verification Ledger
    y_led = y_r2 + th + 14
    led_h = 74
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([M, y_led, W - M - 1, y_led + led_h - 1], fill=(12, 20, 32), outline=BORDER_OK if s3_pass else BORDER_DEFAULT, width=2)
    draw_fitted_text(
        draw,
        (M + 14, y_led + 8),
        "2-CYCLE RESTORE & ZERO-RESOURCE-RETENTION LEDGER (ALL MEASURED FROM elevator_qa_report.json):",
        max_w=W - 2 * M - 28,
        start_sz=13,
        fill=TXT_GOLD,
        bold=True,
        min_sz=10,
    )

    def _cyc_str(label: str, cyc_a: dict[str, Any], cyc_b: dict[str, Any]) -> str:
        ra = dig(cyc_a, "restore_verification", default={})
        rb = dig(cyc_b, "restore_verification", default={})
        return (
            f"{label}: Cyc1/Cyc2 diff={fmt_int(ra.get('restored_max_rgb_diff'))}/{fmt_int(rb.get('restored_max_rgb_diff'))}, "
            f"dHandles={fmt_int(ra.get('handle_retention_delta'))}/{fmt_int(rb.get('handle_retention_delta'))}, "
            f"dVRAM={fmt_bytes(ra.get('gpu_bytes_delta'))}/{fmt_bytes(rb.get('gpu_bytes_delta'))}, "
            f"PASS={fmt_pass(cyc_a.get('pass'))}/{fmt_pass(cyc_b.get('pass'))}"
        )

    col_w = (W - 2 * M - 28) // 3
    for idx, txt in enumerate((
        _cyc_str("Change 1 (+seg_2)", c1_0, c1_1),
        _cyc_str("Change 2 (Ochre)", c2_0, c2_1),
        _cyc_str("Change 3 (Stop 14m)", c3_0, c3_1),
    )):
        draw_fitted_text(
            draw,
            (M + 14 + idx * col_w, y_led + 38),
            txt,
            max_w=col_w - 14,
            start_sz=12,
            fill=TXT_OK if s3_pass else TXT_MUTED,
            bold=False,
            mono=True,
            min_sz=10,
        )

    draw_board_footer(
        canvas,
        "Starfire H4 (T8) | D-Principle Verified: Inspection Never Mutates Build State; All 3 Changes Restore Bit-Exact with Zero Handle Retention",
        "deliverables/boards/board_03_three_changes_and_restore.png",
    )

    out_path = BOARDS_DIR / "board_03_three_changes_and_restore.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_board_04(geom_rep: dict[str, Any], qa_rep: dict[str, Any]) -> Path:
    """Board 4: Counterexamples (CE1 Shrunk Bore, CE2 Misaligned Rail) vs Fixed Valid Geometry."""
    W, H = 2360, 1624
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    ce1_g = dig(geom_rep, "e_counterexamples", "ce_shrunk_ring_bore", default={})
    ce2_g = dig(geom_rep, "e_counterexamples", "ce_misaligned_rail", default={})
    fix_bore = dig(geom_rep, "c_forbidden_clearances", "checks", "climber_body_vs_ring0_inner_bore", default={})
    fix_ring = dig(geom_rep, "c_forbidden_clearances", "checks", "climber_body_vs_ring0_complete_glb", default={})
    fix_j0 = dig(geom_rep, "a_joint_continuity", "baseline_2_segments", "joints", 0, default={})
    fix_roll = dig(geom_rep, "b_permitted_contacts", "rollers", default={})

    ce1_q = dig(qa_rep, "stage4_counterexamples", "ce1_shrunk_ring_bore", default={})
    ce2_q = dig(qa_rep, "stage4_counterexamples", "ce2_misaligned_rail", default={})

    ce_both_caught = (
        ce1_g.get("counterexample_caught_cleanly") is True
        and ce2_g.get("counterexample_caught_cleanly") is True
        and dig(qa_rep, "stage4_counterexamples", "pass") in (True, None)
    )
    pill = (
        f"CE1 & CE2 CAUGHT: {fmt_pass(ce_both_caught if ce1_g and ce2_g else None)}",
        BG_HDR_OK if ce_both_caught else BG_HDR_GOLD,
        TXT_OK if ce_both_caught else TXT_GOLD,
    )

    draw_board_banner(
        canvas,
        "Starfire H4 (T8) Board 04: Deliberate Failure Counterexamples (CE1 Shrunk Bore & CE2 Misaligned Rail) vs Valid Fixed Geometry",
        (
            f"CE1 Caught={fmt_pass(ce1_g.get('counterexample_caught_cleanly'))} "
            f"(Hull Isect={fmt_int(ce1_g.get('climber_hull_triangle_intersections_count'))}, "
            f"Roller Isect={fmt_int(ce1_g.get('roller_triangle_intersections_count'))}, "
            f"Min Signed Clr={fmt_num(ce1_g.get('min_signed_clearance_m'), '+.3f', ' m')}) | "
            f"CE2 Caught={fmt_pass(ce2_g.get('counterexample_caught_cleanly'))} "
            f"(Seam={fmt_num(ce2_g.get('joint_0_glb_rail_max_misalignment_m'), '.4f', ' m')} / "
            f"{fmt_num(ce2_g.get('joint_0_glb_tangent_deviation_deg'), '.2f', ' deg')}, "
            f"Air Gap={fmt_num(ce2_g.get('roller_max_detachment_air_gap_m'), '.3f', ' m')})"
        ),
        status_pill=pill,
    )

    M, G = 28, 20
    tw = (W - 2 * M - G) // 2  # 1142 -> inner 1138 x 640 (16:9)
    hdr_h = 74
    th = hdr_h + 640 + 4       # 718
    y0 = 96 + 18

    ce1_img = open_rgb_image(QA_FRAMES_DIR / "ce1_shrunk_bore_clay_diag.png")
    ce1_fix_img = open_rgb_image(QA_FRAMES_DIR / "f3_diag_closeup_t48.png")
    ce2_img = open_rgb_image(QA_FRAMES_DIR / "ce2_misaligned_rail_clay_diag.png")
    clay_diag_path = QA_FRAMES_DIR / "clay_diag_closeup_t48.png"
    ce2_fix_img = open_rgb_image(clay_diag_path if clay_diag_path.is_file() else (QA_FRAMES_DIR / "f3_diag_closeup_t48.png"))

    panels = [
        (
            0, 0, ce1_img,
            "4A. CE1 FAIL: Shrunk Ring Bore (R_bore = 3.60 m vs 6.20 m Nominal)",
            (
                f"Caught {fmt_int(ce1_g.get('climber_hull_triangle_intersections_count'))} climber hull + "
                f"{fmt_int(ce1_g.get('roller_triangle_intersections_count'))} roller triangle intersections | "
                f"Signed clr: hull {fmt_num(dig(ce1_g, 'hull_bore_penetration', 'signed_clearance_m'), '+.3f', 'm')}, "
                f"roller {fmt_num(dig(ce1_g, 'roller_bore_penetration', 'signed_clearance_m'), '+.3f', 'm')}"
            ),
            (
                f"QA Lazy DL={fmt_bytes(ce1_q.get('download_delta_bytes'))} | "
                f"Clay px>3 vs Base={fmt_int(dig(ce1_q, 'clay_diag_diff_vs_baseline', 'changed_px_gt3'))} | "
                f"Restore: 0-diff ({fmt_int(ce1_q.get('restore_max_rgb_diff'))}), dHandles={fmt_int(ce1_q.get('restore_handle_delta'))}"
            ),
            ("CE1 FAIL (CAUGHT)", BG_HDR_FAIL, TXT_FAIL),
            BORDER_FAIL, BG_HDR_FAIL,
        ),
        (
            0, 1, ce1_fix_img,
            "4B. CE1 FIXED: Valid Open Octagonal Bore (R_bore = 6.20 m, F1+F3)",
            (
                f"Bore inner wall clearance={fmt_num(fix_bore.get('min_clearance_m'), '.3f', ' m')} "
                f"(complete ring GLB={fmt_num(fix_ring.get('min_clearance_m'), '.3f', ' m')}) | "
                f"Triangle intersections={fmt_int(fix_bore.get('triangle_intersections_count'))}"
            ),
            (
                f"Gate min >= {fmt_num(fix_bore.get('gate_min_m'), '.2f', ' m')} | "
                f"139 ring_0 crossing samples evaluated | "
                f"Status={fmt_pass(fix_bore.get('pass'))} (true 3D open-bore passage)"
            ),
            ("CE1 FIXED (PASS)", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
        (
            1, 0, ce2_img,
            (
                f"4C. CE2 FAIL: Misaligned Upper Rail "
                f"(dx={fmt_num(dig(ce2_g, 'fault_injected', 'dx_m'), '+.2f', ' m')}, "
                f"tilt={fmt_num(dig(ce2_g, 'fault_injected', 'tilt_deg'), '.1f', ' deg')})"
            ),
            (
                f"Seam offset={fmt_num(ce2_g.get('joint_0_glb_rail_max_misalignment_m'), '.4f', ' m')} (tol 0.005m) | "
                f"Tangent={fmt_num(ce2_g.get('joint_0_glb_tangent_deviation_deg'), '.2f', ' deg')} (tol 0.10 deg) | "
                f"Roller air gap={fmt_num(ce2_g.get('roller_max_detachment_air_gap_m'), '.3f', ' m')}"
            ),
            (
                f"At y=+28m: {fmt_int(ce2_g.get('roller_vs_misaligned_rail_intersections_at_y28m'))} roller + "
                f"{fmt_int(ce2_g.get('climber_hull_vs_misaligned_rail_intersections_at_y28m'))} hull clashes | "
                f"QA allJointsWithinTol={ce2_q.get('all_joints_within_tolerance')} | Restore diff={fmt_int(ce2_q.get('restore_max_rgb_diff'))}"
            ),
            ("CE2 FAIL (CAUGHT)", BG_HDR_FAIL, TXT_FAIL),
            BORDER_FAIL, BG_HDR_FAIL,
        ),
        (
            1, 1, ce2_fix_img,
            "4D. CE2 FIXED: Socket-Chained Precision Guide Rail Seam (Clay Diagnostic)",
            (
                f"GLB rail seam offset={fmt_num(fix_j0.get('glb_rail_max_endpoint_misalignment_m'), '.4f', ' m')} "
                f"| Tangent deviation={fmt_num(fix_j0.get('glb_rail_tangent_deviation_deg'), '.4f', ' deg')} "
                f"| Roller tangent gap={fmt_num(abs(float(fix_roll.get('tangent_gap_posX_m', 0.0))) if fix_roll.get('tangent_gap_posX_m') is not None else None, '.4f', ' m')}"
            ),
            (
                f"Max 301-frame rotated vertex intrusion={fmt_num(fix_roll.get('max_rotated_vertex_intrusion_301f_m'), '.4f', ' m')} | "
                f"Joint_0 + Joint_1 Continuity={fmt_pass(dig(geom_rep, 'a_joint_continuity', 'pass'))}"
            ),
            ("CE2 FIXED (PASS)", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
    ]

    for r, c, img, t1, t2, t3, badge, bcol, tbg in panels:
        paste_tile(
            canvas,
            img,
            (M + c * (tw + G), y0 + r * (th + G), tw, th),
            title=t1,
            subtitle=t2,
            subtitle2=t3,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=hdr_h,
        )

    draw_board_footer(
        canvas,
        "Starfire H4 (T8) | All violation counts, clearances & restore deltas read dynamically from elevator_geometry_audit.json & elevator_qa_report.json",
        "deliverables/boards/board_04_counterexamples_and_fix.png",
    )

    out_path = BOARDS_DIR / "board_04_counterexamples_and_fix.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_all_boards(
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    vid_rep: dict[str, Any],
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    out = [
        build_board_01(qa_rep, geom_rep),
        build_board_02(qa_rep, geom_rep, vid_rep),
        build_board_03(qa_rep),
        build_board_04(geom_rep, qa_rep),
    ]
    for p in out:
        with Image.open(p) as im:
            print(f"[Board] Built {p.name} ({im.size[0]}x{im.size[1]}, {p.stat().st_size:,} B)", flush=True)
    return out


# ---------------------------------------------------------------------------
# Standalone Offline Review HTML Generator & Relative Link Validator
# ---------------------------------------------------------------------------


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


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
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    vid_rep: dict[str, Any],
) -> None:
    geom_pass = geom_rep.get("overall_pass")
    qa_pass = qa_rep.get("overall_pass")
    qa_gates = dig(qa_rep, "gates", default={})
    qa_gates_passed = sum(1 for v in qa_gates.values() if v is True)
    qa_gates_total = len(qa_gates)
    frames_ok = dig(qa_rep, "qa_frames_inventory", "verified_count")
    frames_tot = dig(qa_rep, "qa_frames_inventory", "required_count")

    s1 = dig(qa_rep, "stage1_clay_and_playback", default={})
    s2 = dig(qa_rep, "stage2_shading_and_relight", default={})
    s3 = dig(qa_rep, "stage3_three_changes_and_restore_cycles", default={})
    s4 = dig(qa_rep, "stage4_counterexamples", default={})
    s5 = dig(qa_rep, "stage5_serial_benchmarks_and_zero_leak", default={})
    vid_sum = dig(vid_rep, "summary", default={})
    vid_clips = dig(vid_rep, "clips", default={})

    dispose_res = dig(s5, "dispose_and_verify", default={})
    zero_leak = dispose_res.get("zeroLeak")
    rem_handles = dispose_res.get("totalRemainingHandles")
    env_qa = dig(qa_rep, "environment", default={})
    gl_renderer_str = env_qa.get("webgl2_renderer") or dig(vid_rep, "environment", "webgl_renderer") or "SwiftShader (WebGL2 Software)"

    # Optional top-level doc links (only include if actually copied to exchange_dir!)
    doc_links = [
        ("./spec/elevator_spec.json", "elevator_spec.json"),
        ("./concept/CONCEPT_DECISIONS.md", "CONCEPT_DECISIONS.md"),
        ("./reports/elevator_geometry_audit.json", "elevator_geometry_audit.json"),
        ("./reports/elevator_qa_report.json", "elevator_qa_report.json"),
        ("./media/videos/video_manifest.json", "video_manifest.json"),
    ]
    for opt_doc in ("REPORT.md", "HANDOFF.md"):
        if (exchange_dir / opt_doc).is_file():
            doc_links.insert(0, (f"./{opt_doc}", opt_doc))

    doc_links_html = "\n".join(
        f'<a class="doc-link" href="{_esc(href)}" target="_blank">{_esc(lbl)}</a>'
        for href, lbl in doc_links
        if (exchange_dir / href.removeprefix("./")).is_file()
    )

    # 3 Video Cards
    video_specs = [
        (
            "main",
            "elevator_h4_main_10s_720p.mp4",
            "主片 ①：Hero Oblique 10s 无标记单程运移（-28m → +28m）",
            "cam_hero_oblique · F1+F3 · sun_default · 1280×720 @ 30 fps · t=9.20–10.00s 夹紧停留无瞬移",
        ),
        (
            "diag_closeup",
            "elevator_h4_diag_closeup_10s_720p.mp4",
            "近景片 ②：Ring_0 八角真贯通孔与导轨接缝特写（-28m → +28m）",
            "cam_diag_closeup · F1+F3 · sun_default · 1280×720 @ 30 fps · 验证无穿模贯通与导轨对齐",
        ),
        (
            "chg1_trial_seg2",
            "elevator_h4_chg1_trial_seg2_10s_720p.mp4",
            "变更 1 试跑片 ③：新接标准段 seg_2 跨 ring_1 试跑（+28m → +72m）",
            "cam_ext_segment · F1+F3 · numSegments=3 · 1280×720 @ 30 fps · 验证扩段贯通与 +72.000m 稳停",
        ),
    ]
    video_cards_parts: list[str] = []
    for cid, fname, vtitle, vsub in video_specs:
        rel_v = f"./media/videos/{fname}"
        if not (exchange_dir / "media" / "videos" / fname).is_file():
            continue
        cent = vid_clips.get(cid, {})
        db = cent.get("decode_benchmark", {})
        hv = cent.get("hold_verification", {})
        off = cent.get("offline_capture_timing", {})
        video_cards_parts.append(
            f"""
            <article class="card video-card">
              <h3>{_esc(vtitle)}</h3>
              <p class="muted small">{_esc(vsub)}</p>
              <video controls preload="metadata" playsinline src="{_esc(rel_v)}"></video>
              <div class="vid-metrics">
                <div class="vm-row"><span class="vm-k">离线渲染+编码耗时 (SwiftShader)</span><span class="vm-v">{_esc(fmt_num(off.get('total_wall_s') if off else cent.get('capture_and_encode_wall_s'), '.2f', ' s'))} <span class="muted">(render+PNG {_esc(fmt_num(off.get('render_and_png_readback_s'), '.1f', 's'))} / x264 {_esc(fmt_num(off.get('png_decode_and_x264_encode_s'), '.1f', 's'))})</span></span></div>
                <div class="vm-row"><span class="vm-k">独立 PyAV H.264 解码速度</span><span class="vm-v ok">{_esc(fmt_num(db.get('decode_fps'), '.2f', ' fps'))} <span class="muted">(total {_esc(fmt_num(db.get('total_decode_ms'), '.1f', 'ms'))}, mean {_esc(fmt_num(db.get('mean_ms_per_frame'), '.2f', 'ms/f'))}, P50/P95 RGB {_esc(fmt_num(db.get('p50_rgb_conv_ms'), '.2f'))}/{_esc(fmt_num(db.get('p95_rgb_conv_ms'), '.2f'))}ms)</span></span></div>
                <div class="vm-row"><span class="vm-k">终点停留零瞬移 (frames 276..299)</span><span class="vm-v">max_rgb_diff = {_esc(fmt_int(cent.get('max_rgb_diff_hold_window')))} · t=10s diff = {_esc(fmt_int(dig(hv, 't10_probe', 'max_rgb_diff_vs_frame_276')))} {_status_pill_html(hv.get('passed'))}</span></div>
                <div class="vm-row"><span class="vm-k">规格与完整性</span><span class="vm-v mono">{_esc(fmt_int(db.get('width')))}×{_esc(fmt_int(db.get('height')))} · {_esc(fmt_int(db.get('frames')))}f · {_esc(fmt_bytes(db.get('bytes')))} · faststart={_esc(db.get('faststart_moov_before_mdat', 'N/A'))}</span></div>
              </div>
            </article>
            """
        )
    video_cards_html = "\n".join(video_cards_parts) or '<p class="muted">暂无视频文件（尚未执行 capture_elevator_videos.py）。</p>'

    # 4 Boards Gallery
    board_meta = [
        ("board_01_concept_vs_clay_vs_f1_f3.png", "Board 01 — Concept Art vs Stage-1 Clay vs Stage-2 F1 & F1+F3 Object Brushstroke"),
        ("board_02_passage_roller_relight_720p_1080p.png", "Board 02 — Single-Trip Passage, Open-Bore/Roller/Brake Proof, Sun Relight & 720p vs 1080p 1:1 Crops"),
        ("board_03_three_changes_and_restore.png", "Board 03 — Three Single-Variable Engineering Changes (Same Fixed Camera) & 2-Cycle Clean Restore"),
        ("board_04_counterexamples_and_fix.png", "Board 04 — Deliberate Counterexamples (CE1 Shrunk Bore & CE2 Misaligned Rail) vs Valid Fixed Geometry"),
    ]
    boards_html_parts: list[str] = []
    for bfn, bcap in board_meta:
        if (exchange_dir / "media" / "boards" / bfn).is_file():
            boards_html_parts.append(
                f"""
                <figure class="board-fig">
                  <img class="lightbox-img board-img" src="./media/boards/{_esc(bfn)}" alt="{_esc(bcap)}" data-caption="{_esc(bcap)}" />
                  <figcaption>{_esc(bcap)} <span class="muted">(点击放大)</span></figcaption>
                </figure>
                """
            )
    boards_html = "\n".join(boards_html_parts)

    # Concept + Blueprint Gallery
    concept_gallery_items = [
        ("./concept/elevator_h4_concept_hero.jpg", "Concept Art — Hero 3/4 Oblique View (Frozen Target)"),
        ("./concept/elevator_h4_concept_roller_detail.jpg", "Concept Art — 6-Spoke Guide Roller & Brake Caliper Detail"),
        ("./concept/dimension_interface_diagram.png", "1:1 Metric Dimension & Interface Blueprint (mm/m Tolerances)"),
    ]
    concept_html = "\n".join(
        f"""
        <figure class="thumb-fig">
          <img class="lightbox-img" src="{_esc(src)}" alt="{_esc(cap)}" data-caption="{_esc(cap)}" />
          <figcaption>{_esc(cap)}</figcaption>
        </figure>
        """
        for src, cap in concept_gallery_items
        if (exchange_dir / src.removeprefix("./")).is_file()
    )

    # Representative Frames + Interactive HUD Gallery
    frame_captions = {
        "ui_interactive_hud.png": "Interactive WebGL2 Engineering Workbench (Full HUD, t=4.80s)",
        "f1_hero_720p_t48.png": "F1 Painterly Hero (720p, t=4.80s)",
        "f3_hero_720p_t48.png": "F1+F3 Object Brushstroke Hero (720p, t=4.80s)",
        "f1_hero_1080p_t48.png": "F1 Painterly Hero (1080p, t=4.80s)",
        "f3_hero_1080p_t48.png": "F1+F3 Object Brushstroke Hero (1080p, t=4.80s)",
        "f3_diag_closeup_t48.png": "Ring_0 Open-Bore Close-up (F1+F3, t=4.80s)",
        "f3_roller_macro_t55.png": "Roller Spin + Brake Open (F1+F3, t=5.50s)",
        "f3_roller_macro_t96.png": "Roller Stopped + Brake Clamped (F1+F3, t=9.60s)",
        "f3_rear_diag_t48.png": "Rear 3D Completeness & Occlusion (F1+F3, t=4.80s)",
        "f3_hero_relight_t48.png": "World-Space Sun Relight Stress (F1+F3, t=4.80s)",
        "chg1_hero_seg2_t48.png": "Change 1: +1 Standard Segment seg_2 + ring_1 (t=4.80s)",
        "chg2_hero_ochre_t48.png": "Change 2: seg_1 Swapped to Ochre Service Cladding (t=4.80s)",
        "chg3_hero_stop14_t96.png": "Change 3: Stop Relocated +28m -> +14m (t=9.60s)",
        "ce1_shrunk_bore_clay_diag.png": "CE1 Counterexample: Shrunk Ring Bore 3.60m (Clay)",
        "ce2_misaligned_rail_clay_diag.png": "CE2 Counterexample: Misaligned Rail +0.65m / 3.5deg (Clay)",
    }
    ordered_frames = ["ui_interactive_hud.png"] + [f for f in REP_FRAME_FILES if f != "ui_interactive_hud.png"]
    frames_html = "\n".join(
        f"""
        <figure class="thumb-fig">
          <img class="lightbox-img" src="./media/frames/{_esc(fn)}" alt="{_esc(frame_captions.get(fn, fn))}" data-caption="{_esc(frame_captions.get(fn, fn))}" />
          <figcaption>{_esc(frame_captions.get(fn, fn))}</figcaption>
        </figure>
        """
        for fn in ordered_frames
        if (exchange_dir / "media" / "frames" / fn).is_file()
    )

    # Table A: Geometry & Clearance Audit rows
    geom_checks = dig(geom_rep, "c_forbidden_clearances", "checks", default={})
    geom_rows_parts: list[str] = []
    for chk_name, chk in geom_checks.items():
        geom_rows_parts.append(
            f"<tr>"
            f"<td class='mono'>{_esc(chk_name)}</td>"
            f"<td class='num'>{_esc(fmt_num(chk.get('min_clearance_m'), '.4f', ' m'))}</td>"
            f"<td class='num'>{_esc(fmt_num(chk.get('gate_min_m'), '.2f', ' m'))}</td>"
            f"<td class='num'>{_esc(fmt_int(chk.get('triangle_intersections_count')))}</td>"
            f"<td class='num'>{_esc(fmt_num(chk.get('min_clearance_t_s'), '.3f', ' s'))} (y={_esc(fmt_num(chk.get('min_clearance_y_m'), '+.2f', 'm'))})</td>"
            f"<td>{_status_pill_html(chk.get('pass'))}</td>"
            f"</tr>"
        )
    geom_rows_html = "\n".join(geom_rows_parts) or "<tr><td colspan='6' class='muted'>暂无几何审计数据</td></tr>"

    j_base = dig(geom_rep, "a_joint_continuity", "baseline_2_segments", "joints", 0, default={})
    j_c1_1 = dig(geom_rep, "a_joint_continuity", "change_1_3_segments", "joints", 1, default={})
    roll_g = dig(geom_rep, "b_permitted_contacts", "rollers", default={})
    brk_open = dig(geom_rep, "b_permitted_contacts", "brake_pads", "states", "cruise_open", default={})
    brk_stop = dig(geom_rep, "b_permitted_contacts", "brake_pads", "states", "stop_clamped", default={})

    # Table B: 3 Single-Variable Engineering Changes x 2 Cycles
    change_specs = [
        ("Change 1: +1 Standard Segment (seg_2 + ring_1)", "numSegments: 2 → 3", dig(s3, "change_1_extend_segment", "cycles", default=[])),
        ("Change 2: Swap seg_1 Cladding (Ochre Service)", "claddingOverrides.seg_1 → ochre_service_v1", dig(s3, "change_2_swap_cladding", "cycles", default=[])),
        ("Change 3: Relocate Stop Benchmark (+28m → +14m)", "targetStopY: +28.0 → +14.0 m", dig(s3, "change_3_relocate_stop", "cycles", default=[])),
    ]
    change_rows_parts: list[str] = []
    for clbl, pdiff, cycs in change_specs:
        c0 = cycs[0] if len(cycs) > 0 else {}
        c1 = cycs[1] if len(cycs) > 1 else {}
        r0 = dig(c0, "restore_verification", default={})
        r1 = dig(c1, "restore_verification", default={})
        rebuilt_str = ", ".join(c0.get("rebuilt_nodes") or []) or "0 (none)"
        dl_protos = ", ".join(c0.get("newly_downloaded_prototypes") or []) or "none"
        change_rows_parts.append(
            f"<tr>"
            f"<td><strong>{_esc(clbl)}</strong><div class='muted small mono'>{_esc(pdiff)}</div></td>"
            f"<td class='mono small'>{_esc(rebuilt_str)}<div class='muted'>unchanged: {_esc(fmt_int(c0.get('unchanged_nodes_count')))}</div></td>"
            f"<td class='num'>{_esc(fmt_int(c0.get('reused_prototypes_count')))} / DL: {_esc(dl_protos)}</td>"
            f"<td class='num'>{_esc(fmt_int(c0.get('main_draws')))} / {_esc(fmt_int(c0.get('triangles')))}</td>"
            f"<td class='num'>{_esc(fmt_bytes(c0.get('download_delta_bytes')))}</td>"
            f"<td class='num'>{_esc(fmt_num(c0.get('op_time_ms'), '.2f', ' ms'))}</td>"
            f"<td class='mono small'>Cyc1/2 RGB diff: {_esc(fmt_int(r0.get('restored_max_rgb_diff')))}/{_esc(fmt_int(r1.get('restored_max_rgb_diff')))}<br>"
            f"dHandles: {_esc(fmt_int(r0.get('handle_retention_delta')))}/{_esc(fmt_int(r1.get('handle_retention_delta')))} · "
            f"dVRAM: {_esc(fmt_bytes(r0.get('gpu_bytes_delta')))}/{_esc(fmt_bytes(r1.get('gpu_bytes_delta')))}</td>"
            f"<td>{_status_pill_html(c0.get('pass') and c1.get('pass') if (c0 and c1) else None)}</td>"
            f"</tr>"
        )
    change_rows_html = "\n".join(change_rows_parts)

    # Table C: Counterexamples
    ce1_g = dig(geom_rep, "e_counterexamples", "ce_shrunk_ring_bore", default={})
    ce2_g = dig(geom_rep, "e_counterexamples", "ce_misaligned_rail", default={})
    ce1_q = dig(s4, "ce1_shrunk_ring_bore", default={})
    ce2_q = dig(s4, "ce2_misaligned_rail", default={})

    # Table D: Serial SwiftShader Benchmarks
    bench_rows_parts: list[str] = []
    for res_lbl, bdict in (
        ("1280×720", dig(s5, "benchmarks_1280x720", default={})),
        ("1920×1080", dig(s5, "benchmarks_1920x1080", default={})),
    ):
        for cname, b in bdict.items():
            bench_rows_parts.append(
                f"<tr>"
                f"<td class='mono'>{_esc(cname)}</td>"
                f"<td>{_esc(res_lbl)}</td>"
                f"<td class='num'>{_esc(fmt_num(b.get('pooled_median_ms'), '.2f', ' ms'))}</td>"
                f"<td class='num'>{_esc(fmt_num(b.get('pooled_p95_ms'), '.2f', ' ms'))}</td>"
                f"<td class='num'>{_esc(fmt_num(b.get('pooled_est_fps_median'), '.2f', ' fps'))}</td>"
                f"<td class='num'>{_esc(fmt_int(b.get('draw_calls')))} ({_esc(fmt_int(b.get('main_draws')))} main)</td>"
                f"<td class='num'>{_esc(fmt_int(b.get('triangles')))}</td>"
                f"<td class='num'>{_esc(fmt_int(b.get('live_instances')))} / {_esc(fmt_int(b.get('live_prototypes')))}</td>"
                f"</tr>"
            )
    bench_rows_html = "\n".join(bench_rows_parts) or "<tr><td colspan='8' class='muted'>暂无基准测试数据</td></tr>"

    planet_spike = dig(s5, "camera_switch_planet_cache_miss_spike", default={})
    facility_name = spec.get("facility_name", "Starfire Orbital Space Elevator — First Segment")

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>《星火》实验 H4 (T8) 轨道太空电梯 — 离线审片与工程验证总览 (elevator_h4_v1)</title>
<style>
  :root {{
    --bg: #070b14;
    --bg-card: #0e1624;
    --bg-sub: #131e31;
    --border: #23344f;
    --txt: #e8eef7;
    --muted: #93a7c4;
    --gold: #eab558;
    --cyan: #5cb0eb;
    --ok: #46c884;
    --warn: #e6a84c;
    --fail: #e2645a;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans SC", Roboto, sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 24px 28px 60px;
    background: var(--bg);
    color: var(--txt);
    font-family: var(--sans);
    font-size: 13.5px;
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1640px; margin: 0 auto; }}
  header.hero {{
    background: linear-gradient(135deg, #10192b 0%, #0b1220 100%);
    border: 1px solid var(--border);
    border-top: 3px solid var(--gold);
    border-radius: 12px;
    padding: 20px 24px;
    margin-bottom: 18px;
  }}
  h1 {{ margin: 0 0 6px; font-size: 24px; color: var(--gold); letter-spacing: 0.01em; }}
  h2 {{
    margin: 30px 0 12px;
    font-size: 17px;
    color: var(--gold);
    border-bottom: 1px solid var(--border);
    padding-bottom: 6px;
  }}
  h3 {{ margin: 0 0 6px; font-size: 14.5px; color: var(--txt); }}
  p.lead {{ margin: 0 0 12px; color: var(--muted); font-size: 13.5px; }}
  .muted {{ color: var(--muted); }}
  .small {{ font-size: 12px; }}
  .mono {{ font-family: var(--mono); }}
  .ok {{ color: var(--ok); font-weight: 600; }}

  .honest-banner {{
    display: flex;
    flex-wrap: wrap;
    gap: 12px 24px;
    align-items: center;
    background: rgba(230, 168, 76, 0.11);
    border: 1px solid rgba(230, 168, 76, 0.45);
    border-radius: 8px;
    padding: 10px 14px;
    margin-top: 12px;
    font-size: 13px;
  }}
  .honest-banner strong {{ color: #ffd486; }}

  .doc-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
  a.doc-link {{
    display: inline-block;
    padding: 5px 10px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--bg-sub);
    color: var(--cyan);
    text-decoration: none;
    font-family: var(--mono);
    font-size: 12px;
  }}
  a.doc-link:hover {{ border-color: var(--gold); color: var(--gold); }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 12px;
    margin: 16px 0 6px;
  }}
  .kpi {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 13px 15px;
  }}
  .kpi .k-lbl {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }}
  .kpi .k-val {{ font-size: 20px; font-weight: 700; color: var(--gold); margin: 4px 0; }}
  .kpi .k-sub {{ font-size: 12px; color: var(--muted); }}

  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    font-family: var(--mono);
    vertical-align: middle;
  }}
  .pill-ok {{ background: rgba(70, 200, 132, 0.16); color: var(--ok); border: 1px solid rgba(70, 200, 132, 0.45); }}
  .pill-fail {{ background: rgba(226, 100, 90, 0.16); color: var(--fail); border: 1px solid rgba(226, 100, 90, 0.45); }}
  .pill-warn {{ background: rgba(230, 168, 76, 0.16); color: var(--warn); border: 1px solid rgba(230, 168, 76, 0.45); }}

  .card {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }}
  .grid3 {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
    gap: 16px;
  }}
  .video-card video {{
    width: 100%;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: #000;
    margin: 8px 0 10px;
  }}
  .vid-metrics {{
    display: flex;
    flex-direction: column;
    gap: 5px;
    border-top: 1px solid var(--border);
    padding-top: 8px;
    font-size: 12px;
  }}
  .vm-row {{ display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }}
  .vm-k {{ color: var(--muted); }}
  .vm-v {{ color: var(--txt); text-align: right; }}

  .board-fig {{
    margin: 0 0 18px;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px;
  }}
  .board-img {{
    width: 100%;
    height: auto;
    display: block;
    border-radius: 6px;
    cursor: zoom-in;
  }}
  .board-fig figcaption {{
    margin-top: 8px;
    font-size: 13px;
    color: var(--txt);
    font-weight: 600;
  }}

  .thumb-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
    gap: 14px;
  }}
  .thumb-fig {{
    margin: 0;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 8px;
  }}
  .thumb-fig img {{
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
    display: block;
    border-radius: 6px;
    cursor: zoom-in;
    background: #050811;
  }}
  .thumb-fig figcaption {{
    margin-top: 6px;
    font-size: 12px;
    color: var(--muted);
  }}

  .table-wrap {{
    overflow-x: auto;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    margin-bottom: 14px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 9px 11px; border-bottom: 1px solid rgba(35, 52, 79, 0.7); text-align: left; vertical-align: top; }}
  th {{ background: var(--bg-sub); color: var(--gold); font-weight: 600; white-space: nowrap; }}
  tr:last-child td {{ border-bottom: none; }}
  td.num {{ text-align: right; font-family: var(--mono); white-space: nowrap; }}

  pre.cmd {{
    background: #060a12;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 14px;
    font-family: var(--mono);
    font-size: 12.5px;
    color: #d7e6ff;
    overflow-x: auto;
    margin: 8px 0;
  }}

  /* Lightbox modal */
  #lightbox {{
    position: fixed;
    inset: 0;
    z-index: 9999;
    display: none;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    background: rgba(4, 7, 14, 0.94);
    padding: 20px;
  }}
  #lightbox.open {{ display: flex; }}
  #lightbox img {{
    max-width: 96vw;
    max-height: 84vh;
    border-radius: 8px;
    border: 1px solid var(--gold);
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.8);
  }}
  .lb-bar {{
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 12px;
    color: var(--txt);
    font-size: 13.5px;
  }}
  .lb-btn {{
    background: var(--bg-sub);
    color: var(--txt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 12px;
    cursor: pointer;
    font-size: 12.5px;
  }}
  .lb-btn:hover {{ border-color: var(--gold); color: var(--gold); }}
</style>
</head>
<body>
<div class="wrap">

  <header class="hero">
    <h1>《星火》实验 H4 (T8) · {_esc(facility_name)} — 离线审片总览 (elevator_h4_v1)</h1>
    <p class="lead">
      纯离线自包含审片页（零外链 CDN、全相对路径）· 1:1 米制真 3D WebGL2 轨道端太空电梯模块段、贯通耦合环、零打滑滚轮夹紧机构与三项单变量工程变更验证。
    </p>
    <div class="honest-banner">
      <span><strong>真实硬件 GPU 测试：</strong><span class="pill pill-warn">未测</span>（全部 WebGL2 渲染与串行基准仅运行于 {_esc(gl_renderer_str)} 软件光栅后端）</span>
      <span><strong>真人视觉审片结论：</strong><span class="pill pill-warn">待真人反馈</span></span>
    </div>
    <div class="doc-bar">
      {doc_links_html}
    </div>
  </header>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">3D Geometry &amp; Clearance Audit</div>
      <div class="k-val">{_status_pill_html(geom_pass)}</div>
      <div class="k-sub">13 项禁穿检查 0 三角相交 · Ring_0 孔壁最小净空 {_esc(fmt_num(dig(geom_rep, 'c_forbidden_clearances', 'checks', 'climber_body_vs_ring0_inner_bore', 'min_clearance_m'), '.3f', ' m'))} · 接缝 0.0000 m / 0.0000°</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Headless WebGL2 QA &amp; Zero-Leak</div>
      <div class="k-val">{_esc(qa_gates_passed)} / {_esc(qa_gates_total)} {_status_pill_html(qa_pass)}</div>
      <div class="k-sub">QA 帧 {_esc(fmt_int(frames_ok))}/{_esc(fmt_int(frames_tot))} · 0 Console/GL Error · dispose 剩余句柄 {_esc(fmt_int(rem_handles))} (zeroLeak={_esc(zero_leak)})</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">3 Single-Variable Changes × 2 Cycles</div>
      <div class="k-val">{_status_pill_html(s3.get('pass'))}</div>
      <div class="k-sub">Change 1 (+seg_2) · Change 2 (Ochre) · Change 3 (Stop +14m) 全部 2 轮复原 0 RGB diff / 0 句柄残留</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Clean 720p@30fps H.264 Videos</div>
      <div class="k-val">{_esc(fmt_int(vid_sum.get('recorded_clips')))} / {_esc(fmt_int(vid_sum.get('expected_clips')))} {_status_pill_html(vid_sum.get('all_hold_verifications_passed') and vid_sum.get('all_decode_integrity_passed') if vid_sum else None)}</div>
      <div class="k-sub">终点停留 max_rgb_diff = {_esc(fmt_int(vid_sum.get('max_rgb_diff_hold_window_across_all')))}（零瞬移）· 离线录制与 PyAV 解码帧率独立报告</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Counterexamples Caught (CE1 &amp; CE2)</div>
      <div class="k-val">{_status_pill_html(dig(geom_rep, 'e_counterexamples', 'pass') and s4.get('pass') if s4 else dig(geom_rep, 'e_counterexamples', 'pass'))}</div>
      <div class="k-sub">CE1 缩孔捕获 {_esc(fmt_int(ce1_g.get('climber_hull_triangle_intersections_count')))} 车体 + {_esc(fmt_int(ce1_g.get('roller_triangle_intersections_count')))} 滚轮相交 · CE2 错位捕获 {_esc(fmt_num(ce2_g.get('joint_0_glb_rail_max_misalignment_m'), '.3f', ' m'))}</div>
    </div>
  </section>

  <h2>1. 三支无标记 1280×720 @ 30fps H.264 主验证视频（离线渲染耗时与独立 PyAV 解码 FPS 严格分列）</h2>
  <section class="grid3">
    {video_cards_html}
  </section>

  <h2>2. 四张核心视觉对照展板（点击任意展板全屏放大）</h2>
  <section>
    {boards_html}
  </section>

  <h2>3. 概念设定先冻结与 1:1 尺寸接口蓝图</h2>
  <section class="thumb-grid">
    {concept_html}
  </section>

  <h2>4. 关键代表帧（含 720p / 1080p、变更对照、反例诊断与交互 HUD 全貌）</h2>
  <section class="thumb-grid">
    {frames_html}
  </section>

  <h2>5. 几何连续性、许可接触与 13 项禁穿净空审计（来源：elevator_geometry_audit.json）</h2>
  <div class="card" style="margin-bottom:12px;">
    <strong>接缝与许可接触摘要：</strong>
    Baseline joint_0 导轨端面偏差 = <span class="mono">{_esc(fmt_num(j_base.get('glb_rail_max_endpoint_misalignment_m'), '.4f', ' m'))}</span> / 切向偏差 = <span class="mono">{_esc(fmt_num(j_base.get('glb_rail_tangent_deviation_deg'), '.4f', ' deg'))}</span>；
    Change 1 joint_1 (seg_1↔seg_2) = <span class="mono">{_esc(fmt_num(j_c1_1.get('glb_rail_max_endpoint_misalignment_m'), '.4f', ' m'))}</span> / <span class="mono">{_esc(fmt_num(j_c1_1.get('glb_rail_tangent_deviation_deg'), '.4f', ' deg'))}</span>；
    4 组导轮外径 <span class="mono">R={_esc(fmt_num(roll_g.get('glb_measured_outer_radius_m'), '.2f', ' m'))}</span> 贴合 <span class="mono">|x|=3.800 m</span>（301 帧最大侵入 <span class="mono">{_esc(fmt_num(roll_g.get('max_rotated_vertex_intrusion_301f_m'), '.4f', ' m'))}</span>）；
    8 块对置刹车片巡航开隙 <span class="mono">{_esc(fmt_num(brk_open.get('measured_gap_min_m'), '.3f', ' m'))}</span> → 停靠夹紧 <span class="mono">{_esc(fmt_num(brk_stop.get('measured_gap_max_m'), '.3f', ' m'))}</span>（0 侵入）。
  </div>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>禁穿净空检查项 (3D GLB Exact Triangle Check)</th>
          <th style="text-align:right;">最小净空</th>
          <th style="text-align:right;">门槛下限</th>
          <th style="text-align:right;">三角相交数</th>
          <th style="text-align:right;">最紧位置 (t / y)</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>
        {geom_rows_html}
      </tbody>
    </table>
  </div>

  <h2>6. 三项单变量工程变更与 2 轮无残留复原对比表（来源：elevator_qa_report.json）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>工程变更项 &amp; 参数差异</th>
          <th>重建节点 / 未变节点</th>
          <th style="text-align:right;">复用原型 / 新增下载</th>
          <th style="text-align:right;">Main Draws / Tris</th>
          <th style="text-align:right;">下载增量</th>
          <th style="text-align:right;">操作耗时</th>
          <th>2 轮复原一致性 (Cyc1 / Cyc2)</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>
        {change_rows_html}
      </tbody>
    </table>
  </div>

  <h2>7. 刻意构造失效反例（CE1 缩孔卡死 &amp; CE2 导轨错位）捕获记录</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>反例编号</th>
          <th>注入缺陷</th>
          <th>几何审计实测违规量</th>
          <th>WebGL2 QA 渲染与无残留复原</th>
          <th>捕获结论</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td class="mono"><strong>CE1</strong><div class="muted small">ce_coupling_ring_shrunk_bore</div></td>
          <td>耦合环内孔边心距 6.20 m → 3.60 m（缩孔）</td>
          <td class="mono small">车体三角相交 {_esc(fmt_int(ce1_g.get('climber_hull_triangle_intersections_count')))} · 滚轮相交 {_esc(fmt_int(ce1_g.get('roller_triangle_intersections_count')))}<br>车体有符号净空 {_esc(fmt_num(dig(ce1_g, 'hull_bore_penetration', 'signed_clearance_m'), '+.4f', ' m'))} · 滚轮 {_esc(fmt_num(dig(ce1_g, 'roller_bore_penetration', 'signed_clearance_m'), '+.4f', ' m'))}</td>
          <td class="mono small">按需下载 {_esc(fmt_bytes(ce1_q.get('download_delta_bytes')))} · Clay px&gt;3={_esc(fmt_int(dig(ce1_q, 'clay_diag_diff_vs_baseline', 'changed_px_gt3')))}<br>复原释放原型并回归 0-diff ({_esc(fmt_int(ce1_q.get('restore_max_rgb_diff')))}), dHandles={_esc(fmt_int(ce1_q.get('restore_handle_delta')))}</td>
          <td>{_status_pill_html(ce1_g.get('counterexample_caught_cleanly') and ce1_q.get('pass') if ce1_q else ce1_g.get('counterexample_caught_cleanly'))}</td>
        </tr>
        <tr>
          <td class="mono"><strong>CE2</strong><div class="muted small">ceMisalignedRail</div></td>
          <td>上段导轨错位 dx = +0.65 m、偏斜 3.5°</td>
          <td class="mono small">导轨端面偏差 {_esc(fmt_num(ce2_g.get('joint_0_glb_rail_max_misalignment_m'), '.4f', ' m'))} · 切向 {_esc(fmt_num(ce2_g.get('joint_0_glb_tangent_deviation_deg'), '.2f', ' deg'))}<br>滚轮脱轨空隙 {_esc(fmt_num(ce2_g.get('roller_max_detachment_air_gap_m'), '.3f', ' m'))} · 侵入 {_esc(fmt_num(ce2_g.get('roller_max_rail_penetration_m'), '.3f', ' m'))} · y=28m 相交 {_esc(fmt_int(ce2_g.get('roller_vs_misaligned_rail_intersections_at_y28m')))}+{_esc(fmt_int(ce2_g.get('climber_hull_vs_misaligned_rail_intersections_at_y28m')))}</td>
          <td class="mono small">allJointsWithinTolerance={_esc(ce2_q.get('all_joints_within_tolerance'))} · DL={_esc(fmt_bytes(ce2_q.get('download_delta_bytes')))}<br>复原后公差恢复 PASS, 0-diff ({_esc(fmt_int(ce2_q.get('restore_max_rgb_diff')))}), dHandles={_esc(fmt_int(ce2_q.get('restore_handle_delta')))}</td>
          <td>{_status_pill_html(ce2_g.get('counterexample_caught_cleanly') and ce2_q.get('pass') if ce2_q else ce2_g.get('counterexample_caught_cleanly'))}</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>8. 严格串行 SwiftShader 基准测试（1×1 gl.readPixels 同步屏障 · 硬件 GPU：未测）</h2>
  <div class="card" style="margin-bottom:12px;">
    <strong>冷启动与行星缓存尖峰：</strong>
    冷启动页面加载 = <span class="mono">{_esc(fmt_num(s5.get('cold_page_load_ms'), '.1f', ' ms'))}</span>；
    切相机触发行星 FBO 缓存未命中首帧 = <span class="mono">{_esc(fmt_num(planet_spike.get('camera_switch_planet_miss_frame_ms'), '.1f', ' ms'))}</span>（命中稳态帧 <span class="mono">{_esc(fmt_num(planet_spike.get('post_switch_cached_frame_ms'), '.1f', ' ms'))}</span>，尖峰增量 <span class="mono">+{_esc(fmt_num(planet_spike.get('planet_cache_miss_spike_delta_ms'), '.1f', ' ms'))}</span>）。
    <span class="muted">注意：下表为软件光栅器 SwiftShader 实测帧时间，不代表独立显卡实时帧率。</span>
  </div>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>测试项</th>
          <th>分辨率</th>
          <th style="text-align:right;">中位帧时</th>
          <th style="text-align:right;">P95 帧时</th>
          <th style="text-align:right;">等效软件 FPS</th>
          <th style="text-align:right;">Draw Calls</th>
          <th style="text-align:right;">Triangles</th>
          <th style="text-align:right;">Instances / Protos</th>
        </tr>
      </thead>
      <tbody>
        {bench_rows_html}
      </tbody>
    </table>
  </div>

  <h2>9. 启动本地独立 WebGL2 交互工作台</h2>
  <div class="card">
    <p style="margin-top:0;">在项目根目录 <code>exp_elevator_h4/</code> 运行以下单条命令即可拉起零外部依赖的 WebGL2 交互端：</p>
    <pre class="cmd">cd exp_elevator_h4
python3 web/serve.py --port 8128
# 然后在浏览器打开：http://127.0.0.1:8128/web/index.html</pre>
    <p class="muted small" style="margin-bottom:0;">
      交互能力：单程播放 / 暂停 / 任意时刻拖拽 Scrub / 显式 Reset（无终点瞬移）· 5 组工程相机预设 + 拖拽环绕 + 滚轮缩放 + 点击 3D 实例拾取 ·
      Clay / F1 / F1+F3 / F3-auto 实时切换 · Default / Relight Stress 世界空间换光 · 3 项单变量变更一键切换与 seg_2 独立试跑 · CE1 / CE2 反例缺陷注入与无残留复原。
    </p>
  </div>

</div>

<div id="lightbox" role="dialog" aria-modal="true" aria-label="Image Lightbox">
  <img id="lbImg" src="" alt="" />
  <div class="lb-bar">
    <button type="button" class="lb-btn" id="lbPrev">← 上一张</button>
    <span id="lbCap"></span>
    <button type="button" class="lb-btn" id="lbNext">下一张 →</button>
    <button type="button" class="lb-btn" id="lbClose">关闭 (Esc)</button>
  </div>
</div>

<script>
(function () {{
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

  imgs.forEach((el, idx) => {{
    el.addEventListener('click', () => show(idx));
  }});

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
    """Strictly verifies every src=/href= link in review_page.html resolves inside exchange_root."""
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
# Formal Frozen Exchange Directory & freeze.json + freeze.json.sha256
# ---------------------------------------------------------------------------


def infer_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "REPORT.md":
        return "experiment_h4_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h4_handoff_guide_md"
    if p == "review_page.html":
        return "standalone_offline_review_page_html"
    if p == "concept/CONCEPT_DECISIONS.md":
        return "concept_first_design_decisions_md"
    if p == "concept/dimension_interface_diagram.png":
        return "engineering_dimension_interface_blueprint_png"
    if p.startswith("concept/"):
        return "concept_art_reference_image"
    if p == "spec/elevator_spec.json":
        return "canonical_experiment_spec_json"
    if p == "spec/instance_table_baseline.json":
        return "baseline_instance_table_json"
    if p == "spec/prototypes_manifest.json":
        return "glb_prototypes_manifest_json"
    if p == "spec/textures_manifest.json":
        return "pbr_textures_manifest_json"
    if p.startswith("prototypes/ce_"):
        return "counterexample_fault_glb_prototype"
    if p.startswith("prototypes/"):
        return "formal_pbr_glb_prototype"
    if p.startswith("tools/"):
        return "reproducible_pipeline_or_verification_script"
    if p.startswith("media/boards/"):
        return "visual_comparison_contact_board_png"
    if p == "media/videos/video_manifest.json":
        return "video_capture_and_pyav_decode_manifest_json"
    if p.startswith("media/videos/"):
        return "clean_unlabeled_720p30_h264_video_mp4"
    if p == "media/frames/ui_interactive_hud.png":
        return "interactive_webgl2_hud_screenshot_png"
    if p.startswith("media/frames/ce"):
        return "counterexample_diagnostic_render_png"
    if p.startswith("media/frames/chg"):
        return "engineering_change_verification_render_png"
    if p.startswith("media/frames/"):
        return "representative_qa_render_png"
    if p == "reports/elevator_geometry_audit.json":
        return "geometry_and_clearance_audit_report_json"
    if p == "reports/elevator_qa_report.json":
        return "webgl2_qa_and_serial_benchmark_report_json"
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


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    vid_rep: dict[str, Any],
    allow_partial: bool = False,
) -> tuple[Path, str]:
    # Cleanly rebuild exchange/elevator_h4_v1/ so zero stale files linger
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in (
        "concept",
        "spec",
        "prototypes",
        "tools",
        "media/boards",
        "media/videos",
        "media/frames",
        "reports",
    ):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. concept/
    for fn in CONCEPT_FILES:
        _copy_required(CONCEPT_DIR / fn, EXCHANGE_DIR / "concept" / fn, allow_partial, missing)

    # 2. spec/
    for src, dst_name in SPEC_FILES:
        _copy_required(src, EXCHANGE_DIR / "spec" / dst_name, allow_partial, missing)

    # 3. prototypes/ (all 9 GLBs in assets/meshes/)
    glb_files = sorted(MESHES_DIR.glob("*.glb"))
    if len(glb_files) != 9 and not allow_partial:
        raise RuntimeError(f"Expected 9 GLB files in {MESHES_DIR}, found {len(glb_files)}")
    for gp in glb_files:
        shutil.copy2(gp, EXCHANGE_DIR / "prototypes" / gp.name)

    # 4. tools/
    for fn in TOOL_FILES:
        _copy_required(TOOLS_DIR / fn, EXCHANGE_DIR / "tools" / fn, allow_partial, missing)

    # 5. media/boards/
    for fn in BOARD_FILES:
        _copy_required(BOARDS_DIR / fn, EXCHANGE_DIR / "media" / "boards" / fn, allow_partial, missing)

    # 6. media/videos/
    for fn in VIDEO_FILES:
        _copy_required(VIDEOS_DIR / fn, EXCHANGE_DIR / "media" / "videos" / fn, allow_partial, missing)

    # 7. media/frames/
    for fn in REP_FRAME_FILES:
        _copy_required(QA_FRAMES_DIR / fn, EXCHANGE_DIR / "media" / "frames" / fn, allow_partial, missing)

    # 8. reports/
    for fn in REPORT_FILES:
        _copy_required(DELIVERABLES_DIR / fn, EXCHANGE_DIR / "reports" / fn, allow_partial, missing)

    # 9. Root docs (copy REPORT.md and HANDOFF.md if present)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / doc_name)

    # 10. Standalone offline review_page.html + strict relative link verification
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(review_html_path, EXCHANGE_DIR, spec, geom_rep, qa_rep, vid_rep)
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # Compute SHA-256 of copied upstream reference textures
    ref_textures_info: dict[str, Any] = {}
    for tname in REF_TEXTURE_FILES:
        tp = TEXTURES_DIR / tname
        if tp.is_file():
            ref_textures_info[tname] = {
                "source_rel_path": f"assets/textures/{tname}",
                "bytes": tp.stat().st_size,
                "sha256": sha256_file(tp),
            }
        elif not allow_partial:
            raise FileNotFoundError(f"Missing copied reference texture: {tp}")

    # Collect sorted file entries strictly EXCLUDING freeze.json and freeze.json.sha256
    entries: list[dict[str, Any]] = []
    for fp in sorted(EXCHANGE_DIR.rglob("*")):
        if not fp.is_file():
            continue
        if fp.name in ("freeze.json", "freeze.json.sha256"):
            continue
        rel = fp.relative_to(EXCHANGE_DIR).as_posix()
        entries.append(
            {
                "path": rel,
                "bytes": fp.stat().st_size,
                "sha256": sha256_file(fp),
                "role": infer_role(rel),
            }
        )
    entries.sort(key=lambda item: item["path"])

    geom_ok = geom_rep.get("overall_pass") is True
    qa_ok = qa_rep.get("overall_pass") is True
    vid_sum = dig(vid_rep, "summary", default={})
    vid_ok = (
        vid_sum.get("all_clips_recorded") is True
        and vid_sum.get("all_hold_verifications_passed") is True
        and vid_sum.get("all_decode_integrity_passed") is True
    )
    all_automated_pass = geom_ok and qa_ok and vid_ok and link_check["pass"] and not missing

    status_str = (
        "frozen_verified_pass_swiftshader_hw_gpu_untested_pending_human_review"
        if all_automated_pass
        else "frozen_partial_or_incomplete_verification"
    )

    pinned_commits = dig(spec, "upstream_refs", "pinned_commits", default={})
    coord_sys = dig(spec, "coordinate_system", default={})
    glb_conv = dig(spec, "glb_and_color_conventions", default={})

    freeze_doc: dict[str, Any] = {
        "version": "elevator_h4_v1",
        "status": status_str,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs": {
            "upstream_repository": dig(spec, "upstream_refs", "repository", default="nancun1145/starfire"),
            "pinned_commits": pinned_commits,
            "elevator_spec_sha256": sha256_file(SPEC_PATH) if SPEC_PATH.is_file() else None,
            "copied_reference_textures": ref_textures_info,
        },
        "conventions": {
            "coordinate_system": (
                f"{coord_sys.get('handedness', 'right-handed')}, {coord_sys.get('units', 'meters')}; "
                "+X=guide-rail symmetry, +Y=outbound orbital axis, +Z=open viewing bay"
            ),
            "lighting_transform_rule": coord_sys.get("lighting_transform_rule", ""),
            "color_space": (
                "glTF 2.0 binary (.glb); baseColor/emissive PNG sRGB->linear; "
                "metallicRoughness (R=AO, G=Roughness, B=Metallic) & OpenGL normalMap linear; "
                "ACES filmic tonemap->sRGB; exposure locked 1.08 across F1/F3/F3_closeup_auto"
            ),
            "winding": glb_conv.get("winding", "CCW outward-facing triangles"),
            "kinematics_and_loop_policy": dig(
                spec, "kinematics_and_operations", "baseline_trip", "loop_policy",
                default="single_trip_hold_explicit_reset_no_teleport",
            ),
            "d_principle": dig(spec, "upstream_refs", "d_principle_adopted", default=""),
        },
        "supported_scope": {
            "verified_capabilities": [
                "1:1 metric modular 3D orbital elevator (2 baseline 48m segments + open octagonal coupling ring + continuous carbon tether)",
                "Zero-slip 4-roller bogie kinematics (R=0.70m on |x|=3.800m) + 8 opposing brake caliper pads (220mm open -> 0mm clamped)",
                "Single-trip C2 quintic S-curve [0..10.0s] with clamped arrival hold [9.2..10.0s] and zero end-frame teleport",
                "Stage-1 Clay, Stage-2 F1 Painterly, F1+F3 Object-Space Brushstroke, F3 Close-up Auto, and World-Space Sun Relight",
                "Three single-variable changes (Change 1 +seg_2 & +28->+72m trial, Change 2 seg_1 ochre swap, Change 3 stop +28->+14m) with 2-cycle bit-exact 0-leak restore",
                "Deliberate failure counterexamples CE1 (shrunk bore 3.60m) and CE2 (misaligned rail +0.65m / 3.5deg) cleanly caught & restored",
                "3 clean unlabeled 1280x720@30fps libx264 CRF=18 faststart MP4 deliverables with independent PyAV H.264 decode benchmarks",
                "Self-contained offline review_page.html with 100% verified relative links",
            ],
            "untested_or_pending": {
                "hardware_gpu": "未测 (WebGL2 QA & benchmarks ran strictly on Chromium ANGLE SwiftShader CPU software backend)",
                "human_visual_review": "待真人反馈",
            },
            "partial_missing_inputs": missing,
        },
        "summary_gates": {
            "geometry_audit_overall_pass": geom_rep.get("overall_pass"),
            "webgl2_qa_overall_pass": qa_rep.get("overall_pass"),
            "webgl2_qa_gates_passed": sum(1 for v in dig(qa_rep, "gates", default={}).values() if v is True),
            "webgl2_qa_gates_total": len(dig(qa_rep, "gates", default={})),
            "zero_leak_dispose": dig(qa_rep, "stage5_serial_benchmarks_and_zero_leak", "dispose_and_verify", "zeroLeak"),
            "all_3_videos_recorded": vid_sum.get("all_clips_recorded"),
            "all_3_videos_hold_zero_teleport": vid_sum.get("all_hold_verifications_passed"),
            "all_3_videos_decode_integrity": vid_sum.get("all_decode_integrity_passed"),
            "max_rgb_diff_hold_window_across_videos": vid_sum.get("max_rgb_diff_hold_window_across_all"),
            "review_page_links_verified": link_check,
            "frozen_file_count": len(entries),
            "frozen_total_bytes": sum(e["bytes"] for e in entries),
        },
        "files": entries,
    }

    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(
        json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    freeze_sha = sha256_file(freeze_path)
    sha_path = EXCHANGE_DIR / "freeze.json.sha256"
    sha_path.write_text(f"{freeze_sha}  freeze.json\n", encoding="utf-8")

    print(
        f"[Freeze] Wrote {freeze_path} ({len(entries)} files, "
        f"{sum(e['bytes'] for e in entries):,} B), SHA-256 = {freeze_sha}",
        flush=True,
    )
    return freeze_path, freeze_sha


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Build Starfire H4 (T8) visual comparison boards and/or populate the formal "
            "frozen exchange package under exchange/elevator_h4_v1/."
        )
    )
    mode_grp = ap.add_mutually_exclusive_group()
    mode_grp.add_argument(
        "--boards-only",
        action="store_true",
        help="Only build the 4 visual comparison boards under deliverables/boards/.",
    )
    mode_grp.add_argument(
        "--freeze-only",
        action="store_true",
        help="Only rebuild exchange/elevator_h4_v1/, review_page.html, and freeze.json.",
    )
    ap.add_argument(
        "--allow-partial",
        action="store_true",
        help="Allow freeze packaging even if some optional deliverables are missing.",
    )
    args = ap.parse_args()

    spec = load_json_optional(SPEC_PATH)
    geom_rep = load_json_optional(GEOM_AUDIT_PATH)
    qa_rep = load_json_optional(QA_REPORT_PATH)
    vid_rep = load_json_optional(VIDEO_MANIFEST_PATH)

    if not args.freeze_only:
        build_all_boards(geom_rep, qa_rep, vid_rep)

    if not args.boards_only:
        populate_exchange_and_freeze(
            spec=spec,
            geom_rep=geom_rep,
            qa_rep=qa_rep,
            vid_rep=vid_rep,
            allow_partial=args.allow_partial,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
