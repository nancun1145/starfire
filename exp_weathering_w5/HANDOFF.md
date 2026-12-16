# Starfire W5 交接说明（`HANDOFF.md`）

## 1. 一句话交接边界（严格区分“独立审片”与“恢复上游后复现”）

| 使用场景 | 入口路径 | 所需目录 | 能否脱离上游独立运行 |
|---|---|---|---|
| **① 交互审片（720p/1080p 三通道联调 + 无字盲切 + 4 图板）** | `exp_weathering_w5/index.html` | 仅需 **`exp_weathering_w5/`** 本目录（静态 HTTP 服务打开） | **可以（100% 干净目录独立运行，已在隔离 `/tmp` 通过 Headless Chromium QA，0 报错）** |
| **② 下游合成直读参数与掩码（交接包）** | `exp_weathering_w5/exchange/weathering_w5_v1/` | 交接包（`freeze.json` + 共享参数 JSON + L3 省 B / 近景 RGB 运行掩码 + 规范）+ 既有 `exp_d_35mm_foundry` 上游底图 | **仅交接包不含整幅底图**；需配各自上游铸坊定稿底图与裸坡底图 |
| **③ 全量离线重新生成掩码、审计与打包** | `exp_weathering_w5/tools/step1..3*.py` | 需按第 4 节命令以只读 `worktree` 恢复固定上游提交 | **需恢复固定上游只读 worktree** |

---

## 2. 快速离线审片命令（干净目录即可运行）

```bash
# 仅需 exp_weathering_w5/ 目录（零父目录/旧实验目录引用）
python3 -m http.server 8765 --directory exp_weathering_w5
# 在本地浏览器打开：http://127.0.0.1:8765/index.html
```

- **Tab 1（三通道实时联调台 R+G+B）**：
  - 支持 **`焦距 + 4× 青铜双览`**（720p 首屏零滚动全览）、**`L3 全幅 (1344×756)`** 与 **`1:1 焦距区 (480×270)`** 自由切换，切视窗不重置滑杆参数；
  - 一键切换 **`S0 未建成 (0 LSB)` / `F0 晴干 (0 LSB)` / `F1 冶炼积灰` / `F2 刚停雨 (0m)` / `F2b 热速干 (20m)` / `F3 青铜老旧` / `F4 清洁维护`**，并独立拖动 `smelt_load / dry_time_min / metal_age / maintenance`；
  - 下拉可实时对比 **`C 档 (B=ON)` / `C 档 L3 省通道 (B=OFF)` / `B 档等均值` / `A 档干画`** 以及两例实时红条拦截的故障注入（`unbuilt_soot_leak`、`fake_patina_on_stone`）。
- **Tab 2（720p 无字盲切 A/B/C）**：
  - 提供 `1:1 焦距` 与 `L3 全幅` 两组 × `F1 / F3` 共 12 张无字 `1280×720` PNG，支持键盘 `1 / 2 / 3` 切换与答案键展开（`data/blind_w5_answer_key.json`）。
- **Tab 3（分区覆盖 · 故障门禁 · B 通道阈值）**：
  - 自动渲染运行字节与阈值总表，完整展示 4 张高分辨率展板（`shots/board0`～`shots/board3`）。

---

## 3. 下游合成直读清单（`exchange/weathering_w5_v1/`）

1. **共享参数 JSON（合计 `5,017 B` / `4.9 KiB`）**：
   - `w5_shared_foundry_state.json`（`2,678 B`）：底图版本锁定、ROI、主导风向、线性材质着色参数与双档推荐配置；
   - `presets_w5.json`（`2,339 B`）：`S0_Unbuilt` 与 `F0–F4 / F2b` 预设及等均值 `B` 档线性乘子。
2. **L3 常规远距推荐运行集（`B = 0`，紧裁左岸 ROI `[0, 280, 408, 170]`，合计 `26,621 B` / `26.0 KiB`，省 `16.35%`）**：
   - `w5_foundry_leftbank_B0_rgba.png`（`21,792 B`，Linear RGBA8，`B` 严格恒 `0`）；
   - `w5_foundry_leftbank_thermal_l8.png`（`4,829 B`，热源速干与维护留痕辅助图 L8）。
3. **近景英雄 / L4 内景完整三通道运行集（`RGB+A`，ROI `[0, 280, 720, 170]`，合计 `31,823 B` / `31.1 KiB`）**：
   - `w5_foundry_RGB_mask_rgba.png`（`26,507 B`，Linear RGBA8，`B > 0` 严格仅限 `1,195 px` 真金属）；
   - `w5_foundry_thermal_persist_l8.png`（`5,316 B`，热源持久化 L8）。
4. **规范、阈值指南、保护真值与冻结清单**：
   - `CHANNEL_SPEC.md`：三通道正交规范、`S0_Unbuilt` 门禁与色彩约定；
   - `BRONZE_B_CHANNEL_THRESHOLD_GUIDE.md`：W1→W4→W5 二维阈值与 `B` 通道 `≥ 1.5%–2.0%` 启用建议；
   - `w5_foundry_protected_roi.png`：不可写保护区回归真值；
   - `freeze.json`：交接包固定输入、依赖恢复、坐标/色彩约定与 SHA-256 清单（**严格排除 `freeze.json` 自身**）。

---

## 4. 全链路复现命令（恢复固定只读上游后运行）

```bash
# 1. 检出本实验独立分支，并只读挂载固定上游铸坊提交（不改旧实验、不合并分支）
git worktree add ../starfire_w5 exp/weathering-w5
git worktree add --detach ../starfire_ro_foundry 0c307a743ea1f672ce8543a44f3c9740e5f10c5a

# 2. 在 starfire_w5 目录内按顺序复现全部步骤（-B 避免生成 __pycache__）
python3 -B exp_weathering_w5/tools/step1_audit_foundry_zones.py
python3 -B exp_weathering_w5/tools/step2_build_w5_3ch_and_eval.py
python3 -B exp_weathering_w5/tools/step3_verify_w5_gates_and_faults.py
python3 -B exp_weathering_w5/tools/run_w5_browser_qa.py
python3 -B exp_weathering_w5/tools/package_w5_handoff_and_zip.py

# 3. 在 exp_weathering_w5/ 目录内校验全目录 SHA-256（SHA256SUMS 排除自身）
sha256sum -c SHA256SUMS
```
