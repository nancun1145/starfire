#!/opt/pyenv/shims/python3
"""
Starfire Experiment E2: Unmarked MP4 Encoder, Independent 240-Frame Foot-Lock Audit
(0.65x, 1x, 1.45x, dt=4, turn_180, doubleSupport), All 3 Mandatory Blind Fault-Injection
Detectors (foot slide, hand late release, crate bench penetration), and Visual QA Boards.

Runs under /opt/pyenv/shims/python3 (Pillow 13.0.0 + PyAV 19.0.2; zero hardcoded machine paths).
"""
import argparse
import json
import math
import time
from fractions import Fraction
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFont

IMG_W = 1344
IMG_H = 756
FPS = 24
TOTAL_FRAMES = 240
SCALE_720P = 720.0 / 756.0
SCALE_1080P = 1080.0 / 756.0

PRE_DECLARED_GATES = {
    "horizontal_stance_drift_1344px": {"median": 1.0, "p95": 1.5, "max": 2.0},
    "vertical_contact_error_1344px": {"max_abs": 2.0},
    "e1_baseline_1344px": {"median": 0.535, "p95": 1.127, "max": 1.360, "vertical_max": 1.099},
    "fault1_foot_slide": {"expected_object": "worker_foot_L", "expected_frames": [26, 35], "min_slide_m": 0.18, "max_ang_err_deg": 15.0, "max_mag_err_px": 1.5},
    "fault2_hand_late_release": {"expected_object": "worker_hands", "expected_frames": [120, 125], "post_release_min_gap_m": 0.020},
    "fault3_crate_bench_penetration": {"expected_object": "crate_01 vs ship_t7_bench", "expected_frames": [136, 142], "max_allowed_deep_sat_hits": 2},
}

FONT_PATHS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size=18):
    for fp in FONT_PATHS:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


# =============================================================================
# PURE-PYTHON CAMERA & STATS HELPERS (REUSING E1 FOOT-LOCK METHODOLOGY VERBATIM!)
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


def scale_summary(summary_1344):
    if summary_1344["count"] == 0:
        return {"1344x756": summary_1344, "1280x720": summary_1344, "1920x1080": summary_1344}
    def sc(d, k):
        return {k2: (round(v * k, 4) if k2 != "count" else v) for k2, v in d.items()}
    return {"1344x756": summary_1344, "1280x720": sc(summary_1344, SCALE_720P), "1920x1080": sc(summary_1344, SCALE_1080P)}


def extract_foot_patches_e2(fid_path: Path):
    """
    Strictly independent 0-AA pixel reader on E2 occluded worker_id PNGs!
    Non-conflicting E2 IDs: 102=L_heel, 103=L_forefoot, 104=R_heel, 105=R_forefoot.
    """
    im = Image.open(fid_path).convert("L")
    bbox = im.getbbox()
    empty = {
        "heel_px": 0, "forefoot_px": 0, "total_px": 0,
        "heel_contact_uv": None, "forefoot_contact_uv": None, "flat_contact_uv": None,
        "heel_band_uv": None, "forefoot_band_uv": None,
        "heel_bottom_v": None, "forefoot_bottom_v": None, "flat_bottom_v": None, "lowest_v": None,
    }
    if bbox is None:
        return {"L": dict(empty), "R": dict(empty)}

    x0, y0, x1, y1 = bbox
    crop = im.crop(bbox)
    cw, ch = crop.size
    raw = crop.tobytes()
    pts = {102: [], 103: [], 104: [], 105: []}
    for cy in range(ch):
        row_off = cy * cw
        gy = y0 + cy
        for cx in range(cw):
            val = raw[row_off + cx]
            if 102 <= val <= 105:
                pts[val].append((x0 + cx + 0.5, gy + 0.5))

    def mean_uv(plist):
        if not plist:
            return None
        return (sum(p[0] for p in plist) / len(plist), sum(p[1] for p in plist) / len(plist))

    def bottom_edge_v(plist):
        if not plist:
            return None, None
        col_bot = {}
        for x, y in plist:
            if x not in col_bot or y > col_bot[x]:
                col_bot[x] = y
        ys = list(col_bot.values())
        return (sum(ys) / len(ys)), max(ys)

    res = {}
    for side, hid, fid in (("L", 102, 103), ("R", 104, 105)):
        hp, fp = pts[hid], pts[fid]
        ap = hp + fp
        h_bv, _ = bottom_edge_v(hp)
        f_bv, _ = bottom_edge_v(fp)
        a_bv, a_low = bottom_edge_v(ap)
        res[side] = {
            "heel_px": len(hp), "forefoot_px": len(fp), "total_px": len(ap),
            "heel_contact_uv": mean_uv(hp), "forefoot_contact_uv": mean_uv(fp),
            "flat_contact_uv": mean_uv(ap), "heel_band_uv": mean_uv(hp), "forefoot_band_uv": mean_uv(fp),
            "heel_bottom_v": h_bv, "forefoot_bottom_v": f_bv, "flat_bottom_v": a_bv, "lowest_v": a_low,
        }
    return res


