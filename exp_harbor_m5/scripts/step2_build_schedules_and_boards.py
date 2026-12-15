#!/usr/bin/env python3
"""
M5 Step 2: Generate machine-readable cut schedules, per-frame world source table (f060..f161),
and high-clarity offline QA comparison boards from the 0-LSB-verified 3-camera lossless cache.

Usage (from repo root):
  /usr/bin/python3 exp_harbor_m5/scripts/step2_build_schedules_and_boards.py \
      --lossless-dir /tmp/m5_lossless_cache \
      --m3-dir ../starfire_ref_m3/exp_harbor_m3 \
      --e6-dir ../starfire_ref_e6/exp_harbor_e6
"""

import argparse
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 24
WORLD_START = 60
WORLD_END = 161
TOTAL_FRAMES = WORLD_END - WORLD_START + 1  # 102 frames = 4.25s
SHELTER_START = 111
SHELTER_END = 161
LANDING_EVENT_FRAME = 136
RELEASE_EVENT_FRAME = 120


def load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cut_cam_for_frame(cut_id: str, wf: int) -> str:
    if cut_id == "cutA_2cam":
        if wf <= 115:
            return "Cam_E0_Work"
        if wf <= 137:
            return "Cam_M1_Lookback"
        return "Cam_E0_Work"
    if cut_id == "cutB1_3cam_initial":
        if wf <= 95:
            return "Cam_M1_Lookback"
        if wf <= 137:
            return "Cam_E0_Work"
        return "Cam_M4_Shelter"
    if cut_id == "cutB2_3cam_revised":
        if wf <= 95:
            return "Cam_M1_Lookback"
        if wf <= 143:
            return "Cam_E0_Work"
        return "Cam_M4_Shelter"
    if cut_id == "cutB_tail_work_ablation":
        if wf <= 95:
            return "Cam_M1_Lookback"
        return "Cam_E0_Work"
    raise ValueError(f"Unknown cut_id: {cut_id}")


CAM_TO_DIR = {
    "Cam_E0_Work": "work",
    "Cam_M1_Lookback": "lookback",
    "Cam_M4_Shelter": "shelter",
}

CAM_SHORT = {
    "Cam_E0_Work": "WORK (E0)",
    "Cam_M1_Lookback": "LOOKBACK (M1)",
    "Cam_M4_Shelter": "SHELTER (M4b-C)",
}

CAM_COLOR = {
    "Cam_E0_Work": (62, 168, 255),
    "Cam_M1_Lookback": (245, 184, 65),
    "Cam_M4_Shelter": (110, 226, 152),
}


def load_img(lossless_dir: Path, cam_key: str, wf: int) -> Image.Image:
    return Image.open(lossless_dir / cam_key / f"f{wf:03d}.png").convert("RGB")


