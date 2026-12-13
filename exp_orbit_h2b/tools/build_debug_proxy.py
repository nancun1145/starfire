#!/usr/bin/env python3
"""
DEBUG-ONLY Preflight Proxy & Failure-Injection Asset Builder for H2B.

STRICT DISCIPLINE (04-H2B-Asset.md):
  - All outputs live strictly under `preflight/debug_proxy/`.
  - Explicitly tagged `debug_proxy_only` — NEVER named as Group G or Group R AI outputs,
    and NEVER placed in `exchange/candidates_v1/`.
  - Builds:
      1. `debug_cowl_proxy.glb`  : H1-matched removable octagonal outer cowl (z=126..158 m) with
                                   true UV0, NORMAL, TANGENT, COLOR_0 (H1 legacy tags), and
                                   4 real embedded glTF 2.0 PBR textures (baseColor sRGB,
                                   metallicRoughness linear, normal linear, emissive sRGB).
      2. `debug_local_core.glb`  : H1 stationary forward hub core + open liner z=115..158 + guide
                                   rails/lamps (with the H1 z=124.5 solid-cap bug removed for
                                   preflight cutaway & shuttle entry visualization).
      3. Three injected error counterexamples:
           - `err_plugged_bore.glb`   (solid bulkhead plugging bore at z=152 m)
           - `err_shifted_origin.glb` (mismatched +3.2/-1.8/+4.5 m offset & 6 deg yaw)
           - `err_uv_misread.glb`     (corrupted/swapped UV0 + inverted normal Y)
      4. Standalone PBR probe textures under `preflight/debug_proxy/textures/` including
         high-contrast UV checkerboard for WebGL2 read/write verification.
"""
import io
import json
import math
import os
import struct
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path("/home/antigravity/work_orbit_h2b/exp_orbit_h2b")
OUT_DIR = ROOT / "preflight" / "debug_proxy"
TEX_DIR = OUT_DIR / "textures"

# Exact H1 cowl stations (z_m, r_out_circum_m) from build_station_glbs.py L1500-1530
OCT_IN_FLAT = 14.65
OCT_IN_CIRCUM = OCT_IN_FLAT / math.cos(math.pi / 8.0)  # 15.857047 m
COWL_STATIONS = [
    (126.0, 23.8),
    (144.0, 22.4),
    (154.0, 20.6),
    (158.0, 19.6),
]


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_norm(a):
    l = math.sqrt(v_dot(a, a))
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 0.0, 1.0)


def oct_ring(r_circum: float, z: float):
    pts = []
    for k in range(8):
        ang = math.pi / 8.0 + k * (math.pi / 4.0)
        pts.append((r_circum * math.cos(ang), r_circum * math.sin(ang), z))
    return pts


