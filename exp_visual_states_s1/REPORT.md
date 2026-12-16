# 星火 02 · S1 分阶段建造三态组合与风化/倒影联动实验报告（REPORT）

- **实验目录**：`exp_visual_states_s1/`
- **交接目录**：`exp_visual_states_s1/exchange/visual_states_s1_v1/`
- **目标独立分支**：`exp/visual-states-s1`（父提交 `17de272f0192623948354804057dec1f3021eb31`，来自 `exp/weathering-w5`）
- **固定只读上游输入**：
  - W5 铸坊三通道风化：`17de272f0192623948354804057dec1f3021eb31`（`exp_weathering_w5/exchange/weathering_w5_v1/`，复用左岸 `26,621 B`）
  - 35mm 青铜铸坊与山顶分层：`0c307a743ea1f672ce8543a44f3c9740e5f10c5a`（`exp_d_35mm_foundry/`）
  - 视觉状态规范参考：`d350222a176836585f67b86a150e873ce919b9ac`（`exp_visual_states_d/`）

---

## 1. 正常画幅（720p / 1080p）核心结论、方案取舍与剩余风险

### 1.1 核心结论
- **双区 `3×3 = 9` 态与合法拆除完全达标（建议冻结）**：在锁定 35mm 青铜首都 L3 画幅（`1344×756`）上，补齐了严格锁在 `foundry_union_mask \ foundry_fg_protected_mask`（`34,806 px`）内的 **左岸铸坊 `S1_construction` 图层**（半砌砖石炉基 + 原木脚手架 + 石料堆 + 同步接触影，**`0 px` 炉火、零烟羽、零完工屋顶**），并与上游山顶奇观三态打通全部 **`9` 种组合**及 **`S2 → S1 → S0` 合法拆除逆转**。全部 9 态对河桥、水面、采石场外部、远山、天空的静态像素扰动均为 **`0 LSB`**，合成顺序不变性 **`0 LSB`**，拆除回退后与直切 `S0×S0` 逐字节一致（`SHA16 = 8e6dcf7b599fcc00`）。
- **建造阶段与风化 / 炉火 / 阴影 / 水面反光严格同步**：统一只读裁决器 `resolveVisualState(snapshot)` 实测证明：
  - `foundry = S0`：即便强行传入 `smelt_load = 0.85`，W5 黑烟、炉火、铸坊阴影与水面暖反光全部归零 **`0 LSB`**；
  - `foundry = S1`：硬门控 `smelt_effective = 0`（严禁黑烟与炉火、`R_max = 0`），同时允许干态施工扬尘（`ΔL = +3.9033`）、真实降雨湿暗（`dry=0m`, `ΔL = -15.1518`，`dry=90m` 干净归零 `0 LSB`）与脚手架接触影（`12,768 px`）；
  - `foundry = S2`：完整复用 W5 左岸 `26,621 B`（`26.00 KiB`）下风向烟尘 `R`（`ΔL = -10.2459`）、降雨/热源速干 `G` 与维护恢复，开放 `43 px` 炉口火芯，并仅在 `S2` 运营态启用 `3,940 B` 近岸微弱暖色水面反光（`9,885 px` 严格锁在 `ID 2` 左岸近水，非水域泄漏 **`0 px`**）。
- **只读零剧透门禁与双故障拦截全过**：`s1_resolver.js` 在 Node.js 下通过全部 **61 份真实 `d1_samples.json`** 与 **10 项陌生/恶意压测**（含 `"S9_FUTURE_ORBITAL"`、`{}`、`null`、`C01_river_locked_s0`、`H01`、`academy=S2`），实现 `0` 异常、`0` 快照变异、`simDispatchCount = 0`、`academy` 借用奇观素材 `0` 次；两例可机检拦截反例（`s1_premature_smoke_and_fire`、`unknown_state_spoiler_leak`）均稳定触发 `FAIL_CAUGHT`。
- **单区 `S1` 成本账本明确**：左岸铸坊完整 `S1` 纯图像增量 **`113,837 B`（`111.17 KiB`）**（含 `3,732 B` 共享状态表为 `117,569 B` / `114.81 KiB`），单次生图 `18.0 s`、`0` 次美术返工；上游山顶紧裁 `S1` 为 **`40,133 B`（`39.19 KiB`）**。建议每座首都仅对 **`wonder_bronze`、`industry`、`river`、`center`** 四个高占屏核心地标配齐 `S0/S1/S2` 三态（估算合计 `~290–360 KiB`），而 **`quarry`、`farm` 及外围次级填充区**采用 `S0 → S2` 两态直切（`0 B` 额外 `S1` 图层）。

