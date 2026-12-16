# 星火 01 · M5b 统一河港回放 — 交接手册（HANDOFF）

本手册面向下游审片、真机硬件 GPU 复测及后续工程接入，明确区分**无需恢复上游即可直接查看的独立离线审片材料**与**需要恢复固定上游只读依赖后方可运行的动态回放入口**。

---

## 一、审片与运行入口分类

### 1.1 独立离线审片材料（无需恢复外部上游，在交接包 `exchange/harbor_m5b_v1/` 内即可直接查看）

| 文件（相对 `exp_harbor_m5b/`） | 交接包内路径（相对 `exchange/harbor_m5b_v1/`） | 用途 |
|---|---|---|
| [`REPORT.md`](REPORT.md) | `docs/REPORT.md` | 中文主报告：正常画幅结论、成本增量账本、3 轮冷/热实测全表与风险边界 |
| [`qa/boards/m5b_board1_parity_and_gl2_diff.png`](qa/boards/m5b_board1_parity_and_gl2_diff.png) | `qa_boards/m5b_board1_parity_and_gl2_diff.png` | 三镜晴天 vs `S3 28 min` 雨后（C2D / GL2）及 16× 异后端偏差放大审片板 |
| [`qa/boards/m5b_board2_dplus_vs_gl2_benchmark.png`](qa/boards/m5b_board2_dplus_vs_gl2_benchmark.png) | `qa_boards/m5b_board2_dplus_vs_gl2_benchmark.png` | 同标尺 `f090–103` 甘特时序与冷/热 `Canvas2D D+ vs WebGL2 GL2` 成本矩阵板 |
| [`qa/browser_screenshots/m5b_work_s3_f136_c2d.png`](qa/browser_screenshots/m5b_work_s3_f136_c2d.png) | `qa_screenshots/m5b_work_s3_f136_c2d.png` | 审片页实拍：作业镜 `f136` 落箱 + `S3 28 min` 湿润（`Canvas2D D+`，`1280×720`） |
| [`qa/browser_screenshots/m5b_lookback_s3_f095_c2d.png`](qa/browser_screenshots/m5b_lookback_s3_f095_c2d.png) | `qa_screenshots/m5b_lookback_s3_f095_c2d.png` | 审片页实拍：回望镜 `f095` 切前 + `S3 28 min` + 棚下按钮禁用态（`1280×720`） |
| [`qa/browser_screenshots/m5b_shelter_s3_f145_gl2.png`](qa/browser_screenshots/m5b_shelter_s3_f145_gl2.png) | `qa_screenshots/m5b_shelter_s3_f145_gl2.png` | 审片页实拍：棚下镜 `f145` + `S3 28 min`（`WebGL2 GL2` 实时渲染，`1280×720`） |
| [`qa/browser_screenshots/m5b_c01_blocked.png`](qa/browser_screenshots/m5b_c01_blocked.png) | `qa_screenshots/m5b_c01_blocked.png` | 审片页实拍：`C01_river_locked_s0` 零闪现零预取阻断态（`1280×720`） |
| [`qa/browser_screenshots/m5b_unknown_id_blocked.png`](qa/browser_screenshots/m5b_unknown_id_blocked.png) | `qa_screenshots/m5b_unknown_id_blocked.png` | 审片页实拍：`UNKNOWN_ID_999` 零闪现零预取阻断态（`1280×720`） |
| [`qa/m5b_parity_and_gates.json`](qa/m5b_parity_and_gates.json) | `meta/m5b_parity_and_gates.json` | 步骤 1 全部逐像素一致性、湿润越界、棚下回收与异常门禁结构化 JSON |
| [`qa/m5b_benchmark_results.json`](qa/m5b_benchmark_results.json) | `meta/m5b_benchmark_results.json` | 步骤 2 全部 3 轮冷/热启单次明细、代表中位轮次与附加对照结构化 JSON |
| [`exchange/harbor_m5b_v1/freeze.json`](exchange/harbor_m5b_v1/freeze.json) | `freeze.json`（自排除） | 全量 SHA-256 清单、9 项固定上游哈希、依赖恢复命令与坐标色彩约定 |

### 1.2 动态交互审片与真机基准入口（需先在仓库根只读恢复 5 组外部上游依赖）

