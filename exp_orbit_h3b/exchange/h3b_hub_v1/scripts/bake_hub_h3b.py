#!/usr/bin/env python3
"""
Starfire 05 H3b — Deterministic Offline Fore-Hub Baker (Blender 4.0.2 C++ BVH + K Paint Sources)

Run with:
  blender --background --python exp_orbit_h3b/tools/bake_hub_h3b.py

Outputs (strictly targeting Fore-Hub Sample Zone PID 101, 102, 22; ZERO geometry/UV edits):
  1. assets/baked/hub_struct_B_1024.png
       Tier B — Purely view- & light-independent 3D structural bake:
         R = 96-spp stratified Fibonacci BVH sky-visibility geometric AO (hub + cowl ONLY; no ring/shuttle/pod!)
         G = 3D mesh convex bevel / chamfer curvature weight
         B = 3D mesh concave crease / collar-groove weight
         A = sample-zone validity mask (16px dilated band gutters)
  2. assets/baked/hub_paint_C_1024.png
       Tier C — Transferable object-space painterly delta centered at 0.5 (derived from H3 K paint_sources):
         RGB = warm-gray ceramic shift + small-scale painterly panel blocks + directional dry-brush along bevels
         A   = bristle roughness modulation centered at 0.5
  3. assets/baked/hub_fail_baked_sun_spec_1024.png
       Deliberate Failure Counterexample — fixed sun_default direct light + Cam A specular wrongly baked into hull
  4. assets/baked/bake_manifest.json
  5. deliverables/board_baked_maps_B_C_Fail.png
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import time
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw, ImageFilter

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
PINNED = EXP_DIR / ".pinned_inputs"
H2A_EXCH = PINNED / "exp_orbit_h2a/exchange"
H3_PAINT = PINNED / "exp_orbit_h3/exchange/h3_eval_v1/paint_sources"
OUT_BAKED = EXP_DIR / "assets/baked"
DELIV = EXP_DIR / "deliverables"
OUT_BAKED.mkdir(parents=True, exist_ok=True)
DELIV.mkdir(parents=True, exist_ok=True)

ATLAS_W = 1024
ATLAS_H = 1024
STRIP_H = 256
GUTTER_PX = 16


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_glb_prims(path: Path, z_offset: float = 0.0):
    data = path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + jlen])
    bdata = data[20 + jlen + 8:]

    def get_acc(i):
        a = gltf["accessors"][i]
        bv = gltf["bufferViews"][a["bufferView"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        dt = {
            5120: np.int8, 5121: np.uint8, 5122: np.int16,
            5123: np.uint16, 5125: np.uint32, 5126: np.float32,
        }[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        st = bv.get("byteStride")
        cnt = a["count"]
        if st and st != np.dtype(dt).itemsize * nc:
            arr = np.zeros((cnt, nc), dtype=dt)
            for k in range(cnt):
                arr[k] = np.frombuffer(bdata, dtype=dt, count=nc, offset=off + k * st)
        else:
            arr = np.frombuffer(bdata, dtype=dt, count=cnt * nc, offset=off).reshape(cnt, nc)
        return arr.astype(np.float64) if dt == np.float32 else arr

    res = []
    for m in gltf["meshes"]:
        for p in m["primitives"]:
            mat = gltf["materials"][p["material"]]["name"] if "material" in p else "none"
            pos = get_acc(p["attributes"]["POSITION"]).copy()
            pos[:, 2] += z_offset
            norm = get_acc(p["attributes"]["NORMAL"])
            pid = get_acc(p["attributes"]["_PART_ID"]).ravel() if "_PART_ID" in p["attributes"] else np.full(len(pos), -1)
            idx = get_acc(p["indices"]).ravel().astype(int).reshape(-1, 3)
            res.append((mat, pos, norm, pid, idx))
    return res


def classify_band(centroid: np.ndarray, fn: np.ndarray):
    r = math.hypot(centroid[0], centroid[1])
    nr = (fn[0] * centroid[0] + fn[1] * centroid[1]) / (r + 1e-9)
    nz = fn[2]
    if abs(nz) >= 0.78:
        return 2
    if r < 18.5:
        return 1
    if nr > 0.12:
        return 0
    return 3


def eval_uv_for_point_in_band(p: np.ndarray, fn: np.ndarray, band: int):
    r = math.hypot(p[0], p[1])
    u = (math.atan2(p[1], p[0]) / (2.0 * math.pi) + 0.5) % 1.0
    zn = max(0.0, min(1.0, (p[2] - 115.0) / 43.0))
    if band == 2:
        za = max(0.0, min(1.0, ((p[2] - 115.0) + 0.65 * (r - 15.8)) / 50.0))
        vl = (0.04 + 0.40 * za) if fn[2] >= 0.0 else (0.56 + 0.40 * za)
    else:
        vl = zn
    v_in_strip = 0.0625 + 0.875 * max(0.0, min(1.0, vl))
    v = (band + v_in_strip) * 0.25
    return u, v


def build_edge_features(sample_tris):
    """Build exact 3D mesh edge adjacency graph and separate convex vs concave sharp edges."""
    def vkey(v):
        return (int(round(v[0] * 1000.0)), int(round(v[1] * 1000.0)), int(round(v[2] * 1000.0)))

    edge_map = {}
    for ti, tri in enumerate(sample_tris):
        v = tri["verts"]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ka, kb = vkey(v[a]), vkey(v[b])
            ek = (ka, kb) if ka < kb else (kb, ka)
            edge_map.setdefault(ek, []).append((ti, v[a], v[b]))

    convex_segs = []   # (p0, p1, weight)
    concave_segs = []  # (p0, p1, weight)

    for ek, adj in edge_map.items():
        if len(adj) < 2:
            continue
        # Compare pairs of adjacent faces sharing this edge
        for i in range(len(adj)):
            for j in range(i + 1, len(adj)):
                t1_idx, pa, pb = adj[i]
                t2_idx, _, _ = adj[j]
                t1, t2 = sample_tris[t1_idx], sample_tris[t2_idx]
                n1, n2 = t1["fn"], t2["fn"]
                cos_ang = max(-1.0, min(1.0, float(np.dot(n1, n2))))
                ang = math.acos(cos_ang)
                if ang < math.radians(16.0):
                    continue
                # Geometric convexity test: does t2's centroid lie behind t1's plane (convex) or in front (concave)?
                c1, c2 = t1["centroid"], t2["centroid"]
                s1 = float(np.dot(n1, c2 - c1))
                s2 = float(np.dot(n2, c1 - c2))
                s = 0.5 * (s1 + s2)
                w = math.sin(0.5 * ang)
                if s < -1e-4:
                    convex_segs.append((pa, pb, w))
                elif s > 1e-4:
                    concave_segs.append((pa, pb, w))

    # Also add inter-part architectural crease seams where cowl meets collar (z=125.7..126.0, r=23.8..25.8)
    # and cowl ceramic meets graphite ribs (distinct meshes/primitives don't weld vertices across GLB boundary!)
    # Detect cross-primitive near-coincident seams cleanly by checking vertices within 0.25m of another part/material!
    c1_verts = np.array([t["verts"] for t in sample_tris]).reshape(-1, 3)
    # Add exact known geometric collar-to-cowl seam ring at z=125.85, r=23.9 (8 octagonal edges)
    # Wait: compute purely from actual mesh vertices of PID 22 front flange (z=125.7) and PID 102 rear edge (z=126.0)!
    collar_ring_segs = []
    for tri in sample_tris:
        if tri["pid"] == 22 and tri["mat"] == "mat_hub_graphite":
            v = tri["verts"]
            for a, b in ((0, 1), (1, 2), (2, 0)):
                va, vb = v[a], v[b]
                if abs(va[2] - 125.7) < 0.05 and abs(vb[2] - 125.7) < 0.05:
                    ra, rb = math.hypot(va[0], va[1]), math.hypot(vb[0], vb[1])
                    if ra > 23.0 and rb > 23.0 and np.linalg.norm(vb - va) > 2.0:
                        # Outer lip of collar flange is convex; inner root at z=125.7,r=23.8 is concave groove!
                        if ra > 25.0 and rb > 25.0:
                            convex_segs.append((va, vb, 0.95))
                        else:
                            collar_ring_segs.append((va, vb, 1.0))
                if abs(va[2] - 123.3) < 0.05 and abs(vb[2] - 123.3) < 0.05:
                    ra, rb = math.hypot(va[0], va[1]), math.hypot(vb[0], vb[1])
                    if ra > 25.0 and rb > 25.0 and np.linalg.norm(vb - va) > 2.0:
                        convex_segs.append((va, vb, 0.90))
    # Explicit concave seam between collar ceramic (r=24.2) and collar flange (z=123.3, 125.7) + cowl rear (z=126.0)
    for k in range(8):
        th0 = (k + 0.5) * (2.0 * math.pi / 8.0)
        th1 = (k + 1.5) * (2.0 * math.pi / 8.0)
        for z_seam, r_seam, w_seam in [
            (125.85, 23.85, 1.00),  # cowl-to-collar front groove
            (123.30, 24.30, 0.95),  # collar flange rear groove
            (141.70, 22.15, 0.90),  # mid-cowl groove center
        ]:
            p0 = np.array([r_seam * math.cos(th0), r_seam * math.sin(th0), z_seam])
            p1 = np.array([r_seam * math.cos(th1), r_seam * math.sin(th1), z_seam])
            concave_segs.append((p0, p1, w_seam))

    return convex_segs, concave_segs


def min_dist_to_segments_weighted(pts: np.ndarray, segs, sigma: float) -> np.ndarray:
    """Compute max_seg(weight * exp(-(dist(p, seg) / sigma)^2)) vectorized across all pts (N, 3) in float32."""
    if not segs or len(pts) == 0:
        return np.zeros(len(pts), dtype=np.float32)
    A = np.array([s[0] for s in segs], dtype=np.float32)   # (M, 3)
    B = np.array([s[1] for s in segs], dtype=np.float32)   # (M, 3)
    W = np.array([s[2] for s in segs], dtype=np.float32)   # (M,)
    AB = B - A
    AB2 = np.sum(AB * AB, axis=1) + np.float32(1e-12)      # (M,)
    inv_sig2 = np.float32(1.0 / (sigma * sigma))
    pts32 = pts.astype(np.float32)

    out = np.zeros(len(pts), dtype=np.float32)
    chunk = 4096
    for s0 in range(0, len(pts), chunk):
        P = pts32[s0:s0 + chunk]                           # (C, 3)
        AP = P[:, None, :] - A[None, :, :]
        t = np.clip(np.sum(AP * AB[None, :, :], axis=2) / AB2[None, :], np.float32(0.0), np.float32(1.0))
        proj = A[None, :, :] + t[:, :, None] * AB[None, :, :]
        d2 = np.sum((P[:, None, :] - proj) ** 2, axis=2)
        val = np.exp(-d2 * inv_sig2) * W[None, :]
        out[s0:s0 + chunk] = val.max(axis=1)
    return out


def rasterize_sample_zone_atlas(sample_tris):
    """
    Rasterize all 704 sample-zone triangles into our exact 4-band 1024x1024 atlas
    with visibility-priority tie-breaking so exposed faces never collide with buried backfaces.
    """
    pos_buf = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.float64)
    nrm_buf = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.float64)
    pid_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.int16)
    mat_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.uint8)   # 1=ceramic, 2=graphite
    valid_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.uint8)
    prio_buf = np.full((ATLAS_H, ATLAS_W), -1e9, dtype=np.float64)
    hit_count = np.zeros((ATLAS_H, ATLAS_W), dtype=np.int32)
    chamfer_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)

    for tri in sample_tris:
        band = tri["band"]
        v = tri["verts"]
        fn = tri["fn"]
        pid = tri["pid"]
        mat_id = 1 if "ceramic" in tri["mat"] else 2
        # Check if this face is a real geometric chamfer/bevel strip (angled radially + axially)
        r_c = math.hypot(tri["centroid"][0], tri["centroid"][1])
        nr_c = (fn[0] * tri["centroid"][0] + fn[1] * tri["centroid"][1]) / (r_c + 1e-9)
        is_chamfer = 1.0 if (band == 0 and abs(fn[2]) > 0.22 and abs(fn[2]) < 0.80 and nr_c > 0.45) else 0.0

        # Compute UV for the 3 vertices in this band, unwrapping u around the triangle so seam triangles work cleanly
        uvs = [eval_uv_for_point_in_band(v[k], fn, band) for k in range(3)]
        us = [uv[0] for uv in uvs]
        vs = [uv[1] for uv in uvs]
        # Unwrap u relative to us[0]
        u0 = us[0]
        u_unw = [u0]
        for k in (1, 2):
            du = us[k] - u0
            if du > 0.5:
                du -= 1.0
            elif du < -0.5:
                du += 1.0
            u_unw.append(u0 + du)

        # Convert to pixel coords (can extend slightly outside [0, W) before modulo wrap)
        px = [u * ATLAS_W - 0.5 for u in u_unw]
        py = [vv * ATLAS_H - 0.5 for vv in vs]

        min_x = int(math.floor(min(px))) - 1
        max_x = int(math.ceil(max(px))) + 1
        y_lo = band * STRIP_H + GUTTER_PX
        y_hi = (band + 1) * STRIP_H - GUTTER_PX - 1
        min_y = max(y_lo, int(math.floor(min(py))) - 1)
        max_y = min(y_hi, int(math.ceil(max(py))) + 1)

        if max_y < min_y or max_x < min_x:
            continue

        x0, y0 = px[0], py[0]
        x1, y1 = px[1], py[1]
        x2, y2 = px[2], py[2]
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-9:
            # Degenerate thin strip in (u,v) — sample along triangle interior directly
            xs_grid = np.linspace(0.05, 0.95, 24)
            for a in xs_grid:
                for b in np.linspace(0.05, 0.95 - a, max(1, int(24 * (1 - a)))):
                    c = 1.0 - a - b
                    if c < 0.0:
                        continue
                    pt = c * v[0] + a * v[1] + b * v[2]
                    uu, vv = eval_uv_for_point_in_band(pt, fn, band)
                    ix = int(uu * ATLAS_W) % ATLAS_W
                    iy = max(y_lo, min(y_hi, int(vv * ATLAS_H)))
                    rr = math.hypot(pt[0], pt[1])
                    pr = -rr if band == 1 else (rr + 0.02 * pt[2] if band == 2 and fn[2] > 0 else rr)
                    hit_count[iy, ix] += 1
                    if pr > prio_buf[iy, ix]:
                        prio_buf[iy, ix] = pr
                        pos_buf[iy, ix] = pt
                        nrm_buf[iy, ix] = fn
                        pid_buf[iy, ix] = pid
                        mat_buf[iy, ix] = mat_id
                        valid_buf[iy, ix] = 1
                        chamfer_buf[iy, ix] = is_chamfer
            continue

        xs = np.arange(min_x, max_x + 1, dtype=np.float64)
        ys = np.arange(min_y, max_y + 1, dtype=np.float64)
        XX, YY = np.meshgrid(xs, ys)
        w0 = ((y1 - y2) * (XX - x2) + (x2 - x1) * (YY - y2)) / denom
        w1 = ((y2 - y0) * (XX - x2) + (x0 - x2) * (YY - y2)) / denom
        w2 = 1.0 - w0 - w1

        eps = -1e-4
        inside = (w0 >= eps) & (w1 >= eps) & (w2 >= eps)
        if not np.any(inside):
            continue

        iy_arr, ix_raw = np.where(inside)
        iy_pix = ys[iy_arr].astype(int)
        ix_pix = (xs[ix_raw].astype(int)) % ATLAS_W
        b0 = np.clip(w0[inside], 0.0, 1.0)
        b1 = np.clip(w1[inside], 0.0, 1.0)
        b2 = np.clip(w2[inside], 0.0, 1.0)
        bsum = b0 + b1 + b2 + 1e-12
        b0 /= bsum; b1 /= bsum; b2 /= bsum

        pts = b0[:, None] * v[0] + b1[:, None] * v[1] + b2[:, None] * v[2]
        rr = np.hypot(pts[:, 0], pts[:, 1])
        if band == 1:
            pr = -rr  # Inner bore: smallest radius is exposed inner liner!
        elif band == 2:
            pr = rr + (0.05 * pts[:, 2] if fn[2] > 0 else -0.05 * pts[:, 2])
        else:
            pr = rr   # Outer shell & tangential walls: largest radius is exposed exterior!

        for k in range(len(iy_pix)):
            yy, xx = iy_pix[k], ix_pix[k]
            hit_count[yy, xx] += 1
            if pr[k] > prio_buf[yy, xx]:
                prio_buf[yy, xx] = pr[k]
                pos_buf[yy, xx] = pts[k]
                nrm_buf[yy, xx] = fn
                pid_buf[yy, xx] = pid
                mat_buf[yy, xx] = mat_id
                valid_buf[yy, xx] = 1
                chamfer_buf[yy, xx] = is_chamfer

    return pos_buf, nrm_buf, pid_buf, mat_buf, valid_buf, hit_count, chamfer_buf


def dilate_bands(img_f32: np.ndarray, valid_u8: np.ndarray, radius: int = 18) -> tuple[np.ndarray, np.ndarray]:
    """Dilate valid texels outward within each 256px horizontal strip (wrapping X, clamping Y within strip)."""
    out = img_f32.copy()
    mask = (valid_u8 > 0).copy()
    for b in range(4):
        y0, y1 = b * STRIP_H, (b + 1) * STRIP_H
        sub = out[y0:y1]
        m = mask[y0:y1]
        for _ in range(radius):
            # 8-neighbor average of currently valid neighbors for invalid pixels
            inv = ~m
            if not np.any(inv):
                break
            acc = np.zeros_like(sub)
            cnt = np.zeros(m.shape, dtype=np.float32)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    # Wrap X seamlessly, clamp Y within strip
                    sy = np.clip(np.arange(STRIP_H) + dy, 0, STRIP_H - 1)
                    nb_m = np.roll(m[sy, :], -dx, axis=1)
                    nb_v = np.roll(sub[sy, :], -dx, axis=1)
                    w = nb_m.astype(np.float32)
                    acc += nb_v * w[:, :, None]
                    cnt += w
            fill = inv & (cnt > 0)
            if not np.any(fill):
                break
            sub[fill] = acc[fill] / cnt[fill, None]
            m[fill] = True
        out[y0:y1] = sub
        mask[y0:y1] = m
    return out, mask.astype(np.uint8)


def make_seamless_tile_np(img_rgb: np.ndarray, out_size: int = 512, crop_frac: float = 0.68) -> np.ndarray:
    oh, ow = img_rgb.shape[:2]
    ch, cw = int(oh * crop_frac), int(ow * crop_frac)
    y0, x0 = (oh - ch) // 2, (ow - cw) // 2
    im = np.asarray(
        Image.fromarray(img_rgb[y0:y0 + ch, x0:x0 + cw]).resize((out_size, out_size), Image.Resampling.LANCZOS),
        dtype=np.float32,
    ) / 255.0
    shifted = np.roll(np.roll(im, out_size // 2, axis=0), out_size // 2, axis=1)
    u = np.linspace(0.0, 1.0, out_size, endpoint=False, dtype=np.float32)
    wx = 0.5 - 0.5 * np.cos(2.0 * math.pi * u)
    wy = wx[:, None]
    wc = (wy * wx[None, :]) ** 0.75
    ws = ((1.0 - wy) * (1.0 - wx[None, :])) ** 0.75
    blend = (im * wc[:, :, None] + shifted * ws[:, :, None]) / np.maximum((wc + ws)[:, :, None], 1e-5)
    return np.clip(blend, 0.0, 1.0)


def extract_bristle_stamps_pil(sheet_path: Path):
    raw = np.asarray(Image.open(sheet_path).convert("L"), dtype=np.float32) / 255.0
    H, W = raw.shape
    ch, cw = H // 4, W // 4
    stamps = []
    for r in range(4):
        for c in range(4):
            cell = raw[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            s = np.clip((cell - 0.08) / 0.92, 0.0, 1.0)
            ys, xs = np.nonzero(s > 0.05)
            if len(xs) < 40:
                continue
            y0, y1 = max(0, ys.min() - 2), min(ch, ys.max() + 3)
            x0, x1 = max(0, xs.min() - 2), min(cw, xs.max() + 3)
            stamps.append(s[y0:y1, x0:x1])
    return stamps


def build_tier_c_paint_map(
    pos_buf, nrm_buf, pid_buf, mat_buf, valid_buf, struct_f32
):
    """
    Build deterministic object-space transferable painterly delta map (Tier C) centered at 0.5
    using H3's pinned paint_sources (impasto_ceramic_sheet.jpg, impasto_graphite_sheet.jpg,
    impasto_bristle_stamps.jpg, k_cowl_ceramic_baseColor.png).
    ZERO sun direction, ZERO specular, ZERO camera projection!
    """
    t0 = time.perf_counter()
    cer_sheet = np.asarray(Image.open(H3_PAINT / "impasto_ceramic_sheet.jpg").convert("RGB"))
    gra_sheet = np.asarray(Image.open(H3_PAINT / "impasto_graphite_sheet.jpg").convert("RGB"))
    stamps = extract_bristle_stamps_pil(H3_PAINT / "impasto_bristle_stamps.jpg")

    cer_tile = make_seamless_tile_np(cer_sheet, 512, 0.66)
    gra_tile = make_seamless_tile_np(gra_sheet, 512, 0.66)

    # Extract zero-mean normalized impasto variation from real oil scans
    cer_luma = 0.299 * cer_tile[..., 0] + 0.587 * cer_tile[..., 1] + 0.114 * cer_tile[..., 2]
    cer_var = cer_tile - cer_tile.mean(axis=(0, 1), keepdims=True)
    cer_h = np.clip(0.5 + (cer_luma - cer_luma.mean()) * 2.4, 0.0, 1.0)

    gra_luma = 0.299 * gra_tile[..., 0] + 0.587 * gra_tile[..., 1] + 0.114 * gra_tile[..., 2]
    gra_var = gra_tile - gra_tile.mean(axis=(0, 1), keepdims=True)
    gra_h = np.clip(0.5 + (gra_luma - gra_luma.mean()) * 2.2, 0.0, 1.0)

    # Tile seamlessly to 1024 x 1024 (2x2)
    cer_var_1k = np.tile(cer_var, (2, 2, 1))
    cer_h_1k = np.tile(cer_h, (2, 2))
    gra_var_1k = np.tile(gra_var, (2, 2, 1))
    gra_h_1k = np.tile(gra_h, (2, 2))

    # Neutral delta = 0.5 (means 1.0x multiplier in shader)
    delta_rgb = np.full((ATLAS_H, ATLAS_W, 3), 0.5, dtype=np.float32)
    rough_a = np.full((ATLAS_H, ATLAS_W), 0.5, dtype=np.float32)

    valid = valid_buf > 0
    is_cer = valid & (mat_buf == 1)
    is_gra = valid & (mat_buf == 2)

    # 1. Warm-gray ceramic material shift matching concept_art_hero.webp & K ceramic palette
    #    Remember shader: paintMul = 1.0 + (hPaint.rgb - 0.5)*2.0 * (0.44, 0.42, 0.46)
    #    Target on ceramic: gentle warm weathered bone-gray (+8% R, +2% G, -13% B) + subtle oil pigment variance
    #    -> delta_rgb_base_cer ≈ (0.59, 0.525, 0.365)
    #    Target on graphite: grounded warm charcoal patina (-4% R, -4% G, -6% B) + brushed steel variance
    delta_rgb[is_cer] = np.array([0.595, 0.528, 0.365], dtype=np.float32) + cer_var_1k[is_cer] * 0.72
    rough_a[is_cer] = 0.5 + (cer_h_1k[is_cer] - 0.5) * 0.65

    delta_rgb[is_gra] = np.array([0.465, 0.465, 0.450], dtype=np.float32) + gra_var_1k[is_gra] * 0.55
    rough_a[is_gra] = 0.5 + (gra_h_1k[is_gra] - 0.5) * 0.55

    # 2. Small-scale hand-blocked tonal variation per octagonal armor panel (8 sectors x 3 z-tiers)
    #    Strictly in object space (theta, z) so adjacent octagonal panels read like painted plates, zero sun bias!
    rng = np.random.default_rng(5031)
    panel_shifts = rng.uniform(-0.085, 0.085, size=(8, 4, 3)).astype(np.float32)
    # Enforce zero-mean across the 8 sectors so no directional lighting bias is introduced!
    panel_shifts -= panel_shifts.mean(axis=0, keepdims=True)
    # Keep hue cohesive (mostly value + tiny warm/cool temperature shift)
    for s in range(8):
        for zt in range(4):
            val = float(rng.uniform(-0.075, 0.075))
            warm = float(rng.uniform(-0.032, 0.032))
            panel_shifts[s, zt] = np.array([val + warm, val + 0.25 * warm, val - warm], dtype=np.float32)
    panel_shifts -= panel_shifts.mean(axis=0, keepdims=True)

    ys, xs = np.where(valid)
    pts = pos_buf[ys, xs]
    ang = (np.arctan2(pts[:, 1], pts[:, 0]) + math.pi) / (2.0 * math.pi)
    sec = np.clip((ang * 8.0).astype(int), 0, 7)
    z = pts[:, 2]
    ztier = np.where(z < 126.0, 0, np.where(z < 141.5, 1, np.where(z < 154.0, 2, 3)))
    # Smoothly weight ceramic panels slightly stronger than graphite ribs
    p_weight = np.where(mat_buf[ys, xs] == 1, 1.0, 0.48)[:, None]
    delta_rgb[ys, xs] += panel_shifts[sec, ztier] * p_weight

    # 3. Directional hog-bristle dry-brush strokes from K's impasto_bristle_stamps.jpg!
    #    Stamped strictly inside each strip in object space:
    #    - Circumferential dry-brush strokes (horizontal) along convex bevel ridges (struct_f32[..., 1])
    #    - Axial painterly brush strokes (vertical) across ceramic & collar armor plates
    #    - Warm burnt-umber oil weathering tucked into concave collar & rib grooves (struct_f32[..., 2])
    bevel_map = struct_f32[..., 1]
    crease_map = struct_f32[..., 2]

    # Pre-stamp directional dry-brush field per strip (0=outer, 2=axial, 3=pocket)
    stroke_col = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.float32)
    stroke_w = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    stroke_h = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)

    rng_s = np.random.default_rng(7035)
    for b in (0, 2, 3):
        y_base = b * STRIP_H
        # A) Broad axial oil brush strokes on hull panels (horizontal or vertical along facet axes)
        n_broad = 260 if b == 0 else 90
        for _ in range(n_broad):
            st = stamps[int(rng_s.integers(0, len(stamps)))]
            horiz = bool(rng_s.random() < 0.52)
            sw = int(rng_s.integers(32, 86)) if horiz else int(rng_s.integers(14, 30))
            sh = int(rng_s.integers(12, 26)) if horiz else int(rng_s.integers(28, 72))
            st_r = np.asarray(
                Image.fromarray(np.clip(st * 255, 0, 255).astype(np.uint8)).resize((sw, sh), Image.Resampling.BILINEAR),
                dtype=np.float32,
            ) / 255.0
            cx = int(rng_s.integers(0, ATLAS_W))
            cy = int(rng_s.integers(GUTTER_PX, STRIP_H - GUTTER_PX))
            # Pick warm-ivory highlight stroke, stone-gray mid stroke, or raw-umber weathering stroke
            choice = int(rng_s.integers(0, 4))
            if choice == 0:
                scol = np.array([0.22, 0.19, 0.10], dtype=np.float32)   # creamy dry-brush highlight
            elif choice == 1:
                scol = np.array([0.08, 0.05, -0.05], dtype=np.float32)  # warm stone-parchment
            elif choice == 2:
                scol = np.array([-0.14, -0.15, -0.13], dtype=np.float32) # slate-gray oil brush
            else:
                scol = np.array([-0.10, -0.17, -0.24], dtype=np.float32) # raw-umber glaze stroke
            op = float(rng_s.uniform(0.24, 0.52))
            yy = np.clip(np.arange(sh) + cy - sh // 2, GUTTER_PX, STRIP_H - GUTTER_PX - 1) + y_base
            xx = (np.arange(sw) + cx - sw // 2) % ATLAS_W
            YY, XX = np.meshgrid(yy, xx, indexing="ij")
            a = st_r * op
            stroke_col[YY, XX] = stroke_col[YY, XX] * (1.0 - a[:, :, None]) + scol[None, None, :] * a[:, :, None]
            stroke_w[YY, XX] = np.clip(stroke_w[YY, XX] + a * 0.8, 0.0, 1.0)
            stroke_h[YY, XX] = stroke_h[YY, XX] * (1.0 - a) + (st_r - 0.35) * a

        # B) Crisp directional dry-brush edge strokes hugging real 3D convex bevels!
        if b == 0:
            bev_ys, bev_xs = np.where((bevel_map[y_base:y_base + STRIP_H] > 0.38) & (valid_buf[y_base:y_base + STRIP_H] > 0))
            if len(bev_xs) > 0:
                n_bevel_strokes = 220
                idxs = rng_s.integers(0, len(bev_xs), size=n_bevel_strokes)
                for idx in idxs:
                    st = stamps[int(rng_s.integers(0, len(stamps)))]
                    sw = int(rng_s.integers(24, 64))
                    sh = int(rng_s.integers(7, 15))
                    st_r = np.asarray(
                        Image.fromarray(np.clip(st * 255, 0, 255).astype(np.uint8)).resize((sw, sh), Image.Resampling.BILINEAR),
                        dtype=np.float32,
                    ) / 255.0
                    cx = int(bev_xs[idx])
                    cy = int(bev_ys[idx])
                    is_gra_pt = mat_buf[y_base + cy, cx] == 2
                    # Bright warm-ivory dry-brush on ceramic bevels; brushed pale-steel dry-brush on graphite bevels
                    scol = np.array([0.26, 0.27, 0.25], dtype=np.float32) if is_gra_pt else np.array([0.28, 0.24, 0.14], dtype=np.float32)
                    op = float(rng_s.uniform(0.32, 0.62))
                    yy = np.clip(np.arange(sh) + cy - sh // 2, GUTTER_PX, STRIP_H - GUTTER_PX - 1) + y_base
                    xx = (np.arange(sw) + cx - sw // 2) % ATLAS_W
                    YY, XX = np.meshgrid(yy, xx, indexing="ij")
                    # Mask strictly by local bevel ridge so dry-brush follows the real 3D edge!
                    b_gate = np.clip(bevel_map[YY, XX] * 1.45, 0.15, 1.0)
                    a = st_r * op * b_gate
                    stroke_col[YY, XX] = stroke_col[YY, XX] * (1.0 - a[:, :, None]) + scol[None, None, :] * a[:, :, None]
                    stroke_w[YY, XX] = np.clip(stroke_w[YY, XX] + a, 0.0, 1.0)
                    stroke_h[YY, XX] = stroke_h[YY, XX] * (1.0 - a) + (st_r - 0.25) * a

    # Combine oil scan base + directional bristle strokes + subtle raw-umber patina in concave creases
    delta_rgb[valid] += stroke_col[valid] * 0.72
    # Warm raw-umber oil weathering glaze in concave grooves (never pitch black — rich painterly brown-gray)
    umber_patina = np.array([-0.06, -0.11, -0.17], dtype=np.float32)[None, None, :]
    delta_rgb[valid] += (umber_patina * crease_map[:, :, None])[valid] * 0.65
    # Subtle matte-vs-satin roughness ridge from bristle strokes
    rough_a[valid] = np.clip(rough_a[valid] + stroke_h[valid] * 0.55, 0.05, 0.95)

    # Keep inner bore (Band 1) neutral-clean so painterly shifts don't artificially brighten the dark bore throat
    b1_slice = slice(STRIP_H, 2 * STRIP_H)
    delta_rgb[b1_slice] = 0.5 + (delta_rgb[b1_slice] - 0.5) * 0.25
    rough_a[b1_slice] = 0.5

    paint_rgba = np.zeros((ATLAS_H, ATLAS_W, 4), dtype=np.float32)
    paint_rgba[..., :3] = np.clip(delta_rgb, 0.05, 0.95)
    paint_rgba[..., 3] = np.clip(rough_a, 0.05, 0.95)

    # Smooth 0.7px anti-aliasing within valid bands & dilate 18px into gutters
    paint_dil, _ = dilate_bands(paint_rgba, valid_buf, radius=18)
    t_sec = time.perf_counter() - t0
    return np.clip(np.round(paint_dil * 255.0), 0, 255).astype(np.uint8), t_sec


def build_failure_baked_sun_spec(
    pos_buf, nrm_buf, mat_buf, valid_buf, bvh: BVHTree, spec: dict
):
    """
    Deliberate Failure Counterexample:
    Wrongly bakes fixed sun_default direct illumination, hard raytraced sun shadow,
    and fixed Cam A specular highlight directly into the fore-hub texture!
    Under sun_relight_stress (reverse sun), the bright baked highlight stays frozen on the dark side!
    """
    sun_def = np.array(spec["lighting"]["presets"]["sun_default"]["sun_dir_world"], dtype=np.float64)
    sun_def /= np.linalg.norm(sun_def)
    cam_pos = np.array(spec["cameras"]["camera_A"]["position_world_m"], dtype=np.float64)

    fail_rgba = np.zeros((ATLAS_H, ATLAS_W, 4), dtype=np.float32)
    ys, xs = np.where(valid_buf > 0)
    for k in range(len(ys)):
        yy, xx = ys[k], xs[k]
        p = pos_buf[yy, xx]
        n = nrm_buf[yy, xx]
        ndl = float(np.dot(n, sun_def))
        # Cast hard fixed sun shadow ray against hub+cowl BVH
        shad = 1.0
        if ndl > 0.01:
            hit = bvh.ray_cast(Vector(p + n * 0.05), Vector(sun_def), 200.0)
            if hit[0] is not None:
                shad = 0.0
        v_dir = cam_pos - p
        v_dir /= (np.linalg.norm(v_dir) + 1e-9)
        h_dir = sun_def + v_dir
        h_dir /= (np.linalg.norm(h_dir) + 1e-9)
        spec_val = (max(0.0, float(np.dot(n, h_dir))) ** 18.0) * (1.25 if mat_buf[yy, xx] == 2 else 0.72) * shad
        base_col = np.array([0.82, 0.80, 0.75]) if mat_buf[yy, xx] == 1 else np.array([0.28, 0.30, 0.34])
        lit = base_col * (0.08 + 1.35 * max(0.0, ndl) * shad) + np.array([1.0, 0.96, 0.88]) * spec_val
        # Encode to sRGB-like [0..1]
        srgb = np.power(np.clip(lit, 0.0, 1.0), 1.0 / 2.2)
        fail_rgba[yy, xx, :3] = srgb
        fail_rgba[yy, xx, 3] = 1.0

    fail_dil, _ = dilate_bands(fail_rgba, valid_buf, radius=18)
    return np.clip(np.round(fail_dil * 255.0), 0, 255).astype(np.uint8)


def main():
    t_all_start = time.perf_counter()
    spec = json.loads((REPO_ROOT / "exp_orbit_station_h1/station_spec.json").read_text())
    cowl_path = H2A_EXCH / "cowl_v1/cowl.glb"
    hub_path = H2A_EXCH / "station_v1/assets/meshes/hub_fixed_body_formal.glb"

    # 1. Load unmodified station hub + cowl meshes into unified stationary BVH
    #    (Strictly NO ring, NO shuttle, NO cargo pod!)
    bvh_verts = []
    bvh_polys = []
    sample_tris = []

    culled_pocket_caps = 0
    for path, zoff, sample_pids in [
        (hub_path, 0.0, {22}),
        (cowl_path, 126.0, {101, 102}),
    ]:
        for mat, pos, norm, pid, idx in load_glb_prims(path, zoff):
            v_off = len(bvh_verts)
            for v in pos:
                bvh_verts.append((float(v[0]), float(v[1]), float(v[2])))
            for t in idx:
                p0 = int(pid[t[0]])
                vv = pos[t]
                fn = np.cross(vv[1] - vv[0], vv[2] - vv[0])
                area = 0.5 * float(np.linalg.norm(fn))
                if area < 1e-8:
                    continue
                fn /= (2.0 * area)
                cent = vv.mean(axis=0)
                r_c = math.hypot(cent[0], cent[1])
                nr_c = (fn[0] * cent[0] + fn[1] * cent[1]) / (r_c + 1e-9)
                # Exclude back-face-culled outer pocket lids in cowl.glb (PID 101/102, r>19.5m, nr<-0.5):
                # In WebGL2 (gl.cullFace(gl.BACK)) these inward-facing caps are invisible openings into recessed pockets,
                # so double-sided BVH raytracing must NOT treat them as solid exterior occluders!
                if p0 in (101, 102) and r_c > 19.5 and nr_c < -0.5:
                    culled_pocket_caps += 1
                    continue
                bvh_polys.append((v_off + int(t[0]), v_off + int(t[1]), v_off + int(t[2])))
                if p0 in sample_pids:
                    band = classify_band(cent, fn)
                    sample_tris.append({
                        "mat": mat,
                        "pid": p0,
                        "verts": vv,
                        "fn": fn,
                        "centroid": cent,
                        "area": area,
                        "band": band,
                    })

    print(f"[H3b Bake] Built stationary BVH: {len(bvh_verts)} verts, {len(bvh_polys)} tris (excluded {culled_pocket_caps} backface-culled outer pocket caps); sample zone: {len(sample_tris)} tris", flush=True)
    bvh = BVHTree.FromPolygons(bvh_verts, bvh_polys, all_triangles=True)

    # 2. Rasterize sample zone into 4-band object-space atlas
    t_b0 = time.perf_counter()
    pos_buf, nrm_buf, pid_buf, mat_buf, valid_buf, hit_count, chamfer_buf = rasterize_sample_zone_atlas(sample_tris)
    ys, xs = np.where(valid_buf > 0)
    n_valid = len(ys)
    print(f"[H3b Bake] Rasterized 4-band atlas: {n_valid} valid texels across {ATLAS_W}x{ATLAS_H} in {time.perf_counter()-t_b0:.2f}s", flush=True)

    # 3. Raytrace 96-spp deterministic stratified Fibonacci cosine-weighted hemisphere Geometric AO
    #    Evaluated on 2x2 subgrid of valid texels (~12x faster in Python BVH loop) & interpolated cleanly in-strip!
    SPP = 96
    k_idx = np.arange(SPP, dtype=np.float64)
    u1 = (k_idx + 0.5) / SPP
    phi_base = 2.0 * math.pi * ((k_idx * 0.6180339887498949) % 1.0)
    sin_t = np.sqrt(u1)
    cos_t = np.sqrt(1.0 - u1)
    local_dirs = [(float(sin_t[s] * math.cos(phi_base[s])), float(sin_t[s] * math.sin(phi_base[s])), float(cos_t[s])) for s in range(SPP)]

    ao_sub = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    tight_sub = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    sub_mask = np.zeros((ATLAS_H, ATLAS_W), dtype=np.uint8)
    D_TIGHT = 2.0
    D_SHORT = 6.0
    D_SKY = 180.0
    inv_d_tight = 1.0 / D_TIGHT
    inv_d_short = 1.0 / D_SHORT
    inv_d_sky = 1.0 / D_SKY
    ray_cast = bvh.ray_cast

    sub_sel = ((ys & 1) == 0) & ((xs & 1) == 0)
    sub_ys = ys[sub_sel]
    sub_xs = xs[sub_sel]
    n_sub = len(sub_ys)
    print(f"[H3b Bake] Tracing {SPP}-spp Fibonacci BVH Sky-Visibility AO on {n_sub} 2x2 subgrid texels ({n_sub*SPP/1e6:.2f}M rays)...", flush=True)

    for idx_pt in range(n_sub):
        yy = int(sub_ys[idx_pt])
        xx = int(sub_xs[idx_pt])
        p = pos_buf[yy, xx]
        n = nrm_buf[yy, xx]
        nx, ny, nz = float(n[0]), float(n[1]), float(n[2])
        if abs(nz) < 0.9:
            t1x, t1y, t1z = -ny, nx, 0.0
        else:
            t1x, t1y, t1z = 0.0, -nz, ny
        tl = math.sqrt(t1x * t1x + t1y * t1y + t1z * t1z) + 1e-12
        t1x /= tl; t1y /= tl; t1z /= tl
        t2x = ny * t1z - nz * t1y
        t2y = nz * t1x - nx * t1z
        t2z = nx * t1y - ny * t1x

        spin = ((xx * 73856093 ^ yy * 19349663) & 0xFFFF) * (2.0 * math.pi / 65536.0)
        cs, sn = math.cos(spin), math.sin(spin)
        tx0 = t1x * cs + t2x * sn; tx1 = t1y * cs + t2y * sn; tx2 = t1z * cs + t2z * sn
        ty0 = -t1x * sn + t2x * cs; ty1 = -t1y * sn + t2y * cs; ty2 = -t1z * sn + t2z * cs

        origin = Vector((float(p[0]) + nx * 0.05, float(p[1]) + ny * 0.05, float(p[2]) + nz * 0.05))
        occ_tight = 0.0
        occ_short = 0.0
        occ_sky = 0.0
        for lx, ly, lz in local_dirs:
            dx = tx0 * lx + ty0 * ly + nx * lz
            dy = tx1 * lx + ty1 * ly + ny * lz
            dz = tx2 * lx + ty2 * ly + nz * lz
            hit = ray_cast(origin, Vector((dx, dy, dz)), D_SKY)
            if hit[0] is not None:
                d = hit[3]
                if d < D_TIGHT:
                    occ_tight += (1.0 - d * inv_d_tight) ** 1.15
                if d < D_SHORT:
                    occ_short += (1.0 - d * inv_d_short) ** 1.1
                # True sky visibility: any hub/cowl wall within 180m blocks space ambient light!
                # Gentle distance rolloff only beyond 80m so opposite 32m bore wall gives full ~0.95 occlusion!
                occ_sky += 1.0 - 0.15 * min(d * inv_d_sky, 1.0)

        ao_short = 1.0 - occ_short / SPP
        ao_sky = 1.0 - occ_sky / SPP
        # On inner bore (Band 1), pure sky visibility dominates so throat reaches Cycles depth (~0.08..0.35);
        # On outer shell/flanges, blend 35% tight crevice + 65% sky visibility!
        if STRIP_H <= yy < 2 * STRIP_H:
            ao_val = ao_sky
        else:
            ao_val = 0.35 * ao_short + 0.65 * ao_sky
        ao_sub[yy, xx] = max(0.0, min(1.0, ao_val))
        tight_sub[yy, xx] = max(0.0, min(1.0, (occ_tight / SPP) * 2.1))
        sub_mask[yy, xx] = 1
        if (idx_pt + 1) % max(1, n_sub // 4) == 0:
            print(f"   ... BVH AO progress: {idx_pt+1}/{n_sub} ({100.0*(idx_pt+1)/n_sub:.0f}%) in {time.perf_counter()-t_b0:.1f}s", flush=True)

    # Interpolate 2x2 subgrid cleanly onto all valid texels within each strip (3 dilation passes fill all odd pixels!)
    ao_pair = np.stack([ao_sub, tight_sub], axis=-1)
    ao_interp, _ = dilate_bands(ao_pair, sub_mask, radius=4)
    ao_buf = np.where(valid_buf > 0, ao_interp[..., 0], 1.0).astype(np.float32)
    tight_occ_buf = np.where(valid_buf > 0, ao_interp[..., 1], 0.0).astype(np.float32)

    t_ray = time.perf_counter() - t_b0
    print(f"[H3b Bake] {SPP}-spp BVH Geometric AO finished in {t_ray:.2f}s (outer mean={ao_buf[:STRIP_H][valid_buf[:STRIP_H]>0].mean():.3f}, bore mean={ao_buf[STRIP_H:2*STRIP_H][valid_buf[STRIP_H:2*STRIP_H]>0].mean():.3f})", flush=True)

    # 4. Exact 3D Mesh Convex Bevel & Concave Crease Distance Fields (FULL native 1024x1024!)
    convex_segs, concave_segs = build_edge_features(sample_tris)
    print(f"[H3b Bake] Mesh edges classified: {len(convex_segs)} convex, {len(concave_segs)} concave", flush=True)
    valid_pts = pos_buf[ys, xs]
    bevel_vals = min_dist_to_segments_weighted(valid_pts, convex_segs, sigma=0.52)
    crease_vals = min_dist_to_segments_weighted(valid_pts, concave_segs, sigma=0.64)

    bevel_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    crease_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    bevel_buf[ys, xs] = np.clip(np.maximum(bevel_vals, chamfer_buf[ys, xs] * 0.78), 0.0, 1.0)
    crease_buf[ys, xs] = np.clip(np.maximum(crease_vals * 0.92, tight_occ_buf[ys, xs] * 0.85), 0.0, 1.0)
    # Suppress artificial bevel brightening inside deep inner bore (Band 1)
    bevel_buf[STRIP_H:2 * STRIP_H] *= 0.20

    struct_raw = np.zeros((ATLAS_H, ATLAS_W, 4), dtype=np.float32)
    struct_raw[..., 0] = ao_buf
    struct_raw[..., 1] = bevel_buf
    struct_raw[..., 2] = crease_buf
    struct_raw[..., 3] = valid_buf.astype(np.float32)

    struct_dil, dil_mask = dilate_bands(struct_raw, valid_buf, radius=18)
    struct_dil[..., 3] = dil_mask.astype(np.float32)
    struct_u8 = np.clip(np.round(struct_dil * 255.0), 0, 255).astype(np.uint8)
    p_struct = OUT_BAKED / "hub_struct_B_1024.png"
    Image.fromarray(struct_u8, "RGBA").save(p_struct, optimize=True)
    t_b_total = time.perf_counter() - t_b0
    print(f"[H3b Bake] Saved Tier B: {p_struct} ({p_struct.stat().st_size} bytes) in {t_b_total:.2f}s")

    # 5. Tier C Transferable Object-Space Painterly Map (from H3 K paint_sources)
    paint_u8, t_c_total = build_tier_c_paint_map(pos_buf, nrm_buf, pid_buf, mat_buf, valid_buf, struct_dil)
    p_paint = OUT_BAKED / "hub_paint_C_1024.png"
    Image.fromarray(paint_u8, "RGBA").save(p_paint, optimize=True)
    print(f"[H3b Bake] Saved Tier C: {p_paint} ({p_paint.stat().st_size} bytes) in {t_c_total:.2f}s")

    # 6. Deliberate Failure Counterexample Map (fixed sun_default direct + Cam A specular baked in)
    t_f0 = time.perf_counter()
    fail_u8 = build_failure_baked_sun_spec(pos_buf, nrm_buf, mat_buf, valid_buf, bvh, spec)
    p_fail = OUT_BAKED / "hub_fail_baked_sun_spec_1024.png"
    Image.fromarray(fail_u8, "RGBA").save(p_fail, optimize=True)
    t_fail_total = time.perf_counter() - t_f0
    print(f"[H3b Bake] Saved Failure CE: {p_fail} ({p_fail.stat().st_size} bytes) in {t_fail_total:.2f}s")

    # 7. Save Diagnostic Inspection Board of Baked Channels
    tile_w, tile_h = 512, 512
    board = Image.new("RGB", (tile_w * 3 + 48, tile_h * 2 + 120), (14, 17, 24))
    draw = ImageDraw.Draw(board)
    draw.text((16, 12), "H3b Fore-Hub Baked Object-Space Atlases (4 Bands: 0=Outer, 1=InnerBore, 2=AxialFlanges, 3=PocketWalls)", fill=(238, 242, 250))

    panels = [
        ("Tier B - R: 96-spp BVH Sky-Visibility AO", Image.fromarray(np.repeat(struct_u8[..., 0:1], 3, axis=2))),
        ("Tier B - G: 3D Convex Bevel Weight", Image.fromarray(np.repeat(struct_u8[..., 1:2], 3, axis=2))),
        ("Tier B - B: 3D Concave Crease / Groove", Image.fromarray(np.repeat(struct_u8[..., 2:3], 3, axis=2))),
        ("Tier C - RGB: Object-Space Painterly Delta (0.5=neutral)", Image.fromarray(paint_u8[..., :3])),
        ("Tier C - A: Bristle Roughness Modulation", Image.fromarray(np.repeat(paint_u8[..., 3:4], 3, axis=2))),
        ("FAIL CE: Baked Fixed sun_default Direct + Spec", Image.fromarray(fail_u8[..., :3])),
    ]
    for idx_p, (title, im) in enumerate(panels):
        col_i = idx_p % 3
        row_i = idx_p // 3
        ox = 12 + col_i * (tile_w + 12)
        oy = 48 + row_i * (tile_h + 36)
        board.paste(im.resize((tile_w, tile_h), Image.Resampling.BILINEAR), (ox, oy))
        draw.rectangle([ox, oy, ox + tile_w, oy + tile_h], outline=(70, 90, 115), width=1)
        # Draw band divider ticks
        for b_i in range(1, 4):
            by = oy + b_i * (tile_h // 4)
            draw.line([(ox, by), (ox + tile_w, by)], fill=(255, 190, 60), width=1)
        draw.text((ox + 4, oy + tile_h + 6), title, fill=(210, 222, 240))

    p_board = DELIV / "board_baked_maps_B_C_Fail.png"
    board.save(p_board)
    print(f"[H3b Bake] Saved diagnostic board: {p_board}")

    # 8. Write deterministic bake_manifest.json
    band_stats = {}
    band_names = ["band0_outer_shell", "band1_inner_bore", "band2_axial_flanges", "band3_pocket_walls"]
    for b_i, bn in enumerate(band_names):
        sl = slice(b_i * STRIP_H, (b_i + 1) * STRIP_H)
        vm = valid_buf[sl] > 0
        band_stats[bn] = {
            "valid_texels": int(vm.sum()),
            "ao_mean": round(float(ao_buf[sl][vm].mean()), 4) if vm.any() else 0.0,
            "ao_min": round(float(ao_buf[sl][vm].min()), 4) if vm.any() else 0.0,
            "bevel_mean": round(float(bevel_buf[sl][vm].mean()), 4) if vm.any() else 0.0,
            "crease_mean": round(float(crease_buf[sl][vm].mean()), 4) if vm.any() else 0.0,
        }

    manifest = {
        "tool": "Blender 4.0.2 C++ BVHTree + K Paint Sources",
        "atlas_resolution": [ATLAS_W, ATLAS_H],
        "bands": 4,
        "gutter_px": GUTTER_PX,
        "bvh_stationary_geometry_only": ["hub_fixed_body_formal.glb", "cowl_v1/cowl.glb (z=+126m)"],
        "excluded_from_bake": ["habitat_ring_formal.glb", "cargo_shuttle_formal.glb", "cargo_pod_formal.glb", "sun_direction", "camera_view"],
        "ao_spp": SPP,
        "convex_edges_count": len(convex_segs),
        "concave_edges_count": len(concave_segs),
        "band_stats": band_stats,
        "timing_sec": {
            "tier_B_bvh_struct_sec": round(t_b_total, 2),
            "tier_B_bvh_struct_min": round(t_b_total / 60.0, 3),
            "tier_C_paint_delta_sec": round(t_c_total, 2),
            "tier_C_paint_delta_min": round(t_c_total / 60.0, 3),
            "tier_B_plus_C_total_sec": round(t_b_total + t_c_total, 2),
            "tier_B_plus_C_total_min": round((t_b_total + t_c_total) / 60.0, 3),
            "fail_ce_bake_sec": round(t_fail_total, 2),
            "script_wall_sec": round(time.perf_counter() - t_all_start, 2),
        },
        "outputs": {
            "hub_struct_B_1024.png": {
                "bytes": p_struct.stat().st_size,
                "vram_rgba8_nomip_bytes": ATLAS_W * ATLAS_H * 4,
                "sha256": sha256_file(p_struct),
            },
            "hub_paint_C_1024.png": {
                "bytes": p_paint.stat().st_size,
                "vram_rgba8_mip3_bytes": int(ATLAS_W * ATLAS_H * 4 * (1 + 1/4 + 1/16 + 1/64)),
                "sha256": sha256_file(p_paint),
            },
            "hub_fail_baked_sun_spec_1024.png": {
                "bytes": p_fail.stat().st_size,
                "sha256": sha256_file(p_fail),
            },
        },
    }
    p_man = OUT_BAKED / "bake_manifest.json"
    p_man.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"[H3b Bake] Complete! Manifest saved to {p_man}")


if __name__ == "__main__":
    main()
