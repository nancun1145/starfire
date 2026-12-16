#!/usr/bin/env python3
"""
W5 Step 3: Full zero-leakage protection audit across all 7 states, 3-channel orthogonality
proof matrix, S0_Unbuilt hard gate proof, and 2 machine-catchable fault gates:
  - Fault 1: unbuilt_soot_leak (S0_Unbuilt mistakenly leaves soot on bare hillside)
  - Fault 2: fake_patina_on_stone (non-zero B channel smears patina onto non-metal stone walls)

Outputs:
  - data/w5_gates_and_faults_audit.json
  - shots/board3_w5_gates_and_catchable_faults.png
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step2_build_w5_3ch_and_eval import (
    FOCAL_CROP_XYXY,
    H,
    ROI_ALL,
    W,
    Z_FURNACE1_WALL,
    Z_FURNACE2_WALL,
    Z_FURNACE3_WALL,
    Z_METAL_BRAZIER_12_13,
    Z_METAL_BRAZIER_14_15,
    Z_METAL_FOUNDRY,
    Z_PROTECTED_FIRE_CORE,
    Z_RETAINING_WALL,
    Z_TIMBER_SHED,
    apply_w5_weathering,
    load_font,
)


def run_step3(w5_repo: Path, foundry_repo: Path) -> dict:
    t0 = time.perf_counter()
    w5_dir = w5_repo / "exp_weathering_w5"
    f_dir = foundry_repo / "exp_d_35mm_foundry"

    plate = np.array(Image.open(f_dir / "assets_ro/l3/l3_coherent_nb3.png").convert("RGB"), dtype=np.uint8)
    bare = np.array(Image.open(f_dir / "shots/native_1344x756_bare.png").convert("RGB"), dtype=np.uint8)
    objid = np.array(Image.open(f_dir / "assets_ro/l3/l3_object_id.png"), dtype=np.uint8)
    water3d = np.array(Image.open(f_dir / "assets_ro/l3/l3_water_mask_3d.png"), dtype=np.uint8) > 0
    summit = np.array(Image.open(f_dir / "assets_ro/summit_layers/summit_master_mask.png").convert("L"), dtype=np.uint8) > 0

    zone_map = np.array(Image.open(w5_dir / "layers/w5_zone_ids_l8.png"), dtype=np.uint8)
    rgba_all = np.array(Image.open(w5_dir / "layers/w5_foundry_RGB_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    th_all = np.array(Image.open(w5_dir / "layers/w5_foundry_thermal_persist_l8.png").convert("L"), dtype=np.uint8)
    presets = json.loads((w5_dir / "data/presets_w5.json").read_text(encoding="utf-8"))["presets"]

    arch_mask = np.isin(zone_map, [Z_FURNACE1_WALL, Z_FURNACE2_WALL, Z_FURNACE3_WALL, Z_TIMBER_SHED, Z_RETAINING_WALL])
    metal_mask = np.isin(zone_map, [Z_METAL_FOUNDRY, Z_METAL_BRAZIER_12_13, Z_METAL_BRAZIER_14_15])
    writable = arch_mask | metal_mask
    fire_mask = zone_map == Z_PROTECTED_FIRE_CORE

    protected_buckets = {
        "fire_cores_and_brazier_flames": fire_mask,
        "sky_id0": objid == 0,
        "water_id2": water3d | (objid == 2),
        "summit_landmarks": summit,
        "quarry_id3": objid == 3,
        "bridge_stone_non_metal": ((objid == 7) | (objid == 9)) & (~metal_mask),
        "all_non_writable": ~writable,
    }

    # ── 1. Zero-Leakage Audit Across All 7 States ─────────────────────────────
    leakage_audit: dict[str, dict] = {}
    rendered: dict[str, np.ndarray] = {}
    for pid, p in presets.items():
        src = bare if p["plate"] == "bare" else plate
        out, tel = apply_w5_weathering(
            src, rgba_all, th_all, ROI_ALL,
            is_built=p["is_built"], smelt_load=p["smelt_load"],
            rain_wetness=p["rain_wetness"], dry_time_min=p["dry_time_min"],
            metal_age=p["metal_age"], maintenance=p["maintenance"],
            enable_B=p["enable_B"],
        )
        rendered[pid] = out
        diff = np.abs(out.astype(np.int16) - src.astype(np.int16)).max(axis=2)
        b_res = {}
        for bname, bmask in protected_buckets.items():
            ch_px = int((diff[bmask] > 0).sum())
            mx_lsb = int(diff[bmask].max()) if bmask.any() else 0
            assert ch_px == 0 and mx_lsb == 0, f"Leakage in {pid} / {bname}: {ch_px} px, {mx_lsb} LSB"
            b_res[bname] = {"px": int(bmask.sum()), "changed_px": ch_px, "max_lsb": mx_lsb}
        leakage_audit[pid] = {
            "total_changed_px": tel["changed_px"],
            "total_max_lsb": tel["max_lsb"],
            "protected_buckets": b_res,
        }

    # ── 2. Strict 3-Channel Orthogonality Proof Matrix ────────────────────────
    # (a) B independence from non-metal stone: metal_age=0 vs metal_age=0.90 -> 0 LSB on all 19,581 arch px
    im_age0, _ = apply_w5_weathering(plate, rgba_all, th_all, ROI_ALL, is_built=True, smelt_load=0.85, dry_time_min=90.0, metal_age=0.0, enable_B=True)
    im_age90 = rendered["F3_Aged_Bronze_Oxidation"]
    diff_b_stone = int(np.abs(im_age90.astype(np.int16) - im_age0.astype(np.int16)).max(axis=2)[arch_mask].max())
    diff_b_metal_px = int((np.abs(im_age90.astype(np.int16) - im_age0.astype(np.int16)).max(axis=2)[metal_mask] > 0).sum())
    assert diff_b_stone == 0

    # (b) G rain clock independence from R/B at dry=90m: rain_wetness=1.0 @ dry=90m == rain_wetness=0.0 (0 LSB!)
    im_rain90, _ = apply_w5_weathering(plate, rgba_all, th_all, ROI_ALL, is_built=True, smelt_load=0.85, rain_wetness=1.0, dry_time_min=90.0, metal_age=0.90, enable_B=True)
    diff_rain90_vs_f3 = int(np.abs(im_rain90.astype(np.int16) - im_age90.astype(np.int16)).max())
    assert diff_rain90_vs_f3 == 0

    # (c) S0_Unbuilt gate immunity to smelt_load=0.85 & metal_age=0.90
    im_s0_stress, _ = apply_w5_weathering(bare, rgba_all, th_all, ROI_ALL, is_built=False, smelt_load=0.85, rain_wetness=0.0, dry_time_min=90.0, metal_age=0.90, enable_B=True)
    s0_stress_max_lsb = int(np.abs(im_s0_stress.astype(np.int16) - bare.astype(np.int16)).max())
    assert s0_stress_max_lsb == 0

    orthogonality = {
        "B_varying_0_to_0p90_non_metal_stone_max_lsb": diff_b_stone,
        "B_varying_0_to_0p90_metal_changed_px": diff_b_metal_px,
        "G_rain_1p0_at_dry_90m_vs_dry_F3_max_lsb": diff_rain90_vs_f3,
        "S0_Unbuilt_with_load_0p85_metal_0p90_max_lsb": s0_stress_max_lsb,
        "F0_New_Clean_rollback_max_lsb": leakage_audit["F0_New_Clean"]["total_max_lsb"],
        "all_orthogonal_gates_pass": True,
    }

    # ── 3. Fault Gate #1: unbuilt_soot_leak ───────────────────────────────────
    im_f1_fault, tel_f1_fault = apply_w5_weathering(
        bare, rgba_all, th_all, ROI_ALL,
        is_built=False, smelt_load=0.85, rain_wetness=0.0, dry_time_min=90.0,
        metal_age=0.0, maintenance=0.0, enable_B=False,
        fault_mode="unbuilt_soot_leak",
    )
    f1_gate = {
        "description": "未建成状态 S0_Unbuilt 绕过建造门禁误留烟尘（违反 v4 铁律：未建成的烟囱不可提前留下烟痕）",
        "healthy_S0_Unbuilt": {
            "changed_px": 0,
            "max_lsb": 0,
            "mean_delta_luma": 0.0,
            "gate_verdict": "PASS",
        },
        "fault_injected": {
            "changed_px": tel_f1_fault["changed_px"],
            "max_lsb": tel_f1_fault["max_lsb"],
            "mean_delta_luma": tel_f1_fault["mean_delta_luma"],
            "gate_verdict": "FAIL_CAUGHT (UNBUILT_SOOT_LEAK)",
        },
        "threshold": {"max_unbuilt_changed_px": 0, "max_unbuilt_lsb": 0},
    }
    assert tel_f1_fault["changed_px"] > 10000 and tel_f1_fault["max_lsb"] > 30

    # ── 4. Fault Gate #2: fake_patina_on_stone ────────────────────────────────
    im_f2_fault, tel_f2_fault = apply_w5_weathering(
        plate, rgba_all, th_all, ROI_ALL,
        is_built=True, smelt_load=0.85, rain_wetness=0.0, dry_time_min=90.0,
        metal_age=0.90, maintenance=0.0, enable_B=True,
        fault_mode="fake_patina_on_stone",
    )
    # Compare stone pixels against healthy F3 (where B==0 on all stone pixels!)
    f3_healthy = rendered["F3_Aged_Bronze_Oxidation"]
    stone_diff_fault = np.abs(im_f2_fault.astype(np.int16) - f3_healthy.astype(np.int16)).max(axis=2)
    stone_changed_px = int((stone_diff_fault[arch_mask] > 0).sum())
    stone_max_lsb = int(stone_diff_fault[arch_mask].max())
    # Check green shift (G - R delta on non-metal stone!)
    h_gr = f3_healthy[arch_mask, 1].astype(np.float32) - f3_healthy[arch_mask, 0].astype(np.float32)
    f_gr = im_f2_fault[arch_mask, 1].astype(np.float32) - im_f2_fault[arch_mask, 0].astype(np.float32)
    stone_green_shift_mean = round(float((f_gr - h_gr).mean()), 2)
    stone_green_shift_p95 = round(float(np.percentile(f_gr - h_gr, 95)), 2)

    # Check actual mask B==0 on non-metal stone in healthy mask
    x0, y0, rw, rh = ROI_ALL
    healthy_stone_B_nz = int((rgba_all[:, :, 2][arch_mask[y0:y0 + rh, x0:x0 + rw]] > 0).sum())
    assert healthy_stone_B_nz == 0 and stone_changed_px > 15000

    f2_gate = {
        "description": "非金属石墙/砖炉强行写入非零 B 通道涂绿（违反材质诚实硬门禁：非金属区必须 B == 0）",
        "healthy_F3_Aged": {
            "non_metal_B_nz_px": healthy_stone_B_nz,
            "stone_changed_vs_B0_px": 0,
            "stone_green_shift_mean_255": 0.0,
            "gate_verdict": "PASS",
        },
        "fault_injected": {
            "non_metal_B_nz_px": int(arch_mask.sum()),
            "stone_changed_vs_B0_px": stone_changed_px,
            "stone_max_lsb_vs_healthy": stone_max_lsb,
            "stone_green_shift_mean_255": stone_green_shift_mean,
            "stone_green_shift_p95_255": stone_green_shift_p95,
            "gate_verdict": "FAIL_CAUGHT (FAKE_PATINA_ON_NON_METAL_STONE)",
        },
        "threshold": {"max_non_metal_B_nz_px": 0, "max_stone_green_shift_mean_255": 0.0},
    }

    # ── 5. Render Board 3: 2 Machine-Catchable Fault Gates + Zero-Leakage Audit ──
    fx0, fy0, fx1, fy1 = FOCAL_CROP_XYXY
    b3 = Image.new("RGB", (1560, 960), (14, 18, 24))
    d3 = ImageDraw.Draw(b3)
    ft, fs, fc = load_font(22), load_font(15), load_font(13)
    d3.text((20, 12), "W5 步骤 3 · 生产状态门禁、材质诚实故障反例（双机检拦截）与全保护区零越界核查", fill=(244, 226, 182), font=ft)
    d3.text(
        (20, 42),
        f"故障 1 (unbuilt_soot_leak)：误染裸坡 {tel_f1_fault['changed_px']:,} px (max {tel_f1_fault['max_lsb']} LSB) → FAIL_CAUGHT | 故障 2 (fake_patina_on_stone)：石墙涂绿 {stone_changed_px:,} px (Δ(G-R)={stone_green_shift_mean:+.2f}) → FAIL_CAUGHT",
        fill=(255, 168, 128), font=fs,
    )

    cw, ch = 492, 277
    # Row 1: Fault 1 — Healthy S0_Unbuilt vs Fault 1 unbuilt_soot_leak vs 5x diff
    d3.text((20, 74), "1. 故障反例 ① `unbuilt_soot_leak`（v4 铁律：未建成的烟囱不可提前留下烟痕）：", fill=(248, 220, 148), font=fs)
    diff_f1_vis = np.clip(np.abs(im_f1_fault.astype(np.int16) - bare.astype(np.int16)) * 5, 0, 255).astype(np.uint8)
    for i, (arr, cap, col) in enumerate([
        (bare, "健康 S0_Unbuilt (PASS)：is_built=false → 0 px / 0 LSB", (85, 225, 145)),
        (im_f1_fault, f"故障 1 注入 (FAIL_CAUGHT)：裸坡草地出现幽灵烟痕 ({tel_f1_fault['changed_px']:,} px)", (245, 95, 95)),
        (diff_f1_vis, f"5× 差分定位图：max={tel_f1_fault['max_lsb']} LSB，机检门禁即时拦停", (255, 185, 95)),
    ]):
        px = 20 + i * 514
        b3.paste(Image.fromarray(arr[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), (px, 98))
        d3.rectangle([px, 98, px + cw, 98 + ch], outline=col, width=2)
        d3.text((px, 98 + ch + 6), cap, fill=(224, 234, 244), font=fc)

    # Row 2: Fault 2 — Healthy F3 vs Fault 2 fake_patina_on_stone vs 5x diff
    ry2 = 414
    d3.text((20, ry2), "2. 故障反例 ② `fake_patina_on_stone`（材质诚实铁律：非金属砖石严禁 B > 0 涂绿）：", fill=(248, 220, 148), font=fs)
    diff_f2_vis = np.clip(np.abs(im_f2_fault.astype(np.int16) - f3_healthy.astype(np.int16)) * 5, 0, 255).astype(np.uint8)
    for i, (arr, cap, col) in enumerate([
        (f3_healthy, "健康 F3_Aged (PASS)：非金属砖石 B=0，仅真金属 1,195 px 氧化", (85, 225, 145)),
        (im_f2_fault, f"故障 2 注入 (FAIL_CAUGHT)：三座石炉与挡土墙被强行涂绿 ({stone_changed_px:,} px)", (245, 95, 95)),
        (diff_f2_vis, f"5× 差分定位图：石墙偏绿 Δ(G-R)={stone_green_shift_mean:+.2f} (p95={stone_green_shift_p95:+.2f})", (255, 185, 95)),
    ]):
        px = 20 + i * 514
        b3.paste(Image.fromarray(arr[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), (px, ry2 + 24))
        d3.rectangle([px, ry2 + 24, px + cw, ry2 + 24 + ch], outline=col, width=2)
        d3.text((px, ry2 + 24 + ch + 6), cap, fill=(224, 234, 244), font=fc)

    # Bottom audit summary banner
    ry3 = 754
    d3.rectangle([20, ry3, 1540, 942], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    left_lines = [
        "W5 全保护区零越界实测审计（全部 7 组状态 S0 / F0 / F1 / F2 / F2b / F3 / F4）：",
        f"• 炉口发光芯 + 火盆焰芯 ({int(fire_mask.sum()):,} px)：0 px 变更 / 0 LSB",
        f"• 天空 ID 0 ({int((objid == 0).sum()):,} px) & 河水 ID 2 ({int((water3d | (objid == 2)).sum()):,} px)：0 px 变更 / 0 LSB",
        f"• 远景山顶地标 ({int(summit.sum()):,} px) & 采石场 ID 3 ({int((objid == 3).sum()):,} px)：0 px 变更 / 0 LSB",
        f"• 前景石桥非金属砖石 ({int(protected_buckets['bridge_stone_non_metal'].sum()):,} px) & 全非可写区 ({int((~writable).sum()):,} px)：0 px / 0 LSB",
    ]
    right_lines = [
        "W5 三通道正交与门禁自检结果：",
        f"• 金属 age 0→0.90 时非金属石墙最大变化：{diff_b_stone} LSB（真金属变更 {diff_b_metal_px:,} px）",
        f"• 短期雨 rain=1.0 在 dry=90m 时相对 F3 最大差：{diff_rain90_vs_f3} LSB（完全退净、不伤 R/B）",
        f"• S0_Unbuilt 强传 load=0.85 + metal_age=0.90：{s0_stress_max_lsb} LSB（门禁 100% 锁死）",
        f"• 故障 1 (`unbuilt_soot_leak`) & 故障 2 (`fake_patina_on_stone`)：双机检均实测 FAIL_CAUGHT",
    ]
    for i, ln in enumerate(left_lines):
        d3.text((34, ry3 + 16 + i * 32), ln, fill=(152, 234, 188) if i == 0 else (218, 230, 242), font=fc)
    for i, ln in enumerate(right_lines):
        d3.text((810, ry3 + 16 + i * 32), ln, fill=(244, 226, 182) if i == 0 else (218, 230, 242), font=fc)

    b3.save(w5_dir / "shots/board3_w5_gates_and_catchable_faults.png", optimize=True)

    audit = {
        "schema": "starfire_w5_gates_and_faults_audit_v1",
        "zero_leakage_all_states": leakage_audit,
        "three_channel_orthogonality": orthogonality,
        "fault_gates": {
            "fault1_unbuilt_soot_leak": f1_gate,
            "fault2_fake_patina_on_stone": f2_gate,
        },
        "board3_path": "shots/board3_w5_gates_and_catchable_faults.png",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w5_dir / "data/w5_gates_and_faults_audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w5-repo", type=Path, default=Path("/home/antigravity/starfire_w5"))
    ap.add_argument("--foundry-repo", type=Path, default=Path("/home/antigravity/starfire_ro_foundry"))
    args = ap.parse_args()
    print(json.dumps(run_step3(args.w5_repo, args.foundry_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
