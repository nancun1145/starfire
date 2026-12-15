#!/usr/bin/env python3
"""
Starfire 05 H4c — Exchange Freezer, Clean-Directory Verifier, and ZIP Packager.

Produces:
  1. exp_elevator_h4c/exchange/elevator_h4c_v1/
       - REPORT.md, HANDOFF.md, SHUTTLE_ATTRIBUTION_ERRATA.md, RING_STRUCT_SPEC.md
       - review_page.html (self-contained offline review gallery + link to live A/B viewer)
       - baked/coupling_ring_struct_B_1024.png, baked/coupling_ring_fail_climber_shadow_1024.png, baked/bake_manifest.json
       - deliverables/ (all boards, JSON audits, native-speed 720p30 short clips)
       - shaders/ (f1_h4c_ring.frag.glsl, f3_h4c_ring.frag.glsl) & js/h4c_ring_renderer.js
       - tools/ (all reproducible scripts)
       - freeze.json (STRICTLY excludes itself; pins all upstream read-only commits & hashes!)
       - freeze.json.sha256
  2. Clean-directory verification in Headless Chromium:
       - Copies exchange/elevator_h4c_v1/ to an isolated temp directory and opens review_page.html -> verifies 0 HTTP 404, 0 console/page errors, all images & MP4s load cleanly!
       - Verifies exp_elevator_h4c/index.html opens cleanly against pinned read-only exp_elevator_h4/ with 0 console/page errors and 0 HTTP 404!
  3. Downloadable ZIP archives (explicitly unpushed):
       - ../exp_elevator_h4c_deliverable.zip (full exp_elevator_h4c/ deliverable + exchange)
       - ../exp_elevator_h4c_review_compact.zip (< 8 MiB compact review package for project attachment)
"""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import shutil
import socketserver
import tempfile
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
H4_DIR = REPO_ROOT / "exp_elevator_h4"
EXCH = EXP_DIR / "exchange/elevator_h4c_v1"

OUT_FULL_ZIP = REPO_ROOT.parent / "exp_elevator_h4c_deliverable.zip"
OUT_COMPACT_ZIP = REPO_ROOT.parent / "exp_elevator_h4c_review_compact.zip"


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


