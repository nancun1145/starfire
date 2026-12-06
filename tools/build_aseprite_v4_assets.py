"""Rebuild the shipped v4 pixel assets (21 sprites + 7 epoch/crisis maps) from assets/hd_masters/.

Usage (from the repo root):
    python3 tools/build_aseprite_v4_assets.py [--src assets/hd_masters] [--out /tmp/pixel_v4] [--only sprites|maps|all]

Writes to --out (default: ./pixel_v4_out) so the shipped assets are never overwritten by accident;
copy the results into assets/ by hand after review.  For single new assets use tools/pixelize.py.
"""
import os
import sys
import argparse
import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pixeloe_core import (  # noqa: E402  (formerly test_pixeloe_pipeline)
    pixeloe_outline_expansion,
    pixeloe_contrast_downscale,
    pixeloe_quantize_lab,
    cleanup_isolated_speckles,
)
from aseprite_grade import (  # noqa: E402  (formerly test_aseprite_grade)
    BAYER_4X4,
    aseprite_l_corner_thin,
    studio_aseprite_map,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'assets', 'hd_masters')
OUT_DIR = 'pixel_v4_out'

# ==============================================================================
# 1. CLEAN SPRITE PIXELIZER WITH INTERIOR WHITE-HOLE REMOVAL + SEL-OUT OUTLINE
# ==============================================================================
sprite_targets = {
    'tiktaalik': (68, 38),
    'geode': (44, 44),
    'phage': (36, 42),
    'jellyfish': (28, 38),
    'nautiloid': (26, 21),
    'trilobite': (22, 15),
    'anomalocaris': (34, 26),
    'clownfish': (20, 14),
    'tangfish': (20, 14),
    'homo_sapiens': (48, 48),
    'homo_borealis': (48, 48),
    'lupine': (48, 48),
    'felid': (48, 48),
    'gecko': (48, 48),
    'tortoisan': (48, 48),
    'corvid': (48, 48),
    'pterosaur': (50, 48),
    'antid': (48, 48),
    'mantis': (48, 48),
    'octigoran': (48, 48),
    'chlorosalamander': (48, 48),
}

