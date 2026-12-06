import os
import sys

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

# Classic 4x4 Bayer Matrix normalized to [-0.5, +0.5] for authentic retro pixel dithering on water/sky ramps!
BAYER_4X4 = (np.array([
    [ 0,  8,  2, 10],
    [12,  4, 14,  6],
    [ 3, 11,  1,  9],
    [15,  7, 13,  5]
], dtype=np.float32) / 16.0) - 0.5

def aseprite_l_corner_thin(bgr_img, label_map, dark_thresh=62):
    """
    Aseprite 'Pixel-Perfect' L-corner outline thinner:
    Where a dark outline pixel forms a redundant 90-degree L-tooth on a diagonal stroke,
    replace that extra corner tooth with the lighter exterior neighbor color!
    """
    out = bgr_img.copy()
    gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY)
    is_dark = gray < dark_thresh
    H, W = gray.shape

    for y in range(1, H - 1):
        for x in range(1, W - 1):
            if not is_dark[y, x]:
                continue
            n, s, e, w = is_dark[y - 1, x], is_dark[y + 1, x], is_dark[y, x + 1], is_dark[y, x - 1]
            # Check 4 L-corner orientations where pixel has exactly 2 orthogonal dark neighbors forming an L,
            # AND the opposite diagonal is NOT dark (meaning it's a staircase corner tooth, not a solid dark shadow mass!)
            if (n and e) and (not s) and (not w) and (not is_dark[y - 1, x + 1]):
                out[y, x] = bgr_img[y + 1, x] if gray[y + 1, x] >= gray[y, x - 1] else bgr_img[y, x - 1]
                is_dark[y, x] = False
            elif (n and w) and (not s) and (not e) and (not is_dark[y - 1, x - 1]):
                out[y, x] = bgr_img[y + 1, x] if gray[y + 1, x] >= gray[y, x + 1] else bgr_img[y, x + 1]
                is_dark[y, x] = False
            elif (s and e) and (not n) and (not w) and (not is_dark[y + 1, x + 1]):
                out[y, x] = bgr_img[y - 1, x] if gray[y - 1, x] >= gray[y, x - 1] else bgr_img[y, x - 1]
                is_dark[y, x] = False
            elif (s and w) and (not n) and (not e) and (not is_dark[y + 1, x - 1]):
                out[y, x] = bgr_img[y - 1, x] if gray[y - 1, x] >= gray[y, x + 1] else bgr_img[y, x + 1]
                is_dark[y, x] = False
    return out

