#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A -> 04 Priority Deliverable)
Builds, renders, validates, and freezes `exp_orbit_h2a/exchange/cowl_v1/` and `cowl_v1.zip`.

Produces:
  - cowl.glb                  (Replaceable outer armor shell, z_local 0..32m -> station z +126..+158m)
  - fixed_core_ref.glb        (Permanent fixed axial hub core + inner liner z +115..+158m + rails/lamps/port/bearing)
  - shuttle_collision_ref.glb (Formal PBR cargo_shuttle_01 collision & swept-volume reference)
  - fit.json                  (Authoritative assembly contract, sampling points, keep-out, tolerances, H1 conflict log)
  - material_slots.json       (Material slots, PBR color-space rules, _PART_ID registry)
  - uv.png                    (1024x1024 UV0 non-overlapping shell map of cowl.glb)
  - camA.png                  (1280x720 assembled local cowl + fixed core in Camera A)
  - camB.png                  (1280x720 assembled local cowl + fixed core in Camera B -20 deg)
  - neutral_34_white.png      (1280x960 neutral-lit, pure neutral white background 3/4 view of cowl.glb for 04)
  - verify_cowl_fit.py        (Copied standalone assembly & swept-volume validator)
  - freeze.json               (Strict freeze manifest: version, status, inputs, conventions, files)
  - ../cowl_v1.zip            (Portable archive of cowl_v1/)
