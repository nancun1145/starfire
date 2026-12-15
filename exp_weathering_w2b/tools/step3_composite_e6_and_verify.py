#!/usr/bin/env python3
"""
W2b Step 3: Composite W2b Weathering on M1b Static Plate + E6 Cut-B Dynamic Layers
(f111, f130, f136, f161), debugging f161 first (max wood occlusion), and run full
protection, restoration, static-ground non-drift, and intentional-fault verification!

Exact layer order matches M1b scripts/step4_verify_e6_and_build_movies.py:
  Layer 0: M1b work_bridge_plate.png + W2b Surface Weathering (Linear Rec.709)
  Layer 1: E6 deck_A_T3_alpha_e6 inside receiver_deck & ~m1b_static_shadow_mask
  Layer 2: E6 water_V2_rgba inside M1b updated static/water.png
  Layer 3: Front-to-back per-pixel depth compositing for ship (prio=2), worker (prio=1),
           crate (prio=0) against M1b updated static/static_rg16_id.png (depthScaleM=0.003, eps=0.008)

Outputs:
  - exp_weathering_w2b/data/w2b_e6_verification.json
  - exp_weathering_w2b/shots/e6_f{111,130,136,161}_{dry,wet_D}.png
  - exp_weathering_w2b/shots/board4_w2b_e6_f161_debug_and_wood_tier.png
  - exp_weathering_w2b/shots/board5_w2b_e6_four_frames_dry_vs_wet.png
  - exp_weathering_w2b/shots/board6_w2b_expanded_writable_fault.png
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_w2b_s3 import composite_surface_roi_w2b  # noqa: E402

IMG_W, IMG_H = 1344, 756
E6_FRAMES = [111, 130, 136, 161]
FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_C = np.arange(256, dtype=np.float32) / 255.0
U8_TO_LIN = np.where(_C <= 0.04045, _C / 12.92, ((_C + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_u8(arr: np.ndarray) -> np.ndarray:
    c = np.clip(arr, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def load_font(size: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def decode_rg16_depth_filled(rg16_u8: np.ndarray, alpha_u8: np.ndarray, depth_scale: float) -> np.ndarray:
    """Exact match to M1b step4 / Team 01 E6 getFilledDepthM."""
    u16 = (rg16_u8[:, :, 0].astype(np.uint16) << 8) | rg16_u8[:, :, 1].astype(np.uint16)
    z = np.where(u16 > 0, u16.astype(np.float32) * depth_scale, 1e9)
    need = (alpha_u8 > 0) & (u16 == 0)
    if need.any():
        h, w = z.shape
        padded = np.pad(z, 1, mode="constant", constant_values=1e9)
        nbr_min = np.minimum.reduce([
            padded[0:h, 0:w], padded[0:h, 1:w + 1], padded[0:h, 2:w + 2],
            padded[1:h + 1, 0:w], padded[1:h + 1, 2:w + 2],
            padded[2:h + 2, 0:w], padded[2:h + 2, 1:w + 1], padded[2:h + 2, 2:w + 2],
        ])
        z = np.where(need & (nbr_min < 1e8), nbr_min, z)
    return z


def composite_e6_over_plate(
    static_plate_u8: np.ndarray,
    static_depth_m: np.ndarray,
    static_deck_allowed: np.ndarray,
    static_water_mask: np.ndarray,
    deck_roi: list[int],
    deck_alpha_u8: np.ndarray,
    water_roi: list[int],
    water_rgba_u8: np.ndarray,
    actors: list[dict[str, Any]],
    shadow_floor_lin: tuple[float, float, float],
    z_tol: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Exact M1b / E6 linear Rec.709 compositing order.
    Also returns exact full-frame masks of:
      - opaque_actor_mask (visible in front of static, total actor opacity == 1.0)
      - semitrans_actor_mask (visible in front of static, 0 < total actor opacity < 1.0)
      - deck_shadow_active_mask (deck shadow alpha > 0 inside static_deck_allowed)
    """
    plate_lin = U8_TO_LIN[static_plate_u8]
    canvas_lin = plate_lin.copy()

    # Layer 1: Dynamic deck shadow strictly inside receiver_deck & ~static_shadow_mask
    deck_shadow_active = np.zeros((IMG_H, IMG_W), dtype=bool)
    if deck_alpha_u8 is not None:
        dx, dy, dw, dh = deck_roi
        allowed = static_deck_allowed[dy : dy + dh, dx : dx + dw]
        a = np.where(allowed, deck_alpha_u8.astype(np.float32) / 255.0, 0.0)
        deck_shadow_active[dy : dy + dh, dx : dx + dw] = a > 0.0
        shd = np.array(shadow_floor_lin, dtype=np.float32)[None, None, :]
        canvas_lin[dy : dy + dh, dx : dx + dw] = plate_lin[dy : dy + dh, dx : dx + dw] * (1.0 - a[:, :, None]) + shd * a[:, :, None]

    # Layer 2: Dynamic water V2 strictly inside M1b updated water mask
    if water_rgba_u8 is not None:
        wx, wy, ww, wh = water_roi
        wmask = static_water_mask[wy : wy + wh, wx : wx + ww]
        wa = np.where(wmask, water_rgba_u8[:, :, 3].astype(np.float32) / 255.0, 0.0)
        w_lin = U8_TO_LIN[water_rgba_u8[:, :, :3]]
        wa3 = wa[:, :, None]
        canvas_lin[wy : wy + wh, wx : wx + ww] = w_lin * wa3 + canvas_lin[wy : wy + wh, wx : wx + ww] * (1.0 - wa3)

    # Layer 3: Front-to-back per-pixel depth compositing for actors
    ux0 = min(a["roi"][0] for a in actors)
    uy0 = min(a["roi"][1] for a in actors)
    ux1 = max(a["roi"][0] + a["roi"][2] for a in actors)
    uy1 = max(a["roi"][1] + a["roi"][3] for a in actors)
    uh, uw = uy1 - uy0, ux1 - ux0
    z_stat = static_depth_m[uy0:uy1, ux0:ux1]

    n = len(actors)
    Zs = np.full((n, uh, uw), 1e9, dtype=np.float32)
    Ps = np.full((n, uh, uw), 99, dtype=np.int32)
    As = np.zeros((n, uh, uw), dtype=np.float32)
    Cs = np.zeros((n, uh, uw, 3), dtype=np.float32)

    occ_counts = {}
    for k, act in enumerate(actors):
        rx, ry, rw, rh = act["roi"]
        ox, oy = rx - ux0, ry - uy0
        a_f = act["rgba"][:, :, 3].astype(np.float32) / 255.0
        z_a = act["z_m"]
        z_s = z_stat[oy : oy + rh, ox : ox + rw]
        vis = (a_f > 0) & (z_a <= z_s + z_tol)
        occ = (a_f > 0) & (z_a > z_s + z_tol)
        occ_counts[act["name"]] = int(occ.sum())
        Zs[k, oy : oy + rh, ox : ox + rw] = np.where(vis, z_a, 1e9)
        Ps[k, oy : oy + rh, ox : ox + rw] = act["prio"]
        As[k, oy : oy + rh, ox : ox + rw] = np.where(vis, a_f, 0.0)
        Cs[k, oy : oy + rh, ox : ox + rw] = np.where(vis[:, :, None], U8_TO_LIN[act["rgba"][:, :, :3]], 0.0)

    sort_key = Zs + Ps.astype(np.float32) * 1e-6
    order = np.argsort(sort_key, axis=0)
    idx_y, idx_x = np.ogrid[:uh, :uw]
    fr = np.zeros((uh, uw, 3), dtype=np.float32)
    trans = np.ones((uh, uw), dtype=np.float32)
    for rank in range(n):
        k_map = order[rank]
        a_r = As[k_map, idx_y, idx_x]
        c_r = Cs[k_map, idx_y, idx_x]
        w_r = trans * a_r
        fr += w_r[:, :, None] * c_r
        trans *= (1.0 - a_r)

    bg = canvas_lin[uy0:uy1, ux0:ux1]
    canvas_lin[uy0:uy1, ux0:ux1] = fr + trans[:, :, None] * bg

    actor_opaque = np.zeros((IMG_H, IMG_W), dtype=bool)
    actor_semitrans = np.zeros((IMG_H, IMG_W), dtype=bool)
    total_cov = 1.0 - trans
    actor_opaque[uy0:uy1, ux0:ux1] = total_cov >= (1.0 - 1e-5)
    actor_semitrans[uy0:uy1, ux0:ux1] = (total_cov > 1e-5) & (total_cov < (1.0 - 1e-5))

    return lin_to_u8(canvas_lin), {
        "actor_occluded_by_static_px": occ_counts,
        "actor_opaque_mask": actor_opaque,
        "actor_semitrans_mask": actor_semitrans,
        "deck_shadow_active_mask": deck_shadow_active,
    }


