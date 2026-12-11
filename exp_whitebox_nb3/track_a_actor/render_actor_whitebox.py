"""
Track A: Simple Blender 4.0 Clay Mannequin Whitebox Renderer
Generates 4 action keyframes (ready, overhead windup, downward impact, follow-through),
exact binary foreground masks, and a 1024x1024 2x2 contact sheet.
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

OUT_DIR = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_a_actor"
os.makedirs(OUT_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_clay_material(name, hex_rgb, roughness=0.78):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    # Convert sRGB hex to linear
    def srgb_to_lin(c):
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92

    r = srgb_to_lin(hex_rgb[0] / 255.0)
    g = srgb_to_lin(hex_rgb[1] / 255.0)
    b = srgb_to_lin(hex_rgb[2] / 255.0)
    bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    return mat


def set_smooth(obj):
    if obj.type != "MESH":
        return
    for p in obj.data.polygons:
        p.use_smooth = True


def assign_mat(obj, mat):
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat


def add_sphere(name, center, radius, scale=(1, 1, 1), rot_euler=(0, 0, 0), mat=None, segs=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=16, radius=radius, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.rotation_euler = rot_euler
    set_smooth(obj)
    if mat:
        assign_mat(obj, mat)
    return obj


def add_tapered_limb(name, p0, p1, r0, r1, mat=None, segs=20, caps=True):
    """Creates a smooth tapered capsule/limb from p0 to p1 with rounded joint caps."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    vec = p1 - p0
    length = vec.length
    if length < 1e-5:
        return None
    mid = (p0 + p1) * 0.5

    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()
    # Create a multi-ring tapered cylinder with slight muscular bulge in middle
    rings = 7
    ring_verts = []
    for i in range(rings + 1):
        t = i / rings
        z = (t - 0.5) * length
        # Slight organic muscular taper
        bulge = 1.0 + 0.08 * math.sin(math.pi * t)
        rad = (r0 * (1.0 - t) + r1 * t) * bulge
        verts = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            v = bm.verts.new((rad * math.cos(ang), rad * math.sin(ang), z))
            verts.append(v)
        ring_verts.append(verts)

    for i in range(rings):
        for s in range(segs):
            s_next = (s + 1) % segs
            bm.faces.new((
                ring_verts[i][s],
                ring_verts[i][s_next],
                ring_verts[i + 1][s_next],
                ring_verts[i + 1][s],
            ))

    if caps:
        bm.faces.new(list(reversed(ring_verts[0])))
        bm.faces.new(ring_verts[-1])

    bm.to_mesh(mesh)
    bm.free()

    # Align local +Z with vec
    z_axis = Vector((0, 0, 1))
    quat = z_axis.rotation_difference(vec.normalized())
    obj.matrix_world = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    set_smooth(obj)
    if mat:
        assign_mat(obj, mat)
    return obj


