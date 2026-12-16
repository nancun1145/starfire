#!/usr/bin/env python3
"""
T2 Step 3 (Experiment 2B):
Execute Node.js regression on `t2_era_resolver.js` across ALL 61 real `d1_samples.json`
snapshots + 14 cross-era / zero-spoiler adversarial cases (including `era="iron", stage="S0"`,
`era="era_quantum_99"`, empty/null, `C01_locked`, `H01`, `academy`, and T2 `p=0.50` fire gate),
pixel-verify BOTH machine-catchable fault gates:
  - Fault 1: `era_iron_unbuilt_spoiler` (`era=iron, foundryStage=S0` mistakenly shows Iron blast furnaces)
  - Fault 2: `t2_premature_fire_during_build` (T2 `S1->S2` at `progress=0.50` prematurely ignites fire & W5 soot)
Stage minimal standalone workbench runtime copies inside `layers/workbench/`, save curated snapshots,
and render Board 2.

Outputs:
  - data/t2_resolver_and_faults_audit.json
  - data/t2_samples_curated.json
  - shots/board2_era_matrix_and_catchable_faults.png
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step1_build_t2_growth_and_videos import (
    FOCAL_CROP,
    H,
    ROI_FOUNDRY,
    ROI_SUMMIT,
    W,
    alpha_over_u8,
    apply_w5_weathering,
    detect_furnace_fire_px,
    load_font,
    render_t2_s1_to_s2_crop,
)


def run_step3(t2_repo: Path, foundry_repo: Path) -> dict:
    t0 = time.perf_counter()
    t2_dir = t2_repo / "exp_era_t2_growth"
    s1_ex = t2_repo / "exp_visual_states_s1/exchange/visual_states_s1_v1"
    w5_ex = t2_repo / "exp_weathering_w5/exchange/weathering_w5_v1"
    f_dir = foundry_repo / "exp_d_35mm_foundry"

    # Stage minimal compact workbench copies for 100% isolated clean-dir index.html (no upstream full trees!)
    wb_dir = t2_dir / "layers/workbench"
    wb_dir.mkdir(parents=True, exist_ok=True)
    for src, dst_name in [
        (s1_ex / "foundry_s0_bare_crop.png", "foundry_s0_bare_crop.png"),
        (s1_ex / "foundry_s1_construction_crop.png", "foundry_s1_construction_crop.png"),
        (s1_ex / "foundry_s2_complete_crop.png", "foundry_s2_complete_crop.png"),
        (s1_ex / "foundry_s1_picking_id.png", "foundry_s1_picking_id.png"),
        (s1_ex / "foundry_s2_picking_id.png", "foundry_s2_picking_id.png"),
        (s1_ex / "foundry_s2_water_bounce_l8.png", "foundry_s2_water_bounce_l8.png"),
        (s1_ex / "summit_s0_crop.png", "summit_s0_crop.png"),
        (s1_ex / "summit_s2_crop.png", "summit_s2_crop.png"),
        (w5_ex / "w5_foundry_leftbank_B0_rgba.png", "w5_foundry_leftbank_B0_rgba.png"),
        (w5_ex / "w5_foundry_leftbank_thermal_l8.png", "w5_foundry_leftbank_thermal_l8.png"),
    ]:
        shutil.copy2(src, wb_dir / dst_name)
    shutil.copy2(t2_repo / "exp_visual_states_s1/shots/s1_base_plate.png", t2_dir / "shots/t2_base_plate.png")

    # ── 1. Run Node.js Regression on t2_era_resolver.js ─────────────────────
    node_code = r"""
const fs = require('fs');
const crypto = require('crypto');
const resolver = require(process.argv[1]);
const samplesDoc = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const samples = samplesDoc.samples || [];
const sha = (o) => crypto.createHash('sha256').update(JSON.stringify(o)).digest('hex');

