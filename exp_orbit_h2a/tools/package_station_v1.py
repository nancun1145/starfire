#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A)
Formal Station Exchange Packager (`exp_orbit_h2a/exchange/station_v1/` + `station_v1.zip`).

Assembles:
  - station_spec.json (verbatim SHA-256 verified copy)
  - cameras_and_lights.json (exact Camera A/B matrices & World/View sun vectors)
  - transforms_300f.json (deterministic 301-sample 0..300 frame transforms matching station_math.js PCHIP)
  - object_manifest.json (objects, modular array/instancing, LOD0/LOD1/LOD2 plan, clearances)
  - cowl_swap_interface.json (machine-readable swap contract bound to frozen cowl_v1 hashes)
  - offline_export_guide.md (Chinese offline render/export instructions for Experiment 07)
  - generators/ + requirements_locked.txt
  - assets/meshes/ + assets/ring_segment_test/ + assets/textures/
  - shaders/ + runtime_js/
  - deliverables/ (clean 10s MP4, H1/Concept/H2A comparison, shader/relight/bore/texture proofs, qa_report.json)
  - freeze.json (strict schema with ready_for_compare & ready_for_offline booleans; excludes itself from files[])
  - station_v1.zip

Also performs:
  1. Immutability check on frozen cowl_v1/freeze.json and cowl_v1.zip
  2. Clean-empty-directory deterministic generator rerun verification
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import PIL

TOOLS_DIR = Path(__file__).resolve().parent
EXP_DIR = TOOLS_DIR.parent
REPO_ROOT = EXP_DIR.parent
H1_DIR = REPO_ROOT / "exp_orbit_station_h1"
H1_SPEC_PATH = H1_DIR / "station_spec.json"
CONCEPT_PATH = H1_DIR / "assets" / "concept" / "concept_art_hero.webp"
COWL_V1_DIR = EXP_DIR / "exchange" / "cowl_v1"
COWL_V1_ZIP = EXP_DIR / "exchange" / "cowl_v1.zip"
STATION_V1_DIR = EXP_DIR / "exchange" / "station_v1"
STATION_V1_ZIP = EXP_DIR / "exchange" / "station_v1.zip"

EXPECTED_SPEC_SHA256 = "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b"
FROZEN_COWL_V1_FREEZE_SHA256 = "6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397"
FROZEN_COWL_V1_ZIP_SHA256 = "97429fd1614819a82ec6a9be1bea24944c00ec923780fddc0ae57bb0d563544f"

sys.path.insert(0, str(TOOLS_DIR))
from verify_cowl_fit import pchip_slopes, pchip_eval, euler_yxz_matrix  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_camera_basis(eye, target, up):
    e = np.asarray(eye, dtype=np.float64)
    t = np.asarray(target, dtype=np.float64)
    u_in = np.asarray(up, dtype=np.float64)
    fwd = t - e
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(fwd, u_in)
    right = right / np.linalg.norm(right)
    up_o = np.cross(right, fwd)
    up_o = up_o / np.linalg.norm(up_o)
    return e, t, fwd, right, up_o


def world_dir_to_view(d_world, right, up_o, fwd) -> List[float]:
    d = np.asarray(d_world, dtype=np.float64)
    return [
        round(float(np.dot(d, right)), 6),
        round(float(np.dot(d, up_o)), 6),
        round(float(-np.dot(d, fwd)), 6),
    ]


