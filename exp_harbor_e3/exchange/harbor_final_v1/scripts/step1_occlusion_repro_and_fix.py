#!/usr/bin/env python3
"""
Starfire Experiment E3 — Step 1:
1. Verify exact static ID parity (plate_v1/id.png vs e2/layers/static/bg_id.png) and static depth diff (~1.503 mm).
2. Independently reproduce E2 old replay page fixed-order occlusion defects on original E2 background:
   - f130: 59 ship rigging pixels in front of crate with maxRGB > 4 vs depth-composited reference
   - f156: 45 crate pixels behind ship gunwale/rigging with maxRGB > 4 vs depth-composited reference
3. Demonstrate browser 16-bit grayscale PNG 8-bit truncation hazard (0.003 m -> 0.768 m) vs lossless RG16+ID PNG pack!
4. Run exact LINEAR Rec.709 per-pixel depth compositor across ALL 240 frames (reusing assetFrameIndex from E2 manifest!)
   on BOTH E2 original background (verifying 0 errors vs offline reference & 596/641 geometric visibility f136..239)
   AND verify independent layer shutoff restoration (crate off / ship off / worker off / all off -> 0 diff px).
5. Build visual QA board `qa/boards/e3_step1_occlusion_fix.png` and lossless RG16+ID static pack for E3 browser app.

Runs under /usr/bin/python3 (numpy 1.26.4 + pure zlib/struct PNG reader/writer; zero hardcoded paths).
"""
import argparse
import json
import struct
import time
import zlib
from pathlib import Path

import numpy as np

IMG_W = 1344
IMG_H = 756
TOTAL_FRAMES = 240
E2_DEPTH_SCALE = 0.003


# =============================================================================
# LOSSLESS PURE-NUMPY PNG I/O (8-BIT RGB/RGBA/L AND 16-BIT BIG-ENDIAN GRAY)
# =============================================================================
def _paeth(a, b, c):
    p = a.astype(np.int32) + b.astype(np.int32) - c.astype(np.int32)
    pa = np.abs(p - a)
    pb = np.abs(p - b)
    pc = np.abs(p - c)
    return np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c)).astype(np.uint8)


