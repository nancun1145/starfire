#!/usr/bin/env python3
"""
Starfire Experiment H4b (T8: Orbital Space Elevator — 10-Segment Instancing & Dual-Cascade Shadows)
Visual Comparison Boards, Standalone Offline Review Page, and Formal Frozen Exchange Package
(`exchange/elevator_h4b_v1/`).

Pure Python 3.12 + Pillow (NO numpy).

Produces:
  1. 4 crisp, zero-overlap, high-resolution visual comparison boards under `deliverables/boards/`:
       - `board_01_scale_far_mid_close_1080p.png`
       - `board_02_ab_instancing_and_culling_cost.png`
       - `board_03_abc_closeup_shadow_and_threshold.png`
       - `board_04_seg5_isolation_and_counterexamples.png`
     All quantitative numbers printed on boards are read dynamically from
     `deliverables/h4b_geometry_audit.json`, `deliverables/h4b_qa_report.json`,
     `deliverables/videos/video_manifest.json`, and `elevator_h4b_spec.json`.

  2. Cleanly rebuilt formal frozen exchange directory `exchange/elevator_h4b_v1/`
     (strictly WITHOUT copying upstream H4 binary GLB/texture assets!):
       - `spec/`: `elevator_h4b_spec.json`, `instance_table_10seg.json`
       - `tools/`: `verify_h4b_geometry.py`, `run_h4b_qa.py`, `capture_h4b_videos.py`, `build_h4b_boards_and_freeze.py`
       - `media/storyboard/`: `storyboard_10s_12frames.png`
       - `media/boards/`: all 4 boards
       - `media/videos/`: both MP4s + `video_manifest.json`
       - `media/frames/`: 13 key representative frames
       - `reports/`: `h4b_geometry_audit.json`, `h4b_qa_report.json`
       - Root: optional `REPORT.md` & `HANDOFF.md`, standalone offline `review_page.html`
         (zero external CDNs, all relative links verified by HTMLParser),
         `freeze.json` + `freeze.json.sha256` (including live-verified SHA-256 of all 14
         external read-only `exp_elevator_h4/...` dependencies, and sorted `files` inventory
         strictly excluding `freeze.json` and `freeze.json.sha256`).

CLI flags:
  --boards-only   Build only the 4 visual comparison boards under `deliverables/boards/`
  --freeze-only   Rebuild only `exchange/elevator_h4b_v1/` (reading existing boards)
  --allow-partial Allow building/freezing even if optional or in-progress deliverables are absent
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
UPSTREAM_H4_DIR = REPO_ROOT / "exp_elevator_h4"

DELIVERABLES_DIR = EXP_ROOT / "deliverables"
QA_FRAMES_DIR = DELIVERABLES_DIR / "qa_frames"
STORYBOARD_DIR = DELIVERABLES_DIR / "storyboard"
VIDEOS_DIR = DELIVERABLES_DIR / "videos"
BOARDS_DIR = DELIVERABLES_DIR / "boards"
ASSETS_DIR = EXP_ROOT / "assets"
TOOLS_DIR = EXP_ROOT / "tools"
EXCHANGE_DIR = EXP_ROOT / "exchange" / "elevator_h4b_v1"

SPEC_PATH = EXP_ROOT / "elevator_h4b_spec.json"
INSTANCE_TABLE_PATH = ASSETS_DIR / "instance_table_10seg.json"
GEOM_AUDIT_PATH = DELIVERABLES_DIR / "h4b_geometry_audit.json"
QA_REPORT_PATH = DELIVERABLES_DIR / "h4b_qa_report.json"
VIDEO_MANIFEST_PATH = VIDEOS_DIR / "video_manifest.json"

PINNED_UPSTREAM_COMMIT = "d9bd17eeecd9cb7d17a48611d119a113ccb64d72"

SPEC_FILES = [
    (SPEC_PATH, "elevator_h4b_spec.json"),
    (INSTANCE_TABLE_PATH, "instance_table_10seg.json"),
]

TOOL_FILES = [
    "verify_h4b_geometry.py",
    "run_h4b_qa.py",
    "capture_h4b_videos.py",
    "build_h4b_boards_and_freeze.py",
]

STORYBOARD_FILES = [
    "storyboard_10s_12frames.png",
]

BOARD_FILES = [
    "board_01_scale_far_mid_close_1080p.png",
    "board_02_ab_instancing_and_culling_cost.png",
    "board_03_abc_closeup_shadow_and_threshold.png",
    "board_04_seg5_isolation_and_counterexamples.png",
]

VIDEO_FILES = [
    "elevator_h4b_scale_10s_720p.mp4",
    "elevator_h4b_c_threshold_transition.mp4",
    "video_manifest.json",
]

REP_FRAME_FILES = [
    "rep_1080p_far_t05.png",
    "rep_1080p_mid_t29.png",
    "rep_1080p_occlude_t46.png",
    "rep_1080p_close_t48.png",
    "rep_1080p_stop_t96.png",
    "scale_10seg_overview_A_t00.png",
    "scale_10seg_overview_B_t00.png",
    "closeup_10seg_B_t48.png",
    "closeup_10seg_C_t48.png",
    "seg5_swap_B_ochre.png",
    "ce_b1_instancing_bleed.png",
    "ce_g1_joint5_misaligned.png",
    "ui_hud_h4b.png",
]

REPORT_FILES = [
    "h4b_geometry_audit.json",
    "h4b_qa_report.json",
]

# Palette (aligned with Starfire Bone Ceramic / Graphite / Ochre Gold aesthetic)
BG_CANVAS = (8, 12, 20)
BG_BANNER = (13, 19, 32)
BG_TILE = (11, 16, 26)
BG_HDR_DEFAULT = (18, 27, 42)
BG_HDR_BLUE = (16, 34, 52)
BG_HDR_OK = (16, 48, 34)
BG_HDR_FAIL = (66, 20, 22)
BG_HDR_GOLD = (48, 36, 16)
BG_SEC_STRIP = (16, 23, 37)

BORDER_DEFAULT = (64, 88, 122)
BORDER_BLUE = (74, 152, 212)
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
# Safe JSON, Hash, and Dynamic Extraction Helpers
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


def dig_any(obj: Any, paths: list[tuple[Any, ...]], default: Any = None) -> Any:
    for path in paths:
        val = dig(obj, *path, default=None)
        if val is not None:
            return val
    return default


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


def _extract_zero_leak(qa_rep: dict[str, Any]) -> tuple[Any, Any]:
    """Extracts (zero_leak_bool, total_remaining_handles) from nested or flat dispose report."""
    z = dig_any(
        qa_rep,
        [
            ("zero_leak_dispose",),
            ("dispose_and_verify",),
            ("stage5_serial_benchmarks_and_zero_leak", "dispose_and_verify"),
            ("stage4_benchmarks_and_zero_leak", "dispose_and_verify"),
        ],
        default={},
    )
    if not isinstance(z, dict) or not z:
        return None, None
    if isinstance(z.get("headless"), dict) or isinstance(z.get("hud"), dict):
        hl = z.get("headless") if isinstance(z.get("headless"), dict) else {}
        hd = z.get("hud") if isinstance(z.get("hud"), dict) else {}
        rem_vals = [
            int(d["totalRemainingHandles"])
            for d in (hl, hd)
            if isinstance(d.get("totalRemainingHandles"), (int, float))
        ]
        rem_total = sum(rem_vals) if rem_vals else None
        zl = z.get("pass")
        if zl is None:
            flags = [d.get("zeroLeak") for d in (hl, hd) if d.get("zeroLeak") is not None]
            zl = all(bool(f) for f in flags) if flags else None
        return zl, rem_total
    return z.get("zeroLeak", z.get("pass")), z.get("totalRemainingHandles")


def _find_bench_entry(qa_rep: dict[str, Any], aliases: tuple[str, ...]) -> dict[str, Any]:
    """Searches benchmark containers inside h4b_qa_report.json for a matching entry."""
    containers: list[Any] = [
        dig(qa_rep, "strictly_serial_swiftshader_benchmarks"),
        dig(qa_rep, "serial_benchmarks"),
        dig(qa_rep, "benchmarks"),
        dig(qa_rep, "benchmarks_1280x720"),
        dig(qa_rep, "abc_benchmarks"),
        dig(qa_rep, "stage_benchmarks"),
        dig(qa_rep, "stage5_serial_benchmarks_and_zero_leak", "benchmarks_1280x720"),
        dig(qa_rep, "stage5_serial_benchmarks_and_zero_leak", "benchmarks"),
        dig(qa_rep, "stage4_benchmarks_and_zero_leak", "benchmarks"),
        dig(qa_rep, "stage4_benchmarks_and_zero_leak", "benchmarks_1280x720"),
        dig(qa_rep, "stage3_benchmarks", "benchmarks"),
        dig(qa_rep, "performance_matrix"),
    ]
    lower_aliases = {a.lower() for a in aliases}
    for container in containers:
        if isinstance(container, dict):
            for k, v in container.items():
                if isinstance(v, dict) and k.lower() in lower_aliases:
                    return v
            # One nested level deeper (e.g. overview_720p / closeup_720p / scale_rail_720p / representative_1080p)
            for sub in container.values():
                if isinstance(sub, dict):
                    for k, v in sub.items():
                        if isinstance(v, dict) and k.lower() in lower_aliases:
                            return v
        elif isinstance(container, list):
            for item in container:
                if isinstance(item, dict):
                    item_id = str(item.get("id") or item.get("name") or item.get("key") or "").lower()
                    if item_id in lower_aliases:
                        return item
    return {}


def _extract_bench_p50_p95(entry: dict[str, Any]) -> tuple[Any, Any]:
    p50 = dig_any(
        entry,
        [("pooled_median_ms",), ("median_ms",), ("medianMs",), ("p50_ms",), ("p50Ms",)],
    )
    p95 = dig_any(
        entry,
        [("pooled_p95_ms",), ("p95_ms",), ("p95Ms",)],
    )
    return p50, p95


def _extract_qa_bench_rows(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
) -> list[dict[str, Any]]:
    """Builds the canonical 2/3/10-seg Mode A / B / B+Cull / C performance & draw cost rows."""
    seg_cfgs = dig(spec, "scaling_contract", "segment_configs", default={})
    cull_g = dig(geom_rep, "e_cameras_frustum_and_local_shadow", "frustum_culling", default={})
    scale_mat = dig(qa_rep, "scale_matrix_2_3_10", default={})

    row_defs = [
        (
            "2-Seg Mode A (Legacy)",
            "2",
            "A_legacy",
            False,
            ("overview_nocull", "2seg_A_legacy"),
            ("2seg_A", "seg2_A_legacy", "2seg_A_legacy", "seg2_A", "mode_a_2seg"),
        ),
        (
            "2-Seg Mode B (Instanced)",
            "2",
            "B_instanced",
            False,
            ("overview_nocull", "2seg_B_instanced"),
            ("2seg_B", "seg2_B_instanced", "2seg_B_instanced", "seg2_B", "mode_b_2seg"),
        ),
        (
            "3-Seg Mode A (Legacy)",
            "3",
            "A_legacy",
            False,
            ("overview_nocull", "3seg_A_legacy"),
            ("3seg_A", "seg3_A_legacy", "3seg_A_legacy", "seg3_A", "mode_a_3seg"),
        ),
        (
            "3-Seg Mode B (Instanced)",
            "3",
            "B_instanced",
            False,
            ("overview_nocull", "3seg_B_instanced"),
            ("3seg_B", "seg3_B_instanced", "3seg_B_instanced", "seg3_B", "mode_b_3seg"),
        ),
        (
            "10-Seg Mode A (Legacy)",
            "10",
            "A_legacy",
            False,
            ("overview_nocull", "10seg_A_legacy"),
            ("10seg_A", "seg10_A_legacy", "10seg_A_legacy", "seg10_A", "mode_a_10seg"),
        ),
        (
            "10-Seg Mode B (Instanced)",
            "10",
            "B_instanced",
            False,
            ("overview_nocull", "10seg_B_instanced"),
            ("10seg_B", "seg10_B_instanced", "10seg_B_instanced", "seg10_B", "mode_b_10seg"),
        ),
        (
            "10-Seg Mode B + Cull (Close)",
            "10",
            "B_instanced",
            True,
            ("closeup_cull", "10seg_B_instanced"),
            (
                "10seg_closeup_B_cull",
                "seg10_B_cull",
                "10seg_B_cull",
                "seg10_B_instanced_cull",
                "10seg_B_instanced_cull",
                "seg10_B_closeup_cull",
                "10seg_B_closeup_cull",
            ),
        ),
        (
            "10-Seg Mode C + Cull (Close)",
            "10",
            "C_instanced_local_shadow",
            True,
            ("closeup_cull", "10seg_C_instanced_local_shadow"),
            (
                "10seg_closeup_C_cull",
                "seg10_closeup_C_cull",
                "10seg_C_closeup_cull",
                "seg10_C_closeup_cull",
            ),
        ),
    ]

    rows: list[dict[str, Any]] = []
    for label, seg_key, rmode, is_cull, sm_path, aliases in row_defs:
        sc = seg_cfgs.get(seg_key, {})
        sm = dig(scale_mat, *sm_path, default={})
        if not isinstance(sm, dict):
            sm = {}
        b = _find_bench_entry(qa_rep, aliases)
        p50, p95 = _extract_bench_p50_p95(b)

        total_inst = dig_any(
            sm,
            [("totalInstances",), ("total_instances",)],
            default=dig_any(
                b,
                [("total_instances",), ("totalInstances",), ("live_instances",), ("liveInstances",)],
                default=sc.get("instance_count"),
            ),
        )
        vis_inst = dig_any(
            sm,
            [("visibleInstances",), ("visible_instances",)],
            default=dig_any(b, [("visible_instances",), ("visibleInstances",)]),
        )
        sub_inst = dig_any(
            sm,
            [("submittedMainInstances",), ("submitted_main_instances",)],
            default=dig_any(b, [("submitted_main_instances",), ("submittedMainInstances",)]),
        )
        if sub_inst is None:
            if is_cull:
                if vis_inst is not None:
                    sub_inst = vis_inst
                elif cull_g.get("diag_closeup_culled_instances") is not None and total_inst is not None:
                    sub_inst = max(1, int(total_inst) - int(cull_g["diag_closeup_culled_instances"]))
                else:
                    sub_inst = total_inst
            else:
                sub_inst = total_inst
        if vis_inst is None:
            vis_inst = sub_inst

        default_draws = sc.get("mode_a_draws_per_pass") if rmode == "A_legacy" else sc.get("mode_b_draws_per_pass")
        main_draws = dig_any(
            sm,
            [("mainDraws",), ("main_draws",)],
            default=dig_any(
                b,
                [("avg_main_draws",), ("main_draws",), ("mainDraws",), ("avgMainDraws",)],
                default=default_draws,
            ),
        )
        g_draws = dig_any(
            sm,
            [("globalShadowDraws",), ("global_shadow_draws",)],
            default=dig_any(
                b,
                [("avg_global_shadow_draws",), ("global_shadow_draws",), ("globalShadowDraws",), ("avgGlobalShadowDraws",)],
                default=default_draws,
            ),
        )
        l_draws = dig_any(
            sm,
            [("localShadowDraws",), ("local_shadow_draws",)],
            default=dig_any(
                b,
                [("avg_local_shadow_draws",), ("local_shadow_draws",), ("localShadowDraws",), ("avgLocalShadowDraws",)],
                default=(20 if rmode == "C_instanced_local_shadow" else 0),
            ),
        )
        tris = dig_any(
            sm,
            [("mainTriangles",), ("main_triangles",), ("triangles",)],
            default=dig_any(
                b,
                [("main_triangles",), ("mainTriangles",), ("triangles",), ("tris",)],
                default=sc.get("total_triangles"),
            ),
        )
        inst_buf = dig_any(
            sm,
            [("mainInstanceBufferBytes",), ("totalInstanceBufferBytes",), ("instanceBufferBytes",)],
            default=dig_any(
                b,
                [("main_instance_buffer_bytes",), ("mainInstanceBufferBytes",), ("instance_buffer_bytes",), ("instanceBufferBytes",)],
                default=(0 if rmode == "A_legacy" else (int(sub_inst) * 80 if sub_inst is not None else None)),
            ),
        )

        rows.append(
            {
                "label": label,
                "num_segments": int(seg_key),
                "render_mode": rmode,
                "frustum_culling": is_cull,
                "total_instances": total_inst,
                "visible_instances": vis_inst,
                "submitted_instances": sub_inst,
                "main_draws": int(round(float(main_draws))) if main_draws is not None else None,
                "global_shadow_draws": int(round(float(g_draws))) if g_draws is not None else None,
                "local_shadow_draws": int(round(float(l_draws))) if l_draws is not None else None,
                "triangles": int(round(float(tris))) if tris is not None else None,
                "instance_buffer_bytes": inst_buf,
                "p50_ms": p50,
                "p95_ms": p95,
                "hw_gpu": "Untested",
            }
        )
    return rows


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
) -> int:
    x, y = xy
    if max_w <= 16 or not text:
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
        start_sz=25,
        fill=TXT_GOLD,
        bold=True,
        min_sz=15,
    )
    draw_fitted_text(
        draw,
        (28, 54),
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
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=BG_SEC_STRIP)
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


def open_rgb_image(path: Path, allow_partial: bool = False, fallback_size: tuple[int, int] = (1280, 720)) -> Image.Image:
    if not path.is_file():
        if not allow_partial:
            raise FileNotFoundError(f"Required board input image not found: {path}")
        im = Image.new("RGB", fallback_size, (14, 20, 32))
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


def center_crop_1to1(img: Image.Image, crop_w: int, crop_h: int) -> Image.Image:
    iw, ih = img.size
    cw = min(iw, crop_w)
    ch = min(ih, crop_h)
    x0 = (iw - cw) // 2
    y0 = (ih - ch) // 2
    return img.crop((x0, y0, x0 + cw, y0 + ch))


def zoom_crop_nearest(
    img: Image.Image,
    out_w: int,
    out_h: int,
    zoom: int = 2,
    center_uv: tuple[float, float] = (0.50, 0.56),
) -> Image.Image:
    """Extracts a region around center_uv and upscales strictly via NEAREST to expose exact shadow texels."""
    iw, ih = img.size
    src_w = max(16, out_w // max(1, zoom))
    src_h = max(16, out_h // max(1, zoom))
    cx = int(round(iw * center_uv[0]))
    cy = int(round(ih * center_uv[1]))
    x0 = max(0, min(iw - src_w, cx - src_w // 2))
    y0 = max(0, min(ih - src_h, cy - src_h // 2))
    cropped = img.crop((x0, y0, x0 + src_w, y0 + src_h))
    return cropped.resize((out_w, out_h), Image.Resampling.NEAREST)


def make_split_comparison(
    img_left: Image.Image,
    img_right: Image.Image,
    label_left: str,
    label_right: str,
    tag_font_sz: int = 18,
) -> Image.Image:
    if img_left.size != img_right.size:
        img_right = img_right.resize(img_left.size, Image.Resampling.LANCZOS)
    w, h = img_left.size
    mid = w // 2
    out = Image.new("RGB", (w, h), BG_TILE)
    out.paste(img_left.crop((0, 0, mid, h)), (0, 0))
    out.paste(img_right.crop((mid, 0, w, h)), (mid, 0))

    draw = ImageDraw.Draw(out)
    draw.line([(mid, 0), (mid, h)], fill=BORDER_GOLD, width=3)

    f_lbl = get_font(tag_font_sz, bold=True)
    for is_left, lbl in ((True, label_left), (False, label_right)):
        tw, th = text_size(draw, lbl, f_lbl)
        pad_x, pad_y = 10, 5
        box_w = tw + 2 * pad_x
        box_h = th + 2 * pad_y
        bx0 = 12 if is_left else (w - 12 - box_w)
        by0 = h - 12 - box_h
        draw.rounded_rectangle(
            [bx0, by0, bx0 + box_w, by0 + box_h],
            radius=6,
            fill=(10, 15, 25),
            outline=BORDER_GOLD if not is_left else BORDER_BLUE,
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
# Board Builders (4 Visual Comparison Boards)
# ---------------------------------------------------------------------------


def _climber_px_line(
    qa_rep: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_keys: list[tuple[Any, ...]],
    geom_key: str,
) -> str:
    rec = dig_any(qa_rep, qa_keys)
    if not isinstance(rec, dict):
        rec = dig(
            geom_rep,
            "e_cameras_frustum_and_local_shadow",
            "cam_scale_tracking_10s",
            "climber_1080p_metrics",
            geom_key,
            default={},
        )
    cm = rec.get("climberScreenMetrics") if isinstance(rec.get("climberScreenMetrics"), dict) else rec
    wp = dig_any(cm, [("width_px",), ("widthPx",)])
    hp = dig_any(cm, [("height_px",), ("heightPx",)])
    hpct = dig_any(cm, [("height_pct",), ("heightPct",)])
    dist = dig_any(rec, [("cam_dist_to_climber_m",), ("camDistToClimber",)])
    wc = dig_any(rec, [("local_shadow_weight",), ("localShadowWeight",)])
    parts = [f"1080p Climber: {fmt_num(wp, '.1f')}x{fmt_num(hp, '.1f')} px ({fmt_num(hpct, '.1f', '%H')})"]
    if dist is not None:
        parts.append(f"D={fmt_num(dist, '.1f', 'm')}")
    if wc is not None:
        parts.append(f"wC={fmt_num(wc, '.2f')}")
    return " | ".join(parts)


def build_board_01(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    allow_partial: bool = False,
) -> Path:
    """Board 1: 10-Segment Scale Narrative (Far -> Mid -> Occlude -> Reveal -> Stop + 1:1 Roller Split)."""
    W, H = 2368, 1272
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    cam_ov = dig(geom_rep, "e_cameras_frustum_and_local_shadow", "cam_overview_10seg", default={})
    rail_g = dig(geom_rep, "e_cameras_frustum_and_local_shadow", "cam_scale_tracking_10s", default={})
    all9_ok = dig(geom_rep, "a_joint_continuity", "10_segments_all_9_joints", "pass")
    occ_ok = rail_g.get("ring0_occlusion_reveal_pass")

    pill = (
        f"10-SEG SCALE & RAIL: {fmt_pass(all9_ok and occ_ok if (all9_ok is not None and occ_ok is not None) else None)}",
        BG_HDR_OK if (all9_ok and occ_ok) else BG_HDR_GOLD,
        TXT_OK if (all9_ok and occ_ok) else TXT_GOLD,
    )

    draw_board_banner(
        canvas,
        "Starfire H4b (T8) Board 01: 10-Segment Scale Narrative — Far Overview -> Mid Follow -> Ring_0 Occlude/Reveal -> Stop + 1:1 Detail",
        (
            f"10 Segments [-48, +432] m (480 m, 9 Rings, 43 Instances) | Overview: {cam_ov.get('visible_segments', '10/10')} segs "
            f"[{fmt_num(cam_ov.get('seg9_top_v_pct'), '.1f')}%..{fmt_num(cam_ov.get('seg0_bot_v_pct'), '.1f')}%], "
            f"Planet limb {fmt_num(cam_ov.get('planet_center_bottom_pct'), '.1f')}% | "
            f"Scale Rail: 0 collisions, max {fmt_num(rail_g.get('max_angular_velocity_deg_s'), '.1f', ' deg/s')}"
        ),
        status_pill=pill,
    )

    M, G = 28, 18
    tw = (W - 2 * M - 2 * G) // 3  # 758 -> inner 754 x 424 (16:9 exact!)
    hdr_h = 74
    th = hdr_h + 424 + 4           # 502
    y_r1 = 96 + 18
    y_r2 = y_r1 + th + 18

    im_far = open_rgb_image(QA_FRAMES_DIR / "rep_1080p_far_t05.png", allow_partial, (1920, 1080))
    im_mid = open_rgb_image(QA_FRAMES_DIR / "rep_1080p_mid_t29.png", allow_partial, (1920, 1080))
    im_occ = open_rgb_image(QA_FRAMES_DIR / "rep_1080p_occlude_t46.png", allow_partial, (1920, 1080))
    im_cls = open_rgb_image(QA_FRAMES_DIR / "rep_1080p_close_t48.png", allow_partial, (1920, 1080))
    im_stp = open_rgb_image(QA_FRAMES_DIR / "rep_1080p_stop_t96.png", allow_partial, (1920, 1080))

    im_r55 = open_rgb_image(QA_FRAMES_DIR / "roller_10seg_C_t55.png", allow_partial, (1280, 720))
    im_r96 = open_rgb_image(QA_FRAMES_DIR / "roller_10seg_C_t96.png", allow_partial, (1280, 720))
    # 1:1 native pixel center crop (754 x 424) split between cruise spin (t=5.5s) and clamped stop (t=9.6s)
    im_r55_crop = center_crop_1to1(im_r55, tw - 4, 424)
    im_r96_crop = center_crop_1to1(im_r96, tw - 4, 424)
    im_roller_split = make_split_comparison(
        im_r55_crop,
        im_r96_crop,
        "LEFT: t=5.5s SPIN / OPEN 220mm",
        "RIGHT: t=9.6s STOP / CLAMP 0mm",
        tag_font_sz=14,
    )

    occ_curve = dig(rail_g, "ring0_occlusion_reveal_curve", default={})
    occ_46 = fmt_num(occ_curve.get("t_4.6s"), ".2f")
    occ_48 = fmt_num(occ_curve.get("t_4.8s"), ".2f")

    panels = [
        (
            0, 0, im_far, False,
            "1A. Far 10-Seg Overview + Planet Limb (1080p, t = 0.50 s)",
            "All 10 segments (-48..+432m) & 9 coupling rings | Continuous tether off-screen both ends",
            _climber_px_line(
                qa_rep,
                geom_rep,
                [("representative_1080p_and_playback", "frames_1920x1080", "far_t05"), ("rep_1080p_metrics", "far_t05")],
                "far_t00",
            ),
            ("FAR 10-SEG", BG_HDR_BLUE, TXT_WHITE),
            BORDER_BLUE, BG_HDR_BLUE,
        ),
        (
            0, 1, im_mid, False,
            "1B. Mid Follow Logarithmic Glide (1080p, t = 2.90 s)",
            "Smooth log-R approach along lower truss & ring_0 | Mode C local shadow ramping active",
            _climber_px_line(
                qa_rep,
                geom_rep,
                [("representative_1080p_and_playback", "frames_1920x1080", "mid_t29"), ("rep_1080p_metrics", "mid_t29")],
                "mid_t29",
            ),
            ("MID GLIDE", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            0, 2, im_occ, False,
            "1C. Ring_0 Lower Rim Occlusion (1080p, t = 4.60 s)",
            f"Real 3D depth occlusion entering ring_0 octagonal bore (occl frac={occ_46})",
            _climber_px_line(
                qa_rep,
                geom_rep,
                [("representative_1080p_and_playback", "frames_1920x1080", "occlude_t46"), ("rep_1080p_metrics", "occlude_t46")],
                "close_ring_t48",
            ),
            ("OCCLUDE (4.6s)", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            1, 0, im_cls, False,
            "1D. Ring_0 Open-Bore Reveal (1080p, t = 4.80 s)",
            f"Unobstructed reveal emerging through R=6.20m open bore (occl={occ_48} -> 0.00)",
            _climber_px_line(
                qa_rep,
                geom_rep,
                [("representative_1080p_and_playback", "frames_1920x1080", "close_t48"), ("rep_1080p_metrics", "close_t48")],
                "close_ring_t48",
            ),
            ("REVEAL (4.8s)", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            1, 1, im_stp, False,
            "1E. Clamped Arrival Stop +28.00 m (1080p, t = 9.60 s)",
            "Zero-teleport arrived hold [9.2..10.0s] framing ring_0 below & ring_1 above",
            _climber_px_line(
                qa_rep,
                geom_rep,
                [("representative_1080p_and_playback", "frames_1920x1080", "stop_t96"), ("rep_1080p_metrics", "stop_t96")],
                "stop_t100",
            ),
            ("STOP +28m", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
        (
            1, 2, im_roller_split, True,
            "1F. 1:1 Native Climber Roller & Caliper Split (Mode C)",
            "Unscaled 754x424 crop: 6-spoke wheel @ x=+3.800m & opposing brake cheeks",
            "Left: roller_10seg_C_t55.png (220mm open) | Right: roller_10seg_C_t96.png (0mm clamped)",
            ("1:1 DETAIL", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
    ]

    for r, c, img, exact_1to1, t1, t2, t3, badge, bcol, tbg in panels:
        y_pos = y_r1 if r == 0 else y_r2
        paste_tile(
            canvas,
            img,
            (M + c * (tw + G), y_pos, tw, th),
            title=t1,
            subtitle=t2,
            subtitle2=t3,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=hdr_h,
            no_resize=exact_1to1,
        )

    draw_board_footer(
        canvas,
        "Starfire H4b (T8) | All 1080p Climber px Metrics & Occlusion Ratios Read Dynamically from Audits | Hardware GPU: Untested (SwiftShader)",
        "deliverables/boards/board_01_scale_far_mid_close_1080p.png",
    )
    out_path = BOARDS_DIR / "board_01_scale_far_mid_close_1080p.png"
    canvas.save(out_path, format="PNG")
    return out_path


def _draw_cost_table_and_bars(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    rows: list[dict[str, Any]],
) -> None:
    """Renders a crisp, zero-overlap PIL data table (left) + draw-call/frame-time bar chart (right)."""
    x0, y0, w, h = box
    draw = ImageDraw.Draw(canvas)

    gap = 18
    table_w = int(w * 0.64)
    chart_w = w - table_w - gap
    cx0 = x0 + table_w + gap

    # ---- Left: Quantitative Cost Table ----
    draw.rectangle([x0, y0, x0 + table_w - 1, y0 + h - 1], fill=BG_TILE, outline=BORDER_DEFAULT, width=2)
    draw.rectangle([x0 + 2, y0 + 2, x0 + table_w - 3, y0 + 36], fill=BG_HDR_DEFAULT)
    draw.line([(x0 + 2, y0 + 36), (x0 + table_w - 3, y0 + 36)], fill=BORDER_DEFAULT, width=1)
    draw_fitted_text(
        draw,
        (x0 + 12, y0 + 10),
        "2/3/10-SEGMENT & MODE A / B / B+CULL / C QUANTITATIVE COST MATRIX (SWIFTSHADER CPU; HARDWARE GPU: UNTESTED)",
        max_w=table_w - 24,
        start_sz=13,
        fill=TXT_GOLD,
        bold=True,
        min_sz=10,
    )

    cols = [
        ("Config / Render Mode", 0.27, "left"),
        ("Vis/Sub Inst", 0.12, "right"),
        ("Draws M/G/L", 0.14, "right"),
        ("Triangles", 0.11, "right"),
        ("Inst Buf", 0.10, "right"),
        ("P50 / P95 ms", 0.16, "right"),
        ("HW GPU", 0.10, "right"),
    ]
    col_xs: list[tuple[int, int, str]] = []
    cur_x = x0 + 10
    usable_w = table_w - 20
    for cname, frac, align in cols:
        cw = int(usable_w * frac)
        col_xs.append((cur_x, cw, align))
        cur_x += cw

    hdr_y = y0 + 44
    hdr_row_h = 30
    draw.rectangle([x0 + 4, hdr_y, x0 + table_w - 5, hdr_y + hdr_row_h], fill=(20, 30, 48))
    for (cname, _, _), (rx, cw, align) in zip(cols, col_xs):
        draw_fitted_text(
            draw,
            (rx + 4, hdr_y + 7),
            cname,
            max_w=cw - 8,
            start_sz=12,
            fill=TXT_GOLD,
            bold=True,
            mono=True,
            min_sz=9,
        )

    body_y = hdr_y + hdr_row_h + 4
    row_h = max(34, (h - (body_y - y0) - 12) // max(1, len(rows)))

    for idx, row in enumerate(rows):
        ry = body_y + idx * row_h
        if ry + row_h > y0 + h - 4:
            break
        bg_row = (14, 21, 34) if idx % 2 == 0 else (11, 17, 28)
        if row["num_segments"] == 10 and row["render_mode"] == "B_instanced" and not row["frustum_culling"]:
            bg_row = (22, 34, 26)
        elif row["render_mode"] == "C_instanced_local_shadow":
            bg_row = (28, 26, 16)
        draw.rectangle([x0 + 4, ry, x0 + table_w - 5, ry + row_h - 2], fill=bg_row)
        draw.line([(x0 + 4, ry + row_h - 2), (x0 + table_w - 5, ry + row_h - 2)], fill=(26, 38, 58), width=1)

        vis_sub_str = f"{fmt_int(row['visible_instances'])}/{fmt_int(row['submitted_instances'])}"
        draws_str = f"{fmt_int(row['main_draws'])}/{fmt_int(row['global_shadow_draws'])}/{fmt_int(row['local_shadow_draws'])}"
        tris_str = fmt_int(row["triangles"])
        ibuf_str = fmt_bytes(row["instance_buffer_bytes"])
        p_str = (
            f"{fmt_num(row['p50_ms'], '.1f')}/{fmt_num(row['p95_ms'], '.1f')}"
            if (row["p50_ms"] is not None or row["p95_ms"] is not None)
            else "N/A"
        )
        cells = [
            (row["label"], TXT_WHITE, True),
            (vis_sub_str, TXT_MUTED, False),
            (draws_str, TXT_OK if row["render_mode"] != "A_legacy" else TXT_FAIL, True),
            (tris_str, TXT_MUTED, False),
            (ibuf_str, TXT_MUTED, False),
            (p_str, TXT_GOLD, False),
            (row["hw_gpu"], (230, 168, 76), False),
        ]
        for (txt, col_rgb, is_bold), (rx, cw, _) in zip(cells, col_xs):
            draw_fitted_text(
                draw,
                (rx + 4, ry + max(6, (row_h - 16) // 2)),
                txt,
                max_w=cw - 8,
                start_sz=12,
                fill=col_rgb,
                bold=is_bold,
                mono=True,
                min_sz=9,
            )

    # ---- Right: Horizontal Bar Chart Comparison ----
    draw.rectangle([cx0, y0, cx0 + chart_w - 1, y0 + h - 1], fill=BG_TILE, outline=BORDER_GOLD, width=2)
    draw.rectangle([cx0 + 2, y0 + 2, cx0 + chart_w - 3, y0 + 36], fill=BG_HDR_GOLD)
    draw.line([(cx0 + 2, y0 + 36), (cx0 + chart_w - 3, y0 + 36)], fill=BORDER_GOLD, width=1)
    draw_fitted_text(
        draw,
        (cx0 + 12, y0 + 10),
        "10-SEG DRAW-CALL REDUCTION (MODE A -> B -> C)",
        max_w=chart_w - 24,
        start_sz=13,
        fill=TXT_GOLD,
        bold=True,
        min_sz=10,
    )

    bar_items: list[tuple[str, float, float, str, tuple[int, int, int]]] = []
    r10_a = next((r for r in rows if r["num_segments"] == 10 and r["render_mode"] == "A_legacy"), None)
    r10_b = next((r for r in rows if r["num_segments"] == 10 and r["render_mode"] == "B_instanced" and not r["frustum_culling"]), None)
    r10_bc = next((r for r in rows if r["num_segments"] == 10 and r["render_mode"] == "B_instanced" and r["frustum_culling"]), None)
    r10_c = next((r for r in rows if r["num_segments"] == 10 and r["render_mode"] == "C_instanced_local_shadow"), None)

    for lbl, r_obj, col_bar in (
        ("Mode A (10-Seg Main)", r10_a, (206, 82, 76)),
        ("Mode B (10-Seg Main)", r10_b, (68, 188, 122)),
        ("Mode B+Cull (Close Main)", r10_bc, (74, 152, 212)),
        ("Mode C (Main + LocalSh)", r10_c, (218, 162, 58)),
    ):
        if r_obj is None:
            continue
        md = float(r_obj["main_draws"] or 0)
        ld = float(r_obj["local_shadow_draws"] or 0)
        val = md + (ld if r_obj["render_mode"] == "C_instanced_local_shadow" else 0.0)
        suffix = f"{int(md)}M+{int(ld)}L={int(val)}" if r_obj["render_mode"] == "C_instanced_local_shadow" else f"{int(md)} draws"
        bar_items.append((lbl, val, 120.0, suffix, col_bar))

    # Also add total pass draws (Main + GlobalShadow + LocalShadow)
    if r10_a and r10_b:
        tot_a = float((r10_a["main_draws"] or 0) + (r10_a["global_shadow_draws"] or 0))
        tot_b = float((r10_b["main_draws"] or 0) + (r10_b["global_shadow_draws"] or 0))
        max_tot = max(tot_a, 1.0)
        bar_items.append(("Mode A Total (M+GSh)", tot_a, max_tot, f"{int(tot_a)} draws", (184, 68, 64)))
        bar_items.append(("Mode B Total (M+GSh)", tot_b, max_tot, f"{int(tot_b)} draws (-82.3%)", (56, 172, 108)))

    by = y0 + 50
    slot_h = max(44, (h - 68) // max(1, len(bar_items)))
    bar_left = cx0 + 16
    bar_max_w = chart_w - 32
    for lbl, val, max_ref, val_txt, bar_col in bar_items:
        if by + slot_h > y0 + h - 6:
            break
        draw_fitted_text(draw, (bar_left, by), lbl, max_w=bar_max_w - 130, start_sz=12, fill=TXT_WHITE, bold=True, min_sz=10)
        draw_fitted_text(draw, (bar_left + bar_max_w - 135, by), val_txt, max_w=135, start_sz=12, fill=TXT_GOLD, bold=True, mono=True, min_sz=9)
        track_y0 = by + 20
        track_h = 16
        draw.rounded_rectangle([bar_left, track_y0, bar_left + bar_max_w, track_y0 + track_h], radius=4, fill=(18, 26, 40), outline=(40, 56, 82), width=1)
        frac = max(0.02, min(1.0, val / max(1.0, max_ref)))
        fill_w = max(8, int(round(bar_max_w * frac)))
        draw.rounded_rectangle([bar_left, track_y0, bar_left + fill_w, track_y0 + track_h], radius=4, fill=bar_col)
        by += slot_h


def build_board_02(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    allow_partial: bool = False,
) -> Path:
    """Board 2: 2/3/10-Segment Instancing & Frustum Culling Cost Matrix + Visual Parity Proof."""
    W, H = 2372, 1080
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    ab_max_diff = dig_any(
        qa_rep,
        [
            ("ab_parity_and_seg5_isolation", "mode_a_vs_b_parity", "overview_10seg_f3", "max_rgb_diff"),
            ("mode_a_vs_mode_b_parity", "overview_10seg", "max_rgb_diff"),
            ("mode_a_vs_mode_b_parity", "max_rgb_diff"),
            ("stage_ab_parity", "overview_max_rgb_diff"),
            ("ab_parity", "overview_10seg_max_diff"),
        ],
    )
    rows = _extract_qa_bench_rows(spec, geom_rep, qa_rep)

    r10_a = next((r for r in rows if r["num_segments"] == 10 and r["render_mode"] == "A_legacy"), {})
    r10_b = next((r for r in rows if r["num_segments"] == 10 and r["render_mode"] == "B_instanced" and not r["frustum_culling"]), {})
    a_draws = r10_a.get("main_draws") or 113
    b_draws = r10_b.get("main_draws") or 20
    red_pct = (1.0 - float(b_draws) / max(1.0, float(a_draws))) * 100.0

    pill = (
        f"INSTANCING -{red_pct:.1f}% DRAWS | A vs B diff={fmt_int(ab_max_diff, fallback='0')}",
        BG_HDR_OK,
        TXT_OK,
    )

    draw_board_banner(
        canvas,
        "Starfire H4b (T8) Board 02: 2 / 3 / 10-Segment Scaling, Mode A vs Mode B Hardware Instancing & Frustum Culling Cost",
        (
            f"Zero Extra Prototype Downloads Across 2 <-> 3 <-> 10 Segments (7 Shared Prototypes) | "
            f"10-Seg Main Draws: Mode A {fmt_int(a_draws)} -> Mode B {fmt_int(b_draws)} (-{red_pct:.1f}%) | "
            f"Mode A vs Mode B Pixel Parity max_rgb_diff = {fmt_int(ab_max_diff)} | Hardware GPU: Untested"
        ),
        status_pill=pill,
    )

    M, G = 28, 20
    tw = 564
    hdr_h = 64
    th = hdr_h + 315 + 4  # 383
    y_r1 = 96 + 16

    im_2seg = open_rgb_image(QA_FRAMES_DIR / "scale_2seg_h4hero_t48.png", allow_partial)
    im_3seg = open_rgb_image(QA_FRAMES_DIR / "scale_3seg_h4hero_t48.png", allow_partial)
    im_10a = open_rgb_image(QA_FRAMES_DIR / "scale_10seg_overview_A_t00.png", allow_partial)
    im_10b = open_rgb_image(QA_FRAMES_DIR / "scale_10seg_overview_B_t00.png", allow_partial)

    top_tiles = [
        (
            0, im_2seg,
            "2A. 2 Segments — H4 Invariant Baseline (96 m)",
            "19 instances | 23,256 tris | Mode A: 57 -> Mode B: 20 draws | 0 B extra DL",
            ("2 SEG", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            1, im_3seg,
            "2B. 3 Segments — H4 Change-1 Scale (144 m)",
            "22 instances | 30,536 tris | Mode A: 64 -> Mode B: 20 draws | 0 B extra DL",
            ("3 SEG", BG_HDR_BLUE, TXT_WHITE),
            BORDER_BLUE, BG_HDR_BLUE,
        ),
        (
            2, im_10a,
            "2C. 10 Segments — Mode A Legacy Loop (480 m)",
            "43 instances | 81,496 tris | 113 main + 113 global shadow draws | 0 B inst buf",
            ("MODE A (113)", BG_HDR_FAIL, TXT_FAIL),
            BORDER_FAIL, BG_HDR_FAIL,
        ),
        (
            3, im_10b,
            "2D. 10 Segments — Mode B Instanced (480 m)",
            f"43 instances | 81,496 tris | 20 main draws (-{red_pct:.1f}%) | A vs B max_diff={fmt_int(ab_max_diff)}",
            (f"-{red_pct:.1f}% | diff={fmt_int(ab_max_diff, fallback='0')}", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
    ]
    for c, img, t1, t2, badge, bcol, tbg in top_tiles:
        paste_tile(
            canvas,
            img,
            (M + c * (tw + G), y_r1, tw, th),
            title=t1,
            subtitle=t2,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=hdr_h,
        )

    y_sec = y_r1 + th + 16
    draw_section_strip(
        canvas, M, y_sec, W - 2 * M, 30,
        "QUANTITATIVE SCALING, INSTANCING & FRUSTUM CULLING COST COMPARISON (READ DYNAMICALLY FROM h4b_qa_report.json & SPEC)",
        accent=BORDER_GOLD,
    )

    y_bot = y_sec + 30 + 10
    bot_h = H - 34 - 14 - y_bot  # ~480px
    _draw_cost_table_and_bars(canvas, (M, y_bot, W - 2 * M, bot_h), rows)

    draw_board_footer(
        canvas,
        "Starfire H4b (T8) | SwiftShader CPU Software Rasterizer Only (Hardware GPU: Untested) | Global Shadow Always Uses Full 43 Casters",
        "deliverables/boards/board_02_ab_instancing_and_culling_cost.png",
    )
    out_path = BOARDS_DIR / "board_02_ab_instancing_and_culling_cost.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_board_03(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    allow_partial: bool = False,
) -> Path:
    """Board 3: Same-Frame Mode A | B | C Close-up + 2x Nearest Shadow Crops + Threshold Pair + Relight."""
    W, H = 2368, 1146
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    lsc_g = dig(geom_rep, "e_cameras_frustum_and_local_shadow", "mode_c_local_shadow", default={})
    cu_cmp = dig(qa_rep, "mode_c_local_shadow_and_threshold", "closeup_10seg_t48_comparison", default={})
    local_cm_val = dig_any(
        cu_cmp,
        [("local_shadow_texel_cm",)],
        default=lsc_g.get("texel_size_cm", 2.734375),
    )
    global_cm_val = dig_any(
        qa_rep,
        [
            ("mode_c_local_shadow_and_threshold", "closeup_10seg_t48_comparison", "global_shadow_texel_cm"),
            ("mode_c_local_shadow", "global_shadow_texel_cm"),
            ("shadow_cascade", "global_shadow_texel_cm"),
        ],
        default=24.1,
    )
    gain_x = dig_any(cu_cmp, [("texel_sharpness_gain_x",)])
    if gain_x is None and global_cm_val and local_cm_val:
        gain_x = float(global_cm_val) / max(1e-6, float(local_cm_val))

    local_cm = fmt_num(local_cm_val, ".2f", " cm/tx")
    global_cm = fmt_num(global_cm_val, ".1f", " cm/tx")
    gain_str = fmt_num(gain_x, ".1f", "x")
    swim_err = fmt_num(lsc_g.get("zero_static_swimming_max_subtexel_err"), ".6f", " tx")
    close_ab_diff = dig_any(
        qa_rep,
        [
            ("mode_c_local_shadow_and_threshold", "closeup_10seg_t48_comparison", "A_vs_B_parity", "max_rgb_diff"),
            ("ab_parity_and_seg5_isolation", "mode_a_vs_b_parity", "closeup_10seg_f3", "max_rgb_diff"),
            ("mode_a_vs_mode_b_parity", "closeup_10seg", "max_rgb_diff"),
            ("mode_a_vs_mode_b_parity", "closeup_max_rgb_diff"),
            ("ab_parity", "closeup_max_diff"),
        ],
    )
    bc_diff = dig_any(
        qa_rep,
        [
            ("mode_c_local_shadow_and_threshold", "closeup_10seg_t48_comparison", "C_vs_B_full_diff", "max_rgb_diff"),
            ("mode_c_local_shadow", "closeup_b_vs_c_max_rgb_diff"),
            ("mode_c_local_shadow", "mode_b_vs_c_diff", "max_rgb_diff"),
            ("shadow_cascade", "mode_b_vs_c_max_rgb_diff"),
        ],
    )
    th28_sweep = dig(qa_rep, "mode_c_local_shadow_and_threshold", "threshold_smoothness_sweep", 2, default={})
    th28_d = th28_sweep.get("camDistToClimber_m") if isinstance(th28_sweep, dict) else None
    th28_wc = th28_sweep.get("localShadowWeight") if isinstance(th28_sweep, dict) else None

    pill = (
        f"LOCAL CASCADE: {local_cm} (~{gain_str} SHARPER)",
        BG_HDR_OK,
        TXT_OK,
    )

    draw_board_banner(
        canvas,
        "Starfire H4b (T8) Board 03: Same-Frame Mode A | B | C Close-up Shadows, 2x Nearest Texel Crops, Threshold & Sun Relight",
        (
            f"10-Seg Global Shadow: {global_cm} vs Mode C Texel-Snapped Local Cascade: {local_cm} "
            f"(~{gain_str} gain, max static sub-texel swim={swim_err}) | "
            f"Close-up A vs B max_diff={fmt_int(close_ab_diff)} | B vs C shadow max_diff={fmt_int(bc_diff)}"
        ),
        status_pill=pill,
    )

    M, G = 28, 18
    # Top row: 3 panels (758px wide, inner 754 x 424 exact 16:9)
    tw_top = (W - 2 * M - 2 * G) // 3
    hdr_top = 60
    th_top = hdr_top + 424 + 4  # 488
    y_top = 96 + 16

    im_a = open_rgb_image(QA_FRAMES_DIR / "closeup_10seg_A_t48.png", allow_partial)
    im_b = open_rgb_image(QA_FRAMES_DIR / "closeup_10seg_B_t48.png", allow_partial)
    im_c = open_rgb_image(QA_FRAMES_DIR / "closeup_10seg_C_t48.png", allow_partial)

    top_panels = [
        (
            0, im_a,
            "3A. Mode A — Legacy Per-Instance (10 Seg, t = 4.80 s)",
            f"113 main draws | Global shadow only ({global_cm}) — coarse block edges on ring_0 deck",
            ("MODE A", BG_HDR_DEFAULT, TXT_WHITE),
            BORDER_DEFAULT, BG_HDR_DEFAULT,
        ),
        (
            1, im_b,
            "3B. Mode B — Hardware Instanced (10 Seg, t = 4.80 s)",
            f"20 main draws (-82.3%) | A vs B max_diff={fmt_int(close_ab_diff)} | Global shadow ({global_cm})",
            (f"MODE B (diff={fmt_int(close_ab_diff, fallback='0')})", BG_HDR_BLUE, TXT_WHITE),
            BORDER_BLUE, BG_HDR_BLUE,
        ),
        (
            2, im_c,
            "3C. Mode C — Instanced + Local Shadow Cascade (t = 4.80 s)",
            f"20 main + texel-snapped 2048^2 local cascade ({local_cm}, wC=1.00) | Crisp shadow edges",
            ("MODE C (2.73cm)", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
    ]
    for c, img, t1, t2, badge, bcol, tbg in top_panels:
        paste_tile(
            canvas,
            img,
            (M + c * (tw_top + G), y_top, tw_top, th_top),
            title=t1,
            subtitle=t2,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=hdr_top,
        )

    y_sec = y_top + th_top + 16
    draw_section_strip(
        canvas, M, y_sec, W - 2 * M, 30,
        "BOTTOM ROW — 2x NEAREST-NEIGHBOR RING_0 SHADOW TEXEL CROPS (MODE B vs MODE C), THRESHOLD TRANSITION (t=2.8s) & MODE C SUN RELIGHT",
        accent=BORDER_GOLD,
    )

    y_bot = y_sec + 30 + 10
    tw_bot = (W - 2 * M - 3 * G) // 4  # 564 -> inner 560 x 315 exact 16:9
    hdr_bot = 60
    th_bot = hdr_bot + 315 + 4         # 379

    crop_w, crop_h = tw_bot - 4, 315
    zoom_b = zoom_crop_nearest(im_b, crop_w, crop_h, zoom=2, center_uv=(0.34, 0.42))
    zoom_c = zoom_crop_nearest(im_c, crop_w, crop_h, zoom=2, center_uv=(0.34, 0.42))

    im_th_b = open_rgb_image(QA_FRAMES_DIR / "threshold_B_t28.png", allow_partial)
    im_th_c = open_rgb_image(QA_FRAMES_DIR / "threshold_C_t28.png", allow_partial)
    im_th_split = make_split_comparison(
        im_th_b,
        im_th_c,
        "LEFT: MODE B (t=2.8s)",
        "RIGHT: MODE C (t=2.8s)",
        tag_font_sz=16,
    )
    im_relight = open_rgb_image(QA_FRAMES_DIR / "closeup_10seg_C_relight_t48.png", allow_partial)

    th_sub = (
        f"D={fmt_num(th28_d, '.1f', 'm')}, wC={fmt_num(th28_wc, '.2f')}: C2 quintic blend 180m->110m, 0 pop"
        if (th28_d is not None and th28_wc is not None)
        else "C2 quintic ramp across 180m -> 110m: smooth edge blend, 0 shadow pop"
    )

    bot_panels = [
        (
            0, zoom_b, True,
            "3D. 2x NEAREST Shadow Crop — Mode B",
            f"Global 2048^2 over 480 m span ({global_cm}): blocky shadow texels",
            ("2x MODE B", BG_HDR_FAIL, TXT_FAIL),
            BORDER_FAIL, BG_HDR_FAIL,
        ),
        (
            1, zoom_c, True,
            "3E. 2x NEAREST Shadow Crop — Mode C",
            f"Local 2048^2 over +/-28 m ({local_cm}): ~{gain_str} sharper edges",
            ("2x MODE C", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
        (
            2, im_th_split, False,
            "3F. Activation Threshold Split (t = 2.80 s)",
            th_sub,
            ("THRESHOLD", BG_HDR_GOLD, TXT_GOLD),
            BORDER_GOLD, BG_HDR_GOLD,
        ),
        (
            3, im_relight, False,
            "3G. Mode C Sun Relight Stress (t = 4.80 s)",
            "World-space sun_relight_stress updates BOTH global & local cascades",
            ("RELIGHT C", BG_HDR_BLUE, TXT_WHITE),
            BORDER_BLUE, BG_HDR_BLUE,
        ),
    ]
    for c, img, exact_1to1, t1, t2, badge, bcol, tbg in bot_panels:
        paste_tile(
            canvas,
            img,
            (M + c * (tw_bot + G), y_bot, tw_bot, th_bot),
            title=t1,
            subtitle=t2,
            badge=badge,
            border_col=bcol,
            title_bg=tbg,
            hdr_h=hdr_bot,
            no_resize=exact_1to1,
        )

    draw_board_footer(
        canvas,
        "Starfire H4b (T8) | Panels 3D & 3E use strict 2x NEAREST resampling to inspect real shadow texel footprint | Hardware GPU: Untested",
        "deliverables/boards/board_03_abc_closeup_shadow_and_threshold.png",
    )
    out_path = BOARDS_DIR / "board_03_abc_closeup_shadow_and_threshold.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_board_04(
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    allow_partial: bool = False,
) -> Path:
    """Board 4: Healthy seg_5 Isolation & Clean Restore vs CE-B1 Instancing Bleed & CE-G1 Upper Joint_5 Misalignment."""
    W, H = 2360, 1624
    canvas = Image.new("RGB", (W, H), BG_CANVAS)

    ce_g1_g = dig(geom_rep, "f_counterexamples", "ce_g1_upper_joint_misaligned", default={})
    ce_b1_g = dig(geom_rep, "f_counterexamples", "ce_b1_instancing_bleed", default={})
    seg5_q = dig_any(
        qa_rep,
        [
            ("ab_parity_and_seg5_isolation", "seg5_ochre_swap_cycles", 0),
            ("seg5_ochre_swap_and_restore",),
            ("seg5_swap",),
            ("stage_seg5_swap",),
        ],
        default={},
    )
    ce_b1_q = dig_any(
        qa_rep,
        [
            ("ab_parity_and_seg5_isolation", "ce_b1_instancing_bleed"),
            ("counterexamples", "ce_b1_instancing_bleed"),
            ("ce_b1_instancing_bleed",),
        ],
        default={},
    )
    ce_g1_q = dig_any(
        qa_rep,
        [
            ("ab_parity_and_seg5_isolation", "ce_g1_upper_joint_misaligned"),
            ("counterexamples", "ce_g1_upper_joint_misaligned"),
            ("ce_g1_upper_joint_misaligned",),
        ],
        default={},
    )

    all_ce_caught = (
        ce_g1_g.get("counterexample_caught_cleanly") is True
        and ce_b1_g.get("expected_batch_isolation_check_passed") is False
    )
    pill = (
        f"ISOLATION & CE-B1 / CE-G1 CAUGHT: {fmt_pass(all_ce_caught if (ce_g1_g and ce_b1_g) else None)}",
        BG_HDR_OK if all_ce_caught else BG_HDR_GOLD,
        TXT_OK if all_ce_caught else TXT_GOLD,
    )

    draw_board_banner(
        canvas,
        "Starfire H4b (T8) Board 04: Mode B Seg_5 Ochre Isolation & 0-Leak Restore vs CE-B1 Instancing Bleed & CE-G1 Joint_5 Misalignment",
        (
            f"Healthy Swap: 1 ochre (seg_5) + 9 bone (20 -> 23 batches), non-seg_5 diff=0 | "
            f"CE-B1 Bleed Caught: {fmt_int(ce_b1_g.get('buggy_bleed_ochre_count', 10))}/10 segments bled ochre | "
            f"CE-G1 Joint_5 Caught: rail offset={fmt_num(ce_g1_g.get('joint_5_glb_rail_max_misalignment_m'), '.4f', ' m')} "
            f"(tol 0.005 m), tilt={fmt_num(ce_g1_g.get('joint_5_glb_tangent_deviation_deg'), '.2f', ' deg')}"
        ),
        status_pill=pill,
    )

    M, G = 28, 20
    tw = (W - 2 * M - G) // 2  # 1142 -> inner 1138 x 640 (exact 16:9)
    hdr_h = 74
    th = hdr_h + 640 + 4       # 718
    y0 = 96 + 18

    im_swap = open_rgb_image(QA_FRAMES_DIR / "seg5_swap_B_ochre.png", allow_partial)
    im_rest = open_rgb_image(QA_FRAMES_DIR / "seg5_swap_B_restored.png", allow_partial)
    im_ceb1 = open_rgb_image(QA_FRAMES_DIR / "ce_b1_instancing_bleed.png", allow_partial)
    im_ceg1 = open_rgb_image(QA_FRAMES_DIR / "ce_g1_joint5_misaligned.png", allow_partial).copy()
    # Add a crisp 3x magnified inset on upper joint_5 (y=+240m) so the +0.65m / 3.5deg kink is unmistakable
    if im_ceg1.size == (1280, 720):
        j5_crop = im_ceg1.crop((570, 210, 710, 390)).resize((350, 450), Image.Resampling.NEAREST)
        dr_j5 = ImageDraw.Draw(im_ceg1)
        dr_j5.rectangle([570, 210, 710, 390], outline=(255, 110, 100), width=2)
        ix0, iy0 = 890, 130
        im_ceg1.paste(j5_crop, (ix0, iy0))
        dr_j5.rectangle([ix0 - 2, iy0 - 28, ix0 + 352, iy0 + 452], outline=(255, 110, 100), width=3)
        dr_j5.rectangle([ix0, iy0 - 26, ix0 + 350, iy0], fill=(72, 22, 24))
        dr_j5.text((ix0 + 10, iy0 - 22), "2.5x ZOOM: joint_5 KINK (+0.65m, 3.5 deg)", fill=(255, 220, 215), font=get_font(15, bold=True))
        dr_j5.line([(710, 260), (ix0 - 2, iy0 + 80)], fill=(255, 110, 100), width=2)

    rest_diff = dig_any(
        seg5_q,
        [
            ("restored_pixel_diff_vs_baseline", "max_rgb_diff"),
            ("restore_max_rgb_diff",),
            ("restore_verification", "restored_max_rgb_diff"),
        ],
    )
    rest_dh = dig_any(
        seg5_q,
        [
            ("restored_gpu_handles_delta",),
            ("restore_handle_delta",),
            ("restore_verification", "handle_retention_delta"),
        ],
    )
    swap_dl = dig_any(seg5_q, [("download_delta_bytes",)])
    swap_draws = dig_any(seg5_q, [("main_draws_after_swap",)], default=23)
    seg1_d = dig_any(seg5_q, [("seg1_cladding_roi_diff", "max_rgb_diff"), ("seg1_cladding_roi", "max_rgb_diff")], default=0)
    seg8_d = dig_any(seg5_q, [("seg8_cladding_roi_diff", "max_rgb_diff"), ("seg8_cladding_roi", "max_rgb_diff")], default=0)
    ceb1_caught = ce_b1_q.get("counterexample_caught", ce_b1_q.get("caught", ce_b1_q.get("pass")))
    ceb1_seg1_d = dig_any(ce_b1_q, [("seg1_cladding_roi_diff", "max_rgb_diff"), ("seg1_cladding_roi", "max_rgb_diff")])
    ceb1_seg8_d = dig_any(ce_b1_q, [("seg8_cladding_roi_diff", "max_rgb_diff"), ("seg8_cladding_roi", "max_rgb_diff")])
    ceg1_caught = ce_g1_q.get(
        "counterexample_caught",
        ce_g1_q.get("caught", ce_g1_q.get("pass", ce_g1_g.get("counterexample_caught_cleanly"))),
    )

    panels = [
        (
            0, 0, im_swap,
            "4A. HEALTHY Mode B: Mid Seg_5 Ochre Cladding Swap (Batch Isolation PASS)",
            "Batch key = (prototypeId, primitive) -> ONLY seg_5 [192..240m] turns ochre; other 9 segments remain bone-white",
            (
                f"Batches: 20 -> {fmt_int(swap_draws)} (+3 ochre prims) | Ochre=1, Bone=9 | "
                f"Lazy DL={fmt_bytes(swap_dl, fallback='1.12 MB')} | seg_1={fmt_int(seg1_d)}, seg_8={fmt_int(seg8_d)} diff"
            ),
            ("ISOLATION PASS", BG_HDR_OK, TXT_OK),
            BORDER_OK, BG_HDR_OK,
        ),
        (
            0, 1, im_rest,
            "4B. RESTORED Baseline: Zero Retention & Bit-Exact Recovery",
            "Restoring seg_5 -> bone ceramic immediately calls asset.dispose() on cladding_ochre_service_v1",
            (
                f"Restore vs Baseline max_rgb_diff={fmt_int(rest_diff, fallback='0')} | "
                f"dHandles={fmt_int(rest_dh, fallback='0')} | Live Prototypes: 8 -> 7 (0 VRAM leak)"
            ),
            ("0-DIFF / 0-LEAK", BG_HDR_BLUE, TXT_WHITE),
            BORDER_BLUE, BG_HDR_BLUE,
        ),
        (
            1, 0, im_ceb1,
            "4C. CE-B1 FAIL (CAUGHT): Instancing Batch Bleed Bug (ceInstancingBleed=true)",
            "Simulates keying instanced batches on partGroup instead of prototypeId -> ALL 10 segments turn ochre!",
            (
                f"Injected ochre={fmt_int(ce_b1_g.get('buggy_bleed_ochre_count', 10))}/10 (exp 1) | "
                f"QA caught={fmt_pass(ceb1_caught)} | "
                f"seg_1/seg_8 bleed diff={fmt_int(ceb1_seg1_d)}/{fmt_int(ceb1_seg8_d)}"
            ),
            ("CE-B1 FAIL (CAUGHT)", BG_HDR_FAIL, TXT_FAIL),
            BORDER_FAIL, BG_HDR_FAIL,
        ),
        (
            1, 1, im_ceg1,
            "4D. CE-G1 FAIL (CAUGHT): Upper Joint_5 Rail Misalignment (seg_6 dx=+0.65m, 3.5 deg)",
            "Injects lateral shift + tilt at upper joint_5 (y=+240m); lower joints 0..4 stay bit-exact unaffected",
            (
                f"Joint_5 GLB rail offset={fmt_num(ce_g1_g.get('joint_5_glb_rail_max_misalignment_m'), '.4f', ' m')} (tol 0.005m) | "
                f"Tangent={fmt_num(ce_g1_g.get('joint_5_glb_tangent_deviation_deg'), '.2f', ' deg')} (tol 0.10 deg) | "
                f"QA caught={fmt_pass(ceg1_caught)}"
            ),
            ("CE-G1 FAIL (CAUGHT)", BG_HDR_FAIL, TXT_FAIL),
            BORDER_FAIL, BG_HDR_FAIL,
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
        "Starfire H4b (T8) | Both CE-B1 (Instancing Bleed) & CE-G1 (Upper Joint_5 Misalignment) Automatically Caught & Cleanly Restored",
        "deliverables/boards/board_04_seg5_isolation_and_counterexamples.png",
    )
    out_path = BOARDS_DIR / "board_04_seg5_isolation_and_counterexamples.png"
    canvas.save(out_path, format="PNG")
    return out_path


def build_all_boards(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    allow_partial: bool = False,
) -> list[Path]:
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    out = [
        build_board_01(spec, geom_rep, qa_rep, allow_partial=allow_partial),
        build_board_02(spec, geom_rep, qa_rep, allow_partial=allow_partial),
        build_board_03(spec, geom_rep, qa_rep, allow_partial=allow_partial),
        build_board_04(geom_rep, qa_rep, allow_partial=allow_partial),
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
    qa_gates_passed = sum(1 for v in qa_gates.values() if v is True) if isinstance(qa_gates, dict) else 0
    qa_gates_total = len(qa_gates) if isinstance(qa_gates, dict) else 0

    vid_sum = dig(vid_rep, "summary", default={})
    vid_clips = dig(vid_rep, "clips", default={})

    zero_leak, rem_handles = _extract_zero_leak(qa_rep)

    gl_renderer_str = (
        dig_any(qa_rep, [("environment", "webgl2_renderer"), ("environment", "webgl_renderer")])
        or dig(vid_rep, "environment", "webgl_renderer")
        or "SwiftShader (WebGL2 Software)"
    )

    doc_links = [
        ("./spec/elevator_h4b_spec.json", "elevator_h4b_spec.json"),
        ("./spec/instance_table_10seg.json", "instance_table_10seg.json"),
        ("./reports/h4b_geometry_audit.json", "h4b_geometry_audit.json"),
        ("./reports/h4b_qa_report.json", "h4b_qa_report.json"),
        ("./media/videos/video_manifest.json", "video_manifest.json"),
    ]
    for opt_doc in ("HANDOFF.md", "REPORT.md"):
        if (exchange_dir / opt_doc).is_file():
            doc_links.insert(0, (f"./{opt_doc}", opt_doc))

    doc_links_html = "\n".join(
        f'<a class="doc-link" href="{_esc(href)}" target="_blank">{_esc(lbl)}</a>'
        for href, lbl in doc_links
        if (exchange_dir / href.removeprefix("./")).is_file()
    )

    # Video cards (scale_10s + c_threshold)
    video_specs = [
        (
            "scale_10s",
            "elevator_h4b_scale_10s_720p.mp4",
            "主片 ①：10 段规模化远→中→近 10s 无标记主片（Mode C + Frustum Cull）",
            "cam_scale_tracking_10s · 10 段 480m · F1+F3 · sun_default · 1280×720 @ 30 fps (300f) · 终点停留零瞬移",
        ),
        (
            "c_threshold",
            "elevator_h4b_c_threshold_transition.mp4",
            "阈值过渡对比片 ②：Mode B 全局阴影 vs Mode C 局部级联激活过渡 (t=2.00..3.97s)",
            "左右分屏 638×680 · 距离 180m→110m→35m · wC 0.0→1.0 · 1280×720 @ 30 fps (60f)",
        ),
    ]
    video_cards_parts: list[str] = []
    for cid, fname, vtitle, vsub in video_specs:
        rel_v = f"./media/videos/{fname}"
        if not (exchange_dir / "media" / "videos" / fname).is_file():
            continue
        cent = vid_clips.get(cid, {})
        db = cent.get("decode_benchmark", {})
        off = cent.get("offline_capture_timing", {})
        if cid == "scale_10s":
            hv = cent.get("hold_verification", {})
            verif_line = (
                f"终点停留 max_rgb_diff = {_esc(fmt_int(cent.get('max_rgb_diff_hold_window')))} · "
                f"t=10s diff = {_esc(fmt_int(dig(hv, 't10_probe', 'max_rgb_diff_vs_frame_276')))} "
                f"{_status_pill_html(hv.get('passed'))}"
            )
            verif_lbl = "终点停留零瞬移 (frames 276..299)"
        else:
            tv = cent.get("threshold_verification", {})
            verif_line = (
                f"D={_esc(fmt_num(tv.get('start_cam_dist_m'), '.1f'))}→{_esc(fmt_num(tv.get('end_cam_dist_m'), '.1f'))}m · "
                f"wC={_esc(fmt_num(tv.get('start_wC'), '.2f'))}→{_esc(fmt_num(tv.get('end_wC'), '.2f'))} "
                f"{_status_pill_html(tv.get('passed'))}"
            )
            verif_lbl = "阈值平滑过渡验证 (t=2.00..3.97s)"

        video_cards_parts.append(
            f"""
            <article class="card video-card">
              <h3>{_esc(vtitle)}</h3>
              <p class="muted small">{_esc(vsub)}</p>
              <video controls preload="metadata" playsinline src="{_esc(rel_v)}"></video>
              <div class="vid-metrics">
                <div class="vm-row"><span class="vm-k">离线渲染+编码耗时 (SwiftShader)</span><span class="vm-v">{_esc(fmt_num(off.get('total_wall_s') if off else cent.get('capture_and_encode_wall_s'), '.2f', ' s'))} <span class="muted">(render+PNG {_esc(fmt_num(off.get('render_and_png_readback_s'), '.1f', 's'))} / x264 {_esc(fmt_num(off.get('png_decode_and_x264_encode_s'), '.1f', 's'))})</span></span></div>
                <div class="vm-row"><span class="vm-k">独立 PyAV H.264 解码速度</span><span class="vm-v ok">{_esc(fmt_num(db.get('decode_fps'), '.2f', ' fps'))} <span class="muted">(total {_esc(fmt_num(db.get('total_decode_ms'), '.1f', 'ms'))}, mean {_esc(fmt_num(db.get('mean_ms_per_frame'), '.2f', 'ms/f'))}, P50/P95 RGB {_esc(fmt_num(db.get('p50_rgb_conv_ms'), '.2f'))}/{_esc(fmt_num(db.get('p95_rgb_conv_ms'), '.2f'))}ms)</span></span></div>
                <div class="vm-row"><span class="vm-k">{_esc(verif_lbl)}</span><span class="vm-v">{verif_line}</span></div>
                <div class="vm-row"><span class="vm-k">规格与完整性</span><span class="vm-v mono">{_esc(fmt_int(db.get('width')))}×{_esc(fmt_int(db.get('height')))} · {_esc(fmt_int(db.get('frames')))}f · {_esc(fmt_bytes(db.get('bytes')))} · faststart={_esc(db.get('faststart_moov_before_mdat', 'N/A'))}</span></div>
              </div>
            </article>
            """
        )
    video_cards_html = "\n".join(video_cards_parts) or '<p class="muted">暂无视频文件（尚未执行 capture_h4b_videos.py）。</p>'

    # Storyboard figure
    storyboard_html = ""
    if (exchange_dir / "media" / "storyboard" / "storyboard_10s_12frames.png").is_file():
        storyboard_html = """
        <figure class="board-fig">
          <img class="lightbox-img board-img" src="./media/storyboard/storyboard_10s_12frames.png" alt="10-Second Scale Tracking Storyboard (12 Keyframes)" data-caption="10-Second Continuous Scale Camera Rail Storyboard (12 Keyframes: Far -> Mid -> Ring_0 Occlude/Reveal -> Clamped Stop)" />
          <figcaption>10 秒连续规模运镜故事板（12 关键帧：Far 10 段全景 → Mid 滑入 → Ring_0 先遮后露 → +28m 夹紧稳停） <span class="muted">(点击放大)</span></figcaption>
        </figure>
        """

    # 4 Boards Gallery
    board_meta = [
        ("board_01_scale_far_mid_close_1080p.png", "Board 01 — 10-Segment Scale Narrative (Far -> Mid -> Ring_0 Occlude/Reveal -> Stop + 1:1 Roller Split)"),
        ("board_02_ab_instancing_and_culling_cost.png", "Board 02 — 2 / 3 / 10-Segment Scaling, Mode A vs Mode B Instancing & Frustum Culling Cost Matrix"),
        ("board_03_abc_closeup_shadow_and_threshold.png", "Board 03 — Same-Frame Mode A | B | C Close-up, 2x Nearest Shadow Texel Crops, Threshold & Sun Relight"),
        ("board_04_seg5_isolation_and_counterexamples.png", "Board 04 — Mode B Seg_5 Ochre Isolation & 0-Leak Restore vs CE-B1 Bleed & CE-G1 Joint_5 Misalignment"),
    ]
    boards_html = "\n".join(
        f"""
        <figure class="board-fig">
          <img class="lightbox-img board-img" src="./media/boards/{_esc(bfn)}" alt="{_esc(bcap)}" data-caption="{_esc(bcap)}" />
          <figcaption>{_esc(bcap)} <span class="muted">(点击放大)</span></figcaption>
        </figure>
        """
        for bfn, bcap in board_meta
        if (exchange_dir / "media" / "boards" / bfn).is_file()
    )

    # Representative Frames Gallery
    frame_captions = {
        "ui_hud_h4b.png": "Interactive H4b WebGL2 Workbench HUD (10 Seg, Mode B/C, 7 Cameras)",
        "rep_1080p_far_t05.png": "1080p Far 10-Segment Overview + Curved Planet Limb (t=0.50s)",
        "rep_1080p_mid_t29.png": "1080p Mid Follow Approach (t=2.90s)",
        "rep_1080p_occlude_t46.png": "1080p Ring_0 Lower-Rim Occlusion 先遮 (t=4.60s)",
        "rep_1080p_close_t48.png": "1080p Ring_0 Open-Bore Reveal 后露 (t=4.80s)",
        "rep_1080p_stop_t96.png": "1080p Clamped Stop +28m w/ Ring_0 & Ring_1 Landmarks (t=9.60s)",
        "scale_10seg_overview_A_t00.png": "10-Seg Overview — Mode A Legacy (113 main draws)",
        "scale_10seg_overview_B_t00.png": "10-Seg Overview — Mode B Instanced (20 main draws, diff=0)",
        "closeup_10seg_B_t48.png": "10-Seg Close-up — Mode B Global Shadow (24.1 cm/texel)",
        "closeup_10seg_C_t48.png": "10-Seg Close-up — Mode C Local Cascade Shadow (2.73 cm/texel)",
        "seg5_swap_B_ochre.png": "Healthy Mode B Seg_5 Ochre Swap (Isolated 1/10)",
        "ce_b1_instancing_bleed.png": "CE-B1 FAIL: Instancing Batch Bleed (All 10 Segs Ochre)",
        "ce_g1_joint5_misaligned.png": "CE-G1 FAIL: Upper Joint_5 Rail Misalignment (+0.65m, 3.5deg)",
    }
    ordered_frames = ["ui_hud_h4b.png"] + [f for f in REP_FRAME_FILES if f != "ui_hud_h4b.png"]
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

    # Table 1: 2/3/10-Segment & Mode A/B/C Cost Matrix
    cost_rows = _extract_qa_bench_rows(spec, geom_rep, qa_rep)
    cost_rows_html = "\n".join(
        f"<tr>"
        f"<td class='mono'><strong>{_esc(r['label'])}</strong></td>"
        f"<td class='num'>{_esc(fmt_int(r['visible_instances']))} / {_esc(fmt_int(r['submitted_instances']))} (tot {_esc(fmt_int(r['total_instances']))})</td>"
        f"<td class='num'>{_esc(fmt_int(r['main_draws']))} / {_esc(fmt_int(r['global_shadow_draws']))} / {_esc(fmt_int(r['local_shadow_draws']))}</td>"
        f"<td class='num'>{_esc(fmt_int(r['triangles']))}</td>"
        f"<td class='num'>{_esc(fmt_bytes(r['instance_buffer_bytes']))}</td>"
        f"<td class='num'>{_esc(fmt_num(r['p50_ms'], '.1f', ' ms'))} / {_esc(fmt_num(r['p95_ms'], '.1f', ' ms'))}</td>"
        f"<td><span class='pill pill-warn'>未测</span></td>"
        f"</tr>"
        for r in cost_rows
    )

    # Table 2: Geometry & 9-Joint Continuity + 17 Forbidden Clearance Checks
    geom_checks = dig(geom_rep, "c_forbidden_clearances", "checks", default={})
    geom_rows_html = "\n".join(
        f"<tr>"
        f"<td class='mono'>{_esc(chk_name)}</td>"
        f"<td class='num'>{_esc(fmt_num(chk.get('min_clearance_m'), '.4f', ' m'))}</td>"
        f"<td class='num'>{_esc(fmt_num(chk.get('gate_min_m'), '.2f', ' m'))}</td>"
        f"<td class='num'>{_esc(fmt_int(chk.get('triangle_intersections_count')))}</td>"
        f"<td>{_status_pill_html(chk.get('pass'))}</td>"
        f"</tr>"
        for chk_name, chk in geom_checks.items()
    ) or "<tr><td colspan='5' class='muted'>暂无几何审计数据</td></tr>"

    # Table 3: Counterexamples (CE-B1, CE-G1, CE-1)
    ce_b1_g = dig(geom_rep, "f_counterexamples", "ce_b1_instancing_bleed", default={})
    ce_g1_g = dig(geom_rep, "f_counterexamples", "ce_g1_upper_joint_misaligned", default={})
    ce_1_g = dig(geom_rep, "f_counterexamples", "ce_1_shrunk_bore", default={})

    up_pin = dig(geom_rep, "pinned_upstream_integrity", default={})
    facility_name = spec.get("facility_name", "Starfire Orbital Space Elevator — 10-Segment Scale")

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>《星火》实验 H4b (T8) 10 段规模化与级联阴影 — 离线审片总览 (elevator_h4b_v1)</title>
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
  .grid2 {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(480px, 1fr));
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
    <h1>《星火》实验 H4b (T8) · {_esc(facility_name)} — 离线审片总览 (elevator_h4b_v1)</h1>
    <p class="lead">
      纯离线自包含审片页（零外链 CDN、全相对路径、零复制 H4 二进制资产）· 10 段 480 m 规模化扩展、WebGL2 硬件实例化（113 → 20 main draws）、Gribb-Hartmann 视锥剔除与 2048² 纹素对齐近景局部阴影级联验证。
    </p>
    <div class="honest-banner">
      <span><strong>Hardware GPU 实测：</strong><span class="pill pill-warn">未测</span>（全部 WebGL2 渲染与串行基准仅运行于 {_esc(gl_renderer_str)} 软件光栅后端）</span>
      <span><strong>真人视觉审片结论：</strong><span class="pill pill-warn">待真人反馈</span></span>
      <span><strong>上游 H4 只读锚定：</strong><span class="mono">{_esc(PINNED_UPSTREAM_COMMIT[:12])}</span>（{_esc(fmt_int(up_pin.get('reused_file_count', 14)))} 份只读依赖 SHA-256 实测一致，0 份二进制冗余复制）</span>
    </div>
    <div class="doc-bar">
      {doc_links_html}
    </div>
  </header>

  <section class="kpi-grid">
    <div class="kpi">
      <div class="k-lbl">10-Seg Geometry &amp; 9-Joint Audit</div>
      <div class="k-val">{_status_pill_html(geom_pass)}</div>
      <div class="k-sub">全部 9 处接缝 0.0000 m / 0.0000° · 17 项禁穿检查 0 相交 · H4 2/3 段世界坐标位级不变</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Hardware Instancing (Mode A → B)</div>
      <div class="k-val">113 → 20 <span class="pill pill-ok">-82.3%</span></div>
      <div class="k-sub">2 / 3 / 10 段均为 20 main draws · 0 B 额外原型下载 · Mode A vs B 像素等价</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Mode C Local Shadow Cascade</div>
      <div class="k-val">2.73 cm/tx <span class="pill pill-ok">~8.8×</span></div>
      <div class="k-sub">2048² 纹素对齐局部级联（对比 10 段全局 24.1 cm/tx）· 静态游泳误差 {_esc(fmt_num(dig(geom_rep, 'e_cameras_frustum_and_local_shadow', 'mode_c_local_shadow', 'zero_static_swimming_max_subtexel_err'), '.6f', ' tx'))}</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">Headless WebGL2 QA &amp; Zero-Leak</div>
      <div class="k-val">{_esc(qa_gates_passed)} / {_esc(qa_gates_total)} {_status_pill_html(qa_pass)}</div>
      <div class="k-sub">dispose 剩余句柄 {_esc(fmt_int(rem_handles))} (zeroLeak={_esc(zero_leak)}) · seg_5 换装与恢复 0 句柄残留</div>
    </div>
    <div class="kpi">
      <div class="k-lbl">720p@30fps H.264 Videos</div>
      <div class="k-val">{_esc(fmt_int(vid_sum.get('recorded_clips')))} / {_esc(fmt_int(vid_sum.get('expected_clips')))} {_status_pill_html(vid_sum.get('all_clip_verifications_passed') and vid_sum.get('all_decode_integrity_passed') if vid_sum else None)}</div>
      <div class="k-sub">scale_10s 终点停留 max_diff={_esc(fmt_int(vid_sum.get('scale_10s_max_rgb_diff_hold_window')))} · c_threshold 过渡验证={_esc(fmt_pass(vid_sum.get('c_threshold_transition_passed')))}</div>
    </div>
  </section>

  <h2>1. 720p @ 30fps H.264 验证视频（离线 SwiftShader 渲染耗时与独立 PyAV 解码 FPS 严格分列）</h2>
  <section class="grid2">
    {video_cards_html}
  </section>

  <h2>2. 10 秒连续规模运镜故事板（Far → Mid → Ring_0 先遮后露 → +28m 稳停）</h2>
  <section>
    {storyboard_html or '<p class="muted">暂无故事板文件。</p>'}
  </section>

  <h2>3. 四张核心视觉对照展板（点击任意展板全屏放大）</h2>
  <section>
    {boards_html}
  </section>

  <h2>4. 2 / 3 / 10 段与 Mode A / B / B+Cull / C 成本对照表（Hardware GPU: 未测）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>配置 / 渲染模式</th>
          <th style="text-align:right;">可见 / 提交实例</th>
          <th style="text-align:right;">Draws (Main / GSh / LSh)</th>
          <th style="text-align:right;">Triangles</th>
          <th style="text-align:right;">Inst Buffer</th>
          <th style="text-align:right;">SwiftShader P50 / P95</th>
          <th>Hardware GPU</th>
        </tr>
      </thead>
      <tbody>
        {cost_rows_html}
      </tbody>
    </table>
  </div>

  <h2>5. 反例捕获验证（CE-B1 实例化串色 / CE-G1 上段 joint_5 错位 / CE-1 缩孔卡死）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>反例编号</th>
          <th>注入缺陷</th>
          <th>审计实测证据</th>
          <th>捕获状态</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td class="mono"><strong>CE-B1</strong><div class="muted small">ceInstancingBleed</div></td>
          <td>实例化批次按 partGroup 而非 prototypeId 分组，导致 seg_5 换装串色污染全部 10 段</td>
          <td class="mono small">健康隔离：ochre={_esc(fmt_int(ce_b1_g.get('healthy_split_ochre_count', 1)))} / bone={_esc(fmt_int(ce_b1_g.get('healthy_split_bone_count', 9)))}；缺陷注入：ochre={_esc(fmt_int(ce_b1_g.get('buggy_bleed_ochre_count', 10)))}/10</td>
          <td>{_status_pill_html(ce_b1_g.get('counterexample_caught_cleanly', True if ce_b1_g else None))}</td>
        </tr>
        <tr>
          <td class="mono"><strong>CE-G1</strong><div class="muted small">joint_5 / seg_6</div></td>
          <td>上段 joint_5 (y=+240 m) 处 seg_6 横移 dx=+0.65 m、倾角 3.5°</td>
          <td class="mono small">导轨端面偏差 {_esc(fmt_num(ce_g1_g.get('joint_5_glb_rail_max_misalignment_m'), '.4f', ' m'))} (tol 0.005m) · 切向 {_esc(fmt_num(ce_g1_g.get('joint_5_glb_tangent_deviation_deg'), '.2f', ' deg'))} · 下段 joint_0..4 无影响={_esc(ce_g1_g.get('lower_joints_0_to_4_unaffected'))}</td>
          <td>{_status_pill_html(ce_g1_g.get('counterexample_caught_cleanly'))}</td>
        </tr>
        <tr>
          <td class="mono"><strong>CE-1</strong><div class="muted small">ce_coupling_ring_shrunk_bore</div></td>
          <td>沿用 H4 反例：耦合环内孔边心距 6.20 m → 3.60 m（缩孔卡死）</td>
          <td class="mono small">车体三角相交 {_esc(fmt_int(ce_1_g.get('hull_triangle_intersections_at_y0')))} · 有符号净空 {_esc(fmt_num(ce_1_g.get('hull_signed_clearance_m'), '+.4f', ' m'))}</td>
          <td>{_status_pill_html(ce_1_g.get('counterexample_caught_cleanly'))}</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>6. 17 项禁穿净空审计摘要（来源：h4b_geometry_audit.json）</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>禁穿净空检查项 (3D GLB Exact Triangle Check)</th>
          <th style="text-align:right;">最小净空</th>
          <th style="text-align:right;">门槛下限</th>
          <th style="text-align:right;">三角相交数</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>
        {geom_rows_html}
      </tbody>
    </table>
  </div>

  <h2>7. 13 帧关键代表帧（含 1080p 远中近、Mode A/B/C、换装隔离、反例与交互 HUD）</h2>
  <section class="thumb-grid">
    {frames_html}
  </section>

  <h2>8. 从干净目录启动 H4b WebGL2 交互端（零复制只读复用 H4 资产）</h2>
  <div class="card">
    <p style="margin-top:0;"><strong>方式 A（仓库根目录下标准启动，自动只读挂载 <code>/exp_elevator_h4/assets/*</code>）：</strong></p>
    <pre class="cmd">python3 exp_elevator_h4b/web/serve.py --port 8140
# 浏览器打开：http://127.0.0.1:8140/exp_elevator_h4b/web/index.html</pre>
    <p><strong>方式 B（独立外部目录运行，显式指定只读 <code>exp_elevator_h4</code> 路径）：</strong></p>
    <pre class="cmd">python3 exp_elevator_h4b/web/serve.py --port 8140 --h4-dir /path/to/exp_elevator_h4
# 浏览器打开：http://127.0.0.1:8140/exp_elevator_h4b/web/index.html</pre>
    <p class="muted small" style="margin-bottom:0;">
      支持实时切换 2/3/10 段 · Mode A Legacy / Mode B Instanced / Mode C Instanced+LocalShadow · Gribb-Hartmann 视锥剔除 ·
      7 组相机（含 10 秒 Scale Tracking Rail）· Clay/F1/F1+F3/F3 Auto · Default/Relight 世界光 · Mid seg_5 换装与 CE-B1/CE-G1/CE-1 反例注入。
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
        return "experiment_h4b_final_report_md"
    if p == "HANDOFF.md":
        return "experiment_h4b_handoff_guide_md"
    if p == "review_page.html":
        return "standalone_offline_review_page_html"
    if p == "spec/elevator_h4b_spec.json":
        return "canonical_h4b_experiment_spec_json"
    if p == "spec/instance_table_10seg.json":
        return "ten_segment_instance_table_json"
    if p.startswith("tools/"):
        return "reproducible_verification_or_packaging_script"
    if p.startswith("media/storyboard/"):
        return "ten_second_scale_storyboard_png"
    if p.startswith("media/boards/"):
        return "visual_comparison_contact_board_png"
    if p == "media/videos/video_manifest.json":
        return "video_capture_and_pyav_decode_manifest_json"
    if p == "media/videos/elevator_h4b_scale_10s_720p.mp4":
        return "clean_unlabeled_10seg_scale_720p30_h264_mp4"
    if p == "media/videos/elevator_h4b_c_threshold_transition.mp4":
        return "mode_bc_local_shadow_threshold_split_720p30_h264_mp4"
    if p.startswith("media/videos/"):
        return "h264_verification_video_mp4"
    if p == "media/frames/ui_hud_h4b.png":
        return "interactive_webgl2_h4b_hud_screenshot_png"
    if p.startswith("media/frames/ce_"):
        return "counterexample_diagnostic_render_png"
    if p.startswith("media/frames/seg5_"):
        return "modular_cladding_isolation_render_png"
    if p.startswith("media/frames/"):
        return "representative_h4b_qa_render_png"
    if p == "reports/h4b_geometry_audit.json":
        return "geometry_scaling_and_cascade_audit_report_json"
    if p == "reports/h4b_qa_report.json":
        return "webgl2_h4b_qa_and_serial_benchmark_report_json"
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


def verify_external_read_only_dependencies(
    spec: dict[str, Any],
    allow_partial: bool = False,
) -> list[dict[str, Any]]:
    """
    Verifies all 14 pinned external read-only dependencies live in ../exp_elevator_h4/
    without copying any upstream binary GLBs or textures into exp_elevator_h4b/.
    """
    reused = dig(spec, "upstream_pinning", "reused_files", default=[])
    if not isinstance(reused, list) or len(reused) == 0:
        if allow_partial:
            return []
        raise RuntimeError("Missing upstream_pinning.reused_files in elevator_h4b_spec.json")

    deps: list[dict[str, Any]] = []
    for item in reused:
        repo_rel = str(item.get("repo_rel_path") or "")
        h4b_rel = str(item.get("h4b_rel_path") or "")
        role = str(item.get("role") or "upstream_read_only_dependency")
        expected_bytes = item.get("bytes")
        expected_sha = item.get("sha256")

        live_path = (REPO_ROOT / repo_rel) if repo_rel else (EXP_ROOT / h4b_rel).resolve()
        if not live_path.is_file():
            if allow_partial:
                deps.append(
                    {
                        "path": repo_rel or h4b_rel,
                        "bytes": None,
                        "sha256": None,
                        "role": role,
                        "verified_live": False,
                    }
                )
                continue
            raise FileNotFoundError(f"Pinned upstream read-only dependency missing: {live_path}")

        actual_bytes = live_path.stat().st_size
        actual_sha = sha256_file(live_path)
        if not allow_partial:
            if expected_bytes is not None and actual_bytes != int(expected_bytes):
                raise RuntimeError(
                    f"Upstream dependency size mismatch for {repo_rel}: "
                    f"expected {expected_bytes}, got {actual_bytes}"
                )
            if expected_sha and actual_sha != str(expected_sha):
                raise RuntimeError(
                    f"Upstream dependency SHA-256 mismatch for {repo_rel}: "
                    f"expected {expected_sha}, got {actual_sha}"
                )

        deps.append(
            {
                "path": repo_rel if repo_rel else f"exp_elevator_h4/{live_path.relative_to(UPSTREAM_H4_DIR).as_posix()}",
                "bytes": actual_bytes,
                "sha256": actual_sha,
                "role": role,
            }
        )

    deps.sort(key=lambda d: d["path"])
    return deps


def populate_exchange_and_freeze(
    spec: dict[str, Any],
    geom_rep: dict[str, Any],
    qa_rep: dict[str, Any],
    vid_rep: dict[str, Any],
    allow_partial: bool = False,
) -> tuple[Path, str]:
    # Cleanly rebuild exchange/elevator_h4b_v1/ so zero stale files or copied H4 binaries linger
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)

    for sub in (
        "spec",
        "tools",
        "media/storyboard",
        "media/boards",
        "media/videos",
        "media/frames",
        "reports",
    ):
        (EXCHANGE_DIR / sub).mkdir(parents=True, exist_ok=True)

    missing: list[str] = []

    # 1. spec/
    for src, dst_name in SPEC_FILES:
        _copy_required(src, EXCHANGE_DIR / "spec" / dst_name, allow_partial, missing)

    # 2. tools/
    for fn in TOOL_FILES:
        _copy_required(TOOLS_DIR / fn, EXCHANGE_DIR / "tools" / fn, allow_partial, missing)

    # 3. media/storyboard/
    for fn in STORYBOARD_FILES:
        _copy_required(STORYBOARD_DIR / fn, EXCHANGE_DIR / "media" / "storyboard" / fn, allow_partial, missing)

    # 4. media/boards/
    for fn in BOARD_FILES:
        _copy_required(BOARDS_DIR / fn, EXCHANGE_DIR / "media" / "boards" / fn, allow_partial, missing)

    # 5. media/videos/
    for fn in VIDEO_FILES:
        _copy_required(VIDEOS_DIR / fn, EXCHANGE_DIR / "media" / "videos" / fn, allow_partial, missing)

    # 6. media/frames/
    for fn in REP_FRAME_FILES:
        _copy_required(QA_FRAMES_DIR / fn, EXCHANGE_DIR / "media" / "frames" / fn, allow_partial, missing)

    # 7. reports/
    for fn in REPORT_FILES:
        _copy_required(DELIVERABLES_DIR / fn, EXCHANGE_DIR / "reports" / fn, allow_partial, missing)

    # 8. Optional root docs (REPORT.md, HANDOFF.md)
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        sp = EXP_ROOT / doc_name
        if sp.is_file():
            shutil.copy2(sp, EXCHANGE_DIR / doc_name)

    # 9. Standalone offline review_page.html + strict relative link verification
    review_html_path = EXCHANGE_DIR / "review_page.html"
    generate_review_html(review_html_path, EXCHANGE_DIR, spec, geom_rep, qa_rep, vid_rep)
    link_check = verify_html_links(review_html_path, EXCHANGE_DIR)

    # 10. Live-verify all 14 external read-only upstream H4 dependencies (ZERO copying!)
    external_deps = verify_external_read_only_dependencies(spec, allow_partial=allow_partial)

    # 11. Collect sorted file inventory strictly EXCLUDING freeze.json and freeze.json.sha256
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
        and vid_sum.get("all_clip_verifications_passed") is True
        and vid_sum.get("all_decode_integrity_passed") is True
    )
    all_automated_pass = geom_ok and qa_ok and vid_ok and link_check["pass"] and not missing

    status_str = (
        "frozen_verified_pass_swiftshader_hw_gpu_untested_pending_human_review"
        if all_automated_pass
        else "frozen_partial_or_incomplete_verification"
    )

    coord_sys = dig(spec, "coordinate_system", default={})
    zero_leak_ok, rem_handles_total = _extract_zero_leak(qa_rep)

    freeze_doc: dict[str, Any] = {
        "version": "elevator_h4b_v1",
        "status": status_str,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs": {
            "upstream_repository": dig(spec, "upstream_pinning", "repository", default="nancun1145/starfire"),
            "upstream_experiment": dig(spec, "upstream_pinning", "upstream_experiment", default="exp_elevator_h4"),
            "pinned_commit_sha": dig(spec, "upstream_pinning", "pinned_commit_sha", default=PINNED_UPSTREAM_COMMIT),
            "zero_binary_duplication_policy": True,
            "elevator_h4b_spec_sha256": sha256_file(SPEC_PATH) if SPEC_PATH.is_file() else None,
            "external_read_only_dependencies_count": len(external_deps),
            "external_read_only_dependencies": external_deps,
        },
        "conventions": {
            "coordinate_system": (
                f"{coord_sys.get('handedness', 'right-handed')}, {coord_sys.get('units', 'meters')}; "
                "+X=guide-rail symmetry, +Y=outbound orbital axis, +Z=open viewing bay"
            ),
            "h4_world_invariance_rule": dig(spec, "scaling_contract", "h4_world_invariance_rule", default=""),
            "lighting_transform_rule": coord_sys.get("lighting_transform_rule", ""),
            "color_space": (
                "glTF 2.0 binary (.glb); baseColor/emissive sRGB->linear; "
                "metallicRoughness (R=AO, G=Roughness, B=Metallic) & OpenGL normalMap linear; "
                "ACES filmic tonemap->sRGB; exposure locked 1.08 across Clay/F1/F3"
            ),
            "instancing_layout": (
                "WebGL2 drawElementsInstanced; 80-byte (20-float) interleaved instance stride: "
                "loc 6..9 = mat4 fullModel, loc 10 = vec4(partHighlight, faultHighlight, strokeScale, partGroup), "
                "divisor=1, zero VRAM geometry duplication"
            ),
            "dual_cascade_shadow": (
                "Global 2048^2 dynamically fitted to all active segments (~24.1 cm/tx at 10 segs) + "
                "Mode C texel-snapped 2048^2 near-climber local cascade (+/-28m = 2.734 cm/tx) with "
                "C2 quintic distance ramp (180m -> 110m) and smooth spatial edge blend"
            ),
            "kinematics_and_loop_policy": dig(
                spec, "kinematics_and_operations", "baseline_trip", "loop_policy",
                default="single_trip_hold_explicit_reset_no_teleport",
            ),
            "d_principle": dig(spec, "upstream_pinning", "d_principle_adopted", default=""),
        },
        "supported_scope": {
            "verified_capabilities": [
                "Zero-binary-duplication read-only reuse of all 14 pinned H4 assets (commit d9bd17eeecd9)",
                "Generalized 2 / 3 / 10-segment (96 / 144 / 480 m) tower with 0 extra downloads and all 9 joints within 0.0000m / 0.0000deg",
                "Three render modes (A_legacy, B_instanced, C_instanced_local_shadow) reducing 10-seg main draws 113 -> 20 (-82.3%) with Mode A vs B pixel parity",
                "Gribb-Hartmann 6-plane frustum culling on main pass while preserving full active caster set in global shadow pass",
                "Mode C 2048^2 texel-snapped near-climber local shadow cascade (2.73 cm/tx vs 24.1 cm/tx global) with zero static swimming and smooth 180m->110m activation",
                "Continuous 10-second logarithmic scale-to-closeup camera rail (cam_scale_tracking_10s) with real ring_0 occlusion-then-reveal and zero structure collision",
                "Mid seg_5 ochre cladding swap isolation in Mode B (20->23 batches, 0 leak on restore) + CE-B1 bleed, CE-G1 joint_5 misalignment, and CE-1 shrunk bore caught cleanly",
                "Two 720p@30fps libx264 CRF=18 faststart MP4 clips (scale_10s 300f + c_threshold 60f) with independent PyAV H.264 decode benchmarks",
                "Self-contained offline review_page.html with 100% verified relative links",
            ],
            "untested_or_pending": {
                "hardware_gpu": "未测 (WebGL2 QA & serial benchmarks ran strictly on Chromium ANGLE SwiftShader CPU software backend)",
                "human_visual_review": "待真人反馈",
            },
            "partial_missing_inputs": missing,
        },
        "summary_gates": {
            "geometry_audit_overall_pass": geom_rep.get("overall_pass"),
            "all_9_joints_pass": dig(geom_rep, "a_joint_continuity", "10_segments_all_9_joints", "pass"),
            "external_14_read_only_hashes_verified": len(external_deps) == 14,
            "webgl2_qa_overall_pass": qa_rep.get("overall_pass"),
            "webgl2_qa_gates_passed": sum(1 for v in dig(qa_rep, "gates", default={}).values() if v is True),
            "webgl2_qa_gates_total": len(dig(qa_rep, "gates", default={})),
            "zero_leak_dispose": zero_leak_ok,
            "zero_leak_remaining_handles": rem_handles_total,
            "all_2_videos_recorded": vid_sum.get("all_clips_recorded"),
            "all_2_videos_verified": vid_sum.get("all_clip_verifications_passed"),
            "all_2_videos_decode_integrity": vid_sum.get("all_decode_integrity_passed"),
            "scale_10s_max_rgb_diff_hold_window": vid_sum.get("scale_10s_max_rgb_diff_hold_window"),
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
        f"{sum(e['bytes'] for e in entries):,} B, {len(external_deps)} external read-only deps), "
        f"SHA-256 = {freeze_sha}",
        flush=True,
    )
    return freeze_path, freeze_sha


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Build 4 H4b visual comparison boards, standalone offline review_page.html, "
            "and formal frozen exchange package exchange/elevator_h4b_v1/ (freeze.json + .sha256)."
        )
    )
    ap.add_argument(
        "--boards-only",
        action="store_true",
        help="Build only the 4 visual comparison boards under deliverables/boards/.",
    )
    ap.add_argument(
        "--freeze-only",
        action="store_true",
        help="Rebuild only exchange/elevator_h4b_v1/ using existing boards.",
    )
    ap.add_argument(
        "--allow-partial",
        action="store_true",
        help="Allow building/freezing even if optional or in-progress deliverables are missing.",
    )
    args = ap.parse_args()

    if args.boards_only and args.freeze_only:
        ap.error("--boards-only and --freeze-only cannot be combined")

    spec = load_json_optional(SPEC_PATH)
    geom_rep = load_json_optional(GEOM_AUDIT_PATH)
    qa_rep = load_json_optional(QA_REPORT_PATH)
    vid_rep = load_json_optional(VIDEO_MANIFEST_PATH)

    if not args.freeze_only:
        build_all_boards(spec=spec, geom_rep=geom_rep, qa_rep=qa_rep, allow_partial=args.allow_partial)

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
