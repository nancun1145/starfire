# 《星火》实验 07（H3）——复跑命令、关键源文件与交接说明（HANDOFF.md）

## 1. 仓库、分支与交付包状态

- **上游仓库（只读基线）**：`https://github.com/nancun1145/starfire`
- **父版本提交**：`ffa143041e01e9a947411b73df37603da393df59`（分支 `exp/orbit-station-h1`）
- **H2A 只读输入提交**：`443d8d039347bc47b483b5efac0e88765240a850`（分支 `exp/orbit-h2a`，`exchange/station_v1/` 与 `exchange/cowl_v1/`）
- **本实验本地工作分支**：`exp/orbit-h3`（位于独立工作副本 `/home/antigravity/work_h3_repo`，仅新增 `exp_orbit_h3/`，原始 `/home/antigravity/nancun1145/starfire` 未改动）
- **远端推送状态**：**尚未推送到远端 GitHub（未授权推送）**；默认交付为可下载压缩包 `/home/antigravity/exp_orbit_h3_deliverable.zip`（不含临时 6.2 GB EXR 序列，解压即可本地静态服务打开交互播放器与全部报告/视频/图板）。若您后续明确授权推送，可直接执行 `git push -u origin exp/orbit-h3`（不强推）。
- **交接冻结目录**：`exp_orbit_h3/exchange/h3_eval_v1/`（详见 `freeze.json` 与 `freeze.json.sha256`；精确哈希见 `exchange/h3_eval_v1_summary.json` 与最终交付汇报）。

---

## 2. 一键本地查看（交互播放器与成片）

1. 解压 `exp_orbit_h3_deliverable.zip`（或在本地仓库切至 `exp/orbit-h3` 分支）。
2. 在 `exp_orbit_h3/` 目录启动任意本地静态 HTTP 服务（无需联网，零外部依赖）：
   ```bash
   cd exp_orbit_h3
   python3 -m http.server 8080
   ```
3. 浏览器打开 `http://127.0.0.1:8080/index.html`：
   - 快捷键 **`1` = P 实时** / **`2` = O 离线分层** / **`3` = K 离线精绘** / **`Space` = 播放暂停** / **`←` `→` = 逐帧步进** / **`H` = 隐显 HUD**。
   - 右侧面板支持同帧分屏（`P|K`、`P|O`）、独立分层开关（母星/固定轴/可换前罩/旋转环/穿梭船）、8 态切换（未覆盖态自动弹窗保护，不偷偷回落）、以及诊断反例开关（强制穿梭船不透明、B 机位错光、强贴 Cam A K 绘片）。
4. 原速成片直接位于 `exp_orbit_h3/deliverables/`：
   - 重点遮挡短片（`t = 6.5–9.2s`，82 帧 @ 30fps）：`clip_POK_compare_6p5_9p2.mp4` 及独立 `clip_P / clip_O / clip_K`
   - 完整 10 秒（300 帧 @ 30fps）：`full_POK_compare_10s.mp4` 及独立 `full_P / full_O / full_K`

---

## 3. 完整确定性复跑命令（从空目录 / 仓库根 `work_h3_repo` 执行）

依赖环境：`Blender 4.0.2`、`FFmpeg 6.1.1`、`Python 3.12`（锁定版本见 `exchange/h3_eval_v1/scripts/requirements_locked.txt`：`numpy`, `scipy`, `opencv-python-headless`, `Pillow`, `OpenEXR`, `playwright` Chromium）。

