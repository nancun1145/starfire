# Starfire W4 交接说明（`HANDOFF.md`）

## 1. 一句话交接边界（严格区分“独立审片”与“恢复上游后复现”）

| 使用场景 | 入口路径 | 所需目录 | 能否脱离上游独立运行 |
|---|---|---|---|
| **① 交互审片（720p/1080p 双镜联调 + 无字盲切 + 5 图板）** | `exp_weathering_w4/index.html` | 仅需 **`exp_weathering_w4/`** 本目录（静态 HTTP 服务打开） | **可以（100% 干净目录独立运行，已在隔离 `/tmp` 通过 Headless Chromium QA，0 报错）** |
| **② 下游合成直读参数与掩码（交接包）** | `exp_weathering_w4/exchange/weathering_w4_v1/` | 交接包（`freeze.json` + 共享参数 JSON + E0/M1 运行遮罩 + 规范指南）+ 既有 M1b/M1/M3/W3b 上游层 | **仅交接包不可独立播 M3 动态全帧**；需配各自上游底图与动态层 |
| **③ 全量离线重新生成掩码、合成核查与打包** | `exp_weathering_w4/tools/step1..3*.py` | 需按第 4 节命令以只读 `worktree` 恢复固定上游提交 | **需恢复固定上游只读 worktree** |

---

## 2. 快速离线审片命令（干净目录即可运行）

```bash
# 仅需 exp_weathering_w4/ 目录（零父目录/旧实验目录引用）
python3 -m http.server 8765 --directory exp_weathering_w4
# 在本地浏览器打开：http://127.0.0.1:8765/index.html
```

- **Tab 1（双镜多时间尺度联调台 E0 + M1）**：
  - 支持双镜同屏或单镜切换，**切镜与切换 `f111 / f136 / f161` 绝不重置 `dry_time_min / age / maintenance`**；
  - 一键切换 **`T0 晴干 (0 LSB)` / `T1 刚停雨` / `T2 干透老垢` / `T3 维护恢复` / `联调 S3 (28m)`**，或独立拖动短期雨钟（`0–90 m`）、长期积垢（`0–100%`）与维护滑杆（`0–100%`）；
  - 下拉可实时切换 **`C 档（推荐）` / `B 档（等均值）` / `A 档（干底）`** 及两例实时触发报警的故障模式（`故障 1：整桥均匀盖黑`、`故障 2：老垢误绑雨钟`），并可勾选同步联动 W3b 地表湿润。
- **Tab 2（`Cam_E0_Work f136` 720p 无字 A/B/C 盲切）**：
  - 提供 `T2` 与 `T1` 两组共 6 张无文字、无边框 `1280×720` PNG，支持键盘 `1 / 2 / 3` 快速切换及 `适配视窗 / 1:1 720p` 切换；底部可点击展开答案键（`data/blind_w4_answer_key.json`）。
- **Tab 3（分区覆盖 · 故障门禁 · 成本阈值）**：
  - 自动渲染运行字节与跨场景阈值表，完整呈现 5 张核心展板（`shots/board0`～`shots/board4`）。

---

## 3. 下游合成直读清单（`exchange/weathering_w4_v1/`）

1. **共享参数 JSON（合计 `5,641 B`）**：
   - `w4_shared_facade_state.json`（`3,983 B`）：桥身共享 3D 局部坐标系（`D_B / N_B`）、分水尖压顶浮雕参数、`SUN_DIR`、线性材质着色参数与双镜推荐运行配置；
   - `presets_w4.json`（`1,658 B`）：`T0 / T1 / T2 / T3` 四阶段及 `T_Joint_S3_28m` 联调预设，短/长期与维护完全正交解耦。
2. **`Cam_E0_Work` 高占屏主测立面最小可行运行集（推荐 `C_full`，合计 `175,758 B` / `171.6 KiB`）**：
   - `e0_bridge_C_mask_rgba.png`（`161,759 B`，`ROI [0, 0, 1344, 329]`，Linear RGBA8，**`B` 严格恒 `0`**，8px 外扩）；
   - `e0_bridge_waterline_persist_l8.png`（`13,999 B`，`Z = 0 → +1.2 m` 近水潮差持久化权重 L8）。
3. **`Cam_M1_Lookback` 远距立面推荐降级集（推荐 `C_halfres`，合计 `65,897 B` / `64.4 KiB`，比全清省 `64.2%`）**：
   - `m1_bridge_C_halfres_rgba.png`（`60,231 B`，`0.5×` 半分辨率 RG，**`B` 严格恒 `0`**）；
   - `m1_bridge_waterline_halfres_l8.png`（`3,258 B`，`0.5×` 半分辨率水线辅助图 L8）；
   - `m1_bridge_B_writable_l8.png`（`2,408 B`，原生分辨率可写边界掩码 L8，保持锐利边界并严格隔离 `id = 9` 桥顶火盆）。
4. **规范、阈值指南、保护真值与冻结清单**：
   - `CHANNEL_SPEC.md`：v4 第三章立面通道规范、`B = 0` 核查与 M3 Linear Rec.709 合成顺序；
   - `FACADE_REUSE_AND_THRESHOLD_GUIDE.md`：W1→W4 占屏/视距三级投入阈值与防重黑护栏；
   - `e0_bridge_protected_roi.png` / `m1_bridge_protected_roi.png`：不可写保护区回归真值；
   - `freeze.json`：交接包全量固定输入、恢复命令、坐标/色彩约定与 SHA-256 清单（**严格排除 `freeze.json` 自身**）。

---

## 4. 全链路复现命令（恢复固定只读上游后运行）

```bash
# 1. 检出本实验独立分支，并按固定提交只读挂载上游依赖（不改旧实验、不合并分支）
git worktree add ../starfire_w4 exp/weathering-w4
git worktree add --detach ../starfire_ro_w1  9ec050f551b360ee30b1efaf32c5ddd48cbb5925
git worktree add --detach ../starfire_ro_m1b 58be51168c2d30f4ef295117f5536641922d4895
git worktree add --detach ../starfire_ro_m1  c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431
git worktree add --detach ../starfire_ro_m3  55e01c79e48a570c1396add3c42a07bddcfd76d3

# 2. 在 starfire_w4 目录内顺序复现全部步骤（-B 避免生成 __pycache__）
python3 -B exp_weathering_w4/tools/step1_audit_bridge_facade_3d.py
python3 -B exp_weathering_w4/tools/step2_build_w4_facade_and_eval.py
python3 -B exp_weathering_w4/tools/step3_composite_m3_w4_and_verify.py
python3 -B exp_weathering_w4/tools/run_w4_browser_qa.py
python3 -B exp_weathering_w4/tools/package_w4_handoff_and_zip.py

# 3. 在 exp_weathering_w4/ 目录内校验全目录 SHA-256（SHA256SUMS 排除自身）
sha256sum -c SHA256SUMS
```
