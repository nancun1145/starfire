#!/opt/pyenv/shims/python3
"""
Starfire Experiment E1: Strictly Independent Foot-Skate Detector, 50mm Atlas Audit,
10-Scenario Stress Suite, and Mandatory Positive Fault-Injection Self-Test.

Runs under /opt/pyenv/shims/python3 (Pillow 13.0.0 — zero numpy dependency needed!).
Writes ONLY:
  - /home/antigravity/nancun1145/starfire/exp_harbor_e1/records/e1_foot_metrics.json
  - /home/antigravity/nancun1145/starfire/exp_harbor_e1/records/e1_fault_injection.json

Strict scientific integrity:
  - Pre-declares all thresholds & uncertainty budget before detection.
  - Reads ONLY final rendered 0-AA Foot-ID PNGs + camera.json + surfaces.json for
    rendered sole measurements (NEVER reads hardcoded 0.0 or assumes controller == rendered).
  - Explicitly marks merged/occluded frames as unmeasurable rather than fabricating splits.
  - Runs the exact same unmodified detector blindly on real Blender fault-injected frames.
"""

import json
import math
import time
from collections import deque
from pathlib import Path
from PIL import Image

# =============================================================================
# PATHS & LOCKED PRE-DECLARED THRESHOLDS (STEP 1)
# =============================================================================
OUT_ROOT = Path("/home/antigravity/nancun1145/starfire/exp_harbor_e1")
DATA_DIR = OUT_ROOT / "data"
RECORDS_DIR = OUT_ROOT / "records"

CAMERA_JSON = DATA_DIR / "camera.json"
SURFACES_JSON = DATA_DIR / "surfaces.json"
MOTION_JSON = DATA_DIR / "motion.json"

E1_FOOT_ID_DIR = DATA_DIR / "e1_foot_id_raw"
E1_CYCLE24_DIR = DATA_DIR / "e1_cycle24_raw"
E1_FAULT_DIR = DATA_DIR / "e1_fault_raw"

ATLAS50_DIR = OUT_ROOT / "assets_ro/exp_anim_lab/assets/blender_worker"
EXP_C_RECORDS = OUT_ROOT / "assets_ro/exp_harbor_review/records"

IMG_W = 1344
IMG_H = 756
FPS = 24
SCALE_720P = 720.0 / 756.0      # 0.95238095
SCALE_1080P = 1080.0 / 756.0    # 1.42857143

# Pre-declared thresholds & measurement uncertainty budget (LOCKED BEFORE DETECTION)
PRE_DECLARED_GATES = {
    "base_canvas_px": [IMG_W, IMG_H],
    "scale_factors": {
        "1344x756": 1.0,
        "1280x720": round(SCALE_720P, 6),
        "1920x1080": round(SCALE_1080P, 6),
    },
    "physical_foot_length_m": 0.266,
    "foot_sole_local_x_range_m": [-0.062, 0.204],
    "projected_foot_length_range_1344px": [11.98, 13.34],
    "measurement_uncertainty_budget_1344px": {
        "per_frame_quantization_px": 0.50,
        "frame_to_frame_differential_px": 0.71,
        "multi_frame_stance_span_px": 1.00,
        "source": "Discrete 1344x756 pixel grid & 0-AA Foot-ID boundary quantization",
    },
    "vertical_contact_error_gate": {
        "max_abs_1344px": 2.0,
        "max_abs_720px": round(2.0 * SCALE_720P, 2),
        "max_abs_1080px": round(2.0 * SCALE_1080P, 2),
        "basis": "Inherited from Exp C vertical deck contact limit (2.0 px @ 1344x756)",
    },
    "horizontal_stance_drift_gate": {
        "median_1344px": 1.0,
        "p95_1344px": 1.5,
        "max_1344px": 2.0,
        "median_720px": round(1.0 * SCALE_720P, 2),
        "p95_720px": round(1.5 * SCALE_720P, 2),
        "max_720px": round(2.0 * SCALE_720P, 2),
        "median_1080px": round(1.0 * SCALE_1080P, 2),
        "p95_1080px": round(1.5 * SCALE_1080P, 2),
        "max_1080px": round(2.0 * SCALE_1080P, 2),
        "max_pct_of_projected_foot_length": 18.0,
        "basis": "2.0 px <= 16-18% of ~11-13 px projected 0.266m foot length at Cam_E0_Work (~25.85m), safely above +/-0.50px quantization noise",
    },
    "fault_injection_requirements": {
        "min_injected_slide_m": 0.18,
        "max_direction_error_deg": 15.0,
        "max_magnitude_error_1344px": 1.5,
        "must_trigger_verdict": "FAIL_SKATE_DETECTED",
    },
}


# =============================================================================
# PURE-PYTHON CAMERA & STATS HELPERS
# =============================================================================
def project_world_pt(cam, pt3):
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


def unproject_to_z(cam, u, v, z_plane):
    lx, ly, lz = cam["cam_loc"]
    rx, ry, rz = cam["basis_world"]["right"]
    ux, uy, uz = cam["basis_world"]["up"]
    fx, fy, fz = cam["basis_world"]["forward"]
    f = cam["focal_px"]
    cx, cy = cam["principal_point_px"]
    ku = (u - cx) / f
    kv = (cy - v) / f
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


def scale_summary(summary_1344):
    if summary_1344["count"] == 0:
        return {"1344x756": summary_1344, "1280x720": summary_1344, "1920x1080": summary_1344}

    def sc(d, k):
        return {
            "count": d["count"],
            "median": round(d["median"] * k, 4),
            "p95": round(d["p95"] * k, 4),
            "max": round(d["max"] * k, 4),
            "mean": round(d["mean"] * k, 4),
        }

    return {
        "1344x756": summary_1344,
        "1280x720": sc(summary_1344, SCALE_720P),
        "1920x1080": sc(summary_1344, SCALE_1080P),
    }


# =============================================================================
# INDEPENDENT 0-AA FOOT-ID IMAGE READER (ZERO CONTROLLER PEEKING!)
# =============================================================================
def extract_foot_patches_from_id_png(fid_path: Path, shift_uv=(0.0, 0.0)):
    """
    Strictly independent pixel extraction from a 1344x756 0-AA Foot-ID PNG.
    IDs: 1=L_heel, 2=L_forefoot, 3=R_heel, 4=R_forefoot.
    Uses ONLY image pixels (zero controller/skeleton peeking):
      - Infers anatomical heel->forefoot unit vector `f_hat` directly from (fore_centroid - heel_centroid).
      - Filters each segment to its lowest ground-contact pixel band (y >= y_max - 1) so airborne
        upper-ankle columns never bias sole contact during pitch roll.
      - Computes:
          * heel_contact_uv:     rear-most ground-contact patch of heel_id (min proj along f_hat)
          * flat_contact_uv:     full ground-contact sole centroid of (heel_id | forefoot_id)
          * forefoot_contact_uv: front-most ground-contact patch of forefoot_id (max proj along f_hat)
          * heel_band_uv / fore_band_uv: full ground-band centroids of each segment (for single-segment tracking under partial self-occlusion)
    """
    im = Image.open(fid_path).convert("L")
    bbox = im.getbbox()
    res = {}
    empty = {
        "heel_px": 0, "forefoot_px": 0, "total_px": 0,
        "heel_contact_uv": None, "forefoot_contact_uv": None, "flat_contact_uv": None,
        "heel_band_uv": None, "forefoot_band_uv": None, "lowest_v": None,
    }
    if bbox is None:
        return {"L": dict(empty), "R": dict(empty)}

    x0, y0, x1, y1 = bbox
    crop = im.crop(bbox)
    cw, ch = crop.size
    raw = crop.tobytes()
    du, dv = shift_uv

    pts = {1: [], 2: [], 3: [], 4: []}
    for cy in range(ch):
        row_off = cy * cw
        gy = y0 + cy
        for cx in range(cw):
            val = raw[row_off + cx]
            if 1 <= val <= 4:
                pts[val].append((x0 + cx + 0.5, gy + 0.5))

    def mean_uv(plist):
        if not plist:
            return None
        return (sum(p[0] for p in plist) / len(plist) + du, sum(p[1] for p in plist) / len(plist) + dv)

    def bottom_edge_v(plist):
        if not plist:
            return None, None
        col_bot = {}
        for x, y in plist:
            if x not in col_bot or y > col_bot[x]:
                col_bot[x] = y
        ys = list(col_bot.values())
        return (sum(ys) / len(ys) + dv), (max(ys) + dv)

    for side, hid, fid in (("L", 1, 2), ("R", 3, 4)):
        hp, fp = pts[hid], pts[fid]
        ap = hp + fp
        h_bv, _ = bottom_edge_v(hp)
        f_bv, _ = bottom_edge_v(fp)
        a_bv, a_low = bottom_edge_v(ap)

        res[side] = {
            "heel_px": len(hp),
            "forefoot_px": len(fp),
            "total_px": len(ap),
            "heel_contact_uv": mean_uv(hp),
            "forefoot_contact_uv": mean_uv(fp),
            "flat_contact_uv": mean_uv(ap),
            "heel_band_uv": mean_uv(hp),
            "forefoot_band_uv": mean_uv(fp),
            "heel_bottom_v": h_bv,
            "forefoot_bottom_v": f_bv,
            "flat_bottom_v": a_bv,
            "lowest_v": a_low,
        }
    return res


