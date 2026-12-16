# 星火 02 · T2 施工生长动效与青铜→铁器时代局部升级实验报告（REPORT）

- **实验目录**：`exp_era_t2_growth/`
- **交接目录**：`exp_era_t2_growth/exchange/era_t2_growth_v1/`
- **目标独立分支**：`exp/era-t2-growth`（父提交 `2956858e84e654143df093613df5bf7ad81abd9c`，来自 `exp/visual-states-s1`）
- **固定只读上游输入**：
  - S1 分阶段建造交接包：`2956858e84e654143df093613df5bf7ad81abd9c`（`exp_visual_states_s1/exchange/visual_states_s1_v1/` 与父分支内 `exp_weathering_w5/exchange/weathering_w5_v1/`）
  - 35mm 青铜铸坊与深度掩码上游：`0c307a743ea1f672ce8543a44f3c9740e5f10c5a`（`exp_d_35mm_foundry/`）

---

## 1. 正常画幅（720p / 1080p）核心结论、方案取舍与剩余风险

### 1.1 核心结论
- **实验一（T2 程序化施工生长 `S0 → S1 → S2`）全面胜出并达标（建议冻结）**：
  - 仅用 **1 张紧凑 L8 生长顺序图 `foundry_growth_order_l8.png`（`12,312 B` / `12.02 KiB`，0 张额外辅助图，0 帧手绘序列）** 在静态三态间程序化驱动每段 `36` 帧 / `1.50 s @ 24 fps` 的结构化生长：
    - `S0 → S1` 自下而上铺设地基石料 → 竖立原木脚手架 → 砌筑半高炉基并附前沿石灰扬尘，**全程 `0 px` 炉火与 `0 LSB` 黑烟**；
    - `S1 → S2` 炉身自下而上合拢（炉口保持冷暗）→ 外围脚手架自上而下拆除 → 屋顶封顶 → **严格在 `progress >= 0.95` 才点燃 `43 px` 炉火并渐入 W5 下风向黑烟与 `ID 2` 近岸暖反光**；
  - 同速公平对照证明：`A 档`（朴素全局 Alpha 淡入）在中途产生半透明屋顶/脚手架重影，并在 `p < 0.95` 提前泄露高达 **`37 px`** 炉火；`B 档`（T2 结构生长）在 `p < 0.95` 严格保持 **`0 px`** 炉火与 **`0 LSB`** 水面扰动，且全部 36 帧静态外部刚性 **`0 LSB`**、起止端帧相对 S1 定稿 **`0 LSB`**、逆向拆除 `S2 → S1 → S0` 零残留回归 `S0`（`SHA16 = 8e6dcf7b599fcc00`）。
- **实验二（青铜 → 铁器时代左岸局部升级 `Era_Bronze → Era_Iron`）达标且严守零剧透**：
  - 在严守 `foundry_union_mask \ foundry_fg_protected_mask`（`34,806 px`）、保持河道/山势/石桥/火盆 #12/#13/太阳方向与 Style E 厚涂油画画风完全锁死（外部 **`0 LSB`**）的前提下，制作 **铁器炼铁高炉与鼓风风箱工坊 `S2_iron` 局部切片**（青灰耐火石高炉 + 铆接铁箍 + 双腔风箱 + 深色石板铁匠房 + 铁锭堆，增量共 **`119,572 B` / `116.77 KiB`**，单次生图 `16.0 s`、`0` 返工）；
  - 正常 720p 画幅下形成一眼可辨的材质与时代跃迁：工业区均值色温 `(R - B)` 从青铜 **`+65.30`** 显著转冷至铁器 **`+47.09`**（`Δ = -18.21`），像素欧氏色差 **`40.45`**；同时打通 `36` 帧 `S2_bronze → S2_iron` T2 改建过渡（熄炉搭架 → 青灰铁炉拔高 → 撤架 → `p >= 0.95` 熔铁点炉 `110 px`，中途 `0 px` 火芯）及 `Iron → Bronze → S1 → S0` 全程 **`0 LSB`** 时代回退。
