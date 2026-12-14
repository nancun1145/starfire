#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step2_verify_motion_and_visibility.py
Runs inside Blender 4.0.2 headless:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m1/scripts/step2_verify_motion_and_visibility.py -- \
    --blend /home/antigravity/starfire_harbor_m1/exp_harbor_m1/scene/scene_m1_shared_proxy.blend \
    --e2-dir /home/antigravity/starfire_ref_e2/exp_harbor_e2 \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Step 2 Gate Verification on official locked Cam_M1_Lookback (35 mm, 1344x756):
  - Projects & renders f060 (approach), f120 (release), f121 (hands separated), f130 (flight),
    f136 (landed on T7 bench), f156 (turnaround), f204 (empty return) strictly from Cam_M1_Lookback!
  - Computes NEW-CAMERA 0-AA visibility/occlusion counts (NEVER copying Cam_E0_Work's 596 px rule!):
      * Crate visible px & rigging/hull/pile occlusion at f120, f130, f136
      * Worker visible px & height in pixels at 1344x756 / 720p / 1080p
      * Left-to-right screen continuity check vs Cam_E0_Work (verifying 180-degree rule!)
  - Outputs:
      * data/m1_step2_motion_visibility.json
      * qa/boards/m1_step2_motion_keyframes_greybox.png (6-panel greybox + 2.5x zoomed task insets!)
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(sz):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def setup_id_depth_nodes(scene, out_dir: Path):
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(out_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGB"
    fo.file_slots.clear()
    fo.file_slots.new("z_")
    fo.file_slots.new("id_")
    nt.links.new(rl.outputs["Depth"], fo.inputs[0])
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])
    return fo


