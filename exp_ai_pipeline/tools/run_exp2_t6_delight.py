#!/usr/bin/env python3
"""
Experiment 2 (T6): Crisp High-Frequency Delighting (CrispAlbedo) +
Semantically Enhanced PBR Material & Lighting Assets for Starfire L2 Bronze Land.

Strict isolation:
  READ-ONLY on:
    - /home/antigravity/upload/2a9f4ce5-e767-46c3-9f8f-a8c63fefd719/
    - assets/scenes_e/bronze_land/
    - exp_concept_proxy/assets/l2/
    - exp_concept_proxy/tools/fit_proxy_l2.py
  WRITES ONLY to:
    - exp_ai_pipeline/exp2_t6_relight/
    - /tmp/exp2_work/

Usage:
  python3 exp_ai_pipeline/tools/run_exp2_t6_delight.py
"""

import importlib.util
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

IN_BLENDER = "--blender-normal-worker" in sys.argv
IMG_W = 1344
IMG_H = 756

# =============================================================================
# BLENDER 4.0 WORKER: FAST 4-SPP CAMERA-SPACE 3D PROXY MACRO NORMAL PASS
# =============================================================================
if IN_BLENDER:
    import bpy
    import bmesh
    from mathutils import Vector, Euler

    def load_fit_proxy_module(fit_script_path: Path):
        # Load fit_proxy_l2.py READ-ONLY up to the SYSTEM PYTHON DRIVER marker so
        # Blender's bundled Python never tries to import cv2/PIL, while reusing the
        # exact 3D proxy mesh builders & camera math with zero duplication.
        import types
        src = fit_script_path.read_text(encoding="utf-8")
        marker = "# SYSTEM PYTHON DRIVER"
        cut = src.find(marker)
        if cut == -1:
            raise RuntimeError("Could not find SYSTEM PYTHON DRIVER marker in fit_proxy_l2.py")
        blender_src = src[:cut]
        added = False
        if "--blender-worker" not in sys.argv:
            sys.argv.append("--blender-worker")
            added = True
        mod = types.ModuleType("fit_proxy_l2_mod")
        mod.__file__ = str(fit_script_path)
        exec(compile(blender_src, str(fit_script_path), "exec"), mod.__dict__)
        if added:
            sys.argv.remove("--blender-worker")
        return mod

    def create_camera_normal_material(name="CameraSpaceNormalMat"):
        """
        Encode world surface normal transformed into Blender Camera space:
          +X = screen right, +Y = screen up (OpenGL), +Z = toward camera (-fwd).
        Neutral camera-facing normal (0, 0, 1) encodes to RGB (0.5, 0.5, 1.0) -> (128, 128, 255).
        Flips backfacing polygons so every visible triangle faces the viewer (Nz > 0).
        """
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()

        geom = nt.nodes.new("ShaderNodeNewGeometry")

        # Flip normal if backfacing
        neg = nt.nodes.new("ShaderNodeVectorMath")
        neg.operation = "SCALE"
        neg.inputs["Scale"].default_value = -1.0
        nt.links.new(geom.outputs["Normal"], neg.inputs[0])

        mix_bf = nt.nodes.new("ShaderNodeMix")
        mix_bf.data_type = "VECTOR"
        nt.links.new(geom.outputs["Backfacing"], mix_bf.inputs["Factor"])
        nt.links.new(geom.outputs["Normal"], mix_bf.inputs["A"])
        nt.links.new(neg.outputs["Vector"], mix_bf.inputs["B"])

        # World -> Camera space (Blender camera: +X right, +Y up, +Z toward viewer)
        vxf = nt.nodes.new("ShaderNodeVectorTransform")
        vxf.vector_type = "NORMAL"
        vxf.convert_from = "WORLD"
        vxf.convert_to = "CAMERA"
        nt.links.new(mix_bf.outputs["Result"], vxf.inputs["Vector"])

        norm = nt.nodes.new("ShaderNodeVectorMath")
        norm.operation = "NORMALIZE"
        nt.links.new(vxf.outputs["Vector"], norm.inputs[0])

        # Encode [-1, 1] -> [0, 1]
        mul_add = nt.nodes.new("ShaderNodeVectorMath")
        mul_add.operation = "MULTIPLY_ADD"
        mul_add.inputs[1].default_value = (0.5, 0.5, 0.5)
        mul_add.inputs[2].default_value = (0.5, 0.5, 0.5)
        nt.links.new(norm.outputs["Vector"], mul_add.inputs[0])

        emi = nt.nodes.new("ShaderNodeEmission")
        emi.inputs["Strength"].default_value = 1.0
        nt.links.new(mul_add.outputs["Vector"], emi.inputs["Color"])

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(emi.outputs["Emission"], out.inputs["Surface"])
        return mat

    def apply_selective_smooth_shading(obj, max_angle_deg=48.0):
        """
        Smooth-shade curved geometry (golden dome, columns, braziers, arch vaults)
        while preserving crisp hard edges on architectural walls and rooftops.
        """
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        rad_thr = math.radians(max_angle_deg)
        for f in bm.faces:
            # Mark face smooth if at least one adjacent edge has small dihedral angle
            has_smooth_neighbor = False
            for e in f.edges:
                if len(e.link_faces) == 2:
                    ang = e.calc_face_angle(math.pi)
                    if ang < rad_thr:
                        has_smooth_neighbor = True
                        break
            f.smooth = has_smooth_neighbor
        bm.to_mesh(me)
        bm.free()
        # Use Blender 4.0 auto-smooth / edge-split modifier for clean hard/soft boundary!
        mod = obj.modifiers.new(name="EdgeSplitSmooth", type="EDGE_SPLIT")
        mod.split_angle = rad_thr
        mod.use_edge_angle = True
        mod.use_edge_sharp = False

    def run_blender_normal_worker(job_path: str):
        with open(job_path) as f:
            job = json.load(f)

        fp = load_fit_proxy_module(Path(job["fit_proxy_path"]))
        fp.clear_scene()

        cam = job["camera"]
        tf = job["fit_offsets"]
        col = bpy.context.scene.collection
        mat = create_camera_normal_material()

        fp.build_terrain_and_river(job, cam, mat, col)
        fp.build_wonder(cam, tf["wonder"], mat, col)
        fp.build_citadel(cam, tf["citadel"], mat, col)
        fp.build_quarry(cam, tf["quarry"], mat, col)
        fp.build_farm(cam, tf["farm"], mat, col)
        fp.build_foundry(cam, tf["foundry"], mat, col)
        fp.build_bridge(cam, tf["bridge"], mat, col)
        fp.build_harbor(cam, tf["harbor"], mat, col)

        # Smooth-shade curved architectural elements (golden dome, arch vaults, braziers, haystacks)
        for obj in bpy.context.scene.objects:
            if obj.type == "MESH" and obj.name in (
                "L2_Wonder_SunTemple",
                "L2_Bridge_Body_Arches",
                "L2_Bridge_Parapet_Braziers",
                "L2_Farm_Terraces",
            ):
                apply_selective_smooth_shading(obj, max_angle_deg=48.0)

        fp.setup_camera_and_render(cam, samples=int(job.get("samples", 4)), is_id_pass=False)
        scene = bpy.context.scene

        # Background sky -> neutral flat camera-facing normal (0.5, 0.5, 1.0)
        world = scene.world
        wnt = world.node_tree
        wnt.nodes.clear()
        bg = wnt.nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value = (0.5, 0.5, 1.0, 1.0)
        bg.inputs["Strength"].default_value = 1.0
        wout = wnt.nodes.new("ShaderNodeOutputWorld")
        wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

        scene.use_nodes = False
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_depth = "16"
        scene.render.image_settings.compression = 15

        # Pass 1: Clean un-stepped bare valley terrain ONLY (ID==1) -> ZERO rectangular recess ridges!
        for obj in bpy.context.scene.objects:
            if obj.type == "MESH":
                obj.hide_render = (obj.name != "L2_Terrain_Wild")
        scene.render.film_transparent = False
        scene.render.image_settings.color_mode = "RGB"
        scene.render.filepath = job["out_terr_png"]
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[BlenderNormal] Pass 1 (clean valley terrain) rendered in {time.time()-t0:.2f}s")

        # Pass 2: Architectural 3D proxies ONLY (ID >= 3) with alpha transparency -> ZERO terrain intersection!
        for obj in bpy.context.scene.objects:
            if obj.type == "MESH":
                obj.hide_render = (obj.pass_index < 3)
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.filepath = job["out_arch_png"]
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[BlenderNormal] Pass 2 (architectural proxies) rendered in {time.time()-t1:.2f}s")

    if __name__ == "__main__":
        idx = sys.argv.index("--blender-normal-worker")
        run_blender_normal_worker(sys.argv[idx + 1])
        sys.exit(0)


# =============================================================================
# SYSTEM PYTHON PIPELINE (cv2, numpy, PIL)
# =============================================================================
import cv2
import numpy as np
from PIL import Image

UPLOAD_DIR = Path("/home/antigravity/upload/2a9f4ce5-e767-46c3-9f8f-a8c63fefd719")
WORK_DIR = Path("/tmp/exp2_work")

