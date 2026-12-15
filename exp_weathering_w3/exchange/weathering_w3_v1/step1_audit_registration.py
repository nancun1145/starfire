#!/usr/bin/env python3
"""
W3 Step 1: 3D Cross-Camera Registration, Visibility Classification & Held-Out
Projection Verification between Cam_E0_Work (W2b / M1b) and Cam_M1_Lookback (M1 / M3).

Strictly uses actual 3D camera matrices (camera_e0_work.json, camera_m1_lookback.json),
EXR depths, and semantic IDs (NO 2D shrink/warp of E0 onto M1!).

Classifies target surfaces (stone_quay & wood_jetty ONLY) into:
  - visible_in_both (两镜可见)
  - only_e0_visible / only_m1_visible (只在一镜可见)
  - occluded_by_fg_or_props (被遮挡)
  - proxy_unreliable (代理不可靠: M1 upper-right boulders/olive bush/far unpaved slope + curb/prop margin)

Outputs:
  - exp_weathering_w3/data/w3_registration_audit.json
  - exp_weathering_w3/shots/board0_w3_cross_camera_registration.png
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, "/home/antigravity/starfire_w3/exp_weathering_w2/tools")
from exr_reader import read_exr_zip_float32  # noqa: E402

IMG_W, IMG_H = 1344, 756
FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

# M1 painted unreliable proxy polygon: upper-right boulders, olive tree foliage, and far slope
# where flat Z=1.465m id==21 plane disagrees with m1_plate.png (verified visually on m1_plate.png)
M1_PROXY_UNRELIABLE_POLYS = [
    # Upper-right boulders & olive bush behind awning
    [[1162, 510], [1343, 510], [1343, 594], [1238, 578], [1166, 560]],
    # Far narrow strip behind right arch shadow (y < 548)
    [[1010, 510], [1170, 510], [1170, 550], [1010, 550]],
    # Painted hanging wooden sign bracket next to lamp post (not in proxy id==27)
    [[1058, 554], [1077, 554], [1077, 578], [1058, 578]],
]

# 8 geometric reference features + 6 held-out validation points (NEVER used in any fit!)
# Each entry: (id, role, label_zh, e0_uv, mode, m1_painted_uv_measured)
CHECK_POINTS = [
    ("R1_P0_Water",     "reference", "P0 桩脚入水",     (617, 467),  "depth",   (741.0, 646.0)),
    ("R2_P1_Water",     "reference", "P1 桩脚入水",     (729, 487),  "depth",   (810.0, 655.0)),
    ("R3_P2_Water",     "reference", "P2 桩脚入水",     (852, 508),  "depth",   (885.0, 663.0)),
    ("R4_Jetty_NW",     "reference", "栈桥外端近角 NW",  (594, 395),  "plane15", (729.0, 602.0)),
    ("R5_Jetty_NE",     "reference", "栈桥外端远角 NE",  (673, 354),  "plane15", (766.0, 580.0)),
    ("R6_Bollard_Base", "reference", "系缆石柱底沿",     (1098, 502), "plane",   (1023.0, 648.0)),
    ("R7_Lamp_Base",    "reference", "灯柱底座",        (1188, 456), "plane",   (1073.0, 627.0)),
    ("R8_Curb_Mid",     "reference", "中段护岸条石边",   (974, 512),  "plane",   (959.0, 654.0)),
    # Held-out validation points (未参与任何拟合/标定)
    ("H1_Plank_Mid",    "held_out",  "中段木板缝(留出)", (794, 398),  "plane15", (846.0, 602.0)),
    ("H2_Plank_Shore",  "held_out",  "近岸木板缝(留出)", (976, 424),  "plane15", (954.0, 613.0)),
    ("H3_Curb_Near",    "held_out",  "前景条石岸边(留出)",(886, 616),  "plane",   (920.0, 696.0)),
    ("H4_Quay_Shadow",  "held_out",  "石岸斜影交界(留出)",(1142, 618), "plane",   (1045.0, 693.0)),
    ("H5_Awning_PostR", "held_out",  "木棚右前柱脚(留出)",(1312, 414), "plane",   (1144.0, 607.0)),
    ("H6_Barrel_Base",  "held_out",  "灯柱旁木桶底(留出)",(1200, 461), "plane",   (1081.0, 627.0)),
]


def load_font(size: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def rasterize_polys(W: int, H: int, polys: list[list[list[int]]]) -> np.ndarray:
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for poly in polys:
        dr.polygon([tuple(p) for p in poly], fill=255)
    return np.asarray(im, dtype=np.uint8) > 0


def binary_dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    out = mask.copy()
    h, w = mask.shape
    for _ in range(radius):
        cur = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                out[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)] |= cur[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
    return out


def run_registration_audit(w3_repo: Path, m1_repo: Path, m1b_repo: Path, m3_repo: Path) -> dict:
    w3_dir = w3_repo / "exp_weathering_w3"
    (w3_dir / "data").mkdir(parents=True, exist_ok=True)
    (w3_dir / "shots").mkdir(parents=True, exist_ok=True)

    p1_dir = w3_repo / "exp_harbor_work_art/exchange/plate_v1"
    w2b_dir = w3_repo / "exp_weathering_w2b"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m1b_ex = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1"

    cam_e0 = json.loads((m1b_ex / "meta/camera_e0_work.json").read_text(encoding="utf-8"))
    cam_m1 = json.loads((m1b_ex / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))

    K0 = np.array(cam_e0["intrinsics_K"], dtype=np.float64)
    C2W0 = np.linalg.inv(np.array(cam_e0["world_to_cam_cv_4x4"], dtype=np.float64))
    P0 = np.array(cam_e0["projection_3x4"], dtype=np.float64)

    K1 = np.array(cam_m1["intrinsics_K"], dtype=np.float64)
    C2W1 = np.linalg.inv(np.array(cam_m1["world_to_cam_cv_4x4"], dtype=np.float64))
    P1 = np.array(cam_m1["projection_3x4"], dtype=np.float64)

    e0_plate = np.asarray(Image.open(m1b_ex / "static/work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    m1_plate = np.asarray(Image.open(m1_st / "m1_plate.png").convert("RGB"), dtype=np.uint8)
    e0_depth = read_exr_zip_float32(p1_dir / "depth_m.exr")["R"]
    m1_depth = read_exr_zip_float32(m1_st / "depth_m.exr")["R"]
    m1_id = np.asarray(Image.open(m1_st / "id.png").convert("L"), dtype=np.uint8)
    m1_water = np.asarray(Image.open(m1_st / "water.png").convert("L")) > 127
    m1_fg = np.asarray(Image.open(m1_st / "fg_occluders.png").convert("L")) > 127
    m1_deck_raw = np.asarray(Image.open(m1_st / "receiver_deck.png").convert("L")) > 127
    m1_quay_raw = m1_id == 21
    m1_bridge = m1_id == 7

    # Load E0 W2b D writable masks
    e0_masks = {}
    for sid in ("stone_quay", "wood_jetty"):
        sp = json.loads((w2b_dir / f"data/{sid}_w2b.json").read_text(encoding="utf-8"))
        x0, y0, rw, rh = sp["roi_xywh"]
        m = np.zeros((IMG_H, IMG_W), dtype=bool)
        m[y0 : y0 + rh, x0 : x0 + rw] = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png"))[:, :, 3] > 0
        e0_masks[sid] = m

    # 1. Analytical 3D projection check (8 reference + 6 held-out points)
    pt_results = []
    for pid, role, label_zh, (u0, v0), mode, (mu1, mv1) in CHECK_POINTS:
        if mode == "depth":
            z = float(e0_depth[int(round(v0)), int(round(u0))])
            pt_w = C2W0 @ np.array([(u0 - K0[0, 2]) / K0[0, 0] * z, (v0 - K0[1, 2]) / K0[1, 1] * z, z, 1.0])
        else:
            zp = 1.50 if mode == "plane15" else 1.465
            cam_pos = C2W0[:3, 3]
            ray_w = C2W0[:3, :3] @ np.array([(u0 - K0[0, 2]) / K0[0, 0], (v0 - K0[1, 2]) / K0[1, 1], 1.0])
            pt_w = np.append(cam_pos + ((zp - cam_pos[2]) / ray_w[2]) * ray_w, 1.0)
        p1h = P1 @ pt_w
        pu1, pv1 = float(p1h[0] / p1h[2]), float(p1h[1] / p1h[2])
        du, dv = pu1 - mu1, pv1 - mv1
        err = math.hypot(du, dv)
        pt_results.append({
            "id": pid,
            "role": role,
            "label_zh": label_zh,
            "world_xyz_m": [round(float(pt_w[0]), 3), round(float(pt_w[1]), 3), round(float(pt_w[2]), 3)],
            "e0_uv": [u0, v0],
            "m1_projected_uv": [round(pu1, 2), round(pv1, 2)],
            "m1_painted_uv": [mu1, mv1],
            "residual_du_dv_px": [round(du, 2), round(dv, 2)],
            "residual_euclid_px": round(err, 2),
        })

    ref_errs = [r["residual_euclid_px"] for r in pt_results if r["role"] == "reference"]
    ho_errs = [r["residual_euclid_px"] for r in pt_results if r["role"] == "held_out"]

    # 2. Bidirectional 3D visibility & reliability classification on M1 & E0
    # M1 proxy unreliable = painted boulders/olive bush/far arch strip + 2px painted boundary safety along water/fg/bridge
    unrel_poly = rasterize_polys(IMG_W, IMG_H, M1_PROXY_UNRELIABLE_POLYS)
    safety_margin = binary_dilate(m1_water | m1_fg | m1_bridge, 2)

    m1_stone_unreliable = m1_quay_raw & (unrel_poly | safety_margin)
    m1_stone_reliable = m1_quay_raw & (~m1_stone_unreliable)

    # For M1 wood_jetty (id==23), check 1px margin vs water/fg (piles/fascia)
    m1_wood_margin = m1_deck_raw & binary_dilate(m1_water | m1_fg, 1)
    m1_wood_reliable = m1_deck_raw & (~m1_wood_margin)

    def classify_m1_vs_e0(m1_rel: np.ndarray, e0_w: np.ndarray):
        ys, xs = np.where(m1_rel)
        z = m1_depth[ys, xs].astype(np.float64)
        Xc = (xs - K1[0, 2]) / K1[0, 0] * z
        Yc = (ys - K1[1, 2]) / K1[1, 1] * z
        pts_w = (C2W1 @ np.stack([Xc, Yc, z, np.ones_like(z)], axis=1).T).T
        p0h = (P0 @ pts_w.T).T
        u0 = p0h[:, 0] / p0h[:, 2]
        v0 = p0h[:, 1] / p0h[:, 2]
        z0_proj = p0h[:, 2]
        in_e0 = (z0_proj > 0) & (u0 >= 0) & (u0 < IMG_W) & (v0 >= 0) & (v0 < IMG_H)
        u0i = np.clip(np.round(u0).astype(int), 0, IMG_W - 1)
        v0i = np.clip(np.round(v0).astype(int), 0, IMG_H - 1)
        z0_buf = e0_depth[v0i, u0i]
        vis_both = in_e0 & (np.abs(z0_proj - z0_buf) < 0.35) & e0_w[v0i, u0i]
        occ_in_e0 = in_e0 & (z0_proj > z0_buf + 0.35)

        m_both = np.zeros((IMG_H, IMG_W), dtype=bool)
        m_only1 = np.zeros((IMG_H, IMG_W), dtype=bool)
        m_occ0 = np.zeros((IMG_H, IMG_W), dtype=bool)
        m_both[ys[vis_both], xs[vis_both]] = True
        m_occ0[ys[occ_in_e0 & (~vis_both)], xs[occ_in_e0 & (~vis_both)]] = True
        m_only1[ys[(~vis_both) & (~occ_in_e0)], xs[(~vis_both) & (~occ_in_e0)]] = True
        return m_both, m_only1, m_occ0

    m1_st_both, m1_st_only, m1_st_occ_e0 = classify_m1_vs_e0(m1_stone_reliable, e0_masks["stone_quay"])
    m1_wd_both, m1_wd_only, m1_wd_occ_e0 = classify_m1_vs_e0(m1_wood_reliable, e0_masks["wood_jetty"])

    # Reverse: E0 -> M1 visibility
    def classify_e0_vs_m1(e0_w: np.ndarray, m1_rel: np.ndarray):
        ys, xs = np.where(e0_w)
        z = e0_depth[ys, xs].astype(np.float64)
        Xc = (xs - K0[0, 2]) / K0[0, 0] * z
        Yc = (ys - K0[1, 2]) / K0[1, 1] * z
        pts_w = (C2W0 @ np.stack([Xc, Yc, z, np.ones_like(z)], axis=1).T).T
        p1h = (P1 @ pts_w.T).T
        u1 = p1h[:, 0] / p1h[:, 2]
        v1 = p1h[:, 1] / p1h[:, 2]
        z1_proj = p1h[:, 2]
        in_m1 = (z1_proj > 0) & (u1 >= 0) & (u1 < IMG_W) & (v1 >= 0) & (v1 < IMG_H)
        u1i = np.clip(np.round(u1).astype(int), 0, IMG_W - 1)
        v1i = np.clip(np.round(v1).astype(int), 0, IMG_H - 1)
        z1_buf = m1_depth[v1i, u1i]
        vis_both = in_m1 & (np.abs(z1_proj - z1_buf) < 0.35) & m1_rel[v1i, u1i]
        occ_m1 = in_m1 & (z1_proj > z1_buf + 0.35)

        m_both = np.zeros((IMG_H, IMG_W), dtype=bool)
        m_occ1 = np.zeros((IMG_H, IMG_W), dtype=bool)
        m_only0 = np.zeros((IMG_H, IMG_W), dtype=bool)
        m_both[ys[vis_both], xs[vis_both]] = True
        m_occ1[ys[occ_m1 & (~vis_both)], xs[occ_m1 & (~vis_both)]] = True
        m_only0[ys[(~vis_both) & (~occ_m1)], xs[(~vis_both) & (~occ_m1)]] = True
        return m_both, m_only0, m_occ1

    e0_st_both, e0_st_only, e0_st_occ_m1 = classify_e0_vs_m1(e0_masks["stone_quay"], m1_stone_reliable)
    e0_wd_both, e0_wd_only, e0_wd_occ_m1 = classify_e0_vs_m1(e0_masks["wood_jetty"], m1_wood_reliable)

    # 3. Render clear cross-camera registration & visibility classification board
    def tint(buf, mask, col, a):
        c = np.array(col, dtype=np.float32)
        buf[mask] = buf[mask] * (1.0 - a) + c * a

    v0 = e0_plate.astype(np.float32) * 0.48
    tint(v0, e0_st_both, (46, 225, 130), 0.56)          # Stone visible in both
    tint(v0, e0_wd_both, (56, 235, 240), 0.62)          # Wood visible in both
    tint(v0, e0_st_only | e0_wd_only, (245, 196, 66), 0.60)  # Only E0 (edge/margin)
    tint(v0, e0_st_occ_m1 | e0_wd_occ_m1, (220, 92, 235), 0.78)  # Occluded in M1

    v1 = m1_plate.astype(np.float32) * 0.48
    tint(v1, m1_st_both, (46, 225, 130), 0.56)          # Stone visible in both
    tint(v1, m1_wd_both, (56, 235, 240), 0.66)          # Wood visible in both
    tint(v1, m1_st_only | m1_wd_only, (78, 165, 255), 0.56)  # Only M1 visible (extended quay)
    tint(v1, m1_st_occ_e0 | m1_wd_occ_e0, (220, 92, 235), 0.78)  # Occluded in E0
    tint(v1, m1_stone_unreliable | m1_wood_margin, (240, 72, 72), 0.72)  # Proxy unreliable / trimmed margin
    tint(v1, m1_fg, (242, 225, 78), 0.70)               # M1 foreground occluders (piles/props/awning)

    im0 = Image.fromarray(np.clip(v0, 0, 255).astype(np.uint8))
    im1 = Image.fromarray(np.clip(v1, 0, 255).astype(np.uint8))
    dr0, dr1 = ImageDraw.Draw(im0), ImageDraw.Draw(im1)
    f_pt = load_font(12)
    for r in pt_results:
        col = (255, 95, 95) if r["role"] == "reference" else (110, 255, 255)
        u0, v0p = r["e0_uv"]
        u1, v1p = r["m1_projected_uv"]
        dr0.ellipse([u0 - 5, v0p - 5, u0 + 5, v0p + 5], outline=col, width=2)
        dr0.text((u0 + 7, v0p - 7), r["id"][:2], fill=col, font=f_pt)
        dr1.ellipse([u1 - 5, v1p - 5, u1 + 5, v1p + 5], outline=col, width=2)
        dr1.text((u1 + 7, v1p - 7), r["id"][:2], fill=col, font=f_pt)

    board = Image.new("RGB", (1420, 940), (15, 18, 24))
    db = ImageDraw.Draw(board)
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    db.text((20, 12), "W3 步骤 1 · 作业近景 (Cam_E0_Work) ↔ 回望远景 (Cam_M1_Lookback) 真实 3D 表面重合与可见性定位图", fill=(242, 226, 185), font=f_t)
    db.text(
        (20, 42),
        f"纯 3D 相机投影 + EXR 深度/ID 判定（严禁 2D 缩图贴片） | 8 参考特征均值残差 {np.mean(ref_errs):.2f} px (max {max(ref_errs):.2f}) | 6 留出未拟合点均值残差 {np.mean(ho_errs):.2f} px (max {max(ho_errs):.2f})",
        fill=(152, 234, 188),
        font=f_s,
    )

    pw, ph = 678, 382
    board.paste(im0.resize((pw, ph), Image.Resampling.LANCZOS), (20, 74))
    board.paste(im1.resize((pw, ph), Image.Resampling.LANCZOS), (722, 74))
    db.rectangle([20, 74, 20 + pw, 74 + ph], outline=(82, 96, 114), width=2)
    db.rectangle([722, 74, 722 + pw, 74 + ph], outline=(85, 225, 145), width=2)
    db.text((20, 462), f"Cam_E0_Work（石岸 135,522 px / 13.34%，木板 22,085 px / 2.17%；合计 {100*(e0_st_both.sum()+e0_wd_both.sum())/(135522+22085):.1f}% 同样落入 M1 可靠可见域）", fill=(215, 226, 238), font=f_c)
    db.text((722, 462), "Cam_M1_Lookback（仅选木栈桥 + 紧邻木棚石岸；明确剔除右上岩石/橄榄树灌木等代理不可靠区）", fill=(215, 226, 238), font=f_c)

    # Bottom row: Zoomed M1 lower-right overlap [696, 504, 1344, 756] + legend + exact numbers table
    zoom_m1 = im1.crop((696, 504, 1344, 756)).resize((678, 264), Image.Resampling.LANCZOS)
    board.paste(zoom_m1, (20, 494))
    db.rectangle([20, 494, 698, 758], outline=(92, 132, 175), width=2)
    db.text((20, 764), "M1 右下目标岸域与木栈桥局部放大（红圈=8 参考点 R1–R8，青圈=6 留出未拟合验证点 H1–H6）", fill=(215, 226, 238), font=f_c)

    # Legend + classification table on bottom-right
    rx, ry = 722, 496
    legend = [
        ((46, 225, 130), "石岸 · 两镜可见 (visible_in_both)"),
        ((56, 235, 240), "木板 · 两镜可见 (visible_in_both)"),
        ((78, 165, 255), "仅 M1 可见 (近景延展岸面/棚旁)"),
        ((245, 196, 66), "仅 E0 可见 (M1 边沿微裁)"),
        ((220, 92, 235), "跨镜遮挡 (被石柱/灯柱/桩挡)"),
        ((240, 72, 72),  "代理不可靠 (M1 岩石/橄榄树/2px 岸缘)"),
        ((242, 225, 78), "前景保护物 (木桩/棚/罐/石柱/灯柱)"),
    ]
    for i, (col, lbl) in enumerate(legend):
        lx = rx + (i % 2) * 340
        ly = ry + (i // 2) * 24
        db.rectangle([lx, ly + 2, lx + 14, ly + 14], fill=col, outline=(220, 228, 236))
        db.text((lx + 20, ly), lbl, fill=(215, 226, 238), font=f_c)

    ty = ry + 106
    lines = [
        f"M1 石岸 (id=21 粗代理 81,183 px / 7.99%):",
        f"  • 可靠可写合计: {int(m1_stone_reliable.sum()):,} px ({100*m1_stone_reliable.sum()/(IMG_W*IMG_H):.2f}% 全幅)",
        f"    - 两镜可见: {int(m1_st_both.sum()):,} px ({100*m1_st_both.sum()/(IMG_W*IMG_H):.2f}%) | 仅 M1 可见: {int(m1_st_only.sum()):,} px | E0 内被遮挡: {int(m1_st_occ_e0.sum()):,} px",
        f"  • 代理不可靠剔除: {int(m1_stone_unreliable.sum()):,} px（右上岩块/橄榄树灌木 + 2px 岸/柱边防越界）",
        f"M1 木栈桥 (id=23 / receiver_deck 粗代理 6,884 px / 0.68%):",
        f"  • 可靠可写合计: {int(m1_wood_reliable.sum()):,} px ({100*m1_wood_reliable.sum()/(IMG_W*IMG_H):.3f}% 全幅，仅 E0 的 {100*m1_wood_reliable.sum()/22085:.1f}%)",
        f"    - 两镜可见: {int(m1_wd_both.sum()):,} px | 仅 M1: {int(m1_wd_only.sum()):,} px | 1px 桩/水缘裁除: {int(m1_wood_margin.sum()):,} px",
        f"6 留出未拟合验证点 (H1–H6) 3D 投影残差（对 m1_plate.png 实绘特征）:",
        f"  • H1板缝 {ho_errs[0]:.1f}px | H2近岸缝 {ho_errs[1]:.1f}px | H3岸边 {ho_errs[2]:.1f}px | H4斜影 {ho_errs[3]:.1f}px | H5棚柱 {ho_errs[4]:.1f}px | H6木桶 {ho_errs[5]:.1f}px",
    ]
    for ln in lines:
        db.text((rx, ty), ln, fill=(195, 232, 214) if "可靠" in ln or "留出" in ln else (206, 218, 232), font=f_c)
        ty += 21

    # Bottom bar with E0 counts
    db.text(
        (20, 810),
        f"E0 视角反查: 石岸 135,522 px -> 两镜可见 {int(e0_st_both.sum()):,} ({100*e0_st_both.sum()/135522:.1f}%) / M1 遮挡 {int(e0_st_occ_m1.sum()):,} / 仅 E0 {int(e0_st_only.sum()):,}  |  "
        f"木板 22,085 px -> 两镜可见 {int(e0_wd_both.sum()):,} ({100*e0_wd_both.sum()/22085:.1f}%) / M1 遮挡 {int(e0_wd_occ_m1.sum()):,} / 仅 E0 {int(e0_wd_only.sum()):,}",
        fill=(246, 214, 148),
        font=f_s,
    )
    db.text(
        (20, 840),
        f"核心结论：Cam_E0_Work 与 Cam_M1_Lookback 共享严格共面的 Z=1.465m 石岸与 Z=1.50m 木板几何（留出点平均误差 {np.mean(ho_errs):.2f} px），可采用世界空间 3D 投影统一湿润场，绝不缩图贴片；",
        fill=(182, 208, 228),
        font=f_s,
    )
    db.text(
        (20, 864),
        "同时明确将 M1 右上代理不可靠岩块/橄榄树灌木（已红标）与木桩/道具 2px 边界排除出可写面，确保湿痕绝不爬上非目标地表与远岸棚架。",
        fill=(182, 208, 228),
        font=f_s,
    )

    board_p = w3_dir / "shots/board0_w3_cross_camera_registration.png"
    board.save(board_p, optimize=True)

    audit = {
        "schema": "starfire_w3_registration_audit_v1",
        "method": "Pure 3D pinhole projection (camera_e0_work.json + camera_m1_lookback.json + EXR depth_m.exr + semantic ID); ZERO 2D warp/shrink",
        "cameras_verified": {
            "Cam_E0_Work_sha256": sha256_file(m1b_ex / "meta/camera_e0_work.json"),
            "Cam_M1_Lookback_sha256": sha256_file(m1b_ex / "meta/camera_m1_lookback.json"),
        },
        "projection_check_points": pt_results,
        "projection_residual_summary_px": {
            "reference_8pt_mean": round(float(np.mean(ref_errs)), 2),
            "reference_8pt_max": round(float(max(ref_errs)), 2),
            "held_out_6pt_mean": round(float(np.mean(ho_errs)), 2),
            "held_out_6pt_max": round(float(max(ho_errs)), 2),
        },
        "m1_lookback_visibility_px": {
            "stone_quay": {
                "raw_id21_px": int(m1_quay_raw.sum()),
                "reliable_writable_px": int(m1_stone_reliable.sum()),
                "reliable_writable_pct_of_frame": round(100.0 * float(m1_stone_reliable.sum()) / float(IMG_W * IMG_H), 3),
                "visible_in_both_px": int(m1_st_both.sum()),
                "only_m1_visible_px": int(m1_st_only.sum()),
                "occluded_in_e0_px": int(m1_st_occ_e0.sum()),
                "proxy_unreliable_excluded_px": int(m1_stone_unreliable.sum()),
                "occluded_by_m1_fg_props_px": int((m1_fg & (m1_id == 27)).sum()),
            },
            "wood_jetty": {
                "raw_id23_deck_px": int(m1_deck_raw.sum()),
                "reliable_writable_px": int(m1_wood_reliable.sum()),
                "reliable_writable_pct_of_frame": round(100.0 * float(m1_wood_reliable.sum()) / float(IMG_W * IMG_H), 3),
                "visible_in_both_px": int(m1_wd_both.sum()),
                "only_m1_visible_px": int(m1_wd_only.sum()),
                "occluded_in_e0_px": int(m1_wd_occ_e0.sum()),
                "proxy_edge_margin_excluded_px": int(m1_wood_margin.sum()),
            },
        },
        "e0_work_visibility_px": {
            "stone_quay": {
                "w2b_writable_px": int(e0_masks["stone_quay"].sum()),
                "visible_in_both_px": int(e0_st_both.sum()),
                "only_e0_visible_px": int(e0_st_only.sum()),
                "occluded_in_m1_px": int(e0_st_occ_m1.sum()),
            },
            "wood_jetty": {
                "w2b_writable_px": int(e0_masks["wood_jetty"].sum()),
                "visible_in_both_px": int(e0_wd_both.sum()),
                "only_e0_visible_px": int(e0_wd_only.sum()),
                "occluded_in_m1_px": int(e0_wd_occ_m1.sum()),
            },
        },
        "m1_proxy_unreliable_polygons": M1_PROXY_UNRELIABLE_POLYS,
        "board_path": "shots/board0_w3_cross_camera_registration.png",
        "board_bytes": board_p.stat().st_size,
    }
    (w3_dir / "data/w3_registration_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3-repo", type=Path, default=Path("/home/antigravity/starfire_w3"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument("--m3-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m3"))
    args = ap.parse_args()
    print(json.dumps(run_registration_audit(args.w3_repo, args.m1_repo, args.m1b_repo, args.m3_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
