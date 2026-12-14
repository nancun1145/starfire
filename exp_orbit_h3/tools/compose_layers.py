#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Exact Linear Multi-Pass EXR Loader, Depth-Sorted Premultiplied-Alpha Layer Compositor,
and ACES Filmic sRGB Tone Mapper (matching H2A's exact GLSL aces() + linToSrgb() contract).

Reassembles independent layers:
  - Planet & starfield background (exact project shader plate + analytical 3D ray-sphere depth)
  - Stationary fixed hub aft/core + replaceable cowl (fore/aft depth split for zero-bleed bore lip!)
  - Optional cargo_pod_01
  - Rotating habitat ring (with exact per-pixel depth occlusion behind fore hub / in front of aft spine)
  - Cargo shuttle (with exact per-pixel depth inside hollow octagonal docking bore & configurable fade)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import Imath
import numpy as np
import OpenEXR
from PIL import Image


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0).astype(np.float32)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0).astype(np.float32)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 1e-8), 1.0 / 2.4) - 0.055)


def aces_tonemap(x: np.ndarray, exposure: float = 1.00) -> np.ndarray:
    """Exact match to H2A f3_station_brushstroke.frag.glsl aces(col * uExposure)."""
    v = np.maximum(x * float(exposure), 0.0)
    return np.clip((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14), 0.0, 1.0)


def linear_to_srgb_u8(lin_rgb: np.ndarray, exposure: float = 1.00) -> np.ndarray:
    tm = aces_tonemap(lin_rgb, exposure=exposure)
    srgb = linear_to_srgb(tm)
    return np.clip(np.round(srgb * 255.0), 0, 255).astype(np.uint8)


def load_multilayer_exr(path: Path, passes: Optional[Tuple[str, ...]] = None) -> Dict[str, np.ndarray]:
    """Read Blender Multi-Layer EXR into float32 numpy arrays (H, W, C) using single-pass batch exr.channels()."""
    exr = OpenEXR.InputFile(str(path))
    hdr = exr.header()
    dw = hdr["dataWindow"]
    w = dw.max.x - dw.min.x + 1
    h = dw.max.y - dw.min.y + 1
    ch_names = list(hdr["channels"].keys())
    pt = Imath.PixelType(Imath.PixelType.FLOAT)

    want_all = passes is None
    want = set(passes) if passes is not None else set()

    def resolve_group(prefix: str, suffixes: List[str]) -> Optional[List[str]]:
        res = []
        for s in suffixes:
            matched = [c for c in ch_names if c == f"{prefix}.{s}" or c.endswith(f".{prefix}.{s}")]
            if not matched:
                return None
            res.append(matched[0])
        return res

    # Plan which channel groups to batch-read in ONE single OpenEXR scanline pass
    plan: Dict[str, List[str]] = {}
    if want_all or "rgba" in want:
        g = resolve_group("Combined", ["R", "G", "B", "A"]) or resolve_group("Image", ["R", "G", "B", "A"])
        if g:
            plan["rgba"] = g
    if want_all or "depth" in want:
        g = resolve_group("Depth", ["Z"]) or resolve_group("Depth", ["V"])
        if g:
            plan["depth"] = g
    if want_all or "normal" in want:
        g = resolve_group("Normal", ["X", "Y", "Z"]) or resolve_group("Normal", ["R", "G", "B"])
        if g:
            plan["normal"] = g
    if want_all or "vector" in want:
        g = resolve_group("Vector", ["X", "Y", "Z", "W"]) or resolve_group("Vector", ["R", "G", "B", "A"])
        if g:
            plan["vector"] = g
    for grps, key in [
        (["IndexOB"], "object_id"),
        (["IndexMA"], "material_id"),
        (["part_id", "PartID"], "part_id"),
        (["AO"], "ao"),
    ]:
        if want_all or key in want:
            for grp in grps:
                found = None
                for suf in ("V", "X", "R"):
                    found = resolve_group(grp, [suf])
                    if found:
                        break
                if found:
                    plan[key] = found
                    break
    for grp, key in [("DiffCol", "diff_col"), ("Emit", "emit")]:
        if want_all or key in want:
            g = resolve_group(grp, ["R", "G", "B"])
            if g:
                plan[key] = g

    flat_names: List[str] = []
    for clist in plan.values():
        for cn in clist:
            if cn not in flat_names:
                flat_names.append(cn)

    raw_list = exr.channels(flat_names, pt) if flat_names else []
    arr_map = {
        cn: np.frombuffer(raw, dtype=np.float32).reshape((h, w))
        for cn, raw in zip(flat_names, raw_list)
    }

    out: Dict[str, np.ndarray] = {"width": w, "height": h, "channels": ch_names}

    if "rgba" in plan:
        comb = np.stack([arr_map[c] for c in plan["rgba"]], axis=-1)
        out["rgba_premul"] = comb  # Scene-linear premultiplied RGBA
        out["rgb_premul"] = comb[:, :, :3]
        out["alpha"] = np.clip(comb[:, :, 3], 0.0, 1.0)
    if "depth" in plan:
        out["depth"] = arr_map[plan["depth"][0]]
    if "normal" in plan:
        norm = np.stack([arr_map[c] for c in plan["normal"]], axis=-1)
        out["normal_blender"] = norm
        out["normal_yup"] = np.stack([norm[:, :, 0], norm[:, :, 2], -norm[:, :, 1]], axis=-1)
    if "vector" in plan:
        out["vector"] = np.stack([arr_map[c] for c in plan["vector"]], axis=-1)
    for key in ("object_id", "material_id", "part_id", "ao"):
        if key in plan:
            out[key] = arr_map[plan[key][0]]
    for key in ("diff_col", "emit"):
        if key in plan:
            out[key] = np.stack([arr_map[c] for c in plan[key]], axis=-1)

    return out


