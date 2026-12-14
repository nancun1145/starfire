# 星火 04 · H4 太空电梯第一段（T8）交接与复跑手册（HANDOFF）

## 1. 交付定位与边界

- **实验编号**：`H4` / 技术编号 `T8`（`exp_elevator_h4/`）
- **拟用分支**：`exp/elevator-h4`（自 `d038e3a0a41a059a11b6ce3049193d21c999c9f2` 独立派生，上游只读，不修改游戏主干及其他实验目录）
- **正式交接冻结目录**：`exp_elevator_h4/exchange/elevator_h4_v1/`（含 `freeze.json` 与 `freeze.json.sha256`）
- **支持范围（本段严格边界）**：
  - 仅覆盖轨道端局部可扩建导向段：标准段核心骨架（含主缆、双侧导轨与 4 个外甲挂点）、可替换侧外甲（`cladding_bone_ceramic_v1` / `cladding_ochre_service_v1`）、加强开孔连接环（`coupling_ring`）与 1 台攀爬器（`climber_body` + 4 组零滑移 6 辐导向轮 `climber_roller_wheel` + 8 片对置制动钳块 `climber_brake_pad`）。
  - 主碳纳米管缆带在 `-Y`（母星弧面方向）与 `+Y`（深空轨道方向）连续延伸至画外（`y ∈ [-900, +900] m`），明确体现局部轨道设施，而非落地钢塔。
  - **不包含**：地表站、全长电梯、配重、完整 L0 UI、发电模块、太空港、戴森环、时代过场与施工特效。
- **硬件真机说明**：云端执行环境无物理 GPU，全部实时渲染帧时均来自 Headless Chromium + ANGLE SwiftShader 软件渲染；**真实 GPU 性能标为 `未测`**，审片主观结论标为 `待真人反馈`。

---

## 2. 快速启动：独立交互式 WebGL2 播放器

新样片完全自包含，仅依赖 `exp_elevator_h4/` 内的资产与脚本，无需挂载 `exp_orbit_h2a` 或 `exp_orbit_h2b` 等外部目录。

### 2.1 在干净目录启动本地服务

```bash
cd exp_elevator_h4
python3 web/serve.py --host 127.0.0.1 --port 8128
```

然后在支持 WebGL2 的本地桌面浏览器打开：

```text
http://127.0.0.1:8128/web/index.html
```

### 2.2 交互页面主要功能

- **单程播放与防瞬移控制**：
  - `Play Single Trip` / `Pause`：按米制弧长驱动单程 `10.00 s`（`0.00..0.40 s` 夹紧驻停 → `0.40..9.20 s` C2 五次 S 曲线加/巡/减速并穿环 → `9.20..10.00 s` 夹紧停稳驻留；末帧自动停止，**严禁瞬移冒充循环**）。
  - `Reset to Start (t=0)`：显式单独复位。
  - 时间轴滑块支持任意正向/反向拖拽与暂停复现（状态确定性 `max_rgb_diff = 0`）。
- **5 组预设相机 + 自由轨控**：
  - `Hero Oblique`（主斜侧镜头，含母星弧面与变更一 `seg_2` 完整余量）
  - `Ring Close-up`（俯视连接环真实八角开孔与导轨接缝）
  - `Roller Macro`（随车追踪 `+X` 内走廊，零遮挡近看 6 辐导向轮贴轨旋转与制动钳松夹）
  - `Rear Diag`（背侧 3D 完整度与真实开孔遮挡验证）
  - `Ext Seg_2`（变更一新增 `seg_2` 与 `ring_1` 试驶专属高位镜头）
  - 支持画布拖拽旋转、滚轮缩放、点击三维实例拾取（Ray-AABB）与双击复位视角。
- **着色、光照与诊断探针**：
  - `Clay (Untextured)`、`F1 Painterly`、`F1+F3 Object Brushstroke`、`F3 Close-up Auto`
  - `Default Sun` ↔ `Relight Stress`（世界空间太阳换向，同步联动母星昼夜线、阴影贴图与实体锁定笔触）
  - `Normal` / `UV Checker` / `Part Mask`
- **三项单变量变更与两例可检出负例**：
  - 一键从同一基准切换 `Change 1 (+1 Segment seg_2 + ring_1)` + `Run seg_2 Trial (+28 -> +72m)`、`Change 2 (Swap seg_1 Cladding -> Ochre)`、`Change 3 (Relocate Stop +28 -> +14m)`，以及 `Baseline (2 Seg, Bone, +28m)` 干净复原（复原自动释放零引用原型，无句柄与显存滞留）。
  - 负例注入开关：`CE1: Shrunk Ring Bore (3.6m)`、`CE2: Misaligned Rail (+0.65m, 3.5deg)`。

---

## 3. 离线审片入口（无需启动服务器）

将 `exp_elevator_h4/exchange/elevator_h4_v1/` 完整拷贝或解压到本地后，直接用浏览器双击打开：

```text
exchange/elevator_h4_v1/review_page.html
```

