#!/usr/bin/env python3
"""
Starfire (《星火》) Style E Cinema Depth — Phase 3 Stage 1 Builder
===================================================================
Packs all 6 Stage 1 (early foundation/construction) differential zone assets
for Bronze Land (`quarry`, `farm`, `center`, `industry`, `river`, `wonder_bronze`)
plus `mid_cutout_stage1_masks.webp` (1344x756 lossless RGBA, opaque A=255)
and `stages_manifest.json`.

Strictly isolated:
  Reads READ-ONLY from:
    - raw_scenes/bronze_land/
    - assets/scenes_e/bronze_land/
    - assets/scenes_e/bronze_land_cinema_exp/mid_cutout_masks.webp
    - raw_scenes/bronze_land_stages/
  Writes ONLY to:
    - assets/scenes_e/bronze_land_cinema_exp/stages/
    - optional --qa-dir (scratch QA contact sheets)

Usage:
  python3 tools/build_cinema_stages.py
  python3 tools/build_cinema_stages.py --qa-dir /path/to/scratch/stages_qa
"""

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

# Reuse exact Style E packing algorithms from build_painterly_scene.py
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from build_painterly_scene import (
    align_outer_ring_color,
    build_river_flowmap,
    compute_painterly_normal,
    compute_soft_diff_alpha,
    encode_rg16,
    estimate_base_depth,
    estimate_zone_depth,
    extract_water_mask,
    extract_wind_mask,
    extract_zone_emissive,
    find_image,
    load_rgb,
    micro_register_edit,
    rasterize_polygon,
    save_webp,
    smoothstep,
    soften_static_water_foam,
)


def decode_rg16(path: Path) -> np.ndarray:
    """Decode lossless RG16 PNG depth texture back to float32 [0, 1]."""
    arr = np.asarray(Image.open(path))
    r = arr[..., 0].astype(np.float32)
    g = arr[..., 1].astype(np.float32)
    return (r * 256.0 + g) / 65535.0


