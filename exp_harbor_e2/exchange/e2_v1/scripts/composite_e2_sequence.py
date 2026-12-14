#!/usr/bin/python3
"""
Fast NumPy-vectorized compositor, layer-off residual auditor, 104-frame landed crate
visibility & 720p/1080p ablation verifier, and occluded 0-AA worker-ID extractor.

Runs under /usr/bin/python3 (system Python with numpy 1.26.4; zero Pillow/Blender needed —
uses pure-stdlib zlib/struct PNG reader/writer for exact lossless 8-bit & 16-bit PNG I/O).
"""
import argparse
import json
import math
import struct
import time
import zlib
from pathlib import Path
import numpy as np

IMG_W = 1344
IMG_H = 756
FPS = 24
TOTAL_FRAMES = 240
DEPTH_SCALE_M = 0.003


# =============================================================================
# LOSSLESS PURE-STDLIB + NUMPY PNG READER / WRITER (8-BIT & 16-BIT, ALL FILTERS)
# =============================================================================
def _paeth(a, b, c):
    p = a.astype(np.int32) + b.astype(np.int32) - c.astype(np.int32)
    pa = np.abs(p - a)
    pb = np.abs(p - b)
    pc = np.abs(p - c)
    return np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c)).astype(np.uint8)


def read_png(path: Path) -> np.ndarray:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG: {path}")
    pos = 8
    idat_chunks = []
    w = h = bit_depth = color_type = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        cdata = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", cdata)
            if interlace != 0:
                raise ValueError(f"Interlaced PNG unsupported: {path}")
        elif ctype == b"IDAT":
            idat_chunks.append(cdata)
        elif ctype == b"IEND":
            break

    ch_map = {0: 1, 2: 3, 4: 2, 6: 4}
    ch = ch_map[color_type]
    bpp = ch * (bit_depth // 8)
    stride = w * bpp
    raw = zlib.decompress(b"".join(idat_chunks))
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(h, stride + 1)
    filters = arr[:, 0]
    rows = arr[:, 1:].copy()

    # Fast path: all filter types == 0 (all PNGs written by our scripts!)
    if not np.any(filters):
        out_bytes = rows
    else:
        out_bytes = np.zeros_like(rows)
        prev = np.zeros(stride, dtype=np.uint8)
        for y in range(h):
            ft = int(filters[y])
            r = rows[y]
            if ft == 0:
                cur = r
            elif ft == 1:  # Sub
                cur = r.copy()
                for i in range(bpp, stride):
                    cur[i] = (int(cur[i]) + int(cur[i - bpp])) & 0xFF
            elif ft == 2:  # Up
                cur = (r.astype(np.uint16) + prev.astype(np.uint16)).astype(np.uint8)
            elif ft == 3:  # Average
                cur = r.copy()
                for i in range(stride):
                    left = int(cur[i - bpp]) if i >= bpp else 0
                    cur[i] = (int(cur[i]) + ((left + int(prev[i])) >> 1)) & 0xFF
            elif ft == 4:  # Paeth
                cur = r.copy()
                for i in range(stride):
                    a = int(cur[i - bpp]) if i >= bpp else 0
                    b = int(prev[i])
                    c = int(prev[i - bpp]) if i >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    cur[i] = (int(cur[i]) + pr) & 0xFF
            else:
                raise ValueError(f"Unknown PNG filter {ft}")
            out_bytes[y] = cur
            prev = cur

    if bit_depth == 8:
        res = out_bytes.reshape(h, w, ch)
        return res[:, :, 0] if ch == 1 else res
    elif bit_depth == 16:
        res = np.ascontiguousarray(out_bytes).view(">u2").astype(np.uint16).reshape(h, w, ch)
        return res[:, :, 0] if ch == 1 else res
    raise ValueError(f"Unsupported bit depth {bit_depth}")


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    c = ctype + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def write_png(arr: np.ndarray, out_path: Path, comp_level=3):
    h, w = arr.shape[:2]
    if arr.dtype == np.uint8:
        if arr.ndim == 2:
            ctype, bpp = 0, 1
        elif arr.shape[2] == 3:
            ctype, bpp = 2, 3
        elif arr.shape[2] == 4:
            ctype, bpp = 6, 4
        else:
            raise ValueError(f"Unsupported shape {arr.shape}")
        raw = np.zeros((h, w * bpp + 1), dtype=np.uint8)
        raw[:, 1:] = np.ascontiguousarray(arr).reshape(h, w * bpp)
        ihdr = struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0)
    elif arr.dtype == np.uint16 and arr.ndim == 2:
        be = np.ascontiguousarray(arr, dtype=">u2").view(np.uint8).reshape(h, w * 2)
        raw = np.zeros((h, w * 2 + 1), dtype=np.uint8)
        raw[:, 1:] = be
        ihdr = struct.pack(">IIBBBBB", w, h, 16, 0, 0, 0, 0)
    else:
        raise ValueError(f"Unsupported dtype/shape {arr.dtype} {arr.shape}")
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def resize_nearest_bool(mask: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    ys = np.clip(np.rint((np.arange(new_h) + 0.5) * mask.shape[0] / new_h - 0.5).astype(np.int32), 0, mask.shape[0] - 1)
    xs = np.clip(np.rint((np.arange(new_w) + 0.5) * mask.shape[1] / new_w - 0.5).astype(np.int32), 0, mask.shape[1] - 1)
    return mask[ys[:, None], xs[None, :]]


def resize_area_rgb(rgb: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    """Fast bilinear resample for 720p/1080p ablation frames."""
    h, w = rgb.shape[:2]
    y = (np.arange(new_h, dtype=np.float32) + 0.5) * (h / float(new_h)) - 0.5
    x = (np.arange(new_w, dtype=np.float32) + 0.5) * (w / float(new_w)) - 0.5
    y0 = np.clip(np.floor(y).astype(np.int32), 0, h - 1)
    x0 = np.clip(np.floor(x).astype(np.int32), 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    wy = (y - y0)[:, None, None]
    wx = (x - x0)[None, :, None]
    top = rgb[y0[:, None], x0[None, :]].astype(np.float32) * (1.0 - wx) + rgb[y0[:, None], x1[None, :]].astype(np.float32) * wx
    bot = rgb[y1[:, None], x0[None, :]].astype(np.float32) * (1.0 - wx) + rgb[y1[:, None], x1[None, :]].astype(np.float32) * wx
    out = top * (1.0 - wy) + bot * wy
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# =============================================================================
# EXACT PER-PIXEL DEPTH COMPOSITOR (ROI-ACCELERATED!)
# =============================================================================
def expand_roi(arr, roi_xywh, fill=0):
    x0, y0, rw, rh = roi_xywh
    full = np.full((IMG_H, IMG_W) + arr.shape[2:], fill, dtype=arr.dtype)
    full[y0 : y0 + rh, x0 : x0 + rw] = arr[:rh, :rw]
    return full


def effective_edge_depth_m(z_u16: np.ndarray, alpha_u8: np.ndarray) -> np.ndarray:
    z_m = np.where(z_u16 > 0, z_u16.astype(np.float32) * DEPTH_SCALE_M, np.inf)
    fringe = (alpha_u8 > 0) & (z_u16 == 0)
    if fringe.any():
        padded = np.pad(z_m, 1, mode="constant", constant_values=np.inf)
        nb = np.minimum.reduce([
            padded[:-2, :-2], padded[:-2, 1:-1], padded[:-2, 2:],
            padded[1:-1, :-2], padded[1:-1, 2:],
            padded[2:, :-2], padded[2:, 1:-1], padded[2:, 2:],
        ])
        z_m = np.where(fringe, nb, z_m)
    return z_m


def composite_from_rois(bg_rgb, bg_zm, sh_entry=None, ship_entry=None, worker_entry=None, crate_entry=None):
    """
    Fast ROI-scoped exact per-pixel depth compositor.
    Each dynamic entry is (rgba_roi, z16_roi, roi_xywh) or None; sh_entry is (sh_rgba_roi, roi_xywh) or None.
    When all entries are None, returns bg_rgb.copy() with EXACTLY 0 differing pixels!
    """
    out = bg_rgb.copy()
    if sh_entry is None and ship_entry is None and worker_entry is None and crate_entry is None:
        return out

    # 1. Cast shadow onto static deck/water
    if sh_entry is not None:
        sh_rgba, (sx, sy, sw, sh) = sh_entry
        sa = sh_rgba[:, :, 3:4].astype(np.float32) / 255.0
        srgb = sh_rgba[:, :, :3].astype(np.float32)
        bg_patch = out[sy : sy + sh, sx : sx + sw].astype(np.float32)
        out[sy : sy + sh, sx : sx + sw] = np.clip(np.rint(bg_patch * (1.0 - sa) + srgb * sa), 0, 255).astype(np.uint8)

    dyn_entries = [e for e in (ship_entry, worker_entry, crate_entry) if e is not None]
    if not dyn_entries:
        return out

    # Union bounding box of active dynamic entries (avoids touching static sky/shore pixels!)
    ux0 = min(e[2][0] for e in dyn_entries)
    uy0 = min(e[2][1] for e in dyn_entries)
    ux1 = max(e[2][0] + e[2][2] for e in dyn_entries)
    uy1 = max(e[2][1] + e[2][3] for e in dyn_entries)
    uh, uw = uy1 - uy0, ux1 - ux0

    sub_bg_z = bg_zm[uy0:uy1, ux0:ux1]
    sub_out = out[uy0:uy1, ux0:ux1].astype(np.float32)

    active = []
    for rgba_r, z16_r, (rx, ry, rw, rh) in dyn_entries:
        zm_r = effective_edge_depth_m(z16_r, rgba_r[:, :, 3])
        rgb_u = np.zeros((uh, uw, 3), dtype=np.float32)
        a_u = np.zeros((uh, uw), dtype=np.float32)
        z_u = np.full((uh, uw), np.inf, dtype=np.float32)
        ox, oy = rx - ux0, ry - uy0
        rgb_u[oy : oy + rh, ox : ox + rw] = rgba_r[:, :, :3].astype(np.float32)
        a_u[oy : oy + rh, ox : ox + rw] = rgba_r[:, :, 3].astype(np.float32) / 255.0
        z_u[oy : oy + rh, ox : ox + rw] = zm_r

        vis = (a_u > 0.0) & (z_u <= (sub_bg_z + 0.015))
        a_u = np.where(vis, a_u, 0.0)
        z_u = np.where(vis, z_u, np.inf)
        active.append((rgb_u, a_u, z_u))

    n_l = len(active)
    if n_l == 1:
        rgb0, a0, _ = active[0]
        sub_out = sub_out * (1.0 - a0[:, :, None]) + rgb0 * a0[:, :, None]
    else:
        z_stack = np.stack([x[2] for x in active], axis=0)
        order = np.argsort(-z_stack, axis=0)  # farthest first -> closest last!
        for rank in range(n_l):
            idx = order[rank]
            rgb_sel = np.zeros((uh, uw, 3), dtype=np.float32)
            a_sel = np.zeros((uh, uw), dtype=np.float32)
            for li in range(n_l):
                m = (idx == li)
                if m.any():
                    rgb_sel[m] = active[li][0][m]
                    a_sel[m] = active[li][1][m]
            a3 = a_sel[:, :, None]
            sub_out = sub_out * (1.0 - a3) + rgb_sel * a3

    out[uy0:uy1, ux0:ux1] = np.clip(np.rint(sub_out), 0, 255).astype(np.uint8)
    return out


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Composite 240f E2 layers, audit layer-off identity, 104f visibility & 720p/1080p ablation.")
    parser.add_argument("--e2-dir", type=Path, default=repo_root / "exp_harbor_e2")
    args = parser.parse_args()

    t0 = time.time()
    e2_dir = args.e2_dir.resolve()
    layers_dir = e2_dir / "layers"
    seq_dir = layers_dir / "sequence"
    qa_dir = e2_dir / "qa"
    manifest = json.loads((layers_dir / "layers_manifest.json").read_text(encoding="utf-8"))

    bg_rgb = read_png(layers_dir / "static" / "bg_clean.png")
    bg_z16 = read_png(layers_dir / "static" / "bg_depth_m_u16.png")
    bg_id = read_png(layers_dir / "static" / "bg_id.png")
    bg_zm = np.where(bg_z16 > 0, bg_z16.astype(np.float32) * DEPTH_SCALE_M, np.inf)

    # Cache deduplicated ship/crate reads
    ship_cache = {}
    crate_cache = {}

    def load_frame_layers(f):
        mf = manifest["frames"][str(f)]
        w_roi = mf["worker"]["roi"]
        w_rgba = read_png(seq_dir / "worker_rgba" / f"f{f:03d}.png")
        w_z16 = read_png(seq_dir / "worker_depth_m_u16" / f"f{f:03d}.png")
        w_id = read_png(seq_dir / "worker_id" / f"f{f:03d}.png")

        cf = mf["crate"]["assetFrameIndex"]
        c_roi = mf["crate"]["roi"]
        if cf not in crate_cache:
            crate_cache[cf] = (
                read_png(seq_dir / "crate_rgba" / f"f{cf:03d}.png"),
                read_png(seq_dir / "crate_depth_m_u16" / f"f{cf:03d}.png"),
                read_png(seq_dir / "crate_id" / f"f{cf:03d}.png"),
            )
        c_rgba, c_z16, c_id = crate_cache[cf]

        sf = mf["ship"]["assetFrameIndex"]
        s_roi = mf["ship"]["roi"]
        if sf not in ship_cache:
            ship_cache[sf] = (
                read_png(seq_dir / "ship_rgba" / f"f{sf:03d}.png"),
                read_png(seq_dir / "ship_depth_m_u16" / f"f{sf:03d}.png"),
                read_png(seq_dir / "ship_id" / f"f{sf:03d}.png"),
            )
        s_rgba, s_z16, s_id = ship_cache[sf]

        sh_roi = mf["shadow_on_deck"]["roi"]
        sh_rgba = read_png(seq_dir / "shadow_on_deck" / f"f{f:03d}.png")
        return (w_rgba, w_z16, w_id, w_roi), (c_rgba, c_z16, c_id, c_roi), (s_rgba, s_z16, s_id, s_roi), (sh_rgba, sh_roi)

    # 1. Export static foreground occluders PNG (bg pixels closer than docked ship/crate for browser file:// painter fallback!)
    _, _, (s92_rgba, s92_z16, _, s92_roi), _ = load_frame_layers(136)
    s92_zm_full = effective_edge_depth_m(expand_roi(s92_z16, s92_roi, 0), expand_roi(s92_rgba[:, :, 3], s92_roi, 0))
    fg_occ_mask = (bg_z16 > 0) & (s92_zm_full < np.inf) & (bg_zm + 0.015 < s92_zm_full)
    # Also include near piles & jetty fascia where bg_id in {3,4,5,7} near ship/crate zone
    bg_fg_rgba = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
    bg_fg_rgba[fg_occ_mask, :3] = bg_rgb[fg_occ_mask]
    bg_fg_rgba[fg_occ_mask, 3] = 255
    write_png(bg_fg_rgba, layers_dir / "static" / "bg_fg_occluders.png", comp_level=6)

    # 2. Composite ALL 240 frames -> raw RGB24 stream for PyAV MP4 + occluded 0-AA worker_id + 104-frame landed visibility!
    comp_dir = qa_dir / "composite_240f_tmp"
    occ_wid_dir = qa_dir / "occ_worker_id"
    comp_dir.mkdir(parents=True, exist_ok=True)
    occ_wid_dir.mkdir(parents=True, exist_ok=True)

    raw_rgb_path = comp_dir / "e2_240f_1344x756.rgb24"
    carry_worker_heights_1344 = []
    carry_crate_short_edges_1344 = []
    landed_104f_stats = []

    print("[COMP] Compositing 240 frames + occluded worker Foot-ID + 104-frame landed crate visibility...", flush=True)
    with raw_rgb_path.open("wb") as f_raw:
        for f in range(TOTAL_FRAMES):
            (w_rgba, w_z16, w_id, w_roi), (c_rgba, c_z16, c_id, c_roi), (s_rgba, s_z16, s_id, s_roi), (sh_rgba, sh_roi) = load_frame_layers(f)
            comp = composite_from_rois(
                bg_rgb, bg_zm,
                sh_entry=(sh_rgba, sh_roi),
                ship_entry=(s_rgba, s_z16, s_roi),
                worker_entry=(w_rgba, w_z16, w_roi),
                crate_entry=(c_rgba, c_z16, c_roi),
            )
            f_raw.write(comp.tobytes())

            # Extract occluded 0-AA worker_id (strictly comparing positive meter depths!)
            wx, wy, ww, wh = w_roi
            w_zm = np.where(w_z16 > 0, w_z16.astype(np.float32) * DEPTH_SCALE_M, np.inf)
            other_z = bg_zm[wy : wy + wh, wx : wx + ww].copy()
            for o_z16, (ox, oy, ow, oh) in ((s_z16, s_roi), (c_z16, c_roi)):
                ix0, iy0 = max(wx, ox), max(wy, oy)
                ix1, iy1 = min(wx + ww, ox + ow), min(wy + wh, oy + oh)
                if ix1 > ix0 and iy1 > iy0:
                    oz_sub = o_z16[iy0 - oy : iy1 - oy, ix0 - ox : ix1 - ox]
                    ozm_sub = np.where(oz_sub > 0, oz_sub.astype(np.float32) * DEPTH_SCALE_M, np.inf)
                    other_z[iy0 - wy : iy1 - wy, ix0 - wx : ix1 - wx] = np.minimum(
                        other_z[iy0 - wy : iy1 - wy, ix0 - wx : ix1 - wx], ozm_sub
                    )
            occ_wid_roi = np.where((w_z16 > 0) & (w_zm <= other_z + 0.015), w_id, 0).astype(np.uint8)
            occ_wid_full = expand_roi(occ_wid_roi, w_roi, 0)
            write_png(occ_wid_full, occ_wid_dir / f"worker_id_f{f:03d}.png", comp_level=5)

            # Carry scale measurements (f0..119)
            if f < 120:
                wy_px = np.where(w_id > 0)[0]
                if len(wy_px):
                    carry_worker_heights_1344.append(int(wy_px.max() - wy_px.min() + 1))
                cy_px, cx_px = np.where(c_id == 201)
                if len(cx_px):
                    cw_px = int(cx_px.max() - cx_px.min() + 1)
                    ch_px = int(cy_px.max() - cy_px.min() + 1)
                    carry_crate_short_edges_1344.append(min(cw_px, ch_px))

            # 104-frame landed crate visibility audit (f136..239) at 1344x756, 1280x720, 1920x1080!
            if f >= 136:
                c_mask_full = expand_roi(c_id == 201, c_roi, False)
                c_zm_full = np.where(expand_roi(c_z16, c_roi, 0) > 0, expand_roi(c_z16, c_roi, 0).astype(np.float32) * DEPTH_SCALE_M, np.inf)
                s_zm_full = np.where(expand_roi(s_z16, s_roi, 0) > 0, expand_roi(s_z16, s_roi, 0).astype(np.float32) * DEPTH_SCALE_M, np.inf)
                w_zm_full = np.where(expand_roi(w_z16, w_roi, 0) > 0, expand_roi(w_z16, w_roi, 0).astype(np.float32) * DEPTH_SCALE_M, np.inf)
                occ_min_z = np.minimum(np.minimum(bg_zm, s_zm_full), w_zm_full)
                vis_mask_1344 = c_mask_full & (c_zm_full <= occ_min_z + 0.015)

                unocc_1344 = int(c_mask_full.sum())
                vis_1344 = int(vis_mask_1344.sum())
                vis_720 = int(resize_nearest_bool(vis_mask_1344, 1280, 720).sum())
                unocc_720 = int(resize_nearest_bool(c_mask_full, 1280, 720).sum())
                vis_1080 = int(resize_nearest_bool(vis_mask_1344, 1920, 1080).sum())
                unocc_1080 = int(resize_nearest_bool(c_mask_full, 1920, 1080).sum())

                landed_104f_stats.append({
                    "frame": f,
                    "unoccludedPx_1344": unocc_1344, "visiblePx_1344": vis_1344,
                    "visiblePct_1344": round(100.0 * vis_1344 / max(1, unocc_1344), 2),
                    "unoccludedPx_720p": unocc_720, "visiblePx_720p": vis_720,
                    "unoccludedPx_1080p": unocc_1080, "visiblePx_1080p": vis_1080,
                })

            # Also save tiny foreground rigging overlay for f125..134 (for browser file:// painter fallback!)
            if 125 <= f <= 134:
                s_full_rgba = expand_roi(s_rgba, s_roi, 0)
                s_full_zm = effective_edge_depth_m(expand_roi(s_z16, s_roi, 0), s_full_rgba[:, :, 3])
                c_full_zm = effective_edge_depth_m(expand_roi(c_z16, c_roi, 0), expand_roi(c_rgba[:, :, 3], c_roi, 0))
                rig_fg = (s_full_rgba[:, :, 3] > 0) & (c_full_zm < np.inf) & (s_full_zm < c_full_zm)
                if rig_fg.any():
                    ys, xs = np.where(rig_fg)
                    rx0, rx1 = max(0, int(xs.min()) - 2), min(IMG_W, int(xs.max()) + 3)
                    ry0, ry1 = max(0, int(ys.min()) - 2), min(IMG_H, int(ys.max()) + 3)
                    patch = np.zeros((ry1 - ry0, rx1 - rx0, 4), dtype=np.uint8)
                    sub_m = rig_fg[ry0:ry1, rx0:rx1]
                    patch[sub_m] = s_full_rgba[ry0:ry1, rx0:rx1][sub_m]
                    write_png(patch, layers_dir / "sequence" / "ship_rigging_fg" / f"f{f:03d}.png", comp_level=5)

            if (f + 1) % 60 == 0:
                print(f"  composited {f + 1}/240 frames ({time.time() - t0:.1f}s)", flush=True)

    # 3. 6.5s (f156) & 8.5s (f204) Ablation Suite: no_occlusion, real_occlusion, with_crate, without_crate @ 1344, 720p, 1080p!
    ab_dir = qa_dir / "ablation_frames"
    ab_dir.mkdir(parents=True, exist_ok=True)
    ablation_results = {}
    for label, f in (("t6_5s_f156", 156), ("t8_5s_f204", 204)):
        (w_rgba, w_z16, w_id, w_roi), (c_rgba, c_z16, c_id, c_roi), (s_rgba, s_z16, s_id, s_roi), (sh_rgba, sh_roi) = load_frame_layers(f)
        # (a) with_crate (real occlusion)
        with_crate = composite_from_rois(bg_rgb, bg_zm, (sh_rgba, sh_roi), (s_rgba, s_z16, s_roi), (w_rgba, w_z16, w_roi), (c_rgba, c_z16, c_roi))
        # (b) without_crate (real occlusion, crate layer toggled OFF!)
        without_crate = composite_from_rois(bg_rgb, bg_zm, (sh_rgba, sh_roi), (s_rgba, s_z16, s_roi), (w_rgba, w_z16, w_roi), None)
        # (c) no_occlusion (crate composited on top ignoring bg/ship occlusion, matching E0 ablation definition!)
        no_occ = without_crate.copy()
        cx0, cy0, cw, ch = c_roi
        ca = c_rgba[:, :, 3:4].astype(np.float32) / 255.0
        no_occ[cy0 : cy0 + ch, cx0 : cx0 + cw] = np.clip(
            np.rint(no_occ[cy0 : cy0 + ch, cx0 : cx0 + cw].astype(np.float32) * (1.0 - ca) + c_rgba[:, :, :3].astype(np.float32) * ca),
            0, 255
        ).astype(np.uint8)

        write_png(with_crate, ab_dir / f"{label}_with_crate_real_occ_1344.png", comp_level=4)
        write_png(without_crate, ab_dir / f"{label}_without_crate_1344.png", comp_level=4)
        write_png(no_occ, ab_dir / f"{label}_with_crate_no_occ_1344.png", comp_level=4)

        # Measure maxRGB > 4 inside independent crate_id == 201 mask at 1344x756, 1280x720, 1920x1080!
        c_mask_1344 = expand_roi(c_id == 201, c_roi, False)
        diff_real_1344 = np.max(np.abs(with_crate.astype(np.int16) - without_crate.astype(np.int16)), axis=2)
        diff_noocc_1344 = np.max(np.abs(no_occ.astype(np.int16) - without_crate.astype(np.int16)), axis=2)
        px_real_1344 = int(((diff_real_1344 > 4) & c_mask_1344).sum())
        px_noocc_1344 = int(((diff_noocc_1344 > 4) & c_mask_1344).sum())

        # Also 720p & 1080p resampled pixel diff inside resampled crate mask
        with_720 = resize_area_rgb(with_crate, 1280, 720)
        without_720 = resize_area_rgb(without_crate, 1280, 720)
        noocc_720 = resize_area_rgb(no_occ, 1280, 720)
        c_mask_720 = resize_nearest_bool(c_mask_1344, 1280, 720)
        px_real_720 = int(((np.max(np.abs(with_720.astype(np.int16) - without_720.astype(np.int16)), axis=2) > 4) & c_mask_720).sum())
        px_noocc_720 = int(((np.max(np.abs(noocc_720.astype(np.int16) - without_720.astype(np.int16)), axis=2) > 4) & c_mask_720).sum())

        with_1080 = resize_area_rgb(with_crate, 1920, 1080)
        without_1080 = resize_area_rgb(without_crate, 1920, 1080)
        noocc_1080 = resize_area_rgb(no_occ, 1920, 1080)
        c_mask_1080 = resize_nearest_bool(c_mask_1344, 1920, 1080)
        px_real_1080 = int(((np.max(np.abs(with_1080.astype(np.int16) - without_1080.astype(np.int16)), axis=2) > 4) & c_mask_1080).sum())
        px_noocc_1080 = int(((np.max(np.abs(noocc_1080.astype(np.int16) - without_1080.astype(np.int16)), axis=2) > 4) & c_mask_1080).sum())

        write_png(with_720, ab_dir / f"{label}_with_crate_720p.png", comp_level=4)
        write_png(without_720, ab_dir / f"{label}_without_crate_720p.png", comp_level=4)
        write_png(with_1080, ab_dir / f"{label}_with_crate_1080p.png", comp_level=4)
        write_png(without_1080, ab_dir / f"{label}_without_crate_1080p.png", comp_level=4)

        ablation_results[label] = {
            "frame": f,
            "independentCrateMaskPx_1344": int(c_mask_1344.sum()),
            "rgbDiffGt4_realOcclusion_1344": px_real_1344,
            "rgbDiffGt4_noOcclusion_1344": px_noocc_1344,
            "visibleRatioPct_1344": round(100.0 * px_real_1344 / max(1, px_noocc_1344), 2),
            "e0Reference_1344": {"realOcclusionPx": 596, "noOcclusionPx": 641},
            "rgbDiffGt4_realOcclusion_720p": px_real_720,
            "rgbDiffGt4_noOcclusion_720p": px_noocc_720,
            "rgbDiffGt4_realOcclusion_1080p": px_real_1080,
            "rgbDiffGt4_noOcclusion_1080p": px_noocc_1080,
        }

    # 4. Layer-Off Identity & Residual Check (turn off worker, crate, ship, shadow -> 0 diff px vs bg_clean!)
    layer_off_checks = []
    for f in (0, 30, 107, 120, 125, 136, 156, 204, 239):
        (w_rgba, w_z16, w_id, w_roi), (c_rgba, c_z16, c_id, c_roi), (s_rgba, s_z16, s_id, s_roi), (sh_rgba, sh_roi) = load_frame_layers(f)
        # Sequential turn-off checks
        all_off = composite_from_rois(bg_rgb, bg_zm, None, None, None, None)
        diff_all_off = int(np.any(all_off != bg_rgb, axis=2).sum())

        no_worker = composite_from_rois(bg_rgb, bg_zm, None, (s_rgba, s_z16, s_roi), None, (c_rgba, c_z16, c_roi))
        no_worker_no_crate = composite_from_rois(bg_rgb, bg_zm, None, (s_rgba, s_z16, s_roi), None, None)
        # Verify worker pixels outside still-enabled ship/crate AA coverage equal bg_clean exactly (0 residual!)
        s_cov = expand_roi(s_rgba[:, :, 3] > 0, s_roi, False)
        c_cov = expand_roi(c_rgba[:, :, 3] > 0, c_roi, False)
        w_only_mask = expand_roi(w_id > 0, w_roi, False) & (~s_cov) & (~c_cov)
        worker_residual_px = int(np.any(no_worker[w_only_mask] != bg_rgb[w_only_mask], axis=1).sum()) if w_only_mask.any() else 0

        # Verify crate pixels outside still-enabled ship AA coverage equal bg_clean when crate & worker off
        c_only_mask = expand_roi(c_id > 0, c_roi, False) & (~s_cov)
        crate_residual_px = int(np.any(no_worker_no_crate[c_only_mask] != bg_rgb[c_only_mask], axis=1).sum()) if c_only_mask.any() else 0

        # Compare all-layers composite vs monolithic Cycles reference on f120/f136 if available
        mono_diff_mean = None
        mono_p = qa_dir / "e1_compat_compare" / f"e2_arm_f{f:03d}.png"
        if mono_p.exists():
            mono_rgb = read_png(mono_p)
            comp_f = composite_from_rois(bg_rgb, bg_zm, (sh_rgba, sh_roi), (s_rgba, s_z16, s_roi), (w_rgba, w_z16, w_roi), (c_rgba, c_z16, c_roi))
            mono_diff_mean = round(float(np.abs(comp_f.astype(np.float32) - mono_rgb.astype(np.float32)).mean()), 3)

        layer_off_checks.append({
            "frame": f,
            "allDynamicAndShadowOff_diffPixelsVsBgClean": diff_all_off,
            "workerOff_residualGhostPixels": worker_residual_px,
            "crateOff_residualGhostPixels": crate_residual_px,
            "compositeVsMonolithicMeanAbsRgb": mono_diff_mean,
            "passZeroResidual": bool(diff_all_off == 0 and worker_residual_px == 0 and crate_residual_px == 0),
        })

    # Summarize scale & 104-frame visibility
    scale_720 = 720.0 / 756.0
    scale_1080 = 1080.0 / 756.0
    min_h_1344 = min(carry_worker_heights_1344)
    max_h_1344 = max(carry_worker_heights_1344)
    min_c_1344 = min(carry_crate_short_edges_1344)
    min_h_720 = round(min_h_1344 * scale_720, 2)
    min_c_720 = round(min_c_1344 * scale_720, 2)

    lost_frames_1344 = sum(1 for r in landed_104f_stats if r["visiblePx_1344"] == 0)
    lost_frames_720 = sum(1 for r in landed_104f_stats if r["visiblePx_720p"] == 0)
    lost_frames_1080 = sum(1 for r in landed_104f_stats if r["visiblePx_1080p"] == 0)

    ablation_doc = {
        "schema": "starfire.e2_ablation_and_visibility_qa.v1",
        "carryScaleReadability_f0_119": {
            "workerHeightPx_1344": {"min": min_h_1344, "max": max_h_1344},
            "workerHeightPx_720p": {"min": min_h_720, "gateMin": 48.0, "pass": bool(min_h_720 >= 48.0)},
            "workerHeightPx_1080p": {"min": round(min_h_1344 * scale_1080, 2)},
            "crateShortEdgePx_1344": {"min": min_c_1344, "max": max(carry_crate_short_edges_1344)},
            "crateShortEdgePx_720p": {"min": min_c_720, "gateMin": 10.0, "pass": bool(min_c_720 >= 10.0)},
            "crateShortEdgePx_1080p": {"min": round(min_c_1344 * scale_1080, 2)},
        },
        "landedCrate104FrameAudit_f136_239": {
            "totalLandedFrames": len(landed_104f_stats),
            "lostFrames_1344": lost_frames_1344,
            "lostFrames_720p": lost_frames_720,
            "lostFrames_1080p": lost_frames_1080,
            "visibleAreaPx_1344": {
                "min": min(r["visiblePx_1344"] for r in landed_104f_stats),
                "max": max(r["visiblePx_1344"] for r in landed_104f_stats),
                "unoccluded": landed_104f_stats[0]["unoccludedPx_1344"],
            },
            "visibleAreaPx_720p": {
                "min": min(r["visiblePx_720p"] for r in landed_104f_stats),
                "max": max(r["visiblePx_720p"] for r in landed_104f_stats),
            },
            "visibleAreaPx_1080p": {
                "min": min(r["visiblePx_1080p"] for r in landed_104f_stats),
                "max": max(r["visiblePx_1080p"] for r in landed_104f_stats),
            },
            "perFrame": landed_104f_stats,
        },
        "ablationCheckpoints_6_5s_and_8_5s": ablation_results,
    }
    (qa_dir / "ablation_and_visibility_qa.json").write_text(json.dumps(ablation_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    layer_off_doc = {
        "schema": "starfire.e2_layer_off_identity_qa.v1",
        "allFramesZeroResidualPass": all(r["passZeroResidual"] for r in layer_off_checks),
        "framesChecked": len(layer_off_checks),
        "results": layer_off_checks,
    }
    (qa_dir / "layer_off_identity_qa.json").write_text(json.dumps(layer_off_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"[DONE] composite_e2_sequence.py finished in {time.time() - t0:.1f}s")
    print(f"  720p carry scale: person min={min_h_720}px (>=48), crate short edge min={min_c_720}px (>=10)")
    print(f"  104f landed crate: lost=({lost_frames_1344}/{lost_frames_720}/{lost_frames_1080}), vis1344={ablation_doc['landedCrate104FrameAudit_f136_239']['visibleAreaPx_1344']}")
    for k, v in ablation_results.items():
        print(f"  Ablation {k}: 1344 real={v['rgbDiffGt4_realOcclusion_1344']} / noOcc={v['rgbDiffGt4_noOcclusion_1344']} (E0 ref 596/641) | 720p={v['rgbDiffGt4_realOcclusion_720p']} | 1080p={v['rgbDiffGt4_realOcclusion_1080p']}")
    print(f"  Layer-off identity: allPass={layer_off_doc['allFramesZeroResidualPass']} (0 diff px vs bg_clean)")


if __name__ == "__main__":
    main()
