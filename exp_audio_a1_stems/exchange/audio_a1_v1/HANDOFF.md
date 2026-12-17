# 星火 05 · A1 离线音频交接与复现手册（HANDOFF）

## 1. 独立离线审片入口（零外部依赖，拷贝至任意干净目录即可运行）

将 `exp_audio_a1_stems/exchange/audio_a1_v1/` 整体复制到任意本地干净目录，并在该目录下启动轻量静态服务（避免浏览器 `file://` 协议拦截 Web Audio `fetch`）：

```bash
cd audio_a1_v1
python3 -m http.server 8080
# 浏览器打开: http://localhost:8080/review_page.html
```

交接包内置完整审片资产（清单见自排除 `exchange/audio_a1_v1/freeze.json`）：
- **交互 Web Audio 混音审片台**：`review_page.html`（仓库根快捷入口 `exp_audio_a1_stems/index.html`）
- **18 条网页压缩 Ogg Opus 分轨**：`audio/web_ogg/*.ogg`（16 条生产分轨合计 **`1,905.33 KiB` / `1.86 MiB`** + 2 条负向 QA 反例）
- **3 张高清审片展板**：
  - `boards/board_01_loop_seams_waveforms_and_CE_A1_1.png`
  - `boards/board_02_spectrograms_loudness_and_antifatigue.png`
  - `boards/board_03_v4_mass_production_cost_rollup.png`
- **机读规范与台账**：
  - `AUDIO_LICENSE_LEDGER.json`（100% 原创 Python DSP，零第三方音频，MIT / CC BY 4.0）
  - `v4_production_cost_model.json`（Plan v4 §10.5 跨生态/跨时代/音频实测成本与镜头级增量模型）
  - `data/a1_step1_synthesis_manifest.json`、`data/a1_step2_audit_results.json`、`data/a1_step3_webaudio_playwright_qa.json`

---

## 2. 从零确定性复现命令（零上游大文件依赖）

在仓库根目录（分支 `exp/audio-a1-stems`）下顺序执行即可 100% 复现全部 18 条 `48 kHz / 16-bit WAV` 母带、Ogg Opus 压缩分轨、硬门禁审计、Playwright 浏览器验真、3 张展板与冻结清单：

```bash
# 1) 100% 确定性 DSP 合成全部 16 条生产分轨 + 2 条负向反例（WAV 母带 + OGG Opus）
python3 exp_audio_a1_stems/scripts/step1_synthesize_stems.py --out-dir exp_audio_a1_stems

# 2) 全量硬门禁审计（接缝 0 爆音、LUFS/TruePeak 0 削波、PyAV、ffmpeg ebur128、锁相、60s 自相关防疲劳）
python3 exp_audio_a1_stems/scripts/step2_audit_seams_loudness_and_fatigue.py --exp-dir exp_audio_a1_stems

# 3) 生成版权台账、v4 成本模型、Web Audio 审片台、Playwright 无头 QA、3 张展板与自排除 freeze.json
python3 exp_audio_a1_stems/scripts/step3_build_boards_rollup_and_freeze.py --exp-dir exp_audio_a1_stems
```

---

## 3. 接入正式客户端的工程契约建议

1. **锁相叠轨契约**：陆地青铜（`land_bronze_music_16s.ogg`）与铁器（`land_iron_layer_16s.ogg`）必须使用**同一时钟起点**挂起循环，仅通过 `GainNode` 平滑淡入/淡出实现时代演进，严禁错时起播。
2. **质数周期错位防疲劳**：各生态音乐与环境轨保持各自原生循环长度（`16s / 23s / 19s`、`20s / 29s`、`24s / 31s`），切勿强制对齐长度；作业事件短音建议按可见画面事件触发并叠加 `±3%` 播放速率微抖动与轻度立体声声像摆位。
3. **跨生态 1.2 s 等功率交叉淡化**：使用 `cos / sin` 曲线做等功率淡变并经统一总线轻限幅器（`-3 dB` 软拐点），保障任何切换瞬间无音量塌陷、无爆音、真峰值严守 `≤ -1.0 dBTP`。
4. **线下真人复核提醒**：建议审片人佩戴监听耳机重点复听 ① `review_page.html` 中 8 条循环轨的“跳接缝前 2s 试听”按钮与 `CE-A1-1 / CE-A1-2` 反例对比，② 青铜↔铁器叠入时的和声贴合度与繁荣度滑杆动态变化。
