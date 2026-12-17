# 星火 R3 交接手册（`exp_species_r3_botanical` / `species_r3_v1`）

本交接包面向下游美术、动画、程序化骨骼及合成管线团队，严格区分 **独立离线审片（零上游依赖）** 与 **完整管线复现（需只读还原锁定上游提交）** 两种使用场景。

---

## 一、快速入口：独立离线审片（零上游依赖）

将 `exp_species_r3_botanical/exchange/species_r3_v1/` 整体复制到任意干净目录后，无需拉取任何历史实验分支或外部文件，即可完成 100% 离线交互审片与校验：

### 1. 启动本地离线审片服务
```bash
python3 exp_species_r3_botanical/scripts/serve_replay.py \
  --dir exp_species_r3_botanical/exchange/species_r3_v1 \
  --port 8767
```
浏览器打开：`http://127.0.0.1:8767/review_page.html`

> **交互功能与快捷键**：
> - **Tab 1（交互逐帧合片与反例）**：`f000–f059` 逐帧步进与 24 fps 播放；独立切换 `R3 动态层开/关（0 LSB 还原清底）`、`太阳活影开/关`、`仅 R3 独演 / E5 类人同框（max() 太阳影并集）` 及 `Trap 1（穿板滑步） / Trap 2（藤须穿箱 + 类人借骨倾倒）`；按 **`F`** 键进入/退出全视口纯净审片模式（`Esc` 退出）。
> - **Tab 2（交流三态与 ORCO 近景）**：`Carry / Handoff / Return` 无眼无嘴非面部三态交流对照 + `F1 平滑基础` vs `静息锁定 ORCO F3 + Cycles AO` 近景实测对比。
> - **Tab 3（无字 720p24 短片）**：两支无字原速 H.264 成片（`r3_harbor_carry_handoff_60f_720p24_unmarked.mp4`、`r3_closeup_turntable_and_states_720p24_unmarked.mp4`）。
> - **Tab 4（4 张高清 QA 展板）**：`r3_board1..4_*.png` 全分辨率无叠字展板。
> - **Tab 5（三大身体家族 23 种族成本矩阵）**：读取 `data/body_families_reuse_ledger.json` 动态渲染分族复用边界与工时表。

### 2. 独立完整性与无头浏览器自检
```bash
# 校验全部冻结文件 SHA-256（freeze.json 严格自排除）
cd exp_species_r3_botanical/exchange/species_r3_v1 && sha256sum -c SHA256SUMS

# 无头 Chromium 720p / 1080p 全交互回归校验（需 Playwright + Chromium）
/opt/pyenv/shims/python3 exp_species_r3_botanical/scripts/verify_r3_replay_browser.py \
  --handoff-dir exp_species_r3_botanical/exchange/species_r3_v1 \
  --report-out /tmp/r3_browser_qa_check.json \
  --port 18773
```

---

## 二、可编辑 3D 源资产

- **路径**：`exp_species_r3_botanical/assets/r3_botanical_carrier.blend`（约 `6.8 MB`，可直接在 Blender `4.0.2+` 中打开与编辑）
- **骨骼架构**：`R3_BotanicalCarrierRig`（`35` 骨全独立拓扑，`0%` 借用类人 `E2` 或海生 `G1` 骨骼）：
  - 核心体轴 `5` 骨：`Root_World → Corm_Pelvis → Stipe_Lower → Stipe_Upper → Canopy_Hub`
  - 三主根足 `3 × 4 = 12` 骨：`RootLeg_{A,B,C}_{Hip,Thigh,Shin,FootPad}`（120° 辐射对称、解析 2-bone IK + 栈桥 `Z = 1.500 m` 平底贴合）
  - 冠枝菌盖 `6` 骨：`Frond_0..5`（绑定交流张角与脉动）
  - 双藤须触腕 `2 × 6 = 12` 骨：`Tendril_{L,R}_00..05`（外包络箱体无穿插求解）
- **材质架构**：所有 6 个植物/货箱材质均包含 `ShaderNodeTexCoord.Generated`（静息空间 `ORCO` 锁定）双尺度 F3 厚涂笔触与 Cycles `ShaderNodeAmbientOcclusion` 缝隙遮蔽，并含 60 帧完整动画与孢子微粒环（`R3_SporeRing`）。

---

## 三、技术坐标系、深度与色彩契约