"""

from __future__ import annotations

import functools
import hashlib
import http.server
import json
import math
import shutil
import socketserver
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

TOOLS_DIR = Path(__file__).resolve().parent
EXP_DIR = TOOLS_DIR.parent
REPO_ROOT = EXP_DIR.parent
H1_DIR = REPO_ROOT / "exp_orbit_station_h1"
TEX_DIR = EXP_DIR / "assets" / "textures"
COWL_OUT = EXP_DIR / "exchange" / "cowl_v1"

sys.path.insert(0, str(TOOLS_DIR))
from h2a_mesh_lib import (
    FormalGlbAsset,
    chamfered_rect_loop,
    normalize,
    regular_polygon_loop,
    vec3,
)


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def register_std_materials(asset: FormalGlbAsset, prefix: str = "mat") -> None:
    asset.define_material(
        f"{prefix}_ceramic",
        base_color_png=TEX_DIR / "ceramic_baseColor.png",
        metal_rough_png=TEX_DIR / "ceramic_metallicRoughness.png",
        normal_png=TEX_DIR / "ceramic_normal.png",
        emissive_png=None,
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        part_id_default=1,
    )
    asset.define_material(
        f"{prefix}_graphite",
        base_color_png=TEX_DIR / "graphite_baseColor.png",
        metal_rough_png=TEX_DIR / "graphite_metallicRoughness.png",
        normal_png=TEX_DIR / "graphite_normal.png",
        emissive_png=None,
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        part_id_default=2,
    )
    asset.define_material(
        f"{prefix}_ochre",
        base_color_png=TEX_DIR / "ochre_baseColor.png",
        metal_rough_png=TEX_DIR / "ochre_metallicRoughness.png",
        normal_png=TEX_DIR / "ochre_normal.png",
        emissive_png=None,
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        part_id_default=3,
    )
    asset.define_material(
        f"{prefix}_beacon",
        base_color_png=TEX_DIR / "emissive_baseColor.png",
        metal_rough_png=TEX_DIR / "emissive_metallicRoughness.png",
        normal_png=TEX_DIR / "emissive_normal.png",
        emissive_png=TEX_DIR / "emissive_emissive.png",
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        emissive_factor=(1.0, 0.92, 0.72),
        part_id_default=4,
    )


# ---------------------------------------------------------------------------
# 1. Replaceable Outer Armor Cowl (`cowl.glb`)
#    Local origin = [0, 0, 126.0] in station space -> z_local in [0.0, 32.0] m
#    Clean NON-OVERLAPPING UV0 unwrap inside [0, 1]^2!
# ---------------------------------------------------------------------------
def build_cowl_shell_aligned_ceramic(uv_shells: List[Dict], out_dir: Path) -> Tuple[Path, Path, Path]:
    """
    Paint a 1024x1024 UV0-aligned Style-E bone-white ceramic PBR set specifically
    for cowl.glb's non-overlapping UV shells: clean panel borders hug every octant
    and raised armor plate with zero stray tile cross-bars!
    """
    from build_pbr_textures import fbm_tile, height_to_normal_map, stamp_painterly_dabs

    S = 1024
    dab_h, dab_p = stamp_painterly_dabs(S, S, count=560, rx_range=(26, 88), aspect_range=(3.0, 5.6), seed=8101, angle_jitter=0.20)
    macro_n = fbm_tile(S, S, 6, 6, 4, seed=8102)
    fine_n = fbm_tile(S, S, 24, 24, 3, seed=8103)

    # Start with clean warm bone-white impasto base
    base_r = np.full((S, S), 0.805, dtype=np.float32) + (dab_p - 0.5) * 0.085 + (macro_n - 0.5) * 0.065 + (dab_h - 0.5) * 0.048
    base_g = np.full((S, S), 0.782, dtype=np.float32) + (dab_p - 0.5) * 0.078 + (macro_n - 0.5) * 0.060 + (dab_h - 0.5) * 0.044
    base_b = np.full((S, S), 0.728, dtype=np.float32) + (dab_p - 0.5) * 0.064 + (macro_n - 0.5) * 0.052 + (dab_h - 0.5) * 0.036
    height = 0.62 + (dab_h - 0.5) * 0.14 + (fine_n - 0.5) * 0.04
    seam_mask = np.zeros((S, S), dtype=np.float32)

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / S
    v = yy / S

    # Add subtle architectural seam borders strictly aligned to each outer octant & raised plate!
    u_strip_w = (0.96 - 7 * 0.012) / 8.0
    for side in range(8):
        su0 = 0.02 + side * (u_strip_w + 0.012)
        su1 = su0 + u_strip_w
        in_strip = (u >= su0 - 0.004) & (u <= su1 + 0.004) & (v >= 0.035) & (v <= 0.445)
        # Subtle per-octant warm/cool tint
        dv_tone = ((side * 5) % 7 - 3) * 0.010
        base_r[in_strip] += dv_tone
        base_g[in_strip] += dv_tone * 0.9
        base_b[in_strip] += dv_tone * 0.7
        # Clean vertical seam bevel near strip edges + subtle horizontal panel line at mid of aft/fore belts
        du_edge = np.minimum(np.abs(u - su0), np.abs(u - su1)) * S
        edge_g = np.clip(1.0 - du_edge / 4.5, 0.0, 1.0)
        seam_mask[in_strip] = np.maximum(seam_mask[in_strip], edge_g[in_strip] * 0.62)

    # Raised ceramic armor plates x16 (v in [0.845..0.902] and [0.910..0.967]): crisp perimeter bevel, ZERO center cross-bar!
    cell_w = 0.54 / 8.0
    for side in range(8):
        cu0 = 0.022 + side * cell_w
        cu1 = cu0 + cell_w - 0.006
        for (cv0, cv1) in ((0.845, 0.902), (0.910, 0.967)):
            in_p = (u >= cu0 - 0.003) & (u <= cu1 + 0.003) & (v >= cv0 - 0.003) & (v <= cv1 + 0.003)
            du_e = np.minimum(np.abs(u - cu0), np.abs(u - cu1)) * S
            dv_e = np.minimum(np.abs(v - cv0), np.abs(v - cv1)) * S
            d_e = np.minimum(du_e, dv_e)
            rim = np.clip(1.0 - d_e / 3.8, 0.0, 1.0)
            seam_mask[in_p] = np.maximum(seam_mask[in_p], rim[in_p] * 0.55)
            # Subtle corner fasteners
            for fu in (cu0 + 0.009, cu1 - 0.009):
                for fv in (cv0 + 0.009, cv1 - 0.009):
                    dr = np.hypot((u - fu) * S, (v - fv) * S)
                    bolt = np.clip(1.0 - (dr - 1.5) / 1.8, 0.0, 1.0)
                    seam_mask[in_p] = np.maximum(seam_mask[in_p], bolt[in_p] * 0.45)

    # Apply subtle dark umber-slate weathering strictly inside seams
    height = np.clip(height - seam_mask * 0.28, 0.0, 1.0)
    base_r = np.clip(base_r * (1.0 - seam_mask * 0.65) + 0.19 * seam_mask * 0.65, 0.08, 0.93)
    base_g = np.clip(base_g * (1.0 - seam_mask * 0.65) + 0.20 * seam_mask * 0.65, 0.08, 0.91)
    base_b = np.clip(base_b * (1.0 - seam_mask * 0.65) + 0.23 * seam_mask * 0.65, 0.09, 0.87)

    ao = np.clip(0.96 - seam_mask * 0.52, 0.28, 1.0)
    rough = np.clip(0.76 + (0.5 - dab_h) * 0.11 + seam_mask * 0.12, 0.58, 0.94)
    metal = np.clip(0.05 + seam_mask * 0.18, 0.04, 0.35)

    bc_p = out_dir / "_cowl_ceramic_baseColor.png"
    mr_p = out_dir / "_cowl_ceramic_metallicRoughness.png"
    nm_p = out_dir / "_cowl_ceramic_normal.png"
    Image.fromarray(np.clip(np.round(np.stack([base_r, base_g, base_b], axis=-1) * 255), 0, 255).astype(np.uint8), "RGB").save(bc_p, optimize=True)
    Image.fromarray(np.clip(np.round(np.stack([ao, rough, metal], axis=-1) * 255), 0, 255).astype(np.uint8), "RGB").save(mr_p, optimize=True)
    Image.fromarray(height_to_normal_map(height, strength=3.0), "RGB").save(nm_p, optimize=True)
    return bc_p, mr_p, nm_p


def build_cowl_replaceable_glb(out_path: Path) -> Tuple[Dict, List[Dict]]:
    """
    Build the parametric replaceable forward docking armor cowl (`cowl.glb`)
    strictly matching concept_art_hero.webp stepped ceramic panels, dark recessed seams,
    armored graphite mouth lip, aft mating flange lugs, and clean non-overlapping UV0.

    Returns (glb_stats, uv_shells_metadata_for_uv_png).
    """
    cowl_bc, cowl_mr, cowl_nm = build_cowl_shell_aligned_ceramic([], TEX_DIR)
    asset = FormalGlbAsset("cowl_v1_replaceable")
    asset.define_material(
        "mat_cowl_ceramic",
        base_color_png=cowl_bc,
        metal_rough_png=cowl_mr,
        normal_png=cowl_nm,
        emissive_png=None,
        part_id_default=101,
    )
    asset.define_material(
        "mat_cowl_graphite",
        base_color_png=TEX_DIR / "graphite_baseColor.png",
        metal_rough_png=TEX_DIR / "graphite_metallicRoughness.png",
        normal_png=TEX_DIR / "graphite_normal.png",
        emissive_png=None,
        part_id_default=102,
    )
    asset.define_material(
        "mat_cowl_beacon",
        base_color_png=TEX_DIR / "emissive_baseColor.png",
        metal_rough_png=TEX_DIR / "emissive_metallicRoughness.png",
        normal_png=TEX_DIR / "emissive_normal.png",
        emissive_png=TEX_DIR / "emissive_emissive.png",
        emissive_factor=(1.0, 0.90, 0.65),
        part_id_default=103,
    )

    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    cos_oct = math.cos(math.pi / 8.0)  # 0.9238795325

    # Inner mounting shell of replaceable cowl sits strictly at flat-to-flat r = 16.20m
    # (1.55m outside the 14.65m fixed inner bore liner, 1.70m outside nominal 14.50m bore!)
    r_in_flat = 16.20
    r_in_circ = r_in_flat / cos_oct  # 17.53475m

    # Outer octagonal armor profile along z_local in [0.0, 32.0] (station z in [126.0, 158.0])
    # (z_local, outer_circ_r, mat_name, part_id, shell_group)
    outer_rings = [
        (0.0,  23.60),  # 0: aft mating bevel base
        (1.6,  24.20),  # 1: aft graphite mating flange outer step
        (2.4,  23.85),  # 2: transition seam into rear ceramic armor belt
        (14.2, 22.80),  # 3: rear ceramic armor belt fore edge
        (14.8, 22.15),  # 4: recessed mid graphite structural groove aft
        (16.6, 22.05),  # 5: recessed mid graphite structural groove fore
        (17.2, 22.45),  # 6: fore ceramic armor belt aft step
        (28.0, 20.65),  # 7: fore ceramic armor belt fore edge
        (28.6, 20.85),  # 8: heavy graphite mouth collar step
        (31.2, 19.95),  # 9: mouth bevel shoulder
        (32.0, 19.35),  # 10: docking mouth leading rim lip (flat=17.88m)
    ]
    seg_meta = [
        ("mat_cowl_graphite", 102, "aft_flange"),   # 0->1
        ("mat_cowl_graphite", 102, "aft_flange"),   # 1->2
        ("mat_cowl_ceramic",  101, "outer_aft"),    # 2->3
        ("mat_cowl_graphite", 102, "mid_belt"),     # 3->4
        ("mat_cowl_graphite", 102, "mid_belt"),     # 4->5
        ("mat_cowl_graphite", 102, "mid_belt"),     # 5->6
        ("mat_cowl_ceramic",  101, "outer_fore"),   # 6->7
        ("mat_cowl_graphite", 102, "mouth_lip"),    # 7->8
        ("mat_cowl_graphite", 102, "mouth_lip"),    # 8->9
        ("mat_cowl_graphite", 102, "mouth_lip"),    # 9->10
    ]

    # Cumulative outer profile arc length for uniform V mapping in [0.04, 0.44]
    arc_s = [0.0]
    for k in range(len(outer_rings) - 1):
        dz = outer_rings[k + 1][0] - outer_rings[k][0]
        dr = (outer_rings[k + 1][1] - outer_rings[k][1]) * cos_oct
        arc_s.append(arc_s[-1] + math.hypot(dz, dr))
    total_outer_s = arc_s[-1]

    oct_phase = math.pi / 8.0
    uv_shells: List[Dict] = []

    def oct_pt(r_circ: float, idx: int, z: float) -> np.ndarray:
        a = oct_phase + 2.0 * math.pi * (idx % 8) / 8.0
        return vec3(r_circ * math.cos(a), r_circ * math.sin(a), z)

    # --- Shell Group 1: Outer Armor Wall (8 non-overlapping octant strips in u=[0.02..0.98], v=[0.04..0.44]) ---
    u_strip_w = (0.96 - 7 * 0.012) / 8.0  # 8 cleanly padded strips!
    for side in range(8):
        u0 = 0.02 + side * (u_strip_w + 0.012)
        u1 = u0 + u_strip_w
        uv_shells.append({"name": f"outer_octant_{side}", "rect": [u0, 0.04, u1, 0.44], "color": (218, 210, 192)})
        for k in range(len(outer_rings) - 1):
            zA, rA = outer_rings[k]
            zB, rB = outer_rings[k + 1]
            mname, pid, _ = seg_meta[k]
            v0 = 0.04 + (arc_s[k] / total_outer_s) * 0.40
            v1 = 0.04 + (arc_s[k + 1] / total_outer_s) * 0.40
            p00 = oct_pt(rA, side, zA)
            p10 = oct_pt(rA, side + 1, zA)
            p11 = oct_pt(rB, side + 1, zB)
            p01 = oct_pt(rB, side, zB)
            # Subtle warm/cool panel tint per octant
            t_var = 0.96 + 0.07 * ((side * 3 + k) % 4) / 3.0
            col = (t_var, t_var * 0.995, t_var * 0.985, 1.0)
            asset.prim(mname).add_quad(
                p00, p10, p11, p01,
                (u0, v0), (u1, v0), (u1, v1), (u0, v1),
                col=col, part_id=pid,
            )

    # --- Shell Group 2: Inner Mounting Wall (8 non-overlapping strips in u=[0.02..0.98], v=[0.48..0.68]) ---
    # Strictly at r_in_flat = 16.20m (z_local = 0.0 .. 32.0m), inward-facing CCW!
    for side in range(8):
        u0 = 0.02 + side * (u_strip_w + 0.012)
        u1 = u0 + u_strip_w
        uv_shells.append({"name": f"inner_mount_{side}", "rect": [u0, 0.48, u1, 0.68], "color": (102, 114, 130)})
        p00 = oct_pt(r_in_circ, side, 0.0)
        p10 = oct_pt(r_in_circ, side + 1, 0.0)
        p11 = oct_pt(r_in_circ, side + 1, 32.0)
        p01 = oct_pt(r_in_circ, side, 32.0)
        asset.prim("mat_cowl_graphite").add_quad(
            p10, p00, p01, p11,
            (u1, 0.48), (u0, 0.48), (u0, 0.68), (u1, 0.68),
            col=(0.82, 0.84, 0.88, 1.0), part_id=102,
        )

    # --- Shell Group 3: Aft Mating Ring Cap (z_local=0.0) & Fore Mouth Annular Cap (z_local=32.0) ---
    # Packed cleanly in v=[0.71..0.83]: aft ring u=[0.02..0.48], fore lip u=[0.52..0.98]
    for side in range(8):
        su_w = (0.46 - 7 * 0.006) / 8.0
        # Aft mating cap (faces -Z)
        au0 = 0.02 + side * (su_w + 0.006)
        au1 = au0 + su_w
        if side == 0:
            uv_shells.append({"name": "aft_mating_annulus_x8", "rect": [0.02, 0.71, 0.48, 0.81], "color": (126, 150, 178)})
        po0 = oct_pt(outer_rings[0][1], side, 0.0)
        po1 = oct_pt(outer_rings[0][1], side + 1, 0.0)
        pi0 = oct_pt(r_in_circ, side, 0.0)
        pi1 = oct_pt(r_in_circ, side + 1, 0.0)
        asset.prim("mat_cowl_graphite").add_quad(
            po1, po0, pi0, pi1,
            (au1, 0.71), (au0, 0.71), (au0, 0.81), (au1, 0.81),
            col=(0.90, 0.92, 0.95, 1.0), part_id=102,
        )

        # Fore mouth annular lip (faces +Z)
        fu0 = 0.52 + side * (su_w + 0.006)
        fu1 = fu0 + su_w
        if side == 0:
            uv_shells.append({"name": "fore_mouth_annulus_x8", "rect": [0.52, 0.71, 0.98, 0.81], "color": (146, 172, 198)})
        fpo0 = oct_pt(outer_rings[-1][1], side, 32.0)
        fpo1 = oct_pt(outer_rings[-1][1], side + 1, 32.0)
        fpi0 = oct_pt(r_in_circ, side, 32.0)
        fpi1 = oct_pt(r_in_circ, side + 1, 32.0)
        asset.prim("mat_cowl_graphite").add_quad(
            fpo0, fpo1, fpi1, fpi0,
            (fu0, 0.71), (fu1, 0.71), (fu1, 0.81), (fu0, 0.81),
            col=(0.94, 0.96, 0.98, 1.0), part_id=102,
        )

    # --- Shell Group 4: Sculpted Raised Ceramic Armor Panels, Clamping Lugs & Corner Beacons ---
    # Packed cleanly in v=[0.84..0.98] without overlapping!
    # 4a) 8 Raised Ceramic Armor Plates on aft & fore belts (matching concept_art_hero.webp stepped plating!)
    uv_shells.append({"name": "raised_ceramic_armor_x16", "rect": [0.02, 0.84, 0.56, 0.97], "color": (232, 222, 196)})
    cell_w = 0.54 / 8.0
    for side in range(8):
        # Face outward normal & tangent for this octagonal flat
        ang_mid = oct_phase + 2.0 * math.pi * (side + 0.5) / 8.0
        er = vec3(math.cos(ang_mid), math.sin(ang_mid), 0.0)
        et = vec3(-math.sin(ang_mid), math.cos(ang_mid), 0.0)

        # Aft belt armor plate (z_local = 3.6 .. 13.0, tapered radial center)
        z_a, r_a = 8.3, 0.5 * (23.85 + 22.80) * cos_oct
        # Slight pitch normal matching taper slope
        dz_a = 14.2 - 2.4
        dr_a = (22.80 - 23.85) * cos_oct
        e_ax_a = normalize(ez * dz_a + er * dr_a)
        e_n_a = normalize(np.cross(et, e_ax_a))
        if float(np.dot(e_n_a, er)) < 0:
            e_n_a = -e_n_a
        cu0 = 0.022 + side * cell_w
        cu1 = cu0 + cell_w - 0.006
        asset.add_box(
            "mat_cowl_ceramic",
            er * (r_a + 0.30) + ez * z_a,
            et, e_n_a, e_ax_a,
            hx=5.8, hy=0.42, hz=4.4,
            col=(1.02, 1.01, 0.99, 1.0), part_id=101,
            uv_rect=(cu0, 0.845, cu1, 0.902),
        )

        # Fore belt armor plate (z_local = 18.2 .. 27.0)
        z_f, r_f = 22.6, 0.5 * (22.45 + 20.65) * cos_oct
        dz_f = 28.0 - 17.2
        dr_f = (20.65 - 22.45) * cos_oct
        e_ax_f = normalize(ez * dz_f + er * dr_f)
        e_n_f = normalize(np.cross(et, e_ax_f))
        if float(np.dot(e_n_f, er)) < 0:
            e_n_f = -e_n_f
        asset.add_box(
            "mat_cowl_ceramic",
            er * (r_f + 0.28) + ez * z_f,
            et, e_n_f, e_ax_f,
            hx=5.1, hy=0.38, hz=4.1,
            col=(1.01, 1.00, 0.98, 1.0), part_id=101,
            uv_rect=(cu0, 0.910, cu1, 0.967),
        )

    # 4b) 8 Heavy Graphite Aft Mating Clamping Lugs (z_local = 0.0..2.8m)
    uv_shells.append({"name": "aft_clamping_lugs_x8", "rect": [0.58, 0.84, 0.82, 0.97], "color": (122, 134, 152)})
    lug_w = 0.24 / 4.0
    for side in range(8):
        ang_mid = oct_phase + 2.0 * math.pi * (side + 0.5) / 8.0
        er = vec3(math.cos(ang_mid), math.sin(ang_mid), 0.0)
        et = vec3(-math.sin(ang_mid), math.cos(ang_mid), 0.0)
        row = side // 4
        col_i = side % 4
        lu0 = 0.584 + col_i * lug_w
        lu1 = lu0 + lug_w - 0.008
        lv0 = 0.846 + row * 0.062
        lv1 = lv0 + 0.054
        asset.add_box(
            "mat_cowl_graphite",
            er * (24.0 * cos_oct + 0.25) + ez * 1.4,
            et, er, ez,
            hx=2.2, hy=0.85, hz=1.35,
            col=(0.95, 0.97, 1.0, 1.0), part_id=102,
            uv_rect=(lu0, lv0, lu1, lv1),
        )

    # 4c) 4 Outer Corner Mouth Alignment Beacons (z_local = 31.6..32.0, r = 17.8m -> well outside 16.2m inner wall!)
    uv_shells.append({"name": "mouth_beacons_x4", "rect": [0.84, 0.84, 0.98, 0.97], "color": (246, 213, 148)})
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        bu0 = 0.846 + (k % 2) * 0.066
        bv0 = 0.846 + (k // 2) * 0.062
        # Graphite bezel + warm beacon lens flush at z_local <= 32.00 exact!
        asset.add_box(
            "mat_cowl_graphite",
            er * 17.75 + ez * 31.65,
            er, et, ez,
            hx=0.72, hy=0.72, hz=0.28,
            part_id=102, uv_rect=(bu0, bv0, bu0 + 0.056, bv0 + 0.052),
        )
        asset.add_box(
            "mat_cowl_beacon",
            er * 17.75 + ez * 31.90,
            er, et, ez,
            hx=0.45, hy=0.45, hz=0.09,
            part_id=103, uv_rect=(bu0 + 0.01, bv0 + 0.01, bu0 + 0.046, bv0 + 0.042),
        )

    glb_bytes, stats = asset.to_glb_bytes(
        embed_textures=True,
        extras={
            "exchange_id": "cowl_v1",
            "part_role": "replaceable_forward_docking_cowl",
            "origin_station_m": [0.0, 0.0, 126.0],
            "axial_span_station_m": [126.0, 158.0],
        },
    )
    out_path.write_bytes(glb_bytes)
    return stats, uv_shells


def draw_cowl_uv_chart(cowl_glb: Path, uv_shells: List[Dict], out_png: Path) -> None:
    """Render a crisp 1024x1024 UV0 layout chart with real mesh wireframes and labeled shell zones."""
    from verify_cowl_fit import load_glb_parsed, read_accessor

    size = 1024
    im = Image.new("RGB", (size, size), (14, 18, 28))
    draw = ImageDraw.Draw(im)

    # Subtle 16x16 UV grid
    for i in range(17):
        xy = int(round(i * size / 16))
        col = (34, 44, 62) if i % 4 == 0 else (22, 28, 40)
        draw.line([(xy, 0), (xy, size - 1)], fill=col, width=1)
        draw.line([(0, xy), (size - 1, xy)], fill=col, width=1)

    font_s = ImageFont.load_default()
    for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(fp).exists():
            font_s = ImageFont.truetype(fp, 13)
            break

    # Draw shell background regions
    for sh in uv_shells:
        u0, v0, u1, v1 = sh["rect"]
        c = sh["color"]
        fill = (c[0] // 5, c[1] // 5, c[2] // 5)
        draw.rectangle([u0 * size, v0 * size, u1 * size, v1 * size], fill=fill, outline=c, width=1)

    # Draw actual GLB UV0 triangle edges color-coded by material slot
    parsed = load_glb_parsed(cowl_glb)
    gltf, bchunk = parsed["gltf"], parsed["bin"]
    mat_colors = {
        "mat_cowl_ceramic": (240, 232, 206),
        "mat_cowl_graphite": (108, 178, 238),
        "mat_cowl_beacon": (252, 204, 92),
    }
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            mname = gltf["materials"][prim["material"]]["name"]
            ec = mat_colors.get(mname, (200, 200, 200))
            uv = read_accessor(gltf, bchunk, prim["attributes"]["TEXCOORD_0"])
            idx = read_accessor(gltf, bchunk, prim["indices"]).reshape(-1, 3)
            for tri in idx:
                pts = [(float(uv[v][0]) * size, float(uv[v][1]) * size) for v in tri]
                draw.line([pts[0], pts[1], pts[2], pts[0]], fill=ec, width=1)

    # Labels
    labels = [
        (24, 14, "COWL_V1 UV0 NON-OVERLAPPING UNWRAP (1024x1024) | Cream=mat_cowl_ceramic | Blue=mat_cowl_graphite | Gold=mat_cowl_beacon", (236, 242, 250)),
        (26, 46, "OUTER ARMOR OCTANTS 0..7 (z_local = 0..32m)", (242, 232, 204)),
        (26, 496, "INNER MOUNTING SHELL OCTANTS 0..7 (r_flat = 16.20m)", (148, 206, 248)),
        (26, 732, "AFT MATING ANNULUS (z=126m)", (168, 206, 238)),
        (536, 732, "FORE MOUTH ANNULAR LIP (z=158m)", (168, 206, 238)),
        (26, 864, "RAISED CERAMIC PLATES x16", (242, 232, 204)),
        (596, 864, "AFT LUGS x8", (168, 198, 232)),
        (864, 864, "BEACONS x4", (252, 214, 118)),
    ]
    for lx, ly, text, tc in labels:
        draw.text((lx, ly), text, fill=tc, font=font_s)

    im.save(out_png, optimize=True)


# ---------------------------------------------------------------------------
# 2. Permanent Fixed Core Reference (`fixed_core_ref.glb`, Station Coordinates)
#    Includes:
#      - Inner hollow octagonal docking bore liner (z = 115..158m, r_flat = 14.65m >= 14.50m!)
#      - Permanent structural mounting barrel under cowl (z = 126..156.5m, r_flat_outer = 15.95m)
#      - 4 interior guide rails (r_face_min = 14.55m >= 14.50m!)
#      - 12 recessed docking guide lamps (r_face_min = 14.52m >= 14.50m — fixes H1 14.40m conflict!)
#      - Forward pressurized hub (z = 62..126m), z=124.5m mating collar, dorsal bridge, blister
#      - Open hollow octagonal cargo interface port ([-24, -14, +88]m)
#      - Open graphite forward truss neck (z = 24..62m) & stationary bearing stator yoke (z = -24..+24m)
# ---------------------------------------------------------------------------
def build_fixed_core_ref_glb(spec: Dict, out_path: Path) -> Dict:
    asset = FormalGlbAsset("fixed_core_ref")
    register_std_materials(asset, prefix="mat_core")

    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    O = vec3(0, 0, 0)
    cos_oct = math.cos(math.pi / 8.0)
    oct_phase = math.pi / 8.0

    # --- A. Permanent Inner Docking Liner & Mounting Drum (z = 115.0 .. 158.0m, part_id = 201) ---
    # Clear flat-to-flat bore = 14.65m (circumradius = 15.8571m), rear bulkhead at z = 115.0m
    r_bore_in_circ = 14.65 / cos_oct      # 15.85708m -> flat-to-flat 14.65m!
    r_liner_out_circ = 15.95 / cos_oct    # 17.26415m -> flat-to-flat 15.95m (0.25m clear inside cowl 16.20m!)
    in_loop = regular_polygon_loop(r_bore_in_circ, r_bore_in_circ, 8, oct_phase)
    liner_out_loop = regular_polygon_loop(r_liner_out_circ, r_liner_out_circ, 8, oct_phase)

    # Rear hollow section inside hub (z = 115.0 .. 126.0m): outer = main hub (24.8m), inner = 14.65m flat!
    hub_oct_main = regular_polygon_loop(24.8, 24.8, 8, oct_phase)
    hub_oct_126 = regular_polygon_loop(23.8, 23.8, 8, oct_phase)
    asset.add_hollow_loft(
        "mat_core_ceramic", "mat_core_graphite", "mat_core_graphite",
        O, ex, ey, ez, 115.0, 126.0,
        hub_oct_main, hub_oct_126, in_loop, in_loop,
        cap0=False, cap1=True, uv_scale=0.04, part_id=201,
    )
    # Permanent structural inner barrel extending under replaceable cowl (z = 126.0 .. 157.4m)
    asset.add_hollow_loft(
        "mat_core_graphite", "mat_core_graphite", "mat_core_graphite",
        O, ex, ey, ez, 126.0, 157.4,
        liner_out_loop, liner_out_loop, in_loop, in_loop,
        cap0=False, cap1=True, uv_scale=0.05,
        col_outer=(0.86, 0.88, 0.92, 1.0), col_inner=(0.56, 0.60, 0.66, 1.0), part_id=201,
    )

    # Recessed internal structural ribs inside bore (strictly flush at r_flat >= 14.56m!)
    rib_in_circ = 14.58 / cos_oct
    rib_in_loop = regular_polygon_loop(rib_in_circ, rib_in_circ, 8, oct_phase)
    for z_rib in (122.0, 134.0, 146.0, 155.5):
        asset.add_hollow_loft(
            "mat_core_graphite", "mat_core_graphite", "mat_core_graphite",
            O, ex, ey, ez, z_rib - 0.65, z_rib + 0.65,
            in_loop, in_loop, rib_in_loop, rib_in_loop,
            cap0=True, cap1=True, uv_scale=0.08, col_inner=(0.70, 0.74, 0.78, 1.0), part_id=201,
        )

    # 4 Permanent interior docking guide rails (inner face strictly at r = 14.55m >= 14.50m!)
    # Placed on the 4 cardinal flats (0, 90, 180, 270 deg) where flat wall sits at r = 14.65m
    # Rail center r = 14.60, hx = 0.05 -> inner face at 14.55m (strictly >= 14.50m!)
    for k in range(4):
        ang = math.radians(k * 90.0)
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        asset.add_box(
            "mat_core_graphite",
            er * 14.62 + vec3(0, 0, 137.0), er, et, ez,
            hx=0.06, hy=0.72, hz=18.5, uv_scale=0.10, col=(0.95, 0.96, 1.0, 1.0), part_id=202,
        )
        # 3 recessed docking guide lamps per rail (inner face at 14.58 - 0.05 = 14.53m >= 14.50m!)
        for z_lamp in (155.0, 145.5, 136.0):
            asset.add_box(
                "mat_core_beacon",
                er * 14.57 + vec3(0, 0, z_lamp), er, et, ez,
                hx=0.04, hy=0.52, hz=0.80, uv_rect=(0.15, 0.15, 0.85, 0.85), part_id=202,
            )

    # --- B. Forward Pressurized Hub Module (z = 62.0 .. 115.0m, part_id = 203) ---
    hub_oct_rib = regular_polygon_loop(25.8, 25.8, 8, oct_phase)
    hub_z_splits = [62.0, 76.0, 92.0, 106.0, 115.0]
    for bk in range(len(hub_z_splits) - 1):
        asset.add_lofted_loop(
            "mat_core_ceramic", O, ex, ey, ez, hub_z_splits[bk], hub_z_splits[bk + 1],
            hub_oct_main, hub_oct_main, cap0=(bk == 0), cap1=(bk == len(hub_z_splits) - 2),
            uv_scale=0.036, part_id=203,
        )
    # Raised structural rib collars on solid hub (z <= 106m) + HOLLOW mating collar at z = 124.5m!
    for rk, zr in enumerate((63.5, 76.0, 92.0, 106.0)):
        m_rib = "mat_core_graphite" if rk % 2 == 0 else "mat_core_ceramic"
        asset.add_lofted_loop(
            m_rib, O, ex, ey, ez, zr - 1.2, zr + 1.2,
            hub_oct_rib, hub_oct_rib, cap0=True, cap1=True, uv_scale=0.05, part_id=203,
        )
    # CRITICAL FIX vs H1: z=124.5 +/- 1.2m mating flange collar MUST be hollow (inner = hub_oct_main / in_loop)
    # so it NEVER seals the docking cavity at z=125.7m!
    asset.add_hollow_loft(
        "mat_core_graphite", "mat_core_graphite", "mat_core_graphite",
        O, ex, ey, ez, 123.3, 125.7,
        hub_oct_rib, hub_oct_rib, in_loop, in_loop,
        cap0=True, cap1=True, uv_scale=0.05, part_id=203,
    )
    # Dorsal sensor bridge & starboard counterweight blister
    asset.add_box("mat_core_ceramic", vec3(0.0, 23.6, 86.0), ex, ey, ez, 7.2, 2.4, 18.0, uv_scale=0.05, part_id=203)
    asset.add_box("mat_core_graphite", vec3(0.0, 24.5, 86.0), ex, ey, ez, 4.5, 1.8, 12.0, uv_scale=0.06, part_id=203)
    sb_dir = normalize(vec3(0.8638, 0.5039, 0.0))
    sb_perp = normalize(np.cross(ez, sb_dir))
    asset.add_lofted_loop(
        "mat_core_ceramic", vec3(0, 0, 88.0), sb_perp, ez, sb_dir, 19.0, 30.5,
        regular_polygon_loop(13.5, 13.5, 8, oct_phase), regular_polygon_loop(11.2, 11.2, 8, oct_phase),
        cap0=False, cap1=True, uv_scale=0.05, part_id=203,
    )

    # --- C. Side Cargo Interface Port Collar at [-24, -14, +88]m (part_id = 204) ---
    port_spec = spec["objects"]["cargo_interface_port"]
    port_pos = np.array(port_spec["position_local_m"], dtype=np.float64)
    port_dir = normalize(np.array(port_spec["outward_normal_local"], dtype=np.float64))
    p_perp = normalize(np.cross(ez, port_dir))
    p_axis_org = vec3(0.0, 0.0, port_pos[2])
    p_r_out = float(port_spec["collar_outer_radius_m"])
    p_r_in_circ = float(port_spec["collar_inner_radius_m"]) / cos_oct

    p_oct_out = regular_polygon_loop(p_r_out, p_r_out, 8, oct_phase)
    p_oct_mid = regular_polygon_loop(p_r_out - 0.8, p_r_out - 0.8, 8, oct_phase)
    p_oct_in = regular_polygon_loop(p_r_in_circ, p_r_in_circ, 8, oct_phase)
    asset.add_hollow_loft(
        "mat_core_ceramic", "mat_core_graphite", "mat_core_graphite",
        p_axis_org, p_perp, ez, port_dir, 21.0, 30.2,
        p_oct_out, p_oct_mid, p_oct_in, p_oct_in, uv_scale=0.05, part_id=204,
    )
    asset.add_hollow_loft(
        "mat_core_graphite", "mat_core_graphite", "mat_core_graphite",
        p_axis_org, p_perp, ez, port_dir, 30.2, 33.0,
        p_oct_out, p_oct_out, p_oct_in, p_oct_in, cap0=True, cap1=True, uv_scale=0.06, part_id=204,
    )
    asset.add_lofted_loop(
        "mat_core_graphite", p_axis_org, p_perp, ez, port_dir, 23.8, 24.4,
        p_oct_in, p_oct_in, cap0=False, cap1=True, uv_scale=0.06, col=(0.55, 0.58, 0.62, 1.0), part_id=204,
    )
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        rad_p = p_perp * math.cos(ang) + ez * math.sin(ang)
        tan_p = -p_perp * math.sin(ang) + ez * math.cos(ang)
        asset.add_box("mat_core_ochre", p_axis_org + port_dir * 31.4 + rad_p * 14.3, rad_p, tan_p, port_dir, 0.75, 1.8, 1.3, uv_scale=0.10, part_id=204)
        asset.add_box("mat_core_beacon", p_axis_org + port_dir * 32.92 + rad_p * 12.6, rad_p, tan_p, port_dir, 0.52, 0.52, 0.16, uv_rect=(0.15, 0.15, 0.85, 0.85), part_id=204)

    # --- D. Forward Open Lattice Truss Neck (z = 24..62m) & Stationary Bearing Stator (z = -24..+24m, part_id = 205) ---
    neck_z = [24.0, 31.6, 39.2, 46.8, 54.4, 62.0]
    neck_r = 12.2
    corners = [(neck_r, neck_r), (-neck_r, neck_r), (-neck_r, -neck_r), (neck_r, -neck_r)]
    for cx, cy in corners:
        asset.add_strut("mat_core_graphite", vec3(cx, cy, neck_z[0]), vec3(cx, cy, neck_z[-1]), 1.4, 1.4, up_hint=ey, part_id=205)
    for k in range(len(neck_z)):
        zk = neck_z[k]
        pts = [vec3(cx, cy, zk) for (cx, cy) in corners]
        for f in range(4):
            asset.add_strut("mat_core_graphite", pts[f], pts[(f + 1) % 4], 1.1, 1.1, up_hint=ez, part_id=205)
        if k < len(neck_z) - 1:
            pts2 = [vec3(cx, cy, neck_z[k + 1]) for (cx, cy) in corners]
            for f in range(4):
                fn = (f + 1) % 4
                asset.add_strut("mat_core_graphite", pts[f], pts2[fn], 0.85, 0.85, up_hint=ez, part_id=205)
                asset.add_strut("mat_core_graphite", pts[fn], pts2[f], 0.85, 0.85, up_hint=ez, part_id=205)
    core_pipe = regular_polygon_loop(9.0, 9.0, 12)
    asset.add_lofted_loop("mat_core_graphite", O, ex, ey, ez, 24.0, 62.5, core_pipe, core_pipe, uv_scale=0.06, col=(0.75, 0.78, 0.82, 1.0), part_id=205)
    asset.add_lofted_loop("mat_core_ceramic", O, ex, ey, ez, 24.0, 27.5, regular_polygon_loop(19.5, 19.5, 8, oct_phase), regular_polygon_loop(16.8, 16.8, 8, oct_phase), cap0=True, cap1=True, uv_scale=0.05, part_id=205)
    asset.add_lofted_loop("mat_core_graphite", O, ex, ey, ez, 58.0, 62.5, regular_polygon_loop(17.5, 17.5, 8, oct_phase), regular_polygon_loop(24.5, 24.5, 8, oct_phase), cap0=True, cap1=False, uv_scale=0.05, part_id=205)

    # Bearing Stator Yoke (z = -24..+24m, r = 18..26m -> exact 3.5m clearance inside rotor r=29.5m!)
    br_spec = spec["objects"]["bearing_yoke_fixed"]
    st_in, st_out = float(br_spec["inner_radius_m"]), float(br_spec["outer_stator_radius_m"])
    st_z0, st_z1 = float(br_spec["z_range_m"][0]), float(br_spec["z_range_m"][1])
    st_prof = [
        (st_out - 0.2, st_z0), (st_out, st_z0 + 1.2), (st_out, st_z0 + 4.2),
        (st_out - 1.4, st_z0 + 5.2), (st_out - 1.4, st_z1 - 5.2),
        (st_out, st_z1 - 4.2), (st_out, st_z1 - 1.2), (st_out - 0.2, st_z1),
        (st_in, st_z1), (st_in, st_z0),
    ]
    st_mats = [
        ("mat_core_graphite", (0.95, 0.96, 1.0, 1.0)),
        ("mat_core_graphite", (0.90, 0.92, 0.96, 1.0)),
        ("mat_core_ceramic",  (1.0, 1.0, 1.0, 1.0)),
        ("mat_core_graphite", (0.80, 0.82, 0.86, 1.0)),
        ("mat_core_ceramic",  (0.96, 0.96, 0.96, 1.0)),
        ("mat_core_graphite", (0.90, 0.92, 0.96, 1.0)),
        ("mat_core_graphite", (0.95, 0.96, 1.0, 1.0)),
        ("mat_core_graphite", (0.88, 0.90, 0.94, 1.0)),
        ("mat_core_graphite", (0.72, 0.75, 0.80, 1.0)),
        ("mat_core_graphite", (0.85, 0.88, 0.92, 1.0)),
    ]
    for k in range(32):
        asset.add_revolved_profile_segment(
            2.0 * math.pi * k / 32, 2.0 * math.pi * (k + 1) / 32,
            st_prof, st_mats, uv_scale=0.05, smooth_circ=True, part_id=206,
        )
    shaft = regular_polygon_loop(14.0, 14.0, 12)
    asset.add_lofted_loop("mat_core_graphite", O, ex, ey, ez, st_z0, st_z1, shaft, shaft, cap0=True, cap1=True, uv_scale=0.06, part_id=206)

    glb_bytes, stats = asset.to_glb_bytes(embed_textures=True)
    out_path.write_bytes(glb_bytes)
    return stats


# ---------------------------------------------------------------------------
# 3. Formal PBR Cargo Shuttle Collision Reference (`shuttle_collision_ref.glb`)
# ---------------------------------------------------------------------------
def build_shuttle_pbr_glb(out_path: Path) -> Dict:
    asset = FormalGlbAsset("cargo_shuttle_01_formal")
    register_std_materials(asset, prefix="mat_shuttle")
    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    O = vec3(0, 0, 0)

    # Forward docking ring & armored nose (z = -22.0 .. -10.2m)
    dock_out = regular_polygon_loop(3.15, 3.15, 8, math.pi / 8.0)
    dock_in = regular_polygon_loop(2.20, 2.20, 8, math.pi / 8.0)
    asset.add_hollow_loft("mat_shuttle_graphite", "mat_shuttle_graphite", "mat_shuttle_graphite", O, ex, ey, ez, -22.0, -20.2, dock_out, dock_out, dock_in, dock_in, cap0=True, cap1=False, uv_scale=0.14, part_id=301)
    asset.add_lofted_loop("mat_shuttle_graphite", O, ex, ey, ez, -20.6, -20.2, dock_in, dock_in, cap0=True, cap1=False, uv_scale=0.14, part_id=301)

    n0, n1, n2, n3 = chamfered_rect_loop(3.4, 2.8, 1.1), chamfered_rect_loop(4.3, 3.6, 1.3), chamfered_rect_loop(4.8, 4.1, 1.5), chamfered_rect_loop(5.0, 4.3, 1.5)
    asset.add_lofted_loop("mat_shuttle_ceramic", O, ex, ey, ez, -20.2, -18.2, n0, n1, cap0=True, uv_scale=0.10, part_id=301)
    asset.add_lofted_loop("mat_shuttle_ochre", O, ex, ey, ez, -18.2, -16.8, chamfered_rect_loop(4.25, 3.55, 1.35), chamfered_rect_loop(4.55, 3.82, 1.42), cap0=True, cap1=True, uv_scale=0.10, part_id=302)
    asset.add_lofted_loop("mat_shuttle_ceramic", O, ex, ey, ez, -16.8, -10.2, n1, n3, cap1=True, uv_scale=0.09, part_id=301)

    # Dorsal bridge brow & visor
    asset.add_lofted_loop("mat_shuttle_ceramic", vec3(0, 3.5, 0), ex, ey, ez, -16.4, -12.2, chamfered_rect_loop(2.6, 1.1, 0.6), chamfered_rect_loop(3.1, 1.35, 0.7), cap0=True, cap1=True, uv_scale=0.12, part_id=301)
    asset.add_box("mat_shuttle_graphite", vec3(0, 3.65, -16.45), ex, ey, ez, 1.9, 0.42, 0.25, uv_scale=0.2, part_id=301)
    for vx in (-0.95, 0.0, 0.95):
        asset.add_box("mat_shuttle_beacon", vec3(vx, 3.65, -16.65), ex, ey, ez, 0.30, 0.14, 0.08, uv_rect=(0.15, 0.15, 0.85, 0.85), part_id=304)

    # Central open graphite spine truss (z = -10.5 .. +13.8)
    sp_hx, sp_hy = 2.05, 2.25
    spine_z = [-10.5, -5.5, -0.5, 4.5, 9.5, 13.8]
    sp_c = [(sp_hx, sp_hy), (-sp_hx, sp_hy), (-sp_hx, -sp_hy), (sp_hx, -sp_hy)]
    for cx, cy in sp_c:
        asset.add_strut("mat_shuttle_graphite", vec3(cx, cy, spine_z[0]), vec3(cx, cy, spine_z[-1]), 0.42, 0.42, up_hint=ey, part_id=303)
    for k in range(len(spine_z)):
        pts = [vec3(cx, cy, spine_z[k]) for (cx, cy) in sp_c]
        for f in range(4):
            asset.add_strut("mat_shuttle_graphite", pts[f], pts[(f + 1) % 4], 0.34, 0.34, up_hint=ez, part_id=303)
        if k < len(spine_z) - 1:
            pts2 = [vec3(cx, cy, spine_z[k + 1]) for (cx, cy) in sp_c]
            for f in range(4):
                fn = (f + 1) % 4
                asset.add_strut("mat_shuttle_graphite", pts[f], pts2[fn], 0.28, 0.28, up_hint=ez, part_id=303)
    asset.add_lofted_loop("mat_shuttle_ceramic", O, ex, ey, ez, -10.5, 13.8, regular_polygon_loop(1.25, 1.25, 8, math.pi / 8.0), regular_polygon_loop(1.25, 1.25, 8, math.pi / 8.0), uv_scale=0.14, part_id=301)

    # Dorsal fin
    asset.add_box("mat_shuttle_graphite", vec3(0, 4.05, 1.0), ex, ey, ez, 0.26, 1.85, 6.2, uv_scale=0.14, part_id=303)
    asset.add_box("mat_shuttle_ceramic", vec3(0, 6.02, 0.5), ex, ey, ez, 0.45, 0.30, 4.5, uv_scale=0.14, part_id=301)

    # Twin lateral beveled ceramic cargo canisters (max |x| = 9.0m exact)
    can_b = chamfered_rect_loop(3.08, 4.30, 1.25)
    can_e = chamfered_rect_loop(2.70, 3.80, 1.15)
    can_o = chamfered_rect_loop(3.20, 4.42, 1.28)
    for sx in (-1.0, 1.0):
        co = vec3(sx * 5.8, -0.35, 0.0)
        asset.add_lofted_loop("mat_shuttle_graphite", co, ex, ey, ez, -9.5, -8.4, can_e, can_b, cap0=True, uv_scale=0.10, part_id=303)
        asset.add_lofted_loop("mat_shuttle_ceramic", co, ex, ey, ez, -8.4, 11.4, can_b, can_b, uv_scale=0.09, part_id=301)
        asset.add_lofted_loop("mat_shuttle_graphite", co, ex, ey, ez, 11.4, 12.5, can_b, can_e, cap1=True, uv_scale=0.10, part_id=303)
        for zt in (-5.2, 1.5, 8.2):
            asset.add_lofted_loop("mat_shuttle_ochre", co, ex, ey, ez, zt - 0.72, zt + 0.72, can_o, can_o, cap0=True, cap1=True, uv_scale=0.12, part_id=302)
            asset.add_strut("mat_shuttle_graphite", vec3(sx * 2.0, -0.35, zt), vec3(sx * 3.1, -0.35, zt), 1.4, 2.8, up_hint=ey, part_id=303)
        asset.add_box("mat_shuttle_beacon", vec3(sx * 8.91, 0.35, -7.8), ex, ey, ez, 0.08, 0.26, 0.52, uv_rect=(0.15, 0.15, 0.85, 0.85), part_id=304)

    # Rear propulsion block + 3 drive nozzles + 4 corner RCS pods (z = +13..+22m)
    pf, pm, pr = chamfered_rect_loop(5.2, 4.3, 1.5), chamfered_rect_loop(5.8, 4.7, 1.7), chamfered_rect_loop(5.1, 4.1, 1.6)
    asset.add_lofted_loop("mat_shuttle_graphite", O, ex, ey, ez, 13.0, 14.5, pf, pm, cap0=True, uv_scale=0.10, part_id=303)
    asset.add_lofted_loop("mat_shuttle_ceramic", O, ex, ey, ez, 14.5, 17.8, pm, pm, uv_scale=0.10, part_id=301)
    asset.add_lofted_loop("mat_shuttle_graphite", O, ex, ey, ez, 17.8, 19.0, pm, pr, cap1=True, uv_scale=0.10, part_id=303)
    for nx, ny in ((-2.65, -1.05), (2.65, -1.05), (0.0, 1.95)):
        no = vec3(nx, ny, 0.0)
        asset.add_hollow_loft(
            "mat_shuttle_graphite", "mat_shuttle_graphite", "mat_shuttle_graphite",
            no, ex, ey, ez, 18.6, 22.0,
            regular_polygon_loop(1.15, 1.15, 12), regular_polygon_loop(1.85, 1.85, 12),
            regular_polygon_loop(0.88, 0.88, 12), regular_polygon_loop(1.58, 1.58, 12),
            cap1=True, smooth_sides=True, uv_scale=0.16, part_id=303,
        )
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        p_pod = vec3(sx * 6.9, sy * 5.2, 16.3)
        asset.add_strut("mat_shuttle_graphite", vec3(sx * 4.5, sy * 3.5, 16.0), p_pod, 0.75, 0.75, up_hint=ez, part_id=303)
        asset.add_box("mat_shuttle_graphite", p_pod, ex, ey, ez, 0.95, 0.90, 1.55, uv_scale=0.20, part_id=303)
        asset.add_box("mat_shuttle_beacon", p_pod + vec3(sx * 0.96, sy * 0.55, 0.9), ex, ey, ez, 0.12, 0.14, 0.24, uv_rect=(0.15, 0.15, 0.85, 0.85), part_id=304)

    glb_bytes, stats = asset.to_glb_bytes(embed_textures=True)
    out_path.write_bytes(glb_bytes)
    return stats


# ---------------------------------------------------------------------------
# 4. Build Authoritative `fit.json` & `material_slots.json`
# ---------------------------------------------------------------------------
def build_fit_json(spec: Dict, out_path: Path) -> Dict:
    cos_oct = math.cos(math.pi / 8.0)
    oct_phase = math.pi / 8.0

    def sample_oct(r_circ: float, z_station: float) -> Dict:
        verts = []
        mids = []
        for i in range(8):
            a0 = oct_phase + 2.0 * math.pi * i / 8.0
            a1 = oct_phase + 2.0 * math.pi * ((i + 1) % 8) / 8.0
            p0 = [round(r_circ * math.cos(a0), 4), round(r_circ * math.sin(a0), 4), round(z_station, 4)]
            p1 = [round(r_circ * math.cos(a1), 4), round(r_circ * math.sin(a1), 4), round(z_station, 4)]
            verts.append(p0)
            mids.append([round(0.5 * (p0[0] + p1[0]), 4), round(0.5 * (p0[1] + p1[1]), 4), round(z_station, 4)])
        return {
            "z_station_m": z_station,
            "z_local_m": round(z_station - 126.0, 4),
            "sides": 8,
            "phase_rad": round(oct_phase, 6),
            "circumradius_m": round(r_circ, 4),
            "flat_to_flat_inradius_m": round(r_circ * cos_oct, 4),
            "vertex_samples_station_m": verts,
            "face_midpoint_samples_station_m": mids,
        }

    fit = {
        "schema_version": "1.0.0",
        "exchange_id": "cowl_v1",
        "target_part": "hub_fixed_spine.forward_docking_cowl_replaceable_shell",
        "units": "meters",
        "handedness": "right-handed",
        "axes": {
            "+X": "Starboard",
            "+Y": "Orbital Up",
            "+Z": "Forward Docking Axis (outward toward approaching shuttle)",
        },
        "origin_station_m": [0.0, 0.0, 126.0],
        "mouth_center_station_m": [0.0, 0.0, 158.0],
        "mouth_center_local_m": [0.0, 0.0, 32.0],
        "axial_span_station_m": [126.0, 158.0],
        "axial_span_local_m": [0.0, 32.0],
        "transform": {
            "local_to_station_row_major": [
                [1.0, 0.0, 0.0, 0.0],
                [0.0, 1.0, 0.0, 0.0],
                [0.0, 0.0, 1.0, 126.0],
                [0.0, 0.0, 0.0, 1.0],
            ],
            "local_to_station_column_major_webgl": [
                1.0, 0.0, 0.0, 0.0,
                0.0, 1.0, 0.0, 0.0,
                0.0, 0.0, 1.0, 0.0,
                0.0, 0.0, 126.0, 1.0,
            ],
            "station_to_local_row_major": [
                [1.0, 0.0, 0.0, 0.0],
                [0.0, 1.0, 0.0, 0.0],
                [0.0, 0.0, 1.0, -126.0],
                [0.0, 0.0, 0.0, 1.0],
            ],
        },
        "cross_sections_and_mating_rings": {
            "aft_mating_outer": sample_oct(23.60, 126.0),
            "aft_mating_flange_peak": sample_oct(24.20, 127.6),
            "mid_structural_groove": sample_oct(22.10, 141.7),
            "fore_armor_shoulder": sample_oct(20.65, 154.0),
            "fore_mouth_outer_lip": sample_oct(19.35, 158.0),
            "cowl_inner_mount_wall": sample_oct(16.20 / cos_oct, 126.0),
            "fixed_core_inner_liner_bore": sample_oct(14.65 / cos_oct, 158.0),
        },
        "axial_bore_radius_profile": [
            {"z_station_m": 115.0, "fixed_core_min_face_r_m": 0.0, "note": "Rear pressurized bulkhead wall (3.0m clear behind shuttle nose z=118.0m at t=9.1s)"},
            {"z_station_m": 115.5, "fixed_core_min_face_r_m": 14.65, "cowl_min_face_r_m": None, "note": "Permanent rear cavity inside hub core"},
            {"z_station_m": 126.0, "fixed_core_min_face_r_m": 14.55, "cowl_min_face_r_m": 16.20, "note": "Aft cowl mating plane; fixed guide rails start at r_face=14.55m"},
            {"z_station_m": 142.0, "fixed_core_min_face_r_m": 14.53, "cowl_min_face_r_m": 16.20, "note": "Mid docking bore; recessed lamps at r_face=14.53m"},
            {"z_station_m": 158.0, "fixed_core_min_face_r_m": 14.53, "cowl_min_face_r_m": 16.20, "note": "Docking mouth rim; 100% open bore, zero cap/obstruction"},
        ],
        "keepout": {
            "nominal_bore_radius_m": 14.50,
            "fixed_core_liner_flat_radius_m": 14.65,
            "fixed_core_barrel_outer_flat_radius_m": 15.95,
            "cowl_min_inner_face_radius_m": 16.00,
            "cowl_design_inner_face_radius_m": 16.20,
            "keepout_volumes": [
                {
                    "id": "docking_bore_cylinder",
                    "type": "cylinder_along_z",
                    "z_station_m": [115.0, 160.0],
                    "radius_m": 14.50,
                    "rule": "STRICTLY FORBIDDEN for any replaceable cowl geometry or permanent rail/lamp to enter r < 14.50m.",
                },
                {
                    "id": "fixed_core_structural_barrel",
                    "type": "octagonal_prism_along_z",
                    "z_station_m": [126.0, 157.4],
                    "flat_inradius_m": 15.95,
                    "rule": "Replaceable cowl inner wall must remain at r_flat >= 16.00m (design 16.20m) to avoid intersecting permanent liner drum.",
                },
                {
                    "id": "hub_rear_interface_and_cargo_port",
                    "type": "halfspace_z_lt",
                    "z_station_max_m": 125.6,
                    "rule": "Replaceable cowl must NOT extend behind z=125.6m; never interfere with hub body, side cargo port [-24,-14,88]m, or bearing stator.",
                },
            ],
        },
        "envelope": {
            "max_outer_radius_m": 26.20,
            "allowed_radial_wall_thickness_m": {"min": 1.60, "max": 8.60},
            "hard_edges_and_seams": [
                "8 longitudinal octagonal bevel seams at angles (22.5 + k*45) deg",
                "Aft mating flange seam at z_station = 126.0 m (z_local = 0.0 m) locking against fixed z=124.5m graphite collar",
                "Fore armored mouth lip bevel at z_station = 154.5..158.0 m (z_local = 28.5..32.0 m)",
            ],
        },
        "tolerances": {
            "axial_mating_tol_m": 0.40,
            "coaxial_centroid_tol_m": 0.50,
            "axis_tilt_tol_deg": 0.50,
            "min_shuttle_swept_clearance_m": 4.50,
            "derivation": (
                "Derived from: (1) cargo_shuttle_01 actual 3D swept max radius in bore = 10.52m across t=6.0..9.1s PCHIP trajectory; "
                "(2) nominal bore r=14.50m leaves >= 3.98m guidance margin inside fixed rails/lamps; "
                "(3) fixed core inner barrel outer wall r_flat=15.95m + 0.25m slip assembly gap sets cowl_design_inner_face=16.20m (>=16.00m hard floor), "
                "giving >= 5.68m radial margin from shuttle swept hull to replaceable cowl; "
                "(4) +/-0.40m axial & +/-0.50m coaxial tolerances correspond to < 1.5px silhouette shift in Camera A 1080p (d=552m, vfov=37.8 deg)."
            ),
        },
        "shuttle_sweep": {
            "verification_method": (
                "Exact 3D vertex sweep of shuttle_collision_ref.glb transformed via Fritsch-Carlson PCHIP interpolation "
                "(identical to exp_orbit_station_h1/js/station_math.js evaluateShuttleState) across 63 samples in t=[6.0, 9.1]s, "
                "compared against exact analytic point-to-triangle face-to-Z-axis distance (NOT vertex-only) across 2m axial slabs."
            ),
            "t_range_s": [6.0, 9.1],
            "keyframes_active_docking": [kf for kf in spec["playback"]["shuttle_keyframes"] if kf["t"] <= 9.1],
        },
        "material_slots_required": ["mat_cowl_ceramic", "mat_cowl_graphite", "mat_cowl_beacon"],
        "h1_conflicts_and_resolutions": [
            {
                "id": "CONFLICT-00_H1_SOLID_RIB_CAP_SEALS_BORE_AT_Z125_7",
                "h1_spec_value": "Open hollow docking cavity to accommodate shuttle center z=140.0m (nose z=118.0m) at t=9.1s",
                "h1_mesh_value": "H1 build_station_glbs.py:1476-1483 builds z=124.5+/-1.2m armor rib using solid add_lofted_loop(cap0=True, cap1=True), sealing the bore at z=125.7m (exact face-to-axis r=0.0m, 136 intruding tris; missed by H1 centroid-only check because cap centroids sit at r=17.2m)",
                "root_cause": "External collar rib was built as a solid capped octagon over the hollow z=115..126m chamber; hidden in H1 normal playback only because shuttle alpha faded to 0 between t=8.4..9.1s.",
                "h2a_resolution": "H2A fixed_core_ref replaces the z=124.5m mating collar with a true hollow annular loft (inner flat-to-flat 14.65m), restoring 100% unobstructed bore to z=115.0m (3.0m nose clearance behind z=118.0m when shuttle is forced opaque). H1 original GLB retained untouched as read-only negative baseline.",
            },
            {
                "id": "CONFLICT-01_CAVITY_DEPTH_32M_VS_43M",
                "h1_spec_value": "station_spec.json docking_bay_interior_depth_m = 32.0 (z=126..158m)",
                "h1_mesh_value": "build_station_glbs.py hollow cavity outer/inner walls extend to z=115.0m (depth 43.0m)",
                "root_cause": "At t=9.1s shuttle center reaches z=140.0m with nose at z_local=-22.0m -> shuttle nose reaches station z=118.0m. Closing bulkhead at z=126.0m causes an 8.0m nose crash.",
                "h2a_resolution": "Permanent fixed_core_ref preserves the open cavity to z=115.0m (3.0m nose clearance behind z=118.0m). Replaceable outer cowl.glb cleanly occupies z=+126.0..+158.0m (length 32.0m) outside the permanent inner liner.",
            },
            {
                "id": "CONFLICT-02_H1_GUIDE_LAMP_PROTRUSION",
                "h1_spec_value": "docking_bay_inner_radius_m = 14.50m",
                "h1_mesh_value": "build_station_glbs.py:1542 docking guide lamps at r=14.48 +/- 0.08 -> inner face at r=14.40m (0.10m inside nominal bore)",
                "root_cause": "Lamp boxes were placed slightly inside the 14.50m rail face.",
                "h2a_resolution": "H2A fixed_core_ref recesses guide rails to r_face=14.56m and guide lamps to r_face=14.53m (strictly >= 14.50m nominal bore). H1 original asset left untouched as read-only baseline.",
            },
        ],
    }
    out_path.write_text(json.dumps(fit, indent=2, ensure_ascii=False), encoding="utf-8")
    return fit


def build_material_slots_json(out_path: Path) -> Dict:
    slots = {
        "schema_version": "1.0.0",
        "exchange_id": "cowl_v1",
        "color_management": {
            "baseColorTexture": "sRGB (decode to linear in shader via srgbToLin)",
            "emissiveTexture": "sRGB (decode to linear in shader via srgbToLin)",
            "metallicRoughnessTexture": "Linear (glTF 2.0: R=AO optional, G=Roughness, B=Metallic; NO sRGB decode)",
            "normalTexture": "Linear (Tangent-space OpenGL +X right, +Y up, +Z out; NO sRGB decode)",
        },
        "cowl_material_slots": [
            {
                "slot_index": 0,
                "name": "mat_cowl_ceramic",
                "part_id": 101,
                "role": "Primary matte bone-white ceramic thermal armor plates",
                "target_roughness_range": [0.62, 0.90],
                "target_metallic_range": [0.04, 0.12],
                "palette_hex": "#cbc5b6",
            },
            {
                "slot_index": 1,
                "name": "mat_cowl_graphite",
                "part_id": 102,
                "role": "Brushed dark graphite structural collar, aft mating flange, inner mount wall, mouth lip & bezels",
                "target_roughness_range": [0.34, 0.72],
                "target_metallic_range": [0.55, 0.88],
                "palette_hex": "#3f444d",
            },
            {
                "slot_index": 2,
                "name": "mat_cowl_beacon",
                "part_id": 103,
                "role": "4 outer corner docking alignment beacons (restrained warm amber, NO neon strips)",
                "target_roughness_range": [0.25, 0.40],
                "target_metallic_range": [0.08, 0.20],
                "palette_hex": "#f5cc7a",
            },
        ],
        "fixed_core_part_ids": {
            "201": "Permanent inner octagonal docking bore liner & mounting drum (z=115..157.4m)",
            "202": "Permanent interior docking guide rails & recessed docking guide lamps",
            "203": "Forward pressurized octagonal hub module, ribs, dorsal bridge & blister (z=62..115m)",
            "204": "Side hollow octagonal cargo_interface_port collar ([-24,-14,88]m)",
            "205": "Forward open graphite central lattice truss neck (z=24..62m)",
            "206": "Stationary bearing stator yoke (z=-24..+24m)",
        },
        "rules_for_04_replacement": [
            "Keep exact material slot names (mat_cowl_ceramic, mat_cowl_graphite, mat_cowl_beacon) or document remapping cleanly.",
            "Keep origin_station_m = [0, 0, 126.0], +Z forward, units = meters, and non-overlapping UV0 in [0,1]^2.",
            "Do NOT include inner docking liner, rails, lamps, rear hub, cargo port, or cap/seal the docking mouth.",
        ],
    }
    out_path.write_text(json.dumps(slots, indent=2, ensure_ascii=False), encoding="utf-8")
    return slots


# ---------------------------------------------------------------------------
# 5. Render camA.png, camB.png, and neutral_34_white.png via WebGL2 + Playwright
#    Uses real PBR textures (sRGB baseColor/emissive, linear normal/metalRough)
# ---------------------------------------------------------------------------
STUDIO_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;overflow:hidden;background:#000;}
canvas{display:block;}
</style></head><body>
<canvas id="c" width="1280" height="720"></canvas>
<script src="/exp_orbit_station_h1/js/station_math.js"></script>
<script>
const VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNorm;
layout(location=2) in vec4 aTan;
layout(location=3) in vec2 aUv;
layout(location=4) in vec4 aCol;
uniform mat4 uModel, uViewProj;
uniform mat3 uNormalMat;
out vec3 vWorldPos, vWorldNorm, vWorldTan;
out float vTanSign;
out vec2 vUv;
out vec4 vCol;
void main(){
  vec4 wp = uModel * vec4(aPos, 1.0);
  vWorldPos = wp.xyz;
  vWorldNorm = normalize(uNormalMat * aNorm);
  vWorldTan = normalize(uNormalMat * aTan.xyz);
  vTanSign = aTan.w;
  vUv = aUv;
  vCol = aCol;
  gl_Position = uViewProj * wp;
}`;

const FS = `#version 300 es
precision highp float;
in vec3 vWorldPos, vWorldNorm, vWorldTan;
in float vTanSign;
in vec2 vUv;
in vec4 vCol;
out vec4 fragColor;
uniform sampler2D uBaseColor, uMetalRough, uNormalMap, uEmissive;
uniform float uHasEmissive;
uniform vec3 uCamPos, uSunDir, uSunCol, uFillDir, uFillCol, uAmbSky, uAmbGnd;
uniform float uSunI, uFillI, uAmbI, uExposure;
float s2l(float c){c=max(c,0.0);return c<=0.04045?c/12.92:pow((c+0.055)/1.055,2.4);}
vec3 srgbToLin(vec3 c){return vec3(s2l(c.r),s2l(c.g),s2l(c.b));}
float l2s(float c){c=max(c,0.0);return c<=0.0031308?12.92*c:1.055*pow(c,1.0/2.4)-0.055;}
vec3 linToSrgb(vec3 c){return vec3(l2s(c.r),l2s(c.g),l2s(c.b));}
vec3 aces(vec3 x){x=max(x,vec3(0.0));return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.0,1.0);}
void main(){
  vec3 N = normalize(vWorldNorm);
  if(!gl_FrontFacing) N = -N;
  vec3 T = normalize(vWorldTan - N * dot(N, vWorldTan));
  vec3 B = cross(N, T) * vTanSign;
  vec3 mapN = texture(uNormalMap, vUv).xyz * 2.0 - 1.0;
  N = normalize(T * mapN.x * 0.85 + B * mapN.y * 0.85 + N * max(mapN.z, 0.08));

  vec3 albedo = srgbToLin(texture(uBaseColor, vUv).rgb) * vCol.rgb;
  vec3 mr = texture(uMetalRough, vUv).rgb;
  float ao = clamp(mr.r, 0.25, 1.0);
  float rough = clamp(mr.g, 0.18, 0.96);
  float metal = clamp(mr.b, 0.0, 1.0);
  vec3 emissive = uHasEmissive > 0.5 ? srgbToLin(texture(uEmissive, vUv).rgb) * 1.4 : vec3(0.0);

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);
  vec3 F0 = mix(vec3(0.04), albedo, metal);

  // GGX direct key
  float ndl = max(dot(N, L), 0.0);
  vec3 H = normalize(V + L);
  float ndh = max(dot(N, H), 0.0);
  float ndv = max(dot(N, V), 0.001);
  float a = rough * rough;
  float a2 = a * a;
  float d = ndh * ndh * (a2 - 1.0) + 1.0;
  float D = a2 / max(3.14159265 * d * d, 1e-4);
  float G = 1.0 / max(4.0 * max(ndl, 0.14) * max(ndv, 0.16), 0.25);
  float fres = pow(1.0 - max(dot(V, H), 0.0), 5.0);
  vec3 F = F0 + (1.0 - F0) * fres * 0.6;
  vec3 spec = F * min(D * G, 3.0) * smoothstep(0.02, 0.20, ndl);
  vec3 diff = albedo * (1.0 - metal * 0.88) / 3.14159265;

  // Fill + hemisphere ambient
  float ndf = max(dot(N, normalize(uFillDir)), 0.0);
  float hemi = N.y * 0.5 + 0.5;
  vec3 amb = mix(uAmbGnd, uAmbSky, hemi) * uAmbI * ao;

  vec3 col = albedo * (1.0 - metal * 0.65) * amb
           + (diff * ndl * 3.14159265 + spec * 0.65) * uSunCol * uSunI
           + diff * ndf * 3.14159265 * uFillCol * uFillI * ao
           + emissive;
  fragColor = vec4(linToSrgb(aces(col * uExposure)), 1.0);
}`;

async function loadGlbMulti(gl, url) {
  const buf = await (await fetch(url)).arrayBuffer();
  const dv = new DataView(buf);
  const jlen = dv.getUint32(12, true);
  const gltf = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, jlen)));
  const binOff = 20 + jlen + 8;
  const binLen = dv.getUint32(20 + jlen, true);
  const bin = new Uint8Array(buf, binOff, binLen);

  function sliceAcc(idx) {
    const acc = gltf.accessors[idx];
    const bv = gltf.bufferViews[acc.bufferView];
    const s = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    const comps = {SCALAR:1,VEC2:2,VEC3:3,VEC4:4}[acc.type];
    const cbytes = {5121:1,5123:2,5125:4,5126:4}[acc.componentType];
    return { acc, comps, data: new Uint8Array(bin.buffer, bin.byteOffset + s, acc.count * comps * cbytes) };
  }

  function makeSolidTex(r,g,b,a) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([r,g,b,a]));
    return t;
  }

  const textures = [];
  for (const imgDef of (gltf.images || [])) {
    const bv = gltf.bufferViews[imgDef.bufferView];
    const slice = new Uint8Array(bin.buffer, bin.byteOffset + (bv.byteOffset || 0), bv.byteLength);
    const blob = new Blob([slice], { type: imgDef.mimeType || 'image/png' });
    const bmp = await createImageBitmap(blob, { imageOrientation: 'none', colorSpaceConversion: 'none' });
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, bmp);
    gl.generateMipmap(gl.TEXTURE_2D);
    bmp.close();
    textures.push(t);
  }
  const whiteTex = makeSolidTex(255,255,255,255);
  const flatNormTex = makeSolidTex(128,128,255,255);
  const defMrTex = makeSolidTex(255,180,20,255);
  const blackTex = makeSolidTex(0,0,0,255);

  const prims = [];
  for (const p of gltf.meshes[0].primitives) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const bindA = (loc, name, fb) => {
      if (p.attributes[name] === undefined) { gl.disableVertexAttribArray(loc); gl.vertexAttrib4fv(loc, fb); return; }
      const sl = sliceAcc(p.attributes[name]);
      const b = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, sl.data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, sl.comps, sl.acc.componentType, false, 0, 0);
    };
    bindA(0, 'POSITION', [0,0,0,1]);
    bindA(1, 'NORMAL', [0,0,1,0]);
    bindA(2, 'TANGENT', [1,0,0,1]);
    bindA(3, 'TEXCOORD_0', [0,0,0,0]);
    bindA(4, 'COLOR_0', [1,1,1,1]);
    const isl = sliceAcc(p.indices);
    const ib = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, isl.data, gl.STATIC_DRAW);
    gl.bindVertexArray(null);

    const mat = gltf.materials[p.material] || {};
    const pbr = mat.pbrMetallicRoughness || {};
    const getT = (obj, def) => (obj && obj.index !== undefined) ? textures[gltf.textures[obj.index].source] : def;
    prims.push({
      vao, count: isl.acc.count, type: isl.acc.componentType,
      baseTex: getT(pbr.baseColorTexture, whiteTex),
      mrTex: getT(pbr.metallicRoughnessTexture, defMrTex),
      normTex: getT(mat.normalTexture, flatNormTex),
      emTex: getT(mat.emissiveTexture, blackTex),
      hasEm: !!(mat.emissiveTexture),
    });
  }
  return prims;
}

window.__studioRender = async function(cfg) {
  const canvas = document.getElementById('c');
  canvas.width = cfg.width; canvas.height = cfg.height;
  const gl = canvas.getContext('webgl2', { antialias: true, preserveDrawingBuffer: true, alpha: false });
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if(!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw gl.getShaderInfoLog(o); return o; };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS));
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw gl.getProgramInfoLog(prog);

  const M = window.H1StationMath;
  const view = M.mat4LookAt(cfg.eye, cfg.target, cfg.up || [0,1,0]);
  const proj = M.mat4Perspective(cfg.vfov || 37.8, cfg.width / cfg.height, 2.0, 4000.0);
  const vp = M.mat4Mul(proj, view);

  gl.viewport(0, 0, cfg.width, cfg.height);
  gl.clearColor(cfg.bg[0], cfg.bg[1], cfg.bg[2], 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);
  gl.disable(gl.CULL_FACE);
  gl.useProgram(prog);

  gl.uniformMatrix4fv(gl.getUniformLocation(prog, 'uViewProj'), false, vp);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uCamPos'), cfg.eye);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uSunDir'), cfg.sunDir);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uSunCol'), cfg.sunCol);
  gl.uniform1f(gl.getUniformLocation(prog, 'uSunI'), cfg.sunI);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uFillDir'), cfg.fillDir);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uFillCol'), cfg.fillCol);
  gl.uniform1f(gl.getUniformLocation(prog, 'uFillI'), cfg.fillI);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uAmbSky'), cfg.ambSky);
  gl.uniform3fv(gl.getUniformLocation(prog, 'uAmbGnd'), cfg.ambGnd);
  gl.uniform1f(gl.getUniformLocation(prog, 'uAmbI'), cfg.ambI);
  gl.uniform1f(gl.getUniformLocation(prog, 'uExposure'), cfg.exposure || 1.08);

  for (const item of cfg.models) {
    const prims = await loadGlbMulti(gl, item.url);
    const modelMat = new Float32Array(item.modelMatColMajor);
    const nMat = M.mat3NormalFromMat4(modelMat);
    gl.uniformMatrix4fv(gl.getUniformLocation(prog, 'uModel'), false, modelMat);
    gl.uniformMatrix3fv(gl.getUniformLocation(prog, 'uNormalMat'), false, nMat);
    for (const p of prims) {
      gl.bindVertexArray(p.vao);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, p.baseTex); gl.uniform1i(gl.getUniformLocation(prog, 'uBaseColor'), 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, p.mrTex); gl.uniform1i(gl.getUniformLocation(prog, 'uMetalRough'), 1);
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, p.normTex); gl.uniform1i(gl.getUniformLocation(prog, 'uNormalMap'), 2);
      gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, p.emTex); gl.uniform1i(gl.getUniformLocation(prog, 'uEmissive'), 3);
      gl.uniform1f(gl.getUniformLocation(prog, 'uHasEmissive'), p.hasEm ? 1.0 : 0.0);
      gl.drawElements(gl.TRIANGLES, p.count, p.type, 0);
    }
  }
  gl.finish();
  return true;
};
</script></body></html>
"""


