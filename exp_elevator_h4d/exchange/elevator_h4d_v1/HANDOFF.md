# 《星火》04 · 实时 3D ｜ H4d 交接指南（HANDOFF）

## 一、一句话交接摘要

- **实验结论**：**保留 `RingAuto`（H4c 标准结构档 B `1.0×`，固定叠加于 H4b Mode C）**。
  - 在主运镜 `3.6–5.8 s` 与诊断近景 `cam_diag_closeup @ t=4.8 s` 中，单件结构贴图明显提升赤道中缝、内孔壁面、导轨鞍座与外侧陶瓷台阶的机械立体感，同时降低环暗部 `<8` 级死黑像素 **`-88.2%`**，且全部 7 类保护区（导引灯、车体、导轨、桁架、外甲、主缆、星球）严格 **`0 px` 越界**。
  - 全部 9 枚连接环共用 **Texture Unit 8** 上的唯一 `WebGLTexture` 句柄（`322,516 B` / `5.33 MB` 含 Mipmap），按环透视投影外径占画高比在既有 80 B 实例属性 `aInstMeta.w` 中独立传递权重，**`+0` 新增网格绘制调用、`+0 B` 实例缓冲增量、初始远景 `0 B` 惰性延迟下载**。
- **冻结交接包**：[`exchange/elevator_h4d_v1/`](./exchange/elevator_h4d_v1/)（`freeze.json` 严格排除自身，已在隔离干净目录验证 `file://` 纯离线打开零报错、零 404）。

---

## 二、审片与运行入口（明确区分离线自包含与实时上游依赖）

### 1. 纯离线审片页（自包含，可复制到任意干净目录直接打开）
无需任何上游目录、无需网络，直接复制整个 `exp_elevator_h4d/exchange/elevator_h4d_v1/` 到任意目录后打开 `review_page.html`（或用本地静态服务打开）：
```bash
python3 -m http.server 8151 --directory exp_elevator_h4d/exchange/elevator_h4d_v1
# 本地浏览器打开 http://127.0.0.1:8151/review_page.html
```
- 内含：结论与取舍总览、1080p/多环交互式 **Off \| Auto 卷帘对比**、4 张审片拼板、3 支 720p@30fps H.264 局部短片、9 环权重表、严格串行基准表与依赖恢复说明。

### 2. 实时交互式 WebGL2 十节试玩页面（须从仓库根目录启动，复用只读上游）
`exp_elevator_h4d/web/index.html` 严格零复制复用上游只读资产：
- **同分支已有目录**（随父提交 `cf17f76a` 存在）：`exp_elevator_h4/`、`exp_elevator_h4b/`；
- **需从固定提交只读恢复的跨分支依赖**（`exp_elevator_h4c` @ `c73b071fcded3661580b9f635198a4b949b66d66`，严禁复制到 `exp_elevator_h4d/` 或提交进本分支）：
  ```bash
  # 在仓库根目录外恢复只读 H4c 资产（不污染 git status）
  git fetch origin exp/elevator-h4c
  mkdir -p ../upstream_refs/h4c_c73b071
  git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071

  # 启动 H4d 多挂载静态服务（端口 8150）
  python3 exp_elevator_h4d/web/serve.py --port 8150 --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c
  # 本地浏览器打开 http://127.0.0.1:8150/exp_elevator_h4d/web/index.html
  ```
- 若未提供 `--h4c-dir` 且仓库根目录无 `exp_elevator_h4c/`，页面仍可正常运行并按契约静默回退至 `RingOff`（与 H4b 比特一致），并在 HUD 中显示 `fallback_missing` 状态。
- 交互快捷键：`Space` 一键在 `RingAuto / RingOn ↔ RingOff` 间原地盲切；HUD 独立分列 **组 1（H4b Mode C 几何与阴影）** 与 **组 2（H4c Tier B 环结构材质 + 实时 9 环权重表）**。

---

## 三、固定上游依赖与校验清单（所有上游只读）

