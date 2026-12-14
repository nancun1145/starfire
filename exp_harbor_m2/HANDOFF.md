# Starfire M2 交接说明 · `dual_motion_m2_v1`

本交接包位于 `exp_harbor_m2/exchange/dual_motion_m2_v1/`，基于 `exp/harbor-m1 @ c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431` 的独立工作副本制作，只读接入 `exp/harbor-e6 @ 221eaa2eb2c922604f6b8ea26715df07c496b0e1` 的新版搬运动作，实现 **`Cam_E0_Work`（作业近景）与 `Cam_M1_Lookback`（水侧回望）双机位共享同一套 E6 动作**，同时 100% 保留两张清底油画、船体、E4 V2 水面与离手后货箱。

---

## 1. 冻结交接清单与校验

完整性索引见 `exchange/dual_motion_m2_v1/freeze.json`（SHA-256：`c77516073b718835762757e2948fa50433965c1b1d8cccc554b3ce52e4c3ab1d`，登记冻结目录内除 `freeze.json` 自身外全部 `486` 个文件的相对路径、字节数、SHA-256 与用途，含版本、上游输入提交与哈希、坐标/色彩约定与支持范围）：

- **`scene/scene_m2_dual_motion.blend`**：统一双机位 Blender 场景（M1 共享全城/栈桥代理 + `Cam_E0_Work` + `Cam_M1_Lookback` + `E0_KeySun` + E5 24 网格模块化人物与 `E6_WorkerAction` + `E6_CrateAction`）。
- **`m2_lookback_dynamic/`**：仅包含因动作更新而重烘的回望动态层（共 `451` 个文件，`3.08 MiB`）：
  - `worker_rgba/`、`worker_rg16/`（109 帧：`f000, f030, f060..f164, f204, f239`）
  - `crate_rgba/`、`crate_rg16/`（仅离手前 62 帧：`f000, f030, f060..f119`；离手后 `f120..f136` 17 帧经实测与 M1 缓存 `0/266 px` 差异，直接复用 `lookback_m1_v1/m1_dynamic/crate_*`）
  - `deck_A_T3_alpha/`（109 帧，单次射线追踪合算 `静态+船+新箱+新人`，零双叠箱影）
- **`meta/`**：冻结相机参数 `camera_m1_lookback.json`、输入与相机审计 `m2_input_and_camera_audit.json`、109 帧求值与渲染清单 `m2_render_manifest.json`、7 帧试换审计 `m2_trial7_audit.json`、109 帧合成与遮挡审计 `m2_full109_audit.json`、Chromium 浏览器验收 `m2_browser_qa.json`、M1 vs M2 字节成本 `m2_storage_and_cost_metrics.json` 与环境锁 `deps_lock.json`。
- **`movies/`、`stills/`、`qa/boards/`、`qa/failure_case_e2_f111/`**：审片用无标记 1080p 往返切镜片与回望片、4 组单列静帧（`f000/030/204/239`）、5 张对比审片板与 `f111` 故意读回旧 E2 的抓错记录。
- **`replay/`、`scripts/`**：独立离线双机位回放入口与零硬编码全流程复现脚本（`step0..step5`）。

---

## 2. 坐标、相机与静态输入解耦约定

- **世界坐标**：Blender 右手系、单位米、`Z` 向上、水面 `Z = 0.000 m`、栈桥板面 `Z = 1.500 m`、`1344 × 756`、`35.0 mm`、`24 fps`。
- **双机位内外参（分开读取，绝不跨机位 2D 变形）**：
  - `Cam_E0_Work`：`[-24.5, 90.0, 10.8]`，`yaw = -23.6294°`，`pitch_down = 20.1054°`（来自 `plate_v1/camera.json`）。
  - `Cam_M1_Lookback`：`[-36.5, 75.5, 14.8]`，`yaw = -26.0°`，`pitch_down = 7.6°`（来自 `camera_m1_lookback.json`，已核验与 `scene_m1_shared_proxy.blend` 矩阵差 `4.7e-7`、15 锚点误差 `≤ 0.007 px`）。
- **色彩与深度约定**：IEC 61966-2-1 sRGB → 线性 Rec.709 直通 Alpha 合成 → 末尾单次 sRGB 编码；`RG16+ID` 深度步进 `0.003 m`，容差 `zTol = 0.008 m`，2-pass AA 边缘深度补洞（`Cam_E0_Work` 8 邻域，`Cam_M1_Lookback` 4 邻域）。
- **静态桥墩输入可替换性**：两机位上游清底的桥墩差异由星火 03 独立处理。在 `replay/m2_replay_bundle.js` 中，`staticInputs.Cam_E0_Work` 与 `staticInputs.Cam_M1_Lookback` 的 `plate` / `staticRg16` / `receiverDeck` / `staticShadowMask` / `waterMask` 均为独立可配置字段；后续 03 交付更新静景时只需替换对应 5 张静态文件，无需重烘 M2 动态层。

---

## 3. 未来更换下一版动作的标准接入流程

当未来出现新动作包 `motion_eN_v1`（沿用 26 骨 `E2_WorkerRig` 且船路与离手后 `f120..f239` 轨道不变）时：
1. **不要改动**：两张清底油画、静态深度与遮罩、两机位 F1 货船（35 帧）、两机位 E4 V2 水面（109 帧）、两机位离手后货箱（17 帧）。
2. **仅重跑两机位受影响层**：
   - 回望机位运行 `step1_build_m2_scene_and_render.py --motion-source e6_json`（或 `--motion-source e6_blend`），传入新动作目录即可，仅输出 `worker`（109 帧）、离手前 `crate`（62 帧）与 `deck R1`（109 帧，单次求值防双影）；
   - 必须启用 `verify_evaluated_poses` 真实求值门禁（核对骨盆、双腕 `palm_L/R`、双踝、箱心误差 `< 1 mm`），不得仅靠修改文件名或 `motionSource` 字段放行。
3. **验证与同步**：运行 `step2_composite_m2_and_audit.py`、`step3_stage_replay_and_build_page.py` 与 `step4_verify_m2_replay_browser.py` 验证双机位 `≤ 1 LSB` 一致性、关层 `0 px` 残留、以及 `f119→120→130→136→换镜→退回110→再过136→161` 一次性事件不重复触发。