def render_cowl_views(spec: Dict, fit: Dict, out_dir: Path) -> None:
    tmp_html = EXP_DIR / "tools" / "_tmp_cowl_studio.html"
    tmp_html.write_text(STUDIO_HTML, encoding="utf-8")

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    handler = functools.partial(QuietHandler, directory=str(REPO_ROOT))
    class ReuseTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
        allow_reuse_address = True
        daemon_threads = True

    srv = ReuseTCPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    try:
        from playwright.sync_api import sync_playwright
        ident = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]
        cowl_mat = fit["transform"]["local_to_station_column_major_webgl"]
        camA = spec["cameras"]["camera_A"]
        camB = spec["cameras"]["camera_B"]
        sun_def = spec["lighting"]["presets"]["sun_default"]["sun_dir_world"]

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=[
                "--use-gl=angle", "--use-angle=swiftshader",
                "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"
            ])
            page = browser.new_page(viewport={"width": 1280, "height": 960})

            # 1) camA.png: Assembled local cowl + fixed core in exact Camera A framing!
            page.set_viewport_size({"width": 1280, "height": 720})
            page.goto(f"http://127.0.0.1:{port}/exp_orbit_h2a/tools/_tmp_cowl_studio.html", wait_until="networkidle")
            page.evaluate("""(cfg) => window.__studioRender(cfg)""", {
                "width": 1280, "height": 720,
                "eye": camA["position_world_m"], "target": camA["target_world_m"], "vfov": 37.8,
                "bg": [0.035, 0.052, 0.088],
                "sunDir": sun_def, "sunCol": [1.0, 0.94, 0.84], "sunI": 2.35,
                "fillDir": [-0.08, -0.94, -0.33], "fillCol": [0.34, 0.56, 0.82], "fillI": 0.65,
                "ambSky": [0.12, 0.16, 0.24], "ambGnd": [0.16, 0.24, 0.36], "ambI": 0.55,
                "exposure": 1.08,
                "models": [
                    {"url": "/exp_orbit_h2a/exchange/cowl_v1/fixed_core_ref.glb", "modelMatColMajor": ident},
                    {"url": "/exp_orbit_h2a/exchange/cowl_v1/cowl.glb", "modelMatColMajor": cowl_mat},
                ],
            })
            page.locator("#c").screenshot(path=str(out_dir / "camA.png"))

            # 2) camB.png: Assembled local cowl + fixed core in exact Camera B (-20 deg)!
            page.goto(f"http://127.0.0.1:{port}/exp_orbit_h2a/tools/_tmp_cowl_studio.html", wait_until="networkidle")
            page.evaluate("""(cfg) => window.__studioRender(cfg)""", {
                "width": 1280, "height": 720,
                "eye": camB["position_world_m"], "target": camB["target_world_m"], "vfov": 37.8,
                "bg": [0.035, 0.052, 0.088],
                "sunDir": sun_def, "sunCol": [1.0, 0.94, 0.84], "sunI": 2.35,
                "fillDir": [-0.08, -0.94, -0.33], "fillCol": [0.34, 0.56, 0.82], "fillI": 0.65,
                "ambSky": [0.12, 0.16, 0.24], "ambGnd": [0.16, 0.24, 0.36], "ambI": 0.55,
                "exposure": 1.08,
                "models": [
                    {"url": "/exp_orbit_h2a/exchange/cowl_v1/fixed_core_ref.glb", "modelMatColMajor": ident},
                    {"url": "/exp_orbit_h2a/exchange/cowl_v1/cowl.glb", "modelMatColMajor": cowl_mat},
                ],
            })
            page.locator("#c").screenshot(path=str(out_dir / "camB.png"))

            # 3) neutral_34_white.png: Isolated replaceable cowl.glb on pure neutral white backdrop, 3/4 view for 04!
            page.set_viewport_size({"width": 1280, "height": 960})
            page.goto(f"http://127.0.0.1:{port}/exp_orbit_h2a/tools/_tmp_cowl_studio.html", wait_until="networkidle")
            page.evaluate("""(cfg) => window.__studioRender(cfg)""", {
                "width": 1280, "height": 960,
                "eye": [-52.0, 26.0, 74.0], "target": [0.0, 0.0, 16.0], "vfov": 36.0,
                "bg": [0.955, 0.960, 0.970],
                "sunDir": [0.55, 0.65, 0.52], "sunCol": [1.0, 0.99, 0.97], "sunI": 1.65,
                "fillDir": [-0.65, -0.25, 0.45], "fillCol": [0.88, 0.92, 0.98], "fillI": 0.85,
                "ambSky": [0.68, 0.70, 0.74], "ambGnd": [0.52, 0.54, 0.58], "ambI": 0.72,
                "exposure": 1.02,
                "models": [
                    {"url": "/exp_orbit_h2a/exchange/cowl_v1/cowl.glb", "modelMatColMajor": ident},
                ],
            })
            page.locator("#c").screenshot(path=str(out_dir / "neutral_34_white.png"))
            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()
        if tmp_html.exists():
            tmp_html.unlink()