ID_NAMES = {
    0: "Sky",
    1: "WildTerrain",
    2: "River",
    3: "Quarry",
    4: "Farm",
    5: "Citadel",
    6: "Foundry",
    7: "BridgeBody_Harbor",
    8: "SunTemple",
    9: "BridgeParapet_Braziers",
}


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, None)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def soft_highlight_compress(x_lin: np.ndarray, knee: float = 0.80, ceil: float = 0.985) -> np.ndarray:
    over = np.maximum(x_lin - knee, 0.0)
    span = ceil - knee
    return np.where(x_lin <= knee, x_lin, knee + span * (over / (over + span)))


def srgb_luminance(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def laplacian_variance(rgb_u8: np.ndarray, mask: np.ndarray = None) -> float:
    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float64)
    lap = cv2.Laplacian(gray, cv2.CV_64F, ksize=3)
    if mask is not None:
        return float(np.var(lap[mask]))
    return float(np.var(lap))


def save_webp(arr: np.ndarray, path: Path, lossless: bool = False, quality: int = 94):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "L" if arr.ndim == 2 else ("RGBA" if arr.shape[2] == 4 else "RGB")
    img = Image.fromarray(arr.astype(np.uint8), mode=mode)
    if lossless:
        img.save(str(path), format="WEBP", lossless=True, quality=100, method=6)
    else:
        img.save(str(path), format="WEBP", lossless=False, quality=quality, method=6)


def compose_l2_painting_and_emissive(repo_root: Path):
    """Compose exact 6-zone Stage-2 L2 Original (1344x756) + 6-zone Emissive + pointLights."""
    sc_dir = repo_root / "assets/scenes_e/bronze_land"
    man = json.loads((sc_dir / "scene_manifest.json").read_text())

    base_rgb = np.asarray(Image.open(sc_dir / "base_wild.webp").convert("RGB"), dtype=np.float32)
    comp_rgb = base_rgb.copy()

    base_emi = np.asarray(Image.open(sc_dir / "base_wild_emissive.webp").convert("RGB"), dtype=np.float32)
    comp_emi = base_emi.copy()

    zones = sorted(man["zones"], key=lambda z: (z["zOrder"], z["id"]))
    zone_alphas = {}
    for z in zones:
        r = z["rect"]
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]

        z_rgba = np.asarray(Image.open(sc_dir / z["assets"]["albedo"]).convert("RGBA"), dtype=np.float32)
        a = z_rgba[..., 3:4] / 255.0
        comp_rgb[y:y+h, x:x+w] = comp_rgb[y:y+h, x:x+w] * (1.0 - a) + z_rgba[..., :3] * a

        z_emi_rgba = np.asarray(Image.open(sc_dir / z["assets"]["emissive"]).convert("RGBA"), dtype=np.float32)
        ea = z_emi_rgba[..., 3:4] / 255.0
        # Emissive overlays cleanly over base zones; preserve additive glow across overlapping zones
        blended_emi = comp_emi[y:y+h, x:x+w] * (1.0 - ea) + z_emi_rgba[..., :3] * ea
        comp_emi[y:y+h, x:x+w] = np.maximum(blended_emi, z_emi_rgba[..., :3] * ea)

        full_a = np.zeros((IMG_H, IMG_W), dtype=np.float32)
        full_a[y:y+h, x:x+w] = a[..., 0]
        zone_alphas[z["id"]] = full_a

    # Build t6_lights.json: extract all point lights from scene_manifest.json.
    # Note: In Stage-2 L2 with wonder_bronze active, wonder_bronze replaces center's 2 old temple braziers
    # at (0.435, 0.171) and (0.532, 0.173) with its 4 upgraded braziers, while center's citadel window remains.
    all_raw_lights = []
    active_lights = []
    for z in zones:
        zid = z["id"]
        for li, pl in enumerate(z.get("pointLights", [])):
            entry = {
                "id": f"{zid}_{pl['kind']}_{li}",
                "zoneId": zid,
                "u": float(pl["u"]),
                "v": float(pl["v"]),
                "radius": float(pl["radius"]),
                "color": [float(c) for c in pl["color"]],
                "intensity": float(pl["intensity"]),
                "flicker": float(pl["flicker"]),
                "kind": str(pl["kind"]),
            }
            all_raw_lights.append(entry)
            # Deduplicate center's superseded braziers when wonder_bronze is active
            if zid == "center" and pl["kind"] == "brazier":
                continue
            active_lights.append(entry)

    lights_payload = {
        "sceneId": "bronze_land_l2_stage2",
        "resolution": [IMG_W, IMG_H],
        "sourceManifest": "assets/scenes_e/bronze_land/scene_manifest.json",
        "activeCount": len(active_lights),
        "rawManifestCount": len(all_raw_lights),
        "note": (
            "Active Stage-2 L2 point lights (all 6 zones built). "
            "Two center-zone braziers at (0.435,0.171) and (0.532,0.173) superseded by wonder_bronze's "
            "upgraded braziers are deduplicated from `lights` and preserved in `allManifestLights`."
        ),
        "lights": active_lights,
        "allManifestLights": all_raw_lights,
    }

    orig_u8 = np.clip(np.round(comp_rgb), 0, 255).astype(np.uint8)
    emi_u8 = np.clip(np.round(comp_emi), 0, 255).astype(np.uint8)
    return orig_u8, emi_u8, lights_payload, man, zone_alphas


def build_clean_terrain_bin_for_normals(fp_sys, data: dict, cam: dict, work_dir: Path) -> str:
    """
    Build smoothly filtered valley terrain grid from base_wild_depth WITHOUT any
    rectangular building-recess boxes (used in shadow fitting only), so ID==1
    terrain normals are silky organic valley cliffs & slopes with zero step seams.
    """
    import struct
    H, W = IMG_H, IMG_W
    wild_mask = data["cut_masks"][..., 0] >= 128
    d_clean = data["base_depth"].copy()

    z_plane = np.zeros(H, dtype=np.float32)
    for y in range(H):
        _, t = fp_sys.unproject_to_world_z(cam, W * 0.5, float(y), 0.0)
        z_plane[y] = t
    d_plane = np.clip(np.log(np.maximum(z_plane / 81.0, 1.05)) / 2.15, 0.08, 0.85)[:, None]
    spike = (np.arange(H)[:, None] > 520) & (d_clean > d_plane + 0.14)
    if spike.any():
        d_clean = np.where(spike, d_plane, d_clean)

    # Strong painterly macro smoothing so boulders/foliage depth noise never turns into blobby normal rings
    d_u8 = np.clip(d_clean * 255.0, 0, 255).astype(np.float32)
    d_filt = cv2.bilateralFilter(d_u8, 13, 28.0, 10.0) / 255.0
    d_filt = cv2.GaussianBlur(d_filt, (25, 25), 6.5)

    step = 4
    gw = W // step + 1
    gh = H // step + 1
    xs_t = np.zeros((gh, gw), dtype=np.float32)
    ys_t = np.zeros((gh, gw), dtype=np.float32)
    zs_t = np.zeros((gh, gw), dtype=np.float32)
    val_t = np.zeros((gh, gw), dtype=np.uint8)

    ridge_y = np.full(W, H, dtype=np.int32)
    for x in range(W):
        col_y = np.where(wild_mask[:, x])[0]
        if len(col_y):
            ridge_y[x] = int(col_y[0])

    for j in range(gh):
        py_nom = min(H - 1, j * step)
        for i in range(gw):
            px = min(W - 1, i * step)
            ry = ridge_y[px]
            if py_nom < ry:
                if py_nom + step >= ry + 1 and ry + 1 < H:
                    py = ry + 1
                else:
                    continue
            else:
                py = py_nom
            if not wild_mask[py, px]:
                continue
            zc = fp_sys.depth_to_zcam(d_filt[py, px])
            X, Y, Z = fp_sys.unproject_px(cam, float(px), float(py), zc)
            xs_t[j, i] = X
            ys_t[j, i] = Y
            zs_t[j, i] = Z
            val_t[j, i] = 1

    out_bin = work_dir / "terrain_grid_clean_normals.bin"
    with open(out_bin, "wb") as f:
        f.write(struct.pack("<ii", gw, gh))
        f.write(xs_t.tobytes())
        f.write(ys_t.tobytes())
        f.write(zs_t.tobytes())
        f.write(val_t.tobytes())
    return str(out_bin)