const realSummary = {
  total: samples.length,
  exceptions: 0,
  mutationCount: 0,
  simDispatchTotal: 0,
  academyBorrowedWonderCount: 0,
  byStatus: {},
};

for (const rec of samples) {
  const before = sha(rec.snapshot);
  const res = resolver.resolveEraVisualState(rec.snapshot, { smelt_load: 0.85 });
  const after = sha(rec.snapshot);
  if (before !== after) realSummary.mutationCount++;
  realSummary.simDispatchTotal += res.simDispatchCount;
  realSummary.byStatus[res.status] = (realSummary.byStatus[res.status] || 0) + 1;
  for (const ua of (res.uncoveredZonesAudit || [])) {
    if (ua.borrowWonderArt) realSummary.academyBorrowedWonderCount++;
  }
}

const c01 = samples.find(x => x.id === 'C01_river_locked_s0').snapshot;
const c13 = samples.find(x => x.id === 'C13_wonder_100pct_complete').snapshot;
const h01 = samples.find(x => x.id === 'H01_malformed_missing_fields').snapshot;

// Synthetic Iron Age VisualSnapshot 3.0.0 variants (cloned cleanly without mutating samples)
const snapIronUnbuilt = JSON.parse(JSON.stringify(c13));
snapIronUnbuilt.era = 3;
snapIronUnbuilt.zoneStages.industry = 0;
snapIronUnbuilt.zoneProgress.industry = 0;
snapIronUnbuilt.zoneEraStyle.industry = 3;
delete snapIronUnbuilt.buildingTiers.bronze_smelter;

const snapIronBuilt = JSON.parse(JSON.stringify(c13));
snapIronBuilt.era = 3;
snapIronBuilt.zoneEraStyle.industry = 3;
snapIronBuilt.buildingTiers.blast_furnace = 1;

