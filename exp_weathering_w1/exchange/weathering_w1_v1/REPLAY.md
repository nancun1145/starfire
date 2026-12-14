# `weathering_w1_v1` 回放、复现与外部依赖说明

## 1. 外部只读输入依赖（不打包进游戏增量包）

本试验包不复制、不替换上游原画；运行离线生成脚本或打开交互审片台时，需要从固定基线提交 `0c307a743ea1f672ce8543a44f3c9740e5f10c5a` 取得以下只读文件：

| 依赖文件 | 仓库相对路径 | 作用 | 校验信息 |
|---|---|---|---|
| **地点远景原画（必选）** | `exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png` | 底图与线性光风化混合底板（`1344×756`） | SHA-256 `450455226e03425f2413b771cb4ea950bde31931f573c6314630bbc737d1f8cb` |
| **定位辅助图（仅重跑生成器时）** | `exp_d_35mm_foundry/assets_ro/l3/l3_{depth_3d,object_id,water_mask_3d}.png` | 记录实际深度与朴素 ID 7 失败对照 | 基线 `0c307a743ea1f672ce8543a44f3c9740e5f10c5a` |
| **上游 3D 代理参考（仅追溯记录）** | `exp_ai_pipeline/tools/run_exp1_l2_to_l3.py` (`build_bridge`) 与 `exp1_metrics.json` (`Cam_L3`) | 固定机位参数与 3D 桥身代理投影基准 | 提交 `0061284fb0228e5b521bb60feac5420ca502f799` |

> **离线独立打开说明**：如果仅解压交付 ZIP 而本地没有完整仓库，打开 `index.html` 后页面会给出明确提示，点击页面内「手动选择本地 `l3_coherent_nb3.png`」即可直接离线加载并交互操作，无需改代码。

---

## 2. 独立审片台启动方式（推荐仓库根目录启动）

```bash
# 在含 exp_d_35mm_foundry/ 与 exp_weathering_w1/ 的仓库根目录执行
python3 -m http.server 8765
```

浏览器打开以下直达链接：

- **默认全幅审片（S3 雨停渐干 · 结构遮罩 C）**：`http://127.0.0.1:8765/exp_weathering_w1/index.html`
- **全幅降雨对比（可按 `1/2/3` 瞬间同位切换 A/B/C）**：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S2_rain&mode=C&view=full`
- **2× 原生局部细查（压顶干湿反差、拱边与水线）**：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S3_drying&mode=C&view=closeup&zoom=2`
- **蒙版通道分解**：`http://127.0.0.1:8765/exp_weathering_w1/index.html?view=mask&channel=G`
- **等均值纯结构差分 `|C - B| ×6`**：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S3_drying&view=diff&diff=CB`
- **故意穿拱故障检出演练**：`http://127.0.0.1:8765/exp_weathering_w1/index.html?state=S2_rain&view=diff&diff=FAULT`
- **无界面四态自动循环播放**：`http://127.0.0.1:8765/exp_weathering_w1/index.html?view=full&ui=0&play=1`

---

## 3. 全链路一键复现与自动化校验命令

在仓库根目录执行（需 Python 3.12 + `numpy`、`Pillow`；视频生成需 `ffmpeg`；浏览器实机 QA 需 `playwright`）：

```bash
# 1. 从表面标注与原画离线生成线性遮罩、辅助场与故意穿拱故障样本（约 0.8 s）
python3 -B exp_weathering_w1/tools/generate_weathering_masks.py

# 2. 运行无损全关、保护区零变动、顺序无关、B/C 等均值公平与穿拱故障检测门禁（约 2 s）
python3 -B exp_weathering_w1/tools/verify_weathering_w1.py

# 3. 渲染三张审片对照板、原尺寸全幅图与两段无界面四态 MP4 短片（约 50 s）
python3 -B exp_weathering_w1/tools/render_w1_deliverables.py

# 4. 启动无头 Chromium 实测 720p & 1080p 窗口、零报错与浏览器端一致性（约 8 s）
python3 -B exp_weathering_w1/tools/run_w1_browser_qa.py

# 5. 冻结 exchange/weathering_w1_v1/、写入校验和并打包可分发 ZIP
python3 -B exp_weathering_w1/tools/package_w1_zip.py
```
