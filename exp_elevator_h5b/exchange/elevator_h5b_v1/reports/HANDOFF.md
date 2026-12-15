# 星火 04 · 实时 3D ｜ H5b 交接与复现手册 (`HANDOFF.md`)

> **目标分支**：`exp/elevator-h5b`（从 H4d `e248d8eeb1046095da2cfc28f8657a604e52fd97` 派生，仅新增 `exp_elevator_h5b/`）  
> **交接目录**：`exp_elevator_h5b/exchange/elevator_h5b_v1/`  
> **上游零拷贝原则**：本分支未修改任何历史实验目录（`exp_elevator_h4` / `exp_elevator_h4b` / `exp_elevator_h4d`），且未在 `exp_elevator_h5b/` 中重复提交任何上游二进制模型、贴图或参考视频。

---

## 1. 两类入口严格区分（离线独立审片 vs 仓库根实时交互）

### 1.1 独立离线审片入口（无需网络、无需恢复上游、干净目录直接打开）

将 `exp_elevator_h5b/exchange/elevator_h5b_v1/` 整体拷出至任意独立目录即可离线审片：

- **主审片页**：`exchange/elevator_h5b_v1/review_page.html`（内置 5 组交互式 A/B 卷帘滑块、4 张高清审片拼版、3 段无字 720p30 WebGL2 录屏、远近坐标/时钟表与加载/回收账本，零外链）。
- **完整性校验**（在 `exchange/elevator_h5b_v1/` 目录内执行）：
  ```bash
  sha256sum -c freeze.json.sha256
  ```
- **包含文件结构**：
  - `review_page.html`：独立离线审片入口
  - `boards/`：4 张审片拼版（`board_01` 三帧对照 H5、`board_02` 两切点与真/展示模式、`board_03` 穿环/停靠/解耦时钟与 HUD、`board_04` 按需加载/慢网/CE-H5B-1 与基准表）
  - `clips/`：3 段无字 720p30 H.264 MP4 + `clip_manifest.json`
  - `frames/`：14 张交互滑块与压力测试关键实拍帧
  - `reports/`：`REPORT.md`、`HANDOFF.md`、`h5b_orbit_player_spec.json`、`h5b_inputs_audit.json`、`h5b_stage1_report.json`、`h5b_eval_report.json`
  - `freeze.json`（清单排除自身与 `.sha256`）及 `freeze.json.sha256`

### 1.2 仓库根实时可操作入口（需先只读恢复 H4c 与 H5 上游）

实时 WebGL2 播放器通过仓库根相对路径读取五个只读上游：
- 已存在于本分支仓库树中：`exp_elevator_h4/`（`d9bd17ee...`）、`exp_elevator_h4b/`（`cf17f76a...`）、`exp_elevator_h4d/`（`e248d8ee...`）
- 位于外部独立分支、须按只读方式提取（**不合并分支、不提交进本分支**）：
  - **H4c 单环**（`exp/elevator-h4c` @ `c73b071fcded3661580b9f635198a4b949b66d66`）— 提供 `coupling_ring_struct_B_1024.png`
  - **H5 参考**（`exp/elevator-h5` @ `f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`）— 仅用于自动输入审计与 Stage 1 参考对照

#### 步骤 A：只读恢复外部上游（提取到仓库外目录，保持工作区干净）

```bash
# 在仓库根目录执行（先确保远端引用已抓取）
git fetch origin exp/elevator-h4c exp/elevator-h5

mkdir -p ../upstream_refs/h4c_c73b071 ../upstream_refs/h5_f2287c4
git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071
git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4
```

#### 步骤 B：启动多挂载本地静态服务并打开实时播放器

```bash
python3 exp_elevator_h5b/web/serve.py \
  --host 127.0.0.1 --port 8160 \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c \
  --h5-dir  ../upstream_refs/h5_f2287c4/exp_elevator_h5
```

浏览器打开以下地址（本地复现机器上）：
- **H5b 统一三层实时播放器**：`http://127.0.0.1:8160/exp_elevator_h5b/web/index.html`
- **H4d 原版独立回退入口**：`http://127.0.0.1:8160/exp_elevator_h4d/web/index.html`（亦可通过 H5b 右侧 HUD 底部链接直达）
- **常用 URL 调试参数**：
  - 冷开直达近环穿越：`?tier=tier3_local&tLocal=4.8&ringMode=RingAuto`
  - 人为慢网测试（每资源 900 ms 延迟）：`?delay_ms=900`
  - 复现反例 `CE-H5B-1` 迟到加载抢镜：`?delay_ms=900&ceHijack=1`（或在 HUD 中勾选诊断开关）
  - 禁用故障图保护校验：`GET /exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png` 将固定返回 `HTTP 403`

---

## 2. 固定输入依赖表（5 个只读上游，37 项锁定校验）

