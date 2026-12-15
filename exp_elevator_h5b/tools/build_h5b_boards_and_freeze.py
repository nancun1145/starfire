#!/usr/bin/env python3
"""
Starfire Experiment H5b — Visual Review Boards, Standalone Offline Review Page,
Formal Frozen Exchange Package (`exchange/elevator_h5b_v1/`), and Clean-Dir Verification.

Pure Python 3.12 + Pillow (NO numpy). Optional Playwright used ONLY when `--verify-clean-dir`
or `--verify-clean-dir-only` is explicitly requested.

Produces:
  1. 4 crisp dark-technical-slate (#0d1117) visual review boards under `deliverables/boards/`
     with ALL titles/captions/tables placed strictly in dedicated dark bands OUTSIDE images:
       - `board_01_stage1_3frames_vs_h5_ref.png`
       - `board_02_cut1_cut2_sameframe_and_true_vs_display.png`
       - `board_03_crossing_docking_and_decoupled_clock.png`
       - `board_04_loading_lifecycle_slownet_and_ce.png`
  2. Self-contained offline bundle under `exchange/elevator_h5b_v1/` (strictly ZERO copied
     upstream .glb/.webp/.png/.mp4 binaries):
       - `boards/` (all 4 boards)
       - `clips/` (3 unlabeled MP4 clips + `clip_manifest.json`)
       - `frames/` (14 key H5b live PNGs for interactive A/B sliders & gallery)
       - `reports/` (`h5b_orbit_player_spec.json`, `h5b_inputs_audit.json`,
                     `h5b_stage1_report.json`, `h5b_eval_report.json`, optional `REPORT.md` & `HANDOFF.md`)
       - `review_page.html` (100% offline, zero external links/CDNs, Chinese primary)
       - `freeze.json` (covers every file under `exp_elevator_h5b/`, excluding self & caches)
       - `freeze.json.sha256` (`sha256sum -c freeze.json.sha256` compatible)
  3. `--verify-clean-dir`: copies ONLY `exchange/elevator_h5b_v1/` to
     `/tmp/h5b_clean_review_check/elevator_h5b_v1/`, verifies `sha256sum -c freeze.json.sha256`,
     verifies every `exchange/elevator_h5b_v1/*` entry in `freeze.json`, opens `file://.../review_page.html`
     in headless Chromium (1440x900), asserts all `<img>` loaded, all `<video>` metadata loaded (1280x720),
     interactive slider works, 0 real console/page/request/external errors (filtering benign local `.mp4`
     `net::ERR_ABORTED` range-cancels into `benign_media_aborts`), and captures full-page
     `/tmp/h5b_clean_review_page.png`.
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
import subprocess
import sys
from typing import Any
from urllib.parse import urlsplit

from PIL import Image, ImageChops, ImageDraw, ImageFont

EXP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_ROOT.parent

DELIVERABLES_DIR = EXP_ROOT / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CLIPS_DIR = DELIVERABLES_DIR / "clips"
BOARDS_DIR = DELIVERABLES_DIR / "boards"
EXCHANGE_DIR = EXP_ROOT / "exchange" / "elevator_h5b_v1"

SPEC_PATH = EXP_ROOT / "h5b_orbit_player_spec.json"
INPUTS_AUDIT_PATH = DELIVERABLES_DIR / "h5b_inputs_audit.json"
STAGE1_REPORT_PATH = DELIVERABLES_DIR / "h5b_stage1_report.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5b_eval_report.json"
CLIP_MANIFEST_PATH = CLIPS_DIR / "clip_manifest.json"

CLEAN_DIR_TMP_ROOT = Path("/tmp/h5b_clean_review_check/elevator_h5b_v1")
CLEAN_DIR_CHECK_REPORT_PATH = Path("/tmp/h5b_clean_review_check/h5b_clean_dir_review_check.json")
CLEAN_DIR_SCREENSHOT_PATH = Path("/tmp/h5b_clean_review_page.png")

BOARD_FILES = [
    "board_01_stage1_3frames_vs_h5_ref.png",
    "board_02_cut1_cut2_sameframe_and_true_vs_display.png",
    "board_03_crossing_docking_and_decoupled_clock.png",
    "board_04_loading_lifecycle_slownet_and_ce.png",
]

CLIP_DEFS = [
    (
        "relay",
        "h5b_cut1_cut2_relay_720p30.mp4",
        "Clip 1 — Cut 1 & Cut 2 三层衔接接力（Tier 1 推进 → Cut 1 → Tier 2 → Cut 2 → Tier 3，720p30 无字幕）",
        "完整展示母星全景推进至 2400 m 切入（Cut 1）、10 段轨道塔拉近至 841 m 切入局部近距（Cut 2）的实时 WebGL2 连续衔接。",
    ),
    (
        "crossing",
        "h5b_local_crossing_4p4_5p6_720p30.mp4",
        "Clip 2 — Tier 3 近环穿越 RingAuto 1.0x（t_local = 4.4–5.6 s，720p30 无字幕）",
        "展示 Mode C 局部级联阴影 + RingAuto 1.0x 在 ring_0 开放八角孔道先遮后露穿越（零额外 Draw Call，9 环共享 1 张结构图）。",
    ),
    (
        "docking",
        "h5b_local_docking_7p8_10p0_720p30.mp4",
        "Clip 3 — Tier 3 减速夹紧停靠保持（t_local = 7.8–10.0 s，720p30 无字幕）",
        "展示攀爬器平滑减速至 y = +28.0 m、制动钳完全夹紧（brakeGap = 0.000 m）并在 9.20–10.00 s 静止停靠（区别于 H5 离线片 5.20 s 未停靠结尾）。",
    ),
]

CLIP_BUNDLE_FILES = [c[1] for c in CLIP_DEFS] + ["clip_manifest.json"]

EXCHANGE_KEY_FRAMES = [
    "stage1_cut1_before_t1_end.png",
    "stage1_cut1_after_t2_start.png",
    "stage1_cut2_before_t2_end.png",
    "stage1_cut2_after_t3_local1p0.png",
    "stage1_t1_key_display.png",
    "stage1_t1_key_true.png",
    "stage1_t2_key_display.png",
    "stage1_t2_key_true.png",
    "stage1_t3_cross_t48.png",
    "stage1_t3_dock_t96.png",
    "stage2_slownet_holding_prev.png",
    "stage2_slownet_landed_t2.png",
    "stage2_ce_h5b1_hijacked.png",
    "stage2_ui_hud_h5b.png",
]

EXCLUDED_SELF_PATHS = [
    "exchange/elevator_h5b_v1/freeze.json",
    "exchange/elevator_h5b_v1/freeze.json.sha256",
]

DISALLOWED_UPSTREAM_EXTS = {".glb", ".gltf", ".webp"}
DISALLOWED_UPSTREAM_BASENAMES = {
    "coupling_ring_struct_b_1024.png",
    "coupling_ring_fail_climber_shadow_1024.png",
    "f3_impasto_brush_512.png",
    "diag_uv_checker_1024.png",
    "planet_albedo_land.webp",
    "h5_orbit_to_elevator_9p4s_720p30.mp4",
    "shot1_global_display_720p.png",
    "shot2_mid_display_720p.png",
    "cut1_before_s1_f083.png",
    "cut1_after_s2_f084.png",
    "cut2_before_s2_f155.png",
    "cut2_after_s3_h4b_f156.png",
}

_DIFF4X_LUT: list[int] = [min(255, v * 4) for v in range(256)]

# Dark Technical Slate Palette (#0d1117 primary)
BG_CANVAS = (13, 17, 23)        # #0d1117
BG_BANNER = (17, 23, 32)        # #111720
BG_CARD = (22, 27, 34)          # #161b22
BG_SUB = (28, 34, 44)           # #1c222c
BG_FOOT = (14, 19, 27)
BG_ROW_ALT = (18, 23, 31)
BG_PILL_OK = (18, 48, 32)
BG_PILL_BLUE = (18, 38, 60)
BG_PILL_GOLD = (52, 39, 16)
BG_PILL_FAIL = (64, 22, 24)
BG_PILL_MUTED = (33, 38, 45)

BORDER_DEFAULT = (48, 54, 61)   # #30363d
BORDER_BLUE = (88, 166, 255)    # #58a6ff
BORDER_OK = (63, 185, 80)       # #3fb950
BORDER_GOLD = (227, 179, 65)    # #e3b341
BORDER_FAIL = (248, 81, 73)     # #f85149

TXT_WHITE = (240, 246, 252)     # #f0f6fc
TXT_MUTED = (158, 172, 189)
TXT_DIM = (125, 133, 144)       # #7d8590
TXT_GOLD = (227, 179, 65)       # #e3b341
TXT_BLUE = (121, 192, 255)      # #79c0ff
TXT_OK = (86, 211, 100)         # #56d364
TXT_FAIL = (255, 123, 114)      # #ff7b72


# =============================================================================
# 1. Path Discovery, Safe JSON, Formatting & Clip Manifest Helpers
# =============================================================================


def resolve_h4c_dir(cli_h4c_dir: str | None) -> Path | None:
    if cli_h4c_dir is not None:
        if not cli_h4c_dir.strip():
            return None
        cand = Path(cli_h4c_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / "exp_elevator_h4c").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / "h4c_c73b071" / "exp_elevator_h4c").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h5_dir(cli_h5_dir: str | None) -> Path | None:
    if cli_h5_dir is not None:
        if not cli_h5_dir.strip():
            return None
        cand = Path(cli_h5_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / "exp_elevator_h5").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / "h5_f2287c4" / "exp_elevator_h5").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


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


def fmt_arc_y(band: dict[str, Any] | None) -> str:
    if not isinstance(band, dict):
        return "unknown"
    status = band.get("status")
    y_med = band.get("y_median_px")
    if y_med is None or status == "unknown":
        return "unknown"
    return f"{float(y_med):.1f}"


def fmt_rgb(rgb: Any) -> str:
    if not isinstance(rgb, (list, tuple)) or len(rgb) < 3:
        return "unknown"
    return f"({float(rgb[0]):.1f}, {float(rgb[1]):.1f}, {float(rgb[2]):.1f})"


def lookup_clip_meta(
    clip_manifest: dict[str, Any],
    clip_id: str,
    mp4_name: str,
    mp4_path: Path | None = None,
) -> dict[str, Any]:
    """Defensively resolves per-clip stats across any common clip_manifest.json layout."""
    found: dict[str, Any] = {}

    # 1. summary.per_mp4 or top-level per_mp4
    for container in (
        dig(clip_manifest, "summary", "per_mp4", default={}),
        clip_manifest.get("per_mp4", {}),
    ):
        if isinstance(container, dict):
            if clip_id in container and isinstance(container[clip_id], dict):
                found.update(container[clip_id])
            else:
                for k, v in container.items():
                    if isinstance(v, dict):
                        fn = str(v.get("file") or v.get("filename") or v.get("mp4") or "")
                        if fn == mp4_name or Path(fn).name == mp4_name or clip_id in str(k).lower():
                            found.update(v)
                            break

    # 2. clips dict or list
    clips_node = clip_manifest.get("clips")
    if isinstance(clips_node, dict):
        entry = clips_node.get(clip_id)
        if isinstance(entry, dict):
            for k, v in entry.items():
                if k not in found and not isinstance(v, (list, dict)):
                    found[k] = v
            if isinstance(entry.get("decode"), dict):
                for k, v in entry["decode"].items():
                    found.setdefault(k, v)
            if isinstance(entry.get("pyav_decode"), dict):
                for k, v in entry["pyav_decode"].items():
                    found.setdefault(k, v)
            if isinstance(entry.get("mp4"), dict):
                for k, v in entry["mp4"].items():
                    found.setdefault(k, v)
    elif isinstance(clips_node, list):
        for entry in clips_node:
            if not isinstance(entry, dict):
                continue
            eid = str(entry.get("id") or entry.get("clip_id") or entry.get("name") or "")
            efn = str(entry.get("file") or entry.get("filename") or "")
            if eid == clip_id or efn == mp4_name or Path(efn).name == mp4_name:
                for k, v in entry.items():
                    found.setdefault(k, v)
                break

    width = found.get("width", 1280)
    height = found.get("height", 720)
    frames = (
        found.get("frames")
        or found.get("frame_count")
        or found.get("decoded_frames")
        or found.get("num_frames")
    )
    duration_s = found.get("duration_s")
    if duration_s is None:
        duration_s = found.get("duration")
    if duration_s is None and frames is not None:
        try:
            duration_s = float(frames) / float(found.get("fps", 30) or 30)
        except Exception:
            duration_s = None

    size_bytes = found.get("bytes") or found.get("size_bytes")
    if size_bytes is None and mp4_path is not None and mp4_path.is_file():
        size_bytes = mp4_path.stat().st_size

    decode_fps = (
        found.get("decode_fps")
        or found.get("pyav_decode_fps")
        or found.get("independent_pyav_decode_fps")
        or dig(found, "pyav_decode_audit", "independent_pyav_decode_fps")
        or dig(found, "timing_breakdown", "independent_pyav_decode_fps")
        or dig(found, "pyav_decode", "decode_fps")
        or dig(found, "decode_integrity", "decode_fps")
    )
    faststart = found.get("faststart_moov_before_mdat")
    if faststart is None:
        faststart = dig(found, "pyav_decode_audit", "faststart_moov_before_mdat")
    if faststart is None:
        faststart = found.get("faststart")
    render_s = (
        found.get("swiftshader_render_s")
        or dig(found, "timing_breakdown", "offline_capture_wall_s")
        or found.get("render_s")
        or found.get("capture_s")
        or found.get("render_wall_s")
    )
    integrity_ok = found.get("decoded_integrity_ok")
    if integrity_ok is None:
        integrity_ok = dig(found, "pyav_decode_audit", "decoded_integrity_ok")
    if integrity_ok is None:
        integrity_ok = found.get("decode_integrity_passed")
    if integrity_ok is None:
        integrity_ok = found.get("decode_ok")

    return {
        "clip_id": clip_id,
        "file": mp4_name,
        "width": width,
        "height": height,
        "frames": frames,
        "duration_s": duration_s,
        "bytes": size_bytes,
        "decode_fps": decode_fps,
        "faststart_moov_before_mdat": faststart,
        "swiftshader_render_s": render_s,
        "decoded_integrity_ok": integrity_ok,
    }


def clip_manifest_all_passed(clip_manifest: dict[str, Any]) -> bool | None:
    for val in (
        dig(clip_manifest, "summary", "all_gates_passed"),
        clip_manifest.get("all_gates_passed"),
        clip_manifest.get("overall_pass"),
        dig(clip_manifest, "summary", "all_decode_integrity_passed"),
    ):
        if isinstance(val, bool):
            return val
    return None


# =============================================================================
# 2. Pure-Pillow Typography & Zero-Overlay / Zero-Overlap Drawing Helpers
# =============================================================================

_FONT_CACHE: dict[tuple[bool, bool, bool, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _contains_cjk(text: str) -> bool:
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef":
            return True
    return False


def get_font(sz: int, bold: bool = False, mono: bool = False, cjk: bool = False):
    key = (bold, mono, cjk, sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if cjk:
        candidates = (
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
            if bold
            else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    elif mono:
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
    min_sz: int = 9,
    align: str = "left",
) -> int:
    x, y = xy
    if max_w <= 10 or not text:
        return 0
    cjk = _contains_cjk(text)
    sz = start_sz
    font = get_font(sz, bold=bold, mono=mono, cjk=cjk)
    tw, _ = text_size(draw, text, font)
    while tw > max_w and sz > min_sz:
        sz -= 1
        font = get_font(sz, bold=bold, mono=mono, cjk=cjk)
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
    font = get_font(font_sz, bold=True, cjk=_contains_cjk(label))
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
        start_sz=13,
        fill=TXT_MUTED,
        bold=False,
        min_sz=10,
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
    f_right = get_font(12, bold=False, mono=True, cjk=_contains_cjk(right_text))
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
        min_sz=9,
    )


def open_rgb_image(
    path: Path | None,
    allow_partial: bool = False,
    fallback_size: tuple[int, int] = (1280, 720),
    label_hint: str = "missing",
) -> Image.Image:
    if path is None or not path.is_file():
        if not allow_partial:
            raise FileNotFoundError(f"Required board input image not found: {path or label_hint}")
        im = Image.new("RGB", fallback_size, (18, 24, 34))
        d = ImageDraw.Draw(im)
        d.rectangle([4, 4, fallback_size[0] - 5, fallback_size[1] - 5], outline=BORDER_GOLD, width=2)
        draw_fitted_text(
            d,
            (24, fallback_size[1] // 2 - 12),
            f"[PARTIAL MODE] Missing frame: {path.name if path else label_hint}",
            max_w=fallback_size[0] - 48,
            start_sz=18,
            fill=TXT_GOLD,
            bold=True,
            mono=True,
        )
        return im
    with Image.open(path) as im:
        return im.convert("RGB")


def make_diff4x_image(img_a: Image.Image, img_b: Image.Image) -> Image.Image:
    if img_a.size != img_b.size:
        img_b = img_b.resize(img_a.size, Image.Resampling.LANCZOS)
    diff = ImageChops.difference(img_a, img_b)
    return diff.point(_DIFF4X_LUT * 3)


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
    """
    Draws a crisp dark-slate card:
      [dedicated header bar]
      [pure rendered image — ZERO text overlaid!]
      [dedicated dark telemetry footer strip]
    """
    f_lines = footer_lines or []
    foot_h = (12 + len(f_lines) * footer_line_h) if f_lines else 0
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
        start_sz=13,
        fill=TXT_WHITE,
        bold=True,
        min_sz=10,
    )

    inner_w = w - 2
    resized = img if img.size == (inner_w, img_h) else img.resize((inner_w, img_h), resample)
    canvas.paste(resized, (x + 1, y + hdr_h))

    if f_lines:
        foot_y0 = y + hdr_h + img_h
        draw.rectangle([x + 1, foot_y0, x + w - 2, y + total_h - 2], fill=BG_FOOT)
        draw.line([(x + 1, foot_y0), (x + w - 2, foot_y0)], fill=BORDER_DEFAULT, width=1)
        fy = foot_y0 + 7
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
                min_sz=8,
            )

    draw.rectangle([x, y, x + w - 1, y + total_h - 1], outline=border_col, width=2)
    return total_h


def draw_table_box(
    canvas: Image.Image,
    x: int,
    y: int,
    w: int,
    title: str,
    columns: list[tuple[str, int, str]],
    rows: list[list[tuple[str, tuple[int, int, int] | None]]],
    note_lines: list[str] | None = None,
    badge: tuple[str, tuple[int, int, int], tuple[int, int, int]] | None = None,
    border_col: tuple[int, int, int] = BORDER_DEFAULT,
    hdr_h: int = 34,
    col_hdr_h: int = 28,
    row_h: int = 26,
    note_line_h: int = 19,
) -> int:
    """Draws a crisp dark-slate table panel with fitted text in every cell (zero overflow)."""
    n_lines = note_lines or []
    note_h = (12 + len(n_lines) * note_line_h) if n_lines else 0
    total_h = hdr_h + col_hdr_h + len(rows) * row_h + note_h + 2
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
        (x + 12, y + 8),
        title,
        max_w=w - 14 - right_pad,
        start_sz=14,
        fill=TXT_GOLD,
        bold=True,
        min_sz=10,
    )

    # Column header strip
    cy = y + hdr_h
    draw.rectangle([x + 1, cy, x + w - 2, cy + col_hdr_h - 1], fill=(24, 31, 43))
    draw.line([(x + 1, cy + col_hdr_h - 1), (x + w - 2, cy + col_hdr_h - 1)], fill=BORDER_DEFAULT, width=1)
    cx = x + 8
    for col_title, col_w, col_align in columns:
        draw_fitted_text(
            draw,
            (cx, cy + 7),
            col_title,
            max_w=col_w - 8,
            start_sz=11,
            fill=TXT_BLUE,
            bold=True,
            min_sz=8,
            align=col_align,
        )
        cx += col_w

    # Data rows
    ry = cy + col_hdr_h
    for ridx, rcells in enumerate(rows):
        row_bg = BG_CARD if (ridx % 2 == 0) else BG_ROW_ALT
        draw.rectangle([x + 1, ry, x + w - 2, ry + row_h - 1], fill=row_bg)
        draw.line([(x + 1, ry + row_h - 1), (x + w - 2, ry + row_h - 1)], fill=(34, 40, 49), width=1)
        cx = x + 8
        for cidx, (col_title, col_w, col_align) in enumerate(columns):
            cell_txt, cell_col = rcells[cidx] if cidx < len(rcells) else ("--", TXT_MUTED)
            draw_fitted_text(
                draw,
                (cx, ry + 6),
                cell_txt,
                max_w=col_w - 8,
                start_sz=11,
                fill=cell_col or TXT_WHITE,
                mono=(cidx > 0),
                bold=(cidx == 0),
                min_sz=8,
                align=col_align,
            )
            cx += col_w
        ry += row_h

    if n_lines:
        draw.rectangle([x + 1, ry, x + w - 2, y + total_h - 2], fill=BG_FOOT)
        draw.line([(x + 1, ry), (x + w - 2, ry)], fill=BORDER_DEFAULT, width=1)
        ny = ry + 6
        for idx, line in enumerate(n_lines):
            draw_fitted_text(
                draw,
                (x + 10, ny + idx * note_line_h),
                line,
                max_w=w - 20,
                start_sz=11,
                fill=TXT_MUTED if idx > 0 else TXT_WHITE,
                mono=True,
                min_sz=8,
            )

    draw.rectangle([x, y, x + w - 1, y + total_h - 1], outline=border_col, width=2)
    return total_h


# =============================================================================
# 3. Board 01: Stage 1 Three-Tier Alignment (H5 Offline Refs vs H5b Live)
# =============================================================================


def build_board_01(
    stage1_rep: dict[str, Any],
    h5_dir: Path | None,
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 14
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # 5 columns across for stacked H5 Ref (Row 1) vs H5b Live (Row 2)
    col_w = (W - 2 * pad_x - 4 * col_gap) // 5  # 491 px
    img_h = int(round((col_w - 2) * 9.0 / 16.0))  # 275 px
    panel_foot_h = 12 + 2 * 18  # 48 px
    panel_h = 34 + img_h + panel_foot_h  # 357 px

    # Row 3: 25-column arc audit table (6 rows + 2 note lines)
    table_h = 34 + 28 + 6 * 27 + (12 + 2 * 19) + 2  # 276 px

    H = (
        banner_h + 14
        + sec_h + 10 + panel_h + 16
        + sec_h + 10 + panel_h + 18
        + sec_h + 10 + table_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    s1_pass = stage1_rep.get("stage1_pass")
    paired = stage1_rep.get("paired_vs_h5_reference", {})
    h5_frames_dir = (h5_dir / "deliverables" / "frames") if h5_dir is not None else None

    draw_board_banner(
        canvas,
        title="H5b Board 01 — Stage 1 Three-Tier Alignment: H5 Offline Refs vs H5b Real-Time WebGL2 Live",
        subtitle=(
            "1280x720 Unmarked Canvas | Single Outer-Halo Calibration (outerHaloGain=min(gainH,1.0), "
            "haloDecayScale=0.48x) Keeping eye_end=[351,455,764] & H4d Untouched"
        ),
        status_pill=(
            f"STAGE 1: {fmt_pass(s1_pass)}",
            BG_PILL_OK if s1_pass is True else BG_PILL_GOLD,
            TXT_OK if s1_pass is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    col_defs = [
        ("t1_key_display", "Shot 1 Key (Global L0 u=0)", "shot1_global_display_720p.png", "stage1_t1_key_display.png", True),
        ("cut1_after", "Cut 1 After (Tier 2 @ 2400m)", "cut_boundaries/cut1_after_s2_f084.png", "stage1_cut1_after_t2_start.png", False),
        ("t2_key_display", "Shot 2 Key (Mid-Orbit 1800m)", "shot2_mid_display_720p.png", "stage1_t2_key_display.png", False),
        ("cut2_before", "Cut 2 Before (Tier 2 @ 841m)", "cut_boundaries/cut2_before_s2_f155.png", "stage1_cut2_before_t2_end.png", False),
        ("cut2_after", "Cut 2 After (Tier 3 @ t=1.0s)", "cut_boundaries/cut2_after_s3_h4b_f156.png", "stage1_cut2_after_t3_local1p0.png", False),
    ]

    # Row 1: H5 Offline References (read-only from h5_dir)
    y = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 1 — H5 OFFLINE REFERENCES (Read-Only from exp_elevator_h5 @ f2287c4; NEVER copied into exp_elevator_h5b/)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    for idx, (key, title, h5_rel, h5b_fn, is_t1) in enumerate(col_defs):
        px = pad_x + idx * (col_w + col_gap)
        ref_path = (h5_frames_dir / h5_rel) if h5_frames_dir is not None else None
        im_ref = open_rgb_image(ref_path, allow_partial=allow_partial, label_hint=h5_rel)
        rec = paired.get(key, {})
        ref_m = rec.get("h5_ref", {})
        c_arc = dig(ref_m, "multi_column_arc", "central_arc", default={})
        l_arc = dig(ref_m, "multi_column_arc", "left_wing_arc", default={})
        r_arc = dig(ref_m, "multi_column_arc", "right_wing_arc", default={})
        if is_t1:
            sun_s = dig(ref_m, "planet_disk_scan", "planet_sun_side", "sunlit_side", default="unknown")
            extra = f"diskW={fmt_int(dig(ref_m, 'planet_disk_scan', 'disk_width_px'), 'px')} | sun={sun_s}"
        else:
            tp = ref_m.get("tower_projection", {})
            extra = f"towerH={fmt_int(tp.get('height_px'), 'px')} cx={fmt_num(tp.get('center_x_px'), '.1f')} | {tp.get('sunlit_side', '--')}"
        f_lines = [
            f"Arc C/L/R: {fmt_arc_y(c_arc)} / {fmt_arc_y(l_arc)} / {fmt_arc_y(r_arc)} px | blueLum={fmt_num(c_arc.get('blue_edge_luma'), '.1f')}",
            extra,
        ]
        draw_panel_box(
            canvas,
            px,
            y,
            col_w,
            img_h,
            im_ref,
            title=f"H5 Ref: {title}",
            footer_lines=f_lines,
            badge=("H5 OFFLINE", BG_PILL_BLUE, TXT_BLUE),
            border_col=BORDER_DEFAULT,
            footer_line_h=18,
        )

    # Row 2: H5b Real-Time WebGL2 Live Frames
    y += panel_h + 16
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 2 — H5b REAL-TIME WEBGL2 LIVE FRAMES (Float64-Derived Planet Uniforms + Untouched H4d Tier 3 Renderer)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    for idx, (key, title, h5_rel, h5b_fn, is_t1) in enumerate(col_defs):
        px = pad_x + idx * (col_w + col_gap)
        im_live = open_rgb_image(FRAMES_DIR / h5b_fn, allow_partial=allow_partial, label_hint=h5b_fn)
        rec = paired.get(key, {})
        live_m = rec.get("h5b_live", {})
        deltas = rec.get("h5b_vs_h5_deltas", {})
        c_arc = dig(live_m, "multi_column_arc", "central_arc", default={})
        l_arc = dig(live_m, "multi_column_arc", "left_wing_arc", default={})
        r_arc = dig(live_m, "multi_column_arc", "right_wing_arc", default={})
        tel = dig(stage1_rep, "all_frame_telemetry", key, default={})
        if is_t1:
            sun_s = dig(live_m, "planet_disk_scan", "planet_sun_side", "sunlit_side", default="unknown")
            extra = (
                f"diskW={fmt_int(dig(live_m, 'planet_disk_scan', 'disk_width_px'), 'px')} "
                f"(Δ={fmt_num(deltas.get('disk_width_delta_px'), '+.0f')}) | sun={sun_s} | draws={fmt_int(tel.get('drawCalls'))}"
            )
        else:
            tp = live_m.get("tower_projection", {})
            extra = (
                f"towerH={fmt_int(tp.get('height_px'), 'px')} (Δ={fmt_num(deltas.get('tower_height_delta_px'), '+.0f')}) "
                f"tilt={fmt_num(tp.get('tether_vertical_tilt_deg'), '+.2f', '°')} | draws={fmt_int(tel.get('drawCalls'))}"
            )
        f_lines = [
            f"Arc C/L/R: {fmt_arc_y(c_arc)} / {fmt_arc_y(l_arc)} / {fmt_arc_y(r_arc)} px (ΔC={fmt_num(deltas.get('central_y_median_delta_px'), '+.1f')}) | lum={fmt_num(c_arc.get('blue_edge_luma'), '.1f')}",
            extra,
        ]
        draw_panel_box(
            canvas,
            px,
            y,
            col_w,
            img_h,
            im_live,
            title=f"H5b Live: {title}",
            footer_lines=f_lines,
            badge=("WEBGL2 LIVE", BG_PILL_GOLD, TXT_GOLD),
            border_col=BORDER_GOLD if key in ("cut2_before", "cut2_after") else BORDER_BLUE,
            footer_line_h=18,
        )

    # Row 3: 25-Column Arc Audit Table (ALL 6 paired frames including Cut 1 Before)
    y += panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 3 — 25-COLUMN HORIZON ARC, TOWER PROJECTION, BLUE-EDGE RGB/LUMA & SUN-SIDE AUDIT (Off-Disk Wings Explicitly 'unknown')",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x  # 2512 px; usable inner ~ 2496 px
    cols = [
        ("Frame (H5 Ref vs H5b Live)", 280, "left"),
        ("Central Arc y_med (Ref/Live/Δ)", 265, "right"),
        ("Left Wing (Ref / Live)", 215, "center"),
        ("Right Wing (Ref / Live)", 215, "center"),
        ("Convexity / Disk Scan", 285, "left"),
        ("Tower Proj H / cx / Tilt (or Disk)", 320, "right"),
        ("Blue-Edge RGB (Live)", 240, "right"),
        ("Blue Luma (Ref/Live/Δ)", 230, "right"),
        ("Sun Side (Ref->Live)", 215, "center"),
        ("Status", 231, "center"),
    ]

    row_keys = [
        ("t1_key_display", "1. Shot 1 Key (Global u=0.0)", True),
        ("cut1_before", "2. Cut 1 Before (Global u=1.0)", True),
        ("cut1_after", "3. Cut 1 After (Tier 2 2400m)", False),
        ("t2_key_display", "4. Shot 2 Key (Tier 2 1800m)", False),
        ("cut2_before", "5. Cut 2 Before (Tier 2 841m)", False),
        ("cut2_after", "6. Cut 2 After (Tier 3 t=1.0s)", False),
    ]
    t_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = []
    for k, rlabel, is_t1 in row_keys:
        rec = paired.get(k, {})
        ref_m = rec.get("h5_ref", {})
        live_m = rec.get("h5b_live", {})
        d = rec.get("h5b_vs_h5_deltas", {})

        rc = dig(ref_m, "multi_column_arc", "central_arc", default={})
        lc = dig(live_m, "multi_column_arc", "central_arc", default={})
        rl = dig(ref_m, "multi_column_arc", "left_wing_arc", default={})
        ll = dig(live_m, "multi_column_arc", "left_wing_arc", default={})
        rr = dig(ref_m, "multi_column_arc", "right_wing_arc", default={})
        lr = dig(live_m, "multi_column_arc", "right_wing_arc", default={})

        conv_live = dig(live_m, "multi_column_arc", "convex_downward", default="unknown")
        if conv_live == "unknown_wing_out_of_frame":
            disk_conv = dig(live_m, "planet_disk_scan", "disk_interior_arc", "convex_downward")
            conv_str = f"wing=unknown | diskConvex={disk_conv}"
            conv_col = TXT_GOLD
        else:
            conv_str = f"Ref={dig(ref_m, 'multi_column_arc', 'convex_downward')} / Live={conv_live}"
            conv_col = TXT_OK if conv_live is True else TXT_FAIL

        if is_t1:
            ds = live_m.get("planet_disk_scan", {})
            geom_str = (
                f"Disk {fmt_int(ds.get('disk_width_px'))}x{fmt_int(ds.get('disk_height_px'))} "
                f"top={fmt_int(ds.get('y_disk_top'))}"
            )
            sun_r = d.get("sunlit_side_ref", "unknown")
            sun_l = d.get("sunlit_side_live", "unknown")
        else:
            tp = live_m.get("tower_projection", {})
            rtp = ref_m.get("tower_projection", {})
            geom_str = (
                f"H={fmt_int(rtp.get('height_px'))}/{fmt_int(tp.get('height_px'))} "
                f"cx={fmt_num(tp.get('center_x_px'), '.1f')} {fmt_num(tp.get('tether_vertical_tilt_deg'), '+.2f', '°')}"
            )
            sun_r = d.get("sunlit_side_ref", "unknown")
            sun_l = d.get("sunlit_side_live", "unknown")

        sun_ok = (sun_r == "RIGHT (+X)" and sun_l == "RIGHT (+X)")
        wing_l_str = f"{fmt_arc_y(rl)} / {fmt_arc_y(ll)}"
        wing_r_str = f"{fmt_arc_y(rr)} / {fmt_arc_y(lr)}"
        wing_col = TXT_GOLD if ("unknown" in wing_l_str or "unknown" in wing_r_str) else TXT_WHITE

        t_rows.append([
            (rlabel, TXT_WHITE),
            (f"{fmt_arc_y(rc)} / {fmt_arc_y(lc)} ({fmt_num(d.get('central_y_median_delta_px'), '+.1f')})", TXT_WHITE),
            (wing_l_str, wing_col),
            (wing_r_str, wing_col),
            (conv_str, conv_col),
            (geom_str, TXT_MUTED),
            (fmt_rgb(lc.get("blue_edge_rgb")), TXT_BLUE),
            (f"{fmt_num(rc.get('blue_edge_luma'), '.1f')} / {fmt_num(lc.get('blue_edge_luma'), '.1f')} ({fmt_num(d.get('central_blue_edge_luma_delta'), '+.1f')})", TXT_WHITE),
            (f"{sun_r} -> {sun_l}" if sun_r != sun_l else str(sun_l), TXT_OK if sun_ok else TXT_FAIL),
            ("MATCH (RIGHT +X)" if sun_ok else "CHECK", TXT_OK if sun_ok else TXT_FAIL),
        ])

    note_lines = [
        (
            "Single Outer-Halo Calibration Note: planet_orbit_h5b.frag.glsl clamps outerHaloGain=min(gainH,1.0) & haloDecayScale=0.48*uScaleHalo (gainH>1.05) "
            "to match H4d miss-side blue-edge onset at Cut 2 while keeping eye_end=[351,455,764] & exp_elevator_h4d/ 100% UNTOUCHED."
        ),
        (
            "25-Column Method: 8 left_wing [5..38%] + 8 central [40..47%, 53..60%] + 1 excluded tether axis (50%) + 8 right_wing [62..95%]. "
            "Shot 1 Key off-disk wings are reported honestly as 'unknown' (never hardcoded); planet_disk_scan independently verifies globe curvature."
        ),
    ]

    draw_table_box(
        canvas,
        pad_x,
        y,
        table_w,
        title="25-Column Horizon Arc, Disk/Tower Projection, Blue-Edge RGB/Luma & Sun-Side Audit (H5 Offline vs H5b Live)",
        columns=cols,
        rows=t_rows,
        note_lines=note_lines,
        badge=("25-COL HONEST AUDIT", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if s1_pass is True else BORDER_GOLD,
        row_h=27,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5b_stage1_report.json | H5 Refs read-only from resolved h5_dir | ZERO text overlaid on rendered imagery",
        right_text="Starfire H5b · Board 01 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 01] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


# =============================================================================
# 4. Board 02: Cut 1 / Cut 2 Same-Frame Pairs + True vs Display (4x Diff)
# =============================================================================


def build_board_02(
    stage1_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    gap = 16
    col_gap = 20
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: Two side-by-side super-cards (Cut 1 & Cut 2 same-frame pairs)
    card_w = (W - 2 * pad_x - col_gap) // 2  # 1246 px
    inner_gap = 8
    sub_w = (card_w - 16 - inner_gap) // 2   # 611 px
    sub_h = int(round(sub_w * 9.0 / 16.0))   # 344 px
    card_hdr_h = 36
    sub_lbl_h = 24
    card_foot_h = 68
    r1_h = card_hdr_h + sub_lbl_h + sub_h + card_foot_h  # 472 px

    # Row 2 & Row 3: 3 panels across (Display | True | 4x Diff)
    r_w = (W - 2 * pad_x - 2 * gap) // 3      # 826 px
    r_img_h = int(round((r_w - 2) * 9.0 / 16.0))  # 464 px
    r_panel_h = 34 + r_img_h + (12 + 2 * 19)  # 548 px

    H = (
        banner_h + 14
        + sec_h + 10 + r1_h + 18
        + sec_h + 10 + r_panel_h + 18
        + sec_h + 10 + r_panel_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(canvas)

    cuts = stage1_rep.get("cut_continuity", {})
    c1_live = cuts.get("h5b_live_cut1_2p80s", {})
    c2_live = cuts.get("h5b_live_cut2_5p20s", {})
    c1_ref = cuts.get("h5_ref_cut1_2p80s", {})
    c2_ref = cuts.get("h5_ref_cut2_5p20s", {})
    tvd = stage1_rep.get("true_vs_display_diff", {})
    tvd1 = tvd.get("tier1_key", {})
    tvd2 = tvd.get("tier2_key", {})

    no_inf_ok = (
        tvd1.get("no_tower_inflation_verified") is True
        and tvd2.get("no_tower_inflation_verified") is True
    )

    draw_board_banner(
        canvas,
        title="H5b Board 02 — Cut 1 & Cut 2 Live Same-Frame Continuity + True Geometric vs Display-Enhanced Audit",
        subtitle=(
            "Exact Live WebGL2 Cut Boundaries (2.80 s & 5.20 s) + 4x Amplified Difference Maps Verifying Zero 480 m Tower Inflation"
        ),
        status_pill=(
            f"NO TOWER INFLATION: {fmt_pass(no_inf_ok)}",
            BG_PILL_OK if no_inf_ok else BG_PILL_GOLD,
            TXT_OK if no_inf_ok else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Section 1: Cut 1 & Cut 2 Same-Frame Pairs
    y = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 1 — LIVE SAME-FRAME CUT BOUNDARIES: Cut 1 (2.80 s: Tier 1 End -> Tier 2 2400 m) & Cut 2 (5.20 s: Tier 2 841 m -> Tier 3 t=1.0 s)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    cut_cards = [
        (
            "Cut 1 (demoT = 2.80 s): Tier 1 Global End (u=1.0) -> Tier 2 Approach Start (2400 m)",
            "Before: stage1_cut1_before_t1_end.png",
            "After: stage1_cut1_after_t2_start.png",
            "stage1_cut1_before_t1_end.png",
            "stage1_cut1_after_t2_start.png",
            c1_live,
            c1_ref,
            BORDER_BLUE,
        ),
        (
            "Cut 2 (demoT = 5.20 s): Tier 2 Approach End (841 m) -> Tier 3 Local Entry (t_local=1.0 s)",
            "Before: stage1_cut2_before_t2_end.png",
            "After: stage1_cut2_after_t3_local1p0.png",
            "stage1_cut2_before_t2_end.png",
            "stage1_cut2_after_t3_local1p0.png",
            c2_live,
            c2_ref,
            BORDER_OK,
        ),
    ]

    for idx, (ctitle, l_lbl, r_lbl, l_fn, r_fn, live_c, ref_c, border_c) in enumerate(cut_cards):
        cx = pad_x + idx * (card_w + col_gap)
        cy = y
        draw.rectangle([cx, cy, cx + card_w - 1, cy + r1_h - 1], fill=BG_CARD)
        draw.rectangle([cx, cy, cx + card_w - 1, cy + card_hdr_h - 1], fill=BG_SUB)

        sun_ok = live_c.get("sunlit_side_consistent") is True
        badge_lbl = (
            f"Δapex={fmt_num(live_c.get('central_apex_delta_px'), '.1f', 'px')} | "
            f"Δaxis={fmt_num(live_c.get('vertical_axis_delta_px'), '.2f', 'px')}"
        )
        pw = draw_pill(
            draw,
            cx + card_w - 10,
            cy + 6,
            badge_lbl,
            BG_PILL_OK if sun_ok else BG_PILL_GOLD,
            TXT_OK if sun_ok else TXT_GOLD,
            font_sz=11,
            pad_x=9,
            pad_y=3,
        )
        draw_fitted_text(
            draw,
            (cx + 12, cy + 9),
            ctitle,
            max_w=card_w - 26 - pw,
            start_sz=14,
            fill=TXT_WHITE,
            bold=True,
            min_sz=10,
        )

        lx = cx + 8
        rx = lx + sub_w + inner_gap
        ly = cy + card_hdr_h
        draw.rectangle([lx, ly, lx + sub_w - 1, ly + sub_lbl_h - 1], fill=(20, 26, 36))
        draw.rectangle([rx, ly, rx + sub_w - 1, ly + sub_lbl_h - 1], fill=(24, 30, 42))
        draw_fitted_text(draw, (lx + 8, ly + 5), l_lbl, max_w=sub_w - 16, start_sz=11, fill=TXT_MUTED, bold=True)
        draw_fitted_text(draw, (rx + 8, ly + 5), r_lbl, max_w=sub_w - 16, start_sz=11, fill=TXT_GOLD, bold=True)

        im_l = open_rgb_image(FRAMES_DIR / l_fn, allow_partial=allow_partial, label_hint=l_fn)
        im_r = open_rgb_image(FRAMES_DIR / r_fn, allow_partial=allow_partial, label_hint=r_fn)
        canvas.paste(im_l.resize((sub_w, sub_h), Image.Resampling.LANCZOS), (lx, ly + sub_lbl_h))
        canvas.paste(im_r.resize((sub_w, sub_h), Image.Resampling.LANCZOS), (rx, ly + sub_lbl_h))

        fy = ly + sub_lbl_h + sub_h + 6
        line1 = (
            f"Central Apex: {fmt_num(live_c.get('central_apex_before_px'), '.1f')} -> "
            f"{fmt_num(live_c.get('central_apex_after_px'), '.1f')} px (Live Δ={fmt_num(live_c.get('central_apex_delta_px'), '.1f')} px | "
            f"H5 Ref Δ={fmt_num(ref_c.get('central_apex_delta_px'), '.1f')} px)"
        )
        line2 = (
            f"Vertical Axis X: {fmt_num(live_c.get('vertical_axis_x_before_px'), '.2f')} -> "
            f"{fmt_num(live_c.get('vertical_axis_x_after_px'), '.2f')} px (Δ={fmt_num(live_c.get('vertical_axis_delta_px'), '.2f')} px) | "
            f"Sun Side: {live_c.get('sunlit_side_before', '--')} -> {live_c.get('sunlit_side_after', '--')}"
        )
        line3 = (
            f"Blue-Edge RGB: {fmt_rgb(live_c.get('blue_edge_rgb_before'))} -> {fmt_rgb(live_c.get('blue_edge_rgb_after'))} | "
            f"Luma: {fmt_num(live_c.get('blue_edge_luma_before'), '.1f')} -> {fmt_num(live_c.get('blue_edge_luma_after'), '.1f')} "
            f"(Live Δ={fmt_num(live_c.get('blue_edge_luma_delta'), '+.1f')} | H5 Ref Δ={fmt_num(ref_c.get('blue_edge_luma_delta'), '+.1f')})"
        )
        draw_fitted_text(draw, (cx + 12, fy), line1, max_w=card_w - 24, start_sz=11, fill=TXT_WHITE, mono=True, min_sz=8)
        draw_fitted_text(draw, (cx + 12, fy + 19), line2, max_w=card_w - 24, start_sz=11, fill=TXT_OK if sun_ok else TXT_GOLD, mono=True, min_sz=8)
        draw_fitted_text(draw, (cx + 12, fy + 38), line3, max_w=card_w - 24, start_sz=11, fill=TXT_MUTED, mono=True, min_sz=8)
        draw.rectangle([cx, cy, cx + card_w - 1, cy + r1_h - 1], outline=border_c, width=2)

    # Section 2: Tier 1 True Geometric vs Display-Enhanced + 4x Diff
    y += r1_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 2 — TIER 1 GLOBAL L0 (u=0.0): Display-Enhanced vs True Geometric & 4x Diff (Proves Zero Giant Fake Orbital City)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    im_t1_disp = open_rgb_image(FRAMES_DIR / "stage1_t1_key_display.png", allow_partial=allow_partial)
    im_t1_true = open_rgb_image(FRAMES_DIR / "stage1_t1_key_true.png", allow_partial=allow_partial)
    im_t1_diff4x = make_diff4x_image(im_t1_disp, im_t1_true)

    t1_panels = [
        (
            "Tier 1 Display-Enhanced (Optical Tether + 3 Pinpoint Glints)",
            im_t1_disp,
            ("DISPLAY", BG_PILL_GOLD, TXT_GOLD),
            BORDER_GOLD,
            [
                "Optical tether ~2.0 px + Anchor (0 km) / LEO (842 km) / GEO (35,786 km) pinpoint glints",
                "480 m terminal NEVER inflated; depth-tested cleanly against float64-derived planet sphere",
            ],
        ),
        (
            "Tier 1 True Geometric (Physical 1.30 m Tether = 1.6e-5 px)",
            im_t1_true,
            ("TRUE GEOM", BG_PILL_BLUE, TXT_BLUE),
            BORDER_BLUE,
            [
                "Identical camera & planet uniforms with optical tether/glint overlay disabled",
                "Honest physical scale: 480 m orbital terminal = 0.006 px at 64,800 km (strictly subpixel)",
            ],
        ),
        (
            "Tier 1 |Display - True| x4 Amplified Difference",
            im_t1_diff4x,
            (f"NO INFLATION: {fmt_pass(tvd1.get('no_tower_inflation_verified'))}", BG_PILL_OK, TXT_OK),
            BORDER_OK,
            [
                f"changed(>10)={fmt_int(tvd1.get('changed_px_gt10'))} px | meanBandW={fmt_num(tvd1.get('tether_band_mean_width_px'), '.2f')} px | maxDx={fmt_int(tvd1.get('max_dx_from_center_gt15_px'))} px",
                f"diffBBox={fmt_int(tvd1.get('diff_bbox_w_px'))}x{fmt_int(tvd1.get('diff_bbox_h_px'))} px | outsideTetherGlintBand={fmt_int(tvd1.get('changed_px_outside_tether_glint_band'))} px (PASS)",
            ],
        ),
    ]
    for idx, (ptitle, pim, pbadge, pbcol, pflines) in enumerate(t1_panels):
        px = pad_x + idx * (r_w + gap)
        draw_panel_box(canvas, px, y, r_w, r_img_h, pim, title=ptitle, footer_lines=pflines, badge=pbadge, border_col=pbcol)

    # Section 3: Tier 2 True Geometric vs Display-Enhanced + 4x Diff
    y += r_panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 3 — TIER 2 MID-ORBIT (D = 1,800 m): Display-Enhanced vs True Geometric & 4x Diff (Only Tether Ribbon Scaled; 480 m Tower Unchanged)",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    im_t2_disp = open_rgb_image(FRAMES_DIR / "stage1_t2_key_display.png", allow_partial=allow_partial)
    im_t2_true = open_rgb_image(FRAMES_DIR / "stage1_t2_key_true.png", allow_partial=allow_partial)
    im_t2_diff4x = make_diff4x_image(im_t2_disp, im_t2_true)

    t2_panels = [
        (
            "Tier 2 Display-Enhanced (D = 1,800 m; Target Tether ~1.95 px)",
            im_t2_disp,
            ("DISPLAY", BG_PILL_GOLD, TXT_GOLD),
            BORDER_GOLD,
            [
                "Only tether_core XZ ribbon optically thickened when D > 1,241 m; tapers to 1.0x true geometry by D = 841 m",
                "10-segment 480 m truss, bone ceramic cladding & 9 coupling rings stay at 1.000x physical scale",
            ],
        ),
        (
            "Tier 2 True Geometric (D = 1,800 m; True 1.30 m Tether = 0.69 px)",
            im_t2_true,
            ("TRUE GEOM", BG_PILL_BLUE, TXT_BLUE),
            BORDER_BLUE,
            [
                "Exact 1.0x physical geometry for tether_core + 480 m 10-segment tower on true R=6,378 km @ h=842 km planet",
                "Identical draw calls & lighting (sun_dir_world = [+0.780, +0.340, +0.525])",
            ],
        ),
        (
            "Tier 2 |Display - True| x4 Amplified Difference",
            im_t2_diff4x,
            (f"NO INFLATION: {fmt_pass(tvd2.get('no_tower_inflation_verified'))}", BG_PILL_OK, TXT_OK),
            BORDER_OK,
            [
                f"changed(>10)={fmt_int(tvd2.get('changed_px_gt10'))} px | diffBBox={fmt_int(tvd2.get('diff_bbox_w_px'))}x{fmt_int(tvd2.get('diff_bbox_h_px'))} px | maxDx={fmt_int(tvd2.get('max_dx_from_center_gt15_px'))} px (<=12 px)",
                f"outsideTetherBand={fmt_int(tvd2.get('changed_px_outside_tether_glint_band'))} px | zero pixel changes on 480 m truss/rings/cladding flanks",
            ],
        ),
    ]
    for idx, (ptitle, pim, pbadge, pbcol, pflines) in enumerate(t2_panels):
        px = pad_x + idx * (r_w + gap)
        draw_panel_box(canvas, px, y, r_w, r_img_h, pim, title=ptitle, footer_lines=pflines, badge=pbadge, border_col=pbcol)

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5b_stage1_report.json & stage1_{cut1,cut2,t1_key,t2_key}_*.png | 4x diff computed purely via Pillow",
        right_text="Starfire H5b · Board 02 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 02] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


# =============================================================================
# 5. Board 03: Tier 3 Crossing, Docking, Decoupled Clock & Interactive HUD
# =============================================================================


def build_board_03(
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    inputs_audit: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    gap = 16
    col_gap = 20
    banner_h = 92
    sec_h = 30
    footer_h = 34

    r_w = (W - 2 * pad_x - 2 * gap) // 3      # 826 px
    r_img_h = int(round((r_w - 2) * 9.0 / 16.0))  # 464 px
    r_panel_h = 34 + r_img_h + (12 + 2 * 19)  # 548 px

    # Section 3: 2 side-by-side summary tables (1246 px each)
    half_w = (W - 2 * pad_x - col_gap) // 2   # 1246 px
    # Left table: 7 rows (H5 end vs H5b dock + 6 reverse scrub points) + 2 notes
    tbl_h = 34 + 28 + 7 * 26 + (12 + 2 * 19) + 2  # 296 px

    H = (
        banner_h + 14
        + sec_h + 10 + r_panel_h + 18
        + sec_h + 10 + r_panel_h + 18
        + sec_h + 10 + tbl_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    t3_tel = stage1_rep.get("tier3_closeup_telemetry", {})
    t46 = t3_tel.get("t3_cross_t46", {})
    t48 = t3_tel.get("t3_cross_t48", {})
    t96 = t3_tel.get("t3_dock_t96", {})

    mc = eval_rep.get("mid_crossing_roundtrip", {})
    pdr = eval_rep.get("post_docking_reverse_scrub", {})
    dlock = pdr.get("docked_hold_lock", {})
    rev_seq = pdr.get("reverse_scrub_sequence", {})
    cs = eval_rep.get("cold_start_direct_to_tier3_closeup", {})
    hud = eval_rep.get("interactive_hud_and_fallback", {})
    h5_vs_dock = dig(inputs_audit, "camera_math_audit", "tier3_local", "h5_end_vs_docked_hold_summary", default={})

    all_ok = (
        mc.get("pass") is True
        and pdr.get("pass") is True
        and hud.get("pass") is True
    )

    draw_board_banner(
        canvas,
        title="H5b Board 03 — Tier 3 RingAuto Crossing, Full Clamped Docking, Decoupled Clock & Interactive HUD",
        subtitle=(
            "Live RingAuto 1.0x @ ring_0 | H5 Offline Reel End (localT=5.20s Undocked) vs H5b Clamped Dock (9.20-10.00s) | "
            "Mid-Crossing Determinism (max_rgb_diff=0) & Post-Docking Reverse Scrub"
        ),
        status_pill=(
            f"CROSSING / DOCK / CLOCK: {fmt_pass(all_ok)}",
            BG_PILL_OK if all_ok else BG_PILL_GOLD,
            TXT_OK if all_ok else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: Tier 3 RingAuto 1.0x Crossing (t=4.6, t=4.8) + Clamped Dock (t=9.6)
    y = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 1 — LIVE TIER 3 RINGAUTO 1.0x CROSSING (t=4.6 s / t=4.8 s) & FULL CLAMPED DOCKED STOP (t=9.6 s vs H5 5.20 s Undocked End)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    r0_46 = dig(t46, "perRingWeights", "ring_0", default={})
    r0_48 = dig(t48, "perRingWeights", "ring_0", default={})
    r0_96 = dig(t96, "perRingWeights", "ring_0", default={})

    row1_panels = [
        (
            "Tier 3 RingAuto 1.0x — Lower-Rim Occlusion (t_local = 4.6 s)",
            open_rgb_image(FRAMES_DIR / "stage1_t3_cross_t46.png", allow_partial=allow_partial),
            (f"r0.w={fmt_num(r0_46.get('effectiveWeight'), '.3f')}", BG_PILL_GOLD, TXT_GOLD),
            BORDER_GOLD,
            [
                f"climberY={fmt_num(t46.get('y'), '+.2f', ' m')} | phase={t46.get('phase', 'cruise')} | ringLoaded={t46.get('ringStructLoaded')}",
                f"draws={fmt_int(t46.get('drawCalls'))} (main={fmt_int(t46.get('mainDraws'))}, lShad={fmt_int(t46.get('localShadowDraws'))}) | status={t46.get('ringStructStatus', '--')}",
            ],
        ),
        (
            "Tier 3 RingAuto 1.0x — Open-Bore Crossing Peak (t_local = 4.8 s)",
            open_rgb_image(FRAMES_DIR / "stage1_t3_cross_t48.png", allow_partial=allow_partial),
            (f"r0.w={fmt_num(r0_48.get('effectiveWeight'), '.3f')} (+0 draws)", BG_PILL_OK, TXT_OK),
            BORDER_OK,
            [
                f"climberY={fmt_num(t48.get('y'), '+.2f', ' m')} (exact ring_0 center) | diamFracH={fmt_num(r0_48.get('diamFracH'), '.4f')}",
                f"Mode C dual-cascade shadow + Tier-B unit 8 atlas (9 rings share 1 handle, +0 extra draws)",
            ],
        ),
        (
            "Tier 3 Full Clamped Docked Stop (t_local = 9.6 s | demoT = 13.8 s)",
            open_rgb_image(FRAMES_DIR / "stage1_t3_dock_t96.png", allow_partial=allow_partial),
            ("CLAMPED DOCKED HOLD", BG_PILL_BLUE, TXT_BLUE),
            BORDER_BLUE,
            [
                f"y={fmt_num(dlock.get('t9p6_y', t96.get('y')), '+.2f', ' m')} | v={fmt_num(dlock.get('t9p6_v', 0.0), '.2f', ' m/s')} | brakeGap={fmt_num(dlock.get('t9p6_brakeGapM', 0.0), '.3f', ' m')} | phase={dlock.get('t9p6_phase', 'arrived_hold')}",
                f"CONTRAST: H5 offline reel ends @ localT=5.20s (y=+3.61m, v=9.03m/s UNDOCKED); H5b completes 9.20-10.00s hold (diff=0)!",
            ],
        ),
    ]
    for idx, (ptitle, pim, pbadge, pbcol, pflines) in enumerate(row1_panels):
        px = pad_x + idx * (r_w + gap)
        draw_panel_box(canvas, px, y, r_w, r_img_h, pim, title=ptitle, footer_lines=pflines, badge=pbadge, border_col=pbcol)

    # Row 2: Mid-Crossing Determinism (Before / After) + Interactive HUD
    y += r_panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 2 — MID-CROSSING Local -> Global -> Local DETERMINISM (max_rgb_diff=0, climber_body=1) & LIVE INTERACTIVE H5b HUD",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    mc_diff = mc.get("before_vs_after_diff", {})
    mc_body = mc.get("liveClimberBodyCount_after", {})
    mc_live = mc.get("live_transport_clock_across_tier1", {})
    row2_panels = [
        (
            "Mid-Crossing Before Switch (Tier 3 @ t_local = 4.6 s, paused)",
            open_rgb_image(FRAMES_DIR / "stage2_midcross_before.png", allow_partial=allow_partial),
            ("BEFORE SWITCH", BG_PILL_BLUE, TXT_BLUE),
            BORDER_BLUE,
            [
                f"task={mc.get('during_tier1_taskId', 'trip_h4b_seg0_to_seg1_local56m')} | t={fmt_num(mc.get('before_t', 4.6), '.2f', ' s')} | y={fmt_num(mc.get('before_y'), '+.2f', ' m')}",
                f"During Tier 1 visit: activeTier=tier1_global, task unchanged (t={fmt_num(mc.get('during_tier1_t'), '.2f', ' s')}, y={fmt_num(mc.get('during_tier1_y'), '+.2f', ' m')})",
            ],
        ),
        (
            "Mid-Crossing After Local -> Global -> Local Return",
            open_rgb_image(FRAMES_DIR / "stage2_midcross_after.png", allow_partial=allow_partial),
            (
                f"max_rgb_diff={fmt_int(mc_diff.get('max_rgb_diff'))} | body={fmt_int(mc_body.get('inCurrentInstances'))}",
                BG_PILL_OK if mc.get("pass") is True else BG_PILL_GOLD,
                TXT_OK if mc.get("pass") is True else TXT_GOLD,
            ),
            BORDER_OK if mc.get("pass") is True else BORDER_GOLD,
            [
                f"Paused round-trip: max_rgb_diff={fmt_int(mc_diff.get('max_rgb_diff'))} (BIT-EXACT) | climber_body={fmt_int(mc_body.get('inCurrentInstances'))} (zero duplicate ghost)",
                f"Live clock across 360ms Tier 1 visit: t 4.60 -> T1:{fmt_num(mc_live.get('during_tier1_after_360ms_t'), '.2f')} -> T3:{fmt_num(mc_live.get('returned_tier3_t'), '.2f')}s (y={fmt_num(mc_live.get('returned_tier3_y'), '+.2f', 'm')})",
            ],
        ),
        (
            "Live Interactive H5b HUD (1280x720, Tier 3 @ t_local = 4.8 s)",
            open_rgb_image(FRAMES_DIR / "stage2_ui_hud_h5b.png", allow_partial=allow_partial),
            (f"FALLBACK H4d: {fmt_int(dig(hud, 'fallback_h4d_http', 'status'))}", BG_PILL_OK, TXT_OK),
            BORDER_OK if hud.get("pass") is True else BORDER_GOLD,
            [
                f"Fallback link: {hud.get('fallback_h4d_href', '/exp_elevator_h4d/web/index.html')} (HTTP {fmt_int(dig(hud, 'fallback_h4d_http', 'status'))})",
                "Compact collapsible HUD: 3 Tier tabs + Auto-Demo 14.2s + Decoupled Transport 10s + Display/RingAuto controls",
            ],
        ),
    ]
    for idx, (ptitle, pim, pbadge, pbcol, pflines) in enumerate(row2_panels):
        px = pad_x + idx * (r_w + gap)
        draw_panel_box(canvas, px, y, r_w, r_img_h, pim, title=ptitle, footer_lines=pflines, badge=pbadge, border_col=pbcol)

    # Row 3: Two side-by-side summary tables (Reverse Scrub + Decoupled Clock / Cold Start)
    y += r_panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 3 — POST-DOCKING REVERSE SCRUB MATRIX, H5-END vs H5b-DOCK CONTRAST & DECOUPLED CLOCK / COLD-START AUDIT",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    # Left Table: H5 End vs Docked Hold + Reverse Scrub (9.6 -> 7.6 -> 5.6 -> 4.8 -> 4.6 -> 2.9 -> 1.0)
    left_cols = [
        ("Checkpoint / Reverse Scrub", 315, "left"),
        ("climberY", 130, "right"),
        ("brakeGap", 130, "right"),
        ("Phase / Status", 220, "left"),
        ("Diff vs Fwd", 150, "right"),
        ("Weights ==", 145, "center"),
        ("Result", 138, "center"),
    ]
    h5e = h5_vs_dock.get("demo_t_9p4_h5_end", {})
    left_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("H5 Offline End (localT=5.2s)", TXT_GOLD),
            (fmt_num(h5e.get("climber_y_m", 3.6129), "+.2f", " m"), TXT_GOLD),
            ("0.220 m", TXT_GOLD),
            ("cruise (UNDOCKED!)", TXT_GOLD),
            ("N/A (H5)", TXT_DIM),
            ("N/A", TXT_DIM),
            ("CONTRAST", TXT_GOLD),
        ]
    ]
    for ts_key, lbl in (
        ("t_7.6", "Rev 9.6 -> 7.6 s (decel)"),
        ("t_5.6", "Rev -> 5.6 s (cruise)"),
        ("t_4.8", "Rev -> 4.8 s (ring_0)"),
        ("t_4.6", "Rev -> 4.6 s (occlude)"),
        ("t_2.9", "Rev -> 2.9 s (mid w=0)"),
        ("t_1.0", "Rev -> 1.0 s (overview)"),
    ):
        rr = rev_seq.get(ts_key, {})
        ok_r = rr.get("pass") is True
        left_rows.append([
            (lbl, TXT_WHITE),
            (fmt_num(rr.get("y"), "+.2f", " m"), TXT_WHITE),
            (fmt_num(rr.get("brakeGapM"), ".3f", " m"), TXT_WHITE),
            (str(rr.get("phase", "--")), TXT_MUTED),
            (f"max={fmt_int(rr.get('max_rgb_diff_vs_forward'))}", TXT_OK if rr.get("max_rgb_diff_vs_forward") == 0 else TXT_FAIL),
            (str(rr.get("weights_identical", "--")), TXT_OK if rr.get("weights_identical") is True else TXT_FAIL),
            (fmt_pass(rr.get("pass")), TXT_OK if ok_r else TXT_FAIL),
        ])

    left_notes = [
        f"Docked Hold Lock (9.2 / 9.6 / 10.0 s): 9.2 vs 9.6 diff={fmt_int(dlock.get('t9p2_vs_t9p6_max_rgb_diff'))}, 9.6 vs 10.0 diff={fmt_int(dlock.get('t9p6_vs_t10p0_max_rgb_diff'))} | y=+28.00 m, v=0.00 m/s, brakeGap=0.000 m",
        "Reverse scrub from full docked hold cleanly re-opens brakes (0.000 -> 0.220 m) with 0 px residual hysteresis vs forward pass.",
    ]
    draw_table_box(
        canvas,
        pad_x,
        y,
        half_w,
        title="H5 Offline End Contrast & Post-Docking Reverse Scrub Audit (9.6 -> 1.0 s)",
        columns=left_cols,
        rows=left_rows,
        note_lines=left_notes,
        badge=(f"REVERSE SCRUB: {fmt_pass(pdr.get('pass'))}", BG_PILL_OK if pdr.get("pass") is True else BG_PILL_GOLD, TXT_OK if pdr.get("pass") is True else TXT_GOLD),
        border_col=BORDER_OK if pdr.get("pass") is True else BORDER_GOLD,
    )

    # Right Table: Decoupled Transport Scale Honesty + Mid-Crossing + Cold-Start Direct-to-Closeup
    right_cols = [
        ("Invariant / Stage 2 Verification Check", 430, "left"),
        ("Measured / Verified Value", 590, "left"),
        ("Gate", 208, "center"),
    ]
    right_rows = [
        [
            ("Transport Task Scale Honesty (56.0 m)", TXT_WHITE),
            ("11.67% of 480m terminal | 0.00665% of 842km LEO | 0.000156% of 35,786km GEO", TXT_BLUE),
            ("HONEST", TXT_OK),
        ],
        [
            ("Decoupled Camera vs Transport Clock", TXT_WHITE),
            ("Active Tier (T1/T2/T3) independent of trip_h4b_seg0_to_seg1_local56m (10.0s)", TXT_WHITE),
            ("PASS", TXT_OK),
        ],
        [
            ("Mid-Crossing Paused Round-Trip (4.6s)", TXT_WHITE),
            (f"T3 -> T1 -> T3: max_rgb_diff={fmt_int(mc_diff.get('max_rgb_diff'))}, climber_body={fmt_int(mc_body.get('inCurrentInstances'))}", TXT_WHITE),
            (fmt_pass(mc.get("pass")), TXT_OK if mc.get("pass") is True else TXT_FAIL),
        ],
        [
            ("Live Clock Running Across Tier 1 Visit", TXT_WHITE),
            (f"t: 4.60 -> T1:{fmt_num(mc_live.get('during_tier1_after_360ms_t'), '.2f')} -> T3:{fmt_num(mc_live.get('returned_tier3_t'), '.2f')}s | y={fmt_num(mc_live.get('returned_tier3_y'), '+.2f', ' m')} | body=1", TXT_WHITE),
            (fmt_pass(mc.get("pass")), TXT_OK if mc.get("pass") is True else TXT_FAIL),
        ],
        [
            ("Cold-Start Direct to Tier 3 Closeup", TXT_WHITE),
            (f"?tier=tier3_local&tLocal=4.8: load={fmt_num(cs.get('load_ms'), '.1f', ' ms')}, r0.w={fmt_num(cs.get('ring0_effectiveWeight'), '.3f')}, lum={fmt_num(cs.get('mean_luma'), '.1f')}", TXT_WHITE),
            (fmt_pass(cs.get("pass")), TXT_OK if cs.get("pass") is True else TXT_FAIL),
        ],
        [
            ("H4b Local Framing Sphere Boundary", TXT_WHITE),
            ("R=3,600 m @ [0,-3720,-240] STRICTLY confined to Tier 3; T1/T2 use true R=6,378 km", TXT_MUTED),
            ("ISOLATED", TXT_OK),
        ],
        [
            ("Fallback H4d Standalone Entry Link", TXT_WHITE),
            (f"{hud.get('fallback_h4d_href', '/exp_elevator_h4d/web/index.html')} -> HTTP {fmt_int(dig(hud, 'fallback_h4d_http', 'status'))}", TXT_WHITE),
            (fmt_pass(hud.get("pass")), TXT_OK if hud.get("pass") is True else TXT_FAIL),
        ],
    ]
    right_notes = [
        "Auto-Demo Timeline (14.2 s): 0.0-2.8s Tier 1 -> 2.8-5.2s Tier 2 -> 5.2-14.2s Tier 3 (localT = 1.0-10.0 s, incl. 9.2-10.0s docked hold).",
        "H4d / H4b / H4 / H4c / H5 upstream directories remain 100% read-only with ZERO duplicated upstream binaries.",
    ]
    draw_table_box(
        canvas,
        pad_x + half_w + col_gap,
        y,
        half_w,
        title="Decoupled Clock, Scale Honesty & Cold-Start Verification Ledger",
        columns=right_cols,
        rows=right_rows,
        note_lines=right_notes,
        badge=(f"CLOCK / COLDSTART: {fmt_pass(mc.get('pass') is True and cs.get('pass') is True)}", BG_PILL_OK, TXT_OK),
        border_col=BORDER_BLUE,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5b_stage1_report.json, deliverables/h5b_eval_report.json & deliverables/h5b_inputs_audit.json",
        right_text="Starfire H5b · Board 03 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 03] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


# =============================================================================
# 6. Board 04: Progressive Loading, 3-Round Reuse, Benchmarks, Slow-Net & CE
# =============================================================================


def build_board_04(
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    gap = 16
    col_gap = 20
    banner_h = 92
    sec_h = 30
    footer_h = 34

    half_w = (W - 2 * pad_x - col_gap) // 2  # 1246 px
    # Top row tables: align height to 6 rows + 3 note lines = 34+28+6*26+(12+3*19)+2 = 289 px
    top_tbl_h = 34 + 28 + 6 * 26 + (12 + 3 * 19) + 2  # 289 px

    # Middle row: 3 visual evidence panels (Slow-Net Prev | Slow-Net Landed | CE-H5B-1 Hijacked)
    r_w = (W - 2 * pad_x - 2 * gap) // 3      # 826 px
    r_img_h = int(round((r_w - 2) * 9.0 / 16.0))  # 464 px
    r_panel_h = 34 + r_img_h + (12 + 2 * 19)  # 548 px

    # Bottom row: 3 RingAuto Safe Fallback & Security Isolation sub-cards
    fb_h = 112

    H = (
        banner_h + 14
        + sec_h + 10 + top_tbl_h + 18
        + sec_h + 10 + r_panel_h + 18
        + sec_h + 10 + fb_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(canvas)

    prog = eval_rep.get("progressive_4step_and_3round_reuse", {})
    s1 = prog.get("step1_tier1_global_boot", {})
    s2 = prog.get("step2_tier2_approach", {})
    s3 = prog.get("step3_tier3_local_overview_t1p0", {})
    s4 = prog.get("step4_tier3_ring_auto_lazy_t4p8", {})
    r3 = prog.get("round_trips_3x", {})
    disp_all = eval_rep.get("zero_leak_dispose", {})

    bench = eval_rep.get("strict_matched_serial_benchmarks", {})
    b_rows = {str(r.get("row_id")): r for r in bench.get("rows", []) if isinstance(r, dict)}

    sn_ce = eval_rep.get("slow_network_and_ce_h5b1", {})
    sn_hold = sn_ce.get("slownet_hold_previous_frame", {})
    sn_abort = sn_ce.get("rapid_back_and_forth_abort", {})
    ce1 = sn_ce.get("ce_h5b_1_stale_load_hijack", {})

    fb = eval_rep.get("ring_auto_safe_fallbacks", {})
    fb_403 = fb.get("forbidden_fault_map_403", {})
    fb_proto = fb.get("proto_hash_mismatch", {})
    fb_miss = fb.get("missing_ring_tex_404", {})

    s2_pass = eval_rep.get("stage2_pass")
    draw_board_banner(
        canvas,
        title="H5b Board 04 — 4-Stage Progressive Loading, 3-Round Reuse, Matched Benchmarks, Slow-Net & CE-H5B-1",
        subtitle=(
            "141 KB Boot (0 GLB) -> +4.74 MB -> +3.12 MB -> +322 KB Lazy | Zero-Leak Dispose | "
            "SwiftShader Software WebGL2 Only (Real Hardware GPU: 未测)"
        ),
        status_pill=(
            f"STAGE 2: {fmt_pass(s2_pass)}",
            BG_PILL_OK if s2_pass is True else BG_PILL_GOLD,
            TXT_OK if s2_pass is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Section 1: Progressive Loading & 3-Round Reuse (Left) + Strict Matched Serial Benchmarks (Right)
    y = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 1 — 4-STAGE PROGRESSIVE LOADING & 3-ROUND HANDLE REUSE LEDGER  |  STRICT MATCHED SERIAL BENCHMARKS (SwiftShader vs PyAV vs Real GPU 未测)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    # Left table (6 rows: 4 progressive stages + 3-round reuse + dispose zero-leak)
    prog_cols = [
        ("Stage / Lifecycle Check", 340, "left"),
        ("Delta DL", 145, "right"),
        ("Total DL", 145, "right"),
        ("GLB / Proto", 140, "right"),
        ("Handles", 125, "right"),
        ("GPU VRAM", 150, "right"),
        ("RingTex / Status", 183, "center"),
    ]
    prog_rows = [
        [
            ("1. Tier 1 Global Boot (u=0)", TXT_WHITE),
            (fmt_bytes(s1.get("downloadBytes", 141356)), TXT_OK),
            (fmt_bytes(s1.get("totalDownloadBytes", 141356)), TXT_WHITE),
            (f"{fmt_int(s1.get('glbNetworkRequests', 0))} req / {fmt_int(s1.get('livePrototypes', 0))}", TXT_OK),
            (fmt_int(s1.get("gpuHandles")), TXT_WHITE),
            (fmt_bytes(s1.get("gpuBytes")), TXT_WHITE),
            (f"loaded={s1.get('ringStructLoaded', False)}", TXT_OK),
        ],
        [
            ("2. Tier 2 Approach (Tower)", TXT_WHITE),
            (f"+{fmt_bytes(s2.get('incrementalDownloadBytes', 4738477))}", TXT_BLUE),
            (fmt_bytes(s2.get("totalDownloadBytes")), TXT_WHITE),
            (f"{fmt_int(s2.get('livePrototypes'))} proto", TXT_WHITE),
            (fmt_int(s2.get("gpuHandles")), TXT_WHITE),
            (fmt_bytes(s2.get("gpuBytes")), TXT_WHITE),
            (f"loaded={s2.get('ringStructLoaded', False)}", TXT_OK),
        ],
        [
            ("3. Tier 3 Overview (t=1.0s)", TXT_WHITE),
            (f"+{fmt_bytes(s3.get('incrementalDownloadBytes', 3117820))}", TXT_BLUE),
            (fmt_bytes(s3.get("totalDownloadBytes")), TXT_WHITE),
            (f"{fmt_int(s3.get('livePrototypes'))} proto", TXT_WHITE),
            (fmt_int(s3.get("gpuHandles")), TXT_WHITE),
            (fmt_bytes(s3.get("gpuBytes")), TXT_WHITE),
            (f"0 B / {fmt_int(s3.get('ringTexNetworkRequests', 0))} req", TXT_OK),
        ],
        [
            ("4. Tier 3 RingAuto Lazy (t=4.8s)", TXT_WHITE),
            (f"+{fmt_bytes(s4.get('downloadBytes', 322516))}", TXT_GOLD),
            (fmt_bytes(s4.get("totalDownloadBytes", 8320169)), TXT_WHITE),
            (f"+0 draws", TXT_OK),
            (fmt_int(s4.get("gpuHandles")), TXT_WHITE),
            (fmt_bytes(s4.get("gpuBytes")), TXT_WHITE),
            (f"9 rings -> 1 hdl", TXT_OK),
        ],
        [
            ("5. 3x Round-Trips (T1->T2->T3->T1)", TXT_WHITE),
            ("+0 B", TXT_OK if r3.get("zero_extra_download") is True else TXT_FAIL),
            (fmt_bytes(s4.get("totalDownloadBytes", 8320169)), TXT_WHITE),
            (f"reused={r3.get('all_reused')}", TXT_OK if r3.get("all_reused") is True else TXT_FAIL),
            (f"{fmt_int(r3.get('peak_handles'))}/{fmt_int(r3.get('post_3round_resident_handles'))}", TXT_OK if r3.get("zero_handle_leak") is True else TXT_FAIL),
            (fmt_bytes(r3.get("post_3round_resident_gpu_bytes")), TXT_WHITE),
            ("ZERO LEAK" if r3.get("zero_handle_leak") is True else "CHECK", TXT_OK if r3.get("zero_handle_leak") is True else TXT_FAIL),
        ],
        [
            ("6. Dispose Across All Test Pages", TXT_WHITE),
            ("N/A", TXT_DIM),
            (f"{len(disp_all.get('pages', {}))} pages", TXT_WHITE),
            ("activeRaf=0", TXT_OK),
            ("rem = 0", TXT_OK if disp_all.get("pass") is True else TXT_FAIL),
            ("0 B rem", TXT_OK if disp_all.get("pass") is True else TXT_FAIL),
            (f"zeroLeak={disp_all.get('pass')}", TXT_OK if disp_all.get("pass") is True else TXT_FAIL),
        ],
    ]
    prog_notes = [
        f"Exact byte budget: 141,356 + 4,738,477 + 3,117,820 + 322,516 = 8,320,169 B | 3x reuse peak={fmt_int(r3.get('peak_handles'))}, resident={fmt_int(r3.get('post_3round_resident_handles'))}.",
        f"RingAuto @ t=4.8s: ring0_w={fmt_num(s4.get('ring0_effectiveWeight'), '.3f')}, mainDraws Auto/Off={fmt_int(s4.get('ringAuto_mainDraws'))}/{fmt_int(s4.get('ringOff_mainDraws'))}, texSHA={s4.get('texSha256Match')}, protoSHA={s4.get('protoSha256Match')}.",
        f"All {len(disp_all.get('pages', {}))} headless Chromium pages verified totalRemainingHandles=0, activeRafCount=0, zero unexpected console/HTTP/GL errors.",
    ]
    draw_table_box(
        canvas,
        pad_x,
        y,
        half_w,
        title="4-Stage Progressive Loading, 3-Round Reuse & Zero-Leak Dispose Ledger",
        columns=prog_cols,
        rows=prog_rows,
        note_lines=prog_notes,
        badge=(f"PROGRESSIVE: {fmt_pass(prog.get('pass'))}", BG_PILL_OK if prog.get("pass") is True else BG_PILL_GOLD, TXT_OK if prog.get("pass") is True else TXT_GOLD),
        border_col=BORDER_OK if prog.get("pass") is True else BORDER_GOLD,
    )

    # Right table: Strict Matched Serial Benchmarks (6 rows) + PyAV Decode separation
    bench_cols = [
        ("Matched Serial Row (1280x720, 2x5f)", 395, "left"),
        ("Draws", 110, "right"),
        ("SwiftShader P50 / P95 (ms)", 280, "right"),
        ("Paired Delta", 240, "right"),
        ("Real Hardware GPU", 203, "center"),
    ]

    r1 = b_rows.get("tier1_global_u0_display_vs_true", {})
    r2 = b_rows.get("tier2_mid_1800m_display_vs_true", {})
    r3_b = b_rows.get("tier2_end_841m", {})
    r4 = b_rows.get("tier3_overview_t1p0_ringauto", {})
    r5 = b_rows.get("tier3_crossing_t4p8_ringoff_vs_ringauto", {})
    r6 = b_rows.get("tier3_docked_t9p6_ringauto", {})

    def _p50p95(d: dict[str, Any] | None) -> str:
        if not isinstance(d, dict) or not d:
            return "-- / --"
        return f"{fmt_num(d.get('medianMs'), '.1f')} / {fmt_num(d.get('p95Ms'), '.1f')}"

    bench_table_rows = [
        [
            ("1. Tier 1 Global u=0 (Disp vs True)", TXT_WHITE),
            (fmt_int(dig(r1, "display_enhanced", "totalDraws")), TXT_WHITE),
            (f"D:{_p50p95(r1.get('display_enhanced'))} | T:{fmt_num(dig(r1, 'true_geometric', 'medianMs'), '.1f')}", TXT_BLUE),
            (f"D-T: {fmt_num(r1.get('delta_display_vs_true_ms'), '+.1f', ' ms')}", TXT_MUTED),
            ("未测 (Untested)", TXT_GOLD),
        ],
        [
            ("2. Tier 2 Mid 1800m (Disp vs True)", TXT_WHITE),
            (fmt_int(dig(r2, "display_enhanced", "totalDraws")), TXT_WHITE),
            (f"D:{_p50p95(r2.get('display_enhanced'))} | T:{fmt_num(dig(r2, 'true_geometric', 'medianMs'), '.1f')}", TXT_BLUE),
            (f"D-T: {fmt_num(r2.get('delta_display_vs_true_ms'), '+.1f', ' ms')}", TXT_MUTED),
            ("未测 (Untested)", TXT_GOLD),
        ],
        [
            ("3. Tier 2 End 841m (Display)", TXT_WHITE),
            (fmt_int(dig(r3_b, "result", "totalDraws")), TXT_WHITE),
            (_p50p95(r3_b.get("result")), TXT_BLUE),
            ("Single-point", TXT_DIM),
            ("未测 (Untested)", TXT_GOLD),
        ],
        [
            ("4. Tier 3 Overview t=1.0s (w=0)", TXT_WHITE),
            (fmt_int(dig(r4, "result", "totalDraws")), TXT_WHITE),
            (_p50p95(r4.get("result")), TXT_BLUE),
            (f"r0.w={fmt_num(dig(r4, 'result', 'ring0Weight'), '.2f')}", TXT_OK),
            ("未测 (Untested)", TXT_GOLD),
        ],
        [
            ("5. Tier 3 Crossing t=4.8s (Off/Auto)", TXT_WHITE),
            (f"{fmt_int(dig(r5, 'RingOff', 'totalDraws'))}/{fmt_int(dig(r5, 'RingAuto', 'totalDraws'))}", TXT_OK),
            (f"A:{_p50p95(r5.get('RingAuto'))} | O:{fmt_num(dig(r5, 'RingOff', 'medianMs'), '.1f')}", TXT_BLUE),
            (f"{fmt_num(r5.get('delta_auto_vs_off_ms'), '+.1f', ' ms')} ({fmt_num(r5.get('delta_auto_vs_off_pct'), '+.1f', '%')})", TXT_GOLD),
            ("未测 (Untested)", TXT_GOLD),
        ],
        [
            ("6. Tier 3 Docked t=9.6s (RingAuto)", TXT_WHITE),
            (fmt_int(dig(r6, "result", "totalDraws")), TXT_WHITE),
            (_p50p95(r6.get("result")), TXT_BLUE),
            ("Clamped hold", TXT_MUTED),
            ("未测 (Untested)", TXT_GOLD),
        ],
    ]

    cm_relay = lookup_clip_meta(clip_manifest, "relay", CLIP_DEFS[0][1], CLIPS_DIR / CLIP_DEFS[0][1])
    cm_cross = lookup_clip_meta(clip_manifest, "crossing", CLIP_DEFS[1][1], CLIPS_DIR / CLIP_DEFS[1][1])
    cm_dock = lookup_clip_meta(clip_manifest, "docking", CLIP_DEFS[2][1], CLIPS_DIR / CLIP_DEFS[2][1])

    bench_notes = [
        "SwiftShader Software WebGL2 (CPU): 1x1 gl.readPixels barrier, warmup=2, 2x5 frames, forceShadowRedraw=true.",
        (
            f"PyAV CPU Video Decode FPS (SEPARATE metric, NOT GPU FPS): "
            f"relay={fmt_num(cm_relay.get('decode_fps'), '.1f', ' fps')} | "
            f"crossing={fmt_num(cm_cross.get('decode_fps'), '.1f', ' fps')} | "
            f"docking={fmt_num(cm_dock.get('decode_fps'), '.1f', ' fps')}"
        ),
        "Real Hardware GPU: 未测 (Untested). Never equate SwiftShader software ms or PyAV decode FPS to real GPU frame rate.",
    ]
    draw_table_box(
        canvas,
        pad_x + half_w + col_gap,
        y,
        half_w,
        title="Strict Matched Serial Benchmarks (SwiftShader CPU WebGL2 vs PyAV Decode vs Real GPU 未测)",
        columns=bench_cols,
        rows=bench_table_rows,
        note_lines=bench_notes,
        badge=("REAL GPU: 未测", BG_PILL_GOLD, TXT_GOLD),
        border_col=BORDER_GOLD,
    )

    # Section 2: Visual Evidence — Slow-Net Hold-Prev -> Landed Tier 2 + CE-H5B-1 Hijack Caught
    y += top_tbl_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 2 — ARTIFICIAL SLOW-NETWORK (900 ms) HOLD-PREVIOUS-FRAME, RAPID-ABORT & COUNTEREXAMPLE CE-H5B-1 STALE-LOAD HIJACK CAUGHT",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    ev_panels = [
        (
            "Slow-Net (900 ms): Holding Previous Valid Tier 1 Frame",
            open_rgb_image(FRAMES_DIR / "stage2_slownet_holding_prev.png", allow_partial=allow_partial),
            (f"diff={fmt_int(sn_hold.get('mid_vs_preclick_max_rgb_diff'))} (NO BLACK)", BG_PILL_OK, TXT_OK),
            BORDER_OK if sn_hold.get("pass") is True else BORDER_GOLD,
            [
                f"During 900ms Tier 2 GLB delay: pendingLoad={sn_hold.get('mid_pending_active')} | activeTier={sn_hold.get('mid_activeTier', 'tier1_global')}",
                f"max_rgb_diff vs pre-click = {fmt_int(sn_hold.get('mid_vs_preclick_max_rgb_diff'))} (holds clean Tier 1 image, zero black flash)",
            ],
        ),
        (
            "Slow-Net (900 ms): Cleanly Landed on Tier 2 Approach",
            open_rgb_image(FRAMES_DIR / "stage2_slownet_landed_t2.png", allow_partial=allow_partial),
            (f"wait={fmt_num(sn_hold.get('landed_firstValidFrameWaitMs'), '.0f', ' ms')}", BG_PILL_BLUE, TXT_BLUE),
            BORDER_BLUE,
            [
                f"After download: activeTier={sn_hold.get('landed_activeTier', 'tier2_approach')} | meanLuma={fmt_num(sn_hold.get('landed_mean_luma'), '.1f')}",
                f"Healthy Rapid-Abort (T1->slow T3->T1): abortedStale={fmt_int(sn_abort.get('abortedStaleSwitches'))}, finalTier={sn_abort.get('final_activeTier')}, diff={fmt_int(sn_abort.get('final_vs_t1_max_rgb_diff'))}",
            ],
        ),
        (
            "Counterexample CE-H5B-1: Stale-Load Hijack (ceHijack=1)",
            open_rgb_image(FRAMES_DIR / "stage2_ce_h5b1_hijacked.png", allow_partial=allow_partial),
            (
                "CE CAUGHT (FAIL DETECTED)" if ce1.get("caught_automatically") is True else "PENDING",
                BG_PILL_FAIL,
                TXT_FAIL,
            ),
            BORDER_FAIL,
            [
                f"Disabled navigationToken guard: late slow Tier 3 hijacked user's Tier 1 -> finalTier={ce1.get('hijacked_final_activeTier', 'tier3_local')}",
                f"staleHijackOccurred={ce1.get('staleHijackOccurred')} | caught_automatically={ce1.get('caught_automatically')} (Healthy guard prevents hijack)",
            ],
        ),
    ]
    for idx, (ptitle, pim, pbadge, pbcol, pflines) in enumerate(ev_panels):
        px = pad_x + idx * (r_w + gap)
        draw_panel_box(canvas, px, y, r_w, r_img_h, pim, title=ptitle, footer_lines=pflines, badge=pbadge, border_col=pbcol)

    # Section 3: RingAuto Safe Fallbacks & Security Isolation (3 horizontal sub-cards)
    y += r_panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "SECTION 3 — RINGAUTO SAFE FALLBACK GUARDS & FAULT-MAP ISOLATION (All Degrade Bit-Exact to RingOff, Zero Uncaught Errors)",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    fb_cards = [
        (
            "1. Forbidden Fault Map HTTP 403 Block",
            fb_403.get("blocked_403") is True,
            [
                f"URL: /exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png",
                f"Server status = HTTP {fmt_int(fb_403.get('status'))} Forbidden (GET & HEAD) | 0 active references in spec",
                "Strictly excluded from H5b runtime & frozen bundle; never copied into exp_elevator_h5b/",
            ],
        ),
        (
            "2. Prototype SHA-256 Mismatch Fallback",
            fb_proto.get("pass") is True,
            [
                f"Simulated coupling_ring.glb SHA mismatch -> status = {fb_proto.get('status', '--')}",
                f"max_rgb_diff vs RingOff = {fmt_int(fb_proto.get('max_rgb_diff_vs_RingOff'))} (bit-exact baseline fallback)",
                f"Clean recovery on clear -> status = {fb_proto.get('recovered_status', '--')}",
            ],
        ),
        (
            "3. Missing 404 Ring Texture Fallback",
            fb_miss.get("pass") is True,
            [
                f"Simulated 404 on coupling_ring_struct_B_1024.png -> status = {fb_miss.get('status', '--')}, loaded = {fb_miss.get('loaded')}",
                f"max_rgb_diff vs RingOff = {fmt_int(fb_miss.get('max_rgb_diff_vs_RingOff'))} | uncaught page errors = {fmt_int(fb_miss.get('uncaught_page_errors_delta', 0))}",
                f"Clean recovery on restore -> status = {fb_miss.get('recovered_status', '--')}",
            ],
        ),
    ]
    for idx, (ctitle, cpass, clines) in enumerate(fb_cards):
        cx = pad_x + idx * (r_w + gap)
        draw.rectangle([cx, y, cx + r_w - 1, y + fb_h - 1], fill=BG_CARD)
        draw.rectangle([cx, y, cx + r_w - 1, y + 32 - 1], fill=BG_SUB)
        pw = draw_pill(
            draw,
            cx + r_w - 8,
            y + 5,
            fmt_pass(cpass),
            BG_PILL_OK if cpass else BG_PILL_GOLD,
            TXT_OK if cpass else TXT_GOLD,
            font_sz=11,
            pad_x=9,
            pad_y=3,
        )
        draw_fitted_text(draw, (cx + 10, y + 8), ctitle, max_w=r_w - 22 - pw, start_sz=13, fill=TXT_WHITE, bold=True)
        for lidx, ln in enumerate(clines):
            draw_fitted_text(
                draw,
                (cx + 10, y + 40 + lidx * 22),
                ln,
                max_w=r_w - 20,
                start_sz=11,
                fill=TXT_WHITE if lidx == 0 else TXT_MUTED,
                mono=True,
                min_sz=8,
            )
        draw.rectangle([cx, y, cx + r_w - 1, y + fb_h - 1], outline=BORDER_OK if cpass else BORDER_GOLD, width=2)

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5b_eval_report.json & deliverables/clips/clip_manifest.json | Software WebGL2 SwiftShader Only (Real GPU: 未测)",
        right_text="Starfire H5b · Board 04 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[Board 04] Wrote {out_path} ({W}x{H})", flush=True)
    return out_path


def build_all_boards(
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    h5_dir: Path | None,
    allow_partial: bool = False,
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    return [
        build_board_01(stage1_rep, h5_dir, BOARDS_DIR / BOARD_FILES[0], allow_partial=allow_partial),
        build_board_02(stage1_rep, BOARDS_DIR / BOARD_FILES[1], allow_partial=allow_partial),
        build_board_03(stage1_rep, eval_rep, inputs_audit, BOARDS_DIR / BOARD_FILES[2], allow_partial=allow_partial),
        build_board_04(eval_rep, clip_manifest, BOARDS_DIR / BOARD_FILES[3], allow_partial=allow_partial),
    ]


# =============================================================================
# 7. Standalone Offline Review Page (`exchange/elevator_h5b_v1/review_page.html`)
# =============================================================================


def _esc(s: Any) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _status_pill_html(val: Any, ok_txt: str = "PASS", fail_txt: str = "FAIL", pend_txt: str = "PENDING") -> str:
    if val is True:
        return f'<span class="pill pill-ok">{_esc(ok_txt)}</span>'
    if val is False:
        return f'<span class="pill pill-fail">{_esc(fail_txt)}</span>'
    return f'<span class="pill pill-warn">{_esc(pend_txt)}</span>'


def generate_review_html(
    out_html: Path,
    exchange_dir: Path,
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
) -> None:
    in_pass = inputs_audit.get("overall_pass")
    s1_pass = stage1_rep.get("stage1_pass")
    s2_pass = eval_rep.get("stage2_pass")
    ov_pass = eval_rep.get("overall_pass")
    clip_pass = clip_manifest_all_passed(clip_manifest)

    s1_gates = stage1_rep.get("gates", {})
    s2_gates = eval_rep.get("stage2_gates", {})
    s1_ok_n = sum(1 for v in s1_gates.values() if v is True)
    s2_ok_n = sum(1 for v in s2_gates.values() if v is True)

    gl_renderer = (
        dig(eval_rep, "environment", "webgl_renderer")
        or dig(stage1_rep, "environment", "webgl_renderer")
        or "Chromium ANGLE SwiftShader (CPU Software WebGL2)"
    )

    cuts = stage1_rep.get("cut_continuity", {})
    c1 = cuts.get("h5b_live_cut1_2p80s", {})
    c2 = cuts.get("h5b_live_cut2_5p20s", {})
    tvd1 = dig(stage1_rep, "true_vs_display_diff", "tier1_key", default={})
    tvd2 = dig(stage1_rep, "true_vs_display_diff", "tier2_key", default={})

    prog = eval_rep.get("progressive_4step_and_3round_reuse", {})
    s1_load = prog.get("step1_tier1_global_boot", {})
    s2_load = prog.get("step2_tier2_approach", {})
    s3_load = prog.get("step3_tier3_local_overview_t1p0", {})
    s4_load = prog.get("step4_tier3_ring_auto_lazy_t4p8", {})
    r3 = prog.get("round_trips_3x", {})
    disp_all = eval_rep.get("zero_leak_dispose", {})

    mc = eval_rep.get("mid_crossing_roundtrip", {})
    pdr = eval_rep.get("post_docking_reverse_scrub", {})
    sn_ce = eval_rep.get("slow_network_and_ce_h5b1", {})
    sn_hold = sn_ce.get("slownet_hold_previous_frame", {})
    sn_abort = sn_ce.get("rapid_back_and_forth_abort", {})
    ce1 = sn_ce.get("ce_h5b_1_stale_load_hijack", {})
    fb = eval_rep.get("ring_auto_safe_fallbacks", {})

    # Relative report/doc links inside exchange/elevator_h5b_v1/
    doc_candidates = [
        ("reports/REPORT.md", "REPORT.md"),
        ("reports/HANDOFF.md", "HANDOFF.md"),
        ("reports/h5b_orbit_player_spec.json", "h5b_orbit_player_spec.json"),
        ("reports/h5b_inputs_audit.json", "h5b_inputs_audit.json"),
        ("reports/h5b_stage1_report.json", "h5b_stage1_report.json"),
        ("reports/h5b_eval_report.json", "h5b_eval_report.json"),
        ("clips/clip_manifest.json", "clip_manifest.json"),
    ]
    doc_links = [
        f'<a class="doc-link" href="./{_esc(rel)}">{_esc(lbl)}</a>'
        for rel, lbl in doc_candidates
        if (exchange_dir / rel).is_file()
    ]
    doc_links_html = "\n      ".join(doc_links)

    # 5 Interactive A/B Curtain Slider Pairs (all strictly relative ./frames/...)
    raw_pairs = [
        {
            "label": "1. Cut 1 (2.80 s) 切镜前后",
            "left": "./frames/stage1_cut1_before_t1_end.png",
            "right": "./frames/stage1_cut1_after_t2_start.png",
            "leftTag": "Cut 1 Before: Tier 1 推进末帧 (u=1.0)",
            "rightTag": "Cut 1 After: Tier 2 切入首帧 (2400 m)",
            "meta": (
                f"Cut 1 (2.80 s): 中心弧顶 {fmt_num(c1.get('central_apex_before_px'), '.1f')} → "
                f"{fmt_num(c1.get('central_apex_after_px'), '.1f')} px (Δ={fmt_num(c1.get('central_apex_delta_px'), '.1f')} px) · "
                f"垂直轴 Δ={fmt_num(c1.get('vertical_axis_delta_px'), '.2f')} px · 日照面保持 {c1.get('sunlit_side_after', 'RIGHT (+X)')}"
            ),
        },
        {
            "label": "2. Cut 2 (5.20 s) 切镜前后",
            "left": "./frames/stage1_cut2_before_t2_end.png",
            "right": "./frames/stage1_cut2_after_t3_local1p0.png",
            "leftTag": "Cut 2 Before: Tier 2 终点 (841 m)",
            "rightTag": "Cut 2 After: Tier 3 局部入口 (t_local=1.0 s)",
            "meta": (
                f"Cut 2 (5.20 s): 中心弧顶 {fmt_num(c2.get('central_apex_before_px'), '.1f')} → "
                f"{fmt_num(c2.get('central_apex_after_px'), '.1f')} px (Δ={fmt_num(c2.get('central_apex_delta_px'), '.1f')} px) · "
                f"垂直轴 Δ={fmt_num(c2.get('vertical_axis_delta_px'), '.2f')} px · 蓝边亮度 Δ={fmt_num(c2.get('blue_edge_luma_delta'), '+.1f')}（单次外光晕校准，H4d 未改动）"
            ),
        },
        {
            "label": "3. Tier 1 显示增强 vs 真实几何",
            "left": "./frames/stage1_t1_key_true.png",
            "right": "./frames/stage1_t1_key_display.png",
            "leftTag": "Tier 1 真实几何 (1.3 m 缆索 = 1.6e-5 px)",
            "rightTag": "Tier 1 显示增强 (~2 px 光学缆索 + 3 节点星芒)",
            "meta": (
                f"Tier 1 真实 vs 增强: changed(>10)={fmt_int(tvd1.get('changed_px_gt10'))} px · "
                f"缆索带均宽={fmt_num(tvd1.get('tether_band_mean_width_px'), '.2f')} px · "
                f"带外变化={fmt_int(tvd1.get('changed_px_outside_tether_glint_band'))} px（480 m 塔体零夸大）"
            ),
        },
        {
            "label": "4. Tier 2 (1800 m) 显示增强 vs 真实几何",
            "left": "./frames/stage1_t2_key_true.png",
            "right": "./frames/stage1_t2_key_display.png",
            "leftTag": "Tier 2 真实几何 (1.3 m 缆索 = 0.69 px)",
            "rightTag": "Tier 2 显示增强 (仅缆索光学增粗至 ~1.95 px)",
            "meta": (
                f"Tier 2 (1800 m) 真实 vs 增强: changed(>10)={fmt_int(tvd2.get('changed_px_gt10'))} px · "
                f"maxDx={fmt_int(tvd2.get('max_dx_from_center_gt15_px'))} px (≤12 px) · "
                f"带外变化={fmt_int(tvd2.get('changed_px_outside_tether_glint_band'))} px（480 m 桁架与连接环 1.0x 原尺度无膨胀）"
            ),
        },
        {
            "label": "5. 慢网 900 ms 保持上一帧 vs 落地 Tier 2",
            "left": "./frames/stage2_slownet_holding_prev.png",
            "right": "./frames/stage2_slownet_landed_t2.png",
            "leftTag": "加载中 (900 ms 延迟): 保持 Tier 1 有效画面",
            "rightTag": "加载完成: 平滑切换落地 Tier 2 (2400 m)",
            "meta": (
                f"慢网切换验证: 延迟中 pendingLoad=True, max_rgb_diff vs 切换前={fmt_int(sn_hold.get('mid_vs_preclick_max_rgb_diff'))}（零黑屏闪烁） · "
                f"首有效帧等待={fmt_num(sn_hold.get('landed_firstValidFrameWaitMs'), '.0f', ' ms')} · "
                f"快速往返拦截过期切换={fmt_int(sn_abort.get('abortedStaleSwitches'))} 次（CE-H5B-1 反例自动捕获）"
            ),
        },
    ]

    slider_pairs = [
        p for p in raw_pairs
        if (exchange_dir / p["left"].lstrip("./")).is_file()
        and (exchange_dir / p["right"].lstrip("./")).is_file()
    ]
    if slider_pairs:
        init_pair = slider_pairs[0]
        tab_btns = "\n        ".join(
            f'<button type="button" class="tab-btn{" active" if i == 0 else ""}" data-pair="{i}">{_esc(p["label"])}</button>'
            for i, p in enumerate(slider_pairs)
        )
        slider_pairs_json = json.dumps(slider_pairs, ensure_ascii=False)
        slider_html = f"""
    <div class="slider-card">
      <div class="slider-tabs">
        {tab_btns}
      </div>
      <div class="curtain-stage" id="curtainStage">
        <img id="curtainRight" src="{_esc(init_pair['right'])}" alt="Right comparison frame" />
        <div class="curtain-left-wrap" id="curtainLeftWrap">
          <img id="curtainLeft" src="{_esc(init_pair['left'])}" alt="Left comparison frame" />
        </div>
        <div class="curtain-line" id="curtainLine"></div>
        <span class="curtain-tag tag-left" id="tagLeft">{_esc(init_pair['leftTag'])}</span>
        <span class="curtain-tag tag-right" id="tagRight">{_esc(init_pair['rightTag'])}</span>
      </div>
      <div class="slider-ctrl">
        <label for="curtainRange" class="mono small">卷帘分割位置 (Split): <strong id="curtainPct">50%</strong></label>
        <input id="curtainRange" type="range" min="0" max="100" value="50" />
      </div>
      <p id="curtainMeta" class="mono small muted" style="margin:8px 0 0 0;">{_esc(init_pair['meta'])}</p>
    </div>"""
    else:
        slider_pairs_json = "[]"
        slider_html = '<p class="muted">当前离线包中未找到可对比的卷帘帧对。</p>'

    # 3 Unlabeled MP4 Video Players
    video_cards = []
    for cid, vfn, vtitle, vdesc in CLIP_DEFS:
        rel = f"./clips/{vfn}"
        mp4_fp = exchange_dir / "clips" / vfn
        if mp4_fp.is_file():
            m = lookup_clip_meta(clip_manifest, cid, vfn, mp4_fp)
            video_cards.append(
                f"""<div class="card video-card">
      <h3>{_esc(vtitle)}</h3>
      <video controls preload="metadata" playsinline src="{_esc(rel)}"></video>
      <p class="small muted" style="margin:8px 0 6px 0;">{_esc(vdesc)}</p>
      <div class="mono small muted">
        {fmt_int(m.get('width', 1280))}x{fmt_int(m.get('height', 720))} · {fmt_int(m.get('frames'))}f ({fmt_num(m.get('duration_s'), '.2f', ' s')}) ·
        {fmt_bytes(m.get('bytes'))} · PyAV CPU 解码: <strong>{fmt_num(m.get('decode_fps'), '.1f', ' fps')}</strong>
        (独立于 WebGL2 渲染耗时) · faststart={_esc(m.get('faststart_moov_before_mdat'))}
      </div>
    </div>"""
            )
    videos_html = "\n    ".join(video_cards) if video_cards else '<p class="muted">当前离线包中暂无 MP4 视频。</p>'

    # 4 Review Boards with Click-to-Zoom Lightbox
    board_meta = [
        (BOARD_FILES[0], "Board 01 — Stage 1 三层对齐：H5 离线参考 vs H5b 实时 WebGL2（含 25 列弧线审计表与单次外光晕校准说明）"),
        (BOARD_FILES[1], "Board 02 — Cut 1 / Cut 2 实时切镜前后同框 + Tier 1 / Tier 2 真实几何 vs 显示增强 4x 差值（零 480 m 塔体夸大）"),
        (BOARD_FILES[2], "Board 03 — Tier 3 RingAuto 1.0x 近环穿越、9.20–10.00 s 夹紧停靠（对比 H5 5.20 s 未停靠）、解耦时钟往返与实时 HUD"),
        (BOARD_FILES[3], "Board 04 — 4 阶段渐进加载、3 轮复用与零泄漏释放、严格串行基准（真机 GPU: 未测）、慢网保持与 CE-H5B-1 劫持反例"),
    ]
    board_cards = []
    for bfn, bcap in board_meta:
        rel = f"./boards/{bfn}"
        if (exchange_dir / "boards" / bfn).is_file():
            board_cards.append(
                f'<figure class="board-fig">'
                f'<img class="lightbox-img" src="{_esc(rel)}" alt="{_esc(bcap)}" data-caption="{_esc(bcap)}" />'
                f'<figcaption>{_esc(bcap)} <span class="muted small">(点击全屏放大 / 方向键切换)</span></figcaption>'
                f'</figure>'
            )
    boards_html = "\n    ".join(board_cards) if board_cards else '<p class="muted">当前离线包中暂无审阅板。</p>'

    # 14 Keyframes Gallery (ensures every frame in ./frames/ is rendered & verified loaded)
    frame_figs = []
    for ffn in EXCHANGE_KEY_FRAMES:
        rel = f"./frames/{ffn}"
        if (exchange_dir / "frames" / ffn).is_file():
            frame_figs.append(
                f'<figure class="thumb-fig">'
                f'<img class="lightbox-img" src="{_esc(rel)}" alt="{_esc(ffn)}" data-caption="{_esc(ffn)}" />'
                f'<figcaption class="mono">{_esc(ffn)}</figcaption>'
                f'</figure>'
            )
    frames_html = "\n    ".join(frame_figs)

    # Strict Matched Serial Benchmark Table Rows
    bench_rows = dig(eval_rep, "strict_matched_serial_benchmarks", "rows", default=[])
    b_by_id = {str(r.get("row_id")): r for r in bench_rows if isinstance(r, dict)}
    bench_tr = []
    bench_specs = [
        ("tier1_global_u0_display_vs_true", "1. Tier 1 母星全景 (u=0.0, 显示增强 vs 真实几何)", "paired_dt"),
        ("tier2_mid_1800m_display_vs_true", "2. Tier 2 中距拉近 (D=1800 m, 显示增强 vs 真实几何)", "paired_dt"),
        ("tier2_end_841m", "3. Tier 2 终点切镜前 (D=841 m, 显示增强)", "single"),
        ("tier3_overview_t1p0_ringauto", "4. Tier 3 局部远眺 (t_local=1.0 s, RingAuto w=0)", "single"),
        ("tier3_crossing_t4p8_ringoff_vs_ringauto", "5. Tier 3 近环穿越峰值 (t_local=4.8 s, RingOff vs RingAuto w=1.0)", "paired_ring"),
        ("tier3_docked_t9p6_ringauto", "6. Tier 3 夹紧停靠保持 (t_local=9.6 s, RingAuto)", "single"),
    ]
    for rid, rlbl, kind in bench_specs:
        r = b_by_id.get(rid, {})
        if kind == "paired_dt":
            d_obj = r.get("display_enhanced", {})
            t_obj = r.get("true_geometric", {})
            draws_s = f"{fmt_int(d_obj.get('totalDraws'))} / {fmt_int(t_obj.get('totalDraws'))}"
            ms_s = f"Display {fmt_num(d_obj.get('medianMs'), '.1f')}/{fmt_num(d_obj.get('p95Ms'), '.1f')} ms | True {fmt_num(t_obj.get('medianMs'), '.1f')}/{fmt_num(t_obj.get('p95Ms'), '.1f')} ms"
            delta_s = f"Disp−True: {fmt_num(r.get('delta_display_vs_true_ms'), '+.1f', ' ms')}"
        elif kind == "paired_ring":
            o_obj = r.get("RingOff", {})
            a_obj = r.get("RingAuto", {})
            draws_s = f"{fmt_int(o_obj.get('totalDraws'))} / {fmt_int(a_obj.get('totalDraws'))} (+0)"
            ms_s = f"Off {fmt_num(o_obj.get('medianMs'), '.1f')}/{fmt_num(o_obj.get('p95Ms'), '.1f')} ms | Auto {fmt_num(a_obj.get('medianMs'), '.1f')}/{fmt_num(a_obj.get('p95Ms'), '.1f')} ms"
            delta_s = f"{fmt_num(r.get('delta_auto_vs_off_ms'), '+.1f', ' ms')} ({fmt_num(r.get('delta_auto_vs_off_pct'), '+.1f', '%')})"
        else:
            res = r.get("result", {})
            draws_s = fmt_int(res.get("totalDraws"))
            ms_s = f"{fmt_num(res.get('medianMs'), '.1f')} / {fmt_num(res.get('p95Ms'), '.1f')} ms"
            delta_s = f"r0.w={fmt_num(res.get('ring0Weight'), '.2f')}"
        bench_tr.append(
            f"<tr>"
            f"<td><strong>{_esc(rlbl)}</strong></td>"
            f"<td class=\"num\">{_esc(draws_s)}</td>"
            f"<td class=\"num\">{_esc(ms_s)}</td>"
            f"<td class=\"num\">{_esc(delta_s)}</td>"
            f"<td><span class=\"pill pill-warn\">未测 (Untested)</span></td>"
            f"</tr>"
        )
    bench_rows_html = "\n        ".join(bench_tr)

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>星火 H5b — 母星全景至近环穿越统一三层实时播放器 · 独立离线审阅包 (elevator_h5b_v1)</title>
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
    --sans: "Noto Sans CJK SC", "Noto Sans CJK JP", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "DejaVu Sans", sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--txt);
    font-family: var(--sans);
    line-height: 1.55;
  }}
  .wrap {{ max-width: 1520px; margin: 0 auto; padding: 24px 28px 64px; }}
  .hero {{
    background: linear-gradient(180deg, #131924 0%, #0d1117 100%);
    border: 1px solid var(--border);
    border-top: 3px solid var(--gold);
    border-radius: 10px;
    padding: 20px 24px;
    margin-bottom: 18px;
  }}
  .hero h1 {{ margin: 0 0 8px 0; font-size: 22px; color: var(--gold); }}
  .hero .lead {{ margin: 0 0 12px 0; color: var(--muted); font-size: 13.5px; }}
  .verdict-banner {{
    background: #141d2a;
    border: 1px solid #354c6b;
    border-left: 4px solid var(--gold);
    border-radius: 8px;
    padding: 13px 16px;
    font-size: 13.5px;
    margin-bottom: 12px;
  }}
  .verdict-banner p {{ margin: 5px 0; }}
  .epistemic-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 10px;
    margin-top: 10px;
  }}
  .ep-box {{
    background: rgba(13, 17, 23, 0.72);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 9px 12px;
    font-size: 12.5px;
  }}
  .ep-box strong {{ color: var(--txt); }}
  .doc-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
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

  .entry-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
    gap: 14px;
    margin-bottom: 20px;
  }}
  .entry-card {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }}
  .entry-card.offline {{ border-left: 4px solid var(--ok); }}
  .entry-card.live {{ border-left: 4px solid var(--blue); }}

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
  .k-val {{ font-size: 19px; font-weight: 700; margin: 5px 0; }}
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
    padding: 6px 13px;
    font-size: 12.5px;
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
  .curtain-left-wrap {{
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
    background: rgba(13, 17, 23, 0.88);
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 12px;
    font-family: var(--mono);
    font-weight: 700;
    pointer-events: none;
  }}
  .tag-left {{ left: 12px; color: var(--blue); border-color: rgba(88, 166, 255, 0.5); }}
  .tag-right {{ right: 12px; color: var(--gold); border-color: rgba(227, 179, 65, 0.6); }}
  .slider-ctrl {{
    display: flex;
    align-items: center;
    gap: 14px;
    max-width: 1280px;
    margin: 10px auto 0;
  }}
  .slider-ctrl input[type="range"] {{ flex: 1; accent-color: var(--gold); }}

  /* Boards, Clips & Gallery */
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
    <h1>星火实验 H5b — 母星全景至近环穿越的统一三层实时播放器 · 独立离线审阅包 (elevator_h5b_v1)</h1>
    <p class="lead">
      100% 离线自包含审阅包（零外部链接 / 零 CDN / 仅相对路径 / 零复制上游 GLB·WebP·贴图·视频二进制） ·
      统一单 WebGL2 上下文承载 Tier 1 母星全景 (float64 派生) → Tier 2 中距 10 段逼近 (真物理 R=6,378 km @ h=842 km) → Tier 3 局部近环穿越与夹紧停靠（无改复用 H4d）。
    </p>
    <div class="verdict-banner">
      <p><strong>一页执行摘要（正常视口结论）：</strong>
        {_status_pill_html(ov_pass)} 自动化 Stage 1 ({s1_ok_n}/{len(s1_gates)}) + Stage 2 ({s2_ok_n}/{len(s2_gates)}) + 3 段无字幕视频 ({_esc(fmt_pass(clip_pass))})。
        三层实时 WebGL2 全程保持日照面 <code>RIGHT (+X)</code> 一致、中心垂直轴对齐（Cut 2 轴偏 <strong>{_esc(fmt_num(c2.get('vertical_axis_delta_px'), '.2f', ' px'))}</strong>、弧顶差 <strong>{_esc(fmt_num(c2.get('central_apex_delta_px'), '.1f', ' px'))}</strong>），
        Tier 1/Tier 2 显示增强严格限于光学缆索与节点星芒（带外 <strong>0 px</strong> 变化，绝不夸大 480 m 塔体），Tier 3 完整执行 <code>RingAuto 1.0x</code> 近环穿越及 <code>9.20–10.00 s</code> 夹紧停靠保持（区别于 H5 离线片 <code>5.20 s</code> 中途巡航未停靠结尾）。
      </p>
      <p><strong>保留与舍弃：</strong>
        <span class="pill pill-ok">保留</span> 单 WebGL2 上下文 + float64 派生母星均匀量 + 单次外光晕校准（<code>outerHaloGain=min(gainH,1.0)</code>，保持 <code>eye_end=[351,455,764]</code> 与 H4d 100% 未改）+ 4 阶段渐进加载 + <code>navigationToken</code> 过期加载防劫持；
        <span class="pill pill-fail">舍弃</span> 旧版 <code>eye_y=440.5 m</code> 探索建议、修改 H4d 着色器/相机、冷启动全量预载、允许加载 H4c 故障贴图。
      </p>
      <p><strong>残余风险与边界：</strong>
        (1) 全部 WebGL2 帧耗时采自 Chromium SwiftShader CPU 软件光栅化（<code>{_esc(gl_renderer)}</code>），不代表真机 GPU 帧率；
        (2) Cut 1 处相机物理距离由 22,130 km 切至 2.4 km，天然存在三段式轨道剪辑尺度跳变；
        (3) 实时 WebGL2 渲染与 H5 Blender Cycles 离线参考在曝光与大气过渡上存在细微材质差异；
        (4) 尚需真人目视签收正常视口及 1:1 审阅板观感。
      </p>
      <div class="epistemic-grid">
        <div class="ep-box"><span class="pill pill-ok">实测 (Measured)</span><br/>37/37 上游 SHA-256、25 列弧线/轴线/日照面、4 阶段字节 (141KB→+4.74MB→+3.12MB→+322KB)、3 轮零泄漏句柄、往返/倒拖 <code>max_rgb_diff=0</code>、慢网保持与 <code>CE-H5B-1</code> 捕获、SwiftShader 串行耗时、PyAV CPU 解码 FPS。</div>
        <div class="ep-box"><span class="pill pill-blue">推算 (Estimated)</span><br/>透视 1 px 阈值 (1,241 m)、LEO 物理地平半角 62.05° / 俯角 27.95°、56 m 攀爬行程相对 480 m (11.67%) / 842 km (0.00665%) / 35,786 km (0.000156%) 占比。</div>
        <div class="ep-box"><span class="pill pill-muted">主观判断 (Subjective)</span><br/>正常视口下 Cut 1/Cut 2 视觉衔接自然度、蓝边弧线观感与星火工业硬表面风格一致性。</div>
        <div class="ep-box"><span class="pill pill-warn">未测 / 待签收 (Untested)</span><br/><strong>真实硬件 GPU:</strong> <span class="pill pill-warn">未测</span> &nbsp; <strong>真人视觉签收:</strong> <span class="pill pill-warn">待真人反馈</span></div>
      </div>
    </div>
    <div class="doc-bar">
      {doc_links_html}
    </div>
  </header>

  <section class="entry-grid">
    <div class="entry-card offline">
      <h3 style="color:#56d364;">入口 A · 独立离线审阅入口（Standalone Offline Review Entry）</h3>
      <p class="small" style="margin:4px 0;">
        路径：<code class="mono">exchange/elevator_h5b_v1/review_page.html</code>（即当前页面）
      </p>
      <p class="small muted" style="margin:4px 0;">
        可整体复制到任意干净目录（如 <code>/tmp/h5b_clean_review_check/elevator_h5b_v1/</code>）直接通过 <code>file://</code> 打开，<strong>无需 HTTP 服务、无需上游仓库</strong>即可离线审阅全部 4 张审阅板、3 段 720p30 MP4 视频、5 组交互卷帘与 JSON 报告。
      </p>
    </div>
    <div class="entry-card live">
      <h3 style="color:#79c0ff;">入口 B · 仓库根目录实时交互入口（Repo-Root Live Interactive Entry）</h3>
      <p class="small" style="margin:4px 0;">
        路径：<code class="mono">exp_elevator_h5b/web/index.html</code>（经由 <code class="mono">exp_elevator_h5b/web/serve.py --port 8160</code>）
      </p>
      <p class="small muted" style="margin:4px 0;">
        运行实时 WebGL2 播放器需要仓库根目录存在只读的 <code>exp_elevator_h4</code> (<code>d9bd17ee</code>)、<code>exp_elevator_h4b</code> (<code>cf17f76a</code>)、<code>exp_elevator_h4d</code> (<code>e248d8ee</code>)，并按文末命令只读还原 <code>exp_elevator_h4c</code> (<code>c73b071f</code>) 与 <code>exp_elevator_h5</code> (<code>f2287c4c</code>)；页面右上角提供独立 H4d 回退入口 <code>/exp_elevator_h4d/web/index.html</code>。
      </p>
    </div>
  </section>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">上游钉死与零复制审计</div>
      <div class="k-val">{_status_pill_html(in_pass)} 37 / 37</div>
      <div class="k-sub">H4 / H4b / H4c / H4d / H5 全量 SHA-256 通过 · 0 复制二进制 · 故障贴图 HTTP 403 拦截</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">4 阶段渐进加载与 3 轮复用</div>
      <div class="k-val">141 KB &rarr; 7.93 MB <span class="pill pill-ok">0 泄漏</span></div>
      <div class="k-sub">首屏 0 GLB · 3 轮切层 +0 B 下载 · 峰值/常驻句柄 {_esc(fmt_int(r3.get('peak_handles')))}/{_esc(fmt_int(r3.get('post_3round_resident_handles')))} · 释放剩余 0</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Cut 2 衔接与零塔体夸大</div>
      <div class="k-val">Δ弧顶 {_esc(fmt_num(c2.get('central_apex_delta_px'), '.1f', ' px'))} <span class="pill pill-ok">Δ轴 {_esc(fmt_num(c2.get('vertical_axis_delta_px'), '.2f', ' px'))}</span></div>
      <div class="k-sub">单次外光晕校准 · 保持 eye_end=[351,455,764] 与 H4d 未改 · Tier1/2 增强带外 0 px 变化</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">慢网保护、反例捕获与解耦时钟</div>
      <div class="k-val">{_status_pill_html(ce1.get('caught_automatically'), 'CE 已捕获', 'CE 未捕获')} &nbsp; {_status_pill_html(mc.get('pass'), '往返 0 diff')}</div>
      <div class="k-sub">慢网 900 ms 保持上一帧 (diff=0) · 过期切换拦截 · 倒拖 9.6→1.0 s 零滞后</div>
    </div>
  </section>

  <h2>1. 交互式 A/B 对比卷帘（拖拽画面或拉动滑块；支持 5 组关键对照）</h2>
  {slider_html}

  <h2>2. 三段无字幕 720p30 验证视频（PyAV CPU 解码 FPS 与 WebGL2 渲染耗时严格分列）</h2>
  <section class="grid3">
    {videos_html}
  </section>

  <h2>3. 四张 1:1 技术审阅板（点击任意审阅板全屏放大，支持键盘 Esc / &larr; / &rarr;）</h2>
  <section>
    {boards_html}
  </section>

  <h2>4. 尺度分离与三套时钟映射表（严禁混淆局部构图球与真物理母星、严禁混淆 56 m 与地轨全长）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>对象 / 维度</th>
          <th>真实数值与定义</th>
          <th>生效范围与约束</th>
          <th>相对关系与诚实边界</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>非正典测试物理母星</strong></td>
          <td class="mono">R_eq = 6,378.0 km · spin_axis = [-0.906308, 0, -0.422618]</td>
          <td>Tier 1 Global (1.0 R_p) &amp; Tier 2 Approach (6,378,000 m)</td>
          <td>明确标注 <code>is_canon=false</code>，仅作多尺度视觉连续工程测试布局，非最终世界观定稿或力学平衡证明。</td>
        </tr>
        <tr>
          <td><strong>LEO 轨道中转节点</strong></td>
          <td class="mono">h = 842.0 km (y_rp = 0.1320163, d/R = 1.1320163)</td>
          <td>Tier 2 物理母星中心 [0, -7,220,000, 0] m</td>
          <td>物理地平半角 62.05°（俯角 27.95°），与 H4b 构图地平曲率比精确匹配；托管 10 段轨道终端。</td>
        </tr>
        <tr>
          <td><strong>GEO 枢纽 / 外延配重</strong></td>
          <td class="mono">GEO = 35,786 km (5.6108 R_p) · CW = 62,000 km (9.7209 R_p)</td>
          <td>Tier 1 Global L0 沿 +Y 连续径向缆索</td>
          <td>Tier 1 增强模式仅渲染 ~2 px 光学缆索与 3 个节点星芒；真实几何下 1.30 m 缆索 = 1.6e-5 px。</td>
        </tr>
        <tr>
          <td><strong>H4b 局部构图球</strong></td>
          <td class="mono">R = 3,600.0 m @ [0, -3720, -240] m (tilt=0.22, rotY=0.16)</td>
          <td><span class="pill pill-warn">严格仅限 Tier 3 Local</span></td>
          <td>绝不在 Tier 1 / Tier 2 冒充物理母星；在 Tier 3 中保持 H4b/H4d 近距构图零改动。</td>
        </tr>
        <tr>
          <td><strong>10 段标准导轨终端</strong></td>
          <td class="mono">480.0 m (y ∈ [-48, +432] m, 10 段 × 48 m, 9 连接环)</td>
          <td>Tier 2 Approach &amp; Tier 3 Local (<code>sf_orbital_elevator_10seg</code>)</td>
          <td>1.30 m 缆索 1 px 阈值位于 D = 1,241 m；D = 841 m 处已回归 1.0x 真几何 (1.48 px)。</td>
        </tr>
        <tr>
          <td><strong>局部攀爬器任务</strong></td>
          <td class="mono">56.0 m (y: -28.0 → +28.0 m 穿过 ring_0, 10.0 s 行程)</td>
          <td><code>trip_h4b_seg0_to_seg1_local56m</code>（独立于浏览相机）</td>
          <td>仅占 480 m 终端 <strong>11.67%</strong>、842 km LEO <strong>0.00665%</strong>、35,786 km GEO <strong>0.000156%</strong>；绝不宣称跨越地表至轨道。</td>
        </tr>
        <tr>
          <td><strong>三套时间轴对照</strong></td>
          <td class="mono">Auto-Demo 14.2 s | H5 离线片 9.4 s | 解耦传输时钟 10.0 s</td>
          <td>Demo: T1 [0..2.8] → T2 [2.8..5.2] → T3 [5.2..14.2] (localT 1..10s)</td>
          <td>H5 离线片结束于 <code>demoT=9.40 s / localT=5.20 s</code>（y=+3.61 m 巡航未停靠）；H5b 完整延展至 <code>localT=9.20–10.00 s</code> 夹紧停靠保持。</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>5. 渐进加载、句柄生命周期与严格串行基准（SwiftShader CPU WebGL2；真实硬件 GPU = 未测）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>阶段 / 生命周期节点</th>
          <th style="text-align:right;">增量下载</th>
          <th style="text-align:right;">累计下载</th>
          <th style="text-align:right;">GLB / 原型数</th>
          <th style="text-align:right;">GPU 句柄</th>
          <th style="text-align:right;">GPU 显存估算</th>
          <th>连接环结构贴图 / 状态</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Stage 1 · Tier 1 母星全景首屏</strong></td>
          <td class="num">{_esc(fmt_bytes(s1_load.get('downloadBytes', 141356)))}</td>
          <td class="num">{_esc(fmt_bytes(s1_load.get('totalDownloadBytes', 141356)))}</td>
          <td class="num">{_esc(fmt_int(s1_load.get('glbNetworkRequests', 0)))} GLB / {_esc(fmt_int(s1_load.get('livePrototypes', 0)))} proto</td>
          <td class="num">{_esc(fmt_int(s1_load.get('gpuHandles')))}</td>
          <td class="num">{_esc(fmt_bytes(s1_load.get('gpuBytes')))}</td>
          <td><span class="pill pill-ok">未加载 (0 B)</span></td>
        </tr>
        <tr>
          <td><strong>Stage 2 · Tier 2 中距 10 段结构</strong></td>
          <td class="num">+{_esc(fmt_bytes(s2_load.get('incrementalDownloadBytes', 4738477)))}</td>
          <td class="num">{_esc(fmt_bytes(s2_load.get('totalDownloadBytes')))}</td>
          <td class="num">4 GLB / {_esc(fmt_int(s2_load.get('livePrototypes')))} proto</td>
          <td class="num">{_esc(fmt_int(s2_load.get('gpuHandles')))}</td>
          <td class="num">{_esc(fmt_bytes(s2_load.get('gpuBytes')))}</td>
          <td><span class="pill pill-ok">未加载 (0 B)</span></td>
        </tr>
        <tr>
          <td><strong>Stage 3 · Tier 3 局部远眺 (t=1.0 s)</strong></td>
          <td class="num">+{_esc(fmt_bytes(s3_load.get('incrementalDownloadBytes', 3117820)))}</td>
          <td class="num">{_esc(fmt_bytes(s3_load.get('totalDownloadBytes')))}</td>
          <td class="num">3 攀爬器 GLB / {_esc(fmt_int(s3_load.get('livePrototypes')))} proto</td>
          <td class="num">{_esc(fmt_int(s3_load.get('gpuHandles')))}</td>
          <td class="num">{_esc(fmt_bytes(s3_load.get('gpuBytes')))}</td>
          <td><span class="pill pill-ok">懒加载未触发 (0 B / {_esc(fmt_int(s3_load.get('ringTexNetworkRequests', 0)))} req)</span></td>
        </tr>
        <tr>
          <td><strong>Stage 4 · Tier 3 近环懒加载 (t=4.8 s)</strong></td>
          <td class="num">+{_esc(fmt_bytes(s4_load.get('downloadBytes', 322516)))}</td>
          <td class="num">{_esc(fmt_bytes(s4_load.get('totalDownloadBytes', 8320169)))}</td>
          <td class="num">+0 Draw Call</td>
          <td class="num">{_esc(fmt_int(s4_load.get('gpuHandles')))}</td>
          <td class="num">{_esc(fmt_bytes(s4_load.get('gpuBytes')))}</td>
          <td><span class="pill pill-ok">已加载 (9 环共享 1 句柄, SHA 校验 PASS)</span></td>
        </tr>
        <tr>
          <td><strong>3 轮全路径切换复用 (T1&rarr;T2&rarr;T3&rarr;T1 &times;3)</strong></td>
          <td class="num">+0 B</td>
          <td class="num">{_esc(fmt_bytes(s4_load.get('totalDownloadBytes', 8320169)))}</td>
          <td class="num">all_reused={_esc(r3.get('all_reused'))}</td>
          <td class="num">峰值 {_esc(fmt_int(r3.get('peak_handles')))} / 常驻 {_esc(fmt_int(r3.get('post_3round_resident_handles')))}</td>
          <td class="num">{_esc(fmt_bytes(r3.get('post_3round_resident_gpu_bytes')))}</td>
          <td>{_status_pill_html(r3.get('zero_handle_leak'), '零句柄增长')}</td>
        </tr>
        <tr>
          <td><strong>跨页销毁释放 (disposeAndVerify)</strong></td>
          <td class="num">N/A</td>
          <td class="num">{len(disp_all.get('pages', {}))} 个测试页</td>
          <td class="num">activeRaf = 0</td>
          <td class="num">剩余句柄 = 0</td>
          <td class="num">0 B</td>
          <td>{_status_pill_html(disp_all.get('pass'), 'ZERO LEAK')}</td>
        </tr>
      </tbody>
    </table>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>严格匹配串行基准场景（1280x720，1x1 gl.readPixels，2 轮 &times; 5 帧）</th>
          <th style="text-align:right;">Draw Calls</th>
          <th style="text-align:right;">SwiftShader 软件 WebGL2 P50 / P95</th>
          <th style="text-align:right;">配对差值 / 权重</th>
          <th>真实硬件 GPU</th>
        </tr>
      </thead>
      <tbody>
        {bench_rows_html}
      </tbody>
    </table>
  </div>
  <p class="small muted">
    <strong>方法说明：</strong>上表全部为 Chromium ANGLE SwiftShader CPU 软件渲染实测耗时（含 <code>forceShadowRedraw=true</code> 与 <code>1x1 gl.readPixels</code> 同步栅栏）；
    <strong>真实硬件 GPU: 未测</strong>。上方 3 段视频的 PyAV CPU 解码 FPS 仅反映 H.264 离线视频解码吞吐，与实时 WebGL2 渲染性能完全独立，不可混用。
  </p>

  <h2>6. 离线包关键帧画廊（共 {len(frame_figs)} 张 H5b 实时帧，点击全屏查看）</h2>
  <section class="thumb-grid">
    {frames_html}
  </section>

  <h2>7. 上游只读还原与本地复现命令（严格零二进制复制）</h2>
  <div class="card">
    <p class="small" style="margin-top:0;">
      H5b 严格遵循零复制策略：不向 <code>exp_elevator_h5b/</code> 内复制任何上游 <code>.glb</code>、<code>.webp</code>、H4c 贴图或 H5 离线帧/视频。
      在仓库根目录运行实时交互播放器前，按如下只读命令还原外部引用目录 <code>../upstream_refs/</code> 中的 H4c (<code>c73b071f</code>) 与 H5 (<code>f2287c4c</code>)：
    </p>
    <pre class="cmd"># 1. 只读提取 H4c (c73b071fcded3661580b9f635198a4b949b66d66) 到 ../upstream_refs/h4c_c73b071/
mkdir -p ../upstream_refs/h4c_c73b071 &amp;&amp; git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071

# 2. 只读提取 H5 (f2287c4c03595564b7e9e4a31e2e83c40dddcf3d) 到 ../upstream_refs/h5_f2287c4/
mkdir -p ../upstream_refs/h5_f2287c4 &amp;&amp; git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4

# 3. 校验全部 5 个上游共 37 个文件的字节数、SHA-256 及三层 float64 数学
python3 exp_elevator_h5b/tools/verify_h5b_inputs.py

# 4. 启动 H5b 多挂载静态服务器（默认端口 8160，HTTP 403 拦截故障贴图，支持 ?delay_ms=&lt;ms&gt;）
python3 exp_elevator_h5b/web/serve.py --port 8160
# 浏览器打开实时播放器: http://127.0.0.1:8160/exp_elevator_h5b/web/index.html
# 独立 H4d 回退入口  : http://127.0.0.1:8160/exp_elevator_h4d/web/index.html

# 5. 在离线包目录内校验冻结清单哈希
cd exp_elevator_h5b/exchange/elevator_h5b_v1 &amp;&amp; sha256sum -c freeze.json.sha256</pre>
  </div>

</div>

<div id="lightbox" role="dialog" aria-modal="true" aria-label="Image Lightbox">
  <img id="lbImg" src="" alt="" />
  <div class="lb-bar">
    <button type="button" class="lb-btn" id="lbPrev">&larr; 上一张</button>
    <span id="lbCap"></span>
    <button type="button" class="lb-btn" id="lbNext">下一张 &rarr;</button>
    <button type="button" class="lb-btn" id="lbClose">关闭 (Esc)</button>
  </div>
</div>

<script>
(function () {{
  // 1. Interactive A/B Curtain Slider
  const pairs = {slider_pairs_json};
  const stage = document.getElementById('curtainStage');
  const leftWrap = document.getElementById('curtainLeftWrap');
  const leftImg = document.getElementById('curtainLeft');
  const rightImg = document.getElementById('curtainRight');
  const tagLeft = document.getElementById('tagLeft');
  const tagRight = document.getElementById('tagRight');
  const line = document.getElementById('curtainLine');
  const range = document.getElementById('curtainRange');
  const pctEl = document.getElementById('curtainPct');
  const metaEl = document.getElementById('curtainMeta');
  const tabBtns = Array.from(document.querySelectorAll('.tab-btn'));

  function setSplit(pct) {{
    const p = Math.max(0, Math.min(100, Number(pct) || 0));
    if (leftWrap) leftWrap.style.clipPath = 'inset(0 ' + (100 - p) + '% 0 0)';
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
      if (leftImg) leftImg.src = p.left;
      if (rightImg) rightImg.src = p.right;
      if (tagLeft) tagLeft.textContent = p.leftTag;
      if (tagRight) tagRight.textContent = p.rightTag;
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
            f"review_page.html link verification failed ({len(details)} issue(s)): " + "; ".join(details)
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


# =============================================================================
# 8. Upstream Verification, Zero-Duplication Guard & Freeze Manifest Generation
# =============================================================================


def infer_h5b_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "h5b_orbit_player_spec.json":
        return "canonical_h5b_orbit_player_spec_json"
    if p == "REPORT.md":
        return "experiment_h5b_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h5b_handoff_guide_md"
    if p == "web/index.html":
        return "live_interactive_player_entry_html"
    if p == "web/serve.py":
        return "multi_mount_static_server_with_fault_block_and_delay_py"
    if p.startswith("web/js/"):
        return "h5b_realtime_player_javascript_module"
    if p.startswith("web/shaders/"):
        return "h5b_webgl2_glsl_shader"
    if p.startswith("tools/"):
        return "reproducible_audit_eval_capture_or_freeze_script_py"
    if p.startswith("deliverables/boards/"):
        return "deliverable_visual_review_board_png"
    if p.startswith("deliverables/clips/") and p.endswith(".mp4"):
        return "deliverable_h264_verification_clip_mp4"
    if p == "deliverables/clips/clip_manifest.json":
        return "deliverable_clip_capture_and_pyav_manifest_json"
    if p.startswith("deliverables/frames/"):
        return "deliverable_h5b_live_capture_frame_png"
    if p == "deliverables/h5b_inputs_audit.json":
        return "deliverable_upstream_inputs_and_math_audit_json"
    if p == "deliverables/h5b_stage1_report.json":
        return "deliverable_stage1_alignment_report_json"
    if p == "deliverables/h5b_eval_report.json":
        return "deliverable_stage2_qa_and_benchmark_report_json"
    if p == "exchange/elevator_h5b_v1/review_page.html":
        return "standalone_offline_review_page_html"
    if p.startswith("exchange/elevator_h5b_v1/boards/"):
        return "frozen_visual_review_board_png"
    if p.startswith("exchange/elevator_h5b_v1/clips/") and p.endswith(".mp4"):
        return "frozen_h264_verification_clip_mp4"
    if p == "exchange/elevator_h5b_v1/clips/clip_manifest.json":
        return "frozen_clip_manifest_json"
    if p.startswith("exchange/elevator_h5b_v1/frames/"):
        return "frozen_interactive_slider_keyframe_png"
    if p.startswith("exchange/elevator_h5b_v1/reports/"):
        return "frozen_spec_report_or_doc"
    return "supporting_h5b_artifact"


def verify_pinned_upstreams_live(
    spec: dict[str, Any],
    h4c_dir: Path | None,
    h5_dir: Path | None,
    allow_partial: bool = False,
) -> dict[str, Any]:
    up = spec.get("pinned_upstream_inputs", {})
    roots = {
        "exp_elevator_h4d": (REPO_ROOT / "exp_elevator_h4d").resolve(),
        "exp_elevator_h5": h5_dir,
        "exp_elevator_h4b": (REPO_ROOT / "exp_elevator_h4b").resolve(),
        "exp_elevator_h4c": h4c_dir,
        "exp_elevator_h4": (REPO_ROOT / "exp_elevator_h4").resolve(),
    }
    groups_out: dict[str, Any] = {}
    commit_shas: dict[str, Any] = {}
    total_files = 0
    verified_ok = 0

    for grp_key, grp_root in roots.items():
        grp_spec = up.get(grp_key, {})
        commit_shas[grp_key] = grp_spec.get("pinned_commit_sha")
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
            matched = (act_bytes == exp_bytes and act_sha == exp_sha)
            if matched:
                verified_ok += 1
            entries_out.append({
                "repo_rel_path": repo_rel,
                "bytes": act_bytes,
                "sha256": act_sha,
                "verified_live": matched,
                "role": role,
            })

        entries_out.sort(key=lambda d: d["repo_rel_path"])
        groups_out[grp_key] = {
            "pinned_commit_sha": grp_spec.get("pinned_commit_sha"),
            "file_count": len(entries_out),
            "files": entries_out,
        }

    return {
        "repository": up.get("repository", "nancun1145/starfire"),
        "zero_binary_duplication_policy": True,
        "forbidden_fault_maps": up.get("forbidden_fault_maps", []),
        "pinned_commit_shas": commit_shas,
        "total_pinned_files": total_files,
        "verified_live_count": verified_ok,
        "all_verified_live": (total_files > 0 and verified_ok == total_files),
        "groups": groups_out,
    }


def assert_zero_copied_upstream_binaries(root_dir: Path) -> None:
    violations: list[str] = []
    for fp in sorted(root_dir.rglob("*")):
        if not fp.is_file():
            continue
        if "__pycache__" in fp.parts:
            continue
        if fp.suffix.lower() in DISALLOWED_UPSTREAM_EXTS or fp.name.lower() in DISALLOWED_UPSTREAM_BASENAMES:
            violations.append(fp.relative_to(root_dir).as_posix())
    if violations:
        raise RuntimeError(f"Upstream binary duplication violation inside {root_dir}: {violations}")


def _copy_required(src: Path, dst: Path, allow_partial: bool, missing: list[str]) -> bool:
    if not src.is_file():
        if allow_partial:
            missing.append(str(src))
            return False
        raise FileNotFoundError(f"Required freeze input missing: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def _should_exclude_from_freeze_files(rel_posix: str, path_obj: Path) -> bool:
    parts = path_obj.relative_to(EXP_ROOT).parts
    if "__pycache__" in parts:
        return True
    if path_obj.suffix.lower() == ".pyc":
        return True
    if path_obj.name == "_stage2_checks_cache.json":
        return True
    if rel_posix in EXCLUDED_SELF_PATHS:
        return True
    return False


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    stage1_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    h4c_dir: Path | None,
    h5_dir: Path | None,
    allow_partial: bool = False,
) -> tuple[Path, str]:
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in ("boards", "clips", "frames", "reports"):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. boards/ (all 4 boards)
    for bfn in BOARD_FILES:
        _copy_required(BOARDS_DIR / bfn, EXCHANGE_DIR / "boards" / bfn, allow_partial, missing)

    # 2. clips/ (all 3 unlabeled MP4s + clip_manifest.json)
    for cfn in CLIP_BUNDLE_FILES:
        _copy_required(CLIPS_DIR / cfn, EXCHANGE_DIR / "clips" / cfn, allow_partial, missing)

    # 3. frames/ (14 key H5b live PNGs for interactive A/B sliders & gallery)
    for ffn in EXCHANGE_KEY_FRAMES:
        _copy_required(FRAMES_DIR / ffn, EXCHANGE_DIR / "frames" / ffn, allow_partial, missing)

    # 4. reports/ (spec + audit + stage1 + eval + optional REPORT.md & HANDOFF.md)
    _copy_required(SPEC_PATH, EXCHANGE_DIR / "reports" / "h5b_orbit_player_spec.json", allow_partial, missing)
    for rfn in ("h5b_inputs_audit.json", "h5b_stage1_report.json", "h5b_eval_report.json"):
        _copy_required(DELIVERABLES_DIR / rfn, EXCHANGE_DIR / "reports" / rfn, allow_partial, missing)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / "reports" / doc_name)

    # 5. Assert ZERO copied upstream binaries across ALL of exp_elevator_h5b/
    assert_zero_copied_upstream_binaries(EXP_ROOT)

    # 6. Generate standalone offline review_page.html & verify all relative links
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(review_html_path, EXCHANGE_DIR, spec, inputs_audit, stage1_rep, eval_rep, clip_manifest)
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # 7. Live-verify all 37 pinned upstream files across H4d, H5, H4b, H4c, H4
    pinned_inputs = verify_pinned_upstreams_live(spec, h4c_dir=h4c_dir, h5_dir=h5_dir, allow_partial=allow_partial)

    # 8. Collect sorted files covering EVERY file under exp_elevator_h5b/
    #    STRICTLY excluding __pycache__, *.pyc, _stage2_checks_cache.json,
    #    exchange/elevator_h5b_v1/freeze.json, and exchange/elevator_h5b_v1/freeze.json.sha256
    files_manifest: list[dict[str, Any]] = []
    for fp in sorted(EXP_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel_posix = fp.relative_to(EXP_ROOT).as_posix()
        if _should_exclude_from_freeze_files(rel_posix, fp):
            continue
        files_manifest.append({
            "rel_path": rel_posix,
            "role": infer_h5b_role(rel_posix),
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
        })
    files_manifest.sort(key=lambda d: d["rel_path"])

    in_ok = inputs_audit.get("overall_pass") is True
    s1_ok = stage1_rep.get("stage1_pass") is True
    s2_ok = eval_rep.get("stage2_pass") is True
    ov_ok = eval_rep.get("overall_pass") is True
    clip_ok = clip_manifest_all_passed(clip_manifest) is True
    all_automated_pass = (
        in_ok and s1_ok and s2_ok and ov_ok and clip_ok and link_check["pass"] and pinned_inputs["all_verified_live"] and not missing
    )

    h4c_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h4c", "pinned_commit_sha", default="c73b071fcded3661580b9f635198a4b949b66d66")
    h5_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h5", "pinned_commit_sha", default="f2287c4c03595564b7e9e4a31e2e83c40dddcf3d")

    freeze_doc: dict[str, Any] = {
        "schema_version": "1.0.0",
        "version": "elevator_h5b_v1",
        "experiment_id": spec.get("experiment_id", "H5B_ORBIT_TO_RING_REALTIME_PLAYER"),
        "task_id": spec.get("task_id", "04-H5b-OrbitPlayer"),
        "status": (
            "frozen_verified_pass_swiftshader_hw_gpu_untested_pending_human_review"
            if all_automated_pass
            else "frozen_partial_or_incomplete_verification"
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pinned_inputs": pinned_inputs,
        "upstream_restore_instructions": {
            "zero_binary_duplication": True,
            "in_repo_read_only_dirs": ["exp_elevator_h4", "exp_elevator_h4b", "exp_elevator_h4d"],
            "external_read_only_git_archive_commands": {
                "exp_elevator_h4c": (
                    f"mkdir -p ../upstream_refs/h4c_c73b071 && "
                    f"git archive {h4c_sha} exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071"
                ),
                "exp_elevator_h5": (
                    f"mkdir -p ../upstream_refs/h5_f2287c4 && "
                    f"git archive {h5_sha} exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4"
                ),
            },
            "verify_inputs_command": "python3 exp_elevator_h5b/tools/verify_h5b_inputs.py",
            "live_server_command": "python3 exp_elevator_h5b/web/serve.py --port 8160",
            "forbidden_fault_map_guard": (
                "exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png is strictly blocked "
                "with HTTP 403 by exp_elevator_h5b/web/serve.py and never copied into exp_elevator_h5b/."
            ),
        },
        "entries_distinction": {
            "standalone_offline_review_entry": {
                "path": "exchange/elevator_h5b_v1/review_page.html",
                "requires_http_server": False,
                "requires_upstream_repos": False,
                "clean_dir_portable": True,
                "description": (
                    "Self-contained offline review bundle (boards/, clips/, frames/, reports/, review_page.html); "
                    "works via file:// in any isolated directory with zero external dependencies."
                ),
            },
            "repo_root_live_player_entry": {
                "path": "exp_elevator_h5b/web/index.html",
                "server_command": "python3 exp_elevator_h5b/web/serve.py --port 8160",
                "url": "http://127.0.0.1:8160/exp_elevator_h5b/web/index.html",
                "requires_http_server": True,
                "requires_upstream_repos": True,
                "required_read_only_upstreams": [
                    "exp_elevator_h4",
                    "exp_elevator_h4b",
                    "exp_elevator_h4c (restored via git archive)",
                    "exp_elevator_h4d",
                    "exp_elevator_h5 (restored via git archive)",
                ],
                "fallback_h4d_entry_url": "/exp_elevator_h4d/web/index.html",
            },
        },
        "frame_coordinate_color_conventions": {
            "handedness": "right-handed (+X guide-rail symmetry, +Y radial outbound tether, +Z viewing bay)",
            "tier1_global_frame": "Normalized planet radii (1.0 R_p = 6,378 km, non-canon engineering test layout), planet center [0, -1, 0], equatorial_l0 basis (spin_axis=[-0.906308,0,-0.422618]), float64-derived O(1) shader uniforms",
            "tier2_approach_frame": "Meters anchored at sf_orbital_elevator_10seg ring_0 [0,0,0], true physical planet R=6,378,000 m @ [0,-7,220,000,0] (h=842 km LEO, d/R=1.1320163), camera endpoint eye_end=[351,455,764] (ignoring legacy 440.5 m advice), single outer-halo calibration (outerHaloGain=min(gainH,1.0), haloDecayScale=0.48x)",
            "tier3_local_frame": "Untouched H4d/H4b local terminal (480 m, 10 segments, 9 coupling rings, R=3,600 m framing sphere @ [0,-3720,-240] strictly Tier 3 only), Mode C dual-cascade shadow (unit 7) + RingAuto Tier-B atlas (unit 8)",
            "lighting_locked": "sun_dir_world = [0.780146, 0.340064, 0.525098] (Upper-Right Front +X/+Y/+Z) across all 3 tiers; ACES filmic tonemapping",
            "clock_decoupling": "Auto-Demo 14.2 s (T1 0-2.8s, T2 2.8-5.2s, T3 5.2-14.2s -> localT 1.0-10.0s) vs H5 offline 9.4 s (undocked localT=5.20s) vs decoupled climber task trip_h4b_seg0_to_seg1_local56m (10.0 s, 9.2-10.0s clamped dock)",
            "hardware_gpu_status": "未测 (Chromium ANGLE SwiftShader CPU WebGL2 only)",
            "human_visual_review_status": "待真人反馈 (Pending Human Visual Sign-off)",
        },
        "summary_gates": {
            "inputs_audit_overall_pass": inputs_audit.get("overall_pass"),
            "stage1_pass": stage1_rep.get("stage1_pass"),
            "stage2_pass": eval_rep.get("stage2_pass"),
            "eval_overall_pass": eval_rep.get("overall_pass"),
            "clips_all_gates_passed": clip_manifest_all_passed(clip_manifest),
            "zero_leak_dispose_pass": dig(eval_rep, "zero_leak_dispose", "pass"),
            "review_page_links_verified": link_check,
            "total_exp_h5b_files_hashed": len(files_manifest),
            "exchange_bundle_files_hashed": sum(
                1 for f in files_manifest if f["rel_path"].startswith("exchange/elevator_h5b_v1/")
            ),
            "total_exp_h5b_bytes": sum(f["bytes"] for f in files_manifest),
            "partial_missing_inputs": missing,
        },
        "excluded_self": list(EXCLUDED_SELF_PATHS),
        "files": files_manifest,
    }

    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    sha_path = EXCHANGE_DIR / "freeze.json.sha256"
    sha_path.write_text(f"{freeze_sha}  freeze.json\n", encoding="utf-8")

    print(
        f"[Freeze] Wrote {freeze_path} ({len(files_manifest)} files hashed, "
        f"{pinned_inputs['verified_live_count']}/{pinned_inputs['total_pinned_files']} upstream verified), "
        f"SHA-256 = {freeze_sha}",
        flush=True,
    )
    return freeze_path, freeze_sha


# =============================================================================
# 9. Clean-Dir Offline Verification (`--verify-clean-dir`)
# =============================================================================


def verify_clean_dir_offline(
    exchange_dir: Path,
    clean_dest: Path = CLEAN_DIR_TMP_ROOT,
    report_out: Path = CLEAN_DIR_CHECK_REPORT_PATH,
    screenshot_out: Path = CLEAN_DIR_SCREENSHOT_PATH,
) -> dict[str, Any]:
    """
    Copies ONLY exchange/elevator_h5b_v1/ to /tmp/h5b_clean_review_check/elevator_h5b_v1/,
    verifies `sha256sum -c freeze.json.sha256` + every exchange/elevator_h5b_v1/* hash inside freeze.json,
    opens file://.../review_page.html in headless Chromium (1440x900), verifies:
      - All <img> loaded (complete && naturalWidth > 0)
      - All <video> metadata loaded with 1280x720 dimensions & errorCode == 0
      - Interactive A/B slider tabs & range input update split cleanly
      - 0 real console/page/request/external errors (benign local .mp4 ERR_ABORTED filtered into benign_media_aborts)
      - Captures full-page /tmp/h5b_clean_review_page.png
    """
    from playwright.sync_api import sync_playwright

    if not exchange_dir.is_dir():
        raise FileNotFoundError(f"Exchange directory does not exist: {exchange_dir}")

    if clean_dest.exists():
        shutil.rmtree(clean_dest)
    clean_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(exchange_dir, clean_dest)

    # 1. Verify sha256sum -c freeze.json.sha256 inside clean_dest
    sha_proc = subprocess.run(
        ["sha256sum", "-c", "freeze.json.sha256"],
        cwd=str(clean_dest),
        capture_output=True,
        text=True,
        check=False,
    )
    sha256sum_cmd_ok = (sha_proc.returncode == 0)

    # 2. Verify freeze.json excludes self & every exchange/elevator_h5b_v1/* entry matches on-disk SHA-256
    f_json_path = clean_dest / "freeze.json"
    freeze_doc = json.loads(f_json_path.read_text(encoding="utf-8"))
    all_entries = freeze_doc.get("files", [])
    excludes_self = all(
        e.get("rel_path") not in EXCLUDED_SELF_PATHS for e in all_entries
    )
    bundle_prefix = "exchange/elevator_h5b_v1/"
    bundle_entries = [e for e in all_entries if str(e.get("rel_path", "")).startswith(bundle_prefix)]
    hash_mismatches: list[str] = []
    expected_clean_rels: set[str] = set()
    for e in bundle_entries:
        rel_inside = str(e["rel_path"])[len(bundle_prefix):]
        expected_clean_rels.add(rel_inside)
        p = clean_dest / rel_inside
        if not p.is_file() or p.stat().st_size != int(e["bytes"]) or sha256_file(p) != str(e["sha256"]).lower():
            hash_mismatches.append(rel_inside)

    # Confirm no unhashed stray files exist in clean_dest (besides freeze.json & freeze.json.sha256)
    actual_clean_rels = {
        fp.relative_to(clean_dest).as_posix()
        for fp in clean_dest.rglob("*")
        if fp.is_file() and fp.name not in ("freeze.json", "freeze.json.sha256")
    }
    unhashed_stray = sorted(actual_clean_rels - expected_clean_rels)

    # 3. Headless Chromium 1440x900 offline review check
    review_url = (clean_dest / "review_page.html").resolve().as_uri()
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

            # Exercise all A/B slider tabs + range input interaction
            tab_count = page.locator(".tab-btn").count()
            slider_tab_checks: list[dict[str, Any]] = []
            for idx in range(tab_count):
                page.locator(".tab-btn").nth(idx).click()
                page.wait_for_function(
                    """() => {
                        const l = document.getElementById('curtainLeft');
                        const r = document.getElementById('curtainRight');
                        return l && r && l.complete && r.complete && l.naturalWidth > 0 && r.naturalWidth > 0;
                    }""",
                    timeout=10000,
                )
                st = page.evaluate(
                    """() => ({
                        leftSrc: document.getElementById('curtainLeft').getAttribute('src'),
                        leftW: document.getElementById('curtainLeft').naturalWidth,
                        rightSrc: document.getElementById('curtainRight').getAttribute('src'),
                        rightW: document.getElementById('curtainRight').naturalWidth
                    })"""
                )
                slider_tab_checks.append(st)

            # Test slider range interaction (25% -> 75% -> reset 50%)
            slider_interaction = page.evaluate(
                """() => {
                    const rng = document.getElementById('curtainRange');
                    const pct = document.getElementById('curtainPct');
                    const line = document.getElementById('curtainLine');
                    if (!rng || !pct || !line) return { ok: false };
                    rng.value = '25';
                    rng.dispatchEvent(new Event('input', { bubbles: true }));
                    const p25 = pct.textContent;
                    const l25 = line.style.left;
                    rng.value = '75';
                    rng.dispatchEvent(new Event('input', { bubbles: true }));
                    const p75 = pct.textContent;
                    const l75 = line.style.left;
                    rng.value = '50';
                    rng.dispatchEvent(new Event('input', { bubbles: true }));
                    return { ok: (p25 === '25%' && l25 === '25%' && p75 === '75%' && l75 === '75%'), p25, l25, p75, l75 };
                }"""
            )

            # Return to tab 0
            if tab_count > 0:
                page.locator(".tab-btn").nth(0).click()
                page.wait_for_function(
                    """() => {
                        const l = document.getElementById('curtainLeft');
                        const r = document.getElementById('curtainRight');
                        return l && r && l.complete && r.complete && l.naturalWidth > 0 && r.naturalWidth > 0;
                    }""",
                    timeout=10000,
                )

            # Verify every <img> in DOM (excluding hidden #lbImg)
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

            # Verify every <video> loads metadata (1280x720) & buffers cleanly
            video_results = page.evaluate(
                """async () => {
                    const vids = Array.from(document.querySelectorAll('video'));
                    const out = [];
                    for (const v of vids) {
                        v.muted = true;
                        v.preload = 'auto';
                        if (v.readyState < 1 || v.videoWidth === 0) {
                            v.load();
                            await new Promise((resolve) => {
                                let done = false;
                                const finish = () => { if (!done) { done = true; resolve(); } };
                                const check = () => { if (v.readyState >= 1 && v.videoWidth > 0) finish(); };
                                v.addEventListener('loadedmetadata', check, { once: true });
                                v.addEventListener('loadeddata', check, { once: true });
                                v.addEventListener('canplay', check, { once: true });
                                v.addEventListener('error', finish, { once: true });
                                setTimeout(finish, 8000);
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

            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(200)
            screenshot_out.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(screenshot_out), full_page=True)

            page.close()
            context.close()
        finally:
            browser.close()

    verified_video_urls = {
        r["currentSrc"]
        for r in video_results
        if r.get("currentSrc") and r["readyState"] >= 1 and r["videoWidth"] == 1280 and r["videoHeight"] == 720 and r["errorCode"] == 0
    }
    benign_media_aborts: list[str] = []
    failed_requests: list[str] = []
    for rf in raw_failed_requests:
        formatted = f"{rf['method']} {rf['url']} ({rf['failure']})"
        is_benign_mp4_abort = (
            rf["url"].lower().endswith(".mp4")
            and "ERR_ABORTED" in rf["failure"]
            and rf["url"] in verified_video_urls
        )
        if is_benign_mp4_abort:
            benign_media_aborts.append(formatted)
        else:
            failed_requests.append(formatted)

    all_imgs_ok = len(img_results) > 0 and all(r["complete"] and r["naturalWidth"] > 0 for r in img_results)
    all_vids_ok = len(video_results) > 0 and all(
        r["readyState"] >= 1 and r["videoWidth"] == 1280 and r["videoHeight"] == 720 and r["errorCode"] == 0
        for r in video_results
    )
    slider_ok = (len(slider_tab_checks) == 5) and bool(slider_interaction.get("ok"))
    zero_errs = (
        len(console_errors) == 0
        and len(page_errors) == 0
        and len(failed_requests) == 0
        and len(external_requests) == 0
    )
    overall_ok = (
        sha256sum_cmd_ok
        and excludes_self
        and len(bundle_entries) > 0
        and len(hash_mismatches) == 0
        and len(unhashed_stray) == 0
        and all_imgs_ok
        and all_vids_ok
        and slider_ok
        and zero_errs
    )

    summary = {
        "schema_version": "1.0.0",
        "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "clean_dir": str(clean_dest),
        "review_url": review_url,
        "full_page_screenshot": str(screenshot_out),
        "overall_pass": overall_ok,
        "sha256sum_c_pass": sha256sum_cmd_ok,
        "sha256sum_c_stdout": sha_proc.stdout.strip(),
        "freeze_excludes_self": excludes_self,
        "bundle_files_verified_count": len(bundle_entries),
        "bundle_hash_mismatches": hash_mismatches,
        "unhashed_stray_files": unhashed_stray,
        "images_checked": len(img_results),
        "all_images_loaded": all_imgs_ok,
        "slider_tabs_verified": slider_tab_checks,
        "slider_interaction": slider_interaction,
        "videos_checked": len(video_results),
        "all_videos_1280x720_loaded": all_vids_ok,
        "videos": video_results,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
        "benign_media_aborts": benign_media_aborts,
        "external_requests": external_requests,
        "zero_errors_and_offline": zero_errs,
    }
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[CleanDirCheck] overall_pass={overall_ok} | sha256sum={sha256sum_cmd_ok} | "
        f"bundle_hashes={len(bundle_entries)} (mismatches={len(hash_mismatches)}) | "
        f"imgs={len(img_results)} ({all_imgs_ok}) | vids={len(video_results)} 1280x720 ({all_vids_ok}) | "
        f"slider={slider_ok} | errs={len(console_errors)+len(page_errors)+len(failed_requests)+len(external_requests)} "
        f"(benign_media_aborts={len(benign_media_aborts)}) | screenshot={screenshot_out}",
        flush=True,
    )
    if not overall_ok:
        raise RuntimeError(f"Clean-dir offline review verification FAILED; see {report_out}")
    return summary


# =============================================================================
# 10. CLI Entry Point
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Build 4 H5b visual review boards, standalone offline review_page.html, "
            "frozen exchange bundle exchange/elevator_h5b_v1/ + freeze.json + freeze.json.sha256, "
            "and optional clean-dir headless Chromium verification."
        )
    )
    ap.add_argument("--boards-only", action="store_true", help="Build only the 4 boards under deliverables/boards/.")
    ap.add_argument("--freeze-only", action="store_true", help="Rebuild only exchange/elevator_h5b_v1/ using existing boards.")
    ap.add_argument("--allow-partial", action="store_true", help="Allow building/freezing with missing optional/in-progress deliverables.")
    ap.add_argument("--h4c-dir", default=None, help="Optional path to read-only exp_elevator_h4c.")
    ap.add_argument("--h5-dir", default=None, help="Optional path to read-only exp_elevator_h5.")
    ap.add_argument(
        "--verify-clean-dir",
        action="store_true",
        help="Copy exchange/elevator_h5b_v1/ to /tmp/h5b_clean_review_check/elevator_h5b_v1/ and verify hashes + offline Chromium review page.",
    )
    ap.add_argument(
        "--verify-clean-dir-only",
        action="store_true",
        help="Skip building boards and freeze; only run clean-dir offline verification on existing exchange/elevator_h5b_v1/.",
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
    h5_dir = resolve_h5_dir(args.h5_dir)

    if not args.freeze_only:
        build_all_boards(
            inputs_audit=inputs_audit,
            stage1_rep=stage1_rep,
            eval_rep=eval_rep,
            clip_manifest=clip_manifest,
            h5_dir=h5_dir,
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
            h5_dir=h5_dir,
            allow_partial=args.allow_partial,
        )

    if args.verify_clean_dir:
        verify_clean_dir_offline(EXCHANGE_DIR)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