- **统一只读解析器与双故障门禁全过**：`t2_era_resolver.js` 在 Node.js 下通过全部 **61 份真实 `d1_samples.json`** + **14 项跨时代/陌生压测**（`0` 异常、`0` 变异、`simDispatchCount = 0`、`academy` 借用奇观 `0` 次），严格保证 **`era = "iron"` 但 `foundryStage = "S0"` 时停在空底裸坡（`0 LSB`）**，未知时代（`"era_quantum_99"`、`99`）、空对象/`null`、`C01_locked`、`H01` 全安全回退 `S0`；两例可机检反例（`era_iron_unbuilt_spoiler`、`t2_premature_fire_during_build`）稳定触发 `FAIL_CAUGHT`。
- **整座首都青铜→铁器演进包体规划结论**：每座首都按局部切片模式仅需替换 **`4` 个高占屏核心区（`industry`、`river`、`center`、`wonder`）**，次要远景区（`quarry`、`farm`）保持共享或 `0 B` 色阶调制；整城总增量估算 **`408–531 KiB`（`0.40–0.52 MiB`，纯图像 `0.38–0.50 MiB`）**，**严格控制在 `0.60 MiB` 以内**（较单张全幅重绘底图 `1.58 MiB` 省 `65%+` 且彻底消除未建区剧透风险）。

### 1.2 保留与放弃的方案
- **保留方案**：
  1. **单张 `foundry_growth_order_l8.png`（`12.02 KiB`）复用编码**：将 `14..238` 编码自下而上建筑层理顺序、`246..255` 编码炉口点火保护门，外围待拆脚手架由 `S0/S1/S2` 差值在线派生，实现 `0` 张额外辅助 PNG 驱动全部正向/改建/逆向动画；
  2. **火盆 #12/#13 真实火焰核心精确隔离**：仅将真实亮焰核心像素（而非 `brazier12_flame_zone_mask` 宽边界框内的旧青铜背景砖）从原图锁回，彻底消除青铜砖晕染铁器高炉 #3 的残影；
  3. **铁器风化沿用 W5 L3 远距 `B=0` 规范**：`foundry_s2_iron_weathering_rgba.png` (`20,846 B`) + `foundry_s2_iron_thermal_l8.png` (`5,328 B`) 严格保持 `B_max = 0`，将字节花在高占屏煤烟与热源速干上；
  4. **无字 720p24 对照视频 + 干净目录离线交互台双轨审片**：既提供零文字干扰的 24fps MP4 盲看对比，也提供逐帧拖动与实时 A/B 分屏核验台。
- **放弃方案**：
  1. **放弃朴素全局 Alpha 淡入（`A 档`）**：半透明浮空重影廉价且在 `S1→S2` 中途提前泄露 `37 px` 炉火与黑烟；
  2. **放弃 72 帧离线 AI 序列重绘或整帧视频驱动**：单段 10.5 s 720p24 视频即 `1.26 MiB`，不可交互打断、无法与多区状态组合；
  3. **放弃进入铁器时代时整幅重绘首都底图**：单张整图 `1.58 MiB` 且会强制覆盖未建工业区，违背 v4 第十章“建筑出现取决于真实建造状态”的铁律。

### 1.3 剩余风险
1. **CPU 2D Canvas 审片实现 vs 实机 WebGL2 着色器迁移**：离线交互审片台使用 JS 2D Canvas 逐像素演示 Linear Rec.709 生长与风化（实测单帧交互流畅），接游戏主循环时须迁移至 GPU Fragment Shader，本轮未在实机 GPU 测多区并发 FPS；
2. **`river` / `center` / `wonder_iron` 三区的铁器切片尚未实画**：整城 `0.40–0.52 MiB` 预算基于本轮 `industry` 实测（`128.79 KiB`）与 S1 山顶实测（`39.19 KiB`）外推估算；
3. **仅完成机械门禁与主对话原片目检，未开展外部真实玩家盲测**。

---

## 2. 实测记录（Measured）

### 2.1 实验一：T2 程序化施工生长与 A/B 对照实测（`data/t2_growth_audit.json`）

