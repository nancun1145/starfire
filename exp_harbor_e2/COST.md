# 《星火》01　E2 成本、返工、等待与产物盘点（`COST.md`）

本文件按实记录本轮 E2 实验的全部人工、工程返工、失败调用、等待耗时、外部费用与存储体积；未测量或无法得知的项目均如实填**未知**。

---

## 1. 人工投入与外部费用

| 项目 | 记录值 | 说明 |
| :--- | :--- | :--- |
| **人工审核与观看投入** | **未知（待人工参与）** | 尚未由真人原速观看无标记 10 秒视频 `movies/e2_unloading_unmarked.mp4` 或操作 `replay/index.html`；待人工反馈后补充。 |
| **付费 API / 云端算力 / 密钥申请** | **`$0`（无）** | 全程仅使用当前容器内已获准的本地工具（Blender 4.0.2、Python 3.12、Node.js 22、Playwright Chromium），零付费、零外部上传。 |
| **子智能体调用** | **`0` 次** | 严格遵守“只做本实验，独立完成，不安排子智能体”。 |

---

## 2. 真实工程返工、失败调用与排查记录（完整台账）

| 序号 | 阶段 | 遇到的真实失败 / 缺陷 | 根因定位 | 修正方案与额外消耗 |
| :---: | :--- | :--- | :--- | :--- |
| **1** | 初始渲染 | Blender Cycles 报错 `Build without OpenImageDenoiser` | 预装 Ubuntu Blender 4.0.2 未编译 OIDN 降噪库 | 显式关闭 `scene.cycles.use_denoising = False`，约 1 分钟排查。 |
| **2** | 轨迹锁死 | 首轮 `KeyError: 'pelvisWorld'` 且持箱段箱高偏移 `0.031 m`、收尾骨盆上下浮偏移 `0.0087 m` | `motion.json` 实际键名为 `pelvis.worldXYZ`，重算持箱高未直接锁 E1 `cratePose` | 改用 `pelvis.worldXYZ` 并直接锁死 `f0..119` 箱位与 `bob`，最终与 E1 最大偏差压至 `0.008–0.186 mm`。 |
| **3** | 手箱接触 | `f118–119` 拇指出现 `-8.9 mm` 穿箱 | 拇指代理骨施加了 `+0.16 * inward_n` 内倾角 | 移除拇指内倾偏置并增加握持外法向贴合容差，`f112–140` 最大穿箱降至 **`0.00 mm`**。 |
| **4** | 阴影提速 | 整屏混合阴影捕捉器单帧耗 `5.2 s` 且停泊船水影 `1 spp` 颗粒粗 | 将整船与工人/木箱投影绑在同一全屏通道重渲 240 帧 | 拆分为紧贴 `worker+crate` 的 ROI 栈桥投影 + `f>=92` 去重缓存 `4 spp` 停泊船水影，提速约 4 倍且消除水影噪点。 |
| **5** | ROI 渲染 | 关键帧 `min2DDist` 一度为 `None` | 烘焙 240 帧动画到 `.blend` 后，渲染 ROI 时 `scene.frame_set(1)` 将已手工摆姿的对象重置回第 1 帧 | 在保存 `scene_e2.blend` 与导出 `.glb` **之后**调用 `animation_data_clear()` 仅清理内存动画句柄，再执行逐帧精确渲染。 |
| **6** | 离手视觉 | 初版左手向侧方甩出 `+0.145 m`，导致 `f121–124` 左手从相机视角横穿箱角造成二维假重叠 | 侧向回摆方向与 `Cam_E0_Work` 视线正交但投影穿过箱体后角 | 改为向胸腹下后方自然回撤（`-fwd*0.43, -up*0.29, +side*0.04`），使 `f122` 双手零重叠、`f123` 屏幕空隙达 `2.61 px`。 |
| **7** | **像素级对齐（关键返工）** | ①初版 240 帧脚部锁定漂移升至 `0.877 / 1.566 / 1.852 px`（高于 E1 `0.535 / 1.127 / 1.360 px`）；②首轮改 `use_crop_to_border=False` 后全帧 EXR/PNG I/O + Python 像素切片慢 4 倍，在 **600 s 时触发超时取消**（1 次失败运行） | Blender `use_crop_to_border=True` 内部以 float32 四舍五入 ROI 边界，导致奇数 ROI 在 `f197/201/203` 产生 `±1.00 px` 偏移 | 改用 `use_crop_to_border=True` 叠加 **`+0.25 px` 边界偏置** + C 级 `foreach_get` 读取缓冲区，单次全量 240 帧重渲耗时 `452.2 s`，实现 `0.0000 px` 对齐误差，1× 脚部锁定精确复现 E1（`0.5348 / 1.1271 / 1.3602 px`，竖向 `1.0991 px`）。 |
| **8** | 故障与跨帧 QA | ①故障 3 起始帧偏至 `f137`；②故障 2 极限伸展后需无量纲判据；③`dt=4` 在 `f64→f68` 因摆动左腿遮挡 62% 右脚跟导致 `flat_contact_uv` 误算 `2.18 px` | ①`5.6666667 > 136/24` 浮点边界；②绝对间隙阈值在满臂伸展后偏紧；③跨帧回退分支未验双段均未遮挡 | 分别修正为 `t_land = 136/24 - 1e-6`、相对箱位移比 `< 0.50`、以及跨帧回退仅比较双帧均无遮挡脚段，全场景与三项故障均 100% 通过。 |
| **9** | 浏览器 QA | ①首轮真实 Chrome 测试在 `<video>` 段挂起 180 s 后手动取消；②次轮 `sampleMatrix` 误读 `st.canPlay` 字段报错退出码 `1` | ①`page.set_content` 先设 `src` 后挂 `onloadedmetadata` 导致本地小视频事件先触发而 Promise 永不返回；②状态对象实为 `canPlayHarborDemo` | 改为先挂监听再设 `v.src` 并加 15 s 超时保护，修正字段名后 720p/1080p 与视频解码 35 s 内全通过。 |
| **10** | 空目录复跑 | 首次由 `/opt/pyenv/shims/python3` 拉起系统 `/usr/bin/blender` 在 `1.65 s` 内静默空退出 | pyenv `PATH` 覆盖导致系统 Blender 内嵌 Python 找不到系统 `numpy`，且未传 `--python-exit-code 1` | 子进程剔除 `PYENV_*` 与 pyenv `PATH` 并加 `--python-exit-code 1` 后，空目录复跑 `94.57 s` 13/13 文件字节一致。 |

