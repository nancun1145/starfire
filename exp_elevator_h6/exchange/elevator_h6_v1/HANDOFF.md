# 星火 05 · H6 交接说明（`HANDOFF.md`）

> **交接目录**：`exp_elevator_h6/exchange/elevator_h6_v1/`  
> **父基线（只读）**：`exp/elevator-h5` @ `f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`（未改任何旧实验文件，未合并 H4d 分支）  
> **独立分支**：`exp/elevator-h6`（仅新增 `exp_elevator_h6/`）

## 1. 审片入口与“独立可打开 vs 需恢复上游仓库”边界

### A. 仅拷出 `exchange/elevator_h6_v1/` 即可 100% 离线独立打开的审片入口
将 `exp_elevator_h6/exchange/elevator_h6_v1/` 单独拷贝到任何干净目录（甚至脱离 Git 仓库）后，以下全部入口零外链、零 HTTP 404、已通过独立临时目录 Headless Chromium 实测验证：

1. **主交互审片页**：`exchange/elevator_h6_v1/review_page.html`（离线点击切换镜 1 / 镜 2 的 720p 无字成片、主镜 1080p、接触影 OFF、赭金平台 `+8.0 m` 局部改动、3D 白模代理、纯油画底板，并完整内嵌 5 张审片板、H5 勘误证明板、反向弧反例与赤道 UV 定位图）
2. **主交付报告与勘误文档**：
   - `exchange/elevator_h6_v1/REPORT.md`（中文完整结论、取舍、风险、实测/估算/主观/未测拆分、耗时与环境记录）
   - `exchange/elevator_h6_v1/errata_h5/ERRATA_H5.md`（H5 旧帧勘误详单与给 04 实时线的短说明）
   - `exchange/elevator_h6_v1/concept/CONCEPT_DECISIONS.md`（Concept-First 双构图选型与技术稿/原画分级声明）
3. **结构化实测与冻结清单**：
   - `exchange/elevator_h6_v1/freeze.json`（严格排除自身；记录全部固定输入、恢复命令、坐标/色彩约定与所有冻结文件字节/SHA-256）
   - `exchange/elevator_h6_v1/errata_h5/errata_h5_audit.json`
   - `exchange/elevator_h6_v1/reports/h6_coast_audit.json`
   - `exchange/elevator_h6_v1/reports/h6_anchor_uv_audit.json`
   - `exchange/elevator_h6_v1/spec/h6_coast_spec.json`
4. **独立离线图片资产**：
   - `exchange/elevator_h6_v1/media/frames/`（镜 1 720p/1080p 无字成片、镜 2 720p 无字成片、同机位接触影 OFF、平台 `+8.0 m` 改动对照、3D 白模代理、纯油画底板）
   - `exchange/elevator_h6_v1/media/boards/board_01..05.png`（含 Board 05 一页机位/坐标/遮罩/油画与真三维拆分及改型成本表）
   - `exchange/elevator_h6_v1/errata_h5/board_errata_h5_arc_and_apex.png`、`ce_h5_reversed_arc_720p.png`
   - `exchange/elevator_h6_v1/maps/h6_equatorial_anchor_location_map.png`

### B. 需在仓库根目录并恢复只读上游输入后才能运行的入口（未重复打包进交接包）
为严格遵守“不把上游整树再提交一遍”的原则，以下可编辑源与复现脚本需在仓库根（包含只读 `exp_elevator_h5/`、`exp_elevator_h4b/`、`exp_elevator_h4/assets/`）运行：

1. **实验根目录审片页**：`exp_elevator_h6/index.html`（直接引用 `exp_elevator_h6/` 下的实时产物）
2. **可编辑 Blender 参数化源场景**：`exp_elevator_h6/assets/scenes/h6_coast_anchor_station.blend`（含 6 个语义集合、2 台锁定相机 `Cam_H6_Shot1_CoastEstablish` / `Cam_H6_Shot2_LocalUpward` 与可独立平移的 `Root_maint_deck_01`；贴图与精密接口相对路径指向只读 `exp_elevator_h4/assets/`）
3. **原始分通道渲染中间帧**：`exp_elevator_h6/deliverables/passes/`（Cycles 设施 RGBA、接触影捕捉器、平面水面反射原图、水面蒙版、前景崖壁遮挡蒙版与 `+8.0 m` 局部改动通道）
4. **纯油画环境底板原件**：`exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png`、`h6_shot2_oil_coast_matte.png`

