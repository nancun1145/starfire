# 星火 05 · H4c 交接指南（HANDOFF）

## 1. 一句话交接摘要

- **结论**：
  1. H3b `t = 8.0 s` 飞船透底疑点已关闭（720p/1080p 其余不透明场景与导引灯严格 `0 px` 越界，强制不透明后飞船内部归零），见 [`SHUTTLE_ATTRIBUTION_ERRATA.md`](./SHUTTLE_ATTRIBUTION_ERRATA.md)。
  2. H4 标准连接环单件局部结构层 `B` 结论为 **`仅近景 B`**（近景穿环 `cam_diag_closeup` 与扩建环近距检视下内孔壁面、中槽、鞍座与外甲台阶清晰可读且零压黑、零偏色、零越界；远景 `cam_hero_oblique` 正常 720p 画幅无稳定目视增益）。
  3. 三节扩建实测证明 `ring_1` 与 `ring_0` 绑定完全同一 `WebGLTexture` 句柄与单份贴图（每多 1 环 **`+0 B / +0 MB / +0 draw / +0 重烘`**）。
- **供 04 读取的接入规范**：[`RING_STRUCT_SPEC.md`](./RING_STRUCT_SPEC.md)（独立于实例数量和相机，含开关、8 分带局部坐标公式、固定原型哈希与贴图绑定）。
- **交接冻结包**：[`exchange/elevator_h4c_v1/`](./exchange/elevator_h4c_v1/)（清单 [`freeze.json`](./exchange/elevator_h4c_v1/freeze.json) 严格排除自身，并已在隔离干净目录中通过无头 Chromium 0-404 / 0-error 实测打开）。

---

## 2. 审片与可运行入口

1. **实时交互式 WebGL2 A/B 盲切入口**（需在仓库根目录启动本地静态 HTTP 服务，复用只读上游 `exp_elevator_h4/`）：
   ```bash
   python3 -m http.server 8095
   # 浏览器打开：
   # http://127.0.0.1:8095/exp_elevator_h4c/index.html
   ```
   - 快捷键：`Space` 同帧原地盲切 A/B、`R` 盲切揭晓、`1/2/3/4` 切换 `A / B / B_soft / Fail CE`、`H` 隐藏面板；支持 2 节/3 节扩建、换光、换甲、一键还原及内嵌查看所有静态板图。
2. **独立离线审片包入口**（可复制至任意干净目录直接打开，不依赖上游大文件）：
   ```bash
   python3 -m http.server 8096 --directory exp_elevator_h4c/exchange/elevator_h4c_v1
   # 浏览器打开：
   # http://127.0.0.1:8096/review_page.html
   ```

---

## 3. 固定上游依赖与校验（不整树复制）

| 依赖项 | 固定提交 | 仓库相对路径 | 字节 | SHA-256 |
| :--- | :--- | :--- | ---: | :--- |
| H4 标准连接环母件（正常孔） | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | `exp_elevator_h4/exchange/elevator_h4_v1/prototypes/coupling_ring.glb` | 796,040 | `6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65` |
| H4 场景与相机规范 | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | `exp_elevator_h4/elevator_spec.json` | 23,353 | `c9ea7dfa16b90e9eb9c6b3b8da6274259b29078356ecf67fb0b3ca98532a14c1` |
| H4 攀爬器（仅反例使用） | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | `exp_elevator_h4/exchange/elevator_h4_v1/prototypes/climber_body.glb` | 1,400,288 | `d755405a8a0579d319eb3d482411aac5795fc9c202946521fd702806b6a4c560` |
| H3b 飞船勘误目标（只读） | `348adc5060071b2c1050f2f399ab8b07004d3143` | `exp_orbit_h3b/web/render_harness.html` | — | 只读复核，未做任何修改 |
| H2 v2 配对复核（只读） | `d038e3a0a41a059a11b6ce3049193d21c999c9f2` | `exp_orbit_h2_compare/` | — | 仅复核 H3b 飞船深度/模板淡出管线 |

---

## 4. 全流程复现命令（在仓库根目录执行）

```bash
# 1. 复现 H3b t=8.0s 飞船透底归因与强制不透明审计（传入只读 H3b 检出目录）
python3 exp_elevator_h4c/tools/audit_h3b_t8_shuttle_attribution.py --h3b-repo ../work_h3b_repo

# 2. 复现 coupling_ring.glb 几何与 UV0 重叠审计
python3 exp_elevator_h4c/tools/inspect_coupling_ring.py

# 3. 复现单件连接环局部 BVH 烘焙（Clean B + 烘入车影 Fail CE，Blender 4.0.2）
blender --background --python-exit-code 1 --python exp_elevator_h4c/tools/bake_coupling_ring_h4c.py

# 4. 复现双机位三代表帧 720p/1080p 门禁与零越界校验
python3 exp_elevator_h4c/tools/run_h4c_eval.py --phase gate

# 5. 复现近景穿环原速短片、三节同句柄复用、换光/换甲/还原、反例抓错及同步基准
python3 exp_elevator_h4c/tools/run_h4c_eval.py --phase full_verify --decision closeup_only --tier B

# 6. 复现冻结包生成、干净目录无头打开校验与 ZIP 打包
python3 exp_elevator_h4c/tools/package_h4c_v1.py
```

---

## 5. 边界与未测项提醒

- **未推送声明**：本轮仅完成本地独立分支 `exp/elevator-h4c` 提交与可下载 ZIP 打包，**尚未推送至 GitHub 远端**（需明确推送授权后再执行）。
- **未测项**：
  - 物理 GPU 实时帧率与编译耗时：**未测**（仅完成 Chromium ANGLE SwiftShader CPU 软件同步实测）；
  - 真人审片签收：**待真人反馈**。
- **严格未改动范围**：未修改 `exp_elevator_h4/`、`exp_orbit_h3b/`、`exp_orbit_h3/`、H4b 合批/运镜、任何游戏代码或其他分支。
