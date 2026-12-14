# `exp_orbit_h2b/exchange/` — 正式交接目录说明

> [!IMPORTANT]
> **第二阶段（Phase-2 正式验装与 P / R / G 对照）已完成并正式冻结于 `exchange/candidates_v1/`。**
> - 正式冻结清单：`exchange/candidates_v1/freeze.json`（含 38 项文件，排除清单自身）
> - `freeze.json` 字节 SHA-256：`71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e`
> - 第一阶段预演产物继续完整只读保留在 `../preflight/`（`freeze_preflight.json` SHA-256：`6c55f26be7dfca1e2c4a83a414bf850e034629dafa405a07a3fffe13dd429ea0`），与本正式目录严格隔离。

## 版本内容与分发边界

1. **`candidates_v1/`（当前冻结版本，状态：`frozen_phase2_prg_complete`）**：
   - **`P_cowl_v1.glb`**：与上游 03（`exp/orbit-h2a @ 443d8d039347bc47b483b5efac0e88765240a850`）`exchange/cowl_v1/cowl.glb` 逐字节一致（SHA-256 `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`），可直接用于整站 06 基准对照。
   - **`R_manual.glb` + `r_manual_textures/`**：沿用 P 100% 相同网格/索引/UV0/矩阵，100% 自研可分发 Style-E 手绘升质贴图（零外部许可风险，**推荐 06 优先装回**）。
   - **`R_transfer.glb` + `r_transfer_textures/`**：沿用 P 100% 相同网格/索引/UV0/矩阵，通过外包笼射线烘焙（`bake_cage`）直接从本地真实混元回件 `G_raw` 转贴至 P 原 UV0（技术合格；公开发布前须确认混元回件派生许可）。
   - **`G_cleaned.glb` + `g_cleaned_textures/`**：真实混元 `G_raw` 经径向包覆重拓扑 + 高烘低恢复的 8,448 面亏格 1 闭合流形外甲（双门禁全通过；修模成本已接近重拓扑重建且原件许可未知，判定**限用**）。
   - **反例与验证套件**：`counterexamples/err_encroach_liner_15_8m.glb`（新增 15.8 m 侵占内衬反例）、`local_to_station_matrix.json`（`T(0,0,126 m)` 单次施加矩阵）、`fit_ref.json`、`verify_inspect_and_fit.py`、4 份结构化审计/QA JSON、6 张正式对照展板与 4 张 1080p 整站静帧。
2. **禁止覆写规则**：任何后续增补（如补充新版本混元模型、新增专用保形 AI 重贴图服务或更新许可授权）必须新建 `candidates_v2/` 并在 `freeze.json` 注明取代 `candidates_v1/`，严禁原地修改已冻结的 `candidates_v1/`。
3. **非分发原件保护**：真实混元原始回件 `../manual/return/cowl_hunyuan.glb`（Google Drive 原名 `20261214114255_eb9cb08e.glb`，`23,291,016 B`，SHA-256 `edb69d377993e9ca45a3551787bee782679c937d8f1cd0482a701c7be90f5228`）因外部许可未知，**仅保留在本地只读目录且已 `.gitignore`，严禁包含在本目录、Git 提交或可下载 ZIP 中**。
