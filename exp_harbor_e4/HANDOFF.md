# 《星火》实验 E4 交接规范与 E5 四态合片接口（HANDOFF）

- **冻结交换包**：`exp_harbor_e4/exchange/water_v1/freeze.json`（58 项核心文件）
- **冻结清单 SHA-256**：`f34ac6f8d4c95a43dd59e5b0066b54cf02f25616f0da0ce9c0a6d71479d0d14c`
- **父版本基线**：E3 `exp/harbor-e3 @ 9901620953a02327b86d47400652cd495a568bad`（正式对照档为 `A_T3`）
- **当前推送状态**：已按用户明确授权以非强推方式推送至独立分支 `exp/harbor-e4`（同套本地归档为 `exp_harbor_e4_v1.zip`）。

---

## 1. 单层水面接触接入协议（游戏与后续合片统一标准）

| 字段 | 规范值 |
|---|---|
| 新增图层数 | **1 层**（`layers/e4_replay/water_V2_rgba/f000..f239.png`；游戏实机按进港去重仅需 `f000..f092` 共 93 帧 + 泊定态 `f092` 配轻量水波微扰） |
| 贴片尺寸与左上角 ROI | `520 × 420`，左上角偏移 `x0 = 210, y0 = 320`（位于原生 `1344 × 756` 画布内） |
| 像素格式与 Alpha 规则 | 8 位 **Straight Alpha（直通 Alpha）RGBA**；非水域及无贡献像素严格为 `(0, 0, 0, 0)` |
| 色彩空间与混合公式 | IEC 61966-2-1 逆 sRGB → 线性 Rec.709：`P_water_lin = C_water_lin * a + P_plate_lin * (1 - a)`，**仅写入 `plate_v1/water.png > 127` 像素**；动态前景（船/人/箱）按 E3 逐像素深度 `F_premult + (1 - α_fg) * P_water_lin` 叠在其上，末尾统一一次 sRGB 编码 |
| 深度与近桩遮挡 | 静态水掩码已天然挖空近侧木桩（`5,650 px`）与栈桥；动态真船与货箱/工人沿用 E3 `RG16+ID`（`0.003 m`，`zTol = 0.008 m`），保证近桩同时遮住真船与倒影 |
| 船移走同步清除规则 | 运行时 E4 水面层可见性必须绑定船体存在状态：`waterVisible = enableE4Water && shipPresent`；一旦船被隐藏或离港，同步置 0，回退至干净油画/基线（实测 `0 diff px`） |

---

## 2. 收到 E5 后的独立合片目录四态开关契约（防双影冲突）

由于原对话三正在并行制作 E5 人物，本项先独立交付。待收到 E5 资产后，将在**独立合片目录**（不覆盖 `exp_harbor_e3/`、`exp_harbor_e4/` 或 E5 目录）按以下四态无冲突合片：

| 开关状态 | 水面域（`water.png`，`791,615 px`） | 木板影接收域（`receiver_deck.png`，`24,001 px`） | 前景人物层 | 防双影硬规则 |
|---|---|---|---|---|
| **1. `E3`（旧基线）** | 原画 `plate.png`（E4 关） | E3 `deck_A_T3`（仅 1 次） | E3 代理工人 | 无新增层 |
| **2. `仅 E4`** | `plate.png` + E4 `water_V2_rgba` | E3 `deck_A_T3`（仅 1 次） | E3 代理工人 | `water.png ∩ receiver_deck.png = 0 px` |
| **3. `仅 E5`** | 原画 `plate.png`（E4 关） | **仅使用 E5 新人物木板影（关 E3 `deck_A_T3`）** | E5 新人物 | 严禁同时开启 E3 与 E5 木板影 |
| **4. `E4 + E5`（合用）** | `plate.png` + E4 `water_V2_rgba` | **仅使用 E5 新人物木板影（关 E3 `deck_A_T3`）** | E5 新人物 | E4 限水域、E5 限木板与前景，像素域交集 **`0 px`**，天然零双影 |

> 当前 `exp_harbor_e4/replay/index.html` 已内置上述四态面板与域隔离说明（`E5` 尚未收到，先以占位说明标注）。

---

## 3. 关键源文件与复现入口

- `scripts/step0_audit_inputs_and_water.py`：上游 SHA-256 锁校验、静态水域/近桩/岸距缓存。
- `scripts/step1_render_water_passes.py`：Blender 4.0.2 Cycles 精确 3D 镜像相机（`Cam_E0_Mirror`）、高度、3 半径水际 AO 与软主光遮挡通道。
- `scripts/step2_composite_water_and_eval.py`：E3 `A_T3` 统一线性合成、`V0/V1/V2/V2_ao_only/V3_wake` 评估、零泄漏硬断言与独立透明 `RGBA8` 导出。
- `scripts/step3_encode_videos_and_boards.py`：19 路无标记 MP4 编码（标明精确缩放比）、4 张中文质检画板与 3 张失败例导出。
- `scripts/build_e4_replay_assets.py`：自包含审片包构建与原始/运行时下载体积实测。
- `scripts/verify_e4_replay_browser.py`：真实无头 Chromium 720p/1080p 独立交付目录自动化验收。
- `scripts/build_e4_exchange_and_zip.py`：依赖锁、零本机路径审计、`exchange/water_v1/freeze.json` 冻结与 ZIP 打包。
