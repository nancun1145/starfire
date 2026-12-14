#!/usr/bin/env python3
"""
Starfire Experiment E3 — Step 4 (E3b Step 2 Single-Sun Single-Receiver Differential R0 / R1):
Runs inside Blender 4.0.2 to render exact 32-bit float Linear Rec.709 receiver-surface radiance:
  - R0: Static scene ONLY (shore, fixed piles, fascia, jetty planks, static self-occlusion; NO dynamic caster).
  - R1 (all 240 frames f0..239): Identical receiver material, Cam_E0_Work, single sun E0_KeySun,
    world ambient, samples, exposure, and fixed Sobol seed (202603), with the pre-declared
    dynamic caster group (Worker_E2 + held Crate_01 on f0..119; Worker_E2 only on f120..239)
    set to `visible_camera=False, visible_shadow=True` (invisible to camera, casts shadow only!).
  - Ship is strictly excluded from dynamic deck casting (`hide_render=True` in R0 & R1).
  - Also renders R0_repeat (same seed -> exact 0.000000 zero-caster proof) and R0_stochastic
    (seed=202604 -> stochastic empty-run noise audit).
  - Saves lossless 32-bit float OpenEXR files for R0 + 8 representative keyframes into
    `layers/differential_exr/`, plus full 240-frame float32 ROI array into scratch cache
    `data/differential_tmp/` for Step 5 linear compositing & per-frame QA.

Zero hardcoded machine paths — fully parameterized CLI.
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np

IMG_W = 1344
IMG_H = 756
TOTAL_FRAMES = 240
REPRESENTATIVE_EXR_FRAMES = [0, 30, 107, 120, 136, 156, 204, 239]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    repo_root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(description="Render linear float32 R0 and 240-frame R1 deck receiver radiance.")
    p.add_argument("--e2-dir", type=Path, required=True)
    p.add_argument("--plate-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--mode", choices=["all", "keyframes"], default="all")
    return p.parse_args(argv)


def load_png_top_down(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size[0], img.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return np.clip(np.rint(buf.reshape((h, w, 4))[::-1, :, :] * 255.0), 0, 255).astype(np.uint8)


def load_exr_top_down(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size[0], img.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return np.ascontiguousarray(buf.reshape((h, w, 4))[::-1, :, :3], dtype=np.float32)


def configure_cycles_linear_exr(scene, roi_xywh, samples, seed):
    x0, y0, rw, rh = roi_xywh
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.seed = seed
    scene.cycles.use_animated_seed = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.sample_clamp_direct = 0.0
    scene.cycles.sample_clamp_indirect = 0.0
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5

    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.25) / IMG_W
    scene.render.border_max_x = (x0 + rw + 0.25) / IMG_W
    scene.render.border_min_y = (IMG_H - (y0 + rh) + 0.25) / IMG_H
    scene.render.border_max_y = (IMG_H - y0 + 0.25) / IMG_H

    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "32"
    scene.render.image_settings.exr_codec = "ZIP"


def main():
    t0 = time.time()
    args = parse_args()
    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    out_dir = args.out_dir.resolve()
    exr_dir = out_dir / "layers" / "differential_exr"
    tmp_cache = out_dir / "data" / "differential_tmp"
    exr_dir.mkdir(parents=True, exist_ok=True)
    tmp_cache.mkdir(parents=True, exist_ok=True)

    # 1. Compute tight ROI around visible wooden plank receiver M (receiver_deck.png)
    m_rgba = load_png_top_down(plate_dir / "receiver_deck.png")
    M_full = (m_rgba[:, :, 0] > 127).astype(np.uint8)
    shutil.copy2(plate_dir / "receiver_deck.png", exr_dir / "M_receiver_deck.png")
    ys, xs = np.where(M_full > 0)
    pad = 8
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(IMG_W, int(xs.max()) + 1 + pad)
    y1 = min(IMG_H, int(ys.max()) + 1 + pad)
    roi = [x0, y0, x1 - x0, y1 - y0]
    rw, rh = roi[2], roi[3]
    M_roi = M_full[y0:y1, x0:x1] > 0

    # 2. Load locked E2 240-frame scene (exact static planks + piles + fascia + shore + E0_KeySun + Cam_E0_Work + Worker_E2 + Crate_01)
    bpy.ops.wm.open_mainfile(filepath=str(e2_dir / "scene" / "scene_e2.blend"))
    scene = bpy.context.scene
    scene.camera = bpy.data.objects["Cam_E0_Work"]

    static_names = {"E0_Shore_Quay", "E0_Water_Plane", "E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles", "E0_Occluder_Props"}
    worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E2_Worker_")]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    ship_objs = [bpy.data.objects["E0_Hero_Ship"], bpy.data.objects["E0_Ship_Bilge_Floor"], bpy.data.objects["E0_Ship_Bench_Zone"]]

    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        if o.name in static_names:
            o.hide_render = False
            o.visible_camera = True
            o.visible_shadow = True
            o.visible_diffuse = True
        else:
            o.hide_render = True

    def configure_caster(worker_on: bool, held_crate_on: bool):
        for o in worker_objs:
            if worker_on:
                o.hide_render = False
                o.visible_camera = False
                o.visible_shadow = True
                o.visible_diffuse = True
                o.visible_glossy = False
            else:
                o.hide_render = True
        if held_crate_on:
            crate_obj.hide_render = False
            crate_obj.visible_camera = False
            crate_obj.visible_shadow = True
            crate_obj.visible_diffuse = True
            crate_obj.visible_glossy = False
        else:
            crate_obj.hide_render = True

    tmp_dir = Path(tempfile.mkdtemp(prefix="e3_diff_exr_"))
    try:
        # Render R0 (no dynamic caster, fixed seed=202603)
        scene.frame_set(0)
        configure_caster(False, False)
        configure_cycles_linear_exr(scene, roi, samples=args.samples, seed=202603)
        r0_exr = exr_dir / "R0_static_deck_roi_f32.exr"
        scene.render.filepath = str(r0_exr)
        bpy.ops.render.render(write_still=True)
        R0 = load_exr_top_down(r0_exr)
        assert R0.shape == (rh, rw, 3)

        # Zero-caster deterministic repeat check (exact same seed -> MUST be 0.000000!)
        r0_rep_path = tmp_dir / "R0_rep.exr"
        scene.render.filepath = str(r0_rep_path)
        bpy.ops.render.render(write_still=True)
        R0_rep = load_exr_top_down(r0_rep_path)
        det_zero = float(np.max(np.abs(R0_rep - R0)))

        # Stochastic different-seed check (seed=202604)
        configure_cycles_linear_exr(scene, roi, samples=args.samples, seed=202604)
        r0_st_path = tmp_dir / "R0_stoch.exr"
        scene.render.filepath = str(r0_st_path)
        bpy.ops.render.render(write_still=True)
        R0_st = load_exr_top_down(r0_st_path)
        st_diff = np.abs(R0_st - R0)[M_roi]
        stoch_rms = float(np.sqrt(np.mean(st_diff ** 2)))
        stoch_p99 = float(np.percentile(st_diff, 99))

        # Restore fixed seed=202603 for ALL R1 frames!
        configure_cycles_linear_exr(scene, roi, samples=args.samples, seed=202603)

        frames_to_render = REPRESENTATIVE_EXR_FRAMES if args.mode == "keyframes" else list(range(TOTAL_FRAMES))
        R1_all = np.zeros((len(frames_to_render), rh, rw, 3), dtype=np.float32)
        t_r1_0 = time.time()

        for i, f in enumerate(frames_to_render):
            scene.frame_set(f)
            # Pre-declared dynamic caster contract (aligned identically with T3!):
            # Worker always casts on deck; held crate casts ONLY during held phase f0..119!
            configure_caster(worker_on=True, held_crate_on=(f <= 119))
            out_p = (exr_dir / f"R1_f{f:03d}_deck_roi_f32.exr") if f in REPRESENTATIVE_EXR_FRAMES else (tmp_dir / f"R1_f{f:03d}.exr")
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            R1_all[i] = load_exr_top_down(out_p)
            if (i + 1) % 40 == 0 or (i + 1) == len(frames_to_render):
                print(f"[STEP 4 R1] rendered {i + 1}/{len(frames_to_render)} frames ({time.time() - t_r1_0:.1f}s)", flush=True)

        np.save(tmp_cache / "R0_roi_f32.npy", R0)
        np.save(tmp_cache / "R1_roi_f32.npy", R1_all)
        meta = {
            "schema": "starfire.e3_step4_differential_r0_r1_meta.v1",
            "mode": args.mode,
            "samples": args.samples,
            "fixedSeed": 202603,
            "deckRoiTopLeftXYWH": roi,
            "deckMaskPixels": int(M_full.sum()),
            "framesRendered": frames_to_render,
            "representativeLosslessExrFrames": REPRESENTATIVE_EXR_FRAMES,
            "casterContract": {
                "singleReceiver": "E0_Jetty_Deck visible mask receiver_deck.png (24,001 px, already clipped by static near piles & fascia)",
                "singleSun": "E0_KeySun (receiver->sun [+0.55127, -0.52120, +0.65150], angular diameter 1.0 deg)",
                "dynamicCasters": "Worker_E2 (f0..239) + held Crate_01 (f0..119 only); ship and released crate excluded from deck caster group",
                "cameraVisibilityOfDynamicCasters": False,
                "staticOcclusionInBothR0AndR1": True,
            },
            "zeroCasterDeterministicMaxDiff": det_zero,
            "zeroCasterStochasticNoise": {"rmsLinear": round(stoch_rms, 6), "p99Linear": round(stoch_p99, 6)},
            "renderElapsedSec": round(time.time() - t0, 2),
        }
        (out_dir / "qa" / "step4_differential_r0_r1_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f"[DONE] step4_render_differential_r0_r1.py finished in {meta['renderElapsedSec']}s (detZero={det_zero}, stochRMS={stoch_rms:.6f})", flush=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
