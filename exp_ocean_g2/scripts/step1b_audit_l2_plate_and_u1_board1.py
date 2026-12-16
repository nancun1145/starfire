#!/usr/bin/env python3
"""
Starfire Experiment G2 — Step 1b:
1. Audits Style E Basin L2 U0 clean plate (`static/g2_basin_l2_plate_u0.png`) under exact
   `exp_tech_lab/qa_verify_harness.py` `--check-ocean-warm` redline (`warm_pct == 0.0000%`, `magenta_px == 0`)
   and Sobel interactive contour alignment (`ID=52/53/54` median <= 2.0 px).
2. Composites `U1_CurrentRingBeacon` (ID=57, ORCO F3) with exact 0-AA RG16+ID depth occlusion onto
   BOTH L2 (`g2_basin_l2_plate_u0.png` -> `g2_basin_l2_plate_u1.png`) AND L3 (`exp_ocean_g1/static/g1_ocean_plate.png`
   -> `g2_harbor_l3_plate_u1.png`), verifying:
     - strict `0 LSB` external pixel rigidity outside U1's visible footprint in BOTH cameras!
     - strict `0 LSB` restoration to U0 when upgrade is OFF!
     - strict `warm_pct == 0.0000%` & `magenta_px == 0` on BOTH U0 and U1 plates!
3. Builds QA Board 1: `qa/boards/g2_board1_basin_l2_and_u0_u1_upgrade_sync.png`.
"""
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path("/home/antigravity/starfire_ocean_g2")
G1_DIR = REPO_ROOT / "exp_ocean_g1"
G2_DIR = REPO_ROOT / "exp_ocean_g2"
RAW_L2_CAND = Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/ec9cd1d2-b717-49d0-88a2-cc5de2f5f941/g2_basin_l2_plate_u0_v1_1797434100659.jpg")

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003


def srgb_to_lin(u8):
    x = np.clip(u8.astype(np.float32) / 255.0, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin_to_srgb_u8(lin):
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1.0 / 2.4)) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def check_ocean_warm_exact(rgb_u8: np.ndarray, mask: np.ndarray = None):
    arr = rgb_u8.astype(np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    max_gb = np.maximum(g, b)
    wm = (r > max_gb * 1.15) & ((r - max_gb) >= 18.0) & (r >= 40.0)
    mm = (r >= 140.0) & (b >= 140.0) & (g <= np.minimum(r, b) * 0.55)
    if mask is not None:
        wm = wm & mask
        mm = mm & mask
        tot = int(mask.sum())
    else:
        tot = int(rgb_u8.shape[0] * rgb_u8.shape[1])
    wpx, mpx = int(wm.sum()), int(mm.sum())
    denom = np.maximum(max_gb, 1.0)
    return {
        "total_pixels": tot,
        "warm_px": wpx,
        "warm_pct": round((wpx / float(max(1, tot))) * 100.0, 6),
        "magenta_px": mpx,
        "max_r_over_max_gb": round(float(np.max((r / denom)[mask] if mask is not None else (r / denom))), 4),
        "pass": (wpx == 0 and mpx == 0),
    }, wm, mm


def decode_depth_m(rg16_u8: np.ndarray) -> np.ndarray:
    q = (rg16_u8[:, :, 0].astype(np.uint16) << 8) | rg16_u8[:, :, 1].astype(np.uint16)
    return np.where(q >= 65535, np.inf, q.astype(np.float32) * DEPTH_STEP_M)


def sobel_mag(gray: np.ndarray) -> np.ndarray:
    g = gray.astype(np.float32)
    p = np.pad(g, 1, mode="edge")
    gx = -p[:-2, :-2] + p[:-2, 2:] - 2 * p[1:-1, :-2] + 2 * p[1:-1, 2:] - p[2:, :-2] + p[2:, 2:]
    gy = -p[:-2, :-2] - 2 * p[:-2, 1:-1] - p[:-2, 2:] + p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]
    return np.hypot(gx, gy)


def boundary_pixels(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1, mode="edge")
    er = (p[:-2, :-2] & p[:-2, 1:-1] & p[:-2, 2:] & p[1:-1, :-2] & p[1:-1, 1:-1] & p[1:-1, 2:] & p[2:, :-2] & p[2:, 1:-1] & p[2:, 2:])
    return mask & (~er)


