#!/usr/bin/env python3
"""
Starfire Experiment E6-Motion — Step 0:
1. Lock read-only baseline snapshot of local E4+E5 combined deliverable (`qa/baseline_e4_e5_snapshot.json`).
2. Run full 240-frame biomechanical & native-canvas foot-lock diagnosis on Baseline A (E2 motion + E5 rig)
   to verify that our E6 auditor reliably catches EVERY reported E2 defect before we modify a single keyframe:
   - Planted support-foot slip in native 1344x756 px (median / P95 / max horizontal & max vertical, stance-only!)
   - f107..115 9-frame dead statue freeze
   - f116..120 crate downward dip + sudden kink into f120 (+0.870 m/s)
   - f117..137 21-frame locked-straight elbow extension + f120->121 4.15 m/s wrist snap-back
   - f160->161 empty-return launch ankle (17.40 m/s) & wrist (19.22 m/s) whip spikes
   - f237..239 final wrist teleport (11.85 m/s) & f239 sudden 7.1 cm pelvis drop
   - Exact locked berth / jetty edge geometry & f120..239 crate trajectory reference

Runs under: PYTHONPATH=/usr/lib/python3/dist-packages /opt/pyenv/shims/python3
Zero hardcoded host paths via CLI flags (defaults resolve relative to workspace layout when omitted).
"""
import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

IMG_W, IMG_H = 1344, 756
FPS = 24
TOTAL_FRAMES = 240
SCALE_720P = 720.0 / 756.0
SCALE_1080P = 1080.0 / 756.0
CRATE_HALF_EXTENTS = np.array([0.200, 0.270, 0.180], dtype=np.float64)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def project_world_pt(cam: dict, pt3):
    lx, ly, lz = cam["cam_loc"]
    rx, ry, rz = cam["basis_world"]["right"]
    ux, uy, uz = cam["basis_world"]["up"]
    fx, fy, fz = cam["basis_world"]["forward"]
    vx, vy, vz = pt3[0] - lx, pt3[1] - ly, pt3[2] - lz
    zc = vx * fx + vy * fy + vz * fz
    xc = vx * rx + vy * ry + vz * rz
    yc = vx * ux + vy * uy + vz * uz
    f = cam["focal_px"]
    u = cam["principal_point_px"][0] + f * xc / zc
    v = cam["principal_point_px"][1] - f * yc / zc
    return (u, v, zc)


def unproject_to_z(cam: dict, u: float, v: float, z_plane: float):
    lx, ly, lz = cam["cam_loc"]
    rx, ry, rz = cam["basis_world"]["right"]
    ux, uy, uz = cam["basis_world"]["up"]
    fx, fy, fz = cam["basis_world"]["forward"]
    f = cam["focal_px"]
    cx, cy = cam["principal_point_px"]
    ku, kv = (u - cx) / f, (cy - v) / f
    dx = ku * rx + kv * ux + fx
    dy = ku * ry + kv * uy + fy
    dz = ku * rz + kv * uz + fz
    t = (z_plane - lz) / dz
    return (lx + t * dx, ly + t * dy, z_plane)


