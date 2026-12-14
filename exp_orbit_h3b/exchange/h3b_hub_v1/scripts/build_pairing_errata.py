#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 05-H3b)
Step 2: Corrected Pairing Verification & Visual Errata Board (04 P v2 vs 05 O vs 05 K vs 05 Old P Fail).

- Verifies video metadata (fps, frame count, width, height) for all 4 paired videos.
- Verifies exact lossless keyframe parity (using 04's lossless fixed/legacy PNGs & 05's lossless O/K PNGs;
  NEVER infers exact occlusion error from compressed MP4 diffs!).
- Builds a clear visual inspection board at t = 0.3s (fade-in), 3.5s (unaffected baseline),
  7.8s, 8.0s, 8.4s, 8.8s (bore fade-out) showing the hull & narrow gold hoop cleanly without
  counting the shuttle occlusion bugfix as a painterly style gain.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

TOOLS_DIR = Path(__file__).resolve().parent
H3B_DIR = TOOLS_DIR.parent
REPO_ROOT = H3B_DIR.parent
CACHE_DIR = H3B_DIR / ".pinned_inputs"
DELIV_DIR = H3B_DIR / "deliverables"

VID_PV2 = REPO_ROOT / "exp_orbit_h2_compare/exchange/h2_eval_v2/media/videos/P_10s_720p_clean_v2.mp4"
VID_O = CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_O_10s_720p.mp4"
VID_K = CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_K_10s_720p.mp4"
VID_P_OLD = CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_P_10s_720p.mp4"

H2_RENDERS = REPO_ROOT / "exp_orbit_h2_compare/deliverables/fix_v2/renders"
H3_KF = CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/keyframes_and_layers/keyframes"


def probe_video(path: Path) -> Dict:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-count_packets", "-show_entries",
        "stream=width,height,r_frame_rate,nb_read_packets,duration,codec_name",
        "-of", "json", str(path),
    ], text=True)
    st = json.loads(out)["streams"][0]
    return {
        "file": path.name,
        "bytes": path.stat().st_size,
        "codec": st.get("codec_name"),
        "width": int(st["width"]),
        "height": int(st["height"]),
        "r_frame_rate": st.get("r_frame_rate"),
        "frames": int(st.get("nb_read_packets", 0)),
        "duration_s": round(float(st.get("duration", 0.0)), 4),
    }


def read_video_frames(path: Path, indices: List[int]) -> Dict[int, Image.Image]:
    cap = cv2.VideoCapture(str(path))
    wanted = set(indices)
    max_i = max(indices)
    out: Dict[int, Image.Image] = {}
    i = 0
    while i <= max_i:
        ok, bgr = cap.read()
        if not ok:
            break
        if i in wanted:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            out[i] = Image.fromarray(rgb, "RGB")
        i += 1
    cap.release()
    return out


def make_board(tiles: List[Tuple[str, Image.Image]], cols: int, cw: int, ch: int, title: str, exact: bool = False) -> Image.Image:
    rows = (len(tiles) + cols - 1) // cols
    pad, hdr, lbl = 10, 34, 22
    W = pad + cols * (cw + pad)
    H = hdr + pad + rows * (ch + lbl + pad)
    board = Image.new("RGB", (W, H), (10, 14, 24))
    draw = ImageDraw.Draw(board)
    draw.text((pad, 9), title, fill=(242, 232, 212))
    for i, (text, im) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (cw + pad)
        y = hdr + pad + r * (ch + lbl + pad)
        src = im.convert("RGB")
        if not exact and (src.width != cw or src.height != ch):
            src = src.resize((cw, ch), Image.Resampling.LANCZOS)
        board.paste(src, (x, y))
        draw.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(76, 88, 112), width=1)
        draw.text((x + 4, y + ch + 4), text[:56], fill=(215, 222, 236))
    return board


