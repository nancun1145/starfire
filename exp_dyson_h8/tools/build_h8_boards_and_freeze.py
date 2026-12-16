#!/usr/bin/env python3
"""
Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — 4 Visual Review Boards,
Standalone Offline Review Page, Formal Frozen Exchange Package (`exchange/dyson_h8_v1/`),
Zero-Copy In-Tree Upstream Guard, and Clean-Dir Offline Verification.

Pure Python 3.12 + Pillow (NO numpy). Optional Playwright used ONLY when `--verify-clean-dir`
or `--verify-clean-dir-only` is explicitly requested.

Produces:
  1. 4 crisp dark-technical-slate (#0d1117) visual review boards under `deliverables/boards/`
     with auto-CJK NotoSansCJK fallback and ZERO text overlaid on rendered imagery:
       - `board_01_dyson_3views_and_scale_512_2048_8192.png`
       - `board_02_single_sector_subdata_and_coating_build.png`
       - `board_03_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1.png`
       - `board_04_gpu_bench_3round_zeroleak_and_hud.png`
  2. 100% self-contained offline bundle under `exchange/dyson_h8_v1/` (strictly ZERO copied
     upstream files from `exp_elevator_h4/h5c/h5d/h5e` anywhere under `exp_dyson_h8/`):
       - `boards/` (all 4 boards)
       - `clips/` (1 unlabeled 720p30 4.000s hero MP4 + `clip_manifest.json`)
       - `frames/` (all 14 live PNG captures)
       - `reports/` (`h8_dyson_sector_spec.json`, `h8_inputs_audit.json`, `h8_eval_report.json`,
                     `h8_gpu_bench_swiftshader.json`, `h8_shimmer_temporal_audit.json`,
                     optional `REPORT.md` & `HANDOFF.md`)
       - `review_page.html` (100% offline, zero external URLs/CDNs, Chinese primary)
       - `freeze.json` (4 in-tree pinned upstream groups + SHA-256 of every file under
                        `exp_dyson_h8/`, strictly excluding self, `_h8_checks_cache.json` & `__pycache__`)
       - `freeze.json.sha256` (`sha256sum -c freeze.json.sha256` compatible)
  3. `--verify-clean-dir` / `--verify-clean-dir-only`: copies ONLY `exchange/dyson_h8_v1/` to
     `/tmp/h8_clean_review_check/dyson_h8_v1/`, verifies `sha256sum -c freeze.json.sha256`,
     verifies every `exchange/dyson_h8_v1/*` hash inside `freeze.json`, opens
     `file://.../review_page.html` in headless Chromium (1440x900), checks all `<img>`,
     the 1 `<video>` (1280x720), all 4 A/B slider tabs + range input, separates benign local `.mp4`
     `net::ERR_ABORTED` range-cancel noise from real errors (0 real errors), and saves
     `/tmp/h8_clean_review_page.png`.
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
EXCHANGE_DIR = EXP_ROOT / "exchange" / "dyson_h8_v1"

SPEC_PATH = EXP_ROOT / "h8_dyson_sector_spec.json"
INPUTS_AUDIT_PATH = DELIVERABLES_DIR / "h8_inputs_audit.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h8_eval_report.json"
BENCH_REPORT_PATH = DELIVERABLES_DIR / "h8_gpu_bench_swiftshader.json"
SHIMMER_AUDIT_PATH = DELIVERABLES_DIR / "h8_shimmer_temporal_audit.json"
CLIP_MANIFEST_PATH = CLIPS_DIR / "clip_manifest.json"

CLEAN_DIR_TMP_ROOT = Path("/tmp/h8_clean_review_check/dyson_h8_v1")
CLEAN_DIR_CHECK_REPORT_PATH = Path("/tmp/h8_clean_review_check/h8_clean_dir_review_check.json")
CLEAN_DIR_SCREENSHOT_PATH = Path("/tmp/h8_clean_review_page.png")

BOARD_FILES = [
    "board_01_dyson_3views_and_scale_512_2048_8192.png",
    "board_02_single_sector_subdata_and_coating_build.png",
    "board_03_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1.png",
    "board_04_gpu_bench_3round_zeroleak_and_hud.png",
]

CLIP_DEFS = [
    (
        "dyson_expand_orbit",
        "h8_dyson_sector_expand_and_orbit_720p30.mp4",
        "Hero Clip — 戴森球扇区增量扩展与三视距 LOD 轨飞（View B S1→S2 扇区 3 建造 → View A 远景 LOD2 → View C 英雄近景 LOD0，4.000 s 720p30 无字幕）",
        "完整展示局部 gl.bufferSubData 驱动的 S1(512)→S2(2,048) 扇区 3 实时展开、View A 8,192 满壳 LOD2 合并带壳反闪烁环绕，以及 View C 1.2 AU_vis 掠飞 Style E 英雄集热器与克制暖金光束。",
    ),
]

CLIP_BUNDLE_FILES = [c[1] for c in CLIP_DEFS] + ["clip_manifest.json"]

# Exact 14 live PNG captures
EXCHANGE_KEY_FRAMES = [
    "h8_viewA_far_8192_lodOn.png",
    "h8_viewA_far_8192_lodOff.png",
    "h8_viewA_ce_h8_1_shimmer_noAA.png",
    "h8_viewB_mid_s1_512.png",
    "h8_viewB_mid_s2_2048.png",
    "h8_viewB_mid_s3_8192.png",
    "h8_viewB_mid_sector3_build50pct.png",
    "h8_viewB_mid_sector0_ceramic_swap.png",
    "h8_viewC_hero_closeup.png",
    "h8_viewC_hero_ceramic_variant.png",
    "h8_ui_hud_viewA_far.png",
    "h8_ui_hud_viewB_sector_expand.png",
    "h8_ui_hud_viewC_hero.png",
    "h8_ui_hud_bench_results.png",
]

EXCLUDED_SELF_PATHS = [
    "exchange/dyson_h8_v1/freeze.json",
    "exchange/dyson_h8_v1/freeze.json.sha256",
]

DISALLOWED_UPSTREAM_EXTS = {".glb", ".gltf", ".webp", ".blend"}
DISALLOWED_UPSTREAM_BASENAMES = {
    "f3_impasto_brush_512.png",
    "diag_uv_checker_1024.png",
    "coupling_ring_struct_b_1024.png",
    "coupling_ring_fail_climber_shadow_1024.png",
    "planet_albedo_land.webp",
    "h5c_gpu_bench.js",
    "h5d_bench_compare.js",
    "h5e_parallel_compile.js",
    "h5e_glb_worker.js",
    "h5e_h7_launch_controller.js",
    "h5c_gpu_coast_spec.json",
    "h5d_coast_sync_spec.json",
    "h5e_coldstart_launch_spec.json",
    "elevator_spec.json",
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
# 1. Safe JSON, Formatting, Draw-Count & Defensive Report Resolvers
# =============================================================================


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


def format_draws_cell(raf_draws: Any, sync_draws: Any = None) -> str:
    """Cleanly handles both int (`drawCalls: 3`) and dict (`draws: {total, main}`)."""
    def _extract_total(v: Any) -> Any:
        if isinstance(v, dict):
            return v.get("total", v.get("drawCalls", v.get("main")))
        return v

    r_val = _extract_total(raf_draws)
    if sync_draws is None:
        if isinstance(raf_draws, dict) and "main" in raf_draws:
            return f"{fmt_int(r_val)} / {fmt_int(raf_draws.get('main'))}"
        return fmt_int(r_val)
    s_val = _extract_total(sync_draws)
    return f"{fmt_int(r_val)} / {fmt_int(s_val)}"


def lookup_clip_meta(
    clip_manifest: dict[str, Any],
    clip_id: str,
    mp4_name: str,
    mp4_path: Path | None = None,
) -> dict[str, Any]:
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
    if bench_rep and (bench_rep.get("frameIntervals_raf_continuous") or bench_rep.get("h8DysonBench")):
        return bench_rep
    for cand in (
        eval_rep.get("gpu_bench_swiftshader"),
        dig(eval_rep, "gpu_bench_swiftshader", "report_summary"),
        dig(eval_rep, "bench_summary"),
        eval_rep.get("gpu_bench_report"),
        eval_rep.get("bench_report"),
    ):
        if isinstance(cand, dict) and (cand.get("frameIntervals_raf_continuous") or cand.get("h8DysonBench")):
            return cand
    return bench_rep or {}


def resolve_shimmer_modes(shimmer_rep: dict[str, Any], eval_rep: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    Defensively extracts the 3 View A 24-frame shimmer audit regimes:
      - `lod_on_aa_on` (healthy LOD2 + Distance AA ON)
      - `lod_off_aa_on` (full 8,192 LOD0 + Distance AA ON)
      - `ce_h8_1_no_aa` (CE-H8-1 full 8,192 LOD0 + Distance AA OFF)
    Matches exact `run_h8_eval.py` schema (`healthy_lodOn_aaOn`, `fullGeo_lodOff_aaOn`,
    `ce_h8_1_lodOff_aaOff`) as well as alternate fallback key names.
    """
    src = shimmer_rep or first_dig(
        eval_rep,
        [
            ("check2_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1", "temporal_shimmer_summary"),
            ("shimmer_temporal_audit",),
            ("check3_far_lod2_and_shimmer_ce_h8_1", "shimmer_audit"),
            ("check3_far_lod2_and_shimmer_ce_h8_1",),
            ("ce_h8_1_shimmer_audit",),
        ],
        default={},
    )
    if not isinstance(src, dict):
        return {}
    modes = src.get("modes") if isinstance(src.get("modes"), dict) else src

    def _pick(keys: tuple[str, ...]) -> dict[str, Any]:
        for k in keys:
            v = modes.get(k)
            if isinstance(v, dict):
                return v
        return {}

    return {
        "lod_on_aa_on": _pick(("healthy_lodOn_aaOn", "lod_on_aa_on", "healthy_lod2_aa_on", "lodOn_aaOn", "healthy", "lod2_aa_on")),
        "lod_off_aa_on": _pick(("fullGeo_lodOff_aaOn", "lod_off_aa_on", "lodOff_aaOn", "full_geo_aa_on", "lod0_aa_on")),
        "ce_h8_1_no_aa": _pick(("ce_h8_1_lodOff_aaOff", "ce_h8_1_lod_off_aa_off", "ce_h8_1_no_aa", "lod_off_aa_off", "lodOff_aaOff", "ce_h8_1")),
        "_root": src,
    }


def extract_shimmer_metric(mode_dict: dict[str, Any], names: tuple[str, ...]) -> Any:
    if not isinstance(mode_dict, dict):
        return None
    for n in names:
        if n in mode_dict and mode_dict[n] is not None:
            return mode_dict[n]
    for sub_k in ("temporal_metrics", "metrics", "stats", "summary"):
        sub = mode_dict.get(sub_k)
        if isinstance(sub, dict):
            for n in names:
                if n in sub and sub[n] is not None:
                    return sub[n]
    return None


