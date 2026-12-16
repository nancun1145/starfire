#!/usr/bin/env python3
"""
Starfire H7 — Tight-ROI Dynamic-Static Layered Compositor, 720p24 MP4 Encoder, and PyAV Decoder Verifier.

Composites pre-rendered lightweight tight-ROI dynamic passes (climber RGBA + contact shadow differential
+ Z-clipped planar water reflection) onto EITHER:
  - H6b Tier C static oil-painted plate (PRIMARY: zero static flicker + museum-grade Style E anchor), OR
  - H6b Tier B static pure-Cycles plate (COMPARISON), OR
  - Dynamic OFF (strictly 0 LSB exact restoration of H6b Tier C!).

Pixels outside the tight dynamic ROI bboxes are NEVER touched -> guaranteed 0 LSB static background stability!
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
H7_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H7_ROOT.parent
H6B_FRAMES = REPO_ROOT / "exp_elevator_h6b/deliverables/frames"

ROI_DIR = H7_ROOT / "deliverables/roi_layers"
KEYFRAMES_DIR = H7_ROOT / "deliverables/keyframes_diag"
FRAMES_OUT_DIR = H7_ROOT / "deliverables/frames"
VIDEOS_DIR = H7_ROOT / "deliverables/videos"
BOARDS_DIR = H7_ROOT / "deliverables/boards"
REPORTS_DIR = H7_ROOT / "deliverables/reports"

SHADOW_STRENGTH = 0.56
SHADOW_TINT = np.array([0.66, 0.77, 0.94], dtype=np.float32)[None, None, :]


def load_static_plate(shot_key: str, plate_tier: str) -> np.ndarray:
    if plate_tier == "tierC":
        p = H6B_FRAMES / f"h6b_{shot_key}_tierC_controlledF2_720p.png"
    elif plate_tier == "tierB":
        p = H6B_FRAMES / f"h6b_{shot_key}_tierB_unmarked_720p.png"
    else:
        raise ValueError(f"Unknown plate_tier: {plate_tier}")
    assert p.exists(), f"Missing read-only H6b static plate: {p}"
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.uint8)


def composite_single_frame(
    static_rgb_u8: np.ndarray,
    frame_rec: Dict[str, object],
    enable_dynamic: bool = True,
    enable_shadow: bool = True,
    enable_refl: bool = True,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Composite tight-ROI dynamic passes onto static_rgb_u8.
    Returns (composited_rgb_u8, dynamic_envelope_bool_mask).
    Every pixel where dynamic_envelope_bool_mask == False is BIT-EXACT identical to static_rgb_u8!
    """
    H, W = static_rgb_u8.shape[:2]
    out = static_rgb_u8.copy()
    dyn_mask = np.zeros((H, W), dtype=bool)
    if not enable_dynamic:
        return out, dyn_mask

    # 1. Dynamic Z-Clipped Planar Water Reflection (strictly inside open-ocean tight ROI)
    r_meta = frame_rec.get("refl_roi")
    if enable_refl and r_meta:
        x0, y0, w, h = r_meta["bbox_xywh"]
        x1, y1 = x0 + w, y0 + h
        refl = np.asarray(Image.open(H7_ROOT / r_meta["file"]).convert("RGBA"), dtype=np.uint8)
        m = refl[..., 3] > 0
        if np.any(m):
            dyn_mask[y0:y1, x0:x1] |= m
            bg = out[y0:y1, x0:x1].astype(np.float32) / 255.0
            a = (refl[..., 3:4].astype(np.float32) / 255.0)
            col = refl[..., :3].astype(np.float32) / 255.0
            bg_d = bg * (1.0 - a * 0.22)
            blended = bg_d * (1.0 - a) + col * a
            blended_u8 = np.rint(np.clip(blended, 0.0, 1.0) * 255.0).astype(np.uint8)
            patch = out[y0:y1, x0:x1]
            patch[m] = blended_u8[m]
            out[y0:y1, x0:x1] = patch

    # 2. Dynamic Contact Shadow Differential (strictly inside sunlit anchor surfaces shaded by climber)
    s_meta = frame_rec.get("shadow_roi")
    if enable_shadow and s_meta:
        x0, y0, w, h = s_meta["bbox_xywh"]
        x1, y1 = x0 + w, y0 + h
        sh_u8 = np.asarray(Image.open(H7_ROOT / s_meta["file"]).convert("L"), dtype=np.uint8)
        m = sh_u8 > 0
        if np.any(m):
            dyn_mask[y0:y1, x0:x1] |= m
            bg = out[y0:y1, x0:x1].astype(np.float32) / 255.0
            s = (sh_u8.astype(np.float32) / 255.0)[..., None]
            darken = 1.0 - s * SHADOW_STRENGTH
            shaded = bg * darken * (1.0 - s * 0.22) + (bg * darken * SHADOW_TINT) * (s * 0.22)
            shaded_u8 = np.rint(np.clip(shaded, 0.0, 1.0) * 255.0).astype(np.uint8)
            patch = out[y0:y1, x0:x1]
            patch[m] = shaded_u8[m]
            out[y0:y1, x0:x1] = patch

    # 3. Dynamic Cycles Style E F1 Climber (3D Holdout occluded by static anchor/truss/collar/tether!)
    c_meta = frame_rec.get("climber_roi")
    if c_meta:
        x0, y0, w, h = c_meta["bbox_xywh"]
        x1, y1 = x0 + w, y0 + h
        clim = np.asarray(Image.open(H7_ROOT / c_meta["file"]).convert("RGBA"), dtype=np.uint8)
        m = clim[..., 3] > 0
        if np.any(m):
            dyn_mask[y0:y1, x0:x1] |= m
            bg = out[y0:y1, x0:x1].astype(np.float32) / 255.0
            a = clim[..., 3:4].astype(np.float32) / 255.0
            col = clim[..., :3].astype(np.float32) / 255.0
            blended = col * a + bg * (1.0 - a)
            blended_u8 = np.rint(np.clip(blended, 0.0, 1.0) * 255.0).astype(np.uint8)
            patch = out[y0:y1, x0:x1]
            patch[m] = blended_u8[m]
            out[y0:y1, x0:x1] = patch

    return out, dyn_mask


