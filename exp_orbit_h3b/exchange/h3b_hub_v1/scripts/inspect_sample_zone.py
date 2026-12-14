#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 05-H3b)
Step 3: Fore-Hub Sample Zone Definition, Local Part-ID Masking & Exact UV Overlap Audit.

Inspects:
  1) cowl_v1/cowl.glb (z = 126..158 m):
       - _PART_ID = 101 (mat_cowl_ceramic): octagonal cowl armor panels
       - _PART_ID = 102 (mat_cowl_graphite): octagonal cowl ribs, flanges, front rim
       - _PART_ID = 103 (mat_cowl_beacon): front rim beacon lamps (PROTECTED — NEVER ALTERED!)
  2) hub_fixed_body_formal.glb (z = 0):
       - _PART_ID = 22 (z = 115..126 m exterior adjacent collar + z = 115..157.4 m inner docking bore liner)
       - _PART_ID = 23 (z = 120..157 m interior docking rails & interior golden lamps — LAMPS PROTECTED!)
       - All other hub _PART_IDs (20, 21, 24, 25, 26, 27) — STRICTLY EXCLUDED (0 pixel change!)

Rasterizes UV0 triangle coverage at 1024x1024 (both wrapped mod-1 and raw [0,1]) to quantify exact
UV overlap rates and outputs:
  - deliverables/sample_zone_uv_audit.json
  - deliverables/board_sample_zone_uv_overlap.png
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

TOOLS_DIR = Path(__file__).resolve().parent
H3B_DIR = TOOLS_DIR.parent
CACHE_DIR = H3B_DIR / ".pinned_inputs"
DELIV_DIR = H3B_DIR / "deliverables"

COWL_GLB = CACHE_DIR / "exp_orbit_h2a/exchange/cowl_v1/cowl.glb"
HUB_GLB = CACHE_DIR / "exp_orbit_h2a/exchange/station_v1/assets/meshes/hub_fixed_body_formal.glb"


