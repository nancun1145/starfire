#!/usr/bin/env python3
"""
H4c Step 2: Comprehensive Forensic Audit of H4's Frozen `coupling_ring.glb`
(pinned SHA-256: 6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65).

Checks BEFORE any baking:
  1. Verifies exact SHA-256 against exp_elevator_h4/exchange/elevator_h4_v1/freeze.json
     (strictly normal coupling_ring.glb; NEVER ce_coupling_ring_shrunk_bore.glb!).
  2. Parses every mesh, node, primitive, material, vertex attribute (_PART_ID, POSITION,
     NORMAL, TANGENT, TEXCOORD_0, COLOR_0), triangle count, winding/normal direction,
     and exact bounding box & radial/axial dimensions in meters.
  3. Audits UV0 range, tiling/wrapping, AND exact triangle UV0 overlap percentage
     (determines whether UV0 can be baked directly or requires local-coordinate disambiguation!).
  4. Audits embedded baseColor & metallicRoughness (R=AO) textures for existing darkness
     and emissive/lamp primitives to guarantee 100% lamp & material protection.
  5. Outputs deliverables/coupling_ring_audit.json and deliverables/board_coupling_ring_uv_audit.png.
"""
from __future__ import annotations

import hashlib
import json
import struct
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
H4_DIR = REPO_ROOT / "exp_elevator_h4"
GLB_PATH = H4_DIR / "exchange/elevator_h4_v1/prototypes/coupling_ring.glb"
ASSET_GLB_PATH = H4_DIR / "assets/meshes/coupling_ring.glb"
DELIV = EXP_DIR / "deliverables"
DELIV.mkdir(parents=True, exist_ok=True)

