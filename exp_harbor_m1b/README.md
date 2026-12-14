# exp_harbor_m1b · M1b 作业镜头三拱桥局部补绘与双镜空间统一

本实验回答核心问题：**从回望镜头 `Cam_M1_Lookback` 切回作业镜头 `Cam_E0_Work` 时，三拱桥墩应该在哪里，以及两个镜头能否以同一套静态空间交付。**

- **最终结论**：**采纳局部补绘（`work_bridge_plate.png`）**，并配套原画一键切回开关（`orig_plate.png`）。
- **核心实测**：三拱桥及桥后内河港在 `Cam_E0_Work` 实际缺失可见 `19.86%`（`y ≤ 307`）；货船入港 `f000–f092` 最小 3D 净空 `9.717 m`（`0` 穿模）；单次局部补绘掩膜外及 `waterRoi/deckRoi`/前景石岸木栈桥 **`0 LSB`** 改动；E6 成片 B 全部动层 **100% 直接复用、零重渲零重烘**。

## 目录导览

- `REPORT.md` — 完整中文实验报告（画面判断先行，后列技术证据、自动生成 15 锚点表、可检错误反例、浏览器实测与成本账单）
- `HANDOFF.md` — 给 01（E6 成片 B）与 02 组的逐层接入清单及全套可复跑命令
- `exchange/work_bridge_m1b_v1/` — 冻结交接目录及 `freeze.json`（34 文件，含静态通道、补绘包、统一元数据与脚本）
- `replay/index.html` — 离线交互审片台（E6 B 修前/修后抽帧、`T` 键原画/补绘瞬切、反例演示、M1 同版旧动作往返同步、`C13/C01` 只读门控、`F` 键纯画面、1.0× 视频）
- `movies/` — 无标记 24 fps 审片 MP4：
  - `m1b_roundtrip_old_motion_1080p.mp4` / `720p.mp4`（严格使用 M1 同版旧动作）
  - `m1b_e6_B_patched_work_1080p.mp4`（E6 成片 B 跑在补绘清底上）
- `qa/boards/` — 6 张全流程审片证明板（Step 1 修正俯视图、3× 锚点核验、双镜叠线、Step 2 实裁诊断、Step 3 补绘放大、Step 4 E6 B 对照与水波爬石反例、Step 5 Chromium 验收）
- `scripts/` — 全套无硬编码绝对路径重建、验收与 HTTP 206 服务脚本

## 快速启动离线审片台

```bash
/usr/bin/python3 exp_harbor_m1b/scripts/serve_replay.py --root . --port 8793
# 打开 http://127.0.0.1:8793/exp_harbor_m1b/replay/index.html
```

## 未测项提醒

- 真机目标硬件 GPU 帧率：**未测**（当前为 Headless Chromium SwiftShader 软件合成与 1080p HTTP 206 视频解码实测）。
- 尚未联调 01 并行中的 M2 新回望动作及 02 湿石岸材质；未覆盖 `C02–C12` 中间施工态。
