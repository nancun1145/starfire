#!/usr/bin/env python3
"""
Starfire WB2 Pipeline — Data-Driven Asset Slicer, 2.7K Neural SR & Manifest Compiler.

Era-agnostic compiler driven entirely by `wb2_scene_spec.json`, Blender 4.0 raw AOVs,
and NB3 diffuse-lit master paintings. Zero hardcoded Bronze coordinates or names.

Pipeline steps:
  1. Loads `2xNomosUni_compact_otf_medium.onnx` (SRVGGNetCompact native 2x SR + sigma=16 color lock).
  2. Compiles L2 S0 base + 4-layer parallax cutouts (Plane 1 far, Plane 2 S0/S1/S2 masks, Plane 3 FG).
  3. Slices all zones for S1 and S2 using Blender Zone-ID maps + soft feathering + border harmonization,
     and upscales every base and zone slice to native 2.7K (2688x1512 equivalent).
  4. Compiles L3 clean backdrop, seamless Blender-ID occluder cutouts (dock FG, bridge parapet, harbor props),
     and exact-silhouette RGBA cutouts with edge color-bleed dilation for standalone L3 props
     (rigid ship, cloth sail, silk pennant, hanging lantern), all upscaled to 2.7K.
  5. Copies shared actors/tiles from read-only references in spec, cleaning specified sprite micro-defects
     (e.g. un-matted white dots inside amphora handle).
  6. Emits the unified, engine-ready `wb2_manifest.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image
from scipy.ndimage import binary_dilation, binary_erosion, distance_transform_edt

MODEL_NAME = "2xNomosUni_compact_otf_medium.onnx"
MODEL_URL = (
    "https://huggingface.co/huggingworld/onnx-image-models/resolve/main/"
    "2xNomosUni_compact_otf_medium.onnx"
)
MODEL_MIN_BYTES = 2_000_000


def resolve_model_path(model_dir: Optional[str] = None) -> Path:
    candidates: List[Path] = []
    if model_dir:
        candidates.append(Path(model_dir))
    env_dir = os.environ.get("STARFIRE_SR_CACHE")
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.append(Path.home() / ".cache/starfire_hd2k_models")

    for d in candidates:
        p = d / MODEL_NAME
        if p.exists() and p.stat().st_size >= MODEL_MIN_BYTES:
            return p

    target_dir = candidates[0]
    target_dir.mkdir(parents=True, exist_ok=True)
    dst = target_dir / MODEL_NAME
    tmp = target_dir / f"{MODEL_NAME}.part"
    print(f"[SR] Downloading {MODEL_NAME} -> {dst} ...")
    urllib.request.urlretrieve(MODEL_URL, tmp)
    if tmp.stat().st_size < MODEL_MIN_BYTES:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded SR model too small: {dst}")
    tmp.replace(dst)
    return dst


class NeuralUpscaler2x:
    """Native 2x SRVGGNetCompact ONNX upscaler with low-frequency color locking."""

    def __init__(self, model_path: Path, threads: Optional[int] = None) -> None:
        self.model_path = model_path
        sess_opts = ort.SessionOptions()
        cpu_count = os.cpu_count() or 2
        sess_opts.intra_op_num_threads = threads or min(cpu_count, 4)
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(
            str(model_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
        self.in_name = self.sess.get_inputs()[0].name
        self.out_name = self.sess.get_outputs()[0].name
        h = hashlib.sha256()
        with open(model_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        self.model_sha256 = h.hexdigest()[:16]

    def _run_raw_tile(self, rgb_u8: np.ndarray) -> np.ndarray:
        x = np.transpose(rgb_u8.astype(np.float32) * (1.0 / 255.0), (2, 0, 1))[None, ...]
        y = self.sess.run([self.out_name], {self.in_name: x})[0]
        y = np.transpose(y[0].astype(np.float32), (1, 2, 0)) * 255.0
        return np.clip(y, 0.0, 255.0)

    def run_tiled_float(self, rgb_u8: np.ndarray, tile: int = 448, pad: int = 32) -> np.ndarray:
        h, w, _ = rgb_u8.shape
        if h <= tile and w <= tile:
            p = min(pad, max(16, min(h, w) // 2))
            padded = cv2.copyMakeBorder(rgb_u8, p, p, p, p, cv2.BORDER_REFLECT_101)
            sr = self._run_raw_tile(padded)
            return sr[p * 2 : (p + h) * 2, p * 2 : (p + w) * 2]

        out = np.empty((h * 2, w * 2, 3), dtype=np.float32)
        for y0 in range(0, h, tile):
            y1 = min(y0 + tile, h)
            for x0 in range(0, w, tile):
                x1 = min(x0 + tile, w)
                py0, py1 = y0 - pad, y1 + pad
                px0, px1 = x0 - pad, x1 + pad
                top, bot = max(0, -py0), max(0, py1 - h)
                left, right = max(0, -px0), max(0, px1 - w)
                crop = rgb_u8[max(0, py0) : min(h, py1), max(0, px0) : min(w, px1)]
                if top or bot or left or right:
                    crop = cv2.copyMakeBorder(crop, top, bot, left, right, cv2.BORDER_REFLECT_101)
                sr = self._run_raw_tile(crop)
                out[y0 * 2 : y1 * 2, x0 * 2 : x1 * 2] = sr[
                    pad * 2 : (pad + y1 - y0) * 2, pad * 2 : (pad + x1 - x0) * 2
                ]
        return out

    def upscale_rgb_2x(self, rgb_u8: np.ndarray, color_lock_sigma: float = 16.0) -> np.ndarray:
        h, w, _ = rgb_u8.shape
        sr = self.run_tiled_float(rgb_u8)
        l4 = cv2.resize(rgb_u8.astype(np.float32), (w * 2, h * 2), interpolation=cv2.INTER_LANCZOS4)
        if color_lock_sigma > 0.0:
            low_l4 = cv2.GaussianBlur(l4, (0, 0), color_lock_sigma, borderType=cv2.BORDER_REFLECT_101)
            low_sr = cv2.GaussianBlur(sr, (0, 0), color_lock_sigma, borderType=cv2.BORDER_REFLECT_101)
            sr = sr + (low_l4 - low_sr)
        return np.clip(np.rint(sr), 0, 255).astype(np.uint8)

    def upscale_alpha_2x_neural(self, alpha_u8: np.ndarray) -> np.ndarray:
        h, w = alpha_u8.shape
        a_cubic = np.clip(
            cv2.resize(alpha_u8.astype(np.float32), (w * 2, h * 2), interpolation=cv2.INTER_CUBIC),
            0.0,
            255.0,
        )
        a3 = np.repeat(alpha_u8[:, :, None], 3, axis=2)
        sr = self.run_tiled_float(a3)[:, :, 0]
        low_c = cv2.GaussianBlur(a_cubic, (0, 0), 8.0, borderType=cv2.BORDER_REFLECT_101)
        low_s = cv2.GaussianBlur(sr, (0, 0), 8.0, borderType=cv2.BORDER_REFLECT_101)
        a_sr = np.clip(sr + (low_c - low_s), 0.0, 255.0)

        dil = binary_dilation(alpha_u8 > 0, iterations=1)
        ero = binary_erosion(alpha_u8 == 255, iterations=1)
        dil_2x = cv2.resize(dil.astype(np.uint8), (w * 2, h * 2), interpolation=cv2.INTER_NEAREST) > 0
        ero_2x = cv2.resize(ero.astype(np.uint8), (w * 2, h * 2), interpolation=cv2.INTER_NEAREST) > 0
        a_sr[~dil_2x] = 0.0
        a_sr[ero_2x] = 255.0
        a_sr[a_sr < 2.0] = 0.0
        a_sr[a_sr > 253.0] = 255.0
        return np.clip(np.rint(a_sr), 0, 255).astype(np.uint8)

    def upscale_rgba_2x(self, rgba_u8: np.ndarray, color_lock_sigma: float = 16.0) -> np.ndarray:
        rgb_bleed = bleed_rgb_into_transparent(rgba_u8[:, :, :3], rgba_u8[:, :, 3])
        sr_rgb = self.upscale_rgb_2x(rgb_bleed, color_lock_sigma=color_lock_sigma)
        sr_a = self.upscale_alpha_2x_neural(rgba_u8[:, :, 3])
        sr_rgb = bleed_rgb_into_transparent(sr_rgb, sr_a)
        return np.dstack([sr_rgb, sr_a])


def bleed_rgb_into_transparent(rgb: np.ndarray, alpha: np.ndarray, alpha_thresh: int = 20) -> np.ndarray:
    """Nearest-neighbor color dilation into transparent border pixels to prevent dark/white fringes."""
    solid = alpha >= alpha_thresh
    if solid.all() or not solid.any():
        return rgb.copy()
    _, indices = distance_transform_edt(~solid, return_indices=True)
    out = rgb.copy()
    out[~solid] = rgb[indices[0][~solid], indices[1][~solid]]
    return out


def load_rgb_resized(path: Path, size: Tuple[int, int]) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return np.array(im, dtype=np.uint8)


def load_gray_resized(path: Path, size: Tuple[int, int], nearest: bool = False) -> np.ndarray:
    im = Image.open(path).convert("L")
    if im.size != size:
        im = im.resize(size, Image.Resampling.NEAREST if nearest else Image.Resampling.BILINEAR)
    return np.array(im, dtype=np.uint8)


def save_webp_rgb(rgb: np.ndarray, path: Path, quality: int = 88, lossless: bool = False) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    if lossless:
        Image.fromarray(rgb, mode="RGB").save(path, format="WEBP", lossless=True, quality=100, method=6)
    else:
        Image.fromarray(rgb, mode="RGB").save(path, format="WEBP", quality=quality, method=5)
    return path.stat().st_size


def save_webp_rgba(rgba: np.ndarray, path: Path, quality: int = 90, lossless: bool = False) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    if lossless:
        Image.fromarray(rgba, mode="RGBA").save(path, format="WEBP", lossless=True, quality=100, method=6)
    else:
        Image.fromarray(rgba, mode="RGBA").save(
            path, format="WEBP", quality=quality, alpha_quality=100, method=5
        )
    return path.stat().st_size


def harmonize_border_color(
    src_rgb: np.ndarray, ref_rgb: np.ndarray, mask_bool: np.ndarray
) -> np.ndarray:
    """Gentle gain/bias match on the surrounding transition ring so zone patches blend seamlessly."""
    k_in = np.ones((7, 7), np.uint8)
    k_out = np.ones((23, 23), np.uint8)
    m_u8 = mask_bool.astype(np.uint8)
    ring = (cv2.dilate(m_u8, k_out, iterations=1) > 0) & (cv2.dilate(m_u8, k_in, iterations=1) == 0)
    if int(ring.sum()) < 80:
        return src_rgb.copy()
    out = src_rgb.astype(np.float32)
    for c in range(3):
        s_vals = src_rgb[:, :, c][ring].astype(np.float32)
        r_vals = ref_rgb[:, :, c][ring].astype(np.float32)
        s_mu, s_sd = float(s_vals.mean()), max(float(s_vals.std()), 6.0)
        r_mu, r_sd = float(r_vals.mean()), max(float(r_vals.std()), 6.0)
        gain = float(np.clip(r_sd / s_sd, 0.92, 1.08))
        bias = float(np.clip(r_mu - s_mu * gain, -10.0, 10.0))
        out[:, :, c] = np.clip(out[:, :, c] * gain + bias, 0.0, 255.0)
    return np.rint(out).astype(np.uint8)


def extract_emissive_map(
    rgb: np.ndarray,
    obj_id: Optional[np.ndarray],
    emissive_ids: List[int],
    anchors: Optional[List[Dict[str, Any]]] = None,
) -> np.ndarray:
    """Derive a clean warm emissive map from fire/brazier/furnace object IDs and warm highlights."""
    h, w, _ = rgb.shape
    f = rgb.astype(np.float32) / 255.0
    r, g, b = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    warm_score = np.clip((r - b) * 1.45 - 0.15, 0.0, 1.0) * np.clip((r * 0.65 + g * 0.35 - 0.48) * 2.8, 0.0, 1.0)

    mask = np.zeros((h, w), dtype=np.float32)
    if obj_id is not None and emissive_ids:
        m_id = np.isin(obj_id, emissive_ids).astype(np.float32)
        m_id = cv2.dilate(m_id, np.ones((9, 9), np.uint8), iterations=1)
        mask = np.maximum(mask, cv2.GaussianBlur(m_id, (0, 0), 3.0))

    if anchors:
        for a in anchors:
            cx = int(round(a["u"] * (w - 1)))
            cy = int(round(a["v"] * (h - 1)))
            rad = max(8, int(round(16 * a.get("scale", 1.0))))
            cv2.circle(mask, (cx, cy), rad, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), 4.0)

    emi = np.zeros((h, w, 3), dtype=np.float32)
    strength = np.clip(mask * (0.35 + 0.85 * warm_score), 0.0, 1.0)
    emi[:, :, 0] = strength * 1.0
    emi[:, :, 1] = strength * 0.56
    emi[:, :, 2] = strength * 0.14
    return np.clip(np.rint(emi * 255.0), 0, 255).astype(np.uint8)


def clean_sprite_white_dots(
    rgba: np.ndarray, cleanup_rules: List[Dict[str, Any]], scale_factor: float = 1.0
) -> Tuple[np.ndarray, int]:
    """Remove stray un-matted bright white dots & warm fringe inside specified sprite boxes.

    If the dot cluster is surrounded on >= 4 sides by opaque art (an interior blemish on solid
    surface such as an amphora handle), inpaint it with the median color of clean opaque neighbors
    so no dark pinhole or pale rim survives at 800% zoom; otherwise erase to transparent.
    """
    out = rgba.copy()
    removed = 0
    for rule in cleanup_rules:
        cols = int(rule["cols"])
        rows = int(rule["rows"])
        row = int(rule["row"])
        col = int(rule["col"])
        fh, fw = out.shape[0] // rows, out.shape[1] // cols
        frame = out[row * fh : (row + 1) * fh, col * fw : (col + 1) * fw]
        rx0, ry0, rx1, ry1 = [int(round(v * scale_factor)) for v in rule["boxPx"]]
        rx0, ry0 = max(0, rx0), max(0, ry0)
        rx1, ry1 = min(fw, rx1), min(fh, ry1)
        sub = frame[ry0:ry1, rx0:rx1].copy()
        thresh = int(rule.get("rgbMin", 205))
        a_min = int(rule.get("alphaMin", 40))
        white_mask = (
            (sub[:, :, 3] >= a_min)
            & (sub[:, :, 0] >= thresh)
            & (sub[:, :, 1] >= thresh)
            & (sub[:, :, 2] >= thresh)
        )
        # Catch 1px warm-cream blended fringe touching the bright core via Rec.709 luma
        if white_mask.any():
            luma = (
                0.2126 * sub[:, :, 0].astype(np.float32)
                + 0.7152 * sub[:, :, 1].astype(np.float32)
                + 0.0722 * sub[:, :, 2].astype(np.float32)
            )
            fringe = (
                binary_dilation(white_mask, iterations=1)
                & (sub[:, :, 3] >= a_min)
                & (luma >= float(thresh - 55))
            )
            erase = white_mask | fringe
            removed += int(erase.sum())
            # Determine whether cluster is enclosed inside solid art -> inpaint vs exterior erase
            ring = binary_dilation(erase, iterations=2) & (~erase)
            ring_opaque = ring & (sub[:, :, 3] >= 180)
            if ring.any() and (float(ring_opaque.sum()) / float(ring.sum())) >= 0.65:
                fill_rgb = np.median(sub[ring_opaque][:, :3], axis=0).astype(np.uint8)
                sub[erase, 0] = fill_rgb[0]
                sub[erase, 1] = fill_rgb[1]
                sub[erase, 2] = fill_rgb[2]
                sub[erase, 3] = 255
            else:
                sub[erase] = (0, 0, 0, 0)
            frame[ry0:ry1, rx0:rx1] = sub
            out[row * fh : (row + 1) * fh, col * fw : (col + 1) * fw] = frame
    return out, removed


def make_zone_alpha(
    zone_mask_bool: np.ndarray,
    sky_mask_bool: np.ndarray,
    dilate_px: int = 6,
    feather_sigma: float = 3.2,
) -> np.ndarray:
    """Create crisp architectural sky-edge alpha with soft 6-10px terrain feathering."""
    m_u8 = zone_mask_bool.astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilate_px * 2 + 1, dilate_px * 2 + 1))
    # Dilate only into non-sky pixels so architectural silhouettes & scaffolding gaps stay 100% open!
    dil = (cv2.dilate(m_u8, k, iterations=1) > 0) & (~sky_mask_bool)
    soft = cv2.GaussianBlur(dil.astype(np.float32), (0, 0), feather_sigma, borderType=cv2.BORDER_REPLICATE)
    # Lock true interior solid geometry to 1.0 and true open sky gaps to 0.0
    soft[zone_mask_bool] = 1.0
    soft[sky_mask_bool & (~zone_mask_bool)] = 0.0
    soft[soft < 0.02] = 0.0
    soft[soft > 0.985] = 1.0
    return np.clip(np.rint(soft * 255.0), 0, 255).astype(np.uint8)


def bbox_from_alpha(alpha_u8: np.ndarray, pad: int = 12) -> Tuple[int, int, int, int]:
    h, w = alpha_u8.shape
    ys, xs = np.where(alpha_u8 > 3)
    if xs.size == 0:
        return 0, 0, 16, 16
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(w, int(xs.max()) + pad + 1)
    y1 = min(h, int(ys.max()) + pad + 1)
    # Ensure even dimensions for clean 2x scaling
    bw = ((x1 - x0 + 1) // 2) * 2
    bh = ((y1 - y0 + 1) // 2) * 2
    x1 = min(w, x0 + bw)
    y1 = min(h, y0 + bh)
    return x0, y0, max(2, x1 - x0), max(2, y1 - y0)


def inpaint_far_plane1(s0_rgb: np.ndarray, plane1_mask_u8: np.ndarray) -> np.ndarray:
    """Extract Plane 1 (sky + far mountains) and cleanly extend bottom horizon downward for parallax."""
    h, w, _ = s0_rgb.shape
    valid = plane1_mask_u8 >= 128
    out = s0_rgb.copy()
    # For each column, find the lowest Plane 1 pixel and extend/fade downward slightly so parallax never shows seams
    for x in range(w):
        ys = np.where(valid[:, x])[0]
        if ys.size == 0:
            continue
        y_bot = int(ys.max())
        sample_y0 = max(0, y_bot - 12)
        col_sample = s0_rgb[sample_y0 : y_bot + 1, x, :].mean(axis=0)
        y_ext = min(h, y_bot + 160)
        for y in range(y_bot + 1, y_ext):
            out[y, x, :] = np.rint(col_sample).astype(np.uint8)
    # Gentle blur only below the true Plane 1 silhouette to keep extension natural
    ext_only = (~valid)
    blurred = cv2.GaussianBlur(out, (0, 0), 6.0)
    out[ext_only] = blurred[ext_only]
    return out


def decontaminate_prop_halo(
    rgb: np.ndarray, alpha_u8: np.ndarray, bg_rgb: Tuple[int, int, int] = (220, 224, 228)
) -> Tuple[np.ndarray, np.ndarray]:
    """Strip bright neutral studio background rim from prop borders via gentle edge erosion & RGB bleed."""
    a = alpha_u8.copy()
    # Erode outer 1px soft gray fringe on thick solid silhouettes while keeping thin rigging ropes intact
    solid = a >= 180
    eroded = binary_erosion(solid, iterations=1)
    border = (a > 0) & (~eroded)
    # Identify border pixels heavily contaminated by pale neutral #DCE0E4 backdrop
    bg = np.array(bg_rgb, dtype=np.float32)
    dist_bg = np.linalg.norm(rgb.astype(np.float32) - bg[None, None, :], axis=2)
    halo = border & (dist_bg < 48.0)
    a[halo] = (a[halo].astype(np.float32) * 0.25).astype(np.uint8)
    a[a < 18] = 0
    # Pull clean interior foreground RGB outward across all semi-transparent and transparent border pixels
    core_thresh = 215 if int((a >= 215).sum()) > 100 else 120
    clean_rgb = bleed_rgb_into_transparent(rgb, a, alpha_thresh=core_thresh)
    return clean_rgb, a


def build_zone_fx_from_anchors(
    zspec: Dict[str, Any], l2_anchors_map: Dict[str, Dict[str, Any]]
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Derive S1 & S2 pointLights and fx anchors purely from Blender-projected 3D anchors."""
    zid = zspec["id"]
    s1_lights: List[Dict[str, Any]] = []
    s1_fx: Dict[str, List[Dict[str, Any]]] = {"braziers": [], "chimneys": [], "furnaces": [], "heatSources": []}
    s2_lights: List[Dict[str, Any]] = []
    s2_fx: Dict[str, List[Dict[str, Any]]] = {"braziers": [], "chimneys": [], "furnaces": [], "heatSources": []}

    # Optional center rooftop braziers (suppressed automatically when wonder covers center)
    for rb in zspec.get("s2RoofBraziers", []):
        s2_fx["braziers"].append({"u": rb["u"], "v": rb["v"], "scale": rb.get("scale", 0.65), "isRooftop": True})
        s2_lights.append({
            "u": rb["u"], "v": rb["v"], "radius": 0.032,
            "color": [1.0, 0.50, 0.14], "intensity": 0.55, "flicker": 0.18, "kind": "brazier", "isRooftop": True,
        })

    for name, a in l2_anchors_map.items():
        if a.get("zone") != zid or not a.get("inFrame", True):
            continue
        cat = a.get("category", "")
        u, v = float(a["u"]), float(a["v"])
        if cat == "brazier_flame":
            s2_fx["braziers"].append({"u": u, "v": v, "scale": 0.68})
            s2_fx["heatSources"].append({"u": u, "v": v, "radius": 0.022, "strength": 0.65})
            s2_lights.append({
                "u": u, "v": v, "radius": 0.036,
                "color": [1.0, 0.48, 0.12], "intensity": 0.65, "flicker": 0.18, "kind": "brazier",
            })
        elif cat == "chimney_smoke":
            s2_fx["chimneys"].append({"u": u, "v": v, "scale": 0.62, "driftX": 0.35})
            if len(s1_fx["chimneys"]) == 0:
                s1_fx["chimneys"].append({"u": u, "v": v + 0.02, "scale": 0.45, "driftX": 0.30})
        elif cat == "furnace_glow":
            s2_fx["furnaces"].append({"u": u, "v": v, "scale": 0.58})
            s2_fx["heatSources"].append({"u": u, "v": v, "radius": 0.028, "strength": 0.78})
            s2_lights.append({
                "u": u, "v": v, "radius": 0.045,
                "color": [1.0, 0.38, 0.08], "intensity": 0.78, "flicker": 0.18, "kind": "forge",
            })
            if len(s1_fx["furnaces"]) == 0:
                s1_fx["furnaces"].append({"u": u, "v": v, "scale": 0.45})
                s1_lights.append({
                    "u": u, "v": v, "radius": 0.036,
                    "color": [1.0, 0.40, 0.08], "intensity": 0.58, "flicker": 0.16, "kind": "forge",
                })
        elif cat == "lantern_glow":
            s2_lights.append({
                "u": u, "v": v, "radius": 0.030,
                "color": [1.0, 0.58, 0.18], "intensity": 0.52, "flicker": 0.10, "kind": "lantern",
            })

    return {"pointLights": s1_lights, "fx": s1_fx}, {"pointLights": s2_lights, "fx": s2_fx}


