# 星火 04 · H4b 从十节远景跟到穿环近景（T8 扩尺验证）交接与复跑手册（HANDOFF）

## 1. 交付定位、分支与非重复依赖契约

- **实验编号**：`H4b` / 技术编号 `T8` 扩尺验证（目录 `exp_elevator_h4b/`）
- **拟用分支**：`exp/elevator-h4b`（自 H4 固定提交 `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` 独立派生，仅新增 `exp_elevator_h4b/`，上游 `exp_elevator_h4/` 严格只读）
- **正式冻结交接目录**：`exp_elevator_h4b/exchange/elevator_h4b_v1/`（含 `freeze.json` 与 `freeze.json.sha256`）
- **零二进制整树复制原则**：
  - `exp_elevator_h4b/` **不复制** H4 的 9 个 `.glb` 网格与 3 张公共贴图，而是直接以固定相对路径引用同仓库只读目录 `../exp_elevator_h4/assets/...`。
  - 全部 14 项上游固定依赖（`exp_elevator_h4/elevator_spec.json`、`exp_elevator_h4/exchange/elevator_h4_v1/freeze.json`、9 个 GLB、3 张公共贴图）的提交 SHA、相对路径、字节数与 SHA-256 均已锁定在 `elevator_h4b_spec.json` 与 `exchange/elevator_h4b_v1/freeze.json` 的 `inputs` 字段中，并由 `tools/verify_h4b_geometry.py` 与 `tools/build_h4b_boards_and_freeze.py` 实测核验。
- **硬件真机边界**：本轮全部实时渲染与基准数据均在无物理 GPU 的云端 Linux VM（Headless Chromium + ANGLE Vulkan SwiftShader 软件后端）完成，**真实硬件 GPU 帧率严格留空 / 标为 `未测`**，视觉主观结论标为 `待真人反馈`。

---

## 2. 干净目录启动交互式 WebGL2 播放器

### 2.1 在仓库根目录（或解压后的同级目录）启动服务

`web/serve.py` 以仓库根为静态根，自动挂载 `/exp_elevator_h4b/*` 与只读 `/exp_elevator_h4/assets/*`：

```bash
python3 exp_elevator_h4b/web/serve.py --host 127.0.0.1 --port 8140
```

若将 `exp_elevator_h4b/` 单独移至任意目录运行，可通过 `--h4-dir` 显式指向只读 `exp_elevator_h4/` 路径：

```bash
python3 exp_elevator_h4b/web/serve.py --host 127.0.0.1 --port 8140 --h4-dir /path/to/exp_elevator_h4
```

在支持 WebGL2 的本地桌面浏览器打开：

```text
http://127.0.0.1:8140/exp_elevator_h4b/web/index.html
```

### 2.2 交互页面主要能力

- **规模切换（零额外下载）**：一键切换 `2 Seg (96 m)` / `3 Seg (144 m)` / `10 Seg (480 m)`，保留 `seg_0 [-48, 0]`、`seg_1 [0, +48]`、`ring_0 @ y=0` 与攀爬器 `-28 → +28 m`（56 m 行程）世界位置完全不变，切回 2 节无资源残留。
- **A / B / C 渲染路径与裁剪开关**：
  - `A Legacy`：原 H4 逐实例提交（10 节主通道 `113` Draw + 全局阴影 `113` Draw）。
  - `B Instanced`：按 `(prototypeId, primitiveIndex)` 硬件实例化合批（`drawElementsInstanced`，10 节主通道与阴影通道均降至 `20` Draw，与 A 像素完全一致 `max_rgb_diff = 0`）。
  - `C Inst+Local`：在 B 基础上增加 2048² 纹素对齐近车独立阴影级联（`±28 m`，`2.73 cm/texel`，距车 `180 m → 110 m` 平滑 C2 过渡，远景自动跳过零开销，全局阴影始终保留）。
  - `Gribb-Hartmann Frustum Culling`：独立控制主通道视锥裁剪开关（全局阴影始终保留全部 43 个投射实例，避免裁掉画外投射阴影）。
