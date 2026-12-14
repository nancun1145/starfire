# 《星火》04 H2B 单件图生三维与保形换材质 — 第二阶段正式验装对照报告

> [!IMPORTANT]
> - **当前阶段结论**：第二阶段正式验装与 **P / R（`R_manual` + `R_transfer`）/ G（`G_raw` 诊断 + `G_cleaned` 重拓扑修复）** 全组对照已完成，正式冻结包位于 `exchange/candidates_v1/`（`freeze.json` SHA-256 = `71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e`，共 38 项文件，排除清单自身）。
> - **第一阶段预演完整保留**：`preflight/`（`freeze_preflight.json` SHA-256 = `6c55f26be7dfca1e2c4a83a414bf850e034629dafa405a07a3fffe13dd429ea0`）与 `manual/send/cowl_white.png` 保持原状未重做、未覆写，与正式候选严格区分。
> - **核心工程建议（供 06 整站装回决策）**：**主装优先选 `R_manual`（592 面、100% 沿用 03 `P` 几何/UV/矩阵、零许可风险、零渲染开销）或 `P`（03 基准）**；若用户后续确认混元产出可分发许可，**`R_transfer`（592 面、外包笼射线烘焙自真实混元 `G_raw`）以 1/14.3 的面数实现了约 90% 的混元表面细节升级**，综合性价比远高于完整重拓扑的 **`G_cleaned`（8,448 面，修模成本已接近手工重拓扑重建，判限用）**。
> - **Git 与分发安全**：仅在独立工作副本 `/home/antigravity/starfire_h2b` 的 `exp_orbit_h2b/` 内变更（父提交 `exp/orbit-h2b @ 318393ae9d7348359e9940a7f781ff71a60ad069`）；已按本轮用户明确授权快进推送至独立分支 `exp/orbit-h2b`（禁止强推），同步提供可下载 ZIP（均严格排除许可未知的只读原件 `manual/return/cowl_hunyuan.glb`）。

---

## 1. 画面一览与总裁决表（先看结果与决策）

### 1.1 正式对照展板（统一机位、统一双光照、正常屏距 / 近看 / 白模 / 剖切 / 失败拦截）

| 展板 | 冻结目录相对路径 | 核心对照内容 |
|---|---|---|
| **展板 1：P 真实 PBR 探针与飞船入舱** | `exchange/candidates_v1/renders/board_01_P_pbr_probes_and_entry.png` | 实测 03 正式 `cowl.glb`（592 面、`T(0,0,126)`）的 UV0 棋盘、M/R 线性对调、法线开关、H1 旧读法分离及 `t=8.4 s` 轴向剖切 |
| **展板 2：P / R_manual / R_transfer / G_cleaned 英雄近景与特写** | `exchange/candidates_v1/renders/board_02_PRG_hero_and_closeup.png` | 4×3 矩阵：右舷默认光（`sun_default`）、左舷反向压力光（`sun_relight_stress`）与贴近特写（`closeup_lit`），统一 03 固定核心与 `t=7.5 s` 飞船 |
| **展板 3：03 整站 A/B 双机位 × 默认/反向光 4×4 全矩阵** | `exchange/candidates_v1/renders/board_03_PRG_full_station_AB_relight.png` | 只读加载 03 `station_v1` 整站（`t=3.5 s` 正常屏距），Camera A 与 Camera B（`-20°`）在默认光与反向压力光下的完整对照，侧面货舱保持原状 |
| **展板 4：G 修前 (`G_raw`) vs 修后 (`G_cleaned`) 与中性白模隔离** | `exchange/candidates_v1/renders/board_04_G_before_after_and_clay.png` | 展示 396,796 面原件 vs 8,448 面亏格 1 重拓扑修复后的 PBR、洁净圆柱 UV0 棋盘，以及剥离贴图后的 `P / G_raw / G_cleaned` 中性白模外形对照 |
| **展板 5：轴向剖切、内衬净空、`z=126` 接缝与深进舱** | `exchange/candidates_v1/renders/board_05_cutaway_seam_and_shuttle.png` | 直观对比 `G_raw` 前口唇缘穿入 15.95 m 固定内衬 vs `G_cleaned` 16.20 m 洁净通孔、`t=9.1 s`（船头 `z=118 m`）不透明深进舱、及 `z=126 m` 接缝与未动侧货舱 |
| **展板 6：保留与新增失败反例 4/4 拦截证明** | `exchange/candidates_v1/renders/board_06_formal_failure_catches.png` | 实证捕获：① 未变换局部 `P` 空集合（绝不误报 `1e9`）、② **新增 15.8 m 侵占内衬反例**（通道畅通且顶点半径 `17.10 m > 16.0 m` 仍被精准拒绝）、③ 封口反例、④ UV 错读坍缩 |