- 全部图片、4 张高清视觉对比拼板、概念原画、尺寸接口蓝图与 3 段 1280×720 30 fps H.264 视频均使用相对路径（`./media/...`、`./concept/...`），无任何外部 CDN 或跨目录依赖。
- 包含完整交互式灯箱放大查看与实测指标表格。

---

## 4. 从零完整复跑命令（Clean Reproduction Pipeline）

运行环境要求：Python 3.12+、`Pillow`、`playwright`（附 Chromium）、`av`（PyAV，内置 `libx264`）、Node.js 22+（用于与 Python 独立核对 `elevator_math.js` 一致性）。

在 `exp_elevator_h4/` 目录下按顺序执行：

```bash
# 1. 重绘二维尺寸与接口蓝图（Concept-First 接口契约）
python3 tools/draw_interface_blueprint.py

# 2. 确定性重生成全部程序化 PBR 贴图、9 个 GLB 2.0 原型与基准实例表
python3 tools/generate_elevator_assets.py

# 3. 独立 GLB 二进制解析、三维 BVH 包络净空、运动学一致性与 CE1/CE2 负例检测
python3 tools/verify_elevator_geometry.py

# 4. 完整自动化 QA（素色穿环、F1/F3 对比、日照换向、三项变更×2轮复原、严格串行 SwiftShader 测速与零泄漏销毁）
python3 tools/run_elevator_qa.py --port 8134

# 5. 录制 3 段 10 秒 30 fps 1280x720 无字幕原片并运行独立 PyAV H.264 解码测速
python3 tools/capture_elevator_videos.py --port 8136

# 6. 合成 4 张视觉对比拼板、生成离线 review_page.html 并冻结 exchange/elevator_h4_v1/（输出 freeze.json 与 .sha256）
python3 tools/build_elevator_boards_and_freeze.py
```

---

## 5. 冻结清单校验方法

验证 `freeze.json` 自身哈希与全部冻结文件 SHA-256：

```bash
cd exp_elevator_h4/exchange/elevator_h4_v1
sha256sum -c freeze.json.sha256

python3 - <<'PY'
import hashlib, json
from pathlib import Path

root = Path(".")
manifest = json.loads((root / "freeze.json").read_text(encoding="utf-8"))
for entry in manifest["files"]:
    p = root / entry["path"]
    assert p.exists(), f"Missing: {entry['path']}"
    data = p.read_bytes()
    assert len(data) == entry["bytes"], f"Size mismatch: {entry['path']}"
    h = hashlib.sha256(data).hexdigest()
    assert h == entry["sha256"], f"Hash mismatch: {entry['path']}"
print(f"VERIFIED OK: {len(manifest['files'])} files match freeze.json (version={manifest['version']}, status={manifest['status']})")
PY
```

---

## 6. 核心文件清单索引

| 路径 | 角色说明 |
|---|---|
| `deliverables/concept/elevator_h4_concept_hero.jpg` | 先行概念原画（主斜侧构图：母星弧面 + 连续主缆 + 双节桁架 + 八角连接环 + 攀爬器） |
| `deliverables/concept/elevator_h4_concept_roller_detail.jpg` | 先行概念原画（近景机构：6 辐导向轮贴轨 + 对置制动钳 + 开孔连接环） |
| `deliverables/concept/CONCEPT_DECISIONS.md` | 概念冻结决策（剪影、负空间、配色、反推尺寸及运动学造型修正记录） |
| `deliverables/concept/dimension_interface_diagram.png` | 1:1 米制尺寸与接口蓝图（立面接口、横截面净空、滚轮/钳块细部） |
| `elevator_spec.json` | 单一事实源参数规范（坐标系、材质、9 原型几何契约、5 相机、双日照、行程与三项变更） |
| `assets/meshes/*.glb` | 9 个独立可查看的 glTF 2.0 二进制原型（含内嵌 PNG PBR 贴图与 CE1 缩口负例） |
| `assets/instance_table_baseline.json` | 基准 19 实例装配表与三项变更增量定义 |
| `web/index.html` + `web/serve.py` | 独立可启动 WebGL2 实时播放器与本地静态服务 |
| `web/js/elevator_{math,loader,renderer,app}.js` | 运动学求解、GLB 加载、按需原型缓存/释放、三维拾取与 HUD 控制器 |
| `web/shaders/*.glsl` | 公共顶点、母星光线球体、素色 Clay、F1 绘画与物体空间 F3 笔触着色器 |
| `deliverables/elevator_geometry_audit.json` | 独立几何/净空/包络/CE1/CE2 审计报告（`overall_pass: true`） |
| `deliverables/elevator_qa_report.json` | 完整 QA、2 轮复原零滞留与严格串行 SwiftShader 性能报告（20/20 PASS） |
| `deliverables/videos/*.mp4` + `video_manifest.json` | 3 段 10 秒 30 fps 720p 无字幕 H.264 原片及独立 PyAV 解码报告 |
| `deliverables/boards/board_01..04.png` | 4 张高清视觉对比拼板（概念→素色→F1/F3、穿环/滚轮/换向/720p vs 1080p、三项变更与复原、负例与修复） |
| `exchange/elevator_h4_v1/` | 正式冻结交接包（含 `review_page.html`、`freeze.json`、`freeze.json.sha256`） |
