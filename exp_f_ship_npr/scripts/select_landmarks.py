#!/usr/bin/env python3
"""Select deterministic surface tracking landmarks (plank, gunwale, UV-seam) and validate open-water trajectories."""
import json
import math
import os
import struct
from collections import defaultdict
from PIL import Image

EXP_DIR = "/home/antigravity/exp_f_ship_npr"
REF_REPO = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/57a24932-f907-4ee0-8d68-d771be78e053/scratch/starfire_ref"
GLB_PATH = os.path.join(EXP_DIR, "assets/hero_ship_lod.glb")
OBJ_ID_PATH = os.path.join(REF_REPO, "exp_concept_proxy/assets/l3/l3_object_id.png")


def load_glb_mesh(path: str):
    data = open(path, "rb").read()
    c0_len, _ = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20 : 20 + c0_len].decode("utf-8"))
    bin_off = 20 + c0_len
    c1_len, _ = struct.unpack_from("<II", data, bin_off)
    bin_data = data[bin_off + 8 : bin_off + 8 + c1_len]

    def read_acc(acc_idx):
        acc = gltf["accessors"][acc_idx]
        bv = gltf["bufferViews"][acc["bufferView"]]
        off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        fmt_map = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
        cnt_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
        ncomp = cnt_map[acc["type"]]
        f = fmt_map[acc["componentType"]]
        stride = bv.get("byteStride") or (struct.calcsize(f) * ncomp)
        out = []
        for i in range(acc["count"]):
            vals = struct.unpack_from("<" + f * ncomp, bin_data, off + i * stride)
            out.append(vals[0] if ncomp == 1 else vals)
        return out

    prim = gltf["meshes"][0]["primitives"][0]
    pos = read_acc(prim["attributes"]["POSITION"])
    nrm = read_acc(prim["attributes"]["NORMAL"])
    uv = read_acc(prim["attributes"]["TEXCOORD_0"])
    idx = read_acc(prim["indices"])
    return pos, nrm, uv, idx


def vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vec_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def vec_len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def vec_norm(a):
    l = vec_len(a)
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 1.0, 0.0)