![展板 1：组别 P 真实 PBR 探针与飞船入舱](exchange/candidates_v1/renders/board_01_P_pbr_probes_and_entry.png)

![展板 2：P vs R_manual vs R_transfer vs G_cleaned 英雄视图与近看特写](exchange/candidates_v1/renders/board_02_PRG_hero_and_closeup.png)

![展板 3：03 正式整站 Camera A/B × 默认/反向压力光 4×4 正常屏距对照](exchange/candidates_v1/renders/board_03_PRG_full_station_AB_relight.png)

![展板 4：组别 G 修前 vs 修后与中性白模外形剥离](exchange/candidates_v1/renders/board_04_G_before_after_and_clay.png)

![展板 5：轴向剖切、内衬净空、z=126 接缝与 t=9.1s 飞船深进舱](exchange/candidates_v1/renders/board_05_cutaway_seam_and_shuttle.png)

![展板 6：保留与新增失败反例（含未变换空集合与 15.8m 内衬侵占）](exchange/candidates_v1/renders/board_06_formal_failure_catches.png)

*(另有 4 张 1920×1080 整站 Camera A 反向压力光静帧存放在 `exchange/candidates_v1/renders/formal_1080p_camA_relight_{P,R_manual,R_transfer,G_cleaned}.png`。)*

---

### 1.2 裁决与状态总表（严格区分：通过 / 限用 / 失败 / 未测）

| 组别 / 对象 | 阶段属性 | 判定 | 面数 | 体积 | 真实面到轴半径 | 飞船净空（精确 9.9415 m / 保守 10.52 m） | 双门禁（`inspect_and_fit` / 03 `verify`） | 能否用于 06 整站 / 许可说明 |
|---|---|---|---:|---:|---:|---:|---|---|
| **P** (`P_cowl_v1.glb`) | **正式** | **通过** | 592 | 1.90 MiB | **16.2000 m** (顶点 17.0452 m) | **+6.2585 m** / +5.6800 m | **PASS / PASS** | **可直接装回 06（基准）**；项目自有可分发 |
| **R_manual** (`R_manual.glb`) | **正式** | **通过** | 592 | 2.77 MiB | **16.2000 m** (与 P 100% 同哈希) | **+6.2585 m** / +5.6800 m | **PASS / PASS** | **推荐 06 优先装回**；100% 自研可分发，非专用 AI 重贴图服务 |
| **R_transfer** (`R_transfer.glb`) | **正式** | **通过（许可待确认）** | 592 | 2.33 MiB | **16.2000 m** (与 P 100% 同哈希) | **+6.2585 m** / +5.6800 m | **PASS / PASS** | **技术完全合格**；系真实混元 `G_raw` 经外包笼射线烘焙至 P 原 UV0，公开发布前需确认混元许可 |
| **G_cleaned** (`G_cleaned.glb`) | **正式** | **限用** | 8,448 | 2.46 MiB | **16.2000 m** (亏格 1 单组件流形) | **+6.2585 m** / +5.6800 m | **PASS / PASS** | **有条件限用（不推荐主装）**：虽双门禁全通过，但 14.3× 面数、修模成本已接近重拓扑重建，且源混元许可未知 |
| **G_raw** (`manual/return/cowl_hunyuan.glb`) | **失败组（仅本地只读）** | **失败** | 396,796 | 22.21 MiB | **15.0944 m** (**侵占内衬 0.8556 m!**) | +5.1529 m / +4.5744 m | **FAIL / N/A** | **严禁直用与分发**：29 组件、亏格~5,340 内腔多孔、6,298 非流形边、5.31° 质心偏斜、软渲慢 2.88× |
| **G 直接 QEM 减面试探** | **失败组** | **失败** | 67,296 | 13.46 MiB | — | — | **FAIL / FAIL** | 淘汰记录：因内部亏格~5,340 蜂窝空腔阻断保拓扑塌缩，停滞于 67k 面并残余 996 非流形边与 9.53° 倾斜 |
| **FAIL 1：未变换局部 P** | **失败组** | **失败 / 空集合未测** | 592 | 1.90 MiB | **`null`**（绝不报 `1e9`） | `null` | **FAIL (UNTESTED_EMPTY_BAND)** | 保留旧脚本口径反例：未施 `T(0,0,126)` 时 `band_tri_count=0`，`z` 差 `126.0 m` |
| **FAIL 2：15.8 m 侵占内衬** | **失败组（新增）** | **失败（已双拦截）** | 64 | 5.6 KiB | **15.8000 m** (顶点 **17.1018 m**!) | +5.8585 m / +5.2800 m | **FAIL / FAIL (exit 1)** | 证明仅测顶点半径或通道畅通会误放，真实面到轴检测精准拦截 `0.15 m` 侵占 |
| **第一阶段预演 (`preflight/`)** | **预演保留** | **已保留（非正式）** | 128 | 26.8 KiB | 14.6500 m (旧代理口径) | +4.7085 m | 预演通过 | 仅供工具链自检与历史留痕，**绝不可用于 06 整站** |
| **真机 GPU / 真人审片 / 专用 AI 重贴图 / 混元账单** | **未测组** | **未测** | — | — | — | — | — | 见第 5 节未测清单，绝不编造 |

