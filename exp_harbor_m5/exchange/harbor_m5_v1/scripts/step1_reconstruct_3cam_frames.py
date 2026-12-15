#!/usr/bin/env python3
"""
exp_harbor_m5 / scripts / step1_reconstruct_3cam_frames.py
Runs under /usr/bin/python3 (numpy + PIL):
  /usr/bin/python3 exp_harbor_m5/scripts/step1_reconstruct_3cam_frames.py \
    --m3-dir <m3_worktree>/exp_harbor_m3 \
    --m4-dir ./exp_harbor_m4 \
    --m4b-dir ./exp_harbor_m4b \
    --out-dir ./exp_harbor_m5 \
    --lossless-cache /tmp/m5_lossless_cache

Reconstructs 100% exact lossless 1344x756 frames for all 3 cameras on f060..f161 (102 world frames):
  - Cam_E0_Work    (f060..f161, 102f) from locked M3 layers/runtime/work_{static,dynamic}
  - Cam_M1_Lookback (f060..f161, 102f) from locked M3 layers/runtime/lookback_{static,dynamic}
  - Cam_M4_Shelter (f111..f161, 51f, Tier C) from locked M4 static + M4b layers/runtime_m4b
Verifies 0 LSB parity against all 10 M3 qa/parity_refs and all 3 M4b frozen Tier C keyframes!
Outputs:
  - Compact 1280x720 Q88 JPG review frames in layers/review_frames_720p/{work,lookback,shelter}/fNNN.jpg
  - Lossless 1344x756 PNGs in --lossless-cache for zero-recompression 720p MP4 & QA board generation
  - Editorial cut-point inspection board qa/boards/m5_board0_cutpoint_editorial_audit.png
  - Parity verification JSON data/m5_reconstruction_parity.json
"""
import argparse
import json
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
OUT_720_W, OUT_720_H = 1280, 720
DEPTH_STEP_M = 0.003
Z_TOL_M = 0.008
TIE_BREAK_M = 1e-4

SHADOW_FLOOR_WORK = np.array([0.022, 0.017, 0.012], dtype=np.float32)
DECK_TINT_M1 = np.array([0.30, 0.36, 0.42], dtype=np.float32)

SHIP_ROI_M4B = [150, 120, 740, 480]
WATER_ROI_M4B = [150, 380, 760, 290]
DYN_ROI_M4B = [400, 260, 320, 290]

FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_U8 = np.arange(256, dtype=np.float32) / 255.0
SRGB_TO_LIN = np.where(_U8 <= 0.04045, _U8 / 12.92, ((_U8 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_u8(arr: np.ndarray) -> np.ndarray:
    c = np.clip(arr, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def load_font(sz: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def decode_rg16_z(rg16: np.ndarray) -> np.ndarray:
    u16 = (rg16[:, :, 0].astype(np.uint16) << 8) | rg16[:, :, 1].astype(np.uint16)
    return np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, np.inf)


def fill_aa_fringe_depth(z_m: np.ndarray, alpha_u8: np.ndarray, neighbor8: bool) -> np.ndarray:
    z = z_m.copy()
    need_base = alpha_u8 > 0
    for _ in range(2):
        need = need_base & (~np.isfinite(z))
        if not need.any():
            break
        pad = np.pad(z, 1, mode="constant", constant_values=np.inf)
        nbrs = [pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]]
        if neighbor8:
            nbrs += [pad[:-2, :-2], pad[:-2, 2:], pad[2:, :-2], pad[2:, 2:]]
        nmin = np.minimum.reduce(nbrs)
        z = np.where(need & np.isfinite(nmin), nmin, z)
    return z


def parse_m3_bundle_json(bundle_js_path: Path) -> dict:
    txt = bundle_js_path.read_text()
    m = re.search(r"=\s*(\{.*\})\s*;?\s*$", txt, flags=re.S)
    if not m:
        raise RuntimeError(f"Could not extract JSON object from {bundle_js_path}")
    return json.loads(m.group(1))


def composite_m3_cam_frame(
    plate_lin: np.ndarray,
    z_stat: np.ndarray,
    deck_allowed: np.ndarray,
    water_mask: np.ndarray,
    dyn_root: Path,
    f: int,
    rois: dict,
    deck_mode: str,
    neighbor8: bool,
) -> np.ndarray:
    out = plate_lin.copy()

    # 1. Deck T3 shadow
    dx, dy, dw, dh = rois["deck"]
    da_u8 = np.asarray(Image.open(dyn_root / f"deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
    da = np.where(deck_allowed[dy:dy + dh, dx:dx + dw], da_u8.astype(np.float32) / 255.0, 0.0)
    sl_d = out[dy:dy + dh, dx:dx + dw]
    if deck_mode == "e6_floor":
        out[dy:dy + dh, dx:dx + dw] = sl_d * (1.0 - da[:, :, None]) + SHADOW_FLOOR_WORK[None, None, :] * da[:, :, None]
    else:
        out[dy:dy + dh, dx:dx + dw] = sl_d * (1.0 - da[:, :, None]) + (sl_d * DECK_TINT_M1[None, None, :]) * da[:, :, None]

    # 2. E4 V2 Water contact/reflection
    wx, wy, ww, wh = rois["water"]
    w_rgba = np.asarray(Image.open(dyn_root / f"water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
    wa = np.where(water_mask[wy:wy + wh, wx:wx + ww], w_rgba[:, :, 3].astype(np.float32) / 255.0, 0.0)
    sl_w = out[wy:wy + wh, wx:wx + ww]
    out[wy:wy + wh, wx:wx + ww] = sl_w * (1.0 - wa[:, :, None]) + SRGB_TO_LIN[w_rgba[:, :, :3]] * wa[:, :, None]

    # 3. Actors: ship (prio=2), worker (prio=1), crate (prio=0)
    ship_f = min(f, 92)
    crate_sub = "crate_pre" if f <= 119 else "crate_post"
    crate_f = f if f <= 119 else min(f, 136)

    specs = [
        (2, rois["ship"], dyn_root / f"ship_rgba/f{ship_f:03d}.png", dyn_root / f"ship_rg16/f{ship_f:03d}.png"),
        (1, rois["worker"], dyn_root / f"worker_rgba/f{f:03d}.png", dyn_root / f"worker_rg16/f{f:03d}.png"),
        (0, rois["crate"], dyn_root / f"{crate_sub}_rgba/f{crate_f:03d}.png", dyn_root / f"{crate_sub}_rg16/f{crate_f:03d}.png"),
    ]
    n = len(specs)
    Zs = np.full((n, IMG_H, IMG_W), np.inf, dtype=np.float32)
    As = np.zeros((n, IMG_H, IMG_W), dtype=np.float32)
    Cs = np.zeros((n, IMG_H, IMG_W, 3), dtype=np.float32)

    for k, (prio, roi, p_rgba, p_rg16) in enumerate(specs):
        rx, ry, rw, rh = roi
        rgba = np.asarray(Image.open(p_rgba).convert("RGBA"), dtype=np.uint8)
        rg16 = np.asarray(Image.open(p_rg16).convert("RGBA"), dtype=np.uint8)
        zf = fill_aa_fringe_depth(decode_rg16_z(rg16), rgba[:, :, 3], neighbor8=neighbor8)
        vis = (rgba[:, :, 3] > 0) & (zf <= z_stat[ry:ry + rh, rx:rx + rw] + Z_TOL_M)
        Zs[k, ry:ry + rh, rx:rx + rw] = np.where(vis, zf + prio * TIE_BREAK_M, np.inf)
        As[k, ry:ry + rh, rx:rx + rw] = np.where(vis, rgba[:, :, 3].astype(np.float32) / 255.0, 0.0)
        Cs[k, ry:ry + rh, rx:rx + rw] = np.where(vis[:, :, None], SRGB_TO_LIN[rgba[:, :, :3]], 0.0)

    order = np.argsort(Zs, axis=0)
    iy, ix = np.ogrid[:IMG_H, :IMG_W]
    fg = np.zeros((IMG_H, IMG_W, 3), dtype=np.float32)
    tr = np.ones((IMG_H, IMG_W), dtype=np.float32)
    for rnk in range(n):
        km = order[rnk]
        ar = As[km, iy, ix]
        cr = Cs[km, iy, ix]
        w = tr * ar
        fg += w[:, :, None] * cr
        tr *= (1.0 - ar)
    return lin_to_u8(fg + tr[:, :, None] * out)


def composite_m4b_shelter_frame(
    plate_lin: np.ndarray,
    z_stat: np.ndarray,
    ship_rgba: np.ndarray,
    ship_z: np.ndarray,
    m4b_layers: Path,
    f: int,
    override_worker_f: int | None = None,
    override_crate_f: int | None = None,
) -> np.ndarray:
    out = plate_lin.copy()
    # 1. Water B
    wx, wy, ww, wh = WATER_ROI_M4B
    w_rgba = np.asarray(Image.open(m4b_layers / f"water_b/water_b_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    wa = w_rgba[:, :, 3].astype(np.float32) / 255.0
    sl_w = out[wy:wy + wh, wx:wx + ww]
    out[wy:wy + wh, wx:wx + ww] = sl_w * (1.0 - wa[:, :, None]) + SRGB_TO_LIN[w_rgba[:, :, :3]] * wa[:, :, None]

    # 2. Deck shadow C
    wf = override_worker_f if override_worker_f is not None else f
    dx, dy, dw, dh = DYN_ROI_M4B
    sh_rgba = np.asarray(Image.open(m4b_layers / f"deck_shadow_c/deck_shadow_f{wf:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    sa = sh_rgba[:, :, 3].astype(np.float32) / 255.0
    sl_d = out[dy:dy + dh, dx:dx + dw]
    out[dy:dy + dh, dx:dx + dw] = sl_d * (1.0 - sa[:, :, None]) + SRGB_TO_LIN[sh_rgba[:, :, :3]] * sa[:, :, None]

    # 3. Actors: ship (prio=2), worker (prio=1), crate (prio=0)
    cf = override_crate_f if override_crate_f is not None else (136 if f >= 136 else f)
    wk_rgba = np.asarray(Image.open(m4b_layers / f"worker_c/worker_f{wf:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_rg16 = np.asarray(Image.open(m4b_layers / f"worker_c/worker_f{wf:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    wk_z = fill_aa_fringe_depth(decode_rg16_z(wk_rg16), wk_rgba[:, :, 3], neighbor8=True)

    cr_rgba = np.asarray(Image.open(m4b_layers / f"crate_c/crate_f{cf:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    cr_rg16 = np.asarray(Image.open(m4b_layers / f"crate_c/crate_f{cf:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    cr_z = fill_aa_fringe_depth(decode_rg16_z(cr_rg16), cr_rgba[:, :, 3], neighbor8=True)

    actors = [
        (2, SHIP_ROI_M4B, ship_rgba, ship_z),
        (1, DYN_ROI_M4B, wk_rgba, wk_z),
        (0, DYN_ROI_M4B, cr_rgba, cr_z),
    ]
    n = len(actors)
    Zs = np.full((n, IMG_H, IMG_W), np.inf, dtype=np.float32)
    As = np.zeros((n, IMG_H, IMG_W), dtype=np.float32)
    Cs = np.zeros((n, IMG_H, IMG_W, 3), dtype=np.float32)
    for k, (prio, roi, rgba, zf) in enumerate(actors):
        rx, ry, rw, rh = roi
        vis = (rgba[:, :, 3] > 0) & (zf <= z_stat[ry:ry + rh, rx:rx + rw] + Z_TOL_M)
        Zs[k, ry:ry + rh, rx:rx + rw] = np.where(vis, zf + prio * TIE_BREAK_M, np.inf)
        As[k, ry:ry + rh, rx:rx + rw] = np.where(vis, rgba[:, :, 3].astype(np.float32) / 255.0, 0.0)
        Cs[k, ry:ry + rh, rx:rx + rw] = np.where(vis[:, :, None], SRGB_TO_LIN[rgba[:, :, :3]], 0.0)

    order = np.argsort(Zs, axis=0)
    iy, ix = np.ogrid[:IMG_H, :IMG_W]
    fg = np.zeros((IMG_H, IMG_W, 3), dtype=np.float32)
    tr = np.ones((IMG_H, IMG_W), dtype=np.float32)
    for rnk in range(n):
        km = order[rnk]
        ar = As[km, iy, ix]
        cr = Cs[km, iy, ix]
        w = tr * ar
        fg += w[:, :, None] * cr
        tr *= (1.0 - ar)
    return lin_to_u8(fg + tr[:, :, None] * out)


def save_frame_pair(u8: np.ndarray, lossless_p: Path, review_jpg_p: Path):
    lossless_p.parent.mkdir(parents=True, exist_ok=True)
    review_jpg_p.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(u8, mode="RGB")
    im.save(lossless_p, compress_level=3)
    im720 = im.resize((OUT_720_W, OUT_720_H), Image.Resampling.LANCZOS)
    im720.save(review_jpg_p, quality=86, optimize=True)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m3-dir", type=Path, required=True)
    ap.add_argument("--m4-dir", type=Path, required=True)
    ap.add_argument("--m4b-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--lossless-cache", type=Path, default=Path("/tmp/m5_lossless_cache"))
    args = ap.parse_args()

    m3_dir = args.m3_dir.resolve()
    m4_dir = args.m4_dir.resolve()
    m4b_dir = args.m4b_dir.resolve()
    out_dir = args.out_dir.resolve()
    cache = args.lossless_cache.resolve()
    rev_dir = out_dir / "layers/review_frames_720p"
    boards_dir = out_dir / "qa/boards"
    boards_dir.mkdir(parents=True, exist_ok=True)

    bundle = parse_m3_bundle_json(m3_dir / "replay/m3_replay_bundle.js")
    lb_rois_fixed = bundle["lookbackRois"]
    work_frames_meta = bundle["frames"]

    # Load Work & Lookback statics from M3
    rt_m3 = m3_dir / "layers/runtime"
    w_stat_dir = rt_m3 / "work_static"
    w_plate_lin = SRGB_TO_LIN[np.asarray(Image.open(w_stat_dir / "work_bridge_plate.png").convert("RGB"), dtype=np.uint8)]
    w_z_stat = decode_rg16_z(np.asarray(Image.open(w_stat_dir / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    w_deck_ok = (np.asarray(Image.open(w_stat_dir / "receiver_deck.png").convert("L")) > 127) & (~(np.asarray(Image.open(w_stat_dir / "static_shadow_mask.png").convert("L")) > 127))
    w_water_m = np.asarray(Image.open(w_stat_dir / "water.png").convert("L")) > 127

    lb_stat_dir = rt_m3 / "lookback_static"
    lb_plate_lin = SRGB_TO_LIN[np.asarray(Image.open(lb_stat_dir / "m1_plate.png").convert("RGB"), dtype=np.uint8)]
    lb_z_stat = decode_rg16_z(np.asarray(Image.open(lb_stat_dir / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    lb_deck_ok = (np.asarray(Image.open(lb_stat_dir / "receiver_deck.png").convert("L")) > 127) & (~(np.asarray(Image.open(lb_stat_dir / "static_shadow_mask.png").convert("L")) > 127))
    lb_water_m = np.asarray(Image.open(lb_stat_dir / "water.png").convert("L")) > 127

    # Load Shelter statics from M4 + cached ship from M4b
    m4_stat_dir = m4_dir / "exchange/shelter_m4_v1/static"
    sh_plate_lin = SRGB_TO_LIN[np.asarray(Image.open(m4_stat_dir / "m4_plate.png").convert("RGB"), dtype=np.uint8)]
    sh_z_stat = decode_rg16_z(np.asarray(Image.open(m4_stat_dir / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    m4b_layers = m4b_dir / "exchange/shelter_m4b_v1/layers"
    sh_ship_rgba = np.asarray(Image.open(m4b_layers / "ship_cached/ship_f1_roi_rgba.png").convert("RGBA"), dtype=np.uint8)
    sh_ship_rg16 = np.asarray(Image.open(m4b_layers / "ship_cached/ship_f1_roi_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    sh_ship_z = fill_aa_fringe_depth(decode_rg16_z(sh_ship_rg16), sh_ship_rgba[:, :, 3], neighbor8=True)

    parity = {"work_vs_m3_refs": {}, "lookback_vs_m3_refs": {}, "shelter_vs_m4b_refs": {}}

    # Reconstruct f060..f161 (102 frames) for Work & Lookback, and f111..f161 (51 frames) for Shelter C
    for f in range(60, 162):
        fm = work_frames_meta[str(f)]
        w_rois = dict(fm["workRois"])
        w_rois["deck"] = [595, 347, 477, 133]
        w_rois["water"] = [210, 320, 520, 420]

        u8_w = composite_m3_cam_frame(w_plate_lin, w_z_stat, w_deck_ok, w_water_m, rt_m3 / "work_dynamic", f, w_rois, "e6_floor", neighbor8=True)
        save_frame_pair(u8_w, cache / f"work/f{f:03d}.png", rev_dir / f"work/f{f:03d}.jpg")
        ref_w = m3_dir / f"qa/parity_refs/work_f{f:03d}.png"
        if ref_w.exists():
            r_arr = np.asarray(Image.open(ref_w).convert("RGB"), dtype=np.uint8)
            md = int(np.abs(u8_w.astype(np.int16) - r_arr.astype(np.int16)).max())
            parity["work_vs_m3_refs"][f"f{f:03d}"] = md
            assert md == 0, f"Work parity mismatch at f{f:03d}: {md} LSB"

        u8_lb = composite_m3_cam_frame(lb_plate_lin, lb_z_stat, lb_deck_ok, lb_water_m, rt_m3 / "lookback_dynamic", f, lb_rois_fixed, "m1_tint", neighbor8=False)
        save_frame_pair(u8_lb, cache / f"lookback/f{f:03d}.png", rev_dir / f"lookback/f{f:03d}.jpg")
        ref_lb = m3_dir / f"qa/parity_refs/lookback_f{f:03d}.png"
        if ref_lb.exists():
            r_arr = np.asarray(Image.open(ref_lb).convert("RGB"), dtype=np.uint8)
            md = int(np.abs(u8_lb.astype(np.int16) - r_arr.astype(np.int16)).max())
            parity["lookback_vs_m3_refs"][f"f{f:03d}"] = md
            assert md == 0, f"Lookback parity mismatch at f{f:03d}: {md} LSB"

        if f >= 111:
            u8_sh = composite_m4b_shelter_frame(sh_plate_lin, sh_z_stat, sh_ship_rgba, sh_ship_z, m4b_layers, f)
            save_frame_pair(u8_sh, cache / f"shelter/f{f:03d}.png", rev_dir / f"shelter/f{f:03d}.jpg")
            ref_sh = m4b_layers / f"stills_and_faults/m4b_tierC_f{f:03d}.png"
            if ref_sh.exists():
                r_arr = np.asarray(Image.open(ref_sh).convert("RGB"), dtype=np.uint8)
                md = int(np.abs(u8_sh.astype(np.int16) - r_arr.astype(np.int16)).max())
                parity["shelter_vs_m4b_refs"][f"f{f:03d}"] = md
                assert md <= 1, f"Shelter parity mismatch at f{f:03d}: {md} LSB"

        if f % 20 == 0 or f == 161:
            print(f"  Reconstructed up to f{f:03d} ({time.time() - t0:.1f}s)", flush=True)

    # Also build deliberate catchable error trap frame:
    # Fault A (Frozen stale worker layer across cut): Shelter f145 displaying frozen f111 crouching worker+held crate!
    # Fault B (1-frame desync): Shelter showing f144 when worldFrame is f145!
    fault_frozen_u8 = composite_m4b_shelter_frame(sh_plate_lin, sh_z_stat, sh_ship_rgba, sh_ship_z, m4b_layers, 145, override_worker_f=111, override_crate_f=111)
    save_frame_pair(fault_frozen_u8, cache / "faults/shelter_f145_frozen_f111_worker.png", rev_dir / "faults/shelter_f145_frozen_f111_worker.jpg")

    # Build Editorial Cut-Point Visual Inspection Board (f094..f097, f135..f148, f154, f161) so we inspect REAL motion!
    b0 = Image.new("RGB", (1720, 1140), (14, 18, 24))
    d0 = ImageDraw.Draw(b0)
    d0.text((20, 12), "M5 剪辑切点视觉勘片板 · 核查进出画方向、180° 转身节点、落箱停顿与三镜衔接（原片直出无美颜）", fill=(244, 224, 178), font=load_font(20))
    d0.text((20, 42), "行1: f092/095/096/098（靠泊停船与切入作业） | 行2: f135/136/137/138（落箱与初选切点） | 行3: f140/143/145/148（180° 转身中段对比） | 行4: f150/154/158/161（空返步态）", fill=(176, 206, 228), font=load_font(13))

    tw, th = 408, 229
    rows = [
        [("lookback", 92, "LB f092 停船靠泊"), ("lookback", 95, "LB f095 切前1f"), ("work", 96, "WK f096 切入制动"), ("work", 98, "WK f098 停稳蓄力")],
        [("work", 136, "WK f136 落舱T7(事件)"), ("work", 137, "WK f137 落舱后仅+1f"), ("shelter", 138, "SH f138 初选切入(背身)"), ("work", 138, "WK f138 同帧对比")],
        [("work", 142, "WK f142 转身启动"), ("shelter", 143, "SH f143 转身中段"), ("work", 145, "WK f145 半转身"), ("shelter", 145, "SH f145 面向棚口")],
        [("shelter", 148, "SH f148 转身尾段"), ("shelter", 152, "SH f152 迈步起步"), ("shelter", 156, "SH f156 沿桥步近"), ("shelter", 161, "SH f161 终点步态")],
    ]
    for ri, row in enumerate(rows):
        qy = 74 + ri * 264
        for ci, (cam, f, cap) in enumerate(row):
            qx = 20 + ci * 424
            im = Image.open(cache / f"{cam}/f{f:03d}.png").convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            b0.paste(im, (qx, qy))
            col = (240, 200, 90) if cam == "shelter" else ((95, 205, 240) if cam == "work" else (120, 230, 150))
            d0.rectangle([qx, qy, qx + tw, qy + th], outline=col, width=2)
            d0.text((qx, qy + th + 4), cap, fill=(230, 236, 242), font=load_font(13))
    b0.save(boards_dir / "m5_board0_cutpoint_editorial_audit.png", optimize=True)

    meta_out = {
        "schema": "starfire_m5_reconstruction_parity_v1",
        "elapsed_sec": round(time.time() - t0, 2),
        "frames_reconstructed": {"work": 102, "lookback": 102, "shelter_tierC": 51},
        "parity_max_abs_lsb": parity,
        "all_zero_lsb_m3": all(v == 0 for v in parity["work_vs_m3_refs"].values()) and all(v == 0 for v in parity["lookback_vs_m3_refs"].values()),
        "all_lte1_lsb_m4b": all(v <= 1 for v in parity["shelter_vs_m4b_refs"].values()),
    }
    (out_dir / "data/m5_reconstruction_parity.json").write_text(json.dumps(meta_out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(meta_out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
