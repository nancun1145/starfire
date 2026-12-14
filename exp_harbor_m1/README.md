# Starfire M1 · 从河港回望首都 (`exp_harbor_m1`)

本目录为独立实验分支 **`exp/harbor-m1`**（基于 `a042c28a0f746ebb1b6ecced053f133c31269795`）的完整交付物，验证在河港油画与 E5 模块化搬运工的基础上，**新增唯一一个固定水侧回望机位 `Cam_M1_Lookback`（35 mm）** 后，能否让玩家跨视角立即认出同一座三拱石桥、同一座山顶首都与同一趟装船任务，并量化第二机位的新增建模、精绘、重烘与存储成本。

- **文档导航**：
  - 核心结论与技术评测：[`REPORT.md`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/REPORT.md)
  - 共用代理 vs 第二机位成本拆分：[`COST.md`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/COST.md)
  - 冻结交接与 E6 动作替换清单：[`HANDOFF.md`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/HANDOFF.md)
  - 冻结索引与 SHA-256：[`exchange/lookback_m1_v1/freeze.json`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/exchange/lookback_m1_v1/freeze.json) 与 [`SHA256SUMS`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/SHA256SUMS)

---

## 1. 独立审片与双机位回放入口（离线免联网）

从仓库根目录（需同级保留只读 `exp_harbor_work_art/`）启动自带的 RFC 7233 HTTP 206 Range 静态服务：

```bash
/usr/bin/python3 exp_harbor_m1/scripts/serve_replay.py --root . --port 8791
```

在浏览器打开：`http://127.0.0.1:8791/exp_harbor_m1/replay/index.html`

- 快捷键：`1` 新水侧回望 `Cam_M1_Lookback` · `2` 原作业镜 `Cam_E0_Work` · `3` 远景参考 `Cam_L3` · `Space` 1.0× 播放装卸短段 (`f060–f164`) · `F` 纯画无标注模式。
- 审片直看视频（纯无标注 1.0× 24 fps H.264）：
  - [`movies/m1_lookback_loading_1080p_unmarked.mp4`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/movies/m1_lookback_loading_1080p_unmarked.mp4)
  - [`movies/m1_lookback_loading_720p_unmarked.mp4`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/movies/m1_lookback_loading_720p_unmarked.mp4)
  - [`movies/m1_dual_cut_demo_1080p.mp4`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/movies/m1_dual_cut_demo_1080p.mp4)（`Cam_E0_Work → Cam_M1_Lookback → Cam_E0_Work` 不断钟无缝往返切镜演示）

---

## 2. 完整可复现命令（零硬编码路径）

假设已将锁定提交只读检出至 `$AI_ROOT` (`0061284f`), `$WORK_ART` (`a042c28a`), `$E1` (`527d246b`), `$E2` (`9dfab155`), `$E3` (`99016209`), `$E4` (`14c41cef`), `$E5` (`41dbe3a2`)：

```bash
# 第一步：构建统一共享代理场景 scene_m1_shared_proxy.blend 与相机参数
/usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_m1/scripts/step1_build_shared_proxy_scene.py -- \
  --blender-worker \
  --ai-pipeline-root "$AI_ROOT" --work-art-dir "$WORK_ART" \
  --e2-dir "$E2" --e5-dir "$E5" --out-dir exp_harbor_m1 --skip-candidates

# 第一步（续）：俯视关系图、15 跨镜头锚点（含 3 留出核验点）与 2 类错位漂移反例
/usr/bin/python3 exp_harbor_m1/scripts/step1_topdown_map_and_anchors.py \
  --work-art-dir "$WORK_ART" --e1-dir "$E1" --e2-dir "$E2" --out-dir exp_harbor_m1

# 第二步：6+1 关键帧新机位灰模动作、可见性与左右方向连续性检验
/usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_m1/scripts/step2_verify_motion_and_visibility.py -- \
  --blend exp_harbor_m1/scene/scene_m1_shared_proxy.blend --e2-dir "$E2" --out-dir exp_harbor_m1

# 第三步：导出新机位白模、0-AA 深度/法线/ID/遮罩与多源重投影+缺失/掠射图
/usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_m1/scripts/step3_export_m1_static_channels.py -- \
  --blend exp_harbor_m1/scene/scene_m1_shared_proxy.blend --work-art-dir "$WORK_ART" --out-dir exp_harbor_m1

# 第三步（精绘后残差核验）：对比 m1_plate.png 与新机位 0-AA 代理轮廓边缘残差
/usr/bin/python3 exp_harbor_m1/scripts/step3b_eval_plate_residuals.py --out-dir exp_harbor_m1

# 第四步：新机位全新重渲 F1 船 / E5 工人 / 木箱 / E4 平面镜像与接触 AO / T3 桥面阴影
/usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_m1/scripts/step4_render_m1_dynamic_and_water.py -- \
  --blend exp_harbor_m1/scene/scene_m1_shared_proxy.blend \
  --e2-dir "$E2" --e3-dir "$E3" --e4-dir "$E4" --out-dir exp_harbor_m1 --samples 4

# 第四步（合成与编码）：线性 Rec.709 深度排序合成、6 关键帧双镜对照与 3 支无标注 MP4
/usr/bin/python3 exp_harbor_m1/scripts/step4_composite_m1.py \
  --out-dir exp_harbor_m1 --work-art-dir "$WORK_ART" \
  --e2-dir "$E2" --e3-dir "$E3" --e4-dir "$E4" --e5-dir "$E5"
python3 exp_harbor_m1/scripts/step4b_encode_m1_movies.py --out-dir exp_harbor_m1

# 第五步：Headless Chromium (720p/1080p) 真实浏览器双机位同步、0 差异去层与 HTTP 206 视频验收
python3 exp_harbor_m1/scripts/verify_m1_replay_browser.py --repo-root . --out-dir exp_harbor_m1

# 第六步：冻结 exchange/lookback_m1_v1/ 并生成 freeze.json 与存储拆分统计
/usr/bin/python3 exp_harbor_m1/scripts/step6_freeze_and_audit.py --out-dir exp_harbor_m1
```
