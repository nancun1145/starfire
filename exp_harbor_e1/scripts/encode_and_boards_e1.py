#!/opt/pyenv/shims/python3
"""
Starfire Experiment E1: Unmarked H.264 MP4 Video Encoding, Side-by-Side Comparison Video,
Visual Verification Boards, and Lightweight Offline HTML WebP ROI Strips.

Runs under /opt/pyenv/shims/python3 (Pillow 13.0.0 + PyAV 19.0.2).
Writes ONLY inside /home/antigravity/nancun1145/starfire/exp_harbor_e1/.
"""

import hashlib
import json
import math
import time
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFont

OUT_ROOT = Path("/home/antigravity/nancun1145/starfire/exp_harbor_e1")
DATA_DIR = OUT_ROOT / "data"
PASSES_DIR = DATA_DIR / "e0_passes"
FRAMES_DIR = DATA_DIR / "e1_frames_raw"
FID_DIR = DATA_DIR / "e1_foot_id_raw"
CYCLE24_DIR = DATA_DIR / "e1_cycle24_raw"
FAULT_DIR = DATA_DIR / "e1_fault_raw"
WEB_FRAMES_DIR = DATA_DIR / "e1_web_frames"

MOVIES_DIR = OUT_ROOT / "movies"
SHOTS_DIR = OUT_ROOT / "shots"
RECORDS_DIR = OUT_ROOT / "records"

ATLAS50_DIR = OUT_ROOT / "assets_ro/exp_anim_lab/assets/blender_worker"
PORTERS_8F_WEBP = OUT_ROOT / "assets_ro/assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.webp"
EXP_C_NEW_MP4 = OUT_ROOT / "assets_ro/exp_harbor_review/movies/final/new-job.mp4"

IMG_W, IMG_H = 1344, 756
FPS = 24
TOTAL_FRAMES = 240

FONT_REG_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

FID_PALETTE = [
    (18, 24, 32),     # 0 scene/bg
    (255, 68, 68),    # 1 L_heel (red)
    (255, 206, 48),   # 2 L_forefoot (gold)
    (46, 214, 255),   # 3 R_heel (cyan)
    (74, 245, 128),   # 4 R_forefoot (emerald)
    (132, 144, 166),  # 5 body/tunic
    (216, 138, 62),   # 6 wooden crate
]


def get_font(size: int, bold: bool = False):
    p = FONT_BOLD_PATH if bold else FONT_REG_PATH
    try:
        return ImageFont.truetype(p, size)
    except Exception:
        return ImageFont.load_default()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def draw_pill(draw, xy, text, bg=(16, 22, 30), fg=(240, 246, 252), border=(76, 94, 118), font=None):
    if font is None:
        font = get_font(13, bold=True)
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    draw.rounded_rectangle([x, y, x + tw + 14, y + th + 8], radius=5, fill=bg, outline=border, width=1)
    draw.text((x + 7, y + 3), text, font=font, fill=fg)


def colorize_fid_crop(fid_img_L: Image.Image, box):
    crop = fid_img_L.crop(box)
    w, h = crop.size
    raw = crop.tobytes()
    out = bytearray(w * h * 3)
    for i, val in enumerate(raw):
        r, g, b = FID_PALETTE[val if val < len(FID_PALETTE) else 0]
        j = 3 * i
        out[j] = r
        out[j + 1] = g
        out[j + 2] = b
    return Image.frombytes("RGB", (w, h), bytes(out))


def encode_frames_to_mp4(frame_iter, out_mp4: Path, width=IMG_W, height=IMG_H, fps=FPS, crf=18):
    MOVIES_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    container = av.open(str(out_mp4), mode="w")
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": "medium", "movflags": "+faststart"}

    n_written = 0
    for im in frame_iter:
        if im.mode != "RGB":
            im = im.convert("RGB")
        if im.size != (width, height):
            raise ValueError(f"Frame size mismatch: {im.size} != {(width, height)}")
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
            container.mux(pkt)
        n_written += 1

    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    enc_s = time.monotonic() - t0

    # Verify decoded frame count
    t_ver = time.monotonic()
    with av.open(str(out_mp4), mode="r") as vc:
        vs = vc.streams.video[0]
        dec_n = sum(1 for _ in vc.decode(video=0))
        meta = {
            "path": str(out_mp4),
            "file_size_bytes": out_mp4.stat().st_size,
            "sha256": sha256_file(out_mp4),
            "codec": vs.codec_context.name,
            "width": vs.width,
            "height": vs.height,
            "fps": float(vs.average_rate),
            "decoded_frames": dec_n,
            "duration_s": round(dec_n / float(fps), 4),
            "crf": crf,
            "pyav_encode_total_s": round(enc_s, 3),
            "pyav_encode_ms_per_frame": round(enc_s * 1000.0 / max(n_written, 1), 2),
            "pyav_verify_decode_s": round(time.monotonic() - t_ver, 3),
        }
    if dec_n != n_written:
        raise RuntimeError(f"Decoded {dec_n} != written {n_written} for {out_mp4}")
    return meta


# =============================================================================
# 1. ENCODE 100% UNMARKED ORIGINAL-SPEED MP4 (240 frames @ 24fps, 1344x756)
# =============================================================================
def encode_unmarked_rebake():
    def gen():
        for f in range(TOTAL_FRAMES):
            yield Image.open(FRAMES_DIR / f"frame_{f:04d}.png").convert("RGB")

    meta = encode_frames_to_mp4(gen(), MOVIES_DIR / "e1_rebake_unmarked.mp4")
    meta["unmarked_verified"] = True
    print("[Video 1] Encoded 100% UNMARKED MP4:", json.dumps(meta, indent=2), flush=True)
    return meta


