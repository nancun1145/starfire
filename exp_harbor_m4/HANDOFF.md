# 星火 03 · M4 交接手册（`shelter_m4_v1`）

本手册面向下游集成与复现方，说明冻结交接包 `exp_harbor_m4/exchange/shelter_m4_v1/` 的资产约定、通道格式、上游固定引用、离线审片入口与全套零硬编码复跑命令。

---

## 一、冻结包范围与只读上游依赖（无整树复制）

- **冻结版本**：`shelter_m4_v1`（清单元数据见 [freeze.json](./exchange/shelter_m4_v1/freeze.json)，不含自身共 `41` 文件、`31.58 MiB`）
- **适用建造态**：仅限 `C13_wonder_100pct_complete` 满建终态；`C01_river_locked_s0` 经状态门控严格阻断清画（`simDispatch = 0`）。
- **方法边界**：本交接包验证 **L3 进入局部开放遮檐空间**的方法与通道规范，**严禁作为完整 L4 仓库/全室内通过凭证**。
- **锁定上游依赖（按固定提交与 SHA-256 引用，未做整树复制）**：

| 上游实验 | 锁定提交（Full SHA） | 仓库内相对路径 | SHA-256 |
| :--- | :--- | :--- | :--- |
| `M1b` | `58be51168c2d30f4ef295117f5536641922d4895` | `exp_harbor_m1b/exchange/work_bridge_m1b_v1/freeze.json` | `a77dfe634119f1138ae13baf29a4d4381dde7e6515113063c13383aba4d3267a` |
| `M1b` | `58be51168c2d30f4ef295117f5536641922d4895` | `exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/work_bridge_plate.png` | `8c664d320cd928d97b67428025f27f2a62d7197bc6b3a8483bf0ceea01f106b7` |
| `M1` | `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431` | `exp_harbor_m1/exchange/lookback_m1_v1/freeze.json` | `f8cf019f11e5c66acfa5c440789199475b1272c0a442635e2cc1e9aa79f83870` |
| `M1` | `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431` | `exp_harbor_m1/exchange/lookback_m1_v1/m1_static/m1_plate.png` | `a2b16b07b4d183516949a690103e0c9f0979d408e913533e87a4c1b0d8b2e299` |
| `M1` | `c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431` | `exp_harbor_m1/scene/scene_m1_shared_proxy.blend` | `09010ce54976dbc7ca978652be81aa6657ebaaf29cad07acc6399d1a3b502439` |
| `E0` | `a042c28a0f746ebb1b6ecced053f133c31269795` | `exp_harbor_work_art/exchange/plate_v1/freeze.json` | `404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa` |
| `E0` | `a042c28a0f746ebb1b6ecced053f133c31269795` | `exp_harbor_work_art/exchange/plate_v1/plate.png` | `42f62933fa336d2147a976fc8428f71311ee354b55c40ee1385cf85736f65bfb` |
| `E6` | `221eaa2eb2c922604f6b8ea26715df07c496b0e1` | `exp_harbor_e6/scene/scene_e6_motion.blend` | `eac910d6c4edcd10bfaa9e40fd17c2d647e372e1f368afdc17a51dbf4b5418e8` |

---

## 二、通道、坐标、法线与对象 ID 约定

- **画幅与色彩空间**：`1344 × 756`（16:9）；可见图像与掩膜为 sRGB 8-bit PNG；`depth_m.exr` 与 `normal_world.exr` 为线性 `float32` EXR。
- **坐标系与机位**：右手米制 Z 向上（水面 `Z = 0.000 m`，右岸石面 `Z = 1.465 m`，木栈桥面 `Z = 1.500 m`，`Cam_M4_Shelter` 眼高 `Z = 3.065 m = 地面 + 1.600 m`）。Blender 相机沿 `-Z` 向前、`+Y` 向上；精确内外参见 `meta/camera_m4_shelter.json`。
- **深度编码**：
  - `static/depth_m.exr`：线性相机 Z 深度（单位：米，1-spp 0-AA）。
  - `static/static_rg16_id.png`：8-bit RGBA，其中 `u16 = (R << 8) | G`，解码米制深度 `depth_m = u16 * 0.003`（`depthScaleM = 0.003`），`B = 对象 pass_index`，`A = 255`；已将画师自然伸出棚檐的椽尾（`+55,402 px`）按柱檐深度修齐写入 `ID = 32`。
- **法线空间**：
  - `static/normal_world.exr`：`float32` 世界空间单位法线（Z-up）。
  - `static/normal_cam.png`：8-bit RGB **相机空间单位法线**（`+X` 右、`+Y` 上、`+Z` 指向相机），按 `round((n * 0.5 + 0.5) * 255)` 编码。
- **对象 ID 分配（`static/id.png` 与 `static_rg16_id.png` 蓝色通道）**：
  - `0` 天空 · `1` 地形/左岸石灰岩峭壁 · `2` 河港水面 · `7` 三拱桥（锁定） · `21` 近岸石地面与坎边 · `23` 木栈桥面 · `24` 栈桥侧挡板 · `25` 近岸靠泊桩 · `26` 临水侧靠泊桩 · `27` 岸边灯柱/木桶/系船柱
  - **`31`**（M4 新增局部代理）：右岸木棚立柱、柱础石墩与斜撑
  - **`32`**（M4 新增局部代理 + 实画修齐）：右岸木棚檐梁、椽木、盖板及修齐后的伸出椽尾
  - **`33`**（M4 新增局部代理）：棚内陶罐