### 1.2 保留与放弃的方案
- **保留方案**：
  1. **紧裁 ROI 精确整数替换 + `A=0` RGB 清零**：铸坊紧裁 `ROI [0,266,406,183]`、山顶紧裁 `ROI [455,98,194,110]`，并在 `A=0` 像素清零 RGB，将 `foundry_s1_construction_crop.png` 从初版 `161,457 B` 压缩至 **`92,463 B`**（省 `42.7%`）且保持外部 **`0 LSB`**；
  2. **双区完全正交的独立阶段通道**：`S1` 施工扬尘/降雨使用独立 `R=0, B=0` 掩码（`5,732 B`），与 `S2` 复用的 W5 `26,621 B` 物理隔离，彻底杜绝施工态漏出冶炼黑烟；
  3. **`S2` 专属轻量近岸暖反叠加图 (`3,940 B`)**：诚实面对上游 `l3_coherent_nb3.png` 因岸崖与石桥遮挡未预烘烤炉火水反的事实，不在静态底图做破坏性重绘（保持静态 9 态切换水面 `0 LSB`），而是在 `S2 && smeltEffective > 0` 时于 `ID 2` 左岸近水区叠加节制的线性暖色微光（均值 `ΔR = +4.81`）；
  4. **Node.js + 浏览器共用 UMD `s1_resolver.js`**：保证离线回归脚本与前端交互审片台执行完全同一套只读零剧透规则。
- **放弃方案**：
  1. **放弃全幅 `1344×756` 整图切换 `S1`**：全幅整图既带来 `~1.6 MiB/态` 膨胀，又会在多区组合时形成 `3^N` 组合爆炸；
  2. **放弃全城 6–8 区无差别手绘 `S1`**：远景 `quarry`/`farm` 在 720p 下辨识度弱，维护与掩码 QA 成本大于视觉收益；
  3. **放弃为未覆盖区（`academy` / `wonder_stone` / `wonder_iron`）借用山顶青铜奇观脚手架**：违反零剧透与美术区位隔离原则，已做硬门禁拦截。

### 1.3 剩余风险
1. **多区并发 2D Canvas CPU 像素合成开销**：当前离线审片台使用纯 JavaScript 2D Canvas 逐像素执行 Linear Rec.709 合成（适合单帧离线审片），未来接入实机主游戏渲染循环时须迁移至 WebGL2/GPU Fragment Shader（架构等价，但本轮未测真机 GPU 帧耗）；
2. **其他区位（`river` / `center`）的 `S1` 尚未实画**：本轮仅实测 `wonder_bronze` 与 `industry` 双区，其他区位成本账本基于本轮两区实测外推估算；
3. **仅完成机械视觉与主对话原片核验，未做真实外部玩家盲测**：脚手架辨识度与近岸暖反光审美强度尚待团队外部盲测复核。

---

## 2. 实测记录（Measured）

### 2.1 左岸铸坊 `S1` 制作门禁与边界约束（`data/s1_foundry_build_audit.json`）
- **编辑掩码硬约束**：`foundry_union_mask \ foundry_fg_protected_mask = 34,806 px`；与山顶重叠 `0 px`、与水域重叠 `0 px`、与天空重叠 `0 px`；`S1` 掩码外像素差异 **`0 px`**；边界环接缝 `RMSE = 6.595`。
- **内容纯净度门禁**：
  - `S1` 炉火发光芯：**`0 px`**（火盆 #12/#13 原焰受保护完整保留 `249 px / 219 px`）；
  - `foundry_s1_rain_dust_mask_rgba.png`：`R_max = 0`、`B_max = 0`（从掩码根源杜绝黑烟与铜绿）；
  - 铸坊拾取 `ID 6` 像素：`S0 = 0 px`、`S1 = 22,185 px`、`S2 = 26,938 px`；
  - `S1` 脚手架接触影有效像素：`12,768 px`；`S2` 近岸暖反光掩码像素：`9,885 px`（全部在 `ID 2` 水域内）。

### 2.2 双区 `3×3 = 9` 态矩阵与合法拆除逆转（`data/s1_9matrix_and_sync_audit.json`）

