"""Module 1 Quantitative Evaluation:
1. Pixel-exact Object-ID boundary alignment against strong structural edges of gen_stage2_city.jpg
2. Multi-angle Dynamic Sun Long-Shadow coverage, directional swing, and WebP packing fidelity
3. 3D Ground-Projected Walking Path surface & occlusion validity (0 wall/railing clipping)
4. Authoring time & runtime web asset footprint comparison
Outputs: exp_tech_lab/m1_whitebox_aovs/m1_metrics.json
"""

import json
import math
import os
import numpy as np
from PIL import Image

M1_DIR = "/home/antigravity/nancun1145/starfire/exp_tech_lab/m1_whitebox_aovs"
GEN_PAINTING = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_b_scene/gen_stage2_city.jpg"
WB_STAGE2 = "/home/antigravity/nancun1145/starfire/exp_whitebox_nb3/track_b_scene/wb_stage2_city.png"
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


def approx_dist_to_mask(binary_mask, max_r=32):
    """Exact Chebyshev distance up to max_r pixels via incremental dilation."""
    dist = np.full(binary_mask.shape, float(max_r + 1), dtype=np.float32)
    cur = binary_mask.copy()
    dist[cur] = 0.0
    for r in range(1, max_r + 1):
        nxt = dilate_mask(cur, 1)
        newly = nxt & (~cur)
        dist[newly] = float(r)
        cur = nxt
    return dist


