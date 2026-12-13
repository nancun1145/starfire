# 实验 E 第一轮（E0 + E1）制作成本、环境与性能分列

## 1. 实际运行环境

- **主机**：Linux 云虚拟机（Ubuntu 24.04），Intel Xeon CPU @ 2.30 GHz（2 核 CPU），7.8 GiB 内存，无独立 GPU。
- **三维与渲染**：Blender `4.0.2+dfsg-1ubuntu8`（官方 Ubuntu 仓库安装，免费开源；Cycles CPU 离线渲染，内置 NumPy `1.26.4`）。
- **浏览器与视频**：Google Chrome `158.0.8127.36`（Playwright 无头模式 + ANGLE SwiftShader），Node.js `v22.23.5`，Python `3.12.16`（Pillow `13.0.0`、PyAV `19.0.2` / libx264）。
- **未测环境**：未测试桌面独立 GPU、移动端 GPU 或正式游戏引擎实时帧率。

## 2. 外部生成与付费成本边界

| 成本项 | 数量 | 说明 |
|---|---:|---|
| 新增 AI 生图 | **0** | 严格零生图，未为任何机位生成正式油画 |
| 新增付费服务 / API | **0** | 全部基于本地开源工具链完成 |
| 外传私有素材 | **0** | 全部文件仅在本地只读隔离处理 |
| 整景重绘 / 整景三维 | **0** | 仅建栈桥与泊位局部白模并复用真实 `hero_ship_lod.glb` |
| 主线仓库改动 / 合并 | **0** | 仅写入 `exp_harbor_e1/`；按用户指令归档至独立分支 `exp/harbor-e1`，`main` 零改动未合并 |

## 3. 耗时统计（离线渲染、离线编码与回放检验严格分列）

> **重要说明**：下表中的 Blender Cycles 离线渲染耗时与 PyAV 24 fps 离线编码耗时均属于**离线制作管线耗时**；HTML5 `<video>` 原速（1.0×）回放检验仅证明离线成片在 720p/1080p 视口可无坏帧按原速播放，**绝不代表游戏实时渲染帧率（FPS）**。

### A. 输入锁定与状态门控
| 步骤 | 脚本 | 耗时 | 产物 / 结果 |
|---|---|---:|---|
| 30 份只读资产复制与哈希锁 | `scripts/stage_inputs.py` | `< 2 s` | `records/inputs.json`、`data/e1_samples.json` |
| 强化 D 门控 + 3 项 C13 反例 | `scripts/verify_state_gate.js` | `< 1 s` | 67/67 断言通过，`records/state_gate_qa.json` |

### B. 离线三维渲染耗时（Blender 4.0.2 Cycles CPU，1344 × 756）
| 渲染项 | 采样与方式 | 总耗时 | 均帧耗时 |
|---|---|---:|---:|
| E0 静态 6 通道预烘（净底 / 靠泊船 / 原始深度·法线·ID） | 8 spp 美术 + 0-AA 几何 | `25.05 s` | `10.64 / 10.84 / 3.57 s` |
| E0 240 帧白模 + 真船序列 | 4 spp，border-ROI（接缝 ≤ 3/255） | `680.50 s` | `2.84 s/帧`（靠泊前 `3.86 s/f`，靠泊后 `2.11 s/f`） |
| E0 15 帧全画幅去箱差分（含/无箱 + 无遮挡） | 4 spp 全画幅 | `110.47 s` | `7.36 s/帧` |
| E1 静态背景预烘（3 通道） | 4 spp | `19.20 s` | — |
| E1 240 帧重烘焙人物 Beauty | 4 spp，border-ROI | `539.03 s` | `2.25 s/帧` |
| E1 240 帧 0-AA 左右脚跟/前掌独立 ID | 1 spp，0-AA，深度遮挡 | `184.31 s` | `0.77 s/帧` |
| E1 周期 24 帧循环接缝测试（25 Beauty + 25 Foot-ID） | 4 spp + 1 spp 0-AA | `61.82 s` | — |
| E1 人工注滑自检实烘（14 Beauty + 14 Foot-ID） | 4 spp + 1 spp 0-AA | `75.41 s` | — |
| **离线三维渲染小计** | — | **`1,695.79 s`**（约 28.3 分钟） | — |

### C. 离线检测、视频编码与图板合成（非实时渲染）
| 步骤 | 脚本 | 总耗时 | 均帧 / 产出 |
|---|---|---:|---|
| E0 PyAV H.264 编码（240 帧，1344×756，CRF 18） | `scripts/encode_and_boards_e0.py` | `15.22 s` | `63.4 ms/帧`，`1.17 MB` |
| E1 独立脚部检测器（全部 10 组工况 + 人工注滑盲检） | `scripts/verify_e1_feet.py` | `5.11 s` | `records/e1_foot_metrics.json` & `e1_fault_injection.json` |
| E1 无标记成片 PyAV 编码（240 帧，CRF 18） | `scripts/encode_and_boards_e1.py` | `17.03 s` | `70.9 ms/帧`，`1.19 MB` |
| E1 并排对照成片 PyAV 编码（240 帧，CRF 18） | `scripts/encode_and_boards_e1.py` | `38.70 s` | `161.2 ms/帧`，`2.42 MB` |
| E1 3 张对比证据板 + 离线 WebP ROI 拼片（2.29 MB） | `scripts/encode_and_boards_e1.py` | `16.90 s` | `shots/e1_*.png` + `data/e1_web_frames/` |

### D. 离线复看页 Chrome QA 与 1.0× 原速视频回放
- Chrome 32 项自动化断言 + 5 张 720p/1080p 截图 + 6 次 10 秒视频 1.0× 原速实播（3 片 × 2 视口 = 60 秒纯播放时间）：详见 `records/app_qa.json` 与 `records/playback_qa.json`（均 0 坏帧、0 报错、0 外链）。
