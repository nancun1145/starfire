#!/usr/bin/env python3
"""
Starfire-I Orbital Ring Logistics Station (Experiment H1)
Technical Blueprint Generator (1920x1080, 2x supersampled crisp anti-aliased CAD).

Reads ../station_spec.json directly as the single source of truth and outputs:
  ../assets/concept/station_spec_blueprint.png (1920x1080 RGB PNG)
"""

import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# =============================================================================
# Paths & Canvas Configuration
# =============================================================================
SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
SPEC_PATH = EXP_ROOT / "station_spec.json"
OUT_PATH = EXP_ROOT / "assets" / "concept" / "station_spec_blueprint.png"

OUT_W, OUT_H = 1920, 1080
SS = 2  # 2x supersampling -> 3840x2160 internal render -> LANCZOS downsample
W, H = OUT_W * SS, OUT_H * SS

# =============================================================================
# Color Palette (Dark-Slate Aerospace CAD Blueprint)
# =============================================================================
COL_BG = (11, 17, 28)               # #0b111c
COL_PANEL_BG = (14, 22, 36)         # #0e1624
COL_PANEL_HEADER = (19, 31, 50)     # #131f32
COL_GRID_MINOR = (20, 32, 51)       # #142033
COL_GRID_MAJOR = (28, 45, 72)       # #1c2d48
COL_BORDER = (46, 74, 112)          # #2e4a70
COL_TICK = (92, 184, 255)           # #5cb8ff

COL_TEXT_PRI = (236, 243, 252)      # #ecf3fc
COL_TEXT_SEC = (164, 188, 214)      # #a4bcd6
COL_TEXT_MUTED = (108, 134, 166)    # #6c86a6

COL_CYAN = (82, 200, 255)           # #52c8ff
COL_CYAN_DIM = (48, 128, 176)       # #3080b0
COL_CYAN_SOFT = (30, 68, 102)       # #1e4466
COL_BLUE_LINE = (112, 178, 240)     # #70b2f0

# Spec Material Swatches
COL_CERAMIC = (221, 215, 200)       # #ddd7c8
COL_CERAMIC_FILL = (66, 76, 92)     # Blueprint shaded hull body
COL_CERAMIC_EDGE = (221, 215, 200)  # #ddd7c8
COL_GRAPHITE = (61, 66, 73)         # #3d4249
COL_GRAPHITE_HI = (106, 118, 134)   # #6a7686
COL_OCHRE_HI = (212, 155, 56)       # #d49b38 (blueprint highlight)
COL_OCHRE_SPEC = (201, 146, 53)     # #c99235 (exact spec swatch)
COL_PORTHOLE = (246, 213, 148)      # #f6d594

# Functional Diagram Colors
COL_POD_DASH = (245, 158, 46)       # #f59e2e amber expansion envelope
COL_SHUTTLE = (52, 216, 158)        # #34d89e emerald approach corridor
COL_CAM_A = (74, 204, 255)          # #4accff
COL_CAM_B = (182, 136, 255)         # #b688ff
COL_SUN_DEF = (253, 224, 71)        # #fde047
COL_SUN_REL = (251, 113, 133)       # #fb7185
COL_PLANET_SURF = (36, 86, 142)     # #24568e
COL_PLANET_ATMO = (86, 168, 255)    # #56a8ff
COL_GAP_WARN = (250, 198, 72)       # #fac648


# =============================================================================
# Font Loader (Verified Zero-Tofu Noto Sans CJK SC + Mono SC)
# =============================================================================
class FontBook:
    def __init__(self):
        self.sans_reg = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
        self.sans_bold = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
        self.fallback_reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        self.fallback_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        self._cache = {}

    def get(self, size_1x, bold=False, mono=False):
        key = (size_1x, bold, mono)
        if key not in self._cache:
            px = int(round(size_1x * SS))
            path = self.sans_bold if bold else self.sans_reg
            if os.path.exists(path):
                # idx 2 = Noto Sans CJK SC, idx 7 = Noto Sans Mono CJK SC
                idx = 7 if mono else 2
                self._cache[key] = ImageFont.truetype(path, px, index=idx)
            else:
                fb = self.fallback_bold if bold else self.fallback_reg
                self._cache[key] = ImageFont.truetype(fb, px)
        return self._cache[key]


# =============================================================================
# Supersampled CAD Drawing Primitives
# =============================================================================
def S(val):
    return val * SS


def Si(val):
    return int(round(val * SS))


def rgba_over(base_img, draw_fn):
    """Draw alpha-blended shapes onto an RGBA overlay and composite onto base_img."""
    overlay = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    draw_fn(od)
    base_img.alpha_composite(overlay)


def draw_dashed_line(draw, p0, p1, fill, width=1.2, dash=8.0, gap=5.0):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    w = max(1, Si(width))
    while pos < dist:
        end = min(pos + dash, dist)
        draw.line(
            [(S(x0 + ux * pos), S(y0 + uy * pos)), (S(x0 + ux * end), S(y0 + uy * end))],
            fill=fill,
            width=w,
        )
        pos += dash + gap


def draw_dashed_polygon(draw, pts, fill, width=1.4, dash=7.0, gap=4.5):
    n = len(pts)
    for i in range(n):
        draw_dashed_line(draw, pts[i], pts[(i + 1) % n], fill, width=width, dash=dash, gap=gap)


def draw_dashed_circle(draw, cx, cy, r, fill, width=1.0, segments=64, duty=0.55):
    w = max(1, Si(width))
    for i in range(segments):
        a0 = (i / segments) * math.tau
        a1 = ((i + duty) / segments) * math.tau
        p0 = (S(cx + r * math.cos(a0)), S(cy + r * math.sin(a0)))
        p1 = (S(cx + r * math.cos(a1)), S(cy + r * math.sin(a1)))
        draw.line([p0, p1], fill=fill, width=w)


def draw_arrowhead(draw, tip, tail_dir, color, length=9.0, half_w=3.8):
    """Draw a filled crisp triangular arrowhead pointing to tip along unit vector tail_dir."""
    tx, ty = tip
    ux, uy = tail_dir
    px, py = -uy, ux
    base_x = tx - ux * length
    base_y = ty - uy * length
    poly = [
        (S(tx), S(ty)),
        (S(base_x + px * half_w), S(base_y + py * half_w)),
        (S(base_x - px * half_w), S(base_y - py * half_w)),
    ]
    draw.polygon(poly, fill=color)


def draw_arrow(draw, p0, p1, color, width=1.6, head_len=9.0, head_hw=3.6, double=False, dashed=False):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    start = (x0 + ux * (head_len * 0.7 if double else 0), y0 + uy * (head_len * 0.7 if double else 0))
    end = (x1 - ux * (head_len * 0.7), y1 - uy * (head_len * 0.7))
    if dashed:
        draw_dashed_line(draw, start, end, color, width=width, dash=7.0, gap=4.5)
    else:
        draw.line([(S(start[0]), S(start[1])), (S(end[0]), S(end[1]))], fill=color, width=max(1, Si(width)))
    draw_arrowhead(draw, p1, (ux, uy), color, length=head_len, half_w=head_hw)
    if double:
        draw_arrowhead(draw, p0, (-ux, -uy), color, length=head_len, half_w=head_hw)


def draw_dimension(
    draw,
    p0,
    p1,
    label,
    font,
    color=COL_CYAN,
    ext_from0=None,
    ext_from1=None,
    text_offset=(0, -14),
    bg_color=COL_PANEL_BG,
    arrow_len=7.5,
):
    """Draw a standard engineering dimension bar with extension lines, double arrows, and pill label."""
    if ext_from0 is not None:
        draw.line([(S(ext_from0[0]), S(ext_from0[1])), (S(p0[0]), S(p0[1]))], fill=COL_CYAN_DIM, width=max(1, Si(0.9)))
    if ext_from1 is not None:
        draw.line([(S(ext_from1[0]), S(ext_from1[1])), (S(p1[0]), S(p1[1]))], fill=COL_CYAN_DIM, width=max(1, Si(0.9)))

    # Perpendicular tick marks at ends
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist > 1e-4:
        ux, uy = dx / dist, dy / dist
        px, py = -uy * 4.0, ux * 4.0
        draw.line([(S(p0[0] - px), S(p0[1] - py)), (S(p0[0] + px), S(p0[1] + py))], fill=color, width=max(1, Si(1.0)))
        draw.line([(S(p1[0] - px), S(p1[1] - py)), (S(p1[0] + px), S(p1[1] + py))], fill=color, width=max(1, Si(1.0)))

    draw_arrow(draw, p0, p1, color, width=1.15, head_len=arrow_len, head_hw=3.0, double=True)

    mx = (p0[0] + p1[0]) * 0.5 + text_offset[0]
    my = (p0[1] + p1[1]) * 0.5 + text_offset[1]
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = (bbox[2] - bbox[0]) / SS
    th = (bbox[3] - bbox[1]) / SS
    pad_x, pad_y = 4.0, 2.0
    if bg_color is not None:
        draw.rectangle(
            [S(mx - tw * 0.5 - pad_x), S(my - th * 0.5 - pad_y), S(mx + tw * 0.5 + pad_x), S(my + th * 0.5 + pad_y)],
            fill=bg_color,
        )
    draw.text((S(mx - tw * 0.5), S(my - th * 0.5 - 1.2)), label, font=font, fill=color)


def draw_callout(draw, anchor, elbow, text_lines, fonts, color=COL_TEXT_PRI, line_col=COL_CYAN, align="left", dot_r=2.8):
    """Draw a leader line with anchor dot, elbow, horizontal shelf, and clean multi-line text."""
    ax, ay = anchor
    ex, ey = elbow
    line_w = max(1, Si(1.05))

    # Measure text block
    max_tw = 0.0
    heights = []
    for i, line in enumerate(text_lines):
        f = fonts[min(i, len(fonts) - 1)]
        bb = draw.textbbox((0, 0), line, font=f)
        tw = (bb[2] - bb[0]) / SS
        th = (bb[3] - bb[1]) / SS
        max_tw = max(max_tw, tw)
        heights.append(th)

    shelf_len = min(max_tw + 6.0, 145.0)
    sx_end = ex + (shelf_len if align == "left" else -shelf_len)

    # Leader segments
    draw.line([(S(ax), S(ay)), (S(ex), S(ey))], fill=line_col, width=line_w)
    draw.line([(S(ex), S(ey)), (S(sx_end), S(ey))], fill=line_col, width=line_w)
    draw.ellipse([S(ax - dot_r), S(ay - dot_r), S(ax + dot_r), S(ay + dot_r)], fill=line_col)

    # Render lines above and below shelf (first line above shelf, extra lines below)
    y_cursor = ey - heights[0] - 4.0
    for i, line in enumerate(text_lines):
        f = fonts[min(i, len(fonts) - 1)]
        bb = draw.textbbox((0, 0), line, font=f)
        tw = (bb[2] - bb[0]) / SS
        tx = (ex + 3.0) if align == "left" else (ex - 3.0 - tw)
        c = color if i == 0 else COL_TEXT_SEC
        draw.text((S(tx), S(y_cursor)), line, font=f, fill=c)
        if i == 0:
            y_cursor = ey + 3.0
        else:
            y_cursor += heights[i] + 3.0


