"""Module 1 (Track B Advanced): Single-Pass Cloud Blender AOV Exporter.

Preserves the EXACT Stage 2 3D whitebox geometry & L2 camera (1280x720) from
`exp_whitebox_nb3/track_b_scene/render_scene_whitebox.py` so every exported
channel aligns pixel-for-pixel with `gen_stage2_city.jpg`.

Exports 3 free auxiliary channels in one automated cloud Blender CPU run:
  1. Multi-Angle Dynamic Sun Long-Shadow Maps:
       - shadow_dawn.png   (Low East sun, elev 15 deg, long shadows westward)
       - shadow_noon.png   (High South-East sun, elev 58 deg, crisp midday shadows)
       - shadow_dusk.png   (Low West sun, elev 14 deg, long shadows eastward)
       - shadows_packed.webp (RGB WebP: R=Dawn, G=Noon, B=Dusk)
  2. Pixel-Exact Flat Object-ID Occlusion & Hotzone Map (zero-AA, samples=1):
       - object_id.png     (Lossless RGB PNG: R=exact ID 0..9, G=ID*28, B=0)
       - object_id.npy     (Exact uint8 ID array for quantitative eval)
       - object_id_legend.json
       - object_id_vis.png (Colorized human-readable preview)
       - bridge_parapet_occluder.png (Crisp RGBA binary alpha mask for ID 4)
  3. 3D Ground-Projected Walking Paths (scene.ray_cast + world_to_camera_view):
       - walk_paths_3d.json (bridge_crossing, harbor_quay, acropolis_road)
       - preview_paths_overlay.png (Verification overlay on gen_stage2_city.jpg)
"""

import json
import math
import os
import random
import subprocess
import time

import bpy
import bmesh
from bpy_extras.object_utils import world_to_camera_view
import numpy as np
from mathutils import Vector

OUT_DIR = "/home/antigravity/nancun1145/starfire/exp_tech_lab/m1_whitebox_aovs"
EXR_DIR = os.path.join(OUT_DIR, "_exr_tmp")
GEN_PAINTING = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_b_scene/gen_stage2_city.jpg"
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(EXR_DIR, exist_ok=True)

W, H = 1280, 720

OBJECT_ID_META = {
    0: {"key": "sky_background",       "label": "Mediterranean Sky",        "zh": "地中海晴空",      "color": [22, 34, 58]},
    1: {"key": "terrain_cliffs",       "label": "Canyon Terraces & Cliffs", "zh": "峡谷台地与岩壁",  "color": [126, 158, 96]},
    2: {"key": "river_water",          "label": "Emerald River",            "zh": "翡翠河道",        "color": [46, 168, 214]},
    3: {"key": "bridge_deck_road",     "label": "3-Arch Stone Bridge",      "zh": "三拱石桥桥面",    "color": [238, 198, 72]},
    4: {"key": "bridge_front_parapet", "label": "Bridge Parapet Occluder",  "zh": "石桥前景护栏(遮挡)", "color": [255, 82, 72]},
    5: {"key": "acropolis_walls_houses", "label": "Acropolis Walls & Town", "zh": "卫城城墙与民居",  "color": [204, 112, 232]},
    6: {"key": "sun_temple_sanctuary", "label": "Sun Temple Sanctuary",     "zh": "太阳神殿圣所",    "color": [255, 168, 42]},
    7: {"key": "harbor_warehouses",    "label": "Harbor Quay & Warehouses", "zh": "港湾石码头与商栈", "color": [92, 224, 174]},
    8: {"key": "pier_and_posts",       "label": "Wooden Pier & Bollards",   "zh": "木栈桥与系缆桩",  "color": [168, 126, 78]},
    9: {"key": "moored_galley",        "label": "Bronze-Age Galley",        "zh": "青铜桨帆船",      "color": [88, 122, 255]},
}

# ---------------------------------------------------------------------------
# 1. Clean Blender scene & exact Stage 2 geometry (mirrors render_scene_whitebox.py)
# ---------------------------------------------------------------------------
t_start_all = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.render.resolution_x = W
scene.render.resolution_y = H
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_depth = '32'
scene.view_settings.view_transform = 'Raw'
scene.view_settings.look = 'None'

# Pure white Lambertian diffuse material for exact direct-sunlight shadow transmittance
MAT_WHITE = bpy.data.materials.new("PureWhiteShadowReceiver")
MAT_WHITE.use_nodes = True
nt = MAT_WHITE.node_tree
nt.nodes.clear()
n_diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
n_diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
n_diff.inputs["Roughness"].default_value = 0.0
n_out = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(n_diff.outputs["BSDF"], n_out.inputs["Surface"])


def make_collection(name):
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


COL_ENV = make_collection("Env")
COL_S2 = make_collection("Stage2_City")


def link_obj(obj, col, pass_index):
    col.objects.link(obj)
    obj.data.materials.append(MAT_WHITE)
    obj.pass_index = pass_index
    return obj


def add_box(name, center, size, col, pass_index, rot_z=0.0):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = (0.0, 0.0, rot_z)
    return link_obj(obj, col, pass_index)


def add_pitched_house(name, center, size, col, pass_index, rot_z=0.0):
    w, d, h = size
    roof_h = min(w, d) * 0.42
    wall_h = h * 0.65
    add_box(name + "_w", (center[0], center[1], center[2] + wall_h * 0.5),
            (w, d, wall_h), col, pass_index, rot_z)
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
    return link_obj(obj, col, pass_index)


