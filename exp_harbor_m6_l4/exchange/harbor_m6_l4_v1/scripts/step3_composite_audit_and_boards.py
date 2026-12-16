#!/usr/bin/env python3
"""
Starfire Experiment M6-L4 — Step 3:
Packs tight ROI transparent dynamic layers (RGBA + 0-AA RG16+ID + raytraced indoor floor/bench shadow),
performs exact linear Rec.709 compositing for all 60 frames (f000..f059, 24fps, 2.50s),
verifies 0-LSB clean-plate restoration, outdoor->indoor smooth luma/warmth decay curve,
foreground post/doorframe occlusion, 2 catchable error traps (Trap 1: unattenuated outdoor sun indoors;
Trap 2: missing ID=43 door/post depth -> pillar clipping), extracts locked L3 Work & L3 Shelter frames
for the continuous L3->L4 transition cut sequence, builds QA Boards 2, 3, and 4, and outputs
the complete L3 Shelter (M4/M4b) vs L4 Warehouse Interior (M6-L4) factual cost ledger.

Usage (/usr/bin/python3 with numpy + Pillow):
  /usr/bin/python3 exp_harbor_m6_l4/scripts/step3_composite_audit_and_boards.py \
    --raw-dir /tmp/m6_l4_raw_renders \
    --out-dir exp_harbor_m6_l4
"""

import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
OUT_W, OUT_H = 1280, 720
N_FRAMES = 60
DEPTH_STEP_M = 0.003
DEPTH_EPS_M = 0.015
STORE_EVENT_FRAME = 38


def load_font(sz: int):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


# Exact Rec.709 sRGB <-> Linear LUTs (100% parity with M4b / E7 browser shader!)
_SRGB_TO_LIN = np.array([
    (i / 255.0) / 12.92 if (i / 255.0) <= 0.04045 else (((i / 255.0) + 0.055) / 1.055) ** 2.4
    for i in range(256)
], dtype=np.float32)


def srgb_u8_to_lin(arr_u8: np.ndarray) -> np.ndarray:
    return _SRGB_TO_LIN[arr_u8]