| 核验项 | `S0 → S1` (`36` 帧 / `1.50 s`) | `S1 → S2` (`36` 帧 / `1.50 s`) | 逆向拆除 `S2 → S1 → S0` (`72` 帧) |
| --- | --- | --- | --- |
| 唯一驱动图 | `foundry_growth_order_l8.png` = **`12,312 B` (`12.02 KiB`)**，`0` 张额外辅助 PNG | 同左复用 | 同左复用 |
| 起点 / 终点相对 S1 定稿差异 | `0 LSB` / `0 LSB` | `0 LSB` / 静态 `0 LSB` / 运营 `0 LSB` | 落 `S1`: `0 LSB`；落 `S0`: `0 LSB` (`SHA16=8e6dcf7b599fcc00`) |
| 非目标外部刚性（桥/水/采石场外/天/山顶） | 全 36 帧 **`0 LSB`** | 全 36 帧静态 **`0 LSB`**；`p<0.95` 水面 **`0 LSB`** | 全程 **`0 LSB`** |
| `p < 0.95` 炉火芯（B 档 T2 vs A 档 Alpha） | B 档 **`0 px`** | B 档 **`0 px`** vs **A 档提前泄露 `37 px`** | 拆除中 **`0 px`**（即时熄火） |
| 完工 `p = 1.00` 炉火芯 | `0 px` | **`43 px`**（精确对齐 S1/W5） | `0 px` |
| `p = 45%` A vs B 掩码内均绝对差 | `14.95 / 255` | `16.78 / 255` | — |

- **无字 720p24 对照视频**：`videos/t2_ab_textfree_720p24.mp4`（`1280×720`, `24 fps`, `h264 yuv420p`, `252` 帧 / `10.50 s`, `1,322,836 B` / `1.26 MiB`，左=`A` 档、右=`B` 档，100% 无文字）。

### 2.2 实验二：青铜 → 铁器局部切片、改建过渡与时代回退实测（`data/t2_iron_era_audit.json`）
- **铁器 `S2_iron` 边界与内容门禁**：掩码外像素差异 **`0 LSB`**；边界环 `RMSE = 15.075`；`ID 6` 拾取像素 **`30,514 px`**；熔铁炉口与出铁槽火芯 **`110 px`**；铁器风化 `B_max = 0`（可写 `24,283 px`，严保炉火与火盆）。
- **720p 材质跃迁实测（`ID 6` 区域内）**：色温 `(R - B)` 青铜 `+65.30` → 铁器 `+47.09`（`Δ = -18.21`）；均亮 `107.49 → 94.41`；均值 RGB 欧氏色差 **`40.45`**。
- **36 帧 `S2_bronze → S2_iron` T2 改建过渡**：起点 vs 青铜 `S2` **`0 LSB`**；终点 vs 铁器 `S2` 静态/运营均 **`0 LSB`**；静态外部 **`0 LSB`**；改建中途（`0 < p < 0.95`）炉火芯 **`0 px`**。
- **时代回退红线（`Iron S2 → Bronze S2 → S1 → S0`）**：每级落地均 **`0 LSB`**，`S0` 哈希精确回到 `8e6dcf7b599fcc00`。
- **无字 720p24 跨时代演进视频**：`videos/t2_bronze_to_iron_textfree_720p24.mp4`（`1280×720`, `24 fps`, `h264 yuv420p`, `252` 帧 / `10.50 s`, `1,010,587 B` / `0.96 MiB`，全幅首都演进 + 1:1 焦距青铜→铁器改建双段，100% 无文字）。

### 2.3 只读时代解析器、双故障拦截与干净目录浏览器 QA
- **Node.js `t2_era_resolver.js` 回归（`data/t2_resolver_and_faults_audit.json`）**：
  - 61 份真实 `d1_samples.json`：`exceptions = 0`、`mutationCount = 0`、`simDispatchTotal = 0`、`academyBorrowedWonderCount = 0`（并自动命中 1 份真实铁器未建工业区样本，正确锁死 `RESOLVED_IRON_ERA_UNBUILT_LOCKED_S0`）；
  - 14 项跨时代与陌生压测（`era="iron"+S0`、`era="iron"+S1/S2`、`era="era_quantum_99"`、`era=99`、`{}`、`null`、`S9_ORBITAL`、`Snap3.0.0 era:3+industry:0`、`Snap3.0.0 era:3+blast_furnace`、`C01_locked`、`H01`、`T2 p=0.50`）：**`14/14` 全通过**。
