#!/usr/bin/env python3
"""
exp_harbor_m2 / scripts / step2_composite_m2_and_audit.py
Linear Rec.709 dual-camera compositor, 3-way trial boards, geometric/occlusion auditor,
deliberate failure-case verifier, 4-still exporter, and unmarked MP4 encoder.

Modes:
  --mode trial7   : Composites f103,111,120,123,130,136,161 across E6 Work / M1 Old Lookback /
                    M2 New Lookback, checks T3 shadow parity & f130/f136/piling/sole metrics,
                    and builds the 3 trial inspection boards + f111 failure-case board.
  --mode full109  : Composites all 109 target frames (f060..f164 + f000,f030,f204,f239) for
                    both Cam_M1_Lookback (M2 E6) and Cam_E0_Work (E6 B), verifies 0-LSB
                    layer-off clean plate parity, exports the 4 stills separately, encodes
                    unmarked 1.0x round-trip cut & single-camera MP4s, and runs full 109f QA.
"""
import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
ZTOL_M = 0.008
DECK_TINT_T3_M1 = np.array([0.30, 0.36, 0.42], dtype=np.float32)
DECK_STRENGTH_M1 = 0.52
SHADOW_FLOOR_E6_WORK = np.array([0.022, 0.017, 0.012], dtype=np.float32)

TRIAL7_FRAMES = [103, 111, 120, 123, 130, 136, 161]
LOADING_105_FRAMES = list(range(60, 165))
STILL4_FRAMES = [0, 30, 204, 239]
ALL_109_FRAMES = [0, 30] + LOADING_105_FRAMES + [204, 239]

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(sz: int):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


