#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A)
Parametric Formal 3D Orbital Station GLB Builder.

Builds:
  1. Modular Single-Segment Prototype (exp_orbit_h2a/assets/ring_segment_test/):
       - ring_segment_15deg.glb           (one repeatable 15-deg curved ceramic ring sector + deep recessed Warren truss + enclosed portholes)
       - ring_single_segment_in_station.glb (one 15-deg segment + 1 spoke + 1 radiator wing prototype for pre-replication inspection)
  2. Full Formal Station GLBs (exp_orbit_h2a/assets/meshes/):
       - habitat_ring_formal.glb          (24 arrayed 15-deg segments, ochre 44-78 deg sector + trailing gantry, 3 open truss spokes, rotating bearing raceway)
       - habitat_ring_lod1.glb            (mid-distance LOD1 verification mesh, simplified inner truss & ribs)
       - hub_fixed_body_formal.glb        (full stationary axial spine z=-195..+157.4m WITHOUT outer cowl + bearing stator + cargo port + 3 asymmetric radiator wings)
       - cowl_replaceable_v1.glb          (exact byte-for-byte copy of frozen exchange/cowl_v1/cowl.glb)
       - cowl_alt_test.glb                (ochre-armored alternate replaceable cowl sharing exact fit.json interface for swap/restore verification)
       - cargo_shuttle_formal.glb         (exact byte-for-byte copy of frozen exchange/cowl_v1/shuttle_collision_ref.glb)
       - cargo_pod_formal.glb             (independent expandable side cargo_pod_01 at [-49,-28.6,88]m)
       - station_build_manifest.json      (editable parameters, modular array/instancing/LOD plan, clearance audit, hashes)

Reads exp_orbit_station_h1/station_spec.json strictly read-only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

TOOLS_DIR = Path(__file__).resolve().parent
EXP_DIR = TOOLS_DIR.parent
REPO_ROOT = EXP_DIR.parent
H1_SPEC_PATH = REPO_ROOT / "exp_orbit_station_h1" / "station_spec.json"
TEX_DIR = EXP_DIR / "assets" / "textures"
COWL_V1_DIR = EXP_DIR / "exchange" / "cowl_v1"

sys.path.insert(0, str(TOOLS_DIR))
from h2a_mesh_lib import (  # noqa: E402
    FormalGlbAsset,
    chamfered_rect_loop,
    hash01,
    normalize,
    regular_polygon_loop,
    vec3,
)

# ---------------------------------------------------------------------------
# Explicit Editable Parametric Controls (exported to station_build_manifest.json)
# ---------------------------------------------------------------------------
STATION_PARAMS: Dict = {
    "ring_module_span_deg": 15.0,
    "ring_module_count": 24,
    "ring_subdivisions_per_module": 3,        # 5 deg smooth curvature sub-strips
    "ring_major_bulkhead_step_deg": 30.0,     # 12 dark-graphite structural bulkhead rings (matching concept_art_hero!)
    "ring_minor_ceramic_rib_step_deg": 15.0,  # subtle ceramic armor seam ribs between major bulkheads
    "ring_inner_truss_depth_m": 6.4,          # deep recessed inner open Warren truss gallery (r = 108..114.4m)
    "ring_inner_promenade_recess_m": 2.4,     # recessed shadowed inner window promenade (strictly zero wall bleed)
    "spoke_lattice_bays": 7,
    "spoke_cage_half_width_m": 5.3,
    "spoke_transfer_tube_radius_m": 2.25,
    "radiator_louver_bay_target_len_m": 13.5,
    "cowl_local_origin_station_m": [0.0, 0.0, 126.0],
    "bearing_stator_outer_r_m": 26.0,
    "bearing_rotor_inner_r_m": 29.5,
    "bearing_radial_clearance_m": 3.5,
}

# Material Part IDs (stored in glTF custom attribute `_PART_ID`)
PART_RING_CERAMIC = 10
PART_RING_TRUSS = 11
PART_RING_OCHRE = 12
PART_RING_GANTRY = 13
PART_RING_PORTHOLE = 14
PART_SPOKE_TRUSS = 15
PART_BEARING_ROTOR = 16

PART_HUB_NECK = 20
PART_HUB_BODY = 21
PART_HUB_DOCK_LINER = 22
PART_HUB_DOCK_RAILS = 23
PART_CARGO_PORT = 24
PART_BEARING_STATOR = 25
PART_AFT_SPINE = 26
PART_RADIATOR_WINGS = 27

PART_CARGO_POD = 30
PART_COWL_ALT = 40


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def register_station_materials(asset: FormalGlbAsset, prefix: str = "mat_station") -> Dict[str, str]:
    """Bind the 4 formal PBR materials with real embedded PNG textures."""
    m_cer = f"{prefix}_ceramic"
    m_gra = f"{prefix}_graphite"
    m_och = f"{prefix}_ochre"
    m_emi = f"{prefix}_emissive"

    asset.define_material(
        m_cer,
        base_color_png=TEX_DIR / "ceramic_baseColor.png",
        metal_rough_png=TEX_DIR / "ceramic_metallicRoughness.png",
        normal_png=TEX_DIR / "ceramic_normal.png",
        emissive_png=None,
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        part_id_default=PART_RING_CERAMIC,
    )
    asset.define_material(
        m_gra,
        base_color_png=TEX_DIR / "graphite_baseColor.png",
        metal_rough_png=TEX_DIR / "graphite_metallicRoughness.png",
        normal_png=TEX_DIR / "graphite_normal.png",
        emissive_png=None,
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        part_id_default=PART_RING_TRUSS,
    )
    asset.define_material(
        m_och,
        base_color_png=TEX_DIR / "ochre_baseColor.png",
        metal_rough_png=TEX_DIR / "ochre_metallicRoughness.png",
        normal_png=TEX_DIR / "ochre_normal.png",
        emissive_png=None,
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        part_id_default=PART_RING_OCHRE,
    )
    asset.define_material(
        m_emi,
        base_color_png=TEX_DIR / "emissive_baseColor.png",
        metal_rough_png=TEX_DIR / "emissive_metallicRoughness.png",
        normal_png=TEX_DIR / "emissive_normal.png",
        emissive_png=TEX_DIR / "emissive_emissive.png",
        base_color_factor=(1.0, 1.0, 1.0, 1.0),
        metallic_factor=1.0,
        roughness_factor=1.0,
        emissive_factor=(1.0, 0.88, 0.62),
        part_id_default=PART_RING_PORTHOLE,
    )
    return {"ceramic": m_cer, "graphite": m_gra, "ochre": m_och, "emissive": m_emi}


def panel_tint(seed: int, base: Tuple[float, float, float] = (1.0, 1.0, 1.0), spread: float = 0.045) -> Tuple[float, float, float, float]:
    dv = (hash01(seed * 37 + 11) - 0.5) * 2.0 * spread
    dw = (hash01(seed * 71 + 19) - 0.5) * 2.0 * (spread * 0.45)
    return (
        max(0.15, min(1.08, base[0] + dv + dw)),
        max(0.15, min(1.08, base[1] + dv + dw * 0.25)),
        max(0.15, min(1.08, base[2] + dv - dw * 0.85)),
        1.0,
    )


# ---------------------------------------------------------------------------
# 1. Modular Habitat Ring Segment Builder (Repeatable 15-deg Architectural Unit)
# ---------------------------------------------------------------------------
def build_ring_profiles(r_in: float, r_out: float, z_half: float, mats: Dict[str, str]):
    """Return CCW (r, z) profiles & per-edge material assignments calibrated to concept_art_hero.webp."""
    m_cer, m_gra, m_och = mats["ceramic"], mats["graphite"], mats["ochre"]

    # Sculptural chamfered habitat shell with deep recessed inner open truss trough & shadowed promenade
    # Exact outer envelope: r_out = 148.0 (on rib collars), shell = 146.9, z = ±18.2 (rib collars ±19.0), r_in = 108.0
    main_profile = [
        (r_out - 1.1, -11.4),   # 0->1  broad outer rim vertical armor plate
        (r_out - 1.1,  11.4),   # 1->2  outer-front 45-deg chamfer
        (r_out - 7.4,  z_half - 0.8),  # 2->3  outer-front bevel shoulder
        (r_out - 12.2, z_half - 0.8),  # 3->4  subtle step into front ceramic armor deck
        (r_in + 14.5,  z_half - 0.6),  # 4->5  broad front bone-white ceramic promenade deck
        (r_in + 9.2,   15.2),   # 5->6  inner-front architectural bevel
        (r_in + 7.0,   14.4),   # 6->7  recessed inner truss gallery wall (outer lip)
        (r_in + 7.0,   10.0),   # 7->8  deep inner truss trough floor (open lattice sits here!)
        (r_in + 2.4,   10.0),   # 8->9  inner promenade eyebrow lip
        (r_in + 2.4,   -10.0),  # 9->10 recessed dark inner promenade wall (porthole pockets sit strictly on this wall!)
        (r_in + 7.0,   -10.0),  # 10->11 aft inner truss trough floor
        (r_in + 7.0,   -14.4),  # 11->12 aft inner truss gallery wall
        (r_in + 9.2,   -15.2),  # 12->13 inner-aft bevel
        (r_in + 14.5,  -(z_half - 0.6)),  # 13->14 broad aft bone-white ceramic deck
        (r_out - 12.2, -(z_half - 0.8)),  # 14->15 aft step
        (r_out - 7.4,  -(z_half - 0.8)),  # 15->16 outer-aft chamfer
    ]

    cer_hi = (1.00, 0.99, 0.97, 1.0)
    cer_mid = (0.95, 0.94, 0.91, 1.0)
    cer_sh = (0.88, 0.87, 0.85, 1.0)
    gra_mid = (0.95, 0.96, 0.99, 1.0)
    gra_dk = (0.72, 0.74, 0.78, 1.0)
    och_hi = (1.02, 0.98, 0.92, 1.0)
    och_dk = (0.86, 0.82, 0.76, 1.0)

    normal_mats = [
        (m_cer, cer_hi),    # 0->1 outer vertical rim
        (m_cer, cer_mid),   # 1->2 outer-front chamfer
        (m_cer, cer_hi),    # 2->3 outer front deck strip
        (m_cer, cer_hi),    # 3->4 broad front ceramic face
        (m_cer, cer_mid),   # 4->5 inner-front bevel
        (m_gra, gra_mid),   # 5->6 truss gallery bevel lip
        (m_gra, gra_dk),    # 6->7 truss trough floor (deep recessed dark)
        (m_gra, gra_mid),   # 7->8 inner eyebrow step
        (m_gra, gra_dk),    # 8->9 recessed inner promenade wall
        (m_gra, gra_mid),   # 9->10 aft eyebrow step
        (m_gra, gra_dk),    # 10->11 aft truss trough floor
        (m_gra, gra_mid),   # 11->12 aft truss bevel lip
        (m_cer, cer_mid),   # 12->13 inner-aft bevel
        (m_cer, cer_hi),    # 13->14 broad aft ceramic face
        (m_cer, cer_sh),    # 14->15 outer aft deck strip
        (m_cer, cer_mid),   # 15->0 outer-aft chamfer
    ]

    # Slightly proud insulated ochre-gold maintenance cladding (+0.45m outer, +0.35m axial)
    ochre_profile = [
        (r_out - 0.65, -11.5),
        (r_out - 0.65,  11.5),
        (r_out - 7.1,  z_half - 0.45),
        (r_out - 12.0, z_half - 0.45),
        (r_in + 14.3,  z_half - 0.35),
        (r_in + 9.1,   15.4),
        (r_in + 7.0,   14.4),
        (r_in + 7.0,   10.0),
        (r_in + 2.4,   10.0),
        (r_in + 2.4,   -10.0),
        (r_in + 7.0,   -10.0),
        (r_in + 7.0,   -14.4),
        (r_in + 9.1,   -15.4),
        (r_in + 14.3,  -(z_half - 0.35)),
        (r_out - 12.0, -(z_half - 0.45)),
        (r_out - 7.1,  -(z_half - 0.45)),
    ]
    ochre_mats = [
        (m_och, och_hi),
        (m_och, och_hi),
        (m_och, och_hi),
        (m_och, och_hi),
        (m_och, och_dk),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_och, och_dk),
        (m_och, och_hi),
        (m_och, och_dk),
        (m_och, och_hi),
    ]

    # Structural bulkhead collar rib profile (reaches exact r_out=148.0, z=±19.0, r_in=108.0!)
    rib_profile = [
        (r_out,        -11.8),
        (r_out,         11.8),
        (r_out - 6.8,   z_half),
        (r_in + 10.6,   z_half),
        (r_in + 6.4,    15.0),
        (r_in + 6.4,    10.4),
        (r_in,          10.4),
        (r_in,         -10.4),
        (r_in + 6.4,   -10.4),
        (r_in + 6.4,   -15.0),
        (r_in + 10.6,  -z_half),
        (r_out - 6.8,  -z_half),
    ]
    rib_mats_major = [
        (m_gra, (1.02, 1.03, 1.05, 1.0)),
        (m_gra, gra_mid),
        (m_gra, (1.00, 1.01, 1.04, 1.0)),
        (m_gra, gra_dk),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_gra, (0.98, 1.00, 1.02, 1.0)),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_dk),
        (m_gra, (1.00, 1.01, 1.04, 1.0)),
        (m_gra, gra_mid),
    ]
    rib_mats_ceramic = [
        (m_cer, cer_hi),
        (m_cer, cer_mid),
        (m_cer, cer_hi),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_gra, (0.96, 0.98, 1.00, 1.0)),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_cer, cer_hi),
        (m_cer, cer_mid),
    ]
    rib_mats_ochre = [
        (m_och, och_dk),
        (m_och, och_dk),
        (m_och, och_dk),
        (m_gra, gra_dk),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_mid),
        (m_gra, gra_dk),
        (m_gra, gra_dk),
        (m_och, och_dk),
        (m_och, och_dk),
    ]

    return {
        "main_profile": main_profile,
        "normal_mats": normal_mats,
        "ochre_profile": ochre_profile,
        "ochre_mats": ochre_mats,
        "rib_profile": rib_profile,
        "rib_mats_major": rib_mats_major,
        "rib_mats_ceramic": rib_mats_ceramic,
        "rib_mats_ochre": rib_mats_ochre,
    }