def compute_planet_analytic_depth(cams_data: Dict, cam_id: str, width: int, height: int) -> np.ndarray:
    """Compute exact 3D metric distance from camera to homeworld planet sphere per pixel."""
    cam = cams_data["cameras"][cam_id]
    pl = cams_data["planet"]
    eye = np.array(cam["position_world_m"], dtype=np.float64)
    tgt = np.array(cam["target_world_m"], dtype=np.float64)
    up = np.array(cam["up_world"], dtype=np.float64)
    fwd = tgt - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    up_o = np.cross(right, fwd)
    up_o /= np.linalg.norm(up_o)

    vfov = math.radians(float(cam["vertical_fov_deg"]))
    tan_h = math.tan(vfov * 0.5)
    aspect = float(width) / float(height)

    # Pixel centers in NDC: x in [-1, 1] left->right, y in [+1, -1] top->bottom
    xs = (np.arange(width, dtype=np.float64) + 0.5) / width * 2.0 - 1.0
    ys = 1.0 - (np.arange(height, dtype=np.float64) + 0.5) / height * 2.0
    gx, gy = np.meshgrid(xs, ys)

    rx = fwd[0] + right[0] * (gx * aspect * tan_h) + up_o[0] * (gy * tan_h)
    ry = fwd[1] + right[1] * (gx * aspect * tan_h) + up_o[1] * (gy * tan_h)
    rz = fwd[2] + right[2] * (gx * aspect * tan_h) + up_o[2] * (gy * tan_h)
    inv_len = 1.0 / np.sqrt(rx * rx + ry * ry + rz * rz)
    rx *= inv_len
    ry *= inv_len
    rz *= inv_len

    center = np.array(pl["center_world_m"], dtype=np.float64)
    rad = float(pl["radius_world_m"])
    oc = eye - center
    b = oc[0] * rx + oc[1] * ry + oc[2] * rz
    c = float(np.dot(oc, oc)) - rad * rad
    disc = b * b - c
    depth = np.full((height, width), 1.0e9, dtype=np.float32)
    hit = disc >= 0.0
    t_hit = -b[hit] - np.sqrt(disc[hit])
    valid = t_hit > 0.0
    hit_idx = np.flatnonzero(hit)[valid]
    depth.ravel()[hit_idx] = t_hit[valid].astype(np.float32)
    return depth