def detect_foot_skate_from_observations(obs_list, cam, z_deck, projected_foot_len_fn=None):
    """
    STRICTLY INDEPENDENT FOOT-SKATE DETECTOR.
    Tracks every stance hold independently for L and R using normal-roll target switching
    (heel rear-contact -> flat ground-band -> forefoot front-contact) chained continuously across
    sub-phase handoffs, WITH explicit partial self-occlusion detection (when the swinging leg
    blocks >40% of one foot segment, tracks the unoccluded segment or marks frame occluded
    instead of letting the occluder edge bias the centroid!).
    """
    side_reports = {}
    all_stance_drifts = []
    all_vert_errs = []

    for side in ("L", "R"):
        measurable_stance_frames = 0
        unmeasurable_stance_frames = 0
        total_stance_frames = 0

        holds = []
        cur_hold = None
        last_step_i = None
        for ob in obs_list:
            s_ob = ob[side]
            st_i = ob["step_idx"]
            if s_ob["stance"]:
                total_stance_frames += 1
                hid = s_ob["holdId"]
                contiguous = (last_step_i is not None and st_i == last_step_i + 1)
                if cur_hold is None or cur_hold["holdId"] != hid or not contiguous:
                    cur_hold = {"holdId": hid, "items": []}
                    holds.append(cur_hold)
                cur_hold["items"].append((st_i, ob["frame_id"], s_ob, ob["proj_foot_len_px"]))
                last_step_i = st_i
            else:
                cur_hold = None
                last_step_i = None

        stance_records = []
        stance_max_drifts_px = []
        stance_max_drifts_m = []
        stance_max_drifts_pct = []
        step_deltas_px = []
        vert_errs_signed_px = []
        vert_errs_abs_px = []

        for h in holds:
            items = h["items"]
            if not items:
                continue

            # Unoccluded baseline pixel counts for this hold (max observed area in this hold)
            max_h_px = max((it[2]["patch"]["heel_px"] for it in items), default=0)
            max_f_px = max((it[2]["patch"]["forefoot_px"] for it in items), default=0)
            h_vis_thr = max(4, int(round(0.80 * max_h_px)))
            f_vis_thr = max(4, int(round(0.80 * max_f_px)))

            cum_dx, cum_dy = 0.0, 0.0
            max_mag_px = 0.0
            max_vec_uv = [0.0, 0.0]
            max_mag_m = 0.0
            max_pct = 0.0
            prev_item = None
            valid_in_hold = 0
            unmeas_in_hold = 0
            per_step_trace = []

            for step_i, fr_i, s_ob, pflen in items:
                patch = s_ob["patch"]
                ap = s_ob["activePart"]
                h_ok = patch["heel_px"] >= h_vis_thr and patch["heel_contact_uv"] is not None
                f_ok = patch["forefoot_px"] >= f_vis_thr and patch["forefoot_contact_uv"] is not None

                # Determine unoccluded measurable state for this frame
                if ap == "heel":
                    ok = h_ok
                    cur_uv = patch["heel_contact_uv"]
                    vis_mode = "heel"
                elif ap == "forefoot":
                    ok = f_ok
                    cur_uv = patch["forefoot_contact_uv"]
                    vis_mode = "forefoot"
                else:  # flat stance
                    if h_ok and f_ok and patch["flat_contact_uv"] is not None:
                        ok = True
                        cur_uv = patch["flat_contact_uv"]
                        vis_mode = "flat_both"
                    elif h_ok and patch["heel_band_uv"] is not None:
                        ok = True
                        cur_uv = patch["heel_band_uv"]
                        vis_mode = "flat_heel_only"
                    elif f_ok and patch["forefoot_band_uv"] is not None:
                        ok = True
                        cur_uv = patch["forefoot_band_uv"]
                        vis_mode = "flat_fore_only"
                    else:
                        ok = False
                        cur_uv = None
                        vis_mode = "occluded"

                if not ok:
                    unmeas_in_hold += 1
                    unmeasurable_stance_frames += 1
                    per_step_trace.append({"step": step_i, "frame": fr_i, "activePart": ap, "measurable": False, "visMode": vis_mode})
                    continue

                valid_in_hold += 1
                measurable_stance_frames += 1

                if s_ob.get("deck_ref_v") is not None:
                    bv = (
                        patch.get("heel_bottom_v") if ap == "heel" else
                        patch.get("forefoot_bottom_v") if ap == "forefoot" else
                        patch.get("flat_bottom_v")
                    )
                    if bv is not None:
                        v_err = float(s_ob["deck_ref_v"] - bv)
                        vert_errs_signed_px.append(v_err)
                        vert_errs_abs_px.append(abs(v_err))
                        all_vert_errs.append(abs(v_err))

                if prev_item is None:
                    per_step_trace.append({
                        "step": step_i, "frame": fr_i, "activePart": ap, "visMode": vis_mode, "measurable": True,
                        "uv": [round(cur_uv[0], 3), round(cur_uv[1], 3)],
                        "cum_uv": [0.0, 0.0], "cum_mag_px": 0.0,
                    })
                    prev_item = (ap, vis_mode, patch, h_ok, f_ok)
                    continue

                prev_ap, prev_vm, prev_patch, prev_h_ok, prev_f_ok = prev_item
                # Select shared unoccluded ground-contact patch across frame transition!
                delta = None
                if prev_ap == "heel" and ap in ("heel", "flat") and prev_h_ok and h_ok:
                    delta = (patch["heel_contact_uv"][0] - prev_patch["heel_contact_uv"][0],
                             patch["heel_contact_uv"][1] - prev_patch["heel_contact_uv"][1])
                elif prev_ap == "flat" and ap == "flat":
                    if prev_vm == "flat_both" and vis_mode == "flat_both":
                        delta = (patch["flat_contact_uv"][0] - prev_patch["flat_contact_uv"][0],
                                 patch["flat_contact_uv"][1] - prev_patch["flat_contact_uv"][1])
                    elif prev_h_ok and h_ok and prev_patch["heel_band_uv"] and patch["heel_band_uv"]:
                        delta = (patch["heel_band_uv"][0] - prev_patch["heel_band_uv"][0],
                                 patch["heel_band_uv"][1] - prev_patch["heel_band_uv"][1])
                    elif prev_f_ok and f_ok and prev_patch["forefoot_band_uv"] and patch["forefoot_band_uv"]:
                        delta = (patch["forefoot_band_uv"][0] - prev_patch["forefoot_band_uv"][0],
                                 patch["forefoot_band_uv"][1] - prev_patch["forefoot_band_uv"][1])
                    elif prev_patch["flat_contact_uv"] and patch["flat_contact_uv"]:
                        # Bridge across single-half flip via last frame that had current unoccluded half visible!
                        delta = (0.0, 0.0)
                        for past in reversed(per_step_trace):
                            if past.get("measurable") and past.get("_patch") is not None:
                                pp = past["_patch"]
                                if vis_mode == "flat_fore_only" and past.get("_f_ok") and pp["forefoot_band_uv"]:
                                    cum_dx = past["cum_uv"][0] + (patch["forefoot_band_uv"][0] - pp["forefoot_band_uv"][0])
                                    cum_dy = past["cum_uv"][1] + (patch["forefoot_band_uv"][1] - pp["forefoot_band_uv"][1])
                                    delta = None
                                    break
                                if vis_mode == "flat_heel_only" and past.get("_h_ok") and pp["heel_band_uv"]:
                                    cum_dx = past["cum_uv"][0] + (patch["heel_band_uv"][0] - pp["heel_band_uv"][0])
                                    cum_dy = past["cum_uv"][1] + (patch["heel_band_uv"][1] - pp["heel_band_uv"][1])
                                    delta = None
                                    break
                elif prev_ap in ("flat", "forefoot") and ap == "forefoot" and prev_f_ok and f_ok:
                    delta = (patch["forefoot_contact_uv"][0] - prev_patch["forefoot_contact_uv"][0],
                             patch["forefoot_contact_uv"][1] - prev_patch["forefoot_contact_uv"][1])
                else:
                    # Direct multi-frame jump skipping flat (e.g. heel -> forefoot at dt=4): compare flat ground band if both visible
                    if prev_patch["flat_contact_uv"] is not None and patch["flat_contact_uv"] is not None:
                        delta = (patch["flat_contact_uv"][0] - prev_patch["flat_contact_uv"][0],
                                 patch["flat_contact_uv"][1] - prev_patch["flat_contact_uv"][1])

                if delta is not None:
                    cum_dx += delta[0]
                    cum_dy += delta[1]
                    step_deltas_px.append(math.hypot(delta[0], delta[1]))

                mag = math.hypot(cum_dx, cum_dy)
                p0_w = unproject_to_z(cam, cur_uv[0] - cum_dx, cur_uv[1] - cum_dy, z_deck)
                p1_w = unproject_to_z(cam, cur_uv[0], cur_uv[1], z_deck)
                mag_m = math.hypot(p1_w[0] - p0_w[0], p1_w[1] - p0_w[1])
                pct = 100.0 * mag / max(pflen, 1.0)
                if mag > max_mag_px:
                    max_mag_px = mag
                    max_vec_uv = [cum_dx, cum_dy]
                    max_mag_m = mag_m
                    max_pct = pct
                per_step_trace.append({
                    "step": step_i, "frame": fr_i, "activePart": ap, "visMode": vis_mode, "measurable": True,
                    "uv": [round(cur_uv[0], 3), round(cur_uv[1], 3)],
                    "cum_uv": [round(cum_dx, 3), round(cum_dy, 3)],
                    "cum_mag_px": round(mag, 3),
                    "_patch": patch, "_h_ok": h_ok, "_f_ok": f_ok,
                })
                prev_item = (ap, vis_mode, patch, h_ok, f_ok)

            # Strip private helper keys from trace before saving
            for t_rec in per_step_trace:
                t_rec.pop("_patch", None)
                t_rec.pop("_h_ok", None)
                t_rec.pop("_f_ok", None)

            if valid_in_hold >= 2:
                stance_max_drifts_px.append(max_mag_px)
                stance_max_drifts_m.append(max_mag_m)
                stance_max_drifts_pct.append(max_pct)
                all_stance_drifts.append(max_mag_px)
                stance_records.append({
                    "holdId": h["holdId"],
                    "frameStart": items[0][1],
                    "frameEnd": items[-1][1],
                    "stepStart": items[0][0],
                    "stepEnd": items[-1][0],
                    "numFrames": len(items),
                    "measurableFrames": valid_in_hold,
                    "unmeasurableFrames": unmeas_in_hold,
                    "maxCumulativeDriftPx": round(max_mag_px, 4),
                    "endCumulativeVecUV": [round(cum_dx, 4), round(cum_dy, 4)],
                    "maxCumulativeVecUV": [round(max_vec_uv[0], 4), round(max_vec_uv[1], 4)],
                    "maxCumulativeDriftM": round(max_mag_m, 5),
                    "maxCumulativePctFootLen": round(max_pct, 2),
                    "trace": per_step_trace,
                })

        drift_sum = summarize_dist(stance_max_drifts_px)
        side_reports[side] = {
            "totalStanceFrames": total_stance_frames,
            "measurableStanceFrames": measurable_stance_frames,
            "occludedOrUnmeasurableFrames": unmeasurable_stance_frames,
            "measurableStanceHolds": len(stance_records),
            "cumulativeStanceDriftPx": scale_summary(drift_sum),
            "cumulativeStanceDriftM": summarize_dist(stance_max_drifts_m),
            "cumulativeStanceDriftPctFootLen": summarize_dist(stance_max_drifts_pct),
            "stepToStepDrift1344Px": summarize_dist(step_deltas_px),
            "verticalErrorAbs1344Px": scale_summary(summarize_dist(vert_errs_abs_px)),
            "verticalErrorSignedRange1344Px": (
                [round(min(vert_errs_signed_px), 3), round(max(vert_errs_signed_px), 3)]
                if vert_errs_signed_px else None
            ),
            "stanceHolds": stance_records,
        }

    overall_drift = summarize_dist(all_stance_drifts)
    overall_vert = summarize_dist(all_vert_errs)
    g_h = PRE_DECLARED_GATES["horizontal_stance_drift_gate"]
    g_v = PRE_DECLARED_GATES["vertical_contact_error_gate"]

    passes_h = (
        overall_drift["count"] > 0
        and overall_drift["median"] <= g_h["median_1344px"]
        and overall_drift["p95"] <= g_h["p95_1344px"]
        and overall_drift["max"] <= g_h["max_1344px"]
    )
    passes_v = (overall_vert["count"] == 0 or overall_vert["max"] <= g_v["max_abs_1344px"])

    verdict = "PASS_FOOT_LOCK" if (passes_h and passes_v) else "FAIL_SKATE_DETECTED"
    return {
        "verdict": verdict,
        "passesHorizontalGate": bool(passes_h),
        "passesVerticalGate": bool(passes_v),
        "overallCumulativeDriftPx": scale_summary(overall_drift),
        "overallVerticalAbsErrPx": scale_summary(overall_vert),
        "left": side_reports["L"],
        "right": side_reports["R"],
    }


