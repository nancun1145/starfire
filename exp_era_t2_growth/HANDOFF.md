# 星火 02 · T2 施工生长动效与青铜→铁器时代局部升级交接说明（HANDOFF）

- **实验目录**：`exp_era_t2_growth/`
- **最小下游交接目录**：`exp_era_t2_growth/exchange/era_t2_growth_v1/`
- **目标分支**：`exp/era-t2-growth`（基于 S1 `2956858e84e654143df093613df5bf7ad81abd9c` 派生，仅新增 `exp_era_t2_growth/`）

---

## 1. 独立审片入口（开箱即看，不依赖上游工作树）

1. **离线交互审片台**：`exp_era_t2_growth/index.html`（通过隔离 `/tmp` 干净目录 `1280×720` 与 `1920×1080` `12/12` 零报错 QA）
   - 标签①：T2 生长（`B 档` vs `A 档` vs `A/B 同速分屏` vs `L3 全幅`）、`S0→S1` / `S1→S2` / `青铜→铁器改建` / `S2→S1→S0 逆拆` 24fps 播放与逐帧拖动、静态 `Era_Bronze/Era_Iron × S0/S1/S2` 零剧透核验、双故障红线注入；
   - 标签②：嵌入式双路无字 720p24 MP4 播放器 + 直接运行 `t2_era_resolver.js` 的只读快照压测器；
   - 标签③：三张高清对照板与跨时代局部升级成本账本。
2. **两段无字 720p24 MP4 盲看对照视频**：
   - `exp_era_t2_growth/videos/t2_ab_textfree_720p24.mp4`（`1280×720, 24 fps, 10.50 s, 1.26 MiB`，左=`A` 档朴素 Alpha，右=`B` 档 T2 结构生长）
   - `exp_era_t2_growth/videos/t2_bronze_to_iron_textfree_720p24.mp4`（`1280×720, 24 fps, 10.50 s, 0.96 MiB`，全幅首都锚定演进 + 1:1 焦距青铜→铁器改建）
3. **三张高清离线审片对照板**：
   - `exp_era_t2_growth/shots/board0_t2_ab_growth_keyframes.png`（A vs B 6 关键帧 + 单张 `growth_order_l8.png`）
   - `exp_era_t2_growth/shots/board1_era_bronze_vs_iron_and_retrofit.png`（青铜 vs 铁器全幅与 1:1 对比 + 铁器掩码 + 6 改建帧）
   - `exp_era_t2_growth/shots/board2_era_matrix_and_catchable_faults.png`（61+14 只读零剧透回归 & 双故障机检拦截）
4. **文档与冻结清单**：`REPORT.md`、`T2_GROWTH_AND_ERA_SPEC.md`、`ERA_UPGRADE_COST_GUIDE.md`、`freeze.json`。

---

## 2. 下游最小运行资产包（`exchange/era_t2_growth_v1/`）

| 资产组 | 文件 | 实测字节（二进制 KiB） | 说明 |
| --- | --- | --- | --- |
| **T2 生长唯一驱动图** | `foundry_growth_order_l8.png` | `12,312 B` (`12.02 KiB`) | 驱动 `S0→S1`、`S1→S2`、`S2_bronze→S2_iron` 与逆向拆除全部过渡；`>=246` 编码炉口点火门，外部 `0 LSB` |
| **铁器 `S2_iron` 局部时代切片** | `foundry_s2_iron_crop.png` + `foundry_s2_iron_picking_id.png` + `foundry_s2_iron_weathering_rgba.png` + `foundry_s2_iron_thermal_l8.png` | `119,572 B` (`116.77 KiB`) | 严格锁在 `ROI [0,266,406,183]` 允许掩码内（外部 `0 LSB`）；`ID 6 = 30,514 px`；风化 `B_max = 0` |
| **统一只读解析器与状态表** | `t2_era_resolver.js` (`18,168 B`) + `t2_era_state.json` (`2,598 B`) + `t2_samples_curated.json` | `20,766 B` (`20.28 KiB`，不含样本集) | Node/浏览器共用 UMD `resolveEraVisualState(snapshot)`；铁器未建 `S0` 严格锁裸坡、`simDispatchCount=0` |
| **离线视频、图板、规范与清单** | 2 段 720p24 MP4 + `board0..2.png` + `t2_*_audit.json` + 4 份 MD + `tools/*.py` + `freeze.json` | 详见 `freeze.json` | `freeze.json` 严格排除自身；整目录校验和在 `exp_era_t2_growth/SHA256SUMS` |

> 注：青铜三态局部切片与 W5 左岸掩码（`26,621 B`）已冻结于父分支 `exp_visual_states_s1/exchange/visual_states_s1_v1/` 与 `exp_weathering_w5/exchange/weathering_w5_v1/`；仅在 `exp_era_t2_growth/layers/workbench/` 留存紧凑副本供干净目录离线审片，未重复拷贝上游整树。

---

## 3. 完整性核验命令
```bash
(cd exp_era_t2_growth && sha256sum -c SHA256SUMS)
```
