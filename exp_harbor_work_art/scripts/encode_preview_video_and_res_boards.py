#!/usr/bin/env python3
"""
exp_harbor_work_art / scripts / encode_preview_video_and_res_boards.py
Runs under pyenv python3 (uses PIL + PyAV/libx264, zero numpy dependency!):
  python3 exp_harbor_work_art/scripts/encode_preview_video_and_res_boards.py

Produces:
  1. movies/harbor_work_art_preview_24fps.mp4 (1344x756, 24 fps, 10.0 s = 240 frames, H.264 +faststart)
     Stepping cleanly: Empty Plate -> 7 E1 Key Moments (f0,91,120,126,136,156,204) -> Empty Plate.
  2. Mandatory 720p (1280x720) & 1080p (1920x1080) review deliverables:
     - shots/deliverable_720p_unmarked.png
     - shots/deliverable_720p_1to1_crop.png
     - shots/deliverable_720p_wireframe_compare.png
     - shots/deliverable_1080p_unmarked.png
     - shots/deliverable_1080p_1to1_crop.png
     - shots/deliverable_1080p_wireframe_compare.png
"""
import argparse
import json
import time
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFont

SCRIPT_PATH = Path(__file__).resolve()
EXP_DIR = SCRIPT_PATH.parent.parent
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