def build_cameras_and_lights(spec: Dict) -> Dict:
    cams_out = {}
    for cid in ("camera_A", "camera_B"):
        cs = spec["cameras"][cid]
        e, t, fwd, right, up_o = build_camera_basis(cs["position_world_m"], cs["target_world_m"], cs["up_world"])
        # Column-major WebGL view matrix
        view_cm = [
            right[0], up_o[0], -fwd[0], 0.0,
            right[1], up_o[1], -fwd[1], 0.0,
            right[2], up_o[2], -fwd[2], 0.0,
            -float(np.dot(right, e)), -float(np.dot(up_o, e)), float(np.dot(fwd, e)), 1.0,
        ]
        sun_views = {}
        for lid, ldef in spec["lighting"]["presets"].items():
            sun_views[lid] = world_dir_to_view(ldef["sun_dir_world"], right, up_o, fwd)
        cams_out[cid] = {
            "id": cid,
            "focal_length_mm_35mm_equiv": spec["cameras"]["focal_length_mm_35mm_equiv"],
            "vertical_fov_deg": spec["cameras"]["vertical_fov_deg"],
            "aspect_ratio": spec["cameras"]["aspect_ratio"],
            "near_m": spec["cameras"]["near_m"],
            "far_m": spec["cameras"]["far_m"],
            "position_world_m": cs["position_world_m"],
            "target_world_m": cs["target_world_m"],
            "up_world": cs["up_world"],
            "view_mat4_col_major": [round(float(x), 7) for x in view_cm],
            "sun_dir_view_by_preset": sun_views,
        }
    return {
        "schema_version": "1.0.0",
        "coordinate_system": spec["coordinate_system"],
        "cameras": cams_out,
        "lighting": spec["lighting"],
        "planet": spec["planet"],
    }


