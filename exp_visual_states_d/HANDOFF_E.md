# 《星火》实验 D → E 交接（HANDOFF_E）

**交接对象**：实验 E（E1 支撑脚、E2 装卸作业、E3 接收面差分受光）负责人  
**交接状态**：实验 D（D1–D3）全部完成并已通过静态门控与静态后 T2 古典施工对照；**本轮严格止步于 D，未执行任何 E1 / E2 / E3 内容**。  
**基线原则**：本包 `exp_visual_states_d/` 保持只读隔离（发布于独立分支 `exp/visual-states-d`），未改动仓库主线（`main @ 10f97a55`）的 `index.html`、`civ.html`、`js/`、`assets/`、`window.STARFIRE_CIV_SCENE`、`starfire_civ_v1`、独立模拟及原 QA，未合并至主线。

---

## 1. D 已经锁定的固定输入与只读资产

所有外部依赖均已锁定固定提交与文件 SHA-256（完整清单见 [data/inputs.json](data/inputs.json)）：

| 输入来源 | 分支与固定提交 | 远端头复核 | D 中的使用边界 |
|---|---|---|---|
| 美术与实验 C | `exp/harbor-review-c` @ `0061284fb0228e5b521bb60feac5420ca502f799` | 一致（0 后续修复） | 只读复制到 `assets_ro/`（66 文件，8.67 MiB），按字节锁哈希 |
| 独立模拟核心 | `feat/sim-core-v3` @ `dba16a53f2fee08301b48b70e4e9090eb637ff45` | 一致（0 后续修复） | 隔离工作树 Node 运行，`invariants.test.js` 16/16 通过，仅导出只读 JSON |
| T2 施工动效 | `exp/render-lab-t1-t5` @ `6076a9732e3e5227a8b30eeec51e8ff2930deb84` | 一致（0 后续修复） | 仅在静态 QA 全部通过后读取 `t2_construction_reveal.js`（SHA-256 `d085b752...`），仅移植古典砌筑模式 |

---

## 2. E 必须继承的状态与画层契约（不得回退旧逻辑）

