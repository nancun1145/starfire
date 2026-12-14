# 《星火》实验 E3 正式交接说明（HANDOFF.md）

> **推送状态声明**：本轮所有产物位于独立工作副本新增目录 `exp_harbor_e3/`（父提交 `527d246b96fbe31cb5b63cf31165407db6607922`）与本地可下载压缩包 `exp_harbor_e3_v1.zip`，已按用户明确授权以非强推方式推送至独立分支 `exp/harbor-e3`（不修改任何上游分支或 `main`）。

---

## 1. 冻结交接清单与校验哈希

- **冻结交接目录**：`exp_harbor_e3/exchange/harbor_final_v1/`
- **冻结清单**：`exp_harbor_e3/exchange/harbor_final_v1/freeze.json`
- **清单顶层字段**：`version` (`harbor_final_v1`)、`status` (`frozen_formal_e3_delivery`)、`inputs`、`conventions`、`files`（96 项，不含清单自身）
- **清单 SHA-256**：`7a630885ed1393beb8f8c9aff4136577570f3a590a7657c5891207c091eeca4a`
- **前景锁哈希文件**：`exp_harbor_e3/foreground_lock.json`
- **依赖版本锁**：`exp_harbor_e3/deps_lock.json`（Blender `4.0.2`、Python `3.12`、NumPy `1.26.4`、Pillow `13.0.0`、PyAV `19.0.2`、Node `v22.23.5`、Headless Chromium `159.0.8154.6`）

---

## 2. 上游只读输入锁定（已逐字节验 SHA-256）

| 上游输入 | 固定提交 / 分支 | 锁定校验 SHA-256 |
|---|---|---|
| E1 基线 (`exp_harbor_e1/`) | `527d246b96fbe31cb5b63cf31165407db6607922` (`exp/harbor-e1`) | `camera.json`: `2c56ba2f...34215`；`surfaces.json`: `0a236feb...32`；`motion.json`: `559efa28...6a2` |
| E2 动作与分层 (`exp_harbor_e2/exchange/e2_v1/`) | `9dfab1551e51749aeabc5e1f9d73c162f7ff27f9` (`exp/harbor-e2`) | `freeze.json`: `13d8002fc56e7499ec86f624cf051377e70d03e6146f4d69cca42a1661af255b`（194/194 通过） |
| 油画实景 (`exp_harbor_work_art/exchange/plate_v1/`) | `a042c28a0f746ebb1b6ecced053f133c31269795` (`exp/harbor-work-art`) | `freeze.json`: `404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa`（24/24 通过） |
| 真船 NPR 参考 (`exp_f_ship_npr/`) | `feb35f8dfa5db649a8402b25a6bc08c353e6e18b` (`exp/f-ship-npr`) | 仅迁移 `f1_painterly.frag.glsl` 与 `f3_brushstroke.frag.glsl` 线性核心，舍弃铁路/枕木/道岔配置 |
| T3 太阳影基准 (`exp_render_lab/modules/t3_depth_raymarch.js`) | `6076a9732e3e5227a8b30eeec51e8ff2930deb84` | 复用三段式人物影核心，改写 3D 机位太阳投影，舍弃 14 步 Raymarch/天气/多灯 |

---

## 3. 坐标、深度、色彩与光照约定

- **机位与世界坐标**：`Cam_E0_Work`，35 mm 焦距，`36 × 20.25 mm` 传感器，`1344 × 756`，图像原点左上；世界米制 Z 向上，水面 `Z = 0.00 m`，测试栈桥面 `Z = 1.50 m`；10.0 秒，24 fps，`f0..f239`。
- **深度格式约定**：正向相机轴深度（单位米）。`plate_v1/depth_m.exr` 三通道重复正向深度、`A=1`、无 NaN；浏览器审片页使用无损 8 位 RGBA **`RG16+ID` PNG**（`u16 = (R << 8) | G`，步长 `0.003 m`，`0` 表示无效/无穷远，`B` 为原始对象 ID，`A = 255`），彻底规避浏览器 16 位灰度 PNG 降位风险。
- **光向约定**：接收点指向太阳的世界单位向量 `[+0.551270, -0.521200, +0.651500]`（与 `plate_v1/light.json` 偏差 `0.000000°`）。
- **色域与 Alpha 约定**：统一线性 Rec.709 浮点工作域（IEC 61966-2-1 逆/正传递函数）；明确声明 `plate.png` 为显示参考 8 位 sRGB 线性化近似；动态前景直通 RGBA 经 2 轮 8 邻域抗锯齿深度继承后在线性域逐像素从前到后预乘混合，仅最终输出前统一编码一次 sRGB。
- **单接收面差分契约**：接收区 `M` 为 `receiver_deck.png`（`24,001 px`，ROI `[595, 347, 477, 133]`）；投影组在 A 与 B 中严格一致（`Worker_E2` `f0..239` + 持箱段 `Crate_01` `f0..119`）。

