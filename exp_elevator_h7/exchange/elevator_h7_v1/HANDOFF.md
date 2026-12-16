# 星火 05 · H7 交接说明（`HANDOFF.md`）

> **交接目录**：`exp_elevator_h7/exchange/elevator_h7_v1/`  
> **父基线（只读）**：`exp/elevator-h6b` @ `3fce90cf9d2f3808a019e871b4387d2a8e50a96b`（零修改 H6b/H6/H5/H4 任何历史目录，未合并 H4d 分支）  
> **独立分支**：`exp/elevator-h7`（仅新增 `exp_elevator_h7/`）

## 1. 审片入口与“独立可打开 vs 需恢复上游仓库”边界

### A. 仅拷出 `exchange/elevator_h7_v1/` 即可 100% 离线独立打开的审片入口
将 `exp_elevator_h7/exchange/elevator_h7_v1/` 独立拷到任意干净目录后，以下入口零外链、零 HTTP 404，已通过独立临时目录 Headless Chromium 全部交互按钮核验：

1. **主交互审片页**：`exchange/elevator_h7_v1/review_page.html`
   - **双镜 4 秒原速无字 MP4 播放台**：支持自由切换 `镜 1 / 镜 2` 与 `叠 C 档油画静底（主交付）/ 叠 B 档 3D 静底（对照）/ 仅静态 C 档（0 LSB 还原）`；
   - **关键帧精确步进台 + 动态层 ON/OFF 开关**：支持 12 个关键帧（`f000–f095`）步进与一键开关动态层，实时显示发射时间、海拔 `y`、速度 `v` 与动作阶段；
   - **内嵌 4 张审片对照板**：发射时间轴总览、`f015–f045` 穿环 3D Holdout 1:1 遮挡证明、动态分离三通道与 `0 LSB` 静态残差证明、以及镜 2 `f046–f049` 四帧动态 B-F1 vs 逐帧独立 F2 闪烁反例板。
2. **双镜 720p24 原速无字短片（`libx264` CRF 18 `+faststart`，PyAV 已独立逐帧核验）**：
   - 主交付（叠 H6b C 档油画静底）：`exchange/elevator_h7_v1/media/videos/h7_shot1_launch_onTierC_720p24_unmarked.mp4`、`h7_shot2_launch_onTierC_720p24_unmarked.mp4`
   - 对照版（叠 H6b B 档 3D 静底）：`exchange/elevator_h7_v1/media/videos/h7_shot1_launch_onTierB_720p24_unmarked.mp4`、`h7_shot2_launch_onTierB_720p24_unmarked.mp4`
3. **核心文档与结构化实测清单**：
   - `exchange/elevator_h7_v1/REPORT.md`、`HANDOFF.md`、`freeze.json`（排除自身）、`spec/h7_launch_spec.json`
   - `exchange/elevator_h7_v1/reports/h7_kinematics_clearance_audit.json`、`h7_video_pyav_audit.json`、`h7_temporal_stability_audit.json`、`shot1_roi_manifest.json`、`shot2_roi_manifest.json`

### B. 需在仓库根目录并恢复只读上游依赖后才能运行的入口（未重复打包上游整树）
1. **实验根目录审片页**：`exp_elevator_h7/index.html`（同源指向 `exp_elevator_h7/` 与只读 `exp_elevator_h6b/` 相对路径）
2. **可编辑 Blender 4.0.2 发射源场景**：`exp_elevator_h7/assets/scenes/h7_coast_launch_dynamic.blend`（只读继承 H6b Style E 锚站 + H4 既有攀爬器 `climber_body.glb` / `4× climber_roller_wheel.glb` / `8× climber_brake_pad.glb`，烘焙 `f000–f095` 发射关键帧）
3. **全 96 帧运行时紧 ROI 动态分离层资产**：`exp_elevator_h7/deliverables/roi_layers/{shot1,shot2}/`（含每帧紧裁剪 `climber_roi` / `shadow_roi` / `refl_roi` PNG 与 `roi_manifest.json`，可直接供后续 H5d/H5e 分层播放器读取）
4. **4 帧逐帧 F2 闪烁反例原图源**：`exp_elevator_h7/assets/f2_flicker_ce/`

## 2. 固定只读上游输入与完整复现命令

- **父提交（05 · H6b）**：`3fce90cf9d2f3808a019e871b4387d2a8e50a96b`（只读复用 `h6b_coast_anchor_station_styleE.blend`、Tier C / Tier B 720p 静态底图与水体/设施/椰林遮罩）
- **H4 原型**：`d9bd17eeecd9cb7d17a48611d119a113ccb64d72`（只读引用 `climber_body.glb`、`climber_roller_wheel.glb`、`climber_brake_pad.glb`、`f3_impasto_brush_512.png`）
- **04 · H4d 参考**：`e248d8eeb1046095da2cfc28f8657a604e52fd97`（只读配色参考，未合并分支）

```bash
# 1. 在仓库根目录确保只读上游依赖就位
git checkout 3fce90cf9d2f3808a019e871b4387d2a8e50a96b -- exp_elevator_h6b/ exp_elevator_h4/

# 2. 装配 H7 可编辑发射 .blend 并运行 3D 零干涉净空核验
blender --background --python-exit-code 1 --python exp_elevator_h7/tools/build_and_render_h7.py -- --mode build

# 3. 按镜渲染 96 帧轻量化紧 ROI 动态分离三通道（固定 seed=0，持久化 BVH）
blender --background --python-exit-code 1 --python exp_elevator_h7/tools/build_and_render_h7.py -- --mode render_seq --shot shot1
blender --background --python-exit-code 1 --python exp_elevator_h7/tools/build_and_render_h7.py -- --mode render_seq --shot shot2

# 4. 执行紧 ROI 分层合成（叠 C 档 / 叠 B 档）、编码 720p24 原速无字 MP4 并用 PyAV 独立核验
python3 exp_elevator_h7/tools/composite_and_encode_h7.py --mode full_videos

# 5. 运行 0 LSB 静态零闪烁、穿环遮挡、紧 ROI 字节预算与 4 帧 F2 闪烁反例审计并生成 4 张 QA 板
python3 exp_elevator_h7/tools/audit_and_boards_h7.py

# 6. 生成离线双入口交互审片页、冻结交接包 elevator_h7_v1、干净目录 Chromium 核验与 freeze.json
python3 exp_elevator_h7/tools/package_h7_v1.py
```
