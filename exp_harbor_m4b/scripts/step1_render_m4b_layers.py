#!/usr/bin/env python3
"""
exp_harbor_m4b / scripts / step1_render_m4b_layers.py
Runs under stock Blender 4.0.2 (CPU Cycles, use_denoising=False):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m4b/scripts/step1_render_m4b_layers.py -- \
    --e6-dir /home/antigravity/starfire_ref_e6/exp_harbor_e6 \
    --m4-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4 \
    --out-dir /home/antigravity/starfire_harbor_m4b/exp_harbor_m4b \
    --frames 111,136,161 --render-static-ship-water --save-blend

Renders strictly from locked Cam_M4_Shelter (1344x756, 28mm, 24fps, Z-up):
  1. Static docked ship cache (1 unique pose across f111..f161; zero artificial hull wobble!):
     - Upgraded Style E F1 painterly ship shader (hard Z<0 waterline clip, Z in [0,0.18]m wet-keel
       darkening, 3-plane oil value grouping, warm sunlit glaze, emerald river under-bounce, subtle wood bump).
     - Full RGBA + 1-spp 0-AA metric depth (.npy) + packed RG16+ID PNG.
  2. Ship-only waterline physics from Cam_M4_Shelter (zero static-pile or shore double-shadowing!):
     - Exact 3D planar mirror camera across Z=0 with static jetty/piles/quay set as Cycles HOLDOUTS
       so near-side jetty-occluded hull CANNOT bleed through water reflections!
     - Ship mirror RGBA + linear height Z (meters) + 3-radius Cycles AO on Z=0 water plane + hull-prox sun visibility.
  3. Per-frame dynamic actor passes (tight ROI crop for speed & compact storage):
     - E6 Version B worker (calibrated Style E oil-light contrast, RGBA + 0-AA RG16+ID)
     - E6 Version B wooden crate (RGBA + 0-AA RG16+ID; f136..f161 cached at settled f136 pose)
     - Exact 3D Cycles raytraced differential deck shadow + 0.35m foot-sole contact AO on E0_Jetty_Deck
       (ONLY worker + held/low crate cast shadows; static piles hidden -> zero double-shadowing!).
  4. Records per-frame exact world shoe-sole Z vs jetty deck Z (1.500m) & actor bboxes into JSON.
"""
import argparse
import json
import math
import struct
import sys
import time
import zlib
from pathlib import Path

import bpy
import mathutils
import numpy as np
from mathutils import Matrix, Vector

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
SUN_DIR_VEC = (0.55127, -0.52120, 0.65150)
OPP_SUN_VEC = (-0.58770, 0.55560, 0.58720)


# ---------- Pure-Python PNG writers (Blender's bundled python has no PIL) ----------
def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    c = ctype + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def write_png_rgba_u8(u8_rgba: np.ndarray, out_path: Path, comp_level=6):
    h, w = u8_rgba.shape[:2]
    raw = np.zeros((h, w * 4 + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_rgba, dtype=np.uint8).reshape(h, w * 4)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def write_png_rgb_u8(u8_rgb: np.ndarray, out_path: Path, comp_level=6):
    h, w = u8_rgb.shape[:2]
    raw = np.zeros((h, w * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_rgb, dtype=np.uint8).reshape(h, w * 3)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def parse_frames(spec: str) -> list[int]:
    out = set()
    for tok in spec.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if ".." in tok:
            a, b = tok.split("..", 1)
            out.update(range(int(a), int(b) + 1))
        elif "-" in tok:
            a, b = tok.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(tok))
    return sorted(out)


def load_exr_rgba(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size[0], im.size[1]
    arr = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(im)
    return np.flipud(arr).copy()


def set_crop_roi(scene, roi):
    """roi = [x0, y0, rw, rh] in top-left screen coords (1344x756)."""
    x0, y0, rw, rh = roi
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = x0 / IMG_W
    scene.render.border_max_x = (x0 + rw) / IMG_W
    scene.render.border_min_y = 1.0 - (y0 + rh) / IMG_H
    scene.render.border_max_y = 1.0 - y0 / IMG_H


def clear_crop_roi(scene):
    scene.render.use_border = False
    scene.render.use_crop_to_border = False


# ---------- Shader Node Helpers for Calibrated Style E F1 Ship Shader ----------
def n_math(nt, op, a, b=None, clamp=False):
    nd = nt.nodes.new("ShaderNodeMath")
    nd.operation = op
    nd.use_clamp = clamp
    if isinstance(a, (int, float)):
        nd.inputs[0].default_value = float(a)
    else:
        nt.links.new(a, nd.inputs[0])
    if b is not None:
        if isinstance(b, (int, float)):
            nd.inputs[1].default_value = float(b)
        else:
            nt.links.new(b, nd.inputs[1])
    return nd.outputs["Value"]


def n_smoothstep(nt, lo, hi, val):
    nd = nt.nodes.new("ShaderNodeMapRange")
    nd.interpolation_type = "SMOOTHSTEP"
    nd.clamp = True
    nd.inputs["From Min"].default_value = float(lo)
    nd.inputs["From Max"].default_value = float(hi)
    nt.links.new(val, nd.inputs["Value"])
    return nd.outputs["Result"]


def n_vec(nt, op, a, b=None):
    nd = nt.nodes.new("ShaderNodeVectorMath")
    nd.operation = op
    if isinstance(a, (tuple, list)):
        nd.inputs[0].default_value = tuple(a)
    else:
        nt.links.new(a, nd.inputs[0])
    if b is not None:
        if isinstance(b, (tuple, list)):
            nd.inputs[1].default_value = tuple(b)
        else:
            nt.links.new(b, nd.inputs[1])
    return nd.outputs["Value" if op == "DOT_PRODUCT" else "Vector"]


def n_mix_float(nt, fac, a, b):
    nd = nt.nodes.new("ShaderNodeMix")
    nd.data_type = "FLOAT"
    nd.clamp_factor = True
    if isinstance(fac, (int, float)):
        nd.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, nd.inputs["Factor"])
    if isinstance(a, (int, float)):
        nd.inputs["A"].default_value = float(a)
    else:
        nt.links.new(a, nd.inputs["A"])
    if isinstance(b, (int, float)):
        nd.inputs["B"].default_value = float(b)
    else:
        nt.links.new(b, nd.inputs["B"])
    return nd.outputs["Result"]


def n_mix_rgb(nt, fac, a, b, blend="MIX", clamp_res=False):
    nd = nt.nodes.new("ShaderNodeMix")
    nd.data_type = "RGBA"
    nd.blend_type = blend
    nd.clamp_factor = True
    nd.clamp_result = clamp_res
    if isinstance(fac, (int, float)):
        nd.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, nd.inputs["Factor"])
    if isinstance(a, (tuple, list)):
        nd.inputs["A"].default_value = (a[0], a[1], a[2], 1.0)
    else:
        nt.links.new(a, nd.inputs["A"])
    if isinstance(b, (tuple, list)):
        nd.inputs["B"].default_value = (b[0], b[1], b[2], 1.0)
    else:
        nt.links.new(b, nd.inputs["B"])
    return nd.outputs["Result"]


