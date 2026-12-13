#!/usr/bin/env python3
"""
Generate exact 3D-projected contour control diagrams for the H2B removable
forward docking cowl outer armor (hub_fixed_spine local z = +126 .. +158 m)
based directly on H1 build_station_glbs.py octagonal geometry.

Outputs:
  - manual/send/cowl_control_clean.png     : Pure white-background clean 3/4 contour & color-zone guide
                                             (zero text/dimensions, safe as image-gen layout reference)
  - manual/send/cowl_control_annotated.png : Annotated engineering contour constraint sheet with
                                             front/rear openings, seam stations, and 5 key design features
"""
import json
import math
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/home/antigravity/work_orbit_h2b/exp_orbit_h2b")
SEND_DIR = ROOT / "manual" / "send"

# Exact H1 octagonal geometry from exp_orbit_station_h1/tools/build_station_glbs.py (L1423-1530)
DOCK_R_IN_NOMINAL = 14.5
OCT_IN_FLAT = 14.65
OCT_IN_CIRCUM = OCT_IN_FLAT / math.cos(math.pi / 8.0)  # 15.857047 m

# Outer stations for removable outer cowl z = 126..158 m (32 m length)
STATIONS = [
    # (z_m, r_out_circum_m, label)
    (126.0, 23.8, "rear_interface_z126"),
    (144.0, 22.4, "mid_seam_z144"),
    (154.0, 20.6, "lip_seam_z154"),
    (158.0, 19.6, "front_mouth_z158"),
]

# Palette matching H1 station_spec.json materials_palette
COL_BONE_LIGHT = (232, 226, 212)
COL_BONE_MID = (214, 208, 193)
COL_BONE_SHADOW = (182, 177, 165)
COL_GRAPHITE = (70, 76, 84)
COL_GRAPHITE_DARK = (52, 57, 64)
COL_GRAPHITE_INNER = (118, 124, 132)
COL_OCHRE = (204, 148, 56)
COL_OCHRE_SHADOW = (168, 118, 42)
COL_LINE = (36, 40, 46)
COL_WHITE = (255, 255, 255)


def load_font(size: int, bold: bool = True):
    candidates = [
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
    ]
    for path, idx in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
    return ImageFont.load_default()


def octagon_ring(r_circum: float, z: float):
    pts = []
    for k in range(8):
        ang = math.pi / 8.0 + k * (math.pi / 4.0)
        pts.append((r_circum * math.cos(ang), r_circum * math.sin(ang), z))
    return pts


def vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def vec_norm(a):
    l = math.sqrt(vec_dot(a, a))
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 0.0, 1.0)


class Camera3D:
    def __init__(self, eye, target, up, vfov_deg, w, h):
        self.eye = eye
        self.target = target
        self.w = w
        self.h = h
        self.fwd = vec_norm(vec_sub(target, eye))
        self.right = vec_norm(vec_cross(self.fwd, up))
        self.up = vec_cross(self.right, self.fwd)
        self.f = 1.0 / math.tan(math.radians(vfov_deg) * 0.5)
        self.aspect = w / float(h)

    def project(self, p):
        rel = vec_sub(p, self.eye)
        vx = vec_dot(rel, self.right)
        vy = vec_dot(rel, self.up)
        vz = vec_dot(rel, self.fwd)
        ndc_x = (vx * (self.f / self.aspect)) / vz
        ndc_y = (vy * self.f) / vz
        sx = (ndc_x + 1.0) * 0.5 * self.w
        sy = (1.0 - ndc_y) * 0.5 * self.h
        return (sx, sy, vz)


def shade_rgb(base_rgb, normal, light_dir):
    ndl = max(0.0, vec_dot(normal, light_dir))
    k = 0.62 + 0.42 * ndl
    return tuple(max(0, min(255, int(round(c * k)))) for c in base_rgb)