def render_blender_macro_normals(repo_root: Path, work_dir: Path, obj_id: np.ndarray) -> np.ndarray:
    """Invoke Blender 4.0 worker reusing fit_proxy_l2 geometry & l2_proxy_meta fitOffsets."""
    fit_script = repo_root / "exp_concept_proxy/tools/fit_proxy_l2.py"
    meta_path = repo_root / "exp_concept_proxy/assets/l2/l2_proxy_meta.json"
    meta = json.loads(meta_path.read_text())

    spec = importlib.util.spec_from_file_location("fit_proxy_l2_sys", str(fit_script))
    fp_sys = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp_sys)

    data = fp_sys.compose_l2_inputs(repo_root)
    cam = meta["camera"]
    _, river_bin, _ = fp_sys.build_terrain_and_river_binaries(data, cam, work_dir)
    terrain_clean_bin = build_clean_terrain_bin_for_normals(fp_sys, data, cam, work_dir)

    out_terr_png = work_dir / "macro_normal_terr.png"
    out_arch_png = work_dir / "macro_normal_arch.png"
    job = {
        "fit_proxy_path": str(fit_script),
        "camera": cam,
        "fit_offsets": meta["fitOffsets"],
        "terrain_bin": terrain_clean_bin,
        "river_bin": river_bin,
        "samples": 4,
        "out_terr_png": str(out_terr_png),
        "out_arch_png": str(out_arch_png),
    }
    job_path = work_dir / "normal_job.json"
    job_path.write_text(json.dumps(job, indent=2))

    this_script = Path(__file__).resolve()
    cmd = [
        "blender", "--background", "--factory-startup", "--python-exit-code", "1",
        "--python", str(this_script),
        "--", "--blender-normal-worker", str(job_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout[-2000:])
        print(res.stderr[-2000:], file=sys.stderr)
        raise RuntimeError(f"Blender normal worker failed (rc={res.returncode})")
    for line in res.stdout.splitlines():
        if line.startswith("[BlenderNormal]"):
            print(line)

    t16_bgr = cv2.imread(str(out_terr_png), cv2.IMREAD_UNCHANGED)
    a16_bgra = cv2.imread(str(out_arch_png), cv2.IMREAD_UNCHANGED)
    if t16_bgr is None or a16_bgra is None:
        raise RuntimeError("Failed to read rendered terrain/arch normal PNGs")

    t_rgb = cv2.cvtColor(t16_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 65535.0
    a_rgb = cv2.cvtColor(a16_bgra[..., :3], cv2.COLOR_BGR2RGB).astype(np.float32) / 65535.0
    a_cov = a16_bgra[..., 3].astype(np.float32) / 65535.0

    n_terr = t_rgb * 2.0 - 1.0
    n_terr /= np.maximum(np.linalg.norm(n_terr, axis=-1, keepdims=True), 1e-6)
    # Silky valley terrain smoothing (purely on ID==1 layer, never bleeds across buildings!)
    n_terr = cv2.GaussianBlur(n_terr, (9, 9), 2.4)
    n_terr /= np.maximum(np.linalg.norm(n_terr, axis=-1, keepdims=True), 1e-6)

    n_arch = a_rgb * 2.0 - 1.0
    n_arch /= np.maximum(np.linalg.norm(n_arch, axis=-1, keepdims=True), 1e-6)

    # Strictly composite via 0-AA l2_object_id.png (arch takes ID>=3 where covered; terrain takes ID==1)
    use_arch = ((obj_id >= 3) & (a_cov > 0.35))[..., None]
    n_vec = np.where(use_arch, n_arch, n_terr)
    n_vec /= np.maximum(np.linalg.norm(n_vec, axis=-1, keepdims=True), 1e-6)
    return n_vec


def build_crisp_albedo(
    orig_u8: np.ndarray,
    shading_u8: np.ndarray,
    albedo_hs_u8: np.ndarray,
    obj_id: np.ndarray,
    floor_srgb: float = 0.27,
    ref_srgb: float = 0.77,
    chroma_sh_w: float = 0.62,
    lab_w: float = 0.38,
    lab_sig: float = 16.0,
):
    """
    Build CrispAlbedo (1344x756) in linear light:
      1. Edge-preserving bilateral smooth + subtle Gaussian on Marigold shading.png
         so high-frequency brushwork & stone seams are NEVER divided away and
         strong shadow boundaries (bridge parapet lip, watchtower roof) stay halo-free.
      2. Linear-light division I_lin / S_eff_lin with smooth soft-knee floor clamp
         and smooth highlight roll-off above linear 0.80 (zero clipping!).
      3. Low-frequency CIE Lab (a, b) chromaticity de-biasing (sigma=16px, weight=0.38)
         from Marigold albedo_hypersim.png to neutralize baked golden sunset cast
         while preserving 100% of luminance high-frequency texture.
      4. Clean sky preservation on ID==0 with 1.2px feathered horizon transition.
    """
    orig = orig_u8.astype(np.float32) / 255.0
    sh = shading_u8.astype(np.float32) / 255.0
    hs = albedo_hs_u8.astype(np.float32) / 255.0

    # 1. Edge-preserving bilateral filter + light Gaussian on shading
    # Two-pass bilateral keeps flat/textured regions super smooth while snapping cleanly to macro shadow borders!
    sh_b1 = cv2.bilateralFilter(sh, d=11, sigmaColor=0.10, sigmaSpace=5.5)
    sh_b2 = cv2.bilateralFilter(sh_b1, d=9, sigmaColor=0.08, sigmaSpace=4.5)
    sh_sm = cv2.GaussianBlur(sh_b2, (0, 0), 1.1)

    # Combine shading luminance + subtle warm/cool RGB chromaticity
    s_lum = srgb_luminance(sh_sm)[..., None]
    s_mix = (1.0 - chroma_sh_w) * s_lum + chroma_sh_w * sh_sm

    # 2. Smooth soft-knee floor clamp normalized to sunlit reference irradiance -> linear space
    s_eff_srgb = np.sqrt(s_mix * s_mix + floor_srgb * floor_srgb) / math.sqrt(ref_srgb * ref_srgb + floor_srgb * floor_srgb)
    s_eff_lin = np.power(np.maximum(s_eff_srgb, 0.05), 2.2)

    orig_lin = srgb_to_linear(orig)
    div_lin = orig_lin / s_eff_lin
    div_lin = soft_highlight_compress(div_lin, knee=0.80, ceil=0.985)
    div_srgb = np.clip(linear_to_srgb(div_lin), 0.0, 1.0)

    # 3. Low-frequency Lab (a, b) color-temperature de-biasing from albedo_hypersim
    lab_div = cv2.cvtColor(div_srgb.astype(np.float32), cv2.COLOR_RGB2LAB)
    lab_hs = cv2.cvtColor(hs.astype(np.float32), cv2.COLOR_RGB2LAB)
    ab_div_lf = cv2.GaussianBlur(lab_div[..., 1:3], (0, 0), lab_sig)
    ab_hs_lf = cv2.GaussianBlur(lab_hs[..., 1:3], (0, 0), lab_sig)
    ab_delta = ab_hs_lf - ab_div_lf

    lab_out = lab_div.copy()
    lab_out[..., 1:3] = np.clip(lab_div[..., 1:3] + lab_w * ab_delta, -127.0, 127.0)
    debias_srgb = np.clip(cv2.cvtColor(lab_out, cv2.COLOR_LAB2RGB), 0.0, 1.0)

    # 4. Softly feathered sky mask (strictly keep ID == 0 sky clean!)
    sky_f = (obj_id == 0).astype(np.float32)
    sky_blur = cv2.GaussianBlur(sky_f, (5, 5), 1.2)
    land_w = np.clip(1.0 - sky_blur, 0.0, 1.0)[..., None]
    land_w[obj_id == 0] = 0.0

    final_srgb = orig * (1.0 - land_w) + debias_srgb * land_w
    final_u8 = np.clip(np.round(final_srgb * 255.0), 0, 255).astype(np.uint8)
    return final_u8, {
        "floorSrgb": floor_srgb,
        "refSrgb": ref_srgb,
        "chromaShadingWeight": chroma_sh_w,
        "labLowFreqWeight": lab_w,
        "labLowFreqSigmaPx": lab_sig,
        "bilateralParams": "2-pass (d=11,sc=0.10,ss=5.5) -> (d=9,sc=0.08,ss=4.5) + gauss(1.1)",
        "highlightKneeLin": 0.80,
    }


def build_pbr_metallic_and_roughness(
    crisp_u8: np.ndarray,
    orig_u8: np.ndarray,
    obj_id: np.ndarray,
    water_3d_u8: np.ndarray,
    met_raw_u8: np.ndarray,
    rgh_raw_u8: np.ndarray,
    emi_u8: np.ndarray,
):
    """
    Build strictly semantic PBR Metallic and Semantically Enhanced PBR Roughness.

    CRITICAL PITFALL HANDLED:
      Uploaded Marigold `metallicity.png` is actually Roughness-like on outdoor scenes
      (river ~0.18 smoothest, dome ~0.25-0.33, stone bridge ~0.39). It is used ONLY
      as low-weight (w=0.22) per-region normalized spatial modulation for Roughness,
      NEVER for Metallic!
    """
    H, W = obj_id.shape
    yy, xx = np.mgrid[0:H, 0:W]

    orig_f = orig_u8.astype(np.float32) / 255.0
    crisp_f = crisp_u8.astype(np.float32) / 255.0
    hsv_orig = cv2.cvtColor(orig_u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    hue = hsv_orig[..., 0]  # [0..179]
    sat = hsv_orig[..., 1] / 255.0
    val = hsv_orig[..., 2] / 255.0
    emi_max = emi_u8.max(axis=-1).astype(np.float32) / 255.0

    # -------------------------------------------------------------------------
    # 1. STRICTLY SEMANTIC METALLIC MASK
    # -------------------------------------------------------------------------
    metallic = np.zeros((H, W), dtype=np.float32)
    metal_category = np.zeros((H, W), dtype=np.uint8)  # 0=none, 1=golden_dome, 2=bronze_accents

    # 1a. Sun Temple Golden Dome & Spires (ID == 8, dome crown y in [64..95], x in [618..682])
    dome_region = (obj_id == 8) & (xx >= 618) & (xx <= 682) & (yy >= 64) & (yy <= 95)
    warm_gold = (
        (orig_f[..., 0] > 0.34)
        & ((orig_f[..., 0] - orig_f[..., 2]) > 0.14)
        & ((orig_f[..., 1] - orig_f[..., 2]) > 0.06)
        & (hue >= 9.0) & (hue <= 36.0)
        & (sat >= 0.22)
    )
    dome_gold_mask = dome_region & warm_gold
    # Cleanly close shadowed gold rib seams so the golden dome is continuous gleaming metal
    dome_gold_closed = (cv2.morphologyEx(dome_gold_mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0) & dome_region
    dome_soft = cv2.GaussianBlur(dome_gold_closed.astype(np.float32), (3, 3), 0.65) * (obj_id == 8)
    # Metallic intensity 0.75..0.92 driven by gold luminance & saturation
    gold_score = np.clip((val - 0.35) / 0.55 * 0.65 + (sat - 0.25) / 0.55 * 0.35, 0.0, 1.0)
    dome_met_val = 0.75 + 0.17 * gold_score
    dome_active = dome_soft > 0.35
    metallic = np.where(dome_active, dome_met_val, metallic)
    metal_category[dome_active] = 1

    # Subtle golden frieze/trim on top attic right beneath dome (y in [96..106], x in [616..684])
    frieze_region = (obj_id == 8) & (xx >= 616) & (xx <= 684) & (yy >= 96) & (yy <= 106)
    frieze_gold = frieze_region & (orig_f[..., 0] > 0.64) & ((orig_f[..., 0] - orig_f[..., 2]) > 0.28) & (sat > 0.38)
    metallic = np.where(frieze_gold & (metallic < 0.72), 0.76, metallic)
    metal_category[frieze_gold & (metal_category == 0)] = 1

    # 1b. Tight Bronze Brazier Bowls on Sun Temple (ID == 8) & 3-Arch Bridge (ID == 9)
    brazier_spots = [
        # (cx, cy, rx, ry, allowed_id)
        (583, 134, 8, 5, 8),    # Temple left brazier bowl
        (645, 136, 8, 5, 8),    # Temple center brazier bowl
        (716, 135, 8, 5, 8),    # Temple right brazier bowl
        (447, 487, 11, 6, 9),   # Bridge brazier 1 bowl
        (502, 473, 10, 6, 9),   # Bridge brazier 2 bowl
        (658, 529, 12, 7, 9),   # Bridge brazier 3 bowl
        (712, 511, 11, 6, 9),   # Bridge brazier 4 bowl
    ]
    for cx, cy, rx, ry, aid in brazier_spots:
        ell = (((xx - cx) / float(rx)) ** 2 + ((yy - cy) / float(ry)) ** 2) <= 1.0
        # Target dark cast-bronze bowl rim beneath flame (exclude bright stone & pure flame core)
        bowl_col = (orig_f[..., 0] >= orig_f[..., 2] + 0.05) & (val < 0.72) & (emi_max < 0.80)
        bm = (obj_id == aid) & ell & bowl_col
        b_val = 0.46 + 0.16 * np.clip(1.0 - val * 0.7 + sat * 0.4, 0.0, 1.0)
        metallic = np.where(bm & (metallic < 0.40), np.clip(b_val, 0.42, 0.64), metallic)
        metal_category[bm & (metal_category == 0)] = 2

    # 1c. Tight Bronze Foundry Furnace Crucible Rims & Anvils (ID == 6)
    foundry_spots = [
        (246, 422, 11, 8),   # Furnace 1 bronze crucible / molten trough rim
        (327, 397, 9, 7),    # Furnace 2 hearth rim
        (456, 421, 9, 7),    # Furnace 3 hearth rim
        (293, 429, 8, 5),    # Anvil 1
        (478, 432, 8, 5),    # Anvil 2
    ]
    for cx, cy, rx, ry in foundry_spots:
        ell = (((xx - cx) / float(rx)) ** 2 + ((yy - cy) / float(ry)) ** 2) <= 1.0
        f_col = (
            ((orig_f[..., 0] - orig_f[..., 2]) > 0.18)
            & ((emi_max > 0.12) | ((val < 0.48) & (sat > 0.30)))
            & (emi_max < 0.85)
        )
        fm = (obj_id == 6) & ell & f_col
        f_val = 0.42 + 0.22 * np.clip(sat * 0.65 + emi_max * 0.55, 0.0, 1.0)
        metallic = np.where(fm & (metallic < 0.40), np.clip(f_val, 0.40, 0.65), metallic)
        metal_category[fm & (metal_category == 0)] = 2

    # HARD ZERO GATE: land, stone, foliage, river water (ID==2), sky (ID==0) STRICTLY 0.0!
    strict_zero_ids = np.isin(obj_id, [0, 1, 2, 3, 4, 5, 7])
    metallic[strict_zero_ids] = 0.0
    metal_category[strict_zero_ids] = 0
    metallic_u8 = np.clip(np.round(metallic * 255.0), 0, 255).astype(np.uint8)

    # -------------------------------------------------------------------------
    # 2. SEMANTICALLY ENHANCED PBR ROUGHNESS (with w=0.22 Marigold spatial mod)
    # -------------------------------------------------------------------------
    met_f = met_raw_u8.astype(np.float32) / 255.0
    rgh_f = rgh_raw_u8.astype(np.float32) / 255.0
    met_sm = cv2.GaussianBlur(met_f, (5, 5), 1.2)

    region_masks = {
        "sky":           (obj_id == 0),
        "river":         (obj_id == 2),
        "golden_dome":   (metal_category == 1),
        "bronze_metal":  (metal_category == 2),
        "stone_bridge":  ((obj_id == 7) | (obj_id == 9)) & (metal_category == 0),
        "stone_citadel": (obj_id == 5),
        "stone_temple":  (obj_id == 8) & (metal_category == 0),
        "quarry":        (obj_id == 3),
        "farm":          (obj_id == 4),
        "foundry_base":  (obj_id == 6) & (metal_category == 0),
        "terrain":       (obj_id == 1),
    }

    rgh_params = {
        # label: (base_r, lo, hi, allow_mod)
        "sky":           (1.00, 1.00, 1.00, False),
        "river":         (0.08, 0.06, 0.10, True),
        "golden_dome":   (0.27, 0.24, 0.31, True),
        "bronze_metal":  (0.29, 0.25, 0.33, True),
        "stone_bridge":  (0.81, 0.77, 0.85, True),
        "stone_citadel": (0.82, 0.78, 0.86, True),
        "stone_temple":  (0.80, 0.76, 0.84, True),
        "quarry":        (0.86, 0.83, 0.90, True),
        "farm":          (0.88, 0.85, 0.92, True),
        "foundry_base":  (0.86, 0.83, 0.90, True),
        "terrain":       (0.89, 0.85, 0.92, True),
    }

    w_mod = 0.22  # Low-weight fusion of uploaded metallicity.png spatial smoothness variation
    roughness = np.full((H, W), 0.88, dtype=np.float32)

    for rname, (base_r, lo, hi, allow_mod) in rgh_params.items():
        m = region_masks[rname]
        if not np.any(m):
            continue
        if not allow_mod:
            roughness[m] = base_r
            continue
        vals = met_sm[m]
        p10 = float(np.percentile(vals, 10))
        iqr_span = max(float(np.percentile(vals, 90)) - p10, 0.06)
        mapped = lo + (hi - lo) * np.clip((met_sm[m] - p10) / iqr_span, 0.0, 1.0)
        r_vals = (1.0 - w_mod) * base_r + w_mod * mapped
        roughness[m] = np.clip(r_vals, lo, hi)

    # Subtle shoreline anti-aliasing with l2_water_mask_3d.webp R channel ONLY along immediate 1px water border
    w3d_r = water_3d_u8[..., 0].astype(np.float32) / 255.0
    water_edge = (w3d_r > 0.10) & (w3d_r < 0.95) & (obj_id != 0) & (metal_category == 0)
    roughness[water_edge] = roughness[water_edge] * (1.0 - w3d_r[water_edge]) + 0.08 * w3d_r[water_edge]

    # Re-enforce strict sky = 1.0 and river interior bounds
    roughness[obj_id == 0] = 1.0
    roughness[obj_id == 2] = np.clip(roughness[obj_id == 2], 0.06, 0.10)
    roughness_u8 = np.clip(np.round(roughness * 255.0), 0, 255).astype(np.uint8)

    # Gather comprehensive per-region stats for raw metallicity.png, raw roughness.png, and final PBR maps
    pitfall_stats = {}
    for pid in range(10):
        m = obj_id == pid
        pitfall_stats[f"ID_{pid}_{ID_NAMES[pid]}"] = {
            "pixels": int(m.sum()),
            "rawMarigoldMetallicityMean": round(float(met_f[m].mean()), 4),
            "rawMarigoldMetallicityP10": round(float(np.percentile(met_f[m], 10)), 4),
            "rawMarigoldMetallicityP90": round(float(np.percentile(met_f[m], 90)), 4),
            "rawMarigoldRoughnessMean": round(float(rgh_f[m].mean()), 4),
            "finalPbrRoughnessMean": round(float(roughness[m].mean()), 4),
            "finalPbrRoughnessMin": round(float(roughness[m].min()), 4),
            "finalPbrRoughnessMax": round(float(roughness[m].max()), 4),
            "finalPbrMetallicMean": round(float(metallic[m].mean()), 4),
            "finalPbrMetallicMax": round(float(metallic[m].max()), 4),
            "finalPbrMetallicActivePx": int((metallic_u8[m] > 0).sum()),
        }

    # Add semantic sub-region stats (Golden Dome & Bronze Accents)
    for sub_name, sub_mask in [("SubRegion_GoldenDome", metal_category == 1), ("SubRegion_BronzeAccents", metal_category == 2)]:
        if np.any(sub_mask):
            pitfall_stats[sub_name] = {
                "pixels": int(sub_mask.sum()),
                "rawMarigoldMetallicityMean": round(float(met_f[sub_mask].mean()), 4),
                "rawMarigoldRoughnessMean": round(float(rgh_f[sub_mask].mean()), 4),
                "finalPbrRoughnessMean": round(float(roughness[sub_mask].mean()), 4),
                "finalPbrRoughnessMin": round(float(roughness[sub_mask].min()), 4),
                "finalPbrRoughnessMax": round(float(roughness[sub_mask].max()), 4),
                "finalPbrMetallicMean": round(float(metallic[sub_mask].mean()), 4),
                "finalPbrMetallicMin": round(float(metallic[sub_mask].min()), 4),
                "finalPbrMetallicMax": round(float(metallic[sub_mask].max()), 4),
            }

    return roughness_u8, metallic_u8, metal_category, pitfall_stats


def rnm_blend(n1: np.ndarray, n2: np.ndarray) -> np.ndarray:
    """Reoriented Normal Mapping (RNM) blending of base macro normal n1 and micro detail normal n2."""
    t = n1.copy()
    t[..., 2] += 1.0
    u = n2.copy()
    u[..., 0] = -u[..., 0]
    u[..., 1] = -u[..., 1]
    dot_tu = np.sum(t * u, axis=-1, keepdims=True)
    r = t * dot_tu - u * t[..., 2:3]
    r_len = np.linalg.norm(r, axis=-1, keepdims=True)
    return r / np.maximum(r_len, 1e-6)


def build_pbr_normal(
    n_macro_3d: np.ndarray,
    crisp_u8: np.ndarray,
    obj_id: np.ndarray,
    metal_category: np.ndarray,
):
    """
    Fuse real Blender 3D proxy macro camera-space normals with high-frequency
    Sobel masonry/impasto micro-normals from CrispAlbedo via RNM blending.

    Convention (OpenGL camera/tangent space):
      +X = right (R > 128), +Y = up (G > 128), +Z = toward camera (B > 128).
      Neutral flat normal = (0, 0, 1) -> RGB (128, 128, 255).
      Sky (ID==0) and River Water (ID==2) strictly flat (128, 128, 255).
    """
    H, W = obj_id.shape

    # 1. Clean & smooth macro 3D normals per region:
    #    - Terrain (ID==1): gentle bilateral smooth to eliminate 4px depth-mesh quad facets
    #      while preserving grand cliff ridges.
    #    - Architecture (ID>=3): light edge-preserving polish so planar walls stay crisp.
    n_macro = n_macro_3d.copy().astype(np.float32)
    # Ensure front-facing hemisphere (+Z toward camera)
    n_macro[..., 2] = np.maximum(n_macro[..., 2], 0.14)
    n_macro /= np.maximum(np.linalg.norm(n_macro, axis=-1, keepdims=True), 1e-6)

    # Smooth terrain macro normals
    n_terr_sm = cv2.bilateralFilter(n_macro, d=9, sigmaColor=0.22, sigmaSpace=6.0)
    n_terr_sm = cv2.GaussianBlur(n_terr_sm, (7, 7), 1.8)
    n_terr_sm /= np.maximum(np.linalg.norm(n_terr_sm, axis=-1, keepdims=True), 1e-6)

    terr_mask = (obj_id == 1)[..., None]
    n_macro = np.where(terr_mask, n_terr_sm, n_macro)

    # Temper macro tilt gently (weight=0.78 on XY, blend Z toward +1) so horizontal
    # roadways/terraces viewed at 10-deg camera pitch maintain healthy +Z (>0.28) for
    # WebGL2 2.5D PBR relighting without grazing artifacts, while Golden Dome keeps 0.90!
    xy_scale = np.full((H, W, 1), 0.78, dtype=np.float32)
    xy_scale[metal_category == 1] = 0.92  # Rich spherical curvature on Sun Temple Golden Dome!
    xy_scale[obj_id == 1] = 0.70          # Painterly soft rolling valley terrain macro normals

    n_macro_t = np.empty_like(n_macro)
    n_macro_t[..., 0:2] = n_macro[..., 0:2] * xy_scale
    n_macro_t[..., 2] = np.maximum(n_macro[..., 2] * xy_scale[..., 0] + (1.0 - xy_scale[..., 0]) * 1.0, 0.20)
    n_macro_t /= np.maximum(np.linalg.norm(n_macro_t, axis=-1, keepdims=True), 1e-6)

    # 2. High-frequency Sobel masonry/impasto micro-normals from CrispAlbedo
    #    Using high-pass luminance (L - Gaussian(L, sigma=6)) prevents any low-freq
    #    albedo patch or residual shading from creating false macro bumps!
    crisp_f = crisp_u8.astype(np.float32) / 255.0
    lum = srgb_luminance(crisp_f)
    lum_lf = cv2.GaussianBlur(lum, (0, 0), 6.0)
    h_hf = lum - lum_lf
    # Tiny 0.5px anti-alias pre-filter to suppress single-pixel JPEG/WebP grain
    h_hf = cv2.GaussianBlur(h_hf, (3, 3), 0.55)

    # Multi-scale Sobel (ksize=3 crisp mortar seams + ksize=5 stone block faces)
    dx3 = cv2.Sobel(h_hf, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    dy3 = cv2.Sobel(h_hf, cv2.CV_32F, 0, 1, ksize=3) / 8.0
    dx5 = cv2.Sobel(h_hf, cv2.CV_32F, 1, 0, ksize=5) / 64.0
    dy5 = cv2.Sobel(h_hf, cv2.CV_32F, 0, 1, ksize=5) / 64.0
    dx = 0.65 * dx3 + 0.35 * dx5
    dy = 0.65 * dy3 + 0.35 * dy5

    # Per-region semantic micro-relief strength
    k_micro = np.full((H, W), 1.4, dtype=np.float32)
    k_micro[obj_id == 1] = 1.45  # Cliff faces & impasto brushwork
    k_micro[obj_id == 3] = 1.85  # Quarry cut rock
    k_micro[obj_id == 4] = 1.25  # Terraced wheat & stone aqueduct
    k_micro[obj_id == 5] = 2.20  # Citadel ashlar stone walls
    k_micro[obj_id == 6] = 1.90  # Foundry furnace brickwork & timber
    k_micro[obj_id == 7] = 2.35  # 3-Arch bridge masonry & watchtower!
    k_micro[obj_id == 8] = 2.00  # Sun temple colonnade & stone steps
    k_micro[obj_id == 9] = 2.25  # Bridge parapet stones
    k_micro[metal_category == 1] = 0.85  # Smooth hammered ribs on golden dome
    k_micro[metal_category == 2] = 1.10  # Cast bronze braziers
    k_micro[(obj_id == 0) | (obj_id == 2)] = 0.0

    # OpenGL camera/tangent space sign convention:
    # +X right -> nx = -dh/dx; +Y up (opposite image row y) -> ny = +dh/dy_img; +Z out -> nz = 1.0
    nx_m = -dx * k_micro
    ny_m = +dy * k_micro
    nz_m = np.ones((H, W), dtype=np.float32)
    n_micro = np.stack([nx_m, ny_m, nz_m], axis=-1)
    n_micro /= np.maximum(np.linalg.norm(n_micro, axis=-1, keepdims=True), 1e-6)

    # 3. RNM Normal Fusion
    n_fused = rnm_blend(n_macro_t, n_micro)
    n_fused[..., 2] = np.maximum(n_fused[..., 2], 0.12)
    n_fused /= np.maximum(np.linalg.norm(n_fused, axis=-1, keepdims=True), 1e-6)

    # Encode [-1, 1] -> [0, 255] with exact neutral (0, 0, 1) -> (128, 128, 255)
    n_u8 = np.empty((H, W, 3), dtype=np.uint8)
    n_u8[..., 0] = np.clip(np.round(n_fused[..., 0] * 127.0 + 128.0), 0, 255).astype(np.uint8)
    n_u8[..., 1] = np.clip(np.round(n_fused[..., 1] * 127.0 + 128.0), 0, 255).astype(np.uint8)
    n_u8[..., 2] = np.clip(np.round(n_fused[..., 2] * 127.0 + 128.0), 0, 255).astype(np.uint8)

    # Strict flat (128, 128, 255) on River Water (ID==2) and Sky (ID==0)
    flat_mask = (obj_id == 0) | (obj_id == 2)
    n_u8[flat_mask] = (128, 128, 255)

    # Also return macro-only encoded for diagnostics
    n_mac_u8 = np.stack([
        np.clip(np.round(n_macro_t[..., 0] * 127.0 + 128.0), 0, 255),
        np.clip(np.round(n_macro_t[..., 1] * 127.0 + 128.0), 0, 255),
        np.clip(np.round(n_macro_t[..., 2] * 127.0 + 128.0), 0, 255),
    ], axis=-1).astype(np.uint8)
    n_mac_u8[flat_mask] = (128, 128, 255)

    return n_u8, n_mac_u8


def render_diagnostic_boards(
    work_dir: Path,
    orig_u8: np.ndarray,
    hs_u8: np.ndarray,
    crisp_u8: np.ndarray,
    rgh_u8: np.ndarray,
    met_u8: np.ndarray,
    nrm_u8: np.ndarray,
    nrm_mac_u8: np.ndarray,
    emi_u8: np.ndarray,
    obj_id: np.ndarray,
    shad_am_u8: np.ndarray,
    shad_pm_u8: np.ndarray,
    lights_payload: dict,
):
    """Save 200% zoomed 3-way sharpness strip, PBR channel board, and synthetic PBR relight check."""
    # 1. 200% Zoomed 3-Way Sharpness Strip (Original vs Raw albedo_hypersim vs CrispAlbedo)
    crops = [
        ("1. Bridge Arch & Masonry", (420, 465, 720, 635)),
        ("2. Sun Temple Golden Dome", (575, 48, 725, 168)),
        ("3. Watchtower & Right Cliff", (1025, 295, 1295, 475)),
        ("4. Foundry Furnaces", (150, 325, 420, 485)),
    ]
    rows = []
    for label, (x0, y0, x1, y1) in crops:
        panels = []
        for title, im in [
            ("Original (Stage-2 L2)", orig_u8),
            ("Raw albedo_hypersim (VAE blur)", hs_u8),
            ("CrispAlbedo (Linear Delight + Lab LF)", crisp_u8),
        ]:
            c = im[y0:y1, x0:x1]
            z = cv2.resize(c, (c.shape[1] * 2, c.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
            bar = np.full((28, z.shape[1], 3), 24, dtype=np.uint8)
            cv2.putText(bar, f"{label} | {title}", (8, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (240, 245, 255), 1, cv2.LINE_AA)
            panels.append(np.vstack([bar, z]))
        div = np.full((panels[0].shape[0], 4, 3), 14, dtype=np.uint8)
        rows.append(np.hstack([panels[0], div, panels[1], div, panels[2]]))
    max_w = max(r.shape[1] for r in rows)
    padded = []
    for r in rows:
        if r.shape[1] < max_w:
            r = np.hstack([r, np.full((r.shape[0], max_w - r.shape[1], 3), 18, dtype=np.uint8)])
        padded.append(r)
        padded.append(np.full((6, max_w, 3), 10, dtype=np.uint8))
    Image.fromarray(np.vstack(padded[:-1])).save(work_dir / "debug_200pct_sharpness.png")

    # 2. 4-Panel PBR Overview Board (Roughness, Metallic Overlay, Fused Normal, Emissive + Point Lights)
    pw, ph = 672, 378
    def rs(im):
        return cv2.resize(im, (pw, ph), interpolation=cv2.INTER_AREA)

    # Panel A: Roughness with inferno colormap for instant visual verification
    rgh_vis = cv2.cvtColor(cv2.applyColorMap(rgh_u8, cv2.COLORMAP_VIRIDIS), cv2.COLOR_BGR2RGB)
    # Panel B: Metallic overlaid in bright magenta/gold on dimmed original
    met_ov = (orig_u8.astype(np.float32) * 0.42).astype(np.float32)
    mf = (met_u8.astype(np.float32) / 255.0)[..., None]
    met_col = np.zeros_like(met_ov)
    met_col[..., 0] = 255.0
    met_col[..., 1] = 215.0
    met_col[..., 2] = 40.0
    met_vis = np.clip(met_ov * (1.0 - mf) + met_col * mf + (mf > 0.01) * 35.0, 0, 255).astype(np.uint8)
    # Panel C: Fused PBR Normal (3D proxy macro + Sobel micro)
    nrm_vis = nrm_u8.copy()
    # Panel D: Emissive + point lights markers on night-dimmed CrispAlbedo
    emi_vis = np.clip(crisp_u8.astype(np.float32) * 0.16 + emi_u8.astype(np.float32) * 1.4, 0, 255).astype(np.uint8)
    for pl in lights_payload["lights"]:
        px = int(round(pl["u"] * IMG_W))
        py = int(round(pl["v"] * IMG_H))
        rad = max(4, int(round(pl["radius"] * IMG_W * 0.45)))
        col = tuple(int(round(c * 255)) for c in pl["color"])
        cv2.circle(emi_vis, (px, py), rad, col, 2, cv2.LINE_AA)
        cv2.circle(emi_vis, (px, py), 3, (255, 255, 255), -1, cv2.LINE_AA)

    tiles = [
        ("A. pbr_roughness (Viridis: purple=0.08 river, teal=0.27 gold, yellow=0.81-0.90 stone/soil)", rs(rgh_vis)),
        ("B. pbr_metallic overlay (Gold Dome 0.75-0.92, Braziers/Foundry 0.40-0.65, else 0)", rs(met_vis)),
        ("C. pbr_normal (Blender 3D Proxy Macro + CrispAlbedo Sobel Micro via RNM)", rs(nrm_vis)),
        (f"D. l2_emissive + {len(lights_payload['lights'])} active t6_lights.json point lights", rs(emi_vis)),
    ]
    pbr_panels = []
    for title, im in tiles:
        bar = np.full((24, pw, 3), 20, dtype=np.uint8)
        cv2.putText(bar, title, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (240, 246, 255), 1, cv2.LINE_AA)
        pbr_panels.append(np.vstack([bar, im]))
    top = np.hstack([pbr_panels[0], np.full((ph + 24, 4, 3), 10, dtype=np.uint8), pbr_panels[1]])
    bot = np.hstack([pbr_panels[2], np.full((ph + 24, 4, 3), 10, dtype=np.uint8), pbr_panels[3]])
    Image.fromarray(np.vstack([top, np.full((4, top.shape[1], 3), 10, dtype=np.uint8), bot])).save(
        work_dir / "debug_pbr_overview.png"
    )

    # 3. Quick Synthetic GGX PBR Relighting Sanity Check (Morning East Sun vs Sunset West Sun vs Night)
    alb_lin = srgb_to_linear(crisp_u8.astype(np.float32) / 255.0)
    N = (nrm_u8.astype(np.float32) - np.array([128.0, 128.0, 128.0], dtype=np.float32)) / 127.0
    N /= np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-6)
    R = np.clip(rgh_u8.astype(np.float32) / 255.0, 0.05, 1.0)[..., None]
    M = (met_u8.astype(np.float32) / 255.0)[..., None]
    V = np.array([0.0, 0.0, 1.0], dtype=np.float32)[None, None, :]
    is_sky = (obj_id == 0)[..., None]
    emi_lin = srgb_to_linear(emi_u8.astype(np.float32) / 255.0)

    def synth_relight(L_vec, sun_col, amb_col, shad_ch, emi_gain=0.15):
        L = np.array(L_vec, dtype=np.float32)
        L = L / np.linalg.norm(L)
        H_vec = L + np.array([0.0, 0.0, 1.0], dtype=np.float32)
        H_vec = H_vec / np.linalg.norm(H_vec)
        ndl = np.clip(np.sum(N * L[None, None, :], axis=-1, keepdims=True), 0.0, 1.0)
        ndh = np.clip(np.sum(N * H_vec[None, None, :], axis=-1, keepdims=True), 0.0, 1.0)
        # GGX specular approximation
        a = R * R
        a2 = a * a
        denom = ndh * ndh * (a2 - 1.0) + 1.0
        D = a2 / (math.pi * denom * denom + 1e-5)
        F0 = 0.04 * (1.0 - M) + alb_lin * M
        spec = F0 * np.minimum(D * 0.25, 4.0) * ndl
        diff = alb_lin * (1.0 - M)
        sh = (shad_ch.astype(np.float32) / 255.0)[..., None]
        lit = diff * np.array(amb_col, dtype=np.float32) + (diff + spec) * np.array(sun_col, dtype=np.float32) * ndl * sh
        lit += emi_lin * emi_gain
        # Keep sky nicely tinted
        sky_col = alb_lin * (np.array(amb_col) * 1.4 + np.array(sun_col) * 0.45)
        out = np.where(is_sky, sky_col, lit)
        out = out / (out + 0.65) * 1.32  # Quick filmic tone-map
        return np.clip(np.round(linear_to_srgb(np.clip(out, 0, 1)) * 255.0), 0, 255).astype(np.uint8)

    # Morning 06:15 East sun (from left-top in camera coords: -X, +Y, +Z), Dusk 18:15 West sun (+X, +Y, +Z), Night
    re_am = synth_relight([-0.75, 0.42, 0.51], [1.45, 1.08, 0.72], [0.22, 0.28, 0.42], shad_am_u8[..., 0], emi_gain=0.35)
    re_pm = synth_relight([+0.78, 0.36, 0.51], [1.55, 0.88, 0.48], [0.18, 0.22, 0.38], shad_pm_u8[..., 2], emi_gain=0.65)
    re_nt = synth_relight([+0.25, 0.62, 0.74], [0.14, 0.22, 0.45], [0.05, 0.08, 0.16], np.full((IMG_H, IMG_W), 255, dtype=np.uint8), emi_gain=2.4)

    rtiles = [
        ("Original Painting (Fixed Baked Sunset)", rs(orig_u8)),
        ("PBR Sanity Test: 06:15 Morning (Left Sun + AM 3D Shadows)", rs(re_am)),
        ("PBR Sanity Test: 18:15 Golden Dusk (Right Sun + PM 3D Shadows)", rs(re_pm)),
        ("PBR Sanity Test: Midnight Moon + Emissive Glow", rs(re_nt)),
    ]
    rp = []
    for title, im in rtiles:
        bar = np.full((24, pw, 3), 20, dtype=np.uint8)
        cv2.putText(bar, title, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (240, 246, 255), 1, cv2.LINE_AA)
        rp.append(np.vstack([bar, im]))
    t_r = np.hstack([rp[0], np.full((ph + 24, 4, 3), 10, dtype=np.uint8), rp[1]])
    b_r = np.hstack([rp[2], np.full((ph + 24, 4, 3), 10, dtype=np.uint8), rp[3]])
    Image.fromarray(np.vstack([t_r, np.full((4, t_r.shape[1], 3), 10, dtype=np.uint8), b_r])).save(
        work_dir / "debug_pbr_relight_test.png"
    )
    Image.fromarray(nrm_mac_u8).save(work_dir / "debug_macro_normal_only.png")


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "exp_ai_pipeline/exp2_t6_relight"
    l2_dir = repo_root / "exp_concept_proxy/assets/l2"
    out_dir.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    print("[Exp2 T6] 1/6 Composing 6-zone Stage-2 L2 Original + Emissive + Point Lights...")
    orig_u8, emi_u8, lights_payload, man, _ = compose_l2_painting_and_emissive(repo_root)
    obj_id = np.asarray(Image.open(l2_dir / "l2_object_id.png").convert("L"), dtype=np.uint8)
    water_3d = np.asarray(Image.open(l2_dir / "l2_water_mask_3d.webp").convert("RGB"), dtype=np.uint8)
    shad_am = np.asarray(Image.open(l2_dir / "l2_shadows_am.webp").convert("RGB"), dtype=np.uint8)
    shad_pm = np.asarray(Image.open(l2_dir / "l2_shadows_pm.webp").convert("RGB"), dtype=np.uint8)

    print("[Exp2 T6] 2/6 Loading & Lanczos4-upsampling Marigold-IID maps (1024x576 -> 1344x756)...")
    def load_up(name: str, gray: bool = False):
        raw = np.asarray(Image.open(UPLOAD_DIR / name).convert("L" if gray else "RGB"))
        up = cv2.resize(raw, (IMG_W, IMG_H), interpolation=cv2.INTER_LANCZOS4)
        return raw, up

    sh_raw_1024, sh_u8 = load_up("shading.png", gray=False)
    hs_raw_1024, hs_u8 = load_up("albedo_hypersim.png", gray=False)
    app_raw_1024, app_u8 = load_up("albedo.png", gray=False)
    met_raw_1024, met_raw_u8 = load_up("metallicity.png", gray=True)
    rgh_raw_1024, rgh_raw_u8 = load_up("roughness.png", gray=True)

    print("[Exp2 T6] 3/6 Building CrispAlbedo (linear-light delighting + Lab LF color-temp de-biasing)...")
    crisp_u8, delight_params = build_crisp_albedo(orig_u8, sh_u8, hs_u8, obj_id)

    print("[Exp2 T6] 4/6 Building Semantically Enhanced PBR Metallic & Roughness...")
    pbr_rgh_u8, pbr_met_u8, metal_cat, pitfall_stats = build_pbr_metallic_and_roughness(
        crisp_u8, orig_u8, obj_id, water_3d, met_raw_u8, rgh_raw_u8, emi_u8
    )

    print("[Exp2 T6] 5/6 Rendering Blender 4.0 3D Proxy Macro Normals & RNM-fusing CrispAlbedo Sobel Micro-Normals...")
    n_macro_3d = render_blender_macro_normals(repo_root, WORK_DIR, obj_id)
    pbr_nrm_u8, nrm_mac_u8 = build_pbr_normal(n_macro_3d, crisp_u8, obj_id, metal_cat)

    print("[Exp2 T6] 6/6 Computing Quantitative Metrics, Verifying Hard Gates & Exporting Assets...")
    non_sky = obj_id != 0
    yy, xx = np.mgrid[0:IMG_H, 0:IMG_W]
    orig_f = orig_u8.astype(np.float32) / 255.0
    crisp_f = crisp_u8.astype(np.float32) / 255.0
    hs_f = hs_u8.astype(np.float32) / 255.0
    app_f = app_u8.astype(np.float32) / 255.0
    sh_lum = srgb_luminance(sh_u8.astype(np.float32) / 255.0)

    # Laplacian sharpness gates (both 1344x756 non-sky & full, plus native 1024x576 for fairness!)
    lv_orig_ns = laplacian_variance(orig_u8, non_sky)
    lv_crisp_ns = laplacian_variance(crisp_u8, non_sky)
    lv_hs_ns = laplacian_variance(hs_u8, non_sky)
    lv_app_ns = laplacian_variance(app_u8, non_sky)

    lv_orig_all = laplacian_variance(orig_u8)
    lv_crisp_all = laplacian_variance(crisp_u8)
    lv_hs_all = laplacian_variance(hs_u8)
    lv_app_all = laplacian_variance(app_u8)

    orig_1024 = cv2.resize(orig_u8, (1024, 576), interpolation=cv2.INTER_AREA)
    crisp_1024 = cv2.resize(crisp_u8, (1024, 576), interpolation=cv2.INTER_AREA)
    ns_1024 = cv2.resize(non_sky.astype(np.uint8), (1024, 576), interpolation=cv2.INTER_NEAREST) > 0
    lv_o1024 = laplacian_variance(orig_1024, ns_1024)
    lv_c1024 = laplacian_variance(crisp_1024, ns_1024)
    lv_hs1024 = laplacian_variance(hs_raw_1024, ns_1024)
    lv_app1024 = laplacian_variance(app_raw_1024, ns_1024)

    lap_ratio_ns = lv_crisp_ns / lv_orig_ns
    lap_ratio_all = lv_crisp_all / lv_orig_all

    # Shadow recovery & sunset-cast ROIs
    roi_bridge_arch = (obj_id == 7) & (xx >= 330) & (xx <= 790) & (yy >= 495) & (yy <= 665) & (sh_lum < 0.56)
    roi_bridge_deep = (obj_id == 7) & (xx >= 360) & (xx <= 780) & (yy >= 510) & (yy <= 660) & (sh_lum < 0.45)
    roi_right_cliff = non_sky & (xx >= 1120) & (xx <= 1340) & (yy >= 310) & (yy <= 480) & (sh_lum < 0.55)
    roi_sunlit_bridge = ((obj_id == 9) | (obj_id == 7)) & (xx >= 340) & (xx <= 930) & (yy >= 470) & (yy <= 645) & (sh_lum > 0.80)
    roi_sunlit_citadel = (obj_id == 5) & (sh_lum > 0.78)

    o_lum = srgb_luminance(orig_f)
    c_lum = srgb_luminance(crisp_f)
    hs_lum = srgb_luminance(hs_f)

    def roi_stats(mask):
        ol = float(o_lum[mask].mean())
        cl = float(c_lum[mask].mean())
        hl = float(hs_lum[mask].mean())
        orb = float((orig_f[mask, 0] - orig_f[mask, 2]).mean())
        crb = float((crisp_f[mask, 0] - crisp_f[mask, 2]).mean())
        hrb = float((hs_f[mask, 0] - hs_f[mask, 2]).mean())
        return {
            "pixels": int(mask.sum()),
            "originalMeanLum": round(ol, 4),
            "crispAlbedoMeanLum": round(cl, 4),
            "hypersimMeanLum": round(hl, 4),
            "luminanceGainPct": round((cl / max(ol, 1e-6) - 1.0) * 100.0, 2),
            "originalWarmthRB": round(orb, 4),
            "crispAlbedoWarmthRB": round(crb, 4),
            "hypersimWarmthRB": round(hrb, 4),
            "warmthDeltaRB": round(crb - orb, 4),
        }

    delight_rois = {
        "bridgeArchShadow": roi_stats(roi_bridge_arch),
        "bridgeArchDeepInterior": roi_stats(roi_bridge_deep),
        "rightCliffShadowWall": roi_stats(roi_right_cliff),
        "sunlitBridgeParapet": roi_stats(roi_sunlit_bridge),
        "sunlitCitadelWalls": roi_stats(roi_sunlit_citadel),
    }

    clip_pct = float((crisp_u8[non_sky] >= 253).any(axis=-1).mean() * 100.0)
    sky_max_diff = int(np.abs(crisp_u8[obj_id == 0].astype(np.int16) - orig_u8[obj_id == 0].astype(np.int16)).max())

    # -------------------------------------------------------------------------
    # HARD QUANTITATIVE GATES
    # -------------------------------------------------------------------------
    assert lap_ratio_ns >= 0.90, f"HARD GATE FAILED: LapVar non-sky ratio {lap_ratio_ns:.4f} < 0.90!"
    assert lap_ratio_all >= 0.90, f"HARD GATE FAILED: LapVar full ratio {lap_ratio_all:.4f} < 0.90!"
    assert 30.0 <= delight_rois["bridgeArchShadow"]["luminanceGainPct"] <= 85.0, (
        f"Bridge arch shadow lift out of expected clean range: {delight_rois['bridgeArchShadow']['luminanceGainPct']}%"
    )
    assert 30.0 <= delight_rois["rightCliffShadowWall"]["luminanceGainPct"] <= 85.0, (
        f"Right cliff shadow lift out of expected clean range: {delight_rois['rightCliffShadowWall']['luminanceGainPct']}%"
    )
    assert int(pbr_met_u8[np.isin(obj_id, [0, 1, 2, 3, 4, 5, 7])].max()) == 0, "Metallic leaked onto non-metal IDs!"
    assert int(pbr_rgh_u8[obj_id == 0].min()) == 255, "Sky roughness != 255!"
    assert np.all(pbr_nrm_u8[obj_id == 0] == [128, 128, 255]), "Sky normal != (128,128,255)!"
    assert np.all(pbr_nrm_u8[obj_id == 2] == [128, 128, 255]), "River normal != (128,128,255)!"
    assert sky_max_diff == 0, f"Sky pixel modified! max diff={sky_max_diff}"

    # -------------------------------------------------------------------------
    # SAVE ALL CLEAN CHANNEL ASSETS TO exp_ai_pipeline/exp2_t6_relight/
    # -------------------------------------------------------------------------
    save_webp(orig_u8, out_dir / "l2_original.webp", lossless=False, quality=94)
    save_webp(hs_u8, out_dir / "raw_albedo_hypersim.webp", lossless=False, quality=94)
    save_webp(app_u8, out_dir / "raw_albedo_interior.webp", lossless=False, quality=94)
    save_webp(crisp_u8, out_dir / "crisp_albedo.webp", lossless=False, quality=95)
    save_webp(sh_u8, out_dir / "marigold_shading.webp", lossless=False, quality=94)
    save_webp(met_raw_u8, out_dir / "marigold_metallicity_raw.webp", lossless=False, quality=94)
    save_webp(pbr_rgh_u8, out_dir / "pbr_roughness.webp", lossless=True)
    save_webp(pbr_met_u8, out_dir / "pbr_metallic.webp", lossless=True)
    save_webp(pbr_nrm_u8, out_dir / "pbr_normal.webp", lossless=False, quality=96)
    save_webp(emi_u8, out_dir / "l2_emissive.webp", lossless=True)

    # Save crisp_albedo.png if < 3 MB
    crisp_png_path = out_dir / "crisp_albedo.png"
    Image.fromarray(crisp_u8).save(str(crisp_png_path), compress_level=9)
    if crisp_png_path.stat().st_size >= 3 * 1024 * 1024:
        print(f"  [Note] crisp_albedo.png was {crisp_png_path.stat().st_size/1e6:.2f} MB (>= 3 MB), keeping WebP only.")
        crisp_png_path.unlink()

    (out_dir / "t6_lights.json").write_text(json.dumps(lights_payload, indent=2, ensure_ascii=False))

    # Enforce <= 5 MB file size gate on all generated files
    file_sizes = {}
    for p in sorted(out_dir.iterdir()):
        if p.is_file():
            sz = p.stat().st_size
            assert sz <= 5 * 1024 * 1024, f"File exceeds 5 MB limit: {p.name} ({sz} bytes)"
            file_sizes[p.name] = {"bytes": sz, "kb": round(sz / 1024.0, 1)}

    metrics = {
        "experiment": "Exp2_T6_CrispAlbedo_and_Semantic_PBR",
        "resolution": [IMG_W, IMG_H],
        "elapsedSeconds": round(time.time() - t0, 2),
        "delightingParameters": delight_params,
        "sharpnessGate": {
            "hardGateThreshold": 0.90,
            "passed": bool(lap_ratio_ns >= 0.90 and lap_ratio_all >= 0.90),
            "at1344x756NonSky": {
                "originalLapVar": round(lv_orig_ns, 2),
                "crispAlbedoLapVar": round(lv_crisp_ns, 2),
                "crispAlbedoRatio": round(lap_ratio_ns, 4),
                "rawAlbedoHypersimLapVar": round(lv_hs_ns, 2),
                "rawAlbedoHypersimRatio": round(lv_hs_ns / lv_orig_ns, 4),
                "rawAlbedoInteriorLapVar": round(lv_app_ns, 2),
                "rawAlbedoInteriorRatio": round(lv_app_ns / lv_orig_ns, 4),
            },
            "at1344x756FullImage": {
                "originalLapVar": round(lv_orig_all, 2),
                "crispAlbedoLapVar": round(lv_crisp_all, 2),
                "crispAlbedoRatio": round(lap_ratio_all, 4),
                "rawAlbedoHypersimLapVar": round(lv_hs_all, 2),
                "rawAlbedoHypersimRatio": round(lv_hs_all / lv_orig_all, 4),
                "rawAlbedoInteriorLapVar": round(lv_app_all, 2),
                "rawAlbedoInteriorRatio": round(lv_app_all / lv_orig_all, 4),
            },
            "atNative1024x576NonSky": {
                "originalLapVar": round(lv_o1024, 2),
                "crispAlbedoLapVar": round(lv_c1024, 2),
                "crispAlbedoRatio": round(lv_c1024 / lv_o1024, 4),
                "rawAlbedoHypersimLapVar": round(lv_hs1024, 2),
                "rawAlbedoHypersimRatio": round(lv_hs1024 / lv_o1024, 4),
                "rawAlbedoInteriorLapVar": round(lv_app1024, 2),
                "rawAlbedoInteriorRatio": round(lv_app1024 / lv_o1024, 4),
            },
        },
        "delightingRegions": delight_rois,
        "safetyChecks": {
            "highlightClippedPctNonSky": round(clip_pct, 4),
            "skyMaxAbsDiffU8": sky_max_diff,
            "skyRoughnessMinU8": int(pbr_rgh_u8[obj_id == 0].min()),
            "nonMetalIdsMetallicMaxU8": int(pbr_met_u8[np.isin(obj_id, [0, 1, 2, 3, 4, 5, 7])].max()),
            "skyNormalFlat": bool(np.all(pbr_nrm_u8[obj_id == 0] == [128, 128, 255])),
            "riverNormalFlat": bool(np.all(pbr_nrm_u8[obj_id == 2] == [128, 128, 255])),
        },
        "marigoldPitfallDocumentation": {
            "summary": (
                "On outdoor epic paintings, Marigold-IID Appearance outputs swapped/confused "
                "material channels: `metallicity.png` behaves like Roughness (River ID=2 mean=0.183 "
                "smoothest, Sun Temple dome ~0.31-0.33, Stone Bridge parapet ID=9 mean=0.390 roughest), "
                "while `roughness.png` is inverted (River ID=2 mean=0.321 brightest vs Land/Stone ~0.17). "
                "Therefore `metallicity.png` is used ONLY as low-weight (w=0.22) per-region normalized "
                "spatial modulation inside `pbr_roughness.webp`, NEVER as metallic; `roughness.png` is "
                "excluded from production maps; and `pbr_metallic.webp` is strictly semantic."
            ),
            "perRegionMaterialStats": pitfall_stats,
        },
        "normalMapSpec": {
            "space": "Camera/Tangent Space (OpenGL convention: +X right, +Y up, +Z toward camera)",
            "neutralRGB": [128, 128, 255],
            "fusion": "RNM (Reoriented Normal Mapping) of Blender 4.0 L2 3D Proxy Macro Normals + CrispAlbedo high-pass Sobel Masonry Micro-Normals",
            "flatRegions": ["ID=0 Sky", "ID=2 River Water"],
        },
        "emissiveAndLights": {
            "emissiveActivePixelsGt10": int((emi_u8.max(axis=-1) > 10).sum()),
            "emissiveMaxU8": int(emi_u8.max()),
            "activePointLights": lights_payload["activeCount"],
            "rawManifestPointLights": lights_payload["rawManifestCount"],
        },
        "outputFiles": file_sizes,
    }
    (out_dir / "exp2_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    # Update outputFiles with exp2_metrics.json itself
    sz_m = (out_dir / "exp2_metrics.json").stat().st_size
    metrics["outputFiles"]["exp2_metrics.json"] = {"bytes": sz_m, "kb": round(sz_m / 1024.0, 1)}
    (out_dir / "exp2_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))

    # Render diagnostic visual inspection boards into /tmp/exp2_work/
    render_diagnostic_boards(
        WORK_DIR, orig_u8, hs_u8, crisp_u8, pbr_rgh_u8, pbr_met_u8,
        pbr_nrm_u8, nrm_mac_u8, emi_u8, obj_id, shad_am, shad_pm, lights_payload
    )

    print("\n================ EXP 2 (T6) SUMMARY ================")
    print(f"Elapsed: {metrics['elapsedSeconds']}s")
    print(f"Sharpness LapVar Ratio (1344x756 non-sky): CrispAlbedo={lap_ratio_ns:.4f} (GATE >=0.90 PASS!) | HyperSim={lv_hs_ns/lv_orig_ns:.4f} | Interior={lv_app_ns/lv_orig_ns:.4f}")
    print(f"Sharpness LapVar Ratio (native 1024x576):  CrispAlbedo={lv_c1024/lv_o1024:.4f} | HyperSim={lv_hs1024/lv_o1024:.4f} | Interior={lv_app1024/lv_o1024:.4f}")
    for rname, st in delight_rois.items():
        print(f"  ROI {rname:24s}: lum {st['originalMeanLum']:.3f} -> {st['crispAlbedoMeanLum']:.3f} ({st['luminanceGainPct']:+.1f}%), R-B {st['originalWarmthRB']:.3f} -> {st['crispAlbedoWarmthRB']:.3f} ({st['warmthDeltaRB']:+.3f})")
    print(f"Clipped pixels (non-sky >=253): {clip_pct:.3f}% | Sky max diff: {sky_max_diff}")
    print("\nOutput Files in exp_ai_pipeline/exp2_t6_relight/:")
    for fn, info in metrics["outputFiles"].items():
        print(f"  {fn:32s}: {info['kb']:7.1f} KB")
    print("====================================================")


if __name__ == "__main__":
    main()