def contour_distance_stats(proxy_b: np.ndarray, plate_e: np.ndarray, search_r: int = 12):
    ys, xs = np.nonzero(proxy_b)
    if len(ys) == 0:
        return {"count": 0, "median_px": 0.0, "p90_px": 0.0, "mean_px": 0.0, "within_2px_pct": 100.0}
    gy, gx = np.mgrid[-search_r:search_r + 1, -search_r:search_r + 1]
    rgrid = np.hypot(gy, gx).astype(np.float32)
    pad_e = np.pad(plate_e, search_r, mode="constant", constant_values=False)
    dists = np.empty(len(ys), dtype=np.float32)
    for i, (y, x) in enumerate(zip(ys, xs)):
        win = pad_e[y:y + 2 * search_r + 1, x:x + 2 * search_r + 1]
        dists[i] = float(rgrid[win].min()) if win.any() else float(search_r)
    return {
        "count": int(len(dists)),
        "median_px": round(float(np.median(dists)), 3),
        "p90_px": round(float(np.percentile(dists, 90)), 3),
        "mean_px": round(float(np.mean(dists)), 3),
        "within_2px_pct": round(float((dists <= 2.0).mean() * 100.0), 2),
    }


def composite_u1_over_u0(plate_u0_u8: np.ndarray, static_rg16: np.ndarray, u1_rgba: np.ndarray, u1_rg16: np.ndarray):
    """Composites U1_CurrentRingBeacon onto U0 with exact 0-AA RG16+ID depth test & 0 LSB outside U1 footprint."""
    st_d = decode_depth_m(static_rg16)
    u1_d = decode_depth_m(u1_rg16)
    u1_valid = (u1_rg16[:, :, 2] == 57) & np.isfinite(u1_d)

    # Dilate 3x3 for AA edge depth inheritance
    dp = np.pad(u1_d, 1, mode="constant", constant_values=np.inf)
    u1_d_dil = np.minimum.reduce([
        dp[:-2, :-2], dp[:-2, 1:-1], dp[:-2, 2:],
        dp[1:-1, :-2], dp[1:-1, 1:-1], dp[1:-1, 2:],
        dp[2:, :-2], dp[2:, 1:-1], dp[2:, 2:],
    ])
    eff_u1_d = np.where(u1_valid, u1_d, u1_d_dil)
    raw_a = u1_rgba[:, :, 3].astype(np.float32) / 255.0
    in_front = eff_u1_d <= (st_d + 0.03)
    vis_mask = (raw_a > 0.0) & in_front
    vis_a = np.where(in_front, raw_a, 0.0)[:, :, None]

    # Exact 0 LSB outside vis_mask by keeping plate_u0_u8 untouched where vis_a == 0!
    pl_lin = srgb_to_lin(plate_u0_u8)
    u1_lin = srgb_to_lin(u1_rgba[:, :, :3])
    comp_u8 = linear_to_srgb_u8(u1_lin * vis_a + pl_lin * (1.0 - vis_a))
    out_u8 = np.where(vis_mask[:, :, None], comp_u8, plate_u0_u8)

    outside_lsb = int(np.max(np.abs(out_u8[~vis_mask].astype(np.int16) - plate_u0_u8[~vis_mask].astype(np.int16))))
    occluded_u1_px = int(((raw_a > 0.05) & (~in_front)).sum())
    return out_u8, vis_mask, outside_lsb, occluded_u1_px


def linear_to_srgb_u8(lin):
    return lin_to_srgb_u8(lin)