def build_schedules_and_tables(repo_root: Path, m5_dir: Path, m3_dir: Path, e6_dir: Path, lossless_dir: Path):
    m3_index = json.loads((m3_dir / "exchange/harbor_m3_v1/meta/m3_frame_index.json").read_text(encoding="utf-8"))
    m3_by_f = {int(r["worldFrame"]): r for r in m3_index["frames"]}

    m4b_meta = json.loads((repo_root / "exp_harbor_m4b/exchange/shelter_m4b_v1/meta/m4b_eval_and_world_table.json").read_text(encoding="utf-8"))
    m4b_by_f = {int(v["worldFrame"]): v for v in m4b_meta["frames"].values()}

    e6_tracks = json.loads((e6_dir / "exchange/motion_e6_v1/motion_e6_rig_tracks.json").read_text(encoding="utf-8"))
    e6_by_f = {int(r["frame"]): r for r in e6_tracks["frames"]}

    # Measure catchable error traps on lossless 1344x756 frames
    sh145_true = np.asarray(load_img(lossless_dir, "shelter", 145), dtype=np.int16)
    sh145_frozen = np.asarray(Image.open(lossless_dir / "faults/shelter_f145_frozen_f111_worker.png").convert("RGB"), dtype=np.int16)
    diff_frozen = np.abs(sh145_true - sh145_frozen)
    diff_frozen_max_px = diff_frozen.max(axis=2)
    frozen_changed_px = int((diff_frozen_max_px > 2).sum())
    frozen_max_lsb = int(diff_frozen.max())
    frozen_mean_changed = float(diff_frozen[diff_frozen_max_px > 2].mean()) if frozen_changed_px > 0 else 0.0

    # 1-frame sync offset trap: Work f136 (crate settled on T7) vs f135 (crate still mid-air)
    wk136 = np.asarray(load_img(lossless_dir, "work", 136), dtype=np.int16)
    wk135 = np.asarray(load_img(lossless_dir, "work", 135), dtype=np.int16)
    diff_off1_wk = np.abs(wk136 - wk135)
    diff_off1_wk_max = diff_off1_wk.max(axis=2)
    off1_wk_changed_px = int((diff_off1_wk_max > 2).sum())
    off1_wk_max_lsb = int(diff_off1_wk.max())

    # Also measure Shelter f145 vs f144 1-frame offset
    sh144 = np.asarray(load_img(lossless_dir, "shelter", 144), dtype=np.int16)
    diff_off1_sh = np.abs(sh145_true - sh144)
    diff_off1_sh_max = diff_off1_sh.max(axis=2)
    off1_sh_changed_px = int((diff_off1_sh_max > 2).sum())
    off1_sh_max_lsb = int(diff_off1_sh.max())

    # Measure water brightness / hue shift between Work f143 and Shelter f144 in water ROIs
    wk143 = np.asarray(load_img(lossless_dir, "work", 143), dtype=np.float32)
    sh144_f = np.asarray(sh144, dtype=np.float32)
    wk_water_mean = [round(float(x), 1) for x in wk143[320:520, 60:320].mean(axis=(0, 1))]
    sh_water_mean = [round(float(x), 1) for x in sh144_f[470:660, 720:1080].mean(axis=(0, 1))]

    # Build editable cut schedule
    cut_schedule = {
        "schema": "starfire.harbor.m5.cut_schedule.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "timeline": {
            "worldFrameStart": WORLD_START,
            "worldFrameEnd": WORLD_END,
            "closedIntervalFrameCount": TOTAL_FRAMES,
            "fps": FPS,
            "durationSec": round(TOTAL_FRAMES / FPS, 4),
            "noStretchRule": "Strictly f060..f161 (102f, 4.25s). Cam_M4_Shelter is never stretched to f164 or padded with duplicates.",
            "events": [
                {
                    "type": "SHIP_BERTH_STOP",
                    "worldFrame": 92,
                    "clipIndex": 32,
                    "timeSecFromF060": round((92 - WORLD_START) / FPS, 4),
                    "description": "Merchant boat finishes harbor approach and locks at berth (shipAssetFrame=92 for M3, 111 for M4b)."
                },
                {
                    "type": "CRATE_RELEASE",
                    "worldFrame": RELEASE_EVENT_FRAME,
                    "clipIndex": RELEASE_EVENT_FRAME - WORLD_START,
                    "timeSecFromF060": round((RELEASE_EVENT_FRAME - WORLD_START) / FPS, 4),
                    "description": "Worker releases crate over gunwale into free flight."
                },
                {
                    "type": "SHIPMENT_LANDED_SINGLE_FIRE",
                    "worldFrame": LANDING_EVENT_FRAME,
                    "clipIndex": LANDING_EVENT_FRAME - WORLD_START,
                    "timeSecFromF060": round((LANDING_EVENT_FRAME - WORLD_START) / FPS, 4),
                    "singleFire": True,
                    "simDispatch": 0,
                    "description": "Crate settles cleanly onto hull bench T7. Triggers exactly once per forward run; camera switch and scrub never double-count."
                }
            ]
        },
        "cameras": {
            "Cam_E0_Work": {
                "availableWorldFrameRange": [WORLD_START, WORLD_END],
                "tier": "M3_runtime_composited_work",
                "uniqueInfo": "唯一能近景无遮挡看清离手(f120)、过索飞行(f130)、木箱落入船舱 T7(f136)及甲板落影的机位。",
                "roleVerdict": "主流程核心机位（承担装卸、落舱确认与空手返程主叙事）。"
            },
            "Cam_M1_Lookback": {
                "availableWorldFrameRange": [WORLD_START, WORLD_END],
                "tier": "M3_runtime_composited_lookback",
                "uniqueInfo": "唯一能同时交代三拱实桥、山顶奇观/卫城、左右两岸空间方位与货船完整入港靠泊(f060-092)的全景机位。",
                "roleVerdict": "主流程开场建置机位（f060-095 交代桥港与停船，优于旧 M3 在 f116 抛箱瞬间切远的方案）。"
            },
            "Cam_M4_Shelter": {
                "availableWorldFrameRange": [SHELTER_START, SHELTER_END],
                "outOfRangePolicy": "worldFrame < 111 时在 UI 显式禁用棚下按钮；若拖动回退至 f060-110，立即按当前剪辑/作业镜回退并清缓存，零残帧显示。",
                "tier": "M4b_TierC_dynamic (f111-161); M4b_TierB_idle_only when no work",
                "uniqueInfo": "唯一提供 1.60 m 人眼高度、木棚顶檐/立柱近景纵深、工人正面走近镜头以及仰视晴空与桥孔 1 尺度的沉浸视角。",
                "roleVerdict": "不进当前主流程默认自动剪辑；保留为玩家自由观景/手选机位（f111-161 动态 C 档可随时同帧手切，无作业时用 B 档慢波观景）。"
            }
        },
        "editorialVerdict": {
            "recommendedDefaultMainFlow": "cutB_tail_work_ablation",
            "shelterPlacement": "PLAYER_FREE_VIEW_AND_MANUAL_SELECT_ONLY",
            "futureUpgradeCondition": "若后续版本扩拍工人走回木棚下方的完整返程（使棚下段至少 >= 48 帧 / 2.0 s，如延伸至 f192+），则可启用 cutB2_3cam_revised 风格的三镜自动收尾。",
            "summaryZh": "通过同开头一键消融对照（cutB_tail_work_ablation vs cutB1/cutB2），确认三镜 B 相对旧两镜 A 的主要清晰度提升来自前两镜分工改序（f060-095 回望交代桥港停泊 + f096 起切作业镜连续看清抛箱落舱），而非尾段切进棚下。在不硬伸 f161 的约束下，B1（f138 切棚下）仅留 2 帧落箱停顿且工人背身切入再原地转身，造成折返错觉；修订版 B2（延后 6 帧至 f144 动作切入）虽修正了落箱停顿（8 帧 = 0.33 s）与转身衔接，但棚下段仅余 18 帧（0.75 s），不足以消化 ~120° 反打机位跳变与水面亮色切换。因此推荐两镜 B_tail_work（f060-095 回望 -> f096-161 作业）为当前主流程默认，棚下机位留作玩家自由观景与 f111-161 手切。"
        },
        "cuts": {
            "cutA_2cam": {
                "labelZh": "两镜基线 A（旧 M3 切点截齐 f161）",
                "status": "baseline_retired",
                "isDefaultMainFlow": False,
                "camerasUsed": ["Cam_E0_Work", "Cam_M1_Lookback"],
                "segments": [
                    {"camera": "Cam_E0_Work", "startWorldFrame": 60, "endWorldFrame": 115, "frameCount": 56, "durationSec": round(56 / FPS, 4), "note": "进港靠泊与携箱蓄力"},
                    {"camera": "Cam_M1_Lookback", "startWorldFrame": 116, "endWorldFrame": 137, "frameCount": 22, "durationSec": round(22 / FPS, 4), "note": "关键抛箱/落舱段切远景（信息损失，货箱过小）"},
                    {"camera": "Cam_E0_Work", "startWorldFrame": 138, "endWorldFrame": 161, "frameCount": 24, "durationSec": round(24 / FPS, 4), "note": "切回作业镜看转身空手返程"}
                ],
                "assessmentZh": "公平基线。缺点明显：在最核心的发力抛箱与落舱段（f116-137）切远至回望镜，导致观众最难看清货箱何时离手、如何落入船舱。"
            },
            "cutB1_3cam_initial": {
                "labelZh": "三镜初版 B1（候选切点 f096 / f138）",
                "status": "rejected_after_visual_audit",
                "isDefaultMainFlow": False,
                "camerasUsed": ["Cam_M1_Lookback", "Cam_E0_Work", "Cam_M4_Shelter"],
                "segments": [
                    {"camera": "Cam_M1_Lookback", "startWorldFrame": 60, "endWorldFrame": 95, "frameCount": 36, "durationSec": round(36 / FPS, 4), "note": "全景交代三拱桥港、货船入港并在 f092 停稳（含 3 帧稳船停顿）"},
                    {"camera": "Cam_E0_Work", "startWorldFrame": 96, "endWorldFrame": 137, "frameCount": 42, "durationSec": round(42 / FPS, 4), "note": "中近景连续看清制动、下蹲、f120 离手、f130 过索、f136 落舱 T7"},
                    {"camera": "Cam_M4_Shelter", "startWorldFrame": 138, "endWorldFrame": 161, "frameCount": 24, "durationSec": round(24 / FPS, 4), "note": "f138 切棚下（落舱仅停 2 帧=0.083s，且工人 yaw=2.194rad 仍背对棚下镜头）"}
                ],
                "assessmentZh": "审原片后淘汰。f095->f096 极顺，但 f137->f138 存在两项硬伤：① f136 落箱后仅 2 帧箱子便因棚下低机位 0% 可见而瞬间消失；② f138 工人刚启动转身（完成度 0.9%），背身切入反打机位后再原地旋转 192°，引发折返错觉。"
            },
            "cutB2_3cam_revised": {
                "labelZh": "三镜修订 B2（仅延后第二切点 6 帧至 f144）",
                "status": "best_3cam_reference_not_default",
                "isDefaultMainFlow": False,
                "camerasUsed": ["Cam_M1_Lookback", "Cam_E0_Work", "Cam_M4_Shelter"],
                "segments": [
                    {"camera": "Cam_M1_Lookback", "startWorldFrame": 60, "endWorldFrame": 95, "frameCount": 36, "durationSec": round(36 / FPS, 4), "note": "全景交代桥港与靠泊停稳"},
                    {"camera": "Cam_E0_Work", "startWorldFrame": 96, "endWorldFrame": 143, "frameCount": 48, "durationSec": round(48 / FPS, 4), "note": "落舱后保留 8 帧（0.333s）清晰停顿，并让工人转体至 33.4% 面向右岸木棚"},
                    {"camera": "Cam_M4_Shelter", "startWorldFrame": 144, "endWorldFrame": 161, "frameCount": 18, "durationSec": round(18 / FPS, 4), "note": "动作切入（yaw=3.658rad，完成 44.5% 转身），顺势正面走向棚下镜头"}
                ],
                "assessmentZh": "在严格不拉伸 f161 前提下唯一有明确理由的修订三镜剪法，完整修复了 B1 的落箱停顿与背身折返错觉；但受限于 f161 硬截点，棚下段仅剩 18 帧（0.75 s），对 ~120° 反打机位与明亮晴空水面切换而言仍显仓促。作为三镜对比正片交付，供审片员与 B_tail_work 直观核验。"
            },
            "cutB_tail_work_ablation": {
                "labelZh": "两镜消融对照 B_tail_work（推荐主流程默认）",
                "status": "recommended_default_main_flow",
                "isDefaultMainFlow": True,
                "camerasUsed": ["Cam_M1_Lookback", "Cam_E0_Work"],
                "segments": [
                    {"camera": "Cam_M1_Lookback", "startWorldFrame": 60, "endWorldFrame": 95, "frameCount": 36, "durationSec": round(36 / FPS, 4), "note": "同 B1/B2 开头：全景交代桥港与靠泊停稳"},
                    {"camera": "Cam_E0_Work", "startWorldFrame": 96, "endWorldFrame": 161, "frameCount": 66, "durationSec": round(66 / FPS, 4), "note": "一键将尾段棚下切回作业镜：一镜连贯看清制动、离手、落舱、停顿、转身与空手返程"}
                ],
                "assessmentZh": "经一键消融验证后的最清楚主流程方案。仅用 1 次同轴推近切镜（f095->f096），彻底零空间迷向、零货箱瞬间消失、零反打亮色跳变，不看任何标注即可一眼看懂完整一趟运输。"
            }
        },
        "spatialAudit": {
            "normalPhysicalOcclusions": [
                {
                    "item": "棚下低机位 f136 落舱木箱 0.0% 可见",
                    "cameras": ["Cam_M4_Shelter"],
                    "measured": "raw_in_frame_px=1237, occluded_by_static_px=948, remaining occluded by near hull gunwale -> final_visible_px=0 (0.0%)",
                    "editorialHandling": "属物理视角正常遮挡；严格不用棚下镜头解释落箱，落舱确认由 Cam_E0_Work 承担。"
                },
                {
                    "item": "棚下视角货船下半船体被木栈桥与木桩遮挡约半数",
                    "cameras": ["Cam_M4_Shelter"],
                    "measured": "f111..f161 ship final_visibility_pct = 46.7%..49.4%（static_occluded=26,717 px）",
                    "editorialHandling": "真实码头近岸视距关系，增强栈桥前景纵深，非穿模或贴图错误。"
                },
                {
                    "item": "拱孔 2 远岸内港右侧码台被 2 号桥墩（Pier 2）遮挡",
                    "cameras": ["Cam_E0_Work"],
                    "measured": "6,608 px 正常被 Pier 2 遮挡；屋脊顶部在 y<0 自然出框",
                    "editorialHandling": "正常视锥与桥墩遮挡。"
                }
            ],
            "genuineSpatialContradictions": [
                {
                    "item": "拱孔 2 后方远岸石台小棚跨镜静景差异（既知遗留，不重画）",
                    "cameras": ["Cam_M1_Lookback", "Cam_E0_Work"],
                    "workRoiPx": [540, 0, 815, 52],
                    "workRoiAreaPct": round((275 * 52) / (1344 * 756) * 100.0, 2),
                    "lookbackRoiPx": [625, 290, 815, 405],
                    "impactOnM5Edit": "仅在 f095 回望 -> f096 作业切镜时发生，位于作业镜画面极顶边（y 0..52，占比 1.41%），远离中央下方货船与工人视觉焦点（y 175..525）；原速播放不阻断运输叙事理解，定格对照可见。棚下镜头（Cam_M4_Shelter）完全不拍到此区域（零影响）。严守只读纪律不重画。"
                }
            ],
            "crossCameraLightingAndShaderNotes": {
                "workWaterSampleMeanRgb": wk_water_mean,
                "shelterWaterSampleMeanRgb": sh_water_mean,
                "note": "Work/Lookback 沿用 E3 F1 船体法线+粗糙贴图，Shelter 沿用 M4b 程序微凹凸 F1 船体且面朝晴空亮水面（水面均值抬升），导致切入棚下存在轻度明度与水色抬升（符合暗檐下外望晴空的光学趋势，但在 0.75s 短切中会放大视觉跳变感）。"
            }
        },
        "catchableErrorTraps": {
            "trap1_frozen_stale_worker_layer": {
                "id": "TRAP_FROZEN_WORKER_F111_ON_F145",
                "camera": "Cam_M4_Shelter",
                "targetWorldFrame": 145,
                "staleWorkerWorldFrame": 111,
                "verdict": "FAIL_REJECT_STALE_WORKER_LAYER",
                "measuredPixelDiff": {
                    "changedPxGt2Lsb": frozen_changed_px,
                    "maxAbsDiffLsb": frozen_max_lsb,
                    "meanDiffOnChangedPxLsb": round(frozen_mean_changed, 2)
                },
                "whyCatchable": "在 f145 工人已转体 56% 准备空手返程时，强行混入冻结的 f111 持箱下蹲工人层，既出现已落舱木箱凭空重现手中的逻辑错误，又产生大面积像素跳变（实测 >2 LSB 差异像素数显性超标）。"
            },
            "trap2_off_by_one_frame_sync": {
                "id": "TRAP_OFF_BY_ONE_FRAME_SYNC",
                "examples": [
                    {
                        "camera": "Cam_E0_Work",
                        "expectedWorldFrame": 136,
                        "wrongDisplayedWorldFrame": 135,
                        "verdict": "FAIL_REJECT_OFF_BY_ONE_CONTACT",
                        "changedPxGt2Lsb": off1_wk_changed_px,
                        "maxAbsDiffLsb": off1_wk_max_lsb,
                        "whyCatchable": "f136 应触发 SHIPMENT_LANDED_SINGLE_FIRE 且木箱稳落船舱 T7（z=0.65m），错用 f135 时木箱仍悬空于 z=0.878m（差 0.228m），与落货计数事件脱节。"
                    },
                    {
                        "camera": "Cam_M4_Shelter",
                        "expectedWorldFrame": 145,
                        "wrongDisplayedWorldFrame": 144,
                        "verdict": "FAIL_REJECT_OFF_BY_ONE_SYNC",
                        "changedPxGt2Lsb": off1_sh_changed_px,
                        "maxAbsDiffLsb": off1_sh_max_lsb,
                        "whyCatchable": "同帧切换或播放时棚下晚 1 帧（yaw 滞后 0.385 rad = 22.1°），人体轮廓与落影立即检出整片像素偏移。"
                    }
                ]
            }
        }
    }

    # Build per-frame world source table (f060..f161 = 102 rows)
    rows = []
    for wf in range(WORLD_START, WORLD_END + 1):
        clip_idx = wf - WORLD_START
        r3 = m3_by_f[wf]
        r4 = m4b_by_f.get(wf)
        re6 = e6_by_f[wf]
        sh_avail = SHELTER_START <= wf <= SHELTER_END
        cams_avail = ["Cam_E0_Work", "Cam_M1_Lookback"] + (["Cam_M4_Shelter"] if sh_avail else [])
        event_type = None
        if wf == 92:
            event_type = "SHIP_BERTH_STOP"
        elif wf == RELEASE_EVENT_FRAME:
            event_type = "CRATE_RELEASE"
        elif wf == LANDING_EVENT_FRAME:
            event_type = "SHIPMENT_LANDED_SINGLE_FIRE"

        row = {
            "worldFrame": wf,
            "clipIndex": clip_idx,
            "timeSecFromF060": round(clip_idx / FPS, 4),
            "worldTimeSec": round(wf / FPS, 4),
            "cutA_cam": cut_cam_for_frame("cutA_2cam", wf),
            "cutB1_cam": cut_cam_for_frame("cutB1_3cam_initial", wf),
            "cutB2_cam": cut_cam_for_frame("cutB2_3cam_revised", wf),
            "cutB_tail_work_cam": cut_cam_for_frame("cutB_tail_work_ablation", wf),
            "camerasAvailable": cams_avail,
            "shelterAvailable": sh_avail,
            "shelterTier": "Tier_C_dynamic" if sh_avail else "UNAVAILABLE_OUT_OF_RANGE",
            "phaseE6": r3["phaseE6"],
            "cratePhase": r3["cratePhase"],
            "shipmentEventFire": wf == LANDING_EVENT_FRAME,
            "eventType": event_type,
            "workerBodyYawRad": round(float(re6["bodyYawRad"]), 4),
            "workerRootWorld": [round(float(x), 4) for x in re6["rootWorld"]],
            "crateWorldPos": [round(float(x), 4) for x in re6["crateWorldPos"]],
            "shipAssetFrameM3": int(r3["shipAssetFrame"]),
            "shipAssetFrameM4b": int(r4["shipAssetFrame"]) if r4 else None,
            "crateAssetFrame": int(r3["crateAssetFrame"]),
            "shelterOcclusion": {
                "shipVisPct": r4["tier_c_occlusion"]["ship"]["final_visibility_pct"],
                "workerVisPct": r4["tier_c_occlusion"]["worker"]["final_visibility_pct"],
                "crateVisPct": r4["tier_c_occlusion"]["crate"]["final_visibility_pct"],
            } if r4 else None,
            "reviewFrame720pRel": {
                "Cam_E0_Work": f"layers/review_frames_720p/work/f{wf:03d}.jpg",
                "Cam_M1_Lookback": f"layers/review_frames_720p/lookback/f{wf:03d}.jpg",
                "Cam_M4_Shelter": f"layers/review_frames_720p/shelter/f{wf:03d}.jpg" if sh_avail else None,
            },
            "upstreamSourceRel": {
                "Cam_E0_Work": {
                    "plate": "exp_harbor_m3/layers/runtime/work_static/work_bridge_plate.png",
                    "staticRg16Id": "exp_harbor_m3/layers/runtime/work_static/static_rg16_id.png",
                    "water": f"exp_harbor_m3/layers/runtime/work_dynamic/water_V2_rgba/f{wf:03d}.png",
                    "ship": f"exp_harbor_m3/layers/runtime/work_dynamic/ship_rgba/f{int(r3['shipAssetFrame']):03d}.png",
                    "worker": f"exp_harbor_m3/layers/runtime/work_dynamic/worker_rgba/f{wf:03d}.png",
                    "crate": (
                        f"exp_harbor_m3/layers/runtime/work_dynamic/crate_pre_rgba/f{int(r3['crateAssetFrame']):03d}.png"
                        if wf < RELEASE_EVENT_FRAME
                        else f"exp_harbor_m3/layers/runtime/work_dynamic/crate_post_rgba/f{int(r3['crateAssetFrame']):03d}.png"
                    ),
                },
                "Cam_M1_Lookback": {
                    "plate": "exp_harbor_m3/layers/runtime/lookback_static/m1_plate.png",
                    "staticRg16Id": "exp_harbor_m3/layers/runtime/lookback_static/static_rg16_id.png",
                    "water": f"exp_harbor_m3/layers/runtime/lookback_dynamic/water_V2_rgba/f{wf:03d}.png",
                    "ship": f"exp_harbor_m3/layers/runtime/lookback_dynamic/ship_rgba/f{int(r3['shipAssetFrame']):03d}.png",
                    "worker": f"exp_harbor_m3/layers/runtime/lookback_dynamic/worker_rgba/f{wf:03d}.png",
                    "crate": (
                        f"exp_harbor_m3/layers/runtime/lookback_dynamic/crate_pre_rgba/f{int(r3['crateAssetFrame']):03d}.png"
                        if wf < RELEASE_EVENT_FRAME
                        else f"exp_harbor_m3/layers/runtime/lookback_dynamic/crate_post_rgba/f{int(r3['crateAssetFrame']):03d}.png"
                    ),
                },
                "Cam_M4_Shelter": {
                    "plate": "exp_harbor_m4/exchange/shelter_m4_v1/static/m4_plate.png",
                    "staticRg16Id": "exp_harbor_m4/exchange/shelter_m4_v1/static/static_rg16_id.png",
                    "water": f"exp_harbor_m4b/exchange/shelter_m4b_v1/layers/water_b/water_b_f{wf:03d}_rgba.png",
                    "ship": "exp_harbor_m4b/exchange/shelter_m4b_v1/layers/ship_cached/ship_f1_roi_rgba.png",
                    "worker": f"exp_harbor_m4b/exchange/shelter_m4b_v1/layers/worker_c/worker_f{wf:03d}_rgba.png",
                    "crate": f"exp_harbor_m4b/exchange/shelter_m4b_v1/layers/crate_c/crate_f{int(r4['crateAssetFrame']):03d}_rgba.png",
                    "deckShadow": f"exp_harbor_m4b/exchange/shelter_m4b_v1/layers/deck_shadow_c/deck_shadow_f{wf:03d}_rgba.png",
                } if r4 else None,
            },
        }
        rows.append(row)

    world_table = {
        "schema": "starfire.harbor.m5.world_frame_table.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fps": FPS,
        "worldFrameStart": WORLD_START,
        "worldFrameEnd": WORLD_END,
        "frameCount": len(rows),
        "durationSec": round(len(rows) / FPS, 4),
        "cameraAvailableRanges": {
            "Cam_E0_Work": [WORLD_START, WORLD_END],
            "Cam_M1_Lookback": [WORLD_START, WORLD_END],
            "Cam_M4_Shelter": [SHELTER_START, SHELTER_END],
        },
        "shipmentEventRule": {
            "triggerWorldFrame": LANDING_EVENT_FRAME,
            "singleFirePerRun": True,
            "cameraSwitchResetsTask": False,
            "scrubDoubleCountForbidden": True,
            "simDispatch": 0,
        },
        "frames": rows,
    }

    data_dir = m5_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "m5_cut_schedule.json").write_text(json.dumps(cut_schedule, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (data_dir / "m5_world_frame_table.json").write_text(json.dumps(world_table, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return cut_schedule, world_table


def make_board1_key7(lossless_dir: Path, world_table: dict, out_path: Path):
    """7 required keyframes (f111, 120, 130, 136, 138, 145, 161) x 3 cameras."""
    key_frames = [111, 120, 130, 136, 138, 145, 161]
    by_f = {r["worldFrame"]: r for r in world_table["frames"]}
    cams = [("Cam_E0_Work", "work"), ("Cam_M1_Lookback", "lookback"), ("Cam_M4_Shelter", "shelter")]

    tw, th = 448, 252
    pad_x, pad_y = 14, 14
    left_w = 205
    top_h = 104
    W = left_w + len(cams) * tw + (len(cams) + 1) * pad_x
    H = top_h + len(key_frames) * (th + 28) + pad_y * (len(key_frames) + 1)

    canvas = Image.new("RGB", (W, H), (16, 19, 25))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(22, bold=True)
    f_sub = load_font(14, bold=False)
    f_hdr = load_font(16, bold=True)
    f_cell = load_font(13, bold=False)

    draw.text((20, 14), "M5 QA Board 1 · 7 Keyframes Same-Frame 3-Camera Audit (f111 / f120 / f130 / f136 / f138 / f145 / f161)", fill=(242, 245, 250), font=f_title)
    draw.text((20, 44), "0-LSB exact M3/M4b reconstruction | Verifies outfit, hull heading, mast/pile/bridge bearings, crate contact & f136 Shelter normal 0.0% occlusion", fill=(165, 180, 200), font=f_sub)

    for ci, (cam_name, _) in enumerate(cams):
        x0 = left_w + pad_x + ci * (tw + pad_x)
        col = CAM_COLOR[cam_name]
        draw.rectangle([x0, top_h - 32, x0 + tw, top_h - 4], fill=(28, 34, 44), outline=col, width=2)
        draw.text((x0 + 10, top_h - 27), f"{cam_name}  [{CAM_SHORT[cam_name]}]", fill=col, font=f_hdr)

    for ri, wf in enumerate(key_frames):
        r = by_f[wf]
        y0 = top_h + pad_y + ri * (th + 28 + pad_y)
        draw.rectangle([14, y0, left_w - 6, y0 + th + 24], fill=(24, 29, 38), outline=(56, 66, 82), width=1)
        draw.text((24, y0 + 10), f"World f{wf:03d}", fill=(255, 222, 118), font=f_hdr)
        draw.text((24, y0 + 36), f"clipIdx={r['clipIndex']} ({r['timeSecFromF060']:.2f}s)", fill=(195, 206, 222), font=f_cell)
        draw.text((24, y0 + 58), f"phase:\n{r['phaseE6']}", fill=(160, 210, 255), font=f_cell)
        draw.text((24, y0 + 100), f"crate: {r['cratePhase']}", fill=(170, 235, 180), font=f_cell)
        yaw_deg = math.degrees(r["workerBodyYawRad"])
        draw.text((24, y0 + 122), f"yaw: {yaw_deg:.1f} deg", fill=(220, 195, 255), font=f_cell)
        if r["eventType"]:
            ev_short = "CRATE_RELEASE" if r["eventType"] == "CRATE_RELEASE" else "SHIPMENT_LANDED"
            draw.rectangle([20, y0 + 148, left_w - 14, y0 + 174], fill=(120, 42, 32))
            draw.text((26, y0 + 154), f"EVT: {ev_short}", fill=(255, 235, 200), font=f_cell)
        occ = r["shelterOcclusion"]
        draw.text((24, y0 + 184), f"SH vis:\nship {occ['shipVisPct']:.1f}%\nworker {occ['workerVisPct']:.1f}%\ncrate {occ['crateVisPct']:.1f}%", fill=(185, 228, 196), font=f_cell)

        for ci, (cam_name, cam_dir) in enumerate(cams):
            x0 = left_w + pad_x + ci * (tw + pad_x)
            img = load_img(lossless_dir, cam_dir, wf).resize((tw, th), Image.Resampling.LANCZOS)
            canvas.paste(img, (x0, y0))
            b2_active = (r["cutB2_cam"] == cam_name)
            btw_active = (r["cutB_tail_work_cam"] == cam_name)
            border_col = (255, 210, 80) if b2_active else (70, 80, 96)
            draw.rectangle([x0, y0, x0 + tw, y0 + th], outline=border_col, width=3 if b2_active else 1)

            tag_parts = []
            if b2_active:
                tag_parts.append("B2 ACTIVE")
            if btw_active:
                tag_parts.append("B_tail_work")
            if r["cutA_cam"] == cam_name:
                tag_parts.append("CutA")
            if wf == 136 and cam_name == "Cam_M4_Shelter":
                tag_parts.append("CRATE 0.0% (Normal Occlusion)")
            if wf == 136 and cam_name == "Cam_E0_Work":
                tag_parts.append("T7 LANDING CONFIRMED")
            caption = " | ".join(tag_parts) if tag_parts else "standby (manual switch ok)"
            draw.text((x0 + 4, y0 + th + 4), caption, fill=(245, 222, 130) if b2_active else (155, 168, 186), font=f_cell)

    canvas.save(out_path, optimize=True)


def make_board2_cutpoints_and_ablation(lossless_dir: Path, world_table: dict, out_path: Path):
    """
    +/-2 frames around EVERY cut point: BOTH clean unlabeled frames AND localized comparison callouts,
    plus explicit B1 (f138) vs B2 (f144) vs B_tail_work ablation comparison.
    """
    by_f = {r["worldFrame"]: r for r in world_table["frames"]}
    # Each block: (title, [(wf, cam_key, badge, highlight_boxes)], include_unlabeled_row)
    # 4 tiles per row: cut-2, cut-1 | cut, cut+1
    tw, th = 336, 189
    pad = 12
    left_col_w = 332
    W = 4 * tw + 5 * pad + left_col_w
    # Rows:
    # 1. Cut 1 (f094, 095 LB | f096, 097 WK) - UNLABELED clean strip
    # 2. Cut 1 localized anchor notes
    # 3. B1 Rejected Cut 2 (f136, 137 WK | f138, 139 SH) - UNLABELED clean strip
    # 4. B2 Revised Cut 2 (f142, 143 WK | f144, 145 SH) - UNLABELED clean strip
    # 5. B_tail_work Ablation (f142, 143 WK | f144, 145 WK -> f161 WK vs SH) - Localized comparison
    # 6. Cut A Baseline Cut 1 (f114, 115 WK | f116, 117 LB) - UNLABELED clean strip
    row_specs = [
        {
            "title": "Cut 1 (B1/B2/B_tail_work) · UNLABELED +/-2f\nf094, f095 Lookback  |  f096, f097 Work",
            "note": "CLEAN UNLABELED STRIP\nBoat stops at f092 (+3f settle).\nSame left-to-right bridge/ship/jetty\naxis -> zero disorientation.",
            "frames": [(94, "lookback"), (95, "lookback"), (96, "work"), (97, "work")],
            "unlabeled": True,
            "cut_after": 1,
        },
        {
            "title": "Cut 1 · LOCALIZED ANCHORS\nBridge Piers + Boat Bow + Worker",
            "note": "LOCALIZED OVERLAY\nCyan: Boat hull & mast axis\nYellow: Worker on jetty tip\nRed dashed: Far-bank shed ROI\n(peripheral top margin y0..52)",
            "frames": [(94, "lookback"), (95, "lookback"), (96, "work"), (97, "work")],
            "unlabeled": False,
            "cut_after": 1,
            "boxes": {
                "lookback": [((600, 465, 748, 678), (64, 210, 255)), ((742, 540, 782, 595), (255, 224, 70)), ((625, 290, 815, 405), (255, 95, 95))],
                "work": [((340, 175, 645, 525), (64, 210, 255)), ((625, 295, 682, 378), (255, 224, 70)), ((540, 0, 815, 52), (255, 95, 95))],
            },
        },
        {
            "title": "B1 REJECTED Cut 2 · UNLABELED +/-2f\nf136, f137 Work  |  f138, f139 Shelter",
            "note": "REJECTED REASON:\n1) Only 2f (0.083s) crate hold!\n2) Crate vanishes (0% in SH).\n3) Worker yaw=2.19rad (0.9% turn)\nback-facing -> double-turn feel.",
            "frames": [(136, "work"), (137, "work"), (138, "shelter"), (139, "shelter")],
            "unlabeled": True,
            "cut_after": 1,
        },
        {
            "title": "B2 REVISED Cut 2 · UNLABELED +/-2f\nf142, f143 Work  |  f144, f145 Shelter",
            "note": "REVISED (+6f delay):\n1) Full 8f (0.333s) crate hold.\n2) Cuts mid-turn (33% -> 45% yaw)\ndirectly into front return walk.\n3) Trade-off: only 18f (0.75s) left.",
            "frames": [(142, "work"), (143, "work"), (144, "shelter"), (145, "shelter")],
            "unlabeled": True,
            "cut_after": 1,
        },
        {
            "title": "ABLATION: B_tail_work (Recommended)\nvs B2 Tail (f144->f161) · LOCALIZED",
            "note": "1-CLICK ABLATION VERDICT:\nSame f060-095 Lookback intro!\nKeeping Work through f144..161\nremoves 120deg reverse jump &\nbrightness shift -> clearest flow.",
            "frames": [(144, "work"), (161, "work"), (144, "shelter"), (161, "shelter")],
            "unlabeled": False,
            "cut_after": 1,
            "boxes": {
                "work": [((540, 365, 615, 420), (110, 240, 150)), ((635, 290, 745, 385), (255, 224, 70))],
                "shelter": [((520, 315, 625, 475), (255, 224, 70)), ((990, 50, 1260, 470), (255, 150, 80))],
            },
        },
        {
            "title": "Cut A Baseline Cut 1 · UNLABELED +/-2f\nf114, f115 Work  |  f116, f117 Lookback",
            "note": "BASELINE A FLAW:\nCuts AWAY to wide Lookback\nright during throw & f136 drop!\nCrate becomes tiny distant pixels.",
            "frames": [(114, "work"), (115, "work"), (116, "lookback"), (117, "lookback")],
            "unlabeled": True,
            "cut_after": 1,
        },
    ]

    top_h = 74
    row_h = th + 34
    H = top_h + len(row_specs) * (row_h + pad) + pad
    canvas = Image.new("RGB", (W, H), (14, 17, 23))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(21, bold=True)
    f_sub = load_font(13, bold=False)
    f_hdr = load_font(14, bold=True)
    f_sm = load_font(12, bold=False)

    draw.text((16, 12), "M5 QA Board 2 · Cut-Point +/-2f Audit (Unlabeled & Localized) + B1 vs B2 vs B_tail_work Ablation", fill=(242, 246, 252), font=f_title)
    draw.text((16, 42), "Red vertical bar = exact cut boundary | Unlabeled strips allow pure visual check; Localized rows mark spatial anchors & ablation trade-off", fill=(165, 180, 200), font=f_sub)

    sx = tw / 1344.0
    sy = th / 756.0

    for ri, spec in enumerate(row_specs):
        y0 = top_h + pad + ri * (row_h + pad)
        draw.rectangle([12, y0, left_col_w - 4, y0 + row_h - 4], fill=(23, 28, 37), outline=(58, 69, 86), width=1)
        draw.text((20, y0 + 8), spec["title"], fill=(255, 224, 128), font=f_hdr)
        draw.text((20, y0 + 58), spec["note"], fill=(195, 208, 224), font=f_sm)

        for ti, (wf, cam_dir) in enumerate(spec["frames"]):
            x0 = left_col_w + pad + ti * (tw + pad)
            img = load_img(lossless_dir, cam_dir, wf).resize((tw, th), Image.Resampling.LANCZOS)
            canvas.paste(img, (x0, y0))

            if not spec["unlabeled"]:
                for box, col in spec.get("boxes", {}).get(cam_dir, []):
                    bx0 = x0 + int(round(box[0] * sx))
                    by0 = y0 + int(round(box[1] * sy))
                    bx1 = x0 + int(round(box[2] * sx))
                    by1 = y0 + int(round(box[3] * sy))
                    draw.rectangle([bx0, by0, bx1, by1], outline=col, width=2)
                r = by_f[wf]
                cap = f"f{wf:03d} {cam_dir.upper()} | yaw={math.degrees(r['workerBodyYawRad']):.0f}deg | {r['cratePhase']}"
                draw.text((x0 + 4, y0 + th + 5), cap, fill=(215, 226, 240), font=f_sm)
            else:
                # Minimal frame id OUTSIDE image area below tile so image itself is 100% clean unlabeled
                draw.text((x0 + 4, y0 + th + 5), f"[UNLABELED IMAGE] world f{wf:03d} · {cam_dir}", fill=(140, 154, 174), font=f_sm)

            if ti == spec["cut_after"]:
                cx = x0 + tw + pad // 2
                draw.line([(cx, y0 - 2), (cx, y0 + th + 2)], fill=(255, 76, 76), width=4)

    canvas.save(out_path, optimize=True)


def make_board3_contradiction_occlusion_and_faults(lossless_dir: Path, cut_schedule: dict, out_path: Path):
    """
    Top half: Real Spatial Contradiction (far-bank shed x540-815, y0-52) vs Normal Physical Occlusion (f136 crate 0%).
    Bottom half: 2 Catchable Error Traps (Frozen f111 worker on f145 Shelter; Off-by-1 frame f135 vs f136 Work).
    """
    W, H = 1600, 1140
    canvas = Image.new("RGB", (W, H), (14, 17, 23))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(22, bold=True)
    f_sec = load_font(17, bold=True)
    f_sub = load_font(14, bold=False)
    f_sm = load_font(13, bold=False)

    draw.text((20, 14), "M5 QA Board 3 · Spatial Contradiction vs Normal Occlusion & Catchable Error Traps", fill=(244, 248, 252), font=f_title)
    draw.text((20, 44), "Strictly preserves locked plates (ZERO redrawing of far-bank shed) | Demonstrates real pixel-level failure detection on sync/layer faults", fill=(166, 182, 202), font=f_sub)

    # --- SECTION 1: Spatial Contradiction vs Normal Occlusion (y=80..560) ---
    draw.rectangle([16, 78, W - 16, 560], fill=(21, 26, 35), outline=(58, 72, 92), width=1)
    draw.text((28, 88), "A. Genuine Spatial Contradiction (Far-Bank Shed, NOT Redrawn) vs Normal Physical Occlusion (f136 Crate 0.0% in Shelter)", fill=(255, 214, 108), font=f_sec)

    # Panel A1: Lookback f095 crop around inner-harbor shed [540..860, 240..420] -> 320x180 scaled to 360x202
    lb95 = load_img(lossless_dir, "lookback", 95)
    wk96 = load_img(lossless_dir, "work", 96)
    lb_crop = lb95.crop((560, 250, 880, 430)).resize((360, 202), Image.Resampling.LANCZOS)
    wk_crop = wk96.crop((490, 0, 850, 202)).resize((360, 202), Image.Resampling.LANCZOS)

    canvas.paste(lb_crop, (30, 122))
    draw.rectangle([30, 122, 390, 324], outline=(255, 110, 95), width=2)
    draw.text((30, 330), "1) CONTRADICTION · Lookback f095 (Arch 2 inner quay)\nWooden stalls + crates visible behind stone steps.", fill=(255, 185, 175), font=f_sm)

    canvas.paste(wk_crop, (410, 122))
    draw.rectangle([410, 122, 770, 324], outline=(255, 110, 95), width=2)
    # Mark [540..815, 0..52] inside crop (490..850, 0..202)
    draw.rectangle([410 + (540 - 490), 122, 410 + (815 - 490), 122 + 52], outline=(255, 70, 70), width=2)
    draw.text((410, 330), "2) CONTRADICTION · Work f096 top edge [540..815, 0..52]\nBare sunlit stone + L-notch (1.41% frame, peripheral).\nImpact: Low at 24fps; 0% visible in Shelter. NOT redrawn.", fill=(255, 185, 175), font=f_sm)

    # Panel A3 & A4: Normal physical occlusion f136 Work vs Shelter
    wk136 = load_img(lossless_dir, "work", 136)
    sh136 = load_img(lossless_dir, "shelter", 136)
    wk136_c = wk136.crop((430, 260, 790, 462)).resize((360, 202), Image.Resampling.LANCZOS)
    sh136_c = sh136.crop((420, 290, 780, 492)).resize((360, 202), Image.Resampling.LANCZOS)

    canvas.paste(wk136_c, (820, 122))
    draw.rectangle([820, 122, 1180, 324], outline=(100, 228, 155), width=2)
    # Crate at Work f136 near (578, 392) -> relative to (430,260): (148, 132)
    draw.rectangle([820 + 125, 122 + 110, 820 + 178, 122 + 158], outline=(100, 255, 140), width=2)
    draw.text((820, 330), "3) NORMAL VISIBILITY · Work f136 (T7 bilge drop)\nWooden crate clearly settled in hull bilge.\nOnly camera able to confirm f136 delivery!", fill=(175, 240, 198), font=f_sm)

    canvas.paste(sh136_c, (1200, 122))
    draw.rectangle([1200, 122, 1560, 324], outline=(100, 228, 155), width=2)
    draw.text((1200, 330), "4) NORMAL OCCLUSION · Shelter f136\nCrate 0.0% visible (hidden behind jetty + gunwale);\nship hull 49.3% visible. Physical perspective, NOT bug.", fill=(175, 240, 198), font=f_sm)

    # Context full thumbnails row inside Section A (y=402..546)
    lb_mini = lb95.resize((240, 135), Image.Resampling.LANCZOS)
    wk_mini = wk96.resize((240, 135), Image.Resampling.LANCZOS)
    sh_mini = sh136.resize((240, 135), Image.Resampling.LANCZOS)
    canvas.paste(lb_mini, (30, 408))
    draw.rectangle([30 + int(625 * 240 / 1344), 408 + int(290 * 135 / 756), 30 + int(815 * 240 / 1344), 408 + int(405 * 135 / 756)], outline=(255, 80, 80), width=2)
    draw.text((280, 416), "Full-frame location check:\n• Lookback f095: stall sits mid-bridge,\n  ~200px above moving boat focus.\n• Work f096: stall region pushed to\n  extreme top strip y 0..52 (1.41%).\n• Shelter f136: Arch 2 inner quay is\n  100% out of frame (0 impact).", fill=(200, 212, 228), font=f_sm)
    canvas.paste(wk_mini, (585, 408))
    draw.rectangle([585 + int(540 * 240 / 1344), 408, 585 + int(815 * 240 / 1344), 408 + int(52 * 135 / 756)], outline=(255, 80, 80), width=2)
    canvas.paste(sh_mini, (860, 408))
    draw.text((1114, 416), "M5 Editorial Rule Applied:\n• Never use Shelter for f136 drop.\n• Never redraw locked plates.\n• Document far-bank shed impact\n  honestly without delaying delivery.", fill=(170, 232, 195), font=f_sm)

    # --- SECTION 2: Catchable Error Traps (y=580..1120) ---
    draw.rectangle([16, 580, W - 16, 1122], fill=(24, 20, 24), outline=(140, 62, 68), width=2)
    draw.text((28, 592), "B. Catchable Error Traps (Automated + Visual Rejection Proofs)", fill=(255, 132, 132), font=f_sec)

    # Trap 1: Shelter f145 True vs Frozen f111 Worker + 4x Amplified Diff Heatmap
    sh145 = load_img(lossless_dir, "shelter", 145)
    sh145_f = Image.open(lossless_dir / "faults/shelter_f145_frozen_f111_worker.png").convert("RGB")
    crop_box_sh = (450, 260, 770, 480)  # 320x220 around worker on jetty
    c_true = sh145.crop(crop_box_sh).resize((245, 168), Image.Resampling.LANCZOS)
    c_bad = sh145_f.crop(crop_box_sh).resize((245, 168), Image.Resampling.LANCZOS)
    diff_arr = np.abs(np.asarray(sh145.crop(crop_box_sh), dtype=np.int16) - np.asarray(sh145_f.crop(crop_box_sh), dtype=np.int16))
    heat = np.clip(diff_arr.max(axis=2) * 3, 0, 255).astype(np.uint8)
    heat_rgb = np.stack([heat, np.clip(heat // 2, 0, 255), np.zeros_like(heat)], axis=2)
    c_heat = Image.fromarray(heat_rgb, mode="RGB").resize((245, 168), Image.Resampling.LANCZOS)

    t1 = cut_schedule["catchableErrorTraps"]["trap1_frozen_stale_worker_layer"]["measuredPixelDiff"]
    draw.text((30, 620), f"TRAP 1 [FAIL]: Frozen Worker f111 on Shelter f145\nchangedPx(>2LSB)={t1['changedPxGt2Lsb']} | maxDiff={t1['maxAbsDiffLsb']} LSB", fill=(255, 198, 185), font=f_sm)
    canvas.paste(c_true, (30, 662))
    draw.rectangle([30, 662, 275, 830], outline=(95, 225, 145), width=2)
    draw.text((30, 836), "PASS · True Shelter f145\nEmpty-handed, 56% turned toward cam", fill=(165, 238, 188), font=f_sm)

    canvas.paste(c_bad, (290, 662))
    draw.rectangle([290, 662, 535, 830], outline=(255, 76, 76), width=2)
    draw.text((290, 836), "FAIL · Frozen f111 Worker on f145\nStale crouch + crate reappears in hands!", fill=(255, 140, 140), font=f_sm)

    canvas.paste(c_heat, (550, 662))
    draw.rectangle([550, 662, 795, 830], outline=(255, 180, 65), width=2)
    draw.text((550, 836), f"3x Diff Map · REJECTED\n{t1['changedPxGt2Lsb']} px changed, max {t1['maxAbsDiffLsb']} LSB", fill=(255, 212, 130), font=f_sm)

    # Trap 2: Off-by-1 frame sync (Work f136 landed vs f135 still mid-air)
    wk135 = load_img(lossless_dir, "work", 135)
    crop_box_wk = (460, 260, 740, 452)  # 280x192 around crate & worker
    w_true = wk136.crop(crop_box_wk).resize((245, 168), Image.Resampling.LANCZOS)
    w_bad = wk135.crop(crop_box_wk).resize((245, 168), Image.Resampling.LANCZOS)
    w_diff = np.abs(np.asarray(wk136.crop(crop_box_wk), dtype=np.int16) - np.asarray(wk135.crop(crop_box_wk), dtype=np.int16))
    w_heat = np.clip(w_diff.max(axis=2) * 3, 0, 255).astype(np.uint8)
    w_heat_rgb = np.stack([w_heat, np.clip(w_heat // 2, 0, 255), np.zeros_like(w_heat)], axis=2)
    w_heat_img = Image.fromarray(w_heat_rgb, mode="RGB").resize((245, 168), Image.Resampling.LANCZOS)

    t2 = cut_schedule["catchableErrorTraps"]["trap2_off_by_one_frame_sync"]["examples"][0]
    draw.text((818, 620), f"TRAP 2 [FAIL]: Off-by-1 Frame Sync (Work f136 showing f135)\nchangedPx(>2LSB)={t2['changedPxGt2Lsb']} | maxDiff={t2['maxAbsDiffLsb']} LSB", fill=(255, 198, 185), font=f_sm)
    canvas.paste(w_true, (818, 662))
    draw.rectangle([818, 662, 1063, 830], outline=(95, 225, 145), width=2)
    draw.text((818, 836), "PASS · True Work f136 (z=0.65m)\nCrate settled on T7 matches event", fill=(165, 238, 188), font=f_sm)

    canvas.paste(w_bad, (1076, 662))
    draw.rectangle([1076, 662, 1321, 830], outline=(255, 76, 76), width=2)
    draw.text((1076, 836), "FAIL · Off-by-1 Work f135 (z=0.88m)\nCrate still mid-air during f136 fire!", fill=(255, 140, 140), font=f_sm)

    canvas.paste(w_heat_img, (1334, 662))
    draw.rectangle([1334, 662, 1579, 830], outline=(255, 180, 65), width=2)
    draw.text((1334, 836), f"3x Diff Map · REJECTED\n{t2['changedPxGt2Lsb']} px changed, max {t2['maxAbsDiffLsb']} LSB", fill=(255, 212, 130), font=f_sm)

    # Bottom summary banner inside Section B
    draw.rectangle([30, 882, W - 30, 1104], fill=(32, 26, 30), outline=(92, 64, 68), width=1)
    summary_lines = [
        "Interactive Replay Catchable Fault Verification (built directly into replay/index.html):",
        "• Fault Toggle 1 [Frozen Worker Layer]: Switches Shelter f145 to layers/review_frames_720p/faults/shelter_f145_frozen_f111_worker.jpg so reviewers visually catch the stale f111 crouch/crate mismatch immediately.",
        "• Fault Toggle 2 [Off-by-1 Frame Sync]: Deliberately offsets active camera frame by -1 (e.g., displaying f135 at worldFrame f136 or f144 at f145) with explicit RED FAULT banner so frame-sync drift is instantly catchable.",
        "• Out-of-Range Shelter Protection: At worldFrame f060..f110, Shelter camera is disabled & auto-falls back with ZERO cached stale frame retention.",
        "• State-Gate & Single-Fire Counter: C01_river_locked_s0 / missing-id clears canvas to 0 pixels with simDispatch=0; f136 shipment counter fires once per forward cycle (manual switch & scrub never double-count)."
    ]
    for i, line in enumerate(summary_lines):
        draw.text((46, 898 + i * 38), line, fill=(242, 218, 215) if i == 0 else (216, 206, 210), font=f_sub if i == 0 else f_sm)

    canvas.save(out_path, optimize=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lossless-dir", type=Path, default=Path("/tmp/m5_lossless_cache"))
    parser.add_argument("--m3-dir", type=Path, default=Path("../starfire_ref_m3/exp_harbor_m3"))
    parser.add_argument("--e6-dir", type=Path, default=Path("../starfire_ref_e6/exp_harbor_e6"))
    args = parser.parse_args()

    t0 = time.perf_counter()
    m5_dir = Path(__file__).resolve().parents[1]
    repo_root = m5_dir.parent
    m3_dir = args.m3_dir if args.m3_dir.is_absolute() else (repo_root / args.m3_dir).resolve()
    e6_dir = args.e6_dir if args.e6_dir.is_absolute() else (repo_root / args.e6_dir).resolve()

    cut_schedule, world_table = build_schedules_and_tables(repo_root, m5_dir, m3_dir, e6_dir, args.lossless_dir)

    boards_dir = m5_dir / "qa/boards"
    boards_dir.mkdir(parents=True, exist_ok=True)
    # Remove scratch board0 if present so qa/boards only holds formal deliverables
    old_b0 = boards_dir / "m5_board0_cutpoint_editorial_audit.png"
    if old_b0.exists():
        old_b0.unlink()

    b1 = boards_dir / "m5_board1_key7_3cam_audit.png"
    b2 = boards_dir / "m5_board2_cutpoints_pm2_unlabeled_and_localized.png"
    b3 = boards_dir / "m5_board3_contradiction_vs_occlusion_and_faults.png"

    make_board1_key7(args.lossless_dir, world_table, b1)
    make_board2_cutpoints_and_ablation(args.lossless_dir, world_table, b2)
    make_board3_contradiction_occlusion_and_faults(args.lossless_dir, cut_schedule, b3)

    elapsed = round(time.perf_counter() - t0, 2)
    print(f"[M5 Step 2] Done in {elapsed}s")
    for p in [m5_dir / "data/m5_cut_schedule.json", m5_dir / "data/m5_world_frame_table.json", b1, b2, b3]:
        print(f"  {p.relative_to(m5_dir)}: {p.stat().st_size:,} B  sha256={sha256_file(p)[:12]}")


if __name__ == "__main__":
    main()
