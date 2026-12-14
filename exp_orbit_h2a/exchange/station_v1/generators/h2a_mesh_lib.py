#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A)
Formal glTF 2.0 Parametric Multi-Material Mesh Builder with Real UV0, NORMAL, TANGENT,
_PART_ID, and Embedded PBR Textures (sRGB baseColor/emissive, linear normal/metallicRoughness).
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np


def vec3(x: float, y: float, z: float) -> np.ndarray:
    return np.array([x, y, z], dtype=np.float64)


def normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        return np.array([0.0, 0.0, 1.0], dtype=np.float64)
    return v / n


def hash01(seed: int) -> float:
    x = ((seed ^ 0x9E3779B9) * 0x45D9F3B) & 0xFFFFFFFF
    x = ((x ^ (x >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
    x = x ^ (x >> 16)
    return (x & 0xFFFFFF) / float(0x1000000)


def regular_polygon_loop(rx: float, ry: float, sides: int, phase: float = 0.0) -> List[Tuple[float, float]]:
    pts = []
    for i in range(sides):
        a = phase + 2.0 * math.pi * i / sides
        pts.append((rx * math.cos(a), ry * math.sin(a)))
    return pts


def chamfered_rect_loop(hx: float, hy: float, c: float) -> List[Tuple[float, float]]:
    c = min(c, hx * 0.85, hy * 0.85)
    return [
        (hx - c, hy),
        (-(hx - c), hy),
        (-hx, hy - c),
        (-hx, -(hy - c)),
        (-(hx - c), -hy),
        (hx - c, -hy),
        (hx, -(hy - c)),
        (hx, hy - c),
    ]


class PrimitiveBuffer:
    """Geometry buffer for a single glTF 2.0 material primitive with real UV0 & TANGENT."""

    def __init__(self, material_name: str, part_id: int = 0):
        self.material_name = material_name
        self.part_id = part_id
        self.positions: List[Tuple[float, float, float]] = []
        self.normals: List[Tuple[float, float, float]] = []
        self.tangents: List[Tuple[float, float, float, float]] = []
        self.uvs: List[Tuple[float, float]] = []
        self.colors: List[Tuple[float, float, float, float]] = []
        self.part_ids: List[float] = []
        self.indices: List[int] = []

    def add_triangle(
        self,
        p0: np.ndarray, p1: np.ndarray, p2: np.ndarray,
        uv0: Tuple[float, float], uv1: Tuple[float, float], uv2: Tuple[float, float],
        col: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        n0: Optional[np.ndarray] = None,
        n1: Optional[np.ndarray] = None,
        n2: Optional[np.ndarray] = None,
        part_id: Optional[int] = None,
    ) -> None:
        e1 = p1 - p0
        e2 = p2 - p0
        face_n = np.cross(e1, e2)
        area2 = float(np.linalg.norm(face_n))
        if area2 < 1e-10:
            return
        fn = face_n / area2

        ns = [
            normalize(n0) if n0 is not None else fn,
            normalize(n1) if n1 is not None else fn,
            normalize(n2) if n2 is not None else fn,
        ]
        # Compute MikkTSpace-consistent tangent + bitangent handedness from triangle UVs
        du1 = uv1[0] - uv0[0]
        dv1 = uv1[1] - uv0[1]
        du2 = uv2[0] - uv0[0]
        dv2 = uv2[1] - uv0[1]
        det = du1 * dv2 - du2 * dv1
        if abs(det) > 1e-10:
            inv_det = 1.0 / det
            raw_t = (e1 * dv2 - e2 * dv1) * inv_det
            raw_b = (e2 * du1 - e1 * du2) * inv_det
        else:
            raw_t = e1
            raw_b = e2

        pid = float(self.part_id if part_id is None else part_id)
        base = len(self.positions)
        pts = (p0, p1, p2)
        uvs = (uv0, uv1, uv2)
        for k in range(3):
            nk = ns[k]
            # Gram-Schmidt orthogonalize tangent against vertex normal
            tk = raw_t - nk * float(np.dot(nk, raw_t))
            tlen = float(np.linalg.norm(tk))
            if tlen < 1e-10:
                ref = vec3(1.0, 0.0, 0.0) if abs(nk[0]) < 0.85 else vec3(0.0, 1.0, 0.0)
                tk = normalize(np.cross(nk, ref))
                w_sign = 1.0
            else:
                tk = tk / tlen
                # Handedness w = sign(dot(cross(N, T), B))
                # Note: glTF normal maps use +Y up; keeping handedness consistent with shader TBN
                w_sign = 1.0 if float(np.dot(np.cross(nk, tk), raw_b)) >= 0.0 else -1.0

            self.positions.append((float(pts[k][0]), float(pts[k][1]), float(pts[k][2])))
            self.normals.append((float(nk[0]), float(nk[1]), float(nk[2])))
            self.tangents.append((float(tk[0]), float(tk[1]), float(tk[2]), float(w_sign)))
            self.uvs.append((float(uvs[k][0]), float(uvs[k][1])))
            self.colors.append(col)
            self.part_ids.append(pid)

        self.indices.extend([base, base + 1, base + 2])

    def add_quad(
        self,
        p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray,
        uv0: Tuple[float, float], uv1: Tuple[float, float], uv2: Tuple[float, float], uv3: Tuple[float, float],
        col: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        n0: Optional[np.ndarray] = None, n1: Optional[np.ndarray] = None,
        n2: Optional[np.ndarray] = None, n3: Optional[np.ndarray] = None,
        part_id: Optional[int] = None,
    ) -> None:
        self.add_triangle(p0, p1, p2, uv0, uv1, uv2, col, n0, n1, n2, part_id)
        self.add_triangle(p0, p2, p3, uv0, uv2, uv3, col, n0, n2, n3, part_id)


class FormalGlbAsset:
    """Multi-material glTF 2.0 builder with embedded PNG PBR textures & real UV0/TANGENT."""

    def __init__(self, name: str):
        self.name = name
        self.materials: Dict[str, Dict] = {}
        self.material_order: List[str] = []
        self.primitives: Dict[str, PrimitiveBuffer] = {}

    def define_material(
        self,
        mat_name: str,
        base_color_png: Optional[Path] = None,
        metal_rough_png: Optional[Path] = None,
        normal_png: Optional[Path] = None,
        emissive_png: Optional[Path] = None,
        base_color_factor: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        metallic_factor: float = 1.0,
        roughness_factor: float = 1.0,
        emissive_factor: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        double_sided: bool = False,
        part_id_default: int = 0,
    ) -> PrimitiveBuffer:
        if mat_name not in self.materials:
            self.material_order.append(mat_name)
            self.materials[mat_name] = {
                "name": mat_name,
                "base_color_png": base_color_png,
                "metal_rough_png": metal_rough_png,
                "normal_png": normal_png,
                "emissive_png": emissive_png,
                "base_color_factor": list(base_color_factor),
                "metallic_factor": float(metallic_factor),
                "roughness_factor": float(roughness_factor),
                "emissive_factor": list(emissive_factor),
                "double_sided": bool(double_sided),
            }
            self.primitives[mat_name] = PrimitiveBuffer(mat_name, part_id=part_id_default)
        return self.primitives[mat_name]

    def prim(self, mat_name: str) -> PrimitiveBuffer:
        return self.primitives[mat_name]

    # --- Reusable hard-sci-fi geometry helpers with true meter-proportional UV0 ---
    def add_box(
        self,
        mat_name: str,
        center: np.ndarray,
        ex: np.ndarray, ey: np.ndarray, ez: np.ndarray,
        hx: float, hy: float, hz: float,
        uv_scale: float = 0.08,
        col: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        part_id: Optional[int] = None,
        uv_rect: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        """Oriented solid box with outward CCW faces and meter-scaled UV0 (or explicit uv_rect)."""
        pb = self.prim(mat_name)
        ex, ey, ez = normalize(ex), normalize(ey), normalize(ez)
        c = center
        dx, dy, dz = ex * hx, ey * hy, ez * hz
        # 8 corners
        v = [
            c - dx - dy - dz,  # 0: ---
            c + dx - dy - dz,  # 1: +--
            c + dx + dy - dz,  # 2: ++-
            c - dx + dy - dz,  # 3: -+-
            c - dx - dy + dz,  # 4: --+
            c + dx - dy + dz,  # 5: +-+
            c + dx + dy + dz,  # 6: +++
            c - dx + dy + dz,  # 7: -++
        ]
        # 6 faces with outward CCW winding & natural face spans
        faces = [
            (4, 5, 6, 7, 2 * hx, 2 * hy),  # +Z
            (1, 0, 3, 2, 2 * hx, 2 * hy),  # -Z
            (5, 1, 2, 6, 2 * hz, 2 * hy),  # +X
            (0, 4, 7, 3, 2 * hz, 2 * hy),  # -X
            (7, 6, 2, 3, 2 * hx, 2 * hz),  # +Y
            (0, 1, 5, 4, 2 * hx, 2 * hz),  # -Y
        ]
        for i0, i1, i2, i3, w_m, h_m in faces:
            if uv_rect is not None:
                u0, v0, u1, v1 = uv_rect
            else:
                u0, v0 = 0.0, 0.0
                u1, v1 = max(0.05, w_m * uv_scale), max(0.05, h_m * uv_scale)
            pb.add_quad(
                v[i0], v[i1], v[i2], v[i3],
                (u0, v0), (u1, v0), (u1, v1), (u0, v1),
                col=col, part_id=part_id,
            )

    def add_strut(
        self,
        mat_name: str,
        p0: np.ndarray, p1: np.ndarray,
        w_a: float, w_b: float,
        up_hint: Optional[np.ndarray] = None,
        uv_scale: float = 0.12,
        col: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        part_id: Optional[int] = None,
    ) -> None:
        d = p1 - p0
        length = float(np.linalg.norm(d))
        if length < 1e-6:
            return
        ez = d / length
        hint = up_hint if up_hint is not None else vec3(0.0, 0.0, 1.0)
        if abs(float(np.dot(ez, normalize(hint)))) > 0.94:
            hint = vec3(0.0, 1.0, 0.0) if abs(ez[1]) < 0.8 else vec3(1.0, 0.0, 0.0)
        ex = normalize(np.cross(hint, ez))
        ey = normalize(np.cross(ez, ex))
        self.add_box(mat_name, 0.5 * (p0 + p1), ex, ey, ez, 0.5 * w_a, 0.5 * w_b, 0.5 * length, uv_scale=uv_scale, col=col, part_id=part_id)

    def add_lofted_loop(
        self,
        mat_name: str,
        origin: np.ndarray,
        ex: np.ndarray, ey: np.ndarray, ez: np.ndarray,
        z0: float, z1: float,
        loop0: Sequence[Tuple[float, float]],
        loop1: Sequence[Tuple[float, float]],
        cap0: bool = False, cap1: bool = False,
        smooth_sides: bool = False,
        uv_scale: float = 0.05,
        col: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        part_id: Optional[int] = None,
        u_offset: float = 0.0,
        v_offset: float = 0.0,
    ) -> None:
        pb = self.prim(mat_name)
        n = len(loop0)
        ex, ey, ez = normalize(ex), normalize(ey), normalize(ez)
        p0s = [origin + ex * x + ey * y + ez * z0 for (x, y) in loop0]
        p1s = [origin + ex * x + ey * y + ez * z1 for (x, y) in loop1]
        dz_len = abs(z1 - z0)
        dv = max(0.04, dz_len * uv_scale)

        # Cumulative perimeter for clean seam-free UV u
        perim = [0.0]
        for i in range(n):
            nxt = (i + 1) % n
            seg = 0.5 * (float(np.linalg.norm(p0s[nxt] - p0s[i])) + float(np.linalg.norm(p1s[nxt] - p1s[i])))
            perim.append(perim[-1] + seg)

        # Outward radial normals for smooth sides if requested
        r_norms0 = [normalize(ex * x + ey * y) for (x, y) in loop0]
        r_norms1 = [normalize(ex * x + ey * y) for (x, y) in loop1]

        for i in range(n):
            nxt = (i + 1) % n
            u0 = u_offset + perim[i] * uv_scale
            u1 = u_offset + perim[nxt] * uv_scale
            v0 = v_offset
            v1 = v_offset + dv
            if smooth_sides:
                pb.add_quad(
                    p0s[i], p0s[nxt], p1s[nxt], p1s[i],
                    (u0, v0), (u1, v0), (u1, v1), (u0, v1),
                    col=col, n0=r_norms0[i], n1=r_norms0[nxt], n2=r_norms1[nxt], n3=r_norms1[i],
                    part_id=part_id,
                )
            else:
                pb.add_quad(
                    p0s[i], p0s[nxt], p1s[nxt], p1s[i],
                    (u0, v0), (u1, v0), (u1, v1), (u0, v1),
                    col=col, part_id=part_id,
                )

        if cap0:
            c0 = origin + ez * z0
            for i in range(n):
                nxt = (i + 1) % n
                pb.add_triangle(
                    c0, p0s[nxt], p0s[i],
                    (0.5, 0.5),
                    (0.5 + loop0[nxt][0] * uv_scale, 0.5 + loop0[nxt][1] * uv_scale),
                    (0.5 + loop0[i][0] * uv_scale, 0.5 + loop0[i][1] * uv_scale),
                    col=col, part_id=part_id,
                )
        if cap1:
            c1 = origin + ez * z1
            for i in range(n):
                nxt = (i + 1) % n
                pb.add_triangle(
                    c1, p1s[i], p1s[nxt],
                    (0.5, 0.5),
                    (0.5 + loop1[i][0] * uv_scale, 0.5 + loop1[i][1] * uv_scale),
                    (0.5 + loop1[nxt][0] * uv_scale, 0.5 + loop1[nxt][1] * uv_scale),
                    col=col, part_id=part_id,
                )

    def add_hollow_loft(
        self,
        mat_outer: str, mat_inner: str, mat_cap: str,
        origin: np.ndarray,
        ex: np.ndarray, ey: np.ndarray, ez: np.ndarray,
        z0: float, z1: float,
        out0: Sequence[Tuple[float, float]], out1: Sequence[Tuple[float, float]],
        in0: Sequence[Tuple[float, float]], in1: Sequence[Tuple[float, float]],
        cap0: bool = False, cap1: bool = False,
        smooth_sides: bool = False,
        uv_scale: float = 0.05,
        col_outer: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        col_inner: Tuple[float, float, float, float] = (0.72, 0.74, 0.78, 1.0),
        col_cap: Tuple[float, float, float, float] = (0.95, 0.95, 0.95, 1.0),
        part_id: Optional[int] = None,
    ) -> None:
        ex, ey, ez = normalize(ex), normalize(ey), normalize(ez)
        n = len(out0)
        po0 = [origin + ex * x + ey * y + ez * z0 for (x, y) in out0]
        po1 = [origin + ex * x + ey * y + ez * z1 for (x, y) in out1]
        pi0 = [origin + ex * x + ey * y + ez * z0 for (x, y) in in0]
        pi1 = [origin + ex * x + ey * y + ez * z1 for (x, y) in in1]

        # Outer wall (outward CCW)
        self.add_lofted_loop(
            mat_outer, origin, ex, ey, ez, z0, z1, out0, out1,
            cap0=False, cap1=False, smooth_sides=smooth_sides, uv_scale=uv_scale, col=col_outer, part_id=part_id,
        )
        # Inner wall (inward-facing CCW -> reverse quad order!)
        pb_in = self.prim(mat_inner)
        dz_len = abs(z1 - z0)
        dv = max(0.04, dz_len * uv_scale)
        perim_in = [0.0]
        for i in range(n):
            nxt = (i + 1) % n
            perim_in.append(perim_in[-1] + float(np.linalg.norm(pi0[nxt] - pi0[i])))
        rn_in0 = [normalize(-(ex * x + ey * y)) for (x, y) in in0]
        rn_in1 = [normalize(-(ex * x + ey * y)) for (x, y) in in1]
        for i in range(n):
            nxt = (i + 1) % n
            u0 = perim_in[i] * uv_scale
            u1 = perim_in[nxt] * uv_scale
            if smooth_sides:
                pb_in.add_quad(
                    pi0[nxt], pi0[i], pi1[i], pi1[nxt],
                    (u1, 0.0), (u0, 0.0), (u0, dv), (u1, dv),
                    col=col_inner, n0=rn_in0[nxt], n1=rn_in0[i], n2=rn_in1[i], n3=rn_in1[nxt],
                    part_id=part_id,
                )
            else:
                pb_in.add_quad(
                    pi0[nxt], pi0[i], pi1[i], pi1[nxt],
                    (u1, 0.0), (u0, 0.0), (u0, dv), (u1, dv),
                    col=col_inner, part_id=part_id,
                )

        # Annular end caps
        pb_cap = self.prim(mat_cap)
        if cap0:
            for i in range(n):
                nxt = (i + 1) % n
                pb_cap.add_quad(
                    po0[nxt], po0[i], pi0[i], pi0[nxt],
                    (0.5 + out0[nxt][0] * uv_scale, 0.5 + out0[nxt][1] * uv_scale),
                    (0.5 + out0[i][0] * uv_scale, 0.5 + out0[i][1] * uv_scale),
                    (0.5 + in0[i][0] * uv_scale, 0.5 + in0[i][1] * uv_scale),
                    (0.5 + in0[nxt][0] * uv_scale, 0.5 + in0[nxt][1] * uv_scale),
                    col=col_cap, part_id=part_id,
                )
        if cap1:
            for i in range(n):
                nxt = (i + 1) % n
                pb_cap.add_quad(
                    po1[i], po1[nxt], pi1[nxt], pi1[i],
                    (0.5 + out1[i][0] * uv_scale, 0.5 + out1[i][1] * uv_scale),
                    (0.5 + out1[nxt][0] * uv_scale, 0.5 + out1[nxt][1] * uv_scale),
                    (0.5 + in1[nxt][0] * uv_scale, 0.5 + in1[nxt][1] * uv_scale),
                    (0.5 + in1[i][0] * uv_scale, 0.5 + in1[i][1] * uv_scale),
                    col=col_cap, part_id=part_id,
                )

    def add_revolved_profile_segment(
        self,
        th0: float, th1: float,
        profile: Sequence[Tuple[float, float]],
        edge_mats: Sequence[Tuple[str, Tuple[float, float, float, float]]],
        uv_scale: float = 0.045,
        u_start: float = 0.0,
        u_end: float = 1.0,
        smooth_circ: bool = True,
        cap_start: bool = False, cap_end: bool = False,
        cap_mat: str = "mat_graphite",
        cap_col: Tuple[float, float, float, float] = (0.85, 0.85, 0.88, 1.0),
        part_id: int = 0,
    ) -> None:
        """Sweep a closed CCW (r, z) polygon around +Z from th0 to th1 with clean meter-scaled UVs."""
        c0, s0 = math.cos(th0), math.sin(th0)
        c1, s1 = math.cos(th1), math.sin(th1)
        m = len(profile)

        # Cumulative profile edge lengths for V coordinate
        plen = [0.0]
        for k in range(m):
            rA, zA = profile[k]
            rB, zB = profile[(k + 1) % m]
            plen.append(plen[-1] + math.hypot(rB - rA, zB - zA))

        p0s = [vec3(r * c0, r * s0, z) for (r, z) in profile]
        p1s = [vec3(r * c1, r * s1, z) for (r, z) in profile]

        for k in range(m):
            kn = (k + 1) % m
            mat_name, col = edge_mats[k]
            pb = self.prim(mat_name)
            rA, zA = profile[k]
            rB, zB = profile[kn]
            dr = rB - rA
            dz = zB - zA
            elen = math.hypot(dr, dz)
            if elen < 1e-8:
                continue
            # Outward normal in (r, z) plane for CCW profile: (+dz, -dr)
            nr = dz / elen
            nz = -dr / elen
            n_th0 = vec3(nr * c0, nr * s0, nz)
            n_th1 = vec3(nr * c1, nr * s1, nz)

            # Circumferential arc length for real-meter UV scaling
            r_mid = 0.5 * (rA + rB)
            arc_u0 = th0 * r_mid * uv_scale
            arc_u1 = th1 * r_mid * uv_scale
            v0 = plen[k] * uv_scale
            v1 = plen[k + 1] * uv_scale

            # Winding: p0s[k] -> p1s[k] -> p1s[kn] -> p0s[kn]
            if smooth_circ:
                pb.add_quad(
                    p0s[k], p1s[k], p1s[kn], p0s[kn],
                    (arc_u0, v0), (arc_u1, v0), (arc_u1, v1), (arc_u0, v1),
                    col=col, n0=n_th0, n1=n_th1, n2=n_th1, n3=n_th0, part_id=part_id,
                )
            else:
                pb.add_quad(
                    p0s[k], p1s[k], p1s[kn], p0s[kn],
                    (arc_u0, v0), (arc_u1, v0), (arc_u1, v1), (arc_u0, v1),
                    col=col, part_id=part_id,
                )

        if cap_start or cap_end:
            pb_cap = self.prim(cap_mat)
            r_cen = sum(p[0] for p in profile) / m
            z_cen = sum(p[1] for p in profile) / m
            if cap_start:
                cen0 = vec3(r_cen * c0, r_cen * s0, z_cen)
                for k in range(m):
                    kn = (k + 1) % m
                    pb_cap.add_triangle(
                        cen0, p0s[kn], p0s[k],
                        (0.5, 0.5),
                        (0.5 + (profile[kn][0] - r_cen) * uv_scale, 0.5 + (profile[kn][1] - z_cen) * uv_scale),
                        (0.5 + (profile[k][0] - r_cen) * uv_scale, 0.5 + (profile[k][1] - z_cen) * uv_scale),
                        col=cap_col, part_id=part_id,
                    )
            if cap_end:
                cen1 = vec3(r_cen * c1, r_cen * s1, z_cen)
                for k in range(m):
                    kn = (k + 1) % m
                    pb_cap.add_triangle(
                        cen1, p1s[k], p1s[kn],
                        (0.5, 0.5),
                        (0.5 + (profile[k][0] - r_cen) * uv_scale, 0.5 + (profile[k][1] - z_cen) * uv_scale),
                        (0.5 + (profile[kn][0] - r_cen) * uv_scale, 0.5 + (profile[kn][1] - z_cen) * uv_scale),
                        col=cap_col, part_id=part_id,
                    )

    # --- Binary glTF 2.0 (.glb) Exporter with Embedded PNG PBR Textures ---
    def to_glb_bytes(self, embed_textures: bool = True, extras: Optional[Dict] = None) -> Tuple[bytes, Dict]:
        bin_chunks = bytearray()
        buffer_views: List[Dict] = []
        accessors: List[Dict] = []
        images: List[Dict] = []
        textures: List[Dict] = []
        samplers: List[Dict] = []
        gltf_materials: List[Dict] = []
        gltf_primitives: List[Dict] = []

        def align4() -> None:
            pad = (-len(bin_chunks)) % 4
            if pad:
                bin_chunks.extend(b"\x00" * pad)

        def push_bv(raw: bytes, target: Optional[int] = None) -> int:
            align4()
            off = len(bin_chunks)
            bin_chunks.extend(raw)
            bv: Dict = {"buffer": 0, "byteOffset": off, "byteLength": len(raw)}
            if target is not None:
                bv["target"] = target
            idx = len(buffer_views)
            buffer_views.append(bv)
            return idx

        def push_accessor(arr: np.ndarray, comp_type: int, acc_type: str, target: int, include_minmax: bool = False) -> int:
            raw = arr.tobytes()
            bv_idx = push_bv(raw, target=target)
            acc: Dict = {
                "bufferView": bv_idx,
                "componentType": comp_type,
                "count": int(arr.shape[0]),
                "type": acc_type,
            }
            if include_minmax and arr.shape[0] > 0:
                if arr.ndim == 1:
                    acc["min"] = [float(arr.min())]
                    acc["max"] = [float(arr.max())]
                else:
                    acc["min"] = [float(x) for x in arr.min(axis=0)]
                    acc["max"] = [float(x) for x in arr.max(axis=0)]
            idx = len(accessors)
            accessors.append(acc)
            return idx

        # Deduplicate embedded images by Path
        path_to_tex_idx: Dict[Path, int] = {}
        if embed_textures:
            samplers.append({
                "magFilter": 9729,   # LINEAR
                "minFilter": 9987,   # LINEAR_MIPMAP_LINEAR
                "wrapS": 10497,      # REPEAT
                "wrapT": 10497,      # REPEAT
            })

        def add_image_tex(png_path: Optional[Path]) -> Optional[int]:
            if png_path is None:
                return None
            p = png_path.resolve()
            if p in path_to_tex_idx:
                return path_to_tex_idx[p]
            if embed_textures:
                raw = p.read_bytes()
                bv_idx = push_bv(raw, target=None)
                img_idx = len(images)
                images.append({"bufferView": bv_idx, "mimeType": "image/png", "name": p.stem})
                tex_idx = len(textures)
                textures.append({"sampler": 0, "source": img_idx, "name": p.stem})
            else:
                img_idx = len(images)
                images.append({"uri": p.name, "mimeType": "image/png", "name": p.stem})
                tex_idx = len(textures)
                textures.append({"source": img_idx, "name": p.stem})
            path_to_tex_idx[p] = tex_idx
            return tex_idx

        active_mat_indices: Dict[str, int] = {}
        for mname in self.material_order:
            pb = self.primitives[mname]
            if len(pb.indices) == 0:
                continue
            mdef = self.materials[mname]
            pbr: Dict = {
                "baseColorFactor": mdef["base_color_factor"],
                "metallicFactor": mdef["metallic_factor"],
                "roughnessFactor": mdef["roughness_factor"],
            }
            bc_t = add_image_tex(mdef["base_color_png"])
            mr_t = add_image_tex(mdef["metal_rough_png"])
            nm_t = add_image_tex(mdef["normal_png"])
            em_t = add_image_tex(mdef["emissive_png"])
            if bc_t is not None:
                pbr["baseColorTexture"] = {"index": bc_t}
            if mr_t is not None:
                pbr["metallicRoughnessTexture"] = {"index": mr_t}

            gmat: Dict = {
                "name": mname,
                "pbrMetallicRoughness": pbr,
                "doubleSided": mdef["double_sided"],
            }
            if nm_t is not None:
                gmat["normalTexture"] = {"index": nm_t, "scale": 1.0}
            if em_t is not None:
                gmat["emissiveTexture"] = {"index": em_t}
                gmat["emissiveFactor"] = mdef["emissive_factor"]
            elif any(v > 0.0 for v in mdef["emissive_factor"]):
                gmat["emissiveFactor"] = mdef["emissive_factor"]

            mat_idx = len(gltf_materials)
            gltf_materials.append(gmat)
            active_mat_indices[mname] = mat_idx

        total_verts = 0
        total_tris = 0
        all_pos_min = np.array([1e18, 1e18, 1e18], dtype=np.float64)
        all_pos_max = np.array([-1e18, -1e18, -1e18], dtype=np.float64)

        for mname in self.material_order:
            if mname not in active_mat_indices:
                continue
            pb = self.primitives[mname]
            pos = np.asarray(pb.positions, dtype=np.float32)
            nrm = np.asarray(pb.normals, dtype=np.float32)
            tan = np.asarray(pb.tangents, dtype=np.float32)
            uv = np.asarray(pb.uvs, dtype=np.float32)
            col = np.asarray(pb.colors, dtype=np.float32)
            pid = np.asarray(pb.part_ids, dtype=np.float32)
            idx_max = int(max(pb.indices))
            if idx_max < 65535:
                idx_arr = np.asarray(pb.indices, dtype=np.uint16)
                idx_comp = 5123
            else:
                idx_arr = np.asarray(pb.indices, dtype=np.uint32)
                idx_comp = 5125

            pos_acc = push_accessor(pos, 5126, "VEC3", 34962, include_minmax=True)
            nrm_acc = push_accessor(nrm, 5126, "VEC3", 34962)
            tan_acc = push_accessor(tan, 5126, "VEC4", 34962)
            uv_acc = push_accessor(uv, 5126, "VEC2", 34962, include_minmax=True)
            col_acc = push_accessor(col, 5126, "VEC4", 34962)
            pid_acc = push_accessor(pid, 5126, "SCALAR", 34962, include_minmax=True)
            idx_acc = push_accessor(idx_arr, idx_comp, "SCALAR", 34963)

            gltf_primitives.append({
                "attributes": {
                    "POSITION": pos_acc,
                    "NORMAL": nrm_acc,
                    "TANGENT": tan_acc,
                    "TEXCOORD_0": uv_acc,
                    "COLOR_0": col_acc,
                    "_PART_ID": pid_acc,
                },
                "indices": idx_acc,
                "material": active_mat_indices[mname],
                "mode": 4,
            })
            total_verts += int(pos.shape[0])
            total_tris += int(len(pb.indices) // 3)
            all_pos_min = np.minimum(all_pos_min, pos.min(axis=0))
            all_pos_max = np.maximum(all_pos_max, pos.max(axis=0))

        align4()
        gltf: Dict = {
            "asset": {
                "version": "2.0",
                "generator": "Starfire H2A Parametric glTF 2.0 Exporter",
            },
            "scene": 0,
            "scenes": [{"name": self.name, "nodes": [0]}],
            "nodes": [{"name": self.name, "mesh": 0}],
            "meshes": [{"name": self.name, "primitives": gltf_primitives}],
            "materials": gltf_materials,
            "accessors": accessors,
            "bufferViews": buffer_views,
            "buffers": [{"byteLength": len(bin_chunks)}],
        }
        if samplers:
            gltf["samplers"] = samplers
        if images:
            gltf["images"] = images
        if textures:
            gltf["textures"] = textures
        if extras:
            gltf["extras"] = extras

        json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        jpad = (-len(json_bytes)) % 4
        if jpad:
            json_bytes += b" " * jpad

        total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_chunks)
        header = struct.pack("<III", 0x46546C67, 2, total_len)
        jhdr = struct.pack("<II", len(json_bytes), 0x4E4F534A)
        bhdr = struct.pack("<II", len(bin_chunks), 0x004E4942)
        glb = header + jhdr + json_bytes + bhdr + bytes(bin_chunks)

        stats = {
            "name": self.name,
            "bytes": len(glb),
            "vertices": total_verts,
            "triangles": total_tris,
            "primitives": len(gltf_primitives),
            "materials": [m["name"] for m in gltf_materials],
            "embedded_images": len(images),
            "bounds_min": [round(float(x), 4) for x in all_pos_min],
            "bounds_max": [round(float(x), 4) for x in all_pos_max],
        }
        return glb, stats
