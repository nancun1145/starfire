#!/usr/bin/env python3
"""
exp_harbor_m2 / scripts / step1_build_m2_scene_and_render.py
Runs inside stock Blender 4.0.2 headless (NO external PIL dependency):
  env -u PYENV_VERSION -u PYENV_ROOT -u PYENV_DIR -u PYENV_HOOK_PATH \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m2/scripts/step1_build_m2_scene_and_render.py -- \
    --m1-dir <M1_DIR> --e6-dir <E6_DIR> --e3-dir <E3_DIR> --e4-dir <E4_DIR> \
    --out-dir <OUT_DIR> --motion-source e6_json --frames 103,111,120,123,130,136,161 \
    --save-blend --verify-post-release-crate

Replaces ONLY the worker (26-bone E2_WorkerRig) and pre-release crate (f000..f119)
motion on top of M1's frozen scene_m1_shared_proxy.blend, verifies evaluated 3D world
pelvis/wrists/ankles/crate/ship poses directly against E6 data/motion_e6.json, and
re-renders ONLY the motion-affected layers strictly from Cam_M1_Lookback:
  - worker_rgba (4 spp Blackman-Harris) + worker_rg16 (0-AA RG16+ID)
  - crate_rgba (4 spp Blackman-Harris) + crate_rg16 (0-AA RG16+ID)
  - deck_raw/R0.png (1 static reference frame) + deck_raw/R1/fNNN.png (raytraced union
    of static + ship + crate + worker shadows on E0_Jetty_Deck -> zero double-shadow)
Ship, water_V2, and static channels are NEVER re-rendered.
"""
import argparse
import json
import math
import shutil
import struct
import sys
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
ALL_109_FRAMES = [0, 30] + list(range(60, 165)) + [204, 239]


# ---------------------------------------------------------------------------
# Pure-Python PNG reader/writer (zero external PIL needed inside Blender 4.0.2)
# ---------------------------------------------------------------------------
def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_png_u8(path: Path, arr: np.ndarray, compress_level: int = 4):
    path.parent.mkdir(parents=True, exist_ok=True)
    if arr.ndim == 2:
        h, w = arr.shape
        ctype = 0
        raw = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))
    elif arr.ndim == 3 and arr.shape[2] == 3:
        h, w, _ = arr.shape
        ctype = 2
        raw = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))
    elif arr.ndim == 3 and arr.shape[2] == 4:
        h, w, _ = arr.shape
        ctype = 6
        raw = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))
    else:
        raise ValueError(f"Unsupported PNG array shape: {arr.shape}")
    ihdr = struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0)
    idat = zlib.compress(raw, level=compress_level)
    data = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")
    path.write_bytes(data)


def read_image_u8_via_blender(path: Path, channels: int = 4) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size[0], im.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    bpy.data.images.remove(im)
    arr = np.clip(np.rint(buf.reshape((h, w, 4))[::-1] * 255.0), 0, 255).astype(np.uint8)
    if channels == 1:
        return arr[..., 0].copy()
    return arr[..., :channels].copy()


def read_exr_r(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size[0], im.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    bpy.data.images.remove(im)
    return buf.reshape((h, w, 4))[::-1, :, 0].copy()


def crop_png_exact(path: Path, rw: int, rh: int, channels: int = 4):
    arr = read_image_u8_via_blender(path, channels=channels)
    if arr.shape[1] != rw or arr.shape[0] != rh:
        arr = arr[:rh, :rw].copy()
        write_png_u8(path, arr, compress_level=4)


def parse_frame_spec(spec: str) -> list[int]:
    if spec.strip().lower() == "all109":
        return list(ALL_109_FRAMES)
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ".." in part:
            a, b = part.split("..", 1)
            out.extend(range(int(a), int(b) + 1))
        elif "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


def set_roi_border(scene, roi_xywh):
    x0, y0, rw, rh = roi_xywh
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.25) / IMG_W
    scene.render.border_max_x = (x0 + rw + 0.25) / IMG_W
    scene.render.border_min_y = (IMG_H - (y0 + rh) + 0.25) / IMG_H
    scene.render.border_max_y = (IMG_H - y0 + 0.25) / IMG_H


