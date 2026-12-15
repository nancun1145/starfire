# `exp_weathering_w2b` 交接与复现手册（HANDOFF）

本手册说明如何从**干净目录**直接打开 W2b 审片工作台、核对全部固定上游输入、一键复现生成/评测/合片/视频/打包全流程，以及供 01 下轮合片直接读取的文件清单。

---

## 1. 干净目录直接打开审片工作台（零外部依赖）

将交付压缩包 `/home/antigravity/exp_weathering_w2b_v1.zip` 解压到任意空目录（或在仓库根目录），启动静态 HTTP 服务：

```bash
python3 -m http.server 8765
```

浏览器打开：
- **默认入口（原尺寸无标签 B/C/D 盲切 + 干画开关 + 答案键）**：`http://localhost:8765/exp_weathering_w2b/index.html`
- **直达 E6 动作四帧同帧对照（默认木板遮挡最多帧 `f161`）**：`http://localhost:8765/exp_weathering_w2b/index.html?tab=e6&frame=161&e6mode=split`
- **直达实时干湿滑块 + 故意扩大可写区越界报警**：`http://localhost:8765/exp_weathering_w2b/index.html?tab=live&fault=1`
- **直达 `S2 → S3 → S4` 干湿演变短片**：`http://localhost:8765/exp_weathering_w2b/index.html?tab=video`
- **无 UI 纯净画布**：追加 `&ui=0`（或按 `H` 键）

**快捷键**：`1`/`2`/`3` 无标签盲切，`A` 干画开关切换，`H` 隐藏/显示 UI，`R` 复位。
支持 URL 参数：`tab` (`blind|e6|live|video`)、`blind` (`1|2|3`)、`dry` (`0|1`)、`reveal` (`0|1`)、`spot` (`full|stone_crown|stone_main_seam|wood_plank|wood_joint_nail`)、`frame` (`111|130|136|161`)、`e6mode` (`wet|dry|split`)、`e6spot` (`full|lamp|feet|wood_deck|waterline`)、`state` (`S0_off|S1_dry|S2_just_stopped|S3_partial_damp|S4_dried`)、`fault` (`0|1`)、`ui=0`。

> **已实测**：`tools/run_w2b_browser_qa.py` 已在隔离的干净临时目录 `/tmp/w2b_clean_dir_test_*`（不含任何上游仓库目录）用 HeadlessChrome `159.0.8154.6` 实际打开并通过 10/10 检验（`0` 报错、`0` HTTP 失败）。

---

## 2. 离线审片与盲测素材索引

- **无标签全尺寸 B/C/D 盲切图（`1344×756`）**：`shots/blind_S3_01.png`、`shots/blind_S3_02.png`、`shots/blind_S3_03.png`；答案键：`data/blind_answer_key.json`（盲切后再打开）
- **四张有动作的同帧干湿对比图（E6 成片 B）**：`shots/e6_f{111,130,136,161}_{dry,wet_D}.png` 与总览板 `shots/board5_w2b_e6_four_frames_dry_vs_wet.png`
- **短干湿演变视频（24 fps, 12.0 s, H.264 无 UI）**：`movies/w2b_S2_S3_S4_drying_evolution.mp4`
- **全套诊断与审片板**：
  - `shots/board0_m1b_w2_overlap_audit.png`（M1b 相交审计图）
  - `shots/board1_w2b_macro_vs_detail_explain.png`（大结构 vs 细节贡献与去黑斑图）
  - `shots/board2_w2b_s3_four_spots_CD.png`（石心 / 主缝 / 木板 / 钉缝 4 处定点对照）
  - `shots/board3_w2b_s3_fullframe_BCD.png`（S3 全幅 A/B/C/D 对照）
  - `shots/board4_w2b_e6_f161_debug_and_wood_tier.png`（`f161` 优先调试 + 木板 D/B/A 分档对照）
  - `shots/board6_w2b_expanded_writable_fault.png`（故意扩大可写区越界报警 vs 修复）

---

## 3. 固定外部只读依赖（复跑脚本时按提交取回，不整树复制）

仅**重新运行离线生成/合片脚本**时需要以下 4 处只读提交（日常打开网页审片或 01 直接读取 `exchange/weathering_w2b_v1/` 无需整树拷贝）：