def add_cylinder(name, center, radius, depth, segs, col, pass_index, rot=(0, 0, 0), r2=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=radius, radius2=radius if r2 is None else r2, depth=depth)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot
    return link_obj(obj, col, pass_index)


# ---------------------------------------------------------------------------
# 2. Exact Shared Terrain & Trees (ID 1 = terrain_cliffs, ID 2 = river_water)
# ---------------------------------------------------------------------------
RIVER_PTS = [
    (-58.0, -28.0, 7.6),
    (-38.0, -14.0, 7.2),
    (-24.0,  -1.5, 7.8),
    (-12.0,  -1.5, 7.4),
    ( -1.0,  10.0, 6.8),
    ( 12.0,  23.5, 6.2),
    ( 28.0,  31.0, 5.6),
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
    h = 2.0 + 0.55 * math.sin(x * 0.11 + 0.4) * math.cos(y * 0.10) + 0.35 * math.cos((x - y) * 0.07)

    ang = math.atan2(y - 18.0, x - 5.5)
    wobble = 1.0 + 0.06 * math.sin(3 * ang + 0.5) + 0.04 * math.cos(5 * ang)
    dx_p = (x - 5.5) / (16.5 * wobble)
    dy_p = (y - 18.0) / (10.5 * wobble)
    r_top = math.sqrt(dx_p * dx_p + dy_p * dy_p)
    plateau_top = 10.6 * (1.0 - smoothstep(0.76, 1.06, r_top))

    dx_b = (x - 1.0) / 18.5
    dy_b = (y - 11.0) / 10.0
    r_bench = math.sqrt(dx_b * dx_b + dy_b * dy_b)
    plateau_bench = 6.2 * (1.0 - smoothstep(0.72, 1.05, r_bench))

    h = max(h, plateau_top, plateau_bench)

    if x < -8.0 and y < 28.0:
        left_rise = smoothstep(-10.5, -26.0, x) * (1.0 - 0.35 * smoothstep(8.0, 32.0, y))
        ridge_h = 9.2 * left_rise + 1.4 * math.sin(y * 0.15 + 0.7) * left_rise
        h = max(h, ridge_h)

    rx, rw = river_info(y)
    dist_right = x - (rx + rw)
    if dist_right > 0.0:
        r_rise = smoothstep(0.8, 16.0, dist_right)
        r_h = 10.4 * r_rise * (0.72 + 0.35 * smoothstep(-36.0, -4.0, y))
        r_h += 1.2 * math.sin(y * 0.14) * r_rise
        h = max(h, r_h)

    if y > 52.0:
        m_env = smoothstep(52.0, 96.0, y)
        m_ridge = 15.5 + 4.8 * math.sin(x * 0.055 + 0.9) + 2.8 * math.cos(x * 0.105 - 0.3)
        h = max(h, m_ridge * m_env)

    dist_r = abs(x - rx)
    if dist_r < rw + 5.2:
        carve = 1.0 - smoothstep(rw - 1.6, rw + 5.0, dist_r)
        bank_target = -2.0 if dist_r < rw - 0.3 else 1.25
        h = h * (1.0 - carve) + bank_target * carve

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
    obj.cycles.shadow_terminator_geometry_offset = 0.12
    obj.cycles.shadow_terminator_offset = 0.20
    link_obj(obj, COL_ENV, pass_index=1)

    wmesh = bpy.data.meshes.new("RiverWater")
    wbm = bmesh.new()
    bmesh.ops.create_grid(wbm, x_segments=4, y_segments=4, size=90.0)
    wbm.to_mesh(wmesh)
    wbm.free()
    wobj = bpy.data.objects.new("RiverWater", wmesh)
    wobj.location = (5.0, 8.0, 0.0)
    link_obj(wobj, COL_ENV, pass_index=2)


def build_trees():
    rng = random.Random(42)
    spots = [
        (-19.5, -31.0, 1.5), (-23.0, -24.0, 1.7), (-17.5, -18.5, 1.2),
        (-21.0, -11.0, 1.5), (-25.0, -4.0, 1.7), (-16.5, -3.5, 1.2),
        (11.5, -28.0, 1.5), (17.0, -24.0, 1.8), (13.5, -16.5, 1.3),
        (19.5, -10.0, 1.6), (23.5, -2.5, 1.5), (15.5, -33.0, 1.8),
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
        for p in mesh.polygons:
            p.use_smooth = True
        obj = bpy.data.objects.new(f"Tree_{i}", mesh)
        obj.location = (tx, ty, tz + sc * 0.52)
        obj.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        obj.cycles.shadow_terminator_geometry_offset = 0.15
        obj.cycles.shadow_terminator_offset = 0.20
        # Trees sit on canyon cliffs/slopes -> ID 1 (terrain_cliffs)
        link_obj(obj, COL_ENV, pass_index=1)


# ---------------------------------------------------------------------------
# 3. Exact Stage 2 City Geometry with Fine-Grained 9-Class Object IDs
# ---------------------------------------------------------------------------
def build_3arch_bridge():
    """Exact 3-arch bridge geometry: ID 3 = bridge_deck_road, ID 4 = bridge_front_parapet."""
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
        return deck_z + 0.45 * max(0.0, 1.0 - (x / (span * 0.5)) ** 2)

    mesh = bpy.data.meshes.new("S2_BridgeBody")
    bm = bmesh.new()
    n_arc = 18

    def add_quad_prism(xa, zba, zta, xb, zbb, ztb):
        pts = [
            (xa, -hw, zba), (xb, -hw, zbb), (xb, -hw, ztb), (xa, -hw, zta),
            (xa,  hw, zba), (xb,  hw, zbb), (xb,  hw, ztb), (xa,  hw, zta),
        ]
        vs = [bm.verts.new(p) for p in pts]
        for f in [(0, 1, 2, 3), (5, 4, 7, 6), (0, 4, 5, 1), (3, 2, 6, 7), (1, 5, 6, 2), (4, 0, 3, 7)]:
            bm.faces.new([vs[k] for k in f])

    boundaries = [-span * 0.5]
    for ax in arch_xs:
        boundaries.extend([ax - arch_r, ax + arch_r])
    boundaries.append(span * 0.5)

    for seg_i in range(len(boundaries) - 1):
        xa, xb = boundaries[seg_i], boundaries[seg_i + 1]
        if seg_i % 2 == 0:
            add_quad_prism(xa, -2.2, bridge_top_z(xa), xb, -2.2, bridge_top_z(xb))
        else:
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
    link_obj(b_obj, COL_S2, pass_index=3)

    ca, sa = math.cos(rot_z), math.sin(rot_z)

    def bpos(lx, ly, lz):
        return (bx0 + lx * ca - ly * sa, by0 + lx * sa + ly * ca, lz)

    # Front parapet wall (ID 4): micro-offset 8mm forward to eliminate coplanar Z-fighting
    # with S2_BridgeBody while keeping top silhouette at exact z = 5.53 (0.0px shift!)
    add_box("S2_BrParF", bpos(0, -hw + 0.172, deck_z + 0.48), (span + 1.0, 0.36, 0.80), COL_S2, pass_index=4, rot_z=rot_z)
    # Back parapet wall (ID 3, behind walkers)
    add_box("S2_BrParB", bpos(0, hw - 0.18, deck_z + 0.52), (span + 1.0, 0.36, 0.72), COL_S2, pass_index=3, rot_z=rot_z)

    for px in (-2.75, 2.75):
        add_box(f"S2_CutBase_{px}", bpos(px, 0.0, 0.55), (1.45, width + 1.0, 2.6), COL_S2, pass_index=3, rot_z=rot_z)
        # Front pilasters & fire braziers stand strictly in front of walkers -> ID 4!
        add_box(f"S2_CutPil_{px}", bpos(px, -hw - 0.12, 3.0), (1.05, 0.52, 4.1), COL_S2, pass_index=4, rot_z=rot_z)
        add_cylinder(f"S2_BrBraz_{px}", bpos(px, -hw - 0.12, bridge_top_z(px) + 0.65),
                     0.42, 0.36, 12, COL_S2, pass_index=4, r2=0.52)

    add_box("S2_AbutL", bpos(-span * 0.5 - 1.9, 0.0, 2.3), (4.2, width + 1.6, 5.2), COL_S2, pass_index=3, rot_z=rot_z)
    add_box("S2_AbutR", bpos(span * 0.5 + 1.9, 0.0, 2.3), (4.2, width + 1.6, 5.2), COL_S2, pass_index=3, rot_z=rot_z)


def build_harbor_and_galley():
    # ID 7: Harbor quay & riverside warehouses / houses
    add_box("S2_QuayMain", (-10.2, -21.2, 0.55), (3.8, 10.6, 2.3), COL_S2, pass_index=7, rot_z=0.05)
    add_box("S2_QuayStep", (-12.4, -20.5, 1.35), (3.0, 9.2, 2.7), COL_S2, pass_index=7, rot_z=0.05)
    add_pitched_house("S2_WH1", (-12.5, -17.0, 2.6), (3.6, 2.8, 2.7), COL_S2, pass_index=7, rot_z=0.08)
    add_pitched_house("S2_WH2", (-12.4, -22.2, 2.5), (3.2, 2.5, 2.4), COL_S2, pass_index=7, rot_z=-0.04)
    add_pitched_house("S2_RHouse1", (8.2, -16.8, terrain_height(8.2, -16.8)), (3.4, 2.6, 2.6),
                      COL_S2, pass_index=7, rot_z=-0.18)
    add_pitched_house("S2_RHouse2", (9.6, -12.6, terrain_height(9.6, -12.6)), (3.0, 2.4, 2.4),
                      COL_S2, pass_index=7, rot_z=-0.12)

    # ID 8: Wooden pier & mooring posts
    add_box("S2_PierDeck", (-5.5, -21.4, 1.08), (5.8, 2.9, 0.26), COL_S2, pass_index=8, rot_z=0.04)
    for px in (-7.6, -5.5, -3.1):
        for py in (-22.6, -20.2):
            add_cylinder(f"S2_PPost_{px}_{py}", (px, py, 0.38), 0.15, 2.1, 8, COL_S2, pass_index=8)

    # ID 9: Moored Bronze-Age galley hull + mast + yardarm + sail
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
    link_obj(hull_obj, COL_S2, pass_index=9)

    add_cylinder("S2_GMast", (gx, gy, gz + 2.75), 0.09, 5.1, 10, COL_S2, pass_index=9)
    add_cylinder("S2_GYard", (gx, gy, gz + 4.15), 0.09, 4.1, 10, COL_S2, pass_index=9,
                 rot=(0.0, math.pi * 0.5, grot + 0.35))
    add_box("S2_GSail", (gx, gy, gz + 3.95), (3.4, 0.24, 0.38), COL_S2, pass_index=9, rot_z=grot + 0.35)


def build_acropolis_and_city():
    cx, cy, z0 = 5.5, 18.0, 10.6

    # ID 5: Acropolis fortress perimeter walls, corner towers, & terraced town houses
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
        add_box(f"S2_Wall_{i}", (mx, my, mz + 1.35), (seg_len, 1.0, 2.9), COL_S2, pass_index=5, rot_z=ang)
        tz = min(terrain_height(x1, y1), z0)
        add_box(f"S2_Tower_{i}", (x1, y1, tz + 2.0), (1.85, 1.85, 4.2), COL_S2, pass_index=5, rot_z=ang)

    # ID 6: Grand Sun Temple Sanctuary (stepped plinths, stairs, cella, columns, dome, braziers)
    add_box("S2_Plinth1", (cx, cy + 0.5, z0 + 1.15), (12.8, 8.6, 2.3), COL_S2, pass_index=6)
    add_box("S2_Plinth2", (cx, cy + 0.8, z0 + 3.10), (8.8, 6.2, 1.8), COL_S2, pass_index=6)
    add_box("S2_Stairs", (cx, cy - 4.2, z0 + 1.45), (3.2, 3.6, 2.9), COL_S2, pass_index=6)

    t_base = z0 + 4.0
    add_box("S2_Cella", (cx, cy + 1.1, t_base + 1.7), (5.8, 3.8, 3.4), COL_S2, pass_index=6)
    add_box("S2_Cornice", (cx, cy + 0.8, t_base + 3.6), (7.0, 5.2, 0.65), COL_S2, pass_index=6)
    for col_x in (-2.7, -1.62, -0.54, 0.54, 1.62, 2.7):
        add_cylinder(f"S2_Col_{col_x}", (cx + col_x, cy - 1.3, t_base + 1.7),
                     0.22, 3.4, 10, COL_S2, pass_index=6)

    dome_mesh = bpy.data.meshes.new("S2_SunDome")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=2.3)
    bm.to_mesh(dome_mesh)
    bm.free()
    dome_obj = bpy.data.objects.new("S2_SunDome", dome_mesh)
    dome_obj.location = (cx, cy + 0.9, t_base + 4.05)
    dome_obj.scale = (1.0, 1.0, 0.92)
    link_obj(dome_obj, COL_S2, pass_index=6)

    for bx in (-4.2, 4.2):
        add_box(f"S2_TBBase_{bx}", (cx + bx, cy - 1.0, t_base + 0.7), (1.0, 1.0, 1.4), COL_S2, pass_index=6)
        add_cylinder(f"S2_TBraz_{bx}", (cx + bx, cy - 1.0, t_base + 1.6), 0.68, 0.45, 12, COL_S2, pass_index=6)

    town_blocks = [
        (cx - 8.6, cy - 2.2, 3.2, 2.6, 2.2, 0.05),
        (cx - 9.0, cy + 2.2, 3.0, 2.5, 2.4, -0.08),
        (cx + 8.6, cy - 1.8, 3.2, 2.6, 2.3, -0.05),
        (cx + 9.0, cy + 2.4, 3.0, 2.4, 2.3, 0.1),
        (cx - 5.2, cy - 5.2, 2.8, 2.2, 2.0, 0.1),
        (cx + 5.2, cy - 5.0, 2.9, 2.2, 2.1, -0.1),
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
                COL_S2, pass_index=5, rot_z=hr)

    build_3arch_bridge()
    build_harbor_and_galley()


# ---------------------------------------------------------------------------
# 4. Exact L2 Camera, Lighting & EXR Compositor Helpers
# ---------------------------------------------------------------------------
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


def setup_world_and_sun():
    world = bpy.data.worlds.new("ZeroAmbientWhiteCamSky")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    n_lp = wnt.nodes.new("ShaderNodeLightPath")
    n_bg_black = wnt.nodes.new("ShaderNodeBackground")
    n_bg_black.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    n_bg_black.inputs["Strength"].default_value = 0.0
    n_bg_white = wnt.nodes.new("ShaderNodeBackground")
    n_bg_white.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    n_bg_white.inputs["Strength"].default_value = 1.0
    n_mix = wnt.nodes.new("ShaderNodeMixShader")
    n_out = wnt.nodes.new("ShaderNodeOutputWorld")
    wnt.links.new(n_lp.outputs["Is Camera Ray"], n_mix.inputs["Fac"])
    wnt.links.new(n_bg_black.outputs["Background"], n_mix.inputs[1])
    wnt.links.new(n_bg_white.outputs["Background"], n_mix.inputs[2])
    wnt.links.new(n_mix.outputs["Shader"], n_out.inputs["Surface"])

    sun_data = bpy.data.lights.new("DynamicSun", type='SUN')
    # Irradiance = pi so pure white Lambertian surface facing sun yields DiffDir = 1.0
    sun_data.energy = math.pi
    sun_data.angle = math.radians(1.2)
    sun_obj = bpy.data.objects.new("DynamicSun", sun_data)
    scene.collection.objects.link(sun_obj)
    return sun_obj


def aim_sun(sun_obj, azim_deg, elev_deg):
    """Set sun direction given azimuth (0=+Y North, +90=+X East, -90=-X West) & elevation (deg).
    Returns unit vector L pointing FROM surface TOWARD the sun.
    """
    az = math.radians(azim_deg)
    el = math.radians(elev_deg)
    L = Vector((
        math.cos(el) * math.sin(az),
        math.cos(el) * math.cos(az),
        math.sin(el),
    )).normalized()
    # Blender SUN light shines along local -Z -> point -Z along -L
    sun_obj.rotation_euler = (-L).to_track_quat('-Z', 'Y').to_euler()
    return L


def setup_compositor(exr_dir):
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    vl.use_pass_normal = True
    vl.use_pass_diffuse_direct = True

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
    for slot in ("img_", "depth_", "objid_", "normal_"):
        fout.file_slots.new(slot)
    tree.links.new(rl.outputs["Image"], fout.inputs["img_"])
    tree.links.new(rl.outputs["Depth"], fout.inputs["depth_"])
    tree.links.new(rl.outputs["IndexOB"], fout.inputs["objid_"])
    tree.links.new(rl.outputs["Normal"], fout.inputs["normal_"])


def read_exr(path, channels=1):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
    arr = np.flipud(arr)
    bpy.data.images.remove(img)
    return arr[:, :, 0] if channels == 1 else arr[:, :, :channels]


def extract_shadow_transmittance_ratio(rad_shadowed, rad_unshadowed, depth_exact):
    """Exact raytraced shadow transmittance via shadowed / unshadowed Cycles ratio.

    Both passes share identical geometry, anti-aliasing, and shadow_terminator_offset;
    the ONLY difference is sun.use_shadow = True vs False:
      - Sunlit surfaces:   rad_shadowed == rad_unshadowed -> transmittance = 1.000
      - Cast shadows:      rad_shadowed == 0              -> transmittance = 0.000 (with 1.2 deg soft penumbra)
      - Back-facing walls: rad_unshadowed <= 0            -> smooth form-shadow rolloff to 0.0
      - Sky / horizon:     Camera-ray white sky matches in both passes -> 1.000, ZERO hairline or edge halos!
    """
    valid_geom = depth_exact < 400.0
    vis = np.where(
        rad_unshadowed > 0.015,
        np.clip(rad_shadowed / np.maximum(rad_unshadowed, 0.015), 0.0, 1.0),
        0.0,
    )
    # Smooth form-shadow rolloff for surfaces grazing/facing away from sun (rad_unshadowed == N·L)
    t = np.clip((rad_unshadowed - 0.015) / (0.18 - 0.015), 0.0, 1.0)
    form = t * t * (3.0 - 2.0 * t)
    shadow = np.where(valid_geom, np.clip(vis * form, 0.0, 1.0), 1.0)
    return shadow.astype(np.float32)


# ---------------------------------------------------------------------------
# 5. Channel 3: 3D Ground-Projected Walking Paths via scene.ray_cast
# ---------------------------------------------------------------------------
def catmull_rom_2d(pts, samples_per_seg=14):
    """Smooth Catmull-Rom spline interpolation through 2D (x, y) control points."""
    p = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        n = samples_per_seg
        for k in range(n):
            t = k / float(n)
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-1])
    return out


