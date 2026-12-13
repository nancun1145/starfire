# 星火 · 实验 D｜同一座青铜城，建到哪一步就看见哪一步

本目录 `exp_visual_states_d/` 为实验 D1–D3 独立产物包（归档于独立分支 `exp/visual-states-d`），与仓库根 `main` 的 `index.html`、`civ.html`、`js/`、`assets/`、`window.STARFIRE_CIV_SCENE` 及 `starfire_civ_v1` 完全隔离；未修改或合并任何主线文件。

## 快速复看

1. **核心技术报告**：[REPORT.md](REPORT.md)（含全部矩阵图、反例图、实机截图、数据表与最小补图排序）
2. **交接至实验 E**：[HANDOFF_E.md](HANDOFF_E.md)（严格止步于 D，列出 E1/E2/E3 待验证边界）
3. **独立可复看页面**：在 `exp_visual_states_d/` 目录启动回环 HTTP 服务后打开 `index.html`（无需外网、无需克隆其他分支）：

```bash
cd exp_visual_states_d
python3 -m http.server 8765 --bind 127.0.0.1
# 浏览器打开 http://127.0.0.1:8765/index.html
```

页面支持：
- 顶部一键切换 **优先对照**：① 有河港、没有奇观（真实开局） / ② 水磨让河港区成型、没有货港（真实开局） / ③ 奇观施工中（真实开局） / 奇观 1% / 六区全 S2 正例 / 无奇观强切 C 满建 L3 泄露反例 / 仅伐木营防炉火泄露对照。
- 左侧下拉框按来源严格分列：`A. 从开局真实可达`、`B. 引擎计算受控样本`、`C. 手填/畸形/美术压测 JSON`。
- 支持 **新受控 L2 / L2→L3 安全回退 / 故意泄露 L3 / 旧 world_manager / 旧 proxy 联动 / 并排对比** 与 **Color / Depth / Emissive / Cutout / Picking** 五通道实时检验。
- 按 `F` 键（或点击右上角按钮）进入**隐藏调试界面的纯画面模式**；`Esc` 退出 L3 或纯画面；双击/滚轮河岸测试零模拟写入的交互行为。

## 关键静态与视频证据

- 优先三对照：[shots/priority_three_contrasts.png](shots/priority_three_contrasts.png)
- D2 矩阵 1（受控回退）：[shots/matrix1_center_x_wonder_safe.png](shots/matrix1_center_x_wonder_safe.png)
- D2 矩阵 1（强叠压测）：[shots/matrix1_center_x_wonder_stress.png](shots/matrix1_center_x_wonder_stress.png)
- D2 矩阵 2（河港 × 工业）：[shots/matrix2_river_x_industry.png](shots/matrix2_river_x_industry.png)
- D2 旧逻辑错误对照：[shots/d2_legacy_vs_new_failures.png](shots/d2_legacy_vs_new_failures.png)
- D2 顺序不变性五通道验证：[shots/d2_order_invariance_5ch.png](shots/d2_order_invariance_5ch.png) · [shots/d2_five_channels_strip.png](shots/d2_five_channels_strip.png)
- D3 泄露反例 vs 安全回退与正例：[shots/d3_leak_vs_safe_and_positive.png](shots/d3_leak_vs_safe_and_positive.png)
- D3.3 静态通过后 T2 古典施工对照：[shots/d3_t2_classical_filmstrip.png](shots/d3_t2_classical_filmstrip.png)
- 原速录屏（24 fps 离线实机取帧，不作为实时游戏帧率）：
  - [movies/d3_l2_to_l3_and_fallback.mp4](movies/d3_l2_to_l3_and_fallback.mp4)
  - [movies/d3_t2_classical_reveal_compare.mp4](movies/d3_t2_classical_reveal_compare.mp4)

## 重现命令

需隔离检出三个固定提交的工作树（详见 [data/inputs.json](data/inputs.json) 哈希清单）：
- `exp/harbor-review-c` (`0061284fb0228e5b521bb60feac5420ca502f799`) -> `/home/antigravity/worktrees/art_c`
- `feat/sim-core-v3` (`dba16a53f2fee08301b48b70e4e9090eb637ff45`) -> `/home/antigravity/worktrees/sim_v3`
- `exp/render-lab-t1-t5` (`6076a9732e3e5227a8b30eeec51e8ff2930deb84`) -> `/home/antigravity/worktrees/render_t2`

```bash
# 1. 运行模拟分支原有不变量测试（16/16）
(cd /home/antigravity/worktrees/sim_v3 && node tools/balance_sim/invariants.test.js)

# 2. 校验分支头、复制只读美术素材并锁定 SHA-256
python3 exp_visual_states_d/scripts/stage_readonly_inputs.py

# 3. 从隔离 sim_v3 导出 61 份 D1 样本与存档，并执行 10 项自动化审计
node exp_visual_states_d/scripts/export_d1_samples.js
node exp_visual_states_d/scripts/audit_d1_mapping.js

# 4. 静态阶段全项实机浏览器验收（720p/1080p、矩阵、旧逻辑对照、五通道不变性、L3泄露/回退、真实交互、原速视频）
python3 exp_visual_states_d/scripts/capture_d2_d3_static.py

# 5. 仅在步骤 4 静态门控通过后，执行 D3.3 T2 古典施工动效实机对照与录屏
python3 exp_visual_states_d/scripts/verify_t2_classical.py
```
