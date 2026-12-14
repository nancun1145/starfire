# 《星火》01 E2 → E3 / 05 油画合成交接规范（`e2_v1`）

本文件面向下游 **05 油画底图合成 / E3 集成**，提供不依赖本实验工作区即可直接消费的冻结数据约定、坐标/深度/色彩/光照接口、勘误说明与标准重算流程。所有交接文件均打包在 `exchange/e2_v1/` 目录，由同级 `freeze.json` 锁定字节级 SHA-256。

---

## 1. 上游版本与物理勘误（必读）

- **上游只读父提交**：仓库 `nancun1145/starfire`，分支 `exp/harbor-e1`，提交 `527d246b96fbe31cb5b63cf31165407db6607922`。
- **上游锁定文件 SHA-256**（与 `freeze.json → inputs.upstreamHandoffFilesSha256` 一致）：
  - `exp_harbor_e1/data/camera.json`: `2c56ba2f975908587f78d2d898d6c08973f3adbc57abab22034ad2774ee34215`
  - `exp_harbor_e1/data/surfaces.json`: `0a236feb23ffc53d5e6b112b0f448f7c7b2e8f5bb8153289c485b28a7ddc2632`
  - `exp_harbor_e1/data/motion.json`: `559efa2814c60cce83cac9ed0d377f0b633d214c778e51fd262792518fa966a2`
- **【正式勘误】离手竖向初速 `vzReleaseMps`**：
  - E1 `HANDOFF_E2.md` 中误写为 `-0.2525 m/s`，**已作废**。
  - 以只读基线 `exp_harbor_e1/data/motion.json → replayContract.crateTransfer.vzReleaseMps` 为唯一真值：**`+0.870 m/s`**（向上抛弧）。
  - 以离手帧 `f120`（`5.0000 s`）为 $t = 0$（秒），箱心高度严格满足：
    $$z_{\text{center}}(t) = 2.25 + 0.870\,t - 4.905\,t^2,\quad z_{\text{bottom}}(t) = z_{\text{center}}(t) - 0.180\ \text{m}$$
  - 全段 `f120..136` 共 17 帧均已逐帧核对，与上述公式最大误差 $\le 1\ \mu\text{m}$：离手 `f120` 箱心 `2.2500 m` / 箱底 `2.0700 m`，最高点 `f122` 箱心 `2.2884 m` / 箱底 `2.1084 m`，落凳 `f136` 箱心 `0.6500 m` / 箱底 `0.4700 m`。

---

## 2. 统一时空、机位、深度、色彩与光照约定

| 约定项 | 冻结规格 |
| :--- | :--- |
| **世界坐标系** | 右手系，**Z 向上**，单位米（m）；水面 `Z = 0.00 m`，测试假设栈桥面 `Z = 1.50 m`，船长 `9.00 m`、吃水 `0.36 m`，工人站高 `1.74 m`。 |
| **共同机位** | `Cam_E0_Work`（35 mm 焦距，36.0 × 20.25 mm 传感器，原生分辨率 `1344 × 756`）；具体内外参见 `camera.json` 与 `scene/transforms_and_lighting.json`。**严禁**套用旧 29 mm 镜头或其他 35 mm 远景镜头。 |
| **时间轴与原始帧号** | `24 fps`，`10.0 s`，共 `240` 帧（`sourceFrameIndex ∈ [0, 239]`）；每帧在 `layers/layers_manifest.json` 中显式记录 `sourceFrameIndex`（已去重的停泊船帧 `f92..239` 与落定箱帧 `f136..239` 各自保留原始帧号映射与引用源帧）。 |
| **像素坐标约定** | 原点在**图像左上角 `(0, 0)`**，像素 `(x, y)` 中心偏移 **`(+0.5, +0.5)`**；ROI 矩形格式为 `[x0, y0, width, height]`（原生 `1344 × 756` 像素空间，采用 `+0.25 px` Blender border 偏置消除 float32 边界舍入漂移）。 |
| **正向相机轴深度** | 静态底图与所有动态层统一交付**正向相机光轴深度** $z_{\text{cam}} = (\mathbf{P}_{\text{world}} - \mathbf{C}_{\text{world}})\cdot\hat{\mathbf{f}}_{\text{cam}} > 0$（单位米）。编码为 **16 位无符号大端灰度 PNG**，量化步长 **`0.003 m / unit`**，有效范围 `[0.003, 196.605] m`。 |
| **深度无效值与有效掩码** | 无效值（天空/透明空像素）统一为 **`0`**；有效表面判定规则为 `depth_u16 > 0`。静态底图额外附显式二值掩码 `layers/static/bg_valid_mask.png`（`255` 有效 / `0` 无效）；动态层同时满足 `id_u8 > 0`。 |
| **抗锯齿覆盖率与 Alpha** | 动态层彩色图（`*_rgba.png`）使用 **4 spp Blackman-Harris（width=1.5）** 渲染，抗锯齿覆盖率存储在**直通 Alpha（Straight Alpha，`premultipliedAlpha: false`）** 通道 `[0..255] → [0.0..1.0]`，同时关键帧另输出单通道 `*_coverage.png`。0-AA 深度与 ID 图统一使用 1 spp BOX（width=0.01）。 |
| **颜色传递函数** | 彩色 RGBA 层与底图统一为 **sRGB**（Blender `Standard` 视图变换，`look = None`，`exposure = 0`，`gamma = 1`）；深度与覆盖率为线性标量。 |
| **主光源光向** | 统一记录为**从接收点指向太阳的世界单位向量**（`sunDirectionWorldUnit_ReceiverToSun`）：**`[0.55127, -0.52120, 0.65150]`**（Blender `E0_KeySun`，`SUN` 光源，能量 `2.85`，角直径 `0.017453 rad`）；半球天光公式见 `scene/transforms_and_lighting.json`。 |
| **glTF → Blender 变换** | 4×4 行主序轴系转换矩阵（绕 X 轴 `+90°`：`x_bl = x_gltf, y_bl = -z_gltf, z_bl = +y_gltf`）：`[[1,0,0,0],[0,0,-1,0],[0,1,0,0],[0,0,0,1]]`（完整物体/世界/相机变换矩阵见 `scene/transforms_and_lighting.json`）。 |

