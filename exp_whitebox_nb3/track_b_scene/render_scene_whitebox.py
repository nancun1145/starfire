"""Track B: Ultra-simple Blender 4.0 3D Whitebox Scene for Multi-Stage & L2->L3 PoC.
Clean, bold readable 3D volumes (~380 lines) demonstrating that simple architectural
whitebox blockouts + Style E refs -> Nano Banana 3 suffice for multi-stage evolution,
true-3D L2->L3 camera push-ins, and free 3D G-buffer depth/edge alignment.
"""
import math
import os
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector

OUT_DIR = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_b_scene"
os.makedirs(OUT_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. Clean scene & fast Cycles CPU whitebox settings
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 14
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.04
scene.cycles.max_bounces = 2
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 1
try:
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
except Exception:
    scene.cycles.use_denoising = False

scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'


def make_mat(name, hex_rgb, roughness=0.88):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    r, g, b = [int(hex_rgb[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    lin = tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in (r, g, b))
    bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Specular IOR Level"].default_value = 0.12
    return mat


MAT_TERRAIN = make_mat("ClayTerrain", "#D2D2D2", 0.92)
MAT_WATER = make_mat("ClayWater", "#8D99A4", 0.28)
MAT_TREE = make_mat("ClayTree", "#A8A8A8", 0.90)
MAT_STONE = make_mat("ClayStone", "#E6E3DC", 0.86)
MAT_ROOF = make_mat("ClayRoof", "#C6BFB4", 0.88)
MAT_WOOD = make_mat("ClayWood", "#B7AFA3", 0.88)
MAT_DOME = make_mat("ClayDome", "#F0ECE1", 0.60)


def make_collection(name):
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


COL_ENV = make_collection("Env")
COL_S1 = make_collection("Stage1_Camp")
COL_S2 = make_collection("Stage2_City")


def link_obj(obj, col, mat, pass_index=1):
    col.objects.link(obj)
    obj.data.materials.append(mat)
    obj.pass_index = pass_index
    return obj


def add_box(name, center, size, col, mat, pass_index, rot_z=0.0):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = (0.0, 0.0, rot_z)
    return link_obj(obj, col, mat, pass_index)


def add_pitched_house(name, center, size, col, mat_wall, mat_roof, pass_index, rot_z=0.0):
    w, d, h = size
    roof_h = min(w, d) * 0.42
    wall_h = h * 0.65
    add_box(name + "_w", (center[0], center[1], center[2] + wall_h * 0.5),
            (w, d, wall_h), col, mat_wall, pass_index, rot_z)
    mesh = bpy.data.meshes.new(name + "_r")
    bm = bmesh.new()
    ow, od = w * 0.56, d * 0.56
    vs = [bm.verts.new(p) for p in [
        (-ow, -od, 0), (ow, -od, 0), (ow, od, 0), (-ow, od, 0),
        (-ow, 0, roof_h), (ow, 0, roof_h),
    ]]
    for face in [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]:
        bm.faces.new([vs[k] for k in face])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name + "_r", mesh)
    obj.location = (center[0], center[1], center[2] + wall_h)
    obj.rotation_euler = (0.0, 0.0, rot_z)
    return link_obj(obj, col, mat_roof, pass_index)


def add_cylinder(name, center, radius, depth, segs, col, mat, pass_index, rot=(0, 0, 0), r2=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=radius, radius2=radius if r2 is None else r2, depth=depth)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot
    return link_obj(obj, col, mat, pass_index)


# ---------------------------------------------------------------------------
# 2. Shared Terrain: Sweeping Mediterranean River Canyon + Broad Mesa Plateau
# ---------------------------------------------------------------------------
RIVER_PTS = [
    (-58.0, -28.0, 7.6),
    (-38.0, -14.0, 7.2),
    (-24.0,  -1.5, 7.8),  # Wide foreground harbor basin
    (-12.0,  -1.5, 7.4),  # 3-arch stone bridge crossing
    ( -1.0,  10.0, 6.8),  # Sweeping right around plateau front
    ( 12.0,  23.5, 6.2),  # Right canyon curve
    ( 28.0,  31.0, 5.6),  # Back-right valley
    ( 60.0,  38.0, 5.2),
]


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def river_info(y):
    if y <= RIVER_PTS[0][0]:
        return RIVER_PTS[0][1], RIVER_PTS[0][2]
    for i in range(len(RIVER_PTS) - 1):
        y0, x0, w0 = RIVER_PTS[i]
        y1, x1, w1 = RIVER_PTS[i + 1]
        if y <= y1:
            t = smoothstep(y0, y1, y)
            return x0 + (x1 - x0) * t, w0 + (w1 - w0) * t
    return RIVER_PTS[-1][1], RIVER_PTS[-1][2]


def terrain_height(x, y):
    # Subtle natural valley floor undulation
    h = 2.0 + 0.55 * math.sin(x * 0.11 + 0.4) * math.cos(y * 0.10) + 0.35 * math.cos((x - y) * 0.07)

    # Broad Mediterranean flat-topped Acropolis mesa centered at (+5.5, +18.0)
    ang = math.atan2(y - 18.0, x - 5.5)
    wobble = 1.0 + 0.06 * math.sin(3 * ang + 0.5) + 0.04 * math.cos(5 * ang)
    dx_p = (x - 5.5) / (16.5 * wobble)
    dy_p = (y - 18.0) / (10.5 * wobble)
    r_top = math.sqrt(dx_p * dx_p + dy_p * dy_p)
    plateau_top = 10.6 * (1.0 - smoothstep(0.76, 1.06, r_top))

    # Stepped lower front-left cliff terrace bench
    dx_b = (x - 1.0) / 18.5
    dy_b = (y - 11.0) / 10.0
    r_bench = math.sqrt(dx_b * dx_b + dy_b * dy_b)
    plateau_bench = 6.2 * (1.0 - smoothstep(0.72, 1.05, r_bench))

    h = max(h, plateau_top, plateau_bench)

    # Left foreground terraced canyon ridge (frames left of L2 & behind harbor quay)
    if x < -8.0 and y < 28.0:
        left_rise = smoothstep(-10.5, -26.0, x) * (1.0 - 0.35 * smoothstep(8.0, 32.0, y))
        ridge_h = 9.2 * left_rise + 1.4 * math.sin(y * 0.15 + 0.7) * left_rise
        h = max(h, ridge_h)

    # Right foreground & mid canyon cliff slope (frames right of L2, stays clear of river bend)
    rx, rw = river_info(y)
    dist_right = x - (rx + rw)
    if dist_right > 0.0:
        r_rise = smoothstep(0.8, 16.0, dist_right)
        r_h = 10.4 * r_rise * (0.72 + 0.35 * smoothstep(-36.0, -4.0, y))
        r_h += 1.2 * math.sin(y * 0.14) * r_rise
        h = max(h, r_h)

    # Distant low layered mountain horizon (y = 54..135) — keeps top ~25% OPEN SKY!
    if y > 52.0:
        m_env = smoothstep(52.0, 96.0, y)
        m_ridge = 15.5 + 4.8 * math.sin(x * 0.055 + 0.9) + 2.8 * math.cos(x * 0.105 - 0.3)
        h = max(h, m_ridge * m_env)

    # Carve clean S-curve river channel down to z = -2.0
    dist_r = abs(x - rx)
    if dist_r < rw + 5.2:
        carve = 1.0 - smoothstep(rw - 1.6, rw + 5.0, dist_r)
        bank_target = -2.0 if dist_r < rw - 0.3 else 1.25
        h = h * (1.0 - carve) + bank_target * carve

    # Level harbor stone quay apron on left bank (x in [-13, -8.5], y in [-27, -14])
    if -14.5 < x < -8.0 and -28.0 < y < -13.5:
        qb = (1.0 - smoothstep(-9.0, -8.0, x)) * smoothstep(-14.5, -12.5, x)
        qb *= smoothstep(-28.0, -25.5, y) * (1.0 - smoothstep(-15.0, -13.5, y))
        h = h * (1.0 - qb) + 1.45 * qb

    return h


def build_terrain():
    mesh = bpy.data.meshes.new("Terrain")
    bm = bmesh.new()
    nx, ny = 200, 200
    x0, x1 = -72.0, 78.0
    y0, y1 = -58.0, 138.0
    verts = []
    for iy in range(ny):
        y = y0 + (y1 - y0) * iy / (ny - 1)
        row = []
        for ix in range(nx):
            x = x0 + (x1 - x0) * ix / (nx - 1)
            row.append(bm.verts.new((x, y, terrain_height(x, y))))
        verts.append(row)
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            bm.faces.new((verts[iy][ix], verts[iy][ix + 1],
                          verts[iy + 1][ix + 1], verts[iy + 1][ix]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new("Terrain", mesh)
    link_obj(obj, COL_ENV, MAT_TERRAIN, pass_index=1)

    # Calm river water plane at Z = 0.0
    wmesh = bpy.data.meshes.new("RiverWater")
    wbm = bmesh.new()
    bmesh.ops.create_grid(wbm, x_segments=4, y_segments=4, size=90.0)
    wbm.to_mesh(wmesh)
    wbm.free()
    wobj = bpy.data.objects.new("RiverWater", wmesh)
    wobj.location = (5.0, 8.0, 0.0)
    link_obj(wobj, COL_ENV, MAT_WATER, pass_index=2)


def build_trees():
    rng = random.Random(42)
    spots = [
        # Left foreground ridge & mid-left cliffs
        (-19.5, -31.0, 1.5), (-23.0, -24.0, 1.7), (-17.5, -18.5, 1.2),
        (-21.0, -11.0, 1.5), (-25.0, -4.0, 1.7), (-16.5, -3.5, 1.2),
        # Right foreground & mid canyon slopes
        (11.5, -28.0, 1.5), (17.0, -24.0, 1.8), (13.5, -16.5, 1.3),
        (19.5, -10.0, 1.6), (23.5, -2.5, 1.5), (15.5, -33.0, 1.8),
        # Lower slopes around plateau
        (-11.5, 6.0, 1.2), (-14.0, 13.5, 1.3), (17.5, 7.5, 1.2),
        (20.5, 14.5, 1.3), (-6.5, 3.5, 1.0), (9.5, 3.5, 1.1),
    ]
    for i, (tx, ty, sc) in enumerate(spots):
        tz = terrain_height(tx, ty)
        if tz < 0.7:
            continue
        mesh = bpy.data.meshes.new(f"Tree_{i}")
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=sc)
        bmesh.ops.scale(bm, vec=(1.2, 1.05, 0.68), verts=bm.verts)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(f"Tree_{i}", mesh)
        obj.location = (tx, ty, tz + sc * 0.52)
        obj.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        link_obj(obj, COL_ENV, MAT_TREE, pass_index=3)


# ---------------------------------------------------------------------------
# 3. Stage 1: Wooden Palisade Camp + Simple Footbridge + 2 Landing Planks
# ---------------------------------------------------------------------------
def build_stage1():
    cx, cy, z0 = 5.5, 18.0, 10.6
    # Continuous tight timber palisade wall ring around plateau rim with front gate opening
    n_seg = 44
    rx, ry = 12.2, 7.6
    for i in range(n_seg):
        a0 = 2.0 * math.pi * i / n_seg
        a1 = 2.0 * math.pi * (i + 1) / n_seg
        am = 0.5 * (a0 + a1)
        # Gate gap facing front-left (-2.05 rad)
        if abs((am - (2 * math.pi - 2.05) + math.pi) % (2 * math.pi) - math.pi) < 0.14:
            continue
        x0, y0 = cx + rx * math.cos(a0), cy + ry * math.sin(a0)
        x1, y1 = cx + rx * math.cos(a1), cy + ry * math.sin(a1)
        mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        seg_l = math.hypot(x1 - x0, y1 - y0) + 0.12
        ang = math.atan2(y1 - y0, x1 - x0)
        add_box(f"S1_Pal_{i}", (mx, my, terrain_height(mx, my) + 0.85),
                (seg_l, 0.35, 1.75), COL_S1, MAT_WOOD, 4, rot_z=ang)

    # Front timber gate posts & lintel
    gx, gy = cx + rx * math.cos(-2.05), cy + ry * math.sin(-2.05)
    gz = terrain_height(gx, gy)
    add_box("S1_GateTop", (gx, gy, gz + 2.2), (2.4, 0.55, 0.35), COL_S1, MAT_WOOD, 4, rot_z=-0.52)

    # 1 central timber longhouse + 7 simple pitched-roof huts inside
    add_pitched_house("S1_Longhouse", (cx, cy + 0.4, z0), (5.8, 3.2, 2.9),
                      COL_S1, MAT_WOOD, MAT_ROOF, 4, rot_z=0.06)
    huts = [
        (cx - 6.6, cy + 1.8, 2.6, 2.0, 1.9, 0.2),
        (cx - 7.0, cy - 1.8, 2.4, 1.9, 1.8, -0.3),
        (cx - 2.4, cy - 3.9, 2.5, 2.0, 1.9, 0.15),
        (cx + 3.8, cy - 3.6, 2.6, 2.0, 1.9, -0.2),
        (cx + 7.4, cy - 0.4, 2.5, 1.9, 1.8, 0.35),
        (cx + 5.8, cy + 3.4, 2.6, 2.0, 1.9, -0.15),
        (cx - 1.6, cy + 4.3, 2.4, 1.9, 1.8, 0.1),
    ]
    for idx, (hx, hy, hw, hd, hh, hr) in enumerate(huts):
        add_pitched_house(f"S1_Hut_{idx}", (hx, hy, terrain_height(hx, hy)),
                          (hw, hd, hh), COL_S1, MAT_WOOD, MAT_ROOF, 4, rot_z=hr)

    # Simple low wooden footbridge crossing the river at y = -12
    add_box("S1_Footbridge", (-1.5, -12.0, 1.55), (17.5, 1.5, 0.32), COL_S1, MAT_WOOD, 4, rot_z=-0.05)
    for bx in (-7.2, -3.5, 0.2, 4.0):
        add_cylinder(f"S1_FBP1_{bx}", (bx, -12.6, 0.55), 0.18, 2.2, 8, COL_S1, MAT_WOOD, 4)
        add_cylinder(f"S1_FBP2_{bx}", (bx, -11.4, 0.55), 0.18, 2.2, 8, COL_S1, MAT_WOOD, 4)

    # 2 small riverside landing planks on left bank
    add_box("S1_Plank1", (-7.8, -20.5, 0.65), (3.4, 1.15, 0.20), COL_S1, MAT_WOOD, 4, rot_z=0.05)
    add_box("S1_Plank2", (-8.4, -24.2, 0.65), (2.6, 1.00, 0.20), COL_S1, MAT_WOOD, 4, rot_z=-0.08)


# ---------------------------------------------------------------------------
# 4. Stage 2: Smooth 3-Arch Bridge, Harbor & Galley, Terraced Stone Acropolis
# ---------------------------------------------------------------------------
def build_3arch_bridge():
    """Razor-clean smooth 3-arch stone bridge extruded from exact semicircular arch curves."""
    bx0, by0 = -1.5, -12.0
    rot_z = -0.05
    span = 18.6
    width = 3.4
    hw = width * 0.5
    deck_z = 4.65
    arch_r = 2.15
    spring_z = 1.45
    arch_xs = (-5.5, 0.0, 5.5)

    def bridge_top_z(x):
        # Subtle classical hump crown in the center of the bridge
        return deck_z + 0.45 * max(0.0, 1.0 - (x / (span * 0.5)) ** 2)

    # Build 4 solid pier+spandrel sections using clean smooth arch segments (zero stair-stepping!)
    mesh = bpy.data.meshes.new("S2_BridgeBody")
    bm = bmesh.new()
    # Partition [-span/2, +span/2] into clean segments: pier slabs + curved arch spandrels
    n_arc = 18
    # Build continuous vertical strips between consecutive x sample points along smooth curves
    xs_top = []
    xs_bot = []

    def add_quad_prism(xa, zba, zta, xb, zbb, ztb):
        pts = [
            (xa, -hw, zba), (xb, -hw, zbb), (xb, -hw, ztb), (xa, -hw, zta),
            (xa,  hw, zba), (xb,  hw, zbb), (xb,  hw, ztb), (xa,  hw, zta),
        ]
        vs = [bm.verts.new(p) for p in pts]
        for f in [(0, 1, 2, 3), (5, 4, 7, 6), (0, 4, 5, 1), (3, 2, 6, 7), (1, 5, 6, 2), (4, 0, 3, 7)]:
            bm.faces.new([vs[k] for k in f])

    # Left-to-right x intervals: pier, arch1, pier, arch2, pier, arch3, pier
    boundaries = [-span * 0.5]
    for ax in arch_xs:
        boundaries.extend([ax - arch_r, ax + arch_r])
    boundaries.append(span * 0.5)

    for seg_i in range(len(boundaries) - 1):
        xa, xb = boundaries[seg_i], boundaries[seg_i + 1]
        if seg_i % 2 == 0:
            # Solid pier down to river bed z = -2.2
            add_quad_prism(xa, -2.2, bridge_top_z(xa), xb, -2.2, bridge_top_z(xb))
        else:
            # Smooth semicircular arch spandrel!
            ax = 0.5 * (xa + xb)
            for k in range(n_arc):
                th0 = math.pi * (1.0 - k / n_arc)
                th1 = math.pi * (1.0 - (k + 1) / n_arc)
                x0 = ax + arch_r * math.cos(th0)
                z0 = spring_z + arch_r * math.sin(th0)
                x1 = ax + arch_r * math.cos(th1)
                z1 = spring_z + arch_r * math.sin(th1)
                add_quad_prism(x0, z0, bridge_top_z(x0), x1, z1, bridge_top_z(x1))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    b_obj = bpy.data.objects.new("S2_BridgeBody", mesh)
    b_obj.location = (bx0, by0, 0.0)
    b_obj.rotation_euler = (0.0, 0.0, rot_z)
    link_obj(b_obj, COL_S2, MAT_STONE, 6)

    ca, sa = math.cos(rot_z), math.sin(rot_z)

    def bpos(lx, ly, lz):
        return (bx0 + lx * ca - ly * sa, by0 + lx * sa + ly * ca, lz)

    # Low clean stone parapets + 2 central cutwater piers + fire-brazier pedestals
    add_box("S2_BrParF", bpos(0, -hw + 0.18, deck_z + 0.52), (span + 1.0, 0.36, 0.72), COL_S2, MAT_STONE, 6, rot_z)
    add_box("S2_BrParB", bpos(0, hw - 0.18, deck_z + 0.52), (span + 1.0, 0.36, 0.72), COL_S2, MAT_STONE, 6, rot_z)
    for px in (-2.75, 2.75):
        add_box(f"S2_CutBase_{px}", bpos(px, 0.0, 0.55), (1.45, width + 1.0, 2.6), COL_S2, MAT_ROOF, 6, rot_z)
        add_box(f"S2_CutPil_{px}", bpos(px, -hw - 0.12, 3.0), (1.05, 0.52, 4.1), COL_S2, MAT_STONE, 6, rot_z)
        add_cylinder(f"S2_BrBraz_{px}", bpos(px, -hw - 0.12, bridge_top_z(px) + 0.65),
                     0.42, 0.36, 12, COL_S2, MAT_DOME, 6, r2=0.52)
    # Left & right abutment terraces blending cleanly into canyon banks
    add_box("S2_AbutL", bpos(-span * 0.5 - 1.9, 0.0, 2.3), (4.2, width + 1.6, 5.2), COL_S2, MAT_STONE, 6, rot_z)
    add_box("S2_AbutR", bpos(span * 0.5 + 1.9, 0.0, 2.3), (4.2, width + 1.6, 5.2), COL_S2, MAT_STONE, 6, rot_z)


def build_harbor_and_galley():
    # Stepped stone harbor quay on left foreground bank (clearly visible in BOTH L2 & L3!)
    add_box("S2_QuayMain", (-10.2, -21.2, 0.55), (3.8, 10.6, 2.3), COL_S2, MAT_STONE, 7, rot_z=0.05)
    add_box("S2_QuayStep", (-12.4, -20.5, 1.35), (3.0, 9.2, 2.7), COL_S2, MAT_STONE, 7, rot_z=0.05)
    # Harbor warehouses & riverside market buildings flanking quay
    add_pitched_house("S2_WH1", (-12.5, -17.0, 2.6), (3.6, 2.8, 2.7), COL_S2, MAT_STONE, MAT_ROOF, 7, rot_z=0.08)
    add_pitched_house("S2_WH2", (-12.4, -22.2, 2.5), (3.2, 2.5, 2.4), COL_S2, MAT_STONE, MAT_ROOF, 7, rot_z=-0.04)
    # Right bank Mediterranean riverside houses near bridge right abutment
    add_pitched_house("S2_RHouse1", (8.2, -16.8, terrain_height(8.2, -16.8)), (3.4, 2.6, 2.6),
                      COL_S2, MAT_STONE, MAT_ROOF, 7, rot_z=-0.18)
    add_pitched_house("S2_RHouse2", (9.6, -12.6, terrain_height(9.6, -12.6)), (3.0, 2.4, 2.4),
                      COL_S2, MAT_STONE, MAT_ROOF, 7, rot_z=-0.12)

    # Prominent foreground wooden pier jutting out from left stone quay into harbor basin
    add_box("S2_PierDeck", (-5.5, -21.4, 1.08), (5.8, 2.9, 0.26), COL_S2, MAT_WOOD, 7, rot_z=0.04)
    for px in (-7.6, -5.5, -3.1):
        for py in (-22.6, -20.2):
            add_cylinder(f"S2_PPost_{px}_{py}", (px, py, 0.38), 0.15, 2.1, 8, COL_S2, MAT_WOOD, 7)

    # Sleek moored Bronze-Age galley hull + mast + yardarm floating beside pier (right foreground of L3!)
    gx, gy, gz, grot = 0.6, -21.0, 0.20, 0.55
    hull_mesh = bpy.data.meshes.new("S2_GalleyHull")
    bm = bmesh.new()
    ring_specs = [
        (-3.4, 0.14, 0.40, 1.65),
        (-2.3, 0.85, -0.35, 0.92),
        ( 0.0, 1.05, -0.45, 0.82),
        ( 2.3, 0.82, -0.35, 0.95),
        ( 3.5, 0.14, 0.52, 1.85),
    ]
    rings = []
    for ly, hw_h, zb, zt in ring_specs:
        rings.append([
            bm.verts.new((-hw_h, ly, zt)), bm.verts.new((hw_h, ly, zt)),
            bm.verts.new((hw_h * 0.65, ly, zb)), bm.verts.new((-hw_h * 0.65, ly, zb)),
        ])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(hull_mesh)
    bm.free()
    hull_obj = bpy.data.objects.new("S2_GalleyHull", hull_mesh)
    hull_obj.location = (gx, gy, gz)
    hull_obj.rotation_euler = (0.0, 0.0, grot)
    link_obj(hull_obj, COL_S2, MAT_WOOD, 7)

    # Slender mast + horizontal yardarm (clean silhouette without blocking bridge center!)
    add_cylinder("S2_GMast", (gx, gy, gz + 2.75), 0.09, 5.1, 10, COL_S2, MAT_WOOD, 7)
    add_cylinder("S2_GYard", (gx, gy, gz + 4.15), 0.09, 4.1, 10, COL_S2, MAT_WOOD, 7,
                 rot=(0.0, math.pi * 0.5, grot + 0.35))
    add_box("S2_GSail", (gx, gy, gz + 3.95), (3.4, 0.24, 0.38), COL_S2, MAT_DOME, 7, rot_z=grot + 0.35)


def build_acropolis_and_city():
    cx, cy, z0 = 5.5, 18.0, 10.6

    # Sleek terraced stone fortress perimeter walls & compact corner watchtowers (doesn't obscure temple!)
    wall_pts = [
        (cx - 13.0, cy - 5.2), (cx - 5.0, cy - 7.6), (cx + 5.0, cy - 7.6),
        (cx + 13.0, cy - 5.0), (cx + 14.0, cy + 1.5), (cx + 11.2, cy + 7.2),
        (cx - 11.2, cy + 7.2), (cx - 13.8, cy + 1.5),
    ]
    for i in range(len(wall_pts)):
        x1, y1 = wall_pts[i]
        x2, y2 = wall_pts[(i + 1) % len(wall_pts)]
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        seg_len = math.hypot(x2 - x1, y2 - y1)
        ang = math.atan2(y2 - y1, x2 - x1)
        mz = min(terrain_height(x1, y1), terrain_height(x2, y2), z0)
        add_box(f"S2_Wall_{i}", (mx, my, mz + 1.35), (seg_len, 1.0, 2.9), COL_S2, MAT_STONE, 5, rot_z=ang)
        tz = min(terrain_height(x1, y1), z0)
        add_box(f"S2_Tower_{i}", (x1, y1, tz + 2.0), (1.85, 1.85, 4.2), COL_S2, MAT_STONE, 5, rot_z=ang)

    # Grand stepped classical Acropolis Sun Sanctuary at the summit!
    add_box("S2_Plinth1", (cx, cy + 0.5, z0 + 1.15), (12.8, 8.6, 2.3), COL_S2, MAT_STONE, 5)
    add_box("S2_Plinth2", (cx, cy + 0.8, z0 + 3.10), (8.8, 6.2, 1.8), COL_S2, MAT_STONE, 5)
    add_box("S2_Stairs", (cx, cy - 4.2, z0 + 1.45), (3.2, 3.6, 2.9), COL_S2, MAT_ROOF, 5)

    t_base = z0 + 4.0
    add_box("S2_Cella", (cx, cy + 1.1, t_base + 1.7), (5.8, 3.8, 3.4), COL_S2, MAT_STONE, 5)
    add_box("S2_Cornice", (cx, cy + 0.8, t_base + 3.6), (7.0, 5.2, 0.65), COL_S2, MAT_ROOF, 5)
    for col_x in (-2.7, -1.62, -0.54, 0.54, 1.62, 2.7):
        add_cylinder(f"S2_Col_{col_x}", (cx + col_x, cy - 1.3, t_base + 1.7),
                     0.22, 3.4, 10, COL_S2, MAT_DOME, 5)
    # Iconic Sun Dome silhouette crowning the Acropolis!
    dome_mesh = bpy.data.meshes.new("S2_SunDome")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=2.3)
    bm.to_mesh(dome_mesh)
    bm.free()
    dome_obj = bpy.data.objects.new("S2_SunDome", dome_mesh)
    dome_obj.location = (cx, cy + 0.9, t_base + 4.05)
    dome_obj.scale = (1.0, 1.0, 0.92)
    link_obj(dome_obj, COL_S2, MAT_DOME, 5)
    # Flanking temple fire braziers
    for bx in (-4.2, 4.2):
        add_box(f"S2_TBBase_{bx}", (cx + bx, cy - 1.0, t_base + 0.7), (1.0, 1.0, 1.4), COL_S2, MAT_STONE, 5)
        add_cylinder(f"S2_TBraz_{bx}", (cx + bx, cy - 1.0, t_base + 1.6), 0.68, 0.45, 12, COL_S2, MAT_DOME, 5)

    # Terraced upper & lower town houses cascading down the plateau slope
    town_blocks = [
        # Upper acropolis courtyard wings
        (cx - 8.6, cy - 2.2, 3.2, 2.6, 2.2, 0.05),
        (cx - 9.0, cy + 2.2, 3.0, 2.5, 2.4, -0.08),
        (cx + 8.6, cy - 1.8, 3.2, 2.6, 2.3, -0.05),
        (cx + 9.0, cy + 2.4, 3.0, 2.4, 2.3, 0.1),
        (cx - 5.2, cy - 5.2, 2.8, 2.2, 2.0, 0.1),
        (cx + 5.2, cy - 5.0, 2.9, 2.2, 2.1, -0.1),
        # Lower front bench terraced Mediterranean houses
        (cx - 10.0, cy - 10.2, 2.8, 2.3, 2.1, 0.15),
        (cx - 6.4,  cy - 10.8, 2.7, 2.2, 2.2, 0.05),
        (cx - 2.8,  cy - 10.5, 3.0, 2.2, 2.1, -0.08),
        (cx + 1.2,  cy - 10.0, 2.7, 2.2, 2.2, 0.1),
        (cx - 8.0,  cy - 13.4, 2.5, 2.0, 1.9, 0.1),
        (cx - 4.4,  cy - 13.6, 2.6, 2.1, 2.0, -0.05),
    ]
    for i, (hx, hy, hw, hd, hh, hr) in enumerate(town_blocks):
        hz = terrain_height(hx, hy)
        add_box(f"S2_House_{i}", (hx, hy, hz + hh * 0.45), (hw, hd, hh * 1.05),
                COL_S2, MAT_STONE if i % 2 == 0 else MAT_ROOF, 5, rot_z=hr)

    build_3arch_bridge()
    build_harbor_and_galley()


# ---------------------------------------------------------------------------
# 5. Lighting, Cameras & Free 3D G-Buffer Extraction
# ---------------------------------------------------------------------------
def setup_lighting():
    world = bpy.data.worlds.new("WhiteboxSky")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.78, 0.83, 0.89, 1.0)
    bg.inputs["Strength"].default_value = 0.65

    sun_data = bpy.data.lights.new("SunKey", type='SUN')
    sun_data.energy = 3.8
    sun_data.angle = math.radians(3.2)
    sun_obj = bpy.data.objects.new("SunKey", sun_data)
    sun_obj.rotation_euler = (math.radians(52), math.radians(-18), math.radians(-42))
    scene.collection.objects.link(sun_obj)


def make_camera(name, loc, target, lens):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_start = 0.2
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(cam_obj)
    return cam_obj


def setup_gbuffer_compositor(exr_dir):
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_object_index = True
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
    fout.file_slots.new("depth_")
    fout.file_slots.new("objid_")
    tree.links.new(rl.outputs["Depth"], fout.inputs["depth_"])
    tree.links.new(rl.outputs["IndexOB"], fout.inputs["objid_"])


def read_exr_channel(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))[:, :, 0]
    arr = np.flipud(arr)
    bpy.data.images.remove(img)
    return arr


