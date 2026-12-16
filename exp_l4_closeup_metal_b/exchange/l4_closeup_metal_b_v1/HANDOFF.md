# 星火 05 · E8-L4 交接手册与复现指南（HANDOFF）

## 1. 交付范围与目录边界
- **目标分支**：`exp/l4-closeup-metal-b`（派生自 M6-L4 锁定提交 `2374210fcade5dad5410082b6f59022c2d0733ec`）
- **唯一新增目录**：`exp_l4_closeup_metal_b/`（严格零改动 `exp_harbor_m6_l4/` 及所有历史实验目录）
- **冻结交接包**：`exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/`
- **冻结清单（自排除）**：`exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/freeze.json`

## 2. 入口分类：独立审片 vs 恢复上游复现

### A. 独立离线审片入口（无需恢复上游，拷出整个交接包到任意空目录即可看片）
1. 本地起静态服务查看交互审片台：
   ```bash
   python3 -m http.server 8788 --directory exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1
   # 浏览器访问 http://127.0.0.1:8788/review_page.html
   ```
   （若在 `exp_l4_closeup_metal_b/` 根目录启动，访问 `index.html` 将自动重定向至 `exchange/l4_closeup_metal_b_v1/review_page.html`。）
2. 交接包内已自包含全部审片材料：
   - 3 支无字 720p24 MP4（`movies/*.mp4`，PyAV 已核验 60 帧）
   - 4 张高分 1:1 审片板（`boards/board_01..04_*.png`）
   - 5 关键帧 A/B/联演/清底原尺图 + `f018–f021` 1:1 步进裁切（`keyframes/*.jpg`）
   - 720p 青铜 `B` 通道盲切图、等均值 `A/B/C`、维护擦亮与石墙陷阱（`blind_720p/*.png`）
   - 单张 RGBA8 运行遮罩与 `B=0` 字节对照遮罩（`masks/*.png`）
   - 结构化 JSON 审计数据（`data/*.json`）与 `REPORT.md` / `HANDOFF.md` / `freeze.json`。

### B. 可编辑源与全流程复现入口（需保持仓库内 `exp_harbor_m6_l4/` 只读存在并恢复 1 张上游厚涂笔刷图）
1. **可编辑源文件**：
   - 升级后可编辑场景：`exp_l4_closeup_metal_b/assets/scenes/scene_e8_l4_closeup_lod_bronze.blend`（已内嵌 `f3_impasto_brush_512.png`，保留未改动 26 骨 `E2_WorkerRig`、17 基础网格、原始 `E0_Wooden_Crate`、新增 `E8_LOD_WoodenCrate`、`E8_LOD_Porter_*` 与 `07_E8_Hero_Bronze_Props`）
   - 规范清单：`exp_l4_closeup_metal_b/e8_l4_closeup_spec.json`
   - 脚本链路：`exp_l4_closeup_metal_b/tools/step1..step6_*.py`
2. **只读依赖恢复（不复制上游整树入仓）**：
   - `exp_harbor_m6_l4/` 已存在于本分支父提交 `2374210fcade5dad5410082b6f59022c2d0733ec` 中（严禁修改）；
   - 恢复 H4/H7 锁定厚涂笔刷贴图（`SHA-256 = 0889ebdfa0c6913a058a253856e5d82bb7d0f477a5453b567f88939d30683abe`）到 `.gitignore` 忽略的 `cache/`：
     ```bash
     mkdir -p exp_l4_closeup_metal_b/cache
     git show d9bd17eeecd9cb7d17a48611d119a113ccb64d72:exp_elevator_h4/assets/textures/f3_impasto_brush_512.png \
       > exp_l4_closeup_metal_b/cache/f3_impasto_brush_512.png
     ```
