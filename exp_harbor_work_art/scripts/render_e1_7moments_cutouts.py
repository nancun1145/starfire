#!/usr/bin/env python3
"""
exp_harbor_work_art / scripts / render_e1_7moments_cutouts.py
Runs inside Blender 4.0.2 (fully parameterized, read-only on exp_harbor_e1/):
  blender --background --python exp_harbor_work_art/scripts/render_e1_7moments_cutouts.py -- \
      --plate exp_harbor_work_art/attempts/audit/cand_v1_1344x756.png \
      --out-subdir preflight/e1_7moments_cand_v1

Renders TRUE 3D E1 dynamic RGBA cutouts (worker + wooden crate + 9m hero ship,
depth-occluded by the 7 static E0 meshes via Cycles is_holdout=True!) AND
pure dynamic cast-shadow masks (strictly excluding static shadows so static shadows
are NEVER double-darkened!) at the 7 mandatory timestamps:
  0.00s (f=0), 3.80s (f=91), 5.00s (f=120), 5.25s (f=126),
  5.67s (f=136), 6.50s (f=156), 8.50s (f=204).
Also saves raw RGBA cutouts & shadow masks so any updated plate can be re-composited
in < 1 second without re-rendering Blender!
"""
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SCRIPT_PATH = Path(__file__).resolve()
EXP_DIR = SCRIPT_PATH.parent.parent
REPO_ROOT = EXP_DIR.parent

W, H = 1344, 756
STATIC_MESH_NAMES = {
    "E0_Shore_Quay",
    "E0_Water_Plane",
    "E0_Jetty_Deck",
    "E0_Jetty_Fascia",
    "E0_Near_Piles",
    "E0_Far_Piles",
    "E0_Occluder_Props",
}

KEY_MOMENTS = [
    {"sec_req": 0.00, "frame": 0,   "sec_exact": 0.000, "label": "0.00s (f=0) 持箱入场 / 船驶近"},
    {"sec_req": 3.80, "frame": 91,  "sec_exact": 3.792, "label": "3.80s (f=91) 船靠泊停稳 / 工人抵近"},
    {"sec_req": 5.00, "frame": 120, "sec_exact": 5.000, "label": "5.00s (f=120) 泊位发力离手瞬间"},
    {"sec_req": 5.25, "frame": 126, "sec_exact": 5.250, "label": "5.25s (f=126) 木箱越舷抛物飞行"},
    {"sec_req": 5.67, "frame": 136, "sec_exact": 5.667, "label": "5.67s (f=136) 木箱落定 T7 横凳"},
    {"sec_req": 6.50, "frame": 156, "sec_exact": 6.500, "label": "6.50s (f=156) 转身完毕空返 / 留箱可见"},
    {"sec_req": 8.50, "frame": 204, "sec_exact": 8.500, "label": "8.50s (f=204) 空手返程中段 / 留箱稳固"},
]

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(size):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1-dir", type=Path, default=REPO_ROOT / "exp_harbor_e1")
    ap.add_argument("--plate", type=Path, default=EXP_DIR / "attempts/audit/cand_v1_1344x756.png")
    ap.add_argument("--cutout-dir", type=Path, default=EXP_DIR / "preflight/e1_dynamic_cutouts")
    ap.add_argument("--out-dir", type=Path, default=EXP_DIR / "preflight/e1_7moments_cand_v1")
    ap.add_argument("--board-out", type=Path, default=EXP_DIR / "shots/cand_v1_e1_7moments_check.png")
    ap.add_argument("--skip-render-if-cached", action="store_true")
    return ap.parse_args(argv)


def dump_exr_float32(exr_path: Path):
    img = bpy.data.images.load(str(exr_path), check_existing=False)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, :].copy()
    bpy.data.images.remove(img)
    return arr


def composite_plate_with_dynamic(plate_rgb_u8, dyn_rgba_u8, dyn_shadow_mask_f32):
    """
    Composite pure dynamic cast shadow (gentle warm-cool multiply ~0.58 in pure shadow)
    followed by straight-alpha over of the 3D dynamic worker+crate+ship cutout (already holdout-occluded!).
    """
    bg = plate_rgb_u8.astype(np.float32)
    # Apply pure dynamic cast shadow ONLY where dynamic object casts a NEW shadow (not on static shadow)
    sh = np.clip(dyn_shadow_mask_f32, 0.0, 1.0)[..., None]
    # Cool-tinted shadow multiplier matching Style E ambient sky ratio (R*0.54, G*0.59, B*0.65)
    sh_mult = 1.0 - sh * np.array([0.46, 0.41, 0.35], dtype=np.float32)
    bg_sh = bg * sh_mult

    # Blender PNG RGBA is straight (unpremultiplied) alpha
    fg_rgb = dyn_rgba_u8[..., :3].astype(np.float32)
    alpha = dyn_rgba_u8[..., 3:4].astype(np.float32) / 255.0
    comp = fg_rgb * alpha + bg_sh * (1.0 - alpha)
    return np.clip(np.rint(comp), 0, 255).astype(np.uint8)