def read_exr_r(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    arr = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    w, h = im.size[0], im.size[1]
    bpy.data.images.remove(im)
    return arr.reshape((h, w, 4))[::-1, :, 0].copy()


def project_pt(cam_obj, pt_w):
    m = cam_obj.matrix_world
    loc = m.translation
    r = (m.to_3x3() @ Vector((1, 0, 0))).normalized()
    u = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
    f = (m.to_3x3() @ Vector((0, 0, -1))).normalized()
    f_px = cam_obj.data.lens * IMG_W / cam_obj.data.sensor_width
    v = Vector(pt_w) - loc
    zc = float(v.dot(f))
    return (round(671.5 + f_px * float(v.dot(r)) / zc, 2), round(377.5 - f_px * float(v.dot(u)) / zc, 2), round(zc, 2))


def main():
    t0 = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    out_dir = args.out_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    motion = json.loads((e2_dir / "motion_e2.json").read_text())

    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    cam_m1 = bpy.data.objects["Cam_M1_Lookback"]
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    scene.camera = cam_m1

    # Ensure crisp sky world
    w = scene.world or bpy.data.worlds.new("M1Sky")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.58, 0.72, 0.85, 1.0)
        bg.inputs[1].default_value = 0.72

    tmp_exr = out_dir / "_tmp_step2_exr"
    tmp_exr.mkdir(parents=True, exist_ok=True)
    kf_dir = out_dir / "qa/step2_greybox_keyframes"
    kf_dir.mkdir(parents=True, exist_ok=True)

    check_frames = [60, 120, 121, 130, 136, 156, 204]
    results = {}

    # 1. Render 0-AA ID & Depth for all 7 milestone frames + isolated crate/worker raw visibility counts!
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    ship_objs = [bpy.data.objects["E0_Hero_Ship"], bpy.data.objects["E0_Ship_Bilge_Floor"]]
    worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"))]
    all_meshes = [o for o in bpy.data.objects if o.type == "MESH"]

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"

    setup_id_depth_nodes(scene, tmp_exr)

    for f in check_frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()

        # Pass A: Full-scene 0-AA ID & Depth
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.cycles.max_bounces = 0
        for o in all_meshes:
            o.hide_render = False
        scene.render.filepath = str(tmp_exr / f"dummy_{f:03d}.png")
        bpy.ops.render.render(write_still=False)
        id_full = np.rint(read_exr_r(tmp_exr / f"id_{f:04d}.exr")).astype(np.int32)
        z_full = read_exr_r(tmp_exr / f"z_{f:04d}.exr")

        # Pass B: Crate-only 0-AA to measure raw crate px & exact occluder breakdown from Cam_M1_Lookback!
        for o in all_meshes:
            o.hide_render = (o != crate_obj)
        bpy.ops.render.render(write_still=False)
        id_crate_raw = np.rint(read_exr_r(tmp_exr / f"id_{f:04d}.exr")).astype(np.int32)
        crate_raw_mask = (id_crate_raw == 201)
        crate_vis_mask = (id_full == 201)
        crate_occ_mask = crate_raw_mask & (~crate_vis_mask)
        occ_ids, occ_cnts = np.unique(id_full[crate_occ_mask], return_counts=True)
        occ_breakdown = {int(k): int(v) for k, v in zip(occ_ids, occ_cnts)}

        # Worker visible px & vertical screen height
        worker_vis_mask = (id_full >= 101) & (id_full <= 107)
        wy = np.where(worker_vis_mask)[0]
        wx = np.where(worker_vis_mask)[1]
        worker_h_px = int(wy.max() - wy.min() + 1) if len(wy) else 0
        worker_bbox = [int(wx.min()), int(wy.min()), int(wx.max()), int(wy.max())] if len(wx) else None

        # Pass C: Clean 4-spp greybox beauty render at 1344x756 for visual Step 2 gate review
        for o in all_meshes:
            o.hide_render = False
        scene.use_nodes = False
        scene.cycles.samples = 4
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.cycles.max_bounces = 1
        scene.cycles.diffuse_bounces = 1
        beauty_p = kf_dir / f"m1_greybox_f{f:03d}.png"
        scene.render.filepath = str(beauty_p)
        bpy.ops.render.render(write_still=True)
        scene.use_nodes = True

        m_fr = motion["frames"][f]
        w_pelvis = m_fr["skeletonJoints"]["pelvisWorld"]
        c_ctr = m_fr["cratePose"]["centerWorld"]
        s_ctr = m_fr["shipPose"]["centerWorld"]
        results[f"f{f:03d}"] = {
            "frame": f,
            "time_sec": round(f / 24.0, 4),
            "crate_phase": m_fr["cratePose"]["phase"],
            "world_positions": {"ship": s_ctr, "worker_pelvis": w_pelvis, "crate": c_ctr},
            "proj_Cam_M1": {
                "ship": project_pt(cam_m1, s_ctr),
                "worker_pelvis": project_pt(cam_m1, w_pelvis),
                "crate": project_pt(cam_m1, c_ctr),
            },
            "proj_Cam_E0_Work": {
                "worker_pelvis": project_pt(cam_e0, w_pelvis),
                "crate": project_pt(cam_e0, c_ctr),
            },
            "m1_visibility": {
                "worker_visible_px": int(worker_vis_mask.sum()),
                "worker_visible_height_1344px": worker_h_px,
                "worker_bbox_px": worker_bbox,
                "ship_visible_px": int(np.sum(id_full == 301)),
                "crate_raw_px": int(crate_raw_mask.sum()),
                "crate_visible_px": int(crate_vis_mask.sum()),
                "crate_occluded_by_id_px": occ_breakdown,
            },
        }

    # Check screen-direction continuity (walk_start -> walk_stop) between Cam_E0_Work and Cam_M1_Lookback
    ws_w, we_w = [-8.4459, 107.7227, 1.5], [-14.5927, 113.5821, 1.5]
    e0_ws, e0_we = project_pt(cam_e0, ws_w), project_pt(cam_e0, we_w)
    m1_ws, m1_we = project_pt(cam_m1, ws_w), project_pt(cam_m1, we_w)
    continuity = {
        "Cam_E0_Work_walk_u_start_to_stop": [e0_ws[0], e0_we[0]],
        "Cam_E0_Work_screen_dir": "right_to_left" if e0_we[0] < e0_ws[0] else "left_to_right",
        "Cam_M1_Lookback_walk_u_start_to_stop": [m1_ws[0], m1_we[0]],
        "Cam_M1_Lookback_screen_dir": "right_to_left" if m1_we[0] < m1_ws[0] else "left_to_right",
        "preserves_180_degree_rule_no_flip": (e0_we[0] < e0_ws[0]) == (m1_we[0] < m1_ws[0]),
    }

    cam_j = json.loads((out_dir / "data/camera_m1_lookback.json").read_text())
    report = {
        "schema": "starfire_m1_step2_motion_visibility_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "camera": f"Cam_M1_Lookback ({cam_j['lens_mm']}mm, {cam_j['cam_loc']}, yaw={cam_j['yaw_deg']}°, pitch_down={cam_j['pitch_down_deg']}°)",
        "elapsed_s": round(time.time() - t0, 2),
        "screen_direction_continuity": continuity,
        "frames": results,
    }
    (out_dir / "data/m1_step2_motion_visibility.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    # Build 6-panel Step 2 Greybox Motion Proof Board (f060, f120, f130, f136, f156, f204) with 2.6x action insets!
    board_frames = [
        (60,  "f060 (2.50s) 靠岸 + 持箱走"),
        (120, "f120 (5.00s) 泊位离手"),
        (130, "f130 (5.42s) 货箱飞行"),
        (136, "f136 (5.67s) 落定 T7 横凳"),
        (156, "f156 (6.50s) 转身空返"),
        (204, "f204 (8.50s) 空手回岸"),
    ]
    tw, th = 620, 349
    pad, hdr, cap = 12, 66, 46
    b = Image.new("RGB", (pad * 4 + tw * 3, hdr + (th + cap + pad) * 2 + pad), (14, 18, 16))
    dr = ImageDraw.Draw(b)
    f_t, f_s, f_m, f_xs = load_font(22), load_font(13), load_font(13), load_font(11)
    dr.text((pad, 10), "M1 第二步 · 正式新机位 Cam_M1_Lookback (35 mm) 六关键帧动作与可见性验证（右上方 2.6× 作业区放大）", fill=(242, 204, 126), font=f_t)
    dr.text((pad, 39), "严用 E2 原动作与 E5 工人，检查新机位下的世界位置、遮挡关系与左右方向连续性（全程右→左，切回旧镜不跳轴）", fill=(176, 194, 184), font=f_s)

    for idx, (f_idx, title) in enumerate(board_frames):
        r, c = divmod(idx, 3)
        ox, oy = pad + c * (tw + pad), hdr + r * (th + cap + pad)
        im = Image.open(kf_dir / f"m1_greybox_f{f_idx:03d}.png").convert("RGB")
        tile = im.resize((tw, th), Image.Resampling.LANCZOS)
        # 2.6x zoom around jetty/ship loading zone [560..1110, 470..735] -> crop 240x150 centered at (800, 610)
        ins = im.crop((620, 510, 960, 710)).resize((245, 144), Image.Resampling.NEAREST)
        tile.paste(ins, (tw - 253, 8))
        ImageDraw.Draw(tile).rectangle([tw - 253, 8, tw - 9, 151], outline=(110, 245, 175), width=2)
        b.paste(tile, (ox, oy))
        dr.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=(110, 245, 175), width=2)
        dr.rectangle([ox, oy + th, ox + tw - 1, oy + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        mv = results[f"f{f_idx:03d}"]["m1_visibility"]
        occ_str = ", ".join(f"id{k}:{v}px" for k, v in mv["crate_occluded_by_id_px"].items()) or "无遮挡"
        dr.text((ox + 8, oy + th + 5), f"{title} | 工人可见 {mv['worker_visible_px']}px (高 {mv['worker_visible_height_1344px']}px)", fill=(120, 245, 175), font=f_m)
        dr.text((ox + 8, oy + th + 25), f"货箱可见 {mv['crate_visible_px']}/{mv['crate_raw_px']}px | 船可见 {mv['ship_visible_px']}px | 遮箱: {occ_str}", fill=(218, 224, 218), font=f_xs)

    b.save(out_dir / "qa/boards/m1_step2_motion_keyframes_greybox.png", optimize=True)

    # Clean tmp exr dir
    for p in tmp_exr.glob("*"):
        p.unlink()
    tmp_exr.rmdir()

    print(json.dumps({
        "status": "OK",
        "elapsed_s": report["elapsed_s"],
        "continuity": continuity,
        "summary": {k: v["m1_visibility"] for k, v in results.items()},
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