def studio_aseprite_map(rgb_in, target_w=416, target_h=234, n_colors=38, water_dither_amp=5.5, sat_boost=1.12):
    bgr = cv2.cvtColor(rgb_in, cv2.COLOR_RGB2BGR)

    # 1. Gentle Bilateral Cel-Flattening (eliminates AI smooth gradient mush while keeping fine rock/coral detail!)
    bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=30, sigmaSpace=30)

    patch_size = 4
    work_w, work_h = target_w * patch_size, target_h * patch_size
    bgr_work = cv2.resize(bgr, (work_w, work_h), interpolation=cv2.INTER_CUBIC)

    # 2. PixelOE Contrast-Aware Outline Expansion with sleek thickness=1!
    bgr_oe, imp = pixeloe_outline_expansion(bgr_work, erode_iter=1, dilate_iter=1, k=8, avg_scale=10.0, dist_scale=4.2)

    # 3. PixelOE Contrast-Based Block Sampling (picks crisp min/max outlines & median chroma - zero averaging!)
    bgr_sm = pixeloe_contrast_downscale(bgr_oe, target_w, target_h, patch_size=patch_size)
    imp_sm = cv2.resize(imp, (target_w, target_h), interpolation=cv2.INTER_AREA)

    # 4. Subtle 4x4 Ordered Bayer Dithering on smooth low-contrast water/sky gradients BEFORE palette quantization!
    #    (Creates authentic Sea-of-Stars / Eastward checkerboard pixel transitions between water depth bands!)
    lab = cv2.cvtColor(bgr_sm, cv2.COLOR_BGR2LAB).astype(np.float32)
    bayer_tiled = np.tile(BAYER_4X4, (target_h // 4 + 1, target_w // 4 + 1))[:target_h, :target_w]
    low_edge_mask = np.clip(1.0 - imp_sm * 2.2, 0.0, 1.0)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + bayer_tiled * water_dither_amp * low_edge_mask, 0, 255)
    bgr_dith = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    # Punchy retro color saturation
    hsv = cv2.cvtColor(bgr_dith, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_boost, 0, 255)
    bgr_dith = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    # 5. Weighted LAB K-Means Quantization (38 curated scene colors)
    bgr_q, lbl_map, _ = pixeloe_quantize_lab(bgr_dith, imp_sm, n_colors=n_colors)

    # 6. Despeckle isolated non-dither noise & Aseprite L-corner outline thinning!
    bgr_clean = cleanup_isolated_speckles(bgr_q, lbl_map, lum_preserve_delta=32)
    bgr_clean = aseprite_l_corner_thin(bgr_clean, lbl_map, dark_thresh=58)
    return cv2.cvtColor(bgr_clean, cv2.COLOR_BGR2RGB)

def studio_aseprite_sprite(src_path, target_wh, n_colors=20):
    im = Image.open(src_path).convert('RGBA')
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
    fg = alpha > 96
    rgb_clean = arr[:, :, :3].copy()
    mask_cur = fg.copy()
    for _ in range(5):
        dil = cv2.dilate(rgb_clean, np.ones((3, 3), np.uint8))
        dil_m = cv2.dilate(mask_cur.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        new_px = dil_m & (~mask_cur)
        rgb_clean[new_px] = dil[new_px]
        mask_cur = dil_m

    bgr_full = cv2.cvtColor(rgb_clean.astype(np.uint8), cv2.COLOR_RGB2BGR)
    bgr_full = cv2.bilateralFilter(bgr_full, d=5, sigmaColor=32, sigmaSpace=32)

    patch = 4
    bgr_work = cv2.resize(bgr_full, (nw * patch, nh * patch), interpolation=cv2.INTER_CUBIC)
    bgr_oe, imp = pixeloe_outline_expansion(bgr_work, erode_iter=1, dilate_iter=1, k=8, avg_scale=9.5, dist_scale=4.0)
    bgr_sm = pixeloe_contrast_downscale(bgr_oe, nw, nh, patch_size=patch)
    imp_sm = cv2.resize(imp, (nw, nh), interpolation=cv2.INTER_AREA)

    bgr_q, lbl_map, _ = pixeloe_quantize_lab(bgr_sm, imp_sm, n_colors=n_colors)
    bgr_q = cleanup_isolated_speckles(bgr_q, lbl_map, lum_preserve_delta=34)
    rgb_q = cv2.cvtColor(bgr_q, cv2.COLOR_BGR2RGB)

    # Contrast-aware binary alpha + Unfake jaggy removal!
    a_work = cv2.resize(alpha, (nw, nh), interpolation=cv2.INTER_AREA)
    solid = a_work > 112
    # Remove 1px diagonal-only burrs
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

    # Selective Colored Dark Pixel Outline (Sel-Out: tinted by adjacent interior pixel instead of flat black!)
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
                # Sel-out: 28% interior hue + deep dark slate base -> Sea of Stars colored pixel outline!
                sel_col = np.clip(avg_nb * 0.28 + np.array([12, 20, 28]), 0, 255).astype(np.uint8)
                canvas[y, x, :3] = sel_col
                canvas[y, x, 3] = 255

    return Image.fromarray(canvas, 'RGBA')

def _demo(out_path='aseprite_416_3x.png'):
    """Original notebook demo: panorama map + 3 sprites composited, saved at 3x nearest."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hd = os.path.join(root, 'assets', 'hd_masters')
    src_bg = np.array(Image.open(os.path.join(hd, 'bg_ocean_panorama.webp')).convert('RGB'))
    res_416 = studio_aseprite_map(src_bg, 416, 234, n_colors=38, water_dither_amp=5.5)

    tik = studio_aseprite_sprite(os.path.join(hd, 'tiktaalik.webp'), (68, 38), 22)
    hs  = studio_aseprite_sprite(os.path.join(hd, 'homo_sapiens.webp'), (48, 48), 22)
    geo = studio_aseprite_sprite(os.path.join(hd, 'geode.webp'), (44, 44), 22)

    comp = Image.fromarray(res_416).convert('RGBA')
    comp.alpha_composite(geo, (65, 118))
    comp.alpha_composite(tik, (162, 112))
    comp.alpha_composite(hs,  (258, 66))

    # Save 3x nearest-neighbor upscale + 5x zoomed detail crop!
    up3 = comp.convert('RGB').resize((416 * 3, 234 * 3), Image.Resampling.NEAREST)
    up3.save(out_path)
    print(f"Saved {out_path}")


# Demo only when executed directly (never on import):  python3 tools/aseprite_grade.py [out.png]
if __name__ == '__main__':
    _demo(*sys.argv[1:2])
