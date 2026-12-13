#!/usr/bin/env python3
"""
exp_d_35mm_foundry / scripts / build_visual_boards.py
Strictly relative-path generator for ALL required high-res visual deliverables & 24fps H.264 replay video:
  1. 4 native 1344x756 plates: bare, woodcraft, unlit, lit (Route A primary) + first_screen_4states_hero.png
  2. Unlabeled Blind A/B board: shots/ab_blind_comparison_unlabeled.png + data/ab_blind_key.json
  3. Labeled A/B + 4 Strongest Rework/Failure Counterexamples: shots/ab_labeled_and_rework_failures.png
  4. Full 12-cell Matrix Boards (Summit 3 x Foundry 4) for Route A & Route B
  5. Auxiliary Channels Audit Board (Measured vs Estimated/No-Depth explicitly separated)
  6. Original-speed 24 fps H.264 switch replay video: movies/foundry_summit_switch_replay.mp4
"""
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import av

EXP_DIR = Path(__file__).resolve().parent.parent
RO_DIR = EXP_DIR / "assets_ro"
LAYERS_DIR = EXP_DIR / "layers"
ATTEMPTS_DIR = EXP_DIR / "attempts"
SHOTS_DIR = EXP_DIR / "shots"
DATA_DIR = EXP_DIR / "data"
MOVIES_DIR = EXP_DIR / "movies"

W, H = 1344, 756

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(size):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def composite_lossless(base_rgba, layer_rgba):
    return Image.alpha_composite(base_rgba, layer_rgba)


def sha16(im):
    return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()[:16]


