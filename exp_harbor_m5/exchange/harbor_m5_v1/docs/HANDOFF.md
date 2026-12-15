# M5 交接与复现指南（`exp_harbor_m5` / `harbor_m5_v1`）

本文件面向下游审片员与后续回放/美术集成人员，明确区分 **独立审片入口**（仅需干净目录中的 `exp_harbor_m5/`，无需上游仓库或渲染环境）与 **恢复上游后的完整无损复现入口**（需以只读 detached worktree 挂载上游锁定版本）。

---

## 1. 两种入口明确区分

### 入口 A：独立审片（无需恢复上游，干净目录开箱即用）

仅检出或解压 `exp_harbor_m5/`（不依赖 `M3`、`M3b`、`M4`、`M4b`、`E6`）即可完成全部离线审片：

1. **交互式三镜剪辑与逐帧切源审片台（推荐首选）**
   在包含 `exp_harbor_m5/` 的根目录执行：
   ```bash
   python3 exp_harbor_m5/scripts/serve_replay.py --port 8799
   ```
   浏览器打开：
   - `http://127.0.0.1:8799/exp_harbor_m5/replay/`
   - 状态闸门阻断直测：`http://127.0.0.1:8799/exp_harbor_m5/replay/?sample=C01_river_locked_s0` 与 `?sample=missing-id`
   - 审片页内支持：`B_tail_work` 推荐默认两镜 / `B2` 三镜修订 / `B1` 淘汰初版 / `A` 旧两镜基线切换、**一键将尾段棚下切回作业镜消融对照**、`f111–161` 同帧手切三镜、`f060–110` 棚下超范围禁用与零残帧回退、可检故障反例开关、`F` 键纯画面无字模式，以及 3 条同长 720p 无字短片与 4 张静态对照板浏览。
   - **来源诚实说明**：交互画布读取 `exp_harbor_m5/layers/review_frames_720p/`（经 0-LSB 核验的 M3/M4b 锁定层预合成 720p 帧），不代表运行时三镜实时渲染性能。

2. **直接观看同长无字 720p 原速短片（`1280×720` · `24 fps` · `102 帧` · `4.25 s`）**
   - 主对照 A（旧两镜基线）：`exp_harbor_m5/movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4`
   - 主对照 B2（三镜最佳修订 `f096`/`f144`）：`exp_harbor_m5/movies/m5_cutB2_3cam_f060_161_720p_unmarked.mp4`
   - 一键消融实片（推荐默认两镜 `B_tail_work`）：`exp_harbor_m5/movies/m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4`
   - （以上 3 条短片与 4 张静态 QA 对照板均同步冻结于 `exp_harbor_m5/exchange/harbor_m5_v1/`。）

3. **仅含交接包目录的边界说明**
   - `exp_harbor_m5/exchange/harbor_m5_v1/` 为紧凑交接包（未重复打包 `256` 张 720p 交互审片帧）。若仅拷贝 `exchange/harbor_m5_v1/`，可直接播放 `movies/` 下全部 3 条无字短片、阅读 `meta/` 与 `docs/`、查看 `qa_boards/` 全部 4 张对照板；如需运行完整逐帧交互切源页，请保留完整 `exp_harbor_m5/` 目录（含 `layers/review_frames_720p/`）。

---

### 入口 B：恢复锁定上游后的完整无损复现（1344×756 0-LSB 像素级重跑）

`exp/harbor-m5` 派生自 `M4b`（`3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58`），因此 `exp_harbor_m4/` 与 `exp_harbor_m4b/` 已存在于当前分支祖先树中。其余只读依赖（`M3`、`M3b`、`E6`）**严禁合并分支**，请以只读 detached worktree 挂载：

