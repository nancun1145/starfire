#!/usr/bin/env python3
"""
Starfire Experiment M6-L4 (Harbor Warehouse Interior & L3->L4 Spatial Continuity)
Step 1: Build local L4 Warehouse Interior Proxy strictly inside the shared M1/M4 3D world
coordinates (Z_water=0.000m, Z_quay=1.465m, Z_floor=1.500m, SUN_DIR=(0.55127,-0.52120,0.65150)),
positioned directly behind the right-bank stone quay / timber shelter strictly behind the
M1_Lookback visibility boundary (s_n <= -10.5m -> ZERO vertices in Cam_E0_Work, Cam_M1_Lookback,
or Cam_M4_Shelter!).

Architectural layout (calibrated for true shared-world continuity & real raytraced sunlight):
  - Local axes:
      +U_wh : outward through the open harbor doorway toward the sunlit stone quay, M4 timber
              shelter, turquoise harbor water & 3-arch stone bridge (ROT_DEG=+6 deg toward SE
              so SUN_DIR·U_wh = +0.243 -> real direct afternoon sun enters obliquely across the
              stone threshold & indoor floor while framing the M4 shelter + bridge + water!)
      +V_wh : toward the harbor river / wooden jetty (NW window wall framing jetty, river & sky!)
      +Z_wh : exact world +Z (up)
  - Objects (pass_index 41..46):
      41: L4_Wh_Floor_Threshold   (limestone indoor floor Z=1.500m + bevelled threshold + quay apron)
      42: L4_Wh_Masonry_Walls     (thick limestone walls, wide harbor doorway, wide NW harbor window, high SE sunlit clerestory)
      43: L4_Wh_Door_Frame_Post   (timber door jambs, lintel, open door leaf folded back, FOREGROUND timber post occluder)
      44: L4_Wh_Roof_Beams        (pitched heavy timber trusses, ridge purlins, rafters & roof deck)
      45: L4_Wh_Cargo_Bench       (receiving timber cargo bench, top Z=2.220m = +0.720m above floor)
      46: L4_Wh_Shelves_Props     (SE storage rack, stacked static crates, terracotta amphorae, wall-mounted bronze oil lamp)

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m6_l4/scripts/step1_build_l4_warehouse_proxy.py -- \
    --src-blend exp_harbor_m4/exchange/shelter_m4_v1/scene/scene_m4_shelter_proxy.blend \
    --out-dir exp_harbor_m6_l4 \
    --mode preview|full
"""

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bmesh
import bpy
import mathutils
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
SUN_DIR_LOCKED = mathutils.Vector((0.551270, -0.521200, 0.651500)).normalized()

# Locked M1/M4 shore frame anchored at shelter center (-3.5098, 107.9099) -> shore_ref (-8.7250, 108.1376)
ST_CTR = mathutils.Vector((-3.5098, 107.9099, 0.0))
D_W = mathutils.Vector((-0.829712, -0.558192, 0.0)).normalized()   # along shore SW toward jetty
N_W = mathutils.Vector((-0.558192,  0.829712, 0.0)).normalized()   # into river NW
UP_W = mathutils.Vector((0.0, 0.0, 1.0))

# Slight 2 deg clockwise quayfront turn from -D_W toward -N_W (SE):
# -> SUN_DIR · U_WH = +0.192 > 0 (real direct afternoon sun enters doorway obliquely!)
# -> Combined with high SE clerestory window (SUN_DIR · (-V_WH) = +0.734), real E0_KeySun rays
#    cast crisp golden diagonal sunbeams onto the threshold & interior floor while the open doorway
#    frames the sunlit quay, M4 shelter edge, turquoise water, and Stone Bridge Arch 3 + Pier 2!
ROT_DEG = 2.0
_th = math.radians(ROT_DEG)
U_WH = (math.cos(_th) * (-D_W) + math.sin(_th) * (-N_W)).normalized()
V_WH = UP_W.cross(U_WH).normalized()
R_WH = mathutils.Matrix((U_WH, V_WH, UP_W)).transposed()

Z_QUAY = 1.465
Z_FLOOR = 1.500

# Doorway threshold center: d_from_shelter = +5.90m (SW along quay), n_from_shelter = -11.45m (shore s_n = -14.55m!)
# Guarantees 0 / N vertices in ALL 3 locked cameras (Cam_E0_Work, Cam_M1_Lookback, Cam_M4_Shelter)!
DOOR_ORIGIN = ST_CTR + 5.90 * D_W + (-11.45) * N_W + mathutils.Vector((0.0, 0.0, Z_FLOOR))


def wh_to_world(u: float, v: float, z_rel: float) -> mathutils.Vector:
    return DOOR_ORIGIN + u * U_WH + v * V_WH + z_rel * UP_W


def make_mat(name: str, color, rough: float = 0.86, emit=None, emit_strength: float = 0.0):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if emit is not None and emit_strength > 0.0:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = emit
        em.inputs["Strength"].default_value = emit_strength
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    else:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = rough
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.14
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def add_box_local(bm, u0, u1, v0, v1, z0, z1, bevel=0.0):
    cu = 0.5 * (u0 + u1)
    cv = 0.5 * (v0 + v1)
    cz = 0.5 * (z0 + z1)
    su = abs(u1 - u0)
    sv = abs(v1 - v0)
    sz = abs(z1 - z0)
    if su < 1e-5 or sv < 1e-5 or sz < 1e-5:
        return
    center_w = wh_to_world(cu, cv, cz)
    T = mathutils.Matrix.Translation(center_w)
    S = mathutils.Matrix.Diagonal((su, sv, sz, 1.0))
    M = T @ R_WH.to_4x4() @ S
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    if bevel > 0.0:
        verts = ret["verts"]
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)


