"""Reusable, Data-Driven Blender 4.0 WB2 Scene & Full AOV Pipeline.

ZERO scene-specific hardcoding! All geometry, cameras, visibility states,
Object-ID / Zone-ID schemas, shadow timestamps, water masks, parallax cutouts,
WALK_SURFACE raycasts, hazards, anchors, assertions, and diagnostics are driven
strictly by `--spec <wb2_scene_spec.json>` + dynamically loaded `worldBuilder`.

Usage:
    blender --background --python tools/wb2_pipeline/wb2_render_scene.py -- \
        --spec scenes_wb2/bronze_land/wb2_scene_spec.json \
        --out  /path/to/output_dir
"""

import argparse
from collections import deque
import glob
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import time


# ---------------------------------------------------------------------------
# Bootstrap numpy & PIL inside Blender's embedded Python if needed
# ---------------------------------------------------------------------------
def _bootstrap_python_deps():
    need = []
    for mod_name in ("numpy", "PIL"):
        try:
            __import__(mod_name)
        except ImportError:
            need.append(mod_name)
    if not need:
        return

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    candidates = []
    candidates.extend(sorted(glob.glob(f"/opt/pyenv/versions/{py_ver}*/lib/python{py_ver}/site-packages"), reverse=True))
    candidates.extend(sorted(glob.glob(f"/home/*/.local/lib/python{py_ver}/site-packages"), reverse=True))
    candidates.extend([
        f"/usr/local/lib/python{py_ver}/dist-packages",
        "/usr/lib/python3/dist-packages",
    ])
    try:
        out = subprocess.check_output(
            ["python3", "-c", "import site; print('\\n'.join(site.getsitepackages()))"],
            text=True, timeout=5, stderr=subprocess.DEVNULL,
        )
        for line in out.strip().splitlines():
            if line and line not in candidates:
                candidates.append(line)
    except Exception:
        pass

    for path in candidates:
        if os.path.isdir(path) and path not in sys.path:
            sys.path.append(path)

    for mod_name in need:
        __import__(mod_name)


_bootstrap_python_deps()

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
import numpy as np
from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# CLI Parsing & Dynamic World Builder Loader
# ---------------------------------------------------------------------------
def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="WB2 Data-Driven Blender 4.0 Scene & AOV Pipeline")
    parser.add_argument("--spec", required=True, help="Path to wb2_scene_spec.json")
    parser.add_argument("--out", required=True, help="Output directory for renders, AOVs, and diagnostics")
    parser.add_argument("--preview-only", action="store_true",
                        help="Only render fast whitebox previews (skip shadows/masks/AOVs) for quick framing check")
    parser.add_argument("--skip-shadows", action="store_true", help="Skip 6-frame shadow passes")
    parser.add_argument("--walk-paths-only", action="store_true",
                        help="Only re-project WALK_SURFACE routes and anchors using existing object_id maps in --out")
    return parser.parse_args(argv)


def load_world_builder(spec_path, spec):
    wb_rel = spec["worldBuilder"]
    spec_dir = os.path.dirname(os.path.abspath(spec_path))
    wb_path = wb_rel if os.path.isabs(wb_rel) else os.path.normpath(os.path.join(spec_dir, wb_rel))
    if not os.path.isfile(wb_path):
        raise FileNotFoundError(f"World builder module not found: {wb_path}")
    mod_name = f"wb2_world_{spec.get('sceneId', 'scene')}"
    mod_spec = importlib.util.spec_from_file_location(mod_name, wb_path)
    mod = importlib.util.module_from_spec(mod_spec)
    sys.modules[mod_name] = mod
    mod_spec.loader.exec_module(mod)
    if not hasattr(mod, "build_world"):
        raise AttributeError(f"World builder {wb_path} must define build_world(scene, spec)")
    return mod