---

## 3. 非冲突 ID 编号表（严禁与 E0 / L3 / E1 旧脚部 ID 混用）

| 所属层 | 像素值 | 含义 | 说明 |
| :--- | :---: | :--- | :--- |
| 静态底图 `bg_id.png` | `0` | 天空/无效 | 保留 E0 原始约定 |
| 静态底图 `bg_id.png` | `1` / `2` | 岸台 / 水面 | 保留 E0 原始约定 |
| 静态底图 `bg_id.png` | `3` / `4` | 栈桥板面 / 侧板 | 保留 E0 原始约定 |
| 静态底图 `bg_id.png` | `5` / `6` / `7` | 近桩 / 远桩 / 岸上道具 | 保留 E0 原始约定（近桩 `5` 含前景遮挡） |
| 独立工人层 `worker` | `0` | 透明背景 | 独立命名空间 `101..107` |
| 独立工人层 `worker` | `101` | 工人躯干与四肢 | 与 E0 `0..9`、E1 `1..4` 完全隔离 |
| 独立工人层 `worker` | `102` / `103` | 左脚跟 / 左前掌 | 供 240 帧脚部锁定复查 |
| 独立工人层 `worker` | `104` / `105` | 右脚跟 / 右前掌 | 供 240 帧脚部锁定复查 |
| 独立工人层 `worker` | `106` / `107` | 左掌指代理 / 右掌指代理 | 供 f112–140 屏幕二维间隙核查 |
| 独立木箱层 `crate` | `0` / `201` | 透明 / `crate_01`（全 240 帧完整） | 修复 E1 落定后箱标签不完整问题 |
| 独立真船层 `ship` | `0` / `301` / `302` | 透明 / 船体与索具 / T7 横凳落箱区 | 供 f123–134 索具深度分层与重着色 |

---

## 4. 一只箱的连续身份与时间段

- **箱 ID**：`crate_01`，外尺寸 `0.54 × 0.40 × 0.36 m`。
- **三段状态**（见 `motion_e2.json`）：
  1. `held`（`f0..119`，`0.000..4.958 s`）：工人双手托箱沿栈桥前行并前送。
  2. `free_flight`（`f120..135`，`5.000..5.625 s`）：`f120` 解除约束离手，按 `+0.870 m/s` 抛弧越舷飞行。
  3. `ship_attached`（`f136..239`，`5.667..9.958 s`，共 **104 帧**）：稳定停留在原船同一 T7 横凳，世界中心 `[-15.6309, 115.1254, 0.6500]`、底面 `0.4700 m`，船局部坐标恒定（Blender 局部 `[-0.255559, 0.016668, 0.112222]`，glTF 米制局部 `[-2.30003, 1.01000, -0.15002]`）。
- **业务与回放边界**：单次完成事件仅于 `f136` 记 1 次，`economicGain = 0`、`simDispatchCount = 0`；播至 `f239` 明确停住，不伪造反向倒货。

---

## 5. 下游 05 / E3 无需本工作区的四项标准操作指南

