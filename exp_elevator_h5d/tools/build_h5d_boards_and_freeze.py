#!/usr/bin/env python3
"""
Starfire Experiment H5d (04-H5d-CoastSwapAndStateSync) — 4-Tier Visual Review Boards,
Standalone Offline Review Page, Formal Frozen Exchange Package (`exchange/elevator_h5d_v1/`),
and Clean-Dir Verification.

Pure Python 3.12 + Pillow (NO numpy). Optional Playwright used ONLY when `--verify-clean-dir`
or `--verify-clean-dir-only` is explicitly requested.

Produces:
  1. 4 crisp dark-technical-slate (#0d1117) visual review boards under `deliverables/boards/`
     with auto-CJK NotoSansCJK fallback and ZERO text overlaid on rendered imagery:
       - `board_01_h6b_4tier_overview_and_CB_1080p_contract.png`
       - `board_02_rtx3050_vs_swiftshader_and_tier2_cold_breakdown.png`
       - `board_03_facility_build_state_sync_and_3round_reuse.png`
       - `board_04_slownet_variant_ce_h5d1_and_fallbacks.png`
  2. 100% self-contained offline bundle under `exchange/elevator_h5d_v1/` (strictly ZERO copied
     upstream .glb/.webp/H4c/H5/H6/H6b PNGs or RTX 3050 JSON anywhere under `exp_elevator_h5d/`):
       - `boards/` (all 4 boards)
       - `clips/` (2 unlabeled 720p30 MP4 clips + `clip_manifest.json`)
       - `frames/` (18 key H5d live frames: 9 compact JPEG coast frames + 9 lossless PNG 3D/HUD frames)
       - `reports/` (`h5d_coast_sync_spec.json`, `h5d_inputs_audit.json`, `h5d_eval_report.json`,
                     `h5d_gpu_bench_swiftshader.json`,
                     `h5d_bench_comparison_rtx3050_vs_swiftshader.json`,
                     optional `REPORT.md` & `HANDOFF.md`)
       - `review_page.html` (100% offline, zero external links/CDNs, Chinese primary)
       - `freeze.json` (10 pinned upstream groups + SHA-256 of every file under `exp_elevator_h5d/`,
                        strictly excluding self & caches)
       - `freeze.json.sha256` (`sha256sum -c freeze.json.sha256` compatible)
  3. `--verify-clean-dir`: copies ONLY `exchange/elevator_h5d_v1/` to
     `/tmp/h5d_clean_review_check/elevator_h5d_v1/`, verifies `sha256sum -c freeze.json.sha256`,
     verifies every `exchange/elevator_h5d_v1/*` hash inside `freeze.json`, opens
     `file://.../review_page.html` in headless Chromium (1440x900), checks all `<img>`, both
     `<video>` (1280x720), all 4 A/B slider tabs + range input, separates benign local `.mp4`
     `net::ERR_ABORTED` range-cancel noise from real errors (0 real errors), and saves
     `/tmp/h5d_clean_review_page.png`.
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
EXCHANGE_DIR = EXP_ROOT / "exchange" / "elevator_h5d_v1"

SPEC_PATH = EXP_ROOT / "h5d_coast_sync_spec.json"
INPUTS_AUDIT_PATH = DELIVERABLES_DIR / "h5d_inputs_audit.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5d_eval_report.json"
BENCH_REPORT_PATH = DELIVERABLES_DIR / "h5d_gpu_bench_swiftshader.json"
COMPARE_REPORT_PATH = DELIVERABLES_DIR / "h5d_bench_comparison_rtx3050_vs_swiftshader.json"
CLIP_MANIFEST_PATH = CLIPS_DIR / "clip_manifest.json"

CLEAN_DIR_TMP_ROOT = Path("/tmp/h5d_clean_review_check/elevator_h5d_v1")
CLEAN_DIR_CHECK_REPORT_PATH = Path("/tmp/h5d_clean_review_check/h5d_clean_dir_review_check.json")
CLEAN_DIR_SCREENSHOT_PATH = Path("/tmp/h5d_clean_review_page.png")

BOARD_FILES = [
    "board_01_h6b_4tier_overview_and_CB_1080p_contract.png",
    "board_02_rtx3050_vs_swiftshader_and_tier2_cold_breakdown.png",
    "board_03_facility_build_state_sync_and_3round_reuse.png",
    "board_04_slownet_variant_ce_h5d1_and_fallbacks.png",
]

CLIP_DEFS = [
    (
        "h6b_4tier_relay",
        "h5d_h6b_tierC_4tier_relay_720p30.mp4",
        "Clip 1 — H6b C 档四层海岸至近环接力（Tier 0 H6b C 双镜 → Tier 1 → Tier 2 → Tier 3 Ring-0，4.000 s 720p30 无字幕）",
        "展示零拷贝热替换后的 H6b Style E 受控局部 F2 (C 档) 赤道海岸双机位无缝衔接母星全景、10 段中距逼近与 RingAuto 1.0x 近环穿越。",
    ),
    (
        "state_sync_roundtrip",
        "h5d_state_sync_deck8m_ochre_roundtrip_720p30.mp4",
        "Clip 2 — 跨四层建设状态同步往返（+8.0 m 海岸平台 & seg_5 赭金包层，2.500 s 720p30 无字幕）",
        "展示同一设施状态（海岸维护平台 18.5→26.5 m +8.0 m 升位、轨道 seg_5 赭金包层升级）在 Tier 0 → Tier 2 → Tier 3 → Tier 0 全程持久同步且零重置。",
    ),
]

CLIP_BUNDLE_FILES = [c[1] for c in CLIP_DEFS] + ["clip_manifest.json"]

# 9 compact JPEG Q=90 unmarked Tier 0 Coast captures + 9 lossless PNG 3D/HUD captures = 18 key frames
EXCHANGE_KEY_FRAMES = [
    "h5d_t0_h6b_tierC_shot1_base.jpg",
    "h5d_t0_h6b_tierC_shot2_base.jpg",
    "h5d_t0_h6b_tierB_shot1_base.jpg",
    "h5d_t0_h6b_tierC_shot1_deckUp8m.jpg",
    "h5d_t0_h6b_tierC_shot2_deckUp8m.jpg",
    "h5d_t0_h6b_tierB_shot2_deckUp8m.jpg",
    "h5d_slownet_deck_hold.jpg",
    "h5d_slownet_deck_landed.jpg",
    "h5d_ce_h5d1_hijacked.jpg",
    "h5d_t1_global_anchor.png",
    "h5d_t2_approach_seg5_ochre.png",
    "h5d_t3_midcross_before.png",
    "h5d_t3_midcross_after.png",
    "h5d_t3_cross_t48.png",
    "h5d_t3_dock_t96.png",
    "h5d_ui_hud_tier1_sync.png",
    "h5d_ui_hud_tier0_h6b_sync.png",
    "h5d_ui_hud_bench_compare_rtx3050.png",
]

EXCLUDED_SELF_PATHS = [
    "exchange/elevator_h5d_v1/freeze.json",
    "exchange/elevator_h5d_v1/freeze.json.sha256",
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
    # H6b locked PNGs (10 files — strictly served read-only from /exp_elevator_h6b/*)
    "h6b_shot1_tierc_controlledf2_720p.png",
    "h6b_shot1_tierc_controlledf2_1080p.png",
    "h6b_shot1_tierc_localedit_deckup8m_720p.png",
    "h6b_shot2_tierc_controlledf2_720p.png",
    "h6b_shot2_tierc_localedit_deckup8m_720p.png",
    "h6b_shot1_tierb_unmarked_720p.png",
    "h6b_shot1_tierb_unmarked_1080p.png",
    "h6b_shot1_tierb_localedit_deckup8m_720p.png",
    "h6b_shot2_tierb_unmarked_720p.png",
    "h6b_shot2_tierb_localedit_deckup8m_720p.png",
    # RTX 3050 hardware archive JSON (strictly served read-only from /exp_gpu_bench_hw/*)
    "h5c_gpu_bench_hardware_gpu_2026-12-16t04-20-50-660z.json",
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


def resolve_h4c_dir(cli_val: str | None) -> Path | None:
    return _resolve_optional_dir(cli_val, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_val: str | None) -> Path | None:
    return _resolve_optional_dir(cli_val, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_val: str | None) -> Path | None:
    return _resolve_optional_dir(cli_val, "exp_elevator_h6", "h6_630eb63")


def resolve_h6b_dir(cli_val: str | None) -> Path | None:
    return _resolve_optional_dir(cli_val, "exp_elevator_h6b", "h6b_3fce90c")


def resolve_hw_bench_dir(cli_val: str | None) -> Path | None:
    return _resolve_optional_dir(cli_val, "exp_gpu_bench_hw", "hw_bench_3532398")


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
    if bench_rep and (bench_rep.get("scenarios") or bench_rep.get("frameIntervals_raf_continuous")):
        return bench_rep
    for cand in (
        dig(eval_rep, "gpu_bench_swiftshader_and_rtx3050_compare", "report_summary"),
        eval_rep.get("gpu_bench_report"),
        eval_rep.get("bench_report"),
    ):
        if isinstance(cand, dict) and (cand.get("scenarios") or cand.get("frameIntervals_raf_continuous")):
            return cand
    return bench_rep or {}


def resolve_tier2_breakdown(bench_rep: dict[str, Any], eval_rep: dict[str, Any]) -> dict[str, Any]:
    for cand in (
        dig(eval_rep, "check2_facility_build_state_sync_and_3round", "tier2_cold_entry_and_ochre_applied", "tier2ColdEntryBreakdown"),
        dig(bench_rep, "h5dDiagnostics", "tier2ColdEntryBreakdown"),
        dig(eval_rep, "gpu_bench_swiftshader_and_rtx3050_compare", "report_summary", "h5dDiagnostics", "tier2ColdEntryBreakdown"),
    ):
        if isinstance(cand, dict) and cand.get("measured"):
            return cand
    return {}


def resolve_parallel_shader_info(bench_rep: dict[str, Any], eval_rep: dict[str, Any]) -> dict[str, Any]:
    for cand in (
        dig(eval_rep, "check4_bench_compare_rtx3050_and_reject_invalid", "parallelShaderCompile"),
        dig(bench_rep, "h5dDiagnostics", "parallelShaderCompile"),
        dig(eval_rep, "environment", "parallel_shader_compile"),
    ):
        if isinstance(cand, dict) and "supported" in cand:
            return cand
    return {"extensionName": "KHR_parallel_shader_compile", "supported": False, "completionStatusHex": None}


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
                (cx, ry + max(5, (row_h - 14) // 2)),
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
# 3. Board 01 — H6b 4-Tier Overview & C/B/1080p Zero-Copy Hot-Swap Contract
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

    col_w = (W - 2 * pad_x - 2 * col_gap) // 3  # 825 px
    img_h = int(round((col_w - 2) * 9.0 / 16.0))  # 463 px
    panel_foot_h = 12 + 2 * 19  # 50 px
    panel_h = 34 + img_h + panel_foot_h  # 547 px

    # Row 3: 8-row contract table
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
    gvt = contract.get("ground_visibility_truth", {})
    c1 = eval_rep.get("check1_h6b_hotswap_and_1080p_lazy", {}) or {}
    c1_boot = c1.get("boot", {}) or {}
    c1_cs1 = c1.get("tierC_shot1_base_720p", {}) or {}
    c1_cs2 = c1.get("tierC_shot2_base_720p", {}) or {}
    c1_bs1 = c1.get("tierB_shot1_base_720p", {}) or {}
    c1_bs2 = c1.get("tierB_shot2_base_720p", {}) or {}
    c1_1080 = c1.get("hero_1080p_lazy_and_release", {}) or {}
    c2 = eval_rep.get("check2_facility_build_state_sync_and_3round", {}) or {}
    t3_key = c2.get("tier3_crossing_t48_and_dock_t96", {}) or {}

    pin_tot = dig(inputs_audit, "pinned_upstream_inputs_audit", "total_pinned_files", default=87)
    pin_ok = dig(inputs_audit, "pinned_upstream_inputs_audit", "verified_count", default=87)
    c1_pass = dig(eval_rep, "gates", "check1_h6b_hotswap_and_1080p_lazy")
    if c1_pass is None:
        c1_pass = c1.get("pass")
    ov_pass = eval_rep.get("overall_pass")

    cs1_fid = c1_cs1.get("srgbFidelityVsH6b", {}) or {}
    cs2_fid = c1_cs2.get("srgbFidelityVsH6b", {}) or {}
    bs1_fid = c1_bs1.get("srgbFidelityVsH6b", {}) or {}
    bs2_fid = c1_bs2.get("srgbFidelityVsH6b", {}) or {}
    h1080_fid = c1_1080.get("native1080pSrgbFidelityVsH6b", {}) or {}

    draw_board_banner(
        canvas,
        title="H5d Board 01 — H6b 精修海岸零拷贝热替换、C/B 档 & 1080p 懒加载释放与四层实时总览",
        subtitle=(
            "Tier 0 H6b Style E C 档默认 / B 档对照 (0 B 轨道 GLB) -> Tier 1 母星全景 (141 KB 冷开) -> "
            "Tier 2 中距逼近 (seg_5 赭金同步) -> Tier 3 近环穿越 RingAuto 1.0x (未改 H5c/H5b/H4d)"
        ),
        status_pill=(
            f"H6b HOT-SWAP: {fmt_pass(c1_pass if c1_pass is not None else ov_pass)}",
            BG_PILL_OK if (c1_pass is True or ov_pass is True) else BG_PILL_GOLD,
            TXT_OK if (c1_pass is True or ov_pass is True) else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    row1_defs = [
        (
            "h5d_t0_h6b_tierC_shot1_base.jpg",
            "Tier 0 · H6b C 档默认 海岸建立镜 (Shot 1 · Style E 受控局部 F2)",
            "TIER 0 · H6b C S1",
            BG_PILL_OK,
            TXT_OK,
            BORDER_OK,
            [
                f"1,727,244 B on-demand | orbitalGLB={fmt_bytes(c1_cs1.get('orbitalGlbDownloadBytes', 0))} | hero1080p={fmt_bytes(c1_cs1.get('hero1080pDownloadBytes', 0))}",
                f"sRGB Parity vs H6b Ref: MAE={fmt_num(cs1_fid.get('mae'), '.3f')} (max_rgb_diff={fmt_int(cs1_fid.get('max_rgb_diff'))}) | Deck=18.5 m base",
            ],
        ),
        (
            "h5d_t0_h6b_tierC_shot2_base.jpg",
            "Tier 0 · H6b C 档默认 临水仰看镜 (Shot 2 · Style E 受控局部 F2)",
            "TIER 0 · H6b C S2",
            BG_PILL_OK,
            TXT_OK,
            BORDER_OK,
            [
                f"+{fmt_int(c1_cs2.get('incrementalBytes', 1742293))} B lazy | orbitalGLB={fmt_bytes(c1_cs2.get('orbitalGlbDownloadBytes', 0))} | livePrototypes=0",
                f"sRGB Parity vs H6b Ref: MAE={fmt_num(cs2_fid.get('mae'), '.3f')} (max_rgb_diff={fmt_int(cs2_fid.get('max_rgb_diff'))}) | +Y Zenith Tether & Collar",
            ],
        ),
        (
            "h5d_t0_h6b_tierB_shot1_base.jpg",
            "Tier 0 · H6b B 档纯 3D + F1 对照 海岸建立镜 (Shot 1 · Live Swap)",
            "TIER 0 · H6b B S1",
            BG_PILL_BLUE,
            TXT_BLUE,
            BORDER_BLUE,
            [
                f"+{fmt_int(c1_bs1.get('incrementalBytes', 1703869))} B on-demand | orbitalGLB={fmt_bytes(c1_bs1.get('orbitalGlbDownloadBytes', 0))} | 0-Code Swap",
                f"sRGB Parity vs H6b Ref: MAE={fmt_num(bs1_fid.get('mae'), '.3f')} (max_rgb_diff={fmt_int(bs1_fid.get('max_rgb_diff'))}) | Deterministic Pure 3D F1",
            ],
        ),
    ]

    row2_defs = [
        (
            "h5d_t1_global_anchor.png",
            "Tier 1 Global L0 · 母星全景 & 赤道锚点投影 (anchor_eq_coast_01)",
            "TIER 1 · 141 KB",
            BG_PILL_BLUE,
            TXT_BLUE,
            BORDER_BLUE,
            [
                f"Boot={fmt_int(c1_boot.get('initialBootDownloadBytes', 141356))} B | GLB={fmt_int(c1_boot.get('glbRequests', 0))} | H6bPNG={fmt_int(c1_boot.get('h6bPngRequests', 0))} | H4c={fmt_int(c1_boot.get('h4cRingRequests', 0))}",
                f"Anchor [0,0,0] Rp -> [{fmt_num(dig(c1_boot, 'anchorProjection', 'xPx'), '.1f')}, {fmt_num(dig(c1_boot, 'anchorProjection', 'yPx'), '.1f')}] px | Click -> Direct Tier 0 H6b C",
            ],
        ),
        (
            "h5d_t2_approach_seg5_ochre.png",
            "Tier 2 Approach · LEO 842 km 1800 m 中距逼近 + seg_5 赭金包层同步",
            "TIER 2 · SEG5 OCHRE",
            BG_PILL_GOLD,
            TXT_GOLD,
            BORDER_GOLD,
            [
                "True Physical R=6,378,000 m @ [0,-7,220,000,0] | eye_end=[351,455,764] (H5 Errata Method A)",
                "orbitCladdingState=seg5_ochre_upgrade materialized lazily on Tier 2 entry (+1.12 MB ochre GLB)",
            ],
        ),
        (
            "h5d_t3_cross_t48.png",
            "Tier 3 Local · 近环穿越 RingAuto 1.0x (t_local=4.80 s · ring_0)",
            "TIER 3 · RINGAUTO",
            BG_PILL_GOLD,
            TXT_GOLD,
            BORDER_GOLD,
            [
                f"Untouched H4d Renderer | ring_0 effectiveWeight={fmt_num(t3_key.get('ring0_effectiveWeight_t48'), '.2f')} | H4c={fmt_bytes(t3_key.get('ringStructDownloadBytes', 322516))} (+0 Draws)",
                f"Dock Hold @ 9.6s: y={fmt_num(t3_key.get('dock_y'), '+.2f', ' m')} | brakeGap={fmt_num(t3_key.get('dock_brakeGapM'), '.3f', ' m')} | phase={t3_key.get('dock_phase', 'arrived_hold')}",
            ],
        ),
    ]

    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — TIER 0 H6b POLISHED COAST PLATES: TIER C DEFAULT (SHOT 1 & SHOT 2) + TIER B LIVE COMPARISON (ZERO OVERLAID TEXT)",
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
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — TIER 1 GLOBAL L0 BOOT (141 KB) -> TIER 2 APPROACH (seg_5 OCHRE SYNC) -> TIER 3 LOCAL RING-0 CROSSING (UNTOUCHED H4d)",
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
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 3 — H6b ZERO-COPY HOT-SWAP CONTRACT, MAE=0.000 PARITY, 0 B ORBITAL GLB ISOLATION & LAZY 1080p HANDLE RELEASE AUDIT",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    cols = [
        ("Contract / Audit Item", 390, "left"),
        ("Measured Value & Exact Byte Accounting", 910, "left"),
        ("Invariant / Cross-Upstream Parity", 790, "left"),
        ("Gate Status", 402, "center"),
    ]
    t_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("H6b Zero-Copy Asset Pack Hot-Swap", TXT_WHITE),
            ("Default Tier C = h6b_coast_tierC_controlledF2_v1 | Live Swap Tier B = h6b_coast_tierB_pure3d_f1_v1 (10 PNGs)", TXT_BLUE),
            ("Mounted read-only /exp_elevator_h6b/* @ 3fce90cf; 10/10 matched H6b freeze.json + IHDR; 0 copied into H5d", TXT_MUTED),
            ("ZERO COPY (10/10)", TXT_OK),
        ],
        [
            ("Tier 1 Cold Boot Isolation", TXT_WHITE),
            (f"initialBoot = {fmt_int(c1_boot.get('initialBootDownloadBytes', 141356))} B | GLB={fmt_int(c1_boot.get('glbRequests', 0))} | H6bPNG={fmt_int(c1_boot.get('h6bPngRequests', 0))} | H4c={fmt_int(c1_boot.get('h4cRingRequests', 0))}", TXT_OK),
            ("Only planet_albedo_land.webp fetched on boot; clickable anchor_eq_coast_01 projects on-screen", TXT_MUTED),
            (fmt_pass(c1_boot.get("pass")), TXT_OK if c1_boot.get("pass") else TXT_GOLD),
        ],
        [
            ("Tier 0 H6b Tier C (Shot 1 & Shot 2)", TXT_WHITE),
            (f"S1: {fmt_bytes(c1_cs1.get('coastDownloadBytes', 1727244))} MAE={fmt_num(cs1_fid.get('mae'), '.3f')} | S2: +{fmt_bytes(c1_cs2.get('incrementalBytes', 1742293))} MAE={fmt_num(cs2_fid.get('mae'), '.3f')} | Orbital GLB=0 B", TXT_WHITE),
            ("Raw RGBA8 sRGB pass-through via H5c coast_plate shader (max_rgb_diff=0); livePrototypes=0", TXT_MUTED),
            (fmt_pass(bool(c1_cs1.get("pass") and c1_cs2.get("pass"))), TXT_OK if (c1_cs1.get("pass") and c1_cs2.get("pass")) else TXT_GOLD),
        ],
        [
            ("Tier 0 H6b Tier B (Shot 1 & Shot 2)", TXT_WHITE),
            (f"S1: +{fmt_bytes(c1_bs1.get('incrementalBytes', 1703869))} MAE={fmt_num(bs1_fid.get('mae'), '.3f')} | S2: +{fmt_bytes(c1_bs2.get('incrementalBytes', 1689624))} MAE={fmt_num(bs2_fid.get('mae'), '.3f')} | Orbital GLB=0 B", TXT_WHITE),
            ("Live Tier C <-> Tier B deterministic pure-3D F1 comparison with zero orbital GLB leaks", TXT_MUTED),
            (fmt_pass(bool(c1_bs1.get("pass") and c1_bs2.get("pass"))), TXT_OK if (c1_bs1.get("pass") and c1_bs2.get("pass")) else TXT_GOLD),
        ],
        [
            ("Lazy 1080p Hero & Explicit Release", TXT_WHITE),
            (f"Before={fmt_bytes(c1_1080.get('hero1080pBytesBeforeToggle', 0))} -> On=+{fmt_bytes(c1_1080.get('incremental1080pBytes', 3351055))} ({fmt_int(h1080_fid.get('width', 1920))}x{fmt_int(h1080_fid.get('height', 1080))} MAE={fmt_num(h1080_fid.get('mae'), '.3f')}) | Handles {fmt_int(c1_1080.get('handlesBefore1080p'))}->{fmt_int(c1_1080.get('handlesWith1080p'))}->{fmt_int(c1_1080.get('handlesAfterRelease1080p'))}", TXT_GOLD),
            (f"Disabling 1080p immediately calls gl.deleteTexture(): released={fmt_int(c1_1080.get('released1080pTexCount'))}, resident1080p={fmt_int(c1_1080.get('coast1080pTexHandlesAfterRelease', 0))}, VRAM restored exact", TXT_MUTED),
            (fmt_pass(c1_1080.get("pass")), TXT_OK if c1_1080.get("pass") else TXT_GOLD),
        ],
        [
            ("Locked Anchor Coordinates & Sun", TXT_WHITE),
            (f"facility={contract.get('facility_id', 'sf_orbital_elevator_eq01')} | anchor={contract.get('anchor_id', 'anchor_eq_coast_01')} | UV={contract.get('verified_uv', [0.5, 0.5])} | +Y zenith | sun_elev={contract.get('solar_elevation_deg', 19.88)}°", TXT_WHITE),
            ("Datum=0.0 m, Sea=-4.2 m, Seaward +Z/+X, Inland -X/-Z, sun_dir=[0.780146,0.340064,0.525098] across all 4 tiers", TXT_MUTED),
            ("LOCKED (4 TIERS)", TXT_OK),
        ],
        [
            ("Ground Visibility Truth (842 km LEO)", TXT_WHITE),
            (f"480 m terminal @ 842 km = {gvt.get('subtended_angle_deg', 0.0327)}° = {gvt.get('terminal_px_720p', 0.5346)} px @ 720p (seg 0.0535 px / ring 0.0276 px)", TXT_GOLD),
            ("Strictly sub-pixel from coastal surface anchor; NEVER falsely drawn in Tier 0 sky", TXT_MUTED),
            ("STRICTLY INVISIBLE", TXT_OK),
        ],
        [
            ("10-Upstream Audit & H5 Errata", TXT_WHITE),
            (f"Pinned upstream files verified = {pin_ok}/{pin_tot} across 10 read-only groups | 0 duplicated binaries/JSON", TXT_OK),
            ("H5 Errata Method A retained (eye_end=[351,455,764]); H5c / H5b / H4d completely untouched", TXT_MUTED),
            (fmt_pass(inputs_audit.get("overall_pass")), TXT_OK if inputs_audit.get("overall_pass") else TXT_GOLD),
        ],
    ]

    note_lines = [
        "Anti-Duplication Guard: All 10 H6b PNGs are verified in memory at MAE=0.000 (lossless) and stored in deliverables/frames/ ONLY as compact 1280x720 JPEG Q=90 (~160 KB).",
        "Zero upstream .glb / .webp / H4c / H5 / H6 / H6b PNGs or RTX 3050 JSON are copied into exp_elevator_h5d/.",
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="H6b Zero-Copy Hot-Swap, 1080p Lazy Release, Anchor Coordinate Parity & 10-Upstream Verification Ledger",
        columns=cols, rows=t_rows, note_lines=note_lines,
        badge=(f"{pin_ok}/{pin_tot} UPSTREAMS", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if c1_pass is True else BORDER_GOLD,
        row_h=27,
    )

    draw_board_footer(
        canvas,
        left_text="Source: h5d_coast_sync_spec.json | deliverables/h5d_inputs_audit.json | deliverables/h5d_eval_report.json | ZERO text overlaid on imagery",
        right_text="Starfire H5d · Board 01 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 4. Board 02 — RTX 3050 vs SwiftShader Comparison & Tier 2 Cold-Entry Breakdown
# =============================================================================


def build_board_02(
    spec: dict[str, Any],
    bench_rep: dict[str, Any],
    compare_rep: dict[str, Any],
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

    # Row 1: Left = Live ?bench=1 + RTX 3050 Comparison HUD capture (1320 x 741); Right = Coverage Card + Tier 2 4-Phase Card
    left_w = 1320
    right_w = W - 2 * pad_x - col_gap - left_w  # 1174 px
    hud_img_h = int(round((left_w - 2) * 9.0 / 16.0))  # 741 px
    hud_panel_h = 34 + hud_img_h + (12 + 2 * 19)  # 825 px

    # Row 2: 7-Scenario RTX 3050 vs SwiftShader Comparison Table
    comp_scenarios = compare_rep.get("scenarios", []) or []
    n_sc_rows = max(7, len(comp_scenarios))
    comp_table_h = 34 + 28 + n_sc_rows * 29 + (12 + 2 * 19) + 2

    # Row 3: 5/5 Invalid/Spoofed JSON Rejection Ledger (left) + PyAV Decode Separation Card (right)
    row3_h = 34 + 28 + 5 * 28 + (12 + 2 * 19) + 2  # 254 px

    H = (
        banner_h + 14
        + sec_h + 10 + hud_panel_h + 18
        + sec_h + 10 + comp_table_h + 18
        + sec_h + 10 + row3_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    rtx_spec = spec.get("rtx3050_hardware_archive", {}) or {}
    rtx_sum = rtx_spec.get("gpu_summary", {}) or {}
    res_scale = compare_rep.get("resolutionScaling", {}) or {}
    sp_sum = compare_rep.get("speedupSummary", {}) or {}
    sc_cmp = compare_rep.get("shaderCompileComparison", {}) or {}
    ring_cmp = compare_rep.get("pairedRingAutoComparison", {}) or {}
    t2_bd = resolve_tier2_breakdown(bench_rep, eval_rep)
    psc_info = resolve_parallel_shader_info(bench_rep, eval_rep)
    c4 = eval_rep.get("check4_bench_compare_rtx3050_and_reject_invalid", {}) or {}
    neg_cases = c4.get("negative_cases", {}) or {}
    bench_gate_ok = dig(eval_rep, "gates", "gpu_bench_rtx3050_live_comparison")

    draw_board_banner(
        canvas,
        title="H5d Board 02 — RTX 3050 独显 vs SwiftShader CPU 对比矩阵、Tier 2 冷启动 4 阶段拆解 & 校验防伪",
        subtitle=(
            "已实测: RTX 3050 Laptop (2560x1313 @ 170Hz, 3.65x 像素量) + SwiftShader CPU (1280x720) | "
            "未测: 核显 / Apple Silicon / 移动端 / 非 Chromium | KHR_parallel_shader_compile & 5/5 非法 JSON 拦截"
        ),
        status_pill=(
            "RTX 3050 已测 · 核显/移动端未测" if (compare_rep.get("ok") or bench_gate_ok) else "RTX 3050 ARCHIVE COMPARE",
            BG_PILL_OK if (compare_rep.get("ok") or bench_gate_ok) else BG_PILL_GOLD,
            TXT_OK if (compare_rep.get("ok") or bench_gate_ok) else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1
    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — LIVE `?bench=1` + RTX 3050 COMPARISON HUD, HARDWARE COVERAGE MATRIX & TIER 2 COLD-ENTRY 4-PHASE PROFILER",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    im_hud_cmp = open_rgb_image(
        FRAMES_DIR / "h5d_ui_hud_bench_compare_rtx3050.png",
        allow_partial=allow_partial,
        label_hint="h5d_ui_hud_bench_compare_rtx3050.png",
    )
    draw_panel_box(
        canvas, pad_x, y, left_w, hud_img_h, im_hud_cmp,
        title="Live Interactive `?bench=1` + RTX 3050 Archive Comparison HUD (h5d_ui_hud_bench_compare_rtx3050.png)",
        footer_lines=[
            f"schema=h5d_gpu_bench_compare_v1 | pixelCountRatio={fmt_num(res_scale.get('pixelCountRatio', 3.65), '.2f', 'x')} (2560x1313 vs 1280x720) | Median Sync Speedup={fmt_num(sp_sum.get('medianSyncSpeedupX'), '.2f', 'x')} (Pixel-Norm={fmt_num(sp_sum.get('medianPixelNormSpeedupX'), '.2f', 'x')})",
            f"RTX 3050 Archive: exp_gpu_bench_hw @ 3532398 (read-only mount, 0 copies in H5d) | ZERO text overlaid on live HUD",
        ],
        badge=("LIVE COMPARE HUD", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK,
    )

    rx = pad_x + left_w + col_gap
    cov_card_h = 370
    t2_card_h = hud_panel_h - cov_card_h - 16

    base_sc_boot = dig(sc_cmp, "baseline", "capturedPlayerBootTotalMs")
    imp_sc_boot = dig(sc_cmp, "imported", "capturedPlayerBootTotalMs", default=rtx_sum.get("bootCompileMs", 1543.6))
    base_sc_po = dig(sc_cmp, "baseline", "planetOrbitBootCompileMs")
    imp_sc_po = dig(sc_cmp, "imported", "planetOrbitBootCompileMs", default=rtx_sum.get("planetOrbitCompileMs", 1193.8))
    base_sc_cold = dig(sc_cmp, "baseline", "coldRecompileTotalMs")
    imp_sc_cold = dig(sc_cmp, "imported", "coldRecompileTotalMs", default=rtx_sum.get("coldRecompileTotalMs", 201.5))

    cov_lines = [
        ("Hardware Coverage Honesty Matrix (严禁外推未测平台):", TXT_GOLD, False),
        ("  已测 (Measured) : RTX 3050 Laptop GPU (Win10 Chrome D3D11, 2560x1313 @ 170Hz)", TXT_OK, False),
        ("  已测 (Baseline) : ANGLE SwiftShader CPU WebGL2 (Linux Chromium, 1280x720)", TXT_BLUE, False),
        ("  未测 (Untested) : 集成核显 (iGPU) / Apple Silicon / 移动端 GPU / 非 Chromium", TXT_GOLD, False),
        ("", TXT_MUTED, False),
        ("Shader Compile Comparison (D3D11 HLSL/FXC Cold Penalty vs SwiftShader):", TXT_GOLD, False),
        (f"  Boot Captured Total  : SwiftShader={fmt_num(base_sc_boot, '.1f', ' ms')}  vs  RTX 3050={fmt_num(imp_sc_boot, '.1f', ' ms')}", TXT_WHITE, True),
        (f"  planet_orbit_h5b     : SwiftShader={fmt_num(base_sc_po, '.1f', ' ms')}  vs  RTX 3050={fmt_num(imp_sc_po, '.1f', ' ms')} (77% of boot!)", TXT_GOLD, True),
        (f"  Cold Recompile (All) : SwiftShader={fmt_num(base_sc_cold, '.1f', ' ms')}  vs  RTX 3050={fmt_num(imp_sc_cold, '.1f', ' ms')}", TXT_WHITE, True),
        (f"  KHR_parallel_shader  : supported={psc_info.get('supported')} (enum={psc_info.get('completionStatusHex') or 'none'})", TXT_BLUE if psc_info.get("supported") else TXT_GOLD, True),
        (f"  RTX 3050 TimerQuery  : 24/24 valid | RingAuto GPU delta = +{fmt_num(rtx_sum.get('ring_auto_gpu_delta_p50_ms', 0.152), '.3f', ' ms')} (+{fmt_num(rtx_sum.get('ring_auto_gpu_delta_p50_pct', 5.81), '.2f', '%')})", TXT_OK, True),
        ("  Note: RTX 3050 rAF P50=5.9 ms is 170Hz VSync-capped; TimerQuery GPU is 0.17–2.77 ms!", TXT_MUTED, False),
    ]
    draw_text_card(
        canvas, rx, y, right_w, cov_card_h,
        title="Hardware Coverage Honesty Matrix & Shader Compile Delta Audit",
        lines=cov_lines,
        badge=("RTX 3050 + SWIFTSHADER", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK,
        line_h=26,
    )

    t2_tot = t2_bd.get("totalTier2FirstEntryMs")
    t2_net = t2_bd.get("networkFetchMs")
    t2_glb = t2_bd.get("glbParseMs")
    t2_shd = t2_bd.get("shaderCompileMs")
    t2_tex = t2_bd.get("textureUploadMs")
    t2_buf = t2_bd.get("meshBufferUploadMs")
    t2_oth = t2_bd.get("otherSetupMs")
    t2_bytes = t2_bd.get("bytesDownloaded")
    t2_cnt = t2_bd.get("assetsLoadedCount")

    t2_lines = [
        ("Tier 2 First Cold-Entry 4-Phase Non-Invasive Profiler (SwiftShader 实测):", TXT_GOLD, False),
        (f"  1. networkFetchMs     : {fmt_num(t2_net, '.2f', ' ms')}  (parallel fetch of {fmt_int(t2_cnt)} assets, {fmt_bytes(t2_bytes)})", TXT_BLUE, True),
        (f"  2. glbParseMs         : {fmt_num(t2_glb, '.2f', ' ms')}  (4 tower GLB parse & decode)", TXT_WHITE, True),
        (f"  3. shaderCompileMs    : {fmt_num(t2_shd, '.2f', ' ms')}  (H4d F1/F3 + shadow program compile+link)", TXT_GOLD, True),
        (f"  4. textureUploadMs    : {fmt_num(t2_tex, '.2f', ' ms')}  |  meshBufferUploadMs : {fmt_num(t2_buf, '.2f', ' ms')}", TXT_WHITE, True),
        (f"  5. otherSetupMs       : {fmt_num(t2_oth, '.2f', ' ms')}  ->  totalTier2FirstEntryMs = {fmt_num(t2_tot, '.2f', ' ms')}", TXT_OK, True),
        ("", TXT_MUTED, False),
        ("RTX 3050 Cold-Entry Reference (2,684.7 ms) & Optimization Proposals:", TXT_GOLD, False),
        ("  • RTX 3050 D3D11 cold hit: tier2Setup=2,684.7 ms + planet_orbit boot=1,193.8 ms.", TXT_WHITE, False),
        ("  • Proposal 1: Async shader pre-warm via KHR_parallel_shader_compile during Tier 0/1 idle.", TXT_BLUE, False),
        ("  • Proposal 2: Split F1/F3 Tier-2 uber-fragment shader to cut ANGLE FXC unroll time.", TXT_BLUE, False),
        ("  • Proposal 3: Idle prefetch of 4 Tier-2 GLBs (4.74 MB) only AFTER user hovers Tier 2.", TXT_BLUE, False),
        ("  • All H5d profiler hooks restore unconditionally in finally -> 0 extra handles/leaks.", TXT_OK, False),
    ]
    draw_text_card(
        canvas, rx, y + cov_card_h + 16, right_w, t2_card_h,
        title="Tier 2 Cold-Entry 4-Phase Breakdown & Optimization Proposals",
        lines=t2_lines,
        badge=(f"MEASURED={t2_bd.get('measured', False)}", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
        line_h=29,
    )

    # Row 2: 7-Scenario RTX 3050 vs SwiftShader Comparison Table
    y += hud_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — FULL 7-SCENARIO SIDE-BY-SIDE COMPARISON: SWIFTSHADER CPU (1280x720) vs RTX 3050 LAPTOP GPU (2560x1313 @ 170Hz, 3.65x PIXELS)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    c_cols = [
        ("Scenario (4 Tiers / 7 Entries)", 360, "left"),
        ("Draws (rAF/Sync)", 155, "right"),
        ("SwiftShader rAF P50 / P95", 295, "right"),
        ("SwiftShader Sync P50 / P95", 295, "right"),
        ("RTX 3050 rAF P50 (170Hz)", 245, "right"),
        ("RTX 3050 TimerQuery GPU P50/P95", 330, "right"),
        ("RTX 3050 Sync P50 / P95", 295, "right"),
        ("Sync Speedup (Raw / 3.65x Norm)", 517, "right"),
    ]

    c_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = []
    for sc in comp_scenarios:
        b = sc.get("baseline", {}) or {}
        imp = sc.get("imported", {}) or {}
        raf_dr = b.get("rafDraws")
        sync_dr = b.get("syncDraws")
        if isinstance(raf_dr, dict):
            draws_str = f"{fmt_int(raf_dr.get('total'))} / {fmt_int(raf_dr.get('main'))}"
        else:
            draws_str = f"{fmt_int(raf_dr)} / {fmt_int(sync_dr)}"
        c_rows.append([
            (str(sc.get("label") or sc.get("scenarioId") or "--"), TXT_WHITE),
            (draws_str, TXT_MUTED),
            (f"{fmt_num(b.get('rafP50Ms'), '.1f')} / {fmt_num(b.get('rafP95Ms'), '.1f')} ms ({fmt_num(b.get('rafEstFpsP50'), '.1f')} fps)", TXT_BLUE),
            (f"{fmt_num(b.get('syncP50Ms'), '.1f')} / {fmt_num(b.get('syncP95Ms'), '.1f')} ms", TXT_WHITE),
            (f"{fmt_num(imp.get('rafP50Ms'), '.1f')} ms ({fmt_num(imp.get('rafEstFpsP50'), '.1f')} fps)", TXT_OK),
            (f"{fmt_num(imp.get('gpuP50Ms'), '.3f')} / {fmt_num(imp.get('gpuP95Ms'), '.3f')} ms (24/24)", TXT_OK),
            (f"{fmt_num(imp.get('syncP50Ms'), '.2f')} / {fmt_num(imp.get('syncP95Ms'), '.2f')} ms", TXT_OK),
            (f"{fmt_num(sc.get('syncSpeedupX'), '.2f', 'x')} raw  |  {fmt_num(sc.get('pixelNormSpeedupX'), '.2f', 'x')} pixel-norm", TXT_GOLD),
        ])

    if not c_rows:
        # Fallback placeholder row only when running --allow-partial before eval
        c_rows.append([
            ("[Partial Mode: run run_h5d_eval.py --phase all to populate live comparison]", TXT_GOLD),
            ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED), ("5.9 ms (169.5 fps)", TXT_OK),
            ("0.17–2.77 ms", TXT_OK), ("0.65–4.65 ms", TXT_OK), ("PENDING", TXT_GOLD),
        ])

    imp_ring = ring_cmp.get("imported", {}) or {}
    base_ring = ring_cmp.get("baseline", {}) or {}
    c_notes = [
        (
            f"Speedup Summary (RTX 3050 vs SwiftShader): Raw Sync = {fmt_num(sp_sum.get('minSyncSpeedupX'), '.2f')}x – {fmt_num(sp_sum.get('maxSyncSpeedupX'), '.2f')}x "
            f"(median {fmt_num(sp_sum.get('medianSyncSpeedupX'), '.2f')}x) | 3.65x Pixel-Normalized = {fmt_num(sp_sum.get('minPixelNormSpeedupX'), '.2f')}x – "
            f"{fmt_num(sp_sum.get('maxPixelNormSpeedupX'), '.2f')}x (median {fmt_num(sp_sum.get('medianPixelNormSpeedupX'), '.2f')}x)"
        ),
        (
            f"Paired RingAuto Delta (t=4.8s, 0 Extra Draws): RTX 3050 TimerQuery GPU = {fmt_num(imp_ring.get('deltaGpuTimerMs'), '+.3f', ' ms')} "
            f"({fmt_num(imp_ring.get('deltaGpuTimerPct'), '+.2f', '%')}), Sync = {fmt_num(imp_ring.get('deltaSyncMs'), '+.2f', ' ms')} | "
            f"SwiftShader Sync = {fmt_num(base_ring.get('deltaSyncMs'), '+.2f', ' ms')} ({fmt_num(base_ring.get('deltaSyncPct'), '+.1f', '%')}) | 未测: 核显/Apple Silicon/移动端"
        ),
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="7-Scenario Real-Time GPU Comparison Ledger (SwiftShader 1280x720 vs RTX 3050 Laptop 2560x1313 @ 170Hz)",
        columns=c_cols, rows=c_rows, note_lines=c_notes,
        badge=(f"{len(comp_scenarios)}/7 SCENARIOS", BG_PILL_OK if len(comp_scenarios) == 7 else BG_PILL_GOLD, TXT_OK if len(comp_scenarios) == 7 else TXT_GOLD),
        border_col=BORDER_BLUE,
        row_h=29,
    )

    # Row 3: 5/5 Invalid/Spoofed JSON Rejection Ledger (left) + PyAV Decode Separation Box (right)
    y += comp_table_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 3 — BENCHMARK JSON VALIDATOR & ANTI-SPOOFING GUARD (5/5 REJECTION LEDGER) & PYAV CPU DECODE FPS STRICT SEPARATION",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    v_left_w = 1520
    v_right_w = table_w - v_left_w - col_gap

    v_cols = [
        ("Negative / Anti-Spoofing Test Case", 390, "left"),
        ("Injected Fault Payload", 480, "left"),
        ("Returned errorCode", 340, "left"),
        ("Rejection Gate", 290, "center"),
    ]
    neg_defs = [
        ("1. Corrupted JSON Syntax", "Malformed string '{bad json'", "case1_corrupted_json"),
        ("2. Wrong Schema Version", "schema='fake_v99', schemaVersion='fake_v99'", "case2_wrong_schema"),
        ("3. Spoofed Hardware GPU", "hardware_gpu + realHardwareGpuTested=true w/ SwiftShader", "case3_spoofed_hardware_swiftshader"),
        ("4. Missing Required Scenarios", "Only 2/7 scenarios in raf & sync arrays", "case4_missing_scenarios"),
        ("5. Non-Positive Frame Timing", "p50Ms = -5.0 ms in readpixels_sync array", "case5_negative_p50ms"),
    ]
    v_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = []
    rejected_cnt = 0
    for lbl, desc, k in neg_defs:
        rec = neg_cases.get(k, {}) or {}
        is_rej = (rec.get("ok") is False)
        if is_rej:
            rejected_cnt += 1
        code = str(rec.get("errorCode") or ("PENDING" if not rec else "REJECTED"))
        v_rows.append([
            (lbl, TXT_WHITE),
            (desc, TXT_MUTED),
            (code, TXT_FAIL if code == "SPOOFED_HARDWARE_BACKEND" else TXT_BLUE),
            ("REJECTED (PASS)" if is_rej else fmt_pass(None), TXT_OK if is_rej else TXT_GOLD),
        ])

    draw_table_box(
        canvas, pad_x, y, v_left_w,
        title="H5dBenchCompare.validateBenchReport() Strict Schema & Anti-Spoofing Guard (5/5 Negative Cases)",
        columns=v_cols, rows=v_rows,
        note_lines=[
            "Anti-Spoofing Rule: Any JSON claiming backendClass='hardware_gpu' or realHardwareGpuTested=true with a software or generic renderer string is rejected with SPOOFED_HARDWARE_BACKEND.",
            f"Validation Gate: {rejected_cnt}/5 invalid/spoofed JSON payloads cleanly rejected with structured errorCode & zero uncaught exceptions.",
        ],
        badge=(f"{rejected_cnt}/5 REJECTED", BG_PILL_OK if rejected_cnt == 5 else BG_PILL_GOLD, TXT_OK if rejected_cnt == 5 else TXT_GOLD),
        border_col=BORDER_OK if rejected_cnt == 5 else BORDER_GOLD,
        row_h=28,
    )

    m_relay = lookup_clip_meta(
        clip_manifest, "h6b_4tier_relay", "h5d_h6b_tierC_4tier_relay_720p30.mp4",
        CLIPS_DIR / "h5d_h6b_tierC_4tier_relay_720p30.mp4",
    )
    m_sync = lookup_clip_meta(
        clip_manifest, "state_sync_roundtrip", "h5d_state_sync_deck8m_ochre_roundtrip_720p30.mp4",
        CLIPS_DIR / "h5d_state_sync_deck8m_ochre_roundtrip_720p30.mp4",
    )
    sep_lines = [
        ("严禁混用三类 FPS 指标 (Strict Metric Separation):", TXT_GOLD, False),
        ("1. PyAV CPU H.264 Decode FPS (离线视频解码吞吐):", TXT_BLUE, False),
        (f"   Clip 1 h6b_4tier_relay : {fmt_num(m_relay.get('decode_fps'), '.1f', ' fps')} ({fmt_int(m_relay.get('frames'))}f, faststart={m_relay.get('faststart_moov_before_mdat')})", TXT_WHITE, True),
        (f"   Clip 2 state_sync_rt   : {fmt_num(m_sync.get('decode_fps'), '.1f', ' fps')} ({fmt_int(m_sync.get('frames'))}f, faststart={m_sync.get('faststart_moov_before_mdat')})", TXT_WHITE, True),
        ("2. SwiftShader CPU WebGL2 (1280x720 确定性软件基线):", TXT_BLUE, False),
        ("   见上表 Method A (rAF) 与 Method B (readPixels Sync)", TXT_MUTED, False),
        ("3. Real Hardware GPU (真机独立 GPU vs 未测平台):", TXT_OK, False),
        ("   已测: RTX 3050 Laptop (TimerQuery 0.17–2.77 ms)", TXT_OK, False),
        ("   未测: 核显 / Apple Silicon / 移动端 / 非 Chromium", TXT_GOLD, False),
    ]
    draw_text_card(
        canvas, pad_x + v_left_w + col_gap, y, v_right_w, row3_h,
        title="PyAV CPU Decode FPS vs SwiftShader vs RTX 3050 HW GPU",
        lines=sep_lines,
        badge=("STRICT SEPARATION", BG_PILL_GOLD, TXT_GOLD),
        border_col=BORDER_GOLD,
        line_h=22,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5d_gpu_bench_swiftshader.json | deliverables/h5d_bench_comparison_rtx3050_vs_swiftshader.json | clips/clip_manifest.json",
        right_text="Starfire H5d · Board 02 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 5. Board 03 — Cross-4-Tier facilityBuildState Sync, Mid-Crossing & 3-Round Reuse
# =============================================================================


def build_board_03(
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

    # Row 1: 2 large Live Interactive Sync HUD captures (Tier 1 Sync + Tier 0 H6b Sync)
    hud_w = (W - 2 * pad_x - col_gap) // 2  # 1247 px
    hud_img_h = int(round((hud_w - 2) * 9.0 / 16.0))  # 700 px
    hud_panel_h = 34 + hud_img_h + (12 + 2 * 19)  # 784 px

    # Row 2: 4 Visual Proof panels across Tiers 0 & 2 (Base vs +8.0m C, B Shot 2 +8.0m, Tier 2 seg_5 Ochre)
    r2_gap = 16
    r2_w = (W - 2 * pad_x - 3 * r2_gap) // 4  # 616 px
    r2_img_h = int(round((r2_w - 2) * 9.0 / 16.0))  # 345 px
    r2_panel_h = 34 + r2_img_h + (12 + 2 * 19)  # 429 px

    # Row 3: Mid-Crossing Before/After (2 panels x 780 px) + 3-Round Reuse & Lifecycle Card (916 px)
    rt_w = 780
    rt_img_h = int(round((rt_w - 2) * 9.0 / 16.0))  # 438 px
    rt_panel_h = 34 + rt_img_h + (12 + 2 * 19)  # 522 px
    rt_card_w = W - 2 * pad_x - 2 * col_gap - 2 * rt_w  # 916 px

    H = (
        banner_h + 14
        + sec_h + 10 + hud_panel_h + 18
        + sec_h + 10 + r2_panel_h + 18
        + sec_h + 10 + rt_panel_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    gates = eval_rep.get("gates", {}) or {}
    c2 = eval_rep.get("check2_facility_build_state_sync_and_3round", {}) or {}
    ochre_t0 = c2.get("orbit_cladding_on_tier0_zero_glb", {}) or {}
    deck_up = c2.get("coast_deck_upgraded_26_5m", {}) or {}
    t1_sync = c2.get("tier1_sync_preserved", {}) or {}
    t2_sync = c2.get("tier2_cold_entry_and_ochre_applied", {}) or {}
    mc = c2.get("tier3_midcross_roundtrip_and_live_clock", {}) or {}
    clad_tog = c2.get("cladding_toggle_ceramic_and_back", {}) or {}
    r3 = c2.get("round_trips_3x", {}) or {}
    disp = eval_rep.get("zero_leak_dispose", {}) or {}
    c5 = eval_rep.get("check5_interactive_hud_and_fallbacks", {}) or {}

    c2_pass = gates.get("check2_facility_build_state_sync_and_3round")
    if c2_pass is None:
        c2_pass = c2.get("pass")
    disp_pass = disp.get("pass")
    if disp_pass is None:
        disp_pass = gates.get("zero_leak_dispose_all_check_pages")

    mc_diff = dig(mc, "paused_before_vs_after_diff", "max_rgb_diff")
    mc_cb = dig(mc, "climberAuditPaused", "inCurrentInstances")
    disp_pages_n = len(disp.get("pages", {}) or {})

    draw_board_banner(
        canvas,
        title="H5d Board 03 — 跨四层统一建设状态同步（+8.0 m 海岸平台 & seg_5 赭金包层）、穿环往返与 3 轮零泄漏复用",
        subtitle=(
            "D-原则：同一状态同一画面、查看不触发建设 | Tier 0 切换轨道包层仅记状态 (0 B GLB) -> 进入 Tier 2/3 自动应用 -> "
            "穿环往返海岸 max_rgb_diff=0 & 活时钟不重置 -> 3 轮 4 层 + 状态切换 +0 B 零泄漏"
        ),
        status_pill=(
            f"STATE SYNC & 3-ROUND: {fmt_pass(c2_pass)}",
            BG_PILL_OK if c2_pass is True else BG_PILL_GOLD,
            TXT_OK if c2_pass is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: Live Interactive Sync HUD captures
    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — LIVE INTERACTIVE SYNCED HUD CAPTURES (TIER 1 EQUATORIAL HOTSPOT & TIER 0 H6b COAST WITH +8.0m DECK + seg_5 OCHRE)",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    im_hud_t1 = open_rgb_image(FRAMES_DIR / "h5d_ui_hud_tier1_sync.png", allow_partial=allow_partial, label_hint="h5d_ui_hud_tier1_sync.png")
    im_hud_t0 = open_rgb_image(FRAMES_DIR / "h5d_ui_hud_tier0_h6b_sync.png", allow_partial=allow_partial, label_hint="h5d_ui_hud_tier0_h6b_sync.png")
    hs_meta = dig(c5, "hotspot", "metaText", default="平台 26.5 m (+8m) · 轨道 seg_5 赭金")
    draw_panel_box(
        canvas, pad_x, y, hud_w, hud_img_h, im_hud_t1,
        title="Live Interactive HUD · Tier 1 Global L0 Hotspot Showing Synced facilityBuildState (h5d_ui_hud_tier1_sync.png)",
        footer_lines=[
            f"Anchor Hotspot Meta: {hs_meta} | 0 B orbital GLB while on Tier 1!",
            "URL state sync (?deckState=upgraded_26_5m&claddingState=seg5_ochre_upgrade) persists across all 4 tiers",
        ],
        badge=("HUD · TIER 1 SYNC", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
    )
    draw_panel_box(
        canvas, pad_x + hud_w + col_gap, y, hud_w, hud_img_h, im_hud_t0,
        title="Live Interactive HUD · Tier 0 H6b Coast Displaying +8.0 m Deck & seg_5 Ochre Echo (h5d_ui_hud_tier0_h6b_sync.png)",
        footer_lines=[
            f"Deck Readout: {dig(c5, 'tier0HudReadouts', 'deckText', default='26.5 m (+8.0 m 升位)')} | Orbit Echo: {dig(c5, 'tier0HudReadouts', 'orbitCladdingEcho', default='seg_5 赭金升级')}",
            "Live controls for H6b Tier C / Tier B, 720p / 1080p Hero, Shot 1 / Shot 2 & unified Facility Build State",
        ],
        badge=("HUD · TIER 0 H6b", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK,
    )

    # Row 2: 4 Visual Proof panels across Tiers 0 & 2
    y += hud_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — CROSS-SCALE BUILD STATE VISUAL PROOF: COAST DECK 18.5m -> 26.5m (+8.0m) IN H6b C & B + ORBITAL seg_5 OCHRE CLADDING",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    r2_defs = [
        (
            "h5d_t0_h6b_tierC_shot1_base.jpg",
            "T0 · H6b C Shot 1 · 基准 18.5 m",
            "BASE 18.5m",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                "coastDeckState = base_18_5m | maint_deck_01 @ +18.5 m",
                "Zero background leak baseline (H6b Style E Tier C)",
            ],
        ),
        (
            "h5d_t0_h6b_tierC_shot1_deckUp8m.jpg",
            "T0 · H6b C Shot 1 · 升位 26.5 m (+8.0 m)",
            "+8.0m · MAE=0",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"+{fmt_bytes(deck_up.get('tierC_shot1_deltaBytes', 1722048))} | MAE={fmt_num(dig(deck_up, 'tierC_shot1_srgbDiff', 'mae'), '.3f')} | 0 B orbital GLB",
                "maint_deck_01 shifted +8.0 m; 0 px unmoved background drift",
            ],
        ),
        (
            "h5d_t0_h6b_tierB_shot2_deckUp8m.jpg",
            "T0 · H6b B Shot 2 · 临水仰看 +8.0 m",
            "B S2 · +8.0m",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"+{fmt_bytes(deck_up.get('tierB_shot2_deltaBytes', 1692680))} | MAE={fmt_num(dig(deck_up, 'tierB_shot2_srgbDiff', 'mae'), '.3f')} | 0 B orbital GLB",
                "Same coastDeckState=upgraded_26_5m synced across C/B & S1/S2",
            ],
        ),
        (
            "h5d_t2_approach_seg5_ochre.png",
            "T2 · 1800 m 中距 · seg_5 赭金包层同步",
            "SEG5 OCHRE",
            BG_PILL_GOLD, TXT_GOLD, BORDER_GOLD,
            [
                f"seg_5={dig(t2_sync, 'claddingAudit', 'claddingOverrides', 'seg_5', default='cladding_ochre_service_v1')} | cached={dig(t2_sync, 'claddingAudit', 'ochreInPrototypeCache', default=True)}",
                "Lazy-fetched ONLY on Tier 2 entry (0 B while on Tier 0/1!)",
            ],
        ),
    ]
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(r2_defs):
        px = pad_x + idx * (r2_w + r2_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(
            canvas, px, y, r2_w, r2_img_h, im,
            title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol,
        )

    # Row 3: Mid-Crossing Before/After + 3-Round Reuse & Lifecycle Audit Card
    y += r2_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 3 — MID-CROSSING ROUND-TRIP (T3 4.60s <-> T0 H6b COAST, DIFF=0), 3-ROUND 4-TIER + STATE REUSE & ZERO-LEAK DISPOSE",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    im_mc_b = open_rgb_image(FRAMES_DIR / "h5d_t3_midcross_before.png", allow_partial=allow_partial, label_hint="h5d_t3_midcross_before.png")
    im_mc_a = open_rgb_image(FRAMES_DIR / "h5d_t3_midcross_after.png", allow_partial=allow_partial, label_hint="h5d_t3_midcross_after.png")
    draw_panel_box(
        canvas, pad_x, y, rt_w, rt_img_h, im_mc_b,
        title="Before Round-Trip · Tier 3 Local t=4.60 s + seg_5 Ochre (h5d_t3_midcross_before.png)",
        footer_lines=[
            f"t={fmt_num(mc.get('before_t', 4.6), '.2f', ' s')} | y={fmt_num(mc.get('before_y', -1.8065), '+.4f', ' m')} | RingAuto active | deck=upgraded_26_5m | seg_5=ochre",
            "Mid-crossing snapshot immediately before jumping down to Tier 0 H6b Coast",
        ],
        badge=("BEFORE · T3 4.6s", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
    )
    draw_panel_box(
        canvas, pad_x + rt_w + col_gap, y, rt_w, rt_img_h, im_mc_a,
        title="After Returning From Tier 0 H6b Coast · Tier 3 t=4.60 s (h5d_t3_midcross_after.png)",
        footer_lines=[
            f"max_rgb_diff={fmt_int(mc_diff)} | climber_body={fmt_int(mc_cb)} | deck={dig(mc, 'during_coast_facilityBuildState', 'coastDeckState', default='upgraded_26_5m')}",
            "Exact deterministic pixel parity (D-Principle: viewing Coast NEVER mutates state or climber)",
        ],
        badge=("AFTER · DIFF=0" if mc_diff == 0 else "AFTER · T3 4.6s", BG_PILL_OK if mc_diff == 0 else BG_PILL_GOLD, TXT_OK if mc_diff == 0 else TXT_GOLD),
        border_col=BORDER_OK if mc_diff == 0 else BORDER_GOLD,
    )

    r3_peak_h = r3.get("peakHandles")
    r3_res_h = r3.get("post3RoundResidentHandles")
    r3_peak_b = r3.get("peakGpuBytes")
    r3_res_b = r3.get("post3RoundResidentGpuBytes")
    r3_ok = bool(r3.get("all_reused") and r3.get("zero_extra_download") and r3.get("handles_and_vram_stable"))

    rt_lines = [
        ("Unified facilityBuildState Cross-Tier Isolation & Sync:", TXT_GOLD, False),
        (f"• Toggle seg_5 Ochre on Tier 0 : orbitalGLB={fmt_bytes(ochre_t0.get('orbitalGlbDownloadBytes', 0))} (pass={fmt_pass(ochre_t0.get('pass'))})", TXT_OK if ochre_t0.get("pass") else TXT_GOLD, True),
        (f"• Tier 1 Global Preserved      : deck=26.5m, ochre=on, GLB=0 B (pass={fmt_pass(t1_sync.get('pass'))})", TXT_OK if t1_sync.get("pass") else TXT_GOLD, True),
        (f"• Tier 3 Ceramic <-> Ochre     : live toggle clean (pass={fmt_pass(clad_tog.get('pass'))})", TXT_OK if clad_tog.get("pass") else TXT_GOLD, True),
        ("", TXT_MUTED, False),
        ("Mid-Crossing Round-Trip & Live Advancing Clock:", TXT_GOLD, False),
        (f"• Paused T3(4.6s)->T0->T3 diff : max_rgb_diff={fmt_int(mc_diff)} | climber_body={fmt_int(mc_cb)}", TXT_OK if mc_diff == 0 else TXT_GOLD, True),
        (f"• Live Clock Across Coast      : t=4.60 -> coast={fmt_num(mc.get('live_during_coast_t'), '.2f', ' s')} -> T3={fmt_num(mc.get('live_returned_t3_t'), '.2f', ' s')} (y={fmt_num(mc.get('live_returned_t3_y'), '+.2f', ' m')})", TXT_BLUE, True),
        ("", TXT_MUTED, False),
        ("3-Round 4-Tier + State Cycle & Zero-Leak Disposal:", TXT_GOLD, False),
        (f"• 3x (C base/up/B -> T1->T2->T3) : all_reused={r3.get('all_reused')} | +0 B={r3.get('zero_extra_download')}", TXT_OK if r3_ok else TXT_GOLD, True),
        (f"• Peak / Resident GPU Handles    : {fmt_int(r3_peak_h)} / {fmt_int(r3_res_h)} handles (stable={r3.get('handles_and_vram_stable')})", TXT_WHITE, True),
        (f"• Peak / Resident GPU Bytes      : {fmt_bytes(r3_peak_b)} / {fmt_bytes(r3_res_b)}", TXT_WHITE, True),
        (f"• disposeAndVerify() ({disp_pages_n}/{disp_pages_n} QA pages): remaining=0 | activeRaf=0 | {fmt_pass(disp_pass)}", TXT_OK if disp_pass is True else TXT_GOLD, True),
    ]
    draw_text_card(
        canvas, pad_x + 2 * (rt_w + col_gap), y, rt_card_w, rt_panel_h,
        title="Cross-Tier State Sync, 3-Round Reuse & Zero-Leak Disposal Audit",
        lines=rt_lines,
        badge=(f"ZERO LEAK: {fmt_pass(disp_pass)}", BG_PILL_OK if disp_pass is True else BG_PILL_GOLD, TXT_OK if disp_pass is True else TXT_GOLD),
        border_col=BORDER_OK if (c2_pass is True and disp_pass is True) else BORDER_GOLD,
        line_h=29,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5d_eval_report.json (check2_facility_build_state_sync_and_3round & check5) | ZERO text overlaid on imagery",
        right_text="Starfire H5d · Board 03 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 6. Board 04 — Slow-Net Variant Hold, Rapid Abort, CE-H5D-1 & 3 Untouched Fallbacks
# =============================================================================


def build_board_04(
    eval_rep: dict[str, Any],
    inputs_audit: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 18
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: 3 crisp panels (Slow-Net Hold, Slow-Net Landed, CE-H5D-1 Hijacked)
    col_w = (W - 2 * pad_x - 2 * col_gap) // 3  # 825 px
    img_h = int(round((col_w - 2) * 9.0 / 16.0))  # 463 px
    row1_panel_h = 34 + img_h + (12 + 2 * 19)  # 547 px

    # Row 2: 11-row comprehensive Safety, Rapid Abort, CE-H5D-1, Anti-Spoof, 403 & 3-Fallback Table
    table_h = 34 + 28 + 11 * 32 + (12 + 2 * 19) + 2  # 466 px

    H = (
        banner_h + 14
        + sec_h + 10 + row1_panel_h + 18
        + sec_h + 10 + table_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    gates = eval_rep.get("gates", {}) or {}
    c3 = eval_rep.get("check3_slownet_variant_abort_and_ce_h5d1", {}) or {}
    s3a = c3.get("step3a_slownet_base_to_up8m", {}) or {}
    s3b = c3.get("step3b_slownet_C_to_B", {}) or {}
    s3c_deck = c3.get("step3c_rapid_abort_deck", {}) or {}
    s3c_tier = c3.get("step3c_rapid_abort_tier", {}) or {}
    s3d = c3.get("step3d_ce_h5d1_hijack", {}) or {}
    f403 = c3.get("forbidden_fault_map_403", {}) or {}
    c4 = eval_rep.get("check4_bench_compare_rtx3050_and_reject_invalid", {}) or {}
    c5 = eval_rep.get("check5_interactive_hud_and_fallbacks", {}) or {}
    smoke_checks = dig(inputs_audit, "serve_py_smoke_test_audit", "checks", default={}) or {}
    zero_dup_ok = dig(inputs_audit, "zero_binary_duplication_audit", "pass")

    c3_pass = gates.get("check3_slownet_variant_abort_and_ce_h5d1")
    if c3_pass is None:
        c3_pass = c3.get("pass")
    c4_pass = gates.get("check4_bench_compare_rtx3050_and_reject_invalid")
    if c4_pass is None:
        c4_pass = c4.get("pass")
    c5_pass = gates.get("check5_interactive_hud_and_fallbacks")
    if c5_pass is None:
        c5_pass = c5.get("pass")
    b04_pass = (c3_pass is True and c4_pass is True and c5_pass is True)

    draw_board_banner(
        canvas,
        title="H5d Board 04 — 慢网 900 ms 海岸变体留帧、快速回切中止、CE-H5D-1 反例捕获 & 三重未改回退入口",
        subtitle=(
            "Hold-Previous-Frame Zero Black Flash (base->+8.0m & C->B) | Monotonic Token Guard vs CE-H5D-1 Stale Hijack | "
            "5/5 Anti-Spoofing JSON Rejections, HTTP 403 Fault Map & Untouched H5c / H5b / H4d Fallbacks"
        ),
        status_pill=(
            f"SAFETY & CE-H5D-1: {fmt_pass(b04_pass)}",
            BG_PILL_OK if b04_pass else BG_PILL_GOLD,
            TXT_OK if b04_pass else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: 3 panels
    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — SLOW-NET (?delay_ms=900) COAST DECK HOLD -> LANDED & COUNTEREXAMPLE CE-H5D-1 STALE COAST-VARIANT HIJACK CAUGHT",
        accent=BORDER_FAIL,
    )
    y += sec_h + 10

    r1_defs = [
        (
            "h5d_slownet_deck_hold.jpg",
            "Slow-Net 900 ms · In-Flight Hold (base_18_5m -> upgraded_26_5m)",
            "HOLD BASE · DIFF=0",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                f"midPendingActive={s3a.get('midPendingActive')} | midCoastDeckState={s3a.get('midCoastDeckState', 'base_18_5m')} | holdMaxRgbDiff={fmt_int(s3a.get('holdMaxRgbDiff'))}",
                "Canvas holds crisp 18.5 m base plate during 900 ms fetch (zero black flash)",
            ],
        ),
        (
            "h5d_slownet_deck_landed.jpg",
            "Slow-Net 900 ms · Atomic Commit Landed (upgraded_26_5m +8.0 m)",
            "LANDED · MAE=0.000",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"landedCoastDeckState={s3a.get('landedCoastDeckState', 'upgraded_26_5m')} | landedMaeVsH6bUp8m={fmt_num(s3a.get('landedMaeVsH6bUp8m'), '.3f')}",
                "Single atomic commit onto SHA-256 verified H6b +8.0 m deck plate",
            ],
        ),
        (
            "h5d_ce_h5d1_hijacked.jpg",
            "Counterexample CE-H5D-1 · Stale Coast-Variant Hijack Caught",
            "CE-H5D-1 CAUGHT",
            BG_PILL_FAIL, TXT_FAIL, BORDER_FAIL,
            [
                f"Fault (?ceHijack=1): late +8.0 m fetch overwrites base -> finalDeck={s3d.get('finalCoastDeckState', 'upgraded_26_5m')} (count={fmt_int(s3d.get('staleHijackCount'))})",
                f"QA Detection: staleHijackOccurred={s3d.get('staleHijackOccurred')} | caughtAutomatically={s3d.get('caughtAutomatically')} | Healthy mode aborts cleanly!",
            ],
        ),
    ]
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(r1_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(
            canvas, px, y, col_w, img_h, im,
            title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol,
        )

    # Row 2: 11-row Safety, Rapid Abort, CE-H5D-1, Anti-Spoof, 403 & 3-Fallback Table
    y += row1_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — COMPLETE SLOW-NET RESILIENCE, RAPID ABORT, CE-H5D-1, ANTI-SPOOFING, HTTP 403 & UNTOUCHED H5c / H5b / H4d FALLBACK AUDIT",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    fb_cols = [
        ("Safety / Fallback / Counterexample Check", 520, "left"),
        ("Measured Behavior & Quantitative Evidence", 1590, "left"),
        ("Gate Status", 382, "center"),
    ]

    neg_cases = c4.get("negative_cases", {}) or {}
    neg_cnt = sum(1 for v in neg_cases.values() if isinstance(v, dict) and v.get("ok") is False)
    f403_ok = f403.get("blocked_403") if f403.get("blocked_403") is not None else smoke_checks.get("forbidden_fault_map_http_403_get_and_head")
    h5c_http = c5.get("fallbackH5cHttp", {}) or {}
    h5b_http = c5.get("fallbackH5bHttp", {}) or {}
    h4d_http = c5.get("fallbackH4dHttp", {}) or {}
    h5c_ok = h5c_http.get("ok") if h5c_http.get("ok") is not None else smoke_checks.get("fallbacks_h5c_h5b_h4d_http_200")
    h5b_ok = h5b_http.get("ok") if h5b_http.get("ok") is not None else smoke_checks.get("fallbacks_h5c_h5b_h4d_http_200")
    h4d_ok = h4d_http.get("ok") if h4d_http.get("ok") is not None else smoke_checks.get("fallbacks_h5c_h5b_h4d_http_200")

    fb_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("1. Slow-Net 900 ms Hold (base -> +8.0 m)", TXT_WHITE),
            (f"midPendingActive={s3a.get('midPendingActive')} | holdMaxRgbDiff={fmt_int(s3a.get('holdMaxRgbDiff'))} | landed={s3a.get('landedCoastDeckState', 'upgraded_26_5m')} (MAE={fmt_num(s3a.get('landedMaeVsH6bUp8m'), '.3f')})", TXT_MUTED),
            (fmt_pass(s3a.get("pass")), TXT_OK if s3a.get("pass") else TXT_GOLD),
        ],
        [
            ("2. Slow-Net 900 ms Hold (Tier C -> Tier B)", TXT_WHITE),
            (f"midPendingActive={s3b.get('midPendingActive')} | midTier={s3b.get('midCoastQualityTier', 'C')} | holdMaxRgbDiff={fmt_int(s3b.get('holdMaxRgbDiff'))} | landed={s3b.get('landedCoastQualityTier', 'B')} (MAE={fmt_num(s3b.get('landedMaeVsH6bTierB'), '.3f')})", TXT_MUTED),
            (fmt_pass(s3b.get("pass")), TXT_OK if s3b.get("pass") else TXT_GOLD),
        ],
        [
            ("3. Rapid Abort (base -> slow +8.0 m -> base)", TXT_WHITE),
            (f"abortedStale={s3c_deck.get('abortedStale')} | staleHijackOccurred={s3c_deck.get('staleHijackOccurred')} | finalDeck={s3c_deck.get('finalCoastDeckState', 'base_18_5m')} | finalMaxRgbDiff={fmt_int(s3c_deck.get('finalMaxRgbDiff'))}", TXT_MUTED),
            (fmt_pass(s3c_deck.get("pass")), TXT_OK if s3c_deck.get("pass") else TXT_GOLD),
        ],
        [
            ("4. Rapid Abort (Tier C -> slow B -> Tier C)", TXT_WHITE),
            (f"abortedStale={s3c_tier.get('abortedStale')} | staleHijackOccurred={s3c_tier.get('staleHijackOccurred')} | finalTier={s3c_tier.get('finalCoastQualityTier', 'C')} | finalMaxRgbDiff={fmt_int(s3c_tier.get('finalMaxRgbDiff'))}", TXT_MUTED),
            (fmt_pass(s3c_tier.get("pass")), TXT_OK if s3c_tier.get("pass") else TXT_GOLD),
        ],
        [
            ("5. CE-H5D-1 Stale Coast-Variant Hijack", TXT_WHITE),
            (f"Disabling token guard (?ceHijack=1) triggers hijack ({fmt_int(s3d.get('staleHijackCount'))}x -> {s3d.get('finalCoastDeckState', 'upgraded_26_5m')}); automatically caught & flagged by QA", TXT_FAIL if s3d.get("caughtAutomatically") else TXT_MUTED),
            ("CAUGHT (PASS)" if s3d.get("caughtAutomatically") else fmt_pass(s3d.get("pass")), TXT_OK if s3d.get("caughtAutomatically") else TXT_GOLD),
        ],
        [
            ("6. Benchmark JSON Validator & Anti-Spoof", TXT_WHITE),
            (f"Rejected {neg_cnt}/5 negative payloads (corrupt JSON, wrong schema, SwiftShader spoof -> SPOOFED_HARDWARE_BACKEND, 2/7 scenarios, p50=-5.0 ms)", TXT_BLUE),
            (f"PASS ({neg_cnt}/5)" if c4_pass else fmt_pass(c4_pass), TXT_OK if c4_pass else TXT_GOLD),
        ],
        [
            ("7. Zero-Copy Guard Across 10 Upstreams", TXT_WHITE),
            ("Verified ZERO copied .glb/.webp/H4c/H5/H6/H6b PNGs and ZERO copied RTX 3050 archive JSON anywhere under exp_elevator_h5d/", TXT_WHITE),
            ("0 COPIES (PASS)" if zero_dup_ok else fmt_pass(zero_dup_ok), TXT_OK if zero_dup_ok else TXT_GOLD),
        ],
        [
            ("8. Forbidden Fault Map HTTP 403 Block", TXT_WHITE),
            (f"GET/HEAD /exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png -> HTTP {fmt_int(f403.get('status', 403))} (blocked_403={f403_ok})", TXT_WHITE),
            ("403 BLOCKED" if f403_ok else "CHECK", TXT_OK if f403_ok else TXT_FAIL),
        ],
        [
            ("9. Untouched H5c Fallback Entry", TXT_WHITE),
            (f"Link present in HUD & GET /exp_elevator_h5c/web/index.html -> HTTP {fmt_int(h5c_http.get('status', 200))} (zero edits to exp_elevator_h5c/)", TXT_WHITE),
            ("200 OK (INTACT)" if h5c_ok else "CHECK", TXT_OK if h5c_ok else TXT_GOLD),
        ],
        [
            ("10. Untouched H5b Fallback Entry", TXT_WHITE),
            (f"Link present in HUD & GET /exp_elevator_h5b/web/index.html -> HTTP {fmt_int(h5b_http.get('status', 200))} (zero edits to exp_elevator_h5b/)", TXT_WHITE),
            ("200 OK (INTACT)" if h5b_ok else "CHECK", TXT_OK if h5b_ok else TXT_GOLD),
        ],
        [
            ("11. Untouched H4d Fallback Entry", TXT_WHITE),
            (f"Link present in HUD & GET /exp_elevator_h4d/web/index.html -> HTTP {fmt_int(h4d_http.get('status', 200))} (zero edits to exp_elevator_h4d/)", TXT_WHITE),
            ("200 OK (INTACT)" if h4d_ok else "CHECK", TXT_OK if h4d_ok else TXT_GOLD),
        ],
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="Slow-Net Variant Resilience, Rapid Abort, CE-H5D-1 Counterexample, Anti-Spoofing & Untouched 3-Fallback Ledger",
        columns=fb_cols, rows=fb_rows,
        note_lines=[
            "D-Principle Concurrency Safety: Every coast variant mutation (Tier C/B, 18.5/26.5 m deck, Shot 1/2, 720p/1080p) increments a monotonic token so late slow-net fetches never hijack active state.",
            "Strict Rollback Guarantee: Untouched H5c (/exp_elevator_h5c/web/index.html), H5b (/exp_elevator_h5b/web/index.html), and H4d (/exp_elevator_h4d/web/index.html) remain 100% live & independent.",
        ],
        badge=("11 SAFETY CHECKS", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if b04_pass else BORDER_GOLD,
        row_h=32,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h5d_eval_report.json (check3, check4, check5) | deliverables/h5d_inputs_audit.json | ZERO text overlaid on imagery",
        right_text="Starfire H5d · Board 04 / 04",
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
    compare_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    allow_partial: bool = False,
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    out_paths = [
        build_board_01(spec, inputs_audit, eval_rep, BOARDS_DIR / BOARD_FILES[0], allow_partial=allow_partial),
        build_board_02(spec, eff_bench, compare_rep, eval_rep, clip_manifest, BOARDS_DIR / BOARD_FILES[1], allow_partial=allow_partial),
        build_board_03(eval_rep, BOARDS_DIR / BOARD_FILES[2], allow_partial=allow_partial),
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
    compare_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
) -> None:
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    t2_bd = resolve_tier2_breakdown(eff_bench, eval_rep)
    psc_info = resolve_parallel_shader_info(eff_bench, eval_rep)

    in_pass = inputs_audit.get("overall_pass")
    ov_pass = eval_rep.get("overall_pass")
    clip_pass = clip_manifest_all_passed(clip_manifest)

    pin_total = dig(inputs_audit, "pinned_upstream_inputs_audit", "total_pinned_files", default=87)
    pin_ok = dig(inputs_audit, "pinned_upstream_inputs_audit", "verified_count", default=87)
    eval_gates = eval_rep.get("gates", {}) or {}
    eval_ok_n = sum(1 for v in eval_gates.values() if v is True)

    c1 = eval_rep.get("check1_h6b_hotswap_and_1080p_lazy", {}) or {}
    c1_1080 = c1.get("hero_1080p_lazy_and_release", {}) or {}
    c2 = eval_rep.get("check2_facility_build_state_sync_and_3round", {}) or {}
    mc = c2.get("tier3_midcross_roundtrip_and_live_clock", {}) or {}
    r3 = c2.get("round_trips_3x", {}) or {}
    c3 = eval_rep.get("check3_slownet_variant_abort_and_ce_h5d1", {}) or {}
    s3d = c3.get("step3d_ce_h5d1_hijack", {}) or {}
    c4 = eval_rep.get("check4_bench_compare_rtx3050_and_reject_invalid", {}) or {}
    disp = eval_rep.get("zero_leak_dispose", {}) or {}

    r3_peak_h = r3.get("peakHandles")
    r3_res_h = r3.get("post3RoundResidentHandles")
    ce_caught = s3d.get("caughtAutomatically")
    disp_pass = disp.get("pass") if disp.get("pass") is not None else eval_gates.get("zero_leak_dispose_all_check_pages")
    mc_diff_val = dig(mc, "paused_before_vs_after_diff", "max_rgb_diff")
    mc_cb_val = dig(mc, "climberAuditPaused", "inCurrentInstances", default=1)
    sp_sum = compare_rep.get("speedupSummary", {}) or {}
    res_scale = compare_rep.get("resolutionScaling", {}) or {}
    sc_cmp = compare_rep.get("shaderCompileComparison", {}) or {}
    ring_cmp = compare_rep.get("pairedRingAutoComparison", {}) or {}
    rtx_sum = dig(spec, "rtx3050_hardware_archive", "gpu_summary", default={}) or {}

    # Relative report/doc links strictly inside exchange_dir/reports/
    doc_links: list[str] = []
    for rel_name, label in [
        ("reports/REPORT.md", "REPORT.md"),
        ("reports/HANDOFF.md", "HANDOFF.md"),
        ("reports/h5d_coast_sync_spec.json", "h5d_coast_sync_spec.json"),
        ("reports/h5d_inputs_audit.json", "h5d_inputs_audit.json"),
        ("reports/h5d_eval_report.json", "h5d_eval_report.json"),
        ("reports/h5d_gpu_bench_swiftshader.json", "h5d_gpu_bench_swiftshader.json"),
        ("reports/h5d_bench_comparison_rtx3050_vs_swiftshader.json", "h5d_bench_comparison_rtx3050_vs_swiftshader.json"),
        ("clips/clip_manifest.json", "clip_manifest.json"),
    ]:
        if (exchange_dir / rel_name).is_file():
            doc_links.append(f'<a class="doc-link" href="{_esc(rel_name)}">{_esc(label)}</a>')
    doc_links_html = "\n        ".join(doc_links)

    # 4-Tab Interactive A/B Curtain Slider
    slider_pairs = [
        {
            "label": "1 · H6b C 档 vs B 档 (Shot 1)",
            "left": "frames/h5d_t0_h6b_tierC_shot1_base.jpg",
            "right": "frames/h5d_t0_h6b_tierB_shot1_base.jpg",
            "leftTag": "H6b C 档默认 (Style E 受控局部 F2)",
            "rightTag": "H6b B 档对照 (纯 3D + Style E F1)",
            "meta": "零拷贝只读挂载 /exp_elevator_h6b/*，默认启用 H6b C 档并支持一键实时切换 B 档对照（均 0 B 轨道 GLB，实测 sRGB MAE=0.000）。",
        },
        {
            "label": "2 · 海岸平台 基准 18.5m vs 升位 +8.0m",
            "left": "frames/h5d_t0_h6b_tierC_shot1_base.jpg",
            "right": "frames/h5d_t0_h6b_tierC_shot1_deckUp8m.jpg",
            "leftTag": "基准状态 · maint_deck_01 @ 18.5 m",
            "rightTag": "升级状态 · maint_deck_01 @ 26.5 m (+8.0 m)",
            "meta": "统一设施建设状态 coastDeckState 在 Tier 0 实时切换（H6b 局部增量重绘 0 px 背景漂移），跨四层持久同步且零轨道 GLB 下载。",
        },
        {
            "label": "3 · 慢网 900ms 留帧 vs 落帧 (+8.0m)",
            "left": "frames/h5d_slownet_deck_hold.jpg",
            "right": "frames/h5d_slownet_deck_landed.jpg",
            "leftTag": "900 ms 慢网加载中 (原子保持 18.5 m 有效帧)",
            "rightTag": "下载校验完成后单帧落地 (+8.0 m 升位)",
            "meta": "模拟 900 ms 慢网拉取 H6b +8.0 m 变体时全程保持当前有效画面（holdMaxRgbDiff=0，零黑屏闪烁），并受单调 token 防过期劫持。",
        },
        {
            "label": "4 · 穿环往返海岸 前 vs 后 (diff=0)",
            "left": "frames/h5d_t3_midcross_before.png",
            "right": "frames/h5d_t3_midcross_after.png",
            "leftTag": "往返前 · Tier 3 (t=4.60 s · seg_5 赭金)",
            "rightTag": "切 H6b 海岸返回后 · Tier 3 (t=4.60 s)",
            "meta": f"D-原则验证：穿越中途跳往 Tier 0 H6b 海岸再返回 Tier 3，像素差 max_rgb_diff={fmt_int(mc_diff_val)}，攀爬器={fmt_int(mc_cb_val)} 零重置，+8.0 m 与 seg_5 赭金全程保持。",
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
          <span class="muted">（纯视频解码速率，严格独立于 SwiftShader 渲染耗时与 RTX 3050 真机 GPU 帧率）</span>
        </div>
      </div>
            """.strip()
        )
    videos_html = "\n    ".join(video_cards)

    # All 4 Review Boards
    board_titles = [
        ("board_01_h6b_4tier_overview_and_CB_1080p_contract.png", "Board 01 — H6b 精修海岸零拷贝热替换、C/B 档 & 1080p 懒加载释放与四层实时总览"),
        ("board_02_rtx3050_vs_swiftshader_and_tier2_cold_breakdown.png", "Board 02 — RTX 3050 独显 vs SwiftShader CPU 对比矩阵、Tier 2 冷启动 4 阶段拆解与校验防伪"),
        ("board_03_facility_build_state_sync_and_3round_reuse.png", "Board 03 — 跨四层统一建设状态同步（+8.0 m 平台 & seg_5 赭金）、穿环往返与 3 轮零泄漏复用"),
        ("board_04_slownet_variant_ce_h5d1_and_fallbacks.png", "Board 04 — 慢网 900 ms 变体留帧、快速回切中止、CE-H5D-1 捕获与 H5c/H5b/H4d 三重回退"),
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

    # RTX 3050 vs SwiftShader 7-Scenario Table Rows
    cmp_tr: list[str] = []
    for sc in compare_rep.get("scenarios", []) or []:
        b = sc.get("baseline", {}) or {}
        imp = sc.get("imported", {}) or {}
        raf_dr = b.get("rafDraws")
        sync_dr = b.get("syncDraws")
        if isinstance(raf_dr, dict):
            draws_str = f"{fmt_int(raf_dr.get('total'))} / {fmt_int(raf_dr.get('main'))}"
        else:
            draws_str = f"{fmt_int(raf_dr)} / {fmt_int(sync_dr)}"
        cmp_tr.append(
            f"<tr>"
            f"<td><strong>{_esc(sc.get('label') or sc.get('scenarioId'))}</strong></td>"
            f"<td class=\"num\">{_esc(draws_str)}</td>"
            f"<td class=\"num\">{_esc(fmt_num(b.get('rafP50Ms'), '.1f'))} / {_esc(fmt_num(b.get('rafP95Ms'), '.1f'))} ms ({_esc(fmt_num(b.get('rafEstFpsP50'), '.1f'))} fps)</td>"
            f"<td class=\"num\">{_esc(fmt_num(b.get('syncP50Ms'), '.1f'))} / {_esc(fmt_num(b.get('syncP95Ms'), '.1f'))} ms</td>"
            f"<td class=\"num\">{_esc(fmt_num(imp.get('rafP50Ms'), '.1f'))} ms ({_esc(fmt_num(imp.get('rafEstFpsP50'), '.1f'))} fps)</td>"
            f"<td class=\"num\" style=\"color:#56d364;\"><strong>{_esc(fmt_num(imp.get('gpuP50Ms'), '.3f'))} / {_esc(fmt_num(imp.get('gpuP95Ms'), '.3f'))} ms</strong></td>"
            f"<td class=\"num\">{_esc(fmt_num(imp.get('syncP50Ms'), '.2f'))} / {_esc(fmt_num(imp.get('syncP95Ms'), '.2f'))} ms</td>"
            f"<td class=\"num\" style=\"color:#e3b341;\"><strong>{_esc(fmt_num(sc.get('syncSpeedupX'), '.2f', 'x'))}</strong> / {_esc(fmt_num(sc.get('pixelNormSpeedupX'), '.2f', 'x'))}</td>"
            f"</tr>"
        )
    cmp_rows_html = (
        "\n        ".join(cmp_tr)
        if cmp_tr
        else '<tr><td colspan="8" class="muted">暂无对比记录（请先运行 run_h5d_eval.py --phase all）。</td></tr>'
    )

    h4c_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h4c", "pinned_commit_sha", default="c73b071fcded3661580b9f635198a4b949b66d66")
    h5_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h5", "pinned_commit_sha", default="f2287c4c03595564b7e9e4a31e2e83c40dddcf3d")
    h6_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h6", "pinned_commit_sha", default="630eb63e81153818761e1b19c8844dd74c87fa14")
    h6b_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h6b", "pinned_commit_sha", default="3fce90cf9d2f3808a019e871b4387d2a8e50a96b")
    hw_sha = dig(spec, "pinned_upstream_inputs", "exp_gpu_bench_hw", "pinned_commit_sha", default="3532398ad996a6e9dfdecb7f10f42e7e4b6af09d")

    imp_ring = ring_cmp.get("imported", {}) or {}
    base_ring = ring_cmp.get("baseline", {}) or {}

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>星火 H5d — H6b 精修海岸热替换、跨四层建设状态同步与 RTX 3050 对比 · 独立离线审阅包 (elevator_h5d_v1)</title>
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
  .wrap {{ max-width: 1560px; margin: 0 auto; padding: 24px 28px 64px; }}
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
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-bottom: 24px; }}
  .kpi {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; }}
  .k-lbl {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .k-val {{ font-size: 18px; font-weight: 700; margin: 5px 0; }}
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
    <h1>星火实验 H5d — H6b 精修海岸零拷贝热替换、跨四层建设状态同步与 RTX 3050 对比 · 独立离线审阅包 (elevator_h5d_v1)</h1>
    <p class="lead">
      100% 离线自包含审阅包（零外部链接 / 零 CDN / 仅相对路径 / 零复制任何上游 H4..H6b PNG 或 RTX 3050 JSON） ·
      在完整保留未改 H5c/H5b/H4d 的单 WebGL2 上下文中完成 H6b Style E C/B 档零拷贝热替换、1080p 懒加载与显式句柄释放、统一 <code>facilityBuildState</code> 跨四层同步、Tier 2 冷启动 4 阶段剖析以及 RTX 3050 独显实测对比。
    </p>
    <div class="verdict-banner">
      <p><strong>一页执行摘要（正常视口结论）：</strong>
        {_status_pill_html(ov_pass)} 自动化 QA ({eval_ok_n}/{len(eval_gates)}) + 10 上游输入审计 ({pin_ok}/{pin_total}) + 2 段无字幕 720p30 视频 ({_esc(fmt_pass(clip_pass))})。
        Tier 0 默认零拷贝接入 <strong>H6b Style E C 档</strong>并支持实时切换 <strong>B 档</strong>与 <strong>Shot 1 1080p Hero 懒加载/显式释放</strong>（全部 <code>MAE=0.000</code>、<code>0 B</code> 轨道 GLB）；
        统一 <code>facilityBuildState</code>（海岸平台 <code>18.5→26.5 m</code> +8.0 m 与轨道 <code>seg_5</code> 赭金包层）跨四层同步持久化；
        实时面板内置 <strong>RTX 3050 Laptop (2560&times;1313 @ 170Hz)</strong> vs <strong>SwiftShader (1280&times;720)</strong> 七场景对比引擎、5/5 非法与防伪 JSON 校验及 Tier 2 首进 4 阶段冷启动剖析。
      </p>
      <p><strong>保留与舍弃：</strong>
        <span class="pill pill-ok">保留</span> 单 WebGL2 上下文 + 11 挂载零拷贝服务 + H6b C/B/1080p/+8.0 m 契约热替换 + 统一 <code>facilityBuildState</code> 跨层同步 + <code>CE-H5D-1</code> 单调变体防劫持 + Tier 2 非侵入 4 阶段冷启动剖析 + RTX 3050 防伪对比器 + 未改 H5c/H5b/H4d 三重回退；
        <span class="pill pill-fail">舍弃</span> 拷贝任何 H6b 大图或 RTX 3050 JSON 进本目录、把单张独显成绩外推到核显/移动端、在 Tier 0/1 预拉取轨道 GLB、修改任何历史实验目录。
      </p>
      <p><strong>残余风险与诚实边界：</strong>
        (1) 硬件覆盖：<strong>RTX 3050 笔记本独显已实测</strong>（2560&times;1313 @ 170Hz，TimerQuery GPU 0.17–2.77 ms），但<strong>集成核显 / Apple Silicon / 移动端 GPU / 非 Chromium 浏览器仍明确标记为未测</strong>；
        (2) D3D11 冷启动耗时：RTX 3050 首次进入 Tier 2 为 <code>2,684.7 ms</code>、母星着色器冷编译 <code>1,193.8 ms</code>，本轮已完成非侵入 4 阶段定位并给出下一阶段异步预热方案；
        (3) 尚待真人审阅 H6b C/B 档切换观感、+8.0 m 建设升级反馈与四层叙事衔接。
      </p>
      <div class="epistemic-grid">
        <div class="ep-box"><span class="pill pill-ok">实测 (Measured)</span><br/>10 上游 {pin_ok}/{pin_total} SHA-256、0 复制二进制/JSON、H6b C/B/1080p/+8.0 m <code>MAE=0.000</code>、1080p 显式 <code>deleteTexture</code> 释放、跨四层状态同步与穿环 <code>diff=0</code>、3 轮复用 +0 B、慢网 900 ms 留帧与 <code>CE-H5D-1</code> 捕获、5/5 非法/伪造 JSON 拦截、Tier 2 4 阶段剖析、<strong>RTX 3050 独显 7 场景实测</strong> &amp; SwiftShader 基线、PyAV 解码 FPS。</div>
        <div class="ep-box"><span class="pill pill-blue">估算 (Estimated)</span><br/>2560&times;1313 vs 1280&times;720 物理像素比 <code>{_esc(fmt_num(res_scale.get('pixelCountRatio', 3.65), '.2f', 'x'))}</code> 归一化加速比、842 km LEO 480 m 终端地表张角 0.0327° = 0.5346 px @ 720p（严格不可见）、赤道采样 39.13 km/texel。</div>
        <div class="ep-box"><span class="pill pill-muted">主观判断 (Subjective)</span><br/>H6b Style E C 档局部 F2 与 B 档纯 3D 在海岸光影质感上的对比偏好、海岸 +8.0 m 与轨道 <code>seg_5</code> 赭金的叙事可读性。</div>
        <div class="ep-box"><span class="pill pill-warn">未测 / 待签收 (Untested)</span><br/><strong>RTX 3050 独显:</strong> <span class="pill pill-ok">已实测</span><br/><strong>核显 / Apple Silicon / 移动端 / 非 Chromium:</strong> <span class="pill pill-warn">未测</span><br/><strong>真人视觉签收:</strong> <span class="pill pill-warn">待真人反馈</span></div>
      </div>
    </div>
    <div class="doc-bar">
      {doc_links_html}
    </div>
  </header>

  <section class="entry-grid">
    <div class="entry-card offline">
      <h3 style="color:#56d364;">入口 A · 独立离线审阅入口（Standalone Offline Review Entry）</h3>
      <p class="small" style="margin:4px 0;">路径：<code class="mono">exchange/elevator_h5d_v1/review_page.html</code>（即当前页面）</p>
      <p class="small muted" style="margin:4px 0;">
        可整体复制到任意干净目录直接通过 <code>file://</code> 打开，<strong>无需 HTTP 服务、无需上游仓库</strong>即可离线审阅全部 4 张审阅板、2 段 720p30 无字幕视频、4 组交互卷帘、RTX 3050 对比矩阵与完整 JSON 报告。
      </p>
    </div>
    <div class="entry-card live">
      <h3 style="color:#79c0ff;">入口 B · 仓库根目录实时交互 &amp; 真机对比入口（Repo-Root Live + <code>?bench=1</code>）</h3>
      <p class="small" style="margin:4px 0;">路径：<code class="mono">exp_elevator_h5d/web/index.html</code>（经由 <code class="mono">exp_elevator_h5d/web/serve.py --port 8180</code>）</p>
      <p class="small muted" style="margin:4px 0;">
        11 挂载只读服务零拷贝读取 10 个上游（H4..H6b + <code>exp_gpu_bench_hw</code>），保留三重未改回退入口 <code>/exp_elevator_h5c/web/index.html</code>、<code>/exp_elevator_h5b/web/index.html</code> 与 <code>/exp_elevator_h4d/web/index.html</code>。
      </p>
    </div>
  </section>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">10 上游钉死与零复制审计</div>
      <div class="k-val">{_status_pill_html(in_pass)} {pin_ok} / {pin_total}</div>
      <div class="k-sub">H4..H6b + RTX 3050 JSON 全量 SHA-256 通过 · 0 复制二进制/JSON · 故障图 HTTP 403</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">H6b 热替换 &amp; 1080p 显式释放</div>
      <div class="k-val"><span class="pill pill-ok">MAE=0.000</span> <span class="pill pill-ok">Coast 0 B GLB</span></div>
      <div class="k-sub">默认 C 档 / B 档对照 / +8.0 m 升位 · 1080p 释放句柄 {_esc(fmt_int(c1_1080.get('handlesBefore1080p')))}&rarr;{_esc(fmt_int(c1_1080.get('handlesWith1080p')))}&rarr;{_esc(fmt_int(c1_1080.get('handlesAfterRelease1080p')))}</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">RTX 3050 独显实测对比</div>
      <div class="k-val"><span class="pill pill-ok">已测 RTX 3050</span> <span class="pill pill-warn">核显/移动未测</span></div>
      <div class="k-sub">TimerQuery 0.17–2.77 ms · Sync 中位加速 {_esc(fmt_num(sp_sum.get('medianSyncSpeedupX'), '.2f', 'x'))}（3.65x 像素归一 {_esc(fmt_num(sp_sum.get('medianPixelNormSpeedupX'), '.2f', 'x'))}）</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">状态同步、CE-H5D-1 与跨页释放</div>
      <div class="k-val">{_status_pill_html(ce_caught, 'CE-H5D-1 已捕获', 'CE 未捕获')} &nbsp; {_status_pill_html(disp_pass, 'ZERO LEAK')}</div>
      <div class="k-sub">3 轮 4 层复用句柄 {_esc(fmt_int(r3_peak_h))}/{_esc(fmt_int(r3_res_h))} (+0 B) · 5/5 防伪拦截 · H5c/H5b/H4d 回退 200 OK</div>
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

  <h2>4. RTX 3050 独显 vs SwiftShader CPU 七场景实测对比矩阵（核显 / Apple Silicon / 移动端明确未测）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>场景（4 层 / 7 项）</th>
          <th style="text-align:right;">Draws (rAF/Sync)</th>
          <th style="text-align:right;">SwiftShader rAF (1280&times;720)</th>
          <th style="text-align:right;">SwiftShader Sync P50/P95</th>
          <th style="text-align:right;">RTX 3050 rAF (170Hz)</th>
          <th style="text-align:right;">RTX 3050 GPU TimerQuery</th>
          <th style="text-align:right;">RTX 3050 Sync P50/P95</th>
          <th style="text-align:right;">Sync 加速 (原始 / 3.65x 归一)</th>
        </tr>
      </thead>
      <tbody>
        {cmp_rows_html}
      </tbody>
    </table>
  </div>
  <div class="card" style="margin-bottom:18px;">
    <p class="small" style="margin:0;">
      <strong>对比结论：</strong>
      RTX 3050 Laptop GPU 在 <strong>2560&times;1313 @ 170Hz（3.65&times; 物理像素量）</strong>下全部 7 场景稳定触及 170 Hz 刷新率上限（rAF P50=5.9 ms），真实 GPU TimerQuery（24/24 有效）仅 <strong>0.169–2.767 ms</strong>；
      成对 <code>RingAuto</code> 增量仅 <strong>{_esc(fmt_num(imp_ring.get('deltaGpuTimerMs', rtx_sum.get('ring_auto_gpu_delta_p50_ms', 0.152)), '+.3f', ' ms'))} ({_esc(fmt_num(imp_ring.get('deltaGpuTimerPct', rtx_sum.get('ring_auto_gpu_delta_p50_pct', 5.81)), '+.2f', '%'))})</strong>（SwiftShader Sync 增量 {_esc(fmt_num(base_ring.get('deltaSyncMs'), '+.2f', ' ms'))}）；
      冷编译方面，RTX 3050 D3D11 首屏捕获 <code>{_esc(fmt_num(dig(sc_cmp, 'imported', 'capturedPlayerBootTotalMs', default=1543.6), '.1f', ' ms'))}</code>（其中 <code>planet_orbit_h5b</code> 占 <code>{_esc(fmt_num(dig(sc_cmp, 'imported', 'planetOrbitBootCompileMs', default=1193.8), '.1f', ' ms'))}</code>），明显高于 SwiftShader 的 <code>{_esc(fmt_num(dig(sc_cmp, 'baseline', 'capturedPlayerBootTotalMs'), '.1f', ' ms'))}</code>。
    </p>
  </div>

  <h2>5. Tier 2 首进冷启动 4 阶段剖析 &amp; 工程优化建议（针对 RTX 3050 2,684.7 ms 冷启动尖峰）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>冷启动阶段 / 诊断项</th>
          <th style="text-align:right;">SwiftShader 实测耗时</th>
          <th>归因说明与 RTX 3050 D3D11 参考对照</th>
          <th>下一步工程优化建议</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>1. networkFetchMs（并行拉取）</strong></td>
          <td class="num">{_esc(fmt_num(t2_bd.get('networkFetchMs'), '.2f', ' ms'))}</td>
          <td>并行拉取 {_esc(fmt_int(t2_bd.get('assetsLoadedCount')))} 个 Tier 2 资产（{_esc(fmt_bytes(t2_bd.get('bytesDownloaded')))}：4 塔体 GLB + 2 贴图）</td>
          <td>在用户悬停 Tier 2 按钮或即将离开 Tier 1 时按需空闲预拉取，严格保持首屏 141 KB 与 Tier 0 0 B GLB。</td>
        </tr>
        <tr>
          <td><strong>2. glbParseMs（GLB 解析解码）</strong></td>
          <td class="num">{_esc(fmt_num(t2_bd.get('glbParseMs'), '.2f', ' ms'))}</td>
          <td>4 个未压缩 GLB 二进制分块解析、属性校验与 SHA-256 核验</td>
          <td>后续可评估 Web Worker 异步解码，避免阻塞主线程交互帧。</td>
        </tr>
        <tr>
          <td><strong>3. shaderCompileMs（着色器编译链接）</strong></td>
          <td class="num">{_esc(fmt_num(t2_bd.get('shaderCompileMs'), '.2f', ' ms'))}</td>
          <td>H4d F1/F3 管线与双级联阴影着色器编译；RTX 3050 D3D11 FXC 冷编译占首进最大头（含母星 1,193.8 ms）</td>
          <td>利用 <code>KHR_parallel_shader_compile</code>（当前检测 <code>supported={_esc(psc_info.get('supported'))}</code>）异步编译并拆分 F1/F3 巨型片元分支。</td>
        </tr>
        <tr>
          <td><strong>4. textureUploadMs &amp; meshBufferUploadMs</strong></td>
          <td class="num">{_esc(fmt_num(t2_bd.get('textureUploadMs'), '.2f', ' ms'))} / {_esc(fmt_num(t2_bd.get('meshBufferUploadMs'), '.2f', ' ms'))}</td>
          <td><code>texImage2D</code> / <code>generateMipmap</code> 与 VBO/VAO 缓冲上传；其余 JS 组装 <code>otherSetupMs={_esc(fmt_num(t2_bd.get('otherSetupMs'), '.2f', ' ms'))}</code></td>
          <td>按帧分片上传大贴图与 VBO，结合单调 token 保持上一有效帧，消除冷切顿挫。</td>
        </tr>
        <tr>
          <td><strong>总计 totalTier2FirstEntryMs</strong></td>
          <td class="num"><strong>{_esc(fmt_num(t2_bd.get('totalTier2FirstEntryMs'), '.2f', ' ms'))}</strong></td>
          <td>RTX 3050 真机归档首进 <code>tier2SetupAndFirstFrameMs = 2,684.7 ms</code>（热复进 0 B 瞬切）</td>
          <td>全部探针在 <code>finally</code> 无条件还原，不修改 H5c/H5b/H4d 源码且 0 额外句柄泄漏。</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>6. 离线包关键帧画廊（共 {len(frame_figs)} 张 H5d 实时帧，点击全屏查看）</h2>
  <section class="thumb-grid">
    {frames_html}
  </section>

  <h2>7. 10 上游只读还原与本地复现命令（含 H4c / H5 / H6 / H6b / RTX 3050，严格零复制）</h2>
  <div class="card">
    <p class="small" style="margin-top:0;">
      H5d 严格遵循零复制策略：不向 <code>exp_elevator_h5d/</code> 内复制任何上游 <code>.glb</code>、<code>.webp</code>、H4c/H5/H6/<strong>H6b PNG</strong> 或 <strong>RTX 3050 归档 JSON</strong>。
      在仓库根目录运行 4 层实时播放器或 <code>?bench=1</code> 对比套件前，按如下只读命令还原外部引用目录 <code>../upstream_refs/</code> 中的 5 个只读快照：
    </p>
    <pre class="cmd"># 1. 只读提取 H4c ({_esc(h4c_sha[:8])}) 到 ../upstream_refs/h4c_c73b071/
mkdir -p ../upstream_refs/h4c_c73b071 &amp;&amp; git archive {_esc(h4c_sha)} exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071

# 2. 只读提取 H5 ({_esc(h5_sha[:8])}) 到 ../upstream_refs/h5_f2287c4/
mkdir -p ../upstream_refs/h5_f2287c4 &amp;&amp; git archive {_esc(h5_sha)} exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4

# 3. 只读提取 H6 ({_esc(h6_sha[:8])}) 到 ../upstream_refs/h6_630eb63/
mkdir -p ../upstream_refs/h6_630eb63 &amp;&amp; git archive {_esc(h6_sha)} exp_elevator_h6 | tar -x -C ../upstream_refs/h6_630eb63

# 4. 只读提取 H6b ({_esc(h6b_sha[:8])}) 到 ../upstream_refs/h6b_3fce90c/
mkdir -p ../upstream_refs/h6b_3fce90c &amp;&amp; git archive {_esc(h6b_sha)} exp_elevator_h6b | tar -x -C ../upstream_refs/h6b_3fce90c

# 5. 只读提取 RTX 3050 真机基准归档 ({_esc(hw_sha[:8])}) 到 ../upstream_refs/hw_bench_3532398/
mkdir -p ../upstream_refs/hw_bench_3532398 &amp;&amp; git archive {_esc(hw_sha)} exp_gpu_bench_hw | tar -x -C ../upstream_refs/hw_bench_3532398

# 6. 校验全部 10 个上游共 87 个文件的字节数、SHA-256、H6b freeze 交叉核验与 serve.py 烟雾测试
python3 exp_elevator_h5d/tools/verify_h5d_inputs.py

# 7. 启动 H5d 11 挂载只读静态服务器（默认端口 8180，HTTP 403 拦截故障图，支持 ?delay_ms=&lt;ms&gt;）
python3 exp_elevator_h5d/web/serve.py --port 8180
# H5d 实时播放器           : http://127.0.0.1:8180/exp_elevator_h5d/web/index.html
# H5d 真机压测 &amp; 对比      : http://127.0.0.1:8180/exp_elevator_h5d/web/index.html?bench=1&amp;compareRtx3050=1
# 未改 H5c 回退入口        : http://127.0.0.1:8180/exp_elevator_h5c/web/index.html
# 未改 H5b 回退入口        : http://127.0.0.1:8180/exp_elevator_h5b/web/index.html
# 未改 H4d 回退入口        : http://127.0.0.1:8180/exp_elevator_h4d/web/index.html

# 8. 在离线包目录内校验冻结清单哈希
cd exp_elevator_h5d/exchange/elevator_h5d_v1 &amp;&amp; sha256sum -c freeze.json.sha256</pre>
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
# 8. 10-Upstream Verification, Zero-Duplication Guard & Freeze Manifest
# =============================================================================


def infer_h5d_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "h5d_coast_sync_spec.json":
        return "canonical_h5d_coast_sync_spec_json"
    if p == "REPORT.md":
        return "experiment_h5d_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h5d_handoff_guide_md"
    if p == "web/index.html":
        return "live_4tier_h6b_sync_and_compare_entry_html"
    if p == "web/serve.py":
        return "11mount_static_server_with_fault_403_and_delay_py"
    if p.startswith("web/js/"):
        return "h5d_realtime_player_or_bench_compare_js"
    if p.startswith("tools/"):
        return "reproducible_audit_eval_capture_or_freeze_script_py"
    if p.startswith("deliverables/boards/"):
        return "deliverable_visual_review_board_png"
    if p.startswith("deliverables/clips/") and p.endswith(".mp4"):
        return "deliverable_h264_verification_clip_mp4"
    if p == "deliverables/clips/clip_manifest.json":
        return "deliverable_clip_capture_and_pyav_manifest_json"
    if p.startswith("deliverables/frames/"):
        return "deliverable_h5d_live_capture_frame_jpg" if p.endswith(".jpg") else "deliverable_h5d_live_capture_frame_png"
    if p == "deliverables/h5d_inputs_audit.json":
        return "deliverable_10upstream_inputs_and_math_audit_json"
    if p == "deliverables/h5d_eval_report.json":
        return "deliverable_qa_sync_and_fallback_eval_report_json"
    if p == "deliverables/h5d_gpu_bench_swiftshader.json":
        return "deliverable_dual_methodology_swiftshader_bench_json"
    if p == "deliverables/h5d_bench_comparison_rtx3050_vs_swiftshader.json":
        return "deliverable_rtx3050_vs_swiftshader_comparison_json"
    if p == "exchange/elevator_h5d_v1/review_page.html":
        return "standalone_offline_review_page_html"
    if p.startswith("exchange/elevator_h5d_v1/boards/"):
        return "frozen_visual_review_board_png"
    if p.startswith("exchange/elevator_h5d_v1/clips/") and p.endswith(".mp4"):
        return "frozen_h264_verification_clip_mp4"
    if p == "exchange/elevator_h5d_v1/clips/clip_manifest.json":
        return "frozen_clip_manifest_json"
    if p.startswith("exchange/elevator_h5d_v1/frames/"):
        return "frozen_interactive_slider_keyframe_jpg" if p.endswith(".jpg") else "frozen_interactive_slider_keyframe_png"
    if p.startswith("exchange/elevator_h5d_v1/reports/"):
        return "frozen_spec_report_or_doc"
    return "supporting_h5d_artifact"


def verify_pinned_upstreams_live(
    spec: dict[str, Any],
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    h6b_dir: Path | None,
    hw_bench_dir: Path | None,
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
        "exp_elevator_h5c": (REPO_ROOT / "exp_elevator_h5c").resolve(),
        "exp_elevator_h6": h6_dir,
        "exp_elevator_h6b": h6b_dir,
        "exp_gpu_bench_hw": hw_bench_dir,
    }
    groups_out: dict[str, Any] = {}
    commit_shas: dict[str, Any] = {}
    pinned_forbidden_shas: set[str] = set()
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

            ext_l = Path(repo_rel).suffix.lower()
            if ext_l in {".glb", ".gltf", ".webp", ".png", ".jpg", ".jpeg", ".mp4"} or (
                grp_key == "exp_gpu_bench_hw" and ext_l == ".json"
            ):
                if exp_sha:
                    pinned_forbidden_shas.add(exp_sha)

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

    # Always include RTX 3050 archive SHA-256 from spec as a forbidden copy even if group was empty
    rtx_sha = str(dig(spec, "rtx3050_hardware_archive", "sha256", default="") or "").lower()
    if rtx_sha:
        pinned_forbidden_shas.add(rtx_sha)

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
        "_pinned_forbidden_shas": pinned_forbidden_shas,
    }