def append_ring_arc_module(
    asset: FormalGlbAsset,
    mats: Dict[str, str],
    profiles: Dict,
    a0_deg: float,
    a1_deg: float,
    r_in: float,
    r_out: float,
    z_half: float,
    is_ochre: bool = False,
    sub_divs: int = 3,
    lod_level: int = 0,
    cap_start: bool = False,
    cap_end: bool = False,
    spoke_angles: Sequence[float] = (90.0, 210.0, 330.0),
    module_idx: int = 0,
) -> None:
    """Append one parametric curved habitat ring sector [a0_deg, a1_deg] with recessed inner Warren truss & enclosed portholes."""
    m_cer, m_gra, m_emi = mats["ceramic"], mats["graphite"], mats["emissive"]
    prof = profiles["ochre_profile"] if is_ochre else profiles["main_profile"]
    base_emats = profiles["ochre_mats"] if is_ochre else profiles["normal_mats"]
    pid_shell = PART_RING_OCHRE if is_ochre else PART_RING_CERAMIC

    # Cohesive warm parchment/ochre tonal modulation per architectural bay
    bay_tint = panel_tint(module_idx * 43 + (700 if is_ochre else 100), spread=0.032)
    emats = []
    for mn, mc in base_emats:
        if mn == m_gra:
            emats.append((mn, mc))
        else:
            emats.append((mn, (mc[0] * bay_tint[0], mc[1] * bay_tint[1], mc[2] * bay_tint[2], 1.0)))

    span = a1_deg - a0_deg
    steps = max(1, sub_divs if lod_level == 0 else max(1, sub_divs // 2))
    for k in range(steps):
        sa0 = a0_deg + span * k / steps
        sa1 = a0_deg + span * (k + 1) / steps
        th0 = math.radians(sa0)
        th1 = math.radians(sa1)
        asset.add_revolved_profile_segment(
            th0, th1, prof, emats,
            uv_scale=0.036,
            smooth_circ=True,
            cap_start=(cap_start and k == 0),
            cap_end=(cap_end and k == steps - 1),
            cap_mat=m_gra,
            cap_col=(0.76, 0.78, 0.82, 1.0),
            part_id=pid_shell,
        )

        # Deep Recessed Inner Open Warren Truss Gallery (matching concept_art_hero.webp!)
        # Sits cleanly inside the recessed step (r = 108.5..114.4m, z = ±10.4..±14.6m)
        c0, s0 = math.cos(th0), math.sin(th0)
        c1, s1 = math.cos(th1), math.sin(th1)
        t_col = panel_tint(module_idx * 97 + k * 13, (0.94, 0.96, 1.0), 0.03)
        for z_sign in (1.0, -1.0):
            z_lo = z_sign * 10.55
            z_hi = z_sign * 14.35
            r_lo = r_in + 0.85   # 108.85 (flush inside inner rib r=108.0)
            r_hi = r_in + 6.45   # 114.45
            p_in0 = vec3(r_lo * c0, r_lo * s0, z_lo)
            p_in1 = vec3(r_lo * c1, r_lo * s1, z_lo)
            p_out0 = vec3(r_hi * c0, r_hi * s0, z_hi)
            p_out1 = vec3(r_hi * c1, r_hi * s1, z_hi)
            # Outer & inner circumferential truss chords
            asset.add_strut(m_gra, p_in0, p_in1, 0.72, 0.72, vec3(0, 0, z_sign), uv_scale=0.12, col=t_col, part_id=PART_RING_TRUSS)
            asset.add_strut(m_gra, p_out0, p_out1, 0.62, 0.62, vec3(0, 0, z_sign), uv_scale=0.12, col=t_col, part_id=PART_RING_TRUSS)
            if lod_level == 0:
                # True open X/Warren diagonal bracing + radial batten post
                asset.add_strut(m_gra, p_in0, p_out1, 0.56, 0.56, vec3(0, 0, z_sign), uv_scale=0.12, col=t_col, part_id=PART_RING_TRUSS)
                asset.add_strut(m_gra, p_out0, p_in1, 0.56, 0.56, vec3(0, 0, z_sign), uv_scale=0.12, col=t_col, part_id=PART_RING_TRUSS)
                asset.add_strut(m_gra, p_in0, p_out0, 0.64, 0.64, vec3(0, 0, z_sign), uv_scale=0.12, col=t_col, part_id=PART_RING_TRUSS)
                # Inner gallery vertical stanchion bridging front-to-aft inner chord!
                if z_sign > 0.0:
                    p_in0_aft = vec3(r_lo * c0, r_lo * s0, -10.55)
                    asset.add_strut(m_gra, p_in0, p_in0_aft, 0.58, 0.58, vec3(c0, s0, 0.0), uv_scale=0.12, col=t_col, part_id=PART_RING_TRUSS)

    # Recessed Scale-Accurate Portholes (LOD0 only, strictly backed by opaque recessed dark frame -> ZERO wall bleed!)
    amid = 0.5 * (a0_deg + a1_deg)
    near_spoke = any(abs(((amid - sa + 180.0) % 360.0) - 180.0) < 6.5 for sa in spoke_angles)
    if lod_level == 0 and not is_ochre and not near_spoke and span >= 6.0:
        h_in = hash01(module_idx * 73 + 17)
        if h_in < 0.72:
            n_wins = 3 if span >= 12.0 else 2
            for w in range(n_wins):
                ang = a0_deg + span * (0.24 + 0.52 * w / max(1, n_wins - 1))
                th = math.radians(ang)
                er = vec3(math.cos(th), math.sin(th), 0.0)
                et = vec3(-math.sin(th), math.cos(th), 0.0)
                ez = vec3(0.0, 0.0, 1.0)
                z_off = (hash01(module_idx * 31 + w * 13) - 0.5) * 4.2
                # Seated strictly on inner recessed promenade wall at r = r_in + 2.40 = 110.40m (facing inward -er)!
                # Opaque dark graphite recess bezel protrudes slightly inward (r = 110.05..110.45m)
                asset.add_box(m_gra, er * (r_in + 2.25) + ez * z_off, er, et, ez, 0.22, 1.05, 0.68, uv_scale=0.2, col=(0.55, 0.58, 0.64, 1.0), part_id=PART_RING_PORTHOLE)
                # Warm emissive cabin pane ONLY on inward face (r = 109.96..110.04m, strictly clear of outer ceramic walls r=146.9m and z=±18.2m!)
                if hash01(module_idx * 59 + w * 19) < 0.80:
                    asset.add_box(m_emi, er * (r_in + 2.00) + ez * z_off, er, et, ez, 0.05, 0.68, 0.36, uv_scale=0.5, col=(1.0, 1.0, 1.0, 1.0), part_id=PART_RING_PORTHOLE)

        # Very sparse architectural observation slit on outer-front chamfer (~28% of segments)
        if hash01(module_idx * 113 + 29) < 0.28:
            ang = amid
            th = math.radians(ang)
            er = vec3(math.cos(th), math.sin(th), 0.0)
            et = vec3(-math.sin(th), math.cos(th), 0.0)
            ez = vec3(0.0, 0.0, 1.0)
            # Outer-front chamfer runs from (146.9, 11.4) to (140.6, 18.2) -> midpoint (143.75, 14.80)
            n_ch = normalize(er * 0.733 + ez * 0.680)
            t_ch = normalize(ez * 0.733 - er * 0.680)
            pos_f = er * (r_out - 4.20) + ez * 14.85
            # Deep dark graphite recessed housing frame
            asset.add_box(m_gra, pos_f + n_ch * 0.14, n_ch, et, t_ch, 0.22, 1.48, 0.60, uv_scale=0.25, col=(0.55, 0.58, 0.64, 1.0), part_id=PART_RING_PORTHOLE)
            # Recessed warm observation window glass strictly flush on outer face of housing (never protrudes inside hull!)
            asset.add_box(m_emi, pos_f + n_ch * 0.36, n_ch, et, t_ch, 0.04, 1.02, 0.28, uv_scale=0.5, col=(1.0, 1.0, 1.0, 1.0), part_id=PART_RING_PORTHOLE)


def append_spoke_truss(
    asset: FormalGlbAsset,
    mats: Dict[str, str],
    ang_deg: float,
    br_out: float,
    r_in: float,
    s_idx: int,
    lod_level: int = 0,
) -> None:
    """Append one open 3D lattice truss spoke with central ceramic transfer tube & bolted root/ring collars."""
    m_cer, m_gra = mats["ceramic"], mats["graphite"]
    th = math.radians(ang_deg)
    er = vec3(math.cos(th), math.sin(th), 0.0)
    et = vec3(-math.sin(th), math.cos(th), 0.0)
    ez = vec3(0.0, 0.0, 1.0)

    r_spoke_start = br_out - 1.5   # 36.5 m
    r_spoke_end = r_in + 1.8       # 109.8 m
    cage_half_t = float(STATION_PARAMS["spoke_cage_half_width_m"])
    cage_half_z = float(STATION_PARAMS["spoke_cage_half_width_m"])
    n_bays = int(STATION_PARAMS["spoke_lattice_bays"]) if lod_level == 0 else 4
    bay_stations = np.linspace(38.0, 108.0, n_bays + 1)

    chord_col = panel_tint(3000 + s_idx * 17, (0.96, 0.98, 1.0), 0.03)
    brace_col = panel_tint(3100 + s_idx * 23, (0.86, 0.88, 0.92), 0.03)

    corners = [
        (cage_half_t, cage_half_z),
        (-cage_half_t, cage_half_z),
        (-cage_half_t, -cage_half_z),
        (cage_half_t, -cage_half_z),
    ]
    for ct, cz in corners:
        p_a = er * r_spoke_start + et * ct + ez * cz
        p_b = er * r_spoke_end + et * ct + ez * cz
        asset.add_strut(m_gra, p_a, p_b, 0.96, 0.96, ez, uv_scale=0.10, col=chord_col, part_id=PART_SPOKE_TRUSS)

    for b_idx in range(len(bay_stations)):
        rb = float(bay_stations[b_idx])
        ring_pts = [er * rb + et * ct + ez * cz for (ct, cz) in corners]
        for f in range(4):
            asset.add_strut(m_gra, ring_pts[f], ring_pts[(f + 1) % 4], 0.68, 0.68, er, uv_scale=0.10, col=chord_col, part_id=PART_SPOKE_TRUSS)
        if b_idx < len(bay_stations) - 1:
            rb2 = float(bay_stations[b_idx + 1])
            ring_pts2 = [er * rb2 + et * ct + ez * cz for (ct, cz) in corners]
            for f in range(4):
                fn = (f + 1) % 4
                asset.add_strut(m_gra, ring_pts[f], ring_pts2[fn], 0.54, 0.54, er, uv_scale=0.12, col=brace_col, part_id=PART_SPOKE_TRUSS)
                if lod_level == 0:
                    asset.add_strut(m_gra, ring_pts[fn], ring_pts2[f], 0.54, 0.54, er, uv_scale=0.12, col=brace_col, part_id=PART_SPOKE_TRUSS)

    # Central pressurized bone-white ceramic transfer tube + graphite expansion collars
    tube_r = float(STATION_PARAMS["spoke_transfer_tube_radius_m"])
    tube_loop = regular_polygon_loop(tube_r, tube_r, 8, math.pi / 8.0)
    asset.add_lofted_loop(m_cer, vec3(0, 0, 0), et, ez, er, r_spoke_start, r_spoke_end, tube_loop, tube_loop, cap0=False, cap1=False, uv_scale=0.055, col=(0.98, 0.97, 0.95, 1.0), part_id=PART_SPOKE_TRUSS)
    if lod_level == 0:
        collar_loop = regular_polygon_loop(tube_r + 0.58, tube_r + 0.58, 8, math.pi / 8.0)
        for b_idx in range(1, len(bay_stations) - 1):
            rb = float(bay_stations[b_idx])
            asset.add_lofted_loop(m_gra, vec3(0, 0, 0), et, ez, er, rb - 0.68, rb + 0.68, collar_loop, collar_loop, cap0=True, cap1=True, uv_scale=0.08, col=(0.98, 1.0, 1.02, 1.0), part_id=PART_SPOKE_TRUSS)

    # Bolted octagonal root saddle at bearing raceway (r = 36.2..41.6m) & gussets
    saddle_in = chamfered_rect_loop(8.2, 8.8, 2.4)
    saddle_out = chamfered_rect_loop(6.1, 6.1, 1.8)
    asset.add_lofted_loop(m_cer, vec3(0, 0, 0), et, ez, er, 36.2, 41.6, saddle_in, saddle_out, cap0=True, cap1=True, uv_scale=0.05, part_id=PART_SPOKE_TRUSS)
    # Bolted airlock collar at habitat ring junction (r = 104.2..110.4m)
    ring_c_in = chamfered_rect_loop(6.3, 6.3, 1.8)
    ring_c_out = chamfered_rect_loop(9.2, 9.6, 2.6)
    asset.add_lofted_loop(m_cer, vec3(0, 0, 0), et, ez, er, 104.2, 110.4, ring_c_in, ring_c_out, cap0=True, cap1=True, uv_scale=0.05, part_id=PART_SPOKE_TRUSS)
    if lod_level == 0:
        for st_sign in (-1.0, 1.0):
            for sz_sign in (-1.0, 1.0):
                asset.add_strut(m_gra, er * 37.2 + et * (st_sign * 9.5) + ez * (sz_sign * 9.8), er * 48.0 + et * (st_sign * cage_half_t) + ez * (sz_sign * cage_half_z), 0.85, 0.85, er, uv_scale=0.10, col=chord_col, part_id=PART_SPOKE_TRUSS)
                asset.add_strut(m_gra, er * 98.0 + et * (st_sign * cage_half_t) + ez * (sz_sign * cage_half_z), er * 108.8 + et * (st_sign * 10.6) + ez * (sz_sign * 9.4), 0.85, 0.85, er, uv_scale=0.10, col=chord_col, part_id=PART_SPOKE_TRUSS)


def append_bearing_rotor(asset: FormalGlbAsset, mats: Dict[str, str], br_in: float, br_out: float, lod_level: int = 0) -> None:
    """Append rotating outer bearing raceway (r = 29.5..38.0m, z ∈ [-20, +20]m, exact 3.5m clearance to stator)."""
    m_cer, m_gra = mats["ceramic"], mats["graphite"]
    br_profile = [
        (br_out, -13.5),
        (br_out, -4.2),
        (br_out - 2.6, -3.2),
        (br_out - 2.6,  3.2),
        (br_out,  4.2),
        (br_out,  13.5),
        (br_out - 2.2, 17.5),
        (br_out - 1.2, 17.5),
        (br_out - 1.2, 20.0),
        (br_in + 1.0,  20.0),
        (br_in,        18.8),
        (br_in,       -18.8),
        (br_in + 1.0, -20.0),
        (br_out - 1.2, -20.0),
        (br_out - 1.2, -17.5),
        (br_out - 2.2, -17.5),
    ]
    br_mats = [
        (m_cer, (0.98, 0.97, 0.95, 1.0)),
        (m_gra, (0.95, 0.96, 0.98, 1.0)),
        (m_gra, (0.72, 0.74, 0.78, 1.0)),
        (m_gra, (0.95, 0.96, 0.98, 1.0)),
        (m_cer, (0.98, 0.97, 0.95, 1.0)),
        (m_cer, (0.95, 0.94, 0.91, 1.0)),
        (m_gra, (1.02, 1.03, 1.05, 1.0)),
        (m_gra, (0.94, 0.96, 0.98, 1.0)),
        (m_gra, (1.02, 1.03, 1.05, 1.0)),
        (m_gra, (0.75, 0.77, 0.80, 1.0)),
        (m_gra, (0.72, 0.74, 0.78, 1.0)),
        (m_gra, (0.75, 0.77, 0.80, 1.0)),
        (m_gra, (1.02, 1.03, 1.05, 1.0)),
        (m_gra, (0.94, 0.96, 0.98, 1.0)),
        (m_gra, (1.02, 1.03, 1.05, 1.0)),
        (m_cer, (0.95, 0.94, 0.91, 1.0)),
    ]
    segs = 36 if lod_level == 0 else 20
    for k in range(segs):
        t0 = 2.0 * math.pi * k / segs
        t1 = 2.0 * math.pi * (k + 1) / segs
        asset.add_revolved_profile_segment(t0, t1, br_profile, br_mats, uv_scale=0.05, smooth_circ=True, part_id=PART_BEARING_ROTOR)

    if lod_level == 0:
        for k in range(12):
            th = math.radians(k * 30.0)
            er = vec3(math.cos(th), math.sin(th), 0.0)
            et = vec3(-math.sin(th), math.cos(th), 0.0)
            ez = vec3(0.0, 0.0, 1.0)
            asset.add_box(m_gra, er * (br_out - 0.8), er, et, ez, 1.1, 0.9, 17.0, uv_scale=0.07, col=(0.94, 0.96, 0.99, 1.0), part_id=PART_BEARING_ROTOR)


def build_habitat_ring_formal(spec: Dict, lod_level: int = 0) -> FormalGlbAsset:
    """Full 24-segment arrayed formal habitat ring + ochre 44-78 deg sector + 3 spokes + bearing rotor."""
    ring_spec = spec["objects"]["habitat_ring_rotating"]
    r_in = float(ring_spec["inner_radius_m"])                  # 108.0
    r_out = float(ring_spec["outer_radius_m"])                 # 148.0
    z_half = float(ring_spec["axial_thickness_m"]) * 0.5       # 19.0
    br_in = float(ring_spec["bearing_rotor_inner_radius_m"])   # 29.5
    br_out = float(ring_spec["bearing_rotor_outer_radius_m"])  # 38.0
    spoke_angles = [float(a) for a in ring_spec["spoke_angles_deg_at_t0"]]
    ochre_s = float(ring_spec["ochre_maintenance_sector"]["start_angle_deg_at_t0"])  # 44.0
    ochre_e = float(ring_spec["ochre_maintenance_sector"]["end_angle_deg_at_t0"])    # 78.0

    asset = FormalGlbAsset("habitat_ring_formal" if lod_level == 0 else f"habitat_ring_lod{lod_level}")
    mats = register_station_materials(asset, prefix="mat_ring")
    m_cer, m_gra, m_och, m_emi = mats["ceramic"], mats["graphite"], mats["ochre"], mats["emissive"]
    profiles = build_ring_profiles(r_in, r_out, z_half, mats)

    # 24 modular 15-deg boundaries + exact ochre edges 44 & 78 deg
    cuts = sorted(set([float(i * 15) for i in range(25)] + [ochre_s, ochre_e]))
    for idx in range(len(cuts) - 1):
        a0, a1 = cuts[idx], cuts[idx + 1]
        if a1 - a0 < 0.2:
            continue
        amid = 0.5 * (a0 + a1)
        is_ochre = (amid > ochre_s) and (amid < ochre_e)
        append_ring_arc_module(
            asset, mats, profiles, a0, a1, r_in, r_out, z_half,
            is_ochre=is_ochre,
            sub_divs=max(1, int(round((a1 - a0) / 5.0))),
            lod_level=lod_level,
            cap_start=(is_ochre and abs(a0 - ochre_s) < 1e-4),
            cap_end=(is_ochre and abs(a1 - ochre_e) < 1e-4),
            spoke_angles=spoke_angles,
            module_idx=idx,
        )

    # Structural Bulkhead Ribs: Major dark-graphite collars every 30 deg + ochre boundary collars (matches concept_art_hero rhythm!)
    # Plus subtle bone-white ceramic seam ribs at 15-deg mid-joints (avoids H1's harsh 10-deg black zebra stripes!)
    rib_angles = sorted(set([float(a) for a in range(0, 360, 15)] + [ochre_s, ochre_e]))
    for r_idx, a_deg in enumerate(rib_angles):
        is_ochre_rib = (a_deg >= ochre_s - 0.5) and (a_deg <= ochre_e + 0.5)
        is_boundary = (abs(a_deg - ochre_s) < 0.6) or (abs(a_deg - ochre_e) < 0.6)
        is_major = (int(round(a_deg)) % 30 == 0) and not is_ochre_rib
        if lod_level > 0 and not (is_major or is_boundary):
            continue
        half_span = 0.62 if (is_major or is_boundary) else 0.32
        if is_boundary or is_major:
            rmats = profiles["rib_mats_major"]
        elif is_ochre_rib:
            rmats = profiles["rib_mats_ochre"]
        else:
            rmats = profiles["rib_mats_ceramic"]
        asset.add_revolved_profile_segment(
            math.radians(a_deg - half_span), math.radians(a_deg + half_span),
            profiles["rib_profile"], rmats,
            uv_scale=0.045, smooth_circ=False,
            cap_start=True, cap_end=True, cap_mat=m_gra, cap_col=(0.74, 0.76, 0.80, 1.0),
            part_id=PART_RING_OCHRE if is_ochre_rib else PART_RING_CERAMIC,
        )

    # Asymmetric External Dark-Graphite Maintenance Gantry on trailing half of ochre sector (61..77 deg)
    gantry_profile = [
        (r_out,        -11.2),
        (r_out,         11.2),
        (r_out - 6.0,   z_half),
        (r_in + 12.2,   z_half),
        (r_in + 12.2,   z_half - 1.4),
        (r_out - 6.8,   z_half - 1.4),
        (r_out - 1.8,   10.4),
        (r_out - 1.8,  -10.4),
        (r_out - 6.8,  -(z_half - 1.4)),
        (r_in + 12.2,  -(z_half - 1.4)),
        (r_in + 12.2,  -z_half),
        (r_out - 6.0,  -z_half),
    ]
    gantry_mats = [(m_gra, (0.78, 0.80, 0.84, 1.0))] * len(gantry_profile)
    gantry_mats[0] = (m_gra, (1.02, 1.04, 1.06, 1.0))
    gantry_mats[2] = (m_gra, (1.02, 1.04, 1.06, 1.0))
    for ga in (62.0, 68.0, 74.0):
        asset.add_revolved_profile_segment(
            math.radians(ga - 0.65), math.radians(ga + 0.65),
            gantry_profile, gantry_mats, uv_scale=0.06, smooth_circ=False,
            cap_start=True, cap_end=True, cap_mat=m_gra, cap_col=(0.82, 0.84, 0.88, 1.0),
            part_id=PART_RING_GANTRY,
        )
    rail_steps = [61.5, 66.5, 71.5, 76.5]
    for k in range(len(rail_steps) - 1):
        t0, t1 = math.radians(rail_steps[k]), math.radians(rail_steps[k + 1])
        for rr, zz in ((r_out - 0.55, 10.2), (r_out - 0.55, -10.2), (r_out - 6.4, 18.6)):
            p0 = vec3(rr * math.cos(t0), rr * math.sin(t0), zz)
            p1 = vec3(rr * math.cos(t1), rr * math.sin(t1), zz)
            asset.add_strut(m_gra, p0, p1, 1.1, 1.1, vec3(0, 0, 1), uv_scale=0.08, col=(0.82, 0.84, 0.88, 1.0), part_id=PART_RING_GANTRY)

    # Asymmetric manipulator crane housing at 71 deg on front ochre face
    th_cr = math.radians(71.0)
    erc = vec3(math.cos(th_cr), math.sin(th_cr), 0.0)
    etc = vec3(-math.sin(th_cr), math.cos(th_cr), 0.0)
    ez = vec3(0.0, 0.0, 1.0)
    asset.add_box(m_gra, erc * 134.2 + ez * 18.25, erc, etc, ez, 3.8, 5.2, 0.75, uv_scale=0.08, col=(0.90, 0.92, 0.96, 1.0), part_id=PART_RING_GANTRY)
    # Subtle warm service markers on ochre sector edges
    for strip_ang in (47.5, 75.0):
        ths = math.radians(strip_ang)
        er = vec3(math.cos(ths), math.sin(ths), 0.0)
        et = vec3(-math.sin(ths), math.cos(ths), 0.0)
        asset.add_box(m_emi, er * 130.0 + ez * 18.88, er, et, ez, 5.2, 0.50, 0.14, uv_scale=0.4, part_id=PART_RING_OCHRE)
        asset.add_box(m_emi, er * (r_out - 0.55) + ez * 8.2, er, et, ez, 0.20, 1.2, 0.45, uv_scale=0.4, part_id=PART_RING_OCHRE)

    # 3 Open 3D Lattice Truss Spokes
    for s_idx, ang_deg in enumerate(spoke_angles):
        append_spoke_truss(asset, mats, ang_deg, br_out, r_in, s_idx, lod_level=lod_level)

    # Rotating Outer Bearing Raceway
    append_bearing_rotor(asset, mats, br_in, br_out, lod_level=lod_level)

    return asset


# ---------------------------------------------------------------------------
# 2. Single 15-deg Modular Ring Segment + Prototype Assembly (for pre-replication check)
# ---------------------------------------------------------------------------
def build_ring_segment_prototypes(spec: Dict, out_dir: Path) -> Dict:
    ring_spec = spec["objects"]["habitat_ring_rotating"]
    r_in = float(ring_spec["inner_radius_m"])
    r_out = float(ring_spec["outer_radius_m"])
    z_half = float(ring_spec["axial_thickness_m"]) * 0.5
    br_in = float(ring_spec["bearing_rotor_inner_radius_m"])
    br_out = float(ring_spec["bearing_rotor_outer_radius_m"])

    out_dir.mkdir(parents=True, exist_ok=True)

    # A. Standalone repeatable 15-deg curved ceramic ring segment centered at +Y (82.5..97.5 deg) or [0..15 deg]
    seg_asset = FormalGlbAsset("ring_segment_15deg")
    mats = register_station_materials(seg_asset, prefix="mat_seg")
    profiles = build_ring_profiles(r_in, r_out, z_half, mats)
    # Place at 15..30 deg (directly in upper-right hero foreground of Camera A!) with boundary ribs
    append_ring_arc_module(
        seg_asset, mats, profiles, 15.0, 30.0, r_in, r_out, z_half,
        is_ochre=False, sub_divs=3, lod_level=0, cap_start=True, cap_end=True,
        spoke_angles=(), module_idx=2,
    )
    # One ceramic seam rib at 15 deg and one major dark-graphite bulkhead collar at 30 deg
    seg_asset.add_revolved_profile_segment(
        math.radians(15.0 - 0.32), math.radians(15.0 + 0.32),
        profiles["rib_profile"], profiles["rib_mats_ceramic"],
        uv_scale=0.045, smooth_circ=False, cap_start=True, cap_end=True,
        cap_mat=mats["graphite"], cap_col=(0.74, 0.76, 0.80, 1.0), part_id=PART_RING_CERAMIC,
    )
    seg_asset.add_revolved_profile_segment(
        math.radians(30.0 - 0.62), math.radians(30.0 + 0.62),
        profiles["rib_profile"], profiles["rib_mats_major"],
        uv_scale=0.045, smooth_circ=False, cap_start=True, cap_end=True,
        cap_mat=mats["graphite"], cap_col=(0.74, 0.76, 0.80, 1.0), part_id=PART_RING_CERAMIC,
    )
    seg_bytes, seg_stats = seg_asset.to_glb_bytes(embed_textures=True, extras={"prototype_module": "ring_segment_15deg", "span_deg": 15.0})
    (out_dir / "ring_segment_15deg.glb").write_bytes(seg_bytes)

    # B. Single-Segment-In-Station Pre-Replication Assembly:
    #    1 ceramic 15-deg segment (15..30 deg) + 1 ochre 15-deg segment (45..60 deg) + 1 spoke (90 deg) + rotating bearing
    proto_asset = FormalGlbAsset("ring_single_segment_in_station")
    pmats = register_station_materials(proto_asset, prefix="mat_proto")
    pprofs = build_ring_profiles(r_in, r_out, z_half, pmats)
    append_ring_arc_module(
        proto_asset, pmats, pprofs, 15.0, 30.0, r_in, r_out, z_half,
        is_ochre=False, sub_divs=3, lod_level=0, cap_start=True, cap_end=True,
        spoke_angles=(), module_idx=2,
    )
    proto_asset.add_revolved_profile_segment(
        math.radians(30.0 - 0.62), math.radians(30.0 + 0.62),
        pprofs["rib_profile"], pprofs["rib_mats_major"],
        uv_scale=0.045, smooth_circ=False, cap_start=True, cap_end=True,
        cap_mat=pmats["graphite"], cap_col=(0.74, 0.76, 0.80, 1.0), part_id=PART_RING_CERAMIC,
    )
    append_ring_arc_module(
        proto_asset, pmats, pprofs, 45.0, 60.0, r_in, r_out, z_half,
        is_ochre=True, sub_divs=3, lod_level=0, cap_start=True, cap_end=True,
        spoke_angles=(), module_idx=4,
    )
    append_spoke_truss(proto_asset, pmats, 90.0, br_out, r_in, 0, lod_level=0)
    append_bearing_rotor(proto_asset, pmats, br_in, br_out, lod_level=0)
    proto_bytes, proto_stats = proto_asset.to_glb_bytes(embed_textures=True, extras={"prototype_role": "single_segment_plus_spoke_in_station"})
    (out_dir / "ring_single_segment_in_station.glb").write_bytes(proto_bytes)

    return {"ring_segment_15deg": seg_stats, "ring_single_segment_in_station": proto_stats}


# ---------------------------------------------------------------------------
# 3. Stationary Axial Hub, Fixed Core, Aft Spine & 3 Asymmetric Radiator Wings
# ---------------------------------------------------------------------------
def build_hub_fixed_body_formal(spec: Dict) -> FormalGlbAsset:
    """
    Complete stationary axial hub & spine (z = -195.0 .. +157.4m) WITHOUT the replaceable
    outer cowl (z = +126.0 .. +158.0m).
    Preserves exact fixed_core_ref hollow docking tunnel (open to z = 115.0m, r_face >= 14.53m),
    hollow z = 124.5m mating collar, open cargo_interface_port at [-24, -14, +88]m,
    stationary bearing stator (r <= 26.0m), aft truss bridge, reactor drum, rear nozzle,
    and 3 asymmetric louvered aft radiator wings!
    """
    asset = FormalGlbAsset("hub_fixed_body_formal")
    mats = register_station_materials(asset, prefix="mat_hub")
    m_cer, m_gra, m_och, m_emi = mats["ceramic"], mats["graphite"], mats["ochre"], mats["emissive"]
    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    O = vec3(0, 0, 0)

    br_spec = spec["objects"]["bearing_yoke_fixed"]
    port_spec = spec["objects"]["cargo_interface_port"]
    rad_spec = spec["objects"]["radiator_wings_fixed"]
    cowl_z0 = float(STATION_PARAMS["cowl_local_origin_station_m"][2])  # 126.0

    # --- A. Forward Open Lattice Truss Neck (z = +24.0 .. +62.0m) ---
    neck_z = [24.0, 31.6, 39.2, 46.8, 54.4, 62.0]
    neck_r = 12.2
    neck_corners = [(neck_r, neck_r), (-neck_r, neck_r), (-neck_r, -neck_r), (neck_r, -neck_r)]
    for cx, cy in neck_corners:
        asset.add_strut(m_gra, vec3(cx, cy, neck_z[0]), vec3(cx, cy, neck_z[-1]), 1.35, 1.35, ey, uv_scale=0.08, part_id=PART_HUB_NECK)
    for k in range(len(neck_z)):
        zk = neck_z[k]
        pts = [vec3(cx, cy, zk) for (cx, cy) in neck_corners]
        for f in range(4):
            asset.add_strut(m_gra, pts[f], pts[(f + 1) % 4], 1.05, 1.05, ez, uv_scale=0.08, part_id=PART_HUB_NECK)
        if k < len(neck_z) - 1:
            zk2 = neck_z[k + 1]
            pts2 = [vec3(cx, cy, zk2) for (cx, cy) in neck_corners]
            for f in range(4):
                fn = (f + 1) % 4
                asset.add_strut(m_gra, pts[f], pts2[fn], 0.85, 0.85, ez, uv_scale=0.10, col=(0.86, 0.88, 0.92, 1.0), part_id=PART_HUB_NECK)
                asset.add_strut(m_gra, pts[fn], pts2[f], 0.85, 0.85, ez, uv_scale=0.10, col=(0.86, 0.88, 0.92, 1.0), part_id=PART_HUB_NECK)

    neck_core = regular_polygon_loop(9.0, 9.0, 12)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, 24.0, 62.5, neck_core, neck_core, uv_scale=0.05, col=(0.76, 0.78, 0.82, 1.0), part_id=PART_HUB_NECK)
    asset.add_lofted_loop(m_cer, O, ex, ey, ez, 24.0, 27.5, regular_polygon_loop(19.5, 19.5, 8, math.pi / 8.0), regular_polygon_loop(16.8, 16.8, 8, math.pi / 8.0), cap0=True, cap1=True, uv_scale=0.045, part_id=PART_HUB_NECK)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, 58.0, 62.5, regular_polygon_loop(17.5, 17.5, 8, math.pi / 8.0), regular_polygon_loop(24.5, 24.5, 8, math.pi / 8.0), cap0=True, cap1=False, uv_scale=0.045, part_id=PART_HUB_NECK)

    # --- B. Octagonal Ribbed Ceramic Forward Hub (z = +62.0 .. +126.0m; hollow from z = +115.0m!) ---
    hub_oct_main = regular_polygon_loop(24.8, 24.8, 8, math.pi / 8.0)
    hub_oct_rib = regular_polygon_loop(25.8, 25.8, 8, math.pi / 8.0)
    hub_oct_taper = regular_polygon_loop(23.8, 23.8, 8, math.pi / 8.0)
    hub_z_splits = [62.0, 76.0, 92.0, 106.0, 115.0]
    for bk in range(len(hub_z_splits) - 1):
        asset.add_lofted_loop(
            m_cer, O, ex, ey, ez, hub_z_splits[bk], hub_z_splits[bk + 1],
            hub_oct_main, hub_oct_main,
            cap0=(bk == 0), cap1=(bk == len(hub_z_splits) - 2),
            uv_scale=0.036, col=panel_tint(200 + bk * 19, spread=0.025), part_id=PART_HUB_BODY,
        )
    for rk, zr in enumerate((63.5, 76.0, 92.0, 106.0)):
        asset.add_lofted_loop(
            m_gra if rk % 2 == 0 else m_cer, O, ex, ey, ez, zr - 1.2, zr + 1.2,
            hub_oct_rib, hub_oct_rib, cap0=True, cap1=True, uv_scale=0.045, part_id=PART_HUB_BODY,
        )

    # Dorsal bridge/sensor housing & starboard utility blister (matching concept_art_hero!)
    asset.add_box(m_cer, vec3(0.0, 23.6, 86.0), ex, ey, ez, 7.2, 2.4, 18.0, uv_scale=0.045, part_id=PART_HUB_BODY)
    asset.add_box(m_gra, vec3(0.0, 24.4, 86.0), ex, ey, ez, 4.5, 1.9, 12.0, uv_scale=0.06, part_id=PART_HUB_BODY)
    sb_dir = normalize(vec3(0.8638, 0.5039, 0.0))
    sb_perp = normalize(np.cross(ez, sb_dir))
    asset.add_lofted_loop(m_cer, vec3(0.0, 0.0, 88.0), sb_perp, ez, sb_dir, 19.0, 30.5, regular_polygon_loop(13.5, 13.5, 8, math.pi / 8.0), regular_polygon_loop(11.2, 11.2, 8, math.pi / 8.0), cap0=False, cap1=True, uv_scale=0.045, part_id=PART_HUB_BODY)
    # Recessed subtle ops portholes on upper forward hub facets (backed by dark frame -> zero bleed)
    for z_w in (70.0, 82.0, 99.0, 110.0):
        for ang_deg in (45.0, 135.0):
            th = math.radians(ang_deg)
            er = vec3(math.cos(th), math.sin(th), 0.0)
            et = vec3(-math.sin(th), math.cos(th), 0.0)
            asset.add_box(m_gra, er * 22.96 + vec3(0, 0, z_w), er, et, ez, 0.18, 2.1, 0.62, uv_scale=0.2, col=(0.58, 0.60, 0.66, 1.0), part_id=PART_HUB_BODY)
            asset.add_box(m_emi, er * 23.16 + vec3(0, 0, z_w), er, et, ez, 0.05, 1.4, 0.30, uv_scale=0.5, part_id=PART_HUB_BODY)

    # --- C. Permanent Hollow Docking Tunnel Liner, Hollow z=124.5m Collar & Recessed Rails/Lamps ---
    # Exact match to frozen cowl_v1/fixed_core_ref.glb! (Open to z=115.0m, inner flat r >= 14.65m, rails/lamps r_face >= 14.53m)
    oct_in_r = 14.65 / math.cos(math.pi / 8.0)   # 15.857m circumradius -> 14.65m flat-to-flat
    dock_in_loop = regular_polygon_loop(oct_in_r, oct_in_r, 8, math.pi / 8.0)
    inner_barrel_outer = regular_polygon_loop(15.95 / math.cos(math.pi / 8.0), 15.95 / math.cos(math.pi / 8.0), 8, math.pi / 8.0)

    # Rear hollow hub bay (z = 115..126)
    asset.add_hollow_loft(m_cer, m_gra, m_gra, O, ex, ey, ez, 115.0, cowl_z0, hub_oct_main, hub_oct_taper, dock_in_loop, dock_in_loop, cap0=False, cap1=True, uv_scale=0.04, part_id=PART_HUB_DOCK_LINER)
    # HOLLOW z = 124.5m mating flange rib collar (fixing H1's solid-cap bug!)
    asset.add_hollow_loft(m_gra, m_gra, m_gra, O, ex, ey, ez, 123.3, 125.7, hub_oct_rib, hub_oct_rib, dock_in_loop, dock_in_loop, cap0=True, cap1=True, uv_scale=0.05, part_id=PART_HUB_DOCK_LINER)
    # Permanent inner docking liner sleeve (z = 126.0..157.4m, strictly inside cowl_v1's r_in_flat=16.20m!)
    asset.add_hollow_loft(m_gra, m_gra, m_gra, O, ex, ey, ez, cowl_z0, 157.4, inner_barrel_outer, inner_barrel_outer, dock_in_loop, dock_in_loop, cap0=False, cap1=True, uv_scale=0.05, col_outer=(0.82, 0.84, 0.88, 1.0), col_inner=(0.66, 0.68, 0.72, 1.0), part_id=PART_HUB_DOCK_LINER)

    # 4 Recessed internal docking guide rails (r_face = 14.56m >= 14.50m) & warm docking lamps (r_face = 14.53m >= 14.50m)
    for k in range(4):
        ang = math.radians(k * 90.0)
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        asset.add_box(m_gra, er * 14.78 + vec3(0, 0, 138.0), er, et, ez, 0.22, 0.72, 18.0, uv_scale=0.10, col=(0.98, 1.00, 1.02, 1.0), part_id=PART_HUB_DOCK_RAILS)
        for z_lamp in (156.2, 148.0, 139.0):
            asset.add_box(m_emi, er * 14.58 + vec3(0, 0, z_lamp), er, et, ez, 0.05, 0.50, 0.82, uv_scale=0.5, part_id=PART_HUB_DOCK_RAILS)

    # --- D. Open Hollow Octagonal Cargo Interface Port at [-24, -14, +88]m ---
    port_pos = np.array(port_spec["position_local_m"], dtype=np.float64)
    port_dir = normalize(np.array(port_spec["outward_normal_local"], dtype=np.float64))
    port_r_out = float(port_spec["collar_outer_radius_m"])
    port_r_in = float(port_spec["collar_inner_radius_m"])
    p_perp = normalize(np.cross(ez, port_dir))
    port_origin_axis = vec3(0.0, 0.0, port_pos[2])

    p_oct_out = regular_polygon_loop(port_r_out, port_r_out, 8, math.pi / 8.0)
    p_oct_mid = regular_polygon_loop(port_r_out - 0.8, port_r_out - 0.8, 8, math.pi / 8.0)
    p_oct_in = regular_polygon_loop(port_r_in / math.cos(math.pi / 8.0), port_r_in / math.cos(math.pi / 8.0), 8, math.pi / 8.0)

    asset.add_hollow_loft(m_cer, m_gra, m_gra, port_origin_axis, p_perp, ez, port_dir, 21.0, 30.2, p_oct_out, p_oct_mid, p_oct_in, p_oct_in, cap0=False, cap1=False, uv_scale=0.05, part_id=PART_CARGO_PORT)
    asset.add_hollow_loft(m_gra, m_gra, m_gra, port_origin_axis, p_perp, ez, port_dir, 30.2, 33.0, p_oct_out, p_oct_out, p_oct_in, p_oct_in, cap0=True, cap1=True, uv_scale=0.06, part_id=PART_CARGO_PORT)
    asset.add_lofted_loop(m_gra, port_origin_axis, p_perp, ez, port_dir, 23.8, 24.4, p_oct_in, p_oct_in, cap0=False, cap1=True, uv_scale=0.06, col=(0.66, 0.68, 0.72, 1.0), part_id=PART_CARGO_PORT)
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        rad_p = p_perp * math.cos(ang) + ez * math.sin(ang)
        tan_p = -p_perp * math.sin(ang) + ez * math.cos(ang)
        asset.add_box(m_emi, port_origin_axis + port_dir * 32.9 + rad_p * 12.6, rad_p, tan_p, port_dir, 0.52, 0.52, 0.20, uv_scale=0.5, part_id=PART_CARGO_PORT)
        asset.add_box(m_och, port_origin_axis + port_dir * 31.4 + rad_p * 14.3, rad_p, tan_p, port_dir, 0.75, 1.8, 1.3, uv_scale=0.10, part_id=PART_CARGO_PORT)

    # --- E. Stationary Bearing Stator Yoke (z = -24..+24m, r = 18..26m) ---
    st_in = float(br_spec["inner_radius_m"])
    st_out = float(br_spec["outer_stator_radius_m"])
    st_z0, st_z1 = float(br_spec["z_range_m"][0]), float(br_spec["z_range_m"][1])
    stator_profile = [
        (st_out - 0.2, st_z0),
        (st_out, st_z0 + 1.2),
        (st_out, st_z0 + 4.2),
        (st_out - 1.4, st_z0 + 5.2),
        (st_out - 1.4, st_z1 - 5.2),
        (st_out, st_z1 - 4.2),
        (st_out, st_z1 - 1.2),
        (st_out - 0.2, st_z1),
        (st_in, st_z1),
        (st_in, st_z0),
    ]
    stator_mats = [
        (m_gra, (1.0, 1.0, 1.0, 1.0)),
        (m_gra, (0.94, 0.96, 0.98, 1.0)),
        (m_cer, (0.98, 0.97, 0.95, 1.0)),
        (m_gra, (0.74, 0.76, 0.80, 1.0)),
        (m_cer, (0.96, 0.95, 0.93, 1.0)),
        (m_gra, (0.94, 0.96, 0.98, 1.0)),
        (m_gra, (1.0, 1.0, 1.0, 1.0)),
        (m_gra, (0.90, 0.92, 0.96, 1.0)),
        (m_gra, (0.70, 0.72, 0.76, 1.0)),
        (m_gra, (0.90, 0.92, 0.96, 1.0)),
    ]
    for k in range(32):
        asset.add_revolved_profile_segment(
            2.0 * math.pi * k / 32.0, 2.0 * math.pi * (k + 1) / 32.0,
            stator_profile, stator_mats, uv_scale=0.045, smooth_circ=True, part_id=PART_BEARING_STATOR,
        )
    shaft_loop = regular_polygon_loop(14.0, 14.0, 12)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, st_z0, st_z1, shaft_loop, shaft_loop, cap0=True, cap1=True, uv_scale=0.05, col=(0.74, 0.76, 0.80, 1.0), part_id=PART_BEARING_STATOR)
    for k in range(8):
        ang = math.radians(k * 45.0)
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        for sz in (-22.0, 22.0):
            asset.add_box(m_cer, er * 22.5 + vec3(0, 0, sz), er, et, ez, 3.2, 1.4, 1.8, uv_scale=0.06, part_id=PART_BEARING_STATOR)

    # --- F. Stationary Aft Spine (z = -195.0 .. -24.0m) ---
    # F1. Aft Open Lattice Truss Bridge (z = -68.0 .. -24.0m)
    aft_truss_z = [-68.0, -59.2, -50.4, -41.6, -32.8, -24.0]
    at_r = 11.8
    at_corners = [(at_r, at_r), (-at_r, at_r), (-at_r, -at_r), (at_r, -at_r)]
    for cx, cy in at_corners:
        asset.add_strut(m_gra, vec3(cx, cy, aft_truss_z[0]), vec3(cx, cy, aft_truss_z[-1]), 1.3, 1.3, ey, uv_scale=0.08, part_id=PART_AFT_SPINE)
    for k in range(len(aft_truss_z)):
        zk = aft_truss_z[k]
        pts = [vec3(cx, cy, zk) for (cx, cy) in at_corners]
        for f in range(4):
            asset.add_strut(m_gra, pts[f], pts[(f + 1) % 4], 1.0, 1.0, ez, uv_scale=0.08, part_id=PART_AFT_SPINE)
        if k < len(aft_truss_z) - 1:
            zk2 = aft_truss_z[k + 1]
            pts2 = [vec3(cx, cy, zk2) for (cx, cy) in at_corners]
            for f in range(4):
                fn = (f + 1) % 4
                asset.add_strut(m_gra, pts[f], pts2[fn], 0.80, 0.80, ez, uv_scale=0.10, col=(0.86, 0.88, 0.92, 1.0), part_id=PART_AFT_SPINE)
                asset.add_strut(m_gra, pts[fn], pts2[f], 0.80, 0.80, ez, uv_scale=0.10, col=(0.86, 0.88, 0.92, 1.0), part_id=PART_AFT_SPINE)
    aft_core = regular_polygon_loop(8.5, 8.5, 12)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, -68.5, -24.0, aft_core, aft_core, uv_scale=0.05, col=(0.74, 0.76, 0.80, 1.0), part_id=PART_AFT_SPINE)

    # F2. Aft Ceramic Engineering / Reactor Drum (z = -108.0 .. -68.0m)
    eng_r = regular_polygon_loop(21.5, 21.5, 12)
    eng_rib = regular_polygon_loop(22.6, 22.6, 12)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, -72.0, -68.0, eng_r, regular_polygon_loop(16.5, 16.5, 12), cap0=False, cap1=True, uv_scale=0.045, part_id=PART_AFT_SPINE)
    asset.add_lofted_loop(m_cer, O, ex, ey, ez, -104.0, -72.0, eng_r, eng_r, cap0=False, cap1=False, uv_scale=0.036, part_id=PART_AFT_SPINE)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, -108.0, -104.0, regular_polygon_loop(16.0, 16.0, 12), eng_r, cap0=True, cap1=False, uv_scale=0.045, part_id=PART_AFT_SPINE)
    for zr in (-74.0, -88.0, -102.0):
        asset.add_lofted_loop(m_gra, O, ex, ey, ez, zr - 1.3, zr + 1.3, eng_rib, eng_rib, cap0=True, cap1=True, uv_scale=0.055, col=(1.02, 1.03, 1.05, 1.0), part_id=PART_AFT_SPINE)

    # F3. Aft Radiator Mounting Spine & Reactor Core (z = -166.0 .. -108.0m)
    sp_a0 = regular_polygon_loop(15.5, 15.5, 12)
    sp_a1 = regular_polygon_loop(17.2, 17.2, 12)
    asset.add_lofted_loop(m_cer, O, ex, ey, ez, -132.0, -108.0, sp_a0, sp_a0, uv_scale=0.04, part_id=PART_AFT_SPINE)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, -154.0, -132.0, sp_a1, sp_a1, cap0=True, cap1=True, uv_scale=0.05, part_id=PART_AFT_SPINE)
    asset.add_lofted_loop(m_cer, O, ex, ey, ez, -166.0, -154.0, regular_polygon_loop(14.8, 14.8, 12), sp_a0, uv_scale=0.04, part_id=PART_AFT_SPINE)

    # F4. Aft Propulsion Tail & Hollow Rear Nozzle Bell (z = -195.0 .. -166.0m)
    asset.add_lofted_loop(m_cer, O, ex, ey, ez, -184.0, -166.0, regular_polygon_loop(13.2, 13.2, 12), regular_polygon_loop(15.2, 15.2, 12), cap0=True, cap1=True, uv_scale=0.04, part_id=PART_AFT_SPINE)
    noz_o0 = regular_polygon_loop(11.4, 11.4, 12)
    noz_o1 = regular_polygon_loop(9.2, 9.2, 12)
    noz_i0 = regular_polygon_loop(9.4, 9.4, 12)
    noz_i1 = regular_polygon_loop(6.8, 6.8, 12)
    asset.add_hollow_loft(m_gra, m_gra, m_gra, O, ex, ey, ez, -195.0, -184.0, noz_o0, noz_o1, noz_i0, noz_i1, cap0=True, cap1=False, smooth_sides=True, uv_scale=0.055, col_inner=(0.64, 0.66, 0.70, 1.0), part_id=PART_AFT_SPINE)
    asset.add_lofted_loop(m_gra, O, ex, ey, ez, -185.0, -184.0, noz_i1, noz_i1, cap0=True, cap1=False, uv_scale=0.06, col=(0.60, 0.62, 0.66, 1.0), part_id=PART_AFT_SPINE)

    # --- G. Three Asymmetric Stationary Louvered Aft Radiator Wings (z ≈ -142m, 104m ring clearance) ---
    for w_idx, wing in enumerate(rad_spec["wings"]):
        p_root = np.array(wing["root_local_m"], dtype=np.float64)
        p_tip = np.array(wing["tip_local_m"], dtype=np.float64)
        chord = float(wing["chord_m"])
        thick = float(wing["thickness_m"])

        span_vec = p_tip - p_root
        span_len = float(np.linalg.norm(span_vec))
        e_span = span_vec / span_len
        e_chord = normalize(ez - e_span * float(np.dot(ez, e_span)))
        e_norm = normalize(np.cross(e_span, e_chord))

        # Root manifold hinge block into aft spine
        root_hub = vec3(0.0, 0.0, p_root[2])
        asset.add_strut(m_gra, root_hub, p_root + e_span * 4.0, thick * 2.2, chord * 0.42, e_chord, uv_scale=0.07, col=(0.98, 1.00, 1.02, 1.0), part_id=PART_RADIATOR_WINGS)
        asset.add_box(m_cer, p_root + e_span * 2.5, e_span, e_chord, e_norm, 3.8, chord * 0.48, thick * 0.85, uv_scale=0.05, part_id=PART_RADIATOR_WINGS)

        # Twin bone-white ceramic edge spars + central graphite coolant manifold boom
        for c_off in (-chord * 0.48, 0.0, chord * 0.48):
            w_spar = 1.60 if c_off != 0.0 else 2.25
            mat_sp = m_cer if c_off != 0.0 else m_gra
            asset.add_strut(mat_sp, p_root + e_chord * c_off, p_tip + e_chord * c_off, thick * 0.98, w_spar, e_chord, uv_scale=0.06, part_id=PART_RADIATOR_WINGS)

        # Segmented dark-graphite fluted radiator bays + alternating ceramic/graphite divider ribs
        n_bays = max(5, int(round(span_len / float(STATION_PARAMS["radiator_louver_bay_target_len_m"]))))
        for b in range(n_bays):
            s0 = 3.5 + (span_len - 5.5) * b / n_bays
            s1 = 3.5 + (span_len - 5.5) * (b + 1) / n_bays
            sm = 0.5 * (s0 + s1)
            bay_len = (s1 - s0) * 0.88
            for c_side in (-1.0, 1.0):
                p_bay = p_root + e_span * sm + e_chord * (c_side * chord * 0.24)
                bay_col = panel_tint(2200 + w_idx * 100 + b * 13 + int(c_side), (0.80, 0.83, 0.88), 0.04)
                asset.add_box(m_gra, p_bay, e_span, e_chord, e_norm, 0.5 * bay_len, chord * 0.20, thick * 0.36, uv_scale=0.085, col=bay_col, part_id=PART_RADIATOR_WINGS)
            rib_pos = p_root + e_span * s1
            asset.add_box(m_cer if b % 2 == 0 else m_gra, rib_pos, e_span, e_chord, e_norm, 0.72, chord * 0.50, thick * 0.56, uv_scale=0.06, part_id=PART_RADIATOR_WINGS)

        # Tip end-frame cap bar
        asset.add_box(m_cer, p_tip - e_span * 0.7, e_span, e_chord, e_norm, 0.90, chord * 0.50, thick * 0.58, uv_scale=0.06, part_id=PART_RADIATOR_WINGS)

    return asset


