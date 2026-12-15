# 星火 01 · M3 修桥后的双机位合片交接文档（HANDOFF）

## 1. 交付边界与推送状态

- **实验范围**：仅晴天单气候双机位河港合片（`Cam_E0_Work` 修桥 + E6 B 动作；`Cam_M1_Lookback` M2 E6 动作），连续段 **`f060–164`（105 帧，24 fps）** + 段外 4 抽样点（`f000 / f030 / f204 / f239`），`C13_wonder_100pct_complete` 开放、`C01_river_locked_s0` 零闪现阻断、`simDispatch = 0`。
- **工作副本隔离**：基于 M2 提交 `557fe282e9ff2b288d44a83672796771fbd82d71` 派生独立工作树，仅新增 `exp_harbor_m3/`，未改动游戏代码、上游目录及任何其他分支。
- **推送与交付方式**：按授权提交并推送至独立新分支 `exp/harbor-m3`（不强推、不合并、不改 `main` 与其他分支），同时保留同源独立可下载压缩包 `exp_harbor_m3_v1.zip`，并已实测从干净临时目录解压打开通过。

---

## 2. 交接包与核心审片入口

- **冻结交接目录**：`exp_harbor_m3/exchange/harbor_m3_v1/`（清单位于 `exchange/harbor_m3_v1/freeze.json`，清单严格排除自身；不整树复制上游目录）。
- **720p 无字原速往返片**：`exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4`（`1280×720`，24 fps，105 帧 / `4.375 s`，`f116` Work→Lookback、`f138` Lookback→Work，SHA-256 `6e2bb2fbde483393d1221c4652d326fbd44fa5f210b1a7c257e5c6c762d33330`）。
- **双机位对照板与 QA 看板**：
  - 机位对照板 1（五关键帧正常画幅）：`exp_harbor_m3/qa/boards/m3_board1_key5_dual_camera_overview.png`
  - 机位对照板 2（桥墩水线、手箱分离、索具、T7 落箱、返程投影与两例拦截错误）：`exp_harbor_m3/qa/boards/m3_board2_key5_details_piers_and_faults.png`
  - 段外 4 抽样对照板：`exp_harbor_m3/qa/boards/m3_board_4stills_dual.png`
  - 浏览器 Canvas2D vs WebGL2 对照板：`exp_harbor_m3/qa/boards/m3_board_webgl2_vs_canvas2d_parity.png`
  - 跨镜远岸小棚差异记录板（供星火 03）：`exp_harbor_m3/qa/boards/m3_board_far_bank_shed_note_for_03.png`
- **逐帧索引与资源来源表**：
  - `exp_harbor_m3/data/m3_frame_index.json`
  - `exp_harbor_m3/data/m3_asset_provenance.json`
  - `exp_harbor_m3/exchange/harbor_m3_v1/meta/deps_lock.json`

---

## 3. 干净目录一键启动浏览器审片 & 实机 GPU 复查入口

解压 `exp_harbor_m3_v1.zip` 至任意干净目录（例如 `unzip exp_harbor_m3_v1.zip -d ./m3_review`），在 `m3_review/exp_harbor_m3` 目录下启动本地 HTTP 服务（支持 Range 更好，Python 标准静态服务亦可看分层，需视频拖动请用支持 206 的服务或附带脚本）：

```bash
cd ./m3_review/exp_harbor_m3
python3 -m http.server 8765 --bind 127.0.0.1
```

在浏览器打开以下地址即可审片与复查：
- **默认入口（Canvas2D 线性 Rec.709 基线，作业镜 `f111` 起步）**：`http://127.0.0.1:8765/replay/index.html`
- **物理 GPU 实机复查与自动基准入口（WebGL2 片元着色器 + 自动运行 `1×1 readPixels` 同步围栏基准）**：`http://127.0.0.1:8765/replay/index.html?renderer=webgl2&bench=1`
- **验证 WebGL2 不可用时的无损自动回退**：`http://127.0.0.1:8765/replay/index.html?renderer=webgl2&forceNoWebGL2=1`
- **验证 `C01_river_locked_s0` 零闪现状态闸门**：`http://127.0.0.1:8765/replay/index.html?sample=C01_river_locked_s0`

快捷键：`[1]` 作业镜、`[2]` 回望镜、`[C]` 同帧换镜、`[Space]` 播放/暂停、`[←/→]` 单帧微调、`[F]` 纯画模式。

---

## 4. 固定上游依赖与零复制复原命令

所有上游只读按提交 SHA 锁定，**不整树复制**：