def generate_pbr_textures(invert_normal_y: bool = False):
    """
    Generate deterministic 512x512 glTF 2.0 PBR texture atlas for the debug proxy cowl:
      UV layout:
        - v in [0.00, 0.56]: Exterior 8 octagonal facets (u = 0..1 across 8 facets, v = 0..0.56 along z=126..158)
            - z=126..144 -> v in [0.00, 0.315]
            - z=144..154 -> v in [0.315, 0.490]  (facet k=2, u in [0.25, 0.375], has asymmetric ochre-gold maintenance strip!)
            - z=154..158 -> v in [0.490, 0.560]  (dark graphite beveled front docking lip!)
        - v in [0.58, 0.84]: Interior octagonal bore liner (graphite panels + maintenance seams)
        - v in [0.86, 1.00]: Front & rear annular rim caps (dark graphite + 4 warm corner navigation beacons)
    """
    S = 512
    im_base = Image.new("RGB", (S, S), (221, 215, 200))    # bone-white ceramic #ddd7c8 (sRGB)
    im_mr = Image.new("RGB", (S, S), (0, int(0.62 * 255), int(0.06 * 255)))  # G=rough, B=metal (linear)
    im_norm = Image.new("RGB", (S, S), (128, 128, 255))    # tangent-space flat normal (linear)
    im_emis = Image.new("RGB", (S, S), (0, 0, 0))          # emissive (sRGB)

    db = ImageDraw.Draw(im_base)
    dm = ImageDraw.Draw(im_mr)
    dn = ImageDraw.Draw(im_norm)
    de = ImageDraw.Draw(im_emis)

    # Helper for tangent-space bevel groove normal
    def draw_h_groove(y, h_px=3, dark_col=(62, 68, 76)):
        db.rectangle([0, y - h_px // 2, S - 1, y + h_px // 2], fill=dark_col)
        dm.rectangle([0, y - h_px // 2, S - 1, y + h_px // 2], fill=(0, int(0.55 * 255), int(0.65 * 255)))
        ny_top = 48 if not invert_normal_y else 208
        ny_bot = 208 if not invert_normal_y else 48
        dn.line([(0, max(0, y - h_px // 2 - 1)), (S - 1, max(0, y - h_px // 2 - 1))], fill=(128, ny_top, 232), width=2)
        dn.line([(0, min(S - 1, y + h_px // 2 + 1)), (S - 1, min(S - 1, y + h_px // 2 + 1))], fill=(128, ny_bot, 232), width=2)

    def draw_v_groove(x, y0, y1, w_px=3, dark_col=(62, 68, 76)):
        db.rectangle([x - w_px // 2, y0, x + w_px // 2, y1], fill=dark_col)
        dm.rectangle([x - w_px // 2, y0, x + w_px // 2, y1], fill=(0, int(0.55 * 255), int(0.65 * 255)))
        dn.line([(max(0, x - w_px // 2 - 1), y0), (max(0, x - w_px // 2 - 1), y1)], fill=(48, 128, 232), width=2)
        dn.line([(min(S - 1, x + w_px // 2 + 1), y0), (min(S - 1, x + w_px // 2 + 1), y1)], fill=(208, 128, 232), width=2)

    # 1. Exterior ceramic facets (v in [0, 0.56] -> y in [0, 287])
    y_mid = int(0.315 * S)
    y_lip = int(0.490 * S)
    y_ext_end = int(0.565 * S)

    # Subtle panel tonal variation across 8 facets
    for k in range(8):
        x0 = k * (S // 8)
        x1 = (k + 1) * (S // 8) - 1
        tone = (224, 218, 203) if k % 2 == 0 else (214, 208, 193)
        db.rectangle([x0, 0, x1, y_lip], fill=tone)
        # Recessed panel bevel border inside each ceramic tile
        db.rectangle([x0 + 6, 8, x1 - 6, y_mid - 8], outline=(185, 179, 166), width=2)
        db.rectangle([x0 + 6, y_mid + 8, x1 - 6, y_lip - 8], outline=(185, 179, 166), width=2)
        # Bevel normal ridges on ceramic panel sub-frame
        dn.rectangle([x0 + 5, 7, x1 - 5, y_mid - 7], outline=(175, 165, 240), width=2)
        dn.rectangle([x0 + 5, y_mid + 7, x1 - 5, y_lip - 7], outline=(175, 165, 240), width=2)
        draw_v_groove(x0, 0, y_ext_end, w_px=4)

    # Single asymmetric ochre-gold maintenance panel on facet k=2, z=144..154 (y in [y_mid, y_lip])
    ox0 = 2 * (S // 8) + 3
    ox1 = 3 * (S // 8) - 3
    db.rectangle([ox0, y_mid + 3, ox1, y_lip - 3], fill=(201, 146, 53))  # #c99235
    db.rectangle([ox0 + 5, y_mid + 9, ox1 - 5, y_lip - 9], outline=(156, 108, 34), width=2)
    dm.rectangle([ox0, y_mid + 3, ox1, y_lip - 3], fill=(0, int(0.38 * 255), int(0.52 * 255)))
    dn.rectangle([ox0 + 4, y_mid + 8, ox1 - 4, y_lip - 8], outline=(195, 195, 235), width=2)

    # Front graphite beveled docking collar lip (z=154..158 -> y in [y_lip, y_ext_end])
    db.rectangle([0, y_lip, S - 1, y_ext_end], fill=(64, 70, 78))
    dm.rectangle([0, y_lip, S - 1, y_ext_end], fill=(0, int(0.44 * 255), int(0.78 * 255)))
    draw_h_groove(y_mid, h_px=5)
    draw_h_groove(y_lip, h_px=5)

    # 2. Interior octagonal liner (v in [0.58, 0.84] -> y in [296, 430])
    y_in0, y_in1 = int(0.57 * S), int(0.85 * S)
    db.rectangle([0, y_in0, S - 1, y_in1], fill=(78, 84, 92))
    dm.rectangle([0, y_in0, S - 1, y_in1], fill=(0, int(0.50 * 255), int(0.72 * 255)))
    for k in range(8):
        x0 = k * (S // 8)
        draw_v_groove(x0, y_in0, y_in1, w_px=3, dark_col=(48, 52, 58))
        db.rectangle([x0 + 8, y_in0 + 12, x0 + (S // 8) - 8, y_in1 - 12], outline=(58, 63, 70), width=2)
    draw_h_groove((y_in0 + y_in1) // 2, h_px=4, dark_col=(46, 50, 56))

    # 3. Front & rear annular rim caps (v in [0.86, 1.00] -> y in [440, 511])
    y_rim0 = int(0.855 * S)
    db.rectangle([0, y_rim0, S - 1, S - 1], fill=(72, 78, 86))
    dm.rectangle([0, y_rim0, S - 1, S - 1], fill=(0, int(0.44 * 255), int(0.78 * 255)))
    for k in range(8):
        x0 = k * (S // 8)
        draw_v_groove(x0, y_rim0, S - 1, w_px=3, dark_col=(45, 49, 55))
        # Sparse warm corner navigation beacons on 4 diagonal rim facets (k=0,2,4,6)
        if k % 2 == 0:
            bx = x0 + (S // 16)
            by = y_rim0 + 26
            db.rectangle([bx - 5, by - 4, bx + 5, by + 4], fill=(246, 213, 148))
            de.rectangle([bx - 5, by - 4, bx + 5, by + 4], fill=(246, 213, 148))

    # High-contrast UV checkerboard for probe verification
    im_chk = Image.new("RGB", (S, S), (235, 235, 235))
    dc = ImageDraw.Draw(im_chk)
    cell = 32
    for gy in range(S // cell):
        for gx in range(S // cell):
            if (gx + gy) % 2 == 0:
                col = (240, 70, 55) if (gx // 2) % 2 == 0 else (45, 165, 230)
            else:
                col = (242, 242, 240)
            dc.rectangle([gx * cell, gy * cell, (gx + 1) * cell - 1, (gy + 1) * cell - 1], fill=col)

    return im_base, im_mr, im_norm, im_emis, im_chk


class GlbMeshBuilder:
    def __init__(self, name: str):
        self.name = name
        self.positions = []
        self.normals = []
        self.tangents = []
        self.uvs = []
        self.colors = []
        self.indices = []

    def add_quad(self, p00, p10, p11, p01, uv00, uv10, uv11, uv01, color_rgba, flip_normal=False):
        e1 = v_sub(p10, p00)
        e2 = v_sub(p01, p00)
        n = v_norm(v_cross(e1, e2))
        if flip_normal:
            n = (-n[0], -n[1], -n[2])
        # Compute analytical glTF tangent (+U) & handedness (+V) from UV derivatives
        du1, dv1 = uv10[0] - uv00[0], uv10[1] - uv00[1]
        du2, dv2 = uv01[0] - uv00[0], uv01[1] - uv00[1]
        det = du1 * dv2 - du2 * dv1
        if abs(det) > 1e-10:
            inv_det = 1.0 / det
            t_raw = (
                (e1[0] * dv2 - e2[0] * dv1) * inv_det,
                (e1[1] * dv2 - e2[1] * dv1) * inv_det,
                (e1[2] * dv2 - e2[2] * dv1) * inv_det,
            )
            b_raw = (
                (-e1[0] * du2 + e2[0] * du1) * inv_det,
                (-e1[1] * du2 + e2[1] * du1) * inv_det,
                (-e1[2] * du2 + e2[2] * du1) * inv_det,
            )
        else:
            t_raw = e1
            b_raw = e2
        dot_nt = v_dot(n, t_raw)
        t_orth = v_norm((t_raw[0] - n[0] * dot_nt, t_raw[1] - n[1] * dot_nt, t_raw[2] - n[2] * dot_nt))
        if math.hypot(*t_orth) < 1e-6:
            t_orth = v_norm(e1)
        b_ref = v_cross(n, t_orth)
        w_sign = 1.0 if v_dot(b_ref, b_raw) >= 0.0 else -1.0
        tang = (t_orth[0], t_orth[1], t_orth[2], w_sign)

        base = len(self.positions)
        for p, uv in ((p00, uv00), (p10, uv10), (p11, uv11), (p01, uv01)):
            self.positions.append(p)
            self.normals.append(n)
            self.tangents.append(tang)
            self.uvs.append(uv)
            self.colors.append(color_rgba)

        if not flip_normal:
            self.indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])
        else:
            self.indices.extend([base, base + 2, base + 1, base, base + 3, base + 2])

    def add_tri(self, p0, p1, p2, uv0, uv1, uv2, color_rgba, flip_normal=False):
        e1 = v_sub(p1, p0)
        e2 = v_sub(p2, p0)
        n = v_norm(v_cross(e1, e2))
        if flip_normal:
            n = (-n[0], -n[1], -n[2])
        t_orth = v_norm(e1)
        b_ref = v_cross(n, t_orth)
        w_sign = 1.0 if v_dot(b_ref, e2) >= 0.0 else -1.0
        tang = (t_orth[0], t_orth[1], t_orth[2], w_sign)
        base = len(self.positions)
        for p, uv in ((p0, uv0), (p1, uv1), (p2, uv2)):
            self.positions.append(p)
            self.normals.append(n)
            self.tangents.append(tang)
            self.uvs.append(uv)
            self.colors.append(color_rgba)
        if not flip_normal:
            self.indices.extend([base, base + 1, base + 2])
        else:
            self.indices.extend([base, base + 2, base + 1])

    def add_box(self, center, hx, hy, hz, color_rgba, uv_box=(0.05, 0.62, 0.15, 0.72)):
        cx, cy, cz = center
        u0, v0, u1, v1 = uv_box
        faces = [
            ((cx + hx, cy - hy, cz - hz), (cx + hx, cy + hy, cz - hz), (cx + hx, cy + hy, cz + hz), (cx + hx, cy - hy, cz + hz)),
            ((cx - hx, cy + hy, cz - hz), (cx - hx, cy - hy, cz - hz), (cx - hx, cy - hy, cz + hz), (cx - hx, cy + hy, cz + hz)),
            ((cx - hx, cy + hy, cz - hz), (cx + hx, cy + hy, cz - hz), (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz)),
            ((cx + hx, cy - hy, cz - hz), (cx - hx, cy - hy, cz - hz), (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz)),
            ((cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz), (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz)),
            ((cx - hx, cy + hy, cz - hz), (cx + hx, cy + hy, cz - hz), (cx + hx, cy - hy, cz - hz), (cx - hx, cy - hy, cz - hz)),
        ]
        for a, b, c, d in faces:
            self.add_quad(a, b, c, d, (u0, v0), (u1, v0), (u1, v1), (u0, v1), color_rgba)

    def apply_rigid_transform(self, offset=(0.0, 0.0, 0.0), yaw_deg=0.0):
        ox, oy, oz = offset
        cy = math.cos(math.radians(yaw_deg))
        sy = math.sin(math.radians(yaw_deg))
        def rot_y(v):
            return (v[0] * cy + v[2] * sy, v[1], -v[0] * sy + v[2] * cy)
        # Pivot around cowl center (0, 0, 142)
        new_pos, new_nrm, new_tan = [], [], []
        for p, n, t in zip(self.positions, self.normals, self.tangents):
            rp = rot_y((p[0], p[1], p[2] - 142.0))
            new_pos.append((rp[0] + ox, rp[1] + oy, rp[2] + 142.0 + oz))
            rn = rot_y(n)
            new_nrm.append(rn)
            rt = rot_y((t[0], t[1], t[2]))
            new_tan.append((rt[0], rt[1], rt[2], t[3]))
        self.positions = new_pos
        self.normals = new_nrm
        self.tangents = new_tan

    def export_glb(self, out_path: Path, textures=None, extras=None):
        """Pack valid glTF 2.0 binary GLB with POSITION, NORMAL, TANGENT, TEXCOORD_0, COLOR_0, indices, and optional PNG textures."""
        bin_chunks = bytearray()
        buffer_views = []
        accessors = []

        def pad4(buf: bytearray):
            while len(buf) % 4 != 0:
                buf.append(0)

        def add_bv(raw: bytes, target=None):
            pad4(bin_chunks)
            off = len(bin_chunks)
            bin_chunks.extend(raw)
            bv = {"buffer": 0, "byteOffset": off, "byteLength": len(raw)}
            if target is not None:
                bv["target"] = target
            idx = len(buffer_views)
            buffer_views.append(bv)
            return idx

        def add_vec_acc(data, comp_count, acc_type, with_minmax=False):
            raw = bytearray()
            for row in data:
                raw.extend(struct.pack("<" + "f" * comp_count, *row))
            bv_idx = add_bv(bytes(raw), target=34962)
            acc = {"bufferView": bv_idx, "componentType": 5126, "count": len(data), "type": acc_type}
            if with_minmax and data:
                acc["min"] = [min(r[c] for r in data) for c in range(comp_count)]
                acc["max"] = [max(r[c] for r in data) for c in range(comp_count)]
            idx = len(accessors)
            accessors.append(acc)
            return idx

        pos_i = add_vec_acc(self.positions, 3, "VEC3", with_minmax=True)
        nrm_i = add_vec_acc(self.normals, 3, "VEC3")
        tan_i = add_vec_acc(self.tangents, 4, "VEC4")
        uv_i = add_vec_acc(self.uvs, 2, "VEC2")
        col_i = add_vec_acc(self.colors, 4, "VEC4")

        use_u32 = max(self.indices) > 65535 if self.indices else False
        idx_fmt = "<I" if use_u32 else "<H"
        idx_ctype = 5125 if use_u32 else 5123
        idx_raw = b"".join(struct.pack(idx_fmt, i) for i in self.indices)
        idx_bv = add_bv(idx_raw, target=34963)
        idx_acc = len(accessors)
        accessors.append({"bufferView": idx_bv, "componentType": idx_ctype, "count": len(self.indices), "type": "SCALAR"})

        gltf = {
            "asset": {"version": "2.0", "generator": "exp_orbit_h2b/tools/build_debug_proxy.py"},
            "scene": 0,
            "scenes": [{"name": self.name, "nodes": [0]}],
            "nodes": [{"name": self.name, "mesh": 0, "extras": extras or {}}],
            "meshes": [{
                "name": self.name,
                "primitives": [{
                    "attributes": {
                        "POSITION": pos_i,
                        "NORMAL": nrm_i,
                        "TANGENT": tan_i,
                        "TEXCOORD_0": uv_i,
                        "COLOR_0": col_i,
                    },
                    "indices": idx_acc,
                    "material": 0,
                }],
            }],
            "accessors": accessors,
            "bufferViews": buffer_views,
            "buffers": [{"byteLength": 0}],
        }

        if textures is not None:
            im_base, im_mr, im_norm, im_emis = textures
            images = []
            tex_defs = []
            for img_obj, img_name in (
                (im_base, "cowl_baseColor"),
                (im_mr, "cowl_metallicRoughness"),
                (im_norm, "cowl_normal"),
                (im_emis, "cowl_emissive"),
            ):
                bio = io.BytesIO()
                img_obj.save(bio, format="PNG")
                bv_i = add_bv(bio.getvalue(), target=None)
                img_i = len(images)
                images.append({"name": img_name, "bufferView": bv_i, "mimeType": "image/png"})
                tex_defs.append({"sampler": 0, "source": img_i})
            gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
            gltf["images"] = images
            gltf["textures"] = tex_defs
            gltf["materials"] = [{
                "name": f"{self.name}_PBR",
                "doubleSided": False,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                    "metallicFactor": 1.0,
                    "roughnessFactor": 1.0,
                    "baseColorTexture": {"index": 0},
                    "metallicRoughnessTexture": {"index": 1},
                },
                "normalTexture": {"index": 2, "scale": 1.0},
                "emissiveFactor": [1.0, 1.0, 1.0],
                "emissiveTexture": {"index": 3},
            }]
        else:
            gltf["materials"] = [{
                "name": f"{self.name}_VertColor",
                "doubleSided": False,
                "pbrMetallicRoughness": {"baseColorFactor": [1.0, 1.0, 1.0, 1.0], "metallicFactor": 0.2, "roughnessFactor": 0.6},
            }]

        pad4(bin_chunks)
        gltf["buffers"][0]["byteLength"] = len(bin_chunks)

        json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
        while len(json_bytes) % 4 != 0:
            json_bytes += b" "

        total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_chunks)
        header = struct.pack("<4sII", b"glTF", 2, total_len)
        c0 = struct.pack("<II", len(json_bytes), 0x4E4F534A)
        c1 = struct.pack("<II", len(bin_chunks), 0x004E4942)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(header + c0 + json_bytes + c1 + bin_chunks)
        return out_path.stat().st_size, len(self.indices) // 3


def build_cowl_mesh(name: str, plug_bore: bool = False, corrupt_uv: bool = False) -> GlbMeshBuilder:
    mb = GlbMeshBuilder(name)
    rings_out = [oct_ring(r, z) for z, r in COWL_STATIONS]
    rings_in = [oct_ring(OCT_IN_CIRCUM, z) for z, _ in COWL_STATIONS]
    v_ext = [0.00, 0.315, 0.490, 0.560]
    v_in = [0.58, 0.71, 0.80, 0.84]

    # Exterior tapered panels (outward CCW)
    for bi in range(3):
        r0, r1 = rings_out[bi], rings_out[bi + 1]
        for k in range(8):
            kn = (k + 1) % 8
            u0, u1 = k / 8.0, (k + 1) / 8.0
            if corrupt_uv:
                # Deliberately collapse/mis-map UV0 onto the wrong region & flip V!
                u0, u1 = 0.26, 0.27
                vb0, vb1 = 0.96, 0.94
            else:
                vb0, vb1 = v_ext[bi], v_ext[bi + 1]

            if bi == 2:
                col = (0.239, 0.259, 0.286, 0.35)  # H1 graphite tag
            elif bi == 1 and k == 2:
                col = (0.788, 0.573, 0.208, 0.60)  # H1 ochre tag
            else:
                col = (0.867, 0.843, 0.784, 0.10)  # H1 bone-white ceramic tag

            # Verify outward normal: (r0[kn] - r0[k]) x (r1[k] - r0[k]) points outward in XY!
            mb.add_quad(
                r0[k], r0[kn], r1[kn], r1[k],
                (u0, vb0), (u1, vb0), (u1, vb1), (u0, vb1),
                col, flip_normal=False,
            )

    # Interior octagonal bore liner (inward-facing normals!)
    for bi in range(3):
        r0, r1 = rings_in[bi], rings_in[bi + 1]
        for k in range(8):
            kn = (k + 1) % 8
            u0, u1 = (0.26, 0.27) if corrupt_uv else (k / 8.0, (k + 1) / 8.0)
            vb0, vb1 = (0.96, 0.94) if corrupt_uv else (v_in[bi], v_in[bi + 1])
            col = (0.20, 0.22, 0.25, 0.35)
            # Reversed winding so normal points inward toward axis!
            mb.add_quad(
                r0[kn], r0[k], r1[k], r1[kn],
                (u0, vb0), (u1, vb0), (u1, vb1), (u0, vb1),
                col, flip_normal=False,
            )

    # Front annular rim cap at z=158 (+Z outward normal)
    ro_f, ri_f = rings_out[-1], rings_in[-1]
    for k in range(8):
        kn = (k + 1) % 8
        u0, u1 = (0.26, 0.27) if corrupt_uv else (k / 8.0, (k + 1) / 8.0)
        v0_r, v1_r = (0.96, 0.94) if corrupt_uv else (0.87, 0.99)
        col = (0.28, 0.30, 0.34, 0.35)
        mb.add_quad(
            ri_f[k], ro_f[k], ro_f[kn], ri_f[kn],
            (u0, v0_r), (u0, v1_r), (u1, v1_r), (u1, v0_r),
            col, flip_normal=False,
        )

    # Rear annular mating rim cap at z=126 (-Z outward normal)
    ro_r, ri_r = rings_out[0], rings_in[0]
    for k in range(8):
        kn = (k + 1) % 8
        u0, u1 = (0.26, 0.27) if corrupt_uv else (k / 8.0, (k + 1) / 8.0)
        v0_r, v1_r = (0.96, 0.94) if corrupt_uv else (0.87, 0.99)
        col = (0.22, 0.24, 0.27, 0.35)
        mb.add_quad(
            ri_r[k], ro_r[k], ro_r[kn], ri_r[kn],
            (u0, v0_r), (u0, v1_r), (u1, v1_r), (u1, v0_r),
            col, flip_normal=True,
        )

    if plug_bore:
        # INJECTED FAILURE COUNTEREXAMPLE: solid black bulkhead plugging the bore at z=152 m!
        plug_ring = oct_ring(OCT_IN_CIRCUM + 0.1, 152.0)
        center = (0.0, 0.0, 152.0)
        for k in range(8):
            kn = (k + 1) % 8
            mb.add_tri(
                center, plug_ring[k], plug_ring[kn],
                (0.5, 0.7), (0.6, 0.7), (0.6, 0.8),
                (0.05, 0.05, 0.06, 0.35), flip_normal=False,
            )
            mb.add_tri(
                center, plug_ring[kn], plug_ring[k],
                (0.5, 0.7), (0.6, 0.7), (0.6, 0.8),
                (0.05, 0.05, 0.06, 0.35), flip_normal=False,
            )

    return mb


def build_local_core_mesh() -> GlbMeshBuilder:
    """Clean local H1 core (z=62..126 hub + hollow rear bore z=115..126 + 4 guide rails & lamps; NO z=124.5 plug bug)."""
    mb = GlbMeshBuilder("debug_local_core")
    r_hub = oct_ring(24.8, 62.0)
    r_hub_115 = oct_ring(24.8, 115.0)
    r_hub_126 = oct_ring(23.8, 126.0)
    r_in_115 = oct_ring(OCT_IN_CIRCUM, 115.0)
    r_in_126 = oct_ring(OCT_IN_CIRCUM, 126.0)

    cer = (0.867, 0.843, 0.784, 0.10)
    gra = (0.239, 0.259, 0.286, 0.35)
    amb = (0.965, 0.835, 0.580, 0.95)

    # Solid rear hub body z=62..115
    for k in range(8):
        kn = (k + 1) % 8
        mb.add_quad(r_hub[k], r_hub[kn], r_hub_115[kn], r_hub_115[k], (0, 0), (1, 0), (1, 1), (0, 1), cer)
    # Recessed back bulkhead at z=115.0 (+Z facing inside the hollow bay; keeps z=115..158 100% open!)
    for k in range(8):
        kn = (k + 1) % 8
        mb.add_tri((0, 0, 115.0), r_in_115[k], r_in_115[kn], (0.5, 0.5), (1, 0), (1, 1), gra, flip_normal=False)
    # Hollow rear hub sleeve z=115..126
    for k in range(8):
        kn = (k + 1) % 8
        mb.add_quad(r_hub_115[k], r_hub_115[kn], r_hub_126[kn], r_hub_126[k], (0, 0), (1, 0), (1, 1), (0, 1), cer)
        mb.add_quad(r_in_115[kn], r_in_115[k], r_in_126[k], r_in_126[kn], (0, 0), (1, 0), (1, 1), (0, 1), gra)
    # 4 Interior docking guide rails & guide lamps (preserved inside core!)
    for k in range(4):
        ang = math.radians(k * 90.0)
        cx, cy = 14.78 * math.cos(ang), 14.78 * math.sin(ang)
        hx = 0.28 if k % 2 == 0 else 0.75
        hy = 0.75 if k % 2 == 0 else 0.28
        mb.add_box((cx, cy, 138.0), hx, hy, 18.0, gra)
        for zl in (156.5, 148.0, 139.0):
            lx, ly = 14.48 * math.cos(ang), 14.48 * math.sin(ang)
            mb.add_box((lx, ly, zl), 0.12, 0.55, 0.85, amb)
    return mb


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)

    im_base, im_mr, im_norm, im_emis, im_chk = generate_pbr_textures(invert_normal_y=False)
    im_base.save(TEX_DIR / "baseColor.png")
    im_mr.save(TEX_DIR / "metallicRoughness.png")
    im_norm.save(TEX_DIR / "normal.png")
    im_emis.save(TEX_DIR / "emissive.png")
    im_chk.save(TEX_DIR / "checkerboard_probe.png")

    # 1. Clean debug proxy cowl
    proxy = build_cowl_mesh("debug_cowl_proxy", plug_bore=False, corrupt_uv=False)
    sz, tris = proxy.export_glb(
        OUT_DIR / "debug_cowl_proxy.glb",
        textures=(im_base, im_mr, im_norm, im_emis),
        extras={"debug_only": True, "not_ai_result": True, "z_range_m": [126.0, 158.0]},
    )
    print(f"[DEBUG PROXY] debug_cowl_proxy.glb: {sz} B, {tris} tris")

    # 2. Local core proxy
    core = build_local_core_mesh()
    csz, ctris = core.export_glb(OUT_DIR / "debug_local_core.glb", textures=None, extras={"debug_only": True})
    print(f"[DEBUG PROXY] debug_local_core.glb: {csz} B, {ctris} tris")

    # 3. Injected Error 1: Plugged bore
    e1 = build_cowl_mesh("err_plugged_bore", plug_bore=True, corrupt_uv=False)
    s1, t1 = e1.export_glb(OUT_DIR / "err_plugged_bore.glb", textures=(im_base, im_mr, im_norm, im_emis), extras={"injected_error": "plugged_bore_z152"})
    print(f"[INJECTED ERR] err_plugged_bore.glb: {s1} B, {t1} tris")

    # 4. Injected Error 2: Shifted origin & rotated
    e2 = build_cowl_mesh("err_shifted_origin", plug_bore=False, corrupt_uv=False)
    e2.apply_rigid_transform(offset=(3.2, -1.8, 4.5), yaw_deg=6.0)
    s2, t2 = e2.export_glb(OUT_DIR / "err_shifted_origin.glb", textures=(im_base, im_mr, im_norm, im_emis), extras={"injected_error": "shifted_offset_3.2_-1.8_4.5_yaw_6deg"})
    print(f"[INJECTED ERR] err_shifted_origin.glb: {s2} B, {t2} tris")

    # 5. Injected Error 3: UV misread + inverted normal green channel
    im_b3, im_mr3, im_n3, im_e3, _ = generate_pbr_textures(invert_normal_y=True)
    e3 = build_cowl_mesh("err_uv_misread", plug_bore=False, corrupt_uv=True)
    s3, t3 = e3.export_glb(OUT_DIR / "err_uv_misread.glb", textures=(im_b3, im_mr3, im_n3, im_e3), extras={"injected_error": "corrupted_uv0_and_inverted_normal_y"})
    print(f"[INJECTED ERR] err_uv_misread.glb: {s3} B, {t3} tris")


if __name__ == "__main__":
    main()
