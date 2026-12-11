#!/usr/bin/env python3
"""
L2 Concept-First Camera-Matched 3D Proxy Engineer for Starfire (Bronze Land).

Reverse-fits a physically coherent Blender 4.0 perspective camera + Depth-to-Mesh valley
terrain + volumetric 3D architectural proxies to the L2 S2 prosperous oil painting,
iteratively aligns all core landmarks against the painting's Sobel p88 strong edges,
and bakes 0-AA Object-ID, 6-timestamp 8.0-deg Cycles soft shadow maps, water mask,
alignment verification overlays, and metadata.

Hard isolation:
  Reads assets/scenes_e/bronze_land/ and assets/scenes_e/bronze_land_cinema_exp/ READ-ONLY.
  Writes ONLY to exp_concept_proxy/assets/l2/ (and scratch work in /tmp/l2_proxy_work/).

Invocation:
  python3 exp_concept_proxy/tools/fit_proxy_l2.py              # full align + bake
  python3 exp_concept_proxy/tools/fit_proxy_l2.py --align-only # fast iterative align only
"""

import json
import math
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

# Detect whether running inside Blender or system Python
IN_BLENDER = "--blender-worker" in sys.argv

# =============================================================================
# SHARED CAMERA & GEOMETRY MATH (pure stdlib, usable in both Python & Blender)
# =============================================================================
IMG_W = 1344
IMG_H = 756
SENSOR_W = 36.0
SENSOR_H = SENSOR_W * IMG_H / IMG_W  # 20.25 mm


def make_camera_params(lens_mm=42.0, horizon_y=0.135, cam_z=45.0, yaw_deg=0.0, pitch_delta_deg=0.0):
    """Build physically coherent Blender camera parameters matched to L2 horizon."""
    pitch_down = math.atan((0.5 - horizon_y) * SENSOR_H / lens_mm) + math.radians(pitch_delta_deg)
    return {
        "lens_mm": float(lens_mm),
        "sensor_w": float(SENSOR_W),
        "sensor_h": float(SENSOR_H),
        "horizon_y": float(horizon_y),
        "cam_loc": [0.0, 0.0, float(cam_z)],
        "pitch_down_rad": float(pitch_down),
        "pitch_down_deg": float(math.degrees(pitch_down)),
        "yaw_rad": float(math.radians(yaw_deg)),
        "rot_euler_xyz": [float(math.pi / 2.0 - pitch_down), 0.0, float(math.radians(yaw_deg))],
    }


def cam_basis(cam):
    """Return camera right (+X_c), up (+Y_c), forward (-Z_c) unit vectors in Blender world (Z-up)."""
    p = cam["pitch_down_rad"]
    yaw = cam["yaw_rad"]
    cp, sp = math.cos(p), math.sin(p)
    cy, sy = math.cos(yaw), math.sin(yaw)
    # Local before yaw: right=(1,0,0), up=(0,sp,cp), fwd=(0,cp,-sp)
    # Yaw around world Z by yaw: x' = x*cy - y*sy, y' = x*sy + y*cy
    right = (cy, sy, 0.0)
    up = (-sp * sy, sp * cy, cp)
    fwd = (-cp * sy, cp * cy, -sp)
    return right, up, fwd


def unproject_px(cam, px, py, z_cam):
    """Inverse-project screen pixel (px, py) at camera-forward depth z_cam -> world (X, Y, Z)."""
    u = (px + 0.5) / IMG_W
    v = (py + 0.5) / IMG_H
    rx = (u - 0.5) * cam["sensor_w"] / cam["lens_mm"]
    ry = (0.5 - v) * cam["sensor_h"] / cam["lens_mm"]
    right, up, fwd = cam_basis(cam)
    cx, cy, cz = cam["cam_loc"]
    dx = rx * right[0] + ry * up[0] + fwd[0]
    dy = rx * right[1] + ry * up[1] + fwd[1]
    dz = rx * right[2] + ry * up[2] + fwd[2]
    return (cx + z_cam * dx, cy + z_cam * dy, cz + z_cam * dz)


def unproject_to_world_z(cam, px, py, target_z=0.0):
    """Intersect camera ray for (px, py) with horizontal plane Z = target_z."""
    u = (px + 0.5) / IMG_W
    v = (py + 0.5) / IMG_H
    rx = (u - 0.5) * cam["sensor_w"] / cam["lens_mm"]
    ry = (0.5 - v) * cam["sensor_h"] / cam["lens_mm"]
    right, up, fwd = cam_basis(cam)
    cx, cy, cz = cam["cam_loc"]
    dx = rx * right[0] + ry * up[0] + fwd[0]
    dy = rx * right[1] + ry * up[1] + fwd[1]
    dz = rx * right[2] + ry * up[2] + fwd[2]
    if abs(dz) < 1e-6:
        dz = -1e-6
    t = (target_z - cz) / dz
    if t < 15.0:
        t = 15.0
    if t > 650.0:
        t = 650.0
    return (cx + t * dx, cy + t * dy, target_z), t


def project_world(cam, X, Y, Z):
    """Project Blender world point (X, Y, Z) -> (px, py, z_cam)."""
    right, up, fwd = cam_basis(cam)
    cx, cy, cz = cam["cam_loc"]
    vx, vy, vz = X - cx, Y - cy, Z - cz
    zc = vx * fwd[0] + vy * fwd[1] + vz * fwd[2]
    if zc < 1e-4:
        return (-9999.0, -9999.0, zc)
    xc = vx * right[0] + vy * right[1] + vz * right[2]
    yc = vx * up[0] + vy * up[1] + vz * up[2]
    u = 0.5 + (xc / zc) * (cam["lens_mm"] / cam["sensor_w"])
    v = 0.5 - (yc / zc) * (cam["lens_mm"] / cam["sensor_h"])
    return (u * IMG_W - 0.5, v * IMG_H - 0.5, zc)


def depth_to_zcam(d):
    """Calibrated monotonic RG16 depth -> physical camera-forward distance in meters."""
    return 81.0 * math.exp(2.15 * float(d))


def solve_box_world_from_screen(cam, x0, y0, x1, y1, y_front, depth_m):
    """
    Solve world axis-aligned box [X_min, X_max] x [y_front, y_front + depth_m] x [Z_min, Z_max]
    so its 3D perspective projection matches screen rectangle [x0, x1] x [y0, y1] tightly.
    """
    # Estimate front camera z at center
    y_back = y_front + depth_m
    cx, cy, cz = cam["cam_loc"]
    _, up, fwd = cam_basis(cam)

    # Convert world Y to approximate ray parameter t along world Y
    def point_at_y(px, py, world_y):
        u = (px + 0.5) / IMG_W
        v = (py + 0.5) / IMG_H
        rx = (u - 0.5) * cam["sensor_w"] / cam["lens_mm"]
        ry = (0.5 - v) * cam["sensor_h"] / cam["lens_mm"]
        right, up_, fwd_ = cam_basis(cam)
        dx = rx * right[0] + ry * up_[0] + fwd_[0]
        dy = rx * right[1] + ry * up_[1] + fwd_[1]
        dz = rx * right[2] + ry * up_[2] + fwd_[2]
        t = (world_y - cy) / max(dy, 1e-5)
        return (cx + t * dx, world_y, cz + t * dz)

    xm = 0.5 * (x0 + x1)
    ym = 0.5 * (y0 + y1)
    # Initial guess
    p_bl = point_at_y(x0, y1, y_front)
    p_br = point_at_y(x1, y1, y_front)
    p_tl_f = point_at_y(x0, y0, y_front)
    p_tl_b = point_at_y(x0, y0, y_back)

    X_min = p_bl[0]
    X_max = p_br[0]
    Z_min = min(p_bl[2], p_br[2])
    # If top is below horizon, back-top projects highest; if above horizon, front-top projects highest
    hy_px = cam["horizon_y"] * IMG_H
    Z_max = p_tl_b[2] if y0 > hy_px else p_tl_f[2]

    # 8 quick fixed-point iterations so projected 8-corner bbox matches [x0, x1] x [y0, y1] to <0.1px
    for _ in range(8):
        xs_p, ys_p = [], []
        for X in (X_min, X_max):
            for Y in (y_front, y_back):
                for Z in (Z_min, Z_max):
                    px_i, py_i, _ = project_world(cam, X, Y, Z)
                    xs_p.append(px_i)
                    ys_p.append(py_i)
        px_min, px_max = min(xs_p), max(xs_p)
        py_min, py_max = min(ys_p), max(ys_p)
        # Scale factors in world units per pixel at y_front
        scale_x = (X_max - X_min) / max(px_max - px_min, 1.0)
        scale_z = (Z_max - Z_min) / max(py_max - py_min, 1.0)
        X_min += (x0 - px_min) * scale_x * 0.85
        X_max += (x1 - px_max) * scale_x * 0.85
        Z_max += (py_min - y0) * scale_z * 0.85
        Z_min += (py_max - y1) * scale_z * 0.85
        if Z_max <= Z_min + 0.4:
            Z_max = Z_min + 0.4
        if X_max <= X_min + 0.4:
            X_max = X_min + 0.4
    return (X_min, X_max, y_front, y_back, Z_min, Z_max)


# =============================================================================
# LANDMARK ARCHITECTURE DEFINITIONS (screen-anchored 3D blueprints)
# =============================================================================
def default_fit_offsets():
    """Per-landmark alignment transforms (dx, dy, sx, sy) around landmark pivot."""
    return {
        "wonder":  {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [650.0, 130.0]},
        "citadel": {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [690.0, 225.0]},
        "quarry":  {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [175.0, 200.0]},
        "farm":    {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [820.0, 345.0]},
        "foundry": {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [310.0, 405.0]},
        "bridge":  {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [610.0, 545.0]},
        "harbor":  {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "pivot": [960.0, 490.0]},
    }


def xform_pt(px, py, tf):
    cx, cy = tf["pivot"]
    return (cx + (px - cx) * tf["sx"] + tf["dx"], cy + (py - cy) * tf["sy"] + tf["dy"])


def xform_rect(x0, y0, x1, y1, tf):
    ax0, ay0 = xform_pt(x0, y0, tf)
    ax1, ay1 = xform_pt(x1, y1, tf)
    return (min(ax0, ax1), min(ay0, ay1), max(ax0, ax1), max(ay0, ay1))