```bash
# 1. 复现 H2 实时基准 P（1080p 0 漂移校验 + 母星底板 + 短片 82f + 全段 300f）
python3 -B exp_orbit_h3/tools/reproduce_p.py
python3 -B exp_orbit_h3/tools/reproduce_p.py --full-10s

# 2. 离线渲染 O 对齐验证（720p/1080p + 2 个转换负例）与量化核对
blender -b --python-exit-code 1 --python exp_orbit_h3/tools/render_offline_o.py -- \
  --mode align_verify --out-dir exp_orbit_h3/renders/o_align --samples-static 32
python3 -B exp_orbit_h3/tools/verify_o_alignment.py

# 3. 确定性生成 UV 绑定厚涂 K 纹理（已通过空目录位级 SHA-256 复跑校验）
python3 -B exp_orbit_h3/tools/build_k_uv_textures.py

# 4. 烘焙 O 与 K 全段 300f+t10s 序列（建议 2-vCPU 环境按 55 帧分批以防超时，支持 --skip-existing 续跑）
blender -b --python-exit-code 1 --python exp_orbit_h3/tools/render_offline_o.py -- \
  --mode full_10s --out-dir exp_orbit_h3/renders/o_seq_720p --width 1280 --height 720 \
  --samples-static 64 --samples-dynamic 16 --skip-existing
blender -b --python-exit-code 1 --python exp_orbit_h3/tools/render_offline_o.py -- \
  --mode full_10s --out-dir exp_orbit_h3/renders/k_seq_720p --width 1280 --height 720 \
  --samples-static 64 --samples-dynamic 16 \
  --paint-textures exp_orbit_h3/paint_sources/k_uv_textures --skip-existing

# 5. 烘焙 8 态代表帧（用于 Cam B 换光验证与 K 静片失效审计）
blender -b --python-exit-code 1 --python exp_orbit_h3/tools/render_offline_o.py -- \
  --mode states_8 --out-dir exp_orbit_h3/renders/o_states_8 --width 1280 --height 720 --samples-static 24

# 6. 执行短片门控（含静态 K 精绘、1:1 裁切板、MP4 与独立 T9 探针）及全段 10s 合成
python3 -B exp_orbit_h3/tools/run_short_clip_gate.py \
  --o-dir exp_orbit_h3/renders/o_seq_720p --k-dir exp_orbit_h3/renders/k_seq_720p \
  --frame-start 195 --frame-end 276 --tag clip --run-t9
python3 -B exp_orbit_h3/tools/run_short_clip_gate.py \
  --o-dir exp_orbit_h3/renders/o_seq_720p --k-dir exp_orbit_h3/renders/k_seq_720p \
  --frame-start 0 --frame-end 299 --tag full_10s

# 7. 导出交互播放器轻量化分层资产（38.98 MB）
python3 -B exp_orbit_h3/tools/export_web_layers.py \
  --o-dir exp_orbit_h3/renders/o_seq_720p --k-dir exp_orbit_h3/renders/k_seq_720p \
  --states-dir exp_orbit_h3/renders/o_states_8 --out-dir exp_orbit_h3/web_layers \
  --frame-start 0 --frame-end 299

# 8. 执行统一 8 态双分辨率 QA（含 H1 旧缺陷对比、反例检出、性能围栏与零泄漏）
python3 -B exp_orbit_h3/tools/run_qa_h3.py

# 9. 冻结 h3_eval_v1、运行空目录确定性复跑并打包可下载 ZIP
python3 -B exp_orbit_h3/tools/package_h3_eval_v1.py
```

---

## 4. 关键源文件与失败证据索引

### 4.1 核心代码与配置
- `exp_orbit_h3/paired_input.json` —— 06/07 配对冻结输入契约与 SHA-256 核对记录
- `exp_orbit_h3/tools/reproduce_p.py` & `exp_orbit_h3/js/h3_p_renderer.js` —— 零漂移 H2A 实时基线 P 复现器
- `exp_orbit_h3/tools/render_offline_o.py` —— Blender 4.0.2 Cycles 多通道 EXR 离线分层渲染器（含解析裁剪框与 2 个负例开关）
- `exp_orbit_h3/tools/compose_layers.py` —— 单通批量 OpenEXR 加载、稀疏每像素深度排序预乘 Alpha 合成器与精确 ACES 色调映射
- `exp_orbit_h3/tools/build_k_uv_textures.py` & `exp_orbit_h3/tools/paint_k_static.py` —— 真实油画厚涂 UV 纹理生成与部件/深度裁切静态精绘管线
- `exp_orbit_h3/tools/run_short_clip_gate.py` & `exp_orbit_h3/tools/export_web_layers.py` —— 短片门控、T9 独立小试与轻量化 Web 分层导出器
- `exp_orbit_h3/index.html`, `exp_orbit_h3/js/h3_compositor_gl.js`, `exp_orbit_h3/js/h3_player.js` —— 同帧 P/O/K 交互播放器（含未覆盖防护与零泄漏生命周期）
- `exp_orbit_h3/tools/run_qa_h3.py` & `exp_orbit_h3/tools/package_h3_eval_v1.py` —— 统一自动化 QA 与冻结打包器

### 4.2 保留的失败与返工证据（全部可读可查）
1. `deliverables/board_o_alignment_and_negatives.png` —— **NEG-1（35mm 横向传感器错配）** 与 **NEG-2（忘记 Y-up→Z-up 轴转换）** 实拍对照与定量残差。
2. `deliverables/board_k_gate_anti_sparkle_fix.png` —— **短片门控拦截的首版 K 动态法线高频闪点**与修复后 1:1 像素对比。
3. `deliverables/board_t9_optional_trial.png` —— **T9 时域重投影隔离小试**（细桁架边缘能量损失 `6.68%`，已撤回不混入主对照）。
4. `deliverables/board_h3_camB_relight_and_failures.png` —— **H1 旧 Cam B `0 px` 缺陷** vs 新 P/O Cam B 换光 vs **故意错用默认光反例（`0 px` 检出）**。
5. `deliverables/board_h3_k_invalidation_audit.png` —— **强贴 Cam A K 静态绘片到 Cam B / 换光 / 货舱**的 3×3 失效热图证据。

---

## 5. 明确未测项清单
1. **目标实机物理 GPU 实时帧率**：`未测`（仅测得无 GPU 虚拟机 ANGLE SwiftShader 软件 WebGL2 与 CPU FFmpeg 视频解码）。
2. **真人艺术审片主观反馈**：`未测`（报告中画质比较已严格标注为工程师自评，待真人审片确认）。
3. **真人纯手绘工时与商业外包费用**：`未知`（未发生外部雇佣或付费）。
