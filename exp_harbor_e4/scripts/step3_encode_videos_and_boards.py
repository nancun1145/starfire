#!/opt/pyenv/shims/python3
"""
Starfire Experiment E4 — Step 3:
1. Encodes unmarked H.264 MP4 deliverables (recording exact scale ratios from native 1344x756):
   - --mode clips: Clip 1 (f036..095, 2.5s approach/decel) & Clip 2 (f115..174, 2.5s berthed unloading)
     for V0 (E3 A_T3), V1 (reflection only), V2 (reflection + local waterline darkening), V3_wake (Clip 1).
   - --mode full: Full 10-second (240f, 24fps) old V0 (E3 A_T3) and selected candidate at 720p, 1080p & native 1344p.
2. Generates 4 Chinese-labeled Visual QA Boards (normal full-viewport views FIRST, then local crops,
   velocity-wake test, and explicit negative/failure evidence!).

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
WATER_ROI = [210, 320, 520, 420]

FONT_PATHS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size=16):
    for fp in FONT_PATHS:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_pill(draw, xy, text, bg=(12, 18, 28), fg=(244, 248, 255), font=None, pad=6):
    font = font or load_font(14)
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    draw.rounded_rectangle([x, y, x + tw + pad * 2, y + th + pad * 2], radius=5, fill=bg)
    draw.text((x + pad, y + pad - 2), text, fill=fg, font=font)


def encode_mp4_from_raw(raw_rgb_path: Path, out_mp4: Path, n_frames: int, out_w: int, out_h: int) -> dict:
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
            for f in range(n_frames):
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
    scale_note = (
        "1.0000x native (unscaled)"
        if (out_w, out_h) == (IMG_W, IMG_H)
        else f"{out_w / IMG_W:.4f}x Lanczos from native 1344x756"
    )
    return {
        "path": str(out_mp4.relative_to(out_mp4.parents[1] if out_mp4.parent.name == "movies" else out_mp4.parents[2])),
        "resolution": [out_w, out_h],
        "scalingFromNative1344x756": scale_note,
        "fps": FPS,
        "frames": n_frames,
        "durationSec": round(n_frames / FPS, 2),
        "bytes": out_mp4.stat().st_size,
        "sha256": hashlib.sha256(out_mp4.read_bytes()).hexdigest(),
        "encodeTimeSec": elapsed,
        "marked": False,
    }


def make_diff_heatmap(im_a: Image.Image, im_b: Image.Image, gain=5.0) -> Image.Image:
    diff = ImageChops.difference(im_a.convert("RGB"), im_b.convert("RGB"))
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
            out[3 * i + 1] = min(255, int(v * 0.45)) if m > 4 else int(v * 0.72)
            out[3 * i + 2] = min(255, int(v * 0.85)) if m > 4 else 42
    return Image.frombytes("RGB", (w, h), bytes(out))


def render_boards(out_dir: Path, plate_dir: Path, e3_dir: Path):
    boards_dir = out_dir / "qa" / "boards"
    kf_dir = out_dir / "layers" / "e4_replay" / "keyframes_compare"
    raw_water_dir = out_dir / "layers" / "raw_water_passes"
    boards_dir.mkdir(parents=True, exist_ok=True)

    f_title = load_font(22)
    f_sub = load_font(15)
    f_sm = load_font(14)

    # =========================================================================
    # BOARD 1: Normal Full-Viewport Overview (V0 vs V1 vs V2 across f060, f091, f156)
    # =========================================================================
    tw, th = 560, 315
    b1 = Image.new("RGB", (tw * 3 + 32, th * 3 + 115), (14, 18, 26))
    d1 = ImageDraw.Draw(b1)
    d1.text((16, 12), "《星火》E4 正常全幅窗口对照：V0（E3 A_T3 原版） vs V1（仅真船3D反射） vs V2（反射+局部吃水暗化）", fill=(242, 246, 255), font=f_title)
    d1.text((16, 44), "严格叠加在真实油画 plate_v1/plate.png 上；工人、木板 A_T3 受光、静态桩影与船体自身 0 px 改动；先看全幅原貌再看局部", fill=(168, 212, 248), font=f_sub)
    rows_b1 = [
        (60, "短段1·靠岸减速中 f060 (0.38 m/s)"),
        (91, "短段1·将停入泊位 f091 (0.01 m/s)"),
        (156, "短段2·泊定装卸后 f156 (0.00 m/s)"),
    ]
    cols_b1 = [
        ("V0", "V0 原版 (E3 A_T3 · 无水面接触)", (72, 34, 34)),
        ("V1", "V1 仅船体3D低频油画反射", (26, 56, 86)),
        ("V2", "V2 反射 + 局部吃水暗化", (18, 72, 48)),
    ]
    for r_i, (fr, rdesc) in enumerate(rows_b1):
        y = 78 + r_i * (th + 10)
        for c_i, (vt, cdesc, bgc) in enumerate(cols_b1):
            im = Image.open(kf_dir / f"f{fr:03d}_{vt}.png").resize((tw, th), Image.Resampling.LANCZOS)
            x = 8 + c_i * (tw + 8)
            b1.paste(im, (x, y))
            draw_pill(d1, (x + 8, y + 8), f"{cdesc} | {rdesc}", bg=bgc, font=f_sm)
    b1.save(boards_dir / "e4_board1_fullview_v0_v1_v2.png")

    # =========================================================================
    # BOARD 2: Detail Crops — Near Pile Simultaneous Occlusion, Narrow Gap, Waterline Seam & Diff Heatmap
    # =========================================================================
    cw, ch = 360, 270
    b2 = Image.new("RGB", (cw * 4 + 40, ch * 2 + 120), (14, 18, 26))
    d2 = ImageDraw.Draw(b2)
    d2.text((16, 12), "E4 关键局部检查：近桩同遮船与倒影 · 船桥窄缝与水线（无双线/不爬码头） · 仅暗化对照与零泄漏热图", fill=(242, 246, 255), font=f_title)
    d2.text((16, 44), "上排：f091 船身水线与近桩窄缝（V0 / V1 / V2 / 仅吃水暗化 V2_ao_only）；下排：f156 泊定近桩遮挡放大与 |V2 - V0| 零泄漏热图", fill=(168, 212, 248), font=f_sub)

    box_hull_gap = (280, 385, 670, 678)   # Full hull waterline + narrow gap + leftmost near pile!
    box_pile_gap = (495, 390, 680, 560)   # Tight zoom on leftmost near pile + narrow gap + reflection behind pile!

    # Row 0: f091 V0 / V1 / V2 / V2_ao_only
    for c_i, (vt, lbl, bgc) in enumerate((
        ("V0", "f091 V0 原版（悬浮感明显）", (76, 32, 32)),
        ("V1", "f091 V1 仅反射（油画笔触保留）", (26, 56, 86)),
        ("V2", "f091 V2 反射+局部吃水暗化（压实水线）", (18, 72, 48)),
        ("V2_ao_only", "f091 对照：仅吃水暗化（无反射）", (64, 52, 24)),
    )):
        im = Image.open(kf_dir / f"f091_{vt}.png").crop(box_hull_gap).resize((cw, ch), Image.Resampling.LANCZOS)
        x = 8 + c_i * (cw + 8)
        b2.paste(im, (x, 82))
        draw_pill(d2, (x + 6, 88), lbl, bg=bgc, font=f_sm)

    # Row 1: f156 tight zoom on near pile + narrow gap + diff heatmap!
    im156_v0 = Image.open(kf_dir / "f156_V0.png")
    im156_v1 = Image.open(kf_dir / "f156_V1.png")
    im156_v2 = Image.open(kf_dir / "f156_V2.png")
    hm156 = make_diff_heatmap(im156_v0, im156_v2, gain=6.0)
    y1 = 82 + ch + 14
    for c_i, (img, box, lbl, bgc) in enumerate((
        (im156_v0, box_pile_gap, "f156 窄缝与近桩 V0 原版", (76, 32, 32)),
        (im156_v1, box_pile_gap, "f156 窄缝与近桩 V1（桩同遮船与影）", (26, 56, 86)),
        (im156_v2, box_pile_gap, "f156 窄缝与近桩 V2（贴合零双线）", (18, 72, 48)),
        (hm156, box_hull_gap, "f156 |V2 - V0| 热图（木桩/码头/船身=0）", (54, 34, 82)),
    )):
        x = 8 + c_i * (cw + 8)
        b2.paste(img.crop(box).resize((cw, ch), Image.Resampling.LANCZOS), (x, y1))
        draw_pill(d2, (x + 6, y1 + 6), lbl, bg=bgc, font=f_sm)
    b2.save(boards_dir / "e4_board2_waterline_pile_gap_crops.png")

    # =========================================================================
    # BOARD 3: Velocity-Driven Wake Test (V2 vs V3_wake across deceleration -> stop -> berthed)
    # =========================================================================
    b3 = Image.new("RGB", (cw * 4 + 40, ch * 2 + 115), (14, 18, 26))
    d3 = ImageDraw.Draw(b3)
    d3.text((16, 12), "E4 可选尾流检验：V2（无尾流） vs V3_wake（速度驱动微尾流 · 停船后逐步消散）", fill=(242, 246, 255), font=f_title)
    d3.text((16, 44), "仅在 V2 成立后对照检验：对比 f036 (0.67 m/s) -> f060 (0.38 m/s) -> f091 (0.01 m/s) -> f156 (停稳 0.00 m/s 尾流归零)", fill=(168, 212, 248), font=f_sub)
    wake_box = (230, 360, 670, 690)
    for c_i, (fr, spd_s) in enumerate((
        (36, "f036 进港 0.67 m/s"),
        (60, "f060 减速 0.38 m/s"),
        (91, "f091 停稳前 0.01 m/s"),
        (156, "f156 泊定 0.00 m/s (已消散)"),
    )):
        x = 8 + c_i * (cw + 8)
        im_v2 = Image.open(kf_dir / f"f{fr:03d}_V2.png").crop(wake_box).resize((cw, ch), Image.Resampling.LANCZOS)
        im_v3 = Image.open(kf_dir / f"f{fr:03d}_V3_wake.png").crop(wake_box).resize((cw, ch), Image.Resampling.LANCZOS)
        b3.paste(im_v2, (x, 78))
        draw_pill(d3, (x + 6, 84), f"V2 无尾流 | {spd_s}", bg=(18, 72, 48), font=f_sm)
        b3.paste(im_v3, (x, 78 + ch + 12))
        draw_pill(d3, (x + 6, 78 + ch + 18), f"V3 速度尾流 | {spd_s}", bg=(32, 58, 92), font=f_sm)
    b3.save(boards_dir / "e4_board3_wake_velocity_test.png")

    # =========================================================================
    # BOARD 4: Necessary Failure Cases & Ablation Evidence (f091) — Pure Pillow!
    # =========================================================================
    wx0, wy0, wrw, wrh = WATER_ROI
    im_v0_91 = Image.open(kf_dir / "f091_V0.png").convert("RGB")
    im_v2_91 = Image.open(kf_dir / "f091_V2.png").convert("RGB")
    mir_91 = Image.open(raw_water_dir / "ship_mirror_rgba" / "f091.png").convert("RGBA")
    mh_91 = Image.open(raw_water_dir / "ship_mirror_height" / "f091.png").convert("RGBA")
    water_m = Image.open(plate_dir / "water.png").convert("L")
    w_crop = water_m.crop((wx0, wy0, wx0 + wrw, wy0 + wrh))
    mir_rgb = mir_91.convert("RGB")
    # Strict Z>=0 mirror alpha (no submerged keel) AND exclude opaque ship silhouette so failure shows pure water/pier error!
    mir_a = ImageChops.multiply(mir_91.getchannel("A"), mh_91.getchannel("A"))
    ship_91 = Image.open(e3_dir / "layers" / "foreground_e3" / "ship_f1_rgba" / "f091.png").convert("RGBA")
    # Locate ship ROI in full canvas via E2 manifest-free diff against plate? Even simpler: ship_f1_rgba is ROI!
    # Actually compare im_v0_91 vs plate_v1 inside WATER_ROI? No — compute exact ship alpha from E3 replay/E2 manifest!
    # Cleanest: invert opaque ship pixels where im_v0_91 != plate on water OR load ship_roi from e3_replay_bundle.js!
    e3_bundle_txt = (e3_dir / "replay" / "e3_replay_bundle.js").read_text(encoding="utf-8")
    e3_b = json.loads(e3_bundle_txt[e3_bundle_txt.index("{"):e3_bundle_txt.rindex("}") + 1])
    sx0, sy0, srw, srh = e3_b["frames"][91]["shipRoi"]
    ship_full_a = Image.new("L", (1344, 756), 0)
    ship_full_a.paste(ship_91.getchannel("A"), (sx0, sy0))
    not_ship_crop = ship_full_a.crop((wx0, wy0, wx0 + wrw, wy0 + wrh)).point(lambda p: 255 - p)
    mir_a_clean = ImageChops.multiply(mir_a, not_ship_crop)

    # Failure 1: Unclipped reflection (no water_mask!) -> climbs onto pier deck, fascia & near pile!
    im_fail1 = im_v0_91.copy()
    sub1 = im_fail1.crop((wx0, wy0, wx0 + wrw, wy0 + wrh))
    a_unclip = mir_a_clean.point(lambda p: int(p * 0.72))
    im_fail1.paste(Image.composite(mir_rgb, sub1, a_unclip), (wx0, wy0))

    # Failure 2: Razor-sharp un-softened opaque CG mirror (inside water_mask, 0.88 opacity, zero low-freq blur!)
    im_fail2 = im_v0_91.copy()
    sub2 = im_fail2.crop((wx0, wy0, wx0 + wrw, wy0 + wrh))
    a_hard = ImageChops.multiply(mir_a_clean.point(lambda p: int(p * 0.88)), w_crop)
    im_fail2.paste(Image.composite(mir_rgb, sub2, a_hard), (wx0, wy0))

    # Failure 3: Ship removed (clean plate.png) BUT stale V2 water reflection/darkening NOT cleared!
    im_fail3 = Image.open(plate_dir / "plate.png").convert("RGB")
    sub3 = im_fail3.crop((wx0, wy0, wx0 + wrw, wy0 + wrh))
    p_roi = out_dir / "layers" / "e4_replay" / "water_V2_roi" / "f091.png"
    p_rgba = out_dir / "layers" / "e4_replay" / "water_V2_rgba" / "f091.png"
    if p_rgba.exists():
        w_rgba = Image.open(p_rgba).convert("RGBA")
        a_f3 = ImageChops.multiply(w_rgba.getchannel("A"), w_crop)
        im_fail3.paste(Image.composite(w_rgba.convert("RGB"), sub3, a_f3), (wx0, wy0))
    else:
        water_v2_roi = Image.open(p_roi).convert("RGB")
        im_fail3.paste(Image.composite(water_v2_roi, sub3, w_crop), (wx0, wy0))

    b4 = Image.new("RGB", (cw * 4 + 40, ch + 115), (14, 18, 26))
    d4 = ImageDraw.Draw(b4)
    d4.text((16, 12), "E4 必要失败例与反证对照（f091）：为何必须静态水域裁剪、低频化油画软化与船移同步清除", fill=(242, 246, 255), font=f_title)
    d4.text((16, 44), "左 1：未按水域裁剪反射爬上木桩与码头；左 2：未低频软化/过高不透明的生硬镜面破坏油画笔触；左 3：船移走后未同步关层遗留鬼影；右：E4 V2 正例", fill=(255, 198, 160), font=f_sub)
    for c_i, (img, lbl, bgc) in enumerate((
        (im_fail1, "失败例 1：未裁剪反射爬上近桩与栈桥", (112, 28, 28)),
        (im_fail2, "失败例 2：硬镜面破坏笔触与双线感", (112, 28, 28)),
        (im_fail3, "失败例 3：船移走未同步关层残留鬼影", (112, 28, 28)),
        (im_v2_91, "正例基准：E4 V2（零爬岸/零双线/可同步清除）", (18, 72, 48)),
    )):
        x = 8 + c_i * (cw + 8)
        b4.paste(img.crop(box_hull_gap).resize((cw, ch), Image.Resampling.LANCZOS), (x, 78))
        draw_pill(d4, (x + 6, 84), lbl, bg=bgc, font=f_sm)
    b4.save(boards_dir / "e4_board4_failure_and_ablation.png")

    # Save negative failure example PNGs separately in qa/failure_examples/
    fdir = out_dir / "qa" / "failure_examples"
    fdir.mkdir(parents=True, exist_ok=True)
    im_fail1.save(fdir / "fail1_unclipped_reflection_on_pier_f091.png")
    im_fail2.save(fdir / "fail2_hard_cg_mirror_f091.png")
    im_fail3.save(fdir / "fail3_ghost_water_after_ship_removed_f091.png")
    print(f"[BOARDS] Wrote 4 E4 QA boards + 3 failure example renders -> {boards_dir}", flush=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="E4 Step 3: Encode unmarked short-clip / full-10s MP4s and render 4 QA boards.")
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--e3-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    parser.add_argument("--mode", choices=["clips", "full"], default="clips")
    parser.add_argument("--full-winner", choices=["V1", "V2", "V3_wake"], default="V2")
    parser.add_argument("--keep-raw", action="store_true")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    raw_dir = out_dir / "data" / "raw_video_tmp"
    movies_dir = out_dir / "movies"
    qa_dir = out_dir / "qa"
    movies_dir.mkdir(parents=True, exist_ok=True)
    qa_dir.mkdir(parents=True, exist_ok=True)

    vid_manifest_path = qa_dir / "videos_manifest.json"
    vid_records = json.loads(vid_manifest_path.read_text(encoding="utf-8"))["videos"] if vid_manifest_path.exists() else {}

    if args.mode == "clips":
        clips_dir = movies_dir / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)
        # Encode Clip 1 (f36..95, 60f) and Clip 2 (f115..174, 60f) at 720p & 1080p!
        clip_jobs = [
            ("clip1_approach", "clip1", "V0", 60),
            ("clip1_approach", "clip1", "V1", 60),
            ("clip1_approach", "clip1", "V2", 60),
            ("clip1_approach", "clip1", "V3_wake", 60),
            ("clip2_berthed", "clip2", "V0", 60),
            ("clip2_berthed", "clip2", "V1", 60),
            ("clip2_berthed", "clip2", "V2", 60),
        ]
        for label, ctag, vtag, nf in clip_jobs:
            raw_p = raw_dir / f"e4_{ctag}_{vtag}_1344.rgb24"
            if not raw_p.exists():
                continue
            vid_records[f"{label}_{vtag}_720p"] = encode_mp4_from_raw(raw_p, clips_dir / f"e4_{label}_{vtag}_720p_unmarked.mp4", nf, 1280, 720)
            vid_records[f"{label}_{vtag}_1080p"] = encode_mp4_from_raw(raw_p, clips_dir / f"e4_{label}_{vtag}_1080p_unmarked.mp4", nf, 1920, 1080)
        render_boards(out_dir, args.plate_dir.resolve(), args.e3_dir.resolve())
    else:
        raw_v0 = raw_dir / "e4_full_V0_A_T3_1344.rgb24"
        raw_win = raw_dir / f"e4_full_{args.full_winner}_1344.rgb24"
        if raw_v0.exists():
            vid_records["full10s_V0_A_T3_720p"] = encode_mp4_from_raw(raw_v0, movies_dir / "e4_old_V0_A_T3_720p_unmarked.mp4", 240, 1280, 720)
            vid_records["full10s_V0_A_T3_1080p"] = encode_mp4_from_raw(raw_v0, movies_dir / "e4_old_V0_A_T3_1080p_unmarked.mp4", 240, 1920, 1080)
        if raw_win.exists():
            vid_records[f"full10s_{args.full_winner}_1344p"] = encode_mp4_from_raw(raw_win, movies_dir / f"e4_candidate_{args.full_winner}_1344p_unmarked.mp4", 240, 1344, 756)
            vid_records[f"full10s_{args.full_winner}_720p"] = encode_mp4_from_raw(raw_win, movies_dir / f"e4_candidate_{args.full_winner}_720p_unmarked.mp4", 240, 1280, 720)
            vid_records[f"full10s_{args.full_winner}_1080p"] = encode_mp4_from_raw(raw_win, movies_dir / f"e4_candidate_{args.full_winner}_1080p_unmarked.mp4", 240, 1920, 1080)
        if not args.keep_raw:
            shutil.rmtree(raw_dir, ignore_errors=True)

    vid_manifest_path.write_text(json.dumps({"schema": "starfire.e4_videos.v1", "videos": vid_records}, indent=2) + "\n", encoding="utf-8")
    print(f"[STEP 3 {args.mode.upper()}] Encoded videos & boards ({len(vid_records)} total MP4s, {time.time() - t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
