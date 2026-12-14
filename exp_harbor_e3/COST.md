# 《星火》实验 E3 成本、返工、失败调用与体积账本（COST.md）

> 按实验规范如实记录全流程时间、计算开销、返工原因、失败调用、等待时长、金钱费用与产物磁盘体积；无法测得项明确填**「未知」**。

---

## 1. 费用与人工账本

| 类别 | 记录 | 说明 |
|---|---|---|
| 外部付费 API / 云端渲染服务费用 | `0 元`（未使用任何付费服务） | 全程仅使用会话内本地 Linux VM + 开源工具链 |
| 人类审片/操作工时 | `未发生（0 分钟）` / 真人盲审工时：**未知** | 本轮交付前未占用用户手工介入；盲比 X/Y 主观复核与是否授权推送留待用户决定 |
| 模型调用 Token / 算力美元费用 | **未知** | 执行环境未暴露计费账单接口，按要求填「未知」 |
| 子智能体分工使用 | 2 个只读 `research` 子智能体并行审读上游仓库 | `Plate-v1 Oil Art Auditor`（审读 `plate_v1` 交接与光照）与 `F1/F3 & T3 Code Auditor`（逐行审读 `f1_painterly.frag.glsl`、`f3_brushstroke.frag.glsl` 与 `t3_depth_raymarch.js`）；主对话执行全部生成、合成、实测与汇总 |

---

## 2. 离线计算耗时明细（Linux VM CPU 实测）

| 阶段 | 脚本 | 耗时 | 产物与备注 |
|---|---|---:|---|
| 上游 SHA-256 锁定与 EXR 深度提取 | `extract_exr_and_audit_inputs.py` | `~6.0 s` | 校验 E1/E2/`plate_v1` 全部哈希并解包 `depth_m.exr` |
| Step 1 旧 E2 遮挡穿帮复现与线性修复 | `step1_occlusion_repro_and_fix.py` | `52.37 s` | 复现 `f130` 59px & `f156` 45px，验证 104 帧 `596/641` 与关层恢复 |
| Step 2 E3a 空跑回归（32 spp EXR + 5 故障） | `step2_e3a_dry_run.py` | `21.20 s` | 零投影确定性 `0.0`，异种子噪声 RMS `0.008466`，5/5 故障拦截 |
| F3 笔触图导出（Node seed=1337） | `export_f3_brush_png.mjs` | `< 1.0 s` | 输出 `512×512` 无损 RGBA8 笔触纹理（`963 KB`） |
| Step 3 动态前景 NPR 初版全渲染 | `step3_render_f1_f3_and_worker.py --mode all` | `163.57 s` | Ship F1 `67.20 s` + Ship F3 `80.47 s` + Worker `11.39 s` + Crate `2.77 s` |
| Step 3 工人曝光返工重渲（`--mode worker`） | `step3_render_f1_f3_and_worker.py --mode worker` | `14.86 s` | 目视发现初版亚麻高光过曝，下调反照率并加深垂褶重渲 240 帧 |
| Step 4 240 帧线性浮点 `R0`/`R1` 差分渲染 | `step4_render_differential_r0_r1.py --samples 16` | `435.52 s` | Cycles CPU 240 帧 ROI `[595,347,477,133]` + 8 帧代表性无损 EXR |
| Step 5 240 帧线性合成、评估与 RG16 打包（首轮 + 返工轮） | `step5_composite_and_evaluate.py` | `366.79 s + 380.45 s` | 首轮因启发式误选 `B_add` 且船体晃动采样在背面 `-Y`，修正后重跑（末轮含 240 帧循环 `291.2s`） |
| Step 6 11 路无标记 MP4 + 7 张画板（首轮 + 返工轮） | `step6_videos_and_boards.py` | `136.40 s + 136.90 s` | PyAV libx264 CRF18 medium + Pillow 中文审片画板 |
| Chromium 720p/1080p 浏览器实测（含返工 3 轮） | `verify_e3_replay_browser.py` | `~55 s`（末轮 `17.02 s`） | 抓出并修复审片页抗锯齿 1px 深度外扩缺失与 `F08` 全名拼写 |
| 空目录确定性复跑试测 | `build_e3_exchange_and_zip.py` | `36.58 s` | Step 3 + Step 4 关键帧 6/6 解码像素零误差验证通过 |

---

## 3. 失败调用、返工与故障排查记录（全量如实登记）