_U8 = np.arange(256, dtype=np.float32) / 255.0
SRGB_TO_LIN_LUT = np.where(_U8 <= 0.04045, _U8 / 12.92, ((_U8 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def srgb_u8_to_lin(arr_u8: np.ndarray) -> np.ndarray:
    return SRGB_TO_LIN_LUT[arr_u8]


def lin_to_srgb_u8(arr_lin: np.ndarray) -> np.ndarray:
    x = np.clip(arr_lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def box_blur_1d_axis(arr: np.ndarray, radius: int, axis: int) -> np.ndarray:
    if radius <= 0:
        return arr
    k = 2 * radius + 1
    pw = [(0, 0)] * arr.ndim
    pw[axis] = (radius, radius)
    padded = np.pad(arr, pw, mode="edge")
    cs = np.cumsum(padded, axis=axis, dtype=np.float64)
    zsh = list(padded.shape)
    zsh[axis] = 1
    cs = np.concatenate([np.zeros(zsh, dtype=np.float64), cs], axis=axis)
    sh = [slice(None)] * arr.ndim
    sl = [slice(None)] * arr.ndim
    sh[axis] = slice(k, None)
    sl[axis] = slice(0, -k)
    return ((cs[tuple(sh)] - cs[tuple(sl)]) / float(k)).astype(np.float32)


def approx_gauss_blur(arr: np.ndarray, rx: int, ry: int) -> np.ndarray:
    out = arr
    if rx > 0:
        out = box_blur_1d_axis(box_blur_1d_axis(out, rx, axis=1), rx, axis=1)
    if ry > 0:
        out = box_blur_1d_axis(box_blur_1d_axis(out, ry, axis=0), ry, axis=0)
    return out


def decode_rg16_depth_id(rg16_rgba: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    u16 = (rg16_rgba[..., 0].astype(np.uint16) << 8) | rg16_rgba[..., 1].astype(np.uint16)
    z_m = np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, np.inf)
    oid = rg16_rgba[..., 2].astype(np.uint8)
    return z_m, oid


def fill_aa_fringe_depth(z_m: np.ndarray, alpha_u8: np.ndarray, passes: int = 2, neighbor8: bool = False) -> np.ndarray:
    z = z_m.copy()
    for _ in range(passes):
        need = (alpha_u8 > 0) & (~np.isfinite(z))
        if not need.any():
            break
        if neighbor8:
            zp = np.pad(z, ((1, 1), (1, 1)), mode="constant", constant_values=np.inf)
            zn = np.minimum.reduce([
                zp[:-2, :-2], zp[:-2, 1:-1], zp[:-2, 2:],
                zp[1:-1, :-2],               zp[1:-1, 2:],
                zp[2:, :-2],  zp[2:, 1:-1],  zp[2:, 2:],
            ])
        else:
            zn = np.full_like(z, np.inf)
            zn[1:, :] = np.minimum(zn[1:, :], z[:-1, :])
            zn[:-1, :] = np.minimum(zn[:-1, :], z[1:, :])
            zn[:, 1:] = np.minimum(zn[:, 1:], z[:, :-1])
            zn[:, :-1] = np.minimum(zn[:, :-1], z[:, 1:])
        z = np.where(need & np.isfinite(zn), zn, z)
    return z


def pack_m1_t3_deck_alpha(r0_path: Path, r1_path: Path, deck_eligible: np.ndarray, deck_roi) -> np.ndarray:
    drw, drh = deck_roi[2], deck_roi[3]
    r0 = np.asarray(Image.open(r0_path).convert("L"), dtype=np.float32)[:drh, :drw] / 255.0
    r1 = np.asarray(Image.open(r1_path).convert("L"), dtype=np.float32)[:drh, :drw] / 255.0
    ratio = np.where(r0 > 0.08, np.clip(r1 / np.maximum(r0, 1e-4), 0.0, 1.0), 1.0)
    raw_occ = np.clip((1.0 - ratio) * 1.15, 0.0, 1.0)
    raw_occ = approx_gauss_blur(raw_occ, rx=1, ry=1)
    deck_a_f = np.where(deck_eligible, np.clip(raw_occ * DECK_STRENGTH_M1, 0.0, 0.56), 0.0)
    deck_a_u8 = np.clip(np.rint(deck_a_f * 255.0), 0, 255).astype(np.uint8)
    deck_a_u8[deck_a_u8 < 3] = 0
    return deck_a_u8


def composite_frame_linear(
    plate_u8: np.ndarray,
    plate_lin: np.ndarray,
    static_z_m: np.ndarray,
    deck_alpha_roi: np.ndarray | None,
    deck_roi: list[int],
    deck_mode: str,
    deck_allowed_roi: np.ndarray | None,
    water_rgba_roi: np.ndarray | None,
    water_roi: list[int],
    actors: list[tuple[np.ndarray, np.ndarray, list[int]]],
    enable_deck: bool = True,
    enable_water: bool = True,
    enable_actors: tuple[bool, bool, bool] = (True, True, True),
    water_allowed_roi: np.ndarray | None = None,
    neighbor8: bool = False,
) -> np.ndarray:
    """Exact linear Rec.709 per-pixel depth-sorted compositor supporting both M1 Lookback and E6 Work formulas."""
    if (not enable_deck) and (not enable_water) and (not any(enable_actors)):
        return plate_u8.copy()

    out = plate_lin.copy()
    if enable_deck and deck_alpha_roi is not None:
        dx0, dy0, drw, drh = deck_roi
        a = deck_alpha_roi[:drh, :drw].astype(np.float32) / 255.0
        if deck_allowed_roi is not None:
            a = np.where(deck_allowed_roi, a, 0.0)
        a3 = a[..., None]
        sub = out[dy0 : dy0 + drh, dx0 : dx0 + drw]
        if deck_mode == "m1_tint":
            out[dy0 : dy0 + drh, dx0 : dx0 + drw] = sub * (1.0 - a3) + (sub * DECK_TINT_T3_M1[None, None, :]) * a3
        else:
            out[dy0 : dy0 + drh, dx0 : dx0 + drw] = sub * (1.0 - a3) + SHADOW_FLOOR_E6_WORK[None, None, :] * a3

    if enable_water and water_rgba_roi is not None:
        wx0, wy0, wrw, wrh = water_roi
        wa = water_rgba_roi[:wrh, :wrw, 3].astype(np.float32) / 255.0
        if water_allowed_roi is not None:
            wa = np.where(water_allowed_roi, wa, 0.0)
        wa3 = wa[..., None]
        wlin = srgb_u8_to_lin(water_rgba_roi[:wrh, :wrw, :3])
        sub = out[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
        out[wy0 : wy0 + wrh, wx0 : wx0 + wrw] = sub * (1.0 - wa3) + wlin * wa3

    active_list = []
    for idx, (rgba_r, rg16_r, roi) in enumerate(actors):
        if enable_actors[idx] and rgba_r is not None:
            z_raw, _ = decode_rg16_depth_id(rg16_r)
            z_r = fill_aa_fringe_depth(z_raw, rgba_r[..., 3], passes=2, neighbor8=neighbor8)
            active_list.append((rgba_r, z_r, roi))
    if not active_list:
        return lin_to_srgb_u8(out)

    ux0 = min(r[0] for _, _, r in active_list)
    uy0 = min(r[1] for _, _, r in active_list)
    ux1 = max(r[0] + r[2] for _, _, r in active_list)
    uy1 = max(r[1] + r[3] for _, _, r in active_list)
    uh, uw = uy1 - uy0, ux1 - ux0
    n_act = len(active_list)
    a_rgb = np.zeros((n_act, uh, uw, 3), dtype=np.float32)
    a_alp = np.zeros((n_act, uh, uw), dtype=np.float32)
    a_z = np.full((n_act, uh, uw), np.inf, dtype=np.float32)
    stat_z_u = static_z_m[uy0:uy1, ux0:ux1]

    for k, (rgba_r, z_r, roi) in enumerate(active_list):
        rx0, ry0, rrw, rrh = roi
        ox, oy = rx0 - ux0, ry0 - uy0
        sub_rgba = rgba_r[:rrh, :rrw]
        sub_z = z_r[:rrh, :rrw]
        vis = (sub_rgba[..., 3] > 0) & (sub_z <= stat_z_u[oy : oy + rrh, ox : ox + rrw] + ZTOL_M)
        a_rgb[k, oy : oy + rrh, ox : ox + rrw] = np.where(vis[..., None], srgb_u8_to_lin(sub_rgba[..., :3]), 0.0)
        a_alp[k, oy : oy + rrh, ox : ox + rrw] = np.where(vis, sub_rgba[..., 3].astype(np.float32) / 255.0, 0.0)
        a_z[k, oy : oy + rrh, ox : ox + rrw] = np.where(vis, sub_z, np.inf)

    order = np.argsort(-a_z, axis=0)
    yy, xx = np.mgrid[0:uh, 0:uw]
    comp_u = out[uy0:uy1, ux0:ux1]
    for rank in range(n_act):
        idx_k = order[rank]
        al = a_alp[idx_k, yy, xx][..., None]
        rgb = a_rgb[idx_k, yy, xx]
        comp_u = comp_u * (1.0 - al) + rgb * al
    out[uy0:uy1, ux0:ux1] = comp_u
    return lin_to_srgb_u8(out)


def audit_lookback_occlusion(
    static_z: np.ndarray,
    static_oid: np.ndarray,
    ship_rg16: np.ndarray,
    ship_roi: list[int],
    worker_rg16: np.ndarray,
    worker_roi: list[int],
    crate_rg16: np.ndarray,
    crate_roi: list[int],
) -> dict:
    """Computes exact 0-AA occlusion breakdown of crate & worker against ship and static geometry in Cam_M1_Lookback."""
    sz_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
    sx0, sy0, srw, srh = ship_roi
    sz_r, _ = decode_rg16_depth_id(ship_rg16)
    sz_full[sy0 : sy0 + srh, sx0 : sx0 + srw] = sz_r[:srh, :srw]

    wz_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
    wx0, wy0, wrw, wrh = worker_roi
    wz_r, w_oid_r = decode_rg16_depth_id(worker_rg16)
    wz_full[wy0 : wy0 + wrh, wx0 : wx0 + wrw] = wz_r[:wrh, :wrw]

    cz_r, c_oid_r = decode_rg16_depth_id(crate_rg16)
    cx0, cy0, crw, crh = crate_roi
    c_valid = (c_oid_r[:crh, :crw] == 201) & np.isfinite(cz_r[:crh, :crw])
    c_stat_z = static_z[cy0 : cy0 + crh, cx0 : cx0 + crw]
    c_ship_z = sz_full[cy0 : cy0 + crh, cx0 : cx0 + crw]
    c_work_z = wz_full[cy0 : cy0 + crh, cx0 : cx0 + crw]

    occ_by_static = c_valid & (c_stat_z + ZTOL_M < cz_r[:crh, :crw])
    occ_by_ship = c_valid & (~occ_by_static) & (c_ship_z < cz_r[:crh, :crw])
    occ_by_worker = c_valid & (~occ_by_static) & (~occ_by_ship) & (c_work_z < cz_r[:crh, :crw])
    c_vis = c_valid & (~occ_by_static) & (~occ_by_ship) & (~occ_by_worker)

    # Worker vs static pilings/occluders (IDs 25=near piles, 26=far piles, 27=props)
    w_valid = (w_oid_r[:wrh, :wrw] >= 101) & np.isfinite(wz_r[:wrh, :wrw])
    w_stat_z = static_z[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    w_stat_id = static_oid[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    w_occ_stat = w_valid & (w_stat_z + ZTOL_M < wz_r[:wrh, :wrw])
    w_occ_piles = w_occ_stat & ((w_stat_id == 25) | (w_stat_id == 26))
    w_ys, w_xs = np.where(w_valid)
    c_ys, c_xs = np.where(c_valid)

    return {
        "crate_0aa_total_px": int(c_valid.sum()),
        "crate_0aa_visible_px": int(c_vis.sum()),
        "crate_0aa_occ_by_ship_rigging_or_hull_px": int(occ_by_ship.sum()),
        "crate_0aa_occ_by_static_px": int(occ_by_static.sum()),
        "crate_0aa_occ_by_worker_px": int(occ_by_worker.sum()),
        "crate_centroid_uv": [round(cx0 + float(c_xs.mean()), 2), round(cy0 + float(c_ys.mean()), 2)] if c_xs.size else None,
        "crate_bbox_uv": [int(cx0 + c_xs.min()), int(cy0 + c_ys.min()), int(cx0 + c_xs.max()), int(cy0 + c_ys.max())] if c_xs.size else None,
        "worker_0aa_total_px": int(w_valid.sum()),
        "worker_0aa_occ_by_static_px": int(w_occ_stat.sum()),
        "worker_0aa_occ_by_piles_px": int(w_occ_piles.sum()),
        "worker_height_px": int(w_ys.max() - w_ys.min() + 1) if w_ys.size else 0,
        "worker_bottom_v_px": int(wy0 + w_ys.max()) if w_ys.size else None,
        "worker_top_v_px": int(wy0 + w_ys.min()) if w_ys.size else None,
    }


def make_id_vis_crop(static_oid, ship_rg16, ship_roi, worker_rg16, worker_roi, crate_rg16, crate_roi, crop_box):
    """Renders crisp color-coded 0-AA ID visualization inside crop_box=(x0,y0,w,h) for visual verification."""
    x0, y0, cw, ch = crop_box
    vis = np.zeros((ch, cw, 3), dtype=np.uint8)
    s_oid = static_oid[y0 : y0 + ch, x0 : x0 + cw]
    # Static background palette
    vis[s_oid == 2] = (34, 58, 66)    # water
    vis[s_oid == 21] = (72, 64, 56)   # shore
    vis[s_oid == 22] = (92, 74, 54)   # jetty deck
    vis[s_oid == 23] = (70, 56, 42)   # fascia
    vis[s_oid == 25] = (230, 145, 70) # near piles (amber)
    vis[s_oid == 26] = (170, 110, 60) # far piles
    vis[(s_oid > 0) & (vis.sum(axis=-1) == 0)] = (48, 52, 58)

    # Depth-sorted dynamic actors overlay (ship=cyan, worker=lime, crate=gold)
    best_z = np.full((ch, cw), np.inf, dtype=np.float32)
    def paint_actor(rg16, roi, color_rgb):
        rx0, ry0, rrw, rrh = roi
        z_r, oid_r = decode_rg16_depth_id(rg16)
        ix0, iy0 = max(x0, rx0), max(y0, ry0)
        ix1, iy1 = min(x0 + cw, rx0 + rrw), min(y0 + ch, ry0 + rrh)
        if ix1 <= ix0 or iy1 <= iy0:
            return
        sub_z = z_r[iy0 - ry0 : iy1 - ry0, ix0 - rx0 : ix1 - rx0]
        sub_m = (oid_r[iy0 - ry0 : iy1 - ry0, ix0 - rx0 : ix1 - rx0] > 0) & np.isfinite(sub_z)
        cur_z = best_z[iy0 - y0 : iy1 - y0, ix0 - x0 : ix1 - x0]
        upd = sub_m & (sub_z < cur_z)
        cur_z[upd] = sub_z[upd]
        sub_vis = vis[iy0 - y0 : iy1 - y0, ix0 - x0 : ix1 - x0]
        sub_vis[upd] = color_rgb

    paint_actor(ship_rg16, ship_roi, (80, 190, 235))
    paint_actor(worker_rg16, worker_roi, (95, 245, 130))
    paint_actor(crate_rg16, crate_roi, (255, 215, 75))
    return vis


def encode_mp4(frame_paths: list[Path], out_mp4: Path, width: int, height: int, fps: int = 24, crf: int = 18) -> dict:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w", options={"movflags": "faststart"})
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": "medium"}
    for p in frame_paths:
        im = Image.open(p).convert("RGB")
        if im.size != (width, height):
            im = im.resize((width, height), Image.Resampling.LANCZOS)
        frame = av.VideoFrame.from_image(im)
        for pkt in stream.encode(frame):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    return {
        "file": out_mp4.name,
        "frames": len(frame_paths),
        "fps": fps,
        "duration_s": round(len(frame_paths) / fps, 3),
        "resolution": [width, height],
        "bytes": out_mp4.stat().st_size,
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["trial7", "full109"], required=True)
    ap.add_argument("--crate-reuse-post", action="store_true", help="Reuse M1 verified post-release crate (f>=120)")
    args = ap.parse_args()

    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    out_dir = args.out_dir.resolve()

    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    m1_man = json.loads((m1_v1 / "meta/m1_dynamic_manifest.json").read_text(encoding="utf-8"))
    rois_m1 = m1_man["roisTopLeftXYWH"]
    ship_roi_m1 = rois_m1["ship"]
    crate_roi_m1 = rois_m1["crate"]
    worker_roi_m1 = rois_m1["worker"]
    deck_roi_m1 = rois_m1["deck"]
    water_roi_m1 = rois_m1["water"]

    # Load E6 replay bundle for exact Work-Cam (Cam_E0_Work) ROIs & paths
    e6_bundle_txt = (e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8")
    e6_bundle = json.loads(e6_bundle_txt.split("=", 1)[1].strip().rstrip(";"))
    e6_frames_by_f = {int(fr["f"]): fr for fr in e6_bundle["frames"]}
    e6_deck_roi = e6_bundle["deckRoi"]
    e6_water_roi = e6_bundle["waterRoi"]

    # Load M1 static assets (read-only)
    m1_plate_u8 = np.asarray(Image.open(m1_v1 / "m1_static/m1_plate.png").convert("RGB"), dtype=np.uint8)
    m1_plate_lin = srgb_u8_to_lin(m1_plate_u8)
    m1_stat_rg16 = np.asarray(Image.open(m1_v1 / "m1_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    m1_stat_z, m1_stat_oid = decode_rg16_depth_id(m1_stat_rg16)
    m1_deck_m = np.asarray(Image.open(m1_v1 / "m1_static/receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    m1_stat_sh = np.asarray(Image.open(m1_v1 / "m1_static/static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127
    dx0, dy0, drw, drh = deck_roi_m1
    m1_deck_eligible = m1_deck_m[dy0 : dy0 + drh, dx0 : dx0 + drw] & (~m1_stat_sh[dy0 : dy0 + drh, dx0 : dx0 + drw])

    # Load E6 Work-Cam static assets (read-only from exp_harbor_e6/layers/replay_assets/static!)
    e6_st_dir = e6_dir / "layers/replay_assets/static"
    e0_plate_u8 = np.asarray(Image.open(e6_st_dir / "plate.png").convert("RGB"), dtype=np.uint8)
    e0_plate_lin = srgb_u8_to_lin(e0_plate_u8)
    e0_stat_rg16 = np.asarray(Image.open(e6_st_dir / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    e0_stat_z, _ = decode_rg16_depth_id(e0_stat_rg16)
    e0_deck_m = np.asarray(Image.open(e6_st_dir / "receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    e0_stat_sh = np.asarray(Image.open(e6_st_dir / "static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127
    e0_water_m = np.asarray(Image.open(e6_st_dir / "water.png").convert("L"), dtype=np.uint8) > 127
    edx0, edy0, edrw, edrh = e6_deck_roi
    e0_deck_eligible = e0_deck_m[edy0 : edy0 + edrh, edx0 : edx0 + edrw] & (~e0_stat_sh[edy0 : edy0 + edrh, edx0 : edx0 + edrw])
    ewx0, ewy0, ewrw, ewrh = e6_water_roi
    e0_water_m_roi = e0_water_m[ewy0 : ewy0 + ewrh, ewx0 : ewx0 + ewrw]

    m2_dyn = out_dir / "layers/m2_lookback_dynamic"
    m2_raw_deck = out_dir / "layers/m2_raw_deck"
    m2_deck_out = m2_dyn / "deck_A_T3_alpha"
    boards_dir = out_dir / "qa/boards"
    comp_m2_dir = out_dir / "data/_comp_m2_lookback"
    comp_e6_dir = out_dir / "data/_comp_e6_work"
    comp_m1_dir = out_dir / "data/_comp_m1_old_lookback"
    stills_dir = out_dir / "stills"
    for d in (m2_deck_out, boards_dir, comp_m2_dir, comp_e6_dir, comp_m1_dir, stills_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Caches
    m1_ship_c, e0_ship_c, e0_e3_crate_c = {}, {}, {}

    def get_m1_ship(saf: int):
        if saf not in m1_ship_c:
            m1_ship_c[saf] = (
                np.asarray(Image.open(m1_v1 / f"m1_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(m1_v1 / f"m1_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        return m1_ship_c[saf]

    def get_m2_crate(caf: int):
        if args.crate_reuse_post and caf >= 120:
            c_dir = m1_v1 / "m1_dynamic"
        else:
            c_dir = m2_dyn
            if not (c_dir / f"crate_rgba/f{caf:03d}.png").exists():
                c_dir = m1_v1 / "m1_dynamic"
        return (
            np.asarray(Image.open(c_dir / f"crate_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
            np.asarray(Image.open(c_dir / f"crate_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
            "reused_m1" if c_dir == (m1_v1 / "m1_dynamic") else "m2_rebaked",
        )

    def compose_m2_lookback(f: int):
        saf = min(f, 92)
        caf = min(f, 136)
        deck_a = pack_m1_t3_deck_alpha(m2_raw_deck / "R0.png", m2_raw_deck / f"R1/f{f:03d}.png", m1_deck_eligible, deck_roi_m1)
        leak = int(np.sum((deck_a > 0) & (~m1_deck_m[dy0 : dy0 + drh, dx0 : dx0 + drw])))
        assert leak == 0, f"Deck shadow leak on f{f:03d}: {leak}"
        Image.fromarray(deck_a, mode="L").save(m2_deck_out / f"f{f:03d}.png", compress_level=6)

        w_rgba = np.asarray(Image.open(m2_dyn / f"worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m2_dyn / f"worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_rgba, c_rg16, c_src = get_m2_crate(caf)
        s_rgba, s_rg16 = get_m1_ship(saf)
        wat_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        comp = composite_frame_linear(
            m1_plate_u8, m1_plate_lin, m1_stat_z,
            deck_a, deck_roi_m1, "m1_tint", m1_deck_eligible,
            wat_rgba, water_roi_m1,
            [(s_rgba, s_rg16, ship_roi_m1), (w_rgba, w_rg16, worker_roi_m1), (c_rgba, c_rg16, crate_roi_m1)],
        )
        return comp, deck_a, (s_rg16, w_rg16, c_rg16), c_src

    def compose_m1_old_lookback(f: int):
        saf = min(f, 92)
        caf = min(f, 136)
        deck_a = np.asarray(Image.open(m1_v1 / f"m1_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m1_v1 / f"m1_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/crate_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_rg16 = np.asarray(Image.open(m1_v1 / f"m1_dynamic/crate_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        s_rgba, s_rg16 = get_m1_ship(saf)
        wat_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        comp = composite_frame_linear(
            m1_plate_u8, m1_plate_lin, m1_stat_z,
            deck_a, deck_roi_m1, "m1_tint", m1_deck_eligible,
            wat_rgba, water_roi_m1,
            [(s_rgba, s_rg16, ship_roi_m1), (w_rgba, w_rg16, worker_roi_m1), (c_rgba, c_rg16, crate_roi_m1)],
        )
        return comp, (s_rg16, w_rg16, c_rg16)

    def compose_e6_work(f: int):
        fr = e6_frames_by_f[f]
        saf = int(fr["shipAssetF"])
        if saf not in e0_ship_c:
            e0_ship_c[saf] = (
                np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/ship_f1_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/rg16_depth/ship/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        s_rgba, s_rg16 = e0_ship_c[saf]
        w_rgba = np.asarray(Image.open(e6_dir / f"layers/worker_e6_f1_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(e6_dir / f"layers/worker_e6_f1_rg16_id/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        if fr["crateUseE6B"]:
            c_rgba = np.asarray(Image.open(e6_dir / f"layers/crate_e6_f1_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(e6_dir / f"layers/crate_e6_f1_rg16_id/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        else:
            caf = int(fr["crateAssetFA"])
            if caf not in e0_e3_crate_c:
                e0_e3_crate_c[caf] = (
                    np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/crate_painterly_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                    np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/rg16_depth/crate/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                )
            c_rgba, c_rg16 = e0_e3_crate_c[caf]
        deck_a = np.asarray(Image.open(e6_dir / f"layers/deck_A_T3_alpha_e6/f{f:03d}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(e6_dir / f"layers/replay_assets/e4/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        return composite_frame_linear(
            e0_plate_u8, e0_plate_lin, e0_stat_z,
            deck_a, e6_deck_roi, "e6_floor", e0_deck_eligible,
            wat_rgba, e6_water_roi,
            [(s_rgba, s_rg16, fr["shipRoi"]), (w_rgba, w_rg16, fr["workerRoiB"]), (c_rgba, c_rg16, fr["crateRoiB"])],
            water_allowed_roi=e0_water_m_roi,
            neighbor8=True,
        )

    # Verify E6 Work-Cam parity against E6's own rendered keyframe f120_B_e6.png!
    e6_f120_ref = np.asarray(Image.open(e6_dir / "layers/keyframes_e6/f120_B_e6.png").convert("RGB"), dtype=np.uint8)
    e6_f120_test = compose_e6_work(120)
    e6_work_parity_max = int(np.max(np.abs(e6_f120_test.astype(np.int16) - e6_f120_ref.astype(np.int16))))
    assert e6_work_parity_max <= 1, f"E6 Work-Cam parity mismatch vs keyframes_e6/f120_B_e6.png: {e6_work_parity_max}"

    # Verify Layer-Off exact 0-LSB clean plate parity on BOTH cameras!
    m1_off = composite_frame_linear(
        m1_plate_u8, m1_plate_lin, m1_stat_z, None, deck_roi_m1, "m1_tint", m1_deck_eligible,
        None, water_roi_m1, [], enable_deck=False, enable_water=False, enable_actors=(False, False, False),
    )
    e0_off = composite_frame_linear(
        e0_plate_u8, e0_plate_lin, e0_stat_z, None, e6_deck_roi, "e6_floor", e0_deck_eligible,
        None, e6_water_roi, [], enable_deck=False, enable_water=False, enable_actors=(False, False, False),
    )
    assert int(np.max(np.abs(m1_off.astype(np.int16) - m1_plate_u8.astype(np.int16)))) == 0
    assert int(np.max(np.abs(e0_off.astype(np.int16) - e0_plate_u8.astype(np.int16)))) == 0

    if args.mode == "trial7":
        trial_stats = {}
        imgs_e6, imgs_m1, imgs_m2, id_m1, id_m2 = {}, {}, {}, {}, {}
        crop_lb = (685, 515, 290, 150)  # Covers ship gunwale/rigging + jetty + worker + crate + pilings + deck shadow!
        crop_wk = (520, 235, 290, 195)  # Covers work-cam ship + worker + crate + pilings

        for f in TRIAL7_FRAMES:
            c_e6 = compose_e6_work(f)
            c_m1, (s1, w1, cr1) = compose_m1_old_lookback(f)
            c_m2, deck2, (s2, w2, cr2), c_src = compose_m2_lookback(f)
            imgs_e6[f] = c_e6
            imgs_m1[f] = c_m1
            imgs_m2[f] = c_m2
            id_m1[f] = make_id_vis_crop(m1_stat_oid, s1, ship_roi_m1, w1, worker_roi_m1, cr1, crate_roi_m1, crop_lb)
            id_m2[f] = make_id_vis_crop(m1_stat_oid, s2, ship_roi_m1, w2, worker_roi_m1, cr2, crate_roi_m1, crop_lb)

            diff_lb = np.abs(c_m2.astype(np.int16) - c_m1.astype(np.int16)).max(axis=-1)
            occ_m2 = audit_lookback_occlusion(m1_stat_z, m1_stat_oid, s2, ship_roi_m1, w2, worker_roi_m1, cr2, crate_roi_m1)
            occ_m1 = audit_lookback_occlusion(m1_stat_z, m1_stat_oid, s1, ship_roi_m1, w1, worker_roi_m1, cr1, crate_roi_m1)
            trial_stats[f"f{f:03d}"] = {
                "crate_layer_source": c_src,
                "m2_vs_m1_diff_px_gt10": int(np.sum(diff_lb > 10)),
                "m2_vs_m1_diff_px_gt25": int(np.sum(diff_lb > 25)),
                "m2_vs_m1_max_abs_diff": int(diff_lb.max()),
                "m2_deck_shadow_active_px": int(np.sum(deck2 > 0)),
                "m2_lookback_occlusion": occ_m2,
                "m1_lookback_occlusion": occ_m1,
            }

        # Check deliberate failure case (f111 legacy E2) & T3 shadow pipeline parity vs frozen M1!
        fail_dir = out_dir / "qa/failure_case_e2_f111"
        fail_meta = json.loads((fail_dir / "failure_pose_check.json").read_text(encoding="utf-8"))
        fail_deck_a = pack_m1_t3_deck_alpha(fail_dir / "deck_raw/R0.png", fail_dir / "deck_raw/R1/f111.png", m1_deck_eligible, deck_roi_m1)
        m1_ref_deck111 = np.asarray(Image.open(m1_v1 / "m1_dynamic/deck_A_T3_alpha/f111.png").convert("L"), dtype=np.uint8)
        t3_shadow_pipeline_parity_max = int(np.max(np.abs(fail_deck_a.astype(np.int16) - m1_ref_deck111.astype(np.int16))))

        fail_w_rgba = np.asarray(Image.open(fail_dir / "worker_rgba/f111.png").convert("RGBA"), dtype=np.uint8)
        fail_w_rg16 = np.asarray(Image.open(fail_dir / "worker_rg16/f111.png").convert("RGBA"), dtype=np.uint8)
        fail_c_rgba = np.asarray(Image.open(fail_dir / "crate_rgba/f111.png").convert("RGBA"), dtype=np.uint8)
        fail_c_rg16 = np.asarray(Image.open(fail_dir / "crate_rg16/f111.png").convert("RGBA"), dtype=np.uint8)
        s92_rgba, s92_rg16 = get_m1_ship(92)
        wat111 = np.asarray(Image.open(m1_v1 / "m1_dynamic/water_V2_rgba/f111.png").convert("RGBA"), dtype=np.uint8)
        comp_fail_111 = composite_frame_linear(
            m1_plate_u8, m1_plate_lin, m1_stat_z,
            fail_deck_a, deck_roi_m1, "m1_tint", m1_deck_eligible,
            wat111, water_roi_m1,
            [(s92_rgba, s92_rg16, ship_roi_m1), (fail_w_rgba, fail_w_rg16, worker_roi_m1), (fail_c_rgba, fail_c_rg16, crate_roi_m1)],
        )
        fail_vs_m1_max = int(np.max(np.abs(comp_fail_111.astype(np.int16) - imgs_m1[111].astype(np.int16))))
        fail_vs_m2_diff = np.abs(comp_fail_111.astype(np.int16) - imgs_m2[111].astype(np.int16)).max(axis=-1)

        # Build Board 1: Normal-size 3-Way Full-Frame Inspection (E6 Work | M1 Old Lookback | M2 New Lookback)
        f_h, f_s, f_m = load_font(22), load_font(14), load_font(13)
        tw, th = 448, 252
        pad, hdr, cap = 10, 62, 26
        bw = pad * 4 + tw * 3
        bh = hdr + len(TRIAL7_FRAMES) * (th + cap + pad) + pad
        b1 = Image.new("RGB", (bw, bh), (14, 18, 16))
        d1 = ImageDraw.Draw(b1)
        d1.text((pad, 10), "M2 试换核验板 1 · 正常画幅三画面交叉对照（左=E6 作业镜 B | 中=M1 旧动作回望 | 右=M2 新动作回望）", fill=(242, 204, 126), font=f_h)
        d1.text((pad, 38), "仅第一列与第三列动作一致可用于新版切镜；先看正常尺寸剪影与动作节奏（f103/111 蓄力下蹲，f120/123 离手跟随，f130 索具遮挡，f136 落凳，f161 空返）", fill=(176, 194, 184), font=f_s)
        labels_7 = {
            103: "f103 减速刹步",
            111: "f111 蓄力最低点 (E6箱心2.067m vs 旧2.390m)",
            120: "f120 离手瞬间 (箱心2.250m)",
            123: "f123 离手跟随回收",
            130: "f130 飞行过索具 (本机位深度遮挡)",
            136: "f136 落定 T7 横凳 (0.650m)",
            161: "f161 转身空返 (消旧E2瞬移尖峰)",
        }
        for r, f in enumerate(TRIAL7_FRAMES):
            by = hdr + r * (th + cap + pad)
            cols = [
                (imgs_e6[f], (235, 130, 120), f"E6 作业镜 B · {labels_7[f]}"),
                (imgs_m1[f], (170, 160, 140), f"M1 旧动作(E2)回望 · 仅旧对照"),
                (imgs_m2[f], (105, 240, 170), f"M2 新动作(E6)回望 · Δ>10px={trial_stats[f'f{f:03d}']['m2_vs_m1_diff_px_gt10']}"),
            ]
            for c_i, (arr, col, txt) in enumerate(cols):
                bx = pad + c_i * (tw + pad)
                b1.paste(Image.fromarray(arr).resize((tw, th), Image.Resampling.LANCZOS), (bx, by))
                d1.rectangle([bx, by, bx + tw - 1, by + th - 1], outline=col, width=2)
                d1.rectangle([bx, by + th, bx + tw - 1, by + th + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
                d1.text((bx + 6, by + th + 5), txt, fill=(232, 236, 228), font=f_m)
        b1.save(boards_dir / "m2_board1_trial7_3way_fullframe.png", optimize=True)

        # Build Board 2: Zoomed Crops + 0-AA ID Visualization (4 cols: E6 Work crop | M1 Old crop | M2 New crop | M2 0-AA ID)
        cw2, ch2 = 340, 180
        bw2 = pad * 5 + cw2 * 4
        bh2 = hdr + len(TRIAL7_FRAMES) * (ch2 + cap + pad) + pad
        b2 = Image.new("RGB", (bw2, bh2), (14, 18, 16))
        d2 = ImageDraw.Draw(b2)
        d2.text((pad, 10), "M2 试换核验板 2 · 局部放大与 0-AA ID/遮挡核对（f103/111/120/123/130/136/161）", fill=(242, 204, 126), font=f_h)
        d2.text((pad, 38), "青=船体与索具 | 绿=E5搬运工 | 金=木箱 | 橙=近岸靠泊桩 | 重点核对：f111下蹲与箱影同步、f130索具挡箱、f136落T7横凳、鞋底与桩前后关系", fill=(176, 194, 184), font=f_s)
        wx0c, wy0c, wwc, whc = crop_wk
        lx0c, ly0c, lwc, lhc = crop_lb
        for r, f in enumerate(TRIAL7_FRAMES):
            by = hdr + r * (ch2 + cap + pad)
            occ = trial_stats[f"f{f:03d}"]["m2_lookback_occlusion"]
            im_wk = Image.fromarray(imgs_e6[f][wy0c : wy0c + whc, wx0c : wx0c + wwc]).resize((cw2, ch2), Image.Resampling.NEAREST)
            im_m1 = Image.fromarray(imgs_m1[f][ly0c : ly0c + lhc, lx0c : lx0c + lwc]).resize((cw2, ch2), Image.Resampling.NEAREST)
            im_m2 = Image.fromarray(imgs_m2[f][ly0c : ly0c + lhc, lx0c : lx0c + lwc]).resize((cw2, ch2), Image.Resampling.NEAREST)
            im_id = Image.fromarray(id_m2[f]).resize((cw2, ch2), Image.Resampling.NEAREST)
            cells = [
                (im_wk, (235, 130, 120), f"f{f:03d} E6 作业近景局部"),
                (im_m1, (170, 160, 140), f"f{f:03d} M1 旧动作回望局部"),
                (im_m2, (105, 240, 170), f"f{f:03d} M2 新动作回望局部 (工高{occ['worker_height_px']}px)"),
                (im_id, (126, 203, 240), f"M2 0-AA ID | 箱可见{occ['crate_0aa_visible_px']}/{occ['crate_0aa_total_px']}px 船挡{occ['crate_0aa_occ_by_ship_rigging_or_hull_px']}"),
            ]
            for ci, (im_c, col, txt) in enumerate(cells):
                bx = pad + ci * (cw2 + pad)
                b2.paste(im_c, (bx, by))
                d2.rectangle([bx, by, bx + cw2 - 1, by + ch2 - 1], outline=col, width=2)
                d2.rectangle([bx, by + ch2, bx + cw2 - 1, by + ch2 + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
                d2.text((bx + 5, by + ch2 + 5), txt, fill=(232, 236, 228), font=f_m)
        b2.save(boards_dir / "m2_board2_trial7_3way_crops_and_id.png", optimize=True)

        # Build Board 3: Deliberate Failure Case f111 (Stale E2 detected by 3D pose check + visual diff)
        fcw, fch = 440, 240
        bw3 = pad * 4 + fcw * 3
        bh3 = hdr + fch + 84
        b3 = Image.new("RGB", (bw3, bh3), (14, 18, 16))
        d3 = ImageDraw.Draw(b3)
        d3.text((pad, 10), "M2 必留反例 · f111 故意误读旧 E2 动作（机器实测抓错 + 修复对照）", fill=(242, 130, 120), font=f_h)
        d3.text((pad, 38), "即使伪造 motionSource.currentProvider 标签，真实三维骨骼求值仍立刻检出骨盆漂移 30.6 cm (Z: 2.424 vs 2.135 m)、箱心漂移 32.4 cm (Z: 2.390 vs 2.067 m)", fill=(205, 195, 188), font=f_s)
        crop_f111_fail = Image.fromarray(comp_fail_111[ly0c : ly0c + lhc, lx0c : lx0c + lwc]).resize((fcw, fch), Image.Resampling.NEAREST)
        crop_f111_pass = Image.fromarray(imgs_m2[111][ly0c : ly0c + lhc, lx0c : lx0c + lwc]).resize((fcw, fch), Image.Resampling.NEAREST)
        diff_crop = fail_vs_m2_diff[ly0c : ly0c + lhc, lx0c : lx0c + lwc]
        heat = np.zeros((lhc, lwc, 3), dtype=np.uint8)
        heat[..., 0] = np.clip(diff_crop * 4, 0, 255)
        heat[..., 1] = np.clip(diff_crop * 1.2, 0, 180)
        heat[..., 2] = np.where(diff_crop > 10, 80, 20)
        crop_f111_heat = Image.fromarray(heat).resize((fcw, fch), Image.Resampling.NEAREST)
        for ci, (im_c, col, txt) in enumerate([
            (crop_f111_fail, (240, 95, 90), "反例 FAIL：故意读回旧 E2 (箱高 2.390 m，站直无蓄力)"),
            (crop_f111_pass, (105, 240, 170), "修复 PASS：实载 E6 新动作 (箱高 2.067 m，屈膝蓄力+影同步)"),
            (crop_f111_heat, (242, 204, 126), f"像素差分热图 (Δ>10px={int(np.sum(fail_vs_m2_diff>10))}, max={int(fail_vs_m2_diff.max())})"),
        ]):
            bx = pad + ci * (fcw + pad)
            by = hdr
            b3.paste(im_c, (bx, by))
            d3.rectangle([bx, by, bx + fcw - 1, by + fch - 1], outline=col, width=2)
            d3.rectangle([bx, by + fch, bx + fcw - 1, by + fch + 28], fill=(24, 24, 26), outline=(55, 55, 60))
            d3.text((bx + 6, by + fch + 7), txt, fill=(236, 236, 232), font=f_m)
        d3.text((pad, hdr + fch + 40), f"自动检测结论: {fail_meta['pose_verification']['verdict']} | T3阴影管线同条件复现误差 vs M1原交付: maxDiff={t3_shadow_pipeline_parity_max} LSB | 合成图 vs M1原交付: maxDiff={fail_vs_m1_max} LSB", fill=(165, 220, 190), font=f_s)
        b3.save(boards_dir / "m2_board3_failure_case_e2_f111.png", optimize=True)

        audit = {
            "schema": "starfire_m2_trial7_audit_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_s": round(time.time() - t0, 2),
            "e6_work_cam_parity_vs_keyframes_e6_max_lsb": e6_work_parity_max,
            "layer_off_clean_plate_parity_max_lsb": {"Cam_M1_Lookback": 0, "Cam_E0_Work": 0},
            "t3_shadow_pipeline_parity_e2_f111_vs_m1_max_lsb": t3_shadow_pipeline_parity_max,
            "deliberate_failure_case_f111": {
                "verdict": fail_meta["pose_verification"]["verdict"],
                "pelvis_diff_m": fail_meta["pose_verification"]["per_frame"]["f111"]["pelvis_diff_m"],
                "wrist_max_diff_m": fail_meta["pose_verification"]["per_frame"]["f111"]["wrist_max_diff_m"],
                "crate_diff_m": fail_meta["pose_verification"]["per_frame"]["f111"]["crate_diff_m"],
                "fail_comp_vs_m1_original_max_lsb": fail_vs_m1_max,
                "fail_comp_vs_m2_new_diff_px_gt10": int(np.sum(fail_vs_m2_diff > 10)),
                "fail_comp_vs_m2_new_max_lsb": int(fail_vs_m2_diff.max()),
            },
            "trial7_frames": trial_stats,
        }
        (out_dir / "qa/m2_trial7_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps(audit, indent=2, ensure_ascii=False))
        return

    # -----------------------------------------------------------------------
    # MODE: full109 (Full 105f loading segment f060..f164 + 4 stills f000,030,204,239)
    # -----------------------------------------------------------------------
    per_frame_diff = {}
    occ_key = {}
    crate_source_counts = {"m2_rebaked": 0, "reused_m1": 0}
    deck_shadow_active = {}

    for f in ALL_109_FRAMES:
        c_m2, deck2, (s2, w2, cr2), c_src = compose_m2_lookback(f)
        c_e6 = compose_e6_work(f)
        c_m1, _ = compose_m1_old_lookback(f)
        crate_source_counts[c_src] = crate_source_counts.get(c_src, 0) + 1
        deck_shadow_active[f"f{f:03d}"] = int(np.sum(deck2 > 0))

        Image.fromarray(c_m2, mode="RGB").save(comp_m2_dir / f"f{f:03d}.png", compress_level=2)
        Image.fromarray(c_e6, mode="RGB").save(comp_e6_dir / f"f{f:03d}.png", compress_level=2)
        Image.fromarray(c_m1, mode="RGB").save(comp_m1_dir / f"f{f:03d}.png", compress_level=2)

        if f in STILL4_FRAMES:
            Image.fromarray(c_e6, mode="RGB").save(stills_dir / f"f{f:03d}_work_e6.png", optimize=True)
            Image.fromarray(c_m2, mode="RGB").save(stills_dir / f"f{f:03d}_lookback_m2.png", optimize=True)

        diff_lb = np.abs(c_m2.astype(np.int16) - c_m1.astype(np.int16)).max(axis=-1)
        wx0, wy0, wrw, wrh = worker_roi_m1
        diff_roi = diff_lb[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
        per_frame_diff[f"f{f:03d}"] = {
            "frame": f,
            "full_frame_diff_px_gt10": int(np.sum(diff_lb > 10)),
            "full_frame_diff_px_gt25": int(np.sum(diff_lb > 25)),
            "full_frame_diff_pct_gt10": round(100.0 * float(np.sum(diff_lb > 10)) / (IMG_W * IMG_H), 4),
            "worker_roi_diff_px_gt10": int(np.sum(diff_roi > 10)),
            "max_abs_diff": int(diff_lb.max()),
        }
        if f in (0, 30, 60, 103, 111, 118, 120, 121, 123, 130, 136, 138, 156, 161, 204, 239):
            occ_key[f"f{f:03d}"] = audit_lookback_occlusion(
                m1_stat_z, m1_stat_oid, s2, ship_roi_m1, w2, worker_roi_m1, cr2, crate_roi_m1
            )

    # Encode unmarked 1.0x (24 fps) MP4 movies for f060..f164 (105 frames = 4.375 s; clip frame 0 == world f060!)
    # Round-trip cut schedule:
    #   f060..f115 (56f): Cam_E0_Work (E6 B: ship docks, worker approaches, brakes, crouches at f111, starts heave)
    #   CUT #1 at f116 (right inside f111..f123!):
    #   f116..f137 (22f): Cam_M1_Lookback (M2 E6: mid-heave -> f120 release -> f121-123 follow-through -> f130 rigging -> f136 T7 landing)
    #   CUT #2 at f138 (right near f136!):
    #   f138..f164 (27f): Cam_E0_Work (E6 B: pivot turnaround & brisk empty return f161, crate steady on T7)
    mov_dir = out_dir / "movies"
    m2_paths = [comp_m2_dir / f"f{f:03d}.png" for f in LOADING_105_FRAMES]
    e6_paths = [comp_e6_dir / f"f{f:03d}.png" for f in LOADING_105_FRAMES]
    m1_paths = [comp_m1_dir / f"f{f:03d}.png" for f in LOADING_105_FRAMES]
    cut_paths = [
        (comp_e6_dir if (f < 116 or f >= 138) else comp_m2_dir) / f"f{f:03d}.png"
        for f in LOADING_105_FRAMES
    ]

    movies_meta = {
        "dual_roundtrip_cut_1080p_unmarked": encode_mp4(cut_paths, mov_dir / "m2_dual_roundtrip_cut_1080p_unmarked.mp4", 1920, 1080, fps=24, crf=18),
        "dual_roundtrip_cut_720p_unmarked": encode_mp4(cut_paths, mov_dir / "m2_dual_roundtrip_cut_720p_unmarked.mp4", 1280, 720, fps=24, crf=18),
        "lookback_m2_e6_1080p_unmarked": encode_mp4(m2_paths, mov_dir / "m2_lookback_e6_1080p_unmarked.mp4", 1920, 1080, fps=24, crf=18),
        "lookback_m2_e6_720p_unmarked": encode_mp4(m2_paths, mov_dir / "m2_lookback_e6_720p_unmarked.mp4", 1280, 720, fps=24, crf=18),
        "work_e6_1080p_unmarked": encode_mp4(e6_paths, mov_dir / "m2_work_e6_1080p_unmarked.mp4", 1920, 1080, fps=24, crf=18),
        "lookback_m1_old_e2_1080p_unmarked": encode_mp4(m1_paths, mov_dir / "m1_lookback_old_e2_1080p_unmarked.mp4", 1920, 1080, fps=24, crf=18),
    }
    cut_schedule = {
        "clip_frame_0_world_frame": 60,
        "clip_total_frames": 105,
        "segment_1_work": "world f060..f115 (clip 0..55, 2.333s) -> Cam_E0_Work (E6 B)",
        "cut_1_world_frame": 116,
        "segment_2_lookback": "world f116..f137 (clip 56..77, 0.917s) -> Cam_M1_Lookback (M2 E6: mid-heave, f120 release, f130 rigging, f136 T7 landing)",
        "cut_2_world_frame": 138,
        "segment_3_work": "world f138..f164 (clip 78..104, 1.125s) -> Cam_E0_Work (E6 B: turnaround & empty return)",
    }

    # Build Board 4: 4 Sampled Stills Dual-Camera Overview (f000, f030, f204, f239)
    f_h, f_s, f_m = load_font(22), load_font(14), load_font(13)
    tw, th = 512, 288
    pad, hdr, cap = 10, 60, 26
    b4 = Image.new("RGB", (pad * 3 + tw * 2, hdr + 4 * (th + cap + pad) + pad), (14, 18, 16))
    d4 = ImageDraw.Draw(b4)
    d4.text((pad, 10), "M2 四个单列抽样静帧双机位对照（f000 / f030 / f204 / f239，不拼凑十秒）", fill=(242, 204, 126), font=f_h)
    d4.text((pad, 36), "左=原作业镜 Cam_E0_Work (E6 B) | 右=新回望镜 Cam_M1_Lookback (M2 E6) | f204/f239 木箱稳留船内 T7 横凳，收步无骨盆落差", fill=(176, 194, 184), font=f_s)
    still_labels = {
        0: "f000 (0.00s) 初始岸边持箱起步、货船进港",
        30: "f030 (1.25s) 栈桥前段持箱负重步态",
        204: "f204 (8.50s) 空手返程上岸（木箱稳留 T7）",
        239: "f239 (9.96s) 末段级联收步静止（零骨盆跳崖）",
    }
    for r, f in enumerate(STILL4_FRAMES):
        by = hdr + r * (th + cap + pad)
        im_w = Image.open(stills_dir / f"f{f:03d}_work_e6.png").resize((tw, th), Image.Resampling.LANCZOS)
        im_l = Image.open(stills_dir / f"f{f:03d}_lookback_m2.png").resize((tw, th), Image.Resampling.LANCZOS)
        b4.paste(im_w, (pad, by))
        b4.paste(im_l, (pad * 2 + tw, by))
        d4.rectangle([pad, by, pad + tw - 1, by + th - 1], outline=(235, 130, 120), width=2)
        d4.rectangle([pad * 2 + tw, by, pad * 2 + tw * 2 - 1, by + th - 1], outline=(105, 240, 170), width=2)
        d4.rectangle([pad, by + th, pad * 2 + tw * 2 - 1, by + th + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
        d4.text((pad + 8, by + th + 5), f"{still_labels[f]}  |  左: Cam_E0_Work   ↔   右: Cam_M1_Lookback", fill=(232, 236, 228), font=f_m)
    b4.save(boards_dir / "m2_board4_4stills_dual.png", optimize=True)

    # Build Board 5: Round-Trip Cut & Loading Sequence Keyframes Dual Board (6 key moments across cut points!)
    pairs5 = [
        (111, "f111 蓄力最低点 (Work->蓄力发力)"),
        (116, "f116 切镜点 #1：Work -> Lookback (上送中段)"),
        (120, "f120 离手瞬间 (Lookback，箱心 2.250m)"),
        (130, "f130 抛物飞行过索具 (Lookback 本机位深度遮挡)"),
        (136, "f136 落定 T7 横凳 (Lookback 触发一次完成事件)"),
        (138, "f138 切镜点 #2：Lookback -> Work (切回近景空返)"),
    ]
    tw5, th5 = 448, 252
    bw5 = pad * 5 + tw5 * 4 + 14
    bh5 = hdr + 3 * (th5 + cap + pad) + pad
    b5 = Image.new("RGB", (bw5, bh5), (14, 18, 16))
    d5 = ImageDraw.Draw(b5)
    d5.text((pad, 10), "M2 装卸短段关键时刻与往返切镜总览（同一世界时刻 · 同一趟 E6 动作）", fill=(242, 204, 126), font=f_h)
    d5.text((pad, 36), "往返无标记片切镜表：f060–115 作业镜 -> f116 切至回望镜 (f116–137 覆盖离手/过索具/落凳) -> f138 切回作业镜 (f138–164 转身空返)", fill=(176, 194, 184), font=f_s)
    for idx, (f, label) in enumerate(pairs5):
        row = idx // 2
        half = idx % 2
        bx = pad + half * (tw5 * 2 + pad * 2 + 14)
        by = hdr + row * (th5 + cap + pad)
        im_w = Image.open(comp_e6_dir / f"f{f:03d}.png").resize((tw5, th5), Image.Resampling.LANCZOS)
        im_l = Image.open(comp_m2_dir / f"f{f:03d}.png").resize((tw5, th5), Image.Resampling.LANCZOS)
        b5.paste(im_w, (bx, by))
        b5.paste(im_l, (bx + tw5 + pad, by))
        d5.rectangle([bx, by, bx + tw5 - 1, by + th5 - 1], outline=(235, 130, 120), width=2)
        d5.rectangle([bx + tw5 + pad, by, bx + tw5 * 2 + pad - 1, by + th5 - 1], outline=(105, 240, 170), width=2)
        d5.rectangle([bx, by + th5, bx + tw5 * 2 + pad - 1, by + th5 + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
        d5.text((bx + 8, by + th5 + 5), f"{label}  |  左: Cam_E0_Work  ↔  右: Cam_M1_Lookback", fill=(232, 236, 228), font=f_m)
    b5.save(boards_dir / "m2_board5_loading_timeline_dual.png", optimize=True)

    # Aggregate diff metrics (M2 vs M1 across loading 105f) for answering Strategic Question 1!
    loading_diffs = [per_frame_diff[f"f{f:03d}"]["full_frame_diff_px_gt10"] for f in LOADING_105_FRAMES]
    heave_diffs = [per_frame_diff[f"f{f:03d}"]["full_frame_diff_px_gt10"] for f in range(103, 126)]
    turn_diffs = [per_frame_diff[f"f{f:03d}"]["full_frame_diff_px_gt10"] for f in range(138, 165)]

    audit_full = {
        "schema": "starfire_m2_full109_audit_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "frames_composited": len(ALL_109_FRAMES),
        "loading_segment": [60, 164],
        "sampled_stills": STILL4_FRAMES,
        "crate_layer_source_counts_across_109f": crate_source_counts,
        "e6_work_cam_parity_vs_keyframes_e6_max_lsb": e6_work_parity_max,
        "layer_off_clean_plate_parity_max_lsb": {"Cam_M1_Lookback": 0, "Cam_E0_Work": 0},
        "m2_vs_m1_lookback_visual_diff_summary": {
            "loading_105f_median_diff_px_gt10": round(float(np.median(loading_diffs)), 1),
            "loading_105f_max_diff_px_gt10": int(max(loading_diffs)),
            "heave_f103_125_median_diff_px_gt10": round(float(np.median(heave_diffs)), 1),
            "heave_f103_125_max_diff_px_gt10": int(max(heave_diffs)),
            "turn_return_f138_164_median_diff_px_gt10": round(float(np.median(turn_diffs)), 1),
            "turn_return_f138_164_max_diff_px_gt10": int(max(turn_diffs)),
            "peak_diff_frame": max(per_frame_diff.values(), key=lambda x: x["full_frame_diff_px_gt10"]),
        },
        "keyframe_occlusion_audit": occ_key,
        "cut_schedule": cut_schedule,
        "movies": movies_meta,
        "per_frame_m2_vs_m1_diff": per_frame_diff,
    }
    (out_dir / "qa/m2_full109_audit.json").write_text(json.dumps(audit_full, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "status": "OK",
        "elapsed_s": audit_full["elapsed_s"],
        "frames_composited": audit_full["frames_composited"],
        "crate_layer_source_counts": crate_source_counts,
        "m2_vs_m1_diff_summary": audit_full["m2_vs_m1_lookback_visual_diff_summary"],
        "f130_occ": occ_key["f130"],
        "f136_occ": occ_key["f136"],
        "movies": {k: {"frames": v["frames"], "bytes": v["bytes"]} for k, v in movies_meta.items()},
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