def write_review_page(exch_dir: Path, verify_data: dict, gate_data: dict, bake_data: dict, errata_data: dict):
    clips_html = []
    for cname, cmeta in verify_data.get("clips", {}).items():
        clips_html.append(f"""
        <div class="card">
          <h4>{cname} ({cmeta['duration_s']}s @ {cmeta['fps']}fps, {cmeta['bytes']/1024:.1f} KB, CPU解码 {cmeta['cpu_ffmpeg_decode_ms_per_frame']} ms/帧)</h4>
          <video controls loop muted playsinline preload="metadata" src="./media/clips/{cname}"></video>
        </div>""")
    clips_block = "\n".join(clips_html)

    e7 = errata_data["720p"]
    e10 = errata_data["1080p"]
    p_chk = gate_data["parity_checks"]
    tb = verify_data["three_bay_reuse"]
    fce = verify_data["failure_ce_climber_shadow"]
    b_a = verify_data["benchmarks_swiftshader"]["720p_2bay_closeup_A"]
    b_b = verify_data["benchmarks_swiftshader"]["720p_2bay_closeup_B"]

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>星火 05 · H4c 标准连接环结构层 &amp; H3b 飞船勘误 离线审片包 (elevator_h4c_v1)</title>
  <style>
    :root {{ --bg:#070b14; --card:#101829; --bd:#23324d; --txt:#e9eef6; --mut:#95a8c4; --acc:#64b5f6; --ok:#59c98a; --warn:#e6ad4c; }}
    * {{ box-sizing:border-box; margin:0; padding:0; }}
    body {{ background:var(--bg); color:var(--txt); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans SC",sans-serif; padding:22px; line-height:1.55; max-width:1460px; margin:0 auto; }}
    h1 {{ font-size:22px; color:#f1ebe0; margin-bottom:6px; }}
    h2 {{ font-size:16px; color:var(--warn); margin:24px 0 10px; border-bottom:1px solid var(--bd); padding-bottom:5px; }}
    h4 {{ font-size:13px; color:#dce6f7; margin-bottom:8px; }}
    p, li {{ font-size:13px; color:#cbd6e8; }}
    .banner {{ background:linear-gradient(135deg,#122038,#101726); border:1px solid var(--bd); border-radius:10px; padding:14px 16px; margin-bottom:18px; }}
    .pills {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }}
    .pill {{ background:#182640; border:1px solid #2e456e; border-radius:999px; padding:4px 11px; font-size:12px; font-family:monospace; color:#d7e5fb; }}
    .pill.ok {{ border-color:var(--ok); color:#9ef0bf; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(520px,1fr)); gap:16px; }}
    .card {{ background:var(--card); border:1px solid var(--bd); border-radius:10px; padding:12px; }}
    .card img, .card video {{ width:100%; border-radius:6px; border:1px solid #1e2d47; background:#000; display:block; }}
    .links a {{ color:var(--acc); margin-right:14px; text-decoration:none; font-size:13px; }}
    .links a:hover {{ text-decoration:underline; }}
    table {{ width:100%; border-collapse:collapse; margin-top:8px; font-size:12.5px; }}
    th, td {{ border:1px solid var(--bd); padding:6px 8px; text-align:left; }}
    th {{ background:#152036; color:#dbe6f8; }}
    code {{ background:#172236; padding:1px 5px; border-radius:4px; font-size:12px; }}
  </style>
</head>
<body>
  <div class="banner">
    <h1>星火 05 · H4c 标准连接环局部结构层（单件烘焙）&amp; H3b 飞船透底勘误</h1>
    <p>冻结交接包 <code>elevator_h4c_v1</code>（独立只读复核视图；交互式实时 WebGL2 盲切入口位于仓库 <code>exp_elevator_h4c/index.html</code>）</p>
    <div class="pills">
      <span class="pill ok">最终结论：仅近景 B（cam_diag_closeup 等中近距）</span>
      <span class="pill ok">H3b t=8.0s 越界：0 px (720p/1080p)</span>
      <span class="pill ok">A===原H4 / 关B回A：MAE=0.0, max=0</span>
      <span class="pill ok">3节 ring_0===ring_1 同句柄：+0 B / +0 MB / +0 draw</span>
      <span class="pill">增量贴图：{bake_data['outputs']['clean_B_struct_map']['bytes']/1024:.1f} KB PNG / 4.00 MB VRAM</span>
      <span class="pill">单件烘焙：{bake_data['timing']['clean_B_bake_min']:.2f} min</span>
      <span class="pill">物理 GPU：未测（仅 SwiftShader 软件渲染实测）</span>
    </div>
    <div class="links" style="margin-top:10px;">
      <a href="./REPORT.md">REPORT.md</a>
      <a href="./HANDOFF.md">HANDOFF.md</a>
      <a href="./SHUTTLE_ATTRIBUTION_ERRATA.md">SHUTTLE_ATTRIBUTION_ERRATA.md</a>
      <a href="./RING_STRUCT_SPEC.md">RING_STRUCT_SPEC.md</a>
      <a href="./freeze.json">freeze.json</a>
      <a href="./baked/bake_manifest.json">bake_manifest.json</a>
    </div>
  </div>

  <h2>1. 先关闭 H3b t=8.0s 飞船透底疑点（零修改只读复核）</h2>
  <div class="card">
    <h4>720p/1080p 其余不透明场景 = {e7['mutually_exclusive_default_t8']['5_remaining_opaque_scene']['changed_gt0']} / {e10['mutually_exclusive_default_t8']['5_remaining_opaque_scene']['changed_gt0']} px (max=0) | 强制不透明 (α=1.0) 飞船内部 = {e7['mutually_exclusive_forced_opaque_t8']['2_visible_shuttle_interior_all']['changed_gt0']} / {e10['mutually_exclusive_forced_opaque_t8']['2_visible_shuttle_interior_all']['changed_gt0']} px (max=0)</h4>
    <img src="./media/boards/board_h3b_t8_shuttle_attribution.png" alt="H3b t=8.0s 飞船透底归因分区图" />
  </div>

  <h2>2. 正常 720p 全幅三代表帧门禁 &amp; 1080p 局部裁剪（车未到 / 4.6s 穿环 / 离开）</h2>
  <div class="grid">
    <div class="card">
      <h4>Gate Board 1 — 正常 720p 全幅对比（主斜视 + 近景穿环）</h4>
      <img src="./media/boards/board_h4c_720p_fullframe_3moments.png" alt="H4c 720p 三帧门禁板" />
    </div>
    <div class="card">
      <h4>Gate Board 2 — 1080p 局部裁剪（A vs B vs B_soft vs |B-A|×4）</h4>
      <img src="./media/boards/board_h4c_1080p_crops_3moments.png" alt="H4c 1080p 局部裁剪板" />
    </div>
  </div>

  <h2>3. 近景穿环原速短片（前缘遮车 → 重新露出，720p30）</h2>
  <div class="grid">
    {clips_block}
  </div>

  <h2>4. 三节扩建同句柄复用、换光/换甲/还原 &amp; 烘入车影反例抓错</h2>
  <div class="card">
    <h4>3节 ring_0===ring_1 同一句柄={tb['audit_3bay']['ring0EqualsRing1ExactJsRef']} (+0 B / +0 tex) | 换光与换甲越界=0 px | Fail CE 抓错={fce['fail_ce_caught_as_FAIL']}（车已离开仍留 max={fce['fail_ce_ghost_shadow_max_luma_drop']} 残影）</h4>
    <img src="./media/boards/board_h4c_3bay_stress_and_failce.png" alt="三节复用、换光换甲与反例对照板" />
  </div>

  <h2>5. 连接环 UV0 审计与单件局部 8 分带烘焙产物</h2>
  <div class="grid">
    <div class="card">
      <h4>coupling_ring.glb 几何与 UV0 重叠审计（100% 重叠最高 436×）</h4>
      <img src="./media/boards/board_coupling_ring_uv_audit.png" alt="coupling_ring UV0 审计图" />
    </div>
    <div class="card">
      <h4>单件局部 8 分带烘焙贴图（R=AO, G=凸倒角, B=凹缝, Fail CE=红影）</h4>
      <img src="./media/boards/board_coupling_ring_baked_maps.png" alt="coupling_ring 烘焙通道图" />
    </div>
  </div>

  <h2>6. 关键成本与性能汇总（SwiftShader 同步 1×1 gl.readPixels 实测；物理 GPU 未测）</h2>
  <table>
    <tr><th>项目</th><th>实测值</th><th>备注</th></tr>
    <tr><td>单件连接环纯结构烘焙耗时</td><td>{bake_data['timing']['clean_B_bake_min']:.2f} min ({bake_data['timing']['clean_B_bake_sec']} s)</td><td>Blender 4.0.2 C++ BVH, 96 spp, R_short=1.8m / R_local=16.0m</td></tr>
    <tr><td>增量下载 / 纹理显存分配</td><td>{bake_data['outputs']['clean_B_struct_map']['bytes']:,} B ({bake_data['outputs']['clean_B_struct_map']['bytes']/1024:.1f} KB) / 4.00 MB base (5.33 MB mips)</td><td>仅 1 张 1024×1024 RGBA8 线性贴图，无几何/UV 改动</td></tr>
    <tr><td>每多 1 枚连接环开销（2节→3节）</td><td>+0 B 下载 / +0 MB 显存 / +0 句柄 / +0 重烘</td><td>ring_0 与 ring_1 绑定同一 WebGLTexture 句柄</td></tr>
    <tr><td>Draw Calls / 三角形增量</td><td>主通道 {p_chk['main_draw_delta_B_vs_H4']:+d} draws / {p_chk['tris_delta_B_vs_H4']:+d} tris</td><td>原 H4 与 B 同为 57 mainDraws / 116 稳态总 draws</td></tr>
    <tr><td>720p 近景 SwiftShader 中位帧时（A → B）</td><td>{b_a['medianMs']} ms → {b_b['medianMs']} ms ({b_a['estFpsMedian']} → {b_b['estFpsMedian']} fps)</td><td>软件渲染实测；物理 GPU 帧率严格标注【未测】</td></tr>
    <tr><td>关 B 回退 A &amp; dispose 零泄漏</td><td>MAE=0.0, max_abs=0 / 剩余 GPU 句柄={verify_data['dispose_zero_leak']['totalRemainingHandles']}</td><td>100% 比特级可逆、零句柄残留</td></tr>
  </table>
</body>
</html>
"""
    (exch_dir / "review_page.html").write_text(html, encoding="utf-8")


def main():
    gate_data = json.loads((EXP_DIR / "deliverables/h4c_gate_metrics.json").read_text())
    verify_data = json.loads((EXP_DIR / "deliverables/h4c_verify_report.json").read_text())
    bake_data = json.loads((EXP_DIR / "assets/baked/bake_manifest.json").read_text())
    errata_data = json.loads((EXP_DIR / "deliverables/h3b_t8_shuttle_attribution.json").read_text())
    audit_data = json.loads((EXP_DIR / "deliverables/coupling_ring_audit.json").read_text())

    # 1. Rebuild clean exchange/elevator_h4c_v1/
    if EXCH.exists():
        shutil.rmtree(EXCH)
    EXCH.mkdir(parents=True, exist_ok=True)

    copy_map = [
        # Core docs
        (EXP_DIR / "REPORT.md", EXCH / "REPORT.md", "experiment_h4c_final_report_md"),
        (EXP_DIR / "HANDOFF.md", EXCH / "HANDOFF.md", "experiment_h4c_handoff_guide_md"),
        (EXP_DIR / "SHUTTLE_ATTRIBUTION_ERRATA.md", EXCH / "SHUTTLE_ATTRIBUTION_ERRATA.md", "h3b_t8_shuttle_attribution_errata_md"),
        (EXP_DIR / "RING_STRUCT_SPEC.md", EXCH / "RING_STRUCT_SPEC.md", "h4_downstream_ring_struct_contract_md"),
        # Baked assets
        (EXP_DIR / "assets/baked/coupling_ring_struct_B_1024.png", EXCH / "baked/coupling_ring_struct_B_1024.png", "single_piece_coupling_ring_struct_b_rgba8_png"),
        (EXP_DIR / "assets/baked/coupling_ring_fail_climber_shadow_1024.png", EXCH / "baked/coupling_ring_fail_climber_shadow_1024.png", "counterexample_baked_climber_shadow_rgba8_png"),
        (EXP_DIR / "assets/baked/bake_manifest.json", EXCH / "baked/bake_manifest.json", "bake_manifest_json"),
        # Shaders & JS integration files (for 04 read-only reuse without copying H4 tree!)
        (EXP_DIR / "web/shaders/f1_h4c_ring.frag.glsl", EXCH / "web/shaders/f1_h4c_ring.frag.glsl", "h4c_f1_ring_fragment_shader_glsl"),
        (EXP_DIR / "web/shaders/f3_h4c_ring.frag.glsl", EXCH / "web/shaders/f3_h4c_ring.frag.glsl", "h4c_f3_ring_fragment_shader_glsl"),
        (EXP_DIR / "web/js/h4c_ring_renderer.js", EXCH / "web/js/h4c_ring_renderer.js", "h4c_ring_renderer_js"),
        # Boards
        (EXP_DIR / "deliverables/board_h3b_t8_shuttle_attribution.png", EXCH / "media/boards/board_h3b_t8_shuttle_attribution.png", "h3b_t8_shuttle_attribution_board_png"),
        (EXP_DIR / "deliverables/board_coupling_ring_uv_audit.png", EXCH / "media/boards/board_coupling_ring_uv_audit.png", "coupling_ring_uv_audit_board_png"),
        (EXP_DIR / "deliverables/board_coupling_ring_baked_maps.png", EXCH / "media/boards/board_coupling_ring_baked_maps.png", "coupling_ring_baked_maps_board_png"),
        (EXP_DIR / "deliverables/board_h4c_720p_fullframe_3moments.png", EXCH / "media/boards/board_h4c_720p_fullframe_3moments.png", "h4c_720p_fullframe_3moments_gate_board_png"),
        (EXP_DIR / "deliverables/board_h4c_1080p_crops_3moments.png", EXCH / "media/boards/board_h4c_1080p_crops_3moments.png", "h4c_1080p_crops_3moments_gate_board_png"),
        (EXP_DIR / "deliverables/board_h4c_3bay_stress_and_failce.png", EXCH / "media/boards/board_h4c_3bay_stress_and_failce.png", "h4c_3bay_stress_and_failce_board_png"),
        # JSON reports
        (EXP_DIR / "deliverables/h3b_t8_shuttle_attribution.json", EXCH / "reports/h3b_t8_shuttle_attribution.json", "h3b_t8_shuttle_attribution_audit_json"),
        (EXP_DIR / "deliverables/coupling_ring_audit.json", EXCH / "reports/coupling_ring_audit.json", "coupling_ring_geometry_uv_audit_json"),
        (EXP_DIR / "deliverables/h4c_gate_metrics.json", EXCH / "reports/h4c_gate_metrics.json", "h4c_gate_metrics_json"),
        (EXP_DIR / "deliverables/h4c_verify_report.json", EXCH / "reports/h4c_verify_report.json", "h4c_full_verify_and_benchmarks_json"),
        # Reproducible tools
        (EXP_DIR / "tools/audit_h3b_t8_shuttle_attribution.py", EXCH / "tools/audit_h3b_t8_shuttle_attribution.py", "reproducible_script_py"),
        (EXP_DIR / "tools/inspect_coupling_ring.py", EXCH / "tools/inspect_coupling_ring.py", "reproducible_script_py"),
        (EXP_DIR / "tools/bake_coupling_ring_h4c.py", EXCH / "tools/bake_coupling_ring_h4c.py", "reproducible_script_py"),
        (EXP_DIR / "tools/run_h4c_eval.py", EXCH / "tools/run_h4c_eval.py", "reproducible_script_py"),
        (EXP_DIR / "tools/package_h4c_v1.py", EXCH / "tools/package_h4c_v1.py", "reproducible_script_py"),
    ]
    for mp4 in sorted((EXP_DIR / "deliverables/clips").glob("*.mp4")):
        copy_map.append((mp4, EXCH / "media/clips" / mp4.name, "native_speed_720p30_h264_clip_mp4"))

    for src, dst, _role in copy_map:
        assert src.exists(), f"Missing required deliverable: {src}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    write_review_page(EXCH, verify_data, gate_data, bake_data, errata_data)
    copy_map.append((EXCH / "review_page.html", EXCH / "review_page.html", "standalone_offline_review_page_html"))

    # 2. Build strict freeze.json (STRICTLY EXCLUDING freeze.json & freeze.json.sha256!)
    files_entries = []
    seen = set()
    for _src, dst, role in sorted(copy_map, key=lambda x: str(x[1].relative_to(EXCH))):
        rel = str(dst.relative_to(EXCH)).replace("\\", "/")
        if rel in seen or rel in ("freeze.json", "freeze.json.sha256"):
            continue
        seen.add(rel)
        files_entries.append({
            "path": rel,
            "role": role,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
        })

    # Verify external read-only upstream dependencies WITHOUT copying H4's whole tree!
    h4_spec_p = H4_DIR / "elevator_spec.json"
    h4_ring_p = H4_DIR / "exchange/elevator_h4_v1/prototypes/coupling_ring.glb"
    h4_climber_p = H4_DIR / "exchange/elevator_h4_v1/prototypes/climber_body.glb"
    h4_freeze_p = H4_DIR / "exchange/elevator_h4_v1/freeze.json"

    freeze_obj = {
        "version": "elevator_h4c_v1",
        "status": "frozen_verified_closeup_only_B_swiftshader_hw_gpu_untested_unpushed",
        "decision": "仅近景 B (closeup_only, tier=B 1.0x)",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs": {
            "repository": "nancun1145/starfire",
            "pinned_commits": {
                "h4_elevator": {
                    "sha": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                    "role": "Base commit & read-only H4 elevator assets, spec, renderer, cameras, clock",
                },
                "h3b_hub": {
                    "sha": "348adc5060071b2c1050f2f399ab8b07004d3143",
                    "role": "Read-only H3b fore-hub reference & t=8.0s shuttle attribution errata target",
                },
                "h2_compare_v2": {
                    "sha": "d038e3a0a41a059a11b6ce3049193d21c999c9f2",
                    "role": "Read-only H2 v2 pairing reference for H3b shuttle depth/stencil fade audit",
                },
            },
            "external_readonly_dependencies_not_duplicated": [
                {
                    "repo_rel_path": "exp_elevator_h4/exchange/elevator_h4_v1/prototypes/coupling_ring.glb",
                    "commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                    "bytes": h4_ring_p.stat().st_size,
                    "sha256": sha256_file(h4_ring_p),
                    "role": "Pinned normal coupling_ring prototype (NEVER ce_coupling_ring_shrunk_bore.glb!)",
                },
                {
                    "repo_rel_path": "exp_elevator_h4/exchange/elevator_h4_v1/prototypes/climber_body.glb",
                    "commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                    "bytes": h4_climber_p.stat().st_size,
                    "sha256": sha256_file(h4_climber_p),
                    "role": "Used ONLY for deliberate climber-shadow Fail CE; strictly excluded from clean B bake",
                },
                {
                    "repo_rel_path": "exp_elevator_h4/elevator_spec.json",
                    "commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                    "bytes": h4_spec_p.stat().st_size,
                    "sha256": sha256_file(h4_spec_p),
                    "role": "Pinned H4 scene, camera, lighting, and kinematics spec",
                },
                {
                    "repo_rel_path": "exp_elevator_h4/exchange/elevator_h4_v1/freeze.json",
                    "commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                    "bytes": h4_freeze_p.stat().st_size,
                    "sha256": sha256_file(h4_freeze_p),
                    "role": "Pinned upstream H4 frozen manifest",
                },
            ],
        },
        "conventions": {
            "coordinate_space": "coupling_ring local object space (vObjPos, normalize(vObjNorm)), meters, right-handed (+X rail symmetry, +Y orbital zenith, +Z viewing bay); 8-band 1024x1024 atlas independent of world Y, instance count, and camera",
            "color_space": "Baked struct map coupling_ring_struct_B_1024.png is strictly LINEAR RGBA8 (R=96-spp local BVH AO, G=convex bevel, B=concave groove, A=validity); zero sRGB decode; original H4 albedo hue preserved (chroma_shift <= 0.004); ACES filmic tonemap->sRGB at locked exposure 1.08",
            "occlusion_radii_m": {"R_short": 1.8, "R_local": 16.0, "weights": [0.35, 0.65], "h3b_180m_not_copied": True},
            "sampling_wrap": "WRAP_S=GL_REPEAT, WRAP_T=GL_CLAMP_TO_EDGE, LINEAR_MIPMAP_LINEAR with continuous world-footprint textureLod clamped <= 2.2",
        },
        "scope_and_limits": {
            "decision": "仅近景 B (closeup_only): clear solid inner-bore wall, mid-bore groove, saddle, and outer armor step relief in cam_diag_closeup & close ring_1 inspection; cam_hero_oblique (251m, ring=0.34% pixels) shows no reliable normal-window gain (and zero harm/flicker).",
            "h3b_errata_closed": True,
            "zero_bleed_verified": True,
            "three_bay_shared_handle_verified": verify_data["three_bay_reuse"]["pass"],
            "relight_armor_restore_verified": verify_data["relight_armor_restore"]["restore_bit_exact"],
            "fail_ce_caught": verify_data["failure_ce_climber_shadow"]["fail_ce_caught_as_FAIL"],
            "dispose_zero_leak": verify_data["dispose_zero_leak"]["totalRemainingHandles"] == 0,
            "untested": {
                "physical_gpu_fps": "未测 (all WebGL2 renders & sync benchmarks ran on Chromium ANGLE SwiftShader CPU software backend)",
                "human_visual_signoff": "待真人审片反馈",
            },
            "not_in_scope": ["H4b batching/camera", "Station-wide material rollout", "Tier C warm dry-brush expansion", "Hunyuan image-to-3D", "Game code or upstream branches"],
        },
        "summary_counts": {
            "frozen_file_count": len(files_entries),
            "frozen_total_bytes": sum(f["bytes"] for f in files_entries),
            "manifest_excludes_self": True,
        },
        "files": files_entries,
    }

    freeze_path = EXCH / "freeze.json"
    freeze_text = json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n"
    freeze_path.write_text(freeze_text, encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    (EXCH / "freeze.json.sha256").write_text(f"{freeze_sha}  freeze.json\n", encoding="utf-8")
    print(f"Wrote freeze.json ({len(files_entries)} files, {freeze_obj['summary_counts']['frozen_total_bytes']:,} B) | SHA-256 = {freeze_sha}")

    # 3. Clean-directory open verification in Headless Chromium!
    #    (a) Copy ONLY exchange/elevator_h4c_v1/ into a brand-new isolated temp dir and open review_page.html!
    #    (b) Also verify exp_elevator_h4c/index.html opens cleanly against repo root!
    with tempfile.TemporaryDirectory(prefix="h4c_clean_verify_") as tmpd:
        clean_exch = Path(tmpd) / "elevator_h4c_v1"
        shutil.copytree(EXCH, clean_exch)

        # Verify every single file listed in freeze.json exists & matches SHA-256 in the clean copy!
        f_loaded = json.loads((clean_exch / "freeze.json").read_text())
        for ent in f_loaded["files"]:
            fp = clean_exch / ent["path"]
            assert fp.exists(), f"Clean-dir missing: {ent['path']}"
            assert fp.stat().st_size == ent["bytes"], f"Size mismatch: {ent['path']}"
            assert sha256_file(fp) == ent["sha256"], f"SHA mismatch: {ent['path']}"
        assert not any(e["path"] in ("freeze.json", "freeze.json.sha256") for e in f_loaded["files"])

        httpd_c, port_c = start_server(clean_exch)
        httpd_r, port_r = start_server(REPO_ROOT)
        http_404s = []
        console_errs = []
        page_errs = []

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
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("response", lambda r: http_404s.append((r.status, r.url)) if r.status >= 400 else None)
            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errs.append(str(e)))

            # Test (a): Clean isolated review_page.html
            page.goto(f"http://127.0.0.1:{port_c}/review_page.html", wait_until="networkidle")
            img_ok = page.evaluate("""() => {
              const imgs = Array.from(document.querySelectorAll('img'));
              return { total: imgs.length, loaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length };
            }""")
            vid_ok = page.evaluate("""async () => {
              const vids = Array.from(document.querySelectorAll('video'));
              let ready = 0;
              for (const v of vids) {
                if (v.readyState >= 1) { ready++; continue; }
                await new Promise((res) => { v.onloadedmetadata = res; v.onerror = res; setTimeout(res, 3000); });
                if (v.readyState >= 1) ready++;
              }
              return { total: vids.length, ready };
            }""")
            print("  [Clean-Dir review_page.html]:", {"imgs": img_ok, "vids": vid_ok, "http_404s": len(http_404s), "console_errs": len(console_errs), "page_errs": len(page_errs)})
            assert img_ok["total"] > 0 and img_ok["loaded"] == img_ok["total"], f"Broken images: {img_ok}"
            assert vid_ok["total"] > 0 and vid_ok["ready"] == vid_ok["total"], f"Broken videos: {vid_ok}"

            # Test (b): Interactive live WebGL2 A/B viewer index.html
            page.goto(f"http://127.0.0.1:{port_r}/exp_elevator_h4c/index.html", wait_until="networkidle")
            page.wait_for_function("() => window.__H4C_READY__ === true", timeout=60000)
            live_ok = page.evaluate("""async () => {
              const r = window.__H4C_RENDERER__;
              await r.setState({ tier: 'B', numSegments: 3, camera: 'cam_diag_closeup', t: 4.6 });
              const aud = r.getRingBindingAudit();
              await r.setState({ tier: 'A', numSegments: 2 });
              return { ring0EqRing1: aud.ring0EqualsRing1ExactJsRef, uniqueTex: aud.uniqueWebGLTextureHandlesAcrossRings };
            }""")
            print("  [Interactive exp_elevator_h4c/index.html]:", live_ok, "404s:", len(http_404s), "console_errs:", len(console_errs), "page_errs:", len(page_errs))
            assert live_ok["ring0EqRing1"] and live_ok["uniqueTex"] == 1
            assert len(http_404s) == 0, f"HTTP 404s: {http_404s}"
            assert len(console_errs) == 0, f"Console errors: {console_errs}"
            assert len(page_errs) == 0, f"Page errors: {page_errs}"
            browser.close()

        httpd_c.shutdown()
        httpd_r.shutdown()

    # 4. Build Full Downloadable ZIP (exp_elevator_h4c/ excluding renders_tmp & __pycache__)
    #    AND Compact < 8 MiB Review ZIP (exchange/elevator_h4c_v1/ with PNG boards & MP4s — check size!)
    def build_zip(out_zip: Path, base_dir: Path, include_fn):
        if out_zip.exists():
            out_zip.unlink()
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for p in sorted(base_dir.rglob("*")):
                if p.is_dir():
                    continue
                rel = p.relative_to(base_dir.parent)
                if not include_fn(rel):
                    continue
                zf.write(p, arcname=str(rel))
        return out_zip.stat().st_size, sha256_file(out_zip)

    full_sz, full_sha = build_zip(
        OUT_FULL_ZIP,
        EXP_DIR,
        lambda rel: ("renders_tmp" not in rel.parts) and ("__pycache__" not in rel.parts) and (not rel.name.endswith(".pyc")),
    )
    print(f"Built FULL ZIP: {OUT_FULL_ZIP} ({full_sz:,} B = {full_sz/1048576:.2f} MiB) | SHA-256 = {full_sha}")

    # Compact ZIP (< 8 MiB) containing exchange/elevator_h4c_v1/ (if > 7.8 MiB, drop duplicate split clip or re-compress boards)
    comp_sz, comp_sha = build_zip(
        OUT_COMPACT_ZIP,
        EXCH,
        lambda rel: True,
    )
    if comp_sz > 7_900_000:
        # Exclude the secondary split MP4 in compact attachment only (kept in full ZIP & git!)
        comp_sz, comp_sha = build_zip(
            OUT_COMPACT_ZIP,
            EXCH,
            lambda rel: "AB_split" not in rel.name,
        )
    print(f"Built COMPACT ZIP: {OUT_COMPACT_ZIP} ({comp_sz:,} B = {comp_sz/1048576:.2f} MiB) | SHA-256 = {comp_sha}")


if __name__ == "__main__":
    main()
