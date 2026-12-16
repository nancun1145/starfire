# 星火 G2 · 离线交接与完整复现指南 (`HANDOFF.md`)

本交接包对应分支 `exp/ocean-g2`（严格派生自 G1 提交 `b570cfcb24ae26cf4e65ca1cb717630f5206beb6`）的独立新增目录 `exp_ocean_g2/`，冻结交接目录位于 **`exp_ocean_g2/exchange/ocean_g2_v1/`**。以下严格区分 **“独立离线审片入口（零上游依赖）”** 与 **“恢复上游 G1 后才能运行的完整复现入口”**。

---

## 一、独立离线审片入口（任意干净目录即开即审，无需上游分支）

只需导出 `exp_ocean_g2/exchange/ocean_g2_v1/`（或仅导出 `exp_ocean_g2/`），即可在不恢复 `exp_ocean_g1/` 或任何上游实验的前提下完成全部人工审片、交互回放、视频播放与哈希核验：

### 1. 核验交接包完整度与哈希
```bash
cd exp_ocean_g2/exchange/ocean_g2_v1
sha256sum -c SHA256SUMS
```

### 2. 启动离线交互审片台（支持 `720p / 1080p`、纯净审片 `F`、`L2/L3/切镜`、`U0↔U1`、0 LSB 与两例反例）
```bash
python3 exp_ocean_g2/scripts/serve_replay.py \
  --dir exp_ocean_g2/exchange/ocean_g2_v1/replay \
  --port 8766
# 浏览器打开：http://127.0.0.1:8766/index.html
```
审片台内置四大页签：
1. **交互逐帧与门控**：支持 `L2→L3 连续切镜`（`f000–f023` 海盆 L2 → `f024–f059` 商港 L3）、`海盆 L2 俯瞰`、`商港 L3 双海生同框` 三模式；`U1 导流灯塔开 / U0 基础态 (0 LSB)` 一键切换；`双海生动态层开 / 关 (0 LSB)` 全四张静态底图精确还原；反例 1（`g2_cross_cam_upgrade_mismatch`）与反例 2A/2B（`warm_leak @ f038` / `rig_drift + depth_flip @ f020`）一键检视；复用 `state_gate_e2.js` 的 `C13 / C01 / missing-id` 阻断清画；按 `F` 键进入无 HUD 纯净全画幅模式。
2. **无字 720p 短片 (2 支 MP4)**：直播 `g2_l2_to_l3_cut_copresence_f000_059_720p_unmarked.mp4` 与 `g2_l3_dual_swimmer_copresence_f000_059_720p_unmarked.mp4`。
3. **静态 QA 对照板 (Boards 1–4)**：高清审阅海盆 L2 对齐与 `U0→U1` 双机位同步、14 骨二职业灰模剪影与 R16 ORCO F3 2× 近景对比、双海生同框与 `max()` 柔影/均亮遥测、以及纯水栖红线与双反例拦截。
4. **G1 首件 vs G2 复用省工账本**：实时渲染 `data/g2_reuse_savings_ledger.json`。

### 3. 直接离线审阅静态材料与原片
- 两支无字 720p24 原片：`exp_ocean_g2/exchange/ocean_g2_v1/movies/`
- 5 张 QA 对照板：`exp_ocean_g2/exchange/ocean_g2_v1/boards/g2_board1..5_*.png`
- 12 张无损原分辨（`1344×756`）L2/L3 关键帧静帧：`exp_ocean_g2/exchange/ocean_g2_v1/key_stills/`
- 结构化实测与实证省工账本 JSON：`exp_ocean_g2/exchange/ocean_g2_v1/data/`

### 4. 在干净目录运行 Headless Chromium 自动化 QA（独立于上游）
```bash
/opt/pyenv/shims/python3 exp_ocean_g2/scripts/verify_g2_replay_browser.py \
  --replay-dir exp_ocean_g2/exchange/ocean_g2_v1/replay \
  --report-out /tmp/g2_clean_browser_qa.json \
  --port 18779
```

---

