# `exp_orbit_h2b/exchange/` — 正式交接目录说明

> [!IMPORTANT]
> 本目录在 **第一阶段（Phase-1 预演）** 保持**空位保留**，严格不占用正式版本号 `candidates_v1/`。
> 所有第一阶段调试代理、探针实测与注入故障反例均隔离存放于 `../preflight/`（见 `../preflight/freeze_preflight.json`），且明确标注 `debug_only`，绝不冒充 P / R / G 正式实测产物。

## 正式版本升级规则（第二阶段启用）

1. **`candidates_v1/`**：收到上游 03（`exp/orbit-h2a` 的 `exp_orbit_h2a/exchange/cowl_v1/`）冻结提交或 ZIP 后，完成 P 与 R（若 G 已回件则含 G）实测后在此冻结，并运行：
   ```bash
   python3 tools/freeze_candidates.py --mode formal --version-dir candidates_v1 \
     --h2a-commit <03_COMMIT_SHA> --h2a-freeze-sha <03_FREEZE_JSON_SHA256> --status frozen
   ```
2. **`candidates_v2/`**：若 `candidates_v1/` 冻结时 G 仍在等待人工回件，收到 `manual/return/cowl_hunyuan.glb` 并完成 G 实测与修模对照后，新建 `candidates_v2/`，不得覆盖已冻结的 `candidates_v1/`，并在 `freeze.json` 中注明取代关系。
3. **非分发资产保护**：`manual/return/` 下的外部原件默认只读、不可直接分发或随正式包推送；未经明确授权不得纳入可分发交接目录。