---

## 2. 上游输入核对与预演脚本修正

### 2.1 只读上游 03 (`cowl_v1`) 与只读本地混元原件 (`G_raw`) 验签

1. **上游 03 独立只读副本**（`/home/antigravity/nancun1145/starfire`，分支 `exp/orbit-h2a`，提交 `443d8d039347bc47b483b5efac0e88765240a850`）：
   - `exp_orbit_h2a/exchange/cowl_v1/freeze.json` SHA-256 = `6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397`（**精确匹配**）；清单内 **10/10 项文件** 逐字节 SHA-256 全部通过校验。
   - `cowl.glb` SHA-256 = `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`（`1,997,160 B`，`592` 面）。
   - `verify_cowl_fit.py --self-test` 返回码 `0`（`self_test_passed: true`）。
2. **真实混元 3D 原件（只读本地保留，严禁分发）**：
   - 来源：用户上传至 Google Drive 的 `20261214114255_eb9cb08e.glb`（File ID `1Zv_ix2ieMQcmO_f4OFp4o0tcobxVQzqp`），下载并只读落盘（`chmod 444`）于 `exp_orbit_h2b/manual/return/cowl_hunyuan.glb`（由 `manual/return/.gitignore` 强制屏蔽 `*.glb` 与 `*.zip`）。
   - 大小 `23,291,016 B`，SHA-256 = `edb69d377993e9ca45a3551787bee782679c937d8f1cd0482a701c7be90f5228`。

### 2.2 `tools/inspect_and_fit.py` 修正与 `fit.json` 差异登记

已彻底清除旧工作机硬编码路径（`/home/antigravity/work_orbit_h2b`），改为相对路径 + CLI 参数（`--h1-dir`、`--h2a-cowl-dir`、`--fit-json`、`--out-json`、`--run-03-self-test`），并将核心算法向量化（396k 面完整扫描仅需 `~9.5 s`）：

