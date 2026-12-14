# 《星火》04 H2B 正式交接与 06 整站装回说明（Phase-2 冻结版 `candidates_v1`）

> [!IMPORTANT]
> - **正式交接目录**：`exp_orbit_h2b/exchange/candidates_v1/`（状态：`frozen_phase2_prg_complete`，38 项文件，排除清单自身）。
> - **冻结清单校验**：`exchange/candidates_v1/freeze.json` SHA-256 = **`71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e`**。
> - **推送状态**：所有第二阶段改动仅位于 `exp_orbit_h2b/`（父提交 `318393ae9d7348359e9940a7f781ff71a60ad069`），已按本轮用户明确授权核对远端并快进推送至独立分支 `exp/orbit-h2b`（禁止强推，且 `.gitignore` 严格排除本地只读原件 `manual/return/cowl_hunyuan.glb`）；同步提供已验签可下载 ZIP。
> - **侧货舱与 03 只读保护**：本任务仅针对前向对接罩可换外甲；侧面货舱与只读上游 `exp_orbit_h2a`（提交 `443d8d039347bc47b483b5efac0e88765240a850`）零改动。

---

## 1. 预演 vs 正式 vs 06 整站装回就绪矩阵

| 资产 / 目录 | 属性 | 几何与净空双门禁 | 许可与分发状态 | 是否可用于整站 06 |
|---|---|---|---|---|
| `exchange/candidates_v1/P_cowl_v1.glb` | **正式基准** | **PASS / PASS** (`592` 面, `face_r=16.20 m`) | 项目自有可分发（逐字节同 03 `cowl.glb`） | **可直接装回 06（参数化对照基准）** |
| `exchange/candidates_v1/R_manual.glb` | **正式候选** | **PASS / PASS** (`592` 面, 与 P 100% 同几何哈希) | **100% 自研可分发，零外部许可风险** | **强烈推荐 06 优先装回**（零面数增量、风格最统一、合规无风险） |
| `exchange/candidates_v1/R_transfer.glb` | **正式候选** | **PASS / PASS** (`592` 面, 与 P 100% 同几何哈希) | 派生自真实混元 `G_raw`（原件许可未知） | **技术完全合格；公开发布前须先获混元产出分发许可** |
| `exchange/candidates_v1/G_cleaned.glb` | **正式候选（限用）** | **PASS / PASS** (`8,448` 面, 亏格 1 闭合流形, `16.20 m`) | 派生自真实混元 `G_raw`（原件许可未知） | **限用（不推荐主装）**：14.3× 面数、修模接近重拓扑重建、许可未知 |
| `manual/return/cowl_hunyuan.glb` *(未打包)* | **本地只读原件（失败）** | **FAIL** (`396,796` 面, `15.0944 m` 侵占内衬, 亏格~5,340) | **未知许可，严禁向外分发或推入仓库** | **严禁装回 06** |
| `preflight/` | **第一阶段预演（保留）** | 仅调试代理工具自检 | 项目自有 | **严禁装回 06**（历史预演留痕） |

---

## 2. 06 整站装回硬接口契约（务必逐条执行）