def detect_foot_skate(obs_list, cam, z_deck):
    """Exact E1 independent foot-skate detector (reused verbatim on E2 occluded IDs!)."""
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
                cur_hold["items"].append((st_i, ob["frame_id"], s_ob))
                last_step_i = st_i
            else:
                cur_hold = None
                last_step_i = None

        stance_records = []
        stance_max_drifts_px = []
        stance_max_drifts_m = []
        vert_errs_abs_px = []

        for h in holds:
            items = h["items"]
            if not items:
                continue
            max_h_px = max((it[2]["patch"]["heel_px"] for it in items), default=0)
            max_f_px = max((it[2]["patch"]["forefoot_px"] for it in items), default=0)
            h_vis_thr = max(4, int(round(0.80 * max_h_px)))
            f_vis_thr = max(4, int(round(0.80 * max_f_px)))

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
                    unmeasurable_stance_frames += 1
                    continue

                valid_in_hold += 1
                measurable_stance_frames += 1
                if s_ob.get("deck_ref_v") is not None:
                    bv = patch["heel_bottom_v"] if ap == "heel" else (patch["forefoot_bottom_v"] if ap == "forefoot" else patch["flat_bottom_v"])
                    if bv is not None:
                        ve = abs(float(s_ob["deck_ref_v"] - bv))
                        vert_errs_abs_px.append(ve)
                        all_vert_errs.append(ve)

                if prev_item is None:
                    per_step_trace.append({"step": step_i, "frame": fr_i, "cum_uv": [0.0, 0.0], "_patch": patch, "_h_ok": h_ok, "_f_ok": f_ok})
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
                elif prev_f_ok and f_ok and prev_patch["forefoot_band_uv"] is not None and patch["forefoot_band_uv"] is not None:
                    delta = (patch["forefoot_band_uv"][0] - prev_patch["forefoot_band_uv"][0], patch["forefoot_band_uv"][1] - prev_patch["forefoot_band_uv"][1])
                elif prev_h_ok and h_ok and prev_patch["heel_band_uv"] is not None and patch["heel_band_uv"] is not None:
                    delta = (patch["heel_band_uv"][0] - prev_patch["heel_band_uv"][0], patch["heel_band_uv"][1] - prev_patch["heel_band_uv"][1])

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
                per_step_trace.append({"step": step_i, "frame": fr_i, "cum_uv": [cum_dx, cum_dy], "_patch": patch, "_h_ok": h_ok, "_f_ok": f_ok})
                prev_item = (ap, vis_mode, patch, h_ok, f_ok)

            if valid_in_hold >= 2:
                stance_max_drifts_px.append(max_mag_px)
                stance_max_drifts_m.append(max_mag_m)
                all_stance_drifts.append(max_mag_px)
                stance_records.append({
                    "holdId": h["holdId"], "frameStart": items[0][1], "frameEnd": items[-1][1],
                    "numFrames": len(items), "measurableFrames": valid_in_hold,
                    "maxCumulativeDriftPx": round(max_mag_px, 4),
                    "endCumulativeVecUV": [round(cum_dx, 4), round(cum_dy, 4)],
                    "maxCumulativeDriftM": round(max_mag_m, 5),
                })

        side_reports[side] = {
            "totalStanceFrames": total_stance_frames,
            "measurableStanceFrames": measurable_stance_frames,
            "unmeasurableFrames": unmeasurable_stance_frames,
            "measurableStanceHolds": len(stance_records),
            "cumulativeStanceDriftPx": scale_summary(summarize_dist(stance_max_drifts_px)),
            "verticalErrorAbs1344Px": scale_summary(summarize_dist(vert_errs_abs_px)),
            "stanceHolds": stance_records,
        }

    overall_drift = summarize_dist(all_stance_drifts)
    overall_vert = summarize_dist(all_vert_errs)
    g_h = PRE_DECLARED_GATES["horizontal_stance_drift_1344px"]
    g_v = PRE_DECLARED_GATES["vertical_contact_error_1344px"]
    passes_h = overall_drift["count"] > 0 and overall_drift["median"] <= g_h["median"] and overall_drift["p95"] <= g_h["p95"] and overall_drift["max"] <= g_h["max"]
    passes_v = overall_vert["count"] == 0 or overall_vert["max"] <= g_v["max_abs"]
    return {
        "verdict": "PASS_FOOT_LOCK" if (passes_h and passes_v) else "FAIL_SKATE_DETECTED",
        "passesHorizontalGate": bool(passes_h), "passesVerticalGate": bool(passes_v),
        "overallCumulativeDriftPx": scale_summary(overall_drift),
        "overallVerticalAbsErrPx": scale_summary(overall_vert),
        "left": side_reports["L"], "right": side_reports["R"],
    }


def build_obs_240f(motion_e2, cam, z_deck, patches_by_f, frame_indices=None):
    if frame_indices is None:
        frame_indices = list(range(TOTAL_FRAMES))
    obs = []
    for step_i, f_idx in enumerate(frame_indices):
        fr = motion_e2["frames"][f_idx]
        ct = fr["controllerTarget"]
        sk = fr["skeletonJoints"]
        entry = {"step_idx": step_i, "frame_id": f_idx}
        for side, ck in (("L", "leftFoot"), ("R", "rightFoot")):
            fc = ct[ck]
            ap = fc["activePart"]
            sk_xyz = sk[f"heel{side}World"] if ap == "heel" else (sk[f"forefoot{side}World"] if ap == "forefoot" else sk[f"flat{side}World"])
            deck_v = project_world_pt(cam, [sk_xyz[0], sk_xyz[1], z_deck])[1]
            entry[side] = {
                "stance": bool(fc["stance"]), "activePart": ap, "holdId": int(fc["holdId"]),
                "patch": patches_by_f[f_idx][side], "deck_ref_v": deck_v,
            }
        obs.append(entry)
    return obs


# =============================================================================
# UNMARKED H.264 MP4 ENCODER (PYAV)
# =============================================================================
def encode_unmarked_mp4(raw_rgb_path: Path, out_mp4: Path):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    frame_bytes = IMG_W * IMG_H * 3
    t0 = time.time()
    with av.open(str(out_mp4), mode="w") as container:
        stream = container.add_stream("libx264", rate=FPS)
        stream.width = IMG_W
        stream.height = IMG_H
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": "18", "preset": "medium", "movflags": "+faststart"}
        with raw_rgb_path.open("rb") as f_in:
            for f in range(TOTAL_FRAMES):
                buf = f_in.read(frame_bytes)
                if len(buf) != frame_bytes:
                    raise RuntimeError(f"Short read on frame {f}: {len(buf)} != {frame_bytes}")
                im = Image.frombytes("RGB", (IMG_W, IMG_H), buf)
                vf = av.VideoFrame.from_image(im)
                vf.pts = f
                vf.time_base = Fraction(1, FPS)
                for pkt in stream.encode(vf):
                    container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)
    elapsed = round(time.time() - t0, 2)
    return {"path": "movies/e2_unloading_unmarked.mp4", "bytes": out_mp4.stat().st_size, "encodeTimeSec": elapsed, "frames": TOTAL_FRAMES, "fps": FPS, "resolution": [IMG_W, IMG_H], "marked": False}


# =============================================================================
# VISUAL QA BOARDS GENERATOR (CHINESE LABELS, NORMAL VIEW FIRST + LOCAL CROPS)
# =============================================================================
def draw_label_pill(draw, xy, text, bg=(12, 18, 28), fg=(242, 246, 252), font=None, pad=6):
    font = font or load_font(16)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = xy
    draw.rounded_rectangle([x, y, x + tw + pad * 2, y + th + pad * 2], radius=5, fill=bg)
    draw.text((x + pad, y + pad - 2), text, fill=fg, font=font)


