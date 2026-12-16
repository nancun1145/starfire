# Starfire M5c · 活体河港工程交接与复现手册（`harbor_m5c_v1`）

本文档说明 `exp_harbor_m5c/` 与交接包 `exp_harbor_m5c/exchange/harbor_m5c_v1/` 的依赖边界、离线独立审片入口、上游只读依赖恢复命令、核心渲染与坐标约定及自动化验证脚本。所有路径均为仓库根相对路径，零宿主机绝对路径。

---

## 1. 两类入口区分（离线审片 vs 完整交互运行）

| 入口类别 | 路径 | 是否需要恢复外部上游 | 用途 |
|---|---|---|---|
| **独立离线审片** | [REPORT.md](REPORT.md)、[m5c_board1_living_harbor_and_diff.png](../qa_boards/m5c_board1_living_harbor_and_diff.png)、[m5c_board2_l0_l3_ablation_and_gl2.png](../qa_boards/m5c_board2_l0_l3_ablation_and_gl2.png)、`qa/browser_screenshots/m5c_*.png`、[m5c_parity_and_gates.json](../meta/m5c_parity_and_gates.json)、[m5c_benchmark_ablation.json](../meta/m5c_benchmark_ablation.json) | **否（完全自包含）** | 直接核验视觉质量、`max()` 阴影并集、W4 多时间尺度正交、`L0→L3` 边际成本数据与 22/22 门禁回执 |
| **实时交互审片与真机复测** | [index.html](../replay/index.html)（依赖 [m5c_config.js](../replay/m5c_config.js) 与 [m5c_engine.js](../replay/m5c_engine.js)） | **是（需先只读恢复 7 项外部上游资产）** | 浏览器交互拖帧、三镜切换、双风化滑杆、双职业开关及一键导出真机 `L0 / L3` 硬件 GPU 基准 JSON |

---

## 2. 固定输入版本与上游只读恢复命令

分支 `exp/harbor-m5c` 派生自 M5b 提交 `77c1b0eca674c5a0a2489f805d60e38bd49abcd4`，仅新增 `exp_harbor_m5c/`，未修改任何旧实验目录，未向本分支拷贝任何上游 PNG 或 `.m3pack`。

### 2.1 分支树内已自带的只读依赖（无需恢复）
- `exp_harbor_m3/layers/runtime/`（`55e01c79e48a570c1396add3c42a07bddcfd76d3`，`freeze.json` SHA-256 `b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516`）
- `exp_harbor_m3b/packs_c/` 及 `exp_harbor_m3b/replay/{state_gate_e2.js,m3b_asset_index.js,m3b_pack_c_index.js}`（`ab4ad8cb577a515cbabdf0e9cc99353669fc0161`，`freeze.json` SHA-256 `30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5`）
- `exp_harbor_m3c/`（`8a90dd9a31e2a86afe92fddc03d56600101b5556`，`freeze.json` SHA-256 `9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf`）
- `exp_harbor_m5b/`（`77c1b0eca674c5a0a2489f805d60e38bd49abcd4`，`freeze.json` SHA-256 `1b2bcb287d68d4e2233359d025a18cd32e7479ab67daab2659e0528ea83fc765`）
- M5 剪辑元数据（`4f3ab5e14198159aa823f7c2eb2ee277c08cce16`，`freeze.json` SHA-256 `1e03d4d8ae0a5a696e831099a45649a38138df450181b7ab8d5a444ed078ac9e`）已内嵌于 [m5c_config.js](../replay/m5c_config.js)，运行回放页无需额外解出 M5 目录。

