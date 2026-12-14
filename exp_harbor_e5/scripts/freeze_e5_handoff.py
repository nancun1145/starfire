#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / freeze_e5_handoff.py
Runs under /usr/bin/python3:
  /usr/bin/python3 exp_harbor_e5/scripts/freeze_e5_handoff.py \
    --out-dir /home/antigravity/starfire_harbor_e5/exp_harbor_e5

Builds the frozen Dialog-1 handoff package at:
  exp_harbor_e5/exchange/worker_e5_v1/
including:
  - worker_rgba/f000..239.png         (240 straight 8-bit sRGB RGBA)
  - worker_depth_m_u16/f000..239.png  (240 0-AA uint16 depth, 0.003 m/step, E2 format)
  - worker_id/f000..239.png           (240 0-AA uint8 ID 101..107, E2 format)
  - worker_rg16_id/f000..239.png      (240 0-AA RGBA RG16+ID, E3 replay drop-in format)
  - deck_A_T3_alpha/f000..239.png     (240 8-bit T3 shadow alpha ROI [595,347,477,133])
  - worker_e5_manifest.json           (complete frame mapping + ROI + drop-in replacement guide)
  - scene/worker_e5_modular.glb       (493 KB portable modular glTF asset)
  - scripts/{build_e5_worker_rig.py, render_e5_worker_layers.py, composite_e5_A_T3.py, build_e5_replay_bundle.py}
  - freeze.json                       (SHA-256 manifest of all files excluding freeze.json itself)
