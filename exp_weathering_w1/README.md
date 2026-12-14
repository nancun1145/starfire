# `exp_weathering_w1`｜W1 青铜河港石桥墩雨痕与积垢局部试验

本目录基于 `exp/d-35mm-foundry`（固定提交 `0c307a743ea1f672ce8543a44f3c9740e5f10c5a`）派生至独立工作副本与本地分支 `exp/weathering-w1`。**不修改**原画、正式游戏、存档、经济或其他实验。

## 一句话结论

技术管线已实测跑通（线性光保笔触、零保护区侵占、`94.7 KiB` 运行时增量、浏览器实时 `5.0 ms` 合成）；但在 `35 mm` 远景全景下桥墩仅占画面 `2.24%`，等均值匹配后 `B/C` 差异偏弱——**建议仅用于近景特写或高占屏焦点墙面，远景全景暂缓，不扩大到整城**（详见 [REPORT.md](./REPORT.md)）。

## 独立审片入口

在含 `exp_d_35mm_foundry/` 与 `exp_weathering_w1/` 的仓库根目录启动静态服务（零构建、全相对路径）：

```bash
python3 -m http.server 8765
```

浏览器打开：
- 默认全幅审片（`S3 雨停渐干 · 结构遮罩 C`，按 `1/2/3` 同位切换 `A/B/C`，`0` 全关回原画）：`http://127.0.0.1:8765/exp_weathering_w1/index.html`
- `2×` 原生局部审片：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S3_drying&mode=C&view=closeup&zoom=2`
- 蒙版通道分解：`http://127.0.0.1:8765/exp_weathering_w1/index.html?view=mask&channel=G`
- 等均值纯结构差分 `|C - B| ×6`：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S3_drying&view=diff&diff=CB`
- 故意穿拱故障检出：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S2_rain&view=diff&diff=FAULT`
- 无界面自动循环演示：`http://127.0.0.1:8765/exp_weathering_w1/index.html?view=full&ui=0&play=1`

> 若仅解压交付 ZIP 而本地缺少外部只读底图 `exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png`（SHA-256 `450455226e03425f2413b771cb4ea950bde31931f573c6314630bbc737d1f8cb`），打开页面后点击「手动选择本地 `l3_coherent_nb3.png`」即可直接离线体验。

## 一键复现与核验命令

```bash
python3 -B exp_weathering_w1/tools/generate_weathering_masks.py
python3 -B exp_weathering_w1/tools/verify_weathering_w1.py
python3 -B exp_weathering_w1/tools/render_w1_deliverables.py
python3 -B exp_weathering_w1/tools/run_w1_browser_qa.py
python3 -B exp_weathering_w1/tools/package_w1_zip.py
(cd exp_weathering_w1 && sha256sum -c SHA256SUMS)
```

## 目录说明

- `REPORT.md` — 一页中文结论、三层几何登记、A/B/C 审片与成本账本
- `index.html`, `w1_app.js` — 独立交互对照审片台（全幅/局部/蒙版/差分与故障检测）
- `exchange/weathering_w1_v1/` — 冻结交接包（表面标注、遮罩、生成器、通道规范、迁移清单、预设与回放文档）
- `data/`、`layers/`、`tools/` — 标注、实测数据、线性遮罩与全流程离线/QA 脚本
- `shots/`、`movies/` — 720p/1080p 实机截屏、A/B/C 对照板、失败例对照板与无界面四态短片（非游戏必需资源）
