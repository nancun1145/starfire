"""Bronze Land Flagship Single-World 3D Scene Builder for WB2 Pipeline.

Exposes `build_world(scene, spec) -> world_ctx` consumed by `tools/wb2_pipeline/wb2_render_scene.py`.

Features:
  - Single physically unified 3D world for both L2 (1344x756 panorama) and L3 (1344x756 harbor close-up).
  - High-res 260x260 organic terrain with multi-octave smooth micro-relief, smooth-max landform blending,
    and shadow terminator mitigation (geometry_offset=0.14, offset=0.22) -> zero low-poly triangle edges.
  - Cleanly carved S-curve emerald river channel down to z=-2.2 with water plane at Z=0.0 -> 0 pinholes,
    plus analytical smooth river centerline tangent sampler `river_tangent_3d(x, y)` for Valve Flowmaps.
  - Separate Plane 1 Distant Mountain Horizon (ID=3) and Plane 3 Foreground Framing Cliffs/Olives (ID=4).
  - All 6 L2 Zones with true 3-stage 3D construction geometry (S0 / S1 / S2):
      1. quarry        (left-upper limestone cliff)
      2. industry      (left-mid foundry terrace with 3 bronze smelting furnaces + flat anvil courtyard)
      3. farm          (right-mid hillside terraces + stone aqueduct + 2 domed granaries)
      4. center        (central Acropolis mesa + crenellated stone battlements + towers + town)
      5. wonder_bronze (S1 open-lattice wooden scaffolding w/ X-braces & jib crane; S2 Grand Sun Temple)
      6. river         (S1 footbridge/huts; S2 3-arch stone bridge w/ full crenellated parapets, braziers,
                        left & right stone quays, market awnings w/ posts, barrels/amphorae, foreground pier,
                        right jetty, moored merchant ship, harbor lantern)
  - Strict L3 prop separation: ship_rigid (16), ship_cloth (17), ship_pennant (18), harbor_lantern (19).
  - Dedicated hidden WALK_SURFACE meshes + explicit HAZARD cylinders/AABBs + full 3D anchors & routes.
"""

import math
import random

import bpy
import bmesh
from mathutils import Vector, Matrix


# ---------------------------------------------------------------------------
# Smooth Math & Procedural Organic Noise Helpers
# ---------------------------------------------------------------------------
def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def smax(a, b, k=2.2):
    """C1-smooth polynomial maximum to prevent sharp low-poly crease lines."""
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k * 0.25


def fbm_organic(x, y):
    """Smooth multi-octave organic micro-relief (3 rotated trigonometric octaves, zero sharp kinks)."""
    n1 = math.sin(x * 0.13 + 0.4) * math.cos(y * 0.12 - 0.3)
    x2, y2 = x * 0.80 - y * 0.60, x * 0.60 + y * 0.80
    n2 = math.sin(x2 * 0.29 + 1.7) * math.cos(y2 * 0.27 + 0.9)
    x3, y3 = x * 0.35 + y * 0.93, -x * 0.93 + y * 0.35
    n3 = math.sin(x3 * 0.58 - 0.8) * math.cos(y3 * 0.54 + 2.1)
    return 0.58 * n1 + 0.28 * n2 + 0.14 * n3


# ---------------------------------------------------------------------------
# Shared Sweeping S-Curve River Geometry & Analytical Flow Sampler
# ---------------------------------------------------------------------------
# (y, center_x, half_width)
RIVER_PTS = [
    (-68.0, -18.5, 7.2),
    (-44.0,  -9.5, 7.4),
    (-26.5,  -1.4, 8.4),  # Wide foreground harbor basin
    (-18.0,  -1.2, 8.3),  # Generous harbor reflection basin
    ( -9.5,  -1.2, 7.6),  # 3-arch stone bridge crossing
    (  2.5,  10.2, 6.8),  # Sweeps right around Acropolis front bench
    ( 15.5,  21.5, 6.0),  # Canyon bend between Acropolis and Farm terraces
    ( 32.0,  28.5, 5.4),  # Upper valley
    ( 72.0,  34.0, 5.0),  # Distant headwaters
]


def river_info(y):
    """Return (center_x, half_width) for a given world Y coordinate."""
    if y <= RIVER_PTS[0][0]:
        return RIVER_PTS[0][1], RIVER_PTS[0][2]
    for i in range(len(RIVER_PTS) - 1):
        y0, x0, w0 = RIVER_PTS[i]
        y1, x1, w1 = RIVER_PTS[i + 1]
        if y <= y1:
            t = smoothstep(y0, y1, y)
            return x0 + (x1 - x0) * t, w0 + (w1 - w0) * t
    return RIVER_PTS[-1][1], RIVER_PTS[-1][2]


def river_tangent_3d(x, y):
    """Return downstream 3D unit tangent vector (tx, ty, 0.0) and flow speed factor for Valve Flowmap.

    River flows downstream from back mountains (+Y) through bridge arches toward foreground harbor (-Y).
    """
    eps = 0.5
    x_up, w_up = river_info(y + eps)
    x_dn, w_dn = river_info(y - eps)
    dx = x_dn - x_up
    dy = -2.0 * eps
    # Subtle convergence/divergence pull gently aligning bank streamlines parallel to centerline
    xc, wc = river_info(y)
    lateral = (x - xc) / max(wc, 1.0)
    dx -= lateral * 0.08 * abs(x_dn - x_up)
    length = math.hypot(dx, dy) + 1e-8
    return (dx / length, dy / length, 0.0)


# ---------------------------------------------------------------------------
# Continuous Organic Heightfield (Midground Terrain + Engineered Flat Pads)
# ---------------------------------------------------------------------------
ACROPOLIS_CX = 4.8
ACROPOLIS_CY = 22.0
ACROPOLIS_Z = 9.8

BRIDGE_CX = -1.2
BRIDGE_CY = -9.5
BRIDGE_ROT = -0.04
BRIDGE_SPAN = 18.8
BRIDGE_W = 3.6
BRIDGE_DECK_Z = 4.35


def bridge_top_z(lx):
    return BRIDGE_DECK_Z + 0.42 * max(0.0, 1.0 - (lx / (BRIDGE_SPAN * 0.5)) ** 2)


def bpos(lx, ly, lz):
    ca, sa = math.cos(BRIDGE_ROT), math.sin(BRIDGE_ROT)
    return (BRIDGE_CX + lx * ca - ly * sa, BRIDGE_CY + lx * sa + ly * ca, lz)


def _pad_mask(x, y, x0, x1, y0, y1, feather=2.4):
    mx = smoothstep(x0 - feather, x0, x) * (1.0 - smoothstep(x1, x1 + feather, x))
    my = smoothstep(y0 - feather, y0, y) * (1.0 - smoothstep(y1, y1 + feather, y))
    return mx * my


def terrain_height(x, y):
    """High-resolution smooth Mediterranean canyon + Acropolis mesa + 6 zone pads + deep carved river."""
    # Base valley floor undulation + smooth multi-octave micro-relief
    relief = fbm_organic(x, y)
    h = 2.05 + 0.72 * relief

    # 1. Central Acropolis flat-topped mesa centered at (4.8, 22.0), top z = 9.8
    ang = math.atan2(y - ACROPOLIS_CY, x - ACROPOLIS_CX)
    wobble = 1.0 + 0.055 * math.sin(3.0 * ang + 0.4) + 0.035 * math.cos(5.0 * ang - 0.6)
    dx_p = (x - ACROPOLIS_CX) / (15.2 * wobble)
    dy_p = (y - ACROPOLIS_CY) / (9.6 * wobble)
    r_top = math.hypot(dx_p, dy_p)
    plateau_top = ACROPOLIS_Z * (1.0 - smoothstep(0.76, 1.12, r_top))

    # Lower front terrace bench for Acropolis town & winding approach road
    dx_b = (x - 1.5) / 16.8
    dy_b = (y - 12.8) / 9.0
    r_bench = math.hypot(dx_b, dy_b)
    plateau_bench = 5.65 * (1.0 - smoothstep(0.72, 1.12, r_bench))

    h = smax(h, plateau_top, k=1.4)
    h = smax(h, plateau_bench, k=1.5)

    # 2. Left-upper Limestone Quarry cliff ridge (x ~ -24..-14, y ~ 7..28)
    dx_q = (x + 25.5) / 15.0
    dy_q = (y - 17.5) / 14.5
    r_q = math.hypot(dx_q, dy_q)
    quarry_mass = (13.4 + 0.9 * relief) * (1.0 - smoothstep(0.55, 1.18, r_q))
    # Subtle stepped quarry shelf at (-19.5, 14.5) around z = 9.8
    q_shelf_m = _pad_mask(x, y, -23.5, -15.5, 9.5, 18.5, feather=3.5)
    h = smax(h, quarry_mass, k=2.2)

    # 3. Left canyon ridge framing left edge & rising gently behind left harbor/foundry
    left_env = smoothstep(-10.5, -27.0, x) * (1.0 - 0.30 * smoothstep(20.0, 48.0, y))
    left_ridge = (9.6 + 1.3 * math.sin(y * 0.13 + 0.6) + 0.65 * relief) * left_env
    h = smax(h, left_ridge, k=2.0)

    # 4. Right hillside canyon slopes & open sunlit facing agricultural terraces (Farm zone)
    rx, rw = river_info(y)
    dist_right = x - (rx + rw)
    if dist_right > -1.0:
        r_rise = smoothstep(0.6, 20.0, dist_right)
        # Keep front-right foreground ridge lower (y < -12) so the farm terraces face Cam_L2 openly!
        y_amphitheater = 0.56 + 0.54 * smoothstep(-24.0, 12.0, y)
        farm_slope = (10.6 + 0.95 * math.sin(y * 0.11 - 0.4) + 0.55 * relief) * r_rise * y_amphitheater
        h = smax(h, farm_slope, k=2.2)

    # 5. Softly damp micro-relief and level the engineered flat building terraces
    # (a) Quarry lower work shelf
    h = h * (1.0 - 0.70 * q_shelf_m) + (9.6 + 0.15 * relief) * (0.70 * q_shelf_m)

    # (b) Industry / Bronze Foundry flat river terrace (x in [-23, -12.8], y in [-7.5, 4.0], z = 4.6)
    ind_m = _pad_mask(x, y, -22.5, -13.0, -7.2, 3.8, feather=3.2)
    h = h * (1.0 - ind_m) + 4.60 * ind_m

    # (c) Acropolis flat summit cap (eliminates micro-relief wobble under temple/palisade)
    acr_flat = 1.0 - smoothstep(0.58, 0.78, r_top)
    h = h * (1.0 - acr_flat) + ACROPOLIS_Z * acr_flat

    # (d) Left-bank harbor apron (x in [-14.5, -8.8], y in [-27.5, -12.0], z = 1.35)
    hq_l = _pad_mask(x, y, -14.2, -9.0, -26.8, -12.2, feather=2.4)
    h = h * (1.0 - hq_l) + 1.35 * hq_l

    # (e) Right-bank opposite harbor apron (x in [7.8, 14.2], y in [-22.5, -11.5], z = 1.45)
    hq_r = _pad_mask(x, y, 8.2, 13.8, -22.0, -11.8, feather=2.4)
    h = h * (1.0 - hq_r) + 1.45 * hq_r

    # 6. Gently slope north edge down behind y > 54 so Plane 1 Distant Mountains seamlessly take over
    back_fade = smoothstep(52.0, 66.0, y)
    h = h * (1.0 - 0.55 * back_fade) + 2.5 * (0.55 * back_fade)

    # 7. Carve sweeping S-curve river channel cleanly down to z = -2.2 (ZERO pinholes guaranteed!)
    dist_r = abs(x - rx)
    if dist_r < rw + 6.8:
        # Smooth monotonic underwater channel profile:
        #   dist_r <= rw - 0.4  -> z = -2.20 (deep riverbed, terrain strictly submerged!)
        #   dist_r in [rw-0.4, rw+0.8] -> smooth crossing through z=0.0 at dist_r ~ rw + 0.15
        #   dist_r in [rw+0.8, rw+6.8] -> smooth bank blend into canyon terrain
        bed_blend = 1.0 - smoothstep(rw - 0.5, rw + 2.4, dist_r)
        bank_blend = 1.0 - smoothstep(rw + 0.2, rw + 6.5, dist_r)
        # First soften steep banks near water edge
        h_bank = h * (1.0 - 0.65 * bank_blend) + 1.35 * (0.65 * bank_blend)
        # Then cleanly carve submerged bed down to -2.2
        h = h_bank * (1.0 - bed_blend) + (-2.20) * bed_blend

    return h


