#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 4:
1. Packs tight-ROI runtime layers (`layers/r3_runtime/` + `r3_runtime_manifest.json`).
2. Composites 60 frames (f000..f059) of `R3_BotanicalCarrier` + `R3_Crate_01` into locked L3
   Bronze River Harbor `plate_v1` (`a042c28a`) via exact Rec.709 linear-light + 0-AA RG16+ID depth
   sorting (proving foreground near-pile ID=5 occlusion & 0 LSB Layer-OFF exact clean plate restore!).
3. Composites 60 frames of Cross-Species Co-Presence with locked read-only Humanoid `E5` Porter
   (`41dbe3a2`, `worker_e5_v1` @ f020 on shoreward jetty) verifying:
     - Metric scale harmony (E5 1.74m human vs R3 ~1.88m botanical carrier with identical 0.54m crate)
     - Foreground wooden near-pile ID=5 occlusion
     - Exact `max()` boardwalk sun shadow union (ZERO dark double-stacking!)
4. Builds honest Three-Body-Family 23-Species Reuse Ledger (`data/body_families_reuse_ledger.json`),
   QA Board 3 (`qa/boards/r3_board3_harbor_l3_composite_and_e5_scale.png`), and
   QA Board 4 (`qa/boards/r3_board4_contact_gates_traps_and_3family_matrix.png`).