| 上游标识 | 固定提交 SHA | 固定路径 | 用途 | 冻结清单 / 文件 SHA-256 |
| :--- | :--- | :--- | :--- | :--- |
| **01 · M2** | `557fe282e9ff2b288d44a83672796771fbd82d71` | `exp_harbor_m2/exchange/dual_motion_m2_v1/` | 回望 E6 动作、帧索引与状态闸门 | `c77516073b718835762757e2948fa50433965c1b1d8cccc554b3ce52e4c3ab1d` |
| **03 · M1b** | `58be51168c2d30f4ef295117f5536641922d4895` | `exp_harbor_m1b/exchange/work_bridge_m1b_v1/` | 作业修桥静态底、`RG16+ID`、`depth_m.exr`、阴影/裁剪水掩码 | `a77dfe634119f1138ae13baf29a4d4381dde7e6515113063c13383aba4d3267a` |
| **01 · M1** | `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431` | `exp_harbor_m1/exchange/lookback_m1_v1/` | 回望静态底、原有货船/水层与共享代理 | `f8cf019f11e5c66acfa5c440789199475b1272c0a442635e2cc1e9aa79f83870` |
| **01 · E6** | `221eaa2eb2c922604f6b8ea26715df07c496b0e1` | `exp_harbor_e6/` | 作业端 E6 B 搬运工/木箱/单次 T3 影与 E3/E4 船水层 | `266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d` |
| **原作业画** | `a042c28a0f746ebb1b6ecced053f133c31269795` | `exp_harbor_work_art/exchange/plate_v1/` | 旧开阔底图回退（`orig_plate`）、不变的 `receiver_deck.png` 与相机核查 | `plate.png`: `42f62933...f65bfb`；`camera.json`: `2c56ba2f...ee34215` |

### 从零复现命令（零硬编码绝对路径）

```bash
# 1. 按固定提交检出只读上游工作树
git worktree add --detach ../wt_m1b 58be51168c2d30f4ef295117f5536641922d4895
git worktree add --detach ../wt_e6 221eaa2eb2c922604f6b8ea26715df07c496b0e1
git worktree add --detach ../wt_plate_v1 a042c28a0f746ebb1b6ecced053f133c31269795

# 2. 审计上游冻结清单与 M1b PNG/EXR 真实文件头
python3 exp_harbor_m3/scripts/step0_audit_m3_inputs.py \
  --m2-dir exp_harbor_m2 \
  --m1b-dir ../wt_m1b/exp_harbor_m1b \
  --m1-dir exp_harbor_m1 \
  --e6-dir ../wt_e6/exp_harbor_e6 \
  --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 \
  --out-dir exp_harbor_m3

# 3. 先验五关键帧 + 两例负向错误拦截，再全量合成 109 帧与 720p 无字往返片
python3 exp_harbor_m3/scripts/step1_composite_m3_and_audit.py \
  --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b \
  --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 \
  --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 \
  --out-dir exp_harbor_m3 --mode key5

python3 exp_harbor_m3/scripts/step1_composite_m3_and_audit.py \
  --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b \
  --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 \
  --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 \
  --out-dir exp_harbor_m3 --mode full109

# 4. 裁取最小 109 帧运行时 PNG 并生成 provenance 与 replay bundle
python3 exp_harbor_m3/scripts/step2_stage_m3_replay_and_provenance.py \
  --m2-dir exp_harbor_m2 --m1b-dir ../wt_m1b/exp_harbor_m1b \
  --m1-dir exp_harbor_m1 --e6-dir ../wt_e6/exp_harbor_e6 \
  --plate-v1-dir ../wt_plate_v1/exp_harbor_work_art/exchange/plate_v1 \
  --out-dir exp_harbor_m3

# 5. 运行 Playwright 全项验证（C01 零闪现、mandatory_sequence、WebGL2 回退、5 帧 + 105 帧 210 帧对照、冷热遥测与视频解码）
python3 exp_harbor_m3/scripts/step3_verify_m3_browser_and_webgl2.py --m3-dir exp_harbor_m3

# 6. 冻结 exchange/harbor_m3_v1/freeze.json、打独立 ZIP 并自动在干净临时目录解压实测打开
python3 exp_harbor_m3/scripts/step4_freeze_m3_handoff_and_zip.py \
  --m3-dir exp_harbor_m3 \
  --m1b-dir ../wt_m1b/exp_harbor_m1b \
  --m2-dir exp_harbor_m2 \
  --out-zip ../exp_harbor_m3_v1.zip
```

---

## 5. 给星火 03 与后续接入方的提醒

1. **给星火 03（远岸小棚跨镜静景差异）**：请查阅 `qa/boards/m3_board_far_bank_shed_note_for_03.png`。作业镜 `work_bridge_plate.png` 桥洞 2 后的内半岛石台为空石台，而回望镜 `m1_plate.png` 同一位置绘有木棚与货箱。后续若需跨镜静景完全一致，可在 03 侧统一补绘或统一留空后再更新静态底包。
2. **给物理 GPU 复查方**：在配备真实物理 GPU 的电脑打开 `replay/index.html?renderer=webgl2&bench=1` 或点击侧栏「实机基准」，即可直接获取真实硬件上的 `js_submit_p50_ms` 与 `gpu_synced_p50_ms`（1×1 readPixels 同步围栏），补齐本轮标注为「未测」的实机 GPU 数据。
3. **干净目录 ZIP 验收回执**：最终 ZIP 哈希与独立临时目录解压实测结果记录于本地工作树 `qa/m3_clean_zip_open_check.json`（因该回执包含最终 ZIP 自身的 SHA-256，按防循环哈希原则在打包时自动排除在 ZIP 归档之外，与 `freeze.json` 排除自身一致）。