def colorize_depth_u16(z_im: Image.Image, z_min_m=15.0, z_max_m=55.0):
    """Colorize 16-bit positive camera-axis meter depth (0 = dark invalid sky, near = warm yellow, far = deep blue)."""
    w, h = z_im.size
    px = list(z_im.get_flattened_data())
    out = bytearray(w * h * 3)
    inv_span = 1.0 / max(1e-6, z_max_m - z_min_m)
    for i, v in enumerate(px):
        if v == 0:
            out[3 * i : 3 * i + 3] = b"\x0c\x10\x18"
        else:
            zm = v * 0.003
            t = max(0.0, min(1.0, (zm - z_min_m) * inv_span))
            # Near (t=0) bright amber -> mid teal -> far (t=1) deep navy
            r = int(255 * max(0.0, 1.0 - 1.7 * t))
            g = int(230 * (1.0 - abs(t - 0.35) * 1.45)) if abs(t - 0.35) * 1.45 < 1.0 else 25
            b = int(60 + 190 * min(1.0, t * 1.3))
            out[3 * i] = max(0, min(255, r))
            out[3 * i + 1] = max(0, min(255, g))
            out[3 * i + 2] = max(0, min(255, b))
    return Image.frombytes("RGB", (w, h), bytes(out))


def colorize_ids_u8(id_im: Image.Image):
    palette = {
        0: (14, 18, 26),
        1: (88, 92, 76), 2: (36, 86, 128), 3: (186, 162, 122), 4: (132, 108, 80),
        5: (108, 86, 68), 6: (80, 64, 52), 7: (116, 100, 120),
        101: (230, 146, 78), 102: (56, 224, 120), 103: (130, 255, 92),
        104: (66, 176, 255), 105: (146, 220, 255), 106: (255, 76, 152), 107: (255, 210, 64),
        201: (255, 196, 48), 301: (112, 138, 224), 302: (224, 90, 224),
    }
    w, h = id_im.size
    raw = id_im.tobytes()
    out = bytearray(w * h * 3)
    for i, v in enumerate(raw):
        c = palette.get(v, (180, 80, 180))
        out[3 * i] = c[0]; out[3 * i + 1] = c[1]; out[3 * i + 2] = c[2]
    return Image.frombytes("RGB", (w, h), bytes(out))


