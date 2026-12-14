#!/usr/bin/env python3
"""
Starfire 05 H3b — Freeze exchange/h3b_hub_v1/, Verify Live Open & External Deps, Package ZIP.

Generates strict freeze.json (excluding freeze.json itself), prints freeze.json SHA-256,
verifies live Playwright open (0 HTTP errors, 0 console errors), and builds downloadable ZIP.
"""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import shutil
import socketserver
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
EXCH = EXP_DIR / "exchange/h3b_hub_v1"
ZIP_OUT = REPO_ROOT.parent / "exp_orbit_h3b_deliverable.zip"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(root: Path):
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def copy_with_purpose(src: Path, dst_rel: str, purpose: str, records: list):
    if not src.exists():
        raise FileNotFoundError(f"Missing required deliverable for h3b_hub_v1: {src}")
    dst = EXCH / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    records.append({
        "relative_path": dst_rel,
        "bytes": dst.stat().st_size,
        "sha256": sha256_file(dst),
        "purpose": purpose,
    })


def verify_live_open():
    httpd, port = start_server(REPO_ROOT)
    results = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
            ],
        )
        for name, rel_url in [
            ("root_index", "exp_orbit_h3b/index.html"),
            ("exchange_index", "exp_orbit_h3b/exchange/h3b_hub_v1/interactive/index.html"),
        ]:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            http_errs = []
            console_errs = []
            page.on("response", lambda r: http_errs.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: console_errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/{rel_url}", wait_until="networkidle")
            page.wait_for_function("() => window.__H3B_READY__ === true", timeout=60000)
            # Exercise interactive tier switches A -> B -> C -> FAIL -> A
            for tier in ("B", "C", "FAIL", "A"):
                page.click(f'button[data-tier="{tier}"]')
                page.wait_for_timeout(120)
            # Check Tab 2 video comparator loads cleanly
            page.click('button[data-tab="viewVideo"]')
            page.wait_for_timeout(200)
            stats = page.evaluate("() => window.__H3B_RENDERER__.getResourceStats()")
            results[name] = {
                "url": rel_url,
                "http_errors": http_errs,
                "console_errors": console_errs,
                "ready": True,
                "resource_stats": stats,
                "pass": (len(http_errs) == 0 and len(console_errs) == 0),
            }
            page.close()
        browser.close()
    httpd.shutdown()
    return results


def main():
    if EXCH.exists():
        shutil.rmtree(EXCH)
    EXCH.mkdir(parents=True, exist_ok=True)

    records = []
    # Core docs & pairing manifest
    copy_with_purpose(EXP_DIR / "paired_input.json", "paired_input.json", "Pinned upstream input commits, SHA-256 hashes, and exact baseline runtime contract", records)
    copy_with_purpose(EXP_DIR / "PAIRING_ERRATA.md", "PAIRING_ERRATA.md", "1-page pairing errata separating 04 P v2 vs 05 O/K vs 05 Old P coverage columns", records)
    copy_with_purpose(EXP_DIR / "REPORT.md", "REPORT.md", "Full Chinese visual decision & technical report (verdict first, cost/perf deltas, H4 reuse)", records)
    copy_with_purpose(EXP_DIR / "HANDOFF.md", "HANDOFF.md", "Reproducibility commands, interactive entry, offline assets, and unpushed handoff notice", records)

    # Sample zone definition & UV audit
    copy_with_purpose(EXP_DIR / "deliverables/sample_zone_uv_audit.json", "sample_zone/sample_zone_uv_audit.json", "Fore-hub PID 101/102/22 mask coverage, UV0 overlap audit, and 4-band disambiguation", records)
    copy_with_purpose(EXP_DIR / "deliverables/board_sample_zone_uv_overlap.png", "sample_zone/board_sample_zone_uv_overlap.png", "UV0 overlap heatmaps for cowl (19.9%/12.0%) and hub collar (100% tiled)", records)
    copy_with_purpose(EXP_DIR / "deliverables/board_sample_zone_mask_landmarks.png", "sample_zone/board_sample_zone_mask_landmarks.png", "GPU depth-tested sample-zone mask overlay and 4 landmarks (lit face, bevels, collar groove, protected lamps)", records)

    # Reproducible offline & evaluation scripts
    for sname, purp in [
        ("fetch_h3b_inputs.py", "Deterministic read-only fetcher & SHA-256 verifier for pinned H2A and H3 v1 inputs"),
        ("build_pairing_errata.py", "Generates P v2 vs O/K vs Old P errata board and lossless PNG verification"),
        ("inspect_sample_zone.py", "Audits cowl and hub collar UV0 overlap and geometry bounds"),
        ("render_sample_zone_mask_board.py", "Verifies bit-identical A == 04 P v2 and renders 4-landmark mask board"),
        ("bake_hub_h3b.py", "Blender 4.0.2 C++ BVH offline baker for Tier B structure, Tier C K-sourced paint, and Fail CE"),
        ("run_h3b_eval.py", "Automated A/B/C/C0 gate, 6.5-9.2s short clips, 4-way stress + relight failure audit, sync benchmarks"),
    ]:
        copy_with_purpose(EXP_DIR / "tools" / sname, f"scripts/{sname}", purp, records)

    # Runtime baked textures (Tier B, Tier C, Deliberate Failure CE)
    copy_with_purpose(EXP_DIR / "assets/baked/hub_struct_B_1024.png", "baked_textures/hub_struct_B_1024.png", "Tier B 1024x1024 RGBA8 4-band object-space structural map (BVH AO, convex bevel, concave crease)", records)
    copy_with_purpose(EXP_DIR / "assets/baked/hub_paint_C_1024.png", "baked_textures/hub_paint_C_1024.png", "Tier C 1024x1024 RGBA8 4-band object-space transferable painterly delta & bristle roughness from K sources", records)
    copy_with_purpose(EXP_DIR / "assets/baked/hub_fail_baked_sun_spec_1024.png", "baked_textures/hub_fail_baked_sun_spec_1024.png", "Deliberate failure counterexample map: fixed sun_default direct illumination & Cam A specular baked in", records)
    copy_with_purpose(EXP_DIR / "assets/baked/bake_manifest.json", "baked_textures/bake_manifest.json", "Exact offline bake timing, BVH ray count, band stats, and file hashes", records)

    # Minimal P-only interactive player & shader (with path adjusted cleanly inside exchange/h3b_hub_v1/interactive/)
    # Rewrite script src in exchange copy so interactive/index.html works directly from exchange/h3b_hub_v1/interactive/!
    idx_src = (EXP_DIR / "index.html").read_text(encoding="utf-8")
    idx_exch = idx_src.replace(
        '<script src="../exp_orbit_station_h1/js/station_math.js"></script>',
        '<script src="../../../../exp_orbit_station_h1/js/station_math.js"></script>',
    ).replace(
        '<script src="../exp_orbit_h2_compare/web/js/h2_compare_loader.js"></script>',
        '<script src="../../../../exp_orbit_h2_compare/web/js/h2_compare_loader.js"></script>',
    ).replace(
        '<script src="./web/js/h3b_renderer.js"></script>',
        '<script src="./h3b_renderer.js"></script>',
    ).replace(
        "const repoRel = isExchange ? '../../..' : '..';",
        "const repoRel = isExchange ? '../../../..' : '..';",
    ).replace(
        "const h3bRel = isExchange ? '../..' : '.';",
        "const h3bRel = isExchange ? '../../..' : '.';",
    ).replace(
        "h3bShaderUrl: `${h3bRel}/web/shaders/f3_h3b_hub.frag.glsl`,",
        "h3bShaderUrl: isExchange ? './f3_h3b_hub.frag.glsl' : './web/shaders/f3_h3b_hub.frag.glsl',",
    )
    inter_dir = EXCH / "interactive"
    inter_dir.mkdir(parents=True, exist_ok=True)
    p_idx = inter_dir / "index.html"
    p_idx.write_text(idx_exch, encoding="utf-8")
    records.append({
        "relative_path": "interactive/index.html",
        "bytes": p_idx.stat().st_size,
        "sha256": sha256_file(p_idx),
        "purpose": "Minimal P-only interactive viewer (synchronized P v2/O/K/OldP video comparator + live WebGL2 A/B/C/C0/Fail)",
    })
    copy_with_purpose(EXP_DIR / "web/js/h3b_renderer.js", "interactive/h3b_renderer.js", "Minimal P-only WebGL2 renderer preserving 04 v2 pipeline without H2B candidates", records)
    copy_with_purpose(EXP_DIR / "web/shaders/f3_h3b_hub.frag.glsl", "interactive/f3_h3b_hub.frag.glsl", "Strictly gated Fore-Hub fragment shader (all-OFF restores A bit-identically)", records)

    # Visual boards & short clips & 1080p representative frames
    for bname, purp in [
        ("board_errata_Pv2_vs_OK_and_oldP.png", "Same-timestamp comparison board: 04 P v2 vs 05 O vs 05 K vs 05 Old P (Fail)"),
        ("board_baked_maps_B_C_Fail.png", "Diagnostic sheet of Tier B structural channels, Tier C paint delta, and Fail CE map"),
        ("board_abc_fullframe_t3p5_t8p0.png", "Normal viewing-distance full-frame A/B/C/K comparison at t=3.5s and t=8.0s"),
        ("board_abc_crops_1to1_t3p5_t8p0.png", "Exact 1:1 native pixel fore-hub crops (1080p & 720p) comparing A/B/C/C0/O/K/Concept"),
        ("board_h3b_stress_tests_and_failure.png", "4-way stress test board (Cam B, Reverse Sun, Cargo Pod, Combined) + caught Fail CE"),
    ]:
        copy_with_purpose(EXP_DIR / "deliverables" / bname, f"media/{bname}", purp, records)

    for cname, purp in [
        ("clip_A_6p5_9p2_720p.mp4", "Native-speed 720p 30fps short clip (t=6.5-9.2s) for Tier A baseline"),
        ("clip_B_6p5_9p2_720p.mp4", "Native-speed 720p 30fps short clip (t=6.5-9.2s) for Tier B structural bake"),
        ("clip_C_6p5_9p2_720p.mp4", "Native-speed 720p 30fps short clip (t=6.5-9.2s) for Tier C structural + brushwork"),
        ("clip_compare_ABC_6p5_9p2_720p.mp4", "Synchronized 3-way A/B/C comparison clip with 2x fore-hub zoom (t=6.5-9.2s)"),
    ]:
        p_clip = EXP_DIR / "deliverables" / cname
        if p_clip.exists():
            copy_with_purpose(p_clip, f"media/{cname}", purp, records)

    rep_dir = EXP_DIR / "deliverables/rep_1080p"
    if rep_dir.exists():
        for png in sorted(rep_dir.glob("*.png")):
            copy_with_purpose(png, f"media/rep_1080p/{png.name}", f"1080p representative still frame ({png.stem})", records)

    # Metrics JSONs
    for mname, purp in [
        ("pairing_errata_check.json", "Exact FFprobe metadata and lossless PNG diff check for pairing errata"),
        ("h3b_gate_metrics.json", "A/B/C/C0 bleed audit, luminance/contrast stats, and all-OFF restore check"),
        ("h3b_eval_summary.json", "Short-clip temporal metrics, 4-way stress relight audit, SwiftShader P50/P95 & CPU video decode benchmarks"),
    ]:
        copy_with_purpose(EXP_DIR / "deliverables" / mname, f"metrics/{mname}", purp, records)

    # Sort files deterministically
    records.sort(key=lambda r: r["relative_path"])

    # Verify live open in headless Chromium BEFORE freezing!
    live_check = verify_live_open()
    print("[Verify Live Open]:", json.dumps(live_check, indent=2, ensure_ascii=False))
    if not all(v["pass"] for v in live_check.values()):
        raise RuntimeError(f"Live open verification failed! {live_check}")

    # Load verified pinned inputs
    paired = json.loads((EXP_DIR / "paired_input.json").read_text(encoding="utf-8"))
    freeze_obj = {
        "bundle_version": "h3b_hub_v1",
        "experiment": "05-H3b-Hub (Fore-Hub Real-Time Material Bake Add-on to 07 H3)",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_parent_commit": "d038e3a0a41a059a11b6ce3049193d21c999c9f2",
        "target_branch": "exp/orbit-h3b",
        "pinned_inputs": paired.get("pinned_read_only_sources", {}),
        "coordinate_and_color_conventions": {
            "coordinate_system": "Right-handed meters, +Y up, docking axis +Z",
            "color_pipeline": "Linear RGB shading -> ACES filmic tonemap (exposure=1.00) -> sRGB transfer",
            "baseline_shader": "04 H2 v2 F3 (f3Mode=0, strokeStrength=0.90, strokeScale=0.026, normalStrength=1.35, legacyShuttleFade=false)",
            "sample_zone_scope": "Fore-Hub octagonal cowl (PID 101 ceramic, PID 102 graphite) + adjacent collar & inner bore liner (PID 22) ONLY; lamps PID 103/23 and all other station/ring/shuttle/pod/planet parts strictly untouched",
        },
        "supported_scope": {
            "dynamic_cameras": ["camera_A", "camera_B", "arbitrary orbital camera (view-independent B & C)"],
            "dynamic_lighting": ["sun_default", "sun_relight_stress", "arbitrary sun direction (no baked direct shadows/specular)"],
            "dynamic_actors": ["rotating habitat ring", "approaching/fading cargo shuttle", "optional cargo_pod_01"],
            "excluded_candidates": ["R_manual", "R_transfer", "G_cleaned (never loaded; P-only minimal pipeline)"],
        },
        "external_dependencies_verified": {
            "in_repo_same_commit_d038e3a0": [
                "exp_orbit_station_h1/station_spec.json",
                "exp_orbit_station_h1/js/station_math.js",
                "exp_orbit_h2_compare/web/js/h2_compare_loader.js",
                "exp_orbit_h2_compare/web/shaders/station_common.vert.glsl",
                "exp_orbit_h2_compare/web/shaders/planet_ray_sphere.frag.glsl",
                "exp_orbit_h2_compare/exchange/h2_eval_v2/media/videos/P_10s_720p_clean_v2.mp4",
                "assets/maps/planet_albedo_land.webp",
                "assets/maps/planet_albedo_ocean.webp",
            ],
            "fetched_deterministically_by_fetch_h3b_inputs_py": [
                ".pinned_inputs/exp_orbit_h2a/exchange/station_v1/assets/meshes/*.glb (commit 443d8d0393)",
                ".pinned_inputs/exp_orbit_h2a/exchange/cowl_v1/cowl.glb (commit 443d8d0393)",
                ".pinned_inputs/exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_{O,K,P}_10s_720p.mp4 (commit 51071c1043)",
            ],
            "live_chromium_verification": live_check,
        },
        "manifest_rule": "Lists every file in exchange/h3b_hub_v1/ strictly excluding freeze.json itself.",
        "file_count": len(records),
        "total_bytes": sum(r["bytes"] for r in records),
        "files": records,
    }

    p_freeze = EXCH / "freeze.json"
    p_freeze.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(p_freeze)
    print(f"[FREEZE OK] {p_freeze} | files={len(records)}, total_bytes={freeze_obj['total_bytes']}")
    print(f"[FREEZE SHA-256] {freeze_sha}")

    # Build downloadable ZIP containing full exp_orbit_h3b/ (excluding .pinned_inputs, renders_tmp, __pycache__)
    if ZIP_OUT.exists():
        ZIP_OUT.unlink()
    zip_count = 0
    with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(EXP_DIR.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(EXP_DIR)
            if rel.parts[0] in (".pinned_inputs", "renders_tmp", "__pycache__"):
                continue
            if p.suffix == ".pyc":
                continue
            zf.write(p, arcname=str(Path("exp_orbit_h3b") / rel))
            zip_count += 1
    zip_sha = sha256_file(ZIP_OUT)
    print(f"[ZIP OK] {ZIP_OUT} | files={zip_count}, bytes={ZIP_OUT.stat().st_size}, sha256={zip_sha}")


if __name__ == "__main__":
    main()
