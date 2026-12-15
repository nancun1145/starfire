# W3 审片与交接指南（`exp_weathering_w3/`）

## 1. 审片入口（干净目录独立可开）

`exp_weathering_w3/` 为**自包含独立审片目录**（已通过隔离临时目录 Headless Chromium 720p/1080p QA，零父仓库依赖、零外网请求）：

```bash
# 在任意包含 exp_weathering_w3/ 的干净目录执行：
python3 -m http.server 8123
# 浏览器打开：
# http://127.0.0.1:8123/exp_weathering_w3/index.html
```

工作台包含 4 个核心视图：
1. **双镜实时切换与天气时钟**：同一天气时钟（`S0..S4` + `0–90 min` 连续滑杆 + 暂停快进）与独立动作帧（`f111 / f130 / f136 / f161`）自由切换；支持双镜同屏/单镜、720p/1:1 原尺寸、回望档位切换与 2 组可检出反例演示。
2. **回望 A/B/C 盲切 (S3)**：`shots/blind_m1_S3_01..03.png`（无任何字标/框线，快捷键 `1/2/3`），可折叠揭晓 `data/blind_m1_answer_key.json`。
3. **S3 往返片 & f111 同步干燥**：内置播放 `movies/w3_S3_roundtrip_f060_f164_720p.mp4`（105f 无字原速，切镜 `f116`/`f138`）与 `movies/w3_f111_dual_S2_S3_S4_720p.mp4`（暂停 `f111` 双镜同步干燥），附 `f115→f116` 与 `f137→f138` 边界实帧。
4. **定位图 / 反例门禁 / 字节账单**：全部 5 张高清展板（`board0`–`board4`）与每机位新增字节/6 桶保护实测表。

---

## 2. 交接包目录与文件读取边界（必须区分）

| 场景 | 读取路径 | 说明 |
|---|---|---|
| **离线审片（只看结果与交互）** | 仅需 `exp_weathering_w3/` 目录本身 | **零上游路径读取**；工作台读取本目录下的 `shots/`、`movies/`、`data/`、`layers/`（含已内置的 `layers/e0_ref/` 作业镜 D 掩码副本与 `layers/workbench_actor_protect/` 2.4 KB 动层保护图）。 |
| **01 团队将 W3 接入 M3 管线** | `exp_weathering_w3/exchange/weathering_w3_v1/` | **最小直读交接包**：直接读 `presets_w3.json`、`w3_shared_world_state.json`、`m1_stone_quay_C_noG_mask_rgba.png`（`53,409 B`）与 `m1_wood_jetty_B_writable_l8.png`（`534 B`，或直接复用 M1 已有 `receiver_deck.png` 占 `0 B`）；作业近景直接复用 W2b 交接包 `stone_quay_D_mask_rgba.png` + `wood_jetty_D_mask_rgba.png`（W3 零新增）。详见 `REUSE_AND_OMIT_GUIDE.md` 与 `CHANNEL_SPEC.md`。 |
| **从零重跑离线 Python 生成脚本** | 需同时挂载以下只读固定提交 | 仅重跑 `tools/step1..step3` 时需要从固定提交恢复上游静态/动态原始输入（见下表）。 |

---

## 3. 上游固定输入恢复方式（重跑脚本时使用）

所有上游严格只读，按以下固定 SHA 检出为只读 worktree 即可完整复现（不依赖其他对话的新提交）：

```bash
git fetch origin
# 1. W3 自身工作树（父提交 = W2b e01107a2e837e45ab7fda5f01d2112c04e83ba93，内含 plate_v1 与 w2b）
git worktree add ../starfire_w3 exp/weathering-w3
# 2. 只读上游：M3 晴天双镜
git worktree add --detach ../starfire_ro_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3
# 3. 只读上游：M1 回望静态与 3D 代理
git worktree add --detach ../starfire_ro_m1 c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431
# 4. 只读上游：M1b 补桥与双机位相机参数
git worktree add --detach ../starfire_ro_m1b 58be51168c2d30f4ef295117f5536641922d4895
```

完整文件校验清单见：
- 交接包清单（排除自身）：`exchange/weathering_w3_v1/freeze.json`
- 全目录校验和（排除自身）：`SHA256SUMS`
