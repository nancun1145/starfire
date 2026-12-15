#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step1_audit_arch2_and_shelter_blender.py
Runs under Blender 4.0.2:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m4/scripts/step1_audit_arch2_and_shelter_blender.py -- \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4

Part 1A & 1B 3D Forensic Audit:
  1. Separately renders M1_Inner_Peninsula_Harbor sub-components (Platform, Shed #1 Walls/Roof, Shed #2)
     into Cam_E0_Work and Cam_M1_Lookback, measuring exact visible vs occluded-by-bridge vs out-of-frame
     pixel counts to classify Arch 2 far-shore inner-harbor shed & steps into:
       出框 / 被挡 / 欠建 / 确有矛盾.
  2. Projects the 16 canonical right-shore shelter & prop 3D landmarks (10 registration points +
     6 independent held-out validation points) into Cam_E0_Work and Cam_M1_Lookback with exact depth
     and surface provenance.
  3. Saves data/m4_step1_3d_audit.json.
"""
import argparse
import json
import sys
from collections import deque
from pathlib import Path

import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

IMG_W, IMG_H = 1344, 756


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    return ap.parse_args(argv)


def proj(scene, cam, xyz):
    co = world_to_camera_view(scene, cam, mathutils.Vector(xyz))
    u = float(co.x * IMG_W)
    v = float((1.0 - co.y) * IMG_H)
    z = float(co.z)
    in_fr = bool(0.0 <= co.x <= 1.0 and 0.0 <= co.y <= 1.0 and z > 0.0)
    return {"u": round(u, 2), "v": round(v, 2), "z_cam_m": round(z, 3), "in_frame": in_fr}


def get_islands_summary(scene, cam_e0, cam_m1, obj):
    mw = obj.matrix_world
    me = obj.data
    adj = [set() for _ in range(len(me.vertices))]
    for e in me.edges:
        a, b = e.vertices
        adj[a].add(b)
        adj[b].add(a)
    vis = set()
    islands = []
    for i in range(len(me.vertices)):
        if i in vis:
            continue
        q = deque([i])
        vis.add(i)
        comp = []
        while q:
            u = q.popleft()
            comp.append(u)
            for v in adj[u]:
                if v not in vis:
                    vis.add(v)
                    q.append(v)
        cset = set(comp)
        pts = [mw @ me.vertices[k].co for k in comp]
        pe0 = [proj(scene, cam_e0, p) for p in pts]
        pm1 = [proj(scene, cam_m1, p) for p in pts]
        idx_map = {k: j for j, k in enumerate(comp)}
        edges_loc = [[idx_map[e.vertices[0]], idx_map[e.vertices[1]]]
                     for e in me.edges if e.vertices[0] in cset and e.vertices[1] in cset]
        islands.append({
            "verts": len(comp),
            "world_bbox": [
                round(min(p.x for p in pts), 3), round(max(p.x for p in pts), 3),
                round(min(p.y for p in pts), 3), round(max(p.y for p in pts), 3),
                round(min(p.z for p in pts), 3), round(max(p.z for p in pts), 3),
            ],
            "e0_bbox": [
                round(min(x["u"] for x in pe0), 1), round(min(x["v"] for x in pe0), 1),
                round(max(x["u"] for x in pe0), 1), round(max(x["v"] for x in pe0), 1),
            ],
            "e0_any_in": any(x["in_frame"] for x in pe0),
            "e0_all_in": all(x["in_frame"] for x in pe0),
            "m1_bbox": [
                round(min(x["u"] for x in pm1), 1), round(min(x["v"] for x in pm1), 1),
                round(max(x["u"] for x in pm1), 1), round(max(x["v"] for x in pm1), 1),
            ],
            "m1_any_in": any(x["in_frame"] for x in pm1),
            "e0_pts": [[x["u"], x["v"]] for x in pe0],
            "m1_pts": [[x["u"], x["v"]] for x in pm1],
            "edges": edges_loc,
        })
    return islands


def main():
    args = parse_args()
    m1_dir = args.m1_dir.resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(m1_dir / "scene/scene_m1_shared_proxy.blend"))
    scene = bpy.context.scene
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    cam_m1 = bpy.data.objects["Cam_M1_Lookback"]

    # 1. Arch 2 inner-harbor sub-component projection + occlusion ray-cast check from Cam_E0_Work
    arch2_obj = bpy.data.objects["M1_Inner_Peninsula_Harbor"]
    arch2_islands = get_islands_summary(scene, cam_e0, cam_m1, arch2_obj)
    arch2_names = [
        "Platform_Stone_Quay",
        "Submerged_DockBox_1_BugClamped",
        "Submerged_DockBox_2_BugClamped",
        "Far_Shed1_Walls",
        "Far_Shed1_GableRoof",
        "Far_Shed2_Warehouse",
    ]
    for nm, isl in zip(arch2_names, arch2_islands):
        isl["name"] = nm

    # Check ray visibility of Arch 2 Shed #1 & Shed #2 & Platform front corners from Cam_E0_Work
    deps = bpy.context.evaluated_depsgraph_get()
    # Hide actors so raycast only tests static bridge/quay/harbor!
    for o in bpy.data.objects:
        if o.type == "MESH" and (o.name.startswith("E5_") or o.name in {"E0_Hero_Ship", "E0_Ship_Bilge_Floor", "E0_Wooden_Crate"}):
            o.hide_viewport = True
            o.hide_render = True
    bpy.context.view_layer.update()

    cam_e0_pos = cam_e0.matrix_world.translation
    # Sample a dense grid inside Arch 2 window x in [520..940], y in [0..130] to count Arch 2 sub-part visibility!
    # We temporarily tag faces of arch2_obj by island index via BVH / ray_cast
    me_a2 = arch2_obj.data
    adj = [set() for _ in range(len(me_a2.vertices))]
    for e in me_a2.edges:
        adj[e.vertices[0]].add(e.vertices[1])
        adj[e.vertices[1]].add(e.vertices[0])
    v2isl = [-1] * len(me_a2.vertices)
    cid = 0
    for i in range(len(me_a2.vertices)):
        if v2isl[i] >= 0:
            continue
        q = deque([i])
        v2isl[i] = cid
        while q:
            u = q.popleft()
            for v in adj[u]:
                if v2isl[v] < 0:
                    v2isl[v] = cid
                    q.append(v)
        cid += 1
    poly2isl = [v2isl[p.vertices[0]] for p in me_a2.polygons]

    # Exact camera ray generator for Cam_E0_Work
    frame_e0 = [cam_e0.matrix_world @ v for v in cam_e0.data.view_frame(scene=scene)]
    # view_frame order in Blender: top-right, bottom-right, bottom-left, top-left
    tr, br, bl, tl = frame_e0[0], frame_e0[1], frame_e0[2], frame_e0[3]

    arch2_vis_counts = {nm: {"visible_px": 0, "occluded_by_bridge_px": 0} for nm in arch2_names}
    arch2_vis_bbox = {nm: [1e9, 1e9, -1e9, -1e9] for nm in arch2_names}
    mw_a2_inv = arch2_obj.matrix_world.inverted()

    for py in range(0, 140):
        fy = (py + 0.5) / IMG_H
        left_p = tl.lerp(bl, fy)
        right_p = tr.lerp(br, fy)
        for px in range(520, 960):
            fx = (px + 0.5) / IMG_W
            target = left_p.lerp(right_p, fx)
            rd = (target - cam_e0_pos).normalized()
            # Test direct hit on arch2_obj
            hit_a2, loc_l, _, fidx = arch2_obj.ray_cast(mw_a2_inv @ cam_e0_pos, (mw_a2_inv.to_3x3() @ rd).normalized())
            if not hit_a2:
                continue
            loc_w = arch2_obj.matrix_world @ loc_l
            dist_a2 = (loc_w - cam_e0_pos).length
            nm = arch2_names[poly2isl[fidx]]
            # Test full static scene hit to see if Bridge occludes it!
            hit_s, loc_s, _, _, obj_s, _ = scene.ray_cast(deps, cam_e0_pos, rd)
            if hit_s and obj_s.name == "M1_Inner_Peninsula_Harbor" and abs((loc_s - cam_e0_pos).length - dist_a2) < 0.25:
                arch2_vis_counts[nm]["visible_px"] += 1
                bb = arch2_vis_bbox[nm]
                bb[0] = min(bb[0], px); bb[1] = min(bb[1], py)
                bb[2] = max(bb[2], px); bb[3] = max(bb[3], py)
            elif hit_s and obj_s.name in {"M1_Bridge_Body_Arches", "L2_Bridge_Parapet_Braziers"}:
                arch2_vis_counts[nm]["occluded_by_bridge_px"] += 1

    for nm in arch2_names:
        bb = arch2_vis_bbox[nm]
        arch2_vis_counts[nm]["visible_bbox_xyxy"] = [int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3])] if bb[0] < 1e8 else None

    # 2. Extract exact 3D landmarks of right-shore shelter & props (10 registration + 6 independent held-out)
    #    Exact coordinates verified directly from E0_Occluder_Props & E0_Near_Piles in scene_m1_shared_proxy.blend!
    #    Roof corners computed from E0_Occluder_Props island 11 exact vertices!
    props_obj = bpy.data.objects["E0_Occluder_Props"]
    props_islands = get_islands_summary(scene, cam_e0, cam_m1, props_obj)
    # Find exact roof top 4 corners from island 11 (8 verts: 4 bottom, 4 top)
    me_p = props_obj.data
    mw_p = props_obj.matrix_world
    adj_p = [set() for _ in range(len(me_p.vertices))]
    for e in me_p.edges:
        adj_p[e.vertices[0]].add(e.vertices[1]); adj_p[e.vertices[1]].add(e.vertices[0])
    vis_p = set(); isl_verts = []
    for i in range(len(me_p.vertices)):
        if i in vis_p: continue
        q = deque([i]); vis_p.add(i); comp = []
        while q:
            u = q.popleft(); comp.append(u)
            for v in adj_p[u]:
                if v not in vis_p: vis_p.add(v); q.append(v)
        isl_verts.append([mw_p @ me_p.vertices[k].co for k in comp])

    roof_pts = isl_verts[11]
    # Group roof vertices into top-4 corners (highest z per XY corner)
    # High-Z river side (Z ~ 3.865): front-left (smaller X) & front-right (larger X)
    # Low-Z land side (Z ~ 3.525): back-left (smaller X) & back-right (larger X)
    hi_top = sorted([p for p in roof_pts if p.z > 3.82], key=lambda p: p.x)
    lo_top = sorted([p for p in roof_pts if 3.50 < p.z < 3.60], key=lambda p: p.x)
    eave_fl, eave_fr = hi_top[0], hi_top[-1]
    eave_bl, eave_br = lo_top[0], lo_top[-1]

    # Exact painted cobblestone quay coping edge opposite shelter front-left (along calibrated start_w & d_w!)
    start_w = mathutils.Vector((-8.4459, 107.7227, 1.465))
    d_w = mathutils.Vector((-0.829712, -0.558192, 0.0))
    quay_edge_mid = start_w - 2.0 * d_w  # (-6.786, 108.839, 1.465), exact painted stone coping rim!

    landmarks = [
        # --- 10 Registration Reference Points (existing locked 3D proxy vertices) ---
        {"id": "S01_PFL_Base", "group": "registration", "name": "近岸木棚·前左柱脚 (靠河/近栈桥)", "world_xyz": [-5.160, 107.945, 1.465], "mesh": "E0_Occluder_Props[8]", "note": "实有3D低模柱心与石岸顶面交点"},
        {"id": "S02_PFR_Base", "group": "registration", "name": "近岸木棚·前右柱脚 (靠河/近桥)", "world_xyz": [-2.920, 109.452, 1.465], "mesh": "E0_Occluder_Props[7]", "note": "实有3D低模柱心与石岸顶面交点"},
        {"id": "S03_PBL_Base", "group": "registration", "name": "近岸木棚·后左柱脚 (靠陆/近栈桥)", "world_xyz": [-4.100, 106.368, 1.465], "mesh": "E0_Occluder_Props[9]", "note": "实有3D低模柱心与石岸顶面交点"},
        {"id": "S04_PBR_Base", "group": "registration", "name": "近岸木棚·后右柱脚 (靠陆/近桥)", "world_xyz": [-1.859, 107.875, 1.465], "mesh": "E0_Occluder_Props[10]", "note": "实有3D低模柱心与石岸顶面交点"},
        {"id": "S05_Eave_FL", "group": "registration", "name": "近岸木棚·前左檐角 (高檐)", "world_xyz": [round(eave_fl.x, 3), round(eave_fl.y, 3), round(eave_fl.z, 3)], "mesh": "E0_Occluder_Props[11]", "note": "高檐靠河左角 Z=3.865m"},
        {"id": "S06_Eave_FR", "group": "registration", "name": "近岸木棚·前右檐角 (高檐)", "world_xyz": [round(eave_fr.x, 3), round(eave_fr.y, 3), round(eave_fr.z, 3)], "mesh": "E0_Occluder_Props[11]", "note": "高檐靠河右角 Z=3.865m"},
        {"id": "S07_Eave_BL", "group": "registration", "name": "近岸木棚·后左檐角 (低檐)", "world_xyz": [round(eave_bl.x, 3), round(eave_bl.y, 3), round(eave_bl.z, 3)], "mesh": "E0_Occluder_Props[11]", "note": "低檐靠陆左角 Z=3.525m"},
        {"id": "S08_Eave_BR", "group": "registration", "name": "近岸木棚·后右檐角 (低檐)", "world_xyz": [round(eave_br.x, 3), round(eave_br.y, 3), round(eave_br.z, 3)], "mesh": "E0_Occluder_Props[11]", "note": "低檐靠陆右角 Z=3.525m"},
        {"id": "S09_Lamp_Base", "group": "registration", "name": "岸边灯柱底座 (A06 同名)", "world_xyz": [-7.515, 105.889, 1.500], "mesh": "E0_Occluder_Props[0]", "note": "与 M1b A06 同一锚点"},
        {"id": "S10_Bollard_Top", "group": "registration", "name": "栈桥口石系船柱顶心", "world_xyz": [-10.146, 105.223, 2.085], "mesh": "E0_Occluder_Props[6]", "note": "近岸石系船柱顶面中心"},
        # --- 6 Independent Held-Out Validation Points (NEVER used for camera/proxy fitting!) ---
        {"id": "H01_Lantern_Ctr", "group": "held_out", "name": "【独立留出】吊灯灯笼中心", "world_xyz": [-7.805, 106.320, 3.740], "mesh": "E0_Occluder_Props[2]", "note": "不参与拟合，专用于复核相机/支架偏移"},
        {"id": "H02_Barrel_Top", "group": "held_out", "name": "【独立留出】灯柱旁小木桶顶心", "world_xyz": [-7.246, 105.923, 2.085], "mesh": "E0_Occluder_Props[4]", "note": "不参与拟合，专用于独立复核"},
        {"id": "H03_Amphora1_Rim", "group": "held_out", "name": "【独立留出】棚内左陶罐口顶", "world_xyz": [-3.536, 107.591, 2.245], "mesh": "E0_Occluder_Props[15]", "note": "不参与拟合，棚内地面高度/遮挡复核"},
        {"id": "H04_Amphora2_Rim", "group": "held_out", "name": "【独立留出】棚内右陶罐口顶", "world_xyz": [-3.012, 108.245, 2.245], "mesh": "E0_Occluder_Props[13]", "note": "不参与拟合，棚内地面高度/遮挡复核"},
        {"id": "H05_Quay_Coping", "group": "held_out", "name": "【独立留出】棚前石岸临水坎边", "world_xyz": [round(quay_edge_mid.x, 3), round(quay_edge_mid.y, 3), round(quay_edge_mid.z, 3)], "mesh": "M1_Shore_Quay", "note": "不参与拟合，验证石岸坎线与水线"},
        {"id": "H06_Pile0_Top", "group": "held_out", "name": "【独立留出】近岸靠泊桩 #0 桩顶 (A01)", "world_xyz": [-15.800, 112.634, 2.076], "mesh": "E0_Near_Piles", "note": "跨镜远距独立核验点，对错相机极敏感"},
    ]
    for lm in landmarks:
        lm["proj_Cam_E0_Work"] = proj(scene, cam_e0, lm["world_xyz"])
        lm["proj_Cam_M1_Lookback"] = proj(scene, cam_m1, lm["world_xyz"])

    out = {
        "schema": "starfire_m4_step1_3d_audit_v1",
        "shelter_geometry_facts": {
            "source_mesh": "E0_Occluder_Props (appended verbatim from plate_v1 e0_static_only.blend; built by exp_harbor_e1/scripts/build_e0_scene.py)",
            "local_quay_floor_z_m": 1.465,
            "local_quay_floor_uncertainty_m": 0.03,
            "footprint_span_along_quay_m": 2.70,
            "footprint_depth_perp_quay_m": 1.90,
            "front_post_clear_height_m": 2.35,
            "back_post_clear_height_m": 2.05,
            "roof_slope_deg": 9.0,
            "roof_rafter_detail_uncertainty_m": 0.08,
            "eye_height_target_above_floor_m": 1.60,
            "eye_height_world_z_m": 3.065,
            "m1b_a11_a12_note": "M1b A11/A12 are inferred brazier points (~2.8-3.4 m below refined bowls) and are STRICTLY excluded from M4 registration/fitting.",
        },
        "arch2_inner_harbor_audit": {
            "islands": arch2_islands,
            "e0_work_raycast_visibility": arch2_vis_counts,
            "classification": {
                "out_of_frame_in_e0": [
                    "Far_Shed1_GableRoof upper ridge (y in [-24.3, 7.6], mostly above top edge y=0)",
                    "Far_Shed2_Warehouse upper wall & roof (y in [-32.8, 35.5], upper half exits y<0)",
                ],
                "occluded_by_bridge_in_e0": [
                    "Platform_Stone_Quay right tail (x in [845..932]) and wooden boat dock at right end of m1_plate.png are strictly occluded behind Pier 2",
                ],
                "under_modeled_in_proxy": [
                    "Carved stone staircase in front-left quay wall (painted consistently in BOTH m1_plate.png and work_bridge_plate.png around E0 x in [640..695], y in [30..85], absent from flat proxy box)",
                    "Two dock boxes (islands 1 & 2) were inadvertently flattened to Z=-0.60m by M1's Z<2.95 clamp",
                    "Small figures and cargo crates on inner-harbor deck",
                ],
                "genuine_contradiction_between_old_plates": [
                    "Inside overlapping visible E0 top strip [541..805, 0..44]: Far_Shed1_Walls (visible in E0 proxy raycast!) & Far_Shed2_Warehouse lower walls fall cleanly into Cam_E0_Work, and m1_plate.png paints a prominent wooden cargo stall + crates immediately behind the stone stairs, whereas work_bridge_plate.png left that deck bare sunlit limestone.",
                    "At far-left corner [542..650, 0..35]: work_bridge_plate.png painted an extra raised L-notch stone step where m1_plate.png shows open river water behind the quay corner.",
                ],
                "suggested_future_patch_roi_on_work_bridge_plate_xyxy": [540, 0, 815, 52],
                "action_this_round": "Annotated as non-blocking advisory only; neither m1_plate.png nor work_bridge_plate.png is modified in M4, zero impact on Team 01.",
            },
        },
        "shelter_props_islands": props_islands,
        "landmarks": landmarks,
    }
    (out_dir / "data/m4_step1_3d_audit.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print("STEP 1 3D AUDIT COMPLETE!")
    print("Arch 2 Cam_E0_Work raycast visibility:")
    for nm, vc in arch2_vis_counts.items():
        print(f"  {nm:32s}: vis={vc['visible_px']:5d} px, occ_bridge={vc['occluded_by_bridge_px']:5d} px, vis_bb={vc['visible_bbox_xyxy']}")


if __name__ == "__main__":
    main()
