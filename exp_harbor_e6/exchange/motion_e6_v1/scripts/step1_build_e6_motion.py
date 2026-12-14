#!/usr/bin/env python3
"""
Starfire Experiment E6-Motion — Step 1:
Biomechanical 26-Bone Motion Rework Solver, Blender Scene Builder & Camera-Agnostic Rig Track Exporter.

Runs inside stock Blender 4.0.2 (zero PIL needed inside Blender; zero hardcoded host paths):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e6/scripts/step1_build_e6_motion.py -- \
    --e1-dir /path/to/exp_harbor_e1 \
    --e2-dir /path/to/exp_harbor_e2 \
    --e3-dir /path/to/exp_harbor_e3 \
    --e5-dir /path/to/exp_harbor_e5 \
    --out-dir /path/to/exp_harbor_e6

What it keeps 100% LOCKED:
  - Cam_E0_Work (35mm, 1344x756, meters, Z-up, 24fps, f000..f239), E0_KeySun, jetty deck Z=1.50m
  - E5 sculpted worker (1.7400 m crown, exact 26 bones E2_WorkerRig, 17 base + 7 modular garments, F1 painterly shader)
  - E0_Hero_Ship entire trajectory f000..f239
  - E0_Wooden_Crate post-release trajectory f120..f239 (f120 Z=2.25m, vz=+0.870 m/s, vn=+1.650 m/s, f136..239 T7 Z=0.65m)

What it REWORKS (E6 Motion):
  - Worker 26-bone pose & gait across f000..f239 (heavy-load carry, braking, early anticipation crouch,
    rear-to-front weight-transfer upward heave, smooth C1 release & follow-through without locked arms or wrist snap-back,
    planted-foot 2-step pivot turn, unloaded lighter return gait without f160->161 whip spikes,
    early deceleration & cascaded final settle without f238 wrist jump or f239 pelvis drop).
  - Pre-release carried crate motion ONLY on f000..f119, joining C1-smoothly into locked f120 pose & velocity!

Outputs:
  - scene/scene_e6_motion.blend                       (E5 modular F1 rig + E3 painterly crate + E6 240f animation)
  - data/motion_e6.json                               (240f full kinematics, foot holds, hand-crate mesh SDF, milestones)
  - exchange/motion_e6_v1/motion_e6_rig_tracks.json   (camera-agnostic 26-bone matrix_basis/world + crate + events for M1!)
"""
import argparse
import importlib.util
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

IMG_W, IMG_H = 1344, 756
FPS = 24
TOTAL_FRAMES = 240

# Exact locked physical worker constants (identical to E1/E2/E5)
Z_SOLE = 0.000
Z_ANKLE = 0.085
Z_KNEE = 0.492
Z_HIP = 0.918
Z_PELVIS = 0.938
Z_WAIST = 1.068
Z_CHEST = 1.366
Z_SHOULDER = 1.386
Z_NECK = 1.456
Z_HEAD = 1.536
Z_CROWN = 1.740

Y_HIP = 0.095
Y_SHOULDER = 0.212
L_THIGH = Z_HIP - Z_KNEE    # 0.426 m
L_SHIN = Z_KNEE - Z_ANKLE   # 0.407 m
L_UPPER_ARM = 0.296
L_FOREARM = 0.262

L_PALM = 0.088
T_PALM = 0.024
L_FINGERS = 0.082
L_THUMB = 0.056

CRATE_HALF_EXTENTS = np.array([0.200, 0.270, 0.180], dtype=np.float64)

FOOT_SOLE_X_MIN = -0.062
FOOT_SOLE_X_MAX = +0.204
FOOT_HEEL_PIVOT_X = -0.056
FOOT_FLAT_CTR_X = +0.071
FOOT_BALL_PIVOT_X = +0.162


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    u = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return u * u * (3.0 - 2.0 * u)


def smootherstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    u = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_angle(a: float, b: float, u: float) -> float:
    diff = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + diff * u


def project_world_pt(cam_dict: dict, pt3):
    loc = np.array(cam_dict["cam_loc"], dtype=np.float64)
    right = np.array(cam_dict["basis_world"]["right"], dtype=np.float64)
    up = np.array(cam_dict["basis_world"]["up"], dtype=np.float64)
    fwd = np.array(cam_dict["basis_world"]["forward"], dtype=np.float64)
    v = np.asarray(pt3, dtype=np.float64) - loc
    zc = float(v @ fwd)
    xc = float(v @ right)
    yc = float(v @ up)
    f = cam_dict["focal_px"]
    u = cam_dict["principal_point_px"][0] + f * xc / zc
    vv = cam_dict["principal_point_px"][1] - f * yc / zc
    return [round(float(u), 3), round(float(vv), 3)]


def make_bone_matrix(head: Vector, tail: Vector, x_hint: Vector) -> Matrix:
    y_axis = (tail - head).normalized()
    x_proj = x_hint - y_axis * x_hint.dot(y_axis)
    if x_proj.length < 1e-5:
        alt = Vector((0, 1, 0)) if abs(y_axis.y) < 0.9 else Vector((0, 0, 1))
        x_proj = alt - y_axis * alt.dot(y_axis)
    x_axis = x_proj.normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, head.x),
        (x_axis.y, y_axis.y, z_axis.y, head.y),
        (x_axis.z, y_axis.z, z_axis.z, head.z),
        (0.0,      0.0,      0.0,      1.0),
    ))


def solve_2bone_ik(root_pt: Vector, target_pt: Vector, len1: float, len2: float, pole_hint: Vector, max_ext: float = 0.994):
    delta = target_pt - root_pt
    d = delta.length
    max_d = (len1 + len2) * max_ext
    min_d = abs(len1 - len2) + 0.02
    if d < 1e-5:
        dir_v = Vector((0, 0, -1))
        d = min_d
    else:
        dir_v = delta / d
    d_clamped = max(min_d, min(max_d, d))
    cos_a = (len1 * len1 + d_clamped * d_clamped - len2 * len2) / (2.0 * len1 * d_clamped)
    cos_a = max(-1.0, min(1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))

    pole = pole_hint - dir_v * pole_hint.dot(dir_v)
    if pole.length < 1e-5:
        pole = Vector((1, 0, 0)) - dir_v * dir_v.x
    pole.normalize()
    mid_pt = root_pt + dir_v * (len1 * cos_a) + pole * (len1 * sin_a)
    eff_target = root_pt + dir_v * d_clamped
    return mid_pt, eff_target


def ankle_from_foot_origin_and_pitch(origin_xy, z_deck: float, foot_yaw: float, pitch: float, pivot_x: float):
    Rz = Matrix.Rotation(foot_yaw, 3, "Z")
    R_ft = Rz @ Matrix.Rotation(-pitch, 3, "Y")
    w_pivot = Vector((origin_xy[0], origin_xy[1], z_deck)) + Rz @ Vector((pivot_x, 0.0, 0.0))
    ankle_w = w_pivot + R_ft @ Vector((-pivot_x, 0.0, Z_ANKLE))
    return ankle_w, R_ft, w_pivot


def eval_foot_from_holds(holds: list[dict], t: float, z_deck: float) -> dict:
    """Exact zero-slip pivot foot hold evaluator (supports optional ball-pivot heel-lift during heave!)."""
    for h in holds:
        if h["t0"] - 1e-9 <= t <= h["t1"] + 1e-9:
            dur = max(1e-6, h["t1"] - h["t0"])
            u_s = max(0.0, min(1.0, (t - h["t0"]) / dur))
            fy = h["yaw"]
            oxy = h["origin_xy"]
            if h.get("heave_push_roll", False):
                # Rear drive foot during heave (f112..126): pivots cleanly on forefoot ball without ANY horizontal slip!
                push_up = smoothstep(4.65, 5.00, t) * (1.0 - smoothstep(5.12, 5.55, t))
                if push_up > 0.02:
                    pitch = -0.22 * push_up
                    piv_x = FOOT_BALL_PIVOT_X
                    active_part = "forefoot"
                else:
                    pitch = 0.0
                    piv_x = FOOT_FLAT_CTR_X
                    active_part = "flat"
            elif h["roll"]:
                if u_s < 0.16:
                    k = 1.0 - smoothstep(0.0, 0.16, u_s)
                    pitch = +0.18 * k
                    piv_x = FOOT_HEEL_PIVOT_X
                    active_part = "heel"
                elif u_s <= 0.72:
                    pitch = 0.0
                    piv_x = FOOT_FLAT_CTR_X
                    active_part = "flat"
                else:
                    k = smoothstep(0.72, 1.00, u_s)
                    pitch = -0.24 * k
                    piv_x = FOOT_BALL_PIVOT_X
                    active_part = "forefoot"
            else:
                pitch = 0.0
                piv_x = FOOT_FLAT_CTR_X
                active_part = "flat"
            ankle_w, _, w_piv = ankle_from_foot_origin_and_pitch(oxy, z_deck, fy, pitch, piv_x)
            return {
                "stance": True, "activePart": active_part, "holdId": int(h["id"]),
                "stanceProgress": float(u_s), "originXY": np.array(oxy, dtype=np.float64),
                "yaw": float(fy), "pitch": float(pitch), "ankleWorld": ankle_w,
                "contactWorld": w_piv, "pivotX": float(piv_x),
            }

    prev_h, next_h = None, None
    for i in range(len(holds) - 1):
        if holds[i]["t1"] < t < holds[i + 1]["t0"]:
            prev_h, next_h = holds[i], holds[i + 1]
            break
    if prev_h is None:
        h = holds[0] if t < holds[0]["t0"] else holds[-1]
        ankle_w, _, w_piv = ankle_from_foot_origin_and_pitch(h["origin_xy"], z_deck, h["yaw"], 0.0, FOOT_FLAT_CTR_X)
        return {
            "stance": True, "activePart": "flat", "holdId": int(h["id"]), "stanceProgress": 0.5,
            "originXY": np.array(h["origin_xy"], dtype=np.float64), "yaw": float(h["yaw"]), "pitch": 0.0,
            "ankleWorld": ankle_w, "contactWorld": w_piv, "pivotX": FOOT_FLAT_CTR_X,
        }

    u_w = max(0.0, min(1.0, (t - prev_h["t1"]) / max(1e-6, next_h["t0"] - prev_h["t1"])))
    p_start_pitch = -0.24 if prev_h["roll"] else 0.0
    p_start_piv = FOOT_BALL_PIVOT_X if prev_h["roll"] else FOOT_FLAT_CTR_X
    p_end_pitch = +0.18 if next_h["roll"] else 0.0
    p_end_piv = FOOT_HEEL_PIVOT_X if next_h["roll"] else FOOT_FLAT_CTR_X

    ank0, _, _ = ankle_from_foot_origin_and_pitch(prev_h["origin_xy"], z_deck, prev_h["yaw"], p_start_pitch, p_start_piv)
    ank1, _, _ = ankle_from_foot_origin_and_pitch(next_h["origin_xy"], z_deck, next_h["yaw"], p_end_pitch, p_end_piv)

    s_xy = 0.35 * u_w + 0.65 * smoothstep(0.0, 1.0, u_w)
    lift_h = prev_h.get("swing_lift_m", 0.100)
    z_arc = lift_h * (math.sin(math.pi * u_w) ** 1.25)
    ankle_w = Vector((
        ank0.x + (ank1.x - ank0.x) * s_xy,
        ank0.y + (ank1.y - ank0.y) * s_xy,
        ank0.z + (ank1.z - ank0.z) * u_w + z_arc,
    ))
    pitch = p_start_pitch * (1.0 - smoothstep(0.0, 0.35, u_w)) + p_end_pitch * smoothstep(0.65, 1.0, u_w)
    fy = lerp_angle(prev_h["yaw"], next_h["yaw"], smoothstep(0.0, 1.0, u_w))
    oxy = np.array(prev_h["origin_xy"], dtype=np.float64) * (1.0 - s_xy) + np.array(next_h["origin_xy"], dtype=np.float64) * s_xy
    return {
        "stance": False, "activePart": "swing", "holdId": -1, "stanceProgress": float(u_w),
        "originXY": oxy, "yaw": float(fy), "pitch": float(pitch), "ankleWorld": ankle_w,
        "contactWorld": Vector((ankle_w.x, ankle_w.y, max(z_deck, ankle_w.z - Z_ANKLE))),
        "pivotX": FOOT_FLAT_CTR_X,
    }


