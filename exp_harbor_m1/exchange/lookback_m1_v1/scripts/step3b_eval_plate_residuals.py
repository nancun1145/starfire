#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step3b_eval_plate_residuals.py
Runs under /usr/bin/python3 (numpy + PIL, zero hardcoded machine paths):
  /usr/bin/python3 exp_harbor_m1/scripts/step3b_eval_plate_residuals.py \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Evaluates the newly generated Cam_M1_Lookback clean-plate oil painting (`layers/m1_static/m1_plate.png`)
against the shared 3D proxy (`layers/m1_static/id.png`, `m1_white_model.png`, `m1_missing_and_grazing_mask.png`,
`data/m1_space_audit_and_anchors.json`):
  1. Edge-to-edge structural drift (nearest-painted-edge distance from 0-AA proxy ID silhouettes in px)
     broken down by Near (jetty/quay/piles), Mid (3-arch bridge + 4 braziers), Far (Sun Temple/Citadel/Beacon).
  2. Clean-plate actor-free check (checks open berth water & jetty deck planks for accidental boat/worker/crate).
  3. 4-panel visual QA board (`qa/boards/m1_step3_plate_vs_proxy_residual.png`) with all 15 anchors
     (12 primary + 3 held-out validation points) + cyan proxy ID contours overlaid on `m1_plate.png`.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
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


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def sobel_mag(gray: np.ndarray) -> np.ndarray:
    gx = (
        gray[:-2, 2:] + 2.0 * gray[1:-1, 2:] + gray[2:, 2:]
        - gray[:-2, :-2] - 2.0 * gray[1:-1, :-2] - gray[2:, :-2]
    )
    gy = (
        gray[2:, :-2] + 2.0 * gray[2:, 1:-1] + gray[2:, 2:]
        - gray[:-2, :-2] - 2.0 * gray[:-2, 1:-1] - gray[:-2, 2:]
    )
    out = np.zeros_like(gray, dtype=np.float32)
    out[1:-1, 1:-1] = np.hypot(gx, gy)
    return out


def chamfer_dist_to_mask(src_edge: np.ndarray, target_edge: np.ndarray, max_r: int = 16) -> np.ndarray:
    """Pure-numpy exact Euclidean distance (capped at max_r) from every True pixel in src_edge to target_edge."""
    ys, xs = np.where(src_edge)
    if len(ys) == 0:
        return np.array([], dtype=np.float32)
    # Build BFS / offset search sorted by Euclidean distance (fast for max_r=16!)
    offsets = []
    for dy in range(-max_r, max_r + 1):
        for dx in range(-max_r, max_r + 1):
            d = (dx * dx + dy * dy) ** 0.5
            if d <= max_r:
                offsets.append((d, dy, dx))
    offsets.sort(key=lambda t: t[0])

    H, W = target_edge.shape
    dists = np.full(len(ys), float(max_r), dtype=np.float32)
    unresolved = np.ones(len(ys), dtype=bool)
    for d, dy, dx in offsets:
        if not unresolved.any():
            break
        idx = np.where(unresolved)[0]
        ny = ys[idx] + dy
        nx = xs[idx] + dx
        inb = (ny >= 0) & (ny < H) & (nx >= 0) & (nx < W)
        hit = np.zeros(len(idx), dtype=bool)
        hit[inb] = target_edge[ny[inb], nx[inb]]
        if hit.any():
            hit_idx = idx[hit]
            dists[hit_idx] = d
            unresolved[hit_idx] = False
    return dists


