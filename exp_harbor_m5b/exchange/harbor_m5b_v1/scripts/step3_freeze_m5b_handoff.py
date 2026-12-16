#!/usr/bin/env python3
"""
M5b Step 3: Freeze handoff package (exp_harbor_m5b/exchange/harbor_m5b_v1/) with
self-verifying freeze.json (strictly excluding itself), assert zero host paths,
verify all 9 upstream locked freeze hashes (in-tree + git show), and execute an
isolated clean-directory open check using the EXACT documented git-archive
dependency recovery commands (testing B_tail_work default, S3 wetness, WebGL2 GL2,
Cut_B2 on-demand Shelter & reclamation, C01/UNKNOWN_ID zero-flash/zero-prefetch,
and packs_c removal 404 loose-PNG fallback).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

UPSTREAM_LOCKED = {
    "m3c_playback": {
        "commit": "8a90dd9a31e2a86afe92fddc03d56600101b5556",
        "freeze_path": "exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json",
        "freeze_sha256": "9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m3c/REPORT.md",
            "exp_harbor_m3c/HANDOFF.md",
            "exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json",
            "exp_harbor_m3c/replay/m3c_engine.js",
        ],
    },
    "m3b_pack_c_and_window": {
        "commit": "ab4ad8cb577a515cbabdf0e9cc99353669fc0161",
        "freeze_path": "exp_harbor_m3b/exchange/harbor_m3b_v1/freeze.json",
        "freeze_sha256": "30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m3b/packs_c/",
            "exp_harbor_m3b/replay/state_gate_e2.js",
            "exp_harbor_m3b/replay/m3b_asset_index.js",
            "exp_harbor_m3b/replay/m3b_pack_c_index.js",
        ],
    },
    "m3_dual_camera": {
        "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
        "freeze_path": "exp_harbor_m3/exchange/harbor_m3_v1/freeze.json",
        "freeze_sha256": "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m3/layers/runtime/",
            "exp_harbor_m3/replay/m3_replay_bundle.js",
            "exp_harbor_m3/exchange/harbor_m3_v1/meta/m3_frame_index.json",
        ],
    },
    "m5_editorial_cut": {
        "commit": "4f3ab5e14198159aa823f7c2eb2ee277c08cce16",
        "freeze_path": "exp_harbor_m5/exchange/harbor_m5_v1/freeze.json",
        "freeze_sha256": "1e03d4d8ae0a5a696e831099a45649a38138df450181b7ab8d5a444ed078ac9e",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_m5/exchange/harbor_m5_v1/meta/m5_cut_schedule.json",
            "exp_harbor_m5/exchange/harbor_m5_v1/meta/m5_world_frame_table.json",
        ],
    },
    "m4b_shelter_dynamic": {
        "commit": "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
        "freeze_path": "exp_harbor_m4b/exchange/shelter_m4b_v1/freeze.json",
        "freeze_sha256": "6a9fe0580436f32956cf121d9f951ae55d66ca0660f6ba0b4e5cd35a5ab921ad",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_m4b/layers/runtime_m4b/",
            "exp_harbor_m4b/layers/runtime_m4b/tier_c_frames/",
        ],
    },
    "m4_shelter_static": {
        "commit": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
        "freeze_path": "exp_harbor_m4/exchange/shelter_m4_v1/freeze.json",
        "freeze_sha256": "862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_m4/exchange/shelter_m4_v1/static/",
        ],
    },
    "w2b_work_wetness": {
        "commit": "e01107a2e837e45ab7fda5f01d2112c04e83ba93",
        "freeze_path": "exp_weathering_w2b/exchange/weathering_w2b_v1/freeze.json",
        "freeze_sha256": "188c73a602dd3673d889345d12658c0f00bde2734d9fa073ff3d51689fb78a2c",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png",
            "exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png",
        ],
    },
    "w3_dual_wetness": {
        "commit": "e4194d08dae191f5b6bda5b6d730d36f7d1e70d7",
        "freeze_path": "exp_weathering_w3/exchange/weathering_w3_v1/freeze.json",
        "freeze_sha256": "46827bcdc9b258983b92624d6db8b7577540ee4f8ec541d0f95a0469a08facb1",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png",
            "exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png",
        ],
    },
    "w3b_shelter_wetness": {
        "commit": "48b0f931953168ef03fc63da9ef0de5f9c8429be",
        "freeze_path": "exp_weathering_w3b/exchange/weathering_w3b_v1/freeze.json",
        "freeze_sha256": "68e2b575bd767ecac9073702cd8c97380c7dcea3fe30d3b1ffb7b09c952d6268",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w3b/exchange/weathering_w3b_v1/w3b_shared_world_state.json",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/presets_w3b.json",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/CHANNEL_SPEC.md",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png",
        ],
    },
}

GIT_ARCHIVE_RECOVERY_CMDS = [
    "git archive 63673a19e58f0bb990455313e4ea4c377ebdd79e exp_harbor_m4/exchange/shelter_m4_v1/static | tar -x",
    "git archive 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 exp_harbor_m4b/layers/runtime_m4b | tar -x",
    "git archive e01107a2e837e45ab7fda5f01d2112c04e83ba93 exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png | tar -x",
    "git archive e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png | tar -x",
    "git archive 48b0f931953168ef03fc63da9ef0de5f9c8429be exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png | tar -x",
]


def get_forbidden_host_tokens() -> tuple[str, ...]:
    home = str(Path.home())
    return (home, "/" + "Users/", "C:\\" + "Users\\")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_upstream_locks(repo_root: Path):
    for key, info in UPSTREAM_LOCKED.items():
        if info["in_tree"]:
            fp = repo_root / info["freeze_path"]
            assert fp.is_file(), f"Missing in-tree upstream freeze: {info['freeze_path']}"
            actual = sha256_file(fp)
        else:
            raw = subprocess.check_output(
                ["git", "show", f"{info['commit']}:{info['freeze_path']}"],
                cwd=str(repo_root),
            )
            actual = sha256_bytes(raw)
        assert actual == info["freeze_sha256"], f"Upstream {key} freeze hash mismatch: {actual} != {info['freeze_sha256']}"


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
    cls = type("M5bCleanCheckHandler", (QuietHandler,), {"root_dir": str(root_dir)})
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


def extract_git_archive_to(repo_root: Path, commit: str, paths: list[str], dest_dir: Path):
    p1 = subprocess.Popen(
        ["git", "archive", commit, "--", *paths],
        cwd=str(repo_root),
        stdout=subprocess.PIPE,
    )
    p2 = subprocess.Popen(
        ["tar", "-x", "-C", str(dest_dir)],
        stdin=p1.stdout,
    )
    assert p1.stdout is not None
    p1.stdout.close()
    rc2 = p2.wait()
    rc1 = p1.wait()
    assert rc1 == 0 and rc2 == 0, f"git archive failed for {commit} ({rc1}, {rc2})"


def run_clean_open_check(repo_root: Path, handoff_dir: Path) -> dict:
    tmp_base = Path(tempfile.mkdtemp(prefix="m5b_clean_open_"))
    try:
        # 1. Copy ONLY the frozen handoff directory into clean temp tree
        clean_handoff = tmp_base / "exp_harbor_m5b" / "exchange" / "harbor_m5b_v1"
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

        # 3. Stage replay entrypoint from frozen handoff copy & recover read-only upstream deps via exact git archive commands!
        shutil.copytree(clean_handoff / "replay", tmp_base / "exp_harbor_m5b" / "replay")

        # In-tree M3 + M3b dependencies (symlinked read-only from parent commit tree; packs_c symlink removable for 404 test)
        (tmp_base / "exp_harbor_m3" / "layers").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3b" / "replay").mkdir(parents=True, exist_ok=True)
        os.symlink(repo_root / "exp_harbor_m3" / "layers" / "runtime", tmp_base / "exp_harbor_m3" / "layers" / "runtime")
        packs_link = tmp_base / "exp_harbor_m3b" / "packs_c"
        os.symlink(repo_root / "exp_harbor_m3b" / "packs_c", packs_link)
        for js_name in ("state_gate_e2.js", "m3b_asset_index.js", "m3b_pack_c_index.js"):
            os.symlink(repo_root / "exp_harbor_m3b" / "replay" / js_name, tmp_base / "exp_harbor_m3b" / "replay" / js_name)

        # External sibling dependencies extracted directly via git archive from repo git objects (tests documented recovery!)
        extract_git_archive_to(repo_root, "63673a19e58f0bb990455313e4ea4c377ebdd79e", ["exp_harbor_m4/exchange/shelter_m4_v1/static"], tmp_base)
        extract_git_archive_to(repo_root, "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58", ["exp_harbor_m4b/layers/runtime_m4b"], tmp_base)
        extract_git_archive_to(repo_root, "e01107a2e837e45ab7fda5f01d2112c04e83ba93", [
            "exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png",
            "exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png",
        ], tmp_base)
        extract_git_archive_to(repo_root, "e4194d08dae191f5b6bda5b6d730d36f7d1e70d7", [
            "exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png",
            "exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png",
        ], tmp_base)
        extract_git_archive_to(repo_root, "48b0f931953168ef03fc63da9ef0de5f9c8429be", [
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png",
        ], tmp_base)

        httpd, url = start_server(tmp_base)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                ctx = browser.new_context(viewport={"width": 1280, "height": 720})

                # Test A: Default B_tail_work Canvas2D D+ Sunny -> S3 Wet -> GL2 -> Cut_B2 Shelter load & reclamation
                pg = ctx.new_page()
                errs_a = []
                pg.on("pageerror", lambda e: errs_a.append(str(e)))
                pg.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
                pg.goto(f"{url}/exp_harbor_m5b/replay/index.html", wait_until="domcontentloaded")
                pg.wait_for_function("() => window.__M5B_REPLAY__ && window.__M5B_REPLAY__.getState().ready === true", timeout=30000)
                main_check = pg.evaluate(
                    """async () => {
                        const E = window.__M5B_REPLAY__;
                        const s0 = E.getState();
                        const nz = () => {
                            const px = E.getActiveCanvasPixels();
                            let c = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) c++;
                            return c;
                        };
                        const initNz = nz();
                        await E.setWeatherPreset("S3_partial_damp");
                        await E.setWorldFrame(96, { streamContinue: false });
                        const sWetC2d = E.getState();
                        await E.setRenderer("webgl2");
                        const glNz = nz();
                        const sWetGl2 = E.getState();
                        await E.setRenderer("canvas2d");
                        await E.setCut("Cut_B2");
                        await E.setWorldFrame(145, { streamContinue: false });
                        const shNz = nz();
                        const sShelter = E.getState();
                        await E.setCut("B_tail_work");
                        const sReclaimed = E.getState();
                        return {
                            initCut: s0.cutId,
                            initCamera: s0.camera,
                            initRenderer: s0.renderer,
                            initSchedule: s0.scheduleMode,
                            initNonzeroPx: initNz,
                            initShelterBytes: s0.telemetry.shelterNetworkBytes,
                            initWetBytes: s0.telemetry.wetnessNetworkBytes,
                            initPackFetch: s0.telemetry.packFetchCount,
                            initPackFallback: s0.telemetry.packFallbackCount,
                            wetBytesAfterE0M1: sWetC2d.telemetry.wetnessNetworkBytes,
                            gl2Renderer: sWetGl2.renderer,
                            gl2NonzeroPx: glNz,
                            shelterCamera: sShelter.camera,
                            shelterNonzeroPx: shNz,
                            shelterBytesLoaded: sShelter.telemetry.shelterNetworkBytes,
                            shelterPeakResidentBytes: sShelter.telemetry.shelterResidentPeakBytes,
                            shelterResidentAfterReturn: sReclaimed.telemetry.shelterResidentCpuBytes + sReclaimed.telemetry.shelterResidentGpuBytes,
                            shelterReclaimedTotal: sReclaimed.telemetry.shelterReclaimedBytesTotal,
                            simDispatch: sReclaimed.simDispatch,
                        };
                    }"""
                )
                pg.close()

                # Test B: C01 & UNKNOWN_ID zero-flash / zero-prefetch gates
                gate_res = {}
                for sid in ("C01_river_locked_s0", "UNKNOWN_ID_999"):
                    pg_g = ctx.new_page()
                    errs_g = []
                    pg_g.on("pageerror", lambda e: errs_g.append(str(e)))
                    pg_g.on("console", lambda m: errs_g.append(m.text) if m.type == "error" else None)
                    pg_g.goto(f"{url}/exp_harbor_m5b/replay/index.html?sample={sid}", wait_until="domcontentloaded")
                    pg_g.wait_for_function("() => window.__M5B_REPLAY__ && window.__M5B_REPLAY__.getState().ready === true", timeout=25000)
                    pg_g.wait_for_timeout(150)
                    r = pg_g.evaluate(
                        """() => {
                            const E = window.__M5B_REPLAY__;
                            const st = E.getState();
                            const px = E.getActiveCanvasPixels();
                            let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                            return {
                                gateAllowed: st.gateAllowed, gateVerdict: st.gateVerdict,
                                canvasNonzeroPx: nz,
                                netReq: st.telemetry.networkRequestsTotal,
                                netPrefetch: st.telemetry.networkRequestsPrefetch,
                                shelterBytes: st.telemetry.shelterNetworkBytes,
                                wetBytes: st.telemetry.wetnessNetworkBytes,
                                simDispatch: st.simDispatch,
                            };
                        }"""
                    )
                    r["console_errors"] = errs_g
                    r["pass"] = (
                        (not r["gateAllowed"]) and r["canvasNonzeroPx"] == 0 and r["netReq"] == 0
                        and r["netPrefetch"] == 0 and r["shelterBytes"] == 0 and r["wetBytes"] == 0
                        and r["simDispatch"] == 0 and len(errs_g) == 0
                    )
                    gate_res[sid] = r
                    pg_g.close()

                # Test C: Remove packs_c symlink -> verify automatic 404 loose-PNG fallback
                packs_link.unlink()
                pg_fb = ctx.new_page()
                page_errs_c = []
                pg_fb.on("pageerror", lambda e: page_errs_c.append(str(e)))
                pg_fb.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&mode=D%2B&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
                pg_fb.wait_for_function("() => window.__M5B_REPLAY__ && window.__M5B_REPLAY__.getState().ready === true", timeout=25000)
                fb_check = pg_fb.evaluate(
                    """() => {
                        const E = window.__M5B_REPLAY__;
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

        main_ok = (
            main_check["initCut"] == "B_tail_work"
            and main_check["initCamera"] == "Cam_M1_Lookback"
            and main_check["initRenderer"] == "canvas2d"
            and main_check["initSchedule"] == "D+"
            and main_check["initNonzeroPx"] > 900000
            and main_check["initShelterBytes"] == 0
            and main_check["initWetBytes"] == 0
            and main_check["initPackFetch"] >= 2
            and main_check["initPackFallback"] == 0
            and main_check["wetBytesAfterE0M1"] == 199088
            and main_check["gl2Renderer"] == "webgl2"
            and main_check["gl2NonzeroPx"] > 900000
            and main_check["shelterCamera"] == "Cam_M4_Shelter"
            and main_check["shelterNonzeroPx"] > 900000
            and main_check["shelterBytesLoaded"] > 2000000
            and main_check["shelterResidentAfterReturn"] == 0
            and main_check["shelterReclaimedTotal"] > 20000000
            and main_check["simDispatch"] == 0
            and len(errs_a) == 0
        )
        gates_ok = all(v["pass"] for v in gate_res.values())
        fb_ok = (
            fb_check["packFetchCount"] == 0
            and fb_check["packFallbackCount"] >= 1
            and fb_check["canvasNonzeroPx"] > 900000
            and fb_check["simDispatch"] == 0
            and len(page_errs_c) == 0
        )
        assert main_ok, f"Clean open main check failed: {main_check} errs={errs_a}"
        assert gates_ok, f"Clean open gate check failed: {gate_res}"
        assert fb_ok, f"Clean open 404 fallback check failed: {fb_check} page_errs={page_errs_c}"

        return {
            "schema": "starfire.m5b.clean_open_check.v1",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "freeze_files_verified": verified_files,
            "freeze_self_excluded": True,
            "git_archive_external_deps_verified": True,
            "unified_playback_and_switch_check": {**main_check, "console_errors": errs_a, "pass": main_ok},
            "blocked_state_gate_checks": gate_res,
            "missing_packs_404_fallback_check": {**fb_check, "page_errors": page_errs_c, "pass": fb_ok},
            "all_pass": bool(main_ok and gates_ok and fb_ok),
        }
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m5b_root = repo_root / "exp_harbor_m5b"
    handoff_dir = m5b_root / "exchange" / "harbor_m5b_v1"

    print("[1/4] Verifying all 9 upstream locked freeze.json SHA-256 hashes...")
    verify_upstream_locks(repo_root)

    print("[2/4] Asserting zero host-path leaks across exp_harbor_m5b...")
    check_no_host_paths(m5b_root)

    if handoff_dir.exists():
        shutil.rmtree(handoff_dir)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    copy_plan = [
        ("REPORT.md", "docs/REPORT.md", "M5b Chinese experiment report: normal-frame verdict, unified B_tail_work + W3b + Shelter costs, C2D D+ vs WebGL2 GL2 3x Cold/Warm tables, parity & risks"),
        ("HANDOFF.md", "docs/HANDOFF.md", "M5b handoff guide, standalone offline review vs upstream git-archive dependency recovery, and frame/coordinate/color/wetness conventions"),
        ("README.md", "docs/README.md", "Quick index and launch guide for exp_harbor_m5b"),
        ("qa/m5b_parity_and_gates.json", "meta/m5b_parity_and_gates.json", "Step 1 complete parity (M3c 16f 0-LSB, M4b 3f 0-LSB, S4 0-LSB), unwritable 0-px leak, GL2 vs C2D diff, scissor stream audit, on-demand Shelter reclamation, and all fault/state gates"),
        ("qa/m5b_benchmark_results.json", "meta/m5b_benchmark_results.json", "Step 2 complete 3x Cold & 3x Warm Suite A/B individual runs & medians for Canvas2D D+ vs WebGL2 GL2 (Sunny & S3 28m) plus Mode C and Cut_B2 references"),
        ("qa/boards/m5b_board1_parity_and_gl2_diff.png", "qa_boards/m5b_board1_parity_and_gl2_diff.png", "Offline visual board: 3-camera Sunny vs S3 28m Wet (Canvas2D & WebGL2) and 16x amplified |GL2 - C2D| diff audit"),
        ("qa/boards/m5b_board2_dplus_vs_gl2_benchmark.png", "qa_boards/m5b_board2_dplus_vs_gl2_benchmark.png", "Offline visual board: same-scale f090-f103 Gantt timeline and full Cold/Warm Canvas2D D+ vs WebGL2 GL2 cost matrix"),
        ("qa/browser_screenshots/m5b_work_s3_f136_c2d.png", "qa_screenshots/m5b_work_s3_f136_c2d.png", "Offline browser screenshot: Cam_E0_Work f136 crate landing in S3 28m Wet (Canvas2D D+, 1280x720)"),
        ("qa/browser_screenshots/m5b_lookback_s3_f095_c2d.png", "qa_screenshots/m5b_lookback_s3_f095_c2d.png", "Offline browser screenshot: Cam_M1_Lookback f095 pre-cut in S3 28m Wet with Shelter button disabled (1280x720)"),
        ("qa/browser_screenshots/m5b_shelter_s3_f145_gl2.png", "qa_screenshots/m5b_shelter_s3_f145_gl2.png", "Offline browser screenshot: Cam_M4_Shelter f145 in S3 28m Wet rendered via WebGL2 GL2 (1280x720)"),
        ("qa/browser_screenshots/m5b_c01_blocked.png", "qa_screenshots/m5b_c01_blocked.png", "Offline browser screenshot: C01_river_locked_s0 zero-flash zero-prefetch state gate (1280x720)"),
        ("qa/browser_screenshots/m5b_unknown_id_blocked.png", "qa_screenshots/m5b_unknown_id_blocked.png", "Offline browser screenshot: UNKNOWN_ID_999 zero-flash zero-prefetch state gate (1280x720)"),
        ("replay/index.html", "replay/index.html", "Unified 3-camera M5b review UI with B_tail_work/Cut_B2/Shelter, W3b shared clock, Canvas2D D+/WebGL2 GL2/Mode C switcher, and 1-click real-device JSON benchmark"),
        ("replay/m5b_config.js", "replay/m5b_config.js", "Locked M5b metadata config derived from M5 cut schedule, M4b ROIs, W2b/W3/W3b wetness specs, and E2 gate samples"),
        ("replay/m5b_engine.js", "replay/m5b_engine.js", "Unified 3-camera Canvas2D D+ & WebGL2 GL2 layered engine with W3b linear wetness, on-demand Shelter reclamation, dirty-rect scissor, honest fence timing, and GPU auto-routing"),
        ("scripts/step1_verify_m5b_parity_and_gates.py", "scripts/step1_verify_m5b_parity_and_gates.py", "Reproducible Step 1 parity, wetness, Shelter reclamation, and fault/state gate verifier"),
        ("scripts/step2_benchmark_m5b_full.py", "scripts/step2_benchmark_m5b_full.py", "Reproducible Step 2 3x Cold/Warm Canvas2D D+ vs WebGL2 GL2 dual-suite benchmark runner"),
        ("scripts/step3_freeze_m5b_handoff.py", "scripts/step3_freeze_m5b_handoff.py", "Reproducible Step 3 handoff freeze manifest generator and isolated clean-directory open verifier"),
    ]

    def rewrite_handoff_doc_links(text: str) -> str:
        replacements = [
            ("(scripts/", "(../scripts/"),
            ("(qa/boards/", "(../qa_boards/"),
            ("(qa/browser_screenshots/", "(../qa_screenshots/"),
            ("(qa/m5b_", "(../meta/m5b_"),
            ("(replay/", "(../replay/"),
            ("(exchange/harbor_m5b_v1/freeze.json)", "(../freeze.json)"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    file_entries = []
    total_bytes = 0
    for src_rel, dst_rel, purpose in copy_plan:
        src = m5b_root / src_rel
        dst = handoff_dir / dst_rel
        assert src.is_file(), f"Missing source file: {src_rel}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst_rel in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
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

    # Verify every relative markdown link inside top-level docs AND exchange docs/ resolves cleanly!
    for doc_path in (m5b_root / "REPORT.md", m5b_root / "HANDOFF.md", m5b_root / "README.md"):
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "exchange/harbor_m5b_v1/freeze.json", f"Broken top-level link in {doc_path.name}: {target}"

    for doc_name in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
        doc_path = handoff_dir / doc_name
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "../freeze.json", f"Broken handoff link in {doc_name}: {target}"

    freeze_data = {
        "schema": "starfire.m5b.handoff_freeze.v1",
        "package_name": "harbor_m5b_v1",
        "branch": "exp/harbor-m5b",
        "parent_commit": UPSTREAM_LOCKED["m3c_playback"]["commit"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest_self_excluded": True,
        "fixed_inputs": {
            k: {
                "commit": v["commit"],
                "freeze_path": v["freeze_path"],
                "freeze_sha256": v["freeze_sha256"],
                "in_tree_on_branch": v["in_tree"],
                "used_paths": v["used_paths"],
            }
            for k, v in UPSTREAM_LOCKED.items()
        },
        "upstream_dependency_recovery": {
            "standalone_offline_review": [
                "docs/REPORT.md",
                "docs/HANDOFF.md",
                "docs/README.md",
                "qa_boards/m5b_board1_parity_and_gl2_diff.png",
                "qa_boards/m5b_board2_dplus_vs_gl2_benchmark.png",
                "qa_screenshots/m5b_work_s3_f136_c2d.png",
                "qa_screenshots/m5b_lookback_s3_f095_c2d.png",
                "qa_screenshots/m5b_shelter_s3_f145_gl2.png",
                "qa_screenshots/m5b_c01_blocked.png",
                "qa_screenshots/m5b_unknown_id_blocked.png",
                "meta/m5b_parity_and_gates.json",
                "meta/m5b_benchmark_results.json",
            ],
            "runtime_replay_requires_upstream": True,
            "runtime_entrypoint": "exp_harbor_m5b/replay/index.html",
            "in_tree_dependencies_already_present_on_branch": [
                "exp_harbor_m3/layers/runtime/",
                "exp_harbor_m3b/packs_c/",
                "exp_harbor_m3b/replay/state_gate_e2.js",
                "exp_harbor_m3b/replay/m3b_asset_index.js",
                "exp_harbor_m3b/replay/m3b_pack_c_index.js",
            ],
            "external_sibling_git_archive_commands": GIT_ARCHIVE_RECOVERY_CMDS,
            "upstream_bytes_summary": {
                "m3b_packs_c_bytes": 43266728,
                "m3b_replay_js_deps_bytes": 583748,
                "m3_runtime_loose_png_fallback_bytes": 44634839,
                "m4_shelter_static_bytes": 8055025,
                "m4b_shelter_runtime_c_bytes": 22870800,
                "wetness_masks_e0_m1_default_bytes": 199088,
                "wetness_masks_m4_shelter_bytes": 81692,
                "wetness_mask_m1_synced_optional_bytes": 52246,
            },
        },
        "frame_coordinate_color_conventions": {
            "resolution": [1344, 756],
            "fps": 24,
            "slot_budget_ms": 41.67,
            "world_frame_segment": [60, 161],
            "frame_count": 102,
            "duration_sec": 4.25,
            "default_cut": {"id": "B_tail_work", "segments": [{"camera": "Cam_M1_Lookback", "frames": [60, 95]}, {"camera": "Cam_E0_Work", "frames": [96, 161]}]},
            "reference_cuts": {
                "Cut_B2": [{"camera": "Cam_M1_Lookback", "frames": [60, 95]}, {"camera": "Cam_E0_Work", "frames": [96, 143]}, {"camera": "Cam_M4_Shelter", "frames": [144, 161]}],
                "Cut_A": [{"camera": "Cam_E0_Work", "frames": [60, 115]}, {"camera": "Cam_M1_Lookback", "frames": [116, 137]}, {"camera": "Cam_E0_Work", "frames": [138, 161]}],
            },
            "manual_shelter_valid_frames": [111, 161],
            "shipment_event_frame": 136,
            "coordinate_system": "Right-handed Z-up, meters (m)",
            "rg16_depth_encoding": "code = (R << 8) | G; depth_m = code > 0 ? code * 0.003 : Infinity; B = object_id",
            "z_tolerance_m": 0.008,
            "aa_fringe_depth_fill": "2-pass neighbor depth fill (Cam_E0_Work: 4-neighbor alpha>0; Cam_M1_Lookback: 8-neighbor alpha>0; Cam_M4_Shelter: 8-neighbor alpha>2)",
            "weathering_spec": "W2b/W3/W3b CHANNEL_SPEC Linear Rec.709 wetness strictly inside A>0; unified dry_time_min (0..90 min) clock decoupled from world frame f; 0 LSB zero-restore on S0_off/S1_dry/S4_dried",
            "color_pipeline_canvas2d": "Straight-alpha PNG via WebGL2 UNPACK_PREMULTIPLY_ALPHA_WEBGL=false -> IEC 61966-2-1 linear composite -> 4096-entry LUT (Work/Lookback) or numpy-rint exact sRGB (Shelter/wetness plate) -> Dirty-Rect Canvas2D putImageData",
            "color_pipeline_webgl2": "Straight-alpha GPU textures -> single GLSL ES 3.00 fragment shader (live W3b wetness + 2-pass AA depth + linear Over) with Dirty-Rect gl.SCISSOR_TEST & explicit inside-rect 1x1 readPixels completion fence; cross-backend diff vs Canvas2D <= 1 LSB (never called 0 LSB)",
            "renderer_auto_routing": "Software GPU (SwiftShader/llvmpipe/etc.) -> Canvas2D Mode D+ default; Hardware GPU -> WebGL2 GL2 default (with built-in 1-click device benchmark JSON export)",
            "runtime_decoupling": "simDispatch always 0; C01_river_locked_s0, UNKNOWN_ID_999, and empty ?sample= strictly 0 px, 0 network requests, 0 prefetch",
        },
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "files": file_entries,
    }

    freeze_path = handoff_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    print("[3/4] Asserting zero host-path leaks inside frozen handoff package...")
    check_no_host_paths(handoff_dir)

    print(f"Froze {len(file_entries)} files ({total_bytes} bytes) -> {freeze_path.relative_to(repo_root)}")
    print(f"freeze.json SHA-256: {freeze_sha}")

    print("[4/4] Running isolated clean-directory open check (with git-archive external dependency recovery)...")
    receipt = run_clean_open_check(repo_root, handoff_dir)
    receipt["freeze_json_sha256"] = freeze_sha
    receipt["elapsed_s"] = round(time.time() - t0, 2)
    receipt_path = m5b_root / "qa" / "m5b_clean_open_check.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"CLEAN OPEN CHECK PASSED ({receipt['freeze_files_verified']} files verified) -> {receipt_path.relative_to(repo_root)}")


if __name__ == "__main__":
    main()
