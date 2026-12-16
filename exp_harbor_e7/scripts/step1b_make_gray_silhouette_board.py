#!/usr/bin/env python3
"""
E7 Step 1b: Assemble Step-1 Gray-Model Silhouette Audit Board (`qa/boards/e7_board1_gray_silhouette_audit.png`)
comparing E5 Porter vs E7 Dockyard Carpenter at exact Cam_E0_Work native pixel scale (~45x80 px),
4x zoomed gray clay, 4x pure binary silhouettes, and 4-view close turnaround.
"""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def load_font(size: int, bold: bool = False):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def crop_subject(rgba: Image.Image, pad: int = 12, fixed_wh=(96, 128)):
    arr = np.asarray(rgba, dtype=np.uint8)
    mask = arr[:, :, 3] > 20
    ys, xs = np.where(mask)
    if len(xs) == 0:
        raise RuntimeError("Empty render mask!")
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    w_px = x1 - x0 + 1
    h_px = y1 - y0 + 1
    opaque_px = int((arr[:, :, 3] > 200).sum())
    # Top 20% band width (head/hat silhouette metric!)
    top_cut = y0 + max(4, int(0.20 * h_px))
    top_xs = xs[ys <= top_cut]
    head_w_px = int(top_xs.max() - top_xs.min() + 1) if len(top_xs) > 0 else 0

    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2
    fw, fh = fixed_wh
    bx0 = max(0, cx - fw // 2)
    by0 = max(0, cy - fh // 2)
    crop = rgba.crop((bx0, by0, bx0 + fw, by0 + fh))
    return crop, {"wPx": w_px, "hPx": h_px, "opaquePx": opaque_px, "headTop20WidthPx": head_w_px, "bbox": [x0, y0, x1, y1]}


def composite_on_bg(rgba: Image.Image, bg_rgb=(36, 44, 54)) -> Image.Image:
    bg = Image.new("RGBA", rgba.size, (*bg_rgb, 255))
    return Image.alpha_composite(bg, rgba).convert("RGB")


def make_binary_sil(rgba: Image.Image) -> Image.Image:
    arr = np.asarray(rgba, dtype=np.uint8)
    sil = np.where(arr[:, :, 3:4] > 64, 240, 14).astype(np.uint8)
    return Image.fromarray(np.repeat(sil, 3, axis=2), mode="RGB")


def main():
    e7_dir = Path(__file__).resolve().parents[1]
    gray_dir = e7_dir / "qa/gray_audit"
    out_board = e7_dir / "qa/boards/e7_board1_gray_silhouette_audit.png"
    out_board.parent.mkdir(parents=True, exist_ok=True)

    specs = [
        ("E5 Porter · Walk f038", "e5_work_walk_f038.png", (245, 184, 65)),
        ("E5 Porter · Crouch f111", "e5_work_crouch_f111.png", (245, 184, 65)),
        ("E7 Carpenter · Walk f008", "e7_work_walk_f008.png", (105, 226, 156)),
        ("E7 Carpenter · Mallet f025", "e7_work_mallet_f025.png", (105, 226, 156)),
        ("E7 Carpenter · Inspect f054", "e7_work_inspect_f054.png", (105, 226, 156)),
    ]

    metrics = {}
    crops = []
    for label, fname, col in specs:
        im = Image.open(gray_dir / fname).convert("RGBA")
        c, m = crop_subject(im, fixed_wh=(92, 116))
        metrics[fname] = m
        crops.append((label, fname, col, c, m))

    W, H = 1600, 1120
    canvas = Image.new("RGB", (W, H), (14, 17, 23))
    draw = ImageDraw.Draw(canvas)
    f_t = load_font(21, bold=True)
    f_s = load_font(13, bold=False)
    f_h = load_font(15, bold=True)

    draw.text((20, 12), "E7 Step 1 · Gray-Model Silhouette Audit (E5 Porter vs E7 Dockyard Carpenter at Cam_E0_Work Distance)", fill=(244, 248, 252), font=f_t)
    draw.text((20, 42), "Strict 1.7400 m unmodified E5_Base_* + 26-bone E2_WorkerRig | Checks head/hat brim, split leather apron, waist kit & mallet arm readability BEFORE F1 shader", fill=(168, 184, 204), font=f_s)

    # Row 1: 5 columns (Native 1x, 2.5x Clay, 2.5x Pure Binary Silhouette)
    col_w = 300
    pad_x = 16
    y_top = 78
    for idx, (label, fname, col, c, m) in enumerate(crops):
        x0 = 20 + idx * (col_w + pad_x)
        draw.rectangle([x0, y_top, x0 + col_w, y_top + 480], fill=(22, 27, 36), outline=col, width=2)
        draw.text((x0 + 10, y_top + 8), label, fill=col, font=f_h)
        draw.text((x0 + 10, y_top + 28), f"bbox: {m['wPx']}x{m['hPx']} px | opq: {m['opaquePx']} px", fill=(198, 210, 224), font=f_s)
        draw.text((x0 + 10, y_top + 46), f"top-20% head/hat span: {m['headTop20WidthPx']} px", fill=(255, 222, 130), font=f_s)

        # Native 1x crop (unscaled true Cam_E0_Work pixel size!)
        nat = composite_on_bg(c, (42, 52, 62))
        canvas.paste(nat, (x0 + 14, y_top + 74))
        draw.rectangle([x0 + 14, y_top + 74, x0 + 14 + nat.width, y_top + 74 + nat.height], outline=(90, 108, 130), width=1)
        draw.text((x0 + 14, y_top + 194), "1x native px", fill=(155, 170, 188), font=f_s)

        # Native 1x pure binary silhouette
        nat_s = make_binary_sil(c)
        canvas.paste(nat_s, (x0 + 124, y_top + 74))
        draw.rectangle([x0 + 124, y_top + 74, x0 + 124 + nat_s.width, y_top + 74 + nat_s.height], outline=(90, 108, 130), width=1)
        draw.text((x0 + 124, y_top + 194), "1x silhouette", fill=(155, 170, 188), font=f_s)

        # 2x zoomed Clay & Silhouette side by side
        zw, zh = 134, 168
        z_clay = composite_on_bg(c.resize((zw, zh), Image.Resampling.NEAREST), (42, 52, 62))
        z_sil = make_binary_sil(c.resize((zw, zh), Image.Resampling.NEAREST))
        canvas.paste(z_clay, (x0 + 12, y_top + 220))
        canvas.paste(z_sil, (x0 + 154, y_top + 220))
        draw.text((x0 + 12, y_top + 394), "2x Gray Clay", fill=(185, 200, 218), font=f_s)
        draw.text((x0 + 154, y_top + 394), "2x Silhouette", fill=(185, 200, 218), font=f_s)

        note = "Bare head + tunic/sash" if idx < 2 else ("Wide hat + split apron + mallet" if idx == 2 else ("Raised mallet + wide brim peak!" if idx == 3 else "Hat + apron + waist rule/coil"))
        draw.text((x0 + 10, y_top + 448), note, fill=(224, 232, 240), font=f_s)

    # Row 2: 4-view close turnaround of E7 Carpenter f025 (Front, Side, Back, 3/4)
    y2 = 576
    draw.text((20, y2), "E7 Dockyard Carpenter · 4-View Close Gray-Clay Turnaround (f025 Mallet-Raise Pose · Split-Leg Apron & Hat Form Check)", fill=(255, 220, 128), font=f_h)
    views = [
        ("Front View (Split-Leg Apron + Chest Pocket)", "turn_front.png"),
        ("Side View (Hat Brim + Waist Rule + Mallet Grip)", "turn_side.png"),
        ("Back View (Strap + Rope Coil + No Cone Skirt)", "turn_back.png"),
        ("3/4 View (Overall Proportions & Knee Clearance)", "turn_34.png"),
    ]
    vw, vh = 376, 470
    for i, (vlabel, vfile) in enumerate(views):
        x0 = 20 + i * (vw + 18)
        im = Image.open(gray_dir / vfile).convert("RGBA")
        rgb = composite_on_bg(im, (34, 40, 48)).resize((vw, vh), Image.Resampling.LANCZOS)
        canvas.paste(rgb, (x0, y2 + 28))
        draw.rectangle([x0, y2 + 28, x0 + vw, y2 + 28 + vh], outline=(76, 92, 114), width=2)
        draw.text((x0 + 8, y2 + 34), vlabel, fill=(230, 240, 250), font=f_s)

    canvas.save(out_board, optimize=True)

    # Save silhouette stats into JSON
    e5_w = metrics["e5_work_walk_f038.png"]
    e7_w = metrics["e7_work_walk_f008.png"]
    e7_m = metrics["e7_work_mallet_f025.png"]
    sil_summary = {
        "metricsByPose": metrics,
        "headTop20WidthRatioWalk": round(e7_w["headTop20WidthPx"] / max(1, e5_w["headTop20WidthPx"]), 2),
        "opaqueAreaRatioWalk": round(e7_w["opaquePx"] / max(1, e5_w["opaquePx"]), 3),
        "opaqueAreaRatioMallet": round(e7_m["opaquePx"] / max(1, e5_w["opaquePx"]), 3),
    }
    (e7_dir / "data/e7_gray_silhouette_metrics.json").write_text(json.dumps(sil_summary, indent=2) + "\n", encoding="utf-8")
    print("[E7 Step 1b] Saved", out_board.name, "summary:", sil_summary)


if __name__ == "__main__":
    main()
