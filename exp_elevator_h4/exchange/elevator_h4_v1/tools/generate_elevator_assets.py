#!/usr/bin/env python3
"""
Starfire Experiment H4 (T8: Orbital Space Elevator First Segment)
Deterministic Procedural PBR Texture Suite + Formal glTF 2.0 (.glb) Prototype Generator.

Pure Python 3.12 + Pillow (zero Blender, zero numpy required).
100% compatible with h2_compare_loader.js & F1/F3 WebGL2 shaders:
  - Vertex attributes: POSITION (VEC3), NORMAL (VEC3), TANGENT (VEC4),
    TEXCOORD_0 (VEC2), COLOR_0 (VEC4), _PART_ID (SCALAR), indices (UINT16/UINT32)
  - Embedded PNG PBR textures:
      * baseColor (sRGB)
      * metallicRoughness (Linear: R=AO, G=Roughness, B=Metallic)
      * normal (Linear tangent-space OpenGL +X/+Y/+Z)
      * emissive (sRGB, optional)
  - Strict outward CCW winding, finite UVs, orthogonal unit tangents, and
    automated metric/clearance assertions before writing any GLB.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import shutil
import struct
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter

EXP_DIR = Path(__file__).resolve().parent.parent
SPEC_PATH = EXP_DIR / "elevator_spec.json"
ASSETS_DIR = EXP_DIR / "assets"
TEX_DIR = ASSETS_DIR / "textures"
MESH_DIR = ASSETS_DIR / "meshes"

H2A_REF_TEX_DIR = Path("/home/antigravity/ref_h2a_443d8d0/exp_orbit_h2a/exchange/station_v1/assets/textures")
REPO_MAPS_DIR = EXP_DIR.parent / "assets" / "maps"

Vec2 = Tuple[float, float]
Vec3 = Tuple[float, float, float]
Vec4 = Tuple[float, float, float, float]

EX: Vec3 = (1.0, 0.0, 0.0)
EY: Vec3 = (0.0, 1.0, 0.0)
EZ: Vec3 = (0.0, 0.0, 1.0)


# =============================================================================
# 1. Pure-Python 3D Vector Math
# =============================================================================
def vadd(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vmul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def vdot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vcross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def vlen(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def vnorm(a: Vec3) -> Vec3:
    l = vlen(a)
    if l < 1e-12:
        return (0.0, 1.0, 0.0)
    inv = 1.0 / l
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def clamp_u8(v: float) -> int:
    if v <= 0.0:
        return 0
    if v >= 255.0:
        return 255
    return int(round(v))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


# =============================================================================
# 2. Pure-Python + Pillow Toroidal Painterly PBR Texture Generator
# =============================================================================
def tile_noise_l(size: int, freq_x: int, freq_y: int, seed: int) -> Image.Image:
    """Seamless toroidal smooth bicubic noise in L mode [0..255]."""
    rng = random.Random(seed)
    grid = [rng.randint(0, 255) for _ in range(freq_x * freq_y)]
    base = Image.new("L", (freq_x, freq_y))
    base.putdata(grid)
    # Tile 3x3 before bicubic upsampling for exact seamless toroidal wrap
    tiled = Image.new("L", (freq_x * 3, freq_y * 3))
    for ty in range(3):
        for tx in range(3):
            tiled.paste(base, (tx * freq_x, ty * freq_y))
    up = tiled.resize((size * 3, size * 3), Image.Resampling.BICUBIC)
    return up.crop((size, size, size * 2, size * 2))


def fbm_l(size: int, octaves: Sequence[Tuple[int, int, float]], seed: int) -> List[float]:
    """Multi-octave seamless toroidal fBm returning floats in [0.0, 1.0]."""
    n_pix = size * size
    acc = [0.0] * n_pix
    wsum = 0.0
    for idx, (fx, fy, weight) in enumerate(octaves):
        img = tile_noise_l(size, fx, fy, seed + idx * 131)
        raw = img.tobytes()
        inv = weight / 255.0
        for i in range(n_pix):
            acc[i] += raw[i] * inv
        wsum += weight
    if wsum > 0.0:
        inv_w = 1.0 / wsum
        for i in range(n_pix):
            acc[i] *= inv_w
    return acc


def draw_wrapped_poly(draw: ImageDraw.ImageDraw, pts: Sequence[Tuple[float, float]], size: int, fill) -> None:
    """Draw polygon with 3x3 toroidal wrap so brushstrokes never create UV seams."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ox_list = [0]
    if min(xs) < 0:
        ox_list.append(size)
    if max(xs) >= size:
        ox_list.append(-size)
    oy_list = [0]
    if min(ys) < 0:
        oy_list.append(size)
    if max(ys) >= size:
        oy_list.append(-size)
    for ox in ox_list:
        for oy in oy_list:
            draw.polygon([(p[0] + ox, p[1] + oy) for p in pts], fill=fill)


def draw_wrapped_rect(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, size: int, fill) -> None:
    draw_wrapped_poly(draw, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], size, fill)


def make_impasto_layer(
    size: int,
    count: int,
    seed: int,
    angle_base_deg: float,
    angle_jitter_deg: float,
    len_range: Tuple[float, float],
    wid_range: Tuple[float, float],
) -> Tuple[Image.Image, Image.Image]:
    """Generate seamless toroidal oil brushstroke value & warm/cool shift maps (L, centered at 128)."""
    rng = random.Random(seed)
    h_img = Image.new("L", (size, size), 128)
    t_img = Image.new("L", (size, size), 128)
    hd = ImageDraw.Draw(h_img)
    td = ImageDraw.Draw(t_img)

    for _ in range(count):
        cx = rng.uniform(0.0, size)
        cy = rng.uniform(0.0, size)
        hl = rng.uniform(len_range[0], len_range[1]) * 0.5
        hw = rng.uniform(wid_range[0], wid_range[1]) * 0.5
        ang = math.radians(angle_base_deg + rng.uniform(-angle_jitter_deg, angle_jitter_deg))
        ca, sa = math.cos(ang), math.sin(ang)
        # Slightly organic 6-point flat-bristle stroke polygon
        local = [
            (-hl, -hw * 0.72),
            (0.0, -hw),
            (hl, -hw * 0.78),
            (hl * 1.05, hw * 0.72),
            (0.0, hw),
            (-hl * 1.05, hw * 0.78),
        ]
        pts = [(cx + lx * ca - ly * sa, cy + lx * sa + ly * ca) for lx, ly in local]
        hv = rng.randint(84, 174)
        tv = rng.randint(86, 170)
        draw_wrapped_poly(hd, pts, size, fill=hv)
        draw_wrapped_poly(td, pts, size, fill=tv)

    # Gentle toroidal blur via 3x3 tile to preserve seamless wrap
    def blur_toroidal(im: Image.Image, radius: float) -> Image.Image:
        t = Image.new("L", (size * 3, size * 3))
        for ty in range(3):
            for tx in range(3):
                t.paste(im, (tx * size, ty * size))
        t = t.filter(ImageFilter.GaussianBlur(radius=radius))
        return t.crop((size, size, size * 2, size * 2))

    return blur_toroidal(h_img, 1.4), blur_toroidal(t_img, 1.8)


def height_img_to_normal_rgb(h_img: Image.Image, strength: float) -> Image.Image:
    """Convert L-mode heightfield [0..255] into OpenGL tangent-space RGB normal map (+X,+Y,+Z)."""
    w, h = h_img.size
    # Wrapped 3x3 Sobel gradients via C-speed ImageChops.offset
    h_l = ImageChops.offset(h_img, 1, 0).tobytes()
    h_r = ImageChops.offset(h_img, -1, 0).tobytes()
    h_u = ImageChops.offset(h_img, 0, 1).tobytes()
    h_d = ImageChops.offset(h_img, 0, -1).tobytes()
    h_ul = ImageChops.offset(h_img, 1, 1).tobytes()
    h_ur = ImageChops.offset(h_img, -1, 1).tobytes()
    h_dl = ImageChops.offset(h_img, 1, -1).tobytes()
    h_dr = ImageChops.offset(h_img, -1, -1).tobytes()

    scale = strength / (8.0 * 255.0)
    out = bytearray(w * h * 3)
    oi = 0
    for i in range(w * h):
        gx = ((h_ur[i] + 2 * h_r[i] + h_dr[i]) - (h_ul[i] + 2 * h_l[i] + h_dl[i])) * scale
        gy = ((h_ul[i] + 2 * h_u[i] + h_ur[i]) - (h_dl[i] + 2 * h_d[i] + h_dr[i])) * scale
        nx = -gx
        ny = -gy
        nz = 1.0
        inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
        out[oi] = clamp_u8((nx * inv * 0.5 + 0.5) * 255.0)
        out[oi + 1] = clamp_u8((ny * inv * 0.5 + 0.5) * 255.0)
        out[oi + 2] = clamp_u8((nz * inv * 0.5 + 0.5) * 255.0)
        oi += 3
    return Image.frombytes("RGB", (w, h), bytes(out))


def save_png(img: Image.Image, path: Path) -> Dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", optimize=True)
    raw = path.read_bytes()
    return {
        "width": img.size[0],
        "height": img.size[1],
        "mode": img.mode,
        "bytes": len(raw),
        "sha256": sha256_bytes(raw),
    }


def build_ceramic_textures(tex_dir: Path, size: int = 512) -> Dict[str, Dict]:
    """Bone-white ceramic (#ddd7c8) with painterly brushwork & warm-umber panel seams."""
    fbm = fbm_l(size, [(6, 6, 0.45), (14, 14, 0.30), (32, 32, 0.17), (64, 64, 0.08)], seed=401)
    brush_h_im, brush_t_im = make_impasto_layer(size, 280, seed=402, angle_base_deg=14.0, angle_jitter_deg=18.0, len_range=(28, 76), wid_range=(7, 18))
    bh = brush_h_im.tobytes()
    bt = brush_t_im.tobytes()

    # Architectural panel seam mask (0=flat, 1=deep seam) + bevel height + fasteners
    seam_im = Image.new("L", (size, size), 0)
    bevel_im = Image.new("L", (size, size), 182)
    sd = ImageDraw.Draw(seam_im)
    bd = ImageDraw.Draw(bevel_im)

    # Major panel seams (2x2 staggered industrial ceramic hull tiles)
    half = size // 2
    qtr = size // 4
    # Horizontal seams at y=0, y=half
    for sy in (0, half):
        draw_wrapped_rect(bd, 0, sy - 6, size, sy + 6, size, 128)
        draw_wrapped_rect(bd, 0, sy - 3, size, sy + 3, size, 52)
        draw_wrapped_rect(sd, 0, sy - 2, size, sy + 2, size, 235)
    # Staggered vertical seams
    # Top row: x=0, x=half; Bottom row: x=qtr, x=3*qtr
    for sx in (0, half):
        draw_wrapped_rect(bd, sx - 5, 0, sx + 5, half, size, 130)
        draw_wrapped_rect(bd, sx - 2, 0, sx + 2, half, size, 58)
        draw_wrapped_rect(sd, sx - 2, 0, sx + 2, half, size, 220)
    for sx in (qtr, 3 * qtr):
        draw_wrapped_rect(bd, sx - 5, half, sx + 5, size, size, 130)
        draw_wrapped_rect(bd, sx - 2, half, sx + 2, size, size, 58)
        draw_wrapped_rect(sd, sx - 2, half, sx + 2, size, size, 220)
    # Subtle sub-seam lines
    for sy in (qtr, 3 * qtr):
        draw_wrapped_rect(bd, 0, sy - 2, size, sy + 2, size, 148)
        draw_wrapped_rect(sd, 0, sy - 1, size, sy + 1, size, 135)
    # Recessed fastener sockets near tile corners
    fastener_pts = [
        (18, 18), (half - 18, 18), (half + 18, 18), (size - 18, 18),
        (18, half - 18), (half - 18, half - 18), (half + 18, half - 18), (size - 18, half - 18),
        (qtr + 18, half + 18), (3 * qtr - 18, half + 18), (3 * qtr + 18, half + 18), (qtr - 18, half + 18),
        (qtr + 18, size - 18), (3 * qtr - 18, size - 18), (3 * qtr + 18, size - 18), (qtr - 18, size - 18),
    ]
    for fx, fy in fastener_pts:
        bd.ellipse([fx - 5, fy - 5, fx + 5, fy + 5], fill=82)
        sd.ellipse([fx - 3, fy - 3, fx + 3, fy + 3], fill=210)

    # Smooth bevel slightly (toroidal)
    t_bev = Image.new("L", (size * 3, size * 3))
    for ty in range(3):
        for tx in range(3):
            t_bev.paste(bevel_im, (tx * size, ty * size))
    bevel_im = t_bev.filter(ImageFilter.GaussianBlur(radius=1.2)).crop((size, size, size * 2, size * 2))
    bev = bevel_im.tobytes()
    sem = seam_im.tobytes()

    bc_buf = bytearray(size * size * 3)
    mr_buf = bytearray(size * size * 3)
    h_buf = bytearray(size * size)

    # Target #ddd7c8 = (221, 215, 200), recessed warm umber seam = (114, 99, 80)
    for i in range(size * size):
        n = (fbm[i] - 0.5) * 2.0
        b_val = (bh[i] - 128) / 128.0
        b_tmp = (bt[i] - 128) / 128.0
        s = sem[i] / 255.0

        # Painterly bone ceramic base + subtle warm/cool pigment modulation
        r = 221.0 + n * 10.0 + b_val * 9.0 + b_tmp * 6.0
        g = 215.0 + n * 9.5 + b_val * 8.5 + b_tmp * 2.5
        b = 200.0 + n * 9.0 + b_val * 7.5 - b_tmp * 5.5

        # Warm-umber glaze inside panel seams & fasteners
        r = r * (1.0 - s * 0.48) + 106.0 * (s * 0.48)
        g = g * (1.0 - s * 0.52) + 92.0 * (s * 0.52)
        b = b * (1.0 - s * 0.58) + 76.0 * (s * 0.58)

        k = i * 3
        bc_buf[k] = clamp_u8(r)
        bc_buf[k + 1] = clamp_u8(g)
        bc_buf[k + 2] = clamp_u8(b)

        # R=AO, G=Roughness (0.76..0.90), B=Metallic (0.04..0.07)
        ao = 0.94 - s * 0.52 + b_val * 0.03
        rough = 0.79 + n * 0.04 - b_val * 0.03 + s * 0.10
        metal = 0.055 + s * 0.02
        mr_buf[k] = clamp_u8(ao * 255.0)
        mr_buf[k + 1] = clamp_u8(rough * 255.0)
        mr_buf[k + 2] = clamp_u8(metal * 255.0)

        # Combined heightfield for normal map
        hv = bev[i] + b_val * 22.0 + n * 10.0
        h_buf[i] = clamp_u8(hv)

    bc_im = Image.frombytes("RGB", (size, size), bytes(bc_buf))
    mr_im = Image.frombytes("RGB", (size, size), bytes(mr_buf))
    h_im = Image.frombytes("L", (size, size), bytes(h_buf))
    nm_im = height_img_to_normal_rgb(h_im, strength=4.2)
    em_im = Image.new("RGB", (size, size), (0, 0, 0))

    return {
        "ceramic_baseColor.png": {**save_png(bc_im, tex_dir / "ceramic_baseColor.png"), "material": "ceramic", "channel": "baseColor", "color_space": "sRGB"},
        "ceramic_metallicRoughness.png": {**save_png(mr_im, tex_dir / "ceramic_metallicRoughness.png"), "material": "ceramic", "channel": "metallicRoughness", "color_space": "Linear (R=AO, G=Roughness, B=Metallic)"},
        "ceramic_normal.png": {**save_png(nm_im, tex_dir / "ceramic_normal.png"), "material": "ceramic", "channel": "normal", "color_space": "Linear (Tangent-Space OpenGL +X/+Y/+Z)"},
        "ceramic_emissive.png": {**save_png(em_im, tex_dir / "ceramic_emissive.png"), "material": "ceramic", "channel": "emissive", "color_space": "sRGB"},
    }