def render_keyframe_diag_board() -> None:
    """Build quick visual verification sheets from keyframes_diag/ before running full 96-frame render."""
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    for shot in ["shot1", "shot2"]:
        mpath = KEYFRAMES_DIR / shot / "roi_manifest.json"
        if not mpath.exists():
            continue
        man = json.loads(mpath.read_text(encoding="utf-8"))
        plate_c = load_static_plate(shot, "tierC")
        # Composite all diagnostic keyframes and save individual preview + 1:1 collar zoom sheet
        k_out_dir = KEYFRAMES_DIR / f"{shot}_comp_preview"
        k_out_dir.mkdir(parents=True, exist_ok=True)
        imgs = {}
        for rec in man["frames"]:
            f = rec["frame"]
            comp, _ = composite_single_frame(plate_c, rec, enable_dynamic=True)
            Image.fromarray(comp).save(k_out_dir / f"f{f:03d}_on_tierC.png")
            imgs[f] = comp

        # Build 2x3 contact strip + 1:1 center collar/launch crops for quick visual QA!
        crop_frames = [f for f in [0, 15, 36, 42, 45, 56] if f in imgs]
        cw, ch = 360, 420
        cx = 702 if shot == "shot1" else 625
        cy = 445 if shot == "shot1" else 340
        x0 = max(0, min(1280 - cw, cx - cw // 2))
        y0 = max(0, min(720 - ch, cy - ch // 2))
        sheet = Image.new("RGB", (cw * 3 + 24, ch * 2 + 64), (14, 19, 30))
        draw = ImageDraw.Draw(sheet)
        for idx, f in enumerate(crop_frames):
            col_i, row_i = idx % 3, idx // 3
            crop_im = Image.fromarray(imgs[f][y0 : y0 + ch, x0 : x0 + cw])
            px = 6 + col_i * (cw + 6)
            py = 30 + row_i * (ch + 28)
            sheet.paste(crop_im, (px, py))
            draw.text((px + 6, py - 20), f"{shot} f{f:03d} (1:1 crop on H6b Tier C)", fill=(235, 210, 140))
        sheet.save(KEYFRAMES_DIR / f"diag_1to1_{shot}_keyframes.png")
        print(f"[H7 Diag] Saved {KEYFRAMES_DIR / f'diag_1to1_{shot}_keyframes.png'}")


def encode_mp4_from_frames(frames_rgb: List[np.ndarray], out_mp4: Path, fps: int = 24, crf: int = 18) -> Dict[str, object]:
    """Encode unmarked 720p24 MP4 via libx264 CRF 18 +faststart and independently decode-verify with PyAV."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    H, W = frames_rgb[0].shape[:2]
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-crf", str(crf), "-preset", "slow",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for fr in frames_rgb:
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    rc = proc.wait()
    assert rc == 0, f"ffmpeg failed with exit code {rc} for {out_mp4}"

    # Independent PyAV decode verification!
    decoded_count = 0
    w_dec, h_dec = 0, 0
    pix_fmt = ""
    codec_name = ""
    fps_avg = 0.0
    first_pts_s = None
    last_pts_s = None
    with av.open(str(out_mp4)) as container:
        vstream = container.streams.video[0]
        codec_name = vstream.codec_context.name
        pix_fmt = vstream.codec_context.pix_fmt
        fps_avg = float(vstream.average_rate) if vstream.average_rate else 0.0
        for frame in container.decode(video=0):
            if decoded_count == 0:
                w_dec, h_dec = frame.width, frame.height
                first_pts_s = float(frame.time) if frame.time is not None else 0.0
            last_pts_s = float(frame.time) if frame.time is not None else 0.0
            decoded_count += 1

    duration_s = round(decoded_count / float(fps), 4)
    verify = {
        "file": str(out_mp4.relative_to(H7_ROOT)),
        "bytes": int(out_mp4.stat().st_size),
        "pyav_decoded_frames": decoded_count,
        "expected_frames": len(frames_rgb),
        "width": w_dec,
        "height": h_dec,
        "fps_avg": round(fps_avg, 4),
        "duration_s": duration_s,
        "codec": codec_name,
        "pix_fmt": pix_fmt,
        "faststart_moov_before_mdat": out_mp4.read_bytes()[:4096].find(b"moov") != -1,
        "pyav_verify_pass": bool(
            decoded_count == len(frames_rgb)
            and w_dec == W
            and h_dec == H
            and abs(fps_avg - fps) < 0.01
            and codec_name == "h264"
            and pix_fmt == "yuv420p"
        ),
    }
    assert verify["pyav_verify_pass"], f"PyAV verification FAILED: {verify}"
    return verify


def build_all_videos_and_keyframes() -> Dict[str, object]:
    t0 = time.perf_counter()
    FRAMES_OUT_DIR.mkdir(parents=True, exist_ok=True)
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    video_audit: Dict[str, object] = {"schema_version": "1.0.0", "videos": {}, "keyframe_exports": {}}
    key_indices = [0, 15, 25, 36, 40, 42, 45, 55, 62, 75, 85, 95]

    for shot in ["shot1", "shot2"]:
        man = json.loads((ROI_DIR / shot / "roi_manifest.json").read_text(encoding="utf-8"))
        plate_c = load_static_plate(shot, "tierC")
        plate_b = load_static_plate(shot, "tierB")

        frames_c: List[np.ndarray] = []
        frames_b: List[np.ndarray] = []
        exported_keys: List[str] = []

        for rec in man["frames"]:
            f = int(rec["frame"])
            comp_c, _ = composite_single_frame(plate_c, rec, enable_dynamic=True)
            comp_b, _ = composite_single_frame(plate_b, rec, enable_dynamic=True)
            frames_c.append(comp_c)
            frames_b.append(comp_b)
            if f in key_indices:
                p_kc = FRAMES_OUT_DIR / f"h7_{shot}_onTierC_f{f:03d}_720p.png"
                p_kb = FRAMES_OUT_DIR / f"h7_{shot}_onTierB_f{f:03d}_720p.png"
                Image.fromarray(comp_c).save(p_kc)
                Image.fromarray(comp_b).save(p_kb)
                exported_keys.append(str(p_kc.relative_to(H7_ROOT)))

        # Verify dynamic OFF restores static Tier C strictly at 0 LSB!
        off_c, off_mask = composite_single_frame(plate_c, man["frames"][0], enable_dynamic=False)
        assert int(np.abs(off_c.astype(np.int16) - plate_c.astype(np.int16)).max()) == 0
        assert not np.any(off_mask)

        # Primary deliverable: Dynamic B-tier F1 climber on Static Tier C oil-painted anchor (unmarked 720p24 4.00s)
        mp4_c = VIDEOS_DIR / f"h7_{shot}_launch_onTierC_720p24_unmarked.mp4"
        mp4_b = VIDEOS_DIR / f"h7_{shot}_launch_onTierB_720p24_unmarked.mp4"
        vc = encode_mp4_from_frames(frames_c, mp4_c, fps=24, crf=18)
        vb = encode_mp4_from_frames(frames_b, mp4_b, fps=24, crf=18)
        video_audit["videos"][f"{shot}_onTierC"] = vc
        video_audit["videos"][f"{shot}_onTierB"] = vb
        video_audit["keyframe_exports"][shot] = exported_keys
        print(
            f"[H7 Video {shot}] TierC MP4={vc['bytes']:,}B ({vc['pyav_decoded_frames']}f @ {vc['fps_avg']}fps PASS) | "
            f"TierB MP4={vb['bytes']:,}B PASS"
        )

    video_audit["composite_and_encode_wall_s"] = round(time.perf_counter() - t0, 2)
    (REPORTS_DIR / "h7_video_pyav_audit.json").write_text(
        json.dumps(video_audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return video_audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["diag_keyframes", "full_videos"], required=True)
    args = ap.parse_args()
    if args.mode == "diag_keyframes":
        render_keyframe_diag_board()
    else:
        build_all_videos_and_keyframes()


if __name__ == "__main__":
    main()
