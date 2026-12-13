# 同一座青铜城，建到哪一步就看见哪一步

**实验 D（D1–D3）技术美术实测报告　｜　2026 年 12 月 13 日　｜　陆地青铜首轮验证（Sim V3.2 / Snapshot 3.0.0）**

> **核心裁决（只回答一个问题）：**
> **首都全景 L2 的现有 Style E 厚涂分层资产主体可直接复用**，配合只读快照解析器后，已能在 Color / Depth / Emissive / Cutout / Picking 五通道下忠实反映真实建设状态（61 份样本中 L2 正确展示 **35**、安全回退 **26**、新逻辑错误泄露 **0**）；但仍有 **3 处可从 Day-0 真实开局到达的中间态缺图**（水磨无货港河岸、无炉纯伐木/木作工业区、不依赖王庭 S2 的独立奇观底托），另有 `zone_center.webp` 顶部烘入的无日芒神殿圆顶属于潜在拆层风险。
> **河港近景 L3（35mm `l3_coherent_nb3.png`）目前不能在非满建状态直接进入**：该图已把六区满建 S2 与 18 处人物/货堆/火光全数烘死，在「有河港、没有奇观」状态硬切会立刻泄露 **78,149 px** 的未建奇观、铸炉、梯田与矿场。本轮采取**零泄露安全回退**（58/61 份样本留在已验证 L2 并记 L3 美术覆盖空缺；仅六区全 S2 + 货港 + 铸炉的 3 份正例放行 35mm 远景）。**值得先补的第一块底图**是 **L3 35mm「无奇观/无铸炉/无农矿」清底基图**（具体恢复地形与保留遮挡见第 07 节）。

---

## 00　优先呈现：三种对照实图与复看入口

![实验 D 三种优先对照，均源自 Day-0 真实开局合法游玩（固定相机 42mm、关闭天气与动态光、原始 1344×756 分层合成）](shots/priority_three_contrasts.png)

| 优先对照 | 样本来源（均为 Day-0 真实开局合法游玩） | 真实模拟快照关键值 | 新受控渲染结果与边界结论 | 原始 1344×756 实图 |
|---|---|---|---|---|
| **① 有河港、没有奇观** | `F05_fresh_era2_bronze_harbor_no_wonder`（`t=2326s`） | `era=2`, `river=S2 (progress=0.72, harbor_wharf=1)`, `wonder_bronze=S0 (0%)` | **L2 正确展示**：渲染去人版河港 S2 石桥与两岸设施，顶部无奇观太阳塔与日芒；**L3 安全回退**（阻止 35mm 满建图泄露金顶）。*注：`zone_center.webp` 顶部自带无日芒小圆顶，详见第 3 节风险项。* | [p1_harbor_no_wonder_l2.png](shots/p1_harbor_no_wonder_l2.png) |
| **② 水磨让河港区成型、没有货港** | `F06_fresh_era2_watermill_s2_no_wharf`（`t=3274s`；另含受控精确例 A `C06`, `progress=0.72`） | `zoneStages.river=2`, `zoneEraStyle.river=1`, `buildingTiers.harbor_wharf` **不存在**（含 `watermill=1`） | **L2 安全回退至 S1 栈桥**：现有 `zone_river.webp` 无水磨且画死了大型石桥货港，故不越级画石桥、**严禁货港专属装船任务**、阻断 L3；记作缺图（补图第 3 顺位）。 | [p2_watermill_no_wharf_l2.png](shots/p2_watermill_no_wharf_l2.png) |
| **③ 奇观施工中** | `F07_fresh_era2_wonder_25pct`（`t=3532s`，25%）；另测 `C10_wonder_1pct`（1%） | `F07`: `zoneStages.wonder_bronze=1, wonderStages.bronze=1`；`C10`: `zoneStages.wonder_bronze=1, wonderStages.bronze=0` | **L2 正确展示**：渲染 `zone_wonder_bronze_s1` 脚手架与木吊机，用 `replacesCenterCutoutRect` 替换王庭顶殿轮廓；**1% / 25% / 75% 均严禁成品金顶与日芒发光**；L3 安全回退。 | [p3_wonder_in_progress_l2.png](shots/p3_wonder_in_progress_l2.png) · [1% 实图](shots/p3_wonder_1pct_l2.png) |

**立即复看入口：**
- **独立交互审片页**：[index.html](index.html)（启动方式见 [README.md](README.md)；支持样本切换、旧逻辑 vs 新分层对比、五通道检视、双 3×3 矩阵、`F` 键隐藏调试界面、双击/滚轮只读进出检验及静态后 T2 对照）。
- **两段原速录屏（24 fps 离线实机取帧，非实时游戏帧率）**：
  - L2→L3 安全回退 / 正例进出 / 故意泄露对照：[movies/d3_l2_to_l3_and_fallback.mp4](movies/d3_l2_to_l3_and_fallback.mp4)（12.0s，288 帧）
  - 静态通过后 T2 古典模式施工对照（T2 OFF vs T2 ON + 中途切景中断）：[movies/d3_t2_classical_reveal_compare.mp4](movies/d3_t2_classical_reveal_compare.mp4)（7.5s，180 帧）

### 哪些画面可直接复用 / 必须拆层 / 暂时安全回退

