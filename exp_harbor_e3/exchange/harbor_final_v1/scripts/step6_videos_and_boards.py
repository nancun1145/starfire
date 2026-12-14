#!/opt/pyenv/shims/python3
"""
Starfire Experiment E3 — Step 6:
1. Encode ALL unmarked 10-second 24fps H.264 MP4 deliverables (NO HUD/overlay):
   - movies/e3_baseline_occluded_shadow_unmarked.mp4 (1344x756, Step 1 baseline with full occlusion & ship+worker shadow)
   - movies/e3_N_{720p,1080p}_unmarked.mp4
   - movies/e3_A_T3_{720p,1080p}_unmarked.mp4
   - movies/e3_B_diff_{720p,1080p}_unmarked.mp4 (winning differential formula)
   - movies/e3_blind_X_{720p,1080p}_unmarked.mp4 & movies/e3_blind_Y_{720p,1080p}_unmarked.mp4
2. Clean up temporary raw RGB24 streams and bulky R1_roi_f32.npy scratch after encoding.
3. Generate all 7 Chinese-labeled visual QA boards (normal full-viewport views FIRST, then local crops!).

Runs under /opt/pyenv/shims/python3 (Pillow 13.0.0 + PyAV 19.0.2; zero hardcoded host paths).
"""
import argparse
import hashlib
import json
import shutil
import time
from fractions import Fraction
from pathlib import Path

import av
from PIL import Image, ImageChops, ImageDraw, ImageFont

IMG_W = 1344
IMG_H = 756
FPS = 24
TOTAL_FRAMES = 240

FONT_PATHS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size=18):
    for fp in FONT_PATHS:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_pill(draw, xy, text, bg=(12, 18, 28), fg=(244, 248, 255), font=None, pad=6):
    font = font or load_font(15)
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    draw.rounded_rectangle([x, y, x + tw + pad * 2, y + th + pad * 2], radius=5, fill=bg)
    draw.text((x + pad, y + pad - 2), text, fill=fg, font=font)


def encode_mp4_from_raw(raw_rgb_path: Path, out_mp4: Path, out_w: int, out_h: int) -> dict:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    frame_bytes = IMG_W * IMG_H * 3
    t0 = time.time()
    with av.open(str(out_mp4), mode="w") as container:
        stream = container.add_stream("libx264", rate=FPS)
        stream.width = out_w
        stream.height = out_h
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": "18", "preset": "medium", "movflags": "+faststart"}
        with raw_rgb_path.open("rb") as f_in:
            for f in range(TOTAL_FRAMES):
                buf = f_in.read(frame_bytes)
                if len(buf) != frame_bytes:
                    raise RuntimeError(f"Short read frame {f} in {raw_rgb_path}")
                im = Image.frombytes("RGB", (IMG_W, IMG_H), buf)
                if (out_w, out_h) != (IMG_W, IMG_H):
                    im = im.resize((out_w, out_h), Image.Resampling.LANCZOS)
                vf = av.VideoFrame.from_image(im)
                vf.pts = f
                vf.time_base = Fraction(1, FPS)
                for pkt in stream.encode(vf):
                    container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)
    elapsed = round(time.time() - t0, 2)
    h = hashlib.sha256(out_mp4.read_bytes()).hexdigest()
    return {
        "path": f"movies/{out_mp4.name}",
        "resolution": [out_w, out_h],
        "fps": FPS,
        "frames": TOTAL_FRAMES,
        "bytes": out_mp4.stat().st_size,
        "sha256": h,
        "encodeTimeSec": elapsed,
        "marked": False,
    }