def clean_and_pixelize_sprite(sname, src_path, target_wh, n_colors=22):
    im = Image.open(src_path).convert('RGBA')
    arr0 = np.array(im)

    # Clear any tiny trapped pure-white background pockets inside arm/spear/leg loops (except jellyfish bell top)
    rgb0 = arr0[:, :, :3]
    a0 = arr0[:, :, 3]
    near_white = (rgb0[:, :, 0] > 236) & (rgb0[:, :, 1] > 236) & (rgb0[:, :, 2] > 236) & (
        (np.max(rgb0, axis=-1).astype(int) - np.min(rgb0, axis=-1).astype(int)) < 14
    )
    if sname != 'jellyfish':
        # Find small enclosed near-white pockets (> 12 px and < 600 px) that were missed by exterior floodfill
        num_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats((near_white & (a0 > 128)).astype(np.uint8))
        for lid in range(1, num_lbl):
            area = stats[lid, cv2.CC_STAT_AREA]
            if 10 <= area <= 900:
                # Check if touching transparent pixels or dark outline pixels
                comp_m = (lbls == lid)
                dil_m = cv2.dilate(comp_m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                if np.any(a0[dil_m & (~comp_m)] == 0):
                    arr0[comp_m, 3] = 0

    im = Image.fromarray(arr0, 'RGBA')
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)

    tw, th = target_wh
    iw, ih = im.size
    scale = min((tw - 2) / max(1, iw), (th - 2) / max(1, ih))
    nw = max(6, int(round(iw * scale)))
    nh = max(6, int(round(ih * scale)))

    arr = np.array(im).astype(np.float32)
    alpha = arr[:, :, 3]
    fg = alpha > 105
    rgb_clean = arr[:, :, :3].copy()
    mask_cur = fg.copy()
    for _ in range(5):
        dil = cv2.dilate(rgb_clean, np.ones((3, 3), np.uint8))
        dil_m = cv2.dilate(mask_cur.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        new_px = dil_m & (~mask_cur)
        rgb_clean[new_px] = dil[new_px]
        mask_cur = dil_m

    bgr_full = cv2.cvtColor(rgb_clean.astype(np.uint8), cv2.COLOR_RGB2BGR)
    bgr_full = cv2.bilateralFilter(bgr_full, d=5, sigmaColor=30, sigmaSpace=30)

    patch = 4
    bgr_work = cv2.resize(bgr_full, (nw * patch, nh * patch), interpolation=cv2.INTER_CUBIC)
    bgr_oe, imp = pixeloe_outline_expansion(bgr_work, erode_iter=1, dilate_iter=1, k=8, avg_scale=9.5, dist_scale=4.0)
    bgr_sm = pixeloe_contrast_downscale(bgr_oe, nw, nh, patch_size=patch)
    imp_sm = cv2.resize(imp, (nw, nh), interpolation=cv2.INTER_AREA)

    # Subtle 4x4 Bayer dithering on smooth sprite shading before LAB quantization
    lab = cv2.cvtColor(bgr_sm, cv2.COLOR_BGR2LAB).astype(np.float32)
    bayer_tiled = np.tile(BAYER_4X4, (nh // 4 + 1, nw // 4 + 1))[:nh, :nw]
    low_edge = np.clip(1.0 - imp_sm * 2.5, 0.0, 1.0)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + bayer_tiled * 4.2 * low_edge, 0, 255)
    bgr_sm = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    bgr_q, lbl_map, _ = pixeloe_quantize_lab(bgr_sm, imp_sm, n_colors=n_colors)
    bgr_q = cleanup_isolated_speckles(bgr_q, lbl_map, lum_preserve_delta=34)
    rgb_q = cv2.cvtColor(bgr_q, cv2.COLOR_BGR2RGB)

    a_work = cv2.resize(alpha, (nw, nh), interpolation=cv2.INTER_AREA)
    solid = a_work > 118
    for y in range(1, nh - 1):
        for x in range(1, nw - 1):
            if solid[y, x]:
                orth = int(solid[y-1, x]) + int(solid[y+1, x]) + int(solid[y, x-1]) + int(solid[y, x+1])
                if orth == 0:
                    solid[y, x] = False

    canvas = np.zeros((th, tw, 4), dtype=np.uint8)
    ox = (tw - nw) // 2
    oy = (th - nh) // 2
    canvas[oy:oy+nh, ox:ox+nw, :3] = rgb_q
    canvas[oy:oy+nh, ox:ox+nw, 3] = np.where(solid, 255, 0)

    # Sea-of-Stars Sel-Out Colored 1px Dark Outline
    sol = canvas[:, :, 3] > 0
    for y in range(th):
        for x in range(tw):
            if sol[y, x]:
                continue
            nbs = []
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < th and 0 <= nx < tw and sol[ny, nx]:
                    nbs.append(canvas[ny, nx, :3])
            if nbs:
                avg_nb = np.mean(nbs, axis=0)
                sel_col = np.clip(avg_nb * 0.26 + np.array([12, 18, 26]), 0, 255).astype(np.uint8)
                canvas[y, x, :3] = sel_col
                canvas[y, x, 3] = 255

    return Image.fromarray(canvas, 'RGBA')

def build_sprites(src_dir=SRC_DIR, out_dir=OUT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    for sname, wh in sprite_targets.items():
        sp = clean_and_pixelize_sprite(sname, f'{src_dir}/{sname}.webp', wh, 22)
        sp.save(f'{out_dir}/{sname}.webp', 'WEBP', lossless=True)

# ==============================================================================
# 2. BUILD ALL 7 ECOLOGICAL EPOCH & CRISIS MAPS THROUGH PIXELOE + BAYER + L-THIN!
#    Resolution: 416 x 234 (Exact 16:9 Sea-of-Stars / Eastward Crisp Pixel Art!)
# ==============================================================================
def build_epoch_maps(src_dir=SRC_DIR, out_dir=OUT_DIR):
    """All 7 maps are derived from ONE master (bg_ocean_panorama) via hand-tuned HSV/region masks."""
    os.makedirs(out_dir, exist_ok=True)
    bg_np = np.array(Image.open(f'{src_dir}/bg_ocean_panorama.webp').convert('RGB'))
    H, W, _ = bg_np.shape
    yy, xx = np.mgrid[0:H, 0:W]
    xn = xx / float(W)
    yn = yy / float(H)

    def smooth_box(x0, y0, x1, y1, blur_px=55):
        m = ((xn >= x0) & (xn <= x1) & (yn >= y0) & (yn <= y1)).astype(np.float32)
        k = blur_px | 1
        return cv2.GaussianBlur(m, (k, k), blur_px * 0.35)

    def smooth_circle(cx, cy, rad, blur_px=65):
        m = (((xx - cx)**2 + (yy - cy)**2) <= (rad**2)).astype(np.float32)
        k = blur_px | 1
        return cv2.GaussianBlur(m, (k, k), blur_px * 0.38)

    hsv = cv2.cvtColor(bg_np, cv2.COLOR_RGB2HSV).astype(np.float32)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Neutralize painted translucent brown-grey smoke plumes ABOVE the two volcanic craters
    # so PixelOE doesn't turn semi-transparent smoke into brown blobs on grey rock!
    smoke_zone = (
        smooth_box(0.08, 0.14, 0.17, 0.33, blur_px=31) * (1.0 - smooth_circle(135, 228, 34, 19)) +
        smooth_box(0.21, 0.06, 0.28, 0.27, blur_px=31) * (1.0 - smooth_circle(276, 184, 30, 17))
    ).clip(0, 1)
    # Smoke over rock has low-to-mid warm saturation (hue 8..28, sat 20..115); pull its chroma smoothly toward cool slate basalt!
    is_warm_smoke = np.clip((32 - hue) / 8.0, 0, 1) * np.clip((125 - sat) / 35.0, 0, 1) * smoke_zone
    hsv_desmoke = hsv.copy()
    hsv_desmoke[:, :, 0] = hsv[:, :, 0] * (1.0 - is_warm_smoke) + 98.0 * is_warm_smoke
    hsv_desmoke[:, :, 1] = hsv[:, :, 1] * (1.0 - is_warm_smoke * 0.72)
    hsv_desmoke[:, :, 2] = hsv[:, :, 2] * (1.0 - is_warm_smoke * 0.22)
    bg_desmoked = cv2.cvtColor(hsv_desmoke.astype(np.uint8), cv2.COLOR_HSV2RGB)

    lava_w = np.maximum.reduce([
        smooth_circle(135, 228, 52, 33),
        smooth_circle(276, 184, 44, 29),
        smooth_circle(326, 454, 36, 25),
    ])
    lava_cracks = ((xn < 0.34) & (hue >= 8) & (hue <= 26) & (sat > 150) & (val > 160)).astype(np.float32)
    lava_protect_w = np.clip(lava_w + lava_cracks, 0.0, 1.0)

    # Remove tiny painted static fish silhouettes so animated pixel fish swim cleanly
    fish_boxes = [
        (265, 52, 322, 102), (360, 342, 425, 398), (670, 122, 718, 178),
        (282, 528, 342, 578), (452, 536, 492, 582), (636, 525, 678, 566),
    ]
    painted_fish = np.zeros((H, W), dtype=np.uint8)
    for x0, y0, x1, y1 in fish_boxes:
        sub_h = hue[y0:y1, x0:x1]
        sub_s = sat[y0:y1, x0:x1]
        non_water = ~((sub_h >= 83) & (sub_h <= 103) & (sub_s >= 72))
        painted_fish[y0:y1, x0:x1] |= (non_water.astype(np.uint8) * 255)
    painted_fish = cv2.dilate(painted_fish, np.ones((5, 5), np.uint8))
    base_clean = cv2.cvtColor(
        cv2.inpaint(cv2.cvtColor(bg_desmoked, cv2.COLOR_RGB2BGR), painted_fish, 5, cv2.INPAINT_TELEA),
        cv2.COLOR_BGR2RGB
    )

    hsv0 = cv2.cvtColor(base_clean, cv2.COLOR_RGB2HSV).astype(np.float32)
    h0, s0, v0 = hsv0[:, :, 0], hsv0[:, :, 1], hsv0[:, :, 2]
    is_coral_hue = (np.clip((18 - h0) / 5.0, 0, 1) + np.clip((h0 - 105) / 8.0, 0, 1)).clip(0, 1) * np.clip((s0 - 45) / 25.0, 0, 1) * (1.0 - lava_protect_w)

    reg_cliff_flora = smooth_box(0.77, 0.0, 1.0, 0.62, blur_px=61) * (1.0 - smooth_circle(815, 238, 95, 55))
    reg_strom = np.clip(smooth_circle(805, 228, 108, 55) + smooth_circle(762, 438, 102, 55), 0, 1)
    reg_bottom_coral = np.clip(
        smooth_box(0.24, 0.65, 1.0, 1.0, blur_px=65) +
        smooth_circle(215, 342, 48, 35) +
        smooth_circle(818, 272, 36, 29),
        0, 1
    )

    kelp_stalk_zone = (
        ((xx >= 285) & (xx <= 415) & (yy <= 340)) |
        ((xx >= 598) & (xx <= 742) & (yy <= 290))
    )
    kelp_stalk_mask = cv2.dilate(((kelp_stalk_zone & (h0 >= 32) & (h0 <= 80) & (s0 >= 46)).astype(np.uint8) * 255), np.ones((7, 7), np.uint8))
    worm_mask = cv2.dilate((((xn < 0.34) & (lava_protect_w < 0.15) & ((h0 <= 11) | (h0 >= 168)) & (s0 > 82) & (v0 > 50)).astype(np.uint8) * 255), np.ones((7, 7), np.uint8))
    coral_inpaint_mask = cv2.dilate((((yn > 0.72) & (is_coral_hue > 0.45)).astype(np.uint8) * 255), np.ones((5, 5), np.uint8))

    def blend_hsv_shift(rgb_in, weight, target_hue=None, hue_delta=0.0, sat_mult=1.0, val_mult=1.0, tint_rgb=None, tint_str=0.0):
        w = np.clip(weight, 0.0, 1.0)[:, :, None]
        hsv_cur = cv2.cvtColor(rgb_in, cv2.COLOR_RGB2HSV).astype(np.float32)
        hsv_mod = hsv_cur.copy()
        if target_hue is not None:
            hsv_mod[:, :, 0] = target_hue
        else:
            hsv_mod[:, :, 0] = (hsv_mod[:, :, 0] + hue_delta) % 180
        hsv_mod[:, :, 1] = np.clip(hsv_mod[:, :, 1] * sat_mult, 0, 255)
        hsv_mod[:, :, 2] = np.clip(hsv_mod[:, :, 2] * val_mult, 0, 255)
        mod_rgb = cv2.cvtColor(hsv_mod.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)
        if tint_rgb is not None and tint_str > 0:
            mod_rgb = mod_rgb * (1.0 - tint_str) + np.array(tint_rgb, dtype=np.float32)[None, None, :] * tint_str
        out = rgb_in.astype(np.float32) * (1.0 - w) + mod_rgb * w
        return np.clip(out, 0, 255).astype(np.uint8)

    no_coral_rgb = cv2.cvtColor(cv2.inpaint(cv2.cvtColor(base_clean, cv2.COLOR_RGB2BGR), coral_inpaint_mask, 5, cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB)
    no_kelp_no_coral_rgb = cv2.cvtColor(cv2.inpaint(cv2.cvtColor(no_coral_rgb, cv2.COLOR_RGB2BGR), kelp_stalk_mask, 6, cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB)
    ep1_base_rgb = cv2.cvtColor(cv2.inpaint(cv2.cvtColor(no_kelp_no_coral_rgb, cv2.COLOR_RGB2BGR), worm_mask, 6, cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB)

    def get_weights(rgb_arr):
        hs = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2HSV).astype(np.float32)
        hh, ss, vv = hs[:, :, 0], hs[:, :, 1], hs[:, :, 2]
        g_w = np.clip((hh - 28) / 8.0, 0, 1) * np.clip((85 - hh) / 8.0, 0, 1) * np.clip((ss - 32) / 22.0, 0, 1)
        w_w = np.clip((hh - 78) / 6.0, 0, 1) * np.clip((108 - hh) / 6.0, 0, 1) * np.clip((ss - 30) / 22.0, 0, 1) * np.clip((vv - 42) / 18.0, 0, 1) * (1.0 - lava_protect_w)
        c_w = (np.clip((18 - hh) / 5.0, 0, 1) + np.clip((hh - 105) / 8.0, 0, 1)).clip(0, 1) * np.clip((ss - 45) / 25.0, 0, 1) * (1.0 - lava_protect_w)
        return g_w, w_w, c_w, vv

    # Epoch 1: Hadean Barren Volcanic Sea
    ep1 = ep1_base_rgb.copy()
    g1, w1, c1, _ = get_weights(ep1)
    ep1 = blend_hsv_shift(ep1, g1, target_hue=14, sat_mult=0.38, val_mult=0.78)
    ep1 = blend_hsv_shift(ep1, c1 * reg_bottom_coral, target_hue=15, sat_mult=0.30, val_mult=0.75)
    ep1 = blend_hsv_shift(ep1, w1, hue_delta=-6, sat_mult=0.70, val_mult=0.68, tint_rgb=(22, 60, 74), tint_str=0.32)
    sand_w1 = np.clip((h0 - 15)/4.0, 0, 1) * np.clip((29 - h0)/4.0, 0, 1) * np.clip((s0 - 40)/25.0, 0, 1) * (1.0 - lava_protect_w)
    ep1 = blend_hsv_shift(ep1, sand_w1 * 0.72, target_hue=16, sat_mult=0.52, val_mult=0.82)

    # Epoch 2: Archean Stromatolite Sea
    ep2 = no_kelp_no_coral_rgb.copy()
    g2, w2, c2, _ = get_weights(ep2)
    ep2 = blend_hsv_shift(ep2, g2 * (1.0 - reg_strom), target_hue=15, sat_mult=0.52, val_mult=0.90)
    ep2 = blend_hsv_shift(ep2, c2 * reg_bottom_coral, target_hue=16, sat_mult=0.35, val_mult=0.82)
    ep2 = blend_hsv_shift(ep2, w2, hue_delta=-3, sat_mult=0.85, val_mult=0.85, tint_rgb=(26, 98, 108), tint_str=0.18)

    # Epoch 3: Proterozoic Kelp Forest Sea
    ep3 = no_coral_rgb.copy()
    g3, w3, c3, _ = get_weights(ep3)
    ep3 = blend_hsv_shift(ep3, g3 * reg_cliff_flora, target_hue=15, sat_mult=0.58, val_mult=0.94)
    ep3 = blend_hsv_shift(ep3, c3 * reg_bottom_coral, target_hue=16, sat_mult=0.38, val_mult=0.85)

    # Epoch 4: Cambrian Coral Reef Sea
    ep4 = base_clean.copy()
    g4, _, _, _ = get_weights(ep4)
    ep4 = blend_hsv_shift(ep4, g4 * reg_cliff_flora, target_hue=15, sat_mult=0.58, val_mult=0.95)

    # Epoch 5: Devonian Green Oasis Coast
    ep5 = base_clean.copy()

    # Crisis A: Great Oxidation
    ox = ep3.copy()
    _, w_ox, _, _ = get_weights(ox)
    depth_grad = cv2.GaussianBlur((yn > 0.66).astype(np.float32), (91, 91), 32)
    ox = blend_hsv_shift(ox, w_ox * (1.0 - depth_grad), hue_delta=-24, sat_mult=0.92, val_mult=0.84, tint_rgb=(58, 142, 82), tint_str=0.35)
    ox = blend_hsv_shift(ox, w_ox * depth_grad, hue_delta=-68, sat_mult=0.86, val_mult=0.76, tint_rgb=(138, 76, 40), tint_str=0.40)

    # Crisis B: Snowball Earth
    snow = ep3.copy()
    _, w_sn, _, v_sn = get_weights(snow)
    vent_oasis_w = smooth_circle(205, 275, 175, 85)
    snow = blend_hsv_shift(snow, w_sn * (1.0 - vent_oasis_w * 0.85), hue_delta=+11, sat_mult=0.62, val_mult=0.92, tint_rgb=(156, 210, 244), tint_str=0.36)
    wf_w = smooth_box(0.84, 0.20, 0.93, 0.54, blur_px=35) * w_sn
    snow = blend_hsv_shift(snow, wf_w, hue_delta=+8, sat_mult=0.30, val_mult=1.18, tint_rgb=(236, 250, 255), tint_str=0.62)
    snow_zone_w = (1.0 - vent_oasis_w) * (1.0 - smooth_box(0.0, 0.80, 1.0, 1.0, blur_px=75)) * smooth_box(0.28, 0.0, 1.0, 0.82, blur_px=75)
    snow_bright_w = np.clip((v_sn - 118) / 38.0, 0, 1) * (1.0 - w_sn) * (1.0 - lava_protect_w) * snow_zone_w
    snow = blend_hsv_shift(snow, snow_bright_w * 0.82, target_hue=103, sat_mult=0.18, val_mult=1.15, tint_rgb=(235, 246, 255), tint_str=0.72)

    PW, PH = 416, 234
    raw_maps = {
        'map_ep1_hadean': (ep1, 34),
        'map_ep2_archean': (ep2, 36),
        'map_ep3_proterozoic': (ep3, 38),
        'map_ep4_cambrian': (ep4, 42),
        'map_ep5_devonian': (ep5, 42),
        'map_crisis_oxygen': (ox, 36),
        'map_crisis_snowball': (snow, 36),
    }

    out_maps = {}
    for k, (arr, nc) in raw_maps.items():
        res = studio_aseprite_map(arr, PW, PH, n_colors=nc, water_dither_amp=5.2)
        pim = Image.fromarray(res)
        pim.save(f'{out_dir}/{k}.webp', 'WEBP', lossless=True)
        out_maps[k] = pim
        print(f"Saved {k}.webp ({PW}x{PH}): {os.path.getsize(f'{out_dir}/{k}.webp')} bytes")
    return out_maps


def build_qa_sheet(out_dir=OUT_DIR):
    # Build QA Sprite Sheet (3x Nearest) & QA Epochs Sheet (2x Nearest)
    names = list(sprite_targets.keys())
    S = 3
    cols, rows = 7, 3
    cw, ch = 72 * S, 54 * S
    sp_sheet = Image.new('RGBA', (cols * cw, rows * ch), (38, 168, 178, 255))
    for idx, nm in enumerate(names):
        im = Image.open(f'{out_dir}/{nm}.webp')
        up = im.resize((im.width * S, im.height * S), Image.Resampling.NEAREST)
        c, r = idx % cols, idx // cols
        sp_sheet.alpha_composite(up, (c * cw + (cw - up.width)//2, r * ch + (ch - up.height)//2))
    sp_sheet.convert('RGB').save(f'{out_dir}/qa_sprites_v4.png')
    print("Saved qa_sprites_v4.png!")


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', default=SRC_DIR, help='folder with HD masters (default: assets/hd_masters)')
    ap.add_argument('--out', default=OUT_DIR, help='output folder (default: ./pixel_v4_out)')
    ap.add_argument('--only', choices=['sprites', 'maps', 'all'], default='all')
    a = ap.parse_args()
    if a.only in ('sprites', 'all'):
        build_sprites(a.src, a.out)
        build_qa_sheet(a.out)
    if a.only in ('maps', 'all'):
        build_epoch_maps(a.src, a.out)