def build_e6_motion_planner(surfaces: dict, motion_e2: dict):
    """
    E6 Biomechanical Motion Planner:
      - Keeps f120..f239 crate trajectory & f000..f239 ship trajectory 100% LOCKED to E2!
      - Reworks worker gait, braking, anticipation crouch, upward heave, follow-through,
        2-step planted-foot pivot turn, unloaded lighter return walk, and early cascaded settle.
      - Reworks f000..f119 pre-release crate trajectory to match worker weight/dip and join
        C1-smoothly into locked f120 position (s=+0.40, Z=2.25) & velocity (vn=+1.65, vz=+0.870).
    """
    lg = surfaces["local_geometry_world"]
    Z = float(surfaces["world_frame"]["locked_test_deck_z_m"])
    d_w = np.array(lg["d_world_ship_bow"], dtype=np.float64)
    n_w = np.array(lg["n_world_berth_outward"], dtype=np.float64)
    start_w = np.array(lg["walk_start_world"], dtype=np.float64)
    stop_w = np.array(lg["walk_stop_world"], dtype=np.float64)
    pt_w = np.array(lg["berth_point_world"], dtype=np.float64)
    ship_dock_w = np.array(lg["ship_docked_center_world"], dtype=np.float64)
    crate_landed_ctr = np.array(lg["crate_landed_center_world"], dtype=np.float64)

    walk_vec = stop_w[:2] - start_w[:2]
    walk_dist = float(np.linalg.norm(walk_vec))
    walk_dir = walk_vec / walk_dist
    walk_left = np.array([-walk_dir[1], walk_dir[0]], dtype=np.float64)

    walk_yaw = math.atan2(walk_dir[1], walk_dir[0])
    berth_yaw = math.atan2(n_w[1], n_w[0])
    return_yaw = math.atan2(-walk_dir[1], -walk_dir[0])
    return_yaw_ccw = return_yaw + (2.0 * math.pi if return_yaw < berth_yaw else 0.0)
    mid_turn_yaw = 0.5 * (berth_yaw + return_yaw_ccw)

    R_berth = np.array([[math.cos(berth_yaw), -math.sin(berth_yaw)], [math.sin(berth_yaw), math.cos(berth_yaw)]])
    R_mid = np.array([[math.cos(mid_turn_yaw), -math.sin(mid_turn_yaw)], [math.sin(mid_turn_yaw), math.cos(mid_turn_yaw)]])
    R_ret = np.array([[math.cos(return_yaw), -math.sin(return_yaw)], [math.sin(return_yaw), math.cos(return_yaw)]])
    ret_dir = -walk_dir
    ret_left = -walk_left

    locked_crate_pts = [np.array(fr["cratePose"]["centerWorld"], dtype=np.float64) for fr in motion_e2["frames"]]
    locked_crate_yaws = [float(fr["cratePose"]["yawRad"]) for fr in motion_e2["frames"]]
    locked_ship_pts = [np.array(fr["shipPose"]["centerWorld"], dtype=np.float64) for fr in motion_e2["frames"]]
    crate_ship_yaw = float(locked_crate_yaws[120])

    # Exact f120 release anchor (verified against E2)
    t_release = 5.000
    t_dip = 111.0 / float(FPS)    # 4.625 s (f111: bottom of anticipation crouch, 9 frames before release!)
    T_drive = t_release - t_dip   # 0.375 s
    s_release = 0.400
    z_release = 2.250
    vn_release = 1.650
    vz_release = 0.870
    c_vz_crest = 0.65
    ds_drive = vn_release * T_drive * 0.5
    dz_drive = T_drive * (vz_release * 0.5 + c_vz_crest / 12.0)
    s_dip = s_release - ds_drive    # +0.090625 m
    z_dip = z_release - dz_drive    # 2.0665625 m

    # Smooth outbound progress s_out(t) in [0, walk_dist] with smooth braking into f101..104 (t=4.20..4.35s)
    t_out_end = 4.34
    def s_out(t: float) -> float:
        if t <= 0.0:
            return 0.0
        if t >= t_out_end:
            return walk_dist
        u = t / t_out_end
        u_b = 0.80
        v_c = 1.0 / (0.5 * (1.0 + u_b))
        if u <= u_b:
            frac = v_c * u
        else:
            w = (u - u_b) / (1.0 - u_b)
            frac = v_c * (u_b + (1.0 - u_b) * (w - (w ** 3 - 0.5 * (w ** 4))))
        return walk_dist * min(1.0, max(0.0, frac))

    # Smooth return walk progress s_ret(t) from t=5.96s (f143) to t=9.64s (f231.4): brisk 2.65 m/s unloaded cruise + gentle deceleration!
    t_ret_start = 5.96
    t_ret_end = 9.64
    def s_ret(t: float) -> float:
        if t <= t_ret_start:
            return 0.0
        if t >= t_ret_end:
            return walk_dist
        u = (t - t_ret_start) / (t_ret_end - t_ret_start)
        u_a, u_b = 0.14, 0.82
        area = 0.5 * u_a + (u_b - u_a) + 0.5 * (1.0 - u_b)
        v_c = 1.0 / area
        if u <= u_a:
            w = u / u_a
            frac = v_c * u_a * (w ** 3 - 0.5 * (w ** 4))
        elif u <= u_b:
            frac = v_c * (0.5 * u_a + (u - u_a))
        else:
            w = (u - u_b) / (1.0 - u_b)
            frac = v_c * (0.5 * u_a + (u_b - u_a) + (1.0 - u_b) * (w - (w ** 3 - 0.5 * (w ** 4))))
        return walk_dist * min(1.0, max(0.0, frac))

    # =========================================================================
    # ZERO-SLIP FOOT HOLD SCHEDULE (ALL SWING WINDOWS >= 0.24s, EVEN STRIDES!)
    # =========================================================================
    HALF_STANCE_Y = 0.122
    holds_L, holds_R = [], []
    hid = 1

    # 1. Heavy-load outbound carry steps (14 grounded steps with solid double-support overlap!)
    out_specs = [
        ("R", -0.520, -0.060, -0.30),
        ("L", -0.220,  0.220,  0.00),
        ("R",  0.160,  0.540,  None),
        ("L",  0.460,  0.840,  None),
        ("R",  0.780,  1.160,  None),
        ("L",  1.080,  1.460,  None),
        ("R",  1.400,  1.780,  None),
        ("L",  1.700,  2.080,  None),
        ("R",  2.020,  2.400,  None),
        ("L",  2.320,  2.700,  None),
        ("R",  2.640,  3.020,  None),
        ("L",  2.940,  3.320,  None),
        ("R",  3.260,  3.640,  None),
        ("L",  3.560,  3.940,  None),
    ]
    for side_k, t0, t1, s_ovr in out_specs:
        t_mid = 0.55 * t0 + 0.45 * t1
        s_val = s_ovr if s_ovr is not None else max(0.0, min(walk_dist - 0.40, s_out(t_mid)))
        sgn = +1.0 if side_k == "L" else -1.0
        yaw_f = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 1.6, walk_dist, s_val))
        oxy = start_w[:2] + walk_dir * s_val + walk_left * (sgn * HALF_STANCE_Y)
        rec = {
            "id": hid, "side": side_k, "t0": t0, "t1": t1, "origin_xy": oxy.tolist(),
            "yaw": float(yaw_f), "roll": True, "swing_lift_m": 0.090, "phase_tag": "carry_outbound",
        }
        hid += 1
        (holds_L if side_k == "L" else holds_R).append(rec)

    # 2. Grounded athletic berth split-stance for braking, anticipation crouch & loaded heave:
    berth_R_xy = stop_w[:2] + R_berth @ np.array([-0.20, -0.132])
    berth_L_xy = stop_w[:2] + R_berth @ np.array([+0.11, +0.128])
    holds_R.append({
        "id": hid, "side": "R", "t0": 3.880, "t1": 6.020, "origin_xy": berth_R_xy.tolist(),
        "yaw": float(berth_yaw), "roll": False, "heave_push_roll": True,
        "swing_lift_m": 0.085, "phase_tag": "berth_rear_drive_and_turn_pivot",
    }); hid += 1
    holds_L.append({
        "id": hid, "side": "L", "t0": 4.180, "t1": 5.680, "origin_xy": berth_L_xy.tolist(),
        "yaw": float(berth_yaw), "roll": False,
        "swing_lift_m": 0.085, "phase_tag": "berth_front_brace",
    }); hid += 1

    # 3. Clean 2-step planted-foot 180-deg pivot turn (ZERO sliding, ZERO whip spikes!):
    #    - R_berth planted until 6.020 while L steps 5.680 -> 5.950 (0.270s!) onto mid_L (5.950..6.300)
    #    - mid_L planted 5.950..6.300 while R steps 6.020 -> 6.280 (0.260s!) onto ret_R_0 (6.280..6.600)
    mid_L_xy = stop_w[:2] + R_mid @ np.array([-0.03, +0.122])
    ret_R_0_xy = stop_w[:2] + ret_dir * s_ret(6.440) + ret_left * (-0.115)
    holds_L.append({
        "id": hid, "side": "L", "t0": 5.950, "t1": 6.300, "origin_xy": mid_L_xy.tolist(),
        "yaw": float(mid_turn_yaw), "roll": False, "swing_lift_m": 0.085, "phase_tag": "turn_180_step_L",
    }); hid += 1
    holds_R.append({
        "id": hid, "side": "R", "t0": 6.280, "t1": 6.600, "origin_xy": ret_R_0_xy.tolist(),
        "yaw": float(return_yaw), "roll": True, "swing_lift_m": 0.110, "phase_tag": "turn_180_launch_R",
    }); hid += 1

    # 4. Lighter unloaded return walk (11 evenly-paced steps, dt=0.270s, swing=0.250s = 6.0 frames!)
    n_ret_steps = 11
    ret_dt = 0.270
    ret_stance_dur = 0.290  # same-foot swing = 2*0.270 - 0.290 = 0.250s (6.0 frames!)
    ret_t0_first = 6.560    # L prev ended 6.300 -> swing 0.260s! R next starts 6.830 (prev ended 6.600 -> swing 0.230s!)
    for k in range(n_ret_steps):
        side_k = "L" if (k % 2 == 0) else "R"
        t0 = ret_t0_first + k * ret_dt
        t1 = t0 + ret_stance_dur
        t_mid = 0.50 * (t0 + t1)
        s_val = max(0.35, min(walk_dist - 0.24, s_ret(t_mid)))
        sgn = +1.0 if side_k == "L" else -1.0
        oxy = stop_w[:2] + ret_dir * s_val + ret_left * (sgn * 0.112)
        rec = {
            "id": hid, "side": side_k, "t0": t0, "t1": t1, "origin_xy": oxy.tolist(),
            "yaw": float(return_yaw), "roll": True, "swing_lift_m": 0.112, "phase_tag": "empty_return",
        }
        hid += 1
        (holds_L if side_k == "L" else holds_R).append(rec)

    # Final resting double-stance (both feet planted flat and settled cleanly by t=9.78s / f234.7!):
    #   Last L (k=10) ends at 6.560 + 10*0.270 + 0.290 = 9.550s
    #   Last R (k=9)  ends at 6.560 +  9*0.270 + 0.290 = 9.280s
    end_R_xy = start_w[:2] + ret_left * (-0.116)
    end_L_xy = start_w[:2] - ret_dir * 0.03 + ret_left * (+0.116)
    holds_R.append({
        "id": hid, "side": "R", "t0": 9.530, "t1": 10.500, "origin_xy": end_R_xy.tolist(),
        "yaw": float(return_yaw), "roll": False, "swing_lift_m": 0.080, "phase_tag": "return_settle_R",
    }); hid += 1
    holds_L.append({
        "id": hid, "side": "L", "t0": 9.800, "t1": 10.500, "origin_xy": end_L_xy.tolist(),
        "yaw": float(return_yaw), "roll": False, "swing_lift_m": 0.080, "phase_tag": "return_settle_L",
    }); hid += 1

    for sname, hlist in (("L", holds_L), ("R", holds_R)):
        for i in range(len(hlist) - 1):
            gap = hlist[i + 1]["t0"] - hlist[i]["t1"]
            assert gap >= 0.22, f"Foot {sname} hold {hlist[i]['id']}->{hlist[i+1]['id']} swing too short: {gap:.4f}s"

    berth_center_xy = 0.5 * (berth_L_xy + berth_R_xy)
    berth_rear_xy = stop_w[:2] + R_berth @ np.array([-0.10, 0.0])
    berth_front_xy = stop_w[:2] + R_berth @ np.array([+0.16, 0.0])
    berth_recover_xy = stop_w[:2] + R_berth @ np.array([-0.03, 0.0])
    end_mid_xy = 0.5 * (end_L_xy + end_R_xy)

    def eval_pelvis_plan(t: float, fL: dict, fR: dict):
        # --- 1. Continuous Body Yaw ---
        s_o = s_out(min(t, t_out_end))
        yaw_out = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 2.0, walk_dist - 0.15, s_o))
        u_turn = smootherstep(5.68, 6.36, t)
        yaw = yaw_out + (return_yaw_ccw - berth_yaw) * u_turn
        if t >= t_out_end:
            yaw = berth_yaw + (return_yaw_ccw - berth_yaw) * u_turn

        u_turn_head = smootherstep(5.62, 6.24, t)
        u_turn_chest = smootherstep(5.66, 6.30, t)
        turn_spine_yaw = (return_yaw_ccw - berth_yaw) * (u_turn_chest - u_turn)
        turn_head_yaw = (return_yaw_ccw - berth_yaw) * (u_turn_head - u_turn_chest)

        # --- 2. Continuous Root XY ---
        if t < t_out_end:
            xy_path = start_w[:2] + walk_dir * s_out(t)
            b_arr = smootherstep(3.75, t_out_end, t)
            xy_base = xy_path * (1.0 - b_arr) + berth_center_xy * b_arr
            w_feet = 0.16 * (1.0 - b_arr)
            mid_feet = 0.5 * (fL["originXY"] + fR["originXY"])
            root_xy = xy_base * (1.0 - w_feet) + mid_feet * w_feet
        elif t < 5.68:
            u_back = smootherstep(4.30, t_dip, t)
            u_drive = smootherstep(t_dip, t_release, t)
            u_ft_peak = smoothstep(t_release, 5.14, t) * (1.0 - smoothstep(5.14, 5.54, t))
            u_rec = smootherstep(5.18, 5.68, t)

            xy_a = berth_center_xy * (1.0 - u_back) + berth_rear_xy * u_back
            xy_b = xy_a * (1.0 - u_drive) + berth_front_xy * u_drive
            xy_c = xy_b + R_berth @ np.array([+0.025 * u_ft_peak, 0.0])
            root_xy = xy_c * (1.0 - u_rec) + berth_recover_xy * u_rec
        elif t < 6.36:
            u_p = smootherstep(5.68, 6.36, t)
            w_piv_R = smoothstep(5.68, 5.84, t) * (1.0 - smoothstep(5.96, 6.10, t))
            w_piv_L = smoothstep(5.98, 6.12, t) * (1.0 - smoothstep(6.24, 6.36, t))
            xy_ret0 = stop_w[:2] + ret_dir * s_ret(t)
            xy_t = berth_recover_xy * (1.0 - u_p) + xy_ret0 * u_p
            root_xy = xy_t + (berth_R_xy - xy_t) * (0.22 * w_piv_R) + (mid_L_xy - xy_t) * (0.22 * w_piv_L)
        else:
            xy_ret = stop_w[:2] + ret_dir * s_ret(t)
            b_end = smootherstep(9.20, 9.80, t)
            mid_feet = 0.5 * (fL["originXY"] + fR["originXY"])
            w_feet = 0.14 * (1.0 - b_end)
            xy_walk = xy_ret * (1.0 - w_feet) + mid_feet * w_feet
            root_xy = xy_walk * (1.0 - b_end) + end_mid_xy * b_end

        # --- 3. Continuous Pelvis Height ---
        w_out = 1.0 - smootherstep(3.85, t_out_end, t)
        w_ret = smootherstep(6.22, 6.66, t) * (1.0 - smootherstep(9.18, 9.72, t))

        out_phase = (s_out(min(t, t_out_end)) / 1.22) * 2.0 * math.pi
        # Match arm-swing frequency exactly to step cadence (~1.42 m per full L+R stride)
        ret_phase = (s_ret(max(t, t_ret_start)) / 1.44) * 2.0 * math.pi

        bob_out = (-0.025 * (0.5 + 0.5 * math.sin(2.0 * out_phase - 0.5))) * w_out
        bob_ret = (0.016 * math.sin(2.0 * ret_phase - 0.3)) * w_ret

        brake_dip = -0.026 * smoothstep(3.96, 4.20, t) * (1.0 - smoothstep(4.24, 4.44, t))
        u_crouch_in = smootherstep(4.28, t_dip, t)
        u_drive_out = smootherstep(t_dip, t_release, t)
        u_stand_rec = smootherstep(5.04, 5.68, t)

        h_carry = 0.870
        h_crouch = 0.635
        h_heave = 0.788
        h_unloaded = 0.916

        h_base = h_carry
        h_base = lerp(h_base, h_crouch, u_crouch_in)
        h_base = lerp(h_base, h_heave, u_drive_out)
        h_base = lerp(h_base, h_unloaded, u_stand_rec)
        h_base -= 0.012 * w_ret
        h_base -= 0.016 * smoothstep(5.70, 6.02, t) * (1.0 - smoothstep(6.08, 6.36, t))
        settle_cushion = -0.012 * smoothstep(9.50, 9.72, t) * (1.0 - smoothstep(9.75, 9.95, t))

        pelvis_z_desired = Z + h_base + bob_out + bob_ret + brake_dip + settle_cushion

        # --- 4. Continuous Torso Pitch (clear backward lumbar counter-balance during heavy carry!) ---
        sp_carry = -0.115   # backward lumbar counter-balance under heavy crate!
        sp_brake = +0.075 * smoothstep(3.98, 4.24, t) * (1.0 - smoothstep(4.28, 4.50, t))
        sp_crouch = +0.575
        sp_heave = +0.485
        sp_ft_extra = +0.055 * smoothstep(5.00, 5.14, t) * (1.0 - smoothstep(5.16, 5.54, t))
        sp_unloaded = +0.032
        sp_ret_walk = +0.068
        sp_end_settle = +0.022 * smoothstep(9.52, 9.72, t) * (1.0 - smoothstep(9.75, 9.95, t))

        sp_pitch = sp_carry
        sp_pitch = lerp(sp_pitch, sp_crouch, u_crouch_in)
        sp_pitch = lerp(sp_pitch, sp_heave, u_drive_out)
        sp_pitch = lerp(sp_pitch, sp_unloaded, u_stand_rec)
        sp_pitch += sp_brake + sp_ft_extra + (sp_ret_walk - sp_unloaded) * w_ret + sp_end_settle

        pelvis_yaw_off = (0.055 * math.cos(out_phase)) * w_out + (0.085 * math.cos(ret_phase)) * w_ret
        spine_yaw = (-0.075 * math.cos(out_phase)) * w_out + (-0.135 * math.cos(ret_phase)) * w_ret + turn_spine_yaw
        head_yaw = -0.55 * ((-0.075 * math.cos(out_phase)) * w_out + (-0.135 * math.cos(ret_phase)) * w_ret) + turn_head_yaw

        return {
            "root_xy": root_xy,
            "pelvis_z_desired": pelvis_z_desired,
            "yaw": yaw,
            "pelvis_yaw_off": pelvis_yaw_off,
            "spine_pitch": sp_pitch,
            "spine_yaw": spine_yaw,
            "head_yaw": head_yaw,
            "w_out": w_out,
            "w_ret": w_ret,
            "out_phase": out_phase,
            "ret_phase": ret_phase,
            "bob_out": bob_out,
        }

    # --- 6. Continuous Pre-Release Crate Pose (f000..f119) + 100% LOCKED f120..f239 ---
    def eval_crate_pose(t: float, frame_idx: int, pelv_info: dict):
        if frame_idx >= 120:
            cp = locked_crate_pts[frame_idx].copy()
            cy = locked_crate_yaws[frame_idx]
            cphase = "free_flight" if frame_idx < 136 else "ship_attached"
            return cp, cy, cphase

        yaw = pelv_info["yaw"]
        fwd_2d = np.array([math.cos(yaw), math.sin(yaw)], dtype=np.float64)
        t_lag = max(0.0, t - 0.062)
        out_ph_lag = (s_out(min(t_lag, t_out_end)) / 1.22) * 2.0 * math.pi
        w_out_lag = 1.0 - smootherstep(3.85, t_out_end, t_lag)
        crate_bob = (-0.022 * (0.5 + 0.5 * math.sin(2.0 * out_ph_lag - 0.5))) * w_out_lag
        brake_surge = 0.036 * smoothstep(3.96, 4.22, t) * (1.0 - smoothstep(4.26, 4.52, t))
        c_carry_xy = pelv_info["root_xy"] + fwd_2d * (0.355 + brake_surge)
        c_carry_z = Z + 0.945 + crate_bob - 0.022 * smoothstep(3.96, 4.22, t) * (1.0 - smoothstep(4.26, 4.50, t))
        c_carry_yaw = lerp_angle(yaw + math.pi * 0.5, crate_ship_yaw, 0.0)

        dip_xy = pt_w[:2] + s_dip * n_w
        if t < t_dip:
            u_g = smootherstep(4.24, t_dip, t)
            c_xy = c_carry_xy * (1.0 - u_g) + dip_xy * u_g
            c_z = lerp(c_carry_z, z_dip, u_g)
            c_yaw = lerp_angle(c_carry_yaw, crate_ship_yaw, smootherstep(3.75, 4.55, t))
            return np.array([c_xy[0], c_xy[1], c_z], dtype=np.float64), float(c_yaw), "held"
        else:
            u = max(0.0, min(1.0, (t - t_dip) / T_drive))
            s_c = s_dip + vn_release * T_drive * (u ** 3 - 0.5 * (u ** 4))
            z_c = z_dip + T_drive * (vz_release * (u ** 3 - 0.5 * (u ** 4)) + c_vz_crest * ((u ** 3) / 3.0 - (u ** 4) / 4.0))
            c_xy = pt_w[:2] + s_c * n_w
            return np.array([c_xy[0], c_xy[1], z_c], dtype=np.float64), float(crate_ship_yaw), "held"

    def eval_state(frame_idx: int) -> dict:
        t = frame_idx / float(FPS)
        fL = eval_foot_from_holds(holds_L, t, Z)
        fR = eval_foot_from_holds(holds_R, t, Z)
        pelv = eval_pelvis_plan(t, fL, fR)
        crate_pos, crate_yaw, crate_phase = eval_crate_pose(t, frame_idx, pelv)
        sh_pos = locked_ship_pts[frame_idx].copy()

        if frame_idx < 96:
            phase = "carry_outbound"
        elif frame_idx < 105:
            phase = "berth_brake"
        elif frame_idx < 112:
            phase = "anticipation_dip"
        elif frame_idx < 120:
            phase = "loaded_heave_drive"
        elif frame_idx < 136:
            phase = "over_gunwale_flight"
        elif frame_idx < 138:
            phase = "landed_followthrough"
        elif frame_idx < 154:
            phase = "turn_180_pivot"
        elif frame_idx < 224:
            phase = "empty_return"
        else:
            phase = "return_settle"

        return {
            "t": float(t),
            "frame": int(frame_idx),
            "phase": phase,
            "root_xy": pelv["root_xy"],
            "root_world": np.array([pelv["root_xy"][0], pelv["root_xy"][1], Z], dtype=np.float64),
            "pelvis_z_desired": float(pelv["pelvis_z_desired"]),
            "yaw": float(pelv["yaw"]),
            "pelvis_yaw_off": float(pelv["pelvis_yaw_off"]),
            "spine_pitch": float(pelv["spine_pitch"]),
            "spine_yaw": float(pelv["spine_yaw"]),
            "head_yaw": float(pelv["head_yaw"]),
            "w_out": float(pelv["w_out"]),
            "w_ret": float(pelv["w_ret"]),
            "ret_phase": float(pelv["ret_phase"]),
            "foot_L": fL,
            "foot_R": fR,
            "double_support": bool(fL["stance"] and fR["stance"]),
            "crate_pos": crate_pos,
            "crate_yaw": float(crate_yaw),
            "crate_phase": crate_phase,
            "ship_pos": sh_pos,
            "ship_docked": bool(frame_idx >= 92),
        }

    return {
        "eval_state": eval_state,
        "z_deck": Z,
        "pt_w": pt_w,
        "n_w": n_w,
        "d_w": d_w,
        "start_w": start_w,
        "stop_w": stop_w,
        "berth_yaw": berth_yaw,
        "return_yaw": return_yaw,
        "holds_L": holds_L,
        "holds_R": holds_R,
        "crate_ship_yaw": crate_ship_yaw,
        "f120_crate_pos": locked_crate_pts[120].copy(),
    }