def build_graphite_textures(tex_dir: Path, size: int = 512) -> Dict[str, Dict]:
    """Brushed dark graphite (#3d4249) with dark crevices, machined sheen & structural rivets."""
    # Anisotropic brushed streaks + broader metal variation
    fbm_brush = fbm_l(size, [(6, 48, 0.45), (12, 96, 0.35), (24, 160, 0.20)], seed=501)
    fbm_broad = fbm_l(size, [(5, 5, 0.55), (12, 12, 0.30), (28, 28, 0.15)], seed=502)
    brush_h_im, _ = make_impasto_layer(size, 180, seed=503, angle_base_deg=0.0, angle_jitter_deg=7.0, len_range=(40, 100), wid_range=(4, 10))
    bh = brush_h_im.tobytes()

    crev_im = Image.new("L", (size, size), 0)
    riv_im = Image.new("L", (size, size), 0)
    bev_im = Image.new("L", (size, size), 150)
    cd = ImageDraw.Draw(crev_im)
    rd = ImageDraw.Draw(riv_im)
    bd = ImageDraw.Draw(bev_im)

    # Structural plate seams & reinforcement flange grooves
    step = size // 4
    for pos in (0, size // 2):
        draw_wrapped_rect(bd, 0, pos - 5, size, pos + 5, size, 72)
        draw_wrapped_rect(cd, 0, pos - 3, size, pos + 3, size, 235)
        draw_wrapped_rect(bd, pos - 5, 0, pos + 5, size, size, 72)
        draw_wrapped_rect(cd, pos - 3, 0, pos + 3, size, size, 235)
    for pos in (step, 3 * step):
        draw_wrapped_rect(bd, 0, pos - 2, size, pos + 2, size, 112)
        draw_wrapped_rect(cd, 0, pos - 1, size, pos + 1, size, 150)

    # Raised machined rivet rows flanking the main structural seams
    for row_y in (14, size // 2 - 14, size // 2 + 14, size - 14):
        for rx in range(20, size, 32):
            bd.ellipse([rx - 4, row_y - 4, rx + 4, row_y + 4], fill=235)
            rd.ellipse([rx - 3, row_y - 3, rx + 3, row_y + 3], fill=210)
            cd.ellipse([rx - 5, row_y - 5, rx + 5, row_y + 5], outline=165, width=1)

    t_bev = Image.new("L", (size * 3, size * 3))
    for ty in range(3):
        for tx in range(3):
            t_bev.paste(bev_im, (tx * size, ty * size))
    bev_im = t_bev.filter(ImageFilter.GaussianBlur(radius=1.0)).crop((size, size, size * 2, size * 2))
    bev = bev_im.tobytes()
    crv = crev_im.tobytes()
    riv = riv_im.tobytes()

    bc_buf = bytearray(size * size * 3)
    mr_buf = bytearray(size * size * 3)
    h_buf = bytearray(size * size)

    # Target #3d4249 = (61, 66, 73)
    for i in range(size * size):
        nb = (fbm_brush[i] - 0.5) * 2.0
        ng = (fbm_broad[i] - 0.5) * 2.0
        bv = (bh[i] - 128) / 128.0
        c = crv[i] / 255.0
        rv = riv[i] / 255.0

        r = 61.0 + nb * 8.5 + ng * 7.0 + bv * 4.5 + rv * 18.0
        g = 66.0 + nb * 9.0 + ng * 7.5 + bv * 4.5 + rv * 19.0
        b = 73.0 + nb * 9.5 + ng * 8.0 + bv * 5.0 + rv * 21.0

        # Deepen crevices so internal truss shadows never wash out to flat grey
        r *= (1.0 - c * 0.58)
        g *= (1.0 - c * 0.58)
        b *= (1.0 - c * 0.55)

        k = i * 3
        bc_buf[k] = clamp_u8(r)
        bc_buf[k + 1] = clamp_u8(g)
        bc_buf[k + 2] = clamp_u8(b)

        ao = 0.91 - c * 0.56 + rv * 0.06
        rough = 0.44 + nb * 0.06 - rv * 0.08 + c * 0.18
        metal = 0.81 - c * 0.20 + rv * 0.07
        mr_buf[k] = clamp_u8(ao * 255.0)
        mr_buf[k + 1] = clamp_u8(rough * 255.0)
        mr_buf[k + 2] = clamp_u8(metal * 255.0)

        h_buf[i] = clamp_u8(bev[i] + nb * 18.0 + bv * 10.0)

    bc_im = Image.frombytes("RGB", (size, size), bytes(bc_buf))
    mr_im = Image.frombytes("RGB", (size, size), bytes(mr_buf))
    h_im = Image.frombytes("L", (size, size), bytes(h_buf))
    nm_im = height_img_to_normal_rgb(h_im, strength=4.6)
    em_im = Image.new("RGB", (size, size), (0, 0, 0))

    return {
        "graphite_baseColor.png": {**save_png(bc_im, tex_dir / "graphite_baseColor.png"), "material": "graphite", "channel": "baseColor", "color_space": "sRGB"},
        "graphite_metallicRoughness.png": {**save_png(mr_im, tex_dir / "graphite_metallicRoughness.png"), "material": "graphite", "channel": "metallicRoughness", "color_space": "Linear (R=AO, G=Roughness, B=Metallic)"},
        "graphite_normal.png": {**save_png(nm_im, tex_dir / "graphite_normal.png"), "material": "graphite", "channel": "normal", "color_space": "Linear (Tangent-Space OpenGL +X/+Y/+Z)"},
        "graphite_emissive.png": {**save_png(em_im, tex_dir / "graphite_emissive.png"), "material": "graphite", "channel": "emissive", "color_space": "sRGB"},
    }


def build_ochre_textures(tex_dir: Path, size: int = 512) -> Dict[str, Dict]:
    """Ochre-gold maintenance armor (#c99235) with diagonal louver grooves & painterly brushwork."""
    fbm = fbm_l(size, [(6, 6, 0.45), (16, 16, 0.30), (36, 36, 0.17), (72, 72, 0.08)], seed=601)
    brush_h_im, brush_t_im = make_impasto_layer(size, 240, seed=602, angle_base_deg=-22.0, angle_jitter_deg=15.0, len_range=(26, 70), wid_range=(6, 15))
    bh = brush_h_im.tobytes()
    bt = brush_t_im.tobytes()

    louver_im = Image.new("L", (size, size), 0)
    seam_im = Image.new("L", (size, size), 0)
    bev_im = Image.new("L", (size, size), 185)
    ld = ImageDraw.Draw(louver_im)
    sd = ImageDraw.Draw(seam_im)
    bd = ImageDraw.Draw(bev_im)

    # Diagonal maintenance louver grooves inside two recessed louver panels
    for py0, py1 in ((48, 208), (304, 464)):
        # Frame border
        bd.rectangle([32, py0, size - 32, py1], outline=80, width=6)
        sd.rectangle([34, py0 + 2, size - 34, py1 - 2], outline=220, width=3)
        # Diagonal louver slats (clipped by drawing inside box)
        step = 26
        for offset in range(-size, size * 2, step):
            # Line from (offset, py0) to (offset + (py1-py0), py1)
            pts = [
                (offset, py0 + 8),
                (offset + 7, py0 + 8),
                (offset + 7 + (py1 - py0 - 16), py1 - 8),
                (offset + (py1 - py0 - 16), py1 - 8),
            ]
            ld.polygon(pts, fill=225)
            bd.polygon(pts, fill=54)
        # Mask outside louver box cleanly
        ld.rectangle([0, py0, 38, py1], fill=0)
        ld.rectangle([size - 38, py0, size, py1], fill=0)
        bd.rectangle([0, py0, 32, py1], fill=185)
        bd.rectangle([size - 32, py0, size, py1], fill=185)

    # Perimeter bolted service plate seams
    for pos in (0, size // 2):
        draw_wrapped_rect(bd, 0, pos - 4, size, pos + 4, size, 66)
        draw_wrapped_rect(sd, 0, pos - 2, size, pos + 2, size, 235)
    draw_wrapped_rect(bd, 0, 0, 5, size, size, 75)
    draw_wrapped_rect(sd, 0, 0, 2, size, size, 220)

    t_bev = Image.new("L", (size * 3, size * 3))
    for ty in range(3):
        for tx in range(3):
            t_bev.paste(bev_im, (tx * size, ty * size))
    bev_im = t_bev.filter(ImageFilter.GaussianBlur(radius=1.1)).crop((size, size, size * 2, size * 2))
    bev = bev_im.tobytes()
    lou = louver_im.tobytes()
    sem = seam_im.tobytes()

    bc_buf = bytearray(size * size * 3)
    mr_buf = bytearray(size * size * 3)
    h_buf = bytearray(size * size)

    # Target #c99235 = (201, 146, 53)
    for i in range(size * size):
        n = (fbm[i] - 0.5) * 2.0
        bv = (bh[i] - 128) / 128.0
        btv = (bt[i] - 128) / 128.0
        lv = lou[i] / 255.0
        sv = sem[i] / 255.0

        r = 204.0 + n * 14.0 + bv * 12.0 + btv * 8.0
        g = 148.0 + n * 11.0 + bv * 9.0 + btv * 4.0
        b = 52.0 + n * 7.0 + bv * 5.0 - btv * 5.0

        # Dark graphite recessed louver channels
        if lv > 0.01:
            r = r * (1.0 - lv * 0.72) + 46.0 * (lv * 0.72)
            g = g * (1.0 - lv * 0.72) + 50.0 * (lv * 0.72)
            b = b * (1.0 - lv * 0.65) + 56.0 * (lv * 0.65)
        if sv > 0.01:
            r *= (1.0 - sv * 0.54)
            g *= (1.0 - sv * 0.56)
            b *= (1.0 - sv * 0.58)

        k = i * 3
        bc_buf[k] = clamp_u8(r)
        bc_buf[k + 1] = clamp_u8(g)
        bc_buf[k + 2] = clamp_u8(b)

        dark = max(lv, sv)
        ao = 0.92 - dark * 0.56
        rough = 0.41 + n * 0.05 - bv * 0.03 + dark * 0.16
        metal = 0.53 + lv * 0.22 - sv * 0.10
        mr_buf[k] = clamp_u8(ao * 255.0)
        mr_buf[k + 1] = clamp_u8(rough * 255.0)
        mr_buf[k + 2] = clamp_u8(metal * 255.0)

        h_buf[i] = clamp_u8(bev[i] + bv * 18.0 + n * 10.0)

    bc_im = Image.frombytes("RGB", (size, size), bytes(bc_buf))
    mr_im = Image.frombytes("RGB", (size, size), bytes(mr_buf))
    h_im = Image.frombytes("L", (size, size), bytes(h_buf))
    nm_im = height_img_to_normal_rgb(h_im, strength=4.8)
    em_im = Image.new("RGB", (size, size), (0, 0, 0))

    return {
        "ochre_baseColor.png": {**save_png(bc_im, tex_dir / "ochre_baseColor.png"), "material": "ochre", "channel": "baseColor", "color_space": "sRGB"},
        "ochre_metallicRoughness.png": {**save_png(mr_im, tex_dir / "ochre_metallicRoughness.png"), "material": "ochre", "channel": "metallicRoughness", "color_space": "Linear (R=AO, G=Roughness, B=Metallic)"},
        "ochre_normal.png": {**save_png(nm_im, tex_dir / "ochre_normal.png"), "material": "ochre", "channel": "normal", "color_space": "Linear (Tangent-Space OpenGL +X/+Y/+Z)"},
        "ochre_emissive.png": {**save_png(em_im, tex_dir / "ochre_emissive.png"), "material": "ochre", "channel": "emissive", "color_space": "sRGB"},
    }


def build_tether_textures(tex_dir: Path, size: int = 512) -> Dict[str, Dict]:
    """Dark woven carbon-nanotube tether ribbon (#2b3038) with tension splines & scale hashes."""
    fbm = fbm_l(size, [(8, 24, 0.50), (16, 48, 0.35), (32, 96, 0.15)], seed=701)

    bc_buf = bytearray(size * size * 3)
    mr_buf = bytearray(size * size * 3)
    h_buf = bytearray(size * size)

    two_pi = 2.0 * math.pi
    for y in range(size):
        vy = y / size
        # Crisp subtle periodic calibration band along vertical length
        cal_band = 1.0 if (y % 128) in (0, 1, 2, 3) else 0.0
        for x in range(size):
            i = y * size + x
            vx = x / size
            n = (fbm[i] - 0.5) * 2.0

            # Chevron braided carbon-nanotube weave (symmetric around x=0.5)
            dx = abs(vx - 0.5)
            chevron = 0.5 + 0.5 * math.sin((dx * 28.0 + vy * 24.0) * two_pi)
            cross_w = 0.5 + 0.5 * math.sin((dx * 28.0 - vy * 24.0) * two_pi)
            weave = 0.65 * chevron + 0.35 * cross_w

            # Longitudinal structural tension ribs at x=0.14, 0.50, 0.86
            rib = 0.0
            for rx in (0.14, 0.50, 0.86):
                d = abs(vx - rx)
                if d < 0.04:
                    rib = max(rib, math.cos(d / 0.04 * math.pi * 0.5))

            base_r = 40.0 + weave * 14.0 + rib * 12.0 + n * 5.0 + cal_band * 24.0
            base_g = 45.0 + weave * 15.0 + rib * 13.0 + n * 5.5 + cal_band * 26.0
            base_b = 53.0 + weave * 17.0 + rib * 15.0 + n * 6.0 + cal_band * 28.0

            k = i * 3
            bc_buf[k] = clamp_u8(base_r)
            bc_buf[k + 1] = clamp_u8(base_g)
            bc_buf[k + 2] = clamp_u8(base_b)

            ao = 0.48 + weave * 0.40 + rib * 0.10
            rough = 0.56 - weave * 0.10 - rib * 0.08 + n * 0.04
            metal = 0.46 + rib * 0.16 + weave * 0.08
            mr_buf[k] = clamp_u8(ao * 255.0)
            mr_buf[k + 1] = clamp_u8(rough * 255.0)
            mr_buf[k + 2] = clamp_u8(metal * 255.0)

            h_buf[i] = clamp_u8(90.0 + weave * 105.0 + rib * 55.0)

    bc_im = Image.frombytes("RGB", (size, size), bytes(bc_buf))
    mr_im = Image.frombytes("RGB", (size, size), bytes(mr_buf))
    h_im = Image.frombytes("L", (size, size), bytes(h_buf))
    nm_im = height_img_to_normal_rgb(h_im, strength=5.0)
    em_im = Image.new("RGB", (size, size), (0, 0, 0))

    return {
        "tether_baseColor.png": {**save_png(bc_im, tex_dir / "tether_baseColor.png"), "material": "tether", "channel": "baseColor", "color_space": "sRGB"},
        "tether_metallicRoughness.png": {**save_png(mr_im, tex_dir / "tether_metallicRoughness.png"), "material": "tether", "channel": "metallicRoughness", "color_space": "Linear (R=AO, G=Roughness, B=Metallic)"},
        "tether_normal.png": {**save_png(nm_im, tex_dir / "tether_normal.png"), "material": "tether", "channel": "normal", "color_space": "Linear (Tangent-Space OpenGL +X/+Y/+Z)"},
        "tether_emissive.png": {**save_png(em_im, tex_dir / "tether_emissive.png"), "material": "tether", "channel": "emissive", "color_space": "sRGB"},
    }


def build_beacon_textures(tex_dir: Path, size: int = 256) -> Dict[str, Dict]:
    """Warm amber signal beacons (#f6d594) framed in recessed dark graphite bezel."""
    bc_buf = bytearray(size * size * 3)
    mr_buf = bytearray(size * size * 3)
    em_buf = bytearray(size * size * 3)
    h_buf = bytearray(size * size)

    border = 18
    for y in range(size):
        ny = (y / (size - 1)) * 2.0 - 1.0
        for x in range(size):
            nx = (x / (size - 1)) * 2.0 - 1.0
            i = y * size + x
            k = i * 3
            in_bezel = (x < border or x >= size - border or y < border or y >= size - border)
            if in_bezel:
                bc_buf[k:k + 3] = bytes((48, 52, 58))
                mr_buf[k:k + 3] = bytes((210, 120, 205))
                em_buf[k:k + 3] = bytes((0, 0, 0))
                h_buf[i] = 220
            else:
                r2 = min(1.0, (nx * nx * 0.72 + ny * ny * 0.72))
                glow = max(0.0, 1.0 - r2 * 0.58)
                rib = 0.94 + 0.06 * math.sin(y * 0.35)
                # Warm amber #f6d594 -> bright warm center #fff1c6
                r = (242.0 + 13.0 * glow) * rib
                g = (196.0 + 42.0 * glow) * rib
                b = (122.0 + 68.0 * glow) * rib
                bc_buf[k] = clamp_u8(r)
                bc_buf[k + 1] = clamp_u8(g)
                bc_buf[k + 2] = clamp_u8(b)

                mr_buf[k] = 255
                mr_buf[k + 1] = 58
                mr_buf[k + 2] = 24

                em_buf[k] = clamp_u8(r * (0.72 + 0.28 * glow))
                em_buf[k + 1] = clamp_u8(g * (0.68 + 0.32 * glow))
                em_buf[k + 2] = clamp_u8(b * (0.60 + 0.40 * glow))

                h_buf[i] = clamp_u8(125.0 + glow * 45.0 + math.sin(y * 0.35) * 6.0)

    bc_im = Image.frombytes("RGB", (size, size), bytes(bc_buf))
    mr_im = Image.frombytes("RGB", (size, size), bytes(mr_buf))
    em_im = Image.frombytes("RGB", (size, size), bytes(em_buf))
    h_im = Image.frombytes("L", (size, size), bytes(h_buf))
    nm_im = height_img_to_normal_rgb(h_im, strength=2.4)

    return {
        "beacon_baseColor.png": {**save_png(bc_im, tex_dir / "beacon_baseColor.png"), "material": "beacon", "channel": "baseColor", "color_space": "sRGB"},
        "beacon_metallicRoughness.png": {**save_png(mr_im, tex_dir / "beacon_metallicRoughness.png"), "material": "beacon", "channel": "metallicRoughness", "color_space": "Linear (R=AO, G=Roughness, B=Metallic)"},
        "beacon_normal.png": {**save_png(nm_im, tex_dir / "beacon_normal.png"), "material": "beacon", "channel": "normal", "color_space": "Linear (Tangent-Space OpenGL +X/+Y/+Z)"},
        "beacon_emissive.png": {**save_png(em_im, tex_dir / "beacon_emissive.png"), "material": "beacon", "channel": "emissive", "color_space": "sRGB"},
    }


def generate_all_textures() -> Dict[str, Dict]:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, Dict] = {}
    manifest.update(build_ceramic_textures(TEX_DIR, 512))
    manifest.update(build_graphite_textures(TEX_DIR, 512))
    manifest.update(build_ochre_textures(TEX_DIR, 512))
    manifest.update(build_tether_textures(TEX_DIR, 512))
    manifest.update(build_beacon_textures(TEX_DIR, 256))

    # Copy shared H2A runtime assets locally so H4 needs ZERO H2A ref mounts at runtime
    for fname, meta in (
        ("f3_impasto_brush_512.png", {"material": "shared_f3_brush", "channel": "RGBA_impasto", "color_space": "Linear (R=Height, G=dU, B=dV, A=PigmentShift)"}),
        ("diag_uv_checker_1024.png", {"material": "diagnostic", "channel": "uv_checker", "color_space": "sRGB"}),
    ):
        src = H2A_REF_TEX_DIR / fname
        dst = TEX_DIR / fname
        if not src.exists():
            raise FileNotFoundError(f"Missing required shared texture: {src}")
        shutil.copy2(src, dst)
        with Image.open(dst) as im:
            w, h = im.size
            mode = im.mode
        raw = dst.read_bytes()
        manifest[fname] = {
            **meta,
            "width": w,
            "height": h,
            "mode": mode,
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
            "copied_from": str(src),
        }

    # Copy planet albedo locally as well for self-contained HTTP serving
    planet_src = REPO_MAPS_DIR / "planet_albedo_land.webp"
    if planet_src.exists():
        planet_dst = TEX_DIR / "planet_albedo_land.webp"
        shutil.copy2(planet_src, planet_dst)
        with Image.open(planet_dst) as im:
            w, h = im.size
            mode = im.mode
        raw = planet_dst.read_bytes()
        manifest["planet_albedo_land.webp"] = {
            "material": "planet_l0",
            "channel": "albedo_land",
            "color_space": "sRGB",
            "width": w,
            "height": h,
            "mode": mode,
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
            "copied_from": str(planet_src),
        }

    (TEX_DIR / "textures_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


# =============================================================================
# 3. Pure-Python Multi-Material glTF 2.0 (.glb) Builder + Strict Validator
# =============================================================================
class PrimitiveBuffer:
    def __init__(self, material_name: str, part_id: int = 0):
        self.material_name = material_name
        self.part_id = part_id
        self.positions: List[Vec3] = []
        self.normals: List[Vec3] = []
        self.tangents: List[Vec4] = []
        self.uvs: List[Vec2] = []
        self.colors: List[Vec4] = []
        self.part_ids: List[float] = []
        self.indices: List[int] = []

    def add_triangle(
        self,
        p0: Vec3, p1: Vec3, p2: Vec3,
        uv0: Vec2, uv1: Vec2, uv2: Vec2,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
        n0: Optional[Vec3] = None,
        n1: Optional[Vec3] = None,
        n2: Optional[Vec3] = None,
        part_id: Optional[int] = None,
    ) -> None:
        e1 = vsub(p1, p0)
        e2 = vsub(p2, p0)
        face_c = vcross(e1, e2)
        area2 = vlen(face_c)
        if area2 < 1e-10:
            return
        fn = vmul(face_c, 1.0 / area2)

        ns = (
            vnorm(n0) if n0 is not None else fn,
            vnorm(n1) if n1 is not None else fn,
            vnorm(n2) if n2 is not None else fn,
        )
        # Ensure vertex normals always agree with outward CCW face normal
        for nk in ns:
            if vdot(nk, fn) < 0.0:
                raise ValueError(f"Inverted vertex normal vs CCW face normal in {self.material_name}: dot={vdot(nk, fn):.4f}")

        du1 = uv1[0] - uv0[0]
        dv1 = uv1[1] - uv0[1]
        du2 = uv2[0] - uv0[0]
        dv2 = uv2[1] - uv0[1]
        det = du1 * dv2 - du2 * dv1
        if abs(det) > 1e-10:
            inv_det = 1.0 / det
            raw_t = vmul(vsub(vmul(e1, dv2), vmul(e2, dv1)), inv_det)
            raw_b = vmul(vsub(vmul(e2, du1), vmul(e1, du2)), inv_det)
        else:
            raw_t = e1
            raw_b = e2

        pid = float(self.part_id if part_id is None else part_id)
        base = len(self.positions)
        pts = (p0, p1, p2)
        uvs = (uv0, uv1, uv2)
        for k in range(3):
            nk = ns[k]
            tk = vsub(raw_t, vmul(nk, vdot(nk, raw_t)))
            tl = vlen(tk)
            if tl < 1e-10:
                ref = (1.0, 0.0, 0.0) if abs(nk[0]) < 0.85 else (0.0, 1.0, 0.0)
                tk = vnorm(vcross(nk, ref))
                w_sign = 1.0
            else:
                tk = vmul(tk, 1.0 / tl)
                w_sign = 1.0 if vdot(vcross(nk, tk), raw_b) >= 0.0 else -1.0

            self.positions.append(pts[k])
            self.normals.append(nk)
            self.tangents.append((tk[0], tk[1], tk[2], w_sign))
            self.uvs.append(uvs[k])
            self.colors.append(col)
            self.part_ids.append(pid)

        self.indices.extend((base, base + 1, base + 2))

    def add_quad(
        self,
        p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3,
        uv0: Vec2, uv1: Vec2, uv2: Vec2, uv3: Vec2,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
        n0: Optional[Vec3] = None, n1: Optional[Vec3] = None,
        n2: Optional[Vec3] = None, n3: Optional[Vec3] = None,
        part_id: Optional[int] = None,
    ) -> None:
        self.add_triangle(p0, p1, p2, uv0, uv1, uv2, col, n0, n1, n2, part_id)
        self.add_triangle(p0, p2, p3, uv0, uv2, uv3, col, n0, n2, n3, part_id)


class ElevatorGlbAsset:
    """Multi-material glTF 2.0 binary exporter with sculptural parametric helpers."""

    def __init__(self, name: str, part_id: int = 0):
        self.name = name
        self.default_part_id = part_id
        self.materials: Dict[str, Dict] = {}
        self.material_order: List[str] = []
        self.primitives: Dict[str, PrimitiveBuffer] = {}
        self._register_standard_materials()

    def _register_standard_materials(self) -> None:
        self.define_material(
            "mat_ceramic",
            base_color_png=TEX_DIR / "ceramic_baseColor.png",
            metal_rough_png=TEX_DIR / "ceramic_metallicRoughness.png",
            normal_png=TEX_DIR / "ceramic_normal.png",
            emissive_png=None,
            base_color_factor=(1.0, 1.0, 1.0, 1.0),
            metallic_factor=1.0,
            roughness_factor=1.0,
            part_id_default=self.default_part_id,
        )
        self.define_material(
            "mat_graphite",
            base_color_png=TEX_DIR / "graphite_baseColor.png",
            metal_rough_png=TEX_DIR / "graphite_metallicRoughness.png",
            normal_png=TEX_DIR / "graphite_normal.png",
            emissive_png=None,
            base_color_factor=(1.0, 1.0, 1.0, 1.0),
            metallic_factor=1.0,
            roughness_factor=1.0,
            part_id_default=self.default_part_id,
        )
        self.define_material(
            "mat_ochre",
            base_color_png=TEX_DIR / "ochre_baseColor.png",
            metal_rough_png=TEX_DIR / "ochre_metallicRoughness.png",
            normal_png=TEX_DIR / "ochre_normal.png",
            emissive_png=None,
            base_color_factor=(1.0, 1.0, 1.0, 1.0),
            metallic_factor=1.0,
            roughness_factor=1.0,
            part_id_default=self.default_part_id,
        )
        self.define_material(
            "mat_tether",
            base_color_png=TEX_DIR / "tether_baseColor.png",
            metal_rough_png=TEX_DIR / "tether_metallicRoughness.png",
            normal_png=TEX_DIR / "tether_normal.png",
            emissive_png=None,
            base_color_factor=(1.0, 1.0, 1.0, 1.0),
            metallic_factor=1.0,
            roughness_factor=1.0,
            part_id_default=self.default_part_id,
        )
        self.define_material(
            "mat_beacon",
            base_color_png=TEX_DIR / "beacon_baseColor.png",
            metal_rough_png=TEX_DIR / "beacon_metallicRoughness.png",
            normal_png=TEX_DIR / "beacon_normal.png",
            emissive_png=TEX_DIR / "beacon_emissive.png",
            base_color_factor=(1.0, 1.0, 1.0, 1.0),
            metallic_factor=1.0,
            roughness_factor=1.0,
            emissive_factor=(1.50, 1.25, 0.72),
            part_id_default=self.default_part_id,
        )

    def define_material(
        self,
        mat_name: str,
        base_color_png: Optional[Path] = None,
        metal_rough_png: Optional[Path] = None,
        normal_png: Optional[Path] = None,
        emissive_png: Optional[Path] = None,
        base_color_factor: Vec4 = (1.0, 1.0, 1.0, 1.0),
        metallic_factor: float = 1.0,
        roughness_factor: float = 1.0,
        emissive_factor: Vec3 = (0.0, 0.0, 0.0),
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

    # --- Sculptural 3D Geometry Primitives (Strictly Outward CCW + w=+1.0 UVs) ---
    def add_box(
        self,
        mat_name: str,
        center: Vec3,
        ex: Vec3, ey: Vec3, ez: Vec3,
        hx: float, hy: float, hz: float,
        uv_scale: float = 0.12,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
        uv_rect: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        pb = self.prim(mat_name)
        ex, ey, ez = vnorm(ex), vnorm(ey), vnorm(ez)
        # Ensure right-handed local frame
        if vdot(vcross(ex, ey), ez) < 0.0:
            ez = vmul(ez, -1.0)
        dx, dy, dz = vmul(ex, hx), vmul(ey, hy), vmul(ez, hz)
        c = center
        v = [
            vsub(vsub(vsub(c, dx), dy), dz),  # 0: ---
            vsub(vsub(vadd(c, dx), dy), dz),  # 1: +--
            vsub(vadd(vadd(c, dx), dy), dz),  # 2: ++-
            vsub(vadd(vsub(c, dx), dy), dz),  # 3: -+-
            vadd(vsub(vsub(c, dx), dy), dz),  # 4: --+
            vadd(vsub(vadd(c, dx), dy), dz),  # 5: +-+
            vadd(vadd(vadd(c, dx), dy), dz),  # 6: +++
            vadd(vadd(vsub(c, dx), dy), dz),  # 7: -++
        ]
        faces = (
            (4, 5, 6, 7, 2.0 * hx, 2.0 * hy),  # +Z
            (1, 0, 3, 2, 2.0 * hx, 2.0 * hy),  # -Z
            (5, 1, 2, 6, 2.0 * hz, 2.0 * hy),  # +X
            (0, 4, 7, 3, 2.0 * hz, 2.0 * hy),  # -X
            (7, 6, 2, 3, 2.0 * hx, 2.0 * hz),  # +Y
            (0, 1, 5, 4, 2.0 * hx, 2.0 * hz),  # -Y
        )
        for i0, i1, i2, i3, wm, hm in faces:
            if uv_rect is not None:
                u0, v0, u1, v1 = uv_rect
            else:
                u0, v0 = 0.0, 0.0
                u1, v1 = max(0.04, wm * uv_scale), max(0.04, hm * uv_scale)
            pb.add_quad(v[i0], v[i1], v[i2], v[i3], (u0, v0), (u1, v0), (u1, v1), (u0, v1), col=col)

    def add_aabb_box(
        self,
        mat_name: str,
        x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
        uv_scale: float = 0.12,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
        uv_rect: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        self.add_box(
            mat_name,
            ((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5),
            EX, EY, EZ,
            (x1 - x0) * 0.5, (y1 - y0) * 0.5, (z1 - z0) * 0.5,
            uv_scale=uv_scale, col=col, uv_rect=uv_rect,
        )

    def add_strut(
        self,
        mat_name: str,
        p0: Vec3, p1: Vec3,
        half_w: float, half_t: float,
        up_hint: Vec3 = EZ,
        uv_scale: float = 0.15,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
    ) -> None:
        d = vsub(p1, p0)
        length = vlen(d)
        if length < 1e-6:
            return
        ey = vmul(d, 1.0 / length)
        hint = vnorm(up_hint)
        if abs(vdot(ey, hint)) > 0.94:
            hint = EX if abs(ey[0]) < 0.8 else EY
        ex = vnorm(vcross(ey, hint))
        ez = vnorm(vcross(ex, ey))
        center = vmul(vadd(p0, p1), 0.5)
        self.add_box(mat_name, center, ex, ey, ez, half_w, length * 0.5, half_t, uv_scale=uv_scale, col=col)

    def add_lofted_xz_prism(
        self,
        mat_name: str,
        slices: Sequence[Tuple[float, Sequence[Vec2]]],
        cap_bottom: bool = True,
        cap_top: bool = True,
        uv_scale: float = 0.10,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
    ) -> None:
        """
        Loft closed XZ loops along increasing Y.
        Each loop MUST be wound CCW when viewed from +Y (i.e. x = R cos(a), z = -R sin(a)).
        """
        pb = self.prim(mat_name)
        m = len(slices[0][1])
        # Build side walls between consecutive slices
        v_acc = 0.0
        for s_idx in range(len(slices) - 1):
            y0, loop0 = slices[s_idx]
            y1, loop1 = slices[s_idx + 1]
            # Average slant distance for consistent V coordinate
            slant_sum = 0.0
            for k in range(m):
                p0 = (loop0[k][0], y0, loop0[k][1])
                p1 = (loop1[k][0], y1, loop1[k][1])
                slant_sum += vlen(vsub(p1, p0))
            dv = max(0.02, (slant_sum / m) * uv_scale)
            u_acc = 0.0
            for k in range(m):
                kn = (k + 1) % m
                p00 = (loop0[k][0], y0, loop0[k][1])
                p10 = (loop0[kn][0], y0, loop0[kn][1])
                p11 = (loop1[kn][0], y1, loop1[kn][1])
                p01 = (loop1[k][0], y1, loop1[k][1])
                edge_len = 0.5 * (vlen(vsub(p10, p00)) + vlen(vsub(p11, p01)))
                du = max(0.02, edge_len * uv_scale)
                pb.add_quad(
                    p00, p10, p11, p01,
                    (u_acc, v_acc), (u_acc + du, v_acc), (u_acc + du, v_acc + dv), (u_acc, v_acc + dv),
                    col=col,
                )
                u_acc += du
            v_acc += dv

        if cap_bottom:
            y0, loop0 = slices[0]
            cx = sum(p[0] for p in loop0) / m
            cz = sum(p[1] for p in loop0) / m
            c0 = (cx, y0, cz)
            for k in range(m):
                kn = (k + 1) % m
                pa = (loop0[kn][0], y0, loop0[kn][1])
                pb_pt = (loop0[k][0], y0, loop0[k][1])
                pb.add_triangle(
                    c0, pa, pb_pt,
                    (0.5, 0.5),
                    (0.5 + (pa[0] - cx) * uv_scale, 0.5 + (pa[2] - cz) * uv_scale),
                    (0.5 + (pb_pt[0] - cx) * uv_scale, 0.5 + (pb_pt[2] - cz) * uv_scale),
                    col=col,
                )

        if cap_top:
            y1, loop1 = slices[-1]
            cx = sum(p[0] for p in loop1) / m
            cz = sum(p[1] for p in loop1) / m
            c1 = (cx, y1, cz)
            for k in range(m):
                kn = (k + 1) % m
                pa = (loop1[k][0], y1, loop1[k][1])
                pb_pt = (loop1[kn][0], y1, loop1[kn][1])
                pb.add_triangle(
                    c1, pa, pb_pt,
                    (0.5, 0.5),
                    (0.5 + (pa[0] - cx) * uv_scale, 0.5 - (pa[2] - cz) * uv_scale),
                    (0.5 + (pb_pt[0] - cx) * uv_scale, 0.5 - (pb_pt[2] - cz) * uv_scale),
                    col=col,
                )

    @staticmethod
    def chamfer_rect_xz_ccw(cx: float, cz: float, hx: float, hz: float, ch: float) -> List[Vec2]:
        """8-vertex chamfered rectangle in XZ wound CCW from +Y (x=cos, z=-sin)."""
        c = min(ch, hx * 0.75, hz * 0.75)
        return [
            (cx + hx, cz + hz - c),
            (cx + hx, cz - hz + c),
            (cx + hx - c, cz - hz),
            (cx - hx + c, cz - hz),
            (cx - hx, cz - hz + c),
            (cx - hx, cz + hz - c),
            (cx - hx + c, cz + hz),
            (cx + hx - c, cz + hz),
        ]

    def add_chamfered_box(
        self,
        mat_name: str,
        x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
        ch_xz: float = 0.20,
        ch_y: float = 0.20,
        uv_scale: float = 0.10,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
    ) -> None:
        """Watertight 3-axis chamfered hard-sci-fi armor block with exact AABB [x0,x1]x[y0,y1]x[z0,z1]."""
        cx = 0.5 * (x0 + x1)
        cz = 0.5 * (z0 + z1)
        hx = 0.5 * (x1 - x0)
        hz = 0.5 * (z1 - z0)
        hy = 0.5 * (y1 - y0)
        cy = min(ch_y, hy * 0.45)
        inset = min(cy, hx * 0.42, hz * 0.42)
        c_mid = min(ch_xz, hx * 0.45, hz * 0.45)
        c_cap = max(0.01, c_mid * 0.65)
        loop_cap = self.chamfer_rect_xz_ccw(cx, cz, hx - inset, hz - inset, c_cap)
        loop_mid = self.chamfer_rect_xz_ccw(cx, cz, hx, hz, c_mid)
        slices = [
            (y0, loop_cap),
            (y0 + cy, loop_mid),
            (y1 - cy, loop_mid),
            (y1, loop_cap),
        ]
        self.add_lofted_xz_prism(mat_name, slices, cap_bottom=True, cap_top=True, uv_scale=uv_scale, col=col)

    def add_hollow_octagonal_ring(
        self,
        profile_ry_mat: Sequence[Tuple[float, float, str, Vec4]],
        uv_scale: float = 0.08,
    ) -> None:
        """
        Revolve a closed CCW (apothem_r, y) cross-section around an 8-sided octagon
        with flat sides aligned to ±X and ±Z.
        Each entry (r, y, mat_for_edge_starting_here, col) defines a vertex and the
        material for the segment from j -> (j+1)%m.
        Zero faces cross the inner bore!
        """
        sides = 8
        cos_pi8 = math.cos(math.pi / 8.0)
        dirs = []
        for k in range(sides):
            a = math.pi / 8.0 + k * (math.pi / 4.0)
            # CCW from +Y: x = R cos(a), z = -R sin(a)
            dirs.append((math.cos(a) / cos_pi8, -math.sin(a) / cos_pi8))

        m = len(profile_ry_mat)
        for j in range(m):
            jn = (j + 1) % m
            r0, y0, mat_name, col = profile_ry_mat[j]
            r1, y1, _, _ = profile_ry_mat[jn]
            pb = self.prim(mat_name)
            seg_len = math.hypot(r1 - r0, y1 - y0)
            if seg_len < 1e-7:
                continue
            dv = max(0.02, seg_len * uv_scale)
            u_acc = 0.0
            for k in range(sides):
                kn = (k + 1) % sides
                dx0, dz0 = dirs[k]
                dx1, dz1 = dirs[kn]
                p00 = (r0 * dx0, y0, r0 * dz0)
                p10 = (r0 * dx1, y0, r0 * dz1)
                p11 = (r1 * dx1, y1, r1 * dz1)
                p01 = (r1 * dx0, y1, r1 * dz0)
                edge_len = 0.5 * (vlen(vsub(p10, p00)) + vlen(vsub(p11, p01)))
                du = max(0.02, edge_len * uv_scale)
                pb.add_quad(
                    p00, p10, p11, p01,
                    (u_acc, 0.0), (u_acc + du, 0.0), (u_acc + du, dv), (u_acc, dv),
                    col=col,
                )
                u_acc += du

    def add_revolved_z(
        self,
        mat_name: str,
        cx: float, cy: float,
        profile_rz: Sequence[Tuple[float, float, bool]],
        segs: int = 36,
        uv_scale: float = 0.8,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
    ) -> None:
        """
        Revolve a closed CCW (r, z) cross-section around the Z axis centered at (cx, cy).
        Each tuple (r, z, smooth_edge) uses smooth radial normals on cylindrical edges when True.
        """
        pb = self.prim(mat_name)
        m = len(profile_rz)
        angles = [2.0 * math.pi * k / segs for k in range(segs)]
        ca = [math.cos(a) for a in angles]
        sa = [math.sin(a) for a in angles]

        for j in range(m):
            jn = (j + 1) % m
            r0, z0, smooth = profile_rz[j]
            r1, z1, _ = profile_rz[jn]
            dr = r1 - r0
            dz = z1 - z0
            seg_len = math.hypot(dr, dz)
            if seg_len < 1e-7:
                continue
            dv = max(0.02, seg_len * uv_scale)
            # Outward normal in (r, z) plane is (+dz, -dr)
            nr = dz / seg_len
            nz = -dr / seg_len
            u_acc = 0.0
            for k in range(segs):
                kn = (k + 1) % segs
                p00 = (cx + r0 * ca[k], cy + r0 * sa[k], z0)
                p10 = (cx + r0 * ca[kn], cy + r0 * sa[kn], z0)
                p11 = (cx + r1 * ca[kn], cy + r1 * sa[kn], z1)
                p01 = (cx + r1 * ca[k], cy + r1 * sa[k], z1)
                edge_len = 0.5 * (vlen(vsub(p10, p00)) + vlen(vsub(p11, p01)))
                du = max(0.02, edge_len * uv_scale)
                if smooth:
                    n_k = (nr * ca[k], nr * sa[k], nz)
                    n_kn = (nr * ca[kn], nr * sa[kn], nz)
                    pb.add_quad(
                        p00, p10, p11, p01,
                        (u_acc, 0.0), (u_acc + du, 0.0), (u_acc + du, dv), (u_acc, dv),
                        col=col, n0=n_k, n1=n_kn, n2=n_kn, n3=n_k,
                    )
                else:
                    pb.add_quad(
                        p00, p10, p11, p01,
                        (u_acc, 0.0), (u_acc + du, 0.0), (u_acc + du, dv), (u_acc, dv),
                        col=col,
                    )
                u_acc += du

    def add_cylinder_z(
        self,
        mat_name: str,
        cx: float, cy: float, z0: float, z1: float,
        radius: float,
        segs: int = 24,
        uv_scale: float = 0.8,
        col: Vec4 = (1.0, 1.0, 1.0, 1.0),
    ) -> None:
        pb = self.prim(mat_name)
        angles = [2.0 * math.pi * k / segs for k in range(segs)]
        ca = [math.cos(a) for a in angles]
        sa = [math.sin(a) for a in angles]
        dv = max(0.04, (z1 - z0) * uv_scale)
        u_acc = 0.0
        for k in range(segs):
            kn = (k + 1) % segs
            p00 = (cx + radius * ca[k], cy + radius * sa[k], z0)
            p10 = (cx + radius * ca[kn], cy + radius * sa[kn], z0)
            p11 = (cx + radius * ca[kn], cy + radius * sa[kn], z1)
            p01 = (cx + radius * ca[k], cy + radius * sa[k], z1)
            du = max(0.02, vlen(vsub(p10, p00)) * uv_scale)
            n_k = (ca[k], sa[k], 0.0)
            n_kn = (ca[kn], sa[kn], 0.0)
            pb.add_quad(
                p00, p10, p11, p01,
                (u_acc, 0.0), (u_acc + du, 0.0), (u_acc + du, dv), (u_acc, dv),
                col=col, n0=n_k, n1=n_kn, n2=n_kn, n3=n_k,
            )
            u_acc += du
            # +Z cap
            c1 = (cx, cy, z1)
            pb.add_triangle(
                c1, p01, p11,
                (0.5, 0.5),
                (0.5 + radius * ca[k] * uv_scale, 0.5 + radius * sa[k] * uv_scale),
                (0.5 + radius * ca[kn] * uv_scale, 0.5 + radius * sa[kn] * uv_scale),
                col=col,
            )
            # -Z cap
            c0 = (cx, cy, z0)
            pb.add_triangle(
                c0, p10, p00,
                (0.5, 0.5),
                (0.5 - radius * ca[kn] * uv_scale, 0.5 + radius * sa[kn] * uv_scale),
                (0.5 - radius * ca[k] * uv_scale, 0.5 + radius * sa[k] * uv_scale),
                col=col,
            )

    # --- Strict Geometry Integrity & Metric Self-Audit ---
    def verify_geometry(self) -> Dict:
        total_tris = 0
        total_verts = 0
        min_pos = [1e18, 1e18, 1e18]
        max_pos = [-1e18, -1e18, -1e18]
        max_nt_dot = 0.0
        min_face_n_dot = 1.0
        w_signs = set()

        for mname in self.material_order:
            pb = self.primitives[mname]
            if not pb.indices:
                continue
            n_v = len(pb.positions)
            total_verts += n_v
            for i in range(n_v):
                p = pb.positions[i]
                n = pb.normals[i]
                t = pb.tangents[i]
                uv = pb.uvs[i]
                c = pb.colors[i]
                for val in (*p, *n, *t, *uv, *c, pb.part_ids[i]):
                    if not math.isfinite(val):
                        raise ValueError(f"[{self.name}/{mname}] Non-finite vertex attribute detected!")
                for k in range(3):
                    min_pos[k] = min(min_pos[k], p[k])
                    max_pos[k] = max(max_pos[k], p[k])
                nl = vlen(n)
                tl = math.sqrt(t[0] * t[0] + t[1] * t[1] + t[2] * t[2])
                if abs(nl - 1.0) > 1e-4 or abs(tl - 1.0) > 1e-4:
                    raise ValueError(f"[{self.name}/{mname}] Non-unit normal/tangent: |N|={nl}, |T|={tl}")
                nt = abs(vdot(n, (t[0], t[1], t[2])))
                max_nt_dot = max(max_nt_dot, nt)
                if nt > 1e-4:
                    raise ValueError(f"[{self.name}/{mname}] Non-orthogonal tangent: |N.T|={nt}")
                w_signs.add(t[3])

            for ti in range(0, len(pb.indices), 3):
                i0, i1, i2 = pb.indices[ti], pb.indices[ti + 1], pb.indices[ti + 2]
                p0, p1, p2 = pb.positions[i0], pb.positions[i1], pb.positions[i2]
                fc = vcross(vsub(p1, p0), vsub(p2, p0))
                fl = vlen(fc)
                if fl < 1e-10:
                    raise ValueError(f"[{self.name}/{mname}] Degenerate triangle detected!")
                fn = vmul(fc, 1.0 / fl)
                for vi in (i0, i1, i2):
                    d = vdot(fn, pb.normals[vi])
                    min_face_n_dot = min(min_face_n_dot, d)
                    if d < 0.25:
                        raise ValueError(f"[{self.name}/{mname}] Winding/normal mismatch dot={d:.4f}")
                total_tris += 1

        return {
            "vertices": total_verts,
            "triangles": total_tris,
            "aabb_min": [round(x, 4) for x in min_pos],
            "aabb_max": [round(x, 4) for x in max_pos],
            "finite_all": True,
            "max_abs_n_dot_t": round(max_nt_dot, 6),
            "min_face_normal_agreement": round(min_face_n_dot, 6),
            "tangent_w_values": sorted(list(w_signs)),
        }

    # --- Binary glTF 2.0 (.glb) Packing (Pure Python struct) ---
    def to_glb_bytes(self, extras: Optional[Dict] = None) -> Tuple[bytes, Dict]:
        audit = self.verify_geometry()

        bin_chunks = bytearray()
        buffer_views: List[Dict] = []
        accessors: List[Dict] = []
        images: List[Dict] = []
        textures: List[Dict] = []
        samplers: List[Dict] = [{
            "magFilter": 9729,   # LINEAR
            "minFilter": 9987,   # LINEAR_MIPMAP_LINEAR
            "wrapS": 10497,      # REPEAT
            "wrapT": 10497,      # REPEAT
        }]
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

        def pack_float_tuples(rows: Sequence[Sequence[float]], comps: int, acc_type: str, include_minmax: bool = False) -> int:
            count = len(rows)
            fmt = "<" + ("f" * comps)
            raw = bytearray(count * comps * 4)
            offset = 0
            pack_into = struct.pack_into
            for row in rows:
                pack_into(fmt, raw, offset, *row)
                offset += comps * 4
            bv_idx = push_bv(bytes(raw), target=34962)
            acc: Dict = {
                "bufferView": bv_idx,
                "componentType": 5126,
                "count": count,
                "type": acc_type,
            }
            if include_minmax and count > 0:
                mins = [min(r[c] for r in rows) for c in range(comps)]
                maxs = [max(r[c] for r in rows) for c in range(comps)]
                acc["min"] = [float(x) for x in mins]
                acc["max"] = [float(x) for x in maxs]
            idx = len(accessors)
            accessors.append(acc)
            return idx

        def pack_float_scalars(vals: Sequence[float], include_minmax: bool = False) -> int:
            count = len(vals)
            raw = struct.pack("<" + ("f" * count), *vals)
            bv_idx = push_bv(raw, target=34962)
            acc: Dict = {
                "bufferView": bv_idx,
                "componentType": 5126,
                "count": count,
                "type": "SCALAR",
            }
            if include_minmax and count > 0:
                acc["min"] = [float(min(vals))]
                acc["max"] = [float(max(vals))]
            idx = len(accessors)
            accessors.append(acc)
            return idx

        def pack_indices(indices: Sequence[int]) -> int:
            count = len(indices)
            max_idx = max(indices)
            if max_idx < 65535:
                raw = struct.pack("<" + ("H" * count), *indices)
                comp_type = 5123
            else:
                raw = struct.pack("<" + ("I" * count), *indices)
                comp_type = 5125
            bv_idx = push_bv(raw, target=34963)
            acc: Dict = {
                "bufferView": bv_idx,
                "componentType": comp_type,
                "count": count,
                "type": "SCALAR",
                "min": [int(min(indices))],
                "max": [int(max_idx)],
            }
            idx = len(accessors)
            accessors.append(acc)
            return idx

        path_to_tex_idx: Dict[Path, int] = {}

        def add_image_tex(png_path: Optional[Path]) -> Optional[int]:
            if png_path is None:
                return None
            p = png_path.resolve()
            if p in path_to_tex_idx:
                return path_to_tex_idx[p]
            raw = p.read_bytes()
            bv_idx = push_bv(raw, target=None)
            img_idx = len(images)
            images.append({"bufferView": bv_idx, "mimeType": "image/png", "name": p.stem})
            tex_idx = len(textures)
            textures.append({"sampler": 0, "source": img_idx, "name": p.stem})
            path_to_tex_idx[p] = tex_idx
            return tex_idx

        active_mat_indices: Dict[str, int] = {}
        for mname in self.material_order:
            pb = self.primitives[mname]
            if not pb.indices:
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

            active_mat_indices[mname] = len(gltf_materials)
            gltf_materials.append(gmat)

        for mname in self.material_order:
            if mname not in active_mat_indices:
                continue
            pb = self.primitives[mname]
            pos_acc = pack_float_tuples(pb.positions, 3, "VEC3", include_minmax=True)
            nrm_acc = pack_float_tuples(pb.normals, 3, "VEC3")
            tan_acc = pack_float_tuples(pb.tangents, 4, "VEC4")
            uv_acc = pack_float_tuples(pb.uvs, 2, "VEC2", include_minmax=True)
            col_acc = pack_float_tuples(pb.colors, 4, "VEC4")
            pid_acc = pack_float_scalars(pb.part_ids, include_minmax=True)
            idx_acc = pack_indices(pb.indices)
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

        align4()
        gltf: Dict = {
            "asset": {
                "version": "2.0",
                "generator": "Starfire H4 (T8) Pure-Python Procedural glTF 2.0 Exporter",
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
        if images:
            gltf["samplers"] = samplers
            gltf["images"] = images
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
            "prototype_id": self.name,
            "bytes": len(glb),
            "vertices": audit["vertices"],
            "triangles": audit["triangles"],
            "primitives": len(gltf_primitives),
            "materials": [m["name"] for m in gltf_materials],
            "embedded_images": len(images),
            "aabb_min": audit["aabb_min"],
            "aabb_max": audit["aabb_max"],
            "sha256": sha256_bytes(glb),
            "geometry_checks": {
                "finite_all": audit["finite_all"],
                "max_abs_n_dot_t": audit["max_abs_n_dot_t"],
                "min_face_normal_agreement": audit["min_face_normal_agreement"],
                "tangent_w_values": audit["tangent_w_values"],
            },
        }
        return glb, stats


# =============================================================================
# 4. Sculptural Prototype Builders (Exact Metric & Clearance Contracts)
# =============================================================================
def build_tether_core() -> ElevatorGlbAsset:
    """
    Continuous carbon-nanotube primary tether ribbon:
    |x| <= 0.65 m, |z| <= 0.18 m, y in [-900.0, +900.0] m.
    Chamfered hexagonal/beveled ribbon profile subdivided densely in the visible zone.
    """
    asset = ElevatorGlbAsset("tether_core", part_id=1)

    # 8-point beveled ribbon loop in XZ (CCW from +Y), exact bounds x in [-0.65,0.65], z in [-0.18,0.18]
    loop = ElevatorGlbAsset.chamfer_rect_xz_ccw(0.0, 0.0, 0.65, 0.18, 0.055)
    # Dense vertical subdivisions in [-120, +160] for shadow & F3 precision, coarse far out
    y_stops = [-900.0, -500.0, -240.0, -140.0]
    y_stops.extend([-120.0 + 10.0 * k for k in range(29)])  # -120 .. +160
    y_stops.extend([260.0, 500.0, 900.0])

    slices = [(y, loop) for y in y_stops]
    asset.add_lofted_xz_prism("mat_tether", slices, cap_bottom=True, cap_top=True, uv_scale=0.35)

    # Twin flush brushed-graphite tension edge-beads strictly inside [-0.65, 0.65] x [-0.18, 0.18]
    for sx in (-1.0, 1.0):
        x0, x1 = (0.52, 0.648) if sx > 0 else (-0.648, -0.52)
        asset.add_aabb_box("mat_graphite", x0, x1, -160.0, 200.0, -0.14, 0.14, uv_scale=0.22, col=(0.88, 0.90, 0.94, 1.0))

    # Strict metric assertion
    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-0.65)) < 1e-4 and abs(audit["aabb_max"][0] - 0.65) < 1e-4
    assert abs(audit["aabb_min"][1] - (-900.0)) < 1e-4 and abs(audit["aabb_max"][1] - 900.0) < 1e-4
    assert abs(audit["aabb_min"][2] - (-0.18)) < 1e-4 and abs(audit["aabb_max"][2] - 0.18) < 1e-4
    return asset


def build_standard_segment_core() -> ElevatorGlbAsset:
    """
    Repeatable standard guide segment core (y_local in [0.0, 48.0] m):
      - 4 chamfered dark-graphite corner columns centered at (±7.40, ±7.40)
      - Open front (+Z) & rear (-Z) viewing windows between columns
      - 3-bay side X-truss braces on ±X faces with octagonal gusset hubs
      - Precision dual guide rails |x| in [3.80, 4.75], |z| <= 0.85
        (exact rolling working face |x|=3.800, exact braking cheeks |z|=0.850)
      - Rail tie-beams strictly outside |x| >= 4.75
      - Top & bottom socket collar rings + 4 cladding mounting brackets (|x| in [7.40, 8.35])
    """
    asset = ElevatorGlbAsset("standard_segment_core", part_id=2)
    L = 48.0
    col_pos = 7.40
    col_hw = 0.60

    # 1. Four chamfered corner columns (y in [0.0, 48.0])
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            cx = sx * col_pos
            cz = sz * col_pos
            # Continuous column shaft (4 sub-sections for crisp lighting & joint collars)
            loop_col = ElevatorGlbAsset.chamfer_rect_xz_ccw(cx, cz, col_hw, col_hw, 0.18)
            asset.add_lofted_xz_prism(
                "mat_graphite",
                [(0.0, loop_col), (12.0, loop_col), (24.0, loop_col), (36.0, loop_col), (L, loop_col)],
                cap_bottom=True, cap_top=True, uv_scale=0.14,
            )
            # Bolted structural node collars at bay junctions (strictly around columns, clear of bore)
            for y_node in (3.4, 17.2, 30.8, 44.6):
                asset.add_chamfered_box(
                    "mat_graphite",
                    cx - 0.72, cx + 0.72, y_node - 0.55, y_node + 0.55, cz - 0.72, cz + 0.72,
                    ch_xz=0.18, ch_y=0.14, uv_scale=0.20, col=(0.92, 0.94, 0.96, 1.0),
                )

    # 2. Top & bottom socket collar frames (y in [0.0, 1.30] and [46.70, 48.0])
    #    Completely outside bore (|x|, |z| in [6.80, 8.05] > 6.20), hidden inside coupling_ring when joined,
    #    and forms a clean sculptural architectural end-frame at free segment ends!
    for y0, y1 in ((0.0, 1.30), (L - 1.30, L)):
        # Front/back socket girders (along X at z = ±7.40)
        for sz in (-1.0, 1.0):
            cz = sz * col_pos
            asset.add_chamfered_box(
                "mat_graphite",
                -col_pos + col_hw, col_pos - col_hw, y0, y1, cz - 0.52, cz + 0.52,
                ch_xz=0.12, ch_y=0.12, uv_scale=0.14,
            )
        # Side socket girders (along Z at x = ±7.40)
        for sx in (-1.0, 1.0):
            cx = sx * col_pos
            asset.add_chamfered_box(
                "mat_graphite",
                cx - 0.52, cx + 0.52, y0, y1, -col_pos + col_hw, col_pos - col_hw,
                ch_xz=0.12, ch_y=0.12, uv_scale=0.14,
            )
        # Sculptural bone-white ceramic end-corner cap trim blocks (strictly inside y in [0.05, 3.1] & [44.9, 47.95])
        yc0, yc1 = (0.05, 3.15) if y0 < 1.0 else (L - 3.15, L - 0.05)
        for sx in (-1.0, 1.0):
            x_in, x_out = (7.45, 8.30) if sx > 0 else (-8.30, -7.45)
            asset.add_chamfered_box(
                "mat_ceramic",
                x_in, x_out, yc0, yc1, -6.2, 6.2,
                ch_xz=0.22, ch_y=0.28, uv_scale=0.11,
            )

    # 3. Side X-Truss Braces on +X and -X faces (3 crisp bays: [3.4,17.2], [17.2,30.8], [30.8,44.6])
    #    Front (+Z) & Back (-Z) remain WIDE OPEN viewing bays!
    bay_ys = (3.4, 17.2, 30.8, 44.6)
    for sx in (-1.0, 1.0):
        cx = sx * col_pos
        # Horizontal side girders at each bay node
        for yb in bay_ys:
            asset.add_chamfered_box(
                "mat_graphite",
                cx - 0.44, cx + 0.44, yb - 0.42, yb + 0.42, -col_pos + 0.45, col_pos - 0.45,
                ch_xz=0.10, ch_y=0.10, uv_scale=0.16,
            )
        # X-diagonal struts + bolted center gusset plate in each bay (matches roller detail concept!)
        for bi in range(len(bay_ys) - 1):
            ya, yb = bay_ys[bi], bay_ys[bi + 1]
            ym = 0.5 * (ya + yb)
            p_bl = (cx, ya + 0.25, -col_pos + 0.45)
            p_br = (cx, ya + 0.25, col_pos - 0.45)
            p_tl = (cx, yb - 0.25, -col_pos + 0.45)
            p_tr = (cx, yb - 0.25, col_pos - 0.45)
            asset.add_strut("mat_graphite", p_bl, p_tr, half_w=0.32, half_t=0.34, up_hint=EX, uv_scale=0.16)
            asset.add_strut("mat_graphite", p_br, p_tl, half_w=0.32, half_t=0.34, up_hint=EX, uv_scale=0.16)
            # Central bolted X-hub gusset plate
            asset.add_chamfered_box(
                "mat_graphite",
                cx - 0.46, cx + 0.46, ym - 0.92, ym + 0.92, -0.92, 0.92,
                ch_xz=0.14, ch_y=0.22, uv_scale=0.24, col=(1.06, 1.06, 1.08, 1.0),
            )

    # 4. Precision Dual Guide Rails: |x| in [3.800, 4.750], |z| <= 0.850, y in [0.0, 48.0]
    #    - Working rolling face: EXACT flat vertical plane at |x| = 3.800 (z in [-0.77, +0.77])
    #    - Braking cheeks: EXACT flat vertical planes at |z| = 0.850 (|x| in [3.88, 4.67])
    #    - Slight 0.08m corner chamfers at the 4 outer rail corners so specular catches gleam up close!
    rail_y_steps = [4.0 * k for k in range(13)]  # 0, 4, 8, ..., 48 exact
    for sx in (-1.0, 1.0):
        # Cross-section loop centered at x = sx * 4.275, hx = 0.475 -> [3.800, 4.750], hz = 0.850 -> [-0.850, 0.850]
        rcx = sx * 4.275
        loop_rail = ElevatorGlbAsset.chamfer_rect_xz_ccw(rcx, 0.0, 0.475, 0.850, 0.065)
        asset.add_lofted_xz_prism(
            "mat_graphite",
            [(y, loop_rail) for y in rail_y_steps],
            cap_bottom=True, cap_top=True, uv_scale=0.22, col=(1.08, 1.10, 1.14, 1.0),
        )
        # Machined wear-track inlay strip recessed flush on the working face (strictly at |x| in [3.800, 3.84])
        # Actually rail itself is already exact |x|=3.800; add subtle back reinforcement spine strictly inside [4.70, 4.75]
        # (never protruding past 3.800 or 4.750 or 0.850!)

    # 5. Rail Tie-Beams strictly outside |x| >= 4.750 (connecting back of rails to side truss girders!)
    #    Placed at y = 5.0, 17.2, 30.8, 43.0 (clear of coupling ring saddles y in [-2.6, +2.6] & [45.4, 50.6]!)
    for sx in (-1.0, 1.0):
        x_rail_back = sx * 4.750
        x_truss = sx * (col_pos - 0.35)
        x_min, x_max = (x_rail_back, x_truss) if sx > 0 else (x_truss, x_rail_back)
        for yt in (5.0, 17.2, 30.8, 43.0):
            # Central tie beam
            asset.add_chamfered_box(
                "mat_graphite",
                x_min, x_max, yt - 0.38, yt + 0.38, -0.45, 0.45,
                ch_xz=0.08, ch_y=0.08, uv_scale=0.18,
            )
            # Twin splayed Y-brace struts from rail back (|x|=4.75, z=±0.35) to side girder (|x|=7.05, z=±3.8)
            for sz in (-1.0, 1.0):
                p0 = (sx * 4.92, yt, sz * 0.32)
                p1 = (sx * 7.15, yt, sz * 3.85)
                asset.add_strut("mat_graphite", p0, p1, half_w=0.22, half_t=0.26, up_hint=EY, uv_scale=0.18)

    # 6. Cladding Mounting Brackets (4 sockets per segment at |x| = 8.35, y = 13.0 & 35.0)
    for sx in (-1.0, 1.0):
        x0, x1 = (7.40, 8.35) if sx > 0 else (-8.35, -7.40)
        for ys in (13.0, 35.0):
            for sz in (-1.0, 1.0):
                zc = sz * 3.40
                asset.add_chamfered_box(
                    "mat_graphite",
                    x0, x1, ys - 1.10, ys + 1.10, zc - 0.65, zc + 0.65,
                    ch_xz=0.10, ch_y=0.14, uv_scale=0.22,
                )

    # Strict metric assertions
    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][1] - 0.0) < 1e-4 and abs(audit["aabb_max"][1] - 48.0) < 1e-4
    assert abs(audit["aabb_min"][0] - (-8.35)) < 1e-3 and abs(audit["aabb_max"][0] - 8.35) < 1e-3
    # Verify central climber corridor (|x| < 3.799 and |z| < 6.20) has ZERO vertices!
    for pb in asset.primitives.values():
        for x, y, z in pb.positions:
            if abs(x) < 3.799 and abs(z) < 6.20:
                raise AssertionError(f"Segment core intrudes climber corridor at ({x:.3f}, {y:.3f}, {z:.3f})!")
    return asset


def build_cladding_bone_ceramic_v1() -> ElevatorGlbAsset:
    """
    Default swappable side cladding: broad chamfered warm bone-white ceramic armor slabs
    on |x| in [8.35, 9.75], y_local in [4.2, 43.8], z in [-5.8, +5.8].
    """
    asset = ElevatorGlbAsset("cladding_bone_ceramic_v1", part_id=3)

    for sx in (-1.0, 1.0):
        # Inner dark-graphite recessed mounting frame (|x| in [8.35, 8.88])
        gx0, gx1 = (8.35, 8.88) if sx > 0 else (-8.88, -8.35)
        asset.add_chamfered_box(
            "mat_graphite",
            gx0, gx1, 4.4, 43.6, -5.55, 5.55,
            ch_xz=0.14, ch_y=0.24, uv_scale=0.12, col=(0.86, 0.88, 0.92, 1.0),
        )
        # 3 heroic modular chamfered bone-white ceramic armor slabs (with crisp expansion gaps!)
        slab_ranges = ((4.2, 16.9), (17.5, 30.5), (31.1, 43.8))
        cx0, cx1 = (8.72, 9.75) if sx > 0 else (-9.75, -8.72)
        for ya, yb in slab_ranges:
            asset.add_chamfered_box(
                "mat_ceramic",
                cx0, cx1, ya, yb, -5.80, 5.80,
                ch_xz=0.34, ch_y=0.36, uv_scale=0.075,
            )
            # Subtle recessed graphite clamp tabs on ±Z edges of each slab
            tx0, tx1 = (8.60, 9.52) if sx > 0 else (-9.52, -8.60)
            ym = 0.5 * (ya + yb)
            for sz in (-1.0, 1.0):
                z0, z1 = (5.25, 5.80) if sz > 0 else (-5.80, -5.25)
                asset.add_chamfered_box(
                    "mat_graphite",
                    tx0, tx1, ym - 0.85, ym + 0.85, z0, z1,
                    ch_xz=0.08, ch_y=0.12, uv_scale=0.22,
                )

    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-9.75)) < 1e-4 and abs(audit["aabb_max"][0] - 9.75) < 1e-4
    assert abs(audit["aabb_min"][1] - 4.20) < 1e-4 and abs(audit["aabb_max"][1] - 43.80) < 1e-4
    assert abs(audit["aabb_min"][2] - (-5.80)) < 1e-4 and abs(audit["aabb_max"][2] - 5.80) < 1e-4
    for pb in asset.primitives.values():
        for x, y, z in pb.positions:
            assert abs(x) >= 8.35 - 1e-4, f"Cladding vertex intrudes inside |x|=8.35: {x}"
    return asset


def build_cladding_ochre_service_v1() -> ElevatorGlbAsset:
    """
    Change-2 swappable maintenance cladding (same 4 sockets & footprint):
    |x| in [8.35, 9.95], y_local in [4.2, 43.8], z in [-5.8, +5.8].
    Bold ochre-gold insulated maintenance panels with dark graphite protective louver ribs,
    central recessed telemetry/sensor service bay, and warm amber maintenance beacons.
    """
    asset = ElevatorGlbAsset("cladding_ochre_service_v1", part_id=4)

    for sx in (-1.0, 1.0):
        # Structural dark-graphite sub-chassis backing (|x| in [8.35, 8.95])
        gx0, gx1 = (8.35, 8.95) if sx > 0 else (-8.95, -8.35)
        asset.add_chamfered_box(
            "mat_graphite",
            gx0, gx1, 4.3, 43.7, -5.65, 5.65,
            ch_xz=0.14, ch_y=0.24, uv_scale=0.12, col=(0.82, 0.85, 0.90, 1.0),
        )
        # Upper & Lower bold chamfered ochre-gold thermal cowls (|x| in [8.78, 9.76])
        ox0, ox1 = (8.78, 9.76) if sx > 0 else (-9.76, -8.78)
        for ya, yb in ((4.2, 16.6), (31.4, 43.8)):
            asset.add_chamfered_box(
                "mat_ochre",
                ox0, ox1, ya, yb, -5.80, 5.80,
                ch_xz=0.34, ch_y=0.36, uv_scale=0.085,
            )
            # Proud dark-graphite protective armor louver ribs reaching exact |x| = 9.95
            rx0, rx1 = (9.56, 9.95) if sx > 0 else (-9.95, -9.56)
            for k in range(3):
                yr = ya + 2.6 + k * 3.6
                asset.add_chamfered_box(
                    "mat_graphite",
                    rx0, rx1, yr - 0.42, yr + 0.42, -5.05, 5.05,
                    ch_xz=0.08, ch_y=0.10, uv_scale=0.22,
                )

        # Central recessed sensor & service bay (y in [17.0, 31.0]):
        # Heavy ochre-gold surround frame around recessed dark graphite sensor cavity
        # Left & right vertical ochre coaming walls (z in [-5.80, -4.15] & [+4.15, +5.80])
        for sz in (-1.0, 1.0):
            z0, z1 = (4.15, 5.80) if sz > 0 else (-5.80, -4.15)
            asset.add_chamfered_box(
                "mat_ochre",
                ox0, ox1, 17.0, 31.0, z0, z1,
                ch_xz=0.22, ch_y=0.22, uv_scale=0.09,
            )
        # Top & bottom ochre coaming cross-bars framing the recessed bay
        for ya, yb in ((17.0, 18.6), (29.4, 31.0)):
            asset.add_chamfered_box(
                "mat_ochre",
                ox0, ox1, ya, yb, -4.35, 4.35,
                ch_xz=0.18, ch_y=0.18, uv_scale=0.10,
            )
        # Recessed dark-graphite radiator louver slats & sensor optic dome inside the bay
        lx0, lx1 = (8.90, 9.48) if sx > 0 else (-9.48, -8.90)
        for k in range(6):
            yl = 19.6 + k * 1.75
            asset.add_chamfered_box(
                "mat_graphite",
                lx0, lx1, yl - 0.30, yl + 0.30, -3.75, 3.75,
                ch_xz=0.06, ch_y=0.08, uv_scale=0.24, col=(0.94, 0.96, 1.0, 1.0),
            )
        # Vertical protective graphite guard-rails across the service bay reaching |x| = 9.92
        gx_bar0, gx_bar1 = (9.58, 9.92) if sx > 0 else (-9.92, -9.58)
        for sz in (-1.0, 1.0):
            zc = sz * 2.20
            asset.add_chamfered_box(
                "mat_graphite",
                gx_bar0, gx_bar1, 17.6, 30.4, zc - 0.22, zc + 0.22,
                ch_xz=0.06, ch_y=0.08, uv_scale=0.24,
            )

        # Warm amber maintenance beacons set in dark graphite housings at 4 corners of service bay
        bx0, bx1 = (9.62, 9.88) if sx > 0 else (-9.88, -9.62)
        for yb in (17.8, 30.2):
            for sz in (-1.0, 1.0):
                zc = sz * 4.95
                asset.add_aabb_box(
                    "mat_beacon",
                    bx0, bx1, yb - 0.42, yb + 0.42, zc - 0.42, zc + 0.42,
                    uv_rect=(0.0, 0.0, 1.0, 1.0),
                )

    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-9.95)) < 1e-4 and abs(audit["aabb_max"][0] - 9.95) < 1e-4
    assert abs(audit["aabb_min"][1] - 4.20) < 1e-4 and abs(audit["aabb_max"][1] - 43.80) < 1e-4
    assert abs(audit["aabb_min"][2] - (-5.80)) < 1e-4 and abs(audit["aabb_max"][2] - 5.80) < 1e-4
    for pb in asset.primitives.values():
        for x, y, z in pb.positions:
            assert abs(x) >= 8.35 - 1e-4, f"Ochre cladding vertex intrudes inside |x|=8.35: {x}"
    return asset


