# 实验 03（H2A）交接文档｜面向实验 04、06 与 07

> **停止条件与下游边界**：本实验严格在 **H2A** 阶段停止。已冻结并交付两份独立交接包——给 **04** 的 [`cowl_v1`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1/) 与给 **06 / 07** 的 [`station_v1`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/station_v1/)。本轮**未执行** 04（图生三维试件）、06（候选外甲装回裁决）或 07（离线渲染精绘）。

---

## 一、仓库状态、父版本核对与待人工参与事项

| 项 | 状态 / 精确值 |
| :--- | :--- |
| **仓库** | `nancun1145/starfire`（本地检出 `/home/antigravity/nancun1145/starfire`） |
| **只读父版本提交** | `ffa143041e01e9a947411b73df37603da393df59`（分支 `exp/orbit-station-h1`） |
| **F 分支参考提交（只读）** | `feb35f8dfa5db649a8402b25a6bc08c353e6e18b`（`exp/f-ship-npr`，仅迁移线性明暗分组、受控高光与物体空间笔触） |
| **上游规格 SHA-256** | `exp_orbit_station_h1/station_spec.json` = `6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b` |
| **上游概念图 SHA-256** | `exp_orbit_station_h1/assets/concept/concept_art_hero.webp` = `336dd0e5e05181120fab0561eb7436dea759a5407ce42e955b685a7c96f557c8` |
| **本轮新增目录** | 仅 `exp_orbit_h2a/`（`git status --short` 严格为 `?? exp_orbit_h2a/`，零改动任何受追踪文件） |
| **远端推送状态** | **已获用户明确授权推送至独立分支 `exp/orbit-h2a`**（基于只读父提交 `ffa143041e01e9a947411b73df37603da393df59`，仅新增 `exp_orbit_h2a/`，不强推） |
| **未测项清单** | ① **目标实机物理 GPU 帧时与流畅度（`未测`）**（当前仅测得 2-vCPU ANGLE SwiftShader 软渲染）；② **真人视觉审片意见（`待真人审片`）** |

### 需要您（用户）手工参与的事项
1. **转交 `cowl_v1.zip`（或指向远端 `exp/orbit-h2a`）给实验 04**：文件位于 [`exp_orbit_h2a/exchange/cowl_v1.zip`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1.zip)（SHA-256：`97429fd1614819a82ec6a9be1bea24944c00ec923780fddc0ae57bb0d563544f`）。
2. **转交 `station_v1.zip`（或指向远端 `exp/orbit-h2a`）给实验 06 / 07**：文件位于 [`exp_orbit_h2a/exchange/station_v1.zip`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/station_v1.zip)（SHA-256：`1bbccccc473d5062ffcfd16c9b5ff1a89908bc7353cf4e18c2c707e457ecfb87`）。
3. **真人审片与实机 GPU 复测**：拉取独立分支 `exp/orbit-h2a` 后，在实机浏览器本地静态服务打开 `exp_orbit_h2a/index.html` 与 `deliverables/h2a_replay_10s_clean.mp4` 完成真人视觉审片与实机帧率测试。

---

## 二、两份冻结交接包清单与哈希表

### 2.1 优先冻结包 `cowl_v1`（面向实验 04：图生三维可换外甲试件）

- **目录**：[`exp_orbit_h2a/exchange/cowl_v1/`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1/)（冻结后全程未改，不可静默更改 UV、装配矩阵或材质槽名；如需修改须升版 `cowl_v2`）
- **清单哈希**（`cowl_v1/freeze.json`）：`6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397`
- **ZIP 包**（`exp_orbit_h2a/exchange/cowl_v1.zip`）：`8,250,829 B`，SHA-256 = `97429fd1614819a82ec6a9be1bea24944c00ec923780fddc0ae57bb0d563544f`
- **内含核心件（10 项，清单排除自身）**：
  - `cowl.glb`（`1,997,160 B`，SHA `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`）：局部原点对应站体 `[0, 0, 126.0] m`，长 `32.0 m`，3 材质槽（`mat_cowl_ceramic / mat_cowl_graphite / mat_cowl_beacon`）。
  - `fixed_core_ref.glb`（`3,440,500 B`，SHA `8995efe37491f0462ed455fedacbdd128914fc4f3e8d85aded33cf0b1f78c94d`）：永久固定核心、中空内衬（延至 `z=115 m`）、内退导轨与灯、侧空货舱接口。
  - `shuttle_collision_ref.glb`（`3,235,532 B`，SHA `0a9162551e4a2bb30e86f6ec4a97c20dc7722af0e5573d14aabcd306082853ac`）：穿梭船扫掠碰撞参考。
  - `fit.json`（`21,101 B`，SHA `f1c728528220f8eaa102d0b2e74ae2c97c812cd6facbe30a6abfcf0b4b03992b`）：权威装配、禁入体、容差来源、精确扫掠法与 H1 冲突清单（`CONFLICT-00..02`）。
  - `material_slots.json`、`neutral_34_white.png`（白底同色 3/4 视图）、`camA.png`、`camB.png`、`uv.png`、`verify_cowl_fit.py`（独立验装与自测脚本）。

