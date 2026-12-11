"""Track B Quantitative Alignment Evaluation & Visual Comparison Board Generator."""
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WORK_DIR = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_b_scene"
GEN_DIR = "/home/antigravity/.gemini/jetski/brain/4dad1db0ab8a968e3aa3c86f8943298e"
BOARD_DIR = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/f135a10c-76e7-4f56-bc19-a3e3dd9495bb/exp_whitebox_nb3"
os.makedirs(BOARD_DIR, exist_ok=True)

PATHS = {
    "wb_s0": f"{WORK_DIR}/wb_stage0_wild.png",
    "wb_s1": f"{WORK_DIR}/wb_stage1_camp.png",
    "wb_s2": f"{WORK_DIR}/wb_stage2_city.png",
    "wb_l3": f"{WORK_DIR}/wb_l3_bridge_closeup.png",
    "depth_vis": f"{WORK_DIR}/wb_stage2_depth_vis.png",
    "edges_s2": f"{WORK_DIR}/wb_stage2_edges.png",
    "gen_s0": f"{GEN_DIR}/track_b_wild_1796959644576.jpg",
    "gen_s1_naive": f"{GEN_DIR}/track_b_camp_1796959682571.jpg",
    "gen_s2_naive": f"{GEN_DIR}/track_b_city_1796959689687.jpg",
    "gen_s1": f"{GEN_DIR}/track_b_camp2_1796959773102.jpg",
    "gen_s2": f"{GEN_DIR}/track_b_city2_1796959770567.jpg",
    "gen_l3": f"{GEN_DIR}/track_b_l3_1796959810295.jpg",
}

W, H = 1280, 720


def load_rgb(path):
    im = Image.open(path).convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32)


def to_gray(rgb):
    return 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]


def box_blur(img, passes=2):
    out = img.copy()
    for _ in range(passes):
        p = np.pad(out, 1, mode="edge")
        out = (
            p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
            + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
            + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
        ) / 9.0
    return out


def sobel_mag(gray):
    g = np.pad(gray, 1, mode="edge")
    gx = (
        -g[:-2, :-2] + g[:-2, 2:]
        - 2.0 * g[1:-1, :-2] + 2.0 * g[1:-1, 2:]
        - g[2:, :-2] + g[2:, 2:]
    )
    gy = (
        -g[:-2, :-2] - 2.0 * g[:-2, 1:-1] - g[:-2, 2:]
        + g[2:, :-2] + 2.0 * g[2:, 1:-1] + g[2:, 2:]
    )
    return np.hypot(gx, gy)


def dilate_mask(mask, radius):
    out = mask.copy()
    if radius <= 0:
        return out
    tmp = out.copy()
    for d in range(1, radius + 1):
        tmp[:, d:] |= out[:, :-d]
        tmp[:, :-d] |= out[:, d:]
    res = tmp.copy()
    for d in range(1, radius + 1):
        res[d:, :] |= tmp[:-d, :]
        res[:-d, :] |= tmp[d:, :]
    return res


def approx_dist_to_mask(binary_mask, max_r=28):
    """Exact Chebyshev/L-inf distance up to max_r pixels via incremental dilation."""
    dist = np.full(binary_mask.shape, max_r + 1, dtype=np.float32)
    cur = binary_mask.copy()
    dist[cur] = 0.0
    for r in range(1, max_r + 1):
        nxt = dilate_mask(cur, 1)
        newly = nxt & (~cur)
        dist[newly] = float(r)
        cur = nxt
    return dist