def build_coupling_ring_impl(
    name: str,
    r_outer: float,
    r_bore: float,
    include_saddles: bool,
    part_id: int,
) -> ElevatorGlbAsset:
    """
    Sculptural chamfered octagonal coupling ring (y in [-3.4, +3.4]):
      - TRUE 3D open octagonal inner bore (apothem = r_bore, zero bore-plug faces!)
      - Chamfered bone-white ceramic upper & lower outer armor blocks (apothem = r_outer)
      - Recessed dark-graphite equatorial expansion seam & deep octagonal inner bore liner
      - 8 vertical dark-graphite corner seam ribs + 8 warm amber equatorial transit beacons
      - 2 compact rail-anchor saddles strictly in |x| in [4.75, 6.20], |z| <= 1.05 (when formal)
    """
    asset = ElevatorGlbAsset(name, part_id=part_id)
    h = 3.40
    ch = 0.48
    seam_y = 0.46
    seam_recess = 0.45

    # Closed CCW (apothem_r, y, mat_name, col) profile around the hollow octagonal bore!
    # Every vertex has r >= r_bore strictly!
    r_in = r_bore
    r_in_lip = r_bore + 0.42
    r_out = r_outer - 0.14
    r_out_seam = r_outer - seam_recess
    r_out_ch = r_out - ch
    c_cer = (1.0, 1.0, 1.0, 1.0)
    c_grp = (0.94, 0.96, 1.0, 1.0)
    c_bore = (0.76, 0.80, 0.86, 1.0)  # Deepened graphite bore cavity for H3-inspired contrast!

    profile = [
        # Bottom inner lip -> bottom outer chamfer -> outer lower face
        (r_in_lip, -h, "mat_ceramic", c_cer),
        (r_out_ch, -h, "mat_ceramic", c_cer),
        (r_out, -h + ch, "mat_ceramic", c_cer),
        (r_out, -seam_y, "mat_graphite", c_grp),
        # Recessed equatorial graphite seam channel
        (r_out_seam, -seam_y, "mat_graphite", c_grp),
        (r_out_seam, seam_y, "mat_graphite", c_grp),
        (r_out, seam_y, "mat_ceramic", c_cer),
        # Outer upper face -> top outer chamfer -> top flat
        (r_out, h - ch, "mat_ceramic", c_cer),
        (r_out_ch, h, "mat_ceramic", c_cer),
        (r_in_lip, h, "mat_graphite", c_bore),
        # Inner bore chamfered dark-graphite liner (strictly r >= r_bore everywhere!)
        (r_in, h - 0.42, "mat_graphite", c_bore),
        (r_in, 1.20, "mat_graphite", c_bore),
        (r_in + 0.22, 0.95, "mat_graphite", c_bore),
        (r_in + 0.22, -0.95, "mat_graphite", c_bore),
        (r_in, -1.20, "mat_graphite", c_bore),
        (r_in, -h + 0.42, "mat_graphite", c_bore),
    ]
    asset.add_hollow_octagonal_ring(profile, uv_scale=0.075)

    # 8 Stepped ceramic outer armor blocks (flush at exact r_outer=12.40 m),
    # 8 equatorial dark-graphite clamp latches, and 8 warm amber transit beacons
    for k in range(8):
        ang = k * (math.pi / 4.0)
        # Outward face normal in XZ (matching x=cos, z=-sin convention)
        nx, nz = math.cos(ang), -math.sin(ang)
        ez_f = (nx, 0.0, nz)
        ex_f = (-nz, 0.0, nx)  # right along face tangent
        ey_f = EY
        # Upper & lower proud ceramic armor slabs reaching exact apothem = r_outer (12.400 m)
        # Leaving clean recessed vertical expansion channels at all 8 octagonal corners!
        r_plate = r_outer - 0.07
        for sy in (-1.0, 1.0):
            yc = sy * (0.5 * (seam_y + (h - ch)))
            hy_p = 0.5 * ((h - ch) - seam_y) - 0.04
            asset.add_box(
                "mat_ceramic",
                (nx * r_plate, yc, nz * r_plate),
                ex_f, ey_f, ez_f,
                hx=4.35, hy=hy_p, hz=0.07, uv_scale=0.08, col=c_cer,
            )
        # Dark graphite recessed bezel box inside equatorial groove (apothem 11.95..12.27)
        r_mid = r_out_seam + 0.16
        asset.add_box(
            "mat_graphite",
            (nx * r_mid, 0.0, nz * r_mid),
            ex_f, ey_f, ez_f,
            hx=0.86, hy=0.38, hz=0.16, uv_scale=0.25, col=c_grp,
        )
        # Glowing warm amber transit beacon lens (apothem 12.22..12.34, strictly <= 12.40)
        r_lens = r_out_seam + 0.33
        asset.add_box(
            "mat_beacon",
            (nx * r_lens, 0.0, nz * r_lens),
            ex_f, ey_f, ez_f,
            hx=0.64, hy=0.24, hz=0.06, uv_rect=(0.0, 0.0, 1.0, 1.0),
        )
        # Twin dark-graphite structural joint clamps flanking each face in the equatorial groove
        for sx_c in (-1.0, 1.0):
            cx_j = nx * (r_outer - 0.18) + ex_f[0] * (sx_c * 3.80)
            cz_j = nz * (r_outer - 0.18) + ex_f[2] * (sx_c * 3.80)
            asset.add_box(
                "mat_graphite",
                (cx_j, 0.0, cz_j),
                ex_f, ey_f, ez_f,
                hx=0.28, hy=0.44, hz=0.12, uv_scale=0.24, col=c_grp,
            )

    # 2 Compact Rail-Anchor Saddles strictly inside |x| in [4.75, 6.20], |z| <= 1.05, y in [-2.60, +2.60]
    if include_saddles:
        for sx in (-1.0, 1.0):
            # Main clamping saddle block flush-mating rail back (|x|=4.75) to bore inner face (|x|=6.20)
            x0, x1 = (4.75, r_bore + 0.05) if sx > 0 else (-(r_bore + 0.05), -4.75)
            asset.add_chamfered_box(
                "mat_graphite",
                x0, x1, -2.55, 2.55, -1.05, 1.05,
                ch_xz=0.14, ch_y=0.24, uv_scale=0.22, col=(0.95, 0.98, 1.0, 1.0),
            )
            # Upper & lower machined saddle clamp flanges (strictly inside [4.75, 6.20] x [-1.05, 1.05])
            fx0, fx1 = (4.76, 6.18) if sx > 0 else (-6.18, -4.76)
            for ys in (-1.75, 1.75):
                asset.add_chamfered_box(
                    "mat_graphite",
                    fx0, fx1, ys - 0.36, ys + 0.36, -1.05, 1.05,
                    ch_xz=0.08, ch_y=0.08, uv_scale=0.26, col=(1.08, 1.10, 1.14, 1.0),
                )

    # Strict open-bore & AABB assertions
    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-r_outer)) < 1e-3 and abs(audit["aabb_max"][0] - r_outer) < 1e-3
    assert abs(audit["aabb_min"][1] - (-h)) < 1e-4 and abs(audit["aabb_max"][1] - h) < 1e-4
    assert abs(audit["aabb_min"][2] - (-r_outer)) < 1e-3 and abs(audit["aabb_max"][2] - r_outer) < 1e-3

    inv_sqrt2 = 1.0 / math.sqrt(2.0)
    for pb in asset.primitives.values():
        for x, y, z in pb.positions:
            oct_apothem = max(abs(x), abs(z), (abs(x) + abs(z)) * inv_sqrt2)
            in_saddle = include_saddles and (4.75 - 1e-4 <= abs(x) <= r_bore + 0.06) and (abs(z) <= 1.05 + 1e-4)
            if not in_saddle:
                assert oct_apothem >= r_bore - 1e-3, (
                    f"[{name}] Bore intrusion vertex ({x:.3f},{y:.3f},{z:.3f}) apothem={oct_apothem:.4f} < {r_bore}"
                )
        # Ensure ZERO triangles span across the bore opening!
        for ti in range(0, len(pb.indices), 3):
            p0, p1, p2 = pb.positions[pb.indices[ti]], pb.positions[pb.indices[ti + 1]], pb.positions[pb.indices[ti + 2]]
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cz = (p0[2] + p1[2] + p2[2]) / 3.0
            c_apo = max(abs(cx), abs(cz), (abs(cx) + abs(cz)) * inv_sqrt2)
            in_saddle_c = include_saddles and (4.75 - 1e-4 <= abs(cx) <= r_bore + 0.06) and (abs(cz) <= 1.05 + 1e-4)
            if not in_saddle_c:
                assert c_apo >= r_bore - 1e-3, f"[{name}] Triangle centroid crosses bore at ({cx:.3f},{cz:.3f})"

    return asset