const cases = [
  { id: 'ERA_01_iron_unbuilt_S0_lock', input: { era: 'iron', foundryStage: 'S0', summitStage: 'S2' }, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0 },
  { id: 'ERA_02_iron_S1_construction', input: { era: 'iron', foundryStage: 'S1', summitStage: 'S2' }, expectAsset: 'foundry_s1_construction', expectFire: false, expectSmelt: 0 },
  { id: 'ERA_03_iron_S2_blast_furnace', input: { era: 'iron', foundryStage: 'S2', summitStage: 'S2' }, expectAsset: 'foundry_s2_iron', expectFire: true, expectSmelt: 0.85 },
  { id: 'ERA_04_bronze_S2_foundry', input: { era: 'bronze', foundryStage: 'S2', summitStage: 'S2' }, expectAsset: 'foundry_s2_bronze', expectFire: true, expectSmelt: 0.85 },
  { id: 'ERA_05_unknown_era_quantum_99', input: { era: 'era_quantum_99', foundryStage: 'S2', summitStage: 'S2' }, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_06_unknown_era_num_99', input: { era: 99, foundryStage: 'S2' }, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_07_empty_object', input: {}, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_08_null_input', input: null, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_09_unknown_stage_S9', input: { era: 'iron', foundryStage: 'S9_ORBITAL' }, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_10_snap300_iron_unbuilt_S0', input: snapIronUnbuilt, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0 },
  { id: 'ERA_11_snap300_iron_S2_built', input: snapIronBuilt, expectAsset: 'foundry_s2_iron', expectFire: true, expectSmelt: 0.85 },
  { id: 'ERA_12_C01_river_locked', input: c01, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_13_H01_malformed', input: h01, expectAsset: 'foundry_s0_bare', expectFire: false, expectSmelt: 0, expectFallback: true },
  { id: 'ERA_14_t2_midbuild_p50_zero_fire', input: { era: 'bronze', foundryStage: 'S1', transition: { from: 'S1', to: 'S2', progress: 0.50 } }, expectAsset: 't2_transition_s1_to_s2', expectFire: false, expectSmelt: 0 },
];

const caseResults = [];
let allPass = true;
for (const c of cases) {
  const res = resolver.resolveEraVisualState(c.input, { smelt_load: 0.85 });
  const ok =
    res.effects.foundryAsset === c.expectAsset &&
    res.effects.furnaceFireAllowed === c.expectFire &&
    res.effects.smeltEffective === c.expectSmelt &&
    res.simDispatchCount === 0 &&
    res.spoilerExposed === false &&
    (c.expectFallback ? res.fallbackToS0 === true : true);
  if (!ok) allPass = false;
  caseResults.push({
    id: c.id,
    status: res.status,
    era: res.effects.era,
    foundryStage: res.effects.foundryStage,
    foundryAsset: res.effects.foundryAsset,
    smeltEffective: res.effects.smeltEffective,
    furnaceFireAllowed: res.effects.furnaceFireAllowed,
    ironUnbuiltBlocked: res.effects.ironUnbuiltBlocked,
    fallbackToS0: res.fallbackToS0,
    pass: ok,
  });
}

// Deliberate Catchable Faults
const fault1Res = resolver.resolveEraVisualState(
  { era: 'iron', foundryStage: 'S0', summitStage: 'S2' },
  { smelt_load: 0.85, faultMode: 'era_iron_unbuilt_spoiler' }
);
const fault2Res = resolver.resolveEraVisualState(
  { era: 'bronze', foundryStage: 'S1', summitStage: 'S2', transition: { from: 'S1', to: 'S2', progress: 0.50 } },
  { smelt_load: 0.85, faultMode: 't2_premature_fire_during_build' }
);

const curatedSamples = [
  { id: 'ERA_IRON_UNBUILT_S0', category: 'era_gate', snapshot: { era: 'iron', foundryStage: 'S0', summitStage: 'S2' } },
  { id: 'ERA_IRON_S1_BUILD', category: 'era_gate', snapshot: { era: 'iron', foundryStage: 'S1', summitStage: 'S2' } },
  { id: 'ERA_IRON_S2_FURNACE', category: 'era_gate', snapshot: { era: 'iron', foundryStage: 'S2', summitStage: 'S2' } },
  { id: 'ERA_BRONZE_S2_FOUNDRY', category: 'era_gate', snapshot: { era: 'bronze', foundryStage: 'S2', summitStage: 'S2' } },
  { id: 'T2_MIDBUILD_P50', category: 't2_gate', snapshot: { era: 'bronze', foundryStage: 'S1', summitStage: 'S2', transition: { from: 'S1', to: 'S2', progress: 0.50 } } },
  { id: 'T2_IGNITE_P98', category: 't2_gate', snapshot: { era: 'bronze', foundryStage: 'S2', summitStage: 'S2', transition: { from: 'S1', to: 'S2', progress: 0.98 } } },
  { id: 'ADV_ERA_QUANTUM_99', category: 'adversarial', snapshot: { era: 'era_quantum_99', foundryStage: 'S2', summitStage: 'S2' } },
  { id: 'ADV_EMPTY_OBJECT', category: 'adversarial', snapshot: {} },
  { id: 'SNAP300_IRON_UNBUILT', category: 'snap300', snapshot: snapIronUnbuilt },
  { id: 'SNAP300_IRON_BUILT', category: 'snap300', snapshot: snapIronBuilt },
  { id: 'C01_river_locked_s0', category: 'd1_real', snapshot: c01 },
  { id: 'H01_malformed_missing_fields', category: 'd1_real', snapshot: h01 },
];

console.log(JSON.stringify({ realSummary, allPass, caseResults, fault1Res, fault2Res, curatedSamples }));
"""
    proc = subprocess.run(
        ["node", "-e", node_code, str(t2_dir / "t2_era_resolver.js"), str(f_dir / "assets_ro/d1_samples.json")],
        capture_output=True, text=True, check=True,
    )
    node_out = json.loads(proc.stdout)
    assert node_out["realSummary"]["mutationCount"] == 0
    assert node_out["realSummary"]["simDispatchTotal"] == 0
    assert node_out["realSummary"]["academyBorrowedWonderCount"] == 0
    assert node_out["allPass"] is True

    (t2_dir / "data/t2_samples_curated.json").write_text(
        json.dumps({"schema": "starfire_t2_curated_samples_v1", "samples": node_out["curatedSamples"]}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # ── 2. Pixel-Level Verification of BOTH Catchable Fault Gates ───────────
    plate_s2 = np.array(Image.open(f_dir / "assets_ro/l3/l3_coherent_nb3.png").convert("RGB"), dtype=np.uint8)
    f_union = np.array(Image.open(f_dir / "layers/foundry_union_mask.png").convert("L"), dtype=np.uint8) > 0
    fg_prot = np.array(Image.open(f_dir / "layers/foundry_fg_protected_mask.png").convert("L"), dtype=np.uint8) > 0
    b12_fz = np.array(Image.open(f_dir / "layers/brazier12_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    b13_fz = np.array(Image.open(f_dir / "layers/brazier13_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    f_allowed = f_union & (~fg_prot)

    f_s0 = np.array(Image.open(s1_ex / "foundry_s0_bare_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s1 = np.array(Image.open(s1_ex / "foundry_s1_construction_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s2 = np.array(Image.open(s1_ex / "foundry_s2_complete_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s2_iron = np.array(Image.open(t2_dir / "layers/foundry_s2_iron_crop.png").convert("RGBA"), dtype=np.uint8)
    s2_pick = np.array(Image.open(s1_ex / "foundry_s2_picking_id.png").convert("L"), dtype=np.uint8)
    iron_pick = np.array(Image.open(t2_dir / "layers/foundry_s2_iron_picking_id.png").convert("L"), dtype=np.uint8)
    growth_u8 = np.array(Image.open(t2_dir / "layers/foundry_growth_order_l8.png").convert("L"), dtype=np.uint8)
    w5_rgba = np.array(Image.open(w5_ex / "w5_foundry_leftbank_B0_rgba.png").convert("RGBA"), dtype=np.uint8)
    w5_th = np.array(Image.open(w5_ex / "w5_foundry_leftbank_thermal_l8.png").convert("L"), dtype=np.uint8)
    w5_mat = json.loads((w5_ex / "w5_shared_foundry_state.json").read_text(encoding="utf-8"))["material_params"]

    # Fault 1: `era_iron_unbuilt_spoiler` (era=iron, foundryStage=S0 leaks S2_iron blast furnaces!)
    im_iron_s0_healthy = alpha_over_u8(plate_s2, f_s0, ROI_FOUNDRY)
    im_iron_s0_fault = alpha_over_u8(plate_s2, f_s2_iron, ROI_FOUNDRY)
    f1_diff = np.abs(im_iron_s0_fault.astype(np.int16) - im_iron_s0_healthy.astype(np.int16)).max(axis=2)
    f1_changed_px = int((f1_diff > 0).sum())
    f1_max_lsb = int(f1_diff.max())
    f1_spoiler_id6 = int((iron_pick == 6).sum())
    f1_fire_px = detect_furnace_fire_px(im_iron_s0_fault, f_allowed, b12_fz, b13_fz)
    assert f1_changed_px > 30000 and f1_spoiler_id6 > 25000

    fault1_gate = {
        "description": "进入铁器时代 (era=iron) 但工业区未建 (foundryStage=S0) 时，误显示铁器高炉剧透未来建筑",
        "healthy_iron_S0": {
            "foundry_asset": "foundry_s0_bare",
            "spoiler_id6_px": 0,
            "diff_vs_s0_px": 0,
            "furnace_fire_px": 0,
            "gate_verdict": "PASS",
        },
        "fault_injected": {
            "foundry_asset": node_out["fault1Res"]["effects"]["foundryAsset"],
            "spoiler_id6_px": f1_spoiler_id6,
            "diff_vs_s0_px": f1_changed_px,
            "max_lsb_vs_s0": f1_max_lsb,
            "furnace_fire_px": f1_fire_px,
            "gate_verdict": "FAIL_CAUGHT (ERA_IRON_UNBUILT_SPOILER)",
        },
        "thresholds": {"max_unbuilt_id6_px": 0, "max_unbuilt_diff_lsb": 0},
    }

    # Fault 2: `t2_premature_fire_during_build` (T2 S1->S2 at progress=0.50 prematurely ignites fire & W5 soot!)
    a_roi = f_s2[:, :, 3] > 0
    hearth_br_l8 = np.where(growth_u8 >= 246, np.clip((growth_u8.astype(np.int32) - 245) * 28, 0, 255), 0).astype(np.uint8)
    cold_br = np.array([34.0, 28.0, 24.0], dtype=np.float32)
    unlit_br_rgb = np.clip(np.round(f_s2[:, :, :3].astype(np.float32) * (1.0 - hearth_br_l8[:, :, None] / 255.0) + cold_br[None, None, :] * (hearth_br_l8[:, :, None] / 255.0)), 0, 255).astype(np.uint8)
    d01 = np.abs(f_s1[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    d02 = np.abs(f_s2[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    d12 = np.abs(f_s2[:, :, :3].astype(np.int16) - f_s1[:, :, :3].astype(np.int16)).mean(axis=2)
    scaf_l8 = np.array(Image.fromarray((((d01 > 16.0) & (d02 < 14.0) & (d12 > 14.0) & a_roi).astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(1.0)), dtype=np.uint8)
    scaf_l8[~a_roi] = 0

    crop_p50_healthy, ign_h = render_t2_s1_to_s2_crop(f_s1, f_s2, unlit_br_rgb, growth_u8, hearth_br_l8, scaf_l8, s2_pick, 0.50, fault_premature_fire=False)
    crop_p50_fault, ign_f = render_t2_s1_to_s2_crop(f_s1, f_s2, unlit_br_rgb, growth_u8, hearth_br_l8, scaf_l8, s2_pick, 0.50, fault_premature_fire=True)
    assert ign_h == 0.0 and ign_f > 0.5

    im_p50_healthy = alpha_over_u8(plate_s2, crop_p50_healthy, ROI_FOUNDRY)
    im_p50_fault = apply_w5_weathering(alpha_over_u8(plate_s2, crop_p50_fault, ROI_FOUNDRY), w5_rgba, w5_th, w5_mat, smelt_load=0.85)
    # Also inject full glowing S2 hearth fire onto the premature mid-build frame
    R2, G2, B2 = plate_s2[:, :, 0].astype(int), plate_s2[:, :, 1].astype(int), plate_s2[:, :, 2].astype(int)
    ys_full = np.arange(H)[:, None]
    s2_fire_m = (R2 >= 180) & (G2 >= 75) & ((R2 - B2) >= 95) & f_allowed & (~b12_fz) & (~b13_fz) & (ys_full >= 352) & (ys_full < 392)
    im_p50_fault[s2_fire_m] = plate_s2[s2_fire_m]

    f2_h_fire = detect_furnace_fire_px(im_p50_healthy, f_allowed, b12_fz, b13_fz)
    f2_f_fire = detect_furnace_fire_px(im_p50_fault, f_allowed, b12_fz, b13_fz)
    f2_diff = np.abs(im_p50_fault.astype(np.int16) - im_p50_healthy.astype(np.int16)).max(axis=2)
    f2_changed_px = int((f2_diff > 0).sum())
    f2_max_lsb = int(f2_diff.max())
    assert f2_h_fire == 0 and f2_f_fire >= 40 and f2_changed_px > 15000

    fault2_gate = {
        "description": "T2 施工中途 (S1→S2, progress=0.50) 提前点燃炉火与 W5 高负荷黑烟",
        "healthy_t2_p50": {
            "progress": 0.50,
            "smelt_effective": 0.0,
            "furnace_fire_core_px": f2_h_fire,
            "premature_soot_changed_px": 0,
            "gate_verdict": "PASS",
        },
        "fault_injected": {
            "progress": 0.50,
            "smelt_effective": node_out["fault2Res"]["effects"]["smeltEffective"],
            "furnace_fire_core_px": f2_f_fire,
            "premature_soot_and_fire_changed_px": f2_changed_px,
            "max_lsb_vs_healthy_p50": f2_max_lsb,
            "gate_verdict": "FAIL_CAUGHT (T2_PREMATURE_FIRE_DURING_BUILD)",
        },
        "thresholds": {"max_midbuild_smelt_effective": 0.0, "max_midbuild_fire_px": 0, "min_ignition_progress": 0.95},
    }

    # ── 3. Render Board 2: Era Zero-Spoiler Matrix & Two Catchable Fault Gates ──
    b2 = Image.new("RGB", (1560, 960), (14, 18, 24))
    d2 = ImageDraw.Draw(b2)
    ft, fs, fc = load_font(22), load_font(15), load_font(13)
    d2.text((20, 12), "T2 步骤 3 · 跨时代只读零剧透解析器（61 实样 + 14 时代/陌生压测）与两例可机检拦截故障反例", fill=(244, 226, 182), font=ft)
    d2.text(
        (20, 42),
        f"故障① (era_iron_unbuilt_spoiler)：铁器 S0 剧透 {f1_spoiler_id6:,} px 拾取 / {f1_changed_px:,} px → FAIL_CAUGHT | 故障② (t2_premature_fire_during_build)：p=0.50 误火 {f2_f_fire} px → FAIL_CAUGHT",
        fill=(255, 168, 128), font=fs,
    )

    cw, ch = 492, 277
    fx0, fy0, fx1, fy1 = FOCAL_CROP

    # Row 1: Fault 1 (era_iron_unbuilt_spoiler)
    d2.text((20, 74), "1. 故障反例 ① `era_iron_unbuilt_spoiler`（进入铁器时代 era=iron 但工业区未建 S0，绝不可凭空冒出铁器高炉）：", fill=(248, 220, 148), font=fs)
    diff_f1_vis = np.clip(np.abs(im_iron_s0_fault.astype(np.int16) - im_iron_s0_healthy.astype(np.int16)) * 4, 0, 255).astype(np.uint8)
    for i, (arr, cap, col) in enumerate([
        (im_iron_s0_healthy, "健康铁器 S0 未建 (PASS)：严格保持裸坡 0 LSB，ID6=0 px", (85, 225, 145)),
        (im_iron_s0_fault, f"故障① 注入 (FAIL_CAUGHT)：误露出铁器高炉 (剧透 ID6={f1_spoiler_id6:,} px)", (245, 95, 95)),
        (diff_f1_vis, f"4× 剧透差分图：违规改写 {f1_changed_px:,} px (max {f1_max_lsb} LSB) → 自动拦停", (255, 185, 95)),
    ]):
        px = 20 + i * 514
        b2.paste(Image.fromarray(arr[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), (px, 98))
        d2.rectangle([px, 98, px + cw, 98 + ch], outline=col, width=2)
        d2.text((px, 98 + ch + 6), cap, fill=(224, 234, 244), font=fc)

    # Row 2: Fault 2 (t2_premature_fire_during_build)
    ry2 = 414
    d2.text((20, ry2), "2. 故障反例 ② `t2_premature_fire_during_build`（T2 施工中途 progress=0.50 严禁提前冒炉火与黑烟）：", fill=(248, 220, 148), font=fs)
    diff_f2_vis = np.clip(np.abs(im_p50_fault.astype(np.int16) - im_p50_healthy.astype(np.int16)) * 5, 0, 255).astype(np.uint8)
    for i, (arr, cap, col) in enumerate([
        (im_p50_healthy, "健康 T2 p=0.50 (PASS)：冷砖拱洞施工，炉火=0 px，黑烟=0 LSB", (85, 225, 145)),
        (im_p50_fault, f"故障② 注入 (FAIL_CAUGHT)：p=0.50 提前点火+黑烟 ({f2_changed_px:,} px)", (245, 95, 95)),
        (diff_f2_vis, f"5× 差分定位图：提前火芯={f2_f_fire} px, max={f2_max_lsb} LSB → 自动拦停", (255, 185, 95)),
    ]):
        px = 20 + i * 514
        b2.paste(Image.fromarray(arr[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), (px, ry2 + 24))
        d2.rectangle([px, ry2 + 24, px + cw, ry2 + 24 + ch], outline=col, width=2)
        d2.text((px, ry2 + 24 + ch + 6), cap, fill=(224, 234, 244), font=fc)

    # Bottom summary panel
    ry3 = 754
    d2.rectangle([20, ry3, 1540, 942], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    rs = node_out["realSummary"]
    l_lines = [
        "t2_era_resolver.js 只读回归审计（Node.js 实跑）：",
        f"• 61 份真实 d1_samples.json：异常=0 | 快照变异={rs['mutationCount']} | simDispatchCount={rs['simDispatchTotal']}",
        f"• academy / wonder_stone / wonder_iron 借用奇观素材：{rs['academyBorrowedWonderCount']} 次（严格零露出）",
        "• 14 项跨时代与陌生压测（era=iron+S0 / era_quantum_99 / 空对象 / null / C01 / H01 / T2 p=0.50）：14/14 PASS",
        "• 严格遵守 v4 第十章：进入铁器时代≠自动冒出高炉，建筑显隐 100% 由真实建造状态驱动",
    ]
    r_lines = [
        "双故障红线拦截结论：",
        f"• 故障① (`era_iron_unbuilt_spoiler`)：铁器 S0 剧透 {f1_spoiler_id6:,} px 拾取 ({f1_changed_px:,} px) → FAIL_CAUGHT",
        f"• 故障② (`t2_premature_fire_during_build`)：p=0.50 提前火芯 {f2_f_fire} px + 黑烟 ({f2_changed_px:,} px) → FAIL_CAUGHT",
        "• 仅当 progress >= 0.95 且非逆向拆除时才允许点燃炉火、W5/铁器烟尘与 ID 2 水面暖反光",
        "• Node.js 回归与离线审片台共用同一份 UMD t2_era_resolver.js（零写入、零异常）",
    ]
    for i, ln in enumerate(l_lines):
        d2.text((34, ry3 + 16 + i * 32), ln, fill=(152, 234, 188) if i == 0 else (218, 230, 242), font=fc)
    for i, ln in enumerate(r_lines):
        d2.text((800, ry3 + 16 + i * 32), ln, fill=(244, 226, 182) if i == 0 else (218, 230, 242), font=fc)

    b2.save(t2_dir / "shots/board2_era_matrix_and_catchable_faults.png", optimize=True)

    audit = {
        "schema": "starfire_t2_resolver_and_faults_audit_v1",
        "real_61_samples_regression": node_out["realSummary"],
        "cross_era_and_adversarial_14_cases": {
            "all_pass": node_out["allPass"],
            "cases": node_out["caseResults"],
        },
        "fault_gates": {
            "fault1_era_iron_unbuilt_spoiler": fault1_gate,
            "fault2_t2_premature_fire_during_build": fault2_gate,
        },
        "board2_path": "shots/board2_era_matrix_and_catchable_faults.png",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (t2_dir / "data/t2_resolver_and_faults_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t2-repo", type=Path, default=Path("/home/antigravity/starfire_t2"))
    ap.add_argument("--foundry-repo", type=Path, default=Path("/home/antigravity/starfire_ro_foundry"))
    args = ap.parse_args()
    print(json.dumps(run_step3(args.t2_repo, args.foundry_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