# ---------------------------------------------------------------------------
# Whitebox Clay Material Factory (Soft Overcast Diffuse + Subtle Shader AO)
# ---------------------------------------------------------------------------
def make_clay_mat(name, hex_rgb, roughness=0.90, ao_dist=3.2, ao_fac=0.50, spec=0.08):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    r, g, b = [int(hex_rgb[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    lin = tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in (r, g, b))

    n_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    n_bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
    n_bsdf.inputs["Roughness"].default_value = roughness
    n_bsdf.inputs["Specular IOR Level"].default_value = spec

    n_out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(n_bsdf.outputs["BSDF"], n_out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------------------
# Main World Builder Entry Point
# ---------------------------------------------------------------------------
def build_world(scene, spec):
    """Build the entire Bronze Land single-world scene and return `world_ctx`."""
    wb_cfg = spec.get("whiteboxSettings", {})
    ao_d = float(wb_cfg.get("aoDistance", 3.2))
    ao_f = float(wb_cfg.get("aoFactor", 0.50))

    # Distinct clean matte neutral-gray tonal values for overcast NB3 whitebox clay
    MAT = {
        "terrain":    make_clay_mat("ClayTerrain",   "#CACBC7", 0.94, ao_d, ao_f, 0.05),
        "far_mtn":    make_clay_mat("ClayFarMtn",    "#C3C7CC", 0.95, ao_d, 0.28, 0.04),
        "fg_frame":   make_clay_mat("ClayFgFrame",   "#B7BBB4", 0.94, ao_d, ao_f, 0.05),
        "water":      make_clay_mat("ClayWater",     "#7C8E9B", 0.34, 1.2,  0.18, 0.16),
        "tree":       make_clay_mat("ClayTree",      "#979F93", 0.92, 2.2,  0.48, 0.05),
        "stone":      make_clay_mat("ClayStone",     "#E5E2DC", 0.88, ao_d, ao_f, 0.08),
        "stone_dark": make_clay_mat("ClayStoneDark", "#CCC6BC", 0.90, ao_d, ao_f, 0.08),
        "roof":       make_clay_mat("ClayRoof",      "#BBB3A6", 0.88, ao_d, ao_f, 0.08),
        "wood":       make_clay_mat("ClayWood",      "#A49A8C", 0.90, ao_d, ao_f, 0.08),
        "gold_dome":  make_clay_mat("ClayGoldDome",  "#F0EBD8", 0.52, 2.0,  0.32, 0.24),
        "bronze":     make_clay_mat("ClayBronze",    "#878075", 0.62, 1.8,  0.45, 0.20),
        "cloth":      make_clay_mat("ClayCloth",     "#ECE9E0", 0.92, 2.0,  0.38, 0.05),
        "crop":       make_clay_mat("ClayCrop",      "#B4B9A6", 0.94, 2.0,  0.42, 0.04),
        "walk":       make_clay_mat("WalkSurfaceMat","#FF00FF", 1.00, 0.5,  0.00, 0.00),
    }

    # Collections controlling exact stage / state / prop visibility
    collections = {}
    def make_col(name):
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)
        collections[name] = col
        return col

    COL_ENV_MID   = make_col("Env_Midground")
    COL_ENV_FAR   = make_col("Env_FarMountains")
    COL_ENV_FG    = make_col("Env_FgFraming")
    COL_S0_ONLY   = make_col("Stage0_WildDetails")
    COL_S1_ALL    = make_col("Stage1_Early")
    COL_S2_CORE   = make_col("Stage2_Core")
    COL_SHIP_RIG  = make_col("Prop_ShipRigid")
    COL_SHIP_CL   = make_col("Prop_ShipCloth")
    COL_SHIP_PEN  = make_col("Prop_ShipPennant")
    COL_LANTERN   = make_col("Prop_HarborLantern")
    COL_WALK      = make_col("WalkSurfaces")

    # Metadata registries populated by geometry helpers
    object_id_map = {}   # obj.name -> int (0..19)
    zone_id_map = {}     # obj.name -> int (0..6)
    walk_surfaces = {}   # surface_key -> bpy.types.Object
    hazards = []         # list of hazard dicts
    anchors_l2 = {}      # anchor_key -> {"world": [x,y,z], "category": ..., "zone": ...}
    anchors_l3 = {}      # anchor_key -> {"world": [x,y,z], "category": ..., "zone": ...}
    diagnostic_boxes = {}

    def link_obj(obj, col, mat, obj_id, zone_id=0, smooth=False, terminator=False):
        col.objects.link(obj)
        if mat is not None:
            obj.data.materials.append(mat)
        obj.pass_index = int(obj_id)
        object_id_map[obj.name] = int(obj_id)
        zone_id_map[obj.name] = int(zone_id)
        if smooth and obj.type == 'MESH':
            for p in obj.data.polygons:
                p.use_smooth = True
        if terminator:
            obj.cycles.shadow_terminator_geometry_offset = 0.14
            obj.cycles.shadow_terminator_offset = 0.22
        return obj

    def add_box(name, center, size, col, mat, obj_id, zone_id=0, rot=(0.0, 0.0, 0.0), rot_z=None):
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.location = center
        obj.rotation_euler = (0.0, 0.0, rot_z) if rot_z is not None else rot
        return link_obj(obj, col, mat, obj_id, zone_id)

    def add_cyl(name, center, r1, depth, segs, col, mat, obj_id, zone_id=0,
                rot=(0.0, 0.0, 0.0), r2=None, smooth=True):
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=segs,
            radius1=r1, radius2=r1 if r2 is None else r2, depth=depth
        )
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.location = center
        obj.rotation_euler = rot
        return link_obj(obj, col, mat, obj_id, zone_id, smooth=smooth, terminator=smooth)

    def add_beam(name, p0, p1, radius, col, mat, obj_id, zone_id=0, segs=8):
        """Create a slender structural timber/stay cylinder cleanly spanning p0 -> p1."""
        v0, v1 = Vector(p0), Vector(p1)
        diff = v1 - v0
        length = diff.length
        if length < 1e-4:
            return None
        mid = (v0 + v1) * 0.5
        rot = diff.normalized().to_track_quat('Z', 'Y').to_euler()
        return add_cyl(name, mid, radius, length, segs, col, mat, obj_id, zone_id, rot=rot, smooth=False)

    def add_pitched_house(name, center, size, col, mat_wall, mat_roof, obj_id, zone_id, rot_z=0.0, skirt=1.8):
        w, d, h = size
        roof_h = min(w, d) * 0.40
        wall_h = h * 0.66
        total_wh = wall_h + skirt
        add_box(name + "_w", (center[0], center[1], center[2] + wall_h - total_wh * 0.5),
                (w, d, total_wh), col, mat_wall, obj_id, zone_id, rot_z=rot_z)
        mesh = bpy.data.meshes.new(name + "_r")
        bm = bmesh.new()
        ow, od = w * 0.56, d * 0.56
        vs = [bm.verts.new(p) for p in [
            (-ow, -od, 0.0), (ow, -od, 0.0), (ow, od, 0.0), (-ow, od, 0.0),
            (-ow, 0.0, roof_h), (ow, 0.0, roof_h),
        ]]
        for face in [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]:
            bm.faces.new([vs[k] for k in face])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name + "_r", mesh)
        obj.location = (center[0], center[1], center[2] + wall_h)
        obj.rotation_euler = (0.0, 0.0, rot_z)
        return link_obj(obj, col, mat_roof, obj_id, zone_id)

    def add_olive_tree(name, x, y, scale, col, obj_id, zone_id=0, rng=None, base_z=None):
        """Smooth sculpted Mediterranean olive tree (trunk + 3 organic high-subdiv foliage puffs)."""
        if rng is None:
            rng = random.Random(101)
        z = terrain_height(x, y) if base_z is None else base_z
        # Subtle trunk
        trunk_h = scale * 0.95
        add_cyl(name + "_trunk", (x, y, z + trunk_h * 0.45), scale * 0.14, trunk_h, 8,
                col, MAT["wood"], obj_id, zone_id, r2=scale * 0.09, smooth=True)
        # Merged smooth foliage crown (3 organic lobes, subdiv=3 -> zero jagged polygon shadows!)
        mesh = bpy.data.meshes.new(name + "_canopy")
        bm = bmesh.new()
        lobes = [
            (0.0, 0.0, scale * 0.85, scale * 1.12, scale * 1.02, scale * 0.66),
            (scale * 0.48, scale * 0.22, scale * 0.72, scale * 0.74, scale * 0.68, scale * 0.48),
            (-scale * 0.44, -scale * 0.18, scale * 0.75, scale * 0.72, scale * 0.64, scale * 0.46),
        ]
        for ox, oy, oz, sx, sy, sz in lobes:
            ret = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
            for v in ret["verts"]:
                co = v.co
                wob = 1.0 + 0.10 * math.sin(co.x * 3.1 + ox) * math.cos(co.y * 3.3 + oy)
                v.co = Vector((co.x * sx * wob + ox, co.y * sy * wob + oy, co.z * sz * wob + oz))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name + "_canopy", mesh)
        obj.location = (x, y, z + trunk_h * 0.35)
        obj.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 6.283))
        return link_obj(obj, col, MAT["tree"], obj_id, zone_id, smooth=True, terminator=True)

    def add_brazier(name, pos, col, zone_id, scale=1.0, register_hazard=True, views=("l2", "l3")):
        """Explicit bronze fire brazier on stone pedestal (ID=12) + hazard registration."""
        x, y, z = pos
        ped_h = 0.65 * scale
        add_box(name + "_ped", (x, y, z + ped_h * 0.5), (0.68 * scale, 0.68 * scale, ped_h),
                col, MAT["stone_dark"], 12, zone_id)
        add_cyl(name + "_bowl", (x, y, z + ped_h + 0.24 * scale),
                0.28 * scale, 0.42 * scale, 14, col, MAT["bronze"], 12, zone_id,
                r2=0.52 * scale, smooth=True)
        add_cyl(name + "_rim", (x, y, z + ped_h + 0.46 * scale),
                0.56 * scale, 0.09 * scale, 14, col, MAT["bronze"], 12, zone_id, smooth=True)
        flame_pos = [round(x, 3), round(y, 3), round(z + ped_h + 0.60 * scale, 3)]
        if register_hazard:
            hazards.append({
                "id": f"haz_{name}",
                "kind": "cylinder",
                "category": "brazier",
                "center": [round(x, 3), round(y, 3), round(z, 3)],
                "radius": round(0.72 * scale, 3),
                "zMin": round(z - 0.5, 3),
                "zMax": round(z + 2.2 * scale, 3),
                "views": list(views),
            })
        return flame_pos

    def add_barrel_cluster(name, center, col, zone_id, count=4, seed=1, views=("l2", "l3")):
        """Cluster of wooden barrels & terracotta amphorae (ID=14) + explicit HAZARD cylinder."""
        rng = random.Random(seed)
        cx, cy, cz = center
        offsets = [
            (0.0, 0.0, "barrel"),
            (0.46, 0.14, "barrel"),
            (-0.34, 0.36, "amphora"),
            (0.22, -0.42, "amphora"),
            (-0.42, -0.22, "barrel"),
        ][:count]
        for idx, (ox, oy, kind) in enumerate(offsets):
            px, py = cx + ox, cy + oy
            if kind == "barrel":
                add_cyl(f"{name}_b{idx}", (px, py, cz + 0.36), 0.20, 0.72, 12,
                        col, MAT["wood"], 14, zone_id, r2=0.18, smooth=True)
                add_cyl(f"{name}_bh{idx}", (px, py, cz + 0.36), 0.215, 0.30, 12,
                        col, MAT["bronze"], 14, zone_id, r2=0.215, smooth=True)
            else:
                # Tapered amphora body + narrow neck
                add_cyl(f"{name}_a{idx}", (px, py, cz + 0.28), 0.11, 0.56, 12,
                        col, MAT["roof"], 14, zone_id, r2=0.19, smooth=True)
                add_cyl(f"{name}_an{idx}", (px, py, cz + 0.62), 0.10, 0.20, 10,
                        col, MAT["roof"], 14, zone_id, r2=0.07, smooth=True)
        hazards.append({
            "id": f"haz_{name}",
            "kind": "cylinder",
            "category": "barrels_amphorae",
            "center": [round(cx, 3), round(cy, 3), round(cz, 3)],
            "radius": 0.78,
            "zMin": round(cz - 0.3, 3),
            "zMax": round(cz + 1.5, 3),
            "views": list(views),
        })

    def add_market_awning(name, center, size, col, zone_id, rot_z=0.0, views=("l2", "l3")):
        """Wooden market awning with 4 explicit corner timber posts (ID=14) + HAZARD per post."""
        cx, cy, cz = center
        w, d, h = size
        ca, sa = math.cos(rot_z), math.sin(rot_z)
        def loc_pt(lx, ly, lz):
            return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, cz + lz)
        # 4 corner timber posts (slightly taller in back for sloped canopy)
        corners = [
            (-w * 0.45, -d * 0.45, h * 0.86),
            ( w * 0.45, -d * 0.45, h * 0.86),
            ( w * 0.45,  d * 0.45, h * 1.04),
            (-w * 0.45,  d * 0.45, h * 1.04),
        ]
        for idx, (lx, ly, ph) in enumerate(corners):
            px, py, _ = loc_pt(lx, ly, 0.0)
            add_cyl(f"{name}_post{idx}", (px, py, cz + ph * 0.5), 0.08, ph, 8,
                    col, MAT["wood"], 14, zone_id, smooth=False)
            hazards.append({
                "id": f"haz_{name}_post{idx}",
                "kind": "cylinder",
                "category": "awning_post",
                "center": [round(px, 3), round(py, 3), round(cz, 3)],
                "radius": 0.36,
                "zMin": round(cz - 0.3, 3),
                "zMax": round(cz + ph, 3),
                "views": list(views),
            })
        # Cross rafters + sloped cloth canopy
        add_beam(name + "_beamF", loc_pt(-w * 0.48, -d * 0.45, h * 0.86),
                 loc_pt(w * 0.48, -d * 0.45, h * 0.86), 0.06, col, MAT["wood"], 14, zone_id)
        add_beam(name + "_beamB", loc_pt(-w * 0.48,  d * 0.45, h * 1.04),
                 loc_pt(w * 0.48,  d * 0.45, h * 1.04), 0.06, col, MAT["wood"], 14, zone_id)
        # Clean closed solid sloped cloth canopy (zero solidify normal artifacts!)
        mesh = bpy.data.meshes.new(name + "_canopy")
        bm = bmesh.new()
        nu, nv = 10, 6
        thick = 0.08
        top_g, bot_g = [], []
        for iv in range(nv):
            fv = iv / (nv - 1)
            ly = -d * 0.52 + fv * (d * 1.04)
            z_lin = h * (0.86 + 0.18 * fv)
            r_top, r_bot = [], []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = -w * 0.54 + fu * (w * 1.08)
                sag = -0.09 * math.sin(fu * math.pi) * math.sin(fv * math.pi)
                r_top.append(bm.verts.new(loc_pt(lx, ly, z_lin + sag + thick)))
                r_bot.append(bm.verts.new(loc_pt(lx, ly, z_lin + sag)))
            top_g.append(r_top)
            bot_g.append(r_bot)
        for iv in range(nv - 1):
            for iu in range(nu - 1):
                bm.faces.new((top_g[iv][iu], top_g[iv][iu + 1], top_g[iv + 1][iu + 1], top_g[iv + 1][iu]))
                bm.faces.new((bot_g[iv][iu], bot_g[iv + 1][iu], bot_g[iv + 1][iu + 1], bot_g[iv][iu + 1]))
        for iu in range(nu - 1):
            bm.faces.new((bot_g[0][iu], bot_g[0][iu + 1], top_g[0][iu + 1], top_g[0][iu]))
            bm.faces.new((top_g[-1][iu], top_g[-1][iu + 1], bot_g[-1][iu + 1], bot_g[-1][iu]))
        for iv in range(nv - 1):
            bm.faces.new((top_g[iv][0], top_g[iv + 1][0], bot_g[iv + 1][0], bot_g[iv][0]))
            bm.faces.new((bot_g[iv][-1], bot_g[iv + 1][-1], top_g[iv + 1][-1], top_g[iv][-1]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name + "_canopy", mesh)
        link_obj(obj, col, MAT["cloth"], 14, zone_id, smooth=False)

    # =========================================================================
    # 1. ENVIRONMENT: 260x260 Organic Terrain, Water Plane, Distant Mountains, FG Framing
    # =========================================================================
    def build_terrain_and_water():
        mesh = bpy.data.meshes.new("MidgroundTerrain")
        bm = bmesh.new()
        nx, ny = 260, 260
        x0, x1 = -72.0, 76.0
        y0, y1 = -56.0, 66.0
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
        obj = bpy.data.objects.new("MidgroundTerrain", mesh)
        link_obj(obj, COL_ENV_MID, MAT["terrain"], obj_id=1, zone_id=0, smooth=True, terminator=True)

        # Clean flat River Water plane at Z = 0.0 covering the canyon (strictly below terrain outside channel)
        wmesh = bpy.data.meshes.new("RiverWater")
        wbm = bmesh.new()
        bmesh.ops.create_grid(wbm, x_segments=8, y_segments=8, size=1.0)
        bmesh.ops.scale(wbm, vec=(68.0, 64.0, 1.0), verts=wbm.verts)
        wbm.to_mesh(wmesh)
        wbm.free()
        wobj = bpy.data.objects.new("RiverWater", wmesh)
        wobj.location = (6.0, 4.0, 0.0)
        link_obj(wobj, COL_ENV_MID, MAT["water"], obj_id=2, zone_id=0, smooth=False)

        # Separate Plane 1: Distant Mountain Horizon (ID=3, y in [58, 178])
        # Keeps top ~25-32% clean open sky in BOTH L2 and L3!
        mmesh = bpy.data.meshes.new("DistantMountains")
        mbm = bmesh.new()
        mnx, mny = 180, 64
        mx0, mx1 = -148.0, 158.0
        my0, my1 = 58.0, 178.0
        mverts = []
        for iy in range(mny):
            y = my0 + (my1 - my0) * iy / (mny - 1)
            env = smoothstep(58.0, 96.0, y) * (1.0 - 0.15 * smoothstep(155.0, 178.0, y))
            # Two layered Mediterranean mountain ridges (front ridge + taller far range)
            r_front = smoothstep(58.0, 84.0, y) * (1.0 - smoothstep(104.0, 130.0, y))
            r_back = smoothstep(92.0, 138.0, y)
            row = []
            for ix in range(mnx):
                x = mx0 + (mx1 - mx0) * ix / (mnx - 1)
                ridge1 = (10.5 + 3.4 * math.sin(x * 0.055 + 0.8) + 2.0 * math.cos(x * 0.11 - 0.4)) * r_front
                ridge2 = (16.0 + 4.8 * math.sin(x * 0.042 - 0.5) + 2.8 * math.cos(x * 0.088 + 1.1)
                          + 1.2 * fbm_organic(x * 0.35, y * 0.35)) * r_back
                # Wide valley saddle directly behind Acropolis so 100% of S1 scaffolding, crane jib,
                # and S2 Sun Dome silhouette crisply into PURE OPEN SKY (ID=0)!
                sky_saddle = 1.0 - 0.62 * math.exp(-((x - 16.0) / 42.0) ** 2)
                mz = smax(ridge1, ridge2, k=3.0) * sky_saddle * env
                row.append(mbm.verts.new((x, y, mz)))
            mverts.append(row)
        for iy in range(mny - 1):
            for ix in range(mnx - 1):
                mbm.faces.new((mverts[iy][ix], mverts[iy][ix + 1],
                               mverts[iy + 1][ix + 1], mverts[iy + 1][ix]))
        bmesh.ops.recalc_face_normals(mbm, faces=mbm.faces)
        mbm.to_mesh(mmesh)
        mbm.free()
        mobj = bpy.data.objects.new("DistantMountains", mmesh)
        link_obj(mobj, COL_ENV_FAR, MAT["far_mtn"], obj_id=3, zone_id=0, smooth=True, terminator=True)

        # Midground Mediterranean olive trees (strictly outside river, buildings, walk roads)
        rng = random.Random(42)
        mid_trees = [
            # Left canyon slopes & around foundry/quarry edges
            (-26.5, -24.0, 1.5), (-23.0, -15.5, 1.3), (-25.5, -3.0, 1.5),
            (-27.5,   6.0, 1.4), (-13.2,   5.8, 1.1), (-11.8, 14.5, 1.2),
            # Right canyon slopes & farm periphery (kept clear of facing farm terraces!)
            (16.5, -25.0, 1.4), (31.0, -14.5, 1.5), (34.5, -3.0, 1.5),
            (35.0,   7.5, 1.5), (30.5,  15.5, 1.4), (19.0, 22.0, 1.3),
            # Lower Acropolis hillside accent trees
            (-7.8,   9.5, 1.1), (13.8,   9.0, 1.1), (-5.5, 24.0, 1.2),
        ]
        for idx, (tx, ty, sc) in enumerate(mid_trees):
            tz = terrain_height(tx, ty)
            if tz < 1.2:
                continue
            add_olive_tree(f"MidOlive_{idx}", tx, ty, sc, COL_ENV_MID, obj_id=1, zone_id=0, rng=rng)

        # Plane 3: Foreground Framing Cliffs & Olive Trees (ID=4)
        # Positioned strictly between Cam_L2 (y=-59.5) and Cam_L3 (y=-29.8) at y in [-44, -35]
        # so they clearly frame L2 bottom-left & bottom-right corners while staying 100% behind Cam_L3!
        fg_rocks = [
            ("FgCliff_L1", (-27.0, -39.0, 8.6), (11.5, 8.5, 7.2),  0.22),
            ("FgCliff_L2", (-21.0, -42.5, 6.2), ( 8.5, 7.0, 5.2), -0.18),
            ("FgCliff_R1", ( 12.5, -42.0, 6.6), (10.5, 7.8, 5.8), -0.30),
            ("FgCliff_R2", ( 18.8, -38.0, 8.8), (11.0, 8.2, 7.0),  0.16),
        ]
        for rname, rloc, rscale, rrot in fg_rocks:
            rmesh = bpy.data.meshes.new(rname)
            rbm = bmesh.new()
            bmesh.ops.create_icosphere(rbm, subdivisions=3, radius=1.0)
            for v in rbm.verts:
                co = v.co
                wob = 1.0 + 0.14 * math.sin(co.x * 2.7 + rloc[0]) * math.cos(co.y * 2.9 + rloc[1])
                zv = co.z * (0.68 if co.z > 0 else 1.0)
                v.co = Vector((co.x * rscale[0] * 0.5 * wob, co.y * rscale[1] * 0.5 * wob, zv * rscale[2] * 0.5 * wob))
            bmesh.ops.recalc_face_normals(rbm, faces=rbm.faces)
            rbm.to_mesh(rmesh)
            rbm.free()
            robj = bpy.data.objects.new(rname, rmesh)
            robj.location = rloc
            robj.rotation_euler = (0.0, 0.0, rrot)
            link_obj(robj, COL_ENV_FG, MAT["fg_frame"], obj_id=4, zone_id=0, smooth=True, terminator=True)

        fg_trees = [
            (-24.2, -37.5, 2.5, 11.2),
            (-19.2, -41.0, 2.0,  8.0),
            ( 10.8, -40.5, 2.1,  8.5),
            ( 16.5, -36.8, 2.5, 11.2),
        ]
        for idx, (fx, fy, fsc, fz) in enumerate(fg_trees):
            add_olive_tree(f"FgOlive_{idx}", fx, fy, fsc, COL_ENV_FG, obj_id=4, zone_id=0, rng=rng, base_z=fz)

        # Stage 0 wild olive grove on the facing farm hillside (cleared when S1/S2 farms are built)
        s0_farm_olives = [
            (20.5, -9.0, 1.3), (25.5, -5.0, 1.4), (24.0, 0.5, 1.3), (28.0, 4.5, 1.4),
        ]
        for idx, (ox, oy, osc) in enumerate(s0_farm_olives):
            add_olive_tree(f"S0_FarmOlive_{idx}", ox, oy, osc, COL_S0_ONLY, obj_id=1, zone_id=0, rng=rng)

    # =========================================================================
    # 2. STAGE 1 (ALL 6 ZONES): Early Construction & Open-Lattice S1 Wonder
    # =========================================================================
    def build_stage1():
        # --- ZONE 1: QUARRY S1 (open-pit ledges, timber bracing, ladders, work shed) ---
        qx, qy = -19.5, 14.0
        qz = terrain_height(qx, qy)
        # Cut open-pit stone ledges into cliff face
        add_box("S1_QryLedge1", (qx - 1.2, qy + 2.2, qz + 1.0), (6.5, 3.0, 2.2), COL_S1_ALL, MAT["stone_dark"], 5, 1, rot_z=0.18)
        add_box("S1_QryLedge2", (qx - 2.2, qy + 4.4, qz + 2.6), (5.8, 2.6, 2.8), COL_S1_ALL, MAT["stone_dark"], 5, 1, rot_z=0.18)
        # Timber pit bracing A-frames + horizontal struts
        for idx, bx in enumerate((-2.0, 0.2, 2.4)):
            p_base = (qx + bx, qy + 0.4, qz)
            p_top  = (qx + bx, qy + 1.6, qz + 3.0)
            add_beam(f"S1_QryBraceA_{idx}", p_base, p_top, 0.10, COL_S1_ALL, MAT["wood"], 5, 1)
            add_beam(f"S1_QryBraceB_{idx}", (qx + bx, qy + 2.6, qz + 1.8), p_top, 0.10, COL_S1_ALL, MAT["wood"], 5, 1)
        add_beam("S1_QryStrut", (qx - 2.3, qy + 1.6, qz + 2.9), (qx + 2.7, qy + 1.6, qz + 2.9), 0.11, COL_S1_ALL, MAT["wood"], 5, 1)
        # Wooden ladder leaning on quarry face
        add_beam("S1_QryLadL", (qx + 1.2, qy - 0.2, qz), (qx + 1.2, qy + 1.1, qz + 2.4), 0.06, COL_S1_ALL, MAT["wood"], 5, 1)
        add_beam("S1_QryLadR", (qx + 1.8, qy - 0.2, qz), (qx + 1.8, qy + 1.1, qz + 2.4), 0.06, COL_S1_ALL, MAT["wood"], 5, 1)
        for rung in range(5):
            f = (rung + 0.5) / 5.0
            add_beam(f"S1_QryRung_{rung}",
                     (qx + 1.2, qy - 0.2 + 1.3 * f, qz + 2.4 * f),
                     (qx + 1.8, qy - 0.2 + 1.3 * f, qz + 2.4 * f), 0.04, COL_S1_ALL, MAT["wood"], 5, 1)
        # Quarry work shed
        add_pitched_house("S1_QryShed", (qx + 2.8, qy - 2.2, terrain_height(qx + 2.8, qy - 2.2)),
                          (3.0, 2.2, 2.1), COL_S1_ALL, MAT["wood"], MAT["roof"], 5, 1, rot_z=0.25)

        # --- ZONE 2: INDUSTRY S1 (mud-brick copper kiln, timber awning, charcoal pile) ---
        ix, iy, iz = -17.5, -2.0, 4.60
        # Domed mud-brick copper kiln
        add_cyl("S1_KilnBase", (ix - 1.4, iy + 0.8, iz + 0.9), 1.35, 1.8, 12, COL_S1_ALL, MAT["roof"], 6, 2, r2=0.85)
        add_cyl("S1_KilnFlue", (ix - 1.4, iy + 0.8, iz + 2.2), 0.48, 1.1, 10, COL_S1_ALL, MAT["stone_dark"], 6, 2, r2=0.35)
        # Open timber work awning
        for px in (-1.2, 1.2):
            for py in (-1.0, 1.0):
                add_cyl(f"S1_IndP_{px}_{py}", (ix + 2.0 + px, iy - 1.0 + py, iz + 1.05), 0.09, 2.1, 8, COL_S1_ALL, MAT["wood"], 6, 2, smooth=False)
        add_box("S1_IndAwningRoof", (ix + 2.0, iy - 1.0, iz + 2.15), (2.9, 2.4, 0.16), COL_S1_ALL, MAT["wood"], 6, 2, rot=(0.12, 0.0, 0.1))
        # Charcoal & copper ore mounds
        add_cyl("S1_CharcoalPile", (ix - 0.6, iy - 2.2, iz + 0.45), 1.15, 0.9, 12, COL_S1_ALL, MAT["bronze"], 6, 2, r2=0.15)
        add_cyl("S1_OreHeap", (ix - 2.6, iy - 1.4, iz + 0.40), 0.95, 0.8, 10, COL_S1_ALL, MAT["stone_dark"], 6, 2, r2=0.20)

        # --- ZONE 3: FARM S1 (plowed terraced strips, wooden fences, haystacks on facing right hillside!) ---
        farm_strips = [
            (20.5, -10.0, 7.2, 2.8, 0.42, -0.32),
            (24.5,  -5.5, 7.8, 2.9, 0.42, -0.26),
            (27.5,  -0.5, 7.6, 2.9, 0.42, -0.20),
            (28.0,   4.8, 7.2, 2.8, 0.42, -0.15),
        ]
        for idx, (fx, fy, fw, fd, fh, frot) in enumerate(farm_strips):
            fz = terrain_height(fx, fy)
            add_box(f"S1_Plow_{idx}", (fx, fy, fz + fh * 0.5 - 0.85), (fw, fd, fh + 1.7), COL_S1_ALL, MAT["crop"], 7, 3, rot_z=frot)
            ca, sa = math.cos(frot), math.sin(frot)
            p_l = (fx - fw * 0.46 * ca, fy - fw * 0.46 * sa, fz + 0.65)
            p_r = (fx + fw * 0.46 * ca, fy + fw * 0.46 * sa, fz + 0.65)
            add_beam(f"S1_FenceRail_{idx}", p_l, p_r, 0.07, COL_S1_ALL, MAT["wood"], 7, 3)
            for fp in (-0.45, 0.0, 0.45):
                px, py = fx + fw * fp * ca, fy + fw * fp * sa
                add_cyl(f"S1_FenceP_{idx}_{fp}", (px, py, terrain_height(px, py) + 0.45), 0.08, 0.95, 6, COL_S1_ALL, MAT["wood"], 7, 3, smooth=False)
        for idx, (hx, hy) in enumerate([(19.2, -7.2), (22.0, -3.5), (25.4, 1.8), (24.5, -8.5)]):
            hz = terrain_height(hx, hy)
            add_cyl(f"S1_Hay_{idx}", (hx, hy, hz + 0.78), 1.05, 1.55, 12, COL_S1_ALL, MAT["crop"], 7, 3, r2=0.18)
        add_pitched_house("S1_FarmBarn", (23.2, -1.8, terrain_height(23.2, -1.8)), (3.8, 2.7, 2.5), COL_S1_ALL, MAT["wood"], MAT["roof"], 7, 3, rot_z=-0.28)

        # --- ZONE 4: CENTER S1 (timber palisade ring strictly atop flat mesa + gate + longhouse + 6 thatched huts) ---
        cx, cy, z0 = ACROPOLIS_CX, ACROPOLIS_CY, ACROPOLIS_Z
        n_seg = 44
        rx_l, rx_r, ry = 10.6, 8.8, 6.6
        def pal_pt(a):
            ca_a = math.cos(a)
            rx_use = rx_r if ca_a >= 0 else rx_l
            return (cx + rx_use * ca_a, cy + ry * math.sin(a))

        for i in range(n_seg):
            a0 = 2.0 * math.pi * i / n_seg
            a1 = 2.0 * math.pi * (i + 1) / n_seg
            am = 0.5 * (a0 + a1)
            if abs((am - (2 * math.pi - 2.05) + math.pi) % (2 * math.pi) - math.pi) < 0.16:
                continue
            x0, y0 = pal_pt(a0)
            x1, y1 = pal_pt(a1)
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            seg_l = math.hypot(x1 - x0, y1 - y0) + 0.12
            ang = math.atan2(y1 - y0, x1 - x0)
            add_box(f"S1_Pal_{i}", (mx, my, z0 + 0.88),
                    (seg_l, 0.36, 1.85), COL_S1_ALL, MAT["wood"], 8, 4, rot_z=ang)
        gx, gy = pal_pt(-2.05)
        add_box("S1_GateLintel", (gx, gy, z0 + 2.25), (2.5, 0.55, 0.35), COL_S1_ALL, MAT["wood"], 8, 4, rot_z=-0.52)
        add_pitched_house("S1_BonfireLonghouse", (cx - 4.8, cy - 1.4, z0), (4.4, 2.7, 2.4), COL_S1_ALL, MAT["wood"], MAT["roof"], 8, 4, rot_z=0.14)
        # 6 thatched huts strictly inside summit palisade
        huts = [
            (cx - 7.4, cy + 1.6, 2.5, 1.9, 1.9,  0.20),
            (cx - 7.0, cy - 2.2, 2.4, 1.9, 1.8, -0.28),
            (cx - 1.4, cy - 4.0, 2.5, 2.0, 1.9,  0.12),
            (cx + 3.8, cy - 3.8, 2.5, 1.9, 1.9, -0.18),
            (cx + 6.4, cy - 0.6, 2.4, 1.9, 1.8,  0.32),
            (cx + 5.6, cy + 3.0, 2.5, 1.9, 1.9, -0.15),
        ]
        for idx, (hx, hy, hw, hd, hh, hr) in enumerate(huts):
            add_pitched_house(f"S1_Hut_{idx}", (hx, hy, z0),
                              (hw, hd, hh), COL_S1_ALL, MAT["wood"], MAT["roof"], 8, 4, rot_z=hr)

        # --- ZONE 5: WONDER_BRONZE S1 (under-construction stepped plinth + OPEN-LATTICE WOODEN SCAFFOLDING
        #             with explicit X-braces + WOODEN JIB CRANE — NO dome, NO roof, >35% open sky gaps!) ---
        wx, wy, wz = cx + 0.2, cy + 0.8, z0
        # Stepped stone plinth (foundation under construction)
        add_box("S1_WPlinth1", (wx, wy, wz + 0.85), (10.2, 6.4, 1.7), COL_S1_ALL, MAT["stone"], 9, 6)
        add_box("S1_WPlinth2", (wx, wy + 0.1, wz + 2.15), (7.4, 4.6, 1.0), COL_S1_ALL, MAT["stone_dark"], 9, 6)

        # Tall airy open-lattice wooden scaffolding rising cleanly into open sky!
        sc_z0 = wz + 2.65
        xs_sc = [wx - 4.2, wx - 1.4, wx + 1.4, wx + 4.2]
        ys_sc = [wy - 2.0, wy + 2.0]
        zs_sc = [sc_z0, sc_z0 + 2.35, sc_z0 + 4.70, sc_z0 + 6.90]
        r_pole = 0.13
        r_brace = 0.095
        for ix_s, px in enumerate(xs_sc):
            for iy_s, py in enumerate(ys_sc):
                add_beam(f"S1_ScPole_{ix_s}_{iy_s}", (px, py, sc_z0), (px, py, zs_sc[-1] + 0.5),
                         r_pole, COL_S1_ALL, MAT["wood"], 9, 6)
        for il, zl in enumerate(zs_sc[1:]):
            for iy_s, py in enumerate(ys_sc):
                add_beam(f"S1_ScLedgX_{il}_{iy_s}", (xs_sc[0] - 0.3, py, zl), (xs_sc[-1] + 0.3, py, zl),
                         r_brace, COL_S1_ALL, MAT["wood"], 9, 6)
            for ix_s, px in enumerate(xs_sc):
                add_beam(f"S1_ScLedgY_{il}_{ix_s}", (px, ys_sc[0] - 0.2, zl), (px, ys_sc[-1] + 0.2, zl),
                         r_brace, COL_S1_ALL, MAT["wood"], 9, 6)
        for il in range(len(zs_sc) - 1):
            za, zb = zs_sc[il], zs_sc[il + 1]
            for ib in range(len(xs_sc) - 1):
                xa, xb = xs_sc[ib], xs_sc[ib + 1]
                add_beam(f"S1_ScX1_{il}_{ib}", (xa, ys_sc[0], za), (xb, ys_sc[0], zb), r_brace, COL_S1_ALL, MAT["wood"], 9, 6)
                add_beam(f"S1_ScX2_{il}_{ib}", (xb, ys_sc[0], za), (xa, ys_sc[0], zb), r_brace, COL_S1_ALL, MAT["wood"], 9, 6)
            for ix_s in (0, len(xs_sc) - 1):
                px = xs_sc[ix_s]
                add_beam(f"S1_ScSide_{il}_{ix_s}", (px, ys_sc[0], za), (px, ys_sc[-1], zb), r_brace, COL_S1_ALL, MAT["wood"], 9, 6)
        add_box("S1_ScPlank1", (wx, ys_sc[0] + 0.45, zs_sc[1] + 0.08), (8.6, 0.72, 0.14), COL_S1_ALL, MAT["wood"], 9, 6)

        # Tall Wooden Construction Jib Crane rising out of top-right of scaffolding into open sky!
        cr_x, cr_y, cr_z0 = wx + 2.8, wy - 0.2, sc_z0
        cr_top = (cr_x, cr_y, sc_z0 + 9.2)
        jib_tip = (cr_x + 5.6, cr_y - 0.6, sc_z0 + 10.9)
        cwt_tip = (cr_x - 2.6, cr_y + 0.3, sc_z0 + 8.4)
        add_beam("S1_CraneMast", (cr_x, cr_y, cr_z0), cr_top, 0.17, COL_S1_ALL, MAT["wood"], 9, 6)
        add_beam("S1_CraneJib", (cr_x, cr_y, sc_z0 + 6.9), jib_tip, 0.14, COL_S1_ALL, MAT["wood"], 9, 6)
        add_beam("S1_CraneStayF", cr_top, jib_tip, 0.06, COL_S1_ALL, MAT["wood"], 9, 6)
        add_beam("S1_CraneCwtArm", (cr_x, cr_y, sc_z0 + 7.2), cwt_tip, 0.11, COL_S1_ALL, MAT["wood"], 9, 6)
        add_beam("S1_CraneStayB", cr_top, cwt_tip, 0.06, COL_S1_ALL, MAT["wood"], 9, 6)
        add_beam("S1_CraneRope", jib_tip, (jib_tip[0], jib_tip[1], sc_z0 + 5.6), 0.045, COL_S1_ALL, MAT["wood"], 9, 6)
        add_box("S1_CraneBlock", (jib_tip[0], jib_tip[1], sc_z0 + 5.15), (1.05, 0.85, 0.85), COL_S1_ALL, MAT["stone"], 9, 6)
        diagnostic_boxes["s1_scaffolding"] = {
            "min": [wx - 4.4, wy - 2.3, sc_z0 + 0.2],
            "max": [jib_tip[0] + 0.4, wy + 2.3, jib_tip[2] + 0.3],
        }

        # --- ZONE 6: RIVER S1 (low wooden footbridge on pilings + bank-anchored landing planks + 2 riverside huts) ---
        add_box("S1_Footbridge", (BRIDGE_CX, BRIDGE_CY, 1.55), (17.8, 1.65, 0.32), COL_S1_ALL, MAT["wood"], 10, 5, rot_z=BRIDGE_ROT)
        for bx in (-6.8, -3.4, 0.0, 3.4, 6.8):
            p1 = bpos(bx, -0.72, 0.45)
            p2 = bpos(bx,  0.72, 0.45)
            add_cyl(f"S1_FBP1_{bx}", p1, 0.16, 2.4, 8, COL_S1_ALL, MAT["wood"], 10, 5, smooth=False)
            add_cyl(f"S1_FBP2_{bx}", p2, 0.16, 2.4, 8, COL_S1_ALL, MAT["wood"], 10, 5, smooth=False)
        # Bank-anchored shallow timber landing planks on left bank with pilings underneath
        add_box("S1_Landing1", (-8.8, -20.0, 0.72), (5.4, 1.45, 0.20), COL_S1_ALL, MAT["wood"], 15, 5, rot_z=0.04)
        add_box("S1_Landing2", (-9.0, -23.6, 0.72), (4.6, 1.25, 0.20), COL_S1_ALL, MAT["wood"], 15, 5, rot_z=-0.04)
        for lx_p, ly_p in [(-6.4, -20.5), (-6.4, -19.5), (-7.0, -24.0), (-7.0, -23.2)]:
            add_cyl(f"S1_LandP_{lx_p}_{ly_p}", (lx_p, ly_p, 0.0), 0.12, 1.8, 8, COL_S1_ALL, MAT["wood"], 15, 5, smooth=False)
        # 2 modest riverside huts
        add_pitched_house("S1_RiverHutL", (-12.2, -18.5, terrain_height(-12.2, -18.5)),
                          (3.0, 2.3, 2.2), COL_S1_ALL, MAT["wood"], MAT["roof"], 13, 5, rot_z=0.08)
        add_pitched_house("S1_RiverHutR", (10.2, -16.2, terrain_height(10.2, -16.2)),
                          (2.9, 2.2, 2.1), COL_S1_ALL, MAT["wood"], MAT["roof"], 13, 5, rot_z=-0.16)

    # =========================================================================
    # 3. STAGE 2 (ALL 6 ZONES): Flagship Bronze Age Architecture + Unified L3 Harbor
    # =========================================================================
    def build_stage2_zones_1_to_5():
        # --- ZONE 1: QUARRY S2 (fortified stepped quarry terraces, wooden block crane, stacked ashlars, stone storehouse) ---
        qx, qy = -19.5, 14.0
        qz = terrain_height(qx, qy)
        add_box("S2_QryTer1", (qx - 0.5, qy + 0.5, qz + 0.9), (8.2, 4.4, 1.8), COL_S2_CORE, MAT["stone_dark"], 5, 1, rot_z=0.16)
        add_box("S2_QryTer2", (qx - 1.6, qy + 3.2, qz + 2.4), (7.4, 3.6, 2.6), COL_S2_CORE, MAT["stone"], 5, 1, rot_z=0.16)
        add_box("S2_QryTer3", (qx - 2.6, qy + 5.6, qz + 4.1), (6.2, 3.0, 2.8), COL_S2_CORE, MAT["stone_dark"], 5, 1, rot_z=0.16)
        # Wooden block crane on terrace 1
        qc_base = (qx + 0.2, qy - 0.6, qz + 1.8)
        qc_top  = (qx + 0.2, qy - 0.6, qz + 6.8)
        qc_tip  = (qx + 3.4, qy - 2.2, qz + 7.6)
        add_beam("S2_QryCraneMast", qc_base, qc_top, 0.16, COL_S2_CORE, MAT["wood"], 5, 1)
        add_beam("S2_QryCraneJib", (qx + 0.2, qy - 0.6, qz + 4.8), qc_tip, 0.13, COL_S2_CORE, MAT["wood"], 5, 1)
        add_beam("S2_QryCraneStay", qc_top, qc_tip, 0.055, COL_S2_CORE, MAT["wood"], 5, 1)
        add_beam("S2_QryCraneRope", qc_tip, (qc_tip[0], qc_tip[1], qz + 3.2), 0.04, COL_S2_CORE, MAT["wood"], 5, 1)
        add_box("S2_QryCraneStone", (qc_tip[0], qc_tip[1], qz + 2.75), (1.0, 0.85, 0.85), COL_S2_CORE, MAT["stone"], 5, 1)
        # Stacked cut ashlar blocks
        for bi, (bx, by, bz) in enumerate([(-2.8, -1.8, 0.45), (-1.7, -2.0, 0.45), (-2.2, -1.9, 1.30), (-0.5, -2.5, 0.45)]):
            add_box(f"S2_Ashlar_{bi}", (qx + bx, qy + by, qz + bz), (0.95, 0.80, 0.82), COL_S2_CORE, MAT["stone"], 5, 1, rot_z=0.16)
        # Stone storehouse
        add_pitched_house("S2_QryStorehouse", (qx + 3.4, qy - 2.6, terrain_height(qx + 3.4, qy - 2.6)),
                          (3.8, 2.7, 2.7), COL_S2_CORE, MAT["stone"], MAT["roof"], 5, 1, rot_z=0.22)
        anchors_l2["zone_quarry"] = {"world": [qx, qy, qz + 3.0], "category": "zone_hotspot", "zone": "quarry"}

        # --- ZONE 2: INDUSTRY S2 (3 distinct bronze smelting furnaces w/ domes & chimneys,
        #             flat anvil courtyard WALK_SURFACE, crucible shed, bellows pavilion) ---
        ix, iy, iz = -17.8, -2.0, 4.60
        # Paved stone foundry courtyard apron (supports WS_FoundryYard)
        add_box("S2_FoundryApron", (ix + 0.4, iy - 0.5, iz - 0.08), (9.6, 8.8, 0.24), COL_S2_CORE, MAT["stone_dark"], 6, 2)
        # 3 distinct bronze smelting furnaces arranged along the back-left arc of the terrace!
        furnaces = [
            ("furnace_1", ix - 3.0, iy + 2.4, 1.05),
            ("furnace_2", ix - 0.4, iy + 3.0, 1.15),
            ("furnace_3", ix + 2.2, iy + 2.2, 1.00),
        ]
        for fname, fx, fy, fsc in furnaces:
            # Stone plinth
            add_box(f"S2_{fname}_plinth", (fx, fy, iz + 0.55 * fsc), (2.2 * fsc, 2.0 * fsc, 1.1 * fsc),
                    COL_S2_CORE, MAT["stone_dark"], 6, 2)
            # Domed furnace belly
            add_cyl(f"S2_{fname}_belly", (fx, fy, iz + 1.55 * fsc), 0.96 * fsc, 1.3 * fsc, 14,
                    COL_S2_CORE, MAT["bronze"], 6, 2, r2=0.62 * fsc, smooth=True)
            # Tall tapered chimney stack
            chim_h = 2.6 * fsc
            add_cyl(f"S2_{fname}_chim", (fx, fy, iz + 2.1 * fsc + chim_h * 0.5), 0.44 * fsc, chim_h, 12,
                    COL_S2_CORE, MAT["stone"], 6, 2, r2=0.28 * fsc, smooth=True)
            # Furnace firebox hood facing south courtyard
            add_box(f"S2_{fname}_mouth", (fx, fy - 0.92 * fsc, iz + 0.72 * fsc), (0.78 * fsc, 0.42 * fsc, 0.72 * fsc),
                    COL_S2_CORE, MAT["bronze"], 6, 2)
            anchors_l2[f"{fname}_chimney"] = {
                "world": [round(fx, 3), round(fy, 3), round(iz + 2.1 * fsc + chim_h, 3)],
                "category": "chimney_smoke", "zone": "industry"
            }
            anchors_l2[f"{fname}_firebox"] = {
                "world": [round(fx, 3), round(fy - 1.12 * fsc, 3), round(iz + 0.65 * fsc, 3)],
                "category": "furnace_glow", "zone": "industry"
            }
            hazards.append({
                "id": f"haz_{fname}",
                "kind": "cylinder",
                "category": "furnace",
                "center": [round(fx, 3), round(fy, 3), iz],
                "radius": round(1.35 * fsc, 3),
                "zMin": iz - 0.4, "zMax": iz + 4.5,
                "views": ["l2"],
            })
        # Central bronze smithing anvil + quenching trough (south-west of courtyard, registered as hazard!)
        ax, ay = ix - 0.6, iy - 0.2
        add_box("S2_AnvilBlock", (ax, ay, iz + 0.35), (0.65, 0.55, 0.70), COL_S2_CORE, MAT["wood"], 6, 2)
        add_box("S2_AnvilTop", (ax, ay, iz + 0.80), (0.95, 0.38, 0.26), COL_S2_CORE, MAT["bronze"], 6, 2)
        hazards.append({
            "id": "haz_foundry_anvil",
            "kind": "cylinder", "category": "anvil",
            "center": [round(ax, 3), round(ay, 3), iz], "radius": 0.78,
            "zMin": iz - 0.3, "zMax": iz + 1.6, "views": ["l2"],
        })
        # Crucible shed (west side of courtyard)
        add_pitched_house("S2_CrucibleShed", (ix - 3.6, iy - 2.6, iz), (3.0, 2.4, 2.5), COL_S2_CORE, MAT["stone"], MAT["roof"], 6, 2, rot_z=0.12)
        # Bellows pavilion (east side of courtyard)
        add_box("S2_BellowsBase", (ix + 3.4, iy - 2.0, iz + 0.15), (2.6, 2.6, 0.3), COL_S2_CORE, MAT["stone_dark"], 6, 2)
        for bx in (-1.05, 1.05):
            for by in (-1.05, 1.05):
                add_cyl(f"S2_BelP_{bx}_{by}", (ix + 3.4 + bx, iy - 2.0 + by, iz + 1.25), 0.10, 2.2, 8, COL_S2_CORE, MAT["wood"], 6, 2, smooth=False)
        add_box("S2_BellowsRoof", (ix + 3.4, iy - 2.0, iz + 2.48), (3.1, 3.1, 0.32), COL_S2_CORE, MAT["roof"], 6, 2)
        anchors_l2["zone_industry"] = {"world": [ix, iy + 0.5, iz + 2.2], "category": "zone_hotspot", "zone": "industry"}

        # --- ZONE 3: FARM S2 (prominent stone-retaining irrigated terraces, arched stone aqueduct,
        #             2 domed granaries + farmhouses on facing sunlit right hillside!) ---
        terrace_specs = [
            (20.5, -10.2, 8.2, 3.2, 1.45, -0.32),
            (24.6,  -5.6, 8.8, 3.3, 1.55, -0.26),
            (27.6,  -0.6, 8.6, 3.3, 1.60, -0.20),
            (28.0,   4.8, 8.0, 3.1, 1.55, -0.15),
        ]
        for idx, (fx, fy, fw, fd, fh, frot) in enumerate(terrace_specs):
            fz = terrain_height(fx, fy)
            add_box(f"S2_FarmRet_{idx}", (fx, fy, fz + fh * 0.5 - 1.35), (fw, fd, fh + 2.7), COL_S2_CORE, MAT["stone_dark"], 7, 3, rot_z=frot)
            add_box(f"S2_FarmCrop_{idx}", (fx, fy, fz + fh * 0.58), (fw * 0.90, fd * 0.84, 0.24), COL_S2_CORE, MAT["crop"], 7, 3, rot_z=frot)
        # Raised arched stone aqueduct channel crossing the upper-right farm ridge!
        aq_pts = [(32.2, 6.2), (29.8, 1.0), (27.0, -4.0), (23.8, -8.8)]
        for idx in range(len(aq_pts) - 1):
            x0, y0 = aq_pts[idx]
            x1, y1 = aq_pts[idx + 1]
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            seg_l = math.hypot(x1 - x0, y1 - y0)
            ang = math.atan2(y1 - y0, x1 - x0)
            z_top = max(terrain_height(x0, y0), terrain_height(x1, y1)) + 2.75
            add_box(f"S2_AqChan_{idx}", (mx, my, z_top), (seg_l + 0.30, 0.78, 0.62), COL_S2_CORE, MAT["stone"], 7, 3, rot_z=ang)
            for frac in (0.14, 0.50, 0.86):
                px = x0 + (x1 - x0) * frac
                py = y0 + (y1 - y0) * frac
                pz = terrain_height(px, py)
                ph = max(2.2, z_top - pz + 1.2)
                add_box(f"S2_AqPier_{idx}_{frac:.2f}", (px, py, z_top - ph * 0.5 - 0.10), (0.68, 0.76, ph), COL_S2_CORE, MAT["stone_dark"], 7, 3, rot_z=ang)
        # 2 distinct domed stone granaries on prominent raised stone plinths + 2 farmhouses
        for gi, (gx, gy) in enumerate([(23.6, -2.0), (26.4, 1.4)]):
            gz = terrain_height(gx, gy) + 0.85
            add_box(f"S2_GranPlinth_{gi}", (gx, gy, gz - 1.1), (3.4, 3.4, 2.2), COL_S2_CORE, MAT["stone_dark"], 7, 3, rot_z=-0.22)
            add_cyl(f"S2_GranWall_{gi}", (gx, gy, gz + 1.40), 1.55, 2.8, 16, COL_S2_CORE, MAT["stone"], 7, 3, r2=1.38, smooth=True)
            dmesh = bpy.data.meshes.new(f"S2_GranDome_{gi}")
            dbm = bmesh.new()
            bmesh.ops.create_uvsphere(dbm, u_segments=18, v_segments=12, radius=1.42)
            dbm.to_mesh(dmesh)
            dbm.free()
            dobj = bpy.data.objects.new(f"S2_GranDome_{gi}", dmesh)
            dobj.location = (gx, gy, gz + 2.75)
            dobj.scale = (1.0, 1.0, 0.84)
            link_obj(dobj, COL_S2_CORE, MAT["roof"], 7, 3, smooth=True, terminator=True)
        add_pitched_house("S2_FarmHouse1", (19.6, -6.5, terrain_height(19.6, -6.5) + 0.4), (3.6, 2.6, 2.7), COL_S2_CORE, MAT["stone"], MAT["roof"], 7, 3, rot_z=-0.30)
        add_pitched_house("S2_FarmHouse2", (23.6,  3.8, terrain_height(23.6,  3.8) + 0.4), (3.4, 2.5, 2.6), COL_S2_CORE, MAT["stone"], MAT["roof"], 7, 3, rot_z=-0.18)
        anchors_l2["zone_farm"] = {"world": [24.2, -3.2, terrain_height(24.2, -3.2) + 2.6], "category": "zone_hotspot", "zone": "farm"}

        # --- ZONE 4: CENTER S2 (stone city walls with EXPLICIT CRENELLATED BATTLEMENTS strictly atop mesa,
        #             corner watchtowers, terraced town houses, broad approach stair/road) ---
        cx, cy, z0 = ACROPOLIS_CX, ACROPOLIS_CY, ACROPOLIS_Z
        wall_pts = [
            (cx - 11.2, cy - 4.4), (cx - 4.4, cy - 6.6), (cx + 4.2, cy - 6.6),
            (cx +  9.0, cy - 4.2), (cx + 9.4, cy + 1.4), (cx + 8.0, cy + 6.4),
            (cx -  9.6, cy + 6.4), (cx - 11.6, cy + 1.4),
        ]
        for i in range(len(wall_pts)):
            x1, y1 = wall_pts[i]
            x2, y2 = wall_pts[(i + 1) % len(wall_pts)]
            mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            seg_len = math.hypot(x2 - x1, y2 - y1)
            ang = math.atan2(y2 - y1, x2 - x1)
            mz = z0 - 0.15
            wall_h = 2.85
            add_box(f"S2_Wall_{i}", (mx, my, mz + wall_h * 0.45), (seg_len, 1.05, wall_h), COL_S2_CORE, MAT["stone"], 8, 4, rot_z=ang)
            n_merl = max(3, int(seg_len / 1.25))
            for k in range(n_merl):
                f = (k + 0.5) / n_merl
                bx = x1 + (x2 - x1) * f
                by = y1 + (y2 - y1) * f
                add_box(f"S2_WallMerl_{i}_{k}", (bx, by, mz + wall_h * 0.95 + 0.24),
                        (0.62, 1.12, 0.48), COL_S2_CORE, MAT["stone_dark"], 8, 4, rot_z=ang)
            tz = z0 - 0.15
            tw_h = 4.25
            add_box(f"S2_Tower_{i}", (x1, y1, tz + tw_h * 0.46), (1.95, 1.95, tw_h), COL_S2_CORE, MAT["stone"], 8, 4, rot_z=ang)
            for cx_m in (-0.68, 0.68):
                for cy_m in (-0.68, 0.68):
                    ca, sa = math.cos(ang), math.sin(ang)
                    wx_m = x1 + cx_m * ca - cy_m * sa
                    wy_m = y1 + cx_m * sa + cy_m * ca
                    add_box(f"S2_TowMerl_{i}_{cx_m}_{cy_m}", (wx_m, wy_m, tz + tw_h * 0.96 + 0.25),
                            (0.54, 0.54, 0.50), COL_S2_CORE, MAT["stone_dark"], 8, 4, rot_z=ang)

        # Terraced upper & lower town houses cascading down the Acropolis plateau & front bench
        town_blocks = [
            (cx - 7.8, cy - 2.0, 3.0, 2.4, 2.3,  0.05),
            (cx - 8.0, cy + 2.0, 2.9, 2.3, 2.4, -0.08),
            (cx + 6.4, cy - 1.8, 2.9, 2.3, 2.3, -0.05),
            (cx + 6.6, cy + 2.2, 2.8, 2.2, 2.3,  0.10),
            (cx - 4.8, cy - 4.6, 2.7, 2.1, 2.1,  0.10),
            (cx + 4.4, cy - 4.5, 2.7, 2.1, 2.1, -0.10),
            # Lower front bench houses (leaving clear corridor for Acropolis approach road!)
            (cx - 9.8, cy - 10.2, 2.9, 2.3, 2.2,  0.14),
            (cx - 6.2, cy - 10.8, 2.8, 2.2, 2.2,  0.05),
            (cx - 2.4, cy - 10.6, 2.9, 2.2, 2.1, -0.06),
            (cx + 1.8, cy - 10.2, 2.8, 2.2, 2.2,  0.08),
            (cx - 8.2, cy - 13.8, 2.6, 2.0, 2.0,  0.10),
            (cx - 4.2, cy - 14.0, 2.7, 2.1, 2.0, -0.04),
        ]
        for idx, (hx, hy, hw, hd, hh, hr) in enumerate(town_blocks):
            hz = terrain_height(hx, hy)
            add_pitched_house(f"S2_TownHouse_{idx}", (hx, hy, hz - 0.15), (hw, hd, hh * 1.15),
                              COL_S2_CORE, MAT["stone"], MAT["roof"] if idx % 2 == 0 else MAT["stone_dark"], 8, 4, rot_z=hr)

        # Broad stone approach road / stepped stair slab curving across the front lower bench
        road_ctrl = [(-6.5, 3.2), (-3.0, 4.0), (0.8, 4.9), (4.6, 6.2), (8.2, 8.2), (10.6, 10.8)]
        for i in range(len(road_ctrl) - 1):
            x0, y0 = road_ctrl[i]
            x1, y1 = road_ctrl[i + 1]
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            sl = math.hypot(x1 - x0, y1 - y0) + 0.5
            ang = math.atan2(y1 - y0, x1 - x0)
            z_mid = 0.5 * (terrain_height(x0, y0) + terrain_height(x1, y1))
            dz = terrain_height(x1, y1) - terrain_height(x0, y0)
            pitch = -math.atan2(dz, max(sl, 0.1))
            add_box(f"S2_AcrRoadSlab_{i}", (mx, my, z_mid + 0.08), (sl, 2.3, 0.45),
                    COL_S2_CORE, MAT["stone_dark"], 8, 4, rot=(0.0, pitch, ang))
        anchors_l2["zone_center"] = {"world": [cx - 3.5, cy - 6.0, z0 + 2.5], "category": "zone_hotspot", "zone": "center"}

        # --- ZONE 5: WONDER_BRONZE S2 (Grand Sun Temple: Golden Sun Dome, 6-col portico, cella,
        #             cornice, grand stairs, 2 explicit flanking bronze fire braziers ID=12) ---
        wx, wy = cx + 0.2, cy + 0.6
        add_box("S2_TPlinth1", (wx, wy, z0 + 0.95), (12.4, 8.4, 1.9), COL_S2_CORE, MAT["stone"], 9, 6)
        add_box("S2_TPlinth2", (wx, wy + 0.3, z0 + 2.45), (8.8, 6.0, 1.4), COL_S2_CORE, MAT["stone"], 9, 6)
        # Stepped grand stairs
        for si in range(5):
            add_box(f"S2_TStair_{si}", (wx, wy - 3.0 - si * 0.45, z0 + 2.45 - si * 0.46),
                    (3.4, 0.65, 0.55), COL_S2_CORE, MAT["stone_dark"], 9, 6)
        t_base = z0 + 3.15
        add_box("S2_TCella", (wx, wy + 0.8, t_base + 1.55), (5.8, 3.8, 3.1), COL_S2_CORE, MAT["stone"], 9, 6)
        add_box("S2_TCornice", (wx, wy + 0.4, t_base + 3.30), (7.2, 5.4, 0.58), COL_S2_CORE, MAT["stone_dark"], 9, 6)
        # 6-column portico
        for ci, col_x in enumerate((-2.70, -1.62, -0.54, 0.54, 1.62, 2.70)):
            add_cyl(f"S2_TCol_{ci}", (wx + col_x, wy - 1.55, t_base + 1.55),
                    0.22, 3.1, 12, COL_S2_CORE, MAT["stone"], 9, 6, r2=0.19, smooth=True)
        # Drum + Explicit Golden Sun Dome crowning the Acropolis!
        add_cyl("S2_TDomeDrum", (wx, wy + 0.5, t_base + 3.82), 2.38, 0.65, 24, COL_S2_CORE, MAT["stone"], 9, 6, smooth=True)
        dmesh = bpy.data.meshes.new("S2_SunDome")
        dbm = bmesh.new()
        bmesh.ops.create_uvsphere(dbm, u_segments=28, v_segments=16, radius=2.28)
        dbm.to_mesh(dmesh)
        dbm.free()
        dobj = bpy.data.objects.new("S2_SunDome", dmesh)
        dobj.location = (wx, wy + 0.5, t_base + 4.10)
        dobj.scale = (1.0, 1.0, 0.90)
        link_obj(dobj, COL_S2_CORE, MAT["gold_dome"], 9, 6, smooth=True, terminator=True)
        add_cyl("S2_SunFinial", (wx, wy + 0.5, t_base + 6.32), 0.16, 0.62, 10, COL_S2_CORE, MAT["gold_dome"], 9, 6, r2=0.04, smooth=True)

        # 2 explicit flanking bronze fire braziers on pedestals (ID=12!)
        for side, bx in (("left", -4.1), ("right", 4.1)):
            fpos = add_brazier(f"S2_TempleBrazier_{side}", (wx + bx, wy - 1.5, t_base + 0.0),
                               COL_S2_CORE, zone_id=6, scale=1.25, register_hazard=False, views=("l2", "l3"))
            anchors_l2[f"temple_brazier_{side}"] = {"world": fpos, "category": "brazier_flame", "zone": "wonder_bronze"}
            anchors_l3[f"temple_brazier_{side}"] = {"world": fpos, "category": "brazier_flame", "zone": "wonder_bronze"}

        anchors_l2["zone_wonder_bronze"] = {"world": [wx, wy + 0.5, t_base + 4.5], "category": "zone_hotspot", "zone": "wonder_bronze"}
        anchors_l2["sun_dome_apex"] = {"world": [wx, wy + 0.5, t_base + 6.5], "category": "landmark", "zone": "wonder_bronze"}
        anchors_l3["sun_dome_apex"] = {"world": [wx, wy + 0.5, t_base + 6.5], "category": "landmark", "zone": "wonder_bronze"}

    # =========================================================================
    # 4. ZONE 6 (RIVER S2): 3-Arch Stone Bridge, Left & Right Quays, Pier, Props
    # =========================================================================
    def build_stage2_river_and_harbor():
        hw = BRIDGE_W * 0.5
        arch_r = 2.15
        spring_z = 1.35
        arch_xs = (-5.6, 0.0, 5.6)

        # --- Grand 3-Arch Stone Bridge Body (ID=10) ---
        mesh = bpy.data.meshes.new("S2_BridgeBody")
        bm = bmesh.new()
        n_arc = 22

        def add_quad_prism(xa, zba, zta, xb, zbb, ztb):
            pts = [
                (xa, -hw, zba), (xb, -hw, zbb), (xb, -hw, ztb), (xa, -hw, zta),
                (xa,  hw, zba), (xb,  hw, zbb), (xb,  hw, ztb), (xa,  hw, zta),
            ]
            vs = [bm.verts.new(p) for p in pts]
            for f in [(0, 1, 2, 3), (5, 4, 7, 6), (0, 4, 5, 1), (3, 2, 6, 7), (1, 5, 6, 2), (4, 0, 3, 7)]:
                bm.faces.new([vs[k] for k in f])

        boundaries = [-BRIDGE_SPAN * 0.5]
        for ax in arch_xs:
            boundaries.extend([ax - arch_r, ax + arch_r])
        boundaries.append(BRIDGE_SPAN * 0.5)

        for seg_i in range(len(boundaries) - 1):
            xa, xb = boundaries[seg_i], boundaries[seg_i + 1]
            if seg_i % 2 == 0:
                add_quad_prism(xa, -2.4, bridge_top_z(xa), xb, -2.4, bridge_top_z(xb))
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
        b_obj.location = (BRIDGE_CX, BRIDGE_CY, 0.0)
        b_obj.rotation_euler = (0.0, 0.0, BRIDGE_ROT)
        link_obj(b_obj, COL_S2_CORE, MAT["stone"], obj_id=10, zone_id=5)

        # Complete Continuous Front (ID=11 occluder) AND Back (ID=10) Stone Parapets
        # following the exact bridge crown hump + EXPLICIT CRENELLATED CAPSTONES!
        def build_parapet(par_name, ly_center, par_thick, obj_id):
            pmesh = bpy.data.meshes.new(par_name)
            pbm = bmesh.new()
            n_seg = 24
            x_min, x_max = -BRIDGE_SPAN * 0.5 - 0.6, BRIDGE_SPAN * 0.5 + 0.6
            hy = par_thick * 0.5
            for i in range(n_seg):
                xa = x_min + (x_max - x_min) * i / n_seg
                xb = x_min + (x_max - x_min) * (i + 1) / n_seg
                za0, zb0 = bridge_top_z(xa) - 0.05, bridge_top_z(xb) - 0.05
                za1, zb1 = bridge_top_z(xa) + 0.78, bridge_top_z(xb) + 0.78
                pts = [
                    (xa, ly_center - hy, za0), (xb, ly_center - hy, zb0),
                    (xb, ly_center - hy, zb1), (xa, ly_center - hy, za1),
                    (xa, ly_center + hy, za0), (xb, ly_center + hy, zb0),
                    (xb, ly_center + hy, zb1), (xa, ly_center + hy, za1),
                ]
                vs = [pbm.verts.new(p) for p in pts]
                for f in [(0, 1, 2, 3), (5, 4, 7, 6), (0, 4, 5, 1), (3, 2, 6, 7), (1, 5, 6, 2), (4, 0, 3, 7)]:
                    pbm.faces.new([vs[k] for k in f])
            bmesh.ops.remove_doubles(pbm, verts=pbm.verts, dist=0.002)
            bmesh.ops.recalc_face_normals(pbm, faces=pbm.faces)
            pbm.to_mesh(pmesh)
            pbm.free()
            pobj = bpy.data.objects.new(par_name, pmesh)
            pobj.location = (BRIDGE_CX, BRIDGE_CY, 0.0)
            pobj.rotation_euler = (0.0, 0.0, BRIDGE_ROT)
            link_obj(pobj, COL_S2_CORE, MAT["stone"], obj_id=obj_id, zone_id=5)

            # Explicit crenellated capstones / merlons along full parapet!
            n_caps = 15
            for k in range(n_caps):
                lx = x_min + 0.55 + (x_max - x_min - 1.1) * k / (n_caps - 1)
                # Leave clean room for the 2 central cutwater braziers on front parapet
                if obj_id == 11 and (abs(lx + 2.8) < 0.75 or abs(lx - 2.8) < 0.75):
                    continue
                cz = bridge_top_z(lx) + 0.78 + 0.14
                add_box(f"{par_name}_cap_{k}", bpos(lx, ly_center, cz),
                        (0.68, par_thick + 0.08, 0.28), COL_S2_CORE, MAT["stone_dark"],
                        obj_id=obj_id, zone_id=5, rot_z=BRIDGE_ROT)

        # Front parapet micro-offset 8mm forward (-hw + 0.172) to avoid coplanar Z-fighting with BridgeBody
        build_parapet("S2_BridgeParapet_FG", -hw + 0.172, 0.36, obj_id=11)
        build_parapet("S2_BridgeParapet_BG",  hw - 0.180, 0.36, obj_id=10)

        # 2 solid central cutwater piers (pointed upstream/downstream noses) + front pilasters (ID=11)
        # + explicit bronze fire braziers (ID=12, HAZARD) at cutwaters AND bridgeheads!
        for pi, px in enumerate((-2.8, 2.8)):
            # Pointed cutwater masonry base (ID=10)
            cmesh = bpy.data.meshes.new(f"S2_Cutwater_{pi}")
            cbm = bmesh.new()
            cw, cy_s, cy_t = 0.76, hw + 0.25, hw + 1.05
            z_bot, z_top = -2.4, 2.35
            poly_xy = [(-cw, -cy_s), (0.0, -cy_t), (cw, -cy_s), (cw, cy_s), (0.0, cy_t), (-cw, cy_s)]
            v_bot = [cbm.verts.new((x_, y_, z_bot)) for (x_, y_) in poly_xy]
            v_top = [cbm.verts.new((x_, y_, z_top)) for (x_, y_) in poly_xy]
            for k in range(6):
                kn = (k + 1) % 6
                cbm.faces.new((v_bot[k], v_bot[kn], v_top[kn], v_top[k]))
            cbm.faces.new(v_bot[::-1])
            cbm.faces.new(v_top)
            bmesh.ops.recalc_face_normals(cbm, faces=cbm.faces)
            cbm.to_mesh(cmesh)
            cbm.free()
            cobj = bpy.data.objects.new(f"S2_Cutwater_{pi}", cmesh)
            cobj.location = bpos(px, 0.0, 0.0)
            cobj.rotation_euler = (0.0, 0.0, BRIDGE_ROT)
            link_obj(cobj, COL_S2_CORE, MAT["stone_dark"], obj_id=10, zone_id=5)

            # Front vertical pilaster column (ID=11, occluder)
            ptop_z = bridge_top_z(px) + 0.78
            add_box(f"S2_CutPil_{pi}", bpos(px, -hw - 0.14, (2.2 + ptop_z) * 0.5),
                    (1.08, 0.54, ptop_z - 2.2), COL_S2_CORE, MAT["stone"], obj_id=11, zone_id=5, rot_z=BRIDGE_ROT)
            # Bronze fire brazier crowning the cutwater pilaster (ID=12, HAZARD!)
            b_world = bpos(px, -hw - 0.18, ptop_z)
            fpos = add_brazier(f"S2_BridgeBrazier_cut{pi}", b_world, COL_S2_CORE, zone_id=5, scale=0.92,
                               register_hazard=True, views=("l2", "l3"))
            anchors_l2[f"bridge_brazier_cut{pi}"] = {"world": fpos, "category": "brazier_flame", "zone": "river"}
            anchors_l3[f"bridge_brazier_cut{pi}"] = {"world": fpos, "category": "brazier_flame", "zone": "river"}

        # 2 Bridgehead bronze fire braziers flanking left & right bridge entrances (ID=12, HAZARD!)
        for side, px in (("left", -8.9), ("right", 8.9)):
            ptop_z = bridge_top_z(px) + 0.78
            add_box(f"S2_BrHeadPier_{side}", bpos(px, -hw - 0.06, ptop_z - 1.5),
                    (1.02, 0.66, 3.0), COL_S2_CORE, MAT["stone_dark"], obj_id=11, zone_id=5, rot_z=BRIDGE_ROT)
            fpos = add_brazier(f"S2_BridgeBrazier_{side}", bpos(px, -hw - 0.06, ptop_z),
                               COL_S2_CORE, zone_id=5, scale=0.84, register_hazard=True, views=("l2", "l3"))
            anchors_l2[f"bridge_brazier_{side}"] = {"world": fpos, "category": "brazier_flame", "zone": "river"}
            anchors_l3[f"bridge_brazier_{side}"] = {"world": fpos, "category": "brazier_flame", "zone": "river"}

        # Left & right stone abutment ramps blending cleanly into canyon banks (ID=10)
        add_box("S2_AbutL", bpos(-BRIDGE_SPAN * 0.5 - 2.1, 0.0, 2.0), (4.6, BRIDGE_W + 1.4, 4.9), COL_S2_CORE, MAT["stone"], 10, 5, rot_z=BRIDGE_ROT)
        add_box("S2_AbutR", bpos( BRIDGE_SPAN * 0.5 + 2.1, 0.0, 2.0), (4.6, BRIDGE_W + 1.4, 4.9), COL_S2_CORE, MAT["stone"], 10, 5, rot_z=BRIDGE_ROT)

        anchors_l2["bridge_center"] = {"world": list(bpos(0.0, 0.0, bridge_top_z(0.0))), "category": "ref", "zone": "river"}
        anchors_l3["bridge_center"] = {"world": list(bpos(0.0, 0.0, bridge_top_z(0.0))), "category": "ref", "zone": "river"}
        anchors_l2["zone_river"] = {"world": list(bpos(0.0, -2.5, bridge_top_z(0.0) + 0.5)), "category": "zone_hotspot", "zone": "river"}

        # --- LEFT-BANK STONE QUAY, WAREHOUSES, MARKET AWNING, BARRELS & FOREGROUND WOODEN PIER ---
        # Lower stone quay apron (x in [-11.4, -8.3], y in [-25.8, -12.6], z_top = 1.55)
        add_box("S2_QuayLowerL", (-9.85, -19.2, 0.25), (3.1, 13.2, 2.60), COL_S2_CORE, MAT["stone"], 13, 5)
        # Upper stone quay terrace (x in [-14.4, -10.8], y in [-25.0, -12.6], z_top = 2.45)
        add_box("S2_QuayUpperL", (-12.6, -18.8, 0.75), (3.6, 12.4, 3.40), COL_S2_CORE, MAT["stone_dark"], 13, 5)
        # Solid masonry stone steps between upper (z=2.45) & lower quay (z=1.55) — non-overlapping X, zero Z-fighting!
        for si in range(3):
            step_top = 2.25 - si * 0.28
            step_h = step_top - 1.35
            add_box(f"S2_QuayStepL_{si}", (-10.66 + si * 0.28, -21.2, 1.35 + step_h * 0.5),
                    (0.28, 2.20 - si * 0.004, step_h), COL_S2_CORE, MAT["stone"], 13, 5)
        # Left-bank stone warehouses (behind x = -12.8 -> clear of dockUpper walk path at x ~ -11.6!)
        add_pitched_house("S2_WH_L1", (-14.1, -15.2, 2.45), (3.2, 4.2, 3.0), COL_S2_CORE, MAT["stone"], MAT["roof"], 13, 5, rot_z=0.04)
        add_pitched_house("S2_WH_L2", (-14.2, -21.4, 2.45), (3.2, 4.0, 2.8), COL_S2_CORE, MAT["stone"], MAT["roof"], 13, 5, rot_z=-0.03)
        hazards.append({
            "id": "haz_wh_l1", "kind": "aabb", "category": "building_wall",
            "center": [-14.1, -15.2, 3.9], "halfExtents": [1.85, 2.25, 2.0],
            "zMin": 1.8, "zMax": 6.0, "views": ["l2", "l3"],
        })
        hazards.append({
            "id": "haz_wh_l2", "kind": "aabb", "category": "building_wall",
            "center": [-14.2, -21.4, 3.8], "halfExtents": [1.85, 2.15, 2.0],
            "zMin": 1.8, "zMax": 6.0, "views": ["l2", "l3"],
        })

        # Left-bank Wooden Market Awning with explicit 4 timber posts (ID=14) + Barrel/Amphora clusters (ID=14)
        add_market_awning("S2_AwningL", (-9.65, -15.8, 1.55), (2.2, 3.0, 2.35), COL_S2_CORE, zone_id=5, rot_z=0.04)
        add_barrel_cluster("S2_BarrelsL1", (-9.15, -18.2, 1.55), COL_S2_CORE, zone_id=5, count=5, seed=11)
        add_barrel_cluster("S2_BarrelsL2", (-9.85, -24.4, 1.55), COL_S2_CORE, zone_id=5, count=4, seed=12)

        # FOREGROUND WOODEN PIER DECK & EXPLICIT MOORING POSTS / PILINGS (ID=15 = ID_DOCK_FG!)
        # Jutting from left stone quay (-8.4) out to (-2.0) at y in [-23.4, -20.2], deck z_top = 1.15
        add_box("S2_PierDeck", (-5.2, -21.8, 1.02), (6.4, 3.2, 0.26), COL_S2_CORE, MAT["wood"], 15, 5)
        # Cross support stringers under deck
        for sy in (-23.1, -21.8, -20.5):
            add_box(f"S2_PierBeam_{sy}", (-5.2, sy, 0.80), (6.2, 0.22, 0.22), COL_S2_CORE, MAT["wood"], 15, 5)
        # Explicit tall mooring posts / pilings rising above deck (ID=15 + HAZARD cylinders!)
        for px in (-7.6, -5.1, -2.4):
            for py in (-23.2, -20.4):
                add_cyl(f"S2_MoorPost_{px}_{py}", (px, py, 0.35), 0.16, 3.10, 10,
                        COL_S2_CORE, MAT["wood"], 15, 5, smooth=True)
                hazards.append({
                    "id": f"haz_moor_{px}_{py}",
                    "kind": "cylinder", "category": "mooring_post",
                    "center": [px, py, 1.15], "radius": 0.44,
                    "zMin": 0.0, "zMax": 2.4, "views": ["l2", "l3"],
                })

        # --- RIGHT-BANK OPPOSITE STONE QUAY, AWNING, BARRELS, SMALL WOODEN JETTY & WAREHOUSES ---
        # Stone opposite quay (x in [7.8, 13.0], y in [-21.6, -11.6], z_top = 1.75)
        add_box("S2_QuayR", (10.4, -16.6, 0.35), (5.2, 10.0, 2.80), COL_S2_CORE, MAT["stone"], 13, 5)
        # Right-bank stone warehouses (backed at x >= 12.1 -> leaves wide open farQuay walk lane at x ~ 10.2..10.6!)
        add_pitched_house("S2_WH_R1", (12.8, -14.2, 1.75), (3.4, 3.6, 2.9), COL_S2_CORE, MAT["stone"], MAT["roof"], 13, 5, rot_z=-0.08)
        add_pitched_house("S2_WH_R2", (12.8, -19.2, 1.75), (3.2, 3.4, 2.6), COL_S2_CORE, MAT["stone"], MAT["roof"], 13, 5, rot_z=-0.12)
        hazards.append({
            "id": "haz_wh_r1", "kind": "aabb", "category": "building_wall",
            "center": [12.8, -14.2, 3.1], "halfExtents": [1.85, 1.95, 2.0],
            "zMin": 1.2, "zMax": 5.5, "views": ["l2", "l3"],
        })
        hazards.append({
            "id": "haz_wh_r2", "kind": "aabb", "category": "building_wall",
            "center": [12.8, -19.2, 3.0], "halfExtents": [1.75, 1.85, 2.0],
            "zMin": 1.2, "zMax": 5.5, "views": ["l2", "l3"],
        })
        # Right-bank Wooden Market Awning with explicit timber posts (ID=14) at front edge of right quay (x ~ 8.65)
        add_market_awning("S2_AwningR", (8.70, -15.3, 1.75), (1.75, 2.6, 2.25), COL_S2_CORE, zone_id=5, rot_z=-0.06)
        # Right-bank barrel & amphora cluster (ID=14) at front edge south of awning (x ~ 8.5, y ~ -17.5)
        add_barrel_cluster("S2_BarrelsR", (8.45, -17.55, 1.75), COL_S2_CORE, zone_id=5, count=4, seed=21)

        # Right-bank Small Wooden Jetty (ID=13) extending into harbor water at z_top = 0.95 (y in [-20.4, -18.4], x in [5.3, 8.0])
        add_box("S2_JettyRDeck", (6.65, -19.4, 0.84), (2.8, 2.0, 0.22), COL_S2_CORE, MAT["wood"], 13, 5)
        for jx in (5.5, 7.6):
            for jy in (-20.25, -18.55):
                add_cyl(f"S2_JettyRP_{jx}_{jy}", (jx, jy, 0.20), 0.12, 2.30, 8, COL_S2_CORE, MAT["wood"], 13, 5, smooth=True)
                hazards.append({
                    "id": f"haz_jettyR_{jx}_{jy}", "kind": "cylinder", "category": "mooring_post",
                    "center": [jx, jy, 0.95], "radius": 0.34,
                    "zMin": 0.0, "zMax": 2.0, "views": ["l2", "l3"],
                })

    # =========================================================================
    # 5. L3 SEPARATED PROPS: Ship Rigid (16), Ship Cloth (17), Ship Pennant (18), Lantern (19)
    # =========================================================================
    def build_l3_separated_props():
        # Moored Bronze-Age Merchant Ship in right-foreground harbor water
        gx, gy, gz, grot = 1.95, -20.0, 0.14, 0.68
        ca, sa = math.cos(grot), math.sin(grot)
        def spos(lx, ly, lz):
            return (gx + lx * ca - ly * sa, gy + lx * sa + ly * ca, gz + lz)

        # --- PART A: ship_rigid (ID=16) — Curved Hull, Prow/Stern, Straight Vertical Mast,
        #             Straight Horizontal Yardarm, Taut Straight Rigging Stays (NO sail, NO pennant!) ---
        hull_mesh = bpy.data.meshes.new("Prop_ShipHull")
        bm = bmesh.new()
        # (ly along keel, half-beam top, half-beam keel, z_keel, z_gunwale)
        ring_specs = [
            (-3.85, 0.09, 0.05,  1.25, 2.25),  # High curved sternpost tip
            (-3.25, 0.36, 0.14,  0.10, 1.38),
            (-2.30, 0.84, 0.44, -0.35, 1.02),
            (-1.10, 1.12, 0.68, -0.45, 0.90),
            ( 0.00, 1.18, 0.72, -0.46, 0.88),
            ( 1.15, 1.10, 0.64, -0.44, 0.92),
            ( 2.35, 0.78, 0.38, -0.32, 1.08),
            ( 3.25, 0.32, 0.12,  0.18, 1.48),
            ( 3.95, 0.09, 0.05,  1.45, 2.50),  # Upswept prow stempost tip
        ]
        rings = []
        for ly, hbt, hbk, zk, zg in ring_specs:
            pts = [
                (-hbt, ly, zg),
                (-hbt * 0.92, ly, 0.4 * zg + 0.6 * zk),
                (-hbk, ly, zk),
                ( hbk, ly, zk),
                ( hbt * 0.92, ly, 0.4 * zg + 0.6 * zk),
                ( hbt, ly, zg),
            ]
            rings.append([bm.verts.new(p) for p in pts])
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(len(r0)):
                kn = (k + 1) % len(r0)
                bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(hull_mesh)
        bm.free()
        hull_obj = bpy.data.objects.new("Prop_ShipHull", hull_mesh)
        hull_obj.location = (gx, gy, gz)
        hull_obj.rotation_euler = (0.0, 0.0, grot)
        link_obj(hull_obj, COL_SHIP_RIG, MAT["wood"], obj_id=16, zone_id=5, smooth=True, terminator=True)

        # Deck planking & cross thwarts strictly tucked inside curved hull walls + steering oar
        add_box("Prop_ShipDeck", spos(0.0, 0.0, 0.56), (1.50, 4.4, 0.14), COL_SHIP_RIG, MAT["wood"], 16, 5, rot_z=grot)
        for ty, tw in ((-1.5, 1.44), (-0.5, 1.92), (0.5, 1.92), (1.5, 1.44)):
            add_box(f"Prop_ShipThwart_{ty}", spos(0.0, ty, 0.84), (tw, 0.24, 0.12), COL_SHIP_RIG, MAT["wood"], 16, 5, rot_z=grot)
        add_beam("Prop_ShipRudder", spos(0.75, -2.5, 0.95), spos(1.15, -3.7, -0.35), 0.06, COL_SHIP_RIG, MAT["wood"], 16, 5)

        # Straight SOLID vertical wooden mast (z = 0.40 .. 5.25)
        mast_top_z = 5.25
        yard_z = 4.15
        yard_half = 2.15
        yard_yaw = 0.06  # Braced broadside to Cam_L3 for iconic full horizontal yardarm + billowing square sail!
        add_cyl("Prop_ShipMast", (gx, gy, gz + (0.40 + mast_top_z) * 0.5), 0.105, mast_top_z - 0.40, 12,
                COL_SHIP_RIG, MAT["wood"], 16, 5, r2=0.075, smooth=True)
        # Masthead cap collar
        add_cyl("Prop_ShipMastCap", (gx, gy, gz + mast_top_z - 0.06), 0.12, 0.16, 12,
                COL_SHIP_RIG, MAT["bronze"], 16, 5, smooth=True)

        # Straight SOLID horizontal wooden yardarm
        yca, ysa = math.cos(yard_yaw), math.sin(yard_yaw)
        yard_l = (gx - yard_half * yca, gy - yard_half * ysa, gz + yard_z)
        yard_r = (gx + yard_half * yca, gy + yard_half * ysa, gz + yard_z)
        yard_c = (gx, gy, gz + yard_z)
        add_beam("Prop_ShipYardarm", yard_l, yard_r, 0.072, COL_SHIP_RIG, MAT["wood"], 16, 5, segs=12)

        # Taut STRAIGHT rigging stays (forestay, backstay, shrouds, yard lifts)
        m_head = (gx, gy, gz + mast_top_z - 0.12)
        m_collar = (gx, gy, gz + yard_z + 0.72)
        add_beam("Prop_ShipForestay", m_head, spos(0.0,  3.55, 1.85), 0.022, COL_SHIP_RIG, MAT["wood"], 16, 5, segs=6)
        add_beam("Prop_ShipBackstay", m_head, spos(0.0, -3.45, 1.65), 0.022, COL_SHIP_RIG, MAT["wood"], 16, 5, segs=6)
        for sx in (-1.05, 1.05):
            for sy in (-0.45, 0.45):
                add_beam(f"Prop_ShipShroud_{sx}_{sy}", m_collar, spos(sx, sy, 0.88), 0.020, COL_SHIP_RIG, MAT["wood"], 16, 5, segs=6)
        add_beam("Prop_ShipLiftL", m_head, (gx - yard_half * 0.78 * yca, gy - yard_half * 0.78 * ysa, gz + yard_z), 0.018, COL_SHIP_RIG, MAT["wood"], 16, 5, segs=6)
        add_beam("Prop_ShipLiftR", m_head, (gx + yard_half * 0.78 * yca, gy + yard_half * 0.78 * ysa, gz + yard_z), 0.018, COL_SHIP_RIG, MAT["wood"], 16, 5, segs=6)

        # --- PART B: ship_cloth (ID=17) — Draped / Billowing Linen Sail Cloth beneath Yardarm (NO mast/hull!) ---
        smesh = bpy.data.meshes.new("Prop_ShipSailCloth")
        sbm = bmesh.new()
        nu, nv = 26, 18
        sail_w = yard_half * 1.84  # ~3.95m cleanly inside yardarm tips
        sail_h = 2.12
        # Yardarm local axes: u along yardarm (yca, ysa), normal pointing toward -Y (front camera breeze!)
        nx_s, ny_s = ysa, -yca
        thick_s = 0.045
        fgrid, bgrid = [], []
        for iv in range(nv):
            fv = iv / (nv - 1)  # 0 at top yardarm edge -> 1 at bottom billowing hem
            rf, rb = [], []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lu = (fu - 0.5) * sail_w * (1.0 - 0.05 * fv)
                belly = 0.56 * math.sin(fv * math.pi * 0.88) * (0.28 + 0.72 * math.sin(fu * math.pi))
                folds = 0.055 * math.sin(fu * math.pi * 7.0) * math.sin(fv * math.pi)
                dn = 0.09 + belly + folds
                arch_hem = 0.16 * math.sin(fu * math.pi) * (fv ** 2)
                px = gx + lu * yca + dn * nx_s
                py = gy + lu * ysa + dn * ny_s
                pz = gz + yard_z - 0.07 - fv * sail_h + arch_hem
                rf.append(sbm.verts.new((px + thick_s * nx_s, py + thick_s * ny_s, pz)))
                rb.append(sbm.verts.new((px, py, pz)))
            fgrid.append(rf)
            bgrid.append(rb)
        for iv in range(nv - 1):
            for iu in range(nu - 1):
                sbm.faces.new((fgrid[iv][iu], fgrid[iv][iu + 1], fgrid[iv + 1][iu + 1], fgrid[iv + 1][iu]))
                sbm.faces.new((bgrid[iv][iu], bgrid[iv + 1][iu], bgrid[iv + 1][iu + 1], bgrid[iv][iu + 1]))
        for iu in range(nu - 1):
            sbm.faces.new((bgrid[0][iu], bgrid[0][iu + 1], fgrid[0][iu + 1], fgrid[0][iu]))
            sbm.faces.new((fgrid[-1][iu], fgrid[-1][iu + 1], bgrid[-1][iu + 1], bgrid[-1][iu]))
        for iv in range(nv - 1):
            sbm.faces.new((fgrid[iv][0], fgrid[iv + 1][0], bgrid[iv + 1][0], bgrid[iv][0]))
            sbm.faces.new((bgrid[iv][-1], bgrid[iv + 1][-1], fgrid[iv + 1][-1], fgrid[iv][-1]))
        bmesh.ops.recalc_face_normals(sbm, faces=sbm.faces)
        sbm.to_mesh(smesh)
        sbm.free()
        sobj = bpy.data.objects.new("Prop_ShipSailCloth", smesh)
        link_obj(sobj, COL_SHIP_CL, MAT["cloth"], obj_id=17, zone_id=5, smooth=True, terminator=True)

        # --- PART C: ship_pennant (ID=18) — Flowing Bronze Silk Swallowtail Pennant at Masthead Tip! ---
        masthead_world = (gx, gy, gz + mast_top_z)
        pmesh = bpy.data.meshes.new("Prop_ShipPennant")
        pbm = bmesh.new()
        pnu, pnv = 22, 6
        pen_len = 2.05
        pen_h0 = 0.36
        pen_yaw = 0.14  # streams gracefully rightward (+X) in L3 camera view!
        pca, psa = math.cos(pen_yaw), math.sin(pen_yaw)
        pnx, pny = psa, -pca
        thick_p = 0.024
        pfgrid, pbgrid = [], []
        for iv in range(pnv):
            fv = iv / (pnv - 1) - 0.5
            rf, rb = [], []
            for iu in range(pnu):
                fu = iu / (pnu - 1)
                x_eff = fu * pen_len
                if fu > 0.74:
                    notch = (1.0 - min(1.0, abs(fv) / 0.38)) * 0.36 * ((fu - 0.74) / 0.26)
                    x_eff -= notch
                h_loc = pen_h0 * (1.0 - 0.40 * fu)
                wave_n = 0.14 * math.sin(fu * math.pi * 2.2) * fu
                droop_z = -0.10 * (fu ** 1.6) + 0.05 * math.sin(fu * math.pi * 2.0) * fu
                px = masthead_world[0] + x_eff * pca + wave_n * pnx
                py = masthead_world[1] + x_eff * psa + wave_n * pny
                pz = masthead_world[2] + fv * h_loc + droop_z
                rf.append(pbm.verts.new((px + thick_p * pnx, py + thick_p * pny, pz)))
                rb.append(pbm.verts.new((px, py, pz)))
            pfgrid.append(rf)
            pbgrid.append(rb)
        for iv in range(pnv - 1):
            for iu in range(pnu - 1):
                pbm.faces.new((pfgrid[iv][iu], pfgrid[iv][iu + 1], pfgrid[iv + 1][iu + 1], pfgrid[iv + 1][iu]))
                pbm.faces.new((pbgrid[iv][iu], pbgrid[iv + 1][iu], pbgrid[iv + 1][iu + 1], pbgrid[iv][iu + 1]))
        bmesh.ops.recalc_face_normals(pbm, faces=pbm.faces)
        pbm.to_mesh(pmesh)
        pbm.free()
        pobj = bpy.data.objects.new("Prop_ShipPennant", pmesh)
        link_obj(pobj, COL_SHIP_PEN, MAT["cloth"], obj_id=18, zone_id=5, smooth=True, terminator=True)

        pennant_tip_world = (
            masthead_world[0] + pen_len * pca,
            masthead_world[1] + pen_len * psa,
            masthead_world[2] - 0.10,
        )

        # --- PART D: harbor_lantern (ID=19) — Left-bank Timber Post + Hanging Bronze Lantern ---
        lx, ly, lz = -7.95, -23.10, 1.15
        post_h = 2.65
        # Chamfered timber lantern post + stone plinth collar
        add_box("Prop_LanternPlinth", (lx, ly, lz + 0.18), (0.42, 0.42, 0.36), COL_LANTERN, MAT["stone_dark"], 19, 5)
        add_box("Prop_LanternPost", (lx, ly, lz + post_h * 0.5), (0.20, 0.20, post_h), COL_LANTERN, MAT["wood"], 19, 5)
        # Overhanging timber arm + diagonal knee brace projecting slightly toward harbor/pier (+X/+Y)
        arm_tip = (lx + 0.82, ly + 0.22, lz + post_h - 0.12)
        add_beam("Prop_LanternArm", (lx - 0.12, ly - 0.03, lz + post_h - 0.12), arm_tip, 0.065, COL_LANTERN, MAT["wood"], 19, 5)
        add_beam("Prop_LanternBrace", (lx + 0.05, ly + 0.02, lz + post_h - 0.72),
                 (lx + 0.56, ly + 0.15, lz + post_h - 0.14), 0.048, COL_LANTERN, MAT["wood"], 19, 5)
        # Hanging bronze chain + hexagonal bronze lantern cage + domed cap
        lan_x, lan_y = arm_tip[0] - 0.06, arm_tip[1] - 0.02
        lan_z = arm_tip[2] - 0.46
        add_cyl("Prop_LanternChain", (lan_x, lan_y, arm_tip[2] - 0.14), 0.022, 0.28, 6, COL_LANTERN, MAT["bronze"], 19, 5, smooth=False)
        add_cyl("Prop_LanternCap", (lan_x, lan_y, lan_z + 0.22), 0.22, 0.16, 6, COL_LANTERN, MAT["bronze"], 19, 5, r2=0.05, smooth=False)
        add_cyl("Prop_LanternCore", (lan_x, lan_y, lan_z), 0.15, 0.32, 6, COL_LANTERN, MAT["gold_dome"], 19, 5, r2=0.17, smooth=False)
        add_cyl("Prop_LanternBase", (lan_x, lan_y, lan_z - 0.20), 0.16, 0.08, 6, COL_LANTERN, MAT["bronze"], 19, 5, r2=0.06, smooth=False)

        hazards.append({
            "id": "haz_harbor_lantern",
            "kind": "cylinder", "category": "lantern_post",
            "center": [lx, ly, lz], "radius": 0.52,
            "zMin": lz - 0.4, "zMax": lz + post_h + 0.3,
            "views": ["l2", "l3"],
        })

        # Export all Ship & Lantern 3D anchors cleanly for both L2 & L3
        prop_anchors = {
            "ship_pivot":          {"world": [round(gx, 3), round(gy, 3), round(gz, 3)], "category": "ship", "zone": "river"},
            "ship_waterline":      {"world": [round(gx, 3), round(gy, 3), 0.0], "category": "ship", "zone": "river"},
            "ship_masthead":       {"world": [round(c, 3) for c in masthead_world], "category": "ship", "zone": "river"},
            "ship_yard_center":    {"world": [round(c, 3) for c in yard_c], "category": "ship", "zone": "river"},
            "ship_yard_left":      {"world": [round(c, 3) for c in yard_l], "category": "ship", "zone": "river"},
            "ship_yard_right":     {"world": [round(c, 3) for c in yard_r], "category": "ship", "zone": "river"},
            "ship_pennant_tip":    {"world": [round(c, 3) for c in pennant_tip_world], "category": "ship", "zone": "river"},
            "lantern_pivot":       {"world": [round(lx, 3), round(ly, 3), round(lz, 3)], "category": "lantern", "zone": "river"},
            "harbor_lantern_glow": {"world": [round(lan_x, 3), round(lan_y, 3), round(lan_z, 3)], "category": "lantern_glow", "zone": "river"},
        }
        anchors_l3.update(prop_anchors)
        anchors_l2["harbor_lantern_glow"] = prop_anchors["harbor_lantern_glow"]
        anchors_l2["ship_waterline"] = prop_anchors["ship_waterline"]

    # =========================================================================
    # 6. DEDICATED WALK_SURFACE MESHES (Hidden from Renders, Exclusive Raycast Targets!)
    # =========================================================================
    def build_walk_surfaces():
        def register_ws(key, obj):
            obj.hide_render = True
            obj.hide_viewport = False
            walk_surfaces[key] = obj
            return obj

        def make_flat_ws(key, center, size_xy, z_top, rot_z=0.0):
            mesh = bpy.data.meshes.new(f"WS_{key}")
            bm = bmesh.new()
            w, d = size_xy
            vs = [bm.verts.new(p) for p in [(-w * 0.5, -d * 0.5, 0.0), (w * 0.5, -d * 0.5, 0.0),
                                            (w * 0.5, d * 0.5, 0.0), (-w * 0.5, d * 0.5, 0.0)]]
            bm.faces.new(vs)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(f"WS_{key}", mesh)
            obj.location = (center[0], center[1], z_top)
            obj.rotation_euler = (0.0, 0.0, rot_z)
            link_obj(obj, COL_WALK, MAT["walk"], obj_id=0, zone_id=0)
            return register_ws(key, obj)

        # 1. WS_BridgeRoad: exact humped roadway strip cleanly between front & back parapets
        bmesh_ws = bpy.data.meshes.new("WS_BridgeRoad")
        bm = bmesh.new()
        n_s = 36
        x_a, x_b = -BRIDGE_SPAN * 0.5 - 1.5, BRIDGE_SPAN * 0.5 + 1.5
        y_a, y_b = -1.15, 1.15
        rows = []
        for i in range(n_s + 1):
            lx = x_a + (x_b - x_a) * i / n_s
            lz = bridge_top_z(lx)
            rows.append([bm.verts.new(bpos(lx, y_a, lz)), bm.verts.new(bpos(lx, y_b, lz))])
        for i in range(n_s):
            bm.faces.new((rows[i][0], rows[i + 1][0], rows[i + 1][1], rows[i][1]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for f in bm.faces:
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
        bm.to_mesh(bmesh_ws)
        bm.free()
        obj_br = bpy.data.objects.new("WS_BridgeRoad", bmesh_ws)
        link_obj(obj_br, COL_WALK, MAT["walk"], obj_id=0, zone_id=0)
        register_ws("WS_BridgeRoad", obj_br)

        # 2. WS_AcropolisRoad: carved terraced approach road (level cross-section + upward +Z normals)
        amesh = bpy.data.meshes.new("WS_AcropolisRoad")
        abm = bmesh.new()
        acr_pts = [(-6.6, 3.1), (-4.2, 3.7), (-1.4, 4.4), (1.6, 5.2), (4.6, 6.2), (7.6, 7.8), (10.4, 10.4)]
        arows = []
        for i, (rx, ry) in enumerate(acr_pts):
            if i < len(acr_pts) - 1:
                tx, ty = acr_pts[i + 1][0] - rx, acr_pts[i + 1][1] - ry
            else:
                tx, ty = rx - acr_pts[i - 1][0], ry - acr_pts[i - 1][1]
            tl = math.hypot(tx, ty) + 1e-8
            nx, ny = -ty / tl, tx / tl
            p1 = (rx - nx * 1.4, ry - ny * 1.4)
            p2 = (rx + nx * 1.4, ry + ny * 1.4)
            z_road = terrain_height(rx, ry) + 0.25
            arows.append([
                abm.verts.new((p1[0], p1[1], z_road)),
                abm.verts.new((p2[0], p2[1], z_road)),
            ])
        for i in range(len(arows) - 1):
            abm.faces.new((arows[i][0], arows[i + 1][0], arows[i + 1][1], arows[i][1]))
        bmesh.ops.recalc_face_normals(abm, faces=abm.faces)
        for f in abm.faces:
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
        abm.to_mesh(amesh)
        abm.free()
        obj_ac = bpy.data.objects.new("WS_AcropolisRoad", amesh)
        link_obj(obj_ac, COL_WALK, MAT["walk"], obj_id=0, zone_id=0)
        register_ws("WS_AcropolisRoad", obj_ac)

        # 3. WS_FoundryYard: flat stone courtyard in front of the 3 bronze smelting furnaces
        make_flat_ws("WS_FoundryYard", (-17.4, -2.5), (8.6, 7.6), 4.64)

        # 4. WS_DockMain: foreground wooden pier walkable center lane (z_top = 1.15), overlapping WS_QuayLowerL seamlessly
        make_flat_ws("WS_DockMain", (-5.4, -21.8), (6.8, 2.2), 1.15)

        # 5. WS_DockUpper: left-bank elevated upper stone quay terrace (z_top = 2.45)
        make_flat_ws("WS_DockUpper", (-11.75, -18.8), (1.7, 11.4), 2.45)

        # 6. WS_QuayLowerL: left-bank lower quay transition strip (z_top = 1.55)
        make_flat_ws("WS_QuayLowerL", (-9.85, -19.2), (2.8, 12.6), 1.55)

        # 7. WS_FarQuay: right-bank main stone quay walkable corridor behind awning & barrels (z_top = 1.75)
        make_flat_ws("WS_FarQuay", (10.35, -16.6), (2.2, 9.4), 1.75)

        # 8. WS_FarQuayJetty: right-bank lower wooden jetty walkable deck (z_top = 0.95)
        make_flat_ws("WS_FarQuayJetty", (6.65, -19.4), (2.6, 1.5), 0.95)

    # =========================================================================
    # 7. ROUTE DEFINITIONS (L2: 4 routes, L3: 5 routes — exclusively raycast on WALK_SURFACE)
    # =========================================================================
    def build_routes():
        def bxy(lx, ly):
            p = bpos(lx, ly, 0.0)
            return [round(p[0], 3), round(p[1], 3)]

        routes_l2 = [
            {
                "id": "l2_bridge_road",
                "label": "3-Arch Stone Bridge Roadway",
                "zh": "三拱石桥通道",
                "color": "#FFD447",
                "occluderId": 11,
                "allowedWalkSurfaces": ["WS_BridgeRoad"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    bxy(-8.4, -0.35), bxy(-5.6, -0.35), bxy(-2.8, -0.35),
                    bxy( 0.0, -0.35), bxy( 2.8, -0.35), bxy( 5.6, -0.35), bxy( 8.4, -0.35),
                ],
            },
            {
                "id": "l2_acropolis_road",
                "label": "Acropolis Winding Approach Road",
                "zh": "卫城石阶盘道",
                "color": "#FF9844",
                "occluderId": 0,
                "allowedWalkSurfaces": ["WS_AcropolisRoad"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    [-6.0, 3.25], [-3.2, 3.95], [-0.2, 4.70],
                    [ 2.8, 5.55], [ 5.8, 6.80], [ 8.6, 8.65], [10.0, 10.05],
                ],
            },
            {
                "id": "l2_foundry_yard",
                "label": "Bronze Foundry Courtyard",
                "zh": "青铜铸造工坊院落",
                "color": "#FF6B4A",
                "occluderId": 0,
                "allowedWalkSurfaces": ["WS_FoundryYard"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    [-20.6, -2.20], [-19.8, -1.20], [-18.2, -1.00],
                    [-16.4, -1.50], [-15.4, -3.20], [-17.2, -4.20], [-19.6, -3.80],
                ],
            },
            {
                "id": "l2_harbor_quay",
                "label": "Left Harbor Quay & Wooden Pier",
                "zh": "左岸石码头与木栈桥",
                "color": "#4CE0AE",
                "occluderId": 0,
                "allowedWalkSurfaces": ["WS_QuayLowerL", "WS_DockMain"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    [-10.4, -18.8], [-10.3, -20.5], [-9.4, -21.8],
                    [-7.2, -21.8], [-5.0, -21.8], [-3.0, -21.8],
                ],
            },
        ]

        routes_l3 = [
            {
                "id": "dockMain",
                "label": "Foreground Wooden Pier",
                "zh": "前景木栈桥主道",
                "color": "#5CE0AE",
                "occluderId": 0,
                "allowedWalkSurfaces": ["WS_DockMain"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    [-7.4, -21.80], [-6.1, -21.78], [-4.8, -21.78], [-3.5, -21.80], [-2.5, -21.80],
                ],
            },
            {
                "id": "dockUpper",
                "label": "Left Upper Stone Quay Terrace",
                "zh": "左岸高台石码头",
                "color": "#64B5FF",
                "occluderId": 0,
                "allowedWalkSurfaces": ["WS_DockUpper"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    [-11.55, -22.6], [-11.55, -20.4], [-11.55, -18.2], [-11.55, -16.0], [-11.55, -13.8],
                ],
            },
            {
                "id": "bridgeRoad",
                "label": "3-Arch Bridge Roadway",
                "zh": "三拱石桥通道",
                "color": "#FFD447",
                "occluderId": 11,
                "allowedWalkSurfaces": ["WS_BridgeRoad"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    bxy(-8.2, -0.35), bxy(-5.4, -0.35), bxy(-2.6, -0.35),
                    bxy( 0.0, -0.35), bxy( 2.8, -0.35), bxy( 5.6, -0.35), bxy( 8.2, -0.35),
                ],
            },
            {
                "id": "farQuay",
                "label": "Right-Bank Main Stone Quay",
                "zh": "对岸主石码头",
                "color": "#FF9A4D",
                "occluderId": 14,
                "allowedWalkSurfaces": ["WS_FarQuay"],
                "samplesPerSeg": 10,
                "waypointsXY": [
                    [10.35, -20.6], [10.40, -18.6], [10.45, -16.6], [10.45, -14.6], [10.35, -12.6],
                ],
            },
            {
                "id": "farQuayJetty",
                "label": "Right-Bank Lower Wooden Jetty",
                "zh": "对岸下层木栈桥",
                "color": "#F071C8",
                "occluderId": 0,
                "allowedWalkSurfaces": ["WS_FarQuayJetty"],
                "samplesPerSeg": 8,
                "waypointsXY": [
                    [5.75, -19.40], [6.35, -19.40], [6.95, -19.40], [7.55, -19.40],
                ],
            },
        ]
        return {"l2": routes_l2, "l3": routes_l3}

    # =========================================================================
    # Build All World Geometry + Cameras + Visibility State Machine
    # =========================================================================
    build_terrain_and_water()
    build_stage1()
    build_stage2_zones_1_to_5()
    build_stage2_river_and_harbor()
    build_l3_separated_props()
    build_walk_surfaces()
    routes_by_view = build_routes()

    # Create unified cameras from spec
    cameras = {}
    for cam_key, cdef in spec["cameras"].items():
        cdata = bpy.data.cameras.new(cdef["name"])
        cdata.lens = float(cdef["lens"])
        cdata.clip_start = float(cdef.get("clipStart", 0.2))
        cdata.clip_end = float(cdef.get("clipEnd", 550.0))
        cobj = bpy.data.objects.new(cdef["name"], cdata)
        cobj.location = Vector(cdef["loc"])
        direction = Vector(cdef["target"]) - Vector(cdef["loc"])
        cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(cobj)
        cameras[cam_key] = cobj

    # Declarative collection visibility table per render state
    STATE_VISIBILITY = {
        "l2_s0":             {COL_ENV_MID, COL_ENV_FAR, COL_ENV_FG, COL_S0_ONLY},
        "l2_s0_nofg":        {COL_ENV_MID, COL_ENV_FAR, COL_S0_ONLY},
        "l2_s1":             {COL_ENV_MID, COL_ENV_FAR, COL_ENV_FG, COL_S1_ALL},
        "l2_s1_nofg":        {COL_ENV_MID, COL_ENV_FAR, COL_S1_ALL},
        "l2_s2":             {COL_ENV_MID, COL_ENV_FAR, COL_ENV_FG, COL_S2_CORE, COL_SHIP_RIG, COL_SHIP_CL, COL_SHIP_PEN, COL_LANTERN},
        "l2_s2_noship":      {COL_ENV_MID, COL_ENV_FAR, COL_ENV_FG, COL_S2_CORE, COL_LANTERN},
        "l2_s2_nofg":        {COL_ENV_MID, COL_ENV_FAR, COL_S2_CORE, COL_SHIP_RIG, COL_SHIP_CL, COL_SHIP_PEN, COL_LANTERN},
        "l3_clean":          {COL_ENV_MID, COL_ENV_FAR, COL_S2_CORE},
        "l3_full":           {COL_ENV_MID, COL_ENV_FAR, COL_S2_CORE, COL_SHIP_RIG, COL_SHIP_CL, COL_SHIP_PEN, COL_LANTERN},
        "prop_ship_rigid":   {COL_SHIP_RIG},
        "prop_ship_cloth":   {COL_SHIP_CL},
        "prop_ship_pennant": {COL_SHIP_PEN},
        "prop_harbor_lantern": {COL_LANTERN},
    }

    def set_visibility_state(state_name):
        if state_name not in STATE_VISIBILITY:
            raise ValueError(f"Unknown Bronze visibility state: {state_name}")
        active_cols = STATE_VISIBILITY[state_name]
        for col in collections.values():
            if col == COL_WALK:
                col.hide_render = True
                col.hide_viewport = False
                continue
            vis = (col in active_cols)
            col.hide_render = not vis
            col.hide_viewport = not vis

    # Default to full S2 state
    set_visibility_state("l2_s2")

    return {
        "cameras": cameras,
        "collections": collections,
        "set_visibility_state": set_visibility_state,
        "object_id_map": object_id_map,
        "zone_id_map": zone_id_map,
        "walk_surfaces": walk_surfaces,
        "hazards": hazards,
        "routes": routes_by_view,
        "anchors": {"l2": anchors_l2, "l3": anchors_l3},
        "flow_sampler": river_tangent_3d,
        "diagnostic_boxes": diagnostic_boxes,
    }
