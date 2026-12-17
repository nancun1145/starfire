# 星火 02 · T6 夜间/日暮换光与局部灯源独立交接说明（`HANDOFF.md`）

> **交接目录**：`exp_relight_t6_night/exchange/relight_t6_v1/`
> **独立分支**：`exp/relight-t6-night`（父提交 `0dd3279bb630c920b25e78b6608631254b87aedb`）
> **离线压缩包**：`/home/antigravity/exp_relight_t6_night_v1.zip`（与交接目录 1:1 一致，可拷至任意干净目录直接离线打开）

---

## 一、审片与验收入口（可直接打开）

1. **100% 离线交互审片页（推荐首看 · `file://` 直开零 CORS 报错）**：
   - `exp_relight_t6_night/exchange/relight_t6_v1/review_page.html`
   - 支持功能：L3 河港 / L4 铸青铜仓库双场景切换；`Day / R0 / R1 / R2 / R2+ / 动态角色 / F1 / F2` 实时卷帘对比；昼→暮→夜、局部暖油灯强度、2.5D 间接光反弹与油灯微曳呼吸滑杆；L4 W5 青铜 `B` 金属通道与 `0 LSB` 纯高光检视器；内置 720p24 短片播放、WebGL2 预算表与 3 张展板大图灯箱。
2. **3 张高清审片展板（图面零叠字）**：
   - `exp_relight_t6_night/exchange/relight_t6_v1/board_01_l3_harbor_R0_R1_R2_R2plus.png`（L3 河港四路横评 + 4 组 1:1 放大对照）
   - `exp_relight_t6_night/exchange/relight_t6_v1/board_02_l4_warehouse_relight_and_bronze_B.png`（L4 仓库复验 + 3.327% 铸青铜暖金高光与非金属 `0 LSB` 实证）
   - `exp_relight_t6_night/exchange/relight_t6_v1/board_03_linear_vs_srgb_and_occlusion_faults.png`（`F1` sRGB 误除、`F2` 穿墙漏光、L3 `f136` + L4 `f038` 动态合成与量化门禁总表）
3. **无字 720p24 昼→暮→夜平滑过渡与油灯微曳短片（PyAV 独立核验 `PASS`）**：
   - `exp_relight_t6_night/exchange/relight_t6_v1/t6_day_dusk_night_textfree_720p24.mp4`（`1280×720`, `24 fps`, `96` 帧 = `4.000 s`, `h264/yuv420p`, `1,426,682 B` = `1393.24 KiB`）
4. **技术报告与原始审计 JSON**：
   - `exp_relight_t6_night/exchange/relight_t6_v1/REPORT.md`
   - `exp_relight_t6_night/exchange/relight_t6_v1/data/t6_l3_harbor_audit.json`
   - `exp_relight_t6_night/exchange/relight_t6_v1/data/t6_l4_warehouse_audit.json`
   - `exp_relight_t6_night/exchange/relight_t6_v1/data/t6_video_pyav_audit.json`
   - `exp_relight_t6_night/exchange/relight_t6_v1/data/t6_browser_qa_report.json`

---

## 二、下游程序 / 引擎接入要点（WebGL2 / M7 / M8 对接）

1. **推荐默认运行时资产（`R1` 路线）**：
   - 仅需在每个支持昼夜切换的静态机位额外加载 **1 张无灯源夜底图 WebP**（L3 `assets/l3_r1_night_base_runtime.webp` = `73,524 B` / `71.80 KiB`；L4 `assets/l4_r1_night_base_runtime.webp` = `77,642 B` / `75.82 KiB`），复用已有深度/法线/ID 与 W5 风化 `RGB` 遮罩；
   - **采样器预算**：在 M7/M8 既有 `11` 采样器基础上，默认 `R1` 仅新增 **`+1` 采样器（总计 `12 / 16`）**；若为 L4 封闭近景开启可选 1/4 分辨率 2.5D 间接反弹（`R2+`），总计 `13 / 16`，均严格低于 WebGL2 `16` 采样器硬红线。
2. **着色器核心公式约束**：
   - **严禁在 sRGB 空间运算**：白昼底图与夜底图采样后必须先解码至 **Linear Rec.709**，再执行昼→暮→夜插值、3–4 盏局部暖灯（`2400–2550K`）逆平方衰减 + 3D 深度射线遮挡裁剪、W5 青铜 `B` 金属菲涅耳高光（`F0 = [0.94, 0.72, 0.36]`，铜绿区按 `patina_weight` 压低高光、非金属区硬门控为 `0.0`），最后单次 sRGB 编码输出；
   - **动态角色接入**：对 L3 室外强光动态层使用软滚降防高光死白；对 L4 室内预压暗动态层须先还原线性反照率后再施加冷月光 + 局部油灯重打光，并严格执行 `ID 43` 前景木柱深度裁切。
3. **封存项备忘**：
   - **`T5` 五级 Radiance Cascades 维持封存**，不接入当前 M7/M8 WebGL2 管线。

---

## 三、完整性校验与复现命令

```bash
# 1. 校验独立交接包 100% SHA-256 完整性（严格自排除）
(cd exp_relight_t6_night/exchange/relight_t6_v1 && sha256sum -c SHA256SUMS)

# 2. 按锁定上游只读工作树一键复现全流程（零修改旧目录）
#    需先挂载只读上游工作树至对应路径：
#    a042c28a -> /home/antigravity/starfire_ro_harbor_plate
#    99016209 -> /home/antigravity/starfire_ro_harbor_e3
#    2374210f -> /home/antigravity/starfire_ro_l4_static
#    93e46b83 -> /home/antigravity/starfire_ro_l4_metal
python3 -B exp_relight_t6_night/tools/step1_l3_harbor_relight_pipeline.py
python3 -B exp_relight_t6_night/tools/step2_l4_warehouse_relight_and_bronze_b.py
python3 -B exp_relight_t6_night/tools/step3_build_boards_and_video.py
python3 -B exp_relight_t6_night/tools/step4_build_review_page_and_package.py --mode build_page
python3 -B exp_relight_t6_night/tools/run_t6_browser_qa.py
python3 -B exp_relight_t6_night/tools/step4_build_review_page_and_package.py --mode freeze_zip
```
