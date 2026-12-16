#!/usr/bin/env python3
"""
Starfire Experiment G2 — Step 1 Post-Process:
Converts full 1344x756 Blender Step 1 raw outputs into:
  - layers/g2_static_raw/g2_l2_lit_color_guide.png   (with exact L2 exponential underwater depth fog)
  - layers/g2_static_raw/g2_l2_depth_fog_guide.png
  - layers/g2_static_raw/g2_l2_id_vis.png
  - static/g2_l2_static_rg16_id.png                  (0-AA 16-bit depth + semantic ID)
  - static/g2_l2_seabed_receiver_mask.png            (ID 51 | 53 | 58 seabed/platform shadow receiver)
  - static/g2_l2_u1_rg16_id.png                      (0-AA depth+ID for U1_CurrentRingBeacon in L2)
  - static/g2_l3_u1_rg16_id.png                      (0-AA depth+ID for U1_CurrentRingBeacon in L3)
"""
from pathlib import Path
import numpy as np
from PIL import Image

BASE_DIR = Path("/home/antigravity/starfire_ocean_g2/exp_ocean_g2")
RAW_DIR = BASE_DIR / "layers/g2_static_raw"
STATIC_DIR = BASE_DIR / "static"

DEPTH_STEP_M = 0.003
L2_FOG_START_M = 14.0
L2_FOG_BETA = 0.024
FOG_COLOR_LIN = np.array([0.045, 0.165, 0.245], dtype=np.float32)


def srgb_to_lin(u8):
    x = np.clip(u8.astype(np.float32) / 255.0, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin_to_srgb_u8(lin):
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1.0 / 2.4)) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def encode_rg16_id(z_arr: np.ndarray, id_arr: np.ndarray) -> np.ndarray:
    valid = np.isfinite(z_arr) & (z_arr > 0.0) & (z_arr < 1e6) & (id_arr > 0)
    q = np.where(valid, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65534), 65535).astype(np.uint16)
    out = np.zeros((z_arr.shape[0], z_arr.shape[1], 3), dtype=np.uint8)
    out[:, :, 0] = (q >> 8).astype(np.uint8)
    out[:, :, 1] = (q & 0xFF).astype(np.uint8)
    out[:, :, 2] = np.where(valid, np.clip(id_arr, 0, 255), 0).astype(np.uint8)
    return out


def main():
    z_l2 = np.load(RAW_DIR / "g2_l2_z.npy")
    id_l2 = np.load(RAW_DIR / "g2_l2_id.npy")

    # 1. Static L2 RG16+ID & seabed shadow receiver mask
    rg16_l2 = encode_rg16_id(z_l2, id_l2)
    Image.fromarray(rg16_l2, mode="RGB").save(STATIC_DIR / "g2_l2_static_rg16_id.png", compress_level=6)
    seabed_m = np.where((id_l2 == 51) | (id_l2 == 53) | (id_l2 == 58), 255, 0).astype(np.uint8)
    Image.fromarray(seabed_m, mode="L").save(STATIC_DIR / "g2_l2_seabed_receiver_mask.png", compress_level=6)

    # 2. U1_CurrentRingBeacon RG16+ID in BOTH L2 & L3
    for tag in ("l2", "l3"):
        zu = np.load(RAW_DIR / f"g2_{tag}_u1_z.npy")
        idu = np.load(RAW_DIR / f"g2_{tag}_u1_id.npy")
        rg16_u = encode_rg16_id(zu, idu)
        Image.fromarray(rg16_u, mode="RGB").save(STATIC_DIR / f"g2_{tag}_u1_rg16_id.png", compress_level=6)

    # 3. Apply exact L2 exponential underwater depth fog onto g2_l2_lit_nofog.png
    lit_u8 = np.asarray(Image.open(RAW_DIR / "g2_l2_lit_nofog.png").convert("RGB"), dtype=np.uint8)
    lit_lin = srgb_to_lin(lit_u8)
    valid = np.isfinite(z_l2) & (z_l2 > 0.0) & (z_l2 < 1e5)
    d_eff = np.where(valid, np.maximum(0.0, z_l2 - L2_FOG_START_M), 55.0)
    fog_t = (1.0 - np.exp(-L2_FOG_BETA * d_eff)) * 0.72
    fog_t = np.where(valid, fog_t, 0.72).astype(np.float32)
    fogged_lin = lit_lin * (1.0 - fog_t[:, :, None]) + FOG_COLOR_LIN[None, None, :] * fog_t[:, :, None]
    Image.fromarray(lin_to_srgb_u8(fogged_lin), mode="RGB").save(RAW_DIR / "g2_l2_lit_color_guide.png", compress_level=6)

    # Depth fog weight visualization
    fog_vis = np.clip(np.rint((fog_t / 0.72) * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(fog_vis, mode="L").save(RAW_DIR / "g2_l2_depth_fog_guide.png", compress_level=6)

    # Semantic ID visualization (pure aquatic palette!)
    palette = {
        0: (14, 58, 78),
        51: (22, 72, 92),
        52: (68, 178, 196),
        53: (42, 134, 168),
        54: (92, 224, 240),
        55: (36, 168, 148),
        56: (18, 48, 74),
        57: (130, 248, 250),
        58: (14, 42, 62),
    }
    id_vis = np.zeros((id_l2.shape[0], id_l2.shape[1], 3), dtype=np.uint8)
    for k, col in palette.items():
        id_vis[id_l2 == k] = col
    Image.fromarray(id_vis, mode="RGB").save(RAW_DIR / "g2_l2_id_vis.png", compress_level=6)

    print(
        f"[STEP 1 POST] L2 Arch(52)={int((id_l2==52).sum())}px, Plat(53)={int((id_l2==53).sum())}px, "
        f"OuterRim(58)={int((id_l2==58).sum())}px, L2_U1={int((np.load(RAW_DIR/'g2_l2_u1_id.npy')==57).sum())}px, "
        f"L3_U1={int((np.load(RAW_DIR/'g2_l3_u1_id.npy')==57).sum())}px"
    )


if __name__ == "__main__":
    main()