实验 D 已证明旧入口 [world_manager.js](https://github.com/nancun1145/starfire/blob/0061284fb0228e5b521bb60feac5420ca502f799/js/world/world_manager.js#L244-L266)（61 样本中 54 项出错）和旧代理 [painterly_cinema_proxy_exp.js](https://github.com/nancun1145/starfire/blob/0061284fb0228e5b521bb60feac5420ca502f799/exp_concept_proxy/painterly_cinema_proxy_exp.js#L5611-L5650)（61 样本全部存在浏览偷升或无门控硬切）不可复用。E 在接入任何动态角色、船只、货物或灯光前，必须遵守 [resolver.js](resolver.js) 确立的以下只读契约：

1. **版本与生态门控分离**：
   - 严格区分模拟版本 `V3.2` 与快照协议 `schemaVersion: "3.0.0"`。
   - 陆地青铜判据必须同时检查 `era === 2`、`isAquatic === false` 与陆地生态集合 `{valley, coastal, highland, savanna, taiga, desert, land}`（真实 V3 `homo_sapiens` 快照返回 `habitat: "valley"` 而非 `"land"`，水栖 `octigoran` 返回 `habitat: "coastal", isAquatic: true`）。
   - 缺字段、水栖、未知生态或非青铜时代严禁默认加载陆地青铜满建图。
2. **模拟只读与零剧透**：
   - 镜头切换（L2 ↔ L3）、双击、滚轮、悬停、点击、重载与时间轴回放全部属于视图层状态，**严禁向模拟派发建设、任务或扣货结算**（D3.4 实测全部交互 `simDispatchCount === 0`、快照 SHA-256 零变化）。
   - 玩家可见标签、热区与 Toast 严禁暴露尚未解锁或尚未建造的建筑名（如未解锁河港时不得出现「货港 / 石桥 / 奇观」）。
3. **关键细粒度建筑判据（不能只看 `zoneStages` 数字）**：
   - **河港区分货港与水磨**：`zoneStages.river === 2` 可仅由「3 座易物商栈 + 1 座水磨」触发（例 A：`F06` / `C06`，真实开局可达）。必须核验 `buildingTiers.harbor_wharf` 存在性；`buildingTiers` 值为最高建筑等级而非栋数。例 A 严禁出现专属货港装船任务；例 B（有货港）亦不等于正在发货。
   - **工业区分木作与冶炼**：`zoneStages.industry === 1`（仅伐木营）或 `S2`（无青铜铸炉）均不可直接显示现有 `zone_industry_s1`（已烘入燃烧土窑与 560 px 自发光）或 `zone_industry`（三座燃烧铸炉与 5,888 px 自发光），须查 `buildingTiers.kiln` / `bronze_smelter`。
   - **奇观双字段读取与中心依赖**：必须同时读 `wonderStages.bronze (0..4)` 与 `zoneStages.wonder_bronze (0..2)`（1% 投入时 `wonderStages.bronze === 0` 而 `zoneStages.wonder_bronze === 1`）。`center < S2` 时禁止偷偷将 `center` 升级到 `S2` 或抹除快照奇观进度。
   - **未覆盖区位独立列账**：V3 额外的 `academy`、`wonder_stone`、`wonder_iron` 单独挂账，严禁占用青铜六区画槽。
4. **L3 35mm 严格正例门控**：
   - 现有 `l3_coherent_nb3.png` 已烘入全部六区 S2（卫城、金殿、采石场、梯田、左岸铸炉、斜桥四火盆）与 18 处静物/人物。
   - 在完成最小补图（见 [REPORT.md](REPORT.md) 第 07 节，第 1 顺位为 L3 35mm 无奇观/无铸炉/无农矿清底基图）之前，仅当六区全部处于实际渲染 S2 且含 `harbor_wharf` 与 `bronze_smelter` 时（正例：`F08`、`C13`、`H04`）允许切入 35mm L3；其余 58 份样本全部走安全回退留在已验证 L2，L3 覆盖记为空缺。
   - 旧 29mm 清底图（`l3_river_clean/base.webp`）为不同机位且已画入横桥、摊棚、塔，仅作装卸对照，不可充当未建河港回退图。
5. **T2 施工过渡解耦约束**：
   - 模拟快照中的 `zoneProgress`（例如河港刚入 S2 时仅为 `0.72`）与视图层一次性施工插值 `t ∈ [0, 1]` 必须严格分离。
   - 任何中途切景、切样本、进出 L3 或页面重载都必须立即收束至目标静态层，确保 Color / Depth / Emissive / Cutout / Picking 五通道与静态终态 0 像素差异、旧层 100% 退场。

---

## 3. 实验 E 三项子任务的具体输入与待验证边界

### E1 · 支撑脚与人物落地接触（本轮未测）
- **继承自 C 与 D 的基线问题**：
  - 实验 C 在 35mm 与 29mm 均发现 `crate_sailor` 存在脚底双簇不可分（101/240 帧）、相同动作帧位移滑步（最大 1.36 px / 5.21 px）与栈桥平面高度歧义（假设 `Z=1.17 m` vs 新版三根近桩反推 `1.45–1.82 m`，角点 `J` 与代理偏差 23.02 px）。
  - 实验 D 已确认 L2 河港去人图（`l2_river_clean_people.webp`）与工坊去人图（`l2_industry_clean_people.webp`）可直接用于 L2 静态分层；但 **35mm L3 原画 `l3_coherent_nb3.png` 中仍有 Exp C 标注的 18 处烘入内容**（其中 `01、02` 桥上行人、`03–05` 岸边人物与长影、`10、17` 右岸及右拱人物尚未清底）。
- **E1 必须验收**：
  - 在激活动态搬运工前，先清理对应作业区静止人影与接触暗影（保留 `05` 陶罐沿、`01–02` 近桥栏压腿遮挡与 `08/11/18` 固定摊棚前景遮挡）；
  - 实现双脚独立锁地、零滑步与基于最终确认机位重新标定的支撑面高度，不直接套用 C 粗盒 `Z=1.17` 假设。

### E2 · 装卸作业与真实任务事件联动（本轮未测）
- **D 暴露出的接口缺口（关键阻塞）**：
  - `VisualSnapshot 3.0.0`（[visibility.js](https://github.com/nancun1145/starfire/blob/dba16a53f2fee08301b48b70e4e9090eb637ff45/js/sim/visibility.js#L128-L253)）当前**不包含**在途装船任务、单次货运队列、工人派单 ID、货物扣减/入舱状态字段。
  - 因此在 D 中，即便 `C13` / `F08` 满足六区全 S2 正例，所有装船动作也仅标记为 `DEMO_ONLY_SNAPSHOT_MISSING_TASK_FIELDS`，绝不将 `harbor_wharf >= 1` 视作正在发货。
- **E2 必须验收**：
  - 与模拟侧约定只读只增的货运任务事件视图字段（如 `activeShipments[]` / `harborTaskSeq`），保证镜头进出、重复播放与页面重载绝不触发重复计货或库存漂移；
  - 将 35mm L3 中烘入的库存候选货堆（Exp C 标号 `06、07、09`）与真实库存分层绑定；
  - 若需同时满足 720p 可读性下限（人高 ≥ 48 px、箱短边 ≥ 10 px；当前 35mm 远景人高仅 33–36 px、落箱仅 20 px），须按 Exp C 建议另出单一近栈桥作业机位并重出全套 Depth / ObjectID / WaterMask / Occlusion，不可靠裁剪放大 35mm 远景冒充通过。

### E3 · 接收面差分受光与动态氛围（本轮未测）
- **D 的静态照明边界**：
  - 实验 D2 与 D3 全程关闭天气、季节调色、昼夜循环与动态火光（固定 `simTime=100, weather=sunny, season=spring`，动态灯关闭），仅验证静态 5 通道（Color / RG16 Depth / Emissive / Cutout / Picking）的像素级确定性与顺序不变性。
- **E3 必须验收**：
  - 在已验证的多层静态合成之上接入天气、昼夜与局部火光（桥上四火盆 `12–15`、右塔火 `16`、左岸铸炉群 `ID 6`）对动态角色、船体、货箱与木栈接收面的差分受光；
  - 严格防止在未建铸炉（`F16`/`C15`/`C16`）或未建货港/桥盆（`F06`/`C06`）状态下残留原画烘入的暖色水面反射或地面火斑；
  - 区分 L2 与 L3 的 RG16 深度解码约定（L2 线性/相对深度 vs L3 35mm 16 位反向对数 `z = 42.70 * (468.76 / 42.70)^(1 - raw/65535)` 且剔除 `ID 0`），并在真实 GPU 上实测运行帧率（不得沿用离线 24 fps 视频帧率）。

---

## 4. 可直接用于 E 的只读试验台与样本入口

- **61 份完整只读样本与来源证据**：[data/d1_samples.json](data/d1_samples.json)（16 份真实开局可达 + 41 份引擎受控 + 4 份畸形/压测）与对应可重载完整存档 [data/d1_states_archive.json](data/d1_states_archive.json)。
- **L3 立即开工正例**：
  - 真实开局正例：`F08_fresh_era2_wonder_complete`（Day-0 合法游玩 3550s 达成六区全 S2 + 货港 + 铸炉）
  - 冻结时间正例：`C13_wonder_100pct_complete`（`simTime=100, sunny, spring`，六区全 S2 + 货港 + 铸炉）
- **L3 最小补图前置条件**：若 E 需要在「有河港、无奇观」（`F05` / `C07`）等中途状态测试 E1/E2/E3，须先按 [REPORT.md](REPORT.md) 第 07 节交付**第 1 顺位补图（L3 35mm 无奇观/无铸炉/无农矿清底基图）**，再接管状态门控放行。
- **复现与独立审片页**：[index.html](index.html) · [README.md](README.md) · [REPORT.md](REPORT.md)。