def solve_e6_full_body_pose(state: dict, planner: dict):
    """
    26-bone biomechanical full-body pose solver with:
      - Zero-slip planted legs (ik_err == 0 guaranteed by smooth pelvis reach limit)
      - Bent load-bearing arms with lower-side / under-corner cupped palms (ZERO crate penetration!)
      - Smooth C1 release at f120 -> natural forward/lateral open-hand follow-through (NO wrist snap-back!)
      - Continuous smooth-envelope unloaded arm swing (NO hard mode switching -> NO f160->161 or f238 spikes!)
    """
    t = state["t"]
    f_idx = state["frame"]
    yaw = state["yaw"]
    root_xy = state["root_xy"]
    fL = state["foot_L"]
    fR = state["foot_R"]

    R_pelvis = Matrix.Rotation(yaw + state["pelvis_yaw_off"], 3, "Z")
    p_fwd = R_pelvis @ Vector((1, 0, 0))
    p_left = R_pelvis @ Vector((0, 1, 0))
    p_up = R_pelvis @ Vector((0, 0, 1))

    # --- 1. Lower body with guaranteed zero-error leg reach ---
    desired_pelvis_z = state["pelvis_z_desired"]
    max_leg_reach = (L_THIGH + L_SHIN) * 0.982
    hip_z_offset = Z_HIP - Z_PELVIS
    hip_L_xy = Vector((root_xy[0], root_xy[1], 0.0)) + Vector((p_left.x * Y_HIP, p_left.y * Y_HIP, 0.0))
    hip_R_xy = Vector((root_xy[0], root_xy[1], 0.0)) - Vector((p_left.x * Y_HIP, p_left.y * Y_HIP, 0.0))

    max_pelvis_z = desired_pelvis_z
    for hip_xy, ank in ((hip_L_xy, fL["ankleWorld"]), (hip_R_xy, fR["ankleWorld"])):
        d_xy = math.hypot(ank.x - hip_xy.x, ank.y - hip_xy.y)
        if d_xy < max_leg_reach - 0.04:
            dz_avail = math.sqrt(max(0.01, max_leg_reach * max_leg_reach - d_xy * d_xy))
            max_pelvis_z = min(max_pelvis_z, ank.z + dz_avail - hip_z_offset)
        else:
            max_pelvis_z = min(max_pelvis_z, ank.z + 0.35)

    pelvis_pos = Vector((root_xy[0], root_xy[1], max_pelvis_z))
    pelvis_tail = pelvis_pos + p_up * (Z_WAIST - Z_PELVIS)

    sp_p = state["spine_pitch"]
    sp_y = state["spine_yaw"]
    hd_y = state["head_yaw"]

    R_sp_lo = R_pelvis @ Euler((0.0, sp_p * 0.48, sp_y * 0.45), "XYZ").to_matrix()
    sp_lo_tail = pelvis_tail + (R_sp_lo @ Vector((0, 0, 1))) * (1.218 - Z_WAIST)

    R_sp_up = R_pelvis @ Euler((0.0, sp_p, sp_y), "XYZ").to_matrix()
    sp_up_fwd = R_sp_up @ Vector((1, 0, 0))
    sp_up_left = R_sp_up @ Vector((0, 1, 0))
    sp_up_up = R_sp_up @ Vector((0, 0, 1))
    sp_up_tail = sp_lo_tail + sp_up_up * (Z_NECK - 1.218)

    hd_p = -sp_p * 0.65
    R_neck = R_sp_up @ Euler((0.0, hd_p * 0.42, hd_y * 0.40), "XYZ").to_matrix()
    neck_tail = sp_up_tail + (R_neck @ Vector((0, 0, 1))) * (Z_HEAD - Z_NECK)
    R_head = R_sp_up @ Euler((0.0, hd_p, hd_y), "XYZ").to_matrix()
    head_tail = neck_tail + (R_head @ Vector((0, 0, 1))) * (Z_CROWN - Z_HEAD)

    hip_L = pelvis_pos + p_left * Y_HIP + p_up * (Z_HIP - Z_PELVIS)
    hip_R = pelvis_pos - p_left * Y_HIP + p_up * (Z_HIP - Z_PELVIS)
    fy_L, fy_R = fL["yaw"], fR["yaw"]
    knee_pole_L = Matrix.Rotation(fy_L, 3, "Z") @ Vector((1.0, +0.14, 0.0))
    knee_pole_R = Matrix.Rotation(fy_R, 3, "Z") @ Vector((1.0, -0.14, 0.0))
    knee_L, ankle_L_eff = solve_2bone_ik(hip_L, fL["ankleWorld"], L_THIGH, L_SHIN, knee_pole_L)
    knee_R, ankle_R_eff = solve_2bone_ik(hip_R, fR["ankleWorld"], L_THIGH, L_SHIN, knee_pole_R)
    ik_err_L = float((ankle_L_eff - fL["ankleWorld"]).length)
    ik_err_R = float((ankle_R_eff - fR["ankleWorld"]).length)

    R_ft_L = Matrix.Rotation(fy_L, 3, "Z") @ Matrix.Rotation(-fL["pitch"], 3, "Y")
    R_ft_R = Matrix.Rotation(fy_R, 3, "Z") @ Matrix.Rotation(-fR["pitch"], 3, "Y")
    foot_tail_L = ankle_L_eff + R_ft_L @ Vector((0.17, 0.0, -0.060))
    foot_tail_R = ankle_R_eff + R_ft_R @ Vector((0.17, 0.0, -0.060))
    foot_up_L = R_ft_L @ Vector((0, 0, 1))
    foot_up_R = R_ft_R @ Vector((0, 0, 1))

    # --- 2. Scapula protraction & load depression ---
    u_carry_wt = 1.0 - smootherstep(5.00, 5.55, t)
    u_heave_reach = smootherstep(4.625, 5.00, t) * (1.0 - smootherstep(5.04, 5.55, t))
    protract = 0.022 * u_carry_wt + 0.036 * u_heave_reach
    sh_drop = 0.018 * u_carry_wt + 0.010 * u_heave_reach

    sh_L = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.218 - sh_drop) + sp_up_left * Y_SHOULDER + sp_up_fwd * (protract - 0.01)
    sh_R = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.218 - sh_drop) - sp_up_left * Y_SHOULDER + sp_up_fwd * (protract - 0.01)

    c_pos = Vector(state["crate_pos"].tolist())
    c_yaw = state["crate_yaw"]
    R_cr = Matrix.Rotation(c_yaw, 3, "Z")
    side_axis = R_cr @ Vector((1.0, 0.0, 0.0))
    if side_axis.dot(sp_up_left) < 0:
        side_axis = -side_axis
    fwd_axis = R_cr @ Vector((0.0, 1.0, 0.0))
    if fwd_axis.dot(sp_up_fwd) < 0:
        fwd_axis = -fwd_axis
    up_axis = Vector((0.0, 0.0, 1.0))

    def build_hand_bones(wr_pos, palm_dir, thumb_edge, side_sgn, finger_curl_rad, thumb_abduct_rad):
        p_y = palm_dir.normalized()
        t_x = (thumb_edge - p_y * thumb_edge.dot(p_y)).normalized()
        p_z = t_x.cross(p_y).normalized()
        inward_n = (-side_sgn) * p_z

        knuckle = wr_pos + p_y * L_PALM
        fg_dir = (math.cos(finger_curl_rad) * p_y + math.sin(finger_curl_rad) * inward_n).normalized()
        fingertip = knuckle + fg_dir * L_FINGERS

        th_base = wr_pos + p_y * 0.022 + t_x * 0.026
        th_dir = (math.cos(thumb_abduct_rad) * p_y + math.sin(thumb_abduct_rad) * t_x).normalized()
        th_tip = th_base + th_dir * L_THUMB
        return {
            "palm": (wr_pos, knuckle, t_x),
            "fingers": (knuckle, fingertip, t_x),
            "thumb": (th_base, th_tip, t_x),
            "palm_center": wr_pos + p_y * (0.5 * L_PALM) + inward_n * (0.5 * T_PALM),
            "knuckle": knuckle,
            "fingertip": fingertip,
            "thumb_tip": th_tip,
            "inward_normal": inward_n,
            "palm_dir": p_y,
        }

    # --- 3. Continuous Unloaded Arm Pose Helper (relaxed ±24 deg swing, ZERO spikes!) ---
    def eval_unloaded_arms():
        w_walk = state["w_ret"]
        swing_sig = math.cos(state["ret_phase"]) * w_walk
        settle_sway = 0.05 * math.sin((t - 9.42) * 5.2) * smoothstep(9.28, 9.54, t) * (1.0 - smoothstep(9.58, 9.95, t))
        pL = -0.38 * swing_sig + settle_sway
        pR = +0.38 * swing_sig - settle_sway
        eL = 0.38 + 0.24 * max(0.0, pL) + 0.08 * (1.0 - w_walk)
        eR = 0.38 + 0.24 * max(0.0, pR) + 0.08 * (1.0 - w_walk)
        u_turn_bal = smoothstep(5.68, 5.98, t) * (1.0 - smoothstep(6.14, 6.38, t))
        abduct = 0.16 + 0.09 * u_turn_bal

        uL = (R_sp_up @ (Matrix.Rotation(-(pL + 0.06), 3, "Y") @ Matrix.Rotation(+abduct, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR = (R_sp_up @ (Matrix.Rotation(-(pR + 0.06), 3, "Y") @ Matrix.Rotation(-abduct, 3, "X") @ Vector((0, 0, -1)))).normalized()
        e_L = sh_L + uL * L_UPPER_ARM
        e_R = sh_R + uR * L_UPPER_ARM
        fL_d = (R_sp_up @ (Matrix.Rotation(-(pL + 0.06 + eL), 3, "Y") @ Matrix.Rotation(+0.07, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_d = (R_sp_up @ (Matrix.Rotation(-(pR + 0.06 + eR), 3, "Y") @ Matrix.Rotation(-0.07, 3, "X") @ Vector((0, 0, -1)))).normalized()
        w_L = e_L + fL_d * L_FOREARM
        w_R = e_R + fR_d * L_FOREARM
        h_L = build_hand_bones(w_L, fL_d, sp_up_fwd, +1, math.radians(18.0), math.radians(18.0))
        h_R = build_hand_bones(w_R, fR_d, sp_up_fwd, -1, math.radians(18.0), math.radians(18.0))
        return e_L, w_L, h_L, e_R, w_R, h_R, fL_d, fR_d

    c_pos_f120 = Vector(planner["f120_crate_pos"].tolist())
    u_drive_arm = smootherstep(4.625, 5.000, t)
    z_off_grip = lerp(-0.072, -0.025, u_drive_arm)
    fwd_back_grip = lerp(0.145, 0.168, u_drive_arm)
    cup_roll = lerp(0.08, 0.02, u_drive_arm)
    # Snug +2.0..+5.8mm contact during carry/heave, +7.5mm clean release unclamp at f120!
    gap_extra = 0.0055 + 0.0030 * smoothstep(4.94, 5.00, t)

    if f_idx <= 120:
        lat_dist = CRATE_HALF_EXTENTS[0] + 0.5 * T_PALM + gap_extra
        wr_L_tgt = c_pos + side_axis * lat_dist - fwd_axis * fwd_back_grip + up_axis * z_off_grip
        wr_R_tgt = c_pos - side_axis * lat_dist - fwd_axis * fwd_back_grip + up_axis * z_off_grip
        pole_L = -sp_up_fwd * 0.42 + sp_up_left * 0.65 - up_axis * 0.62
        pole_R = -sp_up_fwd * 0.42 - sp_up_left * 0.65 - up_axis * 0.62
        elb_L, wr_L = solve_2bone_ik(sh_L, wr_L_tgt, L_UPPER_ARM, L_FOREARM, pole_L, max_ext=0.975)
        elb_R, wr_R = solve_2bone_ik(sh_R, wr_R_tgt, L_UPPER_ARM, L_FOREARM, pole_R, max_ext=0.975)

        pitch_palm = lerp(-0.16, +0.16, u_drive_arm)
        palm_dir_L = (fwd_axis * math.cos(pitch_palm) + up_axis * math.sin(pitch_palm)).normalized()
        palm_dir_R = palm_dir_L.copy()
        th_L = (up_axis * math.cos(cup_roll) - side_axis * math.sin(cup_roll)).normalized()
        th_R = (up_axis * math.cos(cup_roll) + side_axis * math.sin(cup_roll)).normalized()
        fg_curl = -6.0 * smoothstep(4.95, 5.00, t)
        th_abd = lerp(22.0, 32.0, smoothstep(4.95, 5.00, t))
        hand_L = build_hand_bones(wr_L, palm_dir_L, th_L, +1, math.radians(fg_curl), math.radians(th_abd))
        hand_R = build_hand_bones(wr_R, palm_dir_R, th_R, -1, math.radians(fg_curl), math.radians(th_abd))
        arm_kin_state = "e6_release_unclamp" if f_idx == 120 else ("e6_heave_drive" if f_idx >= 111 else "e6_carry_cupped")
    elif t < 5.70:
        dt_rel = max(0.0, t - 5.000)

        lat_0 = CRATE_HALF_EXTENTS[0] + 0.5 * T_PALM + 0.0085
        wr_L_0 = c_pos_f120 + side_axis * lat_0 - fwd_axis * 0.168 + up_axis * (-0.025)
        wr_R_0 = c_pos_f120 - side_axis * lat_0 - fwd_axis * 0.168 + up_axis * (-0.025)

        # Natural heavy-release follow-through: hands decelerate smoothly along release vector
        # (slight forward carry then gentle downward drop as load leaves palms, modest lateral opening
        # so camera-side L hand clears crate 2D silhouette cleanly by f122 without violent snap-back!)
        k_arc = 1.0 - math.exp(-dt_rel / 0.080)
        u_lower = smootherstep(0.10, 0.66, dt_rel)
        # Hands decelerate smoothly as heavy crate shoots forward (+1.65 m/s) & upward (+0.87 m/s):
        # gentle forward follow-through inertia decelerates cleanly while hands open & settle downward
        fwd_ft = -0.095 * k_arc
        up_ft = -0.150 * k_arc
        lat_ft_L = 0.024 * k_arc
        lat_ft_R = 0.060 * k_arc

        wr_L_ft = wr_L_0 + fwd_axis * fwd_ft + up_axis * up_ft + side_axis * lat_ft_L
        wr_R_ft = wr_R_0 + fwd_axis * fwd_ft + up_axis * up_ft - side_axis * lat_ft_R

        _, wr_L_idle, _, _, wr_R_idle, _, fL_id, fR_id = eval_unloaded_arms()
        mid_out = 0.045 * math.sin(math.pi * u_lower)
        wr_L_tgt = wr_L_ft.lerp(wr_L_idle, u_lower) + sp_up_left * mid_out
        wr_R_tgt = wr_R_ft.lerp(wr_R_idle, u_lower) - sp_up_left * mid_out

        pole_L = -sp_up_fwd * 0.55 + sp_up_left * 0.62 - up_axis * 0.55
        pole_R = -sp_up_fwd * 0.55 - sp_up_left * 0.62 - up_axis * 0.55
        elb_L, wr_L = solve_2bone_ik(sh_L, wr_L_tgt, L_UPPER_ARM, L_FOREARM, pole_L, max_ext=0.955)
        elb_R, wr_R = solve_2bone_ik(sh_R, wr_R_tgt, L_UPPER_ARM, L_FOREARM, pole_R, max_ext=0.955)

        # Open palms follow through forward-down naturally after releasing heavy crate
        p_ft_L = (fwd_axis * 0.62 - up_axis * (0.28 + 0.35 * k_arc) + side_axis * (0.18 * k_arc)).normalized()
        p_ft_R = (fwd_axis * 0.62 - up_axis * (0.28 + 0.35 * k_arc) - side_axis * (0.24 * k_arc)).normalized()
        pL_dir = p_ft_L.lerp(fL_id, u_lower).normalized()
        pR_dir = p_ft_R.lerp(fR_id, u_lower).normalized()
        t_edge_L = up_axis.lerp(sp_up_fwd, u_lower).normalized()
        t_edge_R = up_axis.lerp(sp_up_fwd, u_lower).normalized()
        fg_curl = lerp(-16.0 * k_arc - 6.0 * (1.0 - k_arc), 18.0, u_lower)
        th_abd = lerp(36.0, 18.0, u_lower)
        hand_L = build_hand_bones(wr_L, pL_dir, t_edge_L, +1, math.radians(fg_curl), math.radians(th_abd))
        hand_R = build_hand_bones(wr_R, pR_dir, t_edge_R, -1, math.radians(fg_curl), math.radians(th_abd))
        arm_kin_state = "e6_followthrough_arc" if dt_rel < 0.22 else "e6_arm_lowering"
    else:
        elb_L, wr_L, hand_L, elb_R, wr_R, hand_R, _, _ = eval_unloaded_arms()
        arm_kin_state = "e6_unloaded_walk" if state["w_ret"] > 0.10 else "e6_unloaded_turn_or_settle"

    fa_L_dir = (wr_L - elb_L).normalized()
    fa_R_dir = (wr_R - elb_R).normalized()
    wrist_angle_L_deg = math.degrees(math.acos(max(-1.0, min(1.0, fa_L_dir.dot(hand_L["palm_dir"])))))
    wrist_angle_R_deg = math.degrees(math.acos(max(-1.0, min(1.0, fa_R_dir.dot(hand_R["palm_dir"])))))

    # Skirt flare (matches E2/E5 rig weights)
    leg_spread = abs((fL["ankleWorld"] - fR["ankleWorld"]).dot(p_fwd))
    sk_F = 0.10 + 0.34 * leg_spread
    sk_B = -0.08 - 0.28 * leg_spread
    sk_F_h = pelvis_pos + p_fwd * 0.11 + p_up * 0.045
    sk_F_t = sk_F_h + (R_pelvis @ Matrix.Rotation(-sk_F, 3, "Y") @ Vector((0.05, 0.0, -0.42)))
    sk_B_h = pelvis_pos - p_fwd * 0.11 + p_up * 0.045
    sk_B_t = sk_B_h + (R_pelvis @ Matrix.Rotation(-sk_B, 3, "Y") @ Vector((-0.05, 0.0, -0.42)))
    sk_L_h = pelvis_pos + p_left * 0.14 + p_up * 0.045
    sk_L_t = sk_L_h + (R_pelvis @ Vector((0.0, 0.06, -0.42)))
    sk_R_h = pelvis_pos - p_left * 0.14 + p_up * 0.045
    sk_R_t = sk_R_h + (R_pelvis @ Vector((0.0, -0.06, -0.42)))

    targets = {
        "root":        (Vector((0, 0, 0)), Vector((0, 0, 0.20)), Vector((1, 0, 0))),
        "pelvis":      (pelvis_pos, pelvis_tail, p_fwd),
        "spine_lower": (pelvis_tail, sp_lo_tail, R_sp_lo @ Vector((1, 0, 0))),
        "spine_upper": (sp_lo_tail, sp_up_tail, sp_up_fwd),
        "neck":        (sp_up_tail, neck_tail, R_neck @ Vector((1, 0, 0))),
        "head":        (neck_tail, head_tail, R_head @ Vector((1, 0, 0))),
        "upper_arm_L": (sh_L, elb_L, sp_up_fwd),
        "forearm_L":   (elb_L, wr_L, sp_up_fwd),
        "palm_L":      hand_L["palm"],
        "fingers_L":   hand_L["fingers"],
        "thumb_L":     hand_L["thumb"],
        "upper_arm_R": (sh_R, elb_R, sp_up_fwd),
        "forearm_R":   (elb_R, wr_R, sp_up_fwd),
        "palm_R":      hand_R["palm"],
        "fingers_R":   hand_R["fingers"],
        "thumb_R":     hand_R["thumb"],
        "thigh_L":     (hip_L, knee_L, Matrix.Rotation(fy_L, 3, "Z") @ Vector((1, 0, 0))),
        "shin_L":      (knee_L, ankle_L_eff, Matrix.Rotation(fy_L, 3, "Z") @ Vector((1, 0, 0))),
        "foot_L":      (ankle_L_eff, foot_tail_L, foot_up_L),
        "thigh_R":     (hip_R, knee_R, Matrix.Rotation(fy_R, 3, "Z") @ Vector((1, 0, 0))),
        "shin_R":      (knee_R, ankle_R_eff, Matrix.Rotation(fy_R, 3, "Z") @ Vector((1, 0, 0))),
        "foot_R":      (ankle_R_eff, foot_tail_R, foot_up_R),
        "skirt_F":     (sk_F_h, sk_F_t, p_fwd),
        "skirt_B":     (sk_B_h, sk_B_t, p_fwd),
        "skirt_L":     (sk_L_h, sk_L_t, p_fwd),
        "skirt_R":     (sk_R_h, sk_R_t, p_fwd),
    }

    heel_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_HEEL_PIVOT_X, 0.0, -Z_ANKLE))
    flat_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_FLAT_CTR_X, 0.0, -Z_ANKLE))
    ball_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_BALL_PIVOT_X, 0.0, -Z_ANKLE))
    heel_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_HEEL_PIVOT_X, 0.0, -Z_ANKLE))
    flat_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_FLAT_CTR_X, 0.0, -Z_ANKLE))
    ball_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_BALL_PIVOT_X, 0.0, -Z_ANKLE))
    toe_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_SOLE_X_MAX, 0.0, 0.011 - Z_ANKLE))
    toe_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_SOLE_X_MAX, 0.0, 0.011 - Z_ANKLE))

    skel_info = {
        "pelvis": pelvis_pos,
        "head_crown": head_tail,
        "ankle_L": ankle_L_eff, "ankle_R": ankle_R_eff,
        "heel_L": heel_L_w, "flat_L": flat_L_w, "forefoot_L": ball_L_w,
        "heel_R": heel_R_w, "flat_R": flat_R_w, "forefoot_R": ball_R_w,
        "shoulder_L": sh_L, "elbow_L": elb_L, "wrist_L": wr_L,
        "palm_L": hand_L["palm_center"], "knuckle_L": hand_L["knuckle"], "fingertip_L": hand_L["fingertip"], "thumb_tip_L": hand_L["thumb_tip"],
        "shoulder_R": sh_R, "elbow_R": elb_R, "wrist_R": wr_R,
        "palm_R": hand_R["palm_center"], "knuckle_R": hand_R["knuckle"], "fingertip_R": hand_R["fingertip"], "thumb_tip_R": hand_R["thumb_tip"],
        "wrist_angle_L_deg": float(wrist_angle_L_deg),
        "wrist_angle_R_deg": float(wrist_angle_R_deg),
        "arm_kin_state": arm_kin_state,
        "ik_err_L_m": ik_err_L, "ik_err_R_m": ik_err_R,
        "sole_min_z_L_m": float(min(heel_L_w.z, flat_L_w.z, ball_L_w.z, toe_L_w.z)),
        "sole_min_z_R_m": float(min(heel_R_w.z, flat_R_w.z, ball_R_w.z, toe_R_w.z)),
    }
    return targets, skel_info