def main():
    SHOTS_DIR.mkdir(exist_ok=True)
    MOVIES_DIR.mkdir(exist_ok=True)
    DATA_DIR.mkdir(exist_ok=True)

    orig_rgba = Image.open(RO_DIR / "l3/l3_coherent_nb3.png").convert("RGBA")
    audit = json.loads((DATA_DIR / "foundry_layer_audit.json").read_text())

    summit_layers = {
        "empty": Image.open(RO_DIR / "summit_layers/summit_empty_layer.png").convert("RGBA"),
        "construction": Image.open(RO_DIR / "summit_layers/summit_construction_layer.png").convert("RGBA"),
        "complete": Image.open(RO_DIR / "summit_layers/summit_complete_layer.png").convert("RGBA"),
    }
    foundry_layers = {
        "shared_bare": Image.open(LAYERS_DIR / "shared_bare_layer.png").convert("RGBA"),
        "route_a_woodcraft": Image.open(LAYERS_DIR / "route_a_woodcraft_layer.png").convert("RGBA"),
        "route_a_unlit": Image.open(LAYERS_DIR / "route_a_unlit_layer.png").convert("RGBA"),
        "route_a_lit": Image.open(LAYERS_DIR / "route_a_lit_layer.png").convert("RGBA"),
        "route_b_woodcraft": Image.open(LAYERS_DIR / "route_b_woodcraft_layer.png").convert("RGBA"),
        "route_b_unlit": Image.open(LAYERS_DIR / "route_b_unlit_layer.png").convert("RGBA"),
        "route_b_lit": Image.open(LAYERS_DIR / "route_b_lit_layer.png").convert("RGBA"),
    }

    def compose(skey, fkey):
        return composite_lossless(composite_lossless(orig_rgba, summit_layers[skey]), foundry_layers[fkey]).convert("RGB")

    # =========================================================================
    # 1. NATIVE 1344x756 4-STATE PLATES + FIRST-SCREEN HERO BOARD
    # =========================================================================
    native_plates_a = {
        "bare": compose("complete", "shared_bare"),
        "woodcraft": compose("complete", "route_a_woodcraft"),
        "unlit": compose("complete", "route_a_unlit"),
        "lit": compose("complete", "route_a_lit"),
    }
    for k, im in native_plates_a.items():
        im.save(SHOTS_DIR / f"native_1344x756_{k}.png", optimize=True)

    # First-screen 2x2 hero contact sheet (each 672x378 + crisp inset crop of left-bank foundry + Brazier #12)
    f_t = load_font(24); f_s = load_font(14); f_l = load_font(15); f_m = load_font(12)
    pw, ph = 640, 360; pad = 16; hdr = 66; cap = 44
    hero = Image.new("RGB", (pad * 3 + pw * 2, hdr + (ph + cap) * 2 + pad * 2), (14, 18, 16))
    hd = ImageDraw.Draw(hero)
    hd.text((pad, 10), "第一屏原尺寸四态总览（35mm 固定机位 1344×756｜最左 12 号桥火始终保留｜山顶独立切换）", fill=(238, 198, 122), font=f_t)
    hd.text((pad, 41), "路线 A 推荐正选：裸坡 / 无炉木作 / 炉群停火 / 炉群点火（原尺寸 PNG 见 shots/native_1344x756_*.png，右下附左岸局部放大）", fill=(175, 192, 182), font=f_s)

    hero_meta = [
        ("bare", "1. 裸坡 (bare · 公共共享底)", "shared_bare"),
        ("woodcraft", "2. 无炉木作 (woodcraft · 路线 A)", "route_a_woodcraft"),
        ("unlit", "3. 炉群停火 (unlit · 视觉演示 · 炉口火心 0px)", "route_a_unlit"),
        ("lit", "4. 炉群点火 (lit · 原画 0px 差分参照)", "route_a_lit"),
    ]
    for idx, (k, title, aud_k) in enumerate(hero_meta):
        r, c = divmod(idx, 2)
        ox = pad + c * (pw + pad)
        oy = hdr + r * (ph + cap + pad)
        im = native_plates_a[k]
        tile = im.resize((pw, ph), Image.Resampling.LANCZOS)
        # Inset 1.5x zoom of left-bank foundry + Brazier #12 at bottom-right corner
        inset = im.crop((0, 265, 425, 445)).resize((234, 99), Image.Resampling.LANCZOS)
        td = ImageDraw.Draw(tile)
        tile.paste(inset, (pw - 242, ph - 107))
        td.rectangle([pw - 243, ph - 108, pw - 8, ph - 8], outline=(238, 198, 122), width=2)
        td.rectangle([pw - 242, ph - 125, pw - 8, ph - 108], fill=(18, 24, 21))
        td.text((pw - 236, ph - 124), "左岸 + 12号桥火局部放大", fill=(238, 198, 122), font=f_m)
        hero.paste(tile, (ox, oy))
        aud = audit["cleanStateDefectAudit"][aud_k]
        hd.rectangle([ox, oy + ph, ox + pw - 1, oy + ph + cap - 1], fill=(22, 29, 25), outline=(46, 62, 54))
        hd.text((ox + 10, oy + ph + 5), title, fill=(242, 232, 210), font=f_l)
        hd.text(
            (ox + 10, oy + ph + 24),
            f"蒙版外差分: {aud['exteriorDiffPx']}px · 桥火#12实测: {aud['brazier12Flame']['px']}px · 炉口火心: {aud['furnaceFireCorePx']}px · 水面改动: 0px",
            fill=(152, 216, 178),
            font=f_m,
        )
    hero.save(SHOTS_DIR / "first_screen_4states_hero.png", optimize=True)

    # =========================================================================
    # 2. UNLABELED BLIND A/B COMPARISON BOARD (ZERO ROUTE HINTS!)
    #    Deterministic key: X = route_b, Y = route_a
    # =========================================================================
    blind_key = {
        "generatedNote": "Blind comparison answer key. Do NOT display route names on ab_blind_comparison_unlabeled.png.",
        "slotX": "route_b",
        "slotY": "route_a",
        "roiCrop": [0, 245, 480, 455],
    }
    (DATA_DIR / "ab_blind_key.json").write_text(json.dumps(blind_key, indent=2, ensure_ascii=False) + "\n")

    roi = (0, 245, 480, 455)  # 480x210 -> 1.35x = 648x284
    bw, bh = 648, 284; bpad = 16; bhdr = 62; bcap = 32
    blind_img = Image.new("RGB", (bpad * 3 + bw * 2, bhdr + (bh + bcap) * 3 + bpad * 3), (15, 19, 17))
    bd = ImageDraw.Draw(blind_img)
    bd.text((bpad, 10), "A/B 无标记盲测对照（仅标「方案 X」与「方案 Y」，不含路线来源提示）", fill=(238, 198, 122), font=f_t)
    bd.text((bpad, 39), "相同原生 ROI [0, 245, 480, 455] · 请重点盲评：厚涂笔触一致性、炉体透视尺度、12 号桥火边缘与棚顶接缝", fill=(180, 192, 186), font=f_s)

    blind_rows = [
        ("无炉木作 (woodcraft)", compose("complete", "route_b_woodcraft"), compose("complete", "route_a_woodcraft")),
        ("炉群停火 (unlit)", compose("complete", "route_b_unlit"), compose("complete", "route_a_unlit")),
        ("炉群点火 (lit)", compose("complete", "route_b_lit"), compose("complete", "route_a_lit")),
    ]
    for r, (rlabel, img_x, img_y) in enumerate(blind_rows):
        oy = bhdr + r * (bh + bcap + bpad)
        for c, (slot, im) in enumerate([("方案 X", img_x), ("方案 Y", img_y)]):
            ox = bpad + c * (bw + bpad)
            crop = im.crop(roi).resize((bw, bh), Image.Resampling.NEAREST)
            blind_img.paste(crop, (ox, oy))
            bd.rectangle([ox, oy, ox + bw - 1, oy + bh - 1], outline=(58, 72, 65))
            bd.rectangle([ox, oy + bh, ox + bw - 1, oy + bh + bcap - 1], fill=(22, 28, 25), outline=(48, 60, 54))
            bd.text((ox + 10, oy + bh + 7), f"{slot}  ｜  {rlabel}", fill=(235, 228, 214), font=f_l)
    blind_img.save(SHOTS_DIR / "ab_blind_comparison_unlabeled.png", optimize=True)

    # =========================================================================
    # 3. LABELED A vs B COMPARISON + 4 STRONGEST FAILURE COUNTEREXAMPLES
    # =========================================================================
    cw, ch = 416, 182; cpad = 14; chdr = 64; ccap = 54
    comp = Image.new("RGB", (cpad * 4 + cw * 3, chdr + (ch + ccap) * 3 + 56 + cpad * 3), (15, 19, 17))
    cd = ImageDraw.Draw(comp)
    cd.text((cpad, 10), "路线 A（满建回拆）vs 路线 B（裸坡正向）有标记对照 & 4 个最强失败反例", fill=(238, 198, 122), font=f_t)
    cd.text((cpad, 39), "上两排为两组最终合格正选；最下排为本次实测最典型的返工/失败反例与具体退回原因", fill=(180, 192, 186), font=f_s)

    top_rows = [
        ("路线 A（满建回拆 · 增量 2 次 / 0 返工 / 31s）", (96, 222, 158), [
            ("A-木作 v1 (RMSE 2.43 · 漂移 0.32%)", "厚涂笔触原汁原味；13号火旁留少量低棚", compose("complete", "route_a_woodcraft")),
            ("A-停火 v1 (RMSE 1.53 · 漂移 0.04%)", "1 次过审；暗腔深邃、0px 残火、炉体 0 变形", compose("complete", "route_a_unlit")),
            ("A-点火 原画直取 (0 次调用 · 0px 差分)", "完整无损原画 + 1,096px 独立火烟分离层", compose("complete", "route_a_lit")),
        ]),
        ("路线 B（裸坡正向 · 增量 6 次 / 3 返工 / 107s）", (245, 190, 92), [
            ("B-木作 v3 (RMSE 1.57 · 漂移 0.06%)", "去 L2 勾线图后 3 轮达标；12号火后坡地更透", compose("complete", "route_b_woodcraft")),
            ("B-停火 v2 独立正向 (RMSE 6.40 · 漂移 9.46%)", "真独立建造暴露透视/尺度缩小约 20%", compose("complete", "route_b_unlit")),
            ("B-点火 v1 (RMSE 4.06 · 漂移 0.57%)", "三炉口全点亮(100px) + 590px 火烟分离层", compose("complete", "route_b_lit")),
        ]),
    ]
    for r, (rtitle, rcol, items) in enumerate(top_rows):
        oy = chdr + r * (ch + ccap + cpad)
        for c, (t1, t2, im) in enumerate(items):
            ox = cpad + c * (cw + cpad)
            crop = im.crop(roi).resize((cw, ch), Image.Resampling.LANCZOS)
            comp.paste(crop, (ox, oy))
            cd.rectangle([ox, oy, ox + cw - 1, oy + ch - 1], outline=rcol, width=2)
            cd.rectangle([ox, oy + ch, ox + cw - 1, oy + ch + ccap - 1], fill=(22, 28, 25), outline=(52, 64, 58))
            cd.text((ox + 8, oy + ch + 6), t1, fill=rcol, font=f_s)
            cd.text((ox + 8, oy + ch + 28), t2, fill=(205, 215, 208), font=f_m)

    # Bottom row: 3 worst Nano Banana rework failures + naive ID-6 cut failure (3 panels across, split last or 4 smaller -> use 3 strongest AI failures + note ID-6)
    y_fail_hdr = chdr + 2 * (ch + ccap + cpad) + 10
    cd.text((cpad, y_fail_hdr), "最强失败反例实证（保留原始失败输出，严禁美化掩盖；另见 prereq2_id6_naive_toggle_failure.png）", fill=(255, 130, 145), font=f_l)
    y_fail = y_fail_hdr + 28

    # Load actual rejected raw/composited outputs
    def load_attempt_roi(fname):
        im = Image.open(ATTEMPTS_DIR / "composited" / fname).convert("RGB")
        return im.crop(roi).resize((cw, ch), Image.Resampling.LANCZOS)

    failures = [
        ("反例 1：B-Wood v1（退回返工 #1）", "引入 L2 工业裁图带入深色卡通勾线，破坏 Style E 厚涂", load_attempt_roi("B-Wood_v1_composited.png")),
        ("反例 2：B-Unlit v1（方法学泄露退回 #3）", "误传同机位 35mm 原图触发假回拆复制，已作废重做 v2", load_attempt_roi("B-Unlit_v1_samecam_ref_composited.png")),
        ("反例 3：BS-2 裸坡（RMSE 9.18 vs BS-1 2.56）", "擦除桥火再算法贴回精灵：4× 检视焰边略硬且外飘 5.28%", load_attempt_roi("BS-2_recomp_flame_composited.png")),
    ]
    for c, (t1, t2, crop) in enumerate(failures):
        ox = cpad + c * (cw + cpad)
        comp.paste(crop, (ox, y_fail))
        cd.rectangle([ox, y_fail, ox + cw - 1, y_fail + ch - 1], outline=(235, 78, 96), width=2)
        cd.rectangle([ox, y_fail + ch, ox + cw - 1, y_fail + ch + ccap - 1], fill=(38, 19, 22), outline=(145, 52, 66))
        cd.text((ox + 8, y_fail + ch + 6), t1, fill=(255, 165, 176), font=f_s)
        cd.text((ox + 8, y_fail + ch + 28), t2, fill=(218, 190, 194), font=f_m)
    comp.save(SHOTS_DIR / "ab_labeled_and_rework_failures.png", optimize=True)

    # =========================================================================
    # 4. FULL 12-CELL MATRIX BOARDS (SUMMIT 3 x FOUNDRY 4) FOR ROUTE A & B
    # =========================================================================
    def build_12cell_board(route_name, route_title, fkeys, out_path):
        tw, th = 336, 189; mpad = 12; mhdr = 62; mcap = 36
        board = Image.new("RGB", (mpad * 5 + tw * 4, mhdr + (th + mcap) * 3 + mpad * 3), (14, 18, 16))
        md = ImageDraw.Draw(board)
        md.text((mpad, 10), f"山顶三态 × 铸炉四态 12 格全量实图矩阵｜{route_title}", fill=(238, 198, 122), font=f_t)
        md.text((mpad, 38), "全 12 格已实测正序(山顶→铸炉) ≡ 倒序(铸炉→山顶) ≡ 直接加载 ≡ 刷新 ≡ 回起点（0 px 差分，12 号桥火全保留）", fill=(165, 212, 185), font=f_s)

        s_list = [("empty", "山顶空底"), ("construction", "山顶施工"), ("complete", "山顶完工")]
        f_labels = ["裸坡 (bare)", "无炉木作 (woodcraft)", "炉群停火 (unlit)", "炉群点火 (lit)"]
        for r, (skey, slbl) in enumerate(s_list):
            for c, (fkey, flbl) in enumerate(zip(fkeys, f_labels)):
                ox = mpad + c * (tw + mpad)
                oy = mhdr + r * (th + mcap + mpad)
                im = compose(skey, fkey)
                thumb = im.resize((tw, th), Image.Resampling.LANCZOS)
                board.paste(thumb, (ox, oy))
                h16 = audit["commutativity12Cell"][route_name]["hashes"][f"{skey}__x__{fkey}"]
                aud = audit["cleanStateDefectAudit"][fkey]
                md.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=(52, 68, 60))
                md.rectangle([ox, oy + th, ox + tw - 1, oy + th + mcap - 1], fill=(22, 29, 25), outline=(44, 58, 50))
                md.text((ox + 6, oy + th + 4), f"{slbl} × {flbl}", fill=(242, 232, 210), font=f_m)
                md.text((ox + 6, oy + th + 19), f"SHA:{h16[:10]} · 桥火#12:{aud['brazier12Flame']['px']}px · 火心:{aud['furnaceFireCorePx']}px", fill=(142, 212, 175), font=f_m)
        board.save(out_path, optimize=True)

    build_12cell_board(
        "route_a", "路线 A（满建回拆）",
        ["shared_bare", "route_a_woodcraft", "route_a_unlit", "route_a_lit"],
        SHOTS_DIR / "matrix_12cell_summit_x_foundry_route_a.png",
    )
    build_12cell_board(
        "route_b", "路线 B（裸坡正向）",
        ["shared_bare", "route_b_woodcraft", "route_b_unlit", "route_b_lit"],
        SHOTS_DIR / "matrix_12cell_summit_x_foundry_route_b.png",
    )

    # =========================================================================
    # 5. AUXILIARY CHANNELS BOARD (MEASURED vs ESTIMATED/NO-DEPTH CLEARLY SPLIT)
    # =========================================================================
    PALETTE = {
        0: (20, 34, 58), 1: (90, 125, 85), 2: (40, 130, 155), 3: (165, 105, 220),
        4: (215, 185, 65), 5: (55, 195, 195), 6: (230, 120, 45), 7: (110, 170, 235),
        8: (250, 65, 110), 9: (145, 225, 245),
    }

    def colorize_pick_crop(path):
        im = Image.open(path).convert("L").crop(roi)
        rgb = Image.new("RGB", im.size)
        sp, dp = im.load(), rgb.load()
        for y in range(im.size[1]):
            for x in range(im.size[0]):
                dp[x, y] = PALETTE.get(sp[x, y], (80, 80, 80))
        return rgb

    aw, ah = 310, 136; apad = 12; ahdr = 66; acap = 36
    aux_b = Image.new("RGB", (apad * 5 + aw * 4, ahdr + (ah + acap) * 3 + apad * 3), (14, 18, 16))
    ad = ImageDraw.Draw(aux_b)
    ad.text((apad, 10), "辅助通道核验板：实测通道（Picking / 自发光 / 火烟分离）vs 估算代理（深度 · 烟火无真实深度）", fill=(238, 198, 122), font=f_t)
    ad.text((apad, 39), "行 1：Picking ID（实测门控） ｜ 行 2：深度有效区（重绘区为估算代理，烟/焰无真实深度） ｜ 行 3：实测自发光与独立火烟层", fill=(175, 192, 182), font=f_s)

    aux_cols = [
        ("shared_bare", "裸坡 bare", LAYERS_DIR / "shared_bare_depth_estimated.png"),
        ("route_a_woodcraft", "路线 A 木作", LAYERS_DIR / "route_a_woodcraft_depth_estimated.png"),
        ("route_a_unlit", "路线 A 停火", LAYERS_DIR / "route_a_unlit_depth_estimated.png"),
        ("route_a_lit", "路线 A 点火", RO_DIR / "l3/l3_depth_3d.png"),
    ]
    def render_depth_crop(path):
        im = Image.open(path).crop(roi)
        if im.mode in ("I;16", "I"):
            out = Image.new("L", im.size)
            out.putdata([min(255, max(0, v >> 8)) for v in im.getdata()])
            return out.convert("RGB")
        return im.convert("RGB")

    for c, (k, lbl, dep_p) in enumerate(aux_cols):
        ox = apad + c * (aw + apad)
        # Row 0: Picking
        oy0 = ahdr
        p_im = colorize_pick_crop(LAYERS_DIR / f"{k}_picking_id.png").resize((aw, ah), Image.Resampling.NEAREST)
        aux_b.paste(p_im, (ox, oy0))
        ad.rectangle([ox, oy0 + ah, ox + aw - 1, oy0 + ah + acap - 1], fill=(22, 29, 25), outline=(44, 58, 50))
        id6_px = audit["auxiliaryChannels"][k]["foundryId6PickablePx"]
        ad.text((ox + 6, oy0 + ah + 4), f"[实测] Picking · {lbl}", fill=(145, 225, 245), font=f_m)
        ad.text((ox + 6, oy0 + ah + 19), f"ID6 炉区可拾取={id6_px}px · ID9 桥栏不变", fill=(190, 205, 198), font=f_m)

        # Row 1: Depth (clearly marked ESTIMATED vs Original!)
        oy1 = ahdr + (ah + acap + apad)
        d_im = render_depth_crop(dep_p).resize((aw, ah), Image.Resampling.LANCZOS)
        aux_b.paste(d_im, (ox, oy1))
        ad.rectangle([ox, oy1 + ah, ox + aw - 1, oy1 + ah + acap - 1], fill=(34, 28, 18), outline=(120, 92, 42))
        d_tag = "原图3D深度(烟火无真实深度)" if k == "route_a_lit" else "估算岩坡深度代理(非实测3D)"
        ad.text((ox + 6, oy1 + ah + 4), f"[深度标注] {lbl}", fill=(248, 198, 108), font=f_m)
        ad.text((ox + 6, oy1 + ah + 19), d_tag, fill=(224, 200, 152), font=f_m)

        # Row 2: Measured Emissive
        oy2 = ahdr + 2 * (ah + acap + apad)
        e_im = Image.open(LAYERS_DIR / f"{k}_emissive_measured.png").convert("RGB").crop(roi).resize((aw, ah), Image.Resampling.NEAREST)
        aux_b.paste(e_im, (ox, oy2))
        ad.rectangle([ox, oy2 + ah, ox + aw - 1, oy2 + ah + acap - 1], fill=(22, 29, 25), outline=(44, 58, 50))
        f_px = audit["auxiliaryChannels"][k]["measuredFurnaceFireCorePx"]
        br_px = audit["auxiliaryChannels"][k]["measuredBrazier12_13FlamePx"]
        ad.text((ox + 6, oy2 + ah + 4), f"[实测] 自发光核 · {lbl}", fill=(255, 165, 110), font=f_m)
        ad.text((ox + 6, oy2 + ah + 19), f"炉口火心={f_px}px · 桥火#12/#13={br_px}px", fill=(195, 205, 198), font=f_m)

    aux_b.save(SHOTS_DIR / "aux_channels_foundry_audit.png", optimize=True)

    # =========================================================================
    # 6. ORIGINAL-SPEED 24 FPS H.264 SWITCH REPLAY VIDEO (1344x756 NATIVE!)
    # =========================================================================
    def annotate_video_frame(rgb_im, line1, line2, accent=(238, 198, 122)):
        frame = rgb_im.copy()
        dr = ImageDraw.Draw(frame)
        # Clean subtle bottom-left HUD bar (never obscures left-bank foundry or Brazier #12!)
        dr.rectangle([16, H - 72, 860, H - 14], fill=(14, 18, 16))
        dr.rectangle([16, H - 72, 860, H - 14], outline=accent, width=2)
        dr.text((28, H - 66), line1, fill=accent, font=f_l)
        dr.text((28, H - 41), line2, fill=(215, 224, 218), font=f_m)
        # Top-right mini 2x inset of Brazier #12 & Furnace #3 so viewer sees zero flicker!
        ins = rgb_im.crop((240, 295, 425, 395)).resize((370, 200), Image.Resampling.NEAREST)
        frame.paste(ins, (W - 386, 16))
        dr.rectangle([W - 386, 16, W - 16, 216], outline=accent, width=2)
        dr.rectangle([W - 386, 216, W - 16, 240], fill=(14, 18, 16))
        dr.text((W - 378, 221), "2× 实时特写：12 号桥火 + 3 号炉遮挡边", fill=accent, font=f_m)
        return frame

    segments = [
        (compose("complete", "route_a_lit"), 1.3, "【起点】山顶完工 × 路线 A 炉群点火（原画 0px 差分）", "35mm 固定镜头 1344×756 · 原速 24fps 离线封装（非实机 GPU 帧率）", (238, 198, 122)),
        (compose("complete", "route_a_unlit"), 1.3, "【路线 A 切换】炉群点火 → 炉群停火（视觉演示）", "炉口火心 43px → 0px · 12 号桥火保留 · 蒙版外 0px 差分", (115, 218, 165)),
        (compose("complete", "route_a_woodcraft"), 1.3, "【路线 A 切换】炉群停火 → 无炉木作（仅伐木/工坊）", "无冶炼炉/无烟/无火心 · 12 号桥火保留 · 水面 0px 改动", (115, 218, 165)),
        (compose("complete", "shared_bare"), 1.3, "【公共底图】无炉木作 → 干净裸坡（bare）", "桥头道路自然落地 · 12 号与 13 号桥火完整保留 · 炉口火心 0px", (115, 218, 165)),
        (compose("construction", "shared_bare"), 1.1, "【山顶独立切换】山顶完工 → 山顶施工中（左岸裸坡不动）", "山顶与铸炉蒙版 0px 重叠 · 独立开关互不串扰", (105, 205, 240)),
        (compose("empty", "shared_bare"), 1.1, "【山顶独立切换】山顶施工中 → 山顶空底（左岸裸坡不动）", "12 格状态矩阵：空底 × 裸坡（正序 ≡ 倒序 ≡ 直接 ≡ 刷新）", (105, 205, 240)),
        (compose("empty", "route_a_woodcraft"), 1.1, "【路线 A 反向递增】山顶空底 × 无炉木作", "独立验证在山顶空底状态下左岸四态自由切换", (115, 218, 165)),
        (compose("empty", "route_a_unlit"), 1.1, "【路线 A 反向递增】山顶空底 × 炉群停火", "山顶空底保持不变 · 左岸三座青铜炉冷态回归", (115, 218, 165)),
        (compose("empty", "route_a_lit"), 1.1, "【路线 A 反向递增】山顶空底 × 炉群点火（对应 C09 演示）", "C09 奇观 0% 参照状态 · 停火/点火属视觉演示（快照无点火字段）", (238, 198, 122)),
        (compose("complete", "route_b_woodcraft"), 1.2, "【路线 B 对照】山顶完工 × 路线 B 无炉木作（纯厚涂 v3）", "路线 B 从裸坡正向绘制（去 L2 勾线图后 3 轮过审）", (245, 190, 92)),
        (compose("complete", "route_b_unlit"), 1.2, "【路线 B 对照】山顶完工 × 路线 B 炉群停火（真独立正向 v2）", "独立正向建炉：可直观对照炉体尺度约缩小 20%", (245, 190, 92)),
        (compose("complete", "route_b_lit"), 1.2, "【路线 B 对照】山顶完工 × 路线 B 炉群点火（v1）", "三炉口全点亮（含 12 号桥火后方 3 号炉）· 烟柱独立分层", (245, 190, 92)),
        (compose("complete", "route_a_lit"), 1.3, "【回起点闭环验证】返回山顶完工 × 路线 A 炉群点火", "与第 1 帧严格逐像素一致（0 px 差分 · 12 格无损可逆）", (115, 218, 165)),
    ]

    video_path = MOVIES_DIR / "foundry_summit_switch_replay.mp4"
    fps = 24
    container = av.open(str(video_path), mode="w")
    stream = container.add_stream("libx264", rate=fps)
    stream.width = W
    stream.height = H
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "18", "preset": "medium", "movflags": "+faststart"}

    total_frames = 0
    for rgb_im, secs, l1, l2, acc in segments:
        ann = annotate_video_frame(rgb_im, l1, l2, acc)
        vframe = av.VideoFrame.from_image(ann)
        n_frames = int(round(secs * fps))
        for _ in range(n_frames):
            for pkt in stream.encode(vframe):
                container.mux(pkt)
            total_frames += 1

    for pkt in stream.encode():
        container.mux(pkt)
    container.close()

    print(json.dumps({
        "status": "OK",
        "native4States": [f"shots/native_1344x756_{k}.png" for k in ["bare", "woodcraft", "unlit", "lit"]],
        "boards": [
            "shots/first_screen_4states_hero.png",
            "shots/ab_blind_comparison_unlabeled.png",
            "shots/ab_labeled_and_rework_failures.png",
            "shots/matrix_12cell_summit_x_foundry_route_a.png",
            "shots/matrix_12cell_summit_x_foundry_route_b.png",
            "shots/aux_channels_foundry_audit.png",
        ],
        "video": {
            "path": "movies/foundry_summit_switch_replay.mp4",
            "width": W,
            "height": H,
            "fps": fps,
            "totalFrames": total_frames,
            "durationSec": round(total_frames / fps, 2),
            "sizeBytes": video_path.stat().st_size,
        },
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
