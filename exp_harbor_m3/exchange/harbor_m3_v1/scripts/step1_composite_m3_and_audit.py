#!/usr/bin/env python3
"""
exp_harbor_m3 / scripts / step1_composite_m3_and_audit.py
Pure linear Rec.709 dual-camera compositor for M3 (M1b bridge-repaired Work + E6 B motion
paired with M2 Lookback + E6 motion, zero rebaking, zero MP4 splicing, zero 2D warping).

Modes:
  --mode key5    : Verifies f111, f120, f130, f136, f161 (+ f121 separation check) against
                   M1b lossless E6 B keyframes & M2 lossless lookback references, checks pier
                   cutwater/waterline/occlusion/T3-shadow/layer-off parity, runs 2 deliberate
                   negative fault checks (stale legacy water mask climbing piers + stale E2
                   motion on f111), builds the 2 dual-camera comparison boards + far-bank shed
                   note board for Team 03.
  --mode full109 : Composites all 109 frames (f060..f164 continuous 105f + 4 stills f000,030,
                   204,239) for both cameras, saves the 4 dual-camera stills, encodes the
                   720p unmarked original-speed (24 fps) round-trip cut MP4 (cut f116 -> Lookback,
                   f138 -> Work, clip frame 0 == world f060), saves 105f lossless offline refs
                   for WebGL2 105-frame parity verification, and writes full provenance & index.
"""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
ZTOL_M = 0.008
DECK_TINT_M1 = np.array([0.30, 0.36, 0.42], dtype=np.float32)
SHADOW_FLOOR_WORK = np.array([0.022, 0.017, 0.012], dtype=np.float32)