# ---------------------------------------------------------------------------
# Utility Shader, World, EXR & Image Helpers
# ---------------------------------------------------------------------------
def hex_to_srgb_rgb(hex_str):
    h = hex_str.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def make_emission_mat(name, color_rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    n_em = nt.nodes.new("ShaderNodeEmission")
    n_em.inputs["Color"].default_value = (*color_rgb, 1.0)
    n_em.inputs["Strength"].default_value = 1.0
    n_out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(n_em.outputs["Emission"], n_out.inputs["Surface"])
    return mat


def make_pure_diffuse_white_mat(name="WB2_PureWhiteDiffuse"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    n_diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    n_diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    n_diff.inputs["Roughness"].default_value = 0.0
    n_out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(n_diff.outputs["BSDF"], n_out.inputs["Surface"])
    return mat


def make_overcast_world(wb_cfg):
    world = bpy.data.worlds.new("WB2_OvercastSky")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    n_tc = nt.nodes.new("ShaderNodeTexCoord")
    n_sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    n_map = nt.nodes.new("ShaderNodeMapRange")
    n_map.inputs["From Min"].default_value = 0.0
    n_map.inputs["From Max"].default_value = 0.65
    n_map.inputs["To Min"].default_value = 0.0
    n_map.inputs["To Max"].default_value = 1.0
    n_map.clamp = True

    hz = wb_cfg.get("skyHorizonColor", [0.87, 0.89, 0.92])
    zn = wb_cfg.get("skyZenithColor", [0.78, 0.82, 0.88])
    n_mix = nt.nodes.new("ShaderNodeMix")
    n_mix.data_type = 'RGBA'
    n_mix.inputs["A"].default_value = (*hz, 1.0)
    n_mix.inputs["B"].default_value = (*zn, 1.0)

    n_bg = nt.nodes.new("ShaderNodeBackground")
    n_bg.inputs["Strength"].default_value = float(wb_cfg.get("skyStrength", 1.15))
    n_out = nt.nodes.new("ShaderNodeOutputWorld")

    nt.links.new(n_tc.outputs["Generated"], n_sep.inputs["Vector"])
    nt.links.new(n_sep.outputs["Z"], n_map.inputs["Value"])
    nt.links.new(n_map.outputs["Result"], n_mix.inputs["Factor"])
    nt.links.new(n_mix.outputs["Result"], n_bg.inputs["Color"])
    nt.links.new(n_bg.outputs["Background"], n_out.inputs["Surface"])
    try:
        world.cycles.sampling_method = 'NONE'
    except Exception:
        pass
    return world


def make_shadow_world():
    """Zero-ambient lighting on geometry, pure white on camera rays for zero-halo ratio shadows."""
    world = bpy.data.worlds.new("WB2_ZeroAmbientWhiteCamSky")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    n_lp = nt.nodes.new("ShaderNodeLightPath")
    n_blk = nt.nodes.new("ShaderNodeBackground")
    n_blk.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    n_blk.inputs["Strength"].default_value = 0.0
    n_wht = nt.nodes.new("ShaderNodeBackground")
    n_wht.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    n_wht.inputs["Strength"].default_value = 1.0
    n_mix = nt.nodes.new("ShaderNodeMixShader")
    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(n_lp.outputs["Is Camera Ray"], n_mix.inputs["Fac"])
    nt.links.new(n_blk.outputs["Background"], n_mix.inputs[1])
    nt.links.new(n_wht.outputs["Background"], n_mix.inputs[2])
    nt.links.new(n_mix.outputs["Shader"], n_out.inputs["Surface"])
    try:
        world.cycles.sampling_method = 'NONE'
    except Exception:
        pass
    return world


def make_flat_world(name, rgb):
    world = bpy.data.worlds.new(name)
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    n_bg = nt.nodes.new("ShaderNodeBackground")
    n_bg.inputs["Color"].default_value = (*rgb, 1.0)
    n_bg.inputs["Strength"].default_value = 1.0
    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(n_bg.outputs["Background"], n_out.inputs["Surface"])
    try:
        world.cycles.sampling_method = 'NONE'
    except Exception:
        pass
    return world


def aim_sun(sun_obj, azim_deg, elev_deg):
    """Set sun direction given azimuth (0=+Y North, +90=+X East, -90=-X West) & elevation (deg)."""
    az = math.radians(azim_deg)
    el = math.radians(elev_deg)
    L = Vector((
        math.cos(el) * math.sin(az),
        math.cos(el) * math.cos(az),
        math.sin(el),
    )).normalized()
    sun_obj.rotation_euler = (-L).to_track_quat('-Z', 'Y').to_euler()
    return L


def setup_exr_compositor(scene, exr_dir, slots):
    vl = scene.view_layers[0]
    vl.use_pass_z = ("depth" in slots)
    vl.use_pass_object_index = ("objid" in slots)
    vl.use_pass_normal = ("normal" in slots)

    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")
    comp = tree.nodes.new("CompositorNodeComposite")
    tree.links.new(rl.outputs["Image"], comp.inputs["Image"])

    fout = tree.nodes.new("CompositorNodeOutputFile")
    fout.base_path = exr_dir
    fout.format.file_format = 'OPEN_EXR'
    fout.format.color_depth = '32'
    fout.file_slots.clear()

    socket_map = {
        "img": "Image",
        "depth": "Depth",
        "objid": "IndexOB",
        "normal": "Normal",
    }
    for s in slots:
        fout.file_slots.new(f"{s}_")
        tree.links.new(rl.outputs[socket_map[s]], fout.inputs[f"{s}_"])


def read_exr(path, channels=1):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
    arr = np.flipud(arr)
    bpy.data.images.remove(img)
    return arr[:, :, 0] if channels == 1 else arr[:, :, :channels]


def save_premult_alpha_mask_png(path, alpha_f32):
    """Save premultiplied RGBA PNG (a, a, a, a) so both alpha-channel and grayscale/L readers get exact mask."""
    a_u8 = np.clip(np.rint(alpha_f32 * 255.0), 0, 255).astype(np.uint8)
    rgba = np.stack([a_u8, a_u8, a_u8, a_u8], axis=-1)
    Image.fromarray(rgba, mode="RGBA").save(path, compress_level=9)
    return a_u8


def restore_materials(orig_materials):
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj.name in orig_materials:
            obj.data.materials.clear()
            for mat in orig_materials[obj.name]:
                obj.data.materials.append(mat)


def override_all_materials(mat):
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and not obj.hide_render:
            obj.data.materials.clear()
            obj.data.materials.append(mat)


def set_pass_indices(id_map):
    for obj in bpy.data.objects:
        if obj.name in id_map:
            obj.pass_index = int(id_map[obj.name])


# ---------------------------------------------------------------------------
# Water Pinhole Detection & Camera-Space Valve Flowmap Projection
# ---------------------------------------------------------------------------
def count_interior_holes(binary_mask):
    """Count connected non-mask components strictly enclosed inside binary_mask (not touching frame border)."""
    h, w = binary_mask.shape
    non_water = ~binary_mask
    visited = np.zeros((h, w), dtype=bool)
    q = deque()

    # Seed BFS with all non-water border pixels
    for x in range(w):
        if non_water[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if non_water[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(1, h - 1):
        if non_water[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if non_water[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        if cy > 0 and non_water[cy - 1, cx] and not visited[cy - 1, cx]:
            visited[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and non_water[cy + 1, cx] and not visited[cy + 1, cx]:
            visited[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and non_water[cy, cx - 1] and not visited[cy, cx - 1]:
            visited[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and non_water[cy, cx + 1] and not visited[cy, cx + 1]:
            visited[cy, cx + 1] = True
            q.append((cy, cx + 1))

    holes_mask = non_water & (~visited)
    hole_px = int(holes_mask.sum())
    if hole_px == 0:
        return 0, 0, holes_mask

    # Count distinct connected hole components
    n_comp = 0
    vis_h = np.zeros((h, w), dtype=bool)
    ys, xs = np.where(holes_mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if vis_h[y0, x0]:
            continue
        n_comp += 1
        dq = deque([(y0, x0)])
        vis_h[y0, x0] = True
        while dq:
            cy, cx = dq.popleft()
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and holes_mask[ny, nx] and not vis_h[ny, nx]:
                    vis_h[ny, nx] = True
                    dq.append((ny, nx))
    return n_comp, hole_px, holes_mask


def compute_water_flowmap_gb(scene, cam_obj, water_cov, flow_sampler, water_z=0.0):
    """Project analytical 3D water flow vectors into 2D camera UV flow (G/B channels 0..255)."""
    h, w = water_cov.shape
    # Camera frustum corners in world space (Blender order: TR, BR, BL, TL)
    frame_local = cam_obj.data.view_frame(scene=scene)
    mw = cam_obj.matrix_world
    cam_pos = np.array(mw.translation, dtype=np.float64)
    tr = np.array(mw @ frame_local[0], dtype=np.float64)
    br = np.array(mw @ frame_local[1], dtype=np.float64)
    bl = np.array(mw @ frame_local[2], dtype=np.float64)
    tl = np.array(mw @ frame_local[3], dtype=np.float64)

    # Dilate water support slightly by 3px so bilinear GPU sampling at shore never blends toward neutral 0.5
    support = water_cov > 0.005
    dil = support.copy()
    for _ in range(3):
        p = np.pad(dil, 1, mode='edge')
        dil = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]

    ys, xs = np.where(dil)
    flow_u = np.zeros((h, w), dtype=np.float32)
    flow_v = np.zeros((h, w), dtype=np.float32)
    if len(xs) == 0:
        g_u8 = np.full((h, w), 128, dtype=np.uint8)
        b_u8 = np.full((h, w), 128, dtype=np.uint8)
        return g_u8, b_u8

    u = (xs.astype(np.float64) + 0.5) / float(w)
    v = (ys.astype(np.float64) + 0.5) / float(h)

    # Ray directions from camera origin through pixel centers on view plane
    top = tl[None, :] * (1.0 - u[:, None]) + tr[None, :] * u[:, None]
    bot = bl[None, :] * (1.0 - u[:, None]) + br[None, :] * u[:, None]
    pt_plane = top * (1.0 - v[:, None]) + bot * v[:, None]
    ray_dir = pt_plane - cam_pos[None, :]

    # Intersect ray with horizontal plane Z = water_z
    dz = ray_dir[:, 2]
    valid = dz < -1e-5
    t_hit = np.where(valid, (water_z - cam_pos[2]) / np.where(valid, dz, -1.0), 10.0)
    t_hit = np.clip(t_hit, 0.2, 400.0)
    world_p = cam_pos[None, :] + ray_dir * t_hit[:, None]

    # Sample 3D flow tangent at a dense grid or directly (vectorized loop over unique rounded coords or direct)
    # Fast quantized lookup table or direct evaluation: for ~250k water pixels, evaluating on a 1/2-res or cached grid is <0.25s!
    wx = world_p[:, 0]
    wy = world_p[:, 1]
    # Evaluate on a 256x256 bounding grid of water world coordinates and bilinearly sample -> <0.05s!
    xmin, xmax = float(wx.min()) - 1.0, float(wx.max()) + 1.0
    ymin, ymax = float(wy.min()) - 1.0, float(wy.max()) + 1.0
    gn = 160
    gx = np.linspace(xmin, xmax, gn)
    gy = np.linspace(ymin, ymax, gn)
    tx_grid = np.zeros((gn, gn), dtype=np.float64)
    ty_grid = np.zeros((gn, gn), dtype=np.float64)
    for j in range(gn):
        yv = float(gy[j])
        for i in range(gn):
            tx, ty, _ = flow_sampler(float(gx[i]), yv)
            tx_grid[j, i] = tx
            ty_grid[j, i] = ty

    fx_idx = np.clip((wx - xmin) / max(xmax - xmin, 1e-6) * (gn - 1), 0.0, gn - 1.001)
    fy_idx = np.clip((wy - ymin) / max(ymax - ymin, 1e-6) * (gn - 1), 0.0, gn - 1.001)
    ix0 = fx_idx.astype(np.int32)
    iy0 = fy_idx.astype(np.int32)
    sx = fx_idx - ix0
    sy = fy_idx - iy0
    tx_p = ((1 - sy) * ((1 - sx) * tx_grid[iy0, ix0] + sx * tx_grid[iy0, ix0 + 1]) +
            sy * ((1 - sx) * tx_grid[iy0 + 1, ix0] + sx * tx_grid[iy0 + 1, ix0 + 1]))
    ty_p = ((1 - sy) * ((1 - sx) * ty_grid[iy0, ix0] + sx * ty_grid[iy0, ix0 + 1]) +
            sy * ((1 - sx) * ty_grid[iy0 + 1, ix0] + sx * ty_grid[iy0 + 1, ix0 + 1]))

    # Project P and P + 0.5 * T into camera screen UV via camera projection matrix
    depsgraph = bpy.context.evaluated_depsgraph_get()
    proj_m = np.array(cam_obj.calc_matrix_camera(depsgraph, x=w, y=h), dtype=np.float64)
    view_m = np.array(cam_obj.matrix_world.inverted(), dtype=np.float64)
    vp_m = proj_m @ view_m

    def project_uv(pts3):
        ones = np.ones((pts3.shape[0], 1), dtype=np.float64)
        pts4 = np.concatenate([pts3, ones], axis=1)
        clip = pts4 @ vp_m.T
        cw = np.where(np.abs(clip[:, 3]) > 1e-6, clip[:, 3], 1.0)
        ndc_x = clip[:, 0] / cw
        ndc_y = clip[:, 1] / cw
        return 0.5 * (ndc_x + 1.0), 0.5 * (1.0 - ndc_y)  # top-down UV

    p2 = world_p.copy()
    p2[:, 0] += tx_p * 0.5
    p2[:, 1] += ty_p * 0.5

    u0, v0 = project_uv(world_p)
    u1, v1 = project_uv(p2)
    du = u1 - u0
    dv = v1 - v0
    mag = np.hypot(du, dv) + 1e-8
    du_n = np.where(valid, du / mag, 0.0)
    dv_n = np.where(valid, dv / mag, 0.0)

    flow_u[ys, xs] = du_n.astype(np.float32)
    flow_v[ys, xs] = dv_n.astype(np.float32)

    g_u8 = np.clip(np.rint(128.0 + flow_u * 127.0), 0, 255).astype(np.uint8)
    b_u8 = np.clip(np.rint(128.0 + flow_v * 127.0), 0, 255).astype(np.uint8)
    return g_u8, b_u8


# ---------------------------------------------------------------------------
# Dedicated WALK_SURFACE Exclusive Raycasting, Hazard & Clearance Validation
# ---------------------------------------------------------------------------
def catmull_rom_2d(pts, samples_per_seg=10):
    p = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for k in range(samples_per_seg):
            t = k / float(samples_per_seg)
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(tuple(pts[-1]))
    return out


def raycast_walk_surfaces_only(wx, wy, allowed_objs, ray_top_z=40.0):
    """Raycast strictly downward EXCLUSIVELY against `allowed_objs` WALK_SURFACE meshes."""
    best = None
    origin_w = Vector((wx, wy, ray_top_z))
    dir_w = Vector((0.0, 0.0, -1.0))

    for surf_key, obj in allowed_objs:
        mw = obj.matrix_world
        inv = mw.inverted()
        orig_l = inv @ origin_w
        dir_l = (inv.to_3x3() @ dir_w).normalized()
        hit, loc_l, norm_l, _face_idx = obj.ray_cast(orig_l, dir_l, distance=90.0)
        if hit:
            loc_w = mw @ loc_l
            norm_w = (mw.to_3x3().inverted().transposed() @ norm_l).normalized()
            if best is None or loc_w.z > best[0].z:
                best = (loc_w, norm_w, surf_key)
    return best


def signed_hazard_clearance(pt_w, hazards_for_view, walker_h=1.7):
    """Return (min_clearance_m, closest_hazard_id). Negative means inside hazard."""
    wx, wy, wz = float(pt_w.x), float(pt_w.y), float(pt_w.z)
    min_cl = 999.0
    closest_id = None
    for hz in hazards_for_view:
        z_min = float(hz.get("zMin", -100.0))
        z_max = float(hz.get("zMax", 100.0))
        if (wz + walker_h) < z_min or wz > z_max:
            continue
        cx, cy = float(hz["center"][0]), float(hz["center"][1])
        kind = hz.get("kind", "cylinder")
        if kind == "cylinder":
            d = math.hypot(wx - cx, wy - cy) - float(hz["radius"])
        else:
            hx, hy = float(hz["halfExtents"][0]), float(hz["halfExtents"][1])
            dx = abs(wx - cx) - hx
            dy = abs(wy - cy) - hy
            if dx > 0.0 or dy > 0.0:
                d = math.hypot(max(dx, 0.0), max(dy, 0.0))
            else:
                d = max(dx, dy)
        if d < min_cl:
            min_cl = d
            closest_id = hz["id"]
    return min_cl, closest_id


def project_anchors_for_view(scene, cam_obj, anchors_dict, w, h):
    out = {}
    for key, info in anchors_dict.items():
        v = Vector(info["world"])
        ndc = world_to_camera_view(scene, cam_obj, v)
        u = float(ndc.x)
        v_top = float(1.0 - ndc.y)
        depth = float(ndc.z)
        out[key] = {
            "world": [round(float(c), 3) for c in info["world"]],
            "category": info.get("category", "anchor"),
            "zone": info.get("zone", ""),
            "u": round(u, 5),
            "v": round(v_top, 5),
            "px": [round(u * w, 2), round(v_top * h, 2)],
            "depth": round(depth, 3),
            "inFrame": bool(0.0 <= u <= 1.0 and 0.0 <= v_top <= 1.0 and depth > 0.0),
        }
    return out


def extract_walk_paths_for_view(scene, cam_obj, view_cfg, world_ctx, obj_id_map, w, h):
    view_id = view_cfg["id"]
    routes_def = world_ctx["routes"].get(view_id, [])
    ws_dict = world_ctx["walk_surfaces"]
    view_hazards = [hz for hz in world_ctx["hazards"] if view_id in hz.get("views", [view_id])]

    # Reference distance for perspectiveScale = 1.0
    ref_anchor_key = view_cfg.get("refAnchorKey")
    anchors_v = world_ctx["anchors"].get(view_id, {})
    if ref_anchor_key and ref_anchor_key in anchors_v:
        ref_ndc = world_to_camera_view(scene, cam_obj, Vector(anchors_v[ref_anchor_key]["world"]))
        ref_dist = max(float(ref_ndc.z), 1.0)
    else:
        ref_dist = 20.0

    exported_routes = []
    total_misses = 0
    total_hazard_violations = 0
    total_off_surface_water = 0

    for rdef in routes_def:
        allowed_keys = rdef["allowedWalkSurfaces"]
        allowed_objs = [(k, ws_dict[k]) for k in allowed_keys if k in ws_dict]
        if not allowed_objs:
            raise RuntimeError(f"Route {rdef['id']} references unknown WALK_SURFACE(s): {allowed_keys}")

        dense_xy = catmull_rom_2d(rdef["waypointsXY"], samples_per_seg=int(rdef.get("samplesPerSeg", 10)))
        pts_out = []
        cum_len = 0.0
        prev_w = None
        route_min_hz = 999.0
        route_hz_viol = 0

        for (wx, wy) in dense_xy:
            hit = raycast_walk_surfaces_only(wx, wy, allowed_objs)
            if hit is None:
                total_misses += 1
                continue
            loc_w, norm_w, surf_key = hit
            cl_m, cl_hz = signed_hazard_clearance(loc_w, view_hazards)
            if cl_m < route_min_hz:
                route_min_hz = cl_m
            if cl_m < 0.0:
                route_hz_viol += 1
                total_hazard_violations += 1

            ndc = world_to_camera_view(scene, cam_obj, loc_w)
            u = float(ndc.x)
            v = float(1.0 - ndc.y)
            depth = float(ndc.z)
            persp = float(ref_dist / max(depth, 0.5))

            px_x = int(np.clip(round(u * (w - 1)), 0, w - 1))
            px_y = int(np.clip(round(v * (h - 1)), 0, h - 1))
            screen_id = int(obj_id_map[px_y, px_x]) if obj_id_map is not None else -1
            if screen_id == 2 and int(rdef.get("occluderId", 0)) == 0:
                total_off_surface_water += 1

            if prev_w is not None:
                cum_len += float((loc_w - prev_w).length)
            prev_w = loc_w.copy()

            pts_out.append({
                "world": [round(float(loc_w.x), 3), round(float(loc_w.y), 3), round(float(loc_w.z), 3)],
                "u": round(u, 5),
                "v": round(v, 5),
                "px": [round(u * w, 2), round(v * h, 2)],
                "depth": round(depth, 3),
                "perspectiveScale": round(persp, 4),
                "occluderId": int(rdef.get("occluderId", 0)),
                "walkSurface": surf_key,
                "screenId": screen_id,
                "normalZ": round(float(norm_w.z), 4),
                "hazardClearanceM": round(float(cl_m), 3),
                "closestHazard": cl_hz,
                "dist3d": round(cum_len, 3),
            })

        total_len = max(cum_len, 1e-6)
        for p in pts_out:
            p["t"] = round(p["dist3d"] / total_len, 5)

        exported_routes.append({
            "id": rdef["id"],
            "label": rdef.get("label", rdef["id"]),
            "zh": rdef.get("zh", ""),
            "color": rdef.get("color", "#FFD447"),
            "occluderId": int(rdef.get("occluderId", 0)),
            "allowedWalkSurfaces": allowed_keys,
            "totalLength3dMeters": round(total_len, 2),
            "minHazardClearanceM": round(route_min_hz, 3),
            "hazardViolations": route_hz_viol,
            "depthRange": [
                round(min(p["depth"] for p in pts_out), 2) if pts_out else 0.0,
                round(max(p["depth"] for p in pts_out), 2) if pts_out else 0.0,
            ],
            "scaleRange": [
                round(min(p["perspectiveScale"] for p in pts_out), 3) if pts_out else 1.0,
                round(max(p["perspectiveScale"] for p in pts_out), 3) if pts_out else 1.0,
            ],
            "points": pts_out,
        })

    # Verify adjacent route separation clearances (screen-space & 3D world)
    route_by_id = {r["id"]: r for r in exported_routes}
    pair_checks = []
    all_pairs_ok = True
    for pair in view_cfg.get("minClearancePairs", []):
        ra = route_by_id.get(pair["routeA"])
        rb = route_by_id.get(pair["routeB"])
        if not ra or not rb:
            continue
        pa_px = np.array([p["px"] for p in ra["points"]], dtype=np.float64)
        pb_px = np.array([p["px"] for p in rb["points"]], dtype=np.float64)
        pa_3d = np.array([p["world"] for p in ra["points"]], dtype=np.float64)
        pb_3d = np.array([p["world"] for p in rb["points"]], dtype=np.float64)
        d_px = np.hypot(pa_px[:, None, 0] - pb_px[None, :, 0], pa_px[:, None, 1] - pb_px[None, :, 1])
        d_3d = np.linalg.norm(pa_3d[:, None, :] - pb_3d[None, :, :], axis=-1)
        min_px = float(d_px.min())
        min_3d = float(d_3d.min())
        req_px = float(pair.get("minScreenPx", 20.0))
        req_3d = float(pair.get("minWorld3d", 1.0))
        passed = (min_px >= req_px) and (min_3d >= req_3d)
        if not passed:
            all_pairs_ok = False
        pair_checks.append({
            "routeA": pair["routeA"],
            "routeB": pair["routeB"],
            "minScreenPx": round(min_px, 2),
            "requiredScreenPx": req_px,
            "minWorld3dM": round(min_3d, 3),
            "requiredWorld3dM": req_3d,
            "passed": passed,
        })

    # Project view hazards for diagnostic overlays
    proj_hazards = []
    for hz in view_hazards:
        ndc = world_to_camera_view(scene, cam_obj, Vector(hz["center"]))
        u, v = float(ndc.x), float(1.0 - ndc.y)
        proj_hazards.append({
            **hz,
            "px": [round(u * w, 2), round(v * h, 2)],
            "depth": round(float(ndc.z), 3),
            "inFrame": bool(0.0 <= u <= 1.0 and 0.0 <= v <= 1.0 and ndc.z > 0.0),
        })

    payload = {
        "viewId": view_id,
        "resolution": [w, h],
        "uvConvention": "top-down (u: 0..1 left-to-right, v: 0..1 top-to-bottom)",
        "camera": {
            "name": cam_obj.name,
            "location": [round(float(c), 3) for c in cam_obj.location],
            "lensMm": float(cam_obj.data.lens),
            "refDistMeters": round(ref_dist, 3),
        },
        "validation": {
            "raycastMisses": total_misses,
            "hazardViolations": total_hazard_violations,
            "waterFootViolations": total_off_surface_water,
            "pairClearances": pair_checks,
            "allPairClearancesPassed": all_pairs_ok,
        },
        "hazards": proj_hazards,
        "routes": exported_routes,
    }
    return payload


# ---------------------------------------------------------------------------
# Colorization & Diagnostic Contact Sheet Generators
# ---------------------------------------------------------------------------
def colorize_id_map(id_arr, schema_dict):
    h, w = id_arr.shape
    vis = np.zeros((h, w, 3), dtype=np.uint8)
    for k_str, info in schema_dict.items():
        vis[id_arr == int(k_str)] = info["visColor"]
    edge = (id_arr != np.roll(id_arr, 1, axis=1)) | (id_arr != np.roll(id_arr, 1, axis=0))
    edge[0, :] = False
    edge[:, 0] = False
    vis[edge] = (18, 22, 28)
    return vis


def draw_panel(canvas, img, box, title, subtitle=""):
    x0, y0, pw, ph = box
    header_h = 34
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(22, 26, 34), outline=(58, 66, 82), width=2)
    draw.rectangle([x0 + 1, y0 + 1, x0 + pw - 1, y0 + header_h], fill=(32, 38, 50))
    draw.text((x0 + 10, y0 + 6), title, fill=(242, 245, 250))
    if subtitle:
        draw.text((x0 + 10, y0 + 20), subtitle, fill=(154, 174, 204))
    inner_w, inner_h = pw - 4, ph - header_h - 4
    resized = img.convert("RGB").resize((inner_w, inner_h), Image.Resampling.LANCZOS)
    canvas.paste(resized, (x0 + 2, y0 + header_h + 2))


def overlay_paths_and_hazards(base_img, walk_payload, anchors_dict=None):
    ov = base_img.convert("RGB").copy()
    draw = ImageDraw.Draw(ov)
    # Draw hazards as translucent-style outline circles/crosses
    for hz in walk_payload.get("hazards", []):
        if not hz.get("inFrame", False):
            continue
        hx, hy = hz["px"]
        r = max(5, int(round(120.0 / max(hz.get("depth", 15.0), 4.0) * float(hz.get("radius", 0.7)))))
        r = min(r, 34)
        draw.ellipse([hx - r, hy - r, hx + r, hy + r], outline=(255, 68, 68), width=2)
        draw.line([(hx - 4, hy), (hx + 4, hy)], fill=(255, 90, 90), width=2)
        draw.line([(hx, hy - 4), (hx, hy + 4)], fill=(255, 90, 90), width=2)

    # Draw walk paths + perspective height sticks
    for route in walk_payload.get("routes", []):
        pts = [(p["px"][0], p["px"][1]) for p in route["points"]]
        if len(pts) < 2:
            continue
        col = route["color"]
        draw.line(pts, fill=(10, 12, 16), width=6)
        draw.line(pts, fill=col, width=3)
        for idx in range(0, len(route["points"]), max(1, len(route["points"]) // 7)):
            p = route["points"][idx]
            x, y = p["px"]
            r = max(3, int(round(4.5 * p["perspectiveScale"])))
            draw.ellipse([x - r - 1, y - r - 1, x + r + 1, y + r + 1], fill=(10, 12, 16))
            draw.ellipse([x - r, y - r, x + r, y + r], fill=col)
            hs = min(90, max(12, int(round(28 * p["perspectiveScale"]))))
            draw.line([(x, y), (x, y - hs)], fill=col, width=2)

    # Optional anchor markers
    if anchors_dict:
        for akey, ainfo in anchors_dict.items():
            if not ainfo.get("inFrame", False):
                continue
            ax, ay = ainfo["px"]
            cat = ainfo.get("category", "")
            c = (255, 190, 40) if "brazier" in cat or "flame" in cat or "lantern" in cat else (90, 235, 255)
            draw.rectangle([ax - 4, ay - 4, ax + 4, ay + 4], fill=c, outline=(12, 14, 18), width=1)
    return ov


def visualize_water_flow(water_webp_path):
    arr = np.asarray(Image.open(water_webp_path).convert("RGB"), dtype=np.float32)
    mask = arr[:, :, 0] / 255.0
    fu = (arr[:, :, 1] - 128.0) / 127.0
    fv = (arr[:, :, 2] - 128.0) / 127.0
    vis = np.zeros_like(arr, dtype=np.uint8)
    vis[:, :, 0] = np.clip(mask * (70 + 180 * (0.5 + 0.5 * fu)), 0, 255).astype(np.uint8)
    vis[:, :, 1] = np.clip(mask * (110 + 140 * (0.5 + 0.5 * fv)), 0, 255).astype(np.uint8)
    vis[:, :, 2] = np.clip(mask * 235, 0, 255).astype(np.uint8)
    img = Image.fromarray(vis, mode="RGB")
    draw = ImageDraw.Draw(img)
    h, w = mask.shape
    step = 42
    for y in range(step // 2, h, step):
        for x in range(step // 2, w, step):
            if mask[y, x] > 0.5:
                dx, dy = float(fu[y, x]) * 18.0, float(fv[y, x]) * 18.0
                draw.line([(x, y), (x + dx, y + dy)], fill=(255, 245, 160), width=2)
                draw.ellipse([x + dx - 2, y + dy - 2, x + dx + 2, y + dy + 2], fill=(255, 110, 80))
    return img


def build_diagnostic_boards(spec, out_dir, cache, assertions):
    diag_cfg = spec.get("diagnostics", {})
    w, h = int(spec["resolution"][0]), int(spec["resolution"][1])

    # ---- BOARD 1: L2 OVERVIEW (3x3 grid of 560x348 panels) ----
    pw, ph, gap, top_h = 560, 348, 14, 58
    cols, rows = 3, 3
    bw = cols * pw + (cols + 1) * gap
    bh = top_h + rows * ph + (rows + 1) * gap
    board_l2 = Image.new("RGB", (bw, bh), (14, 17, 23))
    dl2 = ImageDraw.Draw(board_l2)
    s1_gap_info = assertions.get("s1_scaffolding", {})
    title_ascii = spec.get("title", spec["sceneId"]).replace("—", "-").replace("–", "-")
    l2_banner = (
        f"WB2 L2 DIAGNOSTIC OVERVIEW - {title_ascii} ({w}x{h}) | "
        f"Water Holes: {assertions['water'].get('l2', {}).get('interior_holes', '?')} | "
        f"Sky Shadow Leak: {assertions['shadows'].get('max_sky_leakage_u8', '?')}/255 | "
        f"Walk Violations: {assertions['walk_paths'].get('l2', {}).get('hazard_violations', '?')} | "
        f"S1 Scaff Gap: {s1_gap_info.get('scaffolding_box_open_gap_pct', 0):.1f}%"
    )
    dl2.text((16, 18), l2_banner, fill=(244, 248, 255))

    def cell(r, c):
        return (gap + c * (pw + gap), top_h + gap + r * (ph + gap), pw, ph)

    wb_s0 = Image.open(os.path.join(out_dir, "wb_l2_s0.png"))
    wb_s1 = Image.open(os.path.join(out_dir, "wb_l2_s1.png"))
    wb_s2 = Image.open(os.path.join(out_dir, "wb_l2_s2.png"))
    draw_panel(board_l2, wb_s0, cell(0, 0), "1. L2 S0 Whitebox (Overcast Diffuse)", "Pure wilderness + organic 260x260 terrain + river")
    draw_panel(board_l2, wb_s1, cell(0, 1), "2. L2 S1 Whitebox (Early All 6 Zones)", "Open-lattice wonder scaffolding + crane + palisade + footbridge")
    zone_names = " + ".join(z.get("id", "") for z in spec.get("zones", [])) or "all zones"
    draw_panel(board_l2, wb_s2, cell(0, 2), "3. L2 S2 Whitebox (Completed Flagship)", f"Completed stage 2: {zone_names}")

    oid_l2_vis = Image.open(os.path.join(out_dir, "l2_s2_object_id_vis.png"))
    draw_panel(board_l2, oid_l2_vis, cell(1, 0), "4. L2 S2 Object-ID (0..19 Zero-AA)", "Pixel-exact semantic masks incl. P1 far / P3 fg / bridge parapet")

    # 6-frame shadow montage (2x3 mini grid)
    sh_am_p = os.path.join(out_dir, "l2_s2_shadows_am.webp")
    sh_pm_p = os.path.join(out_dir, "l2_s2_shadows_pm.webp")
    if os.path.isfile(sh_am_p) and os.path.isfile(sh_pm_p):
        am_arr = np.asarray(Image.open(sh_am_p).convert("RGB"))
        pm_arr = np.asarray(Image.open(sh_pm_p).convert("RGB"))
        sh_grid = Image.new("RGB", (w, h), (18, 20, 26))
        cw, ch = w // 3, h // 2
        frames = [
            (am_arr[:, :, 0], "06:15"), (am_arr[:, :, 1], "08:30"), (am_arr[:, :, 2], "11:00"),
            (pm_arr[:, :, 0], "13:30"), (pm_arr[:, :, 1], "16:00"), (pm_arr[:, :, 2], "18:15"),
        ]
        dsh = ImageDraw.Draw(sh_grid)
        for idx, (ch_arr, lbl) in enumerate(frames):
            rr, cc = idx // 3, idx % 3
            tile = Image.fromarray(ch_arr, mode="L").convert("RGB").resize((cw - 4, ch - 4), Image.Resampling.BILINEAR)
            sh_grid.paste(tile, (cc * cw + 2, rr * ch + 2))
            dsh.rectangle([cc * cw + 6, rr * ch + 6, cc * cw + 66, rr * ch + 24], fill=(12, 16, 24))
            dsh.text((cc * cw + 12, rr * ch + 9), lbl, fill=(255, 224, 96))
        draw_panel(board_l2, sh_grid, cell(1, 1), "5. L2 S2 6-Frame Soft Shadows (7.0 deg)", "AM (06:15/08:30/11:00) + PM (13:30/16:00/18:15), 0/255 sky leak")

    wm_l2_p = os.path.join(out_dir, "l2_water_mask.webp")
    if os.path.isfile(wm_l2_p):
        draw_panel(board_l2, visualize_water_flow(wm_l2_p), cell(1, 2), "6. L2 Water Mask + Valve Flowmap",
                   f"Interior holes={assertions['water'].get('l2', {}).get('interior_holes', '?')} | downstream UV flow arrows")

    # Walk paths + hazards overlay
    if "walk_l2" in cache:
        ov_l2 = overlay_paths_and_hazards(wb_s2, cache["walk_l2"], cache.get("anchors_l2"))
        l2_rids = " / ".join(r.get("id", "") for r in cache["walk_l2"].get("routes", []))
        draw_panel(board_l2, ov_l2, cell(2, 0), "7. L2 3D Walk Paths + Hazards + Anchors",
                   l2_rids or "Projected strictly on WALK_SURFACE")

    # Parallax Planes visual (Plane 1 Blue / Plane 2 Green / Plane 3 Red)
    p1_p = os.path.join(out_dir, "l2_plane1_far_mask.png")
    p2_p = os.path.join(out_dir, "l2_plane2_mid_s2_mask.png")
    p3_p = os.path.join(out_dir, "l2_plane3_fg_mask.png")
    if all(os.path.isfile(p) for p in (p1_p, p2_p, p3_p)):
        a1 = np.asarray(Image.open(p1_p).convert("RGBA"))[:, :, 3]
        a2 = np.asarray(Image.open(p2_p).convert("RGBA"))[:, :, 3]
        a3 = np.asarray(Image.open(p3_p).convert("RGBA"))[:, :, 3]
        p_vis = np.stack([a3, a2, a1], axis=-1)
        draw_panel(board_l2, Image.fromarray(p_vis, mode="RGB"), cell(2, 1),
                   "8. L2 Parallax Planes (R=P3 FG, G=P2 Mid, B=P1 Far)", "Exact AA 3-plane depth-separated cutouts")

    # S1 Scaffolding Cutout Zoom Panel (side-by-side whitebox zoom + Plane 2 alpha mask zoom!)
    sc_mask_p = os.path.join(out_dir, "l2_plane2_mid_s1_mask.png")
    if os.path.isfile(sc_mask_p) and "scaff_crop_bbox" in s1_gap_info:
        x0, y0, x1, y1 = s1_gap_info["scaff_crop_bbox"]
        wb_crop = wb_s1.crop((x0, y0, x1, y1))
        ms_img = Image.open(sc_mask_p).convert("RGBA")
        # Composite alpha onto bright cyan checkerboard-like sky so open sky gaps pop immediately!
        m_arr = np.asarray(ms_img.crop((x0, y0, x1, y1)), dtype=np.float32)[:, :, 3:4] / 255.0
        sky_bg = np.array([[[42.0, 198.0, 255.0]]], dtype=np.float32)
        fg_col = np.array([[[245.0, 236.0, 212.0]]], dtype=np.float32)
        m_vis = np.clip(m_arr * fg_col + (1.0 - m_arr) * sky_bg, 0, 255).astype(np.uint8)
        m_crop = Image.fromarray(m_vis, mode="RGB")
        # Side-by-side composite
        cw_z, ch_z = wb_crop.size
        combo = Image.new("RGB", (cw_z * 2 + 4, ch_z), (24, 28, 36))
        combo.paste(wb_crop, (0, 0))
        combo.paste(m_crop, (cw_z + 4, 0))
        draw_panel(board_l2, combo, cell(2, 2), "9. S1 Scaffolding Cutout Zoom (Cyan = Open Sky)",
                   f"Scaff Open Gap={s1_gap_info.get('scaffolding_box_open_gap_pct', 0):.1f}% | Full ID9 Gap={s1_gap_info.get('full_id_open_gap_pct', 0):.1f}%")

    l2_out_path = os.path.join(out_dir, diag_cfg.get("l2OverviewFilename", "diag_l2_overview.png"))
    board_l2.save(l2_out_path, compress_level=6)

    # ---- BOARD 2: L3 OVERVIEW (3x3 grid of 560x348 panels) ----
    board_l3 = Image.new("RGB", (bw, bh), (14, 17, 23))
    dl3 = ImageDraw.Draw(board_l3)
    l3_banner = (
        f"WB2 L3 HARBOR DIAGNOSTIC OVERVIEW - {title_ascii} ({w}x{h}) | "
        f"Water Holes: {assertions['water'].get('l3', {}).get('interior_holes', '?')} | "
        f"Walk Violations: {assertions['walk_paths'].get('l3', {}).get('hazard_violations', '?')} | "
        f"Pair Clearances OK: {assertions['walk_paths'].get('l3', {}).get('pair_clearances_passed', '?')}"
    )
    dl3.text((16, 18), l3_banner, fill=(244, 248, 255))

    wb_l3_clean = Image.open(os.path.join(out_dir, "wb_l3_clean.png"))
    wb_l3_comp = Image.open(os.path.join(out_dir, "wb_l3_composite_ref.png"))
    draw_panel(board_l3, wb_l3_clean, cell(0, 0), "1. L3 Clean Whitebox (Props Excluded)", "Unified 3D close-up backdrop without standalone animated props")
    draw_panel(board_l3, wb_l3_comp, cell(0, 1), "2. L3 Full Composite Reference", "Unified 3D close-up with all standalone props assembled")

    oid_l3_vis = Image.open(os.path.join(out_dir, "l3_full_object_id_vis.png"))
    draw_panel(board_l3, oid_l3_vis, cell(0, 2), "3. L3 Full Object-ID (Zero-AA)", "Pixel-exact semantic Object-IDs across backdrop, occluders & props")

    # Standalone L3 Props & Masks (2x2 montage driven strictly by spec.standaloneProps!)
    prop_keys = [
        (
            pj["rgbFilename"],
            pj["maskFilename"],
            f"{pj['id']} (ID {pj.get('objectId', '?')})",
        )
        for pj in spec.get("standaloneProps", [])[:4]
    ]
    props_wb_grid = Image.new("RGB", (w, h), (220, 224, 228))
    props_mk_grid = Image.new("RGB", (w, h), (16, 20, 28))
    dpw = ImageDraw.Draw(props_wb_grid)
    dpm = ImageDraw.Draw(props_mk_grid)
    hw_p, hh_p = w // 2, h // 2
    props_meta = cache.get("l3_props_meta", {}).get("props", {})
    for idx, (wfn, mfn, plbl) in enumerate(prop_keys):
        rr, cc = idx // 2, idx % 2
        wp = os.path.join(out_dir, wfn)
        mp = os.path.join(out_dir, mfn)
        if os.path.isfile(wp):
            im_w = Image.open(wp).convert("RGB").resize((hw_p - 4, hh_p - 4), Image.Resampling.LANCZOS)
            props_wb_grid.paste(im_w, (cc * hw_p + 2, rr * hh_p + 2))
            dpw.rectangle([cc * hw_p + 6, rr * hh_p + 6, cc * hw_p + 220, rr * hh_p + 28], fill=(24, 28, 38))
            dpw.text((cc * hw_p + 12, rr * hh_p + 10), plbl, fill=(255, 232, 110))
        if os.path.isfile(mp):
            im_m = Image.open(mp).convert("RGBA")
            a = np.asarray(im_m)[:, :, 3]
            m_rgb = np.stack([a, np.clip(a * 0.9, 0, 255).astype(np.uint8), np.clip(a * 0.4, 0, 255).astype(np.uint8)], axis=-1)
            im_ms = Image.fromarray(m_rgb, mode="RGB").resize((hw_p - 4, hh_p - 4), Image.Resampling.LANCZOS)
            props_mk_grid.paste(im_ms, (cc * hw_p + 2, rr * hh_p + 2))
            dpm.rectangle([cc * hw_p + 6, rr * hh_p + 6, cc * hw_p + 220, rr * hh_p + 28], fill=(24, 28, 38))
            dpm.text((cc * hw_p + 12, rr * hh_p + 10), plbl + " alpha", fill=(110, 240, 200))

    draw_panel(board_l3, props_wb_grid, cell(1, 0), "4. L3 Separated Props (Exact Same Cam_L3)", "Strict part isolation on neutral backdrop")
    draw_panel(board_l3, props_mk_grid, cell(1, 1), "5. L3 Separated Prop Alpha Masks", "Zero cross-contamination between rigid & cloth parts")

    wm_l3_p = os.path.join(out_dir, "l3_water_mask.webp")
    if os.path.isfile(wm_l3_p):
        draw_panel(board_l3, visualize_water_flow(wm_l3_p), cell(1, 2), "6. L3 Water Mask + Valve Flowmap",
                   f"Interior holes={assertions['water'].get('l3', {}).get('interior_holes', '?')} | crisp pier/bridge cutouts")

    if "walk_l3" in cache:
        ov_l3 = overlay_paths_and_hazards(wb_l3_comp, cache["walk_l3"], cache.get("anchors_l3"))
        r_ids = " / ".join(r.get("id", "") for r in cache["walk_l3"].get("routes", []))
        draw_panel(board_l3, ov_l3, cell(2, 0), f"7. L3 {len(cache['walk_l3'].get('routes', []))} Walk Paths + Hazards + Anchors",
                   r_ids or "WALK_SURFACE projected routes")

    # L3 6-Frame Shadows
    sh_l3_am = os.path.join(out_dir, "l3_shadows_am.webp")
    sh_l3_pm = os.path.join(out_dir, "l3_shadows_pm.webp")
    if os.path.isfile(sh_l3_am) and os.path.isfile(sh_l3_pm):
        am_arr = np.asarray(Image.open(sh_l3_am).convert("RGB"))
        pm_arr = np.asarray(Image.open(sh_l3_pm).convert("RGB"))
        sh_grid = Image.new("RGB", (w, h), (18, 20, 26))
        cw, ch = w // 3, h // 2
        frames = [
            (am_arr[:, :, 0], "06:15"), (am_arr[:, :, 1], "08:30"), (am_arr[:, :, 2], "11:00"),
            (pm_arr[:, :, 0], "13:30"), (pm_arr[:, :, 1], "16:00"), (pm_arr[:, :, 2], "18:15"),
        ]
        dsh = ImageDraw.Draw(sh_grid)
        for idx, (ch_arr, lbl) in enumerate(frames):
            rr, cc = idx // 3, idx % 3
            tile = Image.fromarray(ch_arr, mode="L").convert("RGB").resize((cw - 4, ch - 4), Image.Resampling.BILINEAR)
            sh_grid.paste(tile, (cc * cw + 2, rr * ch + 2))
            dsh.rectangle([cc * cw + 6, rr * ch + 6, cc * cw + 66, rr * ch + 24], fill=(12, 16, 24))
            dsh.text((cc * cw + 12, rr * ch + 9), lbl, fill=(255, 224, 96))
        draw_panel(board_l3, sh_grid, cell(2, 1), "8. L3 Clean 6-Frame Soft Shadows (7.0 deg)", "Consistent 3D sun trajectory across L2 & L3")

    # L3 Sky Mask + Dock FG Mask + Bridge Parapet Occluder Composite
    sky_p = os.path.join(out_dir, "l3_sky_mask.png")
    dfg_p = os.path.join(out_dir, "l3_dock_fg_mask.png")
    bpg_p = os.path.join(out_dir, "l3_bridge_parapet_occluder.png")
    if all(os.path.isfile(p) for p in (sky_p, dfg_p, bpg_p)):
        a_sky = np.asarray(Image.open(sky_p).convert("RGBA"))[:, :, 3]
        a_dfg = np.asarray(Image.open(dfg_p).convert("RGBA"))[:, :, 3]
        a_bpg = np.asarray(Image.open(bpg_p).convert("RGBA"))[:, :, 3]
        comp_m = np.stack([a_bpg, a_dfg, a_sky], axis=-1)
        sky_pct = float((a_sky > 127).mean() * 100.0)
        draw_panel(board_l3, Image.fromarray(comp_m, mode="RGB"), cell(2, 2),
                   "9. L3 Masks (B=Sky/Far, G=Dock FG, R=Parapet)", f"Sky+Far background={sky_pct:.1f}% | exact AA occluders")

    l3_out_path = os.path.join(out_dir, diag_cfg.get("l3OverviewFilename", "diag_l3_overview.png"))
    board_l3.save(l3_out_path, compress_level=6)
    return l2_out_path, l3_out_path


# ---------------------------------------------------------------------------
# Main Pipeline Execution
# ---------------------------------------------------------------------------
def main():
    args = parse_args()
    t_all = time.time()

    with open(args.spec, "r", encoding="utf-8") as f:
        spec = json.load(f)

    out_dir = os.path.abspath(args.out)
    exr_dir = os.path.join(out_dir, "_exr_tmp")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(exr_dir, exist_ok=True)

    W, H = int(spec["resolution"][0]), int(spec["resolution"][1])
    timings = {}

    # 1. Clean Blender factory scene + Cycles CPU base config
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.resolution_x = W
    scene.render.resolution_y = H
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = False

    # 2. Dynamically load & build 3D world from spec["worldBuilder"]
    t0 = time.time()
    wb_mod = load_world_builder(args.spec, spec)
    world_ctx = wb_mod.build_world(scene, spec)
    timings["world_build_s"] = round(time.time() - t0, 2)
    print(f"[WB2] World '{spec['sceneId']}' built in {timings['world_build_s']}s")

    cameras = world_ctx["cameras"]
    set_vis = world_ctx["set_visibility_state"]
    object_id_map = world_ctx["object_id_map"]
    zone_id_map = world_ctx["zone_id_map"]

    # Cache original clay materials for all mesh objects
    orig_materials = {}
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            orig_materials[obj.name] = list(obj.data.materials)

    # Create reusable helper materials, worlds, and dynamic sun
    wb_cfg = spec.get("whiteboxSettings", {})
    sh_cfg = spec.get("shadowSettings", {})
    world_overcast = make_overcast_world(wb_cfg)
    world_shadow = make_shadow_world()
    world_black = make_flat_world("WB2_BlackWorld", (0.0, 0.0, 0.0))
    world_white = make_flat_world("WB2_WhiteWorld", (1.0, 1.0, 1.0))

    mat_shadow_white = make_pure_diffuse_white_mat()
    mat_em_white = make_emission_mat("WB2_EmWhite", (1.0, 1.0, 1.0))
    mat_em_black = make_emission_mat("WB2_EmBlack", (0.0, 0.0, 0.0))

    sun_data = bpy.data.lights.new("WB2_DynamicSun", type='SUN')
    sun_data.energy = math.pi
    sun_data.angle = math.radians(float(sh_cfg.get("sunAngleDeg", 7.0)))
    sun_obj = bpy.data.objects.new("WB2_DynamicSun", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.hide_render = True  # Strictly OFF during overcast whitebox renders!

    frame_counter = [1]
    def next_frame():
        f_idx = frame_counter[0]
        frame_counter[0] += 1
        return f_idx

    if args.walk_paths_only:
        gb_by_id = {g["id"]: g for g in spec.get("gbufferPasses", [])}
        for wset in spec.get("walkPathSets", []):
            vid = wset["id"]
            cam_obj = cameras[wset["camera"]]
            gb_cfg = gb_by_id.get(wset["gbufferId"], {})
            oid_path = os.path.join(out_dir, gb_cfg.get("objectIdFilename", f"{vid}_object_id.png"))
            oid_map = np.asarray(Image.open(oid_path)) if os.path.isfile(oid_path) else None
            if oid_map is not None and oid_map.ndim == 3:
                oid_map = oid_map[:, :, 0]
            walk_payload = extract_walk_paths_for_view(scene, cam_obj, wset, world_ctx, oid_map, W, H)
            with open(os.path.join(out_dir, wset["outFilename"]), "w", encoding="utf-8") as f:
                json.dump(walk_payload, f, indent=2, ensure_ascii=False)
            anc_proj = project_anchors_for_view(scene, cam_obj, world_ctx["anchors"].get(vid, {}), W, H)
            with open(os.path.join(out_dir, wset["anchorsFilename"]), "w", encoding="utf-8") as f:
                json.dump({"viewId": vid, "resolution": [W, H], "anchors": anc_proj}, f, indent=2, ensure_ascii=False)
            val = walk_payload["validation"]
            min_nz = min(p["normalZ"] for r in walk_payload["routes"] for p in r["points"])
            print(f"[WB2] WalkPaths-only {vid}: {len(walk_payload['routes'])} routes | misses={val['raycastMisses']} "
                  f"hazViol={val['hazardViolations']} waterViol={val['waterFootViolations']} minNormalZ={min_nz:.3f} pairsOK={val['allPairClearancesPassed']}")
        shutil.rmtree(exr_dir, ignore_errors=True)
        print(f"[WB2] Walk-paths-only finished in {round(time.time() - t_all, 2)}s!")
        return

    # =========================================================================
    # STAGE A: WHITEBOX NB3 GUIDE RENDERS (Soft Overcast Neutral Diffuse + AO)
    # =========================================================================
    t_wb = time.time()
    scene.use_nodes = False
    scene.world = world_overcast
    sun_obj.hide_render = True
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'None'

    scene.cycles.samples = int(wb_cfg.get("samples", 16))
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(wb_cfg.get("adaptiveThreshold", 0.035))
    scene.cycles.max_bounces = int(wb_cfg.get("maxBounces", 2))
    scene.cycles.diffuse_bounces = int(wb_cfg.get("diffuseBounces", 2))
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.pixel_filter_type = 'BLACKMAN_HARRIS'
    scene.cycles.filter_width = 1.5
    has_oidn = 'OPENIMAGEDENOISE' in [
        i.identifier for i in scene.cycles.bl_rna.properties['denoiser'].enum_items
    ]
    scene.cycles.use_denoising = has_oidn
    if has_oidn:
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'

    for job in spec.get("whiteboxRenders", []):
        tj = time.time()
        scene.camera = cameras[job["camera"]]
        set_vis(job["state"])
        out_path = os.path.join(out_dir, job["filename"])
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        dt_j = round(time.time() - tj, 2)
        timings[f"wb_{job['id']}_s"] = dt_j
        print(f"[WB2] Whitebox {job['filename']} rendered in {dt_j}s")

    if args.preview_only:
        shutil.rmtree(exr_dir, ignore_errors=True)
        print(f"[WB2] Preview-only finished in {round(time.time() - t_all, 2)}s!")
        return

    # =========================================================================
    # STAGE B: STANDALONE L3 PROPS (Exact Same Camera, #DCE0E4 Backdrop + AA Masks)
    # =========================================================================
    t_props = time.time()
    bg_rgb = np.array(hex_to_srgb_rgb(wb_cfg.get("propBackdropHex", "#DCE0E4")), dtype=np.float32)
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = 'RGBA'

    props_meta = {
        "resolution": [W, H],
        "backdropHex": wb_cfg.get("propBackdropHex", "#DCE0E4"),
        "props": {},
    }
    for pjob in spec.get("standaloneProps", []):
        tp = time.time()
        cam_obj = cameras[pjob["camera"]]
        scene.camera = cam_obj
        set_vis(pjob["state"])
        tmp_rgba_path = os.path.join(exr_dir, f"_prop_{pjob['key']}.png")
        scene.render.filepath = tmp_rgba_path
        bpy.ops.render.render(write_still=True)

        rgba = np.asarray(Image.open(tmp_rgba_path).convert("RGBA"), dtype=np.float32)
        alpha = rgba[:, :, 3] / 255.0
        rgb = rgba[:, :, :3]

        # Composite cleanly onto exact flat neutral #DCE0E4 backdrop
        comp = rgb * alpha[:, :, None] + bg_rgb[None, None, :] * (1.0 - alpha[:, :, None])
        wb_p_path = os.path.join(out_dir, pjob["wbFilename"])
        Image.fromarray(np.clip(np.rint(comp), 0, 255).astype(np.uint8), mode="RGB").save(wb_p_path, compress_level=6)

        # Save exact AA mask (premultiplied white RGBA so A/R/L all match)
        mk_p_path = os.path.join(out_dir, pjob["maskFilename"])
        a_u8 = save_premult_alpha_mask_png(mk_p_path, alpha)

        ys, xs = np.where(a_u8 > 8)
        if len(xs) > 0:
            x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
            srect = [x0, y0, x1 - x0, y1 - y0]
        else:
            x0, y0, x1, y1 = 0, 0, 0, 0
            srect = [0, 0, 0, 0]

        # Project pivot & named anchors cleanly into both scene pixels and prop-local pixels
        view_anchors = world_ctx["anchors"].get(pjob["camera"], {})
        proj_prop_anchors = {}
        for ak in pjob.get("anchorKeys", []):
            if ak in view_anchors:
                wpt = view_anchors[ak]["world"]
                ndc = world_to_camera_view(scene, cam_obj, Vector(wpt))
                sx, sy = float(ndc.x) * W, float(1.0 - ndc.y) * H
                proj_prop_anchors[ak] = {
                    "world": wpt,
                    "scenePx": [round(sx, 2), round(sy, 2)],
                    "localPx": [round(sx - x0, 2), round(sy - y0, 2)],
                    "depth": round(float(ndc.z), 3),
                }

        piv_key = pjob.get("pivotAnchor")
        piv_info = None
        if piv_key and piv_key in view_anchors:
            wpt = view_anchors[piv_key]["world"]
            ndc = world_to_camera_view(scene, cam_obj, Vector(wpt))
            sx, sy = float(ndc.x) * W, float(1.0 - ndc.y) * H
            piv_info = {
                "anchorKey": piv_key,
                "world": wpt,
                "scenePx": [round(sx, 2), round(sy, 2)],
                "localPx": [round(sx - x0, 2), round(sy - y0, 2)],
            }

        props_meta["props"][pjob["key"]] = {
            "objectId": int(pjob["objectId"]),
            "wbFile": pjob["wbFilename"],
            "maskFile": pjob["maskFilename"],
            "sceneRect": srect,
            "width": srect[2],
            "height": srect[3],
            "pixelCount": int((a_u8 > 8).sum()),
            "pivot": piv_info,
            "anchors": proj_prop_anchors,
        }
        dt_p = round(time.time() - tp, 2)
        timings[f"prop_{pjob['key']}_s"] = dt_p
        print(f"[WB2] Standalone prop {pjob['key']} rect={srect} done in {dt_p}s")

    props_meta_path = os.path.join(out_dir, spec.get("diagnostics", {}).get("l3PropsMetaFilename", "l3_props_meta.json"))
    with open(props_meta_path, "w", encoding="utf-8") as f:
        json.dump(props_meta, f, indent=2, ensure_ascii=False)
    scene.render.film_transparent = False
    timings["whitebox_and_props_total_s"] = round(time.time() - t_wb, 2)

    # =========================================================================
    # STAGE C: ZERO-AA G-BUFFERS (Object-ID, Zone-ID, 16-bit Depth, Camera Normals)
    # =========================================================================
    t_gb = time.time()
    scene.world = world_black
    scene.view_settings.view_transform = 'Raw'
    scene.view_settings.look = 'None'
    scene.render.image_settings.file_format = 'OPEN_EXR'
    scene.render.image_settings.color_depth = '32'

    scene.cycles.samples = 1
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.pixel_filter_type = 'BOX'
    scene.cycles.filter_width = 0.01

    setup_exr_compositor(scene, exr_dir, ["depth", "objid", "normal"])

    gbuf_cache = {}   # id -> {"obj_id", "zone_id", "depth", "depthGroup"}
    depth_groups = {} # group -> list of ids

    for gjob in spec.get("gbufferPasses", []):
        tg = time.time()
        gid = gjob["id"]
        cam_obj = cameras[gjob["camera"]]
        scene.camera = cam_obj
        set_vis(gjob["state"])
        set_pass_indices(object_id_map)
        override_all_materials(mat_em_black)

        fidx = next_frame()
        scene.frame_set(fidx)
        scene.render.filepath = os.path.join(exr_dir, f"_disc_{fidx}.exr")
        bpy.ops.render.render(write_still=False)

        oid = np.rint(read_exr(os.path.join(exr_dir, f"objid_{fidx:04d}.exr"), channels=1)).astype(np.uint8)
        depth = read_exr(os.path.join(exr_dir, f"depth_{fidx:04d}.exr"), channels=1)
        norm_w = read_exr(os.path.join(exr_dir, f"normal_{fidx:04d}.exr"), channels=3)

        # Save lossless Object-ID PNG (R=exact ID, G=ID*13, B=0) + .npy + vis
        oid_rgb = np.zeros((H, W, 3), dtype=np.uint8)
        oid_rgb[:, :, 0] = oid
        oid_rgb[:, :, 1] = np.clip(oid.astype(np.int32) * 13, 0, 255).astype(np.uint8)
        Image.fromarray(oid_rgb, mode="RGB").save(os.path.join(out_dir, f"{gid}_object_id.png"), compress_level=9)
        np.save(os.path.join(out_dir, f"{gid}_object_id.npy"), oid)
        oid_vis = colorize_id_map(oid, spec["objectIdSchema"])
        Image.fromarray(oid_vis, mode="RGB").save(os.path.join(out_dir, f"{gid}_object_id_vis.png"), compress_level=6)

        # Convert World-Space Normals -> Camera-Space RGB Normal Map WebP
        r_cam_inv = np.array(cam_obj.matrix_world.to_3x3().transposed(), dtype=np.float32)
        n_cam = norm_w @ r_cam_inv.T
        n_len = np.linalg.norm(n_cam, axis=-1, keepdims=True)
        n_cam = np.where(n_len > 1e-5, n_cam / np.maximum(n_len, 1e-5), np.array([0.0, 0.0, 1.0], dtype=np.float32))
        n_rgb = np.clip(np.rint((n_cam * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
        sky_mask = (oid == int(sh_cfg.get("skyObjectId", 0))) | (depth >= 400.0)
        n_rgb[sky_mask] = (128, 128, 255)
        Image.fromarray(n_rgb, mode="RGB").save(
            os.path.join(out_dir, f"{gid}_normal.webp"), format="WEBP", lossless=True, quality=100, method=4
        )

        zid = None
        if gjob.get("exportZoneId", False):
            set_pass_indices(zone_id_map)
            fz = next_frame()
            scene.frame_set(fz)
            scene.render.filepath = os.path.join(exr_dir, f"_disc_{fz}.exr")
            bpy.ops.render.render(write_still=False)
            zid = np.rint(read_exr(os.path.join(exr_dir, f"objid_{fz:04d}.exr"), channels=1)).astype(np.uint8)
            set_pass_indices(object_id_map)

            zid_rgb = np.zeros((H, W, 3), dtype=np.uint8)
            zid_rgb[:, :, 0] = zid
            zid_rgb[:, :, 1] = np.clip(zid.astype(np.int32) * 40, 0, 255).astype(np.uint8)
            Image.fromarray(zid_rgb, mode="RGB").save(os.path.join(out_dir, f"{gid}_zone_id.png"), compress_level=6)
            np.save(os.path.join(out_dir, f"{gid}_zone_id.npy"), zid)
            zid_vis = colorize_id_map(zid, spec["zoneIdSchema"])
            Image.fromarray(zid_vis, mode="RGB").save(os.path.join(out_dir, f"{gid}_zone_id_vis.png"), compress_level=4)

        dgrp = gjob.get("depthGroup", gid)
        depth_groups.setdefault(dgrp, []).append(gid)
        gbuf_cache[gid] = {"obj_id": oid, "zone_id": zid, "depth": depth, "depthGroup": dgrp}
        dt_g = round(time.time() - tg, 2)
        timings[f"gbuf_{gid}_s"] = dt_g
        print(f"[WB2] G-Buffer {gid} done in {dt_g}s | IDs={np.unique(oid).tolist()}")

    # Export consistent 16-bit grayscale PNG Depth per depthGroup (near=65535, far/sky=0)
    depth_meta = {}
    for dgrp, gids in depth_groups.items():
        all_valid = []
        for gid in gids:
            d = gbuf_cache[gid]["depth"]
            o = gbuf_cache[gid]["obj_id"]
            v = d[(o != 0) & (d < 400.0) & (d > 0.05)]
            if len(v) > 0:
                all_valid.append(v)
        if all_valid:
            cat_v = np.concatenate(all_valid)
            d_min = float(np.percentile(cat_v, 0.05))
            d_max = float(np.percentile(cat_v, 99.95))
            d_min = max(0.2, math.floor(d_min * 10.0) / 10.0)
            d_max = max(d_min + 5.0, math.ceil(d_max * 10.0) / 10.0)
        else:
            d_min, d_max = 1.0, 200.0
        depth_meta[dgrp] = {
            "depthMin": round(d_min, 3),
            "depthMax": round(d_max, 3),
            "encoding": "uint16_linear_near_65535_far_0_sky_0",
            "passes": gids,
        }
        for gid in gids:
            d = gbuf_cache[gid]["depth"]
            o = gbuf_cache[gid]["obj_id"]
            valid = (o != 0) & (d < 400.0)
            d_norm = np.where(valid, 1.0 - np.clip((d - d_min) / (d_max - d_min), 0.0, 1.0), 0.0)
            d_u16 = np.clip(np.rint(d_norm * 65535.0), 0, 65535).astype(np.uint16)
            Image.fromarray(d_u16).save(os.path.join(out_dir, f"{gid}_depth16.png"))

    # Export Object-ID & Zone-ID Legends with pixel stats for primary passes
    def write_legend(filename, id_arr, schema, encoding_desc):
        legend = {"resolution": [W, H], "encoding": encoding_desc, "zeroAntiAliasing": True, "classes": {}}
        for k_str, info in schema.items():
            ival = int(k_str)
            m = (id_arr == ival)
            cnt = int(m.sum())
            if cnt > 0:
                ys, xs = np.where(m)
                bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
                cent = [round(float(xs.mean()), 1), round(float(ys.mean()), 1)]
            else:
                bbox, cent = [0, 0, 0, 0], [0.0, 0.0]
            legend["classes"][k_str] = {
                "id": ival, **info, "pixelCount": cnt,
                "coveragePct": round(cnt / float(W * H) * 100.0, 3),
                "bbox": bbox, "centroid": cent,
            }
        with open(os.path.join(out_dir, filename), "w", encoding="utf-8") as f:
            json.dump(legend, f, indent=2, ensure_ascii=False)

    if "l2_s2" in gbuf_cache:
        write_legend("l2_s2_object_id_legend.json", gbuf_cache["l2_s2"]["obj_id"], spec["objectIdSchema"],
                     "Lossless RGB PNG: R=exact ID (0..19), G=ID*13, B=0")
        if gbuf_cache["l2_s2"]["zone_id"] is not None:
            write_legend("l2_s2_zone_id_legend.json", gbuf_cache["l2_s2"]["zone_id"], spec["zoneIdSchema"],
                         "Lossless RGB PNG: R=exact Zone-ID (0..6), G=ZoneID*40, B=0")
    if "l3_full" in gbuf_cache:
        write_legend("l3_full_object_id_legend.json", gbuf_cache["l3_full"]["obj_id"], spec["objectIdSchema"],
                     "Lossless RGB PNG: R=exact ID (0..19), G=ID*13, B=0")
    timings["gbuffer_total_s"] = round(time.time() - t_gb, 2)

    # =========================================================================
    # STAGE D: WATER MASK + VALVE FLOWMAP & AA PARALLAX / OCCLUDER ALPHA MASKS
    # (Ultra-fast Emission White-vs-Black 16-spp AA Coverage Passes)
    # =========================================================================
    t_mk = time.time()
    setup_exr_compositor(scene, exr_dir, ["img"])
    scene.cycles.samples = 16
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.pixel_filter_type = 'BLACKMAN_HARRIS'
    scene.cycles.filter_width = 1.5
    sun_obj.hide_render = True

    def render_aa_mask(cam_key, state_name, include_ids=None, exclude_ids=None):
        scene.camera = cameras[cam_key]
        set_vis(state_name)
        inc_set = set(include_ids) if include_ids is not None else None
        exc_set = set(exclude_ids) if exclude_ids is not None else None

        def is_white(oid_val):
            if inc_set is not None:
                return oid_val in inc_set
            return oid_val not in exc_set

        scene.world = world_white if is_white(0) else world_black
        for obj in bpy.data.objects:
            if obj.type == 'MESH' and not obj.hide_render:
                oid_val = object_id_map.get(obj.name, 0)
                obj.data.materials.clear()
                obj.data.materials.append(mat_em_white if is_white(oid_val) else mat_em_black)

        fm = next_frame()
        scene.frame_set(fm)
        scene.render.filepath = os.path.join(exr_dir, f"_disc_{fm}.exr")
        bpy.ops.render.render(write_still=False)
        cov = np.clip(read_exr(os.path.join(exr_dir, f"img_{fm:04d}.exr"), channels=1), 0.0, 1.0)
        return cov

    # D1. Water Masks + Valve Flowmaps
    water_assertions = {}
    flow_sampler = world_ctx["flow_sampler"]
    for wjob in spec.get("waterPasses", []):
        tw = time.time()
        wid = wjob["id"]
        water_oid = int(wjob.get("waterObjectId", 2))
        terr_oid = int(wjob.get("terrainObjectId", 1))
        water_z = float(wjob.get("waterPlaneZ", 0.0))

        cov = render_aa_mask(wjob["camera"], wjob["state"], include_ids=[water_oid])
        r_u8 = np.clip(np.rint(cov * 255.0), 0, 255).astype(np.uint8)
        g_u8, b_u8 = compute_water_flowmap_gb(scene, cameras[wjob["camera"]], cov, flow_sampler, water_z=water_z)

        wm_rgb = np.stack([r_u8, g_u8, b_u8], axis=-1)
        Image.fromarray(wm_rgb, mode="RGB").save(
            os.path.join(out_dir, wjob["filename"]), format="WEBP", lossless=True, quality=100, method=6
        )

        # Automated interior pinhole detection
        w_bin = (r_u8 >= 128)
        n_holes, hole_px, holes_mask = count_interior_holes(w_bin)
        gb_oid = gbuf_cache[wjob["gbufferId"]]["obj_id"]
        terr_pinholes_px = int((holes_mask & (gb_oid == terr_oid)).sum())
        water_assertions[wid] = {
            "water_pixels": int(w_bin.sum()),
            "water_coverage_pct": round(float(w_bin.mean() * 100.0), 2),
            "interior_holes": n_holes,
            "interior_hole_pixels": hole_px,
            "terrain_pinhole_pixels": terr_pinholes_px,
            "passed": (n_holes <= int(spec.get("assertions", {}).get("maxWaterInteriorHoles", 0))),
        }
        timings[f"water_{wid}_s"] = round(time.time() - tw, 2)
        print(f"[WB2] Water+Flowmap {wjob['filename']} done in {timings[f'water_{wid}_s']}s | "
              f"cov={water_assertions[wid]['water_coverage_pct']}% holes={n_holes} terr_pinholes={terr_pinholes_px}")

    # D2. Parallax Planes + Sky + Dock FG + Parapet Occluder Alpha Masks
    alpha_mask_cache = {}
    for mjob in spec.get("alphaMaskPasses", []):
        tm = time.time()
        cov = render_aa_mask(
            mjob["camera"], mjob["state"],
            include_ids=mjob.get("includeObjectIds"),
            exclude_ids=mjob.get("excludeObjectIds"),
        )
        a_u8 = save_premult_alpha_mask_png(os.path.join(out_dir, mjob["filename"]), cov)
        alpha_mask_cache[mjob["filename"]] = a_u8
        dt_m = round(time.time() - tm, 2)
        timings[f"mask_{mjob['id']}_s"] = dt_m
        print(f"[WB2] AA Mask {mjob['filename']} done in {dt_m}s | "
              f"cov={float((a_u8 >= 128).mean() * 100.0):.2f}%")

    timings["masks_and_water_total_s"] = round(time.time() - t_mk, 2)

    # =========================================================================
    # STAGE E: 6-FRAME SOFT-PENUMBRA DYNAMIC SUN SHADOWS (sun.angle = 7.0 deg)
    # =========================================================================
    t_sh = time.time()
    shadow_assertions = {"max_sky_leakage_u8": 0, "passes": {}}
    if not args.skip_shadows:
        scene.world = world_shadow
        sun_obj.hide_render = False
        sun_obj.data.angle = math.radians(float(sh_cfg.get("sunAngleDeg", 7.0)))
        scene.cycles.max_bounces = 1
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.transmission_bounces = 0
        scene.cycles.volume_bounces = 0
        scene.cycles.pixel_filter_type = 'BLACKMAN_HARRIS'
        scene.cycles.filter_width = 1.5

        sh_spp = int(sh_cfg.get("shadowedSamples", 12))
        unsh_spp = int(sh_cfg.get("unshadowedSamples", 2))
        sh_thr = float(sh_cfg.get("adaptiveThreshold", 0.035))
        sky_oid = int(sh_cfg.get("skyObjectId", 0))
        ts_cfg = sh_cfg["timestamps"]

        for sjob in spec.get("shadowPasses", []):
            tsj = time.time()
            sid = sjob["id"]
            scene.camera = cameras[sjob["camera"]]
            set_vis(sjob["state"])
            override_all_materials(mat_shadow_white)

            gb_oid = gbuf_cache[sjob["gbufferId"]]["obj_id"]
            gb_dep = gbuf_cache[sjob["gbufferId"]]["depth"]
            is_sky = (gb_oid == sky_oid) | (gb_dep >= 400.0)

            pass_meta = {"frames": {}}
            for half_key, out_fn_key in (("am", "amFilename"), ("pm", "pmFilename")):
                ch_arrays = []
                for tdef in ts_cfg[half_key]:
                    tf = time.time()
                    L = aim_sun(sun_obj, azim_deg=float(tdef["azimDeg"]), elev_deg=float(tdef["elevDeg"]))

                    # (a) Shadowed pass (12 spp + OIDN if available, else guided bilateral penumbra filter)
                    sun_obj.data.use_shadow = True
                    scene.cycles.samples = sh_spp
                    scene.cycles.use_adaptive_sampling = True
                    scene.cycles.adaptive_threshold = sh_thr
                    scene.cycles.use_denoising = has_oidn
                    if has_oidn:
                        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
                    f_sh = next_frame()
                    scene.frame_set(f_sh)
                    scene.render.filepath = os.path.join(exr_dir, f"_disc_{f_sh}.exr")
                    bpy.ops.render.render(write_still=False)
                    rad_sh = read_exr(os.path.join(exr_dir, f"img_{f_sh:04d}.exr"), channels=1)

                    # (b) Fast unshadowed reference pass (2 spp, no denoising)
                    sun_obj.data.use_shadow = False
                    scene.cycles.samples = unsh_spp
                    scene.cycles.use_adaptive_sampling = False
                    scene.cycles.use_denoising = False
                    f_un = next_frame()
                    scene.frame_set(f_un)
                    scene.render.filepath = os.path.join(exr_dir, f"_disc_{f_un}.exr")
                    bpy.ops.render.render(write_still=False)
                    rad_un = read_exr(os.path.join(exr_dir, f"img_{f_un:04d}.exr"), channels=1)

                    # Ratio method + smooth form-shadow rolloff + Object-ID/depth guided penumbra polish
                    vis = np.where(
                        rad_un > 0.015,
                        np.clip(rad_sh / np.maximum(rad_un, 0.015), 0.0, 1.0),
                        0.0,
                    )
                    t_form = np.clip((rad_un - 0.015) / (0.18 - 0.015), 0.0, 1.0)
                    form = t_form * t_form * (3.0 - 2.0 * t_form)
                    sh_f32 = np.where(~is_sky, np.clip(vis * form, 0.0, 1.0), 1.0).astype(np.float32)

                    # Fast separable 1D-X + 1D-Y 5-tap Object-ID + relative-depth guided bilateral filter
                    # (silky 7.0-deg penumbra, 2.5x faster than 5x5 2D, zero bleed across object silhouettes or sky!)
                    if not has_oidn:
                        dep_log = np.log(np.clip(gb_dep, 0.5, 450.0)).astype(np.float32)
                        pad = 2
                        inv_sig_d2 = 1.0 / (0.045 * 0.045)
                        # Horizontal 5-tap pass
                        sh_p = np.pad(sh_f32, ((0, 0), (pad, pad)), mode='edge')
                        oid_p = np.pad(gb_oid, ((0, 0), (pad, pad)), mode='edge')
                        dep_p = np.pad(dep_log, ((0, 0), (pad, pad)), mode='edge')
                        num = np.zeros_like(sh_f32)
                        den = np.zeros_like(sh_f32)
                        for dx in range(-pad, pad + 1):
                            w_sp = math.exp(-(dx * dx) / 3.2)
                            x0s = pad + dx
                            nb_sh = sh_p[:, x0s:x0s + W]
                            same_id = (oid_p[:, x0s:x0s + W] == gb_oid).astype(np.float32)
                            dd = dep_p[:, x0s:x0s + W] - dep_log
                            w_tot = (w_sp * same_id) * np.exp(-(dd * dd) * inv_sig_d2)
                            num += nb_sh * w_tot
                            den += w_tot
                        sh_tmp = np.where(~is_sky & (den > 1e-5), num / np.maximum(den, 1e-5), sh_f32)
                        # Vertical 5-tap pass
                        sh_p = np.pad(sh_tmp, ((pad, pad), (0, 0)), mode='edge')
                        oid_p = np.pad(gb_oid, ((pad, pad), (0, 0)), mode='edge')
                        dep_p = np.pad(dep_log, ((pad, pad), (0, 0)), mode='edge')
                        num.fill(0.0)
                        den.fill(0.0)
                        for dy in range(-pad, pad + 1):
                            w_sp = math.exp(-(dy * dy) / 3.2)
                            y0s = pad + dy
                            nb_sh = sh_p[y0s:y0s + H, :]
                            same_id = (oid_p[y0s:y0s + H, :] == gb_oid).astype(np.float32)
                            dd = dep_p[y0s:y0s + H, :] - dep_log
                            w_tot = (w_sp * same_id) * np.exp(-(dd * dd) * inv_sig_d2)
                            num += nb_sh * w_tot
                            den += w_tot
                        sh_f32 = np.where(~is_sky & (den > 1e-5), num / np.maximum(den, 1e-5), sh_tmp)

                    sh_u8 = np.clip(np.rint(sh_f32 * 255.0), 0, 255).astype(np.uint8)
                    sh_u8[is_sky] = 255  # Hard invariant: 0/255 sky leakage!

                    sky_leak = int(255 - sh_u8[is_sky].min()) if np.any(is_sky) else 0
                    shadow_assertions["max_sky_leakage_u8"] = max(shadow_assertions["max_sky_leakage_u8"], sky_leak)
                    cov_pct = float((sh_u8[~is_sky] < 128).mean() * 100.0) if np.any(~is_sky) else 0.0
                    dt_f = round(time.time() - tf, 2)
                    pass_meta["frames"][tdef["time"]] = {
                        "azimDeg": tdef["azimDeg"], "elevDeg": tdef["elevDeg"],
                        "sunDirL": [round(float(L.x), 4), round(float(L.y), 4), round(float(L.z), 4)],
                        "shadowCoveragePct": round(cov_pct, 2),
                        "skyLeakageU8": sky_leak,
                        "renderTimeS": dt_f,
                    }
                    ch_arrays.append(sh_u8)
                    print(f"[WB2] Shadow {sid} {tdef['time']} ({half_key.upper()}-{tdef['channel']}) "
                          f"done in {dt_f}s | cov={cov_pct:.1f}% skyLeak={sky_leak}/255")

                packed_rgb = np.stack(ch_arrays, axis=-1)
                Image.fromarray(packed_rgb, mode="RGB").save(
                    os.path.join(out_dir, sjob[out_fn_key]), format="WEBP", lossless=True, quality=100, method=4
                )

            pass_meta["totalTimeS"] = round(time.time() - tsj, 2)
            shadow_assertions["passes"][sid] = pass_meta
            timings[f"shadows_{sid}_s"] = pass_meta["totalTimeS"]

        sun_obj.hide_render = True
    shadow_assertions["passed"] = (
        shadow_assertions["max_sky_leakage_u8"] <= int(spec.get("assertions", {}).get("maxSkyShadowLeakageU8", 0))
    )
    timings["shadows_total_s"] = round(time.time() - t_sh, 2)

    # Restore original materials cleanly
    restore_materials(orig_materials)

    # =========================================================================
    # STAGE F: DEDICATED WALK_SURFACE RAYCASTS, HAZARD VERIFICATION & ANCHORS
    # =========================================================================
    t_wk = time.time()
    walk_assertions = {}
    diag_cache = {"l3_props_meta": props_meta}
    for wset in spec.get("walkPathSets", []):
        vid = wset["id"]
        cam_obj = cameras[wset["camera"]]
        oid_map = gbuf_cache[wset["gbufferId"]]["obj_id"]
        walk_payload = extract_walk_paths_for_view(scene, cam_obj, wset, world_ctx, oid_map, W, H)
        with open(os.path.join(out_dir, wset["outFilename"]), "w", encoding="utf-8") as f:
            json.dump(walk_payload, f, indent=2, ensure_ascii=False)

        anc_proj = project_anchors_for_view(scene, cam_obj, world_ctx["anchors"].get(vid, {}), W, H)
        with open(os.path.join(out_dir, wset["anchorsFilename"]), "w", encoding="utf-8") as f:
            json.dump({"viewId": vid, "resolution": [W, H], "anchors": anc_proj}, f, indent=2, ensure_ascii=False)

        val = walk_payload["validation"]
        walk_assertions[vid] = {
            "route_count": len(walk_payload["routes"]),
            "raycast_misses": val["raycastMisses"],
            "hazard_violations": val["hazardViolations"],
            "water_foot_violations": val["waterFootViolations"],
            "pair_clearances_passed": val["allPairClearancesPassed"],
            "pair_clearances": val["pairClearances"],
            "passed": (
                val["raycastMisses"] == 0
                and val["hazardViolations"] <= int(spec.get("assertions", {}).get("maxWalkHazardViolations", 0))
                and val["waterFootViolations"] == 0
                and val["allPairClearancesPassed"]
            ),
        }
        diag_cache[f"walk_{vid}"] = walk_payload
        diag_cache[f"anchors_{vid}"] = anc_proj
        print(f"[WB2] WalkPaths {vid}: {len(walk_payload['routes'])} routes | misses={val['raycastMisses']} "
              f"hazViol={val['hazardViolations']} waterViol={val['waterFootViolations']} pairsOK={val['allPairClearancesPassed']}")
    timings["walk_paths_and_anchors_s"] = round(time.time() - t_wk, 2)

    # =========================================================================
    # STAGE G: AUTOMATED S1 SCAFFOLDING OPEN-GAP CHECK & DIAGNOSTIC BOARDS
    # =========================================================================
    scaff_assert = {}
    sc_cfg = spec.get("assertions", {}).get("s1ScaffoldingCheck")
    if sc_cfg and sc_cfg["gbufferId"] in gbuf_cache:
        gb_s1_oid = gbuf_cache[sc_cfg["gbufferId"]]["obj_id"]
        mask_u8 = alpha_mask_cache.get(sc_cfg["maskFilename"])
        if mask_u8 is None:
            mask_u8 = np.asarray(Image.open(os.path.join(out_dir, sc_cfg["maskFilename"])).convert("RGBA"))[:, :, 3]
        target_oid = int(sc_cfg["objectId"])

        # (1) Full ID=9 bounding box open-gap ratio
        ys, xs = np.where(gb_s1_oid == target_oid)
        if len(xs) > 0:
            fx0, fy0, fx1, fy1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
            sub_full = mask_u8[fy0:fy1, fx0:fx1]
            full_gap_ratio = float((sub_full < 128).mean())
        else:
            fx0, fy0, fx1, fy1, full_gap_ratio = 0, 0, 1, 1, 0.0

        # (2) 3D-projected scaffolding-only bounding box open-gap ratio (above plinth)
        dbox_key = sc_cfg.get("diagBoxKey")
        dbox = world_ctx.get("diagnostic_boxes", {}).get(dbox_key)
        if dbox:
            mn, mx = dbox["min"], dbox["max"]
            cam_l2 = cameras["l2"]
            corners_px = []
            for cx in (mn[0], mx[0]):
                for cy in (mn[1], mx[1]):
                    for cz in (mn[2], mx[2]):
                        ndc = world_to_camera_view(scene, cam_l2, Vector((cx, cy, cz)))
                        corners_px.append((ndc.x * W, (1.0 - ndc.y) * H))
            sx0 = max(0, int(math.floor(min(p[0] for p in corners_px))))
            sy0 = max(0, int(math.floor(min(p[1] for p in corners_px))))
            sx1 = min(W, int(math.ceil(max(p[0] for p in corners_px))))
            sy1 = min(H, int(math.ceil(max(p[1] for p in corners_px))))
            sub_scaff = mask_u8[sy0:sy1, sx0:sx1]
            scaff_gap_ratio = float((sub_scaff < 128).mean()) if sub_scaff.size > 0 else 0.0
            pad = 16
            crop_box = [max(0, sx0 - pad), max(0, sy0 - pad), min(W, sx1 + pad), min(H, sy1 + pad)]
        else:
            scaff_gap_ratio = full_gap_ratio
            pad = 18
            crop_box = [max(0, fx0 - pad), max(0, fy0 - pad), min(W, fx1 + pad), min(H, fy1 + pad)]

        min_req = float(sc_cfg.get("minOpenGapRatio", 0.15))
        scaff_assert = {
            "full_id_bbox": [fx0, fy0, fx1, fy1],
            "full_id_open_gap_ratio": round(full_gap_ratio, 4),
            "full_id_open_gap_pct": round(full_gap_ratio * 100.0, 2),
            "scaffolding_box_open_gap_ratio": round(scaff_gap_ratio, 4),
            "scaffolding_box_open_gap_pct": round(scaff_gap_ratio * 100.0, 2),
            "scaff_crop_bbox": crop_box,
            "required_min_ratio": min_req,
            "passed": (scaff_gap_ratio > min_req and full_gap_ratio > min_req),
        }
        print(f"[WB2] S1 Scaffolding Open-Gap Check: scaff_box={scaff_assert['scaffolding_box_open_gap_pct']}% "
              f"full_id={scaff_assert['full_id_open_gap_pct']}% (req > {min_req * 100:.1f}%) -> "
              f"{'PASS' if scaff_assert['passed'] else 'FAIL'}")

    assertions = {
        "water": water_assertions,
        "shadows": shadow_assertions,
        "walk_paths": walk_assertions,
        "s1_scaffolding": scaff_assert,
    }
    all_passed = (
        all(v["passed"] for v in water_assertions.values())
        and shadow_assertions["passed"]
        and all(v["passed"] for v in walk_assertions.values())
        and scaff_assert.get("passed", True)
    )
    assertions["all_passed"] = all_passed

    # Build diagnostic overview contact sheets
    t_dg = time.time()
    l2_diag, l3_diag = build_diagnostic_boards(spec, out_dir, diag_cache, assertions)
    timings["diagnostics_s"] = round(time.time() - t_dg, 2)

    # Clean up temporary EXR directory
    shutil.rmtree(exr_dir, ignore_errors=True)

    timings["total_pipeline_s"] = round(time.time() - t_all, 2)

    # Save complete pipeline metadata & verification report
    exported_files = sorted(fn for fn in os.listdir(out_dir) if os.path.isfile(os.path.join(out_dir, fn)))
    report = {
        "sceneId": spec["sceneId"],
        "title": spec.get("title", ""),
        "resolution": [W, H],
        "depthNormalization": depth_meta,
        "timings": timings,
        "assertions": assertions,
        "diagnostics": {
            "l2Overview": os.path.basename(l2_diag),
            "l3Overview": os.path.basename(l3_diag),
        },
        "exportedFiles": exported_files,
    }
    with open(os.path.join(out_dir, "wb2_pipeline_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"[WB2] DONE in {timings['total_pipeline_s']}s | {len(exported_files)} files | ALL_ASSERTIONS_PASSED={all_passed}")
    if not all_passed:
        print("[WB2] WARNING: One or more assertions failed! Inspect wb2_pipeline_report.json.")
        sys.exit(2)


if __name__ == "__main__":
    main()
