#!/usr/bin/env python3
"""
M3b Step 4: Populate exp_harbor_m3b/exchange/harbor_m3b_v1/, generate freeze.json
(strictly excluding freeze.json itself), verify 100% SHA-256 & zero host paths,
and execute an isolated clean-directory browser open check (with & without packs_c/).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socketserver
import tempfile
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

M3_PARENT_COMMIT = "55e01c79e48a570c1396add3c42a07bddcfd76d3"
M3_FREEZE_SHA256 = "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516"
VIEWPORT = {"width": 1280, "height": 720}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class QuietHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_clean_server(root_dir: Path):
    cls = type("CleanOpenHandler", (QuietHandler,), {"root_dir": str(root_dir)})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def scan_host_paths(m3b_root: Path) -> list[str]:
    bad = []
    exts = {".md", ".json", ".js", ".html", ".py", ".txt", ".css"}
    needle = "/home/" + "antigravity"
    for p in sorted(m3b_root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        if p.name == "step4_freeze_m3b_handoff.py":
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if needle in txt:
            bad.append(str(p.relative_to(m3b_root.parent)))
    return bad


def main():
    repo_root = Path(__file__).resolve().parents[2]
    m3_root = repo_root / "exp_harbor_m3"
    m3b_root = repo_root / "exp_harbor_m3b"
    ex_root = m3b_root / "exchange" / "harbor_m3b_v1"

    # 1. Verify upstream M3 freeze.json still intact & untouched
    m3_freeze_path = m3_root / "exchange" / "harbor_m3_v1" / "freeze.json"
    assert m3_freeze_path.exists(), "Missing upstream exp_harbor_m3/exchange/harbor_m3_v1/freeze.json"
    got_m3_sha = sha256_file(m3_freeze_path)
    assert got_m3_sha == M3_FREEZE_SHA256, f"M3 freeze.json SHA mismatch: {got_m3_sha} != {M3_FREEZE_SHA256}"

    # 2. Rebuild exchange/harbor_m3b_v1 cleanly
    if ex_root.exists():
        shutil.rmtree(ex_root)
    ex_root.mkdir(parents=True, exist_ok=True)

    copy_spec: list[tuple[Path, str, str]] = [
        # meta/
        (m3b_root / "data" / "m3b_asset_index.json", "meta/m3b_asset_index.json", "Canonical dual-camera 109-frame resource & end-pose dedup index (JSON)"),
        (m3b_root / "data" / "m3b_pack_c_index.json", "meta/m3b_pack_c_index.json", "Mode C M3PK v1 lossless 16-frame GOP pack index & entry hashes"),
        (m3b_root / "qa" / "m3b_input_and_redundancy_audit.json", "meta/m3b_input_and_redundancy_audit.json", "Step 0 M3 input freeze audit, 105f/109f water_V2 share & redundancy audit"),
        (m3b_root / "qa" / "m3b_baseline_a_profile.json", "meta/m3b_baseline_a_profile.json", "Step 1 unmodified M3 Baseline A same-machine phase breakdown profile"),
        (m3b_root / "qa" / "m3b_ab_benchmark_and_qa.json", "meta/m3b_ab_benchmark_and_qa.json", "Step 2 Mode A vs Mode B 3x cold/warm benchmark, 0-LSB parity, C01, stale-guard & WebGL2 VRAM QA"),
        (m3b_root / "qa" / "m3b_pack_c_and_budget_eval.json", "meta/m3b_pack_c_and_budget_eval.json", "Step 3b Mode C 3x cold/warm benchmark, 0-LSB parity, 404 fallback & Mode B stride-1 budget sweep"),
        # replay/
        (m3b_root / "replay" / "index.html", "replay/index.html", "Offline review HTML entry with live A/B/C mode switcher, Canvas2D/WebGL2 toggle & non-preset script runner"),
        (m3b_root / "replay" / "m3b_engine.js", "replay/m3b_engine.js", "M3b layered playback engine (Mode A baseline, Mode B bounded sliding-window scheduler, Mode C M3PK loader + auto-fallback)"),
        (m3b_root / "replay" / "m3b_asset_index.js", "replay/m3b_asset_index.js", "Browser-loadable canonical resource index bundle"),
        (m3b_root / "replay" / "m3b_pack_c_index.js", "replay/m3b_pack_c_index.js", "Browser-loadable M3PK v1 pack lookup table"),
        (m3b_root / "replay" / "state_gate_e2.js", "replay/state_gate_e2.js", "Upstream-aligned build-state gate (C01 zero-flash/zero-prefetch vs C13 open)"),
        # scripts/
        (m3b_root / "scripts" / "step0_audit_m3_layers_and_redundancy.py", "scripts/step0_audit_m3_layers_and_redundancy.py", "Step 0 audit & canonical asset index generator"),
        (m3b_root / "scripts" / "step1_profile_baseline_a.py", "scripts/step1_profile_baseline_a.py", "Step 1 non-invasive Baseline A phase profiler on read-only exp_harbor_m3/"),
        (m3b_root / "scripts" / "step2_benchmark_ab_and_verify.py", "scripts/step2_benchmark_ab_and_verify.py", "Step 2 Mode A vs B full QA & 3x cold/warm benchmark suite"),
        (m3b_root / "scripts" / "step3_build_lossless_pack_c.py", "scripts/step3_build_lossless_pack_c.py", "Step 3a lossless M3PK v1 16-frame GOP pack builder"),
        (m3b_root / "scripts" / "step3_eval_pack_c_and_budget.py", "scripts/step3_eval_pack_c_and_budget.py", "Step 3b Mode C parity/fallback/3x benchmark & Mode B stride-1 budget sweep"),
        (m3b_root / "scripts" / "step4_freeze_m3b_handoff.py", "scripts/step4_freeze_m3b_handoff.py", "Step 4 handoff freeze manifest generator & isolated clean-directory open verifier"),
        # qa_boards/
        (m3b_root / "qa" / "boards" / "m3b_board_ab_benchmark_summary.png", "qa_boards/m3b_board_ab_benchmark_summary.png", "Visual summary board comparing Mode A vs Mode B cold/warm 3x medians & gates"),
        (m3b_root / "qa" / "boards" / "m3b_board_abc_comparison.png", "qa_boards/m3b_board_abc_comparison.png", "Visual summary board comparing Mode A vs B vs C and Mode B stride-1 moving-ship budget sweep"),
        # docs/
        (m3b_root / "REPORT.md", "docs/REPORT.md", "Chinese M3b experimental report with trade-offs, 3x cold/warm tables, limitations & next-camera guide"),
        (m3b_root / "HANDOFF.md", "docs/HANDOFF.md", "Chinese M3b handoff guide, dependency recovery, URL options & reproduction commands"),
        (m3b_root / "README.md", "docs/README.md", "Concise Chinese entry README for exp_harbor_m3b/"),
    ]

    # Add all browser screenshots with exact verified pixel dimensions
    from PIL import Image
    ss_dir = m3b_root / "qa" / "browser_screenshots"
    for p in sorted(ss_dir.glob("*.png")):
        with Image.open(p) as im:
            sw, sh = im.size
        copy_spec.append((p, f"qa_screenshots/{p.name}", f"Headless Chromium {sw}x{sh} review screenshot ({p.stem})"))

    files_manifest = []
    for src, dst_rel, purpose in copy_spec:
        assert src.exists(), f"Missing source file for handoff: {src}"
        dst = ex_root / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files_manifest.append({
            "rel_path": dst_rel,
            "purpose": purpose,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
        })
    files_manifest.sort(key=lambda x: x["rel_path"])

    # Pin packs_c/ inventory (stored once at exp_harbor_m3b/packs_c/, not duplicated inside exchange/)
    packs_inventory = []
    packs_dir = m3b_root / "packs_c"
    for p in sorted(packs_dir.glob("*.m3pack")):
        packs_inventory.append({
            "rel_path_from_repo_root": f"exp_harbor_m3b/packs_c/{p.name}",
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    m3_movie_rel = "exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4"
    m3_movie_src = repo_root / m3_movie_rel
    assert m3_movie_src.exists(), f"Missing upstream M3 movie: {m3_movie_src}"

    freeze_obj = {
        "schema": "starfire.m3b.handoff_freeze.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment": "M3b — 河港分层回放减负",
        "branch": "exp/harbor-m3b",
        "retained_default_tier": "Mode C (M3PK v1 lossless 16-frame GOP pack + Mode B bounded sliding-window lifecycle, with automatic loose-PNG fallback on missing pack)",
        "fixed_inputs": {
            "upstream_m3_parent_commit": M3_PARENT_COMMIT,
            "upstream_m3_branch": "exp/harbor-m3",
            "upstream_m3_freeze_rel": "exp_harbor_m3/exchange/harbor_m3_v1/freeze.json",
            "upstream_m3_freeze_sha256": M3_FREEZE_SHA256,
            "upstream_m3_files_verified": 49,
        },
        "dependency_recovery": {
            "standalone_playable_from_exchange_only": False,
            "required_from_upstream_m3": [
                "exp_harbor_m3/layers/runtime/ (read-only raw lossless PNG layers for Mode A, Mode B, and Mode C 404 fallback)",
                f"{m3_movie_rel} (direct reference for M3 original 10s 720p review button; not re-encoded)",
            ],
            "optional_from_exp_harbor_m3b_root": [
                "exp_harbor_m3b/packs_c/*.m3pack (18 lossless GOP packs, 41.262 MiB total; required for Mode C fast path, auto-falls back to Mode B loose PNGs if omitted, or rebuild in ~0.5s via step3_build_lossless_pack_c.py)",
            ],
            "git_recovery_command": f"git checkout {M3_PARENT_COMMIT} -- exp_harbor_m3/layers/runtime {m3_movie_rel}",
            "local_review_launch_command": "python3 -m http.server 8000  # then open http://127.0.0.1:8000/exp_harbor_m3b/replay/index.html",
        },
        "coordinates_and_color_conventions": {
            "coordinate_system": "Right-handed Z-up, meters",
            "resolution": [1344, 756],
            "fps": 24,
            "continuous_range": [60, 164],
            "sampled_stills": [0, 30, 204, 239],
            "scripted_cuts": {"to_lookback": 116, "to_work": 138},
            "shipment_event_frame": 136,
            "color_space": "8-bit sRGB straight-alpha PNG inputs; linear-space premult-safe composite; sRGB LUT output; 0-LSB lossless parity across Modes A/B/C",
            "depth_encoding": "RG16 depth_m = ((R<<8)|G) * 0.003m (depthStepM=0.003m, max 196.605m, 0=inf, B=object ID); ZTOL=0.008m; edge fringe fill (Work 4-neighbor, Lookback 8-neighbor)",
            "m3pk_v1_format": "4B ASCII magic 'M3PK' + 4B uint32LE header byte length + UTF-8 JSON manifest + unmodified raw PNG bytes concatenated",
        },
        "freeze_excludes_self": True,
        "file_count": len(files_manifest),
        "total_bytes": sum(f["bytes"] for f in files_manifest),
        "packs_c_count": len(packs_inventory),
        "packs_c_total_bytes": sum(p["bytes"] for p in packs_inventory),
        "packs_c_inventory": packs_inventory,
        "files": files_manifest,
    }

    freeze_path = ex_root / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    print(f"Wrote {freeze_path.relative_to(repo_root)}: {len(files_manifest)} files, {freeze_obj['total_bytes']} bytes, sha256={freeze_sha}")

    # 3. Verify zero hardcoded host paths across exp_harbor_m3b/
    host_path_hits = scan_host_paths(m3b_root)
    assert not host_path_hits, f"Found hardcoded host paths in: {host_path_hits}"
    print("Host-path scan: 0 occurrences PASS")

    # 4. Isolated clean-directory actual open check!
    tmp_dir = Path(tempfile.mkdtemp(prefix="m3b_clean_open_"))
    clean_receipt = {}
    try:
        # Assemble clean workspace containing ONLY handoff replay/data, packs_c, and read-only M3 runtime/movie
        clean_m3 = tmp_dir / "exp_harbor_m3"
        clean_m3b = tmp_dir / "exp_harbor_m3b"
        (clean_m3 / "layers").mkdir(parents=True)
        (clean_m3 / "movies").mkdir(parents=True)
        os.symlink(m3_root / "layers" / "runtime", clean_m3 / "layers" / "runtime")
        os.symlink(m3_movie_src, clean_m3 / "movies" / m3_movie_src.name)

        # Copy handoff package into clean directory and verify every single freeze.json SHA-256!
        clean_ex = clean_m3b / "exchange" / "harbor_m3b_v1"
        shutil.copytree(ex_root, clean_ex)
        shutil.copytree(clean_ex / "replay", clean_m3b / "replay")
        shutil.copytree(packs_dir, clean_m3b / "packs_c")

        loaded_freeze = json.loads((clean_ex / "freeze.json").read_text(encoding="utf-8"))
        assert all(f["rel_path"] != "freeze.json" for f in loaded_freeze["files"]), "freeze.json must exclude itself!"
        verified_files = 0
        for item in loaded_freeze["files"]:
            fp = clean_ex / item["rel_path"]
            assert fp.exists() and fp.stat().st_size == item["bytes"] and sha256_file(fp) == item["sha256"], f"Clean hash mismatch: {item['rel_path']}"
            verified_files += 1
        verified_packs = 0
        for item in loaded_freeze["packs_c_inventory"]:
            fp = tmp_dir / item["rel_path_from_repo_root"]
            assert fp.exists() and fp.stat().st_size == item["bytes"] and sha256_file(fp) == item["sha256"], f"Clean pack mismatch: {item['rel_path_from_repo_root']}"
            verified_packs += 1

        httpd, base_url = start_clean_server(tmp_dir)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)

                # Test 1: Default open (Mode C with packs_c present) + switch B + switch A + camera cut + f136 event
                ctx = browser.new_context(viewport=VIEWPORT)
                pg = ctx.new_page()
                errs_1 = []
                pg.on("pageerror", lambda e: errs_1.append(str(e)))
                pg.on("console", lambda m: errs_1.append(m.text) if m.type == "error" else None)
                pg.goto(f"{base_url}/exp_harbor_m3b/replay/index.html", wait_until="domcontentloaded")
                pg.wait_for_function("() => window.__M3B_REPLAY__ && window.__M3B_REPLAY__.getState().ready === true")
                st_c = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
                nz_c = pg.evaluate("() => { const d = window.__M3B_REPLAY__.getActiveCanvasPixels(); let n = 0; for (let i = 0; i < d.length; i += 64) if (d[i] || d[i+1] || d[i+2]) n++; return n; }")
                pg.evaluate("async () => { await window.__M3B_REPLAY__.setCamera('Cam_M1_Lookback'); await window.__M3B_REPLAY__.setWorldFrame(136); }")
                st_c_cut = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
                pg.evaluate("async () => { await window.__M3B_REPLAY__.setMode('B'); await window.__M3B_REPLAY__.setWorldFrame(111); }")
                st_b = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
                pg.evaluate("async () => { await window.__M3B_REPLAY__.setMode('A'); await window.__M3B_REPLAY__.setWorldFrame(111); }")
                st_a = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
                pg.close()
                ctx.close()

                # Test 2: C01 blocked gate in clean dir (zero flash, zero prefetch)
                ctx2 = browser.new_context(viewport=VIEWPORT)
                pg2 = ctx2.new_page()
                errs_2 = []
                pg2.on("pageerror", lambda e: errs_2.append(str(e)))
                pg2.on("console", lambda m: errs_2.append(m.text) if m.type == "error" else None)
                pg2.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?sample=C01_river_locked_s0", wait_until="domcontentloaded")
                pg2.wait_for_function("() => window.__M3B_REPLAY__ && window.__M3B_REPLAY__.getState().ready === true")
                st_c01 = pg2.evaluate("() => window.__M3B_REPLAY__.getState()")
                nz_c01 = pg2.evaluate("() => { const d = window.__M3B_REPLAY__.getActiveCanvasPixels(); let n = 0; for (let i = 0; i < d.length; i += 64) if (d[i] || d[i+1] || d[i+2]) n++; return n; }")
                pg2.close()
                ctx2.close()

                # Test 3: Remove packs_c in clean dir -> verify default Mode C transparently falls back to M3 loose PNGs!
                shutil.rmtree(clean_m3b / "packs_c")
                ctx3 = browser.new_context(viewport=VIEWPORT)
                pg3 = ctx3.new_page()
                page_errs_3 = []
                pg3.on("pageerror", lambda e: page_errs_3.append(str(e)))
                pg3.goto(f"{base_url}/exp_harbor_m3b/replay/index.html", wait_until="domcontentloaded")
                pg3.wait_for_function("() => window.__M3B_REPLAY__ && window.__M3B_REPLAY__.getState().ready === true")
                st_fb = pg3.evaluate("() => window.__M3B_REPLAY__.getState()")
                nz_fb = pg3.evaluate("() => { const d = window.__M3B_REPLAY__.getActiveCanvasPixels(); let n = 0; for (let i = 0; i < d.length; i += 64) if (d[i] || d[i+1] || d[i+2]) n++; return n; }")
                pg3.close()
                ctx3.close()
                browser.close()
        finally:
            httpd.shutdown()

        clean_receipt = {
            "schema": "starfire.m3b.clean_open_check.v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "note": "Saved outside exchange/harbor_m3b_v1/freeze.json to avoid self-referential hash circularity.",
            "freeze_json_sha256": freeze_sha,
            "freeze_files_verified": verified_files,
            "packs_c_files_verified": verified_packs,
            "host_path_scan_zero_hits": len(host_path_hits) == 0,
            "clean_open_with_packs": {
                "default_mode": st_c["mode"],
                "pack_fetch_count": st_c["telemetry"]["packFetchCount"],
                "pack_fallback_count": st_c["telemetry"]["packFallbackCount"],
                "canvas_nonzero_samples": nz_c,
                "after_cut_f136_lookback_shipmentCount": st_c_cut["shipmentCount"],
                "after_cut_f136_simDispatch": st_c_cut["simDispatch"],
                "mode_B_switch_ok": st_b["mode"] == "B" and st_b["lastCommittedFrame"] == 111,
                "mode_A_switch_ok": st_a["mode"] == "A" and st_a["lastCommittedFrame"] == 111,
                "console_errors": errs_1,
                "pass": (
                    st_c["mode"] == "C"
                    and st_c["telemetry"]["packFetchCount"] >= 2
                    and st_c["telemetry"]["packFallbackCount"] == 0
                    and nz_c > 0
                    and st_c_cut["shipmentCount"] == 1
                    and st_c_cut["simDispatch"] == 0
                    and st_b["mode"] == "B"
                    and st_a["mode"] == "A"
                    and len(errs_1) == 0
                ),
            },
            "clean_open_c01_gate": {
                "buildState": st_c01["buildState"],
                "canvas_nonzero_samples": nz_c01,
                "net_req": st_c01["telemetry"]["networkRequestsTotal"],
                "net_prefetch": st_c01["telemetry"]["networkRequestsPrefetch"],
                "simDispatch": st_c01["simDispatch"],
                "console_errors": errs_2,
                "pass": (
                    st_c01["buildState"] == "C01_river_locked_s0"
                    and nz_c01 == 0
                    and st_c01["telemetry"]["networkRequestsTotal"] == 0
                    and st_c01["telemetry"]["networkRequestsPrefetch"] == 0
                    and st_c01["simDispatch"] == 0
                    and len(errs_2) == 0
                ),
            },
            "clean_open_without_packs_auto_fallback": {
                "mode": st_fb["mode"],
                "pack_fetch_count": st_fb["telemetry"]["packFetchCount"],
                "pack_fallback_count": st_fb["telemetry"]["packFallbackCount"],
                "canvas_nonzero_samples": nz_fb,
                "page_errors": page_errs_3,
                "pass": (
                    st_fb["mode"] == "C"
                    and st_fb["telemetry"]["packFetchCount"] == 0
                    and st_fb["telemetry"]["packFallbackCount"] >= 2
                    and nz_fb > 0
                    and len(page_errs_3) == 0
                ),
            },
        }
        assert clean_receipt["clean_open_with_packs"]["pass"], f"Clean open with packs failed: {clean_receipt['clean_open_with_packs']}"
        assert clean_receipt["clean_open_c01_gate"]["pass"], f"Clean C01 failed: {clean_receipt['clean_open_c01_gate']}"
        assert clean_receipt["clean_open_without_packs_auto_fallback"]["pass"], f"Clean fallback failed: {clean_receipt['clean_open_without_packs_auto_fallback']}"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    receipt_path = m3b_root / "qa" / "m3b_clean_open_check.json"
    receipt_path.write_text(json.dumps(clean_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Clean-directory open check ALL PASS! Receipt saved to {receipt_path.relative_to(repo_root)}")
    print(f"FREEZE_JSON_SHA256={freeze_sha}")


if __name__ == "__main__":
    main()