### 2.2 整站冻结包 `station_v1`（面向实验 06 装回裁决 & 实验 07 离线精绘）

- **目录**：[`exp_orbit_h2a/exchange/station_v1/`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/station_v1/)（`62` 个受管文件，未压缩 `45,168,006 B`，清单排除自身）
- **清单哈希**（`station_v1/freeze.json`）：`c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382`
- **ZIP 包**（`exp_orbit_h2a/exchange/station_v1.zip`）：`37,747,417 B`，SHA-256 = `1bbccccc473d5062ffcfd16c9b5ff1a89908bc7353cf4e18c2c707e457ecfb87`
- **下游启动开关（`station_v1/freeze.json` 顶层布尔字段）**：
  - **`ready_for_compare: true`**（实验 06 可直接启动：提供 `cowl_swap_interface.json`、`cowl_v1_fit_ref.json`、`generators/verify_cowl_fit.py`、`hub_fixed_body_formal.glb` 及实时同帧换壳工作台）。
  - **`ready_for_offline: true`**（实验 07 可直接启动：提供全部真实 PBR GLB、18 张源贴图、`cameras_and_lights.json`、`transforms_300f.json`、`object_manifest.json`、GLSL 着色器与中文 [`offline_export_guide.md`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/station_v1/offline_export_guide.md)）。
- **空目录确定性复跑证明**：`package_station_v1.py` 已从全新空临时目录运行 `build_formal_station.py`（耗时 `10.586 s`），生成全部 5 个正式 GLB 并验证与 `station_v1/assets/meshes/` **SHA-256 逐字节完全一致**。

---

## 三、完整可复跑命令（在仓库根目录执行）

```bash
# 1. 生成确定性 PBR 与 F3 笔触源贴图（Python 3.12 + numpy + Pillow）
python3 -B exp_orbit_h2a/tools/build_pbr_textures.py

# 2. 单独复核已冻结 cowl_v1 验装与反例拦截（只读校验，不改写冻结包）
python3 -B exp_orbit_h2a/exchange/cowl_v1/verify_cowl_fit.py --self-test

# 3. 验证 06 候选外甲装回验装接口（替换 --cowl 为 04 试件 GLB 即可）
python3 -B exp_orbit_h2a/exchange/station_v1/generators/verify_cowl_fit.py \
  --cowl exp_orbit_h2a/exchange/station_v1/assets/meshes/cowl_replaceable_v1.glb \
  --fit exp_orbit_h2a/exchange/station_v1/cowl_v1_fit_ref.json \
  --shuttle exp_orbit_h2a/exchange/station_v1/assets/meshes/cargo_shuttle_formal.glb \
  --core exp_orbit_h2a/exchange/cowl_v1/fixed_core_ref.glb

# 4. 从零生成正式参数化整站 GLB 与单段 15° 环段原型（支持 --out-meshes / --out-seg-test 指向空目录）
python3 -B exp_orbit_h2a/tools/build_formal_station.py

# 5. 阶段一视觉核查（单段预检 + 贴图路径实证 + 中性/F1/F3 消融对照）
python3 -B exp_orbit_h2a/tools/verify_visual_stage1.py

# 6. 全量 8 态双分辨率 QA（含 B 机位换光证明、强制不透明穿舱、F3 追踪反例、卸载零泄漏）
python3 -B exp_orbit_h2a/tools/capture_and_qa_h2a.py --qa-only

# 7. 1×1 gl.readPixels 同步围栏测时 + 300 帧无标记 10 秒 30fps 回放视频录制
python3 -B exp_orbit_h2a/tools/capture_and_qa_h2a.py --video-only

# 8. 冻结校验 cowl_v1 不可变性 + 空目录复跑验证 + 打包 station_v1 与 station_v1.zip
python3 -B exp_orbit_h2a/tools/package_station_v1.py
```

**在本机浏览器交互查看**：在您的本地电脑仓库根目录启动任意静态文件服务（如 `python3 -m http.server 8000`），浏览器打开 `exp_orbit_h2a/index.html` 即可交互使用 H2A / H1 同帧对比、8 态切换、可换外甲、强制飞船不透明与故意错光反例开关。（注：本工具运行在远程云端虚拟机内，请下载文件或在本地克隆后自行启动静态服务。）