```bash
# 1. 在仓库根目录旁只读挂载锁定上游（不合并分支、不改旧目录）
git worktree add --detach ../starfire_ref_m3  55e01c79e48a570c1396add3c42a07bddcfd76d3
git worktree add --detach ../starfire_ref_m3b ab4ad8cb577a515cbabdf0e9cc99353669fc0161
git worktree add --detach ../starfire_ref_e6  221eaa2eb2c922604f6b8ea26715df07c496b0e1

# 2. Step 1: 重建全部 255 张 1344×756 无损帧 + 720p 审片帧 + 冻结旧工人层反例，并核验 13 帧 0-LSB
/usr/bin/python3 exp_harbor_m5/scripts/step1_reconstruct_3cam_frames.py \
  --m3-dir ../starfire_ref_m3/exp_harbor_m3 \
  --m4-dir ./exp_harbor_m4 \
  --m4b-dir ./exp_harbor_m4b \
  --out-dir ./exp_harbor_m5 \
  --lossless-cache /tmp/m5_lossless_cache

# 3. Step 2: 生成机器可读剪辑表、逐帧世界来源表与 QA 对照板 1–3
/usr/bin/python3 exp_harbor_m5/scripts/step2_build_schedules_and_boards.py \
  --lossless-dir /tmp/m5_lossless_cache \
  --m3-dir ../starfire_ref_m3/exp_harbor_m3 \
  --e6-dir ../starfire_ref_e6/exp_harbor_e6

# 4. Step 3: 编码并解码核验 3 条同长无字 720p 24fps MP4 短片（需 PyAV）
/opt/pyenv/shims/python3 exp_harbor_m5/scripts/step3_encode_m5_720p_clips.py \
  --lossless-dir /tmp/m5_lossless_cache

# 5. Step 4: Headless Chromium 720p & 1080p 自动化验收并生成 QA Board 4
/opt/pyenv/shims/python3 exp_harbor_m5/scripts/verify_m5_replay_browser.py

# 6. Step 5: 冻结 exchange/harbor_m5_v1/、freeze.json 与 SHA256SUMS，清理临时缓存
/usr/bin/python3 exp_harbor_m5/scripts/step4_freeze_m5_handoff.py
rm -rf /tmp/m5_lossless_cache
```

---

## 2. 机器可读接口约定（供后续回放直接消费）

1. **相机切换表（可编辑源）**：`exp_harbor_m5/data/m5_cut_schedule.json`（冻结副本：`exchange/harbor_m5_v1/meta/m5_cut_schedule.json`）
   - 含 4 套剪辑方案分段表（`cutA_2cam`、`cutB1_3cam_initial`、`cutB2_3cam_revised`、`cutB_tail_work_ablation`）、主流程与棚下机位最终裁决、三镜独有信息、正常遮挡 vs 真实空间矛盾记录及两类可检错误反例定义。
2. **逐帧世界来源表**：`exp_harbor_m5/data/m5_world_frame_table.json`（冻结副本：`exchange/harbor_m5_v1/meta/m5_world_frame_table.json`）
   - 严格覆盖 **`worldFrame` `60..161`**（`102` 行，`clipIndex` `0..101`，`24 fps`，`4.2500 s`）。
   - 每行给出：`cutA_cam` / `cutB1_cam` / `cutB2_cam` / `cutB_tail_work_cam`、`camerasAvailable`、`shelterAvailable`（`worldFrame >= 111`）、`shelterTier`（`Tier_C_dynamic` 或 `UNAVAILABLE_OUT_OF_RANGE`）、`phaseE6`、`cratePhase`、`shipmentEventFire`（仅 `f136` 为 `true`）、`workerBodyYawRad`、`shipAssetFrameM3`/`M4b`、`crateAssetFrame`、`shelterOcclusion`、`reviewFrame720pRel` 及各机位锁定上游层相对路径 `upstreamSourceRel`。
3. **时间、坐标与色彩硬约束**
   - 帧号一律采用 **世界时间帧号（`f060..f161`）**，严禁把 `clipIndex`（`0..101`）当世界帧。
   - 棚下镜头严禁拉长至 `f164` 或补重复帧；`f060..f110` 超范围时严禁显示旧缓存残帧。
   - 坐标系：Blender 右手系 Z-up 米制（`1 unit = 1 m`），图像坐标原点左上角 `(0, 0)`；色彩空间 sRGB 8-bit，MP4 为 H.264 `yuv420p` (`CRF 17`, `+faststart`)。
   - 换镜不重置任务进度，一次正向播放仅在 `f136` 计 1 次落货（拖动回看与切镜不重复结算），`C01_river_locked_s0` 与 `missing-id` 同步清屏且 `simDispatch = 0`。

---

## 3. 干净目录自检命令

在任意空目录验证独立审片包完整性与无上游浏览器自检：

```bash
mkdir -p /tmp/m5_clean_verify
git archive HEAD exp_harbor_m5 | tar -x -C /tmp/m5_clean_verify
(cd /tmp/m5_clean_verify/exp_harbor_m5 && sha256sum -c SHA256SUMS)
/opt/pyenv/shims/python3 /tmp/m5_clean_verify/exp_harbor_m5/scripts/verify_m5_replay_browser.py \
  --serve-root /tmp/m5_clean_verify --skip-board
rm -rf /tmp/m5_clean_verify
```