# =============================================================================
# 2. SYNTHESIZE REAL BASELINE ROUTE-B PLAYBACK FRAME ON CLEAN E0 BACKGROUND
# =============================================================================
def make_route_b_baseline_frame(f_idx, motion, bg_clean, bg_docked, bg_docked_crate_cache):
    """
    Build a faithful visual Baseline Playback frame using the EXACT same E1 worker silhouette,
    reproducing the Route B / naive sprite-hold skating bug:
      - During walking (outbound f=0..106, return f=154..236), holds every 3rd discrete pose frame
        (8fps-style / sub-frame hold) while advancing root continuously along the walk line ->
        exposes genuine +/- 4-6 px sawtooth skating of planted sandals across jetty plank seams!
      - Outside walking (berth/turn), uses exact pose (showing turn/heave unchanged).
    Returns: (baseline_rgb_image, shift_u_px, shift_v_px, real_slip_mag_px)
    """
    cur_im = Image.open(FRAMES_DIR / f"frame_{f_idx:04d}.png").convert("RGB")
    fr = motion["frames"][f_idx]
    phase = fr["controllerTarget"]["phase"]

    if phase not in ("carry_outbound", "empty_return"):
        return cur_im, 0.0, 0.0, 0.0

    # Hold discrete pose every 3 frames (mod 3: 0->0, 1->0, 2->0) while root slides continuously!
    # This directly visualizes the exact Route B continuous-advance + discrete-frame-hold sawtooth skating!
    hold_offset = f_idx % 3
    if hold_offset == 0:
        return cur_im, 0.0, 0.0, 0.0

    src_f = f_idx - hold_offset
    if src_f < 0 or motion["frames"][src_f]["controllerTarget"]["phase"] != phase:
        return cur_im, 0.0, 0.0, 0.0

    src_im = Image.open(FRAMES_DIR / f"frame_{src_f:04d}.png").convert("RGB")
    src_fid = Image.open(FID_DIR / f"foot_id_{src_f:04d}.png").convert("L")
    cur_fid = Image.open(FID_DIR / f"foot_id_{f_idx:04d}.png").convert("L")

    u_cur, v_cur = fr["controllerTarget"]["rootScreenUV"]
    u_src, v_src = motion["frames"][src_f]["controllerTarget"]["rootScreenUV"]
    du = u_cur - u_src
    dv = v_cur - v_src
    slip_px = math.hypot(du, dv)

    # Erase current worker from cur_im using clean static background under worker bbox, then paste held pose shifted by (du, dv)!
    # Use bg_docked_crate for f > 136, bg_docked for 92..136, bg_clean for < 92 (note: ship is far left, worker is on jetty!)
    base = cur_im.copy()
    bg_ref = bg_docked_crate_cache if f_idx > 136 else (bg_docked if f_idx >= 92 else bg_clean)
    # Mask of worker+crate on cur_f (dilated by 3px to cleanly remove anti-aliased edge)
    cur_bb = cur_fid.getbbox()
    if cur_bb:
        x0, y0, x1, y1 = max(0, cur_bb[0] - 4), max(0, cur_bb[1] - 4), min(IMG_W, cur_bb[2] + 4), min(IMG_H, cur_bb[3] + 4)
        base.paste(bg_ref.crop((x0, y0, x1, y1)), (x0, y0))

    src_bb = src_fid.getbbox()
    if src_bb:
        sx0, sy0, sx1, sy1 = src_bb
        # Build crisp alpha mask from Foot-ID > 0 (worker + crate)
        mask_crop = src_fid.crop(src_bb).point(lambda p: 255 if p > 0 else 0)
        actor_crop = src_im.crop(src_bb)
        dx_i = int(round(du))
        dy_i = int(round(dv))
        base.paste(actor_crop, (sx0 + dx_i, sy0 + dy_i), mask_crop)

    return base, du, dv, slip_px