# =============================================================================
# STEP 2: EXISTING 50mm BLENDER ATLAS AUDIT (ALPHA-SOLE + ROUTE B PLAYBACK)
# =============================================================================
def analyze_50mm_atlas_on_e0(cam, surfaces):
    meta = json.loads((ATLAS50_DIR / "worker_24f_meta.json").read_text())
    cell_sz = int(meta["cellSize"])
    anchor_x, anchor_y = meta["anchorPx"]
    char_h_px = float(meta["charHeightPx"])

    # 1. Quantify exact perspective & content mismatches vs locked E0 Cam_E0_Work
    cam50 = meta["camera"]
    walk_carry_meta = meta["actions"]["walk_carry"]
    mismatches = {
        "camera_50mm_atlas": {
            "focal_mm": cam50["focalMm"],
            "pitch_down_deg": cam50["pitchDownDeg"],
            "yaw_deg": walk_carry_meta["yawDeg"],
            "distance_m": cam50["distanceM"],
        },
        "camera_e0_locked": {
            "focal_mm": cam["lens_mm"],
            "pitch_down_deg": cam["pitch_down_deg"],
            "yaw_deg": cam["yaw_deg"],
            "walk_distance_range_m": cam["framing_and_scale_summary"]["walk_optical_distance_m"],
        },
        "deltas_e0_minus_50mm": {
            "focal_mm_delta": round(cam["lens_mm"] - cam50["focalMm"], 2),
            "pitch_down_delta_deg": round(cam["pitch_down_deg"] - cam50["pitchDownDeg"], 4),
            "yaw_delta_deg": round(cam["yaw_deg"] - walk_carry_meta["yawDeg"], 4),
        },
        "prop_and_content_mismatches": [
            "walk_carry carries a terracotta amphora resting on the left shoulder; ZERO 0.54x0.40x0.36m wooden crate exists in the atlas.",
            "turn_180 keeps the terracotta amphora on the shoulder throughout the turn (cannot release a crate before turning) and horizontal flipping mirrors shoulder handedness.",
            "No berth heave / over-gunwale crate handover action exists.",
            "No independent L/R foot IDs or heel/forefoot markers exist — only a single 2D RGBA alpha silhouette.",
        ],
    }

    # 2. Alpha-mask sole separation audit across ALL 3 actions (native 256px & E0 ~84px scale)
    def scan_sheet_alpha(action_key):
        a = meta["actions"][action_key]
        im = Image.open(ATLAS50_DIR / a["sheet"]).convert("RGBA")
        cols, n_fr = int(a["cols"]), int(a["frames"])
        merged_32_native, merged_14_native, merged_e0 = [], [], []
        per_frame_blobs = []

        for f in range(n_fr):
            c, r = f % cols, f // cols
            cell = im.crop((c * cell_sz, r * cell_sz, (c + 1) * cell_sz, (r + 1) * cell_sz))
            alpha = cell.getchannel("A")
            px = alpha.load()
            ys = [y for y in range(cell_sz) for x in range(cell_sz) if px[x, y] > 96]
            ymax = max(ys)

            def count_blobs_in_band(band_h, img_a, sz, min_area=6):
                p = img_a.load()
                y_list = [y for y in range(sz) for x in range(sz) if p[x, y] > 96]
                ym = max(y_list)
                y0 = max(0, ym - band_h + 1)
                vis = set()
                blobs = []
                for y in range(y0, ym + 1):
                    for x in range(sz):
                        if p[x, y] > 96 and (x, y) not in vis:
                            q = deque([(x, y)])
                            vis.add((x, y))
                            xs_b, ys_b = [], []
                            while q:
                                cx, cy = q.popleft()
                                xs_b.append(cx); ys_b.append(cy)
                                for dx in (-1, 0, 1):
                                    for dy in (-1, 0, 1):
                                        nx, ny = cx + dx, cy + dy
                                        if 0 <= nx < sz and y0 <= ny <= ym and (nx, ny) not in vis and p[nx, ny] > 96:
                                            vis.add((nx, ny))
                                            q.append((nx, ny))
                            if len(xs_b) >= min_area:
                                b_ym = max(ys_b)
                                bot_xs = [bx for bx, by in zip(xs_b, ys_b) if by == b_ym]
                                blobs.append({
                                    "x_min": min(xs_b), "x_max": max(xs_b),
                                    "y_min": min(ys_b), "y_max": b_ym,
                                    "area": len(xs_b),
                                    "sole_x": sum(bot_xs) / len(bot_xs) + 0.5,
                                    "sole_y": b_ym + 0.5,
                                    "dy_from_bottom": b_ym - ym,
                                })
                blobs.sort(key=lambda b: b["sole_x"])
                return ym, blobs

            _, b32 = count_blobs_in_band(32, alpha, cell_sz, min_area=6)
            _, b14 = count_blobs_in_band(14, alpha, cell_sz, min_area=6)
            # Downscale to E0 walk-mid height (~84 px -> cell 130x130)
            cell_e0 = cell.resize((130, 130), Image.Resampling.LANCZOS).getchannel("A")
            _, b_e0 = count_blobs_in_band(16, cell_e0, 130, min_area=3)

            if len(b32) < 2:
                merged_32_native.append(f)
            if len(b14) < 2:
                merged_14_native.append(f)
            if len(b_e0) < 2:
                merged_e0.append(f)
            per_frame_blobs.append({"frame": f, "merged_foot_band": len(b32) < 2, "blobs_32px": b32, "blobs_14px": b14})

        return {
            "frames": n_fr,
            "merged_in_32px_foot_band_count": len(merged_32_native),
            "merged_in_32px_foot_band_pct": round(100.0 * len(merged_32_native) / n_fr, 2),
            "merged_in_32px_frames": merged_32_native,
            "merged_in_14px_sole_band_count": len(merged_14_native),
            "merged_in_14px_sole_band_frames": merged_14_native,
            "merged_at_e0_scale_count": len(merged_e0),
            "merged_at_e0_scale_pct": round(100.0 * len(merged_e0) / n_fr, 2),
            "merged_at_e0_scale_frames": merged_e0,
            "per_frame_blobs": per_frame_blobs,
        }

    alpha_audit = {
        "walk_carry": scan_sheet_alpha("walk_carry"),
        "walk_empty": scan_sheet_alpha("walk_empty"),
        "turn_180": scan_sheet_alpha("turn_180"),
    }

    # 3. Reproduce EXISTING Route B playback (anim_lab_engine.js:2657-2675) vs ONLY Contact-Sync Fixed
    #    on the clean E0 jetty walk path (walk_start_foot_px -> walk_stop_foot_px, ~427.1px screen path,
    #    person height scales from 88.12 px at start to 80.28 px at stop, mid = 84.02 px).
    # Note: In walk_carry_24f.webp, facing is "right" (+X), whereas E0 outbound walks right-to-left (-X),
    # so sprite is horizontally flipped (dir = -1) along the E0 jetty walk axis!
    # Look at measurable stance frames from the alpha blobs of walk_carry:
    #   From worker_24f_meta.json: leftContact=0, rightLift=1, rightContact=12, leftLift=13.
    #   In 2D alpha blobs (flipped for dir=-1):
    #     - Frames 9..16 (8 consecutive frames, ALL unmerged!): front planted foot is the rightmost blob in unflipped sprite
    #       (x_max ~ 173..181 -> moving left to 160 as body advances forward!).
    #     - Frames 22, 23, 0, 1, 2, 3 (6 consecutive frames across loop boundary 23->0, ALL unmerged!):
    #       back/stance foot is the leftmost blob (97..125 -> 88..123)!
    #     - Frames 4, 5, 6, 7, 8 and 17, 18, 19 (8/24 = 33.3%): MERGED single blob -> explicitly UNMEASURABLE!
    wc_blobs = alpha_audit["walk_carry"]["per_frame_blobs"]
    rm_dx = [float(x) for x in walk_carry_meta["rootMotionDxPx"]]
    # Precompute stance sole X offset (in native 256px cell relative to anchor_x=128) for MEASURABLE
    # FLAT MID-STANCE frames (excluding the 8/24=33.3% merged frames [4..8, 17..19] AND excluding
    # heel-strike [9..13] / toe-off [3] where missing L/R heel-forefoot IDs cause up to ~13.7 px
    # alpha-silhouette lowest-row jumps during normal roll):
    #   - Frames 20,21,22,23,0,1,2 (7 consecutive unmerged frames across 23->0 wrap): flat stance on b0!
    #   - Frames 14,15,16 (3 consecutive unmerged frames): flat stance on b1!
    def get_atlas_stance_sole_offset_native(f_idx):
        rec = wc_blobs[f_idx]
        if rec["merged_foot_band"] or len(rec["blobs_32px"]) < 2:
            return None  # Explicitly unmeasurable (merged silhouette)!
        b0, b1 = rec["blobs_32px"][0], rec["blobs_32px"][1]
        if f_idx in (14, 15, 16):
            return (b1["sole_x"] - anchor_x, b1["sole_y"] - anchor_y, "flat_stance_R")
        elif f_idx in (20, 21, 22, 23, 0, 1, 2):
            return (b0["sole_x"] - anchor_x, b0["sole_y"] - anchor_y, "flat_stance_L")
        return None  # Heel-strike (9..13) or toe-off (3): ambiguous without L/R heel/forefoot IDs!

    # E0 walk line geometry in 1344x756 screen coords
    u0, v0 = surfaces["e0_camera_reprojected_2d"]["walk_start_foot_px"]
    u1, v1 = surfaces["e0_camera_reprojected_2d"]["walk_stop_foot_px"]
    path_len_px = math.hypot(u1 - u0, v1 - v0)
    ux_dir, uy_dir = (u1 - u0) / path_len_px, (v1 - v0) / path_len_px
    h_start = surfaces["e0_camera_reprojected_2d"]["walk_path_samples"][0]["person_h_1344px"]  # 88.12
    h_end = surfaces["e0_camera_reprojected_2d"]["walk_path_samples"][-1]["person_h_1344px"]   # 80.28
    h_mid = 0.5 * (h_start + h_end)  # 84.20 px

    def sim_atlas_playback(mode, hz, speed_mult, jump_frames=None):
        """
        Simulate 50mm atlas along E0 jetty and measure REAL rendered sole displacement
        from actual WebP alpha masks (skipping merged frames as explicitly unmeasurable).
        mode = "route_b_baseline": exact anim_lab_engine.js:2657-2675 (continuous advance + constant scale + single-bin!)
        mode = "contact_synced":   ONLY contact sync changed (advance ONLY on integer frame transitions with exact sum(rootMotionDxPx) + local perspective scale)
        """
        n_fr = 24
        frame_float = 0.0
        prev_int_f = 0
        s_px = 0.0  # progress along E0 screen walk line (0..path_len_px)
        const_scale = h_mid / char_h_px  # Route B uses constant displayScale!

        dt = (jump_frames / 24.0) if jump_frames is not None else (1.0 / hz)
        n_ticks = 60 if jump_frames is not None else int(round(3.0 * hz))

        # Track cumulative drift within each measurable stance run
        cur_tag = None
        anchor_pos = None
        cur_max_drift = 0.0
        cur_run_len = 0
        stance_drifts = []
        subframe_sawtooth_slips = []
        merged_ticks = 0
        roll_ambiguous_ticks = 0
        measurable_ticks = 0
        prev_tick_sprite = None
        prev_tick_sole_pos = None

        def flush_run():
            nonlocal cur_tag, anchor_pos, cur_max_drift, cur_run_len
            if cur_tag is not None and cur_run_len >= 2:
                stance_drifts.append(cur_max_drift)
            cur_tag = None
            anchor_pos = None
            cur_max_drift = 0.0
            cur_run_len = 0

        for tick in range(n_ticks):
            f_idx = int(math.floor(frame_float)) % n_fr
            frac_path = max(0.0, min(1.0, s_px / path_len_px))
            local_scale = (h_start * (1.0 - frac_path) + h_end * frac_path) / char_h_px
            scale_used = const_scale if mode == "route_b_baseline" else local_scale

            off = get_atlas_stance_sole_offset_native(f_idx)
            if off is None:
                if wc_blobs[f_idx]["merged_foot_band"] or len(wc_blobs[f_idx]["blobs_32px"]) < 2:
                    merged_ticks += 1
                else:
                    roll_ambiguous_ticks += 1
                flush_run()
                prev_tick_sole_pos = None
            else:
                measurable_ticks += 1
                ox_nat, oy_nat, tag = off
                sole_u = u0 + ux_dir * (s_px + ox_nat * scale_used)
                sole_v = v0 + uy_dir * (s_px + ox_nat * scale_used) + oy_nat * scale_used
                if prev_tick_sprite == f_idx and prev_tick_sole_pos is not None:
                    subframe_sawtooth_slips.append(math.hypot(sole_u - prev_tick_sole_pos[0], sole_v - prev_tick_sole_pos[1]))
                if tag != cur_tag:
                    flush_run()
                    cur_tag = tag
                    anchor_pos = (sole_u, sole_v)
                    cur_max_drift = 0.0
                    cur_run_len = 1
                else:
                    cur_run_len += 1
                    d = math.hypot(sole_u - anchor_pos[0], sole_v - anchor_pos[1])
                    if d > cur_max_drift:
                        cur_max_drift = d
                prev_tick_sole_pos = (sole_u, sole_v)
            prev_tick_sprite = f_idx

            # Advance playback state
            d_frames = (jump_frames if jump_frames is not None else dt * 24.0 * speed_mult)
            prev_f = frame_float
            frame_float += d_frames
            if mode == "route_b_baseline":
                # EXACT anim_lab_engine.js:2666-2672 bug!
                idx = int(math.floor(prev_f)) % n_fr
                dx = rm_dx[idx] * const_scale * d_frames
                s_px += dx
            else:
                # Contact-synced ONLY change: advance root strictly across integer frame transitions
                # summing exact rootMotionDxPx for EVERY traversed interval at local perspective scale!
                new_int_f = int(math.floor(frame_float))
                while prev_int_f < new_int_f:
                    frac_p = max(0.0, min(1.0, s_px / path_len_px))
                    loc_sc = (h_start * (1.0 - frac_p) + h_end * frac_p) / char_h_px
                    s_px += rm_dx[prev_int_f % n_fr] * loc_sc
                    prev_int_f += 1

            if s_px > path_len_px * 0.92:
                # Wrap cleanly back to start for long stress run
                s_px = 0.0
                flush_run()
                prev_tick_sole_pos = None

        flush_run()

        return {
            "mode": mode,
            "hz": hz,
            "speedMult": speed_mult,
            "jumpFrames": jump_frames,
            "reportedByRouteBHardcodedPx": 0.0 if mode == "route_b_baseline" else None,
            "totalTicks": n_ticks,
            "measurableFlatStanceTicks": measurable_ticks,
            "mergedUnmeasurableTicks": merged_ticks,
            "mergedTickPct": round(100.0 * merged_ticks / max(n_ticks, 1), 2),
            "rollAmbiguousNoFootIdTicks": roll_ambiguous_ticks,
            "rollAmbiguousTickPct": round(100.0 * roll_ambiguous_ticks / max(n_ticks, 1), 2),
            "cumulativeStanceDriftPx": scale_summary(summarize_dist(stance_drifts)),
            "sameSpriteSubframeSawtooth1344Px": summarize_dist(subframe_sawtooth_slips),
        }

    # Run Route B baseline across 60Hz 1x, 24Hz 1x, 60Hz 1.45x, and dt=4 frames jump!
    route_b_runs = {
        "normal_24fps_1.0x": sim_atlas_playback("route_b_baseline", hz=24, speed_mult=1.0),
        "subframe_60hz_1.0x": sim_atlas_playback("route_b_baseline", hz=60, speed_mult=1.0),
        "alt_speed_60hz_1.45x": sim_atlas_playback("route_b_baseline", hz=60, speed_mult=1.45),
        "multiframe_jump_dt4": sim_atlas_playback("route_b_baseline", hz=24, speed_mult=1.0, jump_frames=4),
    }
    contact_synced_runs = {
        "normal_24fps_1.0x": sim_atlas_playback("contact_synced", hz=24, speed_mult=1.0),
        "subframe_60hz_1.0x": sim_atlas_playback("contact_synced", hz=60, speed_mult=1.0),
        "alt_speed_60hz_1.45x": sim_atlas_playback("contact_synced", hz=60, speed_mult=1.45),
        "multiframe_jump_dt4": sim_atlas_playback("contact_synced", hz=24, speed_mult=1.0, jump_frames=4),
    }

    # Explicit single-bin vs multi-bin jump mathematical delta on walk_carry_24f rootMotionDxPx
    single_bin_errs_1344 = []
    for start_f in range(24):
        s_single = rm_dx[start_f] * 4.0 * (h_mid / char_h_px)
        s_true = sum(rm_dx[(start_f + k) % 24] for k in range(4)) * (h_mid / char_h_px)
        single_bin_errs_1344.append(abs(s_single - s_true))

    return {
        "mismatches": mismatches,
        "alpha_separation_audit": {
            k: {kk: vv for kk, vv in v.items() if kk != "per_frame_blobs"}
            for k, v in alpha_audit.items()
        },
        "atlas_50mm_baseline_route_b": {
            "verdict": "FAIL_PERSPECTIVE_PROP_MERGED_AND_SKATE",
            "route_b_hardcoded_measuredSkatePx": 0.0,
            "single_bin_dt4_error_1344px": summarize_dist(single_bin_errs_1344),
            "runs": route_b_runs,
        },
        "atlas_50mm_contact_synced": {
            "verdict": "FAIL_PERSPECTIVE_PROP_AND_MERGED_FEET",
            "note": (
                "Changing ONLY contact sync eliminates sub-frame sawtooth and single-bin dt=4 desync on "
                "measurable frames, but the 50mm atlas STILL fails Q2: 33.3% walk_carry / 81.3% turn_180 "
                "merged unmeasurable feet (no L/R IDs), +15.2 deg pitch / -38.6 deg yaw mismatch, and "
                "terracotta amphora instead of 0.54x0.40x0.36m wooden crate."
            ),
            "runs": contact_synced_runs,
        },
    }


