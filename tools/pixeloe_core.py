import cv2
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))

def patch_stat_2d(arr2d, k, stride, stat='median'):
    pad_before = k // 2
    pad_after = k - 1 - pad_before
    # Subsample output grid then resize or compute strided windows
    H, W = arr2d.shape
    padded = np.pad(arr2d, ((pad_before, pad_after), (pad_before, pad_after)), mode='edge')
    win = sliding_window_view(padded, (k, k))[::stride, ::stride]  # (Ho, Wo, k, k)
    flat = win.reshape(win.shape[0], win.shape[1], -1)
    if stat == 'median':
        return np.median(flat, axis=-1)
    elif stat == 'max':
        return np.max(flat, axis=-1)
    elif stat == 'min':
        return np.min(flat, axis=-1)
    elif stat == 'mean':
        return np.mean(flat, axis=-1)

# 1. Exact Pure-NumPy Port of KohakuBlueleaf's PixelOE Outline Expansion!
def pixeloe_outline_expansion(bgr, erode_iter=2, dilate_iter=2, k=12, avg_scale=10.0, dist_scale=3.5):
    H, W, _ = bgr.shape
    stride = max(2, (k // 4) * 2)
    img_y = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[:, :, 0].astype(np.float32) / 255.0

    avg_y = patch_stat_2d(img_y, k * 2, stride, 'median')
    max_y = patch_stat_2d(img_y, k, stride, 'max')
    min_y = patch_stat_2d(img_y, k, stride, 'min')
    # Align shapes if k*2 vs k differed by 1
    mh = min(avg_y.shape[0], max_y.shape[0])
    mw = min(avg_y.shape[1], max_y.shape[1])
    avg_y, max_y, min_y = avg_y[:mh, :mw], max_y[:mh, :mw], min_y[:mh, :mw]

    bright_dist = max_y - avg_y
    dark_dist = avg_y - min_y
    weight = (avg_y - 0.5) * avg_scale - (bright_dist - dark_dist) * dist_scale
    out_w = sigmoid(weight)
    out_w = cv2.resize(out_w, (W, H), interpolation=cv2.INTER_LINEAR)
    out_w = (out_w - out_w.min()) / max(1e-6, (out_w.max() - out_w.min()))

    w3 = out_w[..., None]
    orig_w = sigmoid((w3 - 0.5) * 5.0) * 0.22

    k_exp = np.ones((3, 3), np.uint8)
    k_smooth = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], np.uint8)

    img_erode = cv2.erode(bgr, k_exp, iterations=erode_iter).astype(np.float32)
    img_dilate = cv2.dilate(bgr, k_exp, iterations=dilate_iter).astype(np.float32)

    output = img_erode * w3 + img_dilate * (1.0 - w3)
    output = output * (1.0 - orig_w) + bgr.astype(np.float32) * orig_w
    output = np.clip(output, 0, 255).astype(np.uint8)

    output = cv2.erode(output, k_smooth, iterations=erode_iter)
    output = cv2.dilate(output, k_smooth, iterations=dilate_iter * 2)
    output = cv2.erode(output, k_smooth, iterations=erode_iter)

    imp = np.abs(out_w * 2.0 - 1.0) * 255.0
    imp = cv2.dilate(imp.astype(np.uint8), k_exp, iterations=dilate_iter).astype(np.float32) / 255.0
    return output, imp