---

## 四、关键源文件与失败证据索引

### 4.1 关键源文件

| 模块 | 文件路径 | 核心职责 |
| :--- | :--- | :--- |
| **贴图生成** | [`exp_orbit_h2a/tools/build_pbr_textures.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/build_pbr_textures.py) | 确定性生成 3 套 1024px 四通道 PBR + 256px 自发光 + 512px F3 笔触图 + UV 诊断棋盘格 |
| **glTF 2.0 几何库** | [`exp_orbit_h2a/tools/h2a_mesh_lib.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/h2a_mesh_lib.py) | 真实 UV0、法线、正交切线（`TANGENT`）、独立 `PART_ID` 与内嵌 PNG 材质写出 |
| **前罩与整站生成器** | [`build_cowl_v1.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/build_cowl_v1.py)、[`build_formal_station.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/build_formal_station.py) | 可编辑参数化 `cowl_v1`、24 段居住环（LOD0/LOD1）、剥离外罩固定中轴、散热翼、穿梭船与货舱 |
| **验装与打包脚本** | [`verify_cowl_fit.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/verify_cowl_fit.py)、[`package_station_v1.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/package_station_v1.py) | 精确面到轴/扫掠体净空验装与自测、空目录复跑校验、严格 `freeze.json` 与确定性 ZIP 打包 |
| **GLSL 着色器** | [`station_common.vert.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/station_common.vert.glsl)、[`neutral_pbr.frag.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/neutral_pbr.frag.glsl)、[`f1_station_painterly.frag.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/f1_station_painterly.frag.glsl)、[`f3_station_brushstroke.frag.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/f3_station_brushstroke.frag.glsl)、[`planet_ray_sphere.frag.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/planet_ray_sphere.frag.glsl) | 中性 GGX、F1 线性明暗分组、选择性 F3 物体空间笔触、解析 3D 母星 |
| **实时 WebGL2 视图** | [`index.html`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/index.html)、[`js/glb_pbr_loader.js`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/js/glb_pbr_loader.js)、[`js/h2a_renderer.js`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/js/h2a_renderer.js)、[`js/h2a_app.js`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/js/h2a_app.js) | 中文交互工作台、真实 PBR 加载器（含 H1 旧读法对照）、H1 同帧分屏、自定义 GLB 换壳、同步测时与零泄漏销毁 |
| **自动化 QA 脚本** | [`verify_visual_stage1.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/verify_visual_stage1.py)、[`capture_and_qa_h2a.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/capture_and_qa_h2a.py) | 全量视觉截图、8 态双分辨率矩阵、B 机位换光检测、300 帧回放录制 |

### 4.2 保留失败案例与反例证据索引

| 失败 / 反例类型 | 证据文件与定量指标 | 复现入口 |
| :--- | :--- | :--- |
| **H1 实心封口穿模（`CONFLICT-00`）与导灯侵入（`CONFLICT-02`）** | [`proof_shuttle_opaque_bore.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_shuttle_opaque_bore.png)（第 6 格可见 `z=125.7 m` 实心盖切入不透明飞船 `7.7 m`）；[`cowl_v1_verify_report.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/cowl_v1_verify_report.json)（`r_face=0.0 m`, `136` 面侵入；导灯 `r_face=14.40 m`, `120` 面侵入） | 工作台勾选“H1 旧读法对照”+“强制飞船不透明”拉至 `t=9.1 s`，或运行 `verify_cowl_fit.py --self-test` |
| **H1 B 机位换光 `0 px` 缺陷 + H2A 故意错光失败开关** | [`proof_camB_relight.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_camB_relight.png)（上排 H1 Cam B 差分热图全黑 `0 px` vs Cam A `36,277 px`；右下 H2A `bugCamBWrongLight` 差分 `0 px` 被脚本抓获） | 工作台勾选“反例：B 机位固定件错用默认光” |
| **F3 屏幕锁定笔触游动反例（`f3Mode=2`）** | [`proof_f3_tracking_and_portholes.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_f3_tracking_and_portholes.png)（下排旋转时笔触浮于屏幕不动，与正确物体空间版差分 `287,807 px`） | 工作台“F3 笔触模式”选“反例：屏幕锁定（游动）” |
| **`cowl_v1` 堵孔反例 & 错轴反例** | [`cowl_v1_verify_report.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/cowl_v1_verify_report.json)（堵孔 `min_face_r=5.67 m`、扫掠 `-4.271 m`；错轴倾角 `2.775°`、偏心 `7.42 m`） | `python3 -B exp_orbit_h2a/exchange/cowl_v1/verify_cowl_fit.py --self-test` |
