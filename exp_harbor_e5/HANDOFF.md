# E5 → 原对话一（E3 / 主合成管线）交接说明 · `worker_e5_v1`

- **交接目录**：`exp_harbor_e5/exchange/worker_e5_v1/`
- **冻结状态**：`FROZEN_FOR_HANDOFF`（`version: "worker_e5_v1"`，共 `1,206` 个冻结文件，不含 `freeze.json` 自身）
- **`freeze.json` 校验哈希（SHA-256）**：`793b5b849f1da15fb8f0ba77d4083f8a26cae8a6c855713eef078bf682a8cc4d`
- **关键工程源文件**：
  - 完整 Blender 工程：`exp_harbor_e5/scene/scene_e5_worker.blend`（含未改动的 26 骨 `E2_WorkerRig`、17 件 `E5_Base_*` 与 7 件 `E5_Mod_*`）
  - 可移植模块化网格：`exp_harbor_e5/exchange/worker_e5_v1/scene/worker_e5_modular.glb`（`493,284 B`）

---

## 1. 上游版本与坐标/帧号/深度/颜色/预乘约定

| 约定项 | 锁定参数 |
|---|---|
| 固定输入版本 | `e2_v1 @ 9dfab15` / `plate_v1 @ a042c28` / `harbor_final_v1 @ 9901620`（三份上游 `freeze.json` SHA-256 均已写入 `freeze.json`） |
| 相机与坐标系 | `Cam_E0_Work`，35 mm 焦距，`1344 × 756`，单位米（m），右手 Z 向上，像素原点左上角 |
| 帧号映射 | `f000..f239`（24 fps，10.0 秒，与 E2/E3 帧号 `1:1` 严格对齐，零重定时） |
| 颜色与 Alpha | **8 位非预乘（Straight）sRGB RGBA PNG**（IEC 61966-2-1），4-spp Blackman-Harris，`+0.25 px` Cycles ROI 边界补偿；合成前须逐像素转线性 Rec.709，后至前（或前至后）线性 Over 混合，仅在最终输出做单次 sRGB 编码（禁止在 sRGB 域直接混合或二次预乘） |
| 深度与 ID 编码 | 相机空间线性深度 $Z_{\text{cam}}$（米），步进 `0.003 m / unit`，`0` 表示无效，0-AA；`worker_rg16_id/` 编码为 `R = u16 >> 8`、`G = u16 & 0xff`、`B = pass_index`、`A = 255`；`pass_index` 含义：`101`=身体与服饰、`102/103`=左足跟/前掌、`104/105`=右足跟/前掌、`106/107`=左手掌/右手掌 |
| 深度遮挡与边缘膨胀 | 与 E3 完全一致：对有效 Alpha 边缘执行 2 轮 8 邻域最小有效深度膨胀（`fill_aa_edge_depth`），静态遮挡容差 `depth_eps_m = 0.008 m`（`z_eff <= z_static + 0.008` 判定可见） |
| T3 太阳投影（投影层与生成器并交） | 1) 紧凑 8 位灰度投影 Alpha：`deck_A_T3_alpha/f000..239.png`（ROI `[595, 347, 477, 133]`，共 `485 KiB`），在线性 Rec.709 空间仅对 `receiver_deck.png & ~static_shadow_mask.png` 像素执行 `deck_lin = plate_lin * (1 - shd_a) + [0.022, 0.017, 0.012] * shd_a`；<br>2) 若旧版 E3 管线需要预烘焙 RGB 补丁，直接运行 `scripts/composite_e5_A_T3.py` 即可 1:1 再生全套 240 帧 `477×133` RGB `deck_A_T3` 补丁 |

---

## 2. 替换 E3 原搬运工的精确映射（禁止只换颜色！）

> **严禁仅替换 `worker_rgba` 而沿用旧 E3 深度或旧 `workerRoi`！** 实测（失败例 #2）表明仅换颜色会导致 `f198` 有 `84 px`（`f120` `86 px`）新剪影缺失有效深度，且甲板残留 E3 旧宽裙筒幽灵影（`385 px` 差值 `>= 5`）。

| E3 原路径 / 字段 | 替换为 `worker_e5_v1` 对应项 | 备注 |
|---|---|---|
| `layers/foreground_e3/worker_draped_rgba/f{NNN}.png` | `worker_rgba/f{NNN}.png` | 240 帧直替（Straight sRGB RGBA） |
| `data/rg16_depth/worker/f{NNN}.png` | `worker_rg16_id/f{NNN}.png` | 240 帧直替（0-AA RG16+ID） |
| `e2_v1` 兼容深度与 ID（如需） | `worker_depth_m_u16/f{NNN}.png` & `worker_id/f{NNN}.png` | 240 帧 uint16 深度 + uint8 ID |
| `e3_replay_bundle.js` 中 `frames[f].workerRoi` | `worker_e5_manifest.json` 中 `frames[k].workerRoi` | **必须同步更新每帧 ROI** |
| `layers/e3_replay/deck_A_T3/f{NNN}.png` | `deck_A_T3_alpha/f{NNN}.png`（线性公式混合）或用 `scripts/composite_e5_A_T3.py` 再生 RGB | 保持木板接收面外差值 `0 px` |

---

## 3. 空目录确定性复现命令（已实测 0 像素差）

```bash
# 在任意空输出目录复现指定帧（需本地可读取只读的 exp_harbor_e2/scene/scene_e2.blend）：
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_harbor_e5/exchange/worker_e5_v1/scripts/render_e5_worker_layers.py -- \
  --e2-blend /path/to/exp_harbor_e2/scene/scene_e2.blend \
  --out-dir /tmp/repro_e5 \
  --tag e5_f1 \
  --shading-mode f1_painterly \
  --frames 30,120,130,136,156
```
实测与冻结 `exchange/worker_e5_v1/` 逐像素最大差 = **`0`**（覆盖 `RGBA / RG16+ID / depth_m_u16 / id` 全部四通道）。
