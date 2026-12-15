# 星火 03 · M4b 交接手册（`shelter_m4b_v1`）

本手册说明冻结交接包 `exp_harbor_m4b/exchange/shelter_m4b_v1/` 的透明图层、ROI 坐标、深度与遮挡约定、上游固定只读依赖（无整树复制）、干净目录试开步骤与零硬编码复现命令。

---

## 一、交接包范围与上游只读读取说明（严禁整树复制）

- **冻结版本**：`shelter_m4b_v1`（清单见 [exchange/shelter_m4b_v1/freeze.json](./exchange/shelter_m4b_v1/freeze.json)，不含清单自身共 `285` 文件、`42.58 MiB`）
- **世界帧与帧率**：`f111–f161`（共 `51` 帧，`24 fps` = `2.125 s`），与 `M3` (`55e01c79`) 世界帧编号 1:1 对齐。
- **镜头用途边界**：
  - **B 档（船 + 水线/倒影/轻波）**：仅用于**无作业空闲观景**；严禁在同一趟运输切镜中隐藏搬运工。
  - **C 档（船水 + 校准人物/货箱/脚底接触与日光影）**：可用于**搬运工返程（`f138–161`）及同趟多镜回放（`f111–161`）**；`f120–136` 落箱过程仍由 `Cam_E0_Work` / `Cam_M1_Lookback` 交代。
- **哪些文件须从实验根目录或上游读取（未复制到 `exp_harbor_m4b/`）**：
  1. **离线审片台运行时（从本分支仓库根相对路径读取，零重复打包）**：
     - `exp_harbor_m4/exchange/shelter_m4_v1/static/m4_plate.png`
     - `exp_harbor_m4/exchange/shelter_m4_v1/static/static_rg16_id.png`
     - `exp_harbor_m4/exchange/shelter_m4_v1/occupancy_check/m4_occupancy_comp_f111.png`
     - `exp_harbor_m4/exchange/shelter_m4_v1/occupancy_check/m4_occupancy_comp_f136.png`
  2. **从零离线重跑时须按固定提交检出的上游只读依赖**：

| 上游 | 锁定提交 SHA | 关键依赖路径 | SHA-256 |
| :--- | :--- | :--- | :--- |
| **M4** | `63673a19e58f0bb990455313e4ea4c377ebdd79e` | `exp_harbor_m4/exchange/shelter_m4_v1/freeze.json` | `862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1` |
| **E6** | `221eaa2eb2c922604f6b8ea26715df07c496b0e1` | `exp_harbor_e6/scene/scene_e6_motion.blend` | `eac910d6c4edcd10bfaa9e40fd17c2d647e372e1f368afdc17a51dbf4b5418e8` |
| **M3** | `55e01c79e48a570c1396add3c42a07bddcfd76d3` | `exp_harbor_m3/exchange/harbor_m3_v1/freeze.json` | `b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516` |

---

## 二、透明图层、坐标、深度与遮挡约定

- **分辨率与坐标系**：`1344 × 756`（16:9），右手米制 Z 向上（水面 `Z = 0.000 m`，右岸石面 `Z = 1.465 m`，木栈桥面 `Z = 1.500 m`，`Cam_M4_Shelter` 眼高 `Z = 3.065 m`）。
- **色彩与 Alpha**：所有运行时图层均为 **Straight-Alpha sRGB 8-bit PNG**；合成严格在 **IEC 61966-2-1 线性 Rec.709** 空间执行（浏览器读取时使用 WebGL `UNPACK_PREMULTIPLY_ALPHA_WEBGL=false` 消除 Canvas 2D 预乘误差，保证全画幅 **`0 px > 1 LSB`** 一致性）。
- **ROI 裁切框（顶左像素坐标 `[x0, y0, width, height]`）**：
  - `layers/ship_cached/ship_f1_roi_{rgba,rg16_id}.png`：`[150, 120, 740, 480]`（`1` 个静态姿态，覆盖 `f111–161`）
  - `layers/water_b/water_b_fNNN_rgba.png`：`[150, 380, 760, 290]`（`51` 帧，仅 `water.png > 127` 且 `z_water ≥ 13.0 m` 有值，非水域严格 `alpha = 0`）
  - `layers/deck_shadow_c/deck_shadow_fNNN_rgba.png`：`[400, 260, 320, 290]`（`51` 帧，仅 `id == 23` 木栈桥面有值并按原静桩暗度衰减）
  - `layers/worker_c/worker_fNNN_{rgba,rg16_id}.png`：`[400, 260, 320, 290]`（`51` 帧，`ID = 101`）
  - `layers/crate_c/crate_fNNN_{rgba,rg16_id}.png`：`[400, 260, 320, 290]`（`f111–136` 共 `26` 帧，`f136–161` 复用 `f136`，`ID = 201`）