def extract_stage1_cutout_silhouette(
    zone_id: str,
    aligned_rgb: np.ndarray,
    base_wild_rgb: np.ndarray,
    zone_alpha: np.ndarray,
    rect: dict,
    mid_wild_alpha: np.ndarray,
    lo: float,
    hi: float,
    close_k: int = 3,
) -> np.ndarray:
    """
    Extract crisp 1344x756 architectural skyline silhouette matching
    build_cinema_exp_layers.py's `extract_tight_zone_silhouette` method:
      - Inside wild terrain (`mid_wild_alpha > 0.5`), preserves full zone alpha
      - Above wild terrain ridge (skyline protrusion against distant mountains/sky),
        extracts tight 1.2px AA geometry with ZERO pale-sky halo & ZERO daytime smoke!
      - For `wonder_bronze` S1, diffs strictly against `base_wild` so the erased
        old golden dome sky patch stays 0.0 while the unfinished sandstone tiers,
        wooden scaffolding, crane boom, ropes & hanging block stay crisp 1.0!
    """
    H, W = base_wild_rgb.shape[:2]
    x, y, w, h = rect["x"], rect["y"], rect["w"], rect["h"]

    edit_crop = aligned_rgb[y : y + h, x : x + w].astype(np.float32)
    wild_crop = base_wild_rgb[y : y + h, x : x + w].astype(np.float32)
    z_a_crop = zone_alpha[y : y + h, x : x + w].astype(np.float32)
    wild_m_crop = mid_wild_alpha[y : y + h, x : x + w].astype(np.float32)

    d_wild = np.linalg.norm(edit_crop - wild_crop, axis=-1)
    warm_e = edit_crop[..., 0] - edit_crop[..., 2]
    lum_e = edit_crop[..., 0] * 0.299 + edit_crop[..., 1] * 0.587 + edit_crop[..., 2] * 0.114

    # Sky & pale grey daytime smoke wisps have high luminance and low warmth
    not_sky = np.maximum(
        smoothstep(16.0, 38.0, warm_e),
        smoothstep(172.0, 118.0, lum_e),
    )

    gy = (np.arange(y, y + h, dtype=np.float32) / float(H))[:, None]
    gx = (np.arange(x, x + w, dtype=np.float32) / float(W))[None, :]

    if zone_id == "wonder_bronze":
        # Lab + luminance-drop foreground segmentation against base_wild sky/mountains:
        # Cleanly punches out ALL pale daytime sky & hazy distant-mountain openings inside
        # the crane truss and left/right X-braced wooden scaffolding while keeping every thin
        # crane rope, pulley, hoisted sandstone block, timber beam & masonry tier 100% crisp!
        edit_u8 = np.clip(np.rint(edit_crop), 0, 255).astype(np.uint8)
        e_lab = cv2.cvtColor(edit_u8, cv2.COLOR_RGB2LAB).astype(np.float32)
        e_hsv = cv2.cvtColor(edit_u8, cv2.COLOR_RGB2HSV).astype(np.float32)

        lum_w = wild_crop[..., 0] * 0.299 + wild_crop[..., 1] * 0.587 + wild_crop[..., 2] * 0.114
        dl_dark = lum_w - lum_e  # positive when foreground is darker than wild sky/mountains
        b_star_e = e_lab[..., 2] - 128.0
        sat_e = e_hsv[..., 1]

        # 1) Dark timber / crane / scaffolding / shaded masonry strokes
        fg_dark = smoothstep(16.0, 32.0, dl_dark)
        # 2) Warm golden sandstone / sunlit timber / bright fire cores
        fg_warm = (
            smoothstep(15.5, 21.5, b_star_e)
            * smoothstep(46.0, 72.0, sat_e)
            * smoothstep(36.0, 54.0, warm_e)
            * smoothstep(14.0, 28.0, d_wild)
        )
        # 3) Local dark linear stroke boost for 1px vertical/diagonal crane ropes against bright sky
        local_sky_max = cv2.dilate(lum_e, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        local_drop = local_sky_max - lum_e
        fg_rope = (
            smoothstep(14.0, 26.0, local_drop)
            * smoothstep(12.0, 22.0, dl_dark)
            * smoothstep(190.0, 174.0, lum_e)
        )

        raw_above = np.maximum(np.maximum(fg_dark, fg_warm), fg_rope) * smoothstep(0.08, 0.32, z_a_crop)

        # Suppress static painted smoke trails above flanking construction braziers
        # while keeping glowing fire cores & timber/stone brazier towers crisp
        smoke_flank = ((gx < 0.422) | (gx > 0.576)) & (gy < 0.184)
        bright_fire = (warm_e > 74.0) & (lum_e > 168.0) & (gy > 0.171)
        pale_smoke = (lum_e > 118.0) & (~bright_fire)
        raw_above = np.where(smoke_flank & pale_smoke, 0.0, raw_above)

        # Inside wild plateau ridge, preserve full solid zone alpha (zero lower-wall pinholes!)
        raw_m = np.where(wild_m_crop > 0.5, z_a_crop, raw_above)
        bin_m = (raw_m > 0.48).astype(np.uint8)

        # Fill ONLY tiny non-sky internal voids inside solid masonry (NEVER close open crane/scaffolding lattice!)
        inv = 1 - bin_m
        num_c, lbl_c = cv2.connectedComponents(inv)
        border_lbls = set(np.unique(np.concatenate([lbl_c[0, :], lbl_c[-1, :], lbl_c[:, 0], lbl_c[:, -1]])))
        filled = bin_m.copy()
        for l_id in range(1, num_c):
            if l_id not in border_lbls:
                hole_mask = lbl_c == l_id
                if int(hole_mask.sum()) < 180:
                    med_lum = float(np.median(lum_e[hole_mask]))
                    med_b = float(np.median(b_star_e[hole_mask]))
                    med_dl = float(np.median(dl_dark[hole_mask]))
                    is_open_sky = (med_lum > 134.0 and med_b < 16.5 and med_dl < 20.0)
                    if not is_open_sky:
                        filled[hole_mask] = 1

        # Keep thin crane rope segments while pruning stray isolated sky specks
        num_f, lbl_f, stats_f, _ = cv2.connectedComponentsWithStats(filled)
        big_mask = np.zeros_like(filled)
        for l_id in range(1, num_f):
            if stats_f[l_id, cv2.CC_STAT_AREA] >= 18:
                big_mask[lbl_f == l_id] = 1
        near_big = cv2.dilate(big_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
        clean_bin = big_mask.copy()
        for l_id in range(1, num_f):
            area = stats_f[l_id, cv2.CC_STAT_AREA]
            if 2 <= area < 18:
                cm = lbl_f == l_id
                if (cm & near_big).any() and float(np.median(dl_dark[cm])) > 18.0:
                    clean_bin[cm] = 1

        # Shave 1px outer pale-sky rim strictly above wild ridge (keeps dark ropes & sandstone crisp!)
        er1 = cv2.erode(clean_bin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        outer_ring = (clean_bin > 0) & (er1 == 0) & (wild_m_crop < 0.5)
        pale_rim = outer_ring & (lum_e > 162.0) & (b_star_e < 17.5) & (dl_dark < 22.0)
        clean_bin[pale_rim] = 0

        # Tight anti-aliased edge that never bleeds alpha onto bright static sky pixels
        soft = cv2.GaussianBlur(clean_bin.astype(np.float32), (3, 3), 0.45)
        not_bright_sky = np.clip(smoothstep(192.0, 162.0, lum_e) + smoothstep(14.0, 20.0, b_star_e), 0.0, 1.0)
        soft = np.clip(
            np.where(clean_bin > 0, np.maximum(soft, 0.92), soft * 0.55 * not_bright_sky * smoothstep(0.15, 0.45, raw_m)),
            0.0,
            1.0,
        )
        soft = np.where(wild_m_crop > 0.85, z_a_crop, soft)

        full = np.zeros((H, W), dtype=np.float32)
        full[y : y + h, x : x + w] = soft
        return full

    tight = smoothstep(lo, hi, d_wild) * not_sky * smoothstep(0.14, 0.45, z_a_crop)
    if zone_id == "center":
        # Suppress pale grey cooking smoke wisps above palisade/roofline
        haze_bit = (warm_e < 30.0) & (lum_e > 134.0) & (gy < 0.232)
        tight = np.where(haze_bit, 0.0, tight)
    raw_m = np.where(wild_m_crop > 0.5, z_a_crop, tight)

    bin_m = (raw_m > 0.44).astype(np.uint8)
    if close_k > 0:
        kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_k, close_k))
        bin_m = cv2.morphologyEx(bin_m, cv2.MORPH_CLOSE, kern)

    # Fill tiny internal voids inside solid masonry
    inv = 1 - bin_m
    num_c, lbl_c = cv2.connectedComponents(inv)
    border_lbls = set(np.unique(np.concatenate([lbl_c[0, :], lbl_c[-1, :], lbl_c[:, 0], lbl_c[:, -1]])))
    filled = bin_m.copy()
    max_fill_area = 360
    for l_id in range(1, num_c):
        if l_id not in border_lbls:
            hole_mask = lbl_c == l_id
            if int(hole_mask.sum()) < max_fill_area:
                filled[hole_mask] = 1

    # Remove tiny stray isolated sky specks
    num_f, lbl_f, stats_f, _ = cv2.connectedComponentsWithStats(filled)
    clean_bin = np.zeros_like(filled)
    min_area = 24 if zone_id == "quarry" else 45
    for l_id in range(1, num_f):
        if stats_f[l_id, cv2.CC_STAT_AREA] >= min_area:
            clean_bin[lbl_f == l_id] = 1

    # Shave 1px outer pale-sky rim strictly above the plateau ridge
    if zone_id == "center":
        er1 = cv2.erode(clean_bin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        outer_ring = (clean_bin > 0) & (er1 == 0) & (wild_m_crop < 0.5)
        pale_rim = outer_ring & (lum_e > 165.0) & (warm_e < 36.0)
        clean_bin[pale_rim] = 0

    # Smooth 1.0px anti-aliased edge
    soft = cv2.GaussianBlur(clean_bin.astype(np.float32), (3, 3), 0.65)
    soft = np.clip(np.where(clean_bin > 0, np.maximum(soft, 0.88), soft * 0.68), 0.0, 1.0)

    full = np.zeros((H, W), dtype=np.float32)
    full[y : y + h, x : x + w] = soft
    return full


def draw_light_markers(img_rgb: np.ndarray, zones_meta: list, scale: float = 1.0, crop_xy=(0, 0)):
    """Overlay crisp color-coded light/smoke markers onto a QA image."""
    pil = Image.fromarray(img_rgb)
    draw = ImageDraw.Draw(pil)
    W, H = 1344, 756
    ox, oy = crop_xy
    for z in zones_meta:
        zid = z["id"]
        for pl in z.get("pointLights", []):
            px = (pl["u"] * W - ox) * scale
            py = (pl["v"] * H - oy) * scale
            r = max(5, int(7 * scale))
            draw.ellipse([px - r, py - r, px + r, py + r], outline=(255, 220, 40), width=2)
            draw.line([px - r - 3, py, px + r + 3, py], fill=(255, 160, 30), width=1)
            draw.line([px, py - r - 3, px, py + r + 3], fill=(255, 160, 30), width=1)
            lbl = f"{zid}:{pl['kind']}({pl['intensity']:.2f}) [{pl['u']:.3f},{pl['v']:.3f}]"
            draw.text((px + r + 3, py - 6), lbl, fill=(255, 240, 150))
        for ch in z.get("fx", {}).get("chimneys", []):
            px = (ch["u"] * W - ox) * scale
            py = (ch["v"] * H - oy) * scale
            r = max(4, int(6 * scale))
            draw.rectangle([px - r, py - r, px + r, py + r], outline=(100, 235, 255), width=2)
            draw.text((px + r + 3, py - 6), f"{zid}:smoke(s={ch['scale']}) [{ch['u']:.3f},{ch['v']:.3f}]", fill=(140, 245, 255))
    return np.asarray(pil)


def build_stages(repo_dir: Path, qa_dir: Path | None = None):
    raw_base_dir = repo_dir / "raw_scenes" / "bronze_land"
    raw_s1_dir = repo_dir / "raw_scenes" / "bronze_land_stages"
    scenes_l2_dir = repo_dir / "assets" / "scenes_e" / "bronze_land"
    exp_dir = repo_dir / "assets" / "scenes_e" / "bronze_land_cinema_exp"
    out_dir = exp_dir / "stages"
    out_dir.mkdir(parents=True, exist_ok=True)
    if qa_dir is not None:
        qa_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load reference configs & read-only Stage 0 / Stage 2 base data
    with open(raw_base_dir / "zone_config.json", "r", encoding="utf-8") as f:
        base_cfg = json.load(f)
    with open(scenes_l2_dir / "scene_manifest.json", "r", encoding="utf-8") as f:
        l2_manifest = json.load(f)
    with open(raw_s1_dir / "stage1_config.json", "r", encoding="utf-8") as f:
        s1_cfg = json.load(f)

    base_wild_rgb = load_rgb(raw_base_dir / "base_wild.png")
    edit_center_rgb = load_rgb(raw_base_dir / "edit_center.png", target_size=(base_wild_rgb.shape[1], base_wild_rgb.shape[0]))
    H, W = base_wild_rgb.shape[:2]
    assert (W, H) == (1344, 756), f"Expected 1344x756 base_wild, got {(W, H)}"

    horizon_y = float(s1_cfg.get("horizonY", base_cfg.get("horizonY", 0.135)))
    water_cfg = base_cfg.get("water", {})
    flow_pts = water_cfg.get("flowPath")
    if not flow_pts:
        for zc in base_cfg.get("zones", []):
            sr = zc.get("fx", {}).get("shipRoute")
            if sr and len(sr) >= 2:
                flow_pts = list(reversed(sr))
                break
    flowmap_xy = build_river_flowmap(W, H, flow_pts) if flow_pts else None

    # Reuse exact existing base_wild depth & mid_wild_alpha so Stage 1 aligns bit-for-bit
    base_depth = decode_rg16(scenes_l2_dir / "base_wild_depth.png")
    base_water = np.asarray(Image.open(scenes_l2_dir / "water_mask.webp").convert("RGB"))
    base_wild_clean = np.asarray(Image.open(scenes_l2_dir / "base_wild.webp").convert("RGB"))

    # Reconstruct exact edit_center Stage 2 depth for wonder_bronze S1 differential depth
    center_s2_depth = base_depth.copy()
    center_l2_entry = next(z for z in l2_manifest["zones"] if z["id"] == "center")
    cr = center_l2_entry["rect"]
    c_depth_rgba = np.asarray(Image.open(scenes_l2_dir / center_l2_entry["assets"]["depth"]).convert("RGBA"))
    c_d = (c_depth_rgba[..., 0].astype(np.float32) * 256.0 + c_depth_rgba[..., 1].astype(np.float32)) / 65535.0
    c_a = c_depth_rgba[..., 3].astype(np.float32) / 255.0
    cx0, cy0, cw, ch = cr["x"], cr["y"], cr["w"], cr["h"]
    center_s2_depth[cy0 : cy0 + ch, cx0 : cx0 + cw] = np.where(
        c_a > 0.35, c_d, center_s2_depth[cy0 : cy0 + ch, cx0 : cx0 + cw]
    )

    # Read exact wild midground ridge cutout from mid_cutout_masks.webp (R channel)
    mid_cutout_s2 = np.asarray(Image.open(exp_dir / "mid_cutout_masks.webp").convert("RGB"))
    mid_wild_alpha = mid_cutout_s2[..., 0].astype(np.float32) / 255.0

    print(f"[Stage-1 Builder] Base loaded ({W}x{H}), horizonY={horizon_y}")

    # 2. Pack all 6 Stage 1 zones
    zones_sorted = sorted(s1_cfg["zones"], key=lambda z: z.get("zOrder", 1))
    manifest_zones = []

    # Keep full-frame intermediates for QA & cutout mask assembly
    zone_data = {}
    all5_albedo = base_wild_clean.astype(np.float32).copy()
    all5_emissive = np.zeros((H, W, 3), dtype=np.float32)

    for zcfg in zones_sorted:
        zid = zcfg["id"]
        edit_stem = zcfg.get("editImage", f"edit_{zid}_s1")
        edit_path = find_image(raw_s1_dir, edit_stem)
        edit_rgb = load_rgb(edit_path, target_size=(W, H))

        diff_base_stem = zcfg.get("diffBaseImage")
        if diff_base_stem == "edit_center":
            diff_base_rgb = edit_center_rgb
            diff_base_depth = center_s2_depth
        else:
            diff_base_rgb = base_wild_rgb
            diff_base_depth = base_depth

        roi_mask = rasterize_polygon(zcfg["roiPolygon"], W, H)
        exclude_soft = None
        if zcfg.get("excludePolygons"):
            ex_mask = np.zeros((H, W), dtype=np.uint8)
            for ep in zcfg["excludePolygons"]:
                ex_mask |= rasterize_polygon(ep, W, H)
            exclude_soft = cv2.GaussianBlur(ex_mask.astype(np.float32), (11, 11), 2.8)
            roi_mask = (roi_mask & (1 - ex_mask)).astype(np.uint8)

        # Exact Stage 1 alignment & zero-seam matte algorithms from build_painterly_scene.py
        reg_rgb, measured_shift, applied_shift = micro_register_edit(diff_base_rgb, edit_rgb, roi_mask)
        diff_lo = float(zcfg.get("diffThresholdLo", 6.0))
        diff_hi = float(zcfg.get("diffThresholdHi", 16.5))
        feather_px = int(zcfg.get("featherPx", 10))
        aligned_rgb, wb_stats = align_outer_ring_color(diff_base_rgb, reg_rgb, roi_mask, diff_hi)

        alpha = compute_soft_diff_alpha(
            diff_base_rgb,
            aligned_rgb,
            roi_mask,
            diff_lo,
            diff_hi,
            feather_px,
            fill_holes=bool(zcfg.get("fillInternalHoles", False)),
        )
        if zid == "wonder_bronze":
            # Ensure 100% solid replacement over the entire erased edit_center golden dome (+4px rim)
            # so zero 1px faint dome arc ever bleeds through the open sky!
            d_ec_vs_w1 = np.linalg.norm(
                cv2.cvtColor(diff_base_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
                - cv2.cvtColor(aligned_rgb, cv2.COLOR_RGB2LAB).astype(np.float32),
                axis=2,
            )
            erased_core = ((d_ec_vs_w1 > 5.0) & (roi_mask > 0)).astype(np.uint8)
            erased_solid = cv2.dilate(erased_core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
            erased_soft = cv2.GaussianBlur(
                cv2.dilate(erased_solid, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))).astype(np.float32),
                (11, 11),
                2.5,
            )
            alpha = np.maximum(alpha, np.maximum(erased_solid.astype(np.float32), erased_soft))
            roi_soft_w = cv2.GaussianBlur(roi_mask.astype(np.float32), (17, 17), 3.8)
            alpha = np.clip(alpha * roi_soft_w, 0.0, 1.0)
        if exclude_soft is not None:
            alpha = np.clip(alpha * (1.0 - exclude_soft), 0.0, 1.0)
            alpha[alpha < 0.008] = 0.0

        ys, xs = np.where(alpha > 0.008)
        if len(xs) == 0:
            raise RuntimeError(f"Stage 1 zone '{zid}' produced empty diff matte!")
        pad = 4
        x0 = max(0, int(xs.min()) - pad)
        y0 = max(0, int(ys.min()) - pad)
        x1 = min(W, int(xs.max()) + pad + 1)
        y1 = min(H, int(ys.max()) + pad + 1)
        cw, ch = x1 - x0, y1 - y0
        rect = {"x": x0, "y": y0, "w": cw, "h": ch}

        # Optional replacement water mask for `river` S1 (dry wooden pier & log raft, open flowing river!)
        zone_water_full = None
        water_asset_name = None
        aligned_export_rgb = aligned_rgb
        if zcfg.get("replacesWater", False):
            w_cfg_zone = dict(water_cfg)
            if "waterMaxHoleArea" in zcfg:
                w_cfg_zone["maxHoleArea"] = int(zcfg["waterMaxHoleArea"])
            zone_water_full = extract_water_mask(aligned_rgb, w_cfg_zone, flowmap_xy)
            aligned_export_rgb = soften_static_water_foam(aligned_rgb, zone_water_full)
            a8_crop = np.clip(np.round(alpha[y0:y1, x0:x1] * 255.0), 0, 255).astype(np.uint8)
            zw_rgba = np.concatenate([zone_water_full[y0:y1, x0:x1], a8_crop[..., None]], axis=-1)
            water_asset_name = f"zone_{zid}_s1_water.webp"
            save_webp(zw_rgba, out_dir / water_asset_name, quality=92)

        # Wind mask
        wind_mode = zcfg.get("windMode", "masonry")
        z_wind_full = extract_wind_mask(
            aligned_rgb,
            zone_water_full if zone_water_full is not None else base_water,
            horizon_y,
            mode=wind_mode,
            wind_cfg=zcfg.get("wind", {}),
        )
        a8_crop = np.clip(np.round(alpha[y0:y1, x0:x1] * 255.0), 0, 255).astype(np.uint8)
        z_wind_crop = np.concatenate([z_wind_full[y0:y1, x0:x1], a8_crop[..., None]], axis=-1)
        wind_asset_name = f"zone_{zid}_s1_wind.webp"
        save_webp(z_wind_crop, out_dir / wind_asset_name, quality=92)

        # Skyline silhouette extraction (needed for cutout masks & wonder S1 erased-dome depth cleanup)
        sil_full = None
        if zid in ("quarry", "center", "wonder_bronze"):
            sil_lo = 12.0 if zid == "quarry" else (13.0 if zid == "center" else 9.0)
            sil_hi = 28.0 if zid == "quarry" else (28.0 if zid == "center" else 23.0)
            sil_k = 3 if zid != "center" else 5
            sil_full = extract_stage1_cutout_silhouette(
                zid, aligned_rgb, base_wild_rgb, alpha, rect, mid_wild_alpha, lo=sil_lo, hi=sil_hi, close_k=sil_k
            )

        # Depth estimation
        z_depth_full = estimate_zone_depth(
            diff_base_depth, aligned_rgb, alpha, zone_water_full, zcfg, horizon_y
        )
        if zid == "wonder_bronze" and sil_full is not None:
            # In the sky gap where edit_center's old golden dome was removed, restore true sky/mountain depth
            erased_dome_sky = np.clip((1.0 - sil_full) * (1.0 - mid_wild_alpha), 0.0, 1.0)
            z_depth_full = z_depth_full * (1.0 - erased_dome_sky) + base_depth * erased_dome_sky

            # Decontaminate pale daytime sky RGB bleed on 1px crane ropes / scaffolding edges
            # so WebGL bilinear sampling across B-channel cutout edges has zero bright halo on sunset/night skies
            wb_crop = aligned_export_rgb[y0:y1, x0:x1].astype(np.float32).copy()
            sil_c = sil_full[y0:y1, x0:x1]
            wm_c = mid_wild_alpha[y0:y1, x0:x1]
            wb_u8 = np.clip(np.rint(wb_crop), 0, 255).astype(np.uint8)
            wb_lab = cv2.cvtColor(wb_u8, cv2.COLOR_RGB2LAB).astype(np.float32)
            lum_c = wb_crop[..., 0] * 0.299 + wb_crop[..., 1] * 0.587 + wb_crop[..., 2] * 0.114
            b_c = wb_lab[..., 2] - 128.0
            fg_bin = (sil_c > 0.50).astype(np.uint8)
            solid_fg = (fg_bin > 0) & ((lum_c < 155.0) | (b_c > 18.0))
            if solid_fg.any():
                _, nn_idx = distance_transform_edt(~solid_fg, return_indices=True)
                nearest_fg = wb_crop[nn_idx[0], nn_idx[1]]
                rim_in = (fg_bin > 0) & (wm_c < 0.5) & (lum_c > 145.0) & (b_c < 17.0)
                dil1 = cv2.dilate(fg_bin, cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3)))
                rim_out = (dil1 > 0) & (fg_bin == 0) & (wm_c < 0.5)
                wb_crop[rim_in] = wb_crop[rim_in] * 0.55 + nearest_fg[rim_in] * 0.45
                wb_crop[rim_out] = wb_crop[rim_out] * 0.68 + nearest_fg[rim_out] * 0.32
                aligned_export_rgb = aligned_export_rgb.copy()
                aligned_export_rgb[y0:y1, x0:x1] = np.clip(np.rint(wb_crop), 0, 255).astype(np.uint8)

        # Normal & emissive
        z_normal_full = compute_painterly_normal(aligned_export_rgb, z_depth_full, alpha)
        z_emissive_full = extract_zone_emissive(diff_base_rgb, aligned_rgb, alpha, zcfg)

        # Tight-crop & save all channels
        z_albedo_crop = np.concatenate([aligned_export_rgb[y0:y1, x0:x1], a8_crop[..., None]], axis=-1)
        z_depth_crop = encode_rg16(z_depth_full[y0:y1, x0:x1], alpha[y0:y1, x0:x1])
        z_normal_crop = z_normal_full[y0:y1, x0:x1]
        z_emissive_crop = z_emissive_full[y0:y1, x0:x1]

        save_webp(z_albedo_crop, out_dir / f"zone_{zid}_s1.webp", quality=92)
        Image.fromarray(z_depth_crop, mode="RGBA").save(
            out_dir / f"zone_{zid}_s1_depth.png", format="PNG", compress_level=6
        )
        save_webp(z_normal_crop, out_dir / f"zone_{zid}_s1_normal.webp", quality=92)
        save_webp(z_emissive_crop, out_dir / f"zone_{zid}_s1_emissive.webp", quality=92)

        # Accumulate All-5-zones Stage 1 preview (excluding wonder_bronze which requires center S2)
        if zid != "wonder_bronze":
            a3 = alpha[..., None]
            all5_albedo = all5_albedo * (1.0 - a3) + aligned_export_rgb.astype(np.float32) * a3
            all5_emissive = all5_emissive * (1.0 - a3) + z_emissive_full[..., :3].astype(np.float32) * a3

        assets_dict = {
            "albedo": f"zone_{zid}_s1.webp",
            "depth": f"zone_{zid}_s1_depth.png",
            "normal": f"zone_{zid}_s1_normal.webp",
            "emissive": f"zone_{zid}_s1_emissive.webp",
            "wind": wind_asset_name,
        }
        if water_asset_name:
            assets_dict["water"] = water_asset_name

        emi_px = int((z_emissive_full[..., 0] > 40).sum())
        entry = {
            "id": zid,
            "stage": 1,
            "name": zcfg["name"],
            "stage2Name": zcfg.get("stage2Name", zcfg["name"]),
            "shortLabel": zcfg.get("shortLabel", zcfg["name"]),
            "hint": zcfg.get("hint", ""),
            "zOrder": int(zcfg.get("zOrder", 1)),
            "rect": rect,
            "hotspot": zcfg.get("hotspot", {"x": (x0 + cw * 0.5) / W, "y": (y0 + ch * 0.5) / H, "radius": 0.12}),
            "assets": assets_dict,
            "pointLights": zcfg.get("pointLights", []),
            "fx": zcfg.get("fx", {}),
            "metrics": {
                "coveragePct": round(float((alpha > 0.1).mean() * 100.0), 2),
                "measuredShiftPx": [round(measured_shift[0], 3), round(measured_shift[1], 3)],
                "appliedShiftPx": [round(applied_shift[0], 3), round(applied_shift[1], 3)],
                "colorAlignment": wb_stats,
                "emissivePixels": emi_px,
            },
        }
        for opt_key in ("requiresZone", "requiresStage", "isWonder", "wonderId", "revealDuration", "diffBaseImage", "replacesCenterCutoutRect"):
            if opt_key in zcfg:
                entry[opt_key] = zcfg[opt_key]
        manifest_zones.append(entry)

        zone_data[zid] = {
            "rect": rect,
            "alpha": alpha,
            "aligned": aligned_export_rgb,
            "diff_base": edit_center_rgb if zid == "wonder_bronze" else base_wild_clean,
            "emissive": z_emissive_full[..., :3],
            "water": zone_water_full,
            "sil": sil_full,
            "entry": entry,
        }

        print(
            f"  [S1:{zid:13s}] rect=({x0:4d},{y0:3d},{cw:3d}x{ch:3d}) cov={entry['metrics']['coveragePct']:5.2f}% "
            f"shift=({measured_shift[0]:+.3f},{measured_shift[1]:+.3f})px "
            f"ring_dE={wb_stats['ringMedianDeltaE']:4.2f} emiPx={emi_px}"
        )

    # 3. Build mid_cutout_stage1_masks.webp (1344x756 lossless RGBA, A=255 opaque!)
    #    R = quarry S1 silhouette, G = center S1 silhouette, B = wonder_bronze S1 silhouette, A = 255
    cutout_s1_rgba = np.stack(
        [
            np.clip(np.round(zone_data["quarry"]["sil"] * 255.0), 0, 255),
            np.clip(np.round(zone_data["center"]["sil"] * 255.0), 0, 255),
            np.clip(np.round(zone_data["wonder_bronze"]["sil"] * 255.0), 0, 255),
            np.full((H, W), 255, dtype=np.uint8),
        ],
        axis=-1,
    ).astype(np.uint8)
    cutout_path = out_dir / "mid_cutout_stage1_masks.webp"
    save_webp(cutout_s1_rgba, cutout_path, quality=100, lossless=True)
    print(f"  [MidCutoutS1] Saved {cutout_path.name} ({cutout_path.stat().st_size / 1024:.1f} KB, 1344x756 lossless RGBA A=255)")

    # 4. Save stages_manifest.json
    manifest = {
        "version": 1,
        "sceneId": s1_cfg.get("sceneId", "bronze_land"),
        "stage": 1,
        "resolution": [W, H],
        "horizonY": horizon_y,
        "cutoutMasks": {
            "file": "mid_cutout_stage1_masks.webp",
            "channels": {
                "r": "quarry",
                "g": "center",
                "b": "wonder_bronze",
            },
            "opaqueAlpha": True,
        },
        "zones": manifest_zones,
    }
    manifest_path = out_dir / "stages_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    total_kb = sum(p.stat().st_size for p in out_dir.glob("*") if p.is_file()) / 1024.0
    print(f"[Stage-1 Builder] DONE! {len(list(out_dir.glob('*')))} files in {out_dir} ({total_kb:.1f} KB total)")

    # 5. Generate comprehensive visual QA sheets
    if qa_dir is not None:
        # QA 1: 2x3 grid of all 6 Stage 1 zones composited individually with green rect overlays
        panels = []
        for zcfg in zones_sorted:
            zid = zcfg["id"]
            zd = zone_data[zid]
            a3 = zd["alpha"][..., None]
            comp = np.clip(zd["diff_base"].astype(np.float32) * (1.0 - a3) + zd["aligned"].astype(np.float32) * a3, 0, 255).astype(np.uint8)
            r = zd["rect"]
            cv2.rectangle(comp, (r["x"], r["y"]), (r["x"] + r["w"] - 1, r["y"] + r["h"] - 1), (0, 255, 80), 3)
            small = cv2.resize(comp, (672, 378), interpolation=cv2.INTER_AREA)
            e = zd["entry"]
            label = f"{zid} S1 | rect=({r['x']},{r['y']},{r['w']}x{r['h']}) dE={e['metrics']['colorAlignment']['ringMedianDeltaE']} shift=({e['metrics']['measuredShiftPx'][0]:+.2f},{e['metrics']['measuredShiftPx'][1]:+.2f})"
            cv2.rectangle(small, (0, 0), (672, 26), (12, 16, 22), -1)
            cv2.putText(small, label, (8, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (140, 255, 160), 1, cv2.LINE_AA)
            panels.append(small)
        grid_2x3 = np.vstack([np.hstack(panels[:3]), np.hstack(panels[3:])])
        Image.fromarray(grid_2x3).save(qa_dir / "qa_01_6zones_grid.png")

        # QA 2: Full combined All-5-zones Stage 1 daylight
        day_all5 = np.clip(all5_albedo, 0, 255).astype(np.uint8)
        Image.fromarray(day_all5).save(qa_dir / "qa_02_all5_stage1_day.png")

        # QA 3: Full combined All-5-zones Stage 1 night emissive + light/smoke markers
        night_all5 = np.clip(all5_albedo * 0.22 + all5_emissive * 1.30, 0, 255).astype(np.uint8)
        non_wonder = [z for z in manifest_zones if z["id"] != "wonder_bronze"]
        night_all5_marked = draw_light_markers(night_all5, non_wonder, scale=1.0)
        Image.fromarray(night_all5_marked).save(qa_dir / "qa_03_all5_stage1_night.png")

        # QA 4: center S2 + wonder_bronze S1 200% closeup (daylight + night with torch markers)
        wd = zone_data["wonder_bronze"]
        wa3 = wd["alpha"][..., None]
        w_day_full = np.clip(edit_center_rgb.astype(np.float32) * (1.0 - wa3) + wd["aligned"].astype(np.float32) * wa3, 0, 255).astype(np.uint8)
        # Include center S2 emissive underneath? Show wonder S1 emissive cleanly on dimmed edit_center
        w_night_full = np.clip(w_day_full.astype(np.float32) * 0.22 + wd["emissive"].astype(np.float32) * 1.35, 0, 255).astype(np.uint8)
        cx0, cy0, cx1, cy1 = int(0.36 * W), int(0.04 * H), int(0.64 * W), int(0.30 * H)
        cw2, ch2 = (cx1 - cx0) * 2, (cy1 - cy0) * 2
        w_day_200 = cv2.resize(w_day_full[cy0:cy1, cx0:cx1], (cw2, ch2), interpolation=cv2.INTER_CUBIC)
        w_night_200 = cv2.resize(w_night_full[cy0:cy1, cx0:cx1], (cw2, ch2), interpolation=cv2.INTER_CUBIC)
        w_night_200 = draw_light_markers(w_night_200, [wd["entry"]], scale=2.0, crop_xy=(cx0, cy0))
        # Also draw green rect on day closeup
        wr = wd["rect"]
        cv2.rectangle(
            w_day_200,
            ((wr["x"] - cx0) * 2, (wr["y"] - cy0) * 2),
            ((wr["x"] + wr["w"] - cx0) * 2, (wr["y"] + wr["h"] - cy0) * 2),
            (0, 255, 80),
            2,
        )
        Image.fromarray(np.hstack([w_day_200, w_night_200])).save(qa_dir / "qa_04_center_s2_wonder_s1_200pct.png")

        # QA 5: mid_cutout_stage1_masks.webp & river S1 water mask verification (2x2 sheet)
        # Top-left: raw RGB channels of mid_cutout_stage1_masks.webp
        p_tl = cv2.resize(cutout_s1_rgba[..., :3], (672, 378), interpolation=cv2.INTER_AREA)
        cv2.putText(p_tl, "mid_cutout_stage1_masks RGB (R=quarryS1 G=centerS1 B=wonderS1)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (255, 255, 255), 1, cv2.LINE_AA)

        # Top-right: center S1 cutout against deep night sky (200% hilltop zoom)
        night_bg = np.zeros((H, W, 3), dtype=np.float32)
        night_bg[..., 0], night_bg[..., 1], night_bg[..., 2] = 16, 26, 58
        c_cut_a = np.maximum(mid_wild_alpha, zone_data["center"]["sil"])[..., None]
        cd = zone_data["center"]
        c_full = base_wild_clean.astype(np.float32) * (1.0 - cd["alpha"][..., None]) + cd["aligned"].astype(np.float32) * cd["alpha"][..., None]
        c_over_night = np.clip(night_bg * (1.0 - c_cut_a) + c_full * c_cut_a, 0, 255).astype(np.uint8)
        p_tr = cv2.resize(c_over_night[75:280, 360:1032], (672, 378), interpolation=cv2.INTER_CUBIC)
        cv2.putText(p_tr, "center S1 cutout over night sky (G channel + wild ridge)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (140, 255, 160), 1, cv2.LINE_AA)

        # Bottom-left: wonder S1 cutout over night sky (replacing center S2 dome in summit rect!)
        w_s2_cut = mid_cutout_s2[..., 2].astype(np.float32) / 255.0
        # Simulate shader suppressing center S2 dome inside replacesCenterCutoutRect
        rc = wd["entry"]["replacesCenterCutoutRect"]
        yy_n = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
        xx_n = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
        in_rep = (xx_n >= rc[0]) & (xx_n <= rc[2]) & (yy_n >= rc[1]) & (yy_n <= rc[3])
        c2_suppressed = np.where(in_rep, 0.0, w_s2_cut)
        w_cut_a = np.maximum(mid_wild_alpha, np.maximum(c2_suppressed, zone_data["wonder_bronze"]["sil"]))[..., None]
        w_over_night = np.clip(night_bg * (1.0 - w_cut_a) + w_day_full.astype(np.float32) * w_cut_a, 0, 255).astype(np.uint8)
        p_bl = cv2.resize(w_over_night[30:225, 480:875], (672, 378), interpolation=cv2.INTER_CUBIC)
        cv2.putText(p_bl, "wonder S1 cutout over night sky (B channel, crane & 0 dome halo)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (140, 200, 255), 1, cv2.LINE_AA)

        # Bottom-right: river S1 water mask overlay (cyan = water, normal color = dry pier/raft/huts!)
        rd = zone_data["river"]
        r_comp = base_wild_clean.astype(np.float32) * (1.0 - rd["alpha"][..., None]) + rd["aligned"].astype(np.float32) * rd["alpha"][..., None]
        # Composite river S1 water mask onto base_water just like live GPU!
        comp_water = base_water[..., 0].astype(np.float32) * (1.0 - rd["alpha"]) + rd["water"][..., 0].astype(np.float32) * rd["alpha"]
        w_tint = np.zeros_like(r_comp)
        w_tint[..., 1] = 220.0
        w_tint[..., 2] = 255.0
        wm = (comp_water / 255.0)[..., None] * 0.45
        r_vis = np.clip(r_comp * (1.0 - wm) + w_tint * wm, 0, 255).astype(np.uint8)
        p_br = cv2.resize(r_vis[400:710, 420:1050], (672, 378), interpolation=cv2.INTER_CUBIC)
        cv2.putText(p_br, "river S1 water mask (cyan=flowing water, dry wooden pier & raft)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (120, 255, 255), 1, cv2.LINE_AA)

        qa5 = np.vstack([np.hstack([p_tl, p_tr]), np.hstack([p_bl, p_br])])
        Image.fromarray(qa5).save(qa_dir / "qa_05_mid_cutout_stage1_overlay.png")
        print(f"[Stage-1 QA] Saved all 5 QA contact sheets to {qa_dir}")


def main():
    parser = argparse.ArgumentParser(description="Build Style E Cinema Depth Stage 1 Zone Assets")
    parser.add_argument("--qa-dir", type=Path, default=None, help="Optional scratch directory for visual QA contact sheets")
    args = parser.parse_args()
    repo_dir = Path(__file__).resolve().parent.parent
    build_stages(repo_dir, args.qa_dir)


if __name__ == "__main__":
    main()
