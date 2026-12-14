#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / build_e5_comparison_boards_and_videos.py
Runs under pyenv python3 (uses PIL + PyAV/libx264, zero numpy dependency!):
  python3 exp_harbor_e5/scripts/build_e5_comparison_boards_and_videos.py \
    --e3-dir /path/to/exp_harbor_e3 \
    --out-dir exp_harbor_e5 \
    --mode segments   # or --mode full10s

Builds:
  1. qa/boards/e5_board1_step1_silhouette_vs_e3.png   (E3 A_T3 vs E3 Clay vs E5 Clay vs E5 F1 on plate.png)
  2. qa/boards/e5_board2_3segments_A_T3_vs_e3.png     (Same-frame unmarked E3 A_T3 vs E5 A_T3 across 3 segments + milestones)
  3. qa/boards/e5_board3_failure_cases_and_layer_off.png (Failure #1 Bright Chalk, Failure #2 Stale Depth/Shadow, E2 Motion Audit, Layer-Off)
  4. movies/e5_3segments_unmarked_720p.mp4 & e5_vs_e3_3segments_compare_720p.mp4
  5. When --mode full10s (after 3-segment gate passes!):
       - movies/e5_A_T3_720p_unmarked.mp4   (1280x720, 24fps, 240f, unmarked — counterpart to E3 A_T3 720p)
       - movies/e5_A_T3_1080p_unmarked.mp4  (1920x1080, 24fps, 240f, unmarked — counterpart to E3 A_T3 1080p)
       - movies/e5_A_T3_native1344_unmarked.mp4 (1344x756 native 1:1 unscaled, 24fps, 240f)
       - movies/e5_vs_e3_A_T3_compare_1080p.mp4 (1920x1080 side-by-side + synced 2.5x worker tracking zoom)
"""
import argparse
import json
import time
from pathlib import Path

import av
from PIL import Image, ImageChops, ImageDraw, ImageFont

W, H = 1344, 756
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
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


def extract_e3_video_frames(mp4_path: Path, frame_indices: set) -> dict:
    """Decode exact frames from E3's official unmarked A_T3 MP4 (scaled cleanly to 1344x756 if needed)."""
    out = {}
    container = av.open(str(mp4_path))
    for i, frame in enumerate(container.decode(video=0)):
        if i in frame_indices:
            im = frame.to_image().convert("RGB")
            if im.size != (W, H):
                im = im.resize((W, H), Image.Resampling.LANCZOS)
            out[i] = im
        if len(out) == len(frame_indices):
            break
    container.close()
    return out


def get_e3_A_T3_frame(e3_dir: Path, f_idx: int, video_cache: dict) -> Image.Image:
    kf = e3_dir / f"layers/e3_replay/keyframes_A/f{f_idx:03d}.png"
    if kf.exists():
        return Image.open(kf).convert("RGB")
    return video_cache[f_idx]


def worker_crop(im: Image.Image, roi: list, box_w=160, box_h=160) -> Image.Image:
    """Centered crop around worker ROI (clamped to frame bounds)."""
    x0, y0, rw, rh = roi
    cx = x0 + rw // 2
    cy = y0 + rh // 2
    lx = max(0, min(W - box_w, cx - box_w // 2))
    ly = max(0, min(H - box_h, cy - box_h // 2))
    return im.crop((lx, ly, lx + box_w, ly + box_h))


def encode_mp4(frames_iter, out_path: Path, width: int, height: int, fps: int = 24, crf: int = 18):
    t0 = time.time()
    container = av.open(str(out_path), mode="w", options={"movflags": "faststart"})
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": "medium"}
    n = 0
    for pil_im in frames_iter:
        if pil_im.size != (width, height):
            pil_im = pil_im.resize((width, height), Image.Resampling.LANCZOS)
        vf = av.VideoFrame.from_image(pil_im).reformat(format="yuv420p")
        vf.pts = n
        for pkt in stream.encode(vf):
            container.mux(pkt)
        n += 1
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    return {"path": str(out_path), "width": width, "height": height, "frames": n, "fps": fps, "bytes": out_path.stat().st_size, "encode_s": round(time.time() - t0, 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["segments", "full10s"], default="segments")
    args = ap.parse_args()

    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()
    boards_dir = out_dir / "qa" / "boards"
    movies_dir = out_dir / "movies"
    boards_dir.mkdir(parents=True, exist_ok=True)
    movies_dir.mkdir(parents=True, exist_ok=True)

    f_t = load_font(22); f_s = load_font(13); f_m = load_font(12); f_xs = load_font(11)
    w_man = json.loads((out_dir / "data/worker_e5_f1_manifest.json").read_text())
    e5_qa = json.loads((out_dir / "data/comp_e5_f1_qa.json").read_text())
    stale_qa = json.loads((out_dir / "data/comp_e5_f1_fault_stale_ds_qa.json").read_text())
    fail_chalk_qa = json.loads((out_dir / "data/comp_e5_fail_chalk_qa.json").read_text())

    # Decode needed E3 A_T3 baseline frames (use 1080p MP4 downsampled to 1344x756 for non-keyframe frames)
    seg_frames = sorted(w_man["frames_rendered"])
    need_from_vid = {f for f in seg_frames if not (e3_dir / f"layers/e3_replay/keyframes_A/f{f:03d}.png").exists()}
    need_from_vid.add(118)
    e3_vid_cache = extract_e3_video_frames(e3_dir / "movies/e3_A_T3_1080p_unmarked.mp4", need_from_vid)

    # =========================================================================
    # BOARD 1: Step 1 Silhouette Proof (E3 A_T3 vs E3 Clay vs E5 Clay vs E5 F1)
    # =========================================================================
    b1_frames = [
        (30,  "段1·持箱行走 f030 (1.25s)"),
        (120, "段2·离手瞬间 f120 (5.00s)"),
        (156, "段3·转身空返 f156 (6.50s)"),
        (204, "段3·空返中段 f204 (8.50s)"),
    ]
    cw, ch = 310, 310
    pad = 12
    hdr = 68
    cap = 28
    b1 = Image.new("RGB", (pad * 5 + cw * 4, hdr + (ch + cap + pad) * 4 + pad), (14, 18, 16))
    d1 = ImageDraw.Draw(b1)
    d1.text((pad, 10), "E5 第一步剪影对照（叠在实际油画底图）：不放大(严格 1.740 m)、不增亮，用体块与模块化衣装重塑肩/胯/肘/膝/手", fill=(238, 198, 122), font=f_t)
    d1.text(
        (pad, 39),
        f"列 1: E3 A_T3 基准 (均亮 {e5_qa['e3_worker_mean_srgb_luma_ref']} / P90 {e5_qa['e3_worker_p90_srgb_luma_ref']})  |  列 2: E3 灰模剪影  |  列 3: E5 新体块灰模剪影 (去圆锥裙筒)  |  列 4: E5 角色 F1 油画着色 (均亮 {e5_qa['e5_worker_mean_srgb_luma']} / P90 {e5_qa['e5_worker_p90_srgb_luma']})",
        fill=(176, 194, 184),
        font=f_s,
    )
    cols_meta = [
        ("E3 A_T3 原人基准", lambda f: get_e3_A_T3_frame(e3_dir, f, e3_vid_cache), (230, 150, 120)),
        ("E3 原人纯灰模（查体块剪影）", lambda f: Image.open(out_dir / f"layers/comp_e3_clay/f{f:03d}.png").convert("RGB"), (180, 195, 205)),
        ("E5 新体块+模块化服饰灰模", lambda f: Image.open(out_dir / f"layers/comp_e5_clay/f{f:03d}.png").convert("RGB"), (140, 230, 195)),
        ("E5 角色 F1 最终油画着色", lambda f: Image.open(out_dir / f"layers/comp_e5_f1/f{f:03d}.png").convert("RGB"), (242, 206, 118)),
    ]
    for r_idx, (f_idx, row_lbl) in enumerate(b1_frames):
        roi = w_man["frames"][f"{f_idx:03d}"]["workerRoi"]
        for c_idx, (col_lbl, loader, col_c) in enumerate(cols_meta):
            im = loader(f_idx)
            cr = worker_crop(im, roi, 148, 148).resize((cw, ch), Image.Resampling.NEAREST)
            ox = pad + c_idx * (cw + pad)
            oy = hdr + r_idx * (ch + cap + pad)
            b1.paste(cr, (ox, oy))
            d1.rectangle([ox, oy, ox + cw - 1, oy + ch - 1], outline=col_c, width=2 if c_idx == 3 else 1)
            d1.rectangle([ox, oy + ch, ox + cw - 1, oy + ch + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
            d1.text((ox + 7, oy + ch + 6), f"{row_lbl} · {col_lbl}", fill=col_c, font=f_xs)
    b1.save(boards_dir / "e5_board1_step1_silhouette_vs_e3.png", optimize=True)

    # =========================================================================
    # BOARD 2: Same-Frame Unmarked Comparison (E3 A_T3 vs E5 A_T3 across 3 Segments + Milestones)
    # =========================================================================
    g120 = e5_qa["milestones"]["f120"]["hand_crate_3d_gap_mm"]
    g121 = e5_qa["milestones"]["f121"]["hand_crate_3d_gap_mm"]
    b2_frames = [
        (30,  "段1·持箱行走 f030 (1.25s)：肩布/袖口/手臂肌肉与手掌抓握"),
        (120, f"段2·f120 (5.00s) 解除约束：双掌离箱 +{g120['L']:.1f}mm（E3基准 +6.8mm），无穿模"),
        (121, f"段2·f121 (5.04s) 双手分离：3D 分离 +{g121['L']:.1f}/+{g121['R']:.1f}mm，手臂剪影清晰"),
        (130, "段2·f130 (5.42s) 索具挡箱：59px 船索具挡箱不变，607px 可见"),
        (136, "段2·f136 (5.67s) 落定 T7 横凳：596/641px 稳定留箱"),
        (156, "段3·空返 f156 (6.50s)：去白裙筒，肩/腰/胯/膝/凉鞋层次清晰"),
    ]
    fw, fh = 640, 360
    b2 = Image.new("RGB", (pad * 3 + fw * 2, hdr + (fh + cap + pad) * 3 + pad), (14, 18, 16))
    d2 = ImageDraw.Draw(b2)
    d2.text((pad, 10), "E5 vs E3 (A_T3 正式对照) 同帧实景全幅 + 2.5× 人物细节对照（全建油画底图、F1 船体、T3 太阳影与线性深度完全一致）", fill=(238, 198, 122), font=f_t)
    d2.text((pad, 39), "左半为 E3 A_T3 基准，右半为 E5 A_T3 候选；左上嵌窗为同步 2.5× 人物追踪放大（便于同屏直看全画融合与微距造型）", fill=(176, 194, 184), font=f_s)
    # Show 3 primary pairs (f030, f120, f156) full-width + 3 milestone strips (f121, f130, f136) in a second board!
    for r_idx, (f_idx, desc) in enumerate([b2_frames[0], b2_frames[1], b2_frames[5]]):
        roi = w_man["frames"][f"{f_idx:03d}"]["workerRoi"]
        im_e3 = get_e3_A_T3_frame(e3_dir, f_idx, e3_vid_cache)
        im_e5 = Image.open(out_dir / f"layers/comp_e5_f1/f{f_idx:03d}.png").convert("RGB")
        for c_idx, (im, tag, col_c) in enumerate(((im_e3, "E3 A_T3 基准", (230, 150, 120)), (im_e5, "E5 A_T3 候选", (120, 240, 165)))):
            tile = im.resize((fw, fh), Image.Resampling.LANCZOS)
            ins = worker_crop(im, roi, 110, 110).resize((190, 190), Image.Resampling.NEAREST)
            tile.paste(ins, (8, 8))
            td = ImageDraw.Draw(tile)
            td.rectangle([8, 8, 197, 197], outline=col_c, width=2)
            ox = pad + c_idx * (fw + pad)
            oy = hdr + r_idx * (fh + cap + pad)
            b2.paste(tile, (ox, oy))
            d2.rectangle([ox, oy, ox + fw - 1, oy + fh - 1], outline=col_c, width=2 if c_idx == 1 else 1)
            d2.rectangle([ox, oy + fh, ox + fw - 1, oy + fh + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
            d2.text((ox + 8, oy + fh + 6), f"[{tag}] {desc}", fill=col_c, font=f_xs)
    b2.save(boards_dir / "e5_board2_3segments_A_T3_vs_e3.png", optimize=True)

    # Milestone verification board (f120 / f121 / f130 / f136)
    mw, mh = 320, 320
    b2m = Image.new("RGB", (pad * 5 + mw * 4, hdr + mh + cap + pad * 2), (14, 18, 16))
    d2m = ImageDraw.Draw(b2m)
    d2m.text((pad, 10), "E5 关键约束与遮挡里程碑核验：f120 解除约束 / f121 双手分离 / f130 索具挡箱 / f136 落定横凳", fill=(238, 198, 122), font=f_t)
    d2m.text((pad, 39), "全部里程碑严格沿用 E2 轨迹与 E3 逐像素线性深度排序，新轮廓已重出人物深度、Alpha 与 T3 对应太阳影", fill=(176, 194, 184), font=f_s)
    m_specs = [
        (120, (555, 290, 715, 450), f"f120 解除约束：双掌离箱 +{g120['L']:.2f}mm，无穿模"),
        (121, (545, 285, 705, 445), f"f121 双手分离：3D +{g121['L']:.1f}/+{g121['R']:.1f}mm，R手0重叠"),
        (130, (485, 305, 645, 465), "f130 索具挡箱：59px 船索具挡箱 / 607px可见"),
        (136, (515, 310, 675, 470), "f136 起留箱横凳：596/641px 可见，近桩遮挡"),
    ]
    for i, (f_idx, box, lbl) in enumerate(m_specs):
        im_e5 = Image.open(out_dir / f"layers/comp_e5_f1/f{f_idx:03d}.png").convert("RGB")
        cr = im_e5.crop(box).resize((mw, mh), Image.Resampling.NEAREST)
        ox = pad + i * (mw + pad)
        oy = hdr
        b2m.paste(cr, (ox, oy))
        d2m.rectangle([ox, oy, ox + mw - 1, oy + mh - 1], outline=(110, 235, 165), width=2)
        d2m.rectangle([ox, oy + mh, ox + mw - 1, oy + mh + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        d2m.text((ox + 6, oy + mh + 6), lbl, fill=(235, 228, 212), font=f_xs)
    b2m.save(boards_dir / "e5_board2b_milestones_f120_121_130_136.png", optimize=True)

    # =========================================================================
    # BOARD 3: Failure Cases & Layer-Off Proof
    # =========================================================================
    fw3, fh3 = 640, 360
    cap3 = 48
    b3 = Image.new("RGB", (pad * 3 + fw3 * 2, hdr + (fh3 + cap3 + pad) * 2 + pad), (14, 18, 16))
    d3 = ImageDraw.Draw(b3)
    d3.text((pad, 10), "E5 必要失败例、上游动作问题诚实记录与独立关层洁净度核验", fill=(238, 198, 122), font=f_t)
    d3.text((pad, 39), "反例1: 沿用高反照平白塑料着色跳出原画  |  反例2: 换造型却不重出深度/投影导致剪影缺深与宽裙幽灵影  |  动作审计: E2 原动作负重/直臂问题不暗改  |  关层: 0 残影", fill=(176, 194, 184), font=f_s)

    # Panel 1: Failure #1 Bright Chalk (f030 + 3x zoom)
    im_fc = Image.open(out_dir / "layers/comp_e5_fail_chalk/f030.png").convert("RGB")
    p1 = im_fc.resize((fw3, fh3), Image.Resampling.LANCZOS)
    p1.paste(worker_crop(im_fc, w_man["frames"]["030"]["workerRoi"], 110, 110).resize((190, 190), Image.Resampling.NEAREST), (8, 8))
    ImageDraw.Draw(p1).rectangle([8, 8, 197, 197], outline=(255, 100, 90), width=2)

    # Panel 2: Failure #2 Stale E3 depth+shadow on E5 RGBA (f198 shows both uncovered silhouette AND wide stale E3 skirt shadow!)
    f_stale = 198 if "198" in stale_qa["frames"] else 120
    im_ok_s = Image.open(out_dir / f"layers/comp_e5_f1/f{f_stale:03d}.png").convert("RGB")
    im_st_s = Image.open(out_dir / f"layers/comp_e5_f1_fault_stale_ds/f{f_stale:03d}.png").convert("RGB")
    diff_vis = ImageChops.difference(im_ok_s, im_st_s).point(lambda v: min(255, v * 6))
    p2 = im_st_s.resize((fw3, fh3), Image.Resampling.LANCZOS)
    p2.paste(worker_crop(im_st_s, w_man["frames"][f"{f_stale:03d}"]["workerRoi"], 130, 130).resize((175, 175), Image.Resampling.NEAREST), (8, 8))
    p2.paste(worker_crop(diff_vis, w_man["frames"][f"{f_stale:03d}"]["workerRoi"], 130, 130).resize((175, 175), Image.Resampling.NEAREST), (190, 8))
    ImageDraw.Draw(p2).rectangle([8, 8, 182, 182], outline=(255, 100, 90), width=2)
    ImageDraw.Draw(p2).rectangle([190, 8, 364, 182], outline=(255, 80, 220), width=2)
    uncov_s = stale_qa["frames"][f"{f_stale:03d}"].get("stale_depth_uncovered_silhouette_px", 0)
    uncov_120 = stale_qa["frames"]["120"].get("stale_depth_uncovered_silhouette_px", 0)

    # Panel 3: Honest E2 Motion Audit (f118 downward heave + f121 IK straight-arm snap, unchanged!)
    im_118 = Image.open(out_dir / "layers/comp_e5_f1/f118.png").convert("RGB")
    im_121 = Image.open(out_dir / "layers/comp_e5_f1/f121.png").convert("RGB")
    p3 = Image.new("RGB", (fw3, fh3), (18, 22, 20))
    p3.paste(worker_crop(im_118, w_man["frames"]["118"]["workerRoi"], 160, 180).resize((310, 348), Image.Resampling.NEAREST), (6, 6))
    p3.paste(worker_crop(im_121, w_man["frames"]["121"]["workerRoi"], 160, 180).resize((310, 348), Image.Resampling.NEAREST), (324, 6))
    ImageDraw.Draw(p3).rectangle([6, 6, 315, 353], outline=(245, 190, 80), width=2)
    ImageDraw.Draw(p3).rectangle([324, 6, 633, 353], outline=(245, 190, 80), width=2)

    # Panel 4: Layer-Off Pure Plate Restoration (exact 0 diff!)
    plate_im = Image.open(e3_dir / "layers/e3_replay/static/plate.png").convert("RGB")
    p4 = plate_im.resize((fw3, fh3), Image.Resampling.LANCZOS)

    b3_tiles = [
        (p1, "失败例 #1 · 错误高反照平白着色（f030）", f"人物均值/P90 亮度飙升至 {fail_chalk_qa['e5_worker_mean_srgb_luma']} / {fail_chalk_qa['e5_worker_p90_srgb_luma']}（vs 桥板 {e5_qa['plate_deck_mean_srgb_luma']}），白布塑料感明显跳出原画", (255, 105, 95)),
        (p2, f"失败例 #2 · 复用旧 E3 深度与 T3 影（f{f_stale:03d}，右嵌 6× 误差图）", f"f{f_stale:03d} 有 {uncov_s} px（f120 为 {uncov_120} px）剪影超出旧深度且旧圆锥裙影在甲板留下明显错位幽灵影", (255, 105, 95)),
        (p3, "上游 E2 原动作负重问题另报（严守不暗改动作原则）", "左 f118: 蓄力段木箱不升反降+前倾；右 f121: f117..137 连续 21 帧手臂 IK 锁直 (169.7°) 急缩；另见 f160->161/f239", (245, 195, 90)),
        (p4, "独立关层洁净度核验 · 全部动态层关闭还原 plate.png", f"与原画 plate_v1/plate.png 逐像素最大差 = {e5_qa['layer_off_max_channel_diff_vs_plate']}（0 旧影 / 0 残留 / 0 写入存档）", (110, 240, 160)),
    ]
    for idx, (pim, h_txt, s_txt, col) in enumerate(b3_tiles):
        r, c = divmod(idx, 2)
        ox = pad + c * (fw3 + pad)
        oy = hdr + r * (fh3 + cap3 + pad)
        b3.paste(pim, (ox, oy))
        d3.rectangle([ox, oy, ox + fw3 - 1, oy + fh3 - 1], outline=col, width=2)
        d3.rectangle([ox, oy + fh3, ox + fw3 - 1, oy + fh3 + cap3 - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        d3.text((ox + 8, oy + fh3 + 5), h_txt, fill=col, font=f_s)
        d3.text((ox + 8, oy + fh3 + 25), s_txt, fill=(220, 224, 218), font=f_xs)
    b3.save(boards_dir / "e5_board3_failure_cases_and_layer_off.png", optimize=True)

    # =========================================================================
    # VIDEOS: 3-Segment 1.0x Unmarked & Compare MP4s (and Full 10s when ready!)
    # =========================================================================
    vid_results = {}
    if args.mode == "segments":
        # 1. Unmarked 3-segment 720p (1.0x speed, 24fps)
        def gen_seg_e5():
            for f in seg_frames:
                yield Image.open(out_dir / f"layers/comp_e5_f1/f{f:03d}.png").convert("RGB")
        vid_results["e5_3segments_unmarked_720p"] = encode_mp4(gen_seg_e5(), movies_dir / "e5_3segments_unmarked_720p.mp4", 1280, 720, 24, 18)

        # 2. Side-by-side E3 A_T3 vs E5 A_T3 across 3 segments (1280x720, synced 2.5x tracking zoom!)
        def gen_seg_cmp():
            for f in seg_frames:
                roi = w_man["frames"][f"{f:03d}"]["workerRoi"]
                im_e3 = get_e3_A_T3_frame(e3_dir, f, e3_vid_cache)
                im_e5 = Image.open(out_dir / f"layers/comp_e5_f1/f{f:03d}.png").convert("RGB")
                canvas = Image.new("RGB", (1280, 720), (14, 18, 16))
                # Top: side-by-side 632x355 full views
                canvas.paste(im_e3.resize((632, 355), Image.Resampling.LANCZOS), (4, 28))
                canvas.paste(im_e5.resize((632, 355), Image.Resampling.LANCZOS), (644, 28))
                # Bottom: synced 2.8x worker crops (310x310) centered side by side
                z3 = worker_crop(im_e3, roi, 118, 118).resize((310, 310), Image.Resampling.NEAREST)
                z5 = worker_crop(im_e5, roi, 118, 118).resize((310, 310), Image.Resampling.NEAREST)
                canvas.paste(z3, (165, 398))
                canvas.paste(z5, (805, 398))
                dr = ImageDraw.Draw(canvas)
                dr.text((10, 6), f"E3 A_T3 基准 (原速 24fps · f{f:03d})", fill=(230, 155, 120), font=f_s)
                dr.text((650, 6), f"E5 A_T3 候选 (同机位/同油画/同轨迹/仅换搬运工 · f{f:03d})", fill=(120, 240, 165), font=f_s)
                yield canvas
        vid_results["e5_vs_e3_3segments_compare_720p"] = encode_mp4(gen_seg_cmp(), movies_dir / "e5_vs_e3_3segments_compare_720p.mp4", 1280, 720, 24, 18)

    elif args.mode == "full10s":
        # Full 240 frames (10.0s @ 24fps): unmarked 720p, unmarked 1080p, native 1344x756, and 1080p comparison!
        assert len(seg_frames) == 240, f"full10s requires 240 frames, got {len(seg_frames)}"
        e3_all_cache = extract_e3_video_frames(e3_dir / "movies/e3_A_T3_1080p_unmarked.mp4", set(range(240)))

        def gen_full_e5():
            for f in range(240):
                yield Image.open(out_dir / f"layers/comp_e5_f1/f{f:03d}.png").convert("RGB")

        vid_results["e5_A_T3_720p_unmarked"] = encode_mp4(gen_full_e5(), movies_dir / "e5_A_T3_720p_unmarked.mp4", 1280, 720, 24, 18)
        vid_results["e5_A_T3_1080p_unmarked"] = encode_mp4(gen_full_e5(), movies_dir / "e5_A_T3_1080p_unmarked.mp4", 1920, 1080, 24, 18)
        vid_results["e5_A_T3_native1344_unmarked"] = encode_mp4(gen_full_e5(), movies_dir / "e5_A_T3_native1344_unmarked.mp4", 1344, 756, 24, 17)

        def gen_full_cmp_1080():
            for f in range(240):
                roi = w_man["frames"][f"{f:03d}"]["workerRoi"]
                im_e3 = get_e3_A_T3_frame(e3_dir, f, e3_all_cache)
                im_e5 = Image.open(out_dir / f"layers/comp_e5_f1/f{f:03d}.png").convert("RGB")
                canvas = Image.new("RGB", (1920, 1080), (14, 18, 16))
                canvas.paste(im_e3.resize((948, 533), Image.Resampling.LANCZOS), (8, 42))
                canvas.paste(im_e5.resize((948, 533), Image.Resampling.LANCZOS), (964, 42))
                z3 = worker_crop(im_e3, roi, 128, 128).resize((460, 460), Image.Resampling.NEAREST)
                z5 = worker_crop(im_e5, roi, 128, 128).resize((460, 460), Image.Resampling.NEAREST)
                canvas.paste(z3, (252, 598))
                canvas.paste(z5, (1208, 598))
                dr = ImageDraw.Draw(canvas)
                dr.text((14, 10), f"E3 A_T3 原版搬运工基准 (1.0x 原速 24fps · f{f:03d} / {f/24.0:.2f}s)", fill=(230, 155, 120), font=f_t)
                dr.text((970, 10), f"E5 A_T3 新造型与角色 F1 着色 (同油画/同船/同轨迹 · f{f:03d} / {f/24.0:.2f}s)", fill=(120, 240, 165), font=f_t)
                yield canvas
        vid_results["e5_vs_e3_A_T3_compare_1080p"] = encode_mp4(gen_full_cmp_1080(), movies_dir / "e5_vs_e3_A_T3_compare_1080p.mp4", 1920, 1080, 24, 18)

    (out_dir / "data" / f"videos_manifest_{args.mode}.json").write_text(json.dumps(vid_results, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": "OK", "mode": args.mode, "videos": vid_results}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