def add_beam_world(bm, p0: mathutils.Vector, p1: mathutils.Vector, w: float, h: float):
    axis = p1 - p0
    length = axis.length
    if length < 1e-5:
        return
    x_dir = axis.normalized()
    ref = UP_W if abs(x_dir.dot(UP_W)) < 0.95 else U_WH
    y_dir = ref.cross(x_dir).normalized()
    z_dir = x_dir.cross(y_dir).normalized()
    R = mathutils.Matrix((x_dir, y_dir, z_dir)).transposed().to_4x4()
    mid = 0.5 * (p0 + p1)
    M = mathutils.Matrix.Translation(mid) @ R @ mathutils.Matrix.Diagonal((length, w, h, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=M)


def add_lathe_local(bm, u_c: float, v_c: float, profile_rz, segs: int = 16):
    rings = []
    for r, z_rel in profile_rz:
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            p = wh_to_world(u_c + r * math.cos(ang), v_c + r * math.sin(ang), z_rel)
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def create_obj(name: str, bm, col, pass_index: int, mat):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.pass_index = pass_index
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def build_l4_warehouse(scene):
    """Builds the local L4 Harbor Warehouse Interior proxy strictly in shared world coordinates."""
    if "L4_Warehouse_Interior" in bpy.data.collections:
        old_col = bpy.data.collections["L4_Warehouse_Interior"]
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)

    col = bpy.data.collections.new("L4_Warehouse_Interior")
    scene.collection.children.link(col)

    # Rich Mediterranean limestone & dark aged timber palette calibrated to Style E
    mat_floor = make_mat("L4_Mat_StoneFloor", (0.50, 0.44, 0.36, 1.0), 0.90)
    mat_wall = make_mat("L4_Mat_LimestoneWall", (0.64, 0.57, 0.46, 1.0), 0.92)
    mat_timber = make_mat("L4_Mat_AgedTimber", (0.27, 0.18, 0.11, 1.0), 0.85)
    mat_roof = make_mat("L4_Mat_RoofWood", (0.21, 0.14, 0.09, 1.0), 0.90)
    mat_bench = make_mat("L4_Mat_CargoBench", (0.40, 0.27, 0.16, 1.0), 0.82)
    mat_props = make_mat("L4_Mat_PropsWoodClay", (0.48, 0.31, 0.18, 1.0), 0.80)
    mat_lamp_glow = make_mat("L4_Mat_OilLampFlame", (1.0, 0.65, 0.20, 1.0), 0.1,
                             emit=(1.0, 0.64, 0.18, 1.0), emit_strength=16.0)

    # Compact, well-proportioned harbor warehouse bay:
    U_BACK = -6.00
    U_FRONT_IN = -0.44
    U_FRONT_OUT = 0.00
    V_SE = -2.90
    V_NW = +2.35
    H_WALL = 3.45
    H_RIDGE = 4.25
    WALL_T = 0.42

    # Wide Open Harbor Doorway on Front wall (U in [-0.44, 0.00]):
    # V in [-0.55, +1.65] (2.20 m clear width, 2.58 m tall -> generous sightline out to M4 shelter, river & bridge!)
    DOOR_V0, DOOR_V1, DOOR_H = -0.55, +1.65, 2.58

    # Wide NW Harbor Window on V=+2.35 wall (facing wooden jetty, M4 shelter & turquoise river!):
    WIN_NW_U0, WIN_NW_U1, WIN_NW_Z0, WIN_NW_Z1 = -3.55, -1.15, 0.98, 2.50

    # High SE Sunlit Clerestory Window on V=-2.90 wall (facing directly toward SUN_DIR! Casts crisp diagonal golden sunbeam across interior doorway floor!)
    WIN_SE_U0, WIN_SE_U1, WIN_SE_Z0, WIN_SE_Z1 = -3.30, -0.65, 1.48, 2.78

    # 1. L4_Wh_Floor_Threshold (pass_index=41) — ZERO coplanar Z-fighting!
    bm_fl = bmesh.new()
    # Main indoor limestone paving slab stopping cleanly at threshold inner edge (top strictly at Z_rel = 0.000 -> Z = 1.500 m!)
    add_box_local(bm_fl, U_BACK - WALL_T, U_FRONT_IN - 0.06, V_SE - WALL_T, V_NW + WALL_T, -0.35, 0.000)
    # Side floor strips under left & right masonry piers (non-overlapping with doorway threshold sill!)
    add_box_local(bm_fl, U_FRONT_IN - 0.06, U_FRONT_OUT + 0.08, V_SE - WALL_T, DOOR_V0 - 0.10, -0.35, 0.000)
    add_box_local(bm_fl, U_FRONT_IN - 0.06, U_FRONT_OUT + 0.08, DOOR_V1 + 0.10, V_NW + WALL_T, -0.35, 0.000)
    # Single dressed bevelled limestone threshold sill directly across the doorway (proud 0.005 m -> zero overlap!)
    add_box_local(bm_fl, U_FRONT_IN - 0.06, U_FRONT_OUT + 0.14, DOOR_V0 - 0.10, DOOR_V1 + 0.10, -0.35, +0.005, bevel=0.012)
    # Outdoor dressed limestone apron step gently transitioning to quay Z=1.465m (non-overlapping in U!)
    add_box_local(bm_fl, U_FRONT_OUT + 0.14, U_FRONT_OUT + 1.95, DOOR_V0 - 0.85, DOOR_V1 + 0.85, -0.35, -0.020)
    # Interior stone wall baseboard plinth
    add_box_local(bm_fl, U_BACK, U_FRONT_IN, V_NW - 0.09, V_NW, 0.0, 0.15)
    add_box_local(bm_fl, U_BACK, U_FRONT_IN, V_SE, V_SE + 0.09, 0.0, 0.15)
    obj_floor = create_obj("L4_Wh_Floor_Threshold", bm_fl, col, 41, mat_floor)

    # 2. L4_Wh_Masonry_Walls (pass_index=42)
    bm_w = bmesh.new()
    # Front wall piers & lintel masonry
    add_box_local(bm_w, U_FRONT_IN, U_FRONT_OUT, V_SE - WALL_T, DOOR_V0, 0.0, H_WALL)
    add_box_local(bm_w, U_FRONT_IN, U_FRONT_OUT, DOOR_V1, V_NW + WALL_T, 0.0, H_WALL)
    add_box_local(bm_w, U_FRONT_IN, U_FRONT_OUT, DOOR_V0, DOOR_V1, DOOR_H, H_WALL)
    # Front gable triangle
    vc = 0.5 * (V_SE + V_NW)
    for step in range(6):
        frac = step / 6.0
        z_lo = H_WALL + frac * (H_RIDGE - H_WALL)
        z_hi = H_WALL + (step + 1) / 6.0 * (H_RIDGE - H_WALL)
        half_w = 0.5 * (V_NW - V_SE + 2 * WALL_T) * (1.0 - frac)
        add_box_local(bm_w, U_FRONT_IN, U_FRONT_OUT, vc - half_w, vc + half_w, z_lo, z_hi)

    # NW Harbor Wall with wide window opening
    add_box_local(bm_w, U_BACK - WALL_T, WIN_NW_U0, V_NW, V_NW + WALL_T, 0.0, H_WALL)
    add_box_local(bm_w, WIN_NW_U1, U_FRONT_IN, V_NW, V_NW + WALL_T, 0.0, H_WALL)
    add_box_local(bm_w, WIN_NW_U0, WIN_NW_U1, V_NW, V_NW + WALL_T, 0.0, WIN_NW_Z0)
    add_box_local(bm_w, WIN_NW_U0, WIN_NW_U1, V_NW, V_NW + WALL_T, WIN_NW_Z1, H_WALL)
    add_box_local(bm_w, WIN_NW_U0 - 0.08, WIN_NW_U1 + 0.08, V_NW - 0.07, V_NW + WALL_T + 0.05, WIN_NW_Z0 - 0.09, WIN_NW_Z0 + 0.02, bevel=0.015)

    # SE Inland Wall with high sunlit clerestory window (lets real SUN_DIR stream onto floor & cargo bench!)
    add_box_local(bm_w, U_BACK - WALL_T, WIN_SE_U0, V_SE - WALL_T, V_SE, 0.0, H_WALL)
    add_box_local(bm_w, WIN_SE_U1, U_FRONT_IN, V_SE - WALL_T, V_SE, 0.0, H_WALL)
    add_box_local(bm_w, WIN_SE_U0, WIN_SE_U1, V_SE - WALL_T, V_SE, 0.0, WIN_SE_Z0)
    add_box_local(bm_w, WIN_SE_U0, WIN_SE_U1, V_SE - WALL_T, V_SE, WIN_SE_Z1, H_WALL)

    # Back Wall behind camera (encloses interior so Cycles indirect bounce is physically accurate!)
    add_box_local(bm_w, U_BACK - WALL_T, U_BACK, V_SE - WALL_T, V_NW + WALL_T, 0.0, H_RIDGE + 0.15)
    # Interior stone pilasters
    for upil in [-4.40, -0.95]:
        add_box_local(bm_w, upil - 0.16, upil + 0.16, V_NW - 0.14, V_NW, 0.0, H_WALL)
        add_box_local(bm_w, upil - 0.16, upil + 0.16, V_SE, V_SE + 0.14, 0.0, H_WALL)
    obj_walls = create_obj("L4_Wh_Masonry_Walls", bm_w, col, 42, mat_wall)

    # 3. L4_Wh_Door_Frame_Post (pass_index=43)
    bm_df = bmesh.new()
    # Heavy timber doorway jambs & lintel beam
    add_box_local(bm_df, U_FRONT_IN - 0.04, U_FRONT_OUT + 0.04, DOOR_V0 - 0.02, DOOR_V0 + 0.13, 0.0, DOOR_H, bevel=0.012)
    add_box_local(bm_df, U_FRONT_IN - 0.04, U_FRONT_OUT + 0.04, DOOR_V1 - 0.13, DOOR_V1 + 0.02, 0.0, DOOR_H, bevel=0.012)
    add_box_local(bm_df, U_FRONT_IN - 0.06, U_FRONT_OUT + 0.06, DOOR_V0 - 0.30, DOOR_V1 + 0.30, DOOR_H - 0.16, DOOR_H + 0.05, bevel=0.015)

    # Heavy studded timber door leaf swung WIDE OPEN against the right/SE inner pier (U_FRONT_IN - 0.08, V in [-1.55, -0.58])
    # Leaves 100% of the harbor doorway vista unobstructed while showing authentic iron-banded timber craftsmanship!
    add_box_local(bm_df, U_FRONT_IN - 0.15, U_FRONT_IN - 0.06, DOOR_V0 - 0.96, DOOR_V0 - 0.02, 0.02, DOOR_H - 0.18, bevel=0.01)
    for zb in [0.42, 1.20, 1.98]:
        add_box_local(bm_df, U_FRONT_IN - 0.19, U_FRONT_IN - 0.14, DOOR_V0 - 0.94, DOOR_V0 - 0.04, zb - 0.06, zb + 0.06)

    # NW Harbor Window timber frame & central mullion
    add_box_local(bm_df, WIN_NW_U0 - 0.03, WIN_NW_U0 + 0.10, V_NW - 0.03, V_NW + WALL_T + 0.03, WIN_NW_Z0, WIN_NW_Z1, bevel=0.01)
    add_box_local(bm_df, WIN_NW_U1 - 0.10, WIN_NW_U1 + 0.03, V_NW - 0.03, V_NW + WALL_T + 0.03, WIN_NW_Z0, WIN_NW_Z1, bevel=0.01)
    add_box_local(bm_df, WIN_NW_U0 - 0.18, WIN_NW_U1 + 0.18, V_NW - 0.04, V_NW + WALL_T + 0.04, WIN_NW_Z1 - 0.10, WIN_NW_Z1 + 0.04, bevel=0.01)
    wm_u = 0.5 * (WIN_NW_U0 + WIN_NW_U1)
    add_box_local(bm_df, wm_u - 0.045, wm_u + 0.045, V_NW + 0.08, V_NW + 0.22, WIN_NW_Z0, WIN_NW_Z1)

    # FOREGROUND INTERIOR STRUCTURAL TIMBER POST (primary RG16+ID occlusion target!)
    # Placed cleanly at U=-2.15, V=-0.92 (framing the RIGHT edge of the open doorway in Cam_L4_Warehouse,
    # NOT bisecting the middle of the doorway! When porter enters from outside U=+1.0..0.0 -> U=-1.8,
    # their trailing arm/back & crate edge cleanly pass behind this foreground post & right door jamb!).
    FG_POST_U, FG_POST_V = -2.15, -0.98
    add_box_local(bm_df, FG_POST_U - 0.11, FG_POST_U + 0.11, FG_POST_V - 0.11, FG_POST_V + 0.11, 0.0, H_WALL + 0.05, bevel=0.012)
    add_box_local(bm_df, FG_POST_U - 0.16, FG_POST_U + 0.16, FG_POST_V - 0.16, FG_POST_V + 0.16, 0.0, 0.22, bevel=0.015)
    add_beam_world(bm_df, wh_to_world(FG_POST_U, FG_POST_V, H_WALL - 0.65), wh_to_world(FG_POST_U, FG_POST_V + 0.65, H_WALL - 0.04), 0.10, 0.11)
    add_beam_world(bm_df, wh_to_world(FG_POST_U, FG_POST_V, H_WALL - 0.65), wh_to_world(FG_POST_U + 0.62, FG_POST_V, H_WALL - 0.04), 0.10, 0.11)
    add_beam_world(bm_df, wh_to_world(FG_POST_U, FG_POST_V, H_WALL - 0.65), wh_to_world(FG_POST_U - 0.62, FG_POST_V, H_WALL - 0.04), 0.10, 0.11)

    # Companion NW timber post tucked beside the NW window pier (U=-3.65, V=+2.15 -> doesn't block window!)
    add_box_local(bm_df, -3.65 - 0.10, -3.65 + 0.10, V_NW - 0.26, V_NW - 0.06, 0.0, H_WALL + 0.05, bevel=0.012)
    add_beam_world(bm_df, wh_to_world(-3.65, V_NW - 0.16, H_WALL - 0.60), wh_to_world(-3.65, V_NW - 0.80, H_WALL - 0.04), 0.09, 0.10)
    obj_doorframe = create_obj("L4_Wh_Door_Frame_Post", bm_df, col, 43, mat_timber)

    # 4. L4_Wh_Roof_Beams (pass_index=44)
    bm_rf = bmesh.new()
    for u_truss in [-5.00, -3.65, -2.15, -0.62]:
        add_box_local(bm_rf, u_truss - 0.11, u_truss + 0.11, V_SE - 0.10, V_NW + 0.10, H_WALL - 0.18, H_WALL + 0.04, bevel=0.01)
        add_box_local(bm_rf, u_truss - 0.08, u_truss + 0.08, vc - 0.08, vc + 0.08, H_WALL, H_RIDGE - 0.05)
        add_beam_world(bm_rf, wh_to_world(u_truss, V_SE - 0.25, H_WALL - 0.05), wh_to_world(u_truss, vc, H_RIDGE), 0.12, 0.14)
        add_beam_world(bm_rf, wh_to_world(u_truss, V_NW + 0.25, H_WALL - 0.05), wh_to_world(u_truss, vc, H_RIDGE), 0.12, 0.14)
    add_box_local(bm_rf, U_BACK - WALL_T, U_FRONT_OUT + 0.25, vc - 0.10, vc + 0.10, H_RIDGE - 0.14, H_RIDGE + 0.06)
    for v_p, z_p in [(V_SE + 1.25, 3.84), (V_NW - 1.25, 3.84), (FG_POST_V, H_WALL - 0.08)]:
        add_box_local(bm_rf, U_BACK - 0.1, U_FRONT_IN + 0.1, v_p - 0.09, v_p + 0.09, z_p - 0.10, z_p + 0.08)
    n_roof_slats = 10
    for side in (-1, 1):
        for k in range(n_roof_slats):
            f0 = k / n_roof_slats
            f1 = (k + 1) / n_roof_slats
            v_eave = V_NW + 0.50 if side > 0 else V_SE - 0.50
            va = vc + f0 * (v_eave - vc)
            vb = vc + f1 * (v_eave - vc)
            za = H_RIDGE + 0.08 + f0 * ((H_WALL - 0.08) - H_RIDGE)
            zb = H_RIDGE + 0.08 + f1 * ((H_WALL - 0.08) - H_RIDGE)
            add_beam_world(bm_rf, wh_to_world(U_BACK - 0.45, 0.5 * (va + vb), 0.5 * (za + zb)),
                           wh_to_world(U_FRONT_OUT + 0.35, 0.5 * (va + vb), 0.5 * (za + zb)), abs(vb - va) + 0.06, 0.10)
    obj_roof = create_obj("L4_Wh_Roof_Beams", bm_rf, col, 44, mat_roof)

    # 5. L4_Wh_Cargo_Bench (pass_index=45) — Under NW window light, clean landing target for porter's crate!
    BENCH_U0, BENCH_U1 = -3.35, -1.95
    BENCH_V0, BENCH_V1 = +1.18, +1.96
    BENCH_TOP_Z = 0.720
    bm_bn = bmesh.new()
    add_box_local(bm_bn, BENCH_U0, BENCH_U1, BENCH_V0, BENCH_V1, BENCH_TOP_Z - 0.070, BENCH_TOP_Z, bevel=0.010)
    add_box_local(bm_bn, BENCH_U0 + 0.08, BENCH_U1 - 0.08, BENCH_V0 + 0.05, BENCH_V0 + 0.11, BENCH_TOP_Z - 0.19, BENCH_TOP_Z - 0.07)
    add_box_local(bm_bn, BENCH_U0 + 0.08, BENCH_U1 - 0.08, BENCH_V1 - 0.11, BENCH_V1 - 0.05, BENCH_TOP_Z - 0.19, BENCH_TOP_Z - 0.07)
    for lu in [BENCH_U0 + 0.12, BENCH_U1 - 0.12]:
        for lv in [BENCH_V0 + 0.10, BENCH_V1 - 0.10]:
            add_box_local(bm_bn, lu - 0.055, lu + 0.055, lv - 0.055, lv + 0.055, 0.0, BENCH_TOP_Z - 0.065)
    add_box_local(bm_bn, BENCH_U0 + 0.12, BENCH_U1 - 0.12, BENCH_V0 + 0.12, BENCH_V1 - 0.12, 0.18, 0.23)
    obj_bench = create_obj("L4_Wh_Cargo_Bench", bm_bn, col, 45, mat_bench)

    # 6. L4_Wh_Shelves_Props (pass_index=46) — SE wall storage rack, stacked static crates, amphorae & bronze wall oil-lamp!
    bm_pr = bmesh.new()
    for ru in [-3.75, -2.35, -0.95]:
        for rv in [-2.82, -2.22]:
            add_box_local(bm_pr, ru - 0.045, ru + 0.045, rv - 0.045, rv + 0.045, 0.0, 2.08)
    for rz in [0.15, 0.92, 1.68]:
        add_box_local(bm_pr, -3.82, -0.88, -2.86, -2.18, rz - 0.035, rz + 0.020)
    add_box_local(bm_pr, -1.75, -1.15, -2.76, -2.26, 0.17, 0.56, bevel=0.01)
    add_box_local(bm_pr, -3.50, -2.85, -2.76, -2.26, 0.17, 0.58, bevel=0.01)
    add_box_local(bm_pr, -3.44, -2.92, -2.74, -2.28, 0.58, 0.90, bevel=0.01)
    add_box_local(bm_pr, -2.12, -1.52, -2.76, -2.26, 0.94, 1.35, bevel=0.01)
    add_box_local(bm_pr, -3.38, -2.74, -2.76, -2.26, 0.94, 1.36, bevel=0.01)
    # Terracotta amphorae near SE wall & NW pier
    amp_prof = [(0.10, 0.0), (0.16, 0.12), (0.21, 0.30), (0.22, 0.46), (0.18, 0.58), (0.10, 0.68), (0.115, 0.76)]
    add_lathe_local(bm_pr, -0.82, +1.98, amp_prof, segs=16)
    add_lathe_local(bm_pr, -0.78, -1.78, amp_prof, segs=16)
    add_lathe_local(bm_pr, -1.25, -1.94, [(r * 0.84, z * 0.84) for r, z in amp_prof], segs=14)
    # Wall-mounted bronze oil-lamp sconce on the shaded RIGHT interior pier beside the open timber door!
    # Sits strictly against dark interior masonry (NEVER overlapping outdoor doorway sky!), casting warm amber bounce!
    LAMP_U, LAMP_V, LAMP_Z = -0.62, -1.75, 1.88
    add_beam_world(bm_pr, wh_to_world(U_FRONT_IN, LAMP_V, LAMP_Z - 0.05),
                   wh_to_world(LAMP_U - 0.04, LAMP_V, LAMP_Z - 0.05), 0.035, 0.035)
    add_lathe_local(bm_pr, LAMP_U, LAMP_V, [(0.04, LAMP_Z - 0.05), (0.095, LAMP_Z), (0.075, LAMP_Z + 0.06), (0.03, LAMP_Z + 0.08)], segs=12)
    obj_props = create_obj("L4_Wh_Shelves_Props", bm_pr, col, 46, mat_props)

    bm_flm = bmesh.new()
    add_lathe_local(bm_flm, LAMP_U, LAMP_V, [(0.005, LAMP_Z + 0.075), (0.025, LAMP_Z + 0.115), (0.004, LAMP_Z + 0.16)], segs=10)
    obj_flame = create_obj("L4_Wh_OilLamp_Flame", bm_flm, col, 46, mat_lamp_glow)

    # Localized warm amber oil-lamp pool (42 W -> localized golden wall glow without washing out cool interior shadow!)
    lamp_data = bpy.data.lights.new("L4_OilLamp_Point", type="POINT")
    lamp_data.energy = 42.0
    lamp_data.color = (1.0, 0.56, 0.18)
    lamp_data.shadow_soft_size = 0.14
    lamp_obj = bpy.data.objects.new("L4_OilLamp_Point", lamp_data)
    lamp_obj.location = wh_to_world(LAMP_U - 0.08, LAMP_V + 0.06, LAMP_Z + 0.12)
    col.objects.link(lamp_obj)

    objs = [obj_floor, obj_walls, obj_doorframe, obj_roof, obj_bench, obj_props, obj_flame]
    stats = {
        "total_added_verts": sum(len(o.data.vertices) for o in objs),
        "total_added_faces": sum(len(o.data.polygons) for o in objs),
        "objects": {o.name: {"pass_index": o.pass_index, "verts": len(o.data.vertices), "faces": len(o.data.polygons)} for o in objs},
        "door_origin_world": [round(x, 5) for x in DOOR_ORIGIN],
        "u_wh_world": [round(x, 6) for x in U_WH],
        "v_wh_world": [round(x, 6) for x in V_WH],
        "sun_dot_u_wh": round(float(SUN_DIR_LOCKED.dot(U_WH)), 5),
        "sun_dot_neg_v_wh": round(float(SUN_DIR_LOCKED.dot(-V_WH)), 5),
        "door_local_v0_v1_h": [DOOR_V0, DOOR_V1, DOOR_H],
        "fg_post_local_uv": [FG_POST_U, FG_POST_V],
        "fg_post_world": [round(x, 4) for x in wh_to_world(FG_POST_U, FG_POST_V, 0.0)],
        "bench_local_uv_ztop": [BENCH_U0, BENCH_U1, BENCH_V0, BENCH_V1, BENCH_TOP_Z],
        "bench_center_world_top": [round(x, 4) for x in wh_to_world(0.5 * (BENCH_U0 + BENCH_U1), 0.5 * (BENCH_V0 + BENCH_V1), BENCH_TOP_Z)],
        "oil_lamp_world": [round(x, 4) for x in lamp_obj.location],
    }
    return col, objs, stats


