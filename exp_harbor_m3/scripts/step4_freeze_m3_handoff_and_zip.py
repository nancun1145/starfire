#!/usr/bin/env python3
"""
M3 Step 4:
1. Archive 5-keyframe lossless parity refs into qa/parity_refs/ and purge temporary data/_comp_*_m3 caches.
2. Build exp_harbor_m3/exchange/harbor_m3_v1/ WITHOUT copying full upstream directory trees.
3. Generate freeze.json (excluding itself) with fixed upstream inputs, relative paths, purposes, bytes, SHA-256,
   coordinate/color conventions, and scope.
4. Pack standalone runnable ZIP (--out-zip), verify testzip() == None,
   and ACTUALLY UNPACK into an isolated clean directory and open replay/index.html in Chromium to verify zero-error operation!
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socketserver
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

KEY5 = [111, 120, 130, 136, 161]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def infer_purpose(rel: str) -> str:
    if rel == "meta/deps_lock.json":
        return "固定上游提交与只读依赖校验锁（不整树复制上游目录）"
    if rel == "meta/m3_input_and_header_audit.json":
        return "上游 4 份 freeze.json 复核与 M1b PNG/EXR 真实文件头审计"
    if rel == "meta/m3_key5_audit.json":
        return "五关键帧双机位零差/1px 对照、两例故意错配拦截与远岸小棚跨镜记录"
    if rel == "meta/m3_browser_and_webgl2_qa.json":
        return "Playwright 实机浏览器 QA：Canvas2D 基线 vs WebGL2（5 帧与全 105 帧）、C01 零闪现、回退、冷/热/切镜遥测与视频解码"
    if rel == "meta/m3_asset_provenance.json":
        return "M3 运行时分层素材来源表（逐目录/文件固定上游路径、字节与 SHA-256）"
    if rel == "meta/m3_frame_index.json":
        return "f060–164 连续段 105 帧 + 4 个段外静帧的逐帧世界时钟与双机位映射索引"
    if rel == "meta/camera_work_m1b.json":
        return "作业机位 Cam_E0_Work 实测内外参（取自 M1b 冻结包，与 plate_v1 一致）"
    if rel == "meta/camera_lookback_m2.json":
        return "回望机位 Cam_M1_Lookback 实测内外参（取自 M2/M1b 冻结包）"
    if rel.startswith("movies/"):
        return "720p 无字原速双机位往返合片（f060–164，f116 切回望、f138 切回作业，24 fps）"
    if rel.startswith("stills/"):
        return "段外抽样双机位无损静帧（f000 / f030 / f204 / f239）"
    if rel == "qa_boards/m3_board1_key5_dual_camera_overview.png":
        return "机位对照板 1：f111/120/130/136/161 双机位正常画幅总览"
    if rel == "qa_boards/m3_board2_key5_details_piers_and_faults.png":
        return "机位对照板 2：两墩尖端水线、手箱分离、索具前后、T7 落箱、返程投影及两例拦截错配特写"
    if rel == "qa_boards/m3_board_4stills_dual.png":
        return "四个段外抽样点（f000/030/204/239）双机位对照板"
    if rel == "qa_boards/m3_board_webgl2_vs_canvas2d_parity.png":
        return "浏览器合成对照板：Canvas2D 基线 vs WebGL2 GPU 着色器及 16× 绝对差值放大"
    if rel == "qa_boards/m3_board_far_bank_shed_note_for_03.png":
        return "跨镜远岸小棚可见差异记录板（供星火 03 复查，本轮保持锁定输入不变）"
    if rel.startswith("qa_screenshots/"):
        return "浏览器 720p/1080p 实测截图（双机位分层、WebGL2、C01 阻断与视频模式）"
    if rel.startswith("qa_parity_refs/"):
        return "五关键帧离线无损合成真值 PNG（双机位共 10 帧，用于浏览器逐像素复核）"
    if rel.startswith("replay/"):
        return "浏览器实时分层双机位合片入口（Canvas2D 基线 + WebGL2 着色器 + 状态闸门）"
    if rel.startswith("scripts/"):
        return "零硬编码路径可复现审计、合成、打包与 Playwright 验证脚本"
    if rel == "docs/REPORT.md":
        return "M3 中文实验报告（首段画幅结论与取舍、实测/估算/主观/未测、成本与错误拦截）"
    if rel == "docs/HANDOFF.md":
        return "M3 中文交接文档（固定上游清单、复现命令、本地与实机 GPU 复查入口）"
    if rel == "docs/README.md":
        return "M3 目录导览与一键审片说明"
    return "M3 交接包构件"


class _CleanRangeHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path) or not os.path.exists(path):
            return super().send_head()
        ctype = self.guess_type(path)
        f = open(path, "rb")
        size = os.fstat(f.fileno()).st_size
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                s0 = int(m.group(1)) if m.group(1) else 0
                s1 = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
                if s0 <= s1 < size:
                    self.send_response(206)
                    self.send_header("Content-type", ctype)
                    self.send_header("Content-Range", f"bytes {s0}-{s1}/{size}")
                    self.send_header("Content-Length", str(s1 - s0 + 1))
                    self.end_headers()
                    f.seek(s0)
                    return _Bounded(f, s1 - s0 + 1)
        self.send_response(200)
        self.send_header("Content-type", ctype)
        self.send_header("Content-Length", str(size))
        self.end_headers()
        return f


class _Bounded:
    def __init__(self, f, n):
        self._f = f
        self._rem = n

    def read(self, sz=-1):
        if self._rem <= 0:
            return b""
        d = self._f.read(self._rem if sz < 0 else min(sz, self._rem))
        self._rem -= len(d)
        return d

    def close(self):
        self._f.close()


class _Threaded(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def verify_clean_zip_open(zip_path: Path) -> dict:
    """Unpack final ZIP into an isolated /tmp directory, verify freeze.json hashes, and actually open replay/index.html in Chromium."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="m3_clean_open_test_"))
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            bad = zf.testzip()
            assert bad is None, f"Corrupted zip entry: {bad}"
            zf.extractall(tmp_dir)

        root = tmp_dir / "exp_harbor_m3"
        assert (root / "replay" / "index.html").exists(), "Missing replay/index.html in extracted ZIP"

        # Verify every single file in extracted exchange/harbor_m3_v1/freeze.json
        ex_dir = root / "exchange" / "harbor_m3_v1"
        freeze = json.loads((ex_dir / "freeze.json").read_text(encoding="utf-8"))
        assert all(item["path"] != "freeze.json" for item in freeze["files"]), "freeze.json must exclude itself"
        checked = 0
        for item in freeze["files"]:
            fp = ex_dir / item["path"]
            assert fp.exists(), f"Missing frozen file: {item['path']}"
            assert fp.stat().st_size == item["bytes"], f"Size mismatch: {item['path']}"
            assert sha256_file(fp) == item["sha256"], f"SHA-256 mismatch: {item['path']}"
            checked += 1

        # Serve ONLY the extracted clean directory and open in headless Chromium
        handler = type("CleanHandler", (_CleanRangeHandler,), {"root_dir": str(root)})
        httpd = _Threaded(("127.0.0.1", 0), handler)
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{port}"
        errs = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
                )
                ctx = browser.new_context(viewport={"width": 1280, "height": 720})
                pg = ctx.new_page()
                pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
                pg.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

                pg.goto(f"{base}/replay/index.html?renderer=webgl2&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
                pg.wait_for_function("() => window.__M3_REPLAY__ && window.__M3_REPLAY__.getState().ready === true", timeout=30000)
                st_wk = pg.evaluate("() => window.__M3_REPLAY__.getState()")
                cmp_wk = pg.evaluate("() => window.__M3_REPLAY__.compareActiveWithImageUrl('../qa/parity_refs/work_f111.png')")

                pg.evaluate("() => window.__M3_REPLAY__.setCamera('Cam_M1_Lookback')")
                pg.evaluate("() => window.__M3_REPLAY__.setWorldFrame(136)")
                st_lb = pg.evaluate("() => window.__M3_REPLAY__.getState()")
                cmp_lb = pg.evaluate("() => window.__M3_REPLAY__.compareActiveWithImageUrl('../qa/parity_refs/lookback_f136.png')")

                # Verify C01 zero-flash on clean extracted directory
                pg2 = ctx.new_page()
                pg2.goto(f"{base}/replay/index.html?sample=C01_river_locked_s0", wait_until="domcontentloaded")
                pg2.wait_for_function("() => window.__M3_REPLAY__ && window.__M3_REPLAY__.getState().ready === true", timeout=15000)
                c01_ok = pg2.evaluate("() => window.__M3_REPLAY__.getState().telemetry.networkFilesFetched === 0 && getComputedStyle(document.getElementById('blockedBanner')).display !== 'none'")
                pg2.close()

                # Verify <video> playback from clean extracted directory
                pg.click("#btnModeVideo")
                pg.wait_for_function("() => { const v = document.getElementById('videoPlayer'); return v && v.readyState >= 3 && v.videoWidth === 1280; }", timeout=15000)
                vid_ok = pg.evaluate("() => { const v = document.getElementById('videoPlayer'); return {w: v.videoWidth, h: v.videoHeight, dur: Number(v.duration.toFixed(3)), readyState: v.readyState}; }")
                ctx.close()
                browser.close()
        finally:
            httpd.shutdown()

        passed = (
            len(errs) == 0
            and st_wk["renderer"] == "webgl2"
            and max(cmp_wk["max_abs_rgb"]) <= 1 and cmp_wk["gt1_px"] == 0
            and st_lb["camera"] == "Cam_M1_Lookback" and st_lb["shipmentCount"] == 1 and st_lb["simDispatch"] == 0
            and max(cmp_lb["max_abs_rgb"]) <= 1 and cmp_lb["gt1_px"] == 0
            and bool(c01_ok)
            and vid_ok["w"] == 1280 and vid_ok["h"] == 720 and abs(vid_ok["dur"] - 4.375) < 0.02
        )
        return {
            "pass": passed,
            "zip_path_name": zip_path.name,
            "zip_bytes": zip_path.stat().st_size,
            "zip_sha256": sha256_file(zip_path),
            "freeze_files_verified": checked,
            "work_f111_webgl2_vs_ref": cmp_wk,
            "lookback_f136_webgl2_vs_ref": cmp_lb,
            "c01_zero_flash_ok": bool(c01_ok),
            "video_clean_open": vid_ok,
            "console_errors": errs,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m3-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--m2-dir", type=Path, required=True)
    ap.add_argument("--out-zip", type=Path, required=True)
    ap.add_argument("--keep-temp-comp", action="store_true")
    args = ap.parse_args()

    m3 = args.m3_dir.resolve()
    m1b = args.m1b_dir.resolve()
    m2 = args.m2_dir.resolve()

    # 1. Archive 5-keyframe lossless parity refs before cleaning temp _comp_*_m3 directories
    parity_dir = m3 / "qa" / "parity_refs"
    parity_dir.mkdir(parents=True, exist_ok=True)
    comp_wk = m3 / "data" / "_comp_work_m3"
    comp_lb = m3 / "data" / "_comp_lookback_m3"
    for f in KEY5:
        src_w = comp_wk / f"f{f:03d}.png"
        src_l = comp_lb / f"f{f:03d}.png"
        if src_w.exists():
            copy_file(src_w, parity_dir / f"work_f{f:03d}.png")
        if src_l.exists():
            copy_file(src_l, parity_dir / f"lookback_f{f:03d}.png")
        assert (parity_dir / f"work_f{f:03d}.png").exists(), f"Missing parity ref work_f{f:03d}.png"
        assert (parity_dir / f"lookback_f{f:03d}.png").exists(), f"Missing parity ref lookback_f{f:03d}.png"

    if not args.keep_temp_comp:
        for d in (comp_wk, comp_lb):
            if d.exists():
                shutil.rmtree(d)

    # 2. Assemble clean handoff package exchange/harbor_m3_v1/ (WITHOUT copying full upstream trees)
    ex = m3 / "exchange" / "harbor_m3_v1"
    if ex.exists():
        shutil.rmtree(ex)
    ex.mkdir(parents=True, exist_ok=True)

    # Read input audit for pinned upstream lock
    in_audit = json.loads((m3 / "qa" / "m3_input_and_header_audit.json").read_text(encoding="utf-8"))
    ufc = in_audit["upstream_fixed_commits"]
    upstream_commits = {
        "M2_exp_harbor_m2": {
            "commit": ufc["exp_harbor_m2"]["commit"],
            "path": "exp_harbor_m2/exchange/dual_motion_m2_v1/",
            "role": "Cam_M1_Lookback E6 新动作动态层、帧索引规则、状态闸门与回望对照基准",
        },
        "M1b_exp_harbor_m1b": {
            "commit": ufc["exp_harbor_m1b"]["commit"],
            "path": "exp_harbor_m1b/exchange/work_bridge_m1b_v1/",
            "role": "Cam_E0_Work 修桥后静态底图、RG16+ID、depth_m.exr、阴影掩码与裁剪水掩码",
        },
        "M1_exp_harbor_m1": {
            "commit": ufc["exp_harbor_m1"]["commit"],
            "path": "exp_harbor_m1/exchange/lookback_m1_v1/",
            "role": "Cam_M1_Lookback 静态底图与原有货船、船下水层、共享代理参考",
        },
        "E6_exp_harbor_e6": {
            "commit": ufc["exp_harbor_e6"]["commit"],
            "path": "exp_harbor_e6/",
            "role": "Cam_E0_Work E6 B 新动作搬运工/木箱/单次 T3 投影与 E3/E4 货船水层",
        },
        "plate_v1_exp_harbor_work_art": {
            "commit": ufc["exp_harbor_work_art"]["commit"],
            "path": "exp_harbor_work_art/exchange/plate_v1/",
            "role": "原作业开阔底图回退（orig_plate）、不变的 receiver_deck.png 与相机依赖核查",
        },
    }
    deps_lock = {
        "schema": "starfire.m3_deps_lock.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "policy": "上游目录只读且不整树复制；按固定提交 SHA 与相对路径校验并复原所需最小分层。",
        "repository": "https://github.com/nancun1145/starfire",
        "upstream_commits": upstream_commits,
        "upstream_freeze_sha256": {
            "M2_dual_motion_m2_v1": ufc["exp_harbor_m2"]["freeze"]["freeze_sha256"],
            "M1b_work_bridge_m1b_v1": ufc["exp_harbor_m1b"]["freeze"]["freeze_sha256"],
            "M1_lookback_m1_v1": ufc["exp_harbor_m1"]["freeze"]["freeze_sha256"],
            "E6_motion_e6_v1": ufc["exp_harbor_e6"]["freeze"]["freeze_sha256"],
        },
        "plate_v1_fallback_hashes": {
            "plate.png": ufc["exp_harbor_work_art"]["plate_png_sha256"],
            "camera.json": ufc["exp_harbor_work_art"]["camera_json_sha256"],
        },
        "recovery_commands": [
            "git worktree add --detach ../wt_m1b 58be51168c2d30f4ef295117f5536641922d4895",
            "git worktree add --detach ../wt_e6 221eaa2eb2c922604f6b8ea26715df07c496b0e1",
            "git worktree add --detach ../wt_plate_v1 a042c28a0f746ebb1b6ecced053f133c31269795",
            "python3 exp_harbor_m3/scripts/step0_audit_m3_inputs.py --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 --out-dir exp_harbor_m3",
            "python3 exp_harbor_m3/scripts/step1_composite_m3_and_audit.py --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 --out-dir exp_harbor_m3 --mode key5",
            "python3 exp_harbor_m3/scripts/step1_composite_m3_and_audit.py --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 --out-dir exp_harbor_m3 --mode full109",
            "python3 exp_harbor_m3/scripts/step2_stage_m3_replay_and_provenance.py --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 --out-dir exp_harbor_m3",
            "python3 exp_harbor_m3/scripts/step3_verify_m3_browser_and_webgl2.py --m3-dir exp_harbor_m3",
        ],
    }
    (ex / "meta").mkdir(parents=True, exist_ok=True)
    (ex / "meta" / "deps_lock.json").write_text(json.dumps(deps_lock, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Meta JSONs & Cameras (strict existence check — no silent skips)
    for src, dst_name in [
        (m3 / "qa" / "m3_input_and_header_audit.json", "m3_input_and_header_audit.json"),
        (m3 / "qa" / "m3_key5_audit.json", "m3_key5_audit.json"),
        (m3 / "qa" / "m3_browser_and_webgl2_qa.json", "m3_browser_and_webgl2_qa.json"),
        (m3 / "data" / "m3_asset_provenance.json", "m3_asset_provenance.json"),
        (m3 / "data" / "m3_frame_index.json", "m3_frame_index.json"),
        (m1b / "exchange" / "work_bridge_m1b_v1" / "meta" / "camera_e0_work.json", "camera_work_m1b.json"),
        (m2 / "exchange" / "dual_motion_m2_v1" / "meta" / "camera_m1_lookback.json", "camera_lookback_m2.json"),
    ]:
        assert src.exists(), f"Missing required meta file: {src}"
        copy_file(src, ex / "meta" / dst_name)

    # Movies, Stills, Boards, Screenshots, Parity Refs, Replay, Scripts, Docs
    copy_file(m3 / "movies" / "m3_harbor_dual_roundtrip_720p_unmarked.mp4", ex / "movies" / "m3_harbor_dual_roundtrip_720p_unmarked.mp4")
    for p in sorted((m3 / "stills").glob("*.png")):
        copy_file(p, ex / "stills" / p.name)
    for p in sorted((m3 / "qa" / "boards").glob("*.png")):
        copy_file(p, ex / "qa_boards" / p.name)
    for p in sorted((m3 / "qa" / "browser_screenshots").glob("*.png")):
        copy_file(p, ex / "qa_screenshots" / p.name)
    for p in sorted(parity_dir.glob("*.png")):
        copy_file(p, ex / "qa_parity_refs" / p.name)
    for name in ("index.html", "m3_replay_bundle.js", "state_gate_e2.js", "e2_samples.json"):
        rp = m3 / "replay" / name
        if rp.exists():
            copy_file(rp, ex / "replay" / name)
    for p in sorted((m3 / "scripts").glob("*.py")):
        copy_file(p, ex / "scripts" / p.name)
    for name in ("REPORT.md", "HANDOFF.md", "README.md"):
        dp = m3 / name
        if dp.exists():
            copy_file(dp, ex / "docs" / name)

    # 3. Build freeze.json strictly excluding itself
    file_entries = []
    total_ex_bytes = 0
    for fp in sorted(ex.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(ex).as_posix()
        if rel == "freeze.json":
            continue
        b = fp.stat().st_size
        total_ex_bytes += b
        file_entries.append({
            "path": rel,
            "purpose": infer_purpose(rel),
            "bytes": b,
            "sha256": sha256_file(fp),
        })

    freeze_doc = {
        "schema": "starfire.harbor_m3_handoff_freeze.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "package_name": "harbor_m3_v1",
        "excludes_self": True,
        "coordinate_and_color_conventions": {
            "coordinate_system": "右手米制 Z 向上（Z-up, meters）",
            "frame_rate_fps": 24,
            "resolution_px": [1344, 756],
            "color_space": "Rec.709 / sRGB (IEC 61966-2-1) 线性光合成，输出 8-bit sRGB",
            "alpha_convention": "Straight Alpha（非预乘 PNG，WebGL2 与 Canvas2D 共用同一组原始 PNG）",
            "depth_encoding": "RG16+ID PNG（R=高8位, G=低8位, depth_m=(R*256+G)*0.003, B=物体/结构 ID, depth_tol=0.008 m, 同深排序键 Z+prio*1e-4）",
        },
        "scope_and_boundaries": {
            "climate": "仅晴天（单气候，不含阴天/雨天/夜晚）",
            "cameras": ["Cam_E0_Work（M1b 修桥静态底+水掩码 + E6 B 动作）", "Cam_M1_Lookback（M1 静态底与船水 + M2 E6 动作）"],
            "continuous_segment": "f060–f164 共 105 帧（4.375 s @ 24 fps；往返片切镜 f116 Work->Lookback、f138 Lookback->Work）",
            "off_segment_stills": ["f000", "f030", "f204", "f239"],
            "state_gate": "仅开放 C13_wonder_100pct_complete；C01_river_locked_s0 阻断且零闪现已建画面；simDispatch=0（只读）",
            "browser_engines": "Canvas2D 线性 Rec.709 基线 + WebGL2 GPU 片元着色器路径（同源原始 PNG、支持无损回退 Canvas2D）",
            "out_of_scope": "不改游戏逻辑/上游/主分支；不引入新机位、天气或有损打包；不整树复制上游目录",
        },
        "fixed_upstream_inputs": deps_lock["upstream_commits"],
        "upstream_freeze_sha256": deps_lock["upstream_freeze_sha256"],
        "runtime_layers_reference": {
            "note": "交接包 exchange/harbor_m3_v1 不重复塞入整树上游或 109 帧动态图层副本；独立可运行压缩包与仓库目录 exp_harbor_m3/layers/runtime/ 中仅存放按固定提交裁剪的最小 109 帧运行 PNG，完整来源与 SHA-256 见 meta/m3_asset_provenance.json。",
            "provenance_manifest": "meta/m3_asset_provenance.json",
        },
        "file_count": len(file_entries),
        "total_bytes": total_ex_bytes,
        "files": file_entries,
    }
    freeze_path = ex / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    # 4. Pack standalone runnable ZIP (--out-zip), excluding temp caches and the post-ZIP receipt itself
    out_zip = args.out_zip.resolve()
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.exists():
        out_zip.unlink()

    zip_file_count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(m3.rglob("*")):
            if not fp.is_file():
                continue
            rel_parts = fp.relative_to(m3).parts
            if "__pycache__" in rel_parts or fp.suffix == ".pyc":
                continue
            if len(rel_parts) >= 2 and rel_parts[0] == "data" and rel_parts[1].startswith("_comp_"):
                continue
            if rel_parts == ("qa", "m3_clean_zip_open_check.json"):
                continue
            arcname = (Path("exp_harbor_m3") / fp.relative_to(m3)).as_posix()
            zf.write(fp, arcname=arcname)
            zip_file_count += 1

    # 5. Clean-directory actual unpack & Chromium open verification!
    clean_check = verify_clean_zip_open(out_zip)
    clean_check["freeze_json_sha256"] = freeze_sha
    clean_check["freeze_file_count"] = len(file_entries)
    clean_check["zip_file_count"] = zip_file_count
    clean_check["elapsed_s"] = round(time.time() - t0, 2)

    check_out = m3 / "qa" / "m3_clean_zip_open_check.json"
    check_out.write_text(json.dumps(clean_check, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assert clean_check["pass"], f"Clean ZIP open verification failed: {clean_check}"

    print(json.dumps(clean_check, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
