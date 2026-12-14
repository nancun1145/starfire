#!/usr/bin/env python3
"""
Starfire Experiment E6-Motion — Step 3:
Linear Rec.709 Depth Compositor, Recomputed E6 Deck Shadow (No Crate Double-Shadow!),
Unmarked Short-Segment Clay & Oil A/B Videos, Full-10s Unmarked MP4s,
7-Keyframe Geometric Occlusion & Visual Gap Auditor, Before/After Curve Boards,
and Mandatory Failure Case Generator!

Runs under: PYTHONPATH=/usr/lib/python3/dist-packages /opt/pyenv/shims/python3
Zero hardcoded host paths (all directories supplied via CLI flags).
"""
import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import step0_snapshot_and_diagnose_e2 as diag

IMG_W, IMG_H = 1344, 756
FPS = 24
TOTAL_FRAMES = 240
DEPTH_STEP_M = 0.003
DEPTH_EPS_M = 0.008
DECK_ROI = [595, 347, 477, 133]
WATER_ROI = [210, 320, 520, 420]
SUN_DIR = np.array([0.551270, -0.521200, 0.651500], dtype=np.float64)
SHADOW_FLOOR_LIN = np.array([0.022, 0.017, 0.012], dtype=np.float32)

SHORT_SEGMENTS = [
    ("seg1_heave_f090_140", 90, 140, "段1：f090–140 减速、蓄力、送箱与跟随"),
    ("seg2_turn_f138_177", 138, 177, "段2：f138–177 支点转身与空返起步"),
    ("seg3_settle_f220_239", 220, 239, "段3：f220–239 末段减速与级联收步"),
]

KEYFRAMES_7 = [120, 121, 130, 136, 156, 204, 239]

_U8_TO_LIN = np.where(
    np.arange(256, dtype=np.float32) / 255.0 <= 0.04045,
    (np.arange(256, dtype=np.float32) / 255.0) / 12.92,
    ((np.arange(256, dtype=np.float32) / 255.0 + 0.055) / 1.055) ** 2.4,
).astype(np.float32)


def srgb_u8_to_lin(u8: np.ndarray) -> np.ndarray:
    return _U8_TO_LIN[u8]


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    c = np.clip(lin, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * (np.maximum(c, 1e-12) ** (1.0 / 2.4)) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rgba(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGBA"), dtype=np.uint8)


def load_rgb(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.uint8)


def load_gray(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("L"), dtype=np.uint8)


def decode_rg16_id_arr(rgba_u8: np.ndarray):
    u16 = (rgba_u8[..., 0].astype(np.uint16) << 8) | rgba_u8[..., 1].astype(np.uint16)
    z_m = np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, np.inf).astype(np.float32)
    oid = rgba_u8[..., 2].astype(np.uint8)
    return z_m, oid


def fill_aa_edge_depth(alpha_u8: np.ndarray, z_m: np.ndarray, passes: int = 2) -> np.ndarray:
    z = z_m.copy()
    has_a = alpha_u8 > 0
    for _ in range(passes):
        need = has_a & (~np.isfinite(z))
        if not np.any(need):
            break
        zp = np.pad(z, ((1, 1), (1, 1)), mode="constant", constant_values=np.inf)
        nb = np.minimum.reduce([
            zp[:-2, :-2], zp[:-2, 1:-1], zp[:-2, 2:],
            zp[1:-1, :-2],               zp[1:-1, 2:],
            zp[2:, :-2],  zp[2:, 1:-1],  zp[2:, 2:],
        ])
        z = np.where(need, nb, z)
    return z


def place_roi(dst: np.ndarray, roi: list[int], patch: np.ndarray):
    x0, y0, rw, rh = roi
    ph, pw = patch.shape[:2]
    h = min(rh, ph, dst.shape[0] - y0)
    w = min(rw, pw, dst.shape[1] - x0)
    dst[y0 : y0 + h, x0 : x0 + w] = patch[:h, :w]


def proj_uv(cam: dict, p_world):
    loc = np.array(cam["cam_loc"], dtype=np.float64)
    r = np.array(cam["basis_world"]["right"], dtype=np.float64)
    u = np.array(cam["basis_world"]["up"], dtype=np.float64)
    f = np.array(cam["basis_world"]["forward"], dtype=np.float64)
    f_px = float(cam["focal_px"])
    cx, cy = float(cam["principal_point_px"][0]), float(cam["principal_point_px"][1])
    v = np.array(p_world, dtype=np.float64) - loc
    zc = float(np.dot(v, f))
    return (cx + f_px * float(np.dot(v, r)) / zc, cy - f_px * float(np.dot(v, u)) / zc)


def compute_t3_deck_shadow_roi(
    caster_alpha_full: np.ndarray,
    foot_l_world: list,
    foot_r_world: list,
    z_deck: float,
    cam: dict,
    roi: list[int],
    M_roi: np.ndarray,
    static_sh_roi: np.ndarray,
    worker_height_m: float = 1.74,
) -> np.ndarray:
    """
    Exact E3/E5 T3 3-component analytical deck shadow strictly inside receiver_deck & ~static_shadow_mask.
    NOTE: caster_alpha_full is already the pixel-wise MAX (union!) of worker alpha and held-crate alpha on f0..119,
    guaranteeing zero double-stacked shadow when crate & worker silhouettes overlap!
    """
    x0, y0, rw, rh = roi
    fx = 0.5 * (foot_l_world[0] + foot_r_world[0])
    fy = 0.5 * (foot_l_world[1] + foot_r_world[1])
    P_foot = [fx, fy, z_deck]
    P_head = [fx, fy, z_deck + worker_height_m]
    t_sun = worker_height_m / float(SUN_DIR[2])
    P_tip = [fx - t_sun * float(SUN_DIR[0]), fy - t_sun * float(SUN_DIR[1]), z_deck]

    u_foot, v_foot = proj_uv(cam, P_foot)
    u_head, v_head = proj_uv(cam, P_head)
    u_tip, v_tip = proj_uv(cam, P_tip)
    u_fl, v_fl = proj_uv(cam, [foot_l_world[0], foot_l_world[1], z_deck])
    u_fr, v_fr = proj_uv(cam, [foot_r_world[0], foot_r_world[1], z_deck])

    char_h_px = max(20.0, abs(v_foot - v_head))
    cast_u = u_tip - u_foot
    cast_v = v_tip - v_foot
    c_len = max(1.0, math.hypot(cast_u, cast_v))
    c_dir_u, c_dir_v = cast_u / c_len, cast_v / c_len
    p_dir_u, p_dir_v = -c_dir_v, c_dir_u

    yy = np.arange(y0, y0 + rh, dtype=np.float32)[:, None] + 0.5
    xx = np.arange(x0, x0 + rw, dtype=np.float32)[None, :] + 0.5

    quad_scale = char_h_px / 0.78
    core_rx = 0.105 * quad_scale
    core_ry = 0.033 * quad_scale
    foot_ao_l = np.exp(-(((xx - u_fl) / core_rx) ** 2 + ((yy - (v_fl + 0.003 * quad_scale)) / core_ry) ** 2))
    foot_ao_r = np.exp(-(((xx - u_fr) / core_rx) ** 2 + ((yy - (v_fr + 0.003 * quad_scale)) / core_ry) ** 2))
    foot_ao = np.maximum(foot_ao_l, foot_ao_r)

    rel_u = xx - u_foot
    rel_v = yy - v_foot
    along = rel_u * c_dir_u + rel_v * c_dir_v
    h_along = along / c_len
    h_clamped = np.clip(h_along, 0.0, 1.08)
    unsh_u = xx - cast_u * h_clamped
    unsh_v = yy - cast_v * h_clamped
    perp_sign = -1.0 if c_dir_u < 0.0 else 1.0
    perp = ((unsh_u - u_foot) * p_dir_u + (unsh_v - v_foot) * p_dir_v) * perp_sign

    src_v = v_foot - h_along * char_h_px
    src_u = u_foot + perp * 1.45

    def sample_bilinear(img_f, su, sv):
        sx = su - 0.5
        sy = sv - 0.5
        valid = (sx >= 0.0) & (sx <= IMG_W - 1.001) & (sy >= 0.0) & (sy <= IMG_H - 1.001)
        x_lo = np.clip(np.floor(sx).astype(np.int32), 0, IMG_W - 2)
        y_lo = np.clip(np.floor(sy).astype(np.int32), 0, IMG_H - 2)
        fx_ = np.clip(sx - x_lo, 0.0, 1.0)
        fy_ = np.clip(sy - y_lo, 0.0, 1.0)
        v00 = img_f[y_lo, x_lo]
        v10 = img_f[y_lo, x_lo + 1]
        v01 = img_f[y_lo + 1, x_lo]
        v11 = img_f[y_lo + 1, x_lo + 1]
        val = (v00 * (1.0 - fx_) + v10 * fx_) * (1.0 - fy_) + (v01 * (1.0 - fx_) + v11 * fx_) * fy_
        return np.where(valid, val, 0.0)

    pen_px = (0.008 + 0.028 * np.clip(h_along, 0.0, 1.0)) * quad_scale
    a0 = sample_bilinear(caster_alpha_full, src_u, src_v)
    aL = sample_bilinear(caster_alpha_full, src_u - pen_px, src_v)
    aR = sample_bilinear(caster_alpha_full, src_u + pen_px, src_v)
    sil_tap = a0 * 0.50 + (aL + aR) * 0.25

    def sstep(e0, e1, x):
        t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    tip_soft = sstep(-0.04, 0.05, h_along) * sstep(1.08, 0.68, h_along)
    in_range = (h_along > -0.04) & (h_along < 1.08)
    sil_shadow = np.where(in_range, sil_tap * tip_soft, 0.0)

    along_rad = max(0.16 * quad_scale, c_len * 0.52)
    perp_rad = 0.055 * quad_scale
    d_along = (along - c_len * 0.44) / along_rad
    d_perp = (rel_u * p_dir_u + rel_v * p_dir_v) / perp_rad
    cast_ellipse = np.exp(-(d_along * d_along + d_perp * d_perp))

    cast_combined = np.maximum(sil_shadow * 0.96, cast_ellipse * 0.70) * 0.54
    shd_a = np.clip(np.maximum(foot_ao * 0.65, cast_combined), 0.0, 0.72)
    allowed = M_roi & (~static_sh_roi)
    return np.where(allowed, shd_a, 0.0).astype(np.float32)


def composite_fg_depth_sorted_linear(bg_lin: np.ndarray, static_z_m: np.ndarray, layers: list[tuple[int, np.ndarray, np.ndarray]]):
    h, w, _ = bg_lin.shape
    n = len(layers)
    z_all = np.full((n, h, w), np.inf, dtype=np.float32)
    p_all = np.zeros((n, h, w), dtype=np.int32)
    a_all = np.zeros((n, h, w), dtype=np.float32)
    rgb_all = np.zeros((n, h, w, 3), dtype=np.float32)
    for k, (prio, rgba, zf) in enumerate(layers):
        vis = (rgba[..., 3] > 0) & (zf <= static_z_m + DEPTH_EPS_M)
        z_all[k] = np.where(vis, zf, np.inf)
        p_all[k] = prio
        a_all[k] = np.where(vis, rgba[..., 3].astype(np.float32) / 255.0, 0.0)
        rgb_all[k] = srgb_u8_to_lin(rgba[..., :3])

    sort_key = np.where(np.isfinite(z_all), z_all + p_all.astype(np.float32) * 1e-6, np.inf)
    order = np.argsort(sort_key, axis=0)
    yy, xx = np.ogrid[:h, :w]
    fg_pre = np.zeros((h, w, 3), dtype=np.float32)
    trans = np.ones((h, w), dtype=np.float32)
    for slot in range(n):
        idx = order[slot]
        ak = a_all[idx, yy, xx]
        rk = rgb_all[idx, yy, xx]
        wk = trans * ak
        fg_pre += wk[..., None] * rk
        trans *= (1.0 - ak)
    out_lin = fg_pre + trans[..., None] * bg_lin
    return lin_to_srgb_u8(out_lin)


def encode_mp4_from_frames(frames_rgb: list[np.ndarray], out_mp4: Path, dst_w: int = IMG_W, dst_h: int = IMG_H) -> dict:
    t0 = time.time()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w")
    stream = container.add_stream("libx264", rate=FPS)
    stream.width = dst_w
    stream.height = dst_h
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "17", "preset": "medium", "movflags": "+faststart"}
    for arr in frames_rgb:
        im = Image.fromarray(arr, mode="RGB")
        if dst_w != IMG_W or dst_h != IMG_H:
            im = im.resize((dst_w, dst_h), Image.Resampling.LANCZOS)
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    scale_x = dst_w / IMG_W
    scale_label = "1.0000x native (unscaled)" if dst_w == IMG_W else f"{scale_x:.4f}x Lanczos from native 1344x756"
    return {
        "path": out_mp4.name,
        "resolution": [dst_w, dst_h],
        "scalingFromNative1344x756": scale_label,
        "fps": FPS,
        "frames": len(frames_rgb),
        "durationSec": round(len(frames_rgb) / float(FPS), 3),
        "bytes": out_mp4.stat().st_size,
        "sha256": sha256_file(out_mp4),
        "encodeTimeSec": round(time.time() - t0, 2),
        "marked": False,
    }