## 二、完整管线复现入口（需在包含只读上游 `exp_ocean_g1/` 的 `exp/ocean-g2` 仓库根运行）

> **上游只读依赖说明**：以下全量重建脚本严格只读继承 `exp_ocean_g1/`（提交 `b570cfcb`）中的 `scene/scene_g1_ocean_harbor.blend`、`static/g1_ocean_plate.png`、`static/g1_static_rg16_id.png`、`static/g1_seabed_receiver_mask.png`、`layers/g1_runtime/` 与 `data/g1_*.json`，**严禁修改或重复提交 `exp_ocean_g1/` 任何文件**。

```bash
# 1. 在 G1 共享世界坐标中延展海盆外缘 (ID=58 补充设计)、架设 Cam_G2_BasinOverview (26mm)
#    并构建跨机位设施升级 U1_CurrentRingBeacon (ID=57)，输出 L2 全分辨引导与 L2/L3 独立 U1 通道
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_ocean_g2/scripts/step1_build_basin_l2_and_u1.py -- \
  --g1-scene exp_ocean_g1/scene/scene_g1_ocean_harbor.blend --mode full --out-dir exp_ocean_g2
/usr/bin/python3 exp_ocean_g2/scripts/step1_postprocess_l2_guides.py

# 2. （复用锁定海盆 L2 清底 static/g2_basin_l2_plate_u0.png；如需重绘请参考 static/prompt_g2_l2_plate_v1.txt）
#    运行 L2 纯水栖零暖色扫描、轮廓对齐与 L2/L3 U0->U1 同步审计 + 生成 Board 1
/usr/bin/python3 exp_ocean_g2/scripts/step1b_audit_l2_plate_and_u1_board1.py

# 3. 零改动克隆 14 骨 G1_AquaticCarrierRig (0.000000m 漂移) 派生第二海生职业 (G2_Role2 巡检鳐)
#    构建 Rest-Locked ORCO F3 着色器、60f 3D 间距/接触审计、灰模四视图与 2x 近景对照 + Board 2
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_ocean_g2/scripts/step2_build_role2_scout_and_gray_audit.py -- \
  --scene exp_ocean_g2/scene/scene_g2_ocean_basin.blend --out-dir exp_ocean_g2
/usr/bin/python3 exp_ocean_g2/scripts/step2b_build_board2_role2_gray_and_orco.py

# 4. 渲染双机位 60f 动态层（L3 巡检鳐 + Trap 2 暖泄露 + L2 巡检鳐 + L2 G1 连续性通道；支持 --resume）
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_ocean_g2/scripts/step3_render_role2_dualcam_60f.py -- \
  --scene exp_ocean_g2/scene/scene_g2_ocean_basin.blend \
  --raw-dir /tmp/g2_raw_renders --out-dir exp_ocean_g2

# 5. 紧 ROI 打包、双机位三路 0-AA 深度排序与 max() 柔影并集合成（L3 只读复用 G1 运行时）、
#    纯水栖红线/0 LSB/R16 均亮校验、两例反例、Boards 3-4 与 G1 vs G2 实测省工账本
/usr/bin/python3 exp_ocean_g2/scripts/step4_composite_copresence_traps_and_boards.py

# 6. 编码两支无字 720p24 H.264 MP4 并逐帧解码回检纯水栖红线
/opt/pyenv/shims/python3 exp_ocean_g2/scripts/step5_encode_g2_720p_mp4s.py

# 7. 同步审片台、执行 Headless Chromium 720p/1080p QA（生成 Board 5）并冻结交接包
/usr/bin/python3 exp_ocean_g2/scripts/step6_freeze_g2_handoff.py --sync-only
/opt/pyenv/shims/python3 exp_ocean_g2/scripts/verify_g2_replay_browser.py \
  --replay-dir exp_ocean_g2/replay \
  --report-out exp_ocean_g2/data/g2_browser_qa_report.json \
  --board-out exp_ocean_g2/qa/boards/g2_board5_browser_qa_proof.png --port 18772
/usr/bin/python3 exp_ocean_g2/scripts/step6_freeze_g2_handoff.py
```