| 处置结论 | 涉及资产与状态范围 | 技术依据 |
|---|---|---|
| **可直接复用** | L2 `base_wild` + 远山 + 天际线 cutout；`quarry` (S0/S1/S2)；`farm` (S0/S1/S2)；`center` (S0/S1)；`industry` (S0 及含窑 S1、含铸炉 S2 去人版 `l2_industry_clean_people`)；`river` (S0、S1、含货港 S2 去人版 `l2_river_clean_people`)；`wonder_bronze` (在建脚手架 S1、完工 S2 仅作实验占位且 `center=S2`)；L3 35mm `l3_coherent_nb3.png` 仅限六区全 S2 正例远景；T2 古典砌筑动效（河港 S1→S2） | 五通道合成确定、顺序不变性 0 px 误差、重叠区 `zOrder` 无穿插、T2 终点与中断 0 px 误差 |
| **必须拆层 / 补图** | ① **L3 35mm 远景**（必须把奇观、铸炉、梯田、矿场及 18 处静物与底图解耦）；② **L2 `industry` 无炉态**（`zone_industry_s1` 烘入燃烧土窑与 560 px 发光，`zone_industry` 烘入三炉与 5,888 px 发光，无法服务仅伐木/纯木作）；③ **L2 `river` 水磨无货港态**（例 A 真实可达，缺水磨画层）；④ **`zone_center.webp` 顶部无日芒神殿圆顶**与 **`wonder_bronze` 脱离 `center=S2` 独立基座**（`F09`/`F10` 实证 `center=1, wonder=1/2` 真实可达）；⑤ `wonder_bronze` 正式美术定位（模拟为青铜通海大灯塔 vs 画稿为太阳阶梯塔） | 均为实测像素级泄露或开局可达状态缺口 |
| **暂时安全回退** | 所有非满建状态的 L3 切入（58/61 样本留在已验证 L2）；例 A 水磨无货港（L2 降级 S1）；仅伐木/无铸炉工业（L2 降级 S0 荒野）；`center<S2` 奇观冲突（保留真实 `center` 并隐藏奇观）；Era 0/1/3/4、水栖/未知生态、畸形快照（全局门控拦截，绝不加载满建图）；V3 未覆盖三区（`academy`、`wonder_stone`、`wonder_iron` 单列不占槽） | 严格遵循“缺可靠底层颜色时宁可保守回退、绝不用模糊/黑块/裁边/强光冒充修复” |

---

## 01　固定输入复核、隔离原则与模拟不变量

1. **三分支远端头与固定提交逐一核对**（完整哈希表见 [data/inputs.json](data/inputs.json)）：
   - 美术与 C：`exp/harbor-review-c` 远端头与固定提交均为 `0061284fb0228e5b521bb60feac5420ca502f799`（无后续修复）。只读检出至独立工作树 `/home/antigravity/worktrees/art_c`，并按字节复制 66 个美术/清单/标注文件（9,095,976 字节，8.67 MiB）至 `exp_visual_states_d/assets_ro/`，逐文件记录 SHA-256。
   - 独立模拟：`feat/sim-core-v3` 远端头与固定提交均为 `dba16a53f2fee08301b48b70e4e9090eb637ff45`（无后续修复）。只读检出至 `/home/antigravity/worktrees/sim_v3`，未将两个分支同名 `js/` 目录混放；所有样本由 Node 独立导出只读 JSON，视图页仅读取这些 JSON。
   - T2 施工动效：`exp/render-lab-t1-t5` 远端头与固定提交均为 `6076a9732e3e5227a8b30eeec51e8ff2930deb84`（无后续修复）。严格在 D1 + D2 + D3.1–D3.2 静态门控通过（`data/d3_static_qa.json` 记录 `t2EnabledBeforeStaticPass: false, staticGatePassed: true`）**之后**，才读取 `/home/antigravity/worktrees/render_t2/exp_render_lab/modules/t2_construction_reveal.js`（SHA-256 `d085b75288ec4caccc6d67facebea6b913b206d8f5c46d11371ca8dd01b00c3b`），仅移植其古典砌筑模式。
2. **原有模拟不变量回归**：在 `/home/antigravity/worktrees/sim_v3` 运行 `node tools/balance_sim/invariants.test.js`，结果 **16/16 全部通过**（含第 13 条分期奇观守恒与 `zoneStages` 不因升时代跳变、第 14 条 `importState` 零离线收益），完整日志见 [logs/invariants_sim_v3.log](logs/invariants_sim_v3.log)。

---

## 02　D1：同一快照的唯一可追溯映射与反例审计

独立导出脚本 [scripts/export_d1_samples.js](scripts/export_d1_samples.js) 针对 `sim_v3` 共导出 **61 份完整样本**（[data/d1_samples.json](data/d1_samples.json)）与可重载完整存档（[data/d1_states_archive.json](data/d1_states_archive.json)），按来源严格分列（日志见 [logs/d1_export.log](logs/d1_export.log)）：

- **A. 从开局真实可达（16 份，`F01`–`F16`）**：完全从 `createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' })` Day-0 出发，仅调用公开 `dispatch()` + `step()` 跑完 6 条独立局次取得，包含全部三种优先对照及双矩阵的可达性实证。
- **B. 引擎计算的受控样本（41 份，`C01`–`C23` + `M1_c{0..2}_w{0..2}` + `M2_r{0..2}_i{0..2}`）**：通过 `importState()` 冻结非比较变量（`simTime=100, weather='sunny', season='spring'`）并执行合法 `dispatch()` 经引擎重算生成，涵盖全部必测反例、顺序不变性三元组与 18 格冻结基线矩阵。
- **C. 手填/畸形/美术演示 JSON（4 份，`H01`–`H04`）**：缺字段畸形快照 `H01`、非法 `volcanic` 生态 `H02`、未来 `era=4` `H03`、实验 C 六区全 S2 美术参考演示 `H04`（显式标明非引擎导出）。

### 关键架构发现（V3.2 vs Snapshot 3.0.0 与生态字段差异）
1. **版本严格解耦**：模拟发布版本为 `V3.2`，视觉快照协议版本为 `schemaVersion: "3.0.0"`；相机图层（L2 / L3 / 安全缩放）与过渡插值仅保存在视图层，绝不写回模拟。
2. **陆地生态字段实测差异**：`scene_manifest.json` 写着 `"habitat": "land"`，而真实 `sim_v3` `homo_sapiens` 快照返回 `habitat: "valley", isAquatic: false`；水栖物种 `octigoran` 返回 `habitat: "coastal", isAquatic: true`。因此 [resolver.js](resolver.js) 门控同时核验 `isAquatic === false` 与陆地生态集合 `{valley, coastal, highland, savanna, taiga, desert, land}`，避免把真陆地误拒或把水栖 `coastal` 误放行。

### 完整映射表（覆盖 V3 六常规区 + 三奇观 + L3 + 全局门控）

完整机器可读版见 [data/d1_mapping_table.json](data/d1_mapping_table.json)，已通过 [scripts/audit_d1_mapping.js](scripts/audit_d1_mapping.js) **10/10 自动化断言**（[data/d1_audit.json](data/d1_audit.json)）：