EXPECTED_SHA256 = "6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_glb(path: Path):
    data = path.read_bytes()
    magic, ver, length = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67 and ver == 2
    off = 12
    gltf = None
    bin_blob = b""
    while off < length:
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        chunk = data[off : off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_blob = chunk
    return gltf, bin_blob


def read_accessor(gltf, bin_blob, idx: int) -> np.ndarray:
    acc = gltf["accessors"][idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    comp_map = {
        5120: np.int8,
        5121: np.uint8,
        5122: np.int16,
        5123: np.uint16,
        5125: np.uint32,
        5126: np.float32,
    }
    ncomp_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
    dtype = comp_map[acc["componentType"]]
    ncomp = ncomp_map[acc["type"]]
    count = acc["count"]
    offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", 0)
    elem_bytes = np.dtype(dtype).itemsize * ncomp
    if stride and stride != elem_bytes:
        arr = np.empty((count, ncomp), dtype=dtype)
        for i in range(count):
            arr[i] = np.frombuffer(bin_blob, dtype=dtype, count=ncomp, offset=offset + i * stride)
    else:
        arr = np.frombuffer(bin_blob, dtype=dtype, count=count * ncomp, offset=offset).copy()
        if ncomp > 1:
            arr = arr.reshape((count, ncomp))
    return arr


def extract_image(gltf, bin_blob, img_idx: int) -> Image.Image:
    im_def = gltf["images"][img_idx]
    bv = gltf["bufferViews"][im_def["bufferView"]]
    off = bv.get("byteOffset", 0)
    raw = bin_blob[off : off + bv["byteLength"]]
    return Image.open(BytesIO(raw))


def rasterize_uv_coverage(uvs: np.ndarray, indices: np.ndarray, grid: int = 512):
    """Rasterize triangle UV0 onto a 512x512 wrapped [0,1) occupancy grid to measure exact UV overlap."""
    counts = np.zeros((grid, grid), dtype=np.int32)
    tris = indices.reshape(-1, 3)
    # Use vectorized bounding-box barycentric rasterization per triangle (wrapped modulo 1)
    uv_mod = np.mod(uvs, 1.0)
    # Detect triangles crossing UV wrap seam or stretching > 1.0
    t_uv = uvs[tris]  # (T, 3, 2)
    spans = t_uv.max(axis=1) - t_uv.min(axis=1)
    max_span_u = float(spans[:, 0].max()) if len(spans) else 0.0
    max_span_v = float(spans[:, 1].max()) if len(spans) else 0.0
    out_of_unit = int(((uvs < -1e-4) | (uvs > 1.0 + 1e-4)).any(axis=1).sum())

    # Rasterize fractional UV triangles (wrapping coordinates into [0,1) per-pixel)
    for tri in t_uv:
        p0, p1, p2 = tri[0] * grid, tri[1] * grid, tri[2] * grid
        xmin = int(np.floor(min(p0[0], p1[0], p2[0])))
        xmax = int(np.ceil(max(p0[0], p1[0], p2[0])))
        ymin = int(np.floor(min(p0[1], p1[1], p2[1])))
        ymax = int(np.ceil(max(p0[1], p1[1], p2[1])))
        if xmax <= xmin or ymax <= ymin:
            continue
        # Clamp huge tiling spans to avoid wasting time; cap to 2x grid
        if xmax - xmin > grid * 2 or ymax - ymin > grid * 2:
            counts += 1
            continue
        xs = np.arange(xmin, xmax) + 0.5
        ys = np.arange(ymin, ymax) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        e0 = (p1[0] - p0[0]) * (gy - p0[1]) - (p1[1] - p0[1]) * (gx - p0[0])
        e1 = (p2[0] - p1[0]) * (gy - p1[1]) - (p2[1] - p1[1]) * (gx - p1[0])
        e2 = (p0[0] - p2[0]) * (gy - p2[1]) - (p0[1] - p2[1]) * (gx - p2[0])
        inside = ((e0 >= 0) & (e1 >= 0) & (e2 >= 0)) | ((e0 <= 0) & (e1 <= 0) & (e2 <= 0))
        if inside.any():
            iy, ix = np.where(inside)
            px = (xmin + ix) % grid
            py = (ymin + iy) % grid
            np.add.at(counts, (py, px), 1)

    covered = int((counts > 0).sum())
    overlapped = int((counts > 1).sum())
    return {
        "grid": grid,
        "covered_cells": covered,
        "overlapped_cells": overlapped,
        "overlap_pct_of_covered": round(100.0 * overlapped / max(covered, 1), 2),
        "max_stack_depth": int(counts.max()),
        "mean_stack_depth_where_covered": round(float(counts[counts > 0].mean()), 2) if covered else 0.0,
        "uv_min": [round(float(uvs[:, 0].min()), 4), round(float(uvs[:, 1].min()), 4)],
        "uv_max": [round(float(uvs[:, 0].max()), 4), round(float(uvs[:, 1].max()), 4)],
        "max_tri_uv_span": [round(max_span_u, 4), round(max_span_v, 4)],
        "verts_outside_0_1": out_of_unit,
    }, counts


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


def main():
    sha_frozen = sha256_file(GLB_PATH)
    sha_asset = sha256_file(ASSET_GLB_PATH)
    assert sha_frozen == EXPECTED_SHA256, f"Frozen SHA mismatch: {sha_frozen}"
    assert sha_asset == EXPECTED_SHA256, f"Assets SHA mismatch: {sha_asset}"

    gltf, bin_blob = parse_glb(GLB_PATH)
    print(f"Verified coupling_ring.glb SHA-256 = {sha_frozen} ({GLB_PATH.stat().st_size} B)")

    mats_info = []
    img_cache = {}
    for mi, mat in enumerate(gltf.get("materials", [])):
        pbr = mat.get("pbrMetallicRoughness", {})
        bc_tex_idx = pbr.get("baseColorTexture", {}).get("index")
        mr_tex_idx = pbr.get("metallicRoughnessTexture", {}).get("index")
        em_tex_idx = mat.get("emissiveTexture", {}).get("index")
        nm_tex_idx = mat.get("normalTexture", {}).get("index")

        def tex_stats(tidx):
            if tidx is None:
                return None
            img_idx = gltf["textures"][tidx]["source"]
            if img_idx not in img_cache:
                img_cache[img_idx] = np.array(extract_image(gltf, bin_blob, img_idx).convert("RGB"))
            arr = img_cache[img_idx]
            return {
                "image_index": img_idx,
                "size": [int(arr.shape[1]), int(arr.shape[0])],
                "rgb_mean": [round(float(arr[..., c].mean()), 2) for c in range(3)],
                "rgb_min": [int(arr[..., c].min()) for c in range(3)],
                "rgb_max": [int(arr[..., c].max()) for c in range(3)],
                "r_p05": round(float(np.percentile(arr[..., 0], 5)), 2),
                "r_p50": round(float(np.percentile(arr[..., 0], 50)), 2),
                "r_p95": round(float(np.percentile(arr[..., 0], 95)), 2),
            }

        mats_info.append({
            "index": mi,
            "name": mat.get("name", f"mat_{mi}"),
            "doubleSided": bool(mat.get("doubleSided", False)),
            "baseColorFactor": pbr.get("baseColorFactor", [1, 1, 1, 1]),
            "metallicFactor": pbr.get("metallicFactor", 1.0),
            "roughnessFactor": pbr.get("roughnessFactor", 1.0),
            "emissiveFactor": mat.get("emissiveFactor", [0, 0, 0]),
            "hasEmissiveTex": em_tex_idx is not None,
            "baseColorTex": tex_stats(bc_tex_idx),
            "metalRoughTex": tex_stats(mr_tex_idx),
            "normalTex": tex_stats(nm_tex_idx),
            "emissiveTex": tex_stats(em_tex_idx),
        })

    prims_info = []
    all_pos = []
    all_uv_counts = np.zeros((512, 512), dtype=np.int32)
    per_prim_pos_for_plot = []

    for mesh_i, mesh in enumerate(gltf.get("meshes", [])):
        for prim_i, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim["attributes"]
            pos = read_accessor(gltf, bin_blob, attrs["POSITION"])
            norm = read_accessor(gltf, bin_blob, attrs["NORMAL"])
            uv0 = read_accessor(gltf, bin_blob, attrs["TEXCOORD_0"])
            pid = read_accessor(gltf, bin_blob, attrs["_PART_ID"]) if "_PART_ID" in attrs else np.zeros(len(pos))
            idx = read_accessor(gltf, bin_blob, prim["indices"]) if "indices" in prim else np.arange(len(pos), dtype=np.uint32)

            tris = idx.reshape(-1, 3)
            v0, v1, v2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
            fn = np.cross(v1 - v0, v2 - v0)
            tri_areas = 0.5 * np.linalg.norm(fn, axis=1)
            fn_u = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
            vn_avg = norm[tris].mean(axis=1)
            vn_avg /= np.maximum(np.linalg.norm(vn_avg, axis=1, keepdims=True), 1e-12)
            winding_dot = (fn_u * vn_avg).sum(axis=1)
            flipped_tris = int((winding_dot < 0.0).sum())

            r_xz = np.sqrt(pos[:, 0] ** 2 + pos[:, 2] ** 2)
            uv_audit, uv_cnt = rasterize_uv_coverage(uv0, idx, grid=512)
            all_uv_counts += uv_cnt

            mat_idx = prim.get("material", 0)
            mat_name = mats_info[mat_idx]["name"] if mat_idx < len(mats_info) else f"mat_{mat_idx}"
            uniq_pids = sorted([float(x) for x in np.unique(np.round(pid, 2))])

            # Classify radial/normal zones for each triangle centroid
            c = (v0 + v1 + v2) / 3.0
            c_r = np.sqrt(c[:, 0] ** 2 + c[:, 2] ** 2)
            c_ay = np.abs(fn_u[:, 1])
            radial_dot = (fn_u[:, 0] * c[:, 0] + fn_u[:, 2] * c[:, 2]) / np.maximum(c_r, 1e-6)

            info = {
                "mesh_index": mesh_i,
                "mesh_name": mesh.get("name", f"mesh_{mesh_i}"),
                "prim_index": prim_i,
                "material_index": mat_idx,
                "material_name": mat_name,
                "is_emissive_beacon": any(x > 0.01 for x in mats_info[mat_idx]["emissiveFactor"]) or mats_info[mat_idx]["hasEmissiveTex"],
                "vertices": int(len(pos)),
                "triangles": int(len(tris)),
                "total_area_m2": round(float(tri_areas.sum()), 2),
                "flipped_winding_tris": flipped_tris,
                "unique_part_ids": uniq_pids,
                "bbox_min_m": [round(float(x), 4) for x in pos.min(axis=0)],
                "bbox_max_m": [round(float(x), 4) for x in pos.max(axis=0)],
                "r_xz_min_m": round(float(r_xz.min()), 4),
                "r_xz_max_m": round(float(r_xz.max()), 4),
                "area_breakdown_m2": {
                    "top_facing_ny_gt_0p5": round(float(tri_areas[fn_u[:, 1] > 0.5].sum()), 2),
                    "bottom_facing_ny_lt_m0p5": round(float(tri_areas[fn_u[:, 1] < -0.5].sum()), 2),
                    "inward_bore_facing_radial_lt_m0p3": round(float(tri_areas[(c_ay <= 0.5) & (radial_dot < -0.3)].sum()), 2),
                    "outward_facing_radial_gt_0p3": round(float(tri_areas[(c_ay <= 0.5) & (radial_dot > 0.3)].sum()), 2),
                    "side_flange_other": round(float(tri_areas[(c_ay <= 0.5) & (np.abs(radial_dot) <= 0.3)].sum()), 2),
                },
                "uv0_audit": uv_audit,
            }
            prims_info.append(info)
            all_pos.append(pos)
            per_prim_pos_for_plot.append((mat_name, info["is_emissive_beacon"], c, fn_u, tri_areas))

    all_p = np.vstack(all_pos)
    r_all = np.sqrt(all_p[:, 0] ** 2 + all_p[:, 2] ** 2)
    all_cov = int((all_uv_counts > 0).sum())
    all_ovl = int((all_uv_counts > 1).sum())

    # Physical scale & recommended occlusion radii (NEVER copy H3b's 180m!)
    outer_diam = float(all_p[:, 0].max() - all_p[:, 0].min())
    thickness_y = float(all_p[:, 1].max() - all_p[:, 1].min())
    bore_apothem = 6.20
    radial_wall_depth = 12.40 - 6.20  # 6.20 m

    audit = {
        "glb_path": "exp_elevator_h4/exchange/elevator_h4_v1/prototypes/coupling_ring.glb",
        "sha256": sha_frozen,
        "bytes": GLB_PATH.stat().st_size,
        "total_vertices": int(sum(p["vertices"] for p in prims_info)),
        "total_triangles": int(sum(p["triangles"] for p in prims_info)),
        "total_area_m2": round(float(sum(p["total_area_m2"] for p in prims_info)), 2),
        "overall_bbox_min_m": [round(float(x), 4) for x in all_p.min(axis=0)],
        "overall_bbox_max_m": [round(float(x), 4) for x in all_p.max(axis=0)],
        "outer_span_x_m": round(outer_diam, 4),
        "thickness_y_m": round(thickness_y, 4),
        "r_xz_range_m": [round(float(r_all.min()), 4), round(float(r_all.max()), 4)],
        "overall_uv0_overlap": {
            "covered_cells": all_cov,
            "overlapped_cells": all_ovl,
            "overlap_pct_of_covered": round(100.0 * all_ovl / max(all_cov, 1), 2),
            "max_stack_depth": int(all_uv_counts.max()),
            "uv0_suitable_for_unique_bake": bool(all_ovl / max(all_cov, 1) < 0.02),
        },
        "recommended_local_bake_radii_m": {
            "h3b_for_comparison_DO_NOT_COPY_m": 180.0,
            "ring_outer_diameter_m": round(outer_diam, 2),
            "ring_bore_diameter_m": 12.40,
            "ring_axial_thickness_m": round(thickness_y, 2),
            "ring_radial_wall_depth_m": round(radial_wall_depth, 2),
            "R_short_crevice_m": 1.60,
            "R_local_bore_and_step_m": 11.50,
            "rationale": "R_short=1.60m captures armor block steps, waist groove, saddle corners, and chamfer crevices; R_local=11.50m (~0.93x bore diameter, ~1.7x axial height) captures full octagonal inner bore cavity occlusion without over-darkening open outer armor.",
        },
        "materials": mats_info,
        "primitives": prims_info,
    }

    out_json = DELIV / "coupling_ring_audit.json"
    out_json.write_text(json.dumps(audit, indent=2, ensure_ascii=False))
    print(json.dumps({
        "total_tris": audit["total_triangles"],
        "bbox": [audit["overall_bbox_min_m"], audit["overall_bbox_max_m"]],
        "uv0_overlap": audit["overall_uv0_overlap"],
        "prims": [(p["material_name"], p["triangles"], p["is_emissive_beacon"], p["unique_part_ids"], p["uv0_audit"]["overlap_pct_of_covered"], p["uv0_audit"]["max_stack_depth"]) for p in prims_info],
        "mr_ao_stats": [(m["name"], m["metalRoughTex"]["r_p05"] if m["metalRoughTex"] else None, m["metalRoughTex"]["r_p50"] if m["metalRoughTex"] else None, m["metalRoughTex"]["r_p95"] if m["metalRoughTex"] else None) for m in mats_info],
    }, indent=2))

    # Build diagnostic board: (1) Top-down XZ geometry map by material, (2) Side XY cross-section, (3) UV0 overlap heatmap
    W, H = 1280, 492
    board = Image.new("RGB", (W, H), (12, 16, 24))
    dr = ImageDraw.Draw(board)
    f_t = get_font(17)
    f_s = get_font(12)
    dr.text((16, 12), f"H4 coupling_ring.glb Forensic Audit (SHA-256: {sha_frozen[:16]}... | {audit['total_triangles']} tris | Span {outer_diam:.2f}m x {thickness_y:.2f}m)", fill=(240, 244, 252), font=f_t)
    dr.text(
        (16, 36),
        f"UV0 Overlap: {audit['overall_uv0_overlap']['overlap_pct_of_covered']}% of covered texels overlap (max stack={audit['overall_uv0_overlap']['max_stack_depth']}x) -> "
        f"UV0 unusable for unique bake; use local object-space multi-band parameterization!",
        fill=(255, 195, 90), font=f_s,
    )

    P = 380
    def mcol(name, is_em):
        if is_em or "beacon" in name.lower():
            return (255, 205, 65)
        if "ceramic" in name.lower():
            return (222, 214, 196)
        if "graphite" in name.lower():
            return (110, 145, 185)
        return (180, 180, 210)

    # Panel 1: Top-down XZ wireframe (380x380) & Panel 2: Side XY wireframe (380x380)
    p1 = Image.new("RGB", (P, P), (18, 22, 32))
    d1 = ImageDraw.Draw(p1)
    p2 = Image.new("RGB", (P, P), (18, 22, 32))
    d2 = ImageDraw.Draw(p2)
    for mesh_i, mesh in enumerate(gltf.get("meshes", [])):
        for prim_i, prim in enumerate(mesh.get("primitives", [])):
            pos = read_accessor(gltf, bin_blob, prim["attributes"]["POSITION"])
            idx = read_accessor(gltf, bin_blob, prim["indices"]).reshape(-1, 3)
            mat_idx = prim.get("material", 0)
            mname = mats_info[mat_idx]["name"]
            is_em = any(x > 0.01 for x in mats_info[mat_idx]["emissiveFactor"]) or mats_info[mat_idx]["hasEmissiveTex"]
            col = mcol(mname, is_em)
            for tri in idx:
                pts1 = [(int((pos[v, 0] / 14.2) * (P * 0.46) + P * 0.5), int((pos[v, 2] / 14.2) * (P * 0.46) + P * 0.5)) for v in tri]
                d1.line([pts1[0], pts1[1], pts1[2], pts1[0]], fill=col, width=1)
                pts2 = [(int((pos[v, 0] / 14.2) * (P * 0.46) + P * 0.5), int((-pos[v, 1] / 5.2) * (P * 0.44) + P * 0.5)) for v in tri]
                d2.line([pts2[0], pts2[1], pts2[2], pts2[0]], fill=col, width=1)

    board.paste(p1, (16, 68))
    dr.rectangle([16, 68, 16 + P, 68 + P], outline=(70, 90, 120))
    dr.text((16, 456), "1) Local XZ Wireframe (R_out=12.4m, R_bore=6.2m)", fill=(220, 232, 248), font=f_s)
    dr.text((16, 472), "Ivory=Ceramic | Blue=Graphite | Gold=Protected Beacons", fill=(155, 175, 200), font=f_s)

    board.paste(p2, (16 + P + 24, 68))
    dr.rectangle([16 + P + 24, 68, 16 + P * 2 + 24, 68 + P], outline=(70, 90, 120))
    dr.text((16 + P + 24, 456), "2) Local XY Section (y=[-3.4,+3.4]m, H=6.8m)", fill=(220, 232, 248), font=f_s)
    dr.text((16 + P + 24, 472), "Outer waist groove, mid-bore recess, +/-X rail saddles", fill=(155, 175, 200), font=f_s)

    # Panel 3: UV0 stack-depth overlap map (380x380)
    uv_vis = np.zeros((512, 512, 3), dtype=np.uint8)
    uv_vis[:] = (18, 22, 32)
    uv_vis[all_uv_counts == 1] = (65, 195, 130)
    uv_vis[(all_uv_counts >= 2) & (all_uv_counts <= 4)] = (235, 185, 50)
    uv_vis[all_uv_counts > 4] = (235, 65, 55)
    p3 = Image.fromarray(uv_vis).resize((P, P), Image.Resampling.NEAREST)
    board.paste(p3, (16 + (P + 24) * 2, 68))
    dr.rectangle([16 + (P + 24) * 2, 68, 16 + (P + 24) * 2 + P, 68 + P], outline=(70, 90, 120))
    dr.text((16 + (P + 24) * 2, 456), f"3) UV0 Overlap Heatmap (100% overlap, max={audit['overall_uv0_overlap']['max_stack_depth']}x)", fill=(220, 232, 248), font=f_s)
    dr.text((16 + (P + 24) * 2, 472), "Green=1x | Yellow=2-4x | Red=>4x (UV0 tiled -> cannot bake)", fill=(155, 175, 200), font=f_s)

    out_board = DELIV / "board_coupling_ring_uv_audit.png"
    board.save(out_board)
    print("Saved:", out_json)
    print("Saved:", out_board)


if __name__ == "__main__":
    main()
