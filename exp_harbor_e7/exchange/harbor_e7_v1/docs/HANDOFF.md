# E7 交接与复现指南（`exp_harbor_e7` / `harbor_e7_v1`）

本文件严格区分 **独立审片入口**（仅需干净目录中的 `exp_harbor_e7/`，无需上游仓库或 Blender）与 **恢复上游后的完整无损复现入口**（需以只读 detached worktree 挂载锁定上游并运行 Blender 4.0.2）。

---

## 1. 两种入口明确区分

### 入口 A：独立审片（干净目录零依赖，无需恢复上游）

1. **离线交互式双机位、双人同框与反例审片台（推荐首选）**
   在包含 `exp_harbor_e7/` 的任意干净目录执行：
   ```bash
   python3 exp_harbor_e7/scripts/serve_replay.py --port 8797
   ```
   本地浏览器打开 `http://127.0.0.1:8797/exp_harbor_e7/replay/`：
   - **Tab 1（双机位逐帧审片）**：`e7_f000..f059`（`24 fps / 2.50 s`）支持 `Cam_E0_Work` ⇄ `Cam_M1_Lookback` 同帧切换、**关层 `0 LSB` 底图核验**、**两类可机检错误反例开关**（未更新深度/T3影、+140 mm 脱手木槌）、E2 状态闸门（`C01_river_locked_s0` / `missing-id` 零像素清屏且 `simDispatch = 0`）与 `F` 键纯画面无字模式。
   - **Tab 2（双人同框）**：直观检视 `World f111 / f136 / f161` × 双机位（锁定 E6 搬运工 + E7 围裙木匠同框，间距 `> 4.4 m`、`0 px` 重叠、`max()` 阴影并集）。
   - **Tab 3（无字 720p 短片）** 与 **Tab 4（全部 5 张静态对照板）**。

2. **直接播放无字 720p 原速短片（`1280×720` · `24 fps` · `60 帧` · `2.50 s`）**
   - 近景作业镜：`exp_harbor_e7/movies/e7_role2_work_f000_059_720p_unmarked.mp4`
   - 远景回望镜：`exp_harbor_e7/movies/e7_role2_lookback_f000_059_720p_unmarked.mp4`

3. **仅含冻结交接包 `exchange/harbor_e7_v1/` 的边界说明**
   - `exchange/harbor_e7_v1/` 包含完整的 **Role 2 双机位运行增量层**（`layers/role2_{work,lookback}/{rgba,rg16_id,deck_t3_alpha}/`，仅 `1.23 MiB`）、可编辑 `scene/scene_e7_second_role.blend`、2 条无字 720p MP4、全部 5 张 QA 对照板、全套 JSON 审计与复用账本、复现脚本及中文文档；未重复打包 130 张 720p 交互审片帧（交互审片台运行需保留完整 `exp_harbor_e7/` 目录）。

---

### 入口 B：恢复锁定上游后的完整无损复现（Blender 4.0.2 + Python）

`exp/harbor-e7` 派生自 M5（`4f3ab5e14198159aa823f7c2eb2ee277c08cce16`），严禁合并其他分支；请先以只读 detached worktree 挂载上游锁定版本：

```bash
# 1. 只读恢复上游依赖（不合并分支、不改旧目录）
git worktree add --detach ../starfire_ref_e5  41dbe3a21f3f94d7215de690f44ecbf0f21b7f07
git worktree add --detach ../starfire_ref_e6  221eaa2eb2c922604f6b8ea26715df07c496b0e1
git worktree add --detach ../starfire_ref_m3  55e01c79e48a570c1396add3c42a07bddcfd76d3
git worktree add --detach ../starfire_ref_m3b ab4ad8cb577a515cbabdf0e9cc99353669fc0161

# 2. Step 1: 构建 6 件 E7_Role2_* 模块 + 60f 动画 + 3D 接触审计 + 灰模剪影渲染
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
/usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e7/scripts/step1_build_e7_role2_and_gray_audit.py -- \
  --e5-dir ../starfire_ref_e5/exp_harbor_e5 \
  --e6-dir ../starfire_ref_e6/exp_harbor_e6 \
  --out-dir ./exp_harbor_e7
/usr/bin/python3 exp_harbor_e7/scripts/step1b_make_gray_silhouette_board.py

# 3. Step 2: 渲染双机位 60f 角色 F1 RGBA + 0-AA RG16+ID + Lookback T3 光追投影 + 脱手反例
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
/usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e7/scripts/step2_render_e7_dualcam_f1.py -- \
  --scene ./exp_harbor_e7/scene/scene_e7_second_role.blend \
  --raw-dir /tmp/e7_raw_renders \
  --out-dir ./exp_harbor_e7

# 4. Step 3: 紧凑 ROI 打包 + 双机位合成 + 双人同框 f111/136/161 + 门禁审计 + Boards 2-4 + 省工账本
/usr/bin/python3 exp_harbor_e7/scripts/step3_pack_composite_and_audit_e7.py \
  --raw-dir /tmp/e7_raw_renders \
  --m3-dir ../starfire_ref_m3/exp_harbor_m3 \
  --e5-dir ../starfire_ref_e5/exp_harbor_e5 \
  --e6-dir ../starfire_ref_e6/exp_harbor_e6 \
  --comp-cache /tmp/e7_comp_cache

# 5. Step 4: PyAV 编码并解码核验双机位无字 720p MP4
/opt/pyenv/shims/python3 exp_harbor_e7/scripts/step4_encode_e7_720p_clips.py \
  --comp-cache /tmp/e7_comp_cache

# 6. Step 5: Headless Chromium 720p/1080p 验收 + 冻结交接包 + 清理临时目录
/opt/pyenv/shims/python3 exp_harbor_e7/scripts/verify_e7_replay_browser.py
/usr/bin/python3 exp_harbor_e7/scripts/step5_freeze_e7_handoff.py
rm -rf /tmp/e7_raw_renders /tmp/e7_comp_cache
```

---

## 2. 干净目录核验命令

```bash
mkdir -p /tmp/e7_clean_verify
git archive HEAD exp_harbor_e7 | tar -x -C /tmp/e7_clean_verify
(cd /tmp/e7_clean_verify/exp_harbor_e7 && sha256sum -c SHA256SUMS)
/opt/pyenv/shims/python3 /tmp/e7_clean_verify/exp_harbor_e7/scripts/verify_e7_replay_browser.py \
  --serve-root /tmp/e7_clean_verify --skip-board
rm -rf /tmp/e7_clean_verify
```