---

## 3. 计算与等待耗时分列

| 环节 | 有效单次耗时 | 返工/取消浪费估算 | 备注 |
| :--- | :---: | :---: | :--- |
| 终版 240 帧独立层 + 18 关键帧 + 重光照渲染 | `452.2 s` | ~`1150 s`（含 1 次首版全渲 + 1 次 600s 超时取消） | Blender 4.0.2 Cycles CPU 4 spp（2 vCPU） |
| 终版三项故障注入实渲 | `56.2 s` | ~`55 s` | 真实渲染左脚滑/手迟放/箱穿凳 |
| 全序列深度合成 + 消融 + 关层核查 | `62.4 s` | ~`65 s` | `/usr/bin/python3` + numpy |
| 无标记 10s H.264 编码 + 脚部/故障 QA + 7 展板 | `16.6 s`（复跑 `8.8 s`） | ~`20 s` | Pillow + PyAV |
| 真实 Chromium 720p/1080p 审片页与视频 QA | ~`43 s` | ~`220 s`（含 1 次 180s `<video>` 挂起取消 + 1 次字段修正重跑） | Playwright Chromium 159（SwiftShader） |
| 空目录确定性复跑 + 冻结 `freeze.json` | `94.57 s` | `1.65 s`（pyenv 环境隔离首败） | 13 项核心文件字节级 SHA-256 一致 |
| 节点状态门控单元测试（245 项） | `< 1 s` | `0 s` | 一次通过 |

---

## 4. 存储体积盘点

| 路径 | 占用体积 | 说明 |
| :--- | :---: | :--- |
| `exp_harbor_e2/`（整目录，已清理 `.blend1` 与临时 raw RGB） | **`208 MB`** | 含完整 240 帧独立层、审片页、QA 展板、故障实渲与冻结交接包 |
| ├─ `exp_harbor_e2/layers/` | `96 MB` | 静态底图 + 18 帧全图关键帧 + 240 帧 ROI 序列（3 动态层 + 投影 + 深度 + ID） |
| ├─ `exp_harbor_e2/qa/` | `74 MB` | 240 帧遮挡后脚部 ID + 三项故障实渲 + 11 张展板/浏览器截图 + 9 份 QA JSON |
| ├─ `exp_harbor_e2/exchange/e2_v1/` | **`25 MB`**（精确字节 `23.83 MB`） | 面向 05/E3 的冻结最小完备交接包（194 个文件 + `freeze.json`） |
| ├─ `exp_harbor_e2/scene/` | `12 MB` | `scene_e2.blend` (`9.0 MB`) + `hero_ship_lod.glb` (`1.8 MB`) + `worker_e2.glb` (`351 KB`) + `crate_01.glb` (`19 KB`) + `transforms_and_lighting.json` |
| ├─ `exp_harbor_e2/movies/` | `1.5 MB` | `e2_unloading_unmarked.mp4` (`1.40 MB`) |
| ├─ `exp_harbor_e2/motion_e2.json` | `1.4 MB` | 240 帧动作真值、勘误与箱身份合同 |
| ├─ `exp_harbor_e2/scripts/` | `608 KB` | 9 个全参数化零硬编码生成与验证脚本 |
| └─ `exp_harbor_e2/replay/` | `400 KB` | `index.html` + `state_gate_e2.js` + `e2_samples.json` + `e2_replay_bundle.js` (`253 KB`) |
| **仓库外可下载归档** `exp_harbor_e2_v1.zip` | 见最终打包日志与 `HANDOFF.md` | 位于仓库外上级目录，确保不污染 Git 工作区 |
