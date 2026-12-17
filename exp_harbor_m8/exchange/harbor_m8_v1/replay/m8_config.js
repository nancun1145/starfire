/* Starfire M8 Unified Live Showcase Config (zero-copy mounted over M7 + 02-T2/S1 + 03-G2) */
window.__M8_CONFIG__ = {
  "schema": "starfire.harbor.m8.config.v1",
  "resolution": [
    1344,
    756
  ],
  "fps": 24,
  "worldFrameMin": 60,
  "worldFrameMax": 161,
  "frameCount": 102,
  "durationSec": 4.25,
  "landingFrame": 136,
  "depthStepM": 0.003,
  "zTolM": 0.008,
  "tieBreakM": 0.0001,
  "shelterFrameRange": [
    111,
    161
  ],
  "shelterRois": {
    "ship": [
      150,
      120,
      740,
      480
    ],
    "water": [
      150,
      380,
      760,
      290
    ],
    "dyn": [
      400,
      260,
      320,
      290
    ]
  },
  "upstreamPaths": {
    "m3RuntimeBase": "../../exp_harbor_m3/layers/runtime/",
    "m3bPackBase": "../../exp_harbor_m3b/packs_c/",
    "m4StaticBase": "../../exp_harbor_m4/exchange/shelter_m4_v1/static/",
    "m4bRuntimeBase": "../../exp_harbor_m4b/layers/runtime_m4b/",
    "w2bBase": "../../exp_weathering_w2b/exchange/weathering_w2b_v1/",
    "w3Base": "../../exp_weathering_w3/exchange/weathering_w3_v1/",
    "w3bBase": "../../exp_weathering_w3b/exchange/weathering_w3b_v1/",
    "w4Base": "../../exp_weathering_w4/exchange/weathering_w4_v1/",
    "e7Role2Base": "../../exp_harbor_e7/layers/",
    "e7PackBase": "../../exp_harbor_m6b/packs_e7/",
    "l4Base": "../../exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/",
    "e8L4Base": "../../exp_l4_closeup_metal_b/",
    "g1OceanBase": "../../exp_ocean_g1/",
    "t2EraBase": "../../exp_era_t2_growth/exchange/era_t2_growth_v1/",
    "s1Base": "../../exp_visual_states_s1/",
    "g2OceanBase": "../../exp_ocean_g2/"
  },
  "cuts": {
    "B_tail_work": {
      "id": "B_tail_work",
      "labelZh": "B_tail_work（M5 默认主剪辑 · 1 切）",
      "segments": [
        {
          "camera": "Cam_M1_Lookback",
          "start": 60,
          "end": 95
        },
        {
          "camera": "Cam_E0_Work",
          "start": 96,
          "end": 161
        }
      ],
      "usesShelter": false
    },
    "Cut_B2": {
      "id": "Cut_B2",
      "labelZh": "Cut B2（三镜修订对照 · f096/f144）",
      "segments": [
        {
          "camera": "Cam_M1_Lookback",
          "start": 60,
          "end": 95
        },
        {
          "camera": "Cam_E0_Work",
          "start": 96,
          "end": 143
        },
        {
          "camera": "Cam_M4_Shelter",
          "start": 144,
          "end": 161
        }
      ],
      "usesShelter": true
    },
    "Cut_A": {
      "id": "Cut_A",
      "labelZh": "Cut A（旧 M3 双镜截齐对照 · f116/f138）",
      "segments": [
        {
          "camera": "Cam_E0_Work",
          "start": 60,
          "end": 115
        },
        {
          "camera": "Cam_M1_Lookback",
          "start": 116,
          "end": 137
        },
        {
          "camera": "Cam_E0_Work",
          "start": 138,
          "end": 161
        }
      ],
      "usesShelter": false
    },
    "L3_to_L4": {
      "id": "L3_to_L4",
      "labelZh": "L3→L4 连续入仓（108f · 室外48f+仓内60f）",
      "isL4Sequence": true,
      "totalFrames": 108,
      "outdoorFrames": [
        114,
        161
      ],
      "indoorFrames": [
        0,
        59
      ],
      "segments": [
        {
          "camera": "Cam_E0_Work",
          "seqStart": 0,
          "seqEnd": 47,
          "frameStart": 114,
          "frameEnd": 161
        },
        {
          "camera": "Cam_L4_Warehouse",
          "seqStart": 48,
          "seqEnd": 107,
          "frameStart": 0,
          "frameEnd": 59
        }
      ],
      "usesShelter": false,
      "usesL4": true
    }
  },
  "weathering": {
    "materials": {
      "stone_quay": {
        "description": "Soft-front stone moisture parameters calibrated to match W2 C equal mean luminance change at S3 (28 min) within <= 0.01/255 while keeping sunlit stone crowns clean.",
        "capacity_base": 0.19,
        "capacity_retain_scale": 0.96,
        "front_width": 0.34,
        "evap_rate": 0.9422,
        "wet_darken_max": 0.72,
        "puddle_extra_darken": 0.17,
        "sat_boost": 0.28,
        "capillary_rim_darken": 0.02,
        "cool_sky_tint": [
          0.87,
          0.94,
          1.07
        ],
        "shadow_floor_guard": 0.6
      },
      "wood_jetty": {
        "description": "Soft-front timber moisture parameters calibrated to match W2 C equal mean luminance change at S3 (28 min) within <= 0.01/255 while keeping sunlit plank faces clean.",
        "capacity_base": 0.17,
        "capacity_retain_scale": 0.96,
        "front_width": 0.34,
        "evap_rate": 1.0463,
        "wet_darken_max": 0.68,
        "puddle_extra_darken": 0.18,
        "sat_boost": 0.32,
        "capillary_rim_darken": 0.015,
        "cool_sky_tint": [
          0.92,
          0.94,
          0.98
        ],
        "shadow_floor_guard": 0.56
      }
    },
    "presets": [
      {
        "id": "S0_off",
        "label_zh": "0 · 全关（干画基准）",
        "label_en": "0 · All Off (Dry Baseline)",
        "enabled": false,
        "rain_wetness": 0.0,
        "dry_time_min": 0.0,
        "long_term_grime": 0.0
      },
      {
        "id": "S1_dry",
        "label_zh": "1 · 干燥（雨前）",
        "label_en": "1 · Dry (Pre-Rain)",
        "enabled": true,
        "rain_wetness": 0.0,
        "dry_time_min": 0.0,
        "long_term_grime": 0.0
      },
      {
        "id": "S2_just_stopped",
        "label_zh": "2 · 刚停雨（0 min）",
        "label_en": "2 · Just Stopped (0 min)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 0.0,
        "long_term_grime": 0.0
      },
      {
        "id": "S3_partial_damp",
        "label_zh": "3 · 局部残湿（28 min · 主评测态）",
        "label_en": "3 · Partial Damp (28 min · Primary Eval)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 28.0,
        "long_term_grime": 0.0
      },
      {
        "id": "S4_dried",
        "label_zh": "4 · 干透（90 min）",
        "label_en": "4 · Fully Dried (90 min)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 90.0,
        "long_term_grime": 0.0
      }
    ],
    "cameras": {
      "Cam_E0_Work": {
        "stone_quay": {
          "baseKey": "w2bBase",
          "file": "stone_quay_D_mask_rgba.png",
          "roi": [
            760,
            404,
            584,
            352
          ],
          "mode": "rgba"
        },
        "wood_jetty": {
          "baseKey": "w2bBase",
          "file": "wood_jetty_D_mask_rgba.png",
          "roi": [
            596,
            350,
            472,
            128
          ],
          "mode": "rgba"
        }
      },
      "Cam_M1_Lookback": {
        "stone_quay": {
          "baseKey": "w3Base",
          "file": "m1_stone_quay_C_noG_mask_rgba.png",
          "syncedBaseKey": "w3bBase",
          "syncedFile": "m1_stone_quay_w3b_synced_rgba.png",
          "roi": [
            857,
            547,
            487,
            209
          ],
          "mode": "rgba"
        },
        "wood_jetty": {
          "baseKey": "w3Base",
          "file": "m1_wood_jetty_B_writable_l8.png",
          "roi": [
            744,
            578,
            263,
            61
          ],
          "mode": "l8_const",
          "constRgbU8": [
            103,
            210,
            210
          ]
        }
      },
      "Cam_M4_Shelter": {
        "stone_quay": {
          "baseKey": "w3bBase",
          "file": "m4_stone_quay_B_mask_rgba.png",
          "roi": [
            0,
            610,
            947,
            146
          ],
          "mode": "rgba"
        },
        "wood_jetty": {
          "baseKey": "w3bBase",
          "file": "m4_wood_jetty_B_noG_mask_rgba.png",
          "roi": [
            0,
            442,
            684,
            191
          ],
          "mode": "rgba"
        }
      }
    }
  },
  "e2Samples": [
    {
      "id": "C13_wonder_100pct_complete",
      "title": "奇观对照：100% 落成 (rank=1, pct=0 · 六区全 S2 正例)",
      "category": "engine_controlled",
      "priorityTag": "POSITIVE_ALL_S2",
      "group": "counterexample_wonder",
      "source": "importState() + 4×dispatch(invest_project: wonder_bronze, 25%)",
      "preconditions": "4 次 25% 投入达 100%，引擎将 rank 增至 1 并将 pct 归零",
      "dispatchLog": [
        {
          "action": "importState(controlled_preset)",
          "res": {
            "ok": true
          }
        },
        {
          "action": {
            "type": "invest_project",
            "projectId": "wonder_bronze",
            "pct": 25
          },
          "res": {
            "ok": true,
            "rank": 0,
            "pct": 25
          }
        },
        {
          "action": {
            "type": "invest_project",
            "projectId": "wonder_bronze",
            "pct": 25
          },
          "res": {
            "ok": true,
            "rank": 0,
            "pct": 50
          }
        },
        {
          "action": {
            "type": "invest_project",
            "projectId": "wonder_bronze",
            "pct": 25
          },
          "res": {
            "ok": true,
            "rank": 0,
            "pct": 75
          }
        },
        {
          "action": {
            "type": "invest_project",
            "projectId": "wonder_bronze",
            "pct": 25
          },
          "res": {
            "ok": true,
            "rank": 1,
            "pct": 0
          }
        }
      ],
      "reachabilityVerdict": "engine_controlled",
      "simMeta": {
        "simBranch": "feat/sim-core-v3",
        "simCommit": "dba16a53f2fee08301b48b70e4e9090eb637ff45",
        "engineReleaseLabel": "V3.2",
        "snapshotSchemaVersion": "3.0.0"
      },
      "stateSha256": "138b01bc6c8f696c0bbcbbfb123a6b66cbcef176e09ab6d4c31ad1aad9c31db1",
      "snapshotSha256": "d6e9b774c64f920b8e4f64715005e52085a1dcc79ee1b4caf1a7b8c732a62ee6",
      "stateSummary": {
        "era": 2,
        "simTime": 100,
        "pop": 18,
        "origin": {
          "speciesId": "homo_sapiens",
          "habitat": "valley",
          "planetSeed": 104729
        },
        "buildings": {
          "hut": 2,
          "longhouse": 2,
          "hearth_circle": 1,
          "archive": 2,
          "amphora_depot": 1,
          "barter_post": 3,
          "harbor_wharf": 1,
          "lumber_camp": 2,
          "workshop": 1,
          "kiln": 1,
          "bronze_smelter": 1,
          "farm": 4,
          "irrigation": 1,
          "quarry_pit": 3,
          "metal_mine": 1
        },
        "techCount": 40,
        "keyTechs": {
          "stone_tools": true,
          "settlement": true,
          "oral_tradition": true,
          "farming": true,
          "quarrying": true,
          "forestry_camp": true,
          "pottery_kiln": true,
          "barter_law": true,
          "copper_mining": true,
          "charcoal_kiln": true,
          "bronze_dawn": true,
          "tin_prospecting": true,
          "bronze_smelting": true,
          "civic_classes": true,
          "coinage_bank": true,
          "river_port": true,
          "bronze_sawmill": true,
          "deep_quarry": true,
          "city_academy": true,
          "townhouse_plan": true,
          "irrigation_canal": true,
          "slag_cement": true,
          "watermill_wheel": true,
          "bronze_astronomy": true,
          "canal_toll_project": true,
          "bronze_wonder_plan": true,
          "stone_wonder_plan": true
        },
        "projects": {
          "wonder_stone": {
            "rank": 0,
            "pct": 0
          },
          "wonder_bronze": {
            "rank": 1,
            "pct": 0
          },
          "wonder_iron": {
            "rank": 0,
            "pct": 0
          },
          "proj_canal_toll": {
            "rank": 0,
            "pct": 0
          },
          "proj_civic_monument": {
            "rank": 0,
            "pct": 0
          },
          "proj_encyclopedia": {
            "rank": 0,
            "pct": 0
          }
        },
        "weatherIdx": 0,
        "seasonIdx": 0,
        "activeEvent": null,
        "activeContractsCount": 0,
        "availableContractsCount": 0,
        "noteOnTaskFieldInSnapshot": "VisualSnapshot schema 3.0.0 does NOT include active dock cargo/shipment task state."
      },
      "snapshot": {
        "schemaVersion": "3.0.0",
        "era": 2,
        "layer": "L2",
        "habitat": "valley",
        "isAquatic": false,
        "planetBiome": "grassland",
        "planetAffix": "magnetic_iron_core",
        "unlockedZones": [
          "center",
          "farm",
          "industry",
          "quarry",
          "river",
          "academy",
          "wonder_stone",
          "wonder_bronze"
        ],
        "zoneStages": {
          "center": 2,
          "farm": 2,
          "industry": 2,
          "quarry": 2,
          "river": 2,
          "academy": 0,
          "wonder_stone": 0,
          "wonder_bronze": 2,
          "wonder_iron": 0
        },
        "zoneProgress": {
          "center": 0.72,
          "farm": 0.72,
          "industry": 0.72,
          "quarry": 0.72,
          "river": 0.72,
          "academy": 0,
          "wonder_stone": 0,
          "wonder_bronze": 1,
          "wonder_iron": 0
        },
        "zoneEraStyle": {
          "center": 2,
          "farm": 2,
          "industry": 2,
          "quarry": 2,
          "river": 2,
          "academy": 2,
          "wonder_stone": 1,
          "wonder_bronze": 2,
          "wonder_iron": 3
        },
        "buildingTiers": {
          "hut": 2,
          "longhouse": 3,
          "amphora_depot": 2,
          "farm": 2,
          "irrigation": 1,
          "lumber_camp": 1,
          "quarry_pit": 2,
          "metal_mine": 2,
          "workshop": 2,
          "kiln": 2,
          "bronze_smelter": 2,
          "hearth_circle": 2,
          "archive": 2,
          "barter_post": 2,
          "harbor_wharf": 1
        },
        "weather": "sunny",
        "season": "spring",
        "dayProgress": 0.3333333333333333,
        "wonderStages": {
          "stone": 0,
          "bronze": 4,
          "iron": 0
        },
        "eco": {
          "biomass": 82,
          "hydro": 84,
          "atmo": 88
        },
        "webIntegrity": 20,
        "activeEvents": []
      },
      "notes": "所有 6 个美术区均 S2 且含 harbor_wharf 与 bronze_smelter。此为唯一与 C 新版 35mm L3 满建图状态匹配的引擎正例（但仍标注灯塔 vs 太阳塔语义未对齐）。",
      "e1Role": "repeatable_baseline",
      "expectedE1GateVerdict": "ALLOWED",
      "snapshotSha256Reverified": true,
      "e2Role": "default_controlled_demo",
      "expectedE2GateVerdict": "ALLOWED",
      "expectedCanPlayHarborDemo": true,
      "e2DisplayBadge": "动作演示"
    },
    {
      "id": "C01_river_locked_s0",
      "title": "反例：未解锁河港 (barter_law=false · S0 不可交互)",
      "category": "engine_controlled",
      "priorityTag": null,
      "group": "counterexample_river",
      "source": "importState() 引擎计算受控样本 (Era 2, barter_law=false)",
      "preconditions": "era=2, barter_law 未研发, 河港 0 建筑",
      "dispatchLog": [
        {
          "action": "importState(controlled_preset)",
          "res": {
            "ok": true
          }
        }
      ],
      "reachabilityVerdict": "engine_controlled",
      "simMeta": {
        "simBranch": "feat/sim-core-v3",
        "simCommit": "dba16a53f2fee08301b48b70e4e9090eb637ff45",
        "engineReleaseLabel": "V3.2",
        "snapshotSchemaVersion": "3.0.0"
      },
      "stateSha256": "c00ba5af2752b6db5a48bacf5b053d8d1de901e6d89565c032a3575a880d16bb",
      "snapshotSha256": "abce2317927c2288ca0cf4a0463b152547d0e4d651c2be67e2c5cc1cae94939b",
      "stateSummary": {
        "era": 2,
        "simTime": 100,
        "pop": 18,
        "origin": {
          "speciesId": "homo_sapiens",
          "habitat": "valley",
          "planetSeed": 104729
        },
        "buildings": {
          "hut": 2,
          "hearth_circle": 1
        },
        "techCount": 4,
        "keyTechs": {
          "stone_tools": true,
          "settlement": true,
          "oral_tradition": true,
          "bronze_dawn": true
        },
        "projects": {
          "wonder_stone": {
            "rank": 0,
            "pct": 0
          },
          "wonder_bronze": {
            "rank": 0,
            "pct": 0
          },
          "wonder_iron": {
            "rank": 0,
            "pct": 0
          },
          "proj_canal_toll": {
            "rank": 0,
            "pct": 0
          },
          "proj_civic_monument": {
            "rank": 0,
            "pct": 0
          },
          "proj_encyclopedia": {
            "rank": 0,
            "pct": 0
          }
        },
        "weatherIdx": 0,
        "seasonIdx": 0,
        "activeEvent": null,
        "activeContractsCount": 0,
        "availableContractsCount": 0,
        "noteOnTaskFieldInSnapshot": "VisualSnapshot schema 3.0.0 does NOT include active dock cargo/shipment task state."
      },
      "snapshot": {
        "schemaVersion": "3.0.0",
        "era": 2,
        "layer": "L2",
        "habitat": "valley",
        "isAquatic": false,
        "planetBiome": "grassland",
        "planetAffix": "magnetic_iron_core",
        "unlockedZones": [
          "center",
          "industry"
        ],
        "zoneStages": {
          "center": 1,
          "farm": 0,
          "industry": 0,
          "quarry": 0,
          "river": 0,
          "academy": 0,
          "wonder_stone": 0,
          "wonder_bronze": 0,
          "wonder_iron": 0
        },
        "zoneProgress": {
          "center": 0.35000000000000003,
          "farm": 0,
          "industry": 0,
          "quarry": 0,
          "river": 0,
          "academy": 0,
          "wonder_stone": 0,
          "wonder_bronze": 0,
          "wonder_iron": 0
        },
        "zoneEraStyle": {
          "center": 1,
          "farm": 1,
          "industry": 1,
          "quarry": 1,
          "river": 1,
          "academy": 2,
          "wonder_stone": 1,
          "wonder_bronze": 2,
          "wonder_iron": 3
        },
        "buildingTiers": {
          "hut": 1,
          "hearth_circle": 1
        },
        "weather": "sunny",
        "season": "spring",
        "dayProgress": 0.3333333333333333,
        "wonderStages": {
          "stone": 0,
          "bronze": 0,
          "iron": 0
        },
        "eco": {
          "biomass": 82,
          "hydro": 84,
          "atmo": 88
        },
        "webIntegrity": 0,
        "activeEvents": []
      },
      "notes": "unlockedZones 不含 river，zoneStages.river=0。交互资格=禁止，不得允许进入 L3 或显示河港建筑名。",
      "e2Role": "blocked_river_locked_s0",
      "expectedE2GateVerdict": "L2_SAFE_FALLBACK",
      "expectedCanPlayHarborDemo": false,
      "e2DisplayBadge": "禁止装卸",
      "snapshotSha256Reverified": true
    }
  ],
  "w4Facade": {
    "material": {
      "surface_id": "bridge_stone_facade",
      "working_space": "Linear Rec.709",
      "channel_B_metal_policy": "STRICT_ZERO",
      "grime_darken_max": 0.42,
      "grime_tint_rgb": [
        0.76,
        0.72,
        0.62
      ],
      "moss_darken_max": 0.46,
      "moss_tint_rgb": [
        0.58,
        0.72,
        0.46
      ],
      "maint_scrub_upper": 0.86,
      "maint_scrub_waterline": 0.36,
      "rain_evap_rate": 1.18,
      "rain_capacity_base": 0.14,
      "rain_capacity_scale": 0.94,
      "rain_front_width": 0.24,
      "rain_darken_max": 0.44,
      "rain_sat_boost": 0.2,
      "rain_cool_tint": [
        0.91,
        0.96,
        1.04
      ],
      "shadow_floor_guard": 0.26,
      "shadow_guard_knee_lin": 0.13
    },
    "presets": {
      "T0_Clean_Dry": {
        "label_zh": "T0 · 新建/维护晴天干画 (0 LSB 还原)",
        "enabled": false,
        "rain_wetness": 0.0,
        "dry_time_min": 90.0,
        "age": 0.0,
        "maintenance": 0.0,
        "ground_preset_sync": "S1_dry"
      },
      "T1_Fresh_Rain": {
        "label_zh": "T1 · 刚停雨 + 低老垢 (dry=0m, age=0.10, maint=0)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 0.0,
        "age": 0.1,
        "maintenance": 0.0,
        "ground_preset_sync": "S2_just_stopped"
      },
      "T2_Aged_Dry": {
        "label_zh": "T2 · 雨后干透 + 高长期积垢/水线青苔 (dry=90m, age=0.88, maint=0)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 90.0,
        "age": 0.88,
        "maintenance": 0.0,
        "ground_preset_sync": "S4_dried"
      },
      "T3_Aged_Maintained": {
        "label_zh": "T3 · 长期积垢经维护恢复 (dry=90m, age=0.88, maint=0.75)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 90.0,
        "age": 0.88,
        "maintenance": 0.75,
        "ground_preset_sync": "S4_dried"
      },
      "T_Joint_S3_28m": {
        "label_zh": "联调态 · 停雨 28 min + 中度老垢 (dry=28m, age=0.65, maint=0)",
        "enabled": true,
        "rain_wetness": 1.0,
        "dry_time_min": 28.0,
        "age": 0.65,
        "maintenance": 0.0,
        "ground_preset_sync": "S3_partial_damp"
      }
    },
    "cameras": {
      "Cam_E0_Work": {
        "tier": "C_full",
        "roi": [
          0,
          0,
          1344,
          329
        ],
        "maskRgba": "e0_bridge_C_mask_rgba.png",
        "waterlineL8": "e0_bridge_waterline_persist_l8.png",
        "writableL8": null,
        "halfRes": false,
        "expectedBytes": 175758
      },
      "Cam_M1_Lookback": {
        "tier": "C_halfres",
        "roi": [
          92,
          242,
          1252,
          316
        ],
        "maskRgba": "m1_bridge_C_halfres_rgba.png",
        "waterlineL8": "m1_bridge_waterline_halfres_l8.png",
        "writableL8": "m1_bridge_B_writable_l8.png",
        "halfRes": true,
        "expectedBytes": 65897
      }
    }
  },
  "role2": {
    "id": "E7_Role2_Dockyard_Apron_Carpenter",
    "frames": 60,
    "priority": 1.5,
    "lockedAlignments": {
      "111": 8,
      "136": 25,
      "161": 54
    },
    "mappingFormula": "f <= 111 ? ((f - 103 + 60) % 60) : (f <= 136 ? 8 + round((f - 111) * 17 / 25) : 25 + round((f - 136) * 29 / 25))",
    "deckRois": {
      "Cam_E0_Work": [
        595,
        347,
        477,
        133
      ],
      "Cam_M1_Lookback": [
        692,
        548,
        376,
        132
      ]
    },
    "workRois": [
      [
        927,
        330,
        59,
        112
      ],
      [
        929,
        330,
        57,
        112
      ],
      [
        930,
        330,
        56,
        112
      ],
      [
        931,
        330,
        55,
        112
      ],
      [
        931,
        330,
        55,
        112
      ],
      [
        930,
        330,
        56,
        110
      ],
      [
        927,
        329,
        57,
        109
      ],
      [
        920,
        330,
        61,
        106
      ],
      [
        913,
        329,
        64,
        107
      ],
      [
        906,
        329,
        66,
        106
      ],
      [
        899,
        328,
        69,
        107
      ],
      [
        895,
        329,
        71,
        106
      ],
      [
        893,
        330,
        73,
        106
      ],
      [
        893,
        330,
        74,
        107
      ],
      [
        893,
        329,
        71,
        108
      ],
      [
        890,
        328,
        71,
        109
      ],
      [
        888,
        327,
        66,
        110
      ],
      [
        884,
        326,
        66,
        111
      ],
      [
        880,
        326,
        65,
        111
      ],
      [
        877,
        326,
        65,
        111
      ],
      [
        876,
        327,
        64,
        110
      ],
      [
        876,
        328,
        64,
        109
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        874,
        329,
        66,
        108
      ],
      [
        871,
        329,
        69,
        108
      ],
      [
        869,
        329,
        71,
        108
      ],
      [
        869,
        329,
        71,
        108
      ],
      [
        872,
        329,
        68,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        876,
        329,
        64,
        108
      ],
      [
        874,
        329,
        66,
        108
      ],
      [
        871,
        329,
        69,
        108
      ],
      [
        869,
        329,
        71,
        108
      ],
      [
        869,
        329,
        71,
        108
      ],
      [
        872,
        329,
        68,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        875,
        329,
        65,
        108
      ],
      [
        876,
        329,
        64,
        108
      ],
      [
        876,
        329,
        64,
        108
      ],
      [
        876,
        329,
        64,
        108
      ],
      [
        876,
        329,
        64,
        108
      ],
      [
        876,
        328,
        64,
        109
      ],
      [
        876,
        327,
        64,
        110
      ],
      [
        876,
        326,
        66,
        111
      ],
      [
        875,
        326,
        69,
        111
      ],
      [
        875,
        326,
        66,
        111
      ],
      [
        876,
        325,
        66,
        112
      ],
      [
        878,
        326,
        66,
        111
      ],
      [
        881,
        325,
        65,
        112
      ],
      [
        883,
        325,
        65,
        112
      ],
      [
        885,
        325,
        63,
        112
      ],
      [
        885,
        325,
        63,
        112
      ],
      [
        885,
        325,
        63,
        112
      ],
      [
        885,
        325,
        63,
        112
      ],
      [
        885,
        325,
        63,
        112
      ]
    ],
    "lookbackRois": [
      [
        920,
        554,
        41,
        72
      ],
      [
        921,
        554,
        40,
        72
      ],
      [
        922,
        554,
        39,
        72
      ],
      [
        923,
        554,
        38,
        72
      ],
      [
        923,
        554,
        38,
        72
      ],
      [
        922,
        554,
        39,
        71
      ],
      [
        920,
        554,
        39,
        71
      ],
      [
        917,
        554,
        41,
        69
      ],
      [
        913,
        554,
        42,
        69
      ],
      [
        908,
        554,
        45,
        69
      ],
      [
        905,
        554,
        46,
        69
      ],
      [
        903,
        554,
        47,
        70
      ],
      [
        902,
        554,
        48,
        70
      ],
      [
        902,
        555,
        49,
        70
      ],
      [
        902,
        554,
        48,
        71
      ],
      [
        901,
        554,
        46,
        71
      ],
      [
        899,
        553,
        45,
        72
      ],
      [
        896,
        553,
        45,
        72
      ],
      [
        894,
        553,
        44,
        72
      ],
      [
        892,
        553,
        45,
        72
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        890,
        554,
        46,
        71
      ],
      [
        889,
        554,
        47,
        71
      ],
      [
        888,
        554,
        48,
        71
      ],
      [
        888,
        554,
        48,
        71
      ],
      [
        889,
        554,
        47,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        889,
        554,
        47,
        71
      ],
      [
        888,
        554,
        48,
        71
      ],
      [
        888,
        554,
        48,
        71
      ],
      [
        889,
        554,
        47,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        891,
        554,
        45,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        892,
        554,
        44,
        71
      ],
      [
        891,
        553,
        45,
        72
      ],
      [
        891,
        553,
        47,
        72
      ],
      [
        891,
        553,
        45,
        72
      ],
      [
        892,
        553,
        44,
        72
      ],
      [
        893,
        552,
        44,
        73
      ],
      [
        894,
        553,
        44,
        72
      ],
      [
        896,
        552,
        43,
        73
      ],
      [
        896,
        552,
        43,
        73
      ],
      [
        897,
        552,
        42,
        73
      ],
      [
        897,
        552,
        42,
        73
      ],
      [
        897,
        552,
        42,
        73
      ],
      [
        897,
        552,
        42,
        73
      ]
    ]
  },
  "tiers": {
    "L0": {
      "labelZh": "L0 晴单 (M5b基线)",
      "weatherPreset": "S0_off",
      "w4Enabled": false,
      "w4Preset": "T0_Clean_Dry",
      "role2Enabled": false
    },
    "L1": {
      "labelZh": "L1 +W3b湿润",
      "weatherPreset": "S3_partial_damp",
      "w4Enabled": false,
      "w4Preset": "T0_Clean_Dry",
      "role2Enabled": false
    },
    "L2": {
      "labelZh": "L2 +W4石桥风化",
      "weatherPreset": "S3_partial_damp",
      "w4Enabled": true,
      "w4Preset": "T_Joint_S3_28m",
      "role2Enabled": false
    },
    "L3": {
      "labelZh": "L3 +E7双人满载",
      "weatherPreset": "S3_partial_damp",
      "w4Enabled": true,
      "w4Preset": "T_Joint_S3_28m",
      "role2Enabled": true
    }
  },
  "l4Warehouse": {
    "cameraId": "Cam_L4_Warehouse",
    "labelZh": "4. 仓内 L4（河港仓库内景）",
    "frameMin": 0,
    "frameMax": 59,
    "frameCount": 60,
    "durationSec": 2.5,
    "fps": 24,
    "depthStepM": 0.003,
    "depthEpsM": 0.015,
    "storeEventFrame": 38,
    "peakId43OcclusionFrame": 3,
    "actorRoi": [
      215,
      296,
      731,
      460
    ],
    "shadowRoi": [
      167,
      411,
      827,
      345
    ],
    "staticFiles": {
      "plate": "static/l4_warehouse_plate.png",
      "staticRg16": "static/l4_static_rg16_id.png",
      "floorReceiverMask": "static/l4_floor_receiver_mask.png"
    },
    "runtimePrefix": "layers/l4_runtime/",
    "keyStillsRefFrames": [
      3,
      10,
      20,
      38,
      56
    ]
  },
  "e8L4": {
    "tierBPrefix": "layers/tierB_runtime/",
    "bronzePlate": "layers/bronze_static/l4_plate_with_bronze_base.png",
    "w5MaskRgba": "exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png",
    "w5MaskRoi": [
      0,
      0,
      1344,
      756
    ],
    "bronzeCoveragePct": 3.3268,
    "bronzePixels": 33802,
    "tierBId43PeakFrame": 0,
    "tierBId43PeakPx": 1916,
    "tierAId43PeakFrame": 3,
    "tierAId43PeakPx": 2003,
    "w5Params": {
      "shadow_floor_guard": 0.28,
      "shadow_guard_knee_lin": 0.14,
      "soot_darken_max": 0.64,
      "soot_tint_rgb": [
        0.84,
        0.82,
        0.79
      ],
      "soot_tint_strength": 0.55,
      "rain_darken_max": 0.44,
      "rain_sat_boost": 0.2,
      "rain_cool_tint": [
        0.92,
        0.96,
        1.04
      ],
      "metal_tarnish_darken": 0.3,
      "metal_tarnish_tint_rgb": [
        0.84,
        0.8,
        0.72
      ],
      "metal_patina_rgb_lin": [
        0.042,
        0.082,
        0.062
      ],
      "metal_patina_max_blend": 0.44,
      "metal_patina_b_lo": 0.56,
      "metal_patina_b_hi": 0.94,
      "metal_maint_scrub": 0.48
    },
    "presets": {
      "clean": {
        "labelZh": "清底无青铜",
        "bronzeEnabled": false,
        "w5Enabled": false,
        "enableB": false,
        "dustLoad": 0.0,
        "dampLoad": 0.0,
        "metalAge": 0.0,
        "maintenance": 0.0
      },
      "bronze_clean": {
        "labelZh": "A · 3.33% 青铜清底",
        "bronzeEnabled": true,
        "w5Enabled": false,
        "enableB": false,
        "dustLoad": 0.0,
        "dampLoad": 0.0,
        "metalAge": 0.0,
        "maintenance": 0.0
      },
      "stateC_RGB": {
        "labelZh": "C · W5 三通道全开 (B ON)",
        "bronzeEnabled": true,
        "w5Enabled": true,
        "enableB": true,
        "dustLoad": 0.72,
        "dampLoad": 0.72,
        "metalAge": 0.94,
        "maintenance": 0.0
      },
      "stateC_Boff": {
        "labelZh": "C · 仅 R+G (B OFF)",
        "bronzeEnabled": true,
        "w5Enabled": true,
        "enableB": false,
        "dustLoad": 0.72,
        "dampLoad": 0.72,
        "metalAge": 0.94,
        "maintenance": 0.0
      },
      "stateC_Bonly": {
        "labelZh": "纯 B 通道铜锈隔离",
        "bronzeEnabled": true,
        "w5Enabled": true,
        "enableB": true,
        "dustLoad": 0.0,
        "dampLoad": 0.0,
        "metalAge": 0.94,
        "maintenance": 0.0
      },
      "stateM75_RGB": {
        "labelZh": "擦亮维护 maint=0.75 (RGB)",
        "bronzeEnabled": true,
        "w5Enabled": true,
        "enableB": true,
        "dustLoad": 0.72,
        "dampLoad": 0.0,
        "metalAge": 0.94,
        "maintenance": 0.75
      },
      "stateM75_Bonly": {
        "labelZh": "擦亮维护 maint=0.75 (纯B)",
        "bronzeEnabled": true,
        "w5Enabled": true,
        "enableB": true,
        "dustLoad": 0.0,
        "dampLoad": 0.0,
        "metalAge": 0.94,
        "maintenance": 0.75
      }
    }
  },
  "g1Ocean": {
    "ecosystemId": "ocean",
    "cameraId": "Cam_G1_OceanHarbor",
    "labelZh": "深海洋流商港 (G1 · 60f)",
    "frameMin": 0,
    "frameMax": 59,
    "frameCount": 60,
    "durationSec": 2.5,
    "fps": 24,
    "depthStepM": 0.003,
    "depthEpsM": 0.025,
    "dockEventFrame": 38,
    "peakCoralArchOcclusionFrame": 8,
    "expectedCoralArch52PxF008": 2157,
    "shadowTintLin": [
      0.02,
      0.085,
      0.135
    ],
    "staticFiles": {
      "plate": "static/g1_ocean_plate.png",
      "staticRg16": "static/g1_static_rg16_id.png"
    },
    "runtimePrefix": "layers/g1_runtime/",
    "keyStillsRefFrames": [
      0,
      8,
      20,
      34,
      38,
      54
    ],
    "frames": [
      {
        "frame": 0,
        "actorRoi": [
          845,
          300,
          145,
          57
        ],
        "shadowRoi": [
          705,
          335,
          273,
          239
        ]
      },
      {
        "frame": 1,
        "actorRoi": [
          839,
          298,
          150,
          59
        ],
        "shadowRoi": [
          704,
          499,
          242,
          82
        ]
      },
      {
        "frame": 2,
        "actorRoi": [
          836,
          294,
          147,
          63
        ],
        "shadowRoi": [
          699,
          515,
          69,
          71
        ]
      },
      {
        "frame": 3,
        "actorRoi": [
          834,
          278,
          138,
          79
        ],
        "shadowRoi": [
          694,
          516,
          74,
          75
        ]
      },
      {
        "frame": 4,
        "actorRoi": [
          829,
          270,
          132,
          88
        ],
        "shadowRoi": [
          687,
          516,
          81,
          80
        ]
      },
      {
        "frame": 5,
        "actorRoi": [
          821,
          269,
          131,
          91
        ],
        "shadowRoi": [
          681,
          517,
          87,
          84
        ]
      },
      {
        "frame": 6,
        "actorRoi": [
          809,
          271,
          137,
          92
        ],
        "shadowRoi": [
          676,
          516,
          92,
          89
        ]
      },
      {
        "frame": 7,
        "actorRoi": [
          796,
          270,
          147,
          97
        ],
        "shadowRoi": [
          674,
          517,
          93,
          92
        ]
      },
      {
        "frame": 8,
        "actorRoi": [
          781,
          276,
          156,
          96
        ],
        "shadowRoi": [
          672,
          519,
          95,
          94
        ]
      },
      {
        "frame": 9,
        "actorRoi": [
          767,
          286,
          160,
          92
        ],
        "shadowRoi": [
          671,
          520,
          96,
          96
        ]
      },
      {
        "frame": 10,
        "actorRoi": [
          755,
          302,
          161,
          82
        ],
        "shadowRoi": [
          670,
          523,
          97,
          95
        ]
      },
      {
        "frame": 11,
        "actorRoi": [
          745,
          311,
          167,
          79
        ],
        "shadowRoi": [
          671,
          525,
          95,
          96
        ]
      },
      {
        "frame": 12,
        "actorRoi": [
          735,
          316,
          174,
          82
        ],
        "shadowRoi": [
          671,
          528,
          95,
          95
        ]
      },
      {
        "frame": 13,
        "actorRoi": [
          722,
          328,
          181,
          76
        ],
        "shadowRoi": [
          671,
          530,
          95,
          96
        ]
      },
      {
        "frame": 14,
        "actorRoi": [
          705,
          338,
          191,
          72
        ],
        "shadowRoi": [
          671,
          533,
          94,
          95
        ]
      },
      {
        "frame": 15,
        "actorRoi": [
          689,
          342,
          199,
          74
        ],
        "shadowRoi": [
          671,
          535,
          94,
          93
        ]
      },
      {
        "frame": 16,
        "actorRoi": [
          672,
          328,
          205,
          93
        ],
        "shadowRoi": [
          672,
          537,
          93,
          89
        ]
      },
      {
        "frame": 17,
        "actorRoi": [
          655,
          316,
          212,
          109
        ],
        "shadowRoi": [
          673,
          539,
          91,
          81
        ]
      },
      {
        "frame": 18,
        "actorRoi": [
          639,
          310,
          214,
          115
        ],
        "shadowRoi": [
          676,
          541,
          88,
          74
        ]
      },
      {
        "frame": 19,
        "actorRoi": [
          623,
          311,
          216,
          116
        ],
        "shadowRoi": [
          570,
          440,
          193,
          171
        ]
      },
      {
        "frame": 20,
        "actorRoi": [
          607,
          318,
          218,
          107
        ],
        "shadowRoi": [
          552,
          434,
          206,
          174
        ]
      },
      {
        "frame": 21,
        "actorRoi": [
          591,
          332,
          222,
          92
        ],
        "shadowRoi": [
          534,
          431,
          216,
          175
        ]
      },
      {
        "frame": 22,
        "actorRoi": [
          575,
          344,
          228,
          78
        ],
        "shadowRoi": [
          519,
          429,
          222,
          173
        ]
      },
      {
        "frame": 23,
        "actorRoi": [
          561,
          342,
          233,
          79
        ],
        "shadowRoi": [
          511,
          428,
          222,
          170
        ]
      },
      {
        "frame": 24,
        "actorRoi": [
          546,
          339,
          238,
          80
        ],
        "shadowRoi": [
          508,
          427,
          228,
          172
        ]
      },
      {
        "frame": 25,
        "actorRoi": [
          531,
          327,
          242,
          91
        ],
        "shadowRoi": [
          486,
          413,
          233,
          179
        ]
      },
      {
        "frame": 26,
        "actorRoi": [
          517,
          322,
          244,
          97
        ],
        "shadowRoi": [
          472,
          409,
          245,
          182
        ]
      },
      {
        "frame": 27,
        "actorRoi": [
          505,
          326,
          245,
          94
        ],
        "shadowRoi": [
          462,
          409,
          194,
          105
        ]
      },
      {
        "frame": 28,
        "actorRoi": [
          493,
          337,
          248,
          86
        ],
        "shadowRoi": [
          456,
          409,
          188,
          101
        ]
      },
      {
        "frame": 29,
        "actorRoi": [
          482,
          347,
          251,
          81
        ],
        "shadowRoi": [
          449,
          409,
          181,
          103
        ]
      },
      {
        "frame": 30,
        "actorRoi": [
          470,
          348,
          255,
          86
        ],
        "shadowRoi": [
          442,
          408,
          188,
          105
        ]
      },
      {
        "frame": 31,
        "actorRoi": [
          458,
          347,
          258,
          93
        ],
        "shadowRoi": [
          416,
          408,
          218,
          106
        ]
      },
      {
        "frame": 32,
        "actorRoi": [
          446,
          350,
          264,
          96
        ],
        "shadowRoi": [
          407,
          408,
          232,
          107
        ]
      },
      {
        "frame": 33,
        "actorRoi": [
          436,
          355,
          266,
          95
        ],
        "shadowRoi": [
          392,
          408,
          266,
          108
        ]
      },
      {
        "frame": 34,
        "actorRoi": [
          427,
          361,
          268,
          92
        ],
        "shadowRoi": [
          383,
          408,
          284,
          109
        ]
      },
      {
        "frame": 35,
        "actorRoi": [
          419,
          367,
          268,
          88
        ],
        "shadowRoi": [
          382,
          409,
          281,
          109
        ]
      },
      {
        "frame": 36,
        "actorRoi": [
          411,
          371,
          269,
          85
        ],
        "shadowRoi": [
          382,
          409,
          280,
          110
        ]
      },
      {
        "frame": 37,
        "actorRoi": [
          405,
          372,
          269,
          85
        ],
        "shadowRoi": [
          382,
          409,
          277,
          111
        ]
      },
      {
        "frame": 38,
        "actorRoi": [
          401,
          371,
          268,
          86
        ],
        "shadowRoi": [
          352,
          410,
          304,
          110
        ]
      },
      {
        "frame": 39,
        "actorRoi": [
          401,
          368,
          266,
          89
        ],
        "shadowRoi": [
          350,
          409,
          310,
          110
        ]
      },
      {
        "frame": 40,
        "actorRoi": [
          400,
          371,
          266,
          85
        ],
        "shadowRoi": [
          347,
          409,
          312,
          111
        ]
      },
      {
        "frame": 41,
        "actorRoi": [
          396,
          368,
          268,
          87
        ],
        "shadowRoi": [
          341,
          410,
          314,
          110
        ]
      },
      {
        "frame": 42,
        "actorRoi": [
          391,
          361,
          269,
          94
        ],
        "shadowRoi": [
          333,
          410,
          316,
          111
        ]
      },
      {
        "frame": 43,
        "actorRoi": [
          388,
          352,
          262,
          103
        ],
        "shadowRoi": [
          333,
          414,
          301,
          106
        ]
      },
      {
        "frame": 44,
        "actorRoi": [
          392,
          338,
          246,
          117
        ],
        "shadowRoi": [
          334,
          414,
          276,
          104
        ]
      },
      {
        "frame": 45,
        "actorRoi": [
          394,
          325,
          214,
          130
        ],
        "shadowRoi": [
          332,
          420,
          246,
          99
        ]
      },
      {
        "frame": 46,
        "actorRoi": [
          370,
          310,
          209,
          145
        ],
        "shadowRoi": [
          332,
          418,
          223,
          102
        ]
      },
      {
        "frame": 47,
        "actorRoi": [
          377,
          286,
          195,
          169
        ],
        "shadowRoi": [
          348,
          413,
          173,
          101
        ]
      },
      {
        "frame": 48,
        "actorRoi": [
          403,
          251,
          153,
          204
        ],
        "shadowRoi": [
          349,
          421,
          171,
          81
        ]
      },
      {
        "frame": 49,
        "actorRoi": [
          423,
          228,
          126,
          227
        ],
        "shadowRoi": [
          416,
          420,
          105,
          73
        ]
      },
      {
        "frame": 50,
        "actorRoi": [
          440,
          216,
          114,
          239
        ],
        "shadowRoi": [
          429,
          420,
          92,
          63
        ]
      },
      {
        "frame": 51,
        "actorRoi": [
          452,
          212,
          117,
          243
        ],
        "shadowRoi": [
          439,
          419,
          82,
          64
        ]
      },
      {
        "frame": 52,
        "actorRoi": [
          453,
          216,
          135,
          239
        ],
        "shadowRoi": [
          434,
          419,
          87,
          65
        ]
      },
      {
        "frame": 53,
        "actorRoi": [
          451,
          229,
          153,
          226
        ],
        "shadowRoi": [
          363,
          418,
          158,
          66
        ]
      },
      {
        "frame": 54,
        "actorRoi": [
          455,
          223,
          157,
          232
        ],
        "shadowRoi": [
          359,
          418,
          161,
          66
        ]
      },
      {
        "frame": 55,
        "actorRoi": [
          462,
          219,
          152,
          236
        ],
        "shadowRoi": [
          358,
          417,
          162,
          68
        ]
      },
      {
        "frame": 56,
        "actorRoi": [
          462,
          205,
          151,
          250
        ],
        "shadowRoi": [
          360,
          417,
          160,
          68
        ]
      },
      {
        "frame": 57,
        "actorRoi": [
          462,
          198,
          152,
          257
        ],
        "shadowRoi": [
          427,
          417,
          93,
          68
        ]
      },
      {
        "frame": 58,
        "actorRoi": [
          462,
          191,
          156,
          264
        ],
        "shadowRoi": [
          427,
          416,
          93,
          69
        ]
      },
      {
        "frame": 59,
        "actorRoi": [
          462,
          194,
          168,
          261
        ],
        "shadowRoi": [
          427,
          417,
          93,
          68
        ]
      }
    ]
  },
  "l2FoundryEra": {
    "resolution": [
      1344,
      756
    ],
    "fps": 24,
    "framesPerSeg": 36,
    "roiFoundry": [
      0,
      266,
      406,
      183
    ],
    "roiSummit": [
      455,
      98,
      194,
      110
    ],
    "roiW5Leftbank": [
      0,
      280,
      408,
      170
    ],
    "roiWaterBounce": [
      0,
      550,
      240,
      140
    ],
    "hearthIgnitionMinP": 0.95,
    "s0xS0Sha16": "8e6dcf7b599fcc00",
    "waterBounceTintBronze": [
      0.036,
      0.014,
      0.002
    ],
    "waterBounceTintIron": [
      0.042,
      0.015,
      0.002
    ],
    "defaultSmeltBronze": 0.85,
    "defaultSmeltIron": 0.88,
    "defaultWaterBounceBronze": 0.85,
    "defaultWaterBounceIron": 0.92,
    "files": {
      "basePlate": "shots/s1_base_plate.png",
      "summitS0": "exchange/visual_states_s1_v1/summit_s0_crop.png",
      "summitS1": "exchange/visual_states_s1_v1/summit_s1_crop.png",
      "summitS2": "exchange/visual_states_s1_v1/summit_s2_crop.png",
      "foundryS0": "exchange/visual_states_s1_v1/foundry_s0_bare_crop.png",
      "foundryS1": "exchange/visual_states_s1_v1/foundry_s1_construction_crop.png",
      "foundryS2Bronze": "exchange/visual_states_s1_v1/foundry_s2_complete_crop.png",
      "foundryS1Pick": "exchange/visual_states_s1_v1/foundry_s1_picking_id.png",
      "foundryS2BronzePick": "exchange/visual_states_s1_v1/foundry_s2_picking_id.png",
      "waterBounceL8": "exchange/visual_states_s1_v1/foundry_s2_water_bounce_l8.png",
      "w5BronzeRgba": "layers/workbench/w5_foundry_leftbank_B0_rgba.png",
      "w5BronzeThermal": "layers/workbench/w5_foundry_leftbank_thermal_l8.png",
      "growthOrderL8": "foundry_growth_order_l8.png",
      "foundryS2Iron": "foundry_s2_iron_crop.png",
      "foundryS2IronPick": "foundry_s2_iron_picking_id.png",
      "w5IronRgba": "foundry_s2_iron_weathering_rgba.png",
      "w5IronThermal": "foundry_s2_iron_thermal_l8.png"
    },
    "bronzeW5Mat": {
      "shadow_floor_guard": 0.28,
      "shadow_guard_knee_lin": 0.14,
      "soot_darken_max": 0.64,
      "soot_tint_rgb": [
        0.84,
        0.82,
        0.79
      ],
      "soot_tint_strength": 0.55,
      "maint_scrub_loose_soot": 0.88,
      "maint_scrub_thermal_scorch": 0.28,
      "rain_evap_base_rate": 1.48,
      "rain_heat_evap_boost": 2.35,
      "rain_heat_headstart": 0.38,
      "rain_capacity_base": 0.16,
      "rain_capacity_scale": 0.92,
      "rain_front_width": 0.24,
      "rain_darken_max": 0.44,
      "rain_sat_boost": 0.22,
      "rain_cool_tint": [
        0.91,
        0.96,
        1.05
      ],
      "metal_tarnish_darken": 0.3,
      "metal_tarnish_tint_rgb": [
        0.84,
        0.8,
        0.72
      ],
      "metal_patina_rgb_lin": [
        0.042,
        0.082,
        0.062
      ],
      "metal_patina_max_blend": 0.44,
      "metal_patina_b_lo": 0.56,
      "metal_patina_b_hi": 0.94,
      "metal_maint_scrub": 0.48
    },
    "ironW5Mat": {
      "shadow_floor_guard": 0.28,
      "shadow_guard_knee_lin": 0.14,
      "soot_darken_max": 0.68,
      "soot_tint_rgb": [
        0.76,
        0.78,
        0.82
      ],
      "soot_tint_strength": 0.55,
      "maint_scrub_loose_soot": 0.88,
      "maint_scrub_thermal_scorch": 0.28,
      "rain_evap_base_rate": 1.48,
      "rain_heat_evap_boost": 2.35,
      "rain_heat_headstart": 0.38,
      "rain_capacity_base": 0.16,
      "rain_capacity_scale": 0.92,
      "rain_front_width": 0.24,
      "rain_darken_max": 0.44,
      "rain_sat_boost": 0.22,
      "rain_cool_tint": [
        0.91,
        0.96,
        1.05
      ],
      "metal_tarnish_darken": 0.3,
      "metal_tarnish_tint_rgb": [
        0.84,
        0.8,
        0.72
      ],
      "metal_patina_rgb_lin": [
        0.042,
        0.082,
        0.062
      ],
      "metal_patina_max_blend": 0.44,
      "metal_patina_b_lo": 0.56,
      "metal_patina_b_hi": 0.94,
      "metal_maint_scrub": 0.48
    },
    "transitions": {
      "static": {
        "id": "static",
        "labelZh": "静态定格"
      },
      "s0_to_s1": {
        "id": "s0_to_s1",
        "labelZh": "S0→S1 打基搭架",
        "from": "S0",
        "to": "S1",
        "isDemolish": false
      },
      "s1_to_s2": {
        "id": "s1_to_s2",
        "labelZh": "S1→S2 合拢点火",
        "from": "S1",
        "to": "S2_bronze",
        "isDemolish": false
      },
      "retrofit_bronze_to_iron": {
        "id": "retrofit_bronze_to_iron",
        "labelZh": "青铜→铁器改建",
        "from": "S2_bronze",
        "to": "S2_iron",
        "isDemolish": false
      },
      "demolish_iron_to_bronze": {
        "id": "demolish_iron_to_bronze",
        "labelZh": "铁器→青铜回退",
        "from": "S2_iron",
        "to": "S2_bronze",
        "isDemolish": true
      },
      "demolish_s2_to_s1": {
        "id": "demolish_s2_to_s1",
        "labelZh": "S2→S1 熄火拆除",
        "from": "S2_bronze",
        "to": "S1",
        "isDemolish": true
      },
      "demolish_s1_to_s0": {
        "id": "demolish_s1_to_s0",
        "labelZh": "S1→S0 归零裸坡",
        "from": "S1",
        "to": "S0",
        "isDemolish": true
      }
    }
  },
  "g2Ocean": {
    "resolution": [
      1344,
      756
    ],
    "fps": 24,
    "frameMin": 0,
    "frameMax": 59,
    "frameCount": 60,
    "cutFrameL2ToL3": 24,
    "dockEventFrame": 38,
    "depthStepM": 0.003,
    "depthEpsM": 0.025,
    "u1DepthEpsM": 0.015,
    "shadowTintLin": [
      0.02,
      0.085,
      0.135
    ],
    "camerasMeta": {
      "schema": "starfire.ocean.g2.cameras.v1",
      "Cam_G2_BasinOverview": {
        "resolution": [
          1344,
          756
        ],
        "lens_mm": 26.0,
        "location_world": [
          -16.4,
          -19.6,
          12.8
        ],
        "target_world": [
          0.8,
          2.6,
          2.2
        ],
        "fog_start_m": 14.0,
        "fog_beta": 0.024,
        "depth_step_m": 0.003
      },
      "Cam_G1_OceanHarbor_inherited": {
        "resolution": [
          1344,
          756
        ],
        "lens_mm": 28.0,
        "location_world": [
          -9.8,
          -11.4,
          4.45
        ],
        "target_world": [
          0.4,
          1.8,
          2.55
        ],
        "fog_start_m": 6.5,
        "fog_beta": 0.052,
        "depth_step_m": 0.003
      },
      "U1_CurrentRingBeacon_world": [
        1.55,
        4.1,
        -0.55
      ]
    },
    "staticFiles": {
      "Cam_G2_BasinOverview": {
        "plateU0": {
          "base": "g2OceanBase",
          "rel": "exchange/ocean_g2_v1/static/g2_basin_l2_plate_u0.png"
        },
        "plateU1": {
          "base": "g2OceanBase",
          "rel": "exchange/ocean_g2_v1/static/g2_basin_l2_plate_u1.png"
        },
        "statRg16": {
          "base": "g2OceanBase",
          "rel": "exchange/ocean_g2_v1/static/g2_l2_static_rg16_id.png"
        },
        "u1Rg16": {
          "base": "g2OceanBase",
          "rel": "exchange/ocean_g2_v1/static/g2_l2_u1_rg16_id.png"
        }
      },
      "Cam_G1_OceanHarbor": {
        "plateU0": {
          "base": "g1OceanBase",
          "rel": "static/g1_ocean_plate.png"
        },
        "plateU1": {
          "base": "g2OceanBase",
          "rel": "exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png"
        },
        "statRg16": {
          "base": "g1OceanBase",
          "rel": "static/g1_static_rg16_id.png"
        },
        "u1Rg16": {
          "base": "g2OceanBase",
          "rel": "exchange/ocean_g2_v1/static/g2_l3_u1_rg16_id.png"
        }
      }
    },
    "runtimePrefix": "layers/g2_runtime/",
    "streams": {
      "l3_role2": [
        {
          "frame": 0,
          "actorRoi": [
            141,
            190,
            308,
            102
          ],
          "shadowRoi": [
            144,
            381,
            172,
            200
          ]
        },
        {
          "frame": 1,
          "actorRoi": [
            148,
            189,
            306,
            99
          ],
          "shadowRoi": [
            146,
            383,
            172,
            197
          ]
        },
        {
          "frame": 2,
          "actorRoi": [
            155,
            177,
            309,
            110
          ],
          "shadowRoi": [
            146,
            385,
            173,
            194
          ]
        },
        {
          "frame": 3,
          "actorRoi": [
            166,
            169,
            311,
            118
          ],
          "shadowRoi": [
            147,
            386,
            172,
            194
          ]
        },
        {
          "frame": 4,
          "actorRoi": [
            180,
            169,
            309,
            118
          ],
          "shadowRoi": [
            146,
            387,
            173,
            194
          ]
        },
        {
          "frame": 5,
          "actorRoi": [
            198,
            176,
            304,
            112
          ],
          "shadowRoi": [
            145,
            385,
            232,
            194
          ]
        },
        {
          "frame": 6,
          "actorRoi": [
            212,
            185,
            303,
            104
          ],
          "shadowRoi": [
            148,
            387,
            229,
            191
          ]
        },
        {
          "frame": 7,
          "actorRoi": [
            226,
            184,
            303,
            106
          ],
          "shadowRoi": [
            153,
            389,
            250,
            186
          ]
        },
        {
          "frame": 8,
          "actorRoi": [
            242,
            186,
            301,
            107
          ],
          "shadowRoi": [
            162,
            393,
            280,
            179
          ]
        },
        {
          "frame": 9,
          "actorRoi": [
            262,
            193,
            295,
            103
          ],
          "shadowRoi": [
            170,
            400,
            287,
            168
          ]
        },
        {
          "frame": 10,
          "actorRoi": [
            283,
            188,
            288,
            111
          ],
          "shadowRoi": [
            175,
            424,
            288,
            139
          ]
        },
        {
          "frame": 11,
          "actorRoi": [
            295,
            178,
            291,
            124
          ],
          "shadowRoi": [
            185,
            437,
            281,
            119
          ]
        },
        {
          "frame": 12,
          "actorRoi": [
            310,
            168,
            290,
            137
          ],
          "shadowRoi": [
            191,
            437,
            277,
            114
          ]
        },
        {
          "frame": 13,
          "actorRoi": [
            326,
            163,
            287,
            146
          ],
          "shadowRoi": [
            192,
            437,
            276,
            112
          ]
        },
        {
          "frame": 14,
          "actorRoi": [
            342,
            162,
            284,
            150
          ],
          "shadowRoi": [
            194,
            437,
            274,
            109
          ]
        },
        {
          "frame": 15,
          "actorRoi": [
            356,
            170,
            281,
            145
          ],
          "shadowRoi": [
            203,
            438,
            264,
            107
          ]
        },
        {
          "frame": 16,
          "actorRoi": [
            371,
            186,
            277,
            130
          ],
          "shadowRoi": [
            232,
            438,
            319,
            102
          ]
        },
        {
          "frame": 17,
          "actorRoi": [
            390,
            209,
            269,
            108
          ],
          "shadowRoi": [
            425,
            437,
            147,
            48
          ]
        },
        {
          "frame": 18,
          "actorRoi": [
            403,
            220,
            268,
            98
          ],
          "shadowRoi": [
            429,
            435,
            152,
            52
          ]
        },
        {
          "frame": 19,
          "actorRoi": [
            416,
            221,
            266,
            118
          ],
          "shadowRoi": [
            522,
            435,
            64,
            51
          ]
        },
        {
          "frame": 20,
          "actorRoi": [
            433,
            221,
            260,
            128
          ],
          "shadowRoi": [
            523,
            434,
            70,
            52
          ]
        },
        {
          "frame": 21,
          "actorRoi": [
            451,
            220,
            252,
            131
          ],
          "shadowRoi": [
            525,
            434,
            73,
            52
          ]
        },
        {
          "frame": 22,
          "actorRoi": [
            466,
            219,
            247,
            127
          ],
          "shadowRoi": [
            526,
            436,
            72,
            48
          ]
        },
        {
          "frame": 23,
          "actorRoi": [
            480,
            217,
            244,
            116
          ],
          "shadowRoi": [
            533,
            438,
            62,
            42
          ]
        },
        {
          "frame": 24,
          "actorRoi": [
            494,
            213,
            241,
            103
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 25,
          "actorRoi": [
            508,
            210,
            237,
            89
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 26,
          "actorRoi": [
            520,
            207,
            236,
            86
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 27,
          "actorRoi": [
            529,
            205,
            237,
            86
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 28,
          "actorRoi": [
            536,
            202,
            240,
            92
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 29,
          "actorRoi": [
            542,
            200,
            244,
            99
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 30,
          "actorRoi": [
            548,
            192,
            249,
            103
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 31,
          "actorRoi": [
            557,
            182,
            250,
            107
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 32,
          "actorRoi": [
            565,
            181,
            250,
            106
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 33,
          "actorRoi": [
            577,
            186,
            246,
            102
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 34,
          "actorRoi": [
            586,
            197,
            245,
            94
          ],
          "shadowRoi": [
            695,
            549,
            30,
            28
          ]
        },
        {
          "frame": 35,
          "actorRoi": [
            593,
            192,
            246,
            101
          ],
          "shadowRoi": [
            687,
            542,
            50,
            43
          ]
        },
        {
          "frame": 36,
          "actorRoi": [
            595,
            187,
            252,
            110
          ],
          "shadowRoi": [
            683,
            537,
            60,
            52
          ]
        },
        {
          "frame": 37,
          "actorRoi": [
            599,
            186,
            254,
            115
          ],
          "shadowRoi": [
            680,
            534,
            68,
            58
          ]
        },
        {
          "frame": 38,
          "actorRoi": [
            611,
            187,
            244,
            120
          ],
          "shadowRoi": [
            677,
            530,
            79,
            66
          ]
        },
        {
          "frame": 39,
          "actorRoi": [
            635,
            192,
            213,
            119
          ],
          "shadowRoi": [
            675,
            528,
            88,
            73
          ]
        },
        {
          "frame": 40,
          "actorRoi": [
            665,
            199,
            164,
            117
          ],
          "shadowRoi": [
            674,
            527,
            91,
            77
          ]
        },
        {
          "frame": 41,
          "actorRoi": [
            671,
            209,
            168,
            112
          ],
          "shadowRoi": [
            673,
            528,
            92,
            78
          ]
        },
        {
          "frame": 42,
          "actorRoi": [
            675,
            220,
            169,
            106
          ],
          "shadowRoi": [
            673,
            528,
            92,
            80
          ]
        },
        {
          "frame": 43,
          "actorRoi": [
            678,
            232,
            169,
            100
          ],
          "shadowRoi": [
            673,
            529,
            92,
            81
          ]
        },
        {
          "frame": 44,
          "actorRoi": [
            677,
            239,
            170,
            98
          ],
          "shadowRoi": [
            673,
            531,
            92,
            82
          ]
        },
        {
          "frame": 45,
          "actorRoi": [
            672,
            247,
            176,
            95
          ],
          "shadowRoi": [
            674,
            533,
            90,
            82
          ]
        },
        {
          "frame": 46,
          "actorRoi": [
            665,
            251,
            185,
            97
          ],
          "shadowRoi": [
            673,
            535,
            91,
            84
          ]
        },
        {
          "frame": 47,
          "actorRoi": [
            658,
            250,
            190,
            103
          ],
          "shadowRoi": [
            674,
            538,
            89,
            85
          ]
        },
        {
          "frame": 48,
          "actorRoi": [
            652,
            246,
            189,
            113
          ],
          "shadowRoi": [
            674,
            541,
            89,
            85
          ]
        },
        {
          "frame": 49,
          "actorRoi": [
            646,
            240,
            187,
            123
          ],
          "shadowRoi": [
            576,
            445,
            186,
            183
          ]
        },
        {
          "frame": 50,
          "actorRoi": [
            638,
            239,
            187,
            128
          ],
          "shadowRoi": [
            556,
            434,
            204,
            196
          ]
        },
        {
          "frame": 51,
          "actorRoi": [
            628,
            242,
            194,
            129
          ],
          "shadowRoi": [
            538,
            430,
            220,
            205
          ]
        },
        {
          "frame": 52,
          "actorRoi": [
            617,
            251,
            204,
            122
          ],
          "shadowRoi": [
            522,
            430,
            238,
            212
          ]
        },
        {
          "frame": 53,
          "actorRoi": [
            608,
            260,
            210,
            114
          ],
          "shadowRoi": [
            514,
            430,
            245,
            218
          ]
        },
        {
          "frame": 54,
          "actorRoi": [
            599,
            267,
            209,
            111
          ],
          "shadowRoi": [
            504,
            433,
            250,
            222
          ]
        },
        {
          "frame": 55,
          "actorRoi": [
            591,
            267,
            202,
            112
          ],
          "shadowRoi": [
            489,
            424,
            244,
            229
          ]
        },
        {
          "frame": 56,
          "actorRoi": [
            582,
            267,
            199,
            120
          ],
          "shadowRoi": [
            471,
            420,
            256,
            250
          ]
        },
        {
          "frame": 57,
          "actorRoi": [
            566,
            266,
            209,
            122
          ],
          "shadowRoi": [
            452,
            418,
            274,
            259
          ]
        },
        {
          "frame": 58,
          "actorRoi": [
            554,
            265,
            218,
            119
          ],
          "shadowRoi": [
            442,
            418,
            277,
            264
          ]
        },
        {
          "frame": 59,
          "actorRoi": [
            549,
            265,
            220,
            121
          ],
          "shadowRoi": [
            437,
            418,
            274,
            268
          ]
        }
      ],
      "l2_role2": [
        {
          "frame": 0,
          "actorRoi": [
            409,
            295,
            154,
            65
          ],
          "shadowRoi": [
            410,
            392,
            105,
            109
          ]
        },
        {
          "frame": 1,
          "actorRoi": [
            414,
            291,
            153,
            70
          ],
          "shadowRoi": [
            409,
            392,
            108,
            109
          ]
        },
        {
          "frame": 2,
          "actorRoi": [
            421,
            290,
            151,
            70
          ],
          "shadowRoi": [
            409,
            393,
            110,
            108
          ]
        },
        {
          "frame": 3,
          "actorRoi": [
            426,
            292,
            152,
            61
          ],
          "shadowRoi": [
            412,
            393,
            115,
            108
          ]
        },
        {
          "frame": 4,
          "actorRoi": [
            433,
            297,
            151,
            53
          ],
          "shadowRoi": [
            413,
            393,
            122,
            108
          ]
        },
        {
          "frame": 5,
          "actorRoi": [
            439,
            297,
            151,
            54
          ],
          "shadowRoi": [
            412,
            394,
            131,
            106
          ]
        },
        {
          "frame": 6,
          "actorRoi": [
            444,
            297,
            154,
            58
          ],
          "shadowRoi": [
            409,
            394,
            147,
            105
          ]
        },
        {
          "frame": 7,
          "actorRoi": [
            450,
            297,
            155,
            60
          ],
          "shadowRoi": [
            419,
            397,
            147,
            101
          ]
        },
        {
          "frame": 8,
          "actorRoi": [
            457,
            298,
            155,
            59
          ],
          "shadowRoi": [
            427,
            405,
            147,
            92
          ]
        },
        {
          "frame": 9,
          "actorRoi": [
            466,
            298,
            153,
            56
          ],
          "shadowRoi": [
            431,
            415,
            150,
            80
          ]
        },
        {
          "frame": 10,
          "actorRoi": [
            476,
            299,
            150,
            54
          ],
          "shadowRoi": [
            432,
            413,
            162,
            80
          ]
        },
        {
          "frame": 11,
          "actorRoi": [
            486,
            292,
            148,
            61
          ],
          "shadowRoi": [
            433,
            410,
            166,
            78
          ]
        },
        {
          "frame": 12,
          "actorRoi": [
            492,
            286,
            149,
            68
          ],
          "shadowRoi": [
            434,
            409,
            166,
            75
          ]
        },
        {
          "frame": 13,
          "actorRoi": [
            500,
            281,
            148,
            77
          ],
          "shadowRoi": [
            435,
            410,
            169,
            72
          ]
        },
        {
          "frame": 14,
          "actorRoi": [
            507,
            280,
            147,
            80
          ],
          "shadowRoi": [
            438,
            410,
            170,
            71
          ]
        },
        {
          "frame": 15,
          "actorRoi": [
            515,
            284,
            146,
            73
          ],
          "shadowRoi": [
            446,
            410,
            173,
            68
          ]
        },
        {
          "frame": 16,
          "actorRoi": [
            523,
            294,
            144,
            62
          ],
          "shadowRoi": [
            450,
            407,
            176,
            71
          ]
        },
        {
          "frame": 17,
          "actorRoi": [
            534,
            305,
            138,
            51
          ],
          "shadowRoi": [
            463,
            407,
            170,
            69
          ]
        },
        {
          "frame": 18,
          "actorRoi": [
            538,
            305,
            140,
            62
          ],
          "shadowRoi": [
            480,
            407,
            157,
            63
          ]
        },
        {
          "frame": 19,
          "actorRoi": [
            545,
            304,
            139,
            72
          ],
          "shadowRoi": [
            533,
            407,
            107,
            44
          ]
        },
        {
          "frame": 20,
          "actorRoi": [
            554,
            302,
            136,
            79
          ],
          "shadowRoi": [
            541,
            407,
            101,
            44
          ]
        },
        {
          "frame": 21,
          "actorRoi": [
            563,
            298,
            133,
            83
          ],
          "shadowRoi": [
            543,
            408,
            103,
            43
          ]
        },
        {
          "frame": 22,
          "actorRoi": [
            571,
            293,
            131,
            85
          ],
          "shadowRoi": [
            547,
            410,
            101,
            40
          ]
        },
        {
          "frame": 23,
          "actorRoi": [
            577,
            290,
            130,
            82
          ],
          "shadowRoi": [
            549,
            410,
            97,
            36
          ]
        },
        {
          "frame": 24,
          "actorRoi": [
            584,
            287,
            129,
            76
          ],
          "shadowRoi": [
            552,
            411,
            86,
            31
          ]
        },
        {
          "frame": 25,
          "actorRoi": [
            591,
            285,
            129,
            68
          ],
          "shadowRoi": [
            557,
            413,
            37,
            26
          ]
        },
        {
          "frame": 26,
          "actorRoi": [
            597,
            283,
            128,
            64
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 27,
          "actorRoi": [
            600,
            281,
            131,
            63
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 28,
          "actorRoi": [
            604,
            279,
            132,
            65
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 29,
          "actorRoi": [
            606,
            280,
            136,
            65
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 30,
          "actorRoi": [
            609,
            280,
            139,
            61
          ],
          "shadowRoi": [
            0,
            0,
            2,
            2
          ]
        },
        {
          "frame": 31,
          "actorRoi": [
            614,
            278,
            140,
            60
          ],
          "shadowRoi": [
            670,
            447,
            30,
            29
          ]
        },
        {
          "frame": 32,
          "actorRoi": [
            619,
            278,
            139,
            54
          ],
          "shadowRoi": [
            667,
            445,
            38,
            36
          ]
        },
        {
          "frame": 33,
          "actorRoi": [
            625,
            277,
            137,
            52
          ],
          "shadowRoi": [
            664,
            442,
            48,
            43
          ]
        },
        {
          "frame": 34,
          "actorRoi": [
            630,
            278,
            137,
            52
          ],
          "shadowRoi": [
            663,
            441,
            52,
            46
          ]
        },
        {
          "frame": 35,
          "actorRoi": [
            634,
            273,
            137,
            58
          ],
          "shadowRoi": [
            662,
            440,
            57,
            49
          ]
        },
        {
          "frame": 36,
          "actorRoi": [
            635,
            268,
            140,
            65
          ],
          "shadowRoi": [
            662,
            439,
            60,
            52
          ]
        },
        {
          "frame": 37,
          "actorRoi": [
            637,
            263,
            140,
            72
          ],
          "shadowRoi": [
            662,
            438,
            63,
            54
          ]
        },
        {
          "frame": 38,
          "actorRoi": [
            643,
            260,
            136,
            78
          ],
          "shadowRoi": [
            662,
            438,
            65,
            54
          ]
        },
        {
          "frame": 39,
          "actorRoi": [
            656,
            259,
            117,
            81
          ],
          "shadowRoi": [
            662,
            438,
            70,
            57
          ]
        },
        {
          "frame": 40,
          "actorRoi": [
            672,
            261,
            94,
            83
          ],
          "shadowRoi": [
            662,
            438,
            70,
            58
          ]
        },
        {
          "frame": 41,
          "actorRoi": [
            676,
            265,
            96,
            85
          ],
          "shadowRoi": [
            662,
            438,
            70,
            59
          ]
        },
        {
          "frame": 42,
          "actorRoi": [
            679,
            271,
            95,
            83
          ],
          "shadowRoi": [
            662,
            438,
            70,
            61
          ]
        },
        {
          "frame": 43,
          "actorRoi": [
            680,
            279,
            93,
            79
          ],
          "shadowRoi": [
            662,
            439,
            70,
            61
          ]
        },
        {
          "frame": 44,
          "actorRoi": [
            679,
            286,
            94,
            78
          ],
          "shadowRoi": [
            663,
            441,
            69,
            62
          ]
        },
        {
          "frame": 45,
          "actorRoi": [
            677,
            293,
            96,
            76
          ],
          "shadowRoi": [
            664,
            442,
            65,
            64
          ]
        },
        {
          "frame": 46,
          "actorRoi": [
            672,
            298,
            101,
            74
          ],
          "shadowRoi": [
            666,
            445,
            61,
            64
          ]
        },
        {
          "frame": 47,
          "actorRoi": [
            669,
            301,
            102,
            74
          ],
          "shadowRoi": [
            668,
            448,
            58,
            64
          ]
        },
        {
          "frame": 48,
          "actorRoi": [
            666,
            303,
            101,
            77
          ],
          "shadowRoi": [
            669,
            451,
            56,
            64
          ]
        },
        {
          "frame": 49,
          "actorRoi": [
            664,
            305,
            98,
            80
          ],
          "shadowRoi": [
            625,
            421,
            99,
            97
          ]
        },
        {
          "frame": 50,
          "actorRoi": [
            660,
            308,
            97,
            83
          ],
          "shadowRoi": [
            614,
            414,
            109,
            108
          ]
        },
        {
          "frame": 51,
          "actorRoi": [
            655,
            312,
            99,
            83
          ],
          "shadowRoi": [
            606,
            413,
            117,
            112
          ]
        },
        {
          "frame": 52,
          "actorRoi": [
            649,
            318,
            105,
            81
          ],
          "shadowRoi": [
            598,
            412,
            124,
            116
          ]
        },
        {
          "frame": 53,
          "actorRoi": [
            645,
            324,
            107,
            78
          ],
          "shadowRoi": [
            595,
            413,
            127,
            120
          ]
        },
        {
          "frame": 54,
          "actorRoi": [
            640,
            336,
            106,
            71
          ],
          "shadowRoi": [
            593,
            416,
            127,
            123
          ]
        },
        {
          "frame": 55,
          "actorRoi": [
            637,
            348,
            101,
            64
          ],
          "shadowRoi": [
            584,
            419,
            126,
            119
          ]
        },
        {
          "frame": 56,
          "actorRoi": [
            633,
            350,
            99,
            65
          ],
          "shadowRoi": [
            576,
            417,
            130,
            129
          ]
        },
        {
          "frame": 57,
          "actorRoi": [
            628,
            355,
            100,
            63
          ],
          "shadowRoi": [
            573,
            419,
            133,
            134
          ]
        },
        {
          "frame": 58,
          "actorRoi": [
            622,
            354,
            105,
            67
          ],
          "shadowRoi": [
            571,
            421,
            131,
            136
          ]
        },
        {
          "frame": 59,
          "actorRoi": [
            618,
            346,
            107,
            76
          ],
          "shadowRoi": [
            570,
            422,
            129,
            138
          ]
        }
      ],
      "l2_g1_carrier": [
        {
          "frame": 0,
          "actorRoi": [
            780,
            300,
            84,
            41
          ],
          "shadowRoi": [
            693,
            311,
            150,
            149
          ]
        },
        {
          "frame": 1,
          "actorRoi": [
            776,
            307,
            86,
            36
          ],
          "shadowRoi": [
            690,
            312,
            148,
            154
          ]
        },
        {
          "frame": 2,
          "actorRoi": [
            772,
            309,
            85,
            38
          ],
          "shadowRoi": [
            689,
            317,
            141,
            156
          ]
        },
        {
          "frame": 3,
          "actorRoi": [
            771,
            304,
            79,
            46
          ],
          "shadowRoi": [
            688,
            426,
            126,
            51
          ]
        },
        {
          "frame": 4,
          "actorRoi": [
            767,
            298,
            75,
            55
          ],
          "shadowRoi": [
            686,
            427,
            116,
            56
          ]
        },
        {
          "frame": 5,
          "actorRoi": [
            761,
            295,
            75,
            62
          ],
          "shadowRoi": [
            680,
            428,
            52,
            60
          ]
        },
        {
          "frame": 6,
          "actorRoi": [
            754,
            295,
            77,
            65
          ],
          "shadowRoi": [
            675,
            429,
            57,
            62
          ]
        },
        {
          "frame": 7,
          "actorRoi": [
            747,
            297,
            80,
            68
          ],
          "shadowRoi": [
            669,
            432,
            63,
            63
          ]
        },
        {
          "frame": 8,
          "actorRoi": [
            738,
            303,
            85,
            67
          ],
          "shadowRoi": [
            664,
            433,
            68,
            65
          ]
        },
        {
          "frame": 9,
          "actorRoi": [
            730,
            312,
            87,
            63
          ],
          "shadowRoi": [
            663,
            436,
            69,
            65
          ]
        },
        {
          "frame": 10,
          "actorRoi": [
            723,
            324,
            91,
            57
          ],
          "shadowRoi": [
            664,
            438,
            68,
            66
          ]
        },
        {
          "frame": 11,
          "actorRoi": [
            717,
            332,
            95,
            54
          ],
          "shadowRoi": [
            663,
            440,
            69,
            66
          ]
        },
        {
          "frame": 12,
          "actorRoi": [
            711,
            337,
            98,
            55
          ],
          "shadowRoi": [
            665,
            442,
            67,
            67
          ]
        },
        {
          "frame": 13,
          "actorRoi": [
            703,
            345,
            101,
            52
          ],
          "shadowRoi": [
            665,
            444,
            67,
            67
          ]
        },
        {
          "frame": 14,
          "actorRoi": [
            694,
            354,
            105,
            48
          ],
          "shadowRoi": [
            666,
            446,
            66,
            67
          ]
        },
        {
          "frame": 15,
          "actorRoi": [
            686,
            362,
            108,
            44
          ],
          "shadowRoi": [
            668,
            448,
            64,
            67
          ]
        },
        {
          "frame": 16,
          "actorRoi": [
            678,
            364,
            110,
            46
          ],
          "shadowRoi": [
            671,
            451,
            60,
            62
          ]
        },
        {
          "frame": 17,
          "actorRoi": [
            669,
            362,
            113,
            51
          ],
          "shadowRoi": [
            672,
            453,
            55,
            58
          ]
        },
        {
          "frame": 18,
          "actorRoi": [
            660,
            360,
            115,
            55
          ],
          "shadowRoi": [
            673,
            454,
            53,
            54
          ]
        },
        {
          "frame": 19,
          "actorRoi": [
            652,
            359,
            114,
            58
          ],
          "shadowRoi": [
            623,
            421,
            102,
            85
          ]
        },
        {
          "frame": 20,
          "actorRoi": [
            644,
            359,
            114,
            59
          ],
          "shadowRoi": [
            614,
            417,
            110,
            87
          ]
        },
        {
          "frame": 21,
          "actorRoi": [
            637,
            362,
            115,
            57
          ],
          "shadowRoi": [
            606,
            415,
            116,
            87
          ]
        },
        {
          "frame": 22,
          "actorRoi": [
            629,
            366,
            118,
            53
          ],
          "shadowRoi": [
            600,
            413,
            117,
            87
          ]
        },
        {
          "frame": 23,
          "actorRoi": [
            622,
            373,
            120,
            46
          ],
          "shadowRoi": [
            596,
            412,
            121,
            89
          ]
        },
        {
          "frame": 24,
          "actorRoi": [
            615,
            364,
            122,
            55
          ],
          "shadowRoi": [
            592,
            416,
            122,
            84
          ]
        },
        {
          "frame": 25,
          "actorRoi": [
            608,
            359,
            123,
            64
          ],
          "shadowRoi": [
            582,
            414,
            129,
            85
          ]
        },
        {
          "frame": 26,
          "actorRoi": [
            601,
            358,
            123,
            66
          ],
          "shadowRoi": [
            578,
            412,
            129,
            86
          ]
        },
        {
          "frame": 27,
          "actorRoi": [
            595,
            360,
            123,
            63
          ],
          "shadowRoi": [
            572,
            412,
            100,
            62
          ]
        },
        {
          "frame": 28,
          "actorRoi": [
            589,
            366,
            124,
            58
          ],
          "shadowRoi": [
            569,
            412,
            98,
            61
          ]
        },
        {
          "frame": 29,
          "actorRoi": [
            584,
            374,
            126,
            53
          ],
          "shadowRoi": [
            568,
            412,
            93,
            63
          ]
        },
        {
          "frame": 30,
          "actorRoi": [
            579,
            375,
            128,
            55
          ],
          "shadowRoi": [
            568,
            412,
            92,
            64
          ]
        },
        {
          "frame": 31,
          "actorRoi": [
            573,
            374,
            129,
            60
          ],
          "shadowRoi": [
            567,
            412,
            95,
            66
          ]
        },
        {
          "frame": 32,
          "actorRoi": [
            568,
            375,
            130,
            62
          ],
          "shadowRoi": [
            546,
            412,
            124,
            66
          ]
        },
        {
          "frame": 33,
          "actorRoi": [
            563,
            379,
            131,
            60
          ],
          "shadowRoi": [
            546,
            412,
            132,
            67
          ]
        },
        {
          "frame": 34,
          "actorRoi": [
            558,
            384,
            133,
            57
          ],
          "shadowRoi": [
            538,
            412,
            139,
            69
          ]
        },
        {
          "frame": 35,
          "actorRoi": [
            554,
            388,
            133,
            54
          ],
          "shadowRoi": [
            531,
            412,
            145,
            69
          ]
        },
        {
          "frame": 36,
          "actorRoi": [
            551,
            392,
            132,
            51
          ],
          "shadowRoi": [
            527,
            412,
            148,
            71
          ]
        },
        {
          "frame": 37,
          "actorRoi": [
            548,
            389,
            132,
            55
          ],
          "shadowRoi": [
            526,
            412,
            147,
            71
          ]
        },
        {
          "frame": 38,
          "actorRoi": [
            546,
            386,
            132,
            58
          ],
          "shadowRoi": [
            522,
            413,
            151,
            70
          ]
        },
        {
          "frame": 39,
          "actorRoi": [
            546,
            385,
            131,
            60
          ],
          "shadowRoi": [
            520,
            413,
            154,
            69
          ]
        },
        {
          "frame": 40,
          "actorRoi": [
            545,
            387,
            132,
            56
          ],
          "shadowRoi": [
            520,
            413,
            153,
            70
          ]
        },
        {
          "frame": 41,
          "actorRoi": [
            544,
            391,
            132,
            51
          ],
          "shadowRoi": [
            517,
            414,
            155,
            70
          ]
        },
        {
          "frame": 42,
          "actorRoi": [
            541,
            392,
            133,
            50
          ],
          "shadowRoi": [
            512,
            414,
            158,
            70
          ]
        },
        {
          "frame": 43,
          "actorRoi": [
            538,
            387,
            131,
            55
          ],
          "shadowRoi": [
            508,
            415,
            154,
            67
          ]
        },
        {
          "frame": 44,
          "actorRoi": [
            538,
            379,
            125,
            63
          ],
          "shadowRoi": [
            510,
            417,
            143,
            63
          ]
        },
        {
          "frame": 45,
          "actorRoi": [
            543,
            368,
            106,
            74
          ],
          "shadowRoi": [
            489,
            416,
            149,
            66
          ]
        },
        {
          "frame": 46,
          "actorRoi": [
            531,
            354,
            101,
            88
          ],
          "shadowRoi": [
            479,
            414,
            142,
            72
          ]
        },
        {
          "frame": 47,
          "actorRoi": [
            529,
            342,
            99,
            100
          ],
          "shadowRoi": [
            482,
            412,
            133,
            63
          ]
        },
        {
          "frame": 48,
          "actorRoi": [
            538,
            328,
            81,
            114
          ],
          "shadowRoi": [
            496,
            412,
            114,
            55
          ]
        },
        {
          "frame": 49,
          "actorRoi": [
            548,
            312,
            66,
            130
          ],
          "shadowRoi": [
            498,
            410,
            114,
            49
          ]
        },
        {
          "frame": 50,
          "actorRoi": [
            554,
            297,
            62,
            145
          ],
          "shadowRoi": [
            498,
            401,
            114,
            58
          ]
        },
        {
          "frame": 51,
          "actorRoi": [
            556,
            288,
            66,
            154
          ],
          "shadowRoi": [
            501,
            392,
            111,
            67
          ]
        },
        {
          "frame": 52,
          "actorRoi": [
            554,
            282,
            77,
            160
          ],
          "shadowRoi": [
            503,
            383,
            109,
            77
          ]
        },
        {
          "frame": 53,
          "actorRoi": [
            550,
            273,
            90,
            169
          ],
          "shadowRoi": [
            500,
            374,
            112,
            86
          ]
        },
        {
          "frame": 54,
          "actorRoi": [
            551,
            266,
            94,
            176
          ],
          "shadowRoi": [
            497,
            367,
            116,
            93
          ]
        },
        {
          "frame": 55,
          "actorRoi": [
            555,
            261,
            90,
            181
          ],
          "shadowRoi": [
            496,
            364,
            120,
            96
          ]
        },
        {
          "frame": 56,
          "actorRoi": [
            559,
            256,
            85,
            186
          ],
          "shadowRoi": [
            496,
            361,
            121,
            99
          ]
        },
        {
          "frame": 57,
          "actorRoi": [
            561,
            252,
            84,
            190
          ],
          "shadowRoi": [
            496,
            360,
            123,
            100
          ]
        },
        {
          "frame": 58,
          "actorRoi": [
            560,
            254,
            87,
            188
          ],
          "shadowRoi": [
            496,
            359,
            124,
            101
          ]
        },
        {
          "frame": 59,
          "actorRoi": [
            561,
            254,
            92,
            188
          ],
          "shadowRoi": [
            496,
            359,
            125,
            101
          ]
        }
      ]
    }
  }
};