| 画层 / 槽位 | 触发条件 | 实际画出的内容 | 允许的镜头 | 不能显示的附属物 | 缺图回退 | 判断依据 |
|---|---|---|---|---|---|---|
| **全局门控** (`Guard`) | `schemaVersion` 有效 && `isAquatic===false` && 陆地生态 && `era===2` | `bronze_land` 荒野底图 + 分层 S1/S2 | L2 全景；L3 仅正例放行 | 缺字段、水栖、未知生态、Era 0/1/3/4 禁加载满建图 | 全局安全回退屏（零满建图、零 L3） | D1 边界；`visibility.js:128-253` |
| **L2 · `quarry`** (`z=1`) | S0: 0建；S1: `zoneStages.quarry===1`；S2: `===2` | S0 荒崖；S1 `zone_quarry_s1` (13,163,248×115)；S2 `zone_quarry` (0,115,364×186)+cutout | L2 全景 | S0/S1 禁双吊机与矿堡石墙 | S0/S1/S2 齐全 | `visibility.js:170-179`；两份 manifest |
| **L2 · `farm`** (`z=1`) | S0: 未解锁/0建；S1: `===1`；S2: `===2` | S0 荒坡；S1 `zone_farm_s1` (573,270,466×140)；S2 `zone_farm` (569,269,480×160) | L2 全景 | S0/S1 禁高架石渠与大粮仓；`hunting_camp` 归 `farm` 不归 `river` | S0/S1/S2 齐全 | `visibility.js:147-155`；`buildings.js:131-180` |
| **L2 · `center`** (`z=2`) | S0: 0建；S1: 1–7 或 `homes<4` 或 `civic<2`；S2: `homes>=4 && civic>=2 && >=8` | S0 荒台；S1 `zone_center_s1` (404,121,585×192)；S2 `zone_center` (374,59,646×297)+cutout | L2 全景 | 升时代 0 建禁出城；S1 禁石墙王庭。*风险：`zone_center.webp` 顶自带无日芒神殿圆顶* | S0/S1/S2 齐全；若要求无奇观零金顶需拆离顶殿 | `visibility.js:132-144`；两份 manifest |
| **L2 · `industry`** (`z=3`) | S0: 0建；S1(含窑): `stage=1 && (kiln||smelter)`；S2(含铸炉): `stage=2 && bronze_smelter` | S0 荒坡；S1 `zone_industry_s1` (192,367,267×125)；S2 `l2_industry_clean_people` (74,312,566×257) | L2 全景 | 未建/仅伐木营/无铸炉 S2 禁燃烧窑炉、亮斑(560/5,888 px)、烟、水面暖斑与画死炉工 | 仅伐木/纯木作缺无炉图 → 回退 S0 荒野；有窑无炉 S2 → 降级 S1 | `visibility.js:158-167`；实图审查 `zone_industry_s1` 含火窑 |
| **L2 · `river`** (`z=4`) | 未解锁 S0(`!barter_law`)；已解锁空地 S0；S1(`rivBuilt 1..3`)；S2-水磨无货港；S2-有货港(`harbor_wharf>=1`) | S0 荒湾；S1 `zone_river_s1` (616,447,317×176)；S2 `l2_river_clean_people` (280,258,958×498) | L2 全景；L3 见下方门控 | 未解锁禁交互与建筑名；S0/S1/例A 禁石桥与货港装船任务；例B 有货港≠正在发货 | 例 A 水磨无货港缺水磨图 → 降级 S1 栈桥；S1 单货港(`C08`) 留 S1 | `visibility.js:181-191`；`buildings.js:413-444` |
| **L2 · `wonder_bronze`** (`z=5`) | 双读 `wonderStages.bronze(0..4)` 与 `zoneStages.wonder_bronze(0..2)`，且前置 `center===S2` | 未建不画；在建(含 1%) `zone_wonder_bronze_s1` (526,33,292×162)+替换 cutout；完工 `zone_wonder_bronze` (525,45,292×176)+`mid_cutout_wonder` | L2 全景 | 未建/1%/25%/75% 禁成品金顶与日芒；`center<S2` 禁偷升 `center`；不把太阳塔/右岸塔认作通海大灯塔 | `center<S2` 报告冲突并隐藏奇观安全回退；50%/75% 复用脚手架 | `engine.js:1357-1373`；`mechanics.js:725-731`；`scene_manifest.json:916-927` |
| **V3 未覆盖区位** (`academy` / `wonder_stone` / `wonder_iron`) | `zoneStages` 任意 0/1/2 | L2 场景不绘制任何占位贴片，仅在只读摘要中单列 | 无专属 Style E 镜头 | 严禁占用青铜六区任何画槽 | 单列为 `UNCOVERED` | `resources.js:27-37`；D1 规则 |
| **L3 · 河港近景** (`Cam_L3_35mm`) | 严苛零泄露正例：`era=2` && 陆地 && 六区实际渲染全 S2 && 含 `harbor_wharf` 与 `bronze_smelter` | 正例展示 `l3_coherent_nb3.png`（标出 C 遗留 18 处静物与灯塔差异；装船标演示） | 正例放行 L2↔L3；其余留在 L2 | 禁非满建硬切 35mm；禁把旧 29mm 当未建回退；禁玩家 UI 弹未解锁建筑名；禁互动写模拟 | 安全回退已验证 L2，记作「L3 美术覆盖空缺」 | `exp_harbor_review/REPORT.md` & `HANDOFF_D.md` |

### 必测反例逐条实测结果（全部 10/10 断言通过）

