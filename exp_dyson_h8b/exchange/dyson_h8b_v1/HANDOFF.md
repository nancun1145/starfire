# 星火 05 · H8b 交接与复现手册（HANDOFF）

## 1. 审片入口与交付边界（严格区分独立审片 vs 恢复上游复现）

### A. 独立离线审片入口（零上游依赖，干净目录直接运行）

将 [`exchange/dyson_h8b_v1/`](exchange/dyson_h8b_v1/) 整体复制到任意干净目录后，直接打开：
- **交互审片主入口**：`exchange/dyson_h8b_v1/review_page.html`（若从仓库 `exp_dyson_h8b/` 目录审片，也可直接打开 [`index.html`](index.html)）
- **自排除冻结清单**：`exchange/dyson_h8b_v1/freeze.json`

内置可离线独立浏览的全部核验资产：
1. **任务一 H6b 镜 2 热替换成片**：`media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png`（同时位于 `exp_dyson_h8b/h6b_shot2_fix/`，可直接热替换至 H5d / H5e）：
   - 分辨率：`1280×720`（无字 PNG）
   - 字节数：`1,744,808 B`
   - SHA-256：`b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2`
2. **任务二戴森群 Style E 双机位标杆静帧（无字）**：
   - `media/dyson_stills/h8b_shot1_tierC_controlledF2_1080p.png`（主镜 1080p 定稿，`1920×1080`，`2,991,817 B`，SHA-256：`696e6165a64a70d42efc97febded23e3afca4a85e961bcb5df9a5c7eda0271a5`）
   - `media/dyson_stills/h8b_shot1_tierB_1080p.png`、`h8b_shot1_tierB_720p.png`、`h8b_shot1_tierC_controlledF2_720p.png`
   - `media/dyson_stills/h8b_shot2_tierB_720p.png`、`h8b_shot2_tierC_controlledF2_720p.png`
3. **任务二 4.00 秒 96 帧 @ 24 fps 镜 2 公转无字 MP4（PyAV 全检通过）**：
   - `movies/h8b_shot2_orbit_O0_720p24_unmarked.mp4`（`13,882,930 B`，SHA-256：`fc38e31b77a3d7357aa8d551a21478ce27f563af62f369aba4e2fb4350578a6f`）
   - `movies/h8b_shot2_orbit_O1_720p24_unmarked.mp4`（`9,148,413 B`，SHA-256：`79d263337014052eeaa45a7511f9fcbde2ea39ec89374498fbd2d86d79e28128`）
   - `movies/h8b_shot2_orbit_O2_T9_720p24_unmarked.mp4`（`6,589,668 B`，SHA-256：`5162848f37a517a1a648f20f7e3eb051e2fa24fb094cf418ddf3bfc0e871c60a`）
4. **4 张高分辨率 1:1 审片与门禁图板**：
   - `boards/board_01_h6b_shot2_fix_1to1.png`
   - `boards/board_02_dyson_dualcam_B_vs_C_and_1080p.png`
   - `boards/board_03_t9_thin_line_O0_O1_O2_6f_1to1.png`
   - `boards/board_04_t9_depth_id_mv_and_0lsb_gates.png`
5. **结构化量化记录**：`data/h8b_step1..step4_*.json` 与 `h8b_dyson_spec.json`。

---

### B. 依赖上游恢复后才能运行的完整复现入口

在仓库根目录（分支 `exp/dyson-h8b`，父提交 `587c8df6a4baff3595868e462d60ae3bd49516cf` 已自带只读 `exp_elevator_h6b/` 与 `exp_elevator_h7/`）下按顺序执行：

#### 0）只读恢复 H4 笔触贴图（`f3_impasto_brush_512.png`，不提交进仓库）
```bash
mkdir -p exp_dyson_h8b/cache
git show d9bd17eeecd9cb7d17a48611d119a113ccb64d72:exp_elevator_h4/assets/f3_impasto_brush_512.png \
  > exp_dyson_h8b/cache/f3_impasto_brush_512.png
sha256sum exp_dyson_h8b/cache/f3_impasto_brush_512.png
# 期望: 0889ebdfa0c6913a058a253856e5d82bb7d0f477a5453b567f88939d30683abe
```
（注：`exp_dyson_h8b/assets/scenes/h8b_dyson_swarm_styleE.blend` 内部已打包该贴图，直接渲染 `.blend` 亦可独立运行。）

#### 1）复现任务一：H6b 镜 2 `+8.0 m` 平台升位补修与 3 项硬门禁核验
```bash
python3 exp_dyson_h8b/tools/step1_fix_h6b_shot2_deck_up8m.py \
  --h6b-dir exp_elevator_h6b \
  --brush-tex exp_dyson_h8b/cache/f3_impasto_brush_512.png \
  --out-dir exp_dyson_h8b
```

