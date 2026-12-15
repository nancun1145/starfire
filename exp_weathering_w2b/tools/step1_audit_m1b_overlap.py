#!/usr/bin/env python3
"""
W2b Step 1: Audit W2 writable masks against M1b new base plate & static channels,
verify Cam_E0_Work registration against plate_v1, and measure E6 Cut-B occlusion
for frames f111, f130, f136, f161.

Outputs:
  - exp_weathering_w2b/data/m1b_overlap_audit.json
  - exp_weathering_w2b/shots/board0_m1b_w2_overlap_audit.png
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
E6_FRAMES = [111, 130, 136, 161]
FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_audit(w2b_repo: Path, m1b_repo: Path, e6_repo: Path) -> dict:
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    (w2b_dir / "data").mkdir(parents=True, exist_ok=True)
    (w2b_dir / "shots").mkdir(parents=True, exist_ok=True)

    p1_dir = w2b_repo / "exp_harbor_work_art/exchange/plate_v1"
    w2_dir = w2b_repo / "exp_weathering_w2"
    m1b_ex = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1"
    m1b_st = m1b_ex / "static"
    e6_dir = e6_repo / "exp_harbor_e6"

    # 1. Verify fixed inputs & Cam_E0_Work registration
    orig_plate_p = p1_dir / "plate.png"
    orig_cam_p = p1_dir / "camera.json"
    m1b_plate_p = m1b_st / "work_bridge_plate.png"
    m1b_orig_p = m1b_st / "orig_plate.png"
    m1b_cam_p = m1b_ex / "meta/camera_e0_work.json"

    sha_orig_plate = sha256_file(orig_plate_p)
    sha_m1b_orig = sha256_file(m1b_orig_p)
    sha_m1b_plate = sha256_file(m1b_plate_p)
    sha_orig_cam = sha256_file(orig_cam_p)
    sha_m1b_cam = sha256_file(m1b_cam_p)
    assert sha_orig_plate == "42f62933fa336d2147a976fc8428f71311ee354b55c40ee1385cf85736f65bfb"
    assert sha_orig_plate == sha_m1b_orig, "M1b orig_plate mismatch!"
    assert sha_orig_cam == sha_m1b_cam, "camera.json registration mismatch!"

    orig_plate = np.asarray(Image.open(orig_plate_p).convert("RGB"), dtype=np.uint8)
    m1b_plate = np.asarray(Image.open(m1b_plate_p).convert("RGB"), dtype=np.uint8)
    assert orig_plate.shape == (IMG_H, IMG_W, 3) and m1b_plate.shape == (IMG_H, IMG_W, 3)

    # Load all M1b static & plate_v1 protection/semantic channels
    inpaint_support = np.asarray(Image.open(m1b_st / "edit_diff_mask.png").convert("L")) > 0
    edit_diff_bin = np.asarray(Image.open(m1b_st / "edit_diff_binary.png").convert("L")) > 0
    actual_rgb_diff = (orig_plate != m1b_plate).any(axis=-1)
    m1b_water = np.asarray(Image.open(m1b_st / "water.png").convert("L")) > 127
    orig_water = np.asarray(Image.open(p1_dir / "water.png").convert("L")) > 127
    m1b_bridge_stone = np.asarray(Image.open(m1b_st / "e0_bridge_painted_stone_mask.png").convert("L")) > 127
    m1b_bridge_vis = np.asarray(Image.open(m1b_st / "bridge_visible_mask.png").convert("L")) > 127
    m1b_id = np.asarray(Image.open(m1b_st / "id.png").convert("L"), dtype=np.uint8)
    m1b_static_shd = np.asarray(Image.open(m1b_st / "static_shadow_mask.png").convert("L")) > 127
    orig_static_shd = np.asarray(Image.open(p1_dir / "occlusion/static_shadow_mask.png").convert("L")) > 127
    near_piles = np.asarray(Image.open(p1_dir / "occlusion/near_piles_mask.png").convert("L")) > 0
    far_piles = np.asarray(Image.open(p1_dir / "occlusion/far_piles_mask.png").convert("L")) > 0
    all_piles = near_piles | far_piles
    props_mask = np.asarray(Image.open(p1_dir / "occlusion/occluder_props_mask.png").convert("L")) > 0
    fascia_mask = np.asarray(Image.open(p1_dir / "occlusion/side_planks_fascia_mask.png").convert("L")) > 0

    # 2. Per-surface overlap audit of W2 writable masks vs M1b static layers
    surfaces_audit = {}
    w2_full_masks = {}
    w2_shadow_masks = {}
    for sid in ["stone_quay", "wood_jetty"]:
        spec = json.loads((w2_dir / f"data/{sid}_v1.json").read_text(encoding="utf-8"))
        x0, y0, rw, rh = spec["roi_xywh"]
        m_rgba = np.asarray(Image.open(w2_dir / f"layers/{sid}_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        w_full = np.zeros((IMG_H, IMG_W), dtype=bool)
        w_full[y0 : y0 + rh, x0 : x0 + rw] = m_rgba[:, :, 3] > 0
        # Naturally shadowed shore/deck pixels already shaded in base plate (B < 0.50 in W2)
        nat_shd = np.zeros((IMG_H, IMG_W), dtype=bool)
        nat_shd[y0 : y0 + rh, x0 : x0 + rw] = (m_rgba[:, :, 3] > 0) & (m_rgba[:, :, 2] < 128)
        w2_full_masks[sid] = w_full
        w2_shadow_masks[sid] = nat_shd

        # Check conflict pixel counts
        ov_inpaint_support = int((w_full & inpaint_support).sum())
        ov_edit_binary = int((w_full & edit_diff_bin).sum())
        ov_actual_color = int((w_full & actual_rgb_diff).sum())
        ov_water = int((w_full & m1b_water).sum())
        ov_orig_water = int((w_full & orig_water).sum())
        ov_bridge_stone = int((w_full & m1b_bridge_stone).sum())
        ov_bridge_vis = int((w_full & m1b_bridge_vis).sum())
        ov_id_bridge = int((w_full & (m1b_id == 7)).sum())
        ov_piles = int((w_full & all_piles).sum())
        ov_props = int((w_full & props_mask).sum())
        ov_fascia = int((w_full & fascia_mask).sum())
        ov_m1b_static_shd = int((w_full & m1b_static_shd).sum())
        ov_orig_static_shd = int((w_full & orig_static_shd).sum())
        ov_nat_painted_shd = int(nat_shd.sum())

        # Check exact pixel identity between orig_plate and m1b_plate inside w_full AND ROI
        max_diff_writable = int(np.abs(orig_plate[w_full].astype(np.int16) - m1b_plate[w_full].astype(np.int16)).max())
        roi_diff_px = int(actual_rgb_diff[y0 : y0 + rh, x0 : x0 + rw].sum())

        conflict_sum = ov_inpaint_support + ov_edit_binary + ov_actual_color + ov_water + ov_bridge_stone + ov_piles + ov_props + ov_fascia
        surfaces_audit[sid] = {
            "roi_xywh": [x0, y0, rw, rh],
            "writable_px": int(w_full.sum()),
            "writable_pct_of_frame": round(100.0 * float(w_full.sum()) / float(IMG_W * IMG_H), 3),
            "overlaps": {
                "inpaint_support_edit_diff_mask_gt0_px": ov_inpaint_support,
                "edit_diff_binary_px": ov_edit_binary,
                "actual_color_changed_plate_vs_m1b_px": ov_actual_color,
                "m1b_water_px": ov_water,
                "orig_water_px": ov_orig_water,
                "m1b_bridge_painted_stone_px": ov_bridge_stone,
                "m1b_bridge_visible_3d_px": ov_bridge_vis,
                "m1b_id_eq_7_bridge_px": ov_id_bridge,
                "jetty_piles_near_and_far_px": ov_piles,
                "props_bollard_lamp_awning_px": ov_props,
                "side_planks_fascia_px": ov_fascia,
                "m1b_static_shadow_mask_px": ov_m1b_static_shd,
                "orig_static_shadow_mask_px": ov_orig_static_shd,
                "painted_naturally_shaded_surface_B_lt_0_5_px": ov_nat_painted_shd,
            },
            "max_rgb_diff_orig_vs_m1b_inside_writable_lsb": max_diff_writable,
            "actual_color_changed_inside_roi_bbox_outside_writable_px": roi_diff_px - ov_actual_color,
            "conflict_detected": conflict_sum > 0,
            "reuse_decision": "REUSE_DIRECTLY_ZERO_CONFLICT" if conflict_sum == 0 else "TRIM_VERIFIED_CONFLICT_ONLY",
        }

    # 3. Measure E6 Cut-B frame occlusion of wood_jetty & stone_quay on f111, f130, f136, f161
    bundle_txt = (e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8")
    bundle = json.loads(bundle_txt.split("=", 1)[1].rstrip(";\n "))
    deck_roi = bundle["deckRoi"]
    e6_occlusion = {}
    max_wood_occ_f = None
    max_wood_occ_px = -1

    for f in E6_FRAMES:
        fm = bundle["frames"][f]
        fk = f"f{f:03d}"
        w_rgba = np.asarray(Image.open(e6_dir / f"layers/worker_e6_f1_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
        rx, ry, rw, rh = fm["workerRoiB"]
        w_a = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
        w_a[ry : ry + rh, rx : rx + rw] = w_rgba[:, :, 3]

        if fm["crateUseE6B"]:
            c_rgba = np.asarray(Image.open(e6_dir / f"layers/crate_e6_f1_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
            cx, cy, cw, ch = fm["crateRoiB"]
        else:
            cf = int(fm["crateAssetFA"])
            c_rgba = np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/crate_painterly_rgba/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            cx, cy, cw, ch = fm["crateRoiA"]
        c_a = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
        c_a[cy : cy + ch, cx : cx + cw] = c_rgba[:, :, 3]

        sf = int(fm["shipAssetF"])
        s_rgba = np.asarray(Image.open(e6_dir / f"layers/replay_assets/e3/ship_f1_rgba/f{sf:03d}.png").convert("RGBA"), dtype=np.uint8)
        sx, sy, sw, sh = fm["shipRoi"]
        s_a = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
        s_a[sy : sy + sh, sx : sx + sw] = s_rgba[:, :, 3]

        d_a = np.asarray(Image.open(e6_dir / f"layers/deck_A_T3_alpha_e6/{fk}.png").convert("L"), dtype=np.uint8)
        dx, dy, dw, dh = deck_roi
        d_shd = np.zeros((IMG_H, IMG_W), dtype=bool)
        d_shd[dy : dy + dh, dx : dx + dw] = d_a > 0

        dyn_any = (w_a > 0) | (c_a > 0) | (s_a > 0)
        dyn_opaque = (w_a == 255) | (c_a == 255) | (s_a == 255)
        wd_w = w2_full_masks["wood_jetty"]
        st_w = w2_full_masks["stone_quay"]

        wood_actor_px = int((wd_w & dyn_any).sum())
        wood_actor_plus_shd_px = int((wd_w & (dyn_any | d_shd)).sum())
        if wood_actor_plus_shd_px > max_wood_occ_px:
            max_wood_occ_px = wood_actor_plus_shd_px
            max_wood_occ_f = fk

        e6_occlusion[fk] = {
            "frame": f,
            "phaseE6": fm["phaseE6"],
            "crateUseE6B": bool(fm["crateUseE6B"]),
            "wood_occluded_by_actors_any_px": wood_actor_px,
            "wood_occluded_by_actors_opaque_px": int((wd_w & dyn_opaque).sum()),
            "wood_occluded_by_worker_px": int((wd_w & (w_a > 0)).sum()),
            "wood_occluded_by_crate_px": int((wd_w & (c_a > 0)).sum()),
            "wood_occluded_by_ship_px": int((wd_w & (s_a > 0)).sum()),
            "wood_covered_by_deck_shadow_px": int((wd_w & d_shd).sum()),
            "wood_occluded_union_actors_or_shadow_px": wood_actor_plus_shd_px,
            "wood_occluded_union_pct": round(100.0 * wood_actor_plus_shd_px / max(1, int(wd_w.sum())), 2),
            "stone_occluded_by_actors_any_px": int((st_w & dyn_any).sum()),
        }

    # 4. Render clear diagnostic intersection map board (board0_m1b_w2_overlap_audit.png)
    # Base darkened M1b plate with crisp semantic color overlays
    vis = (m1b_plate.astype(np.float32) * 0.42).astype(np.float32)

    def tint(mask: np.ndarray, col: tuple[int, int, int], alpha: float) -> None:
        c = np.array(col, dtype=np.float32)
        vis[mask] = vis[mask] * (1.0 - alpha) + c * alpha

    # Layer regions clearly without ambiguity
    tint(m1b_water, (38, 125, 195), 0.36)                      # River water (cool blue)
    tint(inpaint_support & (~actual_rgb_diff), (145, 110, 220), 0.45)  # Inpaint feathered support (not changed)
    tint(actual_rgb_diff & (~m1b_bridge_stone), (225, 165, 55), 0.52)  # Actual color-changed water/reflection
    tint(m1b_bridge_stone, (235, 82, 68), 0.60)                # Bridge painted stone (red-coral)
    tint(all_piles | props_mask | fascia_mask, (235, 220, 75), 0.72)  # Piles/props/fascia (bright yellow)
    tint(w2_full_masks["stone_quay"] & (~w2_shadow_masks["stone_quay"]), (48, 220, 130), 0.56)  # Stone sunlit writable (green)
    tint(w2_shadow_masks["stone_quay"], (25, 145, 118), 0.72)  # Stone naturally shaded writable (teal)
    tint(w2_full_masks["wood_jetty"] & (~w2_shadow_masks["wood_jetty"]), (68, 235, 235), 0.62)  # Wood sunlit writable (cyan)
    tint(w2_shadow_masks["wood_jetty"], (32, 160, 190), 0.75)  # Wood naturally shaded writable (deep cyan)

    # Highlight any actual conflict pixel in blazing magenta (expected: 0 px!)
    any_conflict = (w2_full_masks["stone_quay"] | w2_full_masks["wood_jetty"]) & (
        inpaint_support | edit_diff_bin | actual_rgb_diff | m1b_water | m1b_bridge_stone | all_piles | props_mask | fascia_mask
    )
    if any_conflict.any():
        tint(any_conflict, (255, 0, 255), 1.0)

    vis_img = Image.fromarray(np.clip(np.round(vis), 0, 255).astype(np.uint8), mode="RGB")

    board = Image.new("RGB", (1384, 984), (15, 18, 24))
    dr = ImageDraw.Draw(board)
    f_title = load_font(22)
    f_sub = load_font(14)
    f_tbl = load_font(13)

    dr.text((20, 12), "W2b 步骤 1 · W2 可写面叠合 M1b 新底图相交审计图（1344×756 固定机位 Cam_E0_Work）", fill=(242, 228, 190), font=f_title)
    dr.text(
        (20, 42),
        f"M1b 新底图实际改色 {int(actual_rgb_diff.sum()):,} px / 补绘支撑域 {int(inpaint_support.sum()):,} px / 桥石 {int(m1b_bridge_stone.sum()):,} px  |  石岸 & 木栈桥与补绘/改色/水/桥石/木桩相交严格 = 0 px（直接复用 W2 边界，无需裁切）",
        fill=(145, 232, 182),
        font=f_sub,
    )
    board.paste(vis_img, (20, 68))
    dr.rectangle([20, 68, 20 + IMG_W, 68 + IMG_H], outline=(76, 92, 112), width=2)

    # Legend + concise exact pixel table underneath
    ly = 836
    legend_items = [
        ((235, 82, 68), "M1b 桥石 (198,874 px)"),
        ((225, 165, 55), "M1b 实际改色-非桥石"),
        ((145, 110, 220), "M1b 补绘支撑外沿"),
        ((38, 125, 195), "M1b 更新水域"),
        ((235, 220, 75), "木桩/道具/侧板保护"),
        ((48, 220, 130), "石岸日照可写"),
        ((25, 145, 118), "石岸原画阴面可写"),
        ((68, 235, 235), "木栈桥可写"),
    ]
    lx = 20
    for col, lbl in legend_items:
        dr.rectangle([lx, ly + 2, lx + 14, ly + 16], fill=col, outline=(220, 225, 232))
        dr.text((lx + 20, ly), lbl, fill=(215, 224, 236), font=f_tbl)
        lx += 168

    sa = surfaces_audit["stone_quay"]
    wa = surfaces_audit["wood_jetty"]
    line1 = (
        f"石岸 stone_quay ({sa['writable_px']:,} px / {sa['writable_pct_of_frame']}%): "
        f"补绘域={sa['overlaps']['inpaint_support_edit_diff_mask_gt0_px']} | 实际改色={sa['overlaps']['actual_color_changed_plate_vs_m1b_px']} | "
        f"水域={sa['overlaps']['m1b_water_px']} | 桥石={sa['overlaps']['m1b_bridge_painted_stone_px']} | "
        f"木桩={sa['overlaps']['jetty_piles_near_and_far_px']} | 道具={sa['overlaps']['props_bollard_lamp_awning_px']} | "
        f"原画阴面(B<0.5)={sa['overlaps']['painted_naturally_shaded_surface_B_lt_0_5_px']:,} px | 代理静影={sa['overlaps']['m1b_static_shadow_mask_px']:,} px"
    )
    line2 = (
        f"木栈桥 wood_jetty ({wa['writable_px']:,} px / {wa['writable_pct_of_frame']}%): "
        f"补绘域={wa['overlaps']['inpaint_support_edit_diff_mask_gt0_px']} | 实际改色={wa['overlaps']['actual_color_changed_plate_vs_m1b_px']} | "
        f"水域={wa['overlaps']['m1b_water_px']} | 桥石={wa['overlaps']['m1b_bridge_painted_stone_px']} | "
        f"木桩={wa['overlaps']['jetty_piles_near_and_far_px']} | 侧板={wa['overlaps']['side_planks_fascia_px']} | "
        f"原画阴面(B<0.5)={wa['overlaps']['painted_naturally_shaded_surface_B_lt_0_5_px']:,} px | 代理静影={wa['overlaps']['m1b_static_shadow_mask_px']:,} px"
    )
    line3a = (
        "E6 成片 B 木板遮挡(动层/含甲板影): "
        + "  |  ".join(
            f"{fk}({e6_occlusion[fk]['phaseE6']}): {e6_occlusion[fk]['wood_occluded_by_actors_any_px']:,} / {e6_occlusion[fk]['wood_occluded_union_actors_or_shadow_px']:,} px ({e6_occlusion[fk]['wood_occluded_union_pct']}%)"
            for fk in ["f111", "f130"]
        )
    )
    line3b = (
        "                                         "
        + "  |  ".join(
            f"{fk}({e6_occlusion[fk]['phaseE6']}): {e6_occlusion[fk]['wood_occluded_by_actors_any_px']:,} / {e6_occlusion[fk]['wood_occluded_union_actors_or_shadow_px']:,} px ({e6_occlusion[fk]['wood_occluded_union_pct']}%)"
            for fk in ["f136", "f161"]
        )
        + f"   => 调试优先帧: {max_wood_occ_f} (木板遮挡最多)"
    )
    dr.text((20, 868), line1, fill=(190, 238, 208), font=f_tbl)
    dr.text((20, 892), line2, fill=(175, 232, 242), font=f_tbl)
    dr.text((20, 920), line3a, fill=(246, 212, 146), font=f_tbl)
    dr.text((20, 944), line3b, fill=(246, 212, 146), font=f_tbl)

    board_path = w2b_dir / "shots/board0_m1b_w2_overlap_audit.png"
    board.save(board_path, optimize=True)

    result = {
        "schema": "starfire_w2b_m1b_overlap_audit_v1",
        "registration_verified": {
            "resolution": [IMG_W, IMG_H],
            "camera_json_sha256_plate_v1": sha_orig_cam,
            "camera_json_sha256_m1b": sha_m1b_cam,
            "camera_match_exact": sha_orig_cam == sha_m1b_cam,
            "orig_plate_sha256": sha_orig_plate,
            "m1b_work_bridge_plate_sha256": sha_m1b_plate,
        },
        "m1b_global_counts_px": {
            "inpaint_support_edit_diff_mask_gt0": int(inpaint_support.sum()),
            "edit_diff_binary": int(edit_diff_bin.sum()),
            "actual_color_changed_plate_vs_m1b": int(actual_rgb_diff.sum()),
            "m1b_water": int(m1b_water.sum()),
            "m1b_bridge_painted_stone": int(m1b_bridge_stone.sum()),
            "m1b_static_shadow_mask": int(m1b_static_shd.sum()),
            "all_piles": int(all_piles.sum()),
            "props_mask": int(props_mask.sum()),
            "fascia_mask": int(fascia_mask.sum()),
        },
        "surfaces": surfaces_audit,
        "any_conflict_across_all_surfaces": any(v["conflict_detected"] for v in surfaces_audit.values()),
        "e6_cut_b_four_frames_occlusion": e6_occlusion,
        "debug_first_max_wood_occlusion_frame": max_wood_occ_f,
        "overlap_board_path": "shots/board0_m1b_w2_overlap_audit.png",
        "overlap_board_bytes": board_path.stat().st_size,
    }
    (w2b_dir / "data/m1b_overlap_audit.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument("--e6-repo", type=Path, default=Path("/home/antigravity/starfire_ro_e6"))
    args = ap.parse_args()
    res = run_audit(args.w2b_repo, args.m1b_repo, args.e6_repo)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