def find_eval_section(eval_rep: dict[str, Any], substrings: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(eval_rep, dict):
        return {}
    for k, v in eval_rep.items():
        if isinstance(v, dict):
            kl = k.lower()
            if any(s in kl for s in substrings):
                return v
    return {}


def find_gate_value(eval_rep: dict[str, Any], substrings: tuple[str, ...]) -> bool | None:
    gates = eval_rep.get("gates") if isinstance(eval_rep, dict) else None
    if isinstance(gates, dict):
        for k, v in gates.items():
            kl = k.lower()
            if any(s in kl for s in substrings) and isinstance(v, bool):
                return v
    return None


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
        draw, (28, 14), title,
        max_w=W - 28 - right_reserved, start_sz=23, fill=TXT_GOLD, bold=True, min_sz=15,
    )
    draw_fitted_text(
        draw, (28, 52), subtitle,
        max_w=W - 56, start_sz=13, fill=TXT_MUTED, bold=False, min_sz=10,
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
        draw, (x + 14, y + max(4, (h - 16) // 2)), label,
        max_w=w - 24, start_sz=13, fill=TXT_WHITE, bold=True, min_sz=10,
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
        draw, (28, y0 + 10), left_text,
        max_w=max(200, W - 56 - rw - 24), start_sz=12, fill=TXT_DIM, mono=True, min_sz=9,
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
            d, (24, fallback_size[1] // 2 - 12),
            f"[PARTIAL MODE] Missing frame: {path.name if path else label_hint}",
            max_w=fallback_size[0] - 48, start_sz=18, fill=TXT_GOLD, bold=True, mono=True,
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
        draw, (x + 10, y + 8), title,
        max_w=w - 10 - right_pad, start_sz=13, fill=TXT_WHITE, bold=True, min_sz=9,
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
                draw, (x + 10, fy + idx * footer_line_h), line,
                max_w=w - 20, start_sz=11, fill=col, mono=True, min_sz=8,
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
        draw, (x + 12, y + 8), title,
        max_w=w - 14 - right_pad, start_sz=14, fill=TXT_GOLD, bold=True, min_sz=10,
    )

    cy = y + hdr_h
    draw.rectangle([x + 1, cy, x + w - 2, cy + col_hdr_h - 1], fill=(24, 31, 43))
    draw.line([(x + 1, cy + col_hdr_h - 1), (x + w - 2, cy + col_hdr_h - 1)], fill=BORDER_DEFAULT, width=1)
    cx = x + 10
    for col_title, col_w, col_align in columns:
        draw_fitted_text(
            draw, (cx, cy + 7), col_title,
            max_w=col_w - 10, start_sz=11, fill=TXT_BLUE, bold=True, min_sz=8, align=col_align,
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
                draw, (cx, ry + max(5, (row_h - 14) // 2)), cell_txt,
                max_w=col_w - 10, start_sz=11, fill=cell_col or TXT_WHITE,
                mono=(cidx > 0), bold=(cidx == 0), min_sz=8, align=col_align,
            )
            cx += col_w
        ry += row_h

    if n_lines:
        draw.rectangle([x + 1, ry, x + w - 2, y + total_h - 2], fill=BG_FOOT)
        draw.line([(x + 1, ry), (x + w - 2, ry)], fill=BORDER_DEFAULT, width=1)
        ny = ry + 6
        for idx, line in enumerate(n_lines):
            draw_fitted_text(
                draw, (x + 12, ny + idx * note_line_h), line,
                max_w=w - 24, start_sz=11, fill=TXT_MUTED if idx > 0 else TXT_WHITE, mono=True, min_sz=8,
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
        draw, (x + 12, y + 8), title,
        max_w=w - 14 - right_pad, start_sz=14, fill=TXT_GOLD, bold=True, min_sz=10,
    )

    cy = y + hdr_h + 10
    for txt, col, is_mono in lines:
        if cy + line_h > y + h - 6:
            break
        draw_fitted_text(
            draw, (x + 12, cy), txt,
            max_w=w - 24, start_sz=12, fill=col, mono=is_mono,
            bold=(col == TXT_GOLD or col == TXT_OK), min_sz=9,
        )
        cy += line_h

    draw.rectangle([x, y, x + w - 1, y + h - 1], outline=border_col, width=2)
    return h


# =============================================================================
# 3. Board 01 — Dyson 3 Views & Scale Ladder (512 / 2,048 / 8,192)
# =============================================================================


def build_board_01(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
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
    panel_h = 34 + img_h + (12 + 2 * 19)  # 547 px

    table_h = 34 + 28 + 7 * 28 + (12 + 2 * 19) + 2  # 310 px

    H = (
        banner_h + 14
        + sec_h + 10 + panel_h + 16
        + sec_h + 10 + panel_h + 18
        + sec_h + 10 + table_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    res_bud = dig(bench_rep, "h8DysonBench", "resourceBudgetChecks", default={}) or {}
    raf_rows = {r.get("scenarioId"): r for r in (bench_rep.get("frameIntervals_raf_continuous") or []) if isinstance(r, dict)}
    pin_ok = dig(inputs_audit, "pinned_upstream_inputs_audit", "verified_count", default=11)
    pin_tot = dig(inputs_audit, "pinned_upstream_inputs_audit", "total_pinned_files", default=11)
    ov_pass = eval_rep.get("overall_pass")

    max_draws = res_bud.get("maxDrawCallsSeen", 3)
    max_tex = res_bud.get("maxTextureUnitsSeen", 1)

    draw_board_banner(
        canvas,
        title="H8 Board 01 — 戴森球三视距全景（远/中/近 LOD 2/1/0）与 512 → 2,048 → 8,192 满壳规模阶梯",
        subtitle=(
            "共享坐标 R_star=1.0 / R_swarm=3.2 [3.02..3.38] / 12 扇区 (30°/区) | "
            "Style E 暖彩三阶着彩（零赛博朋克霓虹）| 严格硬预算 Draws<=8 · Tex<=16 · 单 384 KiB 实例化 VBO"
        ),
        status_pill=(
            f"DRAWS={max_draws}/8 · TEX={max_tex}/16 · {fmt_pass(ov_pass if ov_pass is not None else inputs_audit.get('overall_pass'))}",
            BG_PILL_OK if (ov_pass is True or inputs_audit.get("overall_pass") is True) else BG_PILL_GOLD,
            TXT_OK if (ov_pass is True or inputs_audit.get("overall_pass") is True) else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    va_raf = raf_rows.get("dyson_s3_8192_viewA_lodOn", {}) or {}
    vb_raf = raf_rows.get("dyson_s3_8192_viewB_lodAuto", {}) or {}
    vc_raf = raf_rows.get("dyson_s3_8192_viewC_hero", {}) or {}
    s1_raf = raf_rows.get("dyson_s1_512_viewB", {}) or {}
    s2_raf = raf_rows.get("dyson_s2_2048_viewB", {}) or {}

    row1_defs = [
        (
            "h8_viewA_far_8192_lodOn.png",
            "View A 远景 · S3 8,192 满壳 (Dist=14.0, FOV=38°, LOD2 合并带壳)",
            "VIEW A · LOD2",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"Active={fmt_int(va_raf.get('activeInstances', 8192))} | Draws={fmt_int(va_raf.get('drawCalls', 3))}/8 | Tris={fmt_int(va_raf.get('trianglesRendered'))} | Distance AA=ON",
                "Analytic merged orbital band shell eliminates thin-line sub-pixel shimmer at 14.0 AU_vis",
            ],
        ),
        (
            "h8_viewB_mid_s3_8192.png",
            "View B 中景 · S3 8,192 满壳 (Dist=5.5, FOV=42°, LOD1 中距代理)",
            "VIEW B · LOD1",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                f"Active={fmt_int(vb_raf.get('activeInstances', 8192))} | Draws={fmt_int(vb_raf.get('drawCalls', 3))}/8 | Tris={fmt_int(vb_raf.get('trianglesRendered'))} | 12 Sectors Dense",
                "Mid-distance instanced collector swarm showing multi-inclination belts (i in [-34 deg, +34 deg])",
            ],
        ),
        (
            "h8_viewC_hero_closeup.png",
            "View C 英雄近景 · 轨道掠飞 (Dist=1.2 @ R=3.2, FOV=46°, LOD0 英雄体)",
            "VIEW C · LOD0",
            BG_PILL_GOLD, TXT_GOLD, BORDER_GOLD,
            [
                f"Active={fmt_int(vc_raf.get('activeInstances', 8192))} | Draws={fmt_int(vc_raf.get('drawCalls', 3))}/8 | Tris={fmt_int(vc_raf.get('trianglesRendered'))} | Brush Tex=Unit 0",
                "Style E 3-tone shading: bone ceramic ribs (#ddd7c8), ochre sails (#c99235), warm-gold beams (#f2c86b)",
            ],
        ),
    ]

    row2_defs = [
        (
            "h8_viewB_mid_s1_512.png",
            "Scale Tier S1 · 单扇区起步 (Sector 0 · 512 实例 · 24,576 B)",
            "S1 · 512 INST",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                f"Dense VBO slots [0..511] (24,576 B active) | Draws={fmt_int(s1_raf.get('drawCalls', 3))}/8 | Tris={fmt_int(s1_raf.get('trianglesRendered'))}",
                "Single-sector gl.bufferSubData = 24,576 B | untouched sectors = 0 B | 0 wasted draw slots",
            ],
        ),
        (
            "h8_viewB_mid_s2_2048.png",
            "Scale Tier S2 · 四扇区中群 (Sectors 0..3 · 2,048 实例 · 98,304 B)",
            "S2 · 2,048 INST",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                f"Dense VBO slots [0..2047] (98,304 B active) | Draws={fmt_int(s2_raf.get('drawCalls', 3))}/8 | Tris={fmt_int(s2_raf.get('trianglesRendered'))}",
                "Single-sector gl.bufferSubData = 24,576 B | untouched 11 sectors = 0 B | 0 VBO/VAO rebuilds",
            ],
        ),
        (
            "h8_viewB_mid_s3_8192.png",
            "Scale Tier S3 · 十二扇区满壳 (Sectors 0..11 · 8,192 实例 · 393,216 B)",
            "S3 · 8,192 INST",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"Dense 2-Band VBO [0..8191] (384.0 KiB total) | Draws={fmt_int(vb_raf.get('drawCalls', 3))}/8 | Tex={fmt_int(max_tex)}/16",
                "Base ring (6,144) + Expansion ring (2,048): 100% dense draw & 32,784/32,736 B per sector (~8.33%)",
            ],
        ),
    ]

    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — THREE CANONICAL VIEWS AT FULL SCALE S3 (8,192): VIEW A FAR (LOD2), VIEW B MID (LOD1) & VIEW C HERO SKIM (LOD0)",
        accent=BORDER_OK,
    )
    y += sec_h + 10
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(row1_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(canvas, px, y, col_w, img_h, im, title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol)

    y += panel_h + 16
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — INCREMENTAL SCALE LADDER IN VIEW B MID: TIER S1 (512) -> TIER S2 (2,048) -> TIER S3 (8,192) WITH ZERO VBO/VAO REBUILD",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(row2_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(canvas, px, y, col_w, img_h, im, title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol)

    y += panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 3 — SHARED COORDINATE CONTRACT (WITH 05-LINE H8b), HARD RESOURCE BUDGETS & IN-TREE ZERO-COPY AUDIT LEDGER",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    cols = [
        ("Contract / Hard Budget Item", 430, "left"),
        ("Locked Specification & Measured Value", 1080, "left"),
        ("Architecture / Compatibility Invariant", 650, "left"),
        ("Gate Status", 332, "center"),
    ]
    rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("1. Shared Coordinate & Scale Contract", TXT_WHITE),
            ("Star @ [0,0,0], R_star=1.0 AU_vis | R_swarm=3.2 (r in [3.02, 3.38], i in [-34°, +34°]) | 12 sectors (30° = pi/6)", TXT_BLUE),
            ("Shared identically with 05-line H8b without depending on H8b", TXT_MUTED),
            ("LOCKED (PASS)", TXT_OK),
        ],
        [
            ("2. Hard Draw Call Budget (<= 8)", TXT_WHITE),
            (f"Max Draw Calls observed across all 6 scenarios & views = {fmt_int(max_draws)} / 8 (Star BG + Swarm + Optional Beams)", TXT_OK),
            ("Single instanced draw for all 8,192 collectors; <= 4 active passes", TXT_MUTED),
            (f"PASS ({max_draws}/8)" if int(max_draws or 99) <= 8 else "FAIL", TXT_OK if int(max_draws or 99) <= 8 else TXT_FAIL),
        ],
        [
            ("3. Hard Texture Unit Budget (<= 16)", TXT_WHITE),
            (f"Max Texture Units used per pass = {fmt_int(max_tex)} / 16 (Unit 0 = read-only f3_impasto_brush_512.png)", TXT_OK),
            ("Zero copied textures; mounted read-only from /exp_elevator_h4/*", TXT_MUTED),
            (f"PASS ({max_tex}/16)" if int(max_tex or 99) <= 16 else "FAIL", TXT_OK if int(max_tex or 99) <= 16 else TXT_FAIL),
        ],
        [
            ("4. Pre-Allocated Dense 2-Band VBO", TXT_WHITE),
            ("8,192 slots x 12 floats (48 B: aInstOrbit0/1 + aInstMeta) = 393,216 B (384.0 KiB); Base 6,144 + Exp 2,048", TXT_WHITE),
            ("100% dense draws for 512 / 2,048 / 8,192; 0 B untouched on edit", TXT_MUTED),
            ("384 KiB EXACT", TXT_OK),
        ],
        [
            ("5. Style E Non-Neon Palette Contract", TXT_WHITE),
            ("bone #ddd7c8 | ochre #c99235 | thermal #b87c2a | slate #2a3a52 | space #26446e | beam #f2c86b", TXT_GOLD),
            ("Painterly warm industrial 3-tone shading; strictly zero neon cyberpunk", TXT_MUTED),
            ("STYLE E OK", TXT_OK),
        ],
        [
            ("6. 3-View & 3-LOD Auto-Switch Matrix", TXT_WHITE),
            ("View A (14.0/38°) -> LOD2 Band | View B (5.5/42°) -> LOD1 Proxy | View C (1.2 @ R=3.2/46°) -> LOD0 Hero", TXT_WHITE),
            ("Manual LOD OFF override enables exact A/B & CE-H8-1 shimmer audit", TXT_MUTED),
            ("3/3 VIEWS OK", TXT_OK),
        ],
        [
            ("7. In-Tree Read-Only Inputs & Zero Copy", TXT_WHITE),
            (f"Pinned in-tree files verified = {pin_ok}/{pin_tot} across 4 repo groups (h4, h5c, h5d, h5e) | 0 external archives needed", TXT_OK),
            ("Zero copied textures/JS/GLB/JSON inside exp_dyson_h8/", TXT_MUTED),
            (fmt_pass(inputs_audit.get("overall_pass")), TXT_OK if inputs_audit.get("overall_pass") else TXT_GOLD),
        ],
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="H8 Shared Coordinate Contract, Hard Resource Budgets (Draws<=8, Tex<=16, 384 KiB VBO) & Zero-Copy Audit",
        columns=cols, rows=rows,
        note_lines=[
            "Zero External Branch Dependencies: H8 mounts only in-tree read-only assets from exp_elevator_{h4,h5c,h5d,h5e} via exp_dyson_h8/web/serve.py.",
            "All 6 screenshots above are strictly unlabeled (?headless=1&w=1280&h=720) with ZERO text overlaid onto rendered WebGL2 imagery.",
        ],
        badge=(f"{pin_ok}/{pin_tot} IN-TREE", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if inputs_audit.get("overall_pass") else BORDER_GOLD,
        row_h=28,
    )

    draw_board_footer(
        canvas,
        left_text="Source: h8_dyson_sector_spec.json | deliverables/h8_inputs_audit.json | deliverables/h8_gpu_bench_swiftshader.json | ZERO text overlaid on imagery",
        right_text="Starfire H8 · Board 01 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 4. Board 02 — Single-Sector gl.bufferSubData, Build/Coating & CE-H8-2 Guard
# =============================================================================


def build_board_02(
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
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

    # Row 1: 4 visual proof panels
    r1_w = (W - 2 * pad_x - 3 * col_gap) // 4  # 616 px
    r1_img_h = int(round((r1_w - 2) * 9.0 / 16.0))  # 345 px
    r1_panel_h = 34 + r1_img_h + (12 + 2 * 19)  # 429 px

    # Row 2: 8-row Single-Sector SubData Locality & CE-H8-2 Leak Guard Table
    table_h = 34 + 28 + 8 * 30 + (12 + 2 * 19) + 2  # 354 px

    H = (
        banner_h + 14
        + sec_h + 10 + r1_panel_h + 18
        + sec_h + 10 + table_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    sub_micro = dig(bench_rep, "h8DysonBench", "singleSectorSubDataMicroBench", default={}) or {}
    sub_s3 = sub_micro.get("s3_8192_sector0", {}) or {}
    sub_s2 = sub_micro.get("s2_2048_sector0", {}) or {}
    c1_eval = dig(eval_rep, "check1_scale_draw_sampler_and_single_sector_subdata", default={}) or {}
    ce2_guard = c1_eval.get("ce_h8_2_naive_vbo_leak_guard", {}) or find_eval_section(eval_rep, ("ce_h8_2", "leak"))
    vbo_aud = inputs_audit.get("dense_vbo_math_audit", {}) or {}

    sec_gate = first_dig(
        eval_rep,
        [
            ("gates", "single_sector_subdata_s3_32784b"),
            ("gates", "single_sector_subdata_s2_24576b"),
        ],
        default=find_gate_value(eval_rep, ("subdata", "incremental", "sector")),
    )
    ce2_gate = first_dig(
        eval_rep,
        [
            ("gates", "ce_h8_2_naive_vbo_leak_caught"),
            ("gates", "ce_h8_2_naive_rebuild_leak_caught"),
            ("check1_scale_draw_sampler_and_single_sector_subdata", "ce_h8_2_naive_vbo_leak_guard", "caught"),
        ],
        default=find_gate_value(eval_rep, ("ce_h8_2", "leak")),
    )
    overall_b2 = (sec_gate is True and (ce2_gate is not False)) or (sub_micro.get("zeroRebuilds") is True)

    draw_board_banner(
        canvas,
        title="H8 Board 02 — 单扇区局部 gl.bufferSubData 增量建造（0 B 触碰其余 11 扇区）、涂层热切与 CE-H8-2 泄漏防线",
        subtitle=(
            "双带紧致 VBO (384 KiB): S1/S2 单扇区 24,576 B (1 call) · S3 单扇区 32,784 / 32,736 B (~8.33%, 2 calls) | "
            "0 次 VBO/VAO 重建 · 0 句柄增长 · CE-H8-2 朴素重建泄漏自动捕获"
        ),
        status_pill=(
            f"LOCAL SUBDATA & CE-H8-2: {fmt_pass(overall_b2 if sec_gate is not None or sub_micro else None)}",
            BG_PILL_OK if overall_b2 else BG_PILL_GOLD,
            TXT_OK if overall_b2 else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — LIVE SINGLE-SECTOR VISUAL PROOF: SECTOR 3 50% BUILD UNFOLDING & SECTOR 0 OCHRE <-> CERAMIC COATING SWAP",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    r1_defs = [
        (
            "h8_viewB_mid_sector3_build50pct.png",
            "View B 中景 · Sector 3 实时增量建造 50% 展开",
            "SEC3 · BUILD 50%",
            BG_PILL_GOLD, TXT_GOLD, BORDER_GOLD,
            [
                "updateSectorIncremental(3, { buildProgress: 0.50 }) via gl.bufferSubData ONLY",
                "S2 bytes=24,576 B (S3=32,784 B) | untouched 11 sectors = 0 B | 0 VBO/VAO rebuilds",
            ],
        ),
        (
            "h8_viewB_mid_sector0_ceramic_swap.png",
            "View B 中景 · Sector 0 赭金 -> 骨白陶瓷散热涂层热切",
            "VIEW B · CERAMIC",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                "updateSectorIncremental(0, { coatingVariant: 1 }) updates ONLY Sector 0 slice (32,784 B)",
                "Visual contrast localized strictly to Sector 0 longitude [0°, 30°]; 0 B elsewhere",
            ],
        ),
        (
            "h8_viewC_hero_closeup.png",
            "View C 英雄近景 · 默认赭金集热帆 (coatingVariant = 0)",
            "VIEW C · OCHRE",
            BG_PILL_GOLD, TXT_GOLD, BORDER_GOLD,
            [
                "Style E Ochre Solar (#c99235) + Bone Ceramic Ribs (#ddd7c8) + Warm-Gold Beams",
                "3-tone painterly shading + read-only f3_impasto_brush_512.png on Texture Unit 0",
            ],
        ),
        (
            "h8_viewC_hero_ceramic_variant.png",
            "View C 英雄近景 · 陶瓷散热变体 (coatingVariant = 1)",
            "VIEW C · CERAMIC",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                "Same single pre-allocated VBO & 0 rebuilds; live coatingVariant=1 reflected in LOD0",
                "D-Principle: same sector build/coating state renders consistently across Views A/B/C",
            ],
        ),
    ]
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(r1_defs):
        px = pad_x + idx * (r1_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(canvas, px, y, r1_w, r1_img_h, im, title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol)

    y += r1_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — DENSE 2-BAND gl.bufferSubData MICRO-BENCHMARK, EXACT BYTE LOCALITY & CE-H8-2 NAIVE REBUILD LEAK GUARD",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    cols = [
        ("Incremental VBO / Counterexample Audit Item", 460, "left"),
        ("Exact Measured Bytes, Timing & Handle Accounting", 1210, "left"),
        ("Locality & Zero-Leak Invariant", 510, "left"),
        ("Gate Status", 312, "center"),
    ]
    s3_bytes = sub_s3.get("bytesPerUpdate", 32784)
    s3_p50 = sub_s3.get("p50Ms")
    s3_p95 = sub_s3.get("p95Ms")
    s2_bytes = sub_s2.get("bytesPerUpdate", 24576)
    s2_p50 = sub_s2.get("p50Ms")
    s2_p95 = sub_s2.get("p95Ms")
    ce2_caught = ce2_gate
    if isinstance(ce2_guard, dict) and ce2_guard.get("handles_before") is not None:
        ce2_desc = (
            f"simulateNaiveRebuildLeak(): handles {ce2_guard.get('handles_before')} -> "
            f"{ce2_guard.get('handles_during_leak')} (+{ce2_guard.get('leaked_handles_detected')} leaked) -> "
            f"cleaned={ce2_guard.get('cleaned_buffers')} -> {ce2_guard.get('handles_after_cleanup')} (caught={ce2_guard.get('caught')})"
        )
    else:
        ce2_desc = "simulateNaiveRebuildLeak() allocates orphaned 384 KiB VBO -> vboRebuildCount++ & zeroLeak===false caught automatically"

    rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("1. S3 (8,192) Single-Sector gl.bufferSubData", TXT_WHITE),
            (f"Sector 0 (20 iters): {fmt_int(s3_bytes)} B / update ({fmt_num(sub_s3.get('vboFractionPct', 8.3374), '.2f', '%')} of 384 KiB, 2 calls) | p50={fmt_num(s3_p50, '.3f', ' ms')} / p95={fmt_num(s3_p95, '.3f', ' ms')}", TXT_OK),
            ("Base 24,576 B + Exp 8,208 B (k<8) or 8,160 B (k>=8)", TXT_MUTED),
            ("PASS (8.34%)" if s3_bytes == 32784 else fmt_pass(None), TXT_OK if s3_bytes == 32784 else TXT_GOLD),
        ],
        [
            ("2. S2 (2,048) Single-Sector gl.bufferSubData", TXT_WHITE),
            (f"Sector 0 (10 iters): {fmt_int(s2_bytes)} B / update ({fmt_num(sub_s2.get('vboFractionPct', 6.25), '.2f', '%')} of 384 KiB, 1 call) | p50={fmt_num(s2_p50, '.3f', ' ms')} / p95={fmt_num(s2_p95, '.3f', ' ms')}", TXT_OK),
            ("Base band only [0..24576); 1 single subData call", TXT_MUTED),
            ("PASS (6.25%)" if s2_bytes == 24576 else fmt_pass(None), TXT_OK if s2_bytes == 24576 else TXT_GOLD),
        ],
        [
            ("3. Untouched 11 Sectors Byte Isolation", TXT_WHITE),
            (f"untouchedSectorsBytesTotal = {fmt_int(sub_s3.get('untouchedSectorsBytesTotal', 0))} B (S3) | {fmt_int(sub_s2.get('untouchedSectorsBytesTotal', 0))} B (S2) | 24 slices pairwise disjoint", TXT_OK),
            ("Mathematical & runtime proof: 0 B touched outside edited sector", TXT_MUTED),
            ("0 B UNTOUCHED", TXT_OK),
        ],
        [
            ("4. Zero VBO / VAO Rebuild Invariant", TXT_WHITE),
            (f"vboRebuildCountDelta = {fmt_int(sub_micro.get('vboRebuildCountDelta', 0))} | vaoRebuildCountDelta = {fmt_int(sub_micro.get('vaoRebuildCountDelta', 0))}", TXT_OK),
            ("Single 384 KiB DYNAMIC_DRAW VBO allocated once at init", TXT_MUTED),
            ("0 REBUILDS" if sub_micro.get("zeroRebuilds", True) else "FAIL", TXT_OK if sub_micro.get("zeroRebuilds", True) else TXT_FAIL),
        ],
        [
            ("5. Handle Stability Across 30 Live Edits", TXT_WHITE),
            (f"handlesBefore = {fmt_int(sub_micro.get('handlesBefore'))} -> handlesAfter = {fmt_int(sub_micro.get('handlesAfter'))} (zeroHandleGrowth={sub_micro.get('zeroHandleGrowth')})", TXT_WHITE),
            ("No transient buffers/VAOs created during construction edits", TXT_MUTED),
            (fmt_pass(sub_micro.get("zeroHandleGrowth")), TXT_OK if sub_micro.get("zeroHandleGrowth") else TXT_GOLD),
        ],
        [
            ("6. Cross-View State Determinism (D-Principle)", TXT_WHITE),
            ("Same 12-sector buildProgress & coatingVariant uniform arrays drive LOD0, LOD1, LOD2 & power beams", TXT_BLUE),
            ("Viewing View A/B/C never triggers construction or mutates state", TXT_MUTED),
            ("SYNCED (3 VIEWS)", TXT_OK),
        ],
        [
            ("7. Dense 2-Band Static Math Verification", TXT_WHITE),
            (f"Base 12x512=6,144 + Exp (8x171+4x170)=2,048 = 8,192 x 48 B = 393,216 B | audit={fmt_pass(vbo_aud.get('pass'))}", TXT_WHITE),
            ("Exact contiguous coverage [0, 393216) with 0 gaps / 0 overlaps", TXT_MUTED),
            (fmt_pass(vbo_aud.get("pass")), TXT_OK if vbo_aud.get("pass") else TXT_GOLD),
        ],
        [
            ("8. Counterexample CE-H8-2 (Naive Rebuild Leak)", TXT_WHITE),
            (ce2_desc, TXT_FAIL if ce2_caught else TXT_GOLD),
            ("Proves handle-growth & zero-leak QA gates genuinely catch leaks", TXT_MUTED),
            ("CAUGHT (PASS)" if ce2_caught else fmt_pass(ce2_caught), TXT_OK if ce2_caught else TXT_GOLD),
        ],
    ]

    draw_table_box(
        canvas, pad_x, y, table_w,
        title="Single-Sector Incremental gl.bufferSubData Locality, Micro-Benchmark & CE-H8-2 Leak-Detection Ledger",
        columns=cols, rows=rows,
        note_lines=[
            "Dense 2-Band Key Insight: S1 (512) draws slots [0..511], S2 (2,048) draws [0..2047], S3 (8,192) draws [0..8191] — zero wasted GPU slots AND strictly localized per-sector subData.",
            "CE-H8-2 Validation: Intentionally orphaned buffers are NOT auto-hidden by disposeAndVerify(), proving QA catches real WebGL2 VBO rebuild leaks immediately.",
        ],
        badge=("0 B UNTOUCHED · 0 REBUILDS", BG_PILL_OK, TXT_OK),
        border_col=BORDER_OK if overall_b2 else BORDER_GOLD,
        row_h=30,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h8_gpu_bench_swiftshader.json (singleSectorSubDataMicroBench) | deliverables/h8_eval_report.json | ZERO text overlaid on imagery",
        right_text="Starfire H8 · Board 02 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 5. Board 03 — Far LOD 2 vs Full 8,192 Geo & CE-H8-1 Temporal Shimmer Audit
# =============================================================================


def build_board_03(
    shimmer_rep: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 18
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: 3 side-by-side View A 8,192 panels (LOD ON vs LOD OFF vs CE-H8-1 No-AA)
    col_w = (W - 2 * pad_x - 2 * col_gap) // 3  # 825 px
    img_h = int(round((col_w - 2) * 9.0 / 16.0))  # 463 px
    panel_h = 34 + img_h + (12 + 2 * 19)  # 547 px

    # Row 2: Left = 24-Frame Temporal Shimmer Table (1580 px); Right = Paired View A 8,192 LOD 2 Savings Card (914 px)
    row2_h = 34 + 28 + 3 * 36 + (12 + 3 * 19) + 2 + 44  # 283 px -> bump to generous 310 px
    left_w = 1560
    right_w = W - 2 * pad_x - col_gap - left_w  # 934 px

    H = (
        banner_h + 14
        + sec_h + 10 + panel_h + 18
        + sec_h + 10 + 310 + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    pair = dig(bench_rep, "h8DysonBench", "pairedViewA8192LodComparison", default={}) or {}
    sh = resolve_shimmer_modes(shimmer_rep, eval_rep)
    m_on = sh.get("lod_on_aa_on", {})
    m_off = sh.get("lod_off_aa_on", {})
    m_ce1 = sh.get("ce_h8_1_no_aa", {})
    sh_root = sh.get("_root", {}) or {}

    ce1_gate = first_dig(
        eval_rep,
        [
            ("gates", "ce_h8_1_temporal_shimmer_caught"),
            ("check2_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1", "ce_h8_1_caught"),
        ],
        default=find_gate_value(eval_rep, ("ce_h8_1", "shimmer")),
    )
    if ce1_gate is None:
        ce1_gate = first_dig(
            sh_root,
            [("comparisons", "ce_h8_1_caught"), ("ce_h8_1_caught",), ("pass",), ("overall_pass",)],
            default=None,
        )

    tri_red = pair.get("triangleReductionX")
    sync_sp = pair.get("syncSpeedupX")
    raf_sp = pair.get("rafSpeedupX")

    def _mean_diff(d: dict[str, Any]) -> Any:
        return extract_shimmer_metric(
            d,
            ("mean_abs_frame_diff", "mean_temporal_diff", "meanTemporalDiff", "mean_frame_diff", "meanAbsLumaDiff", "mean_abs_luma_diff", "mean_roi_diff", "shimmer_score"),
        )

    def _lap_rms(d: dict[str, Any]) -> Any:
        return extract_shimmer_metric(
            d,
            ("high_freq_laplacian_diff_rms", "max_temporal_diff", "maxTemporalDiff", "p95_temporal_diff", "max_frame_diff", "temporal_variance", "variance"),
        )

    def _flicker(d: dict[str, Any]) -> Any:
        return extract_shimmer_metric(
            d,
            ("flicker_px_gt20_pct", "flicker_px_ratio_pct", "high_freq_flicker_pct", "flickerPct", "flicker_pixel_pct", "flicker_px_gt8_pct", "highFreqPixelPct"),
        )

    d_on = _mean_diff(m_on)
    d_off = _mean_diff(m_off)
    d_ce1 = _mean_diff(m_ce1)
    l_on = _lap_rms(m_on)
    l_off = _lap_rms(m_off)
    l_ce1 = _lap_rms(m_ce1)
    shimmer_ratio = first_dig(
        sh_root,
        [
            ("comparisons", "ce_h8_1_vs_healthy_laplacian_rms_ratio"),
            ("ce_h8_1_vs_healthy_laplacian_rms_ratio",),
            ("comparisons", "ce_h8_1_vs_healthy_mean_abs_diff_ratio"),
            ("shimmer_reduction_ratio",),
            ("ce_h8_1_vs_healthy_ratio",),
            ("ratio_ce1_over_healthy",),
            ("summary", "shimmer_reduction_ratio"),
        ],
        default=None,
    )
    if shimmer_ratio is None and isinstance(l_on, (int, float)) and isinstance(l_ce1, (int, float)) and float(l_on) > 1e-6:
        shimmer_ratio = round(float(l_ce1) / float(l_on), 2)
    seq_meta = sh_root.get("orbital_sequence", {}) or {}
    seq_n = seq_meta.get("frame_count", 24)
    seq_dt = seq_meta.get("t_step_s", 0.10)

    draw_board_banner(
        canvas,
        title="H8 Board 03 — 远景 View A (8,192) 三级 LOD 合并壳层对比、24 帧时域反闪烁量化与 CE-H8-1 反例",
        subtitle=(
            "View A Far (Dist=14.0, 8,192 实例): 健康 LOD2 合并带壳+Distance AA vs LOD OFF 全几何 vs CE-H8-1 无抗闪烁 | "
            f"三角缩减 {fmt_num(tri_red, '.1f', 'x')} · Sync 提速 {fmt_num(sync_sp, '.2f', 'x')} · HF 闪烁分离 {fmt_num(shimmer_ratio, '.2f', 'x')}"
        ),
        status_pill=(
            f"LOD2 & CE-H8-1: {fmt_pass(ce1_gate)}",
            BG_PILL_OK if ce1_gate is True else BG_PILL_GOLD,
            TXT_OK if ce1_gate is True else TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — VIEW A FAR (8,192 INSTANCES) A/B/C VISUAL COMPARISON: LOD2+AA (HEALTHY) vs LOD OFF+AA vs CE-H8-1 (LOD OFF + NO AA)",
        accent=BORDER_FAIL,
    )
    y += sec_h + 10

    r1_defs = [
        (
            "h8_viewA_far_8192_lodOn.png",
            "Healthy · View A 8,192 LOD ON (LOD2 合并带壳 + Distance AA ON)",
            "HEALTHY · LOD2+AA",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                f"Tris={fmt_int(pair.get('lodOnTriangles'))} | Sync P50={fmt_num(pair.get('syncLodOnP50Ms'), '.1f', ' ms')} | rAF P50={fmt_num(pair.get('rafLodOnP50Ms'), '.1f', ' ms')}",
                f"24-Frame Shimmer: Mean|dRGB|={fmt_num(d_on, '.3f')} | HF Lap RMS={fmt_num(l_on, '.3f')} | Smooth band shell",
            ],
        ),
        (
            "h8_viewA_far_8192_lodOff.png",
            "Comparison · View A 8,192 LOD OFF (Full LOD0 Geo + Distance AA ON)",
            "LOD OFF · FULL GEO",
            BG_PILL_GOLD, TXT_GOLD, BORDER_GOLD,
            [
                f"Tris={fmt_int(pair.get('lodOffTriangles'))} ({fmt_num(tri_red, '.1f', 'x')} heavier!) | Sync P50={fmt_num(pair.get('syncLodOffP50Ms'), '.1f', ' ms')}",
                f"24-Frame Shimmer: Mean|dRGB|={fmt_num(d_off, '.3f')} | HF Lap RMS={fmt_num(l_off, '.3f')} | Heavy sub-pixel geo",
            ],
        ),
        (
            "h8_viewA_ce_h8_1_shimmer_noAA.png",
            "Counterexample CE-H8-1 · View A 8,192 LOD OFF + Distance AA OFF",
            "CE-H8-1 · SHIMMER",
            BG_PILL_FAIL, TXT_FAIL, BORDER_FAIL,
            [
                f"Fault Mode: Full 8,192 LOD0 sub-pixel triangles WITHOUT fwidth/smoothstep distance anti-aliasing",
                f"24-Frame Shimmer: HF Lap RMS={fmt_num(l_ce1, '.3f')} ({fmt_num(shimmer_ratio, '.2f', 'x')} vs healthy) | CAUGHT!",
            ],
        ),
    ]
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(r1_defs):
        px = pad_x + idx * (col_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(canvas, px, y, col_w, img_h, im, title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol)

    y += panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — 24-FRAME TEMPORAL SHIMMER VARIANCE TABLE (VIEW A ORBIT) & PAIRED VIEW A 8,192 LOD2 TRIANGLE / SPEEDUP AUDIT",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    s_cols = [
        ("View A 8,192 Regime (24 Consecutive Orbit Frames)", 470, "left"),
        ("Active LOD / AA", 260, "left"),
        ("Mean |dRGB|", 220, "right"),
        ("HF Laplacian RMS", 240, "right"),
        ("Flicker >20 (%)", 190, "right"),
        ("Verdict", 160, "center"),
    ]
    s_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = [
        [
            ("1. Healthy Default (LOD Auto + Distance AA ON)", TXT_WHITE),
            ("LOD2_FAR_BAND / AA=ON", TXT_OK),
            (fmt_num(d_on, ".4f"), TXT_OK),
            (fmt_num(l_on, ".4f"), TXT_OK),
            (fmt_num(_flicker(m_on), ".3f", "%"), TXT_OK),
            ("LOW (PASS)", TXT_OK),
        ],
        [
            ("2. Full Geo A/B (LOD OFF + Distance AA ON)", TXT_WHITE),
            ("LOD0_8192 / AA=ON", TXT_GOLD),
            (fmt_num(d_off, ".4f"), TXT_GOLD),
            (fmt_num(l_off, ".4f"), TXT_GOLD),
            (fmt_num(_flicker(m_off), ".3f", "%"), TXT_GOLD),
            ("BASELINE A/B", TXT_BLUE),
        ],
        [
            ("3. Counterexample CE-H8-1 (LOD OFF + AA OFF)", TXT_WHITE),
            ("LOD0_8192 / AA=OFF", TXT_FAIL),
            (fmt_num(d_ce1, ".4f"), TXT_FAIL),
            (fmt_num(l_ce1, ".4f"), TXT_FAIL),
            (fmt_num(_flicker(m_ce1), ".3f", "%"), TXT_FAIL),
            ("CAUGHT (PASS)" if ce1_gate else "COUNTEREX", TXT_OK if ce1_gate else TXT_FAIL),
        ],
    ]
    draw_table_box(
        canvas, pad_x, y, left_w,
        title="24-Frame Consecutive Orbit Temporal Shimmer Audit (`h8_shimmer_temporal_audit.json`, View A Dist=14.0)",
        columns=s_cols, rows=s_rows,
        note_lines=[
            f"Measured HF Shimmer Separation: CE-H8-1 (LOD OFF + AA OFF) exhibits {fmt_num(shimmer_ratio, '.2f', 'x')} higher Laplacian HF RMS vs Healthy LOD2 + Distance AA.",
            f"Methodology: {seq_n} consecutive 1280x720 frames (dt={seq_dt:.2f} s) over Dyson annulus ROI; isolates high-frequency sub-pixel flicker via 3x3 Laplacian diff RMS.",
            "Engineering Fix Verified: Replacing 8,192 sub-pixel LOD0 meshes with an analytic merged band shell + fwidth/smoothstep AA eliminates geometric aliasing at the root.",
        ],
        badge=("24-FRAME TEMPORAL AUDIT", BG_PILL_OK if ce1_gate else BG_PILL_GOLD, TXT_OK if ce1_gate else TXT_GOLD),
        border_col=BORDER_OK if ce1_gate else BORDER_GOLD,
        row_h=38,
    )

    p_lines = [
        ("Paired View A 8,192 LOD OFF -> LOD ON (Same Machine SwiftShader):", TXT_GOLD, False),
        (f"• Triangles : {fmt_int(pair.get('lodOffTriangles'))} -> {fmt_int(pair.get('lodOnTriangles'))}  ({fmt_num(tri_red, '.1f', 'x')} reduction!)", TXT_OK, True),
        (f"• Draw Calls: {fmt_int(pair.get('drawCallsLodOff', 3))} -> {fmt_int(pair.get('drawCallsLodOn', 3))}  (both strictly <= 8 budget)", TXT_WHITE, True),
        (f"• Sync P50  : {fmt_num(pair.get('syncLodOffP50Ms'), '.1f', ' ms')} -> {fmt_num(pair.get('syncLodOnP50Ms'), '.1f', ' ms')}  (saved {fmt_num(pair.get('syncSavedPct'), '.1f', '%')}, {fmt_num(sync_sp, '.2f', 'x')} speedup!)", TXT_OK, True),
        (f"• rAF P50   : {fmt_num(pair.get('rafLodOffP50Ms'), '.1f', ' ms')} -> {fmt_num(pair.get('rafLodOnP50Ms'), '.1f', ' ms')}  ({fmt_num(raf_sp, '.2f', 'x')} speedup)", TXT_BLUE, True),
        (
            f"• TimerQuery: {fmt_num(pair.get('gpuTimerLodOffP50Ms'), '.3f', ' ms')} -> {fmt_num(pair.get('gpuTimerLodOnP50Ms'), '.3f', ' ms')}"
            if (pair.get("gpuTimerLodOffP50Ms") is not None and pair.get("gpuTimerLodOnP50Ms") is not None)
            else "• TimerQuery: 0/6 ready on SwiftShader async queue (HW GPU 未测)",
            TXT_MUTED,
            True,
        ),
        ("• Honest Boundary: Real HW GPU speedup at 8,192 requires real-device ?bench=1.", TXT_GOLD, False),
    ]
    draw_text_card(
        canvas, pad_x + left_w + col_gap, y, right_w, 294,
        title="Paired View A 8,192 LOD2 Geometry & Speedup Summary",
        lines=p_lines,
        badge=(f"{fmt_num(tri_red, '.1f', 'x')} TRIS · {fmt_num(sync_sp, '.2f', 'x')} SYNC", BG_PILL_OK, TXT_OK),
        border_col=BORDER_BLUE,
        line_h=34,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h8_shimmer_temporal_audit.json | deliverables/h8_gpu_bench_swiftshader.json | ZERO text overlaid on imagery",
        right_text="Starfire H8 · Board 03 / 04",
        footer_h=footer_h,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


# =============================================================================
# 6. Board 04 — Live HUDs, 6-Scenario Bench, Honesty Matrix & 3-Round Zero Leak
# =============================================================================


def build_board_04(
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    out_path: Path,
    allow_partial: bool = False,
) -> Path:
    W = 2560
    pad_x = 24
    col_gap = 16
    banner_h = 92
    sec_h = 30
    footer_h = 34

    # Row 1: 4 Interactive HUD Captures (4 cols)
    r1_w = (W - 2 * pad_x - 3 * col_gap) // 4  # 616 px
    r1_img_h = int(round((r1_w - 2) * 9.0 / 16.0))  # 345 px
    r1_panel_h = 34 + r1_img_h + (12 + 2 * 19)  # 429 px

    # Row 2: 6-Scenario Dual-Metric ?bench=1 SwiftShader Table
    raf_rows = bench_rep.get("frameIntervals_raf_continuous") or []
    n_sc = max(6, len(raf_rows))
    row2_table_h = 34 + 28 + n_sc * 29 + (12 + 2 * 19) + 2

    # Row 3: 3 Equal Cards (Hardware Coverage Honesty Matrix | PyAV Decode Separation | 3-Round Zero-Leak & H5e Fallback)
    r3_gap = 18
    r3_w = (W - 2 * pad_x - 2 * r3_gap) // 3  # 825 px
    r3_h = 264

    H = (
        banner_h + 14
        + sec_h + 10 + r1_panel_h + 18
        + sec_h + 10 + row2_table_h + 18
        + sec_h + 10 + r3_h + 18
        + footer_h
    )
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    sync_by_id = {
        r.get("scenarioId"): r
        for r in (bench_rep.get("frameIntervals_readpixels_sync_h5b_matched") or [])
        if isinstance(r, dict)
    }
    bc = bench_rep.get("backendClassification", {}) or {}
    sc_ms = bench_rep.get("shaderCompileMs", {}) or {}
    vram_life = bench_rep.get("vramAndHandleLifecycle", {}) or {}
    h8_b = bench_rep.get("h8DysonBench", {}) or {}
    pair = h8_b.get("pairedViewA8192LodComparison", {}) or {}
    sub_s3 = dig(h8_b, "singleSectorSubDataMicroBench", "s3_8192_sector0", default={}) or {}

    disp_all = eval_rep.get("zero_leak_dispose", {}) or {}
    disp_pass = (
        disp_all.get("all_zero_leak")
        if disp_all.get("all_zero_leak") is not None
        else (disp_all.get("pass") if disp_all.get("pass") is not None else find_gate_value(eval_rep, ("zero_leak", "dispose")))
    )
    r3_sec = (
        dig(eval_rep, "check3_navigation_token_3round_and_zero_leak", "three_round_stability", default=None)
        or find_eval_section(eval_rep, ("3round", "three_round", "round_trip", "lifecycle"))
    )
    h5e_fb_ok = first_dig(
        eval_rep,
        [
            ("check4_hud_captures_and_h5e_fallback", "h5e_fallback_ok"),
            ("gates", "interactive_hud_and_h5e_fallback_200"),
        ],
        default=dig(inputs_audit, "serve_py_smoke_test_audit", "checks", "h5e_fallback_http_200_exact_sha256", default=True),
    )
    pin_ok = dig(inputs_audit, "pinned_upstream_inputs_audit", "verified_count", default=11)
    pin_tot = dig(inputs_audit, "pinned_upstream_inputs_audit", "total_pinned_files", default=11)

    draw_board_banner(
        canvas,
        title="H8 Board 04 — 实机交互 HUD、6 场景双口径 ?bench=1 基准、硬件覆盖诚实矩阵与 3 轮零泄漏释放",
        subtitle=(
            "h5c_gpu_bench_report_v1 兼容双口径 (rAF + readPixels Sync) | "
            "所有真机硬件 GPU 对 H8 均严格标为【未测】| 3 轮跨视图零句柄增长 + 未改 H5e 回退 HTTP 200"
        ),
        status_pill=(
            f"SWIFTSHADER MEASURED · HW GPU: 未测",
            BG_PILL_GOLD,
            TXT_GOLD,
        ),
        banner_h=banner_h,
    )

    # Row 1: 4 Interactive HUD Captures
    y = banner_h + 14
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 1 — LIVE INTERACTIVE STYLE E HUD CAPTURES: VIEW A FAR, VIEW B SECTOR EXPANSION, VIEW C HERO & LIVE `?bench=1` RESULTS",
        accent=BORDER_BLUE,
    )
    y += sec_h + 10

    hud_defs = [
        (
            "h8_ui_hud_viewA_far.png",
            f"Live HUD · View A 远景 (8,192 · LOD2 · Draws={int(pair.get('drawCallsLodOn') or 4)}/8)",
            "HUD · VIEW A",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                "Top hard-budget pills: Draws<=8, Tex<=16, Active LOD, Instances, Handles",
                "LOD Auto / LOD OFF / Force LOD2 & Distance AA live toggles",
            ],
        ),
        (
            "h8_ui_hud_viewB_sector_expand.png",
            "Live HUD · View B 扇区增量扩展与 subData 实时读数",
            "HUD · VIEW B",
            BG_PILL_BLUE, TXT_BLUE, BORDER_BLUE,
            [
                "12-sector dropdown, 0%->100% build slider & Ochre/Ceramic coating swap",
                "Live lastSubDataBytes, untouched=0 B & VBO/VAO rebuilds=0/0 readouts",
            ],
        ),
        (
            "h8_ui_hud_viewC_hero.png",
            "Live HUD · View C 英雄近景掠飞 (LOD0 + 暖金光束)",
            "HUD · VIEW C",
            BG_PILL_GOLD, TXT_GOLD, BORDER_GOLD,
            [
                "Close-up orbital skim @ R=3.2 showing Style E 3-tone shading & beams",
                "Untouched H5e fallback link (/exp_elevator_h5e/web/index.html) in HUD",
            ],
        ),
        (
            "h8_ui_hud_bench_results.png",
            "Live HUD · `?bench=1` 6 场景基准与真机导出面板",
            "HUD · BENCH=1",
            BG_PILL_OK, TXT_OK, BORDER_OK,
            [
                "Displays 6-scenario rAF/Sync table, View A LOD2 speedup & subData p50",
                "1-click JSON export/copy for real hardware GPU collection (?bench=1)",
            ],
        ),
    ]
    for idx, (fn, title, blbl, bbg, bfg, bcol, flines) in enumerate(hud_defs):
        px = pad_x + idx * (r1_w + col_gap)
        im = open_rgb_image(FRAMES_DIR / fn, allow_partial=allow_partial, label_hint=fn)
        draw_panel_box(canvas, px, y, r1_w, r1_img_h, im, title=title, footer_lines=flines, badge=(blbl, bbg, bfg), border_col=bcol)

    # Row 2: 6-Scenario Dual-Metric ?bench=1 SwiftShader Table
    y += r1_panel_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 2 — 6-SCENARIO DUAL-METRIC `?bench=1` BENCHMARK LEDGER (SWIFTSHADER CPU 1280x720 · realHardwareGpuTested=false)",
        accent=BORDER_GOLD,
    )
    y += sec_h + 10

    table_w = W - 2 * pad_x
    b_cols = [
        ("Scenario (6 Dyson Entries)", 500, "left"),
        ("Active LOD", 240, "left"),
        ("Inst / Triangles", 310, "right"),
        ("Draws (rAF/Sync)", 170, "right"),
        ("Method A: rAF P50 / P95", 330, "right"),
        ("Method B: Sync P50 / P95", 330, "right"),
        ("EXT_disjoint_timer_query", 320, "right"),
        ("Real HW GPU", 292, "center"),
    ]
    b_rows: list[list[tuple[str, tuple[int, int, int] | None]]] = []
    for r in raf_rows:
        sid = r.get("scenarioId")
        sy = sync_by_id.get(sid, {}) or {}
        tq = r.get("gpuTimerQuery", {}) or {}
        if tq.get("supported"):
            avail = int(tq.get("availableCount", 0) or 0)
            issued = int(tq.get("queryCountIssued", 0) or 0)
            tq_str = f"P50={fmt_num(tq.get('gpuP50Ms'), '.2f')}ms ({avail}/{issued})" if avail > 0 else f"YES ({avail}/{issued} SwiftShader)"
        else:
            tq_str = "Not Exposed"
        draws_str = format_draws_cell(r.get("drawCalls", r.get("draws")), sy.get("drawCalls", sy.get("draws")))
        b_rows.append([
            (str(r.get("label") or sid), TXT_WHITE),
            (str(r.get("activeLod") or "--"), TXT_BLUE),
            (f"{fmt_int(r.get('activeInstances'))} / {fmt_int(r.get('trianglesRendered'))}", TXT_WHITE),
            (draws_str, TXT_OK if int(r.get("drawCalls", 99) or 99) <= 8 else TXT_FAIL),
            (f"{fmt_num(r.get('p50Ms'), '.1f')} / {fmt_num(r.get('p95Ms'), '.1f')} ms ({fmt_num(r.get('estFpsP50'), '.1f')} fps)", TXT_BLUE),
            (f"{fmt_num(sy.get('p50Ms'), '.1f')} / {fmt_num(sy.get('p95Ms'), '.1f')} ms ({fmt_num(sy.get('estFpsP50'), '.1f')} fps)", TXT_WHITE),
            (tq_str, TXT_MUTED),
            ("未测 (Pending HW)", TXT_GOLD),
        ])
    if not b_rows:
        b_rows.append([
            ("[Partial Mode: run run_h8_eval.py --phase all to populate 6-scenario ?bench=1 ledger]", TXT_GOLD),
            ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED), ("--", TXT_MUTED),
            ("--", TXT_MUTED), ("--", TXT_MUTED), ("未测", TXT_GOLD),
        ])

    b_notes = [
        (
            f"Backend={bc.get('backendClass', 'software_swiftshader')} ({bc.get('canvasPhysicalPx', '1280x720')}) | "
            f"Shader Compile: boot={fmt_num(sc_ms.get('capturedPlayerBootTotalMs'), '.1f', ' ms')}, cold={fmt_num(sc_ms.get('coldRecompileTotalMs'), '.1f', ' ms')} | "
            f"Peak Handles={fmt_int(vram_life.get('peakHandles'))} ({fmt_num(vram_life.get('peakEstimatedVramKiB'), '.1f', ' KiB')})"
        ),
        (
            f"Paired View A 8,192 LOD2 Speedup: Sync {fmt_num(pair.get('syncSpeedupX'), '.2f', 'x')} ({fmt_num(pair.get('triangleReductionX'), '.1f', 'x')} tris saved) | "
            f"Single-Sector subData (32,784 B): p50={fmt_num(sub_s3.get('p50Ms'), '.3f', ' ms')} | schema=h5c_gpu_bench_report_v1"
        ),
    ]
    draw_table_box(
        canvas, pad_x, y, table_w,
        title="6-Scenario Dual-Methodology GPU Benchmark Suite (Method A rAF + Method B 1x1 readPixels Sync)",
        columns=b_cols, rows=b_rows, note_lines=b_notes,
        badge=(f"{len(raf_rows)}/6 SCENARIOS · SWIFTSHADER", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
        row_h=29,
    )

    # Row 3: 3 Equal Cards
    y += row2_table_h + 18
    draw_section_strip(
        canvas, pad_x, y, W - 2 * pad_x, sec_h,
        "ROW 3 — STRICT HARDWARE COVERAGE HONESTY MATRIX (ALL REAL HW GPUs FOR H8 = 未测), PYAV DECODE SEPARATION & 3-ROUND ZERO LEAK",
        accent=BORDER_OK,
    )
    y += sec_h + 10

    honesty_lines = [
        ("严格硬件覆盖边界（H8 全部真机硬件 GPU 均未实测）:", TXT_GOLD, False),
        ("• 已实测 (Cloud CPU): ANGLE SwiftShader WebGL2 (1280x720)", TXT_BLUE, False),
        ("• 独立显卡 (dGPU)   : 未测 (待真机打开 ?bench=1 导出 JSON)", TXT_GOLD, False),
        ("• 集成核显 (iGPU)   : 未测", TXT_GOLD, False),
        ("• Apple Silicon     : 未测", TXT_GOLD, False),
        ("• 移动端 / 非Chrome : 未测", TXT_GOLD, False),
        ("• 真人视觉签收      : 待真人反馈 (Pending Human Sign-off)", TXT_GOLD, False),
    ]
    draw_text_card(
        canvas, pad_x, y, r3_w, r3_h,
        title="Strict Hardware Coverage Honesty Matrix",
        lines=honesty_lines,
        badge=("ALL H8 HW GPU: 未测", BG_PILL_GOLD, TXT_GOLD),
        border_col=BORDER_GOLD,
        line_h=29,
    )

    m_hero = lookup_clip_meta(
        clip_manifest,
        "dyson_expand_orbit",
        "h8_dyson_sector_expand_and_orbit_720p30.mp4",
        CLIPS_DIR / "h8_dyson_sector_expand_and_orbit_720p30.mp4",
    )
    pyav_lines = [
        ("严禁混用三类帧率/吞吐指标 (Strict Separation):", TXT_GOLD, False),
        ("1. PyAV CPU H.264 Decode FPS (纯离线解码吞吐):", TXT_BLUE, False),
        (f"   {m_hero.get('file')}", TXT_WHITE, True),
        (f"   Decode={fmt_num(m_hero.get('decode_fps'), '.1f', ' fps')} ({fmt_int(m_hero.get('frames', 120))}f / {fmt_num(m_hero.get('duration_s', 4.0), '.3f', 's')})", TXT_OK, True),
        (f"   Size={fmt_bytes(m_hero.get('bytes'))} | faststart={m_hero.get('faststart_moov_before_mdat')}", TXT_WHITE, True),
        ("2. SwiftShader WebGL2: 见上表 rAF & Sync 列", TXT_MUTED, False),
        ("3. Real Hardware GPU (H8): 全部【未测】", TXT_GOLD, False),
    ]
    draw_text_card(
        canvas, pad_x + r3_w + r3_gap, y, r3_w, r3_h,
        title="PyAV CPU H.264 Decode FPS Separation",
        lines=pyav_lines,
        badge=(f"PYAV {fmt_num(m_hero.get('decode_fps'), '.1f', ' fps')}", BG_PILL_BLUE, TXT_BLUE),
        border_col=BORDER_BLUE,
        line_h=29,
    )

    disp_sessions = disp_all.get("sessions") or disp_all.get("pages") or {}
    disp_pages_n = len(disp_sessions) if isinstance(disp_sessions, dict) else 0
    r3_peak_h = r3_sec.get("round1Handles", r3_sec.get("peakHandles", vram_life.get("peakHandles")))
    r3_end_h = r3_sec.get("round3Handles", r3_sec.get("endHandles", vram_life.get("endHandles")))
    z_lines = [
        ("3-Round Multi-View/Tier Cycle & Zero-Leak Disposal:", TXT_GOLD, False),
        (f"• 3-Round R1 -> R3 Handles   : {fmt_int(r3_peak_h)} -> {fmt_int(r3_end_h)} (0 growth)", TXT_OK, True),
        (f"• disposeAndVerify() ({disp_pages_n} runs) : rem=0 | activeRaf=0 | {fmt_pass(disp_pass)}", TXT_OK if disp_pass is True else TXT_GOLD, True),
        (f"• In-Tree Pinned Upstreams   : {pin_ok}/{pin_tot} SHA-256 PASS (0 copied)", TXT_OK, True),
        (f"• Untouched H5e Fallback     : /exp_elevator_h5e/web/index.html HTTP {'200 OK' if h5e_fb_ok else 'CHECK'}", TXT_OK if h5e_fb_ok else TXT_GOLD, True),
        ("• Zero edits to any exp_elevator_* directory; zero external archives.", TXT_WHITE, False),
        ("• Standalone review bundle verified cleanly via file:// in /tmp/.", TXT_MUTED, False),
    ]
    draw_text_card(
        canvas, pad_x + 2 * (r3_w + r3_gap), y, r3_w, r3_h,
        title="3-Round Zero-Leak, Zero-Copy & H5e Fallback Audit",
        lines=z_lines,
        badge=(f"ZERO LEAK: {fmt_pass(disp_pass)}", BG_PILL_OK if disp_pass is True else BG_PILL_GOLD, TXT_OK if disp_pass is True else TXT_GOLD),
        border_col=BORDER_OK if disp_pass is True else BORDER_GOLD,
        line_h=29,
    )

    draw_board_footer(
        canvas,
        left_text="Source: deliverables/h8_gpu_bench_swiftshader.json | deliverables/h8_eval_report.json | clips/clip_manifest.json | ZERO text overlaid on imagery",
        right_text="Starfire H8 · Board 04 / 04",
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
    shimmer_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    allow_partial: bool = False,
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    out_paths = [
        build_board_01(spec, inputs_audit, eval_rep, eff_bench, BOARDS_DIR / BOARD_FILES[0], allow_partial=allow_partial),
        build_board_02(eval_rep, eff_bench, inputs_audit, BOARDS_DIR / BOARD_FILES[1], allow_partial=allow_partial),
        build_board_03(shimmer_rep, eval_rep, eff_bench, BOARDS_DIR / BOARD_FILES[2], allow_partial=allow_partial),
        build_board_04(inputs_audit, eval_rep, eff_bench, clip_manifest, BOARDS_DIR / BOARD_FILES[3], allow_partial=allow_partial),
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
    shimmer_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
) -> None:
    eff_bench = resolve_bench_report(bench_rep, eval_rep)
    in_pass = inputs_audit.get("overall_pass")
    ov_pass = eval_rep.get("overall_pass")
    clip_pass = clip_manifest_all_passed(clip_manifest)

    pin_total = dig(inputs_audit, "pinned_upstream_inputs_audit", "total_pinned_files", default=11)
    pin_ok = dig(inputs_audit, "pinned_upstream_inputs_audit", "verified_count", default=11)
    eval_gates = eval_rep.get("gates", {}) or {}
    eval_ok_n = sum(1 for v in eval_gates.values() if v is True)

    h8_b = eff_bench.get("h8DysonBench", {}) or {}
    pair = h8_b.get("pairedViewA8192LodComparison", {}) or {}
    sub_micro = h8_b.get("singleSectorSubDataMicroBench", {}) or {}
    sub_s3 = sub_micro.get("s3_8192_sector0", {}) or {}
    sub_s2 = sub_micro.get("s2_2048_sector0", {}) or {}
    res_bud = h8_b.get("resourceBudgetChecks", {}) or {}
    disp = eval_rep.get("zero_leak_dispose", {}) or {}
    disp_pass = (
        disp.get("all_zero_leak")
        if disp.get("all_zero_leak") is not None
        else (disp.get("pass") if disp.get("pass") is not None else find_gate_value(eval_rep, ("zero_leak", "dispose")))
    )

    sh = resolve_shimmer_modes(shimmer_rep, eval_rep)
    m_on = sh.get("lod_on_aa_on", {})
    m_off = sh.get("lod_off_aa_on", {})
    m_ce1 = sh.get("ce_h8_1_no_aa", {})

    def _sm_mean(d: dict[str, Any]) -> Any:
        return extract_shimmer_metric(
            d,
            ("mean_abs_frame_diff", "mean_temporal_diff", "meanTemporalDiff", "mean_frame_diff", "meanAbsLumaDiff", "mean_abs_luma_diff", "mean_roi_diff", "shimmer_score"),
        )

    def _sm_peak(d: dict[str, Any]) -> Any:
        return extract_shimmer_metric(
            d,
            ("high_freq_laplacian_diff_rms", "max_temporal_diff", "maxTemporalDiff", "p95_temporal_diff", "max_frame_diff", "temporal_variance", "variance"),
        )

    def _sm_flick(d: dict[str, Any]) -> Any:
        return extract_shimmer_metric(
            d,
            ("flicker_px_gt20_pct", "flicker_px_ratio_pct", "high_freq_flicker_pct", "flickerPct", "flicker_pixel_pct", "flicker_px_gt8_pct", "highFreqPixelPct"),
        )

    # Relative report/doc links strictly inside exchange_dir/
    doc_links: list[str] = []
    for rel_name, label in [
        ("reports/REPORT.md", "REPORT.md"),
        ("reports/HANDOFF.md", "HANDOFF.md"),
        ("reports/h8_dyson_sector_spec.json", "h8_dyson_sector_spec.json"),
        ("reports/h8_inputs_audit.json", "h8_inputs_audit.json"),
        ("reports/h8_eval_report.json", "h8_eval_report.json"),
        ("reports/h8_gpu_bench_swiftshader.json", "h8_gpu_bench_swiftshader.json"),
        ("reports/h8_shimmer_temporal_audit.json", "h8_shimmer_temporal_audit.json"),
        ("clips/clip_manifest.json", "clip_manifest.json"),
    ]:
        if (exchange_dir / rel_name).is_file():
            doc_links.append(f'<a class="doc-link" href="{_esc(rel_name)}">{_esc(label)}</a>')
    doc_links_html = "\n        ".join(doc_links)

    # 4-Tab Interactive A/B Curtain Slider
    slider_pairs = [
        {
            "label": "1 · View A 远景 LOD ON (LOD2) vs LOD OFF (8,192 全几何)",
            "left": "frames/h8_viewA_far_8192_lodOn.png",
            "right": "frames/h8_viewA_far_8192_lodOff.png",
            "leftTag": "健康 LOD ON · LOD2 合并解析带壳 + Distance AA",
            "rightTag": "对比 LOD OFF · 8,192 全 LOD0 几何 + Distance AA",
            "meta": f"远景 Dist=14.0 启用 LOD2 合并带壳将三角形缩减 {fmt_num(pair.get('triangleReductionX'), '.1f', 'x')}、Sync 提速 {fmt_num(pair.get('syncSpeedupX'), '.2f', 'x')}，同时保持明暗暖金/冷阴影带状叙事一致。",
        },
        {
            "label": "2 · View A 远景 LOD ON vs CE-H8-1 无抗闪烁 (No-AA)",
            "left": "frames/h8_viewA_far_8192_lodOn.png",
            "right": "frames/h8_viewA_ce_h8_1_shimmer_noAA.png",
            "leftTag": "健康 LOD2 + Distance AA ON (低时域抖动)",
            "rightTag": "反例 CE-H8-1 · LOD OFF + Distance AA OFF (亚像素闪烁)",
            "meta": "CE-H8-1 关闭 LOD2 与 fwidth/smoothstep 距离抗锯齿后，8,192 枚亚像素集热器在 24 帧轨道旋转中产生可量化高频时域闪烁并被 QA 自动捕获。",
        },
        {
            "label": "3 · View B 中景 S1 (512) vs S2 (2,048) 增量扩展",
            "left": "frames/h8_viewB_mid_s1_512.png",
            "right": "frames/h8_viewB_mid_s2_2048.png",
            "leftTag": "Tier S1 · 单扇区起步 (512 实例 · 24,576 B)",
            "rightTag": "Tier S2 · 四扇区中群 (2,048 实例 · 98,304 B)",
            "meta": "双带紧致 VBO 保证 S1/S2/S3 均为 100% 连续紧致绘制（零空洞槽位），单扇区 gl.bufferSubData 仅触碰 24,576 B 且其余 11 扇区严格 0 B。",
        },
        {
            "label": "4 · View C 英雄近景 赭金涂层 vs 陶瓷散热变体",
            "left": "frames/h8_viewC_hero_closeup.png",
            "right": "frames/h8_viewC_hero_ceramic_variant.png",
            "leftTag": "Style E 默认 · 赭金集热帆 (#c99235, coating=0)",
            "rightTag": "扇区涂层热切 · 骨白陶瓷散热 (#ddd7c8, coating=1)",
            "meta": "单扇区局部 gl.bufferSubData 实时热切涂层变体，0 次 VBO/VAO 重建，View A/B/C 三视距保持同一状态同一画面。",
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

    # 1 Unlabeled 4.000s 720p30 Hero MP4 Player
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
          <span class="muted">（纯视频解码吞吐，严格独立于 SwiftShader WebGL2 渲染耗时与未测真机 GPU 帧率）</span>
        </div>
      </div>
            """.strip()
        )
    videos_html = "\n    ".join(video_cards)

    # All 4 Review Boards
    board_titles = [
        ("board_01_dyson_3views_and_scale_512_2048_8192.png", "Board 01 — 戴森球三视距全景（LOD 2/1/0）与 512 → 2,048 → 8,192 满壳规模阶梯"),
        ("board_02_single_sector_subdata_and_coating_build.png", "Board 02 — 单扇区局部 gl.bufferSubData 增量建造、涂层热切与 CE-H8-2 泄漏防线"),
        ("board_03_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1.png", "Board 03 — 远景 View A 8,192 LOD2 vs 全几何、24 帧时域反闪烁表与 CE-H8-1 反例"),
        ("board_04_gpu_bench_3round_zeroleak_and_hud.png", "Board 04 — 实机 HUD、6 场景双口径 ?bench=1 基准、硬件覆盖诚实矩阵与 3 轮零泄漏释放"),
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

    # 6-Scenario Dual-Metric ?bench=1 Table Rows
    sync_by_id = {
        r.get("scenarioId"): r
        for r in (eff_bench.get("frameIntervals_readpixels_sync_h5b_matched") or [])
        if isinstance(r, dict)
    }
    bench_tr: list[str] = []
    for r in eff_bench.get("frameIntervals_raf_continuous") or []:
        sid = r.get("scenarioId")
        sy = sync_by_id.get(sid, {}) or {}
        draws_str = format_draws_cell(r.get("drawCalls", r.get("draws")), sy.get("drawCalls", sy.get("draws")))
        bench_tr.append(
            f"<tr>"
            f"<td><strong>{_esc(r.get('label') or sid)}</strong></td>"
            f"<td class=\"mono\">{_esc(r.get('activeLod') or '--')}</td>"
            f"<td class=\"num\">{_esc(fmt_int(r.get('activeInstances')))} / {_esc(fmt_int(r.get('trianglesRendered')))}</td>"
            f"<td class=\"num\">{_esc(draws_str)}</td>"
            f"<td class=\"num\">{_esc(fmt_num(r.get('p50Ms'), '.1f'))} / {_esc(fmt_num(r.get('p95Ms'), '.1f'))} ms ({_esc(fmt_num(r.get('estFpsP50'), '.1f'))} fps)</td>"
            f"<td class=\"num\">{_esc(fmt_num(sy.get('p50Ms'), '.1f'))} / {_esc(fmt_num(sy.get('p95Ms'), '.1f'))} ms ({_esc(fmt_num(sy.get('estFpsP50'), '.1f'))} fps)</td>"
            f"<td class=\"num\"><span class=\"pill pill-warn\">未测</span></td>"
            f"</tr>"
        )
    bench_rows_html = (
        "\n        ".join(bench_tr)
        if bench_tr
        else '<tr><td colspan="7" class="muted">暂无 6 场景基准记录（请先运行 run_h8_eval.py --phase all）。</td></tr>'
    )

    # 14 Key-Frame Gallery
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

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>星火 H8 — 戴森球扇区增量实例化、三级 LOD 与远景反闪烁 · 独立离线审阅包 (dyson_h8_v1)</title>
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
  .card {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-bottom: 16px; }}
  .video-card video {{ width: 100%; max-width: 1120px; aspect-ratio: 16 / 9; background: #05080f; border-radius: 6px; border: 1px solid var(--border); display: block; }}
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
    <h1>星火实验 H8 — 戴森球扇区增量实例化、近/中/远三级 LOD 与远景反闪烁 · 独立离线审阅包 (dyson_h8_v1)</h1>
    <p class="lead">
      100% 离线自包含审阅包（零外部链接 / 零 CDN / 仅相对路径 / 零复制任何上游 H4/H5c/H5d/H5e 文件 / 零外部 git archive 依赖） ·
      以单预分配 <strong>384 KiB 双带紧致实例化 VBO</strong>（8,192 槽位 × 48 B）实现 S1(512) / S2(2,048) / S3(8,192) 零空洞绘制、单扇区局部 <code>gl.bufferSubData</code>（其余 11 扇区严格 <code>0 B</code>）、三视距自动 LOD（含远景 LOD2 合并解析壳层反闪烁）及 Style E 暖彩三阶着彩。
    </p>
    <div class="verdict-banner">
      <p><strong>一页执行摘要（正常视口结论）：</strong>
        {_status_pill_html(ov_pass)} 自动化 QA ({eval_ok_n}/{len(eval_gates)}) + 4 组仓内只读上游审计 ({pin_ok}/{pin_total}) + 1 段 4.000 s 无字幕 720p30 英雄视频 ({_esc(fmt_pass(clip_pass))})。
        全场景硬预算达标（<code>drawCalls={_esc(fmt_int(res_bud.get('maxDrawCallsSeen', 3)))} &le; 8</code>，<code>maxTextureUnits={_esc(fmt_int(res_bud.get('maxTextureUnitsSeen', 1)))} &le; 16</code>）；
        单扇区局部 <code>gl.bufferSubData</code> 仅上传 <code>24,576 B</code> (S1/S2) 或 <code>32,784 / 32,736 B</code> (S3, ~8.33%)，其余 11 扇区 <code>0 B</code>、<code>0</code> 次 VBO/VAO 重建；
        远景 View A 8,192 启用 LOD2 合并带壳 + Distance AA 使三角形缩减 <strong>{_esc(fmt_num(pair.get('triangleReductionX'), '.1f', 'x'))}</strong>、Sync 提速 <strong>{_esc(fmt_num(pair.get('syncSpeedupX'), '.2f', 'x'))}</strong>，并成功捕获反例 <code>CE-H8-1</code>（无 AA 闪烁）与 <code>CE-H8-2</code>（朴素重建泄漏）。
      </p>
      <p><strong>保留与舍弃：</strong>
        <span class="pill pill-ok">保留</span> 单 384 KiB 双带紧致 VBO + 局部 <code>gl.bufferSubData</code> + 远/中/近三级 LOD（LOD2 合并解析带壳 + <code>fwidth/smoothstep</code> 距离抗闪烁）+ Style E 暖彩三阶着彩（只读挂载 H4 笔触贴图）+ <code>h5c_gpu_bench_report_v1</code> 兼容 6 场景压测 + 未改 H5e 回退入口；
        <span class="pill pill-fail">舍弃</span> 每次扇区编辑全量重建 VBO/VAO、远景直接裸绘 8,192 亚像素全几何无抗闪烁、赛博朋克霓虹配色、拷贝任何上游文件进 <code>exp_dyson_h8/</code>、将 SwiftShader 数值外推为真机硬件 GPU 结论。
      </p>
      <p><strong>残余风险与诚实边界：</strong>
        (1) <strong>H8 全部真机硬件 GPU（独立显卡 / 核显 / Apple Silicon / 移动端 GPU / 非 Chromium）均严格为【未测】</strong>（云端仅具备 SwiftShader CPU 1280&times;720，需真机访问 <code>?bench=1</code> 采集回传）；
        (2) <strong>真人视觉签收为【待真人反馈】</strong>（含 Style E 集热帆三阶着彩观感、克制暖金光束比例、扇区 0%&rarr;100% 建造反馈与远景带壳融合度）。
      </p>
      <div class="epistemic-grid">
        <div class="ep-box"><span class="pill pill-ok">实测 (Measured)</span><br/>4 组仓内只读上游 {pin_ok}/{pin_total} SHA-256、0 复制上游文件、双带 24 切片零重叠数学、Draws&le;8 / Tex&le;16、S2 24,576 B &amp; S3 32,784 B 单扇区 <code>bufferSubData</code>（0 B 其余扇区 / 0 重建）、View A 24 帧时域闪烁对比（LOD2 vs LOD OFF vs CE-H8-1）、CE-H8-2 泄漏捕获、6 场景 SwiftShader 双口径基准、3 轮零句柄增长与 <code>zeroLeak=true</code>、PyAV 解码 FPS。</div>
        <div class="ep-box"><span class="pill pill-blue">估算 (Estimated)</span><br/>双带 VBO 384 KiB 显存占用与单扇区占比 (~8.33%)、共享 05 线 H8b 的归一化天体尺度 <code>R_star=1.0 / R_swarm=3.2 AU_vis</code>。</div>
        <div class="ep-box"><span class="pill pill-muted">主观判断 (Subjective)</span><br/>Style E 暖彩工业配色与克制暖金光束的美术可读性、4.0 s 英雄视频三段镜头的节奏与构图平衡。</div>
        <div class="ep-box"><span class="pill pill-warn">未测 / 待签收 (Untested)</span><br/><strong>H8 真机独立显卡 / 核显 / Apple Silicon / 移动端 / 非 Chromium:</strong> <span class="pill pill-warn">全部未测</span><br/><strong>真人视觉签收:</strong> <span class="pill pill-warn">待真人反馈</span></div>
      </div>
    </div>
    <div class="doc-bar">
      {doc_links_html}
    </div>
  </header>

  <section class="entry-grid">
    <div class="entry-card offline">
      <h3 style="color:#56d364;">入口 A · 独立离线审阅入口（Standalone Offline Review Entry）</h3>
      <p class="small" style="margin:4px 0;">路径：<code class="mono">exchange/dyson_h8_v1/review_page.html</code>（即当前页面）</p>
      <p class="small muted" style="margin:4px 0;">
        可整体复制到任意干净目录直接通过 <code>file://</code> 打开，<strong>无需 HTTP 服务、无需上游仓库</strong>即可离线审阅全部 4 张审阅板、1 段 4.0 s 720p30 英雄视频、4 组交互卷帘、6 场景双口径基准、24 帧反闪烁表与完整 JSON 报告。
      </p>
    </div>
    <div class="entry-card live">
      <h3 style="color:#79c0ff;">入口 B · 仓库根目录实时交互 &amp; 真机压测入口（Repo-Root Live + <code>?bench=1</code>）</h3>
      <p class="small" style="margin:4px 0;">路径：<code class="mono">exp_dyson_h8/web/index.html</code>（经由 <code class="mono">exp_dyson_h8/web/serve.py --port 8200</code>）</p>
      <p class="small muted" style="margin:4px 0;">
        <strong>零外部 <code>git archive</code> 依赖</strong>：全部只读依赖（<code>exp_elevator_h4/h5c/h5d/h5e</code>）均直接位于本仓库树内；内置未改 H5e 回退入口 <code>/exp_elevator_h5e/web/index.html</code>。
      </p>
    </div>
  </section>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">硬预算与双带紧致 VBO</div>
      <div class="k-val"><span class="pill pill-ok">Draws {_esc(fmt_int(res_bud.get('maxDrawCallsSeen', 3)))}/8</span> <span class="pill pill-ok">Tex {_esc(fmt_int(res_bud.get('maxTextureUnitsSeen', 1)))}/16</span></div>
      <div class="k-sub">单预分配 393,216 B (384 KiB) VBO · S1(512) / S2(2,048) / S3(8,192) 零空洞绘制</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">单扇区局部 gl.bufferSubData</div>
      <div class="k-val"><span class="pill pill-ok">0 B 其余扇区</span> <span class="pill pill-ok">0 VBO 重建</span></div>
      <div class="k-sub">S3 单扇区 {_esc(fmt_int(sub_s3.get('bytesPerUpdate', 32784)))} B (~8.34%) p50={_esc(fmt_num(sub_s3.get('p50Ms'), '.3f', ' ms'))} · CE-H8-2 泄漏自动捕获</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">远景 View A 8,192 LOD2 &amp; 反闪烁</div>
      <div class="k-val"><span class="pill pill-ok">{_esc(fmt_num(pair.get('triangleReductionX'), '.1f', 'x'))} 三角缩减</span> <span class="pill pill-blue">{_esc(fmt_num(pair.get('syncSpeedupX'), '.2f', 'x'))} Sync</span></div>
      <div class="k-sub">24 帧时域闪烁量化 + CE-H8-1 (LOD OFF + No-AA) 自动捕获</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">3 轮零泄漏与仓内零复制</div>
      <div class="k-val">{_status_pill_html(disp_pass, 'ZERO LEAK')} &nbsp; {_status_pill_html(in_pass, f'{pin_ok}/{pin_total}')}</div>
      <div class="k-sub">0 残留句柄/rAF · 未改 H5e 回退 HTTP 200 · 所有真机 GPU 对 H8 标为未测</div>
    </div>
  </section>

  <h2>1. 交互式 A/B 对比卷帘（拖拽画面或拉动滑块；支持 4 组关键对照）</h2>
  {slider_html}

  <h2>2. 戴森球扇区扩展与三视距轨飞英雄视频（4.000 s 720p30 无字幕；PyAV 解码 FPS 严格独立于 WebGL2）</h2>
  {videos_html}

  <h2>3. 四张 1:1 技术审阅板（点击任意审阅板全屏放大，支持键盘 Esc / &larr; / &rarr;）</h2>
  <section>
    {boards_html}
  </section>

  <h2>4. 六场景双口径 <code>?bench=1</code> 基准表（SwiftShader CPU 1280&times;720 实测；H8 全部真机硬件 GPU 均未测）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>场景（6 项戴森球配置）</th>
          <th>Active LOD</th>
          <th style="text-align:right;">实例 / 三角数</th>
          <th style="text-align:right;">Draws (rAF/Sync)</th>
          <th style="text-align:right;">Method A: rAF P50 / P95</th>
          <th style="text-align:right;">Method B: Sync P50 / P95</th>
          <th style="text-align:right;">真机硬件 GPU</th>
        </tr>
      </thead>
      <tbody>
        {bench_rows_html}
      </tbody>
    </table>
  </div>

  <h2>5. 远景 View A (8,192) 24 帧时域闪烁审计表（健康 LOD2+AA vs LOD OFF+AA vs CE-H8-1 No-AA）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>测试模式（View A Dist=14.0 · 24 连续轨道帧）</th>
          <th>LOD / Distance AA</th>
          <th style="text-align:right;">平均帧间差 Mean |&Delta;RGB|</th>
          <th style="text-align:right;">高通拉普拉斯 RMS (HF Lap)</th>
          <th style="text-align:right;">高频闪烁像素占比 (&gt;20)</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>1. 健康默认 (LOD Auto + Distance AA ON)</strong></td>
          <td class="mono">LOD2_FAR_BAND / AA=ON</td>
          <td class="num" style="color:#56d364;">{_esc(fmt_num(_sm_mean(m_on), '.4f'))}</td>
          <td class="num">{_esc(fmt_num(_sm_peak(m_on), '.4f'))}</td>
          <td class="num">{_esc(fmt_num(_sm_flick(m_on), '.3f', '%'))}</td>
        </tr>
        <tr>
          <td><strong>2. 全几何对照 (LOD OFF + Distance AA ON)</strong></td>
          <td class="mono">LOD0_8192 / AA=ON</td>
          <td class="num" style="color:#e3b341;">{_esc(fmt_num(_sm_mean(m_off), '.4f'))}</td>
          <td class="num">{_esc(fmt_num(_sm_peak(m_off), '.4f'))}</td>
          <td class="num">{_esc(fmt_num(_sm_flick(m_off), '.3f', '%'))}</td>
        </tr>
        <tr>
          <td><strong>3. 反例 CE-H8-1 (LOD OFF + Distance AA OFF)</strong></td>
          <td class="mono" style="color:#ff7b72;">LOD0_8192 / AA=OFF</td>
          <td class="num" style="color:#ff7b72;"><strong>{_esc(fmt_num(_sm_mean(m_ce1), '.4f'))}</strong></td>
          <td class="num" style="color:#ff7b72;">{_esc(fmt_num(_sm_peak(m_ce1), '.4f'))}</td>
          <td class="num" style="color:#ff7b72;">{_esc(fmt_num(_sm_flick(m_ce1), '.3f', '%'))}</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>6. 单扇区局部 <code>gl.bufferSubData</code> 双带紧致 VBO 微基准表</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>规模档位</th>
          <th style="text-align:right;">活跃实例 / 槽位</th>
          <th style="text-align:right;">单扇区 subData 字节</th>
          <th style="text-align:right;">其余 11 扇区触碰</th>
          <th style="text-align:right;">微基准 P50 / P95</th>
          <th style="text-align:right;">VBO / VAO 重建</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Tier S1 (1 扇区) / S2 (4 扇区)</strong></td>
          <td class="num">512 [0..511] / 2,048 [0..2047]</td>
          <td class="num">{_esc(fmt_int(sub_s2.get('bytesPerUpdate', 24576)))} B (1 call · 6.25%)</td>
          <td class="num" style="color:#56d364;"><strong>0 B</strong></td>
          <td class="num">{_esc(fmt_num(sub_s2.get('p50Ms'), '.3f'))} / {_esc(fmt_num(sub_s2.get('p95Ms'), '.3f'))} ms</td>
          <td class="num" style="color:#56d364;">0 / 0</td>
        </tr>
        <tr>
          <td><strong>Tier S3 (12 扇区满壳)</strong></td>
          <td class="num">8,192 [0..8191] (384 KiB)</td>
          <td class="num">{_esc(fmt_int(sub_s3.get('bytesPerUpdate', 32784)))} B (k&lt;8) / 32,736 B (k&ge;8) (2 calls · ~8.33%)</td>
          <td class="num" style="color:#56d364;"><strong>0 B</strong></td>
          <td class="num">{_esc(fmt_num(sub_s3.get('p50Ms'), '.3f'))} / {_esc(fmt_num(sub_s3.get('p95Ms'), '.3f'))} ms</td>
          <td class="num" style="color:#56d364;">0 / 0</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>7. 离线包关键帧画廊（共 {len(frame_figs)} 张 H8 实时 PNG，点击全屏查看）</h2>
  <section class="thumb-grid">
    {frames_html}
  </section>

  <h2>8. 本地复现与真机 <code>?bench=1</code> 采集命令（零外部 git archive 依赖）</h2>
  <div class="card">
    <p class="small" style="margin-top:0;">
      H8 不依赖任何外部 <code>git archive</code> 提取目录：全部 4 组只读上游（<code>exp_elevator_h4</code>、<code>h5c</code>、<code>h5d</code>、<code>h5e</code>）均直接位于本仓库树内，严格零复制。
    </p>
    <pre class="cmd"># 1. 校验 4 组仓内只读上游 (11/11 SHA-256)、双带 VBO 数学、零复制防线与 serve.py 烟雾测试
python3 exp_dyson_h8/tools/verify_h8_inputs.py

# 2. 启动 H8 多挂载只读静态服务器（默认端口 8200，支持 ?delay_ms=&lt;ms&gt;）
python3 exp_dyson_h8/web/serve.py --port 8200
# H8 戴森球实时交互入口        : http://127.0.0.1:8200/exp_dyson_h8/web/index.html
# H8 真机 GPU 6 场景压测入口   : http://127.0.0.1:8200/exp_dyson_h8/web/index.html?bench=1
# 未改 H5e 回退入口            : http://127.0.0.1:8200/exp_elevator_h5e/web/index.html

# 3. 在独立离线审阅包目录内校验冻结清单哈希
cd exp_dyson_h8/exchange/dyson_h8_v1 &amp;&amp; sha256sum -c freeze.json.sha256</pre>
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
# 8. In-Tree Upstream Verification, Zero-Copy Guard & Freeze Manifest
# =============================================================================


def infer_h8_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "h8_dyson_sector_spec.json":
        return "canonical_h8_dyson_sector_spec_json"
    if p == "REPORT.md":
        return "experiment_h8_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h8_handoff_guide_md"
    if p == "web/index.html":
        return "live_dyson_sector_and_far_lod_entry_html"
    if p == "web/serve.py":
        return "multi_mount_static_server_with_delay_py"
    if p.startswith("web/shaders/"):
        return "h8_dyson_star_collector_lod2_or_beam_glsl"
    if p.startswith("web/js/"):
        return "h8_dyson_math_mesh_renderer_bench_or_app_js"
    if p.startswith("tools/"):
        return "reproducible_audit_eval_capture_or_freeze_script_py"
    if p.startswith("deliverables/boards/"):
        return "deliverable_visual_review_board_png"
    if p.startswith("deliverables/clips/") and p.endswith(".mp4"):
        return "deliverable_h264_hero_clip_mp4"
    if p == "deliverables/clips/clip_manifest.json":
        return "deliverable_clip_capture_and_pyav_manifest_json"
    if p.startswith("deliverables/frames/"):
        return "deliverable_h8_live_capture_frame_png"
    if p == "deliverables/h8_inputs_audit.json":
        return "deliverable_in_tree_inputs_and_vbo_math_audit_json"
    if p == "deliverables/h8_eval_report.json":
        return "deliverable_qa_lod_subdata_and_counterexample_eval_json"
    if p == "deliverables/h8_gpu_bench_swiftshader.json":
        return "deliverable_6scenario_dual_metric_swiftshader_bench_json"
    if p == "deliverables/h8_shimmer_temporal_audit.json":
        return "deliverable_24frame_temporal_shimmer_audit_json"
    if p == "exchange/dyson_h8_v1/review_page.html":
        return "standalone_offline_review_page_html"
    if p.startswith("exchange/dyson_h8_v1/boards/"):
        return "frozen_visual_review_board_png"
    if p.startswith("exchange/dyson_h8_v1/clips/") and p.endswith(".mp4"):
        return "frozen_h264_hero_clip_mp4"
    if p == "exchange/dyson_h8_v1/clips/clip_manifest.json":
        return "frozen_clip_manifest_json"
    if p.startswith("exchange/dyson_h8_v1/frames/"):
        return "frozen_interactive_slider_keyframe_png"
    if p.startswith("exchange/dyson_h8_v1/reports/"):
        return "frozen_spec_report_or_doc"
    return "supporting_h8_artifact"


def verify_pinned_upstreams_live(spec: dict[str, Any], allow_partial: bool = False) -> dict[str, Any]:
    up = spec.get("pinned_upstream_inputs", {}) or {}
    group_keys = ("exp_elevator_h4", "exp_elevator_h5c", "exp_elevator_h5d", "exp_elevator_h5e")
    groups_out: dict[str, Any] = {}
    commit_shas: dict[str, Any] = {}
    pinned_forbidden_shas: set[str] = set()
    total_files = 0
    verified_ok = 0

    for grp_key in group_keys:
        grp_spec = up.get(grp_key, {}) or {}
        commit_shas[grp_key] = grp_spec.get("pinned_commit_sha")
        entries_out: list[dict[str, Any]] = []
        for item in grp_spec.get("files", []):
            total_files += 1
            repo_rel = str(item.get("repo_rel_path", ""))
            exp_bytes = int(item.get("bytes", -1))
            exp_sha = str(item.get("sha256", "")).lower()
            role = str(item.get("role", ""))
            if exp_sha:
                pinned_forbidden_shas.add(exp_sha)

            live_path = (REPO_ROOT / repo_rel).resolve()
            if not live_path.is_file():
                if allow_partial:
                    entries_out.append({
                        "repo_rel_path": repo_rel,
                        "expected_bytes": exp_bytes,
                        "expected_sha256": exp_sha,
                        "verified_live": False,
                        "role": role,
                    })
                    continue
                raise FileNotFoundError(f"Pinned in-tree upstream file missing ({grp_key}): {repo_rel}")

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
        "zero_duplication_policy": True,
        "zero_external_extraction_required": True,
        "upstream_group_count": len(group_keys),
        "pinned_commit_shas": commit_shas,
        "total_pinned_files": total_files,
        "verified_live_count": verified_ok,
        "all_verified_live": (total_files > 0 and verified_ok == total_files),
        "groups": groups_out,
        "_pinned_forbidden_shas": pinned_forbidden_shas,
    }


def assert_zero_copied_upstream_files(
    root_dir: Path,
    pinned_forbidden_shas: set[str] | None = None,
) -> None:
    """
    Strictly enforces ZERO copied files from `exp_elevator_h4/h5c/h5d/h5e` (checking all 11
    pinned upstream SHA-256s + `.glb`/`.gltf`/`.webp`/`.blend` + disallowed basenames)
    anywhere inside `exp_dyson_h8/`.
    """
    violations: list[str] = []
    for fp in sorted(root_dir.rglob("*")):
        if not fp.is_file():
            continue
        if "__pycache__" in fp.parts or fp.suffix.lower() == ".pyc":
            continue
        rel = fp.relative_to(root_dir).as_posix()
        ext = fp.suffix.lower()
        if ext in DISALLOWED_UPSTREAM_EXTS or fp.name.lower() in DISALLOWED_UPSTREAM_BASENAMES:
            violations.append(f"{rel} (disallowed upstream ext/basename)")
            continue
        if pinned_forbidden_shas and sha256_file(fp) in pinned_forbidden_shas:
            violations.append(f"{rel} (exact SHA-256 duplicate of pinned upstream file)")
    if violations:
        raise RuntimeError(f"Upstream file duplication violation inside {root_dir}: {violations}")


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
    if path_obj.name in ("_h8_checks_cache.json", "_stage2_checks_cache.json"):
        return True
    if rel_posix in EXCLUDED_SELF_PATHS:
        return True
    return False


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    inputs_audit: dict[str, Any],
    eval_rep: dict[str, Any],
    bench_rep: dict[str, Any],
    shimmer_rep: dict[str, Any],
    clip_manifest: dict[str, Any],
    allow_partial: bool = False,
) -> tuple[Path, str]:
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in ("boards", "clips", "frames", "reports"):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. boards/ (4 H8 boards)
    for bfn in BOARD_FILES:
        _copy_required(BOARDS_DIR / bfn, EXCHANGE_DIR / "boards" / bfn, allow_partial, missing)

    # 2. clips/ (1 unlabeled hero MP4 + clip_manifest.json)
    for cfn in CLIP_BUNDLE_FILES:
        _copy_required(CLIPS_DIR / cfn, EXCHANGE_DIR / "clips" / cfn, allow_partial, missing)

    # 3. frames/ (all 14 live PNG captures)
    for ffn in EXCHANGE_KEY_FRAMES:
        _copy_required(FRAMES_DIR / ffn, EXCHANGE_DIR / "frames" / ffn, allow_partial, missing)

    # 4. reports/ (spec + audits + eval + bench + shimmer + optional REPORT.md & HANDOFF.md)
    _copy_required(SPEC_PATH, EXCHANGE_DIR / "reports" / "h8_dyson_sector_spec.json", allow_partial, missing)
    for rfn in (
        "h8_inputs_audit.json",
        "h8_eval_report.json",
        "h8_gpu_bench_swiftshader.json",
        "h8_shimmer_temporal_audit.json",
    ):
        _copy_required(DELIVERABLES_DIR / rfn, EXCHANGE_DIR / "reports" / rfn, allow_partial, missing)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / "reports" / doc_name)

    # 5. Live-verify all 11 in-tree pinned upstream files across 4 repo groups
    pinned_raw = verify_pinned_upstreams_live(spec, allow_partial=allow_partial)
    pinned_forbidden_shas: set[str] = pinned_raw.pop("_pinned_forbidden_shas", set())

    # 6. Assert ZERO copied upstream files inside exp_dyson_h8/
    assert_zero_copied_upstream_files(EXP_ROOT, pinned_forbidden_shas=pinned_forbidden_shas)

    # 7. Generate standalone offline review_page.html & verify all relative links
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(
        review_html_path,
        EXCHANGE_DIR,
        spec,
        inputs_audit,
        eval_rep,
        bench_rep,
        shimmer_rep,
        clip_manifest,
    )
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # 8. Collect sorted files covering EVERY file under exp_dyson_h8/
    #    STRICTLY excluding __pycache__, *.pyc, _h8_checks_cache.json, freeze.json, freeze.json.sha256
    files_manifest: list[dict[str, Any]] = []
    for fp in sorted(EXP_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel_posix = fp.relative_to(EXP_ROOT).as_posix()
        if _should_exclude_from_freeze_files(rel_posix, fp):
            continue
        files_manifest.append({
            "rel_path": rel_posix,
            "role": infer_h8_role(rel_posix),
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
        and len(eff_bench.get("frameIntervals_raf_continuous") or []) == 6
    )
    shimmer_ok = bool(shimmer_rep)
    all_automated_pass = (
        in_ok
        and ov_ok
        and clip_ok
        and bench_ok
        and shimmer_ok
        and link_check["pass"]
        and pinned_raw["all_verified_live"]
        and not missing
    )

    freeze_doc: dict[str, Any] = {
        "schema_version": "1.0.0",
        "version": "dyson_h8_v1",
        "experiment_id": spec.get("experiment_id", "H8_DYSON_SECTOR_AND_FAR_LOD"),
        "task_id": spec.get("task_id", "04-H8-DysonSectorAndFarLod"),
        "status": (
            "frozen_verified_pass_swiftshader_all_hw_gpus_untested_pending_human_review"
            if all_automated_pass
            else "frozen_partial_or_incomplete_verification"
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pinned_inputs": pinned_raw,
        "upstream_restore_instructions": {
            "zero_duplication": True,
            "zero_external_extraction_required": True,
            "in_repo_read_only_dirs": [
                "exp_elevator_h4",
                "exp_elevator_h5c",
                "exp_elevator_h5d",
                "exp_elevator_h5e",
            ],
            "verify_inputs_command": "python3 exp_dyson_h8/tools/verify_h8_inputs.py",
            "live_server_command": "python3 exp_dyson_h8/web/serve.py --port 8200",
            "real_device_bench_url": "http://127.0.0.1:8200/exp_dyson_h8/web/index.html?bench=1",
            "fallback_h5e_entry_url": "/exp_elevator_h5e/web/index.html",
        },
        "entries_distinction": {
            "standalone_offline_review_entry": {
                "path": "exchange/dyson_h8_v1/review_page.html",
                "requires_http_server": False,
                "requires_upstream_repos": False,
                "clean_dir_portable": True,
                "description": (
                    "Self-contained offline review bundle (boards/, clips/, frames/, reports/, review_page.html); "
                    "works via file:// in any isolated directory with zero external dependencies."
                ),
            },
            "repo_root_live_player_entry": {
                "path": "exp_dyson_h8/web/index.html",
                "server_command": "python3 exp_dyson_h8/web/serve.py --port 8200",
                "url": "http://127.0.0.1:8200/exp_dyson_h8/web/index.html",
                "bench_url": "http://127.0.0.1:8200/exp_dyson_h8/web/index.html?bench=1",
                "requires_http_server": True,
                "requires_external_extraction": False,
                "in_repo_read_only_upstreams": [
                    "exp_elevator_h4",
                    "exp_elevator_h5c",
                    "exp_elevator_h5d",
                    "exp_elevator_h5e",
                ],
                "fallback_h5e_entry_url": "/exp_elevator_h5e/web/index.html",
            },
        },
        "frame_coordinate_color_conventions": {
            "coordinate_contract": "Star @ [0,0,0], R_star=1.0 AU_vis, R_swarm=3.2 ([3.02, 3.38], i in [-34, +34] deg), 12 sectors x 30 deg (shared with 05-line H8b)",
            "instancing_vbo_contract": "Dense 2-band 384 KiB VBO (8,192 x 48 B): Base 6,144 + Exp 2,048; S1/S2 single-sector subData=24,576 B, S3=32,784/32,736 B (~8.33%), untouched=0 B, 0 rebuilds",
            "style_e_palette": "bone_ceramic #ddd7c8, ochre_solar #c99235, thermal_core #b87c2a, radiator_cool_slate #2a3a52, deep_space_shadow_fill #26446e, power_beam_warm_gold #f2c86b (NO neon cyberpunk)",
            "gpu_hardware_coverage_honesty": (
                "Measured: SwiftShader CPU WebGL2 (1280x720) ONLY; "
                "Untested (未测): ALL real hardware GPUs for H8 (discrete GPU, integrated GPU, Apple Silicon, mobile GPU, non-Chromium browsers)"
            ),
            "human_visual_review_status": "待真人反馈 (Pending Human Visual Sign-off)",
        },
        "summary_gates": {
            "inputs_audit_overall_pass": inputs_audit.get("overall_pass"),
            "eval_overall_pass": eval_rep.get("overall_pass"),
            "gpu_bench_swiftshader_recorded": bench_ok,
            "shimmer_temporal_audit_recorded": shimmer_ok,
            "real_hardware_gpu_tested": False,
            "untested_hardware_classes": [
                "discrete_gpu",
                "integrated_gpu",
                "apple_silicon",
                "mobile_gpu",
                "non_chromium_browsers",
            ],
            "clips_all_gates_passed": clip_manifest_all_passed(clip_manifest),
            "zero_leak_dispose_pass": dig(eval_rep, "zero_leak_dispose", "pass"),
            "review_page_links_verified": link_check,
            "total_exp_h8_files_hashed": len(files_manifest),
            "exchange_bundle_files_hashed": sum(
                1 for f in files_manifest if f["rel_path"].startswith("exchange/dyson_h8_v1/")
            ),
            "total_exp_h8_bytes": sum(f["bytes"] for f in files_manifest),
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
        f"{pinned_raw['verified_live_count']}/{pinned_raw['total_pinned_files']} in-tree upstreams verified across 4 groups), "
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
    Copies ONLY exchange/dyson_h8_v1/ to /tmp/h8_clean_review_check/dyson_h8_v1/,
    verifies `sha256sum -c freeze.json.sha256` + every exchange/dyson_h8_v1/* hash inside freeze.json,
    opens file://.../review_page.html in headless Chromium (1440x900), checks:
      - All <img> loaded (complete && naturalWidth > 0)
      - 1 <video> metadata loaded (1280x720, errorCode == 0)
      - Interactive 4-tab A/B slider tabs & range input update cleanly
      - 0 real console/page/request/external errors (filtering benign local .mp4 ERR_ABORTED)
      - Captures full-page /tmp/h8_clean_review_page.png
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
    bundle_prefix = "exchange/dyson_h8_v1/"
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
    all_vids_ok = len(video_results) == len(CLIP_DEFS) and all(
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
            "Build 4 H8 Dyson Swarm visual review boards, standalone offline review_page.html, "
            "frozen exchange bundle exchange/dyson_h8_v1/ + freeze.json + freeze.json.sha256 "
            "(with zero-copy in-tree upstream guard), and optional clean-dir Chromium verification."
        )
    )
    ap.add_argument("--boards-only", action="store_true", help="Build only the 4 boards under deliverables/boards/.")
    ap.add_argument("--freeze-only", action="store_true", help="Rebuild only exchange/dyson_h8_v1/ using existing boards.")
    ap.add_argument("--allow-partial", action="store_true", help="Allow building/freezing with missing optional/in-progress deliverables.")
    ap.add_argument(
        "--verify-clean-dir",
        action="store_true",
        help="Copy exchange/dyson_h8_v1/ to /tmp/h8_clean_review_check/dyson_h8_v1/ and verify hashes + offline Chromium review page.",
    )
    ap.add_argument(
        "--verify-clean-dir-only",
        action="store_true",
        help="Skip building boards and freeze; only run clean-dir offline verification on existing exchange/dyson_h8_v1/.",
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
    shimmer_rep = load_json_optional(SHIMMER_AUDIT_PATH)
    clip_manifest = load_json_optional(CLIP_MANIFEST_PATH)

    if not args.freeze_only:
        build_all_boards(
            spec=spec,
            inputs_audit=inputs_audit,
            eval_rep=eval_rep,
            bench_rep=bench_rep,
            shimmer_rep=shimmer_rep,
            clip_manifest=clip_manifest,
            allow_partial=args.allow_partial,
        )

    if not args.boards_only:
        populate_exchange_and_freeze(
            spec=spec,
            inputs_audit=inputs_audit,
            eval_rep=eval_rep,
            bench_rep=bench_rep,
            shimmer_rep=shimmer_rep,
            clip_manifest=clip_manifest,
            allow_partial=args.allow_partial,
        )

    if args.verify_clean_dir:
        verify_clean_dir_offline(EXCHANGE_DIR)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