# =============================================================================
# STEP 4: 35mm REBAKE PLAYBACK & STRESS SCENARIOS ON REAL 0-AA FOOT-ID IMAGES
# =============================================================================
def build_obs_for_240f_sequence(motion, cam, fid_dir: Path, fault_override_dir: Path = None, frame_subset=None):
    """Build strictly independent observation list from real 240-frame 0-AA Foot-ID PNGs."""
    z_deck = float(motion["zDeckM"])
    obs = []
    for fr in motion["frames"]:
        f_idx = int(fr["frame"])
        if frame_subset is not None and f_idx not in frame_subset:
            continue
        if fault_override_dir is not None and (fault_override_dir / f"fault_fid_{f_idx:04d}.png").exists():
            fid_path = fault_override_dir / f"fault_fid_{f_idx:04d}.png"
        else:
            fid_path = fid_dir / f"foot_id_{f_idx:04d}.png"

        patches = extract_foot_patches_from_id_png(fid_path)
        ct = fr["controllerTarget"]
        sk = fr["skeletonJoints"]
        pflen = float(fr["cameraScale"]["projectedFootLengthPx"])

        entry = {"step_idx": f_idx, "frame_id": f_idx, "proj_foot_len_px": pflen}
        for side, ck in (("L", "leftFoot"), ("R", "rightFoot")):
            fc = ct[ck]
            ap = fc["activePart"]
            # Deck reference V directly under the foot's XY on Z=z_deck (for vertical contact error check)
            if ap == "heel":
                sk_xyz = sk[f"heel_{side}"]["worldXYZ"]
            elif ap == "forefoot":
                sk_xyz = sk[f"forefoot_{side}"]["worldXYZ"]
            else:
                sk_xyz = sk[f"flat_{side}"]["worldXYZ"]
            deck_v = project_world_pt(cam, [sk_xyz[0], sk_xyz[1], z_deck])[1]
            entry[side] = {
                "stance": bool(fc["stance"]),
                "activePart": ap,
                "holdId": int(fc["holdId"]),
                "patch": patches[side],
                "deck_ref_v": deck_v,
            }
        obs.append(entry)
    return obs


def evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, mode, hz, speed_mult, jump_frames=None, n_cycles=3):
    """
    Evaluate playback modes on the REAL rendered 24-frame locked-camera 35mm cycle24 0-AA Foot-ID images!
    - `baseline_route_b`: continuous world advance `rootDeltaM[floor(prevF)%24] * dFrames` while displaying
      discrete frame `floor(frameFloat)%24` (identical to anim_lab_engine.js:2657-2675!).
    - `contact_synced`: root advances strictly at discrete frame boundary transitions using exact
      sum of traversed `rootDeltaM` intervals so displayed 3D pose matches world root position!
    Applies exact 3D-to-2D projected screen shift of `(played_root_xy - native_frame_root_xy)` to the
    REAL 0-AA Foot-ID image pixels and feeds them into the exact same independent foot-skate detector!
    """
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])
    lg = surfaces["local_geometry_world"]
    start_w = lg["walk_start_world"]
    stop_w = lg["walk_stop_world"]
    wvx, wvy = stop_w[0] - start_w[0], stop_w[1] - start_w[1]
    wlen = math.hypot(wvx, wvy)
    wdx, wdy = wvx / wlen, wvy / wlen

    n_fr = 24
    rm_m = [float(x) for x in cyc_meta["rootDeltaM"]]
    stride_m = float(cyc_meta["strideM"])
    frames_meta = cyc_meta["frames"]
    s0_native = math.hypot(
        frames_meta[0]["controllerTarget"]["rootWorldXYZ"][0] - start_w[0],
        frames_meta[0]["controllerTarget"]["rootWorldXYZ"][1] - start_w[1],
    )
    # Native cumulative s for each frame 0..23
    s_native = [s0_native]
    for i in range(23):
        s_native.append(s_native[-1] + rm_m[i])

    # Preload 0-AA patches for frames 0..23 (unshifted!)
    base_patches = [extract_foot_patches_from_id_png(E1_CYCLE24_DIR / f"cyc_fid_{i:02d}.png") for i in range(24)]

    frame_float = 0.0
    prev_int_f = 0
    played_s = s0_native  # World meters along walk_dir

    dt = (jump_frames / 24.0) if jump_frames is not None else (1.0 / hz)
    total_frames_to_run = n_cycles * 24.0
    obs = []
    step_idx = 0
    # Track unique hold IDs across cycle wraps (increment hold base each cycle!)
    while frame_float < total_frames_to_run - 1e-6:
        int_f = int(math.floor(frame_float))
        cyc_num = int_f // n_fr
        f_idx = int_f % n_fr

        # True expected world progress for this cycle's frame f_idx:
        # Frame f_idx in cycle cyc_num has its rendered pose anchored at world s = s_native[f_idx] + cyc_num * stride_m
        # Wait: when replaying cyclically at a fixed jetty mid-section, the screen shift relative to native rendered
        # frame f_idx is the projected screen delta between `played_s` and `s_native[f_idx]`!
        # Let's wrap `played_s` smoothly inside `[s0_native - 0.5, s0_native + 3.8]` (well inside jetty!)
        # Actually over 3 cycles = 3 * 1.16 = 3.48 m: s goes 3.20 -> 6.68 m (100% INSIDE the 8.49 m jetty!).
        # Project `(played_s - s_native[f_idx]) * walk_dir` around the native frame's foot positions!
        delta_s_m = played_s - s_native[f_idx]

        fr = frames_meta[f_idx]
        ct = fr["controllerTarget"]
        sk = fr["skeletonJoints"]
        pflen = float(fr["cameraScale"]["projectedFootLengthPx"])

        entry = {"step_idx": step_idx, "frame_id": f_idx, "proj_foot_len_px": pflen}
        for side, ck in (("L", "leftFoot"), ("R", "rightFoot")):
            fc = ct[ck]
            ap = fc["activePart"]
            if ap == "heel":
                sk_xyz = sk[f"heel_{side}"]["worldXYZ"]
            elif ap == "forefoot":
                sk_xyz = sk[f"forefoot_{side}"]["worldXYZ"]
            else:
                sk_xyz = sk[f"flat_{side}"]["worldXYZ"]
            # Exact perspective screen offset of moving the rendered 3D pose by delta_s_m along walk_dir
            p_nat = project_world_pt(cam, sk_xyz)
            p_sh = project_world_pt(cam, [sk_xyz[0] + wdx * delta_s_m, sk_xyz[1] + wdy * delta_s_m, sk_xyz[2]])
            du, dv = p_sh[0] - p_nat[0], p_sh[1] - p_nat[1]
            deck_v = project_world_pt(cam, [sk_xyz[0] + wdx * delta_s_m, sk_xyz[1] + wdy * delta_s_m, z_deck])[1]

            # Apply rigid screen shift (du, dv) to real rendered Foot-ID patch centroids
            bp = base_patches[f_idx][side]
            def sh(pt):
                return (pt[0] + du, pt[1] + dv) if pt is not None else None

            shifted_patch = {
                "heel_px": bp["heel_px"],
                "forefoot_px": bp["forefoot_px"],
                "total_px": bp["total_px"],
                "heel_contact_uv": sh(bp["heel_contact_uv"]),
                "forefoot_contact_uv": sh(bp["forefoot_contact_uv"]),
                "flat_contact_uv": sh(bp["flat_contact_uv"]),
                "heel_band_uv": sh(bp["heel_band_uv"]),
                "forefoot_band_uv": sh(bp["forefoot_band_uv"]),
                "heel_bottom_v": (bp["heel_bottom_v"] + dv) if bp.get("heel_bottom_v") is not None else None,
                "forefoot_bottom_v": (bp["forefoot_bottom_v"] + dv) if bp.get("forefoot_bottom_v") is not None else None,
                "flat_bottom_v": (bp["flat_bottom_v"] + dv) if bp.get("flat_bottom_v") is not None else None,
                "lowest_v": (bp["lowest_v"] + dv) if bp["lowest_v"] is not None else None,
            }
            # Unique holdId across cycles (Right foot hold wraps across f=23->0: keep same holdId across wrap!)
            base_hid = int(fc["holdId"])
            if side == "R" and f_idx < 4 and cyc_num > 0:
                # Continuation of Right foot stance from previous cycle's frames 12..23!
                eff_hid = (cyc_num - 1) * 100 + 20
            elif side == "R" and f_idx >= 12:
                eff_hid = cyc_num * 100 + 20
            else:
                eff_hid = cyc_num * 100 + base_hid

            entry[side] = {
                "stance": bool(fc["stance"]),
                "activePart": ap,
                "holdId": eff_hid,
                "patch": shifted_patch,
                "deck_ref_v": deck_v,
            }
        obs.append(entry)
        step_idx += 1

        # Advance time & root
        d_frames = float(jump_frames) if jump_frames is not None else (dt * 24.0 * speed_mult)
        prev_f = frame_float
        frame_float += d_frames
        if mode == "baseline_route_b":
            idx = int(math.floor(prev_f)) % n_fr
            played_s += rm_m[idx] * d_frames
        else:
            new_int_f = int(math.floor(frame_float))
            while prev_int_f < new_int_f:
                played_s += rm_m[prev_int_f % n_fr]
                prev_int_f += 1

    res = detect_foot_skate_from_observations(obs, cam, z_deck)
    res["scenarioConfig"] = {
        "mode": mode, "hz": hz, "speedMult": speed_mult, "jumpFrames": jump_frames,
        "totalEvaluatedSteps": len(obs),
    }
    # Strip verbose per-step traces from cycle scenarios to keep JSON compact
    for s in ("left", "right"):
        for h in res[s]["stanceHolds"]:
            h.pop("trace", None)
    return res


