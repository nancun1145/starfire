# `exp_d_35mm_foundry`｜35 mm 河港左岸铸炉与桥火分离试验

本目录为《星火》Style E 厚涂油画美术生产方法的独立局部试验工作副本，基于 `exp/d-35mm-summit`（固定提交 `a74f60a8892a6c465f41b55c432932b5f3531d24`）派生至本地分支 `exp/d-35mm-foundry`。**不修改** `exp_d_35mm_summit/`、`exp_visual_states_d/`、`main`、正式入口、模拟引擎或玩家存档。

## 核心结论（一句话）

在同一固定 35 mm 镜头（`1344×756`）、炉体紧贴前景石桥栏、第 12 号桥火与赭色岩坡的强遮挡场景下，**当已有高质量同机位满建原画时，路线 A（从满建原画回拆）显著更可靠、更省返工**（增量 `2` 次调用 / `0` 次返工 / `31 s`，外围漂移 `0.04%–0.32%`，原画点火态 `0 px` 无损）；**推荐采用「路线 A 回拆为主 + 无描边纯厚涂裸坡正向木作为辅」的混合分工方案**（详论证见 [REPORT.md](./REPORT.md)）。

## 本地启动审片台

所有脚本与页面均使用相对路径，无需构建步骤，在任意机器拉取本分支后即可运行：

```bash
cd exp_d_35mm_foundry
python3 -m http.server 8765
```

然后在浏览器访问：

- 只读快照审片（无参数默认打开 `C09_wonder_0pct`）：`http://127.0.0.1:8765/index.html`
- 验证未知 ID 安全阻断（禁止回退至 C09）：`http://127.0.0.1:8765/index.html?sample=DOES_NOT_EXIST_999`
- 验证必验样本与负例：`?sample=C01_river_locked_s0`、`?sample=F06_fresh_era2_watermill_s2_no_wharf`、`?sample=H04_c_art_all_s2_demo`、`?sample=NEG_C13_UNKNOWN_VERSION`、`?sample=NEG_C13_EMPTY_ERA_STYLE`、`?sample=NEG_C13_FARM_LOCKED`
- 美术压测模式（山顶三态 × 铸炉四态 12 格独立开关 + A/B 路线与无标记盲测 + 故意损坏实时检测）：`http://127.0.0.1:8765/index.html?tab=stress&summit=complete&foundry=bare&route=route_a`

## 全流程复现与验证脚本（全相对路径）

在仓库根目录执行：

```bash
# 1. 复现前置二：遮挡标注、朴素 ID 6 误伤反例与冻结蒙版
python3 exp_d_35mm_foundry/scripts/prepare_prereq2_masks.py

# 2. 复现无损分层提取、独立火烟层、12 格正逆序校验、辅助通道与两类故意损坏检测
python3 exp_d_35mm_foundry/scripts/restore_foundry_layers.py

# 3. 复现前置一：61 份真实快照 + 5 项负例/未知 ID 全量回归（Node.js）
node exp_d_35mm_foundry/scripts/run_61_regression.js

# 4. 复现全部对照板、原尺寸四态图、A/B 无标记盲测图、12 格矩阵板与 24 fps 切换录像
python3 exp_d_35mm_foundry/scripts/build_visual_boards.py

# 5. 复现无头 Chrome (Playwright) 全自动实机验收、720p/1080p 截屏与 1.0x 视频回放验证
python3 exp_d_35mm_foundry/scripts/run_foundry_browser_qa.py

# 6. 校验全部交付物 SHA-256
(cd exp_d_35mm_foundry && sha256sum -c SHA256SUMS)
```

## 目录结构

- `REPORT.md` — 完整中文实验报告（第一屏原尺寸四态、前置一/二、A/B 盲测与有标对照、12 格与通道实测/未测分列、故意损坏实证、完整成本账本）
- `index.html`, `foundry_resolver.js`, `foundry_app.js` — 独立可运行审片台（严格分离「只读快照」与「美术压测」）
- `assets_ro/` — 只读基线原画、3D ID/深度/水图、山顶三态层、L2 对照图与 61 份快照只读副本
- `layers/` — 冻结蒙版、两组路线无损分层源 PNG 及裁切增量包、独立火烟层、Picking/估算深度/实测自发光通道、`corrupt_samples/` 两类故意损坏小样
- `attempts/` — 10 次 Nano Banana 调用原始输入、原始输出与无损合成存档（含全部失败返工原稿）
- `shots/` — 第一屏 4 张原尺寸图（`native_1344x756_*.png`）、总览图、A/B 无标记盲测图、有标对照与最强失败反例、两套 12 格矩阵、辅助通道核验板、720p/1080p 实机截屏与视频回放截屏
- `movies/foundry_summit_switch_replay.mp4` — `1344×756` 原速 24 fps H.264 切换复现短视频
- `data/` & `logs/` — 61 样本回归、分层审计、调用记录、盲测答案钥匙、浏览器 QA 报告与日志
- `SHA256SUMS` — 交付物完整性校验清单
