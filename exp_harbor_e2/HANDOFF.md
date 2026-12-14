# 《星火》01　E2 总交接与复跑手册（`HANDOFF.md`）

本文件面向审片、验收复现与后续分支管理；面向下游 **05 油画合成 / E3** 的完整技术合同（坐标、深度、色彩、光照、ID、去工人重算与无本机依赖操作步骤）请同步查阅同级 [`HANDOFF_E3.md`](HANDOFF_E3.md)（已原样冻结于 `exchange/e2_v1/HANDOFF_E3.md`）。

---

## 1. 交付状态与冻结清单哈希

- **基线仓库与父提交**：`nancun1145/starfire` · `exp/harbor-e1` @ `527d246b96fbe31cb5b63cf31165407db6607922`
- **新增目录**：仅新增 `exp_harbor_e2/`（上游 `exp_harbor_e1/` 及其他分支零改动）
- **远端推送状态**：已获明确授权，提交并推送至独立分支 `exp/harbor-e2`（不强推、不合并 `main`；父提交 `527d246b96fbe31cb5b63cf31165407db6607922` 与 `exp/harbor-e1` 保持只读不变），同时保留仓库外可下载 ZIP `exp_harbor_e2_v1.zip`
- **冻结交接包**：`exp_harbor_e2/exchange/e2_v1/`（194 个数据文件 + `freeze.json`，净体积 `23.83 MB`）
- **冻结清单哈希（排除清单自身）**：
  - `exp_harbor_e2/exchange/e2_v1/freeze.json` SHA-256 = **`13d8002fc56e7499ec86f624cf051377e70d03e6146f4d69cca42a1661af255b`**
- **未测项清单**：
  1. 真人原速观看无标记 10 秒视频与审片页的主观反馈；
  2. 真机物理 GPU 与实际桌面/移动端浏览器帧时；
  3. 与 05 最终油画底图的端到端实景合成。

---

## 2. 快速看片与交互审片

1. **无标记 10 秒动作回放**（专供原速真人观感）：直接播放 `exp_harbor_e2/movies/e2_unloading_unmarked.mp4`（`1344×756`、`24 fps`、H.264，无任何标注/HUD）。
2. **逐帧交互审片页（预烘焙多层回放，非实时 3D）**：
   - 双击或用浏览器打开 `exp_harbor_e2/replay/index.html`（已内置 `e2_replay_bundle.js`，支持离线 `file://` 与任意静态 HTTP 服务，如 `python3 -m http.server -d exp_harbor_e2 8080` 后访问 `/replay/index.html`）。
   - URL 测试示例：
     - `/replay/index.html` → 明确展示“动作演示（默认 C13）”；
     - `/replay/index.html?sample=H04_c_art_all_s2_demo` → 单独标“手填演示”；
     - `/replay/index.html?sample=` 或 `?sample=missing-id` 或 `?sample=C01_river_locked_s0` → 停播、清空旧画布并说明原因。
   - 快捷键：`F` 切换纯画面，`Space` 播放/暂停，`←`/`→` 逐帧步进。

---

## 3. 全流程参数化复跑命令（零本机路径）

在仓库根目录下执行（路径均已参数化，可传 `--e1-dir` / `--out-dir` / `--e2-dir` 指向任意目录）：

```bash
# Step 1: 生成并校验 8 组只读样本包 + 运行 245 项状态门控/异步乱序单测
python3 exp_harbor_e2/scripts/build_e2_samples.py \
  --e1-samples exp_harbor_e1/data/e1_samples.json \
  --d1-samples <PATH_TO_D1_SAMPLES_JSON> \
  --out exp_harbor_e2/replay/e2_samples.json
node exp_harbor_e2/scripts/verify_state_gate_e2.js

# Step 2: 离线渲染静态底图、240 帧三独立动态层+投影、可再照明场景与三项真实故障
blender --background --python-exit-code 1 --python exp_harbor_e2/scripts/build_e2_scene_and_layers.py -- \
  --e1-dir exp_harbor_e1 --out-dir exp_harbor_e2 --mode all --samples 4
blender --background --python-exit-code 1 --python exp_harbor_e2/scripts/build_e2_scene_and_layers.py -- \
  --e1-dir exp_harbor_e1 --out-dir exp_harbor_e2 --mode faults --samples 4

# Step 3: 全序列正向米深度合成、消融/关层核查、脚部锁定、三故障盲检、无标记视频与离线审片包
python3 exp_harbor_e2/scripts/composite_e2_sequence.py --e1-dir exp_harbor_e1 --e2-dir exp_harbor_e2
python3 exp_harbor_e2/scripts/verify_e2_qa.py --e1-dir exp_harbor_e1 --e2-dir exp_harbor_e2
python3 exp_harbor_e2/scripts/build_e2_replay_bundle.py --e2-dir exp_harbor_e2

# Step 4: 真实 Chromium 720p / 1080p 审片页与 MP4 解码验收
python3 exp_harbor_e2/scripts/verify_e2_replay_browser.py --e2-dir exp_harbor_e2

# Step 5: 空目录确定性复跑验证 + 冻结 exchange/e2_v1/freeze.json + 打可下载 ZIP
python3 exp_harbor_e2/scripts/build_e2_exchange_and_zip.py \
  --e1-dir exp_harbor_e1 --e2-dir exp_harbor_e2 --zip-out <OUT_ZIP_PATH>
```

> 注：若在含 pyenv 的环境中以 Python 调用系统 `/usr/bin/blender`，请确保 Blender 进程读取系统 `numpy`（`build_e2_exchange_and_zip.py` 已内置环境隔离逻辑；详见 `exchange/e2_v1/deps_lock.json`）。