| 组合 (`山顶 × 铸坊`) | RGB `SHA16` | 顺序不变性 | 非目标外部 | 水面 / 石桥 / 采石场外 / 天空外 | 山顶 `ID 8` | 铸坊 `ID 6` | 炉火芯 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `S0 × S0` | `8e6dcf7b599fcc00` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `0 px` | `0 px` | `0 px` |
| `S0 × S1` | `a36ff9893183571f` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `0 px` | `22,185 px` | `0 px` |
| `S0 × S2` | `f175a2571cfa22f4` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `0 px` | `26,938 px` | `43 px` |
| `S1 × S0` | `c7b4146b1fa95333` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `9,849 px` | `0 px` | `0 px` |
| `S1 × S1` | `53b1ca7c7fb99629` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `9,849 px` | `22,185 px` | `0 px` |
| `S1 × S2` | `4105a14a8edba483` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `9,849 px` | `26,938 px` | `43 px` |
| `S2 × S0` | `37e1fcfee0f845b9` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `8,534 px` | `0 px` | `0 px` |
| `S2 × S1` | `44b50164349ac547` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `8,534 px` | `22,185 px` | `0 px` |
| `S2 × S2` | `850ecc3485886453` | `0 LSB` | `0 LSB` | 全部 `0 LSB` | `8,534 px` | `26,938 px` | `43 px` |

- **合法拆除/逆转实测**：`(S2,S2) → (S1,S1)` 与直切 `(S1,S1)` 最大差 **`0 LSB`**；`(S1,S1) → (S0,S0)` 与直切 `(S0,S0)` 最大差 **`0 LSB`**，双方 `SHA16` 均为 `8e6dcf7b599fcc00`；浏览器端 `c06_legal_rollback_exact_s0` 同样验证 Canvas 输出逐像素完全可逆（`e9fb14d8931b5bb8 == e9fb14d8931b5bb8`）。

### 2.3 阶段联动风化、降雨、炉火与近岸暖反光实测（`data/s1_9matrix_and_sync_audit.json`）

| 阶段与场景 | 请求 `smelt` | 有效 `smelt` | 区域平均 `ΔL` | 改写像素 | 炉火芯 | 近岸暖反光 (`ID 2`) | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `S0` 强压测试 | `0.85` | **`0.00`** | `0.0000` | `0 px` | `0 px` | `0 px` (`0 LSB`) | 严守空底 `0 LSB` |
| `S1` 晴天施工扬尘 | `0.85` | **`0.00`** | `+3.9033` | `22,168 px` | `0 px` | `0 px` (`0 LSB`) | 扬尘生效、黑烟 `0 LSB` |
| `S1` 真实降雨 (`dry=0m`) | `0.85` | **`0.00`** | `-15.1518` | `22,154 px` | `0 px` | `0 px` (`0 LSB`) | 响应降雨，`dry=90m` 归 `0 LSB` |
| `S2` 满负荷 W5 烟尘 + 水反 | `0.85` | `0.85` | `-10.2459` | `19,833 px` | `43 px` | `9,885 px` (max `36 LSB`, `ΔR=+4.81`, 非水漏 `0 px`) | 完整 W5 + 水反同步开启 |
| `S2` 降雨 (`0m` → `20m` 炉旁速干) | `0.85` | `0.85` | `-24.8345` → `-19.1792` | `19,852 px` | `43 px` | `9,885 px` | 复用 W5 炉旁热源速干 |
| `S2` 维护恢复 (`maint=0.75`) | `0.85` | `0.85` | `-5.3663` | `19,427 px` | `43 px` | `9,885 px` | 维护减缓松散黑烟 |

### 2.4 只读快照回归、双故障门禁与干净目录浏览器 QA
- **Node.js `s1_resolver.js` 回归（`data/s1_resolver_and_faults_audit.json`）**：
  - 61 份真实 `d1_samples.json`：`exceptions = 0`、`mutationCount = 0`、`simDispatchTotal = 0`、`academyBorrowedWonderCount = 0`；
  - 关键样本：`C01_river_locked_s0 → S0×S0`（锁定回退）、`H01_malformed_missing_fields → S0×S0`（缺字段回退）、`C09(0%) → S0×S2`、`C10(1%) / F07(25%) → S1×S2`、`C13 / F08(100%) → S2×S2`、`C14 → S0×S0`、`C15 / C16(无炼炉) → S0×S1`；
  - 10 项陌生/恶意压测（`"S9_FUTURE_ORBITAL"`、`"S3_SPACE_SMELTER"`、`{}`、`null`、`""`、错误 schema、缺 `zoneStages`、`C01_locked`、`H01`、`academy=S2`）：**10/10 全部安全回退 `S0×S0`**，零剧透暴露。