def select_landmarks(pos, nrm, uv, idx):
    # Identify UV seam 3D positions
    pos_uvs = defaultdict(set)
    for vi, p in enumerate(pos):
        k = (round(p[0], 4), round(p[1], 4), round(p[2], 4))
        pos_uvs[k].add((round(uv[vi][0], 3), round(uv[vi][1], 3)))
    seam_keys = {k for k, s in pos_uvs.items() if len(s) > 1}

    # Build candidate triangles with decent area and outward hull normals
    tris = []
    ntris = len(idx) // 3
    for ti in range(ntris):
        i0, i1, i2 = idx[3 * ti], idx[3 * ti + 1], idx[3 * ti + 2]
        p0, p1, p2 = pos[i0], pos[i1], pos[i2]
        n0, n1, n2 = nrm[i0], nrm[i1], nrm[i2]
        u0, u1, u2 = uv[i0], uv[i1], uv[i2]
        e1 = vec_sub(p1, p0)
        e2 = vec_sub(p2, p0)
        cr = vec_cross(e1, e2)
        area = 0.5 * vec_len(cr)
        if area < 6e-5:
            continue
        fn = vec_norm(cr)
        cx = (p0[0] + p1[0] + p2[0]) / 3.0
        cy = (p0[1] + p1[1] + p2[1]) / 3.0
        cz = (p0[2] + p1[2] + p2[2]) / 3.0
        an = vec_norm((n0[0] + n1[0] + n2[0], n0[1] + n1[1] + n2[1], n0[2] + n1[2] + n2[2]))
        # Check outward radial alignment on hull (so we pick exterior visible planks, not interior faces!)
        outward_z = cz * an[2]
        # Count how many vertices lie on UV seams
        seam_verts = sum(
            1
            for p in (p0, p1, p2)
            if (round(p[0], 4), round(p[1], 4), round(p[2], 4)) in seam_keys
        )
        tris.append({
            "triIdx": ti,
            "vIdx": [i0, i1, i2],
            "bary": [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0],
            "objPos": [round(cx, 6), round(cy, 6), round(cz, 6)],
            "objNormal": [round(an[0], 6), round(an[1], 6), round(an[2], 6)],
            "faceNormal": [round(fn[0], 6), round(fn[1], 6), round(fn[2], 6)],
            "area": area,
            "seamVerts": seam_verts,
            "outwardZ": outward_z,
            "uvCenter": [round((u0[0] + u1[0] + u2[0]) / 3.0, 5), round((u0[1] + u1[1] + u2[1]) / 3.0, 5)],
            "vertsPos": [[round(v, 6) for v in p0], [round(v, 6) for v in p1], [round(v, 6) for v in p2]],
        })

    def pick_closest(pool, targets, category, used_tris, min_dist=0.06):
        chosen = []
        for idx_t, (tx, ty, tz, side_sign, label) in enumerate(targets):
            best = None
            best_score = 1e9
            for t in pool:
                if t["triIdx"] in used_tris:
                    continue
                px, py, pz = t["objPos"]
                if side_sign != 0 and pz * side_sign <= 0.04:
                    continue
                if any(math.dist(t["objPos"], c["objPos"]) < min_dist for c in chosen):
                    continue
                d = math.sqrt((px - tx) ** 2 + (py - ty) ** 2 + (pz - tz) ** 2)
                # Prefer larger triangles slightly
                score = d - min(t["area"], 5e-4) * 20.0
                if score < best_score:
                    best_score = score
                    best = t
            if best:
                used_tris.add(best["triIdx"])
                entry = dict(best)
                entry["id"] = f"{category}_{idx_t+1:02d}"
                entry["category"] = category
                entry["label"] = label
                # Place UV-seam landmarks closer to seam vertex (bary [0.6, 0.2, 0.2]) if category == uv_seam
                if category == "uv_seam":
                    # Find vertex on seam
                    sv_local = 0
                    for k_loc, vp in enumerate(best["vertsPos"]):
                        if (round(vp[0], 4), round(vp[1], 4), round(vp[2], 4)) in seam_keys:
                            sv_local = k_loc
                            break
                    b = [0.2, 0.2, 0.2]
                    b[sv_local] = 0.6
                    entry["bary"] = b
                    v0, v1, v2 = best["vertsPos"]
                    entry["objPos"] = [
                        round(b[0] * v0[c] + b[1] * v1[c] + b[2] * v2[c], 6)
                        for c in range(3)
                    ]
                chosen.append(entry)
        return chosen

    used = set()
    # 1. Hull planks (船板): exterior side planking, y in [0.055, 0.13], |nz| > 0.55, outwardZ > 0.04
    plank_pool = [
        t for t in tris
        if 0.055 <= t["objPos"][1] <= 0.135
        and abs(t["objNormal"][2]) > 0.55
        and t["outwardZ"] > 0.04
        and abs(t["objPos"][2]) > 0.08
    ]
    plank_targets = [
        (-0.26, 0.09, 0.12, +1, "starboard_aft_plank"),
        (-0.08, 0.085, 0.14, +1, "starboard_mid_aft_plank"),
        (+0.10, 0.09, 0.14, +1, "starboard_mid_fore_plank"),
        (+0.28, 0.10, 0.11, +1, "starboard_fore_plank"),
        (-0.26, 0.09, -0.12, -1, "port_aft_plank"),
        (-0.08, 0.085, -0.14, -1, "port_mid_aft_plank"),
        (+0.10, 0.09, -0.14, -1, "port_mid_fore_plank"),
        (+0.28, 0.10, -0.11, -1, "port_fore_plank"),
    ]
    planks = pick_closest(plank_pool, plank_targets, "plank", used)

    # 2. Gunwale (舷缘): upper hull rail / bulwark, y in [0.135, 0.21], |z| > 0.08, outward facing
    gunwale_pool = [
        t for t in tris
        if 0.135 <= t["objPos"][1] <= 0.215
        and abs(t["objPos"][2]) > 0.08
        and (t["outwardZ"] > 0.02 or t["objNormal"][1] > 0.4)
    ]
    gunwale_targets = [
        (-0.30, 0.165, 0.12, +1, "starboard_aft_gunwale"),
        (0.00, 0.155, 0.135, +1, "starboard_mid_gunwale"),
        (+0.30, 0.165, 0.11, +1, "starboard_fore_gunwale"),
        (-0.30, 0.165, -0.12, -1, "port_aft_gunwale"),
        (0.00, 0.155, -0.135, -1, "port_mid_gunwale"),
        (+0.30, 0.165, -0.11, -1, "port_fore_gunwale"),
    ]
    gunwales = pick_closest(gunwale_pool, gunwale_targets, "gunwale", used)

    # 3. UV seam landmarks (UV 接缝附近): triangles with seamVerts >= 2 on visible exterior hull/deck/superstructure
    seam_pool = [
        t for t in tris
        if t["seamVerts"] >= 2
        and 0.06 <= t["objPos"][1] <= 0.22
        and ((t["outwardZ"] > 0.03 and abs(t["objPos"][2]) > 0.08) or t["objNormal"][1] > 0.6)
    ]
    seam_targets = [
        (-0.18, 0.11, 0.135, +1, "starboard_aft_uv_seam"),
        (+0.18, 0.11, 0.135, +1, "starboard_fore_uv_seam"),
        (-0.18, 0.11, -0.135, -1, "port_aft_uv_seam"),
        (+0.18, 0.11, -0.135, -1, "port_fore_uv_seam"),
        (-0.36, 0.14, 0.09, +1, "stern_quarter_uv_seam"),
        (+0.36, 0.14, -0.09, -1, "bow_quarter_uv_seam"),
        (0.00, 0.12, 0.00, 0, "midship_deck_uv_seam"),
        (-0.20, 0.12, 0.00, 0, "aft_deck_uv_seam"),
    ]
    seams = pick_closest(seam_pool, seam_targets, "uv_seam", used, min_dist=0.05)

    all_lm = planks + gunwales + seams
    print(f"Selected landmarks: plank={len(planks)}, gunwale={len(gunwales)}, uv_seam={len(seams)}, total={len(all_lm)}")
    return {
        "total_triangles": ntris,
        "unique_3d_positions": len(pos_uvs),
        "uv_seam_3d_positions": len(seam_keys),
        "uv_seam_ratio": round(len(seam_keys) / len(pos_uvs), 4),
        "landmarks": all_lm,
    }


