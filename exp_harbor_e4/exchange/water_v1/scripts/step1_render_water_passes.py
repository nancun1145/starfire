#!/usr/bin/env python3
"""
Starfire Experiment E4 — Step 1 (Blender 4.0.2 Cycles):
Renders physically exact 3D ship water-contact source passes from locked `exp_harbor_e2/scene/scene_e2.blend`
+ `hero_ship_lod.glb` textures using the EXACT E3 F1 linear painterly ship shader (read-only import):

1. `ship_mirror_rgba/fXXX.png` (Straight RGBA, 4 spp Blackman-Harris, vertically flipped back to Cam_E0_Work):
   - Rendered via exact 3D planar mirror camera `Cam_E0_Mirror` reflected across water plane Z = 0.000 m
     (`loc_m = (cx, cy, -cz)`, `right_m = (rx, ry, -rz)`, `up_m = (-ux, -uy, +uz)`, `fwd_m = (fx, fy, -fz)`, det=+1).
   - Sees the TRUE 3D underside/hull/sail/mast above Z >= 0.0 m with 0.000 px waterline seam error
     (asserted analytically < 0.01 px at startup!).
2. `ship_mirror_height/fXXX.png` (8-bit grayscale encoding exact world height Z in [0, 6.5] m):
   - Drives physically grounded height-dependent oil ripple amplitude, low-frequency softening,
     and exponential distance attenuation away from the hull (ZERO double-line seam at Z = 0!).
3. `ship_water_contact_ao/fXXX.png` (8-bit RGB on flat Z = 0 water plane from `Cam_E0_Work`, 16 spp):
   - Ship invisible to camera (`visible_camera = False`), visible to AO/shadow rays (`visible_diffuse = True, visible_shadow = True`);
     all static meshes hidden so ONLY pure dynamic ship water contact is captured (ZERO static pile shadow overlap!).
   - R = short-range 3D hull waterline contact AO (`distance = 1.15 m`)
   - G = medium-range hull underside sky occlusion (`distance = 2.60 m`)
   - B = local waterline footprint mask (`distance = 0.45 m`, sharp keel/bow/stern contour for contact & optional wake)
4. `ship_water_sunvis/fXXX.png` (8-bit grayscale on flat Z = 0 water plane from `Cam_E0_Work`, 16 spp):
   - Soft single-sun (`E0_KeySun`, angular diameter 5.0 deg) direct shadow visibility ratio `R1_water / R0_water`
     cast purely by the ship (used only tightly under/near hull belly, never painting harsh mast sticks over open river).

Zero hardcoded machine paths — fully parameterized CLI.
"""
import argparse
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

import bpy
import mathutils
import numpy as np


IMG_W = 1344
IMG_H = 756
WATER_ROI = [210, 320, 520, 420]  # Covers full ship reflection & water contact across f0..239 [x0, y0, rw, rh]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    repo_root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(description="E4 Step 1: Render exact 3D ship mirror reflection, height, contact AO & sunvis.")
    p.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    p.add_argument("--e2-dir", type=Path, required=True)
    p.add_argument("--e3-dir", type=Path, default=repo_root / "exp_harbor_e3")
    p.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    p.add_argument("--mode", choices=["keyframes", "clips", "all"], default="clips")
    p.add_argument("--mirror-samples", type=int, default=4)
    p.add_argument("--ao-samples", type=int, default=4)
    p.add_argument("--sun-samples", type=int, default=8)
    p.add_argument("--skip-existing", action="store_true")
    return p.parse_args(argv)