## 2. 固定只读上游依赖与完整复现命令

- **父提交（05 · H5）**：`f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`（只读引用 `exp_elevator_h5/`）
- **H4 原型**：`d9bd17eeecd9cb7d17a48611d119a113ccb64d72`（只读引用 `tether_core.glb`、`coupling_ring.glb`、`standard_segment_core.glb`、`f3_impasto_brush_512.png`、`planet_albedo_land.webp`）
- **H4b 十节**：`cf17f76a196b02902dd302636d5f070f745d43f7`（只读查原件、色彩与尺度约定）
- **04 · H4d 参考**：`e248d8eeb1046095da2cfc28f8657a604e52fd97`（只读核对骨白/石墨/赭金配色与近景结构层，未合并分支）

```bash
# 1. 在仓库根目录确保只读上游依赖就位（如从裸分支检出）
git checkout f2287c4c03595564b7e9e4a31e2e83c40dddcf3d -- exp_elevator_h5/ exp_elevator_h4b/ exp_elevator_h4/

# 2. 复现 H5 勘误与反向弧反例（严格不修改 exp_elevator_h5/）
python3 exp_elevator_h6/tools/run_errata_h5.py

# 3. 复现赤道锚点 UV (0.50, 0.50) 核验与局部定位图
python3 exp_elevator_h6/tools/audit_anchor_uv_h6.py

# 4. 重建 .blend、白模代理、3D 导图与 720p 双镜全通道及合成
blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode build_and_guides
blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode render_passes
blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode composite

# 5. 运行双镜量化门禁并生成 5 张审片板（含一页机位坐标遮罩表）
python3 exp_elevator_h6/tools/audit_and_boards_h6.py

# 6. 双镜 720p 门禁通过后，仅为主镜（镜 1）补渲 1080p 高清成片
blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode hero_1080p

# 7. 重新打包冻结 elevator_h6_v1、执行主机路径泄漏审计、干净目录 Chromium 核验并生成 freeze.json
python3 exp_elevator_h6/tools/package_h6_v1.py
```

## 3. 给 04 实时切镜线的关键衔接约定

1. **H5 → H4b 切镜 `eye_y` 选择**（详见 `errata_h5/ERRATA_H5.md`）：
   - 对齐**肉眼可见蓝白大气晕外缘**：使用 H5 `v2` 实际相机 **`eye = [351.0, 455.0, 764.0]`（`-17.31°`）**，带符号差 **`-1.5 px`**（`541.0` 对 `542.5`）；
   - 对齐**纯几何实体球缘遮挡**：使用 `v1` 草案 **`eye_y = 440.5 m`（`-16.40°`）**，带符号差 **`+1.46 px`**（`554.61` 对 `553.15`）。
2. **H6 赤道地表锚站坐标与朝向约定**：
   - `facility_id = sf_orbital_elevator_eq01`，`anchor_id = anchor_eq_coast_01`，码头基准面 `y = 0.0 m`，海平面 `y = -4.2 m`，主缆严格沿 `+Y` 直出天顶（`0 km → LEO 842 km → GEO 35,786 km`）；
   - Starfire 右手系到 Blender 右手系变换：`(X_bl, Y_bl, Z_bl) = (X_sf, -Z_sf, Y_sf)`；
   - 宏观陆海方位（实测自 `planet_albedo_land.webp` UV `(0.50, 0.50)`）：`+Z/+X` 朝向碧绿浅海，`-X/-Z` 朝向内陆半岛；局部港湾、崖壁与工程沉箱属于明确标注的**补充设计**；
   - 光照锁定：`sun_dir_world = [0.780146, 0.340064, 0.525098]`（`+19.88°` 仰角，右前海侧照亮，接触影投向左后内陆 `-X/-Z`）。
