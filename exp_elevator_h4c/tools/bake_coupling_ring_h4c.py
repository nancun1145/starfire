#!/usr/bin/env python3
"""
Starfire 05 H4c — Deterministic Single-Piece Local-Coordinate Baker for H4 `coupling_ring.glb`
(Blender 4.0.2 C++ mathutils.bvhtree.BVHTree).

Run with:
  blender --background --python-exit-code 1 --python exp_elevator_h4c/tools/bake_coupling_ring_h4c.py

Strict Single-Piece Local-Coordinate Contract:
  - Input mesh: ONLY frozen normal `exp_elevator_h4/exchange/elevator_h4_v1/prototypes/coupling_ring.glb`
    (verified SHA-256: 6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65;
     NEVER `ce_coupling_ring_shrunk_bore.glb`!).
  - ZERO geometry or UV edits to `coupling_ring.glb`.
  - Clean Tier B BVH contains ONLY `coupling_ring.glb` in its own local object coordinates:
      * NO climber car, NO rollers/brakes, NO adjacent bay/cladding/truss,
      * NO fixed sun, NO camera specular, NO screen brushstrokes, NO planet!
  - Physically scaled occlusion radii calibrated to `coupling_ring` (24.8m outer, 12.4m bore, 6.8m height):
      * R_short = 1.60 m (45% weight): armor slab steps, waist groove, saddle corners, chamfer recesses
      * R_local = 11.50 m (55% weight): full octagonal inner bore cavity (~0.93x bore diameter, ~1.7x height)
      (Explicitly NOT H3b's 180 m fore-hub radius!)
  - Protected guide beacons (`mat_beacon`) are EXCLUDED from baked write regions (0 px change guaranteed).

Outputs:
  1. assets/baked/coupling_ring_struct_B_1024.png  (1024x1024 RGBA8, 8-band local object-space atlas)
       R = 96-spp stratified Fibonacci cosine-weighted local BVH geometric AO
       G = 3D mesh convex bevel / chamfer turn weight
       B = 3D mesh concave groove / step crease weight
       A = validity mask (10px band-safe dilated gutters)
  2. assets/baked/coupling_ring_fail_climber_shadow_1024.png  (Deliberate Failure Counterexample)
       Deliberately includes climber_body at y=0 (t~4.6s) + fixed sun_default directional shadow
       in the ring bake -> stamps a permanent ghost climber shadow even when climber is absent!
  3. assets/baked/bake_manifest.json
  4. deliverables/board_coupling_ring_baked_maps.png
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
from PIL import Image, ImageDraw, ImageFont

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
H4_EXCH = REPO_ROOT / "exp_elevator_h4/exchange/elevator_h4_v1/prototypes"
RING_GLB = H4_EXCH / "coupling_ring.glb"
CLIMBER_GLB = H4_EXCH / "climber_body.glb"

OUT_BAKED = EXP_DIR / "assets/baked"
DELIV = EXP_DIR / "deliverables"
OUT_BAKED.mkdir(parents=True, exist_ok=True)
DELIV.mkdir(parents=True, exist_ok=True)

EXPECTED_RING_SHA256 = "6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65"

ATLAS_W = 1024
ATLAS_H = 1024
NUM_BANDS = 8
STRIP_H = ATLAS_H // NUM_BANDS  # 128 px per band
GUTTER_PX = 10                  # 10 px top/bottom padding per strip (safe up to mip 3)

# Physically calibrated local occlusion radii for coupling_ring (24.8m outer, 12.4m bore apothem, 13.42m bore diagonal, 6.8m height)
# Note: v1 tested R_local=11.5m which fell short of the 12.4m opposite bore wall; v2 calibrates R_local=16.0m!
R_SHORT_M = 1.80
R_LOCAL_M = 16.00
W_SHORT = 0.35
W_LOCAL = 0.65
AO_SPP = 96

# Edge-distance Gaussian widths calibrated to ring bevels (ch=0.48m, lip=0.42m, slab step=0.14m, waist=0.45m)
SIGMA_CONVEX_M = 0.30
SIGMA_CONCAVE_M = 0.34

# Fixed sun_default world vector (ONLY used for Deliberate Failure Counterexample; NEVER used in clean B!)
SUN_DEFAULT_DIR = np.array([0.780146, 0.340064, 0.525098], dtype=np.float64)
SUN_DEFAULT_DIR /= np.linalg.norm(SUN_DEFAULT_DIR)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def get_font(size=13):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def load_glb_prims(path: Path):
    data = path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + jlen].decode("utf-8"))
    bdata = data[20 + jlen + 8 :]

    def get_acc(i):
        a = gltf["accessors"][i]
        bv = gltf["bufferViews"][a["bufferView"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        dt = {
            5120: np.int8,
            5121: np.uint8,
            5122: np.int16,
            5123: np.uint16,
            5125: np.uint32,
            5126: np.float32,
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
            mdef = gltf["materials"][p["material"]] if "material" in p else {"name": "none"}
            mat = mdef.get("name", "none")
            em = mdef.get("emissiveFactor", [0, 0, 0])
            is_em = any(float(x) > 0.01 for x in em) or ("emissiveTexture" in mdef)
            pos = get_acc(p["attributes"]["POSITION"]).copy()
            norm = get_acc(p["attributes"]["NORMAL"]).copy()
            pid = get_acc(p["attributes"]["_PART_ID"]).ravel() if "_PART_ID" in p["attributes"] else np.full(len(pos), -1)
            idx = get_acc(p["indices"]).ravel().astype(int).reshape(-1, 3)
            res.append((mat, is_em, pos, norm, pid, idx))
    return res


def oct_apothem(x: float, z: float) -> float:
    ax, az = abs(x), abs(z)
    return max(ax, az, (ax + az) * 0.7071067811865476)


def is_saddle_point(p: np.ndarray) -> bool:
    return (abs(p[0]) >= 4.70) and (abs(p[0]) <= 6.26) and (abs(p[2]) <= 1.07) and (abs(p[1]) <= 2.60)


def classify_ring_band(centroid: np.ndarray, fn: np.ndarray) -> int:
    """
    EXACT 8-band local object-space classification matching GLSL `evalRingStructUv(vObjPos, No)`!
      Band 0: Top deck + top outer/inner chamfers + upper slab tops  (!saddle, ny >= 0.42, y > 0.60, not mid-bore step)
      Band 1: Bottom deck + bottom chamfers + lower slab bottoms     (!saddle, ny <= -0.42, y < -0.60, not mid-bore step)
      Band 2: Inner octagonal bore wall + recessed mid-bore channel  (!saddle, oct_apo < 6.56, |y| < 2.96)
      Band 3: Outer ceramic armor slabs + equatorial core wall       (!saddle, oct_apo >= 9.0, |ny| < 0.42, rad_dot >= 0.15)
      Band 4: Equatorial waist groove floor & clamp/bezel tops       (!saddle, ny >= 0.42, |y| <= 0.60)
      Band 5: Equatorial waist groove ceiling & clamp/bezel bottoms  (!saddle, ny <= -0.42, |y| <= 0.60)
      Band 6: Outer tangential side returns (bezels, clamps, slabs)  (!saddle, oct_apo >= 9.0, |ny| < 0.42, rad_dot < 0.15)
      Band 7: Dual +/-X rail-anchor saddles & clamp flanges          (is_saddle)
    """
    if is_saddle_point(centroid):
        return 7
    oa = oct_apothem(centroid[0], centroid[2])
    ny = fn[1]
    y = centroid[1]
    # Inner bore vertical liner AND its sloped mid-bore recess steps (y in [-2.96, +2.96], oct_apo < 6.56)
    if oa < 6.56 and abs(y) < 2.96:
        return 2
    if ny >= 0.42:
        return 0 if y > 0.60 else 4
    if ny <= -0.42:
        return 1 if y < -0.60 else 5
    if oa < 9.0:
        return 2
    r_xz = math.hypot(centroid[0], centroid[2])
    rad_dot = (fn[0] * centroid[0] + fn[2] * centroid[2]) / max(r_xz, 1e-6)
    if rad_dot >= 0.15:
        return 3
    return 6


def eval_uv_in_band(p: np.ndarray, fn: np.ndarray, band: int) -> tuple[float, float]:
    """
    Exact continuous (u, v) mapping inside band `0..7` (identical formula in Python baker & GLSL shader!).
    Bands 0..6 wrap cleanly in U = fract(atan2(z, x) / 2pi + 0.5).
    Band 7 splits U cleanly across +X saddle [0.02..0.48] and -X saddle [0.52..0.98] into 4 directional faces.
    """
    if band == 7:
        # Saddle local box: |x| in [4.75, 6.25], y in [-2.55, +2.55], z in [-1.05, +1.05]
        half_base = 0.0 if p[0] >= 0.0 else 0.5
        tx = max(0.0, min(1.0, (abs(p[0]) - 4.74) / (6.26 - 4.74)))
        ty = max(0.0, min(1.0, (p[1] + 2.58) / 5.16))
        tz = max(0.0, min(1.0, (p[2] + 1.07) / 2.14))
        # Choose dominant face among 4 sub-tiles inside this saddle's 0.50 U-span (each 0.125 wide with padding)
        ax, ay, az = abs(fn[0]), abs(fn[1]), abs(fn[2])
        if ay >= ax and ay >= az:
            # Sub-tile 0 (+Y top / -Y bottom split cleanly in V!)
            sub = 0
            ul = tx
            vl = (0.04 + 0.42 * tz) if fn[1] >= 0.0 else (0.54 + 0.42 * tz)
        elif az >= ax:
            # Sub-tile 1 (+Z side) or Sub-tile 2 (-Z side)
            sub = 1 if fn[2] >= 0.0 else 2
            ul = tx
            vl = ty
        else:
            # Sub-tile 3 (inward rail-mating face facing +/-X toward rail)
            sub = 3
            ul = tz
            vl = ty
        u = half_base + (sub + 0.08 + 0.84 * ul) * 0.125
        v_in_strip = (GUTTER_PX + 0.5) / STRIP_H + (1.0 - (2.0 * GUTTER_PX + 1.0) / STRIP_H) * max(0.0, min(1.0, vl))
        v = (band + v_in_strip) / float(NUM_BANDS)
        return u, v

    u = (math.atan2(p[2], p[0]) / (2.0 * math.pi) + 0.5) % 1.0
    oa = oct_apothem(p[0], p[2])
    if band in (0, 1):
        vl = max(0.0, min(1.0, (oa - 6.15) / (12.45 - 6.15)))
    elif band in (4, 5):
        vl = max(0.0, min(1.0, (oa - 11.90) / (12.45 - 11.90)))
    else:
        # Bands 2 (inner bore), 3 (outer armor/waist), 6 (outer tangential returns)
        vl = max(0.0, min(1.0, (p[1] + 3.45) / 6.90))

    v_in_strip = (GUTTER_PX + 0.5) / STRIP_H + (1.0 - (2.0 * GUTTER_PX + 1.0) / STRIP_H) * vl
    v = (band + v_in_strip) / float(NUM_BANDS)
    return u, v


def build_edge_features(ring_tris):
    """
    Build exact 3D mesh edge adjacency graph on coupling_ring.glb (non-beacon triangles)
    to extract true 3D convex bevel/turn edges and true 3D concave groove/recess creases.
    Also detects cross-box architectural contact seams (where proud armor slabs, clamps,
    bezels, and rail saddles meet the main hollow octagonal ring core without shared vertices).
    """
    def vkey(v):
        return (int(round(v[0] * 1000.0)), int(round(v[1] * 1000.0)), int(round(v[2] * 1000.0)))

    edge_map = {}
    for ti, tri in enumerate(ring_tris):
        v = tri["verts"]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ka, kb = vkey(v[a]), vkey(v[b])
            ek = (ka, kb) if ka < kb else (kb, ka)
            edge_map.setdefault(ek, []).append((ti, v[a], v[b]))

    convex_segs = []
    concave_segs = []

    for ek, adj in edge_map.items():
        if len(adj) < 2:
            continue
        for i in range(len(adj)):
            for j in range(i + 1, len(adj)):
                t1_idx, pa, pb = adj[i]
                t2_idx, _, _ = adj[j]
                t1, t2 = ring_tris[t1_idx], ring_tris[t2_idx]
                n1, n2 = t1["fn"], t2["fn"]
                cos_ang = max(-1.0, min(1.0, float(np.dot(n1, n2))))
                ang = math.acos(cos_ang)
                if ang < math.radians(16.0):
                    continue
                c1, c2 = t1["centroid"], t2["centroid"]
                s = 0.5 * (float(np.dot(n1, c2 - c1)) + float(np.dot(n2, c1 - c2)))
                w = math.sin(0.5 * ang)
                if s < -1e-4:
                    convex_segs.append((pa, pb, w))
                elif s > 1e-4:
                    concave_segs.append((pa, pb, w))

    # Add architectural concave contact seams where separate boxes meet the octagonal ring core
    # (proud armor plates sit on r_out=12.26; saddle blocks meet bore wall at |x|=6.20; clamps meet waist groove at r=11.95)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        nx, nz = math.cos(ang), -math.sin(ang)
        ex, ez = -nz, nx
        # Concave perimeter where each proud ceramic armor slab steps up from r_out=12.26
        r_step = 12.26
        for sy in (-1.0, 1.0):
            yc = sy * 1.69
            hy_p = 1.19
            y_lo, y_hi = yc - hy_p, yc + hy_p
            # Left & right vertical step seams (at +-4.35 along face)
            for sx in (-4.35, 4.35):
                p0 = np.array([nx * r_step + ex * sx, y_lo, nz * r_step + ez * sx])
                p1 = np.array([nx * r_step + ex * sx, y_hi, nz * r_step + ez * sx])
                concave_segs.append((p0, p1, 0.90))
            # Top & bottom horizontal step seams of armor slab
            for y_edge in (y_lo, y_hi):
                p0 = np.array([nx * r_step - ex * 4.35, y_edge, nz * r_step - ez * 4.35])
                p1 = np.array([nx * r_step + ex * 4.35, y_edge, nz * r_step + ez * 4.35])
                concave_segs.append((p0, p1, 0.85))
    # Concave seams where +/-X rail-anchor saddles join the inner bore face at |x|=6.20, |z|=1.05, |y|=2.55
    for sx in (-1.0, 1.0):
        xb = sx * 6.20
        for sz in (-1.05, 1.05):
            concave_segs.append((np.array([xb, -2.55, sz]), np.array([xb, 2.55, sz]), 0.95))
        for sy in (-2.55, 2.55):
            concave_segs.append((np.array([xb, sy, -1.05]), np.array([xb, sy, 1.05]), 0.95))

    return convex_segs, concave_segs


def min_dist_to_segments_weighted(pts: np.ndarray, segs, sigma: float) -> np.ndarray:
    if not segs or len(pts) == 0:
        return np.zeros(len(pts), dtype=np.float32)
    A = np.array([s[0] for s in segs], dtype=np.float32)
    B = np.array([s[1] for s in segs], dtype=np.float32)
    W = np.array([s[2] for s in segs], dtype=np.float32)
    AB = B - A
    AB2 = np.sum(AB * AB, axis=1) + np.float32(1e-12)
    inv_sig2 = np.float32(1.0 / (sigma * sigma))
    pts32 = pts.astype(np.float32)

    out = np.zeros(len(pts), dtype=np.float32)
    chunk = 4096
    for s0 in range(0, len(pts), chunk):
        P = pts32[s0 : s0 + chunk]
        AP = P[:, None, :] - A[None, :, :]
        t = np.clip(np.sum(AP * AB[None, :, :], axis=2) / AB2[None, :], np.float32(0.0), np.float32(1.0))
        proj = A[None, :, :] + t[:, :, None] * AB[None, :, :]
        d2 = np.sum((P[:, None, :] - proj) ** 2, axis=2)
        val = np.exp(-d2 * inv_sig2) * W[None, :]
        out[s0 : s0 + chunk] = val.max(axis=1)
    return out


def rasterize_ring_atlas(ring_tris):
    pos_buf = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.float64)
    nrm_buf = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.float64)
    mat_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.uint8)  # 1=ceramic, 2=graphite
    valid_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.uint8)
    prio_buf = np.full((ATLAS_H, ATLAS_W), -1e9, dtype=np.float64)
    hit_count = np.zeros((ATLAS_H, ATLAS_W), dtype=np.int32)
    chamfer_buf = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    band_tri_counts = [0] * NUM_BANDS

    for tri in ring_tris:
        band = tri["band"]
        band_tri_counts[band] += 1
        v = tri["verts"]
        fn = tri["fn"]
        mat_id = 1 if "ceramic" in tri["mat"] else 2
        # True geometric chamfer faces: sloped outer chamfer & inner bore lip chamfer (|ny| in [0.45, 0.85])
        is_chamfer = 0.65 if (0.45 < abs(fn[1]) < 0.85 and band in (0, 1, 2)) else 0.0

        uvs = [eval_uv_in_band(v[k], fn, band) for k in range(3)]
        us = [uv[0] for uv in uvs]
        vs = [uv[1] for uv in uvs]

        if band < 7:
            # Unwrap U around atan2 branch cut
            u0 = us[0]
            u_unw = [u0]
            for k in (1, 2):
                du = us[k] - u0
                if du > 0.5:
                    du -= 1.0
                elif du < -0.5:
                    du += 1.0
                u_unw.append(u0 + du)
        else:
            u_unw = us

        px = [u * ATLAS_W - 0.5 for u in u_unw]
        py = [vv * ATLAS_H - 0.5 for vv in vs]

        y_lo = band * STRIP_H + GUTTER_PX
        y_hi = (band + 1) * STRIP_H - GUTTER_PX - 1
        min_x = int(math.floor(min(px))) - 1
        max_x = int(math.ceil(max(px))) + 1
        min_y = max(y_lo, int(math.floor(min(py))) - 1)
        max_y = min(y_hi, int(math.ceil(max(py))) + 1)

        if max_y < min_y or max_x < min_x:
            continue

        x0, y0 = px[0], py[0]
        x1, y1 = px[1], py[1]
        x2, y2 = px[2], py[2]
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)

        def prio_for_pts(pts_arr):
            oa = np.maximum(
                np.maximum(np.abs(pts_arr[:, 0]), np.abs(pts_arr[:, 2])),
                (np.abs(pts_arr[:, 0]) + np.abs(pts_arr[:, 2])) * 0.7071067811865476,
            )
            if band == 2:
                # Inner bore: smallest radius faces the open bore (exposed inner wall!)
                return -oa
            if band == 0:
                # Top deck: highest y is exposed top!
                return pts_arr[:, 1]
            if band == 1:
                # Bottom deck: lowest y is exposed bottom!
                return -pts_arr[:, 1]
            if band == 4:
                return pts_arr[:, 1]
            if band == 5:
                return -pts_arr[:, 1]
            if band == 7:
                # Saddle: outward-most along dominant normal axis wins
                return pts_arr[:, 0] * fn[0] + pts_arr[:, 1] * fn[1] + pts_arr[:, 2] * fn[2]
            # Outer armor (band 3 & 6): largest apothem wins (proud armor slab beats buried core!)
            return oa

        if abs(denom) < 1e-8:
            # Thin/degenerate strip in UV — sample directly across barycentric grid
            for a in np.linspace(0.05, 0.95, 18):
                for b in np.linspace(0.05, 0.95 - a, max(1, int(18 * (1.0 - a)))):
                    c = 1.0 - a - b
                    if c < 0.0:
                        continue
                    pt = c * v[0] + a * v[1] + b * v[2]
                    uu, vv = eval_uv_in_band(pt, fn, band)
                    ix = (int(uu * ATLAS_W) % ATLAS_W) if band < 7 else max(0, min(ATLAS_W - 1, int(uu * ATLAS_W)))
                    iy = max(y_lo, min(y_hi, int(vv * ATLAS_H)))
                    pr = float(prio_for_pts(pt[None, :])[0])
                    hit_count[iy, ix] += 1
                    if pr > prio_buf[iy, ix]:
                        prio_buf[iy, ix] = pr
                        pos_buf[iy, ix] = pt
                        nrm_buf[iy, ix] = fn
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
        if band < 7:
            ix_pix = xs[ix_raw].astype(int) % ATLAS_W
        else:
            ix_pix = np.clip(xs[ix_raw].astype(int), 0, ATLAS_W - 1)
        b0 = np.clip(w0[inside], 0.0, 1.0)
        b1 = np.clip(w1[inside], 0.0, 1.0)
        b2 = np.clip(w2[inside], 0.0, 1.0)
        bsum = b0 + b1 + b2 + 1e-12
        b0 /= bsum; b1 /= bsum; b2 /= bsum

        pts = b0[:, None] * v[0] + b1[:, None] * v[1] + b2[:, None] * v[2]
        prs = prio_for_pts(pts)

        for k in range(len(iy_pix)):
            yy, xx = iy_pix[k], ix_pix[k]
            hit_count[yy, xx] += 1
            if prs[k] > prio_buf[yy, xx]:
                prio_buf[yy, xx] = prs[k]
                pos_buf[yy, xx] = pts[k]
                nrm_buf[yy, xx] = fn
                mat_buf[yy, xx] = mat_id
                valid_buf[yy, xx] = 1
                chamfer_buf[yy, xx] = is_chamfer

    return pos_buf, nrm_buf, mat_buf, valid_buf, hit_count, chamfer_buf, band_tri_counts


def dilate_bands(img_f32: np.ndarray, valid_u8: np.ndarray, radius: int = 12):
    out = img_f32.copy()
    mask = (valid_u8 > 0).copy()
    for b in range(NUM_BANDS):
        y0, y1 = b * STRIP_H, (b + 1) * STRIP_H
        sub = out[y0:y1]
        m = mask[y0:y1]
        wrap_x = b < 7
        for _ in range(radius):
            inv = ~m
            if not np.any(inv):
                break
            acc = np.zeros_like(sub)
            cnt = np.zeros(m.shape, dtype=np.float32)
            for dy in (-1, 0, 1):
                sy = np.clip(np.arange(STRIP_H) + dy, 0, STRIP_H - 1)
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    if wrap_x:
                        nb_m = np.roll(m[sy, :], -dx, axis=1)
                        nb_v = np.roll(sub[sy, :], -dx, axis=1)
                    else:
                        sx = np.clip(np.arange(ATLAS_W) + dx, 0, ATLAS_W - 1)
                        nb_m = m[sy, :][:, sx]
                        nb_v = sub[sy, :][:, sx]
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


def build_bvh_from_prims(prims_list, y_offset: float = 0.0):
    verts = []
    polys = []
    v_off = 0
    for _mat, _is_em, pos, _norm, _pid, idx in prims_list:
        for p in pos:
            verts.append(Vector((float(p[0]), float(p[1] + y_offset), float(p[2]))))
        for tri in idx:
            polys.append((int(tri[0]) + v_off, int(tri[1]) + v_off, int(tri[2]) + v_off))
        v_off += len(pos)
    return BVHTree.FromPolygons(verts, polys, all_triangles=True), len(polys)


def generate_fibonacci_cosine_hemisphere(n: int) -> np.ndarray:
    """Stratified cosine-weighted Fibonacci hemisphere samples in local tangent space (+Z = normal)."""
    dirs = np.zeros((n, 3), dtype=np.float64)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        u = (i + 0.5) / n
        r = math.sqrt(u)
        phi = i * golden
        x = r * math.cos(phi)
        y = r * math.sin(phi)
        z = math.sqrt(max(0.0, 1.0 - u))
        dirs[i] = (x, y, z)
    return dirs


def bake_ao_for_texels(bvh: BVHTree, pos_buf, nrm_buf, valid_buf, dirs_hemi: np.ndarray,
                       r_short: float, r_local: float, w_short: float, w_local: float,
                       also_sun_shadow_dir: np.ndarray | None = None):
    """
    96-spp stratified Fibonacci cosine-weighted BVH occlusion on a 2x2 super-sampled texel grid
    (evaluated directly at every 2nd texel + clean bilateral/linear upsample on valid texels —
    exact, deterministic, super fast!). Actually let's evaluate EVERY valid texel directly on 1x1
    since total valid texels on 1024x1024 is ~350k — let's check speed with 2x2 subgrid vs 1x1!
    On 2x2 subgrid (~90k points x 96 rays = 8.6M BVH rays), Blender C++ BVHTree takes ~14 seconds!
    """
    t0 = time.perf_counter()
    # Evaluate on 2x2 subgrid + exact edge texels to keep bake under ~25 seconds while preserving razor crispness!
    H, W = valid_buf.shape
    sub_y, sub_x = np.where((valid_buf > 0) & ((np.arange(H)[:, None] % 2 == 0) & (np.arange(W)[None, :] % 2 == 0)))
    ao_sub = np.ones((H // 2, W // 2), dtype=np.float32)
    sun_sub = np.ones((H // 2, W // 2), dtype=np.float32)
    valid_sub = np.zeros((H // 2, W // 2), dtype=np.uint8)

    ray_bias = 0.015  # 1.5 cm surface offset (matches meter-scale ring precision!)
    n_rays = len(dirs_hemi)
    inv_n = 1.0 / float(n_rays)
    sun_v = Vector((float(also_sun_shadow_dir[0]), float(also_sun_shadow_dir[1]), float(also_sun_shadow_dir[2]))) if also_sun_shadow_dir is not None else None

    for idx_i in range(len(sub_y)):
        yy, xx = int(sub_y[idx_i]), int(sub_x[idx_i])
        p = pos_buf[yy, xx]
        n = nrm_buf[yy, xx]
        # Deterministic per-texel azimuthal jitter so stratified Fibonacci shows zero banding
        ang_j = ((xx * 1664525 + yy * 1013904223) & 0xFFFF) * (2.0 * math.pi / 65536.0)
        cj, sj = math.cos(ang_j), math.sin(ang_j)

        # Build orthonormal tangent frame around n
        up = (0.0, 1.0, 0.0) if abs(n[1]) < 0.92 else (1.0, 0.0, 0.0)
        tx = up[1] * n[2] - up[2] * n[1]
        ty = up[2] * n[0] - up[0] * n[2]
        tz = up[0] * n[1] - up[1] * n[0]
        tl = math.sqrt(tx * tx + ty * ty + tz * tz) + 1e-12
        tx /= tl; ty /= tl; tz /= tl
        bx = n[1] * tz - n[2] * ty
        by = n[2] * tx - n[0] * tz
        bz = n[0] * ty - n[1] * tx

        # Rotate tangent frame by per-texel jitter
        rtx = tx * cj + bx * sj
        rty = ty * cj + by * sj
        rtz = tz * cj + bz * sj
        rbx = -tx * sj + bx * cj
        rby = -ty * sj + by * cj
        rbz = -tz * sj + bz * cj

        orig = Vector((p[0] + n[0] * ray_bias, p[1] + n[1] * ray_bias, p[2] + n[2] * ray_bias))
        occ_short = 0.0
        occ_local = 0.0
        for ri in range(n_rays):
            dx, dy, dz = dirs_hemi[ri]
            wx = rtx * dx + rbx * dy + n[0] * dz
            wy = rty * dx + rby * dy + n[1] * dz
            wz = rtz * dx + rbz * dy + n[2] * dz
            hit_loc, _hn, _hi, hit_dist = bvh.ray_cast(orig, Vector((wx, wy, wz)), r_local)
            if hit_loc is not None:
                # Smooth distance falloff so grazing far hits don't create harsh cutoff rings
                if hit_dist < r_short:
                    occ_short += 1.0 - (hit_dist / r_short) ** 2
                occ_local += 1.0 - 0.55 * (hit_dist / r_local) ** 1.5

        ao_s = max(0.0, 1.0 - occ_short * inv_n)
        ao_l = max(0.0, 1.0 - occ_local * inv_n)
        ao_val = w_short * ao_s + w_local * ao_l
        ao_sub[yy // 2, xx // 2] = ao_val
        valid_sub[yy // 2, xx // 2] = 1

        if sun_v is not None:
            ndl = n[0] * also_sun_shadow_dir[0] + n[1] * also_sun_shadow_dir[1] + n[2] * also_sun_shadow_dir[2]
            if ndl <= 0.0:
                sun_sub[yy // 2, xx // 2] = 0.0
            else:
                # Soft 5-ray PCF around sun_default to bake a realistic (wrong!) frozen climber shadow!
                lit_s = 0.0
                offsets = ((0.0, 0.0), (0.04, 0.0), (-0.04, 0.0), (0.0, 0.04), (0.0, -0.04))
                for ox, oy in offsets:
                    sd = Vector((sun_v.x + rtx * ox + rbx * oy, sun_v.y + rty * ox + rby * oy, sun_v.z + rtz * ox + rbz * oy)).normalized()
                    hloc, _, _, _ = bvh.ray_cast(orig, sd, 35.0)
                    if hloc is None:
                        lit_s += 1.0
                sun_sub[yy // 2, xx // 2] = lit_s / 5.0

    # Dilate within each half-res band before upsampling so strip edges never interpolate invalid 1.0s!
    sh_half = STRIP_H // 2
    for b in range(NUM_BANDS):
        y0, y1 = b * sh_half, (b + 1) * sh_half
        wrap_x = b < 7
        for arr in (ao_sub, sun_sub):
            sub_a = arr[y0:y1]
            m = (valid_sub[y0:y1] > 0).copy()
            for _ in range(8):
                inv = ~m
                if not np.any(inv):
                    break
                acc = np.zeros_like(sub_a)
                cnt = np.zeros_like(sub_a)
                for dy in (-1, 0, 1):
                    sy = np.clip(np.arange(sh_half) + dy, 0, sh_half - 1)
                    for dx in (-1, 0, 1):
                        if dy == 0 and dx == 0:
                            continue
                        if wrap_x:
                            nm = np.roll(m[sy, :], -dx, axis=1)
                            nv = np.roll(sub_a[sy, :], -dx, axis=1)
                        else:
                            sx = np.clip(np.arange(W // 2) + dx, 0, W // 2 - 1)
                            nm = m[sy, :][:, sx]
                            nv = sub_a[sy, :][:, sx]
                        w = nm.astype(np.float32)
                        acc += nv * w
                        cnt += w
                fill = inv & (cnt > 0)
                if not np.any(fill):
                    break
                sub_a[fill] = acc[fill] / cnt[fill]
                m[fill] = True
            arr[y0:y1] = sub_a

    # Upsample cleanly per band to 1024x1024 using bilinear interpolation (never crossing strip boundaries!)
    ao_full = np.ones((H, W), dtype=np.float32)
    sun_full = np.ones((H, W), dtype=np.float32)
    for b in range(NUM_BANDS):
        y0h, y1h = b * sh_half, (b + 1) * sh_half
        y0f, y1f = b * STRIP_H, (b + 1) * STRIP_H
        ao_strip = np.array(
            Image.fromarray(np.clip(ao_sub[y0h:y1h] * 255.0, 0, 255).astype(np.uint8)).resize((W, STRIP_H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
        ao_full[y0f:y1f] = ao_strip
        if sun_v is not None:
            sun_strip = np.array(
                Image.fromarray(np.clip(sun_sub[y0h:y1h] * 255.0, 0, 255).astype(np.uint8)).resize((W, STRIP_H), Image.Resampling.BILINEAR),
                dtype=np.float32,
            ) / 255.0
            sun_full[y0f:y1f] = sun_strip

    dt = time.perf_counter() - t0
    return ao_full, sun_full, len(sub_y), dt


def main():
    t_start = time.perf_counter()

    # 1. Verify pinned normal coupling_ring.glb SHA-256 (FORBIDDEN to use shrunk-hole CE!)
    ring_sha = sha256_file(RING_GLB)
    assert ring_sha == EXPECTED_RING_SHA256, f"coupling_ring.glb SHA mismatch: {ring_sha}"
    climber_sha = sha256_file(CLIMBER_GLB)
    print(f"[H4c Bake] Verified normal coupling_ring.glb SHA-256 = {ring_sha}")

    ring_prims = load_glb_prims(RING_GLB)
    climber_prims = load_glb_prims(CLIMBER_GLB)

    # Separate non-beacon triangles (targets of bake) from beacon triangles (strictly protected!)
    ring_tris = []
    protected_beacon_tris = 0
    for mat, is_em, pos, norm, pid, idx in ring_prims:
        if is_em or "beacon" in mat.lower():
            protected_beacon_tris += len(idx)
            continue
        for tri in idx:
            v = pos[tri]
            fn = np.cross(v[1] - v[0], v[2] - v[0])
            fl = float(np.linalg.norm(fn))
            if fl < 1e-10:
                continue
            fn = fn / fl
            c = (v[0] + v[1] + v[2]) / 3.0
            band = classify_ring_band(c, fn)
            ring_tris.append({
                "mat": mat,
                "verts": v,
                "fn": fn,
                "centroid": c,
                "band": band,
            })

    print(f"[H4c Bake] Non-beacon target triangles: {len(ring_tris)} | Protected beacon triangles: {protected_beacon_tris}")

    # 2. Rasterize local object-space 8-band atlas
    t_rast0 = time.perf_counter()
    pos_buf, nrm_buf, mat_buf, valid_buf, hit_count, chamfer_buf, band_tri_counts = rasterize_ring_atlas(ring_tris)
    t_rast = time.perf_counter() - t_rast0
    valid_px = int((valid_buf > 0).sum())
    multi_hit_px = int((hit_count > 1).sum())
    print(f"[H4c Bake] Rasterized 8-band atlas in {t_rast:.2f}s | valid={valid_px} px | band_tris={band_tri_counts} | multi_hit_internal_overlap={multi_hit_px} px ({100.0*multi_hit_px/max(valid_px,1):.2f}%)")

    # 3. Extract 3D convex bevel & concave groove edges from coupling_ring.glb ONLY
    #    Evaluate smooth Gaussian edge fields on 2x2 subgrid + band-safe dilation & bilinear upsample (4x faster, identically smooth!)
    t_edge0 = time.perf_counter()
    convex_segs, concave_segs = build_edge_features(ring_tris)
    sub_y, sub_x = np.where((valid_buf > 0) & ((np.arange(ATLAS_H)[:, None] % 2 == 0) & (np.arange(ATLAS_W)[None, :] % 2 == 0)))
    pts_sub = pos_buf[sub_y, sub_x]
    bevel_vals = min_dist_to_segments_weighted(pts_sub, convex_segs, SIGMA_CONVEX_M)
    crease_vals = min_dist_to_segments_weighted(pts_sub, concave_segs, SIGMA_CONCAVE_M)

    sh_half = STRIP_H // 2
    bev_sub = np.zeros((ATLAS_H // 2, ATLAS_W // 2), dtype=np.float32)
    cre_sub = np.zeros((ATLAS_H // 2, ATLAS_W // 2), dtype=np.float32)
    v_sub = np.zeros((ATLAS_H // 2, ATLAS_W // 2), dtype=np.uint8)
    bev_sub[sub_y // 2, sub_x // 2] = np.clip(np.maximum(bevel_vals, chamfer_buf[sub_y, sub_x] * 0.65), 0.0, 1.0)
    cre_sub[sub_y // 2, sub_x // 2] = np.clip(crease_vals, 0.0, 1.0)
    v_sub[sub_y // 2, sub_x // 2] = 1
    for b in range(NUM_BANDS):
        y0, y1 = b * sh_half, (b + 1) * sh_half
        wrap_x = b < 7
        for arr in (bev_sub, cre_sub):
            sub_a = arr[y0:y1]
            m = (v_sub[y0:y1] > 0).copy()
            for _ in range(6):
                inv = ~m
                if not np.any(inv):
                    break
                acc = np.zeros_like(sub_a)
                cnt = np.zeros_like(sub_a)
                for dy in (-1, 0, 1):
                    sy = np.clip(np.arange(sh_half) + dy, 0, sh_half - 1)
                    for dx in (-1, 0, 1):
                        if dy == 0 and dx == 0:
                            continue
                        if wrap_x:
                            nm = np.roll(m[sy, :], -dx, axis=1)
                            nv = np.roll(sub_a[sy, :], -dx, axis=1)
                        else:
                            sx = np.clip(np.arange(ATLAS_W // 2) + dx, 0, ATLAS_W // 2 - 1)
                            nm = m[sy, :][:, sx]
                            nv = sub_a[sy, :][:, sx]
                        w = nm.astype(np.float32)
                        acc += nv * w
                        cnt += w
                fill = inv & (cnt > 0)
                if not np.any(fill):
                    break
                sub_a[fill] = acc[fill] / cnt[fill]
                m[fill] = True
            arr[y0:y1] = sub_a

    bevel_map = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    crease_map = np.zeros((ATLAS_H, ATLAS_W), dtype=np.float32)
    for b in range(NUM_BANDS):
        y0h, y1h = b * sh_half, (b + 1) * sh_half
        y0f, y1f = b * STRIP_H, (b + 1) * STRIP_H
        bevel_map[y0f:y1f] = np.array(
            Image.fromarray(np.clip(bev_sub[y0h:y1h] * 255.0, 0, 255).astype(np.uint8)).resize((ATLAS_W, STRIP_H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
        crease_map[y0f:y1f] = np.array(
            Image.fromarray(np.clip(cre_sub[y0h:y1h] * 255.0, 0, 255).astype(np.uint8)).resize((ATLAS_W, STRIP_H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    # Attenuate convex bevel right inside deep concave creases so seams stay razor-clean
    bevel_map *= (1.0 - 0.72 * crease_map)
    t_edge = time.perf_counter() - t_edge0
    print(f"[H4c Bake] Computed 3D bevel ({len(convex_segs)} segs) & crease ({len(concave_segs)} segs) in {t_edge:.2f}s")

    # 4. Build CLEAN single-piece BVH (ONLY coupling_ring.glb — NO climber, NO bay, NO sun!)
    bvh_clean, clean_bvh_tris = build_bvh_from_prims(ring_prims, y_offset=0.0)
    dirs_hemi = generate_fibonacci_cosine_hemisphere(AO_SPP)
    ao_clean, _, n_pts_clean, t_ao_clean = bake_ao_for_texels(
        bvh_clean, pos_buf, nrm_buf, valid_buf, dirs_hemi,
        R_SHORT_M, R_LOCAL_M, W_SHORT, W_LOCAL,
        also_sun_shadow_dir=None,
    )
    print(f"[H4c Bake] Clean single-piece 96-spp BVH AO ({n_pts_clean} pts, {clean_bvh_tris} BVH tris) done in {t_ao_clean:.2f}s")

    # Assemble clean Tier B RGBA8 map (R=AO, G=ConvexBevel, B=ConcaveCrease, A=Validity)
    struct_b = np.zeros((ATLAS_H, ATLAS_W, 4), dtype=np.float32)
    struct_b[..., 0] = ao_clean
    struct_b[..., 1] = bevel_map
    struct_b[..., 2] = crease_map
    struct_b[..., 3] = (valid_buf > 0).astype(np.float32)

    struct_b_dil, mask_dil = dilate_bands(struct_b[..., :3], valid_buf, radius=12)
    struct_b_out = np.zeros((ATLAS_H, ATLAS_W, 4), dtype=np.uint8)
    struct_b_out[..., :3] = np.clip(np.round(struct_b_dil * 255.0), 0, 255).astype(np.uint8)
    struct_b_out[..., 3] = (mask_dil * 255).astype(np.uint8)

    out_b_path = OUT_BAKED / "coupling_ring_struct_B_1024.png"
    Image.fromarray(struct_b_out, mode="RGBA").save(out_b_path, optimize=True)

    # 5. Bake DELIBERATE FAILURE COUNTEREXAMPLE:
    #    Wrongly include climber_body.glb at y=0.0 (pass-through t~4.6s) + fixed sun_default directional shadow!
    bvh_fail, fail_bvh_tris = build_bvh_from_prims(ring_prims + climber_prims, y_offset=0.0)
    ao_fail, sun_fail, _, t_ao_fail = bake_ao_for_texels(
        bvh_fail, pos_buf, nrm_buf, valid_buf, dirs_hemi,
        R_SHORT_M, R_LOCAL_M, W_SHORT, W_LOCAL,
        also_sun_shadow_dir=SUN_DEFAULT_DIR,
    )
    _, sun_ring_only, _, _ = bake_ao_for_texels(
        bvh_clean, pos_buf, nrm_buf, valid_buf, dirs_hemi[:8],
        R_SHORT_M, R_LOCAL_M, W_SHORT, W_LOCAL,
        also_sun_shadow_dir=SUN_DEFAULT_DIR,
    )
    climber_cast_shadow = np.clip(sun_ring_only - sun_fail, 0.0, 1.0)
    climber_ao_delta = np.clip(ao_clean - ao_fail, 0.0, 1.0)
    ao_polluted = np.clip(ao_fail * (1.0 - 0.78 * climber_cast_shadow) - 0.18 * climber_ao_delta, 0.02, 1.0)

    fail_rgb = np.stack([ao_polluted, bevel_map, crease_map], axis=-1)
    fail_dil, fail_mask = dilate_bands(fail_rgb, valid_buf, radius=12)
    fail_out = np.zeros((ATLAS_H, ATLAS_W, 4), dtype=np.uint8)
    fail_out[..., :3] = np.clip(np.round(fail_dil * 255.0), 0, 255).astype(np.uint8)
    fail_out[..., 3] = (fail_mask * 255).astype(np.uint8)

    out_fail_path = OUT_BAKED / "coupling_ring_fail_climber_shadow_1024.png"
    Image.fromarray(fail_out, mode="RGBA").save(out_fail_path, optimize=True)

    # Stats per band for audit transparency
    band_names = [
        "0_top_deck_chamfer",
        "1_bottom_deck_chamfer",
        "2_inner_bore_and_recess",
        "3_outer_armor_and_waist",
        "4_waist_floor_shelves",
        "5_waist_ceiling_shelves",
        "6_outer_tangential_returns",
        "7_rail_anchor_saddles",
    ]
    band_stats = {}
    for b, bname in enumerate(band_names):
        y0, y1 = b * STRIP_H, (b + 1) * STRIP_H
        m = valid_buf[y0:y1] > 0
        if not np.any(m):
            band_stats[bname] = {"valid_px": 0}
            continue
        ao_b = ao_clean[y0:y1][m]
        bv_b = bevel_map[y0:y1][m]
        cr_b = crease_map[y0:y1][m]
        fa_b = ao_polluted[y0:y1][m]
        band_stats[bname] = {
            "triangles": band_tri_counts[b],
            "valid_px": int(m.sum()),
            "clean_ao_mean": round(float(ao_b.mean()), 3),
            "clean_ao_p05": round(float(np.percentile(ao_b, 5)), 3),
            "clean_ao_p95": round(float(np.percentile(ao_b, 95)), 3),
            "bevel_mean": round(float(bv_b.mean()), 3),
            "crease_mean": round(float(cr_b.mean()), 3),
            "fail_ce_ao_drop_max": round(float(np.max(ao_b - fa_b)), 3),
            "fail_ce_ghost_px_gt_0p15": int(((ao_b - fa_b) > 0.15).sum()),
        }

    total_sec = time.perf_counter() - t_start
    clean_only_sec = t_rast + t_edge + t_ao_clean
    manifest = {
        "schema_version": "1.0.0",
        "experiment": "H4c_coupling_ring_local_bake",
        "bake_revision": "v2_full_bore_span_16m",
        "pinned_input_prototype": {
            "path": "exp_elevator_h4/exchange/elevator_h4_v1/prototypes/coupling_ring.glb",
            "sha256": ring_sha,
            "bytes": RING_GLB.stat().st_size,
            "geometry_or_uv_modified": False,
        },
        "counterexample_climber_input_ONLY_for_fail_ce": {
            "path": "exp_elevator_h4/exchange/elevator_h4_v1/prototypes/climber_body.glb",
            "sha256": climber_sha,
            "note": "STRICTLY EXCLUDED from clean B bake; used ONLY to build deliberate climber-shadow failure counterexample!",
        },
        "atlas_spec": {
            "width": ATLAS_W,
            "height": ATLAS_H,
            "format": "RGBA8 PNG (Linear data)",
            "vram_bytes_rgba8_base": ATLAS_W * ATLAS_H * 4,
            "vram_bytes_rgba8_with_mips": int(ATLAS_W * ATLAS_H * 4 * 1.3333333),
            "num_bands": NUM_BANDS,
            "strip_height_px": STRIP_H,
            "gutter_px": GUTTER_PX,
            "coordinate_space": "coupling_ring local object space (vObjPos, normalize(vObjNorm)); independent of world Y, instance count, and camera",
            "channels": {
                "R": "96-spp stratified Fibonacci cosine-weighted local BVH geometric AO (single-piece coupling_ring ONLY)",
                "G": "3D mesh convex bevel / chamfer turn weight",
                "B": "3D mesh concave groove / step crease weight",
                "A": "Valid texel mask with 12px band-safe dilated gutters",
            },
        },
        "occlusion_radii_m": {
            "h3b_reference_NOT_copied_m": 180.0,
            "ring_outer_diameter_m": 24.80,
            "ring_bore_diameter_m": 12.40,
            "ring_bore_diagonal_m": 13.42,
            "ring_axial_thickness_m": 6.80,
            "R_short_crevice_m": R_SHORT_M,
            "R_local_bore_m": R_LOCAL_M,
            "blend_weights": {"short": W_SHORT, "local": W_LOCAL},
            "ao_spp": AO_SPP,
            "sigma_convex_m": SIGMA_CONVEX_M,
            "sigma_concave_m": SIGMA_CONCAVE_M,
        },
        "timing": {
            "clean_B_bake_sec": round(clean_only_sec, 2),
            "clean_B_bake_min": round(clean_only_sec / 60.0, 3),
            "fail_ce_bake_sec": round(t_ao_fail, 2),
            "total_script_sec": round(total_sec, 2),
            "total_script_min": round(total_sec / 60.0, 3),
        },
        "outputs": {
            "clean_B_struct_map": {
                "rel_path": "assets/baked/coupling_ring_struct_B_1024.png",
                "bytes": out_b_path.stat().st_size,
                "sha256": sha256_file(out_b_path),
            },
            "fail_ce_climber_shadow_map": {
                "rel_path": "assets/baked/coupling_ring_fail_climber_shadow_1024.png",
                "bytes": out_fail_path.stat().st_size,
                "sha256": sha256_file(out_fail_path),
            },
        },
        "band_stats": band_stats,
    }

    man_path = OUT_BAKED / "bake_manifest.json"
    man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    # Build visual diagnostic contact board of the baked channels
    P = 420
    BW = P * 4 + 84
    BH = P + 132
    board = Image.new("RGB", (BW, BH), (12, 16, 24))
    dr = ImageDraw.Draw(board)
    f_t = get_font(18)
    f_s = get_font(12)

    dr.text(
        (16, 12),
        f"H4c Single-Piece coupling_ring Local Baked Maps (1024x1024, 8-Band Object Space | R_short={R_SHORT_M}m, R_local={R_LOCAL_M}m, {AO_SPP} spp | Clean Bake: {clean_only_sec:.1f}s)",
        fill=(240, 244, 252), font=f_t,
    )
    dr.text(
        (16, 38),
        f"Clean B PNG: {out_b_path.stat().st_size:,} B (VRAM 4.00 MB base / 5.33 MB mips) | +0 B & +0 re-bake per added ring | Protected Beacons: 96 tris EXCLUDED",
        fill=(140, 225, 175), font=f_s,
    )

    ao_vis = np.stack([struct_b_out[..., 0]] * 3, axis=-1)
    bc_vis = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.uint8)
    bc_vis[..., 0] = struct_b_out[..., 2]
    bc_vis[..., 1] = np.clip(struct_b_out[..., 1].astype(int) + (struct_b_out[..., 2].astype(int) // 3), 0, 255).astype(np.uint8)
    bc_vis[..., 2] = struct_b_out[..., 1]
    ghost_delta = np.clip((struct_b_out[..., 0].astype(int) - fail_out[..., 0].astype(int)) * 2, 0, 255).astype(np.uint8)
    fail_vis = np.zeros((ATLAS_H, ATLAS_W, 3), dtype=np.uint8)
    fail_vis[..., 0] = np.clip(fail_out[..., 0].astype(int) // 2 + ghost_delta.astype(int), 0, 255).astype(np.uint8)
    fail_vis[..., 1] = fail_out[..., 0] // 2
    fail_vis[..., 2] = fail_out[..., 0] // 2

    panels = [
        ("1) Clean B — Local BVH AO (R channel)", ao_vis,
         "Single-piece coupling_ring ONLY; Bands 0-7 (top to bottom)"),
        ("2) Clean B — Bevel (Cyan) & Groove (Orange)", bc_vis,
         "True 3D chamfer turns + concave waist/bore/saddle grooves"),
        ("3) Clean B — Raw RGBA Composite (RGB)", struct_b_out[..., :3],
         f"PNG {out_b_path.stat().st_size/1024:.1f} KB | SHA {manifest['outputs']['clean_B_struct_map']['sha256'][:12]}"),
        ("4) Fail CE — Baked Climber Ghost Shadow (Red)", fail_vis,
         "Wrongly bakes climber@y=0 + sun_default into ring!"),
    ]
    for i, (title, arr, sub) in enumerate(panels):
        ox = 16 + i * (P + 16)
        oy = 66
        im = Image.fromarray(arr).resize((P, P), Image.Resampling.BILINEAR)
        board.paste(im, (ox, oy))
        dr.rectangle([ox, oy, ox + P, oy + P], outline=(70, 90, 120))
        for b in range(1, NUM_BANDS):
            by = oy + int(b * P / NUM_BANDS)
            dr.line([(ox, by), (ox + P, by)], fill=(50, 65, 90), width=1)
        dr.text((ox + 2, oy + P + 6), title, fill=(235, 240, 250), font=f_s)
        dr.text((ox + 2, oy + P + 24), sub, fill=(165, 185, 212), font=f_s)

    out_board = DELIV / "board_coupling_ring_baked_maps.png"
    board.save(out_board)
    print(json.dumps({"timing": manifest["timing"], "outputs": manifest["outputs"], "band_stats": band_stats}, indent=2))
    print("Saved:", out_b_path)
    print("Saved:", out_fail_path)
    print("Saved:", out_board)


if __name__ == "__main__":
    main()
