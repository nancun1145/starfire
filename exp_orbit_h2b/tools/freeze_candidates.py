#!/usr/bin/env python3
"""
Deterministic Freeze Manifest Generator for Starfire 04 H2B.

Supports two modes:
  --mode preflight (Phase 1): writes exp_orbit_h2b/preflight/freeze_preflight.json
                              WITHOUT occupying exchange/candidates_v1/!
  --mode formal    (Phase 2): writes exp_orbit_h2b/exchange/<version_dir>/freeze.json
                              once 03 cowl_v1 and/or manual Hunyuan GLB are received.

Exact top-level schema required by 04-H2B-Asset.md:
  - version
  - status
  - inputs
  - conventions
  - files: [{path, bytes, sha256, role}]   (paths relative to manifest directory;
                                            manifest itself excluded; manifest SHA-256
                                            printed & saved to companion .sha256)
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

H2B_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = H2B_ROOT.parent
H1_SPEC = REPO_ROOT / "exp_orbit_station_h1" / "station_spec.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head_sha(repo_dir: Path) -> str:
    try:
        out = subprocess.check_output(["git", "-C", str(repo_dir), "rev-parse", "HEAD"], text=True).strip()
        return out
    except Exception:
        return "unknown"


def infer_role(rel_path: str) -> str:
    p = rel_path.replace("\\", "/")
    if p.endswith("cowl_white.png"):
        return "manual_send_single_cowl_white_bg_image"
    if p.endswith("cowl_white_raw.jpg"):
        return "manual_send_raw_generated_concept"
    if p.endswith("cowl_control_clean.png"):
        return "contour_control_image_clean"
    if p.endswith("cowl_control_annotated.png"):
        return "contour_control_engineering_sheet"
    if p.endswith("MANUAL_INSTRUCTIONS.md"):
        return "manual_hunyuan_3d_studio_instructions"
    if "debug_proxy" in p and p.endswith(".glb"):
        if "err_" in p:
            return "debug_only_injected_error_counterexample_glb"
        return "debug_only_proxy_glb_not_ai_result"
    if "debug_proxy/textures/" in p:
        return "debug_only_pbr_probe_texture"
    if "board_" in p and p.endswith(".png"):
        return "preflight_visual_proof_contact_board"
    if "renders/" in p and p.endswith(".png"):
        return "preflight_debug_render_png"
    if p.endswith("geometry_audit.json"):
        return "preflight_geometry_clearance_and_error_catch_audit"
    if p.endswith("preflight_qa_report.json"):
        return "preflight_webgl2_pbr_probe_and_telemetry_report"
    if p.endswith(".py"):
        return "reproducible_tool_script"
    if p.endswith(".js") or p.endswith(".html"):
        return "webgl2_real_pbr_viewer_and_probe"
    if p.endswith(".json"):
        return "structured_metadata_json"
    if p.endswith(".md"):
        return "documentation_markdown"
    return "supporting_artifact"


def build_preflight_manifest():
    preflight_dir = H2B_ROOT / "preflight"
    manifest_path = preflight_dir / "freeze_preflight.json"

    # Collect all tracked Phase-1 deliverables inside preflight/ and manual/send/
    entries = []
    # Include all files in preflight/ (excluding freeze_preflight.json & .sha256)
    for fp in sorted(preflight_dir.rglob("*")):
        if not fp.is_file():
            continue
        if fp.name in ("freeze_preflight.json", "freeze_preflight.json.sha256"):
            continue
        rel = fp.relative_to(preflight_dir).as_posix()
        entries.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": infer_role(rel),
        })

    # Include manual/send inputs referenced from preflight/ via ../manual/send/...
    send_dir = H2B_ROOT / "manual" / "send"
    for fp in sorted(send_dir.glob("*")):
        if not fp.is_file():
            continue
        rel = "../manual/send/" + fp.name
        entries.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": infer_role(rel),
        })

    h1_spec_sha = sha256_file(H1_SPEC) if H1_SPEC.exists() else "missing"
    manifest = {
        "version": "preflight-v1",
        "status": "phase1_preflight_only_waiting_03_cowl_v1_and_manual_hunyuan_glb",
        "inputs": {
            "h1_baseline_repo": "nancun1145/starfire",
            "h1_baseline_branch": "exp/orbit-station-h1",
            "h1_baseline_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "h1_station_spec_sha256": h1_spec_sha,
            "h1_station_spec_verified": h1_spec_sha == "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
            "upstream_03_h2a_commit": "PENDING_NOT_RECEIVED",
            "upstream_03_cowl_v1_freeze_sha256": "PENDING_NOT_RECEIVED",
            "manual_return_cowl_hunyuan_glb_sha256": "PENDING_USER_MANUAL_RUN",
            "local_working_head_sha": git_head_sha(REPO_ROOT),
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking axis (hub_fixed_spine mouth [0,0,158])",
            "color_space": "glTF PBR: baseColor & emissive decoded as sRGB (SRGB8_ALPHA8 -> linear); metallicRoughness & normal sampled strictly linear (RGBA8); ACES filmic tone map -> sRGB output",
            "camera_projection": "H1 station_spec.json vertical_fov_deg = 37.8 (35mm nominal, registered discrepancy vs true 16:9 32.27 deg), Camera A/B exact world coordinates",
            "time_convention": "10.0 s deterministic loop @ 30 fps (300 frames, t=10.0 s wrap probe)",
            "formal_exchange_reservation": "exchange/candidates_v1/ is intentionally UNOCCUPIED during Phase-1 preflight",
        },
        "files": entries,
    }

    payload = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    manifest_path.write_text(payload, encoding="utf-8")
    m_sha = sha256_file(manifest_path)
    (preflight_dir / "freeze_preflight.json.sha256").write_text(f"{m_sha}  freeze_preflight.json\n", encoding="utf-8")
    print(f"Wrote {manifest_path} ({len(entries)} files), manifest SHA-256 = {m_sha}")


def build_formal_manifest(version_dir: str, h2a_commit: str, h2a_freeze_sha: str, status: str):
    target_dir = H2B_ROOT / "exchange" / version_dir
    if not target_dir.exists():
        raise SystemExit(f"Formal exchange directory does not exist yet: {target_dir}")
    manifest_path = target_dir / "freeze.json"
    entries = []
    for fp in sorted(target_dir.rglob("*")):
        if not fp.is_file() or fp.name in ("freeze.json", "freeze.json.sha256"):
            continue
        rel = fp.relative_to(target_dir).as_posix()
        entries.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": infer_role(rel),
        })
    h1_spec_sha = sha256_file(H1_SPEC) if H1_SPEC.exists() else "missing"
    manifest = {
        "version": version_dir,
        "status": status,
        "inputs": {
            "h1_baseline_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "h1_station_spec_sha256": h1_spec_sha,
            "upstream_03_h2a_commit": h2a_commit,
            "upstream_03_cowl_v1_freeze_sha256": h2a_freeze_sha,
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking axis (hub_fixed_spine mouth [0,0,158])",
            "color_space": "glTF PBR: baseColor & emissive sRGB -> linear; metallicRoughness & normal linear; ACES -> sRGB",
            "camera_projection": "H1 station_spec.json vertical_fov_deg = 37.8, Camera A/B exact",
            "time_convention": "10.0 s deterministic loop @ 30 fps (300 frames, t=10.0 s wrap probe)",
        },
        "files": entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m_sha = sha256_file(manifest_path)
    (target_dir / "freeze.json.sha256").write_text(f"{m_sha}  freeze.json\n", encoding="utf-8")
    print(f"Wrote {manifest_path} ({len(entries)} files), manifest SHA-256 = {m_sha}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("preflight", "formal"), default="preflight")
    ap.add_argument("--version-dir", default="candidates_v1")
    ap.add_argument("--h2a-commit", default="UNKNOWN")
    ap.add_argument("--h2a-freeze-sha", default="UNKNOWN")
    ap.add_argument("--status", default="frozen")
    args = ap.parse_args()

    if args.mode == "preflight":
        build_preflight_manifest()
    else:
        build_formal_manifest(args.version_dir, args.h2a_commit, args.h2a_freeze_sha, args.status)


if __name__ == "__main__":
    main()