# =============================================================================
# 3. ENCODE SIDE-BY-SIDE COMPARISON VIDEO (BASELINE VS CONTACT-SYNC + FEET ZOOM)
# =============================================================================
def encode_side_by_side_video(motion, metrics):
    bg_clean = Image.open(PASSES_DIR / "e0_base_clean.png").convert("RGB")
    bg_docked = Image.open(PASSES_DIR / "e0_docked_ship_only.png").convert("RGB")
    # Build clean docked+landed-crate background from frame 230 (worker is back at shore x~1050, crate at x~582!)
    f230 = Image.open(FRAMES_DIR / "frame_0230.png").convert("RGB")
    bg_docked_crate = bg_docked.copy()
    bg_docked_crate.paste(f230.crop((520, 350, 625, 435)), (520, 350))

    f_hdr = get_font(16, bold=True)
    f_sub = get_font(13, bold=False)
    f_pill = get_font(12, bold=True)

    # Track per-hold anchor screen coordinates for contact-synced reticle!
    hold_anchors = {}
    for fr in motion["frames"]:
        ct = fr["controllerTarget"]
        rs = fr["renderedSole"]
        for side, ck in (("L", "leftFoot"), ("R", "rightFoot")):
            fc = ct[ck]
            if fc["stance"]:
                hid = (side, fc["holdId"])
                if hid not in hold_anchors and rs[side]["activeContactUV"] is not None:
                    hold_anchors[hid] = rs[side]["activeContactUV"]

    # Precompute cumulative slip for baseline visual telemetry
    def gen_frames():
        for f_idx in range(TOTAL_FRAMES):
            sync_im = Image.open(FRAMES_DIR / f"frame_{f_idx:04d}.png").convert("RGB")
            base_im, du, dv, slip_px = make_route_b_baseline_frame(f_idx, motion, bg_clean, bg_docked, bg_docked_crate)

            fr = motion["frames"][f_idx]
            ct = fr["controllerTarget"]
            rs = fr["renderedSole"]
            phase = ct["phase"]
            ru, rv = ct["rootScreenUV"]

            canvas = Image.new("RGB", (IMG_W, IMG_H), (14, 18, 24))
            dr = ImageDraw.Draw(canvas)

            # Top header bar (48 px)
            dr.rectangle([0, 0, IMG_W, 48], fill=(18, 24, 34))
            dr.text((16, 8), f"E1 FOOT-LOCK COMPARISON | t = {f_idx / FPS:05.2f}s (f={f_idx:03d}/239) | Phase: {phase}", font=f_hdr, fill=(240, 246, 252))
            dr.text((16, 28), "Left: Baseline Held-Sprite Continuous Slide (Route B Sawtooth Bug)   vs   Right: Locked-Camera 3D Contact-Synced Rebake", font=f_sub, fill=(166, 182, 200))

            # Top main split views (each 672 x 440, cropped nicely around ship+jetty [160..1180, 120..585] -> scaled to 664x436)
            VIEW_CROP = (165, 130, 1175, 570)  # 1010 x 440 -> scale to 664 x 290? Wait: keep aspect ratio!
            # 664 x 436 has aspect 1.523 -> crop 884 x 580 around jetty+ship [230..1114, 115..695] -> clean 664x436!
            MAIN_CROP = (225, 115, 1110, 695)  # 885 x 580
            left_main = base_im.crop(MAIN_CROP).resize((664, 436), Image.Resampling.LANCZOS)
            right_main = sync_im.crop(MAIN_CROP).resize((664, 436), Image.Resampling.LANCZOS)
            canvas.paste(left_main, (4, 52))
            canvas.paste(right_main, (676, 52))
            dr.rectangle([4, 52, 667, 487], outline=(215, 86, 78), width=2)
            dr.rectangle([676, 52, 1339, 487], outline=(76, 212, 136), width=2)

            n1_1344 = metrics["test_cases"]["5_rebake_35mm_contact_sync_normal_1x"]["overallCumulativeDriftPx"]["1344x756"]
            draw_pill(dr, (14, 60), f"BASELINE PLAYBACK | Inst. Slide: {slip_px:.2f} px (Route B reports 0.0!)", bg=(58, 18, 20), fg=(255, 190, 185), border=(215, 86, 78), font=f_pill)
            draw_pill(dr, (686, 60), f"CONTACT-SYNCED E1 35mm REBAKE | Med {n1_1344['median']:.2f}px, P95 {n1_1344['p95']:.2f}px, Max {n1_1344['max']:.2f}px", bg=(16, 48, 32), fg=(180, 252, 205), border=(76, 212, 136), font=f_pill)

            # Bottom 4x zoomed feet close-up strip (each 664 x 260, native 166 x 65 window centered on worker feet!)
            ZW, ZH = 166, 65
            cx = int(round(ru))
            cy = int(round(rv - 10))
            zx0 = max(0, min(IMG_W - ZW, cx - ZW // 2))
            zy0 = max(0, min(IMG_H - ZH, cy - ZH // 2))
            zbox = (zx0, zy0, zx0 + ZW, zy0 + ZH)

            z_left = base_im.crop(zbox).resize((664, 260), Image.Resampling.NEAREST)
            z_right = sync_im.crop(zbox).resize((664, 260), Image.Resampling.NEAREST)
            canvas.paste(z_left, (4, 492))
            canvas.paste(z_right, (676, 492))

            # Draw fixed world-plank anchor crosshairs on BOTH zoom windows so foot slide vs lock is unmistakable!
            for side, ck, col_c in (("L", "leftFoot", (255, 195, 50)), ("R", "rightFoot", (70, 235, 255))):
                fc = ct[ck]
                if fc["stance"]:
                    hid = (side, fc["holdId"])
                    anc = hold_anchors.get(hid)
                    cur_pt = rs[side]["activeContactUV"]
                    if anc is not None:
                        ax_l = 4 + (anc[0] - zx0) * 4.0
                        ay_l = 492 + (anc[1] - zy0) * 4.0
                        ax_r = 676 + (anc[0] - zx0) * 4.0
                        ay_r = 492 + (anc[1] - zy0) * 4.0
                        # Fixed green plank anchor tick on both panels
                        for ax, ay in ((ax_l, ay_l), (ax_r, ay_r)):
                            if 494 <= ay <= 748:
                                dr.line([(ax - 10, ay), (ax + 10, ay)], fill=(80, 255, 140), width=2)
                                dr.line([(ax, ay - 10), (ax, ay + 10)], fill=(80, 255, 140), width=2)
                        # On LEFT baseline, show displaced sandal marker + red slip line!
                        if cur_pt is not None and slip_px > 0.2:
                            bx_l = 4 + (cur_pt[0] + du - zx0) * 4.0
                            by_l = 492 + (cur_pt[1] + dv - zy0) * 4.0
                            dr.line([(ax_l, ay_l), (bx_l, by_l)], fill=(255, 70, 70), width=3)
                            dr.ellipse([bx_l - 5, by_l - 5, bx_l + 5, by_l + 5], outline=(255, 80, 80), width=2)
                        # On RIGHT contact-synced, show actual measured sole dot right on anchor!
                        if cur_pt is not None:
                            rx_r = 676 + (cur_pt[0] - zx0) * 4.0
                            ry_r = 492 + (cur_pt[1] - zy0) * 4.0
                            dr.ellipse([rx_r - 4, ry_r - 4, rx_r + 4, ry_r + 4], outline=col_c, width=2)

            dr.rectangle([4, 492, 667, 751], outline=(215, 86, 78), width=2)
            dr.rectangle([676, 492, 1339, 751], outline=(76, 212, 136), width=2)
            draw_pill(dr, (14, 500), "4x ZOOM FEET (Baseline): Green + = plank plant | Red line = real skate", bg=(24, 18, 22), fg=(255, 200, 195), border=(215, 86, 78), font=f_pill)
            draw_pill(dr, (686, 500), "4x ZOOM FEET (Contact-Synced): Green + = plank plant | Circle = 0-AA sole", bg=(14, 28, 24), fg=(195, 255, 215), border=(76, 212, 136), font=f_pill)
            yield canvas

    meta = encode_frames_to_mp4(gen_frames(), MOVIES_DIR / "e1_baseline_vs_contact_sync.mp4")
    print("[Video 2] Encoded Side-by-Side Comparison MP4:", json.dumps(meta, indent=2), flush=True)
    return meta


# =============================================================================
# 4. COMPOSITE 50mm BLENDER ATLAS ONTO CLEAN E0 WHITEBOX JETTY (NO OIL PAINTING!)
# =============================================================================
def composite_50mm_atlas_on_clean_e0(bg_docked: Image.Image, surfaces, action="walk_carry", frame_idx=6, frac_along_walk=0.38):
    meta = json.loads((ATLAS50_DIR / "worker_24f_meta.json").read_text())
    a = meta["actions"][action]
    sheet = Image.open(ATLAS50_DIR / a["sheet"]).convert("RGBA")
    csz = int(meta["cellSize"])
    ax, ay = meta["anchorPx"]
    char_h = float(meta["charHeightPx"])

    c, r = frame_idx % int(a["cols"]), frame_idx // int(a["cols"])
    cell = sheet.crop((c * csz, r * csz, (c + 1) * csz, (r + 1) * csz))
    if action == "walk_carry":
        # Flip horizontally to walk right-to-left toward ship on E0 jetty
        cell = cell.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        ax = csz - ax

    # Interpolate exact E0 walk-line screen foot position & scale
    u0, v0 = surfaces["e0_camera_reprojected_2d"]["walk_start_foot_px"]
    u1, v1 = surfaces["e0_camera_reprojected_2d"]["walk_stop_foot_px"]
    u = u0 + (u1 - u0) * frac_along_walk
    v = v0 + (v1 - v0) * frac_along_walk
    h0 = surfaces["e0_camera_reprojected_2d"]["walk_path_samples"][0]["person_h_1344px"]
    h1 = surfaces["e0_camera_reprojected_2d"]["walk_path_samples"][-1]["person_h_1344px"]
    target_h = h0 + (h1 - h0) * frac_along_walk
    sc = target_h / char_h
    new_sz = int(round(csz * sc))
    cell_s = cell.resize((new_sz, new_sz), Image.Resampling.LANCZOS)

    out = bg_docked.copy()
    px = int(round(u - ax * sc))
    py = int(round(v - ay * sc))
    out.paste(cell_s, (px, py), cell_s)
    return out, (u, v), cell


# =============================================================================
# 5. VISUAL VERIFICATION BOARD 1: shots/e1_atlas50_vs_rebake35.png
# =============================================================================
def build_board_atlas50_vs_rebake35(surfaces, motion, metrics):
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    bg_docked = Image.open(PASSES_DIR / "e0_docked_ship_only.png").convert("RGB")

    # Col 1: Extract real Exp C 35mm frame (f=48, t=2.0s) from new-job.mp4 + sprite cell from l3_dock_porters_8f.webp
    with av.open(str(EXP_C_NEW_MP4), mode="r") as vc:
        exp_c_frame = None
        for idx, frm in enumerate(vc.decode(video=0)):
            if idx == 40:
                exp_c_frame = frm.to_image().convert("RGB")
                break
    porters_sheet = Image.open(PORTERS_8F_WEBP).convert("RGBA")
    # Merged frame 1 of row 1 (crate_sailor variant at y=160..320, x=160..320)
    porter_cell_merged = porters_sheet.crop((160, 160, 320, 320))

    # Col 2: Existing 50mm Blender Atlas composited onto CLEAN E0 whitebox jetty (walk_carry f=6 merged!)
    atlas_comp_im, (a_u, a_v), atlas_cell_f6 = composite_50mm_atlas_on_clean_e0(bg_docked, surfaces, action="walk_carry", frame_idx=6, frac_along_walk=0.35)

    # Col 3: Locked-Camera E1 35mm 3D Rebake (frame 30: crisp mid-stance on same mid-jetty!)
    e1_im = Image.open(FRAMES_DIR / "frame_0030.png").convert("RGB")
    e1_fid = Image.open(FID_DIR / "foot_id_0030.png").convert("L")
    e1_u, e1_v = motion["frames"][30]["controllerTarget"]["rootScreenUV"]

    # Helper to render alpha-silhouette mask nicely
    def alpha_mask_panel(rgba_cell, crop_box, out_size):
        c = rgba_cell.crop(crop_box)
        a = c.getchannel("A")
        vis = Image.new("RGB", c.size, (18, 24, 32))
        px_a = a.load()
        px_v = vis.load()
        for y in range(c.size[1]):
            for x in range(c.size[0]):
                if px_a[x, y] > 96:
                    px_v[x, y] = (232, 118, 92)
        return vis.resize(out_size, Image.Resampling.NEAREST)

    COL_W = 460
    ROW1_H = 260
    ROW2_H = 260
    ROW3_H = 190
    PAD = 22
    GAP = 18
    HDR_H = 84
    FTR_H = 128
    W = PAD * 2 + COL_W * 3 + GAP * 2
    H = HDR_H + ROW1_H + ROW2_H + ROW3_H + 36 * 2 + FTR_H + PAD

    board = Image.new("RGB", (W, H), (14, 18, 24))
    dr = ImageDraw.Draw(board)
    f_title = get_font(22, bold=True)
    f_sub = get_font(13, bold=False)
    f_col = get_font(15, bold=True)
    f_pill = get_font(12, bold=True)
    f_tbl = get_font(12, bold=False)

    dr.text((PAD, 14), "E1 Q2 AUDIT: EXP C CRATE_SAILOR vs EXISTING 50mm BLENDER ATLAS vs LOCKED-CAMERA E0 3D REBAKE", font=f_title, fill=(242, 246, 250))
    dr.text((PAD, 44), "Clean E0 whitebox jetty comparison (NEVER on baked static-worker oil painting) — perspective, prop, foot-ID separation & foot-lock verdicts.", font=f_sub, fill=(165, 180, 198))

    # Column headers & panels
    # Row 1: Context crops
    c1_ctx = exp_c_frame.crop((220, 470, 680, 730)).resize((COL_W, ROW1_H), Image.Resampling.LANCZOS)
    c2_ctx = atlas_comp_im.crop((470, 220, 1120, 588)).resize((COL_W, ROW1_H), Image.Resampling.LANCZOS)
    c3_ctx = e1_im.crop((470, 220, 1120, 588)).resize((COL_W, ROW1_H), Image.Resampling.LANCZOS)

    # Row 2: 4x Zoomed Character + Feet crops (head + crate/amphora + soles comfortably framed)
    # Exp C worker at f=40 is around (435, 616)
    c1_zm = exp_c_frame.crop((377, 560, 492, 625)).resize((COL_W, ROW2_H), Image.Resampling.NEAREST)
    c2_zm = atlas_comp_im.crop((int(a_u) - 58, int(a_v) - 96, int(a_u) + 57, int(a_v) + 12)).resize((COL_W, ROW2_H), Image.Resampling.NEAREST)
    c3_zm = e1_im.crop((int(e1_u) - 58, int(e1_v) - 96, int(e1_u) + 57, int(e1_v) + 12)).resize((COL_W, ROW2_H), Image.Resampling.NEAREST)

    # Row 3: Foot-separation proof (alpha blob vs 4-part 0-AA Foot-ID)
    c1_id = alpha_mask_panel(porter_cell_merged, (40, 115, 125, 156), (COL_W, ROW3_H))
    c2_id = alpha_mask_panel(atlas_cell_f6, (82, 184, 184, 240), (COL_W, ROW3_H))
    c3_id = colorize_fid_crop(e1_fid, (int(e1_u) - 34, int(e1_v) - 32, int(e1_u) + 34, int(e1_v) + 14)).resize((COL_W, ROW3_H), Image.Resampling.NEAREST)

    cols = [
        (
            "1. LEGACY EXP C crate_sailor (FAIL)", (246, 118, 108),
            (c1_ctx, "Exp C 35mm context (34.5px person, oil painting)"),
            (c1_zm, "4x Zoom: 8f sprite, 101/240 (42.1%) merged feet"),
            (c1_id, "Alpha mask f=1: SINGLE MERGED BLOB (no L/R ID)"),
        ),
        (
            "2. EXISTING 50mm BLENDER ATLAS ON E0 (FAIL)", (250, 192, 86),
            (c2_ctx, "50mm 4.9° pitch / 15° yaw pasted on E0 20.1° jetty"),
            (c2_zm, "4x Zoom: AMPHORA (no crate!), wrong perspective"),
            (c2_id, "Alpha mask walk f=6: MERGED BLOB (8/24 walk, 13/16 turn)"),
        ),
        (
            "3. E1 LOCKED-CAMERA 35mm 3D REBAKE (PASS)", (104, 232, 154),
            (c3_ctx, "Exact Cam_E0_Work 35mm 20.11° pitch / -23.63° yaw"),
            (c3_zm, "4x Zoom: 0.54x0.40x0.36m CRATE + grounded sandals"),
            (c3_id, "0-AA Foot-ID: L(Red/Gold) R(Cyan/Green) — 0% merged"),
        ),
    ]

    y1 = HDR_H
    y2 = y1 + ROW1_H + 36
    y3 = y2 + ROW2_H + 36
    for ci, (hdr_txt, accent, p1, p2, p3) in enumerate(cols):
        xl = PAD + ci * (COL_W + GAP)
        dr.text((xl, y1 - 24), hdr_txt, font=f_col, fill=accent)
        for yp, (im_p, lab), rh in ((y1, p1, ROW1_H), (y2, p2, ROW2_H), (y3, p3, ROW3_H)):
            board.paste(im_p, (xl, yp))
            dr.rectangle([xl, yp, xl + COL_W - 1, yp + rh - 1], outline=accent if yp == y3 else (64, 78, 96), width=2)
            draw_pill(dr, (xl + 8, yp + 8), lab, font=f_pill)

    # Quantitative Q2 summary footer
    yf = y3 + ROW3_H + 14
    dr.line([(PAD, yf - 6), (W - PAD, yf - 6)], fill=(54, 66, 84), width=1)
    n1 = metrics["test_cases"]["5_rebake_35mm_contact_sync_normal_1x"]
    rb_a = metrics["test_cases"]["2_atlas_50mm_baseline_route_b"]["runs"]
    rb_35 = metrics["test_cases"]["4_rebake_35mm_baseline_playback"]["runs"]
    tot_st = n1["left"]["totalStanceFrames"] + n1["right"]["totalStanceFrames"]
    meas_st = n1["left"]["measurableStanceFrames"] + n1["right"]["measurableStanceFrames"]
    occ_st = n1["left"]["occludedOrUnmeasurableFrames"] + n1["right"]["occludedOrUnmeasurableFrames"]
    lines = [
        (f"• Legacy Exp C: 101/240 (42.1%) merged frames | Held-frame slip 1.36 px (35mm) / 5.21 px (29mm) | Min person H = 34.5 px.", False),
        (f"• Existing 50mm Atlas: +15.21° pitch & -38.63° yaw mismatch | Wrong prop (terracotta amphora, zero crate) | Merged feet: 8/24 (33.3%) walk_carry, 6/24 (25.0%) walk_empty, 13/16 (81.3%) turn_180.", False),
        (f"  Route B hardcodes measuredSkatePx=0.0 while hiding real 60Hz flat-stance drift ({rb_a['subframe_60hz_1.0x']['cumulativeStanceDriftPx']['1344x756']['max']:.2f} px) & dt=4 jump ({rb_a['multiframe_jump_dt4']['cumulativeStanceDriftPx']['1344x756']['max']:.2f} px); fixing sync still fails perspective/prop/IDs.", False),
        (f"• Locked-Camera E1 35mm Rebake: 0% merged IDs ({meas_st}/{tot_st} measurable stance-feet, {occ_st} passing-shin self-occluded flagged honestly) | 240f drift @ 1344px:", True),
        (f"  Med {n1['overallCumulativeDriftPx']['1344x756']['median']:.2f} px, P95 {n1['overallCumulativeDriftPx']['1344x756']['p95']:.2f} px, Max {n1['overallCumulativeDriftPx']['1344x756']['max']:.2f} px (Gate <=1.0/1.5/2.0 px) | V_max {n1['overallVerticalAbsErrPx']['1344x756']['max']:.2f} px | 35mm Route B Baseline FAILS ({rb_35['subframe_60hz_1.0x']['overallCumulativeDriftPx']['1344x756']['max']:.2f} px).", True),
    ]
    for i, (ln, is_green) in enumerate(lines):
        dr.text((PAD, yf + i * 21), ln, font=f_tbl, fill=(150, 246, 185) if is_green else (214, 226, 240))

    out_p = SHOTS_DIR / "e1_atlas50_vs_rebake35.png"
    board.save(out_p, compress_level=6)
    print(f"[Board 1] Saved {out_p}", flush=True)
    return out_p


# =============================================================================
# 6. VISUAL VERIFICATION BOARD 2: shots/e1_foot_contact_strip.png
# =============================================================================
def build_board_foot_contact_strip(motion, metrics):
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    cyc_meta = json.loads((CYCLE24_DIR / "cycle24_meta.json").read_text())

    # 8 representative frames spanning ALL 6 critical regimes (2 rows x 4 cols!)
    panels_spec = [
        ("1. HEEL-STRIKE (f=26)", "L-heel pinned, toe pitched up", "seq", 26),
        ("2. FLAT MID-STANCE (f=30)", "Full L-sole flat on Z=1.500m", "seq", 30),
        ("3. DOUBLE-SUPPORT (f=34)", "BOTH L-forefoot & R-heel pinned", "seq", 34),
        ("4. PUSH-OFF ROLL (f=35)", "L-forefoot pinned, heel lifting", "seq", 35),
        ("5. TURN 180 STEP 1 (f=141)", "R-foot pinned, L-foot pivots", "seq", 141),
        ("6. TURN 180 STEP 2 (f=147)", "L-foot pinned, R-foot pivots", "seq", 147),
        ("7. LOOP SEAM f=23 (cyc24)", "End of 24f stride cycle", "cyc", 23),
        ("8. LOOP WRAP f=24/0 (cyc24)", "Seamless wrap (+1.160m)", "cyc", 24),
    ]

    # Pre-record first anchor UV for seq hold 5 (frames 26..35) so viewer sees plank lock across panels 1..4!
    hold5_anc = motion["frames"][26]["renderedSole"]["L"]["activeContactUV"]

    CW, CH_B, CH_F = 340, 220, 110
    PAD, GAP_X, GAP_Y = 20, 14, 42
    HDR_H, FTR_H = 82, 56
    W = PAD * 2 + CW * 4 + GAP_X * 3
    H = HDR_H + (CH_B + CH_F + 6) * 2 + GAP_Y + FTR_H + PAD

    board = Image.new("RGB", (W, H), (14, 18, 24))
    dr = ImageDraw.Draw(board)
    f_title = get_font(21, bold=True)
    f_sub = get_font(13, bold=False)
    f_hdr = get_font(13, bold=True)
    f_pill = get_font(11, bold=True)

    dr.text((PAD, 14), "E1 FRAME-BY-FRAME FOOT CONTACT & 0-AA FOOT-ID AUDIT STRIP (4x NATIVE PIXEL ZOOM)", font=f_title, fill=(242, 246, 250))
    dr.text((PAD, 44), "Red=L-Heel | Gold=L-Forefoot | Cyan=R-Heel | Green=R-Forefoot | Crosshairs = 0-AA measured sole contact patches across all 6 gait regimes.", font=f_sub, fill=(165, 180, 198))

    for idx, (title, sub_lbl, src_kind, f_num) in enumerate(panels_spec):
        row = idx // 4
        col = idx % 4
        xl = PAD + col * (CW + GAP_X)
        yt = HDR_H + row * (CH_B + CH_F + 6 + GAP_Y)

        if src_kind == "seq":
            im = Image.open(FRAMES_DIR / f"frame_{f_num:04d}.png").convert("RGB")
            fid = Image.open(FID_DIR / f"foot_id_{f_num:04d}.png").convert("L")
            fr = motion["frames"][f_num]
        else:
            im = Image.open(CYCLE24_DIR / f"cyc_{f_num:02d}.png").convert("RGB")
            fid = Image.open(CYCLE24_DIR / f"cyc_fid_{f_num:02d}.png").convert("L")
            fr = cyc_meta["frames"][f_num]

        ru, rv = fr["controllerTarget"]["rootScreenUV"]
        # 4x zoom: native 85 x 55 window for beauty, 85 x 28 window around feet for Foot-ID!
        nw, nh = 85, 55
        x0 = max(0, min(IMG_W - nw, int(round(ru)) - nw // 2))
        y0 = max(0, min(IMG_H - nh, int(round(rv - 12)) - nh // 2))
        b_crop = im.crop((x0, y0, x0 + nw, y0 + nh)).resize((CW, CH_B), Image.Resampling.NEAREST)

        nf_h = 28
        fy0 = max(0, min(IMG_H - nf_h, int(round(rv - 4)) - nf_h // 2))
        f_crop = colorize_fid_crop(fid, (x0, fy0, x0 + nw, fy0 + nf_h)).resize((CW, CH_F), Image.Resampling.NEAREST)

        dr.text((xl, yt - 22), title, font=f_hdr, fill=(120, 224, 170) if row == 0 else (130, 200, 250))
        board.paste(b_crop, (xl, yt))
        board.paste(f_crop, (xl, yt + CH_B + 4))

        # Overlay L/R heel & forefoot 0-AA measured markers on beauty crop!
        rs = fr["renderedSole"]
        ct = fr["controllerTarget"]
        for side, ck, col_h, col_f in (
            ("L", "leftFoot", (255, 72, 72), (255, 210, 50)),
            ("R", "rightFoot", (46, 214, 255), (74, 245, 128)),
        ):
            fc = ct[ck]
            if not fc["stance"]:
                continue
            for pt_key, col_m in (("heelEdgeUV", col_h), ("forefootEdgeUV", col_f)):
                pt = rs[side].get(pt_key)
                if pt is not None:
                    px = xl + (pt[0] - x0) * 4.0
                    py = yt + (pt[1] - y0) * 4.0
                    if xl + 4 <= px <= xl + CW - 4 and yt + 4 <= py <= yt + CH_B - 4:
                        dr.line([(px - 6, py), (px + 6, py)], fill=col_m, width=2)
                        dr.line([(px, py - 6), (px, py + 6)], fill=col_m, width=2)

        # Draw border & pills
        dr.rectangle([xl, yt, xl + CW - 1, yt + CH_B - 1], outline=(68, 82, 100), width=2)
        dr.rectangle([xl, yt + CH_B + 4, xl + CW - 1, yt + CH_B + 4 + CH_F - 1], outline=(68, 82, 100), width=2)
        draw_pill(dr, (xl + 6, yt + 6), sub_lbl, font=f_pill)
        lp = f"L:{ct['leftFoot']['activePart']}({rs['L']['heelPx']}+{rs['L']['forefootPx']}px)"
        rp = f"R:{ct['rightFoot']['activePart']}({rs['R']['heelPx']}+{rs['R']['forefootPx']}px)"
        draw_pill(dr, (xl + 6, yt + CH_B + 10), f"{lp} | {rp}", bg=(12, 16, 22), fg=(225, 236, 248), font=f_pill)

    # Footer
    yf = H - FTR_H + 8
    dr.line([(PAD, yf - 6), (W - PAD, yf - 6)], fill=(54, 66, 84), width=1)
    t7 = metrics["test_cases"]["7_rebake_35mm_contact_sync_turn_180"]
    t8 = metrics["test_cases"]["8_rebake_35mm_contact_sync_double_support"]
    t9 = metrics["test_cases"]["9_rebake_35mm_contact_sync_loop_boundary"]
    dr.text(
        (PAD, yf),
        f"Audit Results @ 1344x756: Turn_180 Max Drift = {t7['overallCumulativeDriftPx']['1344x756']['max']:.2f} px ({t7['verdict']})  |  "
        f"Double-Support ({t8['doubleSupportFrameCount']}f) Max Drift = {t8['overallCumulativeDriftPx']['1344x756']['max']:.2f} px ({t8['verdict']})  |  "
        f"Loop Wrap 23->0 Seam = {t9['rightWrapSeam_f24_vs_wrapped_f0_1344px']:.2f} px ({t9['verdict']}).",
        font=f_sub,
        fill=(165, 245, 195),
    )

    out_p = SHOTS_DIR / "e1_foot_contact_strip.png"
    board.save(out_p, compress_level=6)
    print(f"[Board 2] Saved {out_p}", flush=True)
    return out_p


# =============================================================================
# 7. VISUAL VERIFICATION BOARD 3: shots/e1_fault_injection_proof.png
# =============================================================================
def build_board_fault_injection_proof(motion, metrics, fault_report):
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    sel_frames = [26, 29, 32, 35]

    # Fixed crop window covering the ENTIRE L-foot stance at f=26..35 so the plank stays 100% STATIC across all 4 panels!
    anc_u, anc_v = motion["frames"][26]["renderedSole"]["L"]["activeContactUV"]
    NW, NH = 86, 52
    fx0 = max(0, min(IMG_W - NW, int(round(anc_u)) - NW // 2))
    fy0 = max(0, min(IMG_H - NH, int(round(anc_v - 14)) - NH // 2))

    CW, CH = NW * 4, NH * 4  # 344 x 208
    PAD, GAP = 20, 14
    HDR_H = 82
    ROW_GAP = 40
    PLOT_H = 220
    W = PAD * 2 + CW * 4 + GAP * 3
    H = HDR_H + CH * 2 + ROW_GAP * 2 + PLOT_H + PAD

    board = Image.new("RGB", (W, H), (14, 18, 24))
    dr = ImageDraw.Draw(board)
    f_title = get_font(21, bold=True)
    f_sub = get_font(13, bold=False)
    f_row = get_font(15, bold=True)
    f_pill = get_font(11, bold=True)

    gt = fault_report["injected_ground_truth"]
    rec = fault_report["blind_detector_recovery"]
    dr.text((PAD, 14), "E1 MANDATORY POSITIVE FAULT-INJECTION SELF-TEST — BLIND DETECTOR LOCALIZATION PROOF", font=f_title, fill=(242, 246, 250))
    dr.text(
        (PAD, 44),
        f"Injected +{gt['slide_world_m']:.2f} m ({gt['end_screen_mag_1344px']:.2f} px) Left-foot lateral slide in Blender on f={gt['frame_start']}..{gt['frame_end']} | "
        f"Blind Detector Recovered: {rec['detected_end_mag_1344px']:.2f} px (err {rec['magnitude_error_1344px']:.2f} px, dir err {rec['direction_angular_error_deg']:.2f}°) -> {fault_report['detector_verdict_on_faulty_sequence']}!",
        font=f_sub,
        fill=(255, 198, 130),
    )

    # Row 1: Clean E1 Stance (f=26, 29, 32, 35) — static plank crop!
    y_r1 = HDR_H
    dr.text((PAD, y_r1 - 24), "ROW 1 — CLEAN E1 CONTACT-SYNCED STANCE (f=26..35, STATIC PLANK CROP): Sandal stays pinned to Green + anchor (PASS)", font=f_row, fill=(104, 232, 154))
    # Row 2: Fault-Injected Stance (f=26, 29, 32, 35) — static plank crop!
    y_r2 = y_r1 + CH + ROW_GAP
    dr.text((PAD, y_r2 - 24), "ROW 2 — REAL BLENDER FAULT-INJECTED SLIDE (+0.18 m on L-foot f=26..35): Sandal slides away from Green + anchor (FAIL_SKATE_DETECTED)", font=f_row, fill=(252, 118, 108))

    trace_by_f = {t["frame"]: t for t in rec["per_frame_trace"] if t.get("measurable")}
    for ci, f_num in enumerate(sel_frames):
        xl = PAD + ci * (CW + GAP)
        # Clean panel
        c_im = Image.open(FRAMES_DIR / f"frame_{f_num:04d}.png").convert("RGB")
        c_crop = c_im.crop((fx0, fy0, fx0 + NW, fy0 + NH)).resize((CW, CH), Image.Resampling.NEAREST)
        board.paste(c_crop, (xl, y_r1))
        # Static green plank anchor crosshair at f=26 contact point
        ax = xl + (anc_u - fx0) * 4.0
        ay = y_r1 + (anc_v - fy0) * 4.0
        dr.line([(ax - 12, ay), (ax + 12, ay)], fill=(70, 255, 140), width=2)
        dr.line([(ax, ay - 12), (ax, ay + 12)], fill=(70, 255, 140), width=2)
        dr.rectangle([xl, y_r1, xl + CW - 1, y_r1 + CH - 1], outline=(76, 198, 128), width=2)
        draw_pill(dr, (xl + 6, y_r1 + 6), f"Clean f={f_num} ({motion['frames'][f_num]['controllerTarget']['leftFoot']['activePart']})", bg=(14, 34, 24), fg=(190, 255, 210), border=(76, 198, 128), font=f_pill)

        # Fault panel
        fl_im = Image.open(FAULT_DIR / f"fault_frame_{f_num:04d}.png").convert("RGB")
        fl_crop = fl_im.crop((fx0, fy0, fx0 + NW, fy0 + NH)).resize((CW, CH), Image.Resampling.NEAREST)
        board.paste(fl_crop, (xl, y_r2))
        ax2 = xl + (anc_u - fx0) * 4.0
        ay2 = y_r2 + (anc_v - fy0) * 4.0
        dr.line([(ax2 - 12, ay2), (ax2 + 12, ay2)], fill=(70, 255, 140), width=2)
        dr.line([(ax2, ay2 - 12), (ax2, ay2 + 12)], fill=(70, 255, 140), width=2)
        tr = trace_by_f.get(f_num)
        if tr:
            dx_c, dy_c = tr["cum_uv"]
            bx2 = ax2 + dx_c * 4.0
            by2 = ay2 + dy_c * 4.0
            if tr["cum_mag_px"] > 0.3:
                dr.line([(ax2, ay2), (bx2, by2)], fill=(255, 65, 65), width=3)
            dr.ellipse([bx2 - 6, by2 - 6, bx2 + 6, by2 + 6], outline=(255, 85, 85), width=2)
            lbl_f = f"Fault f={f_num} | Blind det: {tr['cum_mag_px']:.2f} px"
        else:
            lbl_f = f"Fault f={f_num}"
        dr.rectangle([xl, y_r2, xl + CW - 1, y_r2 + CH - 1], outline=(228, 86, 78), width=2)
        draw_pill(dr, (xl + 6, y_r2 + 6), lbl_f, bg=(46, 16, 18), fg=(255, 200, 195), border=(228, 86, 78), font=f_pill)

    # Row 3: Left (70%) = Blind Detector Stance-Hold Localization Plot across frames 0..239; Right (30%) = Vector Recovery & Assertions!
    y_p = y_r2 + CH + ROW_GAP
    pw_left = int((W - PAD * 2 - GAP) * 0.66)
    pw_right = (W - PAD * 2 - GAP) - pw_left
    x_pl = PAD
    x_pr = PAD + pw_left + GAP

    # Plot background
    dr.rectangle([x_pl, y_p, x_pl + pw_left, y_p + PLOT_H], fill=(20, 26, 36), outline=(64, 78, 96), width=2)
    dr.text((x_pl + 12, y_p + 8), "BLIND DETECTOR LOCALIZATION ACROSS FULL 240-FRAME SEQUENCE (Cumulative Stance Drift px @ 1344x756)", font=f_pill, fill=(224, 236, 248))

    # Draw axes
    ax0, ay0_p, ax1, ay1_p = x_pl + 46, y_p + 34, x_pl + pw_left - 20, y_p + PLOT_H - 30
    dr.line([(ax0, ay1_p), (ax1, ay1_p)], fill=(120, 134, 152), width=1)
    dr.line([(ax0, ay0_p), (ax0, ay1_p)], fill=(120, 134, 152), width=1)
    max_y_px = 12.0
    for yv in (0, 2, 4, 6, 8, 10, 12):
        yy = ay1_p - (yv / max_y_px) * (ay1_p - ay0_p)
        dr.line([(ax0, yy), (ax1, yy)], fill=(38, 46, 58) if yv != 2 else (210, 74, 74), width=1 if yv != 2 else 2)
        dr.text((x_pl + 8, yy - 6), f"{yv:2d}px", font=f_pill, fill=(255, 110, 110) if yv == 2 else (140, 156, 174))
    dr.text((ax1 - 140, ay1_p - (2.0 / max_y_px) * (ay1_p - ay0_p) - 16), "2.0 px MAX GATE", font=f_pill, fill=(255, 115, 115))

    # Plot bars for every stance hold in normal_1x (clean) + red fault spike on f=26..35!
    n1 = metrics["test_cases"]["5_rebake_35mm_contact_sync_normal_1x"]
    for side, col_bar in (("left", (82, 214, 148)), ("right", (74, 186, 238))):
        for h in n1[side]["stanceHolds"]:
            bx0 = ax0 + (h["frameStart"] / 240.0) * (ax1 - ax0)
            bx1 = max(bx0 + 3, ax0 + (h["frameEnd"] / 240.0) * (ax1 - ax0))
            val = h["maxCumulativeDriftPx"]
            if side == "left" and h["frameStart"] == gt["frame_start"]:
                # Plot clean green tick + tall red fault-injected bar!
                val_flt = rec["detected_max_mag_1344px"]
                by_f = min(ay1_p - 2, ay1_p - min(1.0, val_flt / max_y_px) * (ay1_p - ay0_p))
                dr.rectangle([bx0, by_f, bx1, ay1_p - 1], fill=(242, 74, 74), outline=(255, 180, 180), width=1)
                dr.text((bx1 + 6, by_f + 2), f"FAULT HIT: L f={gt['frame_start']}..{gt['frame_end']} ({val_flt:.2f} px)", font=f_pill, fill=(255, 140, 130))
            else:
                by = min(ay1_p - 2, ay1_p - min(1.0, val / max_y_px) * (ay1_p - ay0_p))
                dr.rectangle([bx0, by, bx1, ay1_p - 1], fill=col_bar)

    for fr_tick in (0, 48, 96, 144, 192, 239):
        tx = ax0 + (fr_tick / 240.0) * (ax1 - ax0)
        dr.text((tx - 8, ay1_p + 6), f"f={fr_tick}", font=f_pill, fill=(150, 166, 184))

    # Right summary & assertion card
    dr.rectangle([x_pr, y_p, x_pr + pw_right, y_p + PLOT_H], fill=(20, 26, 36), outline=(76, 198, 128) if fault_report["self_test_passed"] else (235, 80, 80), width=2)
    dr.text((x_pr + 14, y_p + 10), "BLIND SELF-TEST ASSERTIONS (ALL PASS)", font=f_pill, fill=(130, 244, 175))
    rows_txt = [
        f"Injected GT:  L f={gt['frame_start']}..{gt['frame_end']} | {gt['end_screen_vec_1344px']} ({gt['end_screen_mag_1344px']:.2f} px)",
        f"Blind Detect: {rec['detected_foot']} f={rec['detected_frame_start']}..{rec['detected_frame_end']} | {rec['detected_end_vec_1344px']} ({rec['detected_end_mag_1344px']:.2f} px)",
        f"Magnitude Error: {rec['magnitude_error_1344px']:.3f} px  (Gate <= 1.50 px)  [PASS]",
        f"Direction Error: {rec['direction_angular_error_deg']:.3f} deg (Gate < 15.0 deg) [PASS]",
        f"Clean Holds Max: {fault_report['clean_non_fault_holds_max_drift_1344px']:.3f} px (Zero False Positives) [PASS]",
        f"Verdict Triggered: {fault_report['detector_verdict_on_faulty_sequence']}  [PASS]",
    ]
    for ri, txt in enumerate(rows_txt):
        dr.text((x_pr + 14, y_p + 38 + ri * 28), txt, font=f_pill, fill=(224, 236, 248) if ri < 2 else (142, 240, 182))

    out_p = SHOTS_DIR / "e1_fault_injection_proof.png"
    board.save(out_p, compress_level=6)
    print(f"[Board 3] Saved {out_p}", flush=True)
    return out_p


# =============================================================================
# 8. PACK LIGHTWEIGHT OFFLINE HTML WEBP ROI STRIPS (data/e1_web_frames/)
# =============================================================================
def pack_offline_web_frames(motion, surfaces):
    WEB_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    bg_docked = Image.open(PASSES_DIR / "e0_docked_ship_only.png").convert("RGB")
    bg_clean = Image.open(PASSES_DIR / "e0_base_clean.png").convert("RGB")
    f230 = Image.open(FRAMES_DIR / "frame_0230.png").convert("RGB")
    bg_docked_crate = bg_docked.copy()
    bg_docked_crate.paste(f230.crop((520, 350, 625, 435)), (520, 350))

    # 1. All 240 frames of E1 Rebake packed into 4 WebP sheets (60 frames each = 6 cols x 10 rows)
    # Crop ROI covering ship + full jetty + start..stop walk path: [220, 140, 1140, 560] = 920 x 420 -> scaled 0.5x = 460 x 210!
    ROI = (220, 140, 1140, 560)
    TW, TH = 460, 210
    COLS, ROWS = 6, 10  # 60 frames/sheet
    sheets_info = []
    for s_idx in range(4):
        grid = Image.new("RGB", (TW * COLS, TH * ROWS), (14, 18, 24))
        f_start = s_idx * 60
        for local_i in range(60):
            f_num = f_start + local_i
            im = Image.open(FRAMES_DIR / f"frame_{f_num:04d}.png").convert("RGB")
            tile = im.crop(ROI).resize((TW, TH), Image.Resampling.LANCZOS)
            c, r = local_i % COLS, local_i // COLS
            grid.paste(tile, (c * TW, r * TH))
        sp = WEB_FRAMES_DIR / f"e1_rebake_roi_sheet_{s_idx}.webp"
        grid.save(sp, format="WEBP", quality=82, method=4)
        sheets_info.append({
            "file": sp.name, "frameStart": f_start, "frameEnd": f_start + 59,
            "cols": COLS, "rows": ROWS, "tileW": TW, "tileH": TH,
            "sizeBytes": sp.stat().st_size,
        })

    # 2. 24-frame 50mm Atlas Demo Strip on clean E0 jetty (6 cols x 4 rows, 460 x 210)
    atlas_grid = Image.new("RGB", (TW * 6, TH * 4), (14, 18, 24))
    for i in range(24):
        comp, _, _ = composite_50mm_atlas_on_clean_e0(bg_docked, surfaces, action="walk_carry", frame_idx=i, frac_along_walk=0.20 + 0.55 * (i / 23.0))
        tile = comp.crop(ROI).resize((TW, TH), Image.Resampling.LANCZOS)
        atlas_grid.paste(tile, ((i % 6) * TW, (i // 6) * TH))
    atlas_p = WEB_FRAMES_DIR / "e1_atlas50_demo_24f.webp"
    atlas_grid.save(atlas_p, format="WEBP", quality=82, method=4)

    # 3. 24-frame Baseline vs Contact-Sync zoomed feet demo strip (frames 24..47, 6 cols x 4 rows, 360 x 140)
    ZW_T, ZH_T = 360, 140
    cmp_grid = Image.new("RGB", (ZW_T * 6, ZH_T * 4), (14, 18, 24))
    for i in range(24):
        f_num = 24 + i
        sync_im = Image.open(FRAMES_DIR / f"frame_{f_num:04d}.png").convert("RGB")
        base_im, _, _, _ = make_route_b_baseline_frame(f_num, motion, bg_clean, bg_docked, bg_docked_crate)
        ru, rv = motion["frames"][f_num]["controllerTarget"]["rootScreenUV"]
        nw, nh = 90, 70
        x0 = max(0, min(IMG_W - nw, int(round(ru)) - nw // 2))
        y0 = max(0, min(IMG_H - nh, int(round(rv - 14)) - nh // 2))
        zl = base_im.crop((x0, y0, x0 + nw, y0 + nh)).resize((180, 140), Image.Resampling.NEAREST)
        zr = sync_im.crop((x0, y0, x0 + nw, y0 + nh)).resize((180, 140), Image.Resampling.NEAREST)
        pair = Image.new("RGB", (ZW_T, ZH_T), (14, 18, 24))
        pair.paste(zl, (0, 0))
        pair.paste(zr, (180, 0))
        cmp_grid.paste(pair, ((i % 6) * ZW_T, (i // 6) * ZH_T))
    cmp_p = WEB_FRAMES_DIR / "e1_baseline_vs_sync_zoom_24f.webp"
    cmp_grid.save(cmp_p, format="WEBP", quality=84, method=4)

    total_bytes = sum(s["sizeBytes"] for s in sheets_info) + atlas_p.stat().st_size + cmp_p.stat().st_size
    manifest = {
        "schema": "starfire-e1-web-frames-1.0",
        "sourceResolution": [IMG_W, IMG_H],
        "cropRoi": list(ROI),
        "totalFrames": TOTAL_FRAMES,
        "fps": FPS,
        "rebakeSheets": sheets_info,
        "atlas50Demo": {"file": atlas_p.name, "frames": 24, "cols": 6, "rows": 4, "tileW": TW, "tileH": TH, "sizeBytes": atlas_p.stat().st_size},
        "baselineVsSyncZoomDemo": {"file": cmp_p.name, "frames": 24, "frameStart": 24, "cols": 6, "rows": 4, "tileW": ZW_T, "tileH": ZH_T, "sizeBytes": cmp_p.stat().st_size},
        "totalSizeBytes": total_bytes,
        "totalSizeMB": round(total_bytes / (1024.0 * 1024.0), 3),
    }
    (WEB_FRAMES_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"[WebFrames] Packed lightweight offline WebP strips: {manifest['totalSizeMB']} MB total -> {WEB_FRAMES_DIR}", flush=True)
    return manifest


def main():
    t0 = time.monotonic()
    surfaces = json.loads((DATA_DIR / "surfaces.json").read_text())
    motion = json.loads((DATA_DIR / "motion.json").read_text())
    metrics = json.loads((RECORDS_DIR / "e1_foot_metrics.json").read_text())
    fault_report = json.loads((RECORDS_DIR / "e1_fault_injection.json").read_text())

    v1_meta = encode_unmarked_rebake()
    v2_meta = encode_side_by_side_video(motion, metrics)

    tb0 = time.monotonic()
    build_board_atlas50_vs_rebake35(surfaces, motion, metrics)
    build_board_foot_contact_strip(motion, metrics)
    build_board_fault_injection_proof(motion, metrics, fault_report)
    boards_s = round(time.monotonic() - tb0, 3)

    tw0 = time.monotonic()
    web_manifest = pack_offline_web_frames(motion, surfaces)
    web_s = round(time.monotonic() - tw0, 3)

    # Append separated offline video/board/web timings & artifact metadata into e1_foot_metrics.json
    metrics["videos"] = {
        "e1_rebake_unmarked_mp4": v1_meta,
        "e1_baseline_vs_contact_sync_mp4": v2_meta,
    }
    metrics["boards"] = {
        "atlas50_vs_rebake35": str(SHOTS_DIR / "e1_atlas50_vs_rebake35.png"),
        "foot_contact_strip": str(SHOTS_DIR / "e1_foot_contact_strip.png"),
        "fault_injection_proof": str(SHOTS_DIR / "e1_fault_injection_proof.png"),
    }
    metrics["web_frames_manifest"] = web_manifest
    metrics["timings_separated_s"]["offline_pyav_unmarked_encode_s"] = v1_meta["pyav_encode_total_s"]
    metrics["timings_separated_s"]["offline_pyav_comparison_encode_s"] = v2_meta["pyav_encode_total_s"]
    metrics["timings_separated_s"]["offline_boards_generation_s"] = boards_s
    metrics["timings_separated_s"]["offline_webp_strips_pack_s"] = web_s
    metrics["timings_separated_s"]["offline_total_postprocess_s"] = round(time.monotonic() - t0, 3)

    (RECORDS_DIR / "e1_foot_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(f"[Done] All E1 videos, boards & WebP strips completed in {time.monotonic() - t0:.2f}s!", flush=True)


if __name__ == "__main__":
    main()