| 上游目录 | 固定提交 SHA | 来源方式 | 本轮核心使用资产 |
| :--- | :--- | :--- | :--- |
| `exp_elevator_h4/` | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | 本分支历史树只读 | `planet_albedo_land.webp`、`f3_impasto_brush_512.png`、`diag_uv_checker_1024.png`、7 个主 GLB + 2 个可选/反例 GLB |
| `exp_elevator_h4b/` | `cf17f76a196b02902dd302636d5f070f745d43f7` | 本分支历史树只读 | `elevator_h4b_spec.json`、`assets/instance_table_10seg.json`、`web/js/elevator_h4b_{math,loader,renderer}.js` |
| `exp_elevator_h4c/` | `c73b071fcded3661580b9f635198a4b949b66d66` | 外部 `git archive` 只读 | `assets/baked/coupling_ring_struct_B_1024.png`（`322,516 B`）、标准版元数据；`coupling_ring_fail_climber_shadow_1024.png` 在服务端被强制 `403` 屏蔽 |
| `exp_elevator_h4d/` | `e248d8eeb1046095da2cfc28f8657a604e52fd97` | 本分支父提交只读 | `elevator_h4d_spec.json`、`web/js/elevator_h4d_renderer.js`、独立回退页 `web/index.html`、`exchange/elevator_h4d_v1/freeze.json` |
| `exp_elevator_h5/` | `f2287c4c03595564b7e9e4a31e2e83c40dddcf3d` | 外部 `git archive` 只读 | `h5_orbit_spec.json`、`h5_continuity_audit.json`、`tools/planet_ray_sphere_f64.py`、6 张同尺度/切点参考 PNG |

---

## 3. 全链路复现命令（按顺序执行）

先确认已安装 Python 依赖（`playwright` + Chromium、`pillow`、`av`），且已完成步骤 A 的只读上游提取：

```bash
# 1. 校验 37 项锁定输入、零复制与 float64 多尺度数学一致
python3 exp_elevator_h5b/tools/verify_h5b_inputs.py

# 2. 第一阶段：三帧与两处切镜对照 H5（25 列有效弧段 + 12/12 门控）
python3 exp_elevator_h5b/tools/run_h5b_eval.py --phase stage1

# 3. 第二阶段（先交互与压力 QA，再独享 CPU 跑严格串行基准）
python3 exp_elevator_h5b/tools/run_h5b_eval.py --phase stage2_checks
python3 exp_elevator_h5b/tools/run_h5b_eval.py --phase stage2_bench

# 4. 录制 3 段无字 720p30 实时 WebGL2 MP4 并执行独立 PyAV 解码审计（支持缓存续跑）
python3 exp_elevator_h5b/tools/capture_h5b_clips.py --clip all

# 5. 生成 4 张审片拼版、离线 review_page.html、freeze.json(.sha256) 并执行干净目录隔离核验
python3 exp_elevator_h5b/tools/build_h5b_boards_and_freeze.py --verify-clean-dir
```

---

## 4. 新增目录核心源码清单（`exp_elevator_h5b/`）

- `h5b_orbit_player_spec.json`：三层尺度、机位、切点、按需加载字节预算、解耦任务 ID 与反例规范
- `web/serve.py`：6 挂载只读本地静态服务（内置禁用故障图 HTTP 403 与 `?delay_ms=` 慢网模拟）
- `web/shaders/planet_orbit_h5b.frag.glsl`：float64 预归约解析球面母星、大气边缘、光学缆线与三节点针尖光点片元着色器
- `web/js/h5b_orbit_math.js`：UMD 双精度多尺度轨道/相机/切点/自动路线数学模块
- `web/js/h5b_orbit_player.js`：`ElevatorH4dRenderer` 扩展子类（4 步按需加载、3 轮零增复用、原子留帧、`navigationToken` 防抢镜、解耦运输时钟、`disposeAndVerify` 零泄漏释放）
- `web/js/h5b_orbit_app.js` & `web/index.html`：交互式三层播放器 HUD、自动演示、独立运输滑块、模式切换与原 H4d 回退链接
- `tools/verify_h5b_inputs.py`、`tools/run_h5b_eval.py`、`tools/capture_h5b_clips.py`、`tools/build_h5b_boards_and_freeze.py`：全套自动化审计、压测、录屏、拼版与冻结脚本

---

## 5. 回退路径与后续建议

- **安全回退**：若任何场景下三层扩展链路出现异常，直接打开 `/exp_elevator_h4d/web/index.html` 即可退回完全未修改的 H4d 十节近环原型；若仅 H4c 环图缺失或哈希不符，`RingAuto` 会零崩溃自动退回 `RingOff`。
- **真机补测建议（本轮未测）**：在具备独立/集成硬件 GPU 的桌面浏览器（Chrome + Firefox + Safari）复跑 `window.__ELEVATOR_H5B__.benchmarkSync()` 补齐真实硬件 GPU FPS，并请真人美术与策划基于 `exchange/elevator_h5b_v1/review_page.html` 给出视觉与交互手感签收。