def build_coupling_ring() -> ElevatorGlbAsset:
    return build_coupling_ring_impl("coupling_ring", r_outer=12.40, r_bore=6.20, include_saddles=True, part_id=5)


def build_ce_coupling_ring_shrunk_bore() -> ElevatorGlbAsset:
    return build_coupling_ring_impl("ce_coupling_ring_shrunk_bore", r_outer=12.40, r_bore=3.60, include_saddles=False, part_id=91)


def build_climber_body() -> ElevatorGlbAsset:
    """
    Split-core orbital freight climber (y_local in [-7.0, +7.0]):
      - TRUE open central tether slot: |x| <= 1.05, |z| <= 0.75 (zero intrusions!)
      - Front (+Z) & aft (-Z) chamfered bone-white ceramic bridge pods: |z| in [0.75, 2.75], |x| <= 3.10
      - Bold vertical ochre-gold dorsal tracking stripe on +Z and -Z faces
      - Dark graphite side drive sponsons: |x| in [1.05, 3.10], |z| <= 2.15
      - 4 forked bogie yokes straddling the roller wheels (z in [-0.72,-0.44] & [0.44,0.72]),
        strictly |x| <= 3.45 (exact 0.350 m clearance to rail working face 3.800 m!)
      - 4 compact brake actuator bosses at y = ±1.60, strictly |x| <= 3.45
      - Warm amber shoulder & side signal beacons
    """
    asset = ElevatorGlbAsset("climber_body", part_id=6)

    # 1. Front (+Z) & Aft (-Z) Chamfered Bone-White Ceramic Bridge Pods
    #    Sculpted loft along Y from -7.0 to +7.0 with tapered armored noses!
    for sz in (-1.0, 1.0):
        # Z spans [0.75, 2.66] (leaving [2.66, 2.75] for proud ochre dorsal stripe!)
        def pod_loop(hx: float, z_outer: float, ch: float) -> List[Vec2]:
            z_lo, z_hi = (0.75, z_outer) if sz > 0 else (-z_outer, -0.75)
            cz = 0.5 * (z_lo + z_hi)
            hz = 0.5 * (z_hi - z_lo)
            return ElevatorGlbAsset.chamfer_rect_xz_ccw(0.0, cz, hx, hz, ch)

        pod_slices = [
            (-7.00, pod_loop(2.25, 1.92, 0.32)),
            (-5.40, pod_loop(2.96, 2.58, 0.42)),
            (-4.20, pod_loop(3.08, 2.66, 0.44)),
            (4.20,  pod_loop(3.08, 2.66, 0.44)),
            (5.40,  pod_loop(2.96, 2.58, 0.42)),
            (7.00,  pod_loop(2.25, 1.92, 0.32)),
        ]
        asset.add_lofted_xz_prism("mat_ceramic", pod_slices, cap_bottom=True, cap_top=True, uv_scale=0.14)

        # Recessed dark-graphite transverse structural collar ribs across ceramic pods
        for yr in (-2.55, 2.55):
            z0, z1 = (2.48, 2.70) if sz > 0 else (-2.70, -2.48)
            asset.add_chamfered_box(
                "mat_graphite",
                -2.65, 2.65, yr - 0.24, yr + 0.24, z0, z1,
                ch_xz=0.06, ch_y=0.06, uv_scale=0.25,
            )

        # Bold vertical ochre-gold dorsal tracking stripe on +Z and -Z faces (reaches exact |z|=2.75!)
        dz0, dz1 = (2.54, 2.75) if sz > 0 else (-2.75, -2.54)
        asset.add_chamfered_box(
            "mat_ochre",
            -0.88, 0.88, -5.15, 5.15, dz0, dz1,
            ch_xz=0.09, ch_y=0.26, uv_scale=0.16,
        )
        # Upper & lower ceramic nose grab-bumper frames (strictly inside |z|<=2.75, |y|<=7.0)
        nz0, nz1 = (1.65, 2.25) if sz > 0 else (-2.25, -1.65)
        for sy in (-1.0, 1.0):
            y0, y1 = (5.80, 6.85) if sy > 0 else (-6.85, -5.80)
            asset.add_chamfered_box(
                "mat_graphite",
                -1.35, 1.35, y0, y1, nz0, nz1,
                ch_xz=0.12, ch_y=0.14, uv_scale=0.24,
            )

        # Warm amber shoulder docking beacons on +Z and -Z faces
        bz0, bz1 = (2.52, 2.68) if sz > 0 else (-2.68, -2.52)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                xc = sx * 1.85
                yc = sy * 4.75
                asset.add_aabb_box(
                    "mat_beacon",
                    xc - 0.26, xc + 0.26, yc - 0.34, yc + 0.34, bz0, bz1,
                    uv_rect=(0.0, 0.0, 1.0, 1.0),
                )

    # 2. Dark Graphite Side Drive Sponsons (|x| in [1.05, 3.10], |z| <= 2.05, y in [-6.2, +6.2])
    #    Rigidly tie front & aft bridge pods around the open central tether slot!
    for sx in (-1.0, 1.0):
        x0, x1 = (1.05, 3.10) if sx > 0 else (-3.10, -1.05)
        asset.add_chamfered_box(
            "mat_graphite",
            x0, x1, -6.15, 6.15, -2.05, 2.05,
            ch_xz=0.24, ch_y=0.45, uv_scale=0.16, col=(0.90, 0.93, 0.98, 1.0),
        )
        # Inner tether-slot guide-collar chamfer lips (strictly at |x| in [1.05, 1.35], |z| in [0.75, 1.15])
        lx0, lx1 = (1.05, 1.38) if sx > 0 else (-1.38, -1.05)
        for sz in (-1.0, 1.0):
            lz0, lz1 = (0.75, 1.15) if sz > 0 else (-1.15, -0.75)
            asset.add_chamfered_box(
                "mat_graphite",
                lx0, lx1, -6.50, 6.50, lz0, lz1,
                ch_xz=0.06, ch_y=0.18, uv_scale=0.24, col=(0.74, 0.78, 0.84, 1.0),
            )
        # Side amber slit indicator lights (matching roller detail concept painting!)
        ix0, ix1 = (3.00, 3.12) if sx > 0 else (-3.12, -3.00)
        for sz in (-1.0, 1.0):
            zc = sz * 1.45
            asset.add_aabb_box(
                "mat_beacon",
                ix0, ix1, -0.35, 0.35, zc - 0.16, zc + 0.16,
                uv_rect=(0.0, 0.0, 1.0, 1.0),
            )

    # 3. Four Forked Bogie Yokes at (±3.10, ±4.20, 0) — STRICTLY |x| <= 3.45!
    #    Each yoke has twin clevis cheeks at z in [-0.72, -0.44] & [+0.44, +0.72] (0.08 m axial clearance
    #    around roller wheel z in [-0.36, +0.36]) + cylindrical axle shaft spanning z in [-0.76, +0.76]!
    for sx in (-1.0, 1.0):
        ax_x = sx * 3.10
        yx0, yx1 = (2.68, 3.45) if sx > 0 else (-3.45, -2.68)
        for sy in (-1.0, 1.0):
            ax_y = sy * 4.20
            # Twin forked clevis yoke arms straddling the roller wheel
            for sz in (-1.0, 1.0):
                z0, z1 = (0.44, 0.74) if sz > 0 else (-0.74, -0.44)
                asset.add_chamfered_box(
                    "mat_graphite",
                    yx0, yx1, ax_y - 0.54, ax_y + 0.54, z0, z1,
                    ch_xz=0.08, ch_y=0.16, uv_scale=0.30, col=(1.05, 1.08, 1.12, 1.0),
                )
            # Central wheel axle spindle & bolted bearing end-caps
            asset.add_cylinder_z(
                "mat_graphite",
                ax_x, ax_y, -0.78, 0.78, radius=0.22, segs=18, uv_scale=0.60, col=(1.12, 1.14, 1.18, 1.0),
            )

    # 4. Four Brake Caliper Actuator Bosses at y = ±1.60 — STRICTLY |x| <= 3.45!
    for sx in (-1.0, 1.0):
        bx0, bx1 = (2.88, 3.45) if sx > 0 else (-3.45, -2.88)
        for sy in (-1.0, 1.0):
            yc = sy * 1.60
            for sz in (-1.0, 1.0):
                z0, z1 = (1.08, 1.54) if sz > 0 else (-1.54, -1.08)
                asset.add_chamfered_box(
                    "mat_graphite",
                    bx0, bx1, yc - 0.62, yc + 0.62, z0, z1,
                    ch_xz=0.08, ch_y=0.12, uv_scale=0.28, col=(0.98, 1.00, 1.04, 1.0),
                )

    # Strict metric & tether-slot assertions!
    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-3.45)) < 1e-4 and abs(audit["aabb_max"][0] - 3.45) < 1e-4
    assert abs(audit["aabb_min"][1] - (-7.00)) < 1e-4 and abs(audit["aabb_max"][1] - 7.00) < 1e-4
    assert abs(audit["aabb_min"][2] - (-2.75)) < 1e-4 and abs(audit["aabb_max"][2] - 2.75) < 1e-4

    # Verify central tether slot (|x| < 1.05, |z| < 0.75) has ZERO vertex or triangle intrusions!
    for pb in asset.primitives.values():
        for x, y, z in pb.positions:
            assert abs(x) <= 3.45 + 1e-4, f"Climber body exceeds |x|=3.45: {x}"
            if abs(x) < 1.05 - 1e-4 and abs(z) < 0.75 - 1e-4:
                raise AssertionError(f"Climber body intrudes tether slot at ({x:.3f}, {y:.3f}, {z:.3f})!")
        for ti in range(0, len(pb.indices), 3):
            p0, p1, p2 = pb.positions[pb.indices[ti]], pb.positions[pb.indices[ti + 1]], pb.positions[pb.indices[ti + 2]]
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cz = (p0[2] + p1[2] + p2[2]) / 3.0
            if abs(cx) < 1.05 - 1e-4 and abs(cz) < 0.75 - 1e-4:
                raise AssertionError(f"Climber body triangle crosses tether slot at ({cx:.3f}, {cz:.3f})!")
    return asset