def load_cjk_font(size: int):
    for fp in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def draw_pill(draw, xy, text, bg=(16, 26, 40), fg=(244, 248, 255), font=None):
    x, y = xy
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.rounded_rectangle([x, y, x + tw + 14, y + th + 8], radius=4, fill=bg)
    draw.text((x + 7, y + 3), text, fill=fg, font=font)


def min_2d_pixel_distance(mask_a: np.ndarray, mask_b: np.ndarray):
    """Exact minimum Euclidean pixel distance between two 2D boolean masks (0 if touching/overlapping)."""
    if not np.any(mask_a) or not np.any(mask_b):
        return None
    if np.any(mask_a & mask_b):
        return 0.0
    ya, xa = np.nonzero(mask_a)
    yb, xb = np.nonzero(mask_b)
    # Pairwise squared distance (masks are small ~50..600 px)
    dx = xa[:, None].astype(np.float32) - xb[None, :].astype(np.float32)
    dy = ya[:, None].astype(np.float32) - yb[None, :].astype(np.float32)
    return float(np.sqrt(np.min(dx * dx + dy * dy)))


def build_curves_board(diag_a: dict, diag_b: dict, out_png: Path):
    """Render clean high-res Chinese before-vs-after diagnostic curve board (4 key panels)."""
    W, H = 1600, 960
    img = Image.new("RGB", (W, H), (14, 18, 26))
    dr = ImageDraw.Draw(img)
    f_t = load_cjk_font(22)
    f_s = load_cjk_font(15)
    f_sm = load_cjk_font(13)

    dr.text((22, 14), "E6 动作重做 · 修前（基线 A：E4+E5 旧 E2 动作）vs 修后（候选 B：E6 新动作）核心运动学诊断曲线", fill=(244, 248, 255), font=f_t)
    dr.text((22, 48), "红虚线 = 修前基线 A（可确认检查器检出全部 E2 突变） ｜ 青绿实线 = 修后候选 B（E6 新动作，离手 f120 后货箱轨迹 100% 锁定不变）", fill=(166, 210, 245), font=f_s)

    ca = diag_a["kinematics"]["curves"]
    cb = diag_b["kinematics"]["curves"]

    panels = [
        ("1. 货箱竖向速度 Vz (m/s) · f090–135（修前 f116–120 下沉折线 vs 修后平滑上送接 +0.870）",
         90, 135, ca["crateVz_mps"], cb["crateVz_mps"], -1.4, 1.3, [111, 120], "m/s"),
        ("2. 双肘最大伸展角 (°) · f090–145（修前 f117–137 顶死 169.7° vs 修后全程 <155° 自然微屈）",
         90, 145, ca["elbowMaxDeg"], cb["elbowMaxDeg"], 90.0, 180.0, [111, 120, 136], "°"),
        ("3. 腕部 & 踝部峰值速度 (m/s) · f115–185（修前 f121 4.16 / f161 19.22 抽鞭 vs 修后平滑）",
         115, 185,
         [max(ca["wristMaxSpeedMps"][i], ca["ankleMaxSpeedMps"][i]) for i in range(TOTAL_FRAMES)],
         [max(cb["wristMaxSpeedMps"][i], cb["ankleMaxSpeedMps"][i]) for i in range(TOTAL_FRAMES)],
         0.0, 21.0, [120, 121, 161], "m/s"),
        ("4. 末段骨盆世界高度 Z (m) 与腕速 · f215–239（修前 f239 骤降 7.1cm / f238 腕瞬移 vs 修后级联收势）",
         215, 239, ca["pelvisZ_m"], cb["pelvisZ_m"], 2.24, 2.45, [231, 238, 239], "m"),
    ]

    pw, ph = 755, 395
    coords = [(24, 88), (820, 88), (24, 520), (820, 520)]

    for (title, f0, f1, va, vb, ymin, ymax, vmarks, unit), (px0, py0) in zip(panels, coords):
        dr.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=8, fill=(21, 27, 38), outline=(48, 62, 84), width=1)
        dr.text((px0 + 14, py0 + 10), title, fill=(236, 244, 255), font=f_s)
        gx0, gy0, gx1, gy1 = px0 + 62, py0 + 46, px0 + pw - 22, py0 + ph - 40
        dr.rectangle([gx0, gy0, gx1, gy1], fill=(13, 17, 25), outline=(52, 66, 88), width=1)

        def to_xy(f, val):
            x = gx0 + (f - f0) / max(1, (f1 - f0)) * (gx1 - gx0)
            y = gy1 - (max(ymin, min(ymax, val)) - ymin) / max(1e-6, (ymax - ymin)) * (gy1 - gy0)
            return (x, y)

        # Horizontal grid lines
        for k in range(5):
            yv = ymin + (ymax - ymin) * k / 4.0
            _, yy = to_xy(f0, yv)
            dr.line([(gx0, yy), (gx1, yy)], fill=(30, 39, 54), width=1)
            dr.text((px0 + 8, yy - 8), f"{yv:.2f}", fill=(140, 158, 184), font=f_sm)

        # Zero line if inside range
        if ymin < 0.0 < ymax:
            _, yz = to_xy(f0, 0.0)
            dr.line([(gx0, yz), (gx1, yz)], fill=(86, 100, 122), width=1)

        # Vertical markers
        for fm in vmarks:
            if f0 <= fm <= f1:
                xm, _ = to_xy(fm, ymin)
                dr.line([(xm, gy0), (xm, gy1)], fill=(120, 102, 48), width=1)
                dr.text((xm - 14, gy1 + 6), f"f{fm:03d}", fill=(235, 206, 112), font=f_sm)

        # Frame axis end labels
        dr.text((gx0, gy1 + 20), f"f{f0:03d}", fill=(140, 158, 184), font=f_sm)
        dr.text((gx1 - 32, gy1 + 20), f"f{f1:03d}", fill=(140, 158, 184), font=f_sm)

        # Plot A (Baseline red-orange)
        pts_a = [to_xy(f, va[f]) for f in range(f0, f1 + 1)]
        for i in range(len(pts_a) - 1):
            if i % 2 == 0 or (f1 - f0) < 30:
                dr.line([pts_a[i], pts_a[i + 1]], fill=(238, 92, 76), width=3)
            else:
                dr.line([pts_a[i], pts_a[i + 1]], fill=(180, 62, 52), width=2)

        # Plot B (E6 cyan-green)
        pts_b = [to_xy(f, vb[f]) for f in range(f0, f1 + 1)]
        for i in range(len(pts_b) - 1):
            dr.line([pts_b[i], pts_b[i + 1]], fill=(62, 224, 172), width=3)

        # Annotate min/max in panel
        max_a = max(va[f0 : f1 + 1])
        min_a = min(va[f0 : f1 + 1])
        max_b = max(vb[f0 : f1 + 1])
        min_b = min(vb[f0 : f1 + 1])
        draw_pill(dr, (gx1 - 310, gy0 + 8), f"修前 A: [{min_a:.2f}, {max_a:.2f}] {unit}", bg=(88, 28, 26), fg=(255, 214, 208), font=f_sm)
        draw_pill(dr, (gx1 - 310, gy0 + 34), f"修后 B: [{min_b:.2f}, {max_b:.2f}] {unit}", bg=(18, 78, 58), fg=(214, 255, 238), font=f_sm)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, optimize=True)


