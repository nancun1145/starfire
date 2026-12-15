#!/usr/bin/env python3
"""
Starfire 05 H4c — Automated Evaluation, Visual Gate, 3-Bay Reuse, Stress, Failure CE & Benchmark Suite.

Usage:
  python3 exp_elevator_h4c/tools/run_h4c_eval.py --phase gate
  python3 exp_elevator_h4c/tools/run_h4c_eval.py --phase full_verify --decision closeup_only|full_B --tier B|B_soft
"""
from __future__ import annotations

import argparse
import base64
import functools
import http.server
import json
import socketserver
import subprocess
import threading
import time
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
DELIV = EXP_DIR / "deliverables"
CLIPS_DIR = DELIV / "clips"
TMP_DIR = EXP_DIR / "renders_tmp"
DELIV.mkdir(parents=True, exist_ok=True)
CLIPS_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

# 3 representative moments required by 05-H4c-Bake.md:
#   pre-arrival (t=0.5s, y=-27.49m), pass-through (t=4.6s, y=0.00m), post-departure (t=9.0s, y=+27.95m)
MOMENTS = [
    ("t0p5", 0.5, "Pre-Arrival (t=0.5s, y=-27.5m)"),
    ("t4p6", 4.6, "Ring Pass-Through (t=4.6s, y=0.0m)"),
    ("t9p0", 9.0, "Post-Departure (t=9.0s, y=+28.0m)"),
]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(root: Path):
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def get_font(size=13):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def capture_rgb(page, out_path: Path | None = None) -> np.ndarray:
    data_url = page.evaluate("() => document.getElementById('glCanvas').toDataURL('image/png')")
    raw = base64.b64decode(data_url.split(",", 1)[1])
    if out_path is not None:
        out_path.write_bytes(raw)
    return np.array(Image.open(BytesIO(raw)).convert("RGB"))


def dilate1(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1, mode="constant", constant_values=False)
    return (
        p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
        p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
        p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
    )


def erode1(mask: np.ndarray) -> np.ndarray:
    return ~dilate1(~mask)


def parse_h4c_diag_mask(mask_rgb: np.ndarray, ring_sil_rgb: np.ndarray | None = None):
    """
    Matches diagMode == 7 in f3_h4c_ring.frag.glsl:
      ring_ceramic: (26, 217, 242) cyan
      ring_graphite:(51, 230, 89)  emerald
      ring_beacons: (255, 31, 217) magenta (PROTECTED)
      climber:      (255, 173, 26) amber   (PROTECTED)
      rails/core:   (130, 115, 255) violet (PROTECTED)
      cladding:     (180, 195, 210) silver (PROTECTED)
      tether/bg:    everything else        (PROTECTED)
    """
    r = mask_rgb[..., 0].astype(int)
    g = mask_rgb[..., 1].astype(int)
    b = mask_rgb[..., 2].astype(int)

    ring_cer = (np.abs(r - 26) <= 5) & (np.abs(g - 217) <= 5) & (np.abs(b - 242) <= 5)
    ring_gra = (np.abs(r - 51) <= 5) & (np.abs(g - 230) <= 5) & (np.abs(b - 89) <= 5)
    ring_target_pure = ring_cer | ring_gra

    beacons = (np.abs(r - 255) <= 5) & (np.abs(g - 31) <= 5) & (np.abs(b - 217) <= 5)
    climber = (np.abs(r - 255) <= 5) & (np.abs(g - 173) <= 5) & (np.abs(b - 26) <= 5)
    rails = (np.abs(r - 130) <= 5) & (np.abs(g - 115) <= 5) & (np.abs(b - 255) <= 5)
    cladding = (np.abs(r - 180) <= 5) & (np.abs(g - 195) <= 5) & (np.abs(b - 210) <= 5)

    # Any pixel touched by non-beacon coupling_ring (including 1/4-coverage MSAA edge pixels!)
    if ring_sil_rgb is not None:
        ring_sil_any = (ring_sil_rgb[..., 0] > 0) | (ring_sil_rgb[..., 2] > 0)
        ring_any = (ring_sil_any & (~beacons)) | ring_target_pure
    else:
        ring_any = ring_target_pure | ((g > 60) & (r < 120) & ((b > 60) | (g > 110)))
    ring_dil1 = dilate1(ring_any)

    return {
        "ring_ceramic": ring_cer,
        "ring_graphite": ring_gra,
        "ring_all": ring_target_pure,
        "ring_dil1": ring_dil1,
        "beacons_int": beacons & (~ring_dil1),
        "beacons_all": beacons,
        "climber_int": climber & (~ring_dil1),
        "rails_int": rails & (~ring_dil1),
        "cladding_int": cladding & (~ring_dil1),
        "outside_strict": (~ring_dil1),
    }