- **两例可机检拦截故障反例**：
  - ① `s1_premature_smoke_and_fire`：`S1` 误开 W5 黑烟（`smelt=0.85`）与炉火，导致 `20,177 px` 异常改写（max `226 LSB`）与 `43 px` 提前火芯 → **`FAIL_CAUGHT`**；
  - ② `unknown_state_spoiler_leak`：`"S9_FUTURE_ORBITAL"` 未安全回退，提前剧透 `ID8: 8,534 + ID6: 26,938 = 35,472 px` 拾取区（RGB 泄露 `52,704 px`, max `193 LSB`） → **`FAIL_CAUGHT`**。
- **独立干净目录 Headless Chromium QA（`data/s1_browser_qa.json`）**：
  - 将 `exp_visual_states_s1/` 完整拷入隔离 `/tmp` 干净目录测试（无上级仓、`0` 外部请求）：`1280×720` 与 `1920×1080` 首屏全要素零裁切（720p `kpiBottom=700 <= 720`, `ctrlBottom=574 <= 720`），**`12/12` 项交互/回退/故障/解析器/图板校验全通过**，`console_errors = 0`、`page_errors = 0`、`http_errors = 0`。

---

## 3. 单区 `S1` 成本账本与首都配置建议（摘要，详见 `exchange/visual_states_s1_v1/STAGED_BUILD_COST_GUIDE.md`）

| 资产口径 | 实测字节 | 二进制 KiB |
| --- | --- | --- |
| **左岸铸坊单区 `S1` 纯图像运行增量**（`S1` 主图 `92,463 B` + `picking 1,677 B` + 脚手架影 `13,965 B` + 施工尘/雨 `5,732 B`） | **`113,837 B`** | **`111.17 KiB`** |
| 左岸铸坊 `S1` 图像 + 共享状态表 `s1_staged_build_state.json` (`3,732 B`) | `117,569 B` | `114.81 KiB` |
| 山顶奇观单区 `S1` 上游紧裁对照（主图 `39,361 B` + `picking 772 B`） | **`40,133 B`** | **`39.19 KiB`** |
| **双区 9 态全套纯图像运行总计**（铸坊三态+水反 `282,434 B` + 山顶三态 `104,439 B` + 复用 W5 左岸 `26,621 B`） | **`413,494 B`** | **`403.80 KiB`** |
| 双区 9 态全套图像 + 状态表 (`3,732 B`) + 共享 `s1_resolver.js` (`15,951 B`) | `433,177 B` | `423.02 KiB` |

- **首都各区建议**：**`wonder_bronze`、`industry`、`river`、`center`** 配齐 `S0 / S1 / S2` 三态（估算合计 `~290–360 KiB`）；**`quarry`、`farm` 及次级民居/外围填充区** 采用 `S0 → S2` 两态直切（`0 B` 额外 `S1` 图层）。

---

## 4. 估算（Estimated）、主观判断（Subjective）与未测项（Untested）

- **估算（Estimated）**：
  - `river`（河港主桥）单区 `S1` 预计 `~85–115 KiB`、`center`（中心卫城）预计 `~55–90 KiB`，单座首都推荐 4 核三态 `S1` 总增量约 `~290–360 KiB`；
  - 迁移至实机 WebGL2 单 Fragment Pass 合成（2 个局部 ROI 采样 + 1 个 W5 采样 + 1 个水域暖反采样）预计在主流核显/独显下额外着色开销极低，但尚未实测。
- **主观判断（Subjective）**：
  - 主对话对 `Board 0`–`Board 3` 及 720p 审片台原片逐帧目检认为：铸坊 `S1` 原木脚手架、半砌石基与裸露木棚骨架在 Style E 油画笔触下与周围河桥、山坡融合自然，与 `S0` 裸坡和 `S2` 满建高炉差异在 720p 全幅下清晰可辨；`S2` 近岸暖反光克制不刺眼。