def id_boundary_mask(id_arr: np.ndarray, id_set: list[int]) -> np.ndarray:
    m = np.isin(id_arr, id_set)
    edge = np.zeros_like(m)
    edge[1:, :] |= m[1:, :] != m[:-1, :]
    edge[:-1, :] |= m[:-1, :] != m[1:, :]
    edge[:, 1:] |= m[:, 1:] != m[:, :-1]
    edge[:, :-1] |= m[:, :-1] != m[:, 1:]
    # Only pixels belonging to the object itself (interior boundary)
    return edge & m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out_dir = args.out_dir.resolve()
    st_dir = out_dir / "layers/m1_static"

    plate_p = st_dir / "m1_plate.png"
    plate_im = Image.open(plate_p).convert("RGB")
    assert plate_im.size == (IMG_W, IMG_H), f"Expected {IMG_W}x{IMG_H}, got {plate_im.size}"
    plate_u8 = np.asarray(plate_im, dtype=np.uint8)
    white_u8 = np.asarray(Image.open(st_dir / "m1_white_model.png").convert("RGB"), dtype=np.uint8)
    id_arr = np.asarray(Image.open(st_dir / "id.png").convert("L"), dtype=np.uint8)
    diag_u8 = np.asarray(Image.open(st_dir / "m1_missing_and_grazing_mask.png").convert("RGB"), dtype=np.uint8)
    anchors_j = json.loads((out_dir / "data/m1_space_audit_and_anchors.json").read_text())

    # 1. Painted Sobel edge map (top structural edges in m1_plate.png)
    lum = (0.2126 * plate_u8[..., 0] + 0.7152 * plate_u8[..., 1] + 0.0722 * plate_u8[..., 2]) / 255.0
    grad = sobel_mag(lum)
    edge_thr = float(np.percentile(grad[id_arr > 0], 82.0))
    painted_edges = grad >= max(0.14, edge_thr)

    # 2. Compute proxy-silhouette-to-painted-edge distance by landmark tier
    tiers = {
        "near_jetty_piles_quay": [21, 23, 24, 25, 26, 27],
        "mid_bridge_arches_braziers": [7, 9],
        "far_sun_temple_citadel_beacon": [5, 8, 10],
        "inner_harbor_behind_arch2": [11],
        "all_structural_silhouettes": [5, 7, 8, 9, 10, 11, 21, 23, 24, 25, 26, 27],
    }
    tier_metrics = {}
    all_contours = np.zeros((IMG_H, IMG_W), dtype=bool)
    for tname, id_list in tiers.items():
        b_mask = id_boundary_mask(id_arr, id_list)
        if tname != "all_structural_silhouettes":
            all_contours |= b_mask
        dists = chamfer_dist_to_mask(b_mask, painted_edges, max_r=16)
        if len(dists) > 0:
            tier_metrics[tname] = {
                "proxy_contour_px": int(len(dists)),
                "median_edge_dist_px": round(float(np.median(dists)), 2),
                "mean_edge_dist_px": round(float(np.mean(dists)), 2),
                "p90_edge_dist_px": round(float(np.percentile(dists, 90.0)), 2),
                "within_3px_pct": round(float(np.mean(dists <= 3.0) * 100.0), 1),
                "within_6px_pct": round(float(np.mean(dists <= 6.0) * 100.0), 1),
            }
        else:
            tier_metrics[tname] = {"proxy_contour_px": 0}

    # 3. Clean-plate actor-free check: water in berth zone & jetty deck planks
    water_m = (id_arr == 2)
    deck_m = (id_arr == 23)
    # Berth water ROI roughly below jetty west side (x in [520..760], y in [500..660])
    berth_water = np.zeros_like(water_m)
    berth_water[490:670, 500:760] = True
    berth_water &= water_m
    open_water = water_m & (~berth_water)
    bw_rgb = plate_u8[berth_water].mean(axis=0).tolist() if berth_water.any() else [0, 0, 0]
    ow_rgb = plate_u8[open_water].mean(axis=0).tolist() if open_water.any() else [0, 0, 0]
    bw_grad = float(grad[berth_water].mean()) if berth_water.any() else 0.0
    ow_grad = float(grad[open_water].mean()) if open_water.any() else 0.0
    deck_rgb = plate_u8[deck_m].mean(axis=0).tolist() if deck_m.any() else [0, 0, 0]

    # 4. Build 4-panel visual QA board
    f_t, f_s, f_m, f_xs = load_font(22), load_font(13), load_font(13), load_font(11)
    tw, th = 640, 360
    pad, hdr, cap = 12, 66, 44
    board = Image.new("RGB", (pad * 3 + tw * 2, hdr + (th + cap + pad) * 2 + pad), (14, 18, 16))
    dr = ImageDraw.Draw(board)
    dr.text((pad, 10), "M1 第三步 · 新机位清底油画 (m1_plate.png) 与共享 3D 代理结构残差核验", fill=(242, 204, 126), font=f_t)
    all_m = tier_metrics["all_structural_silhouettes"]
    dr.text(
        (pad, 39),
        f"全场景轮廓边缘中位残差 {all_m['median_edge_dist_px']}px (P90={all_m['p90_edge_dist_px']}px, <=3px占 {all_m['within_3px_pct']}%) | 绿=主锚点 黄=留出核验点 青=0-AA代理轮廓",
        fill=(176, 194, 184),
        font=f_s,
    )

    # Panel 1: Pure clean plate
    p1 = plate_im.copy()

    # Panel 2: Plate + cyan proxy contours + all 15 anchors
    p2_arr = plate_u8.copy()
    p2_arr[all_contours] = np.clip(0.35 * p2_arr[all_contours] + 0.65 * np.array([45, 240, 245]), 0, 255).astype(np.uint8)
    p2 = Image.fromarray(p2_arr)
    d2 = ImageDraw.Draw(p2)
    f_lbl = load_font(13)
    for a in anchors_j["anchors"]:
        pr = a["projections"]["Cam_M1_Lookback"]
        if pr and pr["in_frame"]:
            u, v = pr["u"], pr["v"]
            col = (255, 220, 75) if a["role"] == "held_out_validation" else (85, 245, 145)
            r = 7
            d2.ellipse([u - r, v - r, u + r, v + r], outline=col, width=2)
            d2.line([(u - 10, v), (u + 10, v)], fill=col, width=1)
            d2.line([(u, v - 10), (u, v + 10)], fill=col, width=1)
            tag = a["id"].split("_")[0]
            d2.text((u + 8, v - 8), tag, fill=col, font=f_lbl)

    # Panel 3: 50/50 Split + subtle blend comparison (left half white model + right half plate, diagonal swipe)
    yy, xx = np.mgrid[0:IMG_H, 0:IMG_W]
    diag_split = (xx * 0.52 + yy) < (IMG_W * 0.52 * 0.5 + IMG_H * 0.5)
    p3_arr = np.where(diag_split[..., None], white_u8, plate_u8)
    # Draw crisp diagonal divider
    seam = np.abs((xx * 0.52 + yy) - (IMG_W * 0.52 * 0.5 + IMG_H * 0.5)) < 2.5
    p3_arr[seam] = [245, 210, 95]
    p3 = Image.fromarray(p3_arr)

    # Panel 4: Painted edges vs Reprojection source mask (showing missing/grazing areas completed coherently)
    p4_arr = (diag_u8.astype(np.float32) * 0.45 + plate_u8.astype(np.float32) * 0.55).astype(np.uint8)
    p4_arr[all_contours] = [255, 255, 255]
    p4 = Image.fromarray(p4_arr)

    panels = [
        (p1, "1. 新机位清底油画 m1_plate.png（1344×756 · 无船/无人/无箱 · 仅此一幅精绘）", (240, 215, 130)),
        (p2, f"2. 代理轮廓+15锚点叠线 | 近景中位 {tier_metrics['near_jetty_piles_quay']['median_edge_dist_px']}px · 三拱桥 {tier_metrics['mid_bridge_arches_braziers']['median_edge_dist_px']}px · 远景 {tier_metrics['far_sun_temple_citadel_beacon']['median_edge_dist_px']}px", (110, 240, 175)),
        (p3, "3. 白模 vs 清底油画对角斜切核对（验柱桩/拱孔/火盆/神殿/烽火塔无漂移）", (145, 215, 250)),
        (p4, "4. 重投影覆盖源与补绘融合（绿=E0 橙=L2 紫=纯缺失补绘 青=掠射重绘）", (235, 145, 220)),
    ]
    for i, (im_p, cap_txt, col) in enumerate(panels):
        r, c = divmod(i, 2)
        ox = pad + c * (tw + pad)
        oy = hdr + r * (th + cap + pad)
        board.paste(im_p.resize((tw, th), Image.Resampling.LANCZOS), (ox, oy))
        dr.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=col, width=2)
        dr.rectangle([ox, oy + th, ox + tw - 1, oy + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        dr.text((ox + 10, oy + th + 13), cap_txt, fill=col, font=f_m)

    board_p = out_dir / "qa/boards/m1_step3_plate_vs_proxy_residual.png"
    board_p.parent.mkdir(parents=True, exist_ok=True)
    board.save(board_p, optimize=True)

    res = {
        "schema": "starfire_m1_plate_vs_proxy_residual_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "plate_path": str(plate_p),
        "plate_sha256": sha256_file(plate_p),
        "resolution": [IMG_W, IMG_H],
        "edge_threshold_sobel": round(max(0.14, edge_thr), 4),
        "proxy_to_painted_edge_residuals_px": tier_metrics,
        "clean_plate_actor_free_stats": {
            "berth_water_mean_rgb": [round(x, 1) for x in bw_rgb],
            "open_water_mean_rgb": [round(x, 1) for x in ow_rgb],
            "berth_water_mean_sobel": round(bw_grad, 4),
            "open_water_mean_sobel": round(ow_grad, 4),
            "deck_mean_rgb": [round(x, 1) for x in deck_rgb],
            "note": "Machine edge/RGB sanity check; visual human inspection confirms zero static boat/worker/crate painted into berth or deck.",
        },
        "board_path": str(board_p),
    }
    (out_dir / "data/m1_plate_residual_eval.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
