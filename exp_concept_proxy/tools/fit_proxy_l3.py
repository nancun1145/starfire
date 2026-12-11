#!/usr/bin/env python3
"""
L3 Concept-First Camera-Matched 3D Proxy & 3D Walk-Path Builder (Blender 4.0 + Python 3.12).

Builds a calibrated pinhole-camera 3D proxy of `l3_river_clean/base.webp` inside Blender 4.0,
renders exact 0-AA Object-IDs, 16-sample AA river water & occluder channels, projects an
analytical 3D Valve flowmap, raycasts all 5 L3 walk routes onto 3D `WALK_SURFACE_*` meshes
with 3D obstacle collision rejection, and audits every visual, geometric, and physical gate.

Usage:
    python3 exp_concept_proxy/tools/fit_proxy_l3.py
"""

import json
import math
import os
import subprocess
import sys
import time

REPO_ROOT = "/home/antigravity/nancun1145/starfire"
CLEAN_DIR = os.path.join(REPO_ROOT, "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean")
PROPS_DIR = os.path.join(REPO_ROOT, "assets/scenes_e/bronze_land_cinema_exp/props")
OUT_DIR = os.path.join(REPO_ROOT, "exp_concept_proxy/assets/l3")
TMP_DIR = "/home/antigravity/.gemini/jetski/brain/b042001a0f3864c6b4ce184a44e5fb5d/scratch/l3_proxy_tmp"

W, H = 1344, 756
CX, CY = W * 0.5, H * 0.5

# Calibrated real-world pinhole camera:
# - Foreground wooden dock unprojects to a 90.0-deg 3D rectangle (9.5m x 6.2m) at Z=1.17m
# - Right far-shore stone quay sits at the exact same harbor elevation Z=1.17m
# - Small wooden far-shore jetty sits 0.33m lower (two stone steps down) at Z=0.84m
# - 1.72-1.76m humans project to ~102-119px (dock), ~37-42px (farQuay/jetty), ~32-36px (bridge)
CAM_CFG = {
    "focalMm": 29.0,
    "sensorWidthMm": 36.0,
    "camPos": [0.0, 0.0, 6.0],
    "pitchDownDeg": 4.9,
    "yawDeg": 0.0,
    "rollDeg": 0.0,
}
CAM_CFG["fPx"] = (CAM_CFG["focalMm"] / CAM_CFG["sensorWidthMm"]) * W
CAM_CFG["camEulerDeg"] = [90.0 - CAM_CFG["pitchDownDeg"], CAM_CFG["rollDeg"], -CAM_CFG["yawDeg"]]

# Architectural elevations (Z=0.0m is horizontal river water plane)
Z_WATER = 0.0
Z_DOCK = 1.17
Z_FAR_QUAY = 1.17
Z_FAR_JETTY = 0.84
Z_LEFT_UPPER = 2.18

# Honest count of visual-alignment iterations performed
ITERATION_NUM = 6


# =============================================================================
# Shared Pure-Python Camera Math (usable in both Blender 4.0 and Python 3.12)
# =============================================================================
class CamMath:
    def __init__(self, cfg=CAM_CFG):
        self.f = float(cfg["fPx"])
        self.pos = tuple(float(v) for v in cfg["camPos"])
        pitch = math.radians(cfg["pitchDownDeg"])
        yaw = math.radians(cfg["yawDeg"])
        self.fwd = (
            math.sin(yaw) * math.cos(pitch),
            math.cos(yaw) * math.cos(pitch),
            -math.sin(pitch),
        )
        self.right = (math.cos(yaw), -math.sin(yaw), 0.0)
        rx, ry, rz = self.right
        fx, fy, fz = self.fwd
        self.up = (
            ry * fz - rz * fy,
            rz * fx - rx * fz,
            rx * fy - ry * fx,
        )

    @staticmethod
    def _dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    @staticmethod
    def _add(a, b):
        return (a[0] + b[0], a[1] + b[1], a[2] + b[2])

    @staticmethod
    def _sub(a, b):
        return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

    @staticmethod
    def _scale(a, s):
        return (a[0] * s, a[1] * s, a[2] * s)

    def ray_dir(self, px, py):
        dx = (px - CX) / self.f
        dy = -(py - CY) / self.f
        return (
            self.fwd[0] + dx * self.right[0] + dy * self.up[0],
            self.fwd[1] + dx * self.right[1] + dy * self.up[1],
            self.fwd[2] + dx * self.right[2] + dy * self.up[2],
        )

    def unproject_z(self, px, py, z_val):
        r = self.ray_dir(px, py)
        if abs(r[2]) < 1e-6:
            raise ValueError(f"Ray near-parallel to Z plane at ({px}, {py})")
        t = (z_val - self.pos[2]) / r[2]
        if t <= 0:
            raise ValueError(f"Ray hits Z={z_val} behind camera at ({px}, {py}), t={t}")
        return self._add(self.pos, self._scale(r, t))

    def unproject_plane(self, px, py, plane_pt, plane_n):
        r = self.ray_dir(px, py)
        denom = self._dot(r, plane_n)
        if abs(denom) < 1e-6:
            raise ValueError(f"Ray parallel to plane at ({px}, {py})")
        t = self._dot(self._sub(plane_pt, self.pos), plane_n) / denom
        if t <= 0:
            raise ValueError(f"Ray hits plane behind camera at ({px}, {py}), t={t}")
        return self._add(self.pos, self._scale(r, t))

    def solve_z_at_xy(self, x, y, target_py):
        v0 = (x - self.pos[0], y - self.pos[1], -self.pos[2])
        k = (target_py - CY) / self.f
        num = -k * self._dot(v0, self.fwd) - self._dot(v0, self.up)
        den = self.up[2] + k * self.fwd[2]
        return num / den

    def project(self, pt):
        v = self._sub(pt, self.pos)
        zc = self._dot(v, self.fwd)
        xc = self._dot(v, self.right)
        yc = self._dot(v, self.up)
        px = CX + self.f * (xc / zc)
        py = CY - self.f * (yc / zc)
        return (px, py, zc)

    def project_height_px(self, pt, phys_h):
        _, py0, _ = self.project(pt)
        _, py1, _ = self.project((pt[0], pt[1], pt[2] + phys_h))
        return abs(py0 - py1)

    def px_to_meters_at_depth(self, px_span, z_cam):
        return px_span * z_cam / self.f


def interp_piecewise(pts, x):
    if x <= pts[0][0]:
        return pts[0][1]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / max(1e-6, x1 - x0)
            return y0 + t * (y1 - y0)
    return pts[-1][1]