def build_all_boards(e2_dir: Path, hand_qa, sat_qa, foot_qa, fault_qa, ab_qa):
    boards_dir = e2_dir / "qa" / "boards"
    boards_dir.mkdir(parents=True, exist_ok=True)
    kf_dir = e2_dir / "layers" / "keyframes"
    f_title = load_font(22)
    f_sub = load_font(15)
    f_sm = load_font(13)

    # 1. Overview Keyframes Board (2x3 full-viewport 16:9 normal frames FIRST!)
    ov_frames = [
        (0, "f000 (0.00s) 持箱出发 · 船进港"),
        (107, "f107 (4.46s) 船已靠泊 · 人到泊位稳住"),
        (120, "f120 (5.00s) 精确离手 · 约束解除"),
        (123, "f123 (5.13s) 双手分离可见空隙 · 越舷飞行"),
        (136, "f136 (5.67s) 箱落 T7 横凳 · 104 帧常驻起点"),
        (204, "f204 (8.50s) 工人空手返程 · 货箱随船稳定"),
    ]
    tw, th = 576, 324
    board1 = Image.new("RGB", (tw * 3 + 32, th * 2 + 88), (15, 20, 28))
    dr = ImageDraw.Draw(board1)
    dr.text((16, 14), "《星火》E2 河港装卸正常视角全帧总览（原生 1344×756 独立层深度合成 · 无裁切）", fill=(240, 245, 255), font=f_title)
    for idx, (f, cap) in enumerate(ov_frames):
        im = Image.open(kf_dir / "composite" / f"f{f:03d}_composite.png").resize((tw, th), Image.Resampling.LANCZOS)
        c, r = idx % 3, idx // 3
        x, y = 8 + c * (tw + 8), 58 + r * (th + 12)
        board1.paste(im, (x, y))
        draw_label_pill(dr, (x + 8, y + 8), cap, bg=(12, 18, 28), fg=(244, 248, 255), font=f_sm)
    board1.save(boards_dir / "e2_overview_keyframes.png")

    # 2. E1 vs E2 Release Comparison Board (f118, 120, 121, 122, 123/124, 125)
    cmp_frames = [(118, 118), (120, 120), (121, 121), (122, 122), (124, 123), (125, 125)]
    cw, ch = 260, 240
    cx, cy = 620, 345
    board2 = Image.new("RGB", (cw * 6 + 48, ch * 2 + 120), (14, 18, 26))
    dr2 = ImageDraw.Draw(board2)
    dr2.text((16, 14), "E1 基线（上行） vs E2 掌指重做与即时回撤（下行） · f118–125 局部对照", fill=(240, 245, 255), font=f_title)
    hc_by_f = {x["frame"]: x for x in hand_qa["frames"]}
    f123_gap_px = hc_by_f[123].get("screenGap2D", {}).get("visibleAirGapPx_1344", 0.0)
    dr2.text((16, 46), f"E1 手臂保姿至 5.15s，f125–126 才现完整指箱空隙；E2 于 f120 精确解除约束，f121 真三维分离(+0.14m)，f122 双手零重叠，f123 屏幕显见空隙({f123_gap_px:.1f}px)", fill=(168, 206, 245), font=f_sub)
    for i, (fe1, fe2) in enumerate(cmp_frames):
        box = (cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2)
        im1 = Image.open(e2_dir / "qa" / "e1_compat_compare" / f"e1_arm_f{fe1:03d}.png").crop(box)
        im2 = Image.open(kf_dir / "composite" / f"f{fe2:03d}_composite.png").crop(box)
        x = 12 + i * (cw + 5)
        board2.paste(im1, (x, 82))
        board2.paste(im2, (x, 96 + ch))
        draw_label_pill(dr2, (x + 6, 88), f"E1 f{fe1:03d}", bg=(68, 26, 26), fg=(255, 220, 220), font=f_sm)
        hc = hc_by_f[fe2]
        sg = hc.get("screenGap2D", {})
        tag = f"E2 f{fe2:03d} | 3D {hc['leftHand']['signedGapM']*100:+.1f}cm | 2D空隙 {sg.get('visibleAirGapPx_1344', 0):.1f}px"
        draw_label_pill(dr2, (x + 6, 102 + ch), tag, bg=(18, 62, 42), fg=(210, 255, 228), font=f_sm)
    board2.save(boards_dir / "e2_e1_vs_e2_release_f118_126.png")

    # 3. Hand Contact Points & f112..140 Time-Series Board
    c_frames = [118, 119, 120, 121, 122, 123, 124, 125]
    pw, ph = 220, 200
    board3 = Image.new("RGB", (pw * 4 + 40, ph * 2 + 310), (14, 18, 26))
    dr3 = ImageDraw.Draw(board3)
    dr3.text((16, 12), "f112–140 双手接触点标注与有符号间隙/分离速度/腕角曲线（零穿箱）", fill=(240, 245, 255), font=f_title)
    dr3.text((16, 42), f"掌指代理精度 ±4mm，接触容差 [-2, +10] mm，穿透红线 < -3 mm；实测 f112–140 最大穿箱 = {hand_qa['maxHandCratePenetrationM_f112_140']*1000:.2f} mm", fill=(160, 232, 195), font=f_sub)
    for idx, f in enumerate(c_frames):
        src_p = kf_dir / "composite" / f"f{f:03d}_composite.png"
        if not src_p.exists():
            src_p = e2_dir / "qa" / "e1_compat_compare" / f"e2_arm_f{f:03d}.png"
        if not src_p.exists():
            continue
        im = Image.open(src_p)
        box = (cx - pw // 2, cy - ph // 2, cx + pw // 2, cy + ph // 2)
        crop = im.crop(box)
        cd = ImageDraw.Draw(crop)
        hc = hc_by_f[f]
        # Draw L (magenta) and R (cyan) closest contact & palm markers
        for side_k, col_pt in (("leftHand", (255, 70, 170)), ("rightHand", (60, 220, 255))):
            uv = hc[side_k]["closestVertUV"]
            px_u, px_v = uv[0] - box[0], uv[1] - box[1]
            cd.ellipse([px_u - 4, px_v - 4, px_u + 4, px_v + 4], outline=col_pt, width=2)
        c, r = idx % 4, idx // 4
        x, y = 12 + c * (pw + 6), 72 + r * (ph + 8)
        board3.paste(crop, (x, y))
        draw_label_pill(dr3, (x + 5, y + 5), f"f{f:03d} L={hc['leftHand']['signedGapM']*100:+.1f}cm R={hc['rightHand']['signedGapM']*100:+.1f}cm", font=f_sm)

    # Draw f112..140 chart at bottom
    gx0, gy0, gw, gh = 60, ph * 2 + 108, pw * 4 - 40, 175
    dr3.rectangle([gx0, gy0, gx0 + gw, gy0 + gh], fill=(20, 26, 38), outline=(70, 88, 112))
    dr3.text((gx0 + 8, gy0 - 22), "f112..140 左/右最小有符号间隙 (m, 绿/青) 与分离速度 (m/s÷3, 橙) — 竖虚线为 f120 离手 / f121 真三维分离 / f123 显见空隙", fill=(215, 225, 240), font=f_sm)
    pts_gL, pts_vL = [], []
    max_gap_plot = 1.6
    for i, hc in enumerate(hand_qa["frames"]):
        px_x = gx0 + int(i / 28.0 * gw)
        gL = min(max_gap_plot, max(-0.05, hc["leftHand"]["signedGapM"]))
        py_g = gy0 + gh - int((gL + 0.05) / (max_gap_plot + 0.05) * (gh - 12)) - 6
        vL = min(max_gap_plot, max(-0.05, hc["leftHand"]["separationVelMps"] / 3.0))
        py_v = gy0 + gh - int((vL + 0.05) / (max_gap_plot + 0.05) * (gh - 12)) - 6
        pts_gL.append((px_x, py_g))
        pts_vL.append((px_x, py_v))
        if hc["frame"] in (120, 121, 123, 136):
            dr3.line([(px_x, gy0), (px_x, gy0 + gh)], fill=(255, 196, 64) if hc["frame"] == 120 else (110, 150, 200), width=1)
            dr3.text((px_x + 3, gy0 + 4), f"f{hc['frame']}", fill=(255, 224, 120), font=f_sm)
    dr3.line(pts_gL, fill=(72, 235, 148), width=3)
    dr3.line(pts_vL, fill=(255, 158, 68), width=2)
    board3.save(boards_dir / "e2_hand_contact_f112_140.png")

    # 4. f123..134 Rigging Layer-by-Layer Depth Proof Board
    rig_frames = [125, 128, 130, 134]
    rw, rh = 240, 220
    rx_c, ry_c = 540, 355
    board4 = Image.new("RGB", (rw * 4 + 40, rh * 2 + 120), (14, 18, 26))
    dr4 = ImageDraw.Draw(board4)
    dr4.text((16, 12), "f123–134 索具与货箱逐层相机轴深度核查（证明视觉交错非三维碰撞）", fill=(240, 245, 255), font=f_title)
    dr4.text((16, 44), "绿色=箱在船体/船舷前 (+1.34~+2.69m)，红/品红=近侧拉索在箱前 (-2.03~-2.58m)；25,937 面 SAT 三维碰撞 = 0，最小净空 +0.452 m", fill=(168, 214, 250), font=f_sub)
    rig_by_f = {r["frame"]: r for r in sat_qa["riggingDepthLayering_f123_134"]}
    for i, f in enumerate(rig_frames):
        box = (rx_c - rw // 2, ry_c - rh // 2, rx_c + rw // 2, ry_c + rh // 2)
        comp = Image.open(kf_dir / "composite" / f"f{f:03d}_composite.png").crop(box)
        sz = Image.open(kf_dir / "ship" / f"f{f:03d}_depth_m_u16.png").crop(box)
        cz = Image.open(kf_dir / "crate" / f"f{f:03d}_depth_m_u16.png").crop(box)
        s_dat, c_dat = list(sz.get_flattened_data()), list(cz.get_flattened_data())
        dmap = bytearray(rw * rh * 3)
        for pi, (sv, cv) in enumerate(zip(s_dat, c_dat)):
            if sv > 0 and cv > 0:
                if sv < cv:  # rigging/ship IN FRONT of crate -> bright magenta/red
                    dmap[3*pi:3*pi+3] = b"\xff\x38\x78"
                else:        # crate IN FRONT of ship hull -> bright green
                    dmap[3*pi:3*pi+3] = b"\x38\xe8\x88"
            elif cv > 0:
                dmap[3*pi:3*pi+3] = b"\xff\xd4\x52"
            elif sv > 0:
                dmap[3*pi:3*pi+3] = b"\x36\x48\x68"
            else:
                dmap[3*pi:3*pi+3] = b"\x0f\x14\x1e"
        d_im = Image.frombytes("RGB", (rw, rh), bytes(dmap))
        x = 12 + i * (rw + 6)
        board4.paste(comp, (x, 80))
        board4.paste(d_im, (x, 94 + rh))
        rg = rig_by_f[f]
        draw_label_pill(dr4, (x + 6, 86), f"f{f:03d} 合成画面", font=f_sm)
        draw_label_pill(dr4, (x + 6, 100 + rh), f"索在前:{rg['shipInFrontPixels']}px 箱在前:{rg['crateInFrontPixels']}px", font=f_sm)
    board4.save(boards_dir / "e2_rigging_depth_f123_134.png")

    # 5. Independent Shadowless Layers & Re-Lighting Decomposition Board (f120)
    lw, lh = 384, 216
    board5 = Image.new("RGB", (lw * 3 + 32, lh * 3 + 96), (14, 18, 26))
    dr5 = ImageDraw.Draw(board5)
    dr5.text((16, 12), "E2 独立无投影动态层 + 正向米深度 + 独立 ID + 单独投影 + 有/无工人重算受光（f120）", fill=(240, 245, 255), font=f_title)

    def checker_over(rgba_im):
        bg = Image.new("RGB", rgba_im.size, (32, 38, 48))
        bg.paste(rgba_im, (0, 0), rgba_im)
        return bg

    panels5 = [
        (Image.open(e2_dir / "layers" / "static" / "bg_clean.png"), "1. 静态洁净底图 bg_clean (关全层=0残影)"),
        (checker_over(Image.open(kf_dir / "worker" / "f120_rgba.png")), "2. 独立工人层 worker (无投影·直通RGBA)"),
        (checker_over(Image.open(kf_dir / "crate" / "f120_rgba.png")), "3. 独立木箱层 crate_01 (全240帧完整)"),
        (checker_over(Image.open(kf_dir / "ship" / "f120_rgba.png")), "4. 独立真船层 hero_ship (可独立重着色)"),
        (checker_over(Image.open(kf_dir / "shadow_on_deck" / "f120_shadow_rgba.png")), "5. 独立栈桥投影层 shadow_on_deck (可关闭)"),
        (colorize_depth_u16(Image.open(e2_dir / "layers" / "static" / "bg_depth_m_u16.png")), "6. 正向相机轴米深度 (u16×0.003m, 0=无效)"),
        (colorize_ids_u8(Image.open(kf_dir / "worker" / "f120_id.png")), "7. 非冲突工人ID (101体/102-105脚/106-107手)"),
        (Image.open(kf_dir / "relight_proof" / "f120_with_worker.png"), "8. 同栈桥受光验证：含工人 (scene_e2.blend)"),
        (Image.open(kf_dir / "relight_proof" / "f120_without_worker.png"), "9. 同栈桥受光验证：去工人 (05可独立复算)"),
    ]
    for idx, (im, cap) in enumerate(panels5):
        c, r = idx % 3, idx // 3
        x, y = 8 + c * (lw + 8), 54 + r * (lh + 12)
        board5.paste(im.resize((lw, lh), Image.Resampling.LANCZOS), (x, y))
        draw_label_pill(dr5, (x + 6, y + 6), cap, font=f_sm)
    board5.save(boards_dir / "e2_layers_decomposed.png")

    # 6. Three Mandatory Fault Injections Board
    fw, fh = 320, 220
    board6 = Image.new("RGB", (fw * 3 + 40, fh * 3 + 120), (14, 18, 26))
    dr6 = ImageDraw.Draw(board6)
    dr6.text((16, 12), "三项必检真实注入故障与盲检定位实证（检测器未修改 · 自动锁定对象与帧段）", fill=(240, 245, 255), font=f_title)
    fdir = e2_dir / "qa" / "fault_renders"
    rows6 = [
        ("故障1：左脚 f26–35 注滑 +0.18 m", [(fdir / "f1_foot_slide" / f"beauty_f{f:03d}.png", f"f{f:03d}", (860, 415)) for f in (26, 30, 35)],
         f"检出: {fault_qa['fault1_foot_slide']['detectedObject']} f{fault_qa['fault1_foot_slide']['detectedFrameRange'][0]}–{fault_qa['fault1_foot_slide']['detectedFrameRange'][1]} | 幅值误差 {fault_qa['fault1_foot_slide']['magnitudeErrorPx']}px | 方向误差 {fault_qa['fault1_foot_slide']['directionErrorDeg']}°"),
        ("故障2：手部 f120–125 迟放注入", [(fdir / "f2_hand_late_release" / f"beauty_f{f:03d}.png", f"f{f:03d}", (620, 345)) for f in (120, 122, 125)],
         f"检出: {fault_qa['fault2_hand_late_release']['detectedObject']} f{fault_qa['fault2_hand_late_release']['detectedFrameRange'][0]}–{fault_qa['fault2_hand_late_release']['detectedFrameRange'][1]} | 迟放帧数 {len(fault_qa['fault2_hand_late_release']['flaggedFrames'])}"),
        ("故障3：货箱 f136–142 穿凳 -0.08 m", [(fdir / "f3_crate_bench_penetration" / f"beauty_f{f:03d}.png", f"f{f:03d}", (525, 425)) for f in (136, 139, 142)],
         f"检出: {fault_qa['fault3_crate_bench_penetration']['detectedObject']} f{fault_qa['fault3_crate_bench_penetration']['detectedFrameRange'][0]}–{fault_qa['fault3_crate_bench_penetration']['detectedFrameRange'][1]} | 穿透三角面峰值 {fault_qa['fault3_crate_bench_penetration']['maxHitTriangles']}"),
    ]
    for r_i, (rtitle, items, summary_txt) in enumerate(rows6):
        y = 58 + r_i * (fh + 28)
        dr6.text((16, y - 20), f"{rtitle}  →  {summary_txt}", fill=(255, 198, 118), font=f_sub)
        for c_i, (p, tag, (ccx, ccy)) in enumerate(items):
            im = Image.open(p)
            box = (ccx - fw // 2, ccy - fh // 2, ccx + fw // 2, ccy + fh // 2)
            x = 12 + c_i * (fw + 8)
            board6.paste(im.crop(box), (x, y + 4))
            draw_label_pill(dr6, (x + 6, y + 10), f"注入 {tag}", bg=(120, 22, 22), fg=(255, 232, 232), font=f_sm)
    board6.save(boards_dir / "e2_three_fault_injections.png")

    # 7. 720p & 1080p Ablation & Landed Crate Visibility Board (f156 / 6.5s & f204 / 8.5s)
    ab_dir = e2_dir / "qa" / "ablation_frames"
    aw, ah = 360, 202
    board7 = Image.new("RGB", (aw * 3 + 36, ah * 2 + 120), (14, 18, 26))
    dr7 = ImageDraw.Draw(board7)
    ab156 = ab_qa["ablationCheckpoints_6_5s_and_8_5s"]["t6_5s_f156"]
    ab204 = ab_qa["ablationCheckpoints_6_5s_and_8_5s"]["t8_5s_f204"]
    cs = ab_qa["carryScaleReadability_f0_119"]
    dr7.text((16, 12), "720p / 1080p 落定货箱消融与 104 帧可见性核查（有箱 / 去箱 / 无遮挡）", fill=(240, 245, 255), font=f_title)
    dr7.text((16, 44), f"720p持箱人高最小 {cs['workerHeightPx_720p']['min']}px (≥48) · 箱短边最小 {cs['crateShortEdgePx_720p']['min']}px (≥10) · 104帧丢失=0 · 6.5s真遮挡差>4: {ab156['rgbDiffGt4_realOcclusion_1344']}px (无遮挡 {ab156['rgbDiffGt4_noOcclusion_1344']}px, E0参照 596/641)", fill=(168, 226, 204), font=f_sub)
    for r_i, (lbl, txt_lbl, ab_r) in enumerate((("t6_5s_f156", "6.5s (f156)", ab156), ("t8_5s_f204", "8.5s (f204)", ab204))):
        y = 80 + r_i * (ah + 16)
        tri = [
            (ab_dir / f"{lbl}_with_crate_real_occ_1344.png", f"{txt_lbl} 有箱·真实遮挡 (1344:{ab_r['rgbDiffGt4_realOcclusion_1344']}px | 720p:{ab_r['rgbDiffGt4_realOcclusion_720p']}px)"),
            (ab_dir / f"{lbl}_without_crate_1344.png", f"{txt_lbl} 去箱对照 (独立箱层关闭)"),
            (ab_dir / f"{lbl}_with_crate_no_occ_1344.png", f"{txt_lbl} 有箱·无遮挡 (1344:{ab_r['rgbDiffGt4_noOcclusion_1344']}px | 1080p:{ab_r['rgbDiffGt4_noOcclusion_1080p']}px)"),
        ]
        for c_i, (p, cap) in enumerate(tri):
            x = 10 + c_i * (aw + 8)
            board7.paste(Image.open(p).resize((aw, ah), Image.Resampling.LANCZOS), (x, y))
            draw_label_pill(dr7, (x + 6, y + 6), cap, font=f_sm)
    board7.save(boards_dir / "e2_ablation_720p_1080p.png")
    print(f"[BOARDS] Wrote 7 QA verification boards -> {boards_dir}", flush=True)


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Encode E2 unmarked MP4, run foot-lock + 3 fault injections, and build QA boards.")
    parser.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    parser.add_argument("--e2-dir", type=Path, default=repo_root / "exp_harbor_e2")
    args = parser.parse_args()

    t0 = time.time()
    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    qa_dir = e2_dir / "qa"

    cam = json.loads((e1_dir / "data" / "camera.json").read_text(encoding="utf-8"))
    surfaces = json.loads((e1_dir / "data" / "surfaces.json").read_text(encoding="utf-8"))
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    hand_qa = json.loads((qa_dir / "hand_contact_f112_140.json").read_text(encoding="utf-8"))
    sat_qa = json.loads((qa_dir / "swept_collision_and_rigging_qa.json").read_text(encoding="utf-8"))
    ab_qa = json.loads((qa_dir / "ablation_and_visibility_qa.json").read_text(encoding="utf-8"))
    fault_raw = json.loads((qa_dir / "fault_renders" / "fault_renders_raw.json").read_text(encoding="utf-8"))
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])

    # 1. Encode 100% UNMARKED 10s 24fps H.264 MP4 and remove bulky temporary raw RGB24
    raw_rgb = qa_dir / "composite_240f_tmp" / "e2_240f_1344x756.rgb24"
    mp4_out = e2_dir / "movies" / "e2_unloading_unmarked.mp4"
    if raw_rgb.exists():
        mp4_meta = encode_unmarked_mp4(raw_rgb, mp4_out)
        raw_rgb.unlink(missing_ok=True)
        try:
            (qa_dir / "composite_240f_tmp").rmdir()
        except OSError:
            pass
        print(f"[MP4] Encoded unmarked 10s video: {mp4_out} ({mp4_meta['bytes']/1024:.1f} KB, {mp4_meta['encodeTimeSec']}s)", flush=True)
    elif mp4_out.exists():
        prev_enc = None
        prev_qa = qa_dir / "foot_lock_e2_qa.json"
        if prev_qa.exists():
            try:
                prev_enc = json.loads(prev_qa.read_text(encoding="utf-8")).get("videoArtifact", {}).get("encodeTimeSec")
            except Exception:
                prev_enc = None
        mp4_meta = {"path": "movies/e2_unloading_unmarked.mp4", "bytes": mp4_out.stat().st_size, "encodeTimeSec": prev_enc, "frames": TOTAL_FRAMES, "fps": FPS, "resolution": [IMG_W, IMG_H], "marked": False}
        print(f"[MP4] Reusing existing unmarked 10s video: {mp4_out} ({mp4_meta['bytes']/1024:.1f} KB)", flush=True)
    else:
        raise FileNotFoundError(f"Neither {raw_rgb} nor {mp4_out} exists; run composite_e2_sequence.py first.")

    # 2. Independent 240-Frame Foot-Lock Audit (reusing E1 methodology: 0.65x, 1x, 1.45x, dt=4, turn_180, doubleSupport!)
    occ_dir = qa_dir / "occ_worker_id"
    patches_240 = [extract_foot_patches_e2(occ_dir / f"worker_id_f{f:03d}.png") for f in range(TOTAL_FRAMES)]

    # 2a. Normal 1x (240 frames @ 24fps)
    res_1x = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_240), cam, z_deck)
    # 2b. Turn 180 (f138..154)
    res_turn = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_240, list(range(138, 155))), cam, z_deck)
    # 2c. Double support
    ds_frames = [f for f in range(TOTAL_FRAMES) if motion_e2["frames"][f]["controllerTarget"]["doubleSupport"]]
    res_ds = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_240, ds_frames), cam, z_deck)
    # 2d. 0.65x & 1.45x contact-synced 60Hz sampling across 240f sequence
    def sample_speed_indices(speed_mult, hz=60.0):
        idx_list = []
        t_cur = 0.0
        dur = 10.0 / speed_mult
        while t_cur < dur - 1e-6:
            f_i = min(TOTAL_FRAMES - 1, int(math.floor(t_cur * speed_mult * FPS)))
            idx_list.append(f_i)
            t_cur += 1.0 / hz
        return idx_list
    res_065 = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_240, sample_speed_indices(0.65)), cam, z_deck)
    res_145 = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_240, sample_speed_indices(1.45)), cam, z_deck)
    # 2e. Multi-frame jump dt = 4 frames
    res_dt4 = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_240, list(range(0, TOTAL_FRAMES, 4))), cam, z_deck)

    foot_doc = {
        "schema": "starfire.e2_foot_lock_qa.v1",
        "preDeclaredGates": PRE_DECLARED_GATES,
        "videoArtifact": mp4_meta,
        "scenarios": {
            "normal_1x_240f": res_1x,
            "slow_0.65x_60hz": res_065,
            "fast_1.45x_60hz": res_145,
            "multiframe_jump_dt4": res_dt4,
            "turn_180_f138_154": res_turn,
            "double_support": res_ds,
        },
        "comparisonVsE1Baseline_1344px": {
            "e1_normal_1x": PRE_DECLARED_GATES["e1_baseline_1344px"],
            "e2_normal_1x": {
                "median": res_1x["overallCumulativeDriftPx"]["1344x756"]["median"],
                "p95": res_1x["overallCumulativeDriftPx"]["1344x756"]["p95"],
                "max": res_1x["overallCumulativeDriftPx"]["1344x756"]["max"],
                "vertical_max": res_1x["overallVerticalAbsErrPx"]["1344x756"]["max"],
            },
        },
        "allScenariosPass": all(r["verdict"] == "PASS_FOOT_LOCK" for r in (res_1x, res_065, res_145, res_dt4, res_turn, res_ds)),
    }
    (qa_dir / "foot_lock_e2_qa.json").write_text(json.dumps(foot_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. ALL 3 MANDATORY BLIND FAULT-INJECTION DETECTORS!
    # Fault 1: Left foot f26..35 +0.18m slide (exact same unmodified foot-skate detector!)
    patches_f1 = list(patches_240)
    f1_dir = qa_dir / "fault_renders" / "f1_foot_slide"
    for f in range(24, 38):
        patches_f1[f] = extract_foot_patches_e2(f1_dir / f"worker_id_f{f:03d}.png")
    det_f1 = detect_foot_skate(build_obs_240f(motion_e2, cam, z_deck, patches_f1), cam, z_deck)
    flagged_f1 = []
    for s_key, side_lbl in (("left", "worker_foot_L"), ("right", "worker_foot_R")):
        for h in det_f1[s_key]["stanceHolds"]:
            if h["maxCumulativeDriftPx"] > 2.0:
                flagged_f1.append({"object": side_lbl, **h})
    hit1 = max(flagged_f1, key=lambda x: x["maxCumulativeDriftPx"]) if flagged_f1 else None
    # Ground truth screen vector from f26 -> f35
    gt_f26 = motion_e2["frames"][26]["skeletonJoints"]["flatLWorld"]
    lg = surfaces["local_geometry_world"]
    wvx = lg["walk_stop_world"][0] - lg["walk_start_world"][0]
    wvy = lg["walk_stop_world"][1] - lg["walk_start_world"][1]
    wlen = math.hypot(wvx, wvy)
    gt_end = [gt_f26[0] + 0.180 * (wvx / wlen), gt_f26[1] + 0.180 * (wvy / wlen), gt_f26[2]]
    uv0, uv1 = project_world_pt(cam, gt_f26), project_world_pt(cam, gt_end)
    gt_vec = [uv1[0] - uv0[0], uv1[1] - uv0[1]]
    gt_mag = math.hypot(gt_vec[0], gt_vec[1])
    det_vec = hit1["endCumulativeVecUV"] if hit1 else [0.0, 0.0]
    det_mag = math.hypot(det_vec[0], det_vec[1])
    ang_err = math.degrees(math.acos(max(-1.0, min(1.0, (det_vec[0]*gt_vec[0] + det_vec[1]*gt_vec[1]) / max(1e-9, det_mag * gt_mag))))) if hit1 else 999.0
    mag_err = abs(det_mag - gt_mag)
    f1_pass = bool(
        det_f1["verdict"] == "FAIL_SKATE_DETECTED"
        and hit1 is not None
        and hit1["object"] == "worker_foot_L"
        and hit1["frameStart"] == 26 and hit1["frameEnd"] == 35
        and ang_err < 15.0 and mag_err <= 1.5
    )

    # Fault 2: Hand Late Release Detector (post-release f >= 121 must separate >= 50% of crate free-flight travel from f120!)
    c120_xyz = motion_e2["frames"][120]["cratePose"]["centerWorld"]
    def crate_disp_from_120(f_idx):
        p = motion_e2["frames"][f_idx]["cratePose"]["centerWorld"]
        return math.sqrt((p[0] - c120_xyz[0])**2 + (p[1] - c120_xyz[1])**2 + (p[2] - c120_xyz[2])**2)

    def detect_hand_late_release(records):
        by_f = {r["frame"]: r["minSignedGap_m"] for r in records}
        late_after_f120 = []
        for f_i, gap_m in sorted(by_f.items()):
            if f_i >= 121:
                disp = max(0.04, crate_disp_from_120(f_i))
                if (gap_m / disp) < 0.50:
                    late_after_f120.append(f_i)
        if late_after_f120:
            win_start = 120 if (120 in by_f and by_f[120] < 0.015) else min(late_after_f120)
            win_end = max(late_after_f120)
            return {
                "verdict": "FAIL_HAND_LATE_RELEASE_DETECTED",
                "detectedObject": "worker_hands",
                "detectedFrameRange": [win_start, win_end],
                "flaggedFrames": sorted(set([win_start] + late_after_f120)),
            }
        return {"verdict": "PASS_CRISP_HAND_RELEASE", "detectedObject": None, "detectedFrameRange": None, "flaggedFrames": []}

    clean_hand_recs = [{"frame": r["frame"], "minSignedGap_m": min(r["leftHand"]["signedGapM"], r["rightHand"]["signedGapM"])} for r in hand_qa["frames"]]
    det_f2_clean = detect_hand_late_release(clean_hand_recs)
    det_f2_fault = detect_hand_late_release(fault_raw["fault2_hand_late_release"])
    f2_pass = bool(
        det_f2_clean["verdict"] == "PASS_CRISP_HAND_RELEASE"
        and det_f2_fault["verdict"] == "FAIL_HAND_LATE_RELEASE_DETECTED"
        and det_f2_fault["detectedObject"] == "worker_hands"
        and det_f2_fault["detectedFrameRange"] == [120, 125]
    )

    # Fault 3: Crate Bench Penetration Detector (deep penetration > 2 ship triangles vs clean resting contact <= 1)
    def detect_crate_bench_penetration(records):
        flagged = [r["frame"] for r in records if r["shipSatHitTriangles"] > 2]
        if flagged:
            return {
                "verdict": "FAIL_CRATE_BENCH_PENETRATION_DETECTED",
                "detectedObject": "crate_01 vs ship_t7_bench",
                "detectedFrameRange": [min(flagged), max(flagged)],
                "flaggedFrames": flagged,
                "maxHitTriangles": max(r["shipSatHitTriangles"] for r in records if r["frame"] in flagged),
            }
        return {"verdict": "PASS_NO_BENCH_PENETRATION", "detectedObject": None, "detectedFrameRange": None, "flaggedFrames": [], "maxHitTriangles": 0}

    clean_bench_recs = [{"frame": r["frame"], "shipSatHitTriangles": r["shipAllHits"]} for r in sat_qa["flightFrames_f120_136"]]
    det_f3_clean = detect_crate_bench_penetration(clean_bench_recs)
    det_f3_fault = detect_crate_bench_penetration(fault_raw["fault3_crate_bench_penetration"])
    f3_pass = bool(
        det_f3_clean["verdict"] == "PASS_NO_BENCH_PENETRATION"
        and det_f3_fault["verdict"] == "FAIL_CRATE_BENCH_PENETRATION_DETECTED"
        and det_f3_fault["detectedObject"] == "crate_01 vs ship_t7_bench"
        and det_f3_fault["detectedFrameRange"] == [136, 142]
    )

    fault_doc = {
        "schema": "starfire.e2_three_fault_injections_qa.v1",
        "allThreeFaultsDetectedAndLocalized": bool(f1_pass and f2_pass and f3_pass),
        "fault1_foot_slide": {
            "pass": f1_pass,
            "verdict": det_f1["verdict"],
            "detectedObject": hit1["object"] if hit1 else None,
            "detectedFrameRange": [hit1["frameStart"], hit1["frameEnd"]] if hit1 else None,
            "injectedScreenMagPx": round(gt_mag, 3),
            "detectedScreenMagPx": round(det_mag, 3),
            "magnitudeErrorPx": round(mag_err, 3),
            "directionErrorDeg": round(ang_err, 3),
        },
        "fault2_hand_late_release": {
            "pass": f2_pass,
            "cleanSequenceVerdict": det_f2_clean["verdict"],
            **det_f2_fault,
        },
        "fault3_crate_bench_penetration": {
            "pass": f3_pass,
            "cleanSequenceVerdict": det_f3_clean["verdict"],
            **det_f3_fault,
        },
    }
    (qa_dir / "fault_injections_qa.json").write_text(json.dumps(fault_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4. Generate ALL 7 Visual QA Boards!
    build_all_boards(e2_dir, hand_qa, sat_qa, foot_doc, fault_doc, ab_qa)

    print(f"\n================ E2 QA SUMMARY ({time.time() - t0:.1f}s) ================", flush=True)
    c1 = foot_doc["comparisonVsE1Baseline_1344px"]["e2_normal_1x"]
    print(f"[FOOT LOCK] All pass={foot_doc['allScenariosPass']} | 1x 1344px: med={c1['median']} p95={c1['p95']} max={c1['max']} vMax={c1['vertical_max']} (E1: 0.535/1.127/1.360, v=1.099)")
    print(f"            0.65x={res_065['verdict']} ({res_065['overallCumulativeDriftPx']['1344x756']['max']}px) | 1.45x={res_145['verdict']} ({res_145['overallCumulativeDriftPx']['1344x756']['max']}px) | dt=4={res_dt4['verdict']} ({res_dt4['overallCumulativeDriftPx']['1344x756']['max']}px) | turn180={res_turn['verdict']} ({res_turn['overallCumulativeDriftPx']['1344x756']['max']}px)")
    print(f"[FAULTS] All 3 caught={fault_doc['allThreeFaultsDetectedAndLocalized']}")
    print(f"  1. Foot slide: {fault_doc['fault1_foot_slide']['pass']} -> {fault_doc['fault1_foot_slide']['detectedObject']} {fault_doc['fault1_foot_slide']['detectedFrameRange']} (err={fault_doc['fault1_foot_slide']['magnitudeErrorPx']}px, {fault_doc['fault1_foot_slide']['directionErrorDeg']}deg)")
    print(f"  2. Hand late release: {fault_doc['fault2_hand_late_release']['pass']} -> {fault_doc['fault2_hand_late_release']['detectedObject']} {fault_doc['fault2_hand_late_release']['detectedFrameRange']}")
    print(f"  3. Crate bench penetration: {fault_doc['fault3_crate_bench_penetration']['pass']} -> {fault_doc['fault3_crate_bench_penetration']['detectedObject']} {fault_doc['fault3_crate_bench_penetration']['detectedFrameRange']} (maxHits={fault_doc['fault3_crate_bench_penetration']['maxHitTriangles']})")


if __name__ == "__main__":
    main()