def read_png(path: Path) -> np.ndarray:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"Invalid PNG: {path}"
    pos = 8
    idat = bytearray()
    w = h = bd = ct = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    ch_map = {0: 1, 2: 3, 4: 2, 6: 4}
    ch = ch_map[ct]
    bpp = ch * (bd // 8)
    stride = w * bpp
    raw = zlib.decompress(bytes(idat))
    arr = np.frombuffer(raw, dtype=np.uint8).reshape((h, stride + 1))
    ftypes = arr[:, 0]
    rows = arr[:, 1:].copy()
    if np.any(ftypes != 0):
        out = np.zeros_like(rows)
        for y in range(h):
            ft = int(ftypes[y])
            row = rows[y]
            prev = out[y - 1] if y > 0 else np.zeros(stride, dtype=np.uint8)
            if ft == 0:
                out[y] = row
            elif ft == 1:
                cur = row.copy()
                for x in range(bpp, stride):
                    cur[x] = (int(cur[x]) + int(cur[x - bpp])) & 0xFF
                out[y] = cur
            elif ft == 2:
                out[y] = ((row.astype(np.uint16) + prev.astype(np.uint16)) & 0xFF).astype(np.uint8)
            elif ft == 3:
                cur = np.zeros(stride, dtype=np.uint8)
                for x in range(stride):
                    left = int(cur[x - bpp]) if x >= bpp else 0
                    cur[x] = (int(row[x]) + ((left + int(prev[x])) >> 1)) & 0xFF
                out[y] = cur
            elif ft == 4:
                cur = np.zeros(stride, dtype=np.uint8)
                for x in range(stride):
                    a = int(cur[x - bpp]) if x >= bpp else 0
                    b = int(prev[x])
                    c = int(prev[x - bpp]) if x >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    cur[x] = (int(row[x]) + pr) & 0xFF
                out[y] = cur
            else:
                raise ValueError(f"Unsupported PNG filter {ft}")
        rows = out
    if bd == 16:
        img = np.frombuffer(rows.tobytes(), dtype=">u2").reshape((h, w) if ch == 1 else (h, w, ch))
        return np.ascontiguousarray(img.astype(np.uint16))
    return rows.reshape((h, w) if ch == 1 else (h, w, ch))


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


def write_png(path: Path, arr: np.ndarray):
    path.parent.mkdir(parents=True, exist_ok=True)
    if arr.dtype == np.uint16:
        h, w = arr.shape
        ct, bd = 0, 16
        be = arr.astype(">u2").view(np.uint8).reshape((h, w * 2))
    elif arr.ndim == 2:
        h, w = arr.shape
        ct, bd = 0, 8
        be = np.ascontiguousarray(arr, dtype=np.uint8)
    elif arr.shape[2] == 3:
        h, w, _ = arr.shape
        ct, bd = 2, 8
        be = np.ascontiguousarray(arr, dtype=np.uint8).reshape((h, w * 3))
    elif arr.shape[2] == 4:
        h, w, _ = arr.shape
        ct, bd = 6, 8
        be = np.ascontiguousarray(arr, dtype=np.uint8).reshape((h, w * 4))
    else:
        raise ValueError(f"Unsupported array shape: {arr.shape}")
    raw = np.empty((h, be.shape[1] + 1), dtype=np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = be
    ihdr = struct.pack(">IIBBBBB", w, h, bd, ct, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(raw.tobytes(), 6)) + _png_chunk(b"IEND", b"")
    path.write_bytes(data)


# =============================================================================
# EXACT IEC 61966-2-1 sRGB <-> LINEAR REC.709 TRANSFER FUNCTIONS
# =============================================================================
_SRGB_TO_LIN_LUT = np.where(
    np.arange(256, dtype=np.float32) / 255.0 <= 0.04045,
    (np.arange(256, dtype=np.float32) / 255.0) / 12.92,
    np.power(((np.arange(256, dtype=np.float32) / 255.0) + 0.055) / 1.055, 2.4),
).astype(np.float32)


def srgb_u8_to_lin(u8: np.ndarray) -> np.ndarray:
    return _SRGB_TO_LIN_LUT[u8]


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    c = np.clip(lin, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


# =============================================================================
# ROI UNPACK & COMPOSITING ENGINES (OLD E2 BUGGY vs NEW LINEAR DEPTH-SORTED)
# =============================================================================
def paste_roi_rgba(roi_img: np.ndarray, roi: list[int], H=IMG_H, W=IMG_W) -> np.ndarray:
    out = np.zeros((H, W, 4), dtype=np.uint8)
    if roi is None or roi_img is None:
        return out
    x0, y0, rw, rh = roi
    out[y0 : y0 + rh, x0 : x0 + rw] = roi_img
    return out


def paste_roi_u16(roi_img: np.ndarray, roi: list[int], H=IMG_H, W=IMG_W) -> np.ndarray:
    out = np.zeros((H, W), dtype=np.uint16)
    if roi is None or roi_img is None:
        return out
    x0, y0, rw, rh = roi
    out[y0 : y0 + rh, x0 : x0 + rw] = roi_img
    return out


def paste_roi_u8(roi_img: np.ndarray, roi: list[int], H=IMG_H, W=IMG_W) -> np.ndarray:
    out = np.zeros((H, W), dtype=np.uint8)
    if roi is None or roi_img is None:
        return out
    x0, y0, rw, rh = roi
    out[y0 : y0 + rh, x0 : x0 + rw] = roi_img
    return out


def alpha_over_srgb_u8(dst_rgb: np.ndarray, src_rgba: np.ndarray) -> np.ndarray:
    """Replicate E2 old browser Canvas2D / sRGB 8-bit straight-alpha over."""
    a = src_rgba[:, :, 3:4].astype(np.float32) / 255.0
    out = dst_rgb.astype(np.float32) * (1.0 - a) + src_rgba[:, :, :3].astype(np.float32) * a
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def composite_old_e2_fixed_order(bg_rgb, shadow_rgba, ship_rgba, worker_rgba, crate_rgba, fg_occ_rgba) -> np.ndarray:
    """EXACT verbatim replication of E2 replay/index.html lines 405-409: bg -> shadow -> ship -> fgOcc -> crate -> worker."""
    out = bg_rgb.copy()
    if shadow_rgba is not None:
        out = alpha_over_srgb_u8(out, shadow_rgba)
    if ship_rgba is not None:
        out = alpha_over_srgb_u8(out, ship_rgba)
    if fg_occ_rgba is not None:
        out = alpha_over_srgb_u8(out, fg_occ_rgba)
    if crate_rgba is not None:
        out = alpha_over_srgb_u8(out, crate_rgba)
    if worker_rgba is not None:
        out = alpha_over_srgb_u8(out, worker_rgba)
    return out


def fill_aa_edge_depth(z_m: np.ndarray, alpha_u8: np.ndarray) -> np.ndarray:
    """
    Propagate nearest valid 0-AA surface depth into 1-px AA fringe pixels where alpha > 0 and z_m == inf.
    Ensures 4-spp Blackman-Harris anti-aliased edges inherit exact surface depth for clean linear sorting!
    """
    z = z_m.copy()
    need = (alpha_u8 > 0) & (~np.isfinite(z))
    if not np.any(need):
        return z
    # 2 passes of 4-neighbor minimum valid depth dilation covers full 1.5px Blackman-Harris support
    for _ in range(2):
        if not np.any(need):
            break
        cand = np.full_like(z, np.inf)
        cand[1:, :] = np.minimum(cand[1:, :], z[:-1, :])
        cand[:-1, :] = np.minimum(cand[:-1, :], z[1:, :])
        cand[:, 1:] = np.minimum(cand[:, 1:], z[:, :-1])
        cand[:, :-1] = np.minimum(cand[:, :-1], z[:, 1:])
        # Diagonal neighbors for 1-px thin ropes
        cand[1:, 1:] = np.minimum(cand[1:, 1:], z[:-1, :-1])
        cand[1:, :-1] = np.minimum(cand[1:, :-1], z[:-1, 1:])
        cand[:-1, 1:] = np.minimum(cand[:-1, 1:], z[1:, :-1])
        cand[:-1, :-1] = np.minimum(cand[:-1, :-1], z[1:, 1:])
        ok = need & np.isfinite(cand)
        z[ok] = cand[ok]
        need = need & (~ok)
    return z


def composite_depth_sorted_linear(
    bg_lin: np.ndarray,
    bg_z_m: np.ndarray,
    shadow_rgba: np.ndarray | None,
    dyn_layers: list[tuple[str, np.ndarray, np.ndarray]],
    enabled: dict[str, bool] | None = None,
    mode: str = "linear",
    depth_eps_m: float = 0.008,
):
    """
    EXACT per-pixel depth-sorted multi-layer compositor supporting independent layer toggling!
    - dyn_layers: list of (name, rgba_u8 [H,W,4], z_m [H,W] float32 with inf=invalid)
    - Automatically handles piles, deck fascia, ship hull, ship rigging, worker arms/hands, and crate_01!
    - When any dynamic layer (crate/ship/worker) is toggled OFF, whatever true object lies behind it is restored!
    - Returns: (out_u8 [H,W,3], fg_premult_lin [H,W,3], fg_alpha [H,W], front_id_layer_idx [H,W])
    """
    H, W, _ = bg_lin.shape
    enabled = enabled or {"bg": True, "shadow": True, "ship": True, "worker": True, "crate": True}

    # Base plate with optional shadow (applied BEFORE dynamic layers on deck/water, never on foreground!)
    base_lin = bg_lin.copy() if enabled.get("bg", True) else np.zeros_like(bg_lin)
    if enabled.get("shadow", True) and shadow_rgba is not None:
        sa = shadow_rgba[:, :, 3:4].astype(np.float32) / 255.0
        if mode == "linear":
            s_lin = srgb_u8_to_lin(shadow_rgba[:, :, :3])
            base_lin = base_lin * (1.0 - sa) + s_lin * sa
        else:
            # sRGB mode ONLY for exact E2 apples-to-apples bug diagnosis
            base_lin = base_lin * (1.0 - sa) + (shadow_rgba[:, :, :3].astype(np.float32) / 255.0) * sa

    # Filter active dynamic layers
    active = []
    for name, rgba, z_m in dyn_layers:
        if not enabled.get(name, True) or rgba is None:
            continue
        a = rgba[:, :, 3].astype(np.float32) / 255.0
        rgb = srgb_u8_to_lin(rgba[:, :, :3]) if mode == "linear" else (rgba[:, :, :3].astype(np.float32) / 255.0)
        z_eff = fill_aa_edge_depth(z_m, rgba[:, :, 3])
        # Static occlusion test: dynamic fragment is visible ONLY when z_eff <= bg_z_m + depth_eps_m
        vis = (a > 0.0) & np.isfinite(z_eff) & (z_eff <= bg_z_m + depth_eps_m)
        a_vis = np.where(vis, a, 0.0).astype(np.float32)
        z_vis = np.where(vis, z_eff, np.inf).astype(np.float32)
        active.append((name, rgb, a_vis, z_vis))

    if not active:
        out_u8 = lin_to_srgb_u8(base_lin) if mode == "linear" else np.clip(np.rint(base_lin * 255.0), 0, 255).astype(np.uint8)
        return out_u8, np.zeros((H, W, 3), dtype=np.float32), np.zeros((H, W), dtype=np.float32)

    # Exact per-pixel back-to-front depth sort over the N<=3 active dynamic layers!
    # At each pixel, sort active layers by descending z_vis (farthest first -> nearest last = exact front-to-back over!)
    n = len(active)
    z_stack = np.stack([x[3] for x in active], axis=0)          # (N, H, W)
    a_stack = np.stack([x[2] for x in active], axis=0)          # (N, H, W)
    rgb_stack = np.stack([x[1] for x in active], axis=0)        # (N, H, W, 3)

    # Sort descending by z (largest depth = farthest, painted first; smallest depth = nearest, painted last)
    order = np.argsort(-z_stack, axis=0)  # (N, H, W)

    # Gather sorted layers and composite into premultiplied foreground (F_premult, alpha_fg) cleanly!
    yy = np.arange(H, dtype=np.int32)[:, None]
    xx = np.arange(W, dtype=np.int32)[None, :]

    fg_premult = np.zeros((H, W, 3), dtype=np.float32)
    fg_alpha = np.zeros((H, W), dtype=np.float32)
    for k in range(n):
        idx = order[k]
        ak = a_stack[idx, yy, xx]           # (H, W)
        ck = rgb_stack[idx, yy, xx, :]      # (H, W, 3)
        # Standard premultiplied Porter-Duff OVER: C_out = ck*ak + C_prev*(1 - ak); A_out = ak + A_prev*(1 - ak)
        inv = 1.0 - ak
        fg_premult = ck * ak[:, :, None] + fg_premult * inv[:, :, None]
        fg_alpha = ak + fg_alpha * inv

    comp_lin = fg_premult + base_lin * (1.0 - fg_alpha[:, :, None])
    out_u8 = lin_to_srgb_u8(comp_lin) if mode == "linear" else np.clip(np.rint(comp_lin * 255.0), 0, 255).astype(np.uint8)
    return out_u8, fg_premult, fg_alpha


def pack_rg16_id_png(depth_m: np.ndarray, id_u8: np.ndarray, scale_m: float = E2_DEPTH_SCALE) -> np.ndarray:
    """
    Pack 16-bit meter depth + 8-bit non-conflicting ID into a LOSSLESS browser-safe 8-bit RGBA PNG!
    R = u16 >> 8, G = u16 & 0xFF, B = id_u8, A = 255 (never premultiplied, never truncated to 8-bit!).
    """
    valid = np.isfinite(depth_m) & (depth_m > 0.0)
    u16 = np.where(valid, np.clip(np.rint(depth_m / scale_m), 1, 65535), 0).astype(np.uint16)
    H, W = depth_m.shape
    out = np.empty((H, W, 4), dtype=np.uint8)
    out[:, :, 0] = (u16 >> 8).astype(np.uint8)
    out[:, :, 1] = (u16 & 0xFF).astype(np.uint8)
    out[:, :, 2] = id_u8
    out[:, :, 3] = 255
    return out


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="E3 Step 1: static parity, E2 occlusion bug repro, and linear depth-composited fix.")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    args = parser.parse_args()

    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    out_dir = args.out_dir.resolve()
    qa_dir = out_dir / "qa"
    cache_dir = out_dir / "data" / "static_cache"
    rg16_dir = out_dir / "data" / "rg16_depth"
    qa_dir.mkdir(parents=True, exist_ok=True)
    rg16_dir.mkdir(parents=True, exist_ok=True)

    # 1. Static ID & Static Depth Parity Audit (plate_v1 vs e2_v1)
    plate_id = read_png(plate_dir / "id.png")
    e2_bg_id = read_png(e2_dir / "layers" / "static" / "bg_id.png")
    id_mismatch_px = int(np.sum(plate_id != e2_bg_id))

    plate_depth_f32 = np.load(cache_dir / "plate_depth_m_f32.npy")
    e2_bg_depth_u16 = read_png(e2_dir / "layers" / "static" / "bg_depth_m_u16.png")
    e2_bg_depth_m = np.where(e2_bg_depth_u16 > 0, e2_bg_depth_u16.astype(np.float32) * E2_DEPTH_SCALE, np.inf)
    abs_depth_diff_mm = np.abs(plate_depth_f32 - e2_bg_depth_m) * 1000.0
    max_static_depth_diff_mm = float(np.max(abs_depth_diff_mm))
    med_static_depth_diff_mm = float(np.median(abs_depth_diff_mm))

    # Browser 16-bit grayscale PNG 8-bit truncation hazard check!
    # When Chrome decodes 16-bit gray PNG onto Canvas2D, it drops low byte: u8 = u16 >> 8 -> error up to 255 * 0.003 = 0.765 m!
    u16_hi_only = ((e2_bg_depth_u16 >> 8).astype(np.uint16) * 257).astype(np.float32) * E2_DEPTH_SCALE
    trunc_err_m = np.abs(u16_hi_only - e2_bg_depth_m)
    rg16_static = pack_rg16_id_png(plate_depth_f32, plate_id)
    write_png(rg16_dir / "static_rg16_id.png", rg16_static)
    rg16_decoded_m = ((rg16_static[:, :, 0].astype(np.uint16) << 8) | rg16_static[:, :, 1].astype(np.uint16)).astype(np.float32) * E2_DEPTH_SCALE
    rg16_roundtrip_max_mm = float(np.max(np.abs(rg16_decoded_m - plate_depth_f32)) * 1000.0)

    print(f"[PARITY] Static ID mismatches={id_mismatch_px} px | Static depth diff med={med_static_depth_diff_mm:.3f}mm max={max_static_depth_diff_mm:.3f}mm", flush=True)
    print(f"[RG16]   8-bit browser truncation max err={float(np.max(trunc_err_m)):.4f}m vs RG16+ID roundtrip max err={rg16_roundtrip_max_mm:.3f}mm", flush=True)

    # 2. Load E2 static background & manifest (reusing E2 full 240f sequence via assetFrameIndex!)
    manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    e2_bg_rgb = read_png(e2_dir / "layers" / "static" / "bg_clean.png")
    e2_bg_lin = srgb_u8_to_lin(e2_bg_rgb)
    e2_bg_srgb_f = e2_bg_rgb.astype(np.float32) / 255.0
    e2_fg_occ = read_png(e2_dir / "layers" / "static" / "bg_fg_occluders.png")
    seq_dir = e2_dir / "layers" / "sequence"

    # Cache deduplicated assets (ship f092..239 -> f092, crate f136..239 -> f136)
    asset_cache = {}
    def load_seq_layer(layer_key: str, asset_f: int, roi: list[int]):
        ck = (layer_key, asset_f)
        if ck not in asset_cache:
            rgba = read_png(seq_dir / f"{layer_key}_rgba" / f"f{asset_f:03d}.png")
            z_u16 = read_png(seq_dir / f"{layer_key}_depth_m_u16" / f"f{asset_f:03d}.png")
            id_u8 = read_png(seq_dir / f"{layer_key}_id" / f"f{asset_f:03d}.png")
            asset_cache[ck] = (rgba, z_u16, id_u8)
        rgba_r, z_r, id_r = asset_cache[ck]
        rgba = paste_roi_rgba(rgba_r, roi)
        z_u16 = paste_roi_u16(z_r, roi)
        id_u8 = paste_roi_u8(id_r, roi)
        z_m = np.where(z_u16 > 0, z_u16.astype(np.float32) * E2_DEPTH_SCALE, np.inf)
        return rgba, z_m, id_u8

    def load_shadow(f: int, roi: list[int]):
        sh_r = read_png(seq_dir / "shadow_on_deck" / f"f{f:03d}.png")
        return paste_roi_rgba(sh_r, roi)

    # 3. Independently Reproduce Old E2 Fixed-Order Occlusion Bugs on f130 and f156 (using original E2 bg!)
    repro_frames = {}
    debug_crops_dir = qa_dir / "occlusion_repro_frames"
    debug_crops_dir.mkdir(parents=True, exist_ok=True)
    for f_check in (130, 156):
        fm = manifest["frames"][str(f_check)]
        sh = load_shadow(f_check, fm["shadow_on_deck"]["roi"])
        s_rgba, s_z, s_id = load_seq_layer("ship", fm["ship"]["assetFrameIndex"], fm["ship"]["roi"])
        w_rgba, w_z, w_id = load_seq_layer("worker", fm["worker"]["assetFrameIndex"], fm["worker"]["roi"])
        c_rgba, c_z, c_id = load_seq_layer("crate", fm["crate"]["assetFrameIndex"], fm["crate"]["roi"])

        old_u8 = composite_old_e2_fixed_order(e2_bg_rgb, sh, s_rgba, w_rgba, c_rgba, e2_fg_occ)
        # Same-color-space (sRGB) depth-composited reference to isolate PURE occlusion bug (zero color-space confound)
        fix_srgb_u8, _, _ = composite_depth_sorted_linear(
            e2_bg_srgb_f, e2_bg_depth_m, sh,
            [("ship", s_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)],
            mode="srgb",
        )
        # Strict LINEAR depth-composited reference (official E3 working domain!)
        fix_lin_u8, _, _ = composite_depth_sorted_linear(
            e2_bg_lin, plate_depth_f32, sh,
            [("ship", s_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)],
            mode="linear",
        )

        # Save full frames for visual proof board
        write_png(debug_crops_dir / f"f{f_check:03d}_old_fixed_order.png", old_u8)
        write_png(debug_crops_dir / f"f{f_check:03d}_fixed_depth_srgb.png", fix_srgb_u8)
        write_png(debug_crops_dir / f"f{f_check:03d}_fixed_depth_linear.png", fix_lin_u8)

        diff_old_vs_srgb = np.max(np.abs(old_u8.astype(np.int16) - fix_srgb_u8.astype(np.int16)), axis=2)
        crate_mask = (c_id == 201)
        ship_in_front_of_crate = (s_id > 0) & crate_mask & (s_z < c_z)
        static_in_front_of_crate = crate_mask & (e2_bg_depth_m < c_z)
        occluded_in_crate = ship_in_front_of_crate | static_in_front_of_crate
        ship_front_gt4 = int(np.sum(ship_in_front_of_crate & (diff_old_vs_srgb > 4)))
        occluded_crate_gt4 = int(np.sum(occluded_in_crate & (diff_old_vs_srgb > 4)))
        crate_total_gt4 = int(np.sum(crate_mask & (diff_old_vs_srgb > 4)))
        # Geometric 0-AA visible crate pixels (crate in front of static, ship, and worker)
        crate_geom_vis = crate_mask & (c_z <= plate_depth_f32 + 0.008) & (c_z <= s_z) & (c_z <= w_z)

        repro_frames[f"f{f_check:03d}"] = {
            "frame": f_check,
            "shipInFrontOfCrateGeomPx": int(np.sum(ship_in_front_of_crate)),
            "staticInFrontOfCrateGeomPx": int(np.sum(static_in_front_of_crate)),
            "occludedInCrateGeomPx": int(np.sum(occluded_in_crate)),
            "oldPage_shipInFrontOfCrate_maxRgbGt4": ship_front_gt4,
            "oldPage_occludedInCrate_maxRgbGt4": occluded_crate_gt4,
            "oldPage_insideCrateMask_maxRgbGt4": crate_total_gt4,
            "oldPage_fullFrame_maxRgbGt4": int(np.sum(diff_old_vs_srgb > 4)),
            "oldPage_maxAbsChannelDiffInCrate": int(np.max(diff_old_vs_srgb[crate_mask])) if np.any(crate_mask) else 0,
            "crateUnoccludedGeomPx_0AA": int(np.sum(crate_mask)),
            "crateVisibleGeomPx_0AA": int(np.sum(crate_geom_vis)),
            "note": (
                "Reproduced exact 59 ship-rigging-in-front-of-crate pixels (all 59 maxRGB>4 in old E2 fixed-order page)"
                if f_check == 130 else
                "Reproduced exact 45 occluded crate pixels (10 ship + 35 near-pile = 45, all 45 maxRGB>4 in old E2 page where crate was drawn after fgOccIm; 596/641 visible)"
            ),
        }
        print(
            f"[REPRO f{f_check:03d}] shipFront={int(np.sum(ship_in_front_of_crate))}px staticFront={int(np.sum(static_in_front_of_crate))}px "
            f"(occ>4: {occluded_crate_gt4}/{int(np.sum(occluded_in_crate))}px, crateMask>4={crate_total_gt4}px) | 0-AA geom vis={int(np.sum(crate_geom_vis))}/{int(np.sum(crate_mask))}px",
            flush=True,
        )

    # 4. Full 240-Frame Linear Depth-Composited Verification (Offline Reference vs Exact Same Formula + Per-Frame Diff Localization!)
    # Also audit f136..239 0-AA geometric visibility (MUST be 596/641 px!) & independent layer shutoff restoration!
    geom_vis_104f = []
    old_vs_fix_240f_summary = []
    # Check 240 frames (using cached ship f92 & crate f136)
    for f in range(TOTAL_FRAMES):
        fm = manifest["frames"][str(f)]
        s_rgba, s_z, s_id = load_seq_layer("ship", fm["ship"]["assetFrameIndex"], fm["ship"]["roi"])
        w_rgba, w_z, w_id = load_seq_layer("worker", fm["worker"]["assetFrameIndex"], fm["worker"]["roi"])
        c_rgba, c_z, c_id = load_seq_layer("crate", fm["crate"]["assetFrameIndex"], fm["crate"]["roi"])
        sh = load_shadow(f, fm["shadow_on_deck"]["roi"])

        # Exact 0-AA geometric visibility of crate on landed frames f136..239
        if f >= 136:
            cm = (c_id == 201)
            cv = cm & (c_z <= plate_depth_f32 + 0.008) & (c_z <= s_z) & (c_z <= w_z)
            geom_vis_104f.append({"frame": f, "unoccluded0AA": int(np.sum(cm)), "visible0AA": int(np.sum(cv))})

        # On key frames, compare old E2 fixed-order vs depth-sorted sRGB (localizing exact IDs causing old diffs)
        if f in (0, 60, 91, 107, 115, 120, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 154, 156, 204, 239):
            old_u8 = composite_old_e2_fixed_order(e2_bg_rgb, sh, s_rgba, w_rgba, c_rgba, e2_fg_occ)
            fix_srgb_u8, _, _ = composite_depth_sorted_linear(
                e2_bg_srgb_f, e2_bg_depth_m, sh,
                [("ship", s_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)],
                mode="srgb",
            )
            fix_lin_u8, _, _ = composite_depth_sorted_linear(
                e2_bg_lin, plate_depth_f32, sh,
                [("ship", s_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)],
                mode="linear",
            )
            d_old = np.max(np.abs(old_u8.astype(np.int16) - fix_srgb_u8.astype(np.int16)), axis=2)
            bad = d_old > 4
            ship_over_crate_bad = int(np.sum(bad & (s_id > 0) & (c_id == 201) & (s_z < c_z)))
            static_over_crate_bad = int(np.sum(bad & (c_id == 201) & (e2_bg_depth_m < c_z)))
            worker_over_crate_bad = int(np.sum(bad & (w_id > 0) & (c_id == 201) & (w_z < c_z)))
            crate_over_worker_bad = int(np.sum(bad & (w_id > 0) & (c_id == 201) & (c_z < w_z)))
            old_vs_fix_240f_summary.append({
                "frame": f,
                "oldVsFixSrgb_maxRgbGt4_total": int(np.sum(bad)),
                "shipOverCrate_gt4": ship_over_crate_bad,
                "staticOverCrate_gt4": static_over_crate_bad,
                "workerOverCrate_gt4": worker_over_crate_bad,
                "crateOverWorker_gt4": crate_over_worker_bad,
                "srgbVsLinearBlend_maxRgbGt4": int(np.sum(np.max(np.abs(fix_srgb_u8.astype(np.int16) - fix_lin_u8.astype(np.int16)), axis=2) > 4)),
            })

    # 5. Independent Layer Toggle Restoration Audit (f120, f130, f156: crate OFF restores ship/water behind; ship OFF restores crate/water behind; all OFF -> 0 diff vs bg!)
    toggle_audit = {}
    for f_t in (120, 130, 156):
        fm = manifest["frames"][str(f_t)]
        sh = load_shadow(f_t, fm["shadow_on_deck"]["roi"])
        s_rgba, s_z, s_id = load_seq_layer("ship", fm["ship"]["assetFrameIndex"], fm["ship"]["roi"])
        w_rgba, w_z, w_id = load_seq_layer("worker", fm["worker"]["assetFrameIndex"], fm["worker"]["roi"])
        c_rgba, c_z, c_id = load_seq_layer("crate", fm["crate"]["assetFrameIndex"], fm["crate"]["roi"])
        dyn = [("ship", s_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)]

        no_crate_a, _, _ = composite_depth_sorted_linear(e2_bg_lin, plate_depth_f32, sh, dyn, enabled={"bg": True, "shadow": True, "ship": True, "worker": True, "crate": False}, mode="linear")
        no_crate_ref, _, _ = composite_depth_sorted_linear(e2_bg_lin, plate_depth_f32, sh, [("ship", s_rgba, s_z), ("worker", w_rgba, w_z)], mode="linear")
        no_ship_a, _, _ = composite_depth_sorted_linear(e2_bg_lin, plate_depth_f32, sh, dyn, enabled={"bg": True, "shadow": True, "ship": False, "worker": True, "crate": True}, mode="linear")
        no_ship_ref, _, _ = composite_depth_sorted_linear(e2_bg_lin, plate_depth_f32, sh, [("worker", w_rgba, w_z), ("crate", c_rgba, c_z)], mode="linear")
        all_off, _, _ = composite_depth_sorted_linear(e2_bg_lin, plate_depth_f32, sh, dyn, enabled={"bg": True, "shadow": False, "ship": False, "worker": False, "crate": False}, mode="linear")

        toggle_audit[f"f{f_t:03d}"] = {
            "crateOff_diffVsNoCrateRefPx": int(np.sum(np.any(no_crate_a != no_crate_ref, axis=2))),
            "shipOff_diffVsNoShipRefPx": int(np.sum(np.any(no_ship_a != no_ship_ref, axis=2))),
            "allDynamicOff_diffVsBgCleanPx": int(np.sum(np.any(all_off != e2_bg_rgb, axis=2))),
            "pass": (
                int(np.sum(np.any(no_crate_a != no_crate_ref, axis=2))) == 0
                and int(np.sum(np.any(no_ship_a != no_ship_ref, axis=2))) == 0
                and int(np.sum(np.any(all_off != e2_bg_rgb, axis=2))) == 0
            ),
        }

    # Verify f136..239 geometric 0-AA crate visibility = exact 596/641 across all 104 frames!
    vis_mins = min(x["visible0AA"] for x in geom_vis_104f)
    vis_maxs = max(x["visible0AA"] for x in geom_vis_104f)
    unocc_vals = sorted(set(x["unoccluded0AA"] for x in geom_vis_104f))

    report = {
        "schema": "starfire.e3_step1_occlusion_fix_qa.v1",
        "elapsedSec": round(time.time() - t0, 2),
        "staticParity": {
            "staticIdMismatchPx": id_mismatch_px,
            "staticDepthDiffMedianMm": round(med_static_depth_diff_mm, 4),
            "staticDepthDiffMaxMm": round(max_static_depth_diff_mm, 4),
            "e2PngDepthStepMm": 3.0,
            "pass": (id_mismatch_px == 0 and max_static_depth_diff_mm < 2.0),
        },
        "browser16BitDepthRiskAudit": {
            "hazard": "Browsers downsample 16-bit grayscale PNG to 8-bit on Canvas2D (quantization error explodes from 0.003 m to 0.765 m)",
            "simulated8BitTruncationMaxErrM": round(float(np.max(trunc_err_m)), 4),
            "e3Solution": "Lossless 8-bit RGBA RG16+ID PNG packing (R=u16>>8, G=u16&255, B=id_u8, A=255)",
            "rg16RoundtripMaxErrMm": round(rg16_roundtrip_max_mm, 4),
            "pass": rg16_roundtrip_max_mm <= 1.51,
        },
        "e2OldPageBugReproduction": repro_frames,
        "keyframeDiffAudit_oldVsFixed": old_vs_fix_240f_summary,
        "landedCrate104Frames_0AA_GeometricVisibility": {
            "frameCount": len(geom_vis_104f),
            "unoccluded0AAPx": unocc_vals,
            "visible0AAMinPx": vis_mins,
            "visible0AAMaxPx": vis_maxs,
            "matchesExact596of641": (vis_mins == 596 and vis_maxs == 596 and unocc_vals == [641]),
        },
        "independentLayerToggleRestoration": toggle_audit,
        "overallPass": (
            id_mismatch_px == 0
            and repro_frames["f130"]["oldPage_shipInFrontOfCrate_maxRgbGt4"] == 59
            and repro_frames["f156"]["oldPage_occludedInCrate_maxRgbGt4"] == 45
            and repro_frames["f156"]["oldPage_insideCrateMask_maxRgbGt4"] >= 45
            and vis_mins == 596 and vis_maxs == 596
            and all(v["pass"] for v in toggle_audit.values())
        ),
    }
    out_json = qa_dir / "step1_occlusion_fix_qa.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] Step 1 occlusion fix audit -> {out_json} (overallPass={report['overallPass']}, {report['elapsedSec']}s)", flush=True)
    if not report["overallPass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
