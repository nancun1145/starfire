# 星火 G1 · 离线交接与完整复现指南 (`HANDOFF.md`)

本交接包对应分支 `exp/ocean-g1` 的独立新增目录 `exp_ocean_g1/`，冻结交接目录位于 **`exp_ocean_g1/exchange/ocean_g1_v1/`**。以下严格区分 **“独立离线审片入口（零上游依赖）”** 与 **“完整管线复现入口”**。

---

## 一、独立离线审片入口（任意干净目录即开即审，无需上游分支）

只需拿到 `exp_ocean_g1/exchange/ocean_g1_v1/`（或仅导出 `exp_ocean_g1/`），即可在不恢复任何上游实验目录的前提下完成全部人工审片与哈希核验：

### 1. 核验交接包完整度与哈希
```bash
cd exp_ocean_g1/exchange/ocean_g1_v1
sha256sum -c SHA256SUMS
```

### 2. 启动离线交互审片台（支持 `720p / 1080p`、纯净审片 `F`、0 LSB 关层与两例反例）
```bash
python3 exp_ocean_g1/scripts/serve_replay.py \
  --dir exp_ocean_g1/exchange/ocean_g1_v1/replay \
  --port 8765
# 浏览器打开：http://127.0.0.1:8765/index.html
```
审片台内置四大页签：
1. **交互逐帧审片与门控**：`f000..f059` 逐帧播放/拖动、`动态层开/关 (0 LSB)`、反例 1（`ocean_warm_color_leak`）/反例 2（`coral_arch_depth_missing`）一键切换、复用 `state_gate_e2.js` 的 `C13 / C01 / missing-id` 阻断清画、实时显示 `warm_pct = 0.0000%`、离底高度、深度雾距与珊瑚拱 `ID=52` 遮挡像素，按 `F` 键进入无 HUD 纯净全画幅模式。
2. **无字 720p 短片 (MP4)**：直播 `movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4`（`1280×720, 24 fps, 60f / 2.50 s`）。
3. **静态 QA 对照板 (Boards 1–4)**：高清审阅代理对齐、灰模四视图剪影、60 帧运动曲线与 2× 接触放大、纯水栖红线与两例反例红标检出。
4. **陆地 → 深海第二生态迁移账本**：实时渲染 `data/g1_migration_cost_ledger.json`。

### 3. 直接离线审阅静态材料与原片
- 无字 720p24 原片：`exp_ocean_g1/exchange/ocean_g1_v1/movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4`
- 5 张 QA 对照板：`exp_ocean_g1/exchange/ocean_g1_v1/boards/g1_board1..5_*.png`
- 6 张无损原分辨（`1344×756`）关键帧静帧：`exp_ocean_g1/exchange/ocean_g1_v1/key_stills/`
- 结构化实测与迁移账本 JSON：`exp_ocean_g1/exchange/ocean_g1_v1/data/`

### 4. 在干净目录运行 Headless Chromium 自动化 QA（可选）
```bash
/opt/pyenv/shims/python3 exp_ocean_g1/scripts/verify_g1_replay_browser.py \
  --replay-dir exp_ocean_g1/exchange/ocean_g1_v1/replay \
  --report-out /tmp/g1_clean_browser_qa.json \
  --port 18779
```

---

## 二、完整管线复现入口（需在 `exp/ocean-g1` 仓库根运行）

> **依赖说明**：G1 的 3D 代理、14 骨非类人海生骨架、60 帧渲染、Rec.709 合成与无字 MP4 均**零依赖陆地上游 `.blend` 或 `E2_WorkerRig`**；仅 Step 4 生成“陆地 vs 深海迁移账本”时只读参考基线仓库中的 `exp_harbor_m6_l4/data/m6_l4_cost_ledger.json` 与 `exp_harbor_e7/data/e7_reuse_savings_ledger.json`（已随基线提交 `2374210f` 位于分支历史中）。

```bash
# 1. 重建深海洋流商港 L3 3D 代理与 1344x756 全分辨引导图（白模/深度雾/0-AA RG16+ID/法线/掩码）
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_ocean_g1/scripts/step1_build_ocean_harbor_proxy.py -- \
  --mode full --out-dir exp_ocean_g1

# 2. （复用锁定清底 static/g1_ocean_plate.png；如需重绘 AI 清底请用 static/prompt_g1_plate_v1.txt）
#    运行纯水栖零暖色扫描与轮廓对齐审计 + 生成 Board 1
/usr/bin/python3 exp_ocean_g1/scripts/step1b_audit_ocean_plate_and_board1.py

# 3. 构建独立 14 骨非类人海生骨架 G1_AquaticCarrierRig、60 帧立体洋流动画、3D 接触审计与灰模四视图 + Board 2
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_ocean_g1/scripts/step2_build_aquatic_carrier_and_gray_audit.py -- \
  --scene exp_ocean_g1/scene/scene_g1_ocean_harbor.blend --out-dir exp_ocean_g1
/usr/bin/python3 exp_ocean_g1/scripts/step2b_build_board2_gray_audit.py

# 4. 渲染 60 帧深海 F1 RGBA、反例 1（暖色泄露）、0-AA 深度/ID 与散射海底柔影（输出至 /tmp/g1_raw_renders）
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_ocean_g1/scripts/step3_render_aquatic_60f.py -- \
  --scene exp_ocean_g1/scene/scene_g1_ocean_harbor.blend \
  --raw-dir /tmp/g1_raw_renders --out-dir exp_ocean_g1

# 5. 紧 ROI 打包、高度柔化海底暗影合成、60 帧纯水栖红线/0 LSB 校验、两例反例、Boards 3-4 与迁移账本
/usr/bin/python3 exp_ocean_g1/scripts/step4_composite_audit_and_boards.py

# 6. 编码无字 720p24 H.264 MP4 并逐帧解码回检纯水栖红线
/opt/pyenv/shims/python3 exp_ocean_g1/scripts/step5_encode_g1_720p_mp4.py

# 7. 同步审片台、执行 Headless Chromium 720p/1080p QA（生成 Board 5）并冻结交接包
/usr/bin/python3 exp_ocean_g1/scripts/step6_freeze_g1_handoff.py --sync-only
/opt/pyenv/shims/python3 exp_ocean_g1/scripts/verify_g1_replay_browser.py \
  --replay-dir exp_ocean_g1/replay \
  --report-out exp_ocean_g1/data/g1_browser_qa_report.json \
  --board-out exp_ocean_g1/qa/boards/g1_board5_browser_qa_proof.png --port 18771
/usr/bin/python3 exp_ocean_g1/scripts/step6_freeze_g1_handoff.py
```