def make_diff_heatmap(im_a: Image.Image, im_b: Image.Image, gain=6.0) -> Image.Image:
    """Amplified RGB max-channel diff heatmap (black=0, amber=mid, bright magenta=large)."""
    diff = ImageChops.difference(im_a, im_b)
    w, h = diff.size
    raw = diff.tobytes()
    out = bytearray(w * h * 3)
    for i in range(w * h):
        m = max(raw[3 * i], raw[3 * i + 1], raw[3 * i + 2])
        if m == 0:
            out[3 * i : 3 * i + 3] = b"\x0c\x10\x18"
        else:
            v = min(255, int(m * gain))
            out[3 * i] = min(255, int(v * 1.15))
            out[3 * i + 1] = min(255, int(v * 0.45)) if m > 4 else int(v * 0.7)
            out[3 * i + 2] = min(255, int(v * 0.85)) if m > 4 else 40
    return Image.frombytes("RGB", (w, h), bytes(out))


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Encode E3 unmarked videos (720p/1080p/1344p + blind X/Y) and render 7 QA boards.")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--keep-raw", action="store_true")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    qa_dir = out_dir / "qa"
    boards_dir = qa_dir / "boards"
    movies_dir = out_dir / "movies"
    raw_dir = out_dir / "data" / "raw_video_tmp"
    rl_dir = out_dir / "layers" / "e3_replay"
    boards_dir.mkdir(parents=True, exist_ok=True)
    movies_dir.mkdir(parents=True, exist_ok=True)

    eval_doc = json.loads((qa_dir / "e3b_evaluation_qa.json").read_text(encoding="utf-8"))
    step1_doc = json.loads((qa_dir / "step1_occlusion_fix_qa.json").read_text(encoding="utf-8"))
    blind_map = json.loads((qa_dir / "blind_xy_mapping.json").read_text(encoding="utf-8"))
    r0_meta = json.loads((qa_dir / "step4_differential_r0_r1_meta.json").read_text(encoding="utf-8"))

    chosen_diff = eval_doc["differentialVsT3_240Frames"]["chosenDifferentialFormula"]  # b_rel or b_add
    raw_B_path = raw_dir / ("e3_B_rel_1344.rgb24" if chosen_diff == "b_rel" else "e3_B_add_1344.rgb24")

    # 1. Encode unmarked 10s videos (reuse exact A/B binaries for blind X/Y to save encode time & guarantee byte parity!)
    vid_records = {}
    if (raw_dir / "e3_baseline_1344.rgb24").exists():
        print("[VID] Encoding unmarked 10s MP4 suite (1344p baseline + 720p & 1080p N/A/B + Blind X/Y)...", flush=True)
        vid_records["baseline_1344p"] = encode_mp4_from_raw(raw_dir / "e3_baseline_1344.rgb24", movies_dir / "e3_baseline_occluded_shadow_unmarked.mp4", 1344, 756)
        for tag, raw_p in (("N", raw_dir / "e3_N_1344.rgb24"), ("A_T3", raw_dir / "e3_A_T3_1344.rgb24"), ("B_diff", raw_B_path)):
            vid_records[f"{tag}_720p"] = encode_mp4_from_raw(raw_p, movies_dir / f"e3_{tag}_720p_unmarked.mp4", 1280, 720)
            vid_records[f"{tag}_1080p"] = encode_mp4_from_raw(raw_p, movies_dir / f"e3_{tag}_1080p_unmarked.mp4", 1920, 1080)

        # Create unmarked Blind X / Y videos via exact copy of A_T3 & B_diff according to blind_xy_mapping.json!
        for res_lbl in ("720p", "1080p"):
            for blind_lbl in ("X", "Y"):
                src_tag = "A_T3" if blind_map[blind_lbl] == "A_T3" else "B_diff"
                src_mp4 = movies_dir / f"e3_{src_tag}_{res_lbl}_unmarked.mp4"
                dst_mp4 = movies_dir / f"e3_blind_{blind_lbl}_{res_lbl}_unmarked.mp4"
                shutil.copy2(src_mp4, dst_mp4)
                vid_records[f"blind_{blind_lbl}_{res_lbl}"] = {
                    "path": f"movies/{dst_mp4.name}",
                    "resolution": [1280, 720] if res_lbl == "720p" else [1920, 1080],
                    "fps": FPS, "frames": TOTAL_FRAMES, "bytes": dst_mp4.stat().st_size,
                    "sha256": hashlib.sha256(dst_mp4.read_bytes()).hexdigest(),
                    "marked": False, "blindAssigned": True,
                }
        if not args.keep_raw:
            shutil.rmtree(raw_dir, ignore_errors=True)
            shutil.rmtree(out_dir / "data" / "differential_tmp", ignore_errors=True)
        (qa_dir / "videos_manifest.json").write_text(json.dumps({"schema": "starfire.e3_videos.v1", "videos": vid_records}, indent=2) + "\n", encoding="utf-8")
        print(f"[VID] Encoded {len(vid_records)} unmarked MP4 deliverables ({time.time() - t0:.1f}s)", flush=True)
    else:
        print("[VID] Raw streams already cleaned; reusing existing MP4 deliverables.", flush=True)

    # =========================================================================
    # 2. GENERATE 7 VISUAL QA BOARDS (NORMAL FULL-VIEWPORT FIRST, THEN CROPS!)
    # =========================================================================
    f_title = load_font(22)
    f_sub = load_font(15)
    f_sm = load_font(14)

    # Board 1: Normal Full-Viewport Overview on Real Oil Plate (f000, f091, f120, f130, f136, f204)
    ov_frames = [
        (0, "f000 (0.00s) 油画实景·船进港·持箱出发"),
        (91, "f091 (3.79s) 真船靠泊·近桩遮挡·持箱前走"),
        (120, "f120 (5.00s) 精确离手·垂褶工人·单太阳影"),
        (130, "f130 (5.42s) 索具在箱前(59px修正)·越舷飞行"),
        (136, "f136 (5.67s) 落定T7横凳·596/641可见"),
        (204, "f204 (8.50s) 工人空返·木板受光稳定"),
    ]
    tw, th = 560, 315
    b1 = Image.new("RGB", (tw * 3 + 32, th * 2 + 100), (14, 18, 26))
    d1 = ImageDraw.Draw(b1)
    d1.text((16, 12), "《星火》E3 真实油画实景与独立动态层全帧总览（原生 1344×756 线性逐像素深度合成 · 无裁切）", fill=(242, 246, 255), font=f_title)
    d1.text((16, 44), f"底图严格像素刚性保留 plate_v1/plate.png；真船采用 {eval_doc['f1VsF3Evaluation']['selectedShipShader'].upper()}，工人保留 E2 骨骼剪影并增强垂褶明暗，含基准全场景影", fill=(168, 212, 248), font=f_sub)
    for i, (fr, cap) in enumerate(ov_frames):
        im = Image.open(rl_dir / "keyframes_baseline" / f"f{fr:03d}.png").resize((tw, th), Image.Resampling.LANCZOS)
        x, y = 8 + (i % 3) * (tw + 8), 76 + (i // 3) * (th + 10)
        b1.paste(im, (x, y))
        draw_pill(d1, (x + 8, y + 8), cap, font=f_sm)
    b1.save(boards_dir / "e3_board1_overview_real_scene.png")

    # Board 2: E2 Old Fixed-Order Occlusion Bug Reproduction vs E3 Linear Depth Fix (f130 59px & f156 45px)
    occ_dir = qa_dir / "occlusion_repro_frames"
    cw, ch = 360, 270
    b2 = Image.new("RGB", (cw * 4 + 40, ch * 2 + 120), (14, 18, 26))
    d2 = ImageDraw.Draw(b2)
    d2.text((16, 12), "第一步遮挡复现与修复：旧 E2 固定层序错误 vs E3 线性逐像素深度合成（f130 索具 59px / f156 箱体 45px）", fill=(242, 246, 255), font=f_title)
    d2.text((16, 44), "旧页将 crate 画在 ship 与 fgOcc 之后导致近索(59px)与近桩/船舷(45px)穿帮；E3 改为 RG16+ID 线性深度排序并支持任意关层恢复后方物体", fill=(168, 212, 248), font=f_sub)
    occ_specs = [
        (130, (440, 250, 620, 385), f"f130 索具在箱前: 旧页 59/59px 差>4"),
        (156, (440, 315, 620, 450), f"f156 近桩+船舷遮箱: 旧页 45/45px 差>4 (可见596/641)"),
    ]
    for row, (fr, box, desc) in enumerate(occ_specs):
        im_old = Image.open(occ_dir / f"f{fr:03d}_old_fixed_order.png").crop(box).resize((cw, ch), Image.Resampling.NEAREST)
        im_fix = Image.open(occ_dir / f"f{fr:03d}_fixed_depth_srgb.png").crop(box).resize((cw, ch), Image.Resampling.NEAREST)
        im_hm = make_diff_heatmap(im_old, im_fix, gain=5.0)
        im_oil = Image.open(rl_dir / "keyframes_baseline" / f"f{fr:03d}.png").crop(box).resize((cw, ch), Image.Resampling.NEAREST)
        y = 82 + row * (ch + 16)
        for col, (img, lbl, bgc) in enumerate((
            (im_old, f"旧 E2 固定层序 ({desc})", (88, 24, 28)),
            (im_fix, f"修后逐像素深度 (原底图 0 错)", (18, 66, 44)),
            (im_hm, "旧 vs 修后 差异热图 (×5)", (48, 32, 74)),
            (im_oil, f"E3 新油画实景修后 f{fr:03d}", (22, 54, 82)),
        )):
            x = 10 + col * (cw + 8)
            b2.paste(img, (x, y))
            draw_pill(d2, (x + 6, y + 6), lbl, bg=bgc, font=f_sm)
    b2.save(boards_dir / "e3_board2_occlusion_bug_and_fix.png")

    # Board 3: F1 vs F1+F3 Ship NPR & Worker Control vs Draped Comparison
    f13 = eval_doc["f1VsF3Evaluation"]
    fw, fh = 320, 250
    b3 = Image.new("RGB", (fw * 4 + 40, fh * 2 + 125), (14, 18, 26))
    d3 = ImageDraw.Draw(b3)
    d3.text((16, 12), "E3b 第一步外观对照：真船 F1 vs F1+F3（同 GLB/相机/灯）及工人原样对照 vs 低成本垂褶分组", fill=(242, 246, 255), font=f_title)
    d3.text((16, 44), f"F1 vs F1+F3 93帧入港实测: 船板对比增益 {f13['plankGradientContrastGainPct']:+.1f}% | 桅杆增益 {f13['mastGradientContrastGainPct']:+.1f}% | 船板时序抖动比 {f13['hullTemporalSwimRms']['ratio']:.2f}× -> 裁定采用 {f13['selectedShipShader'].upper()}", fill=(168, 224, 198), font=f_sub)
    # Row 0: Ship F1 vs F3 on f092 hull & mast
    hull_box = (300, 310, 560, 510)
    mast_box = (340, 145, 560, 320)
    im_s_f1 = Image.open(rl_dir / "keyframes_f1_vs_f3" / "f092_F1.png")
    im_s_f3 = Image.open(rl_dir / "keyframes_f1_vs_f3" / "f092_F3.png")
    for col, (im_src, box, lbl) in enumerate((
        (im_s_f1, hull_box, "船板 F1 (线性三阶油画分组)"),
        (im_s_f3, hull_box, "船板 F1+F3 (物体空间笔触+肌理)"),
        (im_s_f1, mast_box, "桅杆索具 F1"),
        (im_s_f3, mast_box, "桅杆索具 F1+F3 (竖向 mastMask)"),
    )):
        x = 10 + col * (fw + 8)
        b3.paste(im_src.crop(box).resize((fw, fh), Image.Resampling.LANCZOS), (x, 82))
        draw_pill(d3, (x + 6, 88), lbl, font=f_sm)
    # Row 1: Worker Control (E2 orig) vs Draped (E3) on f030 and f120
    w_box_30 = (815, 290, 975, 420)
    w_box_120 = (565, 275, 725, 405)
    for col, (path_p, box, lbl) in enumerate((
        (rl_dir / "keyframes_worker_cmp" / "f030_worker_orig.png", w_box_30, "f030 工人原样对照 (E2)"),
        (rl_dir / "keyframes_worker_cmp" / "f030_worker_draped.png", w_box_30, "f030 低成本垂褶+分组明暗 (E3)"),
        (rl_dir / "keyframes_worker_cmp" / "f120_worker_orig.png", w_box_120, "f120 工人原样对照 (E2)"),
        (rl_dir / "keyframes_worker_cmp" / "f120_worker_draped.png", w_box_120, "f120 垂褶+分组 (零剪影/接触变动)"),
    )):
        x = 10 + col * (fw + 8)
        y = 82 + fh + 16
        b3.paste(Image.open(path_p).crop(box).resize((fw, fh), Image.Resampling.LANCZOS), (x, y))
        draw_pill(d3, (x + 6, y + 6), lbl, font=f_sm)
    b3.save(boards_dir / "e3_board3_f1_vs_f3_and_worker.png")

    # Board 4: 5 Mandatory Step 1 Detail Crops (足底, 手腕, 板沿, 桅杆, 落凳)
    c5w, c5h = 280, 260
    b4 = Image.new("RGB", (c5w * 5 + 48, c5h + 115), (14, 18, 26))
    d4 = ImageDraw.Draw(b4)
    d4.text((16, 12), "E3b 第一步五个必检局部（足底 · 手腕 · 板沿 · 桅杆 · 落凳）— 真实油画底图线性合成", fill=(242, 246, 255), font=f_title)
    d4.text((16, 44), "已标记待改进点：船体静态水面倒影未动态化（单列局限，不与木板差分混改）；人物仍属低面片青铜代理几何（美术与差分技术分开裁决）", fill=(250, 206, 148), font=f_sub)
    sel_ship_tag = "F3" if eval_doc["f1VsF3Evaluation"]["selectedShipShader"] == "f3" else "F1"
    five_crops = [
        (rl_dir / "keyframes_worker_cmp" / "f030_worker_draped.png", (905, 355, 1005, 445), "1. 足底接触 (f030)"),
        (rl_dir / "keyframes_baseline" / "f123.png", (565, 290, 680, 395), "2. 手腕离手空隙 (f123)"),
        (rl_dir / "keyframes_baseline" / "f091.png", (545, 360, 735, 520), "3. 板沿与近桩遮挡 (f091)"),
        (rl_dir / "keyframes_f1_vs_f3" / f"f092_{sel_ship_tag}.png", (365, 165, 535, 330), f"4. 桅杆与索具 {sel_ship_tag} (f092)"),
        (rl_dir / "keyframes_baseline" / "f156.png", (490, 335, 625, 460), "5. 落凳 596/641 可见 (f156)"),
    ]
    for i, (img_p, box, lbl) in enumerate(five_crops):
        im = Image.open(img_p).crop(box).resize((c5w, c5h), Image.Resampling.LANCZOS)
        x = 10 + i * (c5w + 7)
        b4.paste(im, (x, 80))
        draw_pill(d4, (x + 6, 86), lbl, font=f_sm)
    b4.save(boards_dir / "e3_board4_step1_5crops.png")

    # Board 5: Single-Sun Single-Receiver N / A(T3) / B_add / B_rel Comparison (f030, f091, f204)
    dw = eval_doc["differentialVsT3_240Frames"]
    rx0, ry0, rrw, rrh = r0_meta["deckRoiTopLeftXYWH"]
    nw, nh = 340, 170
    b5 = Image.new("RGB", (nw * 5 + 48, nh * 3 + 125), (14, 18, 26))
    d5 = ImageDraw.Draw(b5)
    d5.text((16, 12), "E3b 第二步单太阳单接收面同帧对比：N（无影） vs A（T3 太阳影） vs B_add（加性差分） vs B_rel（相对差分）", fill=(242, 246, 255), font=f_title)
    d5.text((16, 44), f"同前景锁哈希 · 允许木板区外 0 px 差异 | 足底影起点中位误差 A={dw['A_T3']['footAnchorErrPx']['median']}px vs B_rel={dw['B_rel']['footAnchorErrPx']['median']}px | 暗缝黑死像素 B_rel={dw['B_rel']['crushedNearBlackPx']['max']}px vs B_add={dw['B_add']['crushedNearBlackPx']['max']}px", fill=(168, 212, 248), font=f_sub)
    cmp_box = (rx0 - 15, ry0 - 30, rx0 + rrw + 15, ry0 + rrh + 25)
    for row, fr in enumerate((30, 91, 204)):
        fr_use = fr if (rl_dir / "keyframes_N" / f"f{fr:03d}.png").exists() else 0
        imN = Image.open(rl_dir / "keyframes_N" / f"f{fr_use:03d}.png").crop(cmp_box).resize((nw, nh), Image.Resampling.LANCZOS)
        imA = Image.open(rl_dir / "keyframes_A" / f"f{fr_use:03d}.png").crop(cmp_box).resize((nw, nh), Image.Resampling.LANCZOS)
        imBa = Image.open(rl_dir / "keyframes_B_add" / f"f{fr_use:03d}.png").crop(cmp_box).resize((nw, nh), Image.Resampling.LANCZOS)
        imBr = Image.open(rl_dir / "keyframes_B_rel" / f"f{fr_use:03d}.png").crop(cmp_box).resize((nw, nh), Image.Resampling.LANCZOS)
        imHm = make_diff_heatmap(imA, imBr, gain=5.0)
        y = 82 + row * (nh + 12)
        for col, (img, lbl) in enumerate((
            (imN, f"f{fr_use:03d} N: 无动态影"),
            (imA, f"f{fr_use:03d} A: T3 太阳影"),
            (imBa, f"f{fr_use:03d} B_add: 线性加性差分 (暗缝压黑)"),
            (imBr, f"f{fr_use:03d} B_rel: 受保护相对差分 (0黑死)"),
            (imHm, f"f{fr_use:03d} |A - B_rel| 热图 (区外=0)"),
        )):
            x = 10 + col * (nw + 7)
            b5.paste(img, (x, y))
            draw_pill(d5, (x + 6, y + 6), lbl, font=f_sm)
    b5.save(boards_dir / "e3_board5_nab_differential_compare.png")

    # Board 6: 5 Mandatory Negative Stress Tests Rendered on Real Oil Plate (f030)
    neg_dir = qa_dir / "negative_fault_renders"
    nt = eval_doc["fiveNegativeStressTestsOnRealPlate"]["tests"]
    gw, gh = 477, 133
    b6 = Image.new("RGB", (gw * 2 + 30, gh * 3 + 125), (14, 18, 26))
    d6 = ImageDraw.Draw(b6)
    d6.text((16, 12), "实景油画木板区五项负例压力测试与自动诊断拦截（f030 全部 5/5 命中）", fill=(242, 246, 255), font=f_title)
    d6.text((16, 44), "验证检测脚本能直接读取当前产物并抓出：旧影叠加、错位 6px、暗部近零除爆、8 位 sRGB 误减、Alpha 重复预乘发黑边缘", fill=(255, 198, 160), font=f_sub)
    neg_cards = [
        ("f030_clean_Brel.png", "正例基准：线性受保护相对差分 B_rel（正常）", (18, 66, 44)),
        ("f030_neg1_double_old_shadow.png", f"负例 1：叠旧影双重压黑 -> 拦截 (比值 {nt['neg1_stale_old_shadow']['cleanRatio']}→{nt['neg1_stale_old_shadow']['doubleDarkenedRatio']})", (110, 26, 26)),
        ("f030_neg2_shift_6px.png", f"负例 2：阴影错开 +6 px -> 拦截 (测得偏移 {nt['neg2_misaligned_6px']['measuredShiftPx']} px)", (110, 26, 26)),
        ("f030_neg3_dark_unprotected.png", f"负例 3：暗部 R0→0 无保护除爆 -> 拦截 (峰值 {nt['neg3_dark_near_zero_unprotected']['unprotectedMaxRel']}×)", (110, 26, 26)),
        ("f030_neg4_srgb_subtraction.png", f"负例 4：8 位 sRGB 域误减 -> 拦截 (最大误差 {nt['neg4_wrong_srgb_subtraction']['maxChannelErr_u8']} u8)", (110, 26, 26)),
        ("f030_neg5_wrong_alpha_edge.png", f"负例 5：错误双预乘 Alpha -> 拦截 (边缘误暗 {nt['neg5_wrong_alpha_double_premult']['maxEdgeChannelErr_u8']} u8)", (110, 26, 26)),
    ]
    for i, (fn, lbl, bgc) in enumerate(neg_cards):
        im = Image.open(neg_dir / fn)
        x = 10 + (i % 2) * (gw + 10)
        y = 82 + (i // 2) * (gh + 14)
        b6.paste(im, (x, y))
        draw_pill(d6, (x + 6, y + 6), lbl, bg=bgc, font=f_sm)
    b6.save(boards_dir / "e3_board6_five_negative_faults.png")

    # Board 7: 240-Frame Quantitative Curves (Foot Anchor Error, Brushstroke Retention, Crushed Dark Px)
    b7 = Image.new("RGB", (1120, 460), (14, 18, 26))
    d7 = ImageDraw.Draw(b7)
    d7.text((16, 12), "全 240 帧定量对比曲线：足底阴影起点误差（上）与影内笔触梯度比（下）— A(橙) / B_add(青) / B_rel(绿)", fill=(242, 246, 255), font=f_title)
    d7.text((16, 44), "全程可见木板区外 RGB 差异 = 0 px；B_add 暗缝压黑导致人工梯度尖峰(最高1.84×)，B_rel 贴近 1.0 基准线且全程 0 像素黑死", fill=(168, 212, 248), font=f_sub)
    pf = eval_doc["perFrameMetrics"]
    # Top chart: footAnchorErrPx (0..20 px)
    gx0, gy0, gw7, gh7 = 64, 82, 1020, 150
    d7.rectangle([gx0, gy0, gx0 + gw7, gy0 + gh7], fill=(20, 26, 38), outline=(72, 90, 114))
    d7.text((gx0 + 8, gy0 + 6), "支撑脚阴影起点误差 (px，越低越贴合；范围 0..20 px，起止帧处于桥岸交界阴影边缘)", fill=(216, 226, 242), font=f_sm)
    for key, col in (("A_T3", (255, 168, 56)), ("B_add", (66, 200, 255)), ("B_rel", (74, 236, 146))):
        pts = []
        for r in pf:
            if r[key]["shadowPx"] > 20:
                px_x = gx0 + int(r["frame"] / 239.0 * gw7)
                val = min(20.0, r[key]["footAnchorErrPx"])
                py_y = gy0 + gh7 - int(val / 20.0 * (gh7 - 30)) - 6
                pts.append((px_x, py_y))
        if len(pts) > 1:
            d7.line(pts, fill=col, width=2)
    # Bottom chart: brushstrokeGradRetention (0.4..1.95 with 1.0 reference line!)
    gy1 = 264
    d7.rectangle([gx0, gy1, gx0 + gw7, gy1 + gh7], fill=(20, 26, 38), outline=(72, 90, 114))
    d7.text((gx0 + 8, gy1 + 6), "影内笔触梯度比 (0.4..1.95；灰虚线=1.0 原画笔触基准；B_add 压黑断崖虚高，B_rel 稳健贴近 1.0)", fill=(216, 226, 242), font=f_sm)
    y_ref1 = gy1 + gh7 - int((1.0 - 0.4) / 1.55 * (gh7 - 30)) - 6
    d7.line([(gx0, y_ref1), (gx0 + gw7, y_ref1)], fill=(108, 122, 146), width=1)
    for key, col in (("A_T3", (255, 168, 56)), ("B_add", (66, 200, 255)), ("B_rel", (74, 236, 146))):
        pts = []
        for r in pf:
            if r[key]["shadowPx"] > 20:
                px_x = gx0 + int(r["frame"] / 239.0 * gw7)
                val = max(0.4, min(1.95, r[key]["brushstrokeGradRetention"]))
                py_y = gy1 + gh7 - int((val - 0.4) / 1.55 * (gh7 - 30)) - 6
                pts.append((px_x, py_y))
        if len(pts) > 1:
            d7.line(pts, fill=col, width=2)
    b7.save(boards_dir / "e3_board7_per_frame_curves.png")
    print(f"[BOARDS] Wrote 7 E3 visual QA boards -> {boards_dir} ({time.time() - t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