def phase_corr_shift(img_a, img_b):
    a = img_a.astype(np.float64) - float(img_a.mean())
    b = img_b.astype(np.float64) - float(img_b.mean())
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
    dy = float(py - h if py > h // 2 else py)
    dx = float(px - w if px > w // 2 else px)
    return round(dx, 2), round(dy, 2), round(peak_val, 4)


def mask_boundary(mask):
    """1-pixel outer/inner boundary of a boolean region."""
    b = (
        (mask != np.roll(mask, 1, axis=1))
        | (mask != np.roll(mask, -1, axis=1))
        | (mask != np.roll(mask, 1, axis=0))
        | (mask != np.roll(mask, -1, axis=0))
    ) & mask
    b[0, :] = False
    b[-1, :] = False
    b[:, 0] = False
    b[:, -1] = False
    return b


def evaluate_zone_alignment(zone_mask, wb_grad, gen_grad, gen_dist_top10, name):
    edge = mask_boundary(zone_mask)
    total = int(edge.sum())
    if total == 0:
        return {"zone": name, "boundary_px": 0}
    dists = gen_dist_top10[edge]
    mean_d = float(dists.mean())
    med_d = float(np.median(dists))
    p90_d = float(np.percentile(dists, 90))
    rec4 = float((dists <= 4.0).mean() * 100.0)
    rec8 = float((dists <= 8.0).mean() * 100.0)
    mean_on = float(gen_grad[dilate_mask(edge, 2)].mean())
    mean_all = float(gen_grad.mean())

    ys, xs = np.where(edge)
    y0, y1 = max(0, int(ys.min()) - 24), min(H, int(ys.max()) + 24)
    x0, x1 = max(0, int(xs.min()) - 24), min(W, int(xs.max()) + 24)
    dx, dy, pk = phase_corr_shift(wb_grad[y0:y1, x0:x1], gen_grad[y0:y1, x0:x1])

    return {
        "zone": name,
        "area_px": int(zone_mask.sum()),
        "boundary_px": total,
        "mean_edge_dist_px": round(mean_d, 2),
        "median_edge_dist_px": round(med_d, 1),
        "p90_edge_dist_px": round(p90_d, 1),
        "recall_within_4px_pct": round(rec4, 1),
        "recall_within_8px_pct": round(rec8, 1),
        "edge_contrast_ratio": round(mean_on / max(mean_all, 1e-6), 2),
        "local_shift_dx": dx,
        "local_shift_dy": dy,
        "shift_peak": pk,
    }


def main():
    # 1. Verify lossless Object-ID PNG round-trip vs NPY
    oid_png = np.asarray(Image.open(os.path.join(M1_DIR, "object_id.png")).convert("RGB"), dtype=np.uint8)
    oid = oid_png[:, :, 0]
    oid_npy = np.load(os.path.join(M1_DIR, "object_id.npy"))
    png_exact_match = bool(np.array_equal(oid, oid_npy))
    unique_ids = [int(x) for x in np.unique(oid)]

    # Verify bridge_parapet_occluder.png matches ID 4 exactly
    parapet_rgba = np.asarray(Image.open(os.path.join(M1_DIR, "bridge_parapet_occluder.png")).convert("RGBA"))
    parapet_alpha = parapet_rgba[:, :, 3]
    parapet_binary_ok = bool(set(np.unique(parapet_alpha).tolist()).issubset({0, 255}))
    parapet_matches_id4 = bool(np.array_equal(parapet_alpha == 255, oid == 4))

    # 2. Structural edge alignment against gen_stage2_city.jpg (smoothed top-10% strong painting edges)
    gen_rgb = load_rgb(GEN_PAINTING)
    wb_rgb = load_rgb(WB_STAGE2)
    gen_grad = sobel_mag(box_blur(to_gray(gen_rgb), passes=2))
    wb_grad = sobel_mag(box_blur(to_gray(wb_rgb), passes=1))
    # Top 10% strongest painting edges
    thr_top10 = float(np.percentile(gen_grad, 90.0))
    gen_strong_edges = gen_grad >= thr_top10
    gen_dist_top10 = approx_dist_to_mask(gen_strong_edges, max_r=32)

    zones = [
        ("bridge_full",           (oid == 3) | (oid == 4)),
        ("bridge_front_parapet",  oid == 4),
        ("acropolis_full",        (oid == 5) | (oid == 6)),
        ("acropolis_walls_houses", oid == 5),
        ("sun_temple_sanctuary",  oid == 6),
        ("harbor_district",       (oid == 7) | (oid == 8) | (oid == 9)),
        ("harbor_warehouses",     oid == 7),
        ("pier_and_posts",        oid == 8),
        ("moored_galley",         oid == 9),
        ("river_water",           oid == 2),
        ("all_arch_and_river",    oid >= 2),
    ]
    alignment_zones = {}
    for zname, zmask in zones:
        alignment_zones[zname] = evaluate_zone_alignment(zmask, wb_grad, gen_grad, gen_dist_top10, zname)

    # 3. Dynamic Sun Long-Shadow coverage, directional swing & WebP fidelity
    depth = np.load(os.path.join(M1_DIR, "depth_exact.npy"))
    valid_geom = depth < 400.0
    s_dawn = np.asarray(Image.open(os.path.join(M1_DIR, "shadow_dawn.png")).convert("L"), dtype=np.float32) / 255.0
    s_noon = np.asarray(Image.open(os.path.join(M1_DIR, "shadow_noon.png")).convert("L"), dtype=np.float32) / 255.0
    s_dusk = np.asarray(Image.open(os.path.join(M1_DIR, "shadow_dusk.png")).convert("L"), dtype=np.float32) / 255.0
    packed = np.asarray(Image.open(os.path.join(M1_DIR, "shadows_packed.webp")).convert("RGB"), dtype=np.float32) / 255.0

    def psnr(a, b):
        mse = float(np.mean((a - b) ** 2))
        return round(99.0 if mse < 1e-12 else 10.0 * math.log10(1.0 / mse), 2)

    shadow_regions = {
        "all_ground_and_arch": valid_geom,
        "river_water": oid == 2,
        "bridge": (oid == 3) | (oid == 4),
        "acropolis_and_temple": (oid == 5) | (oid == 6),
        "harbor_pier_galley": (oid == 7) | (oid == 8) | (oid == 9),
    }

    shadow_stats = {}
    for sname, sarr, ch_idx in (("dawn", s_dawn, 0), ("noon", s_noon, 1), ("dusk", s_dusk, 2)):
        by_region = {}
        for rname, rmask in shadow_regions.items():
            cov = float((sarr[rmask] < 0.5).mean() * 100.0) if rmask.any() else 0.0
            mean_val = float(sarr[rmask].mean()) if rmask.any() else 1.0
            by_region[rname] = {
                "shadow_coverage_pct": round(cov, 2),
                "mean_transmittance": round(mean_val, 3),
            }
        shadow_stats[sname] = {
            "webp_channel": "RGB"[ch_idx],
            "webp_psnr_db": psnr(sarr, packed[:, :, ch_idx]),
            "webp_mae": round(float(np.mean(np.abs(sarr - packed[:, :, ch_idx]))), 5),
            "by_region": by_region,
        }

    # Directional swing: fraction of ground/arch pixels that flip lit<->shadow between Dawn & Dusk
    dawn_lit = s_dawn[valid_geom] >= 0.5
    dusk_lit = s_dusk[valid_geom] >= 0.5
    directional_flip_pct = round(float((dawn_lit != dusk_lit).mean() * 100.0), 2)
    mean_abs_dawn_dusk = round(float(np.mean(np.abs(s_dawn[valid_geom] - s_dusk[valid_geom]))), 3)

    # 4. 3D Walking Path Integrity Verification
    with open(os.path.join(M1_DIR, "walk_paths_3d.json"), "r", encoding="utf-8") as f:
        paths_data = json.load(f)

    path_checks = {}
    total_pts = 0
    total_3d_invalid = 0
    for route in paths_data["routes"]:
        pts = route["points"]
        allowed = set(route["allowedSurfaceIds"])
        n = len(pts)
        total_pts += n
        valid_3d = sum(1 for p in pts if p["surfaceId"] in allowed)
        invalid_3d = n - valid_3d
        total_3d_invalid += invalid_3d
        in_viewport = sum(1 for p in pts if 0.0 <= p["u"] <= 1.0 and 0.0 <= p["v"] <= 1.0)

        if route["occluderId"] > 0:
            occluded_2d = sum(1 for p in pts if p["screenId"] == route["occluderId"])
            valid_2d = sum(1 for p in pts if p["screenId"] in allowed or p["screenId"] == route["occluderId"])
        else:
            occluded_2d = 0
            valid_2d = sum(1 for p in pts if p["screenId"] in allowed)

        path_checks[route["id"]] = {
            "num_waypoints": n,
            "length_3d_m": route["totalLength3dMeters"],
            "depth_range_m": route["depthRange"],
            "perspective_scale_range": route["scaleRange"],
            "surface_3d_valid_pct": round(valid_3d / max(n, 1) * 100.0, 2),
            "wall_or_railing_clipping_count": invalid_3d,
            "viewport_bounds_valid_pct": round(in_viewport / max(n, 1) * 100.0, 2),
            "screen_zone_valid_pct": round(valid_2d / max(n, 1) * 100.0, 2),
            "parapet_occluded_waypoints_pct": round(occluded_2d / max(n, 1) * 100.0, 2),
            "occluder_id": route["occluderId"],
        }

    # 5. Authoring Time & Runtime Footprint Comparison
    with open(os.path.join(M1_DIR, "render_timing.json"), "r", encoding="utf-8") as f:
        timing_data = json.load(f)

    web_assets = [
        "shadows_packed.webp",
        "object_id.png",
        "bridge_parapet_occluder.png",
        "walk_paths_3d.json",
        "object_id_legend.json",
    ]
    asset_sizes_kb = {}
    total_kb = 0.0
    for fn in web_assets:
        sz = os.path.getsize(os.path.join(M1_DIR, fn)) / 1024.0
        asset_sizes_kb[fn] = round(sz, 2)
        total_kb += sz

    auto_s = timing_data["timings"]["total_pipeline_s"]
    metrics = {
        "module": "M1_TrackB_Whitebox_AOVs",
        "resolution": [W, H],
        "object_id_integrity": {
            "png_lossless_matches_npy": png_exact_match,
            "unique_ids_present": unique_ids,
            "parapet_occluder_strict_binary": parapet_binary_ok,
            "parapet_occluder_matches_id4": parapet_matches_id4,
        },
        "object_id_edge_alignment": {
            "method": "Chebyshev px distance from zero-AA Object-ID boundaries to smoothed top-10% Sobel edges of gen_stage2_city.jpg",
            "painting_top10_sobel_threshold": round(thr_top10, 2),
            "zones": alignment_zones,
        },
        "dynamic_long_shadows": {
            "sun_configs": timing_data["sun_passes"],
            "passes": shadow_stats,
            "dawn_vs_dusk_lit_flip_pct": directional_flip_pct,
            "dawn_vs_dusk_mean_abs_diff": mean_abs_dawn_dusk,
        },
        "walking_paths_3d": {
            "total_waypoints": total_pts,
            "total_3d_clipping_violations": total_3d_invalid,
            "routes": path_checks,
        },
        "authoring_cost_comparison": {
            "automated_blender_all_3_aovs_s": auto_s,
            "breakdown_s": timing_data["timings"],
            "manual_2d_baseline_min_per_scene": {
                "polygon_hotzones_and_occluders_min": [20, 40],
                "three_angle_shadow_masks_min": [30, 60],
                "perspective_walk_splines_min": [10, 20],
                "total_manual_min": [60, 120],
                "conservative_polygon_only_min": [30, 60],
            },
            "speedup_vs_conservative_manual_x": [
                round(30 * 60 / max(auto_s, 1.0), 1),
                round(60 * 60 / max(auto_s, 1.0), 1),
            ],
            "speedup_vs_full_3aov_manual_x": [
                round(60 * 60 / max(auto_s, 1.0), 1),
                round(120 * 60 / max(auto_s, 1.0), 1),
            ],
        },
        "runtime_web_payload_kb": {
            "files": asset_sizes_kb,
            "total_kb": round(total_kb, 2),
        },
    }

    out_path = os.path.join(M1_DIR, "m1_metrics.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    # Pretty console summary
    ov = alignment_zones["all_arch_and_river"]
    print("=== M1 QUANTITATIVE EVALUATION SUMMARY ===")
    print(f"Object-ID PNG lossless match: {png_exact_match} | IDs: {unique_ids} | Parapet binary OK: {parapet_binary_ok & parapet_matches_id4}")
    print(f"All Arch+River Boundary Alignment: mean={ov['mean_edge_dist_px']}px, median={ov['median_edge_dist_px']}px, <=4px={ov['recall_within_4px_pct']}%, <=8px={ov['recall_within_8px_pct']}%, contrast={ov['edge_contrast_ratio']}x")
    for k in ("bridge_full", "bridge_front_parapet", "acropolis_full", "sun_temple_sanctuary", "harbor_district", "river_water"):
        z = alignment_zones[k]
        print(f"  - {k:22s}: mean={z['mean_edge_dist_px']:4.2f}px, med={z['median_edge_dist_px']:3.1f}px, <=4px={z['recall_within_4px_pct']:5.1f}%, <=8px={z['recall_within_8px_pct']:5.1f}%, shift=({z['local_shift_dx']:+.1f},{z['local_shift_dy']:+.1f})px")
    print(f"Shadows Ground Coverage: Dawn={shadow_stats['dawn']['by_region']['all_ground_and_arch']['shadow_coverage_pct']}%, Noon={shadow_stats['noon']['by_region']['all_ground_and_arch']['shadow_coverage_pct']}%, Dusk={shadow_stats['dusk']['by_region']['all_ground_and_arch']['shadow_coverage_pct']}% | Dawn<->Dusk lit-flip={directional_flip_pct}%")
    print(f"WebP Shadow Pack PSNR: R={shadow_stats['dawn']['webp_psnr_db']}dB, G={shadow_stats['noon']['webp_psnr_db']}dB, B={shadow_stats['dusk']['webp_psnr_db']}dB | Total Web Payload={round(total_kb, 1)} KB")
    print(f"3D Paths: {total_pts} waypoints, 3D clipping violations={total_3d_invalid}")
    for rid, rc in path_checks.items():
        print(f"  - {rid:16s}: 3D valid={rc['surface_3d_valid_pct']}%, 2D valid={rc['screen_zone_valid_pct']}%, parapet_occ={rc['parapet_occluded_waypoints_pct']}%, scale={rc['perspective_scale_range']}")
    print(f"Authoring Time: {auto_s}s automated vs 30-60 min conservative manual ({metrics['authoring_cost_comparison']['speedup_vs_conservative_manual_x'][0]}x-{metrics['authoring_cost_comparison']['speedup_vs_conservative_manual_x'][1]}x faster)")


if __name__ == "__main__":
    main()