| 角色 | 仓库提交 SHA | 关键路径 | 校验 SHA-256 |
|---|---|---|---|
| W2 基线（父提交） | `652829af98ea6bf3226b31b67161d87684361816` | `exp_weathering_w2/exchange/weathering_w2_v1/freeze.json` | `e5d47b1993464e3ceaf88209abe02dd6ce623e8d6cffc04b31617e18834fa7cb` |
| M1b 新底图与静态通道 | `58be51168c2d30f4ef295117f5536641922d4895` | `exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/work_bridge_plate.png` | `8c664d320cd928d97b67428025f27f2a62d7197bc6b3a8483bf0ceea01f106b7` |
| E6 成片 B 动作层（4 帧） | `221eaa2eb2c922604f6b8ea26715df07c496b0e1` | `exp_harbor_e6/exchange/motion_e6_v1/freeze.json` | `266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d` |
| 原作业画与注册相机 | `a042c28a0f746ebb1b6ecced053f133c31269795` | `exp_harbor_work_art/exchange/plate_v1/{plate.png,camera.json}` | `42f62933...` / `2c56ba2f...` |

---

## 4. 一键复现全流程 CLI 命令

假设三个只读/工作副本分别位于 `/home/antigravity/starfire_w2b`、`--m1b-repo /home/antigravity/starfire_ro_m1b`、`--e6-repo /home/antigravity/starfire_ro_e6`（依赖 Python 3.10+、NumPy、Pillow；视频需 `ffmpeg`；浏览器 QA 需 Playwright）：

```bash
# 1) M1b 新底图相交审计 + E6 四帧木板遮挡统计（~4 s）
python3 -B exp_weathering_w2b/tools/step1_audit_m1b_overlap.py \
  --w2b-repo /home/antigravity/starfire_w2b \
  --m1b-repo /home/antigravity/starfire_ro_m1b \
  --e6-repo  /home/antigravity/starfire_ro_e6

# 2) 石/木共用宏微分离生成器：输出 D 档运行图、大结构/细节贡献图与故意越界故障图（~2.7 s）
python3 -B exp_weathering_w2b/tools/generate_w2b_surfaces.py \
  --w2b-repo /home/antigravity/starfire_w2b \
  --m1b-repo /home/antigravity/starfire_ro_m1b \
  --specs exp_weathering_w2b/data/stone_quay_w2b.json exp_weathering_w2b/data/wood_jetty_w2b.json

# 3) S3 (28 min) 分材质等均值 A/B/C/D 评测、四定点对照板与无标签盲切包（~8.5 s）
python3 -B exp_weathering_w2b/tools/verify_w2b_s3.py \
  --w2b-repo /home/antigravity/starfire_w2b \
  --m1b-repo /home/antigravity/starfire_ro_m1b

# 4) 按 M1b 精确顺序合成 E6 成片 B 四帧（优先 f161），验保护/复原/零漂移/故意越界（~14 s）
python3 -B exp_weathering_w2b/tools/step3_composite_e6_and_verify.py \
  --w2b-repo /home/antigravity/starfire_w2b \
  --m1b-repo /home/antigravity/starfire_ro_m1b \
  --e6-repo  /home/antigravity/starfire_ro_e6

# 5) 渲染胜出组合 S2→S3→S4 独立时钟干湿演变短片并验 ffmpeg CPU 解码（~76 s）
python3 -B exp_weathering_w2b/tools/step4_render_drying_video.py \
  --w2b-repo /home/antigravity/starfire_w2b \
  --m1b-repo /home/antigravity/starfire_ro_m1b \
  --e6-repo  /home/antigravity/starfire_ro_e6

# 6) 在隔离干净目录运行 HeadlessChrome 720p/1080p 交互与功能 QA（~23 s）
python3 -B exp_weathering_w2b/tools/run_w2b_browser_qa.py \
  --w2b-repo /home/antigravity/starfire_w2b

# 7) 冻结 exchange/weathering_w2b_v1/freeze.json、生成 SHA256SUMS 并打包 ZIP（< 3 s）
python3 -B exp_weathering_w2b/tools/package_w2b_zip.py \
  --w2b-repo /home/antigravity/starfire_w2b \
  --zip-out /home/antigravity/exp_weathering_w2b_v1.zip
```

---

## 5. 交接包与推送状态

- **交接目录**：`exp_weathering_w2b/exchange/weathering_w2b_v1/`（`freeze.json` 排除自身列出 21 个文件、字节与 SHA-256，不复制上游底图树；游戏运行时最小增量 `147,414 B`，去掉第二材质木栈桥可省 `41,296 B`）。
- **交付压缩包**：`/home/antigravity/exp_weathering_w2b_v1.zip`（含 `SHA256SUMS`）。
- **推送状态**：已获本轮明确授权推送至远端独立分支 `exp/weathering-w2b`（父提交 `652829af98ea6bf3226b31b67161d87684361816`，仅新增 `exp_weathering_w2b/`，不强推、不合并、不发布），并同步保留离线压缩包 `/home/antigravity/exp_weathering_w2b_v1.zip`。
