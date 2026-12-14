#!/usr/bin/env python3
"""
Generate annotated Concept-First Dimension & Interface Blueprint Diagram
(`deliverables/concept/dimension_interface_diagram.png`) BEFORE building 3D geometry.
"""

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

CONCEPT_DIR = Path(__file__).resolve().parents[1] / "deliverables" / "concept"


def get_font(sz: int, bold: bool = False):
    cands = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, sz)
    return ImageFont.load_default()


def draw_dashed_line(draw, p0, p1, fill, width=1, dash=8, gap=6):
    x0, y0 = p0
    x1, y1 = p1
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 1e-3:
        return
    dx, dy = (x1 - x0) / dist, (y1 - y0) / dist
    pos = 0.0
    while pos < dist:
        e = min(dist, pos + dash)
        draw.line([(x0 + dx * pos, y0 + dy * pos), (x0 + dx * e, y0 + dy * e)], fill=fill, width=width)
        pos += dash + gap


def draw_oct_ring(draw, cx, cy, r_in, r_out, fill_out, fill_in, outline=(220, 232, 248)):
    def oct_pts(apothem):
        r_v = apothem / math.cos(math.pi / 8.0)
        return [
            (cx + r_v * math.cos(math.pi / 8.0 + k * math.pi / 4.0),
             cy + r_v * math.sin(math.pi / 8.0 + k * math.pi / 4.0))
            for k in range(8)
        ]
    draw.polygon(oct_pts(r_out), fill=fill_out, outline=outline)
    draw.polygon(oct_pts(r_in), fill=fill_in, outline=(240, 190, 90))


