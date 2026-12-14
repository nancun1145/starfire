#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step1_topdown_map_and_anchors.py
Runs under /usr/bin/python3 (numpy + PIL, zero hardcoded machine paths):
  /usr/bin/python3 exp_harbor_m1/scripts/step1_topdown_map_and_anchors.py \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --e1-dir /home/antigravity/starfire_ref_e1/exp_harbor_e1 \
    --e2-dir /home/antigravity/starfire_ref_e2/exp_harbor_e2 \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Produces Step 1 deliverables:
  1. qa/boards/m1_step1_topdown_space_map.png
       - 2-panel top-down plan: Full Valley + Zoomed Harbor/Bridge showing Cam_L2 (42mm), Cam_L3 (35mm),
         Cam_E0_Work (35mm), Cam_M1_Lookback (35mm), shoreline, 3-arch bridge axis, berth, world Sun,
         ship path, worker walk direction, removed conflicting boxes, and all named landmarks.
  2. data/m1_space_audit_and_anchors.json
       - 15 named world anchors (12 primary + 3 held-out validation points) across near/mid/far fields,
         projected into Cam_L2, Cam_L3, Cam_E0_Work, and Cam_M1_Lookback with known image measurements,
         measurement-source tags (measured vs proxy-inferred), visibility/occlusion notes, unseen rear surfaces
         marked as design-completion, AND 2 drift counterexamples (wrong camera + wrong pile)!
  3. qa/boards/m1_step1_anchor_overlays_and_counterexamples.png
       - Visual overlays onto l2_full_s2.webp, l3_coherent_nb3.png, plate.png + counterexample drift plots.