def make_l4_camera(scene, name="Cam_L4_Warehouse", u_cam=-5.25, v_cam=-1.82, z_cam=1.64,
                   u_tgt=-0.10, v_tgt=+1.18, z_tgt=1.48, lens_mm=24.0):
    """Oblique interior camera framing:
      - Left: NW Harbor Window (sunlit M4 timber shelter + wooden jetty + turquoise river!) & Cargo Bench below
      - Center: Wide Open Harbor Doorway with real golden sunbeam across threshold & Stone Bridge Arch 3 + Pier 2 + Harbor water outside!
      - Center-Right Foreground: Heavy Structural Timber Post (real RG16+ID depth occluder!)
      - Right: Shaded limestone interior wall with warm bronze oil-lamp glow, amphorae & wooden cargo rack!
    """
    if name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    cd = bpy.data.cameras.new(name)
    cd.lens = lens_mm
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.clip_start = 0.10
    cd.clip_end = 1000.0
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    p0 = wh_to_world(u_cam, v_cam, z_cam)
    p1 = wh_to_world(u_tgt, v_tgt, z_tgt)
    co.location = p0
    co.rotation_euler = (p1 - p0).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    return co


def audit_zero_conflict_with_locked_cams(scene, wh_objs):
    report = {}
    for cname in ["Cam_E0_Work", "Cam_M1_Lookback", "Cam_M4_Shelter"]:
        cam = bpy.data.objects.get(cname)
        if cam is None:
            continue
        in_frustum = 0
        total_v = 0
        for o in wh_objs:
            mw = o.matrix_world
            for v in o.data.vertices:
                total_v += 1
                ndc = world_to_camera_view(scene, cam, mw @ v.co)
                if 0.0 <= ndc.x <= 1.0 and 0.0 <= ndc.y <= 1.0 and ndc.z > 0.1:
                    in_frustum += 1
        report[cname] = {"verts_in_frustum": in_frustum, "total_verts": total_v}
    return report