def encode_rg16_id(z_m: np.ndarray, oid: np.ndarray, roi_xywh) -> np.ndarray:
    rw, rh = roi_xywh[2], roi_xywh[3]
    z_m = z_m[:rh, :rw]
    oid = oid[:rh, :rw]
    valid = (oid > 0) & (z_m > 0.1) & (z_m < 196.0)
    u16 = np.where(valid, np.clip(np.rint(z_m / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
    out = np.zeros((rh, rw, 4), dtype=np.uint8)
    out[..., 0] = (u16 >> 8).astype(np.uint8)
    out[..., 1] = (u16 & 0xFF).astype(np.uint8)
    out[..., 2] = np.where(valid, np.clip(oid, 0, 255), 0).astype(np.uint8)
    out[..., 3] = np.where(valid, 255, 0).astype(np.uint8)
    return out


def proj_pt_m1(cam_json: dict, pt3) -> tuple[float, float]:
    lx, ly, lz = cam_json["cam_loc"]
    rx, ry, rz = cam_json["basis_world"]["right"]
    ux, uy, uz = cam_json["basis_world"]["up"]
    fx, fy, fz = cam_json["basis_world"]["forward"]
    vx, vy, vz = pt3[0] - lx, pt3[1] - ly, pt3[2] - lz
    zc = vx * fx + vy * fy + vz * fz
    fl = cam_json["focal_px"]
    cx, cy = cam_json["principal_point_px"]
    return (cx + fl * (vx * rx + vy * ry + vz * rz) / zc, cy - fl * (vx * ux + vy * uy + vz * uz) / zc)


def apply_e6_motion_from_json(rig_obj, crate_obj, tracks: dict):
    """Injects E6 26-bone motion + pre-release f000..f119 crate keyframes strictly from motion_e6_rig_tracks.json."""
    # 1. Replace worker armature action cleanly
    rig_obj.animation_data_clear()
    rig_obj.animation_data_create()
    w_act = bpy.data.actions.new("E6_WorkerAction")
    rig_obj.animation_data.action = w_act

    for fr in tracks["frames"]:
        f = int(fr["frame"])
        for bname, bdata in fr["bones"].items():
            pb = rig_obj.pose.bones[bname]
            pb.rotation_mode = "QUATERNION"
            pb.location = Vector(bdata["location"])
            pb.rotation_quaternion = Quaternion(bdata["rotation_quaternion_wxyz"])
            pb.keyframe_insert("location", frame=f)
            pb.keyframe_insert("rotation_quaternion", frame=f)
    for fc in w_act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

    # 2. Replace ONLY pre-release f000..f119 crate keyframes; keep f120..f239 locked verbatim from M1!
    # Snapshot original f120..f239 crate poses first to guarantee 0.000000m drift.
    scene = bpy.context.scene
    orig_post = {}
    for f in range(120, 240):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        orig_post[f] = (tuple(crate_obj.location), tuple(crate_obj.rotation_euler))

    crate_obj.animation_data_clear()
    crate_obj.animation_data_create()
    c_act = bpy.data.actions.new("E6_CrateAction")
    crate_obj.animation_data.action = c_act
    crate_obj.rotation_mode = "XYZ"

    for fr in tracks["frames"]:
        f = int(fr["frame"])
        if f <= 119:
            crate_obj.location = Vector(fr["crateWorldPos"])
            crate_obj.rotation_euler = Euler((0.0, 0.0, float(fr["crateYawRad"])), "XYZ")
        else:
            pos, rot = orig_post[f]
            crate_obj.location = Vector(pos)
            crate_obj.rotation_euler = Euler(rot, "XYZ")
        crate_obj.keyframe_insert("location", frame=f)
        crate_obj.keyframe_insert("rotation_euler", frame=f)
    for fc in c_act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def apply_e6_motion_from_blend(rig_obj, crate_obj, e6_blend: Path):
    """Alternate configurable provider: appends E6_WorkerAction & E6_CrateAction directly from scene_e6_motion.blend."""
    with bpy.data.libraries.load(str(e6_blend), link=False) as (data_from, data_to):
        data_to.actions = [a for a in data_from.actions if a in ("E6_WorkerAction", "E6_CrateAction")]
    w_act = bpy.data.actions["E6_WorkerAction"]
    c_act = bpy.data.actions["E6_CrateAction"]
    rig_obj.animation_data_clear()
    rig_obj.animation_data_create()
    rig_obj.animation_data.action = w_act
    for pb in rig_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
    crate_obj.animation_data_clear()
    crate_obj.animation_data_create()
    crate_obj.animation_data.action = c_act
    crate_obj.rotation_mode = "XYZ"


def verify_evaluated_poses(scene, rig_obj, crate_obj, ship_obj, e6_tracks: dict, e6_motion: dict, frames: list[int]) -> dict:
    """Evaluates real Blender bone matrices & crate/ship world transforms and compares to E6 ground truth."""
    tr_by_f = {int(fr["frame"]): fr for fr in e6_tracks["frames"]}
    m_by_f = {int(fr["frame"]): fr for fr in e6_motion["frames"]}
    per_frame = {}
    max_pelvis = 0.0
    max_wrist = 0.0
    max_ankle = 0.0
    max_crate = 0.0
    max_crate_post = 0.0
    max_ship = 0.0

    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        tr = tr_by_f[f]
        mf = m_by_f[f]

        def bone_head_w(name):
            v = rig_obj.matrix_world @ rig_obj.pose.bones[name].head
            return [float(v.x), float(v.y), float(v.z)]

        def dist3(a, b):
            return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))

        ev_pelvis = bone_head_w("pelvis")
        ev_hl = bone_head_w("palm_L")
        ev_hr = bone_head_w("palm_R")
        ev_fl = bone_head_w("foot_L")
        ev_fr = bone_head_w("foot_R")
        ev_crate = [float(x) for x in crate_obj.matrix_world.translation]
        ev_ship = [float(x) for x in ship_obj.matrix_world.translation]

        d_pelvis = dist3(ev_pelvis, tr["bones"]["pelvis"]["head_world"])
        d_hl = dist3(ev_hl, tr["bones"]["palm_L"]["head_world"])
        d_hr = dist3(ev_hr, tr["bones"]["palm_R"]["head_world"])
        d_fl = dist3(ev_fl, tr["bones"]["foot_L"]["head_world"])
        d_fr = dist3(ev_fr, tr["bones"]["foot_R"]["head_world"])
        d_all26 = max(
            dist3(bone_head_w(bn), tr["bones"][bn]["head_world"])
            for bn in tr["bones"].keys()
        )
        d_crate = dist3(ev_crate, tr["crateWorldPos"])
        d_crate_m = dist3(ev_crate, mf["cratePose"]["centerWorld"])
        d_pelvis_m = dist3(ev_pelvis, mf["skeletonJoints"]["pelvisWorld"])
        d_ship = dist3(ev_ship, mf["shipPose"]["centerWorld"])

        max_pelvis = max(max_pelvis, d_pelvis, d_pelvis_m)
        max_wrist = max(max_wrist, d_hl, d_hr)
        max_ankle = max(max_ankle, d_fl, d_fr)
        max_crate = max(max_crate, d_crate, d_crate_m)
        if f >= 120:
            max_crate_post = max(max_crate_post, d_crate)
        max_ship = max(max_ship, d_ship)

        per_frame[f"f{f:03d}"] = {
            "frame": f,
            "evaluated_pelvis_world_m": [round(x, 6) for x in ev_pelvis],
            "e6_ref_pelvis_world_m": [round(x, 6) for x in tr["bones"]["pelvis"]["head_world"]],
            "pelvis_diff_m": round(d_pelvis, 6),
            "evaluated_wrist_L_world_m": [round(x, 6) for x in ev_hl],
            "evaluated_wrist_R_world_m": [round(x, 6) for x in ev_hr],
            "wrist_max_diff_m": round(max(d_hl, d_hr), 6),
            "ankle_max_diff_m": round(max(d_fl, d_fr), 6),
            "all_26_bones_max_diff_m": round(d_all26, 6),
            "evaluated_crate_world_m": [round(x, 6) for x in ev_crate],
            "e6_ref_crate_world_m": [round(x, 6) for x in tr["crateWorldPos"]],
            "crate_diff_m": round(d_crate, 6),
        }

    passed = (max_pelvis < 0.001) and (max_wrist < 0.001) and (max_ankle < 0.001) and (max_crate < 0.001)
    return {
        "worker_action_name": rig_obj.animation_data.action.name if (rig_obj.animation_data and rig_obj.animation_data.action) else None,
        "crate_action_name": crate_obj.animation_data.action.name if (crate_obj.animation_data and crate_obj.animation_data.action) else None,
        "frames_checked": len(frames),
        "max_pelvis_diff_m": round(max_pelvis, 6),
        "max_wrist_diff_m": round(max_wrist, 6),
        "max_ankle_diff_m": round(max_ankle, 6),
        "max_crate_diff_m": round(max_crate, 6),
        "max_crate_post_release_diff_m": round(max_crate_post, 6),
        "max_ship_diff_m": round(max_ship, 6),
        "threshold_m": 0.001,
        "verdict": "PASS" if passed else "FAIL_MOTION_MISMATCH_DETECTED",
        "per_frame": per_frame,
    }


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--m1-dir", type=Path, required=True)
    p.add_argument("--e6-dir", type=Path, required=True)
    p.add_argument("--e3-dir", type=Path, required=True)
    p.add_argument("--e4-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--motion-source", choices=["e6_json", "e6_blend", "e2_legacy_fail"], default="e6_json")
    p.add_argument("--frames", type=str, default="103,111,120,123,130,136,161")
    p.add_argument("--crate-mode", choices=["all_requested", "pre_release_only"], default="all_requested")
    p.add_argument("--samples", type=int, default=4)
    p.add_argument("--deck-samples", type=int, default=12)
    p.add_argument("--save-blend", action="store_true")
    p.add_argument("--verify-post-release-crate", action="store_true")
    p.add_argument("--merge-manifest", action="store_true")
    return p.parse_args(argv)


def main():
    t_start = time.time()
    args = parse_args()
    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    e4_dir = args.e4_dir.resolve()
    out_dir = args.out_dir.resolve()
    frames = parse_frame_spec(args.frames)

    sys.path.insert(0, str(e3_dir / "scripts"))
    sys.path.insert(0, str(e4_dir / "scripts"))
    from step3_render_f1_f3_and_worker import build_painterly_solid_material
    from step1_render_water_passes import build_water_sunvis_material

    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    cam_json = json.loads((m1_v1 / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))
    m1_man = json.loads((m1_v1 / "meta/m1_dynamic_manifest.json").read_text(encoding="utf-8"))
    e6_tracks = json.loads((e6_dir / "exchange/motion_e6_v1/motion_e6_rig_tracks.json").read_text(encoding="utf-8"))
    e6_motion = json.loads((e6_dir / "data/motion_e6.json").read_text(encoding="utf-8"))

    # Use M1 exact ROIs (verified in Step 0 to contain all E6 poses with >= 20 px margin!)
    worker_roi = list(m1_man["roisTopLeftXYWH"]["worker"])
    crate_roi = list(m1_man["roisTopLeftXYWH"]["crate"])
    deck_roi = list(m1_man["roisTopLeftXYWH"]["deck"])

    is_fail_mode = args.motion_source == "e2_legacy_fail"
    if is_fail_mode:
        base_dyn = out_dir / "qa/failure_case_e2_f111"
        raw_deck_dir = base_dyn / "deck_raw"
    else:
        base_dyn = out_dir / "layers/m2_lookback_dynamic"
        raw_deck_dir = out_dir / "layers/m2_raw_deck"

    worker_rgba_dir = base_dyn / "worker_rgba"
    worker_rg16_dir = base_dyn / "worker_rg16"
    crate_rgba_dir = base_dyn / "crate_rgba"
    crate_rg16_dir = base_dyn / "crate_rg16"
    r1_dir = raw_deck_dir / "R1"
    for d in (worker_rgba_dir, worker_rg16_dir, crate_rgba_dir, crate_rg16_dir, r1_dir, out_dir / "data", out_dir / "qa", out_dir / "scene"):
        d.mkdir(parents=True, exist_ok=True)

    # Open M1 shared proxy blend (read-only upstream!)
    bpy.ops.wm.open_mainfile(filepath=str(m1_dir / "scene/scene_m1_shared_proxy.blend"))
    scene = bpy.context.scene
    cam_m1 = bpy.data.objects["Cam_M1_Lookback"]
    sun_obj = bpy.data.objects["E0_KeySun"]
    rig_obj = bpy.data.objects["E2_WorkerRig"]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    ship_obj = bpy.data.objects["E0_Hero_Ship"]
    bilge_obj = bpy.data.objects["E0_Ship_Bilge_Floor"]
    deck_obj = bpy.data.objects["E0_Jetty_Deck"]
    water_obj = bpy.data.objects["M1_Water_Plane"]

    ship_objs = [ship_obj, bilge_obj]
    crate_objs = [crate_obj]
    worker_objs = sorted(
        [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"))],
        key=lambda x: x.name,
    )
    assert len(worker_objs) == 24, f"Expected 24 E5 worker meshes, got {len(worker_objs)}"
    all_meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    static_occluders = [
        o for o in all_meshes if o not in set(ship_objs + crate_objs + worker_objs + [water_obj])
    ]

    # Verify Cam_M1_Lookback matrix parity vs frozen camera_m1_lookback.json BEFORE rendering anything!
    c2w_json = cam_json["cam_to_world_4x4"]
    cam_mat_diff = max(abs(cam_m1.matrix_world[r][c] - c2w_json[r][c]) for r in range(4) for c in range(4))
    assert cam_mat_diff < 1e-4, f"Cam_M1_Lookback mismatch vs frozen JSON: {cam_mat_diff}"

    # Apply configured motion source!
    t_motion = time.time()
    if args.motion_source == "e6_json":
        apply_e6_motion_from_json(rig_obj, crate_obj, e6_tracks)
    elif args.motion_source == "e6_blend":
        apply_e6_motion_from_blend(rig_obj, crate_obj, e6_dir / "exchange/motion_e6_v1/scene/scene_e6_motion.blend")
    elif args.motion_source == "e2_legacy_fail":
        # Deliberately keep legacy E2_WorkerRigAction & E2 crate action!
        pass
    motion_apply_s = round(time.time() - t_motion, 3)

    # Apply exact E3/M1 painterly material to crate (E5 worker keeps its exact 10 f1_painterly materials verbatim!)
    mat_crate = bpy.data.materials.new("M2_Crate_Painterly")
    build_painterly_solid_material(mat_crate, (0.44, 0.28, 0.14), rough=0.88, add_wood_grain=True, exposure=0.90)
    crate_obj.data.materials.clear()
    crate_obj.data.materials.append(mat_crate)

    # Evaluate REAL Blender bone/crate/ship poses against E6 ground truth!
    pose_check = verify_evaluated_poses(scene, rig_obj, crate_obj, ship_obj, e6_tracks, e6_motion, frames)
    if not is_fail_mode:
        assert pose_check["verdict"] == "PASS", f"E6 pose verification failed: {json.dumps(pose_check, indent=2)}"
    else:
        assert pose_check["verdict"] == "FAIL_MOTION_MISMATCH_DETECTED", "Deliberate E2 fail mode was NOT caught!"

    # Verify projected worker & crate bounds stay strictly inside M1 ROIs on all requested frames
    if not is_fail_mode:
        deps = bpy.context.evaluated_depsgraph_get()
        w_us, w_vs, c_us, c_vs = [], [], [], []
        for f in frames:
            scene.frame_set(f)
            deps.update()
            for corner in crate_obj.bound_box:
                u, v = proj_pt_m1(cam_json, crate_obj.matrix_world @ Vector(corner))
                c_us.append(u); c_vs.append(v)
            for o in worker_objs:
                eo = o.evaluated_get(deps)
                for corner in eo.bound_box:
                    u, v = proj_pt_m1(cam_json, eo.matrix_world @ Vector(corner))
                    w_us.append(u); w_vs.append(v)
        assert min(w_us) > worker_roi[0] + 6 and max(w_us) < worker_roi[0] + worker_roi[2] - 6
        assert min(w_vs) > worker_roi[1] + 6 and max(w_vs) < worker_roi[1] + worker_roi[3] - 6
        assert min(c_us) > crate_roi[0] + 6 and max(c_us) < crate_roi[0] + crate_roi[2] - 6
        assert min(c_vs) > crate_roi[1] + 6 and max(c_vs) < crate_roi[1] + crate_roi[3] - 6

    # Save unified M2 dual-camera blend (with real E6 actions + E5 worker + M1 proxy + both cameras!)
    if args.save_blend and not is_fail_mode:
        scene.camera = cam_m1
        scene.render.resolution_x = IMG_W
        scene.render.resolution_y = IMG_H
        scene.render.fps = 24
        scene.frame_start = 0
        scene.frame_end = 239
        scene.frame_set(120)
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "scene/scene_m2_dual_motion.blend"))

    # Configure Cycles CPU render matching M1 step4 verbatim
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 40

    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True

    def isolate(objs_show):
        sset = set(objs_show)
        for o in all_meshes:
            vis = o in sset
            o.hide_render = not vis
            o.visible_camera = vis
            o.visible_diffuse = vis
            o.visible_shadow = False

    tmp_dir = Path(tempfile.mkdtemp(prefix="m2_step1_"))
    exr_tmp = tmp_dir / "exr"
    exr_tmp.mkdir(parents=True, exist_ok=True)

    try:
        def setup_rg16_comp():
            scene.use_nodes = True
            nt = scene.node_tree
            nt.nodes.clear()
            rl = nt.nodes.new("CompositorNodeRLayers")
            fo = nt.nodes.new("CompositorNodeOutputFile")
            fo.base_path = str(exr_tmp)
            fo.format.file_format = "OPEN_EXR"
            fo.format.color_depth = "32"
            fo.format.color_mode = "RGB"
            fo.file_slots.clear()
            fo.file_slots.new("z_")
            fo.file_slots.new("id_")
            nt.links.new(rl.outputs["Depth"], fo.inputs[0])
            nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])

        def render_actor_stream(objs, frame_list, roi_xywh, rgba_dir: Path, rg16_dir: Path) -> float:
            if not frame_list:
                return 0.0
            t0 = time.time()
            scene.camera = cam_m1
            set_roi_border(scene, roi_xywh)
            isolate(objs)
            rw, rh = roi_xywh[2], roi_xywh[3]

            # Pass A: 4 spp Blackman-Harris straight RGBA
            scene.use_nodes = False
            scene.view_settings.view_transform = "Standard"
            scene.render.film_transparent = True
            scene.render.image_settings.color_mode = "RGBA"
            scene.cycles.samples = args.samples
            scene.cycles.max_bounces = 0
            scene.cycles.diffuse_bounces = 0
            scene.cycles.glossy_bounces = 0
            scene.cycles.transparent_max_bounces = 4
            scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
            scene.cycles.filter_width = 1.5
            for f in frame_list:
                scene.frame_set(f)
                out_p = rgba_dir / f"f{f:03d}.png"
                scene.render.filepath = str(out_p)
                bpy.ops.render.render(write_still=True)
                crop_png_exact(out_p, rw, rh, channels=4)

            # Pass B: 0-AA Depth + ObjectID -> RG16+ID
            setup_rg16_comp()
            scene.cycles.samples = 1
            scene.cycles.max_bounces = 0
            scene.cycles.pixel_filter_type = "BOX"
            scene.cycles.filter_width = 0.01
            for f in frame_list:
                scene.frame_set(f)
                bpy.ops.render.render(write_still=False)
                z_arr = read_exr_r(exr_tmp / f"z_{f:04d}.exr")
                id_arr = np.rint(read_exr_r(exr_tmp / f"id_{f:04d}.exr")).astype(np.int32)
                rg16 = encode_rg16_id(z_arr, id_arr, roi_xywh)
                write_png_u8(rg16_dir / f"f{f:03d}.png", rg16, compress_level=4)

            return round(time.time() - t0, 2)

        # Determine which crate frames to render
        if args.crate_mode == "pre_release_only":
            crate_render_frames = [f for f in frames if f <= 119]
        else:
            crate_render_frames = sorted(set(min(f, 136) for f in frames))

        timings = {}
        timings["motion_apply_s"] = motion_apply_s
        timings["worker_rgba_and_rg16_s"] = render_actor_stream(
            worker_objs, frames, worker_roi, worker_rgba_dir, worker_rg16_dir
        )
        timings["crate_rgba_and_rg16_s"] = render_actor_stream(
            crate_objs, crate_render_frames, crate_roi, crate_rgba_dir, crate_rg16_dir
        )

        # Optional: experimental parity check of post-release crate (f >= 120) vs frozen M1 crate cache!
        post_crate_parity = {}
        if args.verify_post_release_crate and not is_fail_mode:
            for f in crate_render_frames:
                if f < 120:
                    continue
                new_rgba = read_image_u8_via_blender(crate_rgba_dir / f"f{f:03d}.png", channels=4)
                old_rgba = read_image_u8_via_blender(m1_v1 / f"m1_dynamic/crate_rgba/f{f:03d}.png", channels=4)
                new_rg16 = read_image_u8_via_blender(crate_rg16_dir / f"f{f:03d}.png", channels=4)
                old_rg16 = read_image_u8_via_blender(m1_v1 / f"m1_dynamic/crate_rg16/f{f:03d}.png", channels=4)
                d_rgba = np.abs(new_rgba.astype(np.int16) - old_rgba.astype(np.int16))
                d_rg16 = np.abs(new_rg16.astype(np.int16) - old_rg16.astype(np.int16))
                post_crate_parity[f"f{f:03d}"] = {
                    "rgba_max_abs_diff": int(d_rgba.max()),
                    "rgba_diff_px": int(np.sum(d_rgba.max(axis=-1) > 0)),
                    "rgba_gt2_px": int(np.sum(d_rgba.max(axis=-1) > 2)),
                    "rg16_max_abs_diff": int(d_rg16.max()),
                    "rg16_diff_px": int(np.sum(d_rg16.max(axis=-1) > 0)),
                    "active_px": int(np.sum(new_rgba[..., 3] > 0)),
                }

        # Pass C: T3 Differential Deck Shadow R0 (once) + R1 (static + ship + crate + worker union -> zero double shadow!)
        t_d = time.time()
        drw, drh = deck_roi[2], deck_roi[3]
        scene.use_nodes = False
        scene.camera = cam_m1
        set_roi_border(scene, deck_roi)
        mat_sv = build_water_sunvis_material("M2_DeckSunVis")
        deck_obj.data.materials.clear()
        deck_obj.data.materials.append(mat_sv)
        w = scene.world or bpy.data.worlds.new("M2DarkWorld")
        scene.world = w
        w.use_nodes = True
        bg = w.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)
            bg.inputs[1].default_value = 0.0
        sun_obj.hide_render = False
        sun_obj.data.color = (1.0, 1.0, 1.0)
        sun_obj.data.energy = math.pi / 0.65150
        sun_obj.data.angle = math.radians(3.5)
        scene.cycles.samples = args.deck_samples
        scene.cycles.max_bounces = 0
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.render.film_transparent = False
        scene.render.image_settings.color_mode = "BW"
        scene.view_settings.view_transform = "Raw"

        # R0 static reference (only render once if absent!)
        r0_p = raw_deck_dir / "R0.png"
        r0_rendered = False
        if not r0_p.exists():
            for o in all_meshes:
                o.hide_render = True
                o.visible_camera = False
                o.visible_shadow = False
            deck_obj.hide_render = False
            deck_obj.visible_camera = True
            deck_obj.visible_shadow = True
            for o in static_occluders:
                if o != deck_obj:
                    o.hide_render = False
                    o.visible_camera = False
                    o.visible_shadow = True
            scene.frame_set(0)
            scene.render.filepath = str(r0_p)
            bpy.ops.render.render(write_still=True)
            crop_png_exact(r0_p, drw, drh, channels=1)
            r0_rendered = True
        timings["deck_r0_rendered"] = r0_rendered

        # R1 dynamic union shadow (static + ship + crate + worker casting shadows together!)
        for o in all_meshes:
            o.hide_render = True
            o.visible_camera = False
            o.visible_shadow = False
        deck_obj.hide_render = False
        deck_obj.visible_camera = True
        deck_obj.visible_shadow = True
        for o in static_occluders:
            if o != deck_obj:
                o.hide_render = False
                o.visible_camera = False
                o.visible_shadow = True
        for o in ship_objs + crate_objs + worker_objs:
            o.hide_render = False
            o.visible_camera = False
            o.visible_shadow = True

        for f in frames:
            scene.frame_set(f)
            out_p = r1_dir / f"f{f:03d}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            crop_png_exact(out_p, drw, drh, channels=1)
        timings["deck_t3_shadow_r0_r1_s"] = round(time.time() - t_d, 2)
        timings["total_run_s"] = round(time.time() - t_start, 2)

        # Save run metadata / merge manifest
        if is_fail_mode:
            fail_meta = {
                "schema": "starfire_m2_deliberate_e2_failure_case_v1",
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "motion_source_requested": args.motion_source,
                "spoofed_provider_label_test": "exp_harbor_e6 (deliberately mislabeled to prove metadata alone cannot pass!)",
                "camera": "Cam_M1_Lookback",
                "frames": frames,
                "pose_verification": pose_check,
                "timings_sec": timings,
            }
            (base_dyn / "failure_pose_check.json").write_text(json.dumps(fail_meta, indent=2, ensure_ascii=False) + "\n")
            print(json.dumps({"status": "FAIL_CASE_CAPTURED", "verdict": pose_check["verdict"], "f111": pose_check["per_frame"]["f111"], "timings": timings}, indent=2, ensure_ascii=False))
        else:
            man_p = out_dir / "data/m2_render_manifest.json"
            prev = json.loads(man_p.read_text(encoding="utf-8")) if (args.merge_manifest and man_p.exists()) else None
            merged_frames = sorted(set((prev["rendered_worker_frames"] if prev else []) + frames))
            merged_crate_frames = sorted(set((prev["rendered_crate_frames"] if prev else []) + crate_render_frames))
            prev_per_f = dict(prev["pose_verification"]["per_frame"]) if prev else {}
            prev_per_f.update(pose_check["per_frame"])
            merged_timings = list(prev["run_timings_history"]) if prev else []
            merged_timings.append({
                "frames_count": len(frames),
                "crate_frames_count": len(crate_render_frames),
                "motion_source": args.motion_source,
                "crate_mode": args.crate_mode,
                **timings,
            })
            prev_post_parity = dict(prev.get("post_release_crate_parity_vs_m1", {})) if prev else {}
            prev_post_parity.update(post_crate_parity)

            # Recompute aggregate max diffs over all merged checked frames
            agg_pose = {
                "worker_action_name": pose_check["worker_action_name"],
                "crate_action_name": pose_check["crate_action_name"],
                "frames_checked": len(prev_per_f),
                "max_pelvis_diff_m": round(max(v["pelvis_diff_m"] for v in prev_per_f.values()), 6),
                "max_wrist_diff_m": round(max(v["wrist_max_diff_m"] for v in prev_per_f.values()), 6),
                "max_ankle_diff_m": round(max(v["ankle_max_diff_m"] for v in prev_per_f.values()), 6),
                "max_crate_diff_m": round(max(v["crate_diff_m"] for v in prev_per_f.values()), 6),
                "max_crate_post_release_diff_m": round(
                    max([v["crate_diff_m"] for v in prev_per_f.values() if v["frame"] >= 120] or [0.0]), 6
                ),
                "threshold_m": 0.001,
                "verdict": "PASS" if all(
                    v["pelvis_diff_m"] < 0.001 and v["wrist_max_diff_m"] < 0.001 and v["crate_diff_m"] < 0.001
                    for v in prev_per_f.values()
                ) else "FAIL",
                "per_frame": {k: prev_per_f[k] for k in sorted(prev_per_f.keys())},
            }

            cumulative_s = {
                "worker_rgba_and_rg16_s": round(sum(r["worker_rgba_and_rg16_s"] for r in merged_timings), 2),
                "crate_rgba_and_rg16_s": round(sum(r["crate_rgba_and_rg16_s"] for r in merged_timings), 2),
                "deck_t3_shadow_r0_r1_s": round(sum(r["deck_t3_shadow_r0_r1_s"] for r in merged_timings), 2),
                "total_blender_s": round(sum(r["total_run_s"] for r in merged_timings), 2),
            }

            out_man = {
                "schema": "starfire_m2_render_manifest_v1",
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "camera": "Cam_M1_Lookback",
                "camera_matrix_max_diff_vs_frozen_json": round(cam_mat_diff, 8),
                "resolution": [IMG_W, IMG_H],
                "fps": 24,
                "depthStepM": DEPTH_STEP_M,
                "zeroReuseOfOldCamera2DLayers": True,
                "motionSource": {
                    "configuredProvider": args.motion_source,
                    "sourceCommit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
                    "sourcePackage": "exp_harbor_e6/exchange/motion_e6_v1",
                    "verifiedActionWorker": pose_check["worker_action_name"],
                    "verifiedActionCrate": pose_check["crate_action_name"],
                },
                "roisTopLeftXYWH": {
                    "ship": m1_man["roisTopLeftXYWH"]["ship"],
                    "crate": crate_roi,
                    "worker": worker_roi,
                    "deck": deck_roi,
                    "water": m1_man["roisTopLeftXYWH"]["water"],
                },
                "rendered_worker_frames": merged_frames,
                "rendered_crate_frames": merged_crate_frames,
                "post_release_crate_parity_vs_m1": prev_post_parity,
                "pose_verification": agg_pose,
                "cumulative_timings_sec": cumulative_s,
                "run_timings_history": merged_timings,
            }
            man_p.write_text(json.dumps(out_man, indent=2, ensure_ascii=False) + "\n")
            print(json.dumps({
                "status": "OK",
                "motion_source": args.motion_source,
                "rendered_worker_frames": len(merged_frames),
                "rendered_crate_frames": len(merged_crate_frames),
                "pose_verdict": agg_pose["verdict"],
                "max_pelvis_diff_m": agg_pose["max_pelvis_diff_m"],
                "max_wrist_diff_m": agg_pose["max_wrist_diff_m"],
                "max_crate_diff_m": agg_pose["max_crate_diff_m"],
                "post_release_crate_parity_vs_m1": prev_post_parity,
                "timings": timings,
                "cumulative_timings_sec": cumulative_s,
            }, indent=2, ensure_ascii=False))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
