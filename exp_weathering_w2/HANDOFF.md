# `exp_weathering_w2` 交接与复跑手册（HANDOFF）

本手册说明如何独立打开交互审片工作台、核对外部只读依赖、一键复跑生成/验证/渲染/打包流水线，以及如何将 `exchange/weathering_w2_v1/` 接入后续地面或游戏渲染管线。

---

## 1. 外部只读依赖与校验（必须先核对）

本目录**不复制**庞大的上游底图与 3D 代理数据，也不修改任何上游目录。打开交互页或复跑生成脚本时，依赖以下唯一只读输入：

- **上游仓库与固定提交**：`nancun1145/starfire` @ `a042c28a0f746ebb1b6ecced053f133c31269795`
- **相对路径**：`../exp_harbor_work_art/exchange/plate_v1/`（与 `exp_weathering_w2/` 同置于仓库根目录）
- **核心底图校验**：
  - 文件：`exp_harbor_work_art/exchange/plate_v1/plate.png`（`1344×756` sRGB PNG）
  - 必须匹配的 SHA-256：`42f62933fa336d2147a976fc8428f71311ee354b55c40ee1385cf85736f65bfb`
- **复跑生成器额外读取的只读文件**（同在 `plate_v1/` 下）：`id.png`、`water.png`、`receiver_deck.png`、`depth_m.exr`、`normal_world.exr`、`light.json`、`occlusion/occluder_props_mask.png`、`occlusion/near_piles_mask.png`、`occlusion/far_piles_mask.png`、`occlusion/side_planks_fascia_mask.png`、`occlusion/static_shadow_mask.png`。
- **架构与规范借鉴来源**（已内化为独立脚本，运行本目录无需克隆 W1 分支）：`9ec050f551b360ee30b1efaf32c5ddd48cbb5925`（`exp_weathering_w1/exchange/weathering_w1_v1/`）。

快速核对底图哈希：

```bash
sha256sum exp_harbor_work_art/exchange/plate_v1/plate.png
# 期望: 42f62933fa336d2147a976fc8428f71311ee354b55c40ee1385cf85736f65bfb
```

---

## 2. 一键打开交互式审片工作台

在包含 `exp_harbor_work_art/` 和 `exp_weathering_w2/` 的仓库根目录启动静态服务：

```bash
python3 -m http.server 8765
```

浏览器打开：
- **默认主审片（S3 局部残湿 · 结构 C · 石岸+木栈桥）**：`http://localhost:8765/exp_weathering_w2/index.html`
- **同画幅无 UI 纯净看图**：`http://localhost:8765/exp_weathering_w2/index.html?state=S3_partial_damp&mode=C&ui=0`
- **直达均匀调色 B（与 C 等均值对照）**：`http://localhost:8765/exp_weathering_w2/index.html?state=S3_partial_damp&mode=B`
- **直达石岸 / 木栈桥 1:1 局部视图**：`?view=stone_zoom` 或 `?view=wood_zoom`
- **直达河水越界故障演示**：`http://localhost:8765/exp_weathering_w2/index.html?state=S2_just_stopped&view=mask&mask=FAULT_WATER`
- **直达 `|C - B| ×5` 等均值结构差视图**：`http://localhost:8765/exp_weathering_w2/index.html?state=S3_partial_damp&view=mask&mask=DIFF_CB`

**离线单目录容错**：若仅解压 `exp_weathering_w2_v1.zip` 而不含上游 `exp_harbor_work_art/`，网页会自动弹出本地文件选择器，手动选中 `plate.png`（SHA-256 同上）或将其放到 `exp_weathering_w2/assets_ro/plate.png`（勿提交入库）即可离线交互。

**快捷键**：`1`/`2`/`3` 切 A/B/C，`0` 切全关复原，`Space` 播放/暂停四时刻循环，`H` 隐藏/显示 UI，`R` 复位至默认 `S3` 结构态；支持 URL 参数 `mode` (`A|B|C`)、`surf` (`both|stone_quay|wood_jetty`)、`view` (`full|stone_zoom|wood_zoom|mask`)、`mask` (`R|G|B|A|DIFF_CB|FAULT_WATER`)、`state` (`S0_off|S1_dry|S2_just_stopped|S3_partial_damp|S4_dried`)、`ui=0`、`play=1`、`plate=<url>`。

---

## 3. 离线审片与真人盲评素材索引

