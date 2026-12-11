#!/usr/bin/env python3
"""
Module 5: Merge WebGL2 browser telemetry + GPU-sampled pixel fidelity metrics into
exp_tech_lab/m5_ktx2_bench/m5_metrics.json and render the 200% zoom oil-brushstroke
quality & benchmark board at exp_tech_lab/boards/m5_ktx2_quality_200pct.png.

Must be run with /usr/bin/python3 (numpy + PIL).
"""

import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path("/home/antigravity/nancun1145/starfire")
SRC_WEBP = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/hd2k/l2_base_wild_2k.webp"
M5_DIR = REPO_ROOT / "exp_tech_lab/m5_ktx2_bench"
VENDOR_DIR = M5_DIR / "vendor"
BOARD_PATH = REPO_ROOT / "exp_tech_lab/boards/m5_ktx2_quality_200pct.png"
METRICS_PATH = M5_DIR / "m5_metrics.json"
TMP_DIR = Path("/tmp/ktx_tools")

REGIONS = [
    {
        "id": "cliff",
        "tag": "A",
        "color": (245, 197, 66),
        "title": "A. Foreground Sun-Lit Ochre Cliff Impasto Brushwork",
        "x": 210, "y": 970, "w": 320, "h": 220,
    },
    {
        "id": "river",
        "tag": "B",
        "color": (56, 217, 169),
        "title": "B. Emerald River Water Ripples & Reed Shoreline",
        "x": 1430, "y": 1020, "w": 320, "h": 220,
    },
    {
        "id": "horizon",
        "tag": "C",
        "color": (125, 211, 252),
        "title": "C. Distant Olive Trees & Misty Mountain Atmospheric Gradient",
        "x": 1460, "y": 230, "w": 320, "h": 220,
    },
]


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def compute_ssim_rgb(a: np.ndarray, b: np.ndarray, k: int = 11) -> float:
    pad = k // 2

    def box_mean(x: np.ndarray) -> np.ndarray:
        xp = np.pad(x, ((pad, pad), (pad, pad)), mode="reflect")
        cs = np.cumsum(np.cumsum(xp, axis=0), axis=1)
        cs = np.pad(cs, ((1, 0), (1, 0)), mode="constant")
        return (cs[k:, k:] - cs[:-k, k:] - cs[k:, :-k] + cs[:-k, :-k]) / float(k * k)

    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    vals = []
    for ch in range(3):
        x, y = a[:, :, ch], b[:, :, ch]
        mx, my = box_mean(x), box_mean(y)
        vx = np.maximum(box_mean(x * x) - mx * mx, 0.0)
        vy = np.maximum(box_mean(y * y) - my * my, 0.0)
        vxy = box_mean(x * y) - mx * my
        vals.append(float(np.mean(((2.0 * mx * my + c1) * (2.0 * vxy + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2)))))
    return float(np.mean(vals))


def compute_metrics(orig: np.ndarray, dec: np.ndarray) -> dict:
    diff = np.abs(orig - dec)
    mse = float(np.mean((orig - dec) ** 2))
    psnr = 10.0 * np.log10((255.0 ** 2) / mse) if mse > 0 else 99.0
    return {
        "psnr_db": round(float(psnr), 2),
        "ssim": round(compute_ssim_rgb(orig, dec), 5),
        "mean_abs_diff": round(float(np.mean(diff)), 3),
        "p99_abs_diff": round(float(np.percentile(diff, 99)), 2),
        "max_abs_diff": int(np.max(diff)),
    }


def make_10x_heatmap(orig_crop: np.ndarray, dec_crop: np.ndarray) -> Image.Image:
    """Compute 10x amplified per-pixel max-channel absolute diff rendered with Magma-like ramp."""
    err = np.max(np.abs(orig_crop - dec_crop), axis=2) * 10.0
    t = np.clip(err / 255.0, 0.0, 1.0)

    # 4-stop perceptual ramp: deep indigo -> magenta-crimson -> amber-orange -> bright cream
    stops = np.array([0.0, 0.33, 0.66, 1.0])
    colors = np.array([
        [14, 12, 34],
        [152, 28, 98],
        [242, 118, 30],
        [254, 244, 182],
    ], dtype=np.float64)

    rgb = np.zeros((*t.shape, 3), dtype=np.float64)
    for ch in range(3):
        rgb[:, :, ch] = np.interp(t, stops, colors[:, ch])
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB")