def sample_3d_paths(cam_obj, obj_id_map):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bx0, by0, rot_z = -1.5, -12.0, -0.05
    ca, sa = math.cos(rot_z), math.sin(rot_z)

    def bxy(lx, ly):
        return (bx0 + lx * ca - ly * sa, by0 + lx * sa + ly * ca)

    # Reference distance = distance from Cam_L2 to bridge center (perspectiveScale = 1.0 on bridge)
    bridge_center_ndc = world_to_camera_view(scene, cam_obj, Vector((-1.5, -12.0, 5.10)))
    ref_dist = float(bridge_center_ndc.z)

    route_defs = [
        {
            "id": "bridge_crossing",
            "label": "3-Arch Bridge Roadway",
            "zh": "三拱石桥通道",
            "occluderId": 4,
            "allowedSurfaceIds": [3],
            "rayTopZ": 10.0,
            "color": "#FFD447",
            "waypoints_xy": [
                bxy(-8.8, -0.94),
                bxy(-5.5, -0.88),
                bxy(-2.2, -0.84),
                bxy( 0.0, -0.86),
                bxy( 2.8, -0.84),
                bxy( 5.8, -0.88),
                bxy( 8.8, -0.94),
            ],
            "samples_per_seg": 10,
        },
        {
            "id": "harbor_quay",
            "label": "Harbor Stone Quay & Wooden Pier",
            "zh": "石码头与木栈桥",
            "occluderId": 0,
            "allowedSurfaceIds": [7, 8],
            "rayTopZ": 6.0,
            "color": "#5CE0AE",
            "waypoints_xy": [
                (-9.55, -17.2),
                (-9.45, -19.2),
                (-9.30, -21.2),
                (-8.10, -21.45),
                (-5.60, -21.40),
                (-3.30, -21.30),
            ],
            "samples_per_seg": 10,
        },
        {
            "id": "acropolis_road",
            "label": "Acropolis Lower Terrace Road",
            "zh": "卫城山坡盘道",
            "occluderId": 0,
            "allowedSurfaceIds": [1],
            "rayTopZ": 22.0,
            "color": "#FF9A4D",
            "waypoints_xy": [
                # Starts cleanly above bridge silhouette in 2D AND stays strictly on Terrain (ID 1)
                # below front Acropolis houses & clear of trees!
                (-6.4,  1.4),
                (-3.6,  1.6),
                (-0.4,  1.9),
                ( 2.6,  2.3),
                ( 5.4,  3.2),
                ( 8.0,  5.1),
                (10.6,  7.4),
            ],
            "samples_per_seg": 10,
        },
    ]

    exported_routes = []
    for rdef in route_defs:
        dense_xy = catmull_rom_2d(rdef["waypoints_xy"], samples_per_seg=rdef["samples_per_seg"])
        pts_out = []
        cum_3d_len = 0.0
        prev_w = None

        for (wx, wy) in dense_xy:
            hit, loc, norm, _face_idx, obj, _mat = scene.ray_cast(
                depsgraph,
                Vector((wx, wy, rdef["rayTopZ"])),
                Vector((0.0, 0.0, -1.0)),
                distance=35.0,
            )
            if not hit:
                raise RuntimeError(f"Raycast missed on route {rdef['id']} at ({wx:.2f}, {wy:.2f})")

            surface_id = int(obj.pass_index)
            surface_name = obj.name
            co_ndc = world_to_camera_view(scene, cam_obj, loc)
            u = float(co_ndc.x)
            v = float(1.0 - co_ndc.y)
            depth = float(co_ndc.z)
            persp_scale = float(ref_dist / max(depth, 0.5))

            px_x = int(np.clip(round(u * (W - 1)), 0, W - 1))
            px_y = int(np.clip(round(v * (H - 1)), 0, H - 1))
            screen_id = int(obj_id_map[px_y, px_x])

            if prev_w is not None:
                cum_3d_len += float((loc - prev_w).length)
            prev_w = loc.copy()

            pts_out.append({
                "world": [round(float(loc.x), 3), round(float(loc.y), 3), round(float(loc.z), 3)],
                "u": round(u, 5),
                "v": round(v, 5),
                "px": [round(u * W, 2), round(v * H, 2)],
                "depth": round(depth, 3),
                "perspectiveScale": round(persp_scale, 4),
                "occluderId": int(rdef["occluderId"]),
                "surfaceId": surface_id,
                "surfaceObj": surface_name,
                "screenId": screen_id,
                "normalZ": round(float(norm.z), 4),
                "dist3d": round(cum_3d_len, 3),
            })

        total_len = max(cum_3d_len, 1e-6)
        for p in pts_out:
            p["t"] = round(p["dist3d"] / total_len, 5)

        exported_routes.append({
            "id": rdef["id"],
            "label": rdef["label"],
            "zh": rdef["zh"],
            "color": rdef["color"],
            "occluderId": int(rdef["occluderId"]),
            "allowedSurfaceIds": rdef["allowedSurfaceIds"],
            "totalLength3dMeters": round(total_len, 2),
            "depthRange": [
                round(min(p["depth"] for p in pts_out), 2),
                round(max(p["depth"] for p in pts_out), 2),
            ],
            "scaleRange": [
                round(min(p["perspectiveScale"] for p in pts_out), 3),
                round(max(p["perspectiveScale"] for p in pts_out), 3),
            ],
            "points": pts_out,
        })

    return {
        "resolution": [W, H],
        "uvConvention": "top-down (u: 0..1 left-to-right, v: 0..1 top-to-bottom)",
        "camera": {
            "name": cam_obj.name,
            "location": [round(float(c), 3) for c in cam_obj.location],
            "lensMm": float(cam_obj.data.lens),
            "refDistMeters": round(ref_dist, 3),
        },
        "routes": exported_routes,
    }