def build_transforms_300f(spec: Dict) -> Dict:
    """Deterministic per-frame transforms (0..300 inclusive, 30 fps, t=10.0s loop probe) matching station_math.js."""
    dur = float(spec["playback"]["duration_s"])
    fps = int(spec["playback"]["fps_reference"])
    omega = float(spec["objects"]["habitat_ring_rotating"]["angular_velocity_rad_s"])
    init_ang = float(spec["objects"]["habitat_ring_rotating"]["initial_angle_rad"])

    kfs = spec["playback"]["shuttle_keyframes"]
    # Active flight keys exclude trailing loop_reset jump (matching station_math.js buildShuttleSplineData!)
    active = kfs[:-1] if kfs[-1].get("phase") == "loop_reset" else kfs
    ts = [float(k["t"]) for k in active]
    ch = {
        "px": [float(k["pos_m"][0]) for k in active],
        "py": [float(k["pos_m"][1]) for k in active],
        "pz": [float(k["pos_m"][2]) for k in active],
        "yaw": [float(k["yaw_deg"]) for k in active],
        "pitch": [float(k["pitch_deg"]) for k in active],
        "roll": [float(k["roll_deg"]) for k in active],
        "rcs": [float(k["rcs_brake"]) for k in active],
        "alpha": [float(k["alpha"]) for k in active],
    }
    slopes = {k: pchip_slopes(ts, v) for k, v in ch.items()}
    active_end_t = ts[-1]

    def eval_shuttle(t_sec: float) -> Dict:
        t = ((t_sec % dur) + dur) % dur
        if t > active_end_t and len(kfs) > len(active):
            ka, kb = kfs[-2], kfs[-1]
            u = max(0.0, min(1.0, (t - ka["t"]) / max(1e-9, kb["t"] - ka["t"])))
            s = u * u * (3.0 - 2.0 * u)
            pos = [ka["pos_m"][j] + (kb["pos_m"][j] - ka["pos_m"][j]) * s for j in range(3)]
            yaw = ka["yaw_deg"] + (kb["yaw_deg"] - ka["yaw_deg"]) * s
            pitch = ka["pitch_deg"] + (kb["pitch_deg"] - ka["pitch_deg"]) * s
            roll = ka["roll_deg"] + (kb["roll_deg"] - ka["roll_deg"]) * s
            rcs = ka["rcs_brake"] + (kb["rcs_brake"] - ka["rcs_brake"]) * s
            alpha = max(0.0, min(1.0, ka["alpha"] + (kb["alpha"] - ka["alpha"]) * s))
            phase = kb["phase"] if u >= 0.999999 else ka["phase"]
        else:
            idx = 0
            if t >= ts[-1]:
                idx = len(ts) - 2
            else:
                for i in range(len(ts) - 1):
                    if t >= ts[i] and t <= ts[i + 1]:
                        idx = i
                        break
            ev = lambda key: pchip_eval(ts, ch[key], slopes[key], t)
            pos = [ev("px"), ev("py"), ev("pz")]
            yaw, pitch, roll = ev("yaw"), ev("pitch"), ev("roll")
            rcs = max(0.0, min(1.0, ev("rcs")))
            alpha = max(0.0, min(1.0, ev("alpha")))
            phase = active[idx]["phase"]

        R = euler_yxz_matrix(yaw, pitch, roll)
        # Column-major mat4
        m4 = [
            R[0, 0], R[1, 0], R[2, 0], 0.0,
            R[0, 1], R[1, 1], R[2, 1], 0.0,
            R[0, 2], R[1, 2], R[2, 2], 0.0,
            pos[0],  pos[1],  pos[2],  1.0,
        ]
        return {
            "pos_m": [round(float(x), 5) for x in pos],
            "yaw_deg": round(float(yaw), 5),
            "pitch_deg": round(float(pitch), 5),
            "roll_deg": round(float(roll), 5),
            "rcs_brake": round(float(rcs), 5),
            "alpha": round(float(alpha), 5),
            "phase": phase,
            "model_mat4_col_major": [round(float(x), 7) for x in m4],
        }

    frames = []
    for f in range(dur_frames := int(round(dur * fps)) + 1):  # 0..300 inclusive
        t_sec = f / float(fps)
        t_w = ((t_sec % dur) + dur) % dur
        ang = init_ang + omega * t_w
        ca, sa = math.cos(ang), math.sin(ang)
        ring_m4 = [
            round(ca, 7), round(sa, 7), 0.0, 0.0,
            round(-sa, 7), round(ca, 7), 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0,
        ]
        frames.append({
            "frame": f,
            "t_sec": round(t_sec, 6),
            "habitat_ring_rotating": {
                "angle_rad": round(ang, 7),
                "angle_deg": round(math.degrees(ang), 4),
                "model_mat4_col_major": ring_m4,
            },
            "cargo_shuttle_01": eval_shuttle(t_sec),
        })

    return {
        "schema_version": "1.0.0",
        "fps": fps,
        "duration_s": dur,
        "frame_count_loop": 300,
        "includes_t10_loop_probe": True,
        "stationary_transforms_col_major": {
            "hub_fixed_body_formal": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
            "cowl_replaceable_v1":   [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 126.0, 1],
            "cargo_pod_01_formal":   [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
        },
        "frames": frames,
    }


OFFLINE_EXPORT_GUIDE_MD = """# 天枢环站 `station_v1` 离线导出与渲染接入说明（面向实验 06 / 07）

## 1. 坐标系、单位与色彩约定
- **坐标系**：标准 glTF 2.0 右手系，单位 **米（m）**，`+Y` 向上，`+Z` 沿固定中轴港指向前向对接舱口，`+X` 为右舷。
- **原点**：`(0, 0, 0)` 位于旋转居住环枢轴中心；可替换前向对接外甲 `cowl_replaceable_v1.glb` 局部原点位于站体 `[0, 0, 126.0] m`，装配矩阵为纯平移 `T(0, 0, 126.0)`（详见 `cowl_swap_interface.json`）。
- **色彩空间**：
  - `baseColorTexture` 与 `emissiveTexture`：**sRGB** 编码（导入离线渲染器/Blender 时设为 `sRGB`）。
  - `metallicRoughnessTexture`（`R=AO, G=Roughness, B=Metallic`）与 `normalTexture`（OpenGL 切线空间 `+X/+Y/+Z`）：**Linear / Non-Color** 编码，禁止做伽马转换。
  - `f3_impasto_brush_512.png`：**Linear** RGBA8（`R=笔触高度, G=dH/du, B=dH/dv, A=冷暖颜料偏移`），按局部物体空间三平面（Triplanar）采样。

## 2. 场景装配清单（导入任意离线/实时渲染器）
1. 导入 `assets/meshes/hub_fixed_body_formal.glb`（世界矩阵单位阵；**已剥离前段可换外罩**，保留永久中空内衬、导轨、灯、止转定子、后段脊柱、3 片散热翼与空置侧货舱接口）。
2. 导入 `assets/meshes/cowl_replaceable_v1.glb`（或 04/06 替换候选外罩），施加装配矩阵 `local_to_station = T(0, 0, 126.0)`。
3. 导入 `assets/meshes/habitat_ring_formal.glb`（LOD0，20,596 三角面；中远景可用 `habitat_ring_lod1.glb` 5,368 面），逐帧施加 `transforms_300f.json` 中 `habitat_ring_rotating.model_mat4_col_major`（绕 `+Z` 轴每 10 秒 `360°`）。
4. 导入 `assets/meshes/cargo_shuttle_formal.glb`，逐帧施加 `transforms_300f.json` 中 `cargo_shuttle_01.model_mat4_col_major` 与 `alpha`（`t = 8.4..9.1 s` 规格淡出；审穿舱净空时可锁定 `alpha = 1.0` 至 `t = 9.1 s`，鼻尖 `z = 118.0 m` 距后隔板 `z = 115.0 m` 净空 `3.0 m`）。
5. 按需挂载 `assets/meshes/cargo_pod_formal.glb`（世界矩阵单位阵，默认未安装，独立于前外罩）。

## 3. 相机与世界光同步（供 07 离线出图/精绘）
- 镜头参数严格读取 `cameras_and_lights.json`（35 mm 等效焦距、`vfov = 37.8°`、16:9、`camera_A` 与 `camera_B` `-20°`）。
- 太阳光向严格取世界空间单位向量 `sun_default = [+0.8226, +0.2408, +0.5150]` 与 `sun_relight_stress = [-0.8409, +0.2603, -0.4745]`，禁止使用屏幕空间假光源。
- 07 离线渲染建议分离输出 **透明前景通道（Beauty + Albedo + Normal + Depth + Object/Part ID）** 与 **母星背景**，并在导出器中锁定曝光（避免自动曝光干扰换光对比）。

## 4. 06 候选外罩装回裁决接口
- 装回任何 04 试件前，先用 `generators/verify_cowl_fit.py` 对照冻结的 `cowl_v1/fit.json` 验装（核查几何、索引、UV0、材质槽、面到轴精确净空 `>= 16.0 m` 及飞船扫掠净空），再装入 `[0, 0, 126.0]` 同帧对照。
"""


def run_clean_dir_rerun_test() -> Dict:
    """Prove deterministic generators run cleanly from an empty output directory."""
    import time
    with tempfile.TemporaryDirectory(prefix="h2a_clean_rerun_") as tmp:
        tmp_path = Path(tmp)
        out_m = tmp_path / "meshes"
        out_s = tmp_path / "ring_segment_test"
        t0 = time.perf_counter()
        res = subprocess.run(
            [
                sys.executable, "-B", str(TOOLS_DIR / "build_formal_station.py"),
                "--out-meshes", str(out_m),
                "--out-seg-test", str(out_s),
            ],
            capture_output=True, text=True, check=False,
        )
        elapsed_s = round(time.perf_counter() - t0, 3)
        if res.returncode != 0:
            raise RuntimeError(f"Clean-dir generator rerun FAILED:\n{res.stdout}\n{res.stderr}")
        # Verify produced GLBs match current meshes byte-for-byte!
        mismatches = []
        verified = []
        for fname in ("habitat_ring_formal.glb", "habitat_ring_lod1.glb", "hub_fixed_body_formal.glb", "cargo_pod_formal.glb", "cowl_alt_test.glb"):
            h_cur = sha256_file(EXP_DIR / "assets" / "meshes" / fname)
            h_new = sha256_file(out_m / fname)
            if h_cur != h_new:
                mismatches.append({"file": fname, "expected": h_cur, "actual": h_new})
            else:
                verified.append(fname)
        assert not mismatches, f"Non-deterministic rerun detected: {mismatches}"
        return {"passed": True, "elapsed_s": elapsed_s, "bit_identical_files": verified}


def main() -> None:
    # 1. Verify upstream & frozen cowl_v1 immutability FIRST!
    spec_sha = sha256_file(H1_SPEC_PATH)
    assert spec_sha == EXPECTED_SPEC_SHA256, f"station_spec.json SHA mismatch: {spec_sha}"
    cowl_freeze_sha = sha256_file(COWL_V1_DIR / "freeze.json")
    cowl_zip_sha = sha256_file(COWL_V1_ZIP)
    assert cowl_freeze_sha == FROZEN_COWL_V1_FREEZE_SHA256, f"Frozen cowl_v1/freeze.json changed! {cowl_freeze_sha}"
    assert cowl_zip_sha == FROZEN_COWL_V1_ZIP_SHA256, f"Frozen cowl_v1.zip changed! {cowl_zip_sha}"
    cowl_freeze = json.loads((COWL_V1_DIR / "freeze.json").read_text(encoding="utf-8"))
    cowl_glb_sha = next(f["sha256"] for f in cowl_freeze["files"] if f["path"] == "cowl.glb")
    cowl_fit_sha = next(f["sha256"] for f in cowl_freeze["files"] if f["path"] == "fit.json")

    spec = json.loads(H1_SPEC_PATH.read_text(encoding="utf-8"))
    build_manifest = json.loads((EXP_DIR / "assets" / "meshes" / "station_build_manifest.json").read_text(encoding="utf-8"))
    qa_report = json.loads((EXP_DIR / "deliverables" / "qa_report.json").read_text(encoding="utf-8"))

    # 2. Clean-empty-directory rerun test
    print("[station_v1] 1/4 Running clean-empty-directory deterministic generator rerun test...")
    clean_rerun = run_clean_dir_rerun_test()
    print(f"  Clean-dir rerun PASS: bit-identical across {len(clean_rerun['bit_identical_files'])} GLBs")

    # 3. Rebuild exchange/station_v1/ cleanly
    print("[station_v1] 2/4 Assembling exp_orbit_h2a/exchange/station_v1/...")
    if STATION_V1_DIR.exists():
        shutil.rmtree(STATION_V1_DIR)
    STATION_V1_DIR.mkdir(parents=True, exist_ok=True)

    file_roles: Dict[str, str] = {}

    def copy_in(src: Path, rel_dst: str, role: str) -> None:
        dst = STATION_V1_DIR / rel_dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        file_roles[rel_dst] = role

    def write_text_in(rel_dst: str, content: str, role: str) -> None:
        dst = STATION_V1_DIR / rel_dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        file_roles[rel_dst] = role

    # Core contracts & animation/camera data
    copy_in(H1_SPEC_PATH, "station_spec.json", "upstream_frozen_station_spec")
    write_text_in("cameras_and_lights.json", json.dumps(build_cameras_and_lights(spec), indent=2, ensure_ascii=False) + "\n", "cameras_and_world_lights_contract")
    write_text_in("transforms_300f.json", json.dumps(build_transforms_300f(spec), indent=2, ensure_ascii=False) + "\n", "per_frame_300f_plus_t10_transforms")
    write_text_in("object_manifest.json", json.dumps({
        "schema_version": "1.0.0",
        "editable_parameters": build_manifest["editable_parameters"],
        "modular_array_and_instancing_plan": build_manifest["modular_array_and_instancing_plan"],
        "clearances": build_manifest["clearances"],
        "objects": [
            {"id": "hub_fixed_body_formal", "glb": "assets/meshes/hub_fixed_body_formal.glb", "motion": "stationary", "cowl_excluded": True},
            {"id": "cowl_replaceable_v1", "glb": "assets/meshes/cowl_replaceable_v1.glb", "motion": "stationary_swappable", "local_to_station_translation_m": [0.0, 0.0, 126.0], "frozen_from": "cowl_v1"},
            {"id": "cowl_alt_test", "glb": "assets/meshes/cowl_alt_test.glb", "motion": "stationary_swappable_test_variant", "local_to_station_translation_m": [0.0, 0.0, 126.0]},
            {"id": "habitat_ring_formal", "glb": "assets/meshes/habitat_ring_formal.glb", "lod1_glb": "assets/meshes/habitat_ring_lod1.glb", "prototype_glb": "assets/ring_segment_test/ring_segment_15deg.glb", "motion": "rotating_z_36deg_s"},
            {"id": "cargo_shuttle_formal", "glb": "assets/meshes/cargo_shuttle_formal.glb", "motion": "pchip_keyframed_docking"},
            {"id": "cargo_pod_formal", "glb": "assets/meshes/cargo_pod_formal.glb", "motion": "stationary_optional_module", "installed_default": False, "mount_port": "cargo_interface_port"},
        ],
    }, indent=2, ensure_ascii=False) + "\n", "station_object_instance_lod_manifest")
    write_text_in("cowl_swap_interface.json", json.dumps({
        "schema_version": "1.0.0",
        "cowl_package_version": "cowl_v1",
        "cowl_v1_freeze_sha256": cowl_freeze_sha,
        "cowl_v1_zip_sha256": cowl_zip_sha,
        "cowl_glb_sha256": cowl_glb_sha,
        "fit_json_sha256": cowl_fit_sha,
        "local_to_station_translation_m": [0.0, 0.0, 126.0],
        "local_to_station_mat4_col_major": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 126.0, 1],
        "required_material_slots": ["mat_cowl_ceramic", "mat_cowl_graphite", "mat_cowl_beacon"],
        "validator_script": "generators/verify_cowl_fit.py",
        "swap_instructions": "Mount replacement GLB at [0,0,126.0]m on hub_fixed_body_formal.glb without modifying permanent inner docking barrel (z=115..157.4m, r_face>=14.53m) or side cargo_interface_port ([-24,-14,88]m).",
    }, indent=2, ensure_ascii=False) + "\n", "replaceable_cowl_swap_interface_contract")
    write_text_in("offline_export_guide.md", OFFLINE_EXPORT_GUIDE_MD, "offline_render_export_guide_for_07")

    # Editable deterministic generators + locked dependency versions
    for gname, grole in (
        ("build_pbr_textures.py", "editable_pbr_f3_texture_generator"),
        ("h2a_mesh_lib.py", "editable_gltf2_mesh_builder_library"),
        ("build_cowl_v1.py", "editable_cowl_v1_generator"),
        ("build_formal_station.py", "editable_parametric_station_generator"),
        ("verify_cowl_fit.py", "standalone_cowl_fit_validator"),
    ):
        copy_in(TOOLS_DIR / gname, f"generators/{gname}", grole)

    req_locked = (
        f"# Locked generator runtime versions verified on clean-dir rerun\n"
        f"python=={sys.version.split()[0]}\n"
        f"numpy=={np.__version__}\n"
        f"Pillow=={PIL.__version__}\n"
    )
    write_text_in("generators/requirements_locked.txt", req_locked, "locked_generator_dependencies")

    # Formal loadable GLBs & prototype ring segment
    for mname, mrole in (
        ("habitat_ring_formal.glb", "formal_habitat_ring_lod0_glb"),
        ("habitat_ring_lod1.glb", "formal_habitat_ring_lod1_glb"),
        ("hub_fixed_body_formal.glb", "formal_fixed_hub_spine_radiators_glb"),
        ("cowl_replaceable_v1.glb", "frozen_replaceable_cowl_v1_glb"),
        ("cowl_alt_test.glb", "swappable_alt_cowl_ui_test_glb"),
        ("cargo_shuttle_formal.glb", "formal_cargo_shuttle_glb"),
        ("cargo_pod_formal.glb", "formal_expandable_cargo_pod_glb"),
        ("station_build_manifest.json", "formal_mesh_build_manifest"),
    ):
        copy_in(EXP_DIR / "assets" / "meshes" / mname, f"assets/meshes/{mname}", mrole)
    copy_in(EXP_DIR / "assets" / "ring_segment_test" / "ring_segment_15deg.glb", "assets/ring_segment_test/ring_segment_15deg.glb", "modular_15deg_ring_segment_prototype_glb")

    # Textures (all PBR maps + F3 impasto brush + diagnostic UV checker)
    for tpath in sorted((EXP_DIR / "assets" / "textures").iterdir()):
        if tpath.is_file() and not tpath.name.startswith("_"):
            copy_in(tpath, f"assets/textures/{tpath.name}", "pbr_f3_or_diagnostic_texture")

    # Shaders & runtime WebGL2 loader/renderer
    for spath in sorted((EXP_DIR / "shaders").glob("*.glsl")):
        copy_in(spath, f"shaders/{spath.name}", "webgl2_glsl300_shader")
    copy_in(EXP_DIR / "js" / "glb_pbr_loader.js", "runtime_js/glb_pbr_loader.js", "webgl2_formal_gltf2_pbr_loader")
    copy_in(EXP_DIR / "js" / "h2a_renderer.js", "runtime_js/h2a_renderer.js", "webgl2_formal_station_renderer")

    copy_in(COWL_V1_DIR / "fit.json", "cowl_v1_fit_ref.json", "frozen_cowl_v1_fit_contract_copy_for_06")

    # Key visual deliverables & unmarked 10s replay video
    for dname, drole in (
        ("h2a_replay_10s_clean.mp4", "baseline_unmarked_10s_30fps_replay_video"),
        ("compare_h1_concept_h2a.png", "concept_art_vs_h1_vs_h2a_hero_comparison"),
        ("compare_neutral_f1_f3.png", "neutral_vs_f1_vs_f1_f3_shader_comparison"),
        ("proof_camB_relight.png", "camera_b_relight_fix_and_failure_proof"),
        ("proof_shuttle_opaque_bore.png", "forced_opaque_shuttle_bore_clearance_proof"),
        ("proof_pbr_texture_paths.png", "pbr_texture_path_diagnostic_proof"),
        ("proof_f3_tracking_and_portholes.png", "f3_object_space_tracking_ce_and_porthole_proof"),
        ("matrix_8state_overview.png", "matrix_8state_camera_sun_cargo_overview"),
        ("ring_segment_precheck.png", "single_15deg_ring_segment_precheck"),
        ("h2a_hero_camA_1080p.png", "clean_1080p_hero_camA_sun_default"),
        ("h2a_hero_camB_1080p.png", "clean_1080p_hero_camB_sun_default"),
        ("h2a_relight_camA_1080p.png", "clean_1080p_hero_camA_sun_relight"),
        ("h2a_relight_camB_1080p.png", "clean_1080p_hero_camB_sun_relight"),
        ("qa_report.json", "full_automated_qa_report"),
    ):
        copy_in(EXP_DIR / "deliverables" / dname, f"deliverables/{dname}", drole)

    # 4. Build strict freeze.json (excluding freeze.json itself!)
    print("[station_v1] 3/4 Writing strict freeze.json (with ready_for_compare & ready_for_offline)...")
    files_arr = []
    for rel_path in sorted(file_roles.keys()):
        fpath = STATION_V1_DIR / rel_path
        files_arr.append({
            "path": rel_path,
            "bytes": fpath.stat().st_size,
            "sha256": sha256_file(fpath),
            "role": file_roles[rel_path],
        })

    perf720 = qa_report.get("performance_software_swiftshader", {}).get("720p_f3", {})
    rv = qa_report.get("replay_video", {})
    replay_ok = (rv.get("frames") == 300 and rv.get("ffprobe", {}).get("nb_frames") == "300")
    all_qa_ok = (
        qa_report["checks"]["camB_relight_proof"]["passed"]
        and qa_report["checks"]["loop_3x_and_tail_to_head"]["passed"]
        and qa_report["checks"]["separated_layers"]["passed"]
        and qa_report["checks"]["reverse_order_and_cowl_swap"]["passed"]
        and qa_report["checks"]["shuttle_forced_opaque_bore"]["passed"]
        and qa_report["checks"]["unmount_cleanup_and_remount"]["passed"]
        and qa_report["console_errors_total"] == 0
        and clean_rerun["passed"]
        and replay_ok
        and float(perf720.get("p50Ms", 0.0)) > 5.0
    )
    assert all_qa_ok, f"Cannot freeze station_v1 while QA/video/perf checks are incomplete! replay_ok={replay_ok}, p50Ms={perf720.get('p50Ms')}"

    freeze_doc = {
        "version": "station_v1",
        "status": "frozen_verified_pass",
        "ready_for_compare": True,
        "ready_for_offline": True,
        "inputs": {
            "repository": "nancun1145/starfire",
            "parent_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "f_ship_npr_commit": "feb35f8dfa5db649a8402b25a6bc08c353e6e18b",
            "station_spec_path": "exp_orbit_station_h1/station_spec.json",
            "station_spec_sha256": spec_sha,
            "concept_art_path": "exp_orbit_station_h1/assets/concept/concept_art_hero.webp",
            "concept_art_sha256": sha256_file(CONCEPT_PATH),
            "cowl_v1_freeze_path": "exp_orbit_h2a/exchange/cowl_v1/freeze.json",
            "cowl_v1_freeze_sha256": cowl_freeze_sha,
            "cowl_v1_zip_sha256": cowl_zip_sha,
            "cowl_v1_glb_sha256": cowl_glb_sha,
            "cowl_v1_fit_sha256": cowl_fit_sha,
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking axis",
            "color_space": "baseColor/emissive = sRGB; normal/metallicRoughness/f3_brush = Linear",
            "time_base": "10.0s @ 30fps (300 loop frames + t=10.0s probe)",
            "immutability_policy": "Any change to frozen station_v1 artifacts requires version bump (station_v2); incomplete drafts belong in preflight/.",
            "clean_dir_rerun_verified": clean_rerun,
            "scope_boundaries": {
                "experiment_04_image_to_3d_cowl": "not_run_by_h2a (receives frozen cowl_v1)",
                "experiment_06_swap_back_verdict": "ready_for_compare=true (interface, cowl_v1_fit_ref.json & verify_cowl_fit.py delivered)",
                "experiment_07_offline_render": "ready_for_offline=true (formal GLBs, cameras/lights, 300f transforms & offline_export_guide.md delivered)",
                "physical_real_gpu_perf": "untested (no physical GPU in remote VM; ANGLE SwiftShader CPU only)",
                "human_visual_review": "pending (self-assessment separated from real-human review in REPORT.md)",
            },
        },
        "files": files_arr,
    }
    freeze_path = STATION_V1_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    # 5. Package station_v1.zip deterministically
    print("[station_v1] 4/4 Packaging exp_orbit_h2a/exchange/station_v1.zip...")
    if STATION_V1_ZIP.exists():
        STATION_V1_ZIP.unlink()
    with zipfile.ZipFile(STATION_V1_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(STATION_V1_DIR.rglob("*")):
            if p.is_file():
                rel = p.relative_to(STATION_V1_DIR.parent)
                zi = zipfile.ZipInfo(str(rel), date_time=(2026, 12, 13, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(zi, p.read_bytes())

    zip_sha = sha256_file(STATION_V1_ZIP)
    summary = {
        "station_v1_freeze_path": str(freeze_path),
        "station_v1_freeze_sha256": freeze_sha,
        "station_v1_zip_path": str(STATION_V1_ZIP),
        "station_v1_zip_bytes": STATION_V1_ZIP.stat().st_size,
        "station_v1_zip_sha256": zip_sha,
        "file_count_in_manifest": len(files_arr),
        "total_uncompressed_bytes": sum(x["bytes"] for x in files_arr),
        "cowl_v1_immutability_verified": True,
        "clean_dir_rerun_verified": clean_rerun,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
