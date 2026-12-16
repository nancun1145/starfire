/* Starfire M5b Unified Harbor Config (generated from locked M5/M4b/W2b/W3/W3b metadata) */
window.__M5B_CONFIG__ = {
  "schema": "starfire.harbor.m5b.config.v1",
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
    "w3bBase": "../../exp_weathering_w3b/exchange/weathering_w3b_v1/"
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
  ]
};