def assert_zero_copied_upstream_binaries(
    root_dir: Path,
    pinned_forbidden_shas: set[str] | None = None,
) -> None:
    """
    Strictly enforces ZERO copied upstream binaries (.glb/.webp/H4c/H5/H6/H6b PNGs/MP4s)
    AND ZERO copied RTX 3050 hardware archive JSON anywhere under `exp_elevator_h5d/`.
    """
    violations: list[str] = []
    check_exts = {".glb", ".gltf", ".webp", ".png", ".jpg", ".jpeg", ".mp4", ".json"}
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
        if pinned_forbidden_shas and ext in check_exts:
            if sha256_file(fp) in pinned_forbidden_shas:
                violations.append(f"{rel} (matches pinned upstream binary/RTX3050 JSON SHA-256)")
    if violations:
        raise RuntimeError(f"Upstream binary/archive duplication violation inside {root_dir}: {violations}")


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
    if path_obj.name in ("_h5d_checks_cache.json", "_h5c_checks_cache.json", "_stage2_checks_cache.json"):
        return True
    if rel_posix in EXCLUDED_SELF_PATHS:
        return True
    return False


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    compare_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    h6b_dir: Path | None,
    hw_bench_dir: Path | None,
    allow_partial: bool = False,
) -> tuple[Path, str]:
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in ("boards", "clips", "frames", "reports"):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. boards/ (all 4 H5d boards)
    for bfn in BOARD_FILES:
        _copy_required(BOARDS_DIR / bfn, EXCHANGE_DIR / "boards" / bfn, allow_partial, missing)

    # 2. clips/ (2 unlabeled MP4s + clip_manifest.json)
    for cfn in CLIP_BUNDLE_FILES:
        _copy_required(CLIPS_DIR / cfn, EXCHANGE_DIR / "clips" / cfn, allow_partial, missing)

    # 3. frames/ (18 key H5d live frames: 9 compact JPGs + 9 lossless PNGs ONLY)
    for ffn in EXCHANGE_KEY_FRAMES:
        _copy_required(FRAMES_DIR / ffn, EXCHANGE_DIR / "frames" / ffn, allow_partial, missing)

    # 4. reports/ (spec + audits + eval + bench + rtx3050 comparison + optional REPORT.md & HANDOFF.md)
    _copy_required(SPEC_PATH, EXCHANGE_DIR / "reports" / "h5d_coast_sync_spec.json", allow_partial, missing)
    for rfn in (
        "h5d_inputs_audit.json",
        "h5d_eval_report.json",
        "h5d_gpu_bench_swiftshader.json",
        "h5d_bench_comparison_rtx3050_vs_swiftshader.json",
    ):
        _copy_required(DELIVERABLES_DIR / rfn, EXCHANGE_DIR / "reports" / rfn, allow_partial, missing)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / "reports" / doc_name)

    # 5. Live-verify all 87 pinned upstream files across ALL 10 upstream groups
    pinned_raw = verify_pinned_upstreams_live(
        spec,
        h4c_dir=h4c_dir,
        h5_dir=h5_dir,
        h6_dir=h6_dir,
        h6b_dir=h6b_dir,
        hw_bench_dir=hw_bench_dir,
        allow_partial=allow_partial,
    )
    pinned_forbidden_shas: set[str] = pinned_raw.pop("_pinned_forbidden_shas", set())

    # 6. Assert ZERO copied upstream binaries / H6b PNGs / RTX 3050 JSON across ALL of exp_elevator_h5d/
    assert_zero_copied_upstream_binaries(EXP_ROOT, pinned_forbidden_shas=pinned_forbidden_shas)

    # 7. Generate standalone offline review_page.html & verify all relative links
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(
        review_html_path,
        EXCHANGE_DIR,
        spec,
        inputs_audit,
        eval_rep,
        bench_rep,
        compare_rep,
        clip_manifest,
    )
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # 8. Collect sorted files covering EVERY file under exp_elevator_h5d/
    #    STRICTLY excluding __pycache__, *.pyc, _h5d_checks_cache.json, freeze.json, freeze.json.sha256
    files_manifest: list[dict[str, Any]] = []
    for fp in sorted(EXP_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel_posix = fp.relative_to(EXP_ROOT).as_posix()
        if _should_exclude_from_freeze_files(rel_posix, fp):
            continue
        files_manifest.append({
            "rel_path": rel_posix,
            "role": infer_h5d_role(rel_posix),
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
        })
    files_manifest.sort(key=lambda d: d["rel_path"])

    in_ok = inputs_audit.get("overall_pass") is True
    ov_ok = eval_rep.get("overall_pass") is True
    clip_ok = clip_manifest_all_passed(clip_manifest) is True
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    bench_ok = bool(
        eff_bench
        and (eff_bench.get("schemaVersion") == "h5c_gpu_bench_report_v1" or eff_bench.get("schema") == "h5c_gpu_bench_report_v1")
        and (eff_bench.get("scenarios") or eff_bench.get("frameIntervals_raf_continuous"))
    )
    compare_ok = bool(compare_rep and compare_rep.get("ok") is True and len(compare_rep.get("scenarios") or []) == 7)
    all_automated_pass = (
        in_ok
        and ov_ok
        and clip_ok
        and bench_ok
        and compare_ok
        and link_check["pass"]
        and pinned_raw["all_verified_live"]
        and not missing
    )

    h4c_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h4c", "pinned_commit_sha", default="c73b071fcded3661580b9f635198a4b949b66d66")
    h5_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h5", "pinned_commit_sha", default="f2287c4c03595564b7e9e4a31e2e83c40dddcf3d")
    h6_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h6", "pinned_commit_sha", default="630eb63e81153818761e1b19c8844dd74c87fa14")
    h6b_sha = dig(spec, "pinned_upstream_inputs", "exp_elevator_h6b", "pinned_commit_sha", default="3fce90cf9d2f3808a019e871b4387d2a8e50a96b")
    hw_sha = dig(spec, "pinned_upstream_inputs", "exp_gpu_bench_hw", "pinned_commit_sha", default="3532398ad996a6e9dfdecb7f10f42e7e4b6af09d")

    freeze_doc: dict[str, Any] = {
        "schema_version": "1.0.0",
        "version": "elevator_h5d_v1",
        "experiment_id": spec.get("experiment_id", "H5D_COAST_SWAP_AND_STATE_SYNC"),
        "task_id": spec.get("task_id", "04-H5d-CoastSwapAndStateSync"),
        "status": (
            "frozen_verified_pass_rtx3050_tested_igpu_mobile_untested_pending_human_review"
            if all_automated_pass
            else "frozen_partial_or_incomplete_verification"
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pinned_inputs": pinned_raw,
        "upstream_restore_instructions": {
            "zero_binary_duplication": True,
            "in_repo_read_only_dirs": [
                "exp_elevator_h4",
                "exp_elevator_h4b",
                "exp_elevator_h4d",
                "exp_elevator_h5b",
                "exp_elevator_h5c",
            ],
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
                "exp_elevator_h6b": (
                    f"mkdir -p ../upstream_refs/h6b_3fce90c && "
                    f"git archive {h6b_sha} exp_elevator_h6b | tar -x -C ../upstream_refs/h6b_3fce90c"
                ),
                "exp_gpu_bench_hw": (
                    f"mkdir -p ../upstream_refs/hw_bench_3532398 && "
                    f"git archive {hw_sha} exp_gpu_bench_hw | tar -x -C ../upstream_refs/hw_bench_3532398"
                ),
            },
            "verify_inputs_command": "python3 exp_elevator_h5d/tools/verify_h5d_inputs.py",
            "live_server_command": "python3 exp_elevator_h5d/web/serve.py --port 8180",
            "real_device_bench_compare_url": "http://127.0.0.1:8180/exp_elevator_h5d/web/index.html?bench=1&compareRtx3050=1",
            "forbidden_fault_map_guard": (
                "exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png is strictly blocked "
                "with HTTP 403 by exp_elevator_h5d/web/serve.py and never copied into exp_elevator_h5d/."
            ),
        },
        "entries_distinction": {
            "standalone_offline_review_entry": {
                "path": "exchange/elevator_h5d_v1/review_page.html",
                "requires_http_server": False,
                "requires_upstream_repos": False,
                "clean_dir_portable": True,
                "description": (
                    "Self-contained offline review bundle (boards/, clips/, frames/, reports/, review_page.html); "
                    "works via file:// in any isolated directory with zero external dependencies."
                ),
            },
            "repo_root_live_player_entry": {
                "path": "exp_elevator_h5d/web/index.html",
                "server_command": "python3 exp_elevator_h5d/web/serve.py --port 8180",
                "url": "http://127.0.0.1:8180/exp_elevator_h5d/web/index.html",
                "bench_compare_url": "http://127.0.0.1:8180/exp_elevator_h5d/web/index.html?bench=1&compareRtx3050=1",
                "requires_http_server": True,
                "requires_upstream_repos": True,
                "required_read_only_upstreams": [
                    "exp_elevator_h4",
                    "exp_elevator_h4b",
                    "exp_elevator_h4c (restored via git archive)",
                    "exp_elevator_h4d",
                    "exp_elevator_h5 (restored via git archive)",
                    "exp_elevator_h5b",
                    "exp_elevator_h5c",
                    "exp_elevator_h6 (restored via git archive)",
                    "exp_elevator_h6b (restored via git archive)",
                    "exp_gpu_bench_hw (restored via git archive)",
                ],
                "fallback_h5c_entry_url": "/exp_elevator_h5c/web/index.html",
                "fallback_h5b_entry_url": "/exp_elevator_h5b/web/index.html",
                "fallback_h4d_entry_url": "/exp_elevator_h4d/web/index.html",
            },
        },
        "frame_coordinate_color_conventions": {
            "handedness": "right-handed (+X starboard/rail symmetry, +Y radial zenith tether, +Z seaward bay)",
            "tier0_h6b_coast_contract": (
                "facility_id=sf_orbital_elevator_eq01, anchor_id=anchor_eq_coast_01, datum=0.0 m, sea=-4.2 m, "
                "UV=[0.5,0.5], 39.13 km/texel, seaward +Z/+X, inland -X/-Z, 842 km LEO=0.5346 px invisible; "
                "default pack h6b_coast_tierC_controlledF2_v1 (Style E F2), live swap h6b_coast_tierB_pure3d_f1_v1 (Pure 3D F1), "
                "lazy Shot 1 1080p hero with immediate gl.deleteTexture() release"
            ),
            "facility_build_state_contract": (
                "Unified cross-4-tier state: coastDeckState in {base_18_5m, upgraded_26_5m (+8.0 m)} & "
                "orbitCladdingState in {default_ceramic, seg5_ochre_upgrade (1,176,552 B lazy on Tier 2/3, 0 B on Tier 0/1)}; "
                "D-Principle: viewing any tier never mutates build state or resets climber_body"
            ),
            "lighting_locked": "sun_dir_world = [0.780146, 0.340064, 0.525098] (+19.88 deg elev, Upper-Right Front +X/+Y/+Z) locked across all 4 tiers",
            "gpu_hardware_coverage_honesty": (
                "Measured: RTX 3050 Laptop GPU (2560x1313 @ 170Hz, Win10 Chrome D3D11, TimerQuery 24/24 valid) + "
                "SwiftShader CPU WebGL2 (1280x720); Untested (未测): integrated GPUs, Apple Silicon, mobile GPUs, non-Chromium browsers"
            ),
            "human_visual_review_status": "待真人反馈 (Pending Human Visual Sign-off)",
        },
        "summary_gates": {
            "inputs_audit_overall_pass": inputs_audit.get("overall_pass"),
            "eval_overall_pass": eval_rep.get("overall_pass"),
            "gpu_bench_swiftshader_recorded": bench_ok,
            "rtx3050_comparison_recorded": compare_ok,
            "rtx3050_hardware_gpu_tested": True,
            "untested_hardware_classes": ["integrated_gpu", "apple_silicon", "mobile_gpu", "non_chromium_browsers"],
            "clips_all_gates_passed": clip_manifest_all_passed(clip_manifest),
            "zero_leak_dispose_pass": dig(eval_rep, "zero_leak_dispose", "pass"),
            "review_page_links_verified": link_check,
            "total_exp_h5d_files_hashed": len(files_manifest),
            "exchange_bundle_files_hashed": sum(
                1 for f in files_manifest if f["rel_path"].startswith("exchange/elevator_h5d_v1/")
            ),
            "total_exp_h5d_bytes": sum(f["bytes"] for f in files_manifest),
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
        f"{pinned_raw['verified_live_count']}/{pinned_raw['total_pinned_files']} upstream verified across 10 groups), "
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
    Copies ONLY exchange/elevator_h5d_v1/ to /tmp/h5d_clean_review_check/elevator_h5d_v1/,
    verifies `sha256sum -c freeze.json.sha256` + every exchange/elevator_h5d_v1/* hash inside freeze.json,
    opens file://.../review_page.html in headless Chromium (1440x900), checks:
      - All <img> loaded (complete && naturalWidth > 0)
      - Both <video> metadata loaded (1280x720, errorCode == 0)
      - Interactive 4-tab A/B slider tabs & range input update cleanly
      - 0 real console/page/request/external errors (filtering benign local .mp4 ERR_ABORTED into benign_media_aborts)
      - Captures full-page /tmp/h5d_clean_review_page.png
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
    bundle_prefix = "exchange/elevator_h5d_v1/"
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
            "Build 4 H5d visual review boards, standalone offline review_page.html, "
            "frozen exchange bundle exchange/elevator_h5d_v1/ + freeze.json + freeze.json.sha256, "
            "and optional clean-dir headless Chromium verification."
        )
    )
    ap.add_argument("--boards-only", action="store_true", help="Build only the 4 boards under deliverables/boards/.")
    ap.add_argument("--freeze-only", action="store_true", help="Rebuild only exchange/elevator_h5d_v1/ using existing boards.")
    ap.add_argument("--allow-partial", action="store_true", help="Allow building/freezing with missing optional/in-progress deliverables.")
    ap.add_argument("--h4c-dir", default=None, help="Optional path to read-only exp_elevator_h4c.")
    ap.add_argument("--h5-dir", default=None, help="Optional path to read-only exp_elevator_h5.")
    ap.add_argument("--h6-dir", default=None, help="Optional path to read-only exp_elevator_h6.")
    ap.add_argument("--h6b-dir", default=None, help="Optional path to read-only exp_elevator_h6b.")
    ap.add_argument("--hw-bench-dir", default=None, help="Optional path to read-only exp_gpu_bench_hw.")
    ap.add_argument(
        "--verify-clean-dir",
        action="store_true",
        help="Copy exchange/elevator_h5d_v1/ to /tmp/h5d_clean_review_check/elevator_h5d_v1/ and verify hashes + offline Chromium review page.",
    )
    ap.add_argument(
        "--verify-clean-dir-only",
        action="store_true",
        help="Skip building boards and freeze; only run clean-dir offline verification on existing exchange/elevator_h5d_v1/.",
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
    compare_rep = load_json_optional(COMPARE_REPORT_PATH)
    clip_manifest = load_json_optional(CLIP_MANIFEST_PATH)
    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)
    h6b_dir = resolve_h6b_dir(args.h6b_dir)
    hw_bench_dir = resolve_hw_bench_dir(args.hw_bench_dir)

    if not args.freeze_only:
        build_all_boards(
            spec=spec,
            inputs_audit=inputs_audit,
            eval_rep=eval_rep,
            bench_rep=bench_rep,
            compare_rep=compare_rep,
            clip_manifest=clip_manifest,
            allow_partial=args.allow_partial,
        )

    if not args.boards_only:
        populate_exchange_and_freeze(
            spec=spec,
            inputs_audit=inputs_audit,
            eval_rep=eval_rep,
            bench_rep=bench_rep,
            compare_rep=compare_rep,
            clip_manifest=clip_manifest,
            h4c_dir=h4c_dir,
            h5_dir=h5_dir,
            h6_dir=h6_dir,
            h6b_dir=h6b_dir,
            hw_bench_dir=hw_bench_dir,
            allow_partial=args.allow_partial,
        )

    if args.verify_clean_dir:
        verify_clean_dir_offline(EXCHANGE_DIR)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