| 反例类别 | 验证样本 | 抓住的关键现象与结论 |
|---|---|---|
| 未解锁河港 / 已研 `barter_law` 空地 / 首座易物商栈 / 只升时代 / 重载 | `C01`, `C02`, `C03`, `C04`, `C05`（及真实开局 `F01`, `F03`, `F04`） | `C01` 与 `C02` 虽同为 S0，但交互资格严格区分（`C01` 不可交互、玩家标签仅「山谷地形」零剧透；`C02` 可交互「河岸走廊（已解锁 · 尚未建设）」）。`C03`（首座易物商栈）渲染 `zone_river_s1`（浅滩茅草木栈与原木筏，**目视确认可合理代表早期聚落交易渡口，未越级到石桥**）。`C04` 只升时代到 Era 2、0 建筑时六区全 S0、零凭空建城。`C05` 重载往返快照 SHA-256 完全一致（`d7b5f67aac99`）。 |
| 例 A（3 易物商栈 + 1 水磨）vs 例 B（3 易物商栈 + 1 货港）vs S1 单货港 | `C06`, `F06`, `C07`, `C08` | `visibility.js:185` 使 `C06` 与 `C07` 同为 `zoneStages.river=2, zoneProgress=0.72`；核验 `buildingTiers.harbor_wharf`（值为建筑等级 `1` 而非栋数）及 `zoneEraStyle.river`（例 A=1, 例 B=2）后，例 A 严格禁止货港装船并安全回退 S1 栈桥；例 B 仍将装船标为「演示（快照缺任务字段）」，不把有货港误判为正在发货；`C08`（`harbor_wharf=1` 但总栋数=1 处于 S1）留在 S1 不偷升石桥。 |
| 奇观 0% / 1% / 25% / 75% / 100% 完工 | `C09`–`C13`（及真实开局 `F05`, `F07`, `F08`） | **实证 1% 关键陷阱（`C10`）**：`engine.js:1357` 投入 1% 后，`wonderStages.bronze === 0`（`Math.floor(1/25)`）但 `zoneStages.wonder_bronze === 1`（`zoneProgress=0.01`）。解析器双读两字段，确保 1% 立即进入脚手架 S1 而非消失或跳级；完工（`C13`/`F08`）`rank` 升至 1、`pct` 归零、`wonderStages.bronze=4, zoneStages=2`。0%–75% 全程零成品金顶与日芒发光。 |
| 同一 `wonder_bronze` 语义冲突 | `mechanics.js:725-731` vs `scene_manifest.json:916-927` | 模拟定义为**青铜通海大灯塔**，画稿为**青铜太阳阶梯塔**。本轮在 UI 与报告中显式标注为「实验占位」，未改名、未改科技，也未把河港右岸哨塔错认作大灯塔；正式资产对齐留待美术立项确认。 |
| 河港已成型，工业未建 / 仅伐木营 / 无铸炉 S2 | `C14`, `C15`, `C16`（及真实开局 `F12`, `F16`） | **实测揭露缺图**：不仅 `zone_industry`（S2）含三座燃烧铸炉（5,888 px 发光），连 `zone_industry_s1`（S1）都已烘入燃烧土窑、亮斑（1,143 px 发光）与铜矿！而 `F16`（仅 1 座 `lumber_camp`）和 `C16`（4 伐木 + 2 锯木 + 1 工坊，无铸炉却达 `industry=S2`）均无冶炼火炉。解析器在无窑/无炉时安全回退荒野，实测 `industry` 自发光精确为 **0 px**（零炉火、烟柱、水面暖斑与炉工泄露）。 |

---

## 03　D2：真实五通道合成、双 3×3 矩阵、旧逻辑对照与顺序不变性

[renderer_l2_l3.js](renderer_l2_l3.js) 在原生 `1344×756` 分辨率下完整实现了 **Color（Plane 0 天空 + Plane 1 远山 + Plane 2 荒野与各区 S1/S2 独立 rect 与 zOrder）**、**RG16 Depth（硬阈值 `alpha > 0.34`）**、**Emissive**、**Skyline Cutout（逐像素复现 `painterly_cinema_proxy_exp.js:816-842` 含 `replacesCenterCutoutRect`）**、**State-Gated Zero-Spoiler Picking** 五通道独立合成（关闭天气、动态光与动画，固定相机与时间）。

### D2.1 矩阵 1：`center (S0/S1/S2) × wonder_bronze (S0/S1/S2)`

![D2 矩阵 1（新受控安全回退版）：固定 river=S2(货港)、quarry=farm=industry=S0；center<2 冲突时保留真实快照并不偷升 center](shots/matrix1_center_x_wonder_safe.png)

![D2 矩阵 1（美术压力测试强叠版）：强制按快照叠加奇观层以暴露 center=S0/S1 与奇观石基柱廊的建筑悬空断裂与天际线错配](shots/matrix1_center_x_wonder_stress.png)

| 矩阵 1 格位 | 模拟可达性裁决 | 证据来源 | 新受控行为 | 强叠压测暴露的美术问题 |
|---|---|---|---|---|
| `C0×W0`, `C1×W0`, `C2×W0`, `C2×W1`, `C2×W2` | **从模拟可达（5/9）** | `F01`/`F05`/`F07`/`F08` 等 Day-0 局次 | 直接按快照精确绘制 | `C2×W0` 中 `zone_center.webp` 顶部已有无日芒小金顶（`sun_temple`），在 `W1` 脚手架下被 `replacesCenterCutoutRect` 替换；若设计要求无奇观时山顶零金顶需拆离该圆顶 |
| **`C1×W1`, `C1×W2`** | **从模拟可达（2/9，打破旧假设！）** | **Playthrough 3（`F09` @ 9252s, `F10` @ 9308s）**：仅建 3 座 `hut`（`homes=3 < 4` 使 `center` 停在 S1）配合学院/档案/天文台从 Day-0 合法建成青铜奇观！ | **安全回退**：保留真实 `center=S1` 高台木寨，报告依赖冲突，隐藏奇观层 | `stages_manifest.json` 原假设 `wonder_bronze` 必然 `requiresStage: 2`，实证不成立！强叠图可见 `wonder_S2` 与 `center_S1` 重叠 17,179 px，石基柱廊直接悬空压在木寨上 |
| `C0×W1`, `C0×W2` | **规则排除（2/9）** | `formulas.js:1142,1962-2000`：`centerBuilt===0` 时 `scholarSlots===0` 且无 `hearth_circle`，Era 1 知识产出恒为 0，无法研发 `bronze_wonder_plan`（需 4400 知识）；但 `engine.js:1357` 建造奇观未校验 `center`，故受控存档可造出冲突 | **安全回退**：保留 `center=S0` 荒野台地，报告冲突，隐藏奇观层 | 强叠图暴露山顶荒坡直接浮出巨型宫殿阶梯塔，建筑断裂严重（单列美术压测） |

### D2.1 矩阵 2：`river (S0/S1/S2) × industry (S0/S1/S2)`（9/9 格全部实证开局可达）

![D2 矩阵 2：river × industry（9/9 格全部实证开局可达，固定 center=S2、wonder=farm=quarry=S0，单区发光统计精确到像素）](shots/matrix2_river_x_industry.png)