在任意干净机器上解压 `exchange/e2_v1/`（配套锁定的 `deps_lock.json` 与只读 `camera.json` / `surfaces.json`）后，按以下步骤直接操作：

### 操作 A：用新油画底图替换静态背景（保持近桩与索具正确遮挡）
1. 用 `1344 × 756` 油画底图替换 `layers/static/bg_clean.png`（必须匹配 `Cam_E0_Work` 内外参及 `layers/static/bg_depth_m_u16.png` 对应的栈桥/水面/近桩几何）。
2. 按逐像素最小正向深度 $z_{\text{cam}} = \text{u16} \times 0.003\ \text{m}$ 排序合成三层无投影动态素材（`ship`、`worker`、`crate`）与静态深度 `bg_depth_m_u16.png`（或直接将预扣好的 `layers/static/bg_fg_occluders.png` 置顶以保近桩遮挡）。
3. **关键**：`f125..134` 货箱穿越近侧拉索与远侧船体之间时，**严禁按图层固定顺序硬叠**，必须按逐像素比较 `ship_depth_m_u16` 与 `crate_depth_m_u16`（拉索在箱前 `2.04..2.56 m`，船体在箱后 `1.34..2.69 m`）。

### 操作 B：独立重着色 / 重打光真船 `hero_ship_lod.glb`
1. 直接加载 `scene/hero_ship_lod.glb`（或打开 `scene/scene_e2.blend` 中的 `HeroShip` 层级），使用 `scene/transforms_and_lighting.json` 中的 `gltfToBlenderAxisMatrix4x4` 与 `motion_e2.json` 逐帧船体位姿。
2. 替换船体材质/贴图或调整光色，保持 `Cam_E0_Work` 不动，仅渲染 `ship` 通道（关闭对其他对象的投射阴影 `visible_shadow=False`），即可无损替换独立真船层。

### 操作 C：关闭或调整栈桥投射阴影
1. `worker`、`crate`、`ship` 三层 RGBA 均**严格无跨物体投射阴影**，仅保留前景固有方向光与半球天光。
2. 投射到栈桥与水面的阴影完全隔离在 `shadow_on_deck` 直通 RGBA 通道中。下游可在合成阶段直接**关闭该层**（零残留），或按油画色调对其重新着色/调透明度，无需重渲任何动态前景。

### 操作 D：在同一栈桥上重算“含工人”与“无工人”受光
1. 直接用 Blender 4.0.2 打开 `scene/scene_e2.blend`（含完整 240 帧动画、锁定 `Cam_E0_Work`、栈桥白盒接收体、可再照明工人网格 `worker_e2.glb`、木箱 `crate_01.glb` 与真船 `hero_ship_lod.glb`）。
2. 在同一光源配置（或替换为 05 油画对应的新环境贴图/太阳光方向）下：
   - 开启 `Worker_E2` 集合的相机/阴影/漫反射射线可见性渲染“含工人”栈桥受光；
   - 关闭 `Worker_E2` 集合可见性（或隐藏 `Worker_E2` 物体）渲染“无工人”栈桥受光。
3. 校验基准见 `layers/keyframes/relight_proof/f120_relight_with_worker.png` 与 `f120_relight_without_worker.png`。

---

## 6. 确定性全量重建命令（空目录试跑已验证）

交接包内包含关键帧、核心资产与全部参数化脚本（零本机路径）。如需在任意空目录重新生成全量 240 帧独立层与合成视频：

```bash
# 1. 仅重跑关键帧与静态层验证（已在空目录验证 13 个关键文件字节级 100% 一致）
blender --background --python scripts/build_e2_scene_and_layers.py -- \
  --e1-dir <PATH_TO_EXP_HARBOR_E1> --out-dir <OUT_DIR> --mode keyframes --samples 4

# 2. 重建全量 240 帧独立无投影动态层 + 三项故障素材
blender --background --python scripts/build_e2_scene_and_layers.py -- \
  --e1-dir <PATH_TO_EXP_HARBOR_E1> --out-dir <OUT_DIR> --mode all --samples 4
blender --background --python scripts/build_e2_scene_and_layers.py -- \
  --e1-dir <PATH_TO_EXP_HARBOR_E1> --out-dir <OUT_DIR> --mode faults --samples 4

# 3. 深度合成 + 脚部锁定/故障/消融验收 + 无标记 10s MP4 + 审片包
python3 scripts/composite_e2_sequence.py --e1-dir <PATH_TO_EXP_HARBOR_E1> --e2-dir <OUT_DIR>
python3 scripts/verify_e2_qa.py --e1-dir <PATH_TO_EXP_HARBOR_E1> --e2-dir <OUT_DIR>
python3 scripts/build_e2_replay_bundle.py --e2-dir <OUT_DIR>
```