- **运行入口**：[`replay/index.html`](replay/index.html)（由本地 HTTP 静态服务从仓库根启动，**禁止 `file://` 直接双击打开**，以免浏览器 CORS 阻断 `fetch` 与 WebGL2 纹理读取）。
- **常用 URL 参数**：
  - 默认自动选档（软端自动落 `Canvas2D D+`，真机硬件 GPU 自动用 `WebGL2 GL2`）：`http://127.0.0.1:8080/exp_harbor_m5b/replay/index.html`
  - 强制对比 `WebGL2 GL2` + `S3 28 min`：`?renderer=webgl2&cut=B_tail_work&weather=S3_partial_damp`
  - 三镜 `Cut B2` + `S3 28 min`：`?cut=Cut_B2&weather=S3_partial_damp&frame=145`
  - 强制 `Mode C` 串行对照：`?renderer=canvas2d&mode=C&cut=B_tail_work`
  - 状态闸门核验：`?sample=C01_river_locked_s0` / `?sample=UNKNOWN_ID_999` / `?sample=`
- **真机硬件 GPU 一键复测**：在带物理显卡的桌面或移动浏览器打开 `replay/index.html`，点击右侧底部「**▶ 运行真机 D+ vs GL2 基准并导出 JSON**」，自动跑完 `B_tail_work` 晴/雨两态下的 `Canvas2D D+` 与 `WebGL2 GL2`（Suite A 102 帧 + Suite B 4.25 s），记录 `WEBGL_debug_renderer_info` 与三段上传/draw/栅栏耗时并下载 `m5b_device_benchmark_{hw|sw}.json`。

---

## 二、固定上游输入与只读恢复命令

本分支 `exp/harbor-m5b` 从 M3c 提交 `8a90dd9a31e2a86afe92fddc03d56600101b5556` 派生，仓库树内**已直接包含** M3（`exp_harbor_m3/`）、M3b（`exp_harbor_m3b/`）与 M3c（`exp_harbor_m3c/`）；以下 6 个外部同级实验未合入本分支、也未重复提交进 `exp_harbor_m5b/`（其中 M5 元数据已固化入 [`replay/m5b_config.js`](replay/m5b_config.js)，实际仅需恢复其余 5 组只读依赖）。运行交互回放或复现脚本前，请在仓库根目录执行下列只读 `git archive` 恢复命令（不产生合并提交；恢复后切勿 `git add` 这些只读目录）：

```bash
# 1. 拉取对应远端对象（若本地仓库尚未 fetch 全部分支对象）
git fetch origin

# 2. 只读恢复 M4 棚下静态层（63673a19e58f0bb990455313e4ea4c377ebdd79e，8,055,025 B）
git archive 63673a19e58f0bb990455313e4ea4c377ebdd79e \
  exp_harbor_m4/exchange/shelter_m4_v1/static | tar -x

# 3. 只读恢复 M4b 棚下动态 C 档层（3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58，22,870,800 B，内含 tier_c_frames/）
git archive 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 \
  exp_harbor_m4b/layers/runtime_m4b | tar -x

# 4. 只读恢复 W2b 作业镜湿润掩码（e01107a2e837e45ab7fda5f01d2112c04e83ba93，145,145 B）
git archive e01107a2e837e45ab7fda5f01d2112c04e83ba93 \
  exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png \
  exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png | tar -x

# 5. 只读恢复 W3 回望镜湿润掩码（e4194d08dae191f5b6bda5b6d730d36f7d1e70d7，53,943 B）
git archive e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 \
  exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png \
  exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png | tar -x

# 6. 只读恢复 W3b 棚下与 M1 同步版湿润掩码（48b0f931953168ef03fc63da9ef0de5f9c8429be，133,938 B）
git archive 48b0f931953168ef03fc63da9ef0de5f9c8429be \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png | tar -x

# 7. 启动本地静态服务并打开审片页
python3 -m http.server 8080
# 浏览器访问: http://127.0.0.1:8080/exp_harbor_m5b/replay/index.html
```

> **9 项固定输入锁定哈希汇总**：
> - M3c `8a90dd9a31e2a86afe92fddc03d56600101b5556`（`freeze.json` `9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf`，树内）
> - M3b `ab4ad8cb577a515cbabdf0e9cc99353669fc0161`（`freeze.json` `30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5`，树内）
> - M3 `55e01c79e48a570c1396add3c42a07bddcfd76d3`（`freeze.json` `b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516`，树内）
> - M5 `4f3ab5e14198159aa823f7c2eb2ee277c08cce16`（`freeze.json` `1e03d4d8ae0a5a696e831099a45649a38138df450181b7ab8d5a444ed078ac9e`，元数据已固化入 [`replay/m5b_config.js`](replay/m5b_config.js)）
> - M4b `3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58`（`freeze.json` `6a9fe0580436f32956cf121d9f951ae55d66ca0660f6ba0b4e5cd35a5ab921ad`）
> - M4 `63673a19e58f0bb990455313e4ea4c377ebdd79e`（`freeze.json` `862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1`）
> - W2b `e01107a2e837e45ab7fda5f01d2112c04e83ba93`（`freeze.json` `188c73a602dd3673d889345d12658c0f00bde2734d9fa073ff3d51689fb78a2c`）
> - W3 `e4194d08dae191f5b6bda5b6d730d36f7d1e70d7`（`freeze.json` `46827bcdc9b258983b92624d6db8b7577540ee4f8ec541d0f95a0469a08facb1`）
> - W3b `48b0f931953168ef03fc63da9ef0de5f9c8429be`（`freeze.json` `68e2b575bd767ecac9073702cd8c97380c7dcea3fe30d3b1ffb7b09c952d6268`）