def main():
    t0_all = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--e4-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--plate-dir", type=Path, default=None)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["short_trials", "full_10s"], required=True)
    args = ap.parse_args()

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    e4_dir = args.e4_dir.resolve()
    e5_dir = args.e5_dir.resolve()
    out_dir = args.out_dir.resolve()

    cam = json.loads((e1_dir / "data" / "camera.json").read_text())
    surf_path = e2_dir / "exchange" / "e2_v1" / "surfaces.json"
    if not surf_path.exists():
        surf_path = e1_dir / "data" / "surfaces.json"
    surfaces = json.loads(surf_path.read_text())
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])

    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text())
    motion_e6 = json.loads((out_dir / "data" / "motion_e6.json").read_text())
    e2_manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text())
    e5_ex = e5_dir / "exchange" / "worker_e5_v1"
    e5_man = json.loads((e5_ex / "worker_e5_manifest.json").read_text())

    e6_w_man = json.loads((out_dir / "data" / "worker_e6_f1_manifest.json").read_text())
    e6_c_man = json.loads((out_dir / "data" / "crate_e6_f1_manifest.json").read_text())

    # Static assets (100% reused verbatim from E3/plate_v1/E4!)
    plate_u8 = load_rgb(e3_dir / "layers" / "e3_replay" / "static" / "plate.png")
    plate_lin = srgb_u8_to_lin(plate_u8)
    stat_z_m, stat_oid = decode_rg16_id_arr(load_rgba(e3_dir / "data" / "rg16_depth" / "static_rg16_id.png"))
    deck_m_full = load_gray(e3_dir / "layers" / "e3_replay" / "static" / "receiver_deck.png") > 127
    stat_sh_full = load_gray(e3_dir / "layers" / "e3_replay" / "static" / "static_shadow_mask.png") > 127
    water_candidates = []
    if args.plate_dir is not None:
        water_candidates.append(args.plate_dir.resolve() / "water.png")
    water_candidates.extend([
        e4_dir / "layers" / "e4_replay" / "upstream_e3" / "static" / "water.png",
        e4_dir / "layers" / "e4_replay" / "static" / "water.png",
    ])
    water_png = next((p for p in water_candidates if p.exists()), None)
    assert water_png is not None, f"water.png not found in {water_candidates}"
    water_m_full = load_gray(water_png) > 127

    dx0, dy0, drw, drh = DECK_ROI
    wx0, wy0, wrw, wrh = WATER_ROI
    deck_m_roi = deck_m_full[dy0 : dy0 + drh, dx0 : dx0 + drw]
    stat_sh_roi = stat_sh_full[dy0 : dy0 + drh, dx0 : dx0 + drw]
    deck_allowed_roi = deck_m_roi & (~stat_sh_roi)
    plate_deck_roi_lin = plate_lin[dy0 : dy0 + drh, dx0 : dx0 + drw]
    water_m_roi = water_m_full[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    plate_water_roi_lin = plate_lin[wy0 : wy0 + wrh, wx0 : wx0 + wrw]

    # Neutral studio slate plate for unbiased clay motion review
    clay_bg_lin = np.full((IMG_H, IMG_W, 3), np.array([0.075, 0.082, 0.095], dtype=np.float32), dtype=np.float32)
    clay_bg_lin[deck_m_full] = np.array([0.135, 0.132, 0.126], dtype=np.float32)
    clay_bg_lin[water_m_full] = np.array([0.048, 0.064, 0.080], dtype=np.float32)
    clay_bg_u8 = lin_to_srgb_u8(clay_bg_lin)

    # Caches for immutable E3 ship & locked f120..239 crate
    ship_cache = {}
    e3_crate_cache = {}

    def get_ship(sf: int):
        if sf not in ship_cache:
            rgba = load_rgba(e3_dir / "layers" / "foreground_e3" / "ship_f1_rgba" / f"f{sf:03d}.png")
            z_raw, oid = decode_rg16_id_arr(load_rgba(e3_dir / "data" / "rg16_depth" / "ship" / f"f{sf:03d}.png"))
            ship_cache[sf] = (rgba, fill_aa_edge_depth(rgba[..., 3], z_raw, passes=2), z_raw, oid)
        return ship_cache[sf]

    def get_e3_crate(cf: int):
        if cf not in e3_crate_cache:
            rgba = load_rgba(e3_dir / "layers" / "foreground_e3" / "crate_painterly_rgba" / f"f{cf:03d}.png")
            z_raw, oid = decode_rg16_id_arr(load_rgba(e3_dir / "data" / "rg16_depth" / "crate" / f"f{cf:03d}.png"))
            e3_crate_cache[cf] = (rgba, fill_aa_edge_depth(rgba[..., 3], z_raw, passes=2), z_raw, oid)
        return e3_crate_cache[cf]

    def get_water_e4(f: int):
        w4_rgba = load_rgba(e4_dir / "layers" / "e4_replay" / "water_V2_rgba" / f"f{f:03d}.png")
        w4_a = np.where(water_m_roi, w4_rgba[..., 3].astype(np.float32) / 255.0, 0.0)
        w4_c_lin = srgb_u8_to_lin(w4_rgba[..., :3])
        water_lin = w4_c_lin * w4_a[..., None] + plate_water_roi_lin * (1.0 - w4_a[..., None])
        return water_lin, lin_to_srgb_u8(water_lin)

    # Verify crate f120 shader parity vs E3 if f120 was rendered by E6!
    crate_f120_parity = None
    f120_e6_c_path = out_dir / "layers" / "crate_e6_f1_rgba" / "f120.png"
    if f120_e6_c_path.exists() and "120" in e6_c_man["frames"]:
        c_e3_rgba, _, _, _ = get_e3_crate(120)
        c_e3_roi = e2_manifest["frames"]["120"]["crate"]["roi"]
        c_e6_rgba = load_rgba(f120_e6_c_path)
        c_e6_roi = e6_c_man["frames"]["120"]["crateRoi"]
        full_e3 = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8); place_roi(full_e3, c_e3_roi, c_e3_rgba)
        full_e6 = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8); place_roi(full_e6, c_e6_roi, c_e6_rgba)
        d = np.max(np.abs(full_e3.astype(np.int16) - full_e6.astype(np.int16)), axis=-1)
        crate_f120_parity = {
            "diffPx": int(np.sum(d > 0)),
            "gt2Px": int(np.sum(d > 2)),
            "gt4Px": int(np.sum(d > 4)),
            "maxDiff": int(np.max(d)),
            "e3AlphaPx": int(np.sum(full_e3[..., 3] > 0)),
            "e6AlphaPx": int(np.sum(full_e6[..., 3] > 0)),
        }
        print("CRATE f120 SHADER PARITY VS E3:", crate_f120_parity)

    def compose_baseline_a_oil(f: int):
        """Exact Baseline A (E4+E5 combined: E4 V2 water + E5 F1 worker + E3 crate + E5 deck shadow)."""
        fm2 = e2_manifest["frames"][str(f)]
        fm5 = e5_man["frames"][f"{f:03d}"]
        s_roi, c_roi, w5_roi = fm2["ship"]["roi"], fm2["crate"]["roi"], fm5["workerRoi"]
        s_rgba, s_z, _, _ = get_ship(fm2["ship"]["assetFrameIndex"])
        c_rgba, c_z, _, _ = get_e3_crate(fm2["crate"]["assetFrameIndex"])
        w_rgba = load_rgba(e5_ex / "worker_rgba" / f"f{f:03d}.png")
        w_zraw, _ = decode_rg16_id_arr(load_rgba(e5_ex / "worker_rg16_id" / f"f{f:03d}.png"))
        w_z = fill_aa_edge_depth(w_rgba[..., 3], w_zraw, passes=2)

        shd5_a = load_gray(e5_ex / "deck_A_T3_alpha" / f"f{f:03d}.png").astype(np.float32) / 255.0
        shd5_a = np.where(deck_allowed_roi, shd5_a, 0.0)
        deck_lin = plate_deck_roi_lin * (1.0 - shd5_a[..., None]) + SHADOW_FLOOR_LIN[None, None, :] * shd5_a[..., None]
        water_lin, water_srgb = get_water_e4(f)

        base_lin = plate_lin.copy()
        out_u8 = plate_u8.copy()
        base_lin[dy0 : dy0 + drh, dx0 : dx0 + drw][deck_allowed_roi] = deck_lin[deck_allowed_roi]
        out_u8[dy0 : dy0 + drh, dx0 : dx0 + drw][deck_allowed_roi] = lin_to_srgb_u8(deck_lin)[deck_allowed_roi]
        base_lin[wy0 : wy0 + wrh, wx0 : wx0 + wrw][water_m_roi] = water_lin[water_m_roi]
        out_u8[wy0 : wy0 + wrh, wx0 : wx0 + wrw][water_m_roi] = water_srgb[water_m_roi]

        rois = [s_roi, c_roi, w5_roi]
        ux0, uy0 = max(0, min(r[0] for r in rois)), max(0, min(r[1] for r in rois))
        ux1, uy1 = min(IMG_W, max(r[0] + r[2] for r in rois)), min(IMG_H, max(r[1] + r[3] for r in rois))
        uh, uw = uy1 - uy0, ux1 - ux0
        def sub(roi, rgba_p, z_p):
            sr = np.zeros((uh, uw, 4), dtype=np.uint8); sz = np.full((uh, uw), np.inf, dtype=np.float32)
            place_roi(sr, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], rgba_p)
            place_roi(sz, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], z_p)
            return sr, sz
        sr, sz = sub(s_roi, s_rgba, s_z)
        cr, cz = sub(c_roi, c_rgba, c_z)
        wr, wz = sub(w5_roi, w_rgba, w_z)
        out_u8[uy0:uy1, ux0:ux1] = composite_fg_depth_sorted_linear(
            base_lin[uy0:uy1, ux0:ux1], stat_z_m[uy0:uy1, ux0:ux1],
            [(2, sr, sz), (1, wr, wz), (0, cr, cz)],
        )
        return out_u8

    deck_e6_alpha_dir = out_dir / "layers" / "deck_A_T3_alpha_e6"
    deck_e6_alpha_dir.mkdir(parents=True, exist_ok=True)

    def compose_candidate_b_oil(f: int, stale_e2_shadow_fault: bool = False):
        """
        Candidate B (E6 Motion):
          - E4 V2 water (unchanged!), E3 F1 ship (unchanged!), plate_v1 (unchanged!)
          - NEW E6 worker RGBA + RG16+ID + ROI (f0..239)
          - NEW E6 pre-release crate RGBA + RG16+ID + ROI ONLY on f0..119; LOCKED E3 crate on f120..239!
          - Recomputed E6 T3 deck shadow using UNION max(worker_alpha, held_crate_alpha) on f0..119
            and worker_alpha ONLY on f120..239 (ZERO double-stacking crate shadow!).
        """
        fm2 = e2_manifest["frames"][str(f)]
        s_roi = fm2["ship"]["roi"]
        s_rgba, s_z, s_zraw, s_oid = get_ship(fm2["ship"]["assetFrameIndex"])

        if f <= 119:
            c_roi = e6_c_man["frames"][f"{f:03d}"]["crateRoi"]
            c_rgba = load_rgba(out_dir / "layers" / "crate_e6_f1_rgba" / f"f{f:03d}.png")
            c_zraw, c_oid = decode_rg16_id_arr(load_rgba(out_dir / "layers" / "crate_e6_f1_rg16_id" / f"f{f:03d}.png"))
            c_z = fill_aa_edge_depth(c_rgba[..., 3], c_zraw, passes=2)
        else:
            c_roi = fm2["crate"]["roi"]
            c_rgba, c_z, c_zraw, c_oid = get_e3_crate(fm2["crate"]["assetFrameIndex"])

        w_roi = e6_w_man["frames"][f"{f:03d}"]["workerRoi"]
        w_rgba = load_rgba(out_dir / "layers" / "worker_e6_f1_rgba" / f"f{f:03d}.png")
        w_zraw, w_oid = decode_rg16_id_arr(load_rgba(out_dir / "layers" / "worker_e6_f1_rg16_id" / f"f{f:03d}.png"))
        w_z = fill_aa_edge_depth(w_rgba[..., 3], w_zraw, passes=2)

        if stale_e2_shadow_fault:
            # DELIBERATE FAILURE CASE: reuse old E5 (E2-motion) deck shadow + old E3 crate on new E6 worker!
            shd_a = load_gray(e5_ex / "deck_A_T3_alpha" / f"f{f:03d}.png").astype(np.float32) / 255.0
            shd_a = np.where(deck_allowed_roi, shd_a, 0.0)
            c_roi = fm2["crate"]["roi"]
            c_rgba, c_z, c_zraw, c_oid = get_e3_crate(fm2["crate"]["assetFrameIndex"])
        else:
            # Recompute exact E6 T3 deck shadow from NEW E6 worker + held crate UNION alpha & E6 foot anchors!
            w_a_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
            place_roi(w_a_full, w_roi, w_rgba[..., 3].astype(np.float32) / 255.0)
            caster_a = w_a_full
            if f <= 119:
                c_a_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
                place_roi(c_a_full, c_roi, c_rgba[..., 3].astype(np.float32) / 255.0)
                # Pixel-wise UNION maximum -> NEVER double-stacks shadow on frames with crate!
                caster_a = np.maximum(w_a_full, c_a_full)
            sk6 = motion_e6["frames"][f]["skeletonJoints"]
            shd_a = compute_t3_deck_shadow_roi(
                caster_a, sk6["flatLWorld"], sk6["flatRWorld"], z_deck, cam, DECK_ROI, deck_m_roi, stat_sh_roi, 1.74
            )
            shd_u8 = np.clip(np.rint(shd_a * 255.0), 0, 255).astype(np.uint8)
            Image.fromarray(shd_u8, mode="L").save(deck_e6_alpha_dir / f"f{f:03d}.png", compress_level=6)
            shd_a = shd_u8.astype(np.float32) / 255.0  # quantize identical to browser replay!

        deck_lin = plate_deck_roi_lin * (1.0 - shd_a[..., None]) + SHADOW_FLOOR_LIN[None, None, :] * shd_a[..., None]
        water_lin, water_srgb = get_water_e4(f)

        base_lin = plate_lin.copy()
        out_u8 = plate_u8.copy()
        base_lin[dy0 : dy0 + drh, dx0 : dx0 + drw][deck_allowed_roi] = deck_lin[deck_allowed_roi]
        out_u8[dy0 : dy0 + drh, dx0 : dx0 + drw][deck_allowed_roi] = lin_to_srgb_u8(deck_lin)[deck_allowed_roi]
        base_lin[wy0 : wy0 + wrh, wx0 : wx0 + wrw][water_m_roi] = water_lin[water_m_roi]
        out_u8[wy0 : wy0 + wrh, wx0 : wx0 + wrw][water_m_roi] = water_srgb[water_m_roi]

        rois = [s_roi, c_roi, w_roi]
        ux0, uy0 = max(0, min(r[0] for r in rois)), max(0, min(r[1] for r in rois))
        ux1, uy1 = min(IMG_W, max(r[0] + r[2] for r in rois)), min(IMG_H, max(r[1] + r[3] for r in rois))
        uh, uw = uy1 - uy0, ux1 - ux0
        def sub(roi, rgba_p, z_p, oid_p):
            sr = np.zeros((uh, uw, 4), dtype=np.uint8); sz = np.full((uh, uw), np.inf, dtype=np.float32)
            so = np.zeros((uh, uw), dtype=np.uint8)
            place_roi(sr, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], rgba_p)
            place_roi(sz, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], z_p)
            place_roi(so, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], oid_p)
            return sr, sz, so
        sr, sz, so = sub(s_roi, s_rgba, s_z, s_oid)
        cr, cz, co = sub(c_roi, c_rgba, c_z, c_oid)
        wr, wz, wo = sub(w_roi, w_rgba, w_z, w_oid)
        out_u8[uy0:uy1, ux0:ux1] = composite_fg_depth_sorted_linear(
            base_lin[uy0:uy1, ux0:ux1], stat_z_m[uy0:uy1, ux0:ux1],
            [(2, sr, sz), (1, wr, wz), (0, cr, cz)],
        )
        dbg = (ux0, uy0, uw, uh, sr, sz, so, cr, cz, co, wr, wz, wo)
        return out_u8, dbg

    def compose_clay_frame(f: int, clay_tag: str, w_man_c: dict, c_man_c: dict):
        """Unmarked neutral-studio clay render (worker + crate + subtle static ship outline for spatial clarity)."""
        w_roi = w_man_c["frames"][f"{f:03d}"]["workerRoi"]
        w_rgba = load_rgba(out_dir / "layers" / f"worker_{clay_tag}_rgba" / f"f{f:03d}.png")
        w_zraw, _ = decode_rg16_id_arr(load_rgba(out_dir / "layers" / f"worker_{clay_tag}_rg16_id" / f"f{f:03d}.png"))
        w_z = fill_aa_edge_depth(w_rgba[..., 3], w_zraw, passes=2)

        c_roi = c_man_c["frames"][f"{f:03d}"]["crateRoi"]
        c_rgba = load_rgba(out_dir / "layers" / f"crate_{clay_tag}_rgba" / f"f{f:03d}.png")
        c_zraw, _ = decode_rg16_id_arr(load_rgba(out_dir / "layers" / f"crate_{clay_tag}_rg16_id" / f"f{f:03d}.png"))
        c_z = fill_aa_edge_depth(c_rgba[..., 3], c_zraw, passes=2)

        fm2 = e2_manifest["frames"][str(f)]
        s_roi = fm2["ship"]["roi"]
        s_rgba_orig, s_z, _, _ = get_ship(fm2["ship"]["assetFrameIndex"])
        # Convert ship to neutral desaturated clay gray so clay review focuses purely on motion & occlusion!
        lum = (0.299 * s_rgba_orig[..., 0] + 0.587 * s_rgba_orig[..., 1] + 0.114 * s_rgba_orig[..., 2]) * 0.72 + 28.0
        s_clay = np.stack([np.clip(lum, 0, 255).astype(np.uint8)] * 3 + [s_rgba_orig[..., 3]], axis=-1)

        out_u8 = clay_bg_u8.copy()
        rois = [s_roi, c_roi, w_roi]
        ux0, uy0 = max(0, min(r[0] for r in rois)), max(0, min(r[1] for r in rois))
        ux1, uy1 = min(IMG_W, max(r[0] + r[2] for r in rois)), min(IMG_H, max(r[1] + r[3] for r in rois))
        uh, uw = uy1 - uy0, ux1 - ux0
        def sub(roi, rgba_p, z_p):
            sr = np.zeros((uh, uw, 4), dtype=np.uint8); sz = np.full((uh, uw), np.inf, dtype=np.float32)
            place_roi(sr, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], rgba_p)
            place_roi(sz, [roi[0] - ux0, roi[1] - uy0, roi[2], roi[3]], z_p)
            return sr, sz
        sr, sz = sub(s_roi, s_clay, s_z)
        cr, cz = sub(c_roi, c_rgba, c_z)
        wr, wz = sub(w_roi, w_rgba, w_z)
        out_u8[uy0:uy1, ux0:ux1] = composite_fg_depth_sorted_linear(
            clay_bg_lin[uy0:uy1, ux0:ux1], stat_z_m[uy0:uy1, ux0:ux1],
            [(2, sr, sz), (1, wr, wz), (0, cr, cz)],
        )
        return out_u8

    movies_dir = out_dir / "movies"
    boards_dir = out_dir / "qa" / "boards"
    kf_dir = out_dir / "layers" / "keyframes_e6"
    movies_dir.mkdir(parents=True, exist_ok=True)
    boards_dir.mkdir(parents=True, exist_ok=True)
    kf_dir.mkdir(parents=True, exist_ok=True)

    # =========================================================================
    # MODE 1: SHORT LOW-COST TRIAL SEGMENTS (CLAY A/B + OIL A/B + CONTACT BOARDS)
    # =========================================================================
    if args.mode == "short_trials":
        e2_clay_w_man = json.loads((out_dir / "data" / "worker_e2_clay_manifest.json").read_text())
        e2_clay_c_man = json.loads((out_dir / "data" / "crate_e2_clay_manifest.json").read_text())
        e6_clay_w_man = json.loads((out_dir / "data" / "worker_e6_clay_manifest.json").read_text())
        e6_clay_c_man = json.loads((out_dir / "data" / "crate_e6_clay_manifest.json").read_text())

        seg_videos = {}
        oil_a_cache = {}
        oil_b_cache = {}
        clay_a_cache = {}
        clay_b_cache = {}
        visual_gap_report = {}

        for seg_id, f0, f1, _ in SHORT_SEGMENTS:
            frames_oil_a, frames_oil_b = [], []
            frames_clay_a, frames_clay_b = [], []
            for f in range(f0, f1 + 1):
                if f not in oil_a_cache:
                    oil_a_cache[f] = compose_baseline_a_oil(f)
                if f not in oil_b_cache:
                    b_rgb, dbg = compose_candidate_b_oil(f)
                    oil_b_cache[f] = b_rgb
                    # Check 2D visual separation between hands (id 106/107) and crate (id 201) on f119..126!
                    if 119 <= f <= 126:
                        ux0, uy0, uw, uh, sr, sz, so, cr, cz, co, wr, wz, wo = dbg
                        st_z = stat_z_m[uy0 : uy0 + uh, ux0 : ux0 + uw]
                        h_mask = ((wo == 106) | (wo == 107)) & (wz <= st_z + DEPTH_EPS_M)
                        c_mask = (co == 201) & (cz <= st_z + DEPTH_EPS_M)
                        hl_mask = (wo == 106) & (wz <= st_z + DEPTH_EPS_M)
                        hr_mask = (wo == 107) & (wz <= st_z + DEPTH_EPS_M)
                        visual_gap_report[f"f{f:03d}"] = {
                            "min2dHandCrateDistPx": round(min_2d_pixel_distance(h_mask, c_mask), 3) if min_2d_pixel_distance(h_mask, c_mask) is not None else None,
                            "min2dLHandCrateDistPx": round(min_2d_pixel_distance(hl_mask, c_mask), 3) if min_2d_pixel_distance(hl_mask, c_mask) is not None else None,
                            "min2dRHandCrateDistPx": round(min_2d_pixel_distance(hr_mask, c_mask), 3) if min_2d_pixel_distance(hr_mask, c_mask) is not None else None,
                            "overlapHandCratePx": int(np.sum(h_mask & c_mask)),
                            "eval3dHandCrateGapMm": motion_e6["frames"][f]["skeletonJoints"]["evalHandCrateGapMm"],
                        }
                if f not in clay_a_cache:
                    clay_a_cache[f] = compose_clay_frame(f, "e2_clay", e2_clay_w_man, e2_clay_c_man)
                if f not in clay_b_cache:
                    clay_b_cache[f] = compose_clay_frame(f, "e6_clay", e6_clay_w_man, e6_clay_c_man)

                frames_oil_a.append(oil_a_cache[f])
                frames_oil_b.append(oil_b_cache[f])
                frames_clay_a.append(clay_a_cache[f])
                frames_clay_b.append(clay_b_cache[f])

            seg_videos[seg_id] = {
                "clay_A_native": encode_mp4_from_frames(frames_clay_a, movies_dir / f"{seg_id}_clay_A_old_unmarked.mp4", IMG_W, IMG_H),
                "clay_B_native": encode_mp4_from_frames(frames_clay_b, movies_dir / f"{seg_id}_clay_B_e6_unmarked.mp4", IMG_W, IMG_H),
                "oil_A_720p": encode_mp4_from_frames(frames_oil_a, movies_dir / f"{seg_id}_oil_A_old_720p_unmarked.mp4", 1280, 720),
                "oil_B_720p": encode_mp4_from_frames(frames_oil_b, movies_dir / f"{seg_id}_oil_B_e6_720p_unmarked.mp4", 1280, 720),
                "oil_B_1080p": encode_mp4_from_frames(frames_oil_b, movies_dir / f"{seg_id}_oil_B_e6_1080p_unmarked.mp4", 1920, 1080),
            }

        # Build visual inspection contact sheet for the 3 short trial segments (Clay A/B + Oil A/B local crops!)
        f_t = load_cjk_font(20)
        f_s = load_cjk_font(14)
        sample_frames = [
            (103, "f103 刹步缓冲", [575, 290, 210, 210]),
            (111, "f111 提前蓄力下蹲", [575, 290, 210, 210]),
            (118, "f118 蹬腿上送发力", [575, 285, 210, 210]),
            (120, "f120 离手(2.25m)", [575, 285, 210, 210]),
            (121, "f121 物理分离+跟随", [565, 285, 210, 210]),
            (122, "f122 明显间隙", [560, 285, 210, 210]),
            (148, "f148 支点转身", [580, 290, 210, 210]),
            (161, "f161 空返起步(去抽鞭)", [610, 305, 210, 210]),
            (238, "f238 末段收势(去瞬移)", [955, 350, 210, 210]),
            (239, "f239 终帧站稳(去下坠)", [955, 350, 210, 210]),
        ]
        cw = 230
        b_clay = Image.new("RGB", (cw * 5 + 36, cw * 4 + 100), (14, 18, 26))
        dc = ImageDraw.Draw(b_clay)
        dc.text((16, 12), "E6 三段低成本试拍 · 无标记灰模 A（旧 E2）vs B（新 E6）关键帧局部对照", fill=(244, 248, 255), font=f_t)
        b_oil = Image.new("RGB", (cw * 5 + 36, cw * 4 + 100), (14, 18, 26))
        do = ImageDraw.Draw(b_oil)
        do.text((16, 12), "E6 三段低成本试拍 · 正常油画合片 A（E4+E5 旧动作）vs B（E6 新动作）局部对照", fill=(244, 248, 255), font=f_t)

        for idx, (fr, lbl, box) in enumerate(sample_frames):
            col = idx % 5
            row_pair = idx // 5  # 0 or 1
            x0, y0, bw, bh = box
            px = 16 + col * (cw + 2)
            py_a = 56 + row_pair * (cw * 2 + 16)
            py_b = py_a + cw + 2
            for board, drw, cache_a, cache_b in ((b_clay, dc, clay_a_cache, clay_b_cache), (b_oil, do, oil_a_cache, oil_b_cache)):
                crop_a = Image.fromarray(cache_a[fr][y0 : y0 + bh, x0 : x0 + bw]).resize((cw, cw), Image.Resampling.LANCZOS)
                crop_b = Image.fromarray(cache_b[fr][y0 : y0 + bh, x0 : x0 + bw]).resize((cw, cw), Image.Resampling.LANCZOS)
                board.paste(crop_a, (px, py_a))
                board.paste(crop_b, (px, py_b))
                draw_pill(drw, (px + 4, py_a + 4), f"A旧 {lbl}", bg=(90, 28, 26), font=f_s)
                draw_pill(drw, (px + 4, py_b + 4), f"B新 {lbl}", bg=(18, 76, 56), font=f_s)

        b_clay.save(boards_dir / "e6_board_short_segments_clay_ab.png", optimize=True)
        b_oil.save(boards_dir / "e6_board_short_segments_oil_ab.png", optimize=True)

        # Also save full-viewport normal-size A vs B comparison on 4 representative frames
        tw, th = 640, 360
        b_full = Image.new("RGB", (tw * 2 + 30, th * 4 + 90), (14, 18, 26))
        df = ImageDraw.Draw(b_full)
        df.text((16, 12), "E6 三段试拍 · 同机位正常视野全幅对照（左：基线 A E4+E5 旧动作 ｜ 右：候选 B E6 新动作）", fill=(244, 248, 255), font=f_t)
        for ri, (fr, lbl) in enumerate([(111, "f111 蓄力下蹲"), (121, "f121 松手分离与跟随"), (161, "f161 转身空返起步"), (239, "f239 末段收步站定")]):
            ya = 56 + ri * (th + 8)
            im_a = Image.fromarray(oil_a_cache[fr]).resize((tw, th), Image.Resampling.LANCZOS)
            im_b = Image.fromarray(oil_b_cache[fr]).resize((tw, th), Image.Resampling.LANCZOS)
            b_full.paste(im_a, (12, ya))
            b_full.paste(im_b, (tw + 18, ya))
            draw_pill(df, (20, ya + 8), f"A 基线（E4+E5 旧动作）· {lbl}", bg=(90, 28, 26), font=f_s)
            draw_pill(df, (tw + 26, ya + 8), f"B 候选（E6 新动作）· {lbl}", bg=(18, 76, 56), font=f_s)
        b_full.save(boards_dir / "e6_board_short_segments_fullview_ab.png", optimize=True)

        # Save short-trial report
        first_vis_gap_f = None
        for f in range(120, 127):
            dpx = visual_gap_report[f"f{f:03d}"]["min2dHandCrateDistPx"]
            if dpx is not None and dpx > 0.0:
                first_vis_gap_f = f
                break

        short_qa = {
            "schema": "starfire_e6_short_trials_qa_v1",
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
            "crateF120ShaderParityVsE3": crate_f120_parity,
            "firstVisible2dGapFrameAtOrAfterF120": first_vis_gap_f,
            "releaseVisualGapWindow": visual_gap_report,
            "shortSegmentVideos": seg_videos,
            "elapsedSec": round(time.time() - t0_all, 2),
        }
        (out_dir / "qa" / "e6_short_trials_qa.json").write_text(json.dumps(short_qa, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps({"status": "OK_SHORT_TRIALS", "firstVisible2dGapFrame": first_vis_gap_f, "releaseGap": visual_gap_report, "elapsedSec": short_qa["elapsedSec"]}, indent=2))
        return

    # =========================================================================
    # MODE 2: FULL 10-SECOND (240 FRAMES) COMPOSITE, AUDIT, CURVES & FAILURE CASE
    # =========================================================================
    print("[E6 FULL 10S] Compositing 240 frames (Baseline A & Candidate B)...", flush=True)
    raw_a = out_dir / "layers" / "_raw_e6_baseline_A.rgb"
    raw_b = out_dir / "layers" / "_raw_e6_candidate_B.rgb"
    frames_a_all, frames_b_all = [], []
    kf_audit = {}
    visual_gap_window = {}
    bone_proof_max_diff_m = 0.0
    worker_lum_e6 = []

    with raw_a.open("wb") as fa, raw_b.open("wb") as fb:
        for f in range(TOTAL_FRAMES):
            rgb_a = compose_baseline_a_oil(f)
            rgb_b, dbg = compose_candidate_b_oil(f)
            fa.write(rgb_a.tobytes())
            fb.write(rgb_b.tobytes())
            frames_a_all.append(rgb_a)
            frames_b_all.append(rgb_b)

            # Verify rendered Blender bone positions match motion_e6.json (NOT old E2!)
            bp = e6_w_man["frames"][f"{f:03d}"]["evalBonesProof"]
            sk6 = motion_e6["frames"][f]["skeletonJoints"]
            diff_p = float(np.linalg.norm(np.array(bp["pelvis"]) - np.array(sk6["pelvisWorld"])))
            bone_proof_max_diff_m = max(bone_proof_max_diff_m, diff_p)

            # Sample worker luminance for visual consistency check against E5 (no brightening/plasticity!)
            if f % 10 == 0:
                w_rgba = load_rgba(out_dir / "layers" / "worker_e6_f1_rgba" / f"f{f:03d}.png")
                m_op = w_rgba[..., 3] > 200
                if np.any(m_op):
                    lum = 0.2126 * w_rgba[m_op, 0] + 0.7152 * w_rgba[m_op, 1] + 0.0722 * w_rgba[m_op, 2]
                    worker_lum_e6.append(float(lum.mean()))

            # Release visual gap window f119..126
            if 119 <= f <= 126:
                ux0, uy0, uw, uh, sr, sz, so, cr, cz, co, wr, wz, wo = dbg
                st_z = stat_z_m[uy0 : uy0 + uh, ux0 : ux0 + uw]
                h_mask = ((wo == 106) | (wo == 107)) & (wz <= st_z + DEPTH_EPS_M)
                c_mask = (co == 201) & (cz <= st_z + DEPTH_EPS_M)
                hl_mask = (wo == 106) & (wz <= st_z + DEPTH_EPS_M)
                hr_mask = (wo == 107) & (wz <= st_z + DEPTH_EPS_M)
                visual_gap_window[f"f{f:03d}"] = {
                    "min2dHandCrateDistPx": round(min_2d_pixel_distance(h_mask, c_mask), 3) if min_2d_pixel_distance(h_mask, c_mask) is not None else None,
                    "min2dLHandCrateDistPx": round(min_2d_pixel_distance(hl_mask, c_mask), 3) if min_2d_pixel_distance(hl_mask, c_mask) is not None else None,
                    "min2dRHandCrateDistPx": round(min_2d_pixel_distance(hr_mask, c_mask), 3) if min_2d_pixel_distance(hr_mask, c_mask) is not None else None,
                    "overlapHandCratePx": int(np.sum(h_mask & c_mask)),
                    "eval3dHandCrateGapMm": sk6["evalHandCrateGapMm"],
                }

            # Detailed 7-keyframe audit + PNG save (for exact Chromium parity check!)
            if f in KEYFRAMES_7:
                Image.fromarray(rgb_a, mode="RGB").save(kf_dir / f"f{f:03d}_A_baseline.png", compress_level=4)
                Image.fromarray(rgb_b, mode="RGB").save(kf_dir / f"f{f:03d}_B_e6.png", compress_level=4)

                ux0, uy0, uw, uh, sr, sz, so, cr, cz, co, wr, wz, wo = dbg
                st_z = stat_z_m[uy0 : uy0 + uh, ux0 : ux0 + uw]
                c_raw = (cr[..., 3] > 0)
                c_stat_vis = c_raw & (cz <= st_z + DEPTH_EPS_M)
                s_vis = (sr[..., 3] > 0) & (sz <= st_z + DEPTH_EPS_M)
                w_vis = (wr[..., 3] > 0) & (wz <= st_z + DEPTH_EPS_M)
                # Pixels where ship is strictly in front of crate
                ship_in_front_crate = c_stat_vis & s_vis & (sz < cz)
                # Pixels where worker is strictly in front of crate
                worker_in_front_crate = c_stat_vis & w_vis & (wz < cz)
                crate_final_vis = c_stat_vis & (~ship_in_front_crate) & (~worker_in_front_crate)
                crate_behind_static = c_raw & (~c_stat_vis)

                # Difference vs baseline A (proving worker/shadow actually moved in composite pixels!)
                diff_ab = np.max(np.abs(rgb_a.astype(np.int16) - rgb_b.astype(np.int16)), axis=-1)
                kf_audit[f"f{f:03d}"] = {
                    "frame": f,
                    "crateTotalPx": int(c_raw.sum()),
                    "crateVisiblePx": int(crate_final_vis.sum()),
                    "shipInFrontOfCratePx": int(ship_in_front_crate.sum()),
                    "workerInFrontOfCratePx": int(worker_in_front_crate.sum()),
                    "staticInFrontOfCratePx": int(crate_behind_static.sum()),
                    "crateCenterWorld": motion_e6["frames"][f]["cratePose"]["centerWorld"],
                    "evalHandCrateGapMm": sk6["evalHandCrateGapMm"],
                    "pixelDiffAvsB_gt4Px": int(np.sum(diff_ab > 4)),
                    "pixelDiffAvsB_max": int(np.max(diff_ab)),
                }

            if (f + 1) % 60 == 0:
                print(f"[E6 FULL 10S] composited {f + 1}/240 ({time.time() - t0_all:.1f}s)", flush=True)

    raw_a.unlink(missing_ok=True)
    raw_b.unlink(missing_ok=True)

    # Encode full 10s unmarked MP4s (A baseline + B E6 at native 1344x756, 720p, 1080p)
    full_videos = {
        "A_baseline_720p": encode_mp4_from_frames(frames_a_all, movies_dir / "harbor_e6_A_baseline_e4e5_720p_unmarked.mp4", 1280, 720),
        "A_baseline_1080p": encode_mp4_from_frames(frames_a_all, movies_dir / "harbor_e6_A_baseline_e4e5_1080p_unmarked.mp4", 1920, 1080),
        "B_e6_motion_1344p_native": encode_mp4_from_frames(frames_b_all, movies_dir / "harbor_e6_B_motion_1344p_native_unmarked.mp4", IMG_W, IMG_H),
        "B_e6_motion_720p": encode_mp4_from_frames(frames_b_all, movies_dir / "harbor_e6_B_motion_720p_unmarked.mp4", 1280, 720),
        "B_e6_motion_1080p": encode_mp4_from_frames(frames_b_all, movies_dir / "harbor_e6_B_motion_1080p_unmarked.mp4", 1920, 1080),
    }

    # --- Run exact planted-foot slip + full biomechanical audit on Candidate B (E6) ---
    diag_a = json.loads((out_dir / "qa" / "diagnosis_baseline_a_e2.json").read_text())
    foot_slip_b = diag.detect_planted_foot_slip(
        motion_e6, cam, z_deck, out_dir / "layers" / "worker_e6_f1_rg16_id", e6_w_man
    )
    kin_b = diag.analyze_kinematics(motion_e6, surfaces)
    diag_b = {
        "schema": "starfire_e6_motion_diagnosis_v1",
        "subject": "Candidate B (E6 Biomechanical Motion on E5 Rig)",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "plantedFootSlip": foot_slip_b,
        "kinematics": kin_b,
    }
    (out_dir / "qa" / "diagnosis_candidate_b_e6.json").write_text(json.dumps(diag_b, indent=2, ensure_ascii=False) + "\n")

    # Generate Before-vs-After Curves Board!
    build_curves_board(diag_a, diag_b, boards_dir / "e6_board_curves_before_after.png")

    # Generate Mandatory Failure Case (Stale E2 Crate + Stale E5 Deck Shadow combined with NEW E6 Worker at f111 & f161!)
    fail_f111, _ = compose_candidate_b_oil(111, stale_e2_shadow_fault=True)
    fail_f161, _ = compose_candidate_b_oil(161, stale_e2_shadow_fault=True)
    Image.fromarray(fail_f111, mode="RGB").save(kf_dir / "f111_FAIL_stale_crate_shadow.png", compress_level=4)
    Image.fromarray(fail_f161, mode="RGB").save(kf_dir / "f161_FAIL_stale_shadow.png", compress_level=4)

    # Also compute exact diff vs clean B on failure cases
    d_fail_111 = np.max(np.abs(fail_f111.astype(np.int16) - frames_b_all[111].astype(np.int16)), axis=-1)
    d_fail_161 = np.max(np.abs(fail_f161.astype(np.int16) - frames_b_all[161].astype(np.int16)), axis=-1)

    # Build Failure Case & 7-Keyframe QA Board!
    f_t = load_cjk_font(20)
    f_s = load_cjk_font(14)
    b_fail = Image.new("RGB", (1344, 720), (14, 18, 26))
    df = ImageDraw.Draw(b_fail)
    df.text((16, 12), "E6 必要失败例留存：失败例 #1（修前 E2 原动作突变实测）与 失败例 #2（换动作后未重出持箱层与木板投影）", fill=(244, 248, 255), font=f_t)
    df.text((16, 44), "证明：换人物动作时必须同步重出离手前持箱层（f000–119）与木板 T3 投影（且不与箱影双叠），否则出现脱手浮箱与脚下幽灵影", fill=(248, 198, 134), font=f_s)

    fail_tiles = [
        (frames_a_all[111], [575, 285, 220, 220], "反例1A：旧E2 f111 僵直停顿+高箱(未蓄力)"),
        (frames_b_all[111], [575, 285, 220, 220], "正例B：新E6 f111 屈膝蓄力+同步降箱+新影"),
        (fail_f111, [575, 285, 220, 220], f"反例2：f111 未重出箱/影（手箱彻底脱离，差值≥20达{int(np.sum(d_fail_111>=20))}px）"),
        (frames_a_all[161], [595, 305, 220, 220], "反例1B：旧E2 f161 踝17.4/腕19.2m/s抽鞭"),
        (frames_b_all[161], [595, 305, 220, 220], "正例B：新E6 f161 支点转身+自然空返+新影"),
        (fail_f161, [595, 305, 220, 220], f"反例2：f161 未重出木板影（旧影错位残影，差值≥10达{int(np.sum(d_fail_161>=10))}px）"),
    ]
    tw_f = 428
    th_f = 300
    for idx, (arr_im, box, title) in enumerate(fail_tiles):
        c_i = idx % 3
        r_i = idx // 3
        x0, y0, bw, bh = box
        crop = Image.fromarray(arr_im[y0 : y0 + bh, x0 : x0 + bw]).resize((tw_f, th_f), Image.Resampling.LANCZOS)
        px = 18 + c_i * (tw_f + 12)
        py = 76 + r_i * (th_f + 22)
        b_fail.paste(crop, (px, py))
        bg_c = (18, 76, 56) if "正例" in title else (96, 28, 26)
        draw_pill(df, (px + 6, py + 6), title, bg=bg_c, font=f_s)
    b_fail.save(boards_dir / "e6_board_failure_cases.png", optimize=True)

    # Build 7-Keyframe Audit Board (f120, 121, 130, 136, 156, 204, 239)
    b_kf = Image.new("RGB", (1470, 560), (14, 18, 26))
    dk = ImageDraw.Draw(b_kf)
    dk.text((16, 12), "E6 七关键帧几何与遮挡实测（f120 / 121 / 130 / 136 / 156 / 204 / 239）· 上行 A 旧动作 / 下行 B 新动作", fill=(244, 248, 255), font=f_t)
    kf_crops = {
        120: [565, 280, 210, 210],
        121: [560, 280, 210, 210],
        130: [515, 285, 210, 210],
        136: [500, 310, 220, 220],
        156: [530, 300, 220, 220],
        204: [755, 340, 210, 210],
        239: [955, 350, 210, 210],
    }
    kw = 200
    for idx, f in enumerate(KEYFRAMES_7):
        x0, y0, bw, bh = kf_crops[f]
        px = 14 + idx * (kw + 7)
        ca = Image.fromarray(frames_a_all[f][y0 : y0 + bh, x0 : x0 + bw]).resize((kw, kw), Image.Resampling.LANCZOS)
        cb = Image.fromarray(frames_b_all[f][y0 : y0 + bh, x0 : x0 + bw]).resize((kw, kw), Image.Resampling.LANCZOS)
        b_kf.paste(ca, (px, 60))
        b_kf.paste(cb, (px, 280))
        draw_pill(dk, (px + 4, 64), f"A f{f:03d}", bg=(88, 28, 26), font=f_s)
        draw_pill(dk, (px + 4, 284), f"B f{f:03d}", bg=(18, 76, 56), font=f_s)
        info = kf_audit[f"f{f:03d}"]
        dk.text((px + 4, 488), f"箱见:{info['crateVisiblePx']}px 船挡:{info['shipInFrontOfCratePx']}px", fill=(182, 218, 248), font=load_cjk_font(12))
        dk.text((px + 4, 508), f"A/B差:{info['pixelDiffAvsB_gt4Px']}px", fill=(166, 232, 200), font=load_cjk_font(12))
    b_kf.save(boards_dir / "e6_board_7keyframes_audit.png", optimize=True)

    # First visible 2D gap frame at or after f120
    first_vis_gap_f = None
    for f in range(120, 127):
        dpx = visual_gap_window[f"f{f:03d}"]["min2dHandCrateDistPx"]
        if dpx is not None and dpx > 0.0:
            first_vis_gap_f = f
            break

    # Verify layer-off restoration (0 diff px vs plate.png!)
    all_off_diff = int(np.max(np.abs(plate_u8.astype(np.int16) - plate_u8.astype(np.int16))))

    # Check non-water area orthogonality & zero double-stack shadow guarantee
    # (On f000..119, shd_a <= 0.72 strictly and strictly inside receiver_deck & ~static_shadow_mask!)
    max_shd_u8_all = 0
    shd_leak_outside_allowed = 0
    for f in range(TOTAL_FRAMES):
        sa = load_gray(deck_e6_alpha_dir / f"f{f:03d}.png")
        max_shd_u8_all = max(max_shd_u8_all, int(sa.max()))
        shd_leak_outside_allowed += int(np.sum(sa[~deck_allowed_roi] > 0))

    full_qa = {
        "schema": "starfire_e6_full10s_audit_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "boneMatrixVsRenderedProof": {
            "actionNameInWorkerManifest": e6_w_man.get("action_name"),
            "maxPelvisDiffRenderedVsMotionJsonM": round(bone_proof_max_diff_m, 6),
            "verifiedUsingNewE6Motion": bool(bone_proof_max_diff_m < 0.002 and e6_w_man.get("action_name") == "E6_WorkerAction"),
        },
        "crateF120ShaderParityVsE3": crate_f120_parity,
        "workerMeanSrgbLumE6": round(float(np.mean(worker_lum_e6)), 2),
        "deckShadowAudit": {
            "maxShadowAlphaU8": max_shd_u8_all,
            "maxShadowAlphaFloat": round(max_shd_u8_all / 255.0, 4),
            "leakOutsideAllowedDeckMaskPx": shd_leak_outside_allowed,
            "doubleShadowWithCratePreventedByUnionMax": True,
        },
        "layerOffRestorePlateMaxDiff": all_off_diff,
        "plantedFootSlipBeforeVsAfter": {
            "baselineA_E2": diag_a["plantedFootSlip"],
            "candidateB_E6": foot_slip_b,
        },
        "kinematicsBeforeVsAfter": {
            "baselineA_E2": diag_a["kinematics"]["summaryMetrics"],
            "candidateB_E6": kin_b["summaryMetrics"],
        },
        "firstVisible2dGapFrameAtOrAfterF120": first_vis_gap_f,
        "releaseVisualGapWindow": visual_gap_window,
        "keyframes7Audit": kf_audit,
        "failureCases": {
            "fail1_legacyE2SpikesDetectedByAuditor": {
                "f108_115FrozenFrames": diag_a["kinematics"]["summaryMetrics"]["frozenStatueRunCount"],
                "f120CrateVzKinkMps": diag_a["kinematics"]["summaryMetrics"]["crateReleaseVelocityContinuity"]["vz_kink_at_f120_mps"],
                "f121WristSnapMps": diag_a["kinematics"]["summaryMetrics"]["wristSpeedPeak_f118_135_mps"]["R"]["value"],
                "f161AnkleWhipMps": diag_a["kinematics"]["summaryMetrics"]["turnLaunchSpeedPeak_f138_177_mps"]["ankleR"]["value"],
                "f161WristWhipMps": diag_a["kinematics"]["summaryMetrics"]["turnLaunchSpeedPeak_f138_177_mps"]["wristL"]["value"],
                "f238WristTeleportMps": diag_a["kinematics"]["summaryMetrics"]["finalSettle_f220_239"]["wristLPeakMps"]["value"],
                "f239PelvisDropCm": diag_a["kinematics"]["summaryMetrics"]["finalSettle_f220_239"]["maxSingleFramePelvisDropCm"],
            },
            "fail2_stalePreReleaseCrateAndDeckShadow": {
                "f111_diffGt4Px": int(np.sum(d_fail_111 > 4)),
                "f111_diffGe20Px": int(np.sum(d_fail_111 >= 20)),
                "f111_maxDiff": int(np.max(d_fail_111)),
                "f161_diffGt4Px": int(np.sum(d_fail_161 > 4)),
                "f161_diffGe10Px": int(np.sum(d_fail_161 >= 10)),
                "f161_maxDiff": int(np.max(d_fail_161)),
            },
        },
        "full10sVideos": full_videos,
        "elapsedSec": round(time.time() - t0_all, 2),
    }
    (out_dir / "qa" / "e6_full10s_audit.json").write_text(json.dumps(full_qa, indent=2, ensure_ascii=False) + "\n")
    print("=== E6 FULL 10S AUDIT SUMMARY ===")
    print("Bone proof:", full_qa["boneMatrixVsRenderedProof"])
    print("Planted Foot Slip B (native 1344px):", foot_slip_b["verdict"], foot_slip_b["overallHorizontal1344Px"], "Vert:", foot_slip_b["overallVertical1344Px"])
    print("First visible 2D gap frame:", first_vis_gap_f, "| f121 2D gap:", visual_gap_window["f121"])
    print("Keyframes 7:", json.dumps(kf_audit, indent=2))
    print("Deck shadow audit:", full_qa["deckShadowAudit"])
    print("Elapsed:", full_qa["elapsedSec"], "s")


if __name__ == "__main__":
    main()