- **两例可机检拦截故障反例**：
  - ① `era_iron_unbuilt_spoiler`：`era=iron, S0` 误显示铁器高炉，泄露 `30,514 px` 拾取区、`34,783 px` 画面（max `223 LSB`）与 `110 px` 火芯 → **`FAIL_CAUGHT`**；
  - ② `t2_premature_fire_during_build`：T2 `S1→S2` 中途 `p=0.50` 提前冒出 `43 px` 炉火与 W5 黑烟（异常改写 `22,451 px`, max `221 LSB`） → **`FAIL_CAUGHT`**。
- **独立干净目录 Headless Chromium QA（`data/t2_browser_qa.json`）**：
  - 隔离 `/tmp` 干净目录测试（无上级仓、`0` 外部请求）：`1280×720`（`kpiBottom=699 <= 720`, `ctrlBottom=468 <= 720`）与 `1920×1080` 首屏零裁切，两段 720p24 MP4 均加载成功（`1280×720, 10.5 s, err=0`），逆拆落地 Canvas 哈希与直切 `S0` 逐字节一致（`b195ff8b79cdc538`），**`12/12` 全通过**，`console_errors = 0`、`page_errors = 0`、`http_errors = 0`。

---

## 3. 跨时代局部升级成本账本（摘要，详见 `exchange/era_t2_growth_v1/ERA_UPGRADE_COST_GUIDE.md`）

| 资产口径 | 实测字节 | 二进制 KiB / MiB | 生图 / 返工 |
| --- | --- | --- | --- |
| 同区新增 `S1` 在建态（S1 实测基准，4 PNG） | `113,837 B` | `111.17 KiB` | 1 次 (`18.0 s`) / `0` 返工 |
| **本轮新增 T2 生长顺序图（单张 `foundry_growth_order_l8.png`）** | **`12,312 B`** | **`12.02 KiB`** | **`0` 次生图 / `0` 返工** |
| **本轮新增 `Era_Iron S2` 局部切片（主图 `91,960 B` + picking `1,438 B` + 风化 `20,846 B` + 热源 `5,328 B`）** | **`119,572 B`** | **`116.77 KiB`** | **1 次 (`16.0 s`) / `0` 返工** |
| **本轮纯图像新增运行包合计（T2 + 铁器 `S2`，5 PNG）** | **`131,884 B`** | **`128.79 KiB`** | 1 次 / `0` 返工 |
| 加上共享状态表 `t2_era_state.json` (`2,598 B`) + `t2_era_resolver.js` (`18,168 B`) | `152,650 B` | `149.07 KiB` | 跨全城共享一次 |
| 整座首都青铜→铁器演进估算（替换 `4` 核心区 `industry/river/center/wonder`） | 估算 `408–531 KiB`（纯图像 `388–511 KiB`） | **估算 `0.40–0.52 MiB`（严控 `< 0.60 MiB`）** | 估算 4 次生图 / 0–2 返工 / 3.5–6.0 人时 |

---

## 4. 估算（Estimated）、主观判断（Subjective）与未测项（Untested）

- **估算（Estimated）**：`river`（`105–150 KiB`）、`center`（`93–132 KiB`）、`wonder_iron`（`61–100 KiB`）单区切片+T2 体积与整城 `408–531 KiB`（`0.40–0.52 MiB`）总增量、单区制作 `~0.25–1.5` 人时及整城 `3.5–6.0` 人时；迁移至 WebGL2 Fragment Shader 的 GPU 开销极低但待实测。
- **主观判断（Subjective）**：主对话对 `Board 0`–`Board 2`、两段 720p24 视频抽帧及 720p 审片台目检确认：`B 档` 砖石层理自下而上生长 + 轮廓扬尘 + 拆架后 `p>=0.95` 点炉明显优于 `A 档` 幽灵淡入；铁器青灰耐火石、铁箍与鼓风风箱在正常 720p 远景下与青铜红陶窑时代跨度清晰，火盆 #12/#13 与桥身衔接无破绽。
- **未测项（Untested）**：
  1. 未开展外部真实玩家或美术团队的独立盲测打分；
  2. 未在真实独显/核显上测试游戏主循环 WebGL2/GPU 多区并发实时帧率（FPS）；
  3. 本机 VM 未安装 Blender，未重新执行 3D 几何离线烘焙（沿用上游冻结深度与掩码 `0c307a74`）；
  4. 未接入游戏模拟核或真机存档回放循环；
  5. 除左岸 `industry` 外，首都其余三核心区（`river` / `center` / `wonder_iron`）尚未实画铁器切片。