### 2.2 外部同级分支只读资产恢复（在仓库根目录执行）
若本地仓库尚缺同级分支对象，先拉取对应提交：
```bash
git fetch origin \
  63673a19e58f0bb990455313e4ea4c377ebdd79e \
  3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 \
  e01107a2e837e45ab7fda5f01d2112c04e83ba93 \
  e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 \
  48b0f931953168ef03fc63da9ef0de5f9c8429be \
  706a028b41ff6991d1166d82213c5515560467dc \
  e001a45e5ab84d235bfbec0609a9aa67d7845ce9
```
随后按以下 **7 条 `git archive` 命令** 只读展开到工作目录（**切勿 `git add` 这些恢复目录**）：
```bash
# 1. M4 棚下静态底图与深度 (freeze.json SHA-256: 862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1)
git archive 63673a19e58f0bb990455313e4ea4c377ebdd79e exp_harbor_m4/exchange/shelter_m4_v1/static | tar -x

# 2. M4b 棚下动态层 (freeze.json SHA-256: 6a9fe0580436f32956cf121d9f951ae55d66ca0660f6ba0b4e5cd35a5ab921ad)
git archive 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 exp_harbor_m4b/layers/runtime_m4b | tar -x

# 3. W2b Work 机位地表湿润掩码 (freeze.json SHA-256: 188c73a602dd3673d889345d12658c0f00bde2734d9fa073ff3d51689fb78a2c)
git archive e01107a2e837e45ab7fda5f01d2112c04e83ba93 exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png | tar -x

# 4. W3 Lookback 机位地表湿润掩码 (freeze.json SHA-256: 46827bcdc9b258983b92624d6db8b7577540ee4f8ec541d0f95a0469a08facb1)
git archive e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png | tar -x

# 5. W3b Shelter 湿润掩码与 M1 同步版 (freeze.json SHA-256: 68e2b575bd767ecac9073702cd8c97380c7dcea3fe30d3b1ffb7b09c952d6268)
git archive 48b0f931953168ef03fc63da9ef0de5f9c8429be exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png | tar -x

# 6. W4 石桥立面多时间尺度风化图 (E0 175,758 B + M1 半清 65,897 B; freeze.json SHA-256: c30b073b84addce49502c6da5ce0299c2cb12d8c09913626b309e8aba40c4c12)
git archive 706a028b41ff6991d1166d82213c5515560467dc exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png | tar -x

# 7. E7 第二职业（河港围裙木匠，60f 双镜 1,284,936 B; freeze.json SHA-256: 01c6ae913de15c0ca4eb628ece060b0a1a888d50da1e2a19320a1b891b9dec15)
git archive e001a45e5ab84d235bfbec0609a9aa67d7845ce9 exp_harbor_e7/layers/role2_work exp_harbor_e7/layers/role2_lookback | tar -x
```
启动本地 HTTP 服务后打开 `http://127.0.0.1:8000/exp_harbor_m5c/replay/index.html`：
```bash
python3 -m http.server 8000
```
参考硬件 GPU 基线：`3532398ad996a6e9dfdecb7f10f42e7e4b6af09d:exp_gpu_bench_hw/m5b_device_benchmark_hw.json`（SHA-256 `1a13b22d10c8c62e61c232e085fb37f339d3c6b507fd2ba5ddcdd254b34d9646`）。

---

## 3. 帧、坐标、色彩与核心合成约定

1. **画幅、帧率与剪辑**：固定 `1344×756`（`16:9`），左上角原点 `(0, 0)`，`24 fps`，世界时间线 `f060–161`（`102` 帧 / `4.25 s`）。默认路线 `B_tail_work`（`f060–095` Lookback → `f096–161` Work），保留 `Cut_B2`（`f144–161` Shelter）与 `Cut_A` 对照；棚下机位仅允许 `f111–161` 手选或 `Cut_B2` 进入，出界强退且回收缓存至 `0 B`。
2. **色彩与深度编码**：底图与输出为 sRGB 8-bit；所有 W3b/W4 风化掩码与 `RG16+ID` 深度图按 Linear Non-sRGB 解码（禁用 `UNPACK_COLORSPACE_CONVERSION_WEBGL` 与预乘）；全部风化、阴影、水面与动层合成在 **Linear Rec.709** 中完成，末级一次性编码回 sRGB 8-bit。深度步长 `0.003 m`、`zTol = 0.008 m`、`tieBreak = 0.0001 m`。
3. **W4 石桥立面多时间尺度风化与 W3b 共享时钟**：
   - `dry_time_min ∈ [0, 90]` 跨三镜与 W3b/W4 共享；`age ∈ [0, 1]` 与 `maintenance ∈ [0, 1]` 仅驱动 W4 `R` 长期积垢/水线青苔（`dry_time_min = 90 min` 时仅清零短期雨膜，保留长期老化；维护滑杆对上部清除 `0.86`、对近水潮差带保留 `0.64`）。
   - `Cam_E0_Work` 使用全清 `ROI [0, 0, 1344, 329]`（`175,758 B`）；`Cam_M1_Lookback` 使用半分辨率 `626×158` 双线性上采至 `ROI [92, 242, 1252, 316]` 再以原生 `1252×316` 可写掩码硬裁边（`65,897 B`）。W4 ∩ W3b 像素交集恒为 `0 px`。
