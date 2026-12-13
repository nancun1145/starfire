#!/usr/bin/env python3
"""
Starfire-I Orbital Ring Logistics Station (Experiment H1)
Procedural Hard-Sci-Fi GLB 2.0 Geometry Pipeline

Generates 4 crisp, binary glTF 2.0 (.glb) meshes under ../assets/meshes/:
  1. habitat_ring_dynamic.glb  - Rotating habitat ring + ochre maintenance sector (44-78 deg)
                                 + 3 open 3D lattice truss spokes + rotating outer bearing raceway
  2. cargo_shuttle_01.glb      - Hard-sci-fi orbital freight shuttle (nose -Z, 18x13x44 m)
  3. fixed_occluder_proxy.glb  - Stationary forward axial hub with true hollow docking bay,
                                 exposed truss neck, hollow cargo_interface_port, bearing stator,
                                 aft spine, and 3 asymmetric louvered radiator wings
  4. cargo_pod_01.glb          - Expandable logistics cargo pod seated cleanly in cargo_interface_port

Every vertex carries:
  - POSITION   (VEC3 FLOAT, exact meters matching station_spec.json)
  - NORMAL     (VEC3 FLOAT, crisp hard-surface / beveled normals)
  - COLOR_0    (VEC4 FLOAT, RGB sRGB Style-E albedo with subtle tile variation, A = material tag)
  - TEXCOORD_0 (VEC2 FLOAT, u = local panel coord, v = part/layer ID)
"""

from __future__ import annotations

import json
import math
import os
import struct
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

# ---------------------------------------------------------------------------
# Style-E Material Palette & Encoded Alpha Tags (matching station_spec.json)
# ---------------------------------------------------------------------------
MAT_CERAMIC = 0.10
MAT_GRAPHITE = 0.35
MAT_OCHRE = 0.60
MAT_EMISSIVE = 0.95

RGB_CERAMIC = (0.867, 0.843, 0.784)     # #ddd7c8 matte bone-white ceramic
RGB_GRAPHITE = (0.239, 0.259, 0.286)    # #3d4249 brushed dark graphite
RGB_GRAPHITE_DARK = (0.145, 0.160, 0.182)
RGB_GRAPHITE_LIGHT = (0.315, 0.335, 0.365)
RGB_OCHRE = (0.788, 0.573, 0.208)       # #c99235 ochre-gold insulated metal
RGB_OCHRE_DEEP = (0.714, 0.498, 0.157)  # #b67f28 deep bronze-ochre
RGB_EMISSIVE = (0.965, 0.835, 0.580)    # #f6d594 warm porthole / guide lamp


def hash01(seed: int) -> float:
    """Deterministic integer hash -> [0, 1)."""
    x = (seed * 747796405 + 2891336453) & 0xFFFFFFFF
    x = (((x >> ((x >> 28) + 4)) ^ x) * 277803737) & 0xFFFFFFFF
    x = (x >> 22) ^ x
    return (x & 0xFFFFFF) / float(0x1000000)


def vary_rgba(
    base_rgb: Sequence[float],
    mat_tag: float,
    seed: int,
    value_jitter: float = 0.038,
    warmth_jitter: float = 0.014,
) -> Tuple[float, float, float, float]:
    """Subtle deterministic per-panel tonal variation for painterly Style-E richness."""
    h1 = hash01(seed * 31 + 17) * 2.0 - 1.0
    h2 = hash01(seed * 97 + 53) * 2.0 - 1.0
    r = base_rgb[0] + h1 * value_jitter + h2 * warmth_jitter
    g = base_rgb[1] + h1 * value_jitter + h2 * (warmth_jitter * 0.35)
    b = base_rgb[2] + h1 * value_jitter - h2 * warmth_jitter
    return (
        max(0.0, min(1.0, r)),
        max(0.0, min(1.0, g)),
        max(0.0, min(1.0, b)),
        float(mat_tag),
    )


def normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        return np.array([0.0, 0.0, 1.0], dtype=np.float64)
    return v / n


def vec3(x: float, y: float, z: float) -> np.ndarray:
    return np.array([float(x), float(y), float(z)], dtype=np.float64)


