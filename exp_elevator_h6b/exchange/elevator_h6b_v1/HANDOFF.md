# 星火 05 · H6b 交接说明（`HANDOFF.md`）

> **交接目录**：`exp_elevator_h6b/exchange/elevator_h6b_v1/`  
> **父基线（只读）**：`exp/elevator-h6` @ `630eb63e81153818761e1b19c8844dd74c87fa14`（零修改 H6/H5/H4b/H4 任何历史目录，未合并 H4d 分支）  
> **独立分支**：`exp/elevator-h6b`（仅新增 `exp_elevator_h6b/`）

## 1. 审片入口与“独立可打开 vs 需恢复上游仓库”边界

### A. 仅拷出 `exchange/elevator_h6b_v1/` 即可 100% 离线独立打开的审片入口
将 `exp_elevator_h6b/exchange/elevator_h6b_v1/` 独立拷到任意干净目录后，以下入口零外链、零 HTTP 404，已通过独立临时目录 Headless Chromium 全部交互按钮与盲切模式核验：

1. **主交互与三档盲切审片页**：`exchange/elevator_h6b_v1/review_page.html`
   - 内置 **A/B/C 三档正常画幅盲切模式（隐藏档位名，按“样本 1 / 2 / 3”盲评）** 与 **明牌逐通道对照模式**（镜 1 / 镜 2 自由切换：A 档旧 H6 基线、B 档纯 3D+Style E F1、C 档受控局部 F2、主镜 1080p B/C 双档、接触影 OFF、赭金平台 `+8.0 m` 改动 B & C、3D 白模代理）；
   - 完整内嵌全部 5 张审片板（含 4 处必查局部的 1:1 放大对照板与镜 1 前景椰林轮廓遮罩叠画核验图）。
2. **核心文档与结构化实测清单**：
   - `exchange/elevator_h6b_v1/REPORT.md`（中文完整结论、A/B/C 三档取舍、Style E 最小必需步骤与单站成本、实测/估算/主观/未测拆分、耗时与返工账本）
   - `exchange/elevator_h6b_v1/HANDOFF.md`（本文件）
   - `exchange/elevator_h6b_v1/freeze.json`（严格排除自身；列明固定输入、依赖恢复、坐标/色彩约定与所有冻结文件字节/SHA-256）
   - `exchange/elevator_h6b_v1/spec/h6b_coast_polish_spec.json`
   - `exchange/elevator_h6b_v1/reports/h6b_polish_audit.json`、`h6b_tierC_f2_audit.json`、`shot1_fg_mask_audit.json`、`render_passes_720p_timing.json`、`render_hero_1080p_timing.json`
3. **独立离线审片图片资产**：
   - `exchange/elevator_h6b_v1/media/boards/`（`h6b_shot1_fg_cliff_mask_overlay_verify.png`、`board_01_tiers_A_B_C_720p_overview.png`、`board_02_1to1_detail_crops_4_defects.png`、`board_03_waterline_contact_shadow_and_reflection.png`、`board_04_local_edit_deck_shift_8m_cost.png`）
   - `exchange/elevator_h6b_v1/media/frames/`（A 档旧 H6 基线对照副本 + B 档纯 3D+F1 720p/1080p/ShadowOFF/Edit8m/白模 + C 档受控 F2 720p/1080p/Edit8m）

### B. 需在仓库根目录并恢复只读上游依赖后才能运行的入口（未重复打包上游整树）
1. **实验根目录审片页**：`exp_elevator_h6b/index.html`（直接引用 `exp_elevator_h6b/` 与只读 `exp_elevator_h6/` 相对路径）
2. **可编辑 Style E 参数化 Blender 源场景**：`exp_elevator_h6b/assets/scenes/h6b_coast_anchor_station_styleE.blend`（保留 100% 锁定相机、太阳与坐标契约，新增 6 对入水桥墩、68 块玄武岩护岸块石、带桩栈桥与工作艇、完整钢护栏/勤务车/控制亭/Warren 桁架与潮汐风化着色节点；只读引用 `exp_elevator_h4/assets/`）
3. **精确前景椰林遮罩与 F2 原图源**：`exp_elevator_h6b/assets/masks/`、`exp_elevator_h6b/assets/f2_raw/`、`exp_elevator_h6b/deliverables/passes/`

## 2. 固定只读上游输入与完整复现命令

- **父提交（05 · H6）**：`630eb63e81153818761e1b19c8844dd74c87fa14`（只读读取 `exp_elevator_h6/h6_coast_spec.json`、两张不可变无电梯油画底板 `assets/mattes/h6_shot{1,2}_oil_coast_matte.png`、概念稿 `deliverables/concept/` 与 A 档原 720p 成片）
- **H4 原型**：`d9bd17eeecd9cb7d17a48611d119a113ccb64d72`（只读引用 `tether_core.glb`、`coupling_ring.glb`、`standard_segment_core.glb`、`f3_impasto_brush_512.png`）
- **04 · H4d 参考**：`e248d8eeb1046095da2cfc28f8657a604e52fd97`（只读配色参考，未合并分支）

```bash
# 1. 在仓库根目录确保只读上游依赖就位
git checkout 630eb63e81153818761e1b19c8844dd74c87fa14 -- exp_elevator_h6/ exp_elevator_h4/

# 2. 从只读油画底板提取镜 1 精确前景椰林/灌木遮罩并生成叠画核验图
python3 exp_elevator_h6b/tools/extract_fg_cliff_mask_h6b.py

# 3. 构建 Style E 参数化 .blend 与两镜 3D 白模代理
blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode build_and_guides

# 4. 按镜渲染 B 档 720p 全分离通道（含波浪海面 Holdout、水下裁剪反射、3D 水线浸泡蒙版、接触影开/关与 +8.0 m 改动）
blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode render_passes --shot shot1
blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode render_passes --shot shot2

# 5. 执行 B 档确定性 F1 合成与 C 档严格遮罩锁死合成
blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode composite_b
python3 exp_elevator_h6b/tools/build_tier_c_controlled_f2.py

# 6. 运行 H6b 量化门禁并生成 4 张对照板（含 4 处必查 1:1 放大板）
python3 exp_elevator_h6b/tools/audit_and_boards_h6b.py

# 7. 双镜 720p 过关后，为主镜（镜 1）补渲 1080p（B 档 + C 档遮罩锁死）
blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode hero_1080p
python3 exp_elevator_h6b/tools/build_tier_c_controlled_f2.py

# 8. 生成双入口盲切审片页、冻结交接包 elevator_h6b_v1、干净目录 Chromium 核验与 freeze.json
python3 exp_elevator_h6b/tools/package_h6b_v1.py
```
