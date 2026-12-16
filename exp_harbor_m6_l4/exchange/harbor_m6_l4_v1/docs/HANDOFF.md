# 星火 03 · M6-L4 交接与干净目录复核指南（HANDOFF）

本交接包 `exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/` 严格区分 **（A）无需上游依赖的独立离线审片入口** 与 **（B）需恢复只读上游依赖后才可运行的端到端脚本复现入口**；不包含任何上游实验整树拷贝。

---

## A. 独立离线审片入口（干净目录零依赖，直接可用）

仅提取 `exp_harbor_m6_l4/` 或单独解压 `exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/` 即可离线完成全部审片与机检：

1. **交互式离线审片台（支持 L3→L4 108f 切镜、L4 60f 逐帧、0 LSB 关层、反例 1/2、E2 门控、无字 MP4、Boards 1–4 与成本账本）**：
   ```bash
   python3 exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/scripts/serve_replay.py \
     --dir exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/replay --port 8766
   # 浏览器访问 http://127.0.0.1:8766/index.html （按 F 键切换纯净无 HUD 审片模式）
   ```
2. **无字 720p 短片（24 fps, H.264 `yuv420p`, `+faststart`）**：
   - L3→L4 连续切镜（`108f / 4.50 s`）：`exchange/harbor_m6_l4_v1/movies/m6_l3_to_l4_transition_720p_unmarked.mp4`
   - L4 河港仓库独立片段（`60f / 2.50 s`）：`exchange/harbor_m6_l4_v1/movies/m6_l4_warehouse_f000_059_720p_unmarked.mp4`
3. **静态 QA 对照板（Boards 1–5）**：
   - `exchange/harbor_m6_l4_v1/qa_boards/m6_board1_proxy_guides_and_plate_alignment.png`
   - `exchange/harbor_m6_l4_v1/qa_boards/m6_board2_l4_motion_and_lighting_transition.png`
   - `exchange/harbor_m6_l4_v1/qa_boards/m6_board3_l3_to_l4_continuity_and_contacts.png`
   - `exchange/harbor_m6_l4_v1/qa_boards/m6_board4_catchable_error_traps_and_zero_lsb.png`
   - `exchange/harbor_m6_l4_v1/qa_boards/m6_board5_browser_qa_proof.png`
4. **干净目录校验命令（哈希 + 浏览器实机验收）**：
   ```bash
   # 1. 校验顶层 SHA256SUMS
   (cd exp_harbor_m6_l4 && sha256sum -c SHA256SUMS)

   # 2. 校验 freeze.json 清单内全部文件字节与 SHA-256（清单严格排除自身）
   python3 -c "
   import hashlib, json
   from pathlib import Path
   ex = Path('exp_harbor_m6_l4/exchange/harbor_m6_l4_v1')
   fr = json.loads((ex/'freeze.json').read_text())
   assert all(f['rel_path'] != 'freeze.json' for f in fr['files'])
   for f in fr['files']:
       p = ex / f['rel_path']
       assert p.stat().st_size == f['bytes'], f['rel_path']
       assert hashlib.sha256(p.read_bytes()).hexdigest() == f['sha256'], f['rel_path']
   print('FREEZE OK:', len(fr['files']), 'files,', fr['summary']['total_mib_excluding_self'], 'MiB')
   "

   # 3. 干净目录 Headless Chromium 720p/1080p 验收
   /opt/pyenv/shims/python3 exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/scripts/verify_m6_replay_browser.py \
     --replay-dir exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/replay \
     --out-json /tmp/clean_m6_browser_qa.json
   ```

---

## B. 端到端重建入口（需恢复锁定上游依赖）

