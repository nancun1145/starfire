# 《星火》06 H2 实装比较 — 交接、回退与 07 配对说明（HANDOFF）

> [!IMPORTANT]
> 本目录的正式交接包位于 **`exp_orbit_h2_compare/exchange/h2_eval_v1/`**，附 `freeze.json` 及 `freeze.json.sha256`。
> **严格分发合规**：`R_transfer` 与 `G_cleaned` 因衍生自混元外部生成且分发许可未知，**仅在内部评测环境生成对照渲染图**，其 `.glb` 与纹理文件**未复制、未打包、未纳入 `exchange/h2_eval_v1/` 与可下载 ZIP**。

---

## 一、给下游与线上集成的一键回退方案（`R_manual` ↔ `P`）

1. **推荐采用**：**`R_manual`**（严格复用 03 `P` 的 592 面原始网格、索引、UV0、接口与变换矩阵 `T(0,0,+126 m)`，仅替换 6 张洁净许可的程序化 1024 PBR 贴图：`r_manual_ceramic_*` 与 `r_manual_graphite_*`，保留 `mat_cowl_beacon`）。
   - 相比 `P`：**+0 三角面、+0 绘制调用、+0.0% 帧时**，1080p 主镜头与特写均显著提升辨识度与油画质感。
2. **零风险一键回退至 `P`**：
   - 详见 `exchange/h2_eval_v1/fallback_to_P_config.json`。
   - 运行时仅需设置 `cowlCandidate = 'P'`（或以 `?candidate=P&shader=f3&cam=camera_A&sun=sun_default` 启动 `web/index.html`），无需重新加载几何，单帧内即可无缝回退至 03 `cowl_v1/cowl.glb`（SHA-256 `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`）。
3. **挂载变换铁律（防止双重平移）**：
   - 03 `cowl_v1/cowl.glb` 与 04 `candidates_v1/*.glb` 顶点均位于局部 `z ∈ [0.0, 32.0] m` 且节点变换为单位阵，挂载到 `hub_fixed_spine` 时**只允许施加一次 `T(0, 0, +126.0 m)`**（站体 `z ∈ [126.0, 158.0] m`）。若场景父节点已在 `z=+126 m`，切勿再叠加平移（本轮已注入反例 `bugCowlDoubleTranslate` 与 `verify_mounted_station.py` 自动拦截）。
4. **性能分级开关（供真机 GPU 调优）**：
   - **默认画质**：`shaderMode = 'f3'`（F1 + 选择性物体空间 F3）+ `ringMode = 'full'`（LOD0，28,080 tris，32 draws）。
   - **低配/省电档**：切 `shaderMode = 'f1'`（软渲帧时再降 **42%**）和/或 `ringMode = 'lod1'`（旋转环减面 73.9%，整站 12,852 tris，软渲再降 **25%**）。
   - **生产上线前必做工程项**：(a) 跨 GLB 共享基础 PBR 纹理池化（将当前未池化 `361.51 MB` 上界降至 `~68 MB` 未压缩 / KTX2 压缩 `~17–22 MB`）；(b) 在目标真机 GPU 补跑 720p/1080p 帧时分位数。

---

## 二、给 07（H3 离线/混合路线）的配对输入与重点复核清单

当前仓库尚无 07 分支。已通过 **`paired_input.json`**（同时镜像于 `exchange/h2_eval_v1/paired_input.json`）完整锁定 06↔07 配对口径，**完全沿用 03 交给 07 的原始参数，无偏离**：

- **固定外甲原件**：`P`（`cowl_v1/cowl.glb`，SHA-256 `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`），不引入本轮多视图新回件。
- **固定整站与基线**：
  - `exp/orbit-station-h1` @ `ffa143041e01e9a947411b73df37603da393df59`（`station_spec.json` SHA-256 `6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b`）
  - `exp/orbit-h2a` @ `443d8d039347bc47b483b5efac0e88765240a850`（`station_v1/freeze.json` SHA-256 `c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382`；`cowl_v1/freeze.json` SHA-256 `6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397`）
  - `exp/orbit-h2b` @ `fe8a59e480ac133b9f795b15b197887a2cad8368`（`candidates_v1/freeze.json` SHA-256 `71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e`）
  - `exp/f-ship-npr` @ `feb35f8dfa5db649a8402b25a6bc08c353e6e18b`（迁移 F1/F3 着色器，无任何铁路/枕木/道岔残余）