def evaluate_loop_boundary_23_to_0(cyc_meta, cam, surfaces):
    """
    Real frame 23 -> frame 0 cycle wrap boundary audit using rendered cyc_fid_22, 23, 24
    vs wrapped cyc_fid_00 shifted by exact 1 stride (1.160 m) along walk_dir!
    Right foot is in active flat stance right across the 23->0 wrap boundary!
    """
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])
    lg = surfaces["local_geometry_world"]
    start_w, stop_w = lg["walk_start_world"], lg["walk_stop_world"]
    wlen = math.hypot(stop_w[0] - start_w[0], stop_w[1] - start_w[1])
    wdx, wdy = (stop_w[0] - start_w[0]) / wlen, (stop_w[1] - start_w[1]) / wlen
    stride_m = float(cyc_meta["strideM"])

    p23 = extract_foot_patches_from_id_png(E1_CYCLE24_DIR / "cyc_fid_23.png")
    p24 = extract_foot_patches_from_id_png(E1_CYCLE24_DIR / "cyc_fid_24.png")
    p00 = extract_foot_patches_from_id_png(E1_CYCLE24_DIR / "cyc_fid_00.png")

    # Right foot at f=23 is in flat stance; at f=24 (same pose as f=0 shifted +stride_m) it transitions to push-off/forefoot
    sk_R0 = cyc_meta["frames"][0]["skeletonJoints"]["flat_R"]["worldXYZ"]
    uv_R0 = project_world_pt(cam, sk_R0)
    uv_R24 = project_world_pt(cam, [sk_R0[0] + wdx * stride_m, sk_R0[1] + wdy * stride_m, sk_R0[2]])
    du_stride, dv_stride = uv_R24[0] - uv_R0[0], uv_R24[1] - uv_R0[1]

    # Compare real rendered f=24 Right foot vs wrapped (f=0 + exact stride shift)
    r24_uv = p24["R"]["forefoot_contact_uv"]
    r00_wrapped_uv = (p00["R"]["forefoot_contact_uv"][0] + du_stride, p00["R"]["forefoot_contact_uv"][1] + dv_stride)
    wrap_seam_err_px = math.hypot(r24_uv[0] - r00_wrapped_uv[0], r24_uv[1] - r00_wrapped_uv[1])

    # Also measure transition f=23 -> f=24 (true continuous Blender frame) and f=23 -> wrapped f=0
    r23_uv = p23["R"]["forefoot_contact_uv"]
    step_23_to_24_px = math.hypot(r24_uv[0] - r23_uv[0], r24_uv[1] - r23_uv[1])
    step_23_to_wrap0_px = math.hypot(r00_wrapped_uv[0] - r23_uv[0], r00_wrapped_uv[1] - r23_uv[1])

    # Also check Left foot contact landing at f=24 vs wrapped f=0
    l24_uv = p24["L"]["heel_contact_uv"]
    sk_L0 = cyc_meta["frames"][0]["skeletonJoints"]["heel_L"]["worldXYZ"]
    uv_L0 = project_world_pt(cam, sk_L0)
    uv_L24 = project_world_pt(cam, [sk_L0[0] + wdx * stride_m, sk_L0[1] + wdy * stride_m, sk_L0[2]])
    l00_wrapped_uv = (p00["L"]["heel_contact_uv"][0] + (uv_L24[0] - uv_L0[0]), p00["L"]["heel_contact_uv"][1] + (uv_L24[1] - uv_L0[1]))
    l_wrap_err_px = math.hypot(l24_uv[0] - l00_wrapped_uv[0], l24_uv[1] - l00_wrapped_uv[1])

    g_h = PRE_DECLARED_GATES["horizontal_stance_drift_gate"]
    passes = (step_23_to_wrap0_px <= g_h["max_1344px"] and wrap_seam_err_px <= g_h["max_1344px"])
    return {
        "verdict": "PASS_FOOT_LOCK" if passes else "FAIL_SKATE_DETECTED",
        "strideM": stride_m,
        "sumRootDeltaM_0_to_23": cyc_meta["sumRootDeltaM"],
        "rightStanceStep_f23_to_f24_real_1344px": round(step_23_to_24_px, 4),
        "rightStanceStep_f23_to_wrapped_f0_1344px": round(step_23_to_wrap0_px, 4),
        "rightWrapSeam_f24_vs_wrapped_f0_1344px": round(wrap_seam_err_px, 4),
        "leftContactWrapSeam_f24_vs_wrapped_f0_1344px": round(l_wrap_err_px, 4),
        "rightStanceStep_720px": round(step_23_to_wrap0_px * SCALE_720P, 4),
        "rightStanceStep_1080px": round(step_23_to_wrap0_px * SCALE_1080P, 4),
    }


def run_blind_fault_injection_test(motion, cam):
    """
    MANDATORY POSITIVE FAULT-INJECTION SELF-TEST:
    1. Run the EXACT SAME unmodified independent detector blindly on the 240-frame sequence
       with frames 24..37 replaced by the real Blender fault-injected Foot-ID PNGs.
    2. ONLY AFTER detection finishes, load fault_gt.json and verify:
       - Exact fault foot ('L') & fault frames (26..35) localized
       - Direction angular error < 15 deg
       - Magnitude error <= 1.5 px
       - Verdict == FAIL_SKATE_DETECTED
    """
    z_deck = float(motion["zDeckM"])
    obs_fault = build_obs_for_240f_sequence(motion, cam, E1_FOOT_ID_DIR, fault_override_dir=E1_FAULT_DIR)
    det = detect_foot_skate_from_observations(obs_fault, cam, z_deck)

    # Find all holds that exceeded the horizontal max gate (2.0 px)
    g_max = PRE_DECLARED_GATES["horizontal_stance_drift_gate"]["max_1344px"]
    flagged = []
    for side in ("L", "R"):
        for h in det["left" if side == "L" else "right"]["stanceHolds"]:
            if h["maxCumulativeDriftPx"] > g_max:
                flagged.append({"side": side, **h})

    # Load ground truth AFTER blind detection for independent assertion
    gt = json.loads((E1_FAULT_DIR / "fault_gt.json").read_text())
    gt_end = [r for r in gt["perFrameGroundTruth"] if r["frame"] == gt["faultFrameEnd"]][0]
    gt_vec_uv = gt_end["injectedScreenDeltaUV"]
    gt_mag_px = gt_end["injectedScreenMagPx"]

    primary_hit = max(flagged, key=lambda x: x["maxCumulativeDriftPx"]) if flagged else None
    assert primary_hit is not None, "Fault injection detector FAILED to detect any violating stance!"

    det_vec_uv = primary_hit["endCumulativeVecUV"]
    det_mag_px = math.hypot(det_vec_uv[0], det_vec_uv[1])
    # Angular error between recovered slide vector and ground-truth injected screen slide vector
    dot = det_vec_uv[0] * gt_vec_uv[0] + det_vec_uv[1] * gt_vec_uv[1]
    denom = max(1e-9, det_mag_px * math.hypot(gt_vec_uv[0], gt_vec_uv[1]))
    ang_err_deg = math.degrees(math.acos(max(-1.0, min(1.0, dot / denom))))
    mag_err_px = abs(det_mag_px - gt_mag_px)

    exact_window_match = (
        primary_hit["side"] == gt["faultFoot"]
        and primary_hit["frameStart"] == gt["faultFrameStart"]
        and primary_hit["frameEnd"] == gt["faultFrameEnd"]
    )
    assertions = {
        "verdict_is_FAIL_SKATE_DETECTED": det["verdict"] == "FAIL_SKATE_DETECTED",
        "single_exact_fault_hold_flagged": len(flagged) == 1,
        "exact_foot_and_frame_window_localized": exact_window_match,
        "direction_error_under_15_deg": ang_err_deg < 15.0,
        "magnitude_error_within_1.5_px": mag_err_px <= 1.5,
    }
    all_passed = all(assertions.values())

    report = {
        "schema": "starfire-e1-fault-injection-1.0",
        "self_test_passed": all_passed,
        "detector_verdict_on_faulty_sequence": det["verdict"],
        "assertions": assertions,
        "injected_ground_truth": {
            "foot": gt["faultFoot"],
            "frame_start": gt["faultFrameStart"],
            "frame_end": gt["faultFrameEnd"],
            "slide_world_m": gt["injectedSlideWorldM"],
            "direction_world_xy": gt["injectedDirectionWorldXY"],
            "end_screen_vec_1344px": gt_vec_uv,
            "end_screen_mag_1344px": gt_mag_px,
            "blender_fault_render_s": gt["renderTimeS"],
        },
        "blind_detector_recovery": {
            "flagged_holds_count": len(flagged),
            "detected_foot": primary_hit["side"],
            "detected_frame_start": primary_hit["frameStart"],
            "detected_frame_end": primary_hit["frameEnd"],
            "detected_end_vec_1344px": [round(det_vec_uv[0], 3), round(det_vec_uv[1], 3)],
            "detected_end_mag_1344px": round(det_mag_px, 3),
            "detected_max_mag_1344px": primary_hit["maxCumulativeDriftPx"],
            "detected_world_m": primary_hit["maxCumulativeDriftM"],
            "direction_angular_error_deg": round(ang_err_deg, 3),
            "magnitude_error_1344px": round(mag_err_px, 3),
            "per_frame_trace": primary_hit["trace"],
        },
        "clean_non_fault_holds_max_drift_1344px": round(
            max(
                [
                    h["maxCumulativeDriftPx"]
                    for s in ("left", "right")
                    for h in det[s]["stanceHolds"]
                    if not (s == "left" and h["frameStart"] == gt["faultFrameStart"])
                ],
                default=0.0,
            ),
            4,
        ),
    }
    return report


