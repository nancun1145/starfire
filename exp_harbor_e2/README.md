# `exp_harbor_e2/` — 《星火》01 E2 河港装卸与独立动态层

本目录为基于只读基线 `exp/harbor-e1 @ 527d246b96fbe31cb5b63cf31165407db6607922` 独立完成的 E2 实验全部交付物（未修改任何上游目录，经授权推送至独立分支 `exp/harbor-e2`）。

## 快速导航

- **实验总报告**：[`REPORT.md`](REPORT.md)（先给画面与通过/限用/失败/未测决策表，分列自评与真人反馈、四类耗时）
- **面向 05/E3 的技术交接**：[`HANDOFF_E3.md`](HANDOFF_E3.md)（`vzReleaseMps` 勘误、正深度/Alpha/ID/光照规范与去工人重算指南）
- **总交接与复跑命令**：[`HANDOFF.md`](HANDOFF.md)
- **成本、返工与体积台账**：[`COST.md`](COST.md)
- **无标记 10 秒动作回放视频**：[`movies/e2_unloading_unmarked.mp4`](movies/e2_unloading_unmarked.mp4)
- **逐帧交互审片页（预烘焙多层）**：[`replay/index.html`](replay/index.html)
- **冻结交接包**：[`exchange/e2_v1/freeze.json`](exchange/e2_v1/freeze.json)（SHA-256：`13d8002fc56e7499ec86f624cf051377e70d03e6146f4d69cca42a1661af255b`）

## 目录结构

```text
exp_harbor_e2/
├── REPORT.md / COST.md / HANDOFF.md / HANDOFF_E3.md / README.md
├── motion_e2.json                # 240 帧动作真值、vzReleaseMps 勘误与 crate_01 连续身份
├── scene/                        # scene_e2.blend、worker_e2.glb、crate_01.glb、hero_ship_lod.glb、变换与光照
├── layers/                       # static/ 洁净底图与深度、keyframes/ 18 帧全图与重光照证明、sequence/ 240 帧独立层
├── movies/                       # e2_unloading_unmarked.mp4（无标记 10s 24fps H.264）
├── replay/                       # 离线审片页 index.html、加固 state_gate_e2.js、8 组样本与离线数据束
├── qa/                           # 9 份自动化 QA JSON、7 张中文展板 + 4 张真实 Chromium 截图、三项故障实渲
├── scripts/                      # 9 个全参数化零硬编码生成与验证脚本
└── exchange/e2_v1/               # 面向 05/E3 的冻结交接包（194 个文件 + freeze.json）
```
