# 《星火》04 H2B 交接与装回说明（Phase-1 预演 → Phase-2 正式实测 → 06 装回）

> [!IMPORTANT]
> 本文件面向两类接收方：
> 1. **第二阶段继续执行者 / 用户**：如何把手工混元 3D 回件（G）与上游 03 冻结包（P）接入本工具链，产出正式 `exchange/candidates_v1/`（及必要时的 `candidates_v2/`）。
> 2. **下游 06 整站装回者**：前向对接罩可换外甲的坐标约定、绑定矩阵、PBR 采样规范、净空门禁与 H1 基线缺陷预警。

---

## 1. 当前阻塞项与最小输入清单（用户需手工参与的两件事）

### 事项 A（供组别 G — 仅需一次人工操作）
1. 取本目录中已通过 100% 质检的白底单件概念图：
   - 文件：`exp_orbit_h2b/manual/send/cowl_white.png`（`1024×1024`，SHA-256 `698994509072c638d1e90fdb75914ad6d62bf496f49ce2e24a8d037bae30ab0a`）
   - 详细步骤见：`exp_orbit_h2b/manual/send/MANUAL_INSTRUCTIONS.md`
2. 在 **混元 3D Studio** 可用版本（**优先 V3.6 工作流**）使用「单图生三维」：
   - **开启去光（Delight）与 PBR 材质**（如某项不可用请如实记录）；
   - 下载**原始最高可用质量**的带材质 `.glb`，**不要提前减面**；
   - 将原件放至 `exp_orbit_h2b/manual/return/cowl_hunyuan.glb`（若贴图外置，交原始压缩包并保持相对路径）。
3. 随件附一条简短元数据记录：实际模型与版本、去光/PBR 选项状态、生成耗时、费用（或未知）、许可/允许用途。
   - **只读与分发保护**：`manual/return/` 原件本地只读保留并记 SHA-256；未获明确分发授权前，不得推入仓库或打包进可分发交接包。

### 事项 B（供组别 P 与 R — 上游 03 冻结交接）
- 请转交上游 **03（分支 `exp/orbit-h2a`）** 的冻结提交 SHA 或 ZIP 压缩包，内含 `exp_orbit_h2a/exchange/cowl_v1/`：
  - `freeze.json`（及清单哈希）
  - `fit.json`（正式装配边界、开口与连接面参数）
  - `cowl.glb`（原始参数化外罩）
  - 局部核心（`core.glb` 等）、飞船参考、UV 展开图与中性白底视图。

---

## 2. 第二阶段接入与正式冻结步骤

收到 03 的 `cowl_v1` 和/或人工回传的 `manual/return/cowl_hunyuan.glb` 后：

1. **验签上游 03 包**：核对 `exp_orbit_h2a/exchange/cowl_v1/freeze.json` 全部文件 SHA-256，与 `fit.json` 比对尺寸与连接面（若有与 H1 近似截面的偏差，立即登记）。
2. **组别 P（03 原件）**：
   - 运行 `python3 tools/inspect_and_fit.py`（传入 03 `cowl.glb` 与 `fit.json`），保存 P 的 `position_sha256`、`index_sha256`、`uv0_sha256`、`node_matrices_sha256` 作为 R 的不可变锚点。
   - 在 `web/index.html` 中用真实 PBR 加载器（`web/js/glb_pbr_loader.js`）运行棋盘、M/R 对调、法线开关与 H1 旧读法对照。
3. **组别 R（保形换材质）**：
   - 严格保持 P 的网格、索引、UV0、接口与变换哈希 **100% 一致**；通过 `overrideTextures`（或同拓扑替换贴图）加载经核实的表面贴图。
   - 若无专用保形重贴图服务而从 G 投射/烘焙至 P 原始 UV，必须标注为 **`R_transfer`**；若纯手绘标注为 **`R_manual`**；若任何外部工具改写了网格/UV，必须先转贴回 P 原几何，严禁把重建网格混入严格对照。
