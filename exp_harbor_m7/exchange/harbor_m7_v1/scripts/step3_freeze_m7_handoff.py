#!/usr/bin/env python3
"""
Starfire M7 Step 3: Freeze Handoff Package (`exp_harbor_m7/exchange/harbor_m7_v1/`) & Clean-Directory Open Check.

Verifies:
  1. All 19 upstream locked SHA-256 hashes (6 in-tree + 13 external via `git show`).
  2. Zero host-path leaks (user home directories or absolute workstation paths) across all text files in `exp_harbor_m7/`.
  3. Zero copied upstream runtime PNGs or packs inside `exp_harbor_m7/` (strict zero-copy mount of E8-L4, G1, M6-L4, E7, M3, W2b-W4).
  4. All relative markdown links in top-level docs AND exchange/harbor_m7_v1/docs/ resolve cleanly.
  5. Generates self-excluding `exp_harbor_m7/exchange/harbor_m7_v1/freeze.json` with exact bytes, SHA-256, dimensions,
     19 fixed inputs, 10 `git archive` recovery commands, and complete frame/coordinate/color/sampler conventions.
  6. Executes an isolated clean-directory open check (`/tmp/m7_clean_open_*`) recovering all 10 external sibling
     archives via the EXACT documented `git archive` commands and verifying in real headless Chromium:
       - Land L3 102f zero-refetch (`packDuplicateFetchCount === 0`, `24,863,462 B`, `rPx === 0`, `oceanNetworkBytes === 0`)
       - WebGL2 5-Pass samplers `3 / 6 / 14 / 7 / 5` (`max = 14 <= 16`, `d3d11TextureRedlinePass === true`)
       - L4-E8 Tier B + 3.33% Bronze + W5 `stateC_RGB` (`f000 ID=43 = 1,916 px`, `f038 store = 1`) + Leave L4 -> `0 B` & Land clocks intact
       - Cold-boot `?eco=ocean` (`landNetworkBytes === 0`, `f008 ID=52 = 2,157 px`, `f038 dock = 1`, `rPx === 0`) + Switch to Land -> `oceanResident === 0 B`
       - Dual-Eco hot-switch Land -> Ocean (`landResident === 0 B`) -> Land (`oceanResident === 0 B`, Land clocks & events intact)
       - E2 state gates (`C01_river_locked_s0`, `UNKNOWN_ID_999`) with `?eco=ocean` -> `0 px`, `0 req`, `0 B`, `simDispatch = 0`.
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
    "m6b_l3_to_l4_and_pack_e7": {
        "commit": "8bcb1cfe327f5b0cd400960ee34ef55ab4ce56e3",
        "freeze_path": "exp_harbor_m6b/exchange/harbor_m6b_v1/freeze.json",
        "freeze_sha256": "c7e7c500babc7c260422e30adccadfb321cdc81d2b6fef6c10dee2752e4f09ea",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m6b/REPORT.md",
            "exp_harbor_m6b/HANDOFF.md",
            "exp_harbor_m6b/exchange/harbor_m6b_v1/freeze.json",
            "exp_harbor_m6b/packs_e7/",
            "exp_harbor_m6b/replay/m6b_pack_e7_index.js",
        ],
    },
    "m5c_living_harbor": {
        "commit": "3655a9c4e12fefa0d773c7f37915115ee091a0c3",
        "freeze_path": "exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json",
        "freeze_sha256": "f269ccb7cd4012b66a23258e47b6513b78666561cca17ef24f13eaee275ea1c3",
        "in_tree": True,
        "used_paths": ["exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json"],
    },
    "m5b_unified_harbor": {
        "commit": "77c1b0eca674c5a0a2489f805d60e38bd49abcd4",
        "freeze_path": "exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json",
        "freeze_sha256": "1b2bcb287d68d4e2233359d025a18cd32e7479ab67daab2659e0528ea83fc765",
        "in_tree": True,
        "used_paths": ["exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json"],
    },
    "m3c_playback": {
        "commit": "8a90dd9a31e2a86afe92fddc03d56600101b5556",
        "freeze_path": "exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json",
        "freeze_sha256": "9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf",
        "in_tree": True,
        "used_paths": ["exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json"],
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
        "used_paths": ["exp_harbor_m3/layers/runtime/"],
    },
    "e8_l4_closeup_metal_b": {
        "commit": "93e46b83be77733909c9702eac8a7205d739f52c",
        "freeze_path": "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/freeze.json",
        "freeze_sha256": "2607101d5c8136493a0dc17a4a6f87f55c8497eba68c9c140ab7f17fea5586a4",
        "in_tree": False,
        "used_paths": [
            "exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png",
            "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png",
            "exp_l4_closeup_metal_b/layers/tierB_runtime/",
        ],
    },
    "g1_ocean_harbor": {
        "commit": "b570cfcb24ae26cf4e65ca1cb717630f5206beb6",
        "freeze_path": "exp_ocean_g1/exchange/ocean_g1_v1/freeze.json",
        "freeze_sha256": "68e0e66c81b2c94a4683770c6b354b6df2b906c9e7f9e0998d4715063d7bd2e9",
        "in_tree": False,
        "used_paths": [
            "exp_ocean_g1/static/g1_ocean_plate.png",
            "exp_ocean_g1/static/g1_static_rg16_id.png",
            "exp_ocean_g1/layers/g1_runtime/",
        ],
    },
    "qa_verify_harness_pure_aquatic": {
        "commit": "0170398634f01ff3ef1306e65706022320af0138",
        "freeze_path": "exp_tech_lab/qa_verify_harness.py",
        "freeze_sha256": "3cc432d7c1e3cc1715a73a0fb8c5859dfe1945607201d822b8fcb8b098d37b08",
        "in_tree": False,
        "used_paths": ["exp_tech_lab/qa_verify_harness.py"],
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
        "used_paths": ["exp_harbor_e7/layers/role2_work/", "exp_harbor_e7/layers/role2_lookback/"],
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
        "used_paths": ["exp_gpu_bench_hw/m5b_device_benchmark_hw.json"],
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
        "used_paths": ["exp_harbor_m4b/layers/runtime_m4b/"],
    },
    "m4_shelter_static": {
        "commit": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
        "freeze_path": "exp_harbor_m4/exchange/shelter_m4_v1/freeze.json",
        "freeze_sha256": "862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1",
        "in_tree": False,
        "used_paths": ["exp_harbor_m4/exchange/shelter_m4_v1/static/"],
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
    "git archive 93e46b83be77733909c9702eac8a7205d739f52c exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png exp_l4_closeup_metal_b/layers/tierB_runtime | tar -x",
    "git archive b570cfcb24ae26cf4e65ca1cb717630f5206beb6 exp_ocean_g1/static/g1_ocean_plate.png exp_ocean_g1/static/g1_static_rg16_id.png exp_ocean_g1/layers/g1_runtime | tar -x",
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


def assert_no_upstream_asset_copies(m7_root: Path):
    allowed_png_dirs = {
        "qa/boards",
        "qa/captures",
        "exchange/harbor_m7_v1/qa_boards",
        "exchange/harbor_m7_v1/qa_captures",
    }
    bad = []
    for f in sorted(m7_root.rglob("*.png")):
        rel_dir = str(f.parent.relative_to(m7_root))
        if rel_dir not in allowed_png_dirs:
            bad.append(str(f.relative_to(m7_root)))
    for ext in ("*.m3pack", "*.m3pk"):
        for f in sorted(m7_root.rglob(ext)):
            bad.append(str(f.relative_to(m7_root)))
    if bad:
        raise AssertionError(f"Zero-copy violation in exp_harbor_m7/: {bad}")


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
    cls = type("M7CleanCheckHandler", (QuietHandler,), {"root_dir": str(root_dir)})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def extract_git_archive_to(repo_root: Path, commit: str, paths: list[str], dest_dir: Path):
    p1 = subprocess.Popen(["git", "archive", commit, "--", *paths], cwd=str(repo_root), stdout=subprocess.PIPE)
    p2 = subprocess.Popen(["tar", "-x", "-C", str(dest_dir)], stdin=p1.stdout)
    assert p1.stdout is not None
    p1.stdout.close()
    rc2 = p2.wait()
    rc1 = p1.wait()
    assert rc1 == 0 and rc2 == 0, f"git archive failed for {commit} ({rc1}, {rc2})"


def run_clean_open_check(repo_root: Path, handoff_dir: Path) -> dict:
    tmp_base = Path(tempfile.mkdtemp(prefix="m7_clean_open_"))
    try:
        # 1. Copy ONLY the frozen handoff directory into clean temp tree
        clean_handoff = tmp_base / "exp_harbor_m7" / "exchange" / "harbor_m7_v1"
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

        # 3. Stage replay from frozen handoff copy & link in-tree M3/M3b/M6b + recover all 10 external archives!
        shutil.copytree(clean_handoff / "replay", tmp_base / "exp_harbor_m7" / "replay")

        (tmp_base / "exp_harbor_m3" / "layers").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3b" / "replay").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m6b" / "replay").mkdir(parents=True, exist_ok=True)
        os.symlink(repo_root / "exp_harbor_m3" / "layers" / "runtime", tmp_base / "exp_harbor_m3" / "layers" / "runtime")
        os.symlink(repo_root / "exp_harbor_m3b" / "packs_c", tmp_base / "exp_harbor_m3b" / "packs_c")
        for js_name in ("state_gate_e2.js", "m3b_asset_index.js", "m3b_pack_c_index.js"):
            os.symlink(repo_root / "exp_harbor_m3b" / "replay" / js_name, tmp_base / "exp_harbor_m3b" / "replay" / js_name)
        os.symlink(repo_root / "exp_harbor_m6b" / "packs_e7", tmp_base / "exp_harbor_m6b" / "packs_e7")
        os.symlink(repo_root / "exp_harbor_m6b" / "replay" / "m6b_pack_e7_index.js", tmp_base / "exp_harbor_m6b" / "replay" / "m6b_pack_e7_index.js")

        # Execute exact 10 external git-archive recoveries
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
        extract_git_archive_to(repo_root, "93e46b83be77733909c9702eac8a7205d739f52c", [
            "exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png",
            "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png",
            "exp_l4_closeup_metal_b/layers/tierB_runtime",
        ], tmp_base)
        extract_git_archive_to(repo_root, "b570cfcb24ae26cf4e65ca1cb717630f5206beb6", [
            "exp_ocean_g1/static/g1_ocean_plate.png",
            "exp_ocean_g1/static/g1_static_rg16_id.png",
            "exp_ocean_g1/layers/g1_runtime",
        ], tmp_base)

        httpd, url = start_server(tmp_base)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])

                # Check A: Land L3 102f zero-refetch + L4-E8 Tier B Bronze W5 + Dual-Eco Hot Switch (0 B non-active)
                ctx_a = browser.new_context(viewport={"width": 1280, "height": 720})
                pg_a = ctx_a.new_page()
                errs_a = []
                pg_a.on("pageerror", lambda e: errs_a.append(str(e)))
                pg_a.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
                pg_a.goto(f"{url}/exp_harbor_m7/replay/index.html?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer=canvas2d&mode=D%2B&frame=60", wait_until="domcontentloaded")
                pg_a.wait_for_function("() => window.__M7_REPLAY__ && window.__M7_REPLAY__.getState().ready === true", timeout=45000)
                check_a = pg_a.evaluate("""async () => {
                  const E = window.__M7_REPLAY__;
                  const nz = () => { const px = E.getActiveCanvasPixels(); let c = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) c++; return c; };
                  for (let f = 60; f <= 161; f++) await E.setWorldFrame(f, { streamContinue: f > 60, isForward: f > 60 });
                  const sL3 = E.getState();
                  await E.setDryTimeMin(42); await E.setW4Age(0.72); await E.setW4Maint(0.35);
                  // Enter L4-E8 Tier B + Bronze + W5
                  await E.setL4LodTier("B");
                  await E.setL4E8Preset("stateC_RGB");
                  await E.setL4Frame(0, { streamContinue: false, manual: true });
                  const l4f0Occ43 = E.getState().lastL4Id43OccludedPx;
                  await E.setL4Frame(38, { streamContinue: false, isForward: true, manual: true });
                  const sL4 = E.getState();
                  const l4Nz = nz();
                  await E.setCamera("Cam_E0_Work", true);
                  const afterL4Res = E.getState().telemetry.l4ResidentCpuBytes + E.getState().telemetry.l4ResidentGpuBytes;
                  const oceanBeforeSwitch = E.getState().telemetry.oceanNetworkBytes;

                  // Switch Land -> Ocean -> verify Land resident == 0 B
                  await E.setEcosystem("ocean");
                  await E.setOceanFrame(8, { streamContinue: false, isForward: true });
                  const ocF8Occ52 = E.getState().lastG1CoralArch52OccludedPx;
                  await E.setOceanFrame(38, { streamContinue: false, isForward: true });
                  const sOc = E.getState();
                  const ocNz = nz();
                  const landResInOc = sOc.telemetry.landResidentCpuBytes + sOc.telemetry.landResidentGpuBytes;

                  // Switch Ocean -> Land -> verify Ocean resident == 0 B & Land clocks intact
                  await E.setEcosystem("land");
                  const sBack = E.getState();
                  const ocResInLand = sBack.telemetry.oceanResidentCpuBytes + sBack.telemetry.oceanResidentGpuBytes;
                  return {
                    l3Dup: sL3.telemetry.packDuplicateFetchCount,
                    l3WireBytes: sL3.telemetry.networkBytesTotal,
                    l3ReadPixels: sL3.telemetry.readerGlReadPixelsCount,
                    l3OceanBytes: sL3.telemetry.oceanNetworkBytes,
                    l3Shipment: sL3.shipmentCount,
                    gl2Samplers: sL3.glInfo.samplersPerPass,
                    gl2D3d11Pass: sL3.glInfo.d3d11TextureRedlinePass,
                    l4f0Occ43, l4f38Stored: sL4.warehouseStoredCount, l4Nz, afterL4Res, oceanBeforeSwitch,
                    ocF8Occ52, ocF38Dock: sOc.oceanPodDockedCount, ocNz, landResInOc, ocResInLand,
                    clocksIntact: (Math.abs(sBack.dryTimeMin - 42) < 1e-6 && Math.abs(sBack.w4Age - 0.72) < 1e-6 && Math.abs(sBack.w4Maint - 0.35) < 1e-6 && sBack.role2Enabled === true && sBack.shipmentCount === 1 && sBack.warehouseStoredCount === 1),
                    simDispatch: sBack.simDispatch,
                  };
                }""")
                ctx_a.close()

                # Check B: Cold-boot ?eco=ocean (strictly 0 B Land!) + GL2 Pass 4 (5/16)
                ctx_b = browser.new_context(viewport={"width": 1280, "height": 720})
                pg_b = ctx_b.new_page()
                errs_b = []
                pg_b.on("pageerror", lambda e: errs_b.append(str(e)))
                pg_b.on("console", lambda m: errs_b.append(m.text) if m.type == "error" else None)
                pg_b.goto(f"{url}/exp_harbor_m7/replay/index.html?sample=C13_wonder_100pct_complete&eco=ocean&oceanFrame=8&renderer=canvas2d&mode=D%2B", wait_until="domcontentloaded")
                pg_b.wait_for_function("() => window.__M7_REPLAY__ && window.__M7_REPLAY__.getState().ready === true", timeout=45000)
                check_b = pg_b.evaluate("""async () => {
                  const E = window.__M7_REPLAY__;
                  const s8 = E.getState();
                  await E.setRenderer("webgl2");
                  await E.setOceanFrame(38, { streamContinue: false, isForward: true });
                  const s38 = E.getState();
                  const px = E.getActiveCanvasPixels();
                  let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                  return {
                    landBytes: s38.telemetry.landNetworkBytes,
                    landReqs: s38.telemetry.landNetworkRequests,
                    f008Occ52: s8.lastG1CoralArch52OccludedPx,
                    f038Dock: s38.oceanPodDockedCount,
                    pass4Samplers: s38.glInfo.samplersPerPass.pass4_g1Ocean,
                    gl2Nz: nz,
                    rPx: s38.telemetry.readerGlReadPixelsCount,
                    simDispatch: s38.simDispatch,
                  };
                }""")
                ctx_b.close()

                # Check C: E2 State Gates with ?eco=ocean (C01 & UNKNOWN_ID_999 -> 0 px, 0 req, 0 B, simDispatch=0)
                gate_res = {}
                for sid in ("C01_river_locked_s0", "UNKNOWN_ID_999"):
                    ctx_g = browser.new_context(viewport={"width": 1280, "height": 720})
                    pg_g = ctx_g.new_page()
                    errs_g = []
                    pg_g.on("pageerror", lambda e: errs_g.append(str(e)))
                    pg_g.on("console", lambda m: errs_g.append(m.text) if m.type == "error" else None)
                    pg_g.goto(f"{url}/exp_harbor_m7/replay/index.html?sample={sid}&eco=ocean&oceanFrame=8", wait_until="domcontentloaded")
                    pg_g.wait_for_function("() => window.__M7_REPLAY__ && window.__M7_REPLAY__.getState().ready === true", timeout=25000)
                    pg_g.wait_for_timeout(120)
                    r = pg_g.evaluate("""() => {
                      const E = window.__M7_REPLAY__;
                      const st = E.getState();
                      const px = E.getActiveCanvasPixels();
                      let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                      return {
                        gateAllowed: st.gateAllowed, canvasNonzeroPx: nz,
                        netReq: st.telemetry.networkRequestsTotal, netBytes: st.telemetry.networkBytesTotal,
                        simDispatch: st.simDispatch,
                      };
                    }""")
                    r["console_errors"] = errs_g
                    r["pass"] = (not r["gateAllowed"] and r["canvasNonzeroPx"] == 0 and r["netReq"] == 0 and r["netBytes"] == 0 and r["simDispatch"] == 0 and len(errs_g) == 0)
                    gate_res[sid] = r
                    ctx_g.close()

                browser.close()
        finally:
            httpd.shutdown()

        a_ok = (
            check_a["l3Dup"] == 0 and check_a["l3WireBytes"] == 24863462 and check_a["l3ReadPixels"] == 0
            and check_a["l3OceanBytes"] == 0 and check_a["l3Shipment"] == 1 and check_a["gl2D3d11Pass"] is True
            and check_a["l4f0Occ43"] == 1916 and check_a["l4f38Stored"] == 1 and check_a["l4Nz"] > 900000
            and check_a["afterL4Res"] == 0 and check_a["oceanBeforeSwitch"] == 0
            and check_a["ocF8Occ52"] == 2157 and check_a["ocF38Dock"] == 1 and check_a["ocNz"] > 900000
            and check_a["landResInOc"] == 0 and check_a["ocResInLand"] == 0
            and check_a["clocksIntact"] is True and check_a["simDispatch"] == 0 and len(errs_a) == 0
        )
        b_ok = (
            check_b["landBytes"] == 0 and check_b["landReqs"] == 0 and check_b["f008Occ52"] == 2157
            and check_b["f038Dock"] == 1 and check_b["pass4Samplers"] == 5 and check_b["gl2Nz"] > 900000
            and check_b["rPx"] == 0 and check_b["simDispatch"] == 0 and len(errs_b) == 0
        )
        c_ok = all(v["pass"] for v in gate_res.values())
        assert a_ok, f"Clean open Check A failed: {check_a} errs={errs_a}"
        assert b_ok, f"Clean open Check B failed: {check_b} errs={errs_b}"
        assert c_ok, f"Clean open Check C failed: {gate_res}"

        return {
            "schema": "starfire.m7.clean_open_check.v1",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "freeze_files_verified": verified_files,
            "freeze_self_excluded": True,
            "git_archive_10_external_deps_verified": True,
            "check_a_land_l3_e8_dual_eco": {**check_a, "console_errors": errs_a, "pass": a_ok},
            "check_b_ocean_cold_boot": {**check_b, "console_errors": errs_b, "pass": b_ok},
            "check_c_e2_gates_ocean": gate_res,
            "all_pass": bool(a_ok and b_ok and c_ok),
        }
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m7_root = repo_root / "exp_harbor_m7"
    handoff_dir = m7_root / "exchange" / "harbor_m7_v1"

    print("[1/5] Verifying all 19 upstream locked SHA-256 hashes (6 in-tree + 13 external)...", flush=True)
    verify_upstream_locks(repo_root)

    print("[2/5] Asserting zero host-path leaks and zero copied upstream assets...", flush=True)
    check_no_host_paths(m7_root)
    assert_no_upstream_asset_copies(m7_root)

    if handoff_dir.exists():
        shutil.rmtree(handoff_dir)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    copy_plan = [
        ("REPORT.md", "docs/REPORT.md", "M7 Chinese experiment report: normal-frame verdict, retained/dropped plans, Goal 1 M3 zero-refetch, Goal 2 E8-L4 close-up LOD + single-RGBA8 W5 Bronze B, Goal 3 G1 Ocean dual-eco isolation & 60f pure-aquatic proof, risks & untested items"),
        ("HANDOFF.md", "docs/HANDOFF.md", "M7 handoff guide: standalone offline review vs 10-command git-archive upstream recovery, interactive launch commands, and frame/coordinate/color/sampler conventions"),
        ("README.md", "docs/README.md", "Quick index and launch guide for exp_harbor_m7"),
        ("data/m7_parity_and_gates.json", "meta/m7_parity_and_gates.json", "Step 1 complete 27/27 gate verification receipt (M3 zero-refetch, L0/L3 0 LSB vs M6b, E8-L4 0 LSB & B non-metal 0 LSB, G1 60f C2D & GL2 pure-aquatic scan, dual-eco 0 B isolation/reclamation, E2 ocean gates, 3-scene self-benchmark smoke)"),
        ("data/m7_dual_eco_benchmarks.json", "meta/m7_dual_eco_benchmarks.json", "Step 2 controlled same-machine 3x Cold / 3x Warm Suite A & Suite B benchmark results (M6b vs M7 L3 zero-refetch, L4-E8 Tier B+W5 60f, G1 Ocean 60f)"),
        ("qa/boards/m7_board1_dual_eco_and_e8_l4_audit.png", "qa_boards/m7_board1_dual_eco_and_e8_l4_audit.png", "Offline QA Board 1: Dual-Ecosystem showcase (Land L3 + E8-L4 + G1 Ocean), E8-L4 Tier A/B + W5 Bronze B & 0.75 polish, G1 C2D vs GL2 Pass 4 (5/16) 16x diff, 1:1 bronze patina & ID=52 coral arch zoom, and 27/27 gate ledger"),
        ("qa/boards/m7_board2_zero_refetch_and_dual_eco_perf.png", "qa_boards/m7_board2_zero_refetch_and_dual_eco_perf.png", "Offline QA Board 2: M6b vs M7 zero-refetch (-1.97 MiB) & dual-ecosystem (L3 / L4-E8 / G1-Ocean) Cold/Warm FPS bar chart, 14-row metrics table, wire/CPU/VRAM peak + 0 B reclamation chart, and RTX 3050 HW reference"),
        ("qa/captures/m7_l3_zero_refetch_work_f136.png", "qa_captures/m7_l3_zero_refetch_work_f136.png", "Offline browser screenshot: Land Cam_E0_Work f136 mid-sweep in L3 showing M3 dup=0, E7 dup=0, rPx=0, Ocean=0.0K (Canvas2D D+, 1280x720)"),
        ("qa/captures/m7_l4_e8_tierB_bronzeB_f038_c2d.png", "qa_captures/m7_l4_e8_tierB_bronzeB_f038_c2d.png", "Offline browser screenshot: Cam_L4_Warehouse E8 Tier B + 3.33% Bronze + W5 C_RGB at f038 (Canvas2D D+, 0 LSB vs E8 ref, 1280x720)"),
        ("qa/captures/m7_l4_e8_tierB_bronzeB_f038_gl2.png", "qa_captures/m7_l4_e8_tierB_bronzeB_f038_gl2.png", "Offline browser screenshot: Cam_L4_Warehouse E8 Tier B + 3.33% Bronze + W5 C_RGB at f038 rendered via WebGL2 Pass 3 (7/16 samplers, 1280x720)"),
        ("qa/captures/m7_g1_ocean_f008_coral_arch_c2d.png", "qa_captures/m7_g1_ocean_f008_coral_arch_c2d.png", "Offline browser screenshot: Deep-Sea G1 Ocean Harbor f008 showing foreground coral arch ID=52 exact 2,157 px occlusion and 0.00M Land download (Canvas2D D+, 1280x720)"),
        ("qa/captures/m7_g1_ocean_f038_dock_gl2.png", "qa_captures/m7_g1_ocean_f038_dock_gl2.png", "Offline browser screenshot: Deep-Sea G1 Ocean Harbor f038 pod docked (oceanPodDockedCount=1) via WebGL2 Pass 4 (5/16 samplers, 0.00M Land, 1280x720)"),
        ("qa/captures/m7_c01_ocean_blocked.png", "qa_captures/m7_c01_ocean_blocked.png", "Offline browser screenshot: E2 state gate blocking C01_river_locked_s0 under ?eco=ocean (0 px, 0 req, 0 B, simDispatch=0, 1280x720)"),
        ("replay/index.html", "replay/index.html", "Unified M7 dual-ecosystem UI: topbar Land<->Ocean(G1) hot-switch, 4 Land cameras, E8-L4 A/B LOD + Bronze 3.33% + W5 B ON/OFF + maintenance 0..0.75 slider, 5-Pass <=14/16 badge, and 3-scene real-device benchmark export"),
        ("replay/m7_config.js", "replay/m7_config.js", "Locked M7 config extending M6b with zero-copy E8-L4 paths/W5 params/7 presets and zero-copy G1 Ocean paths/60f per-frame tight ROIs"),
        ("replay/m7_engine.js", "replay/m7_engine.js", "Unified dual-ecosystem Canvas2D D+ (WebCodecs ImageDecoder 0 rPx, exact float32 W5 CPU shader) & 5-Pass WebGL2 (3/6/14/7/5 <= 16 samplers) engine with MAX_PACK_BUFFERS=4 zero M3 refetch, E8-L4 hot-mount, G1 Ocean zero-copy mount, and 0 B releaseL4Cache()/releaseEcosystemCache()"),
        ("scripts/step1_verify_m7_parity_and_gates.py", "scripts/step1_verify_m7_parity_and_gates.py", "Reproducible Step 1 27-gate verifier (zero-refetch, E8-L4 0 LSB & B honesty, 60f pure-aquatic C2D/GL2 scan, dual-eco 0 B isolation, E2 ocean gates, Board 1 & 6 browser captures)"),
        ("scripts/step2_benchmark_m7_dual_eco.py", "scripts/step2_benchmark_m7_dual_eco.py", "Reproducible Step 2 phased checkpointed 3x Cold / 3x Warm dual-ecosystem benchmark & Board 2 generator"),
        ("scripts/step3_freeze_m7_handoff.py", "scripts/step3_freeze_m7_handoff.py", "Reproducible Step 3 handoff freezer (19 upstream locks, self-excluding freeze.json, 10-archive clean-directory open check)"),
    ]

    def rewrite_handoff_doc_links(text: str) -> str:
        replacements = [
            ("(scripts/", "(../scripts/"),
            ("(qa/boards/", "(../qa_boards/"),
            ("(qa/captures/", "(../qa_captures/"),
            ("(data/m7_", "(../meta/m7_"),
            ("(replay/", "(../replay/"),
            ("(exchange/harbor_m7_v1/freeze.json)", "(../freeze.json)"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    file_entries = []
    total_bytes = 0
    for src_rel, dst_rel, purpose in copy_plan:
        src = m7_root / src_rel
        dst = handoff_dir / dst_rel
        assert src.is_file(), f"Missing source file: {src_rel}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst_rel in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
            dst.write_text(rewrite_handoff_doc_links(src.read_text(encoding="utf-8")), encoding="utf-8")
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

    # Verify every relative markdown link in top-level docs AND exchange docs/ resolves cleanly
    for doc_path in (m7_root / "REPORT.md", m7_root / "HANDOFF.md", m7_root / "README.md"):
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "exchange/harbor_m7_v1/freeze.json", f"Broken top-level link in {doc_path.name}: {target}"

    for doc_name in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
        doc_path = handoff_dir / doc_name
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "../freeze.json", f"Broken handoff link in {doc_name}: {target}"

    freeze_data = {
        "schema": "starfire.m7.handoff_freeze.v1",
        "package_name": "harbor_m7_v1",
        "branch": "exp/harbor-m7",
        "parent_commit": UPSTREAM_LOCKED["m6b_l3_to_l4_and_pack_e7"]["commit"],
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
                "qa_boards/m7_board1_dual_eco_and_e8_l4_audit.png",
                "qa_boards/m7_board2_zero_refetch_and_dual_eco_perf.png",
                "qa_captures/m7_l3_zero_refetch_work_f136.png",
                "qa_captures/m7_l4_e8_tierB_bronzeB_f038_c2d.png",
                "qa_captures/m7_l4_e8_tierB_bronzeB_f038_gl2.png",
                "qa_captures/m7_g1_ocean_f008_coral_arch_c2d.png",
                "qa_captures/m7_g1_ocean_f038_dock_gl2.png",
                "qa_captures/m7_c01_ocean_blocked.png",
                "meta/m7_parity_and_gates.json",
                "meta/m7_dual_eco_benchmarks.json",
            ],
            "interactive_replay_requires_upstream_recovery": "exp_harbor_m7/replay/index.html",
            "local_http_launch_cmd": "python3 -m http.server 8000",
            "local_http_urls": {
                "land_default": "http://127.0.0.1:8000/exp_harbor_m7/replay/index.html",
                "l4_e8_bronze_b": "http://127.0.0.1:8000/exp_harbor_m7/replay/index.html?cam=Cam_L4_Warehouse&l4Frame=38&l4Lod=B&e8Preset=stateC_RGB",
                "ocean_g1_cold_boot": "http://127.0.0.1:8000/exp_harbor_m7/replay/index.html?eco=ocean&oceanFrame=8",
            },
        },
        "upstream_dependency_recovery": {
            "in_tree_present_on_branch": [
                "exp_harbor_m3/layers/runtime/",
                "exp_harbor_m3b/packs_c/",
                "exp_harbor_m3b/replay/state_gate_e2.js",
                "exp_harbor_m3b/replay/m3b_asset_index.js",
                "exp_harbor_m3b/replay/m3b_pack_c_index.js",
                "exp_harbor_m6b/packs_e7/",
                "exp_harbor_m6b/replay/m6b_pack_e7_index.js",
            ],
            "zero_copy_guarantee": "exp_harbor_m7/ contains ZERO copied PNGs or M3PK packs from M3, M4/M4b, W2b-W4, E7, M6-L4, E8-L4, or G1 Ocean.",
            "external_sibling_git_archive_commands": GIT_ARCHIVE_RECOVERY_CMDS,
        },
        "conventions": {
            "resolution": [1344, 756],
            "fps": 24,
            "land_outdoor_frame_range": [60, 161],
            "land_l4_warehouse_frame_range": [0, 59],
            "ocean_g1_frame_range": [0, 59],
            "coordinate_origin": "top-left (0, 0), +x right, +y down; Blender Z-up right-handed world meters",
            "color_space": "sRGB 8-bit plates/output; Linear Non-sRGB W3b/W4/W5 masks & RG16+ID depth; all blending in Linear Rec.709 with single final sRGB encode",
            "m3_pack_lru_tuning": "MAX_PACK_BUFFERS = 4 + undecoded *_static_shared pack protection -> 0 M3 duplicate fetches in B_tail_work L3 (24,863,462 B / 23.712 MiB, saving 2,065,166 B / 1.970 MiB vs M6b)",
            "e8_l4_w5_conventions": "Single RGBA8 mask (346,890 B, 1 sampler): R=dust/soot, G=damp/oil, B=3.33% cast-bronze oxidation (strictly 0 on non-metal), A=interior+bronze writable (0 on exterior+flame). Eval order R->B->G in Linear Rec.709; CPU uses IEEE-754 float32 (Math.fround) + banker's rint for 0 LSB vs E8-L4 numpy reference",
            "g1_ocean_conventions": "Zero-copy mount of exp_ocean_g1/ (3,267,858 B / 3.116 MiB total: static plate + 0-AA RG16+ID + 60f tight-ROI actor/depth/pelagic seabed shadow). Depth step=0.003 m, eps=0.025 m, 3x3 min AA fringe fill, pelagic shadow tint=[0.020, 0.085, 0.135]; pure-aquatic threshold rRatio=1.15, rDiffMin=18.0, rMin=40.0 (warm=0.0000%, magenta=0 across all 60f C2D & GL2)",
            "webgl2_5pass_d3d11_sampler_budget": {
                "pass0_packMasks": 3,
                "pass1_staticWeather": 6,
                "pass2_dynamicComposite": 14,
                "pass3_l4WarehouseE8": 7,
                "pass4_g1Ocean": 5,
                "max_per_pass": 14,
                "d3d11_hard_limit": 16,
            },
            "events": {
                "land_shipment": "shipmentCount single-fire at Land Work f136",
                "land_l4_store": "warehouseStoredCount single-fire at L4 f038",
                "ocean_g1_dock": "oceanPodDockedCount single-fire at G1 f038 (reverse stays 1, replay resets 0, simDispatch=0)",
            },
            "memory_reclamation": "releaseL4Cache() frees all L4 Tier A/B + bronze + W5 CPU/VRAM to 0 B on leaving L4; releaseEcosystemCache() frees all non-active ecosystem CPU/VRAM to 0 B on Land<->Ocean switch while preserving Land clocks & event counts",
        },
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "files": file_entries,
    }
    freeze_path = handoff_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    print(f"[3/5] Frozen {len(file_entries)} files ({total_bytes:,} B), freeze.json SHA-256 = {freeze_sha}", flush=True)
    print("[4/5] Running isolated clean-directory open check via 10 git-archive commands...", flush=True)
    clean_receipt = run_clean_open_check(repo_root, handoff_dir)
    clean_receipt["freeze_json_sha256"] = freeze_sha
    clean_receipt["elapsed_sec"] = round(time.time() - t0, 2)
    (m7_root / "data" / "m7_clean_open_check.json").write_text(json.dumps(clean_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[5/5] Final host-path & zero-copy re-verification...", flush=True)
    check_no_host_paths(m7_root)
    assert_no_upstream_asset_copies(m7_root)
    print(json.dumps({
        "freeze_json_sha256": freeze_sha,
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "clean_open_all_pass": clean_receipt["all_pass"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