def validate_harbor_water_trajectories(pos):
    """Verify exact Harbor C 29mm unobstructed open-water placement using l3_object_id.png (ID==2)."""
    oid_im = Image.open(OBJ_ID_PATH)
    w, h = oid_im.size
    oid_px = oid_im.load()

    # Extract waterline footprint points of ship at Z_world = 0 (P_gltf.y * 9.0 - 0.36 ~= 0 => P_gltf.y ~= 0.04)
    wl_pts = [(p[0] * 9.0, p[2] * 9.0) for p in pos if abs(p[1] * 9.0 - 0.36) < 0.12]
    # Subsample boundary convex hull / sparse set for fast check
    wl_pts = wl_pts[:: max(1, len(wl_pts) // 200)]

    # Exact Harbor C 29mm camera
    f = (29.0 / 36.0) * 1344.0  # 1082.666667
    cam_h = 6.0
    pitch = math.radians(4.9)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cx, cy = 672.0, 378.0

    def project(wx, wy, wz):
        dz = wz - cam_h
        D = cp * wy - sp * dz
        u = cx + f * wx / D
        v = cy - f * (sp * wy + cp * dz) / D
        return u, v, D

    def check_pose(name, px, py, yaw_rad):
        dx, dy = math.cos(yaw_rad), math.sin(yaw_rad)
        non_water = 0
        oob = 0
        umin, umax, vmin, vmax = 1e9, -1e9, 1e9, -1e9
        for lx, lz in wl_pts:
            wx = px + dx * lx + dy * lz
            wy = py + dy * lx - dx * lz
            u, v, D = project(wx, wy, 0.0)
            umin, umax = min(umin, u), max(umax, u)
            vmin, vmax = min(vmin, v), max(vmax, v)
            iu, iv = int(round(u)), int(round(v))
            if not (0 <= iu < w and 0 <= iv < h):
                oob += 1
            elif oid_px[iu, iv] != 2:
                non_water += 1
        # Also check full ship 3D bbox projection inside frame (including masthead z=5.84m)
        full_oob = 0
        fumin, fumax, fvmin, fvmax = 1e9, -1e9, 1e9, -1e9
        for bx in (-4.5, 4.5):
            for bz in (-2.38, 2.38):
                for wz in (0.0, 5.84):
                    wx = px + dx * bx + dy * bz
                    wy = py + dy * bx - dx * bz
                    u, v, D = project(wx, wy, wz)
                    fumin, fumax = min(fumin, u), max(fumax, u)
                    fvmin, fvmax = min(fvmin, v), max(fvmax, v)
                    if not (10 <= u <= w - 10 and 10 <= v <= h - 10):
                        full_oob += 1
        return {
            "name": name,
            "wl_non_water": non_water,
            "wl_oob": oob,
            "full_bbox_oob": full_oob,
            "wl_rect": [round(umin, 1), round(vmin, 1), round(umax - umin, 1), round(vmax - vmin, 1)],
            "full_rect": [round(fumin, 1), round(fvmin, 1), round(fumax - fumin, 1), round(fvmax - fvmin, 1)],
        }

    # Test 1: Harbor Stress (360 deg turn + slight open-water translation in Right-of-Dock Open Harbor Basin)
    # Try center moving from (8.8, 27.0) to (10.6, 25.0) across t in [1, 6]
    stress_bad = 0
    stress_widths = []
    for k in range(37):
        s = k / 36.0
        px = 9.0 + 1.8 * (s - 0.5)   # 8.1 -> 9.9
        py = 26.8 - 1.4 * s           # 26.8 -> 25.4
        yaw = math.radians(-115.0 + 360.0 * s)
        res = check_pose(f"stress_{k}", px, py, yaw)
        if res["wl_non_water"] > 0 or res["wl_oob"] > 0 or res["full_bbox_oob"] > 0:
            stress_bad += 1
            if stress_bad <= 5:
                print("  STRESS WARN:", res)
        stress_widths.append(res["full_rect"][2])
    print(f"Harbor Stress check (37 poses): bad={stress_bad}, full_width_1344=[{min(stress_widths):.1f}, {max(stress_widths):.1f}] px")

    # Test 2: Harbor Realistic Cruise (gentle ~30 deg turn at realistic ~1.5 m/s in open channel -> right basin)
    # Quadratic Bezier from P0=(3.6, 36.5) -> P1=(7.8, 30.8) -> P2=(9.4, 24.5)
    cruise_bad = 0
    cruise_widths = []
    for k in range(31):
        s = k / 30.0
        # smoothstep ease-in-out
        e = s * s * (3.0 - 2.0 * s)
        p0, p1, p2 = (3.6, 36.5), (7.8, 30.8), (9.4, 24.5)
        px = (1 - e) ** 2 * p0[0] + 2 * (1 - e) * e * p1[0] + e ** 2 * p2[0]
        py = (1 - e) ** 2 * p0[1] + 2 * (1 - e) * e * p1[1] + e ** 2 * p2[1]
        # tangent derivative wrt e
        tx = 2 * (1 - e) * (p1[0] - p0[0]) + 2 * e * (p2[0] - p1[0])
        ty = 2 * (1 - e) * (p1[1] - p0[1]) + 2 * e * (p2[1] - p1[1])
        yaw = math.atan2(ty, tx)
        res = check_pose(f"cruise_{k}", px, py, yaw)
        if res["wl_non_water"] > 0 or res["wl_oob"] > 0 or res["full_bbox_oob"] > 0:
            cruise_bad += 1
            if cruise_bad <= 5:
                print("  CRUISE WARN:", res)
        cruise_widths.append(res["full_rect"][2])
    # Report start/end yaw deg and total path length
    yaw0 = math.degrees(math.atan2(30.8 - 36.5, 7.8 - 3.6))
    yaw1 = math.degrees(math.atan2(24.5 - 30.8, 9.4 - 7.8))
    print(f"Harbor Cruise check (31 poses): bad={cruise_bad}, yaw={yaw0:.1f}° -> {yaw1:.1f}° (delta={yaw1-yaw0:+.1f}°), full_width_1344=[{min(cruise_widths):.1f}, {max(cruise_widths):.1f}] px")


def main():
    pos, nrm, uv, idx = load_glb_mesh(GLB_PATH)
    lm_data = select_landmarks(pos, nrm, uv, idx)
    out_path = os.path.join(EXP_DIR, "logs/landmarks.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(lm_data, f, indent=2, ensure_ascii=False)
    print(f"Wrote {out_path}")
    validate_harbor_water_trajectories(pos)


if __name__ == "__main__":
    main()
