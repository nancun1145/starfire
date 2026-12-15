# M3b 河港分层回放减负 · 交接说明（HANDOFF）

## 1. 固定输入与只读上游依赖

- **父提交（固定只读）**：`55e01c79e48a570c1396add3c42a07bddcfd76d3`（分支 `exp/harbor-m3`）
- **上游 M3 清单核验**：`exp_harbor_m3/exchange/harbor_m3_v1/freeze.json`（SHA-256：`b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516`，49/49 文件校验通过）
- **本轮分支与新增目录**：分支 `exp/harbor-m3b`，仅新增 `exp_harbor_m3b/`，不触碰 `exp_harbor_m3/` 及任何历史实验目录。

### 哪些文件必须从实验根目录或上游读取（重要）
本交接包 `exp_harbor_m3b/exchange/harbor_m3b_v1/` **不复制**大体积运行素材，以防仓库膨胀。**仅拷贝 `exchange/harbor_m3b_v1/` 无法独立播放**，运行时必须具备以下两处相对路径依赖：

| 依赖目录 / 文件 | 位置（相对仓库根） | 用途 | 缺失时行为 |
|---|---|---|---|
| **上游 M3 运行层散图 PNG** | `exp_harbor_m3/layers/runtime/` | Mode A 基线、Mode B 散图加载、Mode C 异常自动回退数据源 | 必需（从固定提交 `55e01c79e48a570c1396add3c42a07bddcfd76d3` 检出恢复） |
| **上游 M3 原 10 秒 720p MP4** | `exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4` | 审片页右上角 `M3 720p 原片` 直接引用（未重新编码） | 仅影响 MP4 预览按钮，不影响实时分层播放 |
| **M3b 无损小包（Mode C）** | `exp_harbor_m3b/packs_c/`（18 个 `.m3pack`，`41.262 MiB`） | Mode C 默认高速随机寻址小包数据源 | 可选：缺失时 Mode C 自动透明回退到上游散图 PNG（`0 LSB` 无损，`0` 页面异常）；也可通过 `step3_build_lossless_pack_c.py` 在 `~0.5 s` 内无损重建 |

## 2. 审片入口与 URL 参数

在仓库根目录启动任意静态 HTTP 服务即可打开审片页：

```bash
python3 -m http.server 8000
```

浏览器打开：
- **默认审片入口（推荐 Mode C，含 A / B / C 实时切换）**：`http://127.0.0.1:8000/exp_harbor_m3b/replay/index.html`
- **常用 URL 调试参数**：
  - `?mode=C|B|A`：指定初始档位（默认 `C`；`B` 为纯生命周期滑窗零重复存储档；`A` 为原 M3 无界基线）
  - `?renderer=canvas2d|webgl2`：切换渲染后端（默认 `canvas2d`）
  - `?cam=Cam_E0_Work|Cam_M1_Lookback&frame=111`：指定初始机位与世界帧（支持 `f060–164` 及段外 `f000/030/204/239`）
  - `?budgetMiB=76`：设置解码内存硬上限（默认 `76 MiB`）
  - `?sample=C01_river_locked_s0`：打开未建阻断状态（零画面闪现、零预取、`simDispatch=0`）
  - `?prefetch=0`：关闭跨镜与前瞻预取（用于复现反例）
  - `?packBase=../missing_packs_404/`：触发并验证 Mode C 404 自动回退到散图

> 快捷键：`[1]` 作业镜、`[2]` 回望镜、`[C]` 同帧换镜、`[Space]` 24fps 播放/暂停、`[←/→]` 单帧步进、`[F]` 纯画模式。

## 3. 完整复现命令（从仓库根目录执行）

```bash
# 0. 上游 M3 核验 + 105f/109f 冗余与水面占比审计 + 规范资源索引生成
python3 exp_harbor_m3b/scripts/step0_audit_m3_layers_and_redundancy.py

# 1. 同机原 M3（基线 A）分阶段耗时拆解（不修改 exp_harbor_m3/）
python3 exp_harbor_m3b/scripts/step1_profile_baseline_a.py

# 2. A vs B 无损一致性、C01 零预取、迟到解码反盖回、冷热 3× 路线与三轮常驻基准
python3 exp_harbor_m3b/scripts/step2_benchmark_ab_and_verify.py

# 3a. 无损拼接生成 18 个 M3PK v1 小包与索引（~0.5 s）
python3 exp_harbor_m3b/scripts/step3_build_lossless_pack_c.py

# 3b. Mode C 无损校验、404 自动回退、冷热 3× 基准与 Mode B Stride-1 动船预算扫描
python3 exp_harbor_m3b/scripts/step3_eval_pack_c_and_budget.py

# 4. 冻结交接包 freeze.json 并在独立干净目录中实开校验
python3 exp_harbor_m3b/scripts/step4_freeze_m3b_handoff.py
```

## 4. 坐标、色彩与格式约定

- **坐标系、画幅与帧率**：右手系 Z-up（米），`1344 × 756`，`24 fps`，连续段 `f060–164`（105 帧），段外抽样 `f000 / f030 / f204 / f239`，主剪辑切镜帧 `f116`（切回望）、`f138`（切作业），落箱事件帧 `f136`（单次运输计数 `1`，重播复位，`simDispatch = 0`）。
- **色彩与深度**：彩层为 8-bit `sRGB` 直通 Alpha（合成在线性空间执行，输出经 sRGB LUT 编码）；深度层 `*_rg16.png` 采用 `depth_m = ((R << 8) | G) * 0.003 m`（`depthStepM = 0.003 m`，上限 `196.605 m`，`0 = ∞`，`B = 对象 ID`），WebGL2 与 Canvas2D 使用同一 `ZTOL = 0.008 m` 与边缘深度补洞规则（Work `4-neighbor`，Lookback `8-neighbor`）。
- **`M3PK` v1 无损小包格式**：`4 B` 魔数 `"M3PK"` + `4 B` 小端无符号头长度 `hdrLen` + `hdrLen B` UTF-8 JSON 条目表（含每个原始 PNG 的相对路径、偏移、字节数、SHA-256）+ 原始无改动 PNG 字节流直连。运行时以 `Uint8Array.subarray()` 零拷贝切片送入浏览器原生解码器。

## 5. 交接包目录结构（`exp_harbor_m3b/exchange/harbor_m3b_v1/`）

- `meta/`：资源规范索引、小包索引、Step 0–3 全部实测 QA JSON
- `replay/`：离线审片页 `index.html`、`m3b_engine.js`、`m3b_asset_index.js`、`m3b_pack_c_index.js`、`state_gate_e2.js`
- `scripts/`：全部 6 个可复现构建、评测与冻结脚本
- `qa_boards/`：A/B 与 A/B/C 横向对比总结板 PNG
- `qa_screenshots/`：Mode B / Mode C 与 C01 阻断实截 PNG（5 张）
- `docs/`：`REPORT.md`、`HANDOFF.md`、`README.md` 副本
- `freeze.json`：固定输入、依赖恢复说明、坐标色彩约定、全部交接文件相对路径、用途、字节数与 SHA-256（清单排除自身）