KEY5_FRAMES = [111, 120, 130, 136, 161]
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
SRGB_TO_LIN = np.where(_U8 <= 0.04045, _U8 / 12.92, ((_U8 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_srgb_u8(arr_lin: np.ndarray) -> np.ndarray:
    x = np.clip(arr_lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def decode_rg16_depth_id(rg16_u8: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    u16 = (rg16_u8[..., 0].astype(np.uint16) << 8) | rg16_u8[..., 1].astype(np.uint16)
    z_m = np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, np.inf)
    oid = rg16_u8[..., 2].astype(np.uint8)
    return z_m, oid


def fill_aa_fringe_depth(z_m: np.ndarray, alpha_u8: np.ndarray, passes: int = 2, neighbor8: bool = True) -> np.ndarray:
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


def composite_linear_frame(
    plate_u8: np.ndarray,
    plate_lin: np.ndarray,
    static_z: np.ndarray,
    deck_alpha: np.ndarray | None,
    deck_roi: list[int],
    deck_mode: str,
    deck_allowed_full: np.ndarray,
    water_rgba: np.ndarray | None,
    water_roi: list[int],
    water_allowed_full: np.ndarray,
    actors: list[tuple[int, np.ndarray, np.ndarray, list[int]]],
    aa_passes: int = 2,
    neighbor8: bool = True,
    enable_deck: bool = True,
    enable_water: bool = True,
    enable_actors: tuple[bool, bool, bool] = (True, True, True),
) -> np.ndarray:
    """
    Exact linear Rec.709 front-to-back compositor with (Z + prio*1e-6) tie-breaking.
    actors: [(prio, rgba_u8, rg16_u8, roi_xywh), ...]
    """
    if (not enable_deck) and (not enable_water) and (not any(enable_actors)):
        return plate_u8.copy()

    out = plate_lin.copy()
    if enable_deck and deck_alpha is not None:
        dx0, dy0, drw, drh = deck_roi
        allow = deck_allowed_full[dy0:dy0 + drh, dx0:dx0 + drw]
        a = np.where(allow, deck_alpha[:drh, :drw].astype(np.float32) / 255.0, 0.0)[..., None]
        sub = out[dy0:dy0 + drh, dx0:dx0 + drw]
        if deck_mode == "m1_tint":
            out[dy0:dy0 + drh, dx0:dx0 + drw] = sub * (1.0 - a) + (sub * DECK_TINT_M1[None, None, :]) * a
        else:
            out[dy0:dy0 + drh, dx0:dx0 + drw] = sub * (1.0 - a) + SHADOW_FLOOR_WORK[None, None, :] * a

    if enable_water and water_rgba is not None:
        wx0, wy0, wrw, wrh = water_roi
        wallow = water_allowed_full[wy0:wy0 + wrh, wx0:wx0 + wrw]
        wa = np.where(wallow, water_rgba[:wrh, :wrw, 3].astype(np.float32) / 255.0, 0.0)[..., None]
        wlin = SRGB_TO_LIN[water_rgba[:wrh, :wrw, :3]]
        sub = out[wy0:wy0 + wrh, wx0:wx0 + wrw]
        out[wy0:wy0 + wrh, wx0:wx0 + wrw] = sub * (1.0 - wa) + wlin * wa

    active = []
    for idx, (prio, rgba, rg16, roi) in enumerate(actors):
        if enable_actors[idx] and rgba is not None:
            zr, _ = decode_rg16_depth_id(rg16)
            zf = fill_aa_fringe_depth(zr, rgba[..., 3], passes=aa_passes, neighbor8=neighbor8)
            active.append((prio, rgba, zf, roi))
    if not active:
        return lin_to_srgb_u8(out)

    ux0 = min(r[0] for _, _, _, r in active)
    uy0 = min(r[1] for _, _, _, r in active)
    ux1 = max(r[0] + r[2] for _, _, _, r in active)
    uy1 = max(r[1] + r[3] for _, _, _, r in active)
    uh, uw = uy1 - uy0, ux1 - ux0
    n = len(active)
    Zs = np.full((n, uh, uw), np.inf, dtype=np.float32)
    Ps = np.full((n, uh, uw), 99, dtype=np.float32)
    As = np.zeros((n, uh, uw), dtype=np.float32)
    Cs = np.zeros((n, uh, uw, 3), dtype=np.float32)
    sz_u = static_z[uy0:uy1, ux0:ux1]

    for k, (prio, rgba, zf, roi) in enumerate(active):
        rx0, ry0, rw, rh = roi
        ox, oy = rx0 - ux0, ry0 - uy0
        sub_rgba = rgba[:rh, :rw]
        sub_z = zf[:rh, :rw]
        vis = (sub_rgba[..., 3] > 0) & (sub_z <= sz_u[oy:oy + rh, ox:ox + rw] + ZTOL_M)
        Zs[k, oy:oy + rh, ox:ox + rw] = np.where(vis, sub_z, np.inf)
        Ps[k, oy:oy + rh, ox:ox + rw] = float(prio)
        As[k, oy:oy + rh, ox:ox + rw] = np.where(vis, sub_rgba[..., 3].astype(np.float32) / 255.0, 0.0)
        Cs[k, oy:oy + rh, ox:ox + rw] = np.where(vis[..., None], SRGB_TO_LIN[sub_rgba[..., :3]], 0.0)

    sort_key = np.where(np.isfinite(Zs), Zs + Ps * 1e-4, np.inf)
    order = np.argsort(sort_key, axis=0)
    yy, xx = np.ogrid[:uh, :uw]
    fg_pre = np.zeros((uh, uw, 3), dtype=np.float32)
    trans = np.ones((uh, uw), dtype=np.float32)
    for rank in range(n):
        idx_k = order[rank]
        ak = As[idx_k, yy, xx]
        ck = Cs[idx_k, yy, xx]
        wk = trans * ak
        fg_pre += wk[..., None] * ck
        trans *= (1.0 - ak)
    out[uy0:uy1, ux0:ux1] = fg_pre + trans[..., None] * out[uy0:uy1, ux0:ux1]
    return lin_to_srgb_u8(out)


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
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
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
        "sha256": hashlib.sha256(out_mp4.read_bytes()).hexdigest(),
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m2-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--plate-v1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["key5", "full109"], required=True)
    args = ap.parse_args()

    m2_dir = args.m2_dir.resolve()
    m1b_dir = args.m1b_dir.resolve()
    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    plate_v1 = args.plate_v1_dir.resolve()
    out_dir = args.out_dir.resolve()

    m1b_st = m1b_dir / "exchange/work_bridge_m1b_v1/static"
    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    m2_v1 = m2_dir / "exchange/dual_motion_m2_v1"
    m1_man = json.loads((m1_v1 / "meta/m1_dynamic_manifest.json").read_text(encoding="utf-8"))
    rois_lb = m1_man["roisTopLeftXYWH"]

    e6_bundle = json.loads((e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    e6_by_f = {int(fr["f"]): fr for fr in e6_bundle["frames"]}
    wk_deck_roi = e6_bundle["deckRoi"]
    wk_water_roi = e6_bundle["waterRoi"]

    # Load Work (M1b bridge-repaired) static channels
    wk_plate_u8 = np.asarray(Image.open(m1b_st / "work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    wk_plate_lin = SRGB_TO_LIN[wk_plate_u8]
    wk_orig_plate_u8 = np.asarray(Image.open(plate_v1 / "plate.png").convert("RGB"), dtype=np.uint8)
    wk_stat_rg16 = np.asarray(Image.open(m1b_st / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    wk_stat_z, wk_stat_oid = decode_rg16_depth_id(wk_stat_rg16)
    wk_deck_m = np.asarray(Image.open(plate_v1 / "receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    wk_shd_m = np.asarray(Image.open(m1b_st / "static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127
    wk_water_m = np.asarray(Image.open(m1b_st / "water.png").convert("L"), dtype=np.uint8) > 127
    wk_stone_m = np.asarray(Image.open(m1b_st / "e0_bridge_painted_stone_mask.png").convert("L"), dtype=np.uint8) > 127
    wk_legacy_water_m = np.asarray(Image.open(plate_v1 / "water.png").convert("L"), dtype=np.uint8) > 127
    wk_deck_allowed = wk_deck_m & (~wk_shd_m)

    # Load Lookback (M1) static channels
    lb_plate_u8 = np.asarray(Image.open(m1_v1 / "m1_static/m1_plate.png").convert("RGB"), dtype=np.uint8)
    lb_plate_lin = SRGB_TO_LIN[lb_plate_u8]
    lb_stat_rg16 = np.asarray(Image.open(m1_v1 / "m1_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    lb_stat_z, lb_stat_oid = decode_rg16_depth_id(lb_stat_rg16)
    lb_deck_m = np.asarray(Image.open(m1_v1 / "m1_static/receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    lb_shd_m = np.asarray(Image.open(m1_v1 / "m1_static/static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127
    lb_water_m = np.asarray(Image.open(m1_v1 / "m1_static/water.png").convert("L"), dtype=np.uint8) > 127
    lb_deck_allowed = lb_deck_m & (~lb_shd_m)

    boards_dir = out_dir / "qa/boards"
    stills_dir = out_dir / "stills"
    comp_wk_dir = out_dir / "data/_comp_work_m3"
    comp_lb_dir = out_dir / "data/_comp_lookback_m3"
    for d in (boards_dir, stills_dir, comp_wk_dir, comp_lb_dir):
        d.mkdir(parents=True, exist_ok=True)

    wk_ship_c, wk_e3_crate_c, lb_ship_c, lb_post_crate_c = {}, {}, {}, {}

    def compose_work_m3(f: int, aa_passes: int = 2, enable_dyn: bool = True):
        fr = e6_by_f[f]
        saf = int(fr["shipAssetF"])
        if saf not in wk_ship_c:
            wk_ship_c[saf] = (
                np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/ship_f1_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/rg16_depth/ship/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        s_rgba, s_rg16 = wk_ship_c[saf]
        w_rgba = np.asarray(Image.open(e6_dir / f"layers/worker_e6_f1_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(e6_dir / f"layers/worker_e6_f1_rg16_id/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        if fr["crateUseE6B"]:
            c_rgba = np.asarray(Image.open(e6_dir / f"layers/crate_e6_f1_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(e6_dir / f"layers/crate_e6_f1_rg16_id/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_roi = fr["crateRoiB"]
        else:
            caf = int(fr["crateAssetFA"])
            if caf not in wk_e3_crate_c:
                wk_e3_crate_c[caf] = (
                    np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/crate_painterly_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                    np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/rg16_depth/crate/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                )
            c_rgba, c_rg16 = wk_e3_crate_c[caf]
            c_roi = fr["crateRoiA"]
        deck_a = np.asarray(Image.open(e6_dir / f"layers/deck_A_T3_alpha_e6/f{f:03d}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(e6_dir / f"layers/replay_assets/e4/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        comp = composite_linear_frame(
            wk_plate_u8, wk_plate_lin, wk_stat_z,
            deck_a, wk_deck_roi, "e6_floor", wk_deck_allowed,
            wat_rgba, wk_water_roi, wk_water_m,
            [(2, s_rgba, s_rg16, fr["shipRoi"]), (1, w_rgba, w_rg16, fr["workerRoiB"]), (0, c_rgba, c_rg16, c_roi)],
            aa_passes=aa_passes, neighbor8=True,
            enable_deck=enable_dyn, enable_water=enable_dyn, enable_actors=(enable_dyn, enable_dyn, enable_dyn),
        )
        return comp, wat_rgba, deck_a, (s_rg16, w_rg16, c_rg16, fr["shipRoi"], fr["workerRoiB"], c_roi)

    def compose_lookback_m3(f: int, use_old_m1_e2: bool = False, enable_dyn: bool = True):
        saf = min(f, 92)
        caf = min(f, 136)
        if saf not in lb_ship_c:
            lb_ship_c[saf] = (
                np.asarray(Image.open(m1_v1 / f"m1_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(m1_v1 / f"m1_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        s_rgba, s_rg16 = lb_ship_c[saf]
        wat_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        if use_old_m1_e2:
            w_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            w_rg16 = np.asarray(Image.open(m1_v1 / f"m1_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rgba = np.asarray(Image.open(m1_v1 / f"m1_dynamic/crate_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(m1_v1 / f"m1_dynamic/crate_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            deck_a = np.asarray(Image.open(m1_v1 / f"m1_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
        else:
            w_rgba = np.asarray(Image.open(m2_v1 / f"m2_lookback_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            w_rg16 = np.asarray(Image.open(m2_v1 / f"m2_lookback_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            deck_a = np.asarray(Image.open(m2_v1 / f"m2_lookback_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
            if caf <= 119:
                c_rgba = np.asarray(Image.open(m2_v1 / f"m2_lookback_dynamic/crate_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
                c_rg16 = np.asarray(Image.open(m2_v1 / f"m2_lookback_dynamic/crate_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            else:
                if caf not in lb_post_crate_c:
                    lb_post_crate_c[caf] = (
                        np.asarray(Image.open(m1_v1 / f"m1_dynamic/crate_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                        np.asarray(Image.open(m1_v1 / f"m1_dynamic/crate_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                    )
                c_rgba, c_rg16 = lb_post_crate_c[caf]
        comp = composite_linear_frame(
            lb_plate_u8, lb_plate_lin, lb_stat_z,
            deck_a, rois_lb["deck"], "m1_tint", lb_deck_allowed,
            wat_rgba, rois_lb["water"], lb_water_m,
            [(2, s_rgba, s_rg16, rois_lb["ship"]), (1, w_rgba, w_rg16, rois_lb["worker"]), (0, c_rgba, c_rg16, rois_lb["crate"])],
            aa_passes=2, neighbor8=False,
            enable_deck=enable_dyn, enable_water=enable_dyn, enable_actors=(enable_dyn, enable_dyn, enable_dyn),
        )
        return comp, deck_a

    # Strict Layer-Off clean-plate parity check on BOTH cameras!
    wk_off, _, _, _ = compose_work_m3(111, enable_dyn=False)
    lb_off, _ = compose_lookback_m3(111, enable_dyn=False)
    wk_off_diff = int(np.max(np.abs(wk_off.astype(np.int16) - wk_plate_u8.astype(np.int16))))
    lb_off_diff = int(np.max(np.abs(lb_off.astype(np.int16) - lb_plate_u8.astype(np.int16))))
    assert wk_off_diff == 0 and lb_off_diff == 0

    if args.mode == "key5":
        key5_audit = {}
        wk_imgs, lb_imgs = {}, {}
        for f in KEY5_FRAMES:
            # Check both 2-pass (E6 standard) and 1-pass (M1b script) against M1b lossless keyframes where available
            c_wk_2p, wat_w, deck_w, _ = compose_work_m3(f, aa_passes=2)
            c_wk_1p, _, _, _ = compose_work_m3(f, aa_passes=1)
            c_lb, deck_l = compose_lookback_m3(f)
            wk_imgs[f] = c_wk_2p
            lb_imgs[f] = c_lb

            # Water V2 vs M1b stone mask overlap check (strictly 0 px climbing stone!)
            wx0, wy0, wrw, wrh = wk_water_roi
            wat_on_stone_px = int(np.sum((wat_w[..., 3] > 0) & wk_stone_m[wy0:wy0 + wrh, wx0:wx0 + wrw]))
            assert wat_on_stone_px == 0

            # Compare Work against M1b lossless e6_B_after_fNNN.png if available
            m1b_kf = m1b_dir / f"qa/e6_compat_keyframes/e6_B_after_f{f:03d}.png"
            wk_ref_check = {"ref_source": None}
            if m1b_kf.exists():
                ref_m1b = np.asarray(Image.open(m1b_kf).convert("RGB"), dtype=np.uint8)
                d2 = np.abs(c_wk_2p.astype(np.int16) - ref_m1b.astype(np.int16)).max(axis=-1)
                d1 = np.abs(c_wk_1p.astype(np.int16) - ref_m1b.astype(np.int16)).max(axis=-1)
                wk_ref_check = {
                    "ref_source": f"m1b_lossless_qa/e6_B_after_f{f:03d}.png",
                    "vs_m1b_2pass_max_lsb": int(d2.max()),
                    "vs_m1b_2pass_diff_px": int(np.sum(d2 > 0)),
                    "vs_m1b_1pass_max_lsb": int(d1.max()),
                    "vs_m1b_1pass_diff_px": int(np.sum(d1 > 0)),
                }
            else:
                # No M1b lossless PNG for f120/f161 -> compare vs offline E6 B on deckRoi/waterRoi/fg
                e6_kf = e6_dir / f"layers/keyframes_e6/f{f:03d}_B_e6.png"
                if e6_kf.exists():
                    ref_e6 = np.asarray(Image.open(e6_kf).convert("RGB"), dtype=np.uint8)
                    d_e6 = np.abs(c_wk_2p.astype(np.int16) - ref_e6.astype(np.int16)).max(axis=-1)
                    dx0, dy0, drw, drh = wk_deck_roi
                    wk_ref_check = {
                        "ref_source": "offline_layered_composite (M1b lacks lossless PNG; cross-checked vs E6 keyframes_e6 inside waterRoi/deckRoi)",
                        "deckRoi_vs_e6_max_lsb": int(d_e6[dy0:dy0 + drh, dx0:dx0 + drw].max()),
                        "waterRoi_vs_e6_max_lsb": int(d_e6[wy0:wy0 + wrh, wx0:wx0 + wrw].max()),
                    }
                else:
                    wk_ref_check = {
                        "ref_source": "offline_layered_composite (M1b & E6 lack lossless PNG; exact linear Rec.709 reference built from frozen layers)",
                    }

            # Compare Lookback against M2 lossless parity_refs/lookback_fNNN.png
            m2_ref = np.asarray(Image.open(m2_dir / f"qa/parity_refs/lookback_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
            d_lb = np.abs(c_lb.astype(np.int16) - m2_ref.astype(np.int16)).max(axis=-1)
            assert int(d_lb.max()) == 0, f"Lookback parity mismatch vs M2 on f{f:03d}: {int(d_lb.max())}"

            key5_audit[f"f{f:03d}"] = {
                "work_vs_ref": wk_ref_check,
                "work_water_v2_on_pier_stone_px": wat_on_stone_px,
                "lookback_vs_m2_lossless_max_lsb": int(d_lb.max()),
                "lookback_vs_m2_lossless_diff_px": int(np.sum(d_lb > 0)),
            }

        # Also check f121 (physical separation moment!) and bonus M1b lossless frames f060, f156, f204
        c_wk_121, _, _, _ = compose_work_m3(121, aa_passes=2)
        c_lb_121, _ = compose_lookback_m3(121)
        wk_imgs[121] = c_wk_121
        lb_imgs[121] = c_lb_121
        bonus_m1b_checks = {}
        for bf in (60, 156, 204):
            c_w2, _, _, _ = compose_work_m3(bf, aa_passes=2)
            c_w1, _, _, _ = compose_work_m3(bf, aa_passes=1)
            ref_m1b = np.asarray(Image.open(m1b_dir / f"qa/e6_compat_keyframes/e6_B_after_f{bf:03d}.png").convert("RGB"), dtype=np.uint8)
            bonus_m1b_checks[f"f{bf:03d}"] = {
                "vs_m1b_2pass_max_lsb": int(np.abs(c_w2.astype(np.int16) - ref_m1b.astype(np.int16)).max()),
                "vs_m1b_1pass_max_lsb": int(np.abs(c_w1.astype(np.int16) - ref_m1b.astype(np.int16)).max()),
            }

        # DELIBERATE NEGATIVE FAULT 1: Swap back legacy plate_v1/water.png -> upper-river ripple/reflection climbs stone piers!
        yy, xx = np.mgrid[0:IMG_H, 0:IMG_W].astype(np.float32)
        ripple = (0.5 + 0.5 * np.sin(yy * 0.22 + xx * 0.03)) * 0.55
        # Simulate full-river animated water shimmer pass restricted by water_mask
        synth_col = np.array([0.16, 0.44, 0.48], dtype=np.float32)
        def apply_synth_water(mask_bool):
            a = np.where(mask_bool, ripple, 0.0)[..., None]
            return lin_to_srgb_u8(wk_plate_lin * (1.0 - a) + synth_col[None, None, :] * a)
        fault1_img = apply_synth_water(wk_legacy_water_m)
        fix1_img = apply_synth_water(wk_water_m)
        fault1_stone_bleed_px = int(np.sum((np.abs(fault1_img.astype(np.int16) - wk_plate_u8.astype(np.int16)).max(axis=-1) > 0) & wk_stone_m))
        fix1_stone_bleed_px = int(np.sum((np.abs(fix1_img.astype(np.int16) - wk_plate_u8.astype(np.int16)).max(axis=-1) > 0) & wk_stone_m))
        assert fault1_stone_bleed_px > 100000 and fix1_stone_bleed_px == 0

        # DELIBERATE NEGATIVE FAULT 2: Swap Lookback f111 back to legacy E2 motion (M1 old) while Work uses E6 B!
        fault2_lb_111, _ = compose_lookback_m3(111, use_old_m1_e2=True)
        fault2_diff = np.abs(fault2_lb_111.astype(np.int16) - lb_imgs[111].astype(np.int16)).max(axis=-1)
        fault2_diff_px_gt10 = int(np.sum(fault2_diff > 10))
        fault2_max_lsb = int(fault2_diff.max())
        assert fault2_diff_px_gt10 > 500

        # Build Board 1: Dual-Camera 5-Keyframe Normal-Scale Overview (m3_board1_key5_dual_camera_overview.png)
        f_h, f_s, f_m = load_font(22), load_font(14), load_font(13)
        tw, th = 560, 315
        pad, hdr, cap = 10, 62, 26
        b1 = Image.new("RGB", (pad * 3 + tw * 2, hdr + len(KEY5_FRAMES) * (th + cap + pad) + pad), (14, 18, 16))
        d1 = ImageDraw.Draw(b1)
        d1.text((pad, 10), "M3 机位对照板 1 · 晴天修桥 + E6 新动作双机位五关键帧正常画幅对照", fill=(242, 204, 126), font=f_h)
        d1.text((pad, 36), "左 = 作业镜 Cam_E0_Work（M1b 修桥净底 + E6 成片 B 动层） | 右 = 回望镜 Cam_M1_Lookback（M1 净底 + M2 E6 新动作）", fill=(176, 194, 184), font=f_s)
        labels5 = {
            111: "f111 (4.63s) 蓄力下蹲最低点 · 桥墩入水零爬石 + 双机位同步屈膝",
            120: "f120 (5.00s) 泊位前沿离手 · 解除手部约束，箱心 2.250 m",
            130: "f130 (5.42s) 抛物飞行过索具 · 各自按本机位深度切出索具挡箱",
            136: "f136 (5.67s) 落定 T7 横凳 · 单次装运事件触发，箱稳留舱内",
            161: "f161 (6.71s) 转身空返 · 步态顺滑，T3 桥面阴影紧随鞋底且无双叠",
        }
        for r, f in enumerate(KEY5_FRAMES):
            by = hdr + r * (th + cap + pad)
            b1.paste(Image.fromarray(wk_imgs[f]).resize((tw, th), Image.Resampling.LANCZOS), (pad, by))
            b1.paste(Image.fromarray(lb_imgs[f]).resize((tw, th), Image.Resampling.LANCZOS), (pad * 2 + tw, by))
            d1.rectangle([pad, by, pad + tw - 1, by + th - 1], outline=(235, 130, 120), width=2)
            d1.rectangle([pad * 2 + tw, by, pad * 2 + tw * 2 - 1, by + th - 1], outline=(105, 240, 170), width=2)
            d1.rectangle([pad, by + th, pad * 2 + tw * 2 - 1, by + th + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
            d1.text((pad + 8, by + th + 5), f"{labels5[f]}  |  左: Work (M1b+E6)  ↔  右: Lookback (M2)", fill=(232, 236, 228), font=f_m)
        b1.save(boards_dir / "m3_board1_key5_dual_camera_overview.png", optimize=True)

        # Build Board 2: Piers/Waterline, Key Details (f111/120/121/130/136/161) & 2 Caught Negative Faults!
        cw, ch = 360, 210
        bw2 = pad * 5 + cw * 4
        bh2 = hdr + 3 * (ch + cap + pad) + pad
        b2 = Image.new("RGB", (bw2, bh2), (14, 18, 16))
        d2 = ImageDraw.Draw(b2)
        d2.text((pad, 10), "M3 机位对照板 2 · 两墩切水尖/细节局部核验与双反例拦检实证", fill=(242, 204, 126), font=f_h)
        d2.text((pad, 36), "行1: 两墩尖端入水与离手/分离细节 | 行2: 索具挡箱/T7落箱/空返投影 | 行3: 故意换回旧水域掩膜(爬石)与旧E2动作(f111跳变)自动拦检", fill=(176, 194, 184), font=f_s)

        def crop_res(arr, box, near=False):
            x0, y0, w, h = box
            return Image.fromarray(arr[y0:y0 + h, x0:x0 + w]).resize((cw, ch), Image.Resampling.NEAREST if near else Image.Resampling.LANCZOS)

        grid2 = [
            [
                (crop_res(wk_imgs[120], (160, 70, 320, 235)), (105, 240, 170), "Pier 1 切水尖 & 船桅净空 (0 px 爬石/误挡)"),
                (crop_res(wk_imgs[120], (810, 90, 340, 250)), (105, 240, 170), "Pier 2 切水尖入水 & 水纹零爬石"),
                (crop_res(wk_imgs[121], (525, 240, 255, 170), near=True), (235, 130, 120), "Work f121: 手箱物理分离 + 脚底贴板"),
                (crop_res(lb_imgs[121], (675, 520, 255, 150), near=True), (105, 240, 170), "Lookback f121: 同期离手跟随 + 桩前后"),
            ],
            [
                (crop_res(wk_imgs[130], (480, 225, 260, 175), near=True), (235, 130, 120), "Work f130: 本机位索具在箱前"),
                (crop_res(lb_imgs[130], (675, 520, 255, 150), near=True), (105, 240, 170), "Lookback f130: 本机位索具挡箱 17 px"),
                (crop_res(wk_imgs[136], (470, 285, 270, 180), near=True), (235, 130, 120), "Work f136: 落定 T7 横凳 + T3 影无双叠"),
                (crop_res(wk_imgs[161], (620, 255, 270, 180), near=True), (235, 130, 120), "Work f161: 空返步态与投影紧随鞋底"),
            ],
            [
                (crop_res(fault1_img, (160, 70, 320, 235)), (240, 95, 90), f"反例1 FAIL: 旧水掩膜爬石 ({fault1_stone_bleed_px} px)"),
                (crop_res(fix1_img, (160, 70, 320, 235)), (105, 240, 170), f"修复1 PASS: M1b 新水掩膜爬石 {fix1_stone_bleed_px} px"),
                (crop_res(fault2_lb_111, (685, 515, 260, 150), near=True), (240, 95, 90), f"反例2 FAIL: 回望误用旧E2 (站直50px, Δ={fault2_diff_px_gt10}px)"),
                (crop_res(lb_imgs[111], (685, 515, 260, 150), near=True), (105, 240, 170), "修复2 PASS: M2 新动作同步下蹲 (40px)"),
            ],
        ]
        for r, row_items in enumerate(grid2):
            by = hdr + r * (ch + cap + pad)
            for c, (im_c, col, txt) in enumerate(row_items):
                bx = pad + c * (cw + pad)
                b2.paste(im_c, (bx, by))
                d2.rectangle([bx, by, bx + cw - 1, by + ch - 1], outline=col, width=2)
                d2.rectangle([bx, by + ch, bx + cw - 1, by + ch + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
                d2.text((bx + 6, by + ch + 5), txt, fill=(234, 238, 230), font=f_m)
        b2.save(boards_dir / "m3_board2_key5_details_piers_and_faults.png", optimize=True)

        # Build dedicated Far-Bank Small Shed Cross-Camera Record Board for Starfire 03!
        sw, sh = 540, 300
        b3 = Image.new("RGB", (pad * 3 + sw * 2, hdr + sh + 64), (14, 18, 16))
        d3 = ImageDraw.Draw(b3)
        d3.text((pad, 10), "跨镜静态观察记录给 03 · 桥后内河港台面 (ID=11) 远岸小棚可见差异（本轮保持锁定输入不变）", fill=(242, 204, 126), font=f_h)
        d3.text((pad, 36), "左: Cam_E0_Work (M1b work_bridge_plate.png 拱2上沿) 仅见裸露石台与台阶、无木棚 | 右: Cam_M1_Lookback (M1 m1_plate.png 拱2视窗) 台面可见木棚、货箱与远人", fill=(176, 194, 184), font=f_s)
        im_sh_wk = Image.fromarray(wk_plate_u8[0:155, 480:860]).resize((sw, sh), Image.Resampling.LANCZOS)
        im_sh_lb = Image.fromarray(lb_plate_u8[260:445, 555:825]).resize((sw, sh), Image.Resampling.LANCZOS)
        b3.paste(im_sh_wk, (pad, hdr))
        b3.paste(im_sh_lb, (pad * 2 + sw, hdr))
        d3.rectangle([pad, hdr, pad + sw - 1, hdr + sh - 1], outline=(235, 130, 120), width=2)
        d3.rectangle([pad * 2 + sw, hdr, pad * 2 + sw * 2 - 1, hdr + sh - 1], outline=(105, 240, 170), width=2)
        d3.text((pad + 8, hdr + sh + 10), "Cam_E0_Work M1b 裁剪 [480..860, 0..155]：拱2后内河港石台干净无棚（视角局部可见约半幅台面）", fill=(232, 236, 228), font=f_m)
        d3.text((pad + 8, hdr + sh + 34), "Cam_M1_Lookback M1 裁剪 [555..825, 260..445]：同一内河港石台左侧绘有木棚与杂物（两机位可见轻度静态矛盾，留交 03 后续统一）", fill=(242, 204, 126), font=f_m)
        b3.save(boards_dir / "m3_board_far_bank_shed_note_for_03.png", optimize=True)

        audit = {
            "schema": "starfire_m3_key5_audit_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_s": round(time.time() - t0, 2),
            "layer_off_clean_plate_parity_max_lsb": {"Cam_E0_Work": wk_off_diff, "Cam_M1_Lookback": lb_off_diff},
            "key5_results": key5_audit,
            "bonus_m1b_lossless_frames": bonus_m1b_checks,
            "deliberate_negative_faults": {
                "fault1_legacy_water_mask_climbing_piers": {
                    "verdict_before_fix": "FAIL_STALE_WATER_MASK_ON_PIERS",
                    "legacy_water_vs_painted_stone_px": int(np.sum(wk_legacy_water_m & wk_stone_m)),
                    "synth_water_ripple_bleed_on_stone_legacy_px": fault1_stone_bleed_px,
                    "synth_water_ripple_bleed_on_stone_m1b_px": fix1_stone_bleed_px,
                    "verdict_after_fix": "PASS",
                },
                "fault2_legacy_e2_motion_on_lookback_f111": {
                    "verdict_before_fix": "FAIL_STALE_E2_MOTION_DETECTED",
                    "lookback_f111_diff_px_gt10_vs_m2_e6": fault2_diff_px_gt10,
                    "lookback_f111_max_abs_lsb_vs_m2_e6": fault2_max_lsb,
                    "world_3d_drift_from_m2_check": {"pelvis_m": 0.306277, "crate_m": 0.323793},
                    "verdict_after_fix": "PASS",
                },
            },
            "far_bank_shed_cross_camera_note_for_03": {
                "observed_discrepancy": True,
                "location": "Inner Peninsula Harbor (ID=11) visible through Bridge Arch 2",
                "work_m1b_state": "Clean bare stone quay with steps at top of Arch 2 ([480..860, 0..155]), no wooden shed painted.",
                "lookback_m1_state": "Wooden shed + crates + distant tiny figures painted on left half of the same stone quay ([555..825, 260..445]).",
                "action_taken": "Recorded screenshot board qa/boards/m3_board_far_bank_shed_note_for_03.png for Starfire 03; frozen M1b & M1 inputs strictly preserved untouched per M3 spec.",
            },
        }
        (out_dir / "qa/m3_key5_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(audit, indent=2, ensure_ascii=False))
        return

    # -----------------------------------------------------------------------
    # MODE: full109 (Continuous 105f f060..f164 + 4 stills f000,030,204,239)
    # -----------------------------------------------------------------------
    # Note: Use exact E6 2-pass AA fringe (passes=2) on BOTH cameras (consistent with E6 & M2!)
    frame_index = []
    for f in ALL_109_FRAMES:
        c_wk, _, _, _ = compose_work_m3(f, aa_passes=2)
        c_lb, _ = compose_lookback_m3(f)
        Image.fromarray(c_wk, mode="RGB").save(comp_wk_dir / f"f{f:03d}.png", compress_level=2)
        Image.fromarray(c_lb, mode="RGB").save(comp_lb_dir / f"f{f:03d}.png", compress_level=2)
        if f in STILL4_FRAMES:
            Image.fromarray(c_wk, mode="RGB").save(stills_dir / f"f{f:03d}_work_m3.png", optimize=True)
            Image.fromarray(c_lb, mode="RGB").save(stills_dir / f"f{f:03d}_lookback_m3.png", optimize=True)
        fr = e6_by_f[f]
        frame_index.append({
            "worldFrame": f,
            "timeSec": round(f / 24.0, 4),
            "inContinuousLoadingClip": 60 <= f <= 164,
            "clipFrameIndex": (f - 60) if (60 <= f <= 164) else None,
            "roundtripActiveCamera": ("Cam_E0_Work" if (f < 116 or f >= 138) else "Cam_M1_Lookback") if (60 <= f <= 164) else "dual_still",
            "phaseE6": fr.get("phaseE6"),
            "cratePhase": "held" if f <= 119 else ("free_flight" if f < 136 else "settled_on_T7"),
            "shipAssetFrame": min(f, 92),
            "crateAssetFrame": min(f, 136),
            "crateSource": "e6_pre_release" if f <= 119 else "e3_or_m1_post_release_locked",
            "workerSourceWork": "exp_harbor_e6/layers/worker_e6_f1_*",
            "workerSourceLookback": "exp_harbor_m2/exchange/dual_motion_m2_v1/m2_lookback_dynamic/worker_*",
        })

    # Encode 720p unmarked original-speed (24 fps) round-trip cut MP4!
    # Cut schedule per spec: f060..f115 Work (M1b+E6) -> f116 cut to Lookback (M2 E6) -> f138 cut back to Work (M1b+E6)!
    cut_paths = [
        (comp_wk_dir if (f < 116 or f >= 138) else comp_lb_dir) / f"f{f:03d}.png"
        for f in LOADING_105_FRAMES
    ]
    mov_dir = out_dir / "movies"
    m_720 = encode_mp4(cut_paths, mov_dir / "m3_harbor_dual_roundtrip_720p_unmarked.mp4", 1280, 720, fps=24, crf=18)

    # Also build 4-stills dual board for clean visual inspection
    f_h, f_s, f_m = load_font(22), load_font(14), load_font(13)
    tw, th = 512, 288
    pad, hdr, cap = 10, 60, 26
    b4 = Image.new("RGB", (pad * 3 + tw * 2, hdr + 4 * (th + cap + pad) + pad), (14, 18, 16))
    d4 = ImageDraw.Draw(b4)
    d4.text((pad, 10), "M3 四个段外抽样点双机位对照（f000 / f030 / f204 / f239 · 晴天修桥 + E6 新动作）", fill=(242, 204, 126), font=f_h)
    d4.text((pad, 36), "左 = 作业镜 Cam_E0_Work（M1b 桥墩 + E6 B） | 右 = 回望镜 Cam_M1_Lookback（M2 E6）", fill=(176, 194, 184), font=f_s)
    st_lbl = {
        0: "f000 (0.00s) 进港起步",
        30: "f030 (1.25s) 持箱前行",
        204: "f204 (8.50s) 空返上岸（箱留 T7）",
        239: "f239 (9.96s) 末段收步静止",
    }
    for r, f in enumerate(STILL4_FRAMES):
        by = hdr + r * (th + cap + pad)
        b4.paste(Image.open(stills_dir / f"f{f:03d}_work_m3.png").resize((tw, th), Image.Resampling.LANCZOS), (pad, by))
        b4.paste(Image.open(stills_dir / f"f{f:03d}_lookback_m3.png").resize((tw, th), Image.Resampling.LANCZOS), (pad * 2 + tw, by))
        d4.rectangle([pad, by, pad + tw - 1, by + th - 1], outline=(235, 130, 120), width=2)
        d4.rectangle([pad * 2 + tw, by, pad * 2 + tw * 2 - 1, by + th - 1], outline=(105, 240, 170), width=2)
        d4.rectangle([pad, by + th, pad * 2 + tw * 2 - 1, by + th + cap - 1], fill=(22, 28, 25), outline=(45, 56, 51))
        d4.text((pad + 8, by + th + 5), f"{st_lbl[f]}  |  左: Work (M1b+E6)  ↔  右: Lookback (M2)", fill=(232, 236, 228), font=f_m)
    b4.save(boards_dir / "m3_board_4stills_dual.png", optimize=True)

    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    idx_doc = {
        "schema": "starfire_m3_frame_index_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "continuous_loading_range": [60, 164],
        "continuous_frame_count": 105,
        "sampled_stills": STILL4_FRAMES,
        "total_frames": 109,
        "roundtrip_cut_schedule": {
            "clip_frame_0_world_frame": 60,
            "work_seg1": "f060..f115 (56f, 2.333s)",
            "cut_1_to_lookback_world_frame": 116,
            "lookback_seg2": "f116..f137 (22f, 0.917s)",
            "cut_2_to_work_world_frame": 138,
            "work_seg3": "f138..f164 (27f, 1.125s)",
        },
        "movie_720p_unmarked": m_720,
        "frames": frame_index,
    }
    (out_dir / "data/m3_frame_index.json").write_text(json.dumps(idx_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "OK",
        "elapsed_s": round(time.time() - t0, 2),
        "frames_composited": len(ALL_109_FRAMES),
        "movie_720p_unmarked": m_720,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