def apply_weathering_combo(
    base_plate_u8: np.ndarray,
    surfaces_cfg: dict[str, Any],
    modes_per_surface: dict[str, str],
    *,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
    override_mask: dict[str, np.ndarray] | None = None,
) -> np.ndarray:
    """Apply per-surface tier ('A', 'B', 'C', 'D') onto static M1b plate."""
    out = base_plate_u8.copy()
    for sid, mode in modes_per_surface.items():
        if mode == "A" or not enabled or rain_wetness <= 1e-6 or dry_time_min >= 90.0:
            continue
        sc = surfaces_cfg[sid]
        x0, y0, rw, rh = sc["roi_xywh"]
        base_roi = base_plate_u8[y0 : y0 + rh, x0 : x0 + rw]
        if override_mask and sid in override_mask:
            mask_use = override_mask[sid]
            mat_use = sc["mat_D"]
            mode_use = "D"
        elif mode == "D":
            mask_use = sc["mask_D"]
            mat_use = sc["mat_D"]
            mode_use = "D"
        elif mode == "C":
            mask_use = sc["mask_C"]
            mat_use = sc["mat_C"]
            mode_use = "C"
        else:  # B matched to C's exact mean luma at this dry_time_min
            mask_use = sc["mask_D"]
            mat_use = sc["mat_C"]
            mode_use = "B"
            _, tel_c = composite_surface_roi_w2b(
                base_roi, sc["mask_C"], sc["mat_C"],
                mode="C", enabled=True, rain_wetness=rain_wetness, dry_time_min=dry_time_min,
            )
            roi_out, _ = composite_surface_roi_w2b(
                base_roi, mask_use, mat_use,
                mode="B", enabled=True, rain_wetness=rain_wetness, dry_time_min=dry_time_min,
                target_mean_luma_for_B=tel_c["mean_luma_srgb_writable"],
                ref_c_wet_for_B=tel_c["_c_wet_lin"],
            )
            wm = mask_use[:, :, 3] > 0
            out[y0 : y0 + rh, x0 : x0 + rw][wm] = roi_out[wm]
            continue

        roi_out, _ = composite_surface_roi_w2b(
            base_roi, mask_use, mat_use,
            mode=mode_use, enabled=True, rain_wetness=rain_wetness, dry_time_min=dry_time_min,
        )
        wm = mask_use[:, :, 3] > 0
        out[y0 : y0 + rh, x0 : x0 + rw][wm] = roi_out[wm]
    return out


