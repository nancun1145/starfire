# 星火 03 · M1b 交接说明（给 01 动作合成组 / 02 材质组）

> **交接冻结包**：`exp_harbor_m1b/exchange/work_bridge_m1b_v1/`（清单：`freeze.json`，34 个文件，总计 `8,663,450 B`，清单自身不含在内）。
> **结论**：**采纳局部补绘（`static/work_bridge_plate.png`）**，并与 `static/orig_plate.png` 配套提供一键切回原画开关。
> **固定上游基线**：M1 `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431` · E6 成片 B `221eaa2eb2c922604f6b8ea26715df07c496b0e1` · E0 `a042c28a0f746ebb1b6ecced053f133c31269795`。

---

## 一、01 团队（E6 成片 B）直接接入清单：逐层对照表

**核心结论：01 无需重渲任何一帧 E6 动层，也无需重烘任何一帧甲板阴影或水面接触层。** 只需将 E6 `layers/replay_assets/static/` 中的 4 个静态贴图替换为本交接包 `static/` 下对应文件，`receiver_deck.png` 保持原件不动：

| 资源 / 图层 | 处理方式 | 来源路径 / 哈希核验 | 原因与边界实测 |
|---|---|---|---|
| **作业清底** `plate.png` | **替换为** `static/work_bridge_plate.png`（可选保留 `static/orig_plate.png` 做切回原画开关） | `work_bridge_plate.png`: `8c664d32...` / `orig_plate.png`: `42f62933...` | `1344×756` 同机位零位移；掩膜外及 `waterRoi`/`deckRoi`/右石岸/木栈桥 **`0 LSB`** 改动 |
| **静态深度与ID** `static_rg16_id.png` | **替换为** `static/static_rg16_id.png` | `47e1aad1fb44c697...` | 严格沿用 E6 **`depthScaleM=0.003 m`**；石材外逐字节继承 E6 原件（ID `1..7` 不变），石材内写入统一代理深度与非冲突 B-ID（`17=三拱桥`, `11=内河港`, `12=远岸`） |
| **静态水域掩膜** `water.png` | **替换为** `static/water.png` | `6f2c83a48bc345e5...` | 从原 `water.png` 扣除 `198,874 px` 补绘石材（含切水尖），确保任何水波/反射层 **`0 px`** 爬上桥墩石面 |
| **静态阴影掩膜** `static_shadow_mask.png` | **替换为** `static/static_shadow_mask.png` | `e2cd2ec3fbc58c7f...` | 仅补充上游非保护区河面桥影；`receiver_deck & ~static_shadow_mask` 保持 **100.0% 逐像素一致** |
| **甲板受影区** `receiver_deck.png` | **未改，直接复用原件** | 上游 `plate_v1/receiver_deck.png` SHA-256: `45a9b79c0922cb181745de9cb790d9c16ed9bf44965b9efad5c44e727c109b7c` | `0 px` 改动 |
| **前景遮挡** `fg_static_occluder_mask.png` | **未改，直接复用原件** | 上游 `plate_v1/occlusion/fg_static_occluder_mask.png` SHA-256: `82a522c0f26051a66db745724c3a9c82c002cd94e41ec048db378a37149c8105` | `0 px` 改动 |
| `worker_e6_f1_rgba` + `rg16_id` (240f) | **直接复用，0 帧重渲** | E6 `layers/` 原件 | 全部 240 帧工人 Alpha 与石墩重叠 `0 px`，静态遮挡变化量 `0 px` |
| `crate_e6_f1` (f000–119) + `e3/crate` (f120–239) | **直接复用，0 帧重渲** | E6 `layers/` 原件 | 全部 240 帧木箱与石墩重叠 `0 px`，`f136` 落地与近桩遮挡完全不变 |
| `ship_f1_rgba` + `rg16` (93 船位) | **直接复用，0 帧重渲** | E6 `replay_assets/e3/` 原件 | 最小 3D BVH 净空 `9.717 m`；93 船位与含切水尖石材屏幕重叠 `0 px`；零桅杆误挡 |
| `deck_A_T3_alpha_e6` (240f) | **直接复用，0 帧重烘** | E6 `layers/deck_A_T3_alpha_e6/` | `deckRoi [595,347,477,133]` 内清底与受影掩膜均 `0 LSB` 变化 |
| `water_V2_rgba` (240f) | **直接复用，0 帧重烘**（配合新版 `water.png`） | E6 `replay_assets/e4/water_V2_rgba/` | `waterRoi [210,320,520,420]` 内清底 `0 LSB` 变化；新 `water.png` 保障未来水层不爬石 |

### 给 02 材质组（湿石岸/水线）的对接提示

- 若后续在 `Cam_E0_Work` 叠加湿石岸或上游河面动态水波，请务必消费 `static/water.png` 与 `static/e0_bridge_painted_stone_mask.png` 作为硬裁剪边界（切勿沿用旧 `plate_v1/water.png`，否则会触发第四部分反例中的 `27,178 px` 水波爬石穿帮）。

---

## 二、统一空间与色彩约定（严禁混用旧 M1 报告数字）