def build_cowl_quads():
    """
    Build all exterior, interior bore, and front/rear annular rim quads of the
    H1 octagonal sleeve z=126..158 so painter's-algorithm depth sorting renders an
    exact geometrically faithful pure-white through-bore 3/4 view!
    """
    quads = []
    rings_out = [octagon_ring(r, z) for z, r, _ in STATIONS]
    rings_in = [octagon_ring(OCT_IN_CIRCUM, z) for z, _, _ in STATIONS]

    # Key soft neutral studio light from upper-left-front so bone-white flank reads bright ivory
    light_dir = vec_norm((-0.48, 0.68, 0.55))

    # 1. Exterior tapered octagonal panels (3 axial bands x 8 facets)
    for bi in range(len(STATIONS) - 1):
        r0 = rings_out[bi]
        r1 = rings_out[bi + 1]
        is_lip = (bi == 2)  # z=154..158 graphite beveled mouth lip
        for k in range(8):
            kn = (k + 1) % 8
            p00, p10, p11, p01 = r0[k], r0[kn], r1[kn], r1[k]
            # Outward normal: (p10 - p00) x (p01 - p00) -> check sign
            e1 = vec_sub(p10, p00)
            e2 = vec_sub(p01, p00)
            n = vec_norm(vec_cross(e1, e2))
            cx = (p00[0] + p10[0] + p11[0] + p01[0]) * 0.25
            cy = (p00[1] + p10[1] + p11[1] + p01[1]) * 0.25
            if cx * n[0] + cy * n[1] < 0:
                n = (-n[0], -n[1], -n[2])

            # Feature 3: Asymmetric ochre-gold maintenance strip on upper-left/starboard-upper facet (k == 1, top-left facing camera at +X/+Y!)
            # Note camera is at (-X, +Y, +Z) looking toward (0,0,142), so visible side facets are k=1 (top-left 112.5..157.5), k=2 (left 157.5..202.5), k=0 (top 67.5..112.5), k=3 (bottom-left)
            # Check angle of facet k: k=0 spans 22.5..67.5 (upper-right), k=1 spans 67.5..112.5 (top), k=2 spans 112.5..157.5 (upper-left facing camera!), k=3 spans 157.5..202.5 (left)
            if is_lip:
                base = COL_GRAPHITE
                tag = "graphite_lip"
            elif k == 2 and bi == 1:
                # Single asymmetric ochre-gold maintenance panel on upper-flank mid band (z=144..154)
                base = COL_OCHRE
                tag = "ochre_band"
            else:
                base = COL_BONE_LIGHT if (k % 2 == 0) else COL_BONE_MID
                tag = "ceramic_outer"

            quads.append({
                "pts": [p00, p10, p11, p01],
                "normal": n,
                "color": shade_rgb(base, n, light_dir),
                "tag": tag,
                "band": bi,
                "facet": k,
            })

    # 2. Interior octagonal through-bore liner (inward-facing normals!)
    for bi in range(len(STATIONS) - 1):
        r0 = rings_in[bi]
        r1 = rings_in[bi + 1]
        for k in range(8):
            kn = (k + 1) % 8
            p00, p10, p11, p01 = r0[k], r0[kn], r1[kn], r1[k]
            e1 = vec_sub(p10, p00)
            e2 = vec_sub(p01, p00)
            n = vec_norm(vec_cross(e1, e2))
            cx = (p00[0] + p10[0] + p11[0] + p01[0]) * 0.25
            cy = (p00[1] + p10[1] + p11[1] + p01[1]) * 0.25
            # Inward normal points toward axis!
            if cx * n[0] + cy * n[1] > 0:
                n = (-n[0], -n[1], -n[2])
            # Lighter graphite inside bore so it NEVER reads as a solid black hole!
            quads.append({
                "pts": [p00, p01, p11, p10],
                "normal": n,
                "color": shade_rgb(COL_GRAPHITE_INNER, n, light_dir),
                "tag": "inner_bore",
                "band": bi,
                "facet": k,
            })

    # 3. Front annular rim cap at z=158 (facing +Z)
    ro_f = rings_out[-1]
    ri_f = rings_in[-1]
    nf = (0.0, 0.0, 1.0)
    for k in range(8):
        kn = (k + 1) % 8
        quads.append({
            "pts": [ri_f[k], ro_f[k], ro_f[kn], ri_f[kn]],
            "normal": nf,
            "color": shade_rgb((92, 98, 108), nf, light_dir),
            "tag": "front_rim",
            "band": 3,
            "facet": k,
        })

    # 4. Rear annular rim cap at z=126 (facing -Z)
    ro_r = rings_out[0]
    ri_r = rings_in[0]
    nr = (0.0, 0.0, -1.0)
    for k in range(8):
        kn = (k + 1) % 8
        quads.append({
            "pts": [ro_r[k], ri_r[k], ri_r[kn], ro_r[kn]],
            "normal": nr,
            "color": shade_rgb(COL_GRAPHITE_DARK, nr, light_dir),
            "tag": "rear_rim",
            "band": -1,
            "facet": k,
        })

    return quads, rings_out, rings_in