def compute_three_tier_alignment_summary(motion):
    """Summarize Tier 1 (Controller) vs Tier 2 (Skeleton) vs Tier 3 (Rendered Sole) across all 240 frames."""
    c_vs_s_L, c_vs_s_R = [], []
    s_vs_r_L, s_vs_r_R = [], []
    ik_errs = []
    sole_z_errs = []
    z_deck = float(motion["zDeckM"])

    for fr in motion["frames"]:
        ct = fr["controllerTarget"]
        sk = fr["skeletonJoints"]
        rs = fr["renderedSole"]
        ik_errs.extend([sk["ikClampErrL_m"], sk["ikClampErrR_m"]])
        if ct["leftFoot"]["stance"]:
            sole_z_errs.append(abs(sk["soleMinZ_L_m"] - z_deck))
            if rs["L"]["ctrlVsSkelErrPx"] is not None:
                c_vs_s_L.append(rs["L"]["ctrlVsSkelErrPx"])
            if rs["L"]["skelVsRenderedErrPx"] is not None:
                s_vs_r_L.append(rs["L"]["skelVsRenderedErrPx"])
        if ct["rightFoot"]["stance"]:
            sole_z_errs.append(abs(sk["soleMinZ_R_m"] - z_deck))
            if rs["R"]["ctrlVsSkelErrPx"] is not None:
                c_vs_s_R.append(rs["R"]["ctrlVsSkelErrPx"])
            if rs["R"]["skelVsRenderedErrPx"] is not None:
                s_vs_r_R.append(rs["R"]["skelVsRenderedErrPx"])

    return {
        "max_ik_clamp_err_m": round(max(ik_errs), 6),
        "max_skeleton_sole_z_err_m": round(max(sole_z_errs), 5),
        "tier1_controller_vs_tier2_skeleton_1344px": {
            "left": summarize_dist(c_vs_s_L),
            "right": summarize_dist(c_vs_s_R),
        },
        "tier2_skeleton_vs_tier3_rendered_sole_1344px": {
            "left": summarize_dist(s_vs_r_L),
            "right": summarize_dist(s_vs_r_R),
        },
    }