- **单程 10 秒连续运镜与防瞬移播放**：
  - 预设 `Scale Tracking Rail (10s Far → Mid → Close)` 复用原 10.0 s / 30 fps 曲线，`0..1.4 s` 十节总览 + 母星弧度 → `1.4..3.6 s` 对数径距推进跟车 → `4.3..5.1 s` 穿环近景（约 `4.6 s` 先被下沿遮挡、`4.8 s` 自开孔露头）→ `9.2..10.0 s` 夹紧停稳于 `+28.0 m`（零末帧瞬移，需显式点击 `Reset (t=0)` 复位）。
  - 另含 6 个诊断与对照机位（`10-Seg Overview`、`Mid Follow`、`Ring Close-up`、`Roller Macro`、`Rear Diag`、`H4 Hero`）与鼠标拖拽旋转/滚轮缩放/三维实例拾取。
- **中段换甲验证与可检出负例注入**：
  - `Swap Mid seg_5 → Ochre`：单独替换中间 `seg_5`（`y ∈ [192, 240] m`）为赭金检修甲，复原即销毁零引用原型。
  - `CE-B1: Instancing Bleed Bug`：注入经典批次串色错误（按 `partGroup` 而非 `prototypeId` 合批导致 10 节全变赭金）。
  - `CE-G1: Upper Joint_5 Misaligned`：在 `joint_5`（`y = +240 m`）注入 `dx = +0.65 m, 3.5°` 错位倾角。
  - `CE-1: Shrunk Ring_0 Bore`：保留 H4 缩口连接环（`R_bore = 3.60 m`）穿模负例。

---

## 3. 离线审片入口（零服务器、零外链）

直接将 `exp_elevator_h4b/exchange/elevator_h4b_v1/` 拷至本地并用浏览器双击打开：

```text
exchange/elevator_h4b_v1/review_page.html
```

内含全部相对路径图片（12 帧分镜小图、4 张高清对比拼板、5 张 1080p 代表帧、负例与交互 UI 截屏）、2 支 H.264 30 fps 原速视频、实测成本矩阵与独立报告链接；已实测 `file://` 打开零报错、零外部网络请求。

---

## 4. 完整复跑命令（Clean Reproduction）

环境要求：Python 3.12+、`Pillow`、`playwright`（附 Chromium）、`av`（PyAV 含 `libx264`）、Node.js 22+。在 `exp_elevator_h4b/` 目录依次执行：

```bash
# 1. 上游 14 项依赖 SHA-256 核验、2/3/10 节几何/9 接头/BVH 净空/10s 运镜与 CE-G1/CE-1/CE-B1 审计
python3 tools/verify_h4b_geometry.py

# 2. 自动化 WebGL2 QA（A/B 零差、seg_5 隔离与 2 轮复原、CE-B1/CE-G1 拦截、1080p 远/中/近截帧、严格串行 SwiftShader 基准与零泄漏销毁）
python3 tools/run_h4b_qa.py --port 8144

# 3. 录制 10 秒 720p 无字幕原片 + Mode B/C 阈值切换短片并执行独立 PyAV 解码测速
#    （在慢速 CPU SwiftShader 环境可加 --frame-cache-dir <tmp> --max-new-frames 150 分块续传）
python3 tools/capture_h4b_videos.py --port 8146

# 4. 生成 4 张高清视觉对比拼板、离线 review_page.html 与正式冻结清单 freeze.json / .sha256
python3 tools/build_h4b_boards_and_freeze.py
```

---

## 5. 冻结包与外部依赖校验命令

```bash
cd exp_elevator_h4b/exchange/elevator_h4b_v1
sha256sum -c freeze.json.sha256

python3 - <<'PY'
import hashlib, json
from pathlib import Path

ex_root = Path(".")
repo_root = ex_root.resolve().parents[2]
m = json.loads((ex_root / "freeze.json").read_text(encoding="utf-8"))

# 1. 核验包内全部冻结文件（清单自身已排除）
for e in m["files"]:
    p = ex_root / e["path"]
    assert p.is_file(), f"Missing frozen file: {e['path']}"
    data = p.read_bytes()
    assert len(data) == e["bytes"] and hashlib.sha256(data).hexdigest() == e["sha256"]

# 2. 核验上游只读依赖（零整树复制）
deps = m["inputs"]["external_read_only_dependencies"]
for d in deps:
    p = repo_root / d["path"]
    assert p.is_file(), f"Missing upstream dep: {d['path']}"
    data = p.read_bytes()
    assert len(data) == d["bytes"] and hashlib.sha256(data).hexdigest() == d["sha256"]

print(f"ALL VERIFIED OK: {len(m['files'])} frozen files + {len(deps)} upstream H4 read-only deps match exact SHA-256")
PY
```