def load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def apply_pose_to_armature(arm_obj, bone_order, rest_mats, bone_targets, keyframe_frame=None):
    pbones = arm_obj.pose.bones
    pose_mats = {}
    for bname, parent_name in bone_order:
        if bname in bone_targets:
            h, t, xh = bone_targets[bname]
            pose_mats[bname] = make_bone_matrix(h, t, xh)
        else:
            pose_mats[bname] = rest_mats[bname].copy()

    basis_out = {}
    for bname, parent_name in bone_order:
        pb = pbones[bname]
        pb.rotation_mode = "QUATERNION"
        if parent_name is None:
            m_basis = rest_mats[bname].inverted() @ pose_mats[bname]
        else:
            m_local_rest = rest_mats[parent_name].inverted() @ rest_mats[bname]
            m_local_pose = pose_mats[parent_name].inverted() @ pose_mats[bname]
            m_basis = m_local_rest.inverted() @ m_local_pose
        pb.matrix_basis = m_basis
        if keyframe_frame is not None:
            pb.keyframe_insert(data_path="location", frame=keyframe_frame)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=keyframe_frame)
        loc, rot, _ = m_basis.decompose()
        basis_out[bname] = {
            "location": [round(float(v), 6) for v in loc],
            "rotation_quaternion_wxyz": [round(float(v), 6) for v in rot],
            "head_world": [round(float(v), 5) for v in bone_targets[bname][0]],
            "tail_world": [round(float(v), 5) for v in bone_targets[bname][1]],
        }
    return basis_out


