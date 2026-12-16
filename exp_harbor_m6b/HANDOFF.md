# 星火 01 · 实验 M6b 交接手册（`harbor_m6b_v1`）

本手册明确区分 **独立离线审片入口**（无需恢复上游即可直接打开）与 **恢复上游只读依赖后运行的交互回放入口**，并列出全部 15 项锁定上游输入、8 条只读 `git archive` 恢复命令、可复现脚本命令及帧/坐标/色彩/采样器约定。

---

## 1. 两类入口区分

### A. 独立离线审片入口（`exchange/harbor_m6b_v1/` 内即可直接查看，无需上游资产）

- 实验总报告：[REPORT.md](REPORT.md)（交接包内对应 `exchange/harbor_m6b_v1/docs/REPORT.md`）
- 审片板 1（四机位 + L4 `ID=43` `2,003 px` 遮挡 + `f056` 货台 + 回收门禁）：[m6b_board1_l3_to_l4_and_occlusion.png](qa/boards/m6b_board1_l3_to_l4_and_occlusion.png)
- 审片板 2（E7 打包 + `ImageDecoder` 四阶段 L3 消融 + L4 60 帧成本）：[m6b_board2_e7_pack_speedup_and_l4_cost.png](qa/boards/m6b_board2_e7_pack_speedup_and_l4_cost.png)
- 浏览器实拍图（5 张，`1280×720`）：
  - [m6b_l3_packed_work_f136_c2d.png](qa/browser_screenshots/m6b_l3_packed_work_f136_c2d.png)
  - [m6b_l4_warehouse_f003_c2d.png](qa/browser_screenshots/m6b_l4_warehouse_f003_c2d.png)
  - [m6b_l4_warehouse_f038_c2d.png](qa/browser_screenshots/m6b_l4_warehouse_f038_c2d.png)
  - [m6b_l4_warehouse_f038_gl2.png](qa/browser_screenshots/m6b_l4_warehouse_f038_gl2.png)
  - [m6b_c01_l4_blocked.png](qa/browser_screenshots/m6b_c01_l4_blocked.png)
- 结构化实测与冻结清单：
  - [m6b_pack_e7_manifest.json](qa/m6b_pack_e7_manifest.json)
  - [m6b_parity_and_gates.json](qa/m6b_parity_and_gates.json)
  - [m6b_benchmark_results.json](qa/m6b_benchmark_results.json)
  - [freeze.json](exchange/harbor_m6b_v1/freeze.json)（清单严格排除自身）

### B. 交互式四机位统一回放与真机一键基准入口（需先执行第 2 节依赖恢复）

在仓库根目录执行第 2 节的只读依赖恢复后，启动本地静态 HTTP 服务：

```bash
python3 -m http.server 8000
```

浏览器打开：

- **默认入口（`B_tail_work` `L0` 晴单，`L4 = 0 B`）**：`http://127.0.0.1:8000/exp_harbor_m6b/replay/index.html`
- **满载打包态（`L3` 打包满载，`ImageDecoder 0 readPixels`）**：`http://127.0.0.1:8000/exp_harbor_m6b/replay/index.html?tier=L3`
- **连续入仓路线（`L3_to_L4` 108 帧）**：`http://127.0.0.1:8000/exp_harbor_m6b/replay/index.html?cut=L3_to_L4&tier=L3`
- **直达仓内（`Cam_L4_Warehouse` 60 帧）**：`http://127.0.0.1:8000/exp_harbor_m6b/replay/index.html?cam=Cam_L4_Warehouse&l4Frame=3`
- **真机硬件 GPU 复测**：打开页面后在右下角勾选 `L3打包` 与 `L4 60f`（可选 `L0`），点击「运行真机 D+ vs GL2 基准并导出 JSON」，将自动导出 `starfire.m6b.device_self_benchmark.v1` JSON 文件。

---

## 2. 固定输入与上游只读依赖恢复

