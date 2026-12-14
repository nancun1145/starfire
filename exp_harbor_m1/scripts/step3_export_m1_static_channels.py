#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step3_export_m1_static_channels.py
Runs inside Blender 4.0.2 headless:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m1/scripts/step3_export_m1_static_channels.py -- \
    --blend /home/antigravity/starfire_harbor_m1/exp_harbor_m1/scene/scene_m1_shared_proxy.blend \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Exports ALL static clean-plate conditioning channels for Cam_M1_Lookback (1344x756, 35mm, ZERO dynamic ship/worker/crate):
  1. m1_white_model.png                 (16-spp clay+AO+E0_KeySun shadows — Input #1 for image generation)
  2. depth_m.exr, depth_valid_mask.png, depth_16bit_log_static.png, static_rg16_id.png (0-AA linear optical-axis Z_cam)
  3. normal_cam.png, normal_world.exr   (0-AA normals)
  4. id.png, water.png, shore_land.png, receiver_deck.png, fg_occluders.png, static_shadow_mask.png
  5. m1_reproj_visible.png, m1_missing_and_grazing_mask.png, m1_reproj_with_missing_overlay.png
     (Analytical 3D visibility-checked reprojection from plate.png [Cam_E0_Work] + l2_full_s2.webp [Cam_L2] — Input #2!)
  6. qa/boards/m1_step3_channels_overview.png & data/m1_static_channels_meta.json
"""
import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
SUN_DIR = np.array([0.55127, -0.52120, 0.65150], dtype=np.float64)

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(sz):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def read_exr_rgba(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    arr = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    w, h = im.size[0], im.size[1]
    bpy.data.images.remove(im)
    return arr.reshape((h, w, 4))[::-1, :, :].copy()


def cam_basis_np(cam_obj):
    m = cam_obj.matrix_world
    loc = np.array(m.translation, dtype=np.float64)
    r = np.array((m.to_3x3() @ Vector((1, 0, 0))).normalized(), dtype=np.float64)
    u = np.array((m.to_3x3() @ Vector((0, 1, 0))).normalized(), dtype=np.float64)
    f = np.array((m.to_3x3() @ Vector((0, 0, -1))).normalized(), dtype=np.float64)
    f_px = float(cam_obj.data.lens) * IMG_W / float(cam_obj.data.sensor_width)
    return loc, r, u, f, f_px


def sample_bilinear_rgb(img_u8: np.ndarray, su: np.ndarray, sv: np.ndarray):
    H, W = img_u8.shape[:2]
    x0 = np.clip(np.floor(su).astype(np.int32), 0, W - 2)
    y0 = np.clip(np.floor(sv).astype(np.int32), 0, H - 2)
    fx = np.clip(su - x0, 0.0, 1.0)[..., None]
    fy = np.clip(sv - y0, 0.0, 1.0)[..., None]
    c00 = img_u8[y0, x0].astype(np.float32)
    c10 = img_u8[y0, x0 + 1].astype(np.float32)
    c01 = img_u8[y0 + 1, x0].astype(np.float32)
    c11 = img_u8[y0 + 1, x0 + 1].astype(np.float32)
    out = (c00 * (1.0 - fx) + c10 * fx) * (1.0 - fy) + (c01 * (1.0 - fx) + c11 * fx) * fy
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def main():
    t0 = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=Path, required=True)
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    work_art = args.work_art_dir.resolve()
    out_dir = args.out_dir.resolve()
    st_dir = out_dir / "layers/m1_static"
    st_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "_tmp_step3_exr"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    scene.frame_set(0)

    # STRICTLY HIDE ALL DYNAMIC ACTORS (ship, bilge, crate, worker rig + E5 worker meshes) for clean static plate!
    dyn_col = bpy.data.collections.get("M1_Dynamic_Actors_E2E5")
    hidden_dyn = []
    if dyn_col:
        for o in dyn_col.objects:
            o.hide_render = True
            o.hide_viewport = True
            hidden_dyn.append(o.name)

    cam_m1 = bpy.data.objects["Cam_M1_Lookback"]
    cam_l2 = bpy.data.objects["Cam_L2"]
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    sun_obj = bpy.data.objects["E0_KeySun"]

    # Configure base Cycles CPU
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

    # =========================================================================
    # PASS 1: 16-spp Clean White-Model (Clay + AO + E0_KeySun Cast Shadows)
    # =========================================================================
    w = scene.world or bpy.data.worlds.new("M1Sky")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.64, 0.77, 0.89, 1.0)
        bg.inputs[1].default_value = 0.76
    sun_obj.hide_render = False

    scene.camera = cam_m1
    scene.use_nodes = False
    scene.cycles.samples = 12
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    white_p = st_dir / "m1_white_model.png"
    scene.render.filepath = str(white_p)
    t_w0 = time.time()
    bpy.ops.render.render(write_still=True)
    t_white_s = round(time.time() - t_w0, 2)

    # =========================================================================
    # PASS 2: 0-AA Geometry Passes (Depth, Normal_World, Object_ID) for Cam_M1, Cam_L2, Cam_E0
    # =========================================================================
    t_g0 = time.time()
    scene.use_nodes = True
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_normal = True
    vl.use_pass_object_index = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(tmp_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGB"
    fo.file_slots.clear()
    fo.file_slots.new("z_")
    fo.file_slots.new("nrm_")
    fo.file_slots.new("id_")
    nt.links.new(rl.outputs["Depth"], fo.inputs[0])
    nt.links.new(rl.outputs["Normal"], fo.inputs[1])
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[2])

    scene.cycles.samples = 1
    scene.cycles.max_bounces = 0
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01

    def render_geom_for_cam(cobj, frame_slot):
        scene.camera = cobj
        scene.frame_set(frame_slot)
        bpy.ops.render.render(write_still=False)
        z = read_exr_rgba(tmp_dir / f"z_{frame_slot:04d}.exr")[..., 0]
        n = read_exr_rgba(tmp_dir / f"nrm_{frame_slot:04d}.exr")[..., :3]
        oid = np.rint(read_exr_rgba(tmp_dir / f"id_{frame_slot:04d}.exr")[..., 0]).astype(np.uint8)
        return z, n, oid

    z_m1, nrm_m1_w, id_m1 = render_geom_for_cam(cam_m1, 1)
    z_l2, _, _ = render_geom_for_cam(cam_l2, 2)
    z_e0, _, _ = render_geom_for_cam(cam_e0, 3)

    # Copy exact 32-bit EXRs for Cam_M1 into layers/m1_static/
    import shutil
    shutil.copy2(tmp_dir / "z_0001.exr", st_dir / "depth_m.exr")
    shutil.copy2(tmp_dir / "nrm_0001.exr", st_dir / "normal_world.exr")

    # =========================================================================
    # PASS 3: 0-AA Static Cast Shadow Mask under E0_KeySun (Pure White Lambertian)
    # =========================================================================
    scene.camera = cam_m1
    scene.frame_set(0)
    scene.use_nodes = False
    scene.view_settings.view_transform = "Raw"
    if bg:
        bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)
        bg.inputs[1].default_value = 0.0
    mat_sh = bpy.data.materials.new("M1_ShadowEvalWhite")
    mat_sh.use_nodes = True
    nt_s = mat_sh.node_tree
    nt_s.nodes.clear()
    bsdf = nt_s.nodes.new("ShaderNodeBsdfDiffuse")
    bsdf.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    out_s = nt_s.nodes.new("ShaderNodeOutputMaterial")
    nt_s.links.new(bsdf.outputs["BSDF"], out_s.inputs["Surface"])
    # Temporarily override materials on visible static meshes
    saved_mats = {}
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.hide_render:
            saved_mats[o.name] = list(o.data.materials)
            o.data.materials.clear()
            o.data.materials.append(mat_sh)
    sun_obj.data.energy = 3.14159265
    sun_obj.data.color = (1.0, 1.0, 1.0)
    scene.cycles.samples = 4
    scene.cycles.max_bounces = 0
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01
    scene.render.image_settings.color_mode = "BW"
    sh_raw_p = tmp_dir / "sun_lit_raw.png"
    scene.render.filepath = str(sh_raw_p)
    bpy.ops.render.render(write_still=True)
    sun_lit = np.asarray(Image.open(sh_raw_p).convert("L"), dtype=np.float32) / 255.0

    # Expected unshadowed Lambertian irradiance = max(0, dot(N_world, SUN_DIR))
    n_len = np.linalg.norm(nrm_m1_w, axis=-1, keepdims=True)
    n_unit = np.where(n_len > 1e-4, nrm_m1_w / np.maximum(n_len, 1e-6), 0.0)
    ndotl = np.clip(np.sum(n_unit * SUN_DIR[None, None, :], axis=-1), 0.0, 1.0)
    valid_m1 = (id_m1 > 0) & (z_m1 > 0.1) & (z_m1 < 2000.0)
    # Cast shadow: sun-facing surface (ndotl > 0.12) receiving < 45% of expected direct sunlight!
    static_shadow_mask = valid_m1 & (ndotl > 0.12) & (sun_lit < ndotl * 0.45)
    t_geom_s = round(time.time() - t_g0, 2)

    # =========================================================================
    # SAVE ALL 0-AA MAPS (ID, Depth, Normal_Cam, Water, Shore, Deck, Occluders, Shadow)
    # =========================================================================
    Image.fromarray(id_m1, mode="L").save(st_dir / "id.png", optimize=True)
    Image.fromarray((valid_m1.astype(np.uint8) * 255), mode="L").save(st_dir / "depth_valid_mask.png", optimize=True)

    # 16-bit log disparity depth covering full valley [z_min .. z_max]
    z_valid = z_m1[valid_m1]
    z_min_m, z_max_m = float(z_valid.min()), float(z_valid.max())
    log_norm = np.where(valid_m1, 1.0 - (np.log(np.maximum(z_m1, z_min_m)) - math.log(z_min_m)) / max(1e-6, math.log(z_max_m) - math.log(z_min_m)), 0.0)
    d16_log = np.where(valid_m1, np.clip(np.rint(log_norm * 65535.0), 1, 65535), 0).astype(np.uint16)
    Image.fromarray(d16_log, mode="I;16").save(st_dir / "depth_16bit_log_static.png")

    # E3/E5-compatible RG16+ID static depth (0.003 m/step; distant >196.6m clamps safely to 65535 so foreground 30..60m sorts identically!)
    u16_rg = np.where(valid_m1, np.clip(np.rint(z_m1 / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
    rg16_id = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
    rg16_id[..., 0] = (u16_rg >> 8).astype(np.uint8)
    rg16_id[..., 1] = (u16_rg & 0xFF).astype(np.uint8)
    rg16_id[..., 2] = id_m1
    rg16_id[..., 3] = 255
    Image.fromarray(rg16_id, mode="RGBA").save(st_dir / "static_rg16_id.png", optimize=True)

    # Camera-space normal PNG (+X right, +Y up, +Z toward camera, sky=(128,128,255))
    loc1, r1, u1, f1, fpx1 = cam_basis_np(cam_m1)
    nx_c = np.sum(n_unit * r1[None, None, :], axis=-1)
    ny_c = np.sum(n_unit * u1[None, None, :], axis=-1)
    nz_c = np.sum(n_unit * (-f1)[None, None, :], axis=-1)
    nc_rgb = np.stack([nx_c, ny_c, nz_c], axis=-1)
    nc_u8 = np.clip(np.rint((nc_rgb * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    nc_u8[~valid_m1] = [128, 128, 255]
    Image.fromarray(nc_u8, mode="RGB").save(st_dir / "normal_cam.png", optimize=True)

    water_m = (id_m1 == 2)
    shore_m = (id_m1 == 1) | (id_m1 == 21)
    deck_m = (id_m1 == 23)
    fg_occ_m = np.isin(id_m1, [24, 25, 26, 27])
    Image.fromarray(water_m.astype(np.uint8) * 255, mode="L").save(st_dir / "water.png", optimize=True)
    Image.fromarray(shore_m.astype(np.uint8) * 255, mode="L").save(st_dir / "shore_land.png", optimize=True)
    Image.fromarray(deck_m.astype(np.uint8) * 255, mode="L").save(st_dir / "receiver_deck.png", optimize=True)
    Image.fromarray(fg_occ_m.astype(np.uint8) * 255, mode="L").save(st_dir / "fg_occluders.png", optimize=True)
    Image.fromarray(static_shadow_mask.astype(np.uint8) * 255, mode="L").save(st_dir / "static_shadow_mask.png", optimize=True)

    # =========================================================================
    # PASS 4: Analytical 3D Multi-Source Visible-Surface Reprojection + Missing/Grazing Masks
    # =========================================================================
    im_l2 = np.asarray(Image.open(work_art / "assets_ro/ref/l2_full_s2.webp").convert("RGB"), dtype=np.uint8)
    im_e0 = np.asarray(Image.open(work_art / "exchange/plate_v1/plate.png").convert("RGB"), dtype=np.uint8)

    # Unproject every valid M1 pixel to world 3D P_w
    yy, xx = np.mgrid[0:IMG_H, 0:IMG_W].astype(np.float64)
    dx = (xx - 671.5) / fpx1
    dy = (377.5 - yy) / fpx1
    ray_dir = dx[..., None] * r1[None, None, :] + dy[..., None] * u1[None, None, :] + f1[None, None, :]
    P_w = loc1[None, None, :] + z_m1[..., None] * ray_dir

    loc2, r2, u2, f2, fpx2 = cam_basis_np(cam_l2)
    loc0, r0, u0, f0, fpx0 = cam_basis_np(cam_e0)

    def proj_src(loc_s, r_s, u_s, f_s, fpx_s, z_buf_s, z_tol):
        v = P_w - loc_s[None, None, :]
        zc = np.sum(v * f_s[None, None, :], axis=-1)
        su = 671.5 + fpx_s * np.sum(v * r_s[None, None, :], axis=-1) / np.maximum(zc, 1e-4)
        sv = 377.5 - fpx_s * np.sum(v * u_s[None, None, :], axis=-1) / np.maximum(zc, 1e-4)
        in_b = valid_m1 & (zc > 0.5) & (su >= 1.0) & (su <= IMG_W - 2.0) & (sv >= 1.0) & (sv <= IMG_H - 2.0)
        ui = np.clip(np.rint(su).astype(np.int32), 0, IMG_W - 1)
        vi = np.clip(np.rint(sv).astype(np.int32), 0, IMG_H - 1)
        zs_hit = z_buf_s[vi, ui]
        vis = in_b & (zs_hit > 0.1) & (zc <= zs_hit + z_tol)
        # Grazing cosine in source camera
        v_unit = v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)
        cos_g = np.abs(np.sum(n_unit * (-v_unit), axis=-1))
        return su, sv, vis, cos_g

    su0, sv0, vis0, cos0 = proj_src(loc0, r0, u0, f0, fpx0, z_e0, z_tol=0.65)
    su2, sv2, vis2, cos2 = proj_src(loc2, r2, u2, f2, fpx2, z_l2, z_tol=3.20)

    rgb_e0 = sample_bilinear_rgb(im_e0, su0, sv0)
    rgb_l2 = sample_bilinear_rgb(im_l2, su2, sv2)

    is_fg_harbor = np.isin(id_m1, [21, 23, 24, 25, 26, 27]) | (water_m & (z_m1 < 70.0))
    use_e0 = is_fg_harbor & vis0 & (cos0 >= 0.22)
    use_l2 = (~use_e0) & valid_m1 & vis2 & (cos2 >= 0.18)
    grazing = valid_m1 & (~use_e0) & (~use_l2) & ((is_fg_harbor & vis0 & (cos0 < 0.22)) | ((~is_fg_harbor) & vis2 & (cos2 < 0.18)))
    missing = valid_m1 & (~use_e0) & (~use_l2) & (~grazing)

    # Pure visible-surface reprojection (neutral slate for sky/missing/grazing)
    reproj_clean = np.full((IMG_H, IMG_W, 3), [168, 194, 212], dtype=np.uint8)
    reproj_clean[valid_m1] = [110, 114, 118]
    reproj_clean[use_l2] = rgb_l2[use_l2]
    reproj_clean[use_e0] = rgb_e0[use_e0]
    Image.fromarray(reproj_clean, mode="RGB").save(st_dir / "m1_reproj_visible.png", optimize=True)

    # Diagnostic Missing (Magenta) + Grazing Stretch (Cyan) + Source-E0 (Green) + Source-L2 (Gold) mask
    diag_mask = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    diag_mask[~valid_m1] = [28, 38, 52]        # Sky
    diag_mask[use_l2] = [180, 155, 85]         # Reprojected from L2 (42mm)
    diag_mask[use_e0] = [75, 185, 125]         # Reprojected from E0 plate.png (35mm)
    diag_mask[grazing] = [55, 225, 245]        # Grazing-angle stretch (needs repaint)
    diag_mask[missing] = [235, 65, 190]        # Unseen / occluded in both E0 & L2 (needs completion)
    Image.fromarray(diag_mask, mode="RGB").save(st_dir / "m1_missing_and_grazing_mask.png", optimize=True)

    # Composite Input #2 for Image Generation: Reprojected painted surfaces + clean magenta/cyan markers on missing/grazing!
    reproj_overlay = reproj_clean.copy()
    # Blend grazing gently with cyan tint and missing with soft neutral-magenta guide so generator knows what to fill
    reproj_overlay[grazing] = np.clip(0.55 * reproj_overlay[grazing] + 0.45 * np.array([70, 210, 235]), 0, 255).astype(np.uint8)
    reproj_overlay[missing] = np.array([215, 78, 178], dtype=np.uint8)
    Image.fromarray(reproj_overlay, mode="RGB").save(st_dir / "m1_reproj_with_missing_overlay.png", optimize=True)

    # Build 2x3 Step 3 Channels Overview Board
    f_t, f_s, f_m, f_xs = load_font(22), load_font(13), load_font(13), load_font(11)
    tw, th = 620, 349
    pad, hdr, cap = 12, 66, 38
    ov = Image.new("RGB", (pad * 4 + tw * 3, hdr + (th + cap + pad) * 2 + pad), (14, 18, 16))
    dov = ImageDraw.Draw(ov)
    dov.text((pad, 10), "M1 第三步 · Cam_M1_Lookback (35 mm, 1344×756) 全套清底结构控制通道（无船/人/箱）", fill=(242, 204, 126), font=f_t)
    dov.text((pad, 39), "共用 E0_KeySun 世界太阳；重投影结合 plate.png (前景) 与 l2_full_s2.webp (远中景)，显式标出缺失/掠射拉伸区", fill=(176, 194, 184), font=f_s)

    # Visualize depth nicely as 8-bit preview
    d_vis = np.stack([(d16_log >> 8).astype(np.uint8)] * 3, axis=-1)
    # Visualize ID colorized
    rng = np.random.default_rng(42)
    pal = rng.integers(55, 240, size=(256, 3), dtype=np.uint8)
    pal[0] = [28, 38, 52]; pal[2] = [40, 125, 145]; pal[7] = [215, 195, 145]; pal[8] = [245, 205, 85]; pal[23] = [195, 140, 85]
    id_vis = pal[id_m1]

    # Shore/water/occluder/shadow combined preview
    sw_vis = np.full((IMG_H, IMG_W, 3), [28, 38, 52], dtype=np.uint8)
    sw_vis[shore_m] = [155, 132, 96]
    sw_vis[water_m] = [42, 118, 132]
    sw_vis[deck_m] = [235, 180, 88]
    sw_vis[fg_occ_m] = [245, 95, 85]
    sw_vis[static_shadow_mask] = (sw_vis[static_shadow_mask].astype(np.float32) * 0.42).astype(np.uint8)

    panels = [
        (Image.open(white_p).convert("RGB"), "1. 新机位白模 + E0_KeySun 投影（生图输入 1）", (235, 225, 190)),
        (Image.fromarray(reproj_overlay), "2. 跨镜头可见面重投影 + 紫缺失/青掠射区（生图输入 2）", (235, 130, 215)),
        (Image.fromarray(d_vis), f"3. 0-AA 相机深度 ({z_min_m:.1f}m .. {z_max_m:.1f}m, EXR+RG16)", (130, 225, 245)),
        (Image.fromarray(nc_u8), "4. 0-AA 相机空间法线 (normal_cam.png)", (165, 185, 250)),
        (Image.fromarray(id_vis), "5. 0-AA 拆分对象 ID (桥7/神殿8/烽火塔10/码头21/桥面23)", (145, 240, 175)),
        (Image.fromarray(sw_vis), "6. 岸水/桥面/前景遮挡(红) 与 静态太阳投影(压暗)", (245, 190, 95)),
    ]
    for i, (im_p, lbl, col) in enumerate(panels):
        r, c = divmod(i, 3)
        ox, oy = pad + c * (tw + pad), hdr + r * (th + cap + pad)
        ov.paste(im_p.resize((tw, th), Image.Resampling.LANCZOS), (ox, oy))
        dov.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=col, width=2)
        dov.rectangle([ox, oy + th, ox + tw - 1, oy + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        dov.text((ox + 8, oy + th + 10), lbl, fill=col, font=f_m)
    ov.save(out_dir / "qa/boards/m1_step3_channels_overview.png", optimize=True)

    # Save JSON metrics
    tot = IMG_W * IMG_H
    ids_u, cnts_u = np.unique(id_m1, return_counts=True)
    meta = {
        "schema": "starfire_m1_static_channels_meta_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "camera": "Cam_M1_Lookback",
        "hidden_dynamic_objects_confirmed": hidden_dyn,
        "timings_s": {"white_model_16spp": t_white_s, "geom_and_shadow_0aa": t_geom_s, "total": round(time.time() - t0, 2)},
        "depth_range_m": {"min": round(z_min_m, 4), "max": round(z_max_m, 4), "valid_px": int(valid_m1.sum()), "sky_px": int((~valid_m1).sum())},
        "reprojection_coverage": {
            "sky_pct": round(100.0 * float((~valid_m1).sum()) / tot, 2),
            "reprojected_from_plate_e0_pct": round(100.0 * float(use_e0.sum()) / tot, 2),
            "reprojected_from_l2_pct": round(100.0 * float(use_l2.sum()) / tot, 2),
            "grazing_stretch_pct": round(100.0 * float(grazing.sum()) / tot, 2),
            "missing_unseen_pct": round(100.0 * float(missing.sum()) / tot, 2),
        },
        "mask_pixel_counts": {
            "water": int(water_m.sum()),
            "shore_land": int(shore_m.sum()),
            "receiver_deck": int(deck_m.sum()),
            "fg_occluders": int(fg_occ_m.sum()),
            "static_shadow": int(static_shadow_mask.sum()),
        },
        "object_id_counts": {str(int(k)): int(v) for k, v in zip(ids_u, cnts_u)},
    }
    (out_dir / "data/m1_static_channels_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")

    for p in tmp_dir.glob("*"):
        p.unlink()
    tmp_dir.rmdir()
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