# 2. Exact Pure-NumPy Port of PixelOE Contrast-Based Block Downscale (ZERO blur averaging!)
def pixeloe_contrast_downscale(bgr, target_w, target_h, patch_size=4):
    work_w = target_w * patch_size
    work_h = target_h * patch_size
    img = cv2.resize(bgr, (work_w, work_h), interpolation=cv2.INTER_LINEAR)

    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    # Reshape into exact (target_h, patch_size, target_w, patch_size, 3) blocks!
    blocks = lab.reshape(target_h, patch_size, target_w, patch_size, 3).transpose(0, 2, 1, 3, 4)
    flat = blocks.reshape(target_h, target_w, patch_size * patch_size, 3)

    L = flat[:, :, :, 0]
    mid_idx = (patch_size // 2) * patch_size + (patch_size // 2)
    mid_L = L[:, :, mid_idx]
    med_L = np.median(L, axis=-1)
    mu_L = np.mean(L, axis=-1)
    max_L = np.max(L, axis=-1)
    min_L = np.min(L, axis=-1)

    out_L = mid_L.copy()
    mini_loc = (med_L < mu_L) & ((max_L - med_L) > (med_L - min_L))
    maxi_loc = (med_L > mu_L) & ((max_L - med_L) < (med_L - min_L))
    out_L[mini_loc] = min_L[mini_loc]
    out_L[maxi_loc] = max_L[maxi_loc]

    out_A = np.median(flat[:, :, :, 1], axis=-1)
    out_B = np.median(flat[:, :, :, 2], axis=-1)

    out_lab = np.stack([out_L, out_A, out_B], axis=-1).clip(0, 255).astype(np.uint8)
    return cv2.cvtColor(out_lab, cv2.COLOR_LAB2BGR)

# 3. Wavelet Color Match + Weighted K-Means in LAB space (Preserves crisp flat pixel clusters!)
def pixeloe_quantize_lab(bgr_small, imp_small, n_colors=32):
    H, W, _ = bgr_small.shape
    lab = cv2.cvtColor(bgr_small, cv2.COLOR_BGR2LAB).astype(np.float32)
    # Weight high-contrast outline/accent pixels 1..6x so small vivid accents never vanish!
    w_norm = (imp_small / max(1e-6, imp_small.max()) * 5.0 + 1.0).astype(np.int32)
    repeats = np.clip(w_norm.flatten(), 1, 6)
    samples = np.repeat(lab.reshape(-1, 3), repeats, axis=0)

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)
    _, _, centers = cv2.kmeans(samples, n_colors, None, criteria, 4, cv2.KMEANS_PP_CENTERS)

    # Map every pixel to nearest LAB center (flat crisp cel clusters!)
    flat_lab = lab.reshape(-1, 1, 3)
    dists = np.sum((flat_lab - centers[None, :, :]) ** 2, axis=-1)
    nearest = np.argmin(dists, axis=-1)
    quant_lab = centers[nearest].reshape(H, W, 3).clip(0, 255).astype(np.uint8)
    return cv2.cvtColor(quant_lab, cv2.COLOR_LAB2BGR), nearest.reshape(H, W), centers

# 4. Unfake/Aseprite Post-Cleanup: Despeckle Isolated 1px Confetti Noise While Preserving Specular Dots!
def cleanup_isolated_speckles(bgr_quant, label_map, lum_preserve_delta=38):
    H, W = label_map.shape
    out = bgr_quant.copy()
    gray = cv2.cvtColor(bgr_quant, cv2.COLOR_BGR2GRAY).astype(np.int32)
    lbl = label_map.copy()

    for y in range(1, H - 1):
        for x in range(1, W - 1):
            c = lbl[y, x]
            n, s, e, w = lbl[y - 1, x], lbl[y + 1, x], lbl[y, x + 1], lbl[y, x - 1]
            # If pixel differs from ALL 4 orthogonal neighbors:
            if c != n and c != s and c != e and c != w:
                # Keep intentional bright specular sparkle dots (e.g. stars/foam/eyes)!
                nb_lum = (gray[y - 1, x] + gray[y + 1, x] + gray[y, x + 1] + gray[y, x - 1]) // 4
                if abs(gray[y, x] - nb_lum) >= lum_preserve_delta:
                    continue
                # If at least 2 orthogonal neighbors agree on a cluster color, snap to that cluster!
                nbs = [n, s, e, w]
                best_nb = max(set(nbs), key=nbs.count)
                if nbs.count(best_nb) >= 2:
                    if best_nb == n: out[y, x] = bgr_quant[y - 1, x]
                    elif best_nb == s: out[y, x] = bgr_quant[y + 1, x]
                    elif best_nb == e: out[y, x] = bgr_quant[y, x + 1]
                    else: out[y, x] = bgr_quant[y, x - 1]
    return out