| 项目 | 锁定约定 |
| :--- | :--- |
| 相机 | `Cam_E0_Work`（`35.0 mm`，`36×20.25 mm` 传感器，`1344×756`，Z-up 米制） |
| 场景基准面 | L3 青铜河港栈桥面 `Z = 1.500 m`，标准货箱 `0.54 × 0.40 × 0.36 m` |
| 太阳方向 | `SUN_DIR = [0.55127, -0.52120, 0.65150]`（由受影面指向太阳，与 `e2_v1` / `E5` 完全一致） |
| 时长与帧率 | `60` 帧（`f000..f059`，`24 fps`，`2.50 s`：`f000–018` 托载、`f019–035` 俯身卸箱与孢子信号、`f036–059` 空载回程） |
| 深度通道 | 0-AA `RG16+ID`：`R = floor(q/256)`、`G = q mod 256`、`Z_cam = q × 0.003 m`（光学轴正向深度），`B` 为语义 ID |
| 语义 ID 分配 | `1..7` 为 L3 静态河港（`3` 栈桥面、`4` 栈桥侧梁、`5` 前景近桩）；`131..138` 为 `R3` 植物各部件；`201` 为标准货箱 `R3_Crate_01` |
| 合成与阴影 | Rec.709 sRGB ↔ Linear-Light 线性合成、直通 Alpha；多角色栈桥太阳活影严格按 `max(sh_R3, sh_E5)` 并集，限定在 `receiver_deck & (~static_shadow_mask)` 内，禁止加法双叠 |
| 静态深度解码 | `plate_v1/depth_16bit_log_static.png`：`z = 15.1777 * (149.0703 / 15.1777) ** (1.0 - raw / 65535.0)` |

---

## 四、完整管线复现指南（需只读挂接锁定上游）

若需从 `.blend` 从头重跑全部 60 帧 Cycles 渲染、深度合片、MP4 编码与交接包冻结，须先以只读 worktree 挂接以下锁定历史提交（本分支严格零拷贝上游大文件）：

| 上游依赖 | 锁定 Commit SHA | 用途 | 复现脚本读取路径约定 |
| :--- | :--- | :--- | :--- |
| 分支基线（`exp/ocean-g2`） | `55e2dfcd43cbc88f28df5c1f85a57cfd2fd0ac8f` | 本分支父提交与 ORCO F3 架构参照 | 当前仓库父提交 |
| L3 青铜河港清底 (`plate_v1`) | `a042c28a0f746ebb1b6ecced053f133c31269795` | 静态油画清底、16-bit 对数深度、对象 ID、栈桥接收面、静态代理 `.blend` | `/home/antigravity/starfire_harbor_work_art/exp_harbor_work_art/exchange/plate_v1` |
| L3 作业时钟与基准 (`e2_v1`) | `9dfab1551e51749aeabc5e1f9d73c162f7ff27f9` | 栈桥 `1.500 m`、标准木货箱、太阳方向标定 | `/home/antigravity/starfire_ref_e2/exp_harbor_e2/exchange/e2_v1` |
| 类人搬运工同框参照 (`E5`) | `41dbe3a21f3f94d7215de690f44ecbf0f21b7f07` | 只读 `worker_e5_v1` (`f020`) 跨物种同框米制比例与 `max()` 活影并集对照 | `/home/antigravity/starfire_harbor_e5/exp_harbor_e5/exchange/worker_e5_v1` |
| 类人复用台账参照 (`E7`) | `e001a45e5ab84d235bfbec0609a9aa67d7845ce9` | 三大家族复用矩阵 F1 实测基准引用 | 只读数值引用 |

### 端到端重跑顺序
```bash
# 1. 构建 35 骨 R3 源 .blend、60f 3D 接触/防穿插审计、灰模四视图与 Board 1
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_species_r3_botanical/scripts/step1_build_r3_rig_and_gray_audit.py \
  -- --out-dir exp_species_r3_botanical
/usr/bin/python3 exp_species_r3_botanical/scripts/step1b_build_board1_gray_silhouette.py

# 2. 渲染 F1 vs ORCO F3+AO 近景对照、三态交流、6 关键帧与 60f 近景环绕序列 + Board 2
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_species_r3_botanical/scripts/step2_render_orco_lookdev_and_closeup_clip.py \
  -- --blend exp_species_r3_botanical/assets/r3_botanical_carrier.blend \
     --out-dir exp_species_r3_botanical --clip-dir /tmp/r3_closeup_clip
/usr/bin/python3 exp_species_r3_botanical/scripts/step2b_build_board2_lookdev_and_handoff.py

# 3. 渲染 L3 河港 60f RGBA / 0-AA RG16+ID / T3 太阳活影 + Trap 1 & Trap 2 反例
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python exp_species_r3_botanical/scripts/step3_render_l3_harbor_60f_and_traps.py \
  -- --blend exp_species_r3_botanical/assets/r3_botanical_carrier.blend \
     --raw-dir /tmp/r3_raw_renders --out-dir exp_species_r3_botanical

# 4. 打包 tight-ROI 运行时层、L3 + E5 同框合片、三大家族台账与 Boards 3–4
/usr/bin/python3 exp_species_r3_botanical/scripts/step4_composite_harbor_e5_matrix_and_boards.py

# 5. PyAV 编码并独立解码校验两支无字 720p24 MP4
/opt/pyenv/shims/python3 exp_species_r3_botanical/scripts/step5_encode_r3_720p_mp4s.py

# 6. 冻结独立交接包（freeze.json 严格自排除 + SHA256SUMS）并跑 Chromium QA
/usr/bin/python3 exp_species_r3_botanical/scripts/step6_freeze_r3_handoff.py
/opt/pyenv/shims/python3 exp_species_r3_botanical/scripts/verify_r3_replay_browser.py \
  --handoff-dir exp_species_r3_botanical/exchange/species_r3_v1 \
  --report-out exp_species_r3_botanical/data/r3_browser_qa_report.json --port 18773
```