无需启动浏览器即可直接查看：
- **四张评测总览板**：`shots/board1_w2_masks_stone_and_wood.png`、`shots/board2_w2_abc_stone_quay.png`、`shots/board3_w2_abc_wood_jetty.png`、`shots/board4_w2_water_fault_and_fix.png`
- **无标签盲测图（3 张纯 `1344×756` 图）**：`shots/blind_S3_01.png`、`shots/blind_S3_02.png`、`shots/blind_S3_03.png`（盲评后再查看 `data/blind_answer_key.json`）
- **实测多视口浏览器截帧**：`shots/qa_720p_full_S3_{B,C}.png`、`shots/qa_native_1344x756_S3_C.png`、`shots/qa_1080p_full_S3_{B,C}.png`、`shots/qa_1080p_{stone,wood}_zoom_S3_C.png`、`shots/qa_1080p_fault_water_leak.png`
- **无 UI 演示视频（24 fps，16 s，H.264）**：`movies/w2_four_moments_clean_full.mp4`、`movies/w2_four_moments_BC_split.mp4`

---

## 4. 全流程可复现 CLI 命令

在仓库根目录（例如 `/home/antigravity/starfire_w2`）依次运行（依赖 Python 3.10+、NumPy、Pillow；视频渲染需 `ffmpeg`；浏览器 QA 需 Playwright + Chromium）：

```bash
# 1) 生成石岸与木栈桥线性 RGBA8 运行图、保护区真值图与故意河水穿界故障图（~3.2 s）
python3 -B exp_weathering_w2/tools/generate_w2_surfaces.py --specs exp_weathering_w2/data/stone_quay_v1.json exp_weathering_w2/data/wood_jetty_v1.json

# 2) 运行 8 项自动化无损/等均值/顺序无关/故障报警门禁（~5.2 s）
python3 -B exp_weathering_w2/tools/verify_w2_weathering.py --specs exp_weathering_w2/data/stone_quay_v1.json exp_weathering_w2/data/wood_jetty_v1.json

# 3) 生成 4 张总览板、无标签盲测图、原生单帧与 2 条 24fps H.264 审片视频（~135 s）
python3 -B exp_weathering_w2/tools/render_w2_deliverables.py

# 4) 运行真实 HeadlessChrome 多视口（720p / 原生 / 1080p）与视频解码 QA（~16 s）
python3 -B exp_weathering_w2/tools/run_w2_browser_qa.py

# 5) 冻结 exchange/weathering_w2_v1/freeze.json、生成 SHA256SUMS 并打 ZIP 包（< 2 s）
python3 -B exp_weathering_w2/tools/package_w2_zip.py
```

---

## 5. `exchange/weathering_w2_v1/` 交接包与图层槽位约定

交接包目录 `exp_weathering_w2/exchange/weathering_w2_v1/` 已通过 `freeze.json` 冻结全部文件的相对路径、字节数、SHA-256、归属范围与用途（清单排除 `freeze.json` 自身，且不含只读 `plate.png`）：

- **游戏运行时最小必需文件（合计 `242,725 B` / `237.0 KiB`）**：
  1. `stone_quay_mask_rgba.png`（`187,012 B`，Linear Non-sRGB RGBA8，8 px 零 Alpha 扩边）
  2. `wood_jetty_mask_rgba.png`（`52,546 B`，Linear Non-sRGB RGBA8，8 px 零 Alpha 扩边）
  3. `presets.json`（`3,167 B`，5 态顺序无关确定性状态曲线，`long_term_grime_fixed = 0.0`）
- **可复用源码与规范**：`CHANNEL_SPEC.md`、`REUSE_GUIDE.md`、`exr_reader.py`、`generate_w2_surfaces.py`、`verify_w2_weathering.py`。
- **可读表面标注与对照素材**：`stone_quay_v1.json`、`wood_jetty_v1.json`、`stone_quay_protected_roi.png`、`wood_jetty_protected_roi.png`、`board2_w2_abc_stone_quay.png`、`board3_w2_abc_wood_jetty.png`。
- **预留动态合片槽位**：游戏或后续集成严格遵守 `Layer 0: plate.png (静态)` → `Layer 1: W2 表面湿润层` → `Layer 2: [预留动态层：E4/E5/E6 船/人/箱/动态投影]`；`w2_app.js` 已通过 `layerPipeline` 显式保留该接口，本轮未做动态合片。
- **交付与推送状态**：已获用户明确授权推送至远端独立分支 `exp/weathering-w2`（父提交 `a042c28a0f746ebb1b6ecced053f133c31269795`，仅新增 `exp_weathering_w2/`，不强推、不合并、不发布），并同步保留离线可下载压缩包 `/home/antigravity/exp_weathering_w2_v1.zip`（含 `SHA256SUMS`）。