1. **单次变换契约**：严格读取 `fit.json -> transform.local_to_station_row_major`（本版 `T(0, 0, +126.0 m)`），在 glTF 节点变换后仅施加**一次**将局部件（`z ∈ [0, 32] m`）映至站体坐标（`z ∈ [126, 158] m`），不改动原件二进制；已有站体坐标预演件保持单位矩阵原位。
2. **空集合 Bug 修复并保留反例**：当直接以单位阵读取局部 `P` 时，轴向带 `[126, 158] m` 内命中三角面数 `band_tri_count = 0`，新版严格输出 `exact_min_face_to_axis_m = null`、`min_vertex_radius_m = null`、状态 `UNTESTED_EMPTY_BAND` 与 `NO_TRIANGLES_IN_AXIAL_BAND`，彻底根除旧版将哨兵值 `1e9` 误当半径的缺陷。
3. **三层半径口径严格区分与新增 15.8 m 反例**：
   - 内部通道半径 `14.50 m` ≠ 固定内衬外平面半径 `15.95 m` ≠ 可换外甲内面硬下限 `16.00 m`（03 `P` 设计值 `16.20 m`）。
   - 新增 `formal/counterexamples/err_encroach_liner_15_8m.glb`（已冻结入 `candidates_v1/counterexamples/`）：64 面、通道全开（`0` 封口命中）、飞船净空 `+5.8585 m > 4.50 m`、**顶点最小半径 `17.1018 m > 16.00 m`**，但因八边形弦高塌陷导致**真实面到轴最小距离 = `15.8000 m < 16.00 m`**（侵占固定内衬 `0.1500 m`）。实测被 `inspect_and_fit.py` 与上游 03 `verify_cowl_fit.py`（返回码 `1`）**双重精准拦截**。
4. **`fit.json` 飞船扫掠半径文字偏差登记**：
   - 按 H1/03 精确 Fritsch-Carlson PCHIP 轨迹（与 `station_math.js` 一致）实测货运飞船在通道内的最大扫掠外包络半径为 **`9.9415 m`**（相对 `16.20 m` 外甲净空 **`6.2585 m`**）；
   - `fit.json -> tolerances.derivation` 说明文字引用的保守估计为 **`10.52 m`**（对应净空 **`5.6800 m`**，较实测多出 `+0.5785 m` 裕量）。本报告及全部审计 JSON 均并列标明两种口径，不混淆。

---

## 3. 正式三组实测深度剖析（P vs R vs G）

### 3.1 组别 P（03 参数化原件，592 面）
- **装配与几何**：经 `T(0,0,126)` 验装得 `592` 面、`exact_min_face_to_axis = 16.2000 m`、`min_vertex_r = 17.0452 m`、轴向/同轴/倾斜误差均为 `0.000`、`0` 非流形边、有向体积 `+15,916.49 m³`，与提问方独立环境复验完全一致。
- **真实 PBR 探针（展板 1，`formal_qa_report.json`）**：4/4 探针全部通过——UV0 棋盘 MAD=`79.405`（`79.67%` 像素变）、M/R 线性对调 MAD=`34.610`（`max=103`，`94.03%` 像素变，骨白陶瓷立即变为冷调金属反光）、法线开关 `max=21`（受限于 03 原法线纹理本身较柔和但仍有效）、相对 H1 旧顶点色读法 MAD=`132.693`。
- **画面观感**：正常屏距与 03 固定中轴港、旋转环风格 100% 浑然一体，无任何接缝色差；缺点是近看（展板 2 第 3 行）工业微结构细节偏素净，缺少概念图 `cowl_white.png` 的单侧赭金检修识别块与深压缝层次。

### 3.2 组别 R（严守 100% P 几何/UV/索引/矩阵锚点，明确拆分为 `R_manual` 与 `R_transfer`）
- **不可变几何锚点验证**：`P`、`R_manual`、`R_transfer` 的 4 项核心几何哈希 **100% 逐字节一致**：
  - `position_sha256` = `c5b5227e54d7037489bfc6c218c2beff32c01a2fdfd277af7cbdeb593ee94fcf`
  - `index_sha256` = `cda2eb643f4d7e76343990373b56ac7a6b439e6c0bb5adea703d79b9b832efbc`
  - `uv0_sha256` = `34e9c712e872846a82a14b551030c6652f40e8843260f718ddbfff3474fdcd0c`
  - `node_matrices_sha256` = `5998e9d1dd9bf48af6af87a1ef8c7783b818ac8329637ada08cc5fb329042376`
