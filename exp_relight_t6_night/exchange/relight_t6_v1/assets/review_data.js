window.T6_REVIEW_DATA = {
  "schema": "starfire_t6_review_data_v1",
  "generated_utc": "2026-12-17T03:54:25Z",
  "l3": {
    "schema": "starfire_t6_l3_harbor_audit_v1",
    "scene": "Cam_E0_Work (L3 Bronze Harbor, 1344x756)",
    "upstream_commits": {
      "harbor_plate": "a042c28a0f746ebb1b6ecced053f133c31269795",
      "harbor_e3_dynamic": "9901620953a02327b86d47400652cd495a568bad",
      "weathering_w2b_w4": "706a028b41ff6991d1166d82213c5515560467dc"
    },
    "lamps_3d": [
      {
        "id": "L1_quay_post_lantern",
        "label": "码头立柱铁艺挂灯 (2500K)",
        "world_xyz": [
          -7.494,
          106.623,
          3.571
        ],
        "color_lin": [
          1.0,
          0.5,
          0.14
        ],
        "kelvin": 2500,
        "radius_m": 10.5,
        "energy": 21.0,
        "core_r_px": 3.4,
        "halo_r_px": 14.5,
        "ship_only": false,
        "screen_uv": [
          1174.0,
          333.0
        ]
      },
      {
        "id": "L2_jetty_p0_oil_lamp",
        "label": "栈桥外端近桩油灯 (2450K)",
        "world_xyz": [
          -15.8,
          112.63,
          2.28
        ],
        "color_lin": [
          1.0,
          0.46,
          0.12
        ],
        "kelvin": 2450,
        "radius_m": 9.2,
        "energy": 15.5,
        "core_r_px": 2.9,
        "halo_r_px": 12.5,
        "ship_only": false,
        "screen_uv": [
          615.5,
          361.0
        ]
      },
      {
        "id": "L3_shed_amphora_lantern",
        "label": "岸边货棚内悬灯 (2550K)",
        "world_xyz": [
          -3.559,
          107.888,
          2.442
        ],
        "color_lin": [
          1.0,
          0.52,
          0.16
        ],
        "kelvin": 2550,
        "radius_m": 8.0,
        "energy": 11.5,
        "core_r_px": 2.6,
        "halo_r_px": 11.0,
        "ship_only": false,
        "screen_uv": [
          1272.0,
          344.0
        ]
      },
      {
        "id": "L4_ship_mast_lantern",
        "label": "货船桅杆提灯 (2400K)",
        "world_xyz": [
          -17.596,
          113.916,
          2.874
        ],
        "color_lin": [
          1.0,
          0.44,
          0.11
        ],
        "kelvin": 2400,
        "radius_m": 8.5,
        "energy": 12.5,
        "core_r_px": 2.8,
        "halo_r_px": 12.0,
        "ship_only": true,
        "screen_uv": [
          507.0,
          325.0
        ]
      }
    ],
    "r1_controlled_plate_audit": {
      "phase_drift_dx_dy_px": [
        0,
        0
      ],
      "sobel_edge_ncc_vs_day": 0.9599,
      "generation_calls": 2,
      "rework_count": 1,
      "v1_wait_s": 15.0,
      "v2_wait_s": 13.0,
      "runtime_png_bytes": 1178484,
      "runtime_webp_q88_bytes": 73524
    },
    "shadow_contrast_rois": {
      "offscreen_quay_sunlit_xywh": [
        1010,
        560,
        110,
        70
      ],
      "offscreen_quay_shadowed_xywh": [
        1220,
        640,
        110,
        100
      ],
      "proxy_water_shadow_px": 19172,
      "proxy_water_sunlit_px": 62311
    },
    "routes_metrics": {
      "Day": {
        "mean_luma": 99.5,
        "p05_luma": 48.12,
        "p95_luma": 163.54,
        "crushed_black_lt8_pct": 0.0,
        "old_shadow_grad_ratio_unlit_raw": 1.0,
        "old_shadow_grad_ratio_unlit_exposure_norm": 1.0,
        "brushstroke_energy_retention_norm": 1.0,
        "offscreen_quay_shadow_contrast_lit": 1.949,
        "proxy_water_shadow_contrast_lit": 1.363,
        "lampless_base_old_shadow_grad_norm": 1.0,
        "offscreen_quay_shadow_contrast_base": 1.949,
        "proxy_water_shadow_contrast_base": 1.363
      },
      "R0_naive_grade": {
        "mean_luma": 46.61,
        "p05_luma": 28.97,
        "p95_luma": 71.34,
        "crushed_black_lt8_pct": 0.0,
        "old_shadow_grad_ratio_unlit_raw": 0.3218,
        "old_shadow_grad_ratio_unlit_exposure_norm": 0.6177,
        "brushstroke_energy_retention_norm": 0.768,
        "offscreen_quay_shadow_contrast_lit": 1.733,
        "proxy_water_shadow_contrast_lit": 1.196,
        "lampless_base_old_shadow_grad_norm": 0.7174,
        "offscreen_quay_shadow_contrast_base": 1.733,
        "proxy_water_shadow_contrast_base": 1.196
      },
      "R1_dualplate_lamps": {
        "mean_luma": 49.81,
        "p05_luma": 30.47,
        "p95_luma": 87.92,
        "crushed_black_lt8_pct": 0.0,
        "old_shadow_grad_ratio_unlit_raw": 0.4447,
        "old_shadow_grad_ratio_unlit_exposure_norm": 0.7694,
        "brushstroke_energy_retention_norm": 1.0064,
        "offscreen_quay_shadow_contrast_lit": 1.708,
        "proxy_water_shadow_contrast_lit": 1.271,
        "lampless_base_old_shadow_grad_norm": 0.919,
        "offscreen_quay_shadow_contrast_base": 1.574,
        "proxy_water_shadow_contrast_base": 1.143
      },
      "R2_linear_relight": {
        "mean_luma": 47.27,
        "p05_luma": 27.68,
        "p95_luma": 96.73,
        "crushed_black_lt8_pct": 0.0,
        "old_shadow_grad_ratio_unlit_raw": 0.3219,
        "old_shadow_grad_ratio_unlit_exposure_norm": 0.6384,
        "brushstroke_energy_retention_norm": 0.798,
        "offscreen_quay_shadow_contrast_lit": 1.995,
        "proxy_water_shadow_contrast_lit": 1.285,
        "lampless_base_old_shadow_grad_norm": 0.6991,
        "offscreen_quay_shadow_contrast_base": 1.676,
        "proxy_water_shadow_contrast_base": 1.112
      },
      "R2plus_2p5d_bounce": {
        "mean_luma": 50.68,
        "p05_luma": 30.61,
        "p95_luma": 92.68,
        "crushed_black_lt8_pct": 0.0,
        "old_shadow_grad_ratio_unlit_raw": 0.4334,
        "old_shadow_grad_ratio_unlit_exposure_norm": 0.7325,
        "brushstroke_energy_retention_norm": 0.9754,
        "offscreen_quay_shadow_contrast_lit": 1.744,
        "proxy_water_shadow_contrast_lit": 1.246,
        "lampless_base_old_shadow_grad_norm": 0.919,
        "offscreen_quay_shadow_contrast_base": 1.574,
        "proxy_water_shadow_contrast_base": 1.143
      }
    },
    "r2plus_t5_probe_720p": {
      "mean_dl_full_frame": 0.868,
      "p95_dl_full_frame": 5.987,
      "max_dl_full_frame": 38.767,
      "affected_px_gt_2lsb_pct": 12.21
    },
    "fault_gates": {
      "F1_sRGB_Divide_Corrupt": {
        "mean_abs_err_vs_linear_R2": 7.38,
        "p95_maxch_err_vs_linear_R2": 23.0,
        "shadow_zone_chroma_shift": -9.11,
        "old_shadow_grad_norm_F1": 1.0674,
        "offscreen_quay_shadow_contrast_F1": 2.336,
        "proxy_water_shadow_contrast_F1": 2.0,
        "gate_verdict": "FAIL_CAUGHT (F1_SRGB_DIVIDE_CORRUPT)"
      },
      "F2_NoOcclusion_LampBleed": {
        "all_static_occluded_audit_px": 6472,
        "healthy_R1_occluded_bleed_px": 0,
        "fault_F2_bleed_px_ge_4lsb": 78432,
        "fault_F2_max_lsb": 200,
        "occluded_shadow_footprint_px": 138181,
        "gate_verdict": "FAIL_CAUGHT (F2_NO_OCCLUSION_LAMP_BLEED)"
      }
    },
    "dynamic_keyframes_night": {
      "f072": {
        "worker_px": 1470,
        "worker_mean_rgb": [
          85.2,
          61.4,
          44.8
        ],
        "worker_warmth_R_minus_B": 40.43,
        "lamp_side_luma": 64.7,
        "back_side_luma": 65.8
      },
      "f120": {
        "worker_px": 1391,
        "worker_mean_rgb": [
          119.2,
          88.3,
          56.0
        ],
        "worker_warmth_R_minus_B": 63.19,
        "lamp_side_luma": 84.6,
        "back_side_luma": 101.7
      },
      "f136": {
        "worker_px": 1289,
        "worker_mean_rgb": [
          119.4,
          87.9,
          56.4
        ],
        "worker_warmth_R_minus_B": 63.08,
        "lamp_side_luma": 95.1,
        "back_side_luma": 89.4
      }
    },
    "weathering_night_boundary_check": {
      "masks": [
        "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png (roi=[0,0,1344,329])",
        "exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png (roi=[760,404,584,352])"
      ],
      "w4_bridge_inside_changed_px": 165534,
      "w2b_quay_inside_changed_px": 134835,
      "outside_leak_px": 0,
      "verdict": "PASS"
    },
    "pure_cast_shadow_ring_px": 61926,
    "unlit_cast_shadow_ring_px": 56061,
    "elapsed_ms": 43428.25
  },
  "l4": {
    "schema": "starfire_t6_l4_warehouse_audit_v1",
    "scene": "Cam_L4_Warehouse (L4 Bronze Warehouse Interior, 1344x756, 3.327% Cast Bronze)",
    "upstream_commits": {
      "l4_static_m6": "2374210fcade5dad5410082b6f59022c2d0733ec",
      "l4_bronze_metal_b": "93e46b83be77733909c9702eac8a7205d739f52c"
    },
    "lamps_3d": [
      {
        "id": "L4_L1_wall_sconce",
        "label": "右壁青铜壁灯 (2450K · 照亮三足鼎与右石墙)",
        "world_xyz": [
          -1.8062,
          93.1811,
          3.4729
        ],
        "color_lin": [
          1.0,
          0.48,
          0.13
        ],
        "kelvin": 2450,
        "radius_m": 6.2,
        "energy": 4.4,
        "flame_rx": 3.8,
        "flame_ry": 6.5,
        "halo_r": 24.0,
        "screen_uv": [
          1177.0,
          276.0
        ]
      },
      {
        "id": "L4_L2_workbench_lamp",
        "label": "左工作台油灯 (2550K · 照亮青铜双耳瓶/砝码与搬运工)",
        "world_xyz": [
          -4.8849,
          95.3857,
          2.355
        ],
        "color_lin": [
          1.0,
          0.54,
          0.17
        ],
        "kelvin": 2550,
        "radius_m": 5.4,
        "energy": 3.3,
        "flame_rx": 3.0,
        "flame_ry": 5.2,
        "halo_r": 18.0,
        "screen_uv": [
          345.0,
          515.0
        ]
      }
    ],
    "r1_controlled_plate_audit": {
      "phase_drift_dx_dy_px": [
        0,
        0
      ],
      "sobel_edge_ncc_vs_day": 0.9222,
      "generation_calls": 2,
      "rework_count": 1,
      "v1_wait_s": 17.0,
      "v2_wait_s": 33.0,
      "runtime_png_bytes": 1105481,
      "runtime_webp_q88_bytes": 77642
    },
    "routes_metrics": {
      "Day": {
        "mean_luma": 95.8,
        "p05_luma": 30.81,
        "p95_luma": 202.77,
        "crushed_black_lt8_pct": 0.004,
        "floor_sunbeam_contrast_ratio": 1.534,
        "sunbeam_edge_grad_ratio_raw": 1.0,
        "sunbeam_edge_grad_ratio_exposure_norm": 1.0,
        "brushstroke_energy_retention_norm": 1.0,
        "lampless_base_floor_sunbeam_contrast": 1.534
      },
      "R0_naive_grade": {
        "mean_luma": 47.66,
        "p05_luma": 24.08,
        "p95_luma": 94.07,
        "crushed_black_lt8_pct": 0.0,
        "floor_sunbeam_contrast_ratio": 1.48,
        "sunbeam_edge_grad_ratio_raw": 0.4534,
        "sunbeam_edge_grad_ratio_exposure_norm": 0.974,
        "brushstroke_energy_retention_norm": 0.7452,
        "lampless_base_floor_sunbeam_contrast": 1.48
      },
      "R1_dualplate_lamps": {
        "mean_luma": 51.24,
        "p05_luma": 23.73,
        "p95_luma": 101.65,
        "crushed_black_lt8_pct": 0.0,
        "floor_sunbeam_contrast_ratio": 1.315,
        "sunbeam_edge_grad_ratio_raw": 0.5748,
        "sunbeam_edge_grad_ratio_exposure_norm": 1.3743,
        "brushstroke_energy_retention_norm": 0.7403,
        "lampless_base_floor_sunbeam_contrast": 1.31
      },
      "R2_linear_relight": {
        "mean_luma": 62.3,
        "p05_luma": 25.73,
        "p95_luma": 156.69,
        "crushed_black_lt8_pct": 0.0,
        "floor_sunbeam_contrast_ratio": 0.994,
        "sunbeam_edge_grad_ratio_raw": 0.2938,
        "sunbeam_edge_grad_ratio_exposure_norm": 0.8677,
        "brushstroke_energy_retention_norm": 0.7405,
        "lampless_base_floor_sunbeam_contrast": 0.988
      },
      "R2plus_2p5d_bounce": {
        "mean_luma": 54.86,
        "p05_luma": 26.73,
        "p95_luma": 109.25,
        "crushed_black_lt8_pct": 0.0,
        "floor_sunbeam_contrast_ratio": 1.301,
        "sunbeam_edge_grad_ratio_raw": 0.5697,
        "sunbeam_edge_grad_ratio_exposure_norm": 1.3543,
        "brushstroke_energy_retention_norm": 0.6307,
        "lampless_base_floor_sunbeam_contrast": 1.31
      }
    },
    "bronze_B_metallic_ownership_audit": {
      "bronze_B_gt0_px": 33802,
      "bronze_screen_pct": 3.327,
      "non_metal_px": 982262,
      "non_metal_metallic_spec_leak_px": 0,
      "non_metal_metallic_spec_leak_max_lsb": 0,
      "paired_clean_ref_patina_p75_mean_spec_luma": 16.77,
      "oxidized_patina_p75_mean_spec_luma": 10.08,
      "patina_specular_suppression_pct": 77.55,
      "patina_srgb_spec_luma_suppression_pct": 39.87,
      "bronze_spec_p95_luma": 55.42,
      "bronze_spec_max_luma": 245.04,
      "verdict": "PASS (0 LSB NON-METAL LEAK & PATINA ROUGHNESS SUPPRESSED)"
    },
    "r2plus_t5_probe_720p": {
      "mean_dl_full_frame": 3.616,
      "p95_dl_full_frame": 11.408,
      "max_dl_full_frame": 36.501,
      "affected_px_gt_2lsb_pct": 57.75
    },
    "fault_gates": {
      "F1_sRGB_Divide_Corrupt": {
        "mean_abs_err_vs_linear_R2": 15.81,
        "p95_maxch_err_vs_linear_R2": 56.0,
        "shadow_zone_chroma_shift": 2.17,
        "gate_verdict": "FAIL_CAUGHT (F1_SRGB_DIVIDE_CORRUPT)"
      },
      "F2_NoOcclusion_LampBleed": {
        "all_lamps_occluded_audit_px": 221851,
        "healthy_R1_occluded_bleed_px": 0,
        "fault_F2_bleed_px_ge_4lsb": 415247,
        "fault_F2_behind_id43_pillar_bleed_px": 350194,
        "fault_F2_max_lsb": 226,
        "occluded_shadow_footprint_px": 845930,
        "gate_verdict": "FAIL_CAUGHT (F2_NO_OCCLUSION_LAMP_BLEED)"
      }
    },
    "dynamic_actor_f038_night": {
      "frame": "f038",
      "actor_roi_xywh": [
        215,
        296,
        731,
        460
      ],
      "visible_actor_px": 43445,
      "id43_in_front_px": 0,
      "id43_pillar_clipping_px": 0,
      "warm_bench_side_mean_rgb": [
        34.5,
        32.5,
        30.3
      ],
      "warm_bench_side_R_minus_B": 4.24,
      "cool_back_side_mean_rgb": [
        48.0,
        46.0,
        46.3
      ],
      "cool_back_side_R_minus_B": 1.71
    },
    "floor_sunbeam_ring_px": 8934,
    "elapsed_ms": 44560.81
  },
  "video": {
    "schema": "starfire_t6_video_pyav_audit_v1",
    "path": "videos/t6_day_dusk_night_textfree_720p24.mp4",
    "bytes": 1426682,
    "text_free": true,
    "codec": "h264",
    "pix_fmt": "yuv420p",
    "width": 1280,
    "height": 720,
    "fps": 24.0,
    "decoded_frames": 96,
    "duration_s": 4.0,
    "scene1_l3_luma_day_dusk_night": [
      99.06,
      68.2,
      49.49
    ],
    "scene2_l4_luma_day_dusk_night": [
      91.23,
      64.43,
      49.02
    ],
    "night_flicker_mean_frame_diff_l3": 0.0815,
    "night_flicker_mean_frame_diff_l4": 0.3192,
    "pyav_version": "19.0.2",
    "pyav_verdict": "PASS",
    "elapsed_ms": 22376.07
  },
  "webgl2_budget": {
    "m7_m8_existing_samplers": 11,
    "webgl2_hard_ceiling_samplers": 16,
    "routes": [
      {
        "route": "R0 简单全局调色 (基线)",
        "extra_samplers": 0,
        "total_samplers_with_m7_m8": 11,
        "extra_l3_bytes": 0,
        "extra_l4_bytes": 0,
        "est_frag_alu_ops": "~8 MAD",
        "verdict": "弃用（旧太阳硬影残留，整体发灰）"
      },
      {
        "route": "R1 日暮双底图 + 3-4 盏解析局部灯 [推荐默认]",
        "extra_samplers": 1,
        "total_samplers_with_m7_m8": 12,
        "extra_l3_bytes": 73524,
        "extra_l4_bytes": 77642,
        "est_frag_alu_ops": "~68 MAD (3-4灯+1次Linear编码+青铜B金属高光)",
        "verdict": "采用（旧影彻底清零，笔触与金属高光最佳，总采样器 12<=16）"
      },
      {
        "route": "R2 受保护同域去光重光照 (Image/Shading)",
        "extra_samplers": 1,
        "total_samplers_with_m7_m8": 12,
        "extra_l3_bytes": 0,
        "extra_l4_bytes": 0,
        "est_frag_alu_ops": "~86 MAD (复用法线/sunvis去光+局部灯)",
        "verdict": "次选备胎（省夜底图字节，但画外投影与代理边留灰印）"
      },
      {
        "route": "R2+ 轻量 1/4 分辨率 2.5D 间接反弹 (可选近景开关)",
        "extra_samplers": 2,
        "total_samplers_with_m7_m8": 13,
        "extra_l3_bytes": 111524,
        "extra_l4_bytes": 115642,
        "est_frag_alu_ops": "~82 MAD (+1次1/4屏双线性采样)",
        "verdict": "仅 L4 室内近景可选；L3 开阔河港肉眼增量极微"
      },
      {
        "route": "T5 完整五级 Radiance Cascades (封存项)",
        "extra_samplers": 6,
        "total_samplers_with_m7_m8": 17,
        "extra_l3_bytes": 0,
        "extra_l4_bytes": 0,
        "est_frag_alu_ops": "~420+ MAD (5级级联+多Pass RT)",
        "verdict": "继续封存（超 16 采样器预算红线，3-4灯场景严重过设计）"
      }
    ]
  }
};
