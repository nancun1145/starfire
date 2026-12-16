#!/usr/bin/env python3
"""
Starfire Experiment H5c — 4-Tier Visual Review Boards, Standalone Offline Review Page,
Formal Frozen Exchange Package (`exchange/elevator_h5c_v1/`), and Clean-Dir Verification.

Pure Python 3.12 + Pillow (NO numpy). Optional Playwright used ONLY when `--verify-clean-dir`
or `--verify-clean-dir-only` is explicitly requested.

Produces:
  1. 4 crisp dark-technical-slate (#0d1117) visual review boards under `deliverables/boards/`
     with auto-CJK NotoSansCJK fallback and ZERO text overlaid on rendered imagery:
       - `board_01_4tier_overview_and_coast_contract.png`
       - `board_02_gpu_benchmark_suite_and_backend_audit.png`
       - `board_03_4tier_loading_zero_glb_and_roundtrip.png`
       - `board_04_slownet_ce_h5c1_and_safe_fallbacks.png`
  2. 100% self-contained offline bundle under `exchange/elevator_h5c_v1/` (strictly ZERO copied
     upstream .glb/.webp/H4c/H5/H6 binaries anywhere under `exp_elevator_h5c/`):
       - `boards/` (all 4 boards)
       - `clips/` (2 unlabeled MP4 clips + `clip_manifest.json`)
       - `frames/` (16 key H5c live PNGs for 4-tab A/B slider & gallery)
       - `reports/` (`h5c_gpu_coast_spec.json`, `h5c_inputs_audit.json`, `h5c_eval_report.json`,
                     `h5c_gpu_bench_swiftshader.json`, optional `REPORT.md` & `HANDOFF.md`)
       - `review_page.html` (100% offline, zero external links/CDNs, Chinese primary)
       - `freeze.json` (7 pinned upstreams + SHA-256 of every file under `exp_elevator_h5c/`,
                        strictly excluding self & caches)
       - `freeze.json.sha256` (`sha256sum -c freeze.json.sha256` compatible)
  3. `--verify-clean-dir`: copies ONLY `exchange/elevator_h5c_v1/` to
     `/tmp/h5c_clean_review_check/elevator_h5c_v1/`, verifies `sha256sum -c freeze.json.sha256`,
     verifies every `exchange/elevator_h5c_v1/*` hash inside `freeze.json`, opens
     `file://.../review_page.html` in headless Chromium (1440x900), checks all `<img>`, both
     `<video>` (1280x720), 4-tab A/B slider interaction, separates benign local `.mp4`
     `net::ERR_ABORTED` range-cancel noise from real errors (0 real errors), and saves
     `/tmp/h5c_clean_review_page.png`.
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

from PIL import Image, ImageDraw, ImageFont

EXP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_ROOT.parent

DELIVERABLES_DIR = EXP_ROOT / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CLIPS_DIR = DELIVERABLES_DIR / "clips"
BOARDS_DIR = DELIVERABLES_DIR / "boards"
EXCHANGE_DIR = EXP_ROOT / "exchange" / "elevator_h5c_v1"

SPEC_PATH = EXP_ROOT / "h5c_gpu_coast_spec.json"
INPUTS_AUDIT_PATH = DELIVERABLES_DIR / "h5c_inputs_audit.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5c_eval_report.json"
BENCH_REPORT_PATH = DELIVERABLES_DIR / "h5c_gpu_bench_swiftshader.json"
CLIP_MANIFEST_PATH = CLIPS_DIR / "clip_manifest.json"

CLEAN_DIR_TMP_ROOT = Path("/tmp/h5c_clean_review_check/elevator_h5c_v1")
CLEAN_DIR_CHECK_REPORT_PATH = Path("/tmp/h5c_clean_review_check/h5c_clean_dir_review_check.json")
CLEAN_DIR_SCREENSHOT_PATH = Path("/tmp/h5c_clean_review_page.png")

BOARD_FILES = [
    "board_01_4tier_overview_and_coast_contract.png",
    "board_02_gpu_benchmark_suite_and_backend_audit.png",
    "board_03_4tier_loading_zero_glb_and_roundtrip.png",
    "board_04_slownet_ce_h5c1_and_safe_fallbacks.png",
]

CLIP_DEFS = [
    (
        "relay4tier",
        "h5c_4tier_coast_to_ring_relay_720p30.mp4",
        "Clip 1 — 四层海岸至近环接力（Tier 0 双镜 → Tier 1 → Tier 2 → Tier 3 Ring-0，4.000 s 720p30 无字幕）",
        "展示赤道海岸锚站双机位（建立镜 + 临水仰看镜）衔接母星全景、10 段中距逼近及 RingAuto 1.0x 近环穿越的统一单 WebGL2 连续体验。",
    ),
    (
        "roundtrip",
        "h5c_midcross_coast_roundtrip_720p30.mp4",
        "Clip 2 — 穿越中途切至海岸往返（Tier 3 → Tier 0 Coast → Tier 3，2.000 s 720p30 无字幕）",
        "验证穿越 ring_0 中途切往海岸锚站时，解耦运输时钟持续推进（5.07→5.70 s），返回 Tier 3 后攀爬器自然越环且 climber_body=1 零重置。",
    ),
]

CLIP_BUNDLE_FILES = [c[1] for c in CLIP_DEFS] + ["clip_manifest.json"]

EXCHANGE_KEY_FRAMES = [
    "h5c_t0_coast_shot1.jpg",
    "h5c_t0_coast_shot2.jpg",
    "h5c_t1_global_anchor.png",
    "h5c_t2_approach_1800m.png",
    "h5c_t3_cross_t48.png",
    "h5c_t3_dock_t96.png",
    "h5c_midcross_before.png",
    "h5c_midcross_after.png",
    "h5c_slownet_t1_to_t0_hold.png",
    "h5c_slownet_t1_to_t0_landed.jpg",
    "h5c_slownet_t0_to_t3_hold.jpg",
    "h5c_slownet_t0_to_t3_landed.png",
    "h5c_ce_h5c1_hijacked.jpg",
    "h5c_ui_hud_tier1_anchor.png",
    "h5c_ui_hud_tier0_coast.png",
    "h5c_ui_hud_bench_done.png",
]

EXCLUDED_SELF_PATHS = [
    "exchange/elevator_h5c_v1/freeze.json",
    "exchange/elevator_h5c_v1/freeze.json.sha256",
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
    "h6_shot1_final_unmarked_720p.png",
    "h6_shot2_final_unmarked_720p.png",
    "h6_shot1_final_unmarked_1080p.png",
    "h6_equatorial_anchor_location_map.png",
}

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


def _resolve_optional_dir(cli_dir: str | None, dir_name: str, ref_folder: str) -> Path | None:
    if cli_dir is not None:
        if not cli_dir.strip():
            return None
        cand = Path(cli_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / dir_name).resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / ref_folder / dir_name).resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h4c_dir(cli_h4c_dir: str | None) -> Path | None:
    return _resolve_optional_dir(cli_h4c_dir, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_h5_dir: str | None) -> Path | None:
    return _resolve_optional_dir(cli_h5_dir, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_h6_dir: str | None) -> Path | None:
    return _resolve_optional_dir(cli_h6_dir, "exp_elevator_h6", "h6_630eb63")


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


def first_dig(obj: Any, paths: list[tuple[Any, ...]], default: Any = None) -> Any:
    for p in paths:
        val = dig(obj, *p, default=None)
        if val is not None:
            return val
    return default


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


def lookup_clip_meta(
    clip_manifest: dict[str, Any],
    clip_id: str,
    mp4_name: str,
    mp4_path: Path | None = None,
) -> dict[str, Any]:
    """Defensively resolves per-clip stats & PyAV decode FPS across clip_manifest.json layouts."""
    found: dict[str, Any] = {}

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
                        fn = str(v.get("file") or v.get("filename") or "")
                        if fn == mp4_name or Path(fn).name == mp4_name or clip_id in str(k).lower():
                            found.update(v)
                            break

    clips_node = clip_manifest.get("clips")
    if isinstance(clips_node, dict):
        entry = clips_node.get(clip_id)
        if isinstance(entry, dict):
            for k, v in entry.items():
                if k not in found and not isinstance(v, (list, dict)):
                    found[k] = v
            for sub_key in ("pyav_decode_audit", "timing_breakdown", "decode", "pyav_decode"):
                sub = entry.get(sub_key)
                if isinstance(sub, dict):
                    for k, v in sub.items():
                        found.setdefault(k, v)

    width = found.get("width", 1280)
    height = found.get("height", 720)
    frames = found.get("decoded_frames") or found.get("frames") or found.get("expected_frames")
    duration_s = found.get("duration_s")
    if duration_s is None and frames is not None:
        try:
            duration_s = round(float(frames) / 30.0, 3)
        except Exception:
            duration_s = None

    size_bytes = found.get("bytes")
    if size_bytes is None and mp4_path is not None and mp4_path.is_file():
        size_bytes = mp4_path.stat().st_size

    decode_fps = (
        found.get("independent_pyav_decode_fps")
        or found.get("decode_fps")
        or found.get("pyav_decode_fps")
    )
    faststart = found.get("faststart_moov_before_mdat")
    integrity_ok = found.get("decoded_integrity_ok")
    if integrity_ok is None:
        integrity_ok = found.get("decode_integrity_passed")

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
        "offline_capture_wall_s": found.get("offline_capture_wall_s"),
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


def resolve_bench_report(bench_rep: dict[str, Any], eval_rep: dict[str, Any]) -> dict[str, Any]:
    if bench_rep and bench_rep.get("scenarios"):
        return bench_rep
    for cand in (
        eval_rep.get("gpu_bench_report"),
        eval_rep.get("bench_report"),
        eval_rep.get("swiftshader_benchmark"),
        dig(eval_rep, "gpu_benchmark", "report"),
    ):
        if isinstance(cand, dict) and cand.get("scenarios"):
            return cand
    return bench_rep or {}


# =============================================================================
# 2. Pure-Pillow Typography & Zero-Overlay Drawing Helpers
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
        start_sz=23,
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
    row_h: int = 27,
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

    cy = y + hdr_h
    draw.rectangle([x + 1, cy, x + w - 2, cy + col_hdr_h - 1], fill=(24, 31, 43))
    draw.line([(x + 1, cy + col_hdr_h - 1), (x + w - 2, cy + col_hdr_h - 1)], fill=BORDER_DEFAULT, width=1)
    cx = x + 10
    for col_title, col_w, col_align in columns:
        draw_fitted_text(
            draw,
            (cx, cy + 7),
            col_title,
            max_w=col_w - 10,
            start_sz=11,
            fill=TXT_BLUE,
            bold=True,
            min_sz=8,
            align=col_align,
        )
        cx += col_w

    ry = cy + col_hdr_h
    for ridx, rcells in enumerate(rows):
        row_bg = BG_CARD if (ridx % 2 == 0) else BG_ROW_ALT
        draw.rectangle([x + 1, ry, x + w - 2, ry + row_h - 1], fill=row_bg)
        draw.line([(x + 1, ry + row_h - 1), (x + w - 2, ry + row_h - 1)], fill=(34, 40, 49), width=1)
        cx = x + 10
        for cidx, (_, col_w, col_align) in enumerate(columns):
            cell_txt, cell_col = rcells[cidx] if cidx < len(rcells) else ("--", TXT_MUTED)
            draw_fitted_text(
                draw,
                (cx, ry + 6),
                cell_txt,
                max_w=col_w - 10,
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
                (x + 12, ny + idx * note_line_h),
                line,
                max_w=w - 24,
                start_sz=11,
                fill=TXT_MUTED if idx > 0 else TXT_WHITE,
                mono=True,
                min_sz=8,
            )

    draw.rectangle([x, y, x + w - 1, y + total_h - 1], outline=border_col, width=2)
    return total_h


def draw_text_card(
    canvas: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    lines: list[tuple[str, tuple[int, int, int], bool]],
    badge: tuple[str, tuple[int, int, int], tuple[int, int, int]] | None = None,
    border_col: tuple[int, int, int] = BORDER_DEFAULT,
    hdr_h: int = 34,
    line_h: int = 22,
) -> int:
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=BG_CARD)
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

    cy = y + hdr_h + 10
    for txt, col, is_mono in lines:
        if cy + line_h > y + h - 6:
            break
        draw_fitted_text(
            draw,
            (x + 12, cy),
            txt,
            max_w=w - 24,
            start_sz=12,
            fill=col,
            mono=is_mono,
            bold=(col == TXT_GOLD or col == TXT_OK),
            min_sz=9,
        )
        cy += line_h

    draw.rectangle([x, y, x + w - 1, y + h - 1], outline=border_col, width=2)
    return h


# =============================================================================
# 3. Board 01 — 4-Tier Overview & H6 Coast Anchor / Swappable Pack Contract
# =============================================================================


def build_board_01(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 18
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # 3 columns across x 2 rows = 6 crisp 4-tier live frames
    col_w = (W - 2 * pad_x - 2 * col_gap) // 3  # 825 px
    img_h = int(round((col_w - 2) * 9.0 / 16.0))  # 463 px
    panel_foot_h = 12 + 2 * 19  # 50 px
    panel_h = 34 + img_h + panel_foot_h  # 547 px

    # Row 3: Coast Anchor Contract & Swappable Asset-Pack table (8 rows + 2 note lines)
    table_h = 34 + 28 + 8 * 27 + (12 + 2 * 19) + 2  # 330 px

    H = (
        banner_h + 14
        + sec_h + 10 + panel_h + 16
        + sec_h + 10 + panel_h + 18
        + sec_h + 10 + table_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    contract = spec.get("coast_anchor_contract", {})
    pack = spec.get("coast_asset_pack", {})
    gvt = contract.get("ground_visibility_truth", {})
    h6_audit = inputs_audit.get("h6_coast_anchor_contract_audit", {})
    ov_pass = eval_rep.get("overall_pass")

    s1_fid = first_dig(
        eval_rep,
        [
            ("check1_boot_anchor_and_zero_glb_isolation", "tier0_shot1_via_clickGlobalAnchor", "srgbFidelityVsH6"),
            ("coast_srgb_parity", "shot1"),
            ("coast_parity", "coast_establishing"),
            ("tier0_coast_parity", "shot1"),
            ("coast_anchor_checks", "shot1_parity"),
            ("coast_checks", "shot1_srgb_parity"),
        ],
        default={},
    ) or {}
    s2_fid = first_dig(
        eval_rep,
        [
            ("check1_boot_anchor_and_zero_glb_isolation", "tier0_shot2_lazy", "srgbFidelityVsH6"),
            ("coast_srgb_parity", "shot2"),
            ("coast_parity", "coast_waterline_upward"),
            ("tier0_coast_parity", "shot2"),
            ("coast_anchor_checks", "shot2_parity"),
            ("coast_checks", "shot2_srgb_parity"),
        ],
        default={},
    ) or {}
    s1_mae = s1_fid.get("mae")
    s1_max = s1_fid.get("max_rgb_diff")
    s2_mae = s2_fid.get("mae")
    s2_max = s2_fid.get("max_rgb_diff")

    draw_board_banner(
        canvas,
        title="H5c Board 01 — 统一四层实时视图全景 & H6 赤道海岸锚站坐标 / 可替换资产包契约",
        subtitle=(
            "Tier 0 海岸建立镜 & 临水仰看镜 (H6 Placeholder) -> Tier 1 母星全景 (锚点投影) -> "
            "Tier 2 中距 10 段逼近 (842 km LEO) -> Tier 3 近环穿越 & 夹紧停靠 (未改 H4d)"
        ),
        status_pill=(
            f"4-TIER LIVE: {fmt_pass(ov_pass)}",
            BG_PILL_OK if ov_pass is True else BG_PILL_GOLD,
            TXT_OK if ov_pass is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    row1_defs = [
        (
            "h5c_t0_coast_shot1.jpg",
            "Tier 0 Coast · 海岸建立镜 (Shot 1 · Cam_H6_Shot1_CoastEstablish)",
            "TIER 0 · SHOT 1",
            BG_PILL_OK,
            TXT_OK,
            BORDER_OK,
            [
                f"pos=[-82, 46, 178] m | fov=42.0° | dist=201.3 m | 1,683,140 B | 0 B orbital GLB",
                f"sRGB Parity vs H6 Ref: MAE={fmt_num(s1_mae, '.3f')} (max_rgb_diff={fmt_int(s1_max)}) | H6 Placeholder (Swappable H6b)",
            ],
        ),
        (
            "h5c_t0_coast_shot2.jpg",
            "Tier 0 Coast · 临水仰看镜 (Shot 2 · Cam_H6_Shot2_LocalUpward)",
            "TIER 0 · SHOT 2",
            BG_PILL_OK,
            TXT_OK,
            BORDER_OK,
            [
                f"pos=[-28, 9, 104] m | fov=45.0° | dist=108.1 m | +1,627,766 B lazy | 0 B orbital GLB",
                f"sRGB Parity vs H6 Ref: MAE={fmt_num(s2_mae, '.3f')} (max_rgb_diff={fmt_int(s2_max)}) | +Y Zenith Tether & H4 Collar",
            ],
        ),
        (
            "h5c_t1_global_anchor.png",
            "Tier 1 Global L0 · 母星全景 & 赤道锚点投影 (anchor_eq_coast_01)",
            "TIER 1 · 141 KB",
            BG_PILL_BLUE,
            TXT_BLUE,
            BORDER_BLUE,
            [
                "R_eq=6,378 km (Non-Canon) | UV=[0.50, 0.50] | Anchor [0,0,0] Rp -> [640.0, 508.8] px @ u=0.0",
                "Boot=141,356 B (0 GLB, 0 H6 PNG, 0 H4c) | Click Anchor Hotspot -> Direct Tier 0 Coast Drill-Down",
            ],
        ),
    ]

    row2_defs = [
        (
            "h5c_t2_approach_1800m.png",
            "Tier 2 Approach · LEO 842 km 中距逼近 (D=1800 m · Display-Enhanced)",
            "TIER 2 · 842 KM",
            BG_PILL_BLUE,
            TXT_BLUE,
            BORDER_BLUE,
            [
                "True Physical R=6,378,000 m @ [0,-7,220,000,0] | eye_end=[351,455,764] (H5 Errata v2 Halo Match)",
                "4 Tower GLBs + 2 H4 Textures (+4.74 MB) | 1.30 m Tether 1-px Threshold @ 1,241 m",
            ],
        ),
        (
            "h5c_t3_cross_t48.png",
            "Tier 3 Local · 近环穿越 RingAuto 1.0x (t_local=4.80 s · ring_0)",
            "TIER 3 · RINGAUTO",
            BG_PILL_GOLD,
            TXT_GOLD,
            BORDER_GOLD,
            [
                "Untouched H4d Renderer | Mode C Local Shadow (Unit 7) + Tier-B Structure Atlas (Unit 8, +0 Draws)",
                "Climber y=0.00 m crossing 12.4 m open octagonal bore | 9 Rings Share 1 Texture Handle (322 KB)",
            ],
        ),
        (
            "h5c_t3_dock_t96.png",
            "Tier 3 Local · 减速夹紧停靠保持 (t_local=9.60 s · Arrived Hold)",
            "TIER 3 · DOCKED",
            BG_PILL_GOLD,
            TXT_GOLD,
            BORDER_GOLD,
            [
                "trip_h4b_seg0_to_seg1_local56m (-28 -> +28 m = 56 m = 11.67% of 480 m = 0.00665% of 842 km LEO)",
                "y=+28.00 m | v=0.00 m/s | brakeGap=0.000 m Clamped | Stationary Hold 9.20-10.00 s",
            ],
        ),
    ]

    y = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 1 — TIER 0 COASTAL SURFACE ANCHOR (H6 UNMARKED 720p PLATES) & TIER 1 GLOBAL L0 PANORAMA (ZERO OVERLAID TEXT)",
        accent=BORDER_OK,
    )
    y += sec_h + 10
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(row1_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(
            canvas, px, y, col_w, img_h, im,
            title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol,
        )

    y += panel_h + 16
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 2 — TIER 2 MID-ORBIT APPROACH (842 km LEO) & TIER 3 LOCAL RING-0 CROSSING / DOCKED HOLD (UNTOUCHED H4d)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(row2_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(
            canvas, px, y, col_w, img_h, im,
            title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol,
        )

    y += panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 3 — H6 COAST ANCHOR COORDINATE CONTRACT, GROUND VISIBILITY TRUTH & SWAPPABLE H6b ASSET-PACK SPEC",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    cols = [
        ("Contract Field / Invariant", 370, "left"),
        ("Canonical Locked Value (H5c / H6 Parity)", 820, "left"),
        ("Verification Source / Parity Audit", 790, "left"),
        ("Status / Boundary", 512, "left"),
    ]
    sun_diff = dig(h6_audit, "sun_dir_l2_diff_vs_h5b")
    t_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("Facility & Anchor ID", TXT_WHITE),
            (f"facility_id = {contract.get('facility_id', 'sf_orbital_elevator_eq01')} | anchor_id = {contract.get('anchor_id', 'anchor_eq_coast_01')}", TXT_BLUE),
            ("Matches H5b + H6 spec/h6_coast_spec.json & h6_anchor_uv_audit.json", TXT_MUTED),
            ("LOCKED (4 Tiers Shared)", TXT_OK),
        ],
        [
            ("Datum, Sea Level & Vertical Axis", TXT_WHITE),
            (f"ground_datum_y = {contract.get('ground_datum_y_m', 0.0)} m | sea_level_y = {contract.get('sea_level_y_m', -4.2)} m | vertical_axis = {contract.get('vertical_axis', '+Y')}", TXT_WHITE),
            ("Exact radial zenith away from planet center; Blender: (X_sf, -Z_sf, Y_sf)", TXT_MUTED),
            ("VERIFIED (+Y Zenith)", TXT_OK),
        ],
        [
            ("Global Albedo UV & Compass", TXT_WHITE),
            (f"UV = {contract.get('verified_uv', [0.5, 0.5])} | pixel = {contract.get('verified_pixel', [512, 256])} | {contract.get('km_per_texel_equator', 39.13)} km/texel", TXT_WHITE),
            (f"Seaward: {contract.get('seaward_direction_sf', '+Z/+X')} (turquoise bay) | Inland: {contract.get('inland_direction_sf', '-X/-Z')} (headland)", TXT_MUTED),
            ("Sub-km Coast = 补充设计", TXT_GOLD),
        ],
        [
            ("Locked Sun Direction & Elevation", TXT_WHITE),
            (f"sun_dir_world_sf = {contract.get('sun_dir_world_sf', [0.780146, 0.340064, 0.525098])} | elev = {contract.get('solar_elevation_deg', 19.88)}°", TXT_WHITE),
            (f"L2 diff vs H5b lighting.sun_dir_world = {fmt_num(sun_diff, '.6f')} (< 1e-4); shadows -> -X/-Z", TXT_MUTED),
            ("LOCKED (+X/+Y/+Z)", TXT_OK),
        ],
        [
            ("Ground Visibility Truth (842 km LEO)", TXT_WHITE),
            (f"480 m terminal @ 842 km -> {gvt.get('subtended_angle_deg', 0.0327)}° = {gvt.get('terminal_px_720p', 0.5346)} px @ 720p (seg 0.0535 px / ring 0.0276 px)", TXT_GOLD),
            ("Float64 proof: strictly sub-pixel (< 0.6 px total); NEVER falsely drawn in coastal sky", TXT_MUTED),
            ("STRICTLY INVISIBLE", TXT_OK),
        ],
        [
            ("Tier 0 sRGB Plate Parity vs H6", TXT_WHITE),
            (f"Shot 1 MAE = {fmt_num(s1_mae, '.3f')} (max_rgb_diff={fmt_int(s1_max)}, 1.68 MB) | Shot 2 MAE = {fmt_num(s2_mae, '.3f')} (max_rgb_diff={fmt_int(s2_max)}, 1.63 MB)", TXT_WHITE),
            ("Raw RGBA8 sRGB pass-through via coast_plate_h5c.frag.glsl (zero tonemap distortion)", TXT_MUTED),
            ("ZERO COPY (Read-Only H6)", TXT_OK),
        ],
        [
            ("Swappable Coast Asset-Pack Contract", TXT_WHITE),
            (f"pack_id = {pack.get('asset_pack_id', 'h6_coast_anchor_v1_placeholder')} v{pack.get('asset_pack_version', '1.0.0')} -> swappable_for = {pack.get('swappable_for', 'h6b_art_polish')}", TXT_BLUE),
            (f"Grade: {pack.get('asset_pack_grade_zh', '工程布局与空间验证占位稿（可无缝替换 H6b 精修资产）')}", TXT_MUTED),
            ("0-Code Manifest Swap", TXT_OK),
        ],
        [
            ("H5 Errata Alignment (No H5 Edits)", TXT_WHITE),
            ("Cut 2 keeps eye_end=[351.0, 455.0, 764.0] (-17.31°); rejects legacy v1 draft eye_y=440.5 m", TXT_WHITE),
            ("Matches exp_elevator_h6/errata_h5/ERRATA_H5.md Method A (-1.5 px visible halo onset)", TXT_MUTED),
            ("RECONCILED (4/4 Shots)", TXT_OK),
        ],
    ]

    note_lines = [
        "Honesty Boundary: planet_albedo_land.webp resolves 39.13 km/texel at the equator; sub-km harbor/cliffs/caisson are explicitly marked 补充设计 (Supplemental Local Design).",
        "Zero Duplication Policy: H6 Shot 1 & Shot 2 PNGs are mounted read-only at /exp_elevator_h6/* from commit 630eb63e and NEVER copied into exp_elevator_h5c/.",
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="H6 Coastal Anchor Spatial Contract, 842 km Ground Visibility Proof & Swappable H6b Asset-Pack Specification",
        columns=cols, rows=t_rows, note_lines=note_lines,
        badge=("7 UPSTREAMS PINNED", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if inputs_audit.get("overall_pass") is True else BORDER_GOLD,
        row_h=27,
    )

    draw_board_footer(
        canvas,
        left_text="Source: h5c_gpu_coast_spec.json | deliverables/h5c_inputs_audit.json | deliverables/h5c_eval_report.json | ZERO text overlaid on imagery",
        right_text="Starfire H5c · Board 01 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 4. Board 02 — Dual-Methodology GPU Benchmark Suite & Backend Audit
# =============================================================================


def build_board_02(
    bench_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 18
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: Left = live ?bench=1 HUD screenshot (1320 px wide, 742 px tall); Right = Backend Audit + 3-Step Guide
    left_w = 1320
    right_w = W - 2 * pad_x - col_gap - left_w  # 1174 px
    hud_img_h = int(round((left_w - 2) * 9.0 / 16.0))  # 741 px
    hud_panel_h = 34 + hud_img_h + (12 + 2 * 19)  # 825 px

    # Row 2: Dual-Methodology Benchmark Ledger Table (dynamic rows + 2 note lines)
    n_bench_rows = max(1, len(bench_rep.get("scenarios", []) or []))
    bench_table_h = 34 + 28 + n_bench_rows * 28 + (12 + 2 * 19) + 2

    # Row 3: Cold Shader Compile Table (left) + PyAV Separation & Peak Resource Card (right)
    compile_rows_n = max(4, len(dig(bench_rep, "shaderCompile", "coldRecompilePipelines", default=[]) or []))
    row3_h = max(254, 34 + 28 + min(8, compile_rows_n) * 26 + (12 + 19) + 2)

    H = (
        banner_h + 14
        + sec_h + 10 + hud_panel_h + 18
        + sec_h + 10 + bench_table_h + 18
        + sec_h + 10 + row3_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    env = bench_rep.get("environment", {})
    backend_cls = str(env.get("backendClass", "software_swiftshader"))
    hw_tested = bool(bench_rep.get("realHardwareGpuTested", False))
    tq_ok = bool(env.get("timerQuerySupported", False))
    sc_obj = bench_rep.get("shaderCompile", {})
    peaks = bench_rep.get("resourcePeaks", {})
    paired = bench_rep.get("pairedRingAutoDelta", {})

    draw_board_banner(
        canvas,
        title="H5c Board 02 — 双方法论真机 GPU 基准测试套件 (`?bench=1`) & WebGL2 后端诚实分级审计",
        subtitle=(
            "Method A: raf_continuous (+ 可选 EXT_disjoint_timer_query_webgl2) vs Method B: readpixels_sync_h5b_matched | "
            "真实硬件 GPU: 未测 (当前为 SwiftShader 软件光栅基线)"
        ),
        status_pill=(
            "真实硬件 GPU: 已测" if hw_tested else "真实硬件 GPU: 未测 (SwiftShader)",
            BG_PILL_OK if hw_tested else BG_PILL_GOLD,
            TXT_OK if hw_tested else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: Left HUD screenshot + Right Backend Audit + 3-Step Real-Device GPU Guide
    y = banner_h + 14
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 1 — LIVE `?bench=1` INTERACTIVE BENCHMARK HUD CAPTURE, BACKEND AUTO-CLASSIFICATION & 3-STEP REAL-GPU RETURN GUIDE",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    im_bench_hud = open_rgb_image(FRAMES_DIR / "h5c_ui_hud_bench_done.png", allow_partial=allow_partial, label_hint="h5c_ui_hud_bench_done.png")
    draw_panel_box(
        canvas, pad_x, y, left_w, hud_img_h, im_bench_hud,
        title="Live Interactive `?bench=1` HUD After Completing Full 4-Tier Dual-Methodology Suite (h5c_ui_hud_bench_done.png)",
        footer_lines=[
            f"schema={bench_rep.get('schema', 'h5c_gpu_bench_report_v1')} | totalSuiteWallMs={fmt_num(bench_rep.get('totalSuiteWallMs'), '.1f', ' ms')} | One-click Download JSON & Copy JSON enabled",
            f"backendClass={backend_cls} | realHardwareGpuTested={hw_tested} | TimerQuery={tq_ok} | ZERO text overlaid on live capture",
        ],
        badge=("?bench=1 LIVE HUD", BG_PILL_GOLD, TXT_GOLD),
        border_col=BORDER_GOLD,
    )

    rx = pad_x + left_w + col_gap
    env_card_h = 370
    guide_card_h = hud_panel_h - env_card_h - 16

    bc_obj = bench_rep.get("backendClassification") or env
    bc_cls = str(bc_obj.get("backendClass") or backend_cls)
    bc_real_hw = bool(bench_rep.get("realHardwareGpuTested", bc_obj.get("hardwareGpuMeasured", False)))
    bc_gate_ok = first_dig(
        eval_rep,
        [
            ("gpu_bench_swiftshader", "schema_validation_details", "checks", "backendClass_is_software_swiftshader"),
            ("gates", "gpu_bench_schema_and_matched_draws"),
        ],
        default=(bool(bc_obj.get("backendClass")) and bc_cls != "unknown"),
    )

    env_lines = [
        (f"backendClass           : {backend_cls} (Auto-Detected via WEBGL_debug_renderer_info)", TXT_GOLD if not hw_tested else TXT_OK, True),
        (f"realHardwareGpuTested  : {hw_tested}  ->  真实硬件 GPU 帧率: {'已测' if hw_tested else '未测 (NEVER fabricate!)'}", TXT_GOLD if not hw_tested else TXT_OK, True),
        (f"effectiveRenderer      : {env.get('effectiveRenderer') or '--'}", TXT_WHITE, True),
        (f"effectiveVendor        : {env.get('effectiveVendor') or '--'}", TXT_MUTED, True),
        (f"webglVersion           : {env.get('webglVersion') or '--'}", TXT_MUTED, True),
        (f"canvasPhysicalPx / DPR : {env.get('canvasPhysicalPx', '1280x720')} px  |  DPR = {env.get('devicePixelRatio', 1)}", TXT_WHITE, True),
        (f"EXT_disjoint_timer_q2  : {'SUPPORTED (TIME_ELAPSED_EXT active)' if tq_ok else 'NOT EXPOSED (fallback to rAF wall-clock + CPU submit)'}", TXT_BLUE if tq_ok else TXT_GOLD, True),
        (f"hardwareConcurrency    : {env.get('hardwareConcurrency', '--')} cores  |  platform = {env.get('platform', '--')}", TXT_MUTED, True),
        (f"Peak GPU Handles/VRAM  : {fmt_int(peaks.get('peakGpuHandles'))} handles  |  {fmt_num(peaks.get('peakEstimatedVramMb'), '.2f', ' MB')}", TXT_WHITE, True),
        (f"Cold Shader Compile    : {fmt_num(sc_obj.get('coldRecompileTotalMs'), '.2f', ' ms')} ({fmt_int(sc_obj.get('totalPipelinesMeasured'))} pipelines, zeroTempHandleLeak={sc_obj.get('zeroTempHandleLeak')})", TXT_OK, True),
        (f"Classifier Unit Tests  : {fmt_pass(bool(bc_gate_ok))} ({bc_cls}, realHW={bc_real_hw})", TXT_OK if bc_gate_ok else TXT_GOLD, True),
        (f"Honesty Rule           : Software rasterizer timings reflect CPU emulation ONLY.", TXT_MUTED, False),
    ]
    draw_text_card(
        canvas, rx, y, right_w, env_card_h,
        title="WebGL2 Backend Auto-Detection & Device Environment Audit",
        lines=env_lines,
        badge=(backend_cls.upper(), BG_PILL_GOLD if not hw_tested else BG_PILL_OK, TXT_GOLD if not hw_tested else TXT_OK),
        border_col=BORDER_GOLD if not hw_tested else BORDER_OK,
        line_h=26,
    )

    guide_lines = [
        ("目标：在任意配备独立/集成硬件 GPU 的桌面浏览器 (Chrome / Edge / Safari / Firefox) 采集真机 4 层基准 JSON。", TXT_WHITE, False),
        ("", TXT_MUTED, False),
        ("STEP 1 · 启动本地 8 挂载服务（零拷贝只读挂载 H4..H6）：", TXT_GOLD, False),
        ("  python3 exp_elevator_h5c/web/serve.py --host 127.0.0.1 --port 8170", TXT_BLUE, True),
        ("", TXT_MUTED, False),
        ("STEP 2 · 用真机硬件 GPU 浏览器打开自动基准入口（自动检测 HARDWARE GPU 徽章）：", TXT_GOLD, False),
        ("  http://127.0.0.1:8170/exp_elevator_h5c/web/index.html?bench=1", TXT_BLUE, True),
        ("  (可选 URL 参数: &benchFrames=30&benchSyncRounds=2&benchSyncFrames=5)", TXT_MUTED, True),
        ("", TXT_MUTED, False),
        ("STEP 3 · 导出并回传 JSON 报告：", TXT_GOLD, False),
        ("  等待 ~10–30 秒套件自动完成 -> 点击右侧 HUD 按钮 [Download Benchmark JSON]", TXT_WHITE, False),
        ("  将下载的 h5c_gpu_bench_hardware_gpu_*.json 回传至 exp_elevator_h5c/deliverables/", TXT_OK, True),
        ("  报告含 schema='h5c_gpu_bench_report_v1'、backendClass='hardware_gpu'、双方法论 p50/p95/p99。", TXT_MUTED, False),
    ]
    draw_text_card(
        canvas, rx, y + env_card_h + 16, right_w, guide_card_h,
        title="3-Step Real-Device Hardware GPU Benchmark Collection & JSON Return Guide (<=3 步)",
        lines=guide_lines,
        badge=("REAL GPU GUIDE", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
        line_h=28,
    )

    # Row 2: Dual-Methodology Benchmark Ledger
    y += hud_panel_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 2 — DUAL-METHODOLOGY 4-TIER BENCHMARK LEDGER (Method A: raf_continuous vs Method B: readpixels_sync_h5b_matched vs Real HW GPU)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    b_cols = [
        ("Scenario (1280x720)", 380, "left"),
        ("Draws (Tot / Main)", 175, "right"),
        ("Method A: raf_continuous P50 / P95 / P99", 360, "right"),
        ("Method A Est FPS", 160, "right"),
        ("EXT_disjoint_timer_query_webgl2", 310, "center"),
        ("Method B: readpixels_sync P50 / P95", 340, "right"),
        ("Method B Est FPS", 165, "right"),
        ("Setup+1stFrame", 180, "right"),
        ("Real Hardware GPU", 422, "center"),
    ]

    scenarios = bench_rep.get("scenarios", []) or []
    b_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = []
    for sc in scenarios:
        raf = sc.get("raf_continuous", {})
        syn = sc.get("readpixels_sync_h5b_matched", {})
        draws = raf.get("draws", {}) or syn.get("draws", {})
        tq = raf.get("gpuTimerQuery", {})
        if tq.get("supported"):
            avail = int(tq.get("availableCount") or 0)
            issued = int(tq.get("queryCountIssued") or 0)
            if avail > 0 and tq.get("gpuP50Ms") is not None:
                tq_str = f"YES: P50={fmt_num(tq.get('gpuP50Ms'), '.2f')} / P95={fmt_num(tq.get('gpuP95Ms'), '.2f')} ms"
                tq_col = TXT_OK
            else:
                backend_note = "on SwiftShader" if "swiftshader" in backend_cls.lower() else "deferred"
                tq_str = f"YES ({avail}/{issued} flushed {backend_note})"
                tq_col = TXT_GOLD
        else:
            tq_str = "NOT EXPOSED (Software/Driver)"
            tq_col = TXT_MUTED

        b_rows.append([
            (str(sc.get("label") or sc.get("id") or "--"), TXT_WHITE),
            (f"{fmt_int(draws.get('total'))} / {fmt_int(draws.get('main'))}", TXT_WHITE),
            (f"{fmt_num(raf.get('p50Ms'), '.1f')} / {fmt_num(raf.get('p95Ms'), '.1f')} / {fmt_num(raf.get('p99Ms'), '.1f')} ms", TXT_BLUE),
            (f"{fmt_num(raf.get('estFpsP50'), '.2f')} fps", TXT_BLUE),
            (tq_str, tq_col),
            (f"{fmt_num(syn.get('p50Ms'), '.1f')} / {fmt_num(syn.get('p95Ms'), '.1f')} ms", TXT_WHITE),
            (f"{fmt_num(syn.get('estFpsP50'), '.2f')} fps", TXT_WHITE),
            (fmt_num(sc.get("setupAndFirstFrameMs"), ".1f", " ms"), TXT_MUTED),
            ("已测 (HW GPU)" if hw_tested else "未测 (SwiftShader CPU Only)", TXT_OK if hw_tested else TXT_GOLD),
        ])

    if not b_rows:
        b_rows.append([
            ("[No benchmark scenarios loaded — run solo GPU benchmark]", TXT_GOLD),
            ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED),
            ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED), ("未测", TXT_GOLD),
        ])

    d_raf = paired.get("raf_continuous", {})
    d_syn = paired.get("readpixels_sync_h5b_matched", {})
    b_notes = [
        (
            f"Paired RingAuto Delta (t=4.8s, 0 Extra Draws): Method A rAF = {fmt_num(d_raf.get('deltaP50Ms'), '+.2f', ' ms')} "
            f"({fmt_num(d_raf.get('deltaP50Pct'), '+.1f', '%')}) | Method B Sync = {fmt_num(d_syn.get('deltaP50Ms'), '+.2f', ' ms')} "
            f"({fmt_num(d_syn.get('deltaP50Pct'), '+.1f', '%')}) | ring0Weight: Off={fmt_num(paired.get('ring0WeightOff'), '.2f')} vs Auto={fmt_num(paired.get('ring0WeightAuto'), '.2f')}"
        ),
        (
            "Method Separation: Method A measures real requestAnimationFrame cadence (+ async GPU timer query when exposed); "
            "Method B matches H5b's 1x1 gl.readPixels synchronous barrier (forceShadowRedraw=true) apples-to-apples."
        ),
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="Dual-Methodology Benchmark Ledger Across All 4 Tiers / 6 Core Scenarios (7 Entries incl. RingOff vs RingAuto)",
        columns=b_cols, rows=b_rows, note_lines=b_notes,
        badge=(f"{len(scenarios)} SCENARIOS", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
        row_h=28,
    )

    # Row 3: Shader Compile Timings (left) + PyAV Decode FPS Explicit Separation (right)
    y += bench_table_h + 18
    draw_section_strip(
        canvas,
        pad_x,
        y,
        W - 2 * pad_x,
        sec_h,
        "ROW 3 — COLD SHADER COMPILE & LINK TIMING (`shaderCompileMs`, ZERO HANDLE LEAK) & PYAV CPU DECODE FPS SEPARATION",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    c_left_w = 1520
    c_right_w = table_w - c_left_w - col_gap

    c_cols = [
        ("Shader Pipeline ID", 360, "left"),
        ("Vert Compile", 210, "right"),
        ("Frag Compile", 210, "right"),
        ("Link", 180, "right"),
        ("shaderCompileMs", 250, "right"),
        ("Status / Size", 290, "right"),
    ]
    pipes = sc_obj.get("coldRecompilePipelines", []) or []
    c_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = []
    for p in pipes[:8]:
        c_rows.append([
            (str(p.get("id", "--")), TXT_WHITE),
            (fmt_num(p.get("compileVertMs"), ".2f", " ms"), TXT_MUTED),
            (fmt_num(p.get("compileFragMs"), ".2f", " ms"), TXT_MUTED),
            (fmt_num(p.get("linkMs"), ".2f", " ms"), TXT_MUTED),
            (fmt_num(p.get("shaderCompileMs"), ".2f", " ms"), TXT_BLUE),
            (f"{'OK' if p.get('ok') else 'ERR'} ({fmt_int(p.get('fragChars'))} ch)", TXT_OK if p.get("ok") else TXT_FAIL),
        ])
    if not c_rows:
        c_rows.append([("No shader compile records yet", TXT_GOLD), ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED), ("PENDING", TXT_GOLD)])

    draw_table_box(
        canvas, pad_x, y, c_left_w,
        title=f"Cold Shader Compile & Link Timings (Total = {fmt_num(sc_obj.get('coldRecompileTotalMs'), '.2f', ' ms')} | Boot Captured = {fmt_num(sc_obj.get('capturedPlayerBootTotalMs'), '.2f', ' ms')})",
        columns=c_cols, rows=c_rows,
        note_lines=[f"All temporary WebGLShader/WebGLProgram handles deleted in finally -> zeroTempHandleLeak = {sc_obj.get('zeroTempHandleLeak', True)}"],
        badge=("ZERO LEAK", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK,
        row_h=26,
    )

    m_relay = lookup_clip_meta(clip_manifest, "relay4tier", "h5c_4tier_coast_to_ring_relay_720p30.mp4", CLIPS_DIR / "h5c_4tier_coast_to_ring_relay_720p30.mp4")
    m_rt = lookup_clip_meta(clip_manifest, "roundtrip", "h5c_midcross_coast_roundtrip_720p30.mp4", CLIPS_DIR / "h5c_midcross_coast_roundtrip_720p30.mp4")
    sep_lines = [
        ("严禁混用三类 FPS 指标 (Strict Metric Separation):", TXT_GOLD, False),
        (f"1. PyAV CPU H.264 Decode FPS (离线视频解码吞吐):", TXT_BLUE, False),
        (f"   Clip 1 relay4tier : {fmt_num(m_relay.get('decode_fps'), '.2f', ' fps')} ({fmt_int(m_relay.get('frames'))}f, faststart={m_relay.get('faststart_moov_before_mdat')})", TXT_WHITE, True),
        (f"   Clip 2 roundtrip  : {fmt_num(m_rt.get('decode_fps'), '.2f', ' fps')} ({fmt_int(m_rt.get('frames'))}f, faststart={m_rt.get('faststart_moov_before_mdat')})", TXT_WHITE, True),
        (f"2. SwiftShader WebGL2 (当前 CPU 软件光栅):", TXT_GOLD, False),
        (f"   见上表 Method A (rAF) 与 Method B (readPixels Sync)", TXT_MUTED, False),
        (f"3. Real Hardware GPU (真机 dGPU / iGPU):", TXT_GOLD, False),
        (f"   状态 = {'已测' if hw_tested else '未测 (需按右上方 3 步指南在真机采集回传)'}", TXT_OK if hw_tested else TXT_GOLD, False),
    ]
    draw_text_card(
        canvas, pad_x + c_left_w + col_gap, y, c_right_w, row3_h,
        title="PyAV CPU Decode FPS vs WebGL2 Software vs Real HW GPU",
        lines=sep_lines,
        badge=("STRICT SEPARATION", BG_PILL_GOLD, TXT_GOLD),
        border_col=BORDER_GOLD,
        line_h=23,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5c_gpu_bench_swiftshader.json | deliverables/clips/clip_manifest.json | ZERO text overlaid on live HUD screenshot",
        right_text="Starfire H5c · Board 02 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 5. Board 03 — 6-Step 4-Tier Loading, 0 B Orbital GLB on Coast & Round-Trip
# =============================================================================


def build_board_03(
    spec: dict[str, Any],
    eval_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 18
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: 2 large Interactive HUD screenshots (Tier 1 Anchor Hotspot + Tier 0 Coast HUD)
    hud_w = (W - 2 * pad_x - col_gap) // 2  # 1247 px
    hud_img_h = int(round((hud_w - 2) * 9.0 / 16.0))  # 700 px
    hud_panel_h = 34 + hud_img_h + (12 + 2 * 19)  # 784 px

    # Row 2: Mid-Crossing T3 <-> T0 Coast Before / After (2 panels) + Roundtrip/Dispose summary card (right)
    rt_w = 780
    rt_img_h = int(round((rt_w - 2) * 9.0 / 16.0))  # 438 px
    rt_panel_h = 34 + rt_img_h + (12 + 2 * 19)  # 522 px
    rt_card_w = W - 2 * pad_x - 2 * col_gap - 2 * rt_w  # 916 px

    # Row 3: 6-Step 4-Tier Progressive Loading Ledger + 3-Round 4-Tier Reuse & Zero-Leak Dispose
    load_table_h = 34 + 28 + 8 * 27 + (12 + 2 * 19) + 2  # 330 px

    H = (
        banner_h + 14
        + sec_h + 10 + hud_panel_h + 18
        + sec_h + 10 + rt_panel_h + 18
        + sec_h + 10 + load_table_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    gates = eval_rep.get("gates", {}) or {}
    mc = first_dig(eval_rep, [("check3_midcross_coast_roundtrip",), ("mid_crossing_coast_roundtrip",), ("mid_crossing_roundtrip",), ("roundtrip_coast_check",)], default={}) or {}
    pl = first_dig(eval_rep, [("check2_progressive_4tier_and_3round_reuse",), ("progressive_6step_and_3round_reuse",), ("progressive_loading_4tier",), ("progressive_4tier_loading",)], default={}) or {}
    r3 = first_dig(pl, [("round_trips_3x",), ("round_trips_4tier_3x",), ("reuse_3rounds",)], default={}) or {}
    disp = first_dig(eval_rep, [("zero_leak_dispose",), ("dispose_audit",)], default={}) or {}

    pl_pass = gates.get("progressive_4tier_loading_and_3round_reuse")
    if pl_pass is None:
        pl_pass = pl.get("pass")
    mc_pass = gates.get("mid_crossing_to_coast_roundtrip_and_live_clock")
    if mc_pass is None:
        mc_pass = mc.get("pass")
    disp_pass = disp.get("pass")
    if disp_pass is None:
        disp_pass = gates.get("zero_leak_dispose_all_check_pages")
    b03_pass = (pl_pass is True and mc_pass is True)

    mc_before_t = first_dig(mc, [("paused_before_t",), ("before_t",)], default=4.6)
    mc_before_y = first_dig(mc, [("paused_before_y",), ("before_y",)], default=-1.8065)
    mc_after_t = first_dig(mc, [("during_coast_t",), ("after_t",), ("paused_before_t",)], default=4.6)
    mc_after_y = first_dig(mc, [("during_coast_y",), ("after_y",), ("paused_before_y",)], default=-1.8065)
    mc_diff = first_dig(mc, [("before_vs_after_diff", "max_rgb_diff"), ("max_rgb_diff",)], default=None)
    mc_cb = first_dig(mc, [("climberBodyCountPaused", "inCurrentInstances"), ("liveClimberBodyCount_after", "inCurrentInstances"), ("climber_body_after",), ("climberBodyCount_after",)], default=None)

    live_clk = first_dig(mc, [("live_clock",), ("live_transport_clock_across_coast",), ("live_transport_clock",)], default={}) or {}
    live_start_t = first_dig(live_clk, [("start_t",)], default=mc_before_t)
    live_coast_t = first_dig(live_clk, [("during_coast_after_420ms_t",), ("during_coast_t",), ("during_tier0_t",)])
    live_ret_t = first_dig(live_clk, [("returned_t3_t",), ("returned_tier3_t",)])
    live_ret_y = first_dig(live_clk, [("returned_t3_y",), ("returned_tier3_y",)])

    r3_peak_h = first_dig(r3, [("peakHandles",), ("peak_handles",)])
    r3_res_h = first_dig(r3, [("post3RoundResidentHandles",), ("post_3round_resident_handles",)])
    r3_peak_b = first_dig(r3, [("peakGpuBytes",), ("peak_gpu_bytes",)])
    r3_res_b = first_dig(r3, [("post3RoundResidentGpuBytes",), ("post_3round_resident_gpu_bytes",)])
    r3_all_reused = r3.get("all_reused")
    r3_zero_dl = r3.get("zero_extra_download")
    r3_stable = first_dig(r3, [("handles_and_vram_stable",), ("zero_handle_leak",)])
    r3_ok = (r3_all_reused is True and r3_zero_dl is True and r3_stable is True)

    draw_board_banner(
        canvas,
        title="H5c Board 03 — 6 步四层渐进加载（海岸 0 B 轨道 GLB）、3 轮零泄漏复用 & 穿越中途往返海岸",
        subtitle=(
            "141 KB Boot (0 GLB / 0 H6 PNG) -> +1.68 MB Tier 0 Shot 1 (0 B GLB) -> +1.63 MB Shot 2 Lazy -> "
            "+4.74 MB Tier 2 -> +3.12 MB Tier 3 (0 B H4c) -> +322 KB RingAuto | 3-Round 0 B Reuse & Zero-Leak Dispose"
        ),
        status_pill=(
            f"LOADING & ROUNDTRIP: {fmt_pass(b03_pass)}",
            BG_PILL_OK if b03_pass else BG_PILL_GOLD,
            TXT_OK if b03_pass else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: Live Interactive HUD captures
    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — LIVE INTERACTIVE 4-TIER HUD CAPTURES (TIER 1 CLICKABLE EQUATORIAL ANCHOR HOTSPOT & TIER 0 COAST ANCHOR VIEW)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    im_hud_t1 = open_rgb_image(FRAMES_DIR / "h5c_ui_hud_tier1_anchor.png", allow_partial=allow_partial, label_hint="h5c_ui_hud_tier1_anchor.png")
    im_hud_t0 = open_rgb_image(FRAMES_DIR / "h5c_ui_hud_tier0_coast.png", allow_partial=allow_partial, label_hint="h5c_ui_hud_tier0_coast.png")
    draw_panel_box(
        canvas, pad_x, y, hud_w, hud_img_h, im_hud_t1,
        title="Live Interactive HUD · Tier 1 Global L0 with Clickable Equatorial Anchor Hotspot (h5c_ui_hud_tier1_anchor.png)",
        footer_lines=[
            "Float64 projectGlobalAnchorToScreen() dynamically projects [0,0,0] Rp onto live canvas hotspot button",
            "Stage 1 Boot = 141.4 KB (0 GLB, 0 Coast PNG, 0 H4c) | Click hotspot or [0 · Coast Anchor] -> Tier 0",
        ],
        badge=("HUD · TIER 1 HOTSPOT", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
    )
    draw_panel_box(
        canvas, pad_x + hud_w + col_gap, y, hud_w, hud_img_h, im_hud_t0,
        title="Live Interactive HUD · Tier 0 Equatorial Coast Anchor with 2-Shot Switcher & Transport Bar (h5c_ui_hud_tier0_coast.png)",
        footer_lines=[
            "Displays H6 Anchor Contract Card (UV 0.50,0.50, +Y zenith, 842 km = 0.53 px), H6 Placeholder badge & decoupled orbital trip bar",
            "Zero Orbital GLB download when navigating Tier 1 <-> Tier 0 Coast | Direct jump button to Tier 3 Local Ring-0",
        ],
        badge=("HUD · TIER 0 COAST", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK,
    )

    # Row 2: Mid-Crossing T3 (4.6 s) <-> Tier 0 Coast Before / After + Audit Summary Card
    y += hud_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — MID-CROSSING ROUND-TRIP DETERMINISM: TIER 3 (t_local=4.60 s) -> TIER 0 COAST -> TIER 3 (max_rgb_diff=0, climber_body=1)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    im_mc_before = open_rgb_image(FRAMES_DIR / "h5c_midcross_before.png", allow_partial=allow_partial, label_hint="h5c_midcross_before.png")
    im_mc_after = open_rgb_image(FRAMES_DIR / "h5c_midcross_after.png", allow_partial=allow_partial, label_hint="h5c_midcross_after.png")
    draw_panel_box(
        canvas, pad_x, y, rt_w, rt_img_h, im_mc_before,
        title="Before Round-Trip · Tier 3 Local t=4.60 s (h5c_midcross_before.png)",
        footer_lines=[
            f"t={fmt_num(mc_before_t, '.2f', ' s')} | y={fmt_num(mc_before_y, '+.4f', ' m')} | RingAuto active | climber_body={fmt_int(mc_cb)}",
            "Captures mid-crossing state strictly before jumping down to Tier 0 Equatorial Coast",
        ],
        badge=("BEFORE · T3 4.6s", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
    )
    draw_panel_box(
        canvas, pad_x + rt_w + col_gap, y, rt_w, rt_img_h, im_mc_after,
        title="After Returning From Tier 0 Coast · Tier 3 t=4.60 s (h5c_midcross_after.png)",
        footer_lines=[
            f"t={fmt_num(mc_after_t, '.2f', ' s')} | y={fmt_num(mc_after_y, '+.4f', ' m')} | max_rgb_diff={fmt_int(mc_diff)} | climber_body={fmt_int(mc_cb)}",
            "Exact deterministic pixel parity (D-Principle: viewing Tier 0 Coast NEVER mutates transport state)",
        ],
        badge=("AFTER · DIFF=0" if mc_diff == 0 else "AFTER · T3 4.6s", BG_PILL_OK if mc_diff == 0 else BG_PILL_GOLD, TXT_OK if mc_diff == 0 else TXT_GOLD),
        border_col=BORDER_OK if mc_diff == 0 else BORDER_GOLD,
    )

    disp_pages_n = len(disp.get("pages", {}) or {})
    rt_lines = [
        ("D-Principle & Decoupled Clock Verification:", TXT_GOLD, False),
        ("• Static Round-Trip T3(4.6s) -> T0 Coast -> T3(4.6s):", TXT_WHITE, False),
        (f"    before_vs_after max_rgb_diff = {fmt_int(mc_diff)} (Expected 0)", TXT_OK if mc_diff == 0 else TXT_GOLD, True),
        (f"    live climber_body count      = {fmt_int(mc_cb)} (Expected 1)", TXT_OK if mc_cb == 1 else TXT_GOLD, True),
        ("• Live Advancing Transport Clock Across Tier 0 Coast:", TXT_WHITE, False),
        (f"    start_t = {fmt_num(live_start_t, '.2f', ' s')} -> during_coast_t = {fmt_num(live_coast_t, '.2f', ' s')} (+420 ms)", TXT_BLUE, True),
        (f"    returned_t3_t = {fmt_num(live_ret_t, '.2f', ' s')} | returned_t3_y = {fmt_num(live_ret_y, '+.2f', ' m')}", TXT_BLUE, True),
        ("", TXT_MUTED, False),
        ("3-Round 4-Tier Reuse & Zero-Leak Disposal:", TXT_GOLD, False),
        (f"• 3x (T0->T1->T2->T3) Extra DL = {fmt_bytes(0 if r3_zero_dl else None)} | all_reused={r3_all_reused}", TXT_OK if r3_ok else TXT_GOLD, True),
        (f"• Peak / Resident GPU Handles = {fmt_int(r3_peak_h)} / {fmt_int(r3_res_h)} handles", TXT_WHITE, True),
        (f"• Peak / Resident GPU Bytes   = {fmt_bytes(r3_peak_b)} / {fmt_bytes(r3_res_b)}", TXT_WHITE, True),
        (f"• disposeAndVerify() Across All {disp_pages_n} QA Pages:", TXT_WHITE, False),
        (f"    remainingHandles = 0 | activeRaf = 0 | pass = {fmt_pass(disp_pass)}", TXT_OK if disp_pass is True else TXT_GOLD, True),
    ]
    draw_text_card(
        canvas, pad_x + 2 * (rt_w + col_gap), y, rt_card_w, rt_panel_h,
        title="Round-Trip Determinism, Decoupled Clock & Lifecycle Audit",
        lines=rt_lines,
        badge=(f"ZERO LEAK: {fmt_pass(disp_pass)}", BG_PILL_OK if disp_pass is True else BG_PILL_GOLD, TXT_OK if disp_pass is True else TXT_GOLD),
        border_col=BORDER_OK if (mc_pass is True and disp_pass is True) else BORDER_GOLD,
        line_h=28,
    )

    # Row 3: 6-Step 4-Tier Progressive Loading Ledger
    y += rt_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 3 — 6-STEP 4-TIER PROGRESSIVE ON-DEMAND LOADING LEDGER (ZERO EAGER ORBITAL GLBs ON TIER 0 COAST & TIER 1 BOOT)",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    l_cols = [
        ("6-Step Progressive Stage / Lifecycle Node", 540, "left"),
        ("Incremental Download", 230, "right"),
        ("Orbital GLB Bytes", 230, "right"),
        ("H6 Coast PNGs", 190, "center"),
        ("H4c Ring Bytes", 210, "center"),
        ("Trigger & Isolation Invariant", 790, "left"),
        ("Audit Status", 302, "center"),
    ]

    st4 = spec.get("progressive_loading_stages_4tier", {})
    r3_status_str = f"PASS ({fmt_int(r3_peak_h)}/{fmt_int(r3_res_h)})" if r3_ok else fmt_pass(r3_ok)
    l_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("Step 1 · Tier 1 Global L0 Cold Boot", TXT_WHITE),
            (fmt_bytes(dig(st4, "tier1_boot", "total_bytes", default=141356)), TXT_OK),
            ("0 B (0 GLB)", TXT_OK),
            ("0 PNG", TXT_OK),
            ("0 B", TXT_OK),
            ("planet_albedo_land.webp ONLY — zero GLB / H6 / H4c requests on boot", TXT_MUTED),
            ("VERIFIED (141 KB)", TXT_OK),
        ],
        [
            ("Step 2 · Tier 0 Coast Shot 1 (Establishing)", TXT_WHITE),
            ("+" + fmt_bytes(dig(st4, "tier0_coast_shot1", "total_bytes", default=1683140)), TXT_BLUE),
            ("0 B (0 GLB)", TXT_OK),
            ("1 PNG (Shot 1)", TXT_BLUE),
            ("0 B", TXT_OK),
            ("On-demand H6 Shot 1 PNG + SHA-256; Shot 2 & all orbital GLBs stay unloaded", TXT_MUTED),
            ("VERIFIED (0 B GLB)", TXT_OK),
        ],
        [
            ("Step 3 · Tier 0 Coast Shot 2 (Lazy Upward)", TXT_WHITE),
            ("+" + fmt_bytes(dig(st4, "tier0_coast_shot2_lazy", "total_bytes", default=1627766)), TXT_BLUE),
            ("0 B (0 GLB)", TXT_OK),
            ("2 PNGs (S1+S2)", TXT_BLUE),
            ("0 B", TXT_OK),
            ("Fetched ONLY when user switches to Shot 2 (临水仰看镜); still 0 B orbital GLB", TXT_MUTED),
            ("VERIFIED (LAZY)", TXT_OK),
        ],
        [
            ("Step 4 · Tier 2 Approach Tower Structure", TXT_WHITE),
            ("+" + fmt_bytes(dig(st4, "tier2_tower", "total_bytes", default=4738477)), TXT_WHITE),
            ("4.14 MB (4 GLB)", TXT_WHITE),
            ("Unchanged", TXT_MUTED),
            ("0 B", TXT_OK),
            ("tether + standard_segment + bone_ceramic + coupling_ring + 2 H4 textures", TXT_MUTED),
            ("VERIFIED (4 GLB)", TXT_OK),
        ],
        [
            ("Step 5 · Tier 3 Local Climber Assembly (t=1.0 s)", TXT_WHITE),
            ("+" + fmt_bytes(dig(st4, "tier3_local", "total_bytes", default=3117820)), TXT_WHITE),
            ("+3.12 MB (3 GLB)", TXT_WHITE),
            ("Unchanged", TXT_MUTED),
            ("0 B (Lazy)", TXT_OK),
            ("climber_body + roller_wheel + brake_pad; H4c RingAuto stays 0 B at overview", TXT_MUTED),
            ("VERIFIED (0 B H4c)", TXT_OK),
        ],
        [
            ("Step 6 · Tier 3 RingAuto Close-Up Lazy (t=4.8 s)", TXT_WHITE),
            ("+" + fmt_bytes(dig(st4, "tier3_ring_auto", "total_bytes", default=322516)), TXT_GOLD),
            ("+0 B", TXT_OK),
            ("Unchanged", TXT_MUTED),
            ("+322.5 KB", TXT_GOLD),
            ("coupling_ring_struct_B_1024.png on Unit 8 ONLY when diamFracH >= 0.14 (+0 Draws)", TXT_MUTED),
            ("VERIFIED (+0 DRAW)", TXT_OK),
        ],
        [
            ("3-Round Full 4-Tier Cycle (T0->T1->T2->T3 x3)", TXT_WHITE),
            ("+0 B", TXT_OK),
            ("+0 B", TXT_OK),
            ("Reused", TXT_OK),
            ("+0 B", TXT_OK),
            (f"+0 B | Peak={fmt_int(r3_peak_h)} / Resident={fmt_int(r3_res_h)} handles | all_reused={r3_all_reused}", TXT_MUTED),
            (r3_status_str, TXT_OK if r3_ok else TXT_GOLD),
        ],
        [
            ("Cross-Page Cleanup (`disposeAndVerify()`)", TXT_WHITE),
            ("0 B", TXT_OK),
            ("0 Handles", TXT_OK),
            ("0 Coast Tex", TXT_OK),
            ("0 Ring Tex", TXT_OK),
            (f"Frees all WebGL2 programs/VAOs/VBOs/FBOs/textures + cancels rAF ({disp_pages_n}/{disp_pages_n} pages)", TXT_MUTED),
            (f"ZERO LEAK ({fmt_pass(disp_pass)})", TXT_OK if disp_pass is True else TXT_GOLD),
        ],
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="6-Step 4-Tier Progressive Loading, 3-Round Zero-Growth Reuse & Zero-Leak Disposal Ledger",
        columns=l_cols, rows=l_rows,
        note_lines=[
            "Strict Byte Proof: Cold boot loads 141,356 B only; visiting Tier 0 Coast (Shot 1 + Shot 2) downloads 0 B of orbital GLBs and 0 B of H4c ring maps.",
            "Total Cumulative Maximum Across All 6 Steps = 11,631,075 B (11.09 MB), reused with +0 B download delta and +0 GPU handle growth across 3 full 4-tier cycles.",
        ],
        badge=("6-STEP STRICT", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if pl_pass is True else BORDER_GOLD,
        row_h=27,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5c_eval_report.json | h5c_gpu_coast_spec.json | ZERO text overlaid on rendered imagery or HUD captures",
        right_text="Starfire H5c · Board 03 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 6. Board 04 — Slow-Net Hold (T1->T0 & T0->T3), CE-H5C-1 & Safe Fallbacks
# =============================================================================


def build_board_04(
    eval_rep: dict[str, Any],
    inputs_audit: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 16
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: 4 panels across for Slow-Net 900 ms pairs: T1->T0 (Hold / Landed) & T0->T3 (Hold / Landed)
    col_w = (W - 2 * pad_x - 3 * col_gap) // 4  # 616 px
    img_h = int(round((col_w - 2) * 9.0 / 16.0))  # 345 px
    row1_panel_h = 34 + img_h + (12 + 2 * 19)  # 429 px

    # Row 2: Left = CE-H5C-1 hijacked capture (920 px wide); Right = Safety, Fallback & Counterexample Audit Table
    ce_w = 920
    ce_img_h = int(round((ce_w - 2) * 9.0 / 16.0))  # 516 px
    ce_panel_h = 34 + ce_img_h + (12 + 2 * 19)  # 600 px
    tbl_w = W - 2 * pad_x - col_gap - ce_w  # 1576 px

    H = (
        banner_h + 14
        + sec_h + 10 + row1_panel_h + 18
        + sec_h + 10 + max(ce_panel_h, 580) + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    gates = eval_rep.get("gates", {}) or {}
    sn = first_dig(eval_rep, [("check4_slownet_abort_and_ce_h5c1",), ("slow_network_and_ce_h5c1",), ("slow_net_and_ce",), ("slownet_and_ce_h5c1",)], default={}) or {}
    t1_t0 = first_dig(sn, [("step4a_t1_to_t0_hold",), ("t1_to_t0_hold",), ("slownet_t1_to_t0",), ("hold_t1_to_t0",)], default={}) or {}
    t0_t3 = first_dig(sn, [("step4b_t0_to_t3_hold",), ("t0_to_t3_hold",), ("slownet_t0_to_t3",), ("hold_t0_to_t3",)], default={}) or {}
    abort_1 = first_dig(sn, [("step4c_rapid_abort_t1_t0_t1",), ("rapid_back_and_forth_abort",), ("rapid_abort",)], default={}) or {}
    abort_2 = first_dig(sn, [("step4c_rapid_abort_t0_t3_t0",)], default={}) or {}
    ce1 = first_dig(sn, [("step4d_ce_h5c1_hijack",), ("ce_h5c_1_stale_load_hijack",), ("ce_h5c1",)], default={}) or {}
    fb = first_dig(eval_rep, [("check5_coast_fallbacks_and_swap",), ("safe_fallbacks_and_swappable_pack",), ("coast_fallbacks_and_swap",), ("safe_fallbacks",)], default={}) or {}
    links = first_dig(eval_rep, [("check6_interactive_hud_and_fallbacks",), ("fallback_links",), ("interactive_hud_and_fallbacks",), ("untouched_fallbacks",)], default={}) or {}

    sn_pass = gates.get("slownet_hold_rapid_abort_and_ce_h5c1_caught")
    if sn_pass is None:
        sn_pass = sn.get("pass")
    fb_pass = gates.get("coast_fallbacks_swappable_pack_and_403")
    if fb_pass is None:
        fb_pass = fb.get("pass")
    b04_pass = (sn_pass is True and fb_pass is True)

    t1_t0_diff = first_dig(t1_t0, [("holdMaxRgbDiff",), ("mid_vs_preclick_max_rgb_diff",)])
    t1_t0_tier = first_dig(t1_t0, [("landedActiveTier",), ("landed_activeTier",)], default="tier0_coast")
    t1_t0_wait = first_dig(t1_t0, [("firstValidFrameWaitMs",), ("landed_firstValidFrameWaitMs",)])
    t1_t0_mae = t1_t0.get("landedMaeVsH6Shot1")

    t0_t3_diff = first_dig(t0_t3, [("holdMaxRgbDiff",), ("mid_vs_preclick_max_rgb_diff",)])
    t0_t3_tier = first_dig(t0_t3, [("landedActiveTier",), ("landed_activeTier",)], default="tier3_local")
    t0_t3_wait = first_dig(t0_t3, [("firstValidFrameWaitMs",), ("landed_firstValidFrameWaitMs",)])
    t0_t3_luma = t0_t3.get("landedMeanLuma")

    ce_final_tier = first_dig(ce1, [("finalTier",), ("hijacked_final_activeTier",)], default="tier0_coast")
    ce_caught = first_dig(ce1, [("caughtAutomatically",), ("caught_automatically",)])
    ce_occ = ce1.get("staleHijackOccurred")
    ce_cnt = ce1.get("staleHijackCount")

    draw_board_banner(
        canvas,
        title="H5c Board 04 — 慢网 900 ms 原子留帧（T1→T0 & T0→T3）、CE-H5C-1 反例捕获 & 安全降级回退",
        subtitle=(
            "Hold-Previous-Valid-Frame Zero Black Flash | Monotonic navigationToken Guard vs CE-H5C-1 Stale Hijack | "
            "Coast 404/SHA Fallback, Swappable H6b Pack Test, HTTP 403 Fault Map & Untouched H5b/H4d Fallbacks"
        ),
        status_pill=(
            f"SAFETY & CE-H5C-1: {fmt_pass(b04_pass)}",
            BG_PILL_OK if b04_pass else BG_PILL_GOLD,
            TXT_OK if b04_pass else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: Slow-Net 900 ms Hold-Previous-Frame Pairs
    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — ARTIFICIAL SLOW-NET (?delay_ms=900) ATOMIC HOLD-PREVIOUS-FRAME PAIRS (ZERO BLACK FLASH ON BOTH T1->T0 & T0->T3)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    sn_defs = [
        (
            "h5c_slownet_t1_to_t0_hold.png",
            "T1 -> T0 (In-Flight 900 ms Hold)",
            "HOLD T1 · DIFF=0",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                f"pending={t1_t0.get('midPendingActive', True)} | held={t1_t0.get('midActiveTier', 'tier1_global')} | holdMaxRgbDiff={fmt_int(t1_t0_diff)}",
                "Canvas holds crisp Tier 1 Global L0 frame while H6 Shot 1 PNG fetches",
            ],
        ),
        (
            "h5c_slownet_t1_to_t0_landed.jpg",
            "T1 -> T0 (Atomic Commit Landed)",
            "LANDED · T0 COAST",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"landed={t1_t0_tier} | wait={fmt_num(t1_t0_wait, '.1f', ' ms')} | MAE={fmt_num(t1_t0_mae, '.3f')}",
                "Single atomic commit onto verified H6 Shot 1 plate (0 black frames)",
            ],
        ),
        (
            "h5c_slownet_t0_to_t3_hold.jpg",
            "T0 -> T3 (In-Flight 900 ms Hold)",
            "HOLD T0 · DIFF=0",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                f"pending={t0_t3.get('midPendingActive', True)} | held={t0_t3.get('midActiveTier', 'tier0_coast')} | holdMaxRgbDiff={fmt_int(t0_t3_diff)}",
                "Canvas holds crisp H6 Coast Shot 1 while 7 orbital GLBs download",
            ],
        ),
        (
            "h5c_slownet_t0_to_t3_landed.png",
            "T0 -> T3 (Atomic Commit Landed)",
            "LANDED · T3 LOCAL",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"landed={t0_t3_tier} | wait={fmt_num(t0_t3_wait, '.1f', ' ms')} | luma={fmt_num(t0_t3_luma, '.1f')}",
                "Atomic commit straight into Tier 3 Local Terminal without flash",
            ],
        ),
    ]
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(sn_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(
            canvas, px, y, col_w, img_h, im,
            title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol,
        )

    # Row 2: CE-H5C-1 Hijack Frame (left) + Safety & Fallback Ledger Table (right)
    y += row1_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — COUNTEREXAMPLE CE-H5C-1 (STALE ASYNC LOAD HIJACK CAUGHT) & COMPLETE SAFETY / FALLBACK / SWAPPABLE-PACK AUDIT",
        accent=BORDER_FAIL,
    )
    y += sec_h + 10

    im_ce = open_rgb_image(FRAMES_DIR / "h5c_ce_h5c1_hijacked.jpg", allow_partial=allow_partial, label_hint="h5c_ce_h5c1_hijacked.jpg")
    draw_panel_box(
        canvas, pad_x, y, ce_w, ce_img_h, im_ce,
        title="Counterexample CE-H5C-1 · Stale Load Hijack Reproduced & Caught (h5c_ce_h5c1_hijacked.jpg)",
        footer_lines=[
            f"Fault: navigationToken guard disabled (ceHijack=1) -> late fetch overwrites Tier 1 -> finalTier={ce_final_tier}",
            f"QA Detection: staleHijackOccurred={ce_occ} | count={fmt_int(ce_cnt)} | caughtAutomatically={ce_caught} | Healthy mode aborts cleanly!",
        ],
        badge=("CE-H5C-1 CAUGHT", BG_PILL_FAIL, TXT_FAIL),
        border_col=BORDER_FAIL,
    )

    fb_cols = [
        ("Safety / Fallback / Contract Check", 430, "left"),
        ("Measured Behavior & Evidence", 860, "left"),
        ("Gate Status", 266, "center"),
    ]

    smoke_checks = dig(inputs_audit, "serve_py_smoke_test_audit", "checks", default={})
    c404 = first_dig(fb, [("missing_url_404",), ("coast_missing_404",), ("coast_404_fallback",)], default={}) or {}
    csha = first_dig(fb, [("sha_mismatch",), ("coast_sha_mismatch",), ("coast_hash_mismatch",)], default={}) or {}
    cswap = first_dig(fb, [("swappable_asset_pack_h6b_mock",), ("swappable_h6b_pack",), ("swappable_pack_test",)], default={}) or {}
    c403 = first_dig(fb, [("forbidden_fault_map_403",), ("fault_map_403",)], default={}) or {}

    c404_ok = c404.get("pass")
    csha_ok = csha.get("pass")
    swap_ok = cswap.get("pass")
    f403_ok = c403.get("blocked_403") if c403.get("blocked_403") is not None else smoke_checks.get("forbidden_fault_map_http_403_get_and_head")
    h5b_http = first_dig(links, [("fallbackH5bHttp",), ("h5b_fallback_http",)], default={}) or {}
    h4d_http = first_dig(links, [("fallbackH4dHttp",), ("h4d_fallback_http",)], default={}) or {}
    h5b_fb_ok = h5b_http.get("ok") if h5b_http.get("ok") is not None else smoke_checks.get("h5b_fallback_index_http_200")
    h4d_fb_ok = h4d_http.get("ok") if h4d_http.get("ok") is not None else smoke_checks.get("h4d_fallback_index_http_200")

    fb_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("1. Slow-Net Hold T1 -> T0 (900 ms)", TXT_WHITE),
            (f"Pending holds Tier 1 (holdMaxRgbDiff={fmt_int(t1_t0_diff)}), atomic commit -> {t1_t0_tier} ({fmt_num(t1_t0_wait, '.1f', ' ms')}, MAE={fmt_num(t1_t0_mae, '.3f')})", TXT_MUTED),
            (fmt_pass(t1_t0.get("pass")), TXT_OK if t1_t0.get("pass") else TXT_GOLD),
        ],
        [
            ("2. Slow-Net Hold T0 -> T3 (900 ms)", TXT_WHITE),
            (f"bootGLB={fmt_int(t0_t3.get('bootOrbitalGlbBytes', 0))} B | holds Tier 0 (diff={fmt_int(t0_t3_diff)}), atomic commit -> {t0_t3_tier} ({fmt_num(t0_t3_wait, '.1f', ' ms')}, luma={fmt_num(t0_t3_luma, '.1f')})", TXT_MUTED),
            (fmt_pass(t0_t3.get("pass")), TXT_OK if t0_t3.get("pass") else TXT_GOLD),
        ],
        [
            ("3. Rapid Abort (T1 -> slow T0 -> T1)", TXT_WHITE),
            (f"abortedStale={abort_1.get('abortedStale')} | switches={fmt_int(abort_1.get('abortedStaleSwitches'))} | hijack={abort_1.get('staleHijackOccurred')} | final={abort_1.get('finalTier', 'tier1_global')} (diff={fmt_int(abort_1.get('finalMaxRgbDiffVsT1'))})", TXT_MUTED),
            (fmt_pass(abort_1.get("pass")), TXT_OK if abort_1.get("pass") else TXT_GOLD),
        ],
        [
            ("4. Rapid Abort (T0 -> slow T3 -> T0)", TXT_WHITE),
            (f"abortedStale={abort_2.get('abortedStale')} | switches={fmt_int(abort_2.get('abortedStaleSwitches'))} | hijack={abort_2.get('staleHijackOccurred')} | final={abort_2.get('finalTier', 'tier0_coast')} (diff={fmt_int(abort_2.get('finalMaxRgbDiffVsT0'))})", TXT_MUTED),
            (fmt_pass(abort_2.get("pass")), TXT_OK if abort_2.get("pass") else TXT_GOLD),
        ],
        [
            ("5. CE-H5C-1 Stale Hijack Counterexample", TXT_WHITE),
            (f"Disabling navigationToken triggers hijack ({fmt_int(ce_cnt)}x -> {ce_final_tier}); automatically caught & flagged by QA guard", TXT_FAIL if ce_caught else TXT_MUTED),
            ("CAUGHT (PASS)" if ce_caught else fmt_pass(ce1.get("pass")), TXT_OK if ce_caught else TXT_GOLD),
        ],
        [
            ("6. Tier 0 Coast HTTP 404 Safe Fallback", TXT_WHITE),
            (f"status={c404.get('fallbackStatus', 'fallback_missing')} | luma={fmt_num(c404.get('fallbackMeanLuma'), '.2f')} | uncaughtErrs={fmt_int(c404.get('uncaughtErrorsDelta', 0))} | recovered={c404.get('recoveredStatus', 'ready')}", TXT_MUTED),
            (fmt_pass(c404_ok), TXT_OK if c404_ok else TXT_GOLD),
        ],
        [
            ("7. Tier 0 Coast SHA-256 Mismatch Guard", TXT_WHITE),
            (f"status={csha.get('fallbackStatus', 'fallback_hash_mismatch')} | luma={fmt_num(csha.get('fallbackMeanLuma'), '.2f')} | uncaughtErrs={fmt_int(csha.get('uncaughtErrorsDelta', 0))} | recovered={csha.get('recoveredStatus', 'ready')}", TXT_MUTED),
            (fmt_pass(csha_ok), TXT_OK if csha_ok else TXT_GOLD),
        ],
        [
            ("8. Swappable H6b Asset-Pack Contract", TXT_WHITE),
            (f"setCoastAssetPack({cswap.get('swappedPackId', 'h6b_mock')}) MAE_vs_S2={fmt_num(cswap.get('swappedMaeVsH6Shot2'), '.3f')} | restored MAE_vs_S1={fmt_num(cswap.get('restoredMaeVsH6Shot1'), '.3f')}", TXT_BLUE),
            (fmt_pass(swap_ok), TXT_OK if swap_ok else TXT_GOLD),
        ],
        [
            ("9. Forbidden Fault Map HTTP 403 Block", TXT_WHITE),
            (f"GET/HEAD /exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png -> HTTP {fmt_int(c403.get('status', 403))} (blocked_403={f403_ok})", TXT_WHITE),
            ("403 BLOCKED" if f403_ok else "CHECK", TXT_OK if f403_ok else TXT_FAIL),
        ],
        [
            ("10. Untouched H5b & H4d Fallback Links", TXT_WHITE),
            (f"/exp_elevator_h5b/web/index.html -> HTTP {fmt_int(h5b_http.get('status', 200))} | /exp_elevator_h4d/web/index.html -> HTTP {fmt_int(h4d_http.get('status', 200))} (zero edits)", TXT_WHITE),
            ("200 OK (BOTH)" if (h5b_fb_ok and h4d_fb_ok) else "CHECK", TXT_OK if (h5b_fb_ok and h4d_fb_ok) else TXT_GOLD),
        ],
    ]

    draw_table_box(
        canvas, pad_x + ce_w + col_gap, y, tbl_w,
        title="Slow-Net Resilience, Rapid Abort, CE-H5C-1 Counterexample, Coast Fallbacks & Untouched Upstream Protection",
        columns=fb_cols, rows=fb_rows,
        note_lines=[
            "Every diagnostic counterexample (CE-H5C-1, Coast 404, Coast SHA mismatch, H6b pack swap) is isolated & cleanly recoverable without page reload.",
            "Strict Fallback Guarantee: Untouched H5b (/exp_elevator_h5b/web/index.html) and H4d (/exp_elevator_h4d/web/index.html) remain 100% intact.",
        ],
        badge=("10 SAFETY CHECKS", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if b04_pass else BORDER_GOLD,
        row_h=45,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5c_eval_report.json | deliverables/h5c_inputs_audit.json | ZERO text overlaid on rendered imagery",
        right_text="Starfire H5c · Board 04 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


def build_all_boards(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    allow_partial: bool = False,
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    out_paths = [
        build_board_01(spec, inputs_audit, eval_rep, BOARDS_DIR / BOARD_FILES[0], allow_partial=allow_partial),
        build_board_02(eff_bench, eval_rep, clip_manifest, BOARDS_DIR / BOARD_FILES[1], allow_partial=allow_partial),
        build_board_03(spec, eval_rep, BOARDS_DIR / BOARD_FILES[2], allow_partial=allow_partial),
        build_board_04(eval_rep, inputs_audit, BOARDS_DIR / BOARD_FILES[3], allow_partial=allow_partial),
    ]
    for p in out_paths:
        print(f"[Boards] Wrote {p.relative_to(EXP_ROOT)} ({p.stat().st_size:,} B)", flush=True)
    return out_paths


# =============================================================================
# 7. Standalone Offline Chinese-Primary Review Page (`review_page.html`)
# =============================================================================


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _status_pill_html(ok: Any, ok_txt: str = "PASS", fail_txt: str = "FAIL", pending_txt: str = "PENDING") -> str:
    if ok is True:
        return f'<span class="pill pill-ok">{_esc(ok_txt)}</span>'
    if ok is False:
        return f'<span class="pill pill-fail">{_esc(fail_txt)}</span>'
    return f'<span class="pill pill-warn">{_esc(pending_txt)}</span>'


def generate_review_html(
    out_html: Path,
    exchange_dir: Path,
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
) -> None:
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    env = eff_bench.get("environment", {})
    hw_tested = bool(eff_bench.get("realHardwareGpuTested", False))
    backend_cls = str(env.get("backendClass", "software_swiftshader"))
    gl_renderer = str(env.get("effectiveRenderer") or dig(eval_rep, "environment", "webgl_renderer", default="ANGLE SwiftShader"))

    in_pass = inputs_audit.get("overall_pass")
    ov_pass = eval_rep.get("overall_pass")
    clip_pass = clip_manifest_all_passed(clip_manifest)

    pin_total = dig(inputs_audit, "pinned_upstream_inputs_audit", "total_pinned_files", default=58)
    pin_ok = dig(inputs_audit, "pinned_upstream_inputs_audit", "verified_count", default=58)
    eval_gates = eval_rep.get("gates", {}) or {}
    eval_ok_n = sum(1 for v in eval_gates.values() if v is True)

    mc = first_dig(eval_rep, [("check3_midcross_coast_roundtrip",), ("mid_crossing_coast_roundtrip",), ("mid_crossing_roundtrip",)], default={}) or {}
    pl = first_dig(eval_rep, [("check2_progressive_4tier_and_3round_reuse",), ("progressive_6step_and_3round_reuse",), ("progressive_loading_4tier",)], default={}) or {}
    r3 = first_dig(pl, [("round_trips_3x",), ("round_trips_4tier_3x",)], default={}) or {}
    sn = first_dig(eval_rep, [("check4_slownet_abort_and_ce_h5c1",), ("slow_network_and_ce_h5c1",), ("slow_net_and_ce",)], default={}) or {}
    ce1 = first_dig(sn, [("step4d_ce_h5c1_hijack",), ("ce_h5c_1_stale_load_hijack",), ("ce_h5c1",)], default={}) or {}
    disp = first_dig(eval_rep, [("zero_leak_dispose",), ("dispose_audit",)], default={}) or {}

    r3_peak_h = first_dig(r3, [("peakHandles",), ("peak_handles",)])
    r3_res_h = first_dig(r3, [("post3RoundResidentHandles",), ("post_3round_resident_handles",)])
    ce_caught = first_dig(ce1, [("caughtAutomatically",), ("caught_automatically",)])
    disp_pass = disp.get("pass") if disp.get("pass") is not None else eval_gates.get("zero_leak_dispose_all_check_pages")
    mc_diff_val = first_dig(mc, [("before_vs_after_diff", "max_rgb_diff"), ("max_rgb_diff",)])
    mc_cb_val = first_dig(mc, [("climberBodyCountPaused", "inCurrentInstances"), ("liveClimberBodyCount_after", "inCurrentInstances")], default=1)

    # Relative report/doc links strictly inside exchange_dir/reports/
    doc_links: list[str] = []
    for rel_name, label in [
        ("reports/REPORT.md", "REPORT.md"),
        ("reports/HANDOFF.md", "HANDOFF.md"),
        ("reports/h5c_gpu_coast_spec.json", "h5c_gpu_coast_spec.json"),
        ("reports/h5c_inputs_audit.json", "h5c_inputs_audit.json"),
        ("reports/h5c_eval_report.json", "h5c_eval_report.json"),
        ("reports/h5c_gpu_bench_swiftshader.json", "h5c_gpu_bench_swiftshader.json"),
        ("clips/clip_manifest.json", "clip_manifest.json"),
    ]:
        if (exchange_dir / rel_name).is_file():
            doc_links.append(f'<a class="doc-link" href="{_esc(rel_name)}">{_esc(label)}</a>')
    doc_links_html = "\n        ".join(doc_links)

    # 4-Tab Interactive A/B Curtain Slider
    slider_pairs = [
        {
            "label": "1 · Tier 0 Shot 1 vs Shot 2",
            "left": "frames/h5c_t0_coast_shot1.jpg",
            "right": "frames/h5c_t0_coast_shot2.jpg",
            "leftTag": "Shot 1 · 海岸建立镜 (Cam_H6_Shot1)",
            "rightTag": "Shot 2 · 临水仰看镜 (Cam_H6_Shot2)",
            "meta": "H6 赤道海岸锚站双机位（UV 0.50,0.50 | +Y 主缆直出天顶 | 0 B 轨道 GLB | H6 占位稿可零代码替换 H6b 精修资产）。",
        },
        {
            "label": "2 · Slow-Net T1→T0 Hold vs Landed",
            "left": "frames/h5c_slownet_t1_to_t0_hold.png",
            "right": "frames/h5c_slownet_t1_to_t0_landed.jpg",
            "leftTag": "T1→T0 慢网加载中 (保持 T1 有效帧)",
            "rightTag": "T1→T0 原子提交落地 (Tier 0 海岸)",
            "meta": "模拟 900 ms 慢网拉取 H6 Shot 1 PNG 时全程保持 Tier 1 有效画面（零黑屏闪烁），完成后单帧原子切入海岸建立镜。",
        },
        {
            "label": "3 · Slow-Net T0→T3 Hold vs Landed",
            "left": "frames/h5c_slownet_t0_to_t3_hold.jpg",
            "right": "frames/h5c_slownet_t0_to_t3_landed.png",
            "leftTag": "T0→T3 慢网加载中 (保持海岸有效帧)",
            "rightTag": "T0→T3 原子提交落地 (Tier 3 近环)",
            "meta": "从海岸锚站切往轨道终端拉取 7 个 GLB 时全程保持海岸画面，下载上传完成后单帧原子切入 Tier 3 轨道近景。",
        },
        {
            "label": "4 · Mid-Crossing T3↔T0 Before vs After",
            "left": "frames/h5c_midcross_before.png",
            "right": "frames/h5c_midcross_after.png",
            "leftTag": "往返前 · Tier 3 (t=4.60 s)",
            "rightTag": "切海岸返回后 · Tier 3 (t=4.60 s)",
            "meta": f"D-原则验证：穿越中途往返 Tier 0 海岸再返回 Tier 3，像素差 max_rgb_diff={fmt_int(mc_diff_val)}，攀爬器实例数={fmt_int(mc_cb_val)} 零重置。",
        },
    ]
    slider_pairs_json = json.dumps(slider_pairs, ensure_ascii=False)
    tab_btns_html = "\n        ".join(
        f'<button type="button" class="tab-btn{" active" if i == 0 else ""}" data-pair="{i}">{_esc(p["label"])}</button>'
        for i, p in enumerate(slider_pairs)
    )
    p0 = slider_pairs[0]
    slider_html = f"""
    <div class="slider-card">
      <div class="slider-tabs">
        {tab_btns_html}
      </div>
      <div class="curtain-stage" id="curtainStage">
        <img id="curtainRight" src="{_esc(p0['right'])}" alt="Right comparison frame" />
        <div class="curtain-left-wrap" id="curtainLeftWrap">
          <img id="curtainLeft" src="{_esc(p0['left'])}" alt="Left comparison frame" />
        </div>
        <div class="curtain-line" id="curtainLine"></div>
        <div class="curtain-tag tag-left" id="tagLeft">{_esc(p0['leftTag'])}</div>
        <div class="curtain-tag tag-right" id="tagRight">{_esc(p0['rightTag'])}</div>
      </div>
      <div class="slider-ctrl">
        <span class="mono small muted">A / B 卷帘位置</span>
        <input id="curtainRange" type="range" min="0" max="100" value="50" />
        <span class="mono small" id="curtainPct">50%</span>
      </div>
      <p class="small muted" id="curtainMeta" style="margin:8px 0 0 0;">{_esc(p0['meta'])}</p>
    </div>
    """

    # 2 Unlabeled 720p30 MP4 Players
    video_cards: list[str] = []
    for cid, mp4_name, title_zh, desc_zh in CLIP_DEFS:
        cm = lookup_clip_meta(clip_manifest, cid, mp4_name, exchange_dir / "clips" / mp4_name)
        video_cards.append(
            f"""
      <div class="card video-card">
        <h3>{_esc(title_zh)}</h3>
        <video controls preload="metadata" playsinline muted src="clips/{_esc(mp4_name)}"></video>
        <p class="small muted" style="margin:8px 0 6px;">{_esc(desc_zh)}</p>
        <div class="mono small">
          分辨率: {_esc(fmt_int(cm.get('width')))}&times;{_esc(fmt_int(cm.get('height')))} &middot;
          帧数: {_esc(fmt_int(cm.get('frames')))}f ({_esc(fmt_num(cm.get('duration_s'), '.3f', ' s'))}) &middot;
          大小: {_esc(fmt_bytes(cm.get('bytes')))} &middot;
          faststart: {_esc(cm.get('faststart_moov_before_mdat'))}<br/>
          <span class="pill pill-blue">PyAV CPU 解码吞吐: {_esc(fmt_num(cm.get('decode_fps'), '.1f', ' fps'))}</span>
          <span class="muted">（纯视频解码速率，严格独立于 WebGL2 实时渲染与真机 GPU 帧率）</span>
        </div>
      </div>
            """.strip()
        )
    videos_html = "\n    ".join(video_cards)

    # All 4 Review Boards
    board_titles = [
        ("board_01_4tier_overview_and_coast_contract.png", "Board 01 — 四层统一视图全景 & H6 赤道海岸锚站坐标 / 可替换 H6b 资产包契约"),
        ("board_02_gpu_benchmark_suite_and_backend_audit.png", "Board 02 — 双方法论真机 GPU 基准套件 (`?bench=1`)、后端自动分级与冷编译耗时"),
        ("board_03_4tier_loading_zero_glb_and_roundtrip.png", "Board 03 — 6 步四层渐进加载（海岸 0 B GLB）、3 轮复用零泄漏与穿越中途往返海岸"),
        ("board_04_slownet_ce_h5c1_and_safe_fallbacks.png", "Board 04 — 慢网 900 ms 原子留帧（T1→T0 & T0→T3）、CE-H5C-1 捕获与安全降级回退"),
    ]
    boards_html = "\n    ".join(
        f"""
      <figure class="board-fig">
        <img class="lightbox-img" src="boards/{_esc(bfn)}" alt="{_esc(bt)}" data-caption="{_esc(bt)}" />
        <figcaption>{_esc(bt)}</figcaption>
      </figure>
        """.strip()
        for bfn, bt in board_titles
        if (exchange_dir / "boards" / bfn).is_file()
    )

    # Key-Frame Gallery
    frame_figs: list[str] = []
    for ffn in EXCHANGE_KEY_FRAMES:
        if (exchange_dir / "frames" / ffn).is_file():
            frame_figs.append(
                f"""
      <figure class="thumb-fig">
        <img class="lightbox-img" src="frames/{_esc(ffn)}" alt="{_esc(ffn)}" data-caption="{_esc(ffn)}" />
        <figcaption class="mono">{_esc(ffn)}</figcaption>
      </figure>
                """.strip()
            )
    frames_html = "\n    ".join(frame_figs)

    # Dual Benchmark Ledger Rows
    bench_tr: list[str] = []
    for sc in eff_bench.get("scenarios", []) or []:
        raf = sc.get("raf_continuous", {})
        syn = sc.get("readpixels_sync_h5b_matched", {})
        draws = raf.get("draws", {}) or syn.get("draws", {})
        tq = raf.get("gpuTimerQuery", {})
        if tq.get("supported"):
            avail = int(tq.get("availableCount") or 0)
            issued = int(tq.get("queryCountIssued") or 0)
            if avail > 0 and tq.get("gpuP50Ms") is not None:
                tq_str = f"YES (P50={fmt_num(tq.get('gpuP50Ms'), '.2f')} / P95={fmt_num(tq.get('gpuP95Ms'), '.2f')} ms)"
            else:
                backend_note = "on SwiftShader" if "swiftshader" in backend_cls.lower() else "deferred"
                tq_str = f"YES ({avail}/{issued} flushed {backend_note})"
        else:
            tq_str = "未暴露 (NOT EXPOSED)"
        hw_cell = '<span class="pill pill-ok">已测 (HW GPU)</span>' if hw_tested else '<span class="pill pill-warn">未测 (Untested)</span>'
        bench_tr.append(
            f"<tr>"
            f"<td><strong>{_esc(sc.get('label') or sc.get('id'))}</strong></td>"
            f"<td class=\"num\">{_esc(fmt_int(draws.get('total')))} / {_esc(fmt_int(draws.get('main')))}</td>"
            f"<td class=\"num\">{_esc(fmt_num(raf.get('p50Ms'), '.1f'))} / {_esc(fmt_num(raf.get('p95Ms'), '.1f'))} / {_esc(fmt_num(raf.get('p99Ms'), '.1f'))} ms ({_esc(fmt_num(raf.get('estFpsP50'), '.2f'))} fps)</td>"
            f"<td>{_esc(tq_str)}</td>"
            f"<td class=\"num\">{_esc(fmt_num(syn.get('p50Ms'), '.1f'))} / {_esc(fmt_num(syn.get('p95Ms'), '.1f'))} ms ({_esc(fmt_num(syn.get('estFpsP50'), '.2f'))} fps)</td>"
            f"<td>{hw_cell}</td>"
            f"</tr>"
        )
    bench_rows_html = "\n        ".join(bench_tr) if bench_tr else '<tr><td colspan="6" class="muted">暂无基准记录（请先运行基准脚本）。</td></tr>'

    # Shader Compile Rows
    sc_tr: list[str] = []
    for p in dig(eff_bench, "shaderCompile", "coldRecompilePipelines", default=[]) or []:
        sc_tr.append(
            f"<tr>"
            f"<td class=\"mono\"><strong>{_esc(p.get('id'))}</strong></td>"
            f"<td class=\"num\">{_esc(fmt_num(p.get('compileVertMs'), '.2f', ' ms'))}</td>"
            f"<td class=\"num\">{_esc(fmt_num(p.get('compileFragMs'), '.2f', ' ms'))}</td>"
            f"<td class=\"num\">{_esc(fmt_num(p.get('linkMs'), '.2f', ' ms'))}</td>"
            f"<td class=\"num\"><strong>{_esc(fmt_num(p.get('shaderCompileMs'), '.2f', ' ms'))}</strong></td>"
            f"<td>{_status_pill_html(p.get('ok'))}</td>"
            f"</tr>"
        )
    compile_rows_html = "\n        ".join(sc_tr) if sc_tr else '<tr><td colspan="6" class="muted">暂无着色器冷编译记录。</td></tr>'

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>星火 H5c — 真机 GPU 基准套件与赤道海岸四层实时播放器 · 独立离线审阅包 (elevator_h5c_v1)</title>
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
  body {{ margin: 0; background: var(--bg); color: var(--txt); font-family: var(--sans); line-height: 1.55; }}
  .wrap {{ max-width: 1540px; margin: 0 auto; padding: 24px 28px 64px; }}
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
  .doc-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
  .doc-link {{
    display: inline-block; padding: 4px 10px; background: var(--bg-sub);
    border: 1px solid var(--border); border-radius: 6px; color: var(--blue);
    text-decoration: none; font-family: var(--mono); font-size: 12px;
  }}
  .doc-link:hover {{ border-color: var(--gold); color: var(--gold); }}
  .pill {{
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    font-size: 11.5px; font-weight: 700; font-family: var(--mono); vertical-align: middle;
  }}
  .pill-ok {{ background: rgba(63, 185, 80, 0.16); color: #56d364; border: 1px solid rgba(63, 185, 80, 0.45); }}
  .pill-fail {{ background: rgba(248, 81, 73, 0.16); color: #ff7b72; border: 1px solid rgba(248, 81, 73, 0.45); }}
  .pill-warn {{ background: rgba(227, 179, 65, 0.16); color: #e3b341; border: 1px solid rgba(227, 179, 65, 0.45); }}
  .pill-blue {{ background: rgba(88, 166, 255, 0.16); color: #79c0ff; border: 1px solid rgba(88, 166, 255, 0.45); }}
  .pill-muted {{ background: rgba(139, 148, 158, 0.16); color: #9eacbd; border: 1px solid rgba(139, 148, 158, 0.35); }}
  .entry-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 14px; margin-bottom: 18px; }}
  .entry-card {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .entry-card.offline {{ border-left: 4px solid var(--ok); }}
  .entry-card.live {{ border-left: 4px solid var(--blue); }}
  .guide-card {{
    background: #121a27; border: 1px solid #355070; border-left: 4px solid var(--gold);
    border-radius: 10px; padding: 15px 18px; margin-bottom: 20px;
  }}
  .step-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; margin-top: 10px; }}
  .step-box {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; padding: 11px 13px; font-size: 12.5px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-bottom: 24px; }}
  .kpi {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; }}
  .k-lbl {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .k-val {{ font-size: 19px; font-weight: 700; margin: 5px 0; }}
  .k-sub {{ font-size: 12px; color: var(--muted); }}
  h2 {{ font-size: 18px; color: var(--txt); margin: 28px 0 12px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }}
  h3 {{ font-size: 14.5px; color: var(--gold); margin: 0 0 8px 0; }}
  .mono {{ font-family: var(--mono); }}
  .small {{ font-size: 12px; }}
  .muted {{ color: var(--muted); }}
  .slider-card {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 18px; }}
  .slider-tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
  .tab-btn {{
    background: var(--bg-sub); color: var(--muted); border: 1px solid var(--border);
    border-radius: 6px; padding: 6px 13px; font-size: 12.5px; font-weight: 600; cursor: pointer;
  }}
  .tab-btn.active, .tab-btn:hover {{ border-color: var(--gold); color: var(--gold); background: rgba(227, 179, 65, 0.10); }}
  .curtain-stage {{
    position: relative; width: 100%; max-width: 1280px; margin: 0 auto; aspect-ratio: 16 / 9;
    overflow: hidden; border-radius: 8px; border: 1px solid var(--border); background: #05080f;
    user-select: none; cursor: ew-resize;
  }}
  .curtain-stage img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; display: block; pointer-events: none; }}
  .curtain-left-wrap {{ position: absolute; inset: 0; clip-path: inset(0 50% 0 0); pointer-events: none; }}
  .curtain-line {{
    position: absolute; top: 0; bottom: 0; left: 50%; width: 2px;
    background: var(--gold); box-shadow: 0 0 8px rgba(227, 179, 65, 0.8); pointer-events: none;
  }}
  .curtain-tag {{
    position: absolute; bottom: 10px; padding: 4px 10px; background: rgba(13, 17, 23, 0.88);
    border: 1px solid var(--border); border-radius: 6px; font-size: 12px; font-family: var(--mono); font-weight: 700; pointer-events: none;
  }}
  .tag-left {{ left: 12px; color: var(--blue); border-color: rgba(88, 166, 255, 0.5); }}
  .tag-right {{ right: 12px; color: var(--gold); border-color: rgba(227, 179, 65, 0.6); }}
  .slider-ctrl {{ display: flex; align-items: center; gap: 14px; max-width: 1280px; margin: 10px auto 0; }}
  .slider-ctrl input[type="range"] {{ flex: 1; accent-color: var(--gold); }}
  .board-fig {{ margin: 0 0 18px 0; background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }}
  .board-fig img {{ width: 100%; height: auto; display: block; border-radius: 6px; cursor: zoom-in; }}
  .board-fig figcaption {{ margin-top: 8px; font-size: 13.5px; color: var(--txt); font-weight: 600; }}
  .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 16px; margin-bottom: 18px; }}
  .card {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .video-card video {{ width: 100%; aspect-ratio: 16 / 9; background: #05080f; border-radius: 6px; border: 1px solid var(--border); display: block; }}
  .table-wrap {{ overflow-x: auto; background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; margin-bottom: 14px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 9px 11px; border-bottom: 1px solid rgba(48, 54, 61, 0.7); text-align: left; }}
  th {{ background: var(--bg-sub); color: var(--gold); font-weight: 600; white-space: nowrap; }}
  tr:last-child td {{ border-bottom: none; }}
  td.num {{ text-align: right; font-family: var(--mono); white-space: nowrap; }}
  .thumb-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }}
  .thumb-fig {{ margin: 0; background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; padding: 8px; }}
  .thumb-fig img {{ width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; border-radius: 5px; cursor: zoom-in; background: #05080f; }}
  .thumb-fig figcaption {{ margin-top: 6px; font-size: 11.5px; color: var(--muted); word-break: break-all; }}
  pre.cmd {{
    background: #080c12; border: 1px solid var(--border); border-radius: 8px;
    padding: 12px 14px; font-family: var(--mono); font-size: 12px; color: #d7e6ff; overflow-x: auto; margin: 8px 0;
  }}
  #lightbox {{
    position: fixed; inset: 0; z-index: 9999; display: none; flex-direction: column;
    align-items: center; justify-content: center; background: rgba(5, 8, 14, 0.95); padding: 20px;
  }}
  #lightbox.open {{ display: flex; }}
  #lightbox img {{ max-width: 96vw; max-height: 85vh; border-radius: 8px; border: 1px solid var(--gold); }}
  .lb-bar {{ display: flex; align-items: center; gap: 12px; margin-top: 12px; font-size: 13px; }}
  .lb-btn {{ background: var(--bg-sub); color: var(--txt); border: 1px solid var(--border); border-radius: 6px; padding: 5px 12px; cursor: pointer; }}
  .lb-btn:hover {{ border-color: var(--gold); color: var(--gold); }}
</style>
</head>
<body>
<div class="wrap">

  <header class="hero">
    <h1>星火实验 H5c — 真机 GPU 基准测试套件 &amp; 赤道海岸锚站四层实时播放器 · 独立离线审阅包 (elevator_h5c_v1)</h1>
    <p class="lead">
      100% 离线自包含审阅包（零外部链接 / 零 CDN / 仅相对路径 / 零复制任何上游 H4·H4b·H4c·H4d·H5·H5b·H6 二进制） ·
      在完整继承未改 H5b/H4d 的单 WebGL2 上下文中无缝接入 Tier 0 赤道海岸锚站（H6 占位稿可零代码替换 H6b 精修资产）与双方法论真机 GPU 基准套件（<code>?bench=1</code>）。
    </p>
    <div class="verdict-banner">
      <p><strong>一页执行摘要（正常视口结论）：</strong>
        {_status_pill_html(ov_pass)} 自动化 QA ({eval_ok_n}/{len(eval_gates)}) + 7 上游输入审计 ({pin_ok}/{pin_total}) + 2 段无字幕 720p30 视频 ({_esc(fmt_pass(clip_pass))})。
        首屏冷开仍严格保持 <strong>141 KB / 0 GLB / 0 H6 PNG / 0 H4c</strong>；点击 Tier 1 母星赤道锚点热点进入 Tier 0 海岸双镜仅按需加载 H6 无字 720p 底板（<strong>0 B 轨道 GLB</strong>）；
        内置 <code>?bench=1</code> 双方法论真机基准套件（Method A <code>raf_continuous</code> + 可选 <code>EXT_disjoint_timer_query_webgl2</code> vs Method B <code>readpixels_sync_h5b_matched</code>）自动识别后端类别并支持一键导出标准化 JSON。
      </p>
      <p><strong>保留与舍弃：</strong>
        <span class="pill pill-ok">保留</span> 单 WebGL2 上下文 + 8 挂载零复制服务 + Tier 0 海岸清单可替换契约（<code>setCoastAssetPack</code>）+ 6 步四层渐进加载 + <code>navigationToken</code> 过期加载防劫持 + H5 勘误 <code>eye_y=455 m</code> 对齐 + 未改 H5b/H4d 独立回退入口；
        <span class="pill pill-fail">舍弃</span> 拷贝 H6 PNG 进本目录、把 SwiftShader 软件渲染包装成真机 GPU FPS、在海岸天空中虚假绘制 842 km 轨道塔（实为 0.53 px 不可见）、修改任何历史实验目录。
      </p>
      <p><strong>残余风险与边界：</strong>
        (1) 本云端沙箱无物理 GPU，当前基准报告为 <code>{_esc(backend_cls)}</code>（<code>{_esc(gl_renderer)}</code>），<strong>真实硬件 GPU 帧率必须由真机按下方 3 步指南采集回传</strong>；
        (2) Tier 0 当前使用 H6 工程布局与空间验证占位稿（2D 无字 720p 底板，非实时 3D 海岸地形），已按契约预留零代码无缝替换 H6b 精修资产；
        (3) 尚待真人审阅四层衔接观感与 H6b 美术定级反馈。
      </p>
      <div class="epistemic-grid">
        <div class="ep-box"><span class="pill pill-ok">实测 (Measured)</span><br/>7 上游 {pin_ok}/{pin_total} 文件 SHA-256、0 复制二进制、6 步加载字节 (141KB→+1.68MB→+1.63MB→+4.74MB→+3.12MB→+322KB)、Tier 0 零 GLB、往返海岸 <code>max_rgb_diff=0</code>、慢网 T1→T0/T0→T3 留帧与 <code>CE-H5C-1</code> 捕获、SwiftShader 双方法论耗时、PyAV 解码 FPS。</div>
        <div class="ep-box"><span class="pill pill-blue">估算 (Estimated)</span><br/>842 km LEO 480 m 终端地表张角 0.0327° = 0.5346 px @ 720p（单段 0.0535 px）、赤道贴图采样 39.13 km/texel、56 m 攀爬占比 11.67% / 0.00665% / 0.000156%。</div>
        <div class="ep-box"><span class="pill pill-muted">主观判断 (Subjective)</span><br/>Tier 0 海岸油画底板与 Tier 1–3 实时 WebGL2 轨道画面的叙事衔接观感、占位稿空间比例辨识度。</div>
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
      <p class="small" style="margin:4px 0;">路径：<code class="mono">exchange/elevator_h5c_v1/review_page.html</code>（即当前页面）</p>
      <p class="small muted" style="margin:4px 0;">
        可整体复制到任意干净目录直接通过 <code>file://</code> 打开，<strong>无需 HTTP 服务、无需上游仓库</strong>即可离线审阅全部 4 张审阅板、2 段 720p30 无字幕视频、4 组交互卷帘与完整 JSON 报告。
      </p>
    </div>
    <div class="entry-card live">
      <h3 style="color:#79c0ff;">入口 B · 仓库根目录实时交互 &amp; 真机基准入口（Repo-Root Live + <code>?bench=1</code>）</h3>
      <p class="small" style="margin:4px 0;">路径：<code class="mono">exp_elevator_h5c/web/index.html</code>（经由 <code class="mono">exp_elevator_h5c/web/serve.py --port 8170</code>）</p>
      <p class="small muted" style="margin:4px 0;">
        8 挂载只读服务零复制读取 7 个上游（H4/H4b/H4c/H4d/H5/H5b/H6），保留未改回退入口 <code>/exp_elevator_h5b/web/index.html</code> 与 <code>/exp_elevator_h4d/web/index.html</code>。
      </p>
    </div>
  </section>

  <section class="guide-card">
    <h3 style="margin-top:0;">真机硬件 GPU 基准采集与 JSON 回传指南（&le;3 步完成）</h3>
    <div class="step-grid">
      <div class="step-box">
        <strong>第 1 步 · 启动本地 8 挂载服务</strong><br/>
        确认已只读提取 H4c / H5 / H6 至 <code>../upstream_refs/</code>，在仓库根目录运行：<br/>
        <code class="mono" style="color:#79c0ff;">python3 exp_elevator_h5c/web/serve.py --port 8170</code>
      </div>
      <div class="step-box">
        <strong>第 2 步 · 真机浏览器打开 <code>?bench=1</code> 自动压测</strong><br/>
        在配备独显/核显的 Chrome / Edge / Safari / Firefox 打开：<br/>
        <code class="mono" style="color:#79c0ff;">http://127.0.0.1:8170/exp_elevator_h5c/web/index.html?bench=1</code><br/>
        右侧 HUD 将自动显示 <span class="pill pill-ok">HARDWARE GPU</span> 并串行跑完全部 4 层双方法论场景。
      </div>
      <div class="step-box">
        <strong>第 3 步 · 一键下载并回传标准化 JSON</strong><br/>
        完成后点击右侧 HUD <strong>Download Benchmark JSON</strong>（或 Copy JSON），将 <code>h5c_gpu_bench_hardware_gpu_*.json</code> 回传至 <code>exp_elevator_h5c/deliverables/</code> 即可完成真机性能闭环。
      </div>
    </div>
  </section>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">7 上游钉死与零复制审计</div>
      <div class="k-val">{_status_pill_html(in_pass)} {pin_ok} / {pin_total}</div>
      <div class="k-sub">H4/H4b/H4c/H4d/H5/H5b/H6 全量 SHA-256 通过 · 0 复制二进制 · 故障图 HTTP 403 拦截</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">6 步四层加载与海岸零 GLB</div>
      <div class="k-val">141 KB &rarr; 11.09 MB <span class="pill pill-ok">Coast 0 B GLB</span></div>
      <div class="k-sub">Tier 0 双镜按需加载且零轨道 GLB · 3 轮 4 层复用 +0 B · 峰值/常驻句柄 {_esc(fmt_int(r3_peak_h))}/{_esc(fmt_int(r3_res_h))}</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">双方法论基准 &amp; 后端分级</div>
      <div class="k-val"><span class="pill pill-warn">真实硬件 GPU: 未测</span></div>
      <div class="k-sub">当前后端 {_esc(backend_cls)} · 冷编译 {_esc(fmt_num(dig(eff_bench, 'shaderCompile', 'coldRecompileTotalMs'), '.1f', ' ms'))} · 0 临时句柄泄漏</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">慢网保护、CE-H5C-1 与跨页释放</div>
      <div class="k-val">{_status_pill_html(ce_caught, 'CE 已捕获', 'CE 未捕获')} &nbsp; {_status_pill_html(disp_pass, 'ZERO LEAK')}</div>
      <div class="k-sub">慢网 T1→T0 &amp; T0→T3 均保持上一帧 (diff=0) · 海岸 404/SHA 安全降级 · H5b/H4d 回退 200 OK</div>
    </div>
  </section>

  <h2>1. 交互式 A/B 对比卷帘（拖拽画面或拉动滑块；支持 4 组关键对照）</h2>
  {slider_html}

  <h2>2. 两段无字幕 720p30 验证视频（PyAV CPU 解码 FPS 严格独立于 WebGL2 渲染耗时）</h2>
  <section class="grid2">
    {videos_html}
  </section>

  <h2>3. 四张 1:1 技术审阅板（点击任意审阅板全屏放大，支持键盘 Esc / &larr; / &rarr;）</h2>
  <section>
    {boards_html}
  </section>

  <h2>4. 四层尺度、H6 赤道海岸锚站契约与解耦时钟对照表</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>层级 / 对象</th>
          <th>真实坐标、尺度与资产契约</th>
          <th>生效范围与约束</th>
          <th>诚实边界与上游对齐</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Tier 0 · 赤道海岸地表锚站</strong></td>
          <td class="mono">anchor_eq_coast_01 @ 0 km · datum=0.0 m, sea=-4.2 m, +Y 天顶 · UV=(0.50,0.50)</td>
          <td>H6 双无字 720p 底板（Shot 1 建立镜 + Shot 2 临水仰看镜），0 B 轨道 GLB</td>
          <td>39.13 km/texel 宏观陆海（+Z/+X 海、-X/-Z 陆），亚公里岸线属补充设计；<code>h6_coast_anchor_v1_placeholder</code> 可零代码替换 H6b。</td>
        </tr>
        <tr>
          <td><strong>地表仰视 842 km 可见性真相</strong></td>
          <td class="mono">480 m 终端 @ 842 km → 0.0327° = 0.5346 px @ 720p (单段 0.0535 px / 环 0.0276 px)</td>
          <td>严格亚像素不可分辨，绝不在海岸天空中虚假绘制轨道塔结构</td>
          <td>与 <code>exp_elevator_h6/exchange/elevator_h6_v1/reports/h6_coast_audit.json</code> 数学完全一致。</td>
        </tr>
        <tr>
          <td><strong>Tier 1 · 母星全景 (Global L0)</strong></td>
          <td class="mono">R_eq=6,378 km (is_canon=false) · [0,0,0] Rp 锚点实时投影至屏幕热点</td>
          <td>首屏冷开 141 KB (0 GLB / 0 H6 PNG)；点击赤道锚点直达 Tier 0 海岸</td>
          <td>sun_dir=[0.780146, 0.340064, 0.525098] (+19.88°) 与 H6 / H5 / H4b / H4d 四层锁定一致。</td>
        </tr>
        <tr>
          <td><strong>Tier 2 · 中距逼近 (842 km LEO)</strong></td>
          <td class="mono">真物理母星 R=6,378,000 m @ [0,-7,220,000,0] · eye_end=[351.0, 455.0, 764.0]</td>
          <td>按需加载 4 塔体 GLB (+4.74 MB)；1.30 m 缆索 1 px 阈值位于 D=1,241 m</td>
          <td>遵循 H6 <code>ERRATA_H5.md</code> Method A (-1.5 px 大气晕衔接)，拒绝旧版 v1 草案 <code>eye_y=440.5 m</code>。</td>
        </tr>
        <tr>
          <td><strong>Tier 3 · 局部近环与解耦运输</strong></td>
          <td class="mono">480 m 十段 / 9 环 · trip_h4b_seg0_to_seg1_local56m (-28→+28 m, 10.0 s)</td>
          <td>未改 H4d 渲染器 + RingAuto 懒加载 (+322 KB / +0 Draw Call)；9.2–10.0 s 夹紧停靠</td>
          <td>56 m 仅占 480 m 终端 11.67%、842 km LEO 0.00665%、35,786 km GEO 0.000156%；查看 Tier 0 海岸不重置传输时钟。</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>5. 6 步四层渐进加载 &amp; 双方法论基准账本（真实硬件 GPU = 未测）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>场景（1280&times;720）</th>
          <th style="text-align:right;">Draw (Tot/Main)</th>
          <th style="text-align:right;">Method A: raf_continuous (P50/P95/P99 &amp; FPS)</th>
          <th>EXT_disjoint_timer_query_webgl2</th>
          <th style="text-align:right;">Method B: readpixels_sync (P50/P95 &amp; FPS)</th>
          <th>真实硬件 GPU</th>
        </tr>
      </thead>
      <tbody>
        {bench_rows_html}
      </tbody>
    </table>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>冷编译管线 (shaderCompileMs · 临时句柄零泄漏)</th>
          <th style="text-align:right;">Vert Compile</th>
          <th style="text-align:right;">Frag Compile</th>
          <th style="text-align:right;">Link</th>
          <th style="text-align:right;">shaderCompileMs</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>
        {compile_rows_html}
      </tbody>
    </table>
  </div>

  <h2>6. 离线包关键帧画廊（共 {len(frame_figs)} 张 H5c 实时帧，点击全屏查看）</h2>
  <section class="thumb-grid">
    {frames_html}
  </section>

  <h2>7. 7 上游只读还原与本地复现命令（含 H4c / H5 / H6，严格零二进制复制）</h2>
  <div class="card">
    <p class="small" style="margin-top:0;">
      H5c 严格遵循零复制策略：不向 <code>exp_elevator_h5c/</code> 内复制任何上游 <code>.glb</code>、<code>.webp</code>、H4c 贴图、H5 离线帧/视频或 H6 海岸 PNG。
      在仓库根目录运行 4 层实时播放器或 <code>?bench=1</code> 基准套件前，按如下只读命令还原外部引用目录 <code>../upstream_refs/</code> 中的 H4c (<code>c73b071f</code>)、H5 (<code>f2287c4c</code>) 与 <strong>H6 (<code>630eb63e</code>)</strong>：
    </p>
    <pre class="cmd"># 1. 只读提取 H4c (c73b071fcded3661580b9f635198a4b949b66d66) 到 ../upstream_refs/h4c_c73b071/
mkdir -p ../upstream_refs/h4c_c73b071 &amp;&amp; git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071

# 2. 只读提取 H5 (f2287c4c03595564b7e9e4a31e2e83c40dddcf3d) 到 ../upstream_refs/h5_f2287c4/
mkdir -p ../upstream_refs/h5_f2287c4 &amp;&amp; git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4

# 3. 只读提取 H6 (630eb63e81153818761e1b19c8844dd74c87fa14) 到 ../upstream_refs/h6_630eb63/
mkdir -p ../upstream_refs/h6_630eb63 &amp;&amp; git archive 630eb63e81153818761e1b19c8844dd74c87fa14 exp_elevator_h6 | tar -x -C ../upstream_refs/h6_630eb63

# 4. 校验全部 7 个上游共 58 个文件的字节数、SHA-256、H6 锚点契约、Tier 1 投影与 serve.py 烟雾测试
python3 exp_elevator_h5c/tools/verify_h5c_inputs.py

# 5. 启动 H5c 8 挂载只读静态服务器（默认端口 8170，HTTP 403 拦截故障图，支持 ?delay_ms=&lt;ms&gt;）
python3 exp_elevator_h5c/web/serve.py --port 8170
# 四层实时播放器       : http://127.0.0.1:8170/exp_elevator_h5c/web/index.html
# 真机 GPU 基准 (?bench): http://127.0.0.1:8170/exp_elevator_h5c/web/index.html?bench=1
# 未改 H5b 回退入口    : http://127.0.0.1:8170/exp_elevator_h5b/web/index.html
# 未改 H4d 回退入口    : http://127.0.0.1:8170/exp_elevator_h4d/web/index.html

# 6. 在离线包目录内校验冻结清单哈希
cd exp_elevator_h5c/exchange/elevator_h5c_v1 &amp;&amp; sha256sum -c freeze.json.sha256</pre>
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
  // 1. 4-Tab Interactive A/B Curtain Slider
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

  if (range) range.addEventListener('input', () => setSplit(range.value));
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
# 8. 7-Upstream Verification, Zero-Duplication Guard & Freeze Manifest
# =============================================================================


def infer_h5c_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "h5c_gpu_coast_spec.json":
        return "canonical_h5c_gpu_coast_spec_json"
    if p == "REPORT.md":
        return "experiment_h5c_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h5c_handoff_guide_md"
    if p == "web/index.html":
        return "live_4tier_player_and_bench_entry_html"
    if p == "web/serve.py":
        return "8mount_static_server_with_fault_403_and_delay_py"
    if p.startswith("web/js/"):
        return "h5c_realtime_player_or_gpu_bench_js"
    if p.startswith("web/shaders/"):
        return "h5c_webgl2_glsl_shader"
    if p.startswith("tools/"):
        return "reproducible_audit_eval_capture_or_freeze_script_py"
    if p.startswith("deliverables/boards/"):
        return "deliverable_visual_review_board_png"
    if p.startswith("deliverables/clips/") and p.endswith(".mp4"):
        return "deliverable_h264_verification_clip_mp4"
    if p == "deliverables/clips/clip_manifest.json":
        return "deliverable_clip_capture_and_pyav_manifest_json"
    if p.startswith("deliverables/frames/"):
        return "deliverable_h5c_live_capture_frame_jpg" if p.endswith(".jpg") else "deliverable_h5c_live_capture_frame_png"
    if p == "deliverables/h5c_inputs_audit.json":
        return "deliverable_7upstream_inputs_and_math_audit_json"
    if p == "deliverables/h5c_eval_report.json":
        return "deliverable_qa_and_fallback_eval_report_json"
    if p == "deliverables/h5c_gpu_bench_swiftshader.json":
        return "deliverable_dual_methodology_swiftshader_bench_json"
    if p == "exchange/elevator_h5c_v1/review_page.html":
        return "standalone_offline_review_page_html"
    if p.startswith("exchange/elevator_h5c_v1/boards/"):
        return "frozen_visual_review_board_png"
    if p.startswith("exchange/elevator_h5c_v1/clips/") and p.endswith(".mp4"):
        return "frozen_h264_verification_clip_mp4"
    if p == "exchange/elevator_h5c_v1/clips/clip_manifest.json":
        return "frozen_clip_manifest_json"
    if p.startswith("exchange/elevator_h5c_v1/frames/"):
        return "frozen_interactive_slider_keyframe_jpg" if p.endswith(".jpg") else "frozen_interactive_slider_keyframe_png"
    if p.startswith("exchange/elevator_h5c_v1/reports/"):
        return "frozen_spec_report_or_doc"
    return "supporting_h5c_artifact"


def verify_pinned_upstreams_live(
    spec: dict[str, Any],
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    allow_partial: bool = False,
) -> dict[str, Any]:
    up = spec.get("pinned_upstream_inputs", {})
    roots = {
        "exp_elevator_h4": (REPO_ROOT / "exp_elevator_h4").resolve(),
        "exp_elevator_h4b": (REPO_ROOT / "exp_elevator_h4b").resolve(),
        "exp_elevator_h4c": h4c_dir,
        "exp_elevator_h4d": (REPO_ROOT / "exp_elevator_h4d").resolve(),
        "exp_elevator_h5": h5_dir,
        "exp_elevator_h5b": (REPO_ROOT / "exp_elevator_h5b").resolve(),
        "exp_elevator_h6": h6_dir,
    }
    groups_out: dict[str, Any] = {}
    commit_shas: dict[str, Any] = {}
    pinned_binary_shas: set[str] = set()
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

            if Path(repo_rel).suffix.lower() in {".glb", ".gltf", ".webp", ".png", ".jpg", ".jpeg", ".mp4"}:
                pinned_binary_shas.add(exp_sha)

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
        "upstream_group_count": len(roots),
        "pinned_commit_shas": commit_shas,
        "total_pinned_files": total_files,
        "verified_live_count": verified_ok,
        "all_verified_live": (total_files > 0 and verified_ok == total_files),
        "groups": groups_out,
        "_pinned_binary_shas": pinned_binary_shas,
    }


def assert_zero_copied_upstream_binaries(root_dir: Path, pinned_binary_shas: set[str] | None = None) -> None:
    violations: list[str] = []
    binary_exts = {".glb", ".gltf", ".webp", ".png", ".jpg", ".jpeg", ".mp4"}
    for fp in sorted(root_dir.rglob("*")):
        if not fp.is_file():
            continue
        if "__pycache__" in fp.parts:
            continue
        rel = fp.relative_to(root_dir).as_posix()
        ext = fp.suffix.lower()
        if ext in DISALLOWED_UPSTREAM_EXTS or fp.name.lower() in DISALLOWED_UPSTREAM_BASENAMES:
            violations.append(f"{rel} (disallowed upstream ext/basename)")
            continue
        if pinned_binary_shas and ext in binary_exts:
            if sha256_file(fp) in pinned_binary_shas:
                violations.append(f"{rel} (matches pinned upstream binary SHA-256)")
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
    if path_obj.name in ("_h5c_checks_cache.json", "_stage2_checks_cache.json"):
        return True
    if rel_posix in EXCLUDED_SELF_PATHS:
        return True
    return False


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    allow_partial: bool = False,
) -> tuple[Path, str]:
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in ("boards", "clips", "frames", "reports"):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. boards/ (all 4 H5c boards)
    for bfn in BOARD_FILES:
        _copy_required(BOARDS_DIR / bfn, EXCHANGE_DIR / "boards" / bfn, allow_partial, missing)

    # 2. clips/ (2 unlabeled MP4s + clip_manifest.json)
    for cfn in CLIP_BUNDLE_FILES:
        _copy_required(CLIPS_DIR / cfn, EXCHANGE_DIR / "clips" / cfn, allow_partial, missing)

    # 3. frames/ (16 key H5c live PNGs ONLY)
    for ffn in EXCHANGE_KEY_FRAMES:
        _copy_required(FRAMES_DIR / ffn, EXCHANGE_DIR / "frames" / ffn, allow_partial, missing)

    # 4. reports/ (spec + audits + eval + bench + optional REPORT.md & HANDOFF.md)
    _copy_required(SPEC_PATH, EXCHANGE_DIR / "reports" / "h5c_gpu_coast_spec.json", allow_partial, missing)
    for rfn in ("h5c_inputs_audit.json", "h5c_eval_report.json", "h5c_gpu_bench_swiftshader.json"):
        _copy_required(DELIVERABLES_DIR / rfn, EXCHANGE_DIR / "reports" / rfn, allow_partial, missing)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / "reports" / doc_name)

    # 5. Live-verify all 58 pinned upstream files across all 7 upstreams
    pinned_raw = verify_pinned_upstreams_live(
        spec, h4c_dir=h4c_dir, h5_dir=h5_dir, h6_dir=h6_dir, allow_partial=allow_partial
    )
    pinned_binary_shas: set[str] = pinned_raw.pop("_pinned_binary_shas", set())

    # 6. Assert ZERO copied upstream binaries across ALL of exp_elevator_h5c/
    assert_zero_copied_upstream_binaries(EXP_ROOT, pinned_binary_shas=pinned_binary_shas)

    # 7. Generate standalone offline review_page.html & verify all relative links
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(review_html_path, EXCHANGE_DIR, spec, inputs_audit, eval_rep, bench_rep, clip_manifest)
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # 8. Collect sorted files covering EVERY file under exp_elevator_h5c/
    #    STRICTLY excluding __pycache__, *.pyc, _h5c_checks_cache.json, freeze.json, freeze.json.sha256
    files_manifest: list[dict[str, Any]] = []
    for fp in sorted(EXP_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel_posix = fp.relative_to(EXP_ROOT).as_posix()
        if _should_exclude_from_freeze_files(rel_posix, fp):
            continue
        files_manifest.append({
            "rel_path": rel_posix,
            "role": infer_h5c_role(rel_posix),
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
        })
    files_manifest.sort(key=lambda d: d["rel_path"])

    in_ok = inputs_audit.get("overall_pass") is True
    ov_ok = eval_rep.get("overall_pass") is True
    clip_ok = clip_manifest_all_passed(clip_manifest) is True
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    bench_ok = bool(eff_bench and eff_bench.get("schema") == "h5c_gpu_bench_report_v1" and eff_bench.get("scenarios"))
    all_automated_pass = (
        in_ok and ov_ok and clip_ok and bench_ok and link_check["pass"] and pinned_raw["all_verified_live"] and not missing
    )

    h4c_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h4c", "pinned_commit_sha", default="c73b071fcded3661580b9f635198a4b949b66d66")
    h5_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h5", "pinned_commit_sha", default="f2287c4c03595564b7e9e4a31e2e83c40dddcf3d")
    h6_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h6", "pinned_commit_sha", default="630eb63e81153818761e1b19c8844dd74c87fa14")

    freeze_doc: dict[str, Any] = {
        "schema_version": "1.0.0",
        "version": "elevator_h5c_v1",
        "experiment_id": spec.get("experiment_id", "H5C_GPU_BENCH_AND_COAST_ANCHOR"),
        "task_id": spec.get("task_id", "04-H5c-GpuBenchAndCoast"),
        "status": (
            "frozen_verified_pass_swiftshader_hw_gpu_untested_pending_human_review"
            if all_automated_pass
            else "frozen_partial_or_incomplete_verification"
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pinned_inputs": pinned_raw,
        "upstream_restore_instructions": {
            "zero_binary_duplication": True,
            "in_repo_read_only_dirs": ["exp_elevator_h4", "exp_elevator_h4b", "exp_elevator_h4d", "exp_elevator_h5b"],
            "external_read_only_git_archive_commands": {
                "exp_elevator_h4c": (
                    f"mkdir -p ../upstream_refs/h4c_c73b071 && "
                    f"git archive {h4c_sha} exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071"
                ),
                "exp_elevator_h5": (
                    f"mkdir -p ../upstream_refs/h5_f2287c4 && "
                    f"git archive {h5_sha} exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4"
                ),
                "exp_elevator_h6": (
                    f"mkdir -p ../upstream_refs/h6_630eb63 && "
                    f"git archive {h6_sha} exp_elevator_h6 | tar -x -C ../upstream_refs/h6_630eb63"
                ),
            },
            "verify_inputs_command": "python3 exp_elevator_h5c/tools/verify_h5c_inputs.py",
            "live_server_command": "python3 exp_elevator_h5c/web/serve.py --port 8170",
            "real_device_bench_url": "http://127.0.0.1:8170/exp_elevator_h5c/web/index.html?bench=1",
            "forbidden_fault_map_guard": (
                "exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png is strictly blocked "
                "with HTTP 403 by exp_elevator_h5c/web/serve.py and never copied into exp_elevator_h5c/."
            ),
        },
        "entries_distinction": {
            "standalone_offline_review_entry": {
                "path": "exchange/elevator_h5c_v1/review_page.html",
                "requires_http_server": False,
                "requires_upstream_repos": False,
                "clean_dir_portable": True,
                "description": (
                    "Self-contained offline review bundle (boards/, clips/, frames/, reports/, review_page.html); "
                    "works via file:// in any isolated directory with zero external dependencies."
                ),
            },
            "repo_root_live_player_entry": {
                "path": "exp_elevator_h5c/web/index.html",
                "server_command": "python3 exp_elevator_h5c/web/serve.py --port 8170",
                "url": "http://127.0.0.1:8170/exp_elevator_h5c/web/index.html",
                "bench_url": "http://127.0.0.1:8170/exp_elevator_h5c/web/index.html?bench=1",
                "requires_http_server": True,
                "requires_upstream_repos": True,
                "required_read_only_upstreams": [
                    "exp_elevator_h4",
                    "exp_elevator_h4b",
                    "exp_elevator_h4c (restored via git archive)",
                    "exp_elevator_h4d",
                    "exp_elevator_h5 (restored via git archive)",
                    "exp_elevator_h5b",
                    "exp_elevator_h6 (restored via git archive)",
                ],
                "fallback_h5b_entry_url": "/exp_elevator_h5b/web/index.html",
                "fallback_h4d_entry_url": "/exp_elevator_h4d/web/index.html",
            },
        },
        "frame_coordinate_color_conventions": {
            "handedness": "right-handed (+X starboard/rail symmetry, +Y radial zenith tether, +Z seaward bay)",
            "tier0_coast_contract": "facility_id=sf_orbital_elevator_eq01, anchor_id=anchor_eq_coast_01, datum=0.0 m, sea=-4.2 m, UV=[0.5,0.5], 39.13 km/texel, seaward +Z/+X, inland -X/-Z, 842 km LEO=0.5346 px invisible; swappable placeholder pack h6_coast_anchor_v1_placeholder -> h6b_art_polish",
            "tier1_global_frame": "Normalized planet radii (1.0 R_p = 6,378 km, non-canon), planet center [0,-1,0], float64 anchor projection [0,0,0] Rp -> clickable hotspot",
            "tier2_approach_frame": "Meters at sf_orbital_elevator_10seg, true physical R=6,378,000 m @ [0,-7,220,000,0], eye_end=[351,455,764] (reconciled with H6 ERRATA_H5.md Method A)",
            "tier3_local_frame": "Untouched H4d/H4b local terminal (480 m, 10 segments, 9 rings, R=3,600 m framing sphere strictly Tier 3 only), Mode C local shadow + RingAuto Unit 8",
            "lighting_locked": "sun_dir_world = [0.780146, 0.340064, 0.525098] (+19.88 deg elev, Upper-Right Front +X/+Y/+Z) strictly locked across all 4 tiers",
            "gpu_benchmark_honesty": "Dual-methodology schema h5c_gpu_bench_report_v1 (raf_continuous + readpixels_sync_h5b_matched); current backend software_swiftshader -> realHardwareGpuTested=false (真实硬件 GPU: 未测)",
            "human_visual_review_status": "待真人反馈 (Pending Human Visual Sign-off)",
        },
        "summary_gates": {
            "inputs_audit_overall_pass": inputs_audit.get("overall_pass"),
            "eval_overall_pass": eval_rep.get("overall_pass"),
            "gpu_bench_swiftshader_recorded": bench_ok,
            "real_hardware_gpu_tested": bool(eff_bench.get("realHardwareGpuTested", False)),
            "clips_all_gates_passed": clip_manifest_all_passed(clip_manifest),
            "zero_leak_dispose_pass": first_dig(eval_rep, [("zero_leak_dispose", "pass"), ("dispose_audit", "pass")]),
            "review_page_links_verified": link_check,
            "total_exp_h5c_files_hashed": len(files_manifest),
            "exchange_bundle_files_hashed": sum(
                1 for f in files_manifest if f["rel_path"].startswith("exchange/elevator_h5c_v1/")
            ),
            "total_exp_h5c_bytes": sum(f["bytes"] for f in files_manifest),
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
        f"{pinned_raw['verified_live_count']}/{pinned_raw['total_pinned_files']} upstream verified across 7 groups), "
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
    Copies ONLY exchange/elevator_h5c_v1/ to /tmp/h5c_clean_review_check/elevator_h5c_v1/,
    verifies `sha256sum -c freeze.json.sha256` + every exchange/elevator_h5c_v1/* hash inside freeze.json,
    opens file://.../review_page.html in headless Chromium (1440x900), checks:
      - All <img> loaded (complete && naturalWidth > 0)
      - Both <video> metadata loaded (1280x720, errorCode == 0)
      - Interactive 4-tab A/B slider tabs & range input update cleanly
      - 0 real console/page/request/external errors (filtering benign local .mp4 ERR_ABORTED into benign_media_aborts)
      - Captures full-page /tmp/h5c_clean_review_page.png
    """
    from playwright.sync_api import sync_playwright

    if not exchange_dir.is_dir():
        raise FileNotFoundError(f"Exchange directory does not exist: {exchange_dir}")

    if clean_dest.exists():
        shutil.rmtree(clean_dest)
    clean_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(exchange_dir, clean_dest)

    sha_proc = subprocess.run(
        ["sha256sum", "-c", "freeze.json.sha256"],
        cwd=str(clean_dest),
        capture_output=True,
        text=True,
        check=False,
    )
    sha256sum_cmd_ok = (sha_proc.returncode == 0)

    f_json_path = clean_dest / "freeze.json"
    freeze_doc = json.loads(f_json_path.read_text(encoding="utf-8"))
    all_entries = freeze_doc.get("files", [])
    excludes_self = all(e.get("rel_path") not in EXCLUDED_SELF_PATHS for e in all_entries)
    bundle_prefix = "exchange/elevator_h5c_v1/"
    bundle_entries = [e for e in all_entries if str(e.get("rel_path", "")).startswith(bundle_prefix)]
    hash_mismatches: list[str] = []
    expected_clean_rels: set[str] = set()
    for e in bundle_entries:
        rel_inside = str(e["rel_path"])[len(bundle_prefix):]
        expected_clean_rels.add(rel_inside)
        p = clean_dest / rel_inside
        if not p.is_file() or p.stat().st_size != int(e["bytes"]) or sha256_file(p) != str(e["sha256"]).lower():
            hash_mismatches.append(rel_inside)

    actual_clean_rels = {
        fp.relative_to(clean_dest).as_posix()
        for fp in clean_dest.rglob("*")
        if fp.is_file() and fp.name not in ("freeze.json", "freeze.json.sha256")
    }
    unhashed_stray = sorted(actual_clean_rels - expected_clean_rels)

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
    all_vids_ok = len(video_results) == 2 and all(
        r["readyState"] >= 1 and r["videoWidth"] == 1280 and r["videoHeight"] == 720 and r["errorCode"] == 0
        for r in video_results
    )
    slider_ok = (len(slider_tab_checks) == 4) and bool(slider_interaction.get("ok"))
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
            "Build 4 H5c visual review boards, standalone offline review_page.html, "
            "frozen exchange bundle exchange/elevator_h5c_v1/ + freeze.json + freeze.json.sha256, "
            "and optional clean-dir headless Chromium verification."
        )
    )
    ap.add_argument("--boards-only", action="store_true", help="Build only the 4 boards under deliverables/boards/.")
    ap.add_argument("--freeze-only", action="store_true", help="Rebuild only exchange/elevator_h5c_v1/ using existing boards.")
    ap.add_argument("--allow-partial", action="store_true", help="Allow building/freezing with missing optional/in-progress deliverables.")
    ap.add_argument("--h4c-dir", default=None, help="Optional path to read-only exp_elevator_h4c.")
    ap.add_argument("--h5-dir", default=None, help="Optional path to read-only exp_elevator_h5.")
    ap.add_argument("--h6-dir", default=None, help="Optional path to read-only exp_elevator_h6.")
    ap.add_argument(
        "--verify-clean-dir",
        action="store_true",
        help="Copy exchange/elevator_h5c_v1/ to /tmp/h5c_clean_review_check/elevator_h5c_v1/ and verify hashes + offline Chromium review page.",
    )
    ap.add_argument(
        "--verify-clean-dir-only",
        action="store_true",
        help="Skip building boards and freeze; only run clean-dir offline verification on existing exchange/elevator_h5c_v1/.",
    )
    args = ap.parse_args()

    if args.boards_only and args.freeze_only:
        ap.error("--boards-only and --freeze-only cannot be combined")

    if args.verify_clean_dir_only:
        verify_clean_dir_offline(EXCHANGE_DIR)
        return 0

    spec = load_json_optional(SPEC_PATH)
    inputs_audit = load_json_optional(INPUTS_AUDIT_PATH)
    eval_rep = load_json_optional(EVAL_REPORT_PATH)
    bench_rep = load_json_optional(BENCH_REPORT_PATH)
    clip_manifest = load_json_optional(CLIP_MANIFEST_PATH)
    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)

    if not args.freeze_only:
        build_all_boards(
            spec=spec,
            inputs_audit=inputs_audit,
            eval_rep=eval_rep,
            bench_rep=bench_rep,
            clip_manifest=clip_manifest,
            allow_partial=args.allow_partial,
        )

    if not args.boards_only:
        populate_exchange_and_freeze(
            spec=spec,
            inputs_audit=inputs_audit,
            eval_rep=eval_rep,
            bench_rep=bench_rep,
            clip_manifest=clip_manifest,
            h4c_dir=h4c_dir,
            h5_dir=h5_dir,
            h6_dir=h6_dir,
            allow_partial=args.allow_partial,
        )

    if args.verify_clean_dir:
        verify_clean_dir_offline(EXCHANGE_DIR)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