在 `exp/harbor-m6-l4` 分支检出后，以下固定上游文件已在仓库同根相对路径就位（只读使用，严禁修改旧目录）：
- `M4`（`63673a19e58f0bb990455313e4ea4c377ebdd79e`）：`exp_harbor_m4/exchange/shelter_m4_v1/scene/scene_m4_shelter_proxy.blend`（含 M1 共享代理 + M4 四柱木棚 + 未改动的 E5 搬运工与 26 骨 `E2_WorkerRig`）及 `static/m4_plate.png`
- `M4b`（`3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58`）：`exp_harbor_m4b/exchange/shelter_m4b_v1/movies/m4b_tierC_ship_water_worker_f111_161_unmarked.mp4`
- `M5`（`4f3ab5e14198159aa823f7c2eb2ee277c08cce16`）：`exp_harbor_m5/exchange/harbor_m5_v1/movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4`、`exp_harbor_m5/replay/{state_gate_e2.js,e2_samples.json}`

如需在任意独立工作区手工恢复上游依赖，可按 `freeze.json` 中 `locked_upstream_inputs` 列的精确 commit SHA 执行只读 `git checkout <sha> -- <path>`。

### 完整复现步骤（固定环境：Blender 4.0.2 + Python 3.12 + PyAV + Playwright）

```bash
# Step 1: 在共享坐标中生成 L4 局部代理、Cam_L4_Warehouse 与 1344x756 光照/白模/0-AA RG16+ID 通道
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_m6_l4/scripts/step1_build_l4_warehouse_proxy.py -- \
  --src-blend exp_harbor_m4/exchange/shelter_m4_v1/scene/scene_m4_shelter_proxy.blend \
  --out-dir exp_harbor_m6_l4 --mode full

# Step 1b: 审计 Style E 静态清底（static/l4_warehouse_plate.png，提示词见 static/prompt_l4_plate_v1.txt）轮廓对齐并输出 Board 1
/usr/bin/python3 exp_harbor_m6_l4/scripts/step1b_audit_plate_alignment_and_board1.py

# Step 2: 零改动复用 26 骨 E2_WorkerRig 与 E5 搬运工，烘焙 60f 入仓/落台/回望动作并渲染 RGBA + 0-AA RG16 + Cycles 地影 + 反例 1
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_m6_l4/scripts/step2_animate_and_render_l4_porter.py -- \
  --scene exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend \
  --ref-blend exp_harbor_m4/exchange/shelter_m4_v1/scene/scene_m4_shelter_proxy.blend \
  --raw-dir /tmp/m6_l4_raw_renders --out-dir exp_harbor_m6_l4

# Step 3: 打包紧 ROI 透明动态层、Rec.709 线性合成 60f、执行全项审计与成本账本并输出 Boards 2–4
/usr/bin/python3 exp_harbor_m6_l4/scripts/step3_composite_audit_and_boards.py \
  --raw-dir /tmp/m6_l4_raw_renders --out-dir exp_harbor_m6_l4

# Step 4: 编码两段无字 720p MP4（L4 60f + L3→L4 108f）并输出 replay/frames/l3_*
/opt/pyenv/shims/python3 exp_harbor_m6_l4/scripts/step4_encode_m6_720p_clips.py

# Step 5: 同步独立审片台、跑 Headless Chromium 720p/1080p QA 并冻结 exchange/harbor_m6_l4_v1/ 与 SHA256SUMS
/usr/bin/python3 exp_harbor_m6_l4/scripts/step5_freeze_m6_handoff.py --out-dir exp_harbor_m6_l4 --stage-replay-only
/opt/pyenv/shims/python3 exp_harbor_m6_l4/scripts/verify_m6_replay_browser.py \
  --replay-dir exp_harbor_m6_l4/replay \
  --out-json exp_harbor_m6_l4/data/m6_browser_qa_report.json \
  --board-out exp_harbor_m6_l4/qa/boards/m6_board5_browser_qa_proof.png
/usr/bin/python3 exp_harbor_m6_l4/scripts/step5_freeze_m6_handoff.py --out-dir exp_harbor_m6_l4
```