def build_climber_roller_wheel() -> ElevatorGlbAsset:
    """
    Precision 6-spoke guide roller wheel centered at (0,0,0), rotating around Z axis:
      - Exact outer radius R_wheel = 0.700 m, axial width z in [-0.36, +0.36]
      - Cylindrical brushed-graphite outer tire tread with crisp edge bevels
      - Deep recessed dark inner rim barrel (r_in = 0.54 m)
      - 6 high-contrast ochre-gold spokes + bright ceramic/amber index bar on spoke 0
        so rotation theta = ±s / 0.70 rad is unmistakable up close!
    """
    asset = ElevatorGlbAsset("climber_roller_wheel", part_id=7)
    R = 0.700
    hz = 0.360

    # 1. Outer Graphite Wheel Tire & Recessed Inner Rim (36 segments around Z)
    #    Closed CCW (r, z, smooth_flag) profile:
    rim_profile = [
        (0.54, -hz, False),
        (R - 0.04, -hz, False),
        (R, -hz + 0.04, True),
        (R, hz - 0.04, True),
        (R - 0.04, hz, False),
        (0.54, hz, False),
        (0.54, 0.24, True),
        (0.58, 0.20, True),
        (0.58, -0.20, True),
        (0.54, -0.24, True),
    ]
    asset.add_revolved_z("mat_graphite", 0.0, 0.0, rim_profile, segs=36, uv_scale=1.1, col=(1.08, 1.10, 1.14, 1.0))

    # 2. Central Machined Graphite Hub & Ochre-Gold Center Bearing Cap
    asset.add_cylinder_z("mat_graphite", 0.0, 0.0, -0.34, 0.34, radius=0.25, segs=24, uv_scale=1.2, col=(0.94, 0.96, 1.0, 1.0))
    asset.add_cylinder_z("mat_ochre", 0.0, 0.0, -0.36, 0.36, radius=0.18, segs=18, uv_scale=1.4)

    # 3. Six High-Contrast Ochre-Gold Radial Spokes (every 60 deg)
    for k in range(6):
        ang = k * (math.pi / 3.0)
        er = (math.cos(ang), math.sin(ang), 0.0)
        et = (-math.sin(ang), math.cos(ang), 0.0)
        center = vmul(er, 0.40)  # spans r in [0.22, 0.58]
        asset.add_box("mat_ochre", center, er, et, EZ, hx=0.18, hy=0.058, hz=0.23, uv_scale=1.4)
        # Raised chamfered spoke rib on both faces so spoke motion pops under oblique light
        asset.add_box("mat_ochre", vmul(er, 0.41), er, et, EZ, hx=0.15, hy=0.036, hz=0.29, uv_scale=1.5)

    # 4. High-Contrast Bright Ceramic + Amber Index Bar on Spoke 0 (angle = 0 deg)
    #    Makes 15-deg rotation steps & full revolutions unmistakably verifiable in cam_roller_macro!
    asset.add_box("mat_ceramic", (0.41, 0.0, 0.0), EX, EY, EZ, hx=0.145, hy=0.068, hz=0.335, uv_scale=1.5)
    for sz in (-1.0, 1.0):
        z0, z1 = (0.31, 0.355) if sz > 0 else (-0.355, -0.31)
        asset.add_aabb_box("mat_beacon", 0.33, 0.51, -0.045, 0.045, z0, z1, uv_rect=(0.0, 0.0, 1.0, 1.0))

    # Strict metric assertions
    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-R)) < 1e-4 and abs(audit["aabb_max"][0] - R) < 1e-4
    assert abs(audit["aabb_min"][1] - (-R)) < 1e-4 and abs(audit["aabb_max"][1] - R) < 1e-4
    assert abs(audit["aabb_min"][2] - (-hz)) < 1e-4 and abs(audit["aabb_max"][2] - hz) < 1e-4
    max_r = max(math.hypot(x, y) for pb in asset.primitives.values() for x, y, _ in pb.positions)
    assert abs(max_r - R) < 1e-4, f"Roller max radius {max_r:.5f} != {R}"
    return asset


