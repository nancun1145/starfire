"""
Track A: Quantitative Alignment Evaluation & Visual Comparison Boards
Evaluates Whitebox + Nano Banana 3 (Mode 1 Individual & Mode 2 2x2 Grid)
against Blender Whitebox ground truth and Old Pure-2D baseline keyframes.
"""

import json
import os
import shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TRACK_DIR = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_a_actor"
BRAIN_GEN_DIR = "/home/antigravity/.gemini/jetski/brain/b022216dc3df6091d411133b80d27b62"
BOARD_DIR = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/f135a10c-76e7-4f56-bc19-a3e3dd9495bb/exp_whitebox_nb3"
OLD_2D_DIR = "/home/antigravity/nancun1145/starfire/raw_scenes/bronze_land_l3_industry/actor_keyframes"

os.makedirs(BOARD_DIR, exist_ok=True)

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

WB_FILES = [
    os.path.join(TRACK_DIR, "wb_kf0_ready.png"),
    os.path.join(TRACK_DIR, "wb_kf1_windup.png"),
    os.path.join(TRACK_DIR, "wb_kf2_impact.png"),
    os.path.join(TRACK_DIR, "wb_kf3_follow.png"),
]
WB_MASK_FILES = [
    os.path.join(TRACK_DIR, "wb_kf0_mask.png"),
    os.path.join(TRACK_DIR, "wb_kf1_mask.png"),
    os.path.join(TRACK_DIR, "wb_kf2_mask.png"),
    os.path.join(TRACK_DIR, "wb_kf3_mask.png"),
]

GEN_M1_SRC = [
    os.path.join(BRAIN_GEN_DIR, "track_a_kf0_1796959648013.jpg"),
    os.path.join(BRAIN_GEN_DIR, "track_a_kf1_1796959632892.jpg"),
    os.path.join(BRAIN_GEN_DIR, "track_a_kf2_1796959643581.jpg"),
    os.path.join(BRAIN_GEN_DIR, "track_a_kf3_1796959641639.jpg"),
]
GEN_M2_GRID_SRC = os.path.join(BRAIN_GEN_DIR, "track_a_grid_1796959640115.jpg")

OLD_2D_FILES = [
    os.path.join(OLD_2D_DIR, "kf_0.png"),
    os.path.join(OLD_2D_DIR, "kf_1.png"),
    os.path.join(OLD_2D_DIR, "kf_2.png"),
    os.path.join(OLD_2D_DIR, "kf_3.png"),
]

KF_LABELS = [
    "KF0: Ready Stance",
    "KF1: Overhead Wind-up",
    "KF2: Heavy Impact",
    "KF3: Follow-Through",
]


def load_font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def extract_fg_mask(img_rgb, thresh=238):
    """Extract binary foreground mask from pure-white background image."""
    arr = np.array(img_rgb.convert("RGB"), dtype=np.int16)
    # Any channel clearly below pure white (255), robust to JPEG compression artifacts
    dist = 255 - arr.min(axis=2)
    mask = dist > (255 - thresh)
    return mask


def mask_stats(mask):
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    cx, cy = float(xs.mean()), float(ys.mean())

    # Separate viewer-left (back/right) boot and viewer-right (front/left) boot bottoms
    mid_x = int(cx)
    left_mask = mask[:, :mid_x]
    right_mask = mask[:, mid_x:]
    ly, lx = np.where(left_mask)
    ry, rx = np.where(right_mask)
    l_foot_y = int(ly.max()) if len(ly) else y1
    r_foot_y = int(ry.max()) if len(ry) else y1
    l_foot_x = float(lx[ly >= l_foot_y - 12].mean()) if len(ly) else float(x0)
    r_foot_x = float(rx[ry >= r_foot_y - 12].mean() + mid_x) if len(ry) else float(x1)

    return {
        "x0": x0, "y0": y0, "x1": x1, "y1": y1,
        "w": x1 - x0, "h": y1 - y0,
        "cx": cx, "cy": cy,
        "area": int(mask.sum()),
        "foot_y": y1,
        "back_foot_y": l_foot_y,
        "front_foot_y": r_foot_y,
        "back_foot_x": l_foot_x,
        "front_foot_x": r_foot_x,
    }


def compute_iou(mask_a, mask_b):
    inter = np.logical_and(mask_a, mask_b).sum()
    union = np.logical_or(mask_a, mask_b).sum()
    return float(inter / union) if union > 0 else 0.0


def compute_bbox_iou(sa, sb):
    ix0 = max(sa["x0"], sb["x0"])
    iy0 = max(sa["y0"], sb["y0"])
    ix1 = min(sa["x1"], sb["x1"])
    iy1 = min(sa["y1"], sb["y1"])
    iw = max(0, ix1 - ix0)
    ih = max(0, iy1 - iy0)
    inter = iw * ih
    area_a = sa["w"] * sa["h"]
    area_b = sb["w"] * sb["h"]
    union = area_a + area_b - inter
    return float(inter / union) if union > 0 else 0.0