def phase_corr_shift(img_a, img_b, mask=None):
    a = img_a.astype(np.float64).copy()
    b = img_b.astype(np.float64).copy()
    if mask is not None:
        m = mask.astype(np.float64)
        ma = (a * m).sum() / max(m.sum(), 1.0)
        mb = (b * m).sum() / max(m.sum(), 1.0)
        a = (a - ma) * m
        b = (b - mb) * m
    else:
        a -= a.mean()
        b -= b.mean()
    wy = np.hanning(a.shape[0])[:, None]
    wx = np.hanning(a.shape[1])[None, :]
    win = wy * wx
    fa = np.fft.rfft2(a * win)
    fb = np.fft.rfft2(b * win)
    cps = fa * np.conj(fb)
    cps /= np.maximum(np.abs(cps), 1e-12)
    corr = np.fft.irfft2(cps, s=a.shape)
    py, px = np.unravel_index(np.argmax(corr), corr.shape)
    peak_val = float(corr[py, px])
    h, w = a.shape
    dy_sub = 0.5 * (corr[(py - 1) % h, px] - corr[(py + 1) % h, px]) / (
        corr[(py - 1) % h, px] - 2.0 * corr[py, px] + corr[(py + 1) % h, px] + 1e-12
    )
    dx_sub = 0.5 * (corr[py, (px - 1) % w] - corr[py, (px + 1) % w]) / (
        corr[py, (px - 1) % w] - 2.0 * corr[py, px] + corr[py, (px + 1) % w] + 1e-12
    )
    dy = (py - h if py > h // 2 else py) + float(np.clip(dy_sub, -0.5, 0.5))
    dx = (px - w if px > w // 2 else px) + float(np.clip(dx_sub, -0.5, 0.5))
    return round(dx, 2), round(dy, 2), round(peak_val, 4)


def bg_consistency(rgb0, rgb1, bldg_mask, dilate_px=18):
    untouched = ~dilate_mask(bldg_mask, dilate_px)
    g0, g1 = to_gray(rgb0), to_gray(rgb1)
    dx, dy, peak = phase_corr_shift(g0, g1, mask=untouched)
    diff = np.abs(rgb0 - rgb1)[untouched]
    mean_rgb_diff = float(diff.mean())
    pct_lt10 = float((diff.mean(axis=-1) < 10.0).mean() * 100.0)
    pct_lt20 = float((diff.mean(axis=-1) < 20.0).mean() * 100.0)
    v0, v1 = g0[untouched], g1[untouched]
    r_lum = float(np.corrcoef(v0, v1)[0, 1])
    e0, e1 = sobel_mag(g0)[untouched], sobel_mag(g1)[untouched]
    r_edge = float(np.corrcoef(e0, e1)[0, 1])
    return {
        "untouched_area_pct": round(float(untouched.mean() * 100.0), 1),
        "dx_px": dx,
        "dy_px": dy,
        "phase_peak": peak,
        "mean_rgb_diff": round(mean_rgb_diff, 2),
        "pct_pixels_diff_lt10": round(pct_lt10, 1),
        "pct_pixels_diff_lt20": round(pct_lt20, 1),
        "luminance_corr": round(r_lum, 4),
        "edge_corr": round(r_edge, 4),
    }


def edge_alignment_metrics(wb_edge_mask, wb_grad, gen_grad, gen_dist_top10, name=""):
    """Honest structural alignment against smoothed top-10% strong painting edges (no brush noise inflation)."""
    total = int(wb_edge_mask.sum())
    if total == 0:
        return {"zone": name, "wb_edge_px": 0}
    dists = gen_dist_top10[wb_edge_mask]
    mean_d = float(dists.mean())
    med_d = float(np.median(dists))
    rec4 = float((dists <= 4.0).mean() * 100.0)
    rec8 = float((dists <= 8.0).mean() * 100.0)
    mean_on = float(gen_grad[dilate_mask(wb_edge_mask, 2)].mean())
    mean_all = float(gen_grad.mean())
    # Local shift via phase correlation between wb_grad and gen_grad in zone bbox
    ys, xs = np.where(wb_edge_mask)
    y0, y1 = max(0, ys.min() - 28), min(H, ys.max() + 28)
    x0, x1 = max(0, xs.min() - 28), min(W, xs.max() + 28)
    dx, dy, pk = phase_corr_shift(wb_grad[y0:y1, x0:x1], gen_grad[y0:y1, x0:x1])
    return {
        "zone": name,
        "wb_edge_px": total,
        "mean_edge_dist_px": round(mean_d, 2),
        "median_edge_dist_px": round(med_d, 1),
        "recall_within_4px_pct": round(rec4, 1),
        "recall_within_8px_pct": round(rec8, 1),
        "edge_contrast_ratio": round(mean_on / max(mean_all, 1e-6), 2),
        "local_shift_dx": dx,
        "local_shift_dy": dy,
        "shift_peak": pk,
    }


def load_font(size, bold=False):
    p = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
         else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    return ImageFont.truetype(p, size) if os.path.exists(p) else ImageFont.load_default()


def build_stages_board(metrics):
    """3x2 board: Left = Blender Whitebox S0/S1/S2; Right = Generated Style E Oil S0/S1/S2."""
    cw, ch = 820, 461
    pad = 24
    header_h = 84
    label_h = 36
    bw = pad * 3 + cw * 2
    bh = header_h + pad * 4 + (ch + label_h) * 3

    canvas = Image.new("RGB", (bw, bh), (20, 22, 27))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(27, bold=True)
    f_sub = load_font(16, bold=False)
    f_lbl = load_font(15, bold=True)
    f_met = load_font(13, bold=False)

    draw.text((pad, 16), "TRACK B: MULTI-STAGE EVOLUTION  |  Simple Blender 3D Whitebox -> Style E Oil Keyframes",
              fill=(242, 236, 222), font=f_title)
    draw.text((pad, 52), "Base-First In-Place Edit + Tight Architectural Style Swatch (Eliminates Full-Scene Ref Hijack)  |  1280x720 Cycles -> Nano Banana 3",
              fill=(170, 182, 198), font=f_sub)

    s1m = metrics["stage0_vs_stage1_locked"]
    s2m = metrics["stage0_vs_stage2_locked"]
    rows = [
        (
            "Stage 0 Whitebox  |  Pure Wilderness Terrain + S-Curve River + Tree Puffs",
            PATHS["wb_s0"],
            "Stage 0 Generated (track_b_wild)  |  Style E Anchor Canvas (0 Buildings)",
            PATHS["gen_s0"],
            "Anchor Stage 0 canvas (all subsequent stages edit directly in place from this exact painting)",
        ),
        (
            "Stage 1 Whitebox  |  + Wooden Palisade, Longhouse, 7 Huts, Footbridge",
            PATHS["wb_s1"],
            "Stage 1 Generated (track_b_camp2)  |  Early Wooden Settlement Evolution",
            PATHS["gen_s1"],
            f"Untouched BG vs S0 ({s1m['untouched_area_pct']}% area): shift=({s1m['dx_px']:+.2f},{s1m['dy_px']:+.2f})px | Mean RGB Diff={s1m['mean_rgb_diff']:.2f} | Lum r={s1m['luminance_corr']:.4f} | Edge r={s1m['edge_corr']:.4f}",
        ),
        (
            "Stage 2 Whitebox  |  + Stone Acropolis, Sun Dome, 3-Arch Bridge, Harbor",
            PATHS["wb_s2"],
            "Stage 2 Generated (track_b_city2)  |  Grand Bronze Age City-State Evolution",
            PATHS["gen_s2"],
            f"Untouched BG vs S0 ({s2m['untouched_area_pct']}% area): shift=({s2m['dx_px']:+.2f},{s2m['dy_px']:+.2f})px | Mean RGB Diff={s2m['mean_rgb_diff']:.2f} | Lum r={s2m['luminance_corr']:.4f} | Edge r={s2m['edge_corr']:.4f}",
        ),
    ]

    for r_i, (lt, lp, rt, rp, badge) in enumerate(rows):
        y_top = header_h + pad + r_i * (ch + label_h + pad)
        x_l = pad
        draw.rectangle([x_l - 2, y_top - 2, x_l + cw + 2, y_top + label_h + ch + 2], fill=(34, 38, 46))
        draw.text((x_l + 10, y_top + 9), lt, fill=(210, 220, 232), font=f_lbl)
        canvas.paste(Image.open(lp).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS), (x_l, y_top + label_h))

        x_r = pad * 2 + cw
        draw.rectangle([x_r - 2, y_top - 2, x_r + cw + 2, y_top + label_h + ch + 2], fill=(42, 40, 36))
        draw.text((x_r + 10, y_top + 9), rt, fill=(246, 224, 168), font=f_lbl)
        canvas.paste(Image.open(rp).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS), (x_r, y_top + label_h))

        strip_y = y_top + label_h + ch - 26
        ov = Image.new("RGBA", (cw, 26), (12, 15, 20, 215))
        sub = Image.alpha_composite(canvas.crop((x_r, strip_y, x_r + cw, strip_y + 26)).convert("RGBA"), ov).convert("RGB")
        canvas.paste(sub, (x_r, strip_y))
        draw = ImageDraw.Draw(canvas)
        draw.text((x_r + 10, strip_y + 5), badge, fill=(135, 240, 195), font=f_met)

    out_path = os.path.join(BOARD_DIR, "track_b_stages_board.png")
    canvas.save(out_path, quality=95)
    return out_path