def draw_wireframe_on_plate(plate_im, landmarks_doc, align_doc):
    im = plate_im.copy()
    dr = ImageDraw.Draw(im)
    pts = {p["id"]: p["proxy_px"] for p in landmarks_doc["points"]}
    corr = landmarks_doc["operational_corridors"]

    # Ship corridor cyan box
    sx0, sy0, sx1, sy1 = corr["ship_approach_corridor_water_bbox_px"]
    dr.rectangle([sx0, sy0, sx1, sy1], outline=(55, 225, 245), width=2)
    # Shoreline blue line
    sh = corr["shoreline_water_edge_px"]
    dr.line([tuple(sh[0]), tuple(sh[-1])], fill=(80, 185, 255), width=2)
    # Walk path green + crate sightline magenta
    dr.line([tuple(corr["walk_start_px"]), tuple(corr["walk_stop_px"])], fill=(75, 240, 145), width=2)
    dr.line([tuple(corr["walk_stop_px"]), tuple(corr["t7_crate_landing_target_px"])], fill=(255, 95, 225), width=2)

    # Jetty deck gold + berth lip red
    deck = [tuple(pts[k]) for k in ("DK_NW_berth_near", "DK_NE_berth_far", "DK_SE_shore_far", "DK_SW_shore_near", "DK_NW_berth_near")]
    dr.line(deck, fill=(255, 215, 75), width=2)
    dr.line([tuple(pts["DK_NW_berth_near"]), tuple(pts["DK_NE_berth_far"])], fill=(255, 85, 65), width=3)

    # Near & far pile axes
    for pref in ("P0_near", "P1_near", "P2_near"):
        dr.line([tuple(pts[f"{pref}_top"]), tuple(pts[f"{pref}_water"])], fill=(255, 195, 70), width=2)
    for pref in ("P3_far", "P4_far", "P5_far"):
        dr.line([tuple(pts[f"{pref}_top"]), tuple(pts[f"{pref}_deck"])], fill=(255, 195, 70), width=2)

    # 22 landmark proxy circles (cyan) vs blind picks (green)
    for r in align_doc["current_plate_evaluation"]["landmarks"]:
        px, py = r["proxy_px"]
        bx, by = r["blind_pick_px"]
        dr.ellipse([px - 4, py - 4, px + 4, py + 4], outline=(60, 235, 255), width=2)
        dr.ellipse([bx - 2, by - 2, bx + 2, by + 2], fill=(80, 255, 130))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp-dir", type=Path, default=EXP_DIR)
    args = ap.parse_args()
    exp_dir = args.exp_dir.resolve()
    shots_dir = exp_dir / "shots"
    movies_dir = exp_dir / "movies"
    movies_dir.mkdir(exist_ok=True)
    shots_dir.mkdir(exist_ok=True)

    plate_im = Image.open(exp_dir / "plate.png").convert("RGB")
    lm_doc = json.loads((exp_dir / "data/landmarks.json").read_text())
    align_doc = json.loads((exp_dir / "data/alignment_and_faults_report.json").read_text())
    wire_im = draw_wireframe_on_plate(plate_im, lm_doc, align_doc)

    # -------------------------------------------------------------------------
    # 1. MANDATORY 720p (1280x720) & 1080p (1920x1080) DELIVERABLES
    # -------------------------------------------------------------------------
    f18 = load_font(18); f14 = load_font(14); f12 = load_font(12)

    # 720p unmarked
    plate_im.resize((1280, 720), Image.Resampling.LANCZOS).save(shots_dir / "deliverable_720p_unmarked.png", optimize=True)
    # 720p 1:1 native pixel crop (1280x720 directly out of 1344x756 centered on jetty + quay + berth!)
    # x: 64..1344 (1280 px wide), y: 36..756 (720 px tall) -> exact 1:1 unscaled native pixels!
    plate_im.crop((64, 36, 1344, 756)).save(shots_dir / "deliverable_720p_1to1_crop.png", optimize=True)
    # 720p wireframe overlay
    wire_im.resize((1280, 720), Image.Resampling.LANCZOS).save(shots_dir / "deliverable_720p_wireframe_compare.png", optimize=True)

    # 1080p unmarked
    plate_im.resize((1920, 1080), Image.Resampling.LANCZOS).save(shots_dir / "deliverable_1080p_unmarked.png", optimize=True)
    # 1080p 1:1 native scale reference frame (embeds exact unscaled 1344x756 plate + 3 unscaled 1:1 crops in bottom/side margin!)
    c1080 = Image.new("RGB", (1920, 1080), (14, 18, 16))
    d10 = ImageDraw.Draw(c1080)
    d10.text((24, 14), "1080p (1920x1080) 1:1 原生像素检视图｜左主画为未缩放 1344x756 原图 (100% Pixel Scale)，右列为 3 处关键区 1:1 原尺寸对照", fill=(238, 198, 122), font=f18)
    c1080.paste(plate_im, (24, 56))
    d10.rectangle([24, 56, 24 + W - 1, 56 + H - 1], outline=(82, 108, 92), width=2)
    d10.text((24, 56 + H + 12), "原生 1344x756 无缩放整图（与 Cam_E0_Work 逐像素 1:1 对应；下方与右侧为未缩放 1:1 局部细节切片，无放大锐化）", fill=(176, 194, 184), font=f14)
    # Right column: 3 exact 1:1 crops (512x240 each)
    right_crops = [
        ((570, 310, 1082, 550), "1:1 栈桥整段 + 6 根桩 + 接岸段 (512x240)"),
        ((260, 260, 772, 500), "1:1 外侧靠船水道 + 泊位外端 (512x240)"),
        ((832, 340, 1344, 580), "1:1 赭石岸线 + 灯柱 + 木棚与陶罐 (512x240)"),
    ]
    for idx, (box, lbl) in enumerate(right_crops):
        oy = 56 + idx * 332
        c1080.paste(plate_im.crop(box), (1388, oy))
        d10.rectangle([1388, oy, 1388 + 511, oy + 239], outline=(82, 108, 92))
        d10.rectangle([1388, oy + 240, 1388 + 511, oy + 270], fill=(22, 28, 25), outline=(48, 60, 54))
        d10.text((1396, oy + 247), lbl, fill=(236, 224, 198), font=f12)
    # Bottom strip: 1:1 E1 dynamic f=136 landed crate comparison crop!
    f136_im = Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f136.png").convert("RGB")
    c1080.paste(f136_im.crop((320, 270, 990, 480)), (24, 846))
    d10.rectangle([24, 846, 24 + 669, 846 + 209], outline=(240, 200, 110), width=2)
    d10.text((710, 860), "左下 1:1 实拍切片：f=136 (5.67s) 木箱落定 T7 横凳", fill=(240, 200, 110), font=f14)
    d10.text((710, 888), "• 工人双足实落木栈桥板面，剪影清晰", fill=(215, 224, 218), font=f14)
    d10.text((710, 914), "• 近桩 P0 真实 3D Holdout 遮挡船体右舷（< 1 px 缝）", fill=(215, 224, 218), font=f14)
    d10.text((710, 940), "• 9m 木船与桅杆在青绿厚涂水面投下完整冷调动态影", fill=(215, 224, 218), font=f14)
    d10.text((710, 966), "• 关掉动态层即恢复纯空底图（无残影/无船/无人）", fill=(215, 224, 218), font=f14)
    c1080.save(shots_dir / "deliverable_1080p_1to1_crop.png", optimize=True)

    # 1080p wireframe overlay
    wire_im.resize((1920, 1080), Image.Resampling.LANCZOS).save(shots_dir / "deliverable_1080p_wireframe_compare.png", optimize=True)

    # -------------------------------------------------------------------------
    # 2. 10.0s @ 24 fps H.264 PREFLIGHT PREVIEW VIDEO (240 frames)
    # -------------------------------------------------------------------------
    t0 = time.time()
    segments = [
        (0, 36, plate_im, "0.00s - 1.50s | 纯空油画底图 plate.png（关掉全部动态/辅助层）"),
        (36, 62, Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f000.png").convert("RGB"), "E1 关键帧 f=0 (0.00s) | 工人持箱步上栈桥 / 9m 木船驶近"),
        (62, 88, Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f091.png").convert("RGB"), "E1 关键帧 f=91 (3.80s) | 木船靠泊停稳 / 近桩 P0 真 3D 遮挡"),
        (88, 114, Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f120.png").convert("RGB"), "E1 关键帧 f=120 (5.00s) | 泊位发力离手瞬间 / 船与人投影一致"),
        (114, 140, Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f126.png").convert("RGB"), "E1 关键帧 f=126 (5.25s) | 木箱越舷抛物飞行"),
        (140, 166, f136_im, "E1 关键帧 f=136 (5.67s) | 木箱落定 T7 横凳 / 可读性核验"),
        (166, 190, Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f156.png").convert("RGB"), "E1 关键帧 f=156 (6.50s) | 工人转身完毕空返 / 留箱稳固"),
        (190, 214, Image.open(exp_dir / "preflight/e1_7moments_final/e1_overlay_f204.png").convert("RGB"), "E1 关键帧 f=204 (8.50s) | 空手返程中段 / 动态影随步移动"),
        (214, 240, plate_im, "回到纯空底图 plate.png | 零旧影/零残影/静态层与动态层完全可逆"),
    ]

    # Pre-stamp each unique segment image once for ultra-fast encoding
    stamped_segs = []
    for f0, f1, base_im, label in segments:
        fr = base_im.copy()
        dr = ImageDraw.Draw(fr)
        dr.rectangle([16, 14, 830, 48], fill=(14, 19, 17))
        dr.rectangle([16, 14, 830, 48], outline=(82, 106, 92))
        dr.text((26, 22), label, fill=(242, 226, 186), font=f14)
        dr.rectangle([16, H - 36, 540, H - 12], fill=(14, 19, 17))
        dr.text((24, H - 32), "离线 24 fps 关键时刻预演视频（非真机实时帧率）· Cam_E0_Work 1344x756", fill=(166, 186, 176), font=f12)
        stamped_segs.append((f0, f1, fr))

    vid_path = movies_dir / "harbor_work_art_preview_24fps.mp4"
    container = av.open(str(vid_path), mode="w", options={"movflags": "faststart"})
    stream = container.add_stream("libx264", rate=24)
    stream.width = W
    stream.height = H
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "17", "preset": "medium"}

    for f0, f1, pil_im in stamped_segs:
        vf_base = av.VideoFrame.from_image(pil_im).reformat(format="yuv420p")
        for f_idx in range(f0, f1):
            vf_base.pts = f_idx
            for pkt in stream.encode(vf_base):
                container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    enc_secs = round(time.time() - t0, 3)

    print(json.dumps({
        "status": "OK",
        "video": str(vid_path),
        "video_bytes": vid_path.stat().st_size,
        "encode_secs": enc_secs,
        "frames": 240,
        "fps": 24,
        "deliverables_720p_1080p": 6,
    }, indent=2))


if __name__ == "__main__":
    main()