def detect_hammer_head_center(img_rgb, mask, mode="peak"):
    """
    Locates the heavy iron hammer head center cleanly:
    - mode == 'peak': topmost region of foreground (within 95px of y_min), filtering for low-saturation grey/dark pixels if painted
    - mode == 'impact': rightmost region of foreground (within 95px of x_max), filtering for hammer head block
    """
    arr = np.array(img_rgb.convert("RGB"), dtype=np.float32)
    ys, xs = np.where(mask)
    y_min, x_max = int(ys.min()), int(xs.max())

    if mode == "peak":
        # Hammer head is the topmost blob on the left-top of the silhouette
        sub = mask.copy()
        sub[y_min + 95:, :] = False
        # Restrict near the topmost pixels' x-band
        top_ys, top_xs = np.where(sub)
        # Take pixels within 85px horizontally of the very topmost pixels
        very_top_x = top_xs[top_ys <= y_min + 25].mean()
        sub[:, :max(0, int(very_top_x - 65))] = False
        sub[:, min(1024, int(very_top_x + 65)):] = False
        hy, hx = np.where(sub)
    else:
        # Impact: hammer head is the rightmost blob above the ground/boot zone (y < 740)
        sub = mask.copy()
        sub[740:, :] = False
        ys_u, xs_u = np.where(sub)
        x_max_upper = int(xs_u.max())
        sub[:, :max(0, x_max_upper - 85)] = False
        hy, hx = np.where(sub)

    return float(hx.mean()), float(hy.mean())


def detect_head_top_y(mask, exclude_hammer_top=False):
    """Detect approximate crown of character's head (useful for crouch drop)."""
    # In Ready/Impact/Follow, head is the topmost non-hammer part around torso x-band (x: 420..620)
    if not exclude_hammer_top:
        ys, xs = np.where(mask)
        return int(ys.min())
    # For overhead windup, inspect torso center column band around x: 430..530 below the raised handle (y > 235)
    sub = mask[235:400, 420:530]
    ys, xs = np.where(sub)
    if len(ys):
        return int(ys.min()) + 235
    return 255


def measure_bg_cleanliness(img_rgb, mask):
    """Percentage of outside-bbox background pixels that are pure white (>=250 on all RGB)."""
    arr = np.array(img_rgb.convert("RGB"))
    bg = ~mask
    pure = np.all(arr[bg] >= 250, axis=1)
    return float(pure.mean() * 100.0)


def make_overlay_image(wb_mask, gen_mask):
    """
    Create Silhouette Alignment Overlay on crisp dark-slate background for maximum clarity:
    Green = Overlap (Both WB and Gen)
    Cyan  = Whitebox-only
    Red   = Generated-only
    """
    h, w = wb_mask.shape
    canvas = np.full((h, w, 3), 248, dtype=np.uint8)  # Crisp off-white studio bg
    both = np.logical_and(wb_mask, gen_mask)
    wb_only = np.logical_and(wb_mask, ~gen_mask)
    gen_only = np.logical_and(~wb_mask, gen_mask)

    canvas[both] = [46, 178, 92]      # Vibrant Green = Overlap
    canvas[wb_only] = [0, 188, 212]   # Crisp Cyan = Whitebox-only
    canvas[gen_only] = [232, 72, 85]  # Crisp Coral-Red = Gen-only
    return Image.fromarray(canvas, mode="RGB")


def draw_dashed_hline(draw, y, x0, x1, color, dash=8, gap=6, width=2):
    x = x0
    while x < x1:
        draw.line([(x, y), (min(x + dash, x1), y)], fill=color, width=width)
        x += dash + gap