def main():
    t0_all = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    e5_dir = args.e5_dir.resolve()
    out_dir = args.out_dir.resolve()

    cam = json.loads((e1_dir / "data" / "camera.json").read_text())
    surf_path = e2_dir / "exchange" / "e2_v1" / "surfaces.json"
    if not surf_path.exists():
        surf_path = e1_dir / "data" / "surfaces.json"
    surfaces = json.loads(surf_path.read_text())
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text())

    # Open read-only E2 master blend
    bpy.ops.wm.open_mainfile(filepath=str(e2_dir / "scene" / "scene_e2.blend"))
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = 239
    scene.render.fps = FPS

    arm_obj = bpy.data.objects["E2_WorkerRig"]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    ship_obj = bpy.data.objects["E0_Hero_Ship"]

    # Record exact E2 post-release crate poses (f120..239) and ship poses (f0..239) BEFORE modifying anything!
    ref_crate_f120_239 = {}
    ref_ship_f0_239 = {}
    for f in range(TOTAL_FRAMES):
        scene.frame_set(f)
        ref_ship_f0_239[f] = (crate_obj.location.copy(), ship_obj.location.copy())
        if f >= 120:
            ref_crate_f120_239[f] = (crate_obj.location.copy(), crate_obj.rotation_euler.copy())

    # Extract exact 26-bone hierarchy & rest matrices from E2_WorkerRig (zero pivot changes!)
    bone_order = []
    rest_mats = {}
    visited = set()
    def visit_bone(b):
        if b.name in visited:
            return
        if b.parent is not None:
            visit_bone(b.parent)
        visited.add(b.name)
        bone_order.append((b.name, b.parent.name if b.parent else None))
        rest_mats[b.name] = b.matrix_local.copy()
    for b in arm_obj.data.bones:
        visit_bone(b)
    assert len(bone_order) == 26, f"Expected 26 bones, got {len(bone_order)}"

    # Replace E2 worker meshes with EXACT E5 sculpted modular rig (1.7400 m, 17 base + 7 garments, F1 painterly)!
    e5_rig_mod = load_module_from_path("build_e5_worker_rig", e5_dir / "exchange" / "worker_e5_v1" / "scripts" / "build_e5_worker_rig.py")
    e5_res = e5_rig_mod.replace_worker_with_e5_modular(scene, shading_mode="f1_painterly")
    assert abs(e5_res["rest_z_max_m"] - 1.7400) < 1e-4, f"Rest height drift: {e5_res['rest_z_max_m']}"
    worker_objs = list(e5_res["meshes"])
    hand_objs = {"L": [o for o in worker_objs if o.pass_index == 106], "R": [o for o in worker_objs if o.pass_index == 107]}
    foot_objs = [o for o in worker_objs if o.pass_index in (102, 103, 104, 105)]

    # Attach EXACT E3 painterly crate materials so f000..f119 crate renders match E3's f120..f239 seamlessly!
    e3_sh_mod = load_module_from_path("step3_render_f1_f3_and_worker", e3_dir / "scripts" / "step3_render_f1_f3_and_worker.py")
    e3_sh_mod.build_painterly_solid_material(bpy.data.materials["Mat_CratePanel"], (0.44, 0.28, 0.14), rough=0.88, add_wood_grain=True, exposure=0.90)
    e3_sh_mod.build_painterly_solid_material(bpy.data.materials["Mat_CrateFrame"], (0.28, 0.17, 0.085), rough=0.90, add_wood_grain=True, exposure=0.90)

    # Clear ONLY worker rig action; replace with fresh E6_WorkerAction!
    if arm_obj.animation_data:
        arm_obj.animation_data_clear()
    arm_obj.animation_data_create()
    arm_act = bpy.data.actions.new("E6_WorkerAction")
    arm_obj.animation_data.action = arm_act

    # Replace crate action cleanly while copying f120..f239 EXACTLY verbatim from ref_crate_f120_239!
    if crate_obj.animation_data:
        crate_obj.animation_data_clear()
    crate_obj.animation_data_create()
    cr_act = bpy.data.actions.new("E6_CrateAction")
    crate_obj.animation_data.action = cr_act

    planner = build_e6_motion_planner(surfaces, motion_e2)

    motion_frames = []
    rig_tracks_frames = []
    max_ik_err = 0.0
    min_hand_gap_held_mm = 9999.0
    min_hand_gap_held_frame = -1
    max_hand_gap_held_mm = -9999.0
    gap_f120 = {}
    gap_f121 = {}
    gap_f122 = {}
    min_sole_world_z = 999.0
    min_sole_world_z_frame = -1

    for f_idx in range(TOTAL_FRAMES):
        scene.frame_set(f_idx)
        st = planner["eval_state"](f_idx)
        targets, sk = solve_e6_full_body_pose(st, planner)
        max_ik_err = max(max_ik_err, sk["ik_err_L_m"], sk["ik_err_R_m"])

        basis_out = apply_pose_to_armature(arm_obj, bone_order, rest_mats, targets, keyframe_frame=f_idx)

        # Keyframe crate: NEW E6 pose for f000..f119, BIT-EXACT locked E2 pose for f120..f239!
        if f_idx < 120:
            crate_obj.location = Vector(st["crate_pos"].tolist())
            crate_obj.rotation_mode = "XYZ"
            crate_obj.rotation_euler = Euler((0.0, 0.0, float(st["crate_yaw"])), "XYZ")
        else:
            loc_ref, rot_ref = ref_crate_f120_239[f_idx]
            crate_obj.location = loc_ref.copy()
            crate_obj.rotation_mode = "XYZ"
            crate_obj.rotation_euler = rot_ref.copy()
        crate_obj.keyframe_insert(data_path="location", frame=f_idx)
        crate_obj.keyframe_insert(data_path="rotation_euler", frame=f_idx)

        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()

        # Measure EXACT evaluated E5 hand mesh signed distance to crate OBB (f000..f130)
        hand_mesh_gap_mm = None
        if f_idx <= 130:
            c_inv = crate_obj.evaluated_get(deps).matrix_world.inverted()
            gaps = {}
            for side in ("L", "R"):
                pts_l = []
                for ho in hand_objs[side]:
                    ev = ho.evaluated_get(deps)
                    me = ev.to_mesh()
                    mw = ev.matrix_world
                    for v in me.vertices:
                        p = c_inv @ (mw @ v.co)
                        pts_l.append((p.x, p.y, p.z))
                    ev.to_mesh_clear()
                arr_l = np.array(pts_l, dtype=np.float64)
                q = np.abs(arr_l) - CRATE_HALF_EXTENTS[None, :]
                sd = np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(np.max(q, axis=1), 0.0)
                gaps[side] = round(float(sd.min() * 1000.0), 3)
            hand_mesh_gap_mm = gaps
            if f_idx <= 119:
                mg = min(gaps["L"], gaps["R"])
                xg = max(gaps["L"], gaps["R"])
                if mg < min_hand_gap_held_mm:
                    min_hand_gap_held_mm = mg
                    min_hand_gap_held_frame = f_idx
                max_hand_gap_held_mm = max(max_hand_gap_held_mm, xg)
            elif f_idx == 120:
                gap_f120 = gaps
            elif f_idx == 121:
                gap_f121 = gaps
            elif f_idx == 122:
                gap_f122 = gaps

        # Measure EXACT evaluated E5 foot mesh min world Z
        sole_z_ev = 999.0
        for fo in foot_objs:
            ev = fo.evaluated_get(deps)
            me = ev.to_mesh()
            mw = ev.matrix_world
            for v in me.vertices:
                pz = float((mw @ v.co).z)
                if pz < sole_z_ev:
                    sole_z_ev = pz
            ev.to_mesh_clear()
        if sole_z_ev < min_sole_world_z:
            min_sole_world_z = sole_z_ev
            min_sole_world_z_frame = f_idx

        def v3(v):
            return [round(float(v[0]), 6), round(float(v[1]), 6), round(float(v[2]), 6)]

        # Preserve exact E2 motion JSON schema for downstream compatibility!
        e2_fr = motion_e2["frames"][f_idx]
        c_loc_ev = crate_obj.location
        c_yaw_ev = float(crate_obj.rotation_euler.z)
        m_fr = {
            "frame": f_idx,
            "timeSec": round(f_idx / float(FPS), 6),
            "phase": st["phase"],
            "armKinState": sk["arm_kin_state"],
            "controllerTarget": {
                "rootWorld": v3(st["root_world"]),
                "bodyYawRad": round(float(st["yaw"]), 6),
                "doubleSupport": bool(st["double_support"]),
                "leftFoot": {
                    "stance": bool(st["foot_L"]["stance"]),
                    "activePart": st["foot_L"]["activePart"],
                    "holdId": int(st["foot_L"]["holdId"]),
                    "stanceProgress": round(float(st["foot_L"]["stanceProgress"]), 4),
                    "contactWorld": v3(st["foot_L"]["contactWorld"]),
                    "ankleWorld": v3(st["foot_L"]["ankleWorld"]),
                    "yawRad": round(float(st["foot_L"]["yaw"]), 6),
                    "pitchRad": round(float(st["foot_L"]["pitch"]), 6),
                },
                "rightFoot": {
                    "stance": bool(st["foot_R"]["stance"]),
                    "activePart": st["foot_R"]["activePart"],
                    "holdId": int(st["foot_R"]["holdId"]),
                    "stanceProgress": round(float(st["foot_R"]["stanceProgress"]), 4),
                    "contactWorld": v3(st["foot_R"]["contactWorld"]),
                    "ankleWorld": v3(st["foot_R"]["ankleWorld"]),
                    "yawRad": round(float(st["foot_R"]["yaw"]), 6),
                    "pitchRad": round(float(st["foot_R"]["pitch"]), 6),
                },
            },
            "skeletonJoints": {
                "pelvisWorld": v3(sk["pelvis"]),
                "headCrownWorld": v3(sk["head_crown"]),
                "ankleLWorld": v3(sk["ankle_L"]), "ankleRWorld": v3(sk["ankle_R"]),
                "heelLWorld": v3(sk["heel_L"]), "flatLWorld": v3(sk["flat_L"]), "forefootLWorld": v3(sk["forefoot_L"]),
                "heelRWorld": v3(sk["heel_R"]), "flatRWorld": v3(sk["flat_R"]), "forefootRWorld": v3(sk["forefoot_R"]),
                "shoulderLWorld": v3(sk["shoulder_L"]), "elbowLWorld": v3(sk["elbow_L"]), "wristLWorld": v3(sk["wrist_L"]),
                "palmLWorld": v3(sk["palm_L"]), "fingertipLWorld": v3(sk["fingertip_L"]), "thumbTipLWorld": v3(sk["thumb_tip_L"]),
                "shoulderRWorld": v3(sk["shoulder_R"]), "elbowRWorld": v3(sk["elbow_R"]), "wristRWorld": v3(sk["wrist_R"]),
                "palmRWorld": v3(sk["palm_R"]), "fingertipRWorld": v3(sk["fingertip_R"]), "thumbTipRWorld": v3(sk["thumb_tip_R"]),
                "wristAngleLDeg": round(float(sk["wrist_angle_L_deg"]), 3),
                "wristAngleRDeg": round(float(sk["wrist_angle_R_deg"]), 3),
                "soleMinZLM": round(float(sk["sole_min_z_L_m"]), 5),
                "soleMinZRM": round(float(sk["sole_min_z_R_m"]), 5),
                "evalSoleMeshMinZM": round(float(sole_z_ev), 5),
                "evalHandCrateGapMm": hand_mesh_gap_mm,
                "heelLUV": project_world_pt(cam, sk["heel_L"]),
                "flatLUV": project_world_pt(cam, sk["flat_L"]),
                "forefootLUV": project_world_pt(cam, sk["forefoot_L"]),
                "heelRUV": project_world_pt(cam, sk["heel_R"]),
                "flatRUV": project_world_pt(cam, sk["flat_R"]),
                "forefootRUV": project_world_pt(cam, sk["forefoot_R"]),
                "palmLUV": project_world_pt(cam, sk["palm_L"]),
                "palmRUV": project_world_pt(cam, sk["palm_R"]),
            },
            "cratePose": {
                "crateId": "crate_01",
                "phase": st["crate_phase"],
                "centerWorld": v3(c_loc_ev),
                "bottomZM": round(float(c_loc_ev.z - CRATE_HALF_EXTENTS[2]), 6),
                "yawRad": round(c_yaw_ev, 6),
                "screenUV": project_world_pt(cam, c_loc_ev),
                "shipLocalBlender": e2_fr["cratePose"]["shipLocalBlender"] if f_idx >= 136 else None,
                "shipLocalGltfMeters": e2_fr["cratePose"]["shipLocalGltfMeters"] if f_idx >= 136 else None,
            },
            "shipPose": e2_fr["shipPose"],
        }
        motion_frames.append(m_fr)
        rig_tracks_frames.append({
            "frame": f_idx,
            "timeSec": round(f_idx / float(FPS), 6),
            "phase": st["phase"],
            "rootWorld": v3(st["root_world"]),
            "bodyYawRad": round(float(st["yaw"]), 6),
            "crateWorldPos": v3(c_loc_ev),
            "crateYawRad": round(c_yaw_ev, 6),
            "cratePhase": st["crate_phase"],
            "bones": basis_out,
        })

    # Set linear interpolation on all fcurves (matching E2 exact per-frame sampled bake!)
    for act in (arm_act, cr_act):
        for fc in act.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

    # VERIFY post-bake parity on locked f120..239 crate & f0..239 ship!
    max_crate_lock_err = 0.0
    max_ship_lock_err = 0.0
    for f_idx in range(TOTAL_FRAMES):
        scene.frame_set(f_idx)
        _, ref_sh = ref_ship_f0_239[f_idx]
        max_ship_lock_err = max(max_ship_lock_err, float((ship_obj.location - ref_sh).length))
        if f_idx >= 120:
            ref_cr, _ = ref_crate_f120_239[f_idx]
            max_crate_lock_err = max(max_crate_lock_err, float((crate_obj.location - ref_cr).length))

    assert max_crate_lock_err < 1e-6, f"Post-release crate f120..239 drifted by {max_crate_lock_err} m!"
    assert max_ship_lock_err < 1e-6, f"Ship trajectory drifted by {max_ship_lock_err} m!"

    # Save scene/scene_e6_motion.blend
    scene_path = out_dir / "scene" / "scene_e6_motion.blend"
    scene_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(scene_path))

    # Save data/motion_e6.json
    motion_doc = {
        "schema": "starfire_e6_motion_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "fps": FPS,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": TOTAL_FRAMES / float(FPS),
        "rigName": "E2_WorkerRig",
        "boneCount": 26,
        "workerHeightRestM": 1.7400,
        "locksVerified": {
            "f120_239CrateMaxDiffM": round(max_crate_lock_err, 9),
            "f000_239ShipMaxDiffM": round(max_ship_lock_err, 9),
            "maxLegIkErrM": round(max_ik_err, 7),
        },
        "evalMeshContactSummary": {
            "f000_119MinHandCrateGapMm": round(min_hand_gap_held_mm, 3),
            "f000_119MinHandCrateGapFrame": min_hand_gap_held_frame,
            "f000_119MaxHandCrateGapMm": round(max_hand_gap_held_mm, 3),
            "f120HandCrateGapMm": gap_f120,
            "f121HandCrateGapMm": gap_f121,
            "f122HandCrateGapMm": gap_f122,
            "minEvalSoleMeshWorldZM": round(min_sole_world_z, 5),
            "minEvalSoleMeshWorldZFrame": min_sole_world_z_frame,
        },
        "events": [
            {"frame": 120, "timeSec": 5.0, "type": "CRATE_RELEASE", "crateId": "crate_01", "centerWorld": motion_frames[120]["cratePose"]["centerWorld"], "vzReleaseMps": 0.870, "vnReleaseMps": 1.650},
            {"frame": 136, "timeSec": round(136 / 24.0, 6), "type": "SHIPMENT_LANDED_SINGLE_FIRE", "crateId": "crate_01", "bench": "T7", "centerWorld": motion_frames[136]["cratePose"]["centerWorld"]},
        ],
        "holdsL": planner["holds_L"],
        "holdsR": planner["holds_R"],
        "frames": motion_frames,
    }
    (out_dir / "data" / "motion_e6.json").write_text(json.dumps(motion_doc, indent=2, ensure_ascii=False) + "\n")

    # Save camera-agnostic exchange/motion_e6_v1/motion_e6_rig_tracks.json for future M1 multi-camera re-render!
    rig_tracks_doc = {
        "schema": "starfire_motion_e6_rig_tracks_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "cameraAgnostic": True,
        "worldConventions": {
            "units": "meters",
            "upAxis": "+Z",
            "waterPlaneZ": 0.0,
            "jettyDeckZ": 1.50,
            "fps": FPS,
            "frameRange": [0, 239],
            "rigObjectName": "E2_WorkerRig",
            "crateObjectName": "E0_Wooden_Crate",
            "shipObjectName": "E0_Hero_Ship",
            "boneHierarchy": [{"name": b, "parent": p} for b, p in bone_order],
        },
        "sourceFrameMapping": {
            "workerAssetF": "f (0..239, ALL updated)",
            "crateAssetF": "f for 0..119 (updated pre-release), LOCKED E3 f for 120..136, LOCKED E3 136 for 137..239",
            "shipAssetF": "min(f, 92) [LOCKED unchanged]",
            "waterAssetF": "f (0..239) [LOCKED E4 V2 unchanged]",
        },
        "events": motion_doc["events"],
        "frames": rig_tracks_frames,
    }
    ex_dir = out_dir / "exchange" / "motion_e6_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)
    (ex_dir / "motion_e6_rig_tracks.json").write_text(json.dumps(rig_tracks_doc, separators=(",", ":")) + "\n")

    print(json.dumps({
        "status": "OK",
        "elapsedSec": round(time.time() - t0_all, 2),
        "sceneBlend": str(scene_path),
        "locksVerified": motion_doc["locksVerified"],
        "evalMeshContactSummary": motion_doc["evalMeshContactSummary"],
    }, indent=2))


if __name__ == "__main__":
    main()