| 接口项 | 冻结规范（来自 `exchange/candidates_v1/local_to_station_matrix.json` 与 `fit_ref.json`） | 关键防呆提醒 |
|---|---|---|
| **挂载节点** | `hub_fixed_spine`（静止中轴港，右手系、米、`+Y` 向上、`+Z` 为前向对接轴） | 侧面货舱与旋转环不得改动 |
| **局部坐标范围** | `z ∈ [0.0, 32.0] m`（`P_cowl_v1`、`R_manual`、`R_transfer`、`G_cleaned` 全部统一为此局部坐标） | 绝不原地覆写局部顶点 |
| **局部 → 整站绑定矩阵** | `T(0, 0, +126.0 m)`：<br>行主序：`[[1,0,0,0],[0,1,0,0],[0,0,1,126],[0,0,0,1]]`<br>WebGL/glTF 列主序：`[1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,126,1]` | **单次施加原则**：在 glTF 节点变换之后仅施加**一次**使 `z ∈ [126, 158] m`；若 06 场景图父节点已偏移 `z=+126 m`，切勿重复平移！ |
| **三层净空与飞船扫掠** | 内通道 `14.50 m`；不可动固定内衬外平面 `15.95 m`；可换外甲内面硬下限 `16.00 m`；本包 4 候选实测均为 **`16.2000 m`** | 必须测**真实三角面到轴距离**（参见 `counterexamples/err_encroach_liner_15_8m.glb`：顶点 `17.10 m` 仍可侵占内衬）。飞船 PCHIP 精确最大扫掠半径 `9.9415 m`（净空 `6.2585 m`）；`fit.json` 说明文字保守值 `10.52 m`（净空 `5.6800 m`） |
| **固定核心与 H1 缺陷预警** | 必须保留 03 `hub_fixed_body_formal.glb` 的不可动内衬、4 条导轨、12 盏引导灯与 `z=115 m` 后隔板 | 切勿回退至 H1 旧 `fixed_occluder_proxy.glb`（其 `z=123.3/125.7 m` 存在误封口圆盘） |
| **WebGL2 PBR 采样约定** | `baseColorTexture` 与 `emissiveTexture` 按 **`SRGB8_ALPHA8`** 解码；`metallicRoughnessTexture`（G=粗糙、B=金属）与 `normalTexture` 按 **`RGBA8` 线性**采样；`UNPACK_FLIP_Y_WEBGL = false`；优先用顶点 `TANGENT` | 06 严禁沿用 H1 旧 `js/glb_loader.js`（否则会忽略全部 PBR 贴图退化为纯白顶点色，见 `board_01` 图 5） |
| **材质槽与独立换贴图** | 4 组正式 GLB 均完整保留 3 个正式槽名：`mat_cowl_ceramic`、`mat_cowl_graphite`、`mat_cowl_beacon` | 06 既可直接加载 `R_manual.glb` / `R_transfer.glb`，也可只加载 `P_cowl_v1.glb` 并在运行时动态挂载 `r_manual_textures/` 或 `r_transfer_textures/` |

---

## 3. 关键校验哈希锚点

- **上游只读依赖**：
  - H1 `station_spec.json` (`ffa14304`): `6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b`
  - 03 `cowl_v1/freeze.json` (`443d8d03`): `6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397`
  - 03 `cowl_v1/cowl.glb`: `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`
- **P / R 不可变几何哈希（`P == R_manual == R_transfer` 100% 一致）**：
  - `position_sha256`: `c5b5227e54d7037489bfc6c218c2beff32c01a2fdfd277af7cbdeb593ee94fcf`
  - `index_sha256`: `cda2eb643f4d7e76343990373b56ac7a6b439e6c0bb5adea703d79b9b832efbc`
  - `uv0_sha256`: `34e9c712e872846a82a14b551030c6652f40e8843260f718ddbfff3474fdcd0c`
  - `node_matrices_sha256`: `5998e9d1dd9bf48af6af87a1ef8c7783b818ac8329637ada08cc5fb329042376`
- **正式冻结包核心哈希**：
  - `candidates_v1/freeze.json`: `71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e`
  - `candidates_v1/P_cowl_v1.glb`: `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`
  - `candidates_v1/R_manual.glb`: `0fd5dfeedd0ac865119105fca3d889914c197cf1caffccb45a8f385365eb6678`
  - `candidates_v1/R_transfer.glb`: `49933bff17a33c1496f9cf3007f94ae4db958315e3b73303779c825ed1599802`
  - `candidates_v1/G_cleaned.glb`: `70fad8b59fd51c55cf58159e4cc463ad9ebef7424823a12734707e2df83f29d5`
  - 本地只读 `manual/return/cowl_hunyuan.glb` *(不分发)*: `edb69d377993e9ca45a3551787bee782679c937d8f1cd0482a701c7be90f5228`

---

## 4. 后续可选确认项

1. **Git 推送记录**：已按本轮用户授权快进提交并推送至 `nancun1145/starfire` 分支 `exp/orbit-h2b`（自动通过 `manual/return/.gitignore` 排除 `manual/return/cowl_hunyuan.glb`，未强推）；同步保留已打包的 `exp_orbit_h2b_phase2_formal.zip`。
2. **混元原件来源元数据与许可确认（可选，用于后续若需升版 `candidates_v2/` 或允许 06 选用 `R_transfer`）**：
   - 混元 3D Studio 实际模型版本（如 V3.6）、生成耗时、外部费用、以及是否允许在项目中分发其派生贴图/重拓扑网格。
