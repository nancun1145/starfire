#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step4_render_m1_dynamic_and_water.py
Runs inside Blender 4.0.2 headless:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m1/scripts/step4_render_m1_dynamic_and_water.py -- \
    --blend /home/antigravity/starfire_harbor_m1/exp_harbor_m1/scene/scene_m1_shared_proxy.blend \
    --e2-dir /home/antigravity/starfire_ref_e2/exp_harbor_e2 \
    --e3-dir /home/antigravity/starfire_harbor_e5/exp_harbor_e3 \
    --e4-dir /home/antigravity/starfire_ref_e4/exp_harbor_e4 \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Renders ALL dynamic layers strictly from Cam_M1_Lookback & Cam_M1_Mirror (ZERO reuse of old-camera 2D layers):
  1. Ship F1 painterly RGBA (4 spp Blackman-Harris) + 0-AA RG16+ID (35 unique poses: f0, f30, f60..f92)
  2. Crate painterly RGBA + 0-AA RG16+ID (79 unique poses: f0, f30, f60..f136)
  3. Worker E5 modular (f1_painterly verbatim) RGBA + 0-AA RG16+ID (109 frames: f0, f30, f60..f164, f204, f239)
  4. New-camera E4 planar mirror reflection (Cam_M1_Mirror across Z=0.000m, <0.01px waterline seam asserted),
     mirror height, 3-radius hull waterline contact AO, and soft hull sunvis (35 unique ship poses)
  5. New-camera T3 differential deck shadows R0 & R1 on E0_Jetty_Deck inside deck_roi (109 frames)