def n_rgb_scale(nt, col_sock, scalar):
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        if isinstance(scalar, (int, float)):
            comb.inputs[ch].default_value = float(scalar)
        else:
            nt.links.new(scalar, comb.inputs[ch])
    return n_mix_rgb(nt, 1.0, col_sock, comb.outputs["Color"], blend="MULTIPLY")


def n_aces_tonemap(nt, col_sock, exposure=1.08):
    x = n_rgb_scale(nt, col_sock, exposure)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(x, sep.inputs["Color"])
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        v = sep.outputs[ch]
        num = n_math(nt, "MULTIPLY", v, n_math(nt, "ADD", n_math(nt, "MULTIPLY", v, 2.51), 0.03))
        den = n_math(nt, "ADD", n_math(nt, "MULTIPLY", v, n_math(nt, "ADD", n_math(nt, "MULTIPLY", v, 2.43), 0.59)), 0.14)
        nt.links.new(n_math(nt, "DIVIDE", num, den, clamp=True), comb.inputs[ch])
    return comb.outputs["Color"]


def upgrade_ship_material_f1_painterly(mat, clip_below_water=True):
    """
    Replaces raw E2 placeholder Diffuse+Add HeroShipLOD_Mat with calibrated Style E F1 painterly shader
    using the packed lod_baseColor texture (self-contained, zero external GLB dependency!):
      - Hard waterline clip at world Z < 0.0 m (submerged keel invisible!)
      - Wet-keel darkening Z in [0.0, 0.22] m (0.64 -> 1.0) for grounded waterline draft
      - Procedural timber-grain bump & impasto brushwork variation
      - 3-plane oil value grouping aligned with E0_KeySun (SUN_DIR_VEC)
      - Warm sunlit golden-ochre glaze + cool-emerald river underside bounce + gentle ACES tonemap
    """
    base_img = bpy.data.images.get("lod_baseColor")
    if base_img is None:
        raise RuntimeError("Packed lod_baseColor not found in scene_e6_motion.blend")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    t_base = nt.nodes.new("ShaderNodeTexImage")
    t_base.image = base_img
    t_base.image.colorspace_settings.name = "sRGB"
    nt.links.new(tc.outputs["UV"], t_base.inputs["Vector"])

    # Subtle world-space timber brushwork bump so flat hull facets read as hand-painted oil wood
    noise_w = nt.nodes.new("ShaderNodeTexNoise")
    noise_w.inputs["Scale"].default_value = 9.5
    noise_w.inputs["Detail"].default_value = 5.0
    noise_w.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], noise_w.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.24
    bump.inputs["Distance"].default_value = 0.04
    nt.links.new(noise_w.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(geom.outputs["Normal"], bump.inputs["Normal"])
    N_sock = n_vec(nt, "NORMALIZE", bump.outputs["Normal"])

    # World Z waterline clip + wet keel darkening (Z in [0, 0.22] m -> 0.64..1.0)
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
    wz = sep_p.outputs["Z"]
    wet_keel = n_mix_float(nt, n_smoothstep(nt, 0.0, 0.22, wz), 0.64, 1.0)

    # Subtle painterly impasto value modulation (+/- 9%)
    impasto = n_mix_float(nt, noise_w.outputs["Fac"], 0.91, 1.09)
    albedo = n_rgb_scale(nt, t_base.outputs["Color"], n_math(nt, "MULTIPLY", wet_keel, impasto))

    # Heuristic sail-cloth vs timber separation
    sep_a = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(albedo, sep_a.inputs["Color"])
    aR, aG, aB = sep_a.outputs["Red"], sep_a.outputs["Green"], sep_a.outputs["Blue"]
    lum = n_math(nt, "ADD", n_math(nt, "ADD", n_math(nt, "MULTIPLY", aR, 0.2126), n_math(nt, "MULTIPLY", aG, 0.7152)), n_math(nt, "MULTIPLY", aB, 0.0722))
    max_c = n_math(nt, "MAXIMUM", aR, n_math(nt, "MAXIMUM", aG, aB))
    min_c = n_math(nt, "MINIMUM", aR, n_math(nt, "MINIMUM", aG, aB))
    chroma = n_math(nt, "DIVIDE", n_math(nt, "SUBTRACT", max_c, min_c), n_math(nt, "MAXIMUM", max_c, 1e-4), clamp=True)
    cloth_m = n_math(nt, "MULTIPLY", n_smoothstep(nt, 0.18, 0.42, lum), n_math(nt, "SUBTRACT", 1.0, n_smoothstep(nt, 0.20, 0.44, chroma)), clamp=True)

    # 3-plane oil value grouping aligned with E0_KeySun (SUN_DIR_VEC)
    ndl_raw = n_vec(nt, "DOT_PRODUCT", N_sock, SUN_DIR_VEC)
    ndl_pos = n_math(nt, "MAXIMUM", ndl_raw, 0.0)
    t_mid = n_smoothstep(nt, -0.08, 0.34, ndl_raw)
    t_high = n_smoothstep(nt, 0.44, 0.86, ndl_raw)
    grouped = n_math(nt, "ADD", n_math(nt, "MULTIPLY", t_mid, 0.56), n_math(nt, "MULTIPLY", t_high, 0.44))
    wood_diff = n_mix_float(nt, 0.72, ndl_pos, grouped)
    cloth_wrap = n_math(nt, "DIVIDE", n_math(nt, "ADD", ndl_raw, 0.28), 1.28, clamp=True)
    diff_plane = n_mix_float(nt, cloth_m, wood_diff, cloth_wrap)

    # Hemisphere ambient + cool-emerald water underside bounce + warm golden sun glaze
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(N_sock, sep_n.inputs["Vector"])
    hemi = n_math(nt, "ADD", n_math(nt, "MULTIPLY", sep_n.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_light = n_rgb_scale(nt, n_mix_rgb(nt, hemi, (0.19, 0.30, 0.26), (0.64, 0.74, 0.86)), 0.44)

    shadow_m = n_math(nt, "SUBTRACT", 1.0, t_mid, clamp=True)
    opp_dot = n_vec(nt, "DOT_PRODUCT", N_sock, OPP_SUN_VEC)
    opp_fac = n_math(nt, "ADD", 0.5, n_math(nt, "MULTIPLY", n_math(nt, "MAXIMUM", n_math(nt, "MINIMUM", opp_dot, 1.0), -1.0), 0.5))
    sh_relief = n_mix_float(nt, opp_fac, 0.74, 1.12)
    sh_tint = n_mix_rgb(nt, n_math(nt, "MULTIPLY", shadow_m, 0.44), (1.0, 1.0, 1.0), (0.82, 0.92, 0.98))

    # Real Cycles Ambient Occlusion for crisp gunwale/mast/rail crevices (kills flat CG emission look!)
    ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_n.samples = 8
    ao_n.inputs["Distance"].default_value = 0.85
    ao_fac = n_mix_float(nt, ao_n.outputs["AO"], 0.54, 1.0)

    lit_glaze = n_mix_rgb(nt, n_math(nt, "MULTIPLY", t_mid, 0.62), (1.0, 1.0, 1.0), (1.14, 1.03, 0.86))
    amb_term = n_mix_rgb(nt, 1.0, n_rgb_scale(nt, n_mix_rgb(nt, 1.0, albedo, amb_light, blend="MULTIPLY"), sh_relief), sh_tint, blend="MULTIPLY")
    sun_term = n_rgb_scale(nt, n_mix_rgb(nt, 1.0, n_rgb_scale(nt, albedo, diff_plane), lit_glaze, blend="MULTIPLY"), 1.52)
    sun_colored = n_mix_rgb(nt, 1.0, sun_term, (1.00, 0.92, 0.78), blend="MULTIPLY")

    # Warm emerald river bounce specifically on downward-facing shadow hull planks
    down_m = n_smoothstep(nt, 0.15, -0.55, sep_n.outputs["Z"])
    bounce_col = n_rgb_scale(nt, (0.045, 0.085, 0.072), n_math(nt, "MULTIPLY", shadow_m, down_m))

    sum1 = n_mix_rgb(nt, 1.0, amb_term, sun_colored, blend="ADD")
    sum2 = n_mix_rgb(nt, 1.0, sum1, bounce_col, blend="ADD")
    occluded = n_rgb_scale(nt, sum2, ao_fac)
    toned = n_aces_tonemap(nt, occluded, exposure=1.08)

    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(toned, em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0

    if clip_below_water:
        above = n_math(nt, "GREATER_THAN", wz, 0.0)
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix_sh = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(above, mix_sh.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
        nt.links.new(em.outputs["Emission"], mix_sh.inputs[2])
        nt.links.new(mix_sh.outputs["Shader"], out_n.inputs["Surface"])
    else:
        nt.links.new(em.outputs["Emission"], out_n.inputs["Surface"])


def calibrate_worker_and_crate_materials_for_m4():
    """
    Adds gentle Cycles self-AO crevice grounding + slight warm golden-hour calibration onto the existing
    E5/E3 analytical EMISSION shaders of worker & crate so they eliminate the flat front-lit placeholder
    feel under Cam_M4_Shelter while strictly preserving E6/M3 Style E colors!
    """
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        is_worker = m.name.startswith("Mat_E5_")
        is_crate = m.name.startswith("Mat_Crate")
        if not (is_worker or is_crate):
            continue
        nt = m.node_tree
        em = next((n for n in nt.nodes if n.type == "EMISSION"), None)
        if em is None or not em.inputs["Color"].is_linked:
            continue
        orig_link = em.inputs["Color"].links[0]
        src_sock = orig_link.from_socket
        nt.links.remove(orig_link)

        # True 3D Cycles crevice AO (gives folds, arms, neck, legs, and crate battens real oil depth!)
        ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao_n.samples = 8
        ao_n.inputs["Distance"].default_value = 0.42 if is_worker else 0.35
        ao_fac = n_mix_float(nt, ao_n.outputs["AO"], 0.62 if is_worker else 0.58, 1.0)

        # Gentle sunlight-to-m4_plate warm harmonization (reduces overly bright raw crate highlights!)
        tint = (1.03, 0.99, 0.92) if is_worker else (0.86, 0.81, 0.74)
        tinted = n_mix_rgb(nt, 1.0, src_sock, tint, blend="MULTIPLY")
        grounded = n_rgb_scale(nt, tinted, ao_fac)

        # Gentle contrast curve (power 1.08 on worker, 1.10 on crate) to kill flat midtone wash
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(grounded, sep.inputs["Color"])
        comb = nt.nodes.new("ShaderNodeCombineColor")
        pw = 1.08 if is_worker else 1.12
        for ch in ("Red", "Green", "Blue"):
            nt.links.new(n_math(nt, "POWER", n_math(nt, "MAXIMUM", sep.outputs[ch], 0.0), pw), comb.inputs[ch])
        nt.links.new(comb.outputs["Color"], em.inputs["Color"])


def make_height_emission_mat(name="Mat_M4b_HeightZ"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
    wz = sep.outputs["Z"]
    above = n_math(nt, "GREATER_THAN", wz, 0.0)
    # Encode Z_m / 8.0 into RGB linear (recovered as ch0 * 8.0)
    z_norm = n_math(nt, "DIVIDE", n_math(nt, "MAXIMUM", wz, 0.0), 8.0)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(z_norm, em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(above, mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(em.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out_n.inputs["Surface"])
    return m


def make_water_ao3_mat(name="Mat_M4b_WaterAO3"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch, dist in [("Red", 1.15), ("Green", 2.60), ("Blue", 0.45)]:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 12
        ao.only_local = False
        ao.inputs["Distance"].default_value = dist
        nt.links.new(ao.outputs["AO"], comb.inputs[ch])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out_n.inputs["Surface"])
    return m


def make_white_diffuse_mat(name="Mat_M4b_WhiteDiffuse"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(diff.outputs["BSDF"], out_n.inputs["Surface"])
    return m


def make_deck_foot_ao_mat(name="Mat_M4b_DeckFootAO"):
    """3-scale foot/contact AO on E0_Jetty_Deck (R=0.22m tight shoe sole, G=0.55m leg/stance, B=1.10m body proximity)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch, dist in [("Red", 0.24), ("Green", 0.58), ("Blue", 1.15)]:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 12
        ao.only_local = False
        ao.inputs["Distance"].default_value = dist
        nt.links.new(ao.outputs["AO"], comb.inputs[ch])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out_n.inputs["Surface"])
    return m


def setup_cam_m4(scene, cam_meta):
    cam_data = bpy.data.cameras.new("Cam_M4_Shelter_Data")
    cam_data.lens = float(cam_meta["focal_length_mm"])
    cam_data.sensor_width = float(cam_meta["sensor_width_mm"])
    cam_data.sensor_height = float(cam_meta["sensor_height_mm"])
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1000.0
    cam_obj = bpy.data.objects.new("Cam_M4_Shelter", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = Matrix(cam_meta["matrix_world"])
    return cam_obj


def setup_mirror_cam_m4(scene, cam_obj):
    """Exact right-handed planar mirror camera across Z=0.000m (vertical flip restores <0.01px waterline lock!)."""
    M = cam_obj.matrix_world
    loc = M.translation
    right = (M.to_3x3() @ Vector((1, 0, 0))).normalized()
    up = (M.to_3x3() @ Vector((0, 1, 0))).normalized()
    back = (M.to_3x3() @ Vector((0, 0, 1))).normalized()
    loc_m = Vector((loc.x, loc.y, -loc.z))
    right_m = Vector((right.x, right.y, -right.z)).normalized()
    up_m = Vector((-up.x, -up.y, up.z)).normalized()
    back_m = Vector((-back.x, -back.y, back.z)).normalized()
    Mm = Matrix((
        (right_m.x, up_m.x, back_m.x, loc_m.x),
        (right_m.y, up_m.y, back_m.y, loc_m.y),
        (right_m.z, up_m.z, back_m.z, loc_m.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    md = cam_obj.data.copy()
    md.name = "Cam_M4_Mirror_Data"
    mo = bpy.data.objects.new("Cam_M4_Mirror", md)
    scene.collection.objects.link(mo)
    mo.matrix_world = Mm
    return mo


def pack_rg16_id(z_m: np.ndarray, valid_mask: np.ndarray, obj_id: int) -> np.ndarray:
    u16 = np.where(valid_mask, np.clip(np.rint(z_m / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
    h, w = z_m.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, 0] = (u16 >> 8) & 0xFF
    out[:, :, 1] = u16 & 0xFF
    out[:, :, 2] = np.where(valid_mask, obj_id, 0).astype(np.uint8)
    out[:, :, 3] = np.where(valid_mask, 255, 0).astype(np.uint8)
    return out


def main():
    t0_all = time.time()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--m4-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--frames", type=str, default="111,136,161")
    ap.add_argument("--render-static-ship-water", action="store_true")
    ap.add_argument("--save-blend", action="store_true")
    ap.add_argument("--samples", type=int, default=8)
    args = ap.parse_args(argv)

    e6_dir = args.e6_dir.resolve()
    m4_dir = args.m4_dir.resolve()
    out_dir = args.out_dir.resolve()
    frames = parse_frames(args.frames)

    cam_meta = json.loads((m4_dir / "exchange/shelter_m4_v1/meta/camera_m4_shelter.json").read_text())
    bpy.ops.wm.open_mainfile(filepath=str(e6_dir / "scene/scene_e6_motion.blend"))
    scene = bpy.context.scene

    cam_m4 = setup_cam_m4(scene, cam_meta)
    cam_mirror = setup_mirror_cam_m4(scene, cam_m4)
    scene.camera = cam_m4

    # Upgrade ship shader to calibrated Style E F1 painterly + hard Z<0 waterline clip!
    upgrade_ship_material_f1_painterly(bpy.data.materials["HeroShipLOD_Mat"], clip_below_water=True)
    bilge_mat = bpy.data.materials.get("Mat_ShipBilgeFloor")
    if bilge_mat:
        bilge_mat.use_nodes = True
        nt = bilge_mat.node_tree; nt.nodes.clear()
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (0.14, 0.095, 0.055, 1.0)
        em.inputs["Strength"].default_value = 1.0
        nt.links.new(em.outputs["Emission"], o.inputs["Surface"])

    # Calibrate worker & crate materials with 3D crevice AO + sunny M4/M3 warm harmonization
    calibrate_worker_and_crate_materials_for_m4()

    # Cycles CPU deterministic configuration (NO denoiser!)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.seed = 202604
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_object_index = True

    ship_objs = [o for o in bpy.data.objects if o.name in ("E0_Hero_Ship", "E0_Ship_Bilge_Floor")]
    for o in ship_objs:
        o.pass_index = 301
    worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"))]
    for o in worker_objs:
        o.pass_index = 101
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    crate_obj.pass_index = 201
    water_plane = bpy.data.objects["E0_Water_Plane"]
    jetty_deck = bpy.data.objects["E0_Jetty_Deck"]
    jetty_holdouts = [bpy.data.objects[n] for n in ("E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles", "E0_Shore_Quay") if n in bpy.data.objects]
    key_sun = bpy.data.objects["E0_KeySun"]

    if args.save_blend:
        blend_out = out_dir / "scene/scene_m4b_shelter_motion.blend"
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"Saved editable source blend: {blend_out}")

    layers_dir = out_dir / "layers"
    tmp_dir = layers_dir / "_tmp_exr"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # Setup compositor for EXR depth extraction
    scene.use_nodes = True
    nt_c = scene.node_tree; nt_c.nodes.clear()
    rl = nt_c.nodes.new("CompositorNodeRLayers")
    fo_z = nt_c.nodes.new("CompositorNodeOutputFile")
    fo_z.base_path = str(tmp_dir)
    fo_z.format.file_format = "OPEN_EXR"
    fo_z.format.color_depth = "32"
    fo_z.file_slots[0].path = "z_"
    nt_c.links.new(rl.outputs["Depth"], fo_z.inputs[0])

    all_meshes = [o for o in bpy.data.objects if o.type == "MESH"]

    def reset_vis():
        for o in all_meshes:
            o.hide_render = True
            o.hide_viewport = True
            o.is_holdout = False
            o.visible_camera = True
            o.visible_diffuse = True
            o.visible_shadow = True

    def render_rgba_and_depth(f_idx: int, show_objs: list, roi: list | None, rgba_path: Path, rg16_path: Path, obj_id: int, samples: int, save_npy: Path | None = None):
        reset_vis()
        for o in show_objs:
            o.hide_render = False
            o.hide_viewport = False
        if roi is not None:
            set_crop_roi(scene, roi)
        else:
            clear_crop_roi(scene)

        # Pass 1: Straight sRGB RGBA8 beauty
        scene.use_nodes = False
        scene.cycles.samples = samples
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        rgba_path.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(rgba_path)
        bpy.ops.render.render(write_still=True)

        # Pass 2: 1-spp Box 0.01 Raw 0-AA Depth
        scene.use_nodes = True
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.view_settings.view_transform = "Raw"
        bpy.ops.render.render(write_still=False)

        exr_p = tmp_dir / f"z_{f_idx:04d}.exr"
        z_arr = load_exr_rgba(exr_p)[:, :, 0]
        exr_p.unlink(missing_ok=True)
        valid = np.isfinite(z_arr) & (z_arr > 0.05) & (z_arr < 190.0)
        z_clean = np.where(valid, z_arr, 1e9).astype(np.float32)
        if save_npy is not None:
            np.save(save_npy, z_clean)
        rg16 = pack_rg16_id(z_clean, valid, obj_id)
        write_png_rgba_u8(rg16, rg16_path)
        return int(valid.sum())

    # =========================================================================
    # 1. CACHED SINGLE-POSE DOCKED SHIP + WATERLINE PASSES (f111 == f111..f161!)
    # =========================================================================
    ship_dir = layers_dir / "ship_water_cached"
    ship_dir.mkdir(parents=True, exist_ok=True)
    timing_log = {}

    if args.render_static_ship_water or not (ship_dir / "ship_f1_rgba.png").exists():
        t_s = time.time()
        scene.frame_set(111)
        scene.camera = cam_m4
        clear_crop_roi(scene)

        # 1a. Docked Ship F1 Painterly RGBA + 0-AA Depth (full frame -> also store exact ROI crop metadata)
        n_ship = render_rgba_and_depth(
            111, ship_objs, None,
            ship_dir / "ship_f1_rgba.png",
            ship_dir / "ship_rg16_id.png",
            301, samples=12, save_npy=ship_dir / "ship_depth_m.npy"
        )
        print(f"  Cached docked ship F1: valid_px={n_ship:,}")

        # 1b. Exact 3D Planar Mirror Reflection WITH Static Jetty/Piles/Quay as Cycles HOLDOUTS!
        #     Guarantees near-side jetty-occluded hull CANNOT bleed through reflections!
        scene.camera = cam_mirror
        reset_vis()
        for o in ship_objs:
            o.hide_render = False; o.hide_viewport = False
        for o in jetty_holdouts:
            o.hide_render = False; o.hide_viewport = False; o.is_holdout = True
        scene.use_nodes = False
        scene.cycles.samples = 10
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.filepath = str(tmp_dir / "_mirror_raw.png")
        bpy.ops.render.render(write_still=True)
        # Flip vertically back to Cam_M4_Shelter screen coordinates!
        im_m = bpy.data.images.load(str(tmp_dir / "_mirror_raw.png"), check_existing=False)
        arr_m = np.array(im_m.pixels[:], dtype=np.float32).reshape(IMG_H, IMG_W, 4)
        bpy.data.images.remove(im_m)
        # Note: Blender pixels[:] is bottom-to-top; NOT flipping vertically == flipping top-to-bottom!
        # Wait: standard load flips ud to get top-left origin; mirror camera needs extra vertical flip -> NO flipud!
        mirror_u8 = np.clip(np.rint(arr_m * 255.0), 0, 255).astype(np.uint8)
        write_png_rgba_u8(mirror_u8, ship_dir / "ship_mirror_rgba.png")
        (tmp_dir / "_mirror_raw.png").unlink(missing_ok=True)

        # 1c. Mirror Linear Height Z pass (meters, 1-spp Box Raw, with same jetty holdouts!)
        h_mat = make_height_emission_mat()
        saved_mats = [(o, list(o.data.materials)) for o in ship_objs]
        for o in ship_objs:
            o.data.materials.clear(); o.data.materials.append(h_mat)
        scene.use_nodes = False
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.file_format = "OPEN_EXR"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "32"
        scene.render.filepath = str(tmp_dir / "_mirror_h.exr")
        bpy.ops.render.render(write_still=True)
        im_h = bpy.data.images.load(str(tmp_dir / "_mirror_h.exr"), check_existing=False)
        arr_h = np.array(im_h.pixels[:], dtype=np.float32).reshape(IMG_H, IMG_W, 4)
        bpy.data.images.remove(im_h)
        (tmp_dir / "_mirror_h.exr").unlink(missing_ok=True)
        mirror_h_m = np.where(arr_h[:, :, 3] > 0.5, arr_h[:, :, 0] * 8.0, 0.0).astype(np.float32)
        np.save(ship_dir / "ship_mirror_height_m.npy", mirror_h_m)
        for o, ml in saved_mats:
            o.data.materials.clear()
            for mm in ml:
                o.data.materials.append(mm)

        # 1d. Ship-only 3-radius Cycles Waterline AO on Z=0 E0_Water_Plane (ZERO static piles/shore!)
        scene.camera = cam_m4
        reset_vis()
        for o in ship_objs:
            o.hide_render = False; o.hide_viewport = False
            o.visible_camera = False; o.visible_diffuse = True; o.visible_shadow = True
        water_plane.hide_render = False; water_plane.hide_viewport = False
        saved_wp_mats = list(water_plane.data.materials)
        water_plane.data.materials.clear()
        water_plane.data.materials.append(make_water_ao3_mat())
        scene.cycles.samples = 8
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.file_format = "OPEN_EXR"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "32"
        scene.render.filepath = str(tmp_dir / "_water_ao3.exr")
        bpy.ops.render.render(write_still=True)
        ao3 = load_exr_rgba(tmp_dir / "_water_ao3.exr")[:, :, :3].astype(np.float32)
        (tmp_dir / "_water_ao3.exr").unlink(missing_ok=True)
        np.save(ship_dir / "ship_water_ao3.npy", np.clip(ao3, 0.0, 1.0))

        # 1e. Ship-only Sun Visibility on Z=0 E0_Water_Plane (E0_KeySun angle=5 deg, zero world fill!)
        water_plane.data.materials.clear()
        water_plane.data.materials.append(make_white_diffuse_mat())
        orig_sun_e = key_sun.data.energy
        orig_sun_a = key_sun.data.angle
        orig_sun_c = tuple(key_sun.data.color)
        bg = scene.world.node_tree.nodes.get("Background")
        orig_bg_s = bg.inputs[1].default_value if bg else 0.25
        if bg:
            bg.inputs[1].default_value = 0.0
        key_sun.data.color = (1.0, 1.0, 1.0)
        key_sun.data.angle = math.radians(5.0)
        key_sun.data.energy = math.pi / SUN_DIR_VEC[2]
        scene.cycles.diffuse_bounces = 0
        scene.cycles.samples = 12
        scene.render.filepath = str(tmp_dir / "_water_sunvis.exr")
        bpy.ops.render.render(write_still=True)
        sunvis = load_exr_rgba(tmp_dir / "_water_sunvis.exr")[:, :, 0].astype(np.float32)
        (tmp_dir / "_water_sunvis.exr").unlink(missing_ok=True)
        np.save(ship_dir / "ship_water_sunvis.npy", np.clip(sunvis, 0.0, 1.0))

        # Restore world/sun/water plane
        key_sun.data.energy = orig_sun_e; key_sun.data.angle = orig_sun_a; key_sun.data.color = orig_sun_c
        if bg:
            bg.inputs[1].default_value = orig_bg_s
        water_plane.data.materials.clear()
        for mm in saved_wp_mats:
            water_plane.data.materials.append(mm)
        timing_log["static_ship_and_water_render_sec"] = round(time.time() - t_s, 2)
        print(f"  Static ship + waterline physics done in {timing_log['static_ship_and_water_render_sec']}s")

    # =========================================================================
    # 2. PER-FRAME WORKER, CRATE & RAYTRACED JETTY DECK CONTACT SHADOW (Tight ROI!)
    # =========================================================================
    # Tight ROI covering worker + crate + jetty shadow across ALL f111..f161 in Cam_M4_Shelter!
    # Verified bounds: worker u~510..620, v~315..475; crate u~570..640; cast shadow u~540..640, v~430..490.
    DYN_ROI = [400, 260, 320, 290]  # [x0, y0, rw, rh] -> 9.1% of full frame = ~10x faster & smaller!
    dyn_dir = layers_dir / "dynamic_m4b"
    dyn_dir.mkdir(parents=True, exist_ok=True)
    scene.camera = cam_m4

    saved_deck_mats = list(jetty_deck.data.materials)
    white_diff_mat = make_white_diffuse_mat()
    foot_ao_mat = make_deck_foot_ao_mat()
    bg = scene.world.node_tree.nodes.get("Background")
    orig_bg_s = bg.inputs[1].default_value if bg else 0.25
    orig_sun_e = key_sun.data.energy
    orig_sun_a = key_sun.data.angle
    orig_sun_c = tuple(key_sun.data.color)

    dg = bpy.context.evaluated_depsgraph_get()
    frame_telemetry = {}
    t_dyn = time.time()

    # Track whether crate f136 settled cache has already been rendered
    crate_f136_done = (dyn_dir / "crate_f136_rgba.png").exists()

    for f in frames:
        # Ensure worker meshes are viewport-visible before depsgraph evaluation so armature deformation updates!
        for o in worker_objs:
            o.hide_viewport = False
        scene.frame_set(f)
        dg.update()

        # Measure exact world shoe-sole lowest Z vs jetty deck Z=1.500m!
        foot_l_z, foot_r_z = 999.0, 999.0
        for mn in ("E5_Base_Foot_L_Forefoot", "E5_Base_Foot_L_Heel"):
            mo = bpy.data.objects.get(mn)
            if mo:
                ev = mo.evaluated_get(dg); me = ev.to_mesh()
                if len(me.vertices):
                    foot_l_z = min(foot_l_z, min((ev.matrix_world @ v.co).z for v in me.vertices))
                ev.to_mesh_clear()
        for mn in ("E5_Base_Foot_R_Forefoot", "E5_Base_Foot_R_Heel"):
            mo = bpy.data.objects.get(mn)
            if mo:
                ev = mo.evaluated_get(dg); me = ev.to_mesh()
                if len(me.vertices):
                    foot_r_z = min(foot_r_z, min((ev.matrix_world @ v.co).z for v in me.vertices))
                ev.to_mesh_clear()

        # 2a. Worker RGBA + 0-AA RG16+ID inside DYN_ROI
        n_w = render_rgba_and_depth(
            f, worker_objs, DYN_ROI,
            dyn_dir / f"worker_f{f:03d}_rgba.png",
            dyn_dir / f"worker_f{f:03d}_rg16_id.png",
            101, samples=args.samples,
        )

        # 2b. Crate RGBA + 0-AA RG16+ID inside DYN_ROI (stationary at f136 for f>=136 -> reuse f136!)
        if f < 136 or not crate_f136_done:
            cf_tag = 136 if f >= 136 else f
            n_c = render_rgba_and_depth(
                f, [crate_obj], DYN_ROI,
                dyn_dir / f"crate_f{cf_tag:03d}_rgba.png",
                dyn_dir / f"crate_f{cf_tag:03d}_rg16_id.png",
                201, samples=args.samples,
            )
            if f >= 136:
                crate_f136_done = True
        else:
            n_c = -1  # cached f136 settled crate

        # 2c. Exact 3D Raytraced Differential Jetty Deck Shadow (Sun ratio + Foot-Sole Contact AO)
        #     ONLY worker (+ held/low crate if f <= 122) cast onto E0_Jetty_Deck; static piles HIDDEN!
        reset_vis()
        casters = list(worker_objs) + ([crate_obj] if f <= 122 else [])
        for o in casters:
            o.hide_render = False; o.hide_viewport = False
            o.visible_camera = False; o.visible_diffuse = True; o.visible_shadow = True
        jetty_deck.hide_render = False; jetty_deck.hide_viewport = False
        set_crop_roi(scene, DYN_ROI)

        # Sun ratio pass (R_sun in [0,1])
        jetty_deck.data.materials.clear()
        jetty_deck.data.materials.append(white_diff_mat)
        if bg:
            bg.inputs[1].default_value = 0.0
        key_sun.data.color = (1.0, 1.0, 1.0)
        key_sun.data.angle = math.radians(4.2)
        key_sun.data.energy = math.pi / SUN_DIR_VEC[2]
        scene.use_nodes = False
        scene.cycles.diffuse_bounces = 0
        scene.cycles.samples = 10
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.file_format = "OPEN_EXR"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "32"
        scene.render.filepath = str(tmp_dir / f"_dsun_{f:03d}.exr")
        bpy.ops.render.render(write_still=True)
        dsun_rgba = load_exr_rgba(tmp_dir / f"_dsun_{f:03d}.exr")
        (tmp_dir / f"_dsun_{f:03d}.exr").unlink(missing_ok=True)
        deck_hit = dsun_rgba[:, :, 3] > 0.5
        r_sun = np.where(deck_hit, np.clip(dsun_rgba[:, :, 0], 0.0, 1.0), 1.0)

        # 3-scale Foot-Sole Contact AO pass on E0_Jetty_Deck
        jetty_deck.data.materials.clear()
        jetty_deck.data.materials.append(foot_ao_mat)
        scene.cycles.samples = 8
        scene.render.filepath = str(tmp_dir / f"_dao_{f:03d}.exr")
        bpy.ops.render.render(write_still=True)
        dao_rgba = load_exr_rgba(tmp_dir / f"_dao_{f:03d}.exr")
        (tmp_dir / f"_dao_{f:03d}.exr").unlink(missing_ok=True)
        ao_tight = np.where(deck_hit, np.clip(dao_rgba[:, :, 0], 0.0, 1.0), 1.0)  # 0.24m shoe sole
        ao_mid = np.where(deck_hit, np.clip(dao_rgba[:, :, 1], 0.0, 1.0), 1.0)    # 0.58m stance
        ao_broad = np.where(deck_hit, np.clip(dao_rgba[:, :, 2], 0.0, 1.0), 1.0)  # 1.15m body

        # Pack exact shadow components into compact RGB8 PNG:
        #   R = (1 - r_sun) directional sun cast shadow
        #   G = (1 - ao_tight) tight shoe-sole contact AO
        #   B = (1 - 0.65*ao_mid - 0.35*ao_broad) soft stance AO
        sh_rgb = np.zeros((r_sun.shape[0], r_sun.shape[1], 3), dtype=np.uint8)
        sh_rgb[:, :, 0] = np.clip(np.rint((1.0 - r_sun) * 255.0), 0, 255).astype(np.uint8)
        sh_rgb[:, :, 1] = np.clip(np.rint((1.0 - ao_tight) * 255.0), 0, 255).astype(np.uint8)
        sh_rgb[:, :, 2] = np.clip(np.rint((1.0 - (0.65 * ao_mid + 0.35 * ao_broad)) * 255.0), 0, 255).astype(np.uint8)
        write_png_rgb_u8(sh_rgb, dyn_dir / f"deck_shadow_f{f:03d}.png")

        # Restore sun & world
        key_sun.data.energy = orig_sun_e; key_sun.data.angle = orig_sun_a; key_sun.data.color = orig_sun_c
        if bg:
            bg.inputs[1].default_value = orig_bg_s
        jetty_deck.data.materials.clear()
        for mm in saved_deck_mats:
            jetty_deck.data.materials.append(mm)

        frame_telemetry[f"f{f:03d}"] = {
            "world_frame": f,
            "worker_raw_roi_px": n_w,
            "crate_raw_roi_px": n_c,
            "crate_asset_frame": 136 if f >= 136 else f,
            "foot_l_min_z_m": round(float(foot_l_z), 4),
            "foot_r_min_z_m": round(float(foot_r_z), 4),
            "min_shoe_clearance_above_deck_m": round(float(min(foot_l_z, foot_r_z) - 1.500), 4),
            "crate_world_xyz": [round(float(v), 4) for v in crate_obj.matrix_world.translation],
        }
        print(f"  f{f:03d}: worker_px={n_w:4d}, crate_px={n_c:4d}, shoes_z=({foot_l_z:.3f}, {foot_r_z:.3f}) m", flush=True)

    # Merge telemetry cleanly if re-running for additional frames
    tel_path = out_dir / "data/m4b_blender_render_meta.json"
    tel_path.parent.mkdir(parents=True, exist_ok=True)
    prev = json.loads(tel_path.read_text()) if tel_path.exists() else {}
    merged_frames = prev.get("frames", {})
    merged_frames.update(frame_telemetry)
    timing_log["dynamic_frames_rendered_this_run"] = len(frames)
    timing_log["dynamic_render_sec_this_run"] = round(time.time() - t_dyn, 2)
    timing_log["total_sec_this_run"] = round(time.time() - t0_all, 2)
    meta_out = {
        "schema": "starfire_m4b_blender_render_meta_v1",
        "camera": "Cam_M4_Shelter",
        "resolution": [IMG_W, IMG_H],
        "fps": 24,
        "dyn_roi_xywh": DYN_ROI,
        "ship_unique_poses_f111_161": 1,
        "crate_settled_from_frame": 136,
        "sun_dir_world": list(SUN_DIR_VEC),
        "timing_last_run": timing_log,
        "frames": dict(sorted(merged_frames.items())),
    }
    tel_path.write_text(json.dumps(meta_out, indent=2, ensure_ascii=False) + "\n")
    try:
        tmp_dir.rmdir()
    except OSError:
        pass
    print(f"STEP 1 BLENDER RENDER COMPLETE in {timing_log['total_sec_this_run']}s ({len(frames)} dynamic frames)!")


if __name__ == "__main__":
    main()
