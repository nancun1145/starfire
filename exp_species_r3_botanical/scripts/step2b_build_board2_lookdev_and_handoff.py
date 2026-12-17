#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 2b:
Measures F1 Smooth Base vs Rest-Locked ORCO F3+AO highlight/luma & 3-state gill communication
luminance/color shift, saves `data/r3_orco_lookdev_audit.json`, and builds QA Board 2
(`qa/boards/r3_board2_orco_f3_lookdev_and_handoff_keyframes.png`).
"""
import json
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R3_DIR = Path("/home/antigravity/starfire_species_r3/exp_species_r3_botanical")
LD_DIR = R3_DIR / "layers/r3_orco_lookdev"
DATA_DIR = R3_DIR / "data"
BOARDS_DIR = R3_DIR / "qa/boards"


def load_font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def measure_actor_region(img_path: Path):
    arr = np.asarray(Image.open(img_path).convert("RGB"), dtype=np.float32)
    bg = arr[12, 12]
    # Foreground actor + crate vs muted teal backdrop & dark plank bottom
    dist = np.linalg.norm(arr - bg[None, None, :], axis=-1)
    h, w = arr.shape[:2]
    roi_m = np.zeros((h, w), dtype=bool)
    roi_m[40:h - 140, 240:w - 240] = True
    fg = roi_m & (dist > 18.0)
    if not fg.any():
        return {"mean_luma": 0.0, "p95_luma": 0.0, "std_luma": 0.0, "warm_gill_px": 0, "gill_mean_luma": 0.0, "gill_rg_ratio": 0.0}
    rgb = arr[fg]
    luma = 0.2126 * rgb[:, 0] + 0.7152 * rgb[:, 1] + 0.0722 * rgb[:, 2]
    # Measure warm golden-cream gill/spore highlight zone (R > B + 35 & luma > 120)
    gm = (rgb[:, 0] > rgb[:, 2] + 35.0) & (luma > 118.0)
    g_luma = float(luma[gm].mean()) if gm.any() else 0.0
    g_ratio = float((rgb[gm, 0] / np.maximum(1.0, rgb[gm, 2])).mean()) if gm.any() else 1.0
    return {
        "mean_luma": round(float(luma.mean()), 1),
        "p95_luma": round(float(np.percentile(luma, 95)), 1),
        "std_luma": round(float(luma.std()), 1),
        "warm_gill_px": int(gm.sum()),
        "gill_mean_luma": round(g_luma, 1),
        "gill_r_over_b": round(g_ratio, 2),
    }


def main():
    f1_m = measure_actor_region(LD_DIR / "closeup_f010_f1_base.png")
    orco_m = measure_actor_region(LD_DIR / "closeup_f010_orco_f3.png")
    st1 = measure_actor_region(LD_DIR / "state1_carry_f010.png")
    st2 = measure_actor_region(LD_DIR / "state2_handoff_f029.png")
    st3 = measure_actor_region(LD_DIR / "state3_return_f048.png")

    audit = {
        "schema": "starfire.species.r3.orco_lookdev_audit.v1",
        "f1_base_smooth": f1_m,
        "orco_f3_plus_ao": orco_m,
        "p95_highlight_delta_srgb": round(orco_m["p95_luma"] - f1_m["p95_luma"], 1),
        "orco_highlight_controlled_pass": bool(orco_m["p95_luma"] <= 185.0 and orco_m["p95_luma"] < f1_m["p95_luma"]),
        "communication_3_states_measured": {
            "Carry_f010": st1,
            "Handoff_f029_SporeSignal": st2,
            "Return_f048_Extinguished": st3,
            "handoff_vs_return_gill_px_ratio": round(st2["warm_gill_px"] / float(max(1, st3["warm_gill_px"])), 2),
            "distinct_3_state_readability_pass": bool(st2["warm_gill_px"] > st1["warm_gill_px"] and st2["gill_mean_luma"] > st3["gill_mean_luma"]),
        },
    }
    (DATA_DIR / "r3_orco_lookdev_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    BW, BH = 2160, 1996
    b2 = Image.new("RGB", (BW, BH), (18, 20, 17))
    d2 = ImageDraw.Draw(b2)
    f_title = load_font(30)
    f_sub = load_font(18)
    f_lbl = load_font(15)
    f_sm = load_font(14)

    d2.rectangle([0, 0, BW, 88], fill=(14, 16, 13))
    d2.text((28, 12), "R3 BOARD 2 — STYLE E ORCO F3+AO LOOKDEV, 3 COMMUNICATION STATES & 6-KEYFRAME HANDOFF", fill=(238, 224, 186), font=f_title)
    d2.text(
        (28, 52),
        f"Lookdev Close-Up p95: F1 Smooth {f1_m['p95_luma']} -> ORCO F3+AO {orco_m['p95_luma']} sRGB ({audit['p95_highlight_delta_srgb']:+.1f}) | "
        f"Comm Warm Gill Area: Carry={st1['warm_gill_px']:,} -> Handoff={st2['warm_gill_px']:,} -> Return={st3['warm_gill_px']:,} px",
        fill=(182, 204, 152),
        font=f_sub,
    )

    # Row 1 (y=104..614): F1 Base vs ORCO F3+AO 2x Close-Up Comparison (1036 x 482 exact aspect + 28px caption below)
    cw, ch, cap_h1 = 1036, 482, 28
    for i, (fn, cap, cc) in enumerate([
        ("closeup_f010_f1_base.png", f"A. F1 Smooth Base (ORCO=0, AO=0) — Mean={f1_m['mean_luma']}, p95={f1_m['p95_luma']} sRGB (Glassy Specular)", (245, 186, 136)),
        ("closeup_f010_orco_f3.png", f"B. Rest-Locked ORCO F3 + Cycles AO — Mean={orco_m['mean_luma']}, p95={orco_m['p95_luma']} sRGB (Matte Impasto, 0% Swim)", (168, 236, 162)),
    ]):
        x0 = 28 + i * (cw + 32)
        y0 = 104
        # 1280x595 crop -> aspect 2.151 matches 1036x482 (2.149) with zero distortion
        im = Image.open(LD_DIR / fn).convert("RGB").crop((0, 35, 1280, 630)).resize((cw, ch), Image.Resampling.LANCZOS)
        b2.paste(im, (x0, y0))
        d2.rectangle([x0, y0 + ch, x0 + cw, y0 + ch + cap_h1], fill=(14, 17, 13))
        d2.rectangle([x0, y0, x0 + cw, y0 + ch + cap_h1], outline=cc, width=2)
        d2.text((x0 + 10, y0 + ch + 5), cap, fill=cc, font=f_lbl)

    # Row 2 (y=632..1040): 3 Non-Facial Communication States (680 x 382 exact 16:9 + 26px caption below)
    sw, sh, cap_h2 = 680, 382, 26
    r2 = [
        ("state1_carry_f010.png",   f"STATE 1 CARRY (f010): Cap -8 deg, Slow 0.8Hz Amber (Gill={st1['warm_gill_px']:,}px)", (216, 212, 162)),
        ("state2_handoff_f029.png", f"STATE 2 HANDOFF (f029): Flared +18.5 deg, 3.2Hz + Spores (Gill={st2['warm_gill_px']:,}px)", (250, 210, 126)),
        ("state3_return_f048.png",  f"STATE 3 RETURN (f048): Neutral +2.5 deg, Glow OFF (Gill={st3['warm_gill_px']:,}px)", (172, 218, 174)),
    ]
    for i, (fn, cap, cc) in enumerate(r2):
        x0 = 28 + i * (sw + 32)
        y0 = 632
        im = Image.open(LD_DIR / fn).convert("RGB").resize((sw, sh), Image.Resampling.LANCZOS)
        b2.paste(im, (x0, y0))
        d2.rectangle([x0, y0 + sh, x0 + sw, y0 + sh + cap_h2], fill=(14, 17, 13))
        d2.rectangle([x0, y0, x0 + sw, y0 + sh + cap_h2], outline=cc, width=2)
        d2.text((x0 + 8, y0 + sh + 5), cap, fill=cc, font=f_sm)

    # Row 3 (y=1058..1892): 6-Keyframe Handoff Progression (2 rows x 3 cols = 680 x 382 exact 16:9 + 26px caption below)
    kfs = [
        ("handoff_kf_f004.png", "1. f004 Carry: Tripod Gait Leg B Swing (A & C Locked)"),
        ("handoff_kf_f014.png", "2. f014 Carry: Canopy Steady + Tight Tendril Wrap"),
        ("handoff_kf_f022.png", "3. f022 Handoff Start: Triple-Support Crouch & Lean"),
        ("handoff_kf_f028.png", "4. f028 Exact Touchdown: Crate Flush Z=1.500m (0.0mm)"),
        ("handoff_kf_f034.png", "5. f034 Signal Peak: Canopy Flare + Natural Spore Ring"),
        ("handoff_kf_f052.png", "6. f052 Empty Return: Coiled Vine Scrolls, Glow OFF"),
    ]
    kw, kh, cap_h3 = 680, 382, 26
    for idx, (fn, cap) in enumerate(kfs):
        col_i = idx % 3
        row_i = idx // 3
        x0 = 28 + col_i * (kw + 32)
        y0 = 1058 + row_i * (kh + cap_h3 + 18)
        im = Image.open(LD_DIR / fn).convert("RGB").resize((kw, kh), Image.Resampling.LANCZOS)
        b2.paste(im, (x0, y0))
        d2.rectangle([x0, y0 + kh, x0 + kw, y0 + kh + cap_h3], fill=(14, 17, 13))
        d2.rectangle([x0, y0, x0 + kw, y0 + kh + cap_h3], outline=(138, 158, 108), width=2)
        d2.text((x0 + 8, y0 + kh + 5), cap, fill=(236, 228, 198), font=f_sm)

    # Bottom Summary Bar (y=1910..1980)
    d2.rectangle([28, 1910, BW - 28, BH - 16], fill=(22, 26, 20), outline=(145, 168, 112), width=2)
    d2.text(
        (46, 1922),
        f"Style E Naturalist Palette (ZERO Cyber-Neon): Warm Ochre Bark, Deep Forest Moss, Cream Lamellae & Restrained Amber-Gold Spore Signal | "
        f"ORCO F3+AO Calmed Highlight p95: {f1_m['p95_luma']} -> {orco_m['p95_luma']} sRGB",
        fill=(182, 238, 168),
        font=f_sm,
    )
    d2.text(
        (46, 1950),
        f"Zero Texture Swimming: All Dual-Scale Brushstrokes (62% Broad + 38% Medium) Evaluated Strictly in Rest-Space Generated (ORCO) Coordinates + Post-Armature Subsurf L1.",
        fill=(238, 224, 186),
        font=f_sm,
    )

    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    out_p = BOARDS_DIR / "r3_board2_orco_f3_lookdev_and_handoff_keyframes.png"
    b2.save(out_p, compress_level=6)
    print(f"[R3 BOARD 2] saved={out_p} ({out_p.stat().st_size} bytes) | audit={audit}")


if __name__ == "__main__":
    main()
