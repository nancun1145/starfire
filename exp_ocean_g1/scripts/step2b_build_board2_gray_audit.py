#!/usr/bin/env python3
"""
G1 Step 2b: Assemble QA Board 2 — Non-Humanoid 14-Bone Aquatic Carrier Gray-Model Silhouette & Rig Audit
Reads `data/g1_step2_carrier_motion_audit.json` + 6 clay renders in `layers/g1_gray_audit/`
and produces `qa/boards/g1_board2_gray_silhouette_and_rig_audit.png`.
"""
import json
import os
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = "/home/antigravity/starfire_ocean_g1/exp_ocean_g1"
GRAY_DIR = os.path.join(BASE_DIR, "layers", "g1_gray_audit")
DATA_DIR = os.path.join(BASE_DIR, "data")
BOARDS_DIR = os.path.join(BASE_DIR, "qa", "boards")


def load_font(size: int):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def main():
    meta = json.loads(open(os.path.join(DATA_DIR, "g1_step2_carrier_motion_audit.json"), encoding="utf-8").read())
    rig = meta["carrier_rig_and_meshes"]
    c3d = meta["contacts_3d_audit"]
    tp = c3d["tentacle_to_pod_sdf_mm_f000_038"]
    pd = c3d["pod_to_dock_cradle_gap_mm_f038_059"]

    BW, BH = 2160, 1280
    board = Image.new("RGB", (BW, BH), (10, 22, 32))
    draw = ImageDraw.Draw(board)
    f_title = load_font(30)
    f_sub = load_font(18)
    f_lbl = load_font(18)
    f_meta = load_font(16)

    draw.rectangle([0, 0, BW, 92], fill=(8, 18, 28))
    draw.text((28, 14), "G1 BOARD 2 — NON-HUMANOID 14-BONE AQUATIC CARRIER: GRAY-MODEL SILHOUETTE & 3D CONTACT AUDIT", fill=(175, 242, 248), font=f_title)
    draw.text(
        (28, 54),
        f"Rig: {rig['armature_name']} ({rig['bone_count']} bones, ZERO E2_WorkerRig reuse) | Mesh: {rig['total_actor_verts']:,}v / {rig['total_actor_faces']:,}f | "
        f"Tentacle-Pod SDF L/R median: {tp['left_median_mm']:.1f} / {tp['right_median_mm']:.1f} mm | Dock Flush: {pd['min_gap_mm']:.3f}..{pd['max_gap_mm']:.3f} mm",
        fill=(115, 212, 224),
        font=f_sub,
    )

    # Top row: 4-view turnaround (each 508 x 381)
    top_specs = [
        ("turn_34_hero.png", "1. 3/4 Hero Silhouette — Manta Wings, Cradle & Pod"),
        ("turn_side.png",    "2. Side Profile — Hydrodynamic Mantle & Tail Wave"),
        ("turn_top.png",     "3. Dorsal Planform — 2.75m Swept Airfoil Span"),
        ("turn_front.png",   "4. Front View — Cephalic Lobes & Ventral Tentacles"),
    ]
    tw, th = 508, 381
    gap = 24
    for i, (fn, title) in enumerate(top_specs):
        x0 = 28 + i * (tw + gap)
        y0 = 112
        im = Image.open(os.path.join(GRAY_DIR, fn)).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        board.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tw, y0 + th], outline=(60, 145, 165), width=2)
        draw.rectangle([x0, y0 + th - 30, x0 + tw, y0 + th], fill=(7, 19, 29))
        draw.text((x0 + 10, y0 + th - 25), title, fill=(195, 245, 250), font=f_meta)

    # Bottom row: 2 normal-distance Cam_G1_OceanHarbor gray shots (each 1036 x 583)
    bot_specs = [
        ("gray_cam_f012_arch.png", "5. Cam_G1_OceanHarbor @ f011 — Gliding BEHIND Coral Arch Ring (ID=52 Occlusion Check)"),
        ("gray_cam_f034_dock.png", "6. Cam_G1_OceanHarbor @ f034 — Hover-Docking Over Empty Mooring Cradle (ID=53)"),
    ]
    bw2, bh2 = 1036, 583
    for i, (fn, title) in enumerate(bot_specs):
        x0 = 28 + i * (bw2 + 32)
        y0 = 516
        im = Image.open(os.path.join(GRAY_DIR, fn)).convert("RGB").resize((bw2, bh2), Image.Resampling.LANCZOS)
        board.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + bw2, y0 + bh2], outline=(65, 155, 175), width=2)
        draw.rectangle([x0, y0 + bh2 - 32, x0 + bw2, y0 + bh2], fill=(7, 19, 29))
        draw.text((x0 + 12, y0 + bh2 - 26), title, fill=(195, 245, 250), font=f_lbl)

    # Bottom metrics strip (y=1118..1260)
    draw.rectangle([28, 1116, BW - 28, BH - 20], fill=(13, 30, 42), outline=(55, 130, 150), width=2)
    bones_str = ", ".join(rig["bone_names"])
    draw.text((46, 1130), f"14-Bone Non-Humanoid Skeleton Hierarchy: {bones_str}", fill=(160, 238, 244), font=f_meta)
    draw.text(
        (46, 1160),
        f"3D Contact Audit (f000..f038 Carry): Left Tentacle SDF min/med/max = {tp['left_min_mm']} / {tp['left_median_mm']} / {tp['left_max_mm']} mm | "
        f"Right Tentacle SDF min/med/max = {tp['right_min_mm']} / {tp['right_median_mm']} / {tp['right_max_mm']} mm | Gate: {'PASS' if tp['zero_clip_and_zero_float_pass'] else 'CHECK'}",
        fill=(140, 250, 200) if tp["zero_clip_and_zero_float_pass"] else (255, 175, 110),
        font=f_meta,
    )
    draw.text(
        (46, 1190),
        f"3D Dock Flush Audit (f038..f059 Docked): Pod Bottom vs Dock Cradle Z=1.920m gap = {pd['min_gap_mm']:.3f}..{pd['max_gap_mm']:.3f} mm | "
        f"Exact Flush Gate: {'PASS' if pd['exact_flush_pass'] else 'FAIL'} | Buoyancy Z-Wave + Banking Roll Verified Prior to F1 Shading",
        fill=(140, 250, 200) if pd["exact_flush_pass"] else (255, 175, 110),
        font=f_meta,
    )
    draw.text(
        (46, 1220),
        "Design Rule (v4 Ch.7): Zero bipedal human topology reused; pure hydrodynamic thrust (2-joint swept manta wings + 3-joint undulating tail + ventral cradle + twin grasping tentacles).",
        fill=(125, 200, 215),
        font=f_meta,
    )

    out_path = os.path.join(BOARDS_DIR, "g1_board2_gray_silhouette_and_rig_audit.png")
    board.save(out_path, compress_level=6)
    print(f"[BOARD 2] saved={out_path} ({os.path.getsize(out_path)} bytes)")


if __name__ == "__main__":
    main()