def percentile(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return float(s[0])
    idx = (p / 100.0) * (len(s) - 1)
    lo = int(math.floor(idx))
    hi = min(len(s) - 1, lo + 1)
    frac = idx - lo
    return float(s[lo] * (1.0 - frac) + s[hi] * frac)


def summarize_dist(vals):
    if not vals:
        return {"count": 0, "median": None, "p95": None, "max": None, "mean": None}
    return {
        "count": len(vals),
        "median": round(percentile(vals, 50), 4),
        "p95": round(percentile(vals, 95), 4),
        "max": round(max(vals), 4),
        "mean": round(sum(vals) / len(vals), 4),
    }


def extract_foot_patches_from_rg16_roi(rg16_path: Path, roi: list[int]):
    """Read exact 0-AA foot pass_index (102=L_heel, 103=L_fore, 104=R_heel, 105=R_fore) from worker RG16+ID ROI."""
    x0, y0, rw, rh = roi
    arr = np.asarray(Image.open(rg16_path).convert("RGBA"), dtype=np.uint8)
    oid = arr[..., 2]

    def stats_for_mask(mask):
        ys, xs = np.nonzero(mask)
        if xs.size == 0:
            return 0, None, None, None
        gx = xs.astype(np.float64) + x0 + 0.5
        gy = ys.astype(np.float64) + y0 + 0.5
        mean_uv = (float(gx.mean()), float(gy.mean()))
        # Bottom-edge average v per unique column (matching E1/E2 verify_e2_qa.py!)
        col_bot = {}
        for x, y in zip(gx, gy):
            if x not in col_bot or y > col_bot[x]:
                col_bot[x] = y
        ys_b = list(col_bot.values())
        return int(xs.size), mean_uv, float(sum(ys_b) / len(ys_b)), float(max(ys_b))

    res = {}
    for side, hid, fid in (("L", 102, 103), ("R", 104, 105)):
        mh = (oid == hid)
        mf = (oid == fid)
        ma = mh | mf
        hc, huv, hbv, _ = stats_for_mask(mh)
        fc, fuv, fbv, _ = stats_for_mask(mf)
        ac, auv, abv, alow = stats_for_mask(ma)
        res[side] = {
            "heel_px": hc, "forefoot_px": fc, "total_px": ac,
            "heel_contact_uv": huv, "forefoot_contact_uv": fuv,
            "flat_contact_uv": auv, "heel_band_uv": huv, "forefoot_band_uv": fuv,
            "heel_bottom_v": hbv, "forefoot_bottom_v": fbv, "flat_bottom_v": abv, "lowest_v": alow,
        }
    return res


def detect_planted_foot_slip(motion: dict, cam: dict, z_deck: float, rg16_dir: Path, worker_manifest: dict):
    """Exact E1/E2 stance-only foot-slip evaluator on 0-AA worker RG16+ID frames (never counts swing foot!)."""
    patches_by_f = {}
    for f in range(TOTAL_FRAMES):
        roi = worker_manifest["frames"][f"{f:03d}"]["workerRoi"]
        patches_by_f[f] = extract_foot_patches_from_rg16_roi(rg16_dir / f"f{f:03d}.png", roi)

    obs_list = []
    for f in range(TOTAL_FRAMES):
        fr = motion["frames"][f]
        ct = fr["controllerTarget"]
        sk = fr["skeletonJoints"]
        entry = {"step_idx": f, "frame_id": f}
        for side, ck in (("L", "leftFoot"), ("R", "rightFoot")):
            fc = ct[ck]
            ap = fc["activePart"]
            sk_xyz = sk[f"heel{side}World"] if ap == "heel" else (sk[f"forefoot{side}World"] if ap == "forefoot" else sk[f"flat{side}World"])
            deck_v = project_world_pt(cam, [sk_xyz[0], sk_xyz[1], z_deck])[1]
            entry[side] = {
                "stance": bool(fc["stance"]),
                "activePart": ap,
                "holdId": int(fc["holdId"]),
                "patch": patches_by_f[f][side],
                "deck_ref_v": deck_v,
            }
        obs_list.append(entry)

    all_stance_drifts = []
    all_vert_errs = []
    side_reports = {}
    for side in ("L", "R"):
        holds = []
        cur_hold = None
        last_step = None
        total_stance = 0
        measurable_stance = 0
        for ob in obs_list:
            s_ob = ob[side]
            st_i = ob["step_idx"]
            if s_ob["stance"]:
                total_stance += 1
                hid = s_ob["holdId"]
                contiguous = (last_step is not None and st_i == last_step + 1)
                if cur_hold is None or cur_hold["holdId"] != hid or not contiguous:
                    cur_hold = {"holdId": hid, "items": []}
                    holds.append(cur_hold)
                cur_hold["items"].append((st_i, ob["frame_id"], s_ob))
                last_step = st_i
            else:
                cur_hold = None
                last_step = None

        stance_records = []
        stance_max_drifts_px = []
        vert_errs_abs_px = []
        for h in holds:
            items = h["items"]
            if not items:
                continue
            max_h_px = max((it[2]["patch"]["heel_px"] for it in items), default=0)
            max_f_px = max((it[2]["patch"]["forefoot_px"] for it in items), default=0)
            h_vis_thr = max(3, int(round(0.75 * max_h_px)))
            f_vis_thr = max(3, int(round(0.75 * max_f_px)))

            cum_dx, cum_dy = 0.0, 0.0
            max_mag_px = 0.0
            max_mag_m = 0.0
            prev_item = None
            valid_in_hold = 0
            per_step_trace = []

            for step_i, fr_i, s_ob in items:
                patch = s_ob["patch"]
                ap = s_ob["activePart"]
                h_ok = patch["heel_px"] >= h_vis_thr and patch["heel_contact_uv"] is not None
                f_ok = patch["forefoot_px"] >= f_vis_thr and patch["forefoot_contact_uv"] is not None
                if ap == "heel":
                    ok, cur_uv, vis_mode = h_ok, patch["heel_contact_uv"], "heel"
                elif ap == "forefoot":
                    ok, cur_uv, vis_mode = f_ok, patch["forefoot_contact_uv"], "forefoot"
                else:
                    if h_ok and f_ok and patch["flat_contact_uv"] is not None:
                        ok, cur_uv, vis_mode = True, patch["flat_contact_uv"], "flat_both"
                    elif h_ok and patch["heel_band_uv"] is not None:
                        ok, cur_uv, vis_mode = True, patch["heel_band_uv"], "flat_heel_only"
                    elif f_ok and patch["forefoot_band_uv"] is not None:
                        ok, cur_uv, vis_mode = True, patch["forefoot_band_uv"], "flat_fore_only"
                    else:
                        ok, cur_uv, vis_mode = False, None, "occluded"
                if not ok:
                    continue

                valid_in_hold += 1
                measurable_stance += 1
                if s_ob["deck_ref_v"] is not None:
                    bv = patch["heel_bottom_v"] if ap == "heel" else (patch["forefoot_bottom_v"] if ap == "forefoot" else patch["flat_bottom_v"])
                    if bv is not None:
                        ve = abs(float(s_ob["deck_ref_v"] - bv))
                        vert_errs_abs_px.append(ve)
                        all_vert_errs.append(ve)

                if prev_item is None:
                    per_step_trace.append({"frame": fr_i, "cum_uv": [0.0, 0.0], "_patch": patch, "_h_ok": h_ok, "_f_ok": f_ok})
                    prev_item = (ap, vis_mode, patch, h_ok, f_ok)
                    continue

                prev_ap, prev_vm, prev_patch, prev_h_ok, prev_f_ok = prev_item
                delta = None
                if prev_ap == "heel" and ap in ("heel", "flat") and prev_h_ok and h_ok:
                    delta = (patch["heel_contact_uv"][0] - prev_patch["heel_contact_uv"][0], patch["heel_contact_uv"][1] - prev_patch["heel_contact_uv"][1])
                elif prev_ap == "flat" and ap == "flat":
                    if prev_vm == "flat_both" and vis_mode == "flat_both":
                        delta = (patch["flat_contact_uv"][0] - prev_patch["flat_contact_uv"][0], patch["flat_contact_uv"][1] - prev_patch["flat_contact_uv"][1])
                    elif prev_h_ok and h_ok and prev_patch["heel_band_uv"] and patch["heel_band_uv"]:
                        delta = (patch["heel_band_uv"][0] - prev_patch["heel_band_uv"][0], patch["heel_band_uv"][1] - prev_patch["heel_band_uv"][1])
                    elif prev_f_ok and f_ok and prev_patch["forefoot_band_uv"] and patch["forefoot_band_uv"]:
                        delta = (patch["forefoot_band_uv"][0] - prev_patch["forefoot_band_uv"][0], patch["forefoot_band_uv"][1] - prev_patch["forefoot_band_uv"][1])
                    else:
                        for past in reversed(per_step_trace):
                            pp = past["_patch"]
                            if vis_mode == "flat_fore_only" and past["_f_ok"] and pp["forefoot_band_uv"]:
                                cum_dx = past["cum_uv"][0] + (patch["forefoot_band_uv"][0] - pp["forefoot_band_uv"][0])
                                cum_dy = past["cum_uv"][1] + (patch["forefoot_band_uv"][1] - pp["forefoot_band_uv"][1])
                                break
                            if vis_mode == "flat_heel_only" and past["_h_ok"] and pp["heel_band_uv"]:
                                cum_dx = past["cum_uv"][0] + (patch["heel_band_uv"][0] - pp["heel_band_uv"][0])
                                cum_dy = past["cum_uv"][1] + (patch["heel_band_uv"][1] - pp["heel_band_uv"][1])
                                break
                elif prev_ap in ("flat", "forefoot") and ap == "forefoot" and prev_f_ok and f_ok:
                    delta = (patch["forefoot_contact_uv"][0] - prev_patch["forefoot_contact_uv"][0], patch["forefoot_contact_uv"][1] - prev_patch["forefoot_contact_uv"][1])
                elif prev_h_ok and prev_f_ok and h_ok and f_ok and prev_patch["flat_contact_uv"] is not None and patch["flat_contact_uv"] is not None:
                    delta = (patch["flat_contact_uv"][0] - prev_patch["flat_contact_uv"][0], patch["flat_contact_uv"][1] - prev_patch["flat_contact_uv"][1])

                if delta is not None:
                    cum_dx += delta[0]
                    cum_dy += delta[1]

                mag = math.hypot(cum_dx, cum_dy)
                p0_w = unproject_to_z(cam, cur_uv[0] - cum_dx, cur_uv[1] - cum_dy, z_deck)
                p1_w = unproject_to_z(cam, cur_uv[0], cur_uv[1], z_deck)
                mag_m = math.hypot(p1_w[0] - p0_w[0], p1_w[1] - p0_w[1])
                if mag > max_mag_px:
                    max_mag_px = mag
                    max_mag_m = mag_m
                per_step_trace.append({"frame": fr_i, "cum_uv": [cum_dx, cum_dy], "_patch": patch, "_h_ok": h_ok, "_f_ok": f_ok})
                prev_item = (ap, vis_mode, patch, h_ok, f_ok)

            if valid_in_hold >= 2:
                stance_max_drifts_px.append(max_mag_px)
                all_stance_drifts.append(max_mag_px)
                stance_records.append({
                    "holdId": h["holdId"], "frameStart": items[0][1], "frameEnd": items[-1][1],
                    "numFrames": len(items), "measurableFrames": valid_in_hold,
                    "maxCumulativeDriftPx": round(max_mag_px, 4),
                    "maxCumulativeDriftM": round(max_mag_m, 5),
                })

        side_reports[side] = {
            "totalStanceFrames": total_stance,
            "measurableStanceFrames": measurable_stance,
            "holdsCount": len(stance_records),
            "horizontalDrift1344Px": summarize_dist(stance_max_drifts_px),
            "verticalAbsErr1344Px": summarize_dist(vert_errs_abs_px),
            "holds": stance_records,
        }

    ov_h = summarize_dist(all_stance_drifts)
    ov_v = summarize_dist(all_vert_errs)
    pass_h = (ov_h["count"] > 0 and ov_h["median"] <= 1.0 and ov_h["p95"] <= 1.5 and ov_h["max"] <= 2.0)
    pass_v = (ov_v["count"] == 0 or ov_v["max"] <= 2.0)
    return {
        "verdict": "PASS" if (pass_h and pass_v) else "FAIL",
        "overallHorizontal1344Px": ov_h,
        "overallVertical1344Px": ov_v,
        "left": side_reports["L"],
        "right": side_reports["R"],
    }


def analyze_kinematics(motion: dict, surfaces: dict):
    """Comprehensive biomechanical kinematic diagnostic (catches EVERY E2 motion defect!)."""
    lg = surfaces["local_geometry_world"]
    n_w = np.array(lg["n_world_berth_outward"], dtype=np.float64)
    pt_w = np.array(lg["berth_point_world"], dtype=np.float64)
    stop_w = np.array(lg["walk_stop_world"], dtype=np.float64)
    start_w = np.array(lg["walk_start_world"], dtype=np.float64)
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])

    frames = motion["frames"]
    N = len(frames)

    def arr(path_fn):
        return np.array([path_fn(fr) for fr in frames], dtype=np.float64)

    pelvis = arr(lambda fr: fr["skeletonJoints"]["pelvisWorld"])
    crown = arr(lambda fr: fr["skeletonJoints"]["headCrownWorld"])
    sh_L = arr(lambda fr: fr["skeletonJoints"]["shoulderLWorld"])
    sh_R = arr(lambda fr: fr["skeletonJoints"]["shoulderRWorld"])
    el_L = arr(lambda fr: fr["skeletonJoints"]["elbowLWorld"])
    el_R = arr(lambda fr: fr["skeletonJoints"]["elbowRWorld"])
    wr_L = arr(lambda fr: fr["skeletonJoints"]["wristLWorld"])
    wr_R = arr(lambda fr: fr["skeletonJoints"]["wristRWorld"])
    ank_L = arr(lambda fr: fr["skeletonJoints"]["ankleLWorld"])
    ank_R = arr(lambda fr: fr["skeletonJoints"]["ankleRWorld"])
    flat_L = arr(lambda fr: fr["skeletonJoints"]["flatLWorld"])
    flat_R = arr(lambda fr: fr["skeletonJoints"]["flatRWorld"])
    crate_p = arr(lambda fr: fr["cratePose"]["centerWorld"])
    crate_y = np.array([fr["cratePose"]["yawRad"] for fr in frames], dtype=np.float64)
    body_yaw = np.array([fr["controllerTarget"]["bodyYawRad"] for fr in frames], dtype=np.float64)

    # Frame-to-frame speeds (m/s) between f-1 and f (length N, index 0 = 0)
    def speed_seq(pts):
        d = np.linalg.norm(np.diff(pts, axis=0), axis=1) * FPS
        return np.concatenate([[0.0], d])

    spd_pelvis = speed_seq(pelvis)
    spd_ank_L = speed_seq(ank_L)
    spd_ank_R = speed_seq(ank_R)
    spd_wr_L = speed_seq(wr_L)
    spd_wr_R = speed_seq(wr_R)
    spd_crate_v = np.concatenate([[0.0], np.diff(crate_p[:, 2]) * FPS])
    crate_s = (crate_p[:, :2] - pt_w[:2]) @ n_w
    spd_crate_n = np.concatenate([[0.0], np.diff(crate_s) * FPS])

    # Elbow interior extension angles (deg; 180 = fully straight locked!)
    def elbow_angle_deg(sh, el, wr):
        v1 = sh - el
        v2 = wr - el
        c = np.sum(v1 * v2, axis=1) / (np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1) + 1e-12)
        return np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))

    elb_deg_L = elbow_angle_deg(sh_L, el_L, wr_L)
    elb_deg_R = elbow_angle_deg(sh_R, el_R, wr_R)
    elb_max_deg = np.maximum(elb_deg_L, elb_deg_R)
    arm_ext_L = np.linalg.norm(wr_L - sh_L, axis=1) / (0.296 + 0.262)
    arm_ext_R = np.linalg.norm(wr_R - sh_R, axis=1) / (0.296 + 0.262)
    arm_ext_max = np.maximum(arm_ext_L, arm_ext_R)

    # Torso forward pitch (deg; + = leaning forward along body_yaw, - = leaning backward counter-balance)
    sh_mid = 0.5 * (sh_L + sh_R)
    torso_vec = sh_mid - pelvis
    fwd_dir = np.stack([np.cos(body_yaw), np.sin(body_yaw), np.zeros(N)], axis=1)
    torso_fwd = np.sum(torso_vec * fwd_dir, axis=1)
    torso_up = torso_vec[:, 2]
    torso_pitch_deg = np.degrees(np.arctan2(torso_fwd, torso_up))

    # Consecutive near-frozen statue frames in f095..119 (pelvis + wrist + crate all < 0.02 m/s)
    frozen_mask = (spd_pelvis < 0.02) & (spd_wr_L < 0.02) & (spd_wr_R < 0.02) & (np.abs(spd_crate_v) < 0.02)
    frozen_f095_119 = [int(f) for f in range(95, 120) if frozen_mask[f]]

    # Max consecutive locked-straight arm frames (> 162 deg or extension > 0.985)
    locked_arm = (elb_max_deg > 162.0) | (arm_ext_max > 0.985)
    max_locked_run, cur_run = 0, 0
    locked_frames = []
    for f in range(N):
        if locked_arm[f]:
            cur_run += 1
            locked_frames.append(f)
            max_locked_run = max(max_locked_run, cur_run)
        else:
            cur_run = 0

    # 3D kinematic hand-center to crate OBB signed distance (approximate check from skeletonJoints; exact mesh SDF checked in Blender)
    def sd_pts_crate(pts3, cpos, cyaw):
        cy, sy = math.cos(-cyaw), math.sin(-cyaw)
        d = pts3 - cpos[None, :]
        loc = np.stack([d[:, 0] * cy - d[:, 1] * sy, d[:, 0] * sy + d[:, 1] * cy, d[:, 2]], axis=1)
        q = np.abs(loc) - CRATE_HALF_EXTENTS[None, :]
        return np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(np.max(q, axis=1), 0.0)

    hand_sd_L_mm = []
    hand_sd_R_mm = []
    for f in range(N):
        sk = frames[f]["skeletonJoints"]
        ptsL = np.array([sk["palmLWorld"], sk["fingertipLWorld"], sk["thumbTipLWorld"]], dtype=np.float64)
        ptsR = np.array([sk["palmRWorld"], sk["fingertipRWorld"], sk["thumbTipRWorld"]], dtype=np.float64)
        # Subtract palm/finger half-thickness 0.012m for approximate surface distance
        hand_sd_L_mm.append(round(float((sd_pts_crate(ptsL, crate_p[f], crate_y[f]).min() - 0.012) * 1000.0), 3))
        hand_sd_R_mm.append(round(float((sd_pts_crate(ptsR, crate_p[f], crate_y[f]).min() - 0.012) * 1000.0), 3))

    # Pelvis single-frame height drops in f220..239
    pelvis_dz_end = np.diff(pelvis[220:240, 2])  # m per frame
    min_pelvis_dz_end_cm = float(pelvis_dz_end.min() * 100.0)
    worst_pelvis_drop_f = int(221 + np.argmin(pelvis_dz_end))

    # Release continuity around f120
    vz_118_119 = float((crate_p[119, 2] - crate_p[118, 2]) * FPS)
    vz_119_120 = float((crate_p[120, 2] - crate_p[119, 2]) * FPS)
    vz_120_121 = float((crate_p[121, 2] - crate_p[120, 2]) * FPS)
    # Analytical free-flight initial velocity at f120: z(t)=2.25+0.870*dt-4.905*dt^2 -> avg over [0,1/24] is 0.870 - 4.905/24 = 0.6656 m/s
    vn_119_120 = float((crate_s[120] - crate_s[119]) * FPS)
    vn_120_121 = float((crate_s[121] - crate_s[120]) * FPS)

    # Spike summaries per window
    def peak_in(arr_v, f0, f1):
        sub = arr_v[f0 : f1 + 1]
        i = int(np.argmax(sub))
        return {"frame": f0 + i, "value": round(float(sub[i]), 4)}

    # Geometry anchor info for E6 planning
    s_stop_rel_pt = float((stop_w[:2] - pt_w[:2]) @ n_w)
    s_start_rel_pt = float((start_w[:2] - pt_w[:2]) @ n_w)
    berth_f115_L_s = float((flat_L[115, :2] - pt_w[:2]) @ n_w)
    berth_f115_R_s = float((flat_R[115, :2] - pt_w[:2]) @ n_w)

    return {
        "geometryAnchors": {
            "zDeckM": z_deck,
            "walkStartWorld": start_w.tolist(),
            "walkStopWorld": stop_w.tolist(),
            "berthPointWorld": pt_w.tolist(),
            "nWorldBerthOutward": n_w.tolist(),
            "sStopRelBerthM": round(s_stop_rel_pt, 5),
            "sStartRelBerthM": round(s_start_rel_pt, 5),
            "e2BerthFootL_sRelBerthM": round(berth_f115_L_s, 5),
            "e2BerthFootR_sRelBerthM": round(berth_f115_R_s, 5),
            "f120CrateWorld": crate_p[120].tolist(),
            "f120CrateYawRad": float(crate_y[120]),
            "f120Crate_sRelBerthM": round(float(crate_s[120]), 5),
            "f120AnalyticalReleaseVelMps": {"v_n": 1.65, "v_z": 0.87, "speed3d": round(math.hypot(1.65, 0.87), 5)},
        },
        "summaryMetrics": {
            "carryTorsoPitchDegMean_f000_095": round(float(torso_pitch_deg[:96].mean()), 3),
            "carryPelvisSpeedMeanMps_f005_090": round(float(spd_pelvis[5:91].mean()), 3),
            "frozenStatueFrames_f095_119": frozen_f095_119,
            "frozenStatueRunCount": len(frozen_f095_119),
            "cratePreRelease_f115_120_zM": [round(float(crate_p[f, 2]), 4) for f in range(115, 122)],
            "cratePreRelease_f115_120_vzMps": [round(float(spd_crate_v[f]), 4) for f in range(115, 122)],
            "crateReleaseVelocityContinuity": {
                "vz_118_119_mps": round(vz_118_119, 4),
                "vz_119_120_mps": round(vz_119_120, 4),
                "vz_120_121_mps": round(vz_120_121, 4),
                "vz_kink_at_f120_mps": round(0.870 - vz_119_120, 4),
                "vn_119_120_mps": round(vn_119_120, 4),
                "vn_120_121_mps": round(vn_120_121, 4),
                "vn_kink_at_f120_mps": round(1.650 - vn_119_120, 4),
            },
            "lockedStraightArmRunMaxFrames": int(max_locked_run),
            "maxElbowAngleDeg_f110_140": peak_in(elb_max_deg, 110, 140),
            "maxArmExtensionRatio_f110_140": peak_in(arm_ext_max, 110, 140),
            "wristSpeedPeak_f118_135_mps": {
                "L": peak_in(spd_wr_L, 118, 135),
                "R": peak_in(spd_wr_R, 118, 135),
            },
            "turnLaunchSpeedPeak_f138_177_mps": {
                "ankleL": peak_in(spd_ank_L, 138, 177),
                "ankleR": peak_in(spd_ank_R, 138, 177),
                "wristL": peak_in(spd_wr_L, 138, 177),
                "wristR": peak_in(spd_wr_R, 138, 177),
            },
            "finalSettle_f220_239": {
                "wristLPeakMps": peak_in(spd_wr_L, 220, 239),
                "wristRPeakMps": peak_in(spd_wr_R, 220, 239),
                "ankleLPeakMps": peak_in(spd_ank_L, 220, 239),
                "ankleRPeakMps": peak_in(spd_ank_R, 220, 239),
                "maxSingleFramePelvisDropCm": round(-min_pelvis_dz_end_cm, 3),
                "worstPelvisDropFrame": worst_pelvis_drop_f,
                "pelvisZ_f235_239_m": [round(float(pelvis[f, 2]), 4) for f in range(235, 240)],
                "crownHeightAboveDeck_f235_239_m": [round(float(crown[f, 2] - z_deck), 4) for f in range(235, 240)],
            },
            "globalSpeedPeaksMps": {
                "ankleMax": peak_in(np.maximum(spd_ank_L, spd_ank_R), 1, 239),
                "wristMax": peak_in(np.maximum(spd_wr_L, spd_wr_R), 1, 239),
                "pelvisMax": peak_in(spd_pelvis, 1, 239),
            },
        },
        "curves": {
            "frames": list(range(N)),
            "pelvisZ_m": [round(float(x), 4) for x in pelvis[:, 2]],
            "crownHeightAboveDeck_m": [round(float(x - z_deck), 4) for x in crown[:, 2]],
            "torsoPitchDeg": [round(float(x), 3) for x in torso_pitch_deg],
            "elbowMaxDeg": [round(float(x), 3) for x in elb_max_deg],
            "armExtMax": [round(float(x), 4) for x in arm_ext_max],
            "wristMaxSpeedMps": [round(float(x), 4) for x in np.maximum(spd_wr_L, spd_wr_R)],
            "wristLSpeedMps": [round(float(x), 4) for x in spd_wr_L],
            "wristRSpeedMps": [round(float(x), 4) for x in spd_wr_R],
            "ankleMaxSpeedMps": [round(float(x), 4) for x in np.maximum(spd_ank_L, spd_ank_R)],
            "ankleLSpeedMps": [round(float(x), 4) for x in spd_ank_L],
            "ankleRSpeedMps": [round(float(x), 4) for x in spd_ank_R],
            "pelvisSpeedMps": [round(float(x), 4) for x in spd_pelvis],
            "crateZ_m": [round(float(x), 4) for x in crate_p[:, 2]],
            "crateS_m": [round(float(x), 4) for x in crate_s],
            "crateVz_mps": [round(float(x), 4) for x in spd_crate_v],
            "crateVn_mps": [round(float(x), 4) for x in spd_crate_n],
            "approxHandCrateGapL_mm": hand_sd_L_mm,
            "approxHandCrateGapR_mm": hand_sd_R_mm,
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e4e5-dir", type=Path, required=True)
    ap.add_argument("--e4e5-zip", type=Path, required=True)
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    qa_dir = out_dir / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)

    # 1. Read-only baseline snapshot lock of local E4+E5 combined deliverable
    e4e5_freeze_path = args.e4e5_dir / "exchange" / "harbor_e4_e5_v1" / "freeze.json"
    e4e5_freeze = json.loads(e4e5_freeze_path.read_text())
    snapshot = {
        "schema": "starfire_e6_baseline_e4_e5_snapshot_v1",
        "capturedAtUtc": datetime.now(timezone.utc).isoformat(),
        "baselineRole": "Baseline A (Unchanged E4+E5 Combined Composite: E4 V2 Water + E5 Sculpted F1 Worker + Legacy E2 Motion)",
        "baselineDeliveryType": "LOCAL_UNPUSHED_E4_E5_COMBINED",
        "baselineLocalArchive": {
            "filename": args.e4e5_zip.name,
            "bytes": args.e4e5_zip.stat().st_size,
            "sha256": sha256_file(args.e4e5_zip),
        },
        "baselineFreezeJson": {
            "relativePath": "exp_harbor_e4_e5/exchange/harbor_e4_e5_v1/freeze.json",
            "sha256": sha256_file(e4e5_freeze_path),
            "version": e4e5_freeze.get("version"),
            "status": e4e5_freeze.get("status"),
        },
        "upstreamFrozenInputs": e4e5_freeze.get("inputs", {}),
        "recommendedSwitches": {
            "preset": "E4_E5",
            "e4WaterV2": True,
            "e5SculptedF1Worker": True,
            "e5ExclusiveDeckShadow": True,
            "e3F1Ship": True,
            "e3PainterlyCrate": True,
            "staticPlate": "plate_v1/plate.png",
        },
        "sourceFrameMapping": {
            "totalFrames": 240,
            "fps": 24,
            "range": "f000..f239",
            "shipAssetF": "min(f, 92) [docked at f092..239]",
            "crateAssetF_baselineA": "min(f, 136) [held f000..119, free_flight f120..135, landed T7 f136..239]",
            "crateAssetF_candidateB_policy": "ONLY f000..119 re-rendered to match E6 pre-release heave; f120..239 100% LOCKED from E3!",
            "workerAssetF": "f (f000..239)",
            "waterAssetF": "f (f000..239, unchanged E4 V2 water_V2_rgba)",
            "deckShadowAssetF": "f (f000..239, recomputed exclusively from active worker+pre-release crate union alpha)",
        },
        "knownIssuesInBaselineA": [
            "f000..115: Carried crate pinched high on side panels (Z=2.40m) with +6.9 deg forward spine lean; f107..115 9-frame frozen statue pause after fast 1.91 m/s carry.",
            "f116..120: Pre-release crate drops downward (-1.11 -> -0.40 m/s) then kinks instantaneously to +0.870 m/s upward release at f120.",
            "f117..137: 21 consecutive frames of locked-straight IK arms (extension 0.996, elbow 169.7 deg) plus 4.15 m/s violent wrist snap-back at f120->121.",
            "f160..161: Empty-return launch whip spike (R ankle 17.40 m/s, L wrist 19.22 m/s).",
            "f237..239: Final settle wrist teleport (11.85 m/s at f238) and sudden 7.1 cm single-frame pelvis drop at f239.",
        ],
    }
    snap_path = qa_dir / "baseline_e4_e5_snapshot.json"
    snap_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n")

    # 2. Diagnose Baseline A (old E2 motion + E5 rendered worker RG16+ID)
    cam = json.loads((args.e1_dir / "data" / "camera.json").read_text())
    surf_path = args.e2_dir / "exchange" / "e2_v1" / "surfaces.json"
    if not surf_path.exists():
        surf_path = args.e2_dir / "surfaces.json"
    if not surf_path.exists():
        surf_path = args.e1_dir / "data" / "surfaces.json"
    surfaces = json.loads(surf_path.read_text())
    motion_e2 = json.loads((args.e2_dir / "motion_e2.json").read_text())
    e5_ex = args.e5_dir / "exchange" / "worker_e5_v1"
    e5_man = json.loads((e5_ex / "worker_e5_manifest.json").read_text())
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])

    foot_slip_a = detect_planted_foot_slip(motion_e2, cam, z_deck, e5_ex / "worker_rg16_id", e5_man)
    kin_a = analyze_kinematics(motion_e2, surfaces)

    diag_a = {
        "schema": "starfire_e6_motion_diagnosis_v1",
        "subject": "Baseline A (Legacy E2 Motion on E5 Rig)",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "plantedFootSlip": foot_slip_a,
        "kinematics": kin_a,
    }
    diag_path = qa_dir / "diagnosis_baseline_a_e2.json"
    diag_path.write_text(json.dumps(diag_a, indent=2, ensure_ascii=False) + "\n")

    sm = kin_a["summaryMetrics"]
    print("=== E6 STEP 0: BASELINE A (E4+E5 / LEGACY E2 MOTION) DIAGNOSIS ===")
    print("Snapshot locked:", snap_path)
    print("Geometry anchors:", json.dumps(kin_a["geometryAnchors"], indent=2))
    print("Planted Foot Slip (native 1344px):", foot_slip_a["verdict"], foot_slip_a["overallHorizontal1344Px"], "Vert:", foot_slip_a["overallVertical1344Px"])
    print("Carry torso pitch mean (f0..95):", sm["carryTorsoPitchDegMean_f000_095"], "deg | speed:", sm["carryPelvisSpeedMeanMps_f005_090"], "m/s")
    print("Frozen statue frames (f95..119):", sm["frozenStatueFrames_f095_119"], f"({sm['frozenStatueRunCount']}f)")
    print("Crate f115..121 Z (m):", sm["cratePreRelease_f115_120_zM"])
    print("Crate f115..121 Vz (m/s):", sm["cratePreRelease_f115_120_vzMps"])
    print("Crate release continuity:", sm["crateReleaseVelocityContinuity"])
    print("Locked straight arms run:", sm["lockedStraightArmRunMaxFrames"], "f | maxElbow:", sm["maxElbowAngleDeg_f110_140"], "| maxExt:", sm["maxArmExtensionRatio_f110_140"])
    print("Wrist peak f118..135:", sm["wristSpeedPeak_f118_135_mps"])
    print("Turn/launch peak f138..177:", sm["turnLaunchSpeedPeak_f138_177_mps"])
    print("Final settle f220..239:", sm["finalSettle_f220_239"])


if __name__ == "__main__":
    main()