3. **完整复现命令（仓库根目录执行）**：
   ```bash
   # Step 1: 从锁定 M6-L4 .blend 零漂移升级 LOD、构建 3.33% 前景青铜并渲染青铜静态通道
   env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
   /usr/bin/blender --background --python-exit-code 1 \
     --python exp_l4_closeup_metal_b/tools/step1_build_l4_lod_and_bronze_scene.py -- \
     --src-blend exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend \
     --brush-tex exp_l4_closeup_metal_b/cache/f3_impasto_brush_512.png \
     --out-dir exp_l4_closeup_metal_b

   # Step 2: 渲染 60 帧 B 档近景 LOD RGBA（6 spp, seed=0）与 0-AA RG16+ID
   env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
   /usr/bin/blender --background --python-exit-code 1 \
     --python exp_l4_closeup_metal_b/tools/step2_render_60f_tierB_and_audit.py -- \
     --scene exp_l4_closeup_metal_b/assets/scenes/scene_e8_l4_closeup_lod_bronze.blend \
     --m6-manifest exp_harbor_m6_l4/layers/l4_runtime/l4_runtime_manifest.json \
     --out-dir exp_l4_closeup_metal_b --samples 6

   # Step 3: 实验二高占屏青铜 W5 B 通道单张 RGBA8 打包与 720p 完整评测
   python3 exp_l4_closeup_metal_b/tools/step3_w5_high_coverage_bronze_b_eval.py \
     --m6-dir exp_harbor_m6_l4 --out-dir exp_l4_closeup_metal_b

   # Step 4: 实验一 60 帧线性 Rec.709 合成、0 LSB / ID43 / 0-px 重叠 / 时域稳定性审计
   python3 exp_l4_closeup_metal_b/tools/step4_composite_60f_and_temporal_audit.py \
     --m6-dir exp_harbor_m6_l4 --out-dir exp_l4_closeup_metal_b

   # Step 5: 4 帧 C 档 F2 闪烁审计、3 支无字 720p24 MP4 编码（PyAV 核验）与 4 张 1:1 审片板
   python3 exp_l4_closeup_metal_b/tools/step5_tierC_audit_movies_and_boards.py \
     --m6-dir exp_harbor_m6_l4 --out-dir exp_l4_closeup_metal_b \
     --tierc-f018 exp_l4_closeup_metal_b/layers/tierC_f2_4f/tierC_f2_raw_f018.png \
     --tierc-f019 exp_l4_closeup_metal_b/layers/tierC_f2_4f/tierC_f2_raw_f019.png \
     --tierc-f020 exp_l4_closeup_metal_b/layers/tierC_f2_4f/tierC_f2_raw_f020.png \
     --tierc-f021 exp_l4_closeup_metal_b/layers/tierC_f2_4f/tierC_f2_raw_f021.png

   # Step 6: 打包独立离线交接包、生成交互审片页与自排除 freeze.json
   python3 exp_l4_closeup_metal_b/tools/step6_package_portal_and_freeze.py \
     --m6-dir exp_harbor_m6_l4 --out-dir exp_l4_closeup_metal_b
   ```

## 3. 帧、坐标、深度与色彩约定
- **原生 / 交付分辨率**：`1344×756` / `1280×720`（`24 fps`, `f000..f059`, `2.50 s`）
- **坐标系与锁定机位**：右手 Z-up 米制；完全沿用 M6-L4 `Cam_L4_Warehouse`（`24 mm`）、`DOOR_ORIGIN`、`Z_FLOOR = 1.500 m`、`BENCH_TOP_Z = 2.220 m`
- **0-AA 深度与对象 ID**：`DEPTH_STEP_M = 0.003 m`，`DEPTH_EPS_M = 0.015 m`；静态地面 `ID=41`、石墙 `ID=42`、前景木柱/门扇 `ID=43`、货台 `ID=45`、陶罐/货架 `ID=46`；动态搬运工 `ID=101..107`、升级木箱 `ID=201`；实验二静态前景青铜 `ID=250`
- **色彩空间**：全部合成与 W5 三通道旧化在 **Linear Rec.709** 下完成，最终输出 sRGB IEC 61966-2-1 PNG / `yuv420p` MP4；W5 单张 `e8_l4_weathering_RGB_mask_rgba.png` 为 **RGBA8 Linear Non-sRGB**（R=室内积灰/烟熏，G=门槛微潮/油渍，B=真金属氧化且非金属严格为 `0`，A=可写掩码）。

## 4. 冻结清单完整性核验命令
```bash
python3 -c "
import json, hashlib
from pathlib import Path
ex = Path('exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1')
fr = json.loads((ex / 'freeze.json').read_text())
for item in fr['handoff_files']:
    p = ex / item['rel_path']
    assert p.stat().st_size == item['bytes'], f'size mismatch: {p}'
    assert hashlib.sha256(p.read_bytes()).hexdigest() == item['sha256'], f'sha mismatch: {p}'
print('ALL', len(fr['handoff_files']), 'HANDOFF FILES BIT-EXACT VERIFIED!')
"
```