def compile_scene(
    spec_path: Path, raw_dir: Path, nb3_dir: Path, out_dir: Path, repo_root: Path
) -> Dict[str, Any]:
    t0 = time.time()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    W, H = int(spec["resolution"][0]), int(spec["resolution"][1])
    out_dir.mkdir(parents=True, exist_ok=True)
    for sub in ["l2", "l2/zones", "l2/hd2k", "l3", "l3/props", "l3/hd2k", "actors", "shared"]:
        (out_dir / sub).mkdir(parents=True, exist_ok=True)

    model_path = resolve_model_path()
    sr = NeuralUpscaler2x(model_path)
    print(f"[compile] Loaded 2xNomosUni ({sr.model_sha256}) | logical={W}x{H} -> hd2k={W*2}x{H*2}")

    # Load Blender projected anchor dictionaries
    l2_anchors_raw = json.loads((raw_dir / "l2_anchors.json").read_text(encoding="utf-8"))
    l3_anchors_raw = json.loads((raw_dir / "l3_anchors.json").read_text(encoding="utf-8"))
    l2_anchors_map = l2_anchors_raw.get("anchors", {})
    l3_anchors_map = l3_anchors_raw.get("anchors", {})

    # ------------------------------------------------------------------
    # 1. L2 Base S0, S1, S2 Masters & Parallax Cutouts
    # ------------------------------------------------------------------
    l2_s0_rgb = load_rgb_resized(nb3_dir / "l2_s0_wild.png", (W, H))
    l2_s1_rgb = load_rgb_resized(nb3_dir / "l2_s1_all.png", (W, H))
    l2_s2_rgb = load_rgb_resized(nb3_dir / "l2_s2_all.png", (W, H))

    save_webp_rgb(l2_s0_rgb, out_dir / "l2/l2_s0_base.webp", quality=90)
    print("[compile] Upscaling L2 S0 base to 2.7K ...")
    l2_s0_2k = sr.upscale_rgb_2x(l2_s0_rgb)
    save_webp_rgb(l2_s0_2k, out_dir / "l2/hd2k/l2_s0_base_2k.webp", quality=88)

    # Plane 1 Far Backdrop
    p1_mask = load_gray_resized(raw_dir / "l2_plane1_far_mask.png", (W, H))
    p1_rgb = inpaint_far_plane1(l2_s0_rgb, p1_mask)
    save_webp_rgb(p1_rgb, out_dir / "l2/l2_plane1_far.webp", quality=88)
    save_webp_rgb(sr.upscale_rgb_2x(p1_rgb), out_dir / "l2/hd2k/l2_plane1_far_2k.webp", quality=86)

    # Plane 2 Midground Cutout Masks (S0/S1/S2 — preserves S1 scaffolding open sky gaps!)
    for st in (0, 1, 2):
        pm = load_gray_resized(raw_dir / f"l2_plane2_mid_s{st}_mask.png", (W, H))
        save_webp_rgb(np.stack([pm, pm, pm], axis=-1), out_dir / f"l2/l2_plane2_mask_s{st}.webp", lossless=True)

    # Plane 3 FG Framing (cut directly from S0 wild x Blender FG mask)
    p3_mask = load_gray_resized(raw_dir / "l2_plane3_fg_mask.png", (W, H))
    p3_rgba = np.dstack([bleed_rgb_into_transparent(l2_s0_rgb, p3_mask), p3_mask])
    save_webp_rgba(p3_rgba, out_dir / "l2/l2_plane3_fg.webp", quality=90)
    save_webp_rgba(sr.upscale_rgba_2x(p3_rgba), out_dir / "l2/hd2k/l2_plane3_fg_2k.webp", quality=88)

    # Copy L2 AOVs directly from Blender raw outputs
    for src_name, dst_rel in [
        ("l2_s0_depth16.png", "l2/l2_s0_depth.png"),
        ("l2_s0_normal.webp", "l2/l2_s0_normal.webp"),
        ("l2_s0_shadows_am.webp", "l2/l2_s0_shadows_am.webp"),
        ("l2_s0_shadows_pm.webp", "l2/l2_s0_shadows_pm.webp"),
        ("l2_s2_shadows_am.webp", "l2/l2_s2_shadows_am.webp"),
        ("l2_s2_shadows_pm.webp", "l2/l2_s2_shadows_pm.webp"),
        ("l2_water_mask.webp", "l2/l2_water_mask.webp"),
        ("l2_s2_object_id.png", "l2/l2_object_id.png"),
        ("l2_s2_object_id_legend.json", "l2/l2_object_id_legend.json"),
        ("l2_walk_paths_3d.json", "l2/l2_walk_paths_3d.json"),
    ]:
        shutil.copy2(raw_dir / src_name, out_dir / dst_rel)

    # ------------------------------------------------------------------
    # 2. L2 Per-Zone S1 & S2 Slicing via Blender Zone-ID + 2.7K Neural SR
    # ------------------------------------------------------------------
    l2_s1_zoneid = np.load(raw_dir / "l2_s1_zone_id.npy").astype(np.int32)
    l2_s2_zoneid = np.load(raw_dir / "l2_s2_zone_id.npy").astype(np.int32)
    l2_s1_objid = np.load(raw_dir / "l2_s1_object_id.npy").astype(np.int32)
    l2_s2_objid = np.load(raw_dir / "l2_s2_object_id.npy").astype(np.int32)

    l2_s1_depth = cv2.imread(str(raw_dir / "l2_s1_depth16.png"), cv2.IMREAD_UNCHANGED)
    l2_s2_depth = cv2.imread(str(raw_dir / "l2_s2_depth16.png"), cv2.IMREAD_UNCHANGED)
    l2_s1_norm = load_rgb_resized(raw_dir / "l2_s1_normal.webp", (W, H))
    l2_s2_norm = load_rgb_resized(raw_dir / "l2_s2_normal.webp", (W, H))

    emissive_obj_ids = spec.get("emissiveObjectIds", [12, 19])
    manifest_zones: List[Dict[str, Any]] = []

    for zspec in spec["zones"]:
        zid = zspec["id"]
        zidx = int(zspec["zoneIndex"])
        hs_anchor = l2_anchors_map.get(f"zone_{zid}")
        hotspot = (
            {"u": round(float(hs_anchor["u"]), 4), "v": round(float(hs_anchor["v"]), 4)}
            if hs_anchor
            else zspec.get("hotspot", {"u": 0.5, "v": 0.5})
        )
        s1_fx_pack, s2_fx_pack = build_zone_fx_from_anchors(zspec, l2_anchors_map)

        z_entry: Dict[str, Any] = {
            "id": zid,
            "name": zspec["name"],
            "stage1Name": zspec.get("stage1Name", zspec["name"]),
            "stage2Name": zspec.get("stage2Name", zspec["name"]),
            "zOrder": int(zspec.get("zOrder", 1)),
            "isWonder": bool(zspec.get("isWonder", False)),
            "suppressesRoofFireOfZone": zspec.get("suppressesRoofFireOfZone"),
            "requiresZone": zspec.get("requiresZone"),
            "requiresStage": int(zspec.get("requiresStage", 0)),
            "objectIds": zspec.get("objectIds", []),
            "hotspot": hotspot,
            "stages": {},
        }

        for st, master_rgb, zid_map, oid_map, d_img, n_img, fx_pack in [
            (1, l2_s1_rgb, l2_s1_zoneid, l2_s1_objid, l2_s1_depth, l2_s1_norm, s1_fx_pack),
            (2, l2_s2_rgb, l2_s2_zoneid, l2_s2_objid, l2_s2_depth, l2_s2_norm, s2_fx_pack),
        ]:
            z_bool = zid_map == zidx
            sky_bool = (oid_map == 0) | (oid_map == 3)
            # Keep wonder S1 scaffolding open gaps razor-crisp (zero dilation over sky/far mountains!)
            dil_px = 3 if (st == 1 and zspec.get("isWonder")) else 7
            feather = 2.0 if (st == 1 and zspec.get("isWonder")) else 3.4
            alpha_full = make_zone_alpha(z_bool, sky_bool, dilate_px=dil_px, feather_sigma=feather)
            x, y, rw, rh = bbox_from_alpha(alpha_full, pad=12)

            harm_rgb = harmonize_border_color(master_rgb, l2_s0_rgb, z_bool)
            crop_a = alpha_full[y : y + rh, x : x + rw]
            crop_rgb = bleed_rgb_into_transparent(harm_rgb[y : y + rh, x : x + rw], crop_a)
            crop_rgba = np.dstack([crop_rgb, crop_a])

            albedo_rel = f"l2/zones/zone_{zid}_s{st}.webp"
            albedo2k_rel = f"l2/hd2k/zone_{zid}_s{st}_2k.webp"
            depth_rel = f"l2/zones/zone_{zid}_s{st}_depth.png"
            norm_rel = f"l2/zones/zone_{zid}_s{st}_normal.webp"
            emi_rel = f"l2/zones/zone_{zid}_s{st}_emissive.webp"

            save_webp_rgba(crop_rgba, out_dir / albedo_rel, quality=90)
            sr_rgba = sr.upscale_rgba_2x(crop_rgba)
            save_webp_rgba(sr_rgba, out_dir / albedo2k_rel, quality=88)

            cv2.imwrite(str(out_dir / depth_rel), d_img[y : y + rh, x : x + rw])
            save_webp_rgb(n_img[y : y + rh, x : x + rw], out_dir / norm_rel, quality=88)

            fx_anchors = fx_pack["fx"]
            emi_full = extract_emissive_map(
                harm_rgb,
                oid_map,
                emissive_obj_ids,
                anchors=(fx_anchors.get("braziers", []) + fx_anchors.get("furnaces", [])),
            )
            save_webp_rgb(emi_full[y : y + rh, x : x + rw], out_dir / emi_rel, quality=86)

            z_entry["stages"][str(st)] = {
                "rect": [x, y, rw, rh],
                "albedo": albedo_rel,
                "albedo2k": albedo2k_rel,
                "depth": depth_rel,
                "normal": norm_rel,
                "emissive": emi_rel,
                "pointLights": fx_pack["pointLights"],
                "fx": fx_anchors,
            }
            print(f"[compile] Zone {zid} S{st}: rect=[{x},{y},{rw},{rh}] -> 2K {rw*2}x{rh*2}")

        manifest_zones.append(z_entry)

    # ------------------------------------------------------------------
    # 3. L3 Clean Backdrop, Seamless Blender-ID Occluders & 4 Props + 2.7K SR
    # ------------------------------------------------------------------
    l3_clean_rgb = load_rgb_resized(nb3_dir / "l3_clean.png", (W, H))
    save_webp_rgb(l3_clean_rgb, out_dir / "l3/l3_clean_base.webp", quality=90)
    print("[compile] Upscaling L3 clean backdrop to 2.7K ...")
    l3_clean_2k = sr.upscale_rgb_2x(l3_clean_rgb)
    save_webp_rgb(l3_clean_2k, out_dir / "l3/hd2k/l3_clean_base_2k.webp", quality=88)

    # Build L3 braziers from projected Blender anchors (no hardcoded scene pixels!)
    l3_braziers: List[Dict[str, Any]] = []
    wl_anchor = next((a for k, a in l3_anchors_map.items() if "waterline" in k.lower()), None)
    ship_wl_px = float(wl_anchor["px"][1]) if wl_anchor else float(H * 0.793)
    bridge_wl_y = min(ship_wl_px - H * 0.106, H * 0.655)
    for name, a in l3_anchors_map.items():
        if a.get("category") == "brazier_flame" and a.get("inFrame", True):
            is_bridge = name.startswith("bridge_")
            l3_braziers.append({
                "id": name,
                "u": round(float(a["u"]), 5),
                "v": round(float(a["v"]), 5),
                "scale": 1.05 if is_bridge else 0.55,
                "reflectWaterlineY": round(bridge_wl_y if is_bridge else bridge_wl_y - H * 0.046, 1),
            })

    l3_oid = np.load(raw_dir / "l3_clean_object_id.npy").astype(np.int32)
    l3_emi = extract_emissive_map(l3_clean_rgb, l3_oid, emissive_obj_ids, anchors=l3_braziers)
    save_webp_rgb(l3_emi, out_dir / "l3/l3_emissive.webp", quality=88)

    # Convert l3_sky_mask.png -> lossless l3/l3_sky_mask.webp
    l3_sky_u8 = load_gray_resized(raw_dir / "l3_sky_mask.png", (W, H))
    save_webp_rgb(np.stack([l3_sky_u8, l3_sky_u8, l3_sky_u8], axis=-1), out_dir / "l3/l3_sky_mask.webp", lossless=True)

    # Copy L3 AOVs from Blender raw outputs
    for src_name, dst_rel in [
        ("l3_clean_depth16.png", "l3/l3_depth.png"),
        ("l3_clean_normal.webp", "l3/l3_normal.webp"),
        ("l3_water_mask.webp", "l3/l3_water_mask.webp"),
        ("l3_shadows_am.webp", "l3/l3_shadows_am.webp"),
        ("l3_shadows_pm.webp", "l3/l3_shadows_pm.webp"),
        ("l3_full_object_id.png", "l3/l3_object_id.png"),
        ("l3_full_object_id_legend.json", "l3/l3_object_id_legend.json"),
        ("l3_walk_paths_3d.json", "l3/l3_walk_paths_3d.json"),
    ]:
        shutil.copy2(raw_dir / src_name, out_dir / dst_rel)

    # Seamless L3 occluder cutouts: l3_clean x Blender exact AA alpha masks (driven by spec.alphaMasks / defaults)
    spec_l3_occs = spec.get("l3Compile", {}).get("occluders") or [
        (m_cfg["filename"], Path(m_cfg["filename"]).stem.replace("_mask", "_occluder"))
        for m_cfg in spec.get("alphaMasks", [])
        if m_cfg.get("camera") == "Cam_L3" and "sky" not in m_cfg.get("filename", "")
    ]
    for mask_file, out_base in spec_l3_occs:
        mp = raw_dir / mask_file
        a_u8 = load_gray_resized(mp, (W, H)) if mp.exists() else np.zeros((H, W), dtype=np.uint8)
        rgb_b = bleed_rgb_into_transparent(l3_clean_rgb, a_u8)
        save_webp_rgba(np.dstack([rgb_b, a_u8]), out_dir / f"l3/{out_base}.webp", quality=90)
        a_2k = sr.upscale_alpha_2x_neural(a_u8)
        rgb_2k_b = bleed_rgb_into_transparent(l3_clean_2k, a_2k)
        save_webp_rgba(np.dstack([rgb_2k_b, a_2k]), out_dir / f"l3/hd2k/{out_base}_2k.webp", quality=88)

    # Empty L3 Plane 3 FG framing (L3 foreground occlusion is handled by exact Blender ID occluders)
    empty_fg = np.zeros((H, W, 4), dtype=np.uint8)
    save_webp_rgba(empty_fg, out_dir / "l3/l3_plane3_fg.webp", quality=85)
    save_webp_rgba(np.zeros((H * 2, W * 2, 4), dtype=np.uint8), out_dir / "l3/hd2k/l3_plane3_fg_2k.webp", quality=85)

    # Standalone Same-Camera L3 Props driven dynamically by spec.standaloneProps
    l3_props_raw_meta = json.loads((raw_dir / "l3_props_meta.json").read_text(encoding="utf-8")).get("props", {})
    manifest_l3_props: Dict[str, Any] = {}
    role_to_key = {
        "ship_rigid": "shipRigid",
        "ship_cloth": "shipCloth",
        "ship_pennant": "shipPennant",
        "harbor_lantern": "lantern",
    }
    for p_cfg in spec.get("standaloneProps", []):
        raw_key = p_cfg["id"]
        manifest_key = p_cfg.get("manifestKey") or role_to_key.get(raw_key, raw_key)
        raw_mask_name = p_cfg["maskFilename"]
        stem = Path(p_cfg["rgbFilename"]).stem.replace("wb_", "", 1)
        nb3_prop_rgb = load_rgb_resized(nb3_dir / f"{stem}.png", (W, H))
        alpha_nb3_path = nb3_dir / f"{stem}_alpha.png"
        alpha_full = (
            load_gray_resized(alpha_nb3_path, (W, H))
            if alpha_nb3_path.exists()
            else load_gray_resized(raw_dir / raw_mask_name, (W, H))
        )
        x, y, rw, rh = bbox_from_alpha(alpha_full, pad=6)
        crop_rgb_raw = nb3_prop_rgb[y : y + rh, x : x + rw]
        crop_a_raw = alpha_full[y : y + rh, x : x + rw]
        crop_rgb, crop_a = decontaminate_prop_halo(crop_rgb_raw, crop_a_raw)
        crop_rgba = np.dstack([crop_rgb, crop_a])

        albedo_rel = f"l3/props/{stem}.webp"
        albedo2k_rel = f"l3/hd2k/{stem}_2k.webp"
        save_webp_rgba(crop_rgba, out_dir / albedo_rel, quality=92)
        sr_prop = sr.upscale_rgba_2x(crop_rgba)
        save_webp_rgba(sr_prop, out_dir / albedo2k_rel, quality=90)

        rmeta = l3_props_raw_meta.get(raw_key, {})
        piv_scene = rmeta.get("pivot", {}).get("scenePx", [x + rw * 0.5, y + rh * 0.5])
        piv_u = float(np.clip((piv_scene[0] - x) / max(rw, 1), 0.0, 1.0))
        piv_v = float(np.clip((piv_scene[1] - y) / max(rh, 1), 0.0, 1.0))

        p_entry: Dict[str, Any] = {
            "albedo": albedo_rel,
            "albedo2k": albedo2k_rel,
            "rect": [x, y, rw, rh],
        }
        if manifest_key == "shipRigid":
            p_entry.update({
                "pivotUV": [round(piv_u, 4), round(piv_v, 4)],
                "waterlineY": round(ship_wl_px, 2),
                "bobAmpPx": float(p_cfg.get("bobAmpPx", 2.4)),
                "rollAmpRad": float(p_cfg.get("rollAmpRad", 0.010)),
                "bobFreq": float(p_cfg.get("bobFreq", 1.12)),
            })
        elif manifest_key == "shipCloth":
            p_entry.update({
                "attachedTo": "shipRigid",
                "gridCols": int(p_cfg.get("gridCols", 6)),
                "gridRows": int(p_cfg.get("gridRows", 4)),
                "pinnedTopRow": True,
                "waveAmpX": float(p_cfg.get("waveAmpX", 7.5)),
                "waveAmpY": float(p_cfg.get("waveAmpY", 4.0)),
                "windFreq": float(p_cfg.get("windFreq", 2.6)),
            })
        elif manifest_key == "shipPennant":
            p_entry.update({
                "attachedTo": "shipRigid",
                "hoistSide": p_cfg.get("hoistSide", "left"),
                "gridCols": int(p_cfg.get("gridCols", 8)),
                "gridRows": int(p_cfg.get("gridRows", 2)),
                "waveAmpY": float(p_cfg.get("waveAmpY", 5.8)),
                "windFreq": float(p_cfg.get("windFreq", 4.4)),
            })
        elif manifest_key == "lantern":
            anchors_p = rmeta.get("anchors", {})
            glow_anchor = next((v for k, v in anchors_p.items() if "glow" in k.lower() or "flame" in k.lower()), None)
            glow_px = glow_anchor.get("scenePx") if glow_anchor else [x + rw * 0.8, y + rh * 0.2]
            # Strictly prop-local UV inside [x, y, rw, rh] (matching wb2_cinema_engine._initL3Lantern!)
            light_u = float(np.clip((glow_px[0] - x) / max(rw, 1), 0.0, 1.0))
            light_v = float(np.clip((glow_px[1] - y) / max(rh, 1), 0.0, 1.0))
            # Combined rigid post + stone pedestal + hanging cage stays grounded (swingAmpRad=0.0 unless spec overrides!)
            p_entry.update({
                "pivotLocalUV": [round(piv_u, 4), round(piv_v, 4)],
                "lightAnchorUV": [round(light_u, 4), round(light_v, 4)],
                "swingAmpRad": float(p_cfg.get("swingAmpRad", 0.0)),
                "swingFreq": float(p_cfg.get("swingFreq", 1.55)),
            })
        manifest_l3_props[manifest_key] = p_entry
        print(f"[compile] L3 prop {manifest_key}: rect=[{x},{y},{rw},{rh}] -> 2K {rw*2}x{rh*2}")

    # ------------------------------------------------------------------
    # 4. Shared Assets & Track A Actors Reuse (+ 3-White-Dot Cleanup)
    # ------------------------------------------------------------------
    shared_cfg = spec.get("sharedAssets", {})
    for rel_src in [shared_cfg.get("skyCloudsTile"), shared_cfg.get("canvasGrain")]:
        if rel_src:
            src_p = repo_root / rel_src
            if src_p.exists():
                shutil.copy2(src_p, out_dir / "shared" / src_p.name)

    manifest_actors: Dict[str, Any] = {}
    for actor_key, acfg in spec.get("actors", {}).items():
        meta_src = repo_root / acfg["meta"]
        img_src = repo_root / acfg["image"]
        img2k_src = repo_root / acfg["image2k"] if acfg.get("image2k") else None
        cleanup = acfg.get("whiteDotCleanup", [])

        meta_dst = out_dir / "actors" / meta_src.name
        img_dst = out_dir / "actors" / img_src.name
        meta_obj = json.loads(meta_src.read_text(encoding="utf-8"))
        if img2k_src and img2k_src.exists():
            meta_obj["image2k"] = img2k_src.name
        meta_dst.write_text(json.dumps(meta_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        im1 = np.array(Image.open(img_src).convert("RGBA"), dtype=np.uint8)
        if cleanup:
            im1, rem1 = clean_sprite_white_dots(im1, cleanup, scale_factor=0.5)
            print(f"[compile] Cleaned {rem1} stray white pixels from {img_src.name}")
        save_webp_rgba(im1, img_dst, quality=92)

        entry: Dict[str, Any] = {
            "image": f"actors/{img_src.name}",
            "meta": f"actors/{meta_src.name}",
        }
        if img2k_src and img2k_src.exists():
            im2 = np.array(Image.open(img2k_src).convert("RGBA"), dtype=np.uint8)
            if cleanup:
                im2, rem2 = clean_sprite_white_dots(im2, cleanup, scale_factor=1.0)
                print(f"[compile] Cleaned {rem2} stray white pixels from {img2k_src.name}")
            img2k_dst = out_dir / "actors" / img2k_src.name
            save_webp_rgba(im2, img2k_dst, quality=92)
            entry["image2k"] = f"actors/{img2k_src.name}"

        manifest_actors[actor_key] = entry

    # ------------------------------------------------------------------
    # 5. Emit Unified Data-Driven `wb2_manifest.json`
    # ------------------------------------------------------------------
    manifest: Dict[str, Any] = {
        "schemaVersion": "wb2-1.0",
        "sceneId": spec["sceneId"],
        "title": spec["title"],
        "subtitle": spec.get("subtitle", ""),
        "logicalResolution": [W, H],
        "hd2kResolution": [W * 2, H * 2],
        "baseDir": spec.get("runtimeBaseDir", f"./assets/scenes_wb2/{spec['sceneId']}"),
        "srModel": {"name": MODEL_NAME, "sha256": sr.model_sha256},
        "sunKeyframes": spec["sunKeyframes"],
        "weathers": spec.get("weathers", ["clear", "rain", "storm", "snow", "autumn"]),
        "l2": {
            "assets": {
                "s0Base": "l2/l2_s0_base.webp",
                "s0Base2k": "l2/hd2k/l2_s0_base_2k.webp",
                "s0Depth": "l2/l2_s0_depth.png",
                "s0Normal": "l2/l2_s0_normal.webp",
                "s0ShadowsAm": "l2/l2_s0_shadows_am.webp",
                "s0ShadowsPm": "l2/l2_s0_shadows_pm.webp",
                "s2ShadowsAm": "l2/l2_s2_shadows_am.webp",
                "s2ShadowsPm": "l2/l2_s2_shadows_pm.webp",
                "waterMask": "l2/l2_water_mask.webp",
                "objectId": "l2/l2_object_id.png",
                "objectIdLegend": "l2/l2_object_id_legend.json",
                "plane1Far": "l2/l2_plane1_far.webp",
                "plane1Far2k": "l2/hd2k/l2_plane1_far_2k.webp",
                "plane2MaskS0": "l2/l2_plane2_mask_s0.webp",
                "plane2MaskS1": "l2/l2_plane2_mask_s1.webp",
                "plane2MaskS2": "l2/l2_plane2_mask_s2.webp",
                "plane3Fg": "l2/l2_plane3_fg.webp",
                "plane3Fg2k": "l2/hd2k/l2_plane3_fg_2k.webp",
                "skyCloudsTile": "shared/sky_clouds_tile.webp",
                "canvasGrain": "shared/canvas_grain.webp",
            },
            "horizonY": float(spec.get("l2", {}).get("horizonY", 0.26)),
            "parallax": spec.get("l2", {}).get("parallax", {}),
            "l3EntryZone": spec.get("l2", {}).get("l3EntryZone", {}),
            "zones": manifest_zones,
            "walkPathsFile": "l2/l2_walk_paths_3d.json",
            "actorSpawns": spec.get("l2", {}).get("actorSpawns", []),
        },
        "l3": {
            "assets": {
                "cleanBase": "l3/l3_clean_base.webp",
                "cleanBase2k": "l3/hd2k/l3_clean_base_2k.webp",
                "depth": "l3/l3_depth.png",
                "normal": "l3/l3_normal.webp",
                "emissive": "l3/l3_emissive.webp",
                "waterMask": "l3/l3_water_mask.webp",
                "skyMask": "l3/l3_sky_mask.webp",
                "shadowsAm": "l3/l3_shadows_am.webp",
                "shadowsPm": "l3/l3_shadows_pm.webp",
                "objectId": "l3/l3_object_id.png",
                "objectIdLegend": "l3/l3_object_id_legend.json",
                "dockFgOccluder": "l3/l3_dock_fg_occluder.webp",
                "dockFgOccluder2k": "l3/hd2k/l3_dock_fg_occluder_2k.webp",
                "bridgeParapetOccluder": "l3/l3_bridge_parapet_occluder.webp",
                "bridgeParapetOccluder2k": "l3/hd2k/l3_bridge_parapet_occluder_2k.webp",
                "harborPropsOccluder": "l3/l3_harbor_props_occluder.webp",
                "harborPropsOccluder2k": "l3/hd2k/l3_harbor_props_occluder_2k.webp",
                "plane3Fg": "l3/l3_plane3_fg.webp",
                "plane3Fg2k": "l3/hd2k/l3_plane3_fg_2k.webp",
            },
            "horizonY": float(spec.get("l3", {}).get("horizonY", 0.25)),
            "waterlineY": round(ship_wl_px, 2),
            "reflectWaterlineUV": round(bridge_wl_y / H, 4),
            "parallax": spec.get("l3", {}).get("parallax", {}),
            "props": manifest_l3_props,
            "braziers": l3_braziers,
            "skyLanternZones": spec.get("l3", {}).get("skyLanternZones", []),
            "walkPathsFile": "l3/l3_walk_paths_3d.json",
            "actorSpawns": spec.get("l3", {}).get("actorSpawns", []),
        },
        "actors": manifest_actors,
        "audioProfile": spec.get("audioProfile", {"defaultLayer": "L2", "l2Layer": "L2", "l3Layer": "L3"}),
    }

    manifest_path = out_dir / "wb2_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    elapsed = time.time() - t0
    print(f"[compile] DONE! Wrote {manifest_path} in {elapsed:.1f}s")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="WB2 Data-Driven Asset Slicer & 2.7K SR Compiler")
    ap.add_argument("--spec", required=True, help="Path to wb2_scene_spec.json")
    ap.add_argument("--raw-dir", required=True, help="Directory with Blender raw AOV outputs")
    ap.add_argument("--nb3-dir", required=True, help="Directory with NB3 painted PNGs")
    ap.add_argument("--out-dir", required=True, help="Output compiled runtime asset directory")
    ap.add_argument("--repo-root", default=".", help="Repository root for read-only shared references")
    args = ap.parse_args()

    compile_scene(
        Path(args.spec).resolve(),
        Path(args.raw_dir).resolve(),
        Path(args.nb3_dir).resolve(),
        Path(args.out_dir).resolve(),
        Path(args.repo_root).resolve(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