def render_contour(cam: Camera3D, w: int, h: int, annotate: bool = False) -> Image.Image:
    img = Image.new("RGB", (w, h), COL_WHITE)
    draw = ImageDraw.Draw(img)
    quads, rings_out, rings_in = build_cowl_quads()

    # Back-face cull & sort by mean camera depth (back-to-front painter's algorithm; subdivide axially for clean sorting)
    visible = []
    for q in quads:
        pts = q["pts"]
        center = (
            sum(p[0] for p in pts) * 0.25,
            sum(p[1] for p in pts) * 0.25,
            sum(p[2] for p in pts) * 0.25,
        )
        to_cam = vec_norm(vec_sub(cam.eye, center))
        if vec_dot(q["normal"], to_cam) <= 0.0:
            continue
        proj = [cam.project(p) for p in pts]
        mean_z = sum(p[2] for p in proj) * 0.25
        # Inner bore sits behind exterior; slight tie-break priority
        order_bias = 2.0 if q["tag"] == "inner_bore" else (0.0 if q["tag"] != "front_rim" else -1.0)
        visible.append((mean_z + order_bias, proj, q))

    visible.sort(key=lambda item: item[0], reverse=True)

    for _, proj, q in visible:
        poly = [(p[0], p[1]) for p in proj]
        outline_col = COL_LINE if q["tag"] != "inner_bore" else (78, 84, 92)
        draw.polygon(poly, fill=q["color"], outline=outline_col)
        # Crisp dark seam lines
        for i in range(4):
            a = poly[i]
            b = poly[(i + 1) % 4]
            lw = 3 if q["tag"] in ("front_rim", "graphite_lip") else 2
            draw.line([a, b], fill=outline_col, width=lw)

    # Emphasize front opening inner octagon & rear opening inner octagon (showing open white through-bore!)
    # Draw crisp front inner rim edge
    fi_proj = [cam.project(p) for p in rings_in[-1]]
    for k in range(8):
        kn = (k + 1) % 8
        draw.line([(fi_proj[k][0], fi_proj[k][1]), (fi_proj[kn][0], fi_proj[kn][1])], fill=(28, 32, 38), width=3)

    if annotate:
        f_title = load_font(22, True)
        f_sub = load_font(15, False)
        f_lbl = load_font(15, True)
        draw.rectangle([(0, 0), (w, 72)], fill=(24, 28, 36))
        draw.text((20, 12), "H2B 单件前向对接罩外甲 — 几何轮廓约束图（基于 H1 真实八边形截面 z=+126..+158 m）", fill=(240, 244, 250), font=f_title)
        draw.text((20, 44), "长 32.0 m | 后口外对边 44.0 m (R_c=23.8 m) -> 前口外对边 36.2 m (R_c=19.6 m) | 贯通内径 Ø29.3 m (平距 14.65 m，标称 ≥14.5 m)", fill=(185, 200, 220), font=f_sub)

        # Draw dashed cyan guide for rear inner bore opening (z=126) to highlight through-bore visibility
        ri_proj = [cam.project(p) for p in rings_in[0]]
        for k in range(8):
            kn = (k + 1) % 8
            draw.line([(ri_proj[k][0], ri_proj[k][1]), (ri_proj[kn][0], ri_proj[kn][1])], fill=(0, 145, 210), width=3)

        # 5 Key Design Features callouts
        callouts = [
            ((w * 0.52, h * 0.49), (w * 0.72, h * 0.24), "① 中央贯通八边形大空腔\n前口+后口同时穿透可见白底（严禁封口/画黑洞）", (0, 120, 185)),
            ((w * 0.62, h * 0.58), (w * 0.72, h * 0.70), "② 前端收窄石墨倒角口缘\nz=154..158 m，外对边收束至 36.2 m", (45, 52, 62)),
            ((w * 0.37, h * 0.36), (w * 0.04, h * 0.16), "③ 不对称赭金检修条（单侧特征）\nz=144..154 m 上斜侧单瓣，克制点缀", (175, 118, 22)),
            ((w * 0.33, h * 0.56), (w * 0.04, h * 0.68), "④ 骨白陶瓷分瓣装甲 + 石墨嵌槽\nz=144 m 环向分缝，大块面克制刻线", (72, 78, 86)),
            ((w * 0.27, h * 0.44), (w * 0.04, h * 0.43), "⑤ 后端装配接口边界 (z=126 m)\n外对边 44.0 m，与 H1 固定轴港平齐对接", (165, 52, 52)),
        ]
        for (px, py), (tx, ty), text, col in callouts:
            lines = text.split("\n")
            box_w = 348
            box_h = 18 + len(lines) * 21
            anchor_x = (tx + box_w) if tx < w * 0.5 else tx
            draw.line([(px, py), (anchor_x, ty + box_h * 0.5)], fill=col, width=2)
            draw.ellipse([(px - 5, py - 5), (px + 5, py + 5)], fill=col, outline=COL_WHITE, width=2)
            draw.rounded_rectangle([(tx, ty), (tx + box_w, ty + box_h)], radius=6, fill=(248, 250, 252), outline=col, width=2)
            for li, line in enumerate(lines):
                draw.text((tx + 10, ty + 8 + li * 21), line, fill=col if li == 0 else (50, 55, 65), font=f_lbl if li == 0 else f_sub)

        # Footer note
        draw.rectangle([(0, h - 38), (w, h)], fill=(240, 243, 247))
        draw.text((20, h - 29), "视角：对接正面稍上方 3/4 角 (方位 -26°, 仰角 +12°, 35mm 等效) | 注：03 cowl_v1 尚未收到，当前按 H1 实测八边形截面制备，收到 03 后登记偏差。", fill=(60, 68, 80), font=f_sub)

    return img


