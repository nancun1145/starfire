/* Starfire M6b Living Harbor 4-Camera Config (derived from locked M5c + E7 + M6-L4 manifests) */
window.__M6B_CONFIG__ = {
  "schema": "starfire.harbor.m6b.config.v1",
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
    "e7PackBase": "../packs_e7/",
    "l4Base": "../../exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/"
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
  }
};
