/**
 * Experiment D1/D2/D3 · Pure Read-Only Visual-State Resolver & Legacy Bug Comparator
 * UMD module: works in both Node.js and browser.
 *
 * Guarantees:
 *   1. Strictly read-only: NEVER mutates snapshot, state, or dispatches sim actions.
 *   2. Deterministic: identical snapshot always yields identical visual plan.
 *   3. Zero-spoiler: never surfaces unbuilt/unlocked-missing building names in player UI.
 *   4. Separates Sim Release (V3.2) from Snapshot Schema (3.0.0), and separates
 *      camera/view state from simulation state.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_D_RESOLVER = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const ART_ZONE_IDS = ['quarry', 'farm', 'center', 'industry', 'river', 'wonder_bronze'];
  const UNCOVERED_ZONE_IDS = ['academy', 'wonder_stone', 'wonder_iron'];
  const ALL_V3_ZONE_IDS = [...ART_ZONE_IDS, ...UNCOVERED_ZONE_IDS];

  // Legacy world_manager.js:159-165 & 244-266 boolean triggers (for explicit failure comparison)
  const LEGACY_BUILDING_TRIGGERS = {
    center: ['housing', 'mansion', 'market', 'treasury_bank', 'sun_temple'],
    farm: ['farm', 'granary', 'pasture', 'irrigation'],
    industry: ['lumber_camp', 'workshop', 'smelter', 'weaver'],
    quarry: ['quarry_pit', 'metal_mine'],
    river: ['hunting_camp', 'harbor_wharf', 'fortress']
  };

  // L2 zone metadata (matches scene_manifest.json & stages_manifest.json exactly)
  const LAYER_ASSETS = {
    baseWild: 'assets_ro/assets/scenes_e/bronze_land/base_wild.webp',
    baseWildDepth: 'assets_ro/assets/scenes_e/bronze_land/base_wild_depth.png',
    baseWildEmissive: 'assets_ro/assets/scenes_e/bronze_land/base_wild_emissive.webp',
    skyClouds: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/sky_clouds_tile.webp',
    farMountains: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/far_mountains_plane1.webp',
    cutoutMasksS2: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/mid_cutout_masks.webp',
    cutoutWonderS2: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/mid_cutout_wonder.webp',
    cutoutMasksS1: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/mid_cutout_stage1_masks.webp',
    l2ObjectId: 'assets_ro/exp_concept_proxy/assets/l2/l2_object_id.png',
    l3New35mm: 'assets_ro/exp_ai_pipeline/exp1_l2_to_l3/l3_coherent_nb3.png',
    l3NewObjectId: 'assets_ro/exp_ai_pipeline/exp1_l2_to_l3/l3_object_id.png',
    l3NewDepth: 'assets_ro/exp_ai_pipeline/exp1_l2_to_l3/l3_depth_3d.png',
    l3Old29mmClean: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp',
    zones: {
      quarry: {
        zOrder: 1,
        s1: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_quarry_s1.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_quarry_s1_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_quarry_s1_emissive.webp',
          rect: { x: 13, y: 163, w: 248, h: 115 },
          hotspot: { u: 0.108, v: 0.285, r: 0.10 },
          label: '露天初矿'
        },
        s2: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land/zone_quarry.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land/zone_quarry_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land/zone_quarry_emissive.webp',
          rect: { x: 0, y: 115, w: 364, h: 186 },
          hotspot: { u: 0.13, v: 0.275, r: 0.12 },
          label: '矿崖采场'
        }
      },
      farm: {
        zOrder: 1,
        s1: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_farm_s1.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_farm_s1_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_farm_s1_emissive.webp',
          rect: { x: 573, y: 270, w: 466, h: 140 },
          hotspot: { u: 0.60, v: 0.448, r: 0.12 },
          label: '初垦梯田'
        },
        s2: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land/zone_farm.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land/zone_farm_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land/zone_farm_emissive.webp',
          rect: { x: 569, y: 269, w: 480, h: 160 },
          hotspot: { u: 0.615, v: 0.46, r: 0.125 },
          label: '灌溉良田'
        }
      },
      center: {
        zOrder: 2,
        s1: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_center_s1.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_center_s1_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_center_s1_emissive.webp',
          rect: { x: 404, y: 121, w: 585, h: 192 },
          hotspot: { u: 0.515, v: 0.235, r: 0.15 },
          label: '高台木寨'
        },
        s2: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land/zone_center.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land/zone_center_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land/zone_center_emissive.webp',
          rect: { x: 374, y: 59, w: 646, h: 297 },
          hotspot: { u: 0.505, v: 0.255, r: 0.17 },
          label: '城邦中心'
        }
      },
      industry: {
        zOrder: 3,
        s1: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1_emissive.webp',
          rect: { x: 192, y: 367, w: 267, h: 125 },
          hotspot: { u: 0.245, v: 0.56, r: 0.11 },
          label: '土窑冶营'
        },
        s2: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/l2_industry_clean_people.webp',
          albedoRawBakedPeople: 'assets_ro/assets/scenes_e/bronze_land/zone_industry.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land/zone_industry_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land/zone_industry_emissive.webp',
          rect: { x: 74, y: 312, w: 566, h: 257 },
          hotspot: { u: 0.255, v: 0.56, r: 0.145 },
          label: '青铜铸坊'
        }
      },
      river: {
        zOrder: 4,
        s1: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1_emissive.webp',
          water: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1_water.webp',
          rect: { x: 616, y: 447, w: 317, h: 176 },
          hotspot: { u: 0.575, v: 0.70, r: 0.13 },
          label: '早期易物渡口'
        },
        s2: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/l2_river_clean_people.webp',
          albedoRawBakedPeople: 'assets_ro/assets/scenes_e/bronze_land/zone_river.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land/zone_river_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land/zone_river_emissive.webp',
          water: 'assets_ro/assets/scenes_e/bronze_land/zone_river_water.webp',
          rect: { x: 280, y: 258, w: 958, h: 498 },
          hotspot: { u: 0.56, v: 0.735, r: 0.19 },
          label: '河港走廊'
        }
      },
      wonder_bronze: {
        zOrder: 5,
        requiresZone: 'center',
        requiresCenterStage: 2,
        replacesCenterCutoutRect: [0.405, 0.05, 0.597, 0.2],
        s1: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_wonder_bronze_s1.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_wonder_bronze_s1_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land_cinema_exp/stages/zone_wonder_bronze_s1_emissive.webp',
          rect: { x: 526, y: 33, w: 292, h: 162 },
          hotspot: { u: 0.495, v: 0.155, r: 0.10 },
          label: '青铜奇观施工中（试验用太阳塔基建层）'
        },
        s2: {
          albedo: 'assets_ro/assets/scenes_e/bronze_land/zone_wonder_bronze.webp',
          depth: 'assets_ro/assets/scenes_e/bronze_land/zone_wonder_bronze_depth.png',
          emissive: 'assets_ro/assets/scenes_e/bronze_land/zone_wonder_bronze_emissive.webp',
          rect: { x: 525, y: 45, w: 292, h: 176 },
          hotspot: { u: 0.485, v: 0.165, r: 0.10 },
          label: '青铜奇观完工（试验用太阳阶梯塔；模拟定义为通海大灯塔）'
        }
      }
    }
  };

  const VALID_LAND_HABITATS = new Set(['valley', 'coastal', 'highland', 'savanna', 'taiga', 'desert', 'land']);

  function validateSnapshot(snap) {
    const missing = [];
    if (!snap || typeof snap !== 'object') {
      return { ok: false, missing: ['<snapshot root object>'] };
    }
    const reqFields = [
      ['schemaVersion', v => typeof v === 'string' && v.length > 0],
      ['era', v => typeof v === 'number' && isFinite(v)],
      ['habitat', v => typeof v === 'string' && v.length > 0],
      ['isAquatic', v => typeof v === 'boolean'],
      ['unlockedZones', v => Array.isArray(v)],
      ['zoneStages', v => v && typeof v === 'object' && !Array.isArray(v)],
      ['zoneProgress', v => v && typeof v === 'object' && !Array.isArray(v)],
      ['zoneEraStyle', v => v && typeof v === 'object' && !Array.isArray(v)],
      ['buildingTiers', v => v && typeof v === 'object' && !Array.isArray(v)],
      ['wonderStages', v => v && typeof v === 'object' && !Array.isArray(v)]
    ];
    for (const [k, check] of reqFields) {
      if (!check(snap[k])) missing.push(k);
    }
    return { ok: missing.length === 0, missing };
  }

  /**
   * Main D1 Resolver: pure function snapshot -> deterministic visual plan.
   * options:
   *   - allowRawMatrixStress: if true, allows rendering center<2 + wonder>0 raw stress overlay ONLY when explicitly requested in Art Stress mode (default: false -> safe fallback!)
   *   - allowEra1S1Preview: if true, allows inspecting Era 1 S0/S1 on bronze_land wild canvas (default: false -> strict guard!)
   *   - useRawBakedPeople: if true, uses raw zone_river/zone_industry instead of clean_people variants (default: false)
   */
  function resolveVisualPlan(snapshot, options) {
    const opts = options || {};
    const val = validateSnapshot(snapshot);
    const warnings = [];
    const conflicts = [];
    const forbiddenAccessories = [];

    const emptyZonePlan = (id) => ({
      id,
      unlocked: false,
      simStage: 0,
      simProgress: 0,
      simEraStyle: 0,
      renderedStage: 0,
      assetKey: null,
      rect: null,
      zOrder: LAYER_ASSETS.zones[id] ? LAYER_ASSETS.zones[id].zOrder : null,
      status: 'SAFE_FALLBACK',
      interactionEligible: false,
      playerLabel: null, // zero-spoiler: null when hidden/locked!
      debugReason: '快照无效或未受支持，拒绝加载满建画层',
      artGap: null
    });

    const basePlan = {
      resolverVersion: 'D1-1.0',
      snapshotSchemaVersion: snapshot && snapshot.schemaVersion ? snapshot.schemaVersion : null,
      sceneGuard: {
        status: 'OK',
        canRenderStyleEBronzeLand: false,
        reason: ''
      },
      backdrop: {
        drawStyleEBaseWild: false,
        baseAsset: null,
        fallbackBanner: null
      },
      zones: {},
      uncoveredZones: {},
      l3Harbor: {
        allowed: false,
        mode: 'BLOCKED_SAFE_FALLBACK',
        camera: null,
        asset: null,
        playerHint: null, // zero-spoiler!
        debugReason: '',
        blockedLeaks: [],
        dockCargoTaskStatus: 'FORBIDDEN'
      },
      cutouts: {
        quarryS1: 0, quarryS2: 0,
        centerS1: 0, centerS2: 0,
        wonderS1: 0, wonderS2: 0,
        replacesCenterCutoutRect: LAYER_ASSETS.zones.wonder_bronze.replacesCenterCutoutRect
      },
      hotspots: [],
      warnings,
      conflicts,
      forbiddenAccessories
    };

    for (const zid of ART_ZONE_IDS) basePlan.zones[zid] = emptyZonePlan(zid);
    for (const uid of UNCOVERED_ZONE_IDS) {
      basePlan.uncoveredZones[uid] = {
        id: uid,
        simStage: 0,
        simProgress: 0,
        wonderStage: uid === 'wonder_stone' ? 0 : (uid === 'wonder_iron' ? 0 : null),
        coverage: 'UNCOVERED_V3_ONLY',
        artSlotUsed: null,
        fallback: '仅在只读数据摘要显示；不占用 bronze_land 的 6 个画槽。'
      };
    }

    // --- 1. Malformed JSON Guard ---
    if (!val.ok) {
      basePlan.sceneGuard = {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: `快照缺少必需字段: ${val.missing.join(', ')}。默认不加载满建画面。`
      };
      basePlan.backdrop.fallbackBanner = `安全回退 · 快照缺字段 (${val.missing.join(', ')})`;
      basePlan.l3Harbor.debugReason = basePlan.sceneGuard.reason;
      warnings.push(basePlan.sceneGuard.reason);
      return basePlan;
    }

    // Populate uncovered zones from valid snapshot first
    const zs = snapshot.zoneStages;
    const zp = snapshot.zoneProgress;
    const zes = snapshot.zoneEraStyle;
    const bt = snapshot.buildingTiers;
    const ws = snapshot.wonderStages;
    const unlockedSet = new Set(snapshot.unlockedZones);

    for (const uid of UNCOVERED_ZONE_IDS) {
      basePlan.uncoveredZones[uid] = {
        id: uid,
        unlocked: unlockedSet.has(uid),
        simStage: Number(zs[uid]) || 0,
        simProgress: Number(zp[uid]) || 0,
        wonderStage: uid === 'wonder_stone' ? (Number(ws.stone) || 0) : (uid === 'wonder_iron' ? (Number(ws.iron) || 0) : null),
        coverage: 'UNCOVERED_V3_ONLY',
        artSlotUsed: null,
        fallback: 'V3 独有区位/奇观，当前 bronze_land 画稿未覆盖，单列管理且绝不借用其他槽位。'
      };
    }

    // --- 2. Habitat / Aquatic Guard ---
    if (snapshot.isAquatic === true || !VALID_LAND_HABITATS.has(snapshot.habitat)) {
      basePlan.sceneGuard = {
        status: 'FALLBACK_UNSUPPORTED_HABITAT',
        canRenderStyleEBronzeLand: false,
        reason: `当前生态为 habitat="${snapshot.habitat}", isAquatic=${Boolean(snapshot.isAquatic)}；bronze_land 仅支持非水栖陆地青铜，拒绝加载陆地满建画面。`
      };
      basePlan.backdrop.fallbackBanner = `安全回退 · 生态不匹配 (${snapshot.habitat}${snapshot.isAquatic ? ' / 水栖' : ''})`;
      basePlan.l3Harbor.debugReason = basePlan.sceneGuard.reason;
      warnings.push(basePlan.sceneGuard.reason);
      return basePlan;
    }

    // --- 3. Era Style Guard ---
    const isEra2 = snapshot.era === 2;
    const isEra1Preview = snapshot.era === 1 && opts.allowEra1S1Preview === true;
    if (!isEra2 && !isEra1Preview) {
      const eraNote = snapshot.era === 1
        ? 'Era 1（石器时代）暂无独立 Style E 石器厚涂画稿；严格模式下默认不套用青铜满建图（仅在显式开启早期聚落试验预览时允许查看荒野/S1 草棚）。'
        : `Era ${snapshot.era} 超出当前 bronze_land (Era 2) 画稿覆盖范围，触发安全回退。`;
      basePlan.sceneGuard = {
        status: snapshot.era === 1 ? 'FALLBACK_ERA1_NO_STONE_STYLE_E' : 'FALLBACK_UNSUPPORTED_ERA',
        canRenderStyleEBronzeLand: false,
        reason: eraNote
      };
      basePlan.backdrop.fallbackBanner = `安全回退 · Era ${snapshot.era} 无对应 Style E 资产`;
      basePlan.l3Harbor.debugReason = eraNote;
      warnings.push(eraNote);
      // Still record raw simStage for audit traceability while keeping renderedStage = 0
      for (const zid of ART_ZONE_IDS) {
        basePlan.zones[zid].unlocked = unlockedSet.has(zid);
        basePlan.zones[zid].simStage = Number(zs[zid]) || 0;
        basePlan.zones[zid].simProgress = Number(zp[zid]) || 0;
        basePlan.zones[zid].simEraStyle = Number(zes[zid]) || 0;
        basePlan.zones[zid].renderedStage = 0;
        basePlan.zones[zid].status = 'SAFE_FALLBACK';
        basePlan.zones[zid].debugReason = eraNote;
      }
      return basePlan;
    }

    // --- 4. Valid Style E Bronze Land (or explicit Era 1 S0/S1 preview) ---
    basePlan.sceneGuard = {
      status: isEra2 ? 'OK_BRONZE_LAND' : 'ERA1_BORROWED_S1_PREVIEW',
      canRenderStyleEBronzeLand: true,
      reason: isEra2 ? '陆地青铜 Era 2，允许按真实状态分层合成 bronze_land L2 画层。' : '显式开启 Era 1 试验预览：仅限荒野底图与 S1 初阶层，禁止加载青铜 S2 砖石层。'
    };
    basePlan.backdrop = {
      drawStyleEBaseWild: true,
      baseAsset: LAYER_ASSETS.baseWild,
      fallbackBanner: isEra1Preview ? 'Era 1 试验预览（借用青铜荒野底图与 S1 初阶层，严禁 S2）' : null
    };

    const maxAllowedEraStage = isEra2 ? 2 : 1;

    // Helper: presence in buildingTiers (note: tier value >= 1 means built >= 1, NOT building count!)
    const hasBld = (id) => (Number(bt[id]) || 0) >= 1;

    const hasKiln = hasBld('kiln');
    const hasSmelter = hasBld('bronze_smelter') || hasBld('blast_furnace');
    const hasHarborWharf = hasBld('harbor_wharf');
    const hasWatermill = hasBld('watermill');
    const hasBarterPost = hasBld('barter_post');

    // --- 4a. QUARRY ---
    {
      const zid = 'quarry';
      const simStage = Math.max(0, Math.min(2, Number(zs[zid]) || 0));
      const unlocked = unlockedSet.has(zid);
      const rStage = Math.min(simStage, maxAllowedEraStage);
      const meta = LAYER_ASSETS.zones[zid];
      const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
      basePlan.zones[zid] = {
        id: zid, unlocked, simStage, simProgress: Number(zp[zid]) || 0, simEraStyle: Number(zes[zid]) || 0,
        renderedStage: rStage,
        assetKey: spec ? spec.albedo : null,
        depthKey: spec ? spec.depth : null,
        emissiveKey: spec ? spec.emissive : null,
        rect: spec ? spec.rect : null,
        zOrder: meta.zOrder,
        status: rStage === simStage ? 'EXACT_MATCH' : 'SAFE_DOWNGRADE',
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (rStage === 0 ? '矿崖地层（尚未开发）' : spec.label),
        debugReason: rStage === 0 ? (unlocked ? '已解锁但0建筑，保留荒野山崖' : '未解锁，保留荒野山崖') : `按 zoneStages.quarry=${simStage} 渲染 S${rStage}`,
        artGap: null
      };
      if (rStage === 1) basePlan.cutouts.quarryS1 = 1;
      if (rStage === 2) basePlan.cutouts.quarryS2 = 1;
    }

    // --- 4b. FARM ---
    {
      const zid = 'farm';
      const simStage = Math.max(0, Math.min(2, Number(zs[zid]) || 0));
      const unlocked = unlockedSet.has(zid);
      const rStage = Math.min(simStage, maxAllowedEraStage);
      const meta = LAYER_ASSETS.zones[zid];
      const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
      basePlan.zones[zid] = {
        id: zid, unlocked, simStage, simProgress: Number(zp[zid]) || 0, simEraStyle: Number(zes[zid]) || 0,
        renderedStage: rStage,
        assetKey: spec ? spec.albedo : null,
        depthKey: spec ? spec.depth : null,
        emissiveKey: spec ? spec.emissive : null,
        rect: spec ? spec.rect : null,
        zOrder: meta.zOrder,
        status: rStage === simStage ? 'EXACT_MATCH' : 'SAFE_DOWNGRADE',
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (rStage === 0 ? '河谷耕区（尚未开垦）' : spec.label),
        debugReason: rStage === 0 ? (unlocked ? '已解锁但0建筑，保留荒野坡地' : '未解锁，保留荒野坡地') : `按 zoneStages.farm=${simStage} 渲染 S${rStage}`,
        artGap: null
      };
    }

    // --- 4c. CENTER ---
    {
      const zid = 'center';
      const simStage = Math.max(0, Math.min(2, Number(zs[zid]) || 0));
      const unlocked = unlockedSet.has(zid);
      const rStage = Math.min(simStage, maxAllowedEraStage);
      const meta = LAYER_ASSETS.zones[zid];
      const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
      let artGap = null;
      if (rStage === 2 && (Number(zs.wonder_bronze) || 0) === 0) {
        artGap = 'CENTER_S2_CONTAINS_BAKED_ACROPOLIS_DOME';
        warnings.push('center S2 原图 (zone_center.webp) 顶部已烘入城邦神殿金顶（无日芒），需与奇观太阳阶梯塔区分；若后续要求无奇观时山顶零金顶，需拆离 center S2 顶殿。');
      }
      basePlan.zones[zid] = {
        id: zid, unlocked, simStage, simProgress: Number(zp[zid]) || 0, simEraStyle: Number(zes[zid]) || 0,
        renderedStage: rStage,
        assetKey: spec ? spec.albedo : null,
        depthKey: spec ? spec.depth : null,
        emissiveKey: spec ? spec.emissive : null,
        rect: spec ? spec.rect : null,
        zOrder: meta.zOrder,
        status: rStage === simStage ? 'EXACT_MATCH' : 'SAFE_DOWNGRADE',
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (rStage === 0 ? '中心聚落（尚未建设）' : spec.label),
        debugReason: rStage === 0 ? 'center 0 建筑，保留荒野台地' : `按 zoneStages.center=${simStage} 渲染 S${rStage}`,
        artGap
      };
      if (rStage === 1) basePlan.cutouts.centerS1 = 1;
      if (rStage === 2) basePlan.cutouts.centerS2 = 1;
    }

    // --- 4d. INDUSTRY (Strict anti-furnace-leakage check against buildingTiers!) ---
    {
      const zid = 'industry';
      const simStage = Math.max(0, Math.min(2, Number(zs[zid]) || 0));
      const unlocked = unlockedSet.has(zid);
      const meta = LAYER_ASSETS.zones[zid];
      let rStage = Math.min(simStage, maxAllowedEraStage);
      let status = 'EXACT_MATCH';
      let debugReason = '';
      let artGap = null;

      if (simStage === 0) {
        rStage = 0;
        debugReason = 'industry 0 建筑，保留荒野左坡（零铸炉/零烟/零火光/零炉工）。';
        forbiddenAccessories.push('industry: 禁止铸炉、炉口亮斑、烟柱、水面火光倒影与炉工');
      } else if (simStage === 1 && !hasKiln && !hasSmelter) {
        // CRITICAL: lumber_camp / workshop only, NO kiln & NO smelter!
        // zone_industry_s1.webp has a burning clay copper kiln (560 emissive px)!
        rStage = 0;
        status = 'SAFE_FALLBACK';
        artGap = 'INDUSTRY_S1_WOOD_ONLY_NO_NON_KILN_ART';
        debugReason = '仅建伐木/木工类设施（无 kiln、无 bronze_smelter）；现有 zone_industry_s1.webp 烘入燃烧土窑与 560 发光像素，为防铸炉火光提前泄露回退荒野并记入缺图清单。';
        warnings.push('工业区 S1 缺无窑炉版本（仅伐木林营时若强画 zone_industry_s1 会提前泄露燃烧土窑与矿堆）。');
        forbiddenAccessories.push('industry: 仅伐木场/工坊时禁止土窑火光、铜矿堆、烟柱与炉工');
      } else if (simStage === 2 && !hasSmelter) {
        // Industry reached S2 via 7 wood/workshop buildings OR workshop+kiln without bronze_smelter!
        if (hasKiln) {
          rStage = 1;
          status = 'SAFE_DOWNGRADE';
          artGap = 'INDUSTRY_S2_KILN_NO_SMELTER_DOWNGRADE_S1';
          debugReason = 'industry 已达 S2 但 buildingTiers 无 bronze_smelter（仅有 kiln）；保守降级至 S1 土窑层，禁止出现 3 座青铜冶炼塔（2918 发光像素）。';
          forbiddenAccessories.push('industry: 无青铜坩埚炉时禁止 3 座青铜冶炼塔、高炉火光与冶金炉工');
        } else {
          rStage = 0;
          status = 'SAFE_FALLBACK';
          artGap = 'INDUSTRY_S2_WOOD_ONLY_NO_FURNACE_ART';
          debugReason = 'industry 因 7 座木工/锯坊达 S2，但既无 kiln 也无 bronze_smelter；为防提前泄露燃烧铸炉回退至荒野左坡。';
          warnings.push('工业区 S2 缺无铸炉木作坊版本（C16 压测）。');
          forbiddenAccessories.push('industry: 无窑无炉时禁止全部铸炉、亮斑、烟柱与炉工');
        }
      } else {
        status = rStage === simStage ? 'EXACT_MATCH' : 'SAFE_DOWNGRADE';
        debugReason = rStage === 2
          ? '存在 bronze_smelter 且 zoneStages.industry=2，渲染去人版青铜铸坊 (l2_industry_clean_people.webp)。'
          : '存在 kiln 且 zoneStages.industry=1，渲染 S1 土窑冶营。';
      }

      const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
      const chosenAlbedo = spec
        ? ((rStage === 2 && opts.useRawBakedPeople && spec.albedoRawBakedPeople) ? spec.albedoRawBakedPeople : spec.albedo)
        : null;

      basePlan.zones[zid] = {
        id: zid, unlocked, simStage, simProgress: Number(zp[zid]) || 0, simEraStyle: Number(zes[zid]) || 0,
        renderedStage: rStage,
        assetKey: chosenAlbedo,
        depthKey: spec ? spec.depth : null,
        emissiveKey: spec ? spec.emissive : null,
        rect: spec ? spec.rect : null,
        zOrder: meta.zOrder,
        status,
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (simStage === 0 ? '工坊区域（尚未建设）' : (rStage === 0 ? '伐木林营区' : spec.label)),
        debugReason,
        artGap,
        buildingSignals: { hasKiln, hasSmelter }
      };
    }

    // --- 4e. RIVER (Strict differentiation: locked S0 vs unlocked S0 vs S1 vs S2-watermill vs S2-wharf!) ---
    {
      const zid = 'river';
      const simStage = Math.max(0, Math.min(2, Number(zs[zid]) || 0));
      const unlocked = unlockedSet.has(zid);
      const meta = LAYER_ASSETS.zones[zid];
      let rStage = Math.min(simStage, maxAllowedEraStage);
      let status = 'EXACT_MATCH';
      let debugReason = '';
      let artGap = null;
      let interactionEligible = false;
      let playerLabel = null;

      if (!unlocked) {
        rStage = 0;
        interactionEligible = false;
        playerLabel = null; // zero-spoiler!
        debugReason = '未研发 barter_law，river 未解锁且 S0；保持荒野河湾，禁止交互与剧透名称。';
        forbiddenAccessories.push('river: 禁止斜桥、火盆、货港码头、商船、货堆与河港建筑名');
      } else if (simStage === 0) {
        rStage = 0;
        interactionEligible = true; // Unlocked build site, distinct from locked S0!
        playerLabel = '河岸走廊（已解锁 · 尚未建设）';
        debugReason = '已研 barter_law 解锁 river，但河港 0 建筑（S0）；保留荒野河湾，与未解锁 S0 区分交互资格，禁止显示货港/石桥。';
        forbiddenAccessories.push('river: 禁止桥、木栈、摊棚、船筏与未建货港名');
      } else if (simStage === 1) {
        rStage = 1;
        interactionEligible = true;
        playerLabel = hasHarborWharf ? '早期河港（货港已建 · 规模 S1）' : '早期易物渡口';
        if (hasHarborWharf) {
          artGap = 'RIVER_S1_HAS_WHARF_NO_DEDICATED_WHARF_S1_ART';
          debugReason = 'zoneStages.river=1 但 buildingTiers.harbor_wharf>=1（单货港，rivBuilt<4）；L2 保持 S1 栈桥层不偷升满建石桥，记为低阶货港画层缺口。';
        } else {
          debugReason = 'zoneStages.river=1（如首座易物商栈），渲染 S1 浅滩渔渡（茅草舍、陶罐、简易木栈与原木筏）；无石拱桥与货港。';
        }
        forbiddenAccessories.push('river: 禁止三拱石桥、四火盆、右岸哨塔与货港装船任务');
      } else if (simStage === 2 && !hasHarborWharf) {
        // CASE A (F06 / C06): watermill pushed river to S2, NO harbor_wharf!
        rStage = 1;
        status = 'SAFE_FALLBACK';
        interactionEligible = true;
        // ZERO-SPOILER: never mention unbuilt '货港' in player-facing label!
        playerLabel = hasWatermill ? '河岸商栈与水磨区' : '河岸商栈区';
        artGap = 'RIVER_S2_WATERMILL_NO_WHARF_ART';
        debugReason = '例 A 命中：zoneStages.river=2（由水磨+易物栈达成），但 buildingTiers 无 harbor_wharf 且 zoneEraStyle.river=1！现有 S2 画层无水磨且烘入大型石桥货港，故 L2 安全回退至 S1 栈桥层，禁止货港专属装船任务与 L3 货港切入。';
        warnings.push('河港区由水磨达 S2 但无货港：缺「水车磨坊河岸」画层，已安全回退避免提前泄露货港与装船任务。');
        forbiddenAccessories.push('river(例A): 严禁货港专属装船任务、货港石桥与大型货运码头');
      } else {
        // CASE B (F05 / C07 / C13): simStage===2 && hasHarborWharf!
        rStage = Math.min(2, maxAllowedEraStage);
        status = rStage === 2 ? 'EXACT_MATCH' : 'SAFE_DOWNGRADE';
        interactionEligible = true;
        playerLabel = '河港商栈与货港（S2）';
        debugReason = 'zoneStages.river=2 且 buildingTiers.harbor_wharf>=1，渲染去人版 L2 河港层 (l2_river_clean_people.webp)；注意有货港≠正在发货（快照无任务字段）。';
      }

      const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
      const chosenAlbedo = spec
        ? ((rStage === 2 && opts.useRawBakedPeople && spec.albedoRawBakedPeople) ? spec.albedoRawBakedPeople : spec.albedo)
        : null;

      basePlan.zones[zid] = {
        id: zid, unlocked, simStage, simProgress: Number(zp[zid]) || 0, simEraStyle: Number(zes[zid]) || 0,
        renderedStage: rStage,
        assetKey: chosenAlbedo,
        depthKey: spec ? spec.depth : null,
        emissiveKey: spec ? spec.emissive : null,
        waterKey: spec ? spec.water : null,
        rect: spec ? spec.rect : null,
        zOrder: meta.zOrder,
        status,
        interactionEligible,
        playerLabel,
        debugReason,
        artGap,
        buildingSignals: { hasBarterPost, hasWatermill, hasHarborWharf, riverTier: Number(bt.harbor_wharf) || 0 }
      };
    }

    // --- 4f. WONDER_BRONZE (Read BOTH wonderStages.bronze 0..4 AND zoneStages.wonder_bronze 0..2 + Center S2 Dependency Check!) ---
    {
      const zid = 'wonder_bronze';
      const simStage = Math.max(0, Math.min(2, Number(zs[zid]) || 0));
      const simProgress = Number(zp[zid]) || 0;
      const wStage04 = Math.max(0, Math.min(4, Number(ws.bronze) || 0));
      const unlocked = unlockedSet.has(zid);
      const centerRendered = basePlan.zones.center.renderedStage;
      const meta = LAYER_ASSETS.zones[zid];

      // Determine true build phase from BOTH fields!
      let buildPhase = 'UNBUILT';
      if (simStage === 2 && wStage04 >= 4) buildPhase = 'COMPLETED';
      else if (simStage >= 1 || wStage04 >= 1 || simProgress > 0) buildPhase = 'UNDER_CONSTRUCTION';

      let rStage = 0;
      let status = 'EXACT_MATCH';
      let debugReason = '';
      let artGap = null;
      let playerLabel = null;

      if (buildPhase === 'UNBUILT') {
        rStage = 0;
        playerLabel = unlocked ? '青铜奇观基址（尚未开工）' : null;
        debugReason = 'wonder_bronze 未投入 (zoneStage=0, wonderStage=0)，不绘制奇观层与金顶光影。';
        forbiddenAccessories.push('wonder_bronze: 严禁成品金顶、日芒、奇观火盆与奇观光柱');
      } else if (centerRendered < 2) {
        // CENTER DEPENDENCY CONFLICT!
        conflicts.push({
          code: 'WONDER_CENTER_DEPENDENCY_CONFLICT',
          zoneId: 'wonder_bronze',
          simCenterStage: basePlan.zones.center.simStage,
          simWonderStage: simStage,
          simWonderStage04: wStage04,
          detail: `快照要求 wonder_bronze=${simStage} (阶段 ${wStage04}/4)，但 center 仅为 S${basePlan.zones.center.simStage}；现有奇观画层 (diffBaseImage=edit_center) 底部烘入王庭 S2 柱廊。新逻辑保留真实快照值、绝不偷偷升级 center，并回退隐藏奇观层。`
        });
        if (opts.allowRawMatrixStress === true) {
          // Only used when explicitly generating the raw art stress view to show WHY conflict happens!
          rStage = buildPhase === 'COMPLETED' ? 2 : 1;
          status = 'ART_STRESS_CONFLICT_OVERRIDE';
          artGap = 'WONDER_MISSING_INDEPENDENT_BASE_WITHOUT_CENTER_S2';
          playerLabel = '青铜奇观（压测强制叠层：存在中心依赖冲突）';
          debugReason = '美术压测模式：强行按快照叠放奇观层以暴露与 center<S2 的底边和天际线冲突（正式运行走安全回退）。';
        } else {
          rStage = 0;
          status = 'SAFE_FALLBACK';
          artGap = 'WONDER_MISSING_INDEPENDENT_BASE_WITHOUT_CENTER_S2';
          playerLabel = buildPhase === 'COMPLETED' ? '青铜奇观已建成（缺无王庭基座画层 · 安全回退）' : '青铜奇观施工中（缺无王庭基座画层 · 安全回退）';
          debugReason = `中心依赖冲突：center=S${basePlan.zones.center.simStage} < S2，拒绝像旧代码那样偷补 center S2 或清空快照奇观值；保留真实建设值并在 L2 做安全回退。`;
        }
        forbiddenAccessories.push('wonder_bronze: 禁止借奇观开关偷偷将 center 升至 S2');
      } else if (buildPhase === 'UNDER_CONSTRUCTION') {
        rStage = 1;
        status = (wStage04 >= 2) ? 'PARTIAL_STEP_COVERAGE' : 'EXACT_MATCH';
        artGap = (wStage04 >= 2)
          ? 'WONDER_INTERMEDIATE_50_75_USES_SINGLE_S1_SCAFFOLD'
          : 'WONDER_ASSET_IS_SUN_TOWER_NOT_SEA_LIGHTHOUSE';
        playerLabel = `青铜奇观施工中（${Math.round(simProgress * 100)}% · 阶段 ${wStage04}/4）`;
        debugReason = `投入中 (zoneStage=${simStage}, wonderStage=${wStage04}/4, pct≈${Math.round(simProgress * 100)}%)：渲染 S1 太阳塔基建脚手架（注：1% 时 wonderStage=0 但 zoneStage=1 仍正确进入 S1 施工层）；严禁成品金顶与光影。资产匹配注：模拟为通海大灯塔，此处仅用太阳塔基建测试分期。`;
        forbiddenAccessories.push('wonder_bronze(在建): 严禁成品金顶、日芒、完工光柱');
      } else {
        // COMPLETED + center S2
        rStage = Math.min(2, maxAllowedEraStage);
        status = rStage === 2 ? 'EXACT_MATCH' : 'SAFE_DOWNGRADE';
        artGap = 'WONDER_ASSET_IS_SUN_TOWER_NOT_SEA_LIGHTHOUSE';
        playerLabel = '青铜奇观已落成（实验标注：太阳阶梯塔占位）';
        debugReason = 'wonder_bronze 完工 (rank>=1, wonderStage=4, zoneStage=2) 且 center=S2：渲染 S2 青铜太阳阶梯塔（明确标注：模拟定义为青铜通海大灯塔，正式资产匹配待确认）。';
        warnings.push('wonder_bronze 键语义差异：模拟定义为「青铜通海大灯塔」(mechanics.js:725-731)，当前画稿为「青铜太阳阶梯塔」(scene_manifest.json:916-927)，未改名未强认。');
      }

      const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
      basePlan.zones[zid] = {
        id: zid, unlocked, simStage, simProgress, simEraStyle: Number(zes[zid]) || 0,
        wonderStage04: wStage04,
        buildPhase,
        renderedStage: rStage,
        assetKey: spec ? spec.albedo : null,
        depthKey: spec ? spec.depth : null,
        emissiveKey: spec ? spec.emissive : null,
        rect: spec ? spec.rect : null,
        zOrder: meta.zOrder,
        status,
        interactionEligible: unlocked || simStage > 0,
        playerLabel,
        debugReason,
        artGap,
        assetSemanticMismatch: {
          simName: '青铜通海大灯塔',
          artName: '青铜太阳阶梯塔',
          status: 'PENDING_ART_ALIGNMENT_EXPERIMENT_ONLY'
        }
      };
      if (rStage === 1) basePlan.cutouts.wonderS1 = 1;
      if (rStage === 2) basePlan.cutouts.wonderS2 = 1;
    }

    // --- 5. Build clickable L2 Hotspots (ONLY for unlocked or built zones, zero-spoiler!) ---
    for (const zid of ART_ZONE_IDS) {
      const zpRec = basePlan.zones[zid];
      if (!zpRec.interactionEligible && zpRec.renderedStage === 0) continue;
      const m = LAYER_ASSETS.zones[zid];
      const hs = zpRec.renderedStage === 1 ? m.s1.hotspot : m.s2.hotspot;
      basePlan.hotspots.push({
        zoneId: zid,
        u: hs.u,
        v: hs.v,
        r: hs.r,
        renderedStage: zpRec.renderedStage,
        simStage: zpRec.simStage,
        playerLabel: zpRec.playerLabel
      });
    }

    // --- 6. L3 Harbor Camera Entry Gate (Strict Zero-Leakage Audit!) ---
    const riv = basePlan.zones.river;
    const ind = basePlan.zones.industry;
    const cen = basePlan.zones.center;
    const won = basePlan.zones.wonder_bronze;
    const frm = basePlan.zones.farm;
    const qry = basePlan.zones.quarry;

    const blockedLeaks = [];
    if (!isEra2) blockedLeaks.push(`era=${snapshot.era}（非青铜时代）`);
    if (!riv.unlocked) blockedLeaks.push('river 未解锁（barter_law 未研）');
    if (riv.simStage < 2) blockedLeaks.push(`river 处于 S${riv.simStage}（35mm L3 已烘入满建三拱桥/四火盆/哨塔/货堆）`);
    if (!hasHarborWharf) blockedLeaks.push('缺少 harbor_wharf（无河海货港，禁止进入货港近景与装船任务）');
    if (won.renderedStage < 2) blockedLeaks.push(`wonder_bronze 渲染态为 S${won.renderedStage}（实际阶段 ${won.wonderStage04}/4；35mm L3 顶部已烘入成品金顶与柱廊）`);
    if (cen.renderedStage < 2) blockedLeaks.push(`center 处于 S${cen.renderedStage}（35mm L3 远景已烘入完整石墙卫城）`);
    if (ind.renderedStage < 2) blockedLeaks.push(`industry 渲染态为 S${ind.renderedStage}（无完整青铜铸炉；35mm L3 左岸已烘入铸炉群与炉火）`);
    if (frm.renderedStage < 2) blockedLeaks.push(`farm 处于 S${frm.renderedStage}（35mm L3 中景已烘入金黄梯田与水渠）`);
    if (qry.renderedStage < 2) blockedLeaks.push(`quarry 处于 S${qry.renderedStage}（35mm L3 左上已烘入采石台阶与木吊机）`);

    if (blockedLeaks.length === 0) {
      basePlan.l3Harbor = {
        allowed: true,
        mode: 'L3_NEW_35MM_FULL_S2_MATCH',
        camera: 'Cam_L3_35mm (-6, 50, 17.5)',
        asset: LAYER_ASSETS.l3New35mm,
        objectIdAsset: LAYER_ASSETS.l3NewObjectId,
        depthAsset: LAYER_ASSETS.l3NewDepth,
        playerHint: '点击进入河港近景远眺 (L3)',
        debugReason: '六区全部满足 S2 且含 harbor_wharf 与 bronze_smelter，与 35mm 原画烘入结构状态一致（保留实验 C 所列 18 处静物/人物待清底注记与灯塔/太阳塔命名差异注记）。',
        blockedLeaks: [],
        dockCargoTaskStatus: 'DEMO_ONLY_NO_SIM_TASK_FIELD',
        old29mmNote: '旧 29mm 清底图仅作装卸尺度对照，非同机位，不自动替代 35mm。'
      };
    } else {
      // Safe Fallback: stay on true L2 (or allow verified L2 river macro zoom, NEVER cut to baked S2 L3!)
      const canL2ZoomPreview = isEra2 && riv.renderedStage >= 1;
      basePlan.l3Harbor = {
        allowed: false,
        mode: canL2ZoomPreview ? 'SAFE_FALLBACK_L2_VERIFIED_STAY' : 'BLOCKED_SAFE_FALLBACK',
        camera: 'Cam_L2_42mm (Stay on verified L2)',
        asset: null,
        // ZERO-SPOILER player hint: NEVER name unbuilt structures (no "奇观/铸炉/货港" if not built!)
        playerHint: !riv.unlocked
          ? null
          : (riv.simStage === 0
            ? '河岸尚未建设设施，保持全景视图'
            : '当前建设阶段暂无独立河港近景画层，保持同源全景视图'),
        debugReason: `安全回退（阻止近景泄露，L3 美术覆盖仍空缺）：强切 35mm 满建图将泄露 ${blockedLeaks.length} 项未建内容 -> ${blockedLeaks.join('；')}。`,
        blockedLeaks,
        dockCargoTaskStatus: hasHarborWharf ? 'DEMO_ONLY_NO_SIM_TASK_FIELD' : 'FORBIDDEN_NO_WHARF',
        old29mmNote: '旧 29mm 清底图已画入三火盆横桥、摊棚与右塔且机位不同，禁止自动充当未建或局部阶段河港的回退图。'
      };
    }

    return basePlan;
  }

  /**
   * Simulates the LEGACY logic from exp/harbor-review-c:
   *   1) js/world/world_manager.js:244-266 (V2 building boolean triggers + state.wonders.bronze>=4)
   *   2) exp_concept_proxy/painterly_cinema_proxy_exp.js:5611-5650 (dblclick/wheel auto-upgrades river to S2 + enters L3!)
   *   3) exp_concept_proxy/painterly_cinema_proxy_exp.js:6299-6322 (wonder forces center->S2 or center<2 clears wonder!)
   */
  function computeLegacyBehavior(stateSummary, snapshot, interactionKind) {
    const b = (stateSummary && stateSummary.buildings) ? stateSummary.buildings : {};
    const hasAny = (keys) => keys.some(k => (Number(b[k]) || 0) >= 1);

    // 1. Legacy world_manager.js boolean triggers (maps boolean -> 0 or 2!)
    const wmZones = {
      center: hasAny(LEGACY_BUILDING_TRIGGERS.center) ? 2 : 0,
      farm: hasAny(LEGACY_BUILDING_TRIGGERS.farm) ? 2 : 0,
      industry: hasAny(LEGACY_BUILDING_TRIGGERS.industry) ? 2 : 0,
      quarry: hasAny(LEGACY_BUILDING_TRIGGERS.quarry) ? 2 : 0,
      river: hasAny(LEGACY_BUILDING_TRIGGERS.river) ? 2 : 0,
      wonder_bronze: 0 // Legacy reads state.wonders.bronze>=4, which does not exist in V3 (V3 uses state.projects.wonder_bronze)!
    };

    // 2. Legacy proxy setZoneStage linkage (mutates center/wonder!)
    const zs = (snapshot && snapshot.zoneStages) ? snapshot.zoneStages : {};
    const proxyZones = {
      quarry: Number(zs.quarry) || 0,
      farm: Number(zs.farm) || 0,
      center: Number(zs.center) || 0,
      industry: Number(zs.industry) || 0,
      river: Number(zs.river) || 0,
      wonder_bronze: Number(zs.wonder_bronze) || 0
    };
    const proxyMutations = [];

    // Replicate painterly_cinema_proxy_exp.js:6305-6318 (if wonder > 0 and center < 2, force center -> 2)
    if (proxyZones.wonder_bronze > 0 && proxyZones.center < 2) {
      proxyMutations.push(`proxy:6309 奇观联动偷将 center 从 S${proxyZones.center} 强升至 S2（破坏真实快照）`);
      proxyZones.center = 2;
    }

    // Replicate painterly_cinema_proxy_exp.js:5617-5621 / 5645-5650 (dblclick or wheel dive upgrades river -> S2 and jumps to L3!)
    let proxyEnteredL3 = false;
    if (interactionKind === 'dblclick_river' || interactionKind === 'wheel_dive_river') {
      if (proxyZones.river < 2) {
        proxyMutations.push(`proxy:${interactionKind === 'dblclick_river' ? '5619' : '5647'} 浏览操作偷将 river 从 S${proxyZones.river} 强升至 S2！`);
        proxyZones.river = 2;
      }
      proxyEnteredL3 = true;
      proxyMutations.push('proxy:enterL3 未校验六区与货港，直接硬切满建 L3！');
    }

    // Compare legacy world_manager.js vs real V3 snapshot
    const wmErrors = [];
    for (const zid of ART_ZONE_IDS) {
      const realSt = Number(zs[zid]) || 0;
      if (wmZones[zid] !== realSt) {
        wmErrors.push(`${zid}: 真实=S${realSt}, 旧world_manager=S${wmZones[zid]}`);
      }
    }
    if ((b.hunting_camp || 0) >= 1 && (Number(zs.river) || 0) === 0) {
      wmErrors.push('致命误判: 旧 triggers 把 V3 耕区建筑 hunting_camp 错映射到 river=S2！');
    }
    if ((b.lumber_camp || 0) >= 1 && (Number(zs.industry) || 0) === 1) {
      wmErrors.push('越级泄露: 仅 1 座 lumber_camp 被旧布尔逻辑直接画成 industry S2 满建三铸炉！');
    }
    if ((b.hut || 0) + (b.longhouse || 0) + (b.townhouse || 0) > 0 && wmZones.center === 0) {
      wmErrors.push('键名失效: 旧 triggers 查 V2 的 housing/mansion，V3 的 hut/longhouse/townhouse 全部漏检导致 center=S0！');
    }
    if ((Number(zs.wonder_bronze) || 0) > 0 && wmZones.wonder_bronze === 0) {
      wmErrors.push('奇观失效: 旧逻辑读 state.wonders.bronze>=4，V3 改为 state.projects.wonder_bronze，导致奇观恒为 S0！');
    }

    return {
      legacyWorldManagerStages: wmZones,
      legacyWorldManagerErrors: wmErrors,
      legacyProxyStages: proxyZones,
      legacyProxyMutations: proxyMutations,
      legacyProxyEnteredL3: proxyEnteredL3
    };
  }

  /**
   * Produces the structured D1 Mapping Table covering all 9 V3 zones + L3 camera + guards.
   */
  function getMappingTable() {
    return [
      {
        layer: '全局门控 (Schema / Habitat / Era)',
        slot: 'Guard',
        triggerCondition: 'schemaVersion 有效 && isAquatic===false && habitat∈{valley,coastal,highland,savanna,taiga,desert,land} && era===2',
        drawnContent: '允许加载 bronze_land 荒野底图与按状态分层的 S1/S2 贴片',
        allowedCameras: 'L2 全景（42mm）；L3 仅在六区全满 S2 正例放行',
        forbiddenAccessories: '缺字段、海洋/水栖、未知生态、Era 0/1/3/4 严禁默认加载陆地青铜满建图',
        missingArtFallback: '安全回退画面（显示诊断原因，零满建贴图，零 L3 切入）',
        basis: 'D1 边界规则；visibility.js:128-253；species/habitats 实测陆地值；scene_manifest.json:4-10'
      },
      {
        layer: 'L2 · quarry (矿崖地层)',
        slot: 'bronze_land[z=1]',
        triggerCondition: 'S0: 未解锁或 0 建；S1: unlocked && zoneStages.quarry===1；S2: zoneStages.quarry===2',
        drawnContent: 'S0 荒野山崖；S1 zone_quarry_s1 (13,163,248×115)；S2 zone_quarry (0,115,364×186) + 天际线 cutout',
        allowedCameras: 'L2 全景',
        forbiddenAccessories: 'S0/S1 禁止 S2 大型双吊机与矿堡石墙',
        missingArtFallback: 'S0/S1/S2 均有 L2 实图；L3 矿崖未纳本轮验证',
        basis: 'visibility.js:170-179；scene_manifest.json:31-144；stages_manifest.json:20-91'
      },
      {
        layer: 'L2 · farm (河谷耕区)',
        slot: 'bronze_land[z=1]',
        triggerCondition: 'S0: 未解锁(farming)或 0 建；S1: zoneStages.farm===1；S2: zoneStages.farm===2',
        drawnContent: 'S0 荒野坡地；S1 zone_farm_s1 (573,270,466×140)；S2 zone_farm (569,269,480×160)',
        allowedCameras: 'L2 全景',
        forbiddenAccessories: 'S0/S1 禁止高架石砌水渠与大粮仓；注意 hunting_camp 归 farm 不归 river',
        missingArtFallback: 'S0/S1/S2 均有 L2 实图',
        basis: 'visibility.js:147-155；buildings.js:131-180；scene_manifest.json:146-232'
      },
      {
        layer: 'L2 · center (中心聚落)',
        slot: 'bronze_land[z=2]',
        triggerCondition: 'S0: centerBuilt===0；S1: 1..7 或 homes<4 或 civic<2；S2: homes>=4 && civic>=2 && centerBuilt>=8',
        drawnContent: 'S0 荒野台地；S1 zone_center_s1 高台木寨 (404,121,585×192)；S2 zone_center 城邦王庭 (374,59,646×297) + 天际线 cutout',
        allowedCameras: 'L2 全景',
        forbiddenAccessories: '升时代 0 建禁止出城；S1 禁止石墙王庭。注：zone_center.webp 顶部已烘入无日芒神殿圆顶，记为拆层风险',
        missingArtFallback: 'S0/S1/S2 均有 L2 实图；若未来要求无奇观时山顶零金顶需拆离 center S2 顶殿',
        basis: 'visibility.js:132-144；scene_manifest.json:234-399；stages_manifest.json:151-242'
      },
      {
        layer: 'L2 · industry (工坊窑区)',
        slot: 'bronze_land[z=3]',
        triggerCondition: 'S0: indBuilt===0；S1(含窑): stage=1 && (kiln||smelter)；S2(含铸炉): stage=2 && bronze_smelter',
        drawnContent: 'S0 荒野左坡；S1(有窑) zone_industry_s1 (192,367,267×125)；S2(有铸炉) l2_industry_clean_people (74,312,566×257)',
        allowedCameras: 'L2 全景',
        forbiddenAccessories: '未建/仅伐木营/无铸炉 S2 严禁燃烧铸炉、炉口亮斑(560/2918px)、烟柱、水面暖斑与画死炉工',
        missingArtFallback: '仅伐木营(S1)或纯木作(S2无窑炉)缺无炉画层 -> 回退荒野(S0)；有窑无铸炉 S2 -> 保守降级至 S1 土窑',
        basis: 'visibility.js:158-167；buildings.js:195-303；实测 zone_industry_s1 烘入燃烧土窑与铜矿'
      },
      {
        layer: 'L2 · river (河港走廊)',
        slot: 'bronze_land[z=4]',
        triggerCondition: '未解锁 S0 (!barter_law)；已解锁空地 S0 (barter_law, 0建)；S1 (rivBuilt 1..3)；S2-水磨无货港 (stage=2, !harbor_wharf)；S2-有货港 (stage=2, harbor_wharf>=1)',
        drawnContent: 'S0 荒野河湾；S1 zone_river_s1 浅滩木栈与原木筏 (616,447,317×176)；S2(有货港) l2_river_clean_people (280,258,958×498)',
        allowedCameras: 'L2 全景（S0~S2 均可见）；L3 河港近景须满足下方 L3 门控',
        forbiddenAccessories: '未解锁 S0 禁止交互与建筑名；S0/S1/例A(水磨无货港) 严禁石桥货港与专属装船任务；例B(有货港) 不可误把有货港当作正在发货',
        missingArtFallback: '例 A (水磨 S2 无货港) 缺水车磨坊河岸画层 -> L2 安全回退 S1 栈桥、阻断 L3；S1 单货港 (C08) 暂用 S1 不偷升石桥',
        basis: 'visibility.js:181-191；buildings.js:182-191,413-444；zone_river_s1 实图审查'
      },
      {
        layer: 'L2 · wonder_bronze (青铜奇观)',
        slot: 'bronze_land[z=5]',
        triggerCondition: '同时读取 wonderStages.bronze(0..4) 与 zoneStages.wonder_bronze(0..2)：未建(0&0)；在建(zoneStage=1，含 1% 时 wonderStage=0)；完工(zoneStage=2 && wonderStage=4)；前置要求 center===S2',
        drawnContent: '未建不画；在建(center=S2) zone_wonder_bronze_s1 脚手架 (526,33,292×162) + replacesCenterCutoutRect；完工(center=S2) zone_wonder_bronze 太阳阶梯塔 (525,45,292×176) + mid_cutout_wonder',
        allowedCameras: 'L2 全景',
        forbiddenAccessories: '未建与在建(1%/25%/75%) 严禁成品金顶、日芒与奇观光影；center<S2 时严禁偷偷把 center 补到 S2 或抹除快照奇观进度；不把太阳塔/右岸哨塔认作正式通海大灯塔',
        missingArtFallback: 'center<S2 冲突 -> 保留真实快照、报告冲突、L2 隐藏奇观层安全回退；50%/75% 无独立中阶图 -> 复用 S1 脚手架并标进度',
        basis: 'engine.js:1357-1373；visibility.js:205-219；mechanics.js:725-731；scene_manifest.json:916-927；stages_manifest.json:413-535'
      },
      {
        layer: 'V3 未覆盖区位：academy / wonder_stone / wonder_iron',
        slot: 'UNCOVERED (无画槽)',
        triggerCondition: 'zoneStages.academy / wonder_stone / wonder_iron (任意 0/1/2)',
        drawnContent: 'L2 场景不绘制任何占位贴片，仅在状态摘要中单列显示',
        allowedCameras: '无专属 Style E 镜头',
        forbiddenAccessories: '严禁占用 center、farm、river 或 wonder_bronze 等青铜画槽',
        missingArtFallback: '单列为未覆盖（Uncovered），待后续独立立项补画',
        basis: 'resources.js:27-37；D1 规则：学院与另两奇观单列不占槽'
      },
      {
        layer: 'L3 · 河港近景 (35mm 新版 / 29mm 旧清底)',
        slot: 'Cam_L3_35mm',
        triggerCondition: '严苛零泄露正例：era===2 && !isAquatic && 陆地生态 && 六区(quarry/farm/center/industry/river/wonder_bronze) 全部渲染态为 S2 && buildingTiers 含 harbor_wharf 与 bronze_smelter',
        drawnContent: '满足时展示 l3_coherent_nb3.png (35mm 地点交代远景)，并标注 C 遗留 18 处静物与灯塔语义差异；装船动作仅标「演示（快照缺任务字段）」',
        allowedCameras: '满足正例时允许 L2↔L3；其余状态保持验证过的 L2（或受限 L2 局部放大）',
        forbiddenAccessories: '禁止在无奇观/奇观施工/无铸炉/无货港/S0/S1 下硬切 35mm 满建图；禁止将旧 29mm 清底图自动充当未建河港回退图；禁止玩家 UI 弹出未解锁建筑名；禁止切镜/双击/滚轮修改模拟或重复计货',
        missingArtFallback: '安全回退留在正确 L2，记录具体阻断的泄露项，并将该状态记作「L3 美术覆盖空缺」',
        basis: 'exp_harbor_review/REPORT.md & HANDOFF_D.md；D3.1-D3.4 规则'
      }
    ];
  }

  return {
    ART_ZONE_IDS,
    UNCOVERED_ZONE_IDS,
    ALL_V3_ZONE_IDS,
    LAYER_ASSETS,
    LEGACY_BUILDING_TRIGGERS,
    validateSnapshot,
    resolveVisualPlan,
    computeLegacyBehavior,
    getMappingTable
  };
});
