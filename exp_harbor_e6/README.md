# `exp_harbor_e6/` · 星火 01 搬运工负重、松手与收步实验交付说明

> **Git 状态提示**：本轮默认**未推送**至远端仓库，仅交付本地独立工作副本 `exp_harbor_e6/` 与可下载压缩包 `exp_harbor_e6_v1.zip`。仅在收到本轮明确推送授权后，才推送至拟用独立分支 `exp/harbor-e6`（不强推、不合并、不覆盖其他实验）。

---

## 1. 独立审片快速打开（零外部运行时依赖）

解压 `exp_harbor_e6_v1.zip`（或直接进入 `exp_harbor_e6/` 目录），用任意本地静态 HTTP 服务启动即可完整离线审片：

```bash
cd exp_harbor_e6
python3 -m http.server 8765
# 浏览器打开：
# http://127.0.0.1:8765/replay/index.html?sample=C13_wonder_100pct_complete
```

- 支持功能：一键切换 **A（E4+E5 旧动作） / B（E6 新动作）**、拖拽 **A|B 同帧卷帘**、三段试拍区间（`f090–140` / `f138–177` / `f220–239`）与完整 10 秒快捷播放、独立 6 层开关（全关 `0 px` 差异还原 `plate.png`，关船同步清零水面）、一次性装运事件（`f136` 仅触发一次，拖动不重复，仅点「重播」复位）、反例预览（新人物套旧持箱与旧木板影）、只读门控切换与 `F` 纯净全屏审片。
- 无标记原速审片视频直接位于 `movies/`：
  - 完整 10 秒：`harbor_e6_A_baseline_e4e5_{720p,1080p}_unmarked.mp4`、`harbor_e6_B_motion_{1344p_native,720p,1080p}_unmarked.mp4`
  - 三段低成本试拍（灰模 A/B 与油画 A/B）：`seg1_heave_f090_140_*`、`seg2_turn_f138_177_*`、`seg3_settle_f220_239_*`

---

## 2. 需要从外部取得的依赖清单（仅从头重新烘焙/重跑脚本时需要）

打开交付目录审片本身**不需要**任何外部文件。若需从源码脚本从头完整复现（重新跑 Blender 求解、渲染、合成与浏览器验收），需准备以下只读上游目录及工具：

1. **只读上游输入（固定提交）**：
   - 本地基线合片：`exp_harbor_e4_e5/` 与 `exp_harbor_e4_e5_v1.zip`（`freeze.json` SHA-256 `bb4242f5daa4aa49274a6a76efcf8ee702ba746ffcdcdac8c8cb67fc92fe977e`）
   - `exp_harbor_e1`（`@ 527d246b96`：`data/camera.json`）
   - `exp_harbor_e2`（`@ 9dfab1551e`：`scene/scene_e2.blend`、`motion_e2.json`、`exchange/e2_v1/surfaces.json`、`layers/layers_manifest.json`、`replay/state_gate_e2.js`、`replay/e2_samples.json`）
   - `exp_harbor_work_art/exchange/plate_v1`（`@ a042c28a0f`：`plate.png`、`water.png`、`receiver_deck.png`、`occlusion/static_shadow_mask.png`）
   - `exp_harbor_e3`（`@ 9901620953`：`layers/foreground_e3/{ship_f1_rgba,crate_painterly_rgba}`、`data/rg16_depth/{static_rg16_id.png,ship,crate}`、`scripts/step3_render_f1_f3_and_worker.py`）
   - `exp_harbor_e4`（`@ 14c41cef36`：`layers/e4_replay/water_V2_rgba`）
   - `exp_harbor_e5`（`@ 41dbe3a21f`：`exchange/worker_e5_v1/{scripts/build_e5_worker_rig.py,worker_rgba,worker_rg16_id,deck_A_T3_alpha,worker_e5_manifest.json}`）
2. **运行环境（详见 `exchange/motion_e6_v1/deps_lock.json`）**：
   - `Blender 4.0.2`（自带 Python 3.12 + NumPy，无 PIL 依赖）
   - `Python 3.12` + `numpy 1.26.4` + `Pillow 13.0.0` + `av 19.0.2` + `playwright 1.65.2`（Chromium 浏览器内核）

---

## 3. 关键脚本与可复现命令

```bash
# 0. 基线快照锁定与旧 E2 动作诊断
python3 exp_harbor_e6/scripts/step0_snapshot_and_diagnose_e2.py \
  --e4e5-dir <E4E5_DIR> --e4e5-zip <E4E5_ZIP> --e1-dir <E1_DIR> \
  --e2-dir <E2_DIR> --e5-dir <E5_DIR> --out-dir exp_harbor_e6

# 1. E6 26 骨力学求解、scene_e6_motion.blend 烘焙与机位无关轨道导出
blender --background --python-exit-code 1 --python exp_harbor_e6/scripts/step1_build_e6_motion.py -- \
  --e1-dir <E1_DIR> --e2-dir <E2_DIR> --e3-dir <E3_DIR> --e5-dir <E5_DIR> --out-dir exp_harbor_e6

# 2. 动态层渲染（支持先试拍 --frames 90..177,220..239 再补全 0..89,178..219 --merge-manifest）
blender --background --python-exit-code 1 --python exp_harbor_e6/scripts/step2_render_e6_layers.py -- \
  --blend exp_harbor_e6/scene/scene_e6_motion.blend --e3-dir <E3_DIR> --e5-dir <E5_DIR> \
  --out-dir exp_harbor_e6 --tag e6_f1 --shading-mode f1_painterly --frames 0..239 --render-crate --verify-crate-f120

# 3. 线性 Rec.709 深度合成、重算独占木板影、滑步/七关键帧验收、曲线板与无标记 MP4 编码
python3 exp_harbor_e6/scripts/step3_composite_e6_and_audit.py \
  --e1-dir <E1_DIR> --e2-dir <E2_DIR> --e3-dir <E3_DIR> --e4-dir <E4_DIR> \
  --e5-dir <E5_DIR> --plate-dir <PLATE_V1_DIR> --out-dir exp_harbor_e6 --mode full_10s

# 4. 装配独立审片资源包 & 5. 真实 Chromium 端到端验收
python3 exp_harbor_e6/scripts/step4_build_e6_replay_assets.py \
  --e2-dir <E2_DIR> --plate-dir <PLATE_V1_DIR> --e3-dir <E3_DIR> \
  --e4-dir <E4_DIR> --e5-dir <E5_DIR> --out-dir exp_harbor_e6
python3 exp_harbor_e6/scripts/step5_verify_e6_replay_browser.py --out-dir exp_harbor_e6

# 6. 冻结 exchange/motion_e6_v1/ 与打包独立 ZIP
python3 exp_harbor_e6/scripts/step6_freeze_e6_handoff_and_zip.py \
  --out-dir exp_harbor_e6 --zip-out exp_harbor_e6_v1.zip
```
