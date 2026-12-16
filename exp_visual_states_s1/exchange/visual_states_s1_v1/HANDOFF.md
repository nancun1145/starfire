# 星火 02 · S1 分阶段建造三态组合与风化/倒影联动交接说明（HANDOFF）

- **实验目录**：`exp_visual_states_s1/`
- **最小下游交接目录**：`exp_visual_states_s1/exchange/visual_states_s1_v1/`
- **目标分支**：`exp/visual-states-s1`（基于 W5 `17de272f0192623948354804057dec1f3021eb31` 派生，仅新增 `exp_visual_states_s1/`）

---

## 1. 审片入口清单（开箱即用，不依赖上游工作树）

1. **交互式 9 态离线审片台**：`exp_visual_states_s1/index.html`（已通过隔离 `/tmp` 干净目录 720p/1080p 12/12 零报错 QA）
   - 标签①：山顶 × 铸坊 `3×3 = 9` 态切换、一键合法拆除 `S2→S1→S0`、1:1 双区联焦、逐像素拾取 ID (`ID8/ID6`)、W5/扬尘/降雨/近岸暖反实时滑块、双故障红线注入；
   - 标签②：直接调用 `s1_resolver.js` 的只读快照解析器（含 `d1_samples.json` 精选 10 样 + 陌生/空输入/未覆盖区压测）；
   - 标签③：单区 `S1` 精确成本账本与四张高清对照板。
2. **四张离线审片对照板**：
   - `exp_visual_states_s1/shots/board0_s1_foundry_construction_and_masks.png`（左岸铸坊 `S1` 1:1 放大、脚手架影、施工掩码与拾取）
   - `exp_visual_states_s1/shots/board1_s1_3x3_matrix_and_rollback.png`（`3×3 = 9` 态全矩阵 + `S2→S1→S0` 合法拆除 `0 LSB` 核验）
   - `exp_visual_states_s1/shots/board2_s1_stage_weathering_water_sync.png`（`S0/S1/S2` 与 W5 烟尘、施工尘/雨、炉火、近岸暖反联动）
   - `exp_visual_states_s1/shots/board3_s1_resolver_and_catchable_faults.png`（61 实样 + 10 陌生零剧透回归 & 双故障机检拦截）
3. **主报告与规范文档**：
   - `exp_visual_states_s1/REPORT.md`
   - `exp_visual_states_s1/exchange/visual_states_s1_v1/STATE_SYNC_SPEC.md`
   - `exp_visual_states_s1/exchange/visual_states_s1_v1/STAGED_BUILD_COST_GUIDE.md`
   - `exp_visual_states_s1/exchange/visual_states_s1_v1/freeze.json`

---

## 2. 下游消费最小资产包（`exchange/visual_states_s1_v1/`）

| 类别 | 文件 | 用途与字节（二进制 KiB） |
| --- | --- | --- |
| **铸坊 `S1` 新增运行资产** | `foundry_s1_construction_crop.png` + `foundry_s1_picking_id.png` + `foundry_s1_scaffolding_shadow_l8.png` + `foundry_s1_rain_dust_mask_rgba.png` | 左岸铸坊在建态完整包：`113,837 B`（`111.17 KiB`），ROI `[0,266,406,183]`，`R_max=0, B_max=0`，炉火 `0 px` |
| **铸坊 `S0/S2` 与水面暖反** | `foundry_s0_bare_crop.png`、`foundry_s0_picking_id.png`、`foundry_s2_complete_crop.png`、`foundry_s2_picking_id.png`、`foundry_s2_water_bounce_l8.png` | `S0` 空底 + `S2` 完工 + `S2` 专属 `ID 2` 近岸暖反（`3,940 B`）；与 `S1` 合计 `282,434 B`（`275.81 KiB`） |
| **山顶奇观三态紧裁** | `summit_s{0,1,2}_crop.png`、`summit_s{0,1,2}_picking_crop.png` | 紧裁 ROI `[455,98,194,110]`，三态总计 `104,439 B`（`101.99 KiB`）；其中 `S1` 仅 `40,133 B`（`39.19 KiB`） |
| **只读裁决器与状态表** | `s1_resolver.js` (`15,951 B`)、`s1_staged_build_state.json` (`3,732 B`)、`s1_samples_curated.json` (`19,755 B`) | Node.js / 浏览器共用 UMD `resolveVisualState(snapshot)`，`simDispatchCount === 0`，零剧透强制回退 `S0` |
| **规范、审计与清单** | `STATE_SYNC_SPEC.md`、`STAGED_BUILD_COST_GUIDE.md`、`REPORT.md`、`HANDOFF.md`、`s1_*_audit.json`、`s1_browser_qa.json`、`board0..3.png`、`freeze.json` | 完整接口约定、单区成本账本、实测审计与 SHA-256 冻结清单（`freeze.json` 排除自身） |

> 注：W5 左岸运行图（`w5_foundry_leftbank_B0_rgba.png` `21,792 B` + `w5_foundry_leftbank_thermal_l8.png` `4,829 B` = `26,621 B` / `26.00 KiB`）已存在于当前分支父提交 `exp_weathering_w5/exchange/weathering_w5_v1/`；仅在 `exp_visual_states_s1/layers/workbench/` 下留存紧凑副本以保障干净目录离线审片，未重复拷贝上游整树。

---

## 3. 接入手册（给下游渲染与状态系统）

1. **解析阶段**：传入只读 `snapshot`（schema `3.0.0` 或 `stage_direct`）调用 `resolveVisualState(snapshot, env)`，严禁在裁决失败时降级到 `S1`/`S2`，只允许回退到 `S0×S0`。
2. **合成顺序（顺序无关，严格 `0 LSB`）**：
   - 在 `1344×756` 底图上，按 `summitStage` 替换 `ROI [455,98,194,110]`，按 `foundryStage` 替换 `ROI [0,266,406,183]`；
   - 同步替换 `picking_id` 对应区域（山顶 `ID 8`、铸坊 `ID 6`）；
   - 当且仅当 `foundryStage === "S1"`：在 `ROI [0,266,406,183]` 执行施工扬尘与真实降雨 `G`（强制 `smeltEffective = 0`）；
   - 当且仅当 `foundryStage === "S2"`：在 `ROI [0,280,408,170]` 执行 W5 左岸 `RG+A (B=0) + thermal L8` 风化，并在 `waterBounceAllowed === true` 时于 `ROI [0,550,240,140]` 叠加 `foundry_s2_water_bounce_l8.png`；
   - 当 `foundryStage === "S0"`：跳过一切铸坊风化、火芯与近岸暖反光（外部与内部严格 `0 LSB`）。
3. **完整性校验**：
   ```bash
   (cd exp_visual_states_s1 && sha256sum -c SHA256SUMS)
   ```