- **可达性突破（9/9 全部 Day-0 真实可达）**：通过 Playthrough 4/5/6（`F11`–`F16`）实证了全部 9 格——包括 **`river=2, industry=0`（`F12` @ 3780s，靠 `clay_shoal` 勘探 + 手工合成 + 市场购入铜锡炭零工业建成货港）** 与 **`river=2, industry=1 仅伐木`（`F16` @ 2604s）**。
- **重叠遮挡与单区发光实测**：`river_S2` 与 `industry_S2` 存在 **16,072 px** 透明交叠（`river_S2 × industry_S1` 重叠 2,875 px），按 `zOrder 3 → 4` 合成后斜桥左端稳定压在铸坊前沿之上无穿插；9 格中 `industry=0` 三格的 `industry` 自发光严格为 **0 px**（`ind=0`），`industry=1(含窑)` 恒为 **1,143 px**，`industry=2(含铸炉)` 恒为 **5,888 px**，绝对可加、零跨区串扰。

### D2.2 旧逻辑错误对照（`world_manager.js` & `painterly_cinema_proxy_exp.js`）

![D2.2 旧逻辑错误对照（左：旧 world_manager / proxy）vs 新受控分层（右）](shots/d2_legacy_vs_new_failures.png)

在全部 61 份样本上同步执行旧逻辑对照（[data/d1_audit.json](data/d1_audit.json)、[data/d2_matrices_qa.json](data/d2_matrices_qa.json)）：
- 旧 [world_manager.js](https://github.com/nancun1145/starfire/blob/0061284fb0228e5b521bb60feac5420ca502f799/js/world/world_manager.js#L244-L266) 在 **54/61 样本**中出错：使用过时 V2 键名（`housing`/`smelter`/`fortress`/`state.wonders.bronze`），导致 V3 住宅 `hut/longhouse/townhouse` 全部漏检（`center` 误判为 S0）、把 V3 耕区建筑 `hunting_camp` 错映射到 `river=S2`、仅 1 座 `lumber_camp` 布尔跳级成 `industry=S2` 三座燃烧铸炉（在 `C15` 上与新受控图产生 **149,740 px** 画面差与 **11,187 px** 发光差）。
- 旧 [painterly_cinema_proxy_exp.js](https://github.com/nancun1145/starfire/blob/0061284fb0228e5b521bb60feac5420ca502f799/exp_concept_proxy/painterly_cinema_proxy_exp.js#L5611-L5650)（及 [6299–6322](https://github.com/nancun1145/starfire/blob/0061284fb0228e5b521bb60feac5420ca502f799/exp_concept_proxy/painterly_cinema_proxy_exp.js#L6299-L6322)）在 **61/61 样本**中存在强改风险：奇观联动偷把 `center S1` 强升到 `S2`（`C18` 画面差 **99,142 px**）；双击/滚轮无视无货港把 `river` 偷升到 `S2` 并无门控硬切 L3（`C06` 例 A 画面差 **242,583 px**）。

### D2.3 建设顺序不变性（五通道全测，误差容限 = 0）

![D2.3 顺序不变性实机三联对照：路径 A→B vs 路径 B→A vs 新实例直接读档](shots/d2_order_invariance_5ch.png)

![D2 五通道独立合成实证（Color / RG16 Depth / Emissive / Cutout / Picking）](shots/d2_five_channels_strip.png)

- **对比样本**：冻结 `simTime=100, weather='sunny', season='spring'`，构造 `C19_order_AB`（先工业 S2 后河港 S2）、`C20_order_BA`（先河港 S2 后工业 S2）、`C21_order_reload`（全新引擎实例直接 `importState` 读档），三者导出快照 SHA-256 严格一致（`30abee2a9ace...`）。
- **事先声明容限与五通道实测结果**：误差容限 `maxChannelDiff <= 0`（零容差逐像素比对，共 `1,016,064 px/通道`）。结果 `C19 vs C20` 与 `C19 vs C21` 在 **Color、RG16 Depth、Emissive、Cutout、Picking 全部 5 个通道**的差异像素均为 **0 px**（`maxAbsChannelDiff = 0`），热区列表与所有渲染度量完全一致；**未测通道数 = 0**。

---

## 04　D3：L2→L3 泄露反例、安全回退与正例、真实交互及 T2 古典模式

### D3.1 故意制造的 L3 泄露反例 vs D3.2 最小可用安全回退与正例

![D3.1 故意泄露反例（左）vs D3.2 安全回退与六区全 S2 合法正例（右）](shots/d3_leak_vs_safe_and_positive.png)

| 测试工况 | 模式 | 泄露像素总数 | 分区泄露明细（基于 35mm `l3_object_id.png`） | 附加风险与结论 |
|---|---|---:|---|---|
| **反例 1：`C07`（有货港·无奇观·无工业）** | 故意强切 C 满建 35mm L3（[原图](shots/d3_deliberate_leak_c07.png)） | **78,149 px** | `wonder_bronze` **15,570**（+超 ID 8 穹顶细芒）、`industry` **22,331**（燃烧炉群）、`quarry` **22,127**、`farm` **18,121** | 外加 C 标注的 18 处画死人物/货堆/火光与泄露拾取（`[泄露拾取] 山顶金殿奇观`），且切镜首帧与缓存立即可见 |
| **反例 2：`C14`（有货港·工业未建）** | 故意强切 C 满建 35mm L3 | **78,149 px** | 左岸青铜铸炉群与火光（ID 6）直接提前泄露 **22,331 px** + 金顶/梯田/矿场 | 证明仅校验 `river=S2` 绝不足以放行 35mm L3 |
| **受控结果：`C07` / `F05` / `C06`** | D3.2 最小安全回退（[原图](shots/d3_safe_fallback_c07.png)） | **0 px** | 0（全部阻断原因仅记入调试区） | 保留已验证 L2（及受控 L2 局部放大），玩家画面绝不弹出未解锁建筑名；**该 58 个状态的 L3 美术覆盖明记为空缺** |
| **合法正例：`C13` / `F08`（六区全 S2+货港+铸炉）** | D3.2 放行 35mm L3（[原图](shots/d3_positive_l3_c13.png)） | **0 px** | 缺失区 = 无 | 可作为地点交代远景进出；显式标出 C 遗留 18 处静物、灯塔/太阳塔差异，装船仅标「演示（快照缺任务字段）」 |
| **旧 29mm 清底图** (`l3_river_clean/base.webp`) | 仅作独立对照模式 | — | 与 35mm 非同机位（三盆横桥、缺卫城与炉群），且已画入横桥、摊棚与塔 | **严禁自动充当未建河港的回退底图** |

### D3.3 静态通过后：T2 古典模式施工对照（河港 S1 → S2）

仅在静态门控 `data/d3_static_qa.json` 确认 `staticGatePassed === true` 后，才加载移植自 `exp/render-lab-t1-t5 @ 6076a973` 的古典砌筑模块 [t2_classical_adapter.js](t2_classical_adapter.js)（关闭动效并排对照见实机截图 [shots/t2_ui_1280x720.png](shots/t2_ui_1280x720.png)）。试验对象为已允许的古典建设 **河港 S1 (`M2_r1_i0`) → S2 (`C07`)**，明确验证 **模拟快照 `zoneProgress.river === 0.72` 与一次性视觉过渡插值 `t ∈ [0, 1]` 严格解耦**（完整逐通道数据见 [data/d3_t2_qa.json](data/d3_t2_qa.json)）：

![D3.3 静态通过后 T2 古典模式施工对照四行胶片条：全景 Color / 河港局部放大 / RG16 Depth / Emissive](shots/d3_t2_classical_filmstrip.png)

| 检查点 | 视觉插值 `t` | 模拟 `zoneProgress.river` | 相对纯 S1 差异（Color / Depth / Emissive） | 相对静态 T2-OFF S2 差异（Color / Depth / Emissive / Cutout / Picking） | 验证结论 |
|---|---:|---:|---|---|---|
| **起点** | `0.00` | `0.72`（未变） | **0 / 0 / 0 px** | `263,624 / 220,740 / 12,707 / 0 / 0 px` | 与静态 S1 逐像素一致（S1 100% 在场） |
| **25%** | `0.25` | `0.72`（未变） | `116,509 / 13,206 / 30,919 px` | `263,990 / 207,534 / 43,432 / 0 / 0 px` | 26 层砌筑前沿起步，石灰尘/火星与深度同步推进 |
| **50%** | `0.50` | `0.72`（未变） | `257,628 / 165,538 / 85,915 px` | `196,291 / 55,230 / 87,024 / 0 / 0 px` | 桥拱在 Color/Depth 同步升起，旧 S1 开始平滑退场 |
| **75%** | `0.75` | `0.72`（未变） | `263,597 / 220,736 / 13,481 px` | `10,090 / 4 / 1,213 / 0 / 0 px` | 上层合拢、旧 S1 淡出 65%，仅顶部边缘收口 |
| **88%（金边扫光）** | `0.88` | `0.72`（未变） | `263,382 / 220,740 / 160,806 px` | `154,212 / 0 / 157,424 / 0 / 0 px` | 完工金边扫光（0.78–0.99）生效，深度已归零差 |
| **终点** | `1.00` | `0.72`（未变） | `263,624 / 220,740 / 12,707 px` | **0 / 0 / 0 / 0 / 0 px**（五通道全零！） | **旧 S1 100% 退场、零余辉零火星、与 T2-OFF 逐位一致** |
| **中途切景中断** | `0.50 → 中断` | `0.72`（未变） | `263,624 / 220,740 / 12,707 px` | **0 / 0 / 0 / 0 / 0 px**（五通道全零！） | 中途切景/切样本/页面重载立即收束，无残影无漂移 |

### D3.4 真实浏览器交互、多分辨率原始尺寸与原速回放验收

1. **真实交互零写入与零剧透**（[data/d3_static_qa.json](data/d3_static_qa.json)）：在 headless Chrome 中对 `C01`（未解锁）、`C06`（例 A 水磨）、`F05`（有港无奇观）、`C13`（全 S2 正例）依次真实触发鼠标悬停、单击、双击河岸、5 步滚轮潜入与 5 步滚轮退回、10 份样本连续快切以及完整页面 `reload()`。结果：**快照 SHA-256 前后 100% 不变**、**模拟派发计数 = 0**、**玩家可见文本/Toast/拾取剧透 = 0**（修复了初测中 `C06` 标签误露「货港」二字的问题）、**页面错误 = 0**、**失败 HTTP 请求 = 0**。
2. **多分辨率原始显示尺寸实拍**：均在 **1280×720** 与 **1920×1080**（`device_scale_factor = 1`）同时验证带调试界面与按 `F` 隐藏调试界面的纯画面模式：
   - 720p：[带 UI 实拍](shots/ui_1280x720_harbor_no_wonder.png) · [隐藏界面纯画面](shots/pure_1280x720_harbor_no_wonder.png) · [T2 页 720p](shots/t2_ui_1280x720.png)
   - 1080p：[带 UI 实拍](shots/ui_1920x1080_harbor_no_wonder.png) · [隐藏界面纯画面](shots/pure_1920x1080_harbor_no_wonder.png)
3. **两段 MP4 原速（1.0×）浏览器回放校验**（[data/playback_qa.json](data/playback_qa.json)；**明确声明：以下为离线编码 24 fps H.264 视频在无头 Chrome 中的原速播放核验，绝不代表游戏实时渲染帧率**）：

| 视口原始尺寸 | 视频文件 | 标称时长 / 实播耗时 | 总解码帧数 | 报告掉帧 | 坏帧 | 播完状态 |
|---|---|---:|---:|---:|---:|---|
| `1280 × 720` | [d3_l2_to_l3_and_fallback.mp4](movies/d3_l2_to_l3_and_fallback.mp4) | 12.000s / 12.004s | 288 | 1 | 0 | `ended=true` |
| `1280 × 720` | [d3_t2_classical_reveal_compare.mp4](movies/d3_t2_classical_reveal_compare.mp4) | 7.500s / 7.501s | 180 | 0 | 0 | `ended=true` |
| `1920 × 1080` | [d3_l2_to_l3_and_fallback.mp4](movies/d3_l2_to_l3_and_fallback.mp4) | 12.000s / 12.034s | 288 | 42* | 0 | `ended=true` |
| `1920 × 1080` | [d3_t2_classical_reveal_compare.mp4](movies/d3_t2_classical_reveal_compare.mp4) | 7.500s / 7.505s | 180 | 18* | 0 | `ended=true` |

*\*注：1080p 下掉帧来自 2 核云 VM 无独立 GPU 的纯 CPU 视频缩放合成，全部帧均无损坏（`corruptedVideoFrames=0`）且编码前已用 PyAV 全量解码核对（288/288 与 180/180 无缺帧）。*

---

## 05　四类验收计数汇总：{正确展示, 安全回退, 错误泄露, 未测}

| 验证维度 | 正确展示 | 安全回退 | 错误泄露 | 未测（单列透明披露） |
|---|---:|---:|---:|---|
| **L2 首都全景（全部 61 份样本 · 新受控逻辑）** | **35**（六区与真实快照逐槽一致） | **26**（13 项全局门控回退：8 Era1 + 2 Era3/4 + 2 水栖/火山 + 1 畸形；13 项单区缺图/冲突回退：2 例 A 水磨 + 3 无炉工业 + 8 `center<S2` 奇观冲突） | **0** | Era 0/1/3/4 专属底图、水栖生态底图、V3 额外三区（`academy`/`wonder_stone`/`wonder_iron`）、动态天气/季节/昼夜光 |
| **L3 河港近景（全部 61 份样本 · 新受控逻辑）** | **3**（`F08`, `C13`, `H04` 六区全 S2 正例，标出 18 处静物与演示装船） | **58**（全部留在已验证 L2，零未建像素泄露；此 58 态 L3 美术覆盖记为空缺） | **0** | 非满建独立 L3 拆层画稿、真实任务驱动装卸、近栈桥补充机位 |
| **对照组（旧逻辑 + D3.1 故意泄露反例）** | — | — | 旧 `world_manager` **54/61** 出错；旧 `proxy` **61/61** 强升/无门控；D3.1 故意硬切 **2 组**实拍泄露（各 **78,149 px**） | — |
| **D2.3 顺序不变性与 D3.3 T2 古典模式** | 顺序不变性 **5/5** 通道 PASS（0 px 差）；T2 **7/7** 检查点+重载 PASS（终点与中断 5 通道全 0 px 差） | — | **0** | 其余区位 T2 动画、T2 非古典风格（现代/科幻）、真实 GPU 运行帧率 |
| **D3.4 真实交互与后续实验边界** | **4** 典型样本全动作 + **10** 样本快切 + **2** 次重载全部 PASS | — | **0** 写入 / **0** 剧透 / **0** 错报 | 真人玩家盲看、第二独立审图人、**E1 支撑脚 / E2 装卸 / E3 差分受光**（严格止步于 D） |

---

## 06　缺图清单（Art Gap Inventory）

| 编号 | 缺图项 | 触发的真实模拟状态 | 当前安全回退 | 现有资产为何无法复用 |
|---|---|---|---|---|
| **G1** | **L3 35mm 无奇观/无铸炉/无农矿清底基图 + 背景可开关层** | 青铜时代任何非全 S2 河港进港态（含首推对照① `F05`、② `F06`、③ `F07` 及 `C07`、`C14` 等 **58/61** 样本） | 留在已验证 L2，L3 覆盖空缺 | `l3_coherent_nb3.png` 烘死了 78,149 px 的奇观/铸炉/梯田/矿场与 18 处静物；旧 29mm 非同机位且自带桥/摊/塔 |
| **G2** | **L2 工业区「纯伐木/木作（无窑无炉）」S1 & S2 贴片** | `F02`/`F16`/`C15`（仅 `lumber_camp`）、`C16`（伐木+锯木+工坊无 `bronze_smelter`） | 回退 S0 荒野坡地（防炉火泄露） | `zone_industry_s1` 烘入燃烧土窑与 1,143 px 发光；`zone_industry` 烘入三炉与 5,888 px 发光 |
| **G3** | **L2 河港区「水磨成型、无货港」S2 贴片（例 A）** | `F06`（真实开局）与 `C06`（3 易物商栈 + 1 水磨，无 `harbor_wharf`） | 降级 S1 浅滩木栈，禁装船 | `zone_river.webp` 无水磨且烘入大型石桥与满建货港建筑群 |
| **G4** | **L2 `zone_center.webp` 拆离顶殿 + 奇观独立底托（适配 `center=S1`）** | `F05`/`C07`（无奇观时 `center` 顶已有小金顶）；`F09`/`F10`（真实开局 `center=S1, wonder=S1/S2`） | `C2×W0` 标风险；`C1×W1/W2` 隐藏奇观 | `zone_center.webp` 顶部烘入无日芒神殿圆顶；`zone_wonder_bronze` 底部假定有 S2 石柱基座 |
| **G5** | **青铜奇观资产语义统一（青铜通海大灯塔 vs 太阳阶梯塔）** | 全部 `wonder_bronze > 0` 状态 | 显式标注太阳塔为实验占位 | `mechanics.js:725` 为海港/通海大灯塔，现图在山顶画成太阳阶梯塔 |
| **G6** | **V3 未覆盖三区（`academy`/`wonder_stone`/`wonder_iron`）与跨时代/水栖底图** | Era 1 石器（`F01`–`F04`）、Era 3 铁器（`C22`）、水栖（`C23`） | 全局门控安全回退 / 单列 `UNCOVERED` | 仓库当前仅有陆地青铜一套 Style E 资产 |

---

## 07　最小补图排序与「值得先补的第一块底图」

按 **可达状态受影响范围 × 可复用程度** 从高到低排序（不做整景重绘、不换机位生图）：

### 🥇 第 1 顺位（值得先补的第一块底图）：L3 35mm「无奇观/无铸炉/无农矿」清底基图
- **为什么最先补**：它单块就能把本轮 58 个被拦截的青铜进港状态中最核心的 **「有货港、无奇观 / 奇观施工 / 无铸炉」** 全部从「L3 覆盖空缺」解锁为可真实进入的 L3 地点远景，并能直接作为后续所有远景分层的公共底板（复用于 `F05`, `F07`, `F12`, `F16`, `C07`, `C09`–`C12`, `C14`–`C16` 等全部中期可达态，复用度最高）。
- **必须恢复的干净地形（精确到 1344×756 区域与 ID）**：
  1. **山顶奇观区（ID 8 及向上外溢的穹顶细芒，约 `[465, 98, 640, 216]`）**：完整擦除成品金顶、柱廊、顶部双火盆与延伸至天空的日芒细线，**恢复干净的卫城平顶石台/淡暖远空与山脊雾色**（不借用 `l3_object_id` 或法线冒充底色）。
  2. **左岸铸炉区（ID 6，约 `[20, 270, 270, 445]`）**：擦除三座高炉、燃火炉口、木棚、料堆、黑烟与地面/水面暖色反光，**恢复与桥左端自然衔接的赭石岩坡、低矮灌木与冷青河岸阴影**。
  3. **左上矿崖（ID 3）与中景梯田（ID 4）**：擦除采石台阶、双木吊机、洞内火点与金黄梯田/高架水渠，**恢复原始青铜山谷的野草岩崖与连贯山坡**。
  4. **同步清理 Exp C 标注的 18 处活动静物中的动态干扰项**：至少清掉 `01、02` 桥上行人、`03–05` 岸边人物与长影、`10、17` 右岸人物与 `06、07、09` 可变货堆，为实验 E1/E2 留出干净接收面。
- **必须原样保留的前景遮挡关系**：
  1. **前景三孔斜石桥主体、桥墩水线倒影与近侧石桥栏（ID 7/9）**：桥栏上缘必须完整压住左岸铸炉地形下缘与中景梯田山坡下缘，保持近暗远淡透视。
  2. **前景左下木栈桥、三根近排木桩与板边立面（`surfaces.json`）**以及 **固定棚屋/陶罐/灯杆（Exp C 标号 `08、11、18`）**：保留所有前景硬遮挡与 `05` 陶罐沿，确保实验 C 已验证的船体与木桩遮挡层直接沿用不失效。
  3. **四只桥盆与右塔实体（`12–16`）**：实体可留作河港 S2 结构，但须把火焰与周围亮斑拆成可开关自发光层。
- **配套最小远景叠片（挂在此清底基图之上）**：仅需从原 `l3_coherent_nb3.png` 精准抠出 4 块带羽化边缘的远景叠片（`wonder_s2`、`industry_s2`、`farm_s2`、`quarry_s2`）外加 1 块 `wonder_s1` 脚手架远景贴片，即可用 **1 块新清底图 + 局部抠片**覆盖几乎全部青铜中期 L3 状态。

### 🥈 第 2 顺位：L2 工业区「纯伐木/木作（无窑无炉）」S1/S2 贴片
- **影响范围**：消除 `F02`/`F16`/`C15`（真实开局必经阶段）与 `C16`（无铸炉 S2）被迫回退荒野的视觉断层。
- **具体内容**：在 `zone_industry_s1` (`192,367,267×125`) 与 `l2_industry_clean_people` 范围内，提供一套**纯木棚、原木堆、锯木架、零火炉、零烟柱、0 px 自发光**的贴片，保留左岸山坡与 `river` S2 石桥左端（`zOrder 4`）的前景遮挡关系。

### 🥉 第 3 顺位：L2 河港区「水磨成型、无货港（例 A）」S2 贴片
- **影响范围**：直接解决优先对照②（`F06` 真实开局可达、`C06` 例 A），让玩家建出 3 易物商栈 + 水磨时真的在河岸看见转动水车与磨坊，而不会在缺图时被迫停在 S1 茅草栈桥。
- **具体内容**：沿 `zone_river_s1` 浅滩与下游河弯绘制木构水车、磨坊与商栈扩展，**不画大型三孔石桥与货运大码头**，保持下游河面开阔以便未来升级到 `harbor_wharf` S2 时平滑过渡。

### 第 4 顺位：L2 `zone_center.webp` 顶殿拆离 + 奇观独立底托 & 通海大灯塔语义定稿
- **影响范围**：彻底解决 `C2×W0` 山顶小金顶歧义与 `F09`/`F10`（`center=S1, wonder=S1/S2`）冲突回退，并在正式生产前明确 `wonder_bronze` 究竟落位山顶太阳阶梯塔还是海口/河口青铜大灯塔。

---

## 08　制作成本、运行环境与停止边界

- **零外部生成成本**：本轮新增 AI 生图 **0 张**，新增付费服务 **0 项**，整景重绘 **0 次**，主线仓库 `main` 改动 **0 文件**且未合并；成果按用户指令归档至独立分支 `exp/visual-states-d`。
- **实测环境**：Linux 云虚拟机，Intel Xeon @ 2.30 GHz（2 核 CPU），7.8 GiB 内存，Google Chrome `158.0.8127.36`（Playwright 无头 + ANGLE SwiftShader），Node.js `v22.23.5`，Python `3.12.16`（Pillow + PyAV/libx264）。
- **自动化脚本实测耗时**：
  - 资产锁定与哈希校验（[stage_readonly_inputs.py](scripts/stage_readonly_inputs.py)）：< 1s
  - `sim_v3` 不变量测试 + 61 份样本导出（[export_d1_samples.js](scripts/export_d1_samples.js)）+ 10 项审计（[audit_d1_mapping.js](scripts/audit_d1_mapping.js)）：约 4s
  - 静态门控全项浏览器 QA + 多分辨率 + 矩阵 + 五通道不变性 + 交互 + 12s 视频编码（[capture_d2_d3_static.py](scripts/capture_d2_d3_static.py)）：**89.70s**
  - 静态后 T2 古典模式 7 检查点 + 4 张刷新图板 + 7.5s 并排视频编码 + 720p/1080p 原速回放校验（[verify_t2_classical.py](scripts/verify_t2_classical.py)）：**156.84s**（含 39s 实时 1× 视频回放）
- **日志与完整哈希**：[data/inputs.json](data/inputs.json) · [SHA256SUMS](SHA256SUMS) · [logs/invariants_sim_v3.log](logs/invariants_sim_v3.log) · [logs/d1_export.log](logs/d1_export.log) · [logs/d2_d3_static_browser.log](logs/d2_d3_static_browser.log) · [logs/d3_t2_browser.log](logs/d3_t2_browser.log)。
- **严格停止边界**：**实验 D 到此止步，未执行 E1（支撑脚）、E2（装卸）、E3（接收面差分受光）**。后续交接契约与接口缺口详见 [HANDOFF_E.md](HANDOFF_E.md)。