- **深度编码与前后合成顺序**：
  - `RG16+ID`：`u16 = (R << 8) | G`，米制深度 `depth_m = u16 * 0.003`（`depthScaleM = 0.003`），`B = ID`（船 `301`、工人 `101`、货箱 `201`），`A = 255`。
  - AA 边缘扩边：`2-pass` 8 邻域最小深度扩边；静态遮挡阈值 **`zTol = 0.008 m`**；多动态物体同像素平局打破 **`Z + prio * 1e-4`**（`crate prio=0, worker prio=1, ship prio=2`）。
  - 合成顺序：`m4_plate.png` → `water_b_fNNN_rgba`（需船开启） → `deck_shadow_fNNN_rgba`（需人物开启） → 按像素深度与 `static_rg16_id.png` 排序的前景动态层（棚柱/檐口 > 栈桥/6 根桩 > 工人 > 货箱 > 船体/索具）。

---

## 三、干净目录启动离线审片台与自动化验证

在干净检出 `exp/harbor-m4b` 的仓库根目录（同时包含只读 `exp_harbor_m4/` 与 `exp_harbor_m4b/`）运行：

```bash
# 1. 启动 HTTP/1.1 Range (206) 离线服务
/usr/bin/python3 exp_harbor_m4b/scripts/serve_replay.py --root . --port 8797
# 浏览器打开：http://127.0.0.1:8797/exp_harbor_m4b/replay/index.html
# 快捷键：[Space] 24fps 播放/暂停 · [←/→] 逐帧 · [F] 纯画面无字模式

# 2. 无头 Chromium 720p/1080p 自动化验收（0 报错、0 LSB 关层、0 px > 1 LSB 实时合成一致、双 MP4 解码、C01 阻断）
/opt/pyenv/shims/python3 exp_harbor_m4b/scripts/verify_m4b_replay_browser.py \
  --serve-root . --out-dir ./exp_harbor_m4b --port 8797 --skip-board
```

---

## 四、从零全流程复现命令（零硬编码路径）

```bash
# 检出只读上游固定提交（M4 已在当前分支 exp/harbor-m4b 内）
git worktree add --detach ../wt_e6 221eaa2eb2c922604f6b8ea26715df07c496b0e1
git worktree add --detach ../wt_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3

export M4B_OUT=$(pwd)/exp_harbor_m4b
export M4_DIR=$(pwd)/exp_harbor_m4
export E6_DIR=$(cd ../wt_e6 && pwd)/exp_harbor_e6
export M3_DIR=$(cd ../wt_m3 && pwd)/exp_harbor_m3
BLENDER="env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/blender --background --python-exit-code 1"

# 1. 先在三帧 (f111, f136, f161) 渲染静态缓存船/水 + 三帧动态并审片
$BLENDER --python "$M4B_OUT/scripts/step1_render_m4b_layers.py" -- \
  --e6-dir "$E6_DIR" --m4-dir "$M4_DIR" --out-dir "$M4B_OUT" \
  --frames 111,136,161 --render-static-ship-water --save-blend
/usr/bin/python3 "$M4B_OUT/scripts/step2_composite_and_audit_m4b.py" \
  --m4-dir "$M4_DIR" --m3-dir "$M3_DIR" --out-dir "$M4B_OUT" --mode eval3

# 2. 渲染完整 51 帧 (f111..f161) 动态层并合成
$BLENDER --python "$M4B_OUT/scripts/step1_render_m4b_layers.py" -- \
  --e6-dir "$E6_DIR" --m4-dir "$M4_DIR" --out-dir "$M4B_OUT" --frames 111..161
/usr/bin/python3 "$M4B_OUT/scripts/step2_composite_and_audit_m4b.py" \
  --m4-dir "$M4_DIR" --m3-dir "$M3_DIR" --out-dir "$M4B_OUT" --mode full51

# 3. 编码两段原生 1344x756 24fps 无字 MP4 短片 + 无头浏览器验收 + 冻结交接包
/opt/pyenv/shims/python3 "$M4B_OUT/scripts/step3_encode_unmarked_clips.py" --out-dir "$M4B_OUT"
/opt/pyenv/shims/python3 "$M4B_OUT/scripts/verify_m4b_replay_browser.py" \
  --serve-root "$(pwd)" --out-dir "$M4B_OUT" --port 8797
/usr/bin/python3 "$M4B_OUT/scripts/step5_freeze_m4b_handoff.py" \
  --out-dir "$M4B_OUT" --m4-dir "$M4_DIR" --e6-dir "$E6_DIR" --m3-dir "$M3_DIR"
```
