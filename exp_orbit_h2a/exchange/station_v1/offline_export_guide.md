# 天枢环站 `station_v1` 离线导出与渲染接入说明（面向实验 06 / 07）

## 1. 坐标系、单位与色彩约定
- **坐标系**：标准 glTF 2.0 右手系，单位 **米（m）**，`+Y` 向上，`+Z` 沿固定中轴港指向前向对接舱口，`+X` 为右舷。
- **原点**：`(0, 0, 0)` 位于旋转居住环枢轴中心；可替换前向对接外甲 `cowl_replaceable_v1.glb` 局部原点位于站体 `[0, 0, 126.0] m`，装配矩阵为纯平移 `T(0, 0, 126.0)`（详见 `cowl_swap_interface.json`）。
- **色彩空间**：
  - `baseColorTexture` 与 `emissiveTexture`：**sRGB** 编码（导入离线渲染器/Blender 时设为 `sRGB`）。
  - `metallicRoughnessTexture`（`R=AO, G=Roughness, B=Metallic`）与 `normalTexture`（OpenGL 切线空间 `+X/+Y/+Z`）：**Linear / Non-Color** 编码，禁止做伽马转换。
  - `f3_impasto_brush_512.png`：**Linear** RGBA8（`R=笔触高度, G=dH/du, B=dH/dv, A=冷暖颜料偏移`），按局部物体空间三平面（Triplanar）采样。

## 2. 场景装配清单（导入任意离线/实时渲染器）
1. 导入 `assets/meshes/hub_fixed_body_formal.glb`（世界矩阵单位阵；**已剥离前段可换外罩**，保留永久中空内衬、导轨、灯、止转定子、后段脊柱、3 片散热翼与空置侧货舱接口）。
2. 导入 `assets/meshes/cowl_replaceable_v1.glb`（或 04/06 替换候选外罩），施加装配矩阵 `local_to_station = T(0, 0, 126.0)`。
3. 导入 `assets/meshes/habitat_ring_formal.glb`（LOD0，20,596 三角面；中远景可用 `habitat_ring_lod1.glb` 5,368 面），逐帧施加 `transforms_300f.json` 中 `habitat_ring_rotating.model_mat4_col_major`（绕 `+Z` 轴每 10 秒 `360°`）。
4. 导入 `assets/meshes/cargo_shuttle_formal.glb`，逐帧施加 `transforms_300f.json` 中 `cargo_shuttle_01.model_mat4_col_major` 与 `alpha`（`t = 8.4..9.1 s` 规格淡出；审穿舱净空时可锁定 `alpha = 1.0` 至 `t = 9.1 s`，鼻尖 `z = 118.0 m` 距后隔板 `z = 115.0 m` 净空 `3.0 m`）。
5. 按需挂载 `assets/meshes/cargo_pod_formal.glb`（世界矩阵单位阵，默认未安装，独立于前外罩）。

## 3. 相机与世界光同步（供 07 离线出图/精绘）
- 镜头参数严格读取 `cameras_and_lights.json`（35 mm 等效焦距、`vfov = 37.8°`、16:9、`camera_A` 与 `camera_B` `-20°`）。
- 太阳光向严格取世界空间单位向量 `sun_default = [+0.8226, +0.2408, +0.5150]` 与 `sun_relight_stress = [-0.8409, +0.2603, -0.4745]`，禁止使用屏幕空间假光源。
- 07 离线渲染建议分离输出 **透明前景通道（Beauty + Albedo + Normal + Depth + Object/Part ID）** 与 **母星背景**，并在导出器中锁定曝光（避免自动曝光干扰换光对比）。

## 4. 06 候选外罩装回裁决接口
- 装回任何 04 试件前，先用 `generators/verify_cowl_fit.py` 对照冻结的 `cowl_v1/fit.json` 验装（核查几何、索引、UV0、材质槽、面到轴精确净空 `>= 16.0 m` 及飞船扫掠净空），再装入 `[0, 0, 126.0]` 同帧对照。