def build_climber_brake_pad() -> ElevatorGlbAsset:
    """
    Brake caliper pad assembly centered in X/Y, friction face at exact z = 0.000 m:
      - Exact AABB: x in [-0.55, +0.55], y in [-0.95, +0.95], z in [0.00, +0.50]
      - When positioned at z = +(0.85 + gap) (or rotated 180 deg around Y at z = -(0.85 + gap)),
        the flat inner friction face sits at exact |z| = 0.850 + gap!
    """
    asset = ElevatorGlbAsset("climber_brake_pad", part_id=8)

    # 1. Inner Dark-Graphite Friction Pad Block (exact inner face at z = 0.000 m!)
    asset.add_aabb_box("mat_graphite", -0.49, 0.49, -0.89, 0.89, 0.00, 0.14, uv_scale=0.65, col=(0.76, 0.80, 0.86, 1.0))

    # 2. Chamfered Ochre-Gold Armored Caliper Housing (z in [0.14, 0.44], x in [-0.55, 0.55], y in [-0.95, 0.95])
    asset.add_chamfered_box(
        "mat_ochre",
        -0.55, 0.55, -0.95, 0.95, 0.14, 0.44,
        ch_xz=0.10, ch_y=0.14, uv_scale=0.55,
    )

    # 3. Dual Dark-Graphite Hydraulic Clamp Piston Housings (z in [0.36, 0.50])
    for sy in (-1.0, 1.0):
        asset.add_cylinder_z(
            "mat_graphite",
            0.0, sy * 0.42, 0.34, 0.50, radius=0.26, segs=18, uv_scale=1.0, col=(0.98, 1.00, 1.05, 1.0),
        )
    # Reinforced graphite bridge bar between pistons
    asset.add_chamfered_box("mat_graphite", -0.34, 0.34, -0.30, 0.30, 0.38, 0.48, ch_xz=0.05, ch_y=0.05, uv_scale=0.70)

    # 4. Warm Amber Brake-Status Indicator Strip on outer caliper crest (z in [0.45, 0.495])
    asset.add_aabb_box("mat_beacon", -0.22, 0.22, -0.14, 0.14, 0.455, 0.495, uv_rect=(0.0, 0.0, 1.0, 1.0))

    # Strict metric assertions
    audit = asset.verify_geometry()
    assert abs(audit["aabb_min"][0] - (-0.55)) < 1e-4 and abs(audit["aabb_max"][0] - 0.55) < 1e-4
    assert abs(audit["aabb_min"][1] - (-0.95)) < 1e-4 and abs(audit["aabb_max"][1] - 0.95) < 1e-4
    assert abs(audit["aabb_min"][2] - 0.00) < 1e-4 and abs(audit["aabb_max"][2] - 0.50) < 1e-4
    return asset


