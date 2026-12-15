#!/usr/bin/env python3
"""
M3b Step 0: Verify frozen M3 upstream inputs and audit exact 105f vs 109f transfer bytes,
decoded memory footprints (pixel-estimated & M3 baseline accounting), water_V2 share,
frame-index pose reuse, and true content/pixel SHA-256 deduplication opportunities.

Outputs:
  - <out-dir>/qa/m3b_input_and_redundancy_audit.json
  - <out-dir>/data/m3b_asset_index.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

LOADING_105 = list(range(60, 165))
ALL_109 = [0, 30] + LOADING_105 + [204, 239]
M3_EXPECTED_FREEZE_SHA = "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_m3_freeze(m3_dir: Path) -> dict:
    ex = m3_dir / "exchange" / "harbor_m3_v1"
    fz_path = ex / "freeze.json"
    fz_sha = sha256_file(fz_path)
    fz = json.loads(fz_path.read_text(encoding="utf-8"))
    mismatches = []
    for item in fz["files"]:
        fp = ex / item["path"]
        if not fp.exists() or fp.stat().st_size != item["bytes"] or sha256_file(fp) != item["sha256"]:
            mismatches.append(item["path"])
    assert not mismatches, f"M3 freeze mismatches: {mismatches}"
    assert fz_sha == M3_EXPECTED_FREEZE_SHA, f"Unexpected M3 freeze SHA: {fz_sha}"
    return {
        "m3_parent_commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
        "freeze_json_sha256": fz_sha,
        "files_verified": len(fz["files"]),
        "mismatches": mismatches,
    }


def pad3(n: int) -> str:
    return f"{n:03d}"


def resolve_frame_files(cam: str, fm: dict, runtime_dir: Path) -> dict[str, tuple[str, Path]]:
    """Return {slot: (rel_path_from_runtime, abs_path)} for one camera and world frame."""
    prefix = "work_dynamic" if cam == "Cam_E0_Work" else "lookback_dynamic"
    f = int(fm["f"])
    saf = int(fm["shipAssetF"])
    caf = int(fm["crateAssetF"])
    crate_pre = bool(fm["crateIsPreRelease"])
    c_rgba_dir = "crate_pre_rgba" if crate_pre else "crate_post_rgba"
    c_rg16_dir = "crate_pre_rg16" if crate_pre else "crate_post_rg16"
    slots = {
        "deck_alpha": f"{prefix}/deck_A_T3_alpha/f{pad3(f)}.png",
        "water_rgba": f"{prefix}/water_V2_rgba/f{pad3(f)}.png",
        "ship_rgba": f"{prefix}/ship_rgba/f{pad3(saf)}.png",
        "ship_rg16": f"{prefix}/ship_rg16/f{pad3(saf)}.png",
        "worker_rgba": f"{prefix}/worker_rgba/f{pad3(f)}.png",
        "worker_rg16": f"{prefix}/worker_rg16/f{pad3(f)}.png",
        "crate_rgba": f"{prefix}/{c_rgba_dir}/f{pad3(caf)}.png",
        "crate_rg16": f"{prefix}/{c_rg16_dir}/f{pad3(caf)}.png",
    }
    return {k: (rel, runtime_dir / rel) for k, rel in slots.items()}


def static_files_for_cam(cam: str, runtime_dir: Path) -> dict[str, tuple[str, Path]]:
    if cam == "Cam_E0_Work":
        rels = {
            "plate": "work_static/work_bridge_plate.png",
            "static_rg16": "work_static/static_rg16_id.png",
            "receiver_deck": "work_static/receiver_deck.png",
            "static_shadow_mask": "work_static/static_shadow_mask.png",
            "water_mask": "work_static/water.png",
        }
    else:
        rels = {
            "plate": "lookback_static/m1_plate.png",
            "static_rg16": "lookback_static/static_rg16_id.png",
            "receiver_deck": "lookback_static/receiver_deck.png",
            "static_shadow_mask": "lookback_static/static_shadow_mask.png",
            "water_mask": "lookback_static/water.png",
        }
    return {k: (rel, runtime_dir / rel) for k, rel in rels.items()}


def inspect_png(p: Path) -> dict:
    raw_bytes = p.stat().st_size
    file_sha = sha256_file(p)
    with Image.open(p) as im:
        w, h = im.size
        mode = im.mode
        arr = np.asarray(im)
        pix_sha = hashlib.sha256(arr.tobytes()).hexdigest()
        # Check whether image is completely empty (all alpha == 0 or all pixels == 0)
        if mode == "RGBA":
            nonzero_px = int((arr[..., 3] > 0).sum())
        elif mode == "L":
            nonzero_px = int((arr > 0).sum())
        else:
            nonzero_px = w * h
    return {
        "bytes": raw_bytes,
        "w": w,
        "h": h,
        "mode": mode,
        "file_sha256": file_sha,
        "pixel_sha256": pix_sha,
        "rgba_decoded_bytes": w * h * 4,
        "compact_decoded_bytes": (w * h) if mode == "L" else (w * h * 4),
        "nonzero_px": nonzero_px,
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m3-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    m3_dir = args.m3_dir.resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "qa").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    m3_check = verify_m3_freeze(m3_dir)
    bundle_txt = (m3_dir / "replay" / "m3_replay_bundle.js").read_text(encoding="utf-8")
    bundle = json.loads(bundle_txt.split("window.__M3_BUNDLE__ = ", 1)[1].rstrip().rstrip(";"))
    runtime_dir = m3_dir / "layers" / "runtime"

    # Inspect every referenced PNG once
    file_meta_cache: dict[str, dict] = {}

    def get_meta(rel: str, p: Path) -> dict:
        if rel not in file_meta_cache:
            assert p.exists(), f"Missing runtime PNG: {p}"
            file_meta_cache[rel] = inspect_png(p)
        return file_meta_cache[rel]

    # Audit both 105f (continuous) and 109f (with 4 off-segment stills)
    scope_reports = {}
    canonical_dedup_map: dict[str, dict] = {}  # cam -> {rel_url -> canonical_rel_url}
    reuse_counts_105: dict[str, dict[str, int]] = {"Cam_E0_Work": defaultdict(int), "Cam_M1_Lookback": defaultdict(int)}
    reuse_counts_109: dict[str, dict[str, int]] = {"Cam_E0_Work": defaultdict(int), "Cam_M1_Lookback": defaultdict(int)}

    for scope_name, frame_list in [("continuous_105f", LOADING_105), ("all_109f", ALL_109)]:
        cam_rep = {}
        for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
            stat_files = static_files_for_cam(cam, runtime_dir)
            stat_disk = 0
            stat_rgba_raw = 0
            stat_details = {}
            for sk, (rel, p) in stat_files.items():
                m = get_meta(rel, p)
                stat_disk += m["bytes"]
                stat_rgba_raw += m["rgba_decoded_bytes"]
                stat_details[sk] = {"rel": rel, **m}

            # M3 static CPU accounting: 5 raw RGBA arrays (20.32MB) + plateLin(12.19MB) + statZ(4.06MB) + 2 masks(2.03MB)
            n_full = bundle["width"] * bundle["height"]
            stat_derived_bytes = n_full * 12 + n_full * 4 + n_full * 2  # plateLin + statZ + deckAllowed + waterAllowed
            m3_static_cpu_bytes = stat_rgba_raw + stat_derived_bytes
            # B static CPU accounting: keep plateU8 + derived arrays, reclaim 4 raw static mask/rg16 RGBA buffers immediately!
            b_static_cpu_bytes = (n_full * 4) + stat_derived_bytes

            slot_stats = {}
            slot_url_sets = defaultdict(set)
            slot_pix_to_first_url = defaultdict(dict)
            slot_pix_groups = defaultdict(lambda: defaultdict(list))
            slot_empty_frames = defaultdict(list)

            for f in frame_list:
                fm = bundle["frames"][str(f)]
                fmap = resolve_frame_files(cam, fm, runtime_dir)
                for slot, (rel, p) in fmap.items():
                    m = get_meta(rel, p)
                    slot_url_sets[slot].add(rel)
                    pix_key = (m["w"], m["h"], m["mode"], m["pixel_sha256"])
                    if pix_key not in slot_pix_to_first_url[slot]:
                        slot_pix_to_first_url[slot][pix_key] = rel
                    slot_pix_groups[slot][pix_key].append((f, rel))
                    if m["nonzero_px"] == 0:
                        slot_empty_frames[slot].append(f)

            tot_dyn_disk = 0
            tot_dyn_rgba_m3 = 0
            tot_dyn_disk_dedup = 0
            tot_dyn_rgba_dedup = 0
            tot_dyn_compact_dedup = 0
            tot_dyn_files = 0

            for slot in ["water_rgba", "ship_rgba", "ship_rg16", "worker_rgba", "worker_rg16", "crate_rgba", "crate_rg16", "deck_alpha"]:
                urls = sorted(slot_url_sets[slot])
                disk_b = sum(file_meta_cache[u]["bytes"] for u in urls)
                rgba_b = sum(file_meta_cache[u]["rgba_decoded_bytes"] for u in urls)
                # Content-deduplicated unique pixel states
                canon_urls = sorted(set(slot_pix_to_first_url[slot].values()))
                dedup_disk_b = sum(file_meta_cache[u]["bytes"] for u in canon_urls)
                dedup_rgba_b = sum(file_meta_cache[u]["rgba_decoded_bytes"] for u in canon_urls)
                # Compact decoding: deck_alpha -> 1 byte/px, rg16 -> Float32/Uint16 depth (keep 4B/px Float32 filled Z, dropping raw RGBA!)
                dedup_compact_b = sum(
                    file_meta_cache[u]["w"] * file_meta_cache[u]["h"] * (1 if slot == "deck_alpha" else 4)
                    for u in canon_urls
                )
                # Find duplicate pixel clusters across distinct URLs
                extra_dup_clusters = []
                for pk, lst in slot_pix_groups[slot].items():
                    distinct_urls = sorted(set(r for _, r in lst))
                    if len(distinct_urls) > 1:
                        extra_dup_clusters.append({
                            "canonical_url": slot_pix_to_first_url[slot][pk],
                            "duplicate_urls_count": len(distinct_urls),
                            "frames": [ff for ff, _ in lst],
                        })

                tot_dyn_disk += disk_b
                tot_dyn_rgba_m3 += rgba_b
                tot_dyn_disk_dedup += dedup_disk_b
                tot_dyn_rgba_dedup += dedup_rgba_b
                tot_dyn_compact_dedup += dedup_compact_b
                tot_dyn_files += len(urls)

                slot_stats[slot] = {
                    "frame_slots": len(frame_list),
                    "unique_urls_m3": len(urls),
                    "unique_pixel_contents": len(canon_urls),
                    "empty_zero_frames_count": len(slot_empty_frames[slot]),
                    "m3_disk_bytes": disk_b,
                    "m3_disk_mib": round(disk_b / 1048576.0, 3),
                    "m3_rgba_decoded_bytes": rgba_b,
                    "m3_rgba_decoded_mib": round(rgba_b / 1048576.0, 3),
                    "dedup_disk_bytes": dedup_disk_b,
                    "dedup_disk_mib": round(dedup_disk_b / 1048576.0, 3),
                    "dedup_rgba_decoded_bytes": dedup_rgba_b,
                    "dedup_compact_decoded_bytes": dedup_compact_b,
                    "dedup_compact_decoded_mib": round(dedup_compact_b / 1048576.0, 3),
                    "extra_content_dup_clusters_count": len(extra_dup_clusters),
                    "extra_content_dup_clusters_sample": extra_dup_clusters[:5],
                }

                # Record canonical map & reuse counts
                if scope_name == "all_109f":
                    if cam not in canonical_dedup_map:
                        canonical_dedup_map[cam] = {}
                    for pk, lst in slot_pix_groups[slot].items():
                        canon = slot_pix_to_first_url[slot][pk]
                        for ff, r in lst:
                            canonical_dedup_map[cam][r] = canon
                            reuse_counts_109[cam][canon] += 1
                else:
                    for pk, lst in slot_pix_groups[slot].items():
                        canon = slot_pix_to_first_url[slot][pk]
                        for ff, _ in lst:
                            reuse_counts_105[cam][canon] += 1

            total_disk = stat_disk + tot_dyn_disk
            total_m3_cpu_peak = m3_static_cpu_bytes + tot_dyn_rgba_m3
            total_m3_gpu_peak = stat_rgba_raw + tot_dyn_rgba_m3
            water_s = slot_stats["water_rgba"]

            cam_rep[cam] = {
                "static": {
                    "file_count": len(stat_files),
                    "disk_bytes": stat_disk,
                    "disk_mib": round(stat_disk / 1048576.0, 3),
                    "raw_rgba_bytes": stat_rgba_raw,
                    "derived_cpu_bytes": stat_derived_bytes,
                    "m3_static_cpu_bytes": m3_static_cpu_bytes,
                    "m3_static_cpu_mib": round(m3_static_cpu_bytes / 1048576.0, 3),
                    "b_reclaimed_static_cpu_bytes": b_static_cpu_bytes,
                    "b_reclaimed_static_cpu_mib": round(b_static_cpu_bytes / 1048576.0, 3),
                    "static_reclaim_saving_bytes": m3_static_cpu_bytes - b_static_cpu_bytes,
                },
                "dynamic_totals": {
                    "unique_files_m3": tot_dyn_files,
                    "disk_bytes_m3": tot_dyn_disk,
                    "disk_mib_m3": round(tot_dyn_disk / 1048576.0, 3),
                    "disk_bytes_content_dedup": tot_dyn_disk_dedup,
                    "disk_mib_content_dedup": round(tot_dyn_disk_dedup / 1048576.0, 3),
                    "rgba_decoded_bytes_m3": tot_dyn_rgba_m3,
                    "rgba_decoded_mib_m3": round(tot_dyn_rgba_m3 / 1048576.0, 3),
                    "compact_decoded_bytes_dedup": tot_dyn_compact_dedup,
                    "compact_decoded_mib_dedup": round(tot_dyn_compact_dedup / 1048576.0, 3),
                },
                "grand_totals": {
                    "total_files_m3": len(stat_files) + tot_dyn_files,
                    "total_disk_bytes_m3": total_disk,
                    "total_disk_mib_m3": round(total_disk / 1048576.0, 3),
                    "total_m3_cpu_peak_bytes": total_m3_cpu_peak,
                    "total_m3_cpu_peak_mib": round(total_m3_cpu_peak / 1048576.0, 3),
                    "total_m3_gpu_peak_bytes": total_m3_gpu_peak,
                    "total_m3_gpu_peak_mib": round(total_m3_gpu_peak / 1048576.0, 3),
                    "water_v2_share_of_total_disk_pct": round(water_s["m3_disk_bytes"] * 100.0 / total_disk, 2),
                    "water_v2_share_of_dyn_disk_pct": round(water_s["m3_disk_bytes"] * 100.0 / tot_dyn_disk, 2),
                    "water_v2_share_of_m3_cpu_peak_pct": round(water_s["m3_rgba_decoded_bytes"] * 100.0 / total_m3_cpu_peak, 2),
                    "water_v2_share_of_dyn_decoded_pct": round(water_s["m3_rgba_decoded_bytes"] * 100.0 / tot_dyn_rgba_m3, 2),
                },
                "by_slot": slot_stats,
            }
        scope_reports[scope_name] = cam_rep

    # Build clean M3b canonical asset index for replay/runtime consumption (referencing M3 runtime PNGs directly — NO PNG duplication!)
    frames_index = {}
    for f in ALL_109:
        fm = bundle["frames"][str(f)]
        entry = {
            "f": f,
            "t": fm["t"],
            "phase": fm["phase"],
            "cratePhase": fm["cratePhase"],
            "shipAssetF": fm["shipAssetF"],
            "crateAssetF": fm["crateAssetF"],
            "crateIsPreRelease": fm["crateIsPreRelease"],
            "workRois": fm["workRois"],
            "assets": {},
        }
        for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
            fmap = resolve_frame_files(cam, fm, runtime_dir)
            entry["assets"][cam] = {
                slot: canonical_dedup_map[cam][rel]
                for slot, (rel, _) in fmap.items()
            }
        frames_index[str(f)] = entry

    asset_catalog = {}
    for rel, m in sorted(file_meta_cache.items()):
        # Include only static files + canonical deduplicated dynamic files
        cam_tag = "Cam_E0_Work" if rel.startswith("work_") else "Cam_M1_Lookback"
        is_static = ("_static/" in rel)
        if not is_static and canonical_dedup_map[cam_tag].get(rel) != rel:
            continue
        asset_catalog[rel] = {
            "bytes": m["bytes"],
            "w": m["w"],
            "h": m["h"],
            "mode": m["mode"],
            "rgba_bytes": m["rgba_decoded_bytes"],
            "sha256": m["file_sha256"],
            "reuse_105f": 105 if is_static else reuse_counts_105[cam_tag].get(rel, 0),
            "reuse_109f": 109 if is_static else reuse_counts_109[cam_tag].get(rel, 0),
            "is_pinned_endpose": (not is_static) and (reuse_counts_105[cam_tag].get(rel, 0) >= 10),
        }

    asset_index_doc = {
        "schema": "starfire.m3b_asset_index.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "upstream_m3_commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
        "upstream_m3_runtime_rel_default": "../../exp_harbor_m3/layers/runtime/",
        "upstream_m3_movie_rel_default": "../../exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4",
        "width": bundle["width"],
        "height": bundle["height"],
        "fps": bundle["fps"],
        "depthStepM": bundle["depthStepM"],
        "zTolM": bundle["zTolM"],
        "releaseFrame": bundle["releaseFrame"],
        "landingFrame": bundle["landingFrame"],
        "loadingSegment": bundle["loadingSegment"],
        "sampledStills": bundle["sampledStills"],
        "key5Frames": bundle["key5Frames"],
        "allFrames": bundle["allFrames"],
        "lookbackRois": bundle["lookbackRois"],
        "staticInputs": {
            "Cam_E0_Work": {
                "plate": "work_static/work_bridge_plate.png",
                "fallbackOrigPlate": "work_static/fallback_orig_plate.png",
                "staticRg16": "work_static/static_rg16_id.png",
                "receiverDeck": "work_static/receiver_deck.png",
                "staticShadowMask": "work_static/static_shadow_mask.png",
                "waterMask": "work_static/water.png",
                "deckMode": "e6_floor",
                "shadowFloorLin": [0.022, 0.017, 0.012],
                "neighbor8": True,
            },
            "Cam_M1_Lookback": {
                "plate": "lookback_static/m1_plate.png",
                "staticRg16": "lookback_static/static_rg16_id.png",
                "receiverDeck": "lookback_static/receiver_deck.png",
                "staticShadowMask": "lookback_static/static_shadow_mask.png",
                "waterMask": "lookback_static/water.png",
                "deckMode": "m1_tint",
                "deckTintLin": [0.3, 0.36, 0.42],
                "neighbor8": False,
            },
        },
        "canonical_assets_count": len(asset_catalog),
        "asset_catalog": asset_catalog,
        "frames": frames_index,
    }

    audit_doc = {
        "schema": "starfire.m3b_input_and_redundancy_audit.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "m3_upstream_verification": m3_check,
        "scopes": scope_reports,
    }

    (out_dir / "qa" / "m3b_input_and_redundancy_audit.json").write_text(
        json.dumps(audit_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "data" / "m3b_asset_index.json").write_text(
        json.dumps(asset_index_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    # Also emit JS bundle wrapper so replay HTML loads cleanly with zero extra fetch
    (out_dir / "replay").mkdir(parents=True, exist_ok=True)
    (out_dir / "replay" / "m3b_asset_index.js").write_text(
        "window.__M3B_INDEX__ = " + json.dumps(asset_index_doc, separators=(",", ":"), ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    # Concise stdout summary
    summary = {"status": "OK", "elapsed_s": audit_doc["elapsed_s"], "m3_freeze_verified": m3_check["files_verified"]}
    for sc in ("continuous_105f", "all_109f"):
        summary[sc] = {}
        for cam in ("Cam_E0_Work", "Cam_M1_Lookback"):
            gt = scope_reports[sc][cam]["grand_totals"]
            w = scope_reports[sc][cam]["by_slot"]["water_rgba"]
            st = scope_reports[sc][cam]["static"]
            summary[sc][cam] = {
                "total_disk_mib": gt["total_disk_mib_m3"],
                "m3_cpu_peak_mib": gt["total_m3_cpu_peak_mib"],
                "m3_gpu_peak_mib": gt["total_m3_gpu_peak_mib"],
                "static_reclaim_mib": round(st["static_reclaim_saving_bytes"] / 1048576.0, 2),
                "water_disk_mib": w["m3_disk_mib"],
                "water_disk_pct": gt["water_v2_share_of_total_disk_pct"],
                "water_rgba_mib": w["m3_rgba_decoded_mib"],
                "water_cpu_pct": gt["water_v2_share_of_m3_cpu_peak_pct"],
                "water_unique_px": f"{w['unique_pixel_contents']}/{w['unique_urls_m3']}",
                "slot_unique_px": {
                    sl: f"{d['unique_pixel_contents']}/{d['unique_urls_m3']} (empty={d['empty_zero_frames_count']})"
                    for sl, d in scope_reports[sc][cam]["by_slot"].items()
                },
            }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