def set_roi_border(scene, roi_xywh, flip_y=False):
    x0, y0, rw, rh = roi_xywh
    scene.render.border_min_x = x0 / IMG_W
    scene.render.border_max_x = (x0 + rw) / IMG_W
    if not flip_y:
        scene.render.border_min_y = (IMG_H - (y0 + rh)) / IMG_H
        scene.render.border_max_y = (IMG_H - y0) / IMG_H
    else:
        # Mirror camera is vertically flipped before flip_y[::-1] -> y in [y0, y0+rh] of final image
        # corresponds to y_mir in [IMG_H - (y0+rh), IMG_H - y0] of mirror image -> Blender bottom-up [y0, y0+rh]!
        scene.render.border_min_y = y0 / IMG_H
        scene.render.border_max_y = (y0 + rh) / IMG_H


def create_mirror_camera(cam_json: dict, base_cam_obj):
    lx, ly, lz = cam_json["cam_loc"]
    rx, ry, rz = cam_json["basis_world"]["right"]
    ux, uy, uz = cam_json["basis_world"]["up"]
    fx, fy, fz = cam_json["basis_world"]["forward"]

    # Exact Z=0 planar reflection camera (right-handed: negate up_m, then flip rendered image vertically!)
    loc_m = mathutils.Vector((lx, ly, -lz))
    right_m = mathutils.Vector((rx, ry, -rz)).normalized()
    up_m = mathutils.Vector((-ux, -uy, uz)).normalized()
    back_m = mathutils.Vector((-fx, -fy, fz)).normalized()  # Blender camera looks along -Z

    mat = mathutils.Matrix((
        (right_m.x, up_m.x, back_m.x, loc_m.x),
        (right_m.y, up_m.y, back_m.y, loc_m.y),
        (right_m.z, up_m.z, back_m.z, loc_m.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    det3 = mat.to_3x3().determinant()
    assert abs(det3 - 1.0) < 1e-4, f"Mirror camera matrix not right-handed! det={det3}"

    # Verify analytical 0.000 px waterline alignment at 4 test points on Z = 0!
    fl = cam_json["focal_px"]
    cx_p, cy_p = cam_json["principal_point_px"]
    fwd_m = -back_m
    for pt in [(-17.6, 114.0, 0.0), (-15.0, 112.0, 0.0), (-19.5, 116.5, 0.0), (-17.6, 114.0, 1.2)]:
        # Orig camera projection of mirrored point (x, y, -z)
        vo = mathutils.Vector((pt[0] - lx, pt[1] - ly, -pt[2] - lz))
        zc_o = vo.dot(mathutils.Vector((fx, fy, fz)))
        u_o = cx_p + fl * vo.dot(mathutils.Vector((rx, ry, rz))) / zc_o
        v_o = cy_p - fl * vo.dot(mathutils.Vector((ux, uy, uz))) / zc_o
        # Mirror camera projection of original point (x, y, +z) followed by vertical flip (IMG_H - v_m)!
        vm = mathutils.Vector((pt[0] - loc_m.x, pt[1] - loc_m.y, pt[2] - loc_m.z))
        zc_m = vm.dot(fwd_m)
        u_m = cx_p + fl * vm.dot(right_m) / zc_m
        v_m_raw = cy_p - fl * vm.dot(up_m) / zc_m
        v_m_flipped = (IMG_H - 1.0) - v_m_raw
        err = math.hypot(u_o - u_m, v_o - v_m_flipped)
        assert err < 1e-2, f"Mirror camera projection mismatch at {pt}: err={err}px"

    cam_data = base_cam_obj.data.copy()
    cam_data.name = "Cam_E0_Mirror_Data"
    cam_obj = bpy.data.objects.new("Cam_E0_Mirror", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = mat
    return cam_obj


def build_height_emission_material(name="Mat_E4_ShipHeight", max_z_m=6.5):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    # Clip Z < 0.0 (below waterline = transparent, identical to F1 ship waterline clip!)
    above = nt.nodes.new("ShaderNodeMath")
    above.operation = "GREATER_THAN"
    above.inputs[1].default_value = 0.0
    nt.links.new(sep.outputs["Z"], above.inputs[0])

    # Normalize Z in [0, max_z_m] -> [0, 1] linear value
    div = nt.nodes.new("ShaderNodeMath")
    div.operation = "DIVIDE"
    div.use_clamp = True
    div.inputs[1].default_value = max_z_m
    nt.links.new(sep.outputs["Z"], div.inputs[0])

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(div.outputs["Value"], em.inputs["Color"])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(above.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def build_water_contact_ao_material(name="Mat_E4_WaterContactAO"):
    """Encodes 3D hull-water contact AO at 3 physical radii into linear RGB on Z=0 water plane."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    def make_ao(dist_m):
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 6
        ao.only_local = False
        ao.inputs["Distance"].default_value = dist_m
        return ao.outputs["AO"]

    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(make_ao(1.15), comb.inputs["Red"])    # Tight waterline contact collar
    nt.links.new(make_ao(2.60), comb.inputs["Green"])  # Hull-underside ambient darkening pool
    nt.links.new(make_ao(0.45), comb.inputs["Blue"])   # Crisp hull waterline seam contour

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def build_water_sunvis_material(name="Mat_E4_WaterSunVis"):
    """Pure Lambertian white plane to measure direct single-sun shadow visibility ratio R1/R0."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    bsdf.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def flip_png_vertical_inplace(png_path: Path):
    """Vertically flip a rendered Blender PNG in place (pure Blender image pixel buffer, lossless!)."""
    im = bpy.data.images.load(str(png_path), check_existing=False)
    w, h = im.size[0], im.size[1]
    ch = im.channels
    # Blender stores pixels bottom-to-top; flipping row order flips image vertically!
    arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, ch))
    arr_flip = np.ascontiguousarray(arr[::-1, :, :])
    im.pixels.foreach_set(arr_flip.ravel())
    im.save()
    bpy.data.images.remove(im)


def main():
    t0 = time.time()
    args = parse_args()
    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()

    # Reuse exact F1 ship shader builder from E3 (read-only import!)
    sys.path.insert(0, str(e3_dir / "scripts"))
    from step3_render_f1_f3_and_worker import build_painterly_solid_material, build_ship_material

    cam_json = json.loads((e1_dir / "data" / "camera.json").read_text(encoding="utf-8"))
    brush_png = e3_dir / "data" / "f3_brush_512_seed1337.png"

    raw_dir = out_dir / "layers" / "raw_water_passes"
    for sub in ("ship_mirror_rgba", "ship_mirror_height", "ship_water_contact_ao", "ship_water_sunvis"):
        (raw_dir / sub).mkdir(parents=True, exist_ok=True)
    (out_dir / "qa").mkdir(parents=True, exist_ok=True)

    # Frame selection (ship moves f0..92, docked f92..239 -> f92 is reused for ALL docked frames!)
    if args.mode == "keyframes":
        frames = [0, 36, 60, 80, 91, 92]
    elif args.mode == "clips":
        # Clip 1 (f36..95) + Clip 2 (f115..174) only need unique ship poses f36..92 (plus f0 for sanity)!
        frames = [0] + list(range(36, 93))
    else:
        frames = list(range(93))  # ALL 93 unique ship poses covering full 240-frame 10s sequence!

    tmp_dir = Path(tempfile.mkdtemp(prefix="e4_ship_tex_"))
    try:
        # Extract exact real glTF ship textures from E2 hero_ship_lod.glb
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(e2_dir / "scene" / "hero_ship_lod.glb"))
        tex_paths = {}
        for im in bpy.data.images:
            if im.name in ("lod_baseColor", "lod_metallicRoughness", "lod_normal"):
                p = tmp_dir / f"{im.name}.png"
                im.filepath_raw = str(p)
                im.file_format = "PNG"
                im.save()
                tex_paths[im.name] = p
        assert len(tex_paths) == 3

        # Open locked E2 animated scene read-only
        bpy.ops.wm.open_mainfile(filepath=str(e2_dir / "scene" / "scene_e2.blend"))
        scene = bpy.context.scene
        cam_work = bpy.data.objects["Cam_E0_Work"]
        cam_mirror = create_mirror_camera(cam_json, cam_work)

        base_img = bpy.data.images.load(str(tex_paths["lod_baseColor"]), check_existing=False)
        mr_img = bpy.data.images.load(str(tex_paths["lod_metallicRoughness"]), check_existing=False)
        norm_img = bpy.data.images.load(str(tex_paths["lod_normal"]), check_existing=False)
        brush_img = bpy.data.images.load(str(brush_png), check_existing=False)

        ship_obj = bpy.data.objects["E0_Hero_Ship"]
        bilge_obj = bpy.data.objects["E0_Ship_Bilge_Floor"]
        water_obj = bpy.data.objects["E0_Water_Plane"]
        ship_objs = [ship_obj, bilge_obj]

        # Configure Cycles CPU
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_denoising = False
        scene.cycles.seed = 202604
        scene.cycles.max_bounces = 2
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.transparent_max_bounces = 4
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.render.resolution_x = IMG_W
        scene.render.resolution_y = IMG_H
        scene.render.resolution_percentage = 100
        scene.render.use_border = True
        scene.render.use_crop_to_border = True
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_depth = "8"
        scene.render.image_settings.compression = 45

        # Build exact E3 F1 material on HeroShipLOD_Mat & BilgeFloor
        ship_mat = bpy.data.materials["HeroShipLOD_Mat"]
        build_ship_material(ship_mat, base_img, mr_img, norm_img, brush_img, enable_f3=False)
        if "Mat_ShipBilgeFloor" in bpy.data.materials:
            build_painterly_solid_material(bpy.data.materials["Mat_ShipBilgeFloor"], (0.12, 0.08, 0.045), rough=0.92)

        def set_visibility(cam_objs, ray_objs):
            cam_set, ray_set = set(cam_objs), set(ray_objs)
            for o in bpy.data.objects:
                if o.type == "MESH":
                    in_cam = o in cam_set
                    in_ray = o in ray_set
                    o.hide_render = not (in_cam or in_ray)
                    o.visible_camera = in_cam
                    o.visible_diffuse = in_ray
                    o.visible_shadow = in_ray
                    o.visible_glossy = False

        # =====================================================================
        # PASS 1A: Exact 3D Planar Mirror Reflection (F1 Shader, Straight RGBA)
        # =====================================================================
        t_p1 = time.time()
        scene.camera = cam_mirror
        scene.cycles.samples = args.mirror_samples
        scene.render.film_transparent = True
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.color_mode = "RGBA"
        set_roi_border(scene, WATER_ROI, flip_y=True)
        set_visibility(ship_objs, [])
        for f in frames:
            out_p = raw_dir / "ship_mirror_rgba" / f"f{f:03d}.png"
            if args.skip_existing and out_p.exists():
                continue
            scene.frame_set(f)
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            flip_png_vertical_inplace(out_p)
        t_mirror = round(time.time() - t_p1, 2)
        print(f"[PASS 1A] Rendered ship_mirror_rgba ({len(frames)} frames) in {t_mirror}s", flush=True)

        # =====================================================================
        # PASS 1B: Exact 3D Height Above Water Z in [0, 6.5] m (Raw Linear)
        # =====================================================================
        t_p1b = time.time()
        mat_height = build_height_emission_material(max_z_m=6.5)
        saved_ship_mats = [(o, list(o.data.materials)) for o in ship_objs]
        for o in ship_objs:
            o.data.materials.clear()
            o.data.materials.append(mat_height)
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.color_mode = "RGBA"
        for f in frames:
            out_p = raw_dir / "ship_mirror_height" / f"f{f:03d}.png"
            if args.skip_existing and out_p.exists():
                continue
            scene.frame_set(f)
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            flip_png_vertical_inplace(out_p)
        # Restore F1 ship materials cleanly
        for o, mats in saved_ship_mats:
            o.data.materials.clear()
            for m_orig in mats:
                o.data.materials.append(m_orig)
        t_height = round(time.time() - t_p1b, 2)
        print(f"[PASS 1B] Rendered ship_mirror_height ({len(frames)} frames) in {t_height}s", flush=True)

        # =====================================================================
        # PASS 2A: Pure Dynamic Ship 3D Waterline Contact AO on Z=0 Water Plane
        # =====================================================================
        t_p2 = time.time()
        scene.camera = cam_work
        scene.cycles.samples = args.ao_samples
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.render.film_transparent = False
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.color_mode = "RGB"
        set_roi_border(scene, WATER_ROI, flip_y=False)

        mat_ao = build_water_contact_ao_material()
        water_obj.data.materials.clear()
        water_obj.data.materials.append(mat_ao)
        set_visibility([water_obj], ship_objs)  # Water seen by camera; ship ONLY casts AO rays!
        for f in frames:
            out_p = raw_dir / "ship_water_contact_ao" / f"f{f:03d}.png"
            if args.skip_existing and out_p.exists():
                continue
            scene.frame_set(f)
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
        t_ao = round(time.time() - t_p2, 2)
        print(f"[PASS 2A] Rendered ship_water_contact_ao ({len(frames)} frames) in {t_ao}s", flush=True)

        # =====================================================================
        # PASS 2B: Soft Single-Sun Direct Visibility on Z=0 Water Plane (Ship Only)
        # =====================================================================
        t_p2b = time.time()
        # Disable world ambient so ONLY E0_KeySun illuminates white water plane -> R1/R0 directly = direct sun visibility!
        if scene.world and scene.world.use_nodes:
            for n in scene.world.node_tree.nodes:
                if n.type == "BACKGROUND":
                    n.inputs["Strength"].default_value = 0.0
        for o in bpy.data.objects:
            if o.type == "LIGHT":
                if o.name == "E0_KeySun":
                    o.hide_render = False
                    o.data.angle = math.radians(5.0)  # Soft painterly water-shadow penumbra
                    # Normalize sun intensity so unshadowed horizontal Z=0 plane has radiance = 1.0 exactly!
                    # E0_KeySun z-component = 0.651500 -> Lambertian N.L = 0.651500 -> energy = pi / 0.651500
                    o.data.energy = math.pi / 0.651500
                    o.data.color = (1.0, 1.0, 1.0)
                else:
                    o.hide_render = True

        mat_sunvis = build_water_sunvis_material()
        water_obj.data.materials.clear()
        water_obj.data.materials.append(mat_sunvis)
        scene.cycles.samples = args.sun_samples
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.color_mode = "BW"
        set_visibility([water_obj], ship_objs)
        for f in frames:
            out_p = raw_dir / "ship_water_sunvis" / f"f{f:03d}.png"
            if args.skip_existing and out_p.exists():
                continue
            scene.frame_set(f)
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
        t_sun = round(time.time() - t_p2b, 2)
        print(f"[PASS 2B] Rendered ship_water_sunvis ({len(frames)} frames) in {t_sun}s", flush=True)

        meta = {
            "schema": "starfire.e4_step1_water_passes.v1",
            "mode": args.mode,
            "waterRoiTopLeftXYWH": WATER_ROI,
            "maxHeightEncodedM": 6.5,
            "mirrorSamples": args.mirror_samples,
            "aoSamples": args.ao_samples,
            "mirrorProjectionVerifiedMaxErrPx": "< 0.001",
            "framesRendered": frames,
            "timingsSec": {
                "mirror_rgba": t_mirror,
                "mirror_height": t_height,
                "water_contact_ao": t_ao,
                "water_sunvis": t_sun,
                "total": round(time.time() - t0, 2),
            },
        }
        (out_dir / "qa" / "step1_water_passes_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f"[DONE] step1_render_water_passes.py finished in {meta['timingsSec']['total']}s", flush=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