---

## 三、技术约定（帧、坐标、深度、色彩与湿润）

1. **画幅与时间线**：固定 `1344×756` @ `24 fps`（槽宽 `41.67 ms`），统一世界帧 `f060–161`（102 帧 / `4.25 s`）。默认路线 `B_tail_work`：`f060–095` `Cam_M1_Lookback` → `f096–161` `Cam_E0_Work`；对照路线 `Cut B2`：`f060–095` Lookback → `f096–143` Work → `f144–161` `Cam_M4_Shelter`；手选棚下严格限 `f111–161`（超界禁选并零残帧回退）。装运落箱事件帧固定 `f136`（正向跨过单次计账，反拖不重复，重播归零，`simDispatch` 恒 `0`）。
2. **坐标与深度编码**：右手 Z-up，单位米（`m`）。RG16 深度图 `code = (R << 8) | G`，`depth_m = code > 0 ? code * 0.003 : Infinity`，`B = object_id`；深度遮挡容差 `ZTOL = 0.008 m`，角色间同深优先级 `crate=0, worker=1, ship=2`（`0.0001 m` 微调）；2-pass 边缘深度回填：Work 4 邻域（`alpha > 0`）、Lookback 8 邻域（`alpha > 0`）、Shelter 8 邻域（`alpha > 2`）。
3. **色彩与湿润管线**：
   - 直通 Alpha（`UNPACK_PREMULTIPLY_ALPHA_WEBGL = false`）解码，所有混合均在 IEC 61966-2-1 线性 Rec.709 域完成；
   - W2b/W3/W3b 湿润层严格作用于静态底图的可写表面掩码 `A > 0` 内（石岸 `stone_quay` + 木板 `wood_jetty`；`noG` 掩码在磁盘已将 `G` 通道置 `255`；M1 木板为 `L8` 常量 RGB `[103, 210, 210]`），由独立于动作帧 `f` 的全局 `dry_time_min ∈ [0, 90]` 驱动，`S0_off / S1_dry / S4_dried` 严格回零 `0 LSB`；
   - `Cam_E0_Work` / `Cam_M1_Lookback` 合成顺序：`plate+wet → T3 deck shadow → water_V2 → depth-sorted actors`；`Cam_M4_Shelter` 顺序：`plate+wet → water_b → deck_shadow_c (straight RGBA) → depth-sorted actors (crate 冻帧 min(f, 136))`。
4. **WebGL2 `GL2` 脏矩形与栅栏**：保留 `preserveDrawingBuffer: true`，稳态同镜同天气同开关时以 `[prevGlDirtyRect ∪ curGlDirtyRect]` 启用 `gl.SCISSOR_TEST`，并在绘制矩形内执行 `1×1 gl.readPixels` 作为真实完成栅栏。

---

## 四、可复现 CLI 验证命令

在仓库根目录恢复前述只读上游依赖（`exp_harbor_m4b/layers/runtime_m4b` 内已自带 `tier_c_frames/`）后执行：

```bash
# 1. 步骤 1：同后端 0-LSB、湿润零越界、异后端 GL2 偏差、连续脏矩形零拖影、按需棚下回收与异常门禁
python3 exp_harbor_m5b/scripts/step1_verify_m5b_parity_and_gates.py

# 2. 步骤 2：3 轮冷/热启 Suite A/B 基准 + Mode C / Cut B2 对照 + 渲染基准板
python3 exp_harbor_m5b/scripts/step2_benchmark_m5b_full.py
# （如单条命令受限，可用 --phase cold --checkpoint /tmp/m5b_cold.json 后接 --phase warm_refs 拆分跑完）

# 3. 步骤 3：重生成交接包 freeze.json（自排除）并执行干净目录隔离自检（含 git archive 恢复验证）
python3 exp_harbor_m5b/scripts/step3_freeze_m5b_handoff.py
```