def full_studio_pixelize(rgb_in, target_w, target_h, patch_size=4, thickness=2, n_colors=32):
    bgr = cv2.cvtColor(rgb_in, cv2.COLOR_RGB2BGR)
    # Pre-step: Bilateral cel-flattening kills AI painterly gradient mush while sharpening edges!
    bgr = cv2.bilateralFilter(bgr, d=7, sigmaColor=38, sigmaSpace=38)
    bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=28, sigmaSpace=28)

    work_w, work_h = target_w * patch_size, target_h * patch_size
    bgr_work = cv2.resize(bgr, (work_w, work_h), interpolation=cv2.INTER_CUBIC)

    # PixelOE Outline Expansion!
    bgr_oe, imp = pixeloe_outline_expansion(bgr_work, erode_iter=thickness, dilate_iter=thickness, k=patch_size * 2, avg_scale=9.5, dist_scale=4.0)

    # PixelOE Contrast-Based Block Downscale!
    bgr_sm = pixeloe_contrast_downscale(bgr_oe, target_w, target_h, patch_size=patch_size)
    imp_sm = cv2.resize(imp, (target_w, target_h), interpolation=cv2.INTER_AREA)

    # Slight saturation & contrast boost in HSV before LAB palette clustering
    hsv = cv2.cvtColor(bgr_sm, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.14, 0, 255)
    bgr_sm = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    # Weighted LAB K-Means Quantization (32 clean cel colors!)
    bgr_q, lbl_map, _ = pixeloe_quantize_lab(bgr_sm, imp_sm, n_colors=n_colors)

    # Unfake Confetti Despeckle!
    bgr_clean = cleanup_isolated_speckles(bgr_q, lbl_map, lum_preserve_delta=36)
    return cv2.cvtColor(bgr_clean, cv2.COLOR_BGR2RGB)

def _demo_compare(src_path, out_path):
    """Original notebook demo: raw vs naive box vs two PixelOE variants (4-way grid)."""
    src_bg = np.array(Image.open(src_path).convert('RGB'))

    # Naive box (previous method) vs PixelOE @ 384x216 vs PixelOE @ 448x252 (28 colors vs 36 colors)
    naive_288 = np.array(Image.fromarray(src_bg).resize((288, 162), Image.Resampling.BOX).quantize(colors=40, dither=Image.Dither.NONE).convert('RGB'))
    poe_360 = full_studio_pixelize(src_bg, 360, 202, patch_size=4, thickness=2, n_colors=28)
    poe_448 = full_studio_pixelize(src_bg, 448, 252, patch_size=4, thickness=2, n_colors=32)

    # Crop an informative zoomed region (vent + arch + lagoon + stromatolite + waterfall!) and upscale to exact same display size 960x540 to compare pixel quality!
    disp_w, disp_h = 720, 405
    c1 = Image.fromarray(naive_288).resize((disp_w, disp_h), Image.Resampling.NEAREST)
    c2 = Image.fromarray(poe_360).resize((disp_w, disp_h), Image.Resampling.NEAREST)
    c3 = Image.fromarray(poe_448).resize((disp_w, disp_h), Image.Resampling.NEAREST)
    c0 = Image.fromarray(src_bg).resize((disp_w, disp_h), Image.Resampling.NEAREST)

    grid = Image.new('RGB', (disp_w * 2 + 16, disp_h * 2 + 16), (20, 24, 30))
    grid.paste(c0, (4, 4))                   # Top-Left: Raw AI ("Nano Banana")
    grid.paste(c1, (disp_w + 12, 4))         # Top-Right: Previous Naive Box 288x162
    grid.paste(c2, (4, disp_h + 12))         # Bot-Left: PixelOE + Bilateral + Clean 360x202 (28 colors)
    grid.paste(c3, (disp_w + 12, disp_h + 12)) # Bot-Right: PixelOE + Bilateral + Clean 448x252 (32 colors)
    grid.save(out_path)
    print(f"Saved {out_path}")


# Run comparison on bg_ocean_panorama & sprites! (only when executed directly, never on import)
#   python3 tools/pixeloe_core.py [src.webp] [out.png]
if __name__ == '__main__':
    import os
    import sys
    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(_root, 'assets', 'hd_masters', 'bg_ocean_panorama.webp')
    _out = sys.argv[2] if len(sys.argv) > 2 else 'compare_4way.png'
    _demo_compare(_src, _out)