- **未测项（Untested）**：
  1. 未开展外部真实玩家或美术团队的独立盲测问卷；
  2. 未在真实独显/集显设备上测量游戏主循环 WebGL2/GPU 多区并发实时帧耗时（FPS）；
  3. 本机 VM 未安装 Blender，故未对 3D 离线场景执行几何重烘焙（全部几何掩码与深度/ID 只读复用上游冻结资产 `0c307a74`）；
  4. 未接入游戏模拟核或实际存档回放循环（本轮仅做美术与只读解析器离线实验）；
  5. 除 `wonder_bronze` 与 `industry` 外的其余首都功能区（`river`/`center`/`quarry`/`farm`）尚未实际绘制 `S1` 局部图。

---

## 5. 耗时、人工干预、返工记录与环境

- **实测耗时**：
  - Style E 铸坊 `S1` 局部生图（`generate_image`）：**`18.0 s`**（`1` 次调用）；
  - 自动化构建、9 态验证、61 实样+故障回归与 Playwright QA 脚本总计：**`17.43 s`**（`step1: 1,971.96 ms` + `step2: 3,604.02 ms` + `step3: 1,419.22 ms` + `browser_qa: 10,434.94 ms`）；
  - 自动计算与生图等待总计 **`35.43 s`**。
- **人工干预**：**`0` 次**。
- **返工记录**：
  - 美术生图返工：**`0` 次**（首图一次性通过风格、视角、零火零烟与接缝检验）；
  - 工程脚本内部自检修正（`4` 项轻修正，均已闭环）：① `A=0` RGB 清零将 `S1` 裁剪体积从 `161,457 B` 降至 `92,463 B`；② 采石场保护核验排除上游 `foundry_union_mask` 合法覆盖的 `1,791 px` 烟囱后坡像素；③ 补齐 `d1_samples.json` 中 `C14/C15/C16` 精确 ID 并将 Fault 1 注入火芯限定在 `y ∈ [352, 392)` 炉口拱洞；④ 审片台顶栏/工具条防折行与 `W5(26.0 KiB)` 二进制单位统一。
- **运行环境**：`Linux-6.18.65-x86_64-with-glibc2.39`（Ubuntu 24.04），`Python 3.12.16`、`NumPy 2.5.5`、`Pillow 13.0.0`、`Node.js 22`、`Playwright Headless Chromium`（本机无 Blender）。

---

## 6. 审片与复现入口（区分独立审片 vs 恢复上游复现）

### 6.1 独立干净目录审片（无需恢复任何上游工作树）
- **交互 9 态离线审片台**：`exp_visual_states_s1/index.html`（内置 3×3 矩阵、合法拆除 `S2→S1→S0`、W5/扬尘/降雨/近岸暖反实时滑块、双故障机检拦截、只读快照压测器与成本账本；直接本地 HTTP 静态起服或双击对照板查看）：
  ```bash
  python3 -m http.server 8765 --directory exp_visual_states_s1
  ```
- **四张高清离线对照板**：
  - `exp_visual_states_s1/shots/board0_s1_foundry_construction_and_masks.png`
  - `exp_visual_states_s1/shots/board1_s1_3x3_matrix_and_rollback.png`
  - `exp_visual_states_s1/shots/board2_s1_stage_weathering_water_sync.png`
  - `exp_visual_states_s1/shots/board3_s1_resolver_and_catchable_faults.png`
- **独立目录浏览器 QA 复验**：
  ```bash
  python3 -B exp_visual_states_s1/tools/run_s1_browser_qa.py --s1-dir exp_visual_states_s1
  ```

### 6.2 恢复上游只读工作树后全链路离线复现
```bash
# 1. 只读恢复上游锁定提交（不合并、不修改历史目录）
git worktree add --detach ../starfire_ro_foundry 0c307a743ea1f672ce8543a44f3c9740e5f10c5a
git worktree add --detach ../starfire_ro_vsd     d350222a176836585f67b86a150e873ce919b9ac

# 2. 依次复现步骤 1–3、干净目录 QA 与交接打包
python3 -B exp_visual_states_s1/tools/step1_build_foundry_s1_layer.py
python3 -B exp_visual_states_s1/tools/step2_verify_9matrix_and_w5_sync.py
python3 -B exp_visual_states_s1/tools/step3_verify_resolver_and_faults.py
python3 -B exp_visual_states_s1/tools/run_s1_browser_qa.py
python3 -B exp_visual_states_s1/tools/package_s1_handoff_and_zip.py

# 3. 核对整目录校验和
(cd exp_visual_states_s1 && sha256sum -c SHA256SUMS)
```