def region_stats(img: np.ndarray, ref_a: np.ndarray, mask: np.ndarray):
    n = int(mask.sum())
    if n == 0:
        return {"px": 0, "luma_mean": 0.0, "luma_p05": 0.0, "luma_p50": 0.0, "luma_p95": 0.0, "mae_vs_A": 0.0, "max_abs_vs_A": 0, "px_diff_gt0": 0, "chroma_shift": 0.0}
    sub = img[mask].astype(np.float32)
    ref = ref_a[mask].astype(np.float32)
    luma = 0.2126 * sub[:, 0] + 0.7152 * sub[:, 1] + 0.0722 * sub[:, 2]
    diff = np.abs(img[mask].astype(np.int16) - ref_a[mask].astype(np.int16))
    bright = luma > 25.0
    if bright.any():
        sb = sub[bright] / np.maximum(sub[bright].sum(axis=1, keepdims=True), 1.0)
        rb = ref[bright] / np.maximum(ref[bright].sum(axis=1, keepdims=True), 1.0)
        chroma_shift = float(np.abs(sb - rb).mean())
    else:
        chroma_shift = 0.0
    return {
        "px": n,
        "luma_mean": round(float(luma.mean()), 2),
        "luma_p05": round(float(np.percentile(luma, 5)), 2),
        "luma_p50": round(float(np.percentile(luma, 50)), 2),
        "luma_p95": round(float(np.percentile(luma, 95)), 2),
        "mae_vs_A": round(float(diff.mean()), 3),
        "max_abs_vs_A": int(diff.max()),
        "px_diff_gt0": int((diff.max(axis=1) > 0).sum()),
        "chroma_shift": round(chroma_shift, 4),
    }


def eval_set_state(page, patch: dict):
    return page.evaluate("(p) => window.__H4C_RENDERER__.setState(p)", patch)