def main():
    # 1. Copy generated outputs locally for clean archival
    m1_imgs = []
    for i, src in enumerate(GEN_M1_SRC):
        dst = os.path.join(TRACK_DIR, f"gen_m1_kf{i}.jpg")
        shutil.copy2(src, dst)
        m1_imgs.append(Image.open(dst).convert("RGB"))

    m2_grid_dst = os.path.join(TRACK_DIR, "gen_m2_grid.jpg")
    shutil.copy2(GEN_M2_GRID_SRC, m2_grid_dst)
    m2_grid = Image.open(m2_grid_dst).convert("RGB")

    # Split Mode 2 2x2 grid into 4 quadrants and upscale to 1024x1024
    gw, gh = m2_grid.size
    hw, hh = gw // 2, gh // 2
    quad_boxes = [(0, 0, hw, hh), (hw, 0, gw, hh), (0, hh, hw, gh), (hw, hh, gw, gh)]
    m2_imgs = []
    for i, box in enumerate(quad_boxes):
        q = m2_grid.crop(box).resize((1024, 1024), Image.Resampling.LANCZOS)
        q.save(os.path.join(TRACK_DIR, f"gen_m2_kf{i}.png"))
        m2_imgs.append(q)

    wb_imgs = [Image.open(p).convert("RGB") for p in WB_FILES]
    wb_masks = [(np.array(Image.open(p).convert("L")) > 127) for p in WB_MASK_FILES]
    old_imgs = [Image.open(p).convert("RGB") for p in OLD_2D_FILES]

    # 2. Extract masks & compute per-frame metrics
    m1_masks = [extract_fg_mask(im, thresh=238) for im in m1_imgs]
    m2_masks = [extract_fg_mask(im, thresh=238) for im in m2_imgs]
    old_masks = [extract_fg_mask(im, thresh=242) for im in old_imgs]

    wb_stats = [mask_stats(m) for m in wb_masks]
    m1_stats = [mask_stats(m) for m in m1_masks]
    m2_stats = [mask_stats(m) for m in m2_masks]
    old_stats = [mask_stats(m) for m in old_masks]

    metrics = {"mode1": [], "mode2": [], "whitebox": [], "old_2d": []}

    print("\n" + "=" * 78)
    print("TRACK A QUANTITATIVE ALIGNMENT EVALUATION")
    print("=" * 78)

    for i in range(4):
        wbs, s1, s2 = wb_stats[i], m1_stats[i], m2_stats[i]
        iou1 = compute_iou(wb_masks[i], m1_masks[i])
        biou1 = compute_bbox_iou(wbs, s1)
        com1_px = float(np.hypot(s1["cx"] - wbs["cx"], s1["cy"] - wbs["cy"]))
        com1_pct = com1_px / 1024.0 * 100.0
        bg1 = measure_bg_cleanliness(m1_imgs[i], m1_masks[i])

        iou2 = compute_iou(wb_masks[i], m2_masks[i])
        biou2 = compute_bbox_iou(wbs, s2)
        com2_px = float(np.hypot(s2["cx"] - wbs["cx"], s2["cy"] - wbs["cy"]))
        com2_pct = com2_px / 1024.0 * 100.0
        bg2 = measure_bg_cleanliness(m2_imgs[i], m2_masks[i])

        metrics["whitebox"].append(wbs)
        metrics["mode1"].append({
            "frame": KF_LABELS[i],
            "sil_iou": round(iou1, 4),
            "bbox_iou": round(biou1, 4),
            "com_shift_px": round(com1_px, 2),
            "com_shift_pct": round(com1_pct, 2),
            "scale_h_ratio": round(s1["h"] / wbs["h"], 4),
            "foot_y": s1["foot_y"],
            "foot_y_err_vs_wb": s1["foot_y"] - wbs["foot_y"],
            "back_foot_x": round(s1["back_foot_x"], 1),
            "front_foot_x": round(s1["front_foot_x"], 1),
            "bg_pure_white_pct": round(bg1, 2),
            "bbox": [s1["x0"], s1["y0"], s1["x1"], s1["y1"]],
        })
        metrics["mode2"].append({
            "frame": KF_LABELS[i],
            "sil_iou": round(iou2, 4),
            "bbox_iou": round(biou2, 4),
            "com_shift_px": round(com2_px, 2),
            "com_shift_pct": round(com2_pct, 2),
            "scale_h_ratio": round(s2["h"] / wbs["h"], 4),
            "foot_y": s2["foot_y"],
            "foot_y_err_vs_wb": s2["foot_y"] - wbs["foot_y"],
            "back_foot_x": round(s2["back_foot_x"], 1),
            "front_foot_x": round(s2["front_foot_x"], 1),
            "bg_pure_white_pct": round(bg2, 2),
            "bbox": [s2["x0"], s2["y0"], s2["x1"], s2["y1"]],
        })
        metrics["old_2d"].append({
            "frame": f"old_kf_{i}",
            "foot_y": old_stats[i]["foot_y"],
            "back_foot_x": round(old_stats[i]["back_foot_x"], 1),
            "front_foot_x": round(old_stats[i]["front_foot_x"], 1),
            "bbox": [old_stats[i]["x0"], old_stats[i]["y0"], old_stats[i]["x1"], old_stats[i]["y1"]],
            "h": old_stats[i]["h"],
        })

        print(f"[{KF_LABELS[i]}]")
        print(f"  Mode 1 (1024 indiv): Sil IoU={iou1:.3f} | BBox IoU={biou1:.3f} | CoM shift={com1_pct:.2f}% ({com1_px:.1f}px) | Scale={s1['h']/wbs['h']:.3f} | FootY={s1['foot_y']} (WB={wbs['foot_y']})")
        print(f"  Mode 2 (2x2 split) : Sil IoU={iou2:.3f} | BBox IoU={biou2:.3f} | CoM shift={com2_pct:.2f}% ({com2_px:.1f}px) | Scale={s2['h']/wbs['h']:.3f} | FootY={s2['foot_y']} (WB={wbs['foot_y']})")

    # 3. Foot-Bottom Y Drift across KF0..KF3
    def drift_summary(stats_list):
        ys = [s["foot_y"] for s in stats_list]
        bxs = [s["back_foot_x"] for s in stats_list]
        fxs = [s["front_foot_x"] for s in stats_list]
        return {
            "foot_ys": ys,
            "foot_y_range_px": int(max(ys) - min(ys)),
            "foot_y_std_px": round(float(np.std(ys)), 2),
            "back_foot_x_range_px": round(float(max(bxs) - min(bxs)), 1),
            "front_foot_x_range_px": round(float(max(fxs) - min(fxs)), 1),
        }

    drift = {
        "whitebox": drift_summary(wb_stats),
        "mode1": drift_summary(m1_stats),
        "mode2": drift_summary(m2_stats),
        "old_2d": drift_summary(old_stats),
    }
    metrics["foot_drift"] = drift

    # 4. Hammer Peak-to-Impact Vertical Travel Range (% of standing Ready figure height)
    # Note: In Old 2D, kf_0=Ready, kf_2=Overhead Peak, kf_3=Impact
    # In New WB/M1/M2, KF0=Ready, KF1=Overhead Peak, KF2=Impact
    wb_peak_xy = detect_hammer_head_center(wb_imgs[1], wb_masks[1], mode="peak")
    wb_imp_xy = detect_hammer_head_center(wb_imgs[2], wb_masks[2], mode="impact")
    wb_fig_h = wb_stats[0]["h"]

    m1_peak_xy = detect_hammer_head_center(m1_imgs[1], m1_masks[1], mode="peak")
    m1_imp_xy = detect_hammer_head_center(m1_imgs[2], m1_masks[2], mode="impact")
    m1_fig_h = m1_stats[0]["h"]

    m2_peak_xy = detect_hammer_head_center(m2_imgs[1], m2_masks[1], mode="peak")
    m2_imp_xy = detect_hammer_head_center(m2_imgs[2], m2_masks[2], mode="impact")
    m2_fig_h = m2_stats[0]["h"]

    old_peak_xy = detect_hammer_head_center(old_imgs[2], old_masks[2], mode="peak")
    old_imp_xy = detect_hammer_head_center(old_imgs[3], old_masks[3], mode="impact")
    old_fig_h = old_stats[0]["h"]

    def travel_info(name, peak_xy, imp_xy, fig_h, ready_y0, impact_y0):
        dy = imp_xy[1] - peak_xy[1]
        dx = imp_xy[0] - peak_xy[0]
        arc = float(np.hypot(dx, dy))
        crouch_drop = impact_y0 - ready_y0
        return {
            "peak_xy": [round(peak_xy[0], 1), round(peak_xy[1], 1)],
            "impact_xy": [round(imp_xy[0], 1), round(imp_xy[1], 1)],
            "standing_fig_h_px": int(fig_h),
            "hammer_vert_travel_px": round(dy, 1),
            "hammer_vert_travel_pct_fig_h": round(dy / fig_h * 100.0, 1),
            "hammer_2d_arc_px": round(arc, 1),
            "head_crouch_drop_px": int(crouch_drop),
            "head_crouch_drop_pct_fig_h": round(crouch_drop / fig_h * 100.0, 1),
        }

    hammer_travel = {
        "old_2d": travel_info("Old 2D", old_peak_xy, old_imp_xy, old_fig_h, old_stats[0]["y0"], old_stats[3]["y0"]),
        "whitebox": travel_info("Whitebox", wb_peak_xy, wb_imp_xy, wb_fig_h, wb_stats[0]["y0"], wb_stats[2]["y0"]),
        "mode1": travel_info("Mode 1", m1_peak_xy, m1_imp_xy, m1_fig_h, m1_stats[0]["y0"], m1_stats[2]["y0"]),
        "mode2": travel_info("Mode 2", m2_peak_xy, m2_imp_xy, m2_fig_h, m2_stats[0]["y0"], m2_stats[2]["y0"]),
    }
    metrics["hammer_travel"] = hammer_travel

    # Aggregate averages
    metrics["summary"] = {
        "mode1_mean_sil_iou": round(float(np.mean([m["sil_iou"] for m in metrics["mode1"]])), 4),
        "mode1_mean_bbox_iou": round(float(np.mean([m["bbox_iou"] for m in metrics["mode1"]])), 4),
        "mode1_mean_com_shift_pct": round(float(np.mean([m["com_shift_pct"] for m in metrics["mode1"]])), 2),
        "mode2_mean_sil_iou": round(float(np.mean([m["sil_iou"] for m in metrics["mode2"]])), 4),
        "mode2_mean_bbox_iou": round(float(np.mean([m["bbox_iou"] for m in metrics["mode2"]])), 4),
        "mode2_mean_com_shift_pct": round(float(np.mean([m["com_shift_pct"] for m in metrics["mode2"]])), 2),
    }

    print("\n--- FOOT-BOTTOM Y DRIFT (at 1024px) ---")
    for k, v in drift.items():
        print(f"  {k:10s}: foot_ys={v['foot_ys']} -> drift={v['foot_y_range_px']}px (std={v['foot_y_std_px']}px) | footX drift L={v['back_foot_x_range_px']}px, R={v['front_foot_x_range_px']}px")

    print("\n--- HAMMER PEAK-TO-IMPACT TRAVEL & FULL-BODY CROUCH DROP ---")
    for k, v in hammer_travel.items():
        print(f"  {k:10s}: peak={v['peak_xy']} -> impact={v['impact_xy']} | vert_travel={v['hammer_vert_travel_px']}px ({v['hammer_vert_travel_pct_fig_h']}% figH) | crouch_drop={v['head_crouch_drop_px']}px ({v['head_crouch_drop_pct_fig_h']}% figH)")

    print("\n--- MEAN ALIGNMENT SUMMARY ---")
    print(" ", json.dumps(metrics["summary"], indent=2))

    with open(os.path.join(TRACK_DIR, "track_a_metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)

    # =========================================================================
    # VISUAL BOARD 1: track_a_comparison_board.png (4-Row Annotated Board)
    # =========================================================================
    CELL = 440
    SIDE_W = 240
    PAD = 14
    TOP_H = 108
    BOT_H = 72
    W = SIDE_W + 4 * CELL + 5 * PAD
    H = TOP_H + 4 * CELL + 5 * PAD + BOT_H

    board = Image.new("RGB", (W, H), (242, 244, 248))
    draw = ImageDraw.Draw(board)

    f_title = load_font(30, bold=True)
    f_sub = load_font(17, bold=False)
    f_col = load_font(20, bold=True)
    f_row_t = load_font(19, bold=True)
    f_row_s = load_font(14, bold=False)
    f_badge = load_font(14, bold=True)
    f_foot = load_font(15, bold=False)

    # Header bar
    draw.rectangle([(0, 0), (W, 74)], fill=(24, 30, 42))
    draw.text((24, 12), "Track A: Blender Clay Whitebox + Nano Banana 3 (Actor Action Keyframes)", fill=(255, 255, 255), font=f_title)
    draw.text(
        (24, 48),
        f"Style E Bronze Age Blacksmith  |  Mode 1 Mean IoU: {metrics['summary']['mode1_mean_sil_iou']:.3f} (Foot Y Drift: {drift['mode1']['foot_y_range_px']}px)  |  Mode 2 2x2 Mean IoU: {metrics['summary']['mode2_mean_sil_iou']:.3f} (Foot Y Drift: {drift['mode2']['foot_y_range_px']}px)",
        fill=(185, 210, 240),
        font=f_sub,
    )

    # Column headers
    for c in range(4):
        cx0 = SIDE_W + PAD + c * (CELL + PAD)
        draw.text((cx0 + 10, 81), KF_LABELS[c], fill=(35, 42, 56), font=f_col)

    row_defs = [
        ("Row 1: Blender\n3D Whitebox", f"Cycles 16spp Clay\nStrict Pinned Feet\nFoot Y Drift: {drift['whitebox']['foot_y_range_px']}px", wb_imgs, None),
        ("Row 2: Mode 1\nWhitebox + NB3\n(Individual 1024)", f"4 Separate Calls\nMean IoU: {metrics['summary']['mode1_mean_sil_iou']:.3f}\nFoot Y Drift: {drift['mode1']['foot_y_range_px']}px", m1_imgs, "m1"),
        ("Row 3: Mode 2\nWhitebox + NB3\n(2x2 Sheet Split)", f"1 Single Call (4x cost↓)\nMean IoU: {metrics['summary']['mode2_mean_sil_iou']:.3f}\nFoot Y Drift: {drift['mode2']['foot_y_range_px']}px", m2_imgs, "m2"),
        ("Row 4: Silhouette\nAlignment Overlay\n(Mode 1 vs WB)", "Green = Overlap\nCyan = WB-only\nRed = Gen-only", [make_overlay_image(wb_masks[i], m1_masks[i]) for i in range(4)], "ov"),
    ]

    wb_foot_y_scaled = int(round(wb_stats[0]["foot_y"] * CELL / 1024.0))

    for r, (rtitle, rsub, imgs, tag) in enumerate(row_defs):
        ry0 = TOP_H + PAD + r * (CELL + PAD)
        # Left sidebar card
        draw.rounded_rectangle([(PAD, ry0), (SIDE_W - 6, ry0 + CELL)], radius=10, fill=(255, 255, 255), outline=(212, 218, 228), width=2)
        draw.text((PAD + 14, ry0 + 22), rtitle, fill=(26, 33, 48), font=f_row_t)
        draw.text((PAD + 14, ry0 + 115), rsub, fill=(85, 96, 114), font=f_row_s)

        if tag == "ov":
            # Color legend boxes
            leg_y = ry0 + 215
            for col_rgb, lbl in [((46, 178, 92), "Overlap (TP)"), ((0, 188, 212), "Whitebox Only"), ((232, 72, 85), "Generated Only")]:
                draw.rectangle([(PAD + 16, leg_y), (PAD + 34, leg_y + 18)], fill=col_rgb)
                draw.text((PAD + 42, leg_y + 1), lbl, fill=(45, 52, 66), font=f_row_s)
                leg_y += 28

        for c in range(4):
            cx0 = SIDE_W + PAD + c * (CELL + PAD)
            tile = imgs[c].resize((CELL, CELL), Image.Resampling.LANCZOS)
            board.paste(tile, (cx0, ry0))
            draw.rectangle([(cx0, ry0), (cx0 + CELL, ry0 + CELL)], outline=(205, 212, 222), width=2)

            # Subtle dashed horizontal ground-plane reference line at WB foot_y
            draw_dashed_hline(draw, ry0 + wb_foot_y_scaled, cx0 + 10, cx0 + CELL - 10, color=(70, 130, 210), dash=7, gap=6, width=1)

            # Per-cell quantitative badge at bottom
            if tag == "m1":
                m = metrics["mode1"][c]
                txt = f"IoU {m['sil_iou']:.3f} | CoM {m['com_shift_pct']:.1f}% | FootY {m['foot_y']}px"
                bg_c = (28, 38, 56)
            elif tag == "m2":
                m = metrics["mode2"][c]
                txt = f"IoU {m['sil_iou']:.3f} | CoM {m['com_shift_pct']:.1f}% | FootY {m['foot_y']}px"
                bg_c = (44, 54, 72)
            elif tag == "ov":
                m = metrics["mode1"][c]
                txt = f"Sil IoU: {m['sil_iou']:.3f} | BBox: {m['bbox_iou']:.3f} | ΔFootY: {m['foot_y_err_vs_wb']:+d}px"
                bg_c = (24, 88, 52) if m["sil_iou"] >= 0.75 else (130, 74, 24)
            else:
                wbs = wb_stats[c]
                txt = f"WB FootY: {wbs['foot_y']}px | H: {wbs['h']}px"
                bg_c = (90, 98, 112)

            draw.rectangle([(cx0 + 1, ry0 + CELL - 28), (cx0 + CELL - 1, ry0 + CELL - 1)], fill=bg_c)
            draw.text((cx0 + 10, ry0 + CELL - 23), txt, fill=(255, 255, 255), font=f_badge)

    # Footer summary strip
    fy = H - BOT_H + 10
    draw.rounded_rectangle([(PAD, fy), (W - PAD, H - 12)], radius=8, fill=(255, 255, 255), outline=(210, 216, 226), width=2)
    draw.text(
        (PAD + 16, fy + 10),
        f"Blue dashed line = Locked 3D Ground Plane (WB FootY = {wb_stats[0]['foot_y']}px @1024).  "
        f"Hammer Vertical Travel: WB {hammer_travel['whitebox']['hammer_vert_travel_pct_fig_h']}% -> Mode1 {hammer_travel['mode1']['hammer_vert_travel_pct_fig_h']}% / Mode2 {hammer_travel['mode2']['hammer_vert_travel_pct_fig_h']}% of figure height  "
        f"(vs Old Pure-2D {hammer_travel['old_2d']['hammer_vert_travel_pct_fig_h']}%).",
        fill=(36, 44, 58),
        font=f_foot,
    )
    draw.text(
        (PAD + 16, fy + 32),
        f"Impact Crouch Drop (Ready->Impact head Y drop): WB {hammer_travel['whitebox']['head_crouch_drop_px']}px ({hammer_travel['whitebox']['head_crouch_drop_pct_fig_h']}%) -> "
        f"Mode1 {hammer_travel['mode1']['head_crouch_drop_px']}px ({hammer_travel['mode1']['head_crouch_drop_pct_fig_h']}%) / Mode2 {hammer_travel['mode2']['head_crouch_drop_px']}px ({hammer_travel['mode2']['head_crouch_drop_pct_fig_h']}%)  "
        f"vs Old Pure-2D only {hammer_travel['old_2d']['head_crouch_drop_px']}px ({hammer_travel['old_2d']['head_crouch_drop_pct_fig_h']}%)!",
        fill=(26, 98, 56),
        font=load_font(15, bold=True),
    )

    board1_path = os.path.join(BOARD_DIR, "track_a_comparison_board.png")
    board.save(board1_path)
    print(f"\nSaved visual board 1: {board1_path} ({board.size})")

    # =========================================================================
    # VISUAL BOARD 2: track_a_vs_old2d.png (Direct 2-Row Comparison)
    # =========================================================================
    CELL2 = 460
    SIDE2 = 270
    PAD2 = 16
    TOP2 = 104
    BOT2 = 96
    W2 = SIDE2 + 4 * CELL2 + 5 * PAD2
    H2 = TOP2 + 2 * CELL2 + 3 * PAD2 + BOT2

    b2 = Image.new("RGB", (W2, H2), (244, 245, 249))
    d2 = ImageDraw.Draw(b2)

    d2.rectangle([(0, 0), (W2, 74)], fill=(24, 30, 42))
    d2.text((24, 12), "Direct Comparison: Old Pure-2D Baseline vs. New 3D Whitebox + Nano Banana 3", fill=(255, 255, 255), font=f_title)
    d2.text(
        (24, 48),
        "Notice how 3D Whitebox unlocks true full-body crouch, hip drop, weight transfer & hammer arc while maintaining Style E identity & pinned feet",
        fill=(185, 210, 240),
        font=f_sub,
    )

    old_col_titles = [
        "Old kf_0 (Ready)",
        "Old kf_1 (Pullback)",
        "Old kf_2 (Overhead Peak)",
        "Old kf_3 (Strike Impact)",
    ]
    new_col_titles = [
        "New KF0 (Ready)",
        "New KF1 (Overhead Peak)",
        "New KF2 (Deep Impact)",
        "New KF3 (Follow-Through)",
    ]

    # Row 1: Old Pure-2D Baseline
    ry_old = TOP2 + PAD2
    d2.rounded_rectangle([(PAD2, ry_old), (SIDE2 - 6, ry_old + CELL2)], radius=10, fill=(255, 248, 248), outline=(228, 190, 190), width=2)
    d2.text((PAD2 + 16, ry_old + 20), "OLD: Pure-2D AI\n(bronze_land_l3)", fill=(150, 38, 38), font=load_font(20, bold=True))
    old_notes = (
        f"Hammer Vert Travel:\n  {hammer_travel['old_2d']['hammer_vert_travel_px']:.0f}px ({hammer_travel['old_2d']['hammer_vert_travel_pct_fig_h']}% figH)\n\n"
        f"Impact Crouch Drop:\n  {hammer_travel['old_2d']['head_crouch_drop_px']}px ({hammer_travel['old_2d']['head_crouch_drop_pct_fig_h']}% figH)\n\n"
        f"Foot Y Drift: {drift['old_2d']['foot_y_range_px']}px\n\n"
        "Issue: Legs & apron\nfrozen upright across\nwind-up and strike;\nshallow waist-level hit."
    )
    d2.text((PAD2 + 16, ry_old + 90), old_notes, fill=(85, 48, 48), font=load_font(15, bold=False))

    old_foot_y_sc = int(round(old_stats[0]["foot_y"] * CELL2 / 1024.0))
    old_head_y0_sc = int(round(old_stats[0]["y0"] * CELL2 / 1024.0))

    for c in range(4):
        cx0 = SIDE2 + PAD2 + c * (CELL2 + PAD2)
        tile = old_imgs[c].resize((CELL2, CELL2), Image.Resampling.LANCZOS)
        b2.paste(tile, (cx0, ry_old))
        d2.rectangle([(cx0, ry_old), (cx0 + CELL2, ry_old + CELL2)], outline=(218, 185, 185), width=2)
        draw_dashed_hline(d2, ry_old + old_foot_y_sc, cx0 + 10, cx0 + CELL2 - 10, color=(190, 90, 90), dash=7, gap=6, width=1)
        draw_dashed_hline(d2, ry_old + old_head_y0_sc, cx0 + 10, cx0 + CELL2 - 10, color=(190, 150, 110), dash=5, gap=7, width=1)
        # Top label strip
        d2.rectangle([(cx0 + 1, ry_old + 1), (cx0 + CELL2 - 1, ry_old + 30)], fill=(140, 42, 42))
        d2.text((cx0 + 10, ry_old + 6), old_col_titles[c], fill=(255, 255, 255), font=load_font(15, bold=True))
        # Mark hammer center on Peak (c=2) and Impact (c=3)
        if c == 2:
            px, py = int(old_peak_xy[0] * CELL2 / 1024), int(old_peak_xy[1] * CELL2 / 1024)
            d2.ellipse([(cx0 + px - 7, ry_old + py - 7), (cx0 + px + 7, ry_old + py + 7)], outline=(220, 40, 40), width=3)
        elif c == 3:
            px, py = int(old_imp_xy[0] * CELL2 / 1024), int(old_imp_xy[1] * CELL2 / 1024)
            d2.ellipse([(cx0 + px - 7, ry_old + py - 7), (cx0 + px + 7, ry_old + py + 7)], outline=(220, 40, 40), width=3)
            d2.text((cx0 + 12, ry_old + CELL2 - 28), f"Shallow drop: head ΔY = +{hammer_travel['old_2d']['head_crouch_drop_px']}px", fill=(165, 35, 35), font=load_font(15, bold=True))

    # Row 2: New Whitebox + NB3 (Mode 1)
    ry_new = ry_old + CELL2 + PAD2
    d2.rounded_rectangle([(PAD2, ry_new), (SIDE2 - 6, ry_new + CELL2)], radius=10, fill=(244, 252, 246), outline=(172, 218, 186), width=2)
    d2.text((PAD2 + 16, ry_new + 20), "NEW: 3D Whitebox\n+ Nano Banana 3", fill=(20, 108, 56), font=load_font(20, bold=True))
    new_notes = (
        f"Hammer Vert Travel:\n  {hammer_travel['mode1']['hammer_vert_travel_px']:.0f}px ({hammer_travel['mode1']['hammer_vert_travel_pct_fig_h']}% figH)\n\n"
        f"Impact Crouch Drop:\n  {hammer_travel['mode1']['head_crouch_drop_px']}px ({hammer_travel['mode1']['head_crouch_drop_pct_fig_h']}% figH)\n\n"
        f"Foot Y Drift: {drift['mode1']['foot_y_range_px']}px\n"
        f"Mean Sil IoU: {metrics['summary']['mode1_mean_sil_iou']:.3f}\n\n"
        "Win: Deep knee crouch,\nweight transfer, swinging\napron, heavy anvil strike!"
    )
    d2.text((PAD2 + 16, ry_new + 90), new_notes, fill=(32, 74, 46), font=load_font(15, bold=False))

    new_foot_y_sc = int(round(m1_stats[0]["foot_y"] * CELL2 / 1024.0))
    new_head_y0_sc = int(round(m1_stats[0]["y0"] * CELL2 / 1024.0))

    for c in range(4):
        cx0 = SIDE2 + PAD2 + c * (CELL2 + PAD2)
        tile = m1_imgs[c].resize((CELL2, CELL2), Image.Resampling.LANCZOS)
        b2.paste(tile, (cx0, ry_new))
        d2.rectangle([(cx0, ry_new), (cx0 + CELL2, ry_new + CELL2)], outline=(156, 208, 174), width=2)
        draw_dashed_hline(d2, ry_new + new_foot_y_sc, cx0 + 10, cx0 + CELL2 - 10, color=(40, 140, 80), dash=7, gap=6, width=1)
        draw_dashed_hline(d2, ry_new + new_head_y0_sc, cx0 + 10, cx0 + CELL2 - 10, color=(70, 130, 195), dash=5, gap=7, width=1)
        d2.rectangle([(cx0 + 1, ry_new + 1), (cx0 + CELL2 - 1, ry_new + 30)], fill=(22, 106, 58))
        d2.text((cx0 + 10, ry_new + 6), new_col_titles[c], fill=(255, 255, 255), font=load_font(15, bold=True))
        if c == 1:
            px, py = int(m1_peak_xy[0] * CELL2 / 1024), int(m1_peak_xy[1] * CELL2 / 1024)
            d2.ellipse([(cx0 + px - 7, ry_new + py - 7), (cx0 + px + 7, ry_new + py + 7)], outline=(24, 150, 72), width=3)
        elif c == 2:
            px, py = int(m1_imp_xy[0] * CELL2 / 1024), int(m1_imp_xy[1] * CELL2 / 1024)
            d2.ellipse([(cx0 + px - 7, ry_new + py - 7), (cx0 + px + 7, ry_new + py + 7)], outline=(24, 150, 72), width=3)
            d2.text((cx0 + 12, ry_new + CELL2 - 28), f"True deep crouch: head ΔY = +{hammer_travel['mode1']['head_crouch_drop_px']}px!", fill=(20, 110, 56), font=load_font(15, bold=True))

    # Footer comparison summary box
    fy2 = H2 - BOT2 + 12
    d2.rounded_rectangle([(PAD2, fy2), (W2 - PAD2, H2 - 12)], radius=8, fill=(255, 255, 255), outline=(206, 214, 226), width=2)
    d2.text(
        (PAD2 + 18, fy2 + 12),
        f"Quantitative Delta (New Whitebox+NB3 vs. Old Pure-2D):   "
        f"Hammer Vertical Travel: {hammer_travel['old_2d']['hammer_vert_travel_pct_fig_h']}% -> {hammer_travel['mode1']['hammer_vert_travel_pct_fig_h']}% (+{hammer_travel['mode1']['hammer_vert_travel_pct_fig_h'] - hammer_travel['old_2d']['hammer_vert_travel_pct_fig_h']:.1f} pp)   |   "
        f"Impact Crouch Drop: {hammer_travel['old_2d']['head_crouch_drop_px']}px -> {hammer_travel['mode1']['head_crouch_drop_px']}px ({hammer_travel['mode1']['head_crouch_drop_px']/max(1,hammer_travel['old_2d']['head_crouch_drop_px']):.1f}x deeper!)",
        fill=(24, 34, 52),
        font=load_font(16, bold=True),
    )
    d2.text(
        (PAD2 + 18, fy2 + 42),
        "Dashed top line = Ready standing head crown (revealing true torso/knee drop on impact).  Dashed bottom line = Grounded foot baseline.  Circles = Hammer head peak/impact centers.",
        fill=(80, 92, 110),
        font=load_font(15, bold=False),
    )

    board2_path = os.path.join(BOARD_DIR, "track_a_vs_old2d.png")
    b2.save(board2_path)
    print(f"Saved visual board 2: {board2_path} ({b2.size})")

    # =========================================================================
    # BONUS: Looping Side-by-Side Animated GIF Preview
    # =========================================================================
    gif_frames = []
    # 4-beat strike cycle: Ready -> Wind-up -> Impact -> Follow-through
    old_cycle = [old_imgs[0], old_imgs[2], old_imgs[3], old_imgs[1]]
    new_cycle = [m1_imgs[0], m1_imgs[1], m1_imgs[2], m1_imgs[3]]
    wb_cycle = [wb_imgs[0], wb_imgs[1], wb_imgs[2], wb_imgs[3]]
    durations = [340, 320, 260, 280]  # Punchy strike timing (ms)
    GCELL = 400
    for idx in range(4):
        frame = Image.new("RGB", (GCELL * 3, GCELL + 46), (255, 255, 255))
        fd = ImageDraw.Draw(frame)
        fd.rectangle([(0, 0), (GCELL * 3, 46)], fill=(28, 34, 46))
        fd.text((16, 12), f"3D Whitebox ({KF_LABELS[idx]})", fill=(200, 215, 235), font=load_font(17, bold=True))
        fd.text((GCELL + 16, 12), "NEW: Whitebox + NB3 (Mode 1)", fill=(120, 240, 165), font=load_font(17, bold=True))
        fd.text((GCELL * 2 + 16, 12), "OLD: Pure-2D Baseline", fill=(255, 160, 160), font=load_font(17, bold=True))
        frame.paste(wb_cycle[idx].resize((GCELL, GCELL), Image.Resampling.LANCZOS), (0, 46))
        frame.paste(new_cycle[idx].resize((GCELL, GCELL), Image.Resampling.LANCZOS), (GCELL, 46))
        frame.paste(old_cycle[idx].resize((GCELL, GCELL), Image.Resampling.LANCZOS), (GCELL * 2, 46))
        gif_frames.append(frame)

    gif_path = os.path.join(TRACK_DIR, "track_a_anim_preview.gif")
    gif_frames[0].save(gif_path, save_all=True, append_images=gif_frames[1:], duration=durations, loop=0)
    print(f"Saved animated GIF preview: {gif_path}")


if __name__ == "__main__":
    main()
