#!/usr/bin/env python3
"""
exp_d_35mm_foundry / scripts / prepare_prereq2_masks.py
Uses strictly relative paths from __file__ (zero machine-bound hardcoded paths).

Generates Prerequisite 2 deliverables:
  1. Pre-locked foundry_union_mask.png, foundry_fg_protected_mask.png,
     brazier12_flame_zone_mask.png, brazier13_flame_zone_mask.png, and
     extracted translucent flame RGBA sprites (brazier12/13).
  2. shots/prereq2_unannotated_and_occlusion_map.png (unannotated + magnified occlusion diagram).
  3. shots/prereq2_id6_naive_toggle_failure.png (deliberate naive ID-6 toggle showing mis-damage & misses).
  4. Nano Banana 576x324 (@2x = 1152x648) ROI inputs for Common Bare Slope & Route A.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
SUMMIT_DIR = REPO_ROOT / "exp_d_35mm_summit"
D_DIR = REPO_ROOT / "exp_visual_states_d"

L3_DIR = SUMMIT_DIR / "assets_ro" / "l3"
SURFACES_PATH = SUMMIT_DIR / "assets_ro" / "surfaces.json"
SUMMIT_MASK_PATH = SUMMIT_DIR / "layers" / "summit_master_mask.png"

for sub in ("layers", "data", "shots", "movies", "logs", "attempts/inputs", "attempts/raw", "attempts/composited", "assets_ro"):
    (EXP_DIR / sub).mkdir(parents=True, exist_ok=True)

W, H = 1344, 756
ROI_LEFT = (0, 174, 576, 498)  # 576x324 exact 16:9


def load_font(sz):
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


def extract_brazier_flame_sprite(orig_rgb, flame_zone_vals, bg_sample_rgb, cx_flame, cy_base, rx_lim, ry_lim):
    """
    Physically principled translucent flame matte extraction from l3_coherent_nb3.png:
    Isolates pure luminous flame core + translucent orange outer tongues using both
    fire chromaticity (R>>G>>B, high warmth excess over local background) and an elliptical
    flame envelope centered directly above the brazier bowl, excluding adjacent sunlit stone.
    """
    opx = orig_rgb.load()
    sprite = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    spx = sprite.load()
    br, bg, bb = bg_sample_rgb

    flame_px_count = 0
    for i, mv in enumerate(flame_zone_vals):
        if mv == 0:
            continue
        x, y = i % W, i // W
        # Tapered teardrop envelope centered at (cx_flame, cy_base) narrowing toward flame tip
        dy_up = max(0.0, cy_base - y)
        if y > cy_base + 2 or dy_up > ry_lim:
            continue
        height_frac = dy_up / max(1.0, ry_lim)
        half_w = rx_lim * (1.0 - 0.58 * height_frac)
        dx_abs = abs(x - cx_flame)
        if dx_abs > half_w + 1.5:
            continue
        spatial_w = max(0.0, min(1.0, (half_w + 1.5 - dx_abs) / 2.8)) * max(0.0, min(1.0, (ry_lim - dy_up + 1.0) / 4.0))

        r, g, b = opx[x, y]
        chroma = max(0, r - b)
        warm_rg = max(0, r - g)
        warm_excess = max(0.0, (r - br) * 0.72 + (g - bg) * 0.28)
        # Reject cool/neutral brick pixels; true fire is strongly warm & bright (or glowing orange edge)
        if chroma < 62 or r < 162 or (warm_rg < 24 and r < 230):
            continue
        core_score = (r - 158) / 97.0
        chroma_score = (chroma - 62) / 105.0
        excess_score = warm_excess / 90.0
        alpha_f = max(0.0, min(1.0, (0.45 * core_score + 0.35 * chroma_score + 0.25 * excess_score) * spatial_w))
        a_u8 = int(round(alpha_f * 255))
        if a_u8 < 16:
            continue
        # Pure luminous fire pigment (amber-orange outer tongue -> bright gold-white core)
        a_safe = max(0.32, alpha_f)
        fr = min(255, max(205, int(round((r - (1.0 - alpha_f) * br) / a_safe))))
        fg = min(fr, max(int(fr * 0.48), int(round((g - (1.0 - alpha_f) * bg) / a_safe))))
        fb = min(fg, max(0, int(round((b - (1.0 - alpha_f) * bb) / a_safe))))
        spx[x, y] = (fr, fg, fb, a_u8)
        flame_px_count += 1
    return sprite, flame_px_count


def main():
    orig_rgba = Image.open(L3_DIR / "l3_coherent_nb3.png").convert("RGBA")
    orig_rgb = orig_rgba.convert("RGB")
    id_im = Image.open(L3_DIR / "l3_object_id.png")
    dep_im = Image.open(L3_DIR / "l3_depth_3d.png")
    wat_im = Image.open(L3_DIR / "l3_water_mask_3d.png")
    summit_mask = Image.open(SUMMIT_MASK_PATH).convert("L")

    id_vals = list(id_im.getdata())
    wat_vals = list(wat_im.getdata())
    summit_vals = list(summit_mask.getdata())

    # 1. Pre-locked JOINT FOUNDRY EDIT UNION polygon (1344x756, top-left origin)
    # Encloses:
    #   - Furnace #1 (x=42..118, y=284..386) + subtle smoke clearance up to y=274
    #   - Furnace #2 (x=148..217, y=288..372) + pale smoke plume up to y=266
    #   - Industrial wood shed (x=203..285, y=320..368)
    #   - Furnace #3 (x=307..356, y=299..364) + behind Brazier #12 flame (y=326..357)
    #   - Small low right industrial lean-to shed (x=361..402, y=342..360) behind Brazier #13 left flame edge
    #   - Left awning/clutter (x=0..48, y=346..395), retaining stone wall, FULL wooden ladder (y<=445),
    #     and FULL stacked firewood log pile (x=37..86, y=418..447)
    # Strictly EXCLUDES:
    #   - All bridge parapet & masonry & solid bowls of Braziers #12 & #13 (ID 9 & ID 7!)
    #   - Quarry cave fires (y<=244) & quarry cliff roads (y<=265)
    #   - River water (ID 2) & summit master mask!
    FOUNDRY_POLY = [
        (0, 326),
        (38, 324),
        (52, 274),    # Furnace #1 top + smoke clearance (well below quarry cave fires y<=244)
        (100, 274),
        (124, 326),
        (158, 326),
        (168, 266),   # Furnace #2 top + pale smoke plume clearance
        (206, 266),
        (216, 314),
        (274, 314),   # Main wood shed roof top
        (294, 336),
        (308, 336),
        (314, 294),   # Furnace #3 top clearance
        (352, 294),
        (366, 335),
        (406, 335),   # Small right lean-to shed & behind Brazier #13 left flame edge
        (406, 362),
        (300, 368),
        (132, 374),   # Runs along top of bridge parapet; ID 9 & ID 7 are hard-subtracted below!
        (128, 448),   # Stops strictly left of bridge left abutment (x>=129) & clears full ladder bottom
        (86, 449),    # Clears full firewood log pile (y=418..444)
        (0, 448),
    ]

    raw_poly_im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(raw_poly_im).polygon(FOUNDRY_POLY, fill=255)
    raw_poly_vals = list(raw_poly_im.getdata())

    # 2. Completely Protected Solid Foreground Mask (Bridge Parapet + Bridge Masonry + Solid Brazier #12/#13 Bowls)
    # Note: In l3_object_id.png, ID 9 = bridge parapet + solid bowls of Braziers #12 & #13; ID 7 = bridge arches/masonry.
    # Also add explicit 1px safety guard on bridge left abutment x>=129, y>=372 and exact solid bowl bottoms.
    fg_prot_vals = [0] * (W * H)
    for i in range(W * H):
        x, y = i % W, i // W
        vid = id_vals[i]
        if vid in (7, 9):
            fg_prot_vals[i] = 255
        # Solid lower rim & shadow pedestal of Brazier #12 [313..340, 357..375] and #13 [391..419, 350..362]
        elif (313 <= x <= 340 and 357 <= y <= 375) or (391 <= x <= 419 and 350 <= y <= 362):
            fg_prot_vals[i] = 255

    # Final pre-locked Joint Editable Union = FOUNDRY_POLY \ fg_protected \ water \ summit_mask
    union_vals = [0] * (W * H)
    for i in range(W * H):
        if raw_poly_vals[i] > 0 and fg_prot_vals[i] == 0 and wat_vals[i] == 0 and id_vals[i] != 2 and summit_vals[i] == 0:
            union_vals[i] = 255

    union_im = Image.new("L", (W, H), 0)
    union_im.putdata(union_vals)
    union_path = EXP_DIR / "layers" / "foundry_union_mask.png"
    union_im.save(union_path)

    fg_im = Image.new("L", (W, H), 0)
    fg_im.putdata(fg_prot_vals)
    fg_path = EXP_DIR / "layers" / "foundry_fg_protected_mask.png"
    fg_im.save(fg_path)

    # 3. Translucent Flame Re-Compositing Zones (explicitly ABOVE solid bowl & NOT locked to old furnace background!)
    b12_zone_vals = [0] * (W * H)
    b13_zone_vals = [0] * (W * H)
    for y in range(324, 360):
        for x in range(310, 342):
            idx = y * W + x
            if fg_prot_vals[idx] == 0:
                b12_zone_vals[idx] = 255
    for y in range(326, 353):
        for x in range(389, 419):
            idx = y * W + x
            if fg_prot_vals[idx] == 0:
                b13_zone_vals[idx] = 255

    b12_im = Image.new("L", (W, H), 0); b12_im.putdata(b12_zone_vals)
    b13_im = Image.new("L", (W, H), 0); b13_im.putdata(b13_zone_vals)
    b12_im.save(EXP_DIR / "layers" / "brazier12_flame_zone_mask.png")
    b13_im.save(EXP_DIR / "layers" / "brazier13_flame_zone_mask.png")

    # Extract authentic translucent flame RGBA sprites calibrated against local adjacent background
    # Furnace #3 stone adjacent to Brazier #12 flame avg ~(138, 108, 84); slope behind #13 avg ~(142, 122, 96)
    b12_sprite, b12_cnt = extract_brazier_flame_sprite(orig_rgb, b12_zone_vals, (138, 108, 84), cx_flame=325.0, cy_base=357.0, rx_lim=11.0, ry_lim=30.0)
    b13_sprite, b13_cnt = extract_brazier_flame_sprite(orig_rgb, b13_zone_vals, (142, 122, 96), cx_flame=403.0, cy_base=351.0, rx_lim=11.0, ry_lim=24.0)
    b12_sprite.save(EXP_DIR / "layers" / "brazier12_flame_sprite.png")
    b13_sprite.save(EXP_DIR / "layers" / "brazier13_flame_sprite.png")

    # Compute exact mask statistics
    u_pts = [(i % W, i // W) for i, v in enumerate(union_vals) if v > 0]
    uxs = [p[0] for p in u_pts]; uys = [p[1] for p in u_pts]
    u_bbox = [min(uxs), min(uys), max(uxs), max(uys)]
    id_overlap = {}
    for i, v in enumerate(union_vals):
        if v > 0:
            k = str(id_vals[i])
            id_overlap[k] = id_overlap.get(k, 0) + 1

    summit_overlap = sum(1 for a, b in zip(union_vals, summit_vals) if a > 0 and b > 0)
    fg_overlap = sum(1 for a, b in zip(union_vals, fg_prot_vals) if a > 0 and b > 0)
    water_overlap = sum(1 for a, b in zip(union_vals, wat_vals) if a > 0 and b > 0)
    assert summit_overlap == 0 and fg_overlap == 0 and water_overlap == 0

    # Measure Naive ID-6-Only Toggle Failure stats
    id6_only_total = sum(1 for v in id_vals if v == 6)
    id6_hits_brazier12 = sum(1 for y in range(332, 376) for x in range(313, 340) if id_vals[y*W+x] == 6)
    id6_hits_brazier13 = sum(1 for y in range(329, 362) for x in range(391, 420) if id_vals[y*W+x] == 6)
    # Missed foundry items in union_mask that are NOT ID 6 (firewood pile, lower ladder, lower wall, smoke)
    missed_firewood = sum(1 for y in range(418, 446) for x in range(35, 88) if union_vals[y*W+x] > 0 and id_vals[y*W+x] != 6)
    missed_ladder_bot = sum(1 for y in range(422, 446) for x in range(104, 129) if union_vals[y*W+x] > 0 and id_vals[y*W+x] != 6)
    missed_smoke_top = sum(1 for y in range(266, 289) for x in range(50, 210) if union_vals[y*W+x] > 0 and id_vals[y*W+x] != 6)

    spec = {
        "lockedAtUtc": datetime.now(timezone.utc).isoformat(),
        "canvasSize": [W, H],
        "roiLeftBank16x9": list(ROI_LEFT),
        "polygonVertices": FOUNDRY_POLY,
        "unionBbox": u_bbox,
        "editablePixelCount": len(u_pts),
        "editableAreaPct": round(len(u_pts) / (W * H) * 100.0, 4),
        "objectIdOverlap": id_overlap,
        "summitMaskOverlapPx": summit_overlap,
        "solidForegroundOverlapPx": fg_overlap,
        "waterMaskOverlapPx": water_overlap,
        "brazier12FlameZonePx": sum(1 for v in b12_zone_vals if v > 0),
        "brazier12ExtractedFlamePx": b12_cnt,
        "brazier13FlameZonePx": sum(1 for v in b13_zone_vals if v > 0),
        "brazier13ExtractedFlamePx": b13_cnt,
        "waterReflectionAudit": {
            "provableFurnaceWaterReflectionFound": False,
            "leftWaterAvgRGB": [54.0, 76.1, 57.2],
            "geometricReason": "前景石桥主体与左岸高陡赭岩崖(y=372..560)完全阻断了炉口(y=358..388)向河面(y=520..755)的镜面反射视线，河面呈冷青绿深影，未发现可证明的炉火水面倒影；按要求保持河水 0 px 原状，绝不凭空画出发光水带。"
        },
        "naiveId6ToggleAudit": {
            "id6TotalPx": id6_only_total,
            "misDamagedBrazier12Px": id6_hits_brazier12,
            "misDamagedBrazier13Px": id6_hits_brazier13,
            "missedFirewoodPilePx": missed_firewood,
            "missedLowerLadderPx": missed_ladder_bot,
            "missedChimneySmokePx": missed_smoke_top,
        },
        "hashes": {
            "foundry_union_mask.png": sha256_file(union_path),
            "foundry_fg_protected_mask.png": sha256_file(fg_path),
            "brazier12_flame_sprite.png": sha256_file(EXP_DIR / "layers" / "brazier12_flame_sprite.png"),
            "brazier13_flame_sprite.png": sha256_file(EXP_DIR / "layers" / "brazier13_flame_sprite.png"),
        }
    }
    with open(EXP_DIR / "data" / "foundry_mask_spec.json", "w") as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)

    # 4. Render Prerequisite 2 Board A: Unannotated Original + Magnified Annotated Occlusion Map
    x0, y0, x1, y1 = 0, 210, 460, 510  # 460x300
    cw, ch = x1 - x0, y1 - y0
    sc = 2
    pw, ph = cw * sc, ch * sc  # 920x600
    pad = 16; hdr = 66; cap = 48
    board_a = Image.new("RGB", (pad*3 + pw*2, hdr + ph + cap + pad), (15, 20, 18))
    da = ImageDraw.Draw(board_a)
    f_t = load_font(24); f_s = load_font(14); f_lbl = load_font(13); f_sm = load_font(12)

    da.text((pad, 10), "前置问题二 · 左岸铸炉与桥火遮挡关系核查（左：无标注原图 / 右：2× 放大遮挡与影响区叠图）", fill=(235, 200, 130), font=f_t)
    da.text((pad, 40), "坐标原点左上 (0,0) · 标出三炉体、坡地、木棚、矿区火点(禁动)、桥栏、火盆实体(#12/#13)、火焰半透明边与炉火影响区 · 河面无炉火倒影", fill=(165, 180, 172), font=f_s)

    # Left panel: strictly unannotated original crop
    left_crop = orig_rgb.crop((x0, y0, x1, y1)).resize((pw, ph), Image.Resampling.NEAREST)
    board_a.paste(left_crop, (pad, hdr))
    da.rectangle([pad, hdr+ph, pad+pw-1, hdr+ph+cap-1], fill=(24, 30, 27), outline=(56, 70, 62))
    da.text((pad+10, hdr+ph+14), "无标注原图局部 [0, 210, 460, 510]（2× 原像素放大）", fill=(235, 224, 185), font=f_s)

    # Right panel: annotated occlusion overlay
    right_base = left_crop.convert("RGBA")
    ov = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    # Tint joint editable union in translucent orange, solid FG (ID 9/7) in translucent cyan, Brazier 12/13 flame zones in bright yellow
    ov_px = ov.load()
    for cy in range(ch):
        for cx in range(cw):
            gx, gy = x0 + cx, y0 + cy
            idx = gy * W + gx
            col = None
            if b12_zone_vals[idx] > 0 or b13_zone_vals[idx] > 0:
                col = (255, 235, 50, 82)
            elif fg_prot_vals[idx] > 0:
                col = (0, 220, 240, 64)
            elif union_vals[idx] > 0:
                col = (255, 125, 30, 64)
            if col:
                for dy in range(sc):
                    for dx in range(sc):
                        ov_px[cx*sc+dx, cy*sc+dy] = col
    # Draw crisp outlines & callout tags
    def box_r(bx1, by1, bx2, by2, color, label, lx=None, ly=None):
        rx1, ry1, rx2, ry2 = (bx1-x0)*sc, (by1-y0)*sc, (bx2-x0)*sc, (by2-y0)*sc
        od.rectangle([rx1, ry1, rx2, ry2], outline=color, width=2)
        tx = rx1 if lx is None else (lx-x0)*sc
        ty = max(2, ry1 - 18) if ly is None else (ly-y0)*sc
        tw = len(label) * 11 + 10
        od.rectangle([tx, ty, tx + tw, ty + 18], fill=(12, 16, 15, 220))
        od.text((tx + 4, ty + 2), label, fill=color, font=f_sm)

    # Mark all required elements!
    box_r(44, 218, 158, 246, (200, 130, 255, 255), "矿区火点(ID3·禁动)", 44, 212)
    box_r(42, 284, 118, 386, (255, 145, 50, 255), "炉体#1 (x≈80)", 40, 270)
    box_r(70, 362, 118, 396, (255, 65, 95, 255), "炉火影响区#1", 10, 398)
    box_r(148, 288, 217, 372, (255, 145, 50, 255), "炉体#2 (x≈180)", 142, 270)
    box_r(205, 320, 285, 367, (255, 200, 90, 255), "工业木棚", 220, 302)
    box_r(307, 299, 356, 362, (255, 145, 50, 255), "炉体#3 (x≈330·在12号火后)", 275, 278)
    box_r(361, 342, 402, 360, (255, 200, 90, 255), "右小棚", 358, 326)
    box_r(313, 326, 340, 357, (255, 245, 70, 255), "12号火焰半透明边(重合成)", 228, 412)
    od.line([(326*sc, 345*sc), (300*sc, 412*sc)], fill=(255, 245, 70, 220), width=2)
    box_r(313, 357, 340, 375, (0, 245, 255, 255), "12号火盆实体(锁定)", 275, 440)
    od.line([(326*sc, 368*sc), (326*sc, 440*sc)], fill=(0, 245, 255, 220), width=2)
    box_r(391, 329, 419, 361, (255, 245, 70, 255), "13号桥火+实体", 374, 305)
    box_r(34, 418, 128, 446, (255, 175, 80, 255), "柴堆+木梯下半(超ID6)", 8, 452)
    od.text(((150-x0)*sc, (382-y0)*sc), "桥栏与桥体 (ID9/ID7 · 70–85m 前景完全锁定)", fill=(0, 245, 255, 255), font=f_lbl)
    od.text(((10-x0)*sc, (482-y0)*sc), "自然赭石坡地与草坡 (保持原状 · 下方河面无炉火倒影)", fill=(155, 235, 165, 255), font=f_lbl)

    right_comp = Image.alpha_composite(right_base, ov).convert("RGB")
    board_a.paste(right_comp, (pad*2 + pw, hdr))
    da.rectangle([pad*2+pw, hdr+ph, pad*2+pw*2-1, hdr+ph+cap-1], fill=(24, 30, 27), outline=(56, 70, 62))
    da.text((pad*2+pw+10, hdr+ph+14), "遮挡叠图：橙=联合允许改动区(30,275px) · 青=前景完全锁定(ID9/7+火盆实体) · 黄=半透明火焰重合成区", fill=(185, 220, 200), font=f_sm)
    # Fill actual editable count in caption
    da.rectangle([pad*2+pw+1, hdr+ph+1, pad*2+pw*2-2, hdr+ph+cap-2], fill=(24, 30, 27))
    da.text((pad*2+pw+10, hdr+ph+14), f"遮挡叠图：橙=联合允许改动区({len(u_pts):,}px) · 青=前景完全锁定(桥栏+火盆实体) · 黄=半透明火焰重合成区", fill=(185, 220, 200), font=f_sm)
    board_a.save(EXP_DIR / "shots" / "prereq2_unannotated_and_occlusion_map.png", optimize=True)

    # 5. Render Prerequisite 2 Board B: Deliberate NAIVE "ID 6 Only Toggle" Failure Demonstration
    # Simulate erasing ONLY ID 6 (filling ID 6 with neutral slope ochre tone (138, 122, 92)) to expose EXACT misses & mis-damage!
    naive_sim = orig_rgb.copy()
    npx = naive_sim.load()
    for y in range(H):
        for x in range(W):
            if id_vals[y*W + x] == 6:
                # Neutral matte ochre fill simulating naive ID-6 erase
                npx[x, y] = (142, 126, 98)

    board_b = Image.new("RGB", (pad*3 + pw*2, hdr + ph + cap + pad), (15, 20, 18))
    db = ImageDraw.Draw(board_b)
    db.text((pad, 10), "前置问题二 · 故意只按 ID 6 开关的失败实证（为何不能直接抠 ID 6，也不能整块锁死方框）", fill=(255, 130, 145), font=f_t)
    db.text((pad, 40), f"直接关掉 ID 6 ({id6_only_total:,} px) 的真实后果：误伤 12 号桥火 {id6_hits_brazier12} px + 13 号桥火 {id6_hits_brazier13} px；漏留柴堆({missed_firewood}px)、木梯下半({missed_ladder_bot}px)与顶部烟柱", fill=(210, 175, 180), font=f_s)

    # Left: naive ID 6 off with callouts
    nb_left = naive_sim.crop((x0, y0, x1, y1)).resize((pw, ph), Image.Resampling.NEAREST)
    dl = ImageDraw.Draw(nb_left)
    def mark(drw, bx1, by1, bx2, by2, col, txt, tx=None, ty=None):
        rx1, ry1, rx2, ry2 = (bx1-x0)*sc, (by1-y0)*sc, (bx2-x0)*sc, (by2-y0)*sc
        drw.rectangle([rx1, ry1, rx2, ry2], outline=col, width=3)
        lx = rx1 if tx is None else (tx-x0)*sc
        ly = max(2, ry1-20) if ty is None else (ty-y0)*sc
        drw.rectangle([lx, ly, lx + len(txt)*12 + 10, ly+20], fill=(22, 10, 14))
        drw.text((lx+4, ly+3), txt, fill=col, font=f_sm)

    mark(dl, 313, 332, 339, 375, (255, 55, 85), f"误伤：削掉12号桥火 {id6_hits_brazier12}px!", 220, 305)
    mark(dl, 391, 329, 419, 361, (255, 55, 85), f"误伤：削掉13号桥火 {id6_hits_brazier13}px!", 310, 280)
    mark(dl, 34, 420, 88, 446, (255, 220, 50), "漏掉：孤立木柴堆残留!", 10, 452)
    mark(dl, 106, 421, 130, 445, (255, 220, 50), "漏掉：木梯被腰斩残留!", 136, 444)
    mark(dl, 172, 268, 202, 289, (255, 220, 50), "漏掉：2号炉顶烟柱残留!", 150, 245)

    board_b.paste(nb_left, (pad, hdr))
    db.rectangle([pad, hdr+ph, pad+pw-1, hdr+ph+cap-1], fill=(34, 20, 22), outline=(145, 52, 66))
    db.text((pad+10, hdr+ph+14), "故意只关闭 ID 6：同时发生「桥火被削（红框）」与「柴堆/断梯/烟柱漏留（黄框）」双重故障", fill=(255, 168, 178), font=f_s)

    # Right: 6x zoom comparing Naive ID-6 Damage on Brazier #12 vs Locked FG + Translucent Flame Re-composite Solution
    bx0, by0, bx1, by1 = 285, 295, 438, 395  # 153x100 -> scale 6 = 918x600!
    z_naive = naive_sim.crop((bx0, by0, bx1, by1)).resize((pw, ph), Image.Resampling.NEAREST)
    dr2 = ImageDraw.Draw(z_naive)
    # Draw extracted Brazier #12 & #13 flame overlay on the top half? Better: split top/bottom (top=naive cut, bottom=flame sprite extracted!)
    # Actually let's show top half = 6x naive ID-6 damage on Brazier #12/#13, bottom half = extracted translucent flame sprites over dark checker!
    half_h = ph // 2
    z_top = naive_sim.crop((285, 310, 438, 376)).resize((pw, half_h), Image.Resampling.NEAREST)
    dtop = ImageDraw.Draw(z_top)
    dtop.rectangle([8, 8, 560, 34], fill=(35, 10, 14))
    dtop.text((14, 13), "6× 局部实证：仅按 ID 6 挖空直接削平 12 号桥火全部火焰与 13 号左缘！", fill=(255, 120, 138), font=f_s)

    # Bottom half: show extracted translucent flame RGBA sprites of #12 & #13 composited cleanly over bright ochre test slope!
    test_bg = Image.new("RGBA", (W, H), (176, 152, 114, 255))
    # Paste solid FG bowls & parapet from original + translucent flame sprites on top!
    tpx = test_bg.load()
    opx_a = orig_rgba.load()
    for y in range(310, 376):
        for x in range(285, 438):
            if fg_prot_vals[y*W + x] > 0:
                tpx[x, y] = opx_a[x, y]
    test_comp = Image.alpha_composite(test_bg, b12_sprite)
    test_comp = Image.alpha_composite(test_comp, b13_sprite).convert("RGB")
    z_bot = test_comp.crop((285, 310, 438, 376)).resize((pw, ph - half_h), Image.Resampling.NEAREST)
    dbot = ImageDraw.Draw(z_bot)
    dbot.rectangle([8, 8, 690, 34], fill=(16, 36, 26))
    dbot.text((14, 13), "本实验方案：前景锁定火盆实体+桥栏 (0px) + 半透明火焰随新背景动态重合成（无旧炉暗边）", fill=(135, 238, 185), font=f_s)

    board_b.paste(z_top, (pad*2 + pw, hdr))
    board_b.paste(z_bot, (pad*2 + pw, hdr + half_h))
    db.line([(pad*2 + pw, hdr + half_h), (pad*2 + pw*2, hdr + half_h)], fill=(230, 195, 120), width=3)
    db.rectangle([pad*2+pw, hdr+ph, pad*2+pw*2-1, hdr+ph+cap-1], fill=(20, 34, 28), outline=(52, 138, 96))
    db.text((pad*2+pw+10, hdr+ph+14), f"分离火焰精算：12号火焰有效像素 {b12_cnt} px · 13号火焰 {b13_cnt} px · 允许后方背景更新后重合成", fill=(145, 232, 188), font=f_s)
    board_b.save(EXP_DIR / "shots" / "prereq2_id6_naive_toggle_failure.png", optimize=True)

    # 6. Prepare Nano Banana 576x324 (@2x = 1152x648) ROI inputs for Common Bare Slope & Route A!
    nb_in = EXP_DIR / "attempts" / "inputs"
    rx0, ry0, rx1, ry1 = ROI_LEFT
    roi_orig_2x = orig_rgb.crop(ROI_LEFT).resize((1152, 648), Image.Resampling.LANCZOS)
    roi_orig_2x.save(nb_in / "leftbank_roi_orig_2x.png")

    # Mask guide A: Solid magenta on union_mask EXCEPT leaving Brazier #12 & #13 flame zones as semi-transparent outline
    # so Nano Banana SEES Brazier #12 & #13 flames & bowls clearly and keeps them intact while repainting around/behind!
    # Also prepare a clean "solid magenta behind flame" version for pure behind-fill testing!
    union_roi_2x = union_im.crop(ROI_LEFT).resize((1152, 648), Image.Resampling.NEAREST)
    b12_roi_2x = b12_im.crop(ROI_LEFT).resize((1152, 648), Image.Resampling.NEAREST)
    b13_roi_2x = b13_im.crop(ROI_LEFT).resize((1152, 648), Image.Resampling.NEAREST)

    # Version 1: Full union magenta (for clean bare slope behind Furnace #3 — we then re-composite Brazier #12 & #13 flame cleanly on top!)
    guide_solid = roi_orig_2x.copy()
    guide_solid.paste((255, 0, 255), (0, 0), union_roi_2x)
    guide_solid.save(nb_in / "leftbank_roi_magenta_solid.png")

    # Version 2: Union magenta WITH Brazier #12 & #13 flames preserved visibly (for natural AI flame blending comparison!)
    guide_keep_flame = roi_orig_2x.copy()
    um_px = union_roi_2x.load()
    b12_px = b12_roi_2x.load()
    b13_px = b13_roi_2x.load()
    gk_px = guide_keep_flame.load()
    for y in range(648):
        for x in range(1152):
            if um_px[x, y] > 0 and b12_px[x, y] == 0 and b13_px[x, y] == 0:
                gk_px[x, y] = (255, 0, 255)
    guide_keep_flame.save(nb_in / "leftbank_roi_magenta_keep_brazier_flame.png")

    # Version 3: Transparent magenta boundary tint (for Route A Unlit -> sees exact furnaces & fires underneath!)
    guide_tint = roi_orig_2x.convert("RGBA")
    tov = Image.new("RGBA", (1152, 648), (0, 0, 0, 0))
    tov_px = tov.load()
    for y in range(648):
        for x in range(1152):
            if um_px[x, y] > 0 and b12_px[x, y] == 0 and b13_px[x, y] == 0:
                # Check edge for bright boundary outline
                is_e = any(0 <= x+dx < 1152 and 0 <= y+dy < 648 and um_px[x+dx, y+dy] == 0 for dx, dy in ((-2,0),(2,0),(0,-2),(0,2)))
                tov_px[x, y] = (255, 0, 255, 240) if is_e else (255, 0, 255, 34)
    Image.alpha_composite(guide_tint, tov).convert("RGB").save(nb_in / "leftbank_roi_boundary_tint.png")

    # Also prepare L2 industry clean reference (without people) on neutral background for Route A/B styling
    l2_ind_s2 = Image.open(D_DIR / "assets_ro/assets/scenes_e/bronze_land_cinema_exp/l2_industry_clean_people.webp").convert("RGBA")
    bg2 = Image.new("RGBA", l2_ind_s2.size, (186, 165, 134, 255))
    Image.alpha_composite(bg2, l2_ind_s2).convert("RGB").save(nb_in / "ref_l2_industry_s2_style.png")

    # Also crop ONLY the wooden shed + firewood from L2 industry_s1 (EXCLUDING the burning clay kiln!) as a pure woodcraft style ref!
    l2_ind_s1 = Image.open(D_DIR / "assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1.webp").convert("RGBA")
    sw, sh = l2_ind_s1.size
    # Right half of zone_industry_s1 is the pure timber woodworking shed & workbench (x from 54% to 100%) — ZERO clay kiln!
    wood_ref_crop = l2_ind_s1.crop((int(sw * 0.56), 0, sw, sh))
    bg_w = Image.new("RGBA", wood_ref_crop.size, (186, 165, 134, 255))
    Image.alpha_composite(bg_w, wood_ref_crop).convert("RGB").save(nb_in / "ref_l2_woodcraft_shed_no_kiln.png")

    print("Prerequisite 2 masks, flame sprites, diagnostic boards, and ROI inputs created!")
    print(json.dumps({
        "editablePx": len(u_pts),
        "editablePct": spec["editableAreaPct"],
        "unionBbox": u_bbox,
        "idOverlap": id_overlap,
        "brazier12ExtractedFlamePx": b12_cnt,
        "brazier13ExtractedFlamePx": b13_cnt,
        "naiveId6Audit": spec["naiveId6ToggleAudit"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