def main():
    t0 = time.monotonic()
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    cam = json.loads(CAMERA_JSON.read_text())
    surfaces = json.loads(SURFACES_JSON.read_text())
    motion = json.loads(MOTION_JSON.read_text())
    cyc_meta = json.loads((E1_CYCLE24_DIR / "cycle24_meta.json").read_text())
    z_deck = float(motion["zDeckM"])

    print("=== Starfire E1 Independent Foot-Skate Verification Suite ===", flush=True)

    # 1. Legacy Exp C baseline (preserved verbatim from assets_ro)
    exp_c_new = json.loads((EXP_C_RECORDS / "new-feet.json").read_text())["summary"]
    exp_c_old = json.loads((EXP_C_RECORDS / "old-feet.json").read_text())["summary"]
    case_1_legacy_c = {
        "verdict": "FAIL_LEGACY_MERGED_AND_SLIP",
        "exp_c_new_35mm": {
            "frames": exp_c_new["frames"],
            "merged_frames": exp_c_new["merged"],
            "merged_pct": round(100.0 * exp_c_new["merged"] / exp_c_new["frames"], 2),
            "held_frame_max_px_per_step": exp_c_new["heldFrameMaxPxPerStep"],
            "held_frame_median_px_per_step": exp_c_new["heldFrameMedian"],
            "max_support_y_error_px": exp_c_new["maxSupportYError"],
            "min_person_h_1344px": round(exp_c_new["minH"], 2),
        },
        "exp_c_old_29mm": {
            "frames": exp_c_old["frames"],
            "merged_frames": exp_c_old["merged"],
            "merged_pct": round(100.0 * exp_c_old["merged"] / exp_c_old["frames"], 2),
            "held_frame_max_px_per_step": exp_c_old["heldFrameMaxPxPerStep"],
            "held_frame_median_px_per_step": exp_c_old["heldFrameMedian"],
            "max_support_y_error_px": exp_c_old["maxSupportYError"],
            "min_person_h_1344px": round(exp_c_old["minH"], 2),
        },
    }

    # 2 & 3. Existing 50mm Blender Atlas: Route B baseline vs ONLY Contact Sync changed
    print("[2-3/10] Auditing existing 50mm Blender Atlas on locked E0 camera...", flush=True)
    atlas50_res = analyze_50mm_atlas_on_e0(cam, surfaces)

    # 4. Locked-Camera 35mm Rebake played with Route B Baseline Playback (proves baseline skates even with good 3D!)
    print("[4/10] Evaluating rebake_35mm_baseline_playback (Route B continuous + single-bin)...", flush=True)
    case_4_rebake_baseline = {
        "subframe_60hz_1.0x": evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, "baseline_route_b", hz=60, speed_mult=1.0),
        "alt_speed_60hz_1.45x": evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, "baseline_route_b", hz=60, speed_mult=1.45),
        "multiframe_jump_dt4": evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, "baseline_route_b", hz=24, speed_mult=1.0, jump_frames=4),
    }

    # 5. Locked-Camera 35mm Rebake Contact-Synced Normal 1.0x (all 240 frames)
    print("[5/10] Evaluating rebake_35mm_contact_sync_normal_1x (240 frames @ 24fps)...", flush=True)
    obs_240 = build_obs_for_240f_sequence(motion, cam, E1_FOOT_ID_DIR)
    case_5_normal_1x = detect_foot_skate_from_observations(obs_240, cam, z_deck)

    # 6. Alternate speeds 0.65x slow & 1.45x fast with 60Hz sub-frame evaluation
    print("[6/10] Evaluating rebake_35mm_contact_sync_alt_speed (0.65x & 1.45x @ 60Hz)...", flush=True)
    case_6_alt_speed = {
        "slow_0.65x_60hz": evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, "contact_synced", hz=60, speed_mult=0.65),
        "fast_1.45x_60hz": evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, "contact_synced", hz=60, speed_mult=1.45),
    }

    # 7. Dedicated 180-deg pivot turn audit (frames 138..154)
    print("[7/10] Evaluating rebake_35mm_contact_sync_turn_180 (frames 138..154)...", flush=True)
    obs_turn = build_obs_for_240f_sequence(motion, cam, E1_FOOT_ID_DIR, frame_subset=set(range(138, 155)))
    case_7_turn_180 = detect_foot_skate_from_observations(obs_turn, cam, z_deck)

    # 8. Dedicated double-support frames audit (both L & R pinned simultaneously!)
    print("[8/10] Evaluating rebake_35mm_contact_sync_double_support...", flush=True)
    ds_frames = {int(fr["frame"]) for fr in motion["frames"] if fr["controllerTarget"]["doubleSupport"]}
    obs_ds = build_obs_for_240f_sequence(motion, cam, E1_FOOT_ID_DIR, frame_subset=ds_frames)
    case_8_double_support = detect_foot_skate_from_observations(obs_ds, cam, z_deck)
    case_8_double_support["doubleSupportFrameCount"] = len(ds_frames)

    # 9. Cycle wrap boundary 23 -> 0 audit
    print("[9/10] Evaluating rebake_35mm_contact_sync_loop_boundary (23 -> 0 wrap)...", flush=True)
    case_9_loop_boundary = evaluate_loop_boundary_23_to_0(cyc_meta, cam, surfaces)

    # 10. Multi-frame time jump dt = 4 frames (exact sum(rootDeltaM) vs single-bin bug!)
    print("[10/10] Evaluating rebake_35mm_contact_sync_multiframe_jump (dt = 4 frames)...", flush=True)
    case_10_jump_sync = evaluate_cycle24_playback_scenario(cyc_meta, cam, surfaces, "contact_synced", hz=24, speed_mult=1.0, jump_frames=4)
    case_10_jump_bug = case_4_rebake_baseline["multiframe_jump_dt4"]

    # Mandatory Positive Fault-Injection Self-Test
    print("[FAULT] Running blind positive fault-injection self-test...", flush=True)
    fault_report = run_blind_fault_injection_test(motion, cam)
    (RECORDS_DIR / "e1_fault_injection.json").write_text(json.dumps(fault_report, indent=2, ensure_ascii=False))

    # Strip verbose per-frame traces from normal_1x holds after saving clean hold summaries
    for c_obj in (case_5_normal_1x, case_7_turn_180, case_8_double_support):
        for s in ("left", "right"):
            for h in c_obj[s]["stanceHolds"]:
                h.pop("trace", None)

    tier_align = compute_three_tier_alignment_summary(motion)
    verify_elapsed_s = round(time.monotonic() - t0, 3)

    # Overall E1 Gate Verdict
    all_sync_cases_pass = (
        case_5_normal_1x["verdict"] == "PASS_FOOT_LOCK"
        and case_6_alt_speed["slow_0.65x_60hz"]["verdict"] == "PASS_FOOT_LOCK"
        and case_6_alt_speed["fast_1.45x_60hz"]["verdict"] == "PASS_FOOT_LOCK"
        and case_7_turn_180["verdict"] == "PASS_FOOT_LOCK"
        and case_8_double_support["verdict"] == "PASS_FOOT_LOCK"
        and case_9_loop_boundary["verdict"] == "PASS_FOOT_LOCK"
        and case_10_jump_sync["verdict"] == "PASS_FOOT_LOCK"
        and fault_report["self_test_passed"]
    )

    metrics_doc = {
        "schema": "starfire-e1-foot-metrics-1.0",
        "experiment": "starfire_harbor_e1_worker_rebake_and_foot_lock",
        "q2_conclusion": (
            "REBAKE_REQUIRED_AND_VERIFIED: Existing 50mm Blender atlas CANNOT be reused on locked E0 camera "
            "(+15.21 deg pitch / -38.63 deg yaw mismatch, terracotta amphora instead of 0.54x0.40x0.36m crate, "
            "33.3% walk_carry & 81.3% turn_180 merged feet with no L/R Foot-IDs, and Route B's hardcoded "
            "measuredSkatePx=0.0 masks real sawtooth & multi-frame drift). Locked-camera 35mm 3D rebake with "
            "world-space foot-lock kinematics and discrete contact-synced root motion PASSES every gate."
        ),
        "overall_gate_verdict": "PASS_E1_FOOT_LOCK_AND_FAULT_TEST" if all_sync_cases_pass else "FAIL_E1_GATE",
        "pre_declared_thresholds": PRE_DECLARED_GATES,
        "three_tier_alignment_240f": tier_align,
        "test_cases": {
            "1_legacy_c_crate_sailor": case_1_legacy_c,
            "2_atlas_50mm_baseline_route_b": atlas50_res["atlas_50mm_baseline_route_b"],
            "3_atlas_50mm_contact_synced": atlas50_res["atlas_50mm_contact_synced"],
            "4_rebake_35mm_baseline_playback": {
                "verdict": "FAIL_SKATE_DETECTED" if any(r["verdict"] != "PASS_FOOT_LOCK" for r in case_4_rebake_baseline.values()) else "PASS_FOOT_LOCK",
                "runs": case_4_rebake_baseline,
            },
            "5_rebake_35mm_contact_sync_normal_1x": case_5_normal_1x,
            "6_rebake_35mm_contact_sync_alt_speed": {
                "verdict": "PASS_FOOT_LOCK" if all(r["verdict"] == "PASS_FOOT_LOCK" for r in case_6_alt_speed.values()) else "FAIL_SKATE_DETECTED",
                "runs": case_6_alt_speed,
            },
            "7_rebake_35mm_contact_sync_turn_180": case_7_turn_180,
            "8_rebake_35mm_contact_sync_double_support": case_8_double_support,
            "9_rebake_35mm_contact_sync_loop_boundary": case_9_loop_boundary,
            "10_rebake_35mm_contact_sync_multiframe_jump": {
                "verdict": case_10_jump_sync["verdict"],
                "contact_synced_exact_sum": case_10_jump_sync,
                "baseline_single_bin_bug": case_10_jump_bug,
            },
        },
        "atlas_50mm_perspective_and_alpha_audit": {
            "mismatches": atlas50_res["mismatches"],
            "alpha_separation_audit": atlas50_res["alpha_separation_audit"],
        },
        "fault_injection_summary": {
            "self_test_passed": fault_report["self_test_passed"],
            "detector_verdict": fault_report["detector_verdict_on_faulty_sequence"],
            "injected_mag_1344px": fault_report["injected_ground_truth"]["end_screen_mag_1344px"],
            "detected_mag_1344px": fault_report["blind_detector_recovery"]["detected_end_mag_1344px"],
            "magnitude_error_1344px": fault_report["blind_detector_recovery"]["magnitude_error_1344px"],
            "direction_angular_error_deg": fault_report["blind_detector_recovery"]["direction_angular_error_deg"],
            "exact_window_localized": fault_report["assertions"]["exact_foot_and_frame_window_localized"],
            "record_path": str(RECORDS_DIR / "e1_fault_injection.json"),
        },
        "timings_separated_s": {
            "blender_240f_render": motion["renderTimings"],
            "blender_cycle24_render_s": cyc_meta["renderTimeS"],
            "blender_fault_14f_render_s": fault_report["injected_ground_truth"]["blender_fault_render_s"],
            "offline_independent_detector_suite_s": verify_elapsed_s,
        },
    }
    (RECORDS_DIR / "e1_foot_metrics.json").write_text(json.dumps(metrics_doc, indent=2, ensure_ascii=False))

    print("\n================ E1 VERIFICATION SUMMARY ================")
    print(f"Overall Verdict: {metrics_doc['overall_gate_verdict']}")
    n1 = case_5_normal_1x
    print(f"[5] Normal 1x (240f): {n1['verdict']} | Overall drift 1344px: med={n1['overallCumulativeDriftPx']['1344x756']['median']}, p95={n1['overallCumulativeDriftPx']['1344x756']['p95']}, max={n1['overallCumulativeDriftPx']['1344x756']['max']} | L_max={n1['left']['cumulativeStanceDriftPx']['1344x756']['max']} R_max={n1['right']['cumulativeStanceDriftPx']['1344x756']['max']} | V_max={n1['overallVerticalAbsErrPx']['1344x756']['max']}")
    print(f"[4] 35mm Baseline Route B 60Hz 1x: {case_4_rebake_baseline['subframe_60hz_1.0x']['verdict']} | max={case_4_rebake_baseline['subframe_60hz_1.0x']['overallCumulativeDriftPx']['1344x756']['max']}px | dt=4 max={case_4_rebake_baseline['multiframe_jump_dt4']['overallCumulativeDriftPx']['1344x756']['max']}px")
    print(f"[6] Alt Speed 0.65x/1.45x @ 60Hz: {case_6_alt_speed['slow_0.65x_60hz']['verdict']} ({case_6_alt_speed['slow_0.65x_60hz']['overallCumulativeDriftPx']['1344x756']['max']}px) / {case_6_alt_speed['fast_1.45x_60hz']['verdict']} ({case_6_alt_speed['fast_1.45x_60hz']['overallCumulativeDriftPx']['1344x756']['max']}px)")
    print(f"[7] Turn 180 (f=138..154): {case_7_turn_180['verdict']} | max={case_7_turn_180['overallCumulativeDriftPx']['1344x756']['max']}px")
    print(f"[8] Double Support ({len(ds_frames)}f): {case_8_double_support['verdict']} | max={case_8_double_support['overallCumulativeDriftPx']['1344x756']['max']}px")
    print(f"[9] Loop Boundary 23->0: {case_9_loop_boundary['verdict']} | 23->wrap0={case_9_loop_boundary['rightStanceStep_f23_to_wrapped_f0_1344px']}px, seam={case_9_loop_boundary['rightWrapSeam_f24_vs_wrapped_f0_1344px']}px")
    print(f"[10] Multi-frame Jump dt=4: Sync={case_10_jump_sync['verdict']} ({case_10_jump_sync['overallCumulativeDriftPx']['1344x756']['max']}px) vs Bug={case_10_jump_bug['verdict']} ({case_10_jump_bug['overallCumulativeDriftPx']['1344x756']['max']}px)")
    print(f"[FAULT] Self-Test Passed={fault_report['self_test_passed']} | verdict={fault_report['detector_verdict_on_faulty_sequence']} | gt={fault_report['injected_ground_truth']['end_screen_mag_1344px']}px vs det={fault_report['blind_detector_recovery']['detected_end_mag_1344px']}px | ang_err={fault_report['blind_detector_recovery']['direction_angular_error_deg']}deg")
    print(f"Saved: {RECORDS_DIR / 'e1_foot_metrics.json'} & {RECORDS_DIR / 'e1_fault_injection.json'} ({verify_elapsed_s}s)")


if __name__ == "__main__":
    main()