#### 2）复现任务二：重装戴森群场景 `.blend` 并渲染双机位 B 档静帧与冻结恒星底板
```bash
BLENDER_CMD="env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/blender"

$BLENDER_CMD -b --factory-startup --python exp_dyson_h8b/tools/step2_build_dyson_swarm_scene.py -- \
  --out-blend exp_dyson_h8b/assets/scenes/h8b_dyson_swarm_styleE.blend \
  --brush-tex exp_dyson_h8b/cache/f3_impasto_brush_512.png \
  --spec-json exp_dyson_h8b/h8b_dyson_spec.json \
  --audit-json exp_dyson_h8b/data/h8b_step2_scene_build_audit.json

$BLENDER_CMD -b --factory-startup --python exp_dyson_h8b/tools/step2b_render_stills_tierB.py -- \
  --blend exp_dyson_h8b/assets/scenes/h8b_dyson_swarm_styleE.blend \
  --out-dir exp_dyson_h8b --hero-frame 42 --samples 16 --ao-samples 4
```

#### 3）复现镜 2 96 帧（4.00 s @ 24 fps）`O0` / `O1` 同源动态原片与 4 通道 EXR
```bash
# O0 未治理细杆低采样基线（96 帧）
$BLENDER_CMD -b --factory-startup --python exp_dyson_h8b/tools/step3_render_shot2_96f_O0_O1.py -- \
  --blend exp_dyson_h8b/assets/scenes/h8b_dyson_swarm_styleE.blend \
  --out-dir exp_dyson_h8b --variant O0 --frame-start 0 --frame-end 95

# O1 源头治理 + 32-bit 4-ch Vector/Depth/IndexOB EXR（支持按 --frame-start/--frame-end 分片）
$BLENDER_CMD -b --factory-startup --python exp_dyson_h8b/tools/step3_render_shot2_96f_O0_O1.py -- \
  --blend exp_dyson_h8b/assets/scenes/h8b_dyson_swarm_styleE.blend \
  --out-dir exp_dyson_h8b --variant O1 --frame-start 0 --frame-end 95
```

#### 4）复现 T9 离线时域稳定（`O2`）、96 帧全量审计、无字 MP4 封装与图板 03/04
```bash
python3 exp_dyson_h8b/tools/step4_t9_stabilize_and_quantify.py \
  --out-dir exp_dyson_h8b --n-frames 96 \
  --depth-rel-thresh 0.015 --sigma-clamp 1.15 --w-neighbor 0.22
```

#### 5）重新打包独立交接目录与自排除 `freeze.json`
```bash
python3 exp_dyson_h8b/tools/step5_package_and_review_portal.py \
  --exp-dir exp_dyson_h8b \
  --verdict-title "任务一 0-px 闭环热替换；任务二 Style E 双机位定调，T9 细线抗闪推荐保留 O2（O1 为零风险回退）" \
  --verdict-summary "H6b 镜 2 升位甲板蓝天淡出由 85.9% 降至 14.3%（外泄 0 px、锚座漂移 0 px）；戴森群 4,299 枚实例化集热帆双机位 B/C 与 1080p 定稿锁定；镜 2 96 帧公转中 O1 源头治理降方差 82.1% 且消除 19.4% 断续，O2（T9）在 0 LSB 背景/退遮挡重影与 97.25% 锐度保留下再降 53.7% 细杆方差，值得保留。"
```

---

## 2. 给 04 线 `H8` 实时戴森群与 H5d/H5e 下游的接口备忘

- **共享坐标系锁定**：恒星中心 `[0, 0, 0]`、`R_star = 1.0`、`R_swarm = 3.2`、12 经度扇区、4 条轨道倾角与角速度见 [`h8b_dyson_spec.json`](h8b_dyson_spec.json)。
- **实时 Style E 着色锚点建议**：
  - 避免赭金集热帆暗面直接乘算高饱和青蓝（会产生橄榄绿偏色），建议暗部使用暖铜青/梅紫底色 `RGB(0.34, 0.19, 0.44)` 配炽金边缘光；
  - 实时高密度细桁架应优先落实 `O1` 源头最小投影像素截面（`>= 2 px`）与粗糙度下限（`>= 0.34`），再视帧预算叠加带深度/ID 门禁的轻量 TAA/T9 限幅。
- **H5d/H5e 热替换建议**：直接以 [`h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png`](h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png) 替换旧版 `h6b_shot2_tierC_localEdit_deckUp8m_720p.png` 即可，画幅、色域与未动锚座区与 `h6b_shot2_tierC_controlledF2_720p.png` 完全逐像素对齐。