def save_png_rgb(path, rgb_u8):
    h, w, _ = rgb_u8.shape
    img = bpy.data.images.new("_tmp_save", width=w, height=h, alpha=False)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.flipud(rgb_u8).astype(np.float32) / 255.0
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def export_depth_and_edges(depth, objid):
    np.save(os.path.join(OUT_DIR, "wb_stage2_depth.npy"), depth)
    np.save(os.path.join(OUT_DIR, "wb_stage2_objid.npy"), np.rint(objid).astype(np.int32))

    valid = depth < 400.0
    d_clip = np.clip(depth, 16.0, 175.0)
    d_norm = np.where(valid, 1.0 - (d_clip - 16.0) / (175.0 - 16.0), 0.0)
    gray = (np.clip(d_norm, 0, 1) * 255).astype(np.uint8)
    save_png_rgb(os.path.join(OUT_DIR, "wb_stage2_depth.png"), np.stack([gray, gray, gray], axis=-1))

    # False-color visualization (deep navy sky -> cool teal mountains -> warm gold foreground)
    t = np.clip(d_norm, 0, 1)
    r = np.clip(1.65 * t - 0.18, 0, 1)
    g = np.clip(np.sin(t * math.pi) * 1.05, 0, 1)
    b = np.clip(0.95 * (1.0 - t) + 0.14, 0, 1)
    vis = (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)
    vis[~valid] = (14, 20, 36)
    save_png_rgb(os.path.join(OUT_DIR, "wb_stage2_depth_vis.png"), vis)

    # Structural edges from log-depth discontinuity + semantic object ID boundaries
    d_log = np.log(np.clip(depth, 1.0, 260.0))
    gx = np.abs(np.diff(d_log, axis=1, prepend=d_log[:, :1]))
    gy = np.abs(np.diff(d_log, axis=0, prepend=d_log[:1, :]))
    depth_edge = (gx + gy) > 0.042

    oid = np.rint(objid).astype(np.int32)
    id_edge = (oid != np.roll(oid, 1, axis=1)) | (oid != np.roll(oid, 1, axis=0))
    id_edge[0, :] = False
    id_edge[:, 0] = False

    edges_rgb = np.zeros((*depth.shape, 3), dtype=np.uint8)
    edges_rgb[depth_edge] = (90, 220, 255)                                           # Cyan: terrain/cliff edges
    edges_rgb[id_edge & ((oid == 2) | (np.roll(oid, 1, 0) == 2))] = (60, 255, 190)   # Mint: river shoreline
    edges_rgb[id_edge & ((oid == 5) | (np.roll(oid, 1, 0) == 5))] = (255, 110, 225)  # Magenta: acropolis/city
    edges_rgb[id_edge & ((oid == 6) | (np.roll(oid, 1, 0) == 6))] = (255, 225, 55)   # Gold: 3-arch stone bridge
    edges_rgb[id_edge & ((oid == 7) | (np.roll(oid, 1, 0) == 7))] = (255, 145, 55)   # Orange: harbor/pier/galley
    save_png_rgb(os.path.join(OUT_DIR, "wb_stage2_edges.png"), edges_rgb)