- **不混称声明**：本环境无免付费专用保形 AI 重贴图服务，因此严格拆列 **`R_manual`**（程序化/手绘 Style-E 贴图）与 **`R_transfer`**（从真实混元 `G_raw` 烘焙至 `P` 原 UV0），绝不混称专用重贴图服务。
- **`R_manual`（592 面，2.77 MiB，推荐 06 主装）**：
  - 忠实还原 `cowl_white.png` 的**单侧不对称上左赭金检修板**（展板 2 第 2 行清晰可见）、暖褐嵌缝、角铆钉与光滑石墨收口，且完全沿用 03 骨白陶瓷基调，整站融合度极高、零渲染负担、**100% 项目自有可分发**。
- **`R_transfer`（592 面，2.33 MiB，技术通过，待混元许可确认）**：
  - **关键排错与升级**：初版使用欧氏最近点烘焙时，因 `P` 与 `G_raw` 外形均值偏差 `1.76 m` 且 `G_raw` 双层壁内含亏格 `~5,340` 蜂窝空腔，最近点误穿入 `G_raw` 内部暗腔造成瓷面灰斑；随即升级 `tools/qem_and_bake.cpp` 加入**外包笼径向/轴向射线烘焙（`bake_cage`）**，从外部向轴心仅命中 `G_raw` 真实可见外皮，彻底消除灰斑并将烘焙时间由 `70.2 s` 降至 `~30 s`。
  - 成果见展板 2 第 3 列与展板 5 图 5：在 **仅 592 个三角面** 上干净呈现了混元的拉丝金属前缘倒角、螺钉凹槽与双侧赭金面板，同时保持 `P` 精确的 `z=126 m` 接缝与零性能损耗。

### 3.3 组别 G（真实混元 3D 回件：`G_raw` 取证 → 直接 QEM 失败 → `G_cleaned` 径向包覆重拓扑）

1. **`G_raw` 修前取证结论（`g_raw_audit.json`）**：
   - **做对的部分**：确实生成了真正贯通的八边形中空外甲（`axial_plug_hits = 0`），八边形相位 `22.5°` 与 `+Z` 前收口方向天然对齐 `fit.json`（仅需 `R = I` 等比缩放 `49.0445×` 即可将包围盒精确落入 `z∈[126,158] m`、`XY=45.72×45.61 m`）；自带 3 张 `2048×2048` PBR 贴图，外壁 8 象限白陶瓷亮度极差仅 `0.0044`（去光优秀）。
   - **真实缺陷（均已数据与剖切证实）**：
     1. **亏格 `~5,340` 内部双壁蜂窝空腔**：浮点焊接网格（`187,720` 顶点、`396,796` 面）欧拉示性数 $\chi \approx -10,678$，推算拓扑亏格 $g \approx 5,340$；1 mm 站体焊接下存在 `6,298` 条非流形边与 `339` 个退化狭长面。
     2. **29 个连通组件（28 组内部悬浮碎块）**：约 `3 万` 碎块顶点夹在双层壳内部。
     3. **前口内唇侵占固定内衬**：`exact_min_face_to_axis = 15.0944 m < 16.00 m`（`2,627` 顶点 / `0.566%` 越界，侵占 03 `15.95 m` 不可动内衬达 **`0.8556 m`**，展板 5 图 1 肉眼清晰可见穿模！）。
     4. **非均匀网格导致质心偏斜 & 赭金条双侧镜像**：密集碎面令未加权前后质心偏离 `1.51 / 2.03 m`（表观倾斜 `5.313°`），且混元把 `cowl_white.png` 的单侧赭金条自动镜像到了上下两侧对角面（`+45°` 与 `+135°`）。
     5. **碎片化自动 UV + 23.29 MB 体积 + 未知外部许可**：`20,167` 个退化 UV 面、软渲 720p 单帧高达 `1,105.7 ms`（较 `P` 慢 **2.88×**）。