# ---------------------------------------------------------------------------
# 4. Expandable Side Cargo Pod (cargo_pod_01, independent of forward cowl!)
# ---------------------------------------------------------------------------
def build_cargo_pod_formal(spec: Dict) -> FormalGlbAsset:
    asset = FormalGlbAsset("cargo_pod_01_formal")
    mats = register_station_materials(asset, prefix="mat_pod")
    m_cer, m_gra, m_och, m_emi = mats["ceramic"], mats["graphite"], mats["ochre"], mats["emissive"]

    pod_spec = spec["objects"]["cargo_pod_01"]
    port_spec = spec["objects"]["cargo_interface_port"]

    center = np.array(pod_spec["center_local_m"], dtype=np.float64)
    dims = [float(d) for d in pod_spec["dimensions_m"]]
    e_axis = normalize(np.array(pod_spec["axis_dir_local"], dtype=np.float64))
    ez = vec3(0.0, 0.0, 1.0)
    e_perp = normalize(np.cross(ez, e_axis))

    half_len = dims[0] * 0.5
    half_w = dims[1] * 0.5
    half_z = dims[2] * 0.5

    hull_body = chamfered_rect_loop(half_w - 0.5, half_z - 0.5, 4.4)
    hull_rib = chamfered_rect_loop(half_w, half_z, 4.5)
    hull_cap = chamfered_rect_loop(half_w - 2.6, half_z - 2.8, 3.8)
    clasp_loop = chamfered_rect_loop(half_w, half_z, 4.35)

    # Rear & front beveled bulkheads
    asset.add_lofted_loop(m_gra, center, e_perp, ez, e_axis, -half_len, -half_len + 2.0, hull_cap, hull_body, cap0=True, cap1=False, uv_scale=0.045, part_id=PART_CARGO_POD)
    asset.add_lofted_loop(m_cer, center, e_perp, ez, e_axis, half_len - 2.0, half_len, hull_body, hull_cap, cap0=False, cap1=True, uv_scale=0.045, part_id=PART_CARGO_POD)

    # 4 modular ceramic cargo bays
    bay_s = [-20.0, -10.0, 0.0, 10.0, 20.0]
    for bk in range(len(bay_s) - 1):
        asset.add_lofted_loop(m_cer, center, e_perp, ez, e_axis, bay_s[bk], bay_s[bk + 1], hull_body, hull_body, uv_scale=0.036, col=panel_tint(500 + bk * 23, spread=0.03), part_id=PART_CARGO_POD)

    # Structural frame collars
    for sr in (-19.2, -5.0, 0.0, 5.0, 19.2):
        is_cer = (abs(sr) == 5.0)
        asset.add_lofted_loop(m_cer if is_cer else m_gra, center, e_perp, ez, e_axis, sr - 0.75, sr + 0.75, hull_rib, hull_rib, cap0=True, cap1=True, uv_scale=0.05, part_id=PART_CARGO_POD)

    # 2 bold ochre-gold cargo retention clasp bands + heavy graphite clamps
    for sc in (-10.0, 10.0):
        asset.add_lofted_loop(m_och, center, e_perp, ez, e_axis, sc - 2.2, sc + 2.2, clasp_loop, clasp_loop, cap0=True, cap1=True, uv_scale=0.045, part_id=PART_CARGO_POD)
        for dp, dz, wp, wz in (
            (half_w - 0.1, 0.0, 0.65, 4.2),
            (-(half_w - 0.1), 0.0, 0.65, 4.2),
            (0.0, half_z - 0.1, 3.8, 0.65),
            (0.0, -(half_z - 0.1), 3.8, 0.65),
        ):
            asset.add_box(m_gra, center + e_axis * sc + e_perp * dp + ez * dz, e_perp, ez, e_axis, wp * 0.5, wz * 0.5, 2.5, uv_scale=0.08, col=(0.76, 0.78, 0.82, 1.0), part_id=PART_CARGO_POD)

    # Longitudinal external spine rails
    for sz_s in (-1.0, 1.0):
        for sp_off in (-4.8, 4.8):
            asset.add_box(m_gra, center + e_perp * sp_off + ez * (sz_s * (half_z - 0.35)), e_perp, ez, e_axis, 0.85, 0.45, 19.2, uv_scale=0.07, part_id=PART_CARGO_POD)

    # Front inspection airlock hatch & 4 beacons
    hatch_loop = regular_polygon_loop(6.2, 6.2, 8, math.pi / 8.0)
    asset.add_lofted_loop(m_gra, center, e_perp, ez, e_axis, half_len - 0.3, half_len + 0.45, hatch_loop, regular_polygon_loop(5.4, 5.4, 8, math.pi / 8.0), cap0=False, cap1=True, uv_scale=0.06, col=(0.76, 0.78, 0.82, 1.0), part_id=PART_CARGO_POD)
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        p_b = center + e_axis * (half_len + 0.05) + e_perp * (8.4 * math.cos(ang)) + ez * (10.2 * math.sin(ang))
        asset.add_box(m_emi, p_b, e_perp, ez, e_axis, 0.42, 0.42, 0.18, uv_scale=0.5, part_id=PART_CARGO_POD)

    # Rear octagonal graphite docking plug & flange seating cleanly into cargo_interface_port!
    port_pos = np.array(port_spec["position_local_m"], dtype=np.float64)
    port_r_in = float(port_spec["collar_inner_radius_m"])
    port_r_out = float(port_spec["collar_outer_radius_m"])
    dist_to_port = float(np.dot(center - port_pos, e_axis))

    plug_r = (port_r_in - 0.45) / math.cos(math.pi / 8.0)
    plug_loop = regular_polygon_loop(plug_r, plug_r, 8, math.pi / 8.0)
    flange_loop = regular_polygon_loop(port_r_out - 0.35, port_r_out - 0.35, 8, math.pi / 8.0)
    s_plug_end = -(dist_to_port + 0.8)
    s_flange_front = -(dist_to_port - 5.15)

    asset.add_lofted_loop(m_gra, center, e_perp, ez, e_axis, s_plug_end, -half_len + 0.5, plug_loop, plug_loop, cap0=True, cap1=False, uv_scale=0.06, col=(0.74, 0.76, 0.80, 1.0), part_id=PART_CARGO_POD)
    asset.add_lofted_loop(m_gra, center, e_perp, ez, e_axis, s_flange_front, -half_len + 0.2, flange_loop, flange_loop, cap0=True, cap1=True, uv_scale=0.06, part_id=PART_CARGO_POD)
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        rad = e_perp * math.cos(ang) + ez * math.sin(ang)
        asset.add_strut(m_gra, center + e_axis * (s_flange_front + 0.5) + rad * 11.4, center + e_axis * (-half_len + 1.8) + rad * 11.8, 0.95, 0.95, e_axis, uv_scale=0.08, part_id=PART_CARGO_POD)

    return asset