def annulus_polygon(cx, cy, r_in, r_out, deg_start, deg_end, steps=96, y_up=True):
    """Build closed polygon vertices for a circular annular sector in logical px."""
    sign = -1.0 if y_up else 1.0
    outer = []
    inner = []
    for i in range(steps + 1):
        a = math.radians(deg_start + (deg_end - deg_start) * (i / steps))
        ca, sa = math.cos(a), math.sin(a) * sign
        outer.append((S(cx + r_out * ca), S(cy + r_out * sa)))
        inner.append((S(cx + r_in * ca), S(cy + r_in * sa)))
    return outer + list(reversed(inner))


def draw_panel_frame(img, draw, rect, panel_num, title_en, title_zh, fonts, grid_step=24):
    """Draw dark-slate CAD panel background, subtle grid, title header bar, and corner ticks."""
    x0, y0, x1, y1 = rect
    header_h = 30

    # Panel fill
    draw.rectangle([S(x0), S(y0), S(x1), S(y1)], fill=COL_PANEL_BG)

    # CAD grid strictly inside body
    gx = x0 + grid_step
    idx = 1
    while gx < x1:
        col = COL_GRID_MAJOR if (idx % 4 == 0) else COL_GRID_MINOR
        draw.line([(S(gx), S(y0 + header_h)), (S(gx), S(y1))], fill=col, width=max(1, Si(0.6)))
        gx += grid_step
        idx += 1
    gy = y0 + header_h + grid_step
    idy = 1
    while gy < y1:
        col = COL_GRID_MAJOR if (idy % 4 == 0) else COL_GRID_MINOR
        draw.line([(S(x0), S(gy)), (S(x1), S(gy))], fill=col, width=max(1, Si(0.6)))
        gy += grid_step
        idy += 1

    # Header bar
    draw.rectangle([S(x0), S(y0), S(x1), S(y0 + header_h)], fill=COL_PANEL_HEADER)
    draw.line([(S(x0), S(y0 + header_h)), (S(x1), S(y0 + header_h))], fill=COL_BORDER, width=max(1, Si(1.0)))

    # Badge pill
    badge_w = 58
    draw.rectangle([S(x0 + 8), S(y0 + 5), S(x0 + 8 + badge_w), S(y0 + header_h - 5)], fill=(25, 62, 98), outline=COL_CYAN, width=max(1, Si(0.9)))
    f_badge = fonts.get(10.5, bold=True, mono=True)
    draw.text((S(x0 + 15), S(y0 + 7)), f"FIG {panel_num}", font=f_badge, fill=COL_CYAN)

    # Title EN + ZH
    f_title = fonts.get(12.5, bold=True)
    f_zh = fonts.get(11.5, bold=False)
    draw.text((S(x0 + 76), S(y0 + 6)), title_en, font=f_title, fill=COL_TEXT_PRI)
    bb = draw.textbbox((0, 0), title_en, font=f_title)
    en_w = (bb[2] - bb[0]) / SS
    draw.text((S(x0 + 88 + en_w), S(y0 + 7)), f"·  {title_zh}", font=f_zh, fill=COL_TEXT_SEC)

    # Outer border + corner ticks
    draw.rectangle([S(x0), S(y0), S(x1), S(y1)], outline=COL_BORDER, width=max(1, Si(1.2)))
    tk = 9
    tw = max(1, Si(1.8))
    for cx, cy, dx, dy in [
        (x0, y0, 1, 1),
        (x1, y0, -1, 1),
        (x0, y1, 1, -1),
        (x1, y1, -1, -1),
    ]:
        draw.line([(S(cx), S(cy)), (S(cx + dx * tk), S(cy))], fill=COL_TICK, width=tw)
        draw.line([(S(cx), S(cy)), (S(cx), S(cy + dy * tk))], fill=COL_TICK, width=tw)