def main() -> None:
    DELIV_DIR.mkdir(parents=True, exist_ok=True)

    meta = {
        "P_v2_04": probe_video(VID_PV2),
        "O_05": probe_video(VID_O),
        "K_05": probe_video(VID_K),
        "P_old_05_fail": probe_video(VID_P_OLD),
    }

    # Check exact lossless keyframes from 04 (fixed vs legacy at t=0.3, 8.0, 8.4s)
    lossless_checks = {}
    for ts_tag in ["t0_3", "t8_0", "t8_4"]:
        p_fix = H2_RENDERS / f"fix_hero_P_720p_fixed_{ts_tag}.png"
        p_leg = H2_RENDERS / f"fix_hero_P_720p_legacy_{ts_tag}.png"
        if p_fix.exists() and p_leg.exists():
            a = np.asarray(Image.open(p_fix).convert("RGB"), dtype=np.int16)
            b = np.asarray(Image.open(p_leg).convert("RGB"), dtype=np.int16)
            d = np.abs(a - b)
            mc = d.max(axis=2)
            lossless_checks[f"P_v2_fixed_vs_legacy_{ts_tag}_720p"] = {
                "changed_gt0_px": int((mc > 0).sum()),
                "changed_gt12_px": int((mc > 12).sum()),
                "max_abs": int(d.max()),
                "mae_full_frame": round(float(d.mean()), 4),
            }

    # Key timestamps: 0.3s (f=9 fade-in), 3.5s (f=105 baseline), 7.8s (f=234), 8.0s (f=240), 8.4s (f=252), 8.8s (f=264)
    ts_list = [
        (9, "0.3s", "Fade-In (a=0.675)", (1020, 390, 1276, 540)),
        (105, "3.5s", "Baseline (Unaffected)", (630, 270, 950, 490)),
        (234, "7.8s", "Ochre Cross + Bore (a=0.988)", (670, 270, 990, 490)),
        (240, "8.0s", "Bore Entry (a=0.968)", (680, 270, 1000, 490)),
        (252, "8.4s", "Deep Bore (a=0.900)", (690, 270, 1010, 490)),
        (264, "8.8s", "Near Capture (a=0.515)", (690, 270, 1010, 490)),
    ]
    idxs = [x[0] for x in ts_list]
    fr_pv2 = read_video_frames(VID_PV2, idxs)
    fr_o = read_video_frames(VID_O, idxs)
    fr_k = read_video_frames(VID_K, idxs)
    fr_pold = read_video_frames(VID_P_OLD, idxs)

    # Save visual crops board (1:1 visual check from MP4 + lossless PNGs where available!)
    crop_tiles: List[Tuple[str, Image.Image]] = []
    for fi, tlbl, note, box in ts_list:
        # Prefer lossless PNG for 04 P v2 & legacy where present (0.3, 8.0, 8.4) and 05 O/K (3.5, 7.8, 8.4)!
        im_pv2 = fr_pv2[fi]
        im_pold = fr_pold[fi]
        im_o = fr_o[fi]
        im_k = fr_k[fi]
        src_p = "MP4"
        if fi in (9, 240, 252):
            tt = {9: "t0_3", 240: "t8_0", 252: "t8_4"}[fi]
            im_pv2 = Image.open(H2_RENDERS / f"fix_hero_P_720p_fixed_{tt}.png").convert("RGB")
            im_pold = Image.open(H2_RENDERS / f"fix_hero_P_720p_legacy_{tt}.png").convert("RGB")
            src_p = "PNG"
        src_ok = "MP4"
        if fi in (105, 234, 252):
            im_o = Image.open(H3_KF / f"o_frame_{fi:04d}.png").convert("RGB")
            im_k = Image.open(H3_KF / f"k_frame_{fi:04d}.png").convert("RGB")
            src_ok = "PNG"

        crop_tiles.append((f"FAIL Old P (05/{src_p}) t={tlbl} | {note}", im_pold.crop(box)))
        crop_tiles.append((f"FIXED P v2 (04/{src_p}) t={tlbl} | Clean Hull+Hoop", im_pv2.crop(box)))
        crop_tiles.append((f"Offline O (05/{src_ok}) t={tlbl}", im_o.crop(box)))
        crop_tiles.append((f"Offline K (05/{src_ok}) t={tlbl}", im_k.crop(box)))

    make_board(
        crop_tiles, cols=4, cw=320, ch=220,
        title="H3b Pairing Errata Visual Check: 05 Old P (Gold Bulkhead Bug) vs 04 Fixed P v2 vs 05 Offline O & K (Hull & Thin Gold Hoop)",
    ).save(DELIV_DIR / "board_errata_Pv2_vs_OK_and_oldP.png")

    report = {
        "video_streams": meta,
        "lossless_png_checks_04_fixed_vs_legacy": lossless_checks,
        "note": "Video frames are for visual playback review only; exact occlusion deltas use lossless PNGs and 04's shuttle_fade_fix_report.json.",
    }
    (DELIV_DIR / "pairing_errata_check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Saved board_errata_Pv2_vs_OK_and_oldP.png & pairing_errata_check.json", flush=True)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