def add_oriented_box(name, center, dims, rot_mat, bevel_width=0.015, mat=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.matrix_world = Matrix.Translation(Vector(center)) @ rot_mat.to_4x4()

    bev = obj.modifiers.new(name="Bevel", type="BEVEL")
    bev.width = bevel_width
    bev.segments = 3
    bev.limit_method = "NONE"
    set_smooth(obj)
    if mat:
        assign_mat(obj, mat)
    return obj


def add_oriented_cylinder(name, p0, p1, radius, mat=None, segs=20):
    p0 = Vector(p0)
    p1 = Vector(p1)
    vec = p1 - p0
    length = vec.length
    mid = (p0 + p1) * 0.5
    bpy.ops.mesh.primitive_cylinder_add(vertices=segs, radius=radius, depth=length, location=mid)
    obj = bpy.context.active_object
    obj.name = name
    quat = Vector((0, 0, 1)).rotation_difference(vec.normalized())
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = quat
    set_smooth(obj)
    if mat:
        assign_mat(obj, mat)
    return obj


def solve_two_bone_ik(root, target, len1, len2, pole_hint):
    """
    Exact analytic 2-bone IK solver.
    Returns joint position (knee or elbow) and clamped end effector position.
    """
    root = Vector(root)
    target = Vector(target)
    pole = Vector(pole_hint)

    to_target = target - root
    dist = to_target.length
    max_reach = (len1 + len2) * 0.996
    min_reach = abs(len1 - len2) + 0.02

    if dist < 1e-5:
        dir_t = Vector((1, 0, 0))
        dist = min_reach
    else:
        dir_t = to_target / dist

    clamped_dist = max(min_reach, min(max_reach, dist))
    eff = root + dir_t * clamped_dist

    # Law of cosines for angle at root
    cos_a = (len1 * len1 + clamped_dist * clamped_dist - len2 * len2) / (2.0 * len1 * clamped_dist)
    cos_a = max(-1.0, min(1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))

    # Build bend plane normal using pole_hint
    pole_vec = pole - root
    bend_dir = pole_vec - dir_t * pole_vec.dot(dir_t)
    if bend_dir.length < 1e-5:
        bend_dir = Vector((0, -1, 0))
    else:
        bend_dir.normalize()

    joint = root + dir_t * (len1 * cos_a) + bend_dir * (len1 * sin_a)
    return joint, eff


def make_basis(forward, up_hint=Vector((0, 0, 1))):
    """
    Build right-handed 3x3 rotation matrix where:
    local +X = character right (Wait: let's define standard character frame):
      local +Y = character forward (chest facing direction)
      local +Z = character up (spine direction)
      local +X = character right (cross(forward, up))
    """
    fwd = Vector(forward).normalized()
    up = Vector(up_hint).normalized()
    right = fwd.cross(up)
    if right.length < 1e-5:
        right = Vector((1, 0, 0))
    else:
        right.normalize()
    up_ortho = right.cross(fwd).normalized()
    # Columns are X=right, Y=fwd, Z=up_ortho
    mat = Matrix((
        (right.x, fwd.x, up_ortho.x),
        (right.y, fwd.y, up_ortho.y),
        (right.z, fwd.z, up_ortho.z),
    ))
    return mat


def build_boot(name_prefix, ankle_pos, toe_dir, mat):
    """Builds a chunky leather-boot silhouette pinned strictly to Z=0.0."""
    ankle = Vector(ankle_pos)
    td = Vector((toe_dir[0], toe_dir[1], 0.0)).normalized()
    right = td.cross(Vector((0, 0, 1))).normalized()
    rot_m = Matrix((
        (right.x, td.x, 0.0),
        (right.y, td.y, 0.0),
        (0.0, 0.0, 1.0),
    ))

    # Boot shaft (from Z=0.07 to ankle + 0.14)
    shaft_bot = Vector((ankle.x, ankle.y, 0.07))
    shaft_top = Vector((ankle.x, ankle.y, 0.25))
    add_tapered_limb(f"{name_prefix}_shaft", shaft_bot, shaft_top, 0.058, 0.068, mat=mat)

    # Boot foot block (sole bottom at Z = 0.0 exactly!)
    foot_center = Vector((ankle.x, ankle.y, 0.048)) + td * 0.065
    add_oriented_box(f"{name_prefix}_foot", foot_center, (0.11, 0.23, 0.096), rot_m, bevel_width=0.028, mat=mat)

    # Rounded toe cap (bottom at Z = 0.0)
    toe_center = Vector((ankle.x, ankle.y, 0.044)) + td * 0.145
    add_sphere(f"{name_prefix}_toe", toe_center, 0.044, scale=(1.15, 1.15, 1.0), mat=mat)


def build_apron_skirt(pelvis_pos, pelvis_mat, r_knee, l_knee, mat):
    """
    Sculpts a tapered leather-apron skirt frustum from waist down to just above the knees,
    automatically tilted & shaped slightly to match the stance/crouch without clipping legs.
    """
    mesh = bpy.data.meshes.new("ApronSkirt")
    obj = bpy.data.objects.new("ApronSkirt", mesh)
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()
    segs = 28
    rings = 8
    skirt_height = 0.44  # Waist down to just above knees (matches kf_0.png)

    # Local pelvis frame: X=right, Y=forward, Z=up
    # Skirt hangs slightly downward from pelvis, blending between pelvis -Z and world -Z
    pelvis_down = pelvis_mat @ Vector((0, 0, -1))
    world_down = Vector((0, 0, -1))
    hang_dir = (pelvis_down * 0.55 + world_down * 0.45).normalized()

    # Determine local right & forward orthogonal to hang_dir
    pelvis_fwd = pelvis_mat @ Vector((0, 1, 0))
    right = (hang_dir.cross(pelvis_fwd)).normalized() * -1.0
    fwd = (right.cross(hang_dir)).normalized() * -1.0
    # Ensure fwd aligns with pelvis_fwd
    if fwd.dot(pelvis_fwd) < 0:
        fwd = -fwd
        right = -right

    top_center = pelvis_pos + pelvis_mat @ Vector((0, 0, 0.09))

    ring_verts = []
    for i in range(rings + 1):
        t = i / rings
        # Wide wrap-around flare covering both upper thighs cleanly (matches kf_0.png apron silhouette)
        rx = 0.185 + 0.185 * (t ** 0.82)
        ry = 0.145 + 0.115 * (t ** 0.85)
        center = top_center + hang_dir * (t * skirt_height)
        verts = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            # Organic leather apron drape folds near hem
            fold = 1.0 + 0.055 * t * math.sin(5.0 * ang + 0.6)
            pt = center + right * (rx * fold * math.cos(ang)) + fwd * (ry * fold * math.sin(ang))
            verts.append(bm.verts.new(pt))
        ring_verts.append(verts)

    for i in range(rings):
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((
                ring_verts[i][s],
                ring_verts[i][sn],
                ring_verts[i + 1][sn],
                ring_verts[i + 1][s],
            ))

    # Cap top and bottom with slight thickness feel
    bm.faces.new(list(reversed(ring_verts[0])))
    bm.faces.new(ring_verts[-1])

    bm.to_mesh(mesh)
    bm.free()

    # Add Solidify for crisp hem edge
    sol = obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.015
    set_smooth(obj)
    assign_mat(obj, mat)
    return obj


def build_hammer(butt_pos, head_pos, head_strike_hint, mat_handle, mat_head):
    """
    Builds a crisp 3D blacksmith sledgehammer from butt_pos to head_pos.
    head_strike_hint defines the direction of the heavy rectangular iron striking faces.
    """
    p_butt = Vector(butt_pos)
    p_head = Vector(head_pos)
    shaft_vec = p_head - p_butt
    shaft_dir = shaft_vec.normalized()
    shaft_len = shaft_vec.length

    # Shaft extends slightly past head center by 0.06m
    p_tip = p_head + shaft_dir * 0.06
    add_oriented_cylinder("HammerHandle", p_butt, p_tip, radius=0.023, mat=mat_handle, segs=18)

    # Small pommel cap at butt
    add_sphere("HammerButt", p_butt, 0.024, mat=mat_handle)

    # Hammer head basis: local Z = shaft_dir, local Y = strike_dir (orthogonalized), local X = side
    sh = Vector(head_strike_hint)
    strike_dir = sh - shaft_dir * sh.dot(shaft_dir)
    if strike_dir.length < 1e-5:
        strike_dir = Vector((1, 0, 0))
    else:
        strike_dir.normalize()
    side_dir = strike_dir.cross(shaft_dir).normalized()

    rot_mat = Matrix((
        (side_dir.x, strike_dir.x, shaft_dir.x),
        (side_dir.y, strike_dir.y, shaft_dir.y),
        (side_dir.z, strike_dir.z, shaft_dir.z),
    ))

    # Heavy beveled iron sledgehammer head (matches kf_0.png chunky proportions!)
    add_oriented_box("HammerHead", p_head, (0.12, 0.24, 0.13), rot_mat, bevel_width=0.018, mat=mat_head)


def build_mannequin(pose, mat_body, mat_apron, mat_handle, mat_head):
    """
    Constructs a muscular, clean artist-mannequin blacksmith in the given 3D pose.
    Both boots are strictly pinned to ground Z = 0.0.
    """
    # --- 1. Strictly Pinned Feet (Identical across all 4 frames!) ---
    r_ankle = Vector((-0.34, -0.14, 0.12))  # Viewer-left, closer to camera
    l_ankle = Vector((+0.30, +0.14, 0.12))  # Viewer-right, further from camera
    build_boot("RBoot", r_ankle, toe_dir=(0.25, -0.97), mat=mat_body)
    build_boot("LBoot", l_ankle, toe_dir=(0.86, -0.51), mat=mat_body)

    # --- 2. Pelvis & Spine & Chest ---
    pelvis_pos = Vector(pose["pelvis_pos"])
    pelvis_mat = make_basis(pose["pelvis_fwd"], pose["pelvis_up"])

    chest_mat = make_basis(pose["chest_fwd"], pose["chest_up"])
    chest_center = pelvis_pos + (pelvis_mat @ Vector((0, 0, 0.14))) + (chest_mat @ Vector((0, 0, 0.26)))

    # Waist / Abdomen block
    add_tapered_limb("Waist", pelvis_pos, chest_center, 0.165, 0.185, mat=mat_body)

    # Muscular Ribcage / Upper Chest (broad blacksmith shoulders)
    add_oriented_box("Ribcage", chest_center, (0.41, 0.25, 0.35), chest_mat, bevel_width=0.085, mat=mat_body)

    # Pectoral / Apron Bib front volume
    bib_pos = chest_center + chest_mat @ Vector((0, 0.065, 0.01))
    add_oriented_box("ChestBib", bib_pos, (0.30, 0.14, 0.28), chest_mat, bevel_width=0.048, mat=mat_apron)

    # Subtle snug leather belt at waist
    belt_pos = pelvis_pos + pelvis_mat @ Vector((0, 0, 0.085))
    add_oriented_box("Belt", belt_pos, (0.34, 0.255, 0.062), pelvis_mat, bevel_width=0.024, mat=mat_apron)

    # --- 3. Legs via Exact 2-Bone IK ---
    r_hip = pelvis_pos + pelvis_mat @ Vector((+0.13, 0.0, -0.04))
    l_hip = pelvis_pos + pelvis_mat @ Vector((-0.13, 0.0, -0.04))

    thigh_len = 0.45
    shin_len = 0.45

    r_knee, _ = solve_two_bone_ik(r_hip, r_ankle, thigh_len, shin_len, pose["r_knee_pole"])
    l_knee, _ = solve_two_bone_ik(l_hip, l_ankle, thigh_len, shin_len, pose["l_knee_pole"])

    add_tapered_limb("RThigh", r_hip, r_knee, 0.105, 0.080, mat=mat_body)
    add_sphere("RKnee", r_knee, 0.074, mat=mat_body)
    add_tapered_limb("RShin", r_knee, r_ankle + Vector((0, 0, 0.05)), 0.074, 0.056, mat=mat_body)

    add_tapered_limb("LThigh", l_hip, l_knee, 0.105, 0.080, mat=mat_body)
    add_sphere("LKnee", l_knee, 0.074, mat=mat_body)
    add_tapered_limb("LShin", l_knee, l_ankle + Vector((0, 0, 0.05)), 0.074, 0.056, mat=mat_body)

    # --- 4. Leather Apron Skirt ---
    build_apron_skirt(pelvis_pos, pelvis_mat, r_knee, l_knee, mat=mat_apron)

    # --- 5. Neck & Head (with clear brow/jaw directionality) ---
    neck_base = chest_center + chest_mat @ Vector((0, 0.01, 0.165))
    neck_top = neck_base + chest_mat @ Vector((0, 0.02, 0.095))
    add_tapered_limb("Neck", neck_base, neck_top, 0.078, 0.068, mat=mat_body)

    head_mat = make_basis(pose["head_fwd"], pose["head_up"])
    head_center = neck_top + head_mat @ Vector((0, 0.02, 0.102))

    # Cranium + hair bulk hint
    add_oriented_box("Cranium", head_center + head_mat @ Vector((0, -0.015, 0.02)), (0.175, 0.21, 0.21), head_mat, bevel_width=0.076, mat=mat_body)
    # Jaw / Beard mass
    jaw_pos = head_center + head_mat @ Vector((0, 0.048, -0.068))
    add_oriented_box("JawBeard", jaw_pos, (0.132, 0.122, 0.122), head_mat, bevel_width=0.045, mat=mat_body)
    # Subtle nose bridge ridge
    nose_pos = head_center + head_mat @ Vector((0, 0.102, 0.005))
    add_oriented_box("Nose", nose_pos, (0.028, 0.036, 0.048), head_mat, bevel_width=0.010, mat=mat_body)

    # --- 6. Sledgehammer & Arms via Exact 2-Bone IK ---
    h_butt = Vector(pose["hammer_butt"])
    h_head = Vector(pose["hammer_head"])
    h_dir = (h_head - h_butt).normalized()
    h_len = (h_head - h_butt).length

    build_hammer(h_butt, h_head, pose["hammer_strike_hint"], mat_handle=mat_handle, mat_head=mat_head)

    # Grip positions along the wooden handle
    r_hand = h_butt + h_dir * (h_len * pose.get("r_grip_t", 0.22))
    l_hand = h_butt + h_dir * (h_len * pose.get("l_grip_t", 0.50))

    # Shoulder sockets blended into muscular ribcage (+X = character RIGHT, -X = character LEFT)
    r_shoulder = chest_center + chest_mat @ Vector((+0.215, 0.00, 0.105))
    l_shoulder = chest_center + chest_mat @ Vector((-0.215, 0.00, 0.105))

    upper_arm_len = 0.32
    forearm_len = 0.295

    r_elbow, r_wrist = solve_two_bone_ik(r_shoulder, r_hand, upper_arm_len, forearm_len, pose["r_elbow_pole"])
    l_elbow, l_wrist = solve_two_bone_ik(l_shoulder, l_hand, upper_arm_len, forearm_len, pose["l_elbow_pole"])

    # Muscular deltoids
    add_sphere("RDeltoid", r_shoulder, 0.092, scale=(1.0, 1.0, 1.06), mat=mat_body)
    add_sphere("LDeltoid", l_shoulder, 0.092, scale=(1.0, 1.0, 1.06), mat=mat_body)

    # Right Arm (full muscular blacksmith arms)
    add_tapered_limb("RUpperArm", r_shoulder, r_elbow, 0.082, 0.066, mat=mat_body)
    add_sphere("RElbow", r_elbow, 0.060, mat=mat_body)
    add_tapered_limb("RForearm", r_elbow, r_wrist, 0.065, 0.048, mat=mat_body)
    add_sphere("RFist", r_wrist, 0.056, scale=(1.05, 1.05, 1.05), mat=mat_body)

    # Left Arm
    add_tapered_limb("LUpperArm", l_shoulder, l_elbow, 0.082, 0.066, mat=mat_body)
    add_sphere("LElbow", l_elbow, 0.060, mat=mat_body)
    add_tapered_limb("LForearm", l_elbow, l_wrist, 0.065, 0.048, mat=mat_body)
    add_sphere("LFist", l_wrist, 0.056, scale=(1.05, 1.05, 1.05), mat=mat_body)

    r_err = (r_wrist - r_hand).length
    l_err = (l_wrist - l_hand).length
    print(f"  [IK Check] R_hand err={r_err:.4f}m, L_hand err={l_err:.4f}m | head_Z={head_center.z:.2f}, hammer_head=({h_head.x:.2f},{h_head.y:.2f},{h_head.z:.2f})")


def setup_camera_and_lighting():
    # Locked Orthographic Camera matching kf_0.png 3/4 view & generous margins
    cam_data = bpy.data.cameras.new("MainCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 3.16
    cam_obj = bpy.data.objects.new("MainCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)

    target = Vector((0.12, 0.0, 1.00))
    elev = math.radians(12.0)
    dist = 8.0
    cam_pos = target + Vector((0.0, -dist * math.cos(elev), dist * math.sin(elev)))
    cam_obj.location = cam_pos
    direction = (target - cam_pos).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    bpy.context.scene.camera = cam_obj

    # Subtle cool-neutral ambient world so 3-point clay shading has rich sculptural depth
    world = bpy.data.worlds.new("ClayWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.75, 0.77, 0.80, 1.0)
    bg.inputs["Strength"].default_value = 0.14

    def add_area_light(name, loc, aim_at, energy, size, color=(1.0, 1.0, 1.0)):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = loc
        lobj.rotation_euler = (Vector(aim_at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    # Balanced 3-point studio lighting (Key upper-left front matching Style E, zero highlight clipping!)
    add_area_light("KeyLight", (-3.2, -3.5, 4.2), (0.0, 0.0, 1.0), energy=220.0, size=2.2)
    add_area_light("FillLight", (3.6, -2.6, 2.0), (0.0, 0.0, 1.0), energy=55.0, size=3.2)
    add_area_light("RimLight", (1.2, 3.8, 3.6), (0.0, 0.0, 1.2), energy=130.0, size=2.0)


def setup_render_settings():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0


# --- Define the 4 Biomechanical Keyframe Poses ---
POSES = [
    {
        "id": "wb_kf0_ready",
        "mask_id": "wb_kf0_mask",
        "label": "KF0: Ready Stance",
        "pelvis_pos": (-0.03, 0.00, 0.94),
        "pelvis_fwd": (0.76, -0.65, 0.00),
        "pelvis_up": (0.04, -0.02, 1.00),
        "chest_fwd": (0.76, -0.65, -0.05),
        "chest_up": (0.06, -0.04, 1.00),
        "head_fwd": (0.82, -0.57, -0.08),
        "head_up": (0.04, -0.02, 1.00),
        "r_knee_pole": (-0.28, -0.90, 0.52),
        "l_knee_pole": (+0.52, -0.55, 0.52),
        # Matches kf_0.png diagonal hold in front of chest/waist
        "hammer_butt": (+0.03, -0.25, 0.96),
        "hammer_head": (+0.44, -0.08, 1.40),
        "hammer_strike_hint": (+0.75, -0.15, -0.70),
        "r_grip_t": 0.22,
        "l_grip_t": 0.50,
        "r_elbow_pole": (-0.42, -0.65, 1.02),
        "l_elbow_pole": (+0.36, -0.15, 1.05),
    },
    {
        "id": "wb_kf1_windup",
        "mask_id": "wb_kf1_mask",
        "label": "KF1: Overhead Wind-up",
        # Weight shifts back onto right (viewer-left) leg, torso arches & twists back!
        "pelvis_pos": (-0.08, -0.02, 0.94),
        "pelvis_fwd": (0.66, -0.75, 0.00),
        "pelvis_up": (-0.07, 0.02, 1.00),
        "chest_fwd": (0.56, -0.80, 0.20),
        "chest_up": (-0.16, 0.05, 0.98),
        # Eyes still locked intensely down-right toward the strike point!
        "head_fwd": (0.84, -0.52, -0.16),
        "head_up": (-0.05, 0.02, 1.00),
        "r_knee_pole": (-0.32, -0.92, 0.52),
        "l_knee_pole": (+0.46, -0.58, 0.52),
        # Hammer raised HIGH OVERHEAD & BACK behind crown — wide open arms framing face with ZERO occlusion and 0 IK error!
        "hammer_butt": (+0.15, +0.02, 1.84),
        "hammer_head": (-0.37, +0.06, 2.15),
        "hammer_strike_hint": (+0.52, -0.10, +0.85),
        "r_grip_t": 0.44,
        "l_grip_t": 0.14,
        "r_elbow_pole": (-1.10, -0.15, 1.72),
        "l_elbow_pole": (+1.05, -0.10, 1.76),
    },
    {
        "id": "wb_kf2_impact",
        "mask_id": "wb_kf2_mask",
        "label": "KF2: Heavy Downward Strike",
        # Deep knee crouch, hips drop low & lunge forward-right, torso hunched powerfully into the blow!
        "pelvis_pos": (+0.09, 0.02, 0.76),
        "pelvis_fwd": (0.84, -0.54, -0.12),
        "pelvis_up": (0.22, -0.10, 0.97),
        "chest_fwd": (0.80, -0.45, -0.42),
        "chest_up": (0.55, -0.22, 0.80),
        "head_fwd": (0.76, -0.42, -0.50),
        "head_up": (0.35, -0.15, 0.92),
        "r_knee_pole": (-0.18, -0.95, 0.44),
        "l_knee_pole": (+0.68, -0.48, 0.46),
        # Sledgehammer slammed down to knee/anvil height, striking flat downward!
        "hammer_butt": (+0.16, -0.18, 0.81),
        "hammer_head": (+0.72, -0.05, 0.52),
        "hammer_strike_hint": (-0.30, 0.0, -0.95),
        "r_grip_t": 0.22,
        "l_grip_t": 0.48,
        "r_elbow_pole": (-0.25, -0.82, 0.98),
        "l_elbow_pole": (+0.52, -0.05, 0.95),
    },
    {
        "id": "wb_kf3_follow",
        "mask_id": "wb_kf3_mask",
        "label": "KF3: Recoil & Follow-Through",
        # Weight rebounding upward/back from impact, smoothly bridging KF2 -> KF0
        "pelvis_pos": (+0.02, 0.01, 0.86),
        "pelvis_fwd": (0.80, -0.60, -0.04),
        "pelvis_up": (0.12, -0.05, 0.99),
        "chest_fwd": (0.80, -0.56, -0.22),
        "chest_up": (0.28, -0.12, 0.95),
        "head_fwd": (0.82, -0.52, -0.25),
        "head_up": (0.15, -0.06, 0.99),
        "r_knee_pole": (-0.24, -0.92, 0.48),
        "l_knee_pole": (+0.58, -0.52, 0.48),
        # Hammer rebounding mid-low in front of body, angling slightly upward toward Ready
        "hammer_butt": (+0.11, -0.24, 0.88),
        "hammer_head": (+0.67, -0.08, 1.06),
        "hammer_strike_hint": (+0.30, -0.05, -0.95),
        "r_grip_t": 0.22,
        "l_grip_t": 0.50,
        "r_elbow_pole": (-0.36, -0.75, 0.96),
        "l_elbow_pole": (+0.46, -0.08, 0.98),
    },
]


def postprocess_rgba_and_compose_grid():
    from PIL import Image, ImageDraw
    import numpy as np

    white_imgs = []
    for p in POSES:
        raw_path = os.path.join(OUT_DIR, f"{p['id']}_raw.png")
        out_path = os.path.join(OUT_DIR, f"{p['id']}.png")
        mask_path = os.path.join(OUT_DIR, f"{p['mask_id']}.png")

        rgba = Image.open(raw_path).convert("RGBA")
        # Composite onto pure #FFFFFF background
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        comp = Image.alpha_composite(bg, rgba).convert("RGB")
        comp.save(out_path)
        white_imgs.append(comp)

        # Save exact binary foreground silhouette mask
        arr = np.array(rgba)
        alpha = arr[:, :, 3]
        mask_bin = (alpha > 127).astype(np.uint8) * 255
        Image.fromarray(mask_bin, mode="L").save(mask_path)

        # Print exact pixel bounding box & foot_y
        ys, xs = np.where(mask_bin > 0)
        print(f"Saved {p['id']}.png: bbox=(x:{xs.min()}..{xs.max()}, y:{ys.min()}..{ys.max()}), h={ys.max()-ys.min()}, foot_y={ys.max()}")

        # Clean up raw transparent intermediate
        os.remove(raw_path)

    # Compose 1024x1024 2x2 whitebox contact sheet (clean pure-white 4-quadrant layout)
    grid = Image.new("RGB", (1024, 1024), (255, 255, 255))
    positions = [(0, 0), (512, 0), (0, 512), (512, 512)]
    for img, (gx, gy) in zip(white_imgs, positions):
        thumb = img.resize((512, 512), Image.Resampling.LANCZOS)
        grid.paste(thumb, (gx, gy))

    grid_path = os.path.join(OUT_DIR, "wb_grid_2x2.png")
    grid.save(grid_path)
    print(f"Saved 2x2 contact sheet: {grid_path}")


def main():
    for pose in POSES:
        print(f"\n=== Rendering {pose['id']} ({pose['label']}) ===")
        clear_scene()
        mat_body = make_clay_material("ClayBody", (204, 204, 204), roughness=0.80)      # #CCCCCC light clay
        mat_apron = make_clay_material("ClayApron", (175, 175, 175), roughness=0.86)    # Slightly darker clay apron
        mat_handle = make_clay_material("ClayHandle", (108, 108, 108), roughness=0.72)  # Medium-dark grey shaft
        mat_head = make_clay_material("ClayHammer", (78, 78, 78), roughness=0.60)       # Charcoal matte grey head

        build_mannequin(pose, mat_body, mat_apron, mat_handle, mat_head)
        setup_camera_and_lighting()
        setup_render_settings()

        raw_path = os.path.join(OUT_DIR, f"{pose['id']}_raw.png")
        bpy.context.scene.render.filepath = raw_path
        bpy.ops.render.render(write_still=True)

    postprocess_rgba_and_compose_grid()


if __name__ == "__main__":
    main()