2. **为何直接保拓扑 QEM 失败并转向径向包覆重拓扑**：
   - 保流形边塌缩数学上保持拓扑亏格不变，因此直接 QEM 面对 `g ≈ 5,340` 的内部孔洞在 **`67,296` 面（`14.11 MB`）即彻底停滞**，仍残留 `996` 非流形边、`255` 退化面、`1,372` 零面积 UV 面与 `9.527°` 倾斜，判定 **FAIL**。
   - 改用 `qem_and_bake.cpp` 径向射线外包覆重拓扑（`96×32` 网格实采 `G_raw` 真实外表面 `3,086/3,168` 命中，内壁接精确 `16.20 m` 八边形安装套筒，外加 1024px 高烘低 PBR），成功产出 **`G_cleaned.glb`**：`8,448` 面（减面 **97.87%**）、`2.58 MB`（减重 **88.90%**）、`1` 组件亏格 1 闭合流形、`0` 非流形边、`signed_volume = +23,789.23 m³`、`face_r = 16.2000 m`，**双门禁 100% 通过**。
   - **白模外形隔离与诚实成本评价（展板 4）**：剥离贴图后看中性白模，`G_cleaned` 与 `G_raw` 极其接近（`MAD = 3.322`），相对 `P` 保留了更柔和的机械倒角与饱满轮廓（`MAD = 8.026`）；但按要求必须如实指出：**整套“外表面重拓扑 + 重展洁净 UV + 高烘低烘焙”的工程投入已接近人工重拓扑重建**，且在正常屏距（展板 3）下外廓增益有限、原件许可仍未知，因此裁定为**限用**。

---

## 4. 视觉自评与真人审片区分

- **本轮工程自评（客观像素指标 + 逐板目视复查）**：
  - **正常屏距（展板 3 & 4 张 1080p 整站静帧）**：在 Camera A 与 Camera B（`-20°`）及默认/反向压力光切换下，4 组正式候选均能清晰呈现八边形停泊口体量、前口贯通与飞船对接关系，侧面货舱零误动；`R_manual` 与 `P` 的整站工业色调最统一，`R_transfer` 与 `G_cleaned` 的前缘浅灰金属倒角和双侧赭金块在反向压力光下辨识度略高，但与后方 03 深石墨环带存在轻微材质语汇差异。
  - **近看特写（展板 2 第 3 行）**：`R_transfer` 与 `G_cleaned` 在锁扣/螺栓微细节上显著丰富于 `P`；`R_manual` 则以极低成本提供了最契合概念图单侧赭金特征与 Style-E 笔触的洁净外观。
  - **剖切与穿模核查（展板 5）**：`P`、`R_manual`、`R_transfer`、`G_cleaned` 全部完整保留 03 不可动内衬（`15.95 m`）、4 条导轨、后隔板（`z=115 m`）与 `t=9.1 s` 飞船深进舱净空，无遮挡、无穿舱、无漏光。
- **真人审片反馈（未测 / 待补充）**：
  - `R_manual` vs `R_transfer` vs `G_cleaned` 的最终美术偏好、是否接受混元双侧镜像赭金板，以及混元原件许可合规确认：**均待用户真人审片后定夺**。

---

## 5. 运行环境、软渲性能与未测组清单

- **测试硬件与软件栈**：云端 Linux VM（`Linux-6.18.65-x86_64`，2-vCPU Intel Xeon @ 2.30 GHz，无物理 GPU）；Headless Chrome `159.0.8154.6`，WebGL 2.0，ANGLE Vulkan SwiftShader 软件光栅；同步口径采用 `1×1 gl.readPixels` 强制帧完成屏障，场景为完整 03 正式整站（母星 + `habitat_ring_formal` + `hub_fixed_body_formal` + `cargo_shuttle_formal` + 候选外甲，Camera A）。

| 场景与分辨率（SwiftShader 纯软件渲染） | 采样帧数 | P50 帧时 | P95 帧时 | Mean 帧时 | 折合 P50 FPS | 相对 P 变化 |
|---|---:|---:|---:|---:|---:|---:|
| **720p** (`1280×720`) 整站 + **P** (592 面) | 16 | **384.6 ms** | 388.7 ms | 384.44 ms | 2.60 FPS | 基准 |
| **720p** (`1280×720`) 整站 + **G_cleaned** (8,448 面) | 16 | **402.6 ms** | 414.8 ms | 404.26 ms | 2.48 FPS | +4.7% |
| **720p** (`1280×720`) 整站 + **G_raw** (396,796 面) | 6 | **1,105.7 ms** | 1,118.8 ms | 1,125.90 ms | 0.90 FPS | **+187.5% (2.88× 慢)** |
| **1080p** (`1920×1080`) 整站 + **P** (592 面) | 12 | **709.1 ms** | 722.0 ms | 708.88 ms | 1.41 FPS | 基准 |
| **1080p** (`1920×1080`) 整站 + **G_cleaned** (8,448 面) | 12 | **729.1 ms** | 770.7 ms | 737.62 ms | 1.37 FPS | +2.8% |