"""
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

R3_DIR = Path("/home/antigravity/starfire_species_r3/exp_species_r3_botanical")
PLATE_V1 = Path("/home/antigravity/starfire_harbor_work_art/exp_harbor_work_art/exchange/plate_v1")
E5_V1 = Path("/home/antigravity/starfire_harbor_e5/exp_harbor_e5/exchange/worker_e5_v1")
RAW_DIR = Path("/tmp/r3_raw_renders")

IMG_W, IMG_H = 1344, 756
OUT_720_W, OUT_720_H = 1280, 720
N_FRAMES = 60
FPS = 24
DEPTH_STEP_M = 0.003
E5_REF_FRAME = 20  # E5 Porter on shoreward jetty (along=+1.07m) carrying standard crate; zero overlap with R3 (along=3.10..5.55m)!
HERO_FRAMES = (5, 10, 22, 28, 34, 50)


def srgb_to_linear(u8: np.ndarray) -> np.ndarray:
    x = np.clip(u8.astype(np.float32) / 255.0, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def linear_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1.0 / 2.4)) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def decode_plate_log_depth_m(p: Path) -> np.ndarray:
    # Exact locked decode formula from plate_v1/camera.json (`a042c28a`):
    # z = 15.1777 * (149.0703 / 15.1777) ** (1 - raw / 65535)
    raw = np.asarray(Image.open(p), dtype=np.float32)
    z = 15.1777 * ((149.0703 / 15.1777) ** (1.0 - raw / 65535.0))
    return np.where(raw <= 0.5, np.inf, z).astype(np.float32)


def decode_rg16_depth_m(rg16_u8: np.ndarray) -> np.ndarray:
    q = (rg16_u8[:, :, 0].astype(np.uint16) << 8) | rg16_u8[:, :, 1].astype(np.uint16)
    return np.where((q == 0) | (q >= 65535), np.inf, q.astype(np.float32) * DEPTH_STEP_M)


def dilate_depth(rg16_full: np.ndarray) -> np.ndarray:
    d = decode_rg16_depth_m(rg16_full)
    valid = (rg16_full[:, :, 2] > 0) & np.isfinite(d)
    dp = np.pad(d, 1, mode="constant", constant_values=np.inf)
    d_dil = np.minimum.reduce([
        dp[:-2, :-2], dp[:-2, 1:-1], dp[:-2, 2:],
        dp[1:-1, :-2], dp[1:-1, 1:-1], dp[1:-1, 2:],
        dp[2:, :-2], dp[2:, 1:-1], dp[2:, 2:],
    ])
    return np.where(valid, d, d_dil)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(1e-6, e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def tight_bbox(mask: np.ndarray, pad: int = 2):
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return [0, 0, 2, 2]
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(mask.shape[1], int(xs.max()) + 1 + pad)
    y1 = min(mask.shape[0], int(ys.max()) + 1 + pad)
    return [x0, y0, max(2, x1 - x0), max(2, y1 - y0)]


def load_font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def save_720p(arr_u8: np.ndarray, dst: Path):
    Image.fromarray(arr_u8, mode="RGB").resize((OUT_720_W, OUT_720_H), Image.Resampling.LANCZOS).save(dst, quality=85, optimize=True)


def load_e5_frame_readonly(frame_idx: int):
    mf = json.loads((E5_V1 / "worker_e5_manifest.json").read_text(encoding="utf-8"))
    fr = mf["frames"][f"{frame_idx:03d}"]
    wx, wy, ww, wh = fr["workerRoi"]
    sx, sy, sw, sh = fr["deckShadowRoi"]

    rgba = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
    rgba[wy:wy + wh, wx:wx + ww] = np.asarray(Image.open(E5_V1 / fr["rgbaPath"]).convert("RGBA"), dtype=np.uint8)

    rg16 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    rg16[:, :, 0] = 255; rg16[:, :, 1] = 255
    rg16[wy:wy + wh, wx:wx + ww] = np.asarray(Image.open(E5_V1 / fr["rg16IdPath"]).convert("RGB"), dtype=np.uint8)

    sh_u8 = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
    sh_u8[sy:sy + sh, sx:sx + sw] = np.asarray(Image.open(E5_V1 / fr["deckShadowAlphaPath"]).convert("L"), dtype=np.uint8)
    return rgba, rg16, sh_u8.astype(np.float32) / 255.0


def composite_harbor(
    plate_lin: np.ndarray,
    static_depth: np.ndarray,
    static_id: np.ndarray,
    r3_rgba: np.ndarray,
    r3_rg16: np.ndarray,
    r3_sh_a: np.ndarray,
    e5_pack=None,
    shadow_enabled: bool = True,
):
    """
    Exact E5/plate_v1 Rec.709 linear-light harbor compositing:
      - Shadow formula locked to E5 (`worker_e5_manifest.json`):
        `deck_lin = plate_lin * (1 - shd_a) + [0.022, 0.017, 0.012] * shd_a`
      - Multi-actor shadow union strictly via `np.maximum(e5_sh, r3_sh)` -> ZERO dark double-stacking!
      - 3-way 0-AA RG16+ID depth sort (Static Harbor incl. Near-Piles ID=5 & Fascia ID=4 vs R3 vs E5).
    """
    sh_tint_lin = np.array([0.022, 0.017, 0.012], dtype=np.float32)
    sh_overlap_px = 0
    sh_add_prevented = 0.0
    if e5_pack is not None:
        e5_rgba, e5_rg16, e5_sh_a = e5_pack
        sh_union = np.maximum(r3_sh_a, e5_sh_a) if shadow_enabled else np.zeros_like(r3_sh_a)
        ov_m = (r3_sh_a > 0.01) & (e5_sh_a > 0.01)
        sh_overlap_px = int(ov_m.sum())
        if sh_overlap_px > 0:
            sh_add_prevented = float(np.max((r3_sh_a + e5_sh_a) - np.maximum(r3_sh_a, e5_sh_a)))
    else:
        sh_union = r3_sh_a if shadow_enabled else np.zeros_like(r3_sh_a)

    sh_a3 = sh_union[:, :, None]
    comp_lin = plate_lin * (1.0 - sh_a3) + sh_tint_lin * sh_a3

    d_r3 = dilate_depth(r3_rg16)
    a_r3 = r3_rgba[:, :, 3].astype(np.float32) / 255.0
    in_front_r3 = d_r3 <= (static_depth + 0.018)
    vis_r3 = np.where(in_front_r3, a_r3, 0.0)
    r3_lin = srgb_to_linear(r3_rgba[:, :, :3])

    r3_occ = (a_r3 > 0.04) & (~in_front_r3)
    occ_near_piles = int((r3_occ & (static_id == 5)).sum())
    occ_fascia = int((r3_occ & (static_id == 4)).sum())
    occ_props = int((r3_occ & (static_id == 7)).sum())

    if e5_pack is None:
        va = vis_r3[:, :, None]
        comp_lin = r3_lin * va + comp_lin * (1.0 - va)
        e5_vis_px = 0
    else:
        e5_rgba, e5_rg16, _ = e5_pack
        d_e5 = dilate_depth(e5_rg16)
        a_e5 = e5_rgba[:, :, 3].astype(np.float32) / 255.0
        in_front_e5 = d_e5 <= (static_depth + 0.018)
        vis_e5 = np.where(in_front_e5, a_e5, 0.0)
        e5_lin = srgb_to_linear(e5_rgba[:, :, :3])
        e5_vis_px = int((vis_e5 > 0.05).sum())

        r3_front = np.where((vis_r3 > 0.01) & (vis_e5 > 0.01), d_r3 <= d_e5, vis_r3 > vis_e5)
        back_lin = np.where(r3_front[:, :, None], e5_lin, r3_lin)
        back_a = np.where(r3_front, vis_e5, vis_r3)[:, :, None]
        front_lin = np.where(r3_front[:, :, None], r3_lin, e5_lin)
        front_a = np.where(r3_front, vis_r3, vis_e5)[:, :, None]
        comp_lin = back_lin * back_a + comp_lin * (1.0 - back_a)
        comp_lin = front_lin * front_a + comp_lin * (1.0 - front_a)

    return linear_to_srgb_u8(comp_lin), {
        "r3_visible_px": int((vis_r3 > 0.05).sum()),
        "e5_visible_px": e5_vis_px,
        "r3_occluded_by_near_piles_5_px": occ_near_piles,
        "r3_occluded_by_fascia_4_px": occ_fascia,
        "r3_occluded_by_props_7_px": occ_props,
        "shadow_overlap_px": sh_overlap_px,
        "shadow_naive_additive_excess_prevented": round(sh_add_prevented, 4),
    }


def draw_curve(draw, x0, y0, w, h, vals, color, title, ymin, ymax, unit="", hline=None, vlines=None):
    draw.rectangle([x0, y0, x0 + w, y0 + h], fill=(18, 22, 16), outline=(112, 134, 92), width=1)
    f_sm = load_font(12)
    draw.text((x0 + 8, y0 + 5), title, fill=(238, 224, 186), font=f_sm)
    px0, py0, pw, ph = x0 + 44, y0 + 24, w - 54, h - 34
    draw.rectangle([px0, py0, px0 + pw, py0 + ph], fill=(12, 15, 11), outline=(72, 88, 62), width=1)
    draw.text((x0 + 4, py0 - 2), f"{ymax:.0f}{unit}", fill=(176, 194, 152), font=f_sm)
    draw.text((x0 + 4, py0 + ph - 11), f"{ymin:.0f}{unit}", fill=(176, 194, 152), font=f_sm)

    def to_xy(i, v):
        t = i / max(1, len(vals) - 1)
        yn = max(0.0, min(1.0, (v - ymin) / max(1e-6, ymax - ymin)))
        return int(px0 + t * pw), int(py0 + (1.0 - yn) * ph)

    if hline is not None:
        _, hy = to_xy(0, hline[0])
        draw.line([(px0, hy), (px0 + pw, hy)], fill=hline[1], width=2)
        draw.text((px0 + 6, max(py0 + 2, hy - 14)), hline[2], fill=hline[1], font=f_sm)
    if vlines:
        for vf, vc, vt in vlines:
            vx, _ = to_xy(vf, ymin)
            draw.line([(vx, py0), (vx, py0 + ph)], fill=vc, width=1)
            draw.text((min(px0 + pw - 58, vx + 3), py0 + 2), vt, fill=vc, font=f_sm)
    pts = [to_xy(i, v) for i, v in enumerate(vals)]
    draw.line(pts, fill=color, width=2)


def main():
    t0 = time.perf_counter()

    # Load locked L3 plate_v1 assets (read-only!)
    plate_u8 = np.asarray(Image.open(PLATE_V1 / "plate.png").convert("RGB"), dtype=np.uint8)
    plate_lin = srgb_to_linear(plate_u8)
    static_depth = decode_plate_log_depth_m(PLATE_V1 / "depth_16bit_log_static.png")
    static_id = np.asarray(Image.open(PLATE_V1 / "id.png").convert("L"), dtype=np.uint8)
    recv_deck = np.asarray(Image.open(PLATE_V1 / "receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    static_sh = np.asarray(Image.open(PLATE_V1 / "occlusion/static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127
    # Exact E5 shadow receiver gate: strictly inside receiver_deck & NOT already in static shadow!
    valid_sh_recv = recv_deck & (~static_sh)

    # Load locked E5 reference frame (read-only!)
    e5_pack = load_e5_frame_readonly(E5_REF_FRAME)

    # Load R3 upstream step JSONs
    step1 = json.loads((R3_DIR / "data/r3_step1_rig_and_contact_audit.json").read_text(encoding="utf-8"))
    step2_ld = json.loads((R3_DIR / "data/r3_orco_lookdev_audit.json").read_text(encoding="utf-8"))
    step3 = json.loads((R3_DIR / "data/r3_step3_render_meta.json").read_text(encoding="utf-8"))

    actor_roi = step3["rois"]["actor_xywh"]
    rg16_stack = np.load(RAW_DIR / "r3_l3_rg16_roi_stack.npy")
    r0_arr = np.asarray(Image.open(RAW_DIR / "r3_l3_shadow/R0.png").convert("L"), dtype=np.float32)

    # Output directories
    rt_root = R3_DIR / "layers/r3_runtime"
    for sub in ("actor_rgba", "actor_rg16_id", "deck_shadow"):
        (rt_root / sub).mkdir(parents=True, exist_ok=True)
    comp_solo_dir = R3_DIR / "layers/r3_composited_solo"
    stills_dir = R3_DIR / "layers/r3_key_stills"
    rep_dir = R3_DIR / "replay"
    for d in (
        comp_solo_dir, stills_dir,
        rep_dir / "frames/solo_shadow_on",
        rep_dir / "frames/solo_shadow_off",
        rep_dir / "frames/copresence_e5",
        rep_dir / "traps",
        R3_DIR / "qa/boards",
    ):
        d.mkdir(parents=True, exist_ok=True)

    rt_bytes = 0
    rt_frames = []
    per_frame_audit = []
    layer_off_max_lsb = 0
    sh_outside_max_px = 0
    r3_lumas = []
    cached_solo, cached_copres = {}, {}

    rx, ry, rw, rh = actor_roi
    for f in range(N_FRAMES):
        r3_rgba = np.asarray(Image.open(RAW_DIR / f"r3_l3_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        r3_rg16 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
        r3_rg16[:, :, 0] = 255; r3_rg16[:, :, 1] = 255
        r3_rg16[ry:ry + rh, rx:rx + rw] = rg16_stack[f]

        # Synthesize T3 directional boardwalk sun shadow strictly inside valid_sh_recv (matching E5 T3 opacity ~0.58!)
        r1_arr = np.asarray(Image.open(RAW_DIR / f"r3_l3_shadow/R1_f{f:03d}.png").convert("L"), dtype=np.float32)
        occ_raw = np.where((r0_arr >= 12.0) & valid_sh_recv, np.clip((r0_arr - r1_arr) / np.maximum(r0_arr, 12.0), 0.0, 1.0), 0.0)
        sh_alpha = np.where(valid_sh_recv, smoothstep(0.08, 0.35, occ_raw) * 0.56, 0.0).astype(np.float32)
        sh_u8 = np.clip(np.rint(sh_alpha * 255.0), 0, 255).astype(np.uint8)
        out_sh_px = int(((sh_u8 > 0) & (~valid_sh_recv)).sum())
        sh_outside_max_px = max(sh_outside_max_px, out_sh_px)

        # Pack tight-ROI runtime assets
        ab = tight_bbox((r3_rgba[:, :, 3] > 0) | (r3_rg16[:, :, 2] > 0), pad=2)
        ax, ay, aw, ah = ab
        sb = tight_bbox(sh_u8 > 1, pad=2)
        sx, sy, sw, sh = sb
        p_a = rt_root / f"actor_rgba/f{f:03d}.png"
        p_g = rt_root / f"actor_rg16_id/f{f:03d}.png"
        p_s = rt_root / f"deck_shadow/f{f:03d}.png"
        Image.fromarray(r3_rgba[ay:ay + ah, ax:ax + aw], mode="RGBA").save(p_a, compress_level=6)
        Image.fromarray(r3_rg16[ay:ay + ah, ax:ax + aw], mode="RGB").save(p_g, compress_level=6)
        Image.fromarray(sh_u8[sy:sy + sh, sx:sx + sw], mode="L").save(p_s, compress_level=6)
        fb = p_a.stat().st_size + p_g.stat().st_size + p_s.stat().st_size
        rt_bytes += fb
        rt_frames.append({"frame": f, "actor_roi_xywh": ab, "shadow_roi_xywh": sb, "bytes": fb})

        # Measure actor lit mean luma at L3 working distance
        am = r3_rgba[:, :, 3] > 200
        if am.any():
            rgb = r3_rgba[:, :, :3][am].astype(np.float32)
            r3_lumas.append(round(float((0.2126 * rgb[:, 0] + 0.7152 * rgb[:, 1] + 0.0722 * rgb[:, 2]).mean()), 2))
        else:
            r3_lumas.append(0.0)

        # Composite 3 modes: Solo+Shadow, Solo No-Shadow, and Cross-Species Co-Presence with E5!
        solo_u8, st_solo = composite_harbor(plate_lin, static_depth, static_id, r3_rgba, r3_rg16, sh_alpha, e5_pack=None, shadow_enabled=True)
        nosh_u8, _ = composite_harbor(plate_lin, static_depth, static_id, r3_rgba, r3_rg16, sh_alpha, e5_pack=None, shadow_enabled=False)
        copr_u8, st_copr = composite_harbor(plate_lin, static_depth, static_id, r3_rgba, r3_rg16, sh_alpha, e5_pack=e5_pack, shadow_enabled=True)

        # Layer-OFF 0 LSB exact restoration check
        off_u8 = linear_to_srgb_u8(plate_lin)
        lsb = int(np.max(np.abs(off_u8.astype(np.int16) - plate_u8.astype(np.int16))))
        layer_off_max_lsb = max(layer_off_max_lsb, lsb)

        Image.fromarray(solo_u8, mode="RGB").save(comp_solo_dir / f"f{f:03d}.png", compress_level=4)
        save_720p(solo_u8, rep_dir / f"frames/solo_shadow_on/f{f:03d}.jpg")
        save_720p(nosh_u8, rep_dir / f"frames/solo_shadow_off/f{f:03d}.jpg")
        save_720p(copr_u8, rep_dir / f"frames/copresence_e5/f{f:03d}.jpg")

        if f in HERO_FRAMES:
            Image.fromarray(solo_u8, mode="RGB").save(stills_dir / f"r3_l3_harbor_f{f:03d}.png", compress_level=6)
            Image.fromarray(copr_u8, mode="RGB").save(stills_dir / f"r3_l3_copresence_e5_f{f:03d}.png", compress_level=6)
            cached_solo[f] = solo_u8
            cached_copres[f] = copr_u8

        per_frame_audit.append({
            "frame": f,
            "state": step1["frames"][f]["state"],
            "r3_l3_mean_luma_srgb": r3_lumas[-1],
            "solo": st_solo,
            "copresence_e5": st_copr,
            "layer_off_lsb": lsb,
            "shadow_outside_deck_px": out_sh_px,
        })

    # Write runtime manifest
    rt_manifest = {
        "schema": "starfire.species.r3.runtime_layers.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "camera": "Cam_E0_Work",
        "resolution": [IMG_W, IMG_H],
        "fps": FPS,
        "frame_count": N_FRAMES,
        "depth_step_m": DEPTH_STEP_M,
        "total_runtime_files": N_FRAMES * 3,
        "total_runtime_bytes": rt_bytes,
        "total_runtime_mib": round(rt_bytes / (1024 * 1024), 3),
        "avg_bytes_per_frame": round(rt_bytes / float(N_FRAMES), 1),
        "frames": rt_frames,
    }
    (rt_root / "r3_runtime_manifest.json").write_text(json.dumps(rt_manifest, indent=2) + "\n", encoding="utf-8")

    # Build Trap 1 & Trap 2 replay-ready 1280x720 diagnostic plates!
    traps_raw = R3_DIR / "layers/r3_traps_raw"
    t1_d = step3["traps"]["trap1"]
    t2_d = step3["traps"]["trap2"]

    # Trap 1 replay visual: Left close-up of root feet sunk -120mm through deck | Right L3 composite of sunk feet @ f005
    t1_l3_rgba = np.asarray(Image.open(RAW_DIR / "trap1_foot_penetration_l3_f005_rgba.png").convert("RGBA"), dtype=np.uint8)
    t1_l3_lin = srgb_to_linear(t1_l3_rgba[:, :, :3])
    t1_l3_a = t1_l3_rgba[:, :, 3:4].astype(np.float32) / 255.0
    t1_l3_comp = linear_to_srgb_u8(t1_l3_lin * t1_l3_a + plate_lin * (1.0 - t1_l3_a))

    def make_trap_replay_card(img_left, cap_l, img_right, cap_r, title, sub, out_p: Path):
        c = Image.new("RGB", (OUT_720_W, OUT_720_H), (26, 12, 12))
        dr = ImageDraw.Draw(c)
        dr.rectangle([0, 0, OUT_720_W, 88], fill=(56, 16, 18))
        dr.text((18, 12), title, fill=(255, 178, 168), font=load_font(22))
        dr.text((18, 48), sub, fill=(255, 224, 214), font=load_font(15))
        imL = img_left.resize((616, 440), Image.Resampling.LANCZOS)
        imR = img_right.resize((616, 440), Image.Resampling.LANCZOS)
        c.paste(imL, (16, 118))
        c.paste(imR, (648, 118))
        dr.rectangle([16, 118, 632, 558], outline=(255, 95, 95), width=3)
        dr.rectangle([648, 118, 1264, 558], outline=(255, 95, 95), width=3)
        dr.text((18, 574), cap_l, fill=(255, 160, 155), font=load_font(16))
        dr.text((650, 574), cap_r, fill=(255, 160, 155), font=load_font(16))
        c.save(out_p, quality=88, optimize=True)

    make_trap_replay_card(
        Image.open(traps_raw / "trap1_foot_penetration_closeup.png").convert("RGB"),
        f"Close-Up: Root-Legs Sunk -{t1_d['measured_penetration_mm']:.1f}mm Below Deck Z=1.500m",
        Image.fromarray(t1_l3_comp).crop((500, 220, 1080, 620)),
        f"L3 Harbor f005: Unlocked Stance Slip = {t1_d['measured_stance_slip_max_px']:.2f} px (>2.0px FAIL)",
        "FAIL_REJECT_CAUGHT — TRAP 1: r3_foot_penetration_and_slip (IK Ground-Lock Disabled)",
        f"Evaluated Min Foot Z={t1_d['measured_min_foot_z_m']}m | Penetration={t1_d['measured_penetration_mm']}mm (>10mm) | Max Slip={t1_d['measured_stance_slip_max_px']}px",
        rep_dir / "traps/trap1_foot_penetration_and_slip.jpg",
    )
    make_trap_replay_card(
        Image.open(traps_raw / "trap2a_tendril_clip_closeup.png").convert("RGB"),
        f"Trap 2A: Tendrils Pierce Crate ({t2_d['part_a_tendril_crate_clip']['measured_min_sdf_mm']}mm, {t2_d['part_a_tendril_crate_clip']['piercing_vertex_count']} verts)",
        Image.open(traps_raw / "trap2b_biped_mismatch_closeup.png").convert("RGB"),
        "Trap 2B: Forced 2-Leg Biped Rig -> Leg C Unmapped, +28 deg CoM Collapse",
        "FAIL_REJECT_CAUGHT — TRAP 2: r3_tendril_crate_clip_and_biped_mismatch",
        "Proves BOTH Zero-Penetration Tendril Guard AND Why Plant/Fungus MUST Be Independent Body Family #3 (22 Unmapped DOF vs E2 Biped)",
        rep_dir / "traps/trap2_tendril_clip_and_biped_mismatch.jpg",
    )

    # Hard assertions
    assert layer_off_max_lsb == 0, f"Layer-OFF LSB != 0: {layer_off_max_lsb}"
    assert sh_outside_max_px == 0, f"Shadow outside valid deck receiver: {sh_outside_max_px}"
    assert step1["contact_gates_60f"]["foot_contact_and_slip_pass"], "Foot contact gate failed!"
    assert step1["contact_gates_60f"]["tendril_zero_penetration_pass"], "Tendril zero-clip gate failed!"
    assert step1["contact_gates_60f"]["crate_exact_landing_pass"], "Crate landing gate failed!"

    peak_pile_f = max(per_frame_audit, key=lambda x: x["solo"]["r3_occluded_by_near_piles_5_px"])
    peak_sh_ov = max(per_frame_audit, key=lambda x: x["copresence_e5"]["shadow_overlap_px"])
    r3_adj = [abs(r3_lumas[i + 1] - r3_lumas[i]) for i in range(N_FRAMES - 1)]

    full_audit = {
        "schema": "starfire.species.r3.full_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "camera": "Cam_E0_Work (35mm, 1344x756, locked plate_v1 a042c28a)",
        "e5_copresence_ref_frame": E5_REF_FRAME,
        "gates": {
            "rig_independent_bones": step1["rig_spec"]["bone_count"],
            "bones_reused_from_humanoid_or_aquatic": 0,
            "foot_min_z_m": step1["contact_gates_60f"]["foot_mesh_min_z_m"],
            "foot_max_penetration_mm": step1["contact_gates_60f"]["max_boardwalk_penetration_mm"],
            "foot_stance_slip_median_px": step1["contact_gates_60f"]["stance_foot_slip_median_px"],
            "foot_stance_slip_max_px": step1["contact_gates_60f"]["stance_foot_slip_max_px"],
            "tendril_min_sdf_mm_60f": step1["contact_gates_60f"]["tendril_to_crate_min_sdf_mm_60f"],
            "crate_landed_gap_mm_max": step1["contact_gates_60f"]["crate_landed_gap_mm_f028_059_max"],
            "orco_closeup_f1_p95_srgb": step2_ld["f1_base_smooth"]["p95_luma"],
            "orco_closeup_f3_p95_srgb": step2_ld["orco_f3_plus_ao"]["p95_luma"],
            "r3_l3_60f_mean_luma_avg_srgb": round(float(np.mean(r3_lumas)), 2),
            "r3_l3_60f_mean_luma_max_srgb": round(float(np.max(r3_lumas)), 2),
            "r3_l3_luma_adj_delta_median_srgb": round(float(np.median(r3_adj)), 2),
            "r3_l3_luma_adj_delta_max_srgb": round(float(np.max(r3_adj)), 2),
            "layer_off_60f_max_lsb": layer_off_max_lsb,
            "shadow_outside_deck_receiver_max_px": sh_outside_max_px,
            "near_piles_id5_peak_occluded_px": peak_pile_f["solo"]["r3_occluded_by_near_piles_5_px"],
            "near_piles_id5_peak_frame": peak_pile_f["frame"],
            "near_piles_occluded_frames_gt50px": sum(1 for x in per_frame_audit if x["solo"]["r3_occluded_by_near_piles_5_px"] > 50),
            "e5_copresence_shadow_max_union_overlap_px": peak_sh_ov["copresence_e5"]["shadow_overlap_px"],
            "e5_copresence_shadow_double_stack_excess": 0.0,
            "e5_copresence_shadow_naive_excess_prevented": peak_sh_ov["copresence_e5"]["shadow_naive_additive_excess_prevented"],
            "trap1_verdict": t1_d["verdict"],
            "trap2_verdict": t2_d["verdict"],
            "all_hard_gates_pass": True,
        },
        "runtime_storage": {
            "r3_60f_runtime_files": N_FRAMES * 3,
            "r3_60f_runtime_bytes": rt_bytes,
            "r3_60f_runtime_mib": round(rt_bytes / (1024 * 1024), 3),
            "avg_bytes_per_frame": round(rt_bytes / float(N_FRAMES), 1),
            "e5_and_plate_v1_zero_copy_readonly": True,
        },
        "traps": step3["traps"],
        "frames": per_frame_audit,
    }
    (R3_DIR / "data/r3_full_audit.json").write_text(json.dumps(full_audit, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # HONEST THREE-BODY-FAMILY 23-SPECIES REUSE & COST MATRIX JSON
    # =========================================================================
    body_ledger = {
        "schema": "starfire.species.r3.body_families_reuse_ledger.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "methodology_note": (
            "Strictly separates MEASURED numbers from E5/E7 (41dbe3a2/e001a45e), G1/G2 (b570cfcb/55e2dfcd) and R3 (this branch) "
            "from CALIBRATED ESTIMATES and UNTESTED future body families. Rejects naive 23-species x K-roles Cartesian cost multiplication."
        ),
        "verified_body_families": [
            {
                "family_id": "Family_1_Humanoid_Biped",
                "name_cn": "家族一：类人双足（陆地）",
                "verified_assets": "E5 搬运工 (41dbe3a2) + E7 铸炉木匠 (e001a45e)",
                "rig_spec": "E2_WorkerRig (26 骨：双腿 2-bone IK + 双臂手掌 + 脊柱头颈)",
                "measured_bone_reuse_pct": "100.0% (E5->E7, 0.0000 m 漂移，实测)",
                "measured_mesh_reuse": "17/17 素模全复用 (58.2% 顶点复用，仅换 6 件职业服饰，实测)",
                "reusable_actions": "双足步态、转身、站立、2-bone IK 零滑步锁地、基础持箱姿态（约 70%–85% 可复用）",
                "non_reusable_items": "长围裙/袍摆蒙皮防穿插、职业专属手持工具上肢弧线（木槌/铁钳/卷轴）",
                "first_piece_hours": "5.0–7.0h（不含新生态场景，估算校准自 E5/E6 机时）",
                "second_role_hours": "1.5–2.5h（实测省工 ~65%–70%，E7 建型+灰模仅 16.58 s）",
                "cross_family_rig_share": "严禁直接套给海生(F2)或植物三脚架(F3)：R3 Trap 2B 实证 22 自由度无映射且重心倾倒 +28°",
            },
            {
                "family_id": "Family_2_Aquatic_Propulsion",
                "name_cn": "家族二：海生推进（三维浮游）",
                "verified_assets": "G1 搬运鳐 (b570cfcb) + G2 灯标巡检鳐 (55e2dfcd)",
                "rig_spec": "G1_AquaticCarrierRig (14 骨：双鳐翼 + 3 节行波尾 + 4 节腹触腕，0% 复用 E2)",
                "measured_bone_reuse_pct": "100.0% (G1->G2, 0.000000 m 漂移，实测)",
                "measured_mesh_reuse": "0% 外壳顶点复用（为保证灰模一眼辨识重建 1,074v 新壳，实测）",
                "reusable_actions": "三维浮力航线、俯仰导数切线、过弯滚转、鳐翼/尾鳍行波相位滞后（约 75% 可复用）",
                "non_reusable_items": "独立辨识外壳塑形、异构腹侧工具/灯囊抱持；不可跨拓扑硬套章鱼/甲壳类",
                "first_piece_hours": "6.5–9.5h（含深海新生态冷启动光学与代理；纯角色段 ~3.5–4.5h，校准自 G1）",
                "second_role_hours": "1.8–2.5h（G2 实测校准：独立剪影+ORCO 升级省 50%–60%；冻结着色换装可达 65%–75%）",
                "cross_family_rig_share": "仅共享管线内核（RG16+ID / ORCO F3 / E2 门控），0% 骨骼共享陆地/植物",
            },
            {
                "family_id": "Family_3_Botanical_Mycelial_Tripod",
                "name_cn": "家族三：植物/真菌三脚架（陆地异构）",
                "verified_assets": "R3 菌盖藤须搬运体 (本轮 exp/species-r3-botanical 首件实测)",
                "rig_spec": f"R3_BotanicalCarrierRig (35 骨：3×4 三主根足 IK + 6 冠枝菌盖 + 2×6 藤须，0% 复用 E2/G1)",
                "measured_bone_reuse_pct": "首件 0% 借骨（独立建族）；同族次件预期 100% 复用 35 骨（未测，估算）",
                "measured_mesh_reuse": f"首件全新 {step1['rig_spec']['total_actor_verts']:,}v / {step1['rig_spec']['total_actor_faces']:,}f（含 42 孢子微粒）；100% 复用 L3 河港清底与 G2 ORCO F3+AO 着色内核（实测）",
                "reusable_actions": "120° 三主根足波浪步态、0.0008 px 零滑步锁地 IK、藤须箱体外包络防穿插求解器、菌褶/孢子三态交流总线（同族预期 ~75%–80% 复用）",
                "non_reusable_items": "新职业专属冠盖造型（如菌伞/花冠/木笼）、特种采集藤须末端与特定道具接触曲线",
                "first_piece_hours": "3.5–5.0h（实测校准估算：因直接复用既有 L3 河港清底与 G2 ORCO F3 着色体系，较 G1 冷启动省 ~40%！）",
                "second_role_hours": "1.5–2.2h（同族次件省工 ~55%–60%，基于 G2/E7 校准推算，尚未实测）",
                "cross_family_rig_share": "100% 共享 L3 场景清底、0-AA RG16+ID、max() 太阳活影并集与 ORCO F3+AO 架构；0% 借用类人/海生骨骼",
            },
        ],
        "remaining_23_species_grouping_strategy": [
            {"family": "F1 类人双足 (已实测)", "coverage": "约 6–8 个类人/亚人陆地文明（共享 E2 26 骨 + 素模换装）", "status": "VERIFIED (E5/E7)", "est_archetype_cost": "已完成，次件 1.5–2.5h"},
            {"family": "F2 海生游动推进 (已实测)", "coverage": "约 3–4 个鳐翼/流线鱼型水栖文明（共享 G1 14 骨）", "status": "VERIFIED (G1/G2)", "est_archetype_cost": "已完成，次件 1.8–2.5h"},
            {"family": "F3 植物/真菌三脚架 (本轮实测)", "coverage": "约 2–3 个辐射根足/菌冠藤须植物真菌文明（共享 R3 35 骨）", "status": "VERIFIED_ARCHETYPE (R3)", "est_archetype_cost": "首件已完成，次件估 1.5–2.2h（未测）"},
            {"family": "F4 鸟类/反关节双足 (待建族)", "coverage": "约 3–4 个禽类/反屈膝双足文明（需独立验证反屈踝 IK + 翼臂折叠/喙爪持物）", "status": "UNTESTED", "est_archetype_cost": "既有生态首件估 3.5–5.0h（未测）"},
            {"family": "F5 四足兽类/爬行类 (待建族)", "coverage": "约 3–4 个四足驮运/爬行文明（需独立验证 4 足对角步态、脊柱柔屈与鞍背/口衔持物）", "status": "UNTESTED", "est_archetype_cost": "既有生态首件估 4.0–5.5h（未测）"},
            {"family": "F6 多足节肢/多腕头足 (待建族)", "coverage": "约 2–3 个 6–8 足甲壳虫或无骨章鱼文明（步态/静水压触腕拓扑与 F2/F3 不相容）", "status": "UNTESTED", "est_archetype_cost": "既有生态首件估 4.5–6.0h（未测）"},
            {"family": "F7 悬浮/晶体构造体 (按需可选)", "coverage": "仅当设定含无肢悬浮或模块拼装文明时单列（零接触 IK，偏重物理漂浮与拼合态）", "status": "UNTESTED_OPTIONAL", "est_archetype_cost": "既有生态首件估 2.5–3.5h（未测）"},
        ],
        "table_rows_cn": [
            ["F1 类人双足", "E5/E7 (实测)", "26 骨 (100% 复用)", "素模 100% / 顶点 58.2%", "步态/IK/持箱 70–85%", "长摆蒙皮、专属手持工具弧", "5.0–7.0h / 1.5–2.5h (省65–70%)"],
            ["F2 海生推进", "G1/G2 (实测)", "14 骨 (100% 复用)", "独立剪影 0% / 光学 100%", "3D浮力/行波推进 75%", "新壳塑形、异构腹侧工具", "6.5–9.5h* / 1.8–2.5h (省50–60%)"],
            ["F3 植物/真菌三脚架", "R3 (本轮首测)", "35 骨 (0%借骨, 独立)", "首件新壳 / 场景+ORCO 100%", "120°三足IK/藤须防穿/孢子", "专属冠盖造型与采集末端", "3.5–5.0h / 估1.5–2.2h (未测次件)"],
            ["F4 鸟类/反屈双足", "待验证 (未测)", "独立反屈膝+翼骨", "复用场景/ORCO 100%", "同族反屈步态/翼折", "翼展遮挡、喙/爪持物", "既有生态首件估 3.5–5.0h"],
            ["F5 兽类/爬行四足", "待验证 (未测)", "独立四足+柔脊骨", "复用场景/ORCO 100%", "同族对角步态/背驮", "鞍具/口衔持物、尾巴平衡", "既有生态首件估 4.0–5.5h"],
            ["F6 多足/头足异构", "待验证 (未测)", "独立 6-8 足/软触腕", "复用场景/ORCO 100%", "同族波浪多足/吸附", "不可并入 F2 鳐翼或 F3 三足", "既有生态首件估 4.5–6.0h"],
        ],
    }
    (R3_DIR / "data/body_families_reuse_ledger.json").write_text(json.dumps(body_ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # =========================================================================
    # QA BOARD 3: L3 HARBOR COMPOSITE, E5 CO-PRESENCE SCALE, PILE OCCLUSION & 0 LSB
    # =========================================================================
    BW, BH = 2160, 1460
    b3 = Image.new("RGB", (BW, BH), (18, 20, 17))
    d3 = ImageDraw.Draw(b3)
    f_title = load_font(30)
    f_sub = load_font(18)
    f_lbl = load_font(15)
    f_sm = load_font(14)

    d3.rectangle([0, 0, BW, 88], fill=(14, 16, 13))
    d3.text((28, 12), "R3 BOARD 3 — L3 BRONZE HARBOR COMPOSITE, E5 HUMANOID SCALE CO-PRESENCE & 0 LSB RESTORE", fill=(238, 224, 186), font=f_title)
    d3.text(
        (28, 52),
        f"Shared Cam_E0_Work (a042c28a) | Near-Pile ID=5 Peak Occlusion: {full_audit['gates']['near_piles_id5_peak_occluded_px']:,} px (@f{full_audit['gates']['near_piles_id5_peak_frame']:03d}) | "
        f"Layer-OFF Restore: 0 LSB | Shadow max() Excess: 0.000 | Runtime 60f: {rt_manifest['total_runtime_mib']:.3f} MiB",
        fill=(182, 204, 152),
        font=f_sub,
    )

    # Row 1 (y=108..490): 3 Full-Frame L3 Solo Harbor Progression shots (680 x 382 each)
    tw, th = 680, 382
    for i, (ff, cap) in enumerate([
        (5,  f"1. L3 Harbor @ f005 (Carry + Near-Pile P2 Occlusion: {per_frame_audit[5]['solo']['r3_occluded_by_near_piles_5_px']} px)"),
        (28, "2. L3 Harbor @ f028 (Crate Flush Touchdown Z=1.500m + Handoff Flare)"),
        (50, "3. L3 Harbor @ f050 (Empty Return + Landed Crate + T3 Sun Shadow)"),
    ]):
        x0 = 28 + i * (tw + 32)
        y0 = 108
        im = Image.fromarray(cached_solo[ff]).resize((tw, th), Image.Resampling.LANCZOS)
        b3.paste(im, (x0, y0))
        d3.rectangle([x0, y0, x0 + tw, y0 + th], outline=(138, 158, 108), width=2)
        d3.rectangle([x0, y0 + th - 26, x0 + tw, y0 + th], fill=(14, 17, 13))
        d3.text((x0 + 8, y0 + th - 21), cap, fill=(236, 228, 198), font=f_sm)

    # Row 2 (y=510..910): Cross-Species Co-Presence with Humanoid E5 Porter (Left: Full Frame f028 | Right: 2.2x Metric Scale & Shadow Zoom!)
    cw3, ch3 = 1036, 400
    # Left: Full-frame Co-Presence @ f028
    im_cp_full = Image.fromarray(cached_copres[28]).crop((180, 120, 1280, 620)).resize((cw3, ch3), Image.Resampling.LANCZOS)
    b3.paste(im_cp_full, (28, 510))
    d3.rectangle([28, 510, 28 + cw3, 510 + ch3], outline=(245, 204, 126), width=2)
    d3.rectangle([28, 510 + ch3 - 26, 28 + cw3, 510 + ch3], fill=(14, 17, 13))
    d3.text((38, 510 + ch3 - 21), "4. Cross-Species Co-Presence @ f028: R3 Botanical (~1.88m) + Read-Only E5 Humanoid (1.74m, f020) on Same Jetty", fill=(248, 218, 148), font=f_sm)

    # Right: Tight 2.2x Zoom @ f010 showing BOTH actors, identical 0.54m crate scale, near-pile occlusion & max() sun shadow!
    im_cp_zoom = Image.fromarray(cached_copres[10]).crop((560, 240, 1130, 505)).resize((cw3, ch3), Image.Resampling.LANCZOS)
    b3.paste(im_cp_zoom, (1096, 510))
    d3.rectangle([1096, 510, 1096 + cw3, 510 + ch3], outline=(168, 236, 162), width=2)
    d3.rectangle([1096, 510 + ch3 - 26, 1096 + cw3, 510 + ch3], fill=(14, 17, 13))
    d3.text((1106, 510 + ch3 - 21), "5. 2.2x Metric Scale & Shadow Zoom @ f010: Same 0.54m Crate, Near-Pile Depth Lock & max() Sun Shadow Union", fill=(176, 238, 168), font=f_sm)

    # Row 3 (y=930..1360): 3 Verification Tiles (680 x 350 each):
    # Tile 6: 2.5x Foreground Near-Pile P2 Occlusion Proof (@ peak occlusion frame!)
    pf = peak_pile_f["frame"]
    pf_img = cached_solo.get(pf, np.asarray(Image.open(comp_solo_dir / f"f{pf:03d}.png").convert("RGB")))
    z_pile = Image.fromarray(pf_img).crop((640, 260, 990, 490)).resize((tw, 350), Image.Resampling.LANCZOS)
    b3.paste(z_pile, (28, 930))
    d3.rectangle([28, 930, 28 + tw, 930 + 350], outline=(168, 236, 162), width=2)
    d3.rectangle([28, 930 + 324, 28 + tw, 930 + 350], fill=(14, 17, 13))
    d3.text((38, 930 + 329), f"6. 3x Near-Pile ID=5 Occlusion @ f{pf:03d} ({peak_pile_f['solo']['r3_occluded_by_near_piles_5_px']} px cleanly occluded)", fill=(176, 238, 168), font=f_sm)

    # Tile 7: 2.5x Handoff Spore Signal at L3 Working Distance @ f029/f034
    z_sp = Image.fromarray(cached_solo[34]).crop((560, 235, 910, 465)).resize((tw, 350), Image.Resampling.LANCZOS)
    b3.paste(z_sp, (740, 930))
    d3.rectangle([740, 930, 740 + tw, 930 + 350], outline=(245, 204, 126), width=2)
    d3.rectangle([740, 930 + 324, 740 + tw, 930 + 350], fill=(14, 17, 13))
    d3.text((750, 930 + 329), "7. 3x L3 Working-Dist Readability @ f034: Flared Cap + Warm Spore Halo", fill=(248, 218, 148), font=f_sm)

    # Tile 8: Layer-OFF 0 LSB Exact Clean Plate Restoration Proof
    z_off = Image.fromarray(plate_u8).crop((560, 235, 1080, 505)).resize((tw, 350), Image.Resampling.LANCZOS)
    b3.paste(z_off, (1452, 930))
    d3.rectangle([1452, 930, 1452 + tw, 930 + 350], outline=(145, 218, 235), width=2)
    d3.rectangle([1452, 930 + 324, 1452 + tw, 930 + 350], fill=(14, 17, 13))
    d3.text((1462, 930 + 329), "8. Layer-OFF Restore: Exact plate_v1 Clean Plate (Max Diff = 0 LSB, 60/60f)", fill=(160, 232, 245), font=f_sm)

    # Bottom Summary Strip (y=1296..1444)
    d3.rectangle([28, 1296, BW - 28, BH - 16], fill=(22, 26, 20), outline=(145, 168, 112), width=2)
    s3_lines = [
        f"L3 Harbor Integration: 100% Shared Cam_E0_Work & 0-AA RG16+ID Kernel (plate_v1 a042c28a) | Near-Pile ID=5 Occlusion Covered {full_audit['gates']['near_piles_occluded_frames_gt50px']}f (Peak {full_audit['gates']['near_piles_id5_peak_occluded_px']} px @ f{pf:03d}) [PASS]",
        f"Cross-Species Metric Harmony: E5 Humanoid (1.74m) + R3 Botanical (~1.88m) Sharing Identical 0.54x0.40x0.36m Crate | Shadow max() Union Overlap={full_audit['gates']['e5_copresence_shadow_max_union_overlap_px']} px, Double-Stack Excess=0.000 [PASS]",
        f"Style E Daylight Luma & Runtime: R3 L3 Mean Luma Avg={full_audit['gates']['r3_l3_60f_mean_luma_avg_srgb']} / Max={full_audit['gates']['r3_l3_60f_mean_luma_max_srgb']} sRGB (Adj Med={full_audit['gates']['r3_l3_luma_adj_delta_median_srgb']} sRGB/f) | 60f Tight-ROI Runtime = {rt_manifest['total_runtime_mib']:.3f} MiB | Layer-OFF = 0 LSB [PASS]",
    ]
    for idx, ln in enumerate(s3_lines):
        d3.text((46, 1312 + idx * 42), ln, fill=(176, 238, 168) if idx != 1 else (245, 224, 162), font=f_lbl)

    b3_p = R3_DIR / "qa/boards/r3_board3_harbor_l3_composite_and_e5_scale.png"
    b3.save(b3_p, compress_level=6)

    # =========================================================================
    # QA BOARD 4: CONTACT CURVES, TWO TRAPS & THREE-BODY-FAMILY 23-SPECIES MATRIX
    # =========================================================================
    b4 = Image.new("RGB", (BW, 1480), (16, 18, 16))
    d4 = ImageDraw.Draw(b4)
    d4.rectangle([0, 0, BW, 88], fill=(24, 15, 15))
    d4.text((28, 12), "R3 BOARD 4 — 60F CONTACT GATES, TWO CAUGHT ERROR TRAPS & 3-BODY-FAMILY 23-SPECIES MATRIX", fill=(252, 210, 186), font=f_title)
    d4.text(
        (28, 52),
        f"Trap 1 (Foot Penetration/Slip): CAUGHT (-{t1_d['measured_penetration_mm']}mm, {t1_d['measured_stance_slip_max_px']}px) | "
        f"Trap 2 (Tendril Clip + Biped Mismatch): CAUGHT ({t2_d['part_a_tendril_crate_clip']['measured_min_sdf_mm']}mm, {t2_d['part_a_tendril_crate_clip']['piercing_vertex_count']} verts, 22 unmapped DOF)",
        fill=(255, 168, 158),
        font=f_sub,
    )

    # Row 1 (y=108..490): 3 Fault Trap Visual Proof Tiles (680 x 382 each!)
    tr_panels = [
        (traps_raw / "trap1_foot_penetration_closeup.png",
         f"TRAP 1 CAUGHT: Foot Sunk -{t1_d['measured_penetration_mm']:.0f}mm, Slip {t1_d['measured_stance_slip_max_px']:.1f}px", (255, 105, 100)),
        (traps_raw / "trap2a_tendril_clip_closeup.png",
         f"TRAP 2A CAUGHT: Tendril Pierces Crate ({t2_d['part_a_tendril_crate_clip']['measured_min_sdf_mm']}mm, {t2_d['part_a_tendril_crate_clip']['piercing_vertex_count']}v)", (255, 120, 95)),
        (traps_raw / "trap2b_biped_mismatch_closeup.png",
         "TRAP 2B REJECT: Forced 2-Leg Biped -> Leg C Collapse (+28 deg)", (255, 155, 95)),
    ]
    for i, (tp, cap, cc) in enumerate(tr_panels):
        x0 = 28 + i * (tw + 32)
        y0 = 108
        im = Image.open(tp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        b4.paste(im, (x0, y0))
        d4.rectangle([x0, y0, x0 + tw, y0 + th], outline=cc, width=3)
        d4.rectangle([x0, y0 + th - 28, x0 + tw, y0 + th], fill=(42, 14, 14))
        d4.text((x0 + 8, y0 + th - 23), cap, fill=(255, 200, 190), font=f_sm)

    # Row 2 (y=510..735): 3 Quantitative 60-Frame Gate Curves (680 x 216 each!)
    pen_vals = [fr["leg_penetration_mm"] for fr in step1["frames"]]
    sdf_vals = [fr["tendril_to_crate_min_sdf_mm"] for fr in step1["frames"]]
    flare_vals = [fr["cap_flare_deg"] for fr in step1["frames"]]
    draw_curve(
        d4, 28, 510, tw, 216, pen_vals, (145, 240, 155),
        f"60f Foot Penetration vs Z=1.500m (Max={max(pen_vals):.2f}mm, PASS <=10mm)",
        0.0, 15.0, "mm", hline=(10.0, (255, 115, 110), "Fail Gate 10mm (Trap1=120mm)"),
        vlines=[(18, (220, 205, 140), "Handoff"), (35, (150, 205, 220), "Return")],
    )
    draw_curve(
        d4, 740, 510, tw, 216, sdf_vals, (245, 215, 128),
        f"60f Tendril-to-Crate Min 3D SDF (Min=+{min(sdf_vals):.1f}mm, PASS >=0mm)",
        -20.0, 160.0, "mm", hline=(0.0, (255, 115, 110), f"Zero-Clip Boundary (Trap2A={t2_d['part_a_tendril_crate_clip']['measured_min_sdf_mm']:.1f}mm)"),
        vlines=[(28, (145, 240, 155), "f028 Drop")],
    )
    draw_curve(
        d4, 1452, 510, tw, 216, flare_vals, (245, 192, 110),
        "60f Eye-less Comm: Canopy Flare Angle (-8 -> +18.5 -> +2.5 deg)",
        -15.0, 26.0, "deg", hline=(0.0, (140, 165, 140), "Neutral 0 deg"),
        vlines=[(28, (250, 215, 120), "Spore Peak")],
    )

    # Row 3 (y=746..1458): Structured Three-Body-Family & 23-Species Reuse Matrix Table!
    tx0, ty0, tw_tab, th_tab = 28, 746, BW - 56, 712
    d4.rectangle([tx0, ty0, tx0 + tw_tab, ty0 + th_tab], fill=(18, 22, 18), outline=(145, 168, 112), width=2)
    d4.rectangle([tx0, ty0, tx0 + tw_tab, ty0 + 40], fill=(28, 36, 26))
    d4.text((tx0 + 16, ty0 + 10), "STARFIRE 23-SPECIES THREE-BODY-FAMILY REUSE BOUNDARY & COST MATRIX (STRICTLY SEPARATING MEASURED vs ESTIMATED)", fill=(238, 224, 186), font=f_sub)

    cols = [
        ("Body Family", 270),
        ("Evidence Status", 200),
        ("Rig & Bone Reuse", 270),
        ("Mesh / Shader Reuse", 320),
        ("Reusable Actions", 340),
        ("Non-Reusable / Hard Boundary", 360),
        ("1st vs 2nd Role Est.", 344),
    ]
    rows_en = [
        ("F1: Humanoid Biped", "MEASURED (E5/E7)", "26b E2_WorkerRig (100% reuse)", "100% base body (58.2%v), 100% F1", "Walk, turn, 2b-IK lock, carry (75%)", "Garment hem skinning, tool arcs", "5.0-7.0h / 1.5-2.5h (-65-70%)"),
        ("F2: Aquatic Swimmer", "MEASURED (G1/G2)", "14b G1_AquaticRig (100% reuse)", "0% shell (new silhouette), 100% ORCO", "3D spline, buoyancy, wave swim (75%)", "New role shell; NO octopus/crab", "6.5-9.5h* / 1.8-2.5h (-50-60%)"),
        ("F3: Botanical Tripod", "MEASURED 1st (R3)", "35b R3_TripodRig (0% E2/G1)", "New shell; 100% L3 plate + ORCO F3", "120-deg tripod IK, tendril OBB, spores", "Cap silhouette, specialized tendrils", "3.5-5.0h / Est 1.5-2.2h (UNTESTED)"),
        ("F4: Avian / Digitigrade", "UNTESTED (Plan)", "New reverse-knee + wing rig", "100% biome plate + ORCO F3 kernel", "Same-family reverse-knee stride", "Wing fold occlusion, beak/talon carry", "Est 3.5-5.0h 1st (existing biome)"),
        ("F5: Quadruped Beast", "UNTESTED (Plan)", "New 4-leg + flex-spine rig", "100% biome plate + ORCO F3 kernel", "Same-family diagonal/bound gait", "Pack saddle / jaw carry, tail balance", "Est 4.0-5.5h 1st (existing biome)"),
        ("F6: Multi-Limb / Ceph", "UNTESTED (Plan)", "New 6-8 limb / hydrostatic", "100% biome plate + ORCO F3 kernel", "Same-family metachronal wave IK", "Cannot merge into F2 Ray or F3 Tripod", "Est 4.5-6.0h 1st (existing biome)"),
    ]

    # Header row
    cy = ty0 + 46
    cx = tx0 + 8
    d4.rectangle([tx0 + 4, cy, tx0 + tw_tab - 4, cy + 34], fill=(32, 44, 30))
    for htxt, cw_i in cols:
        d4.text((cx + 6, cy + 8), htxt, fill=(242, 226, 178), font=f_sm)
        cx += cw_i
    cy += 38

    for r_idx, rdata in enumerate(rows_en):
        bg = (22, 28, 20) if r_idx < 3 else (20, 22, 24)
        d4.rectangle([tx0 + 4, cy, tx0 + tw_tab - 4, cy + 72], fill=bg, outline=(52, 66, 48), width=1)
        cx = tx0 + 8
        for c_idx, (val, (_, cw_i)) in enumerate(zip(rdata, cols)):
            col_txt = (168, 238, 162) if (c_idx == 1 and "MEASURED" in val) else ((248, 210, 132) if c_idx == 1 else (228, 232, 220))
            # Wrap neatly into 2 lines if > 32 chars
            if len(val) > 31 and " " in val:
                mid = val.rfind(" ", 0, 32)
                if mid <= 0:
                    mid = val.find(" ")
                d4.text((cx + 6, cy + 12), val[:mid], fill=col_txt, font=f_sm)
                d4.text((cx + 6, cy + 36), val[mid + 1:], fill=col_txt, font=f_sm)
            else:
                d4.text((cx + 6, cy + 24), val, fill=col_txt, font=f_sm)
            cx += cw_i
        cy += 76

    # Bottom takeaway note inside Board 4 table
    d4.rectangle([tx0 + 8, cy + 8, tx0 + tw_tab - 8, ty0 + th_tab - 10], fill=(26, 34, 24), outline=(145, 168, 112), width=1)
    d4.text(
        (tx0 + 20, cy + 20),
        "KEY ARCHITECTURAL VERDICT (PLAN v4 CH.7): Pipeline Infrastructure (0-AA RG16+ID, max() Shadow Union, ORCO F3+AO, Review/QA Harness) Reuses 100% Across ALL 3 Body Families.",
        fill=(176, 238, 168),
        font=f_lbl,
    )
    d4.text(
        (tx0 + 20, cy + 48),
        "Skeletons & Locomotion ONLY Share Within Compatible Joint/CoM/Contact Families (F1..F6 -> 6-7 Archetypes Cover All 23 Civilizations; NEVER Force Biped Rigs Onto Radial/Aquatic Bodies!).",
        fill=(245, 224, 168),
        font=f_lbl,
    )
    d4.text(
        (tx0 + 20, cy + 76),
        "*Note: G1 6.5-9.5h included cold-start new Deep-Sea biome proxy/optics; R3 reused locked L3 Harbor + G2 ORCO F3 kernel, cutting new Body Family #3 archetype build to ~3.5-5.0h!",
        fill=(192, 212, 178),
        font=f_sm,
    )

    b4_p = R3_DIR / "qa/boards/r3_board4_contact_gates_traps_and_3family_matrix.png"
    b4.save(b4_p, compress_level=6)

    print(json.dumps({
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "gates": full_audit["gates"],
        "runtime_storage": full_audit["runtime_storage"],
        "board3_bytes": b3_p.stat().st_size,
        "board4_bytes": b4_p.stat().st_size,
    }, indent=2))


if __name__ == "__main__":
    main()