def set_col_visible(col, visible):
    col.hide_render = not visible
    col.hide_viewport = not visible


def main():
    build_terrain()
    build_trees()
    build_stage1()
    build_acropolis_and_city()
    setup_lighting()

    # L2 sweeping panoramic overview (wide sky, full acropolis dome, full bridge & harbor!)
    cam_l2 = make_camera("Cam_L2", loc=(-10.5, -58.0, 20.5), target=(1.5, 4.0, 8.6), lens=28.0)
    # L3 foreground riverside quay close-up looking across pier & galley through 3-arch bridge up to Acropolis!
    cam_l3 = make_camera("Cam_L3", loc=(-8.6, -29.0, 4.65), target=(-0.6, -11.5, 4.25), lens=23.0)

    exr_dir = os.path.join(OUT_DIR, "_gbuf")
    os.makedirs(exr_dir, exist_ok=True)
    setup_gbuffer_compositor(exr_dir)

    # Stage 0: Pure Wilderness
    scene.camera = cam_l2
    set_col_visible(COL_S1, False)
    set_col_visible(COL_S2, False)
    scene.frame_set(0)
    scene.render.filepath = os.path.join(OUT_DIR, "wb_stage0_wild.png")
    bpy.ops.render.render(write_still=True)

    # Stage 1: Early Palisade Settlement
    set_col_visible(COL_S1, True)
    set_col_visible(COL_S2, False)
    scene.frame_set(1)
    scene.render.filepath = os.path.join(OUT_DIR, "wb_stage1_camp.png")
    bpy.ops.render.render(write_still=True)
    np.save(os.path.join(OUT_DIR, "wb_stage1_objid.npy"),
            np.rint(read_exr_channel(os.path.join(exr_dir, "objid_0001.exr"))).astype(np.int32))

    # Stage 2: Grand Bronze Age Stone City & 3-Arch Bridge + Free 3D G-Buffers
    set_col_visible(COL_S1, False)
    set_col_visible(COL_S2, True)
    scene.frame_set(2)
    scene.render.filepath = os.path.join(OUT_DIR, "wb_stage2_city.png")
    bpy.ops.render.render(write_still=True)
    export_depth_and_edges(
        read_exr_channel(os.path.join(exr_dir, "depth_0002.exr")),
        read_exr_channel(os.path.join(exr_dir, "objid_0002.exr")),
    )

    # L3 Close-Up from the EXACT SAME Stage 2 3D whitebox geometry
    scene.camera = cam_l3
    scene.frame_set(3)
    scene.render.filepath = os.path.join(OUT_DIR, "wb_l3_bridge_closeup.png")
    bpy.ops.render.render(write_still=True)
    print("DONE v2: All 4 whitebox renders + Stage 2 free G-Buffers exported!")


if __name__ == "__main__":
    main()
