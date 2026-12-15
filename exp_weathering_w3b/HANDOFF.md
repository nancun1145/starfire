# Starfire W3b 交接说明（`HANDOFF.md`）

## 1. 一句话交接边界（严格区分“独立审片”与“恢复上游后复现”）

| 使用场景 | 入口路径 | 所需目录 | 能否脱离上游独立运行 |
|---|---|---|---|
| **① 交互审片（720p/1080p 三镜同步 + 无字盲切 + 5 展板）** | `exp_weathering_w3b/index.html` | 仅需 **`exp_weathering_w3b/`** 本目录（静态 HTTP 服务打开） | **可以（100% 干净目录独立运行，已在隔离 `/tmp` 通过 Headless Chromium QA）** |
| **② 下游合成直读参数与掩码（交接包）** | `exp_weathering_w3b/exchange/weathering_w3b_v1/` | 交接包（`freeze.json` + `w3b_shared_world_state.json` + `presets_w3b.json` + M4/M1 掩码 + 规范）+ 既有 M3/M4b 上游层 | **仅交接包不可独立播三镜完整动态帧**；需配各自上游底图与动态层 |
| **③ 全量离线重新烘焙掩码与审计脚本** | `exp_weathering_w3b/tools/step1..3*.py` | 需按第 3 节命令以只读 `worktree` 恢复固定上游提交 | **需恢复固定上游只读 worktree** |

---

## 2. 快速离线审片命令（干净目录即可运行）

```bash
# 仅需 exp_weathering_w3b/ 目录（不依赖任何上级或旧实验目录）
python3 -m http.server 8765 --directory exp_weathering_w3b
# 浏览器打开：http://127.0.0.1:8765/index.html
```

- **Tab 1（三镜同步实景审片）**：支持 `E0 + M1 + M4` 同屏或单镜切换（**切镜绝不重置湿度**）、`f111/136/145/161` 动作帧暂停态下自由拖拽 `0–90 min` 或点 `S0–S4`、一键切换 M4 `B / C(=B) / A / 故障 1 / 故障 2` 与 M1 同步开关。
- **Tab 2（M4b `f161` 720p 无字 A/B/C 盲切）**：纯无字 `1280×720` PNG，键盘 `1/2/3` 切换，底部可展开答案键（`data/blind_m4_answer_key.json`）。
- **Tab 3（平面覆盖 · 故障门禁 · 每镜增量成本）**：完整 5 张展板（`shots/board0`～`shots/board4`）与自动渲染的增量字节表。

---

## 3. 下游合成直读清单（`exchange/weathering_w3b_v1/`）

1. **三镜统一参数**：
   - `w3b_shared_world_state.json`：共享 Blender Z-up 世界几何、材料参数、3D 屋面垂直雨线与精确 3D 棚顶太阳影；
   - `presets_w3b.json`：统一 `S0–S4` 预设与 `dry_time_min ∈ [0, 90]` 时间线（三镜读同一个时钟，与动画帧 `f` 解耦）。
2. **`Cam_M4_Shelter`（第三机位新增最小可行集，合计 `81,692 B`）**：
   - 石岸：`m4_stone_quay_B_mask_rgba.png`（`ROI [0, 610, 947, 146]`，`42,112 B`，Linear RGBA8，8px 外扩）；
   - 木栈桥：`m4_wood_jetty_B_noG_mask_rgba.png`（`ROI [0, 442, 684, 191]`，`39,580 B`，Linear RGBA8，安全省略 `G` 省 `10,057 B`）；
   - **不新增遮雨通道（`0 B`）**，因 3D 屋面垂直干区在 M4 画内占 `0 px`。
3. **`Cam_M1_Lookback` 可选零通道同步更新（不改上游目录）**：
   - `m1_stone_quay_w3b_synced_rgba.png`（`52,246 B`，比 W3 原图少 `1,163 B`，将 3D 屋下 `1,124 px / 含檐口 1,239 px` 干区折入 `A`、将精确 3D 棚顶太阳影写入 `B`，零新增通道）。
4. **规范与成本指南**：
   - `CHANNEL_SPEC.md`：坐标、色彩、防重复相乘与 M4b Tier C 合成顺序；
   - `REUSE_AND_COST_GUIDE.md`：跨场景复用决策树与三机位成本总账；
   - `freeze.json`：全交接包 SHA-256 清单（严格排除 `freeze.json` 自身）。

---

## 4. 全链路复现命令（恢复固定只读上游后运行）

```bash
# 1. 从本分支检出工作树，并只读挂接固定上游提交（不改旧实验、不合并分支）
git worktree add ../starfire_w3b exp/weathering-w3b
git worktree add --detach ../starfire_ro_m4b 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58
git worktree add --detach ../starfire_ro_m4  63673a19e58f0bb990455313e4ea4c377ebdd79e
git worktree add --detach ../starfire_ro_m3  55e01c79e48a570c1396add3c42a07bddcfd76d3
git worktree add --detach ../starfire_ro_m1  c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431
git worktree add --detach ../starfire_ro_m1b 58be51168c2d30f4ef295117f5536641922d4895

# 2. 按顺序复现全部步骤（无 __pycache__ 残留）
python3 -B exp_weathering_w3b/tools/step1_audit_shelter_geometry_and_tricam.py
python3 -B exp_weathering_w3b/tools/step2_build_w3b_fields_and_eval_ABC.py
python3 -B exp_weathering_w3b/tools/step3_composite_m4b_and_tricam_verify.py
python3 -B exp_weathering_w3b/tools/run_w3b_browser_qa.py
python3 -B exp_weathering_w3b/tools/package_w3b_handoff_and_zip.py

# 3. 核验完整目录哈希（在 exp_weathering_w3b/ 内执行）
sha256sum -c SHA256SUMS
```
