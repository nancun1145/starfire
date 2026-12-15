#!/usr/bin/env python3
"""
M3c Step 3: Freeze handoff package (exp_harbor_m3c/exchange/harbor_m3c_v1/) with
self-verifying freeze.json (strictly excluding itself), assert zero host paths,
and execute an isolated clean-directory open check (both M3PK pack playback,
live C/D/D+ switching, C01 zero-prefetch gate, and packs_c removal 404 fallback).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socketserver
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

M3_COMMIT = "55e01c79e48a570c1396add3c42a07bddcfd76d3"
M3_FREEZE_SHA256 = "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516"
M3B_COMMIT = "ab4ad8cb577a515cbabdf0e9cc99353669fc0161"
M3B_FREEZE_SHA256 = "30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5"

def get_forbidden_host_tokens() -> tuple[str, ...]:
    home = str(Path.home())
    return (home, "/" + "Users/", "C:\\" + "Users\\")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class QuietHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(root_dir: Path):
    cls = type("CleanCheckHandler", (QuietHandler,), {"root_dir": str(root_dir)})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def check_no_host_paths(root: Path):
    hits = []
    tokens = get_forbidden_host_tokens()
    text_exts = {".md", ".json", ".js", ".html", ".py", ".txt", ".css"}
    for f in sorted(root.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in text_exts:
            continue
        rel = str(f.relative_to(root))
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for tok in tokens:
            if tok and tok in txt:
                hits.append((rel, tok))
    if hits:
        raise AssertionError(f"Forbidden host path leaked: {hits}")


def run_clean_open_check(repo_root: Path, handoff_dir: Path, freeze_data: dict) -> dict:
    tmp_base = Path(tempfile.mkdtemp(prefix="m3c_clean_open_"))
    try:
        # 1. Copy ONLY the frozen handoff directory into clean temp tree
        clean_handoff = tmp_base / "exp_harbor_m3c" / "exchange" / "harbor_m3c_v1"
        shutil.copytree(handoff_dir, clean_handoff)

        # 2. Verify 100% of freeze.json hashes inside the isolated copy
        copied_freeze = json.loads((clean_handoff / "freeze.json").read_text(encoding="utf-8"))
        entries = copied_freeze["files"]
        assert all(e["relative_path"] != "freeze.json" for e in entries), "freeze.json must exclude itself"
        verified_files = 0
        for e in entries:
            fp = clean_handoff / e["relative_path"]
            assert fp.is_file(), f"Missing frozen file: {e['relative_path']}"
            assert fp.stat().st_size == e["bytes"], f"Size mismatch: {e['relative_path']}"
            assert sha256_file(fp) == e["sha256"], f"SHA256 mismatch: {e['relative_path']}"
            verified_files += 1

        # 3. Stage replay entrypoint from frozen handoff copy & mount read-only upstream dependencies
        shutil.copytree(clean_handoff / "replay", tmp_base / "exp_harbor_m3c" / "replay")
        (tmp_base / "exp_harbor_m3" / "layers").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3" / "movies").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3b" / "replay").mkdir(parents=True, exist_ok=True)
        os.symlink(repo_root / "exp_harbor_m3" / "layers" / "runtime", tmp_base / "exp_harbor_m3" / "layers" / "runtime")
        os.symlink(
            repo_root / "exp_harbor_m3" / "movies" / "m3_harbor_dual_roundtrip_720p_unmarked.mp4",
            tmp_base / "exp_harbor_m3" / "movies" / "m3_harbor_dual_roundtrip_720p_unmarked.mp4",
        )
        packs_link = tmp_base / "exp_harbor_m3b" / "packs_c"
        os.symlink(repo_root / "exp_harbor_m3b" / "packs_c", packs_link)
        for js_name in ("state_gate_e2.js", "m3b_asset_index.js", "m3b_pack_c_index.js"):
            os.symlink(
                repo_root / "exp_harbor_m3b" / "replay" / js_name,
                tmp_base / "exp_harbor_m3b" / "replay" / js_name,
            )

        httpd, url = start_server(tmp_base)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                ctx = browser.new_context(viewport={"width": 1280, "height": 720})

                # Test A: Default Mode D+ (E) with packs_c + live switch D & C
                pg = ctx.new_page()
                errs_a = []
                pg.on("pageerror", lambda e: errs_a.append(str(e)))
                pg.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
                pg.goto(f"{url}/exp_harbor_m3c/replay/index.html?cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
                pg.wait_for_function("() => window.__M3C_REPLAY__ && window.__M3C_REPLAY__.getState().ready === true", timeout=25000)
                pack_check = pg.evaluate(
                    """async () => {
                        const E = window.__M3C_REPLAY__;
                        const s0 = E.getState();
                        await E.setCamera("Cam_M1_Lookback");
                        await E.setWorldFrame(136);
                        const s1 = E.getState();
                        const px = E.getActiveCanvasPixels();
                        let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                        await E.setMode("D");
                        const sD = E.getState();
                        await E.setMode("C");
                        const sC = E.getState();
                        return {
                            initMode: s0.mode,
                            f136Count: s1.shipmentCount,
                            simDispatch: s1.simDispatch,
                            packFetchCount: s1.telemetry.packFetchCount,
                            packFallbackCount: s1.telemetry.packFallbackCount,
                            canvasNonzeroPx: nz,
                            modeAfterSwitchD: sD.mode,
                            modeAfterSwitchC: sC.mode,
                        };
                    }"""
                )
                pg.close()

                # Test B: C01 blocked zero-flash / zero-prefetch gate
                pg_c01 = ctx.new_page()
                errs_b = []
                pg_c01.on("pageerror", lambda e: errs_b.append(str(e)))
                pg_c01.on("console", lambda m: errs_b.append(m.text) if m.type == "error" else None)
                pg_c01.goto(f"{url}/exp_harbor_m3c/replay/index.html?sample=C01_river_locked_s0", wait_until="domcontentloaded")
                pg_c01.wait_for_function("() => window.__M3C_REPLAY__ && window.__M3C_REPLAY__.getState().ready === true", timeout=25000)
                pg_c01.wait_for_timeout(200)
                c01_check = pg_c01.evaluate(
                    """() => {
                        const E = window.__M3C_REPLAY__;
                        const st = E.getState();
                        const px = E.getActiveCanvasPixels();
                        let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                        return {
                            buildState: st.buildState,
                            canvasNonzeroPx: nz,
                            netReq: st.telemetry.networkRequestsTotal,
                            netPrefetch: st.telemetry.networkRequestsPrefetch,
                            simDispatch: st.simDispatch,
                        };
                    }"""
                )
                pg_c01.close()

                # Test C: Remove packs_c symlink -> verify automatic 404 loose-PNG fallback
                packs_link.unlink()
                pg_fb = ctx.new_page()
                page_errs_c = []
                pg_fb.on("pageerror", lambda e: page_errs_c.append(str(e)))
                pg_fb.goto(f"{url}/exp_harbor_m3c/replay/index.html?mode=E&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
                pg_fb.wait_for_function("() => window.__M3C_REPLAY__ && window.__M3C_REPLAY__.getState().ready === true", timeout=25000)
                fb_check = pg_fb.evaluate(
                    """() => {
                        const E = window.__M3C_REPLAY__;
                        const st = E.getState();
                        const px = E.getActiveCanvasPixels();
                        let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                        return {
                            packFetchCount: st.telemetry.packFetchCount,
                            packFallbackCount: st.telemetry.packFallbackCount,
                            canvasNonzeroPx: nz,
                            simDispatch: st.simDispatch,
                        };
                    }"""
                )
                pg_fb.close()
                ctx.close()
                browser.close()
        finally:
            httpd.shutdown()

        pack_ok = (
            pack_check["initMode"] == "E"
            and pack_check["f136Count"] == 1
            and pack_check["simDispatch"] == 0
            and pack_check["packFetchCount"] >= 2
            and pack_check["packFallbackCount"] == 0
            and pack_check["canvasNonzeroPx"] > 900000
            and pack_check["modeAfterSwitchD"] == "D"
            and pack_check["modeAfterSwitchC"] == "C"
            and len(errs_a) == 0
        )
        c01_ok = (
            c01_check["buildState"] == "C01_river_locked_s0"
            and c01_check["canvasNonzeroPx"] == 0
            and c01_check["netReq"] == 0
            and c01_check["netPrefetch"] == 0
            and c01_check["simDispatch"] == 0
            and len(errs_b) == 0
        )
        fb_ok = (
            fb_check["packFetchCount"] == 0
            and fb_check["packFallbackCount"] >= 1
            and fb_check["canvasNonzeroPx"] > 900000
            and fb_check["simDispatch"] == 0
            and len(page_errs_c) == 0
        )
        assert pack_ok, f"Clean open pack check failed: {pack_check} errs={errs_a}"
        assert c01_ok, f"Clean open C01 check failed: {c01_check} errs={errs_b}"
        assert fb_ok, f"Clean open 404 fallback check failed: {fb_check} page_errs={page_errs_c}"

        return {
            "schema": "starfire.m3c.clean_open_check.v1",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "freeze_files_verified": verified_files,
            "freeze_self_excluded": True,
            "pack_playback_and_switch_check": {**pack_check, "console_errors": errs_a, "pass": pack_ok},
            "c01_blocked_gate_check": {**c01_check, "console_errors": errs_b, "pass": c01_ok},
            "missing_packs_404_fallback_check": {**fb_check, "page_errors": page_errs_c, "pass": fb_ok},
            "all_pass": bool(pack_ok and c01_ok and fb_ok),
        }
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m3c_root = repo_root / "exp_harbor_m3c"
    handoff_dir = m3c_root / "exchange" / "harbor_m3c_v1"

    # Verify upstream freeze hashes still match read-only locked inputs
    m3_freeze = repo_root / "exp_harbor_m3" / "exchange" / "harbor_m3_v1" / "freeze.json"
    m3b_freeze = repo_root / "exp_harbor_m3b" / "exchange" / "harbor_m3b_v1" / "freeze.json"
    assert sha256_file(m3_freeze) == M3_FREEZE_SHA256, "Upstream M3 freeze.json hash mismatch!"
    assert sha256_file(m3b_freeze) == M3B_FREEZE_SHA256, "Upstream M3b freeze.json hash mismatch!"

    # Assert zero host path leaks in exp_harbor_m3c sources & docs
    check_no_host_paths(m3c_root)

    if handoff_dir.exists():
        shutil.rmtree(handoff_dir)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    copy_plan = [
        ("REPORT.md", "docs/REPORT.md", "M3c Chinese experiment report: normal-frame verdict, C/D/D+ cold & warm 3x tables, parity & risks"),
        ("HANDOFF.md", "docs/HANDOFF.md", "M3c handoff instructions, upstream dependency recovery commands, and technical conventions"),
        ("README.md", "docs/README.md", "Quick index and summary for exp_harbor_m3c"),
        ("qa/m3c_step1_c_baseline_timeline.json", "meta/m3c_step1_c_baseline_timeline.json", "Step 1 unmodified M3b Mode C short timeline, duplicate pack audit, and strict RT drop audit"),
        ("qa/m3c_benchmark_and_qa.json", "meta/m3c_benchmark_and_qa.json", "Step 2 & 3 complete 3x Cold/Warm Suite A & B individual runs, Worker ablation, and all parity/fault gates"),
        ("qa/boards/m3c_board_c_baseline_timeline.png", "qa_boards/m3c_board_c_baseline_timeline.png", "Offline visual board: Step 1 unmodified M3b Mode C short timeline f111..f122"),
        ("qa/boards/m3c_board_cd_timeline_and_comparison.png", "qa_boards/m3c_board_cd_timeline_and_comparison.png", "Offline visual board: side-by-side C vs D+ timeline (same scale) and C/D/D+/Worker cost matrix"),
        ("qa/browser_screenshots/m3c_modeE_work_f111.png", "qa_screenshots/m3c_modeE_work_f111.png", "Offline browser screenshot: default Mode D+ Work camera f111 (1280x720)"),
        ("qa/browser_screenshots/m3c_modeE_lookback_f136.png", "qa_screenshots/m3c_modeE_lookback_f136.png", "Offline browser screenshot: default Mode D+ Lookback camera f136 crate landing (1280x720)"),
        ("qa/browser_screenshots/m3c_modeC_work_f111.png", "qa_screenshots/m3c_modeC_work_f111.png", "Offline browser screenshot: Mode C baseline Work camera f111 (1280x720)"),
        ("qa/browser_screenshots/m3c_c01_blocked.png", "qa_screenshots/m3c_c01_blocked.png", "Offline browser screenshot: C01_river_locked_s0 zero-flash zero-prefetch gate (1280x720)"),
        ("replay/index.html", "replay/index.html", "Interactive dual-camera review page with live C/D/D+ switcher, HUD telemetry, and fixed route runner"),
        ("replay/m3c_engine.js", "replay/m3c_engine.js", "M3c dual-camera overlap engine (C baseline, D async bitmap lookahead, D+ dirty-rect Canvas2D, DW/EW worker modes)"),
        ("replay/m3c_decode_worker.js", "replay/m3c_decode_worker.js", "Off-main-thread decode worker retained for reproducible DW/EW ablation comparison"),
        ("scripts/step1_profile_c_baseline.py", "scripts/step1_profile_c_baseline.py", "Reproducible Step 1 non-invasive M3b Mode C timeline & metric audit script"),
        ("scripts/step2_benchmark_m3c_full.py", "scripts/step2_benchmark_m3c_full.py", "Reproducible Step 2 & 3 3x Cold/Warm dual-suite benchmark, parity & gate runner"),
        ("scripts/step3_freeze_m3c_handoff.py", "scripts/step3_freeze_m3c_handoff.py", "Reproducible handoff freeze manifest generator and isolated clean-directory open verifier"),
    ]

    def rewrite_handoff_doc_links(text: str) -> str:
        replacements = [
            ("(scripts/", "(../scripts/"),
            ("(qa/boards/", "(../qa_boards/"),
            ("(qa/browser_screenshots/", "(../qa_screenshots/"),
            ("(qa/m3c_", "(../meta/m3c_"),
            ("(replay/", "(../replay/"),
            ("(exchange/harbor_m3c_v1/freeze.json)", "(../freeze.json)"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    file_entries = []
    total_bytes = 0
    for src_rel, dst_rel, purpose in copy_plan:
        src = m3c_root / src_rel
        dst = handoff_dir / dst_rel
        assert src.is_file(), f"Missing source file: {src_rel}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst_rel in ("docs/REPORT.md", "docs/README.md"):
            rewritten = rewrite_handoff_doc_links(src.read_text(encoding="utf-8"))
            dst.write_text(rewritten, encoding="utf-8")
        else:
            shutil.copy2(src, dst)
        sz = dst.stat().st_size
        total_bytes += sz
        rec = {
            "relative_path": dst_rel,
            "purpose": purpose,
            "bytes": sz,
            "sha256": sha256_file(dst),
        }
        if dst.suffix.lower() == ".png":
            with Image.open(dst) as im:
                rec["dimensions"] = [int(im.width), int(im.height)]
        file_entries.append(rec)

    # Verify every relative markdown link inside docs/ resolves within exchange/harbor_m3c_v1/
    import re
    for doc_name in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
        doc_path = handoff_dir / doc_name
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "../freeze.json", f"Broken handoff link in {doc_name}: {target}"

    freeze_data = {
        "schema": "starfire.m3c.handoff_freeze.v1",
        "package_name": "harbor_m3c_v1",
        "branch": "exp/harbor-m3c",
        "parent_commit": M3B_COMMIT,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest_self_excluded": True,
        "fixed_inputs": {
            "m3_dual_camera": {
                "commit": M3_COMMIT,
                "freeze_path": "exp_harbor_m3/exchange/harbor_m3_v1/freeze.json",
                "freeze_sha256": M3_FREEZE_SHA256,
                "used_paths": [
                    "exp_harbor_m3/layers/runtime/",
                    "exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4",
                    "exp_harbor_m3/exchange/harbor_m3_v1/meta/m3_frame_index.json",
                ],
            },
            "m3b_pack_c_and_window": {
                "commit": M3B_COMMIT,
                "freeze_path": "exp_harbor_m3b/exchange/harbor_m3b_v1/freeze.json",
                "freeze_sha256": M3B_FREEZE_SHA256,
                "used_paths": [
                    "exp_harbor_m3b/packs_c/",
                    "exp_harbor_m3b/data/m3b_pack_c_index.json",
                    "exp_harbor_m3b/replay/state_gate_e2.js",
                    "exp_harbor_m3b/replay/m3b_asset_index.js",
                    "exp_harbor_m3b/replay/m3b_pack_c_index.js",
                ],
            },
        },
        "upstream_dependency_recovery": {
            "standalone_offline_review": [
                "docs/REPORT.md",
                "docs/HANDOFF.md",
                "qa_boards/m3c_board_cd_timeline_and_comparison.png",
                "qa_boards/m3c_board_c_baseline_timeline.png",
                "qa_screenshots/m3c_modeE_work_f111.png",
                "qa_screenshots/m3c_modeE_lookback_f136.png",
                "qa_screenshots/m3c_modeC_work_f111.png",
                "qa_screenshots/m3c_c01_blocked.png",
                "meta/m3c_step1_c_baseline_timeline.json",
                "meta/m3c_benchmark_and_qa.json",
            ],
            "runtime_replay_requires_upstream": True,
            "runtime_entrypoint": "exp_harbor_m3c/replay/index.html",
            "git_recovery_command": (
                f"git checkout {M3B_COMMIT} -- "
                "exp_harbor_m3/layers/runtime "
                "exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4 "
                "exp_harbor_m3b/packs_c "
                "exp_harbor_m3b/replay/state_gate_e2.js "
                "exp_harbor_m3b/replay/m3b_asset_index.js "
                "exp_harbor_m3b/replay/m3b_pack_c_index.js"
            ),
            "upstream_bytes_summary": {
                "m3b_packs_c_bytes": 43266728,
                "m3b_replay_js_deps_bytes": 583748,
                "m3_runtime_loose_png_fallback_bytes": 44634839,
                "m3_reference_movie_720p_bytes": 1324440,
            },
        },
        "frame_coordinate_color_conventions": {
            "resolution": [1344, 756],
            "fps": 24,
            "slot_budget_ms": 41.67,
            "world_frame_segment": [60, 164],
            "off_segment_stills": [0, 30, 204, 239],
            "camera_cuts": {"f116": "Cam_M1_Lookback", "f138": "Cam_E0_Work"},
            "shipment_event_frame": 136,
            "coordinate_system": "Right-handed Z-up, meters (m)",
            "rg16_depth_encoding": "code = (R << 8) | G; depth_m = code > 0 ? code * 0.003 : Infinity; B = object_id",
            "z_tolerance_m": 0.008,
            "aa_fringe_depth_fill": "2-pass neighbor depth fill (Cam_E0_Work: 4-neighbor, Cam_M1_Lookback: 8-neighbor)",
            "color_pipeline": "Straight-alpha PNG via WebGL2 UNPACK_PREMULTIPLY_ALPHA_WEBGL=false -> IEC 61966-2-1 linear composite -> 4096-entry LUT (i/4095) sRGB -> Canvas2D putImageData (0 LSB exact parity with M3b Mode C)",
            "runtime_decoupling": "simDispatch always 0; C01_river_locked_s0 zero-flash & zero-prefetch",
        },
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "files": file_entries,
    }

    freeze_path = handoff_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    # Assert zero host path leaks inside freeze.json itself
    check_no_host_paths(handoff_dir)

    print(f"Froze {len(file_entries)} files ({total_bytes} bytes) -> {freeze_path.relative_to(repo_root)}")
    print(f"freeze.json SHA-256: {freeze_sha}")

    print("Running isolated clean-directory open check...")
    receipt = run_clean_open_check(repo_root, handoff_dir, freeze_data)
    receipt["freeze_json_sha256"] = freeze_sha
    receipt["elapsed_s"] = round(time.time() - t0, 2)
    receipt_path = m3c_root / "qa" / "m3c_clean_open_check.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"CLEAN OPEN CHECK PASSED ({receipt['freeze_files_verified']} files verified) -> {receipt_path.relative_to(repo_root)}")


if __name__ == "__main__":
    main()
