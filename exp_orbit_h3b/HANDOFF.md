# 《星火》05-H3b 交接指南（`exp/orbit-h3b` ｜ `exchange/h3b_hub_v1`）

> **推送状态声明**：本轮未获得 H3b 远端推送授权，所有改动仅保存在本地独立仓库分支 `exp/orbit-h3b`（父提交 `d038e3a0a41a059a11b6ce3049193d21c999c9f2`），**未推送至 GitHub 远端**，未修改 `exp_orbit_h2_compare`（04 H2 v2）、`exp_orbit_h3`（05 H3 v1）或游戏主线。默认交付为本地分支与可下载 ZIP（见 `REPORT.md` 末尾精确路径与 SHA-256）。

## 1. 一键复跑命令（从零还原只读输入 → 烘焙 → 验证 → 冻结）

```bash
# 1) 确定性拉取并校验 03 H2A / 05 H3 v1 只读固定提交（写入 .pinned_inputs/，不入 git）
python3 exp_orbit_h3b/tools/fetch_h3b_inputs.py --fetch-missing

# 2) 生成 P v2 vs O/K/旧P 同时间勘误板与无损核验 JSON
python3 exp_orbit_h3b/tools/build_pairing_errata.py

# 3) 样区 UV 重叠审计 + 位一致基准 A 核验 + 四地标遮罩板
python3 exp_orbit_h3b/tools/inspect_sample_zone.py
python3 exp_orbit_h3b/tools/render_sample_zone_mask_board.py

# 4) Blender 4.0.2 C++ BVH 离线烘焙（B 档结构图 + C 档物体空间笔触 + 烘死高光反例图）
blender --background --python-exit-code 1 --python exp_orbit_h3b/tools/bake_hub_h3b.py

# 5) 跑 A/B/C/C0 门禁全画幅与 1:1 等像素裁切
python3 exp_orbit_h3b/tools/run_h3b_eval.py --phase gate

# 6) 跑 6.5–9.2s 原速短片、1080p 代表帧、4 项压力测试+反例抓错、同步帧时与 CPU 解码基准
python3 exp_orbit_h3b/tools/run_h3b_eval.py --phase clips_stress_bench

# 7) 打包冻结 exchange/h3b_hub_v1/、Headless Chromium 实测打开校验并生成可下载 ZIP
python3 exp_orbit_h3b/tools/package_h3b_hub_v1.py
```

## 2. 交互审片入口（最小 P-only 实时入口 + 原片同帧切换）

启动本地静态服务后用浏览器打开：
```bash
python3 -m http.server 8123
# 打开主入口：
#   http://127.0.0.1:8123/exp_orbit_h3b/index.html
# 或打开冻结包内入口：
#   http://127.0.0.1:8123/exp_orbit_h3b/exchange/h3b_hub_v1/interactive/index.html
```
- **标签 1「前轴实时 A / B / C 交互审片」**：仅加载 `station_v1` + `cowl_v1 (P)`，不加载任何 H2B 候选（`R_manual`/`R_transfer`/`G_cleaned`），保留 04 v2 原始渲染路径与 `legacyShuttleFade=false`；提供 `A / B / C / C₀ / 反例(烘死光)` 档位快切与独立复选框（全关即逐像素 `MAE=0.0` 还原 A），并支持 Cam A/B、`sun_default` / `sun_relight_stress`、`cargo_pod_01`、样区 ID 遮罩诊断与 `6.5–9.2s` 短段循环。
- **标签 2「原片同时间勘误对照」**：同步、可暂停、逐帧步进对比 `04 P v2`、`05 O`、`05 K` 与 `05 旧 P (失败反例)`，内置 `0.3s / 3.5s / 7.8s / 8.0s / 8.4s / 8.8s` 一键跳转。

## 3. 离线审片素材与交接清单

详见 `exchange/h3b_hub_v1/freeze.json`（清单严格排除自身；`freeze.json` 自身 SHA-256 见 `REPORT.md`）：
- `PAIRING_ERRATA.md` & `media/board_errata_Pv2_vs_OK_and_oldP.png`
- `sample_zone/board_sample_zone_uv_overlap.png` & `board_sample_zone_mask_landmarks.png`
- `baked_textures/hub_struct_B_1024.png`、`hub_paint_C_1024.png`、`hub_fail_baked_sun_spec_1024.png`
- `media/board_abc_fullframe_t3p5_t8p0.png` & `board_abc_crops_1to1_t3p5_t8p0.png`
- `media/clip_{A,B,C,compare_ABC}_6p5_9p2_720p.mp4` & `media/rep_1080p/`
- `media/board_h3b_stress_tests_and_failure.png`