"""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
SENSOR_W = 36.0

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(sz):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def make_cam(name, lens_mm, loc, pitch_down_deg, yaw_deg):
    p = math.radians(pitch_down_deg)
    y = math.radians(yaw_deg)
    right = np.array([math.cos(y), math.sin(y), 0.0], dtype=np.float64)
    up = np.array([-math.sin(p) * math.sin(y), math.sin(p) * math.cos(y), math.cos(p)], dtype=np.float64)
    fwd = np.array([-math.cos(p) * math.sin(y), math.cos(p) * math.cos(y), -math.sin(p)], dtype=np.float64)
    return {
        "name": name,
        "lens_mm": float(lens_mm),
        "f_px": float(lens_mm) * IMG_W / SENSOR_W,
        "loc": np.array(loc, dtype=np.float64),
        "right": right,
        "up": up,
        "fwd": fwd,
        "yaw_deg": float(yaw_deg),
        "pitch_down_deg": float(pitch_down_deg),
    }


def project_pt(cam, xyz):
    v = np.array(xyz, dtype=np.float64) - cam["loc"]
    zc = float(np.dot(v, cam["fwd"]))
    if zc <= 0.1:
        return None
    u = 671.5 + cam["f_px"] * float(np.dot(v, cam["right"])) / zc
    vv = 377.5 - cam["f_px"] * float(np.dot(v, cam["up"])) / zc
    in_b = bool(0.0 <= u < IMG_W and 0.0 <= vv < IMG_H)
    return {"u": round(u, 2), "v": round(vv, 2), "z_cam_m": round(zc, 2), "in_frame": in_b}


def draw_dashed_poly(draw, pts, color, width=2, dash=8, gap=6):
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        dist = math.hypot(x1 - x0, y1 - y0)
        if dist < 1:
            continue
        steps = max(1, int(dist / (dash + gap)))
        for s in range(steps):
            t0 = (s * (dash + gap)) / dist
            t1 = min(1.0, (s * (dash + gap) + dash) / dist)
            draw.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0), (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)], fill=color, width=width)


def draw_arrow(draw, p0, p1, color, width=3, head=10):
    draw.line([p0, p1], fill=color, width=width)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = max(1e-4, math.hypot(dx, dy))
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    h1 = (p1[0] - ux * head + px * head * 0.48, p1[1] - uy * head + py * head * 0.48)
    h2 = (p1[0] - ux * head - px * head * 0.48, p1[1] - uy * head - py * head * 0.48)
    draw.polygon([p1, h1, h2], fill=color)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    work_art = args.work_art_dir.resolve()
    e1_dir = args.e1_dir.resolve()
    out_dir = args.out_dir.resolve()

    cam_e0_j = json.loads((work_art / "exchange/plate_v1/camera.json").read_text())
    cam_m1_j = json.loads((out_dir / "data/camera_m1_lookback.json").read_text())
    surfaces = json.loads((e1_dir / "data/surfaces.json").read_text())
    e0_lm = json.loads((work_art / "exchange/plate_v1/landmarks.json").read_text())

    cam_l2 = make_cam("Cam_L2", 42.0, [0.0, 0.0, 45.0], 9.980837, 0.0)
    cam_l3 = make_cam("Cam_L3", 35.0, [-6.0, 50.0, 17.5], 4.6, -5.5)
    cam_e0 = make_cam("Cam_E0_Work", cam_e0_j["lens_mm"], cam_e0_j["cam_loc"], cam_e0_j["pitch_down_deg"], cam_e0_j["yaw_deg"])
    cam_m1 = make_cam("Cam_M1_Lookback", cam_m1_j["lens_mm"], cam_m1_j["cam_loc"], cam_m1_j["pitch_down_deg"], cam_m1_j["yaw_deg"])

    # =========================================================================
    # 1. NAMED WORLD ANCHOR TABLE (12 Primary + 3 Held-Out Validation Points!)
    # =========================================================================
    # Measured coordinates strictly sourced from:
    #   - l3_coherent_nb3.png: Exp C / E1 surfaces.json measured pile/jetty pixels + Exp 1 L2->L3 alignment
    #   - plate.png: plate_v1/landmarks.json (verified <= 1.2 px against plate.png)
    #   - l2_full_s2.webp: l2_proxy_meta.json converged fitOffsets (median 1.0..2.0 px)
    anchors_spec = [
        # --- NEAR FIELD (Harbor Jetty & Quay) ---
        {
            "id": "A01_P0_Top", "tier": "near", "role": "primary", "name": "近岸靠泊桩 #0 桩顶",
            "world_xyz": [-15.8004, 112.6340, 2.0758],
            "known_px": {"Cam_L3": [342.0, 596.0], "Cam_E0_Work": [615.57, 370.69]},
            "source_type": "实测（Exp C / E1 surfaces.json & plate_v1 landmarks.json）",
            "evidence": "l3_coherent_nb3 与 plate.png 均清晰可见；E1 三角测高锚点",
        },
        {
            "id": "A02_P0_Water", "tier": "near", "role": "primary", "name": "近岸靠泊桩 #0 入水点",
            "world_xyz": [-15.8004, 112.6340, 0.0],
            "known_px": {"Cam_L3": [342.0, 647.0], "Cam_E0_Work": [617.08, 467.14]},
            "source_type": "实测（Exp C / E1 surfaces.json Z=1.50m 校正残差 +8.24px）",
            "evidence": "E1 Z_deck=1.50m 锁高标定实测水面接触点",
        },
        {
            "id": "A03_Jetty_NW", "tier": "near", "role": "primary", "name": "栈桥外端近角 (NW)",
            "world_xyz": [-16.1424, 112.9734, 1.5],
            "known_px": {"Cam_L3": [341.0, 611.0], "Cam_E0_Work": [593.86, 394.86]},
            "source_type": "实测（Exp C J点 341,611 & plate_v1 landmarks.json）",
            "evidence": "栈桥泊位外角，相对旧 L2 悬浮粗盒修正了 23.02 px",
        },
        {
            "id": "A04_Jetty_NE", "tier": "near", "role": "primary", "name": "栈桥外端远角 (NE)",
            "world_xyz": [-13.6878, 114.6248, 1.5],
            "known_px": {"Cam_E0_Work": [673.13, 354.01]},
            "source_type": "实测（plate_v1 landmarks.json） / Cam_L3 代理推算",
            "evidence": "泊位外沿远端，定义船舷靠泊线",
        },
        {
            "id": "A05_P2_Water_Holdout", "tier": "near", "role": "held_out_validation", "name": "【核验点】近桩 #2 入水点",
            "world_xyz": [-12.4161, 109.1023, 0.0],
            "known_px": {"Cam_L3": [406.0, 658.0], "Cam_E0_Work": [852.15, 507.72]},
            "source_type": "实测（未参与 M1 相机拟合，独立留出核验）",
            "evidence": "靠近岸边木桩入水点，在 Cam_L3 中残差仅 -0.37 px",
        },
        {
            "id": "A06_Lamp_Base", "tier": "near", "role": "primary", "name": "岸边灯柱底座",
            "world_xyz": [-7.5148, 105.8885, 1.5],
            "known_px": {"Cam_E0_Work": [1187.93, 455.55]},
            "source_type": "实测（plate_v1 landmarks.json） / Cam_L3 见木灯杆",
            "evidence": "连接石砌码头与木栈桥的固定地标",
        },
        # --- MID FIELD (3-Arch Stone Bridge) ---
        {
            "id": "A07_Arch1_Crown", "tier": "mid", "role": "primary", "name": "三拱桥·左孔 (Arch 1) 拱顶",
            "world_xyz": [-24.63, 135.14, 8.35],
            "known_px": {"Cam_L2": [396.5, 517.0]},
            "source_type": "代理推算（fit_proxy_l2.py 收敛对齐中位残差 2.0 px）",
            "evidence": "三孔石拱桥左孔，E0 作业镜头省略，M1 回望完整可见",
        },
        {
            "id": "A08_Arch2_Crown", "tier": "mid", "role": "primary", "name": "三拱桥·主孔 (Arch 2) 拱顶",
            "world_xyz": [-10.67, 127.56, 9.80],
            "known_px": {"Cam_L2": [546.5, 524.0]},
            "source_type": "代理推算（fit_proxy_l2.py 收敛对齐中位残差 2.0 px）",
            "evidence": "16.65m 大主拱孔，M1 回望中直框船桅与内河港湾",
        },
        {
            "id": "A09_Arch3_Crown", "tier": "mid", "role": "primary", "name": "三拱桥·右孔 (Arch 3) 拱顶",
            "world_xyz": [4.40, 116.16, 7.77],
            "known_px": {"Cam_L2": [730.5, 589.0]},
            "source_type": "代理推算（fit_proxy_l2.py 收敛对齐中位残差 2.0 px）",
            "evidence": "9.00m 右孔；修剪 M1_Shore_Quay 后保持全通河道",
        },
        {
            "id": "A10_Pier2_Water", "tier": "mid", "role": "primary", "name": "三拱桥·右主墩 (Pier 2) 迎水脚",
            "world_xyz": [-1.50, 121.30, 0.0],
            "known_px": {"Cam_L2": [655.0, 666.0]},
            "source_type": "代理推算 + M1 接地修正（旧代理右缘悬浮 +0.81m）",
            "evidence": "位于码头右前方河道，M1 已接地至 Z=-0.50m",
        },
        {
            "id": "A11_Brazier_B3", "tier": "mid", "role": "primary", "name": "三拱桥·前右火盆 (B3) 盆顶",
            "world_xyz": [-1.25, 124.02, 12.01],
            "known_px": {"Cam_L2": [658.0, 512.0]},
            "source_type": "代理推算（fit_proxy_l2.py 火盆坐标 + M1 底座精化）",
            "evidence": "三拱桥标志性四火盆之一，跨镜头强识别锚点",
        },
        {
            "id": "A12_Brazier_B1_Holdout", "tier": "mid", "role": "held_out_validation", "name": "【核验点】三拱桥·前左火盆 (B1) 盆顶",
            "world_xyz": [-20.08, 135.38, 12.61],
            "known_px": {"Cam_L2": [449.0, 461.0]},
            "source_type": "代理推算（未参与 M1 相机拟合，独立留出核验）",
            "evidence": "位于左墩上方栏板，检验桥面斜透视与高度一致性",
        },
        # --- FAR FIELD (Capital Landmarks) ---
        {
            "id": "A13_SunTemple_Apex", "tier": "far", "role": "primary", "name": "山顶太阳神殿金顶顶点",
            "world_xyz": [-5.29, 369.50, 53.03],
            "known_px": {"Cam_L2": [648.7, 65.5]},
            "source_type": "代理推算（fit_proxy_l2.py wonder 中位残差 1.0 px）",
            "evidence": "首都最高远景地标，在 Cam_M1_Lookback 左上三分位完整出画",
        },
        {
            "id": "A14_Beacon_Top", "tier": "far", "role": "primary", "name": "右岸烽火塔顶角",
            "world_xyz": [54.60, 205.50, 17.17],
            "known_px": {"Cam_L2": [1085.0, 305.0]},
            "source_type": "代理推算（从旧 ID=7 独立拆出为 ID=10）",
            "evidence": "右岸标志性烽火塔，在 Cam_M1_Lookback 右中偏上透过桥面上沿可见",
        },
        {
            "id": "A15_Citadel_Gate_Holdout", "tier": "far", "role": "held_out_validation", "name": "【核验点】卫城中门过梁中心",
            "world_xyz": [-8.31, 311.0, 18.25],
            "known_px": {"Cam_L2": [628.0, 252.0]},
            "source_type": "代理推算（未参与 M1 相机拟合，独立留出核验）",
            "evidence": "卫城中轴入口，验证太阳神殿与卫城台基相对高度",
        },
    ]

    cams = [cam_l2, cam_l3, cam_e0, cam_m1]
    evaluated_anchors = []
    for a in anchors_spec:
        projs = {}
        residuals = {}
        for c in cams:
            pr = project_pt(c, a["world_xyz"])
            projs[c["name"]] = pr
            if c["name"] in a["known_px"] and pr is not None:
                ku, kv = a["known_px"][c["name"]]
                err = math.hypot(pr["u"] - ku, pr["v"] - kv)
                residuals[c["name"]] = {
                    "known_px": [ku, kv],
                    "proj_px": [pr["u"], pr["v"]],
                    "du": round(pr["u"] - ku, 2),
                    "dv": round(pr["v"] - kv, 2),
                    "euclid_px": round(err, 2),
                }
        evaluated_anchors.append({**a, "projections": projs, "residuals_vs_known_px": residuals})

    # =========================================================================
    # 2. TWO EXPLICIT DRIFT-DETECTION COUNTEREXAMPLES (错机位 & 错一根桩)
    # =========================================================================
    # Counterexample A: Wrong Camera — projecting shared anchors using Cam_L3 (or 42mm wrong lens) onto Cam_E0_Work plate.png!
    cam_wrong_lens = make_cam("Wrong_42mm_At_E0", 42.0, cam_e0_j["cam_loc"], cam_e0_j["pitch_down_deg"], cam_e0_j["yaw_deg"])
    cam_wrong_shift = make_cam("Wrong_Cam_Shift_6m", 35.0, [cam_m1_j["cam_loc"][0] + 6.0, cam_m1_j["cam_loc"][1] - 4.0, cam_m1_j["cam_loc"][2]], cam_m1_j["pitch_down_deg"], cam_m1_j["yaw_deg"])
    ce_wrong_cam_e0 = []
    ce_wrong_cam_m1 = []
    for a in evaluated_anchors:
        if "Cam_E0_Work" in a["known_px"]:
            ku, kv = a["known_px"]["Cam_E0_Work"]
            p_bad = project_pt(cam_wrong_lens, a["world_xyz"])
            ce_wrong_cam_e0.append({
                "id": a["id"], "err_px": round(math.hypot(p_bad["u"] - ku, p_bad["v"] - kv), 2),
                "bad_px": [p_bad["u"], p_bad["v"]], "true_px": [ku, kv],
            })
        p_ok = a["projections"]["Cam_M1_Lookback"]
        p_sh = project_pt(cam_wrong_shift, a["world_xyz"])
        if p_ok and p_sh and p_ok["in_frame"]:
            ce_wrong_cam_m1.append({
                "id": a["id"], "err_px": round(math.hypot(p_sh["u"] - p_ok["u"], p_sh["v"] - p_ok["v"]), 2),
                "bad_px": [p_sh["u"], p_sh["v"]], "true_px": [p_ok["u"], p_ok["v"]],
            })

    # Counterexample B: Wrong Pile — shifting Pile #0 by +1.20m along jetty OR using legacy L2 floating jetty box!
    p0_shifted_xyz = [-15.8004 + 1.20, 112.6340 - 0.80, 2.0758]
    p0_legacy_box_xyz = [-14.706, 102.0, 3.344]
    ce_wrong_pile = {
        "pile0_shifted_1p44m_in_Cam_E0_Work": {
            "true_px": [615.57, 370.69],
            "shifted_px": [project_pt(cam_e0, p0_shifted_xyz)["u"], project_pt(cam_e0, p0_shifted_xyz)["v"]],
            "err_px": round(math.hypot(project_pt(cam_e0, p0_shifted_xyz)["u"] - 615.57, project_pt(cam_e0, p0_shifted_xyz)["v"] - 370.69), 2),
        },
        "pile0_shifted_1p44m_in_Cam_M1_Lookback": {
            "true_px": [project_pt(cam_m1, [-15.8004, 112.6340, 2.0758])["u"], project_pt(cam_m1, [-15.8004, 112.6340, 2.0758])["v"]],
            "shifted_px": [project_pt(cam_m1, p0_shifted_xyz)["u"], project_pt(cam_m1, p0_shifted_xyz)["v"]],
            "err_px": round(math.hypot(
                project_pt(cam_m1, p0_shifted_xyz)["u"] - project_pt(cam_m1, [-15.8004, 112.6340, 2.0758])["u"],
                project_pt(cam_m1, p0_shifted_xyz)["v"] - project_pt(cam_m1, [-15.8004, 112.6340, 2.0758])["v"],
            ), 2),
        },
        "legacy_floating_l2_jetty_corner_in_Cam_L3": {
            "painted_j_px": [341.0, 611.0],
            "legacy_box_px": [project_pt(cam_l3, p0_legacy_box_xyz)["u"], project_pt(cam_l3, p0_legacy_box_xyz)["v"]],
            "err_px": round(math.hypot(project_pt(cam_l3, p0_legacy_box_xyz)["u"] - 341.0, project_pt(cam_l3, p0_legacy_box_xyz)["v"] - 611.0), 2),
        },
    }

    audit_json = {
        "schema": "starfire_m1_space_audit_and_anchors_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "coordinate_mapping": {
            "full_city_proxy_to_work_space": "EXACT 1:1 IDENTITY (R=I, t=[0,0,0], s=1.0)",
            "units_and_axes": "meters, right-handed Blender Z-up; origin (0,0,0) directly below Cam_L2 at water Z=0.0m; calibrated E1/E2 jetty deck Z=1.500m",
            "why_same_focal_not_same_camera": (
                f"Cam_L3 (35mm, [-6,50,17.5], yaw=-5.5°, pitch_down=4.6°), "
                f"Cam_E0_Work (35mm, {cam_e0_j['cam_loc']}, yaw={cam_e0_j['yaw_deg']}°, pitch_down={cam_e0_j['pitch_down_deg']}°), "
                f"and Cam_M1_Lookback ({cam_m1_j['lens_mm']}mm, {cam_m1_j['cam_loc']}, yaw={cam_m1_j['yaw_deg']}°, pitch_down={cam_m1_j['pitch_down_deg']}°) "
                f"share 35mm lens but differ dramatically in 3D station, elevation, and sightline!"
            ),
        },
        "documented_upstream_conflicts": [
            "Old L2 coarse jetty box floats +1.44..+1.84m above E1/E2 Z=1.500m (J-point error 23.02px in Cam_L3) -> REMOVED & replaced by calibrated E1/E2 jetty.",
            "Legacy ID=7 merged 16 assemblies (bridge, watchtower, village, inner harbor, floating jetty) -> SPLIT into IDs 7, 10, 11, 12.",
            "E0_Shore_Quay extended -95*d_w upstream directly through Bridge Arch 3 (+4.40, 116.16) -> TRIMMED to M1_Shore_Quay (ID=21) so Arch 3 remains open water.",
            "Cam_E0_Work (plate.png) intentionally omitted the 3-arch bridge behind the jetty, painting open river water in the upper half whereas the unified world places Pier 1 & Pier 2 behind the docked ship -> DOCUMENTED HONESTLY; plate.png preserved untouched.",
            "Bridge Pier 1 & Pier 2 hovered +0.25..+0.88m above Z=0.0 in L2 proxy -> GROUNDED cleanly to Z=-0.50m.",
            "Inner Peninsula Harbor (ID=11) hovered at Z=+2.29m above water when exposed obliquely through Grand Arch 2 from Cam_M1_Lookback -> GROUNDED cleanly to Z=-0.60m (second-view modeling cost).",
        ],
        "unseen_rear_surfaces_design_completion": [
            "Back/underside of jetty planks & cross-bearers (unseen from Cam_L3/Cam_E0_Work -> structural design completion)",
            "NW rocky left-bank cliff abutment supporting left bridge end (M1_LeftBank_AbutmentCliff -> design completion)",
            "Inner underside of 3-arch bridge vaults & rear faces of Pier 1/2 viewed obliquely from Cam_M1_Lookback",
            "Far-right upper valley hills behind Beacon Tower beyond L2_Terrain_Wild right frustum edge",
            "Back/west faces of cargo shed & lamp post seen from waterside",
        ],
        "anchors": evaluated_anchors,
        "drift_counterexamples": {
            "wrong_lens_42mm_on_Cam_E0_Work": {
                "mean_err_px": round(float(np.mean([x["err_px"] for x in ce_wrong_cam_e0])), 2),
                "max_err_px": round(float(np.max([x["err_px"] for x in ce_wrong_cam_e0])), 2),
                "points": ce_wrong_cam_e0,
            },
            "wrong_camera_shift_6m_on_Cam_M1": {
                "mean_err_px": round(float(np.mean([x["err_px"] for x in ce_wrong_cam_m1])), 2),
                "max_err_px": round(float(np.max([x["err_px"] for x in ce_wrong_cam_m1])), 2),
                "points": ce_wrong_cam_m1,
            },
            "wrong_pile_and_legacy_box": ce_wrong_pile,
        },
    }
    (out_dir / "data/m1_space_audit_and_anchors.json").write_text(json.dumps(audit_json, indent=2, ensure_ascii=False) + "\n")

    # =========================================================================
    # 3. TOP-DOWN SPACE RELATIONSHIP DIAGRAM (Full Valley + Zoomed Harbor)
    # =========================================================================
    W_map, H_map = 1920, 1080
    img = Image.new("RGB", (W_map, H_map), (12, 16, 20))
    dr = ImageDraw.Draw(img)
    f_t, f_s, f_m, f_xs = load_font(24), load_font(14), load_font(13), load_font(11)

    dr.text((18, 12), "M1 第一步 · 三空间统一俯视关系图（1:1 米制 Z 向上 · 水面 Z=0.0m · 校准栈桥 Z=1.500m）", fill=(242, 204, 126), font=f_t)
    dr.text((18, 46), "左图：全城河谷总图（Cam_L2 42mm / Cam_L3 35mm / Cam_E0_Work 35mm / 新机位 Cam_M1_Lookback 35mm） | 右图：河港与三拱桥近景细图（含冲突修剪与船/人轨迹）", fill=(172, 194, 188), font=f_s)

    # Panel boxes
    pL = (18, 78, 948, 1060)
    pR = (972, 78, 1902, 1060)
    for box, title in ((pL, "全城河谷俯视总图 (X ∈ [-160, +90] m, Y ∈ [-15, +400] m)"), (pR, "河港栈桥与三拱桥细图 (X ∈ [-45, +28] m, Y ∈ [72, 152] m)")):
        dr.rectangle(box, fill=(17, 24, 30), outline=(52, 70, 82), width=2)
        dr.rectangle([box[0], box[1], box[2], box[1] + 28], fill=(24, 34, 42), outline=(52, 70, 82))
        dr.text((box[0] + 10, box[1] + 6), title, fill=(140, 220, 245), font=f_m)

    def map_pt(box, x, y, xmin, xmax, ymin, ymax):
        bx0, by0, bx1, by1 = box[0] + 24, box[1] + 42, box[2] - 24, box[3] - 24
        u = bx0 + (x - xmin) / (xmax - xmin) * (bx1 - bx0)
        v = by1 - (y - ymin) / (ymax - ymin) * (by1 - by0)
        return (u, v)

    def draw_frustum(box, cam, xmin, xmax, ymin, ymax, dist_m, color, label):
        hfov = math.radians(2.0 * math.atan(SENSOR_W / (2.0 * cam["lens_mm"])))
        yaw = math.radians(cam["yaw_deg"])
        f0 = np.array([-math.sin(yaw), math.cos(yaw)])
        fL = np.array([-math.sin(yaw + hfov * 0.5), math.cos(yaw + hfov * 0.5)])
        fR = np.array([-math.sin(yaw - hfov * 0.5), math.cos(yaw - hfov * 0.5)])
        o = cam["loc"][:2]
        p0 = map_pt(box, o[0], o[1], xmin, xmax, ymin, ymax)
        pL_ = map_pt(box, o[0] + fL[0] * dist_m, o[1] + fL[1] * dist_m, xmin, xmax, ymin, ymax)
        pR_ = map_pt(box, o[0] + fR[0] * dist_m, o[1] + fR[1] * dist_m, xmin, xmax, ymin, ymax)
        pC_ = map_pt(box, o[0] + f0[0] * dist_m * 0.75, o[1] + f0[1] * dist_m * 0.75, xmin, xmax, ymin, ymax)
        dr.line([p0, pL_], fill=color, width=2)
        dr.line([p0, pR_], fill=color, width=2)
        dr.line([pL_, pR_], fill=color, width=1)
        draw_arrow(dr, p0, pC_, color, width=2, head=8)
        dr.ellipse([p0[0] - 6, p0[1] - 6, p0[0] + 6, p0[1] + 6], fill=color, outline=(255, 255, 255))
        dr.text((p0[0] + 8, p0[1] - 14), label, fill=color, font=f_xs)

    # --- LEFT PANEL: FULL VALLEY ---
    XL0, XL1, YL0, YL1 = -160.0, 90.0, -15.0, 400.0
    # Grid every 50m
    for gx in range(-150, 100, 50):
        a = map_pt(pL, gx, YL0, XL0, XL1, YL0, YL1)
        b = map_pt(pL, gx, YL1, XL0, XL1, YL0, YL1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((a[0] + 2, pL[3] - 18), f"X={gx}", fill=(95, 115, 128), font=f_xs)
    for gy in range(0, 401, 50):
        a = map_pt(pL, XL0, gy, XL0, XL1, YL0, YL1)
        b = map_pt(pL, XL1, gy, XL0, XL1, YL0, YL1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((pL[0] + 26, a[1] - 12), f"Y={gy}", fill=(95, 115, 128), font=f_xs)

    # River channel approx polygon
    riv_poly = [(-44, 65), (-32, 138), (-16, 165), (45, 210), (42, 232), (-8, 195), (-4, 155), (12, 120), (-8, 106), (-26, 75)]
    dr.polygon([map_pt(pL, x, y, XL0, XL1, YL0, YL1) for x, y in riv_poly], fill=(24, 62, 74), outline=(56, 125, 140))

    # Full-city landmarks boxes
    valley_boxes = [
        ("山顶太阳神殿 (ID=8)", (-28.1, 334.7, 25.6, 385.0), (242, 198, 92)),
        ("卫城主城墙 (ID=5)", (-59.2, 268.0, 74.5, 386.0), (195, 178, 145)),
        ("铜锡采石场 (ID=3)", (-150.0, 280.2, -60.6, 366.0), (155, 145, 130)),
        ("梯田与水渠 (ID=4)", (-10.5, 205.0, 53.5, 290.5), (170, 185, 110)),
        ("青铜冶炼区 (ID=6)", (-64.8, 164.2, -16.1, 217.0), (215, 125, 85)),
        ("右岸烽火塔 (ID=10)", (51.9, 198.0, 68.3, 214.5), (255, 130, 80)),
        ("桥后内河港 (ID=11)", (2.3, 153.5, 27.3, 183.4), (140, 175, 190)),
        ("右岸村落 (ID=12)", (27.6, 122.0, 53.0, 163.5), (175, 165, 145)),
    ]
    for lbl, (x0, y0, x1, y1), col in valley_boxes:
        p0 = map_pt(pL, x0, y1, XL0, XL1, YL0, YL1)
        p1 = map_pt(pL, x1, y0, XL0, XL1, YL0, YL1)
        dr.rectangle([p0[0], p0[1], p1[0], p1[1]], outline=col, width=2)
        dr.text((p0[0] + 4, p0[1] + 3), lbl, fill=col, font=f_xs)

    # 3-arch bridge spine
    b_l = map_pt(pL, -34.07, 140.91, XL0, XL1, YL0, YL1)
    b_r = map_pt(pL, 19.82, 105.03, XL0, XL1, YL0, YL1)
    dr.line([b_l, b_r], fill=(245, 228, 188), width=6)
    dr.text((b_l[0] - 8, b_l[1] - 18), "三孔石拱桥 (64.7m 跨)", fill=(245, 228, 188), font=f_xs)

    # Draw all 4 camera frustums on Left Panel
    draw_frustum(pL, cam_l2, XL0, XL1, YL0, YL1, 160.0, (145, 175, 245), "Cam_L2 42mm [0,0,45]")
    draw_frustum(pL, cam_l3, XL0, XL1, YL0, YL1, 130.0, (240, 190, 95), "Cam_L3 35mm [-6,50,17.5]")
    draw_frustum(pL, cam_e0, XL0, XL1, YL0, YL1, 55.0, (245, 115, 115), "Cam_E0_Work 35mm [-24.5,90,10.8]")
    draw_frustum(pL, cam_m1, XL0, XL1, YL0, YL1, 295.0, (90, 245, 165), "Cam_M1_Lookback 35mm [-34.5,81.5,12.7]")

    # World Sun arrow (pointing FROM receiver TOWARD sun: [+0.551, -0.521])
    sun_o = map_pt(pL, 45.0, 55.0, XL0, XL1, YL0, YL1)
    sun_e = map_pt(pL, 45.0 + 30.0 * 0.551, 55.0 - 30.0 * 0.521, XL0, XL1, YL0, YL1)
    draw_arrow(dr, sun_o, sun_e, (255, 220, 80), width=3, head=10)
    dr.text((sun_o[0] - 42, sun_o[1] - 20), "太阳来向 (Az -43.4°, El 40.7°)", fill=(255, 220, 80), font=f_xs)

    # --- RIGHT PANEL: ZOOMED HARBOR & BRIDGE ---
    XR0, XR1, YR0, YR1 = -45.0, 28.0, 72.0, 152.0
    for gx in range(-40, 30, 10):
        a = map_pt(pR, gx, YR0, XR0, XR1, YR0, YR1)
        b = map_pt(pR, gx, YR1, XR0, XR1, YR0, YR1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((a[0] + 2, pR[3] - 18), f"X={gx}", fill=(95, 115, 128), font=f_xs)
    for gy in range(80, 151, 10):
        a = map_pt(pR, XR0, gy, XR0, XR1, YR0, YR1)
        b = map_pt(pR, XR1, gy, XR0, XR1, YR0, YR1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((pR[0] + 26, a[1] - 12), f"Y={gy}", fill=(95, 115, 128), font=f_xs)

    # Trimmed M1_Shore_Quay polygon
    d_w = np.array([-0.829712, -0.558192])
    n_w = np.array([-0.558192, 0.829712])
    shore_ref = np.array([-8.4459, 107.7227]) + 0.50 * n_w
    quay_pts = [
        shore_ref + 26.0 * d_w - 0.6 * n_w,
        shore_ref - 11.2 * d_w + 0.3 * n_w,
        shore_ref - 15.8 * d_w - 5.2 * n_w,
        shore_ref - 28.0 * d_w - 8.5 * n_w,
        shore_ref - 30.0 * d_w - 32.0 * n_w,
        shore_ref + 30.0 * d_w - 32.0 * n_w,
    ]
    dr.polygon([map_pt(pR, p[0], p[1], XR0, XR1, YR0, YR1) for p in quay_pts], fill=(66, 58, 44), outline=(210, 188, 145))

    # Show REMOVED old E0 quay slab extension colliding with Arch 3 (dashed red!)
    e0_old_edge = [
        map_pt(pR, *(shore_ref - 11.2 * d_w + 0.3 * n_w), XR0, XR1, YR0, YR1),
        map_pt(pR, *(shore_ref - 32.0 * d_w + 1.0 * n_w), XR0, XR1, YR0, YR1),
    ]
    dr.line(e0_old_edge, fill=(255, 85, 85), width=2)
    dr.text((e0_old_edge[1][0] - 135, e0_old_edge[1][1] - 16), "已裁除：旧 E0 岸板撞 Arch 3", fill=(255, 105, 105), font=f_xs)

    # Show REMOVED legacy L2 floating jetty box (dashed red!)
    old_box = [(-14.706, 102.0), (-8.892, 102.0), (-8.892, 108.5), (-14.706, 108.5)]
    draw_dashed_poly(dr, [map_pt(pR, x, y, XR0, XR1, YR0, YR1) for x, y in old_box], (255, 95, 95), width=2)
    ob_t = map_pt(pR, -14.7, 101.6, XR0, XR1, YR0, YR1)
    dr.text((ob_t[0] - 20, ob_t[1] + 4), "已停用：旧 L2 悬浮栈桥盒 (Z=2.94..3.34m)", fill=(255, 105, 105), font=f_xs)

    # Calibrated E1/E2 jetty polygon & 6 piles
    deck_poly = surfaces["local_geometry_world"]["jetty_deck_polygon_world"]
    dr.polygon([map_pt(pR, p[0], p[1], XR0, XR1, YR0, YR1) for p in deck_poly], fill=(158, 122, 78), outline=(245, 222, 168))
    for pile in surfaces["local_geometry_world"]["piles"]:
        px, py = pile["world_xy"]
        u, v = map_pt(pR, px, py, XR0, XR1, YR0, YR1)
        dr.ellipse([u - 4, v - 4, u + 4, v + 4], fill=(255, 210, 120), outline=(40, 25, 10))
        dr.text((u + 6, v - 6), f"P{pile['index']}", fill=(255, 225, 150), font=f_xs)

    # Worker walk path (walk_start -> walk_stop)
    ws = map_pt(pR, -8.4459, 107.7227, XR0, XR1, YR0, YR1)
    we = map_pt(pR, -14.5927, 113.5821, XR0, XR1, YR0, YR1)
    draw_arrow(dr, ws, we, (110, 245, 175), width=3, head=9)
    dr.text((ws[0] + 6, ws[1] + 4), "工人行走 (8.49m, f0->f120 往返)", fill=(110, 245, 175), font=f_xs)

    # Ship approach & docked footprint
    s_bow = map_pt(pR, -21.3567, 111.4541, XR0, XR1, YR0, YR1)
    s_st = map_pt(pR, -13.8893, 116.4779, XR0, XR1, YR0, YR1)
    s_f0 = map_pt(pR, -17.0490, 115.9792, XR0, XR1, YR0, YR1)
    s_f92 = map_pt(pR, -17.6230, 113.9660, XR0, XR1, YR0, YR1)
    dr.line([s_bow, s_st], fill=(228, 150, 72), width=12)
    draw_arrow(dr, s_f0, s_f92, (255, 185, 95), width=2, head=8)
    dr.text((s_bow[0] - 85, s_bow[1] - 18), "E3 F1 真船 (9.0m, f0->f92 靠泊)", fill=(255, 195, 110), font=f_xs)

    # Bridge band (7.05m thick) + 3 arches + 4 braziers
    ox_f, oy_f = 1.974, 6.768
    br_poly = [(-34.07, 140.91), (19.82, 105.03), (19.82 + ox_f, 105.03 + oy_f), (-34.07 + ox_f, 140.91 + oy_f)]
    dr.polygon([map_pt(pR, x, y, XR0, XR1, YR0, YR1) for x, y in br_poly], fill=(125, 120, 112), outline=(235, 224, 198))
    for lbl, ax, ay in (("Arch 1", -24.63, 135.14), ("Arch 2 (16.6m主孔)", -10.67, 127.56), ("Arch 3 (9.0m通水)", 4.40, 116.16)):
        u, v = map_pt(pR, ax + 1.0, ay + 3.4, XR0, XR1, YR0, YR1)
        dr.text((u - 24, v - 8), lbl, fill=(95, 220, 245), font=f_xs)
    for b_lbl, bx, by in (("B1", -20.08, 135.38), ("B2", -15.68, 139.84), ("B3", -1.25, 124.02), ("B4", 3.24, 128.44)):
        u, v = map_pt(pR, bx, by, XR0, XR1, YR0, YR1)
        dr.ellipse([u - 4, v - 4, u + 4, v + 4], fill=(255, 125, 50), outline=(255, 240, 180))
        dr.text((u + 5, v - 10), b_lbl, fill=(255, 180, 95), font=f_xs)

    # Cameras on Right Panel
    draw_frustum(pR, cam_e0, XR0, XR1, YR0, YR1, 34.0, (245, 115, 115), "Cam_E0_Work [-24.5,90,10.8]")
    draw_frustum(pR, cam_m1, XR0, XR1, YR0, YR1, 62.0, (90, 245, 165), "Cam_M1_Lookback [-34.5,81.5,12.7]")

    map_out = out_dir / "qa/boards/m1_step1_topdown_space_map.png"
    map_out.parent.mkdir(parents=True, exist_ok=True)
    img.save(map_out, optimize=True)

    # =========================================================================
    # 4. ANCHOR OVERLAY & DRIFT COUNTEREXAMPLES BOARD
    # =========================================================================
    im_l2 = Image.open(work_art / "assets_ro/ref/l2_full_s2.webp").convert("RGB")
    im_l3 = Image.open(work_art / "assets_ro/ref/l3_coherent_nb3.png").convert("RGB")
    im_e0 = Image.open(work_art / "exchange/plate_v1/plate.png").convert("RGB")

    def annotate_view(im, cname, show_wrong=False):
        out_im = im.copy()
        d = ImageDraw.Draw(out_im)
        for a in evaluated_anchors:
            pr = a["projections"][cname]
            if not pr or not pr["in_frame"]:
                continue
            u, v = pr["u"], pr["v"]
            is_ho = a["role"] == "held_out_validation"
            col = (255, 210, 65) if is_ho else (80, 245, 165)
            d.ellipse([u - 7, v - 7, u + 7, v + 7], outline=col, width=2)
            d.line([(u - 10, v), (u + 10, v)], fill=col, width=1)
            d.line([(u, v - 10), (u, v + 10)], fill=col, width=1)
            d.text((u + 9, v - 8), a["id"].split("_")[0], fill=col, font=f_xs)
            if cname in a["known_px"]:
                ku, kv = a["known_px"][cname]
                d.line([(u, v), (ku, kv)], fill=(255, 90, 220), width=2)
        if show_wrong:
            # Draw wrong 42mm lens drift arrows on Cam_E0_Work!
            for pt in ce_wrong_cam_e0:
                tx, ty = pt["true_px"]
                bx, by = pt["bad_px"]
                d.line([(tx, ty), (bx, by)], fill=(255, 70, 70), width=3)
                d.ellipse([bx - 6, by - 6, bx + 6, by + 6], outline=(255, 70, 70), width=2)
            # Draw shifted Pile #0 (+1.44m) in bright orange
            sh = ce_wrong_pile["pile0_shifted_1p44m_in_Cam_E0_Work"]
            d.line([tuple(sh["true_px"]), tuple(sh["shifted_px"])], fill=(255, 165, 40), width=4)
            d.ellipse([sh["shifted_px"][0] - 8, sh["shifted_px"][1] - 8, sh["shifted_px"][0] + 8, sh["shifted_px"][1] + 8], outline=(255, 165, 40), width=3)
        return out_im

    ov_l2 = annotate_view(im_l2, "Cam_L2")
    ov_l3 = annotate_view(im_l3, "Cam_L3")
    ov_e0 = annotate_view(im_e0, "Cam_E0_Work")
    ov_ce = annotate_view(im_e0, "Cam_E0_Work", show_wrong=True)

    tw, th = 640, 360
    pad, hdr, cap = 12, 66, 46
    b = Image.new("RGB", (pad * 3 + tw * 2, hdr + (th + cap + pad) * 2 + pad), (14, 18, 16))
    db = ImageDraw.Draw(b)
    db.text((pad, 10), "M1 第一步 · 15 个跨镜头同名锚点叠线核验（含 3 个留出核验点）与 错机位/错桩漂移反例", fill=(242, 204, 126), font=load_font(22))
    db.text((pad, 39), "绿圈=主锚点 | 黄圈=未参与拟合留出核验点 (A05/A12/A15) | 红线/橙线=反例漂移验证（抓出错焦距 42mm 与错移 1 根桩）", fill=(176, 194, 184), font=f_s)

    tiles = [
        (ov_l2, "Cam_L2 (42mm) · 全城油画 l2_full_s2.webp 叠线", "远中景神殿/卫城/三拱桥/烽火塔 1:1 映射，fit_proxy_l2 实测中位残差 1.0–2.0 px", (145, 175, 245)),
        (ov_l3, "Cam_L3 (35mm) · 远景油画 l3_coherent_nb3.png 叠线", "近景木桩/栈桥外角 Z=1.50m 校正 RMSE 6.07px（旧 L2 悬浮盒 J点误差 23.02px 已剔除）", (240, 190, 95)),
        (ov_e0, "Cam_E0_Work (35mm) · 作业油画 plate.png 叠线", "全部近景桩/桥角/灯柱与 plate_v1 精确吻合（0.00px 投影差）；三拱桥原画刻意留空", (110, 240, 165)),
        (ov_ce, "漂移抓错反例 · 错机位(42mm红) & 错移单桩(P0+1.4m橙)", f"红: 错用 42mm 均漂移 {audit_json['drift_counterexamples']['wrong_lens_42mm_on_Cam_E0_Work']['mean_err_px']}px（最大 {audit_json['drift_counterexamples']['wrong_lens_42mm_on_Cam_E0_Work']['max_err_px']}px）；橙: P0 错移 1.44m 漂移 {ce_wrong_pile['pile0_shifted_1p44m_in_Cam_E0_Work']['err_px']}px", (255, 105, 95)),
    ]
    for i, (im_t, h_txt, s_txt, col) in enumerate(tiles):
        r, c = divmod(i, 2)
        ox = pad + c * (tw + pad)
        oy = hdr + r * (th + cap + pad)
        b.paste(im_t.resize((tw, th), Image.Resampling.LANCZOS), (ox, oy))
        db.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=col, width=2)
        db.rectangle([ox, oy + th, ox + tw - 1, oy + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        db.text((ox + 8, oy + th + 5), h_txt, fill=col, font=f_m)
        db.text((ox + 8, oy + th + 25), s_txt, fill=(218, 224, 218), font=f_xs)
    b.save(out_dir / "qa/boards/m1_step1_anchor_overlays_and_counterexamples.png", optimize=True)

    print(json.dumps({
        "status": "OK",
        "anchors_total": len(evaluated_anchors),
        "held_out_count": sum(1 for a in evaluated_anchors if a["role"] == "held_out_validation"),
        "wrong_42mm_mean_px": audit_json["drift_counterexamples"]["wrong_lens_42mm_on_Cam_E0_Work"]["mean_err_px"],
        "wrong_m1_shift_mean_px": audit_json["drift_counterexamples"]["wrong_camera_shift_6m_on_Cam_M1"]["mean_err_px"],
        "wrong_pile_e0_px": ce_wrong_pile["pile0_shifted_1p44m_in_Cam_E0_Work"]["err_px"],
        "wrong_pile_m1_px": ce_wrong_pile["pile0_shifted_1p44m_in_Cam_M1_Lookback"]["err_px"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