4. **组别 G（混元图生外壳）**：
   - 先对只读原件 `manual/return/cowl_hunyuan.glb` 执行完整诊断（切面、孔洞、封口、浮片、内外翻面、非流形、UV 拉伸、去光残余光影），保留原件哈希与每步修补日志。
   - 统一相似变换（平移/旋转/等比缩放）后仅截取可换外甲（`z=+126..+158 m`），清理封口与飞片，保留 03 核心与不可见内衬（绝不靠 AI 猜内衬）。若修模已接近手工重建，立即停损并记入失败成本。
   - 额外开启 `renderMode: "neutral_clay"` 拍摄中性同色白模组，剥离材质影响以独立评估外形贡献。
5. **正式冻结与版本升级**：
   - 将通过门禁的正式候选整理入 `exp_orbit_h2b/exchange/candidates_v1/`，运行：
     ```bash
     python3 tools/freeze_candidates.py --mode formal --version-dir candidates_v1 \
       --h2a-commit <03_SHA> --h2a-freeze-sha <03_FREEZE_SHA> --status frozen
     ```
   - 若先交 P/R（`candidates_v1`），后续补交 G 时新建 `exp_orbit_h2b/exchange/candidates_v2/` 并注明取代 `candidates_v1`，绝不覆写已冻结版本。

---

## 3. 可交给 06 的装回接口规范（预备版，最终以 03 `fit.json` 为准）

| 接口项 | 规范约定 | 说明与校验要求 |
|---|---|---|
| **挂载节点** | `hub_fixed_spine`（静止中轴港） | 右手系、米、`+Y` 向上、`+Z` 为前向对接轴 |
| **外甲轴向范围** | `z ∈ [+126.0, +158.0] m`（长 `32.0 m`） | 前口心 `[0, 0, 158.0]`，后端 `z=+126.0` 与核心主轴平齐对接且**禁止封底** |
| **默认绑定矩阵** | 单位矩阵 `I₄` (`[1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]`) | 正式外罩 GLB 节点变换均已烘焙或归入局部 `hub_fixed_spine` 坐标系 |
| **最小内孔净空** | **面到轴最小距离 ≥ 14.50 m**（调试代理实测 `14.6500 m`） | 不可只量八边形顶点！相对 `cargo_shuttle_01.glb` 扫掠外包络（`r=9.9415 m`）保留 ≥ `4.5 m` 净空，轴向封口射线命中数必须为 `0` |
| **核心与既有设施保留** | 保留内衬、4 条导轨、12 盏引导灯、轴承、连接面及侧货舱接口 | **高危提醒**：H1 原 `build_station_glbs.py:1476` 在 `zr=124.5 ± 1.2 m` 误加 `cap0=True, cap1=True` 实心圆盘（`z=123.3/125.7` 封死通道），06 装回时务必使用 03 或已去盖的核心，切勿继承 H1 封口缺陷！ |
| **WebGL2 PBR 采样约定** | 必须替换 H1 旧 `js/glb_loader.js` 或并行支持 `glb_pbr_loader.js` | `baseColorTexture`、`emissiveTexture` 按 **`SRGB8_ALPHA8`** 解码；`metallicRoughnessTexture`（G=粗糙、B=金属）与 `normalTexture` 按 **`RGBA8` 线性**采样；`UNPACK_FLIP_Y_WEBGL = false`；优先读取 `TANGENT`，缺失时用片元 `dFdx/dFdy` 切线框回退 |
| **已验证 03 外罩哈希** | `PENDING`（尚未收到 03） | 收到 03 后补填 `cowl.glb` 字节 SHA-256 及 `POSITION/INDEX/UV0/MATRIX` 哈希 |
| **只读原件本地校验** | `cowl_white.png`: `698994509072c638d1e90fdb75914ad6d62bf496f49ce2e24a8d037bae30ab0a`<br>`cowl_hunyuan.glb`: `PENDING_USER_RETURN` | 收到混元回件后立即补填只读原件 SHA-256 |
