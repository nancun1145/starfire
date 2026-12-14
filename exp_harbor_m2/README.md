# `exp_harbor_m2/` · 星火 01 双机位共用新版搬运动作交付入口

> **Git 状态提示**：本轮默认**未推送远端**，交付本地独立目录 `exp_harbor_m2/` 与可下载压缩包 `exp_harbor_m2_v1.zip`。仅在收到本轮明确推送授权后，才将新增目录 `exp_harbor_m2/` 推送至独立分支 `exp/harbor-m2`（基于 `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431`，不强推、不合并、不发布、不覆盖其他实验）。

---

## 1. 离线审片快速打开（零外部运行时依赖）

解压 `exp_harbor_m2_v1.zip`（或进入 `exp_harbor_m2/`），直接在该目录启动任意静态 HTTP 服务即可完整离线审片：

```bash
cd exp_harbor_m2
python3 -m http.server 8766
# 浏览器打开：
# http://127.0.0.1:8766/replay/index.html?sample=C13_wonder_100pct_complete&frame=111
```

- **交互功能**：单一世界时钟播放装卸段 `f060–164`（24 fps）、暂停/逐帧（`←/→`）、**暂停同帧换镜（`[1]` 作业镜 / `[2]` 回望镜 / `[C]` 切镜，时钟不前进）**、4 个单列静帧直达（`f000/030/204/239`）、7 关键帧 M2 新动作 vs M1 旧动作回望对照、6 层独立开关（全关动态层 0 差还原各自清底，关船同步清零水面）、`f136` 一次性装运事件（拖动/切镜不重复触发，仅点「重播」复位，`simDispatch = 0`）、`C01_river_locked_s0` 未建态阻断门控、`F` 纯画全屏与 `1.0×` 无标记视频播放。
- **无标记原速审片片（`movies/`，短片第 0 帧 = 世界 `f060`，105 帧 = `4.375 s`）**：
  - `m2_dual_roundtrip_cut_1080p_unmarked.mp4` / `720p`：**往返切镜主片**（`f060–115` 作业镜 → **`f116` 蓄力上送中段切至回望镜** → `f116–137` 覆盖离手/索具遮挡/落凳 → **`f138` 落凳后切回作业镜** → `f138–164` 转身空返）
  - `m2_lookback_e6_{1080p,720p}_unmarked.mp4`、`m2_work_e6_1080p_unmarked.mp4`、`m1_lookback_old_e2_1080p_unmarked.mp4`
- **4 个单列抽样静帧（`stills/`，不拼凑十秒）**：`f{000,030,204,239}_{work_e6,lookback_m2}.png`
- **对比与反例图板（`qa/boards/`）**：`m2_board1_trial7_3way_fullframe.png`、`m2_board2_trial7_3way_crops_and_id.png`、`m2_board3_failure_case_e2_f111.png`、`m2_board4_4stills_dual.png`、`m2_board5_loading_timeline_dual.png`

---

## 2. 外部依赖清单（仅从头重跑脚本时需要；审片无需外部文件）

1. **只读上游固定提交**：
   - `exp_harbor_m1`（分支 `exp/harbor-m1`，提交 `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431`）：完整目录（含 `scene/scene_m1_shared_proxy.blend`、`exchange/lookback_m1_v1/`）
   - `exp_harbor_e6`（分支 `exp/harbor-e6`，提交 `221eaa2eb2c922604f6b8ea26715df07c496b0e1`）：完整目录（含 `exchange/motion_e6_v1/`、`data/motion_e6.json`、`layers/`、`replay/`）
   - `exp_harbor_work_art`（提交 `a042c28a0f746ebb1b6ecced053f133c31269795`）：`exchange/plate_v1/{plate.png,camera.json}`
   - `exp_harbor_e3`（提交 `9901620953a02327b86d47400652cd495a568bad`）：`scripts/step3_render_f1_f3_and_worker.py`（木箱 F1 着色器构建函数）
   - `exp_harbor_e4`（提交 `14c41cef36c703a18ac28b4341dcab21c4096641`）：`scripts/step1_render_water_passes.py`（`build_water_sunvis_material`）
2. **运行环境（见 `exchange/dual_motion_m2_v1/meta/deps_lock.json`）**：
   - `Blender 4.0.2`（纯自带 Python + NumPy，无外部 PIL 依赖）
   - `Python 3.12` + `numpy` + `Pillow` + `av` + `playwright`（Chromium）

---

## 3. 零硬编码可复现命令

```bash
# 0. 核验上游冻结包哈希、实际相机矩阵与 15 锚点投影
python3 exp_harbor_m2/scripts/step0_audit_m2_inputs.py \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --plate-v1-dir <PLATE_V1_DIR> --out-dir exp_harbor_m2

# 1A. 先试换 7 个最有区别的关键帧（验证 3D 骨骼求值与离手后箱层 0px 复用）
blender --background --python-exit-code 1 --python exp_harbor_m2/scripts/step1_build_m2_scene_and_render.py -- \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --e3-dir <E3_DIR> --e4-dir <E4_DIR> \
  --out-dir exp_harbor_m2 --motion-source e6_json \
  --frames 103,111,120,123,130,136,161 --crate-mode all_requested --save-blend --verify-post-release-crate

# 1B. 构造并检出 f111 故意读回旧 E2 反例
blender --background --python-exit-code 1 --python exp_harbor_m2/scripts/step1_build_m2_scene_and_render.py -- \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --e3-dir <E3_DIR> --e4-dir <E4_DIR> \
  --out-dir exp_harbor_m2 --motion-source e2_legacy_fail --frames 111 --crate-mode all_requested

# 2A. 生成 7 帧三画面对照板与反例板（先目视审片通过）
python3 exp_harbor_m2/scripts/step2_composite_m2_and_audit.py \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --out-dir exp_harbor_m2 --mode trial7

# 1C. 补全剩余 102 帧（离手后货箱 17 帧复用 M1，仅重烘 62 个离手前姿态）
blender --background --python-exit-code 1 --python exp_harbor_m2/scripts/step1_build_m2_scene_and_render.py -- \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --e3-dir <E3_DIR> --e4-dir <E4_DIR> \
  --out-dir exp_harbor_m2 --motion-source e6_json \
  --frames "0,30,60..102,104..110,112..119,121..122,124..129,131..135,137..160,162..164,204,239" \
  --crate-mode pre_release_only --merge-manifest

# 2B. 合成全部 109 帧、导出 4 静帧、编码 6 条无标记 MP4 与时间线板
python3 exp_harbor_m2/scripts/step2_composite_m2_and_audit.py \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --out-dir exp_harbor_m2 --mode full109 --crate-reuse-post

# 3. 装配独立离线审片资源包 & 4. 真实 Chromium 端到端验收
python3 exp_harbor_m2/scripts/step3_stage_replay_and_build_page.py \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --out-dir exp_harbor_m2
python3 exp_harbor_m2/scripts/step4_verify_m2_replay_browser.py --out-dir exp_harbor_m2

# 5. 冻结 exchange/dual_motion_m2_v1/freeze.json 与打包独立 ZIP
python3 exp_harbor_m2/scripts/step5_freeze_m2_handoff_and_zip.py \
  --m1-dir <M1_DIR> --e6-dir <E6_DIR> --out-dir exp_harbor_m2 --zip-out exp_harbor_m2_v1.zip
```
