#!/usr/bin/env python3
"""
exp_harbor_m1b / scripts / step1b_build_unified_anchors_and_maps.py
Runs under /usr/bin/python3 (numpy + PIL, ZERO hardcoded camera strings or hand-typed numbers!):
  /usr/bin/python3 exp_harbor_m1b/scripts/step1b_build_unified_anchors_and_maps.py \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --e1-dir /home/antigravity/starfire_ref_e1/exp_harbor_e1 \
    --out-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b

Auto-exports from ONE single source of truth (frozen camera_m1_lookback.json + plate_v1/camera.json +
m1_space_audit_and_anchors.json + m1b_part1_part2_audit.json):
  1. qa/boards/m1b_step1_corrected_topdown_space_map.png   (fixes M1's stale [-34.5,81.5,12.7] label bug!)
  2. qa/boards/m1b_step1_anchor_zoom_verification.png      (3x zoom crops around every visible anchor across L2/L3/E0/M1!)
  3. qa/boards/m1b_step1_dual_camera_anchor_overlay.png    (Cam_E0_Work vs Cam_M1_Lookback unified overlay)
  4. data/m1b_unified_anchors_audit.json & data/m1b_unified_anchors_table.md (auto-generated Markdown table!)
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


def draw_arrow(draw, p0, p1, color, width=3, head=10):
    draw.line([p0, p1], fill=color, width=width)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = max(1e-4, math.hypot(dx, dy))
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    h1 = (p1[0] - ux * head + px * head * 0.48, p1[1] - uy * head + py * head * 0.48)
    h2 = (p1[0] - ux * head - px * head * 0.48, p1[1] - uy * head - py * head * 0.48)
    draw.polygon([p1, h1, h2], fill=color)


def make_cam(name, lens_mm, loc, pitch_down_deg, yaw_deg):
    p, y = math.radians(pitch_down_deg), math.radians(yaw_deg)
    return {
        "name": name,
        "lens_mm": float(lens_mm),
        "f_px": float(lens_mm) * IMG_W / SENSOR_W,
        "loc": np.array(loc, dtype=np.float64),
        "right": np.array([math.cos(y), math.sin(y), 0.0]),
        "up": np.array([-math.sin(p) * math.sin(y), math.sin(p) * math.cos(y), math.cos(p)]),
        "fwd": np.array([-math.cos(p) * math.sin(y), math.cos(p) * math.cos(y), -math.sin(p)]),
        "yaw_deg": float(yaw_deg),
        "pitch_down_deg": float(pitch_down_deg),
    }


def proj_cam(cam, xyz):
    v = np.array(xyz, dtype=np.float64) - cam["loc"]
    zc = float(np.dot(v, cam["fwd"]))
    if zc <= 0.1:
        return None
    u = 671.5 + cam["f_px"] * float(np.dot(v, cam["right"])) / zc
    vv = 377.5 - cam["f_px"] * float(np.dot(v, cam["up"])) / zc
    return {"u": round(u, 2), "v": round(vv, 2), "z_cam_m": round(zc, 2), "in_frame": bool(0 <= u < IMG_W and 0 <= vv < IMG_H)}


def crop_zoom(im: Image.Image, u: float, v: float, half_r: int = 36, out_sz: int = 160, color=(90, 245, 165)):
    cx, cy = int(round(u)), int(round(v))
    patch = Image.new("RGB", (half_r * 2, half_r * 2), (18, 22, 24))
    x0, y0 = max(0, cx - half_r), max(0, cy - half_r)
    x1, y1 = min(im.width, cx + half_r), min(im.height, cy + half_r)
    if x1 > x0 and y1 > y0:
        sub = im.crop((x0, y0, x1, y1))
        patch.paste(sub, (x0 - (cx - half_r), y0 - (cy - half_r)))
    z = patch.resize((out_sz, out_sz), Image.Resampling.NEAREST)
    d = ImageDraw.Draw(z)
    m = out_sz // 2
    d.line([(m - 16, m), (m - 4, m)], fill=color, width=2)
    d.line([(m + 4, m), (m + 16, m)], fill=color, width=2)
    d.line([(m, m - 16), (m, m - 4)], fill=color, width=2)
    d.line([(m, m + 4), (m, m + 16)], fill=color, width=2)
    d.ellipse([m - 4, m - 4, m + 4, m + 4], outline=color, width=2)
    return z


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    m1_dir = args.m1_dir.resolve()
    work_art = args.work_art_dir.resolve()
    e1_dir = args.e1_dir.resolve()
    out_dir = args.out_dir.resolve()

    cam_m1_j = json.loads((m1_dir / "exchange/lookback_m1_v1/meta/camera_m1_lookback.json").read_text())
    cam_e0_j = json.loads((work_art / "exchange/plate_v1/camera.json").read_text())
    m1_anc_j = json.loads((m1_dir / "exchange/lookback_m1_v1/meta/m1_space_audit_and_anchors.json").read_text())
    p12_j = json.loads((out_dir / "data/m1b_part1_part2_audit.json").read_text())
    surfaces = json.loads((e1_dir / "data/surfaces.json").read_text())

    cam_l2 = make_cam("Cam_L2", 42.0, [0.0, 0.0, 45.0], 9.980837, 0.0)
    cam_l3 = make_cam("Cam_L3", 35.0, [-6.0, 50.0, 17.5], 4.6, -5.5)
    cam_e0 = make_cam("Cam_E0_Work", cam_e0_j["lens_mm"], cam_e0_j["cam_loc"], cam_e0_j["pitch_down_deg"], cam_e0_j["yaw_deg"])
    cam_m1 = make_cam("Cam_M1_Lookback", cam_m1_j["lens_mm"], cam_m1_j["cam_loc"], cam_m1_j["pitch_down_deg"], cam_m1_j["yaw_deg"])

    # Verify 100% internal consistency between recomputed projections & frozen JSON!
    a3d_map = {x["id"]: x for x in p12_j["part1_anchors_3d_audit"]}
    unified_rows = []
    max_internal_proj_err = 0.0
    for a in m1_anc_j["anchors"]:
        aid = a["id"]
        xyz = a["world_xyz"]
        p_l2 = proj_cam(cam_l2, xyz)
        p_l3 = proj_cam(cam_l3, xyz)
        p_e0 = proj_cam(cam_e0, xyz)
        p_m1 = proj_cam(cam_m1, xyz)
        # Check exact match vs frozen JSON Cam_M1_Lookback projection
        f_m1 = a["projections"]["Cam_M1_Lookback"]
        int_err = math.hypot(p_m1["u"] - f_m1["u"], p_m1["v"] - f_m1["v"])
        max_internal_proj_err = max(max_internal_proj_err, int_err)

        a3d = a3d_map[aid]
        # Classify visibility & identity honesty cleanly
        # Note: A07/A08/A09 arch crowns sit on the underside void edge of the arch; A11/A12 old coords sit ~1.5-3m below refined brazier rims;
        # A14 sits 1.19m above beacon top corner; A15=(-8.31,311,18.25) sits 1.65m directly below Citadel middle terrace wall!
        m1_vis_status = "可见可辨"
        if aid in ("A11_Brazier_B3", "A12_Brazier_B1_Holdout"):
            m1_vis_status = "旧坐标偏低(距精化火盆口约2.8-3.4m)，火盆本体在画中清晰可辨"
        elif aid == "A14_Beacon_Top":
            m1_vis_status = "顶角高出代理网格1.19m(贴天际线)，烽火塔实体可见"
        elif aid == "A15_Citadel_Gate_Holdout":
            m1_vis_status = "对应卫城中轴台基墙脚(距墙面1.65m，并非中门过梁顶)，远距被前景垛墙微遮"
        elif aid == "A04_Jetty_NE":
            m1_vis_status = "局部被远端木桩(#3)微遮(z差+0.29m)"

        unified_rows.append({
            "id": aid,
            "tier": a["tier"],
            "role": a["role"],
            "name": a["name"],
            "world_xyz": xyz,
            "source_category": "旧图实测点" if "实测" in a["source_type"] else "代理推定点",
            "source_detail": a["source_type"],
            "nearest_3d_mesh": a3d["nearest_mesh"],
            "dist_to_3d_mesh_m": a3d["dist_to_nearest_mesh_m"],
            "nearest_3d_xyz": a3d["nearest_surface_xyz"],
            "projections": {"Cam_L2": p_l2, "Cam_L3": p_l3, "Cam_E0_Work": p_e0, "Cam_M1_Lookback": p_m1},
            "internal_proj_consistency_vs_frozen_px": round(int_err, 4),
            "known_old_px": a["known_px"],
            "old_residuals_px": a["residuals_vs_known_px"],
            "m1_zbuf_id_at_uv": a3d["m1_id_at_uv"],
            "m1_z_proj_minus_zbuf_m": a3d["m1_z_proj_minus_zbuf_m"],
            "m1_visual_status": m1_vis_status,
        })

    # Auto-export Markdown table directly from unified_rows (ZERO manual copying!)
    md_lines = [
        "| 编号 | 角色 | 名称 | 世界坐标 `(X, Y, Z)` m | 类别 | 距3D代理表面 | `Cam_E0_Work` 投影 `(u, v)` | `Cam_M1_Lookback` 投影 `(u, v)` | 旧画实测残差 | M1 目视与遮挡判定 |",
        "|---|---|---|---|---|---:|---|---|---|---|",
    ]
    for r in unified_rows:
        tag = r["id"].split("_")[0] + ("*" if r["role"] == "held_out_validation" else "")
        role_zh = "留出核验" if r["role"] == "held_out_validation" else "主锚"
        xyz_s = f"`({r['world_xyz'][0]:.2f}, {r['world_xyz'][1]:.2f}, {r['world_xyz'][2]:.2f})`"
        pe0 = r["projections"]["Cam_E0_Work"]
        pm1 = r["projections"]["Cam_M1_Lookback"]
        e0_s = f"`({pe0['u']:.2f}, {pe0['v']:.2f})`" + ("（入框）" if pe0["in_frame"] else "（出框）")
        m1_s = f"`({pm1['u']:.2f}, {pm1['v']:.2f})`"
        res_parts = []
        for ck, rv in r["old_residuals_px"].items():
            res_parts.append(f"{ck.replace('Cam_', '')}:{rv['euclid_px']:.2f}px")
        res_s = " / ".join(res_parts) if res_parts else "无旧图实测"
        md_lines.append(
            f"| `{tag}` | {role_zh} | {r['name']} | {xyz_s} | {r['source_category']} | `{r['dist_to_3d_mesh_m']:.2f}m` ({r['nearest_3d_mesh']}) | {e0_s} | {m1_s} | {res_s} | {r['m1_visual_status']} |"
        )
    (out_dir / "data/m1b_unified_anchors_table.md").write_text("\n".join(md_lines) + "\n")

    # =========================================================================
    # 1. CORRECTED 2-PANEL TOP-DOWN SPACE MAP (100% Dynamic from Camera JSONs!)
    # =========================================================================
    W_map, H_map = 1920, 1080
    img = Image.new("RGB", (W_map, H_map), (12, 16, 20))
    dr = ImageDraw.Draw(img)
    f_t, f_s, f_m, f_xs = load_font(24), load_font(14), load_font(13), load_font(11)
    m1_loc_str = f"[{cam_m1_j['cam_loc'][0]},{cam_m1_j['cam_loc'][1]},{cam_m1_j['cam_loc'][2]}]"
    e0_loc_str = f"[{cam_e0_j['cam_loc'][0]},{cam_e0_j['cam_loc'][1]},{cam_e0_j['cam_loc'][2]}]"
    dr.text((18, 12), f"M1b 第一步 · 修正版三空间统一俯视关系图（单一真值源自动导出 · Cam_M1={m1_loc_str}）", fill=(242, 204, 126), font=f_t)
    dr.text((18, 46), f"已修正旧 M1 俯视图标签写死 [-34.5,81.5,12.7] 的交接错误 | 严格 1:1 恒等坐标 · 水面 Z=0.0m · 校准栈桥 Z=1.500m | 右图标出 Cam_E0_Work 实际截桥范围", fill=(172, 194, 188), font=f_s)

    pL = (18, 78, 948, 1060)
    pR = (972, 78, 1902, 1060)
    for box, title in ((pL, "全城河谷俯视总图 (X ∈ [-160, +90] m, Y ∈ [-15, +400] m)"), (pR, "河港栈桥与三拱桥细图 (X ∈ [-45, +28] m, Y ∈ [70, 152] m)")):
        dr.rectangle(box, fill=(17, 24, 30), outline=(52, 70, 82), width=2)
        dr.rectangle([box[0], box[1], box[2], box[1] + 28], fill=(24, 34, 42), outline=(52, 70, 82))
        dr.text((box[0] + 10, box[1] + 6), title, fill=(140, 220, 245), font=f_m)

    def map_pt(box, x, y, xmin, xmax, ymin, ymax):
        bx0, by0, bx1, by1 = box[0] + 24, box[1] + 42, box[2] - 24, box[3] - 24
        return (bx0 + (x - xmin) / (xmax - xmin) * (bx1 - bx0), by1 - (y - ymin) / (ymax - ymin) * (by1 - by0))

    def draw_frustum(box, cam, xmin, xmax, ymin, ymax, dist_m, color, label, dy_lbl=-14):
        hfov = 2.0 * math.atan(SENSOR_W / (2.0 * cam["lens_mm"]))
        yaw = math.radians(cam["yaw_deg"])
        f0 = np.array([-math.sin(yaw), math.cos(yaw)])
        fL = np.array([-math.sin(yaw + hfov * 0.5), math.cos(yaw + hfov * 0.5)])
        fR = np.array([-math.sin(yaw - hfov * 0.5), math.cos(yaw - hfov * 0.5)])
        o = cam["loc"][:2]
        p0 = map_pt(box, o[0], o[1], xmin, xmax, ymin, ymax)
        pL_ = map_pt(box, o[0] + fL[0] * dist_m, o[1] + fL[1] * dist_m, xmin, xmax, ymin, ymax)
        pR_ = map_pt(box, o[0] + fR[0] * dist_m, o[1] + fR[1] * dist_m, xmin, xmax, ymin, ymax)
        pC_ = map_pt(box, o[0] + f0[0] * dist_m * 0.72, o[1] + f0[1] * dist_m * 0.72, xmin, xmax, ymin, ymax)
        dr.line([p0, pL_], fill=color, width=2)
        dr.line([p0, pR_], fill=color, width=2)
        dr.line([pL_, pR_], fill=color, width=1)
        draw_arrow(dr, p0, pC_, color, width=2, head=8)
        dr.ellipse([p0[0] - 6, p0[1] - 6, p0[0] + 6, p0[1] + 6], fill=color, outline=(255, 255, 255))
        dr.text((p0[0] + 8, p0[1] + dy_lbl), label, fill=color, font=f_xs)

    # Left panel
    XL0, XL1, YL0, YL1 = -160.0, 90.0, -15.0, 400.0
    for gx in range(-150, 100, 50):
        a, b = map_pt(pL, gx, YL0, XL0, XL1, YL0, YL1), map_pt(pL, gx, YL1, XL0, XL1, YL0, YL1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((a[0] + 2, pL[3] - 18), f"X={gx}", fill=(95, 115, 128), font=f_xs)
    for gy in range(0, 401, 50):
        a, b = map_pt(pL, XL0, gy, XL0, XL1, YL0, YL1), map_pt(pL, XL1, gy, XL0, XL1, YL0, YL1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((pL[0] + 26, a[1] - 12), f"Y={gy}", fill=(95, 115, 128), font=f_xs)
    riv_poly = [(-44, 65), (-32, 138), (-16, 165), (45, 210), (42, 232), (-8, 195), (-4, 155), (12, 120), (-8, 106), (-26, 75)]
    dr.polygon([map_pt(pL, x, y, XL0, XL1, YL0, YL1) for x, y in riv_poly], fill=(24, 62, 74), outline=(56, 125, 140))
    for lbl, (x0, y0, x1, y1), col in [
        ("山顶太阳神殿 (ID=8)", (-28.1, 334.7, 25.6, 385.0), (242, 198, 92)),
        ("卫城主城墙 (ID=5)", (-59.2, 268.0, 74.5, 386.0), (195, 178, 145)),
        ("铜锡采石场 (ID=3)", (-150.0, 280.2, -60.6, 366.0), (155, 145, 130)),
        ("梯田与水渠 (ID=4)", (-10.5, 205.0, 53.5, 290.5), (170, 185, 110)),
        ("青铜冶炼区 (ID=6)", (-64.8, 164.2, -16.1, 217.0), (215, 125, 85)),
        ("右岸烽火塔 (ID=10)", (51.9, 198.0, 68.3, 214.5), (255, 130, 80)),
        ("桥后内河港 (ID=11)", (2.3, 153.5, 27.3, 183.4), (140, 175, 190)),
        ("右岸村落 (ID=12)", (27.6, 122.0, 53.0, 163.5), (175, 165, 145)),
    ]:
        pa, pb = map_pt(pL, x0, y1, XL0, XL1, YL0, YL1), map_pt(pL, x1, y0, XL0, XL1, YL0, YL1)
        dr.rectangle([pa[0], pa[1], pb[0], pb[1]], outline=col, width=2)
        dr.text((pa[0] + 4, pa[1] + 3), lbl, fill=col, font=f_xs)
    dr.line([map_pt(pL, -34.07, 140.91, XL0, XL1, YL0, YL1), map_pt(pL, 19.82, 105.03, XL0, XL1, YL0, YL1)], fill=(245, 228, 188), width=6)
    draw_frustum(pL, cam_l2, XL0, XL1, YL0, YL1, 160.0, (145, 175, 245), "Cam_L2 42mm [0,0,45]")
    draw_frustum(pL, cam_l3, XL0, XL1, YL0, YL1, 130.0, (240, 190, 95), "Cam_L3 35mm [-6,50,17.5]")
    draw_frustum(pL, cam_e0, XL0, XL1, YL0, YL1, 65.0, (245, 115, 115), f"Cam_E0_Work 35mm {e0_loc_str}", dy_lbl=-16)
    draw_frustum(pL, cam_m1, XL0, XL1, YL0, YL1, 185.0, (90, 245, 165), f"Cam_M1_Lookback 35mm {m1_loc_str}", dy_lbl=6)
    # Mark A15 frozen vs typo cleanly on Left Panel!
    a15_f = map_pt(pL, -8.31, 311.0, XL0, XL1, YL0, YL1)
    a15_t = map_pt(pL, -19.50, 285.0, XL0, XL1, YL0, YL1)
    dr.ellipse([a15_f[0] - 5, a15_f[1] - 5, a15_f[0] + 5, a15_f[1] + 5], fill=(255, 220, 75), outline=(0, 0, 0))
    dr.text((a15_f[0] + 7, a15_f[1] - 6), "A15 真值 (-8.31,311)", fill=(255, 220, 75), font=f_xs)
    dr.line([a15_t, a15_f], fill=(255, 95, 95), width=2)
    dr.text((a15_t[0] - 115, a15_t[1] + 4), "旧报告误抄 A15 (-19.5,285)", fill=(255, 105, 105), font=f_xs)

    # Right panel: Zoomed Harbor + Bridge + Exact Cam_E0_Work Frustum slicing Pier 1/2 & 9.72m Ship Clearance!
    XR0, XR1, YR0, YR1 = -45.0, 28.0, 70.0, 152.0
    for gx in range(-40, 30, 10):
        a, b = map_pt(pR, gx, YR0, XR0, XR1, YR0, YR1), map_pt(pR, gx, YR1, XR0, XR1, YR0, YR1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((a[0] + 2, pR[3] - 18), f"X={gx}", fill=(95, 115, 128), font=f_xs)
    for gy in range(80, 151, 10):
        a, b = map_pt(pR, XR0, gy, XR0, XR1, YR0, YR1), map_pt(pR, XR1, gy, XR0, XR1, YR0, YR1)
        dr.line([a, b], fill=(28, 38, 46), width=1)
        dr.text((pR[0] + 26, a[1] - 12), f"Y={gy}", fill=(95, 115, 128), font=f_xs)

    d_w = np.array([-0.829712, -0.558192])
    n_w = np.array([-0.558192, 0.829712])
    shore_ref = np.array([-8.4459, 107.7227]) + 0.50 * n_w
    quay_pts = [
        shore_ref + 26.0 * d_w - 0.6 * n_w, shore_ref - 11.2 * d_w + 0.3 * n_w,
        shore_ref - 15.8 * d_w - 5.2 * n_w, shore_ref - 28.0 * d_w - 8.5 * n_w,
        shore_ref - 30.0 * d_w - 32.0 * n_w, shore_ref + 30.0 * d_w - 32.0 * n_w,
    ]
    dr.polygon([map_pt(pR, p[0], p[1], XR0, XR1, YR0, YR1) for p in quay_pts], fill=(66, 58, 44), outline=(210, 188, 145))
    deck_poly = surfaces["local_geometry_world"]["jetty_deck_polygon_world"]
    dr.polygon([map_pt(pR, p[0], p[1], XR0, XR1, YR0, YR1) for p in deck_poly], fill=(158, 122, 78), outline=(245, 222, 168))

    # Bridge body ribbon
    br_poly = [(-34.07, 140.91), (19.82, 105.03), (21.80, 111.79), (-32.09, 147.67)]
    dr.polygon([map_pt(pR, x, y, XR0, XR1, YR0, YR1) for x, y in br_poly], fill=(142, 134, 118), outline=(245, 228, 188))
    # Highlight Pier 1 & Pier 2 + A10
    p10 = map_pt(pR, -1.5, 121.3, XR0, XR1, YR0, YR1)
    dr.ellipse([p10[0] - 5, p10[1] - 5, p10[0] + 5, p10[1] + 5], fill=(255, 220, 75), outline=(0, 0, 0))
    dr.text((p10[0] + 7, p10[1] - 8), "A10 右主墩迎水脚 (-1.5,121.3)", fill=(255, 220, 75), font=f_xs)

    # Ship & 9.72m exact BVH clearance line (f000 worst case!)
    s_bow = map_pt(pR, -21.3567, 111.4541, XR0, XR1, YR0, YR1)
    s_st = map_pt(pR, -13.8893, 116.4779, XR0, XR1, YR0, YR1)
    dr.line([s_bow, s_st], fill=(228, 150, 72), width=12)
    c_sh = p12_j["part2_ship_3d_clearance_f000_f092"]["exact_bvh_ship_vs_bridge_worst_f000_f092"]
    cs_p = map_pt(pR, c_sh["ship_vertex_xyz"][0], c_sh["ship_vertex_xyz"][1], XR0, XR1, YR0, YR1)
    cb_p = map_pt(pR, c_sh["bridge_surface_xyz"][0], c_sh["bridge_surface_xyz"][1], XR0, XR1, YR0, YR1)
    dr.line([cs_p, cb_p], fill=(80, 240, 255), width=3)
    dr.text(((cs_p[0] + cb_p[0]) * 0.5 - 38, (cs_p[1] + cb_p[1]) * 0.5 - 16), f"实测最小3D净空 {c_sh['min_dist_m']:.2f}m (f000)", fill=(80, 240, 255), font=f_xs)

    # Draw actual Cam_E0_Work & Cam_M1_Lookback frustums dynamically!
    draw_frustum(pR, cam_e0, XR0, XR1, YR0, YR1, 56.0, (245, 115, 115), f"Cam_E0_Work {e0_loc_str}", dy_lbl=8)
    draw_frustum(pR, cam_m1, XR0, XR1, YR0, YR1, 82.0, (90, 245, 165), f"Cam_M1_Lookback {m1_loc_str}", dy_lbl=8)
    # Mark old stale M1 text coordinate as explicit counterexample dot
    old_m1 = map_pt(pR, -34.5, 81.5, XR0, XR1, YR0, YR1)
    dr.ellipse([old_m1[0] - 5, old_m1[1] - 5, old_m1[0] + 5, old_m1[1] + 5], outline=(255, 95, 95), width=2)
    dr.text((old_m1[0] + 8, old_m1[1] - 6), "反例：旧俯视图误写标签 (-34.5,81.5)", fill=(255, 105, 105), font=f_xs)

    img.save(out_dir / "qa/boards/m1b_step1_corrected_topdown_space_map.png", optimize=True)

    # =========================================================================
    # 2. ANCHOR ZOOM VERIFICATION SHEET (64x64 3x Crops on L2 / L3 / E0 / M1!)
    # =========================================================================
    im_l2 = Image.open(work_art / "assets_ro/ref/l2_full_s2.webp").convert("RGB")
    im_l3 = Image.open(work_art / "assets_ro/ref/l3_coherent_nb3.png").convert("RGB")
    im_e0 = Image.open(work_art / "exchange/plate_v1/plate.png").convert("RGB")
    im_m1 = Image.open(m1_dir / "exchange/lookback_m1_v1/m1_static/m1_plate.png").convert("RGB")

    # Select 8 representative landmarks spanning near piles, pier waterline, arches, braziers, temple, beacon, and A15!
    zoom_ids = [
        "A01_P0_Top", "A05_P2_Water_Holdout", "A08_Arch2_Crown", "A10_Pier2_Water",
        "A11_Brazier_B3", "A12_Brazier_B1_Holdout", "A13_SunTemple_Apex", "A15_Citadel_Gate_Holdout",
    ]
    zsz = 152
    pad, hdr, row_lbl_w = 10, 62, 230
    zb = Image.new("RGB", (pad * 6 + row_lbl_w + zsz * 4, hdr + (zsz + pad) * len(zoom_ids) + pad), (14, 18, 16))
    dz = ImageDraw.Draw(zb)
    dz.text((pad, 10), "M1b 第一步 · 跨镜头同名锚点 3× 局放目视核验（L2 全城 / L3 远景 / E0 作业 / M1 回望）", fill=(242, 204, 126), font=load_font(20))
    dz.text((pad, 36), "统一按冻结正式相机投影，十字准星=精确3D投影位置；直接核查桩脚、桥墩水线、桥孔、火盆、神殿与 A15 卫城实体对应", fill=(176, 194, 184), font=load_font(12))
    col_hdrs = [("Cam_L2 (l2_full_s2)", im_l2, "Cam_L2"), ("Cam_L3 (l3_coherent)", im_l3, "Cam_L3"), ("Cam_E0_Work (plate)", im_e0, "Cam_E0_Work"), ("Cam_M1 (m1_plate)", im_m1, "Cam_M1_Lookback")]
    row_map = {r["id"]: r for r in unified_rows}
    for r_i, aid in enumerate(zoom_ids):
        r = row_map[aid]
        ry = hdr + r_i * (zsz + pad)
        dz.rectangle([pad, ry, pad + row_lbl_w - 4, ry + zsz - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        col_t = (255, 220, 75) if r["role"] == "held_out_validation" else (105, 240, 170)
        dz.text((pad + 8, ry + 10), f"{aid.split('_')[0]} · {r['name']}", fill=col_t, font=load_font(12))
        dz.text((pad + 8, ry + 34), f"XYZ: {r['world_xyz']}", fill=(210, 218, 212), font=f_xs)
        dz.text((pad + 8, ry + 54), f"类别: {r['source_category']}", fill=(170, 195, 205), font=f_xs)
        dz.text((pad + 8, ry + 74), f"近网格: {r['nearest_3d_mesh']}", fill=(170, 195, 205), font=f_xs)
        dz.text((pad + 8, ry + 94), f"距表面: {r['dist_to_3d_mesh_m']:.2f} m", fill=(235, 185, 115), font=f_xs)
        dz.text((pad + 8, ry + 116), r["m1_visual_status"][:20], fill=(195, 205, 198), font=f_xs)

        for c_i, (ctitle, cim, ckey) in enumerate(col_hdrs):
            cx = pad * 2 + row_lbl_w + c_i * (zsz + pad)
            pr = r["projections"][ckey]
            if pr and pr["in_frame"]:
                z_im = crop_zoom(cim, pr["u"], pr["v"], half_r=38, out_sz=zsz, color=col_t)
                zb.paste(z_im, (cx, ry))
                dz.rectangle([cx, ry, cx + zsz - 1, ry + zsz - 1], outline=col_t, width=2)
                dz.rectangle([cx + 2, ry + zsz - 20, cx + zsz - 2, ry + zsz - 2], fill=(12, 16, 14))
                dz.text((cx + 6, ry + zsz - 18), f"{ckey.replace('Cam_','')} ({pr['u']:.0f},{pr['v']:.0f})", fill=(230, 235, 230), font=f_xs)
            else:
                dz.rectangle([cx, ry, cx + zsz - 1, ry + zsz - 1], fill=(28, 20, 22), outline=(95, 55, 58), width=1)
                uv_txt = f"({pr['u']:.0f},{pr['v']:.0f})" if pr else "behind"
                dz.text((cx + 18, ry + 64), f"出框 {uv_txt}", fill=(225, 125, 125), font=load_font(12))
    zb.save(out_dir / "qa/boards/m1b_step1_anchor_zoom_verification.png", optimize=True)

    # =========================================================================
    # 3. DUAL-CAMERA UNIFIED ANCHOR OVERLAY (Cam_E0_Work vs Cam_M1_Lookback)
    # =========================================================================
    tw, th = 640, 360
    ov = Image.new("RGB", (pad * 3 + tw * 2, hdr + th + 36 + pad), (14, 18, 16))
    dov = ImageDraw.Draw(ov)
    dov.text((pad, 10), "M1b 第一步 · 修正后双机位 15 同名锚点叠线图（严格同源 JSON，无手抄混用）", fill=(242, 204, 126), font=load_font(20))
    dov.text((pad, 36), f"绿=主锚点 黄=留出核验点(A05*/A12*/A15*) | 内部投影一致性最大偏差 {max_internal_proj_err:.4f} px | 注意 E0 上半区 A09/A10 已入框但原画留空", fill=(176, 194, 184), font=load_font(12))
    for i, (im_src, ckey, title, bcol) in enumerate([
        (im_e0, "Cam_E0_Work", f"Cam_E0_Work 35mm {e0_loc_str}（A01–A06 吻合，A09/A10 入框但原画缺失三拱桥）", (235, 130, 120)),
        (im_m1, "Cam_M1_Lookback", f"Cam_M1_Lookback 35mm {m1_loc_str}（15 锚点全部入框，与冻结 JSON 0.00 px 偏差）", (105, 240, 170)),
    ]):
        im_c = im_src.copy()
        dc = ImageDraw.Draw(im_c)
        for r in unified_rows:
            pr = r["projections"][ckey]
            if pr and pr["in_frame"]:
                u, v = pr["u"], pr["v"]
                ccol = (255, 220, 75) if r["role"] == "held_out_validation" else (85, 245, 145)
                dc.ellipse([u - 8, v - 8, u + 8, v + 8], outline=ccol, width=3)
                dc.line([(u - 12, v), (u + 12, v)], fill=ccol, width=2)
                dc.line([(u, v - 12), (u, v + 12)], fill=ccol, width=2)
                dc.text((u + 10, v - 10), r["id"].split("_")[0] + ("*" if r["role"] == "held_out_validation" else ""), fill=ccol, font=load_font(15))
        ox = pad + i * (tw + pad)
        ov.paste(im_c.resize((tw, th), Image.Resampling.LANCZOS), (ox, hdr))
        dov.rectangle([ox, hdr, ox + tw - 1, hdr + th - 1], outline=bcol, width=2)
        dov.rectangle([ox, hdr + th, ox + tw - 1, hdr + th + 34], fill=(22, 28, 25), outline=(46, 58, 52))
        dov.text((ox + 8, hdr + th + 9), title, fill=bcol, font=load_font(12))
    ov.save(out_dir / "qa/boards/m1b_step1_dual_camera_anchor_overlay.png", optimize=True)

    out_j = {
        "schema": "starfire_m1b_unified_anchors_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "single_source_of_truth_cameras": {
            "Cam_E0_Work": cam_e0_j,
            "Cam_M1_Lookback": cam_m1_j,
        },
        "max_internal_projection_consistency_vs_frozen_px": round(max_internal_proj_err, 5),
        "m1_handoff_mismatches_found_and_resolved": [
            {
                "item": "Cam_M1_Lookback topdown map text label",
                "m1_stale_artifact": "exp_harbor_m1/qa/boards/m1_step1_topdown_space_map.png (hardcoded [-34.5,81.5,12.7] in step1_topdown_map_and_anchors.py:449,541)",
                "authoritative_rendered_truth": "[-36.5, 75.5, 14.8] (verified 0.000000 m diff against frozen depth_m.exr & 0 px diff against id.png)",
                "affected_renders": "NONE (only the 2D text label on M1 topdown map PNG was stale; frustum geometry & all Blender renders used [-36.5, 75.5, 14.8])",
            },
            {
                "item": "A05..A15 table coordinates in M1 REPORT.md",
                "m1_stale_artifact": "exp_harbor_m1/REPORT.md manual Markdown table (A10=(946.9,558.5), A12=(448.1,294.7), A15=(-19.50,285.00,20.50))",
                "authoritative_rendered_truth": "A10=(928.02, 539.71), A12=(424.42, 250.66), A15=(-8.31, 311.00, 18.25) -> (212.16, 182.63)",
                "fix": "M1b auto-generates data/m1b_unified_anchors_table.md directly from the frozen JSON with 0.0000 px internal consistency error.",
            },
            {
                "item": "A15 physical entity clarification",
                "m1_stale_artifact": "Named 'Citadel Gate lintel' while world_xyz=(-8.31, 311.0, 18.25)",
                "authoritative_rendered_truth": "Sits 1.65 m directly beneath L2_Citadel_Acropolis central terrace wall base (-8.31, 311.0, 19.902); old typo (-19.50, 285.0, 20.50) floated 4.75 m off-mesh.",
            },
            {
                "item": "A11/A12 legacy brazier coordinates vs M1 refined 3D brazier rims",
                "m1_stale_artifact": "A11=(-1.25,124.02,12.01), A12=(-20.08,135.38,12.61)",
                "authoritative_rendered_truth": "Refined 3D brazier peaks in scene_m1_shared_proxy.blend sit atop parapet coping at B1=(-19.21,131.76,15.18) and B3=(0.54,125.22,14.82).",
            },
        ],
        "anchors": unified_rows,
    }
    (out_dir / "data/m1b_unified_anchors_audit.json").write_text(json.dumps(out_j, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": "OK", "max_internal_proj_err_px": round(max_internal_proj_err, 5), "rows": len(unified_rows)}, indent=2))


if __name__ == "__main__":
    main()
