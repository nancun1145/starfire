#!/usr/bin/env python3
"""
Starfire H5 — Cut-Continuity Board Builder, Frozen Handoff Packager (elevator_h5_v1),
and Clean-Directory Isolated Chromium Verifier.

Generates:
  1. deliverables/boards/board_05_video_cut_continuity.png (exact before/after cut frames!)
  2. exchange/elevator_h5_v1/ (self-contained offline review bundle with ZERO upstream binary copies!)
  3. exchange/elevator_h5_v1/review_page.html (standalone offline review page)
  4. exchange/elevator_h5_v1/freeze.json (strict SHA-256 manifest EXCLUDING itself)
  5. Clean isolated-directory Headless Chromium verification (asserts 0 HTTP 404, 0 console/page errors,
     all images & MP4 videos load cleanly).
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import shutil
import socketserver
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from PIL import Image, ImageDraw, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
H5_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H5_ROOT.parent
EXCHANGE_DIR = H5_ROOT / "exchange" / "elevator_h5_v1"
SPEC_PATH = H5_ROOT / "h5_orbit_spec.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p, size) if Path(p).exists() else ImageFont.load_default()


def build_cut_continuity_board() -> Path:
    cuts_dir = H5_ROOT / "deliverables" / "frames" / "cut_boundaries"
    out_p = H5_ROOT / "deliverables" / "boards" / "board_05_video_cut_continuity.png"
    pw, ph = 640, 360
    pad, top_h, cap_h = 16, 72, 34
    W = pad * 3 + pw * 2
    H = top_h + (cap_h + ph) * 2 + pad * 3
    img = Image.new("RGB", (W, H), (11, 15, 24))
    dr = ImageDraw.Draw(img)
    f_t = load_font(21, bold=True)
    f_s = load_font(14, bold=False)
    f_l = load_font(14, bold=True)

    dr.text((pad, 14), "9.4 s Native-Speed Reel — Frame-Exact Cut-Boundary Continuity Verification", fill=(236, 241, 248), font=f_t)
    dr.text((pad, 43), "Top Row: Cut 1 (2.80 s NEW Global L0 -> NEW Mid-Orbit 2,400 m)  |  Bottom Row: Cut 2 (5.20 s NEW Mid-Orbit 841 m -> REUSED Untouched H4b)", fill=(162, 180, 206), font=f_s)

    grid = [
        [
            (cuts_dir / "cut1_before_s1_f083.png", "BEFORE CUT 1 (f=083, t=2.77s) · NEW Global L0 Push-In End", (72, 168, 246)),
            (cuts_dir / "cut1_after_s2_f084.png",  "AFTER CUT 1 (f=084, t=2.80s) · NEW Mid-Orbit Start D=2,400 m", (224, 166, 62)),
        ],
        [
            (cuts_dir / "cut2_before_s2_f155.png",     "BEFORE CUT 2 (f=155, t=5.17s) · NEW Mid-Orbit End D=841 m (1.0x True)", (224, 166, 62)),
            (cuts_dir / "cut2_after_s3_h4b_f156.png",  "AFTER CUT 2 (f=156, t=5.20s) · REUSED Untouched H4b t_h4b=1.00 s", (78, 198, 134)),
        ],
    ]
    for ri, row in enumerate(grid):
        y0 = top_h + pad + ri * (cap_h + ph + pad)
        for ci, (fp, lbl, bar) in enumerate(row):
            x0 = pad + ci * (pw + pad)
            dr.rectangle([x0 - 1, y0 - 1, x0 + pw + 1, y0 + cap_h + ph + 1], fill=(18, 24, 38), outline=(54, 72, 102))
            dr.rectangle([x0, y0, x0 + 6, y0 + cap_h], fill=bar)
            dr.text((x0 + 14, y0 + 8), lbl, fill=(236, 241, 248), font=f_l)
            im = Image.open(fp).convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)
            img.paste(im, (x0, y0 + cap_h))

    out_p.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_p)
    print(f"[H5 Package] Built cut-continuity board -> {out_p}")
    return out_p


def populate_exchange_bundle() -> List[Dict[str, object]]:
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)
    EXCHANGE_DIR.mkdir(parents=True, exist_ok=True)

    # Curated copy map: (src_path, dst_rel_path, role)
    # Zero upstream GLB / raw H4b video duplication!
    copy_plan = [
        (H5_ROOT / "REPORT.md", "REPORT.md", "experiment_h5_chinese_report_md"),
        (H5_ROOT / "HANDOFF.md", "HANDOFF.md", "experiment_h5_handoff_guide_md"),
        (SPEC_PATH, "spec/h5_orbit_spec.json", "canonical_h5_global_to_local_spec_json"),
        (H5_ROOT / "deliverables/reports/h5_continuity_audit.json", "reports/h5_continuity_audit.json", "automated_cross_scale_continuity_audit_json"),
        (H5_ROOT / "deliverables/videos/video_manifest.json", "reports/video_manifest.json", "video_timeline_and_ffmpeg_decode_manifest_json"),
        (H5_ROOT / "deliverables/concept/h5_storyboard_concept.jpg", "concept/h5_storyboard_concept.jpg", "concept_first_three_panel_storyboard_jpg"),
        (H5_ROOT / "deliverables/concept/CONCEPT_DECISIONS.md", "concept/CONCEPT_DECISIONS.md", "concept_first_composition_decisions_md"),
        # 5 Review Boards
        (H5_ROOT / "deliverables/boards/board_01_3shot_unmarked_720p.png", "media/boards/board_01_3shot_unmarked_720p.png", "visual_board_3shot_unmarked_relay_png"),
        (H5_ROOT / "deliverables/boards/board_02_true_vs_display_1080p.png", "media/boards/board_02_true_vs_display_1080p.png", "visual_board_true_vs_display_1080p_png"),
        (H5_ROOT / "deliverables/boards/board_03_spatial_correspondence_annotated.png", "media/boards/board_03_spatial_correspondence_annotated.png", "visual_board_annotated_spatial_diagram_png"),
        (H5_ROOT / "deliverables/boards/board_04_counterexamples_caught.png", "media/boards/board_04_counterexamples_caught.png", "visual_board_caught_counterexamples_png"),
        (H5_ROOT / "deliverables/boards/board_05_video_cut_continuity.png", "media/boards/board_05_video_cut_continuity.png", "visual_board_video_cut_continuity_png"),
        # Representative unmarked 720p & select 1080p stills (True vs Display + 3-Shot + CE1/CE2)
        (H5_ROOT / "deliverables/frames/shot1_global_true_720p.png", "media/frames/shot1_global_true_720p.png", "unmarked_720p_shot1_true_geometric_png"),
        (H5_ROOT / "deliverables/frames/shot1_global_display_720p.png", "media/frames/shot1_global_display_720p.png", "unmarked_720p_shot1_display_enhanced_png"),
        (H5_ROOT / "deliverables/frames/shot1_global_true_1080p.png", "media/frames/shot1_global_true_1080p.png", "unmarked_1080p_shot1_true_geometric_png"),
        (H5_ROOT / "deliverables/frames/shot1_global_display_1080p.png", "media/frames/shot1_global_display_1080p.png", "unmarked_1080p_shot1_display_enhanced_png"),
        (H5_ROOT / "deliverables/frames/shot2_mid_true_720p.png", "media/frames/shot2_mid_true_720p.png", "unmarked_720p_shot2_true_geometric_png"),
        (H5_ROOT / "deliverables/frames/shot2_mid_display_720p.png", "media/frames/shot2_mid_display_720p.png", "unmarked_720p_shot2_display_enhanced_png"),
        (H5_ROOT / "deliverables/frames/shot2_mid_true_1080p.png", "media/frames/shot2_mid_true_1080p.png", "unmarked_1080p_shot2_true_geometric_png"),
        (H5_ROOT / "deliverables/frames/shot2_mid_display_1080p.png", "media/frames/shot2_mid_display_1080p.png", "unmarked_1080p_shot2_display_enhanced_png"),
        (H5_ROOT / "deliverables/frames/shot2_mid_seg5_ochre_720p.png", "media/frames/shot2_mid_seg5_ochre_720p.png", "unmarked_720p_shot2_seg5_ochre_variant_png"),
        (H5_ROOT / "deliverables/frames/shot2_mid_end_841m_720p.png", "media/frames/shot2_mid_end_841m_720p.png", "unmarked_720p_shot2_handoff_841m_png"),
        (H5_ROOT / "deliverables/frames/shot3_h4b_reused_t1p0_720p.png", "media/frames/shot3_h4b_reused_t1p0_720p.png", "unmarked_720p_shot3_reused_h4b_frame_png"),
        (H5_ROOT / "deliverables/frames/ce1_global_fake_giant_city_720p.png", "media/frames/ce1_global_fake_giant_city_720p.png", "counterexample_ce1_fake_giant_city_png"),
        (H5_ROOT / "deliverables/frames/ce2_mid_flipped_sun_piercing_tether_720p.png", "media/frames/ce2_mid_flipped_sun_piercing_tether_720p.png", "counterexample_ce2_sun_flip_piercing_tether_png"),
        # 9.4 s Native-Speed Review Reels (clean unmarked + annotated)
        (H5_ROOT / "deliverables/videos/h5_orbit_to_elevator_9p4s_720p30.mp4", "media/videos/h5_orbit_to_elevator_9p4s_720p30.mp4", "clean_unmarked_9p4s_720p30_h264_mp4"),
        (H5_ROOT / "deliverables/videos/h5_orbit_to_elevator_annotated_9p4s_720p30.mp4", "media/videos/h5_orbit_to_elevator_annotated_9p4s_720p30.mp4", "annotated_9p4s_720p30_h264_mp4"),
        # Reproducible Scripts
        (SCRIPT_DIR / "planet_ray_sphere_f64.py", "tools/planet_ray_sphere_f64.py", "reproducible_float64_planet_renderer_py"),
        (SCRIPT_DIR / "build_and_render_h5.py", "tools/build_and_render_h5.py", "reproducible_blender_scene_builder_renderer_py"),
        (SCRIPT_DIR / "audit_and_boards_h5.py", "tools/audit_and_boards_h5.py", "reproducible_continuity_audit_and_boards_py"),
        (SCRIPT_DIR / "package_h5_v1.py", "tools/package_h5_v1.py", "reproducible_packaging_and_clean_dir_verifier_py"),
    ]

    entries: List[Dict[str, object]] = []
    for src, dst_rel, role in copy_plan:
        assert src.exists(), f"Missing required source file: {src}"
        dst = EXCHANGE_DIR / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        entries.append({
            "path": dst_rel,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
            "role": role,
        })

    # Generate standalone offline review_page.html inside exchange/elevator_h5_v1/
    # Rewrite relative paths from deliverables/... -> media/... and concept/...
    idx_html = (H5_ROOT / "index.html").read_text(encoding="utf-8")
    rev_html = (
        idx_html
        .replace("deliverables/videos/", "media/videos/")
        .replace("deliverables/frames/", "media/frames/")
        .replace("deliverables/boards/", "media/boards/")
        .replace("deliverables/concept/", "concept/")
    )
    rev_path = EXCHANGE_DIR / "review_page.html"
    rev_path.write_text(rev_html, encoding="utf-8")
    entries.append({
        "path": "review_page.html",
        "bytes": rev_path.stat().st_size,
        "sha256": sha256_file(rev_path),
        "role": "standalone_offline_review_page_html",
    })
    entries.sort(key=lambda x: str(x["path"]))
    return entries


def verify_clean_directory_chromium() -> Dict[str, object]:
    """Copy exchange/elevator_h5_v1/ into a completely isolated temp dir and verify in Headless Chromium."""
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="h5_clean_verify_") as tmp_root:
        isolated = Path(tmp_root) / "elevator_h5_v1"
        shutil.copytree(EXCHANGE_DIR, isolated)

        http_404s: List[str] = []

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(isolated), **kwargs)

            def log_message(self, fmt, *args):
                if len(args) >= 2 and str(args[1]) == "404":
                    http_404s.append(str(args[0]))

        socketserver.TCPServer.allow_reuse_address = True
        httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()

        console_errors: List[str] = []
        page_errors: List[str] = []
        failed_requests: List[str] = []

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
                page = browser.new_page(viewport={"width": 1280, "height": 800})
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errors.append(str(e)))
                page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                page.goto(f"http://127.0.0.1:{port}/review_page.html", wait_until="networkidle")
                page.wait_for_timeout(800)

                # Exercise interactive switcher buttons to verify EVERY referenced image & annotated MP4 loads!
                for btn_id in ["#btnS1True", "#btnS1Disp", "#btnS2True", "#btnS2Disp", "#btnS2Ochre", "#btnS3H4b"]:
                    page.click(btn_id)
                    page.wait_for_timeout(120)
                page.click("#btnVidAnnot")
                page.wait_for_timeout(400)
                page.click("#btnVidClean")
                page.wait_for_timeout(400)

                img_stats = page.evaluate("""() => {
                    const imgs = Array.from(document.querySelectorAll('img'));
                    return {
                        total: imgs.length,
                        broken: imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src'))
                    };
                }""")
                vid_stats = page.evaluate("""() => {
                    const v = document.getElementById('reelPlayer');
                    return { readyState: v.readyState, duration: v.duration, videoWidth: v.videoWidth, videoHeight: v.videoHeight };
                }""")
                browser.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

        result = {
            "isolated_temp_dir_tested": True,
            "http_404_count": len(http_404s),
            "failed_requests": failed_requests,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "images_checked": img_stats["total"],
            "broken_images": img_stats["broken"],
            "video_metadata": vid_stats,
            "pass": bool(
                len(http_404s) == 0
                and len(failed_requests) == 0
                and len(console_errors) == 0
                and len(page_errors) == 0
                and len(img_stats["broken"]) == 0
                and vid_stats["readyState"] >= 1
                and vid_stats["duration"] >= 9.0
            ),
        }
        print(f"[H5 Clean-Dir Verify] PASS={result['pass']} | imgs={img_stats['total']} broken={len(img_stats['broken'])} | vid={vid_stats} | 404s={len(failed_requests)}")
        assert result["pass"], f"Clean-directory verification FAILED: {json.dumps(result, indent=2)}"
        return result


def write_freeze_manifest(entries: List[Dict[str, object]], clean_verify: Dict[str, object]) -> Path:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    audit = json.loads((H5_ROOT / "deliverables/reports/h5_continuity_audit.json").read_text(encoding="utf-8"))
    vid_m = json.loads((H5_ROOT / "deliverables/videos/video_manifest.json").read_text(encoding="utf-8"))

    # Pin all read-only upstream dependencies with exact bytes & SHA-256
    upstream_rel_paths = [
        ("exp_elevator_h4b/elevator_h4b_spec.json", "cf17f76a196b02902dd302636d5f070f745d43f7", "H4b coordinate, planet, lighting, and scaling contract"),
        ("exp_elevator_h4b/exchange/elevator_h4b_v1/freeze.json", "cf17f76a196b02902dd302636d5f070f745d43f7", "Pinned H4b frozen manifest"),
        ("exp_elevator_h4b/exchange/elevator_h4b_v1/media/videos/elevator_h4b_scale_10s_720p.mp4", "cf17f76a196b02902dd302636d5f070f745d43f7", "Untouched H4b source video spliced at t_h4b=1.00..5.20 s"),
        ("exp_elevator_h4b/exchange/elevator_h4b_v1/media/frames/rep_1080p_far_t05.png", "cf17f76a196b02902dd302636d5f070f745d43f7", "Untouched H4b 10-seg overview reference"),
        ("exp_elevator_h4b/exchange/elevator_h4b_v1/media/frames/seg5_swap_B_ochre.png", "cf17f76a196b02902dd302636d5f070f745d43f7", "Untouched H4b seg_5 ochre service cladding reference"),
        ("exp_elevator_h4/assets/textures/planet_albedo_land.webp", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical homeworld equirectangular albedo texture"),
        ("exp_elevator_h4/assets/meshes/standard_segment_core.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "48 m open X-truss standard segment (instanced x10 in Shot 2)"),
        ("exp_elevator_h4/assets/meshes/cladding_bone_ceramic_v1.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Bone-white ceramic side cladding (instanced x10 in Shot 2)"),
        ("exp_elevator_h4/assets/meshes/cladding_ochre_service_v1.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Ochre-gold service cladding (optional seg_5 variant in Shot 2)"),
        ("exp_elevator_h4/assets/meshes/coupling_ring.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Octagonal coupling ring (instanced x9 in Shot 2)"),
        ("exp_elevator_h4/assets/meshes/tether_core.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Continuous 1.30 m carbon tether (tiled x3 in Shot 2)"),
        ("exp_elevator_h4/assets/meshes/climber_body.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "14 m rail climber chassis at y=-28.0 m"),
        ("exp_elevator_h4/assets/meshes/climber_roller_wheel.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Climber guide roller wheels (x4)"),
        ("exp_elevator_h4/assets/meshes/climber_brake_pad.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Climber opposing brake pads (x8)"),
    ]
    upstream_deps = []
    for rel_p, commit_sha, role in upstream_rel_paths:
        abs_p = REPO_ROOT / rel_p
        assert abs_p.exists(), f"Missing pinned upstream dependency: {abs_p}"
        upstream_deps.append({
            "path": rel_p,
            "pinned_commit": commit_sha,
            "bytes": abs_p.stat().st_size,
            "sha256": sha256_file(abs_p),
            "role": role,
        })

    # Record editable .blend scene files (kept at exp_elevator_h5/assets/scenes/, NOT duplicated into exchange/)
    editable_sources = []
    for rel_b, role in [
        ("exp_elevator_h5/assets/scenes/h5_shot1_global_l0.blend", "Editable Blender 4.0.2 Global L0 scene (1 BU = 1 R_eq = 6,378 km)"),
        ("exp_elevator_h5/assets/scenes/h5_shot2_mid_approach.blend", "Editable Blender 4.0.2 Mid-Orbit 10-seg scene (1 BU = 1 m, real H4 GLBs)"),
        ("exp_elevator_h5/index.html", "Experiment-root interactive reviewer"),
    ]:
        ap = REPO_ROOT / rel_b
        editable_sources.append({
            "path": rel_b,
            "bytes": ap.stat().st_size,
            "sha256": sha256_file(ap),
            "role": role,
        })

    freeze_obj = {
        "version": "elevator_h5_v1",
        "status": "frozen_verified_pass_offline_cpu_human_review_pending",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest_self_excluded": True,
        "inputs": {
            "upstream_repository": "nancun1145/starfire",
            "parent_commit_h4b": "cf17f76a196b02902dd302636d5f070f745d43f7",
            "pinned_h4_commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
            "reference_h4c_commit": "c73b071fcded3661580b9f635198a4b949b66d66",
            "dependency_recovery_commands": [
                "git checkout cf17f76a196b02902dd302636d5f070f745d43f7 -- exp_elevator_h4b/ exp_elevator_h4/",
                "blender --background --python-exit-code 1 --python exp_elevator_h5/tools/build_and_render_h5.py -- --mode keyframes",
                "python3 exp_elevator_h5/tools/audit_and_boards_h5.py",
                "blender --background --python-exit-code 1 --python exp_elevator_h5/tools/build_and_render_h5.py -- --mode video",
                "python3 exp_elevator_h5/tools/package_h5_v1.py",
            ],
            "zero_upstream_binary_duplication_policy": True,
            "external_read_only_dependencies_count": len(upstream_deps),
            "external_read_only_dependencies": upstream_deps,
        },
        "clean_directory_boundary": {
            "standalone_from_exchange_dir": [
                "review_page.html (all embedded PNG boards, 720p/1080p stills, concept storyboard, and both 9.4s MP4 reels load cleanly from an isolated copy of exchange/elevator_h5_v1/ with 0 external requests)",
                "REPORT.md, HANDOFF.md, spec/h5_orbit_spec.json, reports/h5_continuity_audit.json, reports/video_manifest.json",
            ],
            "requires_experiment_root_or_upstream_repo": [
                "exp_elevator_h5/assets/scenes/h5_shot1_global_l0.blend & h5_shot2_mid_approach.blend (editable Blender scenes located at experiment root)",
                "Re-running tools/build_and_render_h5.py or tools/audit_and_boards_h5.py requires repo root containing read-only exp_elevator_h4/assets/ and exp_elevator_h4b/exchange/elevator_h4b_v1/",
            ],
            "experiment_root_editable_sources": editable_sources,
        },
        "conventions": {
            "coordinate_system": spec["coordinate_system"],
            "facility_and_task_id": {
                "facility_id": spec["facility_mapping"]["facility_id"],
                "child_orbital_terminal_id": spec["facility_mapping"]["child_orbital_terminal_id"],
                "local_reference_ring_id": spec["facility_mapping"]["local_reference_ring_id"],
                "transport_task_id": spec["facility_mapping"]["transport_task_id"],
            },
            "lighting_and_color_space": {
                "sun_dir_world": spec["lighting_and_palette"]["sun_dir_world"],
                "color_management": "Blender 4.0.2 Cycles AgX (exposure 0.42) for 3D foreground composited over sRGB float64 analytical ray-sphere planet matching H4b shader; MP4 libx264 CRF=18 yuv420p +faststart",
            },
        },
        "summary_gates": {
            "three_shot_gate_pass": audit["overall_3shot_gate_pass"],
            "shot2_end_vs_h4b_horizon_apex_delta_px": audit["horizon_continuity_audit"]["shot2_end_vs_shot3_h4b_apex_delta_px"],
            "zero_left_right_sun_jump": audit["sun_side_continuity_audit"]["zero_left_right_sun_jump_verified"],
            "ce1_scale_inflation_caught": audit["counterexamples_caught"]["CE1_fake_giant_orbital_city_on_L0"]["caught_status"] == "FAIL_CAUGHT",
            "ce2_sun_flip_piercing_caught": audit["counterexamples_caught"]["CE2_sun_flip_and_piercing_tether"]["caught_status"] == "FAIL_CAUGHT",
            "reel_duration_s": vid_m["total_duration_s"],
            "reel_frames": vid_m["total_frames"],
            "clean_directory_chromium_verify": clean_verify,
            "frozen_file_count": len(entries),
            "frozen_total_bytes": sum(int(e["bytes"]) for e in entries),
        },
        "untested_or_pending": {
            "human_visual_review": "待真人观影审片反馈",
            "realtime_engine_hw_gpu_perf": "未测（本轮为离线渲染与跨尺度构图实验，未集成至实时引擎物理 GPU 测试）",
            "structural_equilibrium_and_canon": "未验证（6,378 km / 35,786 km / 62,000 km 为明确标注的类地构图测试值，非力学平衡计算、工期或世界观正史）",
        },
        "files": entries,
    }

    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    f_sha = sha256_file(freeze_path)
    print(f"[H5 Package] Wrote {freeze_path} ({len(entries)} frozen files, {freeze_obj['summary_gates']['frozen_total_bytes']:,} bytes)")
    print(f"[H5 Package] freeze.json SHA-256 = {f_sha}")
    return freeze_path


def main() -> None:
    build_cut_continuity_board()
    entries = populate_exchange_bundle()
    clean_verify = verify_clean_directory_chromium()
    write_freeze_manifest(entries, clean_verify)


if __name__ == "__main__":
    main()
