# S1 分阶段建造三态同步与零剧透接口规范（STATE_SYNC_SPEC）

- **实验目录**：`exp_visual_states_s1/`
- **交接目录**：`exp_visual_states_s1/exchange/visual_states_s1_v1/`
- **目标分支**：`exp/visual-states-s1`（父提交 `17de272f0192623948354804057dec1f3021eb31`）
- **画幅与坐标**：锁定 35mm 青铜首都 L3 画幅 `1344×756`（16:9），左上角为 `(0, 0)`；左岸 1:1 焦距视口 `[0, 218, 480, 488]`（`480×270`）。
- **色彩空间约定**：
  - 底图与合成输出：`sRGB 8-bit`；
  - 掩码与辅助通道：`Linear Non-sRGB`（`RGBA8` / `L8`）；
  - 实时合成与风化/水面暖反计算：`Linear Rec.709`。

---

## 1. 双区空间分区与严格 `0 LSB` 边界

| 功能区 | 拾取 ID | 紧裁 ROI (`[x, y, w, h]`) | 可写像素上限 | 与另一区重叠 | 非目标外部像素变化 |
| --- | --- | --- | --- | --- | --- |
| 山顶青铜奇观 (`wonder_bronze`) | `ID 8` | `[455, 98, 194, 110]` | 上游 `summit_master_mask` | `0 px` | 全部 9 态严格 **`0 LSB`** |
| 左岸青铜铸坊 (`industry`) | `ID 6` | `[0, 266, 406, 183]` | `foundry_union_mask \ foundry_fg_protected_mask = 34,806 px` | `0 px` | 全部 9 态严格 **`0 LSB`** |
| W5 左岸风化叠加 (`S2` 专属) | `ID 6` | `[0, 280, 408, 170]` | `19,852 px`（不含炉火芯） | `0 px` | `S0/S1` 严格 **`0 LSB`** |
| `S2` 近岸暖色水面反光 (`S2` 专属) | `ID 2` | `[0, 550, 240, 140]` | `9,885 px`（严格限 `ID 2` 水域） | `0 px` | 非水域泄漏 **`0 px`**；`S0/S1` **`0 LSB`** |

- **合成顺序不变性**：先叠山顶再叠铸坊，与先叠铸坊再叠山顶在全部 `3×3 = 9` 态下差异严格为 **`0 LSB`**。
- **合法拆除/逆转**：任意组合按 `(S2, S2) → (S1, S1) → (S0, S0)` 回退后，逐像素与直接切到 `(S1, S1)`、`(S0, S0)` 差异严格为 **`0 LSB`**（回退后 `S0×S0` 的 RGB `SHA-256[:16]` 均恒为 `8e6dcf7b599fcc00`）。

---

## 2. 建造阶段 × 风化 / 炉火 / 阴影 / 水面反光 / 拾取同步门禁

| 铸坊阶段 | 拾取 `ID 6` 像素 | 冶炼有效负荷 `smeltEffective` | W5 下风向黑烟 `R` | `S1` 施工扬尘 & 降雨 `G` | 炉火发光芯 | 铸坊阴影模式 | 近岸暖色水面反光 (`ID 2`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **`S0` 空底裸坡** | `0 px` | 强制 **`0.0`**（即便输入 `0.85`） | 禁止（`0 LSB`） | 禁止（`0 LSB`） | **`0 px`** | `NONE`（`0 px`） | 禁止（`0 px / 0 LSB`） |
| **`S1` 在建施工** | `22,185 px` | 强制 **`0.0`**（即便输入 `0.85`） | 禁止（`R_max = 0`） | **允许**：干态施工扬尘 + 真实降雨 `G`（自然蒸发 `0–90m`） | **`0 px`** | `SCAFFOLDING_CONTACT`（`12,768 px` 脚手架接触影） | 禁止（`0 px / 0 LSB`） |
| **`S2` 完工运营** | `26,938 px` | `clamp01(smelt_load)` | **允许**：复用 W5 左岸 `26,621 B`（`B=0`） | 由 W5 `G` 通道 + 炉旁热源速干接管 | **允许**（`43 px` 炉口火芯，火盆 #12/#13 始终受保护） | `COMPLETE_FOUNDRY` | **仅 `S2` 且 `smeltEffective > 0` 允许**（`9,885 px`，严格在 `ID 2` 左岸近水） |

山顶奇观同步拾取 `ID 8`：`S0 = 0 px`、`S1 = 9,849 px`、`S2 = 8,534 px`；天际线与剪影完全随图层同步替换，不触碰外部天空（`sky_outside_summit_max_lsb = 0`）。

---

## 3. 统一只读裁决器契约 `resolveVisualState(snapshot, opts)`

- **代码文件**：`s1_resolver.js`（UMD 规范，Node.js 与浏览器共用同一份逻辑）。
- **只读与零写入红线**：
  - 严禁修改传入 `snapshot` 对象（实测 61 份真实样本变异 `0` 次）；
  - 返回值恒含 `simDispatchCount: 0`（严禁触发任何模拟推演写入）。
- **输入模式**：
  1. `schemaVersion === "3.0.0"` 完整只读视觉快照（兼容 `d1_samples.json` / `exp_visual_states_d`）；
  2. 直控双区阶段命令 `{ mode: "stage_direct", summit: "S0"|"S1"|"S2", foundry: "S0"|"S1"|"S2" }`。
- **零剧透安全回退规则**：
  - 凡遇到**未知/非法阶段字符串**（如 `"S9_FUTURE_ORBITAL"`、`"S3_SPACE_SMELTER"`、`""`）、**空对象 `{}` / `null`**、**未知 `schemaVersion`**、**缺必需字段**、**解锁矛盾**、**非 Era 2 或水生生态**、以及**禁止/未解锁河港（`C01_river_locked_s0`）**，一律 `0` 异常安全回退至 `{ summit: "S0", foundry: "S0" }`，且 `smeltEffective = 0`、`spoilerExposed = false`。
  - 未覆盖区位（`academy`、`wonder_stone`、`wonder_iron`）记录在 `uncoveredZonesAudit`，`rendered: "NONE_ZERO_PX"`、`borrowWonderArt: false`，**严禁借用山顶青铜奇观或铸坊素材**。
  - `industry` 仅有伐木/木工或无 `bronze_smelter`（如 `C15`、`C16`）时保持 `foundry = S1`，绝不越级露出 `S2` 点燃炼炉。

---

## 4. 两例可机检拦截故障门禁

| 故障标识 (`faultMode`) | 注入缺陷 | 机检红线阈值 | 实测异常指标 | 门禁裁决 |
| --- | --- | --- | --- | --- |
| `s1_premature_smoke_and_fire` | `S1` 在建态误开 W5 黑烟 (`smelt=0.85`) 并点燃炉口火芯 | `max_s1_smelt_effective = 0.0` 且 `max_s1_furnace_fire_px = 0` | `smelt=0.85`、异常改写 `20,177 px`（max `226 LSB`）、炉火芯 `43 px` | **`FAIL_CAUGHT`** |
| `unknown_state_spoiler_leak` | 陌生状态 `"S9_FUTURE_ORBITAL"` 未回退 `S0`，提前剧透满建奇观与铸坊 | `require_fallback_to_S0 = true` 且 `max_unknown_spoiler_pick_px = 0` | 提前暴露 `ID8: 8,534 + ID6: 26,938 = 35,472 px` 拾取区（RGB 泄露 `52,704 px`） | **`FAIL_CAUGHT`** |