def build_depth_and_l3_board(metrics, gen_s2_rgb):
    """2x2 board: TL=Stage 2 Depth, TR=3D Edges on Stage 2 Painting, BL=L3 Whitebox, BR=L3 Painting."""
    cw, ch = 820, 461
    pad = 24
    header_h = 84
    label_h = 36
    bw = pad * 3 + cw * 2
    bh = header_h + pad * 3 + (ch + label_h) * 2

    canvas = Image.new("RGB", (bw, bh), (20, 22, 27))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(27, bold=True)
    f_sub = load_font(16, bold=False)
    f_lbl = load_font(15, bold=True)
    f_met = load_font(13, bold=False)

    draw.text((pad, 16), "TRACK B: FREE 3D G-BUFFER DEPTH ALIGNMENT  &  L2 -> L3 TRUE-3D CAMERA PUSH-IN",
              fill=(242, 236, 222), font=f_title)
    draw.text((pad, 52), "Top: Free Blender 3D Depth & Semantic Edges Overlaid on Stage 2 Painting  |  Bottom: Second Camera Inside EXACT Same Stage 2 3D Scene",
              fill=(170, 182, 198), font=f_sub)

    edges_arr = np.asarray(Image.open(PATHS["edges_s2"]).convert("RGB"), dtype=np.uint8)
    thick_edges = np.zeros_like(edges_arr)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            thick_edges = np.maximum(thick_edges, np.roll(np.roll(edges_arr, dy, axis=0), dx, axis=1))
    thick_mask = thick_edges.max(axis=-1) > 20
    overlay_rgb = (gen_s2_rgb * 0.78).astype(np.uint8)
    overlay_rgb[thick_mask] = np.clip(
        0.15 * overlay_rgb[thick_mask] + 0.85 * thick_edges[thick_mask], 0, 255
    ).astype(np.uint8)
    Image.fromarray(overlay_rgb).save(os.path.join(WORK_DIR, "eval_stage2_edge_overlay.png"))
    overlay_im = Image.fromarray(overlay_rgb).resize((cw, ch), Image.Resampling.LANCZOS)

    al = metrics["stage2_3d_alignment"]
    l3m = metrics["l3_whitebox_alignment"]

    panels = [
        (
            0, 0,
            "FREE 3D Linear Depth Map (Blender Stage 2 Cycles Z-Pass)",
            Image.open(PATHS["depth_vis"]).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS),
            "True metric 3D Z-buffer (near=gold, far=blue, sky=navy) — zero monocular depth estimation needed",
        ),
        (
            1, 0,
            "3D Structural Edges on Stage 2 Painting (Gold=Bridge, Mag=City, Org=Harbor)",
            overlay_im,
            f"Mean Dist to Strong Edges: Bridge={al['bridge']['mean_edge_dist_px']}px | Harbor={al['harbor']['mean_edge_dist_px']}px | Acropolis={al['acropolis']['mean_edge_dist_px']}px | River={al['river']['mean_edge_dist_px']}px (Baseline={metrics['random_baseline_edge_dist_px']}px)",
        ),
        (
            0, 1,
            "L3 Close-Up Whitebox Camera (ZERO Re-Modeling — Exact Same Stage 2 3D Scene)",
            Image.open(PATHS["wb_l3"]).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS),
            "Second camera on foreground quay looking across wooden pier & galley through 3-arch bridge up to Acropolis",
        ),
        (
            1, 1,
            "L3 Close-Up Generated Keyframe (track_b_l3)  |  Cross-Camera 3D Consistency",
            Image.open(PATHS["gen_l3"]).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS),
            f"L3 Alignment vs Whitebox: Mean Edge Dist={l3m['mean_edge_dist_px']}px (Med={l3m['median_edge_dist_px']}px) | 4px Recall={l3m['recall_within_4px_pct']}% | Shift=({l3m['local_shift_dx']:+.2f},{l3m['local_shift_dy']:+.2f})px",
        ),
    ]

    for col, row, title, im, badge in panels:
        x0 = pad + col * (cw + pad)
        y0 = header_h + pad + row * (ch + label_h + pad)
        bg = (42, 40, 36) if col == 1 else (34, 38, 46)
        draw.rectangle([x0 - 2, y0 - 2, x0 + cw + 2, y0 + label_h + ch + 2], fill=bg)
        draw.text((x0 + 10, y0 + 9), title, fill=(246, 224, 168) if col == 1 else (210, 220, 232), font=f_lbl)
        canvas.paste(im, (x0, y0 + label_h))

        strip_y = y0 + label_h + ch - 26
        ov = Image.new("RGBA", (cw, 26), (12, 15, 20, 218))
        sub = Image.alpha_composite(canvas.crop((x0, strip_y, x0 + cw, strip_y + 26)).convert("RGBA"), ov).convert("RGB")
        canvas.paste(sub, (x0, strip_y))
        draw = ImageDraw.Draw(canvas)
        draw.text((x0 + 10, strip_y + 5), badge, fill=(135, 240, 195), font=f_met)

    out_path = os.path.join(BOARD_DIR, "track_b_depth_and_l3_board.png")
    canvas.save(out_path, quality=95)
    return out_path