- **锁定机位/光/曝光/时钟**：Camera A / B（`vfov=37.8°`），`sun_default` & `sun_relight_stress`，主曝光 `1.00`（固定层换光校验锁曝光 `1.12`），`F1+F3`（`strokeStrength=0.90, strokeScale=0.026, normalStrength=1.35`），10.0 s / 30 fps / 300 帧（`t=10.0s` 回环探针，母星 `rotY=0.16, uTime=0.0`）。
- **建议 07 优先复核的 3 处具体部位**：
  1. `Camera A + sun_default` 下前轴港与前向对接罩左侧背光面的厚涂暗部层次与冷暖对比；
  2. 旋转居住环外侧受光骨白陶瓷面的大块面笔触与做旧变化；
  3. 前轴颈部机械倒角细节密度与母星地平线外的深空星云氛围。

---

## 三、从空目录完整复跑命令（无本机硬编码路径）

在任意包含 `nancun1145/starfire` 仓库的机器上（要求 Python 3.12、Pillow 13、PyAV、Playwright Chromium）：

```bash
cd exp_orbit_h2_compare

# 1. 自动从 git 固定提交提取并验签只读上游输入到 .pinned_inputs/（110/110 项 SHA-256 全验）
python3 tools/fetch_pinned_inputs.py

# 2. 独立几何挂载、净空、P==R 哈希一致性与 3 反例拦截审计（~1.3 s）
python3 tools/verify_mounted_station.py

# 3. 全量无头 WebGL2 对比质检（H1 基线、PBR/替换探针、720p/1080p 掩码、F1/F3、四候选、八态、入舱与反例）
python3 tools/run_compare_qa.py --stage stageA
python3 tools/run_compare_qa.py --stage stageB

# 4. 同机严格串行 720p/1080p 性能基准（3 帧预热 + 2 轮重复 + 峰值/热切/零泄漏卸载）
python3 tools/run_benchmarks.py

# 5. 录制同尺寸无标记 10s 30fps 720p 视频并执行独立 PyAV H.264 解码基准
python3 tools/capture_clean_videos.py --candidates P
python3 tools/capture_clean_videos.py --candidates R_manual

# 6. 生成 7 张对比展板、独立审片页、冻结 exchange/h2_eval_v1/（历史参考）
python3 tools/build_review_and_boards.py
python3 tools/freeze_and_package.py

# 7. 运行 04-H2-Fix 补验（飞船淡出自遮挡核验 + 256 组合全量矩阵 + v2 短片/10s 主片 + 冻结 exchange/h2_eval_v2/）
python3 tools/verify_shuttle_fade_fix.py
python3 tools/run_matrix_256_qa.py
python3 tools/capture_fix_videos.py --mode all
python3 tools/build_fix_boards_and_freeze_v2.py
```

- **离线浏览审片页**：
  - 历史整站对照审片页：`exchange/h2_eval_v1/review_page.html`（原样保留未改动）；
  - 本轮修复与 256 组合审片页：`exchange/h2_eval_v2/review_page_v2.html`（全相对路径，无需服务器即可查看修前修后卷帘、2 段短片与修复版 `P`/`R_manual` 10s 主片）。
- **供星火 05 使用的 `P` 版本**：资产原件继续锁定 03 `cowl_v1/cowl.glb`（SHA-256 `af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`），网格与贴图零变更；实时回放与 07 配对采用 `exchange/h2_eval_v2/` 修复版渲染器（仅修正 `t ∈ (0.0,0.6) ∪ (7.5,9.1) s` 共 62 帧飞船半透明自遮挡，其余 238 帧与 `v1` 零差值一致）。
- **交互式实时 WebGL2 回放台**：运行 `python3 web/serve.py --port 8126` 并在本地浏览器打开 `/exp_orbit_h2_compare/web/index.html`（可勾选 `反例: 旧飞船淡出(自遮挡)` 对比复现修前缺陷）。
