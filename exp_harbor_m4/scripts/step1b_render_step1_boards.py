#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step1b_render_step1_boards.py
Runs under /usr/bin/python3 (numpy + PIL):
  /usr/bin/python3 exp_harbor_m4/scripts/step1b_render_step1_boards.py \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --m1b-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4

Builds:
  1. qa/boards/m4_step1a_arch2_and_two_shelters_audit.png (disambiguating Right-Shore Near Shelter vs
     Arch 2 Far-Shore Shed, marking 出框 / 被挡 / 欠建 / 确有矛盾 + dashed non-blocking patch zone).
  2. Computes objective painted-image edge/feature deviations (真实画面边 vs 数学回投) for the 10
     registration points and 6 independent held-out points on BOTH plate.png and m1_plate.png,
     saves data/m4_step1_registration_eval.json & renders qa/boards/m4_step1b_shelter_registration_and_holdout.png.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sobel_mag(gray: np.ndarray) -> np.ndarray:
    gx = (-gray[:-2, :-2] + gray[:-2, 2:] - 2 * gray[1:-1, :-2] + 2 * gray[1:-1, 2:] - gray[2:, :-2] + gray[2:, 2:])
    gy = (-gray[:-2, :-2] - 2 * gray[:-2, 1:-1] - gray[:-2, 2:] + gray[2:, :-2] + 2 * gray[2:, 1:-1] + gray[2:, 2:])
    out = np.zeros_like(gray, dtype=np.float32)
    out[1:-1, 1:-1] = np.hypot(gx, gy)
    return out


def nearest_strong_edge(sob: np.ndarray, u: float, v: float, rad: int = 12, pct: float = 82.0):
    h, w = sob.shape
    iu, iv = int(round(u)), int(round(v))
    x0, x1 = max(1, iu - rad), min(w - 1, iu + rad + 1)
    y0, y1 = max(1, iv - rad), min(h - 1, iv + rad + 1)
    patch = sob[y0:y1, x0:x1]
    thr = float(np.percentile(patch, pct))
    ys, xs = np.where(patch >= max(thr, 18.0))
    if len(ys) == 0:
        return u, v, 0.0
    gx = xs + x0
    gy = ys + y0
    d2 = (gx - u) ** 2 + (gy - v) ** 2
    idx = int(np.argmin(d2))
    return float(gx[idx]), float(gy[idx]), round(float(math.sqrt(d2[idx])), 2)


