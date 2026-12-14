#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / verify_clean_dir_repro.py
Runs step1_build_shared_proxy_scene.py (--skip-candidates) and step1_topdown_map_and_anchors.py
into a completely empty temporary output directory, verifies 0.00 px projection parity on all 15
anchors and exact camera_m1_lookback.json parity against the delivered exp_harbor_m1/data/, then cleans up.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai-pipeline-root", type=Path, required=True)
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    tmp_dir = Path(tempfile.mkdtemp(prefix="m1_clean_repro_"))
    try:
        clean_env = {k: v for k, v in os.environ.items() if k not in ("PYENV_VERSION", "PYENV_ROOT")}
        clean_env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
        subprocess.run(
            [
                "/usr/bin/blender", "--background", "--python-exit-code", "1",
                "--python", str(out_dir / "scripts/step1_build_shared_proxy_scene.py"), "--",
                "--blender-worker",
                "--ai-pipeline-root", str(args.ai_pipeline_root.resolve()),
                "--work-art-dir", str(args.work_art_dir.resolve()),
                "--e2-dir", str(args.e2_dir.resolve()),
                "--e5-dir", str(args.e5_dir.resolve()),
                "--out-dir", str(tmp_dir),
                "--skip-candidates",
            ],
            env=clean_env,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        subprocess.run(
            [
                "/usr/bin/python3", str(out_dir / "scripts/step1_topdown_map_and_anchors.py"),
                "--work-art-dir", str(args.work_art_dir.resolve()),
                "--e1-dir", str(args.e1_dir.resolve()),
                "--e2-dir", str(args.e2_dir.resolve()),
                "--out-dir", str(tmp_dir),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        # Verify exact camera matrix & anchor projection parity!
        cam_ref = json.loads((out_dir / "data/camera_m1_lookback.json").read_text())
        cam_new = json.loads((tmp_dir / "data/camera_m1_lookback.json").read_text())
        assert cam_ref["cam_to_world_4x4"] == cam_new["cam_to_world_4x4"], "Camera matrix mismatch!"
        assert cam_ref["intrinsics_K"] == cam_new["intrinsics_K"], "Camera K mismatch!"

        anc_ref = json.loads((out_dir / "data/m1_space_audit_and_anchors.json").read_text())["anchors"]
        anc_new = json.loads((tmp_dir / "data/m1_space_audit_and_anchors.json").read_text())["anchors"]
        assert len(anc_ref) == len(anc_new) == 15
        for a, b in zip(anc_ref, anc_new):
            assert a["projections"] == b["projections"], f"Anchor projection mismatch on {a['id']}"

        res = {
            "status": "PASS",
            "elapsed_s": round(time.time() - t0, 2),
            "empty_dir_repro_verified": True,
            "camera_matrix_exact_match": True,
            "anchors_15_exact_match": True,
        }
        (out_dir / "data/m1_clean_repro_check.json").write_text(json.dumps(res, indent=2) + "\n")
        print(json.dumps(res, indent=2))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