def load_glb_primitives(path: Path, z_offset: float = 0.0) -> List[Dict]:
    data = path.read_bytes()
    off = 12
    gltf = bin_b = None
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        if ctype == 0x4E4F534A:
            gltf = json.loads(data[off:off + clen].decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_b = data[off:off + clen]
        off += clen

    def acc_arr(i: int) -> np.ndarray:
        a = gltf["accessors"][i]
        bv = gltf["bufferViews"][a["bufferView"]]
        dt = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        s = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        arr = np.frombuffer(bin_b, dtype=dt, count=a["count"] * nc, offset=s).copy()
        return arr.reshape((a["count"], nc)) if nc > 1 else arr

    prims = []
    for m in gltf["meshes"]:
        for pi, p in enumerate(m["primitives"]):
            mat_name = gltf["materials"][p["material"]]["name"] if "material" in p else "none"
            pos = acc_arr(p["attributes"]["POSITION"]).astype(np.float32)
            pos[:, 2] += z_offset
            norm = acc_arr(p["attributes"]["NORMAL"]).astype(np.float32)
            uv = acc_arr(p["attributes"]["TEXCOORD_0"]).astype(np.float32)
            idx = acc_arr(p["indices"]).astype(np.int32).reshape(-1, 3)
            pid = acc_arr(p["attributes"]["_PART_ID"]).astype(np.float32) if "_PART_ID" in p["attributes"] else np.zeros(len(pos), dtype=np.float32)
            prims.append({
                "prim_index": pi,
                "material": mat_name,
                "pos": pos,
                "norm": norm,
                "uv": uv,
                "tris": idx,
                "part_id": pid,
            })
    return prims


def rasterize_uv_overlap(uv: np.ndarray, tris: np.ndarray, tri_mask: np.ndarray | None = None, res: int = 1024, wrap_mod1: bool = False) -> Tuple[Dict, np.ndarray]:
    """Count how many UV triangles cover each texel (exact UV overlap audit)."""
    counts = np.zeros((res, res), dtype=np.int32)
    t_list = tris if tri_mask is None else tris[tri_mask]
    oob_tris = 0
    for t in t_list:
        pts = uv[t].copy()
        if wrap_mod1:
            # Shift triangle into [0,1] by its floor centroid so tiled faces show true wrap collisions
            c0 = np.floor(pts.mean(axis=0))
            pts = pts - c0[None, :]
        else:
            if pts.min() < -0.001 or pts.max() > 1.001:
                oob_tris += 1
        # Rasterize into [0, res)
        px = np.round(pts[:, 0] * (res - 1)).astype(np.int32)
        py = np.round(pts[:, 1] * (res - 1)).astype(np.int32)
        tri_pts = np.stack([px, py], axis=-1).reshape((-1, 1, 2))
        tmp = np.zeros((res, res), dtype=np.uint8)
        cv2.fillConvexPoly(tmp, tri_pts, 1)
        counts += tmp

    covered = int((counts >= 1).sum())
    overlapped = int((counts >= 2).sum())
    max_stack = int(counts.max())
    overlap_pct = round(100.0 * overlapped / max(covered, 1), 3)

    # Color-coded UV map: dark navy=empty, green=unique(1), yellow=2x, red=3x+
    vis = np.zeros((res, res, 3), dtype=np.uint8)
    vis[:] = (12, 16, 26)
    vis[counts == 1] = (62, 198, 128)
    vis[counts == 2] = (238, 196, 56)
    vis[counts >= 3] = (232, 68, 68)
    return {
        "triangles": int(len(t_list)),
        "oob_uv_triangles": int(oob_tris),
        "covered_texels": covered,
        "overlapped_texels_ge2": overlapped,
        "overlap_pct_of_covered": overlap_pct,
        "max_overlap_stack": max_stack,
        "uv_min": [round(float(uv[t_list].min(axis=(0, 1))[0]), 4), round(float(uv[t_list].min(axis=(0, 1))[1]), 4)] if len(t_list) else [0, 0],
        "uv_max": [round(float(uv[t_list].max(axis=(0, 1))[0]), 4), round(float(uv[t_list].max(axis=(0, 1))[1]), 4)] if len(t_list) else [0, 0],
    }, vis


def main() -> None:
    DELIV_DIR.mkdir(parents=True, exist_ok=True)
    cowl_prims = load_glb_primitives(COWL_GLB, z_offset=126.0)
    hub_prims = load_glb_primitives(HUB_GLB, z_offset=0.0)

    audit: Dict = {
        "sample_zone_definition": {
            "zone_name": "fore_hub_cowl_plus_adjacent_collar",
            "included_meshes_and_part_ids": [
                {"mesh": "cowl_v1/cowl.glb", "material": "mat_cowl_ceramic", "_PART_ID": 101, "z_span_m": [128.4, 154.0], "role": "Octagonal cowl ceramic armor panels & bevels"},
                {"mesh": "cowl_v1/cowl.glb", "material": "mat_cowl_graphite", "_PART_ID": 102, "z_span_m": [126.0, 158.0], "role": "Octagonal cowl graphite ribs, flanges & front rim"},
                {"mesh": "hub_fixed_body_formal.glb", "material": "mat_hub_ceramic", "_PART_ID": 22, "z_span_m": [115.0, 126.0], "role": "Immediately adjacent fore-hub collar ceramic ring"},
                {"mesh": "hub_fixed_body_formal.glb", "material": "mat_hub_graphite", "_PART_ID": 22, "z_span_m": [115.0, 157.4], "role": "Immediately adjacent fore-hub collar groove & inner octagonal bore liner"},
            ],
            "explicitly_protected_and_excluded": [
                {"mesh": "cowl.glb", "_PART_ID": 103, "material": "mat_cowl_beacon", "reason": "Docking bore front rim lamps — protected 100%"},
                {"mesh": "hub_fixed_body_formal.glb", "_PART_ID": 23, "material": "mat_hub_emissive", "reason": "Interior bore golden guide lamps — protected 100%"},
                {"mesh": "hub_fixed_body_formal.glb", "_PART_IDs": [20, 21, 24, 25, 26, 27], "reason": "Aft/mid hub, docking ring pod mount, radiators — outside sample zone (0 px change)"},
                {"meshes": ["habitat_ring_formal.glb", "cargo_shuttle_formal.glb", "cargo_pod_formal.glb", "planet/sky"], "reason": "Strictly untouched by spec (0 px change)"},
            ],
        },
        "uv_overlap_checks": {},
    }

    tiles = []

    # 1. Cowl ceramic (_PART_ID 101)
    p0 = cowl_prims[0]
    m0, v0 = rasterize_uv_overlap(p0["uv"], p0["tris"], res=1024, wrap_mod1=False)
    audit["uv_overlap_checks"]["cowl_mat_cowl_ceramic_pid101"] = m0
    tiles.append((f"cowl_ceramic (PID 101) | overlap={m0['overlap_pct_of_covered']}% (max {m0['max_overlap_stack']}x)", Image.fromarray(v0)))

    # 2. Cowl graphite (_PART_ID 102)
    p1 = cowl_prims[1]
    m1, v1 = rasterize_uv_overlap(p1["uv"], p1["tris"], res=1024, wrap_mod1=False)
    audit["uv_overlap_checks"]["cowl_mat_cowl_graphite_pid102"] = m1
    tiles.append((f"cowl_graphite (PID 102) | overlap={m1['overlap_pct_of_covered']}% (max {m1['max_overlap_stack']}x)", Image.fromarray(v1)))

    # 3. Hub ceramic ALL vs PID 22 (wrapped mod-1 to expose tiling overlap!)
    h0 = hub_prims[0]
    h0_tri_pid = np.round(h0["part_id"][h0["tris"][:, 0]])
    m_h0_all, v_h0_all = rasterize_uv_overlap(h0["uv"], h0["tris"], res=1024, wrap_mod1=True)
    m_h0_22, v_h0_22 = rasterize_uv_overlap(h0["uv"], h0["tris"], tri_mask=(h0_tri_pid == 22), res=1024, wrap_mod1=True)
    audit["uv_overlap_checks"]["hub_ceramic_all_parts_wrapped_uv0"] = m_h0_all
    audit["uv_overlap_checks"]["hub_ceramic_collar_pid22_wrapped_uv0"] = m_h0_22
    tiles.append((f"hub_ceramic ALL (tiled UV0) | overlap={m_h0_all['overlap_pct_of_covered']}% (max {m_h0_all['max_overlap_stack']}x)", Image.fromarray(v_h0_all)))
    tiles.append((f"hub_ceramic Collar PID 22 ONLY | overlap={m_h0_22['overlap_pct_of_covered']}% (max {m_h0_22['max_overlap_stack']}x)", Image.fromarray(v_h0_22)))

    # 4. Hub graphite ALL vs PID 22 (wrapped mod-1)
    h1 = hub_prims[1]
    h1_tri_pid = np.round(h1["part_id"][h1["tris"][:, 0]])
    m_h1_all, v_h1_all = rasterize_uv_overlap(h1["uv"], h1["tris"], res=1024, wrap_mod1=True)
    m_h1_22, v_h1_22 = rasterize_uv_overlap(h1["uv"], h1["tris"], tri_mask=(h1_tri_pid == 22), res=1024, wrap_mod1=True)
    audit["uv_overlap_checks"]["hub_graphite_all_parts_wrapped_uv0"] = m_h1_all
    audit["uv_overlap_checks"]["hub_graphite_collar_pid22_wrapped_uv0"] = m_h1_22
    tiles.append((f"hub_graphite ALL (tiled UV0) | overlap={m_h1_all['overlap_pct_of_covered']}% (max {m_h1_all['max_overlap_stack']}x)", Image.fromarray(v_h1_all)))
    tiles.append((f"hub_graphite Collar+Bore PID 22 | overlap={m_h1_22['overlap_pct_of_covered']}% (max {m_h1_22['max_overlap_stack']}x)", Image.fromarray(v_h1_22)))

    # Print detailed breakdown of Hub PID 22 Z-bands so we see exact outer collar vs bore liner geometry
    for pname, hp in [("hub_ceramic", h0), ("hub_graphite", h1)]:
        tri_pid = np.round(hp["part_id"][hp["tris"][:, 0]])
        sel = hp["tris"][tri_pid == 22]
        pts = hp["pos"][sel]  # (T, 3, 3)
        cz = pts[:, :, 2].mean(axis=1)
        cr = np.hypot(pts[:, :, 0], pts[:, :, 1]).mean(axis=1)
        outer = (cz <= 126.2) & (cr >= 20.0)
        inner_bore = cr < 20.0
        print(f"  [{pname} PID 22] total_tris={len(sel)}, outer_collar_tris={int(outer.sum())} (z=[{cz[outer].min() if outer.any() else 0:.2f},{cz[outer].max() if outer.any() else 0:.2f}], r=[{cr[outer].min() if outer.any() else 0:.2f},{cr[outer].max() if outer.any() else 0:.2f}]), inner_bore_tris={int(inner_bore.sum())}", flush=True)

    # Build visual UV overlap board
    pad, hdr, lbl, cw, ch = 12, 36, 24, 380, 380
    W = pad + 3 * (cw + pad)
    H = hdr + pad + 2 * (ch + lbl + pad)
    board = Image.new("RGB", (W, H), (10, 14, 24))
    draw = ImageDraw.Draw(board)
    draw.text((pad, 10), "H3b Sample Zone UV0 Overlap Audit (Green=Unique 1x | Yellow=2x Overlap | Red=3x+ Overlap)", fill=(242, 232, 212))
    for i, (t, im) in enumerate(tiles):
        r, c = divmod(i, 3)
        x = pad + c * (cw + pad)
        y = hdr + pad + r * (ch + lbl + pad)
        board.paste(im.resize((cw, ch), Image.Resampling.NEAREST), (x, y))
        draw.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(76, 88, 112), width=1)
        draw.text((x + 4, y + ch + 4), t[:58], fill=(215, 222, 236))
    board.save(DELIV_DIR / "board_sample_zone_uv_overlap.png")

    audit["disambiguation_strategy"] = {
        "cowl_pid101_and_102": "Dedicated non-overlapping [0,1] UV0 atlas (verify overlap %) -> bake directly into dedicated 1024x1024 UV0 maps for mat_cowl_ceramic & mat_cowl_graphite (zero geometry/UV edits!).",
        "hub_collar_pid22": "Hub UV0 tiles [-0.7..8.6] and heavily overlaps across all 8 hub parts (PID 20..27). Disambiguate WITHOUT modifying P geometry/UVs using _PART_ID == 22 + local object cylindrical coordinates (u = atan2(y,x)/(2pi)+0.5, v = (z-115)/(158-115), split outer collar r>=20m vs inner bore r<20m)!",
    }

    (DELIV_DIR / "sample_zone_uv_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(audit["uv_overlap_checks"], indent=2))


if __name__ == "__main__":
    main()