def main():
    W, H = 1920, 1200
    img = Image.new("RGB", (W, H), (10, 15, 24))
    draw = ImageDraw.Draw(img)

    f_title = get_font(22, True)
    f_sec = get_font(15, True)
    f_lbl = get_font(13, True)
    f_txt = get_font(12, False)

    # Header
    draw.rectangle([0, 0, W, 64], fill=(16, 23, 36))
    draw.line([(0, 64), (W, 64)], fill=(225, 172, 74), width=2)
    draw.text((22, 12), "Starfire H4 (T8) Orbital Space Elevator First Segment — Concept-First Dimension & Interface Blueprint", fill=(242, 190, 88), font=f_title)
    draw.text((22, 41), "Right-Handed, Meters | +Y Outbound Orbital Axis | +X Rail Axis | +Z Open Viewing Bay | Concept Frozen BEFORE 3D Mesh Generation", fill=(175, 198, 228), font=f_txt)

    # =========================================================================
    # Panel A (Left): Elevation Schematic (+Y Outbound Axis, Segments, Ring, Docks)
    # =========================================================================
    ax0, ay0, ax1, ay1 = 20, 82, 650, 1180
    draw.rectangle([ax0, ay0, ax1, ay1], fill=(13, 19, 30), outline=(54, 76, 108), width=2)
    draw.text((ax0 + 14, ay0 + 10), "A. ELEVATION & SEGMENT CHAINING (+Y Outbound Axis)", fill=(235, 186, 86), font=f_sec)

    # Scale: y_world in [-68, +112] -> sy in [1120, 140] (5.44 px/m)
    cx = 265
    sc = 5.4
    def wy(y_m):
        return 800 - y_m * sc

    # Subtle grid every 24m
    for ym in (-48, -28, 0, 14, 28, 48, 72, 96):
        sy = wy(ym)
        draw_dashed_line(draw, (ax0 + 18, sy), (ax1 - 18, sy), fill=(32, 44, 64), width=1)
        draw.text((ax0 + 20, sy - 15), f"y = {ym:+d} m", fill=(130, 155, 188), font=f_txt)

    # Continuous tether extending off-screen
    draw.rectangle([cx - 3, ay0 + 42, cx + 3, ay1 - 24], fill=(95, 106, 122), outline=(150, 165, 185))
    draw.text((cx + 12, ay0 + 46), "Continuous Tether -> +900 m (Deep Orbit)", fill=(165, 200, 240), font=f_txt)
    draw.text((cx + 12, ay1 - 42), "Continuous Tether -> -900 m (Toward Planet Limb)", fill=(165, 200, 240), font=f_txt)

    # Draw baseline segments seg_0 [-48,0], seg_1 [0,+48] and dashed Change-1 seg_2 [+48,+96]
    def draw_segment(y_bot, y_top, label, is_ext=False):
        yt, yb = wy(y_top), wy(y_bot)
        c_truss = (72, 92, 118) if not is_ext else (68, 125, 92)
        c_clad = (218, 210, 194) if not is_ext else (88, 148, 112)
        # Truss outer rails at +-7.4m
        for sx in (-1, 1):
            x_col = cx + sx * 7.4 * sc
            if is_ext:
                draw_dashed_line(draw, (x_col, yb), (x_col, yt), fill=c_truss, width=3)
            else:
                draw.line([(x_col, yb), (x_col, yt)], fill=c_truss, width=4)
        # Precision guide rails at +-3.8m..4.75m
        for sx in (-1, 1):
            x_r0 = cx + sx * 3.80 * sc
            x_r1 = cx + sx * 4.75 * sc
            if is_ext:
                draw_dashed_line(draw, (x_r0, yb), (x_r0, yt), fill=(120, 205, 155), width=2)
            else:
                draw.rectangle([min(x_r0, x_r1), yt, max(x_r0, x_r1), yb], fill=(64, 74, 88), outline=(135, 150, 170))
        # Replaceable outer cladding pads at +-8.35..9.75m, y_local in [4.2, 43.8]
        yc0, yc1 = wy(y_bot + 43.8), wy(y_bot + 4.2)
        for sx in (-1, 1):
            x_c0 = cx + sx * 8.35 * sc
            x_c1 = cx + sx * 9.75 * sc
            if is_ext:
                draw.rectangle([min(x_c0, x_c1), yc0, max(x_c0, x_c1), yc1], outline=c_clad, width=2)
            else:
                draw.rectangle([min(x_c0, x_c1), yc0, max(x_c0, x_c1), yc1], fill=c_clad, outline=(95, 88, 76))
        draw.text((cx + 11.2 * sc, (yt + yb) * 0.5 - 8), label, fill=(235, 240, 248) if not is_ext else (120, 232, 165), font=f_lbl)

    draw_segment(-48.0, 0.0, "seg_0 [-48, 0] m\n(Baseline)", False)
    draw_segment(0.0, 48.0, "seg_1 [0, +48] m\n(Swap Cladding Target)", False)
    draw_segment(48.0, 96.0, "seg_2 [+48, +96] m\n(Change 1: +1 Segment)", True)

    # Coupling rings at y=0 (solid) and y=+48 (dashed ext)
    for yr, lbl, ext in ((0.0, "ring_0 @ y=0.0 m\nR_out=12.4m, R_bore=6.2m", False), (48.0, "ring_1 @ y=+48.0 m\n(Auto with seg_2)", True)):
        yt, yb = wy(yr + 3.4), wy(yr - 3.4)
        xl, xr = cx - 12.4 * sc, cx + 12.4 * sc
        if ext:
            draw.rectangle([xl, yt, xr, yb], outline=(110, 220, 155), width=2)
        else:
            draw.rectangle([xl, yt, xr, yb], fill=(214, 206, 188), outline=(245, 192, 85), width=2)
            # Show open central bore cutout
            draw.rectangle([cx - 6.2 * sc, yt + 2, cx + 6.2 * sc, yb - 2], fill=(22, 30, 42), outline=(235, 175, 72))
        draw.text((xr + 10, yt + 2), lbl, fill=(246, 204, 108) if not ext else (120, 232, 165), font=f_txt)

    # Climber positions: Start (-28m), Stop (+28m), Relocated Stop (+14m), Ext Stop (+72m)
    def draw_climber_box(ym, fill, outline, lbl):
        yt, yb = wy(ym + 7.0), wy(ym - 7.0)
        xl, xr = cx - 3.1 * sc, cx + 3.1 * sc
        draw.rectangle([xl, yt, xr, yb], fill=fill, outline=outline, width=2)
        # Ochre center dorsal stripe
        draw.rectangle([cx - 0.8 * sc, yt + 3, cx + 0.8 * sc, yb - 3], fill=(212, 154, 52))
        # 4 rollers
        for sx in (-1, 1):
            for sy_off in (-4.2, 4.2):
                rx = cx + sx * 3.1 * sc
                ry = wy(ym + sy_off)
                rr = 0.70 * sc
                draw.ellipse([rx - rr, ry - rr, rx + rr, ry + rr], fill=(78, 86, 98), outline=(240, 190, 90))
        draw.text((ax0 + 18, wy(ym) + 5), lbl, fill=outline, font=f_txt)

    draw_climber_box(-28.0, (195, 190, 178), (242, 202, 112), "START -28m")
    draw_climber_box(28.0, (55, 80, 110), (112, 198, 255), "STOP +28m")
    # Alternate stop marker +14m & ext stop +72m
    draw.ellipse([cx - 6, wy(14.0) - 6, cx + 6, wy(14.0) + 6], fill=(240, 145, 72), outline=(255, 220, 170))
    draw.text((ax0 + 18, wy(14.0) + 4), "Chg 3 +14m", fill=(250, 172, 100), font=f_txt)
    draw.ellipse([cx - 6, wy(72.0) - 6, cx + 6, wy(72.0) + 6], fill=(95, 224, 150), outline=(210, 255, 230))
    draw.text((ax0 + 18, wy(72.0) + 4), "Chg 1 +72m", fill=(120, 238, 170), font=f_txt)

    # =========================================================================
    # Panel B (Center Top): Cross-Section at y = 0.0 m (Coupling Ring + Clearance)
    # =========================================================================
    bx0, by0, bx1, by1 = 668, 82, 1340, 665
    draw.rectangle([bx0, by0, bx1, by1], fill=(13, 19, 30), outline=(54, 76, 108), width=2)
    draw.text((bx0 + 14, by0 + 10), "B. CROSS-SECTION AT y = 0.0 m (COUPLING RING BORE & CLEARANCES)", fill=(235, 186, 86), font=f_sec)

    bcx, bcy = 1118, 412
    bsc = 15.6  # px/m

    # Coupling ring octagon (outer 12.4m, bore 6.20m)
    draw_oct_ring(draw, bcx, bcy, 6.20 * bsc, 12.40 * bsc, (206, 198, 182), (16, 23, 35))
    # Replaceable cladding pads footprint (|x| in [8.35, 9.75], |z| <= 5.8) shown dashed
    for sx in (-1, 1):
        x0, x1 = bcx + sx * 8.35 * bsc, bcx + sx * 9.75 * bsc
        draw.rectangle([min(x0, x1), bcy - 5.8 * bsc, max(x0, x1), bcy + 5.8 * bsc], outline=(228, 168, 62), width=2)
    # Rail anchor saddles (|x| in [4.75, 6.20], |z| <= 1.05)
    for sx in (-1, 1):
        x0, x1 = bcx + sx * 4.75 * bsc, bcx + sx * 6.20 * bsc
        draw.rectangle([min(x0, x1), bcy - 1.05 * bsc, max(x0, x1), bcy + 1.05 * bsc], fill=(64, 74, 88), outline=(145, 165, 190))
    # Precision guide rails (|x| in [3.80, 4.75], |z| <= 0.85)
    for sx in (-1, 1):
        x0, x1 = bcx + sx * 3.80 * bsc, bcx + sx * 4.75 * bsc
        draw.rectangle([min(x0, x1), bcy - 0.85 * bsc, max(x0, x1), bcy + 0.85 * bsc], fill=(95, 108, 124), outline=(110, 224, 165), width=2)
    # Climber hull (front/aft bridge pods |z| in [0.75, 2.75] + side sponsons |x| in [1.05, 3.10], |z| <= 2.10)
    draw.rectangle([bcx - 3.10 * bsc, bcy - 2.75 * bsc, bcx + 3.10 * bsc, bcy - 0.75 * bsc], fill=(224, 218, 205), outline=(92, 86, 74), width=2)
    draw.rectangle([bcx - 3.10 * bsc, bcy + 0.75 * bsc, bcx + 3.10 * bsc, bcy + 2.75 * bsc], fill=(224, 218, 205), outline=(92, 86, 74), width=2)
    draw.rectangle([bcx - 3.10 * bsc, bcy - 2.10 * bsc, bcx - 1.05 * bsc, bcy + 2.10 * bsc], fill=(165, 172, 182), outline=(80, 88, 100), width=2)
    draw.rectangle([bcx + 1.05 * bsc, bcy - 2.10 * bsc, bcx + 3.10 * bsc, bcy + 2.10 * bsc], fill=(165, 172, 182), outline=(80, 88, 100), width=2)
    # Rollers tangent at |x|=3.80m
    for sx in (-1, 1):
        x0, x1 = bcx + sx * 2.40 * bsc, bcx + sx * 3.80 * bsc
        draw.rectangle([min(x0, x1), bcy - 0.36 * bsc, max(x0, x1), bcy + 0.36 * bsc], fill=(214, 158, 56), outline=(255, 226, 140), width=2)
    # Tether ribbon at center (|x|<=0.65, |z|<=0.18)
    draw.rectangle([bcx - 0.65 * bsc, bcy - 0.18 * bsc, bcx + 0.65 * bsc, bcy + 0.18 * bsc], fill=(42, 48, 58), outline=(140, 195, 255), width=2)

    # Dimension callouts on Cross-Section
    draw.text((bx0 + 16, by0 + 38), "R_ring_outer = 12.40 m (Octagon)\nR_ring_bore  =  6.20 m (Clear Bore)\nRail WorkFace: |x| = 3.800 m\nRoller Tread : |x| = 3.800 m (0.000m tangent)\nClimber Hull : |x|<=3.10m, |z|<=2.75m\nTether Slot  : 2.10 x 1.50 m (0.40m gap)\nMin Hull->Bore Clearance: 2.056 m\nMin Yoke->Rail Clearance: 0.350 m", fill=(195, 218, 245), font=f_txt)
    draw.text((bcx - 36, bcy + 12.6 * bsc), "+Z (Open Viewing Bay -> Camera)", fill=(130, 210, 255), font=f_txt)
    draw.text((bcx + 12.7 * bsc - 18, bcy - 10), "+X", fill=(240, 192, 92), font=f_lbl)

    # =========================================================================
    # Panel C (Center Bottom): Roller Contact vs Forbidden Clearance Legend
    # =========================================================================
    cx0, cy0, cx1, cy1 = 668, 682, 1340, 1180
    draw.rectangle([cx0, cy0, cx1, cy1], fill=(13, 19, 30), outline=(54, 76, 108), width=2)
    draw.text((cx0 + 14, cy0 + 10), "C. ROLLER CONTACT, BRAKE CALIPER & KINEMATIC CONTRACT", fill=(235, 186, 86), font=f_sec)

    # Draw crisp side-view roller + rail + caliper diagram
    rx_rail = cx0 + 420
    draw.rectangle([rx_rail, cy0 + 54, rx_rail + 72, cy1 - 36], fill=(70, 82, 98), outline=(110, 224, 165), width=2)
    draw.text((rx_rail + 8, cy0 + 62), "Rail\n+3.80..\n+4.75m", fill=(220, 242, 232), font=f_txt)
    # Two rollers tangent to rx_rail
    rr_px = 56
    for ry_c in (cy0 + 165, cy0 + 360):
        draw.ellipse([rx_rail - 2 * rr_px, ry_c - rr_px, rx_rail, ry_c + rr_px], fill=(82, 92, 106), outline=(245, 198, 92), width=3)
        draw.ellipse([rx_rail - rr_px - 16, ry_c - 16, rx_rail - rr_px + 16, ry_c + 16], fill=(214, 156, 54), outline=(255, 232, 165), width=2)
        for k in range(6):
            ang = k * math.pi / 3.0
            draw.line([(rx_rail - rr_px, ry_c), (rx_rail - rr_px + (rr_px - 4) * math.cos(ang), ry_c + (rr_px - 4) * math.sin(ang))], fill=(215, 166, 70), width=3)
        # Contact dot
        draw.ellipse([rx_rail - 5, ry_c - 5, rx_rail + 5, ry_c + 5], fill=(70, 240, 140))
    # Brake caliper between rollers
    draw.rectangle([rx_rail - 92, cy0 + 240, rx_rail - 16, cy0 + 286], fill=(182, 118, 48), outline=(255, 210, 120), width=2)
    draw.text((rx_rail - 88, cy0 + 255), "Brake Clamp", fill=(255, 240, 210), font=f_txt)

    notes_c = [
        "1. PERMITTED CONTACT (0.000m tangent):",
        "   - 4 Guide Rollers (R=0.70m) on |x|=3.800m",
        "   - Wheel angle: theta(t) = +/- s(t) / 0.70 rad",
        "   - 4 Brake Pads on rail +/-Z cheeks (|z|=0.85m)",
        "     Open gap=0.22m cruise -> 0.00m clamped",
        "",
        "2. FORBIDDEN INTERSECTION (Strict >0 gap):",
        "   - Hull/Yoke vs Rail body: >= 0.350 m",
        "   - Hull vs Tether Ribbon : >= 0.400 m",
        "   - Hull vs Ring Bore     : >= 2.056 m",
        "   - Roller vs Ring Saddle : >= 0.950 m",
        "",
        "3. SINGLE-TRIP METRIC KINEMATICS:",
        "   - Baseline: y=-28.0m -> +28.0m (56.0m)",
        "   - 10.0s @ 30fps (300 frames); v_max=7.5m/s",
        "   - Time compression: ~3x-6x orbital docking",
        "   - Stops cleanly at t=9.2s, holds to 10.0s",
        "   - NO end-frame teleport; explicit Reset!",
        "",
        "4. INJECTED FAILURE COUNTEREXAMPLES:",
        "   - CE1: Shrunk Ring Bore (6.20m -> 3.60m)",
        "   - CE2: Misaligned Rail (dx=+0.65m / 3.5deg)",
    ]
    ty = cy0 + 44
    for line in notes_c:
        col = (242, 190, 92) if line and line[0].isdigit() else (196, 215, 238)
        draw.text((cx0 + 16, ty), line, fill=col, font=f_txt)
        ty += 20

    # =========================================================================
    # Panel D (Right): Embedded Original Concept-First Paintings (Traceability)
    # =========================================================================
    dx0, dy0, dx1, dy1 = 1358, 82, 1900, 1180
    draw.rectangle([dx0, dy0, dx1, dy1], fill=(13, 19, 30), outline=(54, 76, 108), width=2)
    draw.text((dx0 + 14, dy0 + 10), "D. ORIGINAL CONCEPT-FIRST PAINTINGS", fill=(235, 186, 86), font=f_sec)

    for idx, (fn, cap) in enumerate((
        ("elevator_h4_concept_hero.jpg", "1) Hero Concept: Continuous Tether + Local Guide Truss\n    + Octagonal Coupling Ring + Climbing Freighter"),
        ("elevator_h4_concept_roller_detail.jpg", "2) Detail Concept: Spoked Guide Rollers + Calipers\n    + Open Ring Bore Clearance + Planet Limb"),
    )):
        im_c = Image.open(CONCEPT_DIR / fn).convert("RGB")
        tw = dx1 - dx0 - 28
        th = int(tw * 9 / 16)
        im_r = im_c.resize((tw, th), Image.Resampling.LANCZOS)
        py = dy0 + 46 + idx * (th + 66)
        img.paste(im_r, (dx0 + 14, py))
        draw.rectangle([dx0 + 14, py, dx0 + 14 + tw, py + th], outline=(105, 130, 165), width=2)
        draw.text((dx0 + 14, py + th + 8), cap, fill=(195, 214, 238), font=f_txt)

    # Material palette swatches at bottom-right
    sy_m = dy1 - 245
    draw.text((dx0 + 14, sy_m), "CIVILIZATION MATERIAL PALETTE (Same as H1/H2)", fill=(235, 186, 86), font=f_sec)
    swatches = [
        ((221, 215, 200), "Bone-White Ceramic (#ddd7c8) — Broad Lit Cladding & Ring"),
        ((61, 66, 73),    "Brushed Graphite (#3d4249) — Open X-Truss, Rails & Bore"),
        ((201, 146, 53),  "Ochre-Gold Accent (#c99235) — Climber Stripe & Swap Cladding"),
        ((246, 213, 148), "Warm Signal Lamp (#f6d594) — Ring Beacons & Brake Status"),
    ]
    for si, (rgb, txt) in enumerate(swatches):
        y = sy_m + 32 + si * 34
        draw.rectangle([dx0 + 16, y, dx0 + 48, y + 24], fill=rgb, outline=(180, 195, 215))
        draw.text((dx0 + 58, y + 5), txt, fill=(210, 224, 242), font=f_txt)

    out_path = CONCEPT_DIR / "dimension_interface_diagram.png"
    img.save(out_path)
    print(f"Wrote {out_path} ({W}x{H})")


if __name__ == "__main__":
    main()