def compose_layers_depth_sorted(
    bg_srgb_u8: np.ndarray,
    layers: List[Dict],
    exposure: float = 1.00,
    tonemap_foreground_in_linear: bool = True,
) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """
    Exact per-pixel depth-sorted Premultiplied-Alpha-Over compositor.

    Each entry in `layers` is a dict:
      {
        "name": str,
        "rgb_premul": float32 (H,W,3)  [scene-linear premultiplied OR display-sRGB premultiplied if is_srgb=True],
        "alpha": float32 (H,W) in [0,1],
        "depth": float32 (H,W) in meters (1e9 for empty),
        "opacity": float (default 1.0, e.g., shuttle fade alpha),
        "is_srgb": bool (default False; True if layer is already tone-mapped display sRGB e.g. K static overpaint),
        "depth_bias": float (optional tie-breaker in meters)
      }

    Strategy:
      - Tone-map any scene-linear layer via EXACT H2A ACES Filmic -> sRGB *before* final display alpha-over,
        keeping exact premultiplied alpha coverage (`rgb_straight -> ACES -> sRGB * alpha`), so that:
        (1) Background planet plate (already exact sRGB from project shader) is untouched (0% double-tonemap!);
        (2) Thin antialiased wires & semi-transparent shuttle edges blend smoothly without dark fringes;
        (3) K overpainted display-sRGB layers composite cleanly with linear/tonemapped dynamic layers!
    """
    H, W = bg_srgb_u8.shape[:2]
    n_layers = len(layers)
    if n_layers == 0:
        return bg_srgb_u8.copy(), {"front_layer_idx": np.full((H, W), -1, dtype=np.int8)}

    # Prepare display-space premultiplied sRGB + effective alpha + effective depth per layer
    premul_list = []
    alpha_list = []
    depth_list = []

    for lyr in layers:
        a_raw = np.clip(lyr["alpha"].astype(np.float32), 0.0, 1.0)
        op = float(lyr.get("opacity", 1.0))
        a_eff = a_raw * op
        rgb_in = lyr["rgb_premul"].astype(np.float32)

        if lyr.get("is_srgb", False):
            # Already display sRGB premultiplied by a_raw -> scale by opacity
            rgb_disp_premul = np.clip(rgb_in, 0.0, 1.0) * op
        else:
            # Un-premultiply safely -> ACES Filmic -> sRGB -> re-premultiply by effective alpha
            safe_a = np.maximum(a_raw, 1e-5)[:, :, None]
            straight_lin = np.where(a_raw[:, :, None] > 1e-5, rgb_in / safe_a, 0.0)
            srgb_straight = linear_to_srgb(aces_tonemap(straight_lin, exposure=exposure))
            rgb_disp_premul = srgb_straight * a_eff[:, :, None]

        d = lyr["depth"].astype(np.float32).copy() + float(lyr.get("depth_bias", 0.0))
        # Empty/transparent pixels go to infinity so they never block anything
        d = np.where((a_eff > 1e-4) & np.isfinite(d) & (d > 0.0) & (d < 1.0e8), d, 1.0e9)

        premul_list.append(rgb_disp_premul)
        alpha_list.append(a_eff)
        depth_list.append(d)

    # Stack (N, H, W, 3), (N, H, W), (N, H, W)
    C_stack = np.stack(premul_list, axis=0)
    A_stack = np.stack(alpha_list, axis=0)
    D_stack = np.stack(depth_list, axis=0)

    out_rgb = bg_srgb_u8.astype(np.float32) / 255.0
    front_idx = np.full((H, W), -1, dtype=np.int8)
    front_depth = np.full((H, W), 1.0e9, dtype=np.float32)

    active_any = np.any(A_stack > 1e-4, axis=0)
    if active_any.any():
        ay, ax = np.nonzero(active_any)
        Cs = C_stack[:, ay, ax, :]  # (N, M, 3)
        As = A_stack[:, ay, ax]     # (N, M)
        Ds = D_stack[:, ay, ax]     # (N, M)
        order = np.argsort(-Ds, axis=0)  # (N, M) FAR -> NEAR
        m_idx = np.arange(len(ay))

        comp = out_rgb[ay, ax, :].copy()
        f_idx = np.full(len(ay), -1, dtype=np.int8)
        f_dep = np.full(len(ay), 1.0e9, dtype=np.float32)
        for k in range(n_layers):
            idx = order[k]
            ck = Cs[idx, m_idx, :]
            ak = As[idx, m_idx]
            dk = Ds[idx, m_idx]
            comp = ck + comp * (1.0 - ak[:, None])
            has_cov = ak > 0.5
            f_idx = np.where(has_cov, idx.astype(np.int8), f_idx)
            f_dep = np.where(has_cov, dk, f_dep)

        out_rgb[ay, ax, :] = comp
        front_idx[ay, ax] = f_idx
        front_depth[ay, ax] = f_dep

    out_u8 = np.clip(np.round(out_rgb * 255.0), 0, 255).astype(np.uint8)
    return out_u8, {"front_layer_idx": front_idx, "front_depth": front_depth}