def export_static_guides(scene, cam_obj, out_dir: Path, mode: str):
    raw_dir = out_dir / "layers/l4_static_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    sun = bpy.data.objects["E0_KeySun"]
    sun_vec = (sun.matrix_world.to_3x3() @ mathutils.Vector((0.0, 0.0, 1.0))).normalized()
    sun_drift_deg = math.degrees(math.acos(max(-1.0, min(1.0, float(sun_vec.dot(SUN_DIR_LOCKED))))))
    sun.data.energy = 3.8
    sun.data.color = (1.0, 0.89, 0.68)
    sun.data.angle = math.radians(2.0)

    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    wnt = scene.world.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.34, 0.56, 0.90, 1.0)
    bg.inputs["Strength"].default_value = 0.78
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Clean Style E exterior color codes for lit guide
    outdoor_palettes = {
        "M1_Water_Plane": (0.09, 0.36, 0.41, 1.0),
        "E0_Water_Plane": (0.09, 0.36, 0.41, 1.0),
        "M1_Shore_Quay": (0.72, 0.61, 0.45, 1.0),
        "M4_Quay_Coping_Edge": (0.74, 0.64, 0.48, 1.0),
        "M1_Bridge_Body_Arches": (0.76, 0.67, 0.52, 1.0),
        "L2_Bridge_Parapet_Braziers": (0.74, 0.65, 0.50, 1.0),
        "M4_Shelter_Posts": (0.38, 0.25, 0.15, 1.0),
        "M4_Shelter_Roof_Timber": (0.46, 0.33, 0.20, 1.0),
        "M4_Shelter_Amphorae": (0.64, 0.30, 0.16, 1.0),
        "E0_Jetty_Deck": (0.46, 0.31, 0.18, 1.0),
        "E0_Jetty_Fascia": (0.40, 0.26, 0.15, 1.0),
        "E0_Near_Piles": (0.35, 0.23, 0.14, 1.0),
        "E0_Far_Piles": (0.35, 0.23, 0.14, 1.0),
        "M1_LeftBank_AbutmentCliff": (0.60, 0.52, 0.39, 1.0),
        "M1_RightBank_Village": (0.68, 0.60, 0.48, 1.0),
        "M1_Inner_Peninsula_Harbor": (0.65, 0.57, 0.44, 1.0),
        "L2_Terrain_Wild": (0.50, 0.48, 0.34, 1.0),
    }
    for oname, col_rgba in outdoor_palettes.items():
        obj = bpy.data.objects.get(oname)
        if obj and obj.type == "MESH":
            m = make_mat(f"L4_Guide_{oname}", col_rgba, 0.88 if "Water" not in oname else 0.15)
            obj.data.materials.clear()
            obj.data.materials.append(m)

    # Hide moving actors for clean static plate & guides!
    for o in bpy.data.objects:
        if o.type == "MESH" and (
            o.name.startswith("E5_") or o.name in {"E0_Wooden_Crate", "E0_Hero_Ship", "E0_Ship_Bilge_Floor", "E0_Occluder_Props"}
        ):
            o.hide_viewport = True
            o.hide_render = True

    scene.camera = cam_obj
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = 202606
    scene.cycles.use_animated_seed = False
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    if mode == "preview":
        scene.render.resolution_x = 672
        scene.render.resolution_y = 378
        scene.render.resolution_percentage = 100
        scene.cycles.samples = 16
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 3
        scene.render.use_compositing = False
        scene.render.filepath = str(raw_dir / "l4_lit_preview.png")
        bpy.ops.render.render(write_still=True)
        return {"sun_drift_deg": round(sun_drift_deg, 6), "preview_path": str(raw_dir / "l4_lit_preview.png")}

    # FULL MODE (1344x756)
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.cycles.sample_clamp_indirect = 3.5

    # Pass 1: Full-lit Color & Sunbeam Guide (48 spp, 5 diffuse bounces)
    scene.cycles.samples = 48
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 2
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
    scene.render.use_compositing = False
    scene.render.filepath = str(raw_dir / "l4_lit_color_guide.png")
    t_lit0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    t_lit = time.perf_counter() - t_lit0

    # Pass 2: White Clay Model (24 spp, neutral clay override, oil lamp off)
    lamp_obj = bpy.data.objects.get("L4_OilLamp_Point")
    if lamp_obj:
        lamp_obj.hide_render = True
    clay_mat = make_mat("L4_NeutralClay", (0.78, 0.76, 0.72, 1.0), 0.90)
    scene.view_layers[0].material_override = clay_mat
    scene.cycles.samples = 24
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 3
    scene.render.filepath = str(raw_dir / "l4_white_model.png")
    t_clay0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    t_clay = time.perf_counter() - t_clay0
    scene.view_layers[0].material_override = None
    if lamp_obj:
        lamp_obj.hide_render = False

    # Pass 3: 1-spp 0-AA Exact Geometry Passes (Depth, Normal, IndexOB) — strictly NO denoising!
    scene.cycles.use_denoising = False
    scene.cycles.samples = 1
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_normal = True
    vl.use_pass_object_index = True
    scene.use_nodes = True
    scene.render.use_compositing = True
    tree = scene.node_tree
    tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")

    def add_exr_out(slot_name, socket_name):
        fo = tree.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(raw_dir)
        fo.format.file_format = "OPEN_EXR"
        fo.format.color_depth = "32"
        fo.file_slots[0].path = slot_name
        tree.links.new(rl.outputs[socket_name], fo.inputs[0])

    add_exr_out("_tmp_depth_", "Depth")
    add_exr_out("_tmp_normal_", "Normal")
    add_exr_out("_tmp_id_", "IndexOB")
    scene.render.filepath = str(raw_dir / "_tmp_dummy.png")
    t_geo0 = time.perf_counter()
    bpy.ops.render.render(write_still=False)
    t_geo = time.perf_counter() - t_geo0

    def load_exr_topdown(p: Path):
        im = bpy.data.images.load(str(p), check_existing=False)
        arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, :].copy()

    z_path = raw_dir / "_tmp_depth_0001.exr"
    n_path = raw_dir / "_tmp_normal_0001.exr"
    id_path = raw_dir / "_tmp_id_0001.exr"

    z_arr = load_exr_topdown(z_path)[:, :, 0]
    n_arr = load_exr_topdown(n_path)[:, :, :3]
    id_arr = np.rint(load_exr_topdown(id_path)[:, :, 0]).astype(np.int32)

    np.save(raw_dir / "depth_m.npy", z_arr)
    np.save(raw_dir / "normal_world.npy", n_arr)
    np.save(raw_dir / "id_i32.npy", id_arr)
    for p in [z_path, n_path, id_path, raw_dir / "_tmp_dummy.png"]:
        p.unlink(missing_ok=True)

    # Encode 0-AA RG16+ID static PNG (depthStepM=0.003m, B=IndexOB)
    valid_z = np.isfinite(z_arr) & (z_arr > 0.0) & (z_arr < 1e6)
    q = np.where(valid_z, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65534), 65535).astype(np.uint16)
    rg16 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    rg16[:, :, 0] = (q >> 8).astype(np.uint8)
    rg16[:, :, 1] = (q & 0xFF).astype(np.uint8)
    rg16[:, :, 2] = np.clip(id_arr, 0, 255).astype(np.uint8)
    np.save(raw_dir / "static_rg16_u8.npy", rg16)

    # Camera-space normal PNG
    R_cw = np.array(cam_obj.matrix_world.to_3x3(), dtype=np.float32)
    n_cam = np.einsum("ij,hwj->hwi", R_cw.T, n_arr)
    n_len = np.linalg.norm(n_cam, axis=2, keepdims=True)
    valid_n = valid_z & (n_len[:, :, 0] > 1e-4)
    n_cam = np.where(valid_n[:, :, None], n_cam / np.maximum(n_len, 1e-6), np.array([0.0, 0.0, 1.0], dtype=np.float32))
    n_u8 = np.clip(np.rint((n_cam * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    n_u8[~valid_n] = [128, 128, 255]
    np.save(raw_dir / "normal_cam_u8.npy", n_u8)

    # Pass 4: Direct Sun-Visibility Map (R0 from exact locked E0_KeySun alone!)
    if lamp_obj:
        lamp_obj.hide_render = True
    w_bg = scene.world.node_tree.nodes.get("Background")
    orig_ws = w_bg.inputs["Strength"].default_value if w_bg else 0.78
    if w_bg:
        w_bg.inputs["Strength"].default_value = 0.0
    sun.data.color = (1.0, 1.0, 1.0)
    sun.data.energy = math.pi / 0.651500
    sun.data.angle = math.radians(2.2)
    sv_mat = make_mat("L4_SunVisWhite", (1.0, 1.0, 1.0, 1.0), 1.0)
    scene.view_layers[0].material_override = sv_mat
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    scene.view_settings.view_transform = "Raw"
    scene.render.image_settings.color_mode = "BW"
    scene.render.filepath = str(raw_dir / "l4_static_sunvis.png")
    t_sv0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    t_sv = time.perf_counter() - t_sv0

    # Restore scene settings cleanly before saving blend
    scene.view_layers[0].material_override = None
    if w_bg:
        w_bg.inputs["Strength"].default_value = orig_ws
    if lamp_obj:
        lamp_obj.hide_render = False
    sun.data.energy = 6.2
    sun.data.color = (1.0, 0.89, 0.68)
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.color_mode = "RGB"

    uniq, cnts = np.unique(id_arr, return_counts=True)
    id_dist = {int(u): {"pixels": int(c), "pct": round(float(c) / (IMG_W * IMG_H) * 100.0, 3)} for u, c in zip(uniq, cnts)}
    return {
        "sun_drift_deg": round(sun_drift_deg, 6),
        "timings_sec": {
            "lit_color_guide_48spp": round(t_lit, 2),
            "white_model_24spp": round(t_clay, 2),
            "geometry_0aa_1spp": round(t_geo, 2),
            "static_sunvis_16spp": round(t_sv, 2),
        },
        "id_distribution": id_dist,
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-blend", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["preview", "full"], default="preview")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    out_dir = args.out_dir.resolve()
    (out_dir / "scene").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.src_blend.resolve()))
    scene = bpy.context.scene

    col, wh_objs, wh_stats = build_l4_warehouse(scene)
    cam_l4 = make_l4_camera(scene)
    conflict = audit_zero_conflict_with_locked_cams(scene, wh_objs)

    landmarks = {
        "Door_Threshold_Ctr": DOOR_ORIGIN,
        "FG_Timber_Post_Mid": wh_to_world(wh_stats["fg_post_local_uv"][0], wh_stats["fg_post_local_uv"][1], 1.50),
        "Cargo_Bench_Top": mathutils.Vector(wh_stats["bench_center_world_top"]),
        "M4_Shelter_Ctr": mathutils.Vector((-3.5098, 107.9099, 2.50)),
        "M4_Shelter_P_FL": mathutils.Vector((-5.1602, 107.9445, 2.50)),
        "M4_Shelter_P_FR": mathutils.Vector((-2.9200, 109.4516, 2.50)),
        "Bridge_Pier2_Base": mathutils.Vector((-1.47, 118.96, 4.00)),
        "Bridge_Arch2_Crown": mathutils.Vector((-9.51, 124.33, 10.72)),
        "Bridge_Arch3_Crown": mathutils.Vector((4.83, 114.87, 8.28)),
        "Jetty_Deck_Start": mathutils.Vector((-8.4459, 107.7227, 1.50)),
    }
    lm_proj = {}
    for k, pt in landmarks.items():
        ndc = world_to_camera_view(scene, cam_l4, pt)
        lm_proj[k] = {
            "world": [round(float(x), 4) for x in pt],
            "u_1344": round(float(ndc.x * IMG_W), 2),
            "v_756": round(float((1.0 - ndc.y) * IMG_H), 2),
            "depth_m": round(float(ndc.z), 3),
            "in_frame": bool(0.0 <= ndc.x <= 1.0 and 0.0 <= ndc.y <= 1.0 and ndc.z > 0.1),
        }

    cd = cam_l4.data
    sensor_w = float(cd.sensor_width)
    sensor_h = sensor_w * (IMG_H / IMG_W)
    lens_mm = float(cd.lens)
    fx = IMG_W * (lens_mm / sensor_w)
    cam_meta = {
        "schema": "starfire_camera_v1",
        "name": "Cam_L4_Warehouse",
        "resolution": [IMG_W, IMG_H],
        "fps": 24,
        "focal_length_mm": lens_mm,
        "sensor_width_mm": sensor_w,
        "sensor_height_mm": round(sensor_h, 4),
        "hfov_deg": round(math.degrees(2.0 * math.atan((sensor_w * 0.5) / lens_mm)), 3),
        "vfov_deg": round(math.degrees(2.0 * math.atan((sensor_h * 0.5) / lens_mm)), 3),
        "intrinsics_K": [[round(fx, 4), 0.0, IMG_W * 0.5], [0.0, round(fx, 4), IMG_H * 0.5], [0.0, 0.0, 1.0]],
        "location_world_m": [round(float(v), 5) for v in cam_l4.location],
        "local_floor_z_m": Z_FLOOR,
        "eye_height_above_floor_m": round(float(cam_l4.location.z - Z_FLOOR), 4),
        "rotation_euler_xyz_rad": [round(float(v), 6) for v in cam_l4.rotation_euler],
        "matrix_world": [[round(float(v), 7) for v in row] for row in cam_l4.matrix_world],
        "matrix_world_inv": [[round(float(v), 7) for v in row] for row in cam_l4.matrix_world.inverted()],
        "coordinate_convention": "Shared M1/M4 metric Z-up (water Z=0.000m, quay Z=1.465m, warehouse floor & jetty deck Z=1.500m, SUN_DIR=(0.55127,-0.52120,0.65150)).",
    }
    (out_dir / "data/camera_l4_warehouse.json").write_text(json.dumps(cam_meta, indent=2, ensure_ascii=False) + "\n")

    render_stats = export_static_guides(scene, cam_l4, out_dir, args.mode)

    blend_out = out_dir / "scene/scene_m6_l4_warehouse.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))

    meta = {
        "schema": "starfire.harbor.m6_l4.proxy_step1.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": args.mode,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "warehouse_proxy": wh_stats,
        "zero_conflict_with_locked_cameras": conflict,
        "landmarks_projection": lm_proj,
        "render_stats": render_stats,
    }
    (out_dir / "data/m6_step1_proxy_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "mode": args.mode,
        "elapsed_sec": meta["elapsed_sec"],
        "added_verts": wh_stats["total_added_verts"],
        "added_faces": wh_stats["total_added_faces"],
        "sun_dot_door_normal": wh_stats["sun_dot_u_wh"],
        "zero_conflict": conflict,
        "in_frame_landmarks": [k for k, v in lm_proj.items() if v["in_frame"]],
        "render_stats": render_stats,
    }, indent=2))


if __name__ == "__main__":
    main()