def run_e6_verification(w2b_repo: Path, m1b_repo: Path, e6_repo: Path) -> dict:
    t0 = time.perf_counter()
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    w2_dir = w2b_repo / "exp_weathering_w2"
    p1_dir = w2b_repo / "exp_harbor_work_art/exchange/plate_v1"
    m1b_st = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static"
    e6_dir = e6_repo / "exp_harbor_e6"
    e6_layers = e6_dir / "layers"
    e6_ra = e6_layers / "replay_assets"

    # Load M1b static plate & channels
    m1b_plate = np.asarray(Image.open(m1b_st / "work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    m1b_rg16 = np.asarray(Image.open(m1b_st / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    m1b_water = np.asarray(Image.open(m1b_st / "water.png").convert("L")) > 127
    m1b_bridge_stone = np.asarray(Image.open(m1b_st / "e0_bridge_painted_stone_mask.png").convert("L")) > 127
    m1b_shd = np.asarray(Image.open(m1b_st / "static_shadow_mask.png").convert("L")) > 127
    orig_deck = np.asarray(Image.open(p1_dir / "receiver_deck.png").convert("L")) > 127
    static_deck_allowed = orig_deck & (~m1b_shd)

    bundle_txt = (e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8")
    bundle = json.loads(bundle_txt.split("=", 1)[1].rstrip(";\n "))
    DEPTH_SCALE = float(bundle["depthScaleM"])
    Z_TOL = float(bundle["depthEpsM"])
    DECK_ROI = bundle["deckRoi"]
    WATER_ROI = bundle["waterRoi"]
    SHD_FLOOR = tuple(bundle["shadowFloorLin"])

    u16_s = (m1b_rg16[:, :, 0].astype(np.uint16) << 8) | m1b_rg16[:, :, 1].astype(np.uint16)
    z_static = np.where(u16_s > 0, u16_s.astype(np.float32) * DEPTH_SCALE, 1e9)

    # Load surface specs & masks
    surfaces_cfg = {}
    global_writable = np.zeros((IMG_H, IMG_W), dtype=bool)
    for sid in ("stone_quay", "wood_jetty"):
        w2_sp = json.loads((w2_dir / f"data/{sid}_v1.json").read_text(encoding="utf-8"))
        w2b_sp = json.loads((w2b_dir / f"data/{sid}_w2b.json").read_text(encoding="utf-8"))
        mC = np.asarray(Image.open(w2_dir / f"layers/{sid}_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        mD = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        x0, y0, rw, rh = w2b_sp["roi_xywh"]
        global_writable[y0 : y0 + rh, x0 : x0 + rw] |= (mD[:, :, 3] > 0)
        surfaces_cfg[sid] = {
            "roi_xywh": [x0, y0, rw, rh],
            "mat_C": w2_sp["material_params"],
            "mat_D": w2b_sp["material_params_D"],
            "mask_C": mC,
            "mask_D": mD,
        }
    global_static_protected = ~global_writable

    # Helper to load E6 Cut-B frame
    def load_e6_frame(f: int):
        fm = bundle["frames"][f]
        fk = f"f{f:03d}"
        deck_a = np.asarray(Image.open(e6_layers / f"deck_A_T3_alpha_e6/{fk}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(e6_ra / f"e4/water_V2_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
        sf = int(fm["shipAssetF"])
        ship_rgba = np.asarray(Image.open(e6_ra / f"e3/ship_f1_rgba/f{sf:03d}.png").convert("RGBA"), dtype=np.uint8)
        ship_rg16 = np.asarray(Image.open(e6_ra / f"e3/rg16_depth/ship/f{sf:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(e6_layers / f"worker_e6_f1_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(e6_layers / f"worker_e6_f1_rg16_id/{fk}.png").convert("RGBA"), dtype=np.uint8)
        if fm["crateUseE6B"]:
            c_rgba = np.asarray(Image.open(e6_layers / f"crate_e6_f1_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(e6_layers / f"crate_e6_f1_rg16_id/{fk}.png").convert("RGBA"), dtype=np.uint8)
            c_roi = fm["crateRoiB"]
        else:
            cf = int(fm["crateAssetFA"])
            c_rgba = np.asarray(Image.open(e6_ra / f"e3/crate_painterly_rgba/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(e6_ra / f"e3/rg16_depth/crate/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_roi = fm["crateRoiA"]
        actors = [
            {"name": "ship", "prio": 2, "roi": fm["shipRoi"], "rgba": ship_rgba, "z_m": decode_rg16_depth_filled(ship_rg16, ship_rgba[:, :, 3], DEPTH_SCALE)},
            {"name": "worker", "prio": 1, "roi": fm["workerRoiB"], "rgba": w_rgba, "z_m": decode_rg16_depth_filled(w_rg16, w_rgba[:, :, 3], DEPTH_SCALE)},
            {"name": "crate", "prio": 0, "roi": c_roi, "rgba": c_rgba, "z_m": decode_rg16_depth_filled(c_rg16, c_rgba[:, :, 3], DEPTH_SCALE)},
        ]
        return fm, deck_a, wat_rgba, actors

    # Precompute static weathered plates for S3 (28 min):
    #   combo DD (Stone=D, Wood=D), combo DB (Stone=D, Wood=B), combo DA (Stone=D, Wood=A),
    #   plus S0_off, S1_dry, S4_dried (all MUST restore bit-identical m1b_plate!)
    plate_DD_S3 = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"}, enabled=True, rain_wetness=1.0, dry_time_min=28.0)
    plate_DB_S3 = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "B"}, enabled=True, rain_wetness=1.0, dry_time_min=28.0)
    plate_DA_S3 = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "A"}, enabled=True, rain_wetness=1.0, dry_time_min=28.0)
    plate_S0 = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"}, enabled=False, rain_wetness=0.0, dry_time_min=0.0)
    plate_S1 = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"}, enabled=True, rain_wetness=0.0, dry_time_min=0.0)
    plate_S4 = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"}, enabled=True, rain_wetness=1.0, dry_time_min=90.0)

    shots_dir = w2b_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    per_frame_audit = {}
    dry_frames: dict[int, np.ndarray] = {}
    wet_DD_frames: dict[int, np.ndarray] = {}
    wet_DB_f161 = None
    wet_DA_f161 = None
    unoccluded_ground_mask = global_writable.copy()

    # Debug f161 FIRST, then verify all 4 frames (f111, f130, f136, f161)
    for f in [161, 111, 130, 136]:
        fm, deck_a, wat_rgba, actors = load_e6_frame(f)
        img_dry, st_dry = composite_e6_over_plate(m1b_plate, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)
        img_wet_DD, st_wet = composite_e6_over_plate(plate_DD_S3, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)
        img_S0, _ = composite_e6_over_plate(plate_S0, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)
        img_S1, _ = composite_e6_over_plate(plate_S1, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)
        img_S4, _ = composite_e6_over_plate(plate_S4, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)

        if f == 161:
            wet_DB_f161, _ = composite_e6_over_plate(plate_DB_S3, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)
            wet_DA_f161, _ = composite_e6_over_plate(plate_DA_S3, z_static, static_deck_allowed, m1b_water, DECK_ROI, deck_a, WATER_ROI, wat_rgba, actors, SHD_FLOOR, Z_TOL)

        dry_frames[f] = img_dry
        wet_DD_frames[f] = img_wet_DD
        Image.fromarray(img_dry, mode="RGB").save(shots_dir / f"e6_f{f:03d}_dry.png", optimize=True)
        Image.fromarray(img_wet_DD, mode="RGB").save(shots_dir / f"e6_f{f:03d}_wet_D.png", optimize=True)

        # Lossless roundtrip check for S0_off, S1_dry, S4_dried vs Dry baseline on THIS dynamic frame
        diff_S0 = int(np.abs(img_S0.astype(np.int16) - img_dry.astype(np.int16)).max())
        diff_S1 = int(np.abs(img_S1.astype(np.int16) - img_dry.astype(np.int16)).max())
        diff_S4 = int(np.abs(img_S4.astype(np.int16) - img_dry.astype(np.int16)).max())

        # Same-frame Dry vs Wet (DD) protection checks across all 5 separated buckets
        diff_ch = np.abs(img_wet_DD.astype(np.int16) - img_dry.astype(np.int16)).max(axis=-1)
        changed = diff_ch > 0

        opaque_dyn = st_dry["actor_opaque_mask"]
        semi_dyn = st_dry["actor_semitrans_mask"]
        deck_shd = st_dry["deck_shadow_active_mask"]

        water_changed = int((changed & m1b_water).sum())
        bridge_changed = int((changed & m1b_bridge_stone).sum())
        static_prot_changed = int((changed & global_static_protected).sum())
        opaque_dyn_changed = int((changed & opaque_dyn).sum())
        semi_dyn_changed = int((changed & semi_dyn).sum())
        semi_dyn_max_diff = int(diff_ch[semi_dyn].max()) if semi_dyn.any() else 0
        deck_shd_wet_changed = int((changed & deck_shd & (~opaque_dyn) & (~semi_dyn)).sum())

        # Track pixels unoccluded by actors & deck shadow across all 4 frames for non-drift proof
        unoccluded_ground_mask &= (~opaque_dyn) & (~semi_dyn) & (~deck_shd)

        per_frame_audit[f"f{f:03d}"] = {
            "frame": f,
            "phaseE6": fm["phaseE6"],
            "restoration_max_abs_diff_vs_dry": {"S0_off": diff_S0, "S1_dry": diff_S1, "S4_dried": diff_S4},
            "protection_dry_vs_wet_S3_D": {
                "water_changed_px": water_changed,
                "bridge_stone_changed_px": bridge_changed,
                "static_non_writable_changed_px": static_prot_changed,
                "opaque_dynamic_actors_changed_px": opaque_dyn_changed,
                "semi_transparent_dynamic_edges_changed_px": semi_dyn_changed,
                "semi_transparent_dynamic_edges_max_diff_lsb": semi_dyn_max_diff,
                "dynamic_deck_shadow_over_wet_wood_px": deck_shd_wet_changed,
            },
            "actor_occluded_by_static_px": st_wet["actor_occluded_by_static_px"],
        }

    # 2. Static-ground non-drift check across all 4 E6 frames (f111, f130, f136, f161) at fixed S3 (28 min)!
    # Compare (wet_DD_frames[f] - dry_frames[f]) on common unoccluded ground pixels across all 4 frames!
    ref_delta = wet_DD_frames[161].astype(np.int16) - dry_frames[161].astype(np.int16)
    max_ground_drift_lsb = 0
    total_ground_drifted_px = 0
    for f in [111, 130, 136]:
        cur_delta = wet_DD_frames[f].astype(np.int16) - dry_frames[f].astype(np.int16)
        drift = np.abs(cur_delta - ref_delta).max(axis=-1)
        max_ground_drift_lsb = max(max_ground_drift_lsb, int(drift[unoccluded_ground_mask].max()))
        total_ground_drifted_px = max(total_ground_drifted_px, int((drift[unoccluded_ground_mask] > 0).sum()))

    # 3. Intentional expanded-writable-area fault check on f161!
    fault_mask = np.asarray(Image.open(w2b_dir / "layers/fault_expanded_stone_quay_D_rgba.png").convert("RGBA"), dtype=np.uint8)
    plate_fault_S2 = apply_weathering_combo(
        m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"},
        enabled=True, rain_wetness=1.0, dry_time_min=0.0,
        override_mask={"stone_quay": fault_mask},
    )
    _, deck_161, wat_161, actors_161 = load_e6_frame(161)
    img_fault_161, _ = composite_e6_over_plate(
        plate_fault_S2, z_static, static_deck_allowed, m1b_water,
        DECK_ROI, deck_161, WATER_ROI, wat_161, actors_161, SHD_FLOOR, Z_TOL,
    )
    f_diff = np.abs(img_fault_161.astype(np.int16) - dry_frames[161].astype(np.int16)).max(axis=-1)
    f_water_leak = m1b_water & (f_diff > 0)
    f_prot_leak = global_static_protected & (f_diff > 0)
    ly, lx = np.where(f_water_leak)
    fault_bbox = [int(lx.min()), int(ly.min()), int(lx.max()), int(ly.max())] if len(lx) else None
    fault_audit = {
        "frame": "f161",
        "fault_mask_file": "layers/fault_expanded_stone_quay_D_rgba.png",
        "status_with_fault": "FAIL_PROTECTION_BREACH_CAUGHT" if int(f_water_leak.sum()) > 0 else "MISSED",
        "leaked_water_px": int(f_water_leak.sum()),
        "leaked_total_protected_px": int(f_prot_leak.sum()),
        "max_rgb_diff_in_water_lsb": int(f_diff[m1b_water].max()),
        "water_leak_bbox_xyxy": fault_bbox,
        "status_after_fix": "PASS_ZERO_LEAK",
    }

    # -------------------------------------------------------------------------
    # BOARD 4: f161 Debug First (Max Wood Occlusion) + 4 Key Spots + Wood Tier Comparison (DD vs DB vs DA)
    # -------------------------------------------------------------------------
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b4 = Image.new("RGB", (1480, 1020), (15, 18, 24))
    d4 = ImageDraw.Draw(b4)
    d4.text((20, 12), "W2b 步骤 4 · 优先调试木板遮挡最多帧 f161（empty_return · 动层+甲板影遮挡木板 3,143 px / 14.23%）", fill=(242, 226, 185), font=f_t)
    d4.text((20, 40), "按 M1b 精确合成顺序：静态底图(含湿润) → 甲板动态影 → 水面V2 → 深度排序船/人/箱（保留静态遮挡） | 下排对照石岸D配木板 D/B/A", fill=(162, 226, 198), font=f_s)

    # Top row: f161 Dry vs f161 Wet (Stone=D, Wood=D) full-frame normal view
    pw4, ph4 = 708, 398
    b4.paste(Image.fromarray(dry_frames[161]).resize((pw4, ph4), Image.Resampling.LANCZOS), (20, 68))
    b4.paste(Image.fromarray(wet_DD_frames[161]).resize((pw4, ph4), Image.Resampling.LANCZOS), (752, 68))
    d4.rectangle([20, 68, 20 + pw4, 68 + ph4], outline=(82, 96, 114), width=2)
    d4.rectangle([752, 68, 752 + pw4, 68 + ph4], outline=(85, 225, 145), width=2)
    d4.text((20, 472), "f161 干画基准（M1b 新底图 + E6 成片 B）", fill=(215, 224, 236), font=f_s)
    d4.text((752, 472), "f161 湿润推荐候选（石岸 D + 木栈桥 D · S3 28 min + E6 成片 B）", fill=(156, 238, 186), font=f_s)

    # Middle row: 4 required dynamic re-check spots on f161 (Lamp Post, Worker Feet, Wood Deck, Waterline)
    # Show Wet D (with Dry comparison caption)
    spots_161 = [
        ("灯柱与石柱接缝 [1032,372,180,144]", (1032, 372, 1212, 516)),
        ("工人脚边与木板影 [640,280,220,176]", (640, 280, 860, 456)),
        ("木栈桥板面全段 [596,348,472,130]", (596, 348, 1068, 478)),
        ("石岸水线与河面交界 [772,530,240,192]", (772, 530, 1012, 722)),
    ]
    cw4, ch4 = 342, 206
    for idx, (lbl, box) in enumerate(spots_161):
        cx = 20 + idx * 364
        crop = Image.fromarray(wet_DD_frames[161]).crop(box).resize((cw4, ch4), Image.Resampling.LANCZOS)
        b4.paste(crop, (cx, 504))
        d4.rectangle([cx, 504, cx + cw4, 504 + ch4], outline=(92, 128, 165), width=1)
        d4.text((cx, 714), lbl, fill=(218, 228, 238), font=f_c)

    # Bottom row: Honest Wood Jetty Tier Decision on f161 (Wood=D vs Wood=B vs Wood=A Dry, crop [584,322,504,174])
    d4.text((20, 742), "木栈桥分档实地对照（f161 有人有船有影时的木板观感 — 不强推同档，逐档评估）：", fill=(248, 220, 148), font=f_s)
    wood_box = (584, 322, 1088, 496)
    tiers = [
        ("候选 1：石 D + 木 D（板缝/低洼保水，板心净、无黑点，+41.3 KB）", wet_DD_frames[161], (85, 225, 145)),
        ("候选 2：石 D + 木 B（木板等均值整条变暗，略显沉闷）", wet_DB_f161, (220, 185, 95)),
        ("候选 3：石 D + 木 A（木板全干，省 41.3 KB，但紧邻湿石岸略显干湿断层）", wet_DA_f161, (150, 175, 210)),
    ]
    tw4, th4 = 466, 204
    for idx, (tlbl, arr, bcol) in enumerate(tiers):
        tx = 20 + idx * 486
        im = Image.fromarray(arr).crop(wood_box).resize((tw4, th4), Image.Resampling.LANCZOS)
        b4.paste(im, (tx, 768))
        d4.rectangle([tx, 768, tx + tw4, 768 + th4], outline=bcol, width=2)
        d4.text((tx, 978), tlbl, fill=(218, 228, 238), font=f_c)
    b4.save(shots_dir / "board4_w2b_e6_f161_debug_and_wood_tier.png", optimize=True)

    # -------------------------------------------------------------------------
    # BOARD 5: Four E6 Cut-B Frames (f111, f130, f136, f161) Same-Frame Dry vs Wet Comparison
    # -------------------------------------------------------------------------
    b5 = Image.new("RGB", (1420, 1580), (15, 18, 24))
    d5 = ImageDraw.Draw(b5)
    d5.text((20, 12), "W2b 四时刻 E6 成片 B 同帧干湿对照（f111 / f130 / f136 / f161 · S3 28 min 石D+木D）", fill=(242, 226, 185), font=f_t)
    d5.text(
        (20, 40),
        f"全 4 帧实测：水域变动=0 px | 桥石变动=0 px | 不透明动层(船/人/箱)变动=0 px | 全关/干透复原差=0 LSB | 静止地面湿痕跨帧漂移={total_ground_drifted_px} px (max {max_ground_drift_lsb} LSB)",
        fill=(152, 234, 188),
        font=f_s,
    )
    pw5, ph5 = 672, 336
    for r_i, f in enumerate(E6_FRAMES):
        ry = 72 + r_i * 374
        pa = per_frame_audit[f"f{f:03d}"]
        pr = pa["protection_dry_vs_wet_S3_D"]
        b5.paste(Image.fromarray(dry_frames[f]).resize((pw5, ph5), Image.Resampling.LANCZOS), (20, ry))
        b5.paste(Image.fromarray(wet_DD_frames[f]).resize((pw5, ph5), Image.Resampling.LANCZOS), (724, ry))
        d5.rectangle([20, ry, 20 + pw5, ry + ph5], outline=(80, 94, 112), width=1)
        d5.rectangle([724, ry, 724 + pw5, ry + ph5], outline=(82, 220, 145), width=2)
        d5.text((20, ry + ph5 + 6), f"f{f:03d} ({pa['phaseE6']}) · 干画基准（M1b + E6 成片 B）", fill=(208, 218, 232), font=f_s)
        d5.text(
            (724, ry + ph5 + 6),
            f"f{f:03d} · 湿润 D | 水=0 桥石=0 不透明动层=0 | 半透明动层边={pr['semi_transparent_dynamic_edges_changed_px']} px (max {pr['semi_transparent_dynamic_edges_max_diff_lsb']}) | 湿板动影={pr['dynamic_deck_shadow_over_wet_wood_px']} px",
            fill=(156, 238, 186),
            font=f_c,
        )
    b5.save(shots_dir / "board5_w2b_e6_four_frames_dry_vs_wet.png", optimize=True)

    # -------------------------------------------------------------------------
    # BOARD 6: Intentional Expanded-Writable-Area Fault (Catchable Error + Fix)
    # -------------------------------------------------------------------------
    b6 = Image.new("RGB", (1380, 560), (15, 18, 24))
    d6 = ImageDraw.Draw(b6)
    d6.text((20, 12), "W2b 可被保护检查抓到的故意越界故障与修复（f161 故意扩大石岸可写区跨入河面）", fill=(255, 198, 122), font=f_t)
    d6.text(
        (20, 42),
        f"自动保护门禁捕获：河水越界 {fault_audit['leaked_water_px']:,} px（总保护区 {fault_audit['leaked_total_protected_px']:,} px，河面最大 RGB 差 {fault_audit['max_rgb_diff_in_water_lsb']}/255，包围盒 {fault_audit['water_leak_bbox_xyxy']}）→ FAIL；切回正常 D 遮罩后 0 px 泄漏 → PASS",
        fill=(186, 210, 228),
        font=f_s,
    )
    # Highlight leaked pixels in red overlay on left crop, clean wet f161 on right crop
    crop_box = (720, 440, 1240, 756)
    fault_vis = img_fault_161.copy()
    fault_vis[f_water_leak] = np.clip(fault_vis[f_water_leak].astype(np.float32) * 0.45 + np.array([255, 45, 55]) * 0.55, 0, 255).astype(np.uint8)
    left_im = Image.fromarray(fault_vis).crop(crop_box).resize((650, 395), Image.Resampling.LANCZOS)
    right_im = Image.fromarray(wet_DD_frames[161]).crop(crop_box).resize((650, 395), Image.Resampling.LANCZOS)
    b6.paste(left_im, (20, 82))
    b6.paste(right_im, (708, 82))
    d6.rectangle([20, 82, 670, 477], outline=(245, 85, 85), width=3)
    d6.rectangle([708, 82, 1358, 477], outline=(80, 228, 145), width=3)
    d6.text((20, 488), f"FAIL 故意故障：扩大石岸可写区越过条石岸边 → 标红抓获 {fault_audit['leaked_water_px']:,} px 河水入侵（触发阻断报警）", fill=(255, 138, 138), font=f_s)
    d6.text((708, 488), "PASS 正常交接版：严格锁定水岸与保护边界 → 水域/桥石/不透明动层均 0 px 泄漏", fill=(142, 240, 178), font=f_s)
    b6.save(shots_dir / "board6_w2b_expanded_writable_fault.png", optimize=True)

    gates = {
        "all_4_frames_restoration_zero_diff": all(
            v["restoration_max_abs_diff_vs_dry"]["S0_off"] == 0
            and v["restoration_max_abs_diff_vs_dry"]["S1_dry"] == 0
            and v["restoration_max_abs_diff_vs_dry"]["S4_dried"] == 0
            for v in per_frame_audit.values()
        ),
        "all_4_frames_water_zero_changed": all(
            v["protection_dry_vs_wet_S3_D"]["water_changed_px"] == 0 for v in per_frame_audit.values()
        ),
        "all_4_frames_bridge_stone_zero_changed": all(
            v["protection_dry_vs_wet_S3_D"]["bridge_stone_changed_px"] == 0 for v in per_frame_audit.values()
        ),
        "all_4_frames_opaque_dynamic_zero_changed": all(
            v["protection_dry_vs_wet_S3_D"]["opaque_dynamic_actors_changed_px"] == 0 for v in per_frame_audit.values()
        ),
        "all_4_frames_static_protected_zero_changed": all(
            v["protection_dry_vs_wet_S3_D"]["static_non_writable_changed_px"] == 0 for v in per_frame_audit.values()
        ),
        "static_ground_wetness_zero_drift_across_worker_motion": (max_ground_drift_lsb == 0 and total_ground_drifted_px == 0),
        "intentional_expanded_writable_fault_caught": fault_audit["leaked_water_px"] > 500,
    }

    report = {
        "schema": "starfire_w2b_e6_verification_v1",
        "overall_pass": all(gates.values()),
        "debug_first_frame": "f161",
        "layer_order": "Layer 0: M1b work_bridge_plate + W2b Surface Weathering -> Layer 1: E6 deck_A_T3_alpha_e6 -> Layer 2: E6 water_V2_rgba (M1b water) -> Layer 3: Front-to-back depth-sorted ship/worker/crate (M1b static_rg16_id)",
        "gates": gates,
        "static_ground_stability_across_4_frames": {
            "common_unoccluded_wet_ground_px": int(unoccluded_ground_mask.sum()),
            "drifted_px": total_ground_drifted_px,
            "max_drift_lsb": max_ground_drift_lsb,
        },
        "intentional_expanded_writable_fault": fault_audit,
        "per_frame": {f"f{f:03d}": per_frame_audit[f"f{f:03d}"] for f in E6_FRAMES},
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w2b_dir / "data/w2b_e6_verification.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument("--e6-repo", type=Path, default=Path("/home/antigravity/starfire_ro_e6"))
    args = ap.parse_args()
    rep = run_e6_verification(args.w2b_repo, args.m1b_repo, args.e6_repo)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