---

## 4. 无硬编码本机路径的完整复跑命令

将下列占位符替换为本地只读目录路径即可从空目录确定性复跑（已通过 `qa/empty_dir_repro.json` 6/6 解码像素零误差验证及 `qa/host_path_audit.json` 零硬编码路径审计）：

```bash
export E1_DIR="<path/to/exp_harbor_e1>"
export E2_DIR="<path/to/exp_harbor_e2>"
export PLATE_DIR="<path/to/exp_harbor_work_art/exchange/plate_v1>"
export OUT_DIR="<path/to/exp_harbor_e3>"

# 0. 上游校验与 EXR 深度解包
blender --background --python-exit-code 1 --python "$OUT_DIR/scripts/extract_exr_and_audit_inputs.py" -- \
  --e1-dir "$E1_DIR" --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR"

# 1. 第一步：旧 E2 遮挡穿帮复现与线性深度修复验收
python3 "$OUT_DIR/scripts/step1_occlusion_repro_and_fix.py" \
  --e1-dir "$E1_DIR" --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR"

# 2. E3a 空跑回归与 5 项负例故障注入
blender --background --python-exit-code 1 --python "$OUT_DIR/scripts/step2_e3a_dry_run.py" -- \
  --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR" --samples 32

# 3. E3b 第一步：导出 seed=1337 笔触图 + 渲染真船 F1/F1+F3、垂褶工人与木箱
node "$OUT_DIR/scripts/export_f3_brush_png.mjs" "$OUT_DIR/data/f3_brush_512_seed1337.png"
blender --background --python-exit-code 1 --python "$OUT_DIR/scripts/step3_render_f1_f3_and_worker.py" -- \
  --e2-dir "$E2_DIR" --brush-png "$OUT_DIR/data/f3_brush_512_seed1337.png" --out-dir "$OUT_DIR" --mode all --samples 4

# 4. E3b 第二步：240 帧线性 32-bit float R0/R1 差分渲染
blender --background --python-exit-code 1 --python "$OUT_DIR/scripts/step4_render_differential_r0_r1.py" -- \
  --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR" --mode all --samples 16

# 5. 全 240 帧线性合成、F1 vs F3、N/A/B_add/B_rel 量化评估与 RG16 打包
python3 "$OUT_DIR/scripts/step5_composite_and_evaluate.py" \
  --e1-dir "$E1_DIR" --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR"

# 6. 编码 11 路无标记 MP4、生成 7 张画板并打包审片页依赖
python3 "$OUT_DIR/scripts/step6_videos_and_boards.py" --out-dir "$OUT_DIR"
python3 "$OUT_DIR/scripts/build_e3_replay_assets.py" --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR"

# 7. 真实 Chromium 720p/1080p 审片页、门控与视频解码验收
python3 "$OUT_DIR/scripts/verify_e3_replay_browser.py" --out-dir "$OUT_DIR"

# 8. 空目录复跑核验、冻结 harbor_final_v1/freeze.json 与打包 ZIP
python3 "$OUT_DIR/scripts/build_e3_exchange_and_zip.py" \
  --e1-dir "$E1_DIR" --e2-dir "$E2_DIR" --plate-dir "$PLATE_DIR" --out-dir "$OUT_DIR" --zip-out ./exp_harbor_e3_v1.zip
```
