#!/usr/bin/env python3
"""
Freeze exchange/weathering_w1_v1/, generate SHA256SUMS for exp_weathering_w1/,
and package clean deliverable ZIP /home/antigravity/exp_weathering_w1_v1.zip.

Excludes __pycache__, *.pyc, temporary scratch files, and external raw base plate
(which remains read-only in exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def freeze_and_package(repo_root: Path, zip_out: Path) -> dict:
    w1_dir = repo_root / "exp_weathering_w1"
    ex_dir = w1_dir / "exchange" / "weathering_w1_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    # Copy frozen handoff assets into exchange/weathering_w1_v1/
    copies = [
        (w1_dir / "data" / "pier_surface_v1.json", ex_dir / "pier_surface_v1.json"),
        (w1_dir / "data" / "presets.json", ex_dir / "presets.json"),
        (w1_dir / "layers" / "weathering_mask_rgba.png", ex_dir / "weathering_mask_rgba.png"),
        (w1_dir / "layers" / "weathering_aux_rgba.png", ex_dir / "weathering_aux_rgba.png"),
        (w1_dir / "layers" / "protected_mask_roi.png", ex_dir / "protected_mask_roi.png"),
        (w1_dir / "layers" / "arch_void_mask_roi.png", ex_dir / "arch_void_mask_roi.png"),
        (w1_dir / "tools" / "generate_weathering_masks.py", ex_dir / "generate_weathering_masks.py"),
        (w1_dir / "tools" / "verify_weathering_w1.py", ex_dir / "verify_weathering_w1.py"),
    ]
    for src, dst in copies:
        assert src.exists(), f"Missing required handoff source: {src}"
        shutil.copy2(src, dst)

    # Build exchange freeze_manifest.json
    ex_files = []
    game_required_bytes = 0
    game_required_names = {"weathering_mask_rgba.png", "weathering_aux_rgba.png", "presets.json"}
    shot_only_names = {
        "weathering_mask_rgba.png",
        "weathering_aux_rgba.png",
        "protected_mask_roi.png",
        "arch_void_mask_roi.png",
        "pier_surface_v1.json",
    }
    for p in sorted(ex_dir.iterdir()):
        if p.is_file() and p.name != "freeze_manifest.json":
            sz = p.stat().st_size
            if p.name in game_required_names:
                game_required_bytes += sz
            ex_files.append({
                "path": p.name,
                "bytes": sz,
                "sha256": sha256_file(p),
                "scope": "shot_specific_pixel_asset" if p.name in shot_only_names else "transferable_rule_or_tool",
                "game_runtime_required": p.name in game_required_names,
            })

    freeze_manifest = {
        "package": "weathering_w1_v1",
        "upstream_plate_commit": "0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
        "upstream_proxy_commit": "0061284fb0228e5b521bb60feac5420ca502f799",
        "base_plate": {
            "repo_rel_path": "exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png",
            "sha256": "450455226e03425f2413b771cb4ea950bde31931f573c6314630bbc737d1f8cb",
            "bundled_in_exchange": False,
            "reason": "External read-only base plate; not modified or duplicated.",
        },
        "camera_id": "Cam_L3",
        "roi_xywh": [548, 356, 192, 256],
        "game_runtime_incremental_bytes": game_required_bytes,
        "files": ex_files,
    }
    manifest_path = ex_dir / "freeze_manifest.json"
    manifest_path.write_text(json.dumps(freeze_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Collect all clean files inside exp_weathering_w1/ (excluding __pycache__, *.pyc, SHA256SUMS itself)
    def is_clean(p: Path) -> bool:
        if not p.is_file():
            return False
        if "__pycache__" in p.parts or p.suffix == ".pyc" or p.name.startswith("_tmp_"):
            return False
        if p.name == "SHA256SUMS":
            return False
        return True

    all_files = sorted(p for p in w1_dir.rglob("*") if is_clean(p))

    # Write SHA256SUMS relative to exp_weathering_w1/
    sums_lines = [f"{sha256_file(p)}  {p.relative_to(w1_dir).as_posix()}" for p in all_files]
    sums_path = w1_dir / "SHA256SUMS"
    sums_path.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    # Package clean ZIP (deterministic ordering)
    zip_files = all_files + [sums_path]
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in zip_files:
            arcname = f"exp_weathering_w1/{p.relative_to(w1_dir).as_posix()}"
            zf.write(p, arcname=arcname)

    return {
        "exchange_files_count": len(ex_files),
        "game_runtime_incremental_bytes": game_required_bytes,
        "freeze_manifest_sha256": sha256_file(manifest_path),
        "total_packaged_files": len(zip_files),
        "sha256sums_sha256": sha256_file(sums_path),
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze exchange/weathering_w1_v1 and create deliverable ZIP.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w1_v1.zip"))
    args = parser.parse_args()
    print(json.dumps(freeze_and_package(args.repo_root, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