# =============================================================================
# BLENDER WORKER (pure stdlib + bpy/bmesh/mathutils)
# =============================================================================
if IN_BLENDER:
    import bpy
    import bmesh
    from mathutils import Vector, Euler, Matrix

    def clear_scene():
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def create_flat_material(name, color=(1.0, 1.0, 1.0)):
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
        bsdf.inputs["Color"].default_value = (color[0], color[1], color[2], 1.0)
        bsdf.inputs["Roughness"].default_value = 0.0
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return mat

    def link_mesh_obj(name, bm, pass_index, mat, collection, recalc_normals=True, smooth=False):
        mesh = bpy.data.meshes.new(name)
        if recalc_normals:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        if smooth:
            for p in mesh.polygons:
                p.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        obj.pass_index = int(pass_index)
        obj.data.materials.append(mat)
        collection.objects.link(obj)
        return obj

    def add_box_bm(bm, X0, X1, Y0, Y1, Z0, Z1, yaw_rad=0.0):
        cx = 0.5 * (X0 + X1)
        cy = 0.5 * (Y0 + Y1)
        cyw, syw = math.cos(yaw_rad), math.sin(yaw_rad)

        def rot(x, y, z):
            if abs(yaw_rad) < 1e-6:
                return Vector((x, y, z))
            dx, dy = x - cx, y - cy
            return Vector((cx + dx * cyw - dy * syw, cy + dx * syw + dy * cyw, z))

        pts = [
            rot(X0, Y0, Z0), rot(X1, Y0, Z0), rot(X1, Y1, Z0), rot(X0, Y1, Z0),
            rot(X0, Y0, Z1), rot(X1, Y0, Z1), rot(X1, Y1, Z1), rot(X0, Y1, Z1),
        ]
        vs = [bm.verts.new(p) for p in pts]
        faces = [
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (2, 3, 7, 6),
            (0, 4, 7, 3), (1, 2, 6, 5),
        ]
        for f in faces:
            bm.faces.new([vs[i] for i in f])

    def add_frustum_bm(bm, X0b, X1b, Y0b, Y1b, Zb, X0t, X1t, Y0t, Y1t, Zt):
        pts = [
            Vector((X0b, Y0b, Zb)), Vector((X1b, Y0b, Zb)),
            Vector((X1b, Y1b, Zb)), Vector((X0b, Y1b, Zb)),
            Vector((X0t, Y0t, Zt)), Vector((X1t, Y0t, Zt)),
            Vector((X1t, Y1t, Zt)), Vector((X0t, Y1t, Zt)),
        ]
        vs = [bm.verts.new(p) for p in pts]
        for f in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (0, 4, 7, 3), (1, 2, 6, 5)]:
            bm.faces.new([vs[i] for i in f])

    def add_cylinder_bm(bm, cx, cy, z0, z1, r_bot, r_top, segs=12):
        bot_v, top_v = [], []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            ca, sa = math.cos(a), math.sin(a)
            bot_v.append(bm.verts.new((cx + r_bot * ca, cy + r_bot * sa, z0)))
            top_v.append(bm.verts.new((cx + r_top * ca, cy + r_top * sa, z1)))
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
        bm.faces.new(list(reversed(bot_v)))
        bm.faces.new(top_v)

    def add_dome_bm(bm, cx, cy, z_base, rx, ry, h, segs=24, rings=9):
        ring_verts = []
        for r in range(rings):
            phi = (0.5 * math.pi) * (r / float(rings))
            cp = math.cos(phi)
            sp = math.sin(phi)
            rv = []
            for s in range(segs):
                th = 2.0 * math.pi * s / segs
                # subtle gold rib relief
                rib = 1.0 + 0.03 * math.cos(th * 12.0) * cp
                rv.append(bm.verts.new((cx + rx * cp * math.cos(th) * rib,
                                        cy + ry * cp * math.sin(th) * rib,
                                        z_base + h * sp)))
            ring_verts.append(rv)
        apex = bm.verts.new((cx, cy, z_base + h))
        for r in range(rings - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new([ring_verts[r][s], ring_verts[r][sn], ring_verts[r + 1][sn], ring_verts[r + 1][s]])
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new([ring_verts[-1][s], ring_verts[-1][sn], apex])
        bm.faces.new(list(reversed(ring_verts[0])))

    def add_pitched_house_bm(bm, cam, x0, y0, x1, y1, y_front, depth_m, roof_frac=0.38, ridge_x=True):
        X0, X1, Y0, Y1, Z0, Z1 = solve_box_world_from_screen(cam, x0, y0, x1, y1, y_front, depth_m)
        Z_eave = Z0 + (Z1 - Z0) * (1.0 - roof_frac)
        add_box_bm(bm, X0, X1, Y0, Y1, Z0, Z_eave)
        # Gable prism roof
        if ridge_x:
            Ym = 0.5 * (Y0 + Y1)
            pts = [
                (X0, Y0, Z_eave), (X1, Y0, Z_eave), (X1, Y1, Z_eave), (X0, Y1, Z_eave),
                (X0, Ym, Z1), (X1, Ym, Z1),
            ]
            vs = [bm.verts.new(p) for p in pts]
            bm.faces.new([vs[0], vs[1], vs[5], vs[4]])
            bm.faces.new([vs[2], vs[3], vs[4], vs[5]])
            bm.faces.new([vs[0], vs[4], vs[3]])
            bm.faces.new([vs[1], vs[2], vs[5]])
        else:
            Xm = 0.5 * (X0 + X1)
            pts = [
                (X0, Y0, Z_eave), (X1, Y0, Z_eave), (X1, Y1, Z_eave), (X0, Y1, Z_eave),
                (Xm, Y0, Z1), (Xm, Y1, Z1),
            ]
            vs = [bm.verts.new(p) for p in pts]
            bm.faces.new([vs[0], vs[4], vs[5], vs[3]])
            bm.faces.new([vs[1], vs[2], vs[5], vs[4]])
            bm.faces.new([vs[0], vs[1], vs[4]])
            bm.faces.new([vs[3], vs[5], vs[2]])

    def add_screen_box_bm(bm, cam, x0, y0, x1, y1, y_front, depth_m, tf):
        ax0, ay0, ax1, ay1 = xform_rect(x0, y0, x1, y1, tf)
        X0, X1, Y0, Y1, Z0, Z1 = solve_box_world_from_screen(cam, ax0, ay0, ax1, ay1, y_front, depth_m)
        add_box_bm(bm, X0, X1, Y0, Y1, Z0, Z1)
        return (X0, X1, Y0, Y1, Z0, Z1)

    def add_crenellated_block_bm(bm, cam, x0, y0, x1, y1, y_front, depth_m, n_merlons, tf):
        ax0, ay0, ax1, ay1 = xform_rect(x0, y0, x1, y1, tf)
        X0, X1, Y0, Y1, Z0, Z1 = solve_box_world_from_screen(cam, ax0, ay0, ax1, ay1, y_front, depth_m)
        merlon_h = max(0.7, (Z1 - Z0) * 0.11)
        Z_wall = Z1 - merlon_h
        add_box_bm(bm, X0, X1, Y0, Y1, Z0, Z_wall)
        if n_merlons >= 2:
            w = X1 - X0
            step = w / float(n_merlons)
            mw = step * 0.56
            md = min(depth_m * 0.35, 2.2)
            for i in range(n_merlons):
                mx0 = X0 + i * step + (step - mw) * 0.5
                add_box_bm(bm, mx0, mx0 + mw, Y0, Y0 + md, Z_wall, Z1)
        return (X0, X1, Y0, Y1, Z0, Z1)

    def add_brazier_bm(bm, cam, cx_px, cy_px, rad_px, h_px, y_front, tf):
        px, py = xform_pt(cx_px, cy_px, tf)
        X0, X1, Y0, Y1, Z0, Z1 = solve_box_world_from_screen(
            cam, px - rad_px, py - h_px * 0.5, px + rad_px, py + h_px * 0.5, y_front, max(1.6, rad_px * 0.14)
        )
        cx_w = 0.5 * (X0 + X1)
        cy_w = 0.5 * (Y0 + Y1)
        r_bowl = 0.5 * (X1 - X0)
        h_tot = Z1 - Z0
        # Pedestal + flared bronze bowl
        add_box_bm(bm, cx_w - r_bowl * 0.58, cx_w + r_bowl * 0.58,
                   cy_w - r_bowl * 0.58, cy_w + r_bowl * 0.58, Z0, Z0 + h_tot * 0.48)
        add_cylinder_bm(bm, cx_w, cy_w, Z0 + h_tot * 0.46, Z1, r_bowl * 0.52, r_bowl * 1.02, segs=12)

    def add_extruded_screen_strip_bm(bm, cam, top_pts, bot_pts, z_cams, depth_m, tf):
        """
        Build a continuous 3D extruded wall/ramp/arch strip whose front face matches
        top_pts[i]..bot_pts[i] at depths z_cams[i], extruded backward along +Y by depth_m.
        """
        n = len(top_pts)
        front_top, front_bot, back_top, back_bot = [], [], [], []
        for i in range(n):
            tx, ty = xform_pt(top_pts[i][0], top_pts[i][1], tf)
            bx, by = xform_pt(bot_pts[i][0], bot_pts[i][1], tf)
            zc = z_cams[i]
            pt = unproject_px(cam, tx, ty, zc)
            pb = unproject_px(cam, bx, by, zc)
            # Keep vertical walls plumb in X/Y using top anchor's Y
            front_top.append(bm.verts.new(pt))
            front_bot.append(bm.verts.new((pb[0], pt[1], pb[2])))
            back_top.append(bm.verts.new((pt[0], pt[1] + depth_m, pt[2])))
            back_bot.append(bm.verts.new((pb[0], pt[1] + depth_m, pb[2])))
        for i in range(n - 1):
            bm.faces.new([front_bot[i], front_bot[i + 1], front_top[i + 1], front_top[i]])
            bm.faces.new([back_top[i], back_top[i + 1], back_bot[i + 1], back_bot[i]])
            bm.faces.new([front_top[i], front_top[i + 1], back_top[i + 1], back_top[i]])
            bm.faces.new([back_bot[i], back_bot[i + 1], front_bot[i + 1], front_bot[i]])
        bm.faces.new([back_bot[0], front_bot[0], front_top[0], back_top[0]])
        bm.faces.new([front_bot[-1], back_bot[-1], back_top[-1], front_top[-1]])

    # -------------------------------------------------------------------------
    # BUILD TERRAIN (ID=1) & RIVER WATER PLANE (ID=2)
    # -------------------------------------------------------------------------
    def build_terrain_and_river(job, cam, mat, col):
        # Terrain grid binary: int32 gw, int32 gh, float32[gh*gw] xs, ys, zs, uint8[gh*gw] valid
        t_path = job["terrain_bin"]
        with open(t_path, "rb") as f:
            gw, gh = struct.unpack("<ii", f.read(8))
            n = gw * gh
            xs = struct.unpack(f"<{n}f", f.read(4 * n))
            ys = struct.unpack(f"<{n}f", f.read(4 * n))
            zs = struct.unpack(f"<{n}f", f.read(4 * n))
            valid = f.read(n)

        bm = bmesh.new()
        vgrid = [None] * n
        for idx in range(n):
            if valid[idx]:
                vgrid[idx] = bm.verts.new((xs[idx], ys[idx], zs[idx]))
        for j in range(gh - 1):
            row0 = j * gw
            row1 = (j + 1) * gw
            for i in range(gw - 1):
                v00 = vgrid[row0 + i]
                v10 = vgrid[row0 + i + 1]
                v11 = vgrid[row1 + i + 1]
                v01 = vgrid[row1 + i]
                # CCW winding from above (+Z normal, since j increases toward camera -Y)
                if v00 and v10 and v11 and v01:
                    bm.faces.new([v00, v01, v11, v10])
                elif v00 and v10 and v11:
                    bm.faces.new([v00, v11, v10])
                elif v00 and v11 and v01:
                    bm.faces.new([v00, v01, v11])
                elif v00 and v10 and v01:
                    bm.faces.new([v00, v01, v10])
                elif v10 and v11 and v01:
                    bm.faces.new([v10, v01, v11])
        link_mesh_obj("L2_Terrain_Wild", bm, 1, mat, col, recalc_normals=False, smooth=True)

        # Flat horizontal River Surface mesh at Z = 0.0 (ID=2)
        r_path = job["river_bin"]
        with open(r_path, "rb") as f:
            rw, rh = struct.unpack("<ii", f.read(8))
            rn = rw * rh
            rxs = struct.unpack(f"<{rn}f", f.read(4 * rn))
            rys = struct.unpack(f"<{rn}f", f.read(4 * rn))
            rzs = struct.unpack(f"<{rn}f", f.read(4 * rn))
            rval = f.read(rn)

        bm_r = bmesh.new()
        rv = [None] * rn
        for idx in range(rn):
            if rval[idx]:
                rv[idx] = bm_r.verts.new((rxs[idx], rys[idx], rzs[idx]))
        for j in range(rh - 1):
            r0 = j * rw
            r1 = (j + 1) * rw
            for i in range(rw - 1):
                a, b, c, d = rv[r0 + i], rv[r0 + i + 1], rv[r1 + i + 1], rv[r1 + i]
                if a and b and c and d:
                    bm_r.faces.new([a, d, c, b])
                elif a and b and c:
                    bm_r.faces.new([a, c, b])
                elif a and c and d:
                    bm_r.faces.new([a, d, c])
        link_mesh_obj("L2_River_Water", bm_r, 2, mat, col, recalc_normals=False, smooth=False)

    # -------------------------------------------------------------------------
    # BUILD SUN TEMPLE WONDER (ID=8)
    # -------------------------------------------------------------------------
    def build_wonder(cam, tf, mat, col):
        bm = bmesh.new()
        # Flush atop acropolis plateau in front of wild hillside depth (~395m)
        Y_base = 352.0

        # 1. Golden ribbed dome (x=626..673, y=64..90) sitting on stepped drum
        dx0, dy0, dx1, dy1 = xform_rect(626, 65, 673, 90, tf)
        X0, X1, Y0, Y1, Z0, Z1 = solve_box_world_from_screen(cam, dx0, dy0, dx1, dy1, Y_base + 11.0, 13.0)
        rx = 0.5 * (X1 - X0)
        add_dome_bm(bm, 0.5 * (X0 + X1), 0.5 * (Y0 + Y1), Z0, rx, rx * 0.92, Z1 - Z0, segs=24, rings=9)

        # 2. Drum & stepped attic tiers under dome
        add_screen_box_bm(bm, cam, 619, 85, 681, 95, Y_base + 9.0, 17.0, tf)
        add_screen_box_bm(bm, cam, 610, 94, 690, 104, Y_base + 7.0, 21.0, tf)

        # 3. Upper Colonnaded Sanctuary (roof cornice + 8 real 3D columns + recessed cella)
        add_screen_box_bm(bm, cam, 597, 102, 703, 113, Y_base + 3.0, 26.0, tf)
        add_screen_box_bm(bm, cam, 606, 112, 694, 140, Y_base + 8.0, 18.0, tf)
        Xp0, Xp1, Yp0, Yp1, Zp0, Zp1 = solve_box_world_from_screen(
            cam, *xform_rect(600, 111, 699, 140, tf), Y_base + 3.5, 3.0
        )
        for i in range(8):
            frac = i / 7.0
            px_w = Xp0 + 0.7 + frac * (Xp1 - Xp0 - 1.4)
            add_cylinder_bm(bm, px_w, Yp0 + 0.9, Zp0, Zp1, 0.62, 0.55, segs=8)

        # 4. Upper terraced plinth under sanctuary & flanking braziers
        add_screen_box_bm(bm, cam, 574, 136, 728, 152, Y_base - 2.0, 34.0, tf)

        # 5. Mid stepped ziggurat platform
        add_screen_box_bm(bm, cam, 548, 150, 756, 171, Y_base - 9.0, 42.0, tf)

        # 6. Lower grand colonnaded podium + side wings
        add_screen_box_bm(bm, cam, 578, 165, 722, 198, Y_base - 15.0, 36.0, tf)
        # Left diagonal staircase ramp descending from (598,138) to (542,188)
        add_extruded_screen_strip_bm(
            bm, cam,
            [(542, 165), (568, 150), (598, 138)],
            [(542, 186), (568, 180), (598, 168)],
            [Y_base - 15.0, Y_base - 11.0, Y_base - 5.0],
            18.0, tf
        )
        # Right monumental diagonal staircase descending from (695,138) to (792,209)
        add_extruded_screen_strip_bm(
            bm, cam,
            [(695, 138), (735, 160), (766, 178), (792, 194)],
            [(695, 168), (735, 192), (766, 206), (792, 209)],
            [Y_base - 7.0, Y_base - 13.0, Y_base - 17.0, Y_base - 19.0],
            18.0, tf
        )
        # Right colonnaded wing
        add_screen_box_bm(bm, cam, 738, 162, 790, 190, Y_base - 6.0, 24.0, tf)

        # 7. Three Sacred Temple Braziers (left, center-front, right)
        add_brazier_bm(bm, cam, 583, 130, 8.5, 18.0, Y_base + 1.0, tf)
        add_brazier_bm(bm, cam, 645, 131, 8.5, 18.0, Y_base - 4.0, tf)
        add_brazier_bm(bm, cam, 716, 131, 8.5, 18.0, Y_base + 1.0, tf)

        link_mesh_obj("L2_Wonder_SunTemple", bm, 8, mat, col)

    # -------------------------------------------------------------------------
    # BUILD ACROPOLIS CITADEL (ID=5)
    # -------------------------------------------------------------------------
    def build_citadel(cam, tf, mat, col):
        bm = bmesh.new()

        # Inner upper palace keeps & colonnaded halls flanking Sun Temple
        upper_blocks = [
            (508, 143, 540, 182, 346.0, 16.0, 4),  # upper-left palace keep
            (464, 159, 514, 192, 344.0, 14.0, 0),  # upper-left terrace hall
            (436, 167, 468, 196, 342.0, 12.0, 0),  # left wing houses
            (535, 178, 594, 212, 336.0, 14.0, 0),  # mid-left inner terrace
            (762, 142, 796, 184, 354.0, 16.0, 4),  # upper-right palace keep
            (798, 151, 858, 190, 360.0, 18.0, 0),  # upper-right colonnaded hall
            (854, 164, 906, 200, 366.0, 16.0, 0),  # right terrace buildings
            (900, 173, 944, 208, 372.0, 14.0, 0),  # far-right inner palace
            (684, 198, 766, 238, 326.0, 16.0, 0),  # inner courtyard buildings
            (764, 194, 846, 232, 336.0, 16.0, 0),  # east inner houses
            (842, 196, 912, 228, 346.0, 14.0, 0),  # east plaza blocks
        ]
        for x0, y0, x1, y1, yf, dp, nm in upper_blocks:
            if nm > 0:
                add_crenellated_block_bm(bm, cam, x0, y0, x1, y1, yf, dp, nm, tf)
            else:
                add_screen_box_bm(bm, cam, x0, y0, x1, y1, yf, dp, tf)

        # Outer Fortified Curtain Walls & Crenellated Bastions wrapping the cliff plateau
        fortress_blocks = [
            (392, 161, 419, 216, 332.0, 12.0, 3),  # far-left cliff tower
            (416, 178, 448, 222, 328.0, 9.0,  5),  # far-left curtain wall
            (445, 176, 476, 230, 324.0, 12.0, 4),  # left-mid corner bastion
            (474, 193, 526, 238, 318.0, 9.0,  6),  # left stepped curtain wall
            (524, 202, 554, 250, 312.0, 12.0, 4),  # gate-approach left tower
            (552, 220, 600, 254, 308.0, 8.0,  6),  # curtain wall left of gate
            (598, 210, 623, 265, 304.0, 12.0, 3),  # central gate left bastion
            (621, 226, 643, 254, 306.0, 10.0, 3),  # central gate lintel/archway
            (641, 213, 671, 270, 304.0, 12.0, 4),  # central gate right bastion
            (669, 233, 748, 272, 308.0, 8.0,  9),  # main south curtain wall
            (746, 222, 779, 286, 312.0, 13.0, 4),  # SE tall bastion tower
            (776, 231, 852, 276, 320.0, 8.0,  8),  # east curtain wall
            (850, 208, 888, 268, 328.0, 13.0, 4),  # east corner bastion tower
            (885, 214, 962, 256, 342.0, 9.0,  8),  # far-east cliff ramparts
            (959, 191, 1004, 252, 356.0, 13.0, 4), # far-right corner citadel tower
        ]
        for x0, y0, x1, y1, yf, dp, nm in fortress_blocks:
            add_crenellated_block_bm(bm, cam, x0, y0, x1, y1, yf, dp, nm, tf)

        # Lower Citadel Village Cluster & Stepped Approach Ramp below the gate
        lower_blocks = [
            (482, 260, 514, 286, 282.0, 10.0),
            (504, 248, 540, 276, 288.0, 10.0),
            (536, 246, 568, 274, 290.0, 10.0),
            (516, 272, 558, 296, 276.0, 10.0),
            (554, 262, 586, 288, 282.0, 10.0),
            (468, 284, 545, 302, 272.0, 8.0),   # lower retaining wall
            (635, 284, 671, 313, 270.0, 10.0),  # lower gate customs house
            (664, 298, 692, 316, 268.0, 9.0),   # road bend wall
        ]
        for x0, y0, x1, y1, yf, dp in lower_blocks:
            add_screen_box_bm(bm, cam, x0, y0, x1, y1, yf, dp, tf)

        # Stepped approach ramp descending from central gate
        add_extruded_screen_strip_bm(
            bm, cam,
            [(580, 278), (605, 265), (632, 254)],
            [(580, 292), (605, 282), (632, 270)],
            [282.0, 292.0, 302.0],
            8.0, tf
        )

        link_mesh_obj("L2_Citadel_Acropolis", bm, 5, mat, col)

    # -------------------------------------------------------------------------
    # BUILD COPPER-TIN QUARRY (ID=3)
    # -------------------------------------------------------------------------
    def build_quarry(cam, tf, mat, col):
        bm = bmesh.new()

        # Upper quarry rim walls
        add_screen_box_bm(bm, cam, 2, 143, 98, 166, 355.0, 10.0, tf)
        add_screen_box_bm(bm, cam, 195, 145, 282, 164, 340.0, 10.0, tf)

        # Upper cut cliff benches (left & right with recessed mine portals)
        add_screen_box_bm(bm, cam, 2, 158, 136, 214, 342.0, 24.0, tf)
        add_screen_box_bm(bm, cam, 135, 158, 156, 189, 342.0, 24.0, tf)
        add_screen_box_bm(bm, cam, 136, 188, 155, 213, 352.0, 14.0, tf)
        add_screen_box_bm(bm, cam, 155, 162, 192, 212, 336.0, 22.0, tf)

        add_screen_box_bm(bm, cam, 192, 161, 226, 206, 326.0, 22.0, tf)
        add_screen_box_bm(bm, cam, 225, 160, 247, 181, 326.0, 22.0, tf)
        add_screen_box_bm(bm, cam, 226, 180, 246, 205, 336.0, 14.0, tf)
        add_screen_box_bm(bm, cam, 246, 160, 306, 206, 318.0, 22.0, tf)

        # Mid quarry working terrace & cut rock walls
        add_extruded_screen_strip_bm(
            bm, cam,
            [(4, 212), (95, 216), (185, 212), (275, 204), (338, 206)],
            [(4, 246), (95, 250), (185, 248), (275, 240), (344, 228)],
            [324.0, 315.0, 306.0, 296.0, 290.0],
            26.0, tf
        )
        # Lower quarry bench & ramp
        add_extruded_screen_strip_bm(
            bm, cam,
            [(85, 244), (175, 248), (255, 242), (318, 232)],
            [(85, 266), (175, 276), (255, 270), (318, 254)],
            [305.0, 294.0, 285.0, 280.0],
            20.0, tf
        )

        # 2 True 3D Wooden A-Frame Hoist Cranes perched on upper cliff rim!
        def add_crane(bx, by, tx, ty, zc):
            b0 = unproject_px(cam, *xform_pt(bx - 10, by, tf), zc)
            b1 = unproject_px(cam, *xform_pt(bx + 8, by, tf), zc)
            mid = unproject_px(cam, *xform_pt(bx + 2, by - 22, tf), zc)
            tip = unproject_px(cam, *xform_pt(tx, ty, tf), zc - 2.0)
            hook = unproject_px(cam, *xform_pt(tx - 1, ty + 22, tf), zc - 2.0)

            def add_beam(p0, p1, r=0.55):
                v0, v1 = Vector(p0), Vector(p1)
                d = v1 - v0
                if d.length < 0.05:
                    return
                dn = d.normalized()
                up_ref = Vector((0, 1, 0)) if abs(dn.z) > 0.9 else Vector((0, 0, 1))
                u = dn.cross(up_ref).normalized() * r
                w = dn.cross(u).normalized() * r
                ring0 = [bm.verts.new(v0 + u), bm.verts.new(v0 + w), bm.verts.new(v0 - u), bm.verts.new(v0 - w)]
                ring1 = [bm.verts.new(v1 + u), bm.verts.new(v1 + w), bm.verts.new(v1 - u), bm.verts.new(v1 - w)]
                for k in range(4):
                    kn = (k + 1) % 4
                    bm.faces.new([ring0[k], ring0[kn], ring1[kn], ring1[k]])
                bm.faces.new(list(reversed(ring0)))
                bm.faces.new(ring1)

            add_beam(b0, mid, 0.55)
            add_beam(b1, mid, 0.55)
            add_beam(b0, tip, 0.55)
            add_beam(mid, tip, 0.55)
            add_beam(tip, hook, 0.28)
            add_box_bm(bm, hook[0] - 0.8, hook[0] + 0.8, hook[1] - 0.8, hook[1] + 0.8, hook[2] - 1.2, hook[2] + 0.6)

        add_crane(130, 159, 147, 125, 338.0)
        add_crane(226, 159, 244, 124, 325.0)

        link_mesh_obj("L2_Quarry_Cliff", bm, 3, mat, col)

    # -------------------------------------------------------------------------
    # BUILD TERRACED FARM & AQUEDUCT (ID=4)
    # -------------------------------------------------------------------------
    def build_farm(cam, tf, mat, col):
        bm = bmesh.new()

        # 1. Curved 7-Arch Stone Aqueduct (x=808..946, y=280..324)
        n_arches = 7
        aq_x0, aq_x1 = 808.0, 944.0
        aq_top, aq_mid, aq_zc = [], [], []
        for i in range(n_arches + 1):
            t = i / float(n_arches)
            x = aq_x0 + t * (aq_x1 - aq_x0)
            y_t = 307.0 - 24.0 * (t ** 1.35)
            aq_top.append((x, y_t))
            aq_mid.append((x, y_t + 8.5))
            aq_zc.append(258.0 + 26.0 * t)
        add_extruded_screen_strip_bm(bm, cam, aq_top, aq_mid, aq_zc, 6.5, tf)
        for i in range(n_arches + 1):
            t = i / float(n_arches)
            x = aq_x0 + t * (aq_x1 - aq_x0)
            y_t = 307.0 - 24.0 * (t ** 1.35) + 7.5
            y_b = y_t + 16.0
            add_screen_box_bm(bm, cam, x - 3.5, y_t, x + 3.5, y_b, 258.0 + 26.0 * t, 6.5, tf)

        # Left conduit retaining wall connecting aqueduct to upper slope
        add_extruded_screen_strip_bm(
            bm, cam,
            [(736, 304), (775, 307), (812, 307)],
            [(736, 316), (775, 320), (812, 322)],
            [248.0, 253.0, 258.0],
            6.0, tf
        )

        # 2. Stepped Curved Golden Wheat Terraces (4 dramatic 3D stepped benches!)
        tiers = [
            ([(602, 314), (668, 312), (735, 314), (805, 316)],
             [(602, 330), (668, 336), (735, 336), (805, 336)],
             [232.0, 238.0, 244.0, 252.0], 20.0),
            ([(706, 332), (768, 334), (838, 336), (866, 344)],
             [(706, 350), (768, 354), (838, 356), (866, 360)],
             [228.0, 234.0, 240.0, 244.0], 22.0),
            ([(722, 350), (792, 352), (865, 356), (928, 364), (1014, 364)],
             [(722, 370), (792, 374), (865, 376), (928, 382), (1014, 382)],
             [218.0, 222.0, 228.0, 234.0, 246.0], 22.0),
            ([(736, 370), (818, 374), (906, 378), (968, 382), (1022, 376)],
             [(736, 390), (818, 396), (906, 396), (968, 404), (1022, 392)],
             [208.0, 212.0, 218.0, 222.0, 236.0], 20.0),
        ]
        for tp, bp, zc, dp in tiers:
            add_extruded_screen_strip_bm(bm, cam, tp, bp, zc, dp, tf)

        # 3. Granaries & Conical Haystacks
        ax0, ay0, ax1, ay1 = xform_rect(860, 317, 892, 342, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 250.0, 9.0, roof_frac=0.35, ridge_x=True)
        X0, X1, Y0, Y1, Z0, Z1 = add_screen_box_bm(bm, cam, 895, 342, 932, 363, 244.0, 10.0, tf)
        add_dome_bm(bm, 0.5 * (X0 + X1), 0.5 * (Y0 + Y1), Z1, 0.48 * (X1 - X0), 0.48 * (Y1 - Y0), 3.6, segs=14, rings=5)
        for hx, hy, hr, hh, hyf in [(928, 321, 7.0, 12.0, 256.0), (971, 348, 8.5, 14.0, 248.0), (956, 366, 9.0, 15.0, 240.0)]:
            px, py = xform_pt(hx, hy, tf)
            X0h, X1h, Y0h, Y1h, Z0h, Z1h = solve_box_world_from_screen(cam, px - hr, py - hh, px + hr, py, hyf, 4.0)
            add_cylinder_bm(bm, 0.5 * (X0h + X1h), 0.5 * (Y0h + Y1h), Z0h, Z1h, 0.5 * (X1h - X0h), 0.4, segs=10)

        link_mesh_obj("L2_Farm_Terraces", bm, 4, mat, col)

    # -------------------------------------------------------------------------
    # BUILD BRONZE FOUNDRY (ID=6)
    # -------------------------------------------------------------------------
    def build_foundry(cam, tf, mat, col):
        bm = bmesh.new()

        def add_furnace(xt0, xt1, yt, xb0, xb1, ym, yb, y_front, depth_m):
            X0b, X1b, Y0b, Y1b, Z0b, Z1b = add_screen_box_bm(bm, cam, xb0, ym, xb1, yb, y_front, depth_m, tf)
            tx0, ty0, tx1, ty1 = xform_rect(xt0, yt, xt1, ym, tf)
            X0t, X1t, Y0t, Y1t, _, Z1t = solve_box_world_from_screen(
                cam, tx0, ty0, tx1, ty1, y_front + depth_m * 0.18, depth_m * 0.64
            )
            add_frustum_bm(bm,
                           X0b + 0.6, X1b - 0.6, Y0b + 0.6, Y1b - 0.6, Z1b - 0.2,
                           X0t, X1t, Y0t, Y1t, Z1t)

        # 3 Tall Tapered Blast-Furnace Chimneys seated cleanly on bare hillside
        add_furnace(216, 243, 338, 198, 262, 395, 438, 186.0, 10.5)  # Furnace #1 (left)
        add_furnace(296, 322, 320, 282, 338, 372, 414, 206.0, 10.5)  # Furnace #2 (middle-back)
        add_furnace(432, 454, 354, 412, 466, 398, 439, 184.0, 9.5)   # Furnace #3 (right)

        # Slag casting trough in front of Furnace #1
        add_screen_box_bm(bm, cam, 240, 424, 274, 443, 182.0, 5.0, tf)

        # 4 Pitched Timber Workshop Sheds
        sheds = [
            (116, 390, 202, 450, 180.0, 11.0, 0.42, True),   # left timber shed
            (324, 344, 395, 398, 206.0, 11.0, 0.45, True),   # upper-mid shed right of Furnace #2
            (384, 405, 438, 448, 182.0, 9.0,  0.42, True),   # lower-mid shed left of Furnace #3
            (462, 384, 505, 424, 188.0, 8.0,  0.38, True),   # right lean-to shed
        ]
        for x0, y0, x1, y1, yf, dp, rf, rx in sheds:
            ax0, ay0, ax1, ay1 = xform_rect(x0, y0, x1, y1, tf)
            add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, yf, dp, roof_frac=rf, ridge_x=rx)

        # Stone retaining terrace walls & steps along bottom of foundry yard
        add_extruded_screen_strip_bm(
            bm, cam,
            [(145, 448), (245, 456), (345, 446), (375, 430), (415, 446), (528, 444)],
            [(145, 474), (245, 480), (345, 472), (375, 464), (415, 468), (528, 466)],
            [168.0, 172.0, 176.0, 178.0, 174.0, 178.0],
            22.0, tf
        )

        link_mesh_obj("L2_Foundry_Furnaces", bm, 6, mat, col)

    # -------------------------------------------------------------------------
    # BUILD 3-ARCH STONE BRIDGE (ID=7 body + ID=9 parapet & 4 braziers)
    # -------------------------------------------------------------------------
    def build_bridge(cam, tf, mat, col):
        bm_body = bmesh.new()
        bm_para = bmesh.new()

        # Piece-wise spine of front parapet closely locked to crop_bridge.png & l2_bridge_occluder_mask!
        # z_spine calibrated so Pier 1 (y=615) and Pier 2 (y=666) physically intersect Z=0 river plane!
        spine_x =   [305, 365, 426, 467, 542, 576, 626, 658, 684, 728, 778, 860, 924, 956]
        y_ptop =    [475, 481, 485, 487, 488, 496, 513, 525, 535, 549, 566, 595, 620, 629]
        y_pbot =    [493, 496, 498, 500, 503, 512, 529, 542, 551, 566, 584, 614, 639, 646]
        z_spine =   [145, 141, 138, 136, 132, 130, 127, 125, 124, 121, 118, 114, 111, 110]

        def interp_curve(xs, ys, x):
            if x <= xs[0]:
                return ys[0]
            if x >= xs[-1]:
                return ys[-1]
            for i in range(len(xs) - 1):
                if xs[i] <= x <= xs[i + 1]:
                    t = (x - xs[i]) / float(xs[i + 1] - xs[i])
                    return ys[i] + t * (ys[i + 1] - ys[i])
            return ys[-1]

        # Calibrated roadway width in 3D meters so back parapet locks tightly onto painted far parapet!
        road_depth_m = 6.0
        para_thick_m = 1.05

        # 1. FRONT PARAPET WALL (ID=9)
        front_top_pts = [(x, y) for x, y in zip(spine_x, y_ptop)]
        front_bot_pts = [(x, y) for x, y in zip(spine_x, y_pbot)]
        add_extruded_screen_strip_bm(bm_para, cam, front_top_pts, front_bot_pts, z_spine, para_thick_m, tf)

        # 2. BACK PARAPET WALL (ID=9) — begins at x=348 where painted far parapet starts!
        back_x =    [348, 426, 467, 542, 576, 626, 658, 684, 728, 778, 860, 924, 956]
        back_v_ft, back_v_fb, back_v_bt, back_v_bb = [], [], [], []
        for x in back_x:
            yt = interp_curve(spine_x, y_ptop, x)
            yb = interp_curve(spine_x, y_pbot, x)
            zc = interp_curve(spine_x, z_spine, x)
            tx, ty = xform_pt(x, yt, tf)
            bx, by = xform_pt(x, yb, tf)
            pt = unproject_px(cam, tx, ty, zc)
            pb = unproject_px(cam, bx, by, zc)
            ox = 0.28 * road_depth_m
            oy = 0.96 * road_depth_m
            h_para = (pt[2] - pb[2]) * 0.92
            p0 = (pt[0] + ox, pt[1] + oy, pb[2] + h_para)
            p1 = (pt[0] + ox, pt[1] + oy, pb[2])
            p2 = (pt[0] + ox + 0.28 * para_thick_m, pt[1] + oy + 0.96 * para_thick_m, pb[2] + h_para)
            p3 = (pt[0] + ox + 0.28 * para_thick_m, pt[1] + oy + 0.96 * para_thick_m, pb[2])
            back_v_ft.append(bm_para.verts.new(p0))
            back_v_fb.append(bm_para.verts.new(p1))
            back_v_bt.append(bm_para.verts.new(p2))
            back_v_bb.append(bm_para.verts.new(p3))
        for i in range(len(back_x) - 1):
            bm_para.faces.new([back_v_fb[i], back_v_fb[i + 1], back_v_ft[i + 1], back_v_ft[i]])
            bm_para.faces.new([back_v_bt[i], back_v_bt[i + 1], back_v_bb[i + 1], back_v_bb[i]])
            bm_para.faces.new([back_v_ft[i], back_v_ft[i + 1], back_v_bt[i + 1], back_v_bt[i]])
            bm_para.faces.new([back_v_bb[i], back_v_bb[i + 1], back_v_fb[i + 1], back_v_fb[i]])
        bm_para.faces.new([back_v_bb[0], back_v_fb[0], back_v_ft[0], back_v_bt[0]])
        bm_para.faces.new([back_v_fb[-1], back_v_bb[-1], back_v_bt[-1], back_v_ft[-1]])

        # 3. 4 BRIDGE BRAZIERS (ID=9): (447,484), (502,469), (658,526), (712,505)
        add_brazier_bm(bm_para, cam, 447, 480, 12.5, 16.5, 134.5, tf)
        add_brazier_bm(bm_para, cam, 502, 466, 12.0, 15.5, 139.0, tf)
        add_brazier_bm(bm_para, cam, 658, 521, 14.5, 18.0, 123.0, tf)
        add_brazier_bm(bm_para, cam, 712, 503, 13.5, 16.5, 127.5, tf)

        # 4. BRIDGE ROADWAY DECK + SPANDRELS + 3 REAL OPEN VAULTED ARCHES + RIVER PIERS (ID=7)!
        arch_specs = [
            # (x_left, x_right, y_crown, y_spring_L, y_spring_R)
            (366.0, 427.0, 517.0, 565.0, 576.0),  # Arch 1 (left small arch)
            (467.0, 626.0, 524.0, 614.0, 634.0),  # Arch 2 (central grand arch over river)
            (684.0, 777.0, 589.0, 650.0, 652.0),  # Arch 3 (right arch over river/shore)
        ]

        def bridge_bottom_y(x):
            for ax0, ax1, yc, ysl, ysr in arch_specs:
                if ax0 < x < ax1:
                    u = (x - ax0) / (ax1 - ax0)
                    s = math.sqrt(max(0.0, 1.0 - (2.0 * u - 1.0) ** 2))
                    ys = ysl * (1.0 - u) + ysr * u
                    return ys - (ys - yc) * s
            if x <= 366.0:
                return 556.0 + (x - 305.0) * 0.14
            if 427.0 <= x <= 467.0:
                return 615.0  # Pier 1 meets river waterline cleanly!
            if 626.0 <= x <= 684.0:
                return 666.0  # Pier 2 meets river waterline cleanly!
            t = (x - 777.0) / max(956.0 - 777.0, 1.0)
            return 651.0 + t * 5.0

        xs_sample = sorted(set(
            list(range(305, 957, 6)) +
            [365, 366, 367, 372, 380, 395, 412, 420, 426, 427, 428,
             466, 467, 468, 474, 486, 505, 525, 545, 565, 585, 605, 618, 625, 626, 627,
             683, 684, 685, 692, 705, 725, 745, 762, 770, 776, 777, 778, 924, 956]
        ))

        ox_full = 0.28 * (road_depth_m + para_thick_m)
        oy_full = 0.96 * (road_depth_m + para_thick_m)
        vf_t, vf_b, vb_t, vb_b = [], [], [], []
        for x in xs_sample:
            yt = interp_curve(spine_x, y_pbot, x) - 1.0
            yb = bridge_bottom_y(x)
            zc = interp_curve(spine_x, z_spine, x)
            tx, ty = xform_pt(x, yt, tf)
            bx, by = xform_pt(x, yb, tf)
            pt = unproject_px(cam, tx, ty, zc)
            pb = unproject_px(cam, bx, by, zc)
            zb = pb[2]
            vf_t.append(bm_body.verts.new(pt))
            vf_b.append(bm_body.verts.new((pb[0], pt[1], zb)))
            vb_t.append(bm_body.verts.new((pt[0] + ox_full, pt[1] + oy_full, pt[2])))
            vb_b.append(bm_body.verts.new((pb[0] + ox_full, pt[1] + oy_full, zb)))

        for i in range(len(xs_sample) - 1):
            bm_body.faces.new([vf_b[i], vf_b[i + 1], vf_t[i + 1], vf_t[i]])
            bm_body.faces.new([vb_t[i], vb_t[i + 1], vb_b[i + 1], vb_b[i]])
            bm_body.faces.new([vf_t[i], vf_t[i + 1], vb_t[i + 1], vb_t[i]])
            bm_body.faces.new([vb_b[i], vb_b[i + 1], vf_b[i + 1], vf_b[i]])
        bm_body.faces.new([vb_b[0], vf_b[0], vf_t[0], vb_t[0]])
        bm_body.faces.new([vf_b[-1], vb_b[-1], vb_t[-1], vf_t[-1]])

        link_mesh_obj("L2_Bridge_Body_Arches", bm_body, 7, mat, col)
        link_mesh_obj("L2_Bridge_Parapet_Braziers", bm_para, 9, mat, col)

    # -------------------------------------------------------------------------
    # BUILD RIVER HARBOR STRUCTURES (ID=7)
    # -------------------------------------------------------------------------
    def build_harbor(cam, tf, mat, col):
        bm = bmesh.new()

        # 1. Right-Cliff Watchtower & Crenellated Battlement Curtain Wall!
        add_crenellated_block_bm(bm, cam, 1048, 305, 1122, 404, 198.0, 15.0, 5, tf)
        add_crenellated_block_bm(bm, cam, 1106, 352, 1185, 401, 206.0, 8.5, 6, tf)

        # 2. Inner Harbor Peninsula Quay, 2 Warehouses & 2 Wooden Jetties (behind bridge!)
        add_extruded_screen_strip_bm(
            bm, cam,
            [(695, 496), (785, 496), (860, 488), (924, 480)],
            [(695, 514), (785, 516), (860, 504), (924, 492)],
            [158.0, 162.0, 166.0, 170.0],
            18.0, tf
        )
        ax0, ay0, ax1, ay1 = xform_rect(700, 444, 778, 496, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 164.0, 10.5, roof_frac=0.40, ridge_x=True)
        add_screen_box_bm(bm, cam, 774, 434, 854, 486, 170.0, 10.5, tf)
        add_screen_box_bm(bm, cam, 804, 512, 856, 526, 154.0, 4.5, tf)
        add_screen_box_bm(bm, cam, 864, 492, 916, 504, 162.0, 4.5, tf)

        # 3. Right-Shore Harbor Village Houses, Quay & Market Canopy (seated cleanly on right bank!)
        ax0, ay0, ax1, ay1 = xform_rect(1112, 436, 1178, 484, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 154.0, 9.5, roof_frac=0.38, ridge_x=True)
        add_screen_box_bm(bm, cam, 1164, 456, 1212, 494, 150.0, 8.5, tf)
        ax0, ay0, ax1, ay1 = xform_rect(1114, 486, 1196, 544, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 136.0, 10.0, roof_frac=0.38, ridge_x=True)
        ax0, ay0, ax1, ay1 = xform_rect(1038, 516, 1148, 592, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 122.0, 11.0, roof_frac=0.40, ridge_x=True)
        ax0, ay0, ax1, ay1 = xform_rect(974, 518, 1026, 556, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 132.0, 6.5, roof_frac=0.48, ridge_x=False)
        # Compact right stone quay wall right along shore edge (zero water overshoot!)
        add_screen_box_bm(bm, cam, 1068, 470, 1116, 496, 152.0, 5.5, tf)

        # 4. Foreground Wooden Jetty & Covered Market Stalls (in front of bridge!)
        add_screen_box_bm(bm, cam, 458, 682, 550, 720, 102.0, 6.5, tf)
        ax0, ay0, ax1, ay1 = xform_rect(698, 648, 818, 744, tf)
        add_pitched_house_bm(bm, cam, ax0, ay0, ax1, ay1, 96.0, 8.5, roof_frac=0.36, ridge_x=True)

        link_mesh_obj("L2_Harbor_Structures", bm, 7, mat, col)

    # -------------------------------------------------------------------------
    # SETUP BLENDER SCENE & RUN MODE
    # -------------------------------------------------------------------------
    def setup_camera_and_render(cam, samples, is_id_pass=False):
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(samples)
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 0
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.transmission_bounces = 0
        scene.cycles.volume_bounces = 0
        scene.cycles.transparent_max_bounces = 0
        scene.render.resolution_x = IMG_W
        scene.render.resolution_y = IMG_H
        scene.render.resolution_percentage = 100
        scene.view_settings.view_transform = "Raw"
        scene.display_settings.display_device = "sRGB"

        if is_id_pass:
            scene.cycles.pixel_filter_type = "BOX"
            scene.cycles.filter_width = 0.01
        else:
            scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
            scene.cycles.filter_width = 1.5

        # Black zero-ambient world
        world = bpy.data.worlds.new("ZeroAmbientWorld")
        world.use_nodes = True
        wnt = world.node_tree
        wnt.nodes.clear()
        bg = wnt.nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        bg.inputs["Strength"].default_value = 0.0
        wout = wnt.nodes.new("ShaderNodeOutputWorld")
        wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])
        scene.world = world

        # Camera
        cam_data = bpy.data.cameras.new("L2_Camera")
        cam_data.lens = cam["lens_mm"]
        cam_data.sensor_fit = "HORIZONTAL"
        cam_data.sensor_width = cam["sensor_w"]
        cam_data.clip_start = 1.0
        cam_data.clip_end = 2500.0
        cam_obj = bpy.data.objects.new("L2_Camera", cam_data)
        cam_obj.location = Vector(cam["cam_loc"])
        cam_obj.rotation_euler = Euler(cam["rot_euler_xyz"], "XYZ")
        scene.collection.objects.link(cam_obj)
        scene.camera = cam_obj
        return cam_obj

    def export_wireframe_edges(cam, out_path):
        """Project all architectural proxy mesh edges (pass_index >= 3) via exact Blender camera."""
        scene = bpy.context.scene
        depsgraph = bpy.context.evaluated_depsgraph_get()
        edges_by_id = {}
        for obj in scene.objects:
            if obj.type != "MESH" or obj.pass_index < 3:
                continue
            pid = int(obj.pass_index)
            lst = edges_by_id.setdefault(str(pid), [])
            me = obj.data
            mat_w = obj.matrix_world
            verts_2d = []
            for v in me.vertices:
                pw = mat_w @ v.co
                px, py, zc = project_world(cam, pw.x, pw.y, pw.z)
                verts_2d.append((px, py, zc))
            for e in me.edges:
                a = verts_2d[e.vertices[0]]
                b = verts_2d[e.vertices[1]]
                if a[2] > 1.0 and b[2] > 1.0:
                    lst.append([round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1)])
        with open(out_path, "w") as f:
            json.dump(edges_by_id, f)

    def render_object_id(out_dir):
        scene = bpy.context.scene
        scene.view_layers[0].use_pass_object_index = True
        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        math_n = nt.nodes.new("CompositorNodeMath")
        math_n.operation = "DIVIDE"
        math_n.inputs[1].default_value = 255.0
        fo = nt.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(out_dir)
        fo.format.file_format = "PNG"
        fo.format.color_mode = "BW"
        fo.format.color_depth = "8"
        fo.format.compression = 0
        fo.file_slots[0].path = "object_id_"
        nt.links.new(rl.outputs["IndexOB"], math_n.inputs[0])
        nt.links.new(math_n.outputs[0], fo.inputs[0])
        scene.frame_set(1)
        bpy.ops.render.render(write_still=False)

    def render_shadows(sun_schedule, out_dir, sun_angle_deg=8.0, samples_shad=32, samples_unshad=1):
        scene = bpy.context.scene
        scene.use_nodes = False
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "BW"
        scene.render.image_settings.color_depth = "16"
        scene.render.image_settings.compression = 15

        # Create sun lamp normalized by pi so Diffuse BSDF outputs direct max(N.L, 0) in [0..1]
        sun_data = bpy.data.lights.new("Sun_L2", type="SUN")
        sun_data.energy = math.pi
        sun_data.angle = math.radians(sun_angle_deg)
        sun_obj = bpy.data.objects.new("Sun_L2", sun_data)
        scene.collection.objects.link(sun_obj)

        for entry in sun_schedule:
            tag = entry["tag"]
            # Direction FROM scene TOWARD sun -> lamp points in -L
            L = Vector(entry["sun_dir"]).normalized()
            rot_q = (-L).to_track_quat("-Z", "Y")
            sun_obj.rotation_euler = rot_q.to_euler()

            # 1. Shadowed pass (32 samples, 8.0-deg soft sun, Cycles cast_shadow=True)
            sun_data.use_shadow = True
            sun_data.cycles.cast_shadow = True
            scene.cycles.samples = int(samples_shad)
            scene.render.filepath = str(Path(out_dir) / f"shad_{tag}.png")
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"[Blender] Rendered shad_{tag} ({samples_shad} spp, {sun_angle_deg} deg) in {time.time()-t0:.1f}s")

            # 2. Unshadowed direct pass (Cycles cast_shadow=False -> pure N.L reference!)
            sun_data.use_shadow = False
            sun_data.cycles.cast_shadow = False
            scene.cycles.samples = int(samples_unshad)
            scene.render.filepath = str(Path(out_dir) / f"unshad_{tag}.png")
            t1 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"[Blender] Rendered unshad_{tag} ({samples_unshad} spp, unshadowed) in {time.time()-t1:.1f}s")

    def run_blender_worker(job_path):
        with open(job_path) as f:
            job = json.load(f)
        clear_scene()
        cam = job["camera"]
        tf = job["fit_offsets"]
        mode = job["mode"]

        col = bpy.context.scene.collection
        mat = create_flat_material("ClayWhite", (1.0, 1.0, 1.0))

        build_terrain_and_river(job, cam, mat, col)
        build_wonder(cam, tf["wonder"], mat, col)
        build_citadel(cam, tf["citadel"], mat, col)
        build_quarry(cam, tf["quarry"], mat, col)
        build_farm(cam, tf["farm"], mat, col)
        build_foundry(cam, tf["foundry"], mat, col)
        build_bridge(cam, tf["bridge"], mat, col)
        build_harbor(cam, tf["harbor"], mat, col)

        out_dir = Path(job["work_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)

        if mode in ("align", "full"):
            setup_camera_and_render(cam, samples=1, is_id_pass=True)
            render_object_id(out_dir)
            export_wireframe_edges(cam, out_dir / "wireframe_edges.json")

        if mode in ("bake_shadows", "full"):
            setup_camera_and_render(cam, samples=job["samples"], is_id_pass=False)
            render_shadows(
                job["sun_schedule"],
                out_dir,
                sun_angle_deg=job["sun_angle_deg"],
                samples_shad=job["samples"],
                samples_unshad=1,
            )

        if job.get("save_blend"):
            bpy.ops.wm.save_as_mainfile(filepath=job["save_blend"])

    if __name__ == "__main__":
        idx = sys.argv.index("--blender-worker")
        run_blender_worker(sys.argv[idx + 1])
        sys.exit(0)


# =============================================================================
# SYSTEM PYTHON DRIVER (numpy, cv2, PIL, scipy)
# =============================================================================
import argparse
import cv2
import numpy as np
from PIL import Image


def read_rg16_depth(path: Path) -> np.ndarray:
    arr = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    return (arr[..., 0] * 256.0 + arr[..., 1]) / 65535.0


def save_webp_lossless(arr: np.ndarray, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "L" if arr.ndim == 2 else ("RGBA" if arr.shape[2] == 4 else "RGB")
    Image.fromarray(arr.astype(np.uint8), mode=mode).save(
        str(path), format="WEBP", lossless=True, quality=100, method=6
    )


def compose_l2_inputs(repo_root: Path):
    sc_dir = repo_root / "assets/scenes_e/bronze_land"
    exp_dir = repo_root / "assets/scenes_e/bronze_land_cinema_exp"
    man = json.loads((sc_dir / "scene_manifest.json").read_text())

    base_rgb = np.asarray(Image.open(sc_dir / "base_wild.webp").convert("RGB"), dtype=np.float32)
    base_depth = read_rg16_depth(sc_dir / "base_wild_depth.png")
    comp_rgb = base_rgb.copy()
    comp_depth = base_depth.copy()

    zones = sorted(man["zones"], key=lambda z: (z["zOrder"], z["id"]))
    zone_alphas = {}
    for z in zones:
        r = z["rect"]
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]
        z_rgba = np.asarray(Image.open(sc_dir / z["assets"]["albedo"]).convert("RGBA"), dtype=np.float32)
        z_d = read_rg16_depth(sc_dir / z["assets"]["depth"])
        a = z_rgba[..., 3:4] / 255.0
        comp_rgb[y:y+h, x:x+w] = comp_rgb[y:y+h, x:x+w] * (1.0 - a) + z_rgba[..., :3] * a
        if z["id"] != "river":
            # Keep terrain depth clean (bridge is modeled in real 3D, not baked into river terrain!)
            comp_depth[y:y+h, x:x+w] = comp_depth[y:y+h, x:x+w] * (1.0 - a[..., 0]) + z_d * a[..., 0]
        full_a = np.zeros((IMG_H, IMG_W), dtype=np.float32)
        full_a[y:y+h, x:x+w] = a[..., 0]
        zone_alphas[z["id"]] = full_a

    # Water mask composition (base + zone_river_water)
    wb = np.asarray(Image.open(sc_dir / "water_mask.webp").convert("RGB"), dtype=np.float32)
    wr = np.asarray(Image.open(sc_dir / "zone_river_water.webp").convert("RGBA"), dtype=np.float32)
    r_riv = [z["rect"] for z in zones if z["id"] == "river"][0]
    rx, ry, rw, rh = r_riv["x"], r_riv["y"], r_riv["w"], r_riv["h"]
    w_comp = wb.copy()
    wa = wr[..., 3:4] / 255.0
    w_comp[ry:ry+rh, rx:rx+rw] = w_comp[ry:ry+rh, rx:rx+rw] * (1.0 - wa) + wr[..., :3] * wa

    cut_masks = np.asarray(Image.open(exp_dir / "mid_cutout_masks.webp").convert("RGB"))
    cut_alpha = np.asarray(Image.open(exp_dir / "mid_cutout_alpha.webp").convert("L"))
    cut_wonder = np.asarray(Image.open(exp_dir / "mid_cutout_wonder.webp").convert("RGB"))
    bridge_occ = np.asarray(Image.open(exp_dir / "l2_bridge_occluder_mask.webp").convert("RGB"))

    return {
        "manifest": man,
        "comp_rgb": np.clip(comp_rgb, 0, 255).astype(np.uint8),
        "base_depth": base_depth,
        "comp_depth": comp_depth,
        "water_base": wb,
        "water_comp": w_comp,
        "cut_masks": cut_masks,
        "cut_alpha": cut_alpha,
        "cut_wonder": cut_wonder,
        "bridge_occ": bridge_occ,
        "zone_alphas": zone_alphas,
    }


def build_terrain_and_river_binaries(data, cam, work_dir: Path):
    """
    Build clean, smoothly filtered Depth-to-Mesh valley terrain grid from bare base_wild_depth
    (ZERO sky geometry, ZERO terrain slicing through erected 3D buildings!) and continuous Z=0
    river water mesh flowing cleanly underneath the 3-arch bridge without shoreline spillover.
    """
    H, W = IMG_H, IMG_W
    cut_masks = data["cut_masks"]
    wild_mask = cut_masks[..., 0] >= 128

    # Start from bare wild terrain depth (before buildings were erected!)
    d_clean = data["base_depth"].copy()

    # Theoretical river-plane depth as function of row y
    z_plane = np.zeros(H, dtype=np.float32)
    for y in range(H):
        _, t = unproject_to_world_z(cam, W * 0.5, float(y), 0.0)
        z_plane[y] = t
    d_plane = np.clip(np.log(np.maximum(z_plane / 81.0, 1.05)) / 2.15, 0.08, 0.85)[:, None]

    # Fix the known Arch-3 depth artifact spike in base_wild_depth (y>520 where d > d_plane + 0.14)
    spike = (np.arange(H)[:, None] > 520) & (d_clean > d_plane + 0.14)
    if spike.any():
        d_clean = np.where(spike, d_plane, d_clean)

    # Smooth bilateral + Gaussian filter to eliminate depth-map micro-bumps while preserving grand cliffs & valley ridges
    d_u8 = np.clip(d_clean * 255.0, 0, 255).astype(np.float32)
    d_filt = cv2.bilateralFilter(d_u8, 11, 24.0, 7.0) / 255.0
    d_filt = cv2.GaussianBlur(d_filt, (15, 15), 4.0)

    # Gently seat terrain behind architectural footprints (+0.025 depth offset inside building zones)
    # so 3D architectural proxies stand cleanly on the bare hillside & cast shadows onto it
    bldg_union = np.zeros((H, W), dtype=np.float32)
    for zid in ("quarry", "farm", "center", "industry", "wonder_bronze"):
        bldg_union = np.maximum(bldg_union, data["zone_alphas"][zid])
    # Also include watchtower & right-shore village footprints in river zone
    bldg_union[305:415, 1040:1195] = np.maximum(bldg_union[305:415, 1040:1195], 1.0)
    bldg_union[430:600, 965:1220] = np.maximum(bldg_union[430:600, 965:1220], 1.0)
    bldg_union[430:530, 690:930] = np.maximum(bldg_union[430:530, 690:930], 1.0)
    bldg_smooth = cv2.GaussianBlur(bldg_union, (15, 15), 4.0)
    d_filt = np.clip(d_filt + 0.028 * bldg_smooth, 0.08, 0.86)

    # River channel mask: exact painted water shoreline from water_comp, bridged ONLY under the 3-arch bridge!
    river_cont = data["water_comp"][..., 0] > 110
    # Bridge water cleanly underneath Arch 2 & Arch 3 using base_wild's unobstructed river mask
    under_bridge = np.zeros((H, W), dtype=bool)
    under_bridge[515:672, 420:785] = True
    river_cont |= (under_bridge & (data["water_base"][..., 0] > 85))
    # Ensure Arch 3 right river channel stays cleanly connected under Arch 3 (x=682..778, y=585..655)
    river_cont[588:652, 682:776] = True
    # Remove any isolated tiny specks and keep strictly below far river cliff (y >= 388)
    river_cont[:388, :] = False
    k_small = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    river_cont = cv2.morphologyEx(river_cont.astype(np.uint8), cv2.MORPH_CLOSE, k_small) > 0

    # Build 337x190 terrain grid (step = 4 px) with top boundary snapped cleanly to wild_mask ridge
    step = 4
    gw = W // step + 1
    gh = H // step + 1
    xs_t = np.zeros((gh, gw), dtype=np.float32)
    ys_t = np.zeros((gh, gw), dtype=np.float32)
    zs_t = np.zeros((gh, gw), dtype=np.float32)
    val_t = np.zeros((gh, gw), dtype=np.uint8)

    # Precompute exact wild ridge y per column for snapping top terrain rim
    ridge_y = np.full(W, H, dtype=np.int32)
    for x in range(W):
        col_y = np.where(wild_mask[:, x])[0]
        if len(col_y):
            ridge_y[x] = int(col_y[0])

    # Depress terrain bed cleanly below Z=0 inside river channel so flat Z=0 river water emerges cleanly
    river_bed_dep = cv2.dilate(river_cont.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0

    for j in range(gh):
        py_nom = min(H - 1, j * step)
        for i in range(gw):
            px = min(W - 1, i * step)
            ry = ridge_y[px]
            if py_nom < ry:
                if py_nom + step >= ry + 1 and ry + 1 < H:
                    py = ry + 1
                else:
                    continue
            else:
                py = py_nom
            if not wild_mask[py, px]:
                continue
            zc = depth_to_zcam(d_filt[py, px])
            X, Y, Z = unproject_px(cam, float(px), float(py), zc)
            if river_bed_dep[py, px]:
                Z = min(Z, -2.5)
            xs_t[j, i] = X
            ys_t[j, i] = Y
            zs_t[j, i] = Z
            val_t[j, i] = 1

    terrain_bin = work_dir / "terrain_grid.bin"
    with open(terrain_bin, "wb") as f:
        f.write(struct.pack("<ii", gw, gh))
        f.write(xs_t.tobytes())
        f.write(ys_t.tobytes())
        f.write(zs_t.tobytes())
        f.write(val_t.tobytes())

    # River plane grid (higher resolution step=3 for crisp river bank contour!)
    rstep = 3
    rw = W // rstep + 1
    rh = H // rstep + 1
    rxs = np.zeros((rh, rw), dtype=np.float32)
    rys = np.zeros((rh, rw), dtype=np.float32)
    rzs = np.zeros((rh, rw), dtype=np.float32)
    rval = np.zeros((rh, rw), dtype=np.uint8)

    for j in range(rh):
        py = min(H - 1, j * rstep)
        for i in range(rw):
            px = min(W - 1, i * rstep)
            if not river_cont[py, px]:
                continue
            (X, Y, Z), _ = unproject_to_world_z(cam, float(px), float(py), 0.0)
            rxs[j, i] = X
            rys[j, i] = Y
            rzs[j, i] = 0.0
            rval[j, i] = 1

    river_bin = work_dir / "river_grid.bin"
    with open(river_bin, "wb") as f:
        f.write(struct.pack("<ii", rw, rh))
        f.write(rxs.tobytes())
        f.write(rys.tobytes())
        f.write(rzs.tobytes())
        f.write(rval.tobytes())

    return str(terrain_bin), str(river_bin), river_cont


# =============================================================================
# ALIGNMENT METRIC (exact Chebyshev distance to painting Sobel p88 strong edges)
# =============================================================================
def compute_sobel_strong_edges(rgb: np.ndarray, pct: float = 88.0) -> np.ndarray:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)
    thr = float(np.percentile(grad, pct))
    return grad >= thr


def chebyshev_dist_to_mask(mask: np.ndarray, max_r: int = 28) -> np.ndarray:
    """Exact L_inf (Chebyshev) distance transform to boolean mask, capped at max_r."""
    cur = mask.astype(np.uint8)
    dist = np.full(mask.shape, max_r, dtype=np.int32)
    dist[cur > 0] = 0
    kernel = np.ones((3, 3), dtype=np.uint8)
    for r in range(1, max_r + 1):
        nxt = cv2.dilate(cur, kernel)
        newly = (nxt > 0) & (cur == 0)
        dist[newly] = r
        cur = nxt
    return dist


def mask_boundary(mask: np.ndarray) -> np.ndarray:
    u8 = mask.astype(np.uint8)
    er = cv2.erode(u8, np.ones((3, 3), np.uint8))
    return (u8 > 0) & (er == 0)


LANDMARK_SPECS = [
    ("L2_wonder_temple",           [8],    "wonder"),
    ("L2_bridge_parapet_braziers", [9],    "bridge"),
    ("L2_bridge_and_harbor",       [7, 9], "harbor"),
    ("L2_foundry_furnaces",        [6],    "foundry"),
    ("L2_citadel_walls",           [5],    "citadel"),
    ("L2_farm_terraces",           [4],    "farm"),
    ("L2_quarry_cliff",            [3],    "quarry"),
]


def evaluate_alignment(obj_id: np.ndarray, cheb_dist: np.ndarray) -> dict:
    results = {}
    for name, ids, _ in LANDMARK_SPECS:
        m = np.isin(obj_id, ids)
        bnd = mask_boundary(m)
        if bnd.sum() == 0:
            results[name] = {
                "ids": ids,
                "pixelCount": 0,
                "boundaryPixels": 0,
                "medianPx": 28.0,
                "meanPx": 28.0,
                "p75Px": 28.0,
                "p90Px": 28.0,
                "within2PxPct": 0.0,
                "within4PxPct": 0.0,
            }
            continue
        ds = cheb_dist[bnd].astype(np.float64)
        results[name] = {
            "ids": ids,
            "pixelCount": int(m.sum()),
            "boundaryPixels": int(bnd.sum()),
            "medianPx": round(float(np.median(ds)), 3),
            "meanPx": round(float(np.mean(ds)), 3),
            "p75Px": round(float(np.percentile(ds, 75)), 3),
            "p90Px": round(float(np.percentile(ds, 90)), 3),
            "within2PxPct": round(float((ds <= 2.0).mean() * 100.0), 2),
            "within4PxPct": round(float((ds <= 4.0).mean() * 100.0), 2),
        }
    return results


def estimate_best_shift(mask: np.ndarray, cheb_dist: np.ndarray, max_shift: int = 8) -> tuple:
    """Find integer (dx, dy) minimizing mean/median Chebyshev edge distance of shifted boundary."""
    bnd = mask_boundary(mask)
    ys, xs = np.where(bnd)
    if len(ys) < 20:
        return (0, 0, 28.0)
    H, W = cheb_dist.shape
    best_score = 1e9
    best_dx, best_dy = 0, 0
    for dy in range(-max_shift, max_shift + 1):
        ny = np.clip(ys + dy, 0, H - 1)
        for dx in range(-max_shift, max_shift + 1):
            nx = np.clip(xs + dx, 0, W - 1)
            ds = cheb_dist[ny, nx]
            # Smooth objective combining median + mean so tie-breaks converge tightly
            score = float(np.median(ds)) + 0.35 * float(np.mean(ds))
            if score < best_score:
                best_score = score
                best_dx, best_dy = dx, dy
    return (best_dx, best_dy, best_score)


# =============================================================================
# OVERLAY & 200% LANDMARK BOARD RENDERING
# =============================================================================
ID_COLORS_RGB = {
    0: (0, 0, 0),
    1: (110, 155, 95),
    2: (40, 160, 255),
    3: (255, 165, 50),    # quarry: amber
    4: (240, 230, 50),    # farm: bright yellow
    5: (255, 70, 90),     # citadel: coral-red
    6: (255, 100, 20),    # foundry: fiery orange
    7: (50, 235, 225),    # bridge body + harbor: cyan
    8: (255, 215, 0),     # wonder: gold
    9: (255, 45, 235),    # bridge parapet + braziers: magenta
}


def render_fit_overlays(comp_rgb: np.ndarray, obj_id: np.ndarray, edges_json: Path,
                        align_metrics: dict, out_full: Path, out_200: Path):
    H, W = comp_rgb.shape[:2]
    vis = comp_rgb.astype(np.float32).copy()

    # Subtle translucent tint on architectural IDs so zone coverage is readable
    tint = np.zeros_like(vis)
    alpha_t = np.zeros((H, W, 1), dtype=np.float32)
    for pid in range(3, 10):
        m = obj_id == pid
        tint[m] = ID_COLORS_RGB[pid]
        alpha_t[m] = 0.14
    vis = vis * (1.0 - alpha_t) + tint * alpha_t

    # Draw semi-transparent colored 3D wireframe directly from Blender's projected edges
    wire_layer = np.zeros((H, W, 3), dtype=np.uint8)
    wire_mask = np.zeros((H, W), dtype=np.uint8)
    if edges_json.exists():
        edges_by_id = json.loads(edges_json.read_text())
        for pid_s, segs in edges_by_id.items():
            pid = int(pid_s)
            col = ID_COLORS_RGB.get(pid, (255, 255, 255))
            for x0, y0, x1, y1 in segs:
                p0 = (int(round(x0)), int(round(y0)))
                p1 = (int(round(x1)), int(round(y1)))
                cv2.line(wire_layer, p0, p1, col, 1, cv2.LINE_AA)
                cv2.line(wire_mask, p0, p1, 255, 1, cv2.LINE_AA)

    wm = (wire_mask.astype(np.float32) / 255.0)[..., None] * 0.58
    vis = vis * (1.0 - wm) + wire_layer.astype(np.float32) * wm

    # Draw crisp 1px 0-AA Object-ID silhouette contours on top
    vis_u8 = np.clip(vis, 0, 255).astype(np.uint8)
    for pid in [3, 4, 5, 6, 7, 8, 9]:
        bnd = mask_boundary(obj_id == pid)
        vis_u8[bnd] = ID_COLORS_RGB[pid]

    # Add legend & metrics HUD in top-left sky strip
    hud_lines = [
        "L2 Concept-First 3D Proxy Fit Overlay (Wireframe + 0-AA ID Contours)",
        " | ".join([
            f"{k.replace('L2_', '')}: med={v['medianPx']:.2f}px"
            for k, v in align_metrics.items()
        ][:4]),
        " | ".join([
            f"{k.replace('L2_', '')}: med={v['medianPx']:.2f}px"
            for k, v in align_metrics.items()
        ][4:]),
    ]
    cv2.rectangle(vis_u8, (8, 6), (1336, 56), (12, 16, 24), -1)
    for idx, line in enumerate(hud_lines):
        cv2.putText(vis_u8, line, (16, 21 + idx * 15), cv2.FONT_HERSHEY_SIMPLEX,
                    0.44, (240, 245, 255) if idx == 0 else (155, 240, 200), 1, cv2.LINE_AA)

    out_full.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(vis_u8).save(out_full)

    # 200% Zoomed 4-Panel Landmark Alignment Board!
    # Clean overlay without HUD for zoomed crops
    vis_clean = np.clip(vis, 0, 255).astype(np.uint8)
    for pid in [3, 4, 5, 6, 7, 8, 9]:
        bnd = mask_boundary(obj_id == pid)
        vis_clean[bnd] = ID_COLORS_RGB[pid]

    panels = [
        ("1. Sun Temple Wonder (ID=8)", (520, 46, 800, 226),
         f"med={align_metrics['L2_wonder_temple']['medianPx']:.2f}px  mean={align_metrics['L2_wonder_temple']['meanPx']:.2f}px"),
        ("2. 3-Arch Bridge + Braziers (ID=7,9)", (290, 445, 970, 690),
         f"para={align_metrics['L2_bridge_parapet_braziers']['medianPx']:.2f}px  all={align_metrics['L2_bridge_and_harbor']['medianPx']:.2f}px"),
        ("3. Bronze Foundry 3 Furnaces (ID=6)", (95, 312, 545, 492),
         f"med={align_metrics['L2_foundry_furnaces']['medianPx']:.2f}px  mean={align_metrics['L2_foundry_furnaces']['meanPx']:.2f}px"),
        ("4. Quarry / Citadel / Farm Close-Ups (ID=3,4,5)", None,
         f"quarry={align_metrics['L2_quarry_cliff']['medianPx']:.2f}  citadel={align_metrics['L2_citadel_walls']['medianPx']:.2f}  farm={align_metrics['L2_farm_terraces']['medianPx']:.2f}px"),
    ]
    pw, ph = 840, 440
    board = np.full((ph * 2 + 24, pw * 2 + 24, 3), 18, dtype=np.uint8)
    for idx, (title, rect, stat) in enumerate(panels):
        r_i, c_i = idx // 2, idx % 2
        bx = 8 + c_i * (pw + 8)
        by = 8 + r_i * (ph + 8)
        cv2.rectangle(board, (bx, by), (bx + pw, by + ph), (32, 38, 48), -1)
        cv2.putText(board, f"{title}   [{stat}]", (bx + 10, by + 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.50, (245, 248, 255), 1, cv2.LINE_AA)
        if rect is not None:
            x0, y0, x1, y1 = rect
            crop = vis_clean[y0:y1, x0:x1]
            ch, cw = crop.shape[:2]
            sc = min(2.0, (pw - 12) / float(cw), (ph - 36) / float(ch))
            rw_p, rh_p = int(round(cw * sc)), int(round(ch * sc))
            resized = cv2.resize(crop, (rw_p, rh_p), interpolation=cv2.INTER_NEAREST if sc >= 1.8 else cv2.INTER_CUBIC)
            ox = bx + (pw - rw_p) // 2
            oy = by + 28 + ((ph - 32) - rh_p) // 2
            board[oy:oy+rh_p, ox:ox+rw_p] = resized
        else:
            # 3 crisp high-zoom sub-views: Quarry (left), Citadel Gate (top-right), Farm Aqueduct (bot-right)
            subs = [
                ("Quarry",  (0, 118, 345, 286),   (bx + 6, by + 30, 408, 200)),
                ("Farm",    (595, 272, 1025, 412), (bx + 6, by + 236, 408, 196)),
                ("Citadel", (390, 140, 1005, 315), (bx + 420, by + 30, 414, 198)),
                ("Watchtower & Harbor", (700, 305, 1210, 595), (bx + 420, by + 236, 414, 196)),
            ]
            for sname, (sx0, sy0, sx1, sy1), (dx0, dy0, dw, dh) in subs:
                sub = vis_clean[sy0:sy1, sx0:sx1]
                sch, scw = sub.shape[:2]
                ssc = min(2.0, dw / float(scw), dh / float(sch))
                srw, srh = int(round(scw * ssc)), int(round(sch * ssc))
                sres = cv2.resize(sub, (srw, srh), interpolation=cv2.INTER_CUBIC)
                sox = dx0 + (dw - srw) // 2
                soy = dy0 + (dh - srh) // 2
                board[soy:soy+srh, sox:sox+srw] = sres
                cv2.rectangle(board, (sox, soy), (sox + len(sname)*8 + 10, soy + 16), (12, 16, 24), -1)
                cv2.putText(board, sname, (sox + 4, soy + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (235, 245, 255), 1, cv2.LINE_AA)

    Image.fromarray(board).save(out_200)


# =============================================================================
# SHADOW SCHEDULE & RATIO POST-PROCESSING
# =============================================================================
def build_sun_schedule():
    """6 continuous solar-arc timestamps (06:15 East -> 18:15 West) in Blender world coords."""
    specs = [
        # (tag, time_str, azimuth_deg (0=+X West, 90=+Y North/Back, 180=-X East, 270=-Y South/Front), elev_deg)
        ("am_r", "06:15", 166.0, 19.0),  # low warm East sun from left-back -> long soft shadows cast right/down-right
        ("am_g", "08:30", 198.0, 36.0),  # mid-morning East sun -> medium shadows right
        ("am_b", "11:00", 238.0, 58.0),  # high late-morning sun -> short shadows
        ("pm_r", "13:30", 302.0, 58.0),  # high early-afternoon sun -> short shadows shifting left
        ("pm_g", "16:00", 342.0, 36.0),  # mid-afternoon West sun -> medium shadows left
        ("pm_b", "18:15",  14.0, 19.0),  # low golden dusk West sun from right-back -> long dramatic shadows cast left
    ]
    out = []
    for tag, tstr, az_d, el_d in specs:
        az = math.radians(az_d)
        el = math.radians(el_d)
        ce = math.cos(el)
        sun_dir = [round(math.cos(az) * ce, 5), round(math.sin(az) * ce, 5), round(math.sin(el), 5)]
        out.append({"tag": tag, "time": tstr, "azimuthDeg": az_d, "elevationDeg": el_d, "sun_dir": sun_dir})
    return out


def smoothstep_np(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def process_shadow_channels(work_dir: Path, obj_id: np.ndarray, data: dict, sun_schedule: list):
    """
    Compute pure cast-shadow ratio (I_shadowed / max(I_unshadowed, eps)) + gentle sun-facing
    directional relief, bilateral denoise for silky 8.0-deg penumbra, enforce cinematic floor
    (~0.20, ~51/255) so oil painting is never muddied, and enforce ZERO SKY LEAKAGE (=== 255).
    """
    cut_masks = data["cut_masks"]
    # Sky gate: strictly 255 wherever l2_object_id == 0 OR mid_cutout_masks RGB == 0
    sky_mask_id = (obj_id == 0)
    sky_mask_cut = (cut_masks[..., 0] == 0) & (cut_masks[..., 1] == 0) & (cut_masks[..., 2] == 0)
    sky_union = sky_mask_id | sky_mask_cut

    channels = {}
    stats = {}
    shadow_floor = 0.20

    for entry in sun_schedule:
        tag = entry["tag"]
        shad_u16 = cv2.imread(str(work_dir / f"shad_{tag}.png"), cv2.IMREAD_UNCHANGED)
        unsh_u16 = cv2.imread(str(work_dir / f"unshad_{tag}.png"), cv2.IMREAD_UNCHANGED)
        if shad_u16 is None or unsh_u16 is None:
            raise RuntimeError(f"Missing shadow pass PNG for {tag}")
        I_s = shad_u16.astype(np.float32) / 65535.0
        I_u = unsh_u16.astype(np.float32) / 65535.0

        # Pure ray-traced cast shadow visibility where surface faces the sun (0=umbra, 1=lit)
        cast_vis = np.where(I_u > 0.035, np.clip(I_s / np.maximum(I_u, 1e-4), 0.0, 1.0), 0.0)
        # Smooth terminator blend from away-facing slopes (I_u ~ 0) to sun-facing surfaces (I_u > 0.16)
        w_face = smoothstep_np(0.025, 0.16, I_u)
        # Gentle directional sun-facing relief (lit surfaces stay ~0.88..1.00!)
        relief = 0.86 + 0.14 * smoothstep_np(0.05, 0.72, I_u)
        # Away-facing vertical facades/hillsides stay painter-friendly soft cool shade (~0.36) instead of pitch black
        away_shade = 0.34
        combined = w_face * (cast_vis * relief) + (1.0 - w_face) * away_shade

        # Edge-preserving bilateral filter to make 32-spp 8.0-deg penumbra buttery smooth
        sm = cv2.bilateralFilter(combined.astype(np.float32), d=5, sigmaColor=0.14, sigmaSpace=2.2)

        # Cinematic shadow floor (~0.20 -> 51/255 deepest umbra, 255/255 full sunlight)
        final_f = np.clip(shadow_floor + (1.0 - shadow_floor) * sm, 0.0, 1.0)
        ch_u8 = np.clip(np.round(final_f * 255.0), 0, 255).astype(np.uint8)

        # HARD ZERO SKY LEAKAGE GATE: every sky pixel === 255!
        ch_u8[sky_union] = 255
        channels[tag] = ch_u8

        non_sky = ~sky_union
        cast_mean = float(cast_vis[non_sky & (I_u > 0.05)].mean()) if (non_sky & (I_u > 0.05)).any() else 1.0
        stats[entry["time"]] = {
            "tag": tag,
            "azimuthDeg": entry["azimuthDeg"],
            "elevationDeg": entry["elevationDeg"],
            "castVisibilityMean": round(cast_mean, 4),
            "nonSkyMin": int(ch_u8[non_sky].min()),
            "nonSkyMean": round(float(ch_u8[non_sky].mean()), 2),
            "nonSkyP10": round(float(np.percentile(ch_u8[non_sky], 10)), 2),
            "nonSkyP90": round(float(np.percentile(ch_u8[non_sky], 90)), 2),
            "skyMin": int(ch_u8[sky_union].min()),
            "skyCutMin": int(ch_u8[sky_mask_cut].min()),
            "skyIdMin": int(ch_u8[sky_mask_id].min()),
        }

    am_rgb = np.stack([channels["am_r"], channels["am_g"], channels["am_b"]], axis=-1)
    pm_rgb = np.stack([channels["pm_r"], channels["pm_g"], channels["pm_b"]], axis=-1)

    non_sky = ~sky_union
    am_pm_mad = float(np.abs(channels["am_r"][non_sky].astype(np.float32) -
                             channels["pm_b"][non_sky].astype(np.float32)).mean())
    sky_leakage_max = int(max(
        255 - int(am_rgb[sky_union].min()),
        255 - int(pm_rgb[sky_union].min()),
    ))

    return am_rgb, pm_rgb, {
        "sunAngleDeg": 8.0,
        "samples": 32,
        "shadowFloor": shadow_floor,
        "skyMin": int(min(am_rgb[sky_union].min(), pm_rgb[sky_union].min())),
        "skyLeakageMax": sky_leakage_max,
        "am0615_vs_pm1815_meanAbsDiff": round(am_pm_mad, 2),
        "timestamps": stats,
    }


def build_water_mask_3d(obj_id: np.ndarray, data: dict) -> np.ndarray:
    """Build clean zero-hole L2 river mask (R) from 3D ID==2 + Valve flowmap (G, B)."""
    # R: clean ID==2 river mask with subtle 1px anti-aliasing, zero holes inside water
    r_bin = (obj_id == 2).astype(np.uint8)
    # Remove any tiny 1-2px isolated speckles
    num_l, lbl, stats, _ = cv2.connectedComponentsWithStats(r_bin)
    clean = np.zeros_like(r_bin)
    for lid in range(1, num_l):
        if stats[lid, cv2.CC_STAT_AREA] >= 35:
            clean[lbl == lid] = 1
    r_soft = cv2.GaussianBlur(clean.astype(np.float32) * 255.0, (3, 3), 0.65)
    r_u8 = np.clip(np.round(np.where(clean > 0, np.maximum(r_soft, 215.0), r_soft * 0.65)), 0, 255).astype(np.uint8)

    # G, B: Valve flowmap cleanly sampled from composed river flowmap
    gb = np.clip(np.round(data["water_comp"][..., 1:3]), 0, 255).astype(np.uint8)
    return np.concatenate([r_u8[..., None], gb], axis=-1)


def run_blender_job(script_path: Path, job: dict, job_path: Path):
    job_path.write_text(json.dumps(job, indent=2))
    cmd = [
        "blender", "--background", "--factory-startup",
        "--python", str(script_path),
        "--", "--blender-worker", str(job_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout[-2500:])
        print(res.stderr[-2500:], file=sys.stderr)
        raise RuntimeError(f"Blender worker failed with exit code {res.returncode}")
    for line in res.stdout.splitlines():
        if line.startswith("[Blender]"):
            print(line)


def main():
    parser = argparse.ArgumentParser(description="Fit L2 Concept-First Camera-Matched 3D Proxy")
    parser.add_argument("--align-only", action="store_true", help="Run alignment iterations & overlays only (skip 32spp shadow bake)")
    parser.add_argument("--max-iters", type=int, default=4, help="Maximum alignment refinement iterations")
    parser.add_argument("--samples", type=int, default=32, help="Cycles samples for shadow bake")
    parser.add_argument("--save-blend", type=str, default="/tmp/l2_proxy_work/l2_proxy.blend", help="Optional .blend output path in /tmp")
    args = parser.parse_args()

    t_start = time.time()
    script_path = Path(__file__).resolve()
    repo_root = script_path.parents[2]
    out_dir = repo_root / "exp_concept_proxy/assets/l2"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path("/tmp/l2_proxy_work")
    work_dir.mkdir(parents=True, exist_ok=True)

    print("[L2 Proxy] Loading read-only L2 assets & computing painting Sobel p88 edges...")
    data = compose_l2_inputs(repo_root)
    comp_rgb = data["comp_rgb"]
    gen_strong = compute_sobel_strong_edges(comp_rgb, pct=88.0)
    cheb_dist = chebyshev_dist_to_mask(gen_strong, max_r=28)

    cam = make_camera_params(lens_mm=42.0, horizon_y=data["manifest"]["horizonY"], cam_z=45.0)
    terrain_bin, river_bin, _ = build_terrain_and_river_binaries(data, cam, work_dir)
    fit_offsets = default_fit_offsets()

    job_path = work_dir / "job.json"
    id_render_path = work_dir / "object_id_0001.png"
    edges_path = work_dir / "wireframe_edges.json"

    iteration_history = []
    best_obj_id = None
    best_metrics = None
    best_offsets = None
    best_worst_med = 999.0

    for it in range(1, args.max_iters + 1):
        t_it = time.time()
        job = {
            "mode": "align",
            "camera": cam,
            "fit_offsets": fit_offsets,
            "terrain_bin": terrain_bin,
            "river_bin": river_bin,
            "work_dir": str(work_dir),
            "samples": 1,
            "sun_angle_deg": 8.0,
            "sun_schedule": [],
            "save_blend": "",
        }
        run_blender_job(script_path, job, job_path)
        obj_id = np.asarray(Image.open(id_render_path).convert("L"), dtype=np.uint8)
        metrics = evaluate_alignment(obj_id, cheb_dist)
        worst_med = max(v["medianPx"] for v in metrics.values())
        mean_med = float(np.mean([v["medianPx"] for v in metrics.values()]))
        mean_all = float(np.mean([v["meanPx"] for v in metrics.values()]))

        print(f"\n[Iter {it}] ({time.time()-t_it:.1f}s) worst_med={worst_med:.2f}px, avg_med={mean_med:.2f}px, avg_mean={mean_all:.2f}px")
        for k, v in metrics.items():
            print(f"  {k:28s}: med={v['medianPx']:5.2f}px  mean={v['meanPx']:5.2f}px  <=4px={v['within4PxPct']:5.1f}%  px={v['pixelCount']}")

        iteration_history.append({
            "iteration": it,
            "worstMedianPx": round(worst_med, 3),
            "avgMedianPx": round(mean_med, 3),
            "avgMeanPx": round(mean_all, 3),
            "landmarks": {k: v["medianPx"] for k, v in metrics.items()},
        })

        if (best_metrics is None or
                worst_med < best_worst_med or
                (worst_med == best_worst_med and mean_all < float(np.mean([v["meanPx"] for v in best_metrics.values()])))):
            best_worst_med = worst_med
            best_obj_id = obj_id.copy()
            best_metrics = metrics
            best_offsets = json.loads(json.dumps(fit_offsets))

        if it == args.max_iters:
            break

        # Automated per-landmark fine registration against painting Sobel strong edges (bounded +/-3px!)
        any_moved = False
        opt_targets = [
            ("wonder",  [8]),
            ("bridge",  [9]),
            ("foundry", [6]),
            ("citadel", [5]),
            ("farm",    [4]),
            ("quarry",  [3]),
            ("harbor",  [7]),
        ]
        for key, ids in opt_targets:
            m = np.isin(obj_id, ids)
            if key == "harbor":
                m = m.copy()
                m[460:685, 295:965] = False
            dx, dy, _ = estimate_best_shift(m, cheb_dist, max_shift=3)
            step_x = round(dx * 0.65, 2)
            step_y = round(dy * 0.65, 2)
            new_dx = max(-3.0, min(3.0, round(fit_offsets[key]["dx"] + step_x, 2)))
            new_dy = max(-3.0, min(3.0, round(fit_offsets[key]["dy"] + step_y, 2)))
            if abs(new_dx - fit_offsets[key]["dx"]) >= 0.35 or abs(new_dy - fit_offsets[key]["dy"]) >= 0.35:
                fit_offsets[key]["dx"] = new_dx
                fit_offsets[key]["dy"] = new_dy
                any_moved = True
                print(f"  -> refine {key:8s}: total=({new_dx:+.2f}, {new_dy:+.2f})")

        if not any_moved and worst_med <= 2.0:
            print(f"[Converged] All landmarks locked and worst_med={worst_med:.2f}px <= 2.0px!")
            break

    # Restore best offsets & re-render final align pass if last iter wasn't best
    fit_offsets = best_offsets
    final_mode = "align" if args.align_only else "full"
    sun_schedule = build_sun_schedule()
    final_job = {
        "mode": final_mode,
        "camera": cam,
        "fit_offsets": fit_offsets,
        "terrain_bin": terrain_bin,
        "river_bin": river_bin,
        "work_dir": str(work_dir),
        "samples": int(args.samples),
        "sun_angle_deg": 8.0,
        "sun_schedule": sun_schedule,
        "save_blend": args.save_blend,
    }
    print(f"\n[L2 Proxy] Running final Blender pass (mode={final_mode}, samples={args.samples})...")
    run_blender_job(script_path, final_job, job_path)

    obj_id = np.asarray(Image.open(id_render_path).convert("L"), dtype=np.uint8)
    # Verify strictly 0-AA integer IDs in [0..9]
    uniq_ids = [int(x) for x in np.unique(obj_id)]
    assert all(0 <= u <= 9 for u in uniq_ids), f"Invalid Object IDs found: {uniq_ids}"

    final_metrics = evaluate_alignment(obj_id, cheb_dist)
    print("\n[Final Alignment Metrics]")
    for k, v in final_metrics.items():
        print(f"  {k:28s}: med={v['medianPx']:5.2f}px  mean={v['meanPx']:5.2f}px  p75={v['p75Px']:5.2f}px  <=4px={v['within4PxPct']:5.1f}%")

    # Save 0-AA l2_object_id.png
    obj_id_path = out_dir / "l2_object_id.png"
    Image.fromarray(obj_id, mode="L").save(obj_id_path, compress_level=6)

    # Save wireframe + 0-AA contour overlays
    render_fit_overlays(
        comp_rgb, obj_id, edges_path, final_metrics,
        out_dir / "fit_overlay_l2.png",
        out_dir / "fit_overlay_l2_200pct.png",
    )

    # Build bonus 3D water mask
    water_3d = build_water_mask_3d(obj_id, data)
    save_webp_lossless(water_3d, out_dir / "l2_water_mask_3d.webp")

    shadow_stats = None
    if not args.align_only:
        am_rgb, pm_rgb, shadow_stats = process_shadow_channels(work_dir, obj_id, data, sun_schedule)
        save_webp_lossless(am_rgb, out_dir / "l2_shadows_am.webp")
        save_webp_lossless(pm_rgb, out_dir / "l2_shadows_pm.webp")

        print("\n[Shadow Bake Verification]")
        print(f"  skyMin={shadow_stats['skyMin']} (skyLeakageMax={shadow_stats['skyLeakageMax']})")
        print(f"  meanAbsDiff(06:15, 18:15) = {shadow_stats['am0615_vs_pm1815_meanAbsDiff']} / 255")
        for tstr, st in shadow_stats["timestamps"].items():
            print(f"  {tstr} ({st['tag']}): nonSky min={st['nonSkyMin']:3d} mean={st['nonSkyMean']:6.2f} p10={st['nonSkyP10']:5.1f} p90={st['nonSkyP90']:5.1f} skyMin={st['skyMin']}")

        # Hard Gates
        assert shadow_stats["skyLeakageMax"] == 0, f"Sky leakage detected: {shadow_stats['skyLeakageMax']}"
        assert shadow_stats["skyMin"] == 255, f"Sky min != 255: {shadow_stats['skyMin']}"
        assert shadow_stats["am0615_vs_pm1815_meanAbsDiff"] >= 18.0, (
            f"AM/PM shadow shift too weak: {shadow_stats['am0615_vs_pm1815_meanAbsDiff']}"
        )

    # Hard alignment gate check (warn during align-only, assert during full!)
    worst_final = max(v["medianPx"] for v in final_metrics.values())
    if not args.align_only:
        assert worst_final <= 4.0, f"Alignment gate failed: worst median = {worst_final:.2f}px > 4.0px"

    elapsed = round(time.time() - t_start, 2)
    meta = {
        "sceneId": "bronze_land_l2",
        "resolution": [IMG_W, IMG_H],
        "camera": cam,
        "depthCalibration": {
            "formula": "z_cam_m = 81.0 * exp(2.15 * depth_rg16)",
            "zPlaneMeters": 0.0,
        },
        "iterations": len(iteration_history),
        "elapsedSeconds": elapsed,
        "fitOffsets": fit_offsets,
        "iterationHistory": iteration_history,
        "uniqueObjectIds": uniq_ids,
        "landmarkAlignment": final_metrics,
        "shadowStats": shadow_stats,
        "idMap": {
            "0": {"zoneId": None,            "label": "Sky (Open Background)"},
            "1": {"zoneId": None,            "label": "Wild Valley Terrain"},
            "2": {"zoneId": None,            "label": "River Water Surface"},
            "3": {"zoneId": "quarry",        "label": "Copper-Tin Quarry"},
            "4": {"zoneId": "farm",          "label": "Terraced Farm & Aqueduct"},
            "5": {"zoneId": "center",        "label": "Acropolis Citadel"},
            "6": {"zoneId": "industry",      "label": "Bronze Foundry"},
            "7": {"zoneId": "river",         "label": "River Harbor & 3-Arch Bridge Body"},
            "8": {"zoneId": "wonder_bronze", "label": "Sun Temple Wonder"},
            "9": {"zoneId": "river",         "label": "3-Arch Bridge Parapet & Braziers"},
        },
        "files": {
            "objectId": "l2_object_id.png",
            "shadowsAm": "l2_shadows_am.webp",
            "shadowsPm": "l2_shadows_pm.webp",
            "waterMask3d": "l2_water_mask_3d.webp",
            "fitOverlay": "fit_overlay_l2.png",
            "fitOverlay200pct": "fit_overlay_l2_200pct.png",
        },
    }
    (out_dir / "l2_proxy_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"\n[L2 Proxy] Done in {elapsed:.1f}s! Outputs written to {out_dir}")


if __name__ == "__main__":
    main()