| 上游来源 | 固定提交 SHA | 关键读取文件 | 字节数 | SHA-256 | 约束 |
|---|---|---|---:|---|---|
| **H4 母件** | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | `exp_elevator_h4/assets/meshes/coupling_ring.glb`（及 H4b 引用的其余 13 项母件/贴图） | 796,040 | `6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65` | 只读；运行时校验 SHA-256，严禁改模/UV 或给缩孔反例贴图 |
| **H4b 十节主工程** | `cf17f76a196b02902dd302636d5f070f745d43f7` | `exp_elevator_h4b/elevator_h4b_spec.json`, `assets/instance_table_10seg.json`, `web/js/elevator_h4b_{math,loader,renderer}.js`, F1/F3 着色器, `deliverables/h4b_qa_report.json` | 见 `elevator_h4d_spec.json` | 27 项总检全过 | 只读；保留 `cam_scale_tracking_10s`、Y 轴、十节、时钟与 Mode C |
| **H4c 单环结构层** | `c73b071fcded3661580b9f635198a4b949b66d66` | `exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png`（及 `RING_STRUCT_SPEC.md`, `bake_manifest.json`, `f1/f3_h4c_ring.frag.glsl`） | 322,516 | `112873dd1d7ab0f0a3846ed50958971b631d6a077c147757871857b75d0a6d99` | 只读；**严禁选用 `coupling_ring_fail_climber_shadow_1024.png`**（`serve.py` 硬返 HTTP `403`） |

---

## 四、全流程复现命令（在仓库根目录执行）

```bash
# 1. 核验全部 27 项固定上游 SHA-256、零复制政策与按环投影权重数学模型
python3 exp_elevator_h4d/tools/verify_h4d_inputs.py \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c

# 2. 运行 Stage 1（6 代表帧 Off/Auto + 诊断镜 t=4.8 四格 + 1080p + 多环仰视 + 分区掩码审计）
python3 exp_elevator_h4d/tools/run_h4d_eval.py --phase stage1 --strength 1.0 \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c

# 3. 运行 Stage 2（功能回归、正反拖动、换光、F1、seg_5 换甲、回退护栏、CE-D1 与 5 组同序列串行基准）
python3 exp_elevator_h4d/tools/run_h4d_eval.py --phase stage2_checks --strength 1.0 \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c
python3 exp_elevator_h4d/tools/run_h4d_eval.py --phase stage2_bench --strength 1.0 \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c

# 4. 录制 3.6-5.8 s 穿环小片（纯净 Auto + Off|Auto 分屏）与 2.6-3.8 s 阈值平滑短段 + PyAV 解码核验
python3 exp_elevator_h4d/tools/capture_h4d_clips.py --clip crossing --strength 1.0 \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c
python3 exp_elevator_h4d/tools/capture_h4d_clips.py --clip threshold --strength 1.0 \
  --h4c-dir ../upstream_refs/h4c_c73b071/exp_elevator_h4c

# 5. 生成 4 张拼板、离线审片页、freeze.json(+sha256) 并在隔离 /tmp 干净目录无头实测打开
python3 exp_elevator_h4d/tools/build_h4d_boards_and_freeze.py --verify-clean-dir
```

---

## 五、文件读取范围说明（干净目录 vs 实验根目录）

- **完全自包含于 `exchange/elevator_h4d_v1/`（可独立拷贝到任意干净目录打开）**：`review_page.html`、`media/*`（4 张拼板、关键 1080p/720p 代表帧、3 支 MP4 短片）、`reports/*`、`spec/elevator_h4d_spec.json`、`tools/*.py`、`REPORT.md`、`HANDOFF.md`、`freeze.json`、`freeze.json.sha256`。
- **须在仓库根目录配合只读上游运行的实时 WebGL2 文件**：`exp_elevator_h4d/web/*`（运行时读取 `../exp_elevator_h4b/elevator_h4b_spec.json`、`../exp_elevator_h4b/web/js/*`、`../exp_elevator_h4/assets/*` 以及经 `--h4c-dir` 挂载的 `exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png`）。

---

## 六、未测项与范围约束

- **未测项**：真实硬件 GPU 实时帧率与显存带宽（**未测**）；Firefox / Safari 等非 Chromium 浏览器（**未测**）；真人视觉与运镜签收（**待真人反馈**）。
- **严格隔离**：仅新增 `exp_elevator_h4d/`，未修改 `exp_elevator_h4/`、`exp_elevator_h4b/`、`exp_elevator_h4c/`、任何玩法代码或其他分支。