def main():
    SEND_DIR.mkdir(parents=True, exist_ok=True)
    # Camera slightly left-above +Z docking axis so front opening (+Z=158), left/top exterior flank,
    # AND open pure-white through-bore rear opening (z=126) are all simultaneously unmistakable!
    az_deg = -26.0  # left of +Z axis (-X side, matching Camera A's left-of-axis reading!)
    el_deg = 12.0   # slightly above (+Y)
    dist = 124.0
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    target = (0.0, 0.0, 142.0)
    eye = (
        target[0] + dist * math.cos(el) * math.sin(az),
        target[1] + dist * math.sin(el),
        target[2] + dist * math.cos(el) * math.cos(az),
    )

    cam_clean = Camera3D(eye, target, (0.0, 1.0, 0.0), vfov_deg=34.0, w=1024, h=1024)
    img_clean = render_contour(cam_clean, 1024, 1024, annotate=False)
    p_clean = SEND_DIR / "cowl_control_clean.png"
    img_clean.save(p_clean)

    cam_ann = Camera3D(eye, target, (0.0, 1.0, 0.0), vfov_deg=36.0, w=1280, h=800)
    img_ann = render_contour(cam_ann, 1280, 800, annotate=True)
    p_ann = SEND_DIR / "cowl_control_annotated.png"
    img_ann.save(p_ann)

    meta = {
        "source_geometry": "exp_orbit_station_h1/tools/build_station_glbs.py (commit ffa143041e01e9a947411b73df37603da393df59)",
        "z_range_m": [126.0, 158.0],
        "length_m": 32.0,
        "rear_outer_circumradius_m": 23.8,
        "rear_outer_flat_diameter_m": round(2 * 23.8 * math.cos(math.pi / 8.0), 4),
        "front_outer_circumradius_m": 19.6,
        "front_outer_flat_diameter_m": round(2 * 19.6 * math.cos(math.pi / 8.0), 4),
        "inner_bore_flat_radius_m": OCT_IN_FLAT,
        "inner_bore_circumradius_m": round(OCT_IN_CIRCUM, 4),
        "camera_3_4": {"azimuth_deg": az_deg, "elevation_deg": el_deg, "distance_m": dist, "eye": [round(v, 3) for v in eye], "target": list(target)},
        "recognizable_features_5": [
            "1. Wide open octagonal through-bore cavity (Ø29.3 m flat-to-flat; front & rear openings both clearly visible)",
            "2. Narrowed dark-graphite beveled front docking collar lip (z=154..158 m)",
            "3. Single asymmetric ochre-gold maintenance armor segment on upper flank (z=144..154 m)",
            "4. Segmented matte bone-white ceramic armor plates with restrained dark-graphite panel grooves (z=144 m ring seam)",
            "5. Clean octagonal rear mating boundary at z=126 m (flat span 44.0 m) preserving flush docking-hub fit",
        ],
    }
    (SEND_DIR / "cowl_control_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved:", p_clean, p_ann)


if __name__ == "__main__":
    main()