def draw_lattice_truss(draw, p0, p1, half_width, bays, edge_col, brace_col, edge_w=1.5, brace_w=0.9):
    """Draw an open aerospace X-braced lattice truss bar between p0 and p1."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy * half_width, ux * half_width

    # Longitudinal chords
    draw.line([(S(x0 + nx), S(y0 + ny)), (S(x1 + nx), S(y1 + ny))], fill=edge_col, width=max(1, Si(edge_w)))
    draw.line([(S(x0 - nx), S(y0 - ny)), (S(x1 - nx), S(y1 - ny))], fill=edge_col, width=max(1, Si(edge_w)))

    bw = max(1, Si(brace_w))
    for i in range(bays):
        t0 = i / bays
        t1 = (i + 1) / bays
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        # Cross-rung + X-diagonals
        draw.line([(S(ax + nx), S(ay + ny)), (S(ax - nx), S(ay - ny))], fill=brace_col, width=bw)
        draw.line([(S(ax + nx), S(ay + ny)), (S(bx - nx), S(by - ny))], fill=brace_col, width=bw)
        draw.line([(S(ax - nx), S(ay - ny)), (S(bx + nx), S(by + ny))], fill=brace_col, width=bw)
    draw.line([(S(x1 + nx), S(y1 + ny)), (S(x1 - nx), S(y1 - ny))], fill=brace_col, width=bw)


# =============================================================================
# PANEL 1: Front Elevation (X-Y Plane)
# =============================================================================
def render_panel_1_front(img, draw, rect, spec, fonts):
    draw_panel_frame(img, draw, rect, "01", "FRONT ELEVATION (X-Y PLANE)", "正视图 · 旋转居住环与接口包络", fonts)

    x0, y0, x1, y1 = rect
    ring = spec["objects"]["habitat_ring_rotating"]
    yoke = spec["objects"]["bearing_yoke_fixed"]
    hub = spec["objects"]["hub_fixed_spine"]
    rads = spec["objects"]["radiator_wings_fixed"]
    port = spec["objects"]["cargo_interface_port"]
    pod = spec["objects"]["cargo_pod_01"]

    cx, cy = x0 + 388.0, y0 + 278.0
    sc = 1.22  # px per meter (R=148m -> 180.6px)

    def xy(mx, my):
        return (cx + mx * sc, cy - my * sc)

    r_out = ring["outer_radius_m"] * sc
    r_in = ring["inner_radius_m"] * sc
    r_maj = ring["major_radius_m"] * sc
    r_rotor_in = ring["bearing_rotor_inner_radius_m"] * sc
    r_rotor_out = ring["bearing_rotor_outer_radius_m"] * sc
    r_stator_out = yoke["outer_stator_radius_m"] * sc
    r_stator_in = yoke["inner_radius_m"] * sc
    r_bay_in = hub["docking_bay_inner_radius_m"] * sc

    # Centerlines
    draw_dashed_line(draw, (cx - r_out - 28, cy), (cx + r_out + 28, cy), COL_CYAN_SOFT, width=0.9, dash=10, gap=6)
    draw_dashed_line(draw, (cx, cy - r_out - 26), (cx, cy + r_out + 24), COL_CYAN_SOFT, width=0.9, dash=10, gap=6)

    # 1. Asymmetric Radiator Wings Behind (z = -135..-150m)
    def draw_wings_alpha(od):
        for w in rads["wings"]:
            rx0, ry0 = xy(w["root_local_m"][0], w["root_local_m"][1])
            rx1, ry1 = xy(w["tip_local_m"][0], w["tip_local_m"][1])
            dx, dy = rx1 - rx0, ry1 - ry0
            L = math.hypot(dx, dy)
            px, py = -dy / L, dx / L
            # Wing visual projected width in front view (angled slight chord projection for clarity)
            hw = max(7.5, w["chord_m"] * 0.28 * sc)
            poly = [
                (S(rx0 + px * hw), S(ry0 + py * hw)),
                (S(rx1 + px * hw * 0.92), S(ry1 + py * hw * 0.92)),
                (S(rx1 - px * hw * 0.92), S(ry1 - py * hw * 0.92)),
                (S(rx0 - px * hw), S(ry0 - py * hw)),
            ]
            od.polygon(poly, fill=(38, 54, 78, 175), outline=(104, 146, 194, 210), width=max(1, Si(1.2)))
            # Radiator fin slats
            slats = 10
            for k in range(1, slats):
                t = k / slats
                sx = rx0 + dx * t
                sy = ry0 + dy * t
                hwk = hw * (1.0 - 0.08 * t)
                od.line(
                    [(S(sx + px * hwk), S(sy + py * hwk)), (S(sx - px * hwk), S(sy - py * hwk))],
                    fill=(82, 118, 160, 140),
                    width=max(1, Si(0.8)),
                )
            # Center spar
            od.line([(S(rx0), S(ry0)), (S(rx1), S(ry1))], fill=(138, 176, 216, 170), width=max(1, Si(1.0)))

    rgba_over(img, draw_wings_alpha)

    # 2. Rotating Habitat Ring Base Body (Bone Ceramic + Inner Graphite Truss Band)
    def draw_ring_body(od):
        full_ring = annulus_polygon(cx, cy, r_in, r_out, 0, 360, steps=180, y_up=True)
        od.polygon(full_ring, fill=(44, 58, 78, 225))
        # Inner graphite structural rim
        truss_band = annulus_polygon(cx, cy, r_in, r_in + 9.0 * sc, 0, 360, steps=160, y_up=True)
        od.polygon(truss_band, fill=(46, 52, 62, 235))
        # Outer ceramic bright rim band
        cer_band = annulus_polygon(cx, cy, r_in + 10.0 * sc, r_out - 2.0 * sc, 0, 360, steps=160, y_up=True)
        od.polygon(cer_band, fill=(108, 114, 118, 110))

        # Ochre-Gold Maintenance Sector (44 deg - 78 deg, highlighted in #d49b38)
        sec = ring["ochre_maintenance_sector"]
        a0 = sec["start_angle_deg_at_t0"]
        a1 = sec["end_angle_deg_at_t0"]
        ochre_poly = annulus_polygon(cx, cy, r_in + 2.0 * sc, r_out + 2.5 * sc, a0, a1, steps=48, y_up=True)
        od.polygon(ochre_poly, fill=(212, 155, 56, 215), outline=(248, 206, 112, 255), width=max(1, Si(1.8)))
        # Asymmetric service gantry ribs on ochre sector outer rim
        for deg in (49, 58, 67, 74):
            ra = math.radians(deg)
            p_in = (S(cx + (r_in + 3 * sc) * math.cos(ra)), S(cy - (r_in + 3 * sc) * math.sin(ra)))
            p_out = (S(cx + (r_out + 6.5 * sc) * math.cos(ra)), S(cy - (r_out + 6.5 * sc) * math.sin(ra)))
            od.line([p_in, p_out], fill=(255, 224, 150, 240), width=max(1, Si(1.4)))

    rgba_over(img, draw_ring_body)

    # Crisp outer & inner ceramic hull contours + pitch circle + panel seams
    draw.ellipse([S(cx - r_out), S(cy - r_out), S(cx + r_out), S(cy + r_out)], outline=COL_CERAMIC, width=max(1, Si(2.0)))
    draw.ellipse([S(cx - r_in), S(cy - r_in), S(cx + r_in), S(cy + r_in)], outline=COL_CERAMIC, width=max(1, Si(1.6)))
    draw_dashed_circle(draw, cx, cy, r_maj, COL_CYAN_DIM, width=0.85, segments=72, duty=0.5)

    # Ceramic hull radial panel joints (every 15 deg) + warm porthole dots
    for deg in range(0, 360, 15):
        ra = math.radians(deg)
        ca, sa = math.cos(ra), math.sin(ra)
        p_a = (S(cx + r_in * ca), S(cy - r_in * sa))
        p_b = (S(cx + r_out * ca), S(cy - r_out * sa))
        draw.line([p_a, p_b], fill=(138, 152, 168), width=max(1, Si(0.75)))
        # Sparse warm portholes along inner-mid belt
        if deg % 30 != 0:
            rm = (r_in + r_out) * 0.5
            px_p, py_p = cx + rm * ca, cy - rm * sa
            draw.ellipse([S(px_p - 1.5), S(py_p - 1.5), S(px_p + 1.5), S(py_p + 1.5)], fill=COL_PORTHOLE)

    # 3. Three Radial Lattice Spokes (90 deg, 210 deg, 330 deg)
    for deg in ring["spoke_angles_deg_at_t0"]:
        ra = math.radians(deg)
        ca, sa = math.cos(ra), math.sin(ra)
        sp0 = (cx + r_rotor_out * ca, cy - r_rotor_out * sa)
        sp1 = (cx + r_in * ca, cy - r_in * sa)
        draw_lattice_truss(draw, sp0, sp1, half_width=7.5 * sc, bays=7, edge_col=COL_CERAMIC, brace_col=COL_GRAPHITE_HI, edge_w=1.45, brace_w=0.95)
        # Angle tag right outside ring
        tag_r = r_out + 15.0
        tx, ty = cx + tag_r * ca, cy - tag_r * sa
        f_ang = fonts.get(10.0, bold=True, mono=True)
        lbl = f"{int(deg)}°"
        bb = draw.textbbox((0, 0), lbl, font=f_ang)
        tw, th = (bb[2] - bb[0]) / SS, (bb[3] - bb[1]) / SS
        draw.text((S(tx - tw * 0.5), S(ty - th * 0.5 - 1)), lbl, font=f_ang, fill=COL_CYAN)

    # 4. Bearing Rotor, 3.5m Clearance Annulus, Stationary Bearing Yoke, Fore Hub Docking Mouth
    def draw_hub_assembly(od):
        # Rotating bearing outer collar (r = 29.5..38m)
        rot_poly = annulus_polygon(cx, cy, r_rotor_in, r_rotor_out, 0, 360, steps=96)
        od.polygon(rot_poly, fill=(76, 92, 114, 240), outline=(221, 215, 200, 255), width=max(1, Si(1.4)))
        # Highlighted 3.5m radial clearance gap (r = 26.0..29.5m)
        gap_poly = annulus_polygon(cx, cy, r_stator_out, r_rotor_in, 0, 360, steps=96)
        od.polygon(gap_poly, fill=(250, 198, 72, 165))
        # Stationary bearing yoke stator (r = 18..26m, Ø52m outer)
        stat_poly = annulus_polygon(cx, cy, r_stator_in, r_stator_out, 0, 360, steps=96)
        od.polygon(stat_poly, fill=(44, 62, 86, 245), outline=(82, 200, 255, 255), width=max(1, Si(1.5)))
        # Forward octagonal docking bay mouth (inner Ø29m -> r = 14.5m)
        oct_out = []
        oct_in = []
        for k in range(8):
            a = math.radians(k * 45 + 22.5)
            oct_out.append((S(cx + r_stator_in * math.cos(a)), S(cy - r_stator_in * math.sin(a))))
            oct_in.append((S(cx + r_bay_in * math.cos(a)), S(cy - r_bay_in * math.sin(a))))
        od.polygon(oct_out, fill=(58, 68, 82, 245), outline=(221, 215, 200, 240), width=max(1, Si(1.2)))
        od.polygon(oct_in, fill=(10, 16, 28, 255), outline=(82, 200, 255, 230), width=max(1, Si(1.2)))

    rgba_over(img, draw_hub_assembly)
    # Center crosshair inside docking bay
    draw.line([(S(cx - 8), S(cy)), (S(cx + 8), S(cy))], fill=COL_PORTHOLE, width=max(1, Si(1.0)))
    draw.line([(S(cx), S(cy - 8)), (S(cx), S(cy + 8))], fill=COL_PORTHOLE, width=max(1, Si(1.0)))

    # 5. Cargo Interface Port (-24, -14, +88)m & Dashed Cargo Pod 01 Expansion Envelope
    px_m, py_m = port["position_local_m"][0], port["position_local_m"][1]
    nx_m, ny_m = port["outward_normal_local"][0], port["outward_normal_local"][1]
    p_cx, p_cy = xy(px_m, py_m)
    # Port collar projected along outward normal (octagon/flange rectangle + circular bore)
    ax_u, ay_u = nx_m, -ny_m  # screen-space outward axis (y flipped)
    tx_u, ty_u = -ay_u, ax_u  # perpendicular
    collar_r = port["collar_outer_radius_m"] * sc
    collar_in_r = port["collar_inner_radius_m"] * sc

    # Port mounting neck from hub core to (-24, -14)
    neck_w = collar_r * 0.72
    neck_poly = [
        (S(cx + tx_u * neck_w), S(cy + ty_u * neck_w)),
        (S(p_cx + tx_u * collar_r), S(p_cy + ty_u * collar_r)),
        (S(p_cx - tx_u * collar_r), S(p_cy - ty_u * collar_r)),
        (S(cx - tx_u * neck_w), S(cy - ty_u * neck_w)),
    ]
    draw.polygon(neck_poly, fill=(52, 64, 80), outline=COL_CERAMIC, width=max(1, Si(1.3)))
    draw.ellipse([S(p_cx - collar_r * 0.65), S(p_cy - collar_r * 0.65), S(p_cx + collar_r * 0.65), S(p_cy + collar_r * 0.65)], fill=(20, 30, 46), outline=COL_CYAN, width=max(1, Si(1.4)))
    draw.ellipse([S(p_cx - collar_in_r * 0.55), S(p_cy - collar_in_r * 0.55), S(p_cx + collar_in_r * 0.55), S(p_cy + collar_in_r * 0.55)], fill=(12, 18, 30), outline=COL_POD_DASH, width=max(1, Si(1.1)))

    # Dashed Cargo Pod 01 Expansion Envelope centered at (-49, -28.6), 44m along axis x 26m perp
    pod_cx, pod_cy = xy(pod["center_local_m"][0], pod["center_local_m"][1])
    half_l = (pod["dimensions_m"][0] * 0.5) * sc
    half_w = (pod["dimensions_m"][1] * 0.5) * sc
    pod_corners = [
        (pod_cx - ax_u * half_l + tx_u * half_w, pod_cy - ay_u * half_l + ty_u * half_w),
        (pod_cx + ax_u * half_l + tx_u * half_w, pod_cy + ay_u * half_l + ty_u * half_w),
        (pod_cx + ax_u * half_l - tx_u * half_w, pod_cy + ay_u * half_l - ty_u * half_w),
        (pod_cx - ax_u * half_l - tx_u * half_w, pod_cy - ay_u * half_l - ty_u * half_w),
    ]

    def draw_pod_fill(od):
        od.polygon([(S(x), S(y)) for x, y in pod_corners], fill=(245, 158, 46, 38))

    rgba_over(img, draw_pod_fill)
    draw_dashed_polygon(draw, pod_corners, COL_POD_DASH, width=1.6, dash=6.5, gap=4.0)

    # 6. Rotation Direction Indicator Arc (CCW around +Z)
    rot_r = r_out + 16.0
    arc_pts = []
    for i in range(25):
        deg = 112 + i * (36 / 24)
        ra = math.radians(deg)
        arc_pts.append((cx + rot_r * math.cos(ra), cy - rot_r * math.sin(ra)))
    for i in range(len(arc_pts) - 1):
        draw.line([(S(arc_pts[i][0]), S(arc_pts[i][1])), (S(arc_pts[i + 1][0]), S(arc_pts[i + 1][1]))], fill=COL_OCHRE_HI, width=max(1, Si(1.6)))
    # Arrowhead at CCW tip (148 deg)
    d_tip = (arc_pts[-1][0] - arc_pts[-2][0], arc_pts[-1][1] - arc_pts[-2][1])
    dl = math.hypot(d_tip[0], d_tip[1])
    draw_arrowhead(draw, arc_pts[-1], (d_tip[0] / dl, d_tip[1] / dl), COL_OCHRE_HI, length=8.5, half_w=3.5)

    # 7. Crisp Dimensions & Callouts (Zero Overlaps — Carefully Placed in Margins)
    f_dim = fonts.get(10.5, bold=True, mono=True)
    f_lbl_b = fonts.get(10.5, bold=True)
    f_lbl_s = fonts.get(9.5, bold=False)

    # Outer Ø296m dimension bar at bottom of ring
    dim_y_bot = cy + r_out + 24.0
    draw_dimension(
        draw,
        (cx - r_out, dim_y_bot),
        (cx + r_out, dim_y_bot),
        "Ø296m OUTER  (R=148m · 38m THICK)",
        f_dim,
        color=COL_CYAN,
        ext_from0=(cx - r_out, cy + 12),
        ext_from1=(cx + r_out, cy + 12),
        text_offset=(0, 12),
    )

    # Inner Ø216m vertical dimension bar cleanly on right side
    dim_x_in = cx + r_out + 22.0
    draw_dimension(
        draw,
        (dim_x_in, cy - r_in),
        (dim_x_in, cy + r_in),
        "Ø216m INNER",
        f_dim,
        color=COL_BLUE_LINE,
        ext_from0=(cx + 14, cy - r_in),
        ext_from1=(cx + 14, cy + r_in),
        text_offset=(48, 0),
    )

    # Callout 1 (Upper-Right): Ochre-Gold Maintenance Sector 44°-78°
    a_mid = math.radians(61.0)
    draw_callout(
        draw,
        (cx + (r_out + 2) * math.cos(a_mid), cy - (r_out + 2) * math.sin(a_mid)),
        (x1 - 242, y0 + 78),
        ["OCHRE-GOLD SECTOR 44°–78°", "赭金检修段 (#d49b38 · 34°跨角)"],
        [f_lbl_b, f_lbl_s],
        color=COL_OCHRE_HI,
        line_col=COL_OCHRE_HI,
        align="left",
    )

    # Callout 2 (Upper-Mid-Right): Stationary Bearing Yoke Ø52m + 3.5m gap
    draw_callout(
        draw,
        (cx + r_stator_out * 0.90, cy - r_stator_out * 0.44),
        (x1 - 242, y0 + 196),
        ["BEARING YOKE Ø52m STATOR", "止转轴承定子 + 3.5m 径向净空"],
        [f_lbl_b, f_lbl_s],
        color=COL_GAP_WARN,
        line_col=COL_GAP_WARN,
        align="left",
    )

    # Callout 3 (Lower-Right): 3 Radial Spokes & Rotation Rate (routed cleanly below 330° tag)
    a_sp = math.radians(330.0)
    draw_callout(
        draw,
        (cx + (r_in * 0.62) * math.cos(a_sp), cy - (r_in * 0.62) * math.sin(a_sp)),
        (x1 - 242, y0 + 422),
        ["3 RADIAL SPOKES (90°/210°/330°)", "三辐桁架 · ω=0.6283 rad/s (6 RPM)"],
        [f_lbl_b, f_lbl_s],
        color=COL_TEXT_PRI,
        line_col=COL_CYAN,
        align="left",
    )

    # Callout 4 (Upper-Left): Asymmetric Radiator Wings Behind
    w0_tip = xy(rads["wings"][0]["tip_local_m"][0], rads["wings"][0]["tip_local_m"][1])
    draw_callout(
        draw,
        (w0_tip[0] - 5, w0_tip[1] + 10),
        (x0 + 196, y0 + 78),
        ["AFT RADIATOR WINGS (BEHIND)", "非对称后段散热翼 (z = -135..-150m)"],
        [f_lbl_b, f_lbl_s],
        color=COL_BLUE_LINE,
        line_col=COL_BLUE_LINE,
        align="right",
    )

    # Callout 5 (Mid-Left): Rotation Arrow Label
    draw_callout(
        draw,
        arc_pts[10],
        (x0 + 186, y0 + 178),
        ["HABITAT RING ROTATION", "CCW +Z · 360° / 10.0s 完整闭环"],
        [f_lbl_b, f_lbl_s],
        color=COL_OCHRE_HI,
        line_col=COL_OCHRE_HI,
        align="right",
    )

    # Callout 6 (Lower-Left): cargo_interface_port + cargo_pod_01 dashed envelope
    draw_callout(
        draw,
        (pod_cx - 10, pod_cy + 14),
        (x0 + 206, y0 + 412),
        ["cargo_pod_01 EXPANSION (DASHED)", "前段接口 (-24,-14,+88)m · 44×26×32m"],
        [f_lbl_b, f_lbl_s],
        color=COL_POD_DASH,
        line_col=COL_POD_DASH,
        align="right",
    )

    # Coordinate Triad (+X right, +Y up, +Z out of page) in bottom-left of Panel 1
    tx0, ty0 = x0 + 36, y1 - 32
    draw_arrow(draw, (tx0, ty0), (tx0 + 34, ty0), COL_CYAN, width=1.4, head_len=6.5, head_hw=2.8)
    draw_arrow(draw, (tx0, ty0), (tx0, ty0 - 34), COL_CYAN, width=1.4, head_len=6.5, head_hw=2.8)
    draw.ellipse([S(tx0 - 4), S(ty0 - 4), S(tx0 + 4), S(ty0 + 4)], fill=COL_PANEL_BG, outline=COL_CYAN, width=max(1, Si(1.2)))
    draw.ellipse([S(tx0 - 1.4), S(ty0 - 1.4), S(tx0 + 1.4), S(ty0 + 1.4)], fill=COL_CYAN)
    f_ax = fonts.get(9.5, bold=True, mono=True)
    draw.text((S(tx0 + 38), S(ty0 - 7)), "+X", font=f_ax, fill=COL_CYAN)
    draw.text((S(tx0 - 7), S(ty0 - 49)), "+Y", font=f_ax, fill=COL_CYAN)
    draw.text((S(tx0 + 8), S(ty0 + 5)), "+Z OUT", font=f_ax, fill=COL_TEXT_MUTED)


# =============================================================================
# PANEL 2: Longitudinal Section (Y-Z Elevation + Aligned X-Z Plan)
# =============================================================================
def render_panel_2_section(img, draw, rect, spec, fonts):
    draw_panel_frame(img, draw, rect, "02", "LONGITUDINAL SECTION (Y-Z & X-Z PROJECTION)", "纵剖面与俯视投影 · 净空与穿梭船走廊", fonts)

    x0, y0, x1, y1 = rect
    ring = spec["objects"]["habitat_ring_rotating"]
    yoke = spec["objects"]["bearing_yoke_fixed"]
    hub = spec["objects"]["hub_fixed_spine"]
    rads = spec["objects"]["radiator_wings_fixed"]
    port = spec["objects"]["cargo_interface_port"]
    pod = spec["objects"]["cargo_pod_01"]
    kfs = spec["playback"]["shuttle_keyframes"]

    # Shared horizontal Z axis across both Y-Z (top) and X-Z (bottom)
    # z in [-215, +415] -> span 630m over ~936px => sz = 1.48 px/m
    sz = 1.48
    z_origin_x = x0 + 34.0 + 215.0 * sz  # z=0 at x0 + 352.2

    def zx(z_m):
        return z_origin_x + z_m * sz

    # Section divider between Y-Z Elevation and X-Z Plan Strip
    split_y = y0 + 362.0
    cy_yz = y0 + 206.0
    sy_yz = 0.72  # ±155m -> ±111.6px (y0+94 .. y0+318)

    cy_xz = y0 + 438.0
    sx_xz = 0.36  # ±148m -> ±53px (y0+385 .. y0+491)

    def yz(z_m, y_m):
        return (zx(z_m), cy_yz - y_m * sy_yz)

    def xz(z_m, x_m):
        return (zx(z_m), cy_xz + x_m * sx_xz)  # +X downward in standard right-handed top plan (looking from +Y)

    # Sub-view divider & tags
    draw.line([(S(x0 + 10), S(split_y)), (S(x1 - 10), S(split_y))], fill=COL_BORDER, width=max(1, Si(1.0)))
    f_sub = fonts.get(9.6, bold=True, mono=True)
    draw.text((S(x0 + 14), S(y0 + 35)), "A. SIDE ELEVATION (Y-Z)", font=f_sub, fill=COL_CYAN)
    draw.text((S(x0 + 14), S(split_y + 5)), "B. ALIGNED TOP PLAN (X-Z · SHARED Z DATUM)", font=f_sub, fill=COL_CYAN)

    # Vertical Z datum guide lines spanning BOTH projections
    for z_val, col in [
        (-195.0, COL_GRID_MAJOR),
        (-124.0, (44, 72, 108)),
        (-19.0, (54, 88, 126)),
        (0.0, COL_CYAN_SOFT),
        (19.0, (54, 88, 126)),
        (72.0, (92, 68, 36)),
        (158.0, (44, 84, 118)),
        (388.0, (32, 86, 74)),
    ]:
        draw_dashed_line(draw, (zx(z_val), y0 + 74), (zx(z_val), y1 - 24), col, width=0.8, dash=5, gap=5)

    # Centerlines
    draw_dashed_line(draw, (x0 + 20, cy_yz), (x1 - 16, cy_yz), COL_CYAN_SOFT, width=0.9, dash=12, gap=6)
    draw_dashed_line(draw, (x0 + 20, cy_xz), (x1 - 16, cy_xz), COL_CYAN_SOFT, width=0.9, dash=12, gap=6)

    # -------------------------------------------------------------------------
    # A. Y-Z SIDE ELEVATION
    # -------------------------------------------------------------------------
    # 1. Stationary Axial Spine (z = -195..+158m, core R=22m)
    core_r = hub["core_radius_m"] * sy_yz
    bay_r = hub["docking_bay_inner_radius_m"] * sy_yz
    bay_depth = hub["docking_bay_interior_depth_m"]

    # Aft spine body (-195..-26m) with truss bay (-95..-26m) & pressure module (-195..-95m)
    draw.rectangle([S(zx(-195)), S(cy_yz - core_r * 0.85), S(zx(-95)), S(cy_yz + core_r * 0.85)], fill=(44, 56, 72), outline=COL_CERAMIC, width=max(1, Si(1.4)))
    draw_lattice_truss(draw, (zx(-95), cy_yz), (zx(-24), cy_yz), half_width=core_r * 0.72, bays=6, edge_col=COL_CERAMIC, brace_col=COL_GRAPHITE_HI, edge_w=1.3, brace_w=0.9)
    # Aft nozzle cap
    draw.rectangle([S(zx(-195)), S(cy_yz - core_r * 0.55), S(zx(-182)), S(cy_yz + core_r * 0.55)], fill=COL_GRAPHITE, outline=COL_CYAN_DIM, width=max(1, Si(1.1)))

    # Fore spine truss (+24..+68m) + Fore docking hub (+68..+158m)
    draw_lattice_truss(draw, (zx(24), cy_yz), (zx(68), cy_yz), half_width=core_r * 0.72, bays=4, edge_col=COL_CERAMIC, brace_col=COL_GRAPHITE_HI, edge_w=1.3, brace_w=0.9)
    draw.rectangle([S(zx(68)), S(cy_yz - core_r), S(zx(158)), S(cy_yz + core_r)], fill=(54, 66, 84), outline=COL_CERAMIC, width=max(1, Si(1.5)))
    # Cutaway Docking Bay Interior (z = +126..+158m, inner Ø29m)
    draw.rectangle([S(zx(158 - bay_depth)), S(cy_yz - bay_r), S(zx(158)), S(cy_yz + bay_r)], fill=(12, 22, 38), outline=COL_CYAN, width=max(1, Si(1.4)))
    # Docking guide lights along bay interior walls
    for zg in (132, 140, 148, 155):
        draw.ellipse([S(zx(zg) - 1.5), S(cy_yz - bay_r + 2.5), S(zx(zg) + 1.5), S(cy_yz - bay_r + 5.5)], fill=COL_PORTHOLE)
        draw.ellipse([S(zx(zg) - 1.5), S(cy_yz + bay_r - 5.5), S(zx(zg) + 1.5), S(cy_yz + bay_r - 2.5)], fill=COL_PORTHOLE)

    # 2. Asymmetric Radiator Wings (Y-Z side profile)
    def draw_yz_wings(od):
        for w in rads["wings"]:
            mz = (w["root_local_m"][2] + w["tip_local_m"][2]) * 0.5
            hc = w["chord_m"] * 0.5
            y_r = w["root_local_m"][1]
            y_t = w["tip_local_m"][1]
            z0_w, z1_w = mz - hc, mz + hc
            y_lo = min(y_r, y_t)
            y_hi = max(y_r, y_t)
            is_trim = "trim" in w["id"]
            fill_c = (44, 62, 88, 130) if is_trim else (44, 64, 94, 195)
            out_c = (112, 156, 204, 180) if is_trim else (130, 184, 238, 240)
            p_tl = yz(z0_w, y_hi)
            p_br = yz(z1_w, y_lo)
            od.rectangle([S(p_tl[0]), S(p_tl[1]), S(p_br[0]), S(p_br[1])], fill=fill_c, outline=out_c, width=max(1, Si(1.3)))
            # Fin lines
            steps = 6 if not is_trim else 3
            for k in range(1, steps):
                yk = y_lo + (y_hi - y_lo) * (k / steps)
                pa = yz(z0_w, yk)
                pb = yz(z1_w, yk)
                od.line([(S(pa[0]), S(pa[1])), (S(pb[0]), S(pb[1]))], fill=(92, 136, 180, 140), width=max(1, Si(0.8)))

    rgba_over(img, draw_yz_wings)

    # 3. Rotating Habitat Ring Section (z in [-19, +19]m, R=108..148m) + Vertical Spoke + Bearing Yoke
    def draw_yz_ring(od):
        # Upper & Lower ring cross-sections
        for sgn in (1.0, -1.0):
            y_in = sgn * ring["inner_radius_m"]
            y_out = sgn * ring["outer_radius_m"]
            p0 = yz(-19.0, max(y_in, y_out))
            p1 = yz(19.0, min(y_in, y_out))
            od.rectangle([S(p0[0]), S(p0[1]), S(p1[0]), S(p1[1])], fill=(64, 78, 96, 235), outline=(221, 215, 200, 255), width=max(1, Si(1.7)))
            # Diagonal section hatch
            for hz in range(-14, 19, 8):
                a = yz(hz - 4, max(y_in, y_out))
                b = yz(hz + 4, min(y_in, y_out))
                od.line([(S(a[0]), S(a[1])), (S(b[0]), S(b[1]))], fill=(138, 154, 174, 130), width=max(1, Si(0.8)))
        # Highlight Ochre-Gold Maintenance Sector on upper outer rim (44°-78° projects to y = 103..145m)
        og0 = yz(-19.0, 145.0)
        og1 = yz(19.0, 108.0)
        od.rectangle([S(og0[0]), S(og0[1]), S(og1[0]), S(og1[1])], fill=(212, 155, 56, 175), outline=(248, 204, 112, 255), width=max(1, Si(1.5)))

        # Bearing Yoke Stator (z = -24..+24m, R=26m) & Rotor (R=29.5..38m)
        st0 = yz(-24.0, yoke["outer_stator_radius_m"])
        st1 = yz(24.0, -yoke["outer_stator_radius_m"])
        od.rectangle([S(st0[0]), S(st0[1]), S(st1[0]), S(st1[1])], fill=(38, 56, 80, 240), outline=(82, 200, 255, 255), width=max(1, Si(1.5)))
        for sgn in (1.0, -1.0):
            # 3.5m radial clearance highlight
            g0 = yz(-18.0, sgn * ring["bearing_rotor_inner_radius_m"])
            g1 = yz(18.0, sgn * yoke["outer_stator_radius_m"])
            od.rectangle([S(min(g0[0], g1[0])), S(min(g0[1], g1[1])), S(max(g0[0], g1[0])), S(max(g0[1], g1[1]))], fill=(250, 198, 72, 185))
            # Rotor collar
            rt0 = yz(-16.0, sgn * ring["bearing_rotor_outer_radius_m"])
            rt1 = yz(16.0, sgn * ring["bearing_rotor_inner_radius_m"])
            od.rectangle([S(min(rt0[0], rt1[0])), S(min(rt0[1], rt1[1])), S(max(rt0[0], rt1[0])), S(max(rt0[1], rt1[1]))], fill=(74, 88, 108, 245), outline=(221, 215, 200, 245), width=max(1, Si(1.2)))

    rgba_over(img, draw_yz_ring)
    # Radial spokes connecting rotor to ring (upper 90° spoke & lower projected spokes)
    draw_lattice_truss(draw, yz(0, 38), yz(0, 108), half_width=6.0, bays=5, edge_col=COL_CERAMIC, brace_col=COL_GRAPHITE_HI, edge_w=1.25, brace_w=0.85)
    draw_lattice_truss(draw, yz(0, -38), yz(0, -108), half_width=5.0, bays=5, edge_col=(148, 158, 172), brace_col=(96, 110, 128), edge_w=1.0, brace_w=0.75)

    # 4. Cargo Port (+88m) & Dashed Cargo Pod 01 Envelope (z = +72..+104m)
    pod_z0 = pod["center_local_m"][2] - pod["dimensions_m"][2] * 0.5  # +72m
    pod_z1 = pod["center_local_m"][2] + pod["dimensions_m"][2] * 0.5  # +104m
    pod_yc = pod["center_local_m"][1]  # -28.6m
    pod_hy = pod["dimensions_m"][1] * 0.5  # 13m
    p_pod0 = yz(pod_z0, pod_yc + pod_hy)
    p_pod1 = yz(pod_z1, pod_yc - pod_hy)

    def draw_yz_pod(od):
        od.rectangle([S(p_pod0[0]), S(p_pod0[1]), S(p_pod1[0]), S(p_pod1[1])], fill=(245, 158, 46, 48))

    rgba_over(img, draw_yz_pod)
    draw_dashed_polygon(
        draw,
        [(p_pod0[0], p_pod0[1]), (p_pod1[0], p_pod0[1]), (p_pod1[0], p_pod1[1]), (p_pod0[0], p_pod1[1])],
        COL_POD_DASH,
        width=1.5,
        dash=5.5,
        gap=3.5,
    )
    # Port flange collar at z=+88
    pc_yz = yz(port["position_local_m"][2], port["position_local_m"][1])
    draw.rectangle([S(pc_yz[0] - 9), S(pc_yz[1] - 5), S(pc_yz[0] + 9), S(pc_yz[1] + 5)], fill=(30, 44, 62), outline=COL_POD_DASH, width=max(1, Si(1.2)))

    # 5. Shuttle Deceleration Approach Corridor (Y-Z: z = +388 -> +140m)
    active_kfs = [k for k in kfs if k["phase"] != "loop_reset"]
    pts_yz = [yz(k["pos_m"][2], k["pos_m"][1]) for k in active_kfs]

    # Corridor safety envelope funnel
    def draw_corridor_yz(od):
        upper = [yz(388, -18 + 22), yz(243, -2.6 + 16), yz(184.5, 13.5), yz(140, 12.5)]
        lower = [yz(140, -12.5), yz(184.5, -13.5), yz(243, -2.6 - 16), yz(388, -18 - 22)]
        od.polygon([(S(x), S(y)) for x, y in (upper + lower)], fill=(52, 216, 158, 28))

    rgba_over(img, draw_corridor_yz)
    for i in range(len(pts_yz) - 1):
        draw.line([(S(pts_yz[i][0]), S(pts_yz[i][1])), (S(pts_yz[i + 1][0]), S(pts_yz[i + 1][1]))], fill=COL_SHUTTLE, width=max(1, Si(2.0)))

    # Keyframe nodes & shuttle silhouettes
    def draw_shuttle_icon(px, py, yaw_pitch_rad, scale_x=1.0, alpha_col=COL_SHUTTLE):
        # 44m long x 13m tall silhouette pointing -Z (left)
        L = 22.0 * sz * 0.48 * scale_x
        H_sh = 6.5 * sy_yz * 1.15
        ca, sa = math.cos(yaw_pitch_rad), math.sin(yaw_pitch_rad)
        local = [(-L, 0), (-L * 0.45, -H_sh), (L * 0.9, -H_sh * 0.88), (L, -H_sh * 0.4), (L, H_sh * 0.4), (L * 0.9, H_sh * 0.88), (-L * 0.45, H_sh)]
        poly = [(S(px + lx * ca - ly * sa), S(py + lx * sa + ly * ca)) for lx, ly in local]
        draw.polygon(poly, fill=(24, 62, 54), outline=alpha_col, width=max(1, Si(1.3)))

    for k in active_kfs:
        kp = yz(k["pos_m"][2], k["pos_m"][1])
        draw.ellipse([S(kp[0] - 2.6), S(kp[1] - 2.6), S(kp[0] + 2.6), S(kp[1] + 2.6)], fill=COL_SHUTTLE)
        if k["t"] in (0.6, 3.5, 7.5):
            draw_shuttle_icon(kp[0], kp[1], -math.radians(k["pitch_deg"]) * 1.4)

    # Direction arrow along approach
    draw_arrow(draw, yz(365, -34), yz(255, -24), COL_SHUTTLE, width=1.4, head_len=8.0, head_hw=3.2)

    # 6. Y-Z Engineering Dimension Bars (Exact spec values, zero overlap!)
    f_dim = fonts.get(10.0, bold=True, mono=True)
    f_dim_s = fonts.get(9.2, bold=True, mono=True)
    f_lbl_s = fonts.get(9.4, bold=False)

    # Top dimension chain: 105m axial radiator clearance | 38m ring | 53m cargo pod clearance
    dim_top_y = y0 + 74.0
    draw_dimension(draw, (zx(-124), dim_top_y), (zx(-19), dim_top_y), "105m RAD CLEAR (≥104m)", f_dim_s, color=COL_CYAN, ext_from0=(zx(-124), yz(-124, 155)[1]), ext_from1=(zx(-19), yz(-19, 148)[1]), text_offset=(0, -13))
    draw_dimension(draw, (zx(-19), dim_top_y), (zx(19), dim_top_y), "38m", f_dim_s, color=COL_OCHRE_HI, text_offset=(0, -13), arrow_len=5.5)
    draw_dimension(draw, (zx(19), dim_top_y), (zx(72), dim_top_y), "53m POD (≥52m)", f_dim_s, color=COL_POD_DASH, ext_from1=(zx(72), p_pod0[1]), text_offset=(10, -13), arrow_len=6.0)

    # Shuttle corridor horizontal span dimension
    draw_dimension(draw, (zx(140), dim_top_y), (zx(388), dim_top_y), "SHUTTLE CORRIDOR  z = +388m → +140m (t=0..9.1s)", f_dim_s, color=COL_SHUTTLE, ext_from0=(zx(140), cy_yz - 14), ext_from1=(zx(388), pts_yz[0][1]), text_offset=(-4, -13))

    # Full 353m stationary axial spine dimension along bottom of Y-Z view
    dim_bot_y = split_y - 24.0
    draw_dimension(draw, (zx(-195), dim_bot_y), (zx(158), dim_bot_y), "353m STATIONARY AXIAL SPINE (z = -195m .. +158m)", f_dim, color=COL_CYAN, ext_from0=(zx(-195), cy_yz + 20), ext_from1=(zx(158), cy_yz + 20), text_offset=(0, 12))

    # Clean labels inside Y-Z view
    draw_callout(draw, yz(158, 14.5), (zx(205), y0 + 124), ["DOCKING BAY MOUTH z=+158m", "内径 Ø29m · 深32m (z=+126..+158)"], [f_dim_s, f_lbl_s], color=COL_CYAN, line_col=COL_CYAN, align="left")
    draw_callout(draw, (p_pod1[0] - 4, p_pod1[1]), (zx(152), split_y - 62), ["cargo_pod_01 (z=+72..+104m)", "扩建货舱净空 53m (≥52m)"], [f_dim_s, f_lbl_s], color=COL_POD_DASH, line_col=COL_POD_DASH, align="left")

    # Keyframe time labels cleanly offset from datum lines
    for t_lbl, z_m, y_m, dx_off, dy_off in [
        ("t=0s (+388m)", 388.0, -18.0, -6, 26),
        ("t=3.5s RCS 100%", 243.0, -2.6, 8, 28),
        ("t=7.5s BAY", 171.5, 0.0, 18, -26),
    ]:
        p = yz(z_m, y_m)
        bb = draw.textbbox((0, 0), t_lbl, font=f_dim_s)
        tw = (bb[2] - bb[0]) / SS
        th = (bb[3] - bb[1]) / SS
        lx = p[0] + dx_off - tw * 0.5
        ly = p[1] + dy_off
        draw.rectangle([S(lx - 3), S(ly - 1), S(lx + tw + 3), S(ly + th + 2)], fill=COL_PANEL_BG)
        draw.text((S(lx), S(ly)), t_lbl, font=f_dim_s, fill=COL_SHUTTLE)

    # -------------------------------------------------------------------------
    # B. ALIGNED X-Z TOP PLAN STRIP (same horizontal Z scale!)
    # -------------------------------------------------------------------------
    # Aft & fore spine outline
    cr_xz = hub["core_radius_m"] * sx_xz
    draw.rectangle([S(zx(-195)), S(cy_xz - cr_xz), S(zx(158)), S(cy_xz + cr_xz)], fill=(42, 54, 70), outline=COL_CERAMIC, width=max(1, Si(1.2)))
    # Radiator wings in X-Z plan (showing asymmetric port -62m vs starboard +74m!)
    for w in rads["wings"]:
        mz = (w["root_local_m"][2] + w["tip_local_m"][2]) * 0.5
        hc = w["chord_m"] * 0.5
        x_lo = min(w["root_local_m"][0], w["tip_local_m"][0])
        x_hi = max(w["root_local_m"][0], w["tip_local_m"][0])
        p_a = xz(mz - hc, x_lo)
        p_b = xz(mz + hc, x_hi)
        draw.rectangle([S(p_a[0]), S(min(p_a[1], p_b[1])), S(p_b[0]), S(max(p_a[1], p_b[1]))], fill=(44, 66, 98), outline=COL_BLUE_LINE, width=max(1, Si(1.1)))

    # Rotating Habitat Ring edge-on in X-Z plan (z = -19..+19m, x = -148..+148m)
    pr0 = xz(-19.0, -148.0)
    pr1 = xz(19.0, 148.0)
    draw.rectangle([S(pr0[0]), S(pr0[1]), S(pr1[0]), S(pr1[1])], fill=(64, 78, 96), outline=COL_CERAMIC, width=max(1, Si(1.5)))
    # Ochre sector projection in X-Z (44°-78° -> x = +31..+106m)
    po0 = xz(-19.0, 31.0)
    po1 = xz(19.0, 106.0)
    draw.rectangle([S(po0[0]), S(po0[1]), S(po1[0]), S(po1[1])], fill=COL_OCHRE_HI, outline=(250, 212, 128), width=max(1, Si(1.1)))

    # Cargo pod 01 in X-Z plan (port side x = -49m, length along X ~ 38m, z = +72..+104m)
    pp0 = xz(72.0, -70.0)
    pp1 = xz(104.0, -28.0)
    draw_dashed_polygon(draw, [(pp0[0], pp0[1]), (pp1[0], pp0[1]), (pp1[0], pp1[1]), (pp0[0], pp1[1])], COL_POD_DASH, width=1.4, dash=5, gap=3.5)

    # Shuttle lateral approach trajectory in X-Z plan (x = +42m starboard -> 0m axis!)
    pts_xz = [xz(k["pos_m"][2], k["pos_m"][0]) for k in active_kfs]
    for i in range(len(pts_xz) - 1):
        draw.line([(S(pts_xz[i][0]), S(pts_xz[i][1])), (S(pts_xz[i + 1][0]), S(pts_xz[i + 1][1]))], fill=COL_SHUTTLE, width=max(1, Si(1.9)))
    for kp in pts_xz:
        draw.ellipse([S(kp[0] - 2.2), S(kp[1] - 2.2), S(kp[0] + 2.2), S(kp[1] + 2.2)], fill=COL_SHUTTLE)

    # Clean X-Z annotations
    draw.text((S(zx(-195)), S(y1 - 20)), "z=-195m", font=f_dim_s, fill=COL_TEXT_MUTED)
    draw.text((S(zx(0) - 12), S(y1 - 20)), "z=0", font=f_dim_s, fill=COL_CYAN)
    draw.text((S(zx(158) - 20), S(y1 - 20)), "z=+158m", font=f_dim_s, fill=COL_CYAN)
    draw.text((S(zx(388) - 24), S(y1 - 20)), "z=+388m", font=f_dim_s, fill=COL_SHUTTLE)
    draw.text((S(zx(252)), S(cy_xz + 28)), "STARBOARD ENTRY (+X=+42m → 0m)", font=f_dim_s, fill=COL_SHUTTLE)
    draw.text((S(zx(68)), S(cy_xz - 44)), "PORT POD (-X)", font=f_dim_s, fill=COL_POD_DASH)
    draw.text((S(zx(26)), S(cy_xz + 22)), "OCHRE 44°–78°", font=f_dim_s, fill=COL_OCHRE_HI)
    draw.text((S(x1 - 76), S(cy_xz - 44)), "-X PORT", font=f_dim_s, fill=COL_TEXT_MUTED)
    draw.text((S(x1 - 76), S(cy_xz + 28)), "+X STBD", font=f_dim_s, fill=COL_TEXT_MUTED)


# =============================================================================
# PANEL 3: World Coordinates, Camera A/B (-20°), Planet & 3D Sun Vectors
# =============================================================================
def render_panel_3_world(img, draw, rect, spec, fonts):
    draw_panel_frame(img, draw, rect, "03", "WORLD FRAME · CAMERA A/B (-20°) & 3D SUN VECTORS", "世界坐标系 · 相机轨道与行星光照几何", fonts)

    x0, y0, x1, y1 = rect
    cams = spec["cameras"]
    camA = cams["camera_A"]
    camB = cams["camera_B"]
    planet = spec["planet"]
    sun_def = spec["lighting"]["presets"]["sun_default"]["sun_dir_world"]
    sun_rel = spec["lighting"]["presets"]["sun_relight_stress"]["sun_dir_world"]

    # Split Panel 3 into 3A (Left: X-Z Camera Orbit & Sun Vectors) and 3B (Right: Y-Z Planet Limb & 585.4m Gap)
    div_x = x0 + 478.0
    formula_y = y1 - 46.0
    draw.line([(S(div_x), S(y0 + 36)), (S(div_x), S(formula_y - 6))], fill=COL_BORDER, width=max(1, Si(1.0)))

    f_sub = fonts.get(9.8, bold=True, mono=True)
    f_lbl = fonts.get(9.5, bold=True, mono=True)
    f_sm = fonts.get(9.0, bold=False)

    # -------------------------------------------------------------------------
    # 3A: Top-Down World X-Z Diagram (Camera A, Camera B -20°, Sun Vectors)
    # -------------------------------------------------------------------------
    draw.text((S(x0 + 14), S(y0 + 37)), "A. TOP-DOWN X-Z (CAM A/B & SUN)", font=f_sub, fill=COL_CYAN)

    # Station pivot at (ox, oy)
    ox, oy = x0 + 292.0, y0 + 186.0
    sc_xz = 0.234  # 666m orbit radius -> 155.8px (cleanly clears both header and bottom rule box!)

    def w_xz(wx, wz):
        # Standard top-down: +X right, +Z down (looking from +Y)
        return (ox + wx * sc_xz, oy + wz * sc_xz)

    def draw_pill_text(px, py, line1, line2, col1, col2=COL_TEXT_SEC):
        bb1 = draw.textbbox((0, 0), line1, font=f_lbl)
        w1 = (bb1[2] - bb1[0]) / SS
        w2 = 0.0
        if line2:
            bb2 = draw.textbbox((0, 0), line2, font=f_sm)
            w2 = (bb2[2] - bb2[0]) / SS
        bw = max(w1, w2) + 8.0
        bh = 27.0 if line2 else 14.0
        draw.rectangle([S(px - 4), S(py - 2), S(px - 4 + bw), S(py - 2 + bh)], fill=COL_PANEL_BG)
        draw.text((S(px), S(py)), line1, font=f_lbl, fill=col1)
        if line2:
            draw.text((S(px), S(py + 13)), line2, font=f_sm, fill=col2)

    # World X-Z axes at station origin
    draw_arrow(draw, (ox - 165, oy), (ox + 150, oy), COL_CYAN_SOFT, width=1.0, head_len=6.5, head_hw=2.8)
    draw_arrow(draw, (ox, oy - 108), (ox, oy + 162), COL_CYAN_SOFT, width=1.0, head_len=6.5, head_hw=2.8)
    draw.text((S(ox + 138), S(oy - 15)), "+X", font=f_lbl, fill=COL_TEXT_MUTED)
    draw.text((S(ox + 6), S(oy + 148)), "+Z (DOCK)", font=f_lbl, fill=COL_TEXT_MUTED)

    # Station schematic at origin (ring edge-on along X + spine along Z)
    draw.line([(S(w_xz(-148, 0)[0]), S(oy)), (S(w_xz(148, 0)[0]), S(oy))], fill=COL_CERAMIC, width=max(1, Si(3.2)))
    draw.line([(S(ox), S(w_xz(0, -195)[1])), (S(ox), S(w_xz(0, 158)[1]))], fill=COL_CYAN, width=max(1, Si(1.8)))
    draw.ellipse([S(ox - 4), S(oy - 4), S(ox + 4), S(oy + 4)], fill=COL_OCHRE_HI)

    # Camera orbit circle around world Y (rXZ = 666.1m)
    r_orb = math.hypot(camA["position_world_m"][0], camA["position_world_m"][2]) * sc_xz
    draw_dashed_circle(draw, ox, oy, r_orb, (66, 94, 134), width=0.95, segments=72, duty=0.5)

    pA = w_xz(camA["position_world_m"][0], camA["position_world_m"][2])
    tA = w_xz(camA["target_world_m"][0], camA["target_world_m"][2])
    pB = w_xz(camB["position_world_m"][0], camB["position_world_m"][2])
    tB = w_xz(camB["target_world_m"][0], camB["target_world_m"][2])

    # Camera frustum cones (35mm lens)
    def draw_cam_frustum(od, p_cam, p_tgt, fill_rgba, edge_rgba):
        dx, dy = p_tgt[0] - p_cam[0], p_tgt[1] - p_cam[1]
        base_ang = math.atan2(dy, dx)
        cone_len = 122.0
        half_fov = math.radians(24.0)
        c1 = (p_cam[0] + cone_len * math.cos(base_ang - half_fov), p_cam[1] + cone_len * math.sin(base_ang - half_fov))
        c2 = (p_cam[0] + cone_len * math.cos(base_ang + half_fov), p_cam[1] + cone_len * math.sin(base_ang + half_fov))
        od.polygon([(S(p_cam[0]), S(p_cam[1])), (S(c1[0]), S(c1[1])), (S(c2[0]), S(c2[1]))], fill=fill_rgba)
        od.line([(S(p_cam[0]), S(p_cam[1])), (S(c1[0]), S(c1[1]))], fill=edge_rgba, width=max(1, Si(1.0)))
        od.line([(S(p_cam[0]), S(p_cam[1])), (S(c2[0]), S(c2[1]))], fill=edge_rgba, width=max(1, Si(1.0)))

    def draw_frustums(od):
        draw_cam_frustum(od, pA, tA, (74, 204, 255, 36), (74, 204, 255, 165))
        draw_cam_frustum(od, pB, tB, (182, 136, 255, 34), (182, 136, 255, 165))

    rgba_over(img, draw_frustums)

    # Sightlines & orbit delta arc (-20.0 deg)
    draw_dashed_line(draw, pA, tA, COL_CAM_A, width=1.1, dash=6, gap=4)
    draw_dashed_line(draw, pB, tB, COL_CAM_B, width=1.1, dash=6, gap=4)

    # Highlighted 20.0 deg arc between Cam A and Cam B
    angA = math.atan2(pA[1] - oy, pA[0] - ox)
    angB = math.atan2(pB[1] - oy, pB[0] - ox)
    arc_cam = []
    for i in range(25):
        a = angA + (angB - angA) * (i / 24)
        arc_cam.append((ox + r_orb * math.cos(a), oy + r_orb * math.sin(a)))
    for i in range(len(arc_cam) - 1):
        draw.line([(S(arc_cam[i][0]), S(arc_cam[i][1])), (S(arc_cam[i + 1][0]), S(arc_cam[i + 1][1]))], fill=COL_CAM_B, width=max(1, Si(2.3)))

    # Camera markers
    for pt, col in [(pA, COL_CAM_A), (pB, COL_CAM_B)]:
        draw.ellipse([S(pt[0] - 5.2), S(pt[1] - 5.2), S(pt[0] + 5.2), S(pt[1] + 5.2)], fill=COL_PANEL_BG, outline=col, width=max(1, Si(2.0)))
        draw.ellipse([S(pt[0] - 2.1), S(pt[1] - 2.1), S(pt[0] + 2.1), S(pt[1] + 2.1)], fill=col)

    # Camera labels with clean dark-slate backing pills (zero line collision!)
    draw_pill_text(pA[0] - 52, pA[1] + 10, "CAMERA A (HERO)", "35mm · d=671.9m", COL_CAM_A)
    draw_pill_text(x0 + 16, pB[1] - 32, "CAMERA B (-20.0°)", "35mm · d=671.9m", COL_CAM_B)
    draw_pill_text(arc_cam[12][0] - 74, arc_cam[12][1] + 4, "Δaz = -20.0°", None, COL_CAM_B)

    # 3D Sun Vectors projected onto X-Z (drawn radiating outward from origin toward sun source)
    s_len = 104.0
    sd_end = (ox + sun_def[0] * s_len, oy + sun_def[2] * s_len)
    sr_end = (ox + sun_rel[0] * s_len, oy + sun_rel[2] * s_len)
    draw_arrow(draw, (ox, oy), sd_end, COL_SUN_DEF, width=2.2, head_len=9.5, head_hw=4.0)
    draw_arrow(draw, (ox, oy), sr_end, COL_SUN_REL, width=2.0, head_len=9.5, head_hw=4.0, dashed=True)
    # Sun glyph circles
    draw.ellipse([S(sd_end[0] - 4.2), S(sd_end[1] - 4.2), S(sd_end[0] + 4.2), S(sd_end[1] + 4.2)], fill=COL_SUN_DEF)
    draw.ellipse([S(sr_end[0] - 3.8), S(sr_end[1] - 3.8), S(sr_end[0] + 3.8), S(sr_end[1] + 3.8)], fill=COL_SUN_REL)

    draw_pill_text(sd_end[0] - 42, sd_end[1] + 10, "sun_default", "[+0.82,+0.24,+0.52]", COL_SUN_DEF)
    draw_pill_text(x0 + 18, sr_end[1] - 34, "sun_relight (Stress 3)", "[-0.84,+0.26,-0.47]", COL_SUN_REL)

    # -------------------------------------------------------------------------
    # 3B: Vertical Orbital Clearance Diagram (Y-Z Planet Sphere R=3600m & 585.4m Gap)
    # -------------------------------------------------------------------------
    draw.text((S(div_x + 14), S(y0 + 37)), "B. PLANET CLEARANCE (Y-Z LIMB)", font=f_sub, fill=COL_CYAN)

    # Draw curved planetary limb at bottom of 3B using exact geometry ratio (zoomed view of station + curved horizon)
    b_cx = div_x + 172.0
    st_y = y0 + 146.0  # station pivot in 3B
    sc_b = 0.200
    ring_rb = 148.0 * sc_b  # 29.6px
    gap_px = planet["min_clearance_to_station_ring_m"] * sc_b  # 117.1px
    limb_top_y = st_y + ring_rb + gap_px  # ~y0 + 293
    p_rad_px = planet["radius_world_m"] * sc_b
    p_center_x = b_cx - 42.0
    p_center_y = limb_top_y + p_rad_px

    # Clipped planet sphere + Rayleigh atmospheric halo inside 3B box
    clip_3b = (int(S(div_x + 8)), int(S(y0 + 56)), int(S(x1 - 8)), int(S(formula_y - 8)))
    sub_w = clip_3b[2] - clip_3b[0]
    sub_h = clip_3b[3] - clip_3b[1]
    yy, xx = np.mgrid[0:sub_h, 0:sub_w]
    gx_p = (xx + clip_3b[0]) / SS - p_center_x
    gy_p = (yy + clip_3b[1]) / SS - p_center_y
    dist_p = np.hypot(gx_p, gy_p)

    # Build smooth atmospheric Rayleigh glow + shaded planet disk
    pl_rgba = np.zeros((sub_h, sub_w, 4), dtype=np.uint8)
    inside = dist_p <= p_rad_px
    outside = dist_p > p_rad_px

    d_out = np.clip((dist_p - p_rad_px) / 34.0, 0.0, 8.0)
    halo = np.exp(-d_out * 2.6) * outside
    pl_rgba[..., 0] = np.clip(halo * 72, 0, 255).astype(np.uint8)
    pl_rgba[..., 1] = np.clip(halo * 162, 0, 255).astype(np.uint8)
    pl_rgba[..., 2] = np.clip(halo * 255, 0, 255).astype(np.uint8)
    pl_rgba[..., 3] = np.clip(halo * 190, 0, 255).astype(np.uint8)

    limb_d = np.clip((p_rad_px - dist_p) / 26.0, 0.0, 1.0)
    rim = np.exp(-limb_d * 3.2) * inside
    shade = np.clip(0.35 + 0.55 * (gx_p / p_rad_px + 0.35), 0.12, 1.0) * inside
    pl_rgba[..., 0] = np.where(inside, np.clip(18 + 38 * shade + 78 * rim, 0, 255), pl_rgba[..., 0]).astype(np.uint8)
    pl_rgba[..., 1] = np.where(inside, np.clip(46 + 76 * shade + 148 * rim, 0, 255), pl_rgba[..., 1]).astype(np.uint8)
    pl_rgba[..., 2] = np.where(inside, np.clip(84 + 108 * shade + 210 * rim, 0, 255), pl_rgba[..., 2]).astype(np.uint8)
    pl_rgba[..., 3] = np.where(inside, 235, pl_rgba[..., 3]).astype(np.uint8)

    pl_img = Image.fromarray(pl_rgba, mode="RGBA")
    img.alpha_composite(pl_img, dest=(clip_3b[0], clip_3b[1]))

    # Sun elevation arrows in Y-Z view (showing +Y vertical elevation of 3D sun vectors!)
    sun_tip_def = (b_cx + 68 * sun_def[2] / 0.57, st_y - 68 * sun_def[1] / 0.57)
    sun_tip_rel = (b_cx + 68 * sun_rel[2] / 0.54, st_y - 68 * sun_rel[1] / 0.54)
    draw_arrow(draw, (b_cx, st_y), sun_tip_def, COL_SUN_DEF, width=1.6, head_len=7.5, head_hw=3.2)
    draw_arrow(draw, (b_cx, st_y), sun_tip_rel, COL_SUN_REL, width=1.5, head_len=7.5, head_hw=3.2, dashed=True)
    draw.text((S(sun_tip_rel[0] - 58), S(sun_tip_rel[1] - 18)), "relight +15.1°", font=f_sm, fill=COL_SUN_REL)
    draw.text((S(sun_tip_def[0] - 32), S(sun_tip_def[1] - 20)), "sun +13.9°", font=f_sm, fill=COL_SUN_DEF)

    # Station silhouette in 3B (ring + spine)
    draw.rectangle([S(b_cx - 4), S(st_y - ring_rb), S(b_cx + 4), S(st_y + ring_rb)], fill=(86, 102, 122), outline=COL_CERAMIC, width=max(1, Si(1.4)))
    draw.rectangle([S(b_cx - 4), S(st_y - ring_rb), S(b_cx + 4), S(st_y - ring_rb + 9)], fill=COL_OCHRE_HI)
    draw.line([(S(b_cx - 195 * sc_b), S(st_y)), (S(b_cx + 158 * sc_b), S(st_y))], fill=COL_CYAN, width=max(1, Si(1.8)))
    draw_dashed_circle(draw, b_cx, st_y, ring_rb, COL_CYAN_DIM, width=0.9, segments=32, duty=0.55)

    # Camera A elevated point (y=+128m, z=+540m -> right side of 3B)
    camA_3b = (b_cx + 114.0, st_y - 128.0 * sc_b)
    draw.ellipse([S(camA_3b[0] - 4.5), S(camA_3b[1] - 4.5), S(camA_3b[0] + 4.5), S(camA_3b[1] + 4.5)], fill=COL_PANEL_BG, outline=COL_CAM_A, width=max(1, Si(1.8)))
    draw_dashed_line(draw, camA_3b, (b_cx, st_y), COL_CAM_A, width=1.1, dash=5, gap=3.5)
    draw_dashed_line(draw, camA_3b, (b_cx - 102, limb_top_y + 18), (64, 152, 210), width=0.9, dash=4, gap=4)
    draw.text((S(camA_3b[0] - 42), S(camA_3b[1] + 10)), "Cam A (y=+128m)", font=f_lbl, fill=COL_CAM_A)

    # Exact 585.4m clearance double-arrow between ring outer bound and planet surface
    draw_dimension(
        draw,
        (b_cx, st_y + ring_rb),
        (b_cx, limb_top_y + 1),
        "585.4m MIN GAP",
        f_lbl,
        color=COL_GAP_WARN,
        text_offset=(64, -2),
        bg_color=COL_PANEL_BG,
        arrow_len=7.0,
    )
    # Planet annotations cleanly inside shaded sphere with breathing room above formula box
    draw.text((S(div_x + 22), S(formula_y - 60)), "PLANET SPHERE  R = 3600 m", font=f_lbl, fill=COL_TEXT_PRI)
    draw.text((S(div_x + 22), S(formula_y - 45)), "Center: (-340, -4080, -1420) m", font=f_sm, fill=COL_TEXT_SEC)
    draw.text((S(div_x + 22), S(formula_y - 31)), "Exact Analytical Ray-Sphere Occlusion", font=f_sm, fill=COL_CYAN)

    # -------------------------------------------------------------------------
    # Bottom Lighting Transform Rule Banner (Explicit 3D Invariance Equation)
    # -------------------------------------------------------------------------
    draw.rectangle([S(x0 + 12), S(formula_y), S(x1 - 12), S(y1 - 10)], fill=(19, 34, 56), outline=COL_SUN_DEF, width=max(1, Si(1.1)))
    f_eq = fonts.get(10.6, bold=True, mono=True)
    f_eq_zh = fonts.get(9.6, bold=False)
    draw.text((S(x0 + 22), S(formula_y + 5)), "LIGHTING RULE:  sun_view = R_world_to_view * sun_world", font=f_eq, fill=COL_SUN_DEF)
    draw.text((S(x0 + 22), S(formula_y + 21)), "严禁以 2D 屏幕光替代 3D 世界光  |  Cam A view: [+0.969,+0.247,+0.000]  →  Cam B view: [+0.892,+0.318,-0.320]", font=f_eq_zh, fill=COL_TEXT_SEC)


# =============================================================================
# PANEL 4: Metric Parameter Table, Material Swatches & Scale/Time Disclosure
# =============================================================================
def render_panel_4_specs(img, draw, rect, spec, fonts):
    draw_panel_frame(img, draw, rect, "04", "METRIC SPECIFICATION · MATERIALS & DISCLOSURE", "核心参数表 · 材质色板与尺度/时间压缩声明", fonts)

    x0, y0, x1, y1 = rect
    # Left: Parameter Table (x0+14 .. x0+600), Right: Material Swatches + Scale/Time Disclosure (x0+614 .. x1-14)
    tbl_x0, tbl_x1 = x0 + 14.0, x0 + 598.0
    rhs_x0, rhs_x1 = x0 + 612.0, x1 - 14.0

    # --- Left Column: Metric Parameter Table ---
    f_th = fonts.get(10.0, bold=True, mono=True)
    f_k = fonts.get(9.8, bold=True)
    f_v = fonts.get(9.6, bold=False, mono=True)

    ty = y0 + 40.0
    row_h = 37.2
    # Table Header
    draw.rectangle([S(tbl_x0), S(ty), S(tbl_x1), S(ty + 24)], fill=(24, 42, 68), outline=COL_BORDER, width=max(1, Si(1.0)))
    draw.text((S(tbl_x0 + 10), S(ty + 5)), "SUBSYSTEM / 组件", font=f_th, fill=COL_CYAN)
    draw.text((S(tbl_x0 + 186), S(ty + 5)), "METRIC SPECIFICATION (station_spec.json)", font=f_th, fill=COL_CYAN)

    rows = [
        ("Habitat Ring 居住环", "Ø296m outer / Ø216m inner / 38m thick (major R=128m)"),
        ("Spokes & Ochre Sector", "3 spokes @ 90°/210°/330° | Ochre 44°–78° (34° span)"),
        ("Ring Kinematics 旋转", "ω = 0.6283 rad/s (6.0 RPM) | 360° / 10.0s exact loop"),
        ("Axial Spine 固定中轴", "353m (z=-195..+158m) | Core Ø44m | Bay Ø29m × 32m"),
        ("Bearing Yoke 止转轴承", "Stator Ø52m (z=±24m) | Rotor Ø59–76m | 3.5m gap"),
        ("Radiator Wings 散热翼", "3 asym wings z=-135..-150m | 105m aft clear (≥104m)"),
        ("Cargo Port / Pod 01", "Port (-24,-14,+88)m Ø29m | Pod 44×26×32m (53m clr)"),
        ("Cargo Shuttle 穿梭船", "18×13×44m | z=+388→+140m PCHIP decel | t=0≡10.0s"),
        ("Cameras A & B 相机", "35mm (VFOV 37.8°, 16:9) | d=671.9m | Δaz = -20.0°"),
        ("Planet 母星 (L0)", "R=3600m @ (-340,-4080,-1420)m | 585.4m gap | tilt 0.22"),
    ]

    ry = ty + 24.0
    for idx, (k, v) in enumerate(rows):
        bg = (16, 26, 43) if (idx % 2 == 0) else (13, 21, 35)
        draw.rectangle([S(tbl_x0), S(ry), S(tbl_x1), S(ry + row_h)], fill=bg, outline=(28, 44, 68), width=max(1, Si(0.8)))
        draw.line([(S(tbl_x0 + 178), S(ry)), (S(tbl_x0 + 178), S(ry + row_h))], fill=(30, 48, 74), width=max(1, Si(0.8)))
        draw.text((S(tbl_x0 + 10), S(ry + 11)), k, font=f_k, fill=COL_TEXT_PRI)
        draw.text((S(tbl_x0 + 186), S(ry + 11)), v, font=f_v, fill=COL_TEXT_SEC)
        ry += row_h

    # --- Right Column Top: Material Swatches ---
    sw_y0 = y0 + 40.0
    sw_y1 = y0 + 228.0
    draw.rectangle([S(rhs_x0), S(sw_y0), S(rhs_x1), S(sw_y1)], fill=(15, 24, 39), outline=COL_BORDER, width=max(1, Si(1.0)))
    draw.rectangle([S(rhs_x0), S(sw_y0), S(rhs_x1), S(sw_y0 + 24)], fill=(24, 42, 68))
    draw.text((S(rhs_x0 + 10), S(sw_y0 + 5)), "MATERIAL SWATCHES · 材质色板 (PBR)", font=f_th, fill=COL_CYAN)

    mats = spec["materials_palette"]
    swatches = [
        ("Bone White Ceramic 骨白陶瓷瓦", mats["bone_white_ceramic"]["hex"], COL_CERAMIC, f"R {mats['bone_white_ceramic']['roughness']:.2f} · M {mats['bone_white_ceramic']['metallic']:.2f} · Primary hull tiles"),
        ("Graphite Structural 石墨结构", mats["graphite_structural_metal"]["hex"], COL_GRAPHITE, f"R {mats['graphite_structural_metal']['roughness']:.2f} · M {mats['graphite_structural_metal']['metallic']:.2f} · Trusses, collars, fins"),
        ("Ochre-Gold Maint. 赭金检修段", mats["ochre_gold_maintenance"]["hex"], COL_OCHRE_SPEC, f"R {mats['ochre_gold_maintenance']['roughness']:.2f} · M {mats['ochre_gold_maintenance']['metallic']:.2f} · 44°–78° landmark"),
        ("Porthole Emissive 舷窗导引灯", mats["porthole_warm_emissive"]["hex"], COL_PORTHOLE, "Emissive · Sparse cabin & berth lights"),
    ]

    sy_cur = sw_y0 + 31.0
    f_sw_title = fonts.get(9.8, bold=True)
    f_sw_meta = fonts.get(8.8, bold=False, mono=True)
    for title, hex_str, rgb, meta in swatches:
        draw.rectangle([S(rhs_x0 + 12), S(sy_cur), S(rhs_x0 + 58), S(sy_cur + 28)], fill=rgb, outline=(190, 210, 232), width=max(1, Si(1.0)))
        draw.line([(S(rhs_x0 + 14), S(sy_cur + 2)), (S(rhs_x0 + 56), S(sy_cur + 2))], fill=(255, 255, 255), width=max(1, Si(0.8)))
        draw.text((S(rhs_x0 + 68), S(sy_cur + 0)), f"{title}", font=f_sw_title, fill=COL_TEXT_PRI)
        draw.text((S(rhs_x0 + 68), S(sy_cur + 15)), f"{hex_str.upper()}  |  {meta}", font=f_sw_meta, fill=COL_TEXT_SEC)
        sy_cur += 38.5

    # --- Right Column Bottom: Scale & Time Compression Disclosure ---
    dc_y0 = sw_y1 + 10.0
    dc_y1 = y1 - 12.0
    draw.rectangle([S(rhs_x0), S(dc_y0), S(rhs_x1), S(dc_y1)], fill=(18, 28, 44), outline=COL_OCHRE_HI, width=max(1, Si(1.1)))
    draw.rectangle([S(rhs_x0), S(dc_y0), S(rhs_x1), S(dc_y0 + 24)], fill=(38, 34, 24))
    draw.text((S(rhs_x0 + 10), S(dc_y0 + 5)), "SCALE & TIME COMPRESSION DISCLOSURE · 尺度与时间压缩", font=f_th, fill=COL_OCHRE_HI)

    disclosures = [
        ("1. Station 1:1 Metric:", "内部建筑严格 1:1 公制米 (Ø296m 环 / 353m 中轴)，无比例失真。"),
        ("2. Planet (~1:1770):", "R=3600m (净空 585.4m) 令 35mm 单帧兼得站体细节与行星弧边，严格 3D 球面遮挡。"),
        ("3. Shuttle (1.35×):", "船长 44m (相对 32m 略放大 1.35×)，确保 720p/1080p 对接剪影清晰可读。"),
        ("4. Time (6–12×):", "6.0 RPM (2π/10s) 使 360° 旋转、赭金段遮挡穿越与进港在 10.0s 内无缝闭环。"),
    ]
    f_dk = fonts.get(9.4, bold=True)
    f_dv = fonts.get(9.0, bold=False)
    dy_cur = dc_y0 + 30.0
    for head, body in disclosures:
        draw.text((S(rhs_x0 + 12), S(dy_cur)), head, font=f_dk, fill=COL_PORTHOLE)
        max_w = (rhs_x1 - rhs_x0) - 24.0
        lines = wrap_text_px(draw, body, f_dv, max_w)
        dy_cur += 14.0
        for ln in lines[:2]:
            draw.text((S(rhs_x0 + 16), S(dy_cur)), ln, font=f_dv, fill=COL_TEXT_SEC)
            dy_cur += 12.8
        dy_cur += 4.2


def wrap_text_px(draw, text, font, max_w_1x):
    """Wrap CJK/Latin mixed text to fit strictly within max_w_1x logical pixels."""
    lines = []
    cur = ""
    for ch in text:
        cand = cur + ch
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) / SS > max_w_1x and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


# =============================================================================
# Title Header & Footer Frame
# =============================================================================
def draw_sheet_header(draw, spec, fonts):
    x0, y0, x1, y1 = 20, 14, OUT_W - 20, 68
    draw.rectangle([S(x0), S(y0), S(x1), S(y1)], fill=(15, 25, 41), outline=COL_BORDER, width=max(1, Si(1.3)))
    # Left accent bar
    draw.rectangle([S(x0), S(y0), S(x0 + 6), S(y1)], fill=COL_OCHRE_HI)

    f_main = fonts.get(19.5, bold=True)
    f_sub = fonts.get(10.0, bold=True, mono=True)
    f_meta = fonts.get(9.4, bold=False, mono=True)

    draw.text((S(x0 + 20), S(y0 + 7)), "STARFIRE-I ORBITAL RING LOGISTICS STATION", font=f_main, fill=COL_TEXT_PRI)
    draw.text((S(x0 + 556), S(y0 + 9)), "·  星火一号 · 天枢环形轨道物流站工程总图", font=fonts.get(17.0, bold=True), fill=COL_CYAN)
    draw.text((S(x0 + 20), S(y0 + 35)), "DETERMINISTIC 3D ARCHITECTURE BLUEPRINT  |  RIGHT-HANDED METRIC (+X STBD, +Y ORBITAL UP, +Z DOCK)  |  D-PRINCIPLE COMPLIANT", font=f_meta, fill=COL_TEXT_SEC)

    # Right title-block stamp (balanced vertical padding inside 54px box)
    bx0 = x1 - 362
    draw.line([(S(bx0), S(y0)), (S(bx0), S(y1))], fill=COL_BORDER, width=max(1, Si(1.1)))
    draw.text((S(bx0 + 14), S(y0 + 6)), f"DOC ID: {spec['station_id'].upper()}  |  REV {spec['schema_version']}", font=f_sub, fill=COL_PORTHOLE)
    draw.text((S(bx0 + 14), S(y0 + 22)), f"EXP: {' / '.join(spec['shared_for'])}  |  LOOP: {spec['playback']['duration_s']:.1f}s @ {spec['playback']['fps_reference']}FPS", font=f_meta, fill=COL_TEXT_SEC)
    draw.text((S(bx0 + 14), S(y0 + 36)), f"BASE: {spec['benchmark_ref']['base_commit'][:10]}  |  T5 RC: OFF", font=f_meta, fill=COL_TEXT_MUTED)


# =============================================================================
# Main Build Routine
# =============================================================================
def build_blueprint():
    with open(SPEC_PATH, "r", encoding="utf-8") as f:
        spec = json.load(f)

    fonts = FontBook()
    img = Image.new("RGBA", (W, H), (*COL_BG, 255))
    draw = ImageDraw.Draw(img)

    # Subtle outer blueprint frame border
    draw.rectangle([S(10), S(8), S(OUT_W - 10), S(OUT_H - 8)], outline=(28, 46, 72), width=max(1, Si(1.0)))

    # Sheet Header Banner
    draw_sheet_header(draw, spec, fonts)

    # 4-Panel Grid Coordinates (1x logical px)
    p1_rect = (20, 78, 868, 600)     # Top-Left: Front Elevation (848x522)
    p2_rect = (882, 78, 1900, 600)   # Top-Right: Longitudinal Section Y-Z & X-Z (1018x522)
    p3_rect = (20, 614, 868, 1062)   # Bottom-Left: World Coord, Cam A/B (-20°), Planet & Sun (848x448)
    p4_rect = (882, 614, 1900, 1062) # Bottom-Right: Metric Table, Swatches & Disclosure (1018x448)

    render_panel_1_front(img, draw, p1_rect, spec, fonts)
    render_panel_2_section(img, draw, p2_rect, spec, fonts)
    render_panel_3_world(img, draw, p3_rect, spec, fonts)
    render_panel_4_specs(img, draw, p4_rect, spec, fonts)

    # Downsample 2x supersampled canvas cleanly to 1920x1080 RGB
    out_img = img.convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(OUT_PATH, format="PNG", optimize=True)
    print(f"[build_blueprint] Saved {OUT_PATH} ({out_img.size[0]}x{out_img.size[1]}, {OUT_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_blueprint()
