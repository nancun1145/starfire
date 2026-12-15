# 星火 05 · H5 跨尺度识别交接说明（`elevator_h5_v1`）

本目录交接 **H5 从母星全景认出同一座电梯** 的完整离线分镜、全球-局部参数契约、可编辑三维源文件与经干净目录试开校验的冻结审片包。

## 1. 审片入口与文件边界（明确哪些可独立打开 / 哪些须从实验根目录或上游读取）

| 入口 / 文件 | 位置 | 能否从孤立的 `exchange/elevator_h5_v1/` 独立打开？ | 用途说明 |
| :--- | :--- | :---: | :--- |
| **独立离线审片页（推荐主入口）** | `exchange/elevator_h5_v1/review_page.html` | **可以（100% 独立，经干净临时目录 Chromium 零 404 校验）** | 一页审看 9.40 s 无字/标注双版本短片、同机位 True vs Display 交互切换、全部 5 张审片板图与 Concept-First 分镜稿 |
| **完整报告与参数规范** | `exchange/elevator_h5_v1/REPORT.md`、`spec/h5_orbit_spec.json`、`reports/h5_continuity_audit.json`、`reports/video_manifest.json` | **可以（100% 独立）** | 查阅全球-局部参数对照、设施/任务映射、像素阈值表、H4b 弧度调整建议与实测审计结果 |
| **冻结清单（不含自身）** | `exchange/elevator_h5_v1/freeze.json` | **可以（100% 独立）** | 固定输入提交 SHA、14 项上游只读依赖哈希、全部冻结文件相对路径/字节/SHA-256 与未测项 |
| **实验根目录交互审片台** | `exp_elevator_h5/index.html` | **须在 `exp_elevator_h5/` 根目录读取** | 直接读取 `deliverables/` 下实时渲染产物，与离线审片页功能等价 |
| **可编辑三维 Blender 源文件** | `exp_elevator_h5/assets/scenes/h5_shot1_global_l0.blend`、`h5_shot2_mid_approach.blend` | **须在仓库根目录读取**（引用只读 `exp_elevator_h4/assets/`，避免重复拷贝 GLB） | 可直接在 Blender 4.0.2 中编辑母星半径、自转、赤道锚点、GEO/配重节点、系绳、灯光与三维相机轨迹 |
| **复现构建与打包脚本** | `exp_elevator_h5/tools/*.py`（亦备份于 `exchange/elevator_h5_v1/tools/`） | **重跑渲染须在仓库根目录读取上游只读目录** | 从固定上游提交（H4b `cf17f76a` + H4 `d9bd17ee`）无损复现静帧、板图、短片与冻结包 |

## 2. 上游只读依赖与零重复拷贝恢复方式

本交接包**不重复拷贝**上游 H4 `.glb` 模型、`planet_albedo_land.webp` 或 H4b 原始 MP4。若需在新环境重新渲染或编辑 `.blend`，请先从固定提交恢复只读上游：

```bash
git checkout cf17f76a196b02902dd302636d5f070f745d43f7 -- exp_elevator_h4b/ exp_elevator_h4/
```

参考上游固定提交：
- **父提交 / 04 · H4b**：`cf17f76a196b02902dd302636d5f070f745d43f7`（`exp_elevator_h4b/`，复用原片 `t_h4b = 1.00–5.20 s` 与规格契约）
- **H4 母件**：`d9bd17eeecd9cb7d17a48611d119a113ccb64d72`（`exp_elevator_h4/assets/`，复用母星贴图与 8 份原型 `.glb`）
- **05 · H4c 参考**：`c73b071fcded3661580b9f635198a4b949b66d66`（仅参考近景保色与通过范围，无运行时依赖）

## 3. 快速本地试开离线审片包

```bash
# 在任意干净目录拷贝 exchange/elevator_h5_v1/ 后启动本地静态服务：
python3 -m http.server 8080 --directory exp_elevator_h5/exchange/elevator_h5_v1
# 浏览器打开 http://localhost:8080/review_page.html
```

## 4. 下游集成提醒与未测项

1. **设施与任务 ID 对齐**：下游场景与 UI 请统一沿用 `sf_orbital_elevator_eq01` → `sf_orbital_elevator_10seg` → `ring_0` 与 `trip_h4b_seg0_to_seg1_local56m`（明确标注 56 m 为轨道端 `11.67%` 局部行程）。
2. **严守尺度红线**：切勿在 L0 启用 `CE1_Counterexample_Hidden` 放大假塔体；若未来剧情将十节站从 `842 km` 近地中继调整至 `35,786 km` GEO，请严格遵循 [`REPORT.md`](./REPORT.md) 第 3.3 节最小局部镜头调整建议，切勿擅改历史 H4b 分支。
3. **未测项**：真人审片盲测反馈、实时引擎集成后的物理 GPU 帧率、以及太空电梯真实力学平衡/施工工期/正史设定（当前 `6,378 / 35,786 / 62,000 km` 仅为明确标注的类地构图测试值）。