本分支 `exp/harbor-m6b` 派生自 M5c 提交 `3655a9c4e12fefa0d773c7f37915115ee091a0c3`，只新增 `exp_harbor_m6b/`（含 `packs_e7/`），**零拷贝挂接 M6-L4 与全部上游兄弟实验，未修改任何旧目录**。

### 2.1 分支树内已存在（无需额外恢复，共 5 项锁定输入）

| 上游模块 | 锁定提交 | 冻结清单路径 | 冻结清单 SHA-256 |
|---|---|---|---|
| M5c 活体河港 | `3655a9c4e12fefa0d773c7f37915115ee091a0c3` | `exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json` | `f269ccb7cd4012b66a23258e47b6513b78666561cca17ef24f13eaee275ea1c3` |
| M5b 统一河港 | `77c1b0eca674c5a0a2489f805d60e38bd49abcd4` | `exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json` | `1b2bcb287d68d4e2233359d025a18cd32e7479ab67daab2659e0528ea83fc765` |
| M3c 回放 | `8a90dd9a31e2a86afe92fddc03d56600101b5556` | `exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json` | `9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf` |
| M3b Pack C | `ab4ad8cb577a515cbabdf0e9cc99353669fc0161` | `exp_harbor_m3b/exchange/harbor_m3b_v1/freeze.json` | `30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5` |
| M3 双机位 | `55e01c79e48a570c1396add3c42a07bddcfd76d3` | `exp_harbor_m3/exchange/harbor_m3_v1/freeze.json` | `b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516` |

### 2.2 外部兄弟分支只读恢复命令（8 条 `git archive`，仓库根目录执行）

> 说明：正常 `L3` 打包回放直接读取分支内的 `exp_harbor_m6b/packs_e7/`；第 8 条恢复 `exp_harbor_e7` 仅在复现 `404` 缺包散图回退测试或重跑 `step0_pack_e7_m3pk.py` 时需要。M5 剪辑表已内嵌于 [m6b_config.js](replay/m6b_config.js)，无需检出 M5 目录。

```bash
# 1. M4 棚下静态底图与深度 (freeze sha256: 862e9a67...0184d3b55d628c1)
git archive 63673a19e58f0bb990455313e4ea4c377ebdd79e exp_harbor_m4/exchange/shelter_m4_v1/static | tar -x

# 2. M4b 棚下 51 帧动态层 (freeze sha256: 6a9fe058...5ab921ad)
git archive 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 exp_harbor_m4b/layers/runtime_m4b | tar -x

# 3. W2b Work 地表湿润掩码 (freeze sha256: 188c73a6...fb78a2c)
git archive e01107a2e837e45ab7fda5f01d2112c04e83ba93 \
  exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png \
  exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png | tar -x

# 4. W3 Lookback 地表湿润掩码 (freeze sha256: 46827bcd...08facb1)
git archive e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 \
  exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png \
  exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png | tar -x

# 5. W3b Shelter 与 M1 同步湿润掩码 (freeze sha256: 68e2b575...52d6268)
git archive 48b0f931953168ef03fc63da9ef0de5f9c8429be \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png | tar -x

# 6. W4 石桥立面风化掩码 (freeze sha256: c30b073b...40c4c12)
git archive 706a028b41ff6991d1166d82213c5515560467dc \
  exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png \
  exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png \
  exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png \
  exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png \
  exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png | tar -x

# 7. M6-L4 河港仓库内景零拷贝只读挂载 (freeze sha256: 50e225d8...7ef1d161)
git archive 2374210fcade5dad5410082b6f59022c2d0733ec \
  exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static \
  exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime | tar -x

# 8. E7 第二职业原始散图（仅 404 回退验证或重跑 step0 打包时需要; freeze sha256: 01c6ae91...9dec15）
git archive e001a45e5ab84d235bfbec0609a9aa67d7845ce9 \
  exp_harbor_e7/layers/role2_work \
  exp_harbor_e7/layers/role2_lookback | tar -x
```