# =============================================================================
# BLENDER 4.0 STAGE: Build 3D Proxy, Render Passes, Raycast Walk Paths
# =============================================================================
def run_blender_stage():
    import bpy
    import bmesh
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view

    os.makedirs(TMP_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.resolution_x = W
    scene.render.resolution_y = H
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    scene.render.dither_intensity = 0.0
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 0
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.sequencer_colorspace_settings.name = "Non-Color"

    # Black world (ID = 0 Sky)
    world = bpy.data.worlds.new("L3_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    wout = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Calibrated pinhole camera
    cam_data = bpy.data.cameras.new("L3_Camera")
    cam_data.type = "PERSP"
    cam_data.lens = CAM_CFG["focalMm"]
    cam_data.sensor_width = CAM_CFG["sensorWidthMm"]
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.2
    cam_data.clip_end = 1000.0
    cam_obj = bpy.data.objects.new("L3_Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = Vector(CAM_CFG["camPos"])
    cam_obj.rotation_mode = "XYZ"
    cam_obj.rotation_euler = tuple(math.radians(a) for a in CAM_CFG["camEulerDeg"])
    scene.camera = cam_obj

    cm = CamMath(CAM_CFG)
    bpy.context.view_layer.update()
    for test_pt in [(0.0, 20.0, 1.17), (8.0, 48.0, 1.17), (-5.0, 50.0, 8.5)]:
        px, py, _ = cm.project(test_pt)
        co_ndc = world_to_camera_view(scene, cam_obj, Vector(test_pt))
        err = math.hypot(px - co_ndc.x * W, py - (1.0 - co_ndc.y) * H)
        assert err < 0.05, f"Camera math mismatch: {err:.4f}px at {test_pt}"

    col_proxy = bpy.data.collections.new("Proxy_Meshes")
    col_walk = bpy.data.collections.new("Walk_Surfaces")
    col_opt = bpy.data.collections.new("Optional_Proxies")
    scene.collection.children.link(col_proxy)
    scene.collection.children.link(col_walk)
    scene.collection.children.link(col_opt)

    proxy_records = []
    obstacle_cylinders = []

    def make_emission_mat(name, rgba):
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = rgba
        em.inputs["Strength"].default_value = 1.0
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        return mat

    def register_mesh(name, bm, obj_id, col=col_proxy, occ_r=False, occ_g=False, occ_b=False, wire_group=None):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        if col == col_proxy:
            proxy_records.append({
                "obj": obj,
                "name": name,
                "id": obj_id,
                "occ_r": occ_r,
                "occ_g": occ_g,
                "occ_b": occ_b,
                "wire_group": wire_group,
            })
        return obj

    def build_vertical_strip_solid(name, x_samples, top_y_fn, bot_y_fn, plane_pt, plane_n,
                                   extrude_vec, obj_id, occ_r=False, occ_g=False, occ_b=False, wire_group=None):
        """Guaranteed-convex multi-quad extruded 3D solid between top_y_fn(x) and bot_y_fn(x)."""
        bm = bmesh.new()
        ev = Vector(extrude_vec)
        ft, fb, bt, bb = [], [], [], []
        for x in x_samples:
            yt = top_y_fn(x)
            yb = bot_y_fn(x)
            if yb <= yt + 0.5:
                yb = yt + 0.5
            pt_t = Vector(cm.unproject_plane(x, yt, plane_pt, plane_n))
            pt_b = Vector(cm.unproject_plane(x, yb, plane_pt, plane_n))
            ft.append(bm.verts.new(pt_t))
            fb.append(bm.verts.new(pt_b))
            bt.append(bm.verts.new(pt_t + ev))
            bb.append(bm.verts.new(pt_b + ev))
        n = len(x_samples)
        for i in range(n - 1):
            bm.faces.new([ft[i], ft[i + 1], fb[i + 1], fb[i]])
            bm.faces.new([bt[i + 1], bt[i], bb[i], bb[i + 1]])
            bm.faces.new([ft[i], bt[i], bt[i + 1], ft[i + 1]])
            bm.faces.new([fb[i + 1], bb[i + 1], bb[i], fb[i]])
        bm.faces.new([ft[0], fb[0], bb[0], bt[0]])
        bm.faces.new([ft[-1], bt[-1], bb[-1], fb[-1]])
        return register_mesh(name, bm, obj_id, col_proxy, occ_r, occ_g, occ_b, wire_group)

    def build_extruded_poly_on_plane(name, pts_px, plane_pt, plane_n, extrude_vec, obj_id,
                                     occ_r=False, occ_g=False, occ_b=False, wire_group=None):
        bm = bmesh.new()
        front_verts, back_verts = [], []
        ev = Vector(extrude_vec)
        for px, py in pts_px:
            p3 = Vector(cm.unproject_plane(px, py, plane_pt, plane_n))
            front_verts.append(bm.verts.new(p3))
            back_verts.append(bm.verts.new(p3 + ev))
        n = len(front_verts)
        bm.faces.new(front_verts)
        bm.faces.new(list(reversed(back_verts)))
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([front_verts[i], front_verts[j], back_verts[j], back_verts[i]])
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        return register_mesh(name, bm, obj_id, col_proxy, occ_r, occ_g, occ_b, wire_group)

    def build_horizontal_slab(name, pts_px, z_top, z_bot, obj_id,
                              occ_r=False, occ_g=False, occ_b=False, wire_group=None):
        bm = bmesh.new()
        top_v, bot_v = [], []
        for px, py in pts_px:
            p = cm.unproject_z(px, py, z_top)
            top_v.append(bm.verts.new(Vector((p[0], p[1], z_top))))
            bot_v.append(bm.verts.new(Vector((p[0], p[1], z_bot))))
        n = len(top_v)
        bm.faces.new(top_v)
        bm.faces.new(list(reversed(bot_v)))
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([top_v[i], top_v[j], bot_v[j], bot_v[i]])
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        return register_mesh(name, bm, obj_id, col_proxy, occ_r, occ_g, occ_b, wire_group)

    def build_vertical_cylinder(name, px_base, py_base, z_ref, z_bot, py_top_px, radius_m,
                                obj_id, segs=18, occ_r=False, occ_g=False, occ_b=False,
                                wire_group=None, obstacle_group=None, obstacle_pad=0.10):
        base3 = cm.unproject_z(px_base, py_base, z_ref)
        z_top = cm.solve_z_at_xy(base3[0], base3[1], py_top_px)
        bm = bmesh.new()
        bot_ring, top_ring = [], []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            cx_k = base3[0] + radius_m * math.cos(ang)
            cy_k = base3[1] + radius_m * math.sin(ang)
            bot_ring.append(bm.verts.new(Vector((cx_k, cy_k, z_bot))))
            top_ring.append(bm.verts.new(Vector((cx_k, cy_k, z_top))))
        bm.faces.new(top_ring)
        bm.faces.new(list(reversed(bot_ring)))
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new([bot_ring[k], bot_ring[kn], top_ring[kn], top_ring[k]])
        if obstacle_group:
            obstacle_cylinders.append({
                "name": name,
                "group": obstacle_group,
                "x": base3[0],
                "y": base3[1],
                "z_min": z_bot,
                "z_max": z_top,
                "radius": radius_m + obstacle_pad,
            })
        return register_mesh(name, bm, obj_id, col_proxy, occ_r, occ_g, occ_b, wire_group), base3, z_top

    def build_beam_between(name, p0, p1, half_w, half_h, obj_id,
                           occ_r=False, occ_g=False, occ_b=False, wire_group=None):
        v0, v1 = Vector(p0), Vector(p1)
        d = (v1 - v0)
        if d.length < 1e-4:
            return None
        dn = d.normalized()
        up_ref = Vector((0, 0, 1)) if abs(dn.z) < 0.92 else Vector((1, 0, 0))
        side = dn.cross(up_ref).normalized() * half_w
        upv = side.cross(dn).normalized() * half_h
        c0 = [v0 - side - upv, v0 + side - upv, v0 + side + upv, v0 - side + upv]
        c1 = [v1 - side - upv, v1 + side - upv, v1 + side + upv, v1 - side + upv]
        bm = bmesh.new()
        vv0 = [bm.verts.new(c) for c in c0]
        vv1 = [bm.verts.new(c) for c in c1]
        bm.faces.new(list(reversed(vv0)))
        bm.faces.new(vv1)
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new([vv0[i], vv0[j], vv1[j], vv1[i]])
        return register_mesh(name, bm, obj_id, col_proxy, occ_r, occ_g, occ_b, wire_group)

    def build_revolved_brazier(name, px_c, py_base, plane_pt, plane_n,
                               bowl_w_px, bowl_h_px, flame_h_px, obj_id=4):
        p_base = Vector(cm.unproject_plane(px_c, py_base, plane_pt, plane_n))
        _, _, zc = cm.project((p_base.x, p_base.y, p_base.z))
        r_bowl = cm.px_to_meters_at_depth(bowl_w_px * 0.5, zc)
        h_bowl = cm.px_to_meters_at_depth(bowl_h_px, zc)
        h_flame = cm.px_to_meters_at_depth(flame_h_px, zc)
        profile = [
            (r_bowl * 0.48, -0.05),
            (r_bowl * 0.42, h_bowl * 0.22),
            (r_bowl * 0.94, h_bowl * 0.72),
            (r_bowl * 1.00, h_bowl * 0.96),
            (r_bowl * 0.74, h_bowl * 1.04),
            (r_bowl * 0.58, h_bowl + h_flame * 0.28),
            (r_bowl * 0.34, h_bowl + h_flame * 0.64),
            (r_bowl * 0.05, h_bowl + h_flame * 0.98),
        ]
        segs = 20
        bm = bmesh.new()
        rings = []
        for rad, dz in profile:
            ring = []
            for k in range(segs):
                a = 2.0 * math.pi * k / segs
                ring.append(bm.verts.new(Vector((
                    p_base.x + rad * math.cos(a),
                    p_base.y + rad * math.sin(a),
                    p_base.z + dz,
                ))))
            rings.append(ring)
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        for ri in range(len(rings) - 1):
            r0, r1 = rings[ri], rings[ri + 1]
            for k in range(segs):
                kn = (k + 1) % segs
                bm.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
        obstacle_cylinders.append({
            "name": name,
            "group": "bridge",
            "x": p_base.x,
            "y": p_base.y,
            "z_min": p_base.z - 0.5,
            "z_max": p_base.z + h_bowl + h_flame,
            "radius": r_bowl + 0.15,
        })
        return register_mesh(name, bm, obj_id, col_proxy, occ_r=True, wire_group="bridge_parapet")

    # =========================================================================
    # 1. CONTINUOUS RIVER WATER PLANE (ID = 2, Z = 0.0m)
    # =========================================================================
    bm_w = bmesh.new()
    nx, ny = 48, 48
    x0_w, x1_w = -90.0, 155.0
    y0_w, y1_w = 3.0, 260.0
    verts_grid = []
    for iy in range(ny + 1):
        row = []
        yv = y0_w + (y1_w - y0_w) * (iy / ny)
        for ix in range(nx + 1):
            xv = x0_w + (x1_w - x0_w) * (ix / nx)
            row.append(bm_w.verts.new(Vector((xv, yv, Z_WATER))))
        verts_grid.append(row)
    for iy in range(ny):
        for ix in range(nx):
            bm_w.faces.new([
                verts_grid[iy][ix],
                verts_grid[iy][ix + 1],
                verts_grid[iy + 1][ix + 1],
                verts_grid[iy + 1][ix],
            ])
    register_mesh("River_Water_Plane", bm_w, obj_id=2, wire_group="water")

    # =========================================================================
    # 2. 3-ARCH STONE BRIDGE (ID = 3 body/arches/piers, ID = 4 parapet & 3 braziers)
    # =========================================================================
    # Main bridge front facade plane sits ~2.5m behind the projecting triangular cutwater noses,
    # angled gently ~5.5 deg receding rightward so the ENTIRE bridge roadway sits at camDistM ~52-58m
    # (projecting a 1.74m walker cleanly to 32.5-36.5px across the entire bridge span!).
    br_yaw_rad = math.radians(5.5)
    br_back_n = Vector((-math.sin(br_yaw_rad), math.cos(br_yaw_rad), 0.0)).normalized()
    br_front_pt = (0.0, 52.8, 0.0)
    br_front_n = (br_back_n.x, br_back_n.y, 0.0)
    BRIDGE_THICK = 5.6

    string_course_pts = [
        (158, 236), (240, 230), (320, 224), (400, 218), (480, 211),
        (532, 206), (602, 204), (665, 201), (724, 196), (785, 203),
        (848, 210), (904, 214), (960, 224), (1020, 235), (1084, 246),
        (1130, 253), (1202, 265),
    ]
    parapet_top_pts = [
        (0, 200), (110, 204), (158, 208), (240, 202), (320, 196), (400, 190), (480, 184),
        (530, 180), (532, 175), (602, 175), (604, 180),
        (665, 175), (724, 169), (785, 176),
        (846, 185), (848, 182), (904, 182), (906, 189),
        (960, 199), (1020, 210), (1083, 222),
        (1085, 220), (1127, 222), (1129, 228), (1202, 240), (1285, 244), (1344, 244),
    ]

    def arch_curve_y(x, x_l, y_sl, x_c, y_c, x_r, y_sr):
        """Pure semicircular/elliptical Roman arch intrados y(x) (smooth tangent at crown!)."""
        if x <= x_c:
            u = max(-1.0, min(0.0, (x - x_c) / max(1e-5, x_c - x_l)))
        else:
            u = max(0.0, min(1.0, (x - x_c) / max(1e-5, x_r - x_c)))
        s = math.sqrt(max(0.0, 1.0 - u * u))
        frac = (x - x_l) / max(1e-5, x_r - x_l)
        y_base = y_sl + (y_sr - y_sl) * frac
        return y_base - (y_base - y_c) * s

    def bridge_bot_y(x):
        if x < 276:
            return 414.0
        if x <= 514:
            return arch_curve_y(x, 276, 366, 408, 250, 514, 355)
        if x < 600:
            return interp_piecewise([(514, 408), (584, 422), (600, 414)], x)
        if x <= 836:
            return arch_curve_y(x, 600, 352, 722, 224, 836, 342)
        if x < 914:
            return interp_piecewise([(836, 398), (904, 412), (914, 405)], x)
        if x <= 1072:
            return arch_curve_y(x, 914, 338, 994, 260, 1072, 348)
        return 372.0

    br_xs = sorted(set(
        [158, 200, 240, 275.5, 276.0]
        + [276.0 + (514.0 - 276.0) * (0.5 - 0.5 * math.cos(math.pi * i / 40)) for i in range(1, 40)]
        + [514.0, 514.5, 532, 560, 584, 599.5, 600.0]
        + [600.0 + (836.0 - 600.0) * (0.5 - 0.5 * math.cos(math.pi * i / 40)) for i in range(1, 40)]
        + [836.0, 836.5, 848, 878, 904, 913.5, 914.0]
        + [914.0 + (1072.0 - 914.0) * (0.5 - 0.5 * math.cos(math.pi * i / 34)) for i in range(1, 34)]
        + [1072.0, 1072.5, 1105, 1130, 1165, 1202]
    ))
    build_vertical_strip_solid(
        "Bridge_Body_Main", br_xs,
        lambda x: interp_piecewise(string_course_pts, x),
        bridge_bot_y,
        br_front_pt, br_front_n,
        (br_back_n.x * BRIDGE_THICK, br_back_n.y * BRIDGE_THICK, 0.0),
        obj_id=3, occ_r=True, wire_group="bridge_body",
    )

    # Projecting 3D Triangular Cutwaters on Pier 1 & Pier 2
    def build_cutwater(name, x_left, x_nose, x_right, y_wl_l, y_wl_nose, y_wl_r, y_cap_base, y_apex):
        pl = Vector(cm.unproject_z(x_left, y_wl_l, Z_WATER))
        pn = Vector(cm.unproject_z(x_nose, y_wl_nose, Z_WATER))
        pr = Vector(cm.unproject_z(x_right, y_wl_r, Z_WATER))
        pb_l = Vector(cm.unproject_plane(x_left, y_wl_l, br_front_pt, br_front_n))
        pb_r = Vector(cm.unproject_plane(x_right, y_wl_r, br_front_pt, br_front_n))
        z_cap = cm.solve_z_at_xy(pn.x, pn.y, y_cap_base)
        z_ap = cm.solve_z_at_xy(0.5 * (pb_l.x + pb_r.x), 0.5 * (pb_l.y + pb_r.y), y_apex)
        z_bot = -0.8
        bm = bmesh.new()
        ring_xy = [(pb_l.x, pb_l.y), (pl.x, pl.y), (pn.x, pn.y), (pr.x, pr.y), (pb_r.x, pb_r.y)]
        vb = [bm.verts.new(Vector((x, y, z_bot))) for x, y in ring_xy]
        vt = [bm.verts.new(Vector((x, y, z_cap))) for x, y in ring_xy]
        vap = bm.verts.new(Vector((0.5 * (pb_l.x + pb_r.x), 0.5 * (pb_l.y + pb_r.y), z_ap)))
        bm.faces.new(list(reversed(vb)))
        for i in range(5):
            j = (i + 1) % 5
            bm.faces.new([vb[i], vb[j], vt[j], vt[i]])
        for i in range(5):
            j = (i + 1) % 5
            bm.faces.new([vt[i], vt[j], vap])
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        return register_mesh(name, bm, obj_id=3, occ_r=True, wire_group="bridge_body")

    build_cutwater("Bridge_Cutwater_Pier1", 498, 584, 606, 405, 422, 413, 360, 326)
    build_cutwater("Bridge_Cutwater_Pier2", 818, 904, 918, 396, 412, 404, 350, 320)

    # Bridge Parapet Wall (ID = 4)
    par_xs = sorted(set(x for x, _ in parapet_top_pts if 158 <= x <= 1202) | set(x for x, _ in string_course_pts))
    build_vertical_strip_solid(
        "Bridge_Parapet_Wall", par_xs,
        lambda x: interp_piecewise(parapet_top_pts, x),
        lambda x: interp_piecewise(string_course_pts, x),
        br_front_pt, br_front_n,
        (br_back_n.x * 0.72, br_back_n.y * 0.72, 0.0),
        obj_id=4, occ_r=True, wire_group="bridge_parapet",
    )

    build_vertical_strip_solid(
        "Bridge_Left_Wall_Wing", [0, 80, 110, 158],
        lambda x: interp_piecewise(parapet_top_pts, x),
        lambda x: 268.0,
        br_front_pt, br_front_n,
        (br_back_n.x * 0.72, br_back_n.y * 0.72, 0.0),
        obj_id=6, occ_r=True, wire_group="left_quay",
    )
    build_vertical_strip_solid(
        "Bridge_Right_Wall_Wing", [1202, 1245, 1285, 1344],
        lambda x: interp_piecewise(parapet_top_pts, x),
        lambda x: 295.0,
        br_front_pt, br_front_n,
        (br_back_n.x * 0.72, br_back_n.y * 0.72, 0.0),
        obj_id=7, occ_r=True, wire_group="far_quay",
    )

    # 3 Bronze Braziers (ID = 4) — unprojected directly onto exact far/near parapet planes
    far_par_pt = (br_front_pt[0] + br_back_n.x * 4.8, br_front_pt[1] + br_back_n.y * 4.8, 0.0)
    near_par_pt = (br_front_pt[0] + br_back_n.x * 0.35, br_front_pt[1] + br_back_n.y * 0.35, 0.0)
    build_revolved_brazier("Bridge_Brazier_1", 492.0, 181.0, far_par_pt, br_front_n, 40.0, 15.0, 26.0, obj_id=4)
    build_revolved_brazier("Bridge_Brazier_2", 564.0, 174.0, near_par_pt, br_front_n, 48.0, 18.0, 35.0, obj_id=4)
    build_revolved_brazier("Bridge_Brazier_3", 879.0, 182.0, near_par_pt, br_front_n, 42.0, 16.0, 30.0, obj_id=4)

    # WALK_SURFACE_BRIDGE: Unprojected DIRECTLY onto the roadway centerline plane (br_front_pt + 2.0*br_back_n)!
    # Because we evaluate coping height at the EXACT projected pixel x (zero parallax mismatch!),
    # every 1.74m walker exposes 43-45% of their body cleanly above the stepped parapet coping across u=0.11..0.945!
    br_road_pt = (br_front_pt[0] + br_back_n.x * 2.0, br_front_pt[1] + br_back_n.y * 2.0, 0.0)
    bm_wbr = bmesh.new()
    road_xs = sorted(set(
        [110 + i * 24 for i in range(51)]
        + [x for x, _ in parapet_top_pts if 110 <= x <= 1310]
    ))
    road_front_v, road_back_v = [], []
    for px in road_xs:
        py_coping = interp_piecewise(parapet_top_pts, px)
        p_center = Vector(cm.unproject_plane(px, py_coping, br_road_pt, br_front_n))
        # Solve exact roadway Z so foot projects to py_coping + 0.545 * h_px (~45.5% visible above coping!)
        z_est = cm.solve_z_at_xy(p_center.x, p_center.y, py_coping + 18.5)
        h_est = cm.project_height_px((p_center.x, p_center.y, z_est), 1.74)
        z_road = cm.solve_z_at_xy(p_center.x, p_center.y, py_coping + 0.545 * h_est)
        p_f = Vector((p_center.x - br_back_n.x * 1.8, p_center.y - br_back_n.y * 1.8, z_road))
        p_b = Vector((p_center.x + br_back_n.x * 1.8, p_center.y + br_back_n.y * 1.8, z_road))
        road_front_v.append(bm_wbr.verts.new(p_f))
        road_back_v.append(bm_wbr.verts.new(p_b))
    for i in range(len(road_xs) - 1):
        bm_wbr.faces.new([road_front_v[i], road_front_v[i + 1], road_back_v[i + 1], road_back_v[i]])
    register_mesh("WALK_SURFACE_BRIDGE", bm_wbr, obj_id=0, col=col_walk)

    # =========================================================================
    # 3. FOREGROUND WOODEN DOCK & 7 VISIBLE MOORING POSTS (ID = 5)
    # =========================================================================
    dock_deck_2d = [(312, 566), (782, 514), (1001, 597), (385, 682)]
    build_horizontal_slab("FG_Dock_Deck", dock_deck_2d, Z_DOCK, Z_DOCK - 0.19, 5, occ_r=True, occ_b=True, wire_group="fg_dock")

    dock_bl = Vector(cm.unproject_z(312, 566, Z_DOCK))
    dock_br = Vector(cm.unproject_z(782, 514, Z_DOCK))
    dock_fr = Vector(cm.unproject_z(996, 596, Z_DOCK))
    dock_fl = Vector(cm.unproject_z(385, 682, Z_DOCK))
    dir_in = (dock_bl - dock_fl).normalized()
    dir_left = (dock_fl - dock_fr).normalized()
    build_beam_between("FG_Dock_Front_Beam", dock_fl + dir_in * 0.24 + Vector((0, 0, -0.32)), dock_fr + dir_in * 0.24 + dir_left * 0.15 + Vector((0, 0, -0.32)), 0.13, 0.13, 5, occ_r=True, occ_b=True, wire_group="fg_dock")
    build_beam_between("FG_Dock_Right_Beam", dock_br + dir_left * 0.24 + Vector((0, 0, -0.28)), dock_fr + dir_left * 0.24 + dir_in * 0.10 + Vector((0, 0, -0.28)), 0.11, 0.11, 5, occ_r=True, occ_b=True, wire_group="fg_dock")

    build_vertical_cylinder("FG_Dock_Post_B1", 521, 543, Z_DOCK, -0.4, 512, 0.150, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.22)
    build_vertical_cylinder("FG_Dock_Post_B2", 657, 528, Z_DOCK, -0.4, 499, 0.150, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.22)
    build_vertical_cylinder("FG_Dock_Post_B3", 778, 514, Z_DOCK, -0.4, 483, 0.165, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.22)

    _, f1_pos, _ = build_vertical_cylinder("FG_Dock_Post_F1", 502, 675, Z_DOCK, -0.5, 634, 0.188, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.25)
    _, f2_pos, _ = build_vertical_cylinder("FG_Dock_Post_F2", 676, 732, Z_WATER, -0.5, 612, 0.190, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.25)
    _, f3_pos, _ = build_vertical_cylinder("FG_Dock_Post_F3", 824, 703, Z_WATER, -0.5, 585, 0.185, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.25)
    _, f4_pos, _ = build_vertical_cylinder("FG_Dock_Post_F4", 971, 674, Z_WATER, -0.5, 551, 0.185, 5, occ_r=True, occ_b=True, wire_group="fg_dock", obstacle_group="dock", obstacle_pad=0.25)

    for idx_f, fp in enumerate([f1_pos, f2_pos, f3_pos, f4_pos], start=1):
        build_beam_between(f"FG_Dock_Ear_F{idx_f}", Vector((fp[0], fp[1], Z_DOCK - 0.40)) + dir_in * 0.48, Vector((fp[0], fp[1], Z_DOCK - 0.40)) - dir_in * 0.32, 0.095, 0.095, 5, occ_r=True, occ_b=True, wire_group="fg_dock")

    bm_rc = bmesh.new()
    z_col_bot = cm.solve_z_at_xy(f4_pos[0], f4_pos[1], 594)
    z_col_top = cm.solve_z_at_xy(f4_pos[0], f4_pos[1], 572)
    bmesh.ops.create_cone(bm_rc, cap_ends=True, cap_tris=False, segments=18, radius1=0.230, radius2=0.230, depth=(z_col_top - z_col_bot))
    for v in bm_rc.verts:
        v.co += Vector((f4_pos[0], f4_pos[1], 0.5 * (z_col_bot + z_col_top)))
    register_mesh("FG_Dock_F4_RopeCollar", bm_rc, 5, occ_r=True, occ_b=True, wire_group="fg_dock")

    rope_c = Vector(cm.unproject_z(394, 568, Z_DOCK))
    bm_rp = bmesh.new()
    segs_u, segs_v = 20, 10
    R_maj, r_min = 0.37, 0.135
    rings_rp = []
    for iu in range(segs_u):
        au = 2.0 * math.pi * iu / segs_u
        cu, su = math.cos(au), math.sin(au)
        ring = []
        for iv in range(segs_v):
            av = 2.0 * math.pi * iv / segs_v
            rr = R_maj + r_min * math.cos(av)
            zz = Z_DOCK + r_min * 0.82 * (1.0 + math.sin(av))
            ring.append(bm_rp.verts.new(Vector((rope_c.x + rr * cu, rope_c.y + rr * su, zz))))
        rings_rp.append(ring)
    for iu in range(segs_u):
        iun = (iu + 1) % segs_u
        for iv in range(segs_v):
            ivn = (iv + 1) % segs_v
            bm_rp.faces.new([rings_rp[iu][iv], rings_rp[iun][iv], rings_rp[iun][ivn], rings_rp[iu][ivn]])
    register_mesh("FG_Dock_Coiled_Rope", bm_rp, 5, occ_r=True, occ_b=True, wire_group="fg_dock")
    obstacle_cylinders.append({"name": "FG_Dock_Coiled_Rope", "group": "dock", "x": rope_c.x, "y": rope_c.y, "z_min": Z_DOCK, "z_max": Z_DOCK + 0.35, "radius": R_maj + r_min + 0.25})

    walk_dock_2d = [(230, 585), (312, 566), (782, 514), (960, 590), (385, 682), (245, 700)]
    bm_wd = bmesh.new()
    bm_wd.faces.new([bm_wd.verts.new(Vector(cm.unproject_z(px, py, Z_DOCK))) for px, py in walk_dock_2d])
    bmesh.ops.triangulate(bm_wd, faces=bm_wd.faces[:])
    register_mesh("WALK_SURFACE_DOCK", bm_wd, obj_id=0, col=col_walk)

    # =========================================================================
    # 4. HANGING LANTERN WOODEN POST (ID = 9)
    # =========================================================================
    _, lp_base, _ = build_vertical_cylinder("Lantern_Post_Shaft", 346, 562, Z_DOCK, Z_DOCK - 0.1, 342, 0.112, 9, occ_r=True, wire_group="left_quay", obstacle_group="dock", obstacle_pad=0.35)
    z_arm = cm.solve_z_at_xy(lp_base[0], lp_base[1], 358)
    z_br_lo = cm.solve_z_at_xy(lp_base[0], lp_base[1], 396)
    build_beam_between("Lantern_Post_Crossarm", Vector((lp_base[0] - 0.17, lp_base[1], z_arm)), Vector((lp_base[0] + 0.72, lp_base[1], z_arm)), 0.075, 0.085, 9, occ_r=True, wire_group="left_quay")
    build_beam_between("Lantern_Post_Brace", Vector((lp_base[0] + 0.06, lp_base[1], z_br_lo)), Vector((lp_base[0] + 0.48, lp_base[1], z_arm - 0.04)), 0.055, 0.055, 9, occ_r=True, wire_group="left_quay")
    z_tr_top = cm.solve_z_at_xy(lp_base[0], lp_base[1], 526)
    for dx_s, dy_s in [(-0.31, 0.0), (0.33, 0.05), (0.0, -0.25)]:
        build_beam_between(f"Lantern_Strut_{dx_s:.2f}", Vector((lp_base[0], lp_base[1], z_tr_top)), Vector((lp_base[0] + dx_s, lp_base[1] + dy_s, Z_DOCK)), 0.052, 0.052, 9, occ_r=True, wire_group="left_quay")

    # =========================================================================
    # 5. LEFT STONE QUAY, STEPS, STALL, AMPHORAE & BARRELS (ID = 6)
    # =========================================================================
    left_lower_quay_2d = [(0, 525), (412, 534), (412, 558), (312, 566), (385, 682), (424, 756), (0, 756)]
    build_horizontal_slab("Left_Lower_Quay", left_lower_quay_2d, Z_DOCK, -0.5, 6, occ_r=True, wire_group="left_quay")

    left_wall_wl_2d = [(0, 410), (276, 410), (312, 424), (350, 442), (386, 456), (404, 472), (412, 540), (312, 566), (0, 566)]
    bm_lq = bmesh.new()
    lq_bot, lq_top = [], []
    for px, py in left_wall_wl_2d:
        p0 = cm.unproject_z(px, py, Z_WATER)
        lq_bot.append(bm_lq.verts.new(Vector((p0[0], p0[1], -0.4))))
        lq_top.append(bm_lq.verts.new(Vector((p0[0], p0[1], Z_LEFT_UPPER))))
    bm_lq.faces.new(lq_top)
    bm_lq.faces.new(list(reversed(lq_bot)))
    for i in range(len(lq_top)):
        j = (i + 1) % len(lq_top)
        bm_lq.faces.new([lq_bot[i], lq_bot[j], lq_top[j], lq_top[i]])
    bmesh.ops.triangulate(bm_lq, faces=bm_lq.faces[:])
    register_mesh("Left_Upper_Quay_Wall", bm_lq, 6, occ_r=True, wire_group="left_quay")

    boulder_2d = [(400, 476), (430, 478), (456, 511), (444, 521), (412, 523), (398, 510)]
    build_horizontal_slab("Left_Shore_Boulder", boulder_2d, 0.85, -0.4, 6, occ_r=True, wire_group="left_quay")

    fg_crates_2d = [(0, 596), (112, 598), (242, 622), (250, 756), (0, 756)]
    build_horizontal_slab("Left_FG_Crates_Amphorae", fg_crates_2d, 2.35, Z_DOCK - 0.1, 6, occ_r=True, wire_group="left_quay")

    stall_plane_pt = cm.unproject_z(160, 455, Z_LEFT_UPPER)
    stall_canopy_2d = [(0, 256), (132, 248), (252, 316), (248, 344), (122, 342), (0, 336)]
    build_extruded_poly_on_plane("Left_Stall_Canopy", stall_canopy_2d, stall_plane_pt, (0.0, 1.0, 0.0), (0.0, 3.2, 0.0), 6, occ_r=True, wire_group="left_quay")
    build_vertical_cylinder("Left_Stall_Post_L", 104, 478, Z_LEFT_UPPER, Z_LEFT_UPPER - 0.2, 304, 0.11, 6, occ_r=True, wire_group="left_quay")
    build_vertical_cylinder("Left_Stall_Post_R", 235, 452, Z_LEFT_UPPER, Z_LEFT_UPPER - 0.2, 290, 0.10, 6, occ_r=True, wire_group="left_quay")
    build_extruded_poly_on_plane("Left_Stall_Backdrop", [(0, 200), (158, 208), (158, 460), (0, 460)], (0.0, stall_plane_pt[1] + 2.5, 0.0), (0.0, 1.0, 0.0), (0.0, 4.0, 0.0), 6, occ_r=True, wire_group="left_quay")
    for b_idx, (bx, by_base, by_top, rad) in enumerate([
        (135, 452, 398, 0.22), (175, 456, 396, 0.24), (212, 458, 398, 0.23),
        (268, 454, 412, 0.28), (298, 456, 415, 0.26),
    ]):
        build_vertical_cylinder(f"Left_Barrel_{b_idx}", bx, by_base, Z_LEFT_UPPER, Z_LEFT_UPPER - 0.1, by_top, rad, 6, occ_r=True, wire_group="left_quay")

    # =========================================================================
    # 6. RIGHT FAR-SHORE QUAY, HOUSE, AWNING/POSTS, 3 BARREL CLUSTERS (ID = 7) & JETTY (ID = 8)
    # =========================================================================
    bm_rq = bmesh.new()
    rq_front_pts = [
        (1055, 395), (1086, 405), (1145, 411), (1208, 422), (1236, 429),
        (1264, 434), (1298, 443), (1344, 451), (1410, 458),
    ]
    rq_top_front, rq_bot_front = [], []
    for px, py in rq_front_pts:
        p0 = cm.unproject_z(px, py, Z_WATER)
        rq_bot_front.append(bm_rq.verts.new(Vector((p0[0], p0[1], -0.4))))
        rq_top_front.append(bm_rq.verts.new(Vector((p0[0], p0[1] + 0.55, Z_FAR_QUAY))))
    p_back_r = cm.unproject_z(1410, 355, Z_FAR_QUAY)
    p_back_l = cm.unproject_z(1055, 355, Z_FAR_QUAY)
    v_br_top = bm_rq.verts.new(Vector((p_back_r[0] + 5.0, p_back_r[1] + 12.0, Z_FAR_QUAY)))
    v_bl_top = bm_rq.verts.new(Vector((p_back_l[0] - 1.0, p_back_l[1] + 12.0, Z_FAR_QUAY)))
    v_br_bot = bm_rq.verts.new(Vector((p_back_r[0] + 5.0, p_back_r[1] + 12.0, -0.4)))
    v_bl_bot = bm_rq.verts.new(Vector((p_back_l[0] - 1.0, p_back_l[1] + 12.0, -0.4)))
    ring_t = rq_top_front + [v_br_top, v_bl_top]
    ring_b = rq_bot_front + [v_br_bot, v_bl_bot]
    bm_rq.faces.new(ring_t)
    bm_rq.faces.new(list(reversed(ring_b)))
    for i in range(len(ring_t)):
        j = (i + 1) % len(ring_t)
        bm_rq.faces.new([ring_b[i], ring_b[j], ring_t[j], ring_t[i]])
    bmesh.ops.triangulate(bm_rq, faces=bm_rq.faces[:])
    register_mesh("FarQuay_Terrace_Bank", bm_rq, 7, occ_r=True, wire_group="far_quay")

    # Crisp foreground occluder for Stone Stairs & Right Quay Wall Lip (tracks exact shoreline Y - 0.25m across x=1204..1380!)
    bm_sl = bmesh.new()
    sl_specs = [
        (1204, 405, 422), (1236, 406.5, 429), (1264, 408, 434),
        (1298, 410, 443), (1344, 412, 451), (1385, 414, 456),
    ]
    sl_ft, sl_fb, sl_bt, sl_bb = [], [], [], []
    for sx, sy_t, sy_b in sl_specs:
        pb = cm.unproject_z(sx, sy_b, Z_WATER)
        y_front = pb[1] - 0.75
        zt = cm.solve_z_at_xy(pb[0], y_front, sy_t)
        sl_ft.append(bm_sl.verts.new(Vector((pb[0], y_front, zt))))
        sl_fb.append(bm_sl.verts.new(Vector((pb[0], y_front, -0.3))))
        sl_bt.append(bm_sl.verts.new(Vector((pb[0], y_front + 0.45, zt))))
        sl_bb.append(bm_sl.verts.new(Vector((pb[0], y_front + 0.45, -0.3))))
    for i in range(len(sl_specs) - 1):
        bm_sl.faces.new([sl_ft[i], sl_ft[i + 1], sl_fb[i + 1], sl_fb[i]])
        bm_sl.faces.new([sl_bt[i + 1], sl_bt[i], sl_bb[i], sl_bb[i + 1]])
        bm_sl.faces.new([sl_ft[i], sl_bt[i], sl_bt[i + 1], sl_ft[i + 1]])
        bm_sl.faces.new([sl_fb[i + 1], sl_bb[i + 1], sl_bb[i], sl_fb[i]])
    bm_sl.faces.new([sl_ft[0], sl_fb[0], sl_bb[0], sl_bt[0]])
    bm_sl.faces.new([sl_ft[-1], sl_bt[-1], sl_bb[-1], sl_fb[-1]])
    register_mesh("FarQuay_Stairs_Lip_Occ", bm_sl, 7, occ_r=True, occ_g=True, wire_group="far_quay")

    house_base_pt = cm.unproject_z(1240, 380, Z_FAR_QUAY)
    house_poly_2d = [(1172, 304), (1168, 294), (1208, 266), (1316, 266), (1355, 288), (1355, 386), (1174, 380)]
    build_extruded_poly_on_plane("FarQuay_House", house_poly_2d, house_base_pt, (0.0, 1.0, 0.0), (0.0, 6.5, 0.0), 7, occ_r=True, wire_group="far_quay")
    build_extruded_poly_on_plane("FarQuay_Bridge_Nook_Wall", [(1125, 250), (1205, 265), (1176, 378), (1072, 378), (1072, 260)], (house_base_pt[0], house_base_pt[1] + 2.0, 0.0), (0.0, 1.0, 0.0), (0.0, 5.0, 0.0), 7, occ_r=True, wire_group="far_quay")

    awning_pt = cm.unproject_z(1195, 382, Z_FAR_QUAY)
    build_extruded_poly_on_plane("FarQuay_Awning", [(1146, 330), (1188, 316), (1248, 322), (1222, 342), (1146, 338)], (awning_pt[0], awning_pt[1] - 0.2, 0.0), (0.0, 1.0, 0.0), (0.0, 2.2, 0.0), 7, occ_r=True, wire_group="far_quay")

    build_vertical_cylinder("FarQuay_Awning_Post_L", 1152, 376, Z_FAR_QUAY, Z_FAR_QUAY - 0.1, 324, 0.10, 7, occ_r=True, occ_g=True, wire_group="far_quay", obstacle_group="farQuay", obstacle_pad=0.35)
    build_vertical_cylinder("FarQuay_Awning_Post_R", 1222, 383, Z_FAR_QUAY, Z_FAR_QUAY - 0.1, 332, 0.10, 7, occ_r=True, occ_g=False, wire_group="far_quay", obstacle_group="farQuay", obstacle_pad=0.35)
    build_vertical_cylinder("FarQuay_Shed_Post_R", 1328, 386, Z_FAR_QUAY, Z_FAR_QUAY - 0.1, 330, 0.10, 7, occ_r=True, occ_g=True, wire_group="far_quay", obstacle_group="farQuay", obstacle_pad=0.35)

    for idx_a, (bx, by_b, by_t, br) in enumerate([(1168, 378, 355, 0.34), (1188, 379, 352, 0.36), (1208, 380, 358, 0.32)]):
        build_vertical_cylinder(f"FarQuay_Barrel_A{idx_a}", bx, by_b, Z_FAR_QUAY, Z_FAR_QUAY - 0.1, by_t, br, 7, occ_r=True, occ_g=False, wire_group="far_quay", obstacle_group="farQuay", obstacle_pad=0.45)
    for idx_b, (bx, by_b, by_t, br) in enumerate([(1272, 385, 362, 0.32), (1290, 384, 360, 0.32), (1308, 386, 358, 0.36), (1330, 386, 362, 0.34)]):
        build_vertical_cylinder(f"FarQuay_Barrel_B{idx_b}", bx, by_b, Z_FAR_QUAY, Z_FAR_QUAY - 0.1, by_t, br, 7, occ_r=True, occ_g=True, wire_group="far_quay", obstacle_group="farQuay", obstacle_pad=0.45)
    for idx_c, (bx, by_b, by_t, br) in enumerate([(1108, 372, 356, 0.36), (1128, 373, 353, 0.36)]):
        build_vertical_cylinder(f"FarQuay_Barrel_C{idx_c}", bx, by_b, Z_FAR_QUAY, Z_FAR_QUAY - 0.1, by_t, br, 7, occ_r=True, occ_g=False, wire_group="far_quay", obstacle_group="farQuay", obstacle_pad=0.40)

    # SMALL WOODEN JETTY (ID = 8, Z = Z_FAR_JETTY = 0.84m)
    jetty_deck_2d = [(1118, 405), (1214, 409), (1204, 417), (1153, 421), (1086, 415)]
    build_horizontal_slab("FarJetty_Deck", jetty_deck_2d, Z_FAR_JETTY, Z_FAR_JETTY - 0.24, 8, occ_r=True, occ_g=False, wire_group="far_jetty")
    j_lip_pt = cm.unproject_z(1130, 418, Z_FAR_JETTY)
    build_vertical_strip_solid(
        "FarJetty_Front_Lip_Occ", [1086, 1120, 1153, 1180, 1204],
        lambda x: interp_piecewise([(1086, 416), (1153, 422), (1204, 418)], x),
        lambda x: interp_piecewise([(1086, 425), (1153, 431), (1204, 426)], x),
        (j_lip_pt[0], j_lip_pt[1] - 0.12, 0.0), (0.0, 1.0, 0.0), (0.0, 0.25, 0.0),
        obj_id=8, occ_r=True, occ_g=True, wire_group="far_jetty",
    )
    build_vertical_cylinder("FarJetty_Post_P1", 1086.5, 433, Z_WATER, -0.4, 398, 0.14, 8, occ_r=True, occ_g=True, wire_group="far_jetty", obstacle_group="farJetty", obstacle_pad=0.22)
    build_vertical_cylinder("FarJetty_Post_P2", 1118.0, 405, Z_FAR_JETTY, -0.4, 390, 0.14, 8, occ_r=True, occ_g=False, wire_group="far_jetty", obstacle_group="farJetty", obstacle_pad=0.22)
    build_vertical_cylinder("FarJetty_Post_P3", 1153.0, 442, Z_WATER, -0.4, 390, 0.15, 8, occ_r=True, occ_g=True, wire_group="far_jetty", obstacle_group="farJetty", obstacle_pad=0.22)
    build_vertical_cylinder("FarJetty_Post_P4", 1202.0, 433, Z_WATER, -0.4, 395, 0.14, 8, occ_r=True, occ_g=True, wire_group="far_jetty", obstacle_group="farJetty", obstacle_pad=0.22)

    walk_fq_2d = [(1232, 390), (1258, 391), (1258, 401), (1232, 400)]
    bm_wfq = bmesh.new()
    bm_wfq.faces.new([bm_wfq.verts.new(Vector(cm.unproject_z(px, py, Z_FAR_QUAY))) for px, py in walk_fq_2d])
    bmesh.ops.triangulate(bm_wfq, faces=bm_wfq.faces[:])
    register_mesh("WALK_SURFACE_FAR_QUAY", bm_wfq, obj_id=0, col=col_walk)

    walk_fj_2d = [(1092, 408), (1152, 408), (1152, 417), (1092, 414)]
    bm_wfj = bmesh.new()
    bm_wfj.faces.new([bm_wfj.verts.new(Vector(cm.unproject_z(px, py, Z_FAR_JETTY))) for px, py in walk_fj_2d])
    bmesh.ops.triangulate(bm_wfj, faces=bm_wfj.faces[:])
    register_mesh("WALK_SURFACE_FAR_JETTY", bm_wfj, obj_id=0, col=col_walk)

    # =========================================================================
    # 7. UPSTREAM RIVERBANKS, ARCH 2 HOUSE/JETTY, ARCH 3 BANK & CANYON CLIFFS (ID = 1)
    # =========================================================================
    a1_bank_pts = [(250, 370), (276, 366), (320, 355), (365, 349), (415, 342), (468, 346), (520, 355)]
    build_vertical_strip_solid("Upstream_Bank_Arch1", [x for x, _ in a1_bank_pts], lambda x: 220.0, lambda x: interp_piecewise(a1_bank_pts, x), (0.0, 82.0, 0.0), (0.0, 1.0, 0.0), (0.0, 25.0, 0.0), 1, wire_group="bg_cliffs")

    a2_bank_pts = [(585, 344), (602, 338), (642, 326), (688, 314), (735, 306)]
    build_vertical_strip_solid("Upstream_Bank_Arch2_Left", [x for x, _ in a2_bank_pts], lambda x: 200.0, lambda x: interp_piecewise(a2_bank_pts, x), (0.0, 115.0, 0.0), (0.0, 1.0, 0.0), (0.0, 35.0, 0.0), 1, wire_group="bg_cliffs")

    a2_hj_top = [(656, 354), (718, 346), (724, 272), (792, 270), (842, 270)]
    a2_hj_bot = [(656, 361), (685, 365), (735, 369), (788, 366), (842, 366)]
    build_vertical_strip_solid("Upstream_Arch2_House_Jetty", [656, 685, 718, 724, 735, 788, 842], lambda x: interp_piecewise(a2_hj_top, x), lambda x: interp_piecewise(a2_hj_bot, x), (0.0, 86.0, 0.0), (0.0, 1.0, 0.0), (0.0, 18.0, 0.0), 1, wire_group="bg_cliffs")

    a3_bank_pts = [(910, 364), (945, 371), (985, 379), (1025, 388), (1055, 395), (1085, 398)]
    build_vertical_strip_solid("Upstream_Arch3_Bank_House", [x for x, _ in a3_bank_pts], lambda x: 240.0, lambda x: interp_piecewise(a3_bank_pts, x), (0.0, 72.0, 0.0), (0.0, 1.0, 0.0), (0.0, 20.0, 0.0), 1, wire_group="bg_cliffs")

    sky_ridge_pts = [(0, 0), (295, 0), (355, 18), (425, 34), (505, 42), (578, 44), (620, 26), (690, 14), (758, 0), (1344, 0)]
    canyon_bot_pts = [(0, 320), (260, 320), (520, 320), (724, 308), (920, 325), (1120, 330), (1344, 340)]
    canyon_xs = sorted(set(x for x, _ in sky_ridge_pts) | set(x for x, _ in canyon_bot_pts))
    build_vertical_strip_solid("BG_Canyon_Cliffs_Skyline", canyon_xs, lambda x: interp_piecewise(sky_ridge_pts, x), lambda x: interp_piecewise(canyon_bot_pts, x), (0.0, 140.0, 0.0), (0.0, 1.0, 0.0), (0.0, 30.0, 0.0), 1, wire_group="bg_cliffs")

    # =========================================================================
    # 8. OPTIONAL SHIP WATERLINE PROXY (ID = 10, HIDDEN during final exports!)
    # =========================================================================
    with open(os.path.join(PROPS_DIR, "props_meta.json"), "r") as f:
        props_meta = json.load(f)
    keel_uv = props_meta["ship"]["keelCurveUv"]
    ship_wl_2d = [(u * W, v * H) for u, v in keel_uv] + [(1216, 540), (1050, 505), (853, 520)]
    bm_sh = bmesh.new()
    sh_t = [bm_sh.verts.new(Vector((cm.unproject_z(px, py, Z_WATER)[0], cm.unproject_z(px, py, Z_WATER)[1], 2.2))) for px, py in ship_wl_2d]
    sh_b = [bm_sh.verts.new(Vector((cm.unproject_z(px, py, Z_WATER)[0], cm.unproject_z(px, py, Z_WATER)[1], -0.2))) for px, py in ship_wl_2d]
    bm_sh.faces.new(sh_t)
    bm_sh.faces.new(list(reversed(sh_b)))
    for i in range(len(sh_t)):
        j = (i + 1) % len(sh_t)
        bm_sh.faces.new([sh_b[i], sh_b[j], sh_t[j], sh_t[i]])
    bmesh.ops.triangulate(bm_sh, faces=bm_sh.faces[:])
    ship_obj = register_mesh("Ship_Waterline_Proxy", bm_sh, obj_id=10, col=col_opt)
    ship_obj.hide_render = True
    ship_obj.hide_viewport = True

    for obj in col_walk.objects:
        obj.hide_render = True

    # =========================================================================
    # RENDER PASS 1: 0-AA Exact Integer Object-IDs (1spp BOX filter, Raw)
    # =========================================================================
    id_mats = {cid: make_emission_mat(f"Mat_ID_{cid}", (cid / 255.0, cid / 255.0, cid / 255.0, 1.0)) for cid in range(11)}
    for rec in proxy_records:
        rec["obj"].data.materials.clear()
        rec["obj"].data.materials.append(id_mats[rec["id"]])

    scene.cycles.samples = 1
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.filepath = os.path.join(TMP_DIR, "raw_object_id.png")
    bpy.ops.render.render(write_still=True)

    # =========================================================================
    # RENDER PASS 2: 16-Sample Silky-AA Water Mask
    # =========================================================================
    mat_white = make_emission_mat("Mat_White", (1.0, 1.0, 1.0, 1.0))
    mat_black = make_emission_mat("Mat_Black", (0.0, 0.0, 0.0, 1.0))
    for rec in proxy_records:
        rec["obj"].data.materials.clear()
        rec["obj"].data.materials.append(mat_white if rec["id"] == 2 else mat_black)

    scene.cycles.samples = 16
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.1
    scene.render.filepath = os.path.join(TMP_DIR, "raw_water_aa.png")
    bpy.ops.render.render(write_still=True)

    # =========================================================================
    # RENDER PASS 3: 16-Sample Silky-AA 3-Channel Occluder Masks (R, G, B)
    # =========================================================================
    occ_mat_cache = {}
    for rec in proxy_records:
        key = (1 if rec["occ_r"] else 0, 1 if rec["occ_g"] else 0, 1 if rec["occ_b"] else 0)
        if key not in occ_mat_cache:
            occ_mat_cache[key] = make_emission_mat(
                f"Mat_Occ_{key[0]}{key[1]}{key[2]}",
                (float(key[0]), float(key[1]), float(key[2]), 1.0),
            )
        rec["obj"].data.materials.clear()
        rec["obj"].data.materials.append(occ_mat_cache[key])

    scene.render.filepath = os.path.join(TMP_DIR, "raw_occluder_aa.png")
    bpy.ops.render.render(write_still=True)

    # =========================================================================
    # EXPORT 3D WIREFRAME EDGES PROJECTED THROUGH CAMERA
    # =========================================================================
    wire_edges = {}
    for rec in proxy_records:
        grp = rec["wire_group"]
        if not grp or grp in ("water", "bg_cliffs"):
            continue
        obj = rec["obj"]
        mat_w = obj.matrix_world
        segs = wire_edges.setdefault(grp, [])
        bm_tmp = bmesh.new()
        bm_tmp.from_mesh(obj.data)
        bm_tmp.edges.ensure_lookup_table()
        for e in bm_tmp.edges:
            is_sharp = (len(e.link_faces) < 2)
            if not is_sharp and len(e.link_faces) == 2:
                is_sharp = (e.calc_face_angle(0.0) > math.radians(22.0))
            if not is_sharp:
                continue
            v0 = mat_w @ e.verts[0].co
            v1 = mat_w @ e.verts[1].co
            p0 = cm.project((v0.x, v0.y, v0.z))
            p1 = cm.project((v1.x, v1.y, v1.z))
            if p0[2] > 0.5 and p1[2] > 0.5:
                segs.append([round(p0[0], 1), round(p0[1], 1), round(p1[0], 1), round(p1[1], 1)])
        bm_tmp.free()

    with open(os.path.join(TMP_DIR, "wireframe_edges.json"), "w") as f:
        json.dump(wire_edges, f)

    # =========================================================================
    # RAYCAST ALL 5 L3 WALK PATHS STRICTLY ONTO `WALK_SURFACE_*` MESHES
    # =========================================================================
    for obj in col_proxy.objects:
        obj.hide_viewport = True
    for obj in col_walk.objects:
        obj.hide_viewport = True

    def raycast_route_xy(surface_name, world_xy_samples, z_cast_top, phys_h_m, obstacle_group, clip_mode):
        surf_obj = bpy.data.objects[surface_name]
        surf_obj.hide_viewport = False
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()

        pts_out = []
        rejected = 0
        for wx, wy in world_xy_samples:
            origin_top = Vector((wx, wy, z_cast_top))
            hit, loc, norm, _, hit_obj, _ = scene.ray_cast(depsgraph, origin_top, Vector((0.0, 0.0, -1.0)))
            if not hit or hit_obj != surf_obj or norm.z < 0.7:
                rejected += 1
                continue

            min_obs_dist = 999.0
            collides = False
            for obs in obstacle_cylinders:
                if obstacle_group and obs["group"] != obstacle_group:
                    continue
                if loc.z + phys_h_m < obs["z_min"] or loc.z > obs["z_max"]:
                    continue
                d_xy = math.hypot(loc.x - obs["x"], loc.y - obs["y"]) - obs["radius"]
                if d_xy < min_obs_dist:
                    min_obs_dist = d_xy
                if d_xy < 0.0:
                    collides = True
            if collides:
                rejected += 1
                continue

            proj_x, proj_y, z_cam = cm.project((loc.x, loc.y, loc.z))
            h_px = cm.project_height_px((loc.x, loc.y, loc.z), phys_h_m)
            back_h = h_px * z_cam / cm.f
            pts_out.append({
                "u": round(proj_x / W, 5),
                "v": round(proj_y / H, 5),
                "depth": round(max(0.02, min(0.98, z_cam / 100.0)), 4),
                "heightPx": round(h_px, 2),
                "physHeightM": round(back_h, 4),
                "targetPhysHeightM": round(phys_h_m, 4),
                "worldPos": [round(loc.x, 4), round(loc.y, 4), round(loc.z, 4)],
                "camDistM": round(z_cam, 4),
                "normalZ": round(norm.z, 4),
                "minObstacleDistM": round(min_obs_dist if min_obs_dist < 500 else 10.0, 3),
            })

        surf_obj.hide_viewport = True
        return {
            "clipMode": clip_mode,
            "surfaceMesh": surface_name,
            "rejectedSamples": rejected,
            "pts": pts_out,
        }

    # 1. Bridge route: 16 waypoints spanning u = 0.11..0.945 (x = 148..1268), unprojected DIRECTLY on br_road_pt!
    bridge_xs = [148, 220, 300, 380, 455, 535, 625, 724, 815, 918, 995, 1070, 1110, 1175, 1225, 1268]
    bridge_xy = []
    for px in bridge_xs:
        p_c = Vector(cm.unproject_plane(px, interp_piecewise(parapet_top_pts, px), br_road_pt, br_front_n))
        bridge_xy.append((p_c.x, p_c.y))
    route_bridge = raycast_route_xy("WALK_SURFACE_BRIDGE", bridge_xy, 20.0, 1.74, "bridge", 1)

    # 2. FarQuay route (strictly inside sunlit stone doorway corridor x in [1236..1255],
    #    >=10px center clearance from both right awning post x=1226 and right-of-door amphorae x=1265 -> 0px full-body overlap!)
    fq_xy = [cm.unproject_z(px, py, Z_FAR_QUAY)[:2] for px, py in [
        (1236.0, 394.6), (1240.8, 394.9), (1245.5, 395.2), (1250.2, 395.5), (1255.0, 395.8),
    ]]
    route_far_quay = raycast_route_xy("WALK_SURFACE_FAR_QUAY", fq_xy, 10.0, 1.73, "farQuay", 2)

    # 3. FarQuayJetty route (strictly on wooden jetty planks between P1=1086 & P3=1153)
    fj_xy = [cm.unproject_z(px, py, Z_FAR_JETTY)[:2] for px, py in [
        (1100, 410.6), (1109, 411.1), (1118, 411.5), (1127, 412.0), (1136, 412.4), (1146, 412.8),
    ]]
    route_far_jetty = raycast_route_xy("WALK_SURFACE_FAR_JETTY", fj_xy, 10.0, 1.72, "farJetty", 2)

    # 4. dockMain route (u = 0.275..0.422)
    dm_xy = [cm.unproject_z(px, py, Z_DOCK)[:2] for px, py in [
        (370, 621.5), (410, 619.5), (450, 617.5), (490, 615.5), (530, 613.5), (567, 611.8),
    ]]
    route_dock_main = raycast_route_xy("WALK_SURFACE_DOCK", dm_xy, 10.0, 1.74, "dock", 4)

    # 5. dockUpper route (u = 0.485..0.595)
    du_xy = [cm.unproject_z(px, py, Z_DOCK)[:2] for px, py in [
        (652, 585.0), (682, 583.2), (712, 581.4), (742, 579.6), (772, 577.8), (800, 576.0),
    ]]
    route_dock_upper = raycast_route_xy("WALK_SURFACE_DOCK", du_xy, 10.0, 1.74, "dock", 4)

    raw_walk = {
        "routes": {
            "bridge": route_bridge,
            "farQuay": route_far_quay,
            "farQuayJetty": route_far_jetty,
            "dockMain": route_dock_main,
            "dockUpper": route_dock_upper,
        },
        "obstacles": obstacle_cylinders,
    }
    with open(os.path.join(TMP_DIR, "raw_walk_paths.json"), "w") as f:
        json.dump(raw_walk, f, indent=2)

    print("BLENDER_STAGE_OK")


# =============================================================================
# PYTHON 3.12 POST-PROCESS, FLOWMAP, ALIGNMENT AUDIT & OVERLAY GENERATION
# =============================================================================
def run_postprocess(elapsed_sec):
    import cv2
    import numpy as np
    from PIL import Image

    os.makedirs(OUT_DIR, exist_ok=True)
    cm = CamMath(CAM_CFG)

    base_bgr = cv2.imread(os.path.join(CLEAN_DIR, "base.webp"))
    assert base_bgr is not None and base_bgr.shape[:2] == (H, W)

    # 1. Export l3_object_id.png (uint8 grayscale, strictly 0-AA integer IDs 0..9)
    raw_id_bgr = cv2.imread(os.path.join(TMP_DIR, "raw_object_id.png"))
    obj_id = raw_id_bgr[:, :, 2].astype(np.uint8)
    uniq_ids = sorted(int(v) for v in np.unique(obj_id))
    assert all(0 <= v <= 9 for v in uniq_ids), f"Unexpected Object IDs: {uniq_ids}"
    Image.fromarray(obj_id, mode="L").save(os.path.join(OUT_DIR, "l3_object_id.png"), compress_level=6)

    # 2. Load 16-sample AA water mask & compute silky 3D-projected Valve Flowmap (G/B, 128=zero)
    raw_water_bgr = cv2.imread(os.path.join(TMP_DIR, "raw_water_aa.png"))
    water_r = raw_water_bgr[:, :, 2].copy()

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    dx_n = (xx - CX) / cm.f
    dy_n = -(yy - CY) / cm.f
    rx = cm.fwd[0] + dx_n * cm.right[0] + dy_n * cm.up[0]
    ry = cm.fwd[1] + dx_n * cm.right[1] + dy_n * cm.up[1]
    rz = cm.fwd[2] + dx_n * cm.right[2] + dy_n * cm.up[2]

    valid_w = (water_r > 0) & (rz < -1e-4)
    t_z = np.where(valid_w, (Z_WATER - cm.pos[2]) / np.where(valid_w, rz, -1.0), 0.0)
    wx = cm.pos[0] + t_z * rx
    wy = cm.pos[1] + t_z * ry

    # Smooth monotonic downstream 3D velocity field on Z=0 curving gracefully out of all 3 arches
    # toward bottom-right foreground harbor, gently parting around Pier 1, Pier 2, and foreground dock!
    vx = np.full((H, W), 0.42, dtype=np.float64)
    vy = np.full((H, W), -0.91, dtype=np.float64)

    p1_w = cm.unproject_z(560, 412, Z_WATER)
    p2_w = cm.unproject_z(880, 404, Z_WATER)
    dock_c = cm.unproject_z(720, 620, Z_WATER)
    for (ox, oy, sig_x, sig_y, deflect_x) in [
        (p1_w[0], p1_w[1], 5.5, 9.5, 0.16),
        (p2_w[0], p2_w[1], 5.5, 9.5, 0.16),
        (dock_c[0], dock_c[1], 7.0, 6.0, 0.18),
    ]:
        dxo = wx - ox
        dyo = wy - oy
        g = np.exp(-0.5 * ((dxo / sig_x) ** 2 + (dyo / sig_y) ** 2))
        vx += deflect_x * np.tanh(dxo / (sig_x * 0.7)) * g
        vy -= 0.08 * g

    spd3 = np.hypot(vx, vy) + 1e-6
    vx_u = vx / spd3
    vy_u = vy / spd3

    def proj_arr(ax, ay, az):
        vx_c = ax - cm.pos[0]
        vy_c = ay - cm.pos[1]
        vz_c = az - cm.pos[2]
        zc = np.maximum(vx_c * cm.fwd[0] + vy_c * cm.fwd[1] + vz_c * cm.fwd[2], 0.5)
        xc = vx_c * cm.right[0] + vy_c * cm.right[1] + vz_c * cm.right[2]
        yc = vx_c * cm.up[0] + vy_c * cm.up[1] + vz_c * cm.up[2]
        return CX + cm.f * (xc / zc), CY - cm.f * (yc / zc)

    eps = 0.25
    sx1, sy1 = proj_arr(wx, wy, 0.0)
    sx2, sy2 = proj_arr(wx + eps * vx_u, wy + eps * vy_u, 0.0)
    dfx = sx2 - sx1
    dfy = sy2 - sy1
    dnorm = np.hypot(dfx, dfy) + 1e-6

    dist_shore = cv2.distanceTransform((water_r > 127).astype(np.uint8), cv2.DIST_L2, 5)
    shore_damp = np.clip(dist_shore / 16.0, 0.42, 1.0)
    mag_flow = 0.78 * shore_damp
    fx_u8 = np.round(np.where(valid_w, np.clip(128.0 + (dfx / dnorm) * mag_flow * 127.0, 1, 254), 128.0)).astype(np.uint8)
    fy_u8 = np.round(np.where(valid_w, np.clip(128.0 + (dfy / dnorm) * mag_flow * 127.0, 1, 254), 128.0)).astype(np.uint8)

    water_rgb = np.stack([water_r, fx_u8, fy_u8], axis=-1)
    Image.fromarray(water_rgb, mode="RGB").save(os.path.join(OUT_DIR, "l3_water_mask_3d.webp"), format="WEBP", lossless=True, quality=100)

    # 3. Export l3_occluder_3d.webp (lossless RGB WebP)
    raw_occ_bgr = cv2.imread(os.path.join(TMP_DIR, "raw_occluder_aa.png"))
    occ_rgb = cv2.cvtColor(raw_occ_bgr, cv2.COLOR_BGR2RGB)
    Image.fromarray(occ_rgb, mode="RGB").save(os.path.join(OUT_DIR, "l3_occluder_3d.webp"), format="WEBP", lossless=True, quality=100)

    # =========================================================================
    # 4. WATER MASK HARD-GATE AUDIT
    # =========================================================================
    w_bin = (water_r > 127)
    coverage_pct = float(w_bin.mean() * 100.0)

    def count_interior_holes(mask_bool, conn):
        inv = (~mask_bool).astype(np.uint8)
        n_lbl, _, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=conn)
        holes = []
        for i in range(1, n_lbl):
            x, y, w_b, h_b, area = [int(v) for v in stats[i]]
            if x > 0 and y > 0 and (x + w_b) < W and (y + h_b) < H:
                holes.append({"area": area, "bbox": [x, y, w_b, h_b]})
        return holes

    holes_4 = count_interior_holes(w_bin, 4)
    holes_8 = count_interior_holes(w_bin, 8)
    arch1_w = int(w_bin[330:410, 310:480].sum())
    arch2_w = int(w_bin[310:410, 600:820].sum())
    arch3_w = int(w_bin[355:410, 915:1055].sum())

    k3 = np.ones((3, 3), np.uint8)
    def leak_px(ids_list):
        m = np.isin(obj_id, ids_list).astype(np.uint8)
        er = cv2.erode(m, k3, iterations=1) > 0
        return int((water_r[er] > 0).sum())

    fg_dock_leak = leak_px([5])
    bridge_parapet_leak = leak_px([4])
    bridge_body_leak = leak_px([3])
    far_jetty_leak = leak_px([8])

    water_stats = {
        "coveragePct": round(coverage_pct, 2),
        "interiorHoles": len(holes_4),
        "interiorHoles4Conn": len(holes_4),
        "interiorHoles8Conn": len(holes_8),
        "interiorHoleDetails": holes_4[:5],
        "archWaterPx": [arch1_w, arch2_w, arch3_w],
        "fgDockLeakPx": fg_dock_leak,
        "bridgeParapetLeakPx": bridge_parapet_leak,
        "bridgeBodyLeakPx": bridge_body_leak,
        "bridgeLeakPx": bridge_parapet_leak + bridge_body_leak,
        "farJettyLeakPx": far_jetty_leak,
    }

    # =========================================================================
    # 5. LANDMARK EDGE ALIGNMENT AUDIT (Chebyshev distance to painting Sobel edges)
    # =========================================================================
    gray = cv2.cvtColor(base_bgr, cv2.COLOR_BGR2GRAY)
    smooth = cv2.bilateralFilter(gray, 7, 35, 35)
    gx = cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3)
    sobel_mag = np.hypot(gx, gy)
    paint_edges = (sobel_mag >= 75.0).astype(np.uint8)
    dist_cheb = cv2.distanceTransform((1 - paint_edges).astype(np.uint8), cv2.DIST_C, 3)

    landmarks_spec = [
        ("L3_bridge_parapet_braziers", [4]),
        ("L3_bridge_arches_piers", [3, 4]),
        ("L3_fg_dock_posts", [5]),
        ("L3_left_stall_barrels", [6, 9]),
        ("L3_far_quay_barrels_jetty", [7, 8]),
        ("L3_water_shoreline", [2]),
    ]
    landmark_alignment = {}
    for lm_name, ids in landmarks_spec:
        m = np.isin(obj_id, ids).astype(np.uint8)
        bnd = (m - cv2.erode(m, k3, iterations=1)) > 0
        bnd[0, :] = False; bnd[-1, :] = False; bnd[:, 0] = False; bnd[:, -1] = False
        dists = dist_cheb[bnd]
        landmark_alignment[lm_name] = {
            "ids": ids,
            "medianPx": round(float(np.median(dists)), 2) if len(dists) else 999.0,
            "meanPx": round(float(np.mean(dists)), 2) if len(dists) else 999.0,
            "p90Px": round(float(np.percentile(dists, 90)), 2) if len(dists) else 999.0,
            "boundaryPx": int(len(dists)),
        }

    # =========================================================================
    # 6. WALK PATH AUDIT & EXPORT `l3_walk_paths_3d.json`
    # =========================================================================
    with open(os.path.join(TMP_DIR, "raw_walk_paths.json"), "r") as f:
        raw_walk = json.load(f)
    routes = raw_walk["routes"]

    occ_r_bin = occ_rgb[:, :, 0] > 127
    min_bridge_vis = 1.0
    for pt in routes["bridge"]["pts"]:
        px = max(0, min(W - 1, int(round(pt["u"] * W))))
        ys = np.where(occ_r_bin[:, px])[0]
        parapet_top_y = float(ys[0]) if len(ys) else 200.0
        foot_y = pt["v"] * H
        h_px = pt["heightPx"]
        vis_frac = (parapet_top_y - (foot_y - h_px)) / max(1.0, h_px)
        pt["parapetTopYPx"] = round(parapet_top_y, 1)
        pt["parapetVisibleFrac"] = round(vis_frac, 4)
        min_bridge_vis = min(min_bridge_vis, vis_frac)

    walkers = [
        {"id": "bridge_0", "layer": "back", "route": "bridge", "clipMode": 1, "row": 0, "u0": 0.14, "speed": 0.028, "pingPong": False, "phase": 0.2, "physHeightM": 1.74, "laneOffsetV": -0.0018, "turnPauseSec": 0.0},
        {"id": "bridge_1", "layer": "back", "route": "bridge", "clipMode": 1, "row": 1, "u0": 0.44, "speed": 0.024, "pingPong": False, "phase": 1.9, "physHeightM": 1.75, "laneOffsetV": -0.0018, "turnPauseSec": 0.0},
        {"id": "bridge_2", "layer": "back", "route": "bridge", "clipMode": 1, "row": 0, "u0": 0.64, "speed": -0.026, "pingPong": False, "phase": 3.4, "physHeightM": 1.74, "laneOffsetV": 0.0018, "turnPauseSec": 0.0},
        {"id": "bridge_3", "layer": "back", "route": "bridge", "clipMode": 1, "row": 1, "u0": 0.84, "speed": -0.022, "pingPong": False, "phase": 4.8, "physHeightM": 1.73, "laneOffsetV": 0.0018, "turnPauseSec": 0.0},
        {"id": "farQuay_0", "layer": "back", "route": "farQuay", "clipMode": 2, "row": 0, "u0": 0.30, "speed": 0.058, "pingPong": True, "phase": 1.4, "physHeightM": 1.73, "laneOffsetV": 0.0, "turnPauseSec": 0.85},
        {"id": "farQuayJetty_0", "layer": "back", "route": "farQuayJetty", "clipMode": 2, "row": 1, "u0": 0.65, "speed": -0.052, "pingPong": True, "phase": 4.1, "physHeightM": 1.72, "laneOffsetV": 0.0, "turnPauseSec": 1.05},
        {"id": "dockMain_0", "layer": "dock", "route": "dockMain", "clipMode": 4, "row": 0, "u0": 0.36, "speed": 0.115, "pingPong": True, "phase": 0.3, "physHeightM": 1.74, "laneOffsetV": 0.0, "turnPauseSec": 1.35},
        {"id": "dockUpper_0", "layer": "dock", "route": "dockUpper", "clipMode": 4, "row": 1, "u0": 0.74, "speed": -0.105, "pingPong": True, "phase": 2.9, "physHeightM": 1.74, "laneOffsetV": 0.0, "turnPauseSec": 1.20},
    ]

    def sample_route_py(pts, u_t):
        u_c = max(0.0, min(1.0, u_t))
        n = len(pts) - 1
        f_idx = u_c * n
        i0 = min(n - 1, int(math.floor(f_idx)))
        a = f_idx - i0
        p0, p1 = pts[i0], pts[i0 + 1]
        return {
            "u": p0["u"] + (p1["u"] - p0["u"]) * a,
            "v": p0["v"] + (p1["v"] - p0["v"]) * a,
            "heightPx": p0["heightPx"] + (p1["heightPx"] - p0["heightPx"]) * a,
            "worldPos": [p0["worldPos"][k] + (p1["worldPos"][k] - p0["worldPos"][k]) * a for k in range(3)],
        }

    # Full 30-second cycle simulation of farQuay:
    # 1) Exact 61-frame Gate B11 check (t = 0.0..30.0s, step = 0.5s, matching engine u0=0.30, speed=0.058, pingPong=True, turnPauseSec=0.85, u in [0.04..0.96])
    # 2) Fine 0.1s cycle check + extreme endpoints u=0.0 & u=1.0
    fq_walker = [w for w in walkers if w["route"] == "farQuay"][0]
    fq_barrel_overlap_px = 0
    fq_full_body_barrel_overlap_px = 0
    fq_occ_g_clip_px = 0
    occ_g_bin = occ_rgb[:, :, 1] > 127
    barrel_foot_boxes = [
        (1158, 352, 1218, 381),
        (1266, 358, 1344, 388),
        (1095, 352, 1142, 375),
    ]
    # Strict Gate B11 full-body exclusion boxes (awning posts/Cluster A barrels AND right-of-door Cluster B amphorae)
    full_body_forbidden_boxes = [
        (1150, 320, 1226, 380),
        (1265, 355, 1344, 388),
    ]

    def audit_fq_sample(u_val):
        nonlocal fq_barrel_overlap_px, fq_full_body_barrel_overlap_px, fq_occ_g_clip_px
        sp = sample_route_py(routes["farQuay"]["pts"], u_val)
        cx_w, cy_w, h_w = sp["u"] * W, sp["v"] * H, sp["heightPx"]
        body_w = max(16.0, h_w * 0.44)
        hw = body_w * 0.5
        # Use conservative floor/ceil integer pixel bounds so even partial-pixel grazing is caught!
        wx0, wx1 = int(math.floor(cx_w - hw)), int(math.ceil(cx_w + hw))
        wy_top, wy_bot = int(math.floor(cy_w - h_w)), int(math.ceil(cy_w))
        wy_foot0, wy_foot1 = int(math.floor(cy_w - 0.28 * h_w)), wy_bot
        for bx0, by0, bx1, by1 in barrel_foot_boxes:
            ox = max(0, min(wx1, bx1) - max(wx0, bx0))
            oy = max(0, min(wy_foot1, by1) - max(wy_foot0, by0))
            fq_barrel_overlap_px = max(fq_barrel_overlap_px, ox * oy)
        for bx0, by0, bx1, by1 in full_body_forbidden_boxes:
            ox = max(0, min(wx1, bx1) - max(wx0, bx0))
            oy = max(0, min(wy_bot, by1) - max(wy_top, by0))
            fq_full_body_barrel_overlap_px = max(fq_full_body_barrel_overlap_px, ox * oy)
        fq_occ_g_clip_px = max(fq_occ_g_clip_px, int(occ_g_bin[max(0, wy_top):min(H - 1, wy_bot), max(0, wx0):min(W - 1, wx1)].sum()))

    # 61-frame (dt=0.5s) and 301-frame (dt=0.1s) simulations
    for dt_sim, n_steps in [(0.5, 61), (0.1, 301)]:
        u_sim, spd_sim, pause_sim = fq_walker["u0"], fq_walker["speed"], 0.0
        for step_i in range(n_steps):
            audit_fq_sample(u_sim)
            if pause_sim > 0:
                pause_sim = max(0.0, pause_sim - dt_sim)
            else:
                u_sim += spd_sim * dt_sim
                if u_sim > 0.96:
                    u_sim = 0.96; spd_sim = -abs(spd_sim); pause_sim = fq_walker["turnPauseSec"]
                elif u_sim < 0.04:
                    u_sim = 0.04; spd_sim = abs(spd_sim); pause_sim = fq_walker["turnPauseSec"]
    # Also audit absolute route endpoints u=0.0 and u=1.0
    audit_fq_sample(0.0)
    audit_fq_sample(1.0)

    all_phys_h = [pt["physHeightM"] for rdef in routes.values() for pt in rdef["pts"]]
    dock_sep_px = round(min(p["u"] * W for p in routes["dockUpper"]["pts"]) - max(p["u"] * W for p in routes["dockMain"]["pts"]), 1)
    fq_fj_sep_px = round(min(p["u"] * W for p in routes["farQuay"]["pts"]) - max(p["u"] * W for p in routes["farQuayJetty"]["pts"]), 1)
    min_bridge_vis_with_lane = min(
        (p["parapetTopYPx"] - ((p["v"] + 0.0018) * H - p["heightPx"])) / p["heightPx"]
        for p in routes["bridge"]["pts"]
    )

    # Hard-gate assertions (fail loud if any contract regresses!)
    assert water_stats["coveragePct"] >= 23.0, f"Water coverage too low: {water_stats['coveragePct']}%"
    assert water_stats["interiorHoles4Conn"] == 0 and water_stats["interiorHoles8Conn"] == 0, f"Interior holes found: {water_stats}"
    assert all(a > 500 for a in water_stats["archWaterPx"]), f"Missing arch water: {water_stats['archWaterPx']}"
    assert water_stats["fgDockLeakPx"] == 0 and water_stats["bridgeLeakPx"] == 0 and water_stats["farJettyLeakPx"] == 0, f"Water leak: {water_stats}"
    assert 1.60 <= min(all_phys_h) and max(all_phys_h) <= 1.85, f"Physical height out of range: [{min(all_phys_h)}, {max(all_phys_h)}]"
    assert min_bridge_vis >= 0.38, f"Bridge visibility below 0.38: {min_bridge_vis}"
    assert min_bridge_vis_with_lane >= 0.35, f"Bridge visibility with lane offset below 0.35: {min_bridge_vis_with_lane}"
    assert fq_barrel_overlap_px == 0, f"farQuay foot barrel overlap: {fq_barrel_overlap_px}"
    assert fq_full_body_barrel_overlap_px == 0, f"farQuay full-body barrel/awning-post overlap: {fq_full_body_barrel_overlap_px}"
    assert fq_occ_g_clip_px == 0, f"farQuay occ_g clip: {fq_occ_g_clip_px}"
    assert dock_sep_px >= 70.0, f"Dock separation too small: {dock_sep_px}"
    assert fq_fj_sep_px >= 25.0, f"farQuay/farQuayJetty separation too small: {fq_fj_sep_px}"
    for lm_name, lm_stat in landmark_alignment.items():
        assert lm_stat["medianPx"] <= 4.0, f"Landmark {lm_name} median edge error > 4.0px: {lm_stat['medianPx']}"

    with open(os.path.join(OUT_DIR, "l3_walk_paths_3d.json"), "w") as f:
        json.dump({
            "version": 1,
            "sceneId": "bronze_land_l3_river",
            "resolution": [W, H],
            "camera": CAM_CFG,
            "routes": routes,
            "walkers": walkers,
        }, f, indent=2)

    # =========================================================================
    # 7. RENDER DIAGNOSTIC OVERLAYS: fit_overlay_l3.png & fit_overlay_l3_200pct.png
    # =========================================================================
    with open(os.path.join(TMP_DIR, "wireframe_edges.json"), "r") as f:
        wire_edges = json.load(f)

    overlay = base_bgr.copy()
    grp_cols = {
        "bridge_parapet": (0, 255, 255),
        "bridge_body":    (255, 220, 0),
        "fg_dock":        (255, 0, 255),
        "left_quay":      (0, 165, 255),
        "far_quay":       (0, 255, 100),
        "far_jetty":      (255, 120, 255),
    }
    wire_layer = overlay.copy()
    for grp, segs in wire_edges.items():
        col = grp_cols.get(grp, (200, 200, 200))
        for x0, y0, x1, y1 in segs:
            cv2.line(wire_layer, (int(round(x0)), int(round(y0))), (int(round(x1)), int(round(y1))), col, 1, cv2.LINE_AA)
    overlay = cv2.addWeighted(overlay, 0.58, wire_layer, 0.42, 0)

    id_contour_cols = {
        2: (255, 255, 0),
        3: (255, 180, 0),
        4: (0, 255, 255),
        5: (255, 0, 255),
        6: (0, 140, 255),
        7: (0, 255, 0),
        8: (180, 0, 255),
        9: (0, 80, 255),
    }
    for cid, col in id_contour_cols.items():
        m = (obj_id == cid).astype(np.uint8)
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(overlay, cnts, -1, col, 1)

    for rk, rdef in routes.items():
        rpts = [(int(round(p["u"] * W)), int(round(p["v"] * H))) for p in rdef["pts"]]
        for i in range(len(rpts) - 1):
            cv2.line(overlay, rpts[i], rpts[i + 1], (255, 255, 255), 2, cv2.LINE_AA)
        for p in rdef["pts"]:
            px, py = int(round(p["u"] * W)), int(round(p["v"] * H))
            hp = int(round(p["heightPx"]))
            cv2.circle(overlay, (px, py), 3, (0, 0, 255), -1)
            cv2.line(overlay, (px, py), (px, py - hp), (0, 255, 255), 1, cv2.LINE_AA)

    cv2.imwrite(os.path.join(OUT_DIR, "fit_overlay_l3.png"), overlay)

    panels = [
        ("1. Bridge Parapet + Braziers + Arches", (140, 110, 1140, 435)),
        ("2. Foreground Wooden Dock + 7 Posts + Rope", (290, 475, 1025, 756)),
        ("3. Left Stall + Amphorae/Barrels + Lantern Post", (0, 240, 470, 756)),
        ("4. Right FarQuay + Barrels + Jetty + Walkers", (960, 250, 1344, 490)),
    ]
    pw, ph = 860, 480
    board = np.full((ph * 2 + 40, pw * 2 + 30, 3), 24, dtype=np.uint8)
    for idx, (title, (x0, y0, x1, y1)) in enumerate(panels):
        crop = overlay[y0:y1, x0:x1]
        scale = min(pw / float(x1 - x0), (ph - 32) / float(y1 - y0))
        nw, nh = int(round((x1 - x0) * scale)), int(round((y1 - y0) * scale))
        up = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_NEAREST)
        r_idx, c_idx = divmod(idx, 2)
        ox = 10 + c_idx * (pw + 10)
        oy = 10 + r_idx * (ph + 10)
        cv2.putText(board, title, (ox + 6, oy + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (240, 240, 240), 2, cv2.LINE_AA)
        board[oy + 30:oy + 30 + nh, ox:ox + nw] = up
    cv2.imwrite(os.path.join(OUT_DIR, "fit_overlay_l3_200pct.png"), board)

    # =========================================================================
    # 8. WRITE `l3_proxy_meta.json` & WALKER SIMULATION PREVIEW
    # =========================================================================
    walk_audit = {
        "minPhysHeightM": round(min(all_phys_h), 4),
        "maxPhysHeightM": round(max(all_phys_h), 4),
        "minBridgeVisibleFrac": round(min_bridge_vis, 4),
        "minBridgeVisibleFracWithLane": round(min_bridge_vis_with_lane, 4),
        "farQuayBarrelOverlapPx": int(fq_barrel_overlap_px),
        "farQuayFullBodyBarrelOverlapPx": int(fq_full_body_barrel_overlap_px),
        "farQuayOccGClipPx": int(fq_occ_g_clip_px),
        "farQuayRangePx": [
            round(min(p["u"] * W for p in routes["farQuay"]["pts"]), 1),
            round(max(p["u"] * W for p in routes["farQuay"]["pts"]), 1),
        ],
        "dockSeparationPx": dock_sep_px,
        "farQuayJettySeparationPx": fq_fj_sep_px,
        "routeSampleCounts": {k: len(v["pts"]) for k, v in routes.items()},
        "routeRejectedCounts": {k: v["rejectedSamples"] for k, v in routes.items()},
        "routeHeightPxRanges": {
            k: [round(min(p["heightPx"] for p in v["pts"]), 1), round(max(p["heightPx"] for p in v["pts"]), 1)]
            for k, v in routes.items()
        },
        "routeCamDistMRanges": {
            k: [round(min(p["camDistM"] for p in v["pts"]), 2), round(max(p["camDistM"] for p in v["pts"]), 2)]
            for k, v in routes.items()
        },
    }
    meta = {
        "version": 1,
        "sceneId": "bronze_land_l3_river",
        "camera": CAM_CFG,
        "iterations": ITERATION_NUM,
        "elapsedSeconds": round(elapsed_sec, 2),
        "objectIdsPresent": uniq_ids,
        "landmarkAlignment": landmark_alignment,
        "waterStats": water_stats,
        "walkPathAudit": walk_audit,
        "allHardGatesPassed": True,
    }
    with open(os.path.join(OUT_DIR, "l3_proxy_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

    sim_img = base_bgr.copy()
    for t_sec, col_t in [(0.0, (0, 255, 255)), (6.0, (0, 200, 255)), (12.0, (0, 0, 255)), (21.5, (255, 100, 255))]:
        for wdef in walkers:
            u_w, sp_w, p_w = wdef["u0"], wdef["speed"], 0.0
            for _ in range(int(round(t_sec / 0.1))):
                if p_w > 0:
                    p_w = max(0.0, p_w - 0.1)
                else:
                    u_w += sp_w * 0.1
                    if wdef["pingPong"]:
                        if u_w > 0.96:
                            u_w = 0.96; sp_w = -abs(sp_w); p_w = wdef["turnPauseSec"]
                        elif u_w < 0.04:
                            u_w = 0.04; sp_w = abs(sp_w); p_w = wdef["turnPauseSec"]
                    else:
                        if u_w > 0.99: u_w = 0.01
                        if u_w < 0.01: u_w = 0.99
            sp = sample_route_py(routes[wdef["route"]]["pts"], u_w)
            cx_p = int(round(sp["u"] * W))
            cy_p = int(round((sp["v"] + wdef["laneOffsetV"]) * H))
            hp = int(round(sp["heightPx"]))
            hw = max(3, int(round(hp * 0.22)))
            cmode = wdef["clipMode"]
            for yy_s in range(max(0, cy_p - hp), min(H, cy_p)):
                for xx_s in range(max(0, cx_p - hw), min(W, cx_p + hw + 1)):
                    occ_val = 0.0
                    if cmode == 1:
                        occ_val = occ_rgb[yy_s, xx_s, 0] / 255.0
                    elif cmode == 2:
                        occ_val = occ_rgb[yy_s, xx_s, 1] / 255.0
                    if occ_val < 0.45:
                        sim_img[yy_s, xx_s] = (sim_img[yy_s, xx_s] * 0.35 + np.array(col_t) * 0.65).astype(np.uint8)
            cv2.circle(sim_img, (cx_p, cy_p), 2, (255, 255, 255), -1)
    cv2.imwrite(os.path.join(TMP_DIR, "sim_walkers_all.png"), sim_img)
    cv2.imwrite(os.path.join(TMP_DIR, "sim_walkers_right_quay.png"), cv2.resize(sim_img[250:490, 960:1344], (768, 480), interpolation=cv2.INTER_NEAREST))
    cv2.imwrite(os.path.join(TMP_DIR, "sim_walkers_bridge.png"), cv2.resize(sim_img[110:290, 120:1300], (1180, 360), interpolation=cv2.INTER_NEAREST))

    print(json.dumps(meta, indent=2))


def main():
    if "--blender-stage" in sys.argv:
        run_blender_stage()
        return

    t0 = time.time()
    os.makedirs(TMP_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    cmd = [
        "blender", "--background",
        "--python", os.path.abspath(__file__),
        "--", "--blender-stage",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0 or "BLENDER_STAGE_OK" not in proc.stdout:
        print(proc.stdout[-4000:])
        raise RuntimeError(f"Blender stage failed with code {proc.returncode}")
    run_postprocess(time.time() - t0)


if __name__ == "__main__":
    main()