- **分辨率与帧率**：`1344 × 756`，`35 mm`，`24 fps`，右手米制 Z 向上（水面 `Z = 0.000 m`，栈桥甲板 `Z = 1.500 m`）。
- **两机位单一真值源**（位于 `meta/`）：
  - `Cam_E0_Work`：`meta/camera_e0_work.json`（位置 `(-24.5, 90.0, 10.8)`，锁定原画参数不变）。
  - `Cam_M1_Lookback`：`meta/camera_m1_lookback.json`（位置 `(-36.5, 75.5, 14.8)`，已通过 `.blend` 实渲 EXR `0.000 m` / ID `0 px` 核验；彻底弃用旧俯视图 `(-34.5, 81.5, 12.7)` 与旧报告 `A15 (-19.50, 285.00, 20.50)`）。
- **统一 15 锚点**：一律读取 `meta/m1b_unified_anchors_audit.json`，切勿从旧报告手抄坐标。
- **合成色彩空间**：底图与动层均为 sRGB 8-bit PNG，运行时须在 **Linear Rec.709** 下按直通 Alpha（WebGL `UNPACK_PREMULTIPLY_ALPHA_WEBGL=false`）前向深度合成，`shadowFloorLin = [0.022, 0.017, 0.012]`。
- **支持建造态与门控红线**：
  - 仅允许 `C13_wonder_100pct_complete` 显示本补绘清底与满建动层；
  - `C01_river_locked_s0` 及任意未建/未知态必须严格阻断并清空全部建成桥墩与动层（只读消费，`simDispatch = 0`）。

---

## 三、零硬编码路径复跑命令

全部脚本均已收纳入 `exp_harbor_m1b/scripts/`（及冻结包 `scripts/`），通过命令行参数传入各只读上游目录即可完整复现：

```bash
# 0. 定义只读上游目录与本实验目录（按实际本地工作副本路径替换）
WORK_ART=/home/antigravity/starfire_harbor_work_art/exp_harbor_work_art
M1_DIR=/home/antigravity/starfire_harbor_m1/exp_harbor_m1
E2_DIR=/home/antigravity/starfire_ref_e2/exp_harbor_e2
E6_DIR=/home/antigravity/starfire_ref_e6/exp_harbor_e6
OUT_DIR=/home/antigravity/starfire_harbor_m1b/exp_harbor_m1b
REPO_ROOT=/home/antigravity/starfire_harbor_m1b

# 1. 第一/二步：Blender 核验 M1 实渲相机、投回 Cam_E0_Work 实裁并测 93 帧 3D BVH 净空
env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
  --python "$OUT_DIR/scripts/step1_audit_cameras_anchors_and_e0_clip.py" -- \
  --m1-dir "$M1_DIR" --work-art-dir "$WORK_ART" --e2-dir "$E2_DIR" --out-dir "$OUT_DIR"

# 1b. 从单一真值源自动导出修正版俯视图、锚点 3x 放大核验板、双镜叠线图与 Markdown 表格
/usr/bin/python3 "$OUT_DIR/scripts/step1b_build_unified_anchors_and_maps.py" \
  --m1-dir "$M1_DIR" --work-art-dir "$WORK_ART" --out-dir "$OUT_DIR"

# 2. 第三步：生成局部补绘白模引导图与羽化保护掩膜，再套用掩膜生成 work_bridge_plate.png 并评测
/usr/bin/python3 "$OUT_DIR/scripts/step3_prepare_bridge_inpaint_pack.py" \
  --work-art-dir "$WORK_ART" --out-dir "$OUT_DIR"

/usr/bin/python3 "$OUT_DIR/scripts/step3b_apply_mask_and_eval_patch.py" \
  --work-art-dir "$WORK_ART" --e6-dir "$E6_DIR" \
  --raw-patch "$OUT_DIR/layers/e0_inpaint_pack/e0_work_bridge_patch_v1_raw.png" \
  --out-dir "$OUT_DIR"

# 3. 第四步：合成新版静态通道、11 帧 E6 B 修前/修后核验、水波爬石反例与两支无标记 MP4 编码
/usr/bin/python3 "$OUT_DIR/scripts/step4_verify_e6_and_build_movies.py" \
  --work-art-dir "$WORK_ART" --m1-dir "$M1_DIR" --e6-dir "$E6_DIR" --out-dir "$OUT_DIR"

/opt/pyenv/shims/python3 "$OUT_DIR/scripts/encode_movies_pyav.py" --out-dir "$OUT_DIR"

# 4. 第五步：Headless Chromium 720p & 1080p 自动化验收交互审片台与 HTTP 206 视频解码
/opt/pyenv/shims/python3 "$OUT_DIR/scripts/verify_m1b_replay_browser.py" \
  --repo-root "$REPO_ROOT" --out-dir "$OUT_DIR"

# 5. 第六步：重建冻结交接目录 exchange/work_bridge_m1b_v1/ 与 freeze.json 哈希校验
/usr/bin/python3 "$OUT_DIR/scripts/step6_freeze_and_audit_cost.py" \
  --work-art-dir "$WORK_ART" --m1-dir "$M1_DIR" --e6-dir "$E6_DIR" --out-dir "$OUT_DIR"

# 6. 本地离线打开交互审片台（内置 HTTP 206 Range）
/usr/bin/python3 "$OUT_DIR/scripts/serve_replay.py" --root "$REPO_ROOT" --port 8793
# 浏览器打开: http://127.0.0.1:8793/exp_harbor_m1b/replay/index.html
```
