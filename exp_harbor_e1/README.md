# 《星火》实验 E 第一轮（E0 + E1）独立产物包

本目录 `exp_harbor_e1/` 为实验 E 第一轮（E0 作业机位预演 + E1 支撑脚验证）完整离线产物包（归档于独立分支 `exp/harbor-e1`），严格与仓库主线（`main @ 10f97a55`）及前序分支隔离；未修改或合并任何正式入口、模拟核心、存档或原有 QA。

## 快速复看

1. **主报告**：[REPORT.md](REPORT.md)（逐帧证据回答机位可行性与 50mm 图集 vs 三维重烘焙两个问题）
2. **E2 交接文档**：[HANDOFF_E2.md](HANDOFF_E2.md)（含完整自包含重放契约、离手时刻、接收面与未验证遮挡）
3. **成本与性能分列**：[COST.md](COST.md)
4. **原速无标记成片（24 fps，1344×756，H.264，离线编码非实时 FPS）**：
   - E1 锁定机位三维重烘焙无标记片：[movies/e1_rebake_unmarked.mp4](movies/e1_rebake_unmarked.mp4)
   - E0 候选机位白模无标记片：[movies/e0_whitebox_unmarked.mp4](movies/e0_whitebox_unmarked.mp4)
   - E1 旧播放基线 vs 接触同步并排对照：[movies/e1_baseline_vs_contact_sync.mp4](movies/e1_baseline_vs_contact_sync.mp4)
5. **离线交互复看台**：在 `exp_harbor_e1/` 启动本地回环 HTTP 服务后打开 `index.html`（100% 离线零外链，支持 D 门控/反例切换、240 帧逐帧脚点开关、4× 实时脚底放大镜、`F` 键纯净全屏）：

```bash
cd exp_harbor_e1
python3 -m http.server 8766 --bind 127.0.0.1
# 浏览器打开 http://127.0.0.1:8766/index.html
```

## 可编辑源文件与 E2 重放数据

- 锁定机位与通道：[data/camera.json](data/camera.json) · [data/e0_passes/](data/e0_passes/)
- 锁定白模空间与接收面：[data/surfaces.json](data/surfaces.json) · [data/e0_scene.blend](data/e0_scene.blend)
- 240 帧三层脚部真值 + 逐帧船/箱位姿：[data/motion.json](data/motion.json) · [data/e1_scene.blend](data/e1_scene.blend)
- 强化状态门控与锁定样本：[state_gate.js](state_gate.js) · [data/e1_samples.json](data/e1_samples.json)
- 全部 QA 实测记录：[records/](records/)（含 `inputs.json`、`state_gate_qa.json`、`e0_metrics.json`、`e0_blind_review.json`、`e1_foot_metrics.json`、`e1_fault_injection.json`、`app_qa.json`、`playback_qa.json`、`e1_final_independent_review.json`）

## 完整复现流程

依赖：Blender 4.0.2（内置 NumPy 1.26.4）、Node.js 22+、Python 3.12（Pillow + PyAV + Playwright + Google Chrome），以及三套固定提交只读工作树（`states_d @ d350222a`、`art_c @ 0061284f`、`anim_lab @ a964cbf7`）：

```bash
# 1. 锁定输入哈希并验证强化 D 门控（67/67 断言）
python3 exp_harbor_e1/scripts/stage_inputs.py
node exp_harbor_e1/scripts/verify_state_gate.js

# 2. E0：构建局部白模、锁定 Cam_E0_Work、渲染 6 通道与 240 帧无标记片并执行去箱差分
blender --background --python exp_harbor_e1/scripts/build_e0_scene.py
python3 exp_harbor_e1/scripts/encode_and_boards_e0.py

# 3. E1：按锁定机位重烘焙三维搬运工（Beauty + 0-AA Foot-ID + 周期24 + 人工注滑）
blender --background --python exp_harbor_e1/scripts/build_e1_worker_rebake.py

# 4. E1：独立像素检测器（10 组工况 + 人工注滑盲检）与视频/图板/离线 WebP 拼片生成
python3 exp_harbor_e1/scripts/verify_e1_feet.py
python3 exp_harbor_e1/scripts/encode_and_boards_e1.py

# 5. 离线复看页 32 项浏览器断言 + 720p/1080p 三片 1.0x 原速回放验收
python3 exp_harbor_e1/scripts/verify_e1_app_and_playback.py
```