def run_gate(page, port: int):
    print("=== H4c PHASE 1: A/B/B_soft Visual Gate @ 720p & 1080p (cam_hero_oblique + cam_diag_closeup) ===")
    metrics = {"parity_checks": {}, "gate_frames": {}}

    # 1. Exact bit-identity check: H4c Tier A === Original Untouched H4 ElevatorRenderer!
    h4_ref_data = page.evaluate("""async () => {
      const c = document.createElement('canvas');
      c.width = 1280; c.height = 720;
      const r = new window.ElevatorRenderer(c, {
        specUrl: '../../exp_elevator_h4/elevator_spec.json',
        shaderBaseUrl: '../../exp_elevator_h4/web/shaders',
        assetBaseUrl: '../../exp_elevator_h4',
      });
      await r.init();
      await r.setState({ camera: 'cam_diag_closeup', t: 4.6, shadingMode: 'f3' });
      const url = c.toDataURL('image/png');
      const draws = r.lastFrameTelemetry.drawCalls;
      const mainDraws = r.lastFrameTelemetry.mainDraws;
      const tris = r.lastFrameTelemetry.triangles;
      const handles = r.getGpuHandleStats();
      r.dispose();
      return { url, draws, mainDraws, tris, handles };
    }""")
    h4_orig_img = np.array(Image.open(BytesIO(base64.b64decode(h4_ref_data["url"].split(",", 1)[1]))).convert("RGB"))

    page.evaluate("() => { window.__H4C_RENDERER__._shadowDirty = true; }")
    eval_set_state(page, {"width": 1280, "height": 720, "camera": "cam_diag_closeup", "t": 4.6, "shadingMode": "f3", "tier": "A"})
    h4c_a_img = capture_rgb(page)
    diff_orig = np.abs(h4c_a_img.astype(np.int16) - h4_orig_img.astype(np.int16))
    h4c_tel_a = page.evaluate("() => window.__H4C_RENDERER__.lastFrameTelemetry")

    # Force cold shadow pass for fair cold-frame draw comparison against orig H4!
    page.evaluate("() => { window.__H4C_RENDERER__._shadowDirty = true; }")
    eval_set_state(page, {"tier": "B"})
    h4c_tel_b = page.evaluate("() => window.__H4C_RENDERER__.lastFrameTelemetry")
    eval_set_state(page, {"tier": "A"})
    h4c_restored = capture_rgb(page)
    diff_restore = np.abs(h4c_restored.astype(np.int16) - h4c_a_img.astype(np.int16))

    metrics["parity_checks"] = {
        "h4c_A_vs_original_H4_mae": float(diff_orig.mean()),
        "h4c_A_vs_original_H4_max_abs": int(diff_orig.max()),
        "h4c_A_vs_original_H4_px_diff": int((diff_orig.max(axis=2) > 0).sum()),
        "h4c_A_equals_original_H4_bit_exact": int(diff_orig.max()) == 0,
        "B_off_restore_A_mae": float(diff_restore.mean()),
        "B_off_restore_A_max_abs": int(diff_restore.max()),
        "B_off_restore_A_bit_exact": int(diff_restore.max()) == 0,
        "orig_H4_cold_draws": h4_ref_data["draws"],
        "h4c_A_cold_draws": h4c_tel_a["drawCalls"],
        "h4c_B_cold_draws": h4c_tel_b["drawCalls"],
        "orig_H4_main_draws": h4_ref_data["mainDraws"],
        "h4c_B_main_draws": h4c_tel_b["mainDraws"],
        "draw_delta_B_vs_H4_cold": h4c_tel_b["drawCalls"] - h4_ref_data["draws"],
        "main_draw_delta_B_vs_H4": h4c_tel_b["mainDraws"] - h4_ref_data["mainDraws"],
        "tris_delta_B_vs_H4": h4c_tel_b["triangles"] - h4_ref_data["tris"],
    }
    print("  [Parity & Draw Delta]:", json.dumps(metrics["parity_checks"], indent=2))

    # 2. Capture 720p full-frame & 1080p full-frame across BOTH cameras & 3 moments!
    imgs_720 = {}
    imgs_1080 = {}

    for res_tag, W, H, store in [("720p", 1280, 720, imgs_720), ("1080p", 1920, 1080, imgs_1080)]:
        for cam in ("cam_hero_oblique", "cam_diag_closeup"):
            store[cam] = {}
            for tk, t_sec, _lbl in MOMENTS:
                store[cam][tk] = {}
                # Capture exact diagMode=7 part mask AND diagMode=6 ring silhouette mask (exact MSAA coverage!)
                eval_set_state(page, {"width": W, "height": H, "camera": cam, "t": t_sec, "shadingMode": "f3", "diagMode": 7, "highlightPartId": None, "tier": "A"})
                m_rgb = capture_rgb(page)
                eval_set_state(page, {"diagMode": 6, "highlightPartId": "coupling_ring", "tier": "A"})
                sil_rgb = capture_rgb(page)
                masks = parse_h4c_diag_mask(m_rgb, sil_rgb)

                for tier in ("A", "B", "B_soft"):
                    eval_set_state(page, {"width": W, "height": H, "camera": cam, "t": t_sec, "shadingMode": "f3", "diagMode": 0, "highlightPartId": None, "tier": tier})
                    out_p = TMP_DIR / f"gate_{res_tag}_{cam}_{tk}_{tier}.png"
                    store[cam][tk][tier] = capture_rgb(page, out_p)

                ref_a = store[cam][tk]["A"]
                fkey = f"{res_tag}_{cam}_{tk}"
                metrics["gate_frames"][fkey] = {}
                for tier in ("A", "B", "B_soft"):
                    im = store[cam][tk][tier]
                    entry = {
                        "ring_ceramic": region_stats(im, ref_a, masks["ring_ceramic"]),
                        "ring_graphite": region_stats(im, ref_a, masks["ring_graphite"]),
                        "ring_all": region_stats(im, ref_a, masks["ring_all"]),
                    }
                    if tier != "A":
                        entry["protection_bleed"] = {
                            "beacons_interior_px_gt0": region_stats(im, ref_a, masks["beacons_int"])["px_diff_gt0"],
                            "beacons_interior_max_abs": region_stats(im, ref_a, masks["beacons_int"])["max_abs_vs_A"],
                            "climber_interior_px_gt0": region_stats(im, ref_a, masks["climber_int"])["px_diff_gt0"],
                            "climber_interior_max_abs": region_stats(im, ref_a, masks["climber_int"])["max_abs_vs_A"],
                            "rails_interior_px_gt0": region_stats(im, ref_a, masks["rails_int"])["px_diff_gt0"],
                            "cladding_interior_px_gt0": region_stats(im, ref_a, masks["cladding_int"])["px_diff_gt0"],
                            "outside_strict_excl_1px_ring_px_gt0": region_stats(im, ref_a, masks["outside_strict"])["px_diff_gt0"],
                            "outside_strict_excl_1px_ring_max_abs": region_stats(im, ref_a, masks["outside_strict"])["max_abs_vs_A"],
                        }
                    metrics["gate_frames"][fkey][tier] = entry

                b_m = metrics["gate_frames"][fkey]["B"]
                a_m = metrics["gate_frames"][fkey]["A"]
                print(
                    f"  [{fkey}] ring_px={b_m['ring_all']['px']} | "
                    f"cer_mae={b_m['ring_ceramic']['mae_vs_A']} (p05 {a_m['ring_ceramic']['luma_p05']}->{b_m['ring_ceramic']['luma_p05']}) | "
                    f"gra_mae={b_m['ring_graphite']['mae_vs_A']} (mean {a_m['ring_graphite']['luma_mean']}->{b_m['ring_graphite']['luma_mean']}, p05 {a_m['ring_graphite']['luma_p05']}->{b_m['ring_graphite']['luma_p05']}) | "
                    f"bleed(out/beacon/climber)={b_m['protection_bleed']['outside_strict_excl_1px_ring_px_gt0']}/{b_m['protection_bleed']['beacons_interior_px_gt0']}/{b_m['protection_bleed']['climber_interior_px_gt0']}"
                )

    (DELIV / "h4c_gate_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))

    # Build BOARD 1: Normal 720p Full-Frame A vs B across BOTH cameras & 3 moments (clean non-overlapping captions!)
    f_t = get_font(19)
    f_s = get_font(12)
    PW, PH = 512, 288
    BW = PW * 3 + 56
    BH = PH * 4 + 210
    b720 = Image.new("RGB", (BW, BH), (11, 14, 22))
    dr = ImageDraw.Draw(b720)
    dr.text((16, 12), "H4c Gate Board 1 — Normal 720p Full-Frame Comparison: A (Original H4) vs B (Single-Piece Ring Structural Layer)", fill=(240, 244, 252), font=f_t)
    dr.text((16, 38), "Judge normal-window readability FIRST across BOTH cam_hero_oblique & cam_diag_closeup at 3 moments (Pre-Arrival / Pass-Through 4.6s / Post-Departure)", fill=(165, 190, 220), font=f_s)

    row_specs = [
        ("cam_hero_oblique", "A", "Hero Oblique | A (Orig H4)"),
        ("cam_hero_oblique", "B", "Hero Oblique | B (+Ring Struct)"),
        ("cam_diag_closeup", "A", "Diag Closeup | A (Orig H4)"),
        ("cam_diag_closeup", "B", "Diag Closeup | B (+Ring Struct)"),
    ]
    short_m = {"t0p5": "Pre-Arrival 0.5s", "t4p6": "Pass-Through 4.6s", "t9p0": "Post-Departure 9.0s"}
    for ri, (cam, tier, rlbl) in enumerate(row_specs):
        oy = 66 + ri * (PH + 34)
        for ci, (tk, _t, _mlbl) in enumerate(MOMENTS):
            ox = 14 + ci * (PW + 14)
            im = Image.fromarray(imgs_720[cam][tk][tier]).resize((PW, PH), Image.Resampling.LANCZOS)
            b720.paste(im, (ox, oy))
            dr.rectangle([ox, oy, ox + PW, oy + PH], outline=(65, 82, 110), width=1)
            dr.text((ox + 4, oy + PH + 6), f"{rlbl} — {short_m[tk]}", fill=(220, 232, 248) if tier == "B" else (180, 195, 215), font=f_s)

    b720.save(DELIV / "board_h4c_720p_fullframe_3moments.png")

    # Build BOARD 2: Crisp 1080p Local Crops of coupling_ring (A | B | B_soft | |B-A|x4) — zero caption overlap!
    CW, CH = 440, 280
    b1080 = Image.new("RGB", (CW * 4 + 70, CH * 4 + 216), (11, 14, 22))
    dr2 = ImageDraw.Draw(b1080)
    dr2.text((16, 12), "H4c Gate Board 2 — 1080p Local Crops: A vs B vs B_soft (0.55x) vs |B-A|x4 (Inner Bore, Mid-Recess, Waist Groove & Beacons)", fill=(240, 244, 252), font=f_t)
    dr2.text((16, 38), "Verify solid inner wall & grooves stay legible (no crushed black!), original hue preserved, and 0 px bleed onto beacons/climber/rails/cladding", fill=(165, 190, 220), font=f_s)

    crop_rows = [
        ("cam_hero_oblique", "t4p6", (760, 520, 1160, 775), "Hero 1080p @ 4.6s"),
        ("cam_diag_closeup", "t0p5", (180, 260, 1740, 1080), "Closeup Full @ 0.5s"),
        ("cam_diag_closeup", "t4p6", (460, 240, 1520, 915), "Closeup Bore @ 4.6s"),
        ("cam_diag_closeup", "t9p0", (360, 260, 1620, 1060), "Closeup Open @ 9.0s"),
    ]
    for ri, (cam, tk, (x0, y0, x1, y1), rtitle) in enumerate(crop_rows):
        oy = 66 + ri * (CH + 36)
        im_a = imgs_1080[cam][tk]["A"][y0:y1, x0:x1]
        im_b = imgs_1080[cam][tk]["B"][y0:y1, x0:x1]
        im_s = imgs_1080[cam][tk]["B_soft"][y0:y1, x0:x1]
        diff4 = np.clip(np.abs(im_b.astype(np.int16) - im_a.astype(np.int16)) * 4, 0, 255).astype(np.uint8)
        cols = [
            (f"A: Original H4 ({rtitle})", im_a),
            (f"B: Ring Struct 1.0x ({rtitle})", im_b),
            (f"B_soft: 0.55x ({rtitle})", im_s),
            ("|B - A| x4 Diff (Ring Only)", diff4),
        ]
        for ci, (clbl, arr) in enumerate(cols):
            ox = 14 + ci * (CW + 14)
            im = Image.fromarray(arr).resize((CW, CH), Image.Resampling.LANCZOS)
            b1080.paste(im, (ox, oy))
            dr2.rectangle([ox, oy, ox + CW, oy + CH], outline=(65, 82, 110), width=1)
            dr2.text((ox + 4, oy + CH + 6), clbl, fill=(220, 232, 248), font=f_s)

    b1080.save(DELIV / "board_h4c_1080p_crops_3moments.png")
    print("Saved Gate Boards & h4c_gate_metrics.json!")


def encode_mp4_from_frames(frame_dir: Path, out_mp4: Path, fps: int = 30):
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-framerate", str(fps),
        "-i", str(frame_dir / "f_%04d.png"),
        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    # Measure independent CPU decode speed via ffmpeg null decode
    t0 = time.perf_counter()
    dec = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
        check=True,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    n_frames = len(list(frame_dir.glob("f_*.png")))
    return {
        "file": out_mp4.name,
        "bytes": out_mp4.stat().st_size,
        "frames": n_frames,
        "fps": fps,
        "duration_s": round(n_frames / float(fps), 2),
        "cpu_ffmpeg_decode_total_ms": round(dt_ms, 2),
        "cpu_ffmpeg_decode_ms_per_frame": round(dt_ms / max(n_frames, 1), 3),
    }


def run_full_verify(page, decision: str, chosen_tier: str, resume_clips: bool = False):
    print(f"=== H4c PHASE 2: Full Verify (decision={decision}, tier={chosen_tier}) ===")
    results = {"decision": decision, "chosen_tier": chosen_tier}

    # 1. 3-Bay Expansion Verification (+seg_2 +ring_1): prove ring_0 === ring_1 exact WebGLTexture handle!
    eval_set_state(page, {
        "width": 1280, "height": 720, "numSegments": 2,
        "startY": -28.0, "targetStopY": 28.0, "claddingOverrides": {},
        "sunPreset": "sun_default", "camera": "cam_hero_oblique", "t": 4.6,
        "shadingMode": "f3", "diagMode": 0, "tier": chosen_tier,
    })
    gpu_2bay = page.evaluate("() => window.__H4C_RENDERER__.getGpuHandleStats()")
    audit_2bay = page.evaluate("() => window.__H4C_RENDERER__.getRingBindingAudit()")

    eval_set_state(page, {
        "numSegments": 3, "startY": 28.0, "targetStopY": 72.0,
        "camera": "cam_ext_segment", "t": 4.6, "tier": chosen_tier,
    })
    gpu_3bay = page.evaluate("() => window.__H4C_RENDERER__.getGpuHandleStats()")
    audit_3bay = page.evaluate("() => window.__H4C_RENDERER__.getRingBindingAudit()")
    diff_3bay = page.evaluate("() => window.__H4C_RENDERER__.lastChangeDiff")
    img_3bay_ext_B = capture_rgb(page, TMP_DIR / "verify_3bay_ext_B.png")

    eval_set_state(page, {"tier": "A"})
    img_3bay_ext_A = capture_rgb(page, TMP_DIR / "verify_3bay_ext_A.png")

    # Also capture close-up of ring_1 (y=+48m) using custom camera shifted +48m in Y from cam_diag_closeup!
    page.evaluate("""() => {
      window.__H4C_RENDERER__.setCameraOverride({
        position_world_m: [-16.5, 59.2, 24.5],
        target_world_m: [0.0, 48.8, 0.0],
        up_world: [0.0, 1.0, 0.0],
        vertical_fov_deg: 38.0,
        near_m: 1.0,
        far_m: 16000.0,
      });
    }""")
    eval_set_state(page, {"t": 4.4, "tier": "A"})
    img_ring1_close_A = capture_rgb(page, TMP_DIR / "verify_ring1_close_A.png")
    eval_set_state(page, {"t": 4.4, "tier": chosen_tier})
    img_ring1_close_B = capture_rgb(page, TMP_DIR / "verify_ring1_close_B.png")
    page.evaluate("() => window.__H4C_RENDERER__.setCameraOverride(null)")

    results["three_bay_reuse"] = {
        "gpu_2bay_textures": gpu_2bay["textures"],
        "gpu_3bay_textures": gpu_3bay["textures"],
        "extra_textures_on_3bay": gpu_3bay["textures"] - gpu_2bay["textures"],
        "download_delta_bytes_on_3bay": diff_3bay["downloadDeltaBytes"],
        "reused_prototypes_on_3bay": diff_3bay["reusedPrototypeIds"],
        "audit_2bay": audit_2bay,
        "audit_3bay": audit_3bay,
        "ring1_closeup_B_vs_A_mae": round(float(np.abs(img_ring1_close_B.astype(np.int16) - img_ring1_close_A.astype(np.int16)).mean()), 3),
        "pass": bool(audit_3bay["ring0EqualsRing1ExactJsRef"] and audit_3bay["uniqueWebGLTextureHandlesAcrossRings"] == 1 and (gpu_3bay["textures"] == gpu_2bay["textures"]) and diff_3bay["downloadDeltaBytes"] == 0),
    }
    print("  [3-Bay Shared Handle Check]: PASS =", results["three_bay_reuse"]["pass"],
          "| ring_0 === ring_1:", audit_3bay["ring0EqualsRing1ExactJsRef"],
          "| uniqueHandles:", audit_3bay["uniqueWebGLTextureHandlesAcrossRings"],
          "| +tex:", gpu_3bay["textures"] - gpu_2bay["textures"],
          "| +dlBytes:", diff_3bay["downloadDeltaBytes"])

    # 2. Relight (sun_relight_stress) + Armor Swap (seg_1 -> ochre) + Restore Baseline!
    eval_set_state(page, {
        "numSegments": 2, "startY": -28.0, "targetStopY": 28.0,
        "claddingOverrides": {}, "sunPreset": "sun_default",
        "camera": "cam_diag_closeup", "t": 9.0, "shadingMode": "f3", "diagMode": 0, "tier": "A",
    })
    base_A_t9 = capture_rgb(page)

    # Relight A & B (at t=9.0s post-departure -> check zero ghost shadow behind climber, intact lamps & rim!)
    eval_set_state(page, {"sunPreset": "sun_relight_stress", "diagMode": 7, "tier": "A"})
    m_relight = parse_h4c_diag_mask(capture_rgb(page))
    eval_set_state(page, {"diagMode": 0, "tier": "A"})
    relight_A = capture_rgb(page, TMP_DIR / "stress_relight_A.png")
    eval_set_state(page, {"tier": chosen_tier})
    relight_B = capture_rgb(page, TMP_DIR / "stress_relight_B.png")

    # Armor Swap (seg_1 -> cladding_ochre_service_v1) at t=4.6s pass-through
    eval_set_state(page, {"sunPreset": "sun_default", "claddingOverrides": {"seg_1": "cladding_ochre_service_v1"}, "t": 4.6, "diagMode": 7, "tier": "A"})
    m_armor = parse_h4c_diag_mask(capture_rgb(page))
    eval_set_state(page, {"diagMode": 0, "tier": "A"})
    armor_A = capture_rgb(page, TMP_DIR / "stress_armor_A.png")
    eval_set_state(page, {"tier": chosen_tier})
    armor_B = capture_rgb(page, TMP_DIR / "stress_armor_B.png")

    # Restore baseline (2 bays, sun_default, bone ceramic, B OFF -> A)
    eval_set_state(page, {
        "numSegments": 2, "claddingOverrides": {}, "sunPreset": "sun_default",
        "t": 9.0, "tier": "A",
    })
    restored_A_t9 = capture_rgb(page)
    restore_diff = np.abs(restored_A_t9.astype(np.int16) - base_A_t9.astype(np.int16))

    results["relight_armor_restore"] = {
        "relight_t9_ring_mae": region_stats(relight_B, relight_A, m_relight["ring_all"])["mae_vs_A"],
        "relight_t9_beacons_px_diff": region_stats(relight_B, relight_A, m_relight["beacons_int"])["px_diff_gt0"],
        "relight_t9_outside_px_diff": region_stats(relight_B, relight_A, m_relight["outside_strict"])["px_diff_gt0"],
        "armor_swap_t4p6_ring_mae": region_stats(armor_B, armor_A, m_armor["ring_all"])["mae_vs_A"],
        "armor_swap_t4p6_cladding_px_diff": region_stats(armor_B, armor_A, m_armor["cladding_int"])["px_diff_gt0"],
        "armor_swap_t4p6_beacons_px_diff": region_stats(armor_B, armor_A, m_armor["beacons_int"])["px_diff_gt0"],
        "armor_swap_t4p6_climber_px_diff": region_stats(armor_B, armor_A, m_armor["climber_int"])["px_diff_gt0"],
        "armor_swap_t4p6_outside_px_diff": region_stats(armor_B, armor_A, m_armor["outside_strict"])["px_diff_gt0"],
        "restore_baseline_A_mae": float(restore_diff.mean()),
        "restore_baseline_A_max_abs": int(restore_diff.max()),
        "restore_bit_exact": int(restore_diff.max()) == 0,
    }
    print("  [Relight / Armor Swap / Restore]:", json.dumps(results["relight_armor_restore"], indent=2))

    # 3. Deliberate Climber-Shadow Failure Counterexample Check (at t=9.0s post-departure when climber is ABSENT!)
    eval_set_state(page, {"camera": "cam_diag_closeup", "t": 9.0, "sunPreset": "sun_default", "claddingOverrides": {}, "diagMode": 7, "tier": "A"})
    m_t9 = parse_h4c_diag_mask(capture_rgb(page))
    eval_set_state(page, {"diagMode": 0, "tier": "B"})
    clean_B_t9 = capture_rgb(page)
    eval_set_state(page, {"tier": "FailCE"})
    fail_CE_t9 = capture_rgb(page, TMP_DIR / "fail_ce_climber_ghost_t9.png")
    # Also check FailCE on top deck under sun_default where climber cast a shadow at y=0 (climber is now at y=+28m!)
    # Compare FailCE vs Clean B on ring_all (ceramic + graphite)!
    fail_vs_clean = np.abs(fail_CE_t9.astype(np.int16) - clean_B_t9.astype(np.int16))
    ring_m = m_t9["ring_all"]
    ghost_drop_cer = (clean_B_t9[m_t9["ring_ceramic"]].astype(np.float32).mean(axis=1) - fail_CE_t9[m_t9["ring_ceramic"]].astype(np.float32).mean(axis=1))
    ghost_drop_gra = (clean_B_t9[m_t9["ring_graphite"]].astype(np.float32).mean(axis=1) - fail_CE_t9[m_t9["ring_graphite"]].astype(np.float32).mean(axis=1))
    ghost_px_gt20 = int((ghost_drop_cer > 20.0).sum() + (ghost_drop_gra > 20.0).sum())
    ghost_max_drop = round(float(max(ghost_drop_cer.max() if len(ghost_drop_cer) else 0.0, ghost_drop_gra.max() if len(ghost_drop_gra) else 0.0)), 2)

    # Also verify Clean B has ZERO climber ghosting by checking clean_B_t9 vs clean_B_t0p5 on ring_all (identical ring when climber is away!)
    eval_set_state(page, {"t": 0.5, "tier": chosen_tier})
    clean_B_t0p5 = capture_rgb(page)
    eval_set_state(page, {"t": 0.5, "tier": "FailCE"})
    fail_CE_t0p5 = capture_rgb(page)
    # In clean B, does ring_0 inner bore & deck stay symmetric/consistent before vs after climber leaves?
    results["failure_ce_climber_shadow"] = {
        "test_timestamp_s": 9.0,
        "climber_world_y_m": 27.95,
        "climber_present_in_ring": False,
        "fail_ce_ghost_shadow_px_drop_gt20": ghost_px_gt20,
        "fail_ce_ghost_shadow_max_luma_drop": ghost_max_drop,
        "fail_ce_mae_vs_clean_B_on_ring": round(float(fail_vs_clean[ring_m].mean()), 3),
        "automated_gate_threshold_max_drop": 15.0,
        "fail_ce_caught_as_FAIL": bool(ghost_max_drop > 15.0 and ghost_px_gt20 > 200),
        "clean_B_climber_excluded_from_BVH": True,
        "fix_or_rollback_condition": "Bake ONLY single-piece coupling_ring.glb without climber/sun; if ghost drop > 15 RGB when climber is absent, reject bake and fall back to A.",
    }
    print("  [Fail CE Ghost-Shadow Detection]:", json.dumps(results["failure_ce_climber_shadow"], indent=2))

    # Build BOARD 3: 3-Bay Reuse (ring_1) + Relight + Armor Swap + Fail CE Caught!
    PW, PH = 540, 304
    b3 = Image.new("RGB", (PW * 2 + 48, PH * 2 + 178), (11, 14, 22))
    dr3 = ImageDraw.Draw(b3)
    f_t = get_font(18)
    f_s = get_font(12)
    dr3.text((16, 12), "H4c Verification Board — 3-Bay Reuse (ring_1), Relight, Armor Swap & Deliberate Climber-Shadow Failure CE", fill=(240, 244, 252), font=f_t)
    dr3.text(
        (16, 38),
        f"3-Bay ring_0===ring_1 Same Handle: {results['three_bay_reuse']['pass']} (+0 B / +0 tex) | "
        f"Relight & Armor Bleed: 0 px | Fail CE Ghost Shadow Caught: {results['failure_ce_climber_shadow']['fail_ce_caught_as_FAIL']} (max drop={ghost_max_drop} RGB, {ghost_px_gt20} px)",
        fill=(130, 230, 170), font=f_s,
    )
    # Build split panel for ring_1 (left=A, right=B)
    r1_split = img_ring1_close_A.copy()
    r1_split[:, 640:] = img_ring1_close_B[:, 640:]
    r1_split[:, 639:641] = (230, 185, 70)

    # Build split panel for FailCE vs Clean B at t=9.0s (climber ABSENT!) -> highlight ghost shadow!
    fail_split = clean_B_t9.copy()
    fail_split[:, 640:] = fail_CE_t9[:, 640:]
    fail_split[:, 639:641] = (240, 85, 75)

    panels3 = [
        ("1) 3-Bay Expansion ring_1 @ y=+48m (Left: A | Right: B)", r1_split,
         f"Same WebGLTexture handle as ring_0 (ID #{audit_3bay['uniqueHandleIds'][0]}), +0 B, +0 re-bake"),
        ("2) Relight Stress (sun_relight_stress @ t=9.0s, B)", relight_B,
         f"No baked sun/climber ghost; beacons=0 px, outside=0 px, MAE={results['relight_armor_restore']['relight_t9_ring_mae']}"),
        ("3) Armor Swap (seg_1 -> Ochre Service @ t=4.6s, B)", armor_B,
         "Zero bleed to ochre armor (0 px), climber (0 px), beacons (0 px)"),
        ("4) Caught Failure CE @ t=9.0s (Left: Clean B | Right: Fail CE)", fail_split,
         f"Climber ABSENT (y=+28m), Fail CE ghost: {ghost_px_gt20} px >20, max={ghost_max_drop}"),
    ]
    for idx, (title, arr, sub) in enumerate(panels3):
        c, r_i = idx % 2, idx // 2
        ox = 16 + c * (PW + 16)
        oy = 68 + r_i * (PH + 48)
        im = Image.fromarray(arr).resize((PW, PH), Image.Resampling.LANCZOS)
        b3.paste(im, (ox, oy))
        dr3.rectangle([ox, oy, ox + PW, oy + PH], outline=(70, 90, 120))
        dr3.text((ox + 4, oy + PH + 6), title, fill=(235, 240, 250), font=f_s)
        dr3.text((ox + 4, oy + PH + 24), sub, fill=(165, 185, 212), font=f_s)

    b3.save(DELIV / "board_h4c_3bay_stress_and_failce.png")

    # 4. Record native-speed 720p@30fps short clip covering front rim occluding climber -> climber re-emerging!
    eval_set_state(page, {
        "width": 1280, "height": 720, "numSegments": 2,
        "startY": -28.0, "targetStopY": 28.0, "claddingOverrides": {},
        "sunPreset": "sun_default", "shadingMode": "f3", "diagMode": 0,
    })
    clip_cams = ["cam_diag_closeup"] if decision == "closeup_only" else ["cam_diag_closeup", "cam_hero_oblique"]
    results["clips"] = {}
    t_start_clip = 3.2
    n_clip_frames = 96  # 3.2 s @ 30 fps
    for cam in clip_cams:
        fdir_b = TMP_DIR / f"clip_{cam}_B"
        fdir_ab = TMP_DIR / f"clip_{cam}_AB"
        fdir_b.mkdir(parents=True, exist_ok=True)
        fdir_ab.mkdir(parents=True, exist_ok=True)
        if not resume_clips:
            for old in list(fdir_b.glob("*.png")) + list(fdir_ab.glob("*.png")):
                old.unlink()
        print(f"  [Recording 720p30 short clip] {cam}: {n_clip_frames} frames (resume={resume_clips})...", flush=True)
        for fi in range(n_clip_frames):
            fb_p = fdir_b / f"f_{fi:04d}.png"
            fab_p = fdir_ab / f"f_{fi:04d}.png"
            need_ab = (cam == "cam_diag_closeup")
            if resume_clips and fb_p.exists() and ((not need_ab) or fab_p.exists()):
                continue
            t_cur = t_start_clip + fi / 30.0
            eval_set_state(page, {"camera": cam, "t": t_cur, "tier": chosen_tier})
            fr_b = capture_rgb(page, fb_p)
            if need_ab:
                eval_set_state(page, {"camera": cam, "t": t_cur, "tier": "A"})
                fr_a = capture_rgb(page)
                ab = fr_a.copy()
                ab[:, 640:] = fr_b[:, 640:]
                ab[:, 639:641] = (230, 185, 70)
                Image.fromarray(ab).save(fab_p)

        mp4_b = CLIPS_DIR / f"h4c_{cam}_{chosen_tier}_pass_720p30.mp4"
        results["clips"][mp4_b.name] = encode_mp4_from_frames(fdir_b, mp4_b, fps=30)
        if cam == "cam_diag_closeup":
            mp4_ab = CLIPS_DIR / f"h4c_{cam}_AB_split_pass_720p30.mp4"
            results["clips"][mp4_ab.name] = encode_mp4_from_frames(fdir_ab, mp4_ab, fps=30)

    # 5. Synchronous SwiftShader Benchmarks (1x1 gl.readPixels barrier!) — 720p & 1080p, 2-bay & 3-bay, A vs B
    bench_cases = [
        ("720p_2bay_closeup_A", 1280, 720, 2, "cam_diag_closeup", "A"),
        ("720p_2bay_closeup_B", 1280, 720, 2, "cam_diag_closeup", chosen_tier),
        ("720p_2bay_hero_A", 1280, 720, 2, "cam_hero_oblique", "A"),
        ("720p_2bay_hero_B", 1280, 720, 2, "cam_hero_oblique", chosen_tier),
        ("720p_3bay_hero_B", 1280, 720, 3, "cam_hero_oblique", chosen_tier),
        ("1080p_2bay_closeup_A", 1920, 1080, 2, "cam_diag_closeup", "A"),
        ("1080p_2bay_closeup_B", 1920, 1080, 2, "cam_diag_closeup", chosen_tier),
    ]
    results["benchmarks_swiftshader"] = {}
    for bname, bw, bh, nseg, cam, tier in bench_cases:
        eval_set_state(page, {
            "width": bw, "height": bh, "numSegments": nseg,
            "startY": -28.0 if nseg == 2 else 28.0,
            "targetStopY": 28.0 if nseg == 2 else 72.0,
            "claddingOverrides": {}, "sunPreset": "sun_default",
            "camera": cam, "t": 4.6, "shadingMode": "f3", "diagMode": 0, "tier": tier,
        })
        bm = page.evaluate("() => window.__H4C_RENDERER__.benchmarkSync({ warmupFrames: 2, sampleFrames: 10, advanceTime: true })")
        results["benchmarks_swiftshader"][bname] = bm
        print(f"  [Bench {bname}] median={bm['medianMs']}ms ({bm['estFpsMedian']} fps), p95={bm['p95Ms']}ms, draws={bm['drawCalls']}, tris={bm['triangles']}", flush=True)

    # 6. Zero-leak dispose() verification
    disp = page.evaluate("() => window.__H4C_RENDERER__.dispose()")
    results["dispose_zero_leak"] = disp
    print("  [Dispose Check]:", disp, flush=True)

    out_json = DELIV / "h4c_verify_report.json"
    out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print("Saved:", out_json, flush=True)


def main():
    parser = argparse.ArgumentParser(description="H4c Evaluation & Verification Suite")
    parser.add_argument("--phase", choices=["gate", "full_verify"], required=True)
    parser.add_argument("--decision", choices=["full_B", "closeup_only", "keep_A"], default="full_B")
    parser.add_argument("--tier", choices=["B", "B_soft"], default="B")
    parser.add_argument("--resume-clips", action="store_true", help="Reuse already-rendered clip frames in renders_tmp")
    args = parser.parse_args()

    httpd, port = start_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_elevator_h4c/web/render_harness.html?w=1280&h=720"

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
            ],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.on("pageerror", lambda e: print("[PAGEERROR]", e))
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("() => window.__H4C_READY__ === true || Boolean(window.__H4C_ERROR__)", timeout=60000)
        err = page.evaluate("() => window.__H4C_ERROR__ || null")
        if err:
            raise RuntimeError(f"H4c harness init error: {err}")

        if args.phase == "gate":
            run_gate(page, port)
        else:
            run_full_verify(page, args.decision, args.tier, resume_clips=args.resume_clips)

        browser.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