---

## 5. 耗时、人工干预、返工记录与环境

- **实测耗时**：
  - Style E 铁器高炉 `S2_iron` 局部生图（`generate_image`）：**`16.0 s`**（`1` 次调用）；
  - 自动化脚本（生长场 + 252 帧 A/B 视频 + 铁器切片 + 252 帧跨时代视频 + 61+14 回归与双故障 + 干净目录 Playwright QA）总计：**`113.97 s`**（`step1: 42,342.80 ms` + `step2: 31,061.62 ms` + `step3: 1,087.13 ms` + `browser_qa: 39,481.05 ms`）；
  - 自动计算与生图等待总计 **`129.97 s`**。
- **人工干预**：**`0` 次**。
- **返工记录**：
  - 美术生图返工：**`0` 次**（首图 `(dx, dy) = (0, 0)` 像素级对齐，一次性通过视角、材质与掩码检验）；
  - 工程脚本自检修正（`4` 项，均已闭环）：① 收敛至严格单张 `foundry_growth_order_l8.png` 驱动并修正 Python 3.12 `ffmpeg` stdin 回收；② 在 `step2` 将火盆 #12/#13 保护收敛至真实亮焰核心像素，彻底消除宽边界框在铁器高炉 #3 上留下的青铜背景残晕；③ 收紧 `t2_era_resolver.js` Mode A 入口条件使畸形 `H01 ({era:2})` 准确落入 `FALLBACK_S0_UNKNOWN_SCHEMA_VERSION`；④ 修正 `t2_app.js` 局部变量遮蔽并将成本表改为动态读取实测 JSON。
- **运行环境**：`Linux-6.18.65-x86_64-with-glibc2.39`（Ubuntu 24.04），`Python 3.12.16`、`NumPy 2.5.5`、`Pillow 13.0.0`、`Node.js v22.23.5`、`FFmpeg 6.1.1`、`Playwright Headless Chromium`（本机无 Blender）。

---

## 6. 审片与复现入口（区分独立审片 vs 恢复上游复现）

### 6.1 独立干净目录审片（无需恢复任何上游工作树）
- **交互审片台**：`exp_era_t2_growth/index.html`（静态 HTTP 起服 `python3 -m http.server 8766 --directory exp_era_t2_growth`）
- **两段无字 720p24 MP4 对照视频**：
  - `exp_era_t2_growth/videos/t2_ab_textfree_720p24.mp4`
  - `exp_era_t2_growth/videos/t2_bronze_to_iron_textfree_720p24.mp4`
- **三张高清离线审片板**：
  - `exp_era_t2_growth/shots/board0_t2_ab_growth_keyframes.png`
  - `exp_era_t2_growth/shots/board1_era_bronze_vs_iron_and_retrofit.png`
  - `exp_era_t2_growth/shots/board2_era_matrix_and_catchable_faults.png`
- **独立干净目录 QA 复验**：
  ```bash
  python3 -B exp_era_t2_growth/tools/run_t2_browser_qa.py --t2-dir exp_era_t2_growth
  ```

### 6.2 恢复上游只读工作树后全链路离线复现
```bash
# 1. 只读恢复上游锁定提交（S1 已在当前分支父提交中）
git worktree add --detach ../starfire_ro_foundry 0c307a743ea1f672ce8543a44f3c9740e5f10c5a

# 2. 依次复现步骤 1–3、干净目录 QA 与交接打包
python3 -B exp_era_t2_growth/tools/step1_build_t2_growth_and_videos.py
python3 -B exp_era_t2_growth/tools/step2_build_iron_era_and_retrofit.py
python3 -B exp_era_t2_growth/tools/step3_verify_era_resolver_and_faults.py
python3 -B exp_era_t2_growth/tools/run_t2_browser_qa.py
python3 -B exp_era_t2_growth/tools/package_t2_handoff_and_zip.py

# 3. 核对整目录校验和
(cd exp_era_t2_growth && sha256sum -c SHA256SUMS)
```