# ---------------------------------------------------------------------------
# 5. Alternate Swappable Cowl Variant (strictly for interactive swap/restore UI check!)
#    Passes verify_cowl_fit.py against frozen fit.json (same origin [0,0,126], same slot names!)
# ---------------------------------------------------------------------------
def build_cowl_alt_test() -> FormalGlbAsset:
    """
    Visually distinct ochre-trimmed heavy reinforced forward armor cowl sharing the EXACT
    cowl_v1 fit.json interface (local z=0..32m, inner flat r=16.20m, same material slot names).
    Strictly used to test the interactive cowl-swap & restore UI without altering frozen cowl_v1.
    """
    asset = FormalGlbAsset("cowl_alt_test_ochre_armor")
    asset.define_material(
        "mat_cowl_ceramic",
        base_color_png=TEX_DIR / "ochre_baseColor.png",
        metal_rough_png=TEX_DIR / "ochre_metallicRoughness.png",
        normal_png=TEX_DIR / "ochre_normal.png",
        part_id_default=PART_COWL_ALT,
    )
    asset.define_material(
        "mat_cowl_graphite",
        base_color_png=TEX_DIR / "graphite_baseColor.png",
        metal_rough_png=TEX_DIR / "graphite_metallicRoughness.png",
        normal_png=TEX_DIR / "graphite_normal.png",
        part_id_default=PART_COWL_ALT,
    )
    asset.define_material(
        "mat_cowl_beacon",
        base_color_png=TEX_DIR / "emissive_baseColor.png",
        metal_rough_png=TEX_DIR / "emissive_metallicRoughness.png",
        normal_png=TEX_DIR / "emissive_normal.png",
        emissive_png=TEX_DIR / "emissive_emissive.png",
        emissive_factor=(1.0, 0.88, 0.62),
        part_id_default=PART_COWL_ALT,
    )

    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    O = vec3(0, 0, 0)
    cos225 = math.cos(math.pi / 8.0)
    r_in_circ = 16.20 / cos225
    in_loop = regular_polygon_loop(r_in_circ, r_in_circ, 8, math.pi / 8.0)

    # Heavy stepped ochre-gold thermal collar + ribbed graphite heat baffles (stays strictly inside fit envelope!)
    out_0 = regular_polygon_loop(23.8, 23.8, 8, math.pi / 8.0)
    out_1 = regular_polygon_loop(24.2, 24.2, 8, math.pi / 8.0)
    out_2 = regular_polygon_loop(22.9, 22.9, 8, math.pi / 8.0)
    out_3 = regular_polygon_loop(21.2, 21.2, 8, math.pi / 8.0)
    out_4 = regular_polygon_loop(19.6, 19.6, 8, math.pi / 8.0)

    # Note: keep UV0 cleanly within [0.02, 0.98] so verify_cowl_fit passes strict UV0 [0,1] bounds too!
    asset.add_hollow_loft("mat_cowl_graphite", "mat_cowl_graphite", "mat_cowl_graphite", O, ex, ey, ez, 0.0, 3.0, out_0, out_1, in_loop, in_loop, cap0=True, cap1=False, uv_scale=0.005, part_id=PART_COWL_ALT)
    asset.add_hollow_loft("mat_cowl_ceramic", "mat_cowl_graphite", "mat_cowl_graphite", O, ex, ey, ez, 3.0, 15.0, out_1, out_2, in_loop, in_loop, cap0=False, cap1=False, uv_scale=0.005, part_id=PART_COWL_ALT)
    asset.add_hollow_loft("mat_cowl_graphite", "mat_cowl_graphite", "mat_cowl_graphite", O, ex, ey, ez, 15.0, 18.0, out_2, out_2, in_loop, in_loop, cap0=False, cap1=False, uv_scale=0.005, part_id=PART_COWL_ALT)
    asset.add_hollow_loft("mat_cowl_ceramic", "mat_cowl_graphite", "mat_cowl_graphite", O, ex, ey, ez, 18.0, 28.0, out_2, out_3, in_loop, in_loop, cap0=False, cap1=False, uv_scale=0.005, part_id=PART_COWL_ALT)
    asset.add_hollow_loft("mat_cowl_graphite", "mat_cowl_graphite", "mat_cowl_graphite", O, ex, ey, ez, 28.0, 32.0, out_3, out_4, in_loop, in_loop, cap0=False, cap1=True, uv_scale=0.005, part_id=PART_COWL_ALT)

    # 8 Longitudinal armor ribs along octant faces (stays strictly <= 23.6m outer radius & UV in [0.1, 0.9])
    for i in range(8):
        ang = i * math.pi / 4.0
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        asset.add_box("mat_cowl_graphite", er * 21.8 + ez * 9.0, er, et, ez, 0.55, 1.3, 5.2, uv_rect=(0.1, 0.1, 0.4, 0.4), part_id=PART_COWL_ALT)
        asset.add_box("mat_cowl_graphite", er * 20.6 + ez * 23.0, er, et, ez, 0.55, 1.1, 4.2, uv_rect=(0.1, 0.1, 0.4, 0.4), part_id=PART_COWL_ALT)

    # 4 Forward docking beacons
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        p_b = vec3(17.8 * math.cos(ang), 17.8 * math.sin(ang), 31.84)
        asset.add_box("mat_cowl_beacon", p_b, ex, ey, ez, 0.52, 0.52, 0.16, uv_rect=(0.2, 0.2, 0.8, 0.8), part_id=PART_COWL_ALT)

    return asset