"""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def dir_size_bytes(d: Path) -> int:
    return sum(p.stat().st_size for p in d.rglob("*") if p.is_file())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    ex_dir = out_dir / "exchange" / "worker_e5_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    # Copy all 240-frame drop-in worker layers
    layer_copies = [
        ("layers/worker_e5_f1_rgba", "worker_rgba"),
        ("layers/worker_e5_f1_depth_m_u16", "worker_depth_m_u16"),
        ("layers/worker_e5_f1_id", "worker_id"),
        ("layers/worker_e5_f1_rg16_id", "worker_rg16_id"),
        ("layers/deck_A_T3_alpha_e5_f1", "deck_A_T3_alpha"),
    ]
    for src_rel, dst_rel in layer_copies:
        src_d = out_dir / src_rel
        dst_d = ex_dir / dst_rel
        dst_d.mkdir(parents=True, exist_ok=True)
        files = sorted(src_d.glob("f*.png"))
        assert len(files) == 240, f"{src_rel} expected 240 frames, got {len(files)}"
        for fp in files:
            shutil.copy2(fp, dst_d / fp.name)

    # Copy portable GLB & deterministic generator scripts
    (ex_dir / "scene").mkdir(parents=True, exist_ok=True)
    shutil.copy2(out_dir / "scene/worker_e5_modular.glb", ex_dir / "scene/worker_e5_modular.glb")

    (ex_dir / "scripts").mkdir(parents=True, exist_ok=True)
    for sname in (
        "build_e5_worker_rig.py",
        "render_e5_worker_layers.py",
        "composite_e5_A_T3.py",
        "build_e5_replay_bundle.py",
    ):
        shutil.copy2(out_dir / "scripts" / sname, ex_dir / "scripts" / sname)

    # Write drop-in worker_e5_manifest.json with explicit E3 frame mapping & replacement contract
    w_man = json.loads((out_dir / "data/worker_e5_f1_manifest.json").read_text())
    frame_map = {}
    for f in range(240):
        k = f"{f:03d}"
        rec = w_man["frames"][k]
        frame_map[k] = {
            "frame": f,
            "timeSec": round(f / 24.0, 6),
            "workerRoi": rec["workerRoi"],
            "rgbaPath": f"worker_rgba/f{k}.png",
            "rg16IdPath": f"worker_rg16_id/f{k}.png",
            "depthU16Path": f"worker_depth_m_u16/f{k}.png",
            "idPath": f"worker_id/f{k}.png",
            "deckShadowAlphaPath": f"deck_A_T3_alpha/f{k}.png",
            "deckShadowRoi": [595, 347, 477, 133],
            "alphaPx": rec["alphaPx"],
            "validDepthPx": rec["validDepthPx"],
        }

    handoff_manifest = {
        "schema": "starfire_e5_worker_handoff_manifest_v1",
        "version": "worker_e5_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "frameCount": 240,
        "fps": 24,
        "resolution": [1344, 756],
        "depthStepM": 0.003,
        "depthEpsM": 0.008,
        "alphaConvention": "straight_8bit_srgb_rgba",
        "shadowFormula": "deck_lin = plate_lin * (1 - shd_a) + [0.022, 0.017, 0.012] * shd_a (strictly inside receiver_deck & ~static_shadow_mask)",
        "replacesInE3": {
            "worker_draped_rgba": "worker_rgba/f{000..239}.png",
            "rg16_depth/worker": "worker_rg16_id/f{000..239}.png",
            "deck_A_T3": "deck_A_T3_alpha/f{000..239}.png (or regenerate RGB patches via scripts/composite_e5_A_T3.py)",
            "workerRoi": "frames[k].workerRoi (MUST update ROI per frame from E3 workerRoi to E5 workerRoi!)",
        },
        "modularAssets": {
            "glb": "scene/worker_e5_modular.glb",
            "blendInParentDir": "../../scene/scene_e5_worker.blend",
            "baseMeshes17": "E5_Base_* (watertight 1.7400 m body, sandals, split soles ID 102..105, palms ID 106/107)",
            "swappableGarments7": [
                "E5_Mod_TunicUpper",
                "E5_Mod_SleeveCuffs_L",
                "E5_Mod_SleeveCuffs_R",
                "E5_Mod_ShoulderCloth",
                "E5_Mod_TunicHem",
                "E5_Mod_WorkApron",
                "E5_Mod_BeltAndPouch",
            ],
        },
        "frames": frame_map,
    }
    (ex_dir / "worker_e5_manifest.json").write_text(json.dumps(handoff_manifest, indent=2, ensure_ascii=False) + "\n")

    # Compute exact size breakdown (Game Extra Download vs Handoff vs Raw Production)
    game_rgba_b = dir_size_bytes(ex_dir / "worker_rgba")
    game_rg16_b = dir_size_bytes(ex_dir / "worker_rg16_id")
    game_shd_alpha_b = dir_size_bytes(ex_dir / "deck_A_T3_alpha")
    game_man_b = (ex_dir / "worker_e5_manifest.json").stat().st_size
    e2_depth_id_b = dir_size_bytes(ex_dir / "worker_depth_m_u16") + dir_size_bytes(ex_dir / "worker_id")

    # Hash all files in exchange/worker_e5_v1/ excluding freeze.json
    file_entries = []
    for fp in sorted(p for p in ex_dir.rglob("*") if p.is_file()):
        rel = fp.relative_to(ex_dir).as_posix()
        file_entries.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
        })

    freeze = {
        "version": "worker_e5_v1",
        "status": "FROZEN_FOR_HANDOFF",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "e2_v1": {
                "repo": "nancun1145/starfire",
                "commit": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
                "path": "exp_harbor_e2/exchange/e2_v1/freeze.json",
                "freeze_sha256": "13d8002fc56e7499ec86f624cf051377e70d03e6146f4d69cca42a1661af255b",
            },
            "plate_v1": {
                "repo": "nancun1145/starfire",
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "path": "exp_harbor_work_art/exchange/plate_v1/freeze.json",
                "freeze_sha256": "404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa",
            },
            "harbor_final_v1": {
                "repo": "nancun1145/starfire",
                "commit": "9901620953a02327b86d47400652cd495a568bad",
                "path": "exp_harbor_e3/exchange/harbor_final_v1/freeze.json",
                "freeze_sha256": "7a630885ed1393beb8f8c9aff4136577570f3a590a7657c5891207c091eeca4a",
            },
        },
        "conventions": {
            "camera": "Cam_E0_Work, 35 mm, 1344x756, meters, Z-up, 24 fps, f0..239 (10.0s)",
            "baseline_comparison": "E3 A_T3 (identical E2 trajectories, E3 F1 ship, crate, T3 sun shadow math, SUN_DIR, plate.png, static depth, state gate)",
            "worker_invariants": "rest_height=1.7400 m exact, 26-bone E2_WorkerRig unmodified, pass_index 101=body/garments, 102..105=split soles, 106/107=left/right palms (±0.202 m inner planes)",
            "depth_encoding": "linear camera-space Z in meters, step=0.003 m/unit, 0=invalid, 0-AA; RG16+ID stores R=u16>>8, G=u16&0xff, B=pass_index, A=255; 2-pass 8-neighbor AA edge dilation; depth_eps_m=0.008",
            "color_and_alpha": "8-bit straight sRGB RGBA (IEC 61966-2-1, non-premultiplied PNG), Cycles Standard view transform + analytical Narkowicz ACES baked in Emission shader, 4-spp Blackman-Harris, +0.25 px Cycles ROI border bias; compositing in linear Rec.709 with single final sRGB encode",
            "t3_deck_shadow": "recomputed analytically from E5 worker alpha (unioned with held crate alpha on f0..119) via scripts/composite_e5_A_T3.py; stored compactly as 8-bit deck_A_T3_alpha/f000..239.png (477x133 ROI [595,347,477,133])",
        },
        "volume_breakdown_bytes": {
            "game_runtime_worker_rgba_240f": game_rgba_b,
            "game_runtime_worker_rg16_id_240f": game_rg16_b,
            "game_runtime_deck_shadow_alpha_240f": game_shd_alpha_b,
            "game_runtime_manifest_json": game_man_b,
            "game_runtime_total_with_alpha_shadow": game_rgba_b + game_rg16_b + game_shd_alpha_b + game_man_b,
            "game_runtime_total_with_shader_generator_no_shadow_tex": game_rgba_b + game_rg16_b + game_man_b,
            "e2_compat_depth_u16_and_id_240f": e2_depth_id_b,
            "handoff_total_excluding_freeze_json": sum(e["bytes"] for e in file_entries),
        },
        "file_count": len(file_entries),
        "files": file_entries,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n")
    freeze_sha = sha256_file(freeze_path)

    print(json.dumps({
        "status": "OK",
        "exchange_dir": str(ex_dir),
        "file_count": len(file_entries),
        "freeze_json_sha256": freeze_sha,
        "volume_breakdown_bytes": freeze["volume_breakdown_bytes"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
