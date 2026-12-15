#!/usr/bin/env python3
"""
Starfire H5 — Float64 Analytical Ray-Sphere Planet, Atmosphere & 3D Starfield Renderer.

Faithful float64 NumPy implementation of exp_elevator_h4b/web/shaders/planet_ray_sphere.frag.glsl
so Shot 1 (Global L0, normalized R_eq = 1.0) and Shot 2 (Mid-Orbit, true physical R_eq = 6,378 km @ h = 842 km)
share 100% consistent planet surface albedo (planet_albedo_land.webp), Rayleigh/Mie atmospheric halo,
Fresnel cyan-blue limb, orbital cloud deck, nightside coastal city glow, and 3D world-locked starfield
with untouched H4b footage — with ZERO float32 jitter across 5 orders of magnitude.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional, Sequence, Tuple

import numpy as np
from PIL import Image


def _normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-12), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _hash31(p: np.ndarray) -> np.ndarray:
    # Matches GLSL hash31(vec3)
    px = np.mod(p[..., 0] * 443.897, 1.0)
    py = np.mod(p[..., 1] * 441.423, 1.0)
    pz = np.mod(p[..., 2] * 437.195, 1.0)
    dotv = px * (py + 19.19) + py * (pz + 19.19) + pz * (px + 19.19)
    px = px + dotv
    py = py + dotv
    pz = pz + dotv
    return np.mod((px + py) * pz, 1.0)


def _vnoise3(p: np.ndarray) -> np.ndarray:
    i = np.floor(p)
    f = p - i
    u = f * f * (3.0 - 2.0 * f)
    n000 = _hash31(i)
    n100 = _hash31(i + np.array([1.0, 0.0, 0.0]))
    n010 = _hash31(i + np.array([0.0, 1.0, 0.0]))
    n110 = _hash31(i + np.array([1.0, 1.0, 0.0]))
    n001 = _hash31(i + np.array([0.0, 0.0, 1.0]))
    n101 = _hash31(i + np.array([1.0, 0.0, 1.0]))
    n011 = _hash31(i + np.array([0.0, 1.0, 1.0]))
    n111 = _hash31(i + np.array([1.0, 1.0, 1.0]))
    nx00 = n000 + (n100 - n000) * u[..., 0]
    nx10 = n010 + (n110 - n010) * u[..., 0]
    nx01 = n001 + (n101 - n001) * u[..., 0]
    nx11 = n011 + (n111 - n011) * u[..., 0]
    nxy0 = nx00 + (nx10 - nx00) * u[..., 1]
    nxy1 = nx01 + (nx11 - nx01) * u[..., 1]
    return nxy0 + (nxy1 - nxy0) * u[..., 2]


def _fbm3(p: np.ndarray, octaves: int = 4) -> np.ndarray:
    v = 0.52 * _vnoise3(p)
    if octaves >= 2:
        v = v + 0.26 * _vnoise3(p * 2.06 + np.array([3.1, 7.4, 2.7]))
    if octaves >= 3:
        v = v + 0.14 * _vnoise3(p * 4.18 + np.array([11.3, 1.9, 6.2]))
    if octaves >= 4:
        v = v + 0.08 * _vnoise3(p * 8.31 + np.array([5.7, 13.1, 9.4]))
    return v


def _bayer4_grid(h: int, w: int) -> np.ndarray:
    b4 = np.array([
        [0, 8, 2, 10],
        [12, 4, 14, 6],
        [3, 11, 1, 9],
        [15, 7, 13, 5],
    ], dtype=np.float32)
    b4 = (b4 + 0.5) / 16.0
    yy = np.arange(h) % 4
    xx = np.arange(w) % 4
    return b4[yy[:, None], xx[None, :]]


def build_equatorial_planet_basis(
    anchor_out_sf: Sequence[float] = (0.0, 1.0, 0.0),
    spin_axis_sf: Sequence[float] = (-0.906308, 0.0, -0.422618),
    anchor_lon_deg: float = 0.0,
) -> np.ndarray:
    """
    Build 3x3 orthogonal rotation matrix R_world_to_planet so that:
      - planet local +Y is the true planetary North spin axis (spin_axis_sf)
      - anchor_out_sf (+Y world) lies STRICTLY on planet equator (local y = 0, lat = 0.000 deg)
      - anchor_out_sf maps to planet longitude = anchor_lon_deg (default 0.0 deg -> u = 0.50 on albedo)
    """
    p_y = np.array(spin_axis_sf, dtype=np.float64)
    p_y = p_y / np.linalg.norm(p_y)
    a = np.array(anchor_out_sf, dtype=np.float64)
    # Remove any numerical projection onto spin axis so equator orthogonality is exact
    a = a - np.dot(a, p_y) * p_y
    a = a / np.linalg.norm(a)
    # In shader: lon = atan2(sn.x, sn.z), u = fract(lon / 2pi + 0.5) -> lon=0 => sn=(0,0,1)
    # Rotate around p_y by -anchor_lon_deg so world anchor maps to (sin(lon), 0, cos(lon))
    p_x0 = np.cross(p_y, a)
    p_x0 = p_x0 / np.linalg.norm(p_x0)
    p_z0 = a
    # Basis rows map world vector v -> planet local sn = R @ v
    # If anchor_lon_deg != 0, rotate (p_x, p_z) about p_y
    rad = math.radians(anchor_lon_deg)
    c, s = math.cos(rad), math.sin(rad)
    p_x = c * p_x0 + s * p_z0
    p_z = -s * p_x0 + c * p_z0
    return np.stack([p_x, p_y, p_z], axis=0)


def build_h4b_local_basis(tilt_rad: float = 0.22, rot_y_rad: float = 0.16) -> np.ndarray:
    """Exact matrix matching H4b planet_ray_sphere.frag.glsl invTiltAndRot(v, tilt, rotY)."""
    ct, st = math.cos(tilt_rad), math.sin(tilt_rad)
    cr, sr = math.cos(rot_y_rad), math.sin(rot_y_rad)
    r_tilt = np.array([
        [1.0, 0.0, 0.0],
        [0.0, ct, st],
        [0.0, -st, ct],
    ], dtype=np.float64)
    r_rot = np.array([
        [cr, 0.0, -sr],
        [0.0, 1.0, 0.0],
        [sr, 0.0, cr],
    ], dtype=np.float64)
    return r_rot @ r_tilt


class PlanetRaySphereRenderer:
    def __init__(self, albedo_path: Path):
        im = Image.open(albedo_path).convert("RGB")
        self.albedo = np.asarray(im, dtype=np.float32) / 255.0
        self.tex_h, self.tex_w, _ = self.albedo.shape
        # Precompute gentle coastal land signal for night city lights
        c = self.albedo
        min_c = np.minimum(c[..., 0], np.minimum(c[..., 1], c[..., 2]))
        land_sig = np.maximum(c[..., 1] - c[..., 2] * 0.92, c[..., 0] - c[..., 2] * 0.86)
        v_grid = np.linspace(0.0, 1.0, self.tex_h, dtype=np.float32)[:, None]
        abs_sny = np.abs(np.sin((0.5 - v_grid) * math.pi))
        polar_mask = _smoothstep(0.76, 0.88, abs_sny)
        is_ice = np.maximum(_smoothstep(0.60, 0.78, min_c), polar_mask * _smoothstep(0.45, 0.65, min_c))
        is_land = _smoothstep(0.02, 0.11, land_sig) * (1.0 - is_ice)
        # Coastal edge detection via shifted land averages
        sh = max(1, int(round(0.0055 * self.tex_w)))
        sv = max(1, int(round(0.0095 * self.tex_h)))
        n_land = 0.25 * (
            np.roll(is_land, sh, axis=1)
            + np.roll(is_land, -sh, axis=1)
            + np.roll(is_land, sv, axis=0)
            + np.roll(is_land, -sv, axis=0)
        )
        self.is_land_tex = is_land.astype(np.float32)
        self.is_ice_tex = is_ice.astype(np.float32)
        self.habitable_tex = (is_land * (1.0 - is_ice) * (1.0 - polar_mask)).astype(np.float32)
        self.coast_tex = (is_land * _smoothstep(0.08, 0.72, 1.0 - n_land)).astype(np.float32)

    def _sample_bilinear(self, tex: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
        # u wraps [0,1), v clamps [0,1]
        x = np.mod(u, 1.0) * self.tex_w - 0.5
        y = np.clip(v, 0.001, 0.999) * self.tex_h - 0.5
        x0 = np.floor(x).astype(np.int32)
        y0 = np.floor(y).astype(np.int32)
        fx = (x - x0).astype(np.float32)
        fy = (y - y0).astype(np.float32)
        x0 = x0 % self.tex_w
        x1 = (x0 + 1) % self.tex_w
        y0 = np.clip(y0, 0, self.tex_h - 1)
        y1 = np.clip(y0 + 1, 0, self.tex_h - 1)
        if tex.ndim == 3:
            fx = fx[..., None]
            fy = fy[..., None]
        c00 = tex[y0, x0]
        c10 = tex[y0, x1]
        c01 = tex[y1, x0]
        c11 = tex[y1, x1]
        return (c00 * (1.0 - fx) + c10 * fx) * (1.0 - fy) + (c01 * (1.0 - fx) + c11 * fx) * fy

    def _eval_starfield_3d(self, ray_dir: np.ndarray, star_zone: np.ndarray, u_time: float = 0.0) -> np.ndarray:
        # Faithful port of evalStarfield3D in planet_ray_sphere.frag.glsl
        axis = np.array([-0.34, 0.82, 0.28], dtype=np.float64)
        axis /= np.linalg.norm(axis)
        band_axis = np.sum(ray_dir * axis, axis=-1)
        band = np.exp(-((band_axis + 0.06) * 3.8) ** 2).astype(np.float32)
        c0 = np.array([0.007, 0.013, 0.030], dtype=np.float32)
        c1 = np.array([0.017, 0.030, 0.058], dtype=np.float32)
        space_col = c0 + (c1 - c0) * (band * 0.58)[..., None]

        # Cube face projection
        ad = np.abs(ray_dir)
        mx = (ad[..., 0] >= ad[..., 1]) & (ad[..., 0] >= ad[..., 2])
        my = (~mx) & (ad[..., 1] >= ad[..., 2])
        mz = (~mx) & (~my)

        face_u = np.zeros(ray_dir.shape[:2], dtype=np.float32)
        face_v = np.zeros(ray_dir.shape[:2], dtype=np.float32)
        face_id = np.zeros(ray_dir.shape[:2], dtype=np.float32)

        face_u[mx] = (ray_dir[mx, 1] / np.maximum(ad[mx, 0], 1e-4)).astype(np.float32)
        face_v[mx] = (ray_dir[mx, 2] / np.maximum(ad[mx, 0], 1e-4)).astype(np.float32)
        face_id[mx] = np.where(ray_dir[mx, 0] > 0.0, 1.0, 2.0)

        face_u[my] = (ray_dir[my, 0] / np.maximum(ad[my, 1], 1e-4)).astype(np.float32)
        face_v[my] = (ray_dir[my, 2] / np.maximum(ad[my, 1], 1e-4)).astype(np.float32)
        face_id[my] = np.where(ray_dir[my, 1] > 0.0, 3.0, 4.0)

        face_u[mz] = (ray_dir[mz, 0] / np.maximum(ad[mz, 2], 1e-4)).astype(np.float32)
        face_v[mz] = (ray_dir[mz, 1] / np.maximum(ad[mz, 2], 1e-4)).astype(np.float32)
        face_id[mz] = np.where(ray_dir[mz, 2] > 0.0, 5.0, 6.0)

        cpx_x = (face_u * 0.5 + 0.5) * 1440.0
        cpx_y = (face_v * 0.5 + 0.5) * 1440.0

        # Layer 1
        cell1_x = np.floor(cpx_x / 18.0)
        cell1_y = np.floor(cpx_y / 18.0)
        loc1_x = cpx_x - cell1_x * 18.0
        loc1_y = cpx_y - cell1_y * 18.0
        h1 = _hash31(np.stack([cell1_x, cell1_y, face_id * 7.3 + 3.1], axis=-1)).astype(np.float32)
        m1 = (h1 > 0.52) & (star_zone > 0.001)
        if np.any(m1):
            sp1_x = 2.5 + np.mod(h1[m1] * 37.3, 1.0) * 13.0
            sp1_y = 2.5 + np.mod(h1[m1] * 91.7, 1.0) * 13.0
            d1 = np.hypot(loc1_x[m1] - sp1_x, loc1_y[m1] - sp1_y)
            is_px1 = 1.0 - _smoothstep(0.32, 1.05, d1)
            mag1 = _smoothstep(0.52, 0.98, h1[m1])
            tw1 = 0.84 + 0.16 * np.sin(u_time * 0.62831853 * (2.0 + np.floor(np.mod(h1[m1] * 53.0, 1.0) * 3.0)) + h1[m1] * 42.0)
            t1 = np.mod(h1[m1] * 17.9, 1.0)[:, None]
            col1 = np.array([0.74, 0.86, 1.0], dtype=np.float32) * (1.0 - t1) + np.array([1.0, 0.93, 0.78], dtype=np.float32) * t1
            space_col[m1] += col1 * (is_px1 * mag1 * tw1 * 0.56 * star_zone[m1])[:, None]

        # Layer 2
        sx = cpx_x + 17.0
        sy = cpx_y + 29.0
        cell2_x = np.floor(sx / 48.0)
        cell2_y = np.floor(sy / 48.0)
        loc2_x = sx - cell2_x * 48.0
        loc2_y = sy - cell2_y * 48.0
        h2 = _hash31(np.stack([cell2_x, cell2_y, face_id * 13.1 + 9.7], axis=-1)).astype(np.float32)
        m2 = (h2 > 0.72) & (star_zone > 0.001)
        if np.any(m2):
            sp2_x = 5.0 + np.mod(h2[m2] * 43.1, 1.0) * 38.0
            sp2_y = 5.0 + np.mod(h2[m2] * 83.9, 1.0) * 38.0
            dvx = np.abs(loc2_x[m2] - sp2_x)
            dvy = np.abs(loc2_y[m2] - sp2_y)
            core2 = 1.0 - _smoothstep(0.32, 1.15, np.hypot(dvx, dvy))
            cross2 = (np.exp(-dvx * 1.15) * np.exp(-dvy * 4.0) + np.exp(-dvy * 1.15) * np.exp(-dvx * 4.0)) * 0.20 * (h2[m2] >= 0.88)
            tw2 = 0.88 + 0.12 * np.sin(u_time * 0.62831853 * (2.0 + np.floor(np.mod(h2[m2] * 29.0, 1.0) * 2.0)) + h2[m2] * 31.0)
            t2 = np.mod(h2[m2] * 23.3, 1.0)[:, None]
            col2 = np.array([0.82, 0.92, 1.0], dtype=np.float32) * (1.0 - t2) + np.array([1.0, 0.94, 0.82], dtype=np.float32) * t2
            space_col[m2] += col2 * (np.minimum(1.0, core2 + cross2) * tw2 * 0.74 * star_zone[m2])[:, None]

        return space_col

    def render(
        self,
        width: int,
        height: int,
        cam_pos: Sequence[float],
        cam_tgt: Sequence[float],
        fov_v_deg: float,
        planet_center: Sequence[float],
        planet_radius: float,
        sun_dir_world: Sequence[float] = (0.780146, 0.340064, 0.525098),
        world_to_planet_mat: Optional[np.ndarray] = None,
        cam_up: Sequence[float] = (0.0, 1.0, 0.0),
        city_intensity: float = 0.85,
        cloud_opacity: float = 0.68,
        desat_amount: float = 0.24,
        atmo_halo_rgb: Sequence[float] = (0.24, 0.62, 1.0),
        rim_rgb: Sequence[float] = (0.28, 0.68, 1.0),
        night_city_tint: Sequence[float] = (1.0, 0.78, 0.36),
        u_time: float = 0.0,
        return_depth: bool = False,
        horizon_atmo_gain: float = 1.0,
    ) -> Tuple[np.ndarray, Optional[np.ndarray]]:
        """
        Render sRGB uint8 [H, W, 3] planet + atmosphere + 3D starfield in strict float64 geometry.
        Optionally returns hit depth [H, W] float64 (inf on sky miss) for exact 3D foreground occlusion.
        """
        pos = np.array(cam_pos, dtype=np.float64)
        tgt = np.array(cam_tgt, dtype=np.float64)
        up = np.array(cam_up, dtype=np.float64)
        fwd = tgt - pos
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, up)
        right /= np.linalg.norm(right)
        cup = np.cross(right, fwd)

        sun_dir = np.array(sun_dir_world, dtype=np.float64)
        sun_dir /= np.linalg.norm(sun_dir)

        aspect = float(width) / float(height)
        tan_hfov = math.tan(math.radians(fov_v_deg * 0.5))

        # Pixel center NDC coordinates (OpenGL/WebGL convention: y=+1 top, y=-1 bottom)
        xs = ((np.arange(width, dtype=np.float64) + 0.5) / width) * 2.0 - 1.0
        ys = 1.0 - ((np.arange(height, dtype=np.float64) + 0.5) / height) * 2.0
        gx, gy = np.meshgrid(xs, ys)

        ray_dir = (
            fwd[None, None, :]
            + right[None, None, :] * (gx * aspect * tan_hfov)[..., None]
            + cup[None, None, :] * (gy * tan_hfov)[..., None]
        )
        ray_dir = _normalize(ray_dir)

        p_center = np.array(planet_center, dtype=np.float64)
        R = float(planet_radius)
        oc = pos - p_center
        cam_dist = float(np.linalg.norm(oc))
        up_planet = oc / max(cam_dist, 1e-12)

        b = np.sum(ray_dir * oc[None, None, :], axis=-1)
        c = float(np.dot(oc, oc) - R * R)
        disc = b * b - c

        sin_ah = min(max(R / max(cam_dist, R + 1e-9), 0.0), 0.9999995)
        cos_ah = math.sqrt(max(1.0 - sin_ah * sin_ah, 0.0))
        alpha_h = math.asin(sin_ah)
        alpha = np.arccos(np.clip(np.sum(ray_dir * (-up_planet)[None, None, :], axis=-1), -1.0, 1.0))
        elev_angle = (alpha - alpha_h).astype(np.float32)

        # Limb tangent sun factor
        dot_up = np.sum(ray_dir * up_planet[None, None, :], axis=-1, keepdims=True)
        horiz_vec = ray_dir - up_planet[None, None, :] * dot_up
        h_len = np.linalg.norm(horiz_vec, axis=-1, keepdims=True)
        fallback = np.array([up_planet[2], 0.0, -up_planet[0]], dtype=np.float64)
        if np.linalg.norm(fallback) < 1e-5:
            fallback = np.array([1.0, 0.0, 0.0], dtype=np.float64)
        fallback /= np.linalg.norm(fallback)
        horiz_dir = np.where(h_len > 1e-6, horiz_vec / np.maximum(h_len, 1e-12), fallback[None, None, :])
        limb_norm = _normalize(up_planet[None, None, :] * sin_ah + horiz_dir * cos_ah)
        limb_sun = np.clip(np.sum(limb_norm * sun_dir[None, None, :], axis=-1) * 0.74 + 0.36, 0.06, 1.0).astype(np.float32)

        atmo_halo = np.array(atmo_halo_rgb, dtype=np.float32)
        atmo_tint = atmo_halo * 0.72 + np.array([0.54, 0.68, 0.84], dtype=np.float32) * 0.28
        rim_base = np.array(rim_rgb, dtype=np.float32)
        rim_tint = rim_base * 0.75 + np.array([0.56, 0.72, 0.88], dtype=np.float32) * 0.25

        # Adaptive halo angular thickness: thinner in radians when planet is small (Global L0), matching H4b at LEO
        scale_halo = float(np.clip(alpha_h / math.radians(62.0), 0.28, 1.0))
        star_zone = _smoothstep(0.016 * scale_halo, 0.072 * scale_halo, elev_angle)
        space_col = self._eval_starfield_3d(ray_dir, star_zone, u_time=u_time)

        out_col = np.zeros((height, width, 3), dtype=np.float32)
        depth_out = np.full((height, width), np.inf, dtype=np.float64) if return_depth else None

        hit_mask = disc >= 0.0
        t_hit = np.full((height, width), -1.0, dtype=np.float64)
        t_hit[hit_mask] = -b[hit_mask] - np.sqrt(np.maximum(disc[hit_mask], 0.0))
        hit_mask = hit_mask & (t_hit > 0.0)
        miss_mask = ~hit_mask

        # Miss pixels: space + curved blue atmospheric halo
        if np.any(miss_mask):
            ep = np.maximum(0.0, elev_angle[miss_mask])
            halo_core = np.exp(-ep / (0.0165 * scale_halo)) * 0.82
            halo_outer = np.exp(-ep / (0.0520 * scale_halo)) * 0.16
            halo = (halo_core + halo_outer) * _smoothstep(0.32 * scale_halo, 0.0, ep) * float(horizon_atmo_gain)
            out_col[miss_mask] = space_col[miss_mask] + atmo_tint[None, :] * (halo * limb_sun[miss_mask])[:, None]

        # Hit pixels: planet surface + clouds + twilight + city lights + Fresnel rim + anti-aliased limb
        if np.any(hit_mask):
            if depth_out is not None:
                depth_out[hit_mask] = t_hit[hit_mask]
            r_h = ray_dir[hit_mask]
            th = t_hit[hit_mask]
            hit_pos = pos[None, :] + r_h * th[:, None]
            n = _normalize(hit_pos - p_center[None, :])
            view_dir = -r_h

            mat = world_to_planet_mat if world_to_planet_mat is not None else build_equatorial_planet_basis()
            sn = _normalize(n @ mat.T)

            lon = np.arctan2(sn[:, 0], sn[:, 2])
            lat = np.arcsin(np.clip(sn[:, 1], -1.0, 1.0))
            eq_u = np.mod(lon / (2.0 * math.pi) + 0.5, 1.0).astype(np.float32)
            eq_v = np.clip(0.5 - lat / math.pi, 0.002, 0.998).astype(np.float32)

            surf_col = self._sample_bilinear(self.albedo, eq_u, eq_v)
            is_land = self._sample_bilinear(self.is_land_tex, eq_u, eq_v)
            is_ice = self._sample_bilinear(self.is_ice_tex, eq_u, eq_v)
            habitable = self._sample_bilinear(self.habitable_tex, eq_u, eq_v)
            coast_w = self._sample_bilinear(self.coast_tex, eq_u, eq_v)

            # Orbital atmospheric desaturation (exact H4b shader formula)
            surf_lum = surf_col[:, 0] * 0.299 + surf_col[:, 1] * 0.587 + surf_col[:, 2] * 0.114
            desat_col = np.stack([surf_lum * 0.86, surf_lum * 0.96, surf_lum * 1.12], axis=-1)
            surf_col = surf_col * (1.0 - desat_amount) + desat_col * desat_amount

            # Orbital cloud deck (vectorized 3-octave FBM matching H4b style)
            c_rot = math.cos(0.04)
            s_rot = math.sin(0.04)
            sn_c = np.stack([
                sn[:, 0] * c_rot - sn[:, 2] * s_rot,
                sn[:, 1],
                sn[:, 0] * s_rot + sn[:, 2] * c_rot,
            ], axis=-1).astype(np.float32)
            lat_jet = np.sin(sn_c[:, 1] * 5.4) * 0.34
            cw_x = _fbm3(sn_c * 2.3 + np.array([4.1, 1.3, 2.7], dtype=np.float32), octaves=3) - 0.5
            cw_y = _fbm3(sn_c * 2.3 + np.array([-2.8, 5.4, 1.9], dtype=np.float32), octaves=3) - 0.5
            cw_z = _fbm3(sn_c * 2.3 + np.array([1.7, -3.6, 6.2], dtype=np.float32), octaves=3) - 0.5
            c_pos = sn_c + np.stack([cw_x, cw_y, cw_z], axis=-1) * 0.42 + np.stack([
                lat_jet * sn_c[:, 2], np.zeros_like(lat_jet), -lat_jet * sn_c[:, 0]
            ], axis=-1) * 0.28
            c_macro = _fbm3(np.stack([c_pos[:, 0] * 2.7, c_pos[:, 1] * 4.2, c_pos[:, 2] * 2.7], axis=-1) + np.array([2.3, 0.5, 5.9], dtype=np.float32), octaves=3)
            c_wisp = _fbm3(c_pos * 8.0 + np.array([-3.1, 2.7, 4.4], dtype=np.float32), octaves=2)
            cloud_cov = _smoothstep(0.50, 0.76, c_macro * 0.68 + c_wisp * 0.32) * float(cloud_opacity)

            sun_in_p = (sun_dir @ mat.T).astype(np.float32)
            sun_in_c = np.array([
                sun_in_p[0] * c_rot - sun_in_p[2] * s_rot,
                sun_in_p[1],
                sun_in_p[0] * s_rot + sun_in_p[2] * c_rot,
            ], dtype=np.float32)
            c_pos_sh = c_pos - sun_in_c[None, :] * 0.022
            c_sh_macro = _fbm3(np.stack([c_pos_sh[:, 0] * 2.7, c_pos_sh[:, 1] * 4.2, c_pos_sh[:, 2] * 2.7], axis=-1) + np.array([2.3, 0.5, 5.9], dtype=np.float32), octaves=2)
            cloud_shadow = _smoothstep(0.51, 0.76, c_sh_macro) * float(cloud_opacity)

            # Day/night terminator strictly driven by sun_dir_world
            ndotl = np.sum(n * sun_dir[None, :], axis=-1).astype(np.float32)
            day_lit = _smoothstep(-0.08, 0.18, ndotl)
            diffuse = np.maximum(ndotl, 0.0)
            half_v = _normalize(sun_dir[None, :] + view_dir)
            water_spec_mask = (1.0 - is_land) * (1.0 - is_ice) * (1.0 - cloud_cov * 0.85)
            spec = (np.maximum(np.sum(n * half_v, axis=-1), 0.0).astype(np.float32) ** 30.0) * water_spec_mask * day_lit * 0.32

            gain_h = float(horizon_atmo_gain)
            # Forward-atmosphere scattering lift at grazing angles when viewing distant physical horizon (Shot 2)
            surf_light = 0.036 + 1.02 * (diffuse ** (0.90 if gain_h <= 1.05 else 0.58)) * day_lit * (1.0 + 0.25 * (gain_h - 1.0))
            lit_surf = surf_col * (surf_light * (1.0 - cloud_shadow * 0.28))[:, None] + np.array([0.84, 0.92, 1.0], dtype=np.float32)[None, :] * spec[:, None]

            cloud_day = np.array([0.92, 0.95, 0.98], dtype=np.float32)
            cloud_night = np.array([0.028, 0.052, 0.115], dtype=np.float32)
            c_mix = _smoothstep(-0.10, 0.24, ndotl)[:, None]
            cloud_col = cloud_night[None, :] * (1.0 - c_mix) + cloud_day[None, :] * c_mix
            col = lit_surf * (1.0 - cloud_cov[:, None]) + cloud_col * cloud_cov[:, None]

            # Warm twilight terminator band
            twilight = np.exp(-((ndotl + 0.01) * 8.4) ** 2)
            col = col + np.array([0.16, 0.085, 0.04], dtype=np.float32)[None, :] * (twilight * (0.28 + 0.72 * cloud_cov))[:, None]

            # Nightside coastal cities
            night_mask = _smoothstep(0.02, -0.18, ndotl)
            nm = (night_mask > 0.001) & (habitable > 0.01)
            if np.any(nm) and city_intensity > 0.0:
                sn_n = sn[nm].astype(np.float32)
                reg = _smoothstep(0.42, 0.72, _fbm3(sn_n * 6.5 + np.array([3.4, -2.1, 7.8], dtype=np.float32), octaves=2))
                hub_c = _smoothstep(0.64, 0.86, _vnoise3(sn_n * 26.0 + np.array([4.1, 8.7, 1.9], dtype=np.float32)))
                hub_f = _smoothstep(0.73, 0.92, _vnoise3(sn_n * 62.0 + np.array([13.2, 2.5, 9.8], dtype=np.float32)))
                c_pat = np.clip(hub_c * 0.65 + hub_f * 0.85, 0.0, 1.0) * (0.42 + 0.58 * reg)
                c_dot = (c_pat * 0.72 + coast_w[nm] * (hub_c * 0.55 + hub_f * 0.95) * 0.88) * habitable[nm]
                c_dot = np.clip(c_dot * (1.0 - cloud_cov[nm] * 0.62), 0.0, 1.0)
                c_base = np.array(night_city_tint, dtype=np.float32)[None, :]
                c_hot = np.array([1.0, 0.92, 0.64], dtype=np.float32)[None, :]
                c_tint = c_base * (1.0 - hub_f[:, None]) + c_hot * hub_f[:, None]
                col[nm] += c_tint * (c_dot * night_mask[nm] * float(city_intensity))[:, None]

            # Fresnel atmospheric rim
            ndotv = np.maximum(np.sum(n * view_dir, axis=-1), 0.0).astype(np.float32)
            fresnel = (1.0 - ndotv) ** (2.8 if gain_h <= 1.05 else 2.2)
            rim_sun = 0.14 + 0.88 * _smoothstep(-0.28, 0.58, ndotl)
            col = col * (1.0 - (fresnel * 0.34)[:, None]) + (rim_tint[None, :] * (0.82 * rim_sun * gain_h)[:, None]) * (fresnel * 0.34)[:, None]
            col = col + rim_tint[None, :] * (fresnel * rim_sun * 0.78 * gain_h)[:, None]

            # Anti-aliased limb transition matching miss-side halo
            px_rad = (2.0 * tan_hfov) / float(height)
            limb_w = max(0.0022 * scale_halo, px_rad * 2.0)
            limb_aa = _smoothstep(0.0, limb_w, -elev_angle[hit_mask])
            edge_atmo = space_col[hit_mask] + atmo_tint[None, :] * (0.98 * limb_sun[hit_mask] * gain_h)[:, None]
            col = edge_atmo * (1.0 - limb_aa[:, None]) + col * limb_aa[:, None]
            out_col[hit_mask] = col

        # Bayer 4x4 dithering matching H4b
        bayer = _bayer4_grid(height, width)[..., None]
        out_col = np.clip(out_col + (bayer - 0.5) * (1.6 / 255.0), 0.0, 1.0)
        img_u8 = np.rint(out_col * 255.0).astype(np.uint8)
        return img_u8, depth_out