# =============================================================================
# 5. Instance Table & Prototypes Manifest Writers
# =============================================================================
def build_instance_table_baseline(spec: Dict) -> Dict:
    climber_start_y = spec["kinematics_and_operations"]["baseline_trip"]["start_y_m"]
    brake_open_gap = spec["geometry_contract"]["climber"]["brake_calipers"]["open_gap_m"]
    rail_cheek_z = spec["geometry_contract"]["climber"]["brake_calipers"]["rail_braking_cheek_abs_z_m"]

    instances = [
        {
            "instance_id": "tether_main",
            "prototype_id": "tether_core",
            "glb_path": "./assets/meshes/tether_core.glb",
            "parent_id": None,
            "translation_m": [0.0, 0.0, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "static",
            "part_group": "tether",
            "notes": "Continuous off-screen carbon-nanotube primary tether y in [-900, +900] m",
        },
        {
            "instance_id": "seg_0",
            "prototype_id": "standard_segment_core",
            "glb_path": "./assets/meshes/standard_segment_core.glb",
            "parent_id": None,
            "translation_m": [0.0, -48.0, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "static",
            "part_group": "segment_core",
            "y_world_range_m": [-48.0, 0.0],
            "notes": "Lower baseline segment [-48, 0] m; socket_top joins ring_0 at y=0",
        },
        {
            "instance_id": "clad_seg_0",
            "prototype_id": "cladding_bone_ceramic_v1",
            "glb_path": "./assets/meshes/cladding_bone_ceramic_v1.glb",
            "parent_id": "seg_0",
            "translation_m": [0.0, 0.0, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "static",
            "part_group": "cladding",
            "notes": "Mounted on seg_0 4 cladding sockets",
        },
        {
            "instance_id": "seg_1",
            "prototype_id": "standard_segment_core",
            "glb_path": "./assets/meshes/standard_segment_core.glb",
            "parent_id": None,
            "translation_m": [0.0, 0.0, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "static",
            "part_group": "segment_core",
            "y_world_range_m": [0.0, 48.0],
            "notes": "Upper baseline segment [0, +48] m; shares identical prototype with seg_0",
        },
        {
            "instance_id": "clad_seg_1",
            "prototype_id": "cladding_bone_ceramic_v1",
            "glb_path": "./assets/meshes/cladding_bone_ceramic_v1.glb",
            "parent_id": "seg_1",
            "translation_m": [0.0, 0.0, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "static",
            "part_group": "cladding",
            "notes": "Change-2 target: swaps cleanly to cladding_ochre_service_v1",
        },
        {
            "instance_id": "ring_0",
            "prototype_id": "coupling_ring",
            "glb_path": "./assets/meshes/coupling_ring.glb",
            "parent_id": None,
            "translation_m": [0.0, 0.0, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "static",
            "part_group": "coupling_ring",
            "notes": "Joins seg_0.socket_top and seg_1.socket_bottom at y=0.0 m; true open bore R_bore=6.20 m",
        },
        {
            "instance_id": "climber_01",
            "prototype_id": "climber_body",
            "glb_path": "./assets/meshes/climber_body.glb",
            "parent_id": None,
            "translation_m": [0.0, climber_start_y, 0.0],
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "kinematic_rail_climber",
            "part_group": "climber",
            "notes": "Baseline start dock y=-28.0 m -> stop dock y=+28.0 m",
        },
    ]

    # 4 Bogie Rollers attached to climber_01
    for axle in spec["geometry_contract"]["climber"]["bogie_rollers"]["axles_local_m"]:
        instances.append({
            "instance_id": axle["id"],
            "prototype_id": "climber_roller_wheel",
            "glb_path": "./assets/meshes/climber_roller_wheel.glb",
            "parent_id": "climber_01",
            "translation_m": list(axle["pos_m"]),
            "rotation_euler_rad": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "kinematic_zero_slip_wheel",
            "spin_axis_local": [0.0, 0.0, 1.0],
            "spin_sign": axle["spin_sign"],
            "wheel_radius_m": 0.70,
            "part_group": "climber_roller",
            "notes": f"Tread tangent at x={axle['side_x'] * 3.800:+.3f} m; theta = ({axle['spin_sign']:+.1f}) * s / 0.70",
        })

    # 8 Opposing Brake Pads across 4 Caliper Stations attached to climber_01
    # At t=0 (parked at start dock), brake gap = 0.0 (clamped at |z|=0.850 m); cruise gap = 0.220 m (|z|=1.070 m)
    for pad in spec["geometry_contract"]["climber"]["brake_calipers"]["pads"]:
        z_clamped = pad["cheek_z"] * rail_cheek_z
        z_open = pad["cheek_z"] * (rail_cheek_z + brake_open_gap)
        instances.append({
            "instance_id": pad["id"],
            "prototype_id": "climber_brake_pad",
            "glb_path": "./assets/meshes/climber_brake_pad.glb",
            "parent_id": "climber_01",
            "translation_m": [pad["x_m"], pad["y_m"], z_clamped],
            "rotation_euler_rad": [0.0, pad["rot_y_rad"], 0.0],
            "scale": [1.0, 1.0, 1.0],
            "motion_type": "kinematic_brake_caliper",
            "z_clamped_m": z_clamped,
            "z_open_m": z_open,
            "part_group": "climber_brake",
            "notes": f"Inner friction face sits at z={z_clamped:+.3f} m clamped, z={z_open:+.3f} m open",
        })

    return {
        "schema_version": "1.0.0",
        "experiment_id": spec["experiment_id"],
        "configuration": "baseline_2_segments",
        "num_segments": 2,
        "instance_count": len(instances),
        "instances": instances,
        "change_deltas": {
            "change_1_extend_segment": {
                "append_instances": [
                    {
                        "instance_id": "seg_2",
                        "prototype_id": "standard_segment_core",
                        "glb_path": "./assets/meshes/standard_segment_core.glb",
                        "parent_id": None,
                        "translation_m": [0.0, 48.0, 0.0],
                        "rotation_euler_rad": [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0, 1.0],
                        "motion_type": "static",
                        "part_group": "segment_core",
                        "y_world_range_m": [48.0, 96.0],
                    },
                    {
                        "instance_id": "clad_seg_2",
                        "prototype_id": "cladding_bone_ceramic_v1",
                        "glb_path": "./assets/meshes/cladding_bone_ceramic_v1.glb",
                        "parent_id": "seg_2",
                        "translation_m": [0.0, 0.0, 0.0],
                        "rotation_euler_rad": [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0, 1.0],
                        "motion_type": "static",
                        "part_group": "cladding",
                    },
                    {
                        "instance_id": "ring_1",
                        "prototype_id": "coupling_ring",
                        "glb_path": "./assets/meshes/coupling_ring.glb",
                        "parent_id": None,
                        "translation_m": [0.0, 48.0, 0.0],
                        "rotation_euler_rad": [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0, 1.0],
                        "motion_type": "static",
                        "part_group": "coupling_ring",
                    },
                ],
                "trip_override": {"start_y_m": 28.0, "stop_y_m": 72.0},
            },
            "change_2_swap_cladding": {
                "replace_prototype": {
                    "instance_id": "clad_seg_1",
                    "from_prototype_id": "cladding_bone_ceramic_v1",
                    "to_prototype_id": "cladding_ochre_service_v1",
                    "to_glb_path": "./assets/meshes/cladding_ochre_service_v1.glb",
                }
            },
            "change_3_relocate_stop": {
                "trip_override": {"start_y_m": -28.0, "stop_y_m": 14.0},
            },
        },
    }


# =============================================================================
# 6. Main Orchestration
# =============================================================================
def main() -> None:
    t0 = time.perf_counter()
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

    print("[1/3] Generating procedural painterly PBR texture suite & copying shared textures...")
    tex_manifest = generate_all_textures()
    print(f"      -> {len(tex_manifest)} texture files ready in {TEX_DIR} ({time.perf_counter() - t0:.2f}s)")

    MESH_DIR.mkdir(parents=True, exist_ok=True)
    builders = [
        ("tether_core", "formal", build_tether_core),
        ("standard_segment_core", "formal", build_standard_segment_core),
        ("cladding_bone_ceramic_v1", "formal", build_cladding_bone_ceramic_v1),
        ("cladding_ochre_service_v1", "formal", build_cladding_ochre_service_v1),
        ("coupling_ring", "formal", build_coupling_ring),
        ("ce_coupling_ring_shrunk_bore", "counterexample", build_ce_coupling_ring_shrunk_bore),
        ("climber_body", "formal", build_climber_body),
        ("climber_roller_wheel", "formal", build_climber_roller_wheel),
        ("climber_brake_pad", "formal", build_climber_brake_pad),
    ]

    print("[2/3] Building, verifying & exporting 9 formal/counterexample glTF 2.0 (.glb) prototypes...")
    prototypes_out: Dict[str, Dict] = {}
    total_tris = 0
    total_bytes = 0

    for proto_id, role, fn in builders:
        asset = fn()
        glb_bytes, stats = asset.to_glb_bytes(extras={
            "experiment_id": spec["experiment_id"],
            "prototype_id": proto_id,
            "role": role,
            "units": "meters",
            "handedness": "right-handed",
        })
        out_path = MESH_DIR / f"{proto_id}.glb"
        out_path.write_bytes(glb_bytes)
        stats["file"] = f"./assets/meshes/{proto_id}.glb"
        stats["role"] = role
        prototypes_out[proto_id] = stats
        total_tris += stats["triangles"]
        total_bytes += stats["bytes"]
        print(
            f"      - {proto_id:30s} | {stats['triangles']:5d} tris | {stats['bytes']:7d} B | "
            f"AABB {stats['aabb_min']} .. {stats['aabb_max']} | sha256={stats['sha256'][:12]}..."
        )

    print("[3/3] Writing assets/prototypes_manifest.json & assets/instance_table_baseline.json...")
    proto_manifest = {
        "schema_version": "1.0.0",
        "experiment_id": spec["experiment_id"],
        "generator": "tools/generate_elevator_assets.py",
        "deterministic": True,
        "prototype_count": len(prototypes_out),
        "total_prototype_triangles": total_tris,
        "total_prototype_bytes": total_bytes,
        "prototypes": prototypes_out,
    }
    (ASSETS_DIR / "prototypes_manifest.json").write_text(
        json.dumps(proto_manifest, indent=2) + "\n", encoding="utf-8"
    )

    inst_table = build_instance_table_baseline(spec)
    (ASSETS_DIR / "instance_table_baseline.json").write_text(
        json.dumps(inst_table, indent=2) + "\n", encoding="utf-8"
    )

    dt = time.perf_counter() - t0
    print(f"Done! Generated {len(prototypes_out)} GLBs ({total_tris} total tris, {total_bytes:,} B) in {dt:.2f}s.")


if __name__ == "__main__":
    main()