# ---------------------------------------------------------------------------
# Exact Geometric Clearance Self-Audit (bearing gap + docking bore + cargo ring gap)
# ---------------------------------------------------------------------------
def audit_station_clearances(meshes_dir: Path) -> Dict:
    from verify_cowl_fit import (  # noqa: E402
        exact_tris_min_dist_to_z_axis,
        load_glb_parsed,
        read_accessor,
    )

    def load_all_pos_tris(glb_path: Path) -> Tuple[np.ndarray, np.ndarray]:
        parsed = load_glb_parsed(glb_path)
        gltf, bin_chunk = parsed["gltf"], parsed["bin"]
        pos_list = []
        tri_list = []
        for mesh in gltf.get("meshes", []):
            for prim in mesh.get("primitives", []):
                p = read_accessor(gltf, bin_chunk, prim["attributes"]["POSITION"])
                idx = read_accessor(gltf, bin_chunk, prim["indices"]).reshape(-1, 3)
                pos_list.append(p)
                tri_list.append(p[idx])
        return np.concatenate(pos_list, axis=0), np.concatenate(tri_list, axis=0)

    ring_pos, _ = load_all_pos_tris(meshes_dir / "habitat_ring_formal.glb")
    hub_pos, hub_tris = load_all_pos_tris(meshes_dir / "hub_fixed_body_formal.glb")
    pod_pos, _ = load_all_pos_tris(meshes_dir / "cargo_pod_formal.glb")

    ring_r = np.hypot(ring_pos[:, 0], ring_pos[:, 1])
    ring_min_r = float(ring_r.min())
    ring_max_r = float(ring_r.max())

    # Stator region z ∈ [-24.5, +24.5]
    stator_mask = (hub_pos[:, 2] >= -24.5) & (hub_pos[:, 2] <= 24.5)
    stator_max_r = float(np.hypot(hub_pos[stator_mask, 0], hub_pos[stator_mask, 1]).max())
    bearing_gap = ring_min_r - stator_max_r

    # Fixed hub bore clearance z ∈ [116.0, 157.5] (exact point-to-triangle face distance!)
    z_min_t = hub_tris[:, :, 2].min(axis=1)
    z_max_t = hub_tris[:, :, 2].max(axis=1)
    bore_tris = hub_tris[(z_max_t > 116.0) & (z_min_t < 157.5)]
    bore_min_r = float(exact_tris_min_dist_to_z_axis(bore_tris).min())

    # Cargo pod axial clearance to rotating habitat ring (ring z ∈ [-19, +19])
    pod_z_min = float(pod_pos[:, 2].min())
    ring_z_max = float(ring_pos[:, 2].max())
    pod_ring_axial_gap = pod_z_min - ring_z_max

    # Aft radiator axial clearance to rotating habitat ring (radiator z < -100, ring z_min = -19)
    rad_mask = (hub_pos[:, 2] < -110.0) & (np.hypot(hub_pos[:, 0], hub_pos[:, 1]) > 30.0)
    rad_z_max = float(hub_pos[rad_mask, 2].max())
    ring_z_min = float(ring_pos[:, 2].min())
    rad_ring_axial_gap = ring_z_min - rad_z_max

    assert bearing_gap >= 3.45, f"Bearing clearance violation: {bearing_gap:.3f} m"
    assert bore_min_r >= 14.50, f"Hub docking bore clearance violation: {bore_min_r:.4f} m"
    assert pod_ring_axial_gap >= 50.0, f"Cargo pod ring clearance violation: {pod_ring_axial_gap:.2f} m"
    assert rad_ring_axial_gap >= 100.0, f"Radiator ring clearance violation: {rad_ring_axial_gap:.2f} m"

    return {
        "bearing_rotor_min_r_m": round(ring_min_r, 4),
        "bearing_stator_max_r_m": round(stator_max_r, 4),
        "bearing_radial_clearance_m": round(bearing_gap, 4),
        "habitat_ring_outer_max_r_m": round(ring_max_r, 4),
        "hub_docking_bore_exact_min_face_r_m": round(bore_min_r, 4),
        "cargo_pod_min_z_m": round(pod_z_min, 4),
        "ring_max_z_m": round(ring_z_max, 4),
        "cargo_pod_axial_clearance_to_ring_m": round(pod_ring_axial_gap, 4),
        "radiator_max_z_m": round(rad_z_max, 4),
        "radiator_axial_clearance_to_ring_m": round(rad_ring_axial_gap, 4),
        "all_clearances_passed": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Starfire H2A parametric formal station GLBs.")
    parser.add_argument("--out-meshes", type=Path, default=EXP_DIR / "assets" / "meshes")
    parser.add_argument("--out-seg-test", type=Path, default=EXP_DIR / "assets" / "ring_segment_test")
    args = parser.parse_args()

    spec = json.loads(H1_SPEC_PATH.read_text(encoding="utf-8"))
    args.out_meshes.mkdir(parents=True, exist_ok=True)
    args.out_seg_test.mkdir(parents=True, exist_ok=True)

    print("[H2A] 1/4 Building single modular 15-deg ring segment & prototype assembly...")
    seg_stats = build_ring_segment_prototypes(spec, args.out_seg_test)

    print("[H2A] 2/4 Building full formal parametric station GLBs (LOD0 + LOD1 + alt cowl)...")
    ring0_bytes, ring0_stats = build_habitat_ring_formal(spec, lod_level=0).to_glb_bytes(embed_textures=True, extras={"lod": 0, "modules": 24})
    (args.out_meshes / "habitat_ring_formal.glb").write_bytes(ring0_bytes)

    ring1_bytes, ring1_stats = build_habitat_ring_formal(spec, lod_level=1).to_glb_bytes(embed_textures=True, extras={"lod": 1, "modules": 24})
    (args.out_meshes / "habitat_ring_lod1.glb").write_bytes(ring1_bytes)

    hub_bytes, hub_stats = build_hub_fixed_body_formal(spec).to_glb_bytes(embed_textures=True, extras={"cowl_excluded": True, "cowl_mount_z_m": 126.0})
    (args.out_meshes / "hub_fixed_body_formal.glb").write_bytes(hub_bytes)

    pod_bytes, pod_stats = build_cargo_pod_formal(spec).to_glb_bytes(embed_textures=True, extras={"mount_port": "cargo_interface_port"})
    (args.out_meshes / "cargo_pod_formal.glb").write_bytes(pod_bytes)

    alt_bytes, alt_stats = build_cowl_alt_test().to_glb_bytes(embed_textures=True, extras={"role": "alternate_swappable_cowl_ui_test", "cowl_local_origin_m": [0.0, 0.0, 126.0]})
    (args.out_meshes / "cowl_alt_test.glb").write_bytes(alt_bytes)

    # Copy frozen cowl_v1 & shuttle byte-for-byte (ZERO silent drift!)
    shutil.copy2(COWL_V1_DIR / "cowl.glb", args.out_meshes / "cowl_replaceable_v1.glb")
    shutil.copy2(COWL_V1_DIR / "shuttle_collision_ref.glb", args.out_meshes / "cargo_shuttle_formal.glb")

    print("[H2A] 3/4 Verifying clearances & validating cowl_alt_test against frozen cowl_v1/fit.json...")
    clearances = audit_station_clearances(args.out_meshes)

    # Validate cowl_alt_test.glb against frozen cowl_v1/fit.json using standalone verify_cowl_fit.py!
    chk_alt = subprocess.run(
        [
            sys.executable, "-B", str(COWL_V1_DIR / "verify_cowl_fit.py"),
            "--cowl", str(args.out_meshes / "cowl_alt_test.glb"),
            "--fit", str(COWL_V1_DIR / "fit.json"),
            "--core", str(COWL_V1_DIR / "fixed_core_ref.glb"),
            "--shuttle", str(COWL_V1_DIR / "shuttle_collision_ref.glb"),
        ],
        capture_output=True, text=True, check=False,
    )
    if chk_alt.returncode != 0:
        print(chk_alt.stdout)
        print(chk_alt.stderr)
        raise RuntimeError("cowl_alt_test.glb failed verify_cowl_fit.py against frozen cowl_v1/fit.json!")

    print("[H2A] 4/4 Writing station_build_manifest.json...")
    manifest = {
        "schema_version": "1.0.0",
        "experiment": "H2A_FORMAL_STATION",
        "editable_parameters": STATION_PARAMS,
        "modular_array_and_instancing_plan": {
            "habitat_ring_segments": {
                "prototype": "assets/ring_segment_test/ring_segment_15deg.glb",
                "module_span_deg": 15.0,
                "instance_count": 24,
                "ochre_override_span_deg": [44.0, 78.0],
                "baked_runtime_mesh": "assets/meshes/habitat_ring_formal.glb",
                "draw_calls_runtime": 4,
                "note": "Authored parametrically from 24 arrayed 15-deg modules and merged by PBR material primitive (4 draw calls) to minimize WebGL2 CPU/driver overhead while preserving modular per-sector editing and ochre replacement."
            },
            "spoke_trusses": {
                "instance_count": 3,
                "angles_deg": [90.0, 210.0, 330.0],
                "shared_generator": "append_spoke_truss()",
            },
            "radiator_wings": {
                "instance_count": 3,
                "asymmetric_spec_driven": True,
                "wing_ids": [w["id"] for w in spec["objects"]["radiator_wings_fixed"]["wings"]],
            },
            "lod_plan": {
                "LOD0_hero_0_to_900m": {
                    "mesh": "habitat_ring_formal.glb",
                    "triangles": ring0_stats["triangles"],
                    "features": "Full 5-deg curved sub-strips, X-braced inner Warren truss gallery, recessed portholes, 15-deg ceramic seam ribs + 30-deg graphite bulkheads, full spoke X-bracing & gussets."
                },
                "LOD1_mid_900_to_2200m": {
                    "mesh": "habitat_ring_lod1.glb",
                    "triangles": ring1_stats["triangles"],
                    "triangle_reduction_pct": round(100.0 * (1.0 - ring1_stats["triangles"] / max(1, ring0_stats["triangles"])), 1),
                    "features": "Coarser arc strips, chord-only inner truss silhouette, 30-deg major bulkheads only, single-diagonal spoke bays."
                },
                "LOD2_far_gt_2200m": {
                    "strategy": "Silhouette torus shell + 3 spoke rods + axial cylinder (~1,800 tris, deferred to game-scale multi-station LOD pass)."
                },
            },
        },
        "clearances": clearances,
        "cowl_alt_test_fit_verified": True,
        "prototypes": seg_stats,
        "meshes": {
            "habitat_ring_formal.glb": {**ring0_stats, "sha256": sha256_file(args.out_meshes / "habitat_ring_formal.glb")},
            "habitat_ring_lod1.glb": {**ring1_stats, "sha256": sha256_file(args.out_meshes / "habitat_ring_lod1.glb")},
            "hub_fixed_body_formal.glb": {**hub_stats, "sha256": sha256_file(args.out_meshes / "hub_fixed_body_formal.glb")},
            "cowl_replaceable_v1.glb": {
                "bytes": (args.out_meshes / "cowl_replaceable_v1.glb").stat().st_size,
                "sha256": sha256_file(args.out_meshes / "cowl_replaceable_v1.glb"),
                "frozen_source": "exchange/cowl_v1/cowl.glb",
            },
            "cowl_alt_test.glb": {**alt_stats, "sha256": sha256_file(args.out_meshes / "cowl_alt_test.glb")},
            "cargo_shuttle_formal.glb": {
                "bytes": (args.out_meshes / "cargo_shuttle_formal.glb").stat().st_size,
                "sha256": sha256_file(args.out_meshes / "cargo_shuttle_formal.glb"),
                "frozen_source": "exchange/cowl_v1/shuttle_collision_ref.glb",
            },
            "cargo_pod_formal.glb": {**pod_stats, "sha256": sha256_file(args.out_meshes / "cargo_pod_formal.glb")},
        },
    }
    (args.out_meshes / "station_build_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "clearances": clearances,
        "ring_lod0_tris": ring0_stats["triangles"],
        "ring_lod1_tris": ring1_stats["triangles"],
        "hub_tris": hub_stats["triangles"],
        "pod_tris": pod_stats["triangles"],
        "alt_cowl_tris": alt_stats["triangles"],
        "seg15_tris": seg_stats["ring_segment_15deg"]["triangles"],
    }, indent=2))


if __name__ == "__main__":
    main()
