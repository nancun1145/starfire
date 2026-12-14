#!/usr/bin/env python3
"""
exp_harbor_m1b / scripts / step3_prepare_bridge_inpaint_pack.py
Runs under /usr/bin/python3 (numpy + PIL):
  /usr/bin/python3 exp_harbor_m1b/scripts/step3_prepare_bridge_inpaint_pack.py \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --e4-dir /home/antigravity/starfire_ref_e4/exp_harbor_e4 \
    --out-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b

Builds the strictly bounded Part 3 localized edit mask & visual guide for Cam_E0_Work:
  - Covers ONLY: visible 3-arch bridge piers/haunches (ID=7), visible inner harbor behind Arch 2 (ID=11)
    & far bank (ID=1), bridge cast shadow on upper river water, and localized contact waterline/reflections
    immediately below Pier 1 (y<=318) and Pier 2 (x>=760, y<=362).
  - STRICTLY PROTECTS (hard mask=0 -> bit-exact 0 LSB original plate.png outside mask!):
      * 100% of E0_Jetty_Deck/Fascia/Piles/Props & M1_Shore_Quay (right cobble shore & awning!)
      * 100% of E4/E6 waterRoi [210, 320, 520, 420] (ZERO E4 water_V2 rebake needed!)
      * 100% of E6 deckRoi [595, 347, 477, 133] (ZERO E6 deck_A_T3 rebake needed!)
      * 100% of foreground river water below y=365 (and below y=319 on x<750)
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

IMG_W, IMG_H = 1344, 756


def pure_dilate(mask: np.ndarray, r: int) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    for _ in range(r):
        im = im.filter(ImageFilter.MaxFilter(3))
    return np.asarray(im) > 127


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    work_art = args.work_art_dir.resolve()
    out_dir = args.out_dir.resolve()
    e0_ch = out_dir / "layers/e0_unified_static"
    pack_dir = out_dir / "layers/e0_inpaint_pack"
    pack_dir.mkdir(parents=True, exist_ok=True)

    plate_u8 = np.asarray(Image.open(work_art / "exchange/plate_v1/plate.png").convert("RGB"), dtype=np.uint8)
    white_u8 = np.asarray(Image.open(e0_ch / "e0_unified_white_model.png").convert("RGB"), dtype=np.uint8)
    id_e0 = np.asarray(Image.open(e0_ch / "id.png").convert("L"), dtype=np.uint8)
    miss_m = np.asarray(Image.open(e0_ch / "missing_from_plate_mask.png").convert("L"), dtype=np.uint8) > 127
    sh_wat = np.asarray(Image.open(e0_ch / "bridge_shadow_on_water_mask.png").convert("L"), dtype=np.uint8) > 127

    # Also load original plate_v1 masks so protection matches original E0 fg_occluders/deck/quay 100%!
    orig_deck = np.asarray(Image.open(work_art / "exchange/plate_v1/receiver_deck.png").convert("L")) > 127
    orig_water = np.asarray(Image.open(work_art / "exchange/plate_v1/water.png").convert("L")) > 127

    # HARD PROTECTION ZONE (MUST STAY 100% BIT-EXACT ORIGINAL plate.png!):
    # 1. All foreground harbor solid structures (stone quay=21, jetty deck=23, fascia=24, piles=25/26, lamp/awning/bollard=27)
    #    PLUS anything non-water in original plate_v1 (protects awning/quay/jetty/piles with exact silhouette!)
    fg_solid = np.isin(id_e0, [21, 23, 24, 25, 26, 27]) | orig_deck | (~orig_water)
    # 2. Exact E4/E6 waterRoi [210, 320, 520, 420] -> x in [210..730), y in [320..740)
    water_roi_protect = np.zeros((IMG_H, IMG_W), dtype=bool)
    water_roi_protect[320:740, 210:730] = True
    # 3. Exact E6 deckRoi [595, 347, 477, 133] -> x in [595..1072), y in [347..480)
    deck_roi_protect = np.zeros((IMG_H, IMG_W), dtype=bool)
    deck_roi_protect[347:480, 595:1072] = True
    # 4. Lower foreground river water safety zone (strictly below y=365 everywhere, and below y=320 for x<740)
    lower_protect = np.zeros((IMG_H, IMG_W), dtype=bool)
    lower_protect[365:, :] = True
    lower_protect[320:, :740] = True

    hard_protect = fg_solid | water_roi_protect | deck_roi_protect | lower_protect

    # EDITABLE CORE (inset from water protection boundaries so Gaussian feather decays naturally to 0 with NO horizontal seam!):
    # 1. All missing structures (bridge piers/arches ID=7, inner harbor ID=11, far bank ID=1) dilated 3px for AA seam
    core_struct = pure_dilate(miss_m, 3)
    # 2. Bridge cast shadow on upper river water (trimmed smoothly above y=296 on left/center and y=332 on right)
    sh_trim = sh_wat.copy()
    sh_trim[296:, :760] = False
    sh_trim[332:, 760:] = False
    core_shadow = pure_dilate(sh_trim, 3)
    # 3. Organic tapered contact waterline + downward stone reflections directly below each pier/abutment!
    yy, xx = np.mgrid[0:IMG_H, 0:IMG_W]
    refl_left = (((xx - 35.0) / 72.0) ** 2 + ((yy - 252.0) / 36.0) ** 2) <= 1.0
    refl_p1 = (((xx - 295.0) / 142.0) ** 2 + ((yy - 274.0) / 34.0) ** 2) <= 1.0
    refl_p2 = (((xx - 980.0) / 176.0) ** 2 + ((yy - 304.0) / 36.0) ** 2) <= 1.0
    refl_arch3 = (xx >= 1120) & (yy >= 165) & (yy <= 295)
    refl_zone = refl_left | refl_p1 | refl_p2 | refl_arch3

    # Pointed cutwater base tips (artist matches M1's chamfered stone cutwaters ~16-18 px below flat proxy bottom,
    # still strictly 28 px above waterRoi y=320 on Pier 1 and 20 px above deckRoi y=347 on Pier 2!):
    cutwater_p1 = (xx >= 210) & (xx <= 370) & (yy >= 265) & (yy <= 292)
    cutwater_p2 = (xx >= 925) & (xx <= 1095) & (yy >= 295) & (yy <= 327)
    cutwater_ext = (cutwater_p1 | cutwater_p2) & (~miss_m) & (~hard_protect)
    # Keep only cutwater tip pixels directly under Pier 1 / Pier 2 silhouettes (tapered V-wedge matching chamfer)
    # Simple convex hull under Pier 1 [210..370] and Pier 2 [925..1095]:
    cutwater_p1_v = cutwater_p1 & (yy <= 292 - 0.18 * np.abs(xx - 275))
    cutwater_p2_v = cutwater_p2 & (yy <= 327 - 0.16 * np.abs(xx - 1020))
    cutwater_ext = (cutwater_p1_v | cutwater_p2_v) & (~miss_m) & (~hard_protect)

    edit_hard = (core_struct | cutwater_ext | core_shadow | refl_zone) & (~hard_protect)

    # Create butter-smooth feathered alpha mask across water (radius=9px naturally reaches ~0 before y=320 & y=347),
    # then multiply by a smooth cosine ramp over the 12px buffer before waterRoi/deckRoi so there is NEVER a hard step!
    soft_im = Image.fromarray((edit_hard.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(radius=9.0))
    soft_f = np.asarray(soft_im, dtype=np.float32) / 255.0

    # Smooth water boundary ramp (no sudden jump at y=320 or y=347!)
    ramp_left = np.clip((319.0 - yy) / 14.0, 0.0, 1.0)
    ramp_right = np.clip((346.0 - yy) / 14.0, 0.0, 1.0)
    ramp_x = np.clip((xx - 731.0) / 20.0, 0.0, 1.0)
    water_ramp = ramp_left * (1.0 - ramp_x) + ramp_right * ramp_x
    soft_f *= water_ramp

    # Guarantee crisp 1.0 on all actual missing structure pixels + painted cutwater stone bases (zero translucent stone!)
    # and clean occlusion silhouette (hard 0.0 on fg_solid stone quay/awning/jetty!)
    solid_stone = (pure_dilate(miss_m, 2) | cutwater_ext) & (~fg_solid)
    soft_f = np.where(solid_stone, 1.0, soft_f)
    soft_f[hard_protect] = 0.0
    soft_u8 = np.clip(np.rint(soft_f * 255.0), 0, 255).astype(np.uint8)
    edit_support = soft_u8 > 0

    Image.fromarray((edit_support.astype(np.uint8) * 255), mode="L").save(pack_dir / "e0_bridge_edit_mask_binary.png", optimize=True)
    Image.fromarray(soft_u8, mode="L").save(pack_dir / "e0_bridge_edit_mask_feathered.png", optimize=True)
    Image.fromarray(((miss_m | cutwater_ext) & (~fg_solid)).astype(np.uint8) * 255, mode="L").save(
        pack_dir / "e0_bridge_painted_stone_mask.png", optimize=True
    )

    # Build Input #2 Guide for generate_image: original plate.png outside edit region + white-model bridge geometry
    # cleanly composited inside the edit region so the generator sees the EXACT 3D stone pier geometry & water shadows
    # embedded directly in Cam_E0_Work's plate.png!
    guide = plate_u8.copy()
    sh_only = edit_support & (~miss_m)
    alpha_sh = (soft_f[sh_only, None] * 0.28)
    guide[sh_only] = np.clip(
        plate_u8[sh_only].astype(np.float32) * (1.0 - alpha_sh) + white_u8[sh_only].astype(np.float32) * alpha_sh,
        0, 255
    ).astype(np.uint8)
    guide[miss_m & (~fg_solid)] = white_u8[miss_m & (~fg_solid)]
    Image.fromarray(guide, mode="RGB").save(pack_dir / "e0_bridge_inpaint_guide.png", optimize=True)

    # Verify ZERO overlap between edit_support and protected zones!
    ov_water_roi = int(edit_support[320:740, 210:730].sum())
    ov_deck_roi = int(edit_support[347:480, 595:1072].sum())
    ov_fg = int((edit_support & fg_solid).sum())
    assert ov_water_roi == 0 and ov_deck_roi == 0 and ov_fg == 0

    meta = {
        "schema": "starfire_m1b_inpaint_pack_v1",
        "edit_support_px": int(edit_support.sum()),
        "edit_support_pct": round(float(edit_support.sum() / (IMG_W * IMG_H) * 100.0), 2),
        "missing_structure_core_px": int((miss_m & (~fg_solid)).sum()),
        "missing_structure_core_pct": round(float((miss_m & (~fg_solid)).sum() / (IMG_W * IMG_H) * 100.0), 2),
        "overlap_with_e4_water_roi_px": ov_water_roi,
        "overlap_with_e6_deck_roi_px": ov_deck_roi,
        "overlap_with_fg_quay_jetty_awning_px": ov_fg,
        "files": {
            "input1_original_plate": str(work_art / "exchange/plate_v1/plate.png"),
            "input2_same_cam_white_model_embedded_guide": str(pack_dir / "e0_bridge_inpaint_guide.png"),
            "edit_mask_feathered": str(pack_dir / "e0_bridge_edit_mask_feathered.png"),
            "edit_mask_binary": str(pack_dir / "e0_bridge_edit_mask_binary.png"),
        },
    }
    (out_dir / "data/m1b_inpaint_pack_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