| # | 发生环节 | 失败/返工现象 | 根因与修复措施 |
|---:|---|---|---|
| 1 | 上游拉取 | `git fetch origin` 未自动拉取 `exp/harbor-work-art` 与 `exp/f-ship-npr` | 单分支克隆配置所致；显式按 refspec `git fetch origin <branch>:refs/remotes/origin/<branch>` 挂载只读 worktree 解决 |
| 2 | 上游审计脚本 | `KeyError: 'sun_direction_world_unit_receiver_to_sun'` | `plate_v1/light.json` 实际键名为 `sun_to_light_world_unit`；已修正 |
| 3 | Step 1 复现脚本 | `layers_manifest.json` 帧索引键为字符串 `"130"` 而非整数；初版将 `fg_occ` 放末层导致 `f156` 仅复现 19px | 核对旧 `replay/index.html:405-409` 原文顺序（`fgOccIm` 在 `crateIm` 之前）后精确复现 `f130` **59/59 px** 与 `f156` **45/45 px** |
| 4 | Step 2 E3a 空跑 | 故障 3 设 `P == R0, k == 1.0` 时 sRGB 减法发生代数抵消（误得 0 误差）；`diffuse_bounces=1` 噪声偏高 | 改用真实曝光比 `0.60` 稳定抓出 `15–19 u8` 伽马误差；切纯单太阳直照 `diffuse_bounces=0` 降至 `RMS=0.008466` |
| 5 | Step 5 首运行 | `KeyError: 'locationWorld'` | `motion_e2.json` 船位实际键名为 `centerWorld`；立即修正 |
| 6 | **视觉审片返工（重要）** | 首轮画板 3 工人垂褶高光过曝偏白；画板 5 显示 `B_add` 在暗板缝压黑最多 49px 却因人工断崖梯度虚高（1.84×）被启发式误选；船体晃动采样 `-Y` 误指背面导致 `0.0`；画板 4 `f030` 裁切偏左 | 仅重渲工人 12.4s 校准暖亚麻反照率；修正启发式选 `0` 黑死的 **`B_rel`**；改船体 `+Y` 面向相机采样（实测 `1.05×`）；居中 `f030` 裁切框并切画板 5 为 `f030/f091/f204` |
| 7 | **浏览器 QA 抓真 Bug** | 首轮 `verify_e3_replay_browser.py` 报 `f130/f156` 差 `~2200 px` 且 `F08` 报未知 ID；末轮目视 `ss2` 发现纯净模式右侧留空列 | 审片页 JS 漏做 2 轮 8 邻域抗锯齿 1px 深度外扩（补齐后全帧骤降至 `2 px` 量化水线边、遮挡 ROI 精确 **`0 px`**）；修正 `F08_fresh_era2_wonder_complete`；补齐 `body.pure-mode .layout` 全宽样式 |
| 8 | **空目录复跑抓真 Bug** | `step3` 空目录写入 `qa/step3_foreground_render_meta.json` 缺 `qa/` 目录；Blender 在 PNG `tEXt` 与 EXR 头写入时间戳导致容器哈希不同；`audit` 脚本 docstring 自身含本机路径字面量 | `step3` 补 `mkdir`；复跑比对改验解码像素数组 SHA-256（6/6 精确 `0.0` 差）；清理 docstring 使本机路径审计 `0 hits` |

---

## 4. 磁盘体积统计

| 目录 / 文件 | 实测占用 | 备注 |
|---|---:|---|
| `exp_harbor_e3/layers/` | `395 MB` | 240 帧无损前景层、木板区 `A`/`B_add`/`B_rel` 贴片、全帧关键帧与 9 份 32-bit float EXR |
| `exp_harbor_e3/exchange/harbor_final_v1/` | `108 MB` | 96 项正式冻结交接包（含 11 路 MP4、9 份 EXR、7 画板、5 浏览器截图、脚本与关键帧） |
| `exp_harbor_e3/scene/` | `31 MB` | `scene_e3_npr.blend` 可复跑着色场景工程 |
| `exp_harbor_e3/data/` | `24 MB` | 含 `rg16_depth/` 无损浏览器深度包、`f3_brush_512_seed1337.png`（`static_cache/` 临时缓存不入 ZIP） |
| `exp_harbor_e3/qa/` | `19 MB` | 7 张审片画板、5 张 Chromium 截图、遮挡复现帧、负例贴片与全部 JSON 验收报告 |
| `exp_harbor_e3/movies/` | `15 MB` | 11 路无标记 10 秒 24fps H.264 MP4（1344p 基准 + 720p/1080p `N/A/B` + 盲比 `X/Y`） |
| `exp_harbor_e3/replay/` & `scripts/` | `668 KB` | 审片页、只读门控、压缩 bundle 与全部参数化脚本 |
| **总工作目录（`exp_harbor_e3/`）** | **`~591 MB`** | 已自动清理临时原始 RGB24 视频流与 `R1_roi_f32.npy` 暂存 |
| **本地可下载归档 `exp_harbor_e3_v1.zip`** | **`~544.05 MB`**（2,277 文件） | 排除 `static_cache/` 等可再生暂存后打包，包含完整可独立运行审片页与冻结包 |
