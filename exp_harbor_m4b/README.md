# exp_harbor_m4b — M4b 棚下看船与搬运工返程

- **目标**：沿用锁定 `M4` 净底与 `Cam_M4_Shelter`（`1344 × 756`, `24 fps`），以最少新增动态层（`6.63 MiB` 精裁透明层）在 `f111–161`（`51` 帧，`2.125 s`）验证船体吃水/防穿帮有限倒影/轻波（**B 档**）与校准 E6 成片 B 搬运工返程及脚底接触影（**C 档**）。
- **核心文档与入口**：
  - 实验报告：[REPORT.md](./REPORT.md)
  - 交接与复现手册：[HANDOFF.md](./HANDOFF.md)
  - 冻结交接包清单：[exchange/shelter_m4b_v1/freeze.json](./exchange/shelter_m4b_v1/freeze.json)
  - 离线交互审片台：[replay/index.html](./replay/index.html)（从仓库根运行 `python3 exp_harbor_m4b/scripts/serve_replay.py --root . --port 8797`）
  - 24 fps 无字短片：[B 档（船+水线，安静观景）](./movies/m4b_tierB_ship_water_f111_161_unmarked.mp4) ｜ [C 档（船水+搬运工起吊落舱返程）](./movies/m4b_tierC_ship_water_worker_f111_161_unmarked.mp4)
  - 可编辑源文件：[scene/scene_m4b_shelter_motion.blend](./scene/scene_m4b_shelter_motion.blend)
  - 审图板：[1 三帧分档](./qa/boards/m4b_board1_3frames_tiers_ABC.png) · [2 2×细节](./qa/boards/m4b_board2_2x_details_water_feet_occlusion.png) · [3 错误反例](./qa/boards/m4b_board3_catchable_error_traps.png) · [4 浏览器验收](./qa/boards/m4b_board4_browser_qa_proof.png)