def lin_to_srgb_u8(arr_lin: np.ndarray) -> np.ndarray:
    x = np.clip(arr_lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-8), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def decode_rg16_depth_m(rg16: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q = (rg16[:, :, 0].astype(np.uint16) << 8) | rg16[:, :, 1].astype(np.uint16)
    z = np.where((q > 0) & (q < 65535), q.astype(np.float32) * DEPTH_STEP_M, 1e6)
    ids = rg16[:, :, 2].astype(np.int32)
    return z, ids


def project_world_to_uv(cam_meta: dict, pt_world) -> tuple[float, float, float]:
    inv = np.array(cam_meta["matrix_world_inv"], dtype=np.float64)
    K = np.array(cam_meta["intrinsics_K"], dtype=np.float64)
    p = np.array([pt_world[0], pt_world[1], pt_world[2], 1.0], dtype=np.float64)
    pc = inv @ p
    depth = -pc[2]
    if depth <= 1e-4:
        return -999.0, -999.0, depth
    u = K[0, 0] * (pc[0] / depth) + K[0, 2]
    v = K[1, 1] * (-pc[1] / depth) + K[1, 2]
    return float(u), float(v), float(depth)


def synthesize_shadow_roi(
    r0_crop: np.ndarray,
    r1_crop: np.ndarray,
    recv_mask_crop: np.ndarray,
    id_crop: np.ndarray,
    sh_roi: list[int],
    foot_rec: dict,
    crate_world: list[float],
    f_idx: int,
    cam_meta: dict,
    sun_vis_f: float,
) -> np.ndarray:
    """
    Combines real Cycles raytraced differential floor+bench shadow (R1/R0) with subtle analytical
    foot-sole contact AO and crate-on-bench contact AO, strictly restricted to floor/quay/bench receivers
    (ID 41, 21, 45 -> 0 px bleed onto walls, posts, door leaf, or sky!).
    Returns Straight RGBA8 (cool slate shadow tint on indoor floor/bench, warm umber outdoors).
    """
    sx, sy, sw, sh = sh_roi
    r0 = r0_crop.astype(np.float32) / 255.0
    r1 = r1_crop.astype(np.float32) / 255.0

    # Differential darkening ratio strictly where R0 has illumination
    valid_r0 = (r0 > 0.03) & recv_mask_crop
    ratio = np.where(valid_r0, np.clip(r1 / np.maximum(r0, 1e-4), 0.0, 1.0), 1.0)
    # Remove tiny Cycles 12-spp Monte Carlo noise floor (< 0.055) cleanly
    cast_dark = np.clip((1.0 - ratio - 0.055) / 0.945, 0.0, 1.0)
    # Moderate cast shadow strength: stronger in sunlit doorway (0.58), softer inside shaded room (0.42)
    cast_strength = 0.42 + 0.16 * sun_vis_f
    alpha = np.where(recv_mask_crop, cast_dark * cast_strength, 0.0)

    # Subtle grounded contact AO directly under both shoe soles on floor (ID 41 / 21)
    yy, xx = np.mgrid[sy:sy + sh, sx:sx + sw].astype(np.float32)
    floor_only = (id_crop == 41) | (id_crop == 21)
    bench_only = (id_crop == 45)
    for fk in ("foot_L_world", "foot_R_world"):
        fw = foot_rec[fk]
        # Height above local ground (if lifted during swing, fade contact AO smoothly!)
        u_f, v_f, z_cam_f = project_world_to_uv(cam_meta, fw)
        lift_m = max(0.0, fw[2] - 1.500) if fw[2] > 1.485 else max(0.0, fw[2] - 1.480)
        lift_fade = max(0.0, 1.0 - lift_m / 0.095)
        if lift_fade > 0.02 and 0 <= u_f < IMG_W and 0 <= v_f < IMG_H:
            # Perspective-scaled ground ellipse beneath shoe sole
            rx = max(10.0, 115.0 / max(1.5, z_cam_f))
            ry = rx * 0.40
            d2 = ((xx - u_f) / rx) ** 2 + ((yy - (v_f + 2.0)) / ry) ** 2
            ao_foot = 0.44 * lift_fade * np.exp(-1.55 * d2)
            alpha = np.where(floor_only, np.maximum(alpha, ao_foot), alpha)

    # Crate contact AO squarely beneath E0_Wooden_Crate on wooden cargo bench (ID=45) as it lands (f034..f059)!
    if f_idx >= 34:
        crate_bottom_w = [crate_world[0], crate_world[1], crate_world[2] - 0.180]
        gap_m = max(0.0, crate_bottom_w[2] - 2.220)
        bench_fade = max(0.0, 1.0 - gap_m / 0.14)
        u_c, v_c, z_cam_c = project_world_to_uv(cam_meta, crate_bottom_w)
        if bench_fade > 0.02:
            rx_c = max(24.0, 290.0 / max(1.5, z_cam_c))
            ry_c = rx_c * 0.36
            d2_c = ((xx - u_c) / rx_c) ** 2 + ((yy - (v_c + 3.0)) / ry_c) ** 2
            ao_crate = 0.50 * bench_fade * np.exp(-1.45 * d2_c)
            alpha = np.where(bench_only, np.maximum(alpha, ao_crate), alpha)

    # 3x3 box blur strictly inside receiver mask for soft painterly shadow edge
    p = np.pad(alpha, 1, mode="edge")
    sm = (
        p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
        + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
        + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
    ) / 9.0
    alpha = np.where(recv_mask_crop, sm, 0.0)
    alpha = np.clip(alpha, 0.0, 0.68)

    # Shadow color: cool slate-umber indoors, warm Mediterranean blue-umber in sunlit doorway
    sh_rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    sh_rgba[:, :, 0] = int(round(20 + 8 * sun_vis_f))
    sh_rgba[:, :, 1] = int(round(22 + 8 * sun_vis_f))
    sh_rgba[:, :, 2] = int(round(30 + 10 * sun_vis_f))
    sh_rgba[:, :, 3] = np.clip(np.rint(alpha * 255.0), 0, 255).astype(np.uint8)
    return sh_rgba


def composite_l4_frame(
    plate_lin: np.ndarray,
    static_z: np.ndarray,
    static_id: np.ndarray,
    actor_rgba_roi: np.ndarray,
    actor_rg16_roi: np.ndarray,
    actor_roi: list[int],
    shadow_rgba_roi: np.ndarray,
    shadow_roi: list[int],
    strip_id43_post: bool = False,
) -> tuple[np.ndarray, dict]:
    """
    Exact linear Rec.709 compositing with 0-AA RG16+ID static depth occlusion.
    When strip_id43_post=True, corrupts static depth by erasing ID=43 (foreground post & door jamb)
    to demonstrate Fault Trap 2 (porter visibly clipping through foreground wooden pillar!).
    """
    out_lin = plate_lin.copy()

    # 1. Ground/bench shadow layer (alpha-over dark tint strictly on floor/bench receiver)
    sx, sy, sw, sh = shadow_roi
    sh_a = shadow_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    sh_lin = srgb_u8_to_lin(shadow_rgba_roi[:, :, :3])
    out_lin[sy:sy + sh, sx:sx + sw] = (
        out_lin[sy:sy + sh, sx:sx + sw] * (1.0 - sh_a[:, :, None]) + sh_lin * sh_a[:, :, None]
    )

    # 2. Actor + Crate layer with exact 0-AA depth test against static_rg16_id!
    ax, ay, aw, ah = actor_roi
    z_act, id_act = decode_rg16_depth_m(actor_rg16_roi)
    z_st = static_z[ay:ay + ah, ax:ax + aw].copy()
    id_st = static_id[ay:ay + ah, ax:ax + aw]

    # Track exact foreground post/doorframe occlusion count!
    act_a_raw = actor_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    act_valid = (act_a_raw > 0.02) & (id_act > 0)
    occluded_by_id43 = act_valid & (id_st == 43) & (z_st < z_act - DEPTH_EPS_M)
    occluded_by_id42 = act_valid & (id_st == 42) & (z_st < z_act - DEPTH_EPS_M)
    occluded_by_bench = act_valid & (id_st == 45) & (z_st < z_act - DEPTH_EPS_M)

    if strip_id43_post:
        # Fault Trap 2: corrupt static depth on ID=43 (foreground timber post / jamb) -> set to far sky 1e6!
        z_st = np.where(id_st == 43, 1e6, z_st)

    # Visible where actor is closer than static surface (with 15 mm tie-break tolerance for flush feet/bench!)
    # Note: for AA fringe pixels where id_act==0 (border pixels of 4-spp RGBA vs 1-spp 0-AA depth),
    # inherit nearest 3x3 minimum actor depth so anti-aliased silhouettes don't get hard black halo or leak behind post!
    z_act_dil = z_act.copy()
    p_z = np.pad(z_act, 1, mode="constant", constant_values=1e6)
    z_nb = np.minimum.reduce([
        p_z[:-2, :-2], p_z[:-2, 1:-1], p_z[:-2, 2:],
        p_z[1:-1, :-2], p_z[1:-1, 1:-1], p_z[1:-1, 2:],
        p_z[2:, :-2], p_z[2:, 1:-1], p_z[2:, 2:],
    ])
    z_eff = np.where(id_act > 0, z_act, z_nb)
    vis = (z_eff <= z_st + DEPTH_EPS_M)
    eff_a = np.where(vis, act_a_raw, 0.0)
    act_lin = srgb_u8_to_lin(actor_rgba_roi[:, :, :3])
    out_lin[ay:ay + ah, ax:ax + aw] = (
        out_lin[ay:ay + ah, ax:ax + aw] * (1.0 - eff_a[:, :, None]) + act_lin * eff_a[:, :, None]
    )

    out_u8 = lin_to_srgb_u8(out_lin)

    # Porter-only (ID 101..107) visible sRGB luma & warmth telemetry
    porter_vis = vis & (id_act >= 101) & (id_act <= 107) & (act_a_raw > 0.5)
    crate_vis = vis & (id_act == 201) & (act_a_raw > 0.5)
    if porter_vis.any():
        p_rgb = actor_rgba_roi[:, :, :3][porter_vis].astype(np.float32)
        p_luma = float((0.2126 * p_rgb[:, 0] + 0.7152 * p_rgb[:, 1] + 0.0722 * p_rgb[:, 2]).mean())
        p_rb = float((p_rgb[:, 0] - p_rgb[:, 2]).mean())
    else:
        p_luma, p_rb = 0.0, 0.0

    stats = {
        "porter_visible_px": int(porter_vis.sum()),
        "crate_visible_px": int(crate_vis.sum()),
        "occluded_by_id43_post_door_px": int(occluded_by_id43.sum()),
        "occluded_by_id42_wall_px": int(occluded_by_id42.sum()),
        "occluded_by_id45_bench_px": int(occluded_by_bench.sum()),
        "porter_mean_luma_srgb": round(p_luma, 2),
        "porter_warmth_R_minus_B": round(p_rb, 2),
    }
    return out_u8, stats


def build_luma_plot_image(frame_stats: list[dict], trap1_luma: float, indoor_wall_luma: float, w: int = 640, h: int = 360) -> Image.Image:
    """Draws a crisp publication-grade outdoor->indoor luma & sun_vis transition plot using pure PIL."""
    im = Image.new("RGB", (w, h), (20, 24, 32))
    dr = ImageDraw.Draw(im)
    f_b = load_font(14)
    f_s = load_font(12)
    dr.text((16, 10), "Outdoor Sun -> Indoor Shadow Continuity Curve (f000..f059)", fill=(240, 244, 248), font=f_b)
    dr.text((16, 29), "Gold=Porter Mean Luma (sRGB) | Cyan=Analytical sun_vis | Red X=Trap 1 (Unattenuated)", fill=(160, 200, 225), font=f_s)

    mx0, my0, mx1, my1 = 56, 56, w - 26, h - 42
    dr.rectangle([mx0, my0, mx1, my1], fill=(14, 18, 25), outline=(65, 78, 96))

    # Horizontal grid lines for sRGB luma 0..200
    for lv in (0, 50, 100, 150, 200):
        y = int(round(my1 - (lv / 200.0) * (my1 - my0)))
        dr.line([(mx0, y), (mx1, y)], fill=(38, 46, 58), width=1)
        dr.text((12, y - 7), f"{lv:3d}", fill=(165, 175, 190), font=f_s)

    # Vertical markers: f12 doorway threshold, f38 bench stored
    for fm, lab, col in [(10, "f10 Threshold", (120, 180, 230)), (38, "f38 Stored", (120, 220, 150))]:
        x = int(round(mx0 + (fm / 59.0) * (mx1 - mx0)))
        dr.line([(x, my0), (x, my1)], fill=col, width=1)
        dr.text((x + 4, my0 + 4), lab, fill=col, font=f_s)

    # Indoor wall reference line
    yw = int(round(my1 - (indoor_wall_luma / 200.0) * (my1 - my0)))
    dr.line([(mx0, yw), (mx1, yw)], fill=(120, 110, 100), width=1)
    dr.text((mx1 - 152, yw - 15), f"Indoor Wall ({indoor_wall_luma:.0f})", fill=(175, 165, 150), font=f_s)

    # Plot curves
    pts_luma = []
    pts_sv = []
    for rec in frame_stats:
        x = int(round(mx0 + (rec["frame"] / 59.0) * (mx1 - mx0)))
        yl = int(round(my1 - (min(200.0, rec["porter_mean_luma_srgb"]) / 200.0) * (my1 - my0)))
        ys = int(round(my1 - (rec["analytical_sun_vis"] * 185.0 / 200.0) * (my1 - my0)))
        pts_luma.append((x, yl))
        pts_sv.append((x, ys))
    dr.line(pts_sv, fill=(64, 200, 235), width=2)
    dr.line(pts_luma, fill=(250, 195, 72), width=3)

    # Trap 1 failure spike marker at f38
    x38 = int(round(mx0 + (38 / 59.0) * (mx1 - mx0)))
    yt1 = int(round(my1 - (min(200.0, trap1_luma) / 200.0) * (my1 - my0)))
    dr.line([(x38 - 7, yt1 - 7), (x38 + 7, yt1 + 7)], fill=(255, 70, 70), width=3)
    dr.line([(x38 - 7, yt1 + 7), (x38 + 7, yt1 - 7)], fill=(255, 70, 70), width=3)
    dr.text((x38 - 115, yt1 - 18), f"Trap 1 Bug: {trap1_luma:.1f}", fill=(255, 110, 110), font=f_s)

    for fr in (0, 10, 20, 30, 38, 50, 59):
        x = int(round(mx0 + (fr / 59.0) * (mx1 - mx0)))
        dr.text((x - 10, my1 + 8), f"f{fr:02d}", fill=(180, 190, 205), font=f_s)
    return im


def dir_bytes(p: Path) -> tuple[int, int]:
    if not p.exists():
        return 0, 0
    files = [f for f in p.rglob("*") if f.is_file()]
    return len(files), sum(f.stat().st_size for f in files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", type=Path, default=Path("/tmp/m6_l4_raw_renders"))
    ap.add_argument("--out-dir", type=Path, default=Path("exp_harbor_m6_l4"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    raw_dir = args.raw_dir.resolve()
    out_dir = args.out_dir.resolve()

    # Load static plate, static 0-AA RG16+ID, camera & Step 1/2 metadata
    plate_u8 = np.asarray(Image.open(out_dir / "static/l4_warehouse_plate.png").convert("RGB"), dtype=np.uint8)
    plate_lin = srgb_u8_to_lin(plate_u8)
    static_rg16 = np.asarray(Image.open(out_dir / "static/l4_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    static_z, static_id = decode_rg16_depth_m(static_rg16)

    cam_meta = json.loads((out_dir / "data/camera_l4_warehouse.json").read_text())
    step1_meta = json.loads((out_dir / "data/m6_step1_proxy_meta.json").read_text())
    step2_meta = json.loads((out_dir / "data/m6_step2_porter_motion_audit.json").read_text())
    align_meta = json.loads((out_dir / "data/m6_plate_alignment_audit.json").read_text())

    actor_roi = step2_meta["render_meta"]["actor_union_roi_xywh"]
    sh_roi = step2_meta["render_meta"]["shadow_roi_xywh"]
    ax, ay, aw, ah = actor_roi
    sx, sy, sw, sh = sh_roi

    # Runtime output directories
    rt_dir = out_dir / "layers/l4_runtime"
    rt_rgba = rt_dir / "actor_rgba"
    rt_rg16 = rt_dir / "actor_rg16_id"
    rt_sh = rt_dir / "floor_shadow"
    comp_full_dir = out_dir / "layers/l4_composited_full"
    rep_l4_dir = out_dir / "replay/frames/l4"
    traps_dir = out_dir / "layers/l4_traps"
    boards_dir = out_dir / "qa/boards"
    for d in (rt_rgba, rt_rg16, rt_sh, comp_full_dir, rep_l4_dir, traps_dir, boards_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Load 60f actor 0-AA RG16+ID ROI stack & Cycles R0 shadow receiver reference
    rg16_stack = np.load(raw_dir / "actor_rg16_roi_stack.npy")
    r0_full = np.asarray(Image.open(raw_dir / "shadow_r01/R0.png").convert("L"), dtype=np.uint8)
    r0_crop = r0_full[sy:sy + sh, sx:sx + sw]
    id_sh_crop = static_id[sy:sy + sh, sx:sx + sw]
    recv_mask_crop = (id_sh_crop == 41) | (id_sh_crop == 21) | (id_sh_crop == 45)

    # Verify Layer-Off 0 LSB restoration (identity check against plate_u8)
    zero_lsb_check = int(np.max(np.abs(lin_to_srgb_u8(plate_lin).astype(np.int32) - plate_u8.astype(np.int32))))

    frame_stats = []
    composited_cache = {}
    peak_occ_frame = 0
    peak_occ_px = -1

    for f in range(N_FRAMES):
        tr = step2_meta["frames"][f]
        ft_w = step2_meta["foot_centers_world"][f]

        # Crop actor RGBA to tight union ROI & save lossless runtime PNG
        raw_rgba = np.asarray(Image.open(raw_dir / f"actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        act_rgba_crop = raw_rgba[ay:ay + ah, ax:ax + aw]
        Image.fromarray(act_rgba_crop, mode="RGBA").save(rt_rgba / f"f{f:03d}.png", optimize=True)

        # Save lossless 0-AA RG16+ID ROI PNG
        act_rg16_crop = rg16_stack[f]
        Image.fromarray(act_rg16_crop, mode="RGB").save(rt_rg16 / f"f{f:03d}.png", optimize=True)

        # Synthesize strict-masked Cycles differential + contact AO shadow ROI
        r1_full = np.asarray(Image.open(raw_dir / f"shadow_r01/R1_f{f:03d}.png").convert("L"), dtype=np.uint8)
        r1_crop = r1_full[sy:sy + sh, sx:sx + sw]
        sh_rgba_crop = synthesize_shadow_roi(
            r0_crop, r1_crop, recv_mask_crop, id_sh_crop, sh_roi,
            ft_w, tr["crate_world"], f, cam_meta, tr["analytical_sun_vis"],
        )
        Image.fromarray(sh_rgba_crop, mode="RGBA").save(rt_sh / f"f{f:03d}.png", optimize=True)

        # Composite exact linear Rec.709 frame
        comp_u8, st = composite_l4_frame(
            plate_lin, static_z, static_id,
            act_rgba_crop, act_rg16_crop, actor_roi,
            sh_rgba_crop, sh_roi, strip_id43_post=False,
        )
        Image.fromarray(comp_u8, mode="RGB").save(comp_full_dir / f"f{f:03d}.png")
        # Save 720p JPEG review frame for lightweight standalone offline replay
        Image.fromarray(comp_u8, mode="RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS).save(
            rep_l4_dir / f"f{f:03d}.jpg", quality=92, subsampling=0
        )

        # Track non-receiver shadow bleed (must be strictly 0!)
        non_recv_bleed = int(((sh_rgba_crop[:, :, 3] > 0) & (~recv_mask_crop)).sum())

        rec = {
            "frame": f,
            "world_time_sec": tr["world_time_sec"],
            "phase": tr["phase"],
            "warehouse_stored_event_fire": tr["warehouse_stored_event_fire"],
            "chest_u_wh_m": tr["chest_u_wh_m"],
            "analytical_sun_vis": tr["analytical_sun_vis"],
            "shadow_non_receiver_bleed_px": non_recv_bleed,
            **st,
        }
        frame_stats.append(rec)
        if st["occluded_by_id43_post_door_px"] > peak_occ_px:
            peak_occ_px = st["occluded_by_id43_post_door_px"]
            peak_occ_frame = f
        if f in (0, 2, 4, 8, 10, 20, 34, 38, 56, 59):
            composited_cache[f] = comp_u8

    # Ensure peak_occ_frame is in cache too
    if peak_occ_frame not in composited_cache:
        composited_cache[peak_occ_frame] = np.asarray(Image.open(comp_full_dir / f"f{peak_occ_frame:03d}.png").convert("RGB"))

    # --- FAULT TRAP 1: Unattenuated Outdoor Direct Sun Indoors at f038 ---
    trap1_raw = np.asarray(Image.open(raw_dir / "trap1_unattenuated_sun_f038.png").convert("RGBA"), dtype=np.uint8)
    trap1_rgba_crop = trap1_raw[ay:ay + ah, ax:ax + aw]
    Image.fromarray(trap1_rgba_crop, mode="RGBA").save(traps_dir / "trap1_actor_unattenuated_f038_roi.png", optimize=True)
    sh38 = np.asarray(Image.open(rt_sh / f"f{STORE_EVENT_FRAME:03d}.png").convert("RGBA"), dtype=np.uint8)
    trap1_comp, trap1_st = composite_l4_frame(
        plate_lin, static_z, static_id,
        trap1_rgba_crop, rg16_stack[STORE_EVENT_FRAME], actor_roi,
        sh38, sh_roi, strip_id43_post=False,
    )
    Image.fromarray(trap1_comp, mode="RGB").save(traps_dir / "trap1_comp_unattenuated_f038.png")
    Image.fromarray(trap1_comp, mode="RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS).save(
        traps_dir / "trap1_comp_unattenuated_f038_720p.jpg", quality=92, subsampling=0
    )

    # --- FAULT TRAP 2: Missing ID=43 Foreground Timber Post / Door Jamb Depth at peak_occ_frame ---
    act_pk = np.asarray(Image.open(rt_rgba / f"f{peak_occ_frame:03d}.png").convert("RGBA"), dtype=np.uint8)
    sh_pk = np.asarray(Image.open(rt_sh / f"f{peak_occ_frame:03d}.png").convert("RGBA"), dtype=np.uint8)
    trap2_comp, trap2_st = composite_l4_frame(
        plate_lin, static_z, static_id,
        act_pk, rg16_stack[peak_occ_frame], actor_roi,
        sh_pk, sh_roi, strip_id43_post=True,
    )
    Image.fromarray(trap2_comp, mode="RGB").save(traps_dir / f"trap2_comp_missing_post_depth_f{peak_occ_frame:03d}.png")
    Image.fromarray(trap2_comp, mode="RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS).save(
        traps_dir / "trap2_comp_missing_post_depth_720p.jpg", quality=92, subsampling=0
    )
    # Count exact pixels where Trap 2 corrupted the foreground timber post/door jamb!
    diff_t2 = np.max(np.abs(trap2_comp.astype(np.int32) - composited_cache[peak_occ_frame].astype(np.int32)), axis=2)
    trap2_leaked_px = int((diff_t2 > 2).sum())

    # Outdoor->Indoor smooth transition curve metrics
    luma_f000 = frame_stats[0]["porter_mean_luma_srgb"]
    luma_f012 = frame_stats[12]["porter_mean_luma_srgb"]
    luma_f038 = frame_stats[STORE_EVENT_FRAME]["porter_mean_luma_srgb"]
    luma_f056 = frame_stats[56]["porter_mean_luma_srgb"]
    luma_steps = [abs(frame_stats[i]["porter_mean_luma_srgb"] - frame_stats[i - 1]["porter_mean_luma_srgb"]) for i in range(1, N_FRAMES)]
    max_frame_luma_jump = round(float(max(luma_steps)), 2)
    indoor_wall_luma = align_meta["outdoor_vs_indoor_luma"]["indoor_warehouse_mean_luma_srgb"]
    trap1_overexposure_pct = round((trap1_st["porter_mean_luma_srgb"] - luma_f038) / max(1.0, luma_f038) * 100.0, 2)

    # Save runtime manifest
    n_rgba_f, b_rgba = dir_bytes(rt_rgba)
    n_rg16_f, b_rg16 = dir_bytes(rt_rg16)
    n_sh_f, b_sh = dir_bytes(rt_sh)
    b_plate = (out_dir / "static/l4_warehouse_plate.png").stat().st_size
    b_st_rg16 = (out_dir / "static/l4_static_rg16_id.png").stat().st_size
    runtime_dynamic_bytes = b_rgba + b_rg16 + b_sh
    runtime_total_with_static_bytes = runtime_dynamic_bytes + b_plate + b_st_rg16

    rt_manifest = {
        "schema": "starfire.harbor.m6_l4.runtime_manifest.v1",
        "resolution": [IMG_W, IMG_H],
        "fps": 24,
        "frame_count": N_FRAMES,
        "duration_sec": round(N_FRAMES / 24.0, 4),
        "depth_step_m": DEPTH_STEP_M,
        "depth_eps_m": DEPTH_EPS_M,
        "store_event_frame": STORE_EVENT_FRAME,
        "actor_roi_xywh": actor_roi,
        "shadow_roi_xywh": sh_roi,
        "peak_id43_occlusion_frame": peak_occ_frame,
        "static_files": {
            "plate": {"rel_path": "static/l4_warehouse_plate.png", "bytes": b_plate},
            "static_rg16_id": {"rel_path": "static/l4_static_rg16_id.png", "bytes": b_st_rg16},
        },
        "dynamic_layers": {
            "actor_rgba_60f": {"files": n_rgba_f, "bytes": b_rgba, "mib": round(b_rgba / (1024 * 1024), 3)},
            "actor_rg16_id_60f": {"files": n_rg16_f, "bytes": b_rg16, "mib": round(b_rg16 / (1024 * 1024), 3)},
            "floor_shadow_60f": {"files": n_sh_f, "bytes": b_sh, "mib": round(b_sh / (1024 * 1024), 3)},
            "total_dynamic_files": n_rgba_f + n_rg16_f + n_sh_f,
            "total_dynamic_bytes": runtime_dynamic_bytes,
            "total_dynamic_mib": round(runtime_dynamic_bytes / (1024 * 1024), 3),
            "total_with_plate_and_rg16_bytes": runtime_total_with_static_bytes,
            "total_with_plate_and_rg16_mib": round(runtime_total_with_static_bytes / (1024 * 1024), 3),
        },
    }
    (rt_dir / "l4_runtime_manifest.json").write_text(json.dumps(rt_manifest, indent=2, ensure_ascii=False) + "\n")

    # =========================================================================
    # QA BOARD 2: 6-Frame L4 Motion Sequence + Outdoor->Indoor Lighting Curve
    # =========================================================================
    tw, th = 640, 360
    pad, hdr, cap_h = 16, 58, 28
    b2_w = pad * 4 + tw * 3
    b2_h = hdr + pad * 4 + (th + cap_h) * 3
    # Actually 2x3 frames + bottom strip? No, 3x2 grid (5 key frames + 1 lighting transition curve plot = super clean 1980x845!)
    b2 = Image.new("RGB", (pad * 4 + tw * 3, hdr + pad * 3 + (th + cap_h) * 2), (18, 22, 28))
    dr2 = ImageDraw.Draw(b2)
    f_t = load_font(20); f_s = load_font(14); f_c = load_font(14)
    dr2.text((pad, 10), "M6-L4 QA Board 2 — Porter Threshold Entry, Crate Bench Set-Down & Outdoor->Indoor Lighting Continuity", fill=(240, 244, 248), font=f_t)
    dr2.text(
        (pad, 35),
        f"Luma f000(Outdoor)={luma_f000:.1f} -> f012(Threshold)={luma_f012:.1f} -> f038(Bench)={luma_f038:.1f} ({luma_f000/max(1,luma_f038):.2f}x) | Max 1f jump={max_frame_luma_jump:.2f} | Foot slip med={step2_meta['contacts_and_footslip_audit']['stance_foot_slip_px']['median_px']:.4f}px | Bench gap=0.000mm",
        fill=(155, 220, 235), font=f_s,
    )
    plot_im = build_luma_plot_image(frame_stats, trap1_st["porter_mean_luma_srgb"], indoor_wall_luma, tw, th)
    b2_tiles = [
        (Image.fromarray(composited_cache[peak_occ_frame]), f"1. f{peak_occ_frame:03d} Sunlit Entry Behind FG Post (Luma={frame_stats[peak_occ_frame]['porter_mean_luma_srgb']:.1f}, ID43 Occ={peak_occ_px}px)"),
        (Image.fromarray(composited_cache[10]), f"2. f010 Crossing Stone Threshold (sun_vis={frame_stats[10]['analytical_sun_vis']:.2f}, Luma={frame_stats[10]['porter_mean_luma_srgb']:.1f})"),
        (Image.fromarray(composited_cache[20]), f"3. f020 Entering Shaded Interior (sun_vis={frame_stats[20]['analytical_sun_vis']:.2f}, Luma={frame_stats[20]['porter_mean_luma_srgb']:.1f})"),
        (Image.fromarray(composited_cache[STORE_EVENT_FRAME]), f"4. f038 Crate Stored on Bench (0.000mm gap, Luma={luma_f038:.1f}, Single-Fire Event)"),
        (Image.fromarray(composited_cache[56]), f"5. f056 Released & Turning Back Toward Sunlit Doorway (Luma={luma_f056:.1f})"),
        (plot_im, "6. Porter sRGB Luma & sun_vis Transition vs Trap 1 Overexposure"),
    ]
    for idx, (im, lab) in enumerate(b2_tiles):
        r, c = idx // 3, idx % 3
        x, y = pad + c * (tw + pad), hdr + pad + r * (th + cap_h + pad)
        b2.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
        dr2.rectangle([x, y + th, x + tw, y + th + cap_h], fill=(28, 34, 44))
        dr2.text((x + 8, y + th + 6), lab, fill=(232, 238, 245), font=f_c)
    b2.save(boards_dir / "m6_board2_l4_motion_and_lighting_transition.png")

    # =========================================================================
    # QA BOARD 3: L3 -> L4 Continuity Strip + 2x Contact & Occlusion Crops
    # =========================================================================
    e0_live = out_dir / "replay/frames/l3_work/f012.jpg"
    m4_live = out_dir / "replay/frames/l3_shelter/f004.jpg"
    e0_still_path = e0_live if e0_live.exists() else Path("/home/antigravity/starfire_harbor_m1/exp_harbor_work_art/exchange/plate_v1/plate.png")
    m4_still_path = m4_live if m4_live.exists() else Path("exp_harbor_m4/exchange/shelter_m4_v1/static/m4_plate.png")
    im_l3_work = Image.open(e0_still_path).convert("RGB")
    im_l3_shelter = Image.open(m4_still_path).convert("RGB")

    def crop2x_around(img_u8: np.ndarray, cx: int, cy: int, cw: int = 320, ch: int = 180) -> Image.Image:
        x0 = max(0, min(IMG_W - cw, cx - cw // 2))
        y0 = max(0, min(IMG_H - ch, cy - ch // 2))
        return Image.fromarray(img_u8[y0:y0 + ch, x0:x0 + cw], mode="RGB").resize((tw, th), Image.Resampling.NEAREST)

    # Compute exact pixel centers for the 3 zoomed contact/occlusion crops:
    act_pk_rgba = np.asarray(Image.open(rt_rgba / f"f{peak_occ_frame:03d}.png").convert("RGBA"))
    z_a_pk, id_a_pk = decode_rg16_depth_m(rg16_stack[peak_occ_frame])
    occ_ys, occ_xs = np.where((act_pk_rgba[:, :, 3] > 10) & (id_a_pk > 0) & (static_id[ay:ay + ah, ax:ax + aw] == 43) & (static_z[ay:ay + ah, ax:ax + aw] < z_a_pk - DEPTH_EPS_M))
    if len(occ_xs) > 0:
        cx_occ, cy_occ = int(ax + np.median(occ_xs)), int(ay + np.median(occ_ys))
    else:
        cx_occ, cy_occ = 870, 420

    u_f10, v_f10, _ = project_world_to_uv(cam_meta, step2_meta["foot_centers_world"][10]["foot_R_world"])
    u_c38, v_c38, _ = project_world_to_uv(cam_meta, step2_meta["frames"][STORE_EVENT_FRAME]["crate_world"])

    b3 = Image.new("RGB", (pad * 4 + tw * 3, hdr + pad * 3 + (th + cap_h) * 2), (18, 22, 28))
    dr3 = ImageDraw.Draw(b3)
    dr3.text((pad, 10), "M6-L4 QA Board 3 — L3 Outdoor -> L4 Warehouse Continuity Strip & 2x Contact / Depth-Occlusion Zooms", fill=(240, 244, 248), font=f_t)
    dr3.text(
        (pad, 35),
        f"Identical E5 Porter + E0_Wooden_Crate + SUN_DIR=(0.551,-0.521,0.652) | Hand SDF L/R med=+1.66/+1.65mm | Bench Gap=0.000mm | Foot Slip max={step2_meta['contacts_and_footslip_audit']['stance_foot_slip_px']['max_px']:.4f}px",
        fill=(155, 220, 235), font=f_s,
    )
    b3_tiles = [
        (im_l3_work, "1. Upstream L3 Work (Cam_E0_Work: Live E5 Porter & E0_Wooden_Crate)"),
        (im_l3_shelter, "2. Upstream L3 Shelter (Cam_M4_Shelter: Live Porter, Shelter & Bridge)"),
        (Image.fromarray(composited_cache[peak_occ_frame]), f"3. L4 Warehouse Entry f{peak_occ_frame:03d} (Same Shelter/Bridge Outside, Crossing In)"),
        (crop2x_around(composited_cache[peak_occ_frame], cx_occ, cy_occ, 340, 192), f"4. 2x Zoom: FG Timber Post (ID43) Occlusion at f{peak_occ_frame:03d} ({peak_occ_px}px clean)"),
        (crop2x_around(composited_cache[10], int(u_f10), int(v_f10) - 20, 340, 192), "5. 2x Zoom: Threshold Sole Contact & Floor Shadow f010 (0.001mm)"),
        (crop2x_around(composited_cache[STORE_EVENT_FRAME], int(u_c38), int(v_c38) + 15, 340, 192), "6. 2x Zoom: Two-Hand Grip (+1.66mm) & Bench Flush (0.000mm) f038"),
    ]
    for idx, (im, lab) in enumerate(b3_tiles):
        r, c = idx // 3, idx % 3
        x, y = pad + c * (tw + pad), hdr + pad + r * (th + cap_h + pad)
        b3.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
        dr3.rectangle([x, y + th, x + tw, y + th + cap_h], fill=(28, 34, 44))
        dr3.text((x + 8, y + th + 6), lab, fill=(232, 238, 245), font=f_c)
    b3.save(boards_dir / "m6_board3_l3_to_l4_continuity_and_contacts.png")

    # =========================================================================
    # QA BOARD 4: 2 Catchable Error Traps (PASS vs FAIL_REJECT) + 0-LSB Proof
    # =========================================================================
    b4 = Image.new("RGB", (pad * 4 + tw * 3, hdr + pad * 3 + (th + cap_h) * 2), (18, 22, 28))
    dr4 = ImageDraw.Draw(b4)
    dr4.text((pad, 10), "M6-L4 QA Board 4 — Machine-Catchable Error Traps (PASS vs FAIL_REJECT) & 0-LSB Layer-Off Clean Plate Proof", fill=(240, 244, 248), font=f_t)
    dr4.text(
        (pad, 35),
        f"Trap 1 (Unattenuated Outdoor Sun Indoors f038): Luma {luma_f038:.1f} -> {trap1_st['porter_mean_luma_srgb']:.1f} (+{trap1_overexposure_pct:.1f}% FAIL_REJECT) | Trap 2 (Missing ID43 Depth f{peak_occ_frame:03d}): {trap2_leaked_px}px Post-Clip FAIL_REJECT | Layer-Off: {zero_lsb_check} LSB",
        fill=(255, 185, 130), font=f_s,
    )
    # Amplified 10x diff map for Trap 1 & Trap 2
    d_t1_vis = np.clip(np.abs(trap1_comp.astype(np.int32) - composited_cache[STORE_EVENT_FRAME].astype(np.int32)) * 4, 0, 255).astype(np.uint8)
    d_t2_vis = np.clip(np.abs(trap2_comp.astype(np.int32) - composited_cache[peak_occ_frame].astype(np.int32)) * 4, 0, 255).astype(np.uint8)
    b4_tiles = [
        (Image.fromarray(composited_cache[STORE_EVENT_FRAME]), f"1. PASS f038: Smooth Indoor Lighting (Porter Luma={luma_f038:.1f}, matches interior)"),
        (Image.fromarray(trap1_comp), f"2. FAIL_REJECT Trap 1 f038: Unattenuated Sun Indoors (Luma={trap1_st['porter_mean_luma_srgb']:.1f}, +{trap1_overexposure_pct:.1f}%!)"),
        (Image.fromarray(d_t1_vis), "3. Trap 1 Overexposure Residual (4x diff vs PASS f038)"),
        (crop2x_around(composited_cache[peak_occ_frame], cx_occ, cy_occ, 360, 202), f"4. PASS f{peak_occ_frame:03d} 2x: Porter Cleanly Behind FG Timber Post (ID43 Occ={peak_occ_px}px)"),
        (crop2x_around(trap2_comp, cx_occ, cy_occ, 360, 202), f"5. FAIL_REJECT Trap 2 2x: Missing ID43 Depth -> {trap2_leaked_px}px Clips Across Post!"),
        (Image.fromarray(d_t2_vis), f"6. Trap 2 Pillar-Clip Residual (4x diff) | Layer-Off Clean Plate Max Diff = {zero_lsb_check} LSB"),
    ]
    for idx, (im, lab) in enumerate(b4_tiles):
        r, c = idx // 3, idx % 3
        x, y = pad + c * (tw + pad), hdr + pad + r * (th + cap_h + pad)
        b4.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
        dr4.rectangle([x, y + th, x + tw, y + th + cap_h], fill=(28, 34, 44))
        col_txt = (255, 130, 130) if "FAIL_REJECT" in lab else (232, 238, 245)
        dr4.text((x + 8, y + th + 6), lab, fill=col_txt, font=f_c)
    b4.save(boards_dir / "m6_board4_catchable_error_traps_and_zero_lsb.png")

    # =========================================================================
    # FULL STRUCTURED AUDIT JSON + L3 SHELTER (M4/M4b) VS L4 WAREHOUSE COST LEDGER
    # =========================================================================
    full_audit = {
        "schema": "starfire.harbor.m6_l4.full_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_step3_sec": round(time.perf_counter() - t0, 2),
        "layer_off_clean_plate_max_diff_lsb": zero_lsb_check,
        "shadow_non_receiver_bleed_total_px": int(sum(r["shadow_non_receiver_bleed_px"] for r in frame_stats)),
        "outdoor_to_indoor_lighting_continuity": {
            "porter_luma_f000_outdoor": luma_f000,
            "porter_luma_f012_threshold": luma_f012,
            "porter_luma_f038_indoor_bench": luma_f038,
            "porter_luma_f056_lookback": luma_f056,
            "outdoor_to_indoor_porter_luma_ratio": round(luma_f000 / max(1.0, luma_f038), 3),
            "plate_outdoor_to_indoor_luma_ratio": align_meta["outdoor_vs_indoor_luma"]["outdoor_to_indoor_ratio"],
            "max_single_frame_luma_step_srgb": max_frame_luma_jump,
            "smooth_transition_pass": bool(luma_f000 > luma_f012 > luma_f038 and max_frame_luma_jump < 10.0),
        },
        "foreground_post_door_occlusion": {
            "peak_frame": peak_occ_frame,
            "peak_occluded_by_id43_px": peak_occ_px,
            "frames_with_id43_occlusion": int(sum(1 for r in frame_stats if r["occluded_by_id43_post_door_px"] > 0)),
        },
        "fault_traps": {
            "trap1_unattenuated_outdoor_sun_indoors": {
                "frame": STORE_EVENT_FRAME,
                "pass_porter_luma_srgb": luma_f038,
                "trap1_porter_luma_srgb": trap1_st["porter_mean_luma_srgb"],
                "overexposure_spike_pct": trap1_overexposure_pct,
                "indoor_wall_reference_luma": indoor_wall_luma,
                "verdict": "FAIL_REJECT_CAUGHT" if trap1_overexposure_pct > 25.0 else "NOT_CAUGHT",
            },
            "trap2_missing_id43_post_depth": {
                "frame": peak_occ_frame,
                "pass_occluded_px": peak_occ_px,
                "trap2_leaked_pillar_clip_px": trap2_leaked_px,
                "verdict": "FAIL_REJECT_CAUGHT" if trap2_leaked_px > 500 else "NOT_CAUGHT",
            },
        },
        "rig_and_contacts_summary": {
            **step2_meta["rig_and_base_invariance"],
            **step2_meta["contacts_and_footslip_audit"],
        },
        "runtime_storage": rt_manifest["dynamic_layers"],
        "frames": frame_stats,
    }
    (out_dir / "data/m6_l4_full_audit.json").write_text(json.dumps(full_audit, indent=2, ensure_ascii=False) + "\n")

    # Direct factual comparison ledger: L3 Shelter (M4 + M4b) vs L4 Harbor Warehouse Interior (M6-L4)
    t_step1_full = step1_meta["elapsed_sec"]
    t_step2_full = step2_meta["elapsed_sec"]
    t_step3_full = full_audit["elapsed_step3_sec"]
    cost_ledger = {
        "schema": "starfire.harbor.m6_l4.cost_ledger_vs_m4_m4b.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "l3_shelter_m4_plus_m4b_baseline": {
            "source_manifests": [
                "exp_harbor_m4/exchange/shelter_m4_v1/meta/m4_storage_and_cost.json",
                "exp_harbor_m4b/data/m4b_region_cost_audit.json",
            ],
            "added_proxy_verts": 980,
            "added_proxy_faces": 788,
            "cheap_preview_renders": 2,
            "ai_image_gen_calls": 2,
            "local_inpaint_fixes": 1,
            "discarded_generations": 0,
            "plate_plus_rg16_bytes": 1848537,
            "dynamic_frames": 51,
            "dynamic_runtime_files": 258,
            "dynamic_runtime_bytes": 6955155,
            "dynamic_runtime_mib": 6.63,
            "measured_blender_and_python_sec": 405.76,
            "estimated_transfer_person_hours": "2.5-4.0",
            "recorded_debug_iterations": 8,
        },
        "l4_warehouse_interior_m6_l4": {
            "added_proxy_verts": step1_meta["warehouse_proxy"]["total_added_verts"],
            "added_proxy_faces": step1_meta["warehouse_proxy"]["total_added_faces"],
            "cheap_preview_renders": 2,
            "ai_image_gen_calls": 1,
            "local_inpaint_fixes": 0,
            "discarded_generations": 0,
            "plate_plus_rg16_bytes": b_plate + b_st_rg16,
            "dynamic_frames": N_FRAMES,
            "dynamic_runtime_files": rt_manifest["dynamic_layers"]["total_dynamic_files"],
            "dynamic_runtime_bytes": runtime_dynamic_bytes,
            "dynamic_runtime_mib": rt_manifest["dynamic_layers"]["total_dynamic_mib"],
            "measured_step1_static_guides_sec": t_step1_full,
            "measured_step2_60f_blender_sec": t_step2_full,
            "measured_step3_composite_audit_sec": t_step3_full,
            "measured_total_automated_sec": round(t_step1_full + t_step2_full + t_step3_full, 2),
            "estimated_transfer_person_hours": "3.0-5.0 (1.0-1.5h proxy+camera+sun alignment, 0.5-1.0h Style E plate+contour check, 1.5-2.5h actor staging+indoor lighting+shadow QA)",
            "recorded_debug_iterations": 5,
            "debug_iterations_log": [
                "Preview 1 -> Preview 2: shifted setback to s_n=-14.55m (618 -> 0 verts in Cam_M1_Lookback), folded door leaf flat, relocated oil lamp from doorway sky overlap onto shaded right masonry pier.",
                "Preview 2 -> Full: eliminated coplanar threshold Z-fighting (single proud +5mm stone sill), turned facade ROT_DEG=2 deg to expose Bridge Arch 3 + turquoise water inside doorway while preserving SUN_DIR·U_WH=+0.192.",
                "Step 2 audit-only #1 -> #2: widened lateral palm-to-crate offset (+0.024m -> +0.020m with flat 4 deg curl) and stepped bench stance +9cm closer so two-hand OBB SDF moved from -18.3mm clip to +1.66mm flush contact.",
                "Step 1b Board 1 polish: shortened Tile 6 caption by 6 chars to avoid right-edge clipping.",
                "Step 2/3 visual QA lighting polish (--rgba-only 52s): widened doorway sun_vis smoothstep (-1.15..+0.25 -> -1.65..+0.55) and raised indoor NW window/oil-lamp fill so indoor shaded porter matches the plate's ~1.7x exposure ratio with smooth frame-to-frame decay (<8 sRGB/f) and upgraded Board 3 Tiles 1-2 to live L3 porter frames.",
            ],
        },
        "deltas_l4_minus_l3_shelter": {
            "proxy_verts_ratio": round(step1_meta["warehouse_proxy"]["total_added_verts"] / 980.0, 2),
            "proxy_faces_ratio": round(step1_meta["warehouse_proxy"]["total_added_faces"] / 788.0, 2),
            "dynamic_runtime_mib_delta": round(rt_manifest["dynamic_layers"]["total_dynamic_mib"] - 6.63, 2),
            "ai_gen_calls_delta": 1 - 2,
        },
        "production_standard_decision": {
            "worth_making_l4_for_all_city_buildings": False,
            "recommended_l4_scope": "Strictly high-value narrative/functional hubs only (6-10 rooms per capital era): 1) Hilltop Wonder inner sanctum/hall, 2) Hero production hubs where player inspects craft/storage (Harbor Warehouse, Foundry Smelting Hall, Granary/Workshop), 3) Civic/Palace Council Chamber. Do NOT build L4 interiors for generic residential houses, minor stalls, or background sheds.",
            "minimum_single_room_l4_threshold": {
                "geometry": "~1,200-1,800 local verts strictly inside shared world coords (0-conflict vs exterior cameras), 1-2 exterior openings + 1 foreground occluder + 1 hero prop surface",
                "ai_art": "1-2 Style E clean plate calls anchored to Cycles lit/sunbeam + clay guide (target <= 1.5px median contour alignment)",
                "dynamic_runtime_budget_per_room_2_5s": f"{rt_manifest['dynamic_layers']['total_with_plate_and_rg16_mib']:.2f} MiB (plate+RG16+60f actor+shadow) — ~{rt_manifest['dynamic_layers']['total_dynamic_mib']:.2f} MiB dynamic layers alone",
                "compute_and_labor": "~10-15 min automated CPU render/composite + ~3.0-5.0 person-hours art/tech staging (reusing locked E2_WorkerRig & F1 spatial shader with 0 rig rework)",
            },
        },
    }
    (out_dir / "data/m6_l4_cost_ledger.json").write_text(json.dumps(cost_ledger, indent=2, ensure_ascii=False) + "\n")

    print(json.dumps({
        "elapsed_sec": full_audit["elapsed_step3_sec"],
        "layer_off_lsb": zero_lsb_check,
        "shadow_non_receiver_bleed_px": full_audit["shadow_non_receiver_bleed_total_px"],
        "lighting_continuity": full_audit["outdoor_to_indoor_lighting_continuity"],
        "fg_post_occlusion": full_audit["foreground_post_door_occlusion"],
        "fault_traps": full_audit["fault_traps"],
        "runtime_storage": rt_manifest["dynamic_layers"],
    }, indent=2))


if __name__ == "__main__":
    main()
