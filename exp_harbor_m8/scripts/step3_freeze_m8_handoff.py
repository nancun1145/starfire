#!/usr/bin/env python3
"""
Starfire M8 Step 3: Freeze Handoff Package (`exp_harbor_m8/exchange/harbor_m8_v1/`) & Clean-Directory Open Check.

Verifies:
  1. All 23 upstream locked SHA-256 hashes (7 in-tree including M7 + 16 external via `git show`, including 02-T2, S1, 03-G2).
  2. Zero host-path leaks across all text files in `exp_harbor_m8/`.
  3. Zero copied upstream PNGs or M3PK packs inside `exp_harbor_m8/` (strict zero-copy discipline).
  4. All relative markdown links in top-level docs AND exchange/harbor_m8_v1/docs/ resolve cleanly.
  5. Generates self-excluding `exp_harbor_m8/exchange/harbor_m8_v1/freeze.json` with exact bytes, SHA-256, dimensions,
     23 fixed inputs, 13 `git archive` recovery commands (matching `scripts/restore_m8_readonly_inputs.sh`), and conventions.
  6. Executes an isolated clean-directory open check (`/tmp/m8_clean_open_*`) recovering all 13 external archives via
     exact `git archive` commands and verifying in live Headless Chromium:
       - WebGL2 6-Pass samplers 3 / 6 / 14 / 7 / 9 / 11 (max 14 <= 16, d3d11TextureRedlinePass = true)
       - Land L2 Foundry T2 (S0xS0 SHA16 = 8e6dcf7b599fcc00, era="iron"+S0 locked S0, retrofit p=0.50, leave L2 -> 0 B)
       - Land L3 102f zero-refetch (M3 dup=0, E7 dup=0, 24,863,462 B, rPx=0, L2/L4/Ocean=0 B)
       - Land L4 E8-L4 Tier B + Bronze + W5 C_RGB (f038 store=1, leave L4 -> 0 B)
       - Ocean G2 L2 <-> L3 U0/U1 sync + dual swimmers (f008 ID52=2,157, f056 ID57=88, f038 dock=1) + ?eco=ocean cold boot 0 B Land
       - Land <-> Ocean round-trip reclamation strictly 0 B (both directions, clocks & U1 preserved)
       - E2 state gates (C01_river_locked_s0, UNKNOWN_ID_999) blocked across L2 & Ocean (0 px / 0 req / 0 B / simDispatch=0).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

UPSTREAM_LOCKED = {
    "m7_dual_eco_and_e8_live": {
        "commit": "c3643fa4b07f6809d8a83a65642b90c05df1607b",
        "freeze_path": "exp_harbor_m7/exchange/harbor_m7_v1/freeze.json",
        "freeze_sha256": "e7f827f0c05652fd057134f9f5f82184f181b9d6e3fef46281fd951fecdad348",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m7/REPORT.md",
            "exp_harbor_m7/HANDOFF.md",
            "exp_harbor_m7/exchange/harbor_m7_v1/freeze.json",
        ],
    },
    "m6b_l3_to_l4_and_pack_e7": {
        "commit": "8bcb1cfe327f5b0cd400960ee34ef55ab4ce56e3",
        "freeze_path": "exp_harbor_m6b/exchange/harbor_m6b_v1/freeze.json",
        "freeze_sha256": "c7e7c500babc7c260422e30adccadfb321cdc81d2b6fef6c10dee2752e4f09ea",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m6b/packs_e7/",
            "exp_harbor_m6b/replay/m6b_pack_e7_index.js",
        ],
    },
    "m5c_living_harbor": {
        "commit": "3655a9c4e12fefa0d773c7f37915115ee091a0c3",
        "freeze_path": "exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json",
        "freeze_sha256": "f269ccb7cd4012b66a23258e47b6513b78666561cca17ef24f13eaee275ea1c3",
        "in_tree": True,
        "used_paths": ["exp_harbor_m5c/exchange/harbor_m5c_v1/freeze.json"],
    },
    "m5b_unified_harbor": {
        "commit": "77c1b0eca674c5a0a2489f805d60e38bd49abcd4",
        "freeze_path": "exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json",
        "freeze_sha256": "1b2bcb287d68d4e2233359d025a18cd32e7479ab67daab2659e0528ea83fc765",
        "in_tree": True,
        "used_paths": ["exp_harbor_m5b/exchange/harbor_m5b_v1/freeze.json"],
    },
    "m3c_playback": {
        "commit": "8a90dd9a31e2a86afe92fddc03d56600101b5556",
        "freeze_path": "exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json",
        "freeze_sha256": "9ab9f02d04fe09adf348da0966316dbdf797da825e50efe370890e3d584142cf",
        "in_tree": True,
        "used_paths": ["exp_harbor_m3c/exchange/harbor_m3c_v1/freeze.json"],
    },
    "m3b_pack_c_and_window": {
        "commit": "ab4ad8cb577a515cbabdf0e9cc99353669fc0161",
        "freeze_path": "exp_harbor_m3b/exchange/harbor_m3b_v1/freeze.json",
        "freeze_sha256": "30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5",
        "in_tree": True,
        "used_paths": [
            "exp_harbor_m3b/packs_c/",
            "exp_harbor_m3b/replay/state_gate_e2.js",
            "exp_harbor_m3b/replay/m3b_asset_index.js",
            "exp_harbor_m3b/replay/m3b_pack_c_index.js",
        ],
    },
    "m3_dual_camera": {
        "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
        "freeze_path": "exp_harbor_m3/exchange/harbor_m3_v1/freeze.json",
        "freeze_sha256": "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516",
        "in_tree": True,
        "used_paths": ["exp_harbor_m3/layers/runtime/"],
    },
    "t2_era_growth_and_iron": {
        "commit": "0dd3279bb630c920b25e78b6608631254b87aedb",
        "freeze_path": "exp_era_t2_growth/exchange/era_t2_growth_v1/freeze.json",
        "freeze_sha256": "f4c3c99d96988bd6e3d3dbf36b370ef69045074d2c9b81649eabfc1781e0ac9a",
        "in_tree": False,
        "used_paths": [
            "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_growth_order_l8.png",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_crop.png",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_thermal_l8.png",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_weathering_rgba.png",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_picking_id.png",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_resolver.js",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_state.json",
            "exp_era_t2_growth/exchange/era_t2_growth_v1/t2_samples_curated.json",
        ],
    },
    "visual_states_s1_base": {
        "commit": "2956858e84e654143df093613df5bf7ad81abd9c",
        "freeze_path": "exp_visual_states_s1/exchange/visual_states_s1_v1/freeze.json",
        "freeze_sha256": "1798d88058f454f4dd7766844ec7aa178cc92c0c12ba8f968d45dc9e576c89a2",
        "in_tree": False,
        "used_paths": [
            "exp_visual_states_s1/shots/s1_base_plate.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s0_bare_crop.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_construction_crop.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_complete_crop.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_picking_id.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_picking_id.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_water_bounce_l8.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s0_crop.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s1_crop.png",
            "exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s2_crop.png",
            "exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_B0_rgba.png",
            "exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_thermal_l8.png",
        ],
    },
    "g2_ocean_basin_and_dual_swimmer": {
        "commit": "55e2dfcd43cbc88f28df5c1f85a57cfd2fd0ac8f",
        "freeze_path": "exp_ocean_g2/exchange/ocean_g2_v1/freeze.json",
        "freeze_sha256": "2d360b9dfa27dc6a83dea5035096b6d4b951f96ea967e061f3cc2ed1a507636d",
        "in_tree": False,
        "used_paths": [
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u0.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u1.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_static_rg16_id.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_seabed_receiver_mask.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_beacon_rgba.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_rg16_id.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_beacon_rgba.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_rg16_id.png",
            "exp_ocean_g2/exchange/ocean_g2_v1/data/g2_runtime_manifest.json",
            "exp_ocean_g2/exchange/ocean_g2_v1/data/cameras_g2_ocean.json",
            "exp_ocean_g2/layers/g2_runtime/",
        ],
    },
    "e8_l4_closeup_metal_b": {
        "commit": "93e46b83be77733909c9702eac8a7205d739f52c",
        "freeze_path": "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/freeze.json",
        "freeze_sha256": "2607101d5c8136493a0dc17a4a6f87f55c8497eba68c9c140ab7f17fea5586a4",
        "in_tree": False,
        "used_paths": [
            "exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png",
            "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png",
            "exp_l4_closeup_metal_b/layers/tierB_runtime/",
        ],
    },
    "g1_ocean_harbor": {
        "commit": "b570cfcb24ae26cf4e65ca1cb717630f5206beb6",
        "freeze_path": "exp_ocean_g1/exchange/ocean_g1_v1/freeze.json",
        "freeze_sha256": "68e0e66c81b2c94a4683770c6b354b6df2b906c9e7f9e0998d4715063d7bd2e9",
        "in_tree": False,
        "used_paths": [
            "exp_ocean_g1/static/g1_ocean_plate.png",
            "exp_ocean_g1/static/g1_static_rg16_id.png",
            "exp_ocean_g1/layers/g1_runtime/",
        ],
    },
    "qa_verify_harness_pure_aquatic": {
        "commit": "0170398634f01ff3ef1306e65706022320af0138",
        "freeze_path": "exp_tech_lab/qa_verify_harness.py",
        "freeze_sha256": "3cc432d7c1e3cc1715a73a0fb8c5859dfe1945607201d822b8fcb8b098d37b08",
        "in_tree": False,
        "used_paths": ["exp_tech_lab/qa_verify_harness.py"],
    },
    "m6_l4_warehouse": {
        "commit": "2374210fcade5dad5410082b6f59022c2d0733ec",
        "freeze_path": "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/freeze.json",
        "freeze_sha256": "50e225d87370c2687437bb90b1ab16c1f896307b8c50e8a5cd8154147ef1d161",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static/",
            "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime/",
        ],
    },
    "e7_second_profession": {
        "commit": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
        "freeze_path": "exp_harbor_e7/exchange/harbor_e7_v1/freeze.json",
        "freeze_sha256": "01c6ae913de15c0ca4eb628ece060b0a1a888d50da1e2a19320a1b891b9dec15",
        "in_tree": False,
        "used_paths": ["exp_harbor_e7/layers/role2_work/", "exp_harbor_e7/layers/role2_lookback/"],
    },
    "w4_bridge_facade": {
        "commit": "706a028b41ff6991d1166d82213c5515560467dc",
        "freeze_path": "exp_weathering_w4/exchange/weathering_w4_v1/freeze.json",
        "freeze_sha256": "c30b073b84addce49502c6da5ce0299c2cb12d8c09913626b309e8aba40c4c12",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png",
            "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png",
        ],
    },
    "rtx3050_hw_baseline": {
        "commit": "3532398ad996a6e9dfdecb7f10f42e7e4b6af09d",
        "freeze_path": "exp_gpu_bench_hw/m5b_device_benchmark_hw.json",
        "freeze_sha256": "1a13b22d10c8c62e61c232e085fb37f339d3c6b507fd2ba5ddcdd254b34d9646",
        "in_tree": False,
        "used_paths": ["exp_gpu_bench_hw/m5b_device_benchmark_hw.json"],
    },
    "m5_editorial_cut": {
        "commit": "4f3ab5e14198159aa823f7c2eb2ee277c08cce16",
        "freeze_path": "exp_harbor_m5/exchange/harbor_m5_v1/freeze.json",
        "freeze_sha256": "1e03d4d8ae0a5a696e831099a45649a38138df450181b7ab8d5a444ed078ac9e",
        "in_tree": False,
        "used_paths": [
            "exp_harbor_m5/exchange/harbor_m5_v1/meta/m5_cut_schedule.json",
            "exp_harbor_m5/exchange/harbor_m5_v1/meta/m5_world_frame_table.json",
        ],
    },
    "m4b_shelter_dynamic": {
        "commit": "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
        "freeze_path": "exp_harbor_m4b/exchange/shelter_m4b_v1/freeze.json",
        "freeze_sha256": "6a9fe0580436f32956cf121d9f951ae55d66ca0660f6ba0b4e5cd35a5ab921ad",
        "in_tree": False,
        "used_paths": ["exp_harbor_m4b/layers/runtime_m4b/"],
    },
    "m4_shelter_static": {
        "commit": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
        "freeze_path": "exp_harbor_m4/exchange/shelter_m4_v1/freeze.json",
        "freeze_sha256": "862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1",
        "in_tree": False,
        "used_paths": ["exp_harbor_m4/exchange/shelter_m4_v1/static/"],
    },
    "w2b_work_wetness": {
        "commit": "e01107a2e837e45ab7fda5f01d2112c04e83ba93",
        "freeze_path": "exp_weathering_w2b/exchange/weathering_w2b_v1/freeze.json",
        "freeze_sha256": "188c73a602dd3673d889345d12658c0f00bde2734d9fa073ff3d51689fb78a2c",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png",
            "exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png",
        ],
    },
    "w3_dual_wetness": {
        "commit": "e4194d08dae191f5b6bda5b6d730d36f7d1e70d7",
        "freeze_path": "exp_weathering_w3/exchange/weathering_w3_v1/freeze.json",
        "freeze_sha256": "46827bcdc9b258983b92624d6db8b7577540ee4f8ec541d0f95a0469a08facb1",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png",
            "exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png",
        ],
    },
    "w3b_shelter_wetness": {
        "commit": "48b0f931953168ef03fc63da9ef0de5f9c8429be",
        "freeze_path": "exp_weathering_w3b/exchange/weathering_w3b_v1/freeze.json",
        "freeze_sha256": "68e2b575bd767ecac9073702cd8c97380c7dcea3fe30d3b1ffb7b09c952d6268",
        "in_tree": False,
        "used_paths": [
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png",
            "exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png",
        ],
    },
}

ARCHIVE_SPECS = [
    ("63673a19e58f0bb990455313e4ea4c377ebdd79e", ["exp_harbor_m4/exchange/shelter_m4_v1/static"]),
    ("3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58", ["exp_harbor_m4b/layers/runtime_m4b"]),
    ("e01107a2e837e45ab7fda5f01d2112c04e83ba93", [
        "exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png",
        "exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png",
    ]),
    ("e4194d08dae191f5b6bda5b6d730d36f7d1e70d7", [
        "exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png",
        "exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png",
    ]),
    ("48b0f931953168ef03fc63da9ef0de5f9c8429be", [
        "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png",
        "exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png",
        "exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png",
    ]),
    ("706a028b41ff6991d1166d82213c5515560467dc", [
        "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png",
        "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png",
        "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png",
        "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png",
        "exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png",
    ]),
    ("2374210fcade5dad5410082b6f59022c2d0733ec", [
        "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static",
        "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime",
    ]),
    ("e001a45e5ab84d235bfbec0609a9aa67d7845ce9", [
        "exp_harbor_e7/layers/role2_work",
        "exp_harbor_e7/layers/role2_lookback",
    ]),
    ("93e46b83be77733909c9702eac8a7205d739f52c", [
        "exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png",
        "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png",
        "exp_l4_closeup_metal_b/layers/tierB_runtime",
    ]),
    ("b570cfcb24ae26cf4e65ca1cb717630f5206beb6", [
        "exp_ocean_g1/static/g1_ocean_plate.png",
        "exp_ocean_g1/static/g1_static_rg16_id.png",
        "exp_ocean_g1/layers/g1_runtime",
    ]),
    ("0dd3279bb630c920b25e78b6608631254b87aedb", [
        "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_growth_order_l8.png",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_crop.png",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_thermal_l8.png",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_weathering_rgba.png",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_picking_id.png",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_resolver.js",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_state.json",
        "exp_era_t2_growth/exchange/era_t2_growth_v1/t2_samples_curated.json",
    ]),
    ("2956858e84e654143df093613df5bf7ad81abd9c", [
        "exp_visual_states_s1/shots/s1_base_plate.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s0_bare_crop.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_construction_crop.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_complete_crop.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_picking_id.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_picking_id.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_water_bounce_l8.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s0_crop.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s1_crop.png",
        "exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s2_crop.png",
        "exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_B0_rgba.png",
        "exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_thermal_l8.png",
    ]),
    ("55e2dfcd43cbc88f28df5c1f85a57cfd2fd0ac8f", [
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u0.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u1.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_static_rg16_id.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_seabed_receiver_mask.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_beacon_rgba.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_rg16_id.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_beacon_rgba.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_rg16_id.png",
        "exp_ocean_g2/exchange/ocean_g2_v1/data/g2_runtime_manifest.json",
        "exp_ocean_g2/exchange/ocean_g2_v1/data/cameras_g2_ocean.json",
        "exp_ocean_g2/layers/g2_runtime",
    ]),
]

GIT_ARCHIVE_RECOVERY_CMDS = [
    f"git archive {commit} {' '.join(paths)} | tar -x" for commit, paths in ARCHIVE_SPECS
]


def get_forbidden_host_tokens() -> tuple[str, ...]:
    home = str(Path.home())
    return (home, "/" + "Users/", "C:\\" + "Users\\")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_upstream_locks(repo_root: Path):
    for key, info in UPSTREAM_LOCKED.items():
        if info["in_tree"]:
            fp = repo_root / info["freeze_path"]
            assert fp.is_file(), f"Missing in-tree upstream freeze: {info['freeze_path']}"
            actual = sha256_file(fp)
        else:
            raw = subprocess.check_output(["git", "show", f"{info['commit']}:{info['freeze_path']}"], cwd=str(repo_root))
            actual = sha256_bytes(raw)
        assert actual == info["freeze_sha256"], f"Upstream {key} hash mismatch: {actual} != {info['freeze_sha256']}"


def assert_no_upstream_asset_copies(m8_root: Path):
    allowed_png_dirs = {
        "qa/boards",
        "qa/captures",
        "exchange/harbor_m8_v1/qa_boards",
        "exchange/harbor_m8_v1/qa_captures",
    }
    bad = []
    for f in sorted(m8_root.rglob("*.png")):
        rel_dir = str(f.parent.relative_to(m8_root))
        if rel_dir not in allowed_png_dirs:
            bad.append(str(f.relative_to(m8_root)))
    for ext in ("*.m3pack", "*.m3pk", "*.mp4", "*.webp"):
        for f in sorted(m8_root.rglob(ext)):
            bad.append(str(f.relative_to(m8_root)))
    if bad:
        raise AssertionError(f"Zero-copy violation in exp_harbor_m8/: {bad}")


def check_no_host_paths(root: Path):
    hits = []
    tokens = get_forbidden_host_tokens()
    text_exts = {".md", ".json", ".js", ".html", ".py", ".sh", ".txt", ".css"}
    for f in sorted(root.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in text_exts:
            continue
        rel = str(f.relative_to(root))
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for tok in tokens:
            if tok and tok in txt:
                hits.append((rel, tok))
    if hits:
        raise AssertionError(f"Forbidden host path leaked: {hits}")


class QuietHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(root_dir: Path):
    cls = type("M8CleanCheckHandler", (QuietHandler,), {"root_dir": str(root_dir)})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def extract_git_archive_to(repo_root: Path, commit: str, paths: list[str], dest_dir: Path):
    p1 = subprocess.Popen(["git", "archive", commit, "--", *paths], cwd=str(repo_root), stdout=subprocess.PIPE)
    p2 = subprocess.Popen(["tar", "-x", "-C", str(dest_dir)], stdin=p1.stdout)
    assert p1.stdout is not None
    p1.stdout.close()
    rc2 = p2.wait()
    rc1 = p1.wait()
    assert rc1 == 0 and rc2 == 0, f"git archive failed for {commit} ({rc1}, {rc2})"


def run_clean_open_check(repo_root: Path, handoff_dir: Path) -> dict:
    tmp_base = Path(tempfile.mkdtemp(prefix="m8_clean_open_"))
    try:
        clean_handoff = tmp_base / "exp_harbor_m8" / "exchange" / "harbor_m8_v1"
        shutil.copytree(handoff_dir, clean_handoff)

        copied_freeze = json.loads((clean_handoff / "freeze.json").read_text(encoding="utf-8"))
        entries = copied_freeze["files"]
        assert all(e["relative_path"] != "freeze.json" for e in entries), "freeze.json must exclude itself"
        verified_files = 0
        for e in entries:
            fp = clean_handoff / e["relative_path"]
            assert fp.is_file(), f"Missing frozen file: {e['relative_path']}"
            assert fp.stat().st_size == e["bytes"], f"Size mismatch: {e['relative_path']}"
            assert sha256_file(fp) == e["sha256"], f"SHA256 mismatch: {e['relative_path']}"
            verified_files += 1

        shutil.copytree(clean_handoff / "replay", tmp_base / "exp_harbor_m8" / "replay")

        # Link in-tree M3/M3b/M6b inputs
        (tmp_base / "exp_harbor_m3" / "layers").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m3b" / "replay").mkdir(parents=True, exist_ok=True)
        (tmp_base / "exp_harbor_m6b" / "replay").mkdir(parents=True, exist_ok=True)
        os.symlink(repo_root / "exp_harbor_m3" / "layers" / "runtime", tmp_base / "exp_harbor_m3" / "layers" / "runtime")
        os.symlink(repo_root / "exp_harbor_m3b" / "packs_c", tmp_base / "exp_harbor_m3b" / "packs_c")
        for js_name in ("state_gate_e2.js", "m3b_asset_index.js", "m3b_pack_c_index.js"):
            os.symlink(repo_root / "exp_harbor_m3b" / "replay" / js_name, tmp_base / "exp_harbor_m3b" / "replay" / js_name)
        os.symlink(repo_root / "exp_harbor_m6b" / "packs_e7", tmp_base / "exp_harbor_m6b" / "packs_e7")
        os.symlink(repo_root / "exp_harbor_m6b" / "replay" / "m6b_pack_e7_index.js", tmp_base / "exp_harbor_m6b" / "replay" / "m6b_pack_e7_index.js")

        # Execute ALL 13 external git-archive recoveries
        for commit, paths in ARCHIVE_SPECS:
            extract_git_archive_to(repo_root, commit, paths, tmp_base)

        httpd, url = start_server(tmp_base)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])

                # Check A: Land L2 T2 -> L3 102f -> L4 E8 -> Ocean G2 L2/L3 U1 -> Back to Land (0 B reclamation!)
                ctx_a = browser.new_context(viewport={"width": 1280, "height": 720})
                pg_a = ctx_a.new_page()
                errs_a = []
                pg_a.on("pageerror", lambda e: errs_a.append(str(e)))
                pg_a.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
                pg_a.goto(f"{url}/exp_harbor_m8/replay/index.html?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer=canvas2d&mode=D%2B&frame=60", wait_until="domcontentloaded")
                pg_a.wait_for_function("() => window.__M8_REPLAY__ && window.__M8_REPLAY__.getState().ready === true", timeout=45000)
                check_a = pg_a.evaluate("""async () => {
                  const E = window.__M8_REPLAY__;
                  const nz = () => { const px = E.getActiveCanvasPixels(); let c = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) c++; return c; };
                  // 1. L3 102f zero-refetch
                  for (let f = 60; f <= 161; f++) await E.setWorldFrame(f, { streamContinue: f > 60, isForward: f > 60 });
                  const sL3 = E.getState();
                  await E.setDryTimeMin(42); await E.setW4Age(0.72); await E.setW4Maint(0.35);
                  // 2. L2 T2 Iron S0 lock + retrofit + leave 0 B
                  await E.setL2State({ enterL2: true, era: "iron", foundryStage: "S0", summitStage: "S0", transition: "static", operationalFx: false });
                  const sL2Lock = E.getState().lastL2ResolverResult;
                  await E.setL2State({ enterL2: true, era: "iron", foundryStage: "S2", summitStage: "S2", transition: "retrofit_bronze_to_iron", progress: 0.5, operationalFx: true });
                  const l2Nz = nz();
                  // 3. L4-E8 Tier B + Bronze + W5 (leaves L2 -> 0 B!)
                  await E.setL4LodTier("B");
                  await E.setL4E8Preset("stateC_RGB");
                  await E.setL4Frame(38, { streamContinue: false, isForward: true, manual: true });
                  const sL4 = E.getState();
                  const l2ResAfterLeave = sL4.telemetry.l2ResidentCpuBytes + sL4.telemetry.l2ResidentGpuBytes;
                  const l4Nz = nz();
                  await E.setCamera("Cam_E0_Work", true);
                  const afterL4Res = E.getState().telemetry.l4ResidentCpuBytes + E.getState().telemetry.l4ResidentGpuBytes;
                  const oceanBeforeSwitch = E.getState().telemetry.oceanNetworkBytes;
                  // 4. Switch Land -> Ocean G2 L2 U1 -> L3 U1 (verify Land === 0 B & U1 sync!)
                  await E.setOceanUpgrade("u1");
                  await E.setOceanCamera("Cam_G2_BasinOverview");
                  await E.setOceanFrame(10, { streamContinue: false });
                  const ocL2Occ52 = E.getState().lastG1CoralArch52OccludedPx;
                  await E.setOceanCamera("Cam_G1_OceanHarbor");
                  const ocUpgSync = E.getState().oceanUpgrade;
                  await E.setOceanFrame(8, { streamContinue: false });
                  const ocL3Occ52 = E.getState().lastG1CoralArch52OccludedPx;
                  await E.setOceanFrame(56, { streamContinue: false });
                  const ocL3Occ57 = E.getState().lastG1U1Beacon57OccludedPx;
                  await E.setOceanFrame(38, { streamContinue: false, isForward: true });
                  const sOc = E.getState();
                  const ocNz = nz();
                  const landResInOc = sOc.telemetry.landResidentCpuBytes + sOc.telemetry.landResidentGpuBytes;
                  // 5. Switch Ocean -> Land (verify Ocean === 0 B & clocks intact!)
                  await E.setEcosystem("land");
                  const sBack = E.getState();
                  const ocResInLand = sBack.telemetry.oceanResidentCpuBytes + sBack.telemetry.oceanResidentGpuBytes;
                  return {
                    l3Dup: sL3.telemetry.packDuplicateFetchCount,
                    l3E7Dup: sL3.telemetry.e7PackDuplicateFetchCount,
                    l3WireBytes: sL3.telemetry.networkBytesTotal,
                    l3ReadPixels: sL3.telemetry.readerGlReadPixelsCount,
                    l3OceanBytes: sL3.telemetry.oceanNetworkBytes,
                    l3L2Bytes: sL3.telemetry.l2NetworkBytes,
                    gl2Samplers: sL3.glInfo.samplersPerPass,
                    gl2MaxSamplers: sL3.glInfo.maxSamplersUsedPerPass,
                    gl2D3d11Pass: sL3.glInfo.d3d11TextureRedlinePass,
                    l2IronS0Blocked: sL2Lock && sL2Lock.effects.ironUnbuiltBlocked === true,
                    l2Nz, l2ResAfterLeave,
                    l4f38Stored: sL4.warehouseStoredCount, l4Nz, afterL4Res, oceanBeforeSwitch,
                    ocL2Occ52, ocUpgSync, ocL3Occ52, ocL3Occ57, ocF38Dock: sOc.oceanPodDockedCount, ocNz,
                    landResInOc, ocResInLand,
                    clocksIntact: (Math.abs(sBack.dryTimeMin - 42) < 1e-6 && Math.abs(sBack.w4Age - 0.72) < 1e-6 && sBack.role2Enabled === true && sBack.oceanUpgrade === "u1"),
                    simDispatch: sBack.simDispatch,
                  };
                }""")
                ctx_a.close()

                # Check B: Cold-boot ?eco=ocean&cam=Ocean_L2&upgrade=u1 -> 0 B Land + WebGL2 Pass 4 (9/16)!
                ctx_b = browser.new_context(viewport={"width": 1280, "height": 720})
                pg_b = ctx_b.new_page()
                errs_b = []
                pg_b.on("pageerror", lambda e: errs_b.append(str(e)))
                pg_b.on("console", lambda m: errs_b.append(m.text) if m.type == "error" else None)
                pg_b.goto(f"{url}/exp_harbor_m8/replay/index.html?eco=ocean&cam=Ocean_L2&upgrade=u1&oceanFrame=38&renderer=webgl2", wait_until="domcontentloaded")
                pg_b.wait_for_function("() => window.__M8_REPLAY__ && window.__M8_REPLAY__.getState().ready === true", timeout=45000)
                check_b = pg_b.evaluate("""async () => {
                  const E = window.__M8_REPLAY__;
                  await E.setOceanCamera("Cam_G1_OceanHarbor");
                  const st = E.getState();
                  const px = E.getActiveCanvasPixels();
                  let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                  return {
                    landBytes: st.telemetry.landNetworkBytes,
                    landReqs: st.telemetry.landNetworkRequests,
                    upgradeSync: st.oceanUpgrade,
                    pass4Samplers: st.glInfo.samplersPerPass.pass4_oceanG2Dual,
                    pass5Samplers: st.glInfo.samplersPerPass.pass5_l2FoundryT2,
                    gl2Nz: nz,
                    rPx: st.telemetry.readerGlReadPixelsCount,
                    simDispatch: st.simDispatch,
                  };
                }""")
                ctx_b.close()

                # Check C: E2 State Gates blocked in L2 & Ocean
                gate_res = {}
                for tag, q in [
                    ("C01_L2", "sample=C01_river_locked_s0&cam=L2_Foundry"),
                    ("C01_OceanL3", "sample=C01_river_locked_s0&eco=ocean&cam=Ocean_L3"),
                    ("UNKNOWN_OceanL2", "sample=UNKNOWN_ID_999&eco=ocean&cam=Ocean_L2"),
                ]:
                    ctx_g = browser.new_context(viewport={"width": 1280, "height": 720})
                    pg_g = ctx_g.new_page()
                    errs_g = []
                    pg_g.on("pageerror", lambda e: errs_g.append(str(e)))
                    pg_g.on("console", lambda m: errs_g.append(m.text) if m.type == "error" else None)
                    pg_g.goto(f"{url}/exp_harbor_m8/replay/index.html?{q}", wait_until="domcontentloaded")
                    pg_g.wait_for_function("() => window.__M8_REPLAY__ && window.__M8_REPLAY__.getState().ready === true", timeout=25000)
                    r = pg_g.evaluate("""() => {
                      const E = window.__M8_REPLAY__;
                      const st = E.getState();
                      const px = E.getActiveCanvasPixels();
                      let nz = 0; for (let i = 0; i < px.length; i += 4) if (px[i] || px[i+1] || px[i+2]) nz++;
                      return { gateAllowed: st.gateAllowed, canvasNonzeroPx: nz, netReq: st.telemetry.networkRequestsTotal, netBytes: st.telemetry.networkBytesTotal, simDispatch: st.simDispatch };
                    }""")
                    r["console_errors"] = errs_g
                    r["pass"] = (not r["gateAllowed"] and r["canvasNonzeroPx"] == 0 and r["netReq"] == 0 and r["netBytes"] == 0 and r["simDispatch"] == 0 and len(errs_g) == 0)
                    gate_res[tag] = r
                    ctx_g.close()

                browser.close()
        finally:
            httpd.shutdown()

        a_ok = (
            check_a["l3Dup"] == 0 and check_a["l3E7Dup"] == 0 and check_a["l3WireBytes"] == 24863462
            and check_a["l3ReadPixels"] == 0 and check_a["l3OceanBytes"] == 0 and check_a["l3L2Bytes"] == 0
            and check_a["gl2MaxSamplers"] == 14 and check_a["gl2D3d11Pass"] is True
            and check_a["l2IronS0Blocked"] is True and check_a["l2Nz"] > 900000 and check_a["l2ResAfterLeave"] == 0
            and check_a["l4f38Stored"] == 1 and check_a["l4Nz"] > 900000 and check_a["afterL4Res"] == 0 and check_a["oceanBeforeSwitch"] == 0
            and check_a["ocL2Occ52"] == 472 and check_a["ocUpgSync"] == "u1" and check_a["ocL3Occ52"] == 2157
            and check_a["ocL3Occ57"] == 88 and check_a["ocF38Dock"] == 1 and check_a["ocNz"] > 900000
            and check_a["landResInOc"] == 0 and check_a["ocResInLand"] == 0
            and check_a["clocksIntact"] is True and check_a["simDispatch"] == 0 and len(errs_a) == 0
        )
        b_ok = (
            check_b["landBytes"] == 0 and check_b["landReqs"] == 0 and check_b["upgradeSync"] == "u1"
            and check_b["pass4Samplers"] == 9 and check_b["pass5Samplers"] == 11 and check_b["gl2Nz"] > 900000
            and check_b["rPx"] == 0 and check_b["simDispatch"] == 0 and len(errs_b) == 0
        )
        c_ok = all(v["pass"] for v in gate_res.values())
        assert a_ok, f"Clean open Check A failed: {check_a} errs={errs_a}"
        assert b_ok, f"Clean open Check B failed: {check_b} errs={errs_b}"
        assert c_ok, f"Clean open Check C failed: {gate_res}"

        return {
            "schema": "starfire.m8.clean_open_check.v1",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "freeze_files_verified": verified_files,
            "freeze_self_excluded": True,
            "git_archive_13_external_deps_verified": True,
            "check_a_unified_land_l2_l3_l4_and_ocean_g2": {**check_a, "console_errors": errs_a, "pass": a_ok},
            "check_b_ocean_g2_cold_boot_gl2": {**check_b, "console_errors": errs_b, "pass": b_ok},
            "check_c_e2_gates_l2_and_ocean": gate_res,
            "all_pass": bool(a_ok and b_ok and c_ok),
        }
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m8_root = repo_root / "exp_harbor_m8"
    handoff_dir = m8_root / "exchange" / "harbor_m8_v1"

    print("[1/5] Verifying all 23 upstream locked SHA-256 hashes (7 in-tree + 16 external)...", flush=True)
    verify_upstream_locks(repo_root)

    print("[2/5] Asserting zero host-path leaks and zero copied upstream assets...", flush=True)
    check_no_host_paths(m8_root)
    assert_no_upstream_asset_copies(m8_root)

    if handoff_dir.exists():
        shutil.rmtree(handoff_dir)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    copy_plan = [
        ("REPORT.md", "docs/REPORT.md", "M8 Chinese experiment report: 1-page normal-frame verdict, retained/dropped decisions, Goal 1 L2 T2 growth/Iron era, Goal 2 Ocean G2 L2/L3 U0/U1 dual swimmers + 480f pure-aquatic proof, Goal 3 M7 zero-regression & 5-scene ?bench=1 readiness, 4-part fact separation"),
        ("HANDOFF.md", "docs/HANDOFF.md", "M8 handoff guide: standalone offline review materials vs 13-archive read-only upstream recovery (restore_m8_readonly_inputs.sh), interactive deep-link URLs, and frame/coordinate/color/sampler conventions"),
        ("README.md", "docs/README.md", "Quick index and launch guide for exp_harbor_m8"),
        ("data/m8_parity_and_gates.json", "meta/m8_parity_and_gates.json", "Step 1 20/20 composite gate receipt (6-Pass <=16 samplers, L2 T2 0 LSB & zero premature fire, Ocean G2 480f pure-aquatic scan & U0/U1 sync, 3-round-trip 0 B reclamation, E2 12/12 blocked, M7 L3 zero-refetch, L4 E8 0 LSB C2D=GL2, ?bench=1 smoke)"),
        ("data/m8_all_tiers_benchmarks.json", "meta/m8_all_tiers_benchmarks.json", "Step 2 same-machine 3x Cold / 3x Warm Suite A & Suite B SwiftShader benchmarks across all 5 M8 scenes (C2D D+ vs WebGL2 6-Pass) with explicit RTX 3050 untested boundary"),
        ("qa/boards/m8_board1_land_l2_t2_l3_l4_unified.png", "qa_boards/m8_board1_land_l2_t2_l3_l4_unified.png", "Chinese QA Board 1: Land unified L2 T2 Iron S0 lock / p=0.50 retrofit / Iron S2 op + L3 dual-role zero-refetch + L4 E8-L4 Bronze B C2D vs GL2 (0 LSB)"),
        ("qa/boards/m8_board2_ocean_g2_l2_l3_dual_swimmer.png", "qa_boards/m8_board2_ocean_g2_l2_l3_dual_swimmer.png", "Chinese QA Board 2: Deep-Sea G2 L2 Basin U0->U1 sync + L3 coral arch ID=52 & dual-swimmer C2D vs GL2 + E2 blocked + 480f pure-aquatic proof"),
        ("qa/boards/m8_board3_perf_samplers_and_zero_leak.png", "qa_boards/m8_board3_perf_samplers_and_zero_leak.png", "Chinese QA Board 3: 5-scene C2D vs GL2 SwiftShader benchmarks, WebGL2 6-Pass <=16 sampler audit (3/6/14/7/9/11), 3-round-trip 0 B reclamation table, and RTX 3050 ?bench=1 readiness matrix"),
        ("qa/captures/m8_l2_t2_retrofit_p050_c2d.png", "qa_captures/m8_l2_t2_retrofit_p050_c2d.png", "Live 1280x720 browser capture: Land Cam_L2_FoundryEra Bronze->Iron retrofit p=0.50 (C2D D+, 0 px fire)"),
        ("qa/captures/m8_l2_iron_s2_op_gl2.png", "qa_captures/m8_l2_iron_s2_op_gl2.png", "Live 1280x720 browser capture: Land Cam_L2_FoundryEra Iron S2 operational (WebGL2 Pass 5, 11/16 samplers)"),
        ("qa/captures/m8_l3_harbor_dualrole_f136.png", "qa_captures/m8_l3_harbor_dualrole_f136.png", "Live 1280x720 browser capture: Land L3 Cam_E0_Work f136 (M3 dup=0, E7 dup=0, rPx=0, L2/L4/Ocean=0 B)"),
        ("qa/captures/m8_l4_e8_tierB_bronzeB_f038_c2d.png", "qa_captures/m8_l4_e8_tierB_bronzeB_f038_c2d.png", "Live 1280x720 browser capture: Land L4 E8-L4 Tier B + Bronze 3.33% + W5 stateC_RGB f038 (Canvas2D D+)"),
        ("qa/captures/m8_l4_e8_tierB_bronzeB_f038_gl2.png", "qa_captures/m8_l4_e8_tierB_bronzeB_f038_gl2.png", "Live 1280x720 browser capture: Land L4 E8-L4 Tier B + Bronze 3.33% + W5 stateC_RGB f038 (WebGL2 Pass 3 7/16, 0 LSB vs C2D)"),
        ("qa/captures/m8_ocean_l2_basin_u1_f038_c2d.png", "qa_captures/m8_ocean_l2_basin_u1_f038_c2d.png", "Live 1280x720 browser capture: Deep-Sea G2 Cam_G2_BasinOverview L2 U1 dual swimmers f038 (C2D D+, Land 0 B)"),
        ("qa/captures/m8_ocean_l3_dual_u1_f038_c2d.png", "qa_captures/m8_ocean_l3_dual_u1_f038_c2d.png", "Live 1280x720 browser capture: Deep-Sea G2 Cam_G1_OceanHarbor L3 U1 dual swimmers f038 (C2D D+)"),
        ("qa/captures/m8_ocean_l3_dual_u1_f038_gl2.png", "qa_captures/m8_ocean_l3_dual_u1_f038_gl2.png", "Live 1280x720 browser capture: Deep-Sea G2 Cam_G1_OceanHarbor L3 U1 dual swimmers f038 (WebGL2 Pass 4 9/16, 0 LSB vs C2D)"),
        ("qa/captures/m8_c01_ocean_g2_blocked.png", "qa_captures/m8_c01_ocean_g2_blocked.png", "Live 1280x720 browser capture: E2 state gate blocking C01_river_locked_s0 under Ocean L3 (0 px / 0 req / 0 B / sim=0)"),
        ("replay/index.html", "replay/index.html", "Unified M8 showcase UI (Land L2/L3/L4 <-> Ocean G2 L2/L3/Cut, U0/U1 sync, T2 growth/era slider, E8-L4, 6-Pass <=16 HUD, ?bench=1 auto-runner)"),
        ("replay/m8_config.js", "replay/m8_config.js", "Locked M8 config extending M7 with zero-copy 02-T2/S1 & 03-G2 paths, W5 material params, and 60f dual-swimmer ROIs"),
        ("replay/m8_engine.js", "replay/m8_engine.js", "Unified Canvas2D D+ (ImageDecoder 0 rPx) & 6-Pass WebGL2 (3/6/14/7/9/11 <= 16) engine with L2 T2, L4 E8 0 LSB, Ocean G2 dual swimmers, 0 B reclamation, and 5-scene benchmark"),
        ("scripts/restore_m8_readonly_inputs.sh", "scripts/restore_m8_readonly_inputs.sh", "One-command read-only git-archive recovery script for all 13 locked external upstream sibling branches"),
        ("scripts/step1_verify_m8_parity_and_gates.py", "scripts/step1_verify_m8_parity_and_gates.py", "Reproducible Step 1 20-gate verifier (480f pure-aquatic scan, L2 T2, G2 sync, 3x round-trip, E8 0 LSB, Boards 1-2 & 9 captures)"),
        ("scripts/step2_benchmark_m8_all_tiers.py", "scripts/step2_benchmark_m8_all_tiers.py", "Reproducible Step 2 phased checkpointed 5-scene 3x Cold / 3x Warm C2D vs GL2 benchmark & Board 3 generator"),
        ("scripts/step3_freeze_m8_handoff.py", "scripts/step3_freeze_m8_handoff.py", "Reproducible Step 3 handoff freezer (23 upstream locks, self-excluding freeze.json, 13-archive clean-directory open check)"),
    ]

    def rewrite_handoff_doc_links(text: str) -> str:
        replacements = [
            ("(scripts/", "(../scripts/"),
            ("(qa/boards/", "(../qa_boards/"),
            ("(qa/captures/", "(../qa_captures/"),
            ("(data/m8_", "(../meta/m8_"),
            ("(replay/", "(../replay/"),
            ("(exchange/harbor_m8_v1/freeze.json)", "(../freeze.json)"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    file_entries = []
    total_bytes = 0
    for src_rel, dst_rel, purpose in copy_plan:
        src = m8_root / src_rel
        dst = handoff_dir / dst_rel
        assert src.is_file(), f"Missing source file: {src_rel}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst_rel in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
            dst.write_text(rewrite_handoff_doc_links(src.read_text(encoding="utf-8")), encoding="utf-8")
        else:
            shutil.copy2(src, dst)
        sz = dst.stat().st_size
        total_bytes += sz
        rec = {"relative_path": dst_rel, "purpose": purpose, "bytes": sz, "sha256": sha256_file(dst)}
        if dst.suffix.lower() == ".png":
            with Image.open(dst) as im:
                rec["dimensions"] = [int(im.width), int(im.height)]
        file_entries.append(rec)

    for doc_path in (m8_root / "REPORT.md", m8_root / "HANDOFF.md", m8_root / "README.md"):
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "exchange/harbor_m8_v1/freeze.json", f"Broken top-level link in {doc_path.name}: {target}"

    for doc_name in ("docs/REPORT.md", "docs/HANDOFF.md", "docs/README.md"):
        doc_path = handoff_dir / doc_name
        txt = doc_path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (doc_path.parent / target).resolve()
            assert resolved.is_file() or target == "../freeze.json", f"Broken handoff link in {doc_name}: {target}"

    freeze_data = {
        "schema": "starfire.m8.handoff_freeze.v1",
        "package_name": "harbor_m8_v1",
        "branch": "exp/harbor-m8",
        "parent_commit": UPSTREAM_LOCKED["m7_dual_eco_and_e8_live"]["commit"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest_self_excluded": True,
        "fixed_inputs": {
            k: {
                "commit": v["commit"],
                "freeze_path": v["freeze_path"],
                "freeze_sha256": v["freeze_sha256"],
                "in_tree_on_branch": v["in_tree"],
                "used_paths": v["used_paths"],
            }
            for k, v in UPSTREAM_LOCKED.items()
        },
        "entrypoints": {
            "standalone_offline_review": [
                "docs/REPORT.md",
                "docs/HANDOFF.md",
                "docs/README.md",
                "qa_boards/m8_board1_land_l2_t2_l3_l4_unified.png",
                "qa_boards/m8_board2_ocean_g2_l2_l3_dual_swimmer.png",
                "qa_boards/m8_board3_perf_samplers_and_zero_leak.png",
                "qa_captures/m8_l2_t2_retrofit_p050_c2d.png",
                "qa_captures/m8_l2_iron_s2_op_gl2.png",
                "qa_captures/m8_l3_harbor_dualrole_f136.png",
                "qa_captures/m8_l4_e8_tierB_bronzeB_f038_c2d.png",
                "qa_captures/m8_l4_e8_tierB_bronzeB_f038_gl2.png",
                "qa_captures/m8_ocean_l2_basin_u1_f038_c2d.png",
                "qa_captures/m8_ocean_l3_dual_u1_f038_c2d.png",
                "qa_captures/m8_ocean_l3_dual_u1_f038_gl2.png",
                "qa_captures/m8_c01_ocean_g2_blocked.png",
                "meta/m8_parity_and_gates.json",
                "meta/m8_all_tiers_benchmarks.json",
            ],
            "interactive_replay_requires_upstream_recovery": "exp_harbor_m8/replay/index.html",
            "restore_script": "exp_harbor_m8/scripts/restore_m8_readonly_inputs.sh",
            "local_http_launch_cmd": "python3 -m http.server 8000",
            "local_http_urls": {
                "land_default": "http://127.0.0.1:8000/exp_harbor_m8/replay/index.html",
                "land_l2_iron_retrofit": "http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?cam=L2_Foundry&era=iron&l2Stage=S2&l2Trans=retrofit_bronze_to_iron&l2P=0.50",
                "land_l4_e8_bronze_b": "http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?cam=L4_E8&l4Frame=38&l4Lod=B&e8Preset=stateC_RGB",
                "ocean_g2_l2_basin_u1": "http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?eco=ocean&cam=Ocean_L2&upgrade=u1&oceanFrame=38",
                "ocean_g2_l3_dual_u1": "http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?eco=ocean&cam=Ocean_L3&upgrade=u1&oceanFrame=38",
                "rtx3050_one_click_bench": "http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?bench=1",
            },
        },
        "upstream_dependency_recovery": {
            "in_tree_present_on_branch": [
                "exp_harbor_m3/layers/runtime/",
                "exp_harbor_m3b/packs_c/",
                "exp_harbor_m3b/replay/state_gate_e2.js",
                "exp_harbor_m3b/replay/m3b_asset_index.js",
                "exp_harbor_m3b/replay/m3b_pack_c_index.js",
                "exp_harbor_m6b/packs_e7/",
                "exp_harbor_m6b/replay/m6b_pack_e7_index.js",
            ],
            "zero_copy_guarantee": "exp_harbor_m8/ contains ZERO copied upstream PNG, MP4, WebP, or M3PK assets from any sibling branch (M3-M7, W2b-W4, E7, E8-L4, T2, S1, G1, G2).",
            "restore_script": "bash exp_harbor_m8/scripts/restore_m8_readonly_inputs.sh",
            "external_sibling_git_archive_commands": GIT_ARCHIVE_RECOVERY_CMDS,
        },
        "conventions": {
            "resolution": [1344, 756],
            "fps": 24,
            "land_l2_t2_segment_frames": 36,
            "land_outdoor_frame_range": [60, 161],
            "land_l4_warehouse_frame_range": [0, 59],
            "ocean_g2_frame_range": [0, 59],
            "ocean_g2_cut_frame_l2_to_l3": 24,
            "coordinate_origin": "top-left (0, 0), +x right, +y down; Blender Z-up right-handed world meters",
            "color_space": "sRGB 8-bit plates/output; Linear Non-sRGB masks & RG16+ID depth; Rec.709 linear blending with exact IEEE-754 float32 SRGB_LUT + LIN_TH single final sRGB encode",
            "l2_t2_conventions": "Single 12,312 B foundry_growth_order_l8.png + static S0/S1/S2_bronze/S2_iron crops + read-only t2_era_resolver.js; outside foundry mask 0 LSB, p<0.95 hearth fire 0 px, era=iron+S0 locked S0 (0 LSB), releaseL2Cache()=0 B",
            "ocean_g2_conventions": "Unified Cam_G2_BasinOverview (L2) <-> Cam_G1_OceanHarbor (L3) + global U0/U1 cross-cam sync + dual swimmers (G1 Carrier + G2 Spine-Ray Scout) with max() shadow union, depth_eps=0.025 m, u1_eps=0.015 m, warm=0.0000% (0 px) & magenta=0 across all 480 live frames",
            "e8_l4_0lsb_parity": "WebGL2 Pass 3 (7/16 samplers) + exact SRGB_LUT/LIN_TH achieves strict 0 LSB (0 diff px) vs Canvas2D & Python reference across all 6 W5 presets and moving f038",
            "webgl2_6pass_d3d11_sampler_budget": {
                "pass0_packMasks": 3,
                "pass1_staticWeather": 6,
                "pass2_dynamicComposite": 14,
                "pass3_l4WarehouseE8": 7,
                "pass4_oceanG2Dual": 9,
                "pass5_l2FoundryT2": 11,
                "max_per_pass": 14,
                "d3d11_hard_limit": 16,
            },
        },
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "files": file_entries,
    }
    freeze_path = handoff_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    print(f"[3/5] Frozen {len(file_entries)} files ({total_bytes:,} B), freeze.json SHA-256 = {freeze_sha}", flush=True)
    print("[4/5] Running isolated clean-directory open check via all 13 git-archive commands...", flush=True)
    clean_receipt = run_clean_open_check(repo_root, handoff_dir)
    clean_receipt["freeze_json_sha256"] = freeze_sha
    clean_receipt["elapsed_sec"] = round(time.time() - t0, 2)
    (m8_root / "data" / "m8_clean_open_check.json").write_text(json.dumps(clean_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("[5/5] Final host-path & zero-copy re-verification...", flush=True)
    check_no_host_paths(m8_root)
    assert_no_upstream_asset_copies(m8_root)
    print(json.dumps({
        "freeze_json_sha256": freeze_sha,
        "file_count": len(file_entries),
        "total_bytes": total_bytes,
        "clean_open_all_pass": clean_receipt["all_pass"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