def export_aov_preview_pngs(exr_data: Dict[str, np.ndarray], out_prefix: Path, exposure: float = 1.00) -> None:
    """Save visual PNG diagnostics for Linear Beauty, Coverage/Alpha, Depth, Normal, PartID, MotionVector."""
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    alpha = exr_data["alpha"]
    rgb_premul = exr_data["rgb_premul"]
    safe_a = np.maximum(alpha, 1e-5)[:, :, None]
    straight = np.where(alpha[:, :, None] > 1e-5, rgb_premul / safe_a, 0.0)
    beauty_u8 = linear_to_srgb_u8(straight, exposure=exposure)
    a_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(np.dstack([beauty_u8, a_u8]), "RGBA").save(f"{out_prefix}_beauty_rgba.png")
    Image.fromarray(a_u8, "L").save(f"{out_prefix}_coverage_alpha.png")

    if "depth" in exr_data:
        d = exr_data["depth"]
        valid = (alpha > 0.01) & (d < 1.0e5)
        if valid.any():
            dmin, dmax = float(np.percentile(d[valid], 2)), float(np.percentile(d[valid], 98))
            dn = np.clip((dmax - d) / max(dmax - dmin, 1.0), 0.0, 1.0)
            dn = np.where(valid, dn, 0.0)
        else:
            dn = np.zeros_like(alpha)
        Image.fromarray(np.clip(np.round(dn * 255.0), 0, 255).astype(np.uint8), "L").save(f"{out_prefix}_depth.png")

    if "normal_yup" in exr_data:
        n = exr_data["normal_yup"]
        n_vis = np.where(alpha[:, :, None] > 0.01, np.clip(n * 0.5 + 0.5, 0.0, 1.0), 0.0)
        Image.fromarray(np.clip(np.round(n_vis * 255.0), 0, 255).astype(np.uint8), "RGB").save(f"{out_prefix}_normal_yup.png")

    if "part_id" in exr_data or "object_id" in exr_data:
        pid = exr_data.get("part_id", np.zeros_like(alpha))
        oid = exr_data.get("object_id", np.zeros_like(alpha))
        mid = exr_data.get("material_id", np.zeros_like(alpha))
        # Deterministic high-contrast color coding per (object_id, material_id, part_id)
        code = np.round(oid).astype(np.int32) * 1009 + np.round(mid).astype(np.int32) * 131 + np.round(pid).astype(np.int32) * 17
        r = ((code * 73 + 41) % 210 + 40).astype(np.uint8)
        g = ((code * 151 + 83) % 210 + 40).astype(np.uint8)
        b = ((code * 211 + 19) % 210 + 40).astype(np.uint8)
        id_rgb = np.stack([r, g, b], axis=-1)
        id_rgb = np.where(alpha[:, :, None] > 0.05, id_rgb, 0)
        Image.fromarray(id_rgb, "RGB").save(f"{out_prefix}_part_id.png")

    if "vector" in exr_data:
        v = exr_data["vector"]
        # Visualize screen-space velocity (dx_next, dy_next) scaled by +/- 12 px
        vx = np.clip(v[:, :, 2] / 12.0 * 0.5 + 0.5, 0.0, 1.0)
        vy = np.clip(v[:, :, 3] / 12.0 * 0.5 + 0.5, 0.0, 1.0)
        mag = np.clip(np.hypot(v[:, :, 2], v[:, :, 3]) / 12.0, 0.0, 1.0)
        mv = np.stack([vx, vy, mag], axis=-1)
        mv = np.where(alpha[:, :, None] > 0.05, mv, 0.0)
        Image.fromarray(np.clip(np.round(mv * 255.0), 0, 255).astype(np.uint8), "RGB").save(f"{out_prefix}_motion_vector.png")


if __name__ == "__main__":
    print("compose_layers.py loaded cleanly (library + CLI helper).")
