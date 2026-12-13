# 实验 H1｜《星火》第一座环形轨道站本地交互验证台

本目录为《星火》科幻美术基准 **实验 H1（原画绘景固定件 + 局部真三维活动件）** 的独立隔离工作区，**0 修改**主工程任何文件。

## 快速启动方式

在仓库根目录 `/home/antigravity/nancun1145/starfire` 启动任意本地静态 HTTP 服务（需从仓库根启动以便只读加载 `../assets/maps/planet_albedo_*.webp`、`../js/world/shaders.js` 与 `../js/vendor/pixi-legacy.min.js`）：

```bash
python3 -m http.server 8123
```

随后在支持 WebGL2 的浏览器中打开：

- **H1 交互式验证台**：`http://localhost:8123/exp_orbit_station_h1/index.html`

> 快捷键：`Space` 播放/暂停 10 秒无缝循环，`H` 隐藏/显示全部 HUD（纯净 100% 画布）。

## 主要交付物索引

- **主报告与 H2 交接**：[`REPORT_H1.md`](REPORT_H1.md)｜[`HANDOFF_H2.md`](HANDOFF_H2.md)｜[`qa_report.json`](qa_report.json)
- **共用冻结设计配置（供 H1 / H2 / H3 原样读取）**：
  - [`station_spec.json`](station_spec.json)
  - [`assets/concept/concept_art_hero.png`](assets/concept/concept_art_hero.png)（Style E 原创概念定稿）
  - [`assets/concept/station_spec_blueprint.png`](assets/concept/station_spec_blueprint.png)（局部轴与米制标注总图）
- **主图与 10 秒回放**：
  - [`deliverables/h1_hero_main_1080p.png`](deliverables/h1_hero_main_1080p.png)（陆地母星 1080p 主图）
  - [`deliverables/h1_hero_ocean_1080p.png`](deliverables/h1_hero_ocean_1080p.png)（水栖母星冷色约束 1080p 主图）
  - [`deliverables/h1_workbench_ui_1080p.png`](deliverables/h1_workbench_ui_1080p.png)（交互台界面截图）
  - [`deliverables/h1_replay_10s.mp4`](deliverables/h1_replay_10s.mp4)（10 秒 30fps 无缝循环主回放）
  - [`deliverables/h1_replay_10s_strip.png`](deliverables/h1_replay_10s_strip.png)（6 帧分镜 + 250% 遮挡/进舱特写 + 3× 循环接缝实测）
- **遮挡、反例与三次单变量压力测试实锤图板**：
  - [`deliverables/h1_l0_planet_occlusion_board.png`](deliverables/h1_l0_planet_occlusion_board.png)（L0 母星自转与解析球体遮挡 4 联图板）
  - [`deliverables/h1_counterexamples_board.png`](deliverables/h1_counterexamples_board.png) 与 [`deliverables/h1_counterexample_compare.mp4`](deliverables/h1_counterexample_compare.mp4)（反例防幻觉 3×3 矩阵与动态视频）
  - [`deliverables/stress1_cargo_expansion_board.png`](deliverables/stress1_cargo_expansion_board.png)（压测 1：空接口加装货舱，重绘 `19.53%`）
  - [`deliverables/stress2_camera_b_20deg_board.png`](deliverables/stress2_camera_b_20deg_board.png)（压测 2：Camera B `-20°` 换机位，重绘 `97.27%`）
  - [`deliverables/stress3_sun_relight_board.png`](deliverables/stress3_sun_relight_board.png)（压测 3：A 机位翻转恒星光向，重绘 `79.84%`）
- **源代码与资产源文件**：
  - 前端渲染与校验：`js/station_math.js`、`js/glb_loader.js`、`js/h1_renderer.js`、`js/l0_occlusion_verifier.js`、`js/h1_app.js`
  - 局部 3D GLB：`assets/meshes/*.glb`（由 `tools/build_station_glbs.py` 生成）
  - 2D 透明固定绘片与重绘掩码：`assets/plates/*.png` & `plates_metrics.json`（由 `tools/build_painted_plates.py` 生成）
  - 工程总图与全量 QA/视频录制脚本：`tools/build_blueprint.py`、`tools/capture_and_qa.py`

## 复现构建与全量自动化 QA

```bash
python3 exp_orbit_station_h1/tools/build_blueprint.py
python3 exp_orbit_station_h1/tools/build_station_glbs.py
python3 exp_orbit_station_h1/tools/build_painted_plates.py
python3 exp_orbit_station_h1/tools/capture_and_qa.py --mode all
```
