# exp_harbor_m4 — M4 从木棚下看同一座码头

- **目标**：沿用 `M1b` / `M1` / `E0` 共享代理，在右岸近岸既有木棚内布设眼高 `1.60 m` 低机位 `Cam_M4_Shelter`（`28 mm`，`36 × 20.25 mm`），验证 **L3 进入局部开放遮檐空间**的方法与通道生产标准（严禁写成完整 L4 仓库通过）。
- **核心文档**：
  - 实验报告：[REPORT.md](./REPORT.md)
  - 交接与复现手册：[HANDOFF.md](./HANDOFF.md)
  - 冻结交接包：[exchange/shelter_m4_v1/freeze.json](./exchange/shelter_m4_v1/freeze.json)
  - 离线审片台入口：[replay/index.html](./replay/index.html)（启动：`python3 exp_harbor_m4/scripts/serve_replay.py --root . --port 8795`）
  - 完整性清单：[SHA256SUMS](./SHA256SUMS)

## 目录速览
- `exchange/shelter_m4_v1/` — 冻结交接包（静态净底、对齐通道、E6 成片 B `f111`/`f136` 占位核验图、生图与单次局部修补溯源包、可编辑局部代理 `.blend`、完整元数据 JSON 与脚本）
- `layers/` — 工作层输出（`m4_candidates/`, `m4_static_raw/`, `m4_gen_pack/`, `m4_static_aligned/`, `m4_occupancy_e6/`）
- `qa/boards/` — 9 张全流程诊断与验收审图板（`m4_step1a` 至 `m4_step5c`）
- `replay/` — 零外网依赖离线审片台（`index.html`, `state_gate_e2.js`, `refs/`）
- `data/` — 相机、锚点、误差、遮挡、错误反例、浏览器验收与存储成本 JSON
- `scripts/` — 零硬编码全流程脚本
