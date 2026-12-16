#!/usr/bin/env python3
"""
M5c Step 3: Freeze handoff package (exp_harbor_m5c/exchange/harbor_m5c_v1/) with
self-verifying freeze.json (strictly excluding itself), assert zero host paths,
verify all 13 upstream locked hashes (4 in-tree + 9 external via git show), and
execute an isolated clean-directory open check using the EXACT documented
git-archive dependency recovery commands (testing L0 default, L0->L1->L2->L3 live
switch on Canvas2D D+ & WebGL2 GL2 <=14/16 samplers, Cut_B2 Shelter + Role 2
auto-hide + reclamation, C01/UNKNOWN_ID zero-flash/zero-prefetch, and packs_c
removal 404 loose-PNG fallback).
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
    "m5b_unified_harbor": {
        "commit": "77c1b0eca674c5a0a2489f805d60e38bd49abcd4",
        "freeze_path": "exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json",
        "freeze_sha256": "1b2bcb287d68d4e2233359d025a18cd32e7479ab67daab2659e0528ea83fc765",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m5b/REPORT.md",
            "exp_harbor_m5b/HANDOFF.md",
            "exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json",
            "exp_harbor_m5b/replay/m5b_config.js",
            "exp_harbor_m5b/replay/m5b_engine.js",
        ],
    },
    "m3c_playback": {
        "commit": "8a90dd9a31e2a86afe92fddc03d56600101b5556",
        "freeze_path": "exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json",
        "freeze_sha256": "9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json",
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
        ],
    },
    "w4_bridge_facade": {
        "commit": "706a028b41ff6991d1166d82213c5515560467dc",
        "freeze_path": "exp_weathering_w4/exchange/weathering_w4_v1/freeze.json",
        "freeze_sha256": "c30b073b84addce49502c6da5ce0299c2cb12d8c09913626b309e8aba40c4c12",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w4/exchange/weathering_w4_v1/CHANNEL_SPEC.md",
            "exp_weathering_w4/exchange/weathering_w4_v1/w4_shared_facade_state.json",
            "exp_weathering_w4/exchange/weathering_w4_v1/presets_w4.json",
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png",
        ],
    },
    "e7_second_profession": {
        "commit": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
        "freeze_path": "exp_harbor_e7/exchange/harbor_e7_v1/freeze.json",
        "freeze_sha256": "01c6ae913de15c0ca4eb628ece060b0a1a888d50da1e2a19320a1b891b9dec15",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_e7/layers/role2_work/",
            "exp_harbor_e7/layers/role2_lookback/",
        ],
    },
    "rtx3050_hw_baseline": {
        "commit": "3532398ad996a6e9dfdecb7f10f42e7e4b6af09d",
        "freeze_path": "exp_gpu_bench_hw/m5b_device_benchmark_hw.json",
        "freeze_sha256": "1a13b22d10c8c62e61c232e085fb37f339d3c6b507fd2ba5ddcdd254b34d9646",
        "in_tree": False,
        "used_paths": [
            "exp_gpu_bench_hw/m5b_device_benchmark_hw.json",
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
    "git archive 706a028b41ff6991d1166d82213c5515560467dc exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png | tar -x",
    "git archive e001a45e5ab84d235bfbec0609a9aa67d7845ce9 exp_harbor_e7/layers/role2_work exp_harbor_e7/layers/role2_lookback | tar -x",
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
        assert actual == info["freeze_sha256"], f"Upstream {key} hash mismatch: {actual} != {info['freeze_sha256']}"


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
    cls = type("M5cCleanCheckHandler", (QuietHandler,), {"root_dir": str(root_dir)})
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
    tmp_base = Path(tempfile.mkdtemp(prefix="m5c_clean_open_"))
    try:
        # 1. Copy ONLY the frozen handoff directory into clean temp tree
        clean_handoff = tmp_base / "exp_harbor_m5c" / "exchange" / "harbor_m5c_v1"
        shutil.copytree(handoff_dir, clean_handoff)

        # 2. Verify 100% of freeze.json hashes inside isolated copy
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
        shutil.copytree(clean_handoff / "replay", tmp_base / "exp_harbor_m5c" / "replay")

        (tmp_base / "exp_harbor_m3" / "layers").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3b" / "replay").mkdir(parents=True, exist_ok=True)
        os.symlink(repo_root / "exp_harbor_m3" / "layers" / "runtime", tmp_base / "exp_harbor_m3" / "layers" / "runtime")
        packs_link = tmp_base / "exp_harbor_m3b" / "packs_c"
        os.symlink(repo_root / "exp_harbor_m3b" / "packs_c", packs_link)
        for js_name in ("state_gate_e2.js", "m3b_asset_index.js", "m3b_pack_c_index.js"):
            os.symlink(repo_root / "exp_harbor_m3b" / "replay" / js_name, tmp_base / "exp_harbor_m3b" / "replay" / js_name)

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
        extract_git_archive_to(repo_root, "706a028b41ff6991d1166d82213c5515560467dc", [
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png",
        ], tmp_base)
        extract_git_archive_to(repo_root, "e001a45e5ab84d235bfbec0609a9aa67d7845ce9", [
            "exp_harbor_e7/layers/role2_work",
            "exp_harbor_e7/layers/role2_lookback",
        ], tmp_base)

        httpd, url = start_server(tmp_base)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                ctx = browser.new_context(viewport={"width": 1280, "height": 720})

                # Test A: Default L0 -> L1 -> L2 -> L3 live switch (Canvas2D D+ & WebGL2 <=14/16 samplers) + Cut_B2 Shelter + Role 2 auto-hide & reclaim
                pg = ctx.new_page()
                errs_a = []
                pg.on("pageerror", lambda e: errs_a.append(str(e)))
                pg.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
                pg.goto(f"{url}/exp_harbor_m5c/replay/index.html", wait_until="domcontentloaded")
                pg.wait_for_function("() => window.__M5C_REPLAY__ && window.__M5C_REPLAY__.getState().ready === true", timeout=35000)
                main_check = pg.evaluate(
                    """async () => {
                        const E = window.__M5C_REPLAY__;
                        const s0 = E.getState();
                        const nz = () => {
                            const px = E.getActiveCanvasPixels();
                            let c = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) c++;
                            return c;
                        };
                        const initNz = nz();
                        await E.setTier("L1");
                        await E.setWorldFrame(96, { streamContinue: false });
                        await E.setTier("L2");
                        await E.setWorldFrame(95, { streamContinue: false });
                        await E.setWorldFrame(136, { streamContinue: false });
                        const sL2 = E.getState();
                        await E.setTier("L3");
                        const c2dL3Nz = nz();
                        const sL3C2d = E.getState();
                        await E.setRenderer("webgl2");
                        const glL3Nz = nz();
                        const sL3Gl2 = E.getState();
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
                            initWetBytes: s0.telemetry.wetnessNetworkBytes,
                            initW4Bytes: s0.telemetry.w4NetworkBytes,
                            initRole2Bytes: s0.telemetry.role2NetworkBytes,
                            initShelterBytes: s0.telemetry.shelterNetworkBytes,
                            initPackFetch: s0.telemetry.packFetchCount,
                            initPackFallback: s0.telemetry.packFallbackCount,
                            w4DualCamBytes: sL2.telemetry.w4NetworkBytes,
                            l3Role2Bytes: sL3C2d.telemetry.role2NetworkBytes,
                            c2dL3NonzeroPx: c2dL3Nz,
                            gl2Renderer: sL3Gl2.renderer,
                            gl2NonzeroPx: glL3Nz,
                            gl2MaxSamplersUsedPerPass: sL3Gl2.glInfo.maxSamplersUsedPerPass,
                            gl2D3d11RedlinePass: sL3Gl2.glInfo.d3d11TextureRedlinePass,
                            shelterCamera: sShelter.camera,
                            shelterNonzeroPx: shNz,
                            shelterRole2Active: E.isRole2ActiveForCam("Cam_M4_Shelter"),
                            shelterBytesLoaded: sShelter.telemetry.shelterNetworkBytes,
                            shelterResidentAfterReturn: sReclaimed.telemetry.shelterResidentCpuBytes + sReclaimed.telemetry.shelterResidentGpuBytes,
                            shelterReclaimedTotal: sReclaimed.telemetry.shelterReclaimedBytesTotal,
                            simDispatch: sReclaimed.simDispatch,
                        };
                    }"""
                )
                pg.close()

                # Test B: C01 & UNKNOWN_ID zero-flash / zero-prefetch gates even when ?tier=L3
                gate_res = {}
                for sid in ("C01_river_locked_s0", "UNKNOWN_ID_999"):
                    pg_g = ctx.new_page()
                    errs_g = []
                    pg_g.on("pageerror", lambda e: errs_g.append(str(e)))
                    pg_g.on("console", lambda m: errs_g.append(m.text) if m.type == "error" else None)
                    pg_g.goto(f"{url}/exp_harbor_m5c/replay/index.html?sample={sid}&tier=L3", wait_until="domcontentloaded")
                    pg_g.wait_for_function("() => window.__M5C_REPLAY__ && window.__M5C_REPLAY__.getState().ready === true", timeout=25000)
                    pg_g.wait_for_timeout(150)
                    r = pg_g.evaluate(
                        """() => {
                            const E = window.__M5C_REPLAY__;
                            const st = E.getState();
                            const px = E.getActiveCanvasPixels();
                            let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                            return {
                                gateAllowed: st.gateAllowed, gateVerdict: st.gateVerdict,
                                canvasNonzeroPx: nz,
                                netReq: st.telemetry.networkRequestsTotal,
                                netPrefetch: st.telemetry.networkRequestsPrefetch,
                                w4Bytes: st.telemetry.w4NetworkBytes,
                                role2Bytes: st.telemetry.role2NetworkBytes,
                                shelterBytes: st.telemetry.shelterNetworkBytes,
                                simDispatch: st.simDispatch,
                            };
                        }"""
                    )
                    r["console_errors"] = errs_g
                    r["pass"] = (
                        (not r["gateAllowed"]) and r["canvasNonzeroPx"] == 0 and r["netReq"] == 0
                        and r["netPrefetch"] == 0 and r["w4Bytes"] == 0 and r["role2Bytes"] == 0
                        and r["shelterBytes"] == 0 and r["simDispatch"] == 0 and len(errs_g) == 0
                    )
                    gate_res[sid] = r
                    pg_g.close()

                # Test C: Remove packs_c symlink -> verify automatic 404 loose-PNG fallback on L3
                packs_link.unlink()
                pg_fb = ctx.new_page()
                page_errs_c = []
                pg_fb.on("pageerror", lambda e: page_errs_c.append(str(e)))
                pg_fb.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=canvas2d&mode=D%2B&tier=L3&cam=Cam_E0_Work&frame=136", wait_until="domcontentloaded")
                pg_fb.wait_for_function("() => window.__M5C_REPLAY__ && window.__M5C_REPLAY__.getState().ready === true", timeout=25000)
                fb_check = pg_fb.evaluate(
                    """() => {
                        const E = window.__M5C_REPLAY__;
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
            and main_check["initWetBytes"] == 0
            and main_check["initW4Bytes"] == 0
            and main_check["initRole2Bytes"] == 0
            and main_check["initShelterBytes"] == 0
            and main_check["initPackFetch"] >= 2
            and main_check["initPackFallback"] == 0
            and main_check["w4DualCamBytes"] == 241655
            and main_check["l3Role2Bytes"] > 0
            and main_check["c2dL3NonzeroPx"] > 900000
            and main_check["gl2Renderer"] == "webgl2"
            and main_check["gl2NonzeroPx"] > 900000
            and main_check["gl2MaxSamplersUsedPerPass"] <= 16
            and main_check["gl2D3d11RedlinePass"] is True
            and main_check["shelterCamera"] == "Cam_M4_Shelter"
            and main_check["shelterNonzeroPx"] > 900000
            and main_check["shelterRole2Active"] is False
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
            "schema": "starfire.m5c.clean_open_check.v1",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "freeze_files_verified": verified_files,
            "freeze_self_excluded": True,
            "git_archive_external_deps_verified": True,
            "unified_living_harbor_check": {**main_check, "console_errors": errs_a, "pass": main_ok},
            "blocked_state_gate_checks": gate_res,
            "missing_packs_404_fallback_check": {**fb_check, "page_errors": page_errs_c, "pass": fb_ok},
            "all_pass": bool(main_ok and gates_ok and fb_ok),
        }
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m5c_root = repo_root / "exp_harbor_m5c"
    handoff_dir = m5c_root / "exchange" / "harbor_m5c_v1"

    print("[1/4] Verifying all 13 upstream locked SHA-256 hashes...")
    verify_upstream_locks(repo_root)

    print("[2/4] Asserting zero host-path leaks across exp_harbor_m5c...")
    check_no_host_paths(m5c_root)

    if handoff_dir.exists():
        shutil.rmtree(handoff_dir)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    copy_plan = [
        ("REPORT.md", "docs/REPORT.md", "M5c Chinese experiment report: normal-frame verdict, L0->L3 marginal cost ledger, W4+E7+D3D11<=16 design & risks, parity & ablation results"),
        ("HANDOFF.md", "docs/HANDOFF.md", "M5c handoff guide, standalone offline review vs 7-command git-archive upstream recovery, and frame/coordinate/color/sampler conventions"),
        ("README.md", "docs/README.md", "Quick index and launch guide for exp_harbor_m5c"),
        ("qa/m5c_parity_and_gates.json", "meta/m5c_parity_and_gates.json", "Step 1 complete 22/22 parity, W4 facade orthogonality & 0-px leak, E7 102f 0-px overlap & max() shadow union, D3D11 <=14/16 sampler check, cross-backend diff, and all M5b regression gates"),
        ("qa/m5c_benchmark_ablation.json", "meta/m5c_benchmark_ablation.json", "Step 2 complete 4-tier L0->L3 3x Cold & 3x Warm Suite A/B ablation (Canvas2D D+ & WebGL2 3-Pass), marginal deltas, and Mode C / Cut_B2 references"),
        ("qa/boards/m5c_board1_living_harbor_and_diff.png", "qa_boards/m5c_board1_living_harbor_and_diff.png", "Offline visual board 1: f095/f111/f136/f161 dual-cam L0 vs L3, 16x |GL2-C2D| diff, max() shadow union proof, and W4 T0-T3 orthogonality"),
        ("qa/boards/m5c_board2_l0_l3_ablation_and_gl2.png", "qa_boards/m5c_board2_l0_l3_ablation_and_gl2.png", "Offline visual board 2: L0->L3 marginal cost table & charts, same-scale f090-f103 L3 Gantt (C2D vs GL2), and RTX 3050 D3D11 reference"),
        ("qa/browser_screenshots/m5c_l3_work_f136_c2d.png", "qa_screenshots/m5c_l3_work_f136_c2d.png", "Offline browser screenshot: Cam_E0_Work f136 L3 full-load dual-character & dual-weathering (Canvas2D D+, 1280x720)"),
        ("qa/browser_screenshots/m5c_l3_lookback_f095_c2d.png", "qa_screenshots/m5c_l3_lookback_f095_c2d.png", "Offline browser screenshot: Cam_M1_Lookback f095 L3 full-load pre-cut with Shelter disabled (Canvas2D D+, 1280x720)"),
        ("qa/browser_screenshots/m5c_l3_work_f161_gl2.png", "qa_screenshots/m5c_l3_work_f161_gl2.png", "Offline browser screenshot: Cam_E0_Work f161 L3 full-load rendered via WebGL2 3-Pass <=14/16 samplers (1280x720)"),
        ("qa/browser_screenshots/m5c_shelter_f145_auto_hide_r2.png", "qa_screenshots/m5c_shelter_f145_auto_hide_r2.png", "Offline browser screenshot: Cut_B2 Cam_M4_Shelter f145 with E7 Role 2 safely auto-hidden and zero errors (1280x720)"),
        ("qa/browser_screenshots/m5c_c01_blocked.png", "qa_screenshots/m5c_c01_blocked.png", "Offline browser screenshot: C01_river_locked_s0 zero-flash zero-prefetch state gate under L3 query (1280x720)"),
        ("replay/index.html", "replay/index.html", "Unified M5c Living Harbor review UI with L0-L3 presets, W3b+W4 weathering controls, E7 Role 2 toggle, <=16 sampler badge, and selectable L0/L3 real-device benchmark export"),
        ("replay/m5c_config.js", "replay/m5c_config.js", "Locked M5c metadata config combining M5b, W4 bridge facade presets/ROIs, E7 Role 2 60f dual-cam ROIs, and L0-L3 tier specs"),
        ("replay/m5c_engine.js", "replay/m5c_engine.js", "Unified 3-camera Canvas2D D+ & 3-Pass WebGL2 (3/6/14 <= 16 samplers) engine with W3b+W4 linear weathering, E7 Role 2, max() shadow union, and Shelter reclamation"),
        ("scripts/step1_verify_m5c_parity_and_gates.py", "scripts/step1_verify_m5c_parity_and_gates.py", "Reproducible Step 1 22-gate parity, W4/E7, <=16 sampler, and Board 1 verifier"),
        ("scripts/step2_benchmark_m5c_ablation.py", "scripts/step2_benchmark_m5c_ablation.py", "Reproducible Step 2 phased 4-tier L0->L3 Cold/Warm ablation benchmark and Board 2 renderer"),
        ("scripts/step3_freeze_m5c_handoff.py", "scripts/step3_freeze_m5c_handoff.py", "Reproducible Step 3 handoff freeze manifest generator and isolated clean-directory open verifier"),
    ]

    def rewrite_handoff_doc_links(text: str) -> str:
        replacements = [
            ("(scripts/", "(../scripts/"),
            ("(qa/boards/", "(../qa_boards/"),
            ("(qa/browser_screenshots/", "(../qa_screenshots/"),
            ("(qa/m5c_", "(../meta/m5c_"),
            ("(replay/", "(../replay/"),
            ("(exchange/harbor_m5c_v1/freeze.json)", "(../freeze.json)"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    file_entries = []
    total_bytes = 0
    for src_rel, dst_rel, purpose in copy_plan:
        src = m5c_root / src_rel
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

    # Verify every relative markdown link in top-level docs AND exchange docs/ resolves cleanly!
    for doc_path in (m5c_root / "REPORT.md", m5c_root / "HANDOFF.md", m5c_root / "README.md"):
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "exchange/harbor_m5c_v1/freeze.json", f"Broken top-level link in {doc_path.name}: {target}"

    for doc_name in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
        doc_path = handoff_dir / doc_name
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "../freeze.json", f"Broken handoff link in {doc_name}: {target}"

    freeze_data = {
        "schema": "starfire.m5c.handoff_freeze.v1",
        "package_name": "harbor_m5c_v1",
        "branch": "exp/harbor-m5c",
        "parent_commit": UPSTREAM_LOCKED["m5b_unified_harbor"]["commit"],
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
        "entrypoints": {
            "standalone_offline_review": [
                "docs/REPORT.md",
                "docs/HANDOFF.md",
                "docs/README.md",
                "qa_boards/m5c_board1_living_harbor_and_diff.png",
                "qa_boards/m5c_board2_l0_l3_ablation_and_gl2.png",
                "qa_screenshots/m5c_l3_work_f136_c2d.png",
                "qa_screenshots/m5c_l3_lookback_f095_c2d.png",
                "qa_screenshots/m5c_l3_work_f161_gl2.png",
                "qa_screenshots/m5c_shelter_f145_auto_hide_r2.png",
                "qa_screenshots/m5c_c01_blocked.png",
                "meta/m5c_parity_and_gates.json",
                "meta/m5c_benchmark_ablation.json",
            ],
            "interactive_replay_requires_upstream_recovery": "exp_harbor_m5c/replay/index.html",
            "local_http_launch_cmd": "python3 -m http.server 8000",
            "local_http_url": "http://127.0.0.1:8000/exp_harbor_m5c/replay/index.html",
        },
        "upstream_dependency_recovery": {
            "in_tree_present_on_branch": [
                "exp_harbor_m3/layers/runtime/",
                "exp_harbor_m3b/packs_c/",
                "exp_harbor_m3b/replay/state_gate_e2.js",
                "exp_harbor_m3b/replay/m3b_asset_index.js",
                "exp_harbor_m3b/replay/m3b_pack_c_index.js",
                "exp_harbor_m5b/",
            ],
            "m5_metadata_note": "M5 cut schedule and world frame table are baked into exp_harbor_m5c/replay/m5c_config.js; no runtime M5 directory checkout is needed.",
            "external_sibling_git_archive_commands": GIT_ARCHIVE_RECOVERY_CMDS,
        },
        "conventions": {
            "resolution": [1344, 756],
            "fps": 24,
            "world_frame_range": [60, 161],
            "frame_count": 102,
            "duration_sec": 4.25,
            "coordinate_origin": "top-left (0, 0), +x right, +y down; Blender Z-up right-handed world meters",
            "color_space": "sRGB 8-bit plates/output; Linear Non-sRGB W3b/W4 masks & RG16+ID depth; all blending in Linear Rec.709 with single final sRGB encode",
            "depth_encoding": "RG16+ID step=0.003 m, zTol=0.008 m, tieBreak=0.0001 m",
            "actor_depth_priority": {"crate": 0, "worker": 1, "role2": 1.5, "ship": 2},
            "role2_mapping_formula": "f <= 111 ? ((f - 103 + 60) % 60) : (f <= 136 ? 8 + round((f - 111) * 17 / 25) : 25 + round((f - 136) * 29 / 25))",
            "role2_locked_alignments": {"f111": 8, "f136": 25, "f161": 54},
            "shadow_union": "pixel-wise max(porter_T3, role2_T3) before single-pass deck tint/floor blend (zero double-darkening)",
            "webgl2_d3d11_sampler_budget": {"pass0_packMasks": 3, "pass1_staticWeather": 6, "pass2_dynamicComposite": 14, "max_per_pass": 14, "d3d11_hard_limit": 16},
            "default_cut": "B_tail_work",
            "shelter_valid_frames": [111, 161],
            "weathering_clocks": "dry_time_min in [0, 90] shared across W3b+W4; W4 age/maintenance in [0, 1] orthogonal; never reset on camera switch/pause/scrub",
        },
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "files": file_entries,
    }
    freeze_path = handoff_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    print(f"[3/4] Frozen {len(file_entries)} files ({total_bytes:,} B), freeze.json SHA-256 = {freeze_sha}")
    print("[4/4] Running isolated clean-directory open check via git archive recovery...")
    clean_receipt = run_clean_open_check(repo_root, handoff_dir)
    clean_receipt["freeze_json_sha256"] = freeze_sha
    clean_receipt["elapsed_sec"] = round(time.time() - t0, 2)
    (m5c_root / "qa" / "m5c_clean_open_check.json").write_text(json.dumps(clean_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    check_no_host_paths(m5c_root)
    print(json.dumps({
        "freeze_json_sha256": freeze_sha,
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "clean_open_all_pass": clean_receipt["all_pass"],
    }, indent=2))


if __name__ == "__main__":
    main()
