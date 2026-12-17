# `exp_species_r3_botanical` — 星火第三身体家族：植物/真菌三脚架搬运体（`R3`）

本目录验证《总计划 v4》第七章“程序化人物与多种族扩展”的第三大完全异构陆地身体家族——**植物/真菌三脚架搬运体（Botanical / Mycelial Tripod Carrier，`R3`）**，并将其按共享 `Cam_E0_Work` 与 `0-AA RG16+ID` 深度合成内核无缝接入锁定 L3 青铜河港，与既有类人搬运工 **`E5`** 同框验证米制尺度、前景近桩遮挡与 `max()` 太阳活影并集，同时建立覆盖 23 种族的 **三大已实测身体家族复用边界与成本矩阵**。

## 审片入口（离线零依赖）

```bash
python3 exp_species_r3_botanical/scripts/serve_replay.py \
  --dir exp_species_r3_botanical/exchange/species_r3_v1 \
  --port 8767
# 打开 http://127.0.0.1:8767/review_page.html
```

## 目录结构

- `REPORT.md`：中文验收报告（1 页结论先行 + 保留/放弃方案与返工记录 + 四分证据表 + 三大家族 23 种族成本矩阵 + 字节/耗时/环境台账）
- `HANDOFF.md`：交接手册（区分独立离线审片与上游只读复现）
- `assets/r3_botanical_carrier.blend`：可编辑 35 骨三脚架植物源资产（含 60f 托载/卸箱/孢子交流/回程动画与静息锁定 `ORCO` F3+AO 材质）
- `exchange/species_r3_v1/`：100% 独立离线冻结交接包（含 `review_page.html`、2 支无字 720p24 MP4、4 张高清 QA 展板、近景三态/ORCO 图、180 帧交互合片序列、反例证据、结构化 JSON、自排除 `freeze.json` 与 `SHA256SUMS`）
- `movies/`：两支 PyAV 校验的无字 720p24 MP4 成片
- `qa/boards/`：4 张高清审片展板（`r3_board1..4_*.png`）
- `data/`：全流程机器审计 JSON 与 `body_families_reuse_ledger.json`
- `layers/`：60 帧 tight-ROI 运行时层（`r3_runtime`，共 `1.270 MiB`）、灰模剪影、ORCO 近景、无损关键帧及反例原始图
- `scripts/`：端到端可复现脚本（`step1..step6` + `verify_r3_replay_browser.py` + `serve_replay.py`）
