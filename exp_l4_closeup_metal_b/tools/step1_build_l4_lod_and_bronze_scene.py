#!/usr/bin/env python3
"""
Starfire Experiment E8-L4 — Step 1:
Builds the upgraded editable scene `exp_l4_closeup_metal_b/assets/scenes/scene_e8_l4_closeup_lod_bronze.blend`
strictly read-only from locked M6-L4 `exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend`:

  1) ZERO-MODIFICATION INVARIANCE:
     - 26-bone `E2_WorkerRig` rest bones & 60-frame `M6_L4_PorterAction` keyframes: 0.000000 m drift.
     - 17 `E5_Base_*` raw rest mesh vertices: 0.000000 m drift (non-destructive post-armature SUBSURF only).
     - `Cam_L4_Warehouse` (1344x756) & `E0_Wooden_Crate` 60-frame transform action: 100% preserved.

  2) EXPERIMENT 1 (Tier B Pure Deterministic Close-Up LOD):
     - Builds `E8_LOD_WoodenCrate` (beveled oak planks with 3mm recessed seams, framed corner battens,
       8 riveted cast-bronze L-brackets + 48 rivets, braided hemp rope handles) parented to `E0_Wooden_Crate`,
       mathematically clamped strictly within [-0.200,+0.200] x [-0.270,+0.270] x [-0.180,+0.180]
       so hand-crate SDF & f038 0.000 mm bench contact stay 100% intact!
     - Builds close-up skinned micro-geometry `E8_LOD_Porter_*` (cast-bronze belt buckle & studs, woven collar
       & shoulder trim, leather wrist guards & sandal ankle ties, sculpted brow/ear/beard tuft relief)
       weighted strictly to existing unmodified bones of `E2_WorkerRig`.
     - Upgrades all 10 `Mat_E5_*` shaders + `Mat_E8_WoodenCrate_LOD` + `Mat_E8_CrateBronze` with:
       * Rest-pose locked `Generated` (ORCO) coordinates on skinned meshes (0 texture swimming!) and
         rigid local `Object` coordinates on crate;
       * Dual-scale triplanar `f3_impasto_brush_512.png` impasto brushwork (pigment tonal modulation +
         impasto ridge micro-bump, mean-preserving so M6-L4 ~1.71x outdoor->indoor curve stays intact);
       * Material-specific close-up relief (linen weave/folds, oak wood grain, leather pebble, beard fiber);
       * True Cycles `Ambient Occlusion` crevice depth;
       * Re-wiring bumped normal into L4 NW-window portal fill & right-wall warm oil-lamp fill!

  3) EXPERIMENT 2 (Safe Non-Walkable Foreground Hero Cast-Bronze Group, >= 2.0% Screen Area, 0 px Overlap):
     - Builds `07_E8_Hero_Bronze_Props` (`pass_index=250`) in verified 0-px-actor-overlap zones:
       * Right foreground floor (`Z=1.500 m`, cleanly between ID43 pillar and terracotta amphorae):
         monumental fluted Cast-Bronze Harbor Tripod Measure Cauldron + 2 stacked Mediterranean Oxhide
         Cast-Bronze Trade Ingots + Heavy Cast-Bronze Mooring Ring & Shackle.
       * Left near end of wooden cargo bench (`Z=2.220 m`, strictly left of actor x>=255):
         tall fluted Cast-Bronze Harbor Official's Krater/Oinochoe Vessel + 3 graduated Cast-Bronze Talent Weights.
     - Renders diagnostic preview frames (f003, f020, f038) + Experiment 2 static Hero Bronze passes
       (Style E clean RGBA, 0-AA RG16+ID, 3D-geometry-driven Patina/Crevice B-weight map, and real
       Cycles differential floor+bench contact shadow R0/R1) for immediate visual & numeric QA.

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \\
  /usr/bin/blender --background --python-exit-code 1 \\
    --python exp_l4_closeup_metal_b/tools/step1_build_l4_lod_and_bronze_scene.py -- \\
    --src-blend exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend \\
    --brush-tex exp_l4_closeup_metal_b/cache/f3_impasto_brush_512.png \\
    --out-dir exp_l4_closeup_metal_b
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003

# Exact locked M1/M4/M6 shared world constants
ST_CTR = Vector((-3.5098, 107.9099, 0.0))
D_W = Vector((-0.829712, -0.558192, 0.0)).normalized()
N_W = Vector((-0.558192, 0.829712, 0.0)).normalized()
UP_W = Vector((0.0, 0.0, 1.0))

ROT_DEG = 2.0
_th = math.radians(ROT_DEG)
U_WH = (math.cos(_th) * (-D_W) + math.sin(_th) * (-N_W)).normalized()
V_WH = UP_W.cross(U_WH).normalized()
R_WH = Matrix((U_WH, V_WH, UP_W)).transposed()

Z_FLOOR = 1.500
BENCH_TOP_Z = Z_FLOOR + 0.720  # 2.220 m exact
DOOR_ORIGIN = ST_CTR + 5.90 * D_W + (-11.45) * N_W + Vector((0.0, 0.0, Z_FLOOR))
SUN_DIR = Vector((0.551270, -0.521200, 0.651500)).normalized()
LAMP_WORLD = DOOR_ORIGIN + (-0.70) * U_WH + (-1.69) * V_WH + 2.00 * UP_W
L_PORTAL = (0.45 * U_WH + 0.86 * V_WH + 0.22 * UP_W).normalized()


def wh_to_world(u: float, v: float, z_abs: float = Z_FLOOR) -> Vector:
    p = DOOR_ORIGIN + u * U_WH + v * V_WH
    return Vector((p.x, p.y, z_abs))


def wh_matrix(u: float, v: float, z_abs: float, yaw_rel_rad: float = 0.0) -> Matrix:
    loc = wh_to_world(u, v, z_abs)
    rot3 = R_WH @ Matrix.Rotation(yaw_rel_rad, 3, "Z")
    m = rot3.to_4x4()
    m.translation = loc
    return m


def capture_rig_and_base_signature():
    arm = bpy.data.objects["E2_WorkerRig"]
    bones = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}
    base_verts = {}
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.type == "MESH" and o.name.startswith("E5_Base_"):
            arr = np.empty(len(o.data.vertices) * 3, dtype=np.float64)
            o.data.vertices.foreach_get("co", arr)
            base_verts[o.name] = arr
    # Capture 60-frame pose sample checksum for E2_WorkerRig & E0_Wooden_Crate
    crate = bpy.data.objects["E0_Wooden_Crate"]
    pose_sig = []
    for f in (0, 10, 20, 38, 56, 59):
        bpy.context.scene.frame_set(f)
        bpy.context.view_layer.update()
        mats = [tuple(round(v, 6) for row in pb.matrix for v in row) for pb in arm.pose.bones]
        cm = tuple(round(v, 6) for row in crate.matrix_world for v in row)
        pose_sig.append((f, mats, cm))
    return bones, base_verts, pose_sig


def verify_rig_and_base_invariance(ref_bones, ref_base_verts, ref_pose_sig):
    arm = bpy.data.objects["E2_WorkerRig"]
    max_bone_drift = 0.0
    for b in arm.data.bones:
        rh, rt = ref_bones[b.name]
        max_bone_drift = max(max_bone_drift, float((b.head_local - rh).length), float((b.tail_local - rt).length))

    max_vert_drift = 0.0
    for name, rarr in ref_base_verts.items():
        me = bpy.data.objects[name].data
        arr = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", arr)
        max_vert_drift = max(max_vert_drift, float(np.max(np.abs(arr - rarr))))

    crate = bpy.data.objects["E0_Wooden_Crate"]
    max_pose_drift = 0.0
    for f, ref_mats, ref_cm in ref_pose_sig:
        bpy.context.scene.frame_set(f)
        bpy.context.view_layer.update()
        for pb, rm in zip(arm.pose.bones, ref_mats):
            cur = [v for row in pb.matrix for v in row]
            max_pose_drift = max(max_pose_drift, max(abs(a - b) for a, b in zip(cur, rm)))
        cur_c = [v for row in crate.matrix_world for v in row]
        max_pose_drift = max(max_pose_drift, max(abs(a - b) for a, b in zip(cur_c, ref_cm)))

    return {
        "bone_count": len(arm.data.bones),
        "base_mesh_count": len(ref_base_verts),
        "max_bone_rest_drift_m": round(max_bone_drift, 8),
        "max_base_mesh_vert_drift_m": round(max_vert_drift, 8),
        "max_60f_pose_and_crate_matrix_drift": round(max_pose_drift, 8),
        "zero_modification_pass": bool(
            len(arm.data.bones) == 26
            and len(ref_base_verts) == 17
            and max_bone_drift < 1e-6
            and max_vert_drift < 1e-6
            and max_pose_drift < 1e-5
        ),
    }


def load_brush_image(brush_path: Path):
    name = "E8_ImpastoBrush_512"
    if name in bpy.data.images:
        img = bpy.data.images[name]
    else:
        img = bpy.data.images.load(str(brush_path.resolve()), check_existing=True)
        img.name = name
    img.colorspace_settings.name = "Non-Color"
    try:
        img.pack()
    except Exception:
        pass
    return img


# =============================================================================
# 1. STYLE E F1/F3 SHADER UPGRADE FOR ALL 10 Mat_E5_* + CRATE + BRONZE
# =============================================================================
def add_triplanar_impasto_nodes(nt, coord_sock, brush_img, scale_coarse: float, scale_fine: float):
    """Creates dual-scale object/rest-space triplanar f3_impasto_brush_512 sampling (mean ~ 0.50)."""
    def sample_scale(sc: float, off: tuple[float, float, float]):
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Location"].default_value = off
        mp.inputs["Scale"].default_value = (sc, sc, sc)
        nt.links.new(coord_sock, mp.inputs["Vector"])

        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = brush_img
        tex.projection = "BOX"
        tex.projection_blend = 0.28
        tex.extension = "REPEAT"
        nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
        return tex.outputs["Color"]

    c_coarse = sample_scale(scale_coarse, (0.0, 0.0, 0.0))
    c_fine = sample_scale(scale_fine, (0.37, 0.61, 0.19))

    # Blend 62% coarse + 38% fine brush into unified scalar height/value signal in [0..1]
    mix_b = nt.nodes.new("ShaderNodeMix")
    mix_b.data_type = "FLOAT"
    mix_b.inputs["Factor"].default_value = 0.38
    nt.links.new(c_coarse, mix_b.inputs["A"])
    nt.links.new(c_fine, mix_b.inputs["B"])
    return mix_b.outputs["Result"], c_coarse, c_fine


def upgrade_e5_material_closeup_lod(mat, brush_img, cfg: dict):
    """
    Mean-preserving close-up Style E LOD upgrade for an existing locked Mat_E5_* shader:
      - Switches skinned material coordinates to rest-pose-locked `Generated` (ORCO) -> 0 swimming!
      - Injects dual-scale triplanar `f3_impasto_brush_512.png` brushwork (pigment value + warm/cool shift + bump)
      - Adds material-specific close-up relief (linen cross-weave & folds, leather grain, hair fiber, hammered bronze)
      - Adds true Cycles `Ambient Occlusion` crevice depth (clamped & mean-balanced so ~1.71x outdoor->indoor curve holds!)
      - Re-wires upgraded `Bump.Normal` into the L4 portal skylight & oil-lamp fill nodes so indoor lighting rakes across texture!
    """
    nt = mat.node_tree
    if any(n.name == "E8_LOD_Upgraded" for n in nt.nodes):
        return
    marker = nt.nodes.new("ShaderNodeValue")
    marker.name = "E8_LOD_Upgraded"
    marker.outputs[0].default_value = 1.0

    tex_coord = next((n for n in nt.nodes if n.type == "TEX_COORD"), None)
    if tex_coord is None:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    bump_node = next((n for n in nt.nodes if n.type == "BUMP"), None)
    if bump_node is None:
        geom0 = next((n for n in nt.nodes if n.type == "NEW_GEOMETRY"), None)
        if geom0 is None:
            geom0 = nt.nodes.new("ShaderNodeNewGeometry")
        bump_node = nt.nodes.new("ShaderNodeBump")
        orig_n_targets = [lnk.to_socket for lnk in geom0.outputs["Normal"].links]
        for lnk in list(geom0.outputs["Normal"].links):
            nt.links.remove(lnk)
        nt.links.new(geom0.outputs["Normal"], bump_node.inputs["Normal"])
        for ts in orig_n_targets:
            nt.links.new(bump_node.outputs["Normal"], ts)

    # Find primary pigment Mix node (first RGBA MIX with unlinked A, B and linked Factor)
    pig_mix = None
    for n in nt.nodes:
        if n.type == "MIX" and n.data_type == "RGBA" and n.blend_type == "MIX":
            if n.inputs["Factor"].is_linked and not n.inputs["A"].is_linked and not n.inputs["B"].is_linked:
                # Skip L4 ambient tint (which has B=[1,1,1])
                b = tuple(n.inputs["B"].default_value[:3])
                if not (abs(b[0] - 1.0) < 1e-3 and abs(b[1] - 1.0) < 1e-3 and abs(b[2] - 1.0) < 1e-3):
                    a = tuple(n.inputs["A"].default_value[:3])
                    if not (abs(a[0] - 0.34) < 0.02 and abs(a[1] - 0.29) < 0.02):
                        pig_mix = n
                        break
    if pig_mix is None:
        raise RuntimeError(f"Material {mat.name} missing primary pigment Mix node")

    # Use rest-pose-locked Generated (ORCO) on skinned meshes, Object on rigid meshes!
    use_orco = cfg.get("use_orco", True)
    base_coord_sock = tex_coord.outputs["Generated"] if use_orco else tex_coord.outputs["Object"]

    # Scale ORCO by mesh-representative meter scale so noise frequencies are physically proportioned!
    coord_scale = cfg.get("coord_scale", (0.45, 0.45, 0.45))
    mp_base = nt.nodes.new("ShaderNodeMapping")
    mp_base.inputs["Scale"].default_value = coord_scale
    nt.links.new(base_coord_sock, mp_base.inputs["Vector"])
    stable_coord = mp_base.outputs["Vector"]

    # Rewire existing TEX_NOISE inputs to stable_coord (eliminates world-space noise swimming!)
    for n in nt.nodes:
        if n.type == "TEX_NOISE":
            nt.links.new(stable_coord, n.inputs["Vector"])

    # Dual-scale triplanar f3_impasto_brush_512.png brushwork
    brush_val, brush_c, brush_f = add_triplanar_impasto_nodes(
        nt, stable_coord, brush_img,
        scale_coarse=cfg.get("brush_coarse", 3.4),
        scale_fine=cfg.get("brush_fine", 9.5),
    )

    # Material-specific procedural micro-relief height
    relief_kind = cfg.get("relief_kind", "impasto")
    relief_sock = brush_val
    if relief_kind == "linen":
        # Broad painterly drapery folds + subtle organic linen slub (NO high-freq chainmail Moire!)
        wf = nt.nodes.new("ShaderNodeTexWave")
        wf.wave_type = "BANDS"
        wf.bands_direction = "Y"
        wf.inputs["Scale"].default_value = 2.6
        wf.inputs["Distortion"].default_value = 3.0
        wf.inputs["Detail"].default_value = 2.5
        nt.links.new(stable_coord, wf.inputs["Vector"])

        wn = nt.nodes.new("ShaderNodeTexNoise")
        wn.inputs["Scale"].default_value = 14.0
        wn.inputs["Detail"].default_value = 3.0
        wn.inputs["Roughness"].default_value = 0.55
        nt.links.new(stable_coord, wn.inputs["Vector"])

        m_cf = nt.nodes.new("ShaderNodeMix")
        m_cf.data_type = "FLOAT"
        m_cf.inputs["Factor"].default_value = 0.42
        nt.links.new(wf.outputs["Fac"], m_cf.inputs["A"])
        nt.links.new(wn.outputs["Fac"], m_cf.inputs["B"])

        m_all = nt.nodes.new("ShaderNodeMix")
        m_all.data_type = "FLOAT"
        m_all.inputs["Factor"].default_value = 0.65
        nt.links.new(m_cf.outputs["Result"], m_all.inputs["A"])
        nt.links.new(brush_val, m_all.inputs["B"])
        relief_sock = m_all.outputs["Result"]

    elif relief_kind == "leather":
        v_noi = nt.nodes.new("ShaderNodeTexNoise")
        v_noi.inputs["Scale"].default_value = 18.0
        v_noi.inputs["Detail"].default_value = 4.0
        v_noi.inputs["Roughness"].default_value = 0.58
        nt.links.new(stable_coord, v_noi.inputs["Vector"])
        m_all = nt.nodes.new("ShaderNodeMix")
        m_all.data_type = "FLOAT"
        m_all.inputs["Factor"].default_value = 0.62
        nt.links.new(v_noi.outputs["Fac"], m_all.inputs["A"])
        nt.links.new(brush_val, m_all.inputs["B"])
        relief_sock = m_all.outputs["Result"]

    elif relief_kind == "hair":
        # Soft painterly hair/beard brush massing (no concentric ring aliasing!)
        mp_h = nt.nodes.new("ShaderNodeMapping")
        mp_h.inputs["Scale"].default_value = (1.5, 1.5, 0.55)
        nt.links.new(stable_coord, mp_h.inputs["Vector"])
        nh = nt.nodes.new("ShaderNodeTexNoise")
        nh.inputs["Scale"].default_value = 10.0
        nh.inputs["Detail"].default_value = 4.0
        nh.inputs["Roughness"].default_value = 0.62
        nt.links.new(mp_h.outputs["Vector"], nh.inputs["Vector"])
        m_all = nt.nodes.new("ShaderNodeMix")
        m_all.data_type = "FLOAT"
        m_all.inputs["Factor"].default_value = 0.58
        nt.links.new(nh.outputs["Fac"], m_all.inputs["A"])
        nt.links.new(brush_val, m_all.inputs["B"])
        relief_sock = m_all.outputs["Result"]

    elif relief_kind == "wood_oak":
        # Long, sweeping horizontal Mediterranean oak wood grain matching the oil-painted bench!
        mp_w = nt.nodes.new("ShaderNodeMapping")
        mp_w.inputs["Scale"].default_value = (0.45, 0.45, 3.6)
        nt.links.new(stable_coord, mp_w.inputs["Vector"])
        ww = nt.nodes.new("ShaderNodeTexWave")
        ww.wave_type = "BANDS"
        ww.bands_direction = "Z"
        ww.inputs["Scale"].default_value = 2.8
        ww.inputs["Distortion"].default_value = 3.8
        ww.inputs["Detail"].default_value = 3.0
        ww.inputs["Detail Scale"].default_value = 1.4
        nt.links.new(mp_w.outputs["Vector"], ww.inputs["Vector"])
        m_all = nt.nodes.new("ShaderNodeMix")
        m_all.data_type = "FLOAT"
        m_all.inputs["Factor"].default_value = 0.52
        nt.links.new(ww.outputs["Fac"], m_all.inputs["A"])
        nt.links.new(brush_val, m_all.inputs["B"])
        relief_sock = m_all.outputs["Result"]

    # Feed upgraded combined micro-relief into Bump node
    bump_node.inputs["Strength"].default_value = cfg.get("bump_strength", 0.48)
    bump_node.inputs["Distance"].default_value = cfg.get("bump_dist", 0.012)
    nt.links.new(relief_sock, bump_node.inputs["Height"])

    # CRITICAL: Re-wire L4 spatial splice's un-bumped Geometry.001.Normal -> Bump.Normal!
    for n in nt.nodes:
        if n.type == "NEW_GEOMETRY" and n.name != "Geometry":
            for lnk in list(n.outputs["Normal"].links):
                to_sock = lnk.to_socket
                nt.links.remove(lnk)
                nt.links.new(bump_node.outputs["Normal"], to_sock)

    # Upgrade pigment albedo right after pig_mix (MEAN-PRESERVING ~1.00x multiplier!)
    orig_pig_targets = [lnk.to_socket for lnk in pig_mix.outputs["Result"].links]
    for lnk in list(pig_mix.outputs["Result"].links):
        nt.links.remove(lnk)

    # 1) Broaden subtle warm/cool oil-painting brush tint around mean 1.00
    warm_col = cfg.get("brush_warm_mul", (1.13, 1.09, 1.02))
    cool_col = cfg.get("brush_cool_mul", (0.87, 0.90, 0.96))
    mr_b = nt.nodes.new("ShaderNodeMapRange")
    mr_b.clamp = True
    mr_b.inputs["From Min"].default_value = 0.18
    mr_b.inputs["From Max"].default_value = 0.82
    nt.links.new(relief_sock, mr_b.inputs["Value"])

    tint_mix = nt.nodes.new("ShaderNodeMix")
    tint_mix.data_type = "RGBA"
    tint_mix.blend_type = "MIX"
    tint_mix.inputs["A"].default_value = (*cool_col, 1.0)
    tint_mix.inputs["B"].default_value = (*warm_col, 1.0)
    nt.links.new(mr_b.outputs["Result"], tint_mix.inputs["Factor"])

    pig_brushed = nt.nodes.new("ShaderNodeMix")
    pig_brushed.data_type = "RGBA"
    pig_brushed.blend_type = "MULTIPLY"
    pig_brushed.inputs["Factor"].default_value = 1.0
    nt.links.new(pig_mix.outputs["Result"], pig_brushed.inputs["A"])
    nt.links.new(tint_mix.outputs["Result"], pig_brushed.inputs["B"])

    cur_albedo = pig_brushed.outputs["Result"]

    # Optional per-plank vertex color modulation (used on E8_LOD_WoodenCrate!)
    if cfg.get("use_plank_tint", False):
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "E8_PlankTint"
        m_pt = nt.nodes.new("ShaderNodeMix")
        m_pt.data_type = "RGBA"
        m_pt.blend_type = "MULTIPLY"
        m_pt.inputs["Factor"].default_value = 1.0
        nt.links.new(cur_albedo, m_pt.inputs["A"])
        nt.links.new(attr.outputs["Color"], m_pt.inputs["B"])
        cur_albedo = m_pt.outputs["Result"]

    # 2) True Cycles Geometric Ambient Occlusion crevice shading (mean-balanced!)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = cfg.get("ao_samples", 4)
    ao.inside = False
    ao.only_local = cfg.get("ao_only_local", False)
    ao.inputs["Distance"].default_value = cfg.get("ao_dist", 0.14)

    ao_min = cfg.get("ao_min", 0.68)
    ao_max = cfg.get("ao_max", 1.06)
    ao_mr = nt.nodes.new("ShaderNodeMapRange")
    ao_mr.interpolation_type = "SMOOTHSTEP"
    ao_mr.clamp = True
    ao_mr.inputs["From Min"].default_value = 0.25
    ao_mr.inputs["From Max"].default_value = 0.98
    ao_mr.inputs["To Min"].default_value = 0.0
    ao_mr.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], ao_mr.inputs["Value"])

    # Slightly warmer umber shadow in crevices vs clean highlight on exposed planes
    ao_tint = nt.nodes.new("ShaderNodeMix")
    ao_tint.data_type = "RGBA"
    ao_tint.blend_type = "MIX"
    ao_tint.inputs["A"].default_value = (ao_min * 0.96, ao_min * 0.92, ao_min * 0.88, 1.0)
    ao_tint.inputs["B"].default_value = (ao_max, ao_max, ao_max, 1.0)
    nt.links.new(ao_mr.outputs["Result"], ao_tint.inputs["Factor"])

    pig_ao = nt.nodes.new("ShaderNodeMix")
    pig_ao.data_type = "RGBA"
    pig_ao.blend_type = "MULTIPLY"
    pig_ao.inputs["Factor"].default_value = 1.0
    nt.links.new(cur_albedo, pig_ao.inputs["A"])
    nt.links.new(ao_tint.outputs["Result"], pig_ao.inputs["B"])
    cur_albedo = pig_ao.outputs["Result"]

    # 3) Subtle edge-wear highlight via Geometry.Pointiness (crisp plank edges, belt edges, bronze rims!)
    edge_boost = cfg.get("edge_wear_boost", 0.0)
    if edge_boost > 1e-4:
        g_pt = nt.nodes.new("ShaderNodeNewGeometry")
        mr_pt = nt.nodes.new("ShaderNodeMapRange")
        mr_pt.interpolation_type = "SMOOTHSTEP"
        mr_pt.clamp = True
        mr_pt.inputs["From Min"].default_value = 0.515
        mr_pt.inputs["From Max"].default_value = 0.585
        mr_pt.inputs["To Min"].default_value = 1.0
        mr_pt.inputs["To Max"].default_value = 1.0 + edge_boost
        nt.links.new(g_pt.outputs["Pointiness"], mr_pt.inputs["Value"])

        comb_e = nt.nodes.new("ShaderNodeCombineColor")
        nt.links.new(mr_pt.outputs["Result"], comb_e.inputs["Red"])
        nt.links.new(mr_pt.outputs["Result"], comb_e.inputs["Green"])
        nt.links.new(mr_pt.outputs["Result"], comb_e.inputs["Blue"])

        pig_edge = nt.nodes.new("ShaderNodeMix")
        pig_edge.data_type = "RGBA"
        pig_edge.blend_type = "MULTIPLY"
        pig_edge.inputs["Factor"].default_value = 1.0
        nt.links.new(cur_albedo, pig_edge.inputs["A"])
        nt.links.new(comb_e.outputs["Color"], pig_edge.inputs["B"])
        cur_albedo = pig_edge.outputs["Result"]

    # Re-connect upgraded albedo to ALL original downstream sockets!
    for ts in orig_pig_targets:
        nt.links.new(cur_albedo, ts)


# =============================================================================
# 2. EXPERIMENT 1: CLOSE-UP LOD WOODEN CRATE (STRICTLY INSIDE +-0.20x0.27x0.18!)
# =============================================================================
def add_beveled_box(bm: bmesh.types.BMesh, center, half_ext, bevel_w: float = 0.0022, mat_idx: int = 0, tint=(1.0, 1.0, 1.0), color_layer=None):
    cx, cy, cz = center
    hx, hy, hz = half_ext
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x = cx + v.co.x * (2.0 * hx)
        v.co.y = cy + v.co.y * (2.0 * hy)
        v.co.z = cz + v.co.z * (2.0 * hz)
    orig_faces = list({f for v in verts for f in v.link_faces})
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0.0:
        b_ret = bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=1, affect="EDGES", clamp_overlap=True)
        faces = list({f for f in orig_faces if f.is_valid} | {f for f in b_ret.get("faces", []) if f.is_valid})
    else:
        faces = orig_faces
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        if color_layer is not None:
            for lp in f.loops:
                lp[color_layer] = (tint[0], tint[1], tint[2], 1.0)


def add_rivet_dome(bm: bmesh.types.BMesh, pos, normal, radius: float = 0.0055, height: float = 0.0022, mat_idx: int = 1, color_layer=None):
    n = Vector(normal).normalized()
    up = Vector((0, 0, 1))
    rot = up.rotation_difference(n).to_matrix().to_4x4()
    ret = bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=4, radius=radius)
    verts = ret["verts"]
    for v in verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
        else:
            v.co.z = v.co.z * (height / radius)
        v.co = (rot @ v.co) + Vector(pos)
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
        if color_layer is not None:
            for lp in f.loops:
                lp[color_layer] = (1.0, 1.0, 1.0, 1.0)


def build_closeup_lod_wooden_crate(crate_ref_obj, mat_oak_lod, mat_bronze_lod, mat_rope_lod):
    """
    Creates `E8_LOD_WoodenCrate` parented strictly to `E0_Wooden_Crate` (identity local transform).
    Every single vertex is mathematically clamped inside [-0.200,+0.200] x [-0.270,+0.270] x [-0.180,+0.180]
    preserving hand SDF contact and f038 0.000 mm bench rest!
    """
    HX, HY, HZ = 0.200, 0.270, 0.180
    bm = bmesh.new()
    clayer = bm.loops.layers.color.new("E8_PlankTint")

    # 1. Recessed dark oak shadow core so 3.5 mm plank seams show crisp natural dark lines!
    add_beveled_box(bm, (0.0, 0.0, 0.0), (HX - 0.011, HY - 0.011, HZ - 0.011), bevel_w=0.0, mat_idx=0, tint=(0.45, 0.40, 0.36), color_layer=clayer)

    # Plank tint palette (warm Mediterranean weathered oak planks matching the cargo bench!)
    plank_tints = [
        (1.06, 1.02, 0.96),
        (0.92, 0.89, 0.85),
        (1.02, 0.97, 0.90),
        (0.88, 0.84, 0.80),
    ]

    # 2. Horizontal beveled oak planks on +/-Y long faces (4 planks each)
    n_planks = 4
    z_span = 2.0 * (HZ - 0.022)
    pz_h = (z_span / n_planks) * 0.5 - 0.0022
    for sy in (-1.0, +1.0):
        for i in range(n_planks):
            zc = -(HZ - 0.022) + (i + 0.5) * (z_span / n_planks)
            t = plank_tints[(i + (0 if sy > 0 else 2)) % 4]
            add_beveled_box(
                bm, (0.0, sy * (HY - 0.0095), zc),
                (HX - 0.020, 0.0055, pz_h), bevel_w=0.0024, mat_idx=0, tint=t, color_layer=clayer
            )

    # 3. Horizontal beveled oak planks on +/-X short faces (4 planks each)
    for sx in (-1.0, +1.0):
        for i in range(n_planks):
            zc = -(HZ - 0.022) + (i + 0.5) * (z_span / n_planks)
            t = plank_tints[(i + (1 if sx > 0 else 3)) % 4]
            add_beveled_box(
                bm, (sx * (HX - 0.0095), 0.0, zc),
                (0.0055, HY - 0.020, pz_h), bevel_w=0.0024, mat_idx=0, tint=t, color_layer=clayer
            )

    # 4. Top (+Z) and Bottom (-Z) beveled oak lid planks (4 boards running along Y!)
    x_span = 2.0 * (HX - 0.022)
    px_h = (x_span / n_planks) * 0.5 - 0.0022
    for sz in (-1.0, +1.0):
        for i in range(n_planks):
            xc = -(HX - 0.022) + (i + 0.5) * (x_span / n_planks)
            t = plank_tints[(i + (0 if sz > 0 else 1)) % 4]
            add_beveled_box(
                bm, (xc, 0.0, sz * (HZ - 0.0095)),
                (px_h, HY - 0.020, 0.0055), bevel_w=0.0024, mat_idx=0, tint=t, color_layer=clayer
            )

    # 5. Heavy framed oak corner posts & top/bottom perimeter rails (outer face at +-0.1975/0.2675/0.1785, bottom exact -0.180!)
    frame_tint = (0.86, 0.82, 0.77)
    b_t = 0.017
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            add_beveled_box(
                bm, (sx * (HX - b_t - 0.0025), sy * (HY - b_t - 0.0025), 0.0),
                (b_t, b_t, HZ - 0.0025), bevel_w=0.0028, mat_idx=0, tint=frame_tint, color_layer=clayer
            )
    # Horizontal top/bottom rails along X & Y (bottom rail sits flush at z = -0.1800 -> 0.000 mm bench gap!)
    for sz in (-1.0, +1.0):
        z_rail = sz * (HZ - 0.0155) if sz > 0 else -(HZ - 0.0145)
        hz_rail = 0.0135 if sz > 0 else 0.0145
        for sy in (-1.0, +1.0):
            add_beveled_box(
                bm, (0.0, sy * (HY - 0.0145), z_rail),
                (HX - 0.003, 0.012, hz_rail), bevel_w=0.0022, mat_idx=0, tint=frame_tint, color_layer=clayer
            )
        for sx in (-1.0, +1.0):
            add_beveled_box(
                bm, (sx * (HX - 0.0145), 0.0, z_rail),
                (0.012, HY - 0.003, hz_rail), bevel_w=0.0022, mat_idx=0, tint=frame_tint, color_layer=clayer
            )
    # Center vertical reinforcing batten on the two long +/-Y faces
    for sy in (-1.0, +1.0):
        add_beveled_box(
            bm, (0.0, sy * (HY - 0.0065), 0.0),
            (0.015, 0.0045, HZ - 0.018), bevel_w=0.0020, mat_idx=0, tint=(0.82, 0.78, 0.72), color_layer=clayer
        )

    # 6. Eight Cast-Bronze Corner L-Brackets + 48 Domed Cast-Bronze Rivets (flush inside +-0.200x0.270x0.180!)
    br_thick = 0.0024
    arm_len = 0.056
    arm_w = 0.0155
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            for sz in (-1.0, +1.0):
                # Strap along X on +/-Y face
                cx = sx * (HX - arm_len * 0.5 - 0.0025)
                cy = sy * (HY - br_thick - 0.0005)
                cz = sz * (HZ - arm_w - 0.003)
                add_beveled_box(bm, (cx, cy, cz), (arm_len * 0.5, br_thick, arm_w), bevel_w=0.001, mat_idx=1, tint=(1, 1, 1), color_layer=clayer)
                # Strap along Y on +/-X face
                cx2 = sx * (HX - br_thick - 0.0005)
                cy2 = sy * (HY - arm_len * 0.5 - 0.0025)
                add_beveled_box(bm, (cx2, cy2, cz), (br_thick, arm_len * 0.5, arm_w), bevel_w=0.001, mat_idx=1, tint=(1, 1, 1), color_layer=clayer)
                # Strap along Z on corner vertical post
                cz3 = sz * (HZ - arm_len * 0.5 - 0.0025)
                add_beveled_box(bm, (sx * (HX - arm_w - 0.003), sy * (HY - br_thick - 0.0005), cz3), (arm_w, br_thick, arm_len * 0.5), bevel_w=0.001, mat_idx=1, tint=(1, 1, 1), color_layer=clayer)
                add_beveled_box(bm, (sx * (HX - br_thick - 0.0005), sy * (HY - arm_w - 0.003), cz3), (br_thick, arm_w, arm_len * 0.5), bevel_w=0.001, mat_idx=1, tint=(1, 1, 1), color_layer=clayer)
                # Top corner bronze cap (skip bottom so crate rests flat at Z=-0.180!)
                if sz > 0:
                    add_beveled_box(
                        bm, (sx * (HX - arm_len * 0.42 - 0.0025), sy * (HY - arm_w - 0.003), HZ - br_thick - 0.0005),
                        (arm_len * 0.42, arm_w, br_thick), bevel_w=0.001, mat_idx=1, tint=(1, 1, 1), color_layer=clayer
                    )
                # Domed rivets (6 per corner = 48 total!)
                for r_off in (0.018, 0.044):
                    add_rivet_dome(bm, (sx * (HX - r_off), sy * (HY - 0.0024), cz), (0.0, sy, 0.0), radius=0.0048, height=0.0022, mat_idx=1, color_layer=clayer)
                    add_rivet_dome(bm, (sx * (HX - 0.0024), sy * (HY - r_off), cz), (sx, 0.0, 0.0), radius=0.0048, height=0.0022, mat_idx=1, color_layer=clayer)
                add_rivet_dome(bm, (sx * (HX - 0.018), sy * (HY - 0.0024), sz * (HZ - 0.042)), (0.0, sy, 0.0), radius=0.0048, height=0.0022, mat_idx=1, color_layer=clayer)
                add_rivet_dome(bm, (sx * (HX - 0.0024), sy * (HY - 0.018), sz * (HZ - 0.042)), (sx, 0.0, 0.0), radius=0.0048, height=0.0022, mat_idx=1, color_layer=clayer)

    # 7. Braided Hemp Rope Carry Loops on +/-X short ends (flush strictly within +-0.200!)
    for sx in (-1.0, +1.0):
        # Curved rope loop arching gently down from two bronze grommets
        n_seg = 14
        r_tube = 0.0055
        pts = []
        for k in range(n_seg + 1):
            t = k / n_seg
            ang = math.pi * t
            yy = -0.055 + 0.110 * t
            zz = 0.045 - 0.036 * math.sin(ang)
            xx = sx * (HX - 0.0072)
            pts.append(Vector((xx, yy, zz)))
        ring_loops = []
        for k, pt in enumerate(pts):
            tang = (pts[min(k + 1, n_seg)] - pts[max(k - 1, 0)]).normalized()
            n1 = Vector((sx, 0.0, 0.0))
            n2 = tang.cross(n1).normalized()
            n1 = n2.cross(tang).normalized()
            ring = []
            for j in range(6):
                a = 2.0 * math.pi * j / 6
                vco = pt + (n1 * math.cos(a) + n2 * math.sin(a)) * r_tube
                ring.append(bm.verts.new(vco))
            ring_loops.append(ring)
        for k in range(n_seg):
            for j in range(6):
                jn = (j + 1) % 6
                f = bm.faces.new((ring_loops[k][j], ring_loops[k][jn], ring_loops[k + 1][jn], ring_loops[k + 1][j]))
                f.material_index = 2
                f.smooth = True
                for lp in f.loops:
                    lp[clayer] = (1.0, 1.0, 1.0, 1.0)

    # STRICT MATHEMATICAL CLAMP inside [-HX,+HX] x [-HY,+HY] x [-HZ,+HZ]
    for v in bm.verts:
        v.co.x = max(-HX, min(HX, v.co.x))
        v.co.y = max(-HY, min(HY, v.co.y))
        v.co.z = max(-HZ, min(HZ, v.co.z))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("E8_LOD_WoodenCrate_Mesh")
    bm.to_mesh(me)
    bm.free()

    me.materials.append(mat_oak_lod)
    me.materials.append(mat_bronze_lod)
    me.materials.append(mat_rope_lod)

    obj = bpy.data.objects.new("E8_LOD_WoodenCrate", me)
    bpy.data.collections["M1_Dynamic_Actors_E2E5"].objects.link(obj)
    obj.parent = crate_ref_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.pass_index = 201

    # Verify outer envelope exactness!
    co = np.array([list(v.co) for v in me.vertices])
    env_ok = (
        abs(co[:, 0].min() - (-HX)) <= 0.003 and abs(co[:, 0].max() - HX) <= 0.003
        and co[:, 0].min() >= -HX - 1e-6 and co[:, 0].max() <= HX + 1e-6
        and co[:, 1].min() >= -HY - 1e-6 and co[:, 1].max() <= HY + 1e-6
        and co[:, 2].min() >= -HZ - 1e-6 and co[:, 2].max() <= HZ + 1e-6
        and abs(co[:, 2].min() - (-HZ)) <= 1e-5
    )
    return obj, {
        "verts": len(me.vertices),
        "polys": len(me.polygons),
        "bbox_min": [round(float(x), 6) for x in co.min(axis=0)],
        "bbox_max": [round(float(x), 6) for x in co.max(axis=0)],
        "strict_envelope_pass": bool(env_ok),
    }


# =============================================================================
# 3. EXPERIMENT 1: CLOSE-UP SKINNED MICRO-DETAIL ON PORTER (ZERO RIG DRIFT!)
# =============================================================================
def create_skinned_detail_object(name: str, bm: bmesh.types.BMesh, mats: list, arm_obj, bone_weights: dict[str, float], pass_index: int = 101):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    bpy.data.collections["M1_Dynamic_Actors_E2E5"].objects.link(obj)
    obj.parent = arm_obj
    obj.pass_index = pass_index
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    v_indices = list(range(len(me.vertices)))
    for bname, w in bone_weights.items():
        vg = obj.vertex_groups.new(name=bname)
        vg.add(v_indices, float(w), "REPLACE")
    return obj


def build_porter_closeup_lod_details(arm_obj):
    """
    Adds tailored close-up micro-geometry details skinned strictly to unmodified existing bones
    of `E2_WorkerRig` (belt buckle/studs, collar & shoulder braided trim, leather wrist guards,
    sandal ankle wraps, brow/ear/beard tuft sculptural accents).
    """
    mat_bronze = bpy.data.materials["Mat_E5_Bronze"]
    mat_leather = bpy.data.materials["Mat_E5_Leather"]
    mat_terracotta = bpy.data.materials["Mat_E5_TerracottaCloth"]
    mat_indigo = bpy.data.materials["Mat_E5_IndigoTrim"]
    mat_skin = bpy.data.materials["Mat_E5_Skin"]
    mat_hair = bpy.data.materials["Mat_E5_Hair"]

    created = []

    # 1. Cast-Bronze Belt Buckle, Keeper Loops & Studs around E5_Mod_BeltAndPouch (z ~ 0.995)
    bm = bmesh.new()
    # Rectangular cast-bronze buckle frame on front of waist belt (x = +0.168, y = 0.0, z = 0.995)
    bx, bz = 0.168, 0.996
    add_beveled_box(bm, (bx, 0.0, bz + 0.022), (0.008, 0.032, 0.006), bevel_w=0.002, mat_idx=0)
    add_beveled_box(bm, (bx, 0.0, bz - 0.022), (0.008, 0.032, 0.006), bevel_w=0.002, mat_idx=0)
    add_beveled_box(bm, (bx, +0.028, bz), (0.008, 0.006, 0.026), bevel_w=0.002, mat_idx=0)
    add_beveled_box(bm, (bx, -0.028, bz), (0.008, 0.006, 0.026), bevel_w=0.002, mat_idx=0)
    # Buckle tongue pin
    add_beveled_box(bm, (bx + 0.005, 0.0, bz), (0.004, 0.026, 0.0035), bevel_w=0.001, mat_idx=0)
    # Leather belt keeper loop next to buckle
    add_beveled_box(bm, (bx - 0.005, -0.046, bz), (0.011, 0.009, 0.030), bevel_w=0.002, mat_idx=1)
    # 10 domed cast-bronze belt studs encircling waist belt (elliptical waist rx=0.155, ry=0.195)
    for k in range(10):
        ang = math.radians(32 + k * 33)
        sx = 0.156 * math.cos(ang)
        sy = 0.194 * math.sin(ang)
        nx, ny = math.cos(ang), math.sin(ang)
        add_rivet_dome(bm, (sx, sy, bz), (nx, ny, 0.0), radius=0.0075, height=0.0045, mat_idx=0)
    # Bronze clasp button on hip pouch (right side y ~ -0.196, z ~ 0.945)
    add_rivet_dome(bm, (0.035, -0.196, 0.945), (0.15, -0.98, 0.0), radius=0.010, height=0.006, mat_idx=0)
    created.append(create_skinned_detail_object("E8_LOD_Porter_BeltHardware", bm, [mat_bronze, mat_leather], arm_obj, {"pelvis": 0.65, "spine_lower": 0.35}))

    # 2. Braided Neckline Collar Band & Bronze Shoulder Clasp (`spine_upper`)
    bm = bmesh.new()
    n_c = 28
    r_tube = 0.0085
    c_loops = []
    for k in range(n_c):
        a = 2.0 * math.pi * k / n_c
        # Snug elliptical collar hugging the actual tunic neckline edge cleanly at z ~ 1.418
        px = 0.014 + 0.104 * math.cos(a)
        py = 0.116 * math.sin(a)
        pz = 1.418 - 0.024 * max(0.0, math.cos(a))
        pt = Vector((px, py, pz))
        tang = Vector((-0.104 * math.sin(a), 0.116 * math.cos(a), 0.0)).normalized()
        rad = Vector((math.cos(a), math.sin(a), 0.15)).normalized()
        upv = tang.cross(rad).normalized()
        ring = []
        for j in range(6):
            ja = 2.0 * math.pi * j / 6
            ring.append(bm.verts.new(pt + (rad * math.cos(ja) + upv * math.sin(ja)) * r_tube))
        c_loops.append(ring)
    for k in range(n_c):
        kn = (k + 1) % n_c
        for j in range(6):
            jn = (j + 1) % 6
            f = bm.faces.new((c_loops[k][j], c_loops[k][jn], c_loops[kn][jn], c_loops[kn][j]))
            f.material_index = 0 if (j % 2 == 0) else 1
            f.smooth = True
    # Bronze fibula clasp pin holding shoulder cloth on right shoulder
    add_rivet_dome(bm, (0.048, -0.135, 1.425), (0.35, -0.35, 0.85), radius=0.013, height=0.006, mat_idx=2)
    created.append(create_skinned_detail_object("E8_LOD_Porter_CollarAndClasp", bm, [mat_terracotta, mat_indigo, mat_bronze], arm_obj, {"spine_upper": 1.0}))

    # 3. Leather Wrist Bracer Wraps on Forearms (`forearm_L` & `forearm_R`)
    for side, sgn, bname in (("L", +1.0, "forearm_L"), ("R", -1.0, "forearm_R")):
        bm = bmesh.new()
        n_w = 16
        for z0, z1, r0, r1 in ((0.865, 0.928, 0.036, 0.041),):
            rings = []
            for iz, (zv, rv) in enumerate([(z0, r0), (0.5 * (z0 + z1), 0.5 * (r0 + r1) + 0.002), (z1, r1)]):
                t = (1.090 - zv) / (1.090 - 0.828)
                cx = -0.02 * (1.0 - t)
                cy = sgn * (0.254 + 0.018 * t)
                ring = [bm.verts.new(Vector((cx + rv * math.cos(2 * math.pi * k / n_w), cy + rv * math.sin(2 * math.pi * k / n_w), zv))) for k in range(n_w)]
                rings.append(ring)
            for ri in range(len(rings) - 1):
                for k in range(n_w):
                    kn = (k + 1) % n_w
                    f = bm.faces.new((rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]))
                    f.material_index = 0
                    f.smooth = True
            add_rivet_dome(bm, (-0.004, sgn * (0.268 + 0.039), 0.885), (0.0, sgn, 0.0), radius=0.005, height=0.003, mat_idx=1)
            add_rivet_dome(bm, (-0.004, sgn * (0.268 + 0.040), 0.910), (0.0, sgn, 0.0), radius=0.005, height=0.003, mat_idx=1)
        created.append(create_skinned_detail_object(f"E8_LOD_Porter_WristBracer_{side}", bm, [mat_leather, mat_bronze], arm_obj, {bname: 1.0}))

    # 4. Sandal Ankle Leather Wraps & Bronze Eyelets (`foot_L` & `foot_R`, strictly Z >= 0.050 -> zero sole contact change!)
    for side, sgn, bname in (("L", +1.0, "foot_L"), ("R", -1.0, "foot_R")):
        bm = bmesh.new()
        cy = sgn * 0.095
        n_a = 16
        rings = []
        for zv, rv in ((0.058, 0.049), (0.082, 0.046), (0.102, 0.048)):
            ring = [bm.verts.new(Vector((0.006 + rv * math.cos(2 * math.pi * k / n_a), cy + rv * 0.92 * math.sin(2 * math.pi * k / n_a), zv))) for k in range(n_a)]
            rings.append(ring)
        for ri in range(len(rings) - 1):
            for k in range(n_a):
                kn = (k + 1) % n_a
                f = bm.faces.new((rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]))
                f.material_index = 0
                f.smooth = True
        add_rivet_dome(bm, (0.008, cy + sgn * 0.044, 0.080), (0.0, sgn, 0.0), radius=0.0055, height=0.003, mat_idx=1)
        created.append(create_skinned_detail_object(f"E8_LOD_Porter_SandalWrap_{side}", bm, [mat_leather, mat_bronze], arm_obj, {bname: 1.0}))

    # 5. Subtle Sculpted Ear Helix & Organic Beard Lock Tufts (`head` bone — no boxy eyebrows!)
    bm = bmesh.new()
    for sy in (-1.0, +1.0):
        # Sculpted ear helix rims
        ret = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.017)
        for v in ret["verts"]:
            v.co.x = -0.005 + v.co.x * 0.62
            v.co.y = sy * 0.090 + v.co.y * 0.38
            v.co.z = 1.622 + v.co.z * 1.12
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.material_index = 1
            f.smooth = True
    # Layered Mediterranean beard lock tufts along chin/jaw for close-up painterly relief
    for k in range(7):
        ang = math.radians(-52 + k * 17.3)
        rx = 0.092 * math.cos(ang)
        ry = 0.072 * math.sin(ang)
        ret = bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.016)
        for v in ret["verts"]:
            v.co.x = rx + v.co.x * 0.72
            v.co.y = ry + v.co.y * 0.85
            v.co.z = 1.546 - 0.010 * math.cos(ang) + v.co.z * 1.35
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.material_index = 0
            f.smooth = True
    created.append(create_skinned_detail_object("E8_LOD_Porter_FaceAndBeardDetail", bm, [mat_hair, mat_skin], arm_obj, {"head": 1.0}))

    return created


# =============================================================================
# 4. EXPERIMENT 2: HERO FOREGROUND CAST-BRONZE PROP GROUP (>= 2.0%, 0 PX OVERLAP!)
# =============================================================================
def build_lathe_mesh(bm: bmesh.types.BMesh, profile_rz: list[tuple[float, float]], n_seg: int = 48,
                     flute_amp: float = 0.0, flute_count: int = 20, flute_z_range: tuple[float, float] = (0.0, 1.0),
                     mat_idx: int = 0, cap_bottom: bool = True, cap_top: bool = False):
    rings = []
    fz0, fz1 = flute_z_range
    for r, z in profile_rz:
        # Smooth flute envelope along Z
        if flute_amp > 0.0 and fz0 < z < fz1:
            t = (z - fz0) / max(1e-5, fz1 - fz0)
            env = math.sin(math.pi * t) ** 1.3
        else:
            env = 0.0
        ring = []
        for k in range(n_seg):
            a = 2.0 * math.pi * k / n_seg
            rf = r + flute_amp * env * math.cos(flute_count * a)
            ring.append(bm.verts.new(Vector((rf * math.cos(a), rf * math.sin(a), z))))
        rings.append(ring)
    for ri in range(len(rings) - 1):
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            f = bm.faces.new((rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]))
            f.material_index = mat_idx
            f.smooth = True
    if cap_bottom and profile_rz[0][0] > 1e-4:
        c = bm.verts.new(Vector((0.0, 0.0, profile_rz[0][1])))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            f = bm.faces.new((rings[0][kn], rings[0][k], c))
            f.material_index = mat_idx
    if cap_top and profile_rz[-1][0] > 1e-4:
        c = bm.verts.new(Vector((0.0, 0.0, profile_rz[-1][1])))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            f = bm.faces.new((rings[-1][k], rings[-1][kn], c))
            f.material_index = mat_idx


def add_swept_tube(bm: bmesh.types.BMesh, pts: list[Vector], radii: list[float], n_circ: int = 12, mat_idx: int = 0, closed: bool = False):
    n = len(pts)
    rings = []
    for k in range(n):
        p_prev = pts[(k - 1) % n] if closed else pts[max(0, k - 1)]
        p_next = pts[(k + 1) % n] if closed else pts[min(n - 1, k + 1)]
        tang = (p_next - p_prev).normalized()
        ref = Vector((0, 0, 1)) if abs(tang.z) < 0.88 else Vector((1, 0, 0))
        n1 = tang.cross(ref).normalized()
        n2 = tang.cross(n1).normalized()
        r = radii[k]
        ring = [bm.verts.new(pts[k] + (n1 * math.cos(2 * math.pi * j / n_circ) + n2 * math.sin(2 * math.pi * j / n_circ)) * r) for j in range(n_circ)]
        rings.append(ring)
    seg_cnt = n if closed else (n - 1)
    for k in range(seg_cnt):
        kn = (k + 1) % n
        for j in range(n_circ):
            jn = (j + 1) % n_circ
            f = bm.faces.new((rings[k][j], rings[k][jn], rings[kn][jn], rings[kn][j]))
            f.material_index = mat_idx
            f.smooth = True


def build_hero_cast_bronze_material(brush_img):
    """
    Style E burnished antique Mediterranean Cast-Bronze shader (State A: clean newly-cast / maintained bronze!)
    driven directly by exact M6-L4 spatial lighting (`SUN_DIR` doorway bounce + cool NW window `L_PORTAL`
    specular & diffuse + warm golden right-wall `LAMP_WORLD` oil-lamp specular & diffuse + hammered impasto
    brushwork + Cycles AO crevice shading -> Narkowicz ACES tonemapping).
    W5 B-channel tarnish + mineral verdigris patina is then applied cleanly on top at runtime!
    """
    name = "Mat_E8_HeroCastBronze"
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    def nd(t):
        return nt.nodes.new(t)

    def mop(op, a, b=None, clamp=False):
        n = nd("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        if isinstance(a, (int, float)):
            n.inputs[0].default_value = float(a)
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                n.inputs[1].default_value = float(b)
            else:
                nt.links.new(b, n.inputs[1])
        return n.outputs[0]

    def vop(op, a, b=None):
        n = nd("ShaderNodeVectorMath")
        n.operation = op
        if isinstance(a, (tuple, list)):
            n.inputs[0].default_value = tuple(a)
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (tuple, list)):
                n.inputs[1].default_value = tuple(b)
            else:
                nt.links.new(b, n.inputs[1])
        return n.outputs["Value"] if op == "DOT_PRODUCT" else n.outputs["Vector"]

    def cmix(fac, a, b, mode="MIX"):
        n = nd("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = mode
        n.clamp_factor = True
        if isinstance(fac, (int, float)):
            n.inputs["Factor"].default_value = float(fac)
        else:
            nt.links.new(fac, n.inputs["Factor"])
        if isinstance(a, (tuple, list)):
            n.inputs["A"].default_value = (*a, 1.0)
        else:
            nt.links.new(a, n.inputs["A"])
        if isinstance(b, (tuple, list)):
            n.inputs["B"].default_value = (*b, 1.0)
        else:
            nt.links.new(b, n.inputs["B"])
        return n.outputs["Result"]

    def scale_rgb(col_sock, scalar_sock):
        comb = nd("ShaderNodeCombineColor")
        nt.links.new(scalar_sock, comb.inputs["Red"])
        nt.links.new(scalar_sock, comb.inputs["Green"])
        nt.links.new(scalar_sock, comb.inputs["Blue"])
        return cmix(1.0, col_sock, comb.outputs["Color"], mode="MULTIPLY")

    geom = nd("ShaderNodeNewGeometry")
    tc = nd("ShaderNodeTexCoord")
    P_w = geom.outputs["Position"]
    V_w = geom.outputs["Incoming"]  # points from surface toward camera

    # Dual-scale triplanar f3_impasto_brush_512 + hammered cast-bronze micro-dimple bump
    brush_val, _, _ = add_triplanar_impasto_nodes(nt, tc.outputs["Object"], brush_img, scale_coarse=3.2, scale_fine=9.2)
    noi_h = nd("ShaderNodeTexNoise")
    noi_h.inputs["Scale"].default_value = 34.0
    noi_h.inputs["Detail"].default_value = 5.0
    noi_h.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Object"], noi_h.inputs["Vector"])

    h_mix = nd("ShaderNodeMix")
    h_mix.data_type = "FLOAT"
    h_mix.inputs["Factor"].default_value = 0.55
    nt.links.new(noi_h.outputs["Fac"], h_mix.inputs["A"])
    nt.links.new(brush_val, h_mix.inputs["B"])

    bump = nd("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.34
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(h_mix.outputs["Result"], bump.inputs["Height"])
    nt.links.new(geom.outputs["Normal"], bump.inputs["Normal"])
    N_w = bump.outputs["Normal"]

    # Cycles AO for deep sculptural flute/rim/boss crevice shading
    ao = nd("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inside = False
    ao.only_local = False
    ao.inputs["Distance"].default_value = 0.16
    ao_mr = nd("ShaderNodeMapRange")
    ao_mr.interpolation_type = "SMOOTHSTEP"
    ao_mr.clamp = True
    ao_mr.inputs["From Min"].default_value = 0.18
    ao_mr.inputs["From Max"].default_value = 0.96
    ao_mr.inputs["To Min"].default_value = 0.22
    ao_mr.inputs["To Max"].default_value = 1.06
    nt.links.new(ao.outputs["AO"], ao_mr.inputs["Value"])

    # Clean State A heavy antique burnished cast bronze base albedo (deep rich copper-tin bronze!)
    albedo_base = cmix(h_mix.outputs["Result"], (0.19, 0.108, 0.036), (0.37, 0.228, 0.080), mode="MIX")
    # Pointiness edge burnish (raised flutes, rims, bosses catch warm burnished bronze gleam!)
    mr_pt = nd("ShaderNodeMapRange")
    mr_pt.interpolation_type = "SMOOTHSTEP"
    mr_pt.clamp = True
    mr_pt.inputs["From Min"].default_value = 0.505
    mr_pt.inputs["From Max"].default_value = 0.58
    mr_pt.inputs["To Min"].default_value = 0.0
    mr_pt.inputs["To Max"].default_value = 0.48
    nt.links.new(geom.outputs["Pointiness"], mr_pt.inputs["Value"])
    albedo_e = cmix(mr_pt.outputs["Result"], albedo_base, (0.58, 0.39, 0.145), mode="MIX")
    albedo = scale_rgb(albedo_e, ao_mr.outputs["Result"])

    # View Fresnel for painterly metallic sheen
    ndv = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, V_w), 0.0)
    fres = mop("POWER", mop("SUBTRACT", 1.0, ndv, clamp=True), 2.8)

    # 1) Ambient hemisphere warehouse bounce (rich dark bronze interior core!)
    sep_n = nd("ShaderNodeSeparateXYZ")
    nt.links.new(N_w, sep_n.inputs["Vector"])
    hemi_t = mop("ADD", mop("MULTIPLY", sep_n.outputs["Z"], 0.5), 0.5, clamp=True)
    hemi_col = cmix(hemi_t, (0.17, 0.125, 0.082), (0.24, 0.29, 0.36), mode="MIX")
    term_amb = cmix(1.0, albedo, hemi_col, mode="MULTIPLY")

    # 2) Cool NW Harbor Window + Doorway Skylight fill (diffuse + two-lobe brushed metallic spec!)
    L_p = (float(L_PORTAL.x), float(L_PORTAL.y), float(L_PORTAL.z))
    ndp = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, L_p), 0.0)
    H_p = vop("NORMALIZE", vop("ADD", L_p, V_w))
    ndh_p = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, H_p), 0.0)
    spec_p = mop("ADD", mop("MULTIPLY", mop("POWER", ndh_p, 12.0), 0.48), mop("MULTIPLY", mop("POWER", ndh_p, 38.0), 0.72))
    diff_p = scale_rgb(cmix(1.0, albedo, (0.68, 0.84, 1.08), mode="MULTIPLY"), mop("MULTIPLY", ndp, 0.48))
    sp_col_p = scale_rgb(cmix(0.32, albedo, (0.86, 0.94, 1.12), mode="MIX"), spec_p)
    term_portal = cmix(1.0, diff_p, sp_col_p, mode="ADD")

    # 3) Warm Doorway Sunlit Stone Bounce (from doorway +U_WH direction)
    L_door = (0.88 * U_WH + 0.35 * V_WH + 0.32 * UP_W).normalized()
    Ld = (float(L_door.x), float(L_door.y), float(L_door.z))
    ndd = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, Ld), 0.0)
    H_d = vop("NORMALIZE", vop("ADD", Ld, V_w))
    ndh_d = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, H_d), 0.0)
    spec_d = mop("ADD", mop("MULTIPLY", mop("POWER", ndh_d, 14.0), 0.52), mop("MULTIPLY", mop("POWER", ndh_d, 40.0), 0.82))
    diff_d = scale_rgb(cmix(1.0, albedo, (1.06, 0.90, 0.66), mode="MULTIPLY"), mop("MULTIPLY", ndd, 0.52))
    sp_col_d = scale_rgb(cmix(0.28, albedo, (1.18, 0.96, 0.64), mode="MIX"), spec_d)
    term_door = cmix(1.0, diff_d, sp_col_d, mode="ADD")

    # 4) Localized Warm Golden Oil-Lamp on Right Wall (`LAMP_WORLD` — gleaming amber bronze highlights!)
    to_lamp = vop("SUBTRACT", (float(LAMP_WORLD.x), float(LAMP_WORLD.y), float(LAMP_WORLD.z)), P_w)
    dist2 = vop("DOT_PRODUCT", to_lamp, to_lamp)
    L_l = vop("NORMALIZE", to_lamp)
    ndl = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, L_l), 0.0)
    att_l = mop("DIVIDE", 1.0, mop("ADD", 0.55, mop("MULTIPLY", dist2, 0.24)))
    H_l = vop("NORMALIZE", vop("ADD", L_l, V_w))
    ndh_l = mop("MAXIMUM", vop("DOT_PRODUCT", N_w, H_l), 0.0)
    spec_l = mop("ADD", mop("MULTIPLY", mop("POWER", ndh_l, 14.0), 0.95), mop("MULTIPLY", mop("POWER", ndh_l, 42.0), 1.95))
    diff_l = scale_rgb(cmix(1.0, albedo, (1.46, 0.84, 0.30), mode="MULTIPLY"), mop("MULTIPLY", mop("MULTIPLY", ndl, att_l), 1.28))
    sp_col_l = scale_rgb(cmix(0.25, albedo, (1.75, 1.12, 0.44), mode="MIX"), mop("MULTIPLY", spec_l, att_l))
    term_lamp = cmix(1.0, diff_l, sp_col_l, mode="ADD")

    # 5) Subtle grazing metallic bronze Fresnel rim (modulated by AO so crevices stay deep!)
    rim_s = mop("MULTIPLY", mop("MULTIPLY", fres, ao_mr.outputs["Result"]), 0.28)
    term_rim = scale_rgb(cmix(0.45, albedo, (0.86, 0.78, 0.64), mode="MIX"), rim_s)

    # Sum all terms & apply Narkowicz ACES tonemapping matching M6-L4 F1 shaders!
    s1 = cmix(1.0, term_amb, term_portal, mode="ADD")
    s2 = cmix(1.0, s1, term_door, mode="ADD")
    s3 = cmix(1.0, s2, term_lamp, mode="ADD")
    s4 = cmix(1.0, s3, term_rim, mode="ADD")
    exp_col = cmix(1.0, s4, (0.76, 0.76, 0.76), mode="MULTIPLY")

    # Exact Narkowicz ACES filmic curve per RGB channel: x*(2.51*x+0.03) / (x*(2.43*x+0.59)+0.14)
    sep = nd("ShaderNodeSeparateColor")
    nt.links.new(exp_col, sep.inputs["Color"])
    comb = nd("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        x = sep.outputs[ch]
        num = mop("MULTIPLY", x, mop("ADD", mop("MULTIPLY", x, 2.51), 0.03))
        den = mop("ADD", mop("MULTIPLY", x, mop("ADD", mop("MULTIPLY", x, 2.43), 0.59)), 0.14)
        nt.links.new(mop("DIVIDE", num, den, clamp=True), comb.inputs[ch])

    em = nd("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    out = nd("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def build_bronze_patina_map_material(brush_img):
    """
    Deterministic 3D-geometry-driven oxidation weight pass for Experiment 2 W5 `B` channel!
    Outputs grayscale Emission in Linear space -> sRGB PNG:
      - High B (0.68..0.96) inside flutes, under rims, around bosses/rivets, upward ledges (verdigris crevices!)
      - Medium B (0.22..0.50) on smooth exposed convex bellies (tarnish that scrubs back at maintenance=0.75!)
      - Modulated by object-space `f3_impasto_brush_512.png` for organic painterly mineral edges!
    """
    name = "Mat_E8_BronzePatinaMap"
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inside = False
    ao.only_local = False
    ao.inputs["Distance"].default_value = 0.14

    def mop(op, a, b=None, clamp=False):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        if isinstance(a, (int, float)):
            n.inputs[0].default_value = float(a)
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                n.inputs[1].default_value = float(b)
            else:
                nt.links.new(b, n.inputs[1])
        return n.outputs[0]

    # 1) Geometric crevice trap = 1 - AO (strong inside flutes, under rims, around bosses/handles!)
    crev_mr = nt.nodes.new("ShaderNodeMapRange")
    crev_mr.interpolation_type = "SMOOTHSTEP"
    crev_mr.clamp = True
    crev_mr.inputs["From Min"].default_value = 0.25
    crev_mr.inputs["From Max"].default_value = 0.96
    crev_mr.inputs["To Min"].default_value = 0.96
    crev_mr.inputs["To Max"].default_value = 0.18
    nt.links.new(ao.outputs["AO"], crev_mr.inputs["Value"])

    # 2) Upward-facing salt-air moisture/condensation deposit (N.z > 0.25)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    up_mr = nt.nodes.new("ShaderNodeMapRange")
    up_mr.interpolation_type = "SMOOTHSTEP"
    up_mr.clamp = True
    up_mr.inputs["From Min"].default_value = 0.18
    up_mr.inputs["From Max"].default_value = 0.88
    up_mr.inputs["To Min"].default_value = 0.0
    up_mr.inputs["To Max"].default_value = 0.36
    nt.links.new(sep_n.outputs["Z"], up_mr.inputs["Value"])

    # 3) Concave pointiness boost (sharp recessed grooves/collars!)
    conc_mr = nt.nodes.new("ShaderNodeMapRange")
    conc_mr.interpolation_type = "SMOOTHSTEP"
    conc_mr.clamp = True
    conc_mr.inputs["From Min"].default_value = 0.495
    conc_mr.inputs["From Max"].default_value = 0.435
    conc_mr.inputs["To Min"].default_value = 0.0
    conc_mr.inputs["To Max"].default_value = 0.34
    nt.links.new(geom.outputs["Pointiness"], conc_mr.inputs["Value"])

    # 4) Painterly impasto brush modulation so mineral patina edges feel hand-painted!
    brush_val, _, _ = add_triplanar_impasto_nodes(nt, tc.outputs["Object"], brush_img, scale_coarse=3.0, scale_fine=8.5)
    b_mod = mop("ADD", 0.78, mop("MULTIPLY", brush_val, 0.44))

    raw_b = mop("ADD", mop("ADD", crev_mr.outputs["Result"], up_mr.outputs["Result"]), conc_mr.outputs["Result"])
    final_b = mop("MULTIPLY", raw_b, b_mod, clamp=True)
    # Keep strictly inside [0.18, 0.97] on genuine bronze so B>0 everywhere on metal!
    clamped_b = mop("MAXIMUM", 0.18, mop("MINIMUM", 0.97, final_b))

    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(clamped_b, comb.inputs["Red"])
    nt.links.new(clamped_b, comb.inputs["Green"])
    nt.links.new(clamped_b, comb.inputs["Blue"])

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def build_hero_bronze_props_collection(mat_hero_bronze):
    """
    Constructs `07_E8_Hero_Bronze_Props` (pass_index = 250) in verified 0-px-actor-overlap zones:
      1) Right foreground limestone floor (u=-1.16, v=-1.33, Z=1.500 m):
         - Monumental Cast-Bronze Harbor Tripod Measure Cauldron (0.64 m tall, fluted belly, bosses, twin handles + rings)
         - 2 stacked Mediterranean Oxhide Cast-Bronze Trade Ingots + Heavy Cast-Bronze Mooring Ring & Shackle
      2) Left near end of wooden cargo bench (u=-3.18, v=+1.56, Z=2.220 m, strictly left of x=255):
         - Tall Fluted Cast-Bronze Harbor Official's Krater/Oinochoe Vessel (0.52 m tall, fluted belly, arched strap handle)
         - 3 graduated cylindrical Cast-Bronze Talent Standard Weights with ring pulls
    """
    col_name = "07_E8_Hero_Bronze_Props"
    if col_name in bpy.data.collections:
        col = bpy.data.collections[col_name]
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(col_name)
        bpy.context.scene.collection.children.link(col)

    created = []

    def finish_obj(name, bm, mat_world):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name + "_Mesh")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat_hero_bronze)
        obj = bpy.data.objects.new(name, me)
        col.objects.link(obj)
        obj.matrix_world = mat_world
        obj.pass_index = 250
        created.append(obj)
        return obj

    # --- 1. Monumental Cast-Bronze Harbor Tripod Measure Cauldron (Right Foreground Floor) ---
    bm = bmesh.new()
    # Sculpted fluted bronze bowl profile (z=0.0 is floor Z=1.500 m; bowl spans z=0.22..0.66 m!)
    cauldron_prof = [
        (0.015, 0.225),
        (0.095, 0.232),
        (0.175, 0.265),
        (0.232, 0.320),
        (0.262, 0.390),
        (0.268, 0.455),
        (0.278, 0.468),  # lower raised bronze girth collar
        (0.264, 0.482),
        (0.256, 0.525),  # recessed archaic frieze band (patina crevice!)
        (0.274, 0.562),  # upper raised shoulder collar
        (0.255, 0.580),
        (0.242, 0.618),  # neck throat
        (0.292, 0.648),  # wide everted molded rim lip
        (0.294, 0.664),
        (0.266, 0.668),
        (0.248, 0.652),  # inner lip groove
        (0.228, 0.570),  # recessed dark bronze interior bowl
        (0.165, 0.360),
        (0.020, 0.255),
    ]
    build_lathe_mesh(
        bm, cauldron_prof, n_seg=48,
        flute_amp=0.011, flute_count=20, flute_z_range=(0.255, 0.455),
        mat_idx=0, cap_bottom=True, cap_top=True
    )
    # 20 embossed cast-bronze dome bosses along the recessed archaic frieze band (z=0.525)
    for k in range(20):
        a = 2.0 * math.pi * k / 20
        add_rivet_dome(bm, (0.256 * math.cos(a), 0.256 * math.sin(a), 0.525), (math.cos(a), math.sin(a), 0.0), radius=0.014, height=0.011, mat_idx=0)
    # 3 sturdy splayed cast-bronze tripod legs with molded knee rings & flat paw feet at z=0.000!
    for k in range(3):
        a = math.radians(25 + k * 120)
        ca, sa = math.cos(a), math.sin(a)
        pts = [
            Vector((0.205 * ca, 0.205 * sa, 0.012)),
            Vector((0.202 * ca, 0.202 * sa, 0.065)),
            Vector((0.188 * ca, 0.188 * sa, 0.155)),
            Vector((0.185 * ca, 0.185 * sa, 0.245)),
            Vector((0.195 * ca, 0.195 * sa, 0.305)),
        ]
        rads = [0.036, 0.026, 0.025, 0.032, 0.036]
        add_swept_tube(bm, pts, rads, n_circ=12, mat_idx=0)
        # Flat bronze foot pad flush on floor z = 0.000
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.048, radius2=0.036, depth=0.024)
        for v in ret["verts"]:
            v.co += Vector((0.205 * ca, 0.205 * sa, 0.012))
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.smooth = True
    # Twin tall upright cast-bronze arch loop handles on opposite sides of the rim (z=0.65..0.80)
    for sgn in (-1.0, +1.0):
        ang0 = math.radians(15) if sgn > 0 else math.radians(195)
        ca, sa = math.cos(ang0), math.sin(ang0)
        tx, ty = -sa, ca
        h_pts = []
        h_rads = []
        for k in range(15):
            t = k / 14.0
            phi = math.pi * t
            rad_r = 0.268 + 0.014 * math.sin(phi)
            lat = 0.072 * math.cos(phi)
            zz = 0.650 + 0.135 * math.sin(phi)
            h_pts.append(Vector((rad_r * ca + lat * tx, rad_r * sa + lat * ty, zz)))
            h_rads.append(0.017 + 0.005 * math.sin(phi))
        add_swept_tube(bm, h_pts, h_rads, n_circ=10, mat_idx=0)
        # Hanging heavy cast-bronze carry ring below each handle!
        ring_ctr = Vector((0.285 * ca, 0.285 * sa, 0.515))
        r_pts = []
        r_rads = []
        for k in range(20):
            phi = 2.0 * math.pi * k / 20
            p = ring_ctr + Vector((0.016 * ca, 0.016 * sa, 0.0)) + Vector((tx * 0.062 * math.cos(phi), ty * 0.062 * math.cos(phi), 0.062 * math.sin(phi)))
            r_pts.append(p)
            r_rads.append(0.0115)
        add_swept_tube(bm, r_pts, r_rads, n_circ=8, mat_idx=0, closed=True)
        # Ring mount lug
        add_rivet_dome(bm, (0.268 * ca, 0.268 * sa, 0.568), (ca, sa, 0.0), radius=0.022, height=0.022, mat_idx=0)

    # Clamp lowest vertex >= 0.000 exact!
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    finish_obj("E8_Bronze_TripodCauldron", bm, wh_matrix(-1.14, -1.28, Z_FLOOR, yaw_rel_rad=math.radians(18)))

    # --- 2. Stacked Cast-Bronze Oxhide Trade Ingots + Heavy Mooring Ring Shackle (Right Foreground Floor) ---
    bm = bmesh.new()
    def add_oxhide_ingot(offset: Vector, yaw_rad: float):
        # Classic 4-horned Bronze-Age Mediterranean oxhide copper/bronze trade ingot (~0.36 x 0.24 x 0.048 m)
        rot = Matrix.Rotation(yaw_rad, 3, "Z")
        nx, ny = 10, 8
        lx, ly, hz = 0.175, 0.115, 0.026
        top_grid, bot_grid = [], []
        for ix in range(nx + 1):
            u = -1.0 + 2.0 * ix / nx
            row_t, row_b = [], []
            for iy in range(ny + 1):
                v = -1.0 + 2.0 * iy / ny
                # Concave pinched waist characteristic of oxhide ingots!
                x_s = u * lx * (0.82 + 0.22 * (v * v))
                y_s = v * ly * (0.76 + 0.28 * (u * u))
                # Raised cast rim & central sunken founder's dish (great patina trap!)
                edge_d = max(abs(u), abs(v))
                z_top = 2.0 * hz * (0.82 + 0.24 * (edge_d ** 2) - 0.12 * math.exp(-3.0 * (u * u + v * v)))
                z_bot = 0.003 * (edge_d ** 2)
                row_t.append(bm.verts.new(offset + rot @ Vector((x_s, y_s, z_top))))
                row_b.append(bm.verts.new(offset + rot @ Vector((x_s, y_s, z_bot))))
            top_grid.append(row_t)
            bot_grid.append(row_b)
        for ix in range(nx):
            for iy in range(ny):
                f1 = bm.faces.new((top_grid[ix][iy], top_grid[ix + 1][iy], top_grid[ix + 1][iy + 1], top_grid[ix][iy + 1]))
                f2 = bm.faces.new((bot_grid[ix][iy + 1], bot_grid[ix + 1][iy + 1], bot_grid[ix + 1][iy], bot_grid[ix][iy]))
                f1.smooth = True
                f2.smooth = True
        # Stitch side walls
        for ix in range(nx):
            bm.faces.new((bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0], top_grid[ix][0])).smooth = True
            bm.faces.new((top_grid[ix][ny], top_grid[ix + 1][ny], bot_grid[ix + 1][ny], bot_grid[ix][ny])).smooth = True
        for iy in range(ny):
            bm.faces.new((top_grid[0][iy], top_grid[0][iy + 1], bot_grid[0][iy + 1], bot_grid[0][iy])).smooth = True
            bm.faces.new((bot_grid[nx][iy], bot_grid[nx][iy + 1], top_grid[nx][iy + 1], top_grid[nx][iy])).smooth = True

    add_oxhide_ingot(Vector((0.0, 0.0, 0.0)), math.radians(14))
    add_oxhide_ingot(Vector((0.025, -0.015, 0.048)), math.radians(-8))
    # Heavy cast-bronze harbor mooring ring leaning beside the ingots
    r_pts = [Vector((-0.16 + 0.095 * math.cos(2 * math.pi * k / 24), 0.08 + 0.038 * math.sin(2 * math.pi * k / 24), 0.105 + 0.092 * math.sin(2 * math.pi * k / 24))) for k in range(24)]
    add_swept_tube(bm, r_pts, [0.020] * 24, n_circ=10, mat_idx=0, closed=True)
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    finish_obj("E8_Bronze_FloorIngotsAndRing", bm, wh_matrix(-1.08, -1.52, Z_FLOOR, yaw_rel_rad=math.radians(26)))

    # --- 3. Tall Fluted Cast-Bronze Harbor Official's Krater / Oinochoe Vessel (Left End of Bench, Z=2.220!) ---
    bm = bmesh.new()
    krater_prof = [
        (0.115, 0.000),
        (0.118, 0.016),
        (0.095, 0.032),
        (0.068, 0.062),
        (0.088, 0.098),
        (0.145, 0.165),
        (0.172, 0.245),
        (0.168, 0.310),
        (0.178, 0.326),  # raised shoulder boss band
        (0.155, 0.348),
        (0.095, 0.398),  # narrow neck
        (0.092, 0.455),
        (0.128, 0.495),  # flared pouring rim
        (0.132, 0.512),
        (0.112, 0.514),
        (0.082, 0.460),
        (0.072, 0.360),
    ]
    build_lathe_mesh(
        bm, krater_prof, n_seg=44,
        flute_amp=0.0085, flute_count=18, flute_z_range=(0.115, 0.305),
        mat_idx=0, cap_bottom=True, cap_top=True
    )
    # 16 cast bosses around shoulder collar (z=0.326)
    for k in range(16):
        a = 2.0 * math.pi * k / 16
        add_rivet_dome(bm, (0.176 * math.cos(a), 0.176 * math.sin(a), 0.326), (math.cos(a), math.sin(a), 0.08), radius=0.010, height=0.008, mat_idx=0)
    # Graceful closed-arch twin-scroll cast-bronze strap handles anchoring cleanly into shoulder & rim lip!
    for sgn in (-1.0, +1.0):
        h_pts, h_rads = [], []
        for k in range(19):
            t = k / 18.0
            # Start firmly embedded in shoulder (r=0.162, z=0.295), sweep out & up, curl cleanly back into rim lip (r=0.118, z=0.502)!
            rad_r = 0.162 * (1.0 - t) + 0.118 * t + 0.072 * math.sin(math.pi * t)
            zz = 0.295 * (1.0 - t) + 0.502 * t + 0.068 * math.sin(math.pi * t)
            h_pts.append(Vector((sgn * rad_r, 0.0, zz)))
            h_rads.append(0.0145 - 0.003 * abs(t - 0.5))
        add_swept_tube(bm, h_pts, h_rads, n_circ=10, mat_idx=0)
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    # Placed strictly on near-left end of wooden cargo bench (u=-3.24, v=+1.68 -> x ~ 108..226 < 255 -> 0 px actor overlap!)
    finish_obj("E8_Bronze_BenchKrater", bm, wh_matrix(-3.24, +1.68, BENCH_TOP_Z, yaw_rel_rad=math.radians(32)))

    # --- 4. Graduated Cast-Bronze Harbor Standard Talent Weights (Left Bench beside Krater, strictly x <= 248!) ---
    bm = bmesh.new()
    for (ox, oy, oz, rad, h_w) in (
        (0.0, 0.0, 0.0, 0.072, 0.095),
        (0.0, 0.0, 0.095, 0.054, 0.072),
        (0.095, -0.048, 0.0, 0.056, 0.078),
    ):
        prof = [
            (rad, oz + 0.0),
            (rad * 1.03, oz + 0.010),
            (rad * 0.96, oz + h_w * 0.50),
            (rad * 1.02, oz + h_w - 0.012),
            (rad * 0.94, oz + h_w),
            (rad * 0.72, oz + h_w - 0.006),  # recessed top groove (patina trap!)
        ]
        rings = []
        n_s = 28
        for r, z in prof:
            rings.append([bm.verts.new(Vector((ox + r * math.cos(2 * math.pi * k / n_s), oy + r * math.sin(2 * math.pi * k / n_s), z))) for k in range(n_s)])
        for ri in range(len(rings) - 1):
            for k in range(n_s):
                kn = (k + 1) % n_s
                f = bm.faces.new((rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]))
                f.smooth = True
        c_top = bm.verts.new(Vector((ox, oy, oz + h_w - 0.006)))
        c_bot = bm.verts.new(Vector((ox, oy, oz)))
        for k in range(n_s):
            kn = (k + 1) % n_s
            bm.faces.new((rings[-1][k], rings[-1][kn], c_top))
            bm.faces.new((rings[0][kn], rings[0][k], c_bot))
        # Bronze lifting ring arch on top of weight
        a_pts = [Vector((ox + rad * 0.42 * math.cos(math.pi * k / 10), oy, oz + h_w - 0.004 + rad * 0.48 * math.sin(math.pi * k / 10))) for k in range(11)]
        add_swept_tube(bm, a_pts, [0.0085] * 11, n_circ=8, mat_idx=0)
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    finish_obj("E8_Bronze_BenchWeights", bm, wh_matrix(-3.32, +1.36, BENCH_TOP_Z, yaw_rel_rad=math.radians(18)))

    return created


# =============================================================================
# 5. DETERMINISTIC CYCLES RENDER HELPERS (FIXED seed=0, use_denoising=False!)
# =============================================================================
def configure_cycles_deterministic(scene, samples: int, transparent: bool = True, filter_width: float = 1.5):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.use_animated_seed = False
    scene.cycles.seed = 0
    scene.cycles.use_persistent_data = True
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.pixel_filter_type = "BOX" if filter_width <= 0.05 else "GAUSSIAN"
    scene.cycles.filter_width = filter_width
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def set_collection_render_vis(col_names_visible: set[str], obj_hide_overrides: dict[str, bool] | None = None):
    overrides = obj_hide_overrides or {}
    for col in bpy.data.collections:
        vis = col.name in col_names_visible
        for o in col.objects:
            if o.type in ("CAMERA", "LIGHT"):
                continue
            o.hide_render = overrides.get(o.name, not vis)


def render_bronze_passes(scene, out_dir: Path, mat_patina_map):
    """
    Renders Experiment 2 static Hero Cast-Bronze passes cleanly under Cam_L4_Warehouse:
      1) `layers/bronze_static/e8_bronze_clean_rgba.png` (8-spp straight sRGB RGBA, clean State A bronze)
      2) `layers/bronze_static/e8_bronze_patina_weight_rgba.png` (4-spp 3D-geometry-driven B-channel map)
      3) `layers/bronze_static/e8_bronze_rg16_id.png` (1-spp 0-AA Depth + ID=250 for exact static occlusion!)
      4) `layers/bronze_static/e8_bronze_shadow_r0.png` & `e8_bronze_shadow_r1.png` (16-spp Cycles differential
         floor & bench contact shadow cast by the bronze props!)
    """
    bdir = out_dir / "layers/bronze_static"
    bdir.mkdir(parents=True, exist_ok=True)
    bronze_col = bpy.data.collections["07_E8_Hero_Bronze_Props"]
    bronze_objs = [o for o in bronze_col.objects if o.type == "MESH"]
    orig_mats = {o.name: list(o.data.materials) for o in bronze_objs}

    scene.camera = bpy.data.objects["Cam_L4_Warehouse"]
    scene.frame_set(0)
    scene.use_nodes = False

    # Pass 1: Clean State A Style E Cast-Bronze RGBA (8 spp, seed=0)
    t0 = time.perf_counter()
    set_collection_render_vis({"07_E8_Hero_Bronze_Props"})
    configure_cycles_deterministic(scene, samples=8, transparent=True, filter_width=1.35)
    scene.render.filepath = str(bdir / "e8_bronze_clean_rgba.png")
    bpy.ops.render.render(write_still=True)
    t_rgba = round(time.perf_counter() - t0, 2)

    # Pass 2: 3D-Geometry-Driven Patina/Crevice Weight Map (4 spp, seed=0)
    t0 = time.perf_counter()
    for o in bronze_objs:
        o.data.materials.clear()
        o.data.materials.append(mat_patina_map)
    configure_cycles_deterministic(scene, samples=4, transparent=True, filter_width=1.2)
    scene.render.filepath = str(bdir / "e8_bronze_patina_weight_rgba.png")
    bpy.ops.render.render(write_still=True)
    for o in bronze_objs:
        o.data.materials.clear()
        for m in orig_mats[o.name]:
            o.data.materials.append(m)
    t_pat = round(time.perf_counter() - t0, 2)

    # Pass 3: 0-AA Depth + ID=250 (1 spp, filter_width=0.01) via single-layer 32-bit EXRs -> RG16+ID PNG
    t0 = time.perf_counter()
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    configure_cycles_deterministic(scene, samples=1, transparent=True, filter_width=0.01)
    scene.use_nodes = True
    scene.render.use_compositing = True
    ct = scene.node_tree
    ct.nodes.clear()
    rl = ct.nodes.new("CompositorNodeRLayers")
    fo = ct.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(bdir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGB"
    fo.file_slots.clear()
    fo.file_slots.new("tmp_bz_")
    fo.file_slots.new("tmp_bid_")
    ct.links.new(rl.outputs["Depth"], fo.inputs[0])
    ct.links.new(rl.outputs["IndexOB"], fo.inputs[1])
    bpy.ops.render.render(write_still=False)
    scene.use_nodes = False
    scene.render.use_compositing = False
    t_geo = round(time.perf_counter() - t0, 2)

    def load_exr_r(pat):
        p = sorted(bdir.glob(pat))[0]
        im = bpy.data.images.load(str(p))
        arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        p.unlink(missing_ok=True)
        return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, 0]

    z_arr = load_exr_r("tmp_bz_*.exr")
    id_arr = load_exr_r("tmp_bid_*.exr")
    valid = (id_arr > 0.5) & (z_arr > 0.01) & (z_arr < 190.0)
    q = np.where(valid, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65534), 0).astype(np.uint16)
    rg16 = np.zeros((IMG_H, IMG_W, 4), dtype=np.float32)
    rg16[:, :, 0] = ((q >> 8) & 0xFF) / 255.0
    rg16[:, :, 1] = (q & 0xFF) / 255.0
    rg16[:, :, 2] = np.where(valid, np.clip(np.rint(id_arr), 0, 255), 0.0) / 255.0
    rg16[:, :, 3] = 1.0
    im_out = bpy.data.images.new("tmp_rg16_out", width=IMG_W, height=IMG_H, alpha=False)
    im_out.colorspace_settings.name = "Non-Color"
    im_out.pixels.foreach_set(rg16[::-1, :, :].ravel())
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    im_out.save_render(str(bdir / "e8_bronze_rg16_id.png"), scene=scene)
    bpy.data.images.remove(im_out)

    # Pass 4: Cycles Differential Contact Shadow (R0 floor+bench only vs R1 floor+bench+bronze)
    t0 = time.perf_counter()
    # Save original lights & materials of floor/bench, create clean shadow-catcher diffuse override!
    mat_white = bpy.data.materials.new("_E8_ShadowRecvWhite")
    mat_white.use_nodes = True
    bsdf = mat_white.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.85, 0.85, 0.85, 1.0)
        bsdf.inputs["Roughness"].default_value = 1.0
    mat_caster = bpy.data.materials.new("_E8_ShadowCasterDark")
    mat_caster.use_nodes = True
    bsdf_c = mat_caster.node_tree.nodes.get("Principled BSDF")
    if bsdf_c:
        bsdf_c.inputs["Base Color"].default_value = (0.05, 0.05, 0.05, 1.0)
        bsdf_c.inputs["Roughness"].default_value = 1.0

    recv_objs = [bpy.data.objects["L4_Wh_Floor_Threshold"], bpy.data.objects["L4_Wh_Cargo_Bench"]]
    recv_orig = {o.name: list(o.data.materials) for o in recv_objs}
    for o in recv_objs:
        o.data.materials.clear()
        o.data.materials.append(mat_white)

    # Create temporary matched indoor key lights (doorway area bounce + NW window area + right oil-lamp point)
    tmp_lights = []
    # Save existing light visibility
    orig_lights = {o.name: o.hide_render for o in bpy.data.objects if o.type == "LIGHT"}
    for o in bpy.data.objects:
        if o.type == "LIGHT":
            o.hide_render = True

    def add_tmp_light(name, ltype, loc, rot_euler, energy, size):
        ld = bpy.data.lights.new(name, ltype)
        ld.energy = energy
        if ltype == "AREA":
            ld.size = size
        elif ltype == "POINT":
            ld.shadow_soft_size = size
        ld.use_shadow = True
        ld.cycles.cast_shadow = True
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = rot_euler
        tmp_lights.append((lo, ld))

    # Oil lamp right above right-foreground bronze cauldron!
    add_tmp_light("_E8_TmpLamp", "POINT", LAMP_WORLD, Euler((0, 0, 0)), 140.0, 0.22)
    # Soft overhead/doorway fill so bench & floor receive grounded soft directional contact shadow
    add_tmp_light("_E8_TmpDoorFill", "POINT", wh_to_world(+0.35, +0.20, Z_FLOOR + 2.35), Euler((0, 0, 0)), 220.0, 0.65)
    add_tmp_light("_E8_TmpWindowFill", "POINT", wh_to_world(-2.85, +2.45, Z_FLOOR + 2.15), Euler((0, 0, 0)), 160.0, 0.55)

    # Temporarily disable world ambient brightness so shadow differential has strong contrast
    orig_world = scene.world
    w_tmp = bpy.data.worlds.new("_E8_ShadowWorld")
    w_tmp.use_nodes = True
    bg = w_tmp.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.04, 0.04, 0.04, 1.0)
        bg.inputs["Strength"].default_value = 1.0
    scene.world = w_tmp

    configure_cycles_deterministic(scene, samples=16, transparent=False, filter_width=1.5)
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0

    # R0: Floor + Bench ONLY (no bronze casters)
    set_collection_render_vis(set(), {"L4_Wh_Floor_Threshold": False, "L4_Wh_Cargo_Bench": False})
    scene.render.filepath = str(bdir / "e8_bronze_shadow_r0.png")
    bpy.ops.render.render(write_still=True)

    # R1: Floor + Bench + Hero Bronze Props (bronze invisible to camera, visible to shadows!)
    overrides = {"L4_Wh_Floor_Threshold": False, "L4_Wh_Cargo_Bench": False}
    for o in bronze_objs:
        o.data.materials.clear()
        o.data.materials.append(mat_caster)
        o.visible_camera = False
        overrides[o.name] = False
    set_collection_render_vis(set(), overrides)
    scene.render.filepath = str(bdir / "e8_bronze_shadow_r1.png")
    bpy.ops.render.render(write_still=True)

    # Restore everything cleanly!
    for o in bronze_objs:
        o.visible_camera = True
        o.data.materials.clear()
        for m in orig_mats[o.name]:
            o.data.materials.append(m)
    for o in recv_objs:
        o.data.materials.clear()
        for m in recv_orig[o.name]:
            o.data.materials.append(m)
    for lo, ld in tmp_lights:
        bpy.data.objects.remove(lo, do_unlink=True)
        bpy.data.lights.remove(ld)
    for nm, hv in orig_lights.items():
        if nm in bpy.data.objects:
            bpy.data.objects[nm].hide_render = hv
    scene.world = orig_world
    bpy.data.worlds.remove(w_tmp)
    bpy.data.materials.remove(mat_white)
    bpy.data.materials.remove(mat_caster)
    t_sh = round(time.perf_counter() - t0, 2)

    return {
        "bronze_rgba_sec": t_rgba,
        "bronze_patina_sec": t_pat,
        "bronze_geo_0aa_sec": t_geo,
        "bronze_shadow_r01_sec": t_sh,
        "bronze_valid_px_0aa": int(valid.sum()),
        "bronze_coverage_pct_full": round(float(valid.sum()) / float(IMG_W * IMG_H) * 100.0, 4),
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-blend", type=Path, default=Path("exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend"))
    ap.add_argument("--brush-tex", type=Path, default=Path("exp_l4_closeup_metal_b/cache/f3_impasto_brush_512.png"))
    ap.add_argument("--out-dir", type=Path, default=Path("exp_l4_closeup_metal_b"))
    ap.add_argument("--skip-bronze-render", action="store_true")
    ap.add_argument("--preview-frames", type=str, default="3,20,38")
    args = ap.parse_args(argv)

    t_start = time.perf_counter()
    src_blend = args.src_blend.resolve()
    brush_tex = args.brush_tex.resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "assets/scenes").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    scene = bpy.context.scene

    # 1. Capture exact Tier A baseline vertex counts & rig/base invariance signature
    ref_bones, ref_base_verts, ref_pose_sig = capture_rig_and_base_signature()
    col_dyn = bpy.data.collections["M1_Dynamic_Actors_E2E5"]
    tier_a_porter_objs = [o for o in col_dyn.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"))]
    tier_a_porter_verts = sum(len(o.data.vertices) for o in tier_a_porter_objs)
    tier_a_porter_polys = sum(len(o.data.polygons) for o in tier_a_porter_objs)
    crate_ref = bpy.data.objects["E0_Wooden_Crate"]
    tier_a_crate_verts = len(crate_ref.data.vertices)
    tier_a_crate_polys = len(crate_ref.data.polygons)

    brush_img = load_brush_image(brush_tex)

    # 2. Upgrade ALL 10 Mat_E5_* shaders for close-up L4 Style E impasto & micro-relief (MEAN-PRESERVING!)
    e5_shader_cfgs = {
        "Mat_E5_LinenRaw":        {"use_orco": True, "coord_scale": (0.45, 0.45, 0.45), "brush_coarse": 1.8, "brush_fine": 4.6, "relief_kind": "linen",   "bump_strength": 0.25, "bump_dist": 0.010, "ao_min": 0.68, "ao_max": 1.00, "ao_dist": 0.14, "brush_warm_mul": (1.08, 1.05, 0.99), "brush_cool_mul": (0.86, 0.89, 0.96)},
        "Mat_E5_WorkApron":       {"use_orco": True, "coord_scale": (0.40, 0.40, 0.40), "brush_coarse": 2.0, "brush_fine": 5.0, "relief_kind": "linen",   "bump_strength": 0.27, "bump_dist": 0.011, "ao_min": 0.66, "ao_max": 1.00, "ao_dist": 0.14, "brush_warm_mul": (1.09, 1.05, 0.99), "brush_cool_mul": (0.85, 0.88, 0.94)},
        "Mat_E5_TerracottaCloth": {"use_orco": True, "coord_scale": (0.42, 0.42, 0.42), "brush_coarse": 1.9, "brush_fine": 4.8, "relief_kind": "linen",   "bump_strength": 0.24, "bump_dist": 0.010, "ao_min": 0.68, "ao_max": 1.00, "ao_dist": 0.14, "brush_warm_mul": (1.09, 1.04, 0.98), "brush_cool_mul": (0.86, 0.88, 0.94)},
        "Mat_E5_IndigoTrim":      {"use_orco": True, "coord_scale": (0.40, 0.40, 0.40), "brush_coarse": 2.2, "brush_fine": 5.4, "relief_kind": "linen",   "bump_strength": 0.22, "bump_dist": 0.009, "ao_min": 0.68, "ao_max": 1.01, "ao_dist": 0.12, "brush_warm_mul": (1.07, 1.05, 1.02), "brush_cool_mul": (0.86, 0.89, 0.95)},
        "Mat_E5_Skin":            {"use_orco": True, "coord_scale": (0.48, 0.48, 0.48), "brush_coarse": 1.6, "brush_fine": 4.2, "relief_kind": "impasto", "bump_strength": 0.14, "bump_dist": 0.006, "ao_min": 0.74, "ao_max": 1.00, "ao_dist": 0.12, "brush_warm_mul": (1.06, 1.03, 0.99), "brush_cool_mul": (0.90, 0.92, 0.96)},
        "Mat_E5_Hair":            {"use_orco": True, "coord_scale": (0.24, 0.24, 0.24), "brush_coarse": 2.4, "brush_fine": 6.0, "relief_kind": "hair",    "bump_strength": 0.26, "bump_dist": 0.009, "ao_min": 0.68, "ao_max": 1.06, "ao_dist": 0.10, "brush_warm_mul": (1.16, 1.10, 1.02), "brush_cool_mul": (0.82, 0.85, 0.90)},
        "Mat_E5_Leather":         {"use_orco": True, "coord_scale": (0.38, 0.38, 0.38), "brush_coarse": 2.2, "brush_fine": 5.4, "relief_kind": "leather", "bump_strength": 0.28, "bump_dist": 0.010, "ao_min": 0.65, "ao_max": 1.02, "ao_dist": 0.12, "edge_wear_boost": 0.20, "brush_warm_mul": (1.10, 1.05, 0.99), "brush_cool_mul": (0.85, 0.87, 0.92)},
        "Mat_E5_SandalSole":      {"use_orco": True, "coord_scale": (0.20, 0.20, 0.20), "brush_coarse": 2.5, "brush_fine": 6.0, "relief_kind": "leather", "bump_strength": 0.26, "bump_dist": 0.009, "ao_min": 0.68, "ao_max": 1.00, "ao_dist": 0.08, "edge_wear_boost": 0.16, "brush_warm_mul": (1.08, 1.04, 0.99), "brush_cool_mul": (0.86, 0.89, 0.94)},
        "Mat_E5_Bronze":          {"use_orco": True, "coord_scale": (0.35, 0.35, 0.35), "brush_coarse": 2.4, "brush_fine": 5.8, "relief_kind": "impasto", "bump_strength": 0.24, "bump_dist": 0.008, "ao_min": 0.56, "ao_max": 1.08, "ao_dist": 0.10, "edge_wear_boost": 0.30, "brush_warm_mul": (1.14, 1.08, 0.98), "brush_cool_mul": (0.82, 0.85, 0.90)},
        "Mat_E5_Rope":            {"use_orco": True, "coord_scale": (0.35, 0.35, 0.35), "brush_coarse": 2.8, "brush_fine": 6.8, "relief_kind": "hair",    "bump_strength": 0.34, "bump_dist": 0.010, "ao_min": 0.66, "ao_max": 1.02, "ao_dist": 0.08, "brush_warm_mul": (1.10, 1.06, 0.99), "brush_cool_mul": (0.85, 0.88, 0.92)},
    }
    for mname, cfg in e5_shader_cfgs.items():
        if mname in bpy.data.materials:
            upgrade_e5_material_closeup_lod(bpy.data.materials[mname], brush_img, cfg)

    # Create dedicated close-up LOD Wooden Crate Oak & Crate Bronze materials (cloned BEFORE modifying original Mat_M6_WoodenCrate!)
    mat_oak_lod = bpy.data.materials["Mat_M6_WoodenCrate"].copy()
    mat_oak_lod.name = "Mat_E8_WoodenCrate_LOD"
    # Enrich oak albedo to warm weathered Mediterranean burnt-oak matching L4 wooden cargo bench!
    for node in mat_oak_lod.node_tree.nodes:
        if node.type == "MIX" and node.data_type == "RGBA" and node.blend_type == "MIX":
            if node.inputs["Factor"].is_linked and not node.inputs["A"].is_linked and not node.inputs["B"].is_linked:
                a = tuple(node.inputs["A"].default_value[:3])
                if 0.08 < a[0] < 0.25 and a[0] > a[2]:
                    node.inputs["A"].default_value = (0.112, 0.068, 0.034, 1.0)
                    node.inputs["B"].default_value = (0.198, 0.126, 0.064, 1.0)
                    break
    upgrade_e5_material_closeup_lod(mat_oak_lod, brush_img, {
        "use_orco": False, "coord_scale": (1.0, 1.0, 1.0),
        "brush_coarse": 1.6, "brush_fine": 4.2,
        "relief_kind": "wood_oak", "bump_strength": 0.24, "bump_dist": 0.010,
        "ao_samples": 6, "ao_min": 0.48, "ao_max": 1.02, "ao_dist": 0.065,
        "edge_wear_boost": 0.28, "use_plank_tint": True,
        "brush_warm_mul": (1.10, 1.05, 0.98), "brush_cool_mul": (0.85, 0.88, 0.93),
    })

    mat_crate_bronze = bpy.data.materials["Mat_E5_Bronze"].copy()
    mat_crate_bronze.name = "Mat_E8_CrateBronze"
    # Rich antique hammered bronze contrast on corner brackets & rivets!
    for n in mat_crate_bronze.node_tree.nodes:
        if n.type == "MIX" and n.data_type == "RGBA" and n.blend_type == "MIX":
            if n.inputs["Factor"].is_linked and not n.inputs["A"].is_linked and not n.inputs["B"].is_linked:
                a = tuple(n.inputs["A"].default_value[:3])
                if 0.25 < a[0] < 0.55 and a[0] > a[2]:
                    n.inputs["A"].default_value = (0.26, 0.155, 0.052, 1.0)
                    n.inputs["B"].default_value = (0.44, 0.280, 0.098, 1.0)
                    break
        if n.type == "MAPPING":
            for lnk in list(n.inputs["Vector"].links):
                if lnk.from_node.type == "TEX_COORD":
                    mat_crate_bronze.node_tree.links.new(lnk.from_node.outputs["Object"], n.inputs["Vector"])
                    n.inputs["Scale"].default_value = (1.6, 1.6, 1.6)

    # 3. Add non-destructive post-Armature SUBSURF (level 1) on smooth organic porter meshes (0.000000 m raw vertex drift!)
    subsurf_targets = [
        "E5_Base_Head", "E5_Base_Torso", "E5_Base_Arm_L", "E5_Base_Arm_R",
        "E5_Base_Leg_L", "E5_Base_Leg_R", "E5_Base_HairBeard",
        "E5_Mod_TunicUpper", "E5_Mod_TunicHem", "E5_Mod_WorkApron",
        "E5_Mod_ShoulderCloth", "E5_Mod_SleeveCuffs_L", "E5_Mod_SleeveCuffs_R",
    ]
    for nm in subsurf_targets:
        if nm in bpy.data.objects:
            o = bpy.data.objects[nm]
            if not any(m.type == "SUBSURF" for m in o.modifiers):
                sd = o.modifiers.new("E8_CloseUp_Subsurf", "SUBSURF")
                sd.levels = 1
                sd.render_levels = 1
                sd.uv_smooth = "PRESERVE_CORNERS"

    # 4. Build close-up LOD Wooden Crate & Porter Skinned Micro-Detail Objects
    lod_crate_obj, crate_lod_info = build_closeup_lod_wooden_crate(
        crate_ref, mat_oak_lod, mat_crate_bronze, bpy.data.materials["Mat_E5_Rope"]
    )
    arm_obj = bpy.data.objects["E2_WorkerRig"]
    porter_detail_objs = build_porter_closeup_lod_details(arm_obj)

    # Compute exact Tier B vertex/poly counts (both raw mesh & evaluated post-Subsurf!)
    deps = bpy.context.evaluated_depsgraph_get()
    tier_b_porter_raw_verts = tier_a_porter_verts + sum(len(o.data.vertices) for o in porter_detail_objs)
    tier_b_porter_raw_polys = tier_a_porter_polys + sum(len(o.data.polygons) for o in porter_detail_objs)
    tier_b_porter_eval_verts = 0
    tier_b_porter_eval_polys = 0
    for o in tier_a_porter_objs + porter_detail_objs:
        ev = o.evaluated_get(deps)
        em = ev.to_mesh()
        tier_b_porter_eval_verts += len(em.vertices)
        tier_b_porter_eval_polys += len(em.polygons)
        ev.to_mesh_clear()

    # 5. Build Experiment 2 Safe Foreground Hero Cast-Bronze Group
    mat_hero_bronze = build_hero_cast_bronze_material(brush_img)
    mat_patina_map = build_bronze_patina_map_material(brush_img)
    bronze_objs = build_hero_bronze_props_collection(mat_hero_bronze)
    bronze_verts = sum(len(o.data.vertices) for o in bronze_objs)
    bronze_polys = sum(len(o.data.polygons) for o in bronze_objs)

    # 6. Verify 0.000000 m Rig & Base-Mesh Invariance BEFORE saving!
    rig_audit = verify_rig_and_base_invariance(ref_bones, ref_base_verts, ref_pose_sig)
    if not rig_audit["zero_modification_pass"]:
        raise RuntimeError(f"Rig/Base invariance check FAILED: {rig_audit}")

    # Hide flat Tier A crate in default Tier B scene (kept intact for instant A/B toggle!)
    crate_ref.hide_render = True
    lod_crate_obj.hide_render = False
    scene.frame_set(20)

    out_blend = out_dir / "assets/scenes/scene_e8_l4_closeup_lod_bronze.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    # 7. Render Experiment 2 Static Hero Bronze Passes
    bronze_render_meta = {}
    if not args.skip_bronze_render:
        bronze_render_meta = render_bronze_passes(scene, out_dir, mat_patina_map)

    # 8. Render quick Tier B LOD keyframe diagnostic previews (f003, f020, f038)
    prev_dir = out_dir / "raw_renders/preview_tierB"
    prev_dir.mkdir(parents=True, exist_ok=True)
    preview_frames = [int(x.strip()) for x in args.preview_frames.split(",") if x.strip()]
    prev_timings = {}
    if preview_frames:
        set_collection_render_vis(
            {"M1_Dynamic_Actors_E2E5"},
            {"E0_Hero_Ship": True, "E0_Ship_Bilge_Floor": True, "E0_Wooden_Crate": True, "E8_LOD_WoodenCrate": False},
        )
        configure_cycles_deterministic(scene, samples=6, transparent=True, filter_width=1.4)
        scene.camera = bpy.data.objects["Cam_L4_Warehouse"]
        for f in preview_frames:
            scene.frame_set(f)
            t0 = time.perf_counter()
            scene.render.filepath = str(prev_dir / f"tierB_f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
            prev_timings[f"f{f:03d}"] = round(time.perf_counter() - t0, 3)

    summary = {
        "schema": "starfire.e8_l4.step1_build_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.perf_counter() - t_start, 2),
        "out_blend_rel": "assets/scenes/scene_e8_l4_closeup_lod_bronze.blend",
        "rig_and_base_invariance": rig_audit,
        "geometry_delta": {
            "tier_a_porter_verts": tier_a_porter_verts,
            "tier_a_porter_polys": tier_a_porter_polys,
            "tier_a_crate_verts": tier_a_crate_verts,
            "tier_a_crate_polys": tier_a_crate_polys,
            "tier_a_total_verts": tier_a_porter_verts + tier_a_crate_verts,
            "tier_b_porter_raw_verts": tier_b_porter_raw_verts,
            "tier_b_porter_raw_polys": tier_b_porter_raw_polys,
            "tier_b_porter_eval_verts": tier_b_porter_eval_verts,
            "tier_b_porter_eval_polys": tier_b_porter_eval_polys,
            "tier_b_crate_verts": crate_lod_info["verts"],
            "tier_b_crate_polys": crate_lod_info["polys"],
            "tier_b_total_eval_verts": tier_b_porter_eval_verts + crate_lod_info["verts"],
            "delta_eval_verts_vs_tier_a": (tier_b_porter_eval_verts + crate_lod_info["verts"]) - (tier_a_porter_verts + tier_a_crate_verts),
            "crate_lod_audit": crate_lod_info,
            "porter_detail_objects": [o.name for o in porter_detail_objs],
            "hero_bronze_objects": [o.name for o in bronze_objs],
            "hero_bronze_verts": bronze_verts,
            "hero_bronze_polys": bronze_polys,
        },
        "bronze_render_meta": bronze_render_meta,
        "preview_tierB_6spp_sec": prev_timings,
    }
    (out_dir / "data/e8_step1_build_audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print("=== E8 STEP 1 COMPLETE ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