def make_ortho_basis(axis_z: np.ndarray, up_hint: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build right-handed orthonormal basis (ex, ey, ez) with ez along axis_z."""
    ez = normalize(axis_z)
    if up_hint is None:
        up_hint = vec3(0.0, 1.0, 0.0) if abs(ez[1]) < 0.9 else vec3(1.0, 0.0, 0.0)
    else:
        up_hint = normalize(up_hint)
        if abs(float(np.dot(ez, up_hint))) > 0.995:
            up_hint = vec3(0.0, 1.0, 0.0) if abs(ez[1]) < 0.9 else vec3(1.0, 0.0, 0.0)
    ex = normalize(np.cross(up_hint, ez))
    ey = normalize(np.cross(ez, ex))
    return ex, ey, ez


# ---------------------------------------------------------------------------
# Hard-Surface Mesh Builder + GLB 2.0 Serializer
# ---------------------------------------------------------------------------
class MeshBuilder:
    def __init__(self, name: str) -> None:
        self.name = name
        self.positions: List[Tuple[float, float, float]] = []
        self.normals: List[Tuple[float, float, float]] = []
        self.colors: List[Tuple[float, float, float, float]] = []
        self.uvs: List[Tuple[float, float]] = []
        self.indices: List[int] = []

    def _push_v(
        self,
        p: Sequence[float],
        n: Sequence[float],
        c: Tuple[float, float, float, float],
        uv: Tuple[float, float],
    ) -> int:
        idx = len(self.positions)
        self.positions.append((float(p[0]), float(p[1]), float(p[2])))
        self.normals.append((float(n[0]), float(n[1]), float(n[2])))
        self.colors.append(c)
        self.uvs.append((float(uv[0]), float(uv[1])))
        return idx

    def add_tri(
        self,
        p0: np.ndarray,
        p1: np.ndarray,
        p2: np.ndarray,
        color: Tuple[float, float, float, float],
        uvs: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]],
        normals: Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]] = None,
    ) -> None:
        e1 = p1 - p0
        e2 = p2 - p0
        cr = np.cross(e1, e2)
        area2 = float(np.linalg.norm(cr))
        if area2 < 1e-9:
            return
        if normals is None:
            fn = cr / area2
            n0 = n1 = n2 = fn
        else:
            n0, n1, n2 = normalize(normals[0]), normalize(normals[1]), normalize(normals[2])
        i0 = self._push_v(p0, n0, color, uvs[0])
        i1 = self._push_v(p1, n1, color, uvs[1])
        i2 = self._push_v(p2, n2, color, uvs[2])
        self.indices.extend((i0, i1, i2))

    def add_quad(
        self,
        p0: np.ndarray,
        p1: np.ndarray,
        p2: np.ndarray,
        p3: np.ndarray,
        color: Tuple[float, float, float, float],
        uvs: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]],
        normals: Optional[Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = None,
    ) -> None:
        c1 = np.cross(p1 - p0, p2 - p0)
        c2 = np.cross(p2 - p0, p3 - p0)
        n_sum = c1 + c2
        n_len = float(np.linalg.norm(n_sum))
        if n_len < 1e-9:
            return
        if normals is None:
            fn = n_sum / n_len
            n0 = n1 = n2 = n3 = fn
        else:
            n0 = normalize(normals[0])
            n1 = normalize(normals[1])
            n2 = normalize(normals[2])
            n3 = normalize(normals[3])
        i0 = self._push_v(p0, n0, color, uvs[0])
        i1 = self._push_v(p1, n1, color, uvs[1])
        i2 = self._push_v(p2, n2, color, uvs[2])
        i3 = self._push_v(p3, n3, color, uvs[3])
        if float(np.linalg.norm(c1)) >= 1e-9:
            self.indices.extend((i0, i1, i2))
        if float(np.linalg.norm(c2)) >= 1e-9:
            self.indices.extend((i0, i2, i3))

    def add_box_local(
        self,
        center: np.ndarray,
        ex: np.ndarray,
        ey: np.ndarray,
        ez: np.ndarray,
        hx: float,
        hy: float,
        hz: float,
        color: Tuple[float, float, float, float],
        v_id: float,
        u0: float = 0.0,
        u1: float = 1.0,
    ) -> None:
        """Oriented solid box in right-handed frame (ex, ey, ez) with exact outward CCW faces."""
        def pt(sx: float, sy: float, sz: float) -> np.ndarray:
            return center + ex * (sx * hx) + ey * (sy * hy) + ez * (sz * hz)

        uv = ((u0, v_id), (u1, v_id), (u1, v_id), (u0, v_id))
        # +Z, -Z
        self.add_quad(pt(-1, -1, 1), pt(1, -1, 1), pt(1, 1, 1), pt(-1, 1, 1), color, uv)
        self.add_quad(pt(1, -1, -1), pt(-1, -1, -1), pt(-1, 1, -1), pt(1, 1, -1), color, uv)
        # +X, -X
        self.add_quad(pt(1, -1, -1), pt(1, 1, -1), pt(1, 1, 1), pt(1, -1, 1), color, uv)
        self.add_quad(pt(-1, 1, -1), pt(-1, -1, -1), pt(-1, -1, 1), pt(-1, 1, 1), color, uv)
        # +Y, -Y
        self.add_quad(pt(-1, 1, -1), pt(-1, 1, 1), pt(1, 1, 1), pt(1, 1, -1), color, uv)
        self.add_quad(pt(-1, -1, 1), pt(-1, -1, -1), pt(1, -1, -1), pt(1, -1, 1), color, uv)

    def add_strut(
        self,
        p_a: np.ndarray,
        p_b: np.ndarray,
        width: float,
        depth: float,
        color: Tuple[float, float, float, float],
        v_id: float,
        up_hint: Optional[np.ndarray] = None,
        u_tag: float = 0.25,
    ) -> None:
        """3D structural beam from p_a to p_b with rectangular cross-section (width x depth)."""
        delta = p_b - p_a
        length = float(np.linalg.norm(delta))
        if length < 1e-5:
            return
        ex, ey, ez = make_ortho_basis(delta, up_hint)
        mid = 0.5 * (p_a + p_b)
        self.add_box_local(mid, ex, ey, ez, 0.5 * width, 0.5 * depth, 0.5 * length, color, v_id, u_tag, u_tag + 0.5)

    def add_lofted_loop(
        self,
        origin: np.ndarray,
        ex: np.ndarray,
        ey: np.ndarray,
        ez: np.ndarray,
        z0: float,
        z1: float,
        loop0: Sequence[Tuple[float, float]],
        loop1: Sequence[Tuple[float, float]],
        color_base: Sequence[float],
        mat_tag: float,
        v_id: float,
        cap0: bool = True,
        cap1: bool = True,
        smooth_sides: bool = False,
        seed_base: int = 1,
        panel_vary: float = 0.032,
        cap_color_override: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        """
        Loft between two CCW 2D polygon loops in (ex, ey) at z0 and z1 along ez (z1 > z0).
        Guarantees outward CCW winding on sides and caps.
        """
        assert len(loop0) == len(loop1) and len(loop0) >= 3
        n = len(loop0)

        def to3d(xy: Tuple[float, float], z: float) -> np.ndarray:
            return origin + ex * xy[0] + ey * xy[1] + ez * z

        pts0 = [to3d(p, z0) for p in loop0]
        pts1 = [to3d(p, z1) for p in loop1]

        # Precompute vertex radial normals if smooth_sides requested
        vn0: List[np.ndarray] = []
        vn1: List[np.ndarray] = []
        if smooth_sides:
            c0 = np.mean(np.array(loop0), axis=0)
            c1 = np.mean(np.array(loop1), axis=0)
            dz = z1 - z0
            for i in range(n):
                dx0, dy0 = loop0[i][0] - c0[0], loop0[i][1] - c0[1]
                dx1, dy1 = loop1[i][0] - c1[0], loop1[i][1] - c1[1]
                r0 = math.hypot(dx0, dy0)
                r1 = math.hypot(dx1, dy1)
                dr = r1 - r0
                rad0 = normalize(ex * dx0 + ey * dy0)
                rad1 = normalize(ex * dx1 + ey * dy1)
                vn0.append(normalize(rad0 * dz - ez * dr))
                vn1.append(normalize(rad1 * dz - ez * dr))

        for i in range(n):
            j = (i + 1) % n
            col = vary_rgba(color_base, mat_tag, seed_base + i * 13, panel_vary) if panel_vary > 0 else (
                color_base[0], color_base[1], color_base[2], mat_tag
            )
            u0 = i / float(n)
            u1 = (i + 1) / float(n)
            uv = ((u0, v_id), (u1, v_id), (u1, v_id), (u0, v_id))
            # Going CCW around +ez: p0(i,z0) -> p1(j,z0) -> p2(j,z1) -> p3(i,z1)
            # (p1-p0) is +tangent, (p3-p0) is +ez -> tangent x ez = +outward!
            if smooth_sides:
                self.add_quad(pts0[i], pts0[j], pts1[j], pts1[i], col, uv, (vn0[i], vn0[j], vn1[j], vn1[i]))
            else:
                self.add_quad(pts0[i], pts0[j], pts1[j], pts1[i], col, uv)

        cap_col = cap_color_override if cap_color_override is not None else vary_rgba(color_base, mat_tag, seed_base + 991, panel_vary * 0.5)
        if cap0:
            center0 = origin + ez * z0 + ex * float(np.mean([p[0] for p in loop0])) + ey * float(np.mean([p[1] for p in loop0]))
            for i in range(n):
                j = (i + 1) % n
                # Facing -ez: (center, j, i)
                self.add_tri(center0, pts0[j], pts0[i], cap_col, ((0.5, v_id), (1.0, v_id), (0.0, v_id)))
        if cap1:
            center1 = origin + ez * z1 + ex * float(np.mean([p[0] for p in loop1])) + ey * float(np.mean([p[1] for p in loop1]))
            for i in range(n):
                j = (i + 1) % n
                # Facing +ez: (center, i, j)
                self.add_tri(center1, pts1[i], pts1[j], cap_col, ((0.5, v_id), (0.0, v_id), (1.0, v_id)))

    def add_hollow_loft(
        self,
        origin: np.ndarray,
        ex: np.ndarray,
        ey: np.ndarray,
        ez: np.ndarray,
        z0: float,
        z1: float,
        out0: Sequence[Tuple[float, float]],
        out1: Sequence[Tuple[float, float]],
        in0: Sequence[Tuple[float, float]],
        in1: Sequence[Tuple[float, float]],
        color_out: Sequence[float],
        mat_out: float,
        color_in: Sequence[float],
        mat_in: float,
        color_rim: Sequence[float],
        mat_rim: float,
        v_id: float,
        cap0: bool = True,
        cap1: bool = True,
        smooth_sides: bool = False,
        seed_base: int = 1,
        panel_vary: float = 0.03,
    ) -> None:
        """
        TRUE HOLLOW tube/collar between outer CCW loop and inner CCW loop from z0 to z1.
        Outer wall faces outward; inner wall faces inward toward the hollow cavity!
        """
        n = len(out0)
        assert len(out1) == n and len(in0) == n and len(in1) == n

        # Outer wall
        self.add_lofted_loop(
            origin, ex, ey, ez, z0, z1, out0, out1, color_out, mat_out, v_id,
            cap0=False, cap1=False, smooth_sides=smooth_sides, seed_base=seed_base, panel_vary=panel_vary
        )

        # Inner wall (reversed winding so normals point INWARD into hollow tunnel!)
        def to3d(xy: Tuple[float, float], z: float) -> np.ndarray:
            return origin + ex * xy[0] + ey * xy[1] + ez * z

        i_pts0 = [to3d(p, z0) for p in in0]
        i_pts1 = [to3d(p, z1) for p in in1]
        o_pts0 = [to3d(p, z0) for p in out0]
        o_pts1 = [to3d(p, z1) for p in out1]

        in_vn0: List[np.ndarray] = []
        in_vn1: List[np.ndarray] = []
        if smooth_sides:
            dz = z1 - z0
            for i in range(n):
                r0 = math.hypot(in0[i][0], in0[i][1])
                r1 = math.hypot(in1[i][0], in1[i][1])
                dr = r1 - r0
                rad0 = normalize(ex * in0[i][0] + ey * in0[i][1])
                rad1 = normalize(ex * in1[i][0] + ey * in1[i][1])
                in_vn0.append(normalize(-rad0 * dz + ez * dr))
                in_vn1.append(normalize(-rad1 * dz + ez * dr))

        for i in range(n):
            j = (i + 1) % n
            col_i = vary_rgba(color_in, mat_in, seed_base + 500 + i * 17, panel_vary * 0.7)
            u0 = i / float(n)
            u1 = (i + 1) / float(n)
            uv = ((u0, v_id), (u1, v_id), (u1, v_id), (u0, v_id))
            # Reversed: (i_pts0[j], i_pts0[i], i_pts1[i], i_pts1[j]) -> (-tangent) x (+ez) = -outward (INWARD!)
            if smooth_sides:
                self.add_quad(i_pts0[j], i_pts0[i], i_pts1[i], i_pts1[j], col_i, uv, (in_vn0[j], in_vn0[i], in_vn1[i], in_vn1[j]))
            else:
                self.add_quad(i_pts0[j], i_pts0[i], i_pts1[i], i_pts1[j], col_i, uv)

        # Annular rim caps
        for i in range(n):
            j = (i + 1) % n
            col_r = vary_rgba(color_rim, mat_rim, seed_base + 900 + i * 11, panel_vary * 0.5)
            u0 = i / float(n)
            u1 = (i + 1) / float(n)
            uv = ((u0, v_id), (u1, v_id), (u1, v_id), (u0, v_id))
            if cap0:
                # Facing -ez: (o0[j], o0[i], i0[i], i0[j]) -> (-tangent) x (-rad) = -ez!
                self.add_quad(o_pts0[j], o_pts0[i], i_pts0[i], i_pts0[j], col_r, uv)
            if cap1:
                # Facing +ez: (o1[i], o1[j], i1[j], i1[i]) -> (+tangent) x (-rad) = +ez!
                self.add_quad(o_pts1[i], o_pts1[j], i_pts1[j], i_pts1[i], col_r, uv)

    def add_revolved_profile_segment(
        self,
        theta0_rad: float,
        theta1_rad: float,
        profile_pts: Sequence[Tuple[float, float]],
        seg_materials: Sequence[Tuple[Tuple[float, float, float], float]],
        v_id: float,
        seed_base: int,
        smooth_circ: bool = True,
        u0: float = 0.0,
        u1: float = 1.0,
        panel_vary: float = 0.035,
        cap_start: bool = False,
        cap_end: bool = False,
        cap_color: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        """
        Sweep a CCW 2D closed profile loop in (r, z) from theta0_rad to theta1_rad around +Z.
        Smooth circumferential normals within each profile edge; sharp creases across profile corners!
        """
        m = len(profile_pts)
        # Verify positive signed area in (r, z)
        area2 = 0.0
        for k in range(m):
            r0, z0 = profile_pts[k]
            r1, z1 = profile_pts[(k + 1) % m]
            area2 += r0 * z1 - r1 * z0
        assert area2 > 0.0, f"Profile loop must be CCW in (r,z), got signed area2={area2}"

        c0, s0 = math.cos(theta0_rad), math.sin(theta0_rad)
        c1, s1 = math.cos(theta1_rad), math.sin(theta1_rad)

        for k in range(m):
            r0, z0 = profile_pts[k]
            r1, z1 = profile_pts[(k + 1) % m]
            dr = r1 - r0
            dz = z1 - z0
            seg_len = math.hypot(dr, dz)
            if seg_len < 1e-6:
                continue
            nr = dz / seg_len
            nz = -dr / seg_len

            p00 = vec3(r0 * c0, r0 * s0, z0)
            p01 = vec3(r0 * c1, r0 * s1, z0)
            p11 = vec3(r1 * c1, r1 * s1, z1)
            p10 = vec3(r1 * c0, r1 * s0, z1)

            base_rgb, mat_tag = seg_materials[k]
            col = vary_rgba(base_rgb, mat_tag, seed_base + k * 29, panel_vary if mat_tag != MAT_EMISSIVE else 0.0)
            uv = ((u0, v_id), (u1, v_id), (u1, v_id), (u0, v_id))

            if smooth_circ:
                n_th0 = vec3(nr * c0, nr * s0, nz)
                n_th1 = vec3(nr * c1, nr * s1, nz)
                self.add_quad(p00, p01, p11, p10, col, uv, (n_th0, n_th1, n_th1, n_th0))
            else:
                self.add_quad(p00, p01, p11, p10, col, uv)

        # Optional radial caps (for rib rings / discrete raised armor collars)
        if cap_start or cap_end:
            rc = sum(p[0] for p in profile_pts) / m
            zc = sum(p[1] for p in profile_pts) / m
            cc = cap_color if cap_color is not None else vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, seed_base + 777, 0.02)
            if cap_start:
                pc = vec3(rc * c0, rc * s0, zc)
                # Facing -e_theta: e_r x e_z = -e_theta, and profile goes CCW in (r, z)
                # so (pc, p_k, p_{k+1}) has cross = +e_r x e_z = -e_theta!
                for k in range(m):
                    r0, z0 = profile_pts[k]
                    r1, z1 = profile_pts[(k + 1) % m]
                    self.add_tri(
                        pc,
                        vec3(r0 * c0, r0 * s0, z0),
                        vec3(r1 * c0, r1 * s0, z1),
                        cc,
                        ((0.5, v_id), (0.0, v_id), (1.0, v_id)),
                    )
            if cap_end:
                pc = vec3(rc * c1, rc * s1, zc)
                # Facing +e_theta: reverse (pc, p_{k+1}, p_k)
                for k in range(m):
                    r0, z0 = profile_pts[k]
                    r1, z1 = profile_pts[(k + 1) % m]
                    self.add_tri(
                        pc,
                        vec3(r1 * c1, r1 * s1, z1),
                        vec3(r0 * c1, r0 * s1, z0),
                        cc,
                        ((0.5, v_id), (1.0, v_id), (0.0, v_id)),
                    )

    def to_glb_bytes(self) -> Tuple[bytes, Dict]:
        """Serialize mesh into a strict glTF 2.0 binary (.glb) buffer and return (bytes, stats)."""
        pos_arr = np.asarray(self.positions, dtype=np.float32)
        nrm_arr = np.asarray(self.normals, dtype=np.float32)
        col_arr = np.asarray(self.colors, dtype=np.float32)
        uv_arr = np.asarray(self.uvs, dtype=np.float32)

        v_count = len(self.positions)
        i_count = len(self.indices)
        assert v_count > 0 and i_count > 0 and i_count % 3 == 0

        # Ensure exact unit normals and zero NaN/Inf
        assert np.all(np.isfinite(pos_arr)), f"{self.name}: non-finite POSITION"
        assert np.all(np.isfinite(nrm_arr)), f"{self.name}: non-finite NORMAL"
        assert np.all(np.isfinite(col_arr)), f"{self.name}: non-finite COLOR_0"
        assert np.all(np.isfinite(uv_arr)), f"{self.name}: non-finite TEXCOORD_0"

        n_lens = np.linalg.norm(nrm_arr, axis=1, keepdims=True)
        nrm_arr = nrm_arr / np.maximum(n_lens, 1e-8)

        if v_count <= 65535:
            idx_arr = np.asarray(self.indices, dtype=np.uint16)
            idx_comp_type = 5123  # UNSIGNED_SHORT
        else:
            idx_arr = np.asarray(self.indices, dtype=np.uint32)
            idx_comp_type = 5125  # UNSIGNED_INT

        pos_bytes = pos_arr.tobytes()
        nrm_bytes = nrm_arr.tobytes()
        col_bytes = col_arr.tobytes()
        uv_bytes = uv_arr.tobytes()
        idx_bytes = idx_arr.tobytes()

        def pad4(b: bytes, fill: bytes = b"\x00") -> bytes:
            rem = len(b) % 4
            return b if rem == 0 else b + fill * (4 - rem)

        chunks_bin: List[bytes] = []
        buffer_views = []
        offset = 0
        for raw, target in (
            (pos_bytes, 34962),
            (nrm_bytes, 34962),
            (col_bytes, 34962),
            (uv_bytes, 34962),
            (idx_bytes, 34963),
        ):
            buffer_views.append({
                "buffer": 0,
                "byteOffset": offset,
                "byteLength": len(raw),
                "target": target,
            })
            padded = pad4(raw, b"\x00")
            chunks_bin.append(padded)
            offset += len(padded)

        bin_blob = b"".join(chunks_bin)

        pos_min = [float(x) for x in pos_arr.min(axis=0)]
        pos_max = [float(x) for x in pos_arr.max(axis=0)]
        idx_min = [int(idx_arr.min())]
        idx_max = [int(idx_arr.max())]

        gltf = {
            "asset": {
                "version": "2.0",
                "generator": "Starfire H1 build_station_glbs.py",
            },
            "scene": 0,
            "scenes": [{"name": self.name, "nodes": [0]}],
            "nodes": [{"name": self.name, "mesh": 0}],
            "materials": [{
                "name": f"{self.name}_style_e_mat",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                    "metallicFactor": 0.25,
                    "roughnessFactor": 0.55,
                },
                "doubleSided": False,
            }],
            "meshes": [{
                "name": self.name,
                "primitives": [{
                    "mode": 4,
                    "material": 0,
                    "attributes": {
                        "POSITION": 0,
                        "NORMAL": 1,
                        "COLOR_0": 2,
                        "TEXCOORD_0": 3,
                    },
                    "indices": 4,
                }],
            }],
            "accessors": [
                {
                    "bufferView": 0,
                    "byteOffset": 0,
                    "componentType": 5126,
                    "count": v_count,
                    "type": "VEC3",
                    "min": pos_min,
                    "max": pos_max,
                },
                {
                    "bufferView": 1,
                    "byteOffset": 0,
                    "componentType": 5126,
                    "count": v_count,
                    "type": "VEC3",
                },
                {
                    "bufferView": 2,
                    "byteOffset": 0,
                    "componentType": 5126,
                    "count": v_count,
                    "type": "VEC4",
                },
                {
                    "bufferView": 3,
                    "byteOffset": 0,
                    "componentType": 5126,
                    "count": v_count,
                    "type": "VEC2",
                },
                {
                    "bufferView": 4,
                    "byteOffset": 0,
                    "componentType": idx_comp_type,
                    "count": i_count,
                    "type": "SCALAR",
                    "min": idx_min,
                    "max": idx_max,
                },
            ],
            "bufferViews": buffer_views,
            "buffers": [{"byteLength": len(bin_blob)}],
        }

        json_raw = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
        json_chunk = pad4(json_raw, b" ")
        bin_chunk = pad4(bin_blob, b"\x00")

        total_length = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
        header = struct.pack("<III", 0x46546C67, 2, total_length)
        chunk0_hdr = struct.pack("<II", len(json_chunk), 0x4E4F534A)
        chunk1_hdr = struct.pack("<II", len(bin_chunk), 0x004E4942)
        glb = header + chunk0_hdr + json_chunk + chunk1_hdr + bin_chunk

        stats = {
            "name": self.name,
            "vertex_count": v_count,
            "triangle_count": i_count // 3,
            "index_type": "UNSIGNED_SHORT" if idx_comp_type == 5123 else "UNSIGNED_INT",
            "byte_length": len(glb),
            "bounds": {"min": pos_min, "max": pos_max},
        }
        return glb, stats


# ---------------------------------------------------------------------------
# Polygon Loop Helpers (CCW in 2D)
# ---------------------------------------------------------------------------
def regular_polygon_loop(rx: float, ry: float, sides: int, phase_rad: float = 0.0) -> List[Tuple[float, float]]:
    return [
        (rx * math.cos(phase_rad + 2.0 * math.pi * i / sides), ry * math.sin(phase_rad + 2.0 * math.pi * i / sides))
        for i in range(sides)
    ]


def chamfered_rect_loop(hx: float, hy: float, bevel: float) -> List[Tuple[float, float]]:
    """CCW 8-vertex chamfered rectangle (flat edges aligned to X and Y)."""
    b = min(bevel, hx * 0.9, hy * 0.9)
    return [
        (hx, -hy + b),
        (hx, hy - b),
        (hx - b, hy),
        (-hx + b, hy),
        (-hx, hy - b),
        (-hx, -hy + b),
        (-hx + b, -hy),
        (hx - b, -hy),
    ]


# ---------------------------------------------------------------------------
# 1. habitat_ring_dynamic.glb
# ---------------------------------------------------------------------------
def build_habitat_ring_dynamic(spec: Dict) -> MeshBuilder:
    mb = MeshBuilder("habitat_ring_dynamic")
    ring_spec = spec["objects"]["habitat_ring_rotating"]
    r_in = float(ring_spec["inner_radius_m"])           # 108.0
    r_out = float(ring_spec["outer_radius_m"])          # 148.0
    z_half = float(ring_spec["axial_thickness_m"]) * 0.5  # 19.0
    spoke_angles = [float(a) for a in ring_spec["spoke_angles_deg_at_t0"]]  # [90, 210, 330]
    ochre_s = float(ring_spec["ochre_maintenance_sector"]["start_angle_deg_at_t0"])  # 44.0
    ochre_e = float(ring_spec["ochre_maintenance_sector"]["end_angle_deg_at_t0"])    # 78.0
    br_in = float(ring_spec["bearing_rotor_inner_radius_m"])   # 29.5
    br_out = float(ring_spec["bearing_rotor_outer_radius_m"])  # 38.0

    # Exact 72-segment angular grid hitting 44.0, 78.0, 90.0, 210.0, 330.0 cleanly
    angles_deg: List[float] = []
    # [0..40] step 5 -> 8 segs, then 40..44 -> 1 seg
    angles_deg.extend([float(a) for a in range(0, 45, 5)])  # 0,5,...,40
    angles_deg.append(ochre_s)                               # 44.0
    # [44..78] -> 7 even segments
    for k in range(1, 8):
        angles_deg.append(ochre_s + (ochre_e - ochre_s) * k / 7.0)
    # [78..90] -> 2 even segments (78, 84, 90)
    angles_deg.append(84.0)
    # [90..360] step 5 -> 54 segs (hits 90, 210, 330 exactly!)
    angles_deg.extend([float(a) for a in range(90, 365, 5)])
    assert len(angles_deg) == 73, f"Expected 72 segments (73 breakpoints), got {len(angles_deg) - 1}"

    # Main habitat ring beveled octagonal cross-section (CCW in (r, z))
    # Outer max = 146.4m (leaving room for 147.4m ribs & 148.0m ochre gantry ribs!)
    # Axial max = 18.2m (leaving room for 19.0m armor ribs!)
    main_profile = [
        (r_out - 3.2, -3.8),       # 0: outer mid-belly channel bottom-inner
        (r_out - 3.2, 3.8),        # 1: outer mid-belly channel top-inner (dark graphite channel)
        (r_out - 1.6, 5.2),        # 2: outer channel upper bevel
        (r_out - 1.6, 11.8),       # 3: outer upper ceramic rim flat
        (r_out - 7.4, z_half - 0.8),   # 4: outer-front 45deg ceramic chamfer (r=140.6, z=18.2)
        (r_in + 10.2, z_half - 0.8),   # 5: broad front ceramic face (r=118.2, z=18.2)
        (r_in + 6.4, 14.4),        # 6: inner-front step bevel
        (r_in + 6.4, 10.0),        # 7: inner-front recessed truss gallery wall
        (r_in + 0.6, 10.0),        # 8: inner-front lip shoulder (r=108.6)
        (r_in + 0.6, 5.0),         # 9: inner-rim upper ceramic band
        (r_in + 2.6, 3.4),         # 10: inner mid-belly window gallery upper bevel
        (r_in + 2.6, -3.4),        # 11: inner mid-belly window gallery flat (r=110.6)
        (r_in + 0.6, -5.0),        # 12: inner-rim lower bevel
        (r_in + 0.6, -10.0),       # 13: inner-aft lip shoulder
        (r_in + 6.4, -10.0),       # 14: inner-aft truss gallery floor
        (r_in + 6.4, -14.4),       # 15: inner-aft step bevel
        (r_in + 10.2, -(z_half - 0.8)),  # 16: broad aft ceramic face
        (r_out - 7.4, -(z_half - 0.8)),  # 17: outer-aft chamfer
        (r_out - 1.6, -11.8),      # 18: outer lower ceramic rim flat
        (r_out - 1.6, -5.2),       # 19: outer channel lower bevel
    ]

    normal_mats = [
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 0->1 outer recessed channel
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 1->2 channel bevel
        (RGB_CERAMIC, MAT_CERAMIC),         # 2->3 outer upper rim
        (RGB_CERAMIC, MAT_CERAMIC),         # 3->4 outer-front chamfer
        (RGB_CERAMIC, MAT_CERAMIC),         # 4->5 broad front face
        (RGB_CERAMIC, MAT_CERAMIC),         # 5->6 inner-front bevel
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 6->7 inner truss trough vertical
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 7->8 inner truss trough floor
        (RGB_CERAMIC, MAT_CERAMIC),         # 8->9 inner-rim upper lip
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 9->10 window gallery bevel
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 10->11 window gallery wall
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 11->12 window gallery lower bevel
        (RGB_CERAMIC, MAT_CERAMIC),         # 12->13 inner-rim lower lip
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 13->14 aft truss trough floor
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 14->15 aft truss trough vertical
        (RGB_CERAMIC, MAT_CERAMIC),         # 15->16 inner-aft bevel
        (RGB_CERAMIC, MAT_CERAMIC),         # 16->17 broad aft face
        (RGB_CERAMIC, MAT_CERAMIC),         # 17->18 outer-aft chamfer
        (RGB_CERAMIC, MAT_CERAMIC),         # 18->19 outer lower rim
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 19->0 channel lower bevel
    ]

    # Raised ochre-gold insulated maintenance cladding cross-section (44°–78°), proud by +0.8m!
    ochre_profile = [
        (r_out - 2.6, -3.5),
        (r_out - 2.6, 3.5),
        (r_out - 0.8, 5.0),
        (r_out - 0.8, 12.2),
        (r_out - 6.8, z_half - 0.2),
        (r_in + 9.8, z_half - 0.2),
        (r_in + 6.0, 14.8),
        (r_in + 6.0, 10.2),
        (r_in + 0.4, 10.2),
        (r_in + 0.4, 5.0),
        (r_in + 2.2, 3.4),
        (r_in + 2.2, -3.4),
        (r_in + 0.4, -5.0),
        (r_in + 0.4, -10.2),
        (r_in + 6.0, -10.2),
        (r_in + 6.0, -14.8),
        (r_in + 9.8, -(z_half - 0.2)),
        (r_out - 6.8, -(z_half - 0.2)),
        (r_out - 0.8, -12.2),
        (r_out - 0.8, -5.0),
    ]

    ochre_mats = [
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 0->1 outer channel
        (RGB_OCHRE_DEEP, MAT_OCHRE),        # 1->2
        (RGB_OCHRE, MAT_OCHRE),             # 2->3
        (RGB_OCHRE, MAT_OCHRE),             # 3->4
        (RGB_OCHRE, MAT_OCHRE),             # 4->5 broad ochre front face
        (RGB_OCHRE_DEEP, MAT_OCHRE),        # 5->6
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 6->7
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 7->8
        (RGB_OCHRE_DEEP, MAT_OCHRE),        # 8->9
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 9->10
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 10->11
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 11->12
        (RGB_OCHRE_DEEP, MAT_OCHRE),        # 12->13
        (RGB_GRAPHITE, MAT_GRAPHITE),       # 13->14
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),  # 14->15
        (RGB_OCHRE_DEEP, MAT_OCHRE),        # 15->16
        (RGB_OCHRE, MAT_OCHRE),             # 16->17 broad ochre aft face
        (RGB_OCHRE, MAT_OCHRE),             # 17->18
        (RGB_OCHRE, MAT_OCHRE),             # 18->19
        (RGB_OCHRE_DEEP, MAT_OCHRE),        # 19->0
    ]

    # Raised ceramic armor hull rib ring profile (reaches exact r_out=148.0, z=±19.0, r_in=108.0!)
    rib_profile = [
        (r_out, -12.0),
        (r_out, 12.0),
        (r_out - 6.8, z_half),
        (r_in + 9.8, z_half),
        (r_in + 5.8, 15.0),
        (r_in + 5.8, 10.6),
        (r_in, 10.6),
        (r_in, -10.6),
        (r_in + 5.8, -10.6),
        (r_in + 5.8, -15.0),
        (r_in + 9.8, -z_half),
        (r_out - 6.8, -z_half),
    ]
    # Crisp ceramic armor cap ribs with dark graphite inner/groove flanks (avoids heavy zebra striping!)
    rib_mats_normal = [
        (RGB_CERAMIC, MAT_CERAMIC),          # 0->1 outer rim ceramic armor rib
        (RGB_CERAMIC, MAT_CERAMIC),          # 1->2 outer-front chamfer
        (RGB_CERAMIC, MAT_CERAMIC),          # 2->3 broad front ceramic rib cap
        (RGB_GRAPHITE, MAT_GRAPHITE),        # 3->4 inner-front bevel
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),   # 4->5 inner truss trough
        (RGB_GRAPHITE, MAT_GRAPHITE),        # 5->6
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),  # 6->7 inner rim structural ring
        (RGB_GRAPHITE, MAT_GRAPHITE),        # 7->8
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),   # 8->9
        (RGB_GRAPHITE, MAT_GRAPHITE),        # 9->10
        (RGB_CERAMIC, MAT_CERAMIC),          # 10->11 broad aft ceramic rib cap
        (RGB_CERAMIC, MAT_CERAMIC),          # 11->0 outer-aft chamfer
    ]
    # Major 30-deg structural bulkhead rings have darker graphite armored collars for rhythm (matching concept_art_hero.png)
    rib_mats_major = [
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
    ]

    rib_mats_ochre = [
        (RGB_OCHRE_DEEP, MAT_OCHRE),
        (RGB_OCHRE_DEEP, MAT_OCHRE),
        (RGB_OCHRE_DEEP, MAT_OCHRE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_OCHRE_DEEP, MAT_OCHRE),
        (RGB_OCHRE_DEEP, MAT_OCHRE),
    ]

    # Sweep all 72 circumferential segments
    for idx in range(len(angles_deg) - 1):
        a0 = angles_deg[idx]
        a1 = angles_deg[idx + 1]
        amid = 0.5 * (a0 + a1)
        is_ochre = (amid > ochre_s) and (amid < ochre_e)
        v_id = 1.0 if is_ochre else 0.0
        th0 = math.radians(a0)
        th1 = math.radians(a1)
        u0 = a0 / 360.0
        u1 = a1 / 360.0

        # Group every two ~5-deg segments into a 10-deg hull bay for cohesive panel tinting
        bay_seed = int(amid // 10.0) * 101 + (7000 if is_ochre else 100)

        if is_ochre:
            # Alternate subtle honey-ochre and bronze-ochre bay tone
            local_mats = list(ochre_mats)
            if idx % 2 == 1:
                local_mats[4] = (RGB_OCHRE_DEEP, MAT_OCHRE)
                local_mats[16] = (RGB_OCHRE_DEEP, MAT_OCHRE)
            mb.add_revolved_profile_segment(
                th0, th1, ochre_profile, local_mats, v_id=1.0, seed_base=bay_seed,
                smooth_circ=True, u0=u0, u1=u1, panel_vary=0.030,
                cap_start=(abs(a0 - ochre_s) < 1e-4),
                cap_end=(abs(a1 - ochre_e) < 1e-4),
                cap_color=vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, bay_seed + 3, 0.015),
            )
        else:
            mb.add_revolved_profile_segment(
                th0, th1, main_profile, normal_mats, v_id=0.0, seed_base=bay_seed,
                smooth_circ=True, u0=u0, u1=u1, panel_vary=0.036,
            )

        # Exposed circumferential dark-graphite inner ring truss (matching concept_art_hero.png!)
        # Runs cleanly inside the stepped inner-front & inner-aft trough (r=109.2..113.8, z=±10.6..±14.2)
        truss_col = vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, idx * 41 + 9, 0.025)
        for z_sign in (1.0, -1.0):
            z_lo = z_sign * 10.7
            z_hi = z_sign * 14.0
            r_lo = r_in + 1.4   # 109.4
            r_hi = r_in + 5.6   # 113.6
            c0_t, s0_t = math.cos(th0), math.sin(th0)
            c1_t, s1_t = math.cos(th1), math.sin(th1)
            p_in0 = vec3(r_lo * c0_t, r_lo * s0_t, z_lo)
            p_in1 = vec3(r_lo * c1_t, r_lo * s1_t, z_lo)
            p_out0 = vec3(r_hi * c0_t, r_hi * s0_t, z_hi)
            p_out1 = vec3(r_hi * c1_t, r_hi * s1_t, z_hi)
            # Outer rail chord + diagonal truss zig-zag strut + radial rib post
            mb.add_strut(p_in0, p_in1, 0.65, 0.65, truss_col, v_id, vec3(0, 0, z_sign))
            if idx % 2 == 0:
                mb.add_strut(p_in0, p_out1, 0.55, 0.55, truss_col, v_id, vec3(0, 0, z_sign))
            else:
                mb.add_strut(p_out0, p_in1, 0.55, 0.55, truss_col, v_id, vec3(0, 0, z_sign))
            mb.add_strut(p_in0, p_out0, 0.60, 0.60, truss_col, v_id, vec3(0, 0, z_sign))

    # Raised ceramic/graphite armor hull rib rings every 10 degrees!
    rib_angles = [float(a) for a in range(0, 360, 10)]
    # Add exact boundary collar ribs at ochre sector edges 44° and 78°
    for extra in (ochre_s, ochre_e):
        if all(abs(extra - a) > 1.5 for a in rib_angles):
            rib_angles.append(extra)
    rib_angles.sort()

    for r_idx, a_deg in enumerate(rib_angles):
        is_ochre_rib = (a_deg >= ochre_s - 0.5) and (a_deg <= ochre_e + 0.5)
        is_boundary = (abs(a_deg - ochre_s) < 0.6) or (abs(a_deg - ochre_e) < 0.6)
        is_major = (int(round(a_deg)) % 30 == 0) and not is_ochre_rib
        v_id = 1.0 if is_ochre_rib else 0.0
        half_span = 0.52 if (is_major or is_boundary) else 0.36
        th0 = math.radians(a_deg - half_span)
        th1 = math.radians(a_deg + half_span)
        if is_boundary or is_major:
            mats = rib_mats_major
        elif is_ochre_rib:
            mats = rib_mats_ochre
        else:
            mats = rib_mats_normal
        cap_c = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, r_idx * 19 + 5, 0.02)
        mb.add_revolved_profile_segment(
            th0, th1, rib_profile, mats, v_id=v_id, seed_base=r_idx * 53 + 2000,
            smooth_circ=False, u0=a_deg / 360.0, u1=(a_deg + 1.0) / 360.0,
            panel_vary=0.022, cap_start=True, cap_end=True, cap_color=cap_c,
        )

    # Asymmetric external dark-graphite maintenance gantry ribs on trailing half of ochre sector (61°–78°)!
    # Makes orientation & rotation polarity unmistakable even at hero distance.
    gantry_arch_angles = [62.0, 68.0, 74.0]
    gantry_profile = [
        (r_out, -11.4),
        (r_out, 11.4),
        (r_out - 6.0, z_half),
        (r_in + 12.2, z_half),
        (r_in + 12.2, z_half - 1.4),
        (r_out - 6.8, z_half - 1.4),
        (r_out - 1.8, 10.6),
        (r_out - 1.8, -10.6),
        (r_out - 6.8, -(z_half - 1.4)),
        (r_in + 12.2, -(z_half - 1.4)),
        (r_in + 12.2, -z_half),
        (r_out - 6.0, -z_half),
    ]
    gantry_mats = [(RGB_GRAPHITE_DARK, MAT_GRAPHITE)] * len(gantry_profile)
    gantry_mats[0] = (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE)
    gantry_mats[2] = (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE)
    for g_idx, ga in enumerate(gantry_arch_angles):
        th0 = math.radians(ga - 0.65)
        th1 = math.radians(ga + 0.65)
        mb.add_revolved_profile_segment(
            th0, th1, gantry_profile, gantry_mats, v_id=1.0, seed_base=8500 + g_idx * 31,
            smooth_circ=False, u0=ga / 360.0, u1=(ga + 2.0) / 360.0,
            panel_vary=0.02, cap_start=True, cap_end=True,
            cap_color=vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 8600 + g_idx, 0.02),
        )

    # Longitudinal external service rail beams & manipulator crane housing on 61°–76.5° (v = 1.0)
    rail_steps = [61.5, 66.5, 71.5, 76.5]
    rail_col = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 8701, 0.015)
    for k in range(len(rail_steps) - 1):
        t0 = math.radians(rail_steps[k])
        t1 = math.radians(rail_steps[k + 1])
        for rr, zz in ((r_out - 0.55, 10.2), (r_out - 0.55, -10.2), (r_out - 6.4, 18.6)):
            p0 = vec3(rr * math.cos(t0), rr * math.sin(t0), zz)
            p1 = vec3(rr * math.cos(t1), rr * math.sin(t1), zz)
            mb.add_strut(p0, p1, 1.1, 1.1, rail_col, v_id=1.0, up_hint=vec3(0, 0, 1))

    # Service manipulator gantry carriage box on front face at 71° (asymmetric!)
    th_crane = math.radians(71.0)
    e_r_c = vec3(math.cos(th_crane), math.sin(th_crane), 0.0)
    e_t_c = vec3(-math.sin(th_crane), math.cos(th_crane), 0.0)
    e_z_c = vec3(0.0, 0.0, 1.0)
    mb.add_box_local(
        e_r_c * 134.5 + e_z_c * 18.2, e_r_c, e_t_c, e_z_c,
        3.8, 5.2, 0.78, vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 8810, 0.02), v_id=1.0,
    )
    # Warm amber service strip accents on ochre maintenance sector (v = 1.0, a = 0.95)
    amber_col = (RGB_EMISSIVE[0], RGB_EMISSIVE[1], RGB_EMISSIVE[2], MAT_EMISSIVE)
    for strip_ang in (47.5, 75.0):
        th_s = math.radians(strip_ang)
        er = vec3(math.cos(th_s), math.sin(th_s), 0.0)
        et = vec3(-math.sin(th_s), math.cos(th_s), 0.0)
        ez = vec3(0.0, 0.0, 1.0)
        # Front face subtle amber service strip
        mb.add_box_local(er * 130.0 + ez * 18.88, er, et, ez, 5.6, 0.55, 0.16, amber_col, v_id=1.0)
        # Outer rim service marker
        mb.add_box_local(er * (r_out - 0.65) + ez * 8.2, er, et, ez, 0.24, 1.3, 0.50, amber_col, v_id=1.0)

    # Sparse tasteful porthole windows (dark recessed frame + warm cabin emissive pane)
    frame_col = (RGB_GRAPHITE_DARK[0] * 0.65, RGB_GRAPHITE_DARK[1] * 0.65, RGB_GRAPHITE_DARK[2] * 0.65, MAT_GRAPHITE)
    for bay in range(36):
        bay_mid = bay * 10.0 + 5.0
        # Keep spokes & ochre sector cleanly distinct
        if any(abs(((bay_mid - sa + 180.0) % 360.0) - 180.0) < 5.5 for sa in spoke_angles):
            continue
        is_ochre_bay = (bay_mid > ochre_s) and (bay_mid < ochre_e)
        v_id = 1.0 if is_ochre_bay else 0.0

        # Inner habitat gallery portholes (~50% of bays, organic 2-3 window clusters)
        h_inner = hash01(bay * 73 + 11)
        if h_inner < 0.52 and not is_ochre_bay:
            n_wins = 2 if h_inner < 0.28 else 3
            for w in range(n_wins):
                ang = bay * 10.0 + 2.6 + w * 2.35
                th = math.radians(ang)
                er = vec3(math.cos(th), math.sin(th), 0.0)
                et = vec3(-math.sin(th), math.cos(th), 0.0)
                ez = vec3(0.0, 0.0, 1.0)
                z_off = (hash01(bay * 31 + w * 13) - 0.5) * 3.0
                pos_w = er * (r_in + 2.45) + ez * z_off
                # Frame box slightly recessed on inner gallery wall (facing inward -er)
                mb.add_box_local(pos_w, er, et, ez, 0.25, 1.05, 0.72, frame_col, v_id)
                # Warm porthole glass facing inward (-er)
                if hash01(bay * 59 + w * 19) < 0.78:
                    p_em = er * (r_in + 2.18) + ez * z_off
                    mb.add_box_local(p_em, er, et, ez, 0.08, 0.72, 0.44, amber_col, v_id)

        # Very sparse outer beveled observation portholes (~22% of bays)
        h_outer = hash01(bay * 113 + 29)
        if h_outer < 0.24 and not is_ochre_bay:
            ang = bay * 10.0 + 4.8
            th = math.radians(ang)
            er = vec3(math.cos(th), math.sin(th), 0.0)
            et = vec3(-math.sin(th), math.cos(th), 0.0)
            ez = vec3(0.0, 0.0, 1.0)
            # Outer front beveled chamfer observation slit (r~143.5, z~15.0)
            pos_f = er * (r_out - 4.5) + ez * 15.1
            n_ch = normalize(er * 0.707 + ez * 0.707)
            t_ch = normalize(ez * 0.707 - er * 0.707)
            mb.add_box_local(pos_f, n_ch, et, t_ch, 0.35, 1.55, 0.65, frame_col, v_id)
            mb.add_box_local(pos_f + n_ch * 0.32, n_ch, et, t_ch, 0.10, 1.15, 0.36, amber_col, v_id)

    # -----------------------------------------------------------------------
    # Three Open 3D Lattice Truss Spokes at 90°, 210°, 330° (r = 36..110 m)
    # -----------------------------------------------------------------------
    r_spoke_start = br_out - 1.5   # 36.5 m (seats cleanly into bearing raceway r=38)
    r_spoke_end = r_in + 1.8       # 109.8 m (seats cleanly into ring inner wall r=108)
    cage_half_t = 5.4
    cage_half_z = 5.4
    bay_stations = np.linspace(38.0, 108.0, 8)  # 7 open lattice bays (10m each!)

    for s_idx, ang_deg in enumerate(spoke_angles):
        th = math.radians(ang_deg)
        er = vec3(math.cos(th), math.sin(th), 0.0)
        et = vec3(-math.sin(th), math.cos(th), 0.0)
        ez = vec3(0.0, 0.0, 1.0)

        chord_col = vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 3000 + s_idx * 17, 0.025)
        brace_col = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 3100 + s_idx * 23, 0.025)

        # 4 main longitudinal graphite corner chords
        corners = [
            (cage_half_t, cage_half_z),
            (-cage_half_t, cage_half_z),
            (-cage_half_t, -cage_half_z),
            (cage_half_t, -cage_half_z),
        ]
        for ct, cz in corners:
            p_a = er * r_spoke_start + et * ct + ez * cz
            p_b = er * r_spoke_end + et * ct + ez * cz
            mb.add_strut(p_a, p_b, 0.95, 0.95, chord_col, v_id=0.0, up_hint=ez)

        # Transverse square batten frames & crisp diagonal X-bracing on all 4 faces!
        for b_idx in range(len(bay_stations)):
            rb = float(bay_stations[b_idx])
            ring_pts = [er * rb + et * ct + ez * cz for (ct, cz) in corners]
            for f in range(4):
                mb.add_strut(ring_pts[f], ring_pts[(f + 1) % 4], 0.65, 0.65, chord_col, v_id=0.0, up_hint=er)

            if b_idx < len(bay_stations) - 1:
                rb2 = float(bay_stations[b_idx + 1])
                ring_pts2 = [er * rb2 + et * ct + ez * cz for (ct, cz) in corners]
                for f in range(4):
                    fn = (f + 1) % 4
                    # Full X-bracing on every open face!
                    mb.add_strut(ring_pts[f], ring_pts2[fn], 0.52, 0.52, brace_col, v_id=0.0, up_hint=er)
                    mb.add_strut(ring_pts[fn], ring_pts2[f], 0.52, 0.52, brace_col, v_id=0.0, up_hint=er)

        # Slim central pressurized bone-white ceramic transfer tube (r=2.3m -> wide clear gaps!)
        tube_loop = regular_polygon_loop(2.3, 2.3, 8, math.pi / 8.0)
        mb.add_lofted_loop(
            vec3(0, 0, 0), et, ez, er, r_spoke_start, r_spoke_end,
            tube_loop, tube_loop, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0,
            cap0=False, cap1=False, smooth_sides=False, seed_base=3400 + s_idx * 41, panel_vary=0.03,
        )
        # Expansion collar rings along central transfer tube
        collar_loop = regular_polygon_loop(2.85, 2.85, 8, math.pi / 8.0)
        for b_idx in range(1, len(bay_stations) - 1):
            rb = float(bay_stations[b_idx])
            mb.add_lofted_loop(
                vec3(0, 0, 0), et, ez, er, rb - 0.7, rb + 0.7,
                collar_loop, collar_loop, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, v_id=0.0,
                cap0=True, cap1=True, seed_base=3600 + s_idx * 100 + b_idx, panel_vary=0.02,
            )

        # Reinforced triangular root gussets & mounting saddles at bearing (r=36..45m)
        saddle_in = chamfered_rect_loop(8.2, 8.8, 2.4)
        saddle_out = chamfered_rect_loop(6.2, 6.2, 1.8)
        mb.add_lofted_loop(
            vec3(0, 0, 0), et, ez, er, 36.2, 41.2,
            saddle_in, saddle_out, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0,
            cap0=True, cap1=True, seed_base=3800 + s_idx * 31,
        )
        # Diagonal triangular gusset struts bracing bearing root
        for st_sign in (-1.0, 1.0):
            for sz_sign in (-1.0, 1.0):
                p_root = er * 37.2 + et * (st_sign * 9.5) + ez * (sz_sign * 9.8)
                p_join = er * 48.0 + et * (st_sign * cage_half_t) + ez * (sz_sign * cage_half_z)
                mb.add_strut(p_root, p_join, 0.85, 0.85, chord_col, v_id=0.0, up_hint=er)

        # Reinforced flared airlock collar & gussets at habitat ring junction (r=102..110.5m)
        ring_collar_inner = chamfered_rect_loop(6.4, 6.4, 1.8)
        ring_collar_outer = chamfered_rect_loop(9.2, 9.6, 2.6)
        mb.add_lofted_loop(
            vec3(0, 0, 0), et, ez, er, 104.2, 110.4,
            ring_collar_inner, ring_collar_outer, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0,
            cap0=True, cap1=True, seed_base=3900 + s_idx * 37,
        )
        for st_sign in (-1.0, 1.0):
            for sz_sign in (-1.0, 1.0):
                p_join = er * 98.0 + et * (st_sign * cage_half_t) + ez * (sz_sign * cage_half_z)
                p_ring = er * 108.8 + et * (st_sign * 10.6) + ez * (sz_sign * 9.4)
                mb.add_strut(p_join, p_ring, 0.85, 0.85, chord_col, v_id=0.0, up_hint=er)

    # -----------------------------------------------------------------------
    # Rotating Outer Bearing Raceway (r = 29.5 .. 38.0 m, z ∈ [-20.0, +20.0])
    # Exact 3.5m radial clearance from stationary stator (r = 26.0m)!
    # -----------------------------------------------------------------------
    br_segs = 36
    br_profile = [
        (br_out, -13.5),          # outer casing lower
        (br_out, -4.2),           # outer slip-ring groove lower lip
        (br_out - 2.6, -3.2),     # recessed graphite slip-ring trench
        (br_out - 2.6, 3.2),
        (br_out, 4.2),            # outer slip-ring groove upper lip
        (br_out, 13.5),           # outer casing upper
        (br_out - 2.2, 17.5),     # ceramic chamfer
        (br_out - 1.2, 17.5),     # front graphite retaining flange step
        (br_out - 1.2, 20.0),     # front flange outer rim (z=+20.0)
        (br_in + 1.0, 20.0),      # front flange face
        (br_in, 18.8),            # inner raceway front bevel (r=29.5)
        (br_in, -18.8),           # precision inner raceway bore (r=29.5!)
        (br_in + 1.0, -20.0),     # aft flange inner bevel
        (br_out - 1.2, -20.0),    # aft flange outer rim (z=-20.0)
        (br_out - 1.2, -17.5),
        (br_out - 2.2, -17.5),
    ]
    br_mats = [
        (RGB_CERAMIC, MAT_CERAMIC),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_CERAMIC, MAT_CERAMIC),
        (RGB_CERAMIC, MAT_CERAMIC),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_CERAMIC, MAT_CERAMIC),
    ]
    for k in range(br_segs):
        t0 = 2.0 * math.pi * k / br_segs
        t1 = 2.0 * math.pi * (k + 1) / br_segs
        mb.add_revolved_profile_segment(
            t0, t1, br_profile, br_mats, v_id=0.0, seed_base=5000 + k * 19,
            smooth_circ=True, u0=k / float(br_segs), u1=(k + 1) / float(br_segs), panel_vary=0.025,
        )

    # 12 radial structural stiffening ribs around rotating bearing collar
    for k in range(12):
        th = math.radians(k * 30.0)
        er = vec3(math.cos(th), math.sin(th), 0.0)
        et = vec3(-math.sin(th), math.cos(th), 0.0)
        ez = vec3(0.0, 0.0, 1.0)
        mb.add_box_local(
            er * (br_out - 0.8), er, et, ez,
            1.1, 0.9, 17.0, vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 5400 + k, 0.02), v_id=0.0,
        )

    return mb


# ---------------------------------------------------------------------------
# 2. cargo_shuttle_01.glb
# ---------------------------------------------------------------------------
def build_cargo_shuttle_01(spec: Dict) -> MeshBuilder:
    """
    Original hard-sci-fi orbital freight shuttle:
      - Nose pointing -Z, length 44m (z ∈ [-22.0, +22.0]), width 18m (x ∈ [-9, +9]), height 13m (y ∈ [-6.5, +6.5])
      - Fits cleanly inside r = 14.5m hollow docking mouth (max XY radius <= 10.6m)
    """
    mb = MeshBuilder("cargo_shuttle_01")
    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    O = vec3(0, 0, 0)
    amber = (RGB_EMISSIVE[0], RGB_EMISSIVE[1], RGB_EMISSIVE[2], MAT_EMISSIVE)

    # 1. Forward Docking Ring & Probe Collar (z = -22.0 .. -20.0)
    dock_out0 = regular_polygon_loop(2.7, 2.7, 8, math.pi / 8.0)
    dock_out1 = regular_polygon_loop(3.2, 3.2, 8, math.pi / 8.0)
    dock_in = regular_polygon_loop(1.9, 1.9, 8, math.pi / 8.0)
    mb.add_hollow_loft(
        O, ex, ey, ez, -22.0, -20.0, dock_out0, dock_out1, dock_in, dock_in,
        RGB_GRAPHITE, MAT_GRAPHITE, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE,
        v_id=0.0, cap0=True, cap1=False, seed_base=100,
    )
    # Recessed forward docking hatch bulkhead at z = -20.4
    mb.add_lofted_loop(
        O, ex, ey, ez, -20.6, -20.0, dock_in, dock_in, RGB_GRAPHITE_DARK, MAT_GRAPHITE,
        v_id=0.0, cap0=True, cap1=False, seed_base=120,
    )
    # 4 tiny docking alignment guide lamps on nose ring (z_min = -22.00 exact!)
    for ang_deg in (45, 135, 225, 315):
        th = math.radians(ang_deg)
        p = vec3(2.45 * math.cos(th), 2.45 * math.sin(th), -21.92)
        mb.add_box_local(p, ex, ey, ez, 0.20, 0.20, 0.08, amber, v_id=0.0)

    # 2. Faceted Bone-White Ceramic Command Nose & Flight Deck (z = -20.2 .. -10.0)
    nose_s0 = chamfered_rect_loop(3.1, 2.7, 1.0)
    nose_s1 = chamfered_rect_loop(4.1, 3.4, 1.3)
    nose_s2 = chamfered_rect_loop(4.8, 4.1, 1.5)
    nose_s3 = chamfered_rect_loop(5.0, 4.3, 1.5)

    # Forward nose cone (ceramic)
    mb.add_lofted_loop(O, ex, ey, ez, -20.2, -18.2, nose_s0, nose_s1, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=True, cap1=False, seed_base=200)
    # Distinct ochre-gold forward hazard/docking identification band (z = -18.2 .. -16.8)
    ochre_s1 = chamfered_rect_loop(4.25, 3.55, 1.35)
    ochre_s2 = chamfered_rect_loop(4.55, 3.82, 1.42)
    mb.add_lofted_loop(O, ex, ey, ez, -18.2, -16.8, ochre_s1, ochre_s2, RGB_OCHRE, MAT_OCHRE, v_id=1.0, cap0=True, cap1=True, seed_base=240)
    # Main armored cockpit module (z = -16.8 .. -10.2)
    mb.add_lofted_loop(O, ex, ey, ez, -16.8, -12.2, nose_s1, nose_s2, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=False, seed_base=280)
    mb.add_lofted_loop(O, ex, ey, ez, -12.2, -10.2, nose_s2, nose_s3, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=True, seed_base=320,
                       cap_color_override=vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 325, 0.02))

    # Raised dorsal cockpit brow & recessed dark bridge visor slit with subtle warm instrument glow
    brow_f = chamfered_rect_loop(2.6, 1.1, 0.6)
    brow_b = chamfered_rect_loop(3.1, 1.35, 0.7)
    mb.add_lofted_loop(vec3(0.0, 3.5, 0.0), ex, ey, ez, -16.4, -12.2, brow_f, brow_b, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=True, cap1=True, seed_base=360)
    # Recessed visor slit & tiny warm bridge lights
    mb.add_box_local(vec3(0.0, 3.65, -16.45), ex, ey, ez, 1.9, 0.42, 0.25, vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 370, 0.01), v_id=0.0)
    for vx in (-0.95, 0.0, 0.95):
        mb.add_box_local(vec3(vx, 3.65, -16.65), ex, ey, ez, 0.32, 0.16, 0.08, amber, v_id=0.0)

    # Forward RCS attitude vernier pods (port/starboard on nose cheeks)
    for sx in (-1.0, 1.0):
        mb.add_box_local(vec3(sx * 4.85, 0.0, -14.2), ex, ey, ez, 0.55, 1.1, 1.4, vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 390 + int(sx), 0.02), v_id=0.0)

    # 3. Exposed Dark Graphite Central Truss Spine (z = -11.0 .. +13.8)
    sp_hx, sp_hy = 2.05, 2.25
    spine_z = [-10.5, -5.5, -0.5, 4.5, 9.5, 13.8]
    sp_col = vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 410, 0.025)
    sp_brace = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 420, 0.02)
    sp_corners = [(sp_hx, sp_hy), (-sp_hx, sp_hy), (-sp_hx, -sp_hy), (sp_hx, -sp_hy)]

    for cx, cy in sp_corners:
        mb.add_strut(vec3(cx, cy, spine_z[0]), vec3(cx, cy, spine_z[-1]), 0.42, 0.42, sp_col, v_id=0.5, up_hint=ey)
    for k in range(len(spine_z)):
        zk = spine_z[k]
        pts = [vec3(cx, cy, zk) for (cx, cy) in sp_corners]
        for f in range(4):
            mb.add_strut(pts[f], pts[(f + 1) % 4], 0.34, 0.34, sp_col, v_id=0.5, up_hint=ez)
        if k < len(spine_z) - 1:
            zk2 = spine_z[k + 1]
            pts2 = [vec3(cx, cy, zk2) for (cx, cy) in sp_corners]
            for f in range(4):
                fn = (f + 1) % 4
                mb.add_strut(pts[f], pts2[fn], 0.28, 0.28, sp_brace, v_id=0.5, up_hint=ez)
                mb.add_strut(pts[fn], pts2[f], 0.28, 0.28, sp_brace, v_id=0.5, up_hint=ez)

    # Slender pressurized ceramic core tube inside central truss spine
    core_loop = regular_polygon_loop(1.25, 1.25, 8, math.pi / 8.0)
    mb.add_lofted_loop(O, ex, ey, ez, -10.5, 13.8, core_loop, core_loop, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=False, seed_base=460)

    # Dorsal communications spine & radiator blade (y_max <= 6.50 exact!)
    mb.add_box_local(vec3(0.0, 4.05, 1.0), ex, ey, ez, 0.26, 1.85, 6.2, vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 480, 0.02), v_id=0.5)
    mb.add_box_local(vec3(0.0, 6.02, 0.5), ex, ey, ez, 0.45, 0.30, 4.5, vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 485, 0.02), v_id=0.0)
    mb.add_box_local(vec3(0.0, 6.38, -3.2), ex, ey, ez, 0.16, 0.12, 0.35, amber, v_id=0.0)

    # 4. Twin Lateral Beveled Pressurized Cargo Canisters (x = ±5.8m, z = -9.5 .. +12.5m)
    # Outer edge: 5.8 + 3.2 = 9.0m -> exact 18.0m shuttle width!
    can_body = chamfered_rect_loop(3.08, 4.30, 1.25)
    can_end = chamfered_rect_loop(2.70, 3.80, 1.15)
    can_ochre = chamfered_rect_loop(3.20, 4.42, 1.28)  # reaches exact x = ±9.00m!
    can_z_bays = [-8.4, -3.2, 1.8, 6.8, 11.4]

    for side_idx, sx in enumerate((-1.0, 1.0)):
        c_org = vec3(sx * 5.8, -0.35, 0.0)
        # Forward & aft recessed graphite bulkhead end-caps
        mb.add_lofted_loop(c_org, ex, ey, ez, -9.5, -8.4, can_end, can_body, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.5, cap0=True, cap1=False, seed_base=600 + side_idx * 100)
        mb.add_lofted_loop(c_org, ex, ey, ez, 11.4, 12.5, can_body, can_end, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.5, cap0=False, cap1=True, seed_base=620 + side_idx * 100)

        # 4 bone-white ceramic modular hull bays
        for bk in range(len(can_z_bays) - 1):
            mb.add_lofted_loop(
                c_org, ex, ey, ez, can_z_bays[bk], can_z_bays[bk + 1],
                can_body, can_body, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0,
                cap0=False, cap1=False, seed_base=640 + side_idx * 100 + bk * 17, panel_vary=0.036,
            )

        # Sculpted longitudinal ceramic armor spine & graphite tie-down rail on outer canister flank
        mb.add_box_local(
            vec3(sx * 8.90, -0.35, 1.5), ex, ey, ez,
            0.09, 0.65, 9.5, vary_rgba(RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, 695 + side_idx, 0.02), v_id=0.5,
        )

        # 3 ochre-gold cargo tie-down collars (#c99235) with clamping latches
        for tk, zt in enumerate((-5.2, 1.5, 8.2)):
            mb.add_lofted_loop(
                c_org, ex, ey, ez, zt - 0.72, zt + 0.72,
                can_ochre, can_ochre, RGB_OCHRE, MAT_OCHRE, v_id=1.0,
                cap0=True, cap1=True, seed_base=720 + side_idx * 50 + tk * 13, panel_vary=0.025,
            )
            # Heavy graphite cradle clamping beam tying canister to central truss spine
            mb.add_strut(
                vec3(sx * 2.0, -0.35, zt), vec3(sx * 3.1, -0.35, zt),
                1.4, 2.8, vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 760 + tk, 0.02), v_id=0.5, up_hint=ey,
            )

        # Subtle navigation / docking alignment beacon on outer flank of each canister (|x| <= 9.00 exact!)
        mb.add_box_local(vec3(sx * 8.91, 0.35, -7.8), ex, ey, ez, 0.08, 0.26, 0.52, amber, v_id=0.0)

    # 5. Rear Propulsion Module (z = +13.0 .. +22.0m)
    prop_f = chamfered_rect_loop(5.2, 4.3, 1.5)
    prop_m = chamfered_rect_loop(5.8, 4.7, 1.7)
    prop_r = chamfered_rect_loop(5.1, 4.1, 1.6)
    mb.add_lofted_loop(O, ex, ey, ez, 13.0, 14.5, prop_f, prop_m, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.5, cap0=True, cap1=False, seed_base=800)
    mb.add_lofted_loop(O, ex, ey, ez, 14.5, 17.8, prop_m, prop_m, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=False, seed_base=830)
    mb.add_lofted_loop(O, ex, ey, ez, 17.8, 19.0, prop_m, prop_r, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.5, cap0=False, cap1=True, seed_base=860)

    # 3 Recessed Graphite Main Drive Bell Nozzles (z = +18.6 .. +22.0m)
    nozzle_centers = [(-2.65, -1.05), (2.65, -1.05), (0.0, 1.95)]
    for n_idx, (nx, ny) in enumerate(nozzle_centers):
        n_org = vec3(nx, ny, 0.0)
        n_out0 = regular_polygon_loop(1.15, 1.15, 12)
        n_out1 = regular_polygon_loop(1.85, 1.85, 12)
        n_in0 = regular_polygon_loop(0.88, 0.88, 12)
        n_in1 = regular_polygon_loop(1.58, 1.58, 12)
        mb.add_hollow_loft(
            n_org, ex, ey, ez, 18.6, 22.0,
            n_out0, n_out1, n_in0, n_in1,
            RGB_GRAPHITE, MAT_GRAPHITE, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE,
            v_id=0.5, cap0=False, cap1=True, smooth_sides=True, seed_base=900 + n_idx * 41,
        )
        # Recessed throat bulkhead
        mb.add_lofted_loop(
            n_org, ex, ey, ez, 18.6, 19.0, n_in0, n_in0,
            RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.5, cap0=False, cap1=True, seed_base=950 + n_idx,
        )

    # 4 Corner Cold-Gas RCS Thruster Pods (staying cleanly within x ∈ [-9,9], y ∈ [-6.5,6.5]!)
    rcs_col = vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 980, 0.02)
    rcs_cap = vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 985, 0.02)
    for idx_r, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        p_root = vec3(sx * 4.5, sy * 3.5, 16.0)
        p_pod = vec3(sx * 6.9, sy * 5.2, 16.3)
        mb.add_strut(p_root, p_pod, 0.75, 0.75, rcs_col, v_id=0.5, up_hint=ez)
        # Pod housing (outermost y = 5.2 + 0.95 = 6.15 <= 6.5, x = 6.9 + 1.0 = 7.9 <= 9.0, r_xy = 9.5 <= 14.5!)
        mb.add_box_local(p_pod, ex, ey, ez, 0.95, 0.90, 1.55, rcs_col, v_id=0.5)
        mb.add_box_local(p_pod + vec3(0.0, 0.0, -0.3), ex, ey, ez, 1.02, 0.50, 0.90, rcs_cap, v_id=0.0)
        # Forward braking cold-gas thruster cone facing -Z (z = 14.2 .. 14.8)
        thr0 = regular_polygon_loop(0.42, 0.42, 8)
        thr1 = regular_polygon_loop(0.24, 0.24, 8)
        mb.add_lofted_loop(vec3(p_pod[0], p_pod[1], 0.0), ex, ey, ez, 14.1, 14.8, thr0, thr1, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.5, cap0=True, cap1=False, seed_base=990 + idx_r)
        # Tiny warm aft/lateral navigation beacon
        mb.add_box_local(p_pod + vec3(sx * 0.96, sy * 0.55, 0.9), ex, ey, ez, 0.12, 0.14, 0.24, amber, v_id=0.0)

    return mb


# ---------------------------------------------------------------------------
# 3. fixed_occluder_proxy.glb
# ---------------------------------------------------------------------------
def build_fixed_occluder_proxy(spec: Dict) -> MeshBuilder:
    """
    Stationary axial hub, bearing stator yoke, hollow cargo interface port,
    aft spine, and 3 asymmetric louvered radiator wings.

    Strict TEXCOORD_0.v layer ID encoding:
      - v = 0.0  : aft spine & 3 radiator wings (z < -24)
      - v = 0.5  : bearing stator yoke (z ∈ [-24, +24])
      - v = 1.0  : forward axial hub & hollow docking cowl (z > +24)
      - v = 0.75 : hollow cargo_interface_port collar at (-24, -14, +88)
    """
    mb = MeshBuilder("fixed_occluder_proxy")
    ex, ey, ez = vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1)
    O = vec3(0, 0, 0)
    amber = (RGB_EMISSIVE[0], RGB_EMISSIVE[1], RGB_EMISSIVE[2], MAT_EMISSIVE)

    hub_spec = spec["objects"]["hub_fixed_spine"]
    br_spec = spec["objects"]["bearing_yoke_fixed"]
    rad_spec = spec["objects"]["radiator_wings_fixed"]
    port_spec = spec["objects"]["cargo_interface_port"]

    dock_z_mouth = float(hub_spec["docking_bay_mouth_local_m"][2])   # 158.0
    dock_r_in = float(hub_spec["docking_bay_inner_radius_m"])        # 14.5
    # Octagon circumradius giving >= 14.5m flat-to-flat inradius!
    oct_in_r = (dock_r_in + 0.15) / math.cos(math.pi / 8.0)          # ~15.86m -> flat-to-flat inradius 14.65m!

    # -----------------------------------------------------------------------
    # A. FORWARD AXIAL HUB & TRUE HOLLOW DOCKING CAVITY (z = +24 .. +158, v = 1.0)
    # -----------------------------------------------------------------------
    # A1. Exposed Graphite Central Lattice Truss Neck (z = +24.0 .. +62.0)
    neck_z = [24.0, 31.6, 39.2, 46.8, 54.4, 62.0]
    neck_r = 12.2
    neck_corners = [(neck_r, neck_r), (-neck_r, neck_r), (-neck_r, -neck_r), (neck_r, -neck_r)]
    nk_col = vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 101, 0.025)
    nk_brace = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 102, 0.02)

    for cx, cy in neck_corners:
        mb.add_strut(vec3(cx, cy, neck_z[0]), vec3(cx, cy, neck_z[-1]), 1.35, 1.35, nk_col, v_id=1.0, up_hint=ey)
    for k in range(len(neck_z)):
        zk = neck_z[k]
        pts = [vec3(cx, cy, zk) for (cx, cy) in neck_corners]
        for f in range(4):
            mb.add_strut(pts[f], pts[(f + 1) % 4], 1.05, 1.05, nk_col, v_id=1.0, up_hint=ez)
        if k < len(neck_z) - 1:
            zk2 = neck_z[k + 1]
            pts2 = [vec3(cx, cy, zk2) for (cx, cy) in neck_corners]
            for f in range(4):
                fn = (f + 1) % 4
                mb.add_strut(pts[f], pts2[fn], 0.85, 0.85, nk_brace, v_id=1.0, up_hint=ez)
                mb.add_strut(pts[fn], pts2[f], 0.85, 0.85, nk_brace, v_id=1.0, up_hint=ez)

    # Central pressurized core conduit inside forward neck (r = 9.0m, matching concept_art_hero.png!)
    neck_core = regular_polygon_loop(9.0, 9.0, 12)
    mb.add_lofted_loop(O, ex, ey, ez, 24.0, 62.5, neck_core, neck_core, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=1.0, cap0=False, cap1=False, seed_base=140)
    # Axial flange collars at z = 24..28 and z = 58..62
    flange_neck = regular_polygon_loop(19.5, 19.5, 8, math.pi / 8.0)
    mb.add_lofted_loop(O, ex, ey, ez, 24.0, 27.5, flange_neck, regular_polygon_loop(16.8, 16.8, 8, math.pi / 8.0), RGB_CERAMIC, MAT_CERAMIC, v_id=1.0, cap0=True, cap1=True, seed_base=160)
    mb.add_lofted_loop(O, ex, ey, ez, 58.0, 62.5, regular_polygon_loop(17.5, 17.5, 8, math.pi / 8.0), regular_polygon_loop(24.5, 24.5, 8, math.pi / 8.0), RGB_GRAPHITE, MAT_GRAPHITE, v_id=1.0, cap0=True, cap1=False, seed_base=180)

    # A2. Octagonal Ribbed Ceramic Pressurized Forward Hub Module (z = +62.0 .. +115.0 solid, +115.0 .. +126.0 hollow!)
    hub_oct_main = regular_polygon_loop(24.8, 24.8, 8, math.pi / 8.0)
    hub_oct_rib = regular_polygon_loop(25.8, 25.8, 8, math.pi / 8.0)
    hub_oct_taper = regular_polygon_loop(23.8, 23.8, 8, math.pi / 8.0)

    # Main solid hub bays (z = 62.0 .. 115.0; stops at 115.0 so docking cavity z ∈ [115, 158] is 100% open!)
    hub_z_splits = [62.0, 76.0, 92.0, 106.0, 115.0]
    for bk in range(len(hub_z_splits) - 1):
        mb.add_lofted_loop(
            O, ex, ey, ez, hub_z_splits[bk], hub_z_splits[bk + 1],
            hub_oct_main, hub_oct_main, RGB_CERAMIC, MAT_CERAMIC, v_id=1.0,
            cap0=(bk == 0), cap1=(bk == len(hub_z_splits) - 2), seed_base=200 + bk * 29,
            cap_color_override=vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 299, 0.015),
        )
    # Raised graphite/ceramic armor rib collars on forward hub
    for rk, zr in enumerate((63.5, 76.0, 92.0, 106.0, 124.5)):
        mb.add_lofted_loop(
            O, ex, ey, ez, zr - 1.2, zr + 1.2,
            hub_oct_rib, hub_oct_rib,
            RGB_GRAPHITE if rk % 2 == 0 else RGB_CERAMIC,
            MAT_GRAPHITE if rk % 2 == 0 else MAT_CERAMIC,
            v_id=1.0, cap0=True, cap1=True, seed_base=310 + rk * 17,
        )

    # Dorsal bridge/sensor housing ridge on top of forward hub (matching concept_art_hero.png!)
    mb.add_box_local(vec3(0.0, 23.6, 86.0), ex, ey, ez, 7.2, 2.4, 18.0, vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 350, 0.025), v_id=1.0)
    mb.add_box_local(vec3(0.0, 24.4, 86.0), ex, ey, ez, 4.5, 1.9, 12.0, vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 355, 0.02), v_id=1.0)
    # Starboard-upper auxiliary utility counterweight blister (opposite cargo port, matching concept_art_hero.png!)
    sb_dir = normalize(vec3(0.8638, 0.5039, 0.0))
    sb_perp = normalize(np.cross(ez, sb_dir))
    sb_loop0 = regular_polygon_loop(13.5, 13.5, 8, math.pi / 8.0)
    sb_loop1 = regular_polygon_loop(11.2, 11.2, 8, math.pi / 8.0)
    mb.add_lofted_loop(
        vec3(0.0, 0.0, 88.0), sb_perp, ez, sb_dir, 19.0, 30.5,
        sb_loop0, sb_loop1, RGB_CERAMIC, MAT_CERAMIC, v_id=1.0, cap0=False, cap1=True, seed_base=370,
    )

    # A3. TRUE HOLLOW RECESSED OCTAGONAL DOCKING BAY CAVITY (z = +115.0 .. +158.0, v = 1.0)
    # Zero vertices inside r < 14.5m for z ∈ (115.0, 158.0]!
    dock_in_loop = regular_polygon_loop(oct_in_r, oct_in_r, 8, math.pi / 8.0)
    cowl_out_115 = hub_oct_main
    cowl_out_126 = hub_oct_taper
    cowl_out_144 = regular_polygon_loop(22.4, 22.4, 8, math.pi / 8.0)
    cowl_out_154 = regular_polygon_loop(20.6, 20.6, 8, math.pi / 8.0)
    cowl_out_158 = regular_polygon_loop(19.6, 19.6, 8, math.pi / 8.0)  # Sleek tapered docking lip!

    # Rear hollow section inside main hub (z = 115..126)
    mb.add_hollow_loft(
        O, ex, ey, ez, 115.0, 126.0, cowl_out_115, cowl_out_126, dock_in_loop, dock_in_loop,
        RGB_CERAMIC, MAT_CERAMIC, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE, MAT_GRAPHITE,
        v_id=1.0, cap0=False, cap1=False, seed_base=400,
    )
    # Forward tapered docking cowl section 1 (z = 126..144)
    mb.add_hollow_loft(
        O, ex, ey, ez, 126.0, 144.0, cowl_out_126, cowl_out_144, dock_in_loop, dock_in_loop,
        RGB_CERAMIC, MAT_CERAMIC, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE, MAT_GRAPHITE,
        v_id=1.0, cap0=False, cap1=False, seed_base=430,
    )
    # Forward tapered docking cowl section 2 (z = 144..154)
    mb.add_hollow_loft(
        O, ex, ey, ez, 144.0, 154.0, cowl_out_144, cowl_out_154, dock_in_loop, dock_in_loop,
        RGB_CERAMIC, MAT_CERAMIC, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE, MAT_GRAPHITE,
        v_id=1.0, cap0=False, cap1=False, seed_base=460,
    )
    # Armored graphite beveled mouth rim lip (z = 154..158) with front annular rim cap!
    mb.add_hollow_loft(
        O, ex, ey, ez, 154.0, dock_z_mouth, cowl_out_154, cowl_out_158, dock_in_loop, dock_in_loop,
        RGB_GRAPHITE, MAT_GRAPHITE, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE,
        v_id=1.0, cap0=False, cap1=True, seed_base=490,
    )

    # Interior docking guide rails (strictly at r >= 14.55m!) & warm docking beacon strips inside bay mouth
    rail_col = vary_rgba(RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, 510, 0.02)
    for k in range(4):
        ang = math.radians(k * 90.0)
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        # Guide rail tucked along inner wall at r = 14.62m -> min inner face at 14.42m (shuttle max r is 10.6m!)
        mb.add_box_local(er * 14.78 + vec3(0, 0, 138.0), er, et, ez, 0.28, 0.75, 18.0, rail_col, v_id=1.0)
        # Warm docking guide lamps near mouth rim (z = 156.0, 148.0, 140.0)
        for z_lamp in (156.5, 148.0, 139.0):
            mb.add_box_local(er * 14.48 + vec3(0, 0, z_lamp), er, et, ez, 0.08, 0.55, 0.85, amber, v_id=1.0)
    # Exterior mouth rim corner navigation beacons at z <= 158.00 exact!
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        p_b = vec3(17.8 * math.cos(ang), 17.8 * math.sin(ang), dock_z_mouth - 0.16)
        mb.add_box_local(p_b, ex, ey, ez, 0.52, 0.52, 0.16, amber, v_id=1.0)
    # Sparse subtle recessed cabin/ops portholes on upper-port & starboard forward hub facets
    for z_w in (70.0, 82.0, 99.0, 110.0):
        for ang_deg in (45.0, 135.0):
            th = math.radians(ang_deg)
            er = vec3(math.cos(th), math.sin(th), 0.0)
            et = vec3(-math.sin(th), math.cos(th), 0.0)
            # Octagonal face flat distance = 24.8 * cos(22.5 deg) = 22.91m
            mb.add_box_local(er * 22.96 + vec3(0, 0, z_w), er, et, ez, 0.18, 2.2, 0.65, vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 540, 0.01), v_id=1.0)
            mb.add_box_local(er * 23.10 + vec3(0, 0, z_w), er, et, ez, 0.06, 1.5, 0.34, amber, v_id=1.0)

    # -----------------------------------------------------------------------
    # B. OPEN HOLLOW OCTAGONAL CARGO INTERFACE PORT COLLAR (v = 0.75!)
    # position_local_m = [-24.0, -14.0, 88.0], outward_normal = [-0.8638, -0.5039, 0.0]
    # collar_outer_radius_m = 14.5, collar_inner_radius_m = 10.5
    # -----------------------------------------------------------------------
    port_pos = np.array(port_spec["position_local_m"], dtype=np.float64)       # [-24, -14, 88]
    port_dir = normalize(np.array(port_spec["outward_normal_local"], dtype=np.float64))
    port_r_out = float(port_spec["collar_outer_radius_m"])                     # 14.5
    port_r_in = float(port_spec["collar_inner_radius_m"])                      # 10.5
    p_perp = normalize(np.cross(ez, port_dir))  # right-handed frame (p_perp, ez, port_dir) -> p_perp x ez = port_dir?
    # Verify handedness: cross(p_perp, ez): since p_perp = ez x port_dir, p_perp x ez = (ez x port_dir) x ez = +port_dir! YES!
    port_origin_axis = vec3(0.0, 0.0, port_pos[2])  # (0, 0, 88)
    port_r_center = float(np.dot(port_pos - port_origin_axis, port_dir))  # ~27.785m

    # Hollow octagonal collar spans r = 21.0 (embedded in hub wall) -> r = 33.0 (5.2m beyond port_pos!)
    # Recessed internal dark airlock bulkhead at r = 24.0 (outside hub wall r=23 -> zero hub-wall clipping!)
    p_oct_out = regular_polygon_loop(port_r_out, port_r_out, 8, math.pi / 8.0)
    p_oct_mid = regular_polygon_loop(port_r_out - 0.8, port_r_out - 0.8, 8, math.pi / 8.0)
    p_oct_in = regular_polygon_loop(port_r_in / math.cos(math.pi / 8.0), port_r_in / math.cos(math.pi / 8.0), 8, math.pi / 8.0)

    # Outer ceramic housing sleeve (r = 21.0 .. 30.2)
    mb.add_hollow_loft(
        port_origin_axis, p_perp, ez, port_dir, 21.0, 30.2,
        p_oct_out, p_oct_mid, p_oct_in, p_oct_in,
        RGB_CERAMIC, MAT_CERAMIC, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE, MAT_GRAPHITE,
        v_id=0.75, cap0=False, cap1=False, seed_base=600,
    )
    # Heavy bolted graphite mating collar lip (r = 30.2 .. 33.0)
    mb.add_hollow_loft(
        port_origin_axis, p_perp, ez, port_dir, 30.2, 33.0,
        p_oct_out, p_oct_out, p_oct_in, p_oct_in,
        RGB_GRAPHITE, MAT_GRAPHITE, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE,
        v_id=0.75, cap0=True, cap1=True, seed_base=630,
    )
    # Recessed internal armored airlock door bulkhead at r = 23.8 .. 24.4
    mb.add_lofted_loop(
        port_origin_axis, p_perp, ez, port_dir, 23.8, 24.4,
        p_oct_in, p_oct_in, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.75, cap0=False, cap1=True, seed_base=660,
    )
    # Internal structural latch lugs & 4 subtle warm port alignment beacons
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        rad_p = p_perp * math.cos(ang) + ez * math.sin(ang)
        tan_p = -p_perp * math.sin(ang) + ez * math.cos(ang)
        mb.add_box_local(
            port_origin_axis + port_dir * 32.9 + rad_p * 12.6,
            rad_p, tan_p, port_dir, 0.55, 0.55, 0.22, amber, v_id=0.75,
        )
        # Mechanical latch clamp lugs on outer rim
        mb.add_box_local(
            port_origin_axis + port_dir * 31.4 + rad_p * 14.3,
            rad_p, tan_p, port_dir, 0.75, 1.8, 1.3, vary_rgba(RGB_OCHRE_DEEP, MAT_OCHRE, 680 + k, 0.02), v_id=0.75,
        )

    # -----------------------------------------------------------------------
    # C. STATIONARY BEARING STATOR YOKE (z = -24.0 .. +24.0, r = 18..26 m, v = 0.5!)
    # Clearly nested inside rotating raceway (r = 29.5..38m) with exact 3.5m radial gap!
    # -----------------------------------------------------------------------
    st_in = float(br_spec["inner_radius_m"])        # 18.0
    st_out = float(br_spec["outer_stator_radius_m"])  # 26.0
    st_z0, st_z1 = float(br_spec["z_range_m"][0]), float(br_spec["z_range_m"][1])  # -24, +24

    stator_profile = [
        (st_out - 0.2, st_z0),      # aft stationary clamping yoke flange (z=-24)
        (st_out, st_z0 + 1.2),
        (st_out, st_z0 + 4.2),      # aft yoke shoulder (z=-19.8, clears rotor z=-20!)
        (st_out - 1.4, st_z0 + 5.2),
        (st_out - 1.4, st_z1 - 5.2),  # inner mag-bearing stator drum (r=24.6)
        (st_out, st_z1 - 4.2),      # fore yoke shoulder (z=+19.8)
        (st_out, st_z1 - 1.2),
        (st_out - 0.2, st_z1),      # fore stationary clamping yoke flange (z=+24)
        (st_in, st_z1),
        (st_in, st_z0),
    ]
    stator_mats = [
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_CERAMIC, MAT_CERAMIC),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_CERAMIC, MAT_CERAMIC),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_LIGHT, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
        (RGB_GRAPHITE_DARK, MAT_GRAPHITE),
        (RGB_GRAPHITE, MAT_GRAPHITE),
    ]
    st_segs = 32
    for k in range(st_segs):
        t0 = 2.0 * math.pi * k / st_segs
        t1 = 2.0 * math.pi * (k + 1) / st_segs
        mb.add_revolved_profile_segment(
            t0, t1, stator_profile, stator_mats, v_id=0.5, seed_base=1100 + k * 13,
            smooth_circ=True, u0=k / float(st_segs), u1=(k + 1) / float(st_segs), panel_vary=0.02,
        )
    # Internal structural shaft passing cleanly through stator yoke
    shaft_loop = regular_polygon_loop(14.0, 14.0, 12)
    mb.add_lofted_loop(O, ex, ey, ez, st_z0, st_z1, shaft_loop, shaft_loop, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.5, cap0=True, cap1=True, seed_base=1250)

    # 8 stationary axial stator guide rib brackets on fore/aft clamping flanges (z=±20.5..±24, r<=26m)
    for k in range(8):
        ang = math.radians(k * 45.0)
        er = vec3(math.cos(ang), math.sin(ang), 0.0)
        et = vec3(-math.sin(ang), math.cos(ang), 0.0)
        for sz in (-22.0, 22.0):
            mb.add_box_local(er * 22.5 + vec3(0, 0, sz), er, et, ez, 3.2, 1.4, 1.8, vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 1300 + k, 0.02), v_id=0.5)

    # -----------------------------------------------------------------------
    # D. AFT SPINE (z = -195.0 .. -24.0, v = 0.0)
    # -----------------------------------------------------------------------
    # D1. Aft Open Graphite Lattice Truss Bridge (z = -68.0 .. -24.0)
    aft_truss_z = [-68.0, -59.2, -50.4, -41.6, -32.8, -24.0]
    at_r = 11.8
    at_corners = [(at_r, at_r), (-at_r, at_r), (-at_r, -at_r), (at_r, -at_r)]
    at_col = vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 1400, 0.025)
    at_brace = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 1410, 0.02)

    for cx, cy in at_corners:
        mb.add_strut(vec3(cx, cy, aft_truss_z[0]), vec3(cx, cy, aft_truss_z[-1]), 1.3, 1.3, at_col, v_id=0.0, up_hint=ey)
    for k in range(len(aft_truss_z)):
        zk = aft_truss_z[k]
        pts = [vec3(cx, cy, zk) for (cx, cy) in at_corners]
        for f in range(4):
            mb.add_strut(pts[f], pts[(f + 1) % 4], 1.0, 1.0, at_col, v_id=0.0, up_hint=ez)
        if k < len(aft_truss_z) - 1:
            zk2 = aft_truss_z[k + 1]
            pts2 = [vec3(cx, cy, zk2) for (cx, cy) in at_corners]
            for f in range(4):
                fn = (f + 1) % 4
                mb.add_strut(pts[f], pts2[fn], 0.80, 0.80, at_brace, v_id=0.0, up_hint=ez)
                mb.add_strut(pts[fn], pts2[f], 0.80, 0.80, at_brace, v_id=0.0, up_hint=ez)

    # Inner pressurized conduit inside aft truss bridge
    aft_core = regular_polygon_loop(8.5, 8.5, 12)
    mb.add_lofted_loop(O, ex, ey, ez, -68.5, -24.0, aft_core, aft_core, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.0, cap0=False, cap1=False, seed_base=1440)

    # D2. Aft Ceramic Engineering / Reactor Drum (z = -108.0 .. -68.0)
    eng_r = regular_polygon_loop(21.5, 21.5, 12)
    eng_rib = regular_polygon_loop(22.6, 22.6, 12)
    mb.add_lofted_loop(O, ex, ey, ez, -72.0, -68.0, eng_r, regular_polygon_loop(16.5, 16.5, 12), RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.0, cap0=False, cap1=True, seed_base=1480)
    mb.add_lofted_loop(O, ex, ey, ez, -104.0, -72.0, eng_r, eng_r, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=False, seed_base=1510)
    mb.add_lofted_loop(O, ex, ey, ez, -108.0, -104.0, regular_polygon_loop(16.0, 16.0, 12), eng_r, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.0, cap0=True, cap1=False, seed_base=1540)
    for rk, zr in enumerate((-74.0, -88.0, -102.0)):
        mb.add_lofted_loop(O, ex, ey, ez, zr - 1.3, zr + 1.3, eng_rib, eng_rib, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, v_id=0.0, cap0=True, cap1=True, seed_base=1560 + rk * 11)

    # D3. Aft Radiator Mounting Spine & Reactor Core (z = -164.0 .. -108.0)
    sp_a0 = regular_polygon_loop(15.5, 15.5, 12)
    sp_a1 = regular_polygon_loop(17.2, 17.2, 12)
    mb.add_lofted_loop(O, ex, ey, ez, -132.0, -108.0, sp_a0, sp_a0, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=False, seed_base=1600)
    # Heavy radiator manifold collar drum (z = -154 .. -132)
    mb.add_lofted_loop(O, ex, ey, ez, -154.0, -132.0, sp_a1, sp_a1, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.0, cap0=True, cap1=True, seed_base=1630)
    mb.add_lofted_loop(O, ex, ey, ez, -166.0, -154.0, regular_polygon_loop(14.8, 14.8, 12), sp_a0, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=False, seed_base=1660)

    # D4. Aft Propulsion Tail & Recessed Rear Nozzle Bell (z = -195.0 .. -166.0)
    mb.add_lofted_loop(O, ex, ey, ez, -184.0, -166.0, regular_polygon_loop(13.2, 13.2, 12), regular_polygon_loop(15.2, 15.2, 12), RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=True, cap1=True, seed_base=1700)
    # Hollow rear drive bell extending to exact z = -195.0m!
    noz_o0 = regular_polygon_loop(11.4, 11.4, 12)
    noz_o1 = regular_polygon_loop(9.2, 9.2, 12)
    noz_i0 = regular_polygon_loop(9.4, 9.4, 12)
    noz_i1 = regular_polygon_loop(6.8, 6.8, 12)
    mb.add_hollow_loft(
        O, ex, ey, ez, -195.0, -184.0, noz_o0, noz_o1, noz_i0, noz_i1,
        RGB_GRAPHITE, MAT_GRAPHITE, RGB_GRAPHITE_DARK, MAT_GRAPHITE, RGB_GRAPHITE_LIGHT, MAT_GRAPHITE,
        v_id=0.0, cap0=True, cap1=False, smooth_sides=True, seed_base=1740,
    )
    mb.add_lofted_loop(O, ex, ey, ez, -185.0, -184.0, noz_i1, noz_i1, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.0, cap0=True, cap1=False, seed_base=1770)

    # -----------------------------------------------------------------------
    # E. THREE ASYMMETRIC STATIONARY RADIATOR WINGS (z ≈ -142 m, v = 0.0)
    # Matching station_spec.json roots, tips, chords, thicknesses!
    # -----------------------------------------------------------------------
    for w_idx, wing in enumerate(rad_spec["wings"]):
        p_root = np.array(wing["root_local_m"], dtype=np.float64)
        p_tip = np.array(wing["tip_local_m"], dtype=np.float64)
        chord = float(wing["chord_m"])
        thick = float(wing["thickness_m"])

        span_vec = p_tip - p_root
        span_len = float(np.linalg.norm(span_vec))
        e_span = span_vec / span_len

        # Chord lies along +Z (orthogonalized against e_span) so broad faces catch starlight cleanly
        e_chord = normalize(ez - e_span * float(np.dot(ez, e_span)))
        e_norm = normalize(np.cross(e_span, e_chord))
        # Ensure right-handed (e_span, e_chord, e_norm): e_span x e_chord = e_norm!

        # Root manifold hinge mounting block bridging cleanly into aft spine
        root_hub = vec3(0.0, 0.0, p_root[2])
        mb.add_strut(root_hub, p_root + e_span * 4.0, thick * 2.2, chord * 0.42, vary_rgba(RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, 2000 + w_idx, 0.02), v_id=0.0, up_hint=e_chord)
        mb.add_box_local(p_root + e_span * 2.5, e_span, e_chord, e_norm, 3.8, chord * 0.48, thick * 0.85, vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 2020 + w_idx, 0.02), v_id=0.0)

        # Twin longitudinal edge spars + central coolant spine boom along full wing span
        spar_edge_col = vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 2050 + w_idx * 7, 0.025)
        spar_mid_col = vary_rgba(RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, 2060 + w_idx * 7, 0.02)
        for c_off in (-chord * 0.48, 0.0, chord * 0.48):
            w_spar = 1.55 if c_off != 0.0 else 2.2
            p_a = p_root + e_chord * c_off
            p_b = p_tip + e_chord * c_off
            mb.add_strut(p_a, p_b, thick * 0.98, w_spar, spar_edge_col if c_off != 0.0 else spar_mid_col, v_id=0.0, up_hint=e_chord)

        # Segmented dark-graphite fluted thermal radiator bays + raised light-metal/ceramic divider ribs
        n_bays = max(5, int(round(span_len / 14.0)))
        for b in range(n_bays):
            s0 = 3.5 + (span_len - 5.5) * b / n_bays
            s1 = 3.5 + (span_len - 5.5) * (b + 1) / n_bays
            sm = 0.5 * (s0 + s1)
            bay_len = (s1 - s0) * 0.88

            # Twin thermal panel sheets on either side of central coolant boom
            for c_side in (-1.0, 1.0):
                p_bay = p_root + e_span * sm + e_chord * (c_side * chord * 0.24)
                bay_col = vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 2200 + w_idx * 100 + b * 13 + int(c_side), 0.032)
                mb.add_box_local(
                    p_bay, e_span, e_chord, e_norm,
                    0.5 * bay_len, chord * 0.20, thick * 0.36,
                    bay_col, v_id=0.0, u0=b / float(n_bays), u1=(b + 1) / float(n_bays),
                )

            # Transverse divider rib frame catching starlight across the chord
            rib_pos = p_root + e_span * s1
            mb.add_box_local(
                rib_pos, e_span, e_chord, e_norm,
                0.72, chord * 0.50, thick * 0.56,
                vary_rgba(RGB_CERAMIC if b % 2 == 0 else RGB_GRAPHITE_LIGHT, MAT_CERAMIC if b % 2 == 0 else MAT_GRAPHITE, 2400 + w_idx * 50 + b, 0.02),
                v_id=0.0,
            )

        # Tip end-frame cap bar
        mb.add_box_local(
            p_tip - e_span * 0.7, e_span, e_chord, e_norm,
            0.90, chord * 0.50, thick * 0.58,
            vary_rgba(RGB_CERAMIC, MAT_CERAMIC, 2500 + w_idx, 0.02), v_id=0.0,
        )

    return mb


# ---------------------------------------------------------------------------
# 4. cargo_pod_01.glb
# ---------------------------------------------------------------------------
def build_cargo_pod_01(spec: Dict) -> MeshBuilder:
    """
    Expandable logistics cargo pod (Stress Test 1):
      - Positioned in station-local space centered at [-49.0, -28.6, 88.0] m
      - Aligned along [-0.8638, -0.5039, 0.0] (44m long along radial mount axis, 26m x 32m octagonal cross-section)
      - Rear graphite docking collar seats cleanly inside cargo_interface_port at [-24, -14, +88] m
      - Bone-white ceramic ribbed container panels + bold ochre-gold clasp bands!
    """
    mb = MeshBuilder("cargo_pod_01")
    pod_spec = spec["objects"]["cargo_pod_01"]
    port_spec = spec["objects"]["cargo_interface_port"]

    center = np.array(pod_spec["center_local_m"], dtype=np.float64)     # [-49.0, -28.6, 88.0]
    dims = [float(d) for d in pod_spec["dimensions_m"]]                 # [44.0, 26.0, 32.0]
    e_axis = normalize(np.array(pod_spec["axis_dir_local"], dtype=np.float64))  # outward along pod
    ez = vec3(0.0, 0.0, 1.0)
    # Right-handed frame (e_perp, ez, e_axis) so e_perp x ez = +e_axis!
    e_perp = normalize(np.cross(ez, e_axis))

    half_len = dims[0] * 0.5   # 22.0 along e_axis
    half_w = dims[1] * 0.5     # 13.0 along e_perp
    half_z = dims[2] * 0.5     # 16.0 along ez (z ∈ [72.0, 104.0] -> 53m clearance from ring!)
    amber = (RGB_EMISSIVE[0], RGB_EMISSIVE[1], RGB_EMISSIVE[2], MAT_EMISSIVE)

    # Main beveled octagonal container hull loops (in (e_perp, ez) plane)
    hull_body = chamfered_rect_loop(half_w - 0.5, half_z - 0.5, 4.4)
    hull_rib = chamfered_rect_loop(half_w, half_z, 4.5)
    hull_cap = chamfered_rect_loop(half_w - 2.6, half_z - 2.8, 3.8)
    clasp_loop = chamfered_rect_loop(half_w + 0.0, half_z + 0.0, 4.35)

    # Rear beveled bulkhead (s = -22.0 .. -20.0) & front beveled nose cap (s = +20.0 .. +22.0)
    mb.add_lofted_loop(center, e_perp, ez, e_axis, -half_len, -half_len + 2.0, hull_cap, hull_body, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.5, cap0=True, cap1=False, seed_base=100)
    mb.add_lofted_loop(center, e_perp, ez, e_axis, half_len - 2.0, half_len, hull_body, hull_cap, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0, cap0=False, cap1=True, seed_base=120,
                       cap_color_override=vary_rgba(RGB_GRAPHITE, MAT_GRAPHITE, 125, 0.02))

    # 4 bone-white ceramic modular cargo hull bays (s = -20.0 .. +20.0)
    bay_s = [-20.0, -10.0, 0.0, 10.0, 20.0]
    for bk in range(len(bay_s) - 1):
        mb.add_lofted_loop(
            center, e_perp, ez, e_axis, bay_s[bk], bay_s[bk + 1],
            hull_body, hull_body, RGB_CERAMIC, MAT_CERAMIC, v_id=0.0,
            cap0=False, cap1=False, seed_base=200 + bk * 29, panel_vary=0.036,
        )

    # Raised ceramic & graphite structural frame rib collars at bay seams
    for rk, sr in enumerate((-19.2, -5.0, 0.0, 5.0, 19.2)):
        is_ceramic_rib = (abs(sr) == 5.0)
        mb.add_lofted_loop(
            center, e_perp, ez, e_axis, sr - 0.75, sr + 0.75,
            hull_rib, hull_rib,
            RGB_CERAMIC if is_ceramic_rib else RGB_GRAPHITE,
            MAT_CERAMIC if is_ceramic_rib else MAT_GRAPHITE,
            v_id=0.0 if is_ceramic_rib else 0.5,
            cap0=True, cap1=True, seed_base=310 + rk * 19,
        )

    # Two bold ochre-gold cargo retention clasp bands (#c99235, a=0.60) at s = -10.0 and +10.0!
    for ck, sc in enumerate((-10.0, 10.0)):
        mb.add_lofted_loop(
            center, e_perp, ez, e_axis, sc - 2.2, sc + 2.2,
            clasp_loop, clasp_loop, RGB_OCHRE, MAT_OCHRE, v_id=1.0,
            cap0=True, cap1=True, seed_base=400 + ck * 31, panel_vary=0.025,
        )
        # Heavy dark-graphite mechanical latch clamps on the 4 flat faces
        for (dp, dz, wp, wz) in (
            (half_w - 0.1, 0.0, 0.65, 4.2),
            (-(half_w - 0.1), 0.0, 0.65, 4.2),
            (0.0, half_z - 0.1, 3.8, 0.65),
            (0.0, -(half_z - 0.1), 3.8, 0.65),
        ):
            mb.add_box_local(
                center + e_axis * sc + e_perp * dp + ez * dz,
                e_perp, ez, e_axis, wp * 0.5, wz * 0.5, 2.5,
                vary_rgba(RGB_GRAPHITE_DARK, MAT_GRAPHITE, 450 + ck, 0.02), v_id=1.0,
            )

    # Longitudinal external recessed cargo spine rails on front/aft (+Z / -Z) faces
    rail_col = vary_rgba(RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, 500, 0.02)
    for sz_s in (-1.0, 1.0):
        for sp_off in (-4.8, 4.8):
            mb.add_box_local(
                center + e_perp * sp_off + ez * (sz_s * (half_z - 0.35)),
                e_perp, ez, e_axis, 0.85, 0.45, 19.2, rail_col, v_id=0.5,
            )

    # Front outer inspection airlock hatch & 4 subtle warm clearance/status beacons (s = +22.0)
    hatch_loop = regular_polygon_loop(6.2, 6.2, 8, math.pi / 8.0)
    mb.add_lofted_loop(
        center, e_perp, ez, e_axis, half_len - 0.3, half_len + 0.45,
        hatch_loop, regular_polygon_loop(5.4, 5.4, 8, math.pi / 8.0),
        RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.5, cap0=False, cap1=True, seed_base=540,
    )
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        p_b = center + e_axis * (half_len + 0.05) + e_perp * (8.4 * math.cos(ang)) + ez * (10.2 * math.sin(ang))
        mb.add_box_local(p_b, e_perp, ez, e_axis, 0.42, 0.42, 0.18, amber, v_id=0.0)

    # Rear Graphite Docking Collar seating cleanly into cargo_interface_port at [-24, -14, +88]!
    port_pos = np.array(port_spec["position_local_m"], dtype=np.float64)
    port_r_in = float(port_spec["collar_inner_radius_m"])   # 10.5
    port_r_out = float(port_spec["collar_outer_radius_m"])  # 14.5
    # Distance from pod center back to port center along -e_axis (~28.95m)
    dist_to_port = float(np.dot(center - port_pos, e_axis))

    # Port collar front face sits at r = 33.0m -> distance from pod center = dist_to_port - (33.0 - 27.785) ≈ 23.74m
    # Plug sleeve radius 10.1m (< 10.5m inner collar!) extends cleanly to s = -(dist_to_port + 1.0) ≈ -29.95m
    # (which is r ≈ 26.8m, 2.4m clear of the port's internal airlock door at r=24.4m!)
    plug_r = (port_r_in - 0.45) / math.cos(math.pi / 8.0)  # flat-to-flat 10.05m!
    plug_loop = regular_polygon_loop(plug_r, plug_r, 8, math.pi / 8.0)
    flange_loop = regular_polygon_loop(port_r_out - 0.35, port_r_out - 0.35, 8, math.pi / 8.0)

    s_plug_end = -(dist_to_port + 0.8)  # seats right through [-24, -14, 88]!
    s_flange_front = -(dist_to_port - 5.15)  # meets port front lip at r ≈ 32.95m flush!

    # Inner octagonal graphite docking sleeve
    mb.add_lofted_loop(
        center, e_perp, ez, e_axis, s_plug_end, -half_len + 0.5,
        plug_loop, plug_loop, RGB_GRAPHITE_DARK, MAT_GRAPHITE, v_id=0.5,
        cap0=True, cap1=False, seed_base=610,
    )
    # Heavy bolted graphite clamping flange collar meeting port lip cleanly
    mb.add_lofted_loop(
        center, e_perp, ez, e_axis, s_flange_front, -half_len + 0.2,
        flange_loop, flange_loop, RGB_GRAPHITE, MAT_GRAPHITE, v_id=0.5,
        cap0=True, cap1=True, seed_base=640,
    )
    # 4 external diagonal graphite truss struts bracing docking flange flush into pod rear bulkhead
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        rad = e_perp * math.cos(ang) + ez * math.sin(ang)
        p_a = center + e_axis * (s_flange_front + 0.5) + rad * 11.4
        p_b = center + e_axis * (-half_len + 1.8) + rad * 11.8
        mb.add_strut(p_a, p_b, 0.95, 0.95, vary_rgba(RGB_GRAPHITE_LIGHT, MAT_GRAPHITE, 670 + k, 0.02), v_id=0.5, up_hint=e_axis)

    return mb


# ---------------------------------------------------------------------------
# Strict GLB 2.0 Binary & Geometry Validator
# ---------------------------------------------------------------------------
def validate_glb(glb_path: Path, expected_name: str, extra_check: Optional[str] = None) -> Dict:
    data = glb_path.read_bytes()
    assert len(data) >= 28 and len(data) % 4 == 0, f"{glb_path}: invalid file length {len(data)}"
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, f"{glb_path}: bad magic 0x{magic:08x}"
    assert version == 2, f"{glb_path}: bad version {version}"
    assert total_len == len(data), f"{glb_path}: header length {total_len} != file {len(data)}"

    # Parse chunks
    off = 12
    json_chunk = None
    bin_chunk = None
    while off < len(data):
        c_len, c_type = struct.unpack_from("<II", data, off)
        off += 8
        c_data = data[off : off + c_len]
        off += c_len
        if c_type == 0x4E4F534A:
            json_chunk = c_data
        elif c_type == 0x004E4942:
            bin_chunk = c_data
    assert json_chunk is not None and bin_chunk is not None, f"{glb_path}: missing JSON/BIN chunk"

    gltf = json.loads(json_chunk.decode("utf-8"))
    assert gltf["asset"]["version"] == "2.0"
    assert len(gltf["buffers"]) == 1
    assert gltf["buffers"][0]["byteLength"] <= len(bin_chunk)

    # Validate every bufferView bounds
    for bv_i, bv in enumerate(gltf["bufferViews"]):
        b_off = bv.get("byteOffset", 0)
        b_len = bv["byteLength"]
        assert b_off >= 0 and b_off % 4 == 0, f"{glb_path}: bv[{bv_i}] unaligned offset {b_off}"
        assert b_off + b_len <= len(bin_chunk), f"{glb_path}: bv[{bv_i}] out of BIN bounds"

    prim = gltf["meshes"][0]["primitives"][0]
    attrs = prim["attributes"]
    for req in ("POSITION", "NORMAL", "COLOR_0", "TEXCOORD_0"):
        assert req in attrs, f"{glb_path}: missing attribute {req}"
    assert "indices" in prim, f"{glb_path}: missing indices"

    def read_acc(acc_idx: int) -> np.ndarray:
        acc = gltf["accessors"][acc_idx]
        bv = gltf["bufferViews"][acc["bufferView"]]
        start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        comp_map = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}
        type_dims = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
        dt = comp_map[acc["componentType"]]
        dims = type_dims[acc["type"]]
        n = acc["count"]
        arr = np.frombuffer(bin_chunk, dtype=dt, count=n * dims, offset=start)
        return arr.reshape((n, dims)) if dims > 1 else arr

    pos = read_acc(attrs["POSITION"])
    nrm = read_acc(attrs["NORMAL"])
    col = read_acc(attrs["COLOR_0"])
    uv = read_acc(attrs["TEXCOORD_0"])
    idx = read_acc(prim["indices"])

    assert pos.shape[0] == nrm.shape[0] == col.shape[0] == uv.shape[0]
    assert np.all(np.isfinite(pos)), f"{glb_path}: NaN/Inf in POSITION"
    assert np.all(np.isfinite(nrm)), f"{glb_path}: NaN/Inf in NORMAL"
    assert np.all(np.isfinite(col)), f"{glb_path}: NaN/Inf in COLOR_0"
    assert np.all(np.isfinite(uv)), f"{glb_path}: NaN/Inf in TEXCOORD_0"
    assert len(idx) % 3 == 0 and len(idx) > 0
    assert int(idx.min()) >= 0 and int(idx.max()) < pos.shape[0]

    # Verify normals are unit-length
    n_lens = np.linalg.norm(nrm, axis=1)
    assert float(n_lens.min()) > 0.99 and float(n_lens.max()) < 1.01, f"{glb_path}: non-unit normals"

    # Verify zero degenerate triangles
    tris = pos[idx.reshape(-1, 3)]
    e1 = tris[:, 1] - tris[:, 0]
    e2 = tris[:, 2] - tris[:, 0]
    areas2 = np.linalg.norm(np.cross(e1, e2), axis=1)
    assert float(areas2.min()) > 1e-8, f"{glb_path}: degenerate triangle found (min area2={areas2.min()})"

    # Domain-specific geometric clearance & tag checks!
    if extra_check == "habitat_ring":
        r_xy = np.hypot(pos[:, 0], pos[:, 1])
        assert float(r_xy.min()) >= 29.45, f"Habitat ring intrudes on bearing stator gap! min_r={r_xy.min():.3f}"
        v_vals = set(np.round(uv[:, 1], 2).tolist())
        assert 0.0 in v_vals and 1.0 in v_vals, f"habitat_ring missing v=0.0/1.0 tags: {v_vals}"
    elif extra_check == "fixed_occluder":
        # Verify docking bay tunnel is 100% HOLLOW for shuttle entry (z ∈ (116, 158.5), r < 14.2m)!
        tri_centers = tris.mean(axis=1)
        r_c = np.hypot(tri_centers[:, 0], tri_centers[:, 1])
        z_c = tri_centers[:, 2]
        intruding = (z_c > 116.0) & (z_c < 158.5) & (r_c < 14.2)
        assert int(intruding.sum()) == 0, f"Docking bay cavity NOT hollow! {intruding.sum()} triangles intrude!"
        v_vals = set(np.round(uv[:, 1], 2).tolist())
        for req_v in (0.0, 0.5, 0.75, 1.0):
            assert req_v in v_vals, f"fixed_occluder missing v={req_v} tag: {v_vals}"
    elif extra_check == "shuttle":
        r_xy = np.hypot(pos[:, 0], pos[:, 1])
        assert float(r_xy.max()) < 12.0, f"Shuttle too wide for 14.5m docking mouth! max_r={r_xy.max():.2f}"

    bmin = [round(float(x), 3) for x in pos.min(axis=0)]
    bmax = [round(float(x), 3) for x in pos.max(axis=0)]
    mat_tags = sorted(set(np.round(col[:, 3], 2).tolist()))
    v_tags = sorted(set(np.round(uv[:, 1], 2).tolist()))

    return {
        "file": glb_path.name,
        "bytes": len(data),
        "vertices": int(pos.shape[0]),
        "triangles": int(len(idx) // 3),
        "index_type": "UNSIGNED_SHORT" if gltf["accessors"][prim["indices"]]["componentType"] == 5123 else "UNSIGNED_INT",
        "bounds_min": bmin,
        "bounds_max": bmax,
        "material_alpha_tags": mat_tags,
        "uv_v_part_tags": v_tags,
        "valid": True,
    }


def main() -> None:
    tools_dir = Path(__file__).resolve().parent
    exp_dir = tools_dir.parent
    spec_path = exp_dir / "station_spec.json"
    out_dir = exp_dir / "assets" / "meshes"
    out_dir.mkdir(parents=True, exist_ok=True)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    jobs = [
        ("habitat_ring_dynamic.glb", build_habitat_ring_dynamic, "habitat_ring"),
        ("cargo_shuttle_01.glb", build_cargo_shuttle_01, "shuttle"),
        ("fixed_occluder_proxy.glb", build_fixed_occluder_proxy, "fixed_occluder"),
        ("cargo_pod_01.glb", build_cargo_pod_01, None),
    ]

    results = []
    for fname, builder_fn, check_kind in jobs:
        mb = builder_fn(spec)
        glb_bytes, _ = mb.to_glb_bytes()
        out_path = out_dir / fname
        out_path.write_bytes(glb_bytes)
        report = validate_glb(out_path, fname, extra_check=check_kind)
        results.append(report)

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