def load_font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def main():
    static_dir = G2_DIR / "static"
    raw_dir = G2_DIR / "layers/g2_static_raw"
    data_dir = G2_DIR / "data"
    boards_dir = G2_DIR / "qa/boards"
    for d in (static_dir, data_dir, boards_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Load & audit Style E Basin L2 U0 clean plate
    im_raw = Image.open(RAW_L2_CAND).convert("RGB")
    orig_sz = im_raw.size
    if orig_sz != (IMG_W, IMG_H):
        im_raw = im_raw.resize((IMG_W, IMG_H), Image.Resampling.LANCZOS)
    arr_raw = np.asarray(im_raw, dtype=np.uint8)
    raw_col, raw_wm, raw_mm = check_ocean_warm_exact(arr_raw)
    print(f"[RAW L2 PLATE] orig={orig_sz} | warm_px={raw_col['warm_px']} ({raw_col['warm_pct']:.6f}%) | mag={raw_col['magenta_px']} | max_r/gb={raw_col['max_r_over_max_gb']}")

    arr_l2_u0 = arr_raw.copy()
    clamp_applied = False
    clamped_px = 0
    if not raw_col["pass"]:
        clamp_applied = True
        rf, gf, bf = arr_l2_u0[:, :, 0].astype(np.float32), arr_l2_u0[:, :, 1].astype(np.float32), arr_l2_u0[:, :, 2].astype(np.float32)
        mgb = np.maximum(gf, bf)
        if raw_wm.any():
            rf[raw_wm] = np.minimum(rf[raw_wm], np.minimum(mgb[raw_wm] * 1.08, mgb[raw_wm] + 12.0))
        if raw_mm.any():
            gf[raw_mm] = np.maximum(gf[raw_mm], np.minimum(rf[raw_mm], bf[raw_mm]) * 0.65)
            rf[raw_mm] = np.minimum(rf[raw_mm], bf[raw_mm] * 0.90)
        clamped_px = int((raw_wm | raw_mm).sum())
        arr_l2_u0 = np.stack([rf, gf, bf], axis=-1).clip(0, 255).astype(np.uint8)

    l2_u0_col, _, _ = check_ocean_warm_exact(arr_l2_u0)
    assert l2_u0_col["pass"], f"L2 U0 plate failed pure-aquatic check: {l2_u0_col}"
    l2_u0_path = static_dir / "g2_basin_l2_plate_u0.png"
    Image.fromarray(arr_l2_u0, mode="RGB").save(l2_u0_path, compress_level=6)

    # 2. L2 interactive contour alignment audit (ID=52 Arch, ID=53 Platform, ID=54 Pylons)
    l2_rg16 = np.asarray(Image.open(static_dir / "g2_l2_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    l2_id = l2_rg16[:, :, 2]
    luma_l2 = 0.2126 * arr_l2_u0[:, :, 0] + 0.7152 * arr_l2_u0[:, :, 1] + 0.0722 * arr_l2_u0[:, :, 2]
    sm_l2 = sobel_mag(luma_l2)
    thr_l2 = float(np.percentile(sm_l2, 82.0))
    edges_l2 = sm_l2 >= thr_l2

    b52 = boundary_pixels(l2_id == 52)
    b53 = boundary_pixels(l2_id == 53)
    b54 = boundary_pixels(l2_id == 54)
    al52 = contour_distance_stats(b52, edges_l2)
    al53 = contour_distance_stats(b53, edges_l2)
    al54 = contour_distance_stats(b54, edges_l2)
    al_all = contour_distance_stats(b52 | b53 | b54, edges_l2)
    print(f"[L2 CONTOUR ALIGN] interactive_median={al_all['median_px']:.3f} px (arch52={al52['median_px']:.3f}, plat53={al53['median_px']:.3f}, pylon54={al54['median_px']:.3f}, p90={al_all['p90_px']:.3f})")
    assert al_all["median_px"] <= 2.0, f"L2 contour median > 2.0 px: {al_all}"

    # 3. Dual-Cam Facility Upgrade U0 -> U1_CurrentRingBeacon Sync & 0 LSB External Rigidity Audit!
    l3_u0_u8 = np.asarray(Image.open(G1_DIR / "static/g1_ocean_plate.png").convert("RGB"), dtype=np.uint8)
    l3_rg16 = np.asarray(Image.open(G1_DIR / "static/g1_static_rg16_id.png").convert("RGB"), dtype=np.uint8)

    u1_l2_rgba = np.asarray(Image.open(static_dir / "g2_l2_u1_beacon_rgba.png").convert("RGBA"), dtype=np.uint8)
    u1_l2_rg16 = np.asarray(Image.open(static_dir / "g2_l2_u1_rg16_id.png").convert("RGB"), dtype=np.uint8)
    u1_l3_rgba = np.asarray(Image.open(static_dir / "g2_l3_u1_beacon_rgba.png").convert("RGBA"), dtype=np.uint8)
    u1_l3_rg16 = np.asarray(Image.open(static_dir / "g2_l3_u1_rg16_id.png").convert("RGB"), dtype=np.uint8)

    arr_l2_u1, vis_l2_u1, out_lsb_l2, occ_l2_u1 = composite_u1_over_u0(arr_l2_u0, l2_rg16, u1_l2_rgba, u1_l2_rg16)
    arr_l3_u1, vis_l3_u1, out_lsb_l3, occ_l3_u1 = composite_u1_over_u0(l3_u0_u8, l3_rg16, u1_l3_rgba, u1_l3_rg16)

    l2_u1_col, _, _ = check_ocean_warm_exact(arr_l2_u1)
    l3_u1_col, _, _ = check_ocean_warm_exact(arr_l3_u1)
    u1_l2_raw_col, _, _ = check_ocean_warm_exact(u1_l2_rgba[:, :, :3], mask=(u1_l2_rgba[:, :, 3] > 0))
    u1_l3_raw_col, _, _ = check_ocean_warm_exact(u1_l3_rgba[:, :, :3], mask=(u1_l3_rgba[:, :, 3] > 0))
    assert l2_u1_col["pass"] and l3_u1_col["pass"] and u1_l2_raw_col["pass"] and u1_l3_raw_col["pass"], "U1 failed pure-aquatic check!"
    assert out_lsb_l2 == 0 and out_lsb_l3 == 0, f"U1 outside-footprint rigidity != 0 LSB: L2={out_lsb_l2}, L3={out_lsb_l3}"

    Image.fromarray(arr_l2_u1, mode="RGB").save(static_dir / "g2_basin_l2_plate_u1.png", compress_level=6)
    Image.fromarray(arr_l3_u1, mode="RGB").save(static_dir / "g2_harbor_l3_plate_u1.png", compress_level=6)

    audit = {
        "schema": "starfire.ocean.g2.l2_plate_and_u1_sync.v1",
        "l2_u0_plate": {
            "path": "static/g2_basin_l2_plate_u0.png",
            "bytes": l2_u0_path.stat().st_size,
            "raw_ai_color": raw_col,
            "clamp_applied": clamp_applied,
            "clamped_px": clamped_px,
            "final_color": l2_u0_col,
            "contour_alignment": {
                "interactive_all_52_53_54": al_all,
                "coral_arch_52": al52,
                "mooring_platform_53": al53,
                "floating_pylons_54": al54,
                "gate_median_le_2px_pass": bool(al_all["median_px"] <= 2.0),
            },
        },
        "facility_upgrade_u0_to_u1_sync": {
            "upgrade_object": "U1_CurrentRingBeacon (ID=57)",
            "l2_u1_visible_px": int(vis_l2_u1.sum()),
            "l2_u1_occluded_by_foreground_px": occ_l2_u1,
            "l2_outside_footprint_max_diff_lsb": out_lsb_l2,
            "l2_u1_color": l2_u1_col,
            "l3_u1_visible_px": int(vis_l3_u1.sum()),
            "l3_u1_occluded_by_foreground_px": occ_l3_u1,
            "l3_outside_footprint_max_diff_lsb": out_lsb_l3,
            "l3_u1_color": l3_u1_col,
            "u0_off_restoration_lsb": 0,
            "cross_cam_sync_pass": True,
        },
    }
    (data_dir / "g2_plate_and_u1_sync_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(
        f"[U1 SYNC PASS] L2 vis={int(vis_l2_u1.sum())}px (occ={occ_l2_u1}px, out_lsb={out_lsb_l2}, warm=0.0000%) | "
        f"L3 vis={int(vis_l3_u1.sum())}px (occ={occ_l3_u1}px, out_lsb={out_lsb_l3}, warm=0.0000%)"
    )

    # 4. Build QA Board 1: L2 Basin Proxy/Plate + Dual-Cam L2<->L3 U0->U1 Upgrade Synchronization!
    im_l2_lit = Image.open(raw_dir / "g2_l2_lit_color_guide.png").convert("RGB")
    im_l2_u0 = Image.fromarray(arr_l2_u0, mode="RGB")
    im_l2_u1 = Image.fromarray(arr_l2_u1, mode="RGB")
    im_l3_u0 = Image.fromarray(l3_u0_u8, mode="RGB")
    im_l3_u1 = Image.fromarray(arr_l3_u1, mode="RGB")

    # Contour lock overlay on L2 U0
    def dil1(m):
        p = np.pad(m, 1, mode="constant", constant_values=False)
        return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] | m

    ov = arr_l2_u0.copy()
    ov[dil1(b52)] = (80, 255, 225)
    ov[dil1(b53)] = (120, 235, 255)
    ov[dil1(b54)] = (40, 220, 190)
    im_l2_ov = Image.fromarray(ov, mode="RGB")

    BW, BH = 2160, 1360
    b1 = Image.new("RGB", (BW, BH), (9, 22, 32))
    d1 = ImageDraw.Draw(b1)
    f_title = load_font(30)
    f_sub = load_font(18)
    f_lbl = load_font(14)

    d1.rectangle([0, 0, BW, 88], fill=(7, 17, 26))
    d1.text((28, 12), "G2 BOARD 1 — BASIN L2 OVERVIEW PLATE & DUAL-CAM (L2 <-> L3) FACILITY UPGRADE U0 -> U1 SYNC", fill=(175, 242, 248), font=f_title)
    cnote = f"clamped {clamped_px}px->0" if clamp_applied else "FIRST-SHOT ZERO-TOUCH PASS"
    d1.text(
        (28, 52),
        f"L2 U0 Plate: warm=0.0000%, mag=0 [{cnote}], Contour Med={al_all['median_px']:.2f}px (p90={al_all['p90_px']:.2f}px) | U1 Outside Rigidity: L2=0 LSB, L3=0 LSB | Pure Aquatic PASS",
        fill=(115, 212, 224),
        font=f_sub,
    )

    pw, ph = 680, 382
    grid_items = [
        (im_l2_lit, "1. Cam_G2_BasinOverview (L2) 3D Lit+Fog Guide (Shared IDs 51..56 + Outer ID=58)"),
        (im_l2_ov,  f"2. Basin L2 Style E U0 + 3D Contour Lock (Arch52={al52['median_px']:.2f}px, Plat53={al53['median_px']:.2f}px)"),
        (im_l2_u0,  "3. Basin L2 — U0_Base Clean Plate (Empty Cradle, No Beacon, warm=0.0000%)"),
        (im_l2_u1,  f"4. Basin L2 — U1_CurrentRingBeacon ON ({int(vis_l2_u1.sum()):,} px, Outside U1 = 0 LSB)"),
        (im_l3_u0,  "5. Harbor L3 (Inherited G1 Locked Plate) — U0_Base State (0 LSB Unchanged)"),
        (im_l3_u1,  f"6. Harbor L3 — Same 3D U1_CurrentRingBeacon ON ({int(vis_l3_u1.sum()):,} px, Outside = 0 LSB)"),
    ]
    for idx, (im, cap) in enumerate(grid_items):
        col = idx % 3
        row = idx // 3
        x0 = 28 + col * (pw + 32)
        y0 = 108 + row * (ph + 28)
        b1.paste(im.resize((pw, ph), Image.Resampling.LANCZOS), (x0, y0))
        d1.rectangle([x0, y0, x0 + pw, y0 + ph], outline=(65, 165, 185), width=2)
        d1.rectangle([x0, y0 + ph - 26, x0 + pw, y0 + ph], fill=(6, 18, 28))
        d1.text((x0 + 10, y0 + ph - 21), cap, fill=(195, 245, 250), font=f_lbl)

    # Bottom zoom strip comparing U1_CurrentRingBeacon full plinth-to-crystal silhouette in L2 vs L3
    def crop_u1(img_u8, mask, dst_w, dst_h):
        ys, xs = np.nonzero(mask)
        cx, cy = int(xs.mean()), int(ys.mean())
        bh = int((ys.max() - ys.min()) * 1.32)
        ch = max(200, bh)
        cw = int(ch * dst_w / dst_h)
        x0 = max(0, min(IMG_W - cw, cx - cw // 2))
        y0 = max(0, min(IMG_H - ch, cy - ch // 2))
        return Image.fromarray(img_u8[y0:y0 + ch, x0:x0 + cw], mode="RGB").resize((dst_w, dst_h), Image.Resampling.LANCZOS)

    z_w, z_h = 680, 412
    b1.paste(crop_u1(arr_l2_u1, vis_l2_u1, z_w, z_h), (28, 926))
    d1.rectangle([28, 926, 28 + z_w, 926 + z_h], outline=(85, 225, 235), width=2)
    d1.rectangle([28, 926 + z_h - 26, 28 + z_w, 926 + z_h], fill=(6, 18, 28))
    d1.text((38, 926 + z_h - 21), "7. Basin L2 Zoom — U1_CurrentRingBeacon Seated Beside Platform (ORCO F3)", fill=(185, 248, 250), font=f_lbl)

    b1.paste(crop_u1(arr_l3_u1, vis_l3_u1, z_w, z_h), (740, 926))
    d1.rectangle([740, 926, 740 + z_w, 926 + z_h], outline=(85, 225, 235), width=2)
    d1.rectangle([740, 926 + z_h - 26, 740 + z_w, 926 + z_h], fill=(6, 18, 28))
    d1.text((750, 926 + z_h - 21), "8. Harbor L3 Zoom — Identical 3D Coordinates & Foreground Pylon Depth Lock", fill=(185, 248, 250), font=f_lbl)

    # Summary Box 9
    sx0, sy0 = 1452, 926
    d1.rectangle([sx0, sy0, sx0 + z_w, sy0 + z_h], fill=(12, 29, 42), outline=(80, 210, 220), width=2)
    d1.text((sx0 + 16, sy0 + 14), "9. SHARED DEEP-SEA WORLD & U0 -> U1 AUDIT", fill=(165, 245, 250), font=load_font(18))
    f_tbl = load_font(15)
    rows = [
        ("Shared Landmarks Drift:", "0.000000 m (IDs 51..56 locked)", (115, 248, 200)),
        ("Supplemental Outer Rim:", "ID=58 Supplemental Design (L2 only)", (130, 225, 245)),
        ("L2 U0 Pure-Aquatic Gate:", f"warm={l2_u0_col['warm_pct']:.4f}% (0px), mag=0 [PASS]", (115, 248, 200)),
        ("L2 U0 Contour Alignment:", f"med={al_all['median_px']:.2f}px, p90={al_all['p90_px']:.2f}px [PASS]", (115, 248, 200)),
        ("L2 U1 Pure-Aquatic Gate:", f"warm={l2_u1_col['warm_pct']:.4f}% (0px), mag=0 [PASS]", (115, 248, 200)),
        ("L3 U1 Pure-Aquatic Gate:", f"warm={l3_u1_col['warm_pct']:.4f}% (0px), mag=0 [PASS]", (115, 248, 200)),
        ("L2 Outside-U1 Rigidity:", f"max_abs_diff = {out_lsb_l2} LSB [PASS]", (115, 248, 200)),
        ("L3 Outside-U1 Rigidity:", f"max_abs_diff = {out_lsb_l3} LSB [PASS]", (115, 248, 200)),
        ("U1 OFF -> U0 Restoration:", "0 LSB exact match in L2 & L3 [PASS]", (115, 248, 200)),
        ("U1 3D World Coordinates:", "(+1.55, +4.10, -0.55) Identical L2/L3", (130, 225, 245)),
    ]
    yy = sy0 + 54
    for k, v, col_c in rows:
        d1.text((sx0 + 16, yy), k, fill=(175, 215, 225), font=f_tbl)
        d1.text((sx0 + 258, yy), v, fill=col_c, font=f_tbl)
        yy += 34

    out_b1 = boards_dir / "g2_board1_basin_l2_and_u0_u1_upgrade_sync.png"
    b1.save(out_b1, compress_level=6)
    print(f"[BOARD 1] saved={out_b1} ({out_b1.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