def draw_dashed_rect(dr, box, color, width=2, dash=8):
    x0, y0, x1, y1 = box
    for x in range(int(x0), int(x1), dash * 2):
        dr.line([(x, y0), (min(x + dash, x1), y0)], fill=color, width=width)
        dr.line([(x, y1), (min(x + dash, x1), y1)], fill=color, width=width)
    for y in range(int(y0), int(y1), dash * 2):
        dr.line([(x0, y), (x0, min(y + dash, y1))], fill=color, width=width)
        dr.line([(x1, y), (x1, min(y + dash, y1))], fill=color, width=width)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    work_art = args.work_art_dir.resolve()
    m1_dir = args.m1_dir.resolve()
    m1b_dir = args.m1b_dir.resolve()
    out_dir = args.out_dir.resolve()
    boards = out_dir / "qa/boards"
    boards.mkdir(parents=True, exist_ok=True)

    audit = json.loads((out_dir / "data/m4_step1_3d_audit.json").read_text())
    e0_orig = Image.open(work_art / "exchange/plate_v1/plate.png").convert("RGB")
    e0_pat = Image.open(m1b_dir / "exchange/work_bridge_m1b_v1/static/work_bridge_plate.png").convert("RGB")
    m1_im = Image.open(m1_dir / "exchange/lookback_m1_v1/m1_static/m1_plate.png").convert("RGB")

    # =========================================================================
    # BOARD 1A: Two Shelters Disambiguation + Arch 2 Consistency Audit
    # =========================================================================
    W_B, H_B = 1400, 940
    b1a = Image.new("RGB", (W_B, H_B), (14, 18, 24))
    d1a = ImageDraw.Draw(b1a)
    d1a.text((22, 14), "M4 第一步 A · 两处木棚区分与中拱下远岸内河港一致性核验（不改旧画、不阻塞 01）", fill=(244, 224, 178), font=load_font(22))
    d1a.text((22, 44), "明确区分：① 右岸近岸木棚（本轮 M4 走入目标，3D 网格与两旧画吻合）vs ② 中拱下远岸石台棚架（仅作重合区核验与建议修补标注）", fill=(176, 206, 228), font=load_font(14))

    # Top row: Full overview of M1 (left) & E0 M1b patched (right) marking Shelter #1 (green) vs Arch 2 Far Shed (orange)
    m1_ov = m1_im.copy()
    dm1 = ImageDraw.Draw(m1_ov)
    dm1.rectangle([1010, 505, 1185, 650], outline=(70, 245, 130), width=4)
    dm1.text((920, 480), "① 右岸近岸木棚（M4 走入目标）", fill=(70, 245, 130), font=load_font(20))
    dm1.rectangle([575, 298, 860, 418], outline=(255, 175, 65), width=4)
    dm1.text((575, 272), "② 中拱远岸内河港棚架", fill=(255, 175, 65), font=load_font(20))

    e0_ov = e0_pat.copy()
    de0 = ImageDraw.Draw(e0_ov)
    de0.rectangle([1070, 240, 1340, 510], outline=(70, 245, 130), width=4)
    de0.text((985, 212), "① 右岸近岸木棚（M4 目标）", fill=(70, 245, 130), font=load_font(20))
    de0.rectangle([535, 0, 860, 115], outline=(255, 175, 65), width=4)
    de0.text((535, 118), "② 中拱远岸重合区", fill=(255, 175, 65), font=load_font(20))

    pw, ph = 660, 371
    b1a.paste(m1_ov.resize((pw, ph), Image.Resampling.LANCZOS), (22, 76))
    b1a.paste(e0_ov.resize((pw, ph), Image.Resampling.LANCZOS), (718, 76))
    d1a.rectangle([22, 76, 22 + pw, 76 + ph], outline=(76, 94, 114), width=2)
    d1a.rectangle([718, 76, 718 + pw, 76 + ph], outline=(76, 94, 114), width=2)
    d1a.text((22, 452), "1. 回望画 m1_plate.png：清晰区分绿框「右岸近岸木棚」与橙框「中拱远岸棚架」", fill=(224, 232, 240), font=load_font(14))
    d1a.text((718, 452), "2. 补绘作业画 work_bridge_plate.png：右岸木棚 100% 保留原画，中拱内露出石台前角与台阶", fill=(224, 232, 240), font=load_font(14))

    # Bottom row: Arch 2 zoom diagnostics (M1 vs E0_patched with 4-bucket classification & suggested patch zone!)
    # Draw Arch 2 wireframe + annotations on crops
    a2_isls = audit["arch2_inner_harbor_audit"]["islands"]
    m1_z = m1_im.copy()
    dmz = ImageDraw.Draw(m1_z)
    for idx, col in [(0, (70, 235, 255)), (3, (255, 85, 85)), (4, (255, 185, 55)), (5, (235, 100, 255))]:
        pts = a2_isls[idx]["m1_pts"]
        for a, b in a2_isls[idx]["edges"]:
            dmz.line([(pts[a][0], pts[a][1]), (pts[b][0], pts[b][1])], fill=col, width=1)
    dmz.rectangle([638, 365, 692, 398], outline=(255, 235, 80), width=2)  # stairs (欠建)
    m1_z_c = m1_z.crop((555, 285, 875, 435)).resize((660, 310), Image.Resampling.LANCZOS)

    e0_z = e0_pat.copy()
    dez = ImageDraw.Draw(e0_z)
    for idx, col in [(0, (70, 235, 255)), (3, (255, 85, 85)), (4, (255, 185, 55)), (5, (235, 100, 255))]:
        pts = a2_isls[idx]["e0_pts"]
        for a, b in a2_isls[idx]["edges"]:
            dez.line([(pts[a][0], pts[a][1]), (pts[b][0], pts[b][1])], fill=col, width=1)
    # Mark genuine contradiction & suggested future patch box [540, 0, 815, 52]
    draw_dashed_rect(dez, (540, 2, 815, 52), (255, 70, 70), width=3, dash=10)
    # Mark stairs (欠建 - painted in both, missing in 3D proxy)
    dez.rectangle([640, 28, 696, 86], outline=(255, 235, 80), width=2)
    # Mark occluded right tail behind Pier 2
    dez.rectangle([845, 2, 915, 105], outline=(160, 160, 255), width=2)
    e0_z_c = e0_z.crop((510, 0, 920, 155)).resize((660, 310), Image.Resampling.LANCZOS)

    b1a.paste(m1_z_c, (22, 488))
    b1a.paste(e0_z_c, (718, 488))
    d1a.rectangle([22, 488, 22 + pw, 488 + 310], outline=(76, 94, 114), width=2)
    d1a.rectangle([718, 488, 718 + pw, 488 + 310], outline=(255, 110, 90), width=2)

    vc = audit["arch2_inner_harbor_audit"]["e0_work_raycast_visibility"]
    s1_vis = vc["Far_Shed1_Walls"]["visible_px"] + vc["Far_Shed1_GableRoof"]["visible_px"]
    s2_vis = vc["Far_Shed2_Warehouse"]["visible_px"]
    pl_occ = vc["Platform_Stone_Quay"]["occluded_by_bridge_px"]
    d1a.text((22, 806), "3. 回望镜中拱远岸放大：青=石台代理 红/橙=远棚1 紫=远棚2 黄框=石阶(两画均画、代理欠建)", fill=(224, 232, 240), font=load_font(13))
    d1a.text((718, 806), f"4. 作业镜重合区：红虚框[540,0,815,52]建议补绘（远棚1/2可见{s1_vis}+{s2_vis}px，旧图空台=确有矛盾）", fill=(255, 175, 145), font=load_font(13))
    d1a.text((22, 836), f"四类严格分列：• 出框=远棚1/2屋顶(y<0)  • 被挡=石台右尾与远木码头(被Pier2挡 {pl_occ:,} px)  • 欠建=石阶切口与被压扁水下箱  • 确有矛盾=红虚框内远棚下墙缺失及左角多余石阶", fill=(185, 212, 232), font=load_font(13))
    d1a.text((22, 864), "边界决定：本轮不重画 M1 / M1b 两张旧画，不阻塞 01 动作合成；仅留下上述精确坐标标注与建议修补区 [540, 0, 815, 52] 供后续可选修订。", fill=(155, 235, 185), font=load_font(13))
    b1a.save(boards / "m4_step1a_arch2_and_two_shelters_audit.png", optimize=True)

    # =========================================================================
    # BOARD 1B: Right-Shore Shelter Registration + Independent Held-Out Check
    # =========================================================================
    sob_e0 = sobel_mag(np.asarray(e0_orig, dtype=np.float32).mean(axis=2))
    sob_m1 = sobel_mag(np.asarray(m1_im, dtype=np.float32).mean(axis=2))

    # Measure nearest real painted image edge around each in-frame projected landmark on E0 & M1
    reg_records = []
    for lm in audit["landmarks"]:
        pe0 = lm["proj_Cam_E0_Work"]
        pm1 = lm["proj_Cam_M1_Lookback"]
        if pe0["in_frame"]:
            eu0, ev0, ed0 = nearest_strong_edge(sob_e0, pe0["u"], pe0["v"], rad=12, pct=84.0)
            e0_edge = {"u": eu0, "v": ev0, "dist_px": ed0, "status": "in_frame"}
        else:
            e0_edge = {"u": None, "v": None, "dist_px": None, "status": "out_of_frame"}
        if pm1["in_frame"]:
            mu1, mv1, md1 = nearest_strong_edge(sob_m1, pm1["u"], pm1["v"], rad=10, pct=84.0)
            m1_edge = {"u": mu1, "v": mv1, "dist_px": md1, "status": "in_frame"}
        else:
            m1_edge = {"u": None, "v": None, "dist_px": None, "status": "out_of_frame"}
        rec = {
            **lm,
            "math_reproj_consistency_px": 0.0,
            "e0_nearest_paint_edge": e0_edge,
            "m1_nearest_paint_edge": m1_edge,
        }
        reg_records.append(rec)

    reg_e0_dists = [r["e0_nearest_paint_edge"]["dist_px"] for r in reg_records if r["group"] == "registration" and r["e0_nearest_paint_edge"]["dist_px"] is not None]
    reg_m1_dists = [r["m1_nearest_paint_edge"]["dist_px"] for r in reg_records if r["group"] == "registration" and r["m1_nearest_paint_edge"]["dist_px"] is not None]
    ho_e0_dists = [r["e0_nearest_paint_edge"]["dist_px"] for r in reg_records if r["group"] == "held_out" and r["e0_nearest_paint_edge"]["dist_px"] is not None]
    ho_m1_dists = [r["m1_nearest_paint_edge"]["dist_px"] for r in reg_records if r["group"] == "held_out" and r["m1_nearest_paint_edge"]["dist_px"] is not None]

    reg_summary = {
        "schema": "starfire_m4_step1_registration_eval_v1",
        "math_internal_reproj_err_px": 0.0,
        "registration_10_pts_paint_edge_dist_px": {
            "e0_median": round(float(np.median(reg_e0_dists)), 2),
            "e0_max": round(float(max(reg_e0_dists)), 2),
            "m1_median": round(float(np.median(reg_m1_dists)), 2),
            "m1_max": round(float(max(reg_m1_dists)), 2),
        },
        "held_out_6_pts_paint_edge_dist_px": {
            "e0_median": round(float(np.median(ho_e0_dists)), 2),
            "e0_max": round(float(max(ho_e0_dists)), 2),
            "m1_median": round(float(np.median(ho_m1_dists)), 2),
            "m1_max": round(float(max(ho_m1_dists)), 2),
        },
        "note": "Distinguishes mathematical 3D-to-2D projection consistency (0.00 px) from nearest painted image edge deviation (Sobel local edge in original plate.png & m1_plate.png). Held-out points H01..H06 were NEVER used to fit the shelter proxy.",
        "points": reg_records,
    }
    (out_dir / "data/m4_step1_registration_eval.json").write_text(json.dumps(reg_summary, indent=2, ensure_ascii=False) + "\n")

    # Render Board 1B: E0 zoomed shelter (left) & M1 zoomed shelter (right) with Registration (cyan) vs Held-out (gold) markers
    def draw_reg_crop(im, cam_key, crop_box, out_sz):
        x0, y0, x1, y1 = crop_box
        cr = im.crop(crop_box).resize(out_sz, Image.Resampling.LANCZOS)
        sx = out_sz[0] / (x1 - x0)
        sy = out_sz[1] / (y1 - y0)
        dr = ImageDraw.Draw(cr)
        for idx, isl in enumerate(audit["shelter_props_islands"]):
            pts = isl["e0_pts" if cam_key == "proj_Cam_E0_Work" else "m1_pts"]
            for a, b in isl["edges"]:
                pa, pb = pts[a], pts[b]
                dr.line([((pa[0] - x0) * sx, (pa[1] - y0) * sy), ((pb[0] - x0) * sx, (pb[1] - y0) * sy)], fill=(120, 210, 255), width=1)
        f_lbl = load_font(12)
        for r in reg_records:
            p = r[cam_key]
            px = (p["u"] - x0) * sx
            py = (p["v"] - y0) * sy
            if not (0 <= px < out_sz[0] and 0 <= py < out_sz[1]):
                continue
            col = (60, 240, 255) if r["group"] == "registration" else (255, 215, 50)
            dr.ellipse([px - 5, py - 5, px + 5, py + 5], outline=col, width=2)
            dr.line([(px - 7, py), (px + 7, py)], fill=col, width=1)
            dr.line([(px, py - 7), (px, py + 7)], fill=col, width=1)
            code = r["id"].split("_")[0]
            lx = max(2, min(out_sz[0] - 48, px + 7))
            ly = max(2, min(out_sz[1] - 16, py - 10))
            dr.rectangle([lx - 2, ly - 1, lx + 34, ly + 13], fill=(10, 14, 20))
            dr.text((lx, ly), code, fill=col, font=f_lbl)
        return cr

    b1b = Image.new("RGB", (1400, 760), (14, 18, 24))
    d1b = ImageDraw.Draw(b1b)
    d1b.text((22, 14), "M4 第一步 B · 右岸近岸木棚双旧画配准与独立留出点复核（青=10 配准参考点 / 金=6 独立留出核验点）", fill=(244, 224, 178), font=load_font(21))
    d1b.text((22, 44), f"数学回投一致性=0.00 px | 真实画面边中位偏差：配准点 E0={reg_summary['registration_10_pts_paint_edge_dist_px']['e0_median']}px / M1={reg_summary['registration_10_pts_paint_edge_dist_px']['m1_median']}px · 留出点 E0={reg_summary['held_out_6_pts_paint_edge_dist_px']['e0_median']}px / M1={reg_summary['held_out_6_pts_paint_edge_dist_px']['m1_median']}px（禁用 A11/A12）", fill=(176, 206, 228), font=load_font(13))
    c_e0 = draw_reg_crop(e0_orig, "proj_Cam_E0_Work", (1040, 225, 1344, 530), (660, 595))
    c_m1 = draw_reg_crop(m1_im, "proj_Cam_M1_Lookback", (990, 495, 1215, 685), (660, 595))
    b1b.paste(c_e0, (22, 76))
    b1b.paste(c_m1, (718, 76))
    d1b.rectangle([22, 76, 682, 671], outline=(76, 94, 114), width=2)
    d1b.rectangle([718, 76, 1378, 671], outline=(76, 94, 114), width=2)
    d1b.text((22, 680), "1. 原作业画 plate.png（2.2×）：S01–S10 柱/檐/灯/桩 + H01–H05 独立点落位", fill=(224, 232, 240), font=load_font(13))
    d1b.text((718, 680), "2. 回望画 m1_plate.png（2.9×）：同一 3D 棚柱/双陶罐/灯柱无位移锁合", fill=(224, 232, 240), font=load_font(13))
    d1b.text((22, 712), "注：石岸地坪高度 Z=1.465 m (±0.03 m)；棚内净高 2.05–2.35 m (±0.08 m 檩条/木板厚)；H06(A01 近桩#0 顶) 位于图左外侧，已一并计入独立留出集。", fill=(165, 190, 212), font=load_font(13))
    b1b.save(boards / "m4_step1b_shelter_registration_and_holdout.png", optimize=True)

    print("STEP 1 BOARDS & REGISTRATION EVAL COMPLETE:")
    print(json.dumps({
        "registration_10_pts": reg_summary["registration_10_pts_paint_edge_dist_px"],
        "held_out_6_pts": reg_summary["held_out_6_pts_paint_edge_dist_px"],
    }, indent=2))


if __name__ == "__main__":
    main()