def main():
    s1_oid = np.load(f"{WORK_DIR}/wb_stage1_objid.npy")
    s2_oid = np.load(f"{WORK_DIR}/wb_stage2_objid.npy")
    s2_depth = np.load(f"{WORK_DIR}/wb_stage2_depth.npy")
    edges_rgb = np.asarray(Image.open(PATHS["edges_s2"]).convert("RGB"), dtype=np.uint8)

    gen_s0 = load_rgb(PATHS["gen_s0"])
    gen_s1 = load_rgb(PATHS["gen_s1"])
    gen_s2 = load_rgb(PATHS["gen_s2"])
    gen_s1_naive = load_rgb(PATHS["gen_s1_naive"])
    gen_s2_naive = load_rgb(PATHS["gen_s2_naive"])
    gen_l3 = load_rgb(PATHS["gen_l3"])
    wb_s2 = load_rgb(PATHS["wb_s2"])
    wb_l3 = load_rgb(PATHS["wb_l3"])

    s1_bldg = s1_oid == 4
    s2_bldg = np.isin(s2_oid, [5, 6, 7])

    metrics = {
        "stage0_vs_stage1_locked": bg_consistency(gen_s0, gen_s1, s1_bldg, dilate_px=18),
        "stage0_vs_stage2_locked": bg_consistency(gen_s0, gen_s2, s2_bldg, dilate_px=18),
        "stage0_vs_stage1_raw_mask": bg_consistency(gen_s0, gen_s1, s1_bldg, dilate_px=0),
        "stage0_vs_stage2_raw_mask": bg_consistency(gen_s0, gen_s2, s2_bldg, dilate_px=0),
        "ablation_naive_fullref_s1": bg_consistency(gen_s0, gen_s1_naive, s1_bldg, dilate_px=18),
        "ablation_naive_fullref_s2": bg_consistency(gen_s0, gen_s2_naive, s2_bldg, dilate_px=18),
    }

    # Smoothed structural gradients (suppress fine impasto brush grain to measure true structural boundaries!)
    wb_s2_grad = sobel_mag(box_blur(to_gray(wb_s2), passes=1))
    gen_s2_grad = sobel_mag(box_blur(to_gray(gen_s2), passes=2))
    gen_s2_strong = gen_s2_grad >= np.percentile(gen_s2_grad, 90)
    gen_s2_dist = approx_dist_to_mask(gen_s2_strong, max_r=28)
    metrics["random_baseline_edge_dist_px"] = round(float(gen_s2_dist[s2_depth < 400.0].mean()), 2)

    id_edge = (s2_oid != np.roll(s2_oid, 1, axis=1)) | (s2_oid != np.roll(s2_oid, 1, axis=0))
    id_edge[0, :] = False
    id_edge[:, 0] = False
    d_log = np.log(np.clip(s2_depth, 1.0, 260.0))
    depth_edge = (np.abs(np.diff(d_log, axis=1, prepend=d_log[:, :1]))
                  + np.abs(np.diff(d_log, axis=0, prepend=d_log[:1, :]))) > 0.042

    def zone_edge(oid_val):
        return id_edge & ((s2_oid == oid_val) | (np.roll(s2_oid, 1, 0) == oid_val) | (np.roll(s2_oid, 1, 1) == oid_val))

    metrics["stage2_3d_alignment"] = {
        "all_3d_edges": edge_alignment_metrics(edges_rgb.max(axis=-1) > 20, wb_s2_grad, gen_s2_grad, gen_s2_dist, "all_3d_edges"),
        "bridge": edge_alignment_metrics(zone_edge(6), wb_s2_grad, gen_s2_grad, gen_s2_dist, "3-arch_bridge"),
        "acropolis": edge_alignment_metrics(zone_edge(5), wb_s2_grad, gen_s2_grad, gen_s2_dist, "acropolis_city"),
        "harbor": edge_alignment_metrics(zone_edge(7), wb_s2_grad, gen_s2_grad, gen_s2_dist, "harbor_pier_galley"),
        "river": edge_alignment_metrics(zone_edge(2), wb_s2_grad, gen_s2_grad, gen_s2_dist, "river_shoreline"),
        "terrain_depth": edge_alignment_metrics(depth_edge & (~s2_bldg), wb_s2_grad, gen_s2_grad, gen_s2_dist, "terrain_horizon_cliffs"),
    }

    # L3 Close-Up Whitebox-to-Painting structural alignment
    wb_l3_grad = sobel_mag(box_blur(to_gray(wb_l3), passes=1))
    gen_l3_grad = sobel_mag(box_blur(to_gray(gen_l3), passes=2))
    gen_l3_strong = gen_l3_grad >= np.percentile(gen_l3_grad, 90)
    gen_l3_dist = approx_dist_to_mask(gen_l3_strong, max_r=28)
    wb_l3_edges = wb_l3_grad >= np.percentile(wb_l3_grad, 92)
    metrics["l3_whitebox_alignment"] = edge_alignment_metrics(
        wb_l3_edges, wb_l3_grad, gen_l3_grad, gen_l3_dist, "l3_closeup_full"
    )
    metrics["l3_random_baseline_edge_dist_px"] = round(float(gen_l3_dist.mean()), 2)

    with open(f"{WORK_DIR}/track_b_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    p1 = build_stages_board(metrics)
    p2 = build_depth_and_l3_board(metrics, gen_s2)
    print(json.dumps(metrics, indent=2))
    print(f"\nSaved boards:\n  1. {p1}\n  2. {p2}")


if __name__ == "__main__":
    main()
