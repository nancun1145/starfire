#!/usr/bin/env python3
"""
M6b Step 3: Freeze handoff package (exp_harbor_m6b/exchange/harbor_m6b_v1/) with
self-verifying freeze.json (strictly excluding itself), assert zero host paths
and zero copied upstream M6-L4/E7 PNGs inside exp_harbor_m6b/, verify all 15
upstream locked hashes (5 in-tree + 10 external via git show), and execute an
isolated clean-directory open check using the EXACT documented 8 git-archive
dependency recovery commands (testing L0 default with L4=0 B, L3 packed with
E7 M3PK + WebCodecs ImageDecoder 0 readPixels, WebGL2 4-Pass <=14/16 samplers,
Cam_L4_Warehouse f003 ID=43=2003px & f038 store=1 + leave full reclamation 0 B
with outdoor clocks intact, C01/UNKNOWN_ID with L4 URL params 0 px / 0 req,
and packs_e7 + packs_c removal 404 loose-PNG fallbacks).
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
    "m5c_living_harbor": {
        "commit": "3655a9c4e12fefa0d773c7f37915115ee091a0c3",
        "freeze_path": "exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json",
        "freeze_sha256": "f269ccb7cd4012b66a23258e47b6513b78666561cca17ef24f13eaee275ea1c3",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m5c/REPORT.md",
            "exp_harbor_m5c/HANDOFF.md",
            "exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json",
            "exp_harbor_m5c/replay/m5c_config.js",
            "exp_harbor_m5c/replay/m5c_engine.js",
        ],
    },
    "m5b_unified_harbor": {
        "commit": "77c1b0eca674c5a0a2489f805d60e38bd49abcd4",
        "freeze_path": "exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json",
        "freeze_sha256": "1b2bcb287d68d4e2233359d025a18cd32e7479ab67daab2659e0528ea83fc765",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json",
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
    "m6_l4_warehouse": {
        "commit": "2374210fcade5dad5410082b6f59022c2d0733ec",
        "freeze_path": "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/freeze.json",
        "freeze_sha256": "50e225d87370c2687437bb90b1ab16c1f896307b8c50e8a5cd8154147ef1d161",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static/l4_warehouse_plate.png",
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static/l4_static_rg16_id.png",
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static/l4_floor_receiver_mask.png",
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime/",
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
    "w4_bridge_facade": {
        "commit": "706a028b41ff6991d1166d82213c5515560467dc",
        "freeze_path": "exp_weathering_w4/exchange/weathering_w4_v1/freeze.json",
        "freeze_sha256": "c30b073b84addce49502c6da5ce0299c2cb12d8c09913626b309e8aba40c4c12",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png",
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
    "git archive 2374210fcade5dad5410082b6f59022c2d0733ec exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime | tar -x",
    "git archive e001a45e5ab84d235bfbec0609a9aa67d7845ce9 exp_harbor_e7/layers/role2_work exp_harbor_e7/layers/role2_lookback | tar -x",
]

E7_PACK_IDS = [
    "role2_work_g00_f000_014.m3pack",
    "role2_work_g01_f015_029.m3pack",
    "role2_work_g02_f030_044.m3pack",
    "role2_work_g03_f045_059.m3pack",
    "role2_lookback_g00_f000_014.m3pack",
    "role2_lookback_g01_f015_029.m3pack",
    "role2_lookback_g02_f030_044.m3pack",
    "role2_lookback_g03_f045_059.m3pack",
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


def assert_no_upstream_asset_copies(m6b_root: Path):
    # Ensure zero M6-L4 or E7 loose PNGs were accidentally copied into exp_harbor_m6b/
    allowed_png_dirs = {
        "qa/boards",
        "qa/browser_screenshots",
        "exchange/harbor_m6b_v1/qa_boards",
        "exchange/harbor_m6b_v1/qa_screenshots",
    }
    bad = []
    for f in sorted(m6b_root.rglob("*.png")):
        rel_dir = str(f.parent.relative_to(m6b_root))
        if rel_dir not in allowed_png_dirs:
            bad.append(str(f.relative_to(m6b_root)))
    if bad:
        raise AssertionError(f"Unexpected PNGs copied into exp_harbor_m6b (zero-copy violation): {bad}")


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
    cls = type("M6bCleanCheckHandler", (QuietHandler,), {"root_dir": str(root_dir)})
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
    tmp_base = Path(tempfile.mkdtemp(prefix="m6b_clean_open_"))
    try:
        # 1. Copy ONLY the frozen handoff directory into clean temp tree
        clean_handoff = tmp_base / "exp_harbor_m6b" / "exchange" / "harbor_m6b_v1"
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

        # 3. Stage replay & packs_e7 strictly from frozen handoff copy & recover upstream deps via exact 8 git archive commands!
        shutil.copytree(clean_handoff / "replay", tmp_base / "exp_harbor_m6b" / "replay")
        packs_e7_dir = tmp_base / "exp_harbor_m6b" / "packs_e7"
        shutil.copytree(clean_handoff / "packs_e7", packs_e7_dir)

        (tmp_base / "exp_harbor_m3" / "layers").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3b" / "replay").mkdir(parents=True, exist_ok=True)
        os.symlink(repo_root / "exp_harbor_m3" / "layers" / "runtime", tmp_base / "exp_harbor_m3" / "layers" / "runtime")
        packs_c_link = tmp_base / "exp_harbor_m3b" / "packs_c"
        os.symlink(repo_root / "exp_harbor_m3b" / "packs_c", packs_c_link)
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
        extract_git_archive_to(repo_root, "2374210fcade5dad5410082b6f59022c2d0733ec", [
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static",
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime",
        ], tmp_base)
        extract_git_archive_to(repo_root, "e001a45e5ab84d235bfbec0609a9aa67d7845ce9", [
            "exp_harbor_e7/layers/role2_work",
            "exp_harbor_e7/layers/role2_lookback",
        ], tmp_base)

        httpd, url = start_server(tmp_base)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
                )
                ctx = browser.new_context(viewport={"width": 1280, "height": 720})

                # Test A: Default L0 -> L3 Packed (ImgDec 0 rPx, L4=0 B) -> GL2 4-Pass (<=14/16) -> Cam_L4_Warehouse (f003 occ=2003, f038 stored=1) -> Leave L4 (0 B + clocks intact)
                pg = ctx.new_page()
                errs_a = []
                pg.on("pageerror", lambda e: errs_a.append(str(e)))
                pg.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
                pg.goto(f"{url}/exp_harbor_m6b/replay/index.html", wait_until="domcontentloaded")
                pg.wait_for_function("() => window.__M6B_REPLAY__ && window.__M6B_REPLAY__.getState().ready === true", timeout=45000)
                main_check = pg.evaluate(
                    """async () => {
                        const E = window.__M6B_REPLAY__;
                        const s0 = E.getState();
                        const nz = () => {
                            const px = E.getActiveCanvasPixels();
                            let c = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) c++;
                            return c;
                        };
                        const initNz = nz();
                        await E.setTier("L3");
                        await E.setWorldFrame(136, { streamContinue: false });
                        await E.setDryTimeMin(42);
                        await E.setW4Age(0.72);
                        await E.setW4Maint(0.35);
                        const c2dL3Nz = nz();
                        const sL3C2d = E.getState();
                        await E.setRenderer("webgl2");
                        const glL3Nz = nz();
                        const sL3Gl2 = E.getState();
                        await E.setRenderer("canvas2d");

                        // Enter Cam_L4_Warehouse on demand
                        await E.setCamera("Cam_L4_Warehouse");
                        await E.setL4Frame(3, { streamContinue: false, isForward: true });
                        const sL4f3 = E.getState();
                        const l4f3Nz = nz();
                        await E.setL4Frame(38, { streamContinue: false, isForward: true });
                        const sL4f38 = E.getState();
                        await E.setRenderer("webgl2");
                        const l4Gl2Nz = nz();
                        const sL4Gl2 = E.getState();
                        await E.setRenderer("canvas2d");

                        // Leave L4 -> full reclamation 0 B & outdoor clocks intact
                        await E.setCamera("Cam_E0_Work");
                        const sAfterL4 = E.getState();
                        return {
                            initCut: s0.cutId,
                            initCamera: s0.camera,
                            initRenderer: s0.renderer,
                            initSchedule: s0.scheduleMode,
                            initNonzeroPx: initNz,
                            initL4Bytes: s0.telemetry.l4NetworkBytes,
                            initRole2Bytes: s0.telemetry.role2NetworkBytes,
                            l3E7PackFetch: sL3C2d.telemetry.e7PackFetchCount,
                            l3E7PackFallback: sL3C2d.telemetry.e7PackFallbackCount,
                            l3ReadPixels: sL3C2d.telemetry.readerGlReadPixelsCount,
                            l3ImageDecoderCount: sL3C2d.telemetry.imageDecoderCount,
                            l3L4Bytes: sL3C2d.telemetry.l4NetworkBytes,
                            c2dL3NonzeroPx: c2dL3Nz,
                            gl2Renderer: sL3Gl2.renderer,
                            gl2NonzeroPx: glL3Nz,
                            gl2MaxSamplersUsedPerPass: sL3Gl2.glInfo.maxSamplersUsedPerPass,
                            gl2SamplersPerPass: sL3Gl2.glInfo.samplersPerPass,
                            gl2D3d11RedlinePass: sL3Gl2.glInfo.d3d11TextureRedlinePass,
                            l4f3Occ43: sL4f3.lastL4Id43OccludedPx,
                            l4f3NonzeroPx: l4f3Nz,
                            l4f38StoredCount: sL4f38.warehouseStoredCount,
                            l4NetBytes: sL4f38.telemetry.l4NetworkBytes,
                            l4Gl2NonzeroPx: l4Gl2Nz,
                            l4Gl2Pass3Samplers: sL4Gl2.glInfo.samplersPerPass.pass3_l4Warehouse,
                            afterLeaveL4Resident: sAfterL4.telemetry.l4ResidentCpuBytes + sAfterL4.telemetry.l4ResidentGpuBytes,
                            afterLeaveReclaimedTotal: sAfterL4.telemetry.l4ReclaimedBytesTotal,
                            clocksPreserved: {
                                dryTimeMin: sAfterL4.dryTimeMin,
                                w4Age: sAfterL4.w4Age,
                                w4Maint: sAfterL4.w4Maint,
                                role2Enabled: sAfterL4.role2Enabled,
                            },
                            simDispatch: sAfterL4.simDispatch,
                        };
                    }"""
                )
                pg.close()

                # Test B: C01 & UNKNOWN_ID zero-flash / zero-prefetch gates even when ?cam=Cam_L4_Warehouse or ?cut=L3_to_L4
                gate_res = {}
                for sid, extra in (
                    ("C01_river_locked_s0", "cam=Cam_L4_Warehouse&l4Frame=38"),
                    ("UNKNOWN_ID_999", "cut=L3_to_L4&tier=L3"),
                ):
                    pg_g = ctx.new_page()
                    errs_g = []
                    pg_g.on("pageerror", lambda e: errs_g.append(str(e)))
                    pg_g.on("console", lambda m: errs_g.append(m.text) if m.type == "error" else None)
                    pg_g.goto(f"{url}/exp_harbor_m6b/replay/index.html?sample={sid}&{extra}", wait_until="domcontentloaded")
                    pg_g.wait_for_function("() => window.__M6B_REPLAY__ && window.__M6B_REPLAY__.getState().ready === true", timeout=25000)
                    pg_g.wait_for_timeout(150)
                    r = pg_g.evaluate(
                        """() => {
                            const E = window.__M6B_REPLAY__;
                            const st = E.getState();
                            const px = E.getActiveCanvasPixels();
                            let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                            return {
                                gateAllowed: st.gateAllowed, gateVerdict: st.gateVerdict,
                                canvasNonzeroPx: nz,
                                netReq: st.telemetry.networkRequestsTotal,
                                netPrefetch: st.telemetry.networkRequestsPrefetch,
                                l4Bytes: st.telemetry.l4NetworkBytes,
                                role2Bytes: st.telemetry.role2NetworkBytes,
                                simDispatch: st.simDispatch,
                            };
                        }"""
                    )
                    r["console_errors"] = errs_g
                    r["pass"] = (
                        (not r["gateAllowed"]) and r["canvasNonzeroPx"] == 0 and r["netReq"] == 0
                        and r["netPrefetch"] == 0 and r["l4Bytes"] == 0 and r["role2Bytes"] == 0
                        and r["simDispatch"] == 0 and len(errs_g) == 0
                    )
                    gate_res[sid] = r
                    pg_g.close()

                # Test C: Remove packs_e7/ AND packs_c symlink -> verify automatic 404 loose-PNG fallback on L3
                shutil.rmtree(packs_e7_dir)
                packs_c_link.unlink()
                pg_fb = ctx.new_page()
                page_errs_c = []
                pg_fb.on("pageerror", lambda e: page_errs_c.append(str(e)))
                pg_fb.goto(f"{url}/exp_harbor_m6b/replay/index.html?renderer=canvas2d&mode=D%2B&tier=L3&cam=Cam_E0_Work&frame=136", wait_until="domcontentloaded")
                pg_fb.wait_for_function("() => window.__M6B_REPLAY__ && window.__M6B_REPLAY__.getState().ready === true", timeout=30000)
                fb_check = pg_fb.evaluate(
                    """() => {
                        const E = window.__M6B_REPLAY__;
                        const st = E.getState();
                        const px = E.getActiveCanvasPixels();
                        let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                        return {
                            packFetchCount: st.telemetry.packFetchCount,
                            packFallbackCount: st.telemetry.packFallbackCount,
                            e7PackFetchCount: st.telemetry.e7PackFetchCount,
                            e7PackFallbackCount: st.telemetry.e7PackFallbackCount,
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

        clk = main_check["clocksPreserved"]
        main_ok = (
            main_check["initCut"] == "B_tail_work"
            and main_check["initCamera"] == "Cam_M1_Lookback"
            and main_check["initRenderer"] == "canvas2d"
            and main_check["initSchedule"] == "D+"
            and main_check["initNonzeroPx"] > 900000
            and main_check["initL4Bytes"] == 0
            and main_check["initRole2Bytes"] == 0
            and main_check["l3E7PackFetch"] >= 1
            and main_check["l3E7PackFallback"] == 0
            and main_check["l3ReadPixels"] == 0
            and main_check["l3ImageDecoderCount"] > 0
            and main_check["l3L4Bytes"] == 0
            and main_check["c2dL3NonzeroPx"] > 900000
            and main_check["gl2Renderer"] == "webgl2"
            and main_check["gl2NonzeroPx"] > 900000
            and main_check["gl2MaxSamplersUsedPerPass"] == 14
            and main_check["gl2D3d11RedlinePass"] is True
            and main_check["l4f3Occ43"] == 2003
            and main_check["l4f3NonzeroPx"] > 900000
            and main_check["l4f38StoredCount"] == 1
            and main_check["l4NetBytes"] > 2000000
            and main_check["l4Gl2NonzeroPx"] > 900000
            and main_check["l4Gl2Pass3Samplers"] == 6
            and main_check["afterLeaveL4Resident"] == 0
            and main_check["afterLeaveReclaimedTotal"] > 20000000
            and abs(clk["dryTimeMin"] - 42) < 1e-6
            and abs(clk["w4Age"] - 0.72) < 1e-6
            and abs(clk["w4Maint"] - 0.35) < 1e-6
            and clk["role2Enabled"] is True
            and main_check["simDispatch"] == 0
            and len(errs_a) == 0
        )
        gates_ok = all(v["pass"] for v in gate_res.values())
        fb_ok = (
            fb_check["packFetchCount"] == 0
            and fb_check["packFallbackCount"] >= 1
            and fb_check["e7PackFetchCount"] == 0
            and fb_check["e7PackFallbackCount"] >= 1
            and fb_check["canvasNonzeroPx"] > 900000
            and fb_check["simDispatch"] == 0
            and len(page_errs_c) == 0
        )
        assert main_ok, f"Clean open main check failed: {main_check} errs={errs_a}"
        assert gates_ok, f"Clean open gate check failed: {gate_res}"
        assert fb_ok, f"Clean open 404 fallback check failed: {fb_check} page_errs={page_errs_c}"

        return {
            "schema": "starfire.m6b.clean_open_check.v1",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "freeze_files_verified": verified_files,
            "freeze_self_excluded": True,
            "git_archive_external_deps_verified": True,
            "unified_4cam_harbor_check": {**main_check, "console_errors": errs_a, "pass": main_ok},
            "blocked_state_gate_checks": gate_res,
            "missing_packs_404_fallback_check": {**fb_check, "page_errors": page_errs_c, "pass": fb_ok},
            "all_pass": bool(main_ok and gates_ok and fb_ok),
        }
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m6b_root = repo_root / "exp_harbor_m6b"
    handoff_dir = m6b_root / "exchange" / "harbor_m6b_v1"

    print("[1/5] Verifying all 15 upstream locked SHA-256 hashes...")
    verify_upstream_locks(repo_root)

    print("[2/5] Asserting zero host-path leaks and zero copied upstream M6-L4/E7 PNGs...")
    check_no_host_paths(m6b_root)
    assert_no_upstream_asset_copies(m6b_root)

    if handoff_dir.exists():
        shutil.rmtree(handoff_dir)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    copy_plan = [
        ("REPORT.md", "docs/REPORT.md", "M6b Chinese experiment report: normal-frame verdict, retained vs abandoned decode architectures, E7 M3PK + WebCodecs ImageDecoder L3 speedup, L4 4-camera zero-copy mount & full reclamation, parity & benchmark results, risks & untested items"),
        ("HANDOFF.md", "docs/HANDOFF.md", "M6b handoff guide: standalone offline review vs 8-command git-archive upstream recovery, step0 pack reproducibility, and frame/coordinate/color/sampler conventions"),
        ("README.md", "docs/README.md", "Quick index and launch guide for exp_harbor_m6b"),
        ("qa/m6b_pack_e7_manifest.json", "meta/m6b_pack_e7_manifest.json", "Step 0 E7 M3PK v1 chunk manifest (8 chunks, 360 PNGs, byte sizes, SHA-256, 0-byte lossless verification)"),
        ("qa/m6b_parity_and_gates.json", "meta/m6b_parity_and_gates.json", "Step 1 complete 26/26 parity, E7 M3PK 0 LSB, 404 fallback, WebCodecs ImageDecoder 0 readPixels, L4 C2D 0 LSB, ID43=2003px, 0px shadow bleed, GL2 4-Pass <=14/16 samplers, L4 0 B reclamation, L3_to_L4 108f, E2 state gates, and self-benchmark schema audit"),
        ("qa/m6b_benchmark_results.json", "meta/m6b_benchmark_results.json", "Step 2 controlled same-machine 4-stage L3 Cold/Warm Suite A/B ablation, L4 60f Cold/Warm cost, and L3_to_L4 108f & L0 references"),
        ("qa/boards/m6b_board1_l3_to_l4_and_occlusion.png", "qa_boards/m6b_board1_l3_to_l4_and_occlusion.png", "Offline visual board 1: 4-camera showcase (Lookback/Work/Shelter/L4), L4 f003/f020/f038 C2D vs Ref & GL2 16x diff, ID43 pillar 2003px zoom, f056 bench crate crop, and reclamation/D3D11 audit"),
        ("qa/boards/m6b_board2_e7_pack_speedup_and_l4_cost.png", "qa_boards/m6b_board2_e7_pack_speedup_and_l4_cost.png", "Offline visual board 2: 4-stage L3 Cold/Warm speedup bar chart & full table, f090-f103 cut-zone commit comparison, L4 60f & L3_to_L4 108f cost, and RTX 3050 hardware baseline reference"),
        ("qa/browser_screenshots/m6b_l3_packed_work_f136_c2d.png", "qa_screenshots/m6b_l3_packed_work_f136_c2d.png", "Offline browser screenshot: Cam_E0_Work f136 L3 packed with doorway pill to L4, ImgDec(0rPx), L4=0.0K (Canvas2D D+, 1280x720)"),
        ("qa/browser_screenshots/m6b_l4_warehouse_f003_c2d.png", "qa_screenshots/m6b_l4_warehouse_f003_c2d.png", "Offline browser screenshot: Cam_L4_Warehouse f003 crossing threshold behind foreground pillar ID=43 (2003 px occlusion, Canvas2D D+, 1280x720)"),
        ("qa/browser_screenshots/m6b_l4_warehouse_f038_c2d.png", "qa_screenshots/m6b_l4_warehouse_f038_c2d.png", "Offline browser screenshot: Cam_L4_Warehouse f038 crate placement on bench ID=45 with warehouseStoredCount=1 locked (Canvas2D D+, 1280x720)"),
        ("qa/browser_screenshots/m6b_l4_warehouse_f038_gl2.png", "qa_screenshots/m6b_l4_warehouse_f038_gl2.png", "Offline browser screenshot: Cam_L4_Warehouse f038 rendered via WebGL2 Pass 3 (6/16 samplers, D3D11 safe, 1280x720)"),
        ("qa/browser_screenshots/m6b_c01_l4_blocked.png", "qa_screenshots/m6b_c01_l4_blocked.png", "Offline browser screenshot: C01_river_locked_s0 zero-flash zero-prefetch state gate under ?cam=Cam_L4_Warehouse (1280x720)"),
        ("replay/index.html", "replay/index.html", "Unified M6b 4-camera review UI (Lookback/Work/Shelter/L4), doorway button, L3_to_L4 108f route, L4 release button, <=14/16 sampler badge, and upgraded L3_packed/L4_60f real-device benchmark export"),
        ("replay/m6b_config.js", "replay/m6b_config.js", "Locked M6b config extending M5c with E7 M3PK pack defaults, Cam_L4_Warehouse static/60f specs, and L3_to_L4 108f route"),
        ("replay/m6b_pack_e7_index.js", "replay/m6b_pack_e7_index.js", "Auto-generated E7 M3PK v1 chunk index mapping all 360 Role 2 PNGs to 8 .m3pack files"),
        ("replay/m6b_engine.js", "replay/m6b_engine.js", "Unified 4-camera Canvas2D D+ (WebCodecs ImageDecoder 0 readPixels + single-atlas fallback) & 4-Pass WebGL2 (3/6/14/6 <= 16 samplers) engine with E7 M3PK, zero-copy on-demand L4 mount & 0 B releaseL4Cache()"),
        ("scripts/step0_pack_e7_m3pk.py", "scripts/step0_pack_e7_m3pk.py", "Reproducible Step 0 offline E7 M3PK v1 packer generating packs_e7/ (8 chunks, byte-identical 0 LSB)"),
        ("scripts/step1_verify_m6b_parity_and_gates.py", "scripts/step1_verify_m6b_parity_and_gates.py", "Reproducible Step 1 26-gate parity, L4 occlusion/shadow/reclamation, D3D11 <=14/16 sampler, and Board 1 verifier"),
        ("scripts/step2_benchmark_m6b_speedup_and_l4.py", "scripts/step2_benchmark_m6b_speedup_and_l4.py", "Reproducible Step 2 phased 4-stage L3 Cold/Warm speedup ablation, L4 60f cost, and Board 2 renderer"),
        ("scripts/step3_freeze_m6b_handoff.py", "scripts/step3_freeze_m6b_handoff.py", "Reproducible Step 3 handoff freeze manifest generator and isolated clean-directory open verifier"),
    ]
    for pk in E7_PACK_IDS:
        copy_plan.append((
            f"packs_e7/{pk}",
            f"packs_e7/{pk}",
            f"Lossless E7 Role 2 M3PK v1 chunk ({pk}, 45 PNG entries, 0 LSB exact vs loose E7 PNGs)",
        ))

    def rewrite_handoff_doc_links(text: str) -> str:
        replacements = [
            ("(scripts/", "(../scripts/"),
            ("(qa/boards/", "(../qa_boards/"),
            ("(qa/browser_screenshots/", "(../qa_screenshots/"),
            ("(qa/m6b_", "(../meta/m6b_"),
            ("(replay/", "(../replay/"),
            ("(packs_e7/", "(../packs_e7/"),
            ("(exchange/harbor_m6b_v1/freeze.json)", "(../freeze.json)"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    file_entries = []
    total_bytes = 0
    for src_rel, dst_rel, purpose in copy_plan:
        src = m6b_root / src_rel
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
    for doc_path in (m6b_root / "REPORT.md", m6b_root / "HANDOFF.md", m6b_root / "README.md"):
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "exchange/harbor_m6b_v1/freeze.json", f"Broken top-level link in {doc_path.name}: {target}"

    for doc_name in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
        doc_path = handoff_dir / doc_name
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "../freeze.json", f"Broken handoff link in {doc_name}: {target}"

    freeze_data = {
        "schema": "starfire.m6b.handoff_freeze.v1",
        "package_name": "harbor_m6b_v1",
        "branch": "exp/harbor-m6b",
        "parent_commit": UPSTREAM_LOCKED["m5c_living_harbor"]["commit"],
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
                "qa_boards/m6b_board1_l3_to_l4_and_occlusion.png",
                "qa_boards/m6b_board2_e7_pack_speedup_and_l4_cost.png",
                "qa_screenshots/m6b_l3_packed_work_f136_c2d.png",
                "qa_screenshots/m6b_l4_warehouse_f003_c2d.png",
                "qa_screenshots/m6b_l4_warehouse_f038_c2d.png",
                "qa_screenshots/m6b_l4_warehouse_f038_gl2.png",
                "qa_screenshots/m6b_c01_l4_blocked.png",
                "meta/m6b_pack_e7_manifest.json",
                "meta/m6b_parity_and_gates.json",
                "meta/m6b_benchmark_results.json",
            ],
            "interactive_replay_requires_upstream_recovery": "exp_harbor_m6b/replay/index.html",
            "local_http_launch_cmd": "python3 -m http.server 8000",
            "local_http_url": "http://127.0.0.1:8000/exp_harbor_m6b/replay/index.html",
        },
        "upstream_dependency_recovery": {
            "in_tree_present_on_branch": [
                "exp_harbor_m3/layers/runtime/",
                "exp_harbor_m3b/packs_c/",
                "exp_harbor_m3b/replay/state_gate_e2.js",
                "exp_harbor_m3b/replay/m3b_asset_index.js",
                "exp_harbor_m3b/replay/m3b_pack_c_index.js",
                "exp_harbor_m5b/",
                "exp_harbor_m5c/",
                "exp_harbor_m6b/packs_e7/",
            ],
            "m5_metadata_note": "M5 cut schedule and world frame table are baked into exp_harbor_m6b/replay/m6b_config.js; no runtime M5 directory checkout is needed.",
            "e7_note": "Normal L3 playback reads exp_harbor_m6b/packs_e7/ directly (zero loose E7 requests). Recovering exp_harbor_e7/ is only required for 404 loose-PNG fallback verification or re-running scripts/step0_pack_e7_m3pk.py.",
            "external_sibling_git_archive_commands": GIT_ARCHIVE_RECOVERY_CMDS,
        },
        "conventions": {
            "resolution": [1344, 756],
            "fps": 24,
            "outdoor_world_frame_range": [60, 161],
            "outdoor_frame_count": 102,
            "outdoor_duration_sec": 4.25,
            "l4_warehouse_frame_range": [0, 59],
            "l4_warehouse_frame_count": 60,
            "l4_warehouse_duration_sec": 2.50,
            "l3_to_l4_continuous_route": {"total_frames": 108, "duration_sec": 4.50, "outdoor_work_segment": [114, 161], "indoor_l4_segment": [0, 59]},
            "coordinate_origin": "top-left (0, 0), +x right, +y down; Blender Z-up right-handed world meters",
            "color_space": "sRGB 8-bit plates/output; Linear Non-sRGB W3b/W4 masks & RG16+ID depth; all blending in Linear Rec.709 with single final sRGB encode",
            "depth_encoding_outdoor": "RG16+ID step=0.003 m, zTol=0.008 m, tieBreak=0.0001 m",
            "depth_encoding_l4": "RG16+ID step=0.003 m, depth_eps=0.015 m, 1-pass 3x3 min AA fringe fill where actor_id==0; valid floor/bench shadow receivers ID in {21, 41, 45}",
            "actor_depth_priority": {"crate": 0, "worker": 1, "role2": 1.5, "ship": 2},
            "e7_pack_format": "M3PK v1 lossless container (8 chunks x 45 entries = 360 PNGs, 1,338,840 B total, 0 LSB vs loose E7 PNGs)",
            "canvas2d_decode_path": "Primary: native WebCodecs ImageDecoder async raw-pixel lookahead (0 readerGl.readPixels, 0 LSB); Automatic non-WebCodecs fallback: pre-allocated 1408x1024 single-atlas texSubImage2D + 1 readPixels/frame",
            "webgl2_d3d11_sampler_budget": {"pass0_packMasks": 3, "pass1_staticWeather": 6, "pass2_dynamicComposite": 14, "pass3_l4Warehouse": 6, "max_per_pass": 14, "d3d11_hard_limit": 16},
            "default_cut": "B_tail_work",
            "shelter_valid_frames": [111, 161],
            "l4_store_event": "Independent warehouseStoredCount single-fire at L4 f038 (reverse stays 1, replay resets 0, simDispatch=0)",
            "weathering_clocks": "dry_time_min in [0, 90] shared across W3b+W4; W4 age/maintenance in [0, 1] orthogonal; never reset on camera switch (including entering/leaving Cam_L4_Warehouse), pause, or scrub",
        },
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "files": file_entries,
    }
    freeze_path = handoff_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    print(f"[3/5] Frozen {len(file_entries)} files ({total_bytes:,} B), freeze.json SHA-256 = {freeze_sha}")
    print("[4/5] Running isolated clean-directory open check via 8 git-archive commands...")
    clean_receipt = run_clean_open_check(repo_root, handoff_dir)
    clean_receipt["freeze_json_sha256"] = freeze_sha
    clean_receipt["elapsed_sec"] = round(time.time() - t0, 2)
    (m6b_root / "qa" / "m6b_clean_open_check.json").write_text(json.dumps(clean_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[5/5] Final host-path & zero-copy re-verification...")
    check_no_host_paths(m6b_root)
    assert_no_upstream_asset_copies(m6b_root)
    print(json.dumps({
        "freeze_json_sha256": freeze_sha,
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "clean_open_all_pass": clean_receipt["all_pass"],
    }, indent=2))


if __name__ == "__main__":
    main()