# ---------------------------------------------------------------------------
# 6. Build Strict `freeze.json` & `cowl_v1.zip`
# ---------------------------------------------------------------------------
def build_freeze_and_zip(out_dir: Path, spec_path: Path, verify_res: Dict) -> Tuple[Path, str, Path, str]:
    file_roles = [
        ("cowl.glb", "replaceable_outer_armor_cowl_glb"),
        ("fixed_core_ref.glb", "permanent_fixed_hub_core_and_inner_liner_reference_glb"),
        ("shuttle_collision_ref.glb", "cargo_shuttle_01_collision_and_sweep_reference_glb"),
        ("fit.json", "authoritative_assembly_fit_keepout_and_tolerance_contract"),
        ("material_slots.json", "material_slots_pbr_encoding_and_part_id_registry"),
        ("camA.png", "camera_A_assembled_cowl_and_core_reference_render"),
        ("camB.png", "camera_B_20deg_assembled_cowl_and_core_reference_render"),
        ("uv.png", "cowl_uv0_non_overlapping_unwrap_layout_chart"),
        ("neutral_34_white.png", "neutral_white_bg_3_4_view_for_04_image_to_3d"),
        ("verify_cowl_fit.py", "standalone_geometry_uv_material_and_swept_clearance_validator"),
    ]

    files_list = []
    for rel, role in file_roles:
        fp = out_dir / rel
        assert fp.exists(), f"Missing required cowl_v1 deliverable: {fp}"
        files_list.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": role,
        })

    freeze = {
        "version": "cowl_v1",
        "status": "frozen_verified_pass",
        "inputs": {
            "repository": "nancun1145/starfire",
            "parent_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "station_spec_path": "exp_orbit_station_h1/station_spec.json",
            "station_spec_sha256": sha256_file(spec_path),
            "concept_art_path": "exp_orbit_station_h1/assets/concept/concept_art_hero.webp",
            "concept_art_sha256": sha256_file(H1_DIR / "assets" / "concept" / "concept_art_hero.webp"),
            "f_ship_npr_commit": "feb35f8dfa5db649a8402b25a6bc08c353e6e18b",
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking axis",
            "cowl_local_origin_station_m": [0.0, 0.0, 126.0],
            "color_space": "baseColor/emissive = sRGB; normal/metallicRoughness = Linear",
            "time_base": "10.0s @ 30fps (300 frames, t=10.0s loop probe)",
            "immutability_policy": "Any change to cowl UV0, local_to_station transform, or material slot names requires version bump (cowl_v2).",
        },
        "verification_summary": {
            "original_cowl_passed": verify_res["original_cowl"]["overall_passed"],
            "counterexample_blocked_bore_caught": verify_res["counterexample_blocked_bore"]["caught"],
            "counterexample_misaligned_axis_caught": verify_res["counterexample_misaligned_axis"]["caught"],
            "exact_cowl_min_face_to_axis_r_m": verify_res["original_cowl"]["checks"]["face_to_axis_clearance"]["stats"]["exact_min_face_to_axis_r_m"],
            "shuttle_radial_clearance_to_cowl_m": verify_res["original_cowl"]["checks"]["shuttle_swept_clearance"]["stats"]["radial_clearance_to_cowl_m"],
            "fixed_core_min_face_r_m": verify_res["original_cowl"]["checks"]["shuttle_swept_clearance"]["stats"]["fixed_core_min_face_r_m"],
            "rear_bulkhead_nose_clearance_m": verify_res["original_cowl"]["checks"]["shuttle_swept_clearance"]["stats"]["rear_bulkhead_nose_clearance_m"],
        },
        "files": files_list,
    }
    freeze_path = out_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False), encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    # Create deterministic cowl_v1.zip
    zip_path = out_dir.parent / "cowl_v1.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel, _ in file_roles + [("freeze.json", "freeze_manifest")]:
            fp = out_dir / rel
            zi = zipfile.ZipInfo(f"cowl_v1/{rel}", date_time=(2026, 12, 13, 16, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, fp.read_bytes())
    zip_sha = sha256_file(zip_path)
    return freeze_path, freeze_sha, zip_path, zip_sha


def main() -> None:
    COWL_OUT.mkdir(parents=True, exist_ok=True)
    spec_path = H1_DIR / "station_spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    print("[cowl_v1] 1/5 Building formal cowl.glb, fixed_core_ref.glb, shuttle_collision_ref.glb...")
    cowl_stats, uv_shells = build_cowl_replaceable_glb(COWL_OUT / "cowl.glb")
    core_stats = build_fixed_core_ref_glb(spec, COWL_OUT / "fixed_core_ref.glb")
    shuttle_stats = build_shuttle_pbr_glb(COWL_OUT / "shuttle_collision_ref.glb")
    print("  cowl.glb:", cowl_stats)
    print("  fixed_core_ref.glb:", core_stats)
    print("  shuttle_collision_ref.glb:", shuttle_stats)

    print("[cowl_v1] 2/5 Writing fit.json, material_slots.json, uv.png, verify_cowl_fit.py...")
    fit = build_fit_json(spec, COWL_OUT / "fit.json")
    build_material_slots_json(COWL_OUT / "material_slots.json")
    draw_cowl_uv_chart(COWL_OUT / "cowl.glb", uv_shells, COWL_OUT / "uv.png")
    shutil.copy2(TOOLS_DIR / "verify_cowl_fit.py", COWL_OUT / "verify_cowl_fit.py")

    print("[cowl_v1] 3/5 Rendering camA.png, camB.png, neutral_34_white.png via WebGL2 PBR...")
    render_cowl_views(spec, fit, COWL_OUT)

    print("[cowl_v1] 4/5 Running standalone verify_cowl_fit.py --self-test + H1 legacy conflict audit...")
    verify_json_tmp = EXP_DIR / "deliverables" / "cowl_v1_verify_report.json"
    cmd = [
        sys.executable,
        str(COWL_OUT / "verify_cowl_fit.py"),
        "--cowl", str(COWL_OUT / "cowl.glb"),
        "--fit", str(COWL_OUT / "fit.json"),
        "--core", str(COWL_OUT / "fixed_core_ref.glb"),
        "--shuttle", str(COWL_OUT / "shuttle_collision_ref.glb"),
        "--self-test",
        "--h1-proxy", str(H1_DIR / "assets" / "meshes" / "fixed_occluder_proxy.glb"),
        "--json-out", str(verify_json_tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print("VERIFY FAILED!\nSTDOUT:", proc.stdout, "\nSTDERR:", proc.stderr)
        sys.exit(1)
    verify_res = json.loads(verify_json_tmp.read_text(encoding="utf-8"))
    print("  verify_cowl_fit.py PASS:", json.dumps({
        "original_passed": verify_res["original_cowl"]["overall_passed"],
        "blocked_bore_caught": verify_res["counterexample_blocked_bore"]["caught"],
        "misaligned_caught": verify_res["counterexample_misaligned_axis"]["caught"],
        "h1_audit": verify_res.get("h1_legacy_conflict_audit"),
    }, indent=2, ensure_ascii=False))

    print("[cowl_v1] 5/5 Writing freeze.json and packaging cowl_v1.zip...")
    freeze_path, freeze_sha, zip_path, zip_sha = build_freeze_and_zip(COWL_OUT, spec_path, verify_res)
    print(f"  FROZEN: {freeze_path}  SHA-256 = {freeze_sha}")
    print(f"  ARCHIVE: {zip_path} ({zip_path.stat().st_size} B)  SHA-256 = {zip_sha}")


if __name__ == "__main__":
    main()