"""
import argparse
import json
import math
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import mathutils
import numpy as np
from mathutils import Vector
from PIL import Image

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
TARGET_FRAMES = [0, 30] + list(range(60, 165)) + [204, 239]  # 109 frames: full loading short segment + 10s keyframes!


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--blend", type=Path, required=True)
    p.add_argument("--e2-dir", type=Path, required=True)
    p.add_argument("--e3-dir", type=Path, required=True)
    p.add_argument("--e4-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--samples", type=int, default=4)
    return p.parse_args(argv)


def set_roi_border(scene, roi_xywh, flip_y=False):
    x0, y0, rw, rh = roi_xywh
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.25) / IMG_W
    scene.render.border_max_x = (x0 + rw + 0.25) / IMG_W
    if not flip_y:
        scene.render.border_min_y = (IMG_H - (y0 + rh) + 0.25) / IMG_H
        scene.render.border_max_y = (IMG_H - y0 + 0.25) / IMG_H
    else:
        scene.render.border_min_y = (y0 + 0.25) / IMG_H
        scene.render.border_max_y = (y0 + rh + 0.25) / IMG_H


def read_exr_r(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    arr = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    w, h = im.size[0], im.size[1]
    bpy.data.images.remove(im)
    return arr.reshape((h, w, 4))[::-1, :, 0].copy()


def project_world_pt(cam_json, pt3):
    lx, ly, lz = cam_json["cam_loc"]
    rx, ry, rz = cam_json["basis_world"]["right"]
    ux, uy, uz = cam_json["basis_world"]["up"]
    fx, fy, fz = cam_json["basis_world"]["forward"]
    vx, vy, vz = pt3[0] - lx, pt3[1] - ly, pt3[2] - lz
    zc = vx * fx + vy * fy + vz * fz
    if zc <= 0.5:
        return None
    fl = cam_json["focal_px"]
    cx, cy = cam_json["principal_point_px"]
    u = cx + fl * (vx * rx + vy * ry + vz * rz) / zc
    v = cy - fl * (vx * ux + vy * uy + vz * uz) / zc
    return (u, v)


def compute_projected_roi(scene, cam_json, objs, frames, pad_px=24, mirror_z=False, expand_xy_m=0.0):
    us, vs = [], []
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        for o in objs:
            for corner in o.bound_box:
                p = o.matrix_world @ Vector(corner)
                pts = [p]
                if expand_xy_m > 0.0:
                    for dx in (-expand_xy_m, expand_xy_m):
                        for dy in (-expand_xy_m, expand_xy_m):
                            pts.append(Vector((p.x + dx, p.y + dy, 0.0)))
                if mirror_z:
                    pts.append(Vector((p.x, p.y, -max(0.0, p.z))))
                for q in pts:
                    uv = project_world_pt(cam_json, q)
                    if uv is not None:
                        us.append(uv[0])
                        vs.append(uv[1])
    x0 = max(0, int(math.floor(min(us) - pad_px)) // 2 * 2)
    y0 = max(0, int(math.floor(min(vs) - pad_px)) // 2 * 2)
    x1 = min(IMG_W, int(math.ceil(max(us) + pad_px + 1)) // 2 * 2)
    y1 = min(IMG_H, int(math.ceil(max(vs) + pad_px + 1)) // 2 * 2)
    return [x0, y0, max(2, x1 - x0), max(2, y1 - y0)]


def encode_rg16_id(z_m: np.ndarray, oid: np.ndarray, roi_xywh) -> np.ndarray:
    rw, rh = roi_xywh[2], roi_xywh[3]
    z_m = z_m[:rh, :rw]
    oid = oid[:rh, :rw]
    valid = (oid > 0) & (z_m > 0.1) & (z_m < 196.0)
    u16 = np.where(valid, np.clip(np.rint(z_m / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
    out = np.zeros((rh, rw, 4), dtype=np.uint8)
    out[..., 0] = (u16 >> 8).astype(np.uint8)
    out[..., 1] = (u16 & 0xFF).astype(np.uint8)
    out[..., 2] = np.where(valid, np.clip(oid, 0, 255), 0).astype(np.uint8)
    out[..., 3] = np.where(valid, 255, 0).astype(np.uint8)
    return out


def crop_exact_png(path: Path, rw: int, rh: int):
    im = Image.open(path)
    if im.size != (rw, rh):
        im = im.crop((0, 0, rw, rh))
        im.save(path, compress_level=4)


def flip_and_crop_png(path: Path, rw: int, rh: int):
    im = Image.open(path).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    if im.size != (rw, rh):
        im = im.crop((0, 0, rw, rh))
    im.save(path, compress_level=4)


def main():
    t_start = time.time()
    args = parse_args()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    e4_dir = args.e4_dir.resolve()
    out_dir = args.out_dir.resolve()

    # Read-only imports of exact E3 F1 painterly builders & E4 planar mirror/water shader builders!
    sys.path.insert(0, str(e3_dir / "scripts"))
    sys.path.insert(0, str(e4_dir / "scripts"))
    from step3_render_f1_f3_and_worker import build_painterly_solid_material, build_ship_material
    from step1_render_water_passes import (
        build_height_emission_material,
        build_water_contact_ao_material,
        build_water_sunvis_material,
        create_mirror_camera,
    )

    cam_json = json.loads((out_dir / "data/camera_m1_lookback.json").read_text(encoding="utf-8"))
    brush_png = e3_dir / "data/f3_brush_512_seed1337.png"

    dyn_dir = out_dir / "layers/m1_dynamic"
    raw_water_dir = out_dir / "layers/m1_raw_water"
    raw_deck_dir = out_dir / "layers/m1_raw_deck"
    for d in (
        dyn_dir / "ship_rgba",
        dyn_dir / "ship_rg16",
        dyn_dir / "crate_rgba",
        dyn_dir / "crate_rg16",
        dyn_dir / "worker_rgba",
        dyn_dir / "worker_rg16",
        raw_water_dir / "ship_mirror_rgba",
        raw_water_dir / "ship_mirror_height",
        raw_water_dir / "ship_water_contact_ao",
        raw_water_dir / "ship_water_sunvis",
        raw_deck_dir / "R1",
    ):
        d.mkdir(parents=True, exist_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="m1_step4_"))
    try:
        # 1. Extract real glTF ship textures from E2 hero_ship_lod.glb
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(e2_dir / "scene/hero_ship_lod.glb"))
        tex_paths = {}
        for im in bpy.data.images:
            if im.name in ("lod_baseColor", "lod_metallicRoughness", "lod_normal"):
                p = tmp_dir / f"{im.name}.png"
                im.filepath_raw = str(p)
                im.file_format = "PNG"
                im.save()
                tex_paths[im.name] = p
        assert len(tex_paths) == 3

        # 2. Open unified M1 shared proxy scene
        bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
        scene = bpy.context.scene
        cam_m1 = bpy.data.objects["Cam_M1_Lookback"]
        sun_obj = bpy.data.objects["E0_KeySun"]

        # Create analytical planar mirror camera Cam_M1_Mirror (asserts <0.01px waterline seam error!)
        cam_mirror = create_mirror_camera(cam_json, cam_m1)
        cam_mirror.name = "Cam_M1_Mirror"

        base_img = bpy.data.images.load(str(tex_paths["lod_baseColor"]), check_existing=False)
        mr_img = bpy.data.images.load(str(tex_paths["lod_metallicRoughness"]), check_existing=False)
        norm_img = bpy.data.images.load(str(tex_paths["lod_normal"]), check_existing=False)
        brush_img = bpy.data.images.load(str(brush_png), check_existing=False)

        # Classify objects
        ship_obj = bpy.data.objects["E0_Hero_Ship"]
        bilge_obj = bpy.data.objects["E0_Ship_Bilge_Floor"]
        ship_objs = [ship_obj, bilge_obj]
        crate_obj = bpy.data.objects["E0_Wooden_Crate"]
        crate_objs = [crate_obj]
        worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"))]
        deck_obj = bpy.data.objects["E0_Jetty_Deck"]
        water_obj = bpy.data.objects["M1_Water_Plane"]
        static_occluders = [
            o for o in bpy.data.objects
            if o.type == "MESH" and o not in set(ship_objs + crate_objs + worker_objs + [water_obj])
        ]
        all_meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        assert len(worker_objs) >= 6, f"Expected E5 modular worker meshes, got {len(worker_objs)}"

        # Apply exact E3 F1 painterly shaders to Ship, Bilge, Crate (keep E5 worker f1_painterly shaders verbatim!)
        mat_ship_f1 = bpy.data.materials.new("M1_Ship_F1_Painterly")
        build_ship_material(mat_ship_f1, base_img, mr_img, norm_img, brush_img, enable_f3=False)
        ship_obj.data.materials.clear()
        ship_obj.data.materials.append(mat_ship_f1)

        mat_bilge = bpy.data.materials.new("M1_Ship_Bilge_Painterly")
        build_painterly_solid_material(mat_bilge, (0.12, 0.08, 0.045), rough=0.92)
        bilge_obj.data.materials.clear()
        bilge_obj.data.materials.append(mat_bilge)

        mat_crate = bpy.data.materials.new("M1_Crate_Painterly")
        build_painterly_solid_material(mat_crate, (0.44, 0.28, 0.14), rough=0.88, add_wood_grain=True, exposure=0.90)
        crate_obj.data.materials.clear()
        crate_obj.data.materials.append(mat_crate)

        # Deduplicated pose sets across our 109 target frames
        ship_unique_frames = sorted(set(min(f, 92) for f in TARGET_FRAMES))    # 35 poses: [0, 30, 60..92]
        crate_unique_frames = sorted(set(min(f, 136) for f in TARGET_FRAMES))  # 79 poses: [0, 30, 60..136]
        worker_frames = list(TARGET_FRAMES)                                    # 109 frames

        # Compute exact tight projected ROIs dynamically from Cam_M1_Lookback (zero hardcoded coords!)
        ship_roi = compute_projected_roi(scene, cam_json, ship_objs, [0, 30, 60, 75, 92], pad_px=24)
        crate_roi = compute_projected_roi(scene, cam_json, crate_objs, [0, 30, 60, 90, 120, 125, 130, 136], pad_px=22)
        worker_roi = compute_projected_roi(scene, cam_json, worker_objs, [0, 30, 60, 90, 120, 145, 164, 204, 239], pad_px=22)
        deck_roi = compute_projected_roi(scene, cam_json, [deck_obj], [0], pad_px=12)
        water_roi = compute_projected_roi(scene, cam_json, ship_objs, [0, 30, 60, 75, 92], pad_px=28, mirror_z=True, expand_xy_m=3.2)

        # Common Cycles base config
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_denoising = False
        scene.render.resolution_x = IMG_W
        scene.render.resolution_y = IMG_H
        scene.render.resolution_percentage = 100
        scene.display_settings.display_device = "sRGB"
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_depth = "8"
        scene.render.image_settings.compression = 40

        def isolate(objs_show):
            sset = set(objs_show)
            for o in all_meshes:
                vis = o in sset
                o.hide_render = not vis
                o.visible_camera = vis
                o.visible_diffuse = vis
                o.visible_shadow = False

        # Helper to render RGBA (4 spp Blackman-Harris) + 0-AA RG16+ID for a dynamic object group
        vl = scene.view_layers[0]
        vl.use_pass_z = True
        vl.use_pass_object_index = True
        exr_tmp = tmp_dir / "exr"
        exr_tmp.mkdir(parents=True, exist_ok=True)

        def setup_rg16_comp():
            scene.use_nodes = True
            nt = scene.node_tree
            nt.nodes.clear()
            rl = nt.nodes.new("CompositorNodeRLayers")
            fo = nt.nodes.new("CompositorNodeOutputFile")
            fo.base_path = str(exr_tmp)
            fo.format.file_format = "OPEN_EXR"
            fo.format.color_depth = "32"
            fo.format.color_mode = "RGB"
            fo.file_slots.clear()
            fo.file_slots.new("z_")
            fo.file_slots.new("id_")
            nt.links.new(rl.outputs["Depth"], fo.inputs[0])
            nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])

        def render_actor_stream(name_tag, objs, frames, roi_xywh, rgba_dir: Path, rg16_dir: Path):
            t0 = time.time()
            scene.camera = cam_m1
            set_roi_border(scene, roi_xywh, flip_y=False)
            isolate(objs)
            rw, rh = roi_xywh[2], roi_xywh[3]

            # Pass A: 4 spp straight RGBA (emission shaders -> 0 diffuse bounces = super fast!)
            scene.use_nodes = False
            scene.render.film_transparent = True
            scene.render.image_settings.color_mode = "RGBA"
            scene.cycles.samples = args.samples
            scene.cycles.max_bounces = 0
            scene.cycles.diffuse_bounces = 0
            scene.cycles.glossy_bounces = 0
            scene.cycles.transparent_max_bounces = 4
            scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
            scene.cycles.filter_width = 1.5
            for f in frames:
                scene.frame_set(f)
                out_p = rgba_dir / f"f{f:03d}.png"
                scene.render.filepath = str(out_p)
                bpy.ops.render.render(write_still=True)
                crop_exact_png(out_p, rw, rh)

            # Pass B: 0-AA Depth + ObjectID -> RG16+ID PNG
            setup_rg16_comp()
            scene.cycles.samples = 1
            scene.cycles.max_bounces = 0
            scene.cycles.pixel_filter_type = "BOX"
            scene.cycles.filter_width = 0.01
            for f in frames:
                scene.frame_set(f)
                bpy.ops.render.render(write_still=False)
                z_arr = read_exr_r(exr_tmp / f"z_{f:04d}.exr")
                id_arr = np.rint(read_exr_r(exr_tmp / f"id_{f:04d}.exr")).astype(np.int32)
                rg16 = encode_rg16_id(z_arr, id_arr, roi_xywh)
                Image.fromarray(rg16, mode="RGBA").save(rg16_dir / f"f{f:03d}.png", compress_level=4)

            return round(time.time() - t0, 2)

        timings = {}
        timings["ship_rgba_and_rg16_s"] = render_actor_stream(
            "ship", ship_objs, ship_unique_frames, ship_roi, dyn_dir / "ship_rgba", dyn_dir / "ship_rg16"
        )
        timings["crate_rgba_and_rg16_s"] = render_actor_stream(
            "crate", crate_objs, crate_unique_frames, crate_roi, dyn_dir / "crate_rgba", dyn_dir / "crate_rg16"
        )
        timings["worker_rgba_and_rg16_s"] = render_actor_stream(
            "worker", worker_objs, worker_frames, worker_roi, dyn_dir / "worker_rgba", dyn_dir / "worker_rg16"
        )

        # =========================================================================
        # PASS 4: NEW-CAMERA E4 WATER PASSES (Cam_M1_Mirror + Waterline Contact AO + SunVis)
        # =========================================================================
        t_w = time.time()
        wrw, wrh = water_roi[2], water_roi[3]

        # 4A: Planar Mirror RGBA from Cam_M1_Mirror (ship F1 shader, Z>=0 clipped, vertically flipped!)
        scene.use_nodes = False
        scene.camera = cam_mirror
        set_roi_border(scene, water_roi, flip_y=True)
        isolate(ship_objs)
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = "RGBA"
        scene.cycles.samples = args.samples
        scene.cycles.max_bounces = 0
        scene.cycles.transparent_max_bounces = 4
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        for f in ship_unique_frames:
            scene.frame_set(f)
            out_p = raw_water_dir / "ship_mirror_rgba" / f"f{f:03d}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            flip_and_crop_png(out_p, wrw, wrh)

        # 4B: Planar Mirror Height (Z in [0, 6.5]m linear)
        mat_height = build_height_emission_material("M1_ShipHeight", max_z_m=6.5)
        ship_obj.data.materials.clear()
        ship_obj.data.materials.append(mat_height)
        bilge_obj.data.materials.clear()
        bilge_obj.data.materials.append(mat_height)
        scene.view_settings.view_transform = "Raw"
        scene.cycles.samples = 2
        for f in ship_unique_frames:
            scene.frame_set(f)
            out_p = raw_water_dir / "ship_mirror_height" / f"f{f:03d}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            flip_and_crop_png(out_p, wrw, wrh)

        # Restore ship materials & prepare Z=0 water contact passes from Cam_M1_Lookback
        ship_obj.data.materials.clear()
        ship_obj.data.materials.append(mat_ship_f1)
        bilge_obj.data.materials.clear()
        bilge_obj.data.materials.append(mat_bilge)

        # 4C: 3-radius hull waterline contact AO on Z=0 water plane (ship invisible to camera, visible to AO!)
        mat_ao = build_water_contact_ao_material("M1_WaterContactAO")
        water_obj.data.materials.clear()
        water_obj.data.materials.append(mat_ao)
        scene.camera = cam_m1
        set_roi_border(scene, water_roi, flip_y=False)
        for o in all_meshes:
            o.hide_render = True
            o.visible_camera = False
            o.visible_diffuse = False
            o.visible_shadow = False
        water_obj.hide_render = False
        water_obj.visible_camera = True
        for o in ship_objs:
            o.hide_render = False
            o.visible_camera = False
            o.visible_diffuse = True
            o.visible_shadow = True
        scene.render.film_transparent = False
        scene.render.image_settings.color_mode = "RGB"
        scene.view_settings.view_transform = "Raw"
        scene.cycles.samples = 4
        scene.cycles.max_bounces = 1
        scene.cycles.diffuse_bounces = 1
        for f in ship_unique_frames:
            scene.frame_set(f)
            out_p = raw_water_dir / "ship_water_contact_ao" / f"f{f:03d}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            crop_exact_png(out_p, wrw, wrh)

        # 4D: Hull direct soft-sun visibility ratio R1/R0 on Z=0 water plane
        mat_sv = build_water_sunvis_material("M1_WaterSunVis")
        water_obj.data.materials.clear()
        water_obj.data.materials.append(mat_sv)
        w = scene.world or bpy.data.worlds.new("M1DarkWorld")
        scene.world = w
        w.use_nodes = True
        bg = w.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)
            bg.inputs[1].default_value = 0.0
        sun_obj.hide_render = False
        sun_obj.data.color = (1.0, 1.0, 1.0)
        # Scale sun energy so unshadowed horizontal Z=0 plane reads exactly 1.0 in Raw: E * cos(theta) / pi = 1.0 -> E = pi / 0.6515
        sun_obj.data.energy = math.pi / 0.65150
        sun_obj.data.angle = math.radians(5.0)
        scene.cycles.samples = 8
        scene.cycles.max_bounces = 0
        scene.render.image_settings.color_mode = "BW"
        for f in ship_unique_frames:
            scene.frame_set(f)
            out_p = raw_water_dir / "ship_water_sunvis" / f"f{f:03d}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            crop_exact_png(out_p, wrw, wrh)
        timings["water_mirror_ao_sunvis_s"] = round(time.time() - t_w, 2)

        # =========================================================================
        # PASS 5: NEW-CAMERA T3 DIFFERENTIAL DECK SHADOWS (R0 static & R1 dynamic on E0_Jetty_Deck)
        # =========================================================================
        t_d = time.time()
        drw, drh = deck_roi[2], deck_roi[3]
        scene.camera = cam_m1
        set_roi_border(scene, deck_roi, flip_y=False)
        deck_obj.data.materials.clear()
        deck_obj.data.materials.append(mat_sv)
        sun_obj.data.angle = math.radians(3.5)  # Soft painterly deck shadow matching E3 A_T3!
        scene.cycles.samples = 12
        scene.cycles.max_bounces = 0
        scene.render.film_transparent = False
        scene.render.image_settings.color_mode = "BW"
        scene.view_settings.view_transform = "Raw"

        # R0: Deck visible to camera + static occluders cast shadow ONLY (ZERO dynamic actors!)
        for o in all_meshes:
            o.hide_render = True
            o.visible_camera = False
            o.visible_shadow = False
        deck_obj.hide_render = False
        deck_obj.visible_camera = True
        deck_obj.visible_shadow = True
        for o in static_occluders:
            if o != deck_obj:
                o.hide_render = False
                o.visible_camera = False
                o.visible_shadow = True
        scene.frame_set(0)
        r0_p = raw_deck_dir / "R0.png"
        scene.render.filepath = str(r0_p)
        bpy.ops.render.render(write_still=True)
        crop_exact_png(r0_p, drw, drh)

        # R1: Enable ship + crate + worker shadow rays (invisible to camera!) across all 109 target frames
        for o in ship_objs + crate_objs + worker_objs:
            o.hide_render = False
            o.visible_camera = False
            o.visible_shadow = True
        for f in TARGET_FRAMES:
            scene.frame_set(f)
            out_p = raw_deck_dir / "R1" / f"f{f:03d}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            crop_exact_png(out_p, drw, drh)
        timings["deck_t3_shadow_r0_r1_s"] = round(time.time() - t_d, 2)

        # Export manifest
        frame_map = {}
        for f in TARGET_FRAMES:
            frame_map[f"f{f:03d}"] = {
                "frame": f,
                "time_sec": round(f / 24.0, 4),
                "shipAssetFrame": min(f, 92),
                "crateAssetFrame": min(f, 136),
                "workerAssetFrame": f,
                "waterAssetFrame": min(f, 92),
                "deckShadowAssetFrame": f,
            }

        manifest = {
            "schema": "starfire_m1_dynamic_layers_manifest_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "camera": "Cam_M1_Lookback",
            "resolution": [IMG_W, IMG_H],
            "fps": 24,
            "depthStepM": DEPTH_STEP_M,
            "zeroReuseOfOldCamera2DLayers": True,
            "motionSource": {
                "currentProvider": "exp_harbor_e2 (9dfab1551e51749aeabc5e1f9d73c162f7ff27f9) + exp_harbor_e5 modular worker (41dbe3a21f3f94d7215de690f44ecbf0f21b7f07)",
                "decoupledUpgradeTarget": "exp_harbor_e6 (motion refinement branch)",
                "staticPlateAffectedByMotionUpgrade": False,
                "layersToReRenderOnMotionUpgrade": [
                    "m1_dynamic/worker_rgba",
                    "m1_dynamic/worker_rg16",
                    "m1_dynamic/crate_rgba",
                    "m1_dynamic/crate_rg16",
                    "m1_deck_A_T3_alpha",
                ],
                "layersUnchangedIfShipPathFixed": [
                    "m1_static/* (m1_plate.png, depth_m.exr, static_rg16_id.png, masks)",
                    "m1_dynamic/ship_rgba",
                    "m1_dynamic/ship_rg16",
                    "m1_water_V2_rgba",
                ],
            },
            "coverage": {
                "shortLoadingSegment": [60, 164],
                "extraKeyframes": [0, 30, 204, 239],
                "totalRenderedFrames": len(TARGET_FRAMES),
                "uniqueShipPoses": len(ship_unique_frames),
                "uniqueCratePoses": len(crate_unique_frames),
                "uniqueWorkerPoses": len(worker_frames),
            },
            "roisTopLeftXYWH": {
                "ship": ship_roi,
                "crate": crate_roi,
                "worker": worker_roi,
                "deck": deck_roi,
                "water": water_roi,
            },
            "timings_sec": {
                **timings,
                "total_s": round(time.time() - t_start, 2),
            },
            "frames": frame_map,
        }
        (out_dir / "data/m1_dynamic_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps({"status": "OK", "rois": manifest["roisTopLeftXYWH"], "timings": manifest["timings_sec"]}, indent=2))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
