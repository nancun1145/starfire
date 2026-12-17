#!/usr/bin/env bash
# Starfire M8 (01-M8-UnifiedLiveShowcase) — Read-Only Upstream Input Restore Script
# Run from the repository root (/path/to/starfire) BEFORE opening exp_harbor_m8/replay/index.html
# or running M8 automated verification scripts.
# Zero-copy discipline: NEVER commits upstream binary assets into exp_harbor_m8/.
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

echo "[M8 Restore] Restoring 13 locked read-only upstream branches via git archive..."

# 1. M4 Shelter static (63673a19)
git archive 63673a19e58f0bb990455313e4ea4c377ebdd79e \
  exp_harbor_m4/exchange/shelter_m4_v1/static | tar -x

# 2. M4b Shelter runtime (3ccf586e)
git archive 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 \
  exp_harbor_m4b/layers/runtime_m4b | tar -x

# 3. W2b E0 Work wetness masks (e01107a2)
git archive e01107a2e837e45ab7fda5f01d2112c04e83ba93 \
  exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png \
  exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png | tar -x

# 4. W3 M1 Lookback wetness masks (e4194d08)
git archive e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 \
  exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png \
  exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png | tar -x

# 5. W3b Shelter & synced M1 wetness masks (48b0f931)
git archive 48b0f931953168ef03fc63da9ef0de5f9c8429be \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png \
  exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png | tar -x

# 6. W4 Bridge facade multi-timescale masks (706a028b)
git archive 706a028b41ff6991d1166d82213c5515560467dc \
  exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png \
  exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png \
  exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png \
  exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png \
  exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png | tar -x

# 7. M6-L4 Warehouse static + Tier A runtime (2374210f)
git archive 2374210fcade5dad5410082b6f59022c2d0733ec \
  exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static \
  exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime | tar -x

# 8. E7 Role 2 carpenter layers (e001a45e)
git archive e001a45e5ab84d235bfbec0609a9aa67d7845ce9 \
  exp_harbor_e7/layers/role2_work \
  exp_harbor_e7/layers/role2_lookback | tar -x

# 9. E8-L4 Close-Up Metal B + Tier B LOD (93e46b83)
git archive 93e46b83be77733909c9702eac8a7205d739f52c \
  exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png \
  exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png \
  exp_l4_closeup_metal_b/layers/tierB_runtime | tar -x

# 10. G1 Deep-Sea Ocean Harbor static + L3 Carrier 60f runtime (b570cfcb)
git archive b570cfcb24ae26cf4e65ca1cb717630f5206beb6 \
  exp_ocean_g1/static/g1_ocean_plate.png \
  exp_ocean_g1/static/g1_static_rg16_id.png \
  exp_ocean_g1/layers/g1_runtime | tar -x

# 11. NEW M8 — 02-T2 Construction Growth & Bronze->Iron Era Local Slice (0dd3279b)
git archive 0dd3279bb630c920b25e78b6608631254b87aedb \
  exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_growth_order_l8.png \
  exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_crop.png \
  exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_thermal_l8.png \
  exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_weathering_rgba.png \
  exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_picking_id.png \
  exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_resolver.js \
  exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_state.json \
  exp_era_t2_growth/exchange/era_t2_growth_v1/t2_samples_curated.json | tar -x

# 12. NEW M8 — S1 Base L2 Capital Plate & Foundry/Summit Crops + Bronze W5 Leftbank (2956858e)
git archive 2956858e84e654143df093613df5bf7ad81abd9c \
  exp_visual_states_s1/shots/s1_base_plate.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s0_bare_crop.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_construction_crop.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_complete_crop.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_picking_id.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_picking_id.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_water_bounce_l8.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s0_crop.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s1_crop.png \
  exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s2_crop.png \
  exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_B0_rgba.png \
  exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_thermal_l8.png | tar -x

# 13. NEW M8 — 03-G2 Deep-Sea L2 Basin + U0/U1 Sync + Role 2 Spine-Ray Scout 60f (55e2dfcd)
git archive 55e2dfcd43cbc88f28df5c1f85a57cfd2fd0ac8f \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u0.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u1.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_static_rg16_id.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_seabed_receiver_mask.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_beacon_rgba.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_rg16_id.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_beacon_rgba.png \
  exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_rg16_id.png \
  exp_ocean_g2/exchange/ocean_g2_v1/data/g2_runtime_manifest.json \
  exp_ocean_g2/exchange/ocean_g2_v1/data/cameras_g2_ocean.json \
  exp_ocean_g2/layers/g2_runtime | tar -x

echo "[M8 Restore] Done! Start HTTP server at repo root: python3 -m http.server 8000"
echo "             Then open: http://127.0.0.1:8000/exp_harbor_m8/replay/index.html"