- **关键可复用通道清单（位于 `exchange/shelter_m4_v1/static/`）**：
  - `m4_plate.png`（纯净无字底板，零动态物体）、`fg_occluders.png`（棚柱+修齐椽尾+近景木桩）、`water.png`（已修齐日照礁石岸线且保留深色水面倒影）、`walkable_mask.png`（石岸+栈桥面，排除柱与桩）、`m4_white_model.png`、`m4_old_plate_reproj.png`、`m4_grazing_stretch_mask.png`、`m4_disoccluded_new_mask.png`。

---

## 三、离线审片台启动与自检

在仓库根或独立解压目录（包含 `exp_harbor_m4/` 的父目录）运行：

```bash
# 1. 启动零外网依赖静态服务（支持 HTTP 206 Range）
/usr/bin/python3 exp_harbor_m4/scripts/serve_replay.py --root . --port 8795
# 浏览器打开：http://127.0.0.1:8795/exp_harbor_m4/replay/index.html

# 2. 无头 Chromium 自动化验收（720p & 1080p，检查 0 报错 / 0 LSB 净底 / C01 阻断 / F 纯画面模式）
/opt/pyenv/shims/python3 exp_harbor_m4/scripts/verify_m4_replay_browser.py \
  --serve-root . --out-dir ./exp_harbor_m4 --port 8795
```

---

## 四、全流程复现命令（零硬编码路径）

设置环境变量指向本地只读上游工作目录与本实验目录后按序执行（Blender 需卸载 `PYENV` 变量并关闭 Cycles Denoising）：

```bash
export M4_OUT=/path/to/exp_harbor_m4
export M1B_DIR=/path/to/exp_harbor_m1b
export M1_DIR=/path/to/exp_harbor_m1
export E0_DIR=/path/to/exp_harbor_work_art
export E6_DIR=/path/to/exp_harbor_e6
BLENDER="env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/blender --background --python-exit-code 1"

# Step 1: 桥孔 2 四类核验 + 右岸木棚配准与独立留出点评估
$BLENDER --python "$M4_OUT/scripts/step1_audit_arch2_and_shelter_blender.py" -- \
  --m1-dir "$M1_DIR" --m1b-dir "$M1B_DIR" --out-dir "$M4_OUT"
/usr/bin/python3 "$M4_OUT/scripts/step1b_render_step1_boards.py" \
  --work-art-dir "$E0_DIR" --m1-dir "$M1_DIR" --m1b-dir "$M1B_DIR" --out-dir "$M4_OUT"

# Step 2: 局部木棚细化代理（+980 verts/+788 faces）+ 2 张眼高 1.60m 便宜白模候选
$BLENDER --python "$M4_OUT/scripts/step2_build_refined_shelter_proxy_and_candidates.py" -- \
  --m1-dir "$M1_DIR" --out-dir "$M4_OUT"

# Step 3: 导出 1344x756 空间通道与多视图重投影/拉伸/新露面掩码
$BLENDER --python "$M4_OUT/scripts/step3_export_m4_spatial_pack.py" -- --out-dir "$M4_OUT"
/usr/bin/python3 "$M4_OUT/scripts/step3b_compute_reproj_and_masks.py" \
  --m1-dir "$M1_DIR" --m1b-dir "$M1B_DIR" --out-dir "$M4_OUT"

# Step 4: 渲染 E6 成片 B f111/f136 同世界姿态占位 + 合成净底、按实画修齐通道与错误反例检查
$BLENDER --python "$M4_OUT/scripts/step4_render_e6_occupancy_and_occlusion.py" -- \
  --e6-dir "$E6_DIR" --out-dir "$M4_OUT"
/usr/bin/python3 "$M4_OUT/scripts/step4b_align_channels_and_audit_m4.py" \
  --raw-fix "$M4_OUT/layers/m4_gen_pack/m4_plate_fix_v1_raw.png" \
  --work-art-dir "$E0_DIR" --m1-dir "$M1_DIR" --m1b-dir "$M1B_DIR" --out-dir "$M4_OUT"

# Step 5 & 6: 离线审片台无头校验 + 冻结 exchange/shelter_m4_v1 与 freeze.json
/opt/pyenv/shims/python3 "$M4_OUT/scripts/verify_m4_replay_browser.py" \
  --serve-root "$(dirname "$M4_OUT")" --out-dir "$M4_OUT" --port 8795
/usr/bin/python3 "$M4_OUT/scripts/step6_freeze_and_audit_cost.py" \
  --out-dir "$M4_OUT" --m1b-dir "$M1B_DIR" --m1-dir "$M1_DIR" --e0-dir "$E0_DIR" --e6-dir "$E6_DIR"
```

### 校验冻结清单完整性
```bash
/usr/bin/python3 -c '
import json, hashlib
from pathlib import Path
root = Path("exp_harbor_m4/exchange/shelter_m4_v1")
fz = json.loads((root / "freeze.json").read_text())
for item in fz["files"]:
    p = root / item["path"]
    assert p.exists(), f"Missing {p}"
    assert p.stat().st_size == item["bytes"], f"Size mismatch {p}"
    assert hashlib.sha256(p.read_bytes()).hexdigest() == item["sha256"], f"SHA mismatch {p}"
print(f"OK: {len(fz[\"files\"])} files verified against freeze.json!")
'
```