def main():
    build_terrain()
    build_trees()
    build_acropolis_and_city()

    cam_l2 = make_camera("Cam_L2", loc=(-10.5, -58.0, 20.5), target=(1.5, 4.0, 8.6), lens=28.0)
    scene.camera = cam_l2
    sun_obj = setup_world_and_sun()
    setup_compositor(EXR_DIR)

    timings = {}

    # ------------------------------------------------------------------
    # PASS 0: Zero-AA Pixel-Exact Object-ID + Depth (samples=1, BOX 0.01)
    # ------------------------------------------------------------------
    t0 = time.time()
    scene.cycles.samples = 1
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.pixel_filter_type = 'BOX'
    scene.cycles.filter_width = 0.01
    sun_obj.data.use_shadow = False
    aim_sun(sun_obj, azim_deg=110.0, elev_deg=45.0)

    scene.frame_set(0)
    scene.render.filepath = os.path.join(EXR_DIR, "_discard_0.exr")
    bpy.ops.render.render(write_still=False)

    obj_id = np.rint(read_exr(os.path.join(EXR_DIR, "objid_0000.exr"), channels=1)).astype(np.uint8)
    depth_exact = read_exr(os.path.join(EXR_DIR, "depth_0000.exr"), channels=1)
    np.save(os.path.join(OUT_DIR, "object_id.npy"), obj_id)
    np.save(os.path.join(OUT_DIR, "depth_exact.npy"), depth_exact)
    timings["object_id_pass_s"] = round(time.time() - t0, 2)
    print(f"[M1] Pass 0 (Zero-AA Object-ID) done in {timings['object_id_pass_s']}s | IDs present: {np.unique(obj_id).tolist()}")

    # ------------------------------------------------------------------
    # PASSES 1..3: Multi-Angle Direct-Sunlight Long-Shadow Transmittance
    # Paired shadowed (16 spp, OIDN) / unshadowed (4 spp) ratio -> 0 halos!
    # ------------------------------------------------------------------
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.pixel_filter_type = 'BLACKMAN_HARRIS'
    scene.cycles.filter_width = 1.5

    sun_configs = [
        # (frame_idx, key, azimuth_deg, elevation_deg, description)
        # Camera looks +Y (North); +X is East (right), -X is West (left)
        (1, "dawn",  102.0, 20.5, "Low East-Southeast Dawn Sun (elev 20.5 deg, long shadows westward across terraces & river)"),
        (2, "noon",  118.0, 56.0, "High South-East Noon Sun (elev 56 deg, crisp compact midday shadows)"),
        (3, "dusk", -100.0, 19.5, "Low West-Southwest Dusk Sun (elev 19.5 deg, long shadows eastward across valley & river)"),
    ]

    shadow_maps = {}
    sun_meta = {}
    for fidx, key, az, el, desc in sun_configs:
        ts = time.time()
        L = aim_sun(sun_obj, azim_deg=az, elev_deg=el)

        # (a) Shadowed direct-sun render (16 spp, soft 1.2 deg sun penumbra + OIDN)
        sun_obj.data.use_shadow = True
        scene.cycles.samples = 16
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.03
        try:
            scene.cycles.use_denoising = True
            scene.cycles.denoiser = 'OPENIMAGEDENOISE'
        except Exception:
            scene.cycles.use_denoising = False
        scene.frame_set(fidx * 2)
        scene.render.filepath = os.path.join(EXR_DIR, f"_discard_{fidx}_sh.exr")
        bpy.ops.render.render(write_still=False)
        rad_sh = read_exr(os.path.join(EXR_DIR, f"img_{fidx * 2:04d}.exr"), channels=1)

        # (b) Fast unshadowed reference render (4 spp, no shadow rays, exact matching AA & shading!)
        sun_obj.data.use_shadow = False
        scene.cycles.samples = 4
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_denoising = False
        scene.frame_set(fidx * 2 + 1)
        scene.render.filepath = os.path.join(EXR_DIR, f"_discard_{fidx}_unsh.exr")
        bpy.ops.render.render(write_still=False)
        rad_unsh = read_exr(os.path.join(EXR_DIR, f"img_{fidx * 2 + 1:04d}.exr"), channels=1)

        sh = extract_shadow_transmittance_ratio(rad_sh, rad_unsh, depth_exact)
        shadow_maps[key] = sh
        np.save(os.path.join(OUT_DIR, f"shadow_{key}.npy"), sh)

        valid = depth_exact < 400.0
        cov_pct = float((sh[valid] < 0.5).mean() * 100.0)
        elapsed = round(time.time() - ts, 2)
        timings[f"shadow_{key}_pass_s"] = elapsed
        sun_meta[key] = {
            "azimuth_deg": az,
            "elevation_deg": el,
            "sun_dir_L": [round(float(L.x), 4), round(float(L.y), 4), round(float(L.z), 4)],
            "description": desc,
            "shadow_coverage_pct": round(cov_pct, 2),
            "render_time_s": elapsed,
        }
        print(f"[M1] Pass {fidx} (shadow_{key}) done in {elapsed}s | ground shadow coverage={cov_pct:.1f}%")

    # ------------------------------------------------------------------
    # CHANNEL 3: 3D Ground-Projected Walking Paths
    # ------------------------------------------------------------------
    tp = time.time()
    paths_data = sample_3d_paths(cam_l2, obj_id)
    with open(os.path.join(OUT_DIR, "walk_paths_3d.json"), "w", encoding="utf-8") as f:
        json.dump(paths_data, f, indent=2, ensure_ascii=False)
    timings["walk_paths_3d_s"] = round(time.time() - tp, 3)

    # Save Object-ID legend with pixel stats
    legend = {
        "resolution": [W, H],
        "encoding": "Lossless RGB PNG: R = exact integer ID (0..9), G = ID * 28, B = 0",
        "zeroAntiAliasing": True,
        "classes": {},
    }
    for oid_val, info in OBJECT_ID_META.items():
        mask = (obj_id == oid_val)
        px_count = int(mask.sum())
        if px_count > 0:
            ys, xs = np.where(mask)
            bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
            centroid = [round(float(xs.mean()), 1), round(float(ys.mean()), 1)]
        else:
            bbox = [0, 0, 0, 0]
            centroid = [0.0, 0.0]
        legend["classes"][str(oid_val)] = {
            "id": oid_val,
            "key": info["key"],
            "label": info["label"],
            "zh": info["zh"],
            "visColor": info["color"],
            "pixelCount": px_count,
            "coveragePct": round(px_count / float(W * H) * 100.0, 2),
            "bbox": bbox,
            "centroid": centroid,
        }
    with open(os.path.join(OUT_DIR, "object_id_legend.json"), "w", encoding="utf-8") as f:
        json.dump(legend, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Post-pack exact PNGs + Lossless RGB WebP + Path Verification Overlay via /usr/bin/python3 (PIL)
    # ------------------------------------------------------------------
    t_pack = time.time()
    pack_code = f"""
import json, os
import numpy as np
from PIL import Image, ImageDraw

OUT_DIR = {OUT_DIR!r}
GEN_PAINTING = {GEN_PAINTING!r}

oid = np.load(os.path.join(OUT_DIR, "object_id.npy"))
h, w = oid.shape

# 1. Lossless exact Object-ID RGB PNG (R=id, G=id*28, B=0)
oid_rgb = np.zeros((h, w, 3), dtype=np.uint8)
oid_rgb[:, :, 0] = oid
oid_rgb[:, :, 1] = np.clip(oid.astype(np.int32) * 28, 0, 255).astype(np.uint8)
Image.fromarray(oid_rgb, mode="RGB").save(os.path.join(OUT_DIR, "object_id.png"), compress_level=9)

# 2. Crisp RGBA binary alpha mask for ID 4 (bridge_front_parapet)
parapet_rgba = np.zeros((h, w, 4), dtype=np.uint8)
m4 = (oid == 4)
parapet_rgba[m4] = (255, 255, 255, 255)
Image.fromarray(parapet_rgba, mode="RGBA").save(os.path.join(OUT_DIR, "bridge_parapet_occluder.png"), compress_level=9)

# 3. Colorized human-readable Object-ID preview with crisp boundary lines
with open(os.path.join(OUT_DIR, "object_id_legend.json"), "r", encoding="utf-8") as f:
    legend = json.load(f)
vis = np.zeros((h, w, 3), dtype=np.uint8)
for k_str, cls in legend["classes"].items():
    vis[oid == int(k_str)] = cls["visColor"]
edge = (oid != np.roll(oid, 1, axis=1)) | (oid != np.roll(oid, 1, axis=0))
edge[0, :] = False
edge[:, 0] = False
vis[edge] = (18, 22, 28)
Image.fromarray(vis, mode="RGB").save(os.path.join(OUT_DIR, "object_id_vis.png"), compress_level=6)

# 4. Individual shadow PNGs + Lossless packed RGB WebP (R=Dawn, G=Noon, B=Dusk, zero chroma bleed!)
s_dawn = np.clip(np.round(np.load(os.path.join(OUT_DIR, "shadow_dawn.npy")) * 255.0), 0, 255).astype(np.uint8)
s_noon = np.clip(np.round(np.load(os.path.join(OUT_DIR, "shadow_noon.npy")) * 255.0), 0, 255).astype(np.uint8)
s_dusk = np.clip(np.round(np.load(os.path.join(OUT_DIR, "shadow_dusk.npy")) * 255.0), 0, 255).astype(np.uint8)

for name, arr in (("dawn", s_dawn), ("noon", s_noon), ("dusk", s_dusk)):
    Image.fromarray(arr, mode="L").save(os.path.join(OUT_DIR, f"shadow_{{name}}.png"), compress_level=6)

packed = np.stack([s_dawn, s_noon, s_dusk], axis=-1)
Image.fromarray(packed, mode="RGB").save(os.path.join(OUT_DIR, "shadows_packed.webp"), format="WEBP", lossless=True, quality=100, method=6)

# 5. Path verification overlay on gen_stage2_city.jpg (with parapet mask highlight & depth ticks!)
base = Image.open(GEN_PAINTING).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
base_arr = np.asarray(base, dtype=np.float32)
base_arr[m4] = base_arr[m4] * 0.55 + np.array([255.0, 72.0, 64.0]) * 0.45
ov = Image.fromarray(np.clip(base_arr, 0, 255).astype(np.uint8), mode="RGB")
draw = ImageDraw.Draw(ov)

with open(os.path.join(OUT_DIR, "walk_paths_3d.json"), "r", encoding="utf-8") as f:
    pdata = json.load(f)

for route in pdata["routes"]:
    pts = [(p["px"][0], p["px"][1]) for p in route["points"]]
    col = route["color"]
    draw.line(pts, fill=(10, 12, 16), width=5)
    draw.line(pts, fill=col, width=3)
    for idx in range(0, len(route["points"]), 8):
        p = route["points"][idx]
        x, y = p["px"]
        r = max(3, int(round(5 * p["perspectiveScale"])))
        draw.ellipse([x - r - 1, y - r - 1, x + r + 1, y + r + 1], fill=(10, 12, 16))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=col)
        h_stick = int(round(28 * p["perspectiveScale"]))
        draw.line([(x, y), (x, y - h_stick)], fill=col, width=2)

ov.save(os.path.join(OUT_DIR, "preview_paths_overlay.png"))
print("[M1] Packed all PNG/Lossless-WebP/Preview outputs successfully!")
"""
    subprocess.run(["/usr/bin/python3", "-c", pack_code], check=True)
    timings["pack_and_preview_s"] = round(time.time() - t_pack, 2)
    timings["total_pipeline_s"] = round(time.time() - t_start_all, 2)

    # Clean up temporary EXRs so output folder stays clean & lightweight
    for fn in os.listdir(EXR_DIR):
        os.remove(os.path.join(EXR_DIR, fn))
    os.rmdir(EXR_DIR)

    with open(os.path.join(OUT_DIR, "render_timing.json"), "w", encoding="utf-8") as f:
        json.dump({"timings": timings, "sun_passes": sun_meta}, f, indent=2)

    print(f"[M1] ALL 3 AOV CHANNELS EXPORTED in {timings['total_pipeline_s']}s total!")


if __name__ == "__main__":
    main()