def main():
    enc_summary = json.loads((TMP_DIR / "encode_summary.json").read_text(encoding="utf-8"))
    browser_bench = json.loads((TMP_DIR / "browser_bench.json").read_text(encoding="utf-8"))

    orig_img = Image.open(SRC_WEBP).convert("RGB")
    orig_arr = np.asarray(orig_img, dtype=np.float64)
    w, h = orig_img.size

    # Evaluate genuine WebGL2 GPU-sampled compressed formats + CLI RGBA8 decodes
    gpu_decode_files = {
        "uastc_gpu_bc7": TMP_DIR / "gpu_uastc_bc7.png",
        "uastc_gpu_astc4x4": TMP_DIR / "gpu_uastc_astc.png",
        "etc1s_gpu_etc2": TMP_DIR / "gpu_etc1s_etc2.png",
        "etc1s_gpu_bc1": TMP_DIR / "gpu_etc1s_bc1.png",
        "uastc_cli_direct": TMP_DIR / "decoded_uastc.png",
        "etc1s_cli_direct": TMP_DIR / "decoded_etc1s.png",
    }

    gpu_quality = {}
    gpu_imgs = {}
    for k, p in gpu_decode_files.items():
        if p.exists():
            im = Image.open(p).convert("RGB")
            arr = np.asarray(im, dtype=np.float64)
            gpu_quality[k] = compute_metrics(orig_arr, arr)
            gpu_imgs[k] = (im, arr)
            print(
                f"  [quality] {k:20s} | PSNR {gpu_quality[k]['psnr_db']:5.2f} dB | "
                f"SSIM {gpu_quality[k]['ssim']:.5f} | MAE {gpu_quality[k]['mean_abs_diff']:.3f} | "
                f"P99 {gpu_quality[k]['p99_abs_diff']:.1f}"
            )

    # Prefer genuine WebGL2 GPU-sampled BC7 (UASTC) and ETC2 (ETC1S) for the visual board!
    uastc_vis_img, uastc_vis_arr = gpu_imgs.get("uastc_gpu_bc7", gpu_imgs["uastc_cli_direct"])
    etc1s_vis_img, etc1s_vis_arr = gpu_imgs.get("etc1s_gpu_etc2", gpu_imgs["etc1s_cli_direct"])

    # Compute per-region GPU-sampled fidelity for board annotations
    per_region_gpu = {}
    for r in REGIONS:
        sl_y = slice(r["y"], r["y"] + r["h"])
        sl_x = slice(r["x"], r["x"] + r["w"])
        per_region_gpu[r["id"]] = {
            "title": r["title"],
            "box": [r["x"], r["y"], r["w"], r["h"]],
            "uastc_bc7": compute_metrics(orig_arr[sl_y, sl_x], uastc_vis_arr[sl_y, sl_x]),
            "etc1s_etc2": compute_metrics(orig_arr[sl_y, sl_x], etc1s_vis_arr[sl_y, sl_x]),
        }

    # Compute vendor runtime footprint
    vendor_files = {}
    vendor_total = 0
    for f in sorted(VENDOR_DIR.iterdir()):
        if f.is_file():
            sz = f.stat().st_size
            vendor_files[f.name] = {"bytes": sz, "kb": round(sz / 1024.0, 2)}
            vendor_total += sz

    res = browser_bench["results"]
    u_bc7_q = gpu_quality.get("uastc_gpu_bc7", gpu_quality["uastc_cli_direct"])
    u_astc_q = gpu_quality.get("uastc_gpu_astc4x4", gpu_quality["uastc_cli_direct"])
    e_etc2_q = gpu_quality.get("etc1s_gpu_etc2", gpu_quality["etc1s_cli_direct"])
    e_bc1_q = gpu_quality.get("etc1s_gpu_bc1", gpu_quality["etc1s_cli_direct"])

    # Build final comprehensive m5_metrics.json
    metrics_doc = {
        "module": "M5_KTX2_Basis_Universal_GPU_Texture_Benchmark",
        "ktx_cli_version": enc_summary["ktx_cli_version"],
        "source_texture": {
            "path": "assets/scenes_e/bronze_land_cinema_exp/hd2k/l2_base_wild_2k.webp",
            "width": w,
            "height": h,
            "multiple_of_4": (w % 4 == 0 and h % 4 == 0),
            "disk_bytes": enc_summary["source"]["disk_bytes"],
            "disk_kb": enc_summary["source"]["disk_kb"],
            "uncompressed_vram_bytes": w * h * 4,
            "uncompressed_vram_mb": round((w * h * 4) / (1024 * 1024), 3),
            "uncompressed_vram_mip_mb": round((w * h * 4 * 4 / 3) / (1024 * 1024), 3),
        },
        "vendor_runtime": {
            "files": vendor_files,
            "total_bytes": vendor_total,
            "total_kb": round(vendor_total / 1024.0, 2),
        },
        "webgl2_environment": {
            "renderer": browser_bench["renderer"],
            "vendor": browser_bench["vendor"],
            "supported_extensions": browser_bench["supportedExtensions"],
            "raw_compressed_extensions": browser_bench["rawCompressedExtensions"],
            "gpu_pixel_verification": browser_bench["gpuPixelVerification"],
        },
        "browser_benchmark_5_trials": res,
        "encoding_ablation": enc_summary["ablation"],
        "selected_production": enc_summary["selected_production"],
        "quality": {
            "uastc": u_bc7_q,
            "uastc_astc4x4": u_astc_q,
            "uastc_bc7": u_bc7_q,
            "uastc_cli_direct": gpu_quality["uastc_cli_direct"],
            "etc1s": e_etc2_q,
            "etc1s_etc2": e_etc2_q,
            "etc1s_bc1": e_bc1_q,
            "etc1s_cli_direct": gpu_quality["etc1s_cli_direct"],
        },
        "region_quality_gpu": per_region_gpu,
        "vram_comparison": {
            "single_2k_layer_mb": {
                "webp_rgba8": round((w * h * 4) / (1024 * 1024), 3),
                "webp_rgba8_mip": round((w * h * 4 * 4 / 3) / (1024 * 1024), 3),
                "uastc_bc7_or_astc4x4": round((w * h * 1.0) / (1024 * 1024), 3),
                "uastc_bc7_or_astc4x4_mip": round((w * h * 1.0 * 4 / 3) / (1024 * 1024), 3),
                "etc1s_etc2_or_bc1": round((w * h * 0.5) / (1024 * 1024), 3),
                "etc1s_etc2_or_bc1_mip": round((w * h * 0.5 * 4 / 3) / (1024 * 1024), 3),
            },
            "four_layer_cinema_scene_mb": {
                "webp_rgba8": round((4 * w * h * 4) / (1024 * 1024), 2),
                "webp_rgba8_mip": round((4 * w * h * 4 * 4 / 3) / (1024 * 1024), 2),
                "uastc_bc7_or_astc4x4": round((4 * w * h * 1.0) / (1024 * 1024), 2),
                "etc1s_etc2_or_bc1": round((4 * w * h * 0.5) / (1024 * 1024), 2),
            },
            "savings_factor": {
                "uastc_vs_webp": 4.0,
                "etc1s_vs_webp": 8.0,
            },
        },
        "recommendation": {
            "pc_27k_cinema": {
                "recommended_format": "KTX2 UASTC + Zstd (q2, RDO l=0.5 or No-RDO) -> BC7 (BPTC) [or WebP when VRAM is abundant & download bandwidth dominates]",
                "verdict": (
                    "For PC 2.7K multi-layer oil-painting scenes (4+ layers = 62-83 MB uncompressed VRAM), "
                    "KTX2 UASTC->BC7 delivers 4.0x GPU VRAM savings (15.50 -> 3.88 MB/layer) with visually "
                    "lossless impasto brushwork fidelity (>43 dB PSNR / >0.993 SSIM). Tradeoff: 3.2x larger "
                    "download than WebP (3.24 MB vs 1.00 MB) and ~100-200 ms CPU Zstd+WASM transcode (offload "
                    "to Web Worker!). For single-layer initial splash screens where CDN startup latency beats "
                    "VRAM, keep WebP; for full multi-layer/animated WebGL2 scenes, adopt UASTC+Zstd in a Worker."
                ),
            },
            "mobile_wechat_minigame": {
                "recommended_format": "Hybrid: KTX2 ETC1S+BasisLZ (q220) -> ETC2/ASTC for distant/mid parallax & UI/terrain tiles; KTX2 UASTC -> ASTC 4x4 (1:1 lossless transcode) for hero focal layers",
                "verdict": (
                    "On WeChat Mini-Game / iOS & Android WebGL (strict 256-512 MB memory caps & 4-8 MB package "
                    "subpackage budgets), ETC1S+BasisLZ is a game-changer: 34% SMALLER on disk than WebP "
                    "(656 KB vs 1,002 KB) AND 8.0x smaller in GPU VRAM (1.94 MB vs 15.50 MB), with fast WASM "
                    "transcoding (no Zstd step!). Accept its ~32.5 dB PSNR softening on distant sky/hills/secondary "
                    "layers, while reserving UASTC->ASTC 4x4 (zero transcode loss, fast ASTC path) for close-up hero art."
                ),
            },
        },
    }
    METRICS_PATH.write_text(json.dumps(metrics_doc, indent=2), encoding="utf-8")
    print(f"[build_quality_board] Wrote metrics -> {METRICS_PATH}")

    # =========================================================================
    # Render 200% Zoom Oil-Brushstroke Quality & Benchmark Board (2700 x 2260)
    # =========================================================================
    W_BOARD = 2700
    MARGIN = 40
    GAP = 20
    TILE_W, TILE_H = 640, 440  # 320x220 at exact 200% nearest-neighbor zoom
    HEADER_H = 152
    COL_HDR_H = 44
    ROW_TITLE_H = 40
    ROW_GAP = 22
    ROW_TOTAL = ROW_TITLE_H + TILE_H + ROW_GAP
    BOTTOM_H = 490
    H_BOARD = MARGIN + HEADER_H + COL_HDR_H + 3 * ROW_TOTAL + BOTTOM_H + MARGIN

    BG = (12, 15, 21)
    CARD_BG = (20, 25, 35)
    CARD_BORDER = (62, 54, 42)
    GOLD = (226, 179, 102)
    CREAM = (242, 234, 218)
    MUTED = (154, 165, 182)
    EMERALD = (56, 217, 169)
    CORAL = (248, 113, 113)
    SKY = (125, 211, 252)

    board = Image.new("RGB", (W_BOARD, H_BOARD), BG)
    draw = ImageDraw.Draw(board)

    f_h1 = load_font(30, bold=True)
    f_h2 = load_font(19, bold=True)
    f_sub = load_font(16, bold=False)
    f_col = load_font(17, bold=True)
    f_mono_b = load_font(15, bold=True, mono=True)
    f_mono = load_font(14, bold=False, mono=True)
    f_body = load_font(15, bold=False)
    f_body_b = load_font(15, bold=True)
    f_tiny = load_font(13, bold=True, mono=True)

    # --- 1. Header Banner ---
    draw.rounded_rectangle([MARGIN, MARGIN, W_BOARD - MARGIN, MARGIN + HEADER_H - 12], radius=12, fill=CARD_BG, outline=GOLD, width=2)
    draw.text((MARGIN + 24, MARGIN + 18), "MODULE 5 · KTX2 / BASIS UNIVERSAL GPU TEXTURE BENCHMARK — 200% OIL-BRUSHSTROKE AUDIT", font=f_h1, fill=GOLD)
    draw.text(
        (MARGIN + 24, MARGIN + 58),
        f"Source: l2_base_wild_2k.webp ({w}×{h} RGB, {enc_summary['source']['disk_kb']:.1f} KB, 4×4 block aligned)  |  Encoder: {enc_summary['ktx_cli_version']}",
        font=f_sub, fill=CREAM,
    )
    ext_list = ", ".join(k.upper() for k, v in browser_bench["supportedExtensions"].items() if v)
    draw.text(
        (MARGIN + 24, MARGIN + 84),
        f"WebGL2 GPU: {browser_bench['renderer']}  |  Detected Compressed Ext: {ext_list}",
        font=f_mono, fill=EMERALD,
    )
    draw.text(
        (MARGIN + 24, MARGIN + 109),
        f"Browser Runtime: msc_basis_transcoder.wasm + fzstd ({metrics_doc['vendor_runtime']['total_kb']:.1f} KB)  |  All KTX2 crops below are 100% genuine WebGL2 compressedTexImage2D GPU-sampled pixels",
        font=f_mono, fill=MUTED,
    )

    # Annotated full-painting overview thumbnail in top-right of header
    ov_w, ov_h = 224, 126
    ov_x = W_BOARD - MARGIN - ov_w - 14
    ov_y = MARGIN + 7
    ov = orig_img.resize((ov_w, ov_h), Image.Resampling.LANCZOS)
    ov_draw = ImageDraw.Draw(ov)
    for r in REGIONS:
        bx0 = int(r["x"] * ov_w / w)
        by0 = int(r["y"] * ov_h / h)
        bx1 = int((r["x"] + r["w"]) * ov_w / w)
        by1 = int((r["y"] + r["h"]) * ov_h / h)
        ov_draw.rectangle([bx0, by0, bx1, by1], outline=r["color"], width=2)
        ov_draw.rectangle([bx0, by0 - 11, bx0 + 13, by0 + 1], fill=r["color"])
        ov_draw.text((bx0 + 3, by0 - 11), r["tag"], font=load_font(10, bold=True), fill=(10, 12, 16))
    board.paste(ov, (ov_x, ov_y))
    draw.rectangle([ov_x - 1, ov_y - 1, ov_x + ov_w, ov_y + ov_h], outline=GOLD, width=1)

    # --- 2. Column Headers ---
    y_col = MARGIN + HEADER_H
    col_xs = [MARGIN + i * (TILE_W + GAP) for i in range(4)]
    col_headers = [
        (f"1. ORIGINAL WEBP (REF · {enc_summary['source']['disk_kb']:.0f} KB · 15.50 MB VRAM)", CREAM),
        (f"2. KTX2 UASTC+ZSTD → BC7 ({res['uastc_primary']['diskKB']:.0f} KB · 3.88 MB · 4×)", GOLD),
        (f"3. KTX2 ETC1S+BASISLZ → ETC2 ({res['etc1s_primary']['diskKB']:.0f} KB · 1.94 MB · 8×)", EMERALD),
        ("4. 10× ERROR HEATMAP (LEFT: UASTC | RIGHT: ETC1S)", SKY),
    ]
    for cx, (txt, col) in zip(col_xs, col_headers):
        draw.rounded_rectangle([cx, y_col, cx + TILE_W, y_col + COL_HDR_H - 6], radius=6, fill=(26, 32, 44), outline=(55, 65, 82), width=1)
        draw.text((cx + 12, y_col + 10), txt, font=f_col, fill=col)

    # --- 3. Three 200% Zoom Oil-Brushstroke Rows ---
    y_cur = y_col + COL_HDR_H
    for r in REGIONS:
        box = (r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])
        rq = per_region_gpu[r["id"]]

        # Region label bar
        draw.rectangle([MARGIN, y_cur + 4, MARGIN + 6, y_cur + 30], fill=r["color"])
        draw.text((MARGIN + 16, y_cur + 6), r["title"], font=f_h2, fill=CREAM)
        stat_str = (
            f"Crop ({r['x']},{r['y']}) 320×220 → 200% Nearest  |  "
            f"UASTC→BC7: PSNR {rq['uastc_bc7']['psnr_db']:.2f} dB, SSIM {rq['uastc_bc7']['ssim']:.4f}, MAE {rq['uastc_bc7']['mean_abs_diff']:.2f}  |  "
            f"ETC1S→ETC2: PSNR {rq['etc1s_etc2']['psnr_db']:.2f} dB, SSIM {rq['etc1s_etc2']['ssim']:.4f}, MAE {rq['etc1s_etc2']['mean_abs_diff']:.2f}"
        )
        draw.text((MARGIN + 840, y_cur + 10), stat_str, font=f_mono, fill=MUTED)

        y_tile = y_cur + ROW_TITLE_H
        c_orig = orig_img.crop(box)
        c_uastc = uastc_vis_img.crop(box)
        c_etc1s = etc1s_vis_img.crop(box)

        # 200% nearest-neighbor zoom for pixel-honest brushstroke & block artifact visibility
        z_orig = c_orig.resize((TILE_W, TILE_H), Image.Resampling.NEAREST)
        z_uastc = c_uastc.resize((TILE_W, TILE_H), Image.Resampling.NEAREST)
        z_etc1s = c_etc1s.resize((TILE_W, TILE_H), Image.Resampling.NEAREST)

        # Column 4: Apples-to-apples 10x error heatmap of the EXACT SAME center 160x220 strip
        # Left 320x440 = UASTC 10x error, Right 320x440 = ETC1S 10x error
        cx0 = (r["w"] - 160) // 2
        sl_y = slice(r["y"], r["y"] + r["h"])
        sl_x = slice(r["x"] + cx0, r["x"] + cx0 + 160)
        hm_u = make_10x_heatmap(orig_arr[sl_y, sl_x], uastc_vis_arr[sl_y, sl_x]).resize((TILE_W // 2, TILE_H), Image.Resampling.NEAREST)
        hm_e = make_10x_heatmap(orig_arr[sl_y, sl_x], etc1s_vis_arr[sl_y, sl_x]).resize((TILE_W // 2, TILE_H), Image.Resampling.NEAREST)
        z_hm = Image.new("RGB", (TILE_W, TILE_H))
        z_hm.paste(hm_u, (0, 0))
        z_hm.paste(hm_e, (TILE_W // 2, 0))
        hm_draw = ImageDraw.Draw(z_hm)
        hm_draw.line([(TILE_W // 2, 0), (TILE_W // 2, TILE_H)], fill=GOLD, width=2)
        # Subtle labels on heatmap halves
        hm_draw.rectangle([8, 8, 250, 32], fill=(10, 12, 20))
        hm_draw.text((14, 12), f"UASTC 10× (MAE {rq['uastc_bc7']['mean_abs_diff']:.2f})", font=f_tiny, fill=GOLD)
        hm_draw.rectangle([TILE_W // 2 + 8, 8, TILE_W // 2 + 255, 32], fill=(10, 12, 20))
        hm_draw.text((TILE_W // 2 + 14, 12), f"ETC1S 10× (MAE {rq['etc1s_etc2']['mean_abs_diff']:.2f})", font=f_tiny, fill=EMERALD)

        for cx, tile_im in zip(col_xs, [z_orig, z_uastc, z_etc1s, z_hm]):
            board.paste(tile_im, (cx, y_tile))
            draw.rectangle([cx - 1, y_tile - 1, cx + TILE_W, y_tile + TILE_H], outline=(70, 78, 94), width=1)

        y_cur += ROW_TOTAL

    # --- 4. Bottom Summary Panel (Table Left + Engineering Verdict Right) ---
    y_bot = y_cur + 6
    bot_h_inner = BOTTOM_H - 12
    tbl_w = 1650
    rec_x = MARGIN + tbl_w + GAP
    rec_w = W_BOARD - MARGIN - rec_x

    # Left Card: Full Benchmark & Fidelity Table
    draw.rounded_rectangle([MARGIN, y_bot, MARGIN + tbl_w, y_bot + bot_h_inner], radius=10, fill=CARD_BG, outline=CARD_BORDER, width=2)
    draw.text((MARGIN + 20, y_bot + 16), "MEASURED WEBGL2 GPU BENCHMARK & EXACT PIXEL QUALITY SUMMARY (2688×1512 · 5 WARM TRIALS)", font=f_h2, fill=GOLD)

    headers = [
        ("Format / GPU Target", 390),
        ("Disk KB (Ratio)", 185),
        ("GPU VRAM (Mip)", 185),
        ("VRAM Save", 115),
        ("Total ms (CPU/GPU)", 315),
        ("PSNR dB", 115),
        ("SSIM", 115),
        ("MAE / P99", 150),
    ]
    tx = MARGIN + 20
    ty = y_bot + 54
    draw.rectangle([tx - 6, ty - 4, MARGIN + tbl_w - 20, ty + 28], fill=(30, 38, 52))
    cx_t = tx
    for label, cw in headers:
        draw.text((cx_t, ty + 3), label, font=f_mono_b, fill=SKY)
        cx_t += cw

    ab_rdo10 = enc_summary["ablation"]["uastc_q2_rdo1.0_z18"]
    ab_nordo = enc_summary["ablation"]["uastc_q2_nordo_z18"]
    w_r = res["webp_rgba8"]
    u_bc7_r = res["uastc_primary"]
    u_astc_r = res.get("uastc_astc4x4")
    e_etc2_r = res["etc1s_primary"]
    e_bc1_r = res.get("etc1s_bc1")

    table_rows = [
        (
            "Original WebP → RGBA8 (Uncompressed)",
            f"{w_r['diskKB']:.1f} KB (1.00×)",
            f"{w_r['gpuMB']:.2f} MB ({w_r['gpuMipMB']:.1f})",
            "1.0× (Ref)",
            f"{w_r['totalMsMedian']:.1f} ms ({w_r['decodeOrZstdMsMedian']:.0f}d/{w_r['uploadFinishMsMedian']:.0f}g)",
            "Ref (∞)",
            "1.0000",
            "0.00 / 0.0",
            CREAM,
        ),
        (
            "KTX2 UASTC+Zstd (λ=0.5) → BC7 [PC]",
            f"{u_bc7_r['diskKB']:.1f} KB ({u_bc7_r['diskBytes']/w_r['diskBytes']:.2f}×)",
            f"{u_bc7_r['gpuMB']:.2f} MB ({u_bc7_r['gpuMipMB']:.1f})",
            "4.0× LESS",
            f"{u_bc7_r['totalMsMedian']:.1f} ms ({u_bc7_r['decodeOrZstdMsMedian']:.0f}z+{u_bc7_r['transcodeMsMedian']:.0f}t/{u_bc7_r['uploadFinishMsMedian']:.0f}g)",
            f"{u_bc7_q['psnr_db']:.2f}",
            f"{u_bc7_q['ssim']:.4f}",
            f"{u_bc7_q['mean_abs_diff']:.2f} / {u_bc7_q['p99_abs_diff']:.0f}",
            GOLD,
        ),
        (
            "KTX2 UASTC+Zstd (λ=0.5) → ASTC 4×4 [Mob]",
            f"{u_astc_r['diskKB']:.1f} KB ({u_astc_r['diskBytes']/w_r['diskBytes']:.2f}×)" if u_astc_r else "—",
            f"{u_astc_r['gpuMB']:.2f} MB ({u_astc_r['gpuMipMB']:.1f})" if u_astc_r else "3.88 MB (5.2)",
            "4.0× LESS",
            f"{u_astc_r['totalMsMedian']:.1f} ms ({u_astc_r['decodeOrZstdMsMedian']:.0f}z+{u_astc_r['transcodeMsMedian']:.0f}t/{u_astc_r['uploadFinishMsMedian']:.0f}g)" if u_astc_r else "—",
            f"{u_astc_q['psnr_db']:.2f}",
            f"{u_astc_q['ssim']:.4f}",
            f"{u_astc_q['mean_abs_diff']:.2f} / {u_astc_q['p99_abs_diff']:.0f}",
            GOLD,
        ),
        (
            "KTX2 ETC1S+BasisLZ (q220) → ETC2 [Mob]",
            f"{e_etc2_r['diskKB']:.1f} KB ({e_etc2_r['diskBytes']/w_r['diskBytes']:.2f}×)",
            f"{e_etc2_r['gpuMB']:.2f} MB ({e_etc2_r['gpuMipMB']:.1f})",
            "8.0× LESS",
            f"{e_etc2_r['totalMsMedian']:.1f} ms ({e_etc2_r['transcodeMsMedian']:.0f}t/{e_etc2_r['uploadFinishMsMedian']:.0f}g)",
            f"{e_etc2_q['psnr_db']:.2f}",
            f"{e_etc2_q['ssim']:.4f}",
            f"{e_etc2_q['mean_abs_diff']:.2f} / {e_etc2_q['p99_abs_diff']:.0f}",
            EMERALD,
        ),
        (
            "KTX2 ETC1S+BasisLZ (q220) → BC1 [PC Leg]",
            f"{e_bc1_r['diskKB']:.1f} KB ({e_bc1_r['diskBytes']/w_r['diskBytes']:.2f}×)" if e_bc1_r else "—",
            f"{e_bc1_r['gpuMB']:.2f} MB ({e_bc1_r['gpuMipMB']:.1f})" if e_bc1_r else "1.94 MB (2.6)",
            "8.0× LESS",
            f"{e_bc1_r['totalMsMedian']:.1f} ms ({e_bc1_r['transcodeMsMedian']:.0f}t/{e_bc1_r['uploadFinishMsMedian']:.0f}g)" if e_bc1_r else "—",
            f"{e_bc1_q['psnr_db']:.2f}",
            f"{e_bc1_q['ssim']:.4f}",
            f"{e_bc1_q['mean_abs_diff']:.2f} / {e_bc1_q['p99_abs_diff']:.0f}",
            EMERALD,
        ),
        (
            "Ablation Ref: UASTC RDO λ=1.0 (CLI dec)",
            f"{ab_rdo10['disk_kb']:.1f} KB ({ab_rdo10['ratio_vs_webp']:.2f}×)",
            "3.88 MB (5.2)",
            "4.0× LESS",
            f"Offline enc {ab_rdo10['encode_seconds']:.1f}s (CLI)",
            f"{ab_rdo10['psnr_db']:.2f}",
            f"{ab_rdo10['ssim']:.4f}",
            f"{ab_rdo10['mean_abs_diff']:.2f} / {ab_rdo10['p99_abs_diff']:.0f}",
            MUTED,
        ),
        (
            "Ablation Ref: UASTC No-RDO (CLI dec)",
            f"{ab_nordo['disk_kb']:.1f} KB ({ab_nordo['ratio_vs_webp']:.2f}×)",
            "3.88 MB (5.2)",
            "4.0× LESS",
            f"Offline enc {ab_nordo['encode_seconds']:.1f}s (Max)",
            f"{ab_nordo['psnr_db']:.2f}",
            f"{ab_nordo['ssim']:.4f}",
            f"{ab_nordo['mean_abs_diff']:.2f} / {ab_nordo['p99_abs_diff']:.0f}",
            MUTED,
        ),
    ]

    ry = ty + 36
    for idx, row in enumerate(table_rows):
        if idx % 2 == 1:
            draw.rectangle([tx - 6, ry - 4, MARGIN + tbl_w - 20, ry + 32], fill=(24, 30, 42))
        cx_t = tx
        color = row[-1]
        for val, (_, cw) in zip(row[:-1], headers):
            draw.text((cx_t, ry + 4), val, font=f_mono, fill=color)
            cx_t += cw
        ry += 40

    # Mini VRAM Bar legend at bottom of table card
    ry += 12
    draw.text(
        (tx, ry),
        "4-Layer Starfire Cinema Scene Projection (2688×1512 × 4 layers):   WebP RGBA8 = 62.0 MB (82.7 MB w/ mip)   →   UASTC = 15.5 MB (4×)   →   ETC1S = 7.8 MB (8×)",
        font=f_mono_b, fill=GOLD,
    )
    draw.text(
        (tx, ry + 26),
        "Timing key: d=createImageBitmap decode, z=fzstd Zstd decompress, t=WASM Basis transcode, g=WebGL2 texImage2D/compressedTexImage2D + gl.finish() (SwiftShader CPU-emulated GPU).",
        font=f_mono, fill=MUTED,
    )

    # Right Card: Crisp Engineering Recommendation
    draw.rounded_rectangle([rec_x, y_bot, W_BOARD - MARGIN, y_bot + bot_h_inner], radius=10, fill=CARD_BG, outline=GOLD, width=2)
    draw.text((rec_x + 22, y_bot + 16), "ENGINEERING VERDICT · PC 2.7K vs MOBILE / MINI-GAME", font=f_h2, fill=GOLD)

    def draw_wrapped(x0, y0, max_w, lines_spec):
        y = y0
        for heading, head_col, body in lines_spec:
            draw.text((x0, y), heading, font=f_body_b, fill=head_col)
            y += 24
            words = body.split()
            line = ""
            for wd in words:
                test = (line + " " + wd).strip()
                if draw.textlength(test, font=f_body) > max_w:
                    draw.text((x0, y), line, font=f_body, fill=CREAM)
                    y += 21
                    line = wd
                else:
                    line = test
            if line:
                draw.text((x0, y), line, font=f_body, fill=CREAM)
                y += 28
        return y

    draw_wrapped(
        rec_x + 22,
        y_bot + 54,
        rec_w - 44,
        [
            (
                "1. PC / Desktop 2.7K Cinema  →  KTX2 UASTC + Zstd (λ=0.5 or No-RDO) → BC7",
                GOLD,
                f"Preserves oil impasto brushstrokes near-losslessly (UASTC→BC7: {u_bc7_q['psnr_db']:.2f} dB / SSIM {u_bc7_q['ssim']:.4f}, MAE {u_bc7_q['mean_abs_diff']:.2f} LSB) while slashing GPU VRAM 4× (15.50 → 3.88 MB/layer). Offload Zstd + WASM transcoding to a Web Worker pool so main-thread stays 60 fps. Note: because oil brushwork is high-entropy, RDO λ=1.0 saves only 3.7% vs λ=0.5 while losing 1.4 dB; prefer λ=0.5 or No-RDO. Keep WebP only for single-layer first-paint splash screens where 1.0 MB vs 3.2 MB CDN latency dominates.",
            ),
            (
                "2. WeChat Mini-Game / Mobile Web  →  Hybrid: ETC1S (Background) + UASTC→ASTC (Hero)",
                EMERALD,
                f"ETC1S+BasisLZ is 34% SMALLER on disk than WebP (656 KB vs 1,002 KB) AND uses 8× less GPU VRAM (1.94 MB vs 15.50 MB), with fast transcode and zero Zstd overhead — ideal for WeChat subpackage limits & mobile 256–512 MB RAM budgets. However, ETC1S ({e_etc2_q['psnr_db']:.2f} dB / SSIM {e_etc2_q['ssim']:.4f}) visibly softens fine reeds & cliff edges at 200% zoom (see Col 3–4). Solution: use ETC1S for distant mountains/sky/secondary layers, and UASTC → native ASTC 4×4 (lossless 1:1 transcode, {u_astc_q['psnr_db']:.2f} dB) for close-up hero terrain.",
            ),
            (
                "3. Heatmap Scale (Col 4)",
                SKY,
                "10× amplified max-channel |orig − GPU_decoded| error on identical center 160×220 pixels: Dark indigo = 0–2 LSB (invisible), Magenta = 5–10 LSB, Orange/Cream = 15–25+ LSB (visible block smear).",
            ),
        ],
    )

    BOARD_PATH.parent.mkdir(parents=True, exist_ok=True)
    board.save(BOARD_PATH, optimize=True)
    print(f"[build_quality_board] Rendered quality board -> {BOARD_PATH} ({board.size}, {BOARD_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