*(注：`R_manual` 与 `R_transfer` 与 `P` 几何拓扑、顶点数和 PBR 纹理槽位完全一致，运行时开销等同 `P`。)*

### 明确未测项（严禁外推或留白）
1. **真机物理 GPU 帧率与显存**：**未测**（云端虚拟机无独立/集成物理 GPU，严禁由 SwiftShader 软渲推算真机 FPS）。
2. **10 秒对照视频解码与播放性能**：**未测**（单件对照阶段按静态多机位与剖切帧输出）。
3. **专用保形 AI 重贴图服务**：**未测**（当前环境无免付费专用服务，R 仅实测 `R_manual` 与 `R_transfer`）。
4. **混元 3D Studio 实际模型版本、生成耗时、费用与许可条款**：**未知**（待用户补充记录）。
5. **真人目视审片定稿**：**待真人审片**。

---

## 6. 冻结清单哈希与完整复跑命令

- **正式冻结清单**：`exp_orbit_h2b/exchange/candidates_v1/freeze.json`（38 项文件，排除自身）
  - 清单 SHA-256 = **`71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e`**
  - 核心候选 GLB SHA-256：
    - `P_cowl_v1.glb`: `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`
    - `R_manual.glb`: `0fd5dfeedd0ac865119105fca3d889914c197cf1caffccb45a8f385365eb6678`
    - `R_transfer.glb`: `49933bff17a33c1496f9cf3007f94ae4db958315e3b73303779c825ed1599802`
    - `G_cleaned.glb`: `70fad8b59fd51c55cf58159e4cc463ad9ebef7424823a12734707e2df83f29d5`
    - `counterexamples/err_encroach_liner_15_8m.glb`: `424ebb198112e4a5c38c9f9784a87863db397305308bcdc48d6f95f12989851e`
  - 逐文件完整 38 项 SHA-256 见 `exchange/candidates_v1/freeze.json`。

### 从工作树完整复跑命令（需准备好只读 03 `cowl_v1` 副本与本地只读 `manual/return/cowl_hunyuan.glb`）

```bash
# 1. 运行升级版装配门禁、15.8 m 内衬侵占反例与上游 03 verify_cowl_fit --self-test
python3 -B exp_orbit_h2b/tools/inspect_and_fit.py \
  --h2a-cowl-dir /home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1 \
  --run-03-self-test

# 2. 执行 G_raw 取证、G_cleaned 径向包覆重拓扑+高烘低、R_transfer 外包笼烘焙、R_manual 生成与双门禁/哈希校验
python3 -B exp_orbit_h2b/tools/process_g_and_r.py \
  --h2a-cowl-dir /home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1

# 3. 执行无头 Playwright WebGL2 全量 6 展板、4 张 1080p 整站静帧与 720p/1080p 软渲基准
python3 -B exp_orbit_h2b/tools/run_formal_qa.py

# 4. 组装并冻结 exchange/candidates_v1/（自动校验零原件泄漏并同步根目录 candidates.json）
python3 -B exp_orbit_h2b/tools/assemble_candidates_v1.py \
  --h2a-cowl-dir /home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1

# 5. 生成严格排除只读原件与缓存的可下载 Phase-2 ZIP 包
python3 -B exp_orbit_h2b/tools/package_zip.py
```

*(交互浏览试装台：运行 `python3 exp_orbit_h2b/web/serve.py --port 8124 --h2a-root /home/antigravity/nancun1145/starfire/exp_orbit_h2a`，访问 `/exp_orbit_h2b/web/index.html` 可自由切换 `P / R_manual / R_transfer / G_cleaned / 15.8m 反例` 与 03 正式整站背景。)*