其余 2 项锁定只读参考：M5 剪辑表（`4f3ab5e14198159aa823f7c2eb2ee277c08cce16`，SHA-256 `1e03d4d8...078ac9e`）与 RTX 3050 硬件基线（`3532398ad996a6e9dfdecb7f10f42e7e4b6af09d`，SHA-256 `1a13b22d...b34d9646`），详见 [freeze.json](exchange/harbor_m6b_v1/freeze.json)。

---

## 3. 全流程复现命令

```bash
# Step 0: 离线无损生成 packs_e7/（8 块 M3PK v1）与索引
python3 exp_harbor_m6b/scripts/step0_pack_e7_m3pk.py

# Step 1: 26 项全量门禁、逐像素 0 LSB、ID43=2003px、离场 0 B 回收与审片板 1
python3 exp_harbor_m6b/scripts/step1_verify_m6b_parity_and_gates.py

# Step 2: 同机 3x 冷 + 3x 热 L3 四阶段消融、L4 60 帧、L3->L4 108 帧与审片板 2
python3 exp_harbor_m6b/scripts/step2_benchmark_m6b_speedup_and_l4.py --phase all

# Step 3: 冻结交接清单 freeze.json 并用独立干净目录验证 8 条 git archive 恢复
python3 exp_harbor_m6b/scripts/step3_freeze_m6b_handoff.py
```

---

## 4. 帧、坐标、色彩、遮挡与 D3D11 采样器约定

- **画幅与帧率**：`1344×756 @ 24 fps`；室外世界帧 `f060–f161`（`102f / 4.25 s`），仓库内景 `L4` 帧 `f000–f059`（`60f / 2.50 s`），连续路线 `L3_to_L4` 为 `108f / 4.50 s`（室外 `Work f114–161` `48f` + 仓内 `L4 f000–059` `60f`）。
- **坐标系**：图像原点在左上角 `(0, 0)`，`+x` 向右、`+y` 向下；世界坐标沿用 Blender Z-up 右手系（米）。
- **色彩空间**：底图与输出为 8-bit sRGB；W3b/W4 风化掩码与 RG16+ID 深度为 Linear Non-sRGB；全合成计算在 Linear Rec.709 完成并仅做一次最终 sRGB 编码。
- **深度与遮挡**：
  - 室外 4 角色优先级 `crate(0) < worker(1) < role2(1.5) < ship(2)`，`DEPTH_STEP_M = 0.003 m`，`zTol = 0.008 m`，`tieBreak = 0.0001 m`；室外甲板地影采用像素级 `max(porter_T3, role2_T3)` 合并，杜绝双重压暗。
  - `Cam_L4_Warehouse` 仓内：`DEPTH_STEP_M = 0.003 m`，`depth_eps = 0.015 m`，对 `actor_id == 0` 边缘像素执行 1-pass 3×3 最小深度填充，前景木柱 `ID=43` 遮挡 `f003` 为 `2,003 px`；地影受影区严格限定 `floorMask >= 128 || staticId == 45`（`ID ∈ {21, 41, 45}`），区外严格 `0 px` 越界。
- **WebGL2 四 Pass D3D11 `<= 16` 采样器硬红线**：`Pass0_packMasks = 3`、`Pass1_staticWeather = 6`、`Pass2_dynamicComposite = 14`、`Pass3_l4Warehouse = 6`（单 Pass 最大 `14 <= 16`）。
- **按需与回收红线**：室外 `L0–L3` 零 L4 下载（`0 B`）；离场自动或手动调用 `releaseL4Cache()` 后 L4 CPU/VRAM 严格归零 `0 B`；室外状态时钟 `dry_time_min / w4Age / w4Maint / role2Enabled` 跨 L4 进出保持不变；全程 `simDispatch = 0`。