4. **E7 第二职业（围裙木匠）102 帧分段映射与 4 角色真深度排序**：
   - 映射公式 `worldToRole2Frame(f)`：
     - `f <= 111`：`((f - 103) % 60 + 60) % 60`（`f060 → 17`、`f095 → 52`、`f111 → 08`）；
     - `111 < f <= 136`：`8 + round((f - 111) * 17 / 25)`（`f136 → 25`）；
     - `f > 136`：`25 + round((f - 136) * 29 / 25)`（`f161 → 54`）。
   - 严格对齐 E7 既定关键帧（`f111→08 / f136→25 / f161→54`），全段 `102` 帧双机位与 E6 搬运工 2D 像素重叠均为 **`0 px`**。
   - 4 动层同深度平局优先级：`crate = 0`、`worker = 1`、`role2 = 1.5`、`ship = 2`。
   - 地面甲板投影采用 **`pixel-wise max(porter_T3, role2_T3)` 并集** 后单次线性压暗，杜绝双叠变黑。切入 `Cam_M4_Shelter` 自动安全隐去第二职业（`0 LSB`、`0` 报错）。
5. **WebGL2 三 Pass 管线与 Windows D3D11 `<= 16` 采样器硬红线**：
   - **Pass 0（`packProg`，`3` 采样器）**：静态加载时将 `receiverDeck / staticShadowMask / waterMask` 打包为单张 `RGBA8` `staticMasks`（省 2 采样器及每镜 `7.75 MiB` VRAM）。
   - **Pass 1（`staticProg`，`6` 采样器）**：仅当机位或 W3b/W4 参数变化时渲染 `plate + W4 + W3b` 到离屏 `staticCompTex` FBO（全段 102 帧仅重建 `2` 次；晴天干画跳过）。
   - **Pass 2（`dynProg`，`14` 采样器 `<= 16`）**：脏矩形 `gl.SCISSOR_TEST` 动态合成（1 `staticComp` + 1 `statRg16` + 1 `staticMasks` + 2 `T3 shadows` + 1 `water` + 8 `4 actors × RGBA/RG16` = **`14` 采样器**），末尾在绘制区内执行 `1×1 gl.readPixels` 同步完成栅栏。
   - 引擎启动时实时自检 `gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS)` 并输出 `maxSamplersUsedPerPass = 14 <= 16` 与 `d3d11TextureRedlinePass = true`。

---

## 4. 一键自动化验证与复现命令

恢复上述 7 项外部上游后，在仓库根目录依次执行：

```bash
# Step 1: 22 项硬门禁、W4/E7 实测、<=16 采样器断言、对照板 1 与 5 张实时 UI 截屏
PYTHONDONTWRITEBYTECODE=1 python3 exp_harbor_m5c/scripts/step1_verify_m5c_parity_and_gates.py

# Step 2: 四档 L0->L3 3×冷/热双套件消融压测（支持 --phase 分段断点续跑）与对照板 2
PYTHONDONTWRITEBYTECODE=1 python3 exp_harbor_m5c/scripts/step2_benchmark_m5c_ablation.py --phase all

# Step 3: 冻结交接包 exchange/harbor_m5c_v1/、核验 13 项上游哈希与干净目录独立打开核验
PYTHONDONTWRITEBYTECODE=1 python3 exp_harbor_m5c/scripts/step3_freeze_m5c_handoff.py
```

交接包冻结清单位于 [freeze.json](../freeze.json)（清单自排除）。