def main():
    args = parse_args()
    e1_dir = args.e1_dir.resolve()
    cutout_dir = args.cutout_dir.resolve()
    out_dir = args.out_dir.resolve()
    cutout_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    args.board_out.resolve().parent.mkdir(parents=True, exist_ok=True)

    cam_e0 = json.loads((e1_dir / "data/camera.json").read_text())
    surfaces = json.loads((e1_dir / "data/surfaces.json").read_text())
    motion = json.loads((e1_dir / "data/motion.json").read_text())

    t0 = time.time()
    need_render = not (
        args.skip_render_if_cached
        and all((cutout_dir / f"dyn_rgba_f{m['frame']:03d}.png").exists() for m in KEY_MOMENTS)
        and all((cutout_dir / f"dyn_shadow_f{m['frame']:03d}.png").exists() for m in KEY_MOMENTS)
    )

    render_secs = 0.0
    if need_render:
        # Dynamically import E1's exact motion planner & rig builder with parameterized E0_BLEND path!
        spec = importlib.util.spec_from_file_location("e1_rebake_mod", str(e1_dir / "scripts/build_e1_worker_rebake.py"))
        e1_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(e1_mod)
        e1_mod.E0_BLEND = e1_dir / "data/e0_scene.blend"
        e1_mod.CAMERA_JSON = e1_dir / "data/camera.json"
        e1_mod.SURFACES_JSON = e1_dir / "data/surfaces.json"

        scene, rig, ship_obj, bilge_obj, bench_obj, crate_obj, _ = e1_mod.load_e0_scene_with_e1_worker()
        scene.camera = bpy.data.objects["Cam_E0_Work"]
        planner = e1_mod.build_e1_motion_planner(surfaces)
        z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])

        static_objs = [bpy.data.objects[n] for n in STATIC_MESH_NAMES if n in bpy.data.objects]
        dyn_objs = [ship_obj, bilge_obj, crate_obj] + list(rig["meshes"])
        bench_obj.hide_render = True
        sun_obj = bpy.data.objects["E0_KeySun"]

        # Precompute pure static DiffDir (1-spp hard sun + 100% Lambertian white material override
        # so glossy water produces ZERO speckle and exact crisp ship/worker shadows!)
        tmp_exr = cutout_dir / "_tmp_exr"
        tmp_exr.mkdir(exist_ok=True)
        mat_shd = bpy.data.materials.new("__LambertDynShadowOverride")
        mat_shd.use_nodes = True
        mat_shd.node_tree.nodes.clear()
        n_diff = mat_shd.node_tree.nodes.new("ShaderNodeBsdfDiffuse")
        n_diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        n_diff.inputs["Roughness"].default_value = 0.0
        n_out = mat_shd.node_tree.nodes.new("ShaderNodeOutputMaterial")
        mat_shd.node_tree.links.new(n_diff.outputs["BSDF"], n_out.inputs["Surface"])

        e1_mod.configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw")
        scene.view_layers[0].samples = 0
        scene.view_layers[0].use_pass_diffuse_direct = True
        scene.view_layers[0].material_override = mat_shd
        scene.render.film_transparent = False
        old_ang = sun_obj.data.angle
        sun_obj.data.angle = 0.0
        for o in static_objs:
            o.is_holdout = False
        for o in dyn_objs:
            o.hide_render = True

        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        fo = nt.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(tmp_exr)
        fo.format.file_format = "OPEN_EXR"
        fo.format.color_depth = "32"
        fo.file_slots[0].path = "dd_"
        nt.links.new(rl.outputs["DiffDir"], fo.inputs[0])
        scene.frame_set(1)
        bpy.ops.render.render(write_still=False)
        static_dd_lum = dump_exr_float32(tmp_exr / "dd_0001.exr")[..., :3].mean(axis=-1)
        static_lit_mask = static_dd_lum > 0.05

        for o in dyn_objs:
            o.hide_render = False

        # Render each of the 7 key moments!
        for m in KEY_MOMENTS:
            f_idx = m["frame"]
            t_sec = f_idx / 24.0
            st = planner["eval_state"](t_sec)
            e1_mod.apply_scene_state(st, rig, ship_obj, crate_obj, z_deck)

            # Pass 1: Dynamic-only cast shadow on static surfaces (hide dynamics from camera, keep shadow casting!)
            sun_obj.data.angle = 0.0
            e1_mod.configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw")
            scene.view_layers[0].samples = 0
            scene.view_layers[0].material_override = mat_shd
            scene.render.film_transparent = False
            scene.use_nodes = True
            for o in static_objs:
                o.is_holdout = False
            for o in dyn_objs:
                o.visible_camera = False
                o.visible_shadow = True
            bpy.ops.render.render(write_still=False)
            dyn_dd_lum = dump_exr_float32(tmp_exr / "dd_0001.exr")[..., :3].mean(axis=-1)
            new_dyn_shadow = static_lit_mask & (dyn_dd_lum < 0.05)
            Image.fromarray((new_dyn_shadow.astype(np.uint8) * 255), mode="L").save(
                cutout_dir / f"dyn_shadow_f{f_idx:03d}.png"
            )

            # Pass 2: Crisp 8-spp Dynamic RGBA Cutout with static meshes as TRUE 3D Holdouts!
            # Only re-render RGBA cutout if missing (reuses already rendered RGBA if only updating shadows!)
            rgba_path = cutout_dir / f"dyn_rgba_f{f_idx:03d}.png"
            if not (args.skip_render_if_cached and rgba_path.exists()):
                sun_obj.data.angle = old_ang
                scene.view_layers[0].material_override = None
                e1_mod.configure_cycles(scene, samples=8, box_filter=False, view_transform="Standard")
                scene.view_layers[0].samples = 0
                scene.use_nodes = False
                scene.render.film_transparent = True
                scene.render.image_settings.file_format = "PNG"
                scene.render.image_settings.color_mode = "RGBA"
                scene.render.image_settings.color_depth = "8"
                for o in static_objs:
                    o.is_holdout = True
                for o in dyn_objs:
                    o.visible_camera = True
                    o.visible_shadow = True
                scene.render.filepath = str(rgba_path)
                bpy.ops.render.render(write_still=True)

            # Reset holdout for next frame
            for o in static_objs:
                o.is_holdout = False

        scene.view_layers[0].material_override = None
        bpy.data.materials.remove(mat_shd)
        for f in tmp_exr.glob("*"):
            f.unlink()
        tmp_exr.rmdir()
        render_secs = round(time.time() - t0, 3)

    # Composite all 7 key moments onto target plate & build visual review board!
    plate_im = Image.open(args.plate.resolve()).convert("RGB")
    plate_u8 = np.array(plate_im, dtype=np.uint8)
    f_t = load_font(22); f_s = load_font(13); f_m = load_font(12)

    comp_imgs = []
    for m in KEY_MOMENTS:
        f_idx = m["frame"]
        dyn_rgba = np.array(Image.open(cutout_dir / f"dyn_rgba_f{f_idx:03d}.png").convert("RGBA"), dtype=np.uint8)
        sh_raw = np.array(Image.open(cutout_dir / f"dyn_shadow_f{f_idx:03d}.png").convert("L"), dtype=np.float32) / 255.0
        # Slight 3x3 box soften on 1-spp shadow mask for painterly oil softness
        sh_soft = (
            sh_raw
            + np.roll(sh_raw, 1, 0) + np.roll(sh_raw, -1, 0)
            + np.roll(sh_raw, 1, 1) + np.roll(sh_raw, -1, 1)
        ) / 5.0
        comp_u8 = composite_plate_with_dynamic(plate_u8, dyn_rgba, sh_soft)
        comp_im = Image.fromarray(comp_u8, mode="RGB")
        comp_im.save(out_dir / f"e1_overlay_f{f_idx:03d}.png", optimize=True)
        comp_imgs.append((m, comp_im))

    # Build 2x4 visual board: 7 moments + Tile 8 = Empty Plate (all overlays OFF) with 2x zoom insets!
    tw, th = 420, 236; pad = 14; hdr = 62; cap = 36
    board = Image.new("RGB", (pad * 5 + tw * 4, hdr + (th + cap) * 2 + pad * 2), (14, 18, 16))
    bd = ImageDraw.Draw(board)
    bd.text((pad, 10), "E1 真实 3D 动态层（真 3D Holdout 近桩遮挡 + 独立动态投影）× Style E 油画底图 7 关键时刻合图检验", fill=(238, 198, 122), font=f_t)
    bd.text((pad, 38), "覆盖 0 / 3.8 / 5 / 5.25 / 5.67 / 6.5 / 8.5 s（取整帧 f0,91,120,126,136,156,204）+ 右下第 8 格关闭全部辅助层查空底", fill=(175, 192, 182), font=f_s)

    all_tiles = [(m["label"], im, m["frame"]) for m, im in comp_imgs] + [("关掉全部动态/辅助层：纯空油画底图核验", plate_im, None)]
    for idx, (lbl, im, f_idx) in enumerate(all_tiles):
        r, c = divmod(idx, 4)
        ox = pad + c * (tw + pad)
        oy = hdr + r * (th + cap + pad)
        tile = im.resize((tw, th), Image.Resampling.LANCZOS)
        # Add 2x zoomed inset on active region for f=120, 126, 136, 156, 204
        if f_idx in (120, 126, 136, 156, 204):
            ins = im.crop((545, 315, 725, 435)).resize((180, 120), Image.Resampling.NEAREST)
            tile.paste(ins, (6, 6))
            td = ImageDraw.Draw(tile)
            td.rectangle([6, 6, 185, 125], outline=(245, 205, 110), width=2)
        board.paste(tile, (ox, oy))
        bd.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=(52, 68, 60))
        bd.rectangle([ox, oy + th, ox + tw - 1, oy + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        bd.text((ox + 7, oy + th + 9), lbl, fill=(238, 230, 212), font=f_m)

    board.save(args.board_out.resolve(), optimize=True)
    print(json.dumps({"status": "OK", "blenderRenderSecs": render_secs, "frames": [m["frame"] for m in KEY_MOMENTS], "board": str(args.board_out)}, indent=2))


if __name__ == "__main__":
    main()
