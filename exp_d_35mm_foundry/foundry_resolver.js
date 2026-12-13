/**
 * exp_d_35mm_foundry / foundry_resolver.js
 * Pure Read-Only Real-Field Snapshot Gate & Foundry/Summit 35mm Resolver (UMD: Node + Browser).
 *
 * Fixes ALL 4 prior validation bugs:
 *   1. Explicit unknown/empty sample ID -> ERROR_BLOCKED (NEVER silently routes to C09!).
 *      Default C09 is ONLY used when no ?sample= parameter is passed.
 *   2. Strict schemaVersion === '3.0.0' (rejects unknown versions like '9.9.9').
 *   3. Non-empty, complete finite zoneEraStyle for all 6 Era-2 bronze zones (rejects {}).
 *   4. Strict unlockedZones check across ALL zones (catches unlocked-missing built zones such as
 *      NEG_C13_FARM_LOCKED where 'farm' is removed from unlockedZones).
 *
 * Strict Honesty Rules:
 *   - Never mutates input snapshot; simDispatchCount === 0 always.
 *   - Separates Read-Only Snapshot Mode from Art Stress Mode ("美术压测").
 *   - Separates local industry mapping (C14/C15/C16/C19) from full 35mm L3 entry gate (requires Q/F/C/R=S2).
 *   - Marks unlit vs lit as DEMO_ONLY_NO_SIM_FIRING_FIELD (VisualSnapshot 3.0.0 has no firing/fuel field).
 *   - Never substitutes burning clay kiln (zone_industry_s1.webp) for pure woodcraft.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_FOUNDRY_RESOLVER = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const EXPECTED_SCHEMA_VERSION = '3.0.0';
  const DEFAULT_SAMPLE_ID = 'C09_wonder_0pct';
  const BRONZE_ART_ZONES = ['center', 'farm', 'industry', 'quarry', 'river', 'wonder_bronze'];
  const BAKED_NON_SWITCHABLE_L3_ZONES = ['center', 'farm', 'quarry', 'river'];
  const VALID_LAND_HABITATS = new Set(['valley', 'coastal', 'highland', 'savanna', 'taiga', 'desert', 'land']);

  function isPlainObject(v) {
    return Boolean(v) && typeof v === 'object' && !Array.isArray(v);
  }

  /**
   * Strict snapshot structural validation (runs BEFORE habitat/era checks).
   */
  function validateSnapshotSchema(snap) {
    if (!isPlainObject(snap)) {
      return { ok: false, code: 'REJECT_MALFORMED_MISSING_FIELDS', missing: ['<snapshot root object>'], reason: '快照根对象缺失或非 JSON 对象，已安全阻断。' };
    }
    if (typeof snap.schemaVersion !== 'string' || snap.schemaVersion.length === 0) {
      return { ok: false, code: 'REJECT_MALFORMED_MISSING_FIELDS', missing: ['schemaVersion'], reason: '快照缺少 schemaVersion 字段，已安全阻断。' };
    }
    if (snap.schemaVersion !== EXPECTED_SCHEMA_VERSION) {
      return {
        ok: false,
        code: 'REJECT_UNKNOWN_SCHEMA_VERSION',
        missing: [],
        reason: `不支持的快照版本 schemaVersion="${snap.schemaVersion}"（仅接受 "${EXPECTED_SCHEMA_VERSION}"），已安全阻断，绝不偷偷回退至 C09 或满建图。`,
      };
    }
    const missing = [];
    const checks = [
      ['era', v => typeof v === 'number' && Number.isFinite(v)],
      ['habitat', v => typeof v === 'string' && v.length > 0],
      ['isAquatic', v => typeof v === 'boolean'],
      ['unlockedZones', v => Array.isArray(v)],
      ['zoneStages', v => isPlainObject(v)],
      ['zoneProgress', v => isPlainObject(v)],
      ['zoneEraStyle', v => isPlainObject(v)],
      ['buildingTiers', v => isPlainObject(v)],
      ['wonderStages', v => isPlainObject(v)],
    ];
    for (const [k, fn] of checks) {
      if (!fn(snap[k])) missing.push(k);
    }
    if (missing.length > 0) {
      return {
        ok: false,
        code: 'REJECT_MALFORMED_MISSING_FIELDS',
        missing,
        reason: `快照缺少必需字段：${missing.join(', ')}，已安全阻断。`,
      };
    }
    if (Object.keys(snap.zoneEraStyle).length === 0) {
      return {
        ok: false,
        code: 'REJECT_EMPTY_ERA_STYLE',
        missing: ['zoneEraStyle.*'],
        reason: '快照 zoneEraStyle 为空对象 {}（样式字段被清空），无法判断各区时代样式，已安全阻断。',
      };
    }
    return { ok: true, code: 'SCHEMA_OK', missing: [], reason: '' };
  }

  /**
   * Computes local left-bank industry visual mapping purely from true snapshot fields.
   * Deliberately separate from full-scene 35mm L3 entry gate!
   */
  function auditLocalIndustryMapping(snap) {
    const zs = snap.zoneStages || {};
    const bt = snap.buildingTiers || {};
    const zes = snap.zoneEraStyle || {};
    const unlockedSet = new Set(snap.unlockedZones || []);

    const indStage = Number(zs.industry) || 0;
    const indEraStyle = Number(zes.industry) || 0;
    const indUnlocked = unlockedSet.has('industry');
    const hasLumber = (Number(bt.lumber_camp) || 0) >= 1;
    const hasSawmill = (Number(bt.sawmill) || 0) >= 1;
    const hasWorkshop = (Number(bt.workshop) || 0) >= 1;
    const hasKiln = (Number(bt.kiln) || 0) >= 1;
    const hasSmelter = (Number(bt.bronze_smelter) || 0) >= 1 || (Number(bt.blast_furnace) || 0) >= 1;

    let localFoundryState = 'bare';
    let l2SafeRule = '';
    let foundry35mmCovered = true;
    let firingFieldStatus = 'NOT_APPLICABLE_NO_FURNACE';
    let note = '';

    if (indStage === 0) {
      localFoundryState = 'bare';
      l2SafeRule = 'L2 保持荒野左坡（无建筑、零炉火）';
      note = 'industry=S0（无工业设施）→ 左岸本地映射为「裸坡 (bare)」，零炉体/零烟/零火心，桥火 #12 保留。';
    } else if (indStage === 1 && !hasKiln && !hasSmelter) {
      localFoundryState = 'woodcraft';
      l2SafeRule = 'L2 缺无窑纯木作画层（严禁用含燃烧土窑的 zone_industry_s1.webp 替代，L2 保持荒野安全回退）';
      note = 'industry=S1 且仅含伐木/工坊（无 kiln、无 bronze_smelter）→ 左岸 35mm 局部映射为「无炉木作 (woodcraft)」，严禁土窑/铸炉提前泄露。';
    } else if (indStage === 2 && !hasSmelter && !hasKiln) {
      localFoundryState = 'woodcraft';
      l2SafeRule = 'L2 缺无炉木作 S2 画层（严禁用含铸炉的 S2/土窑 S1 替代，L2 安全回退荒野）';
      note = 'industry=S2 且仅含锯木/工坊（无 kiln、无 bronze_smelter，如 C16）→ 左岸 35mm 局部映射为「无炉木作 (woodcraft)」，与冶炼路径互相独立。';
    } else if (!hasSmelter && hasKiln) {
      localFoundryState = 'kiln_only_uncovered';
      foundry35mmCovered = false;
      l2SafeRule = 'L2 保守使用 S1 土窑冶营层（禁止青铜高炉塔）';
      note = '含 kiln 但无 bronze_smelter：本 35mm 试验未单独绘制纯土窑无铸炉层，按缺图保守阻断 35mm。';
    } else {
      localFoundryState = 'furnace_present';
      firingFieldStatus = 'DEMO_ONLY_NO_SIM_FIRING_FIELD';
      l2SafeRule = 'L2 使用去人版青铜铸坊 (l2_industry_clean_people.webp)';
      note = '存在 bronze_smelter 且 industry=S2 → 满足 35mm 有炉参照条件；但 VisualSnapshot 3.0.0 无点火/燃料/活跃冶炼字段（有铸炉≠正在生产），停火与点火均为视觉演示。';
    }

    return {
      indUnlocked,
      indStage,
      indEraStyle,
      signals: { hasLumber, hasSawmill, hasWorkshop, hasKiln, hasSmelter },
      localFoundryState,
      foundry35mmCovered,
      firingFieldStatus,
      l2SafeRule,
      note,
    };
  }

  /**
   * Computes Summit 3-state target from wonderStages.bronze + zoneStages.wonder_bronze + zoneProgress.wonder_bronze.
   */
  function auditSummitState(snap) {
    const zs = snap.zoneStages || {};
    const zp = snap.zoneProgress || {};
    const ws = snap.wonderStages || {};
    const wStage = Number(zs.wonder_bronze) || 0;
    const wProg = Number(zp.wonder_bronze) || 0;
    const w04 = Number(ws.bronze) || 0;
    if (wStage === 2 && w04 >= 4) {
      return { summitState: 'complete', wStage, w04, wProg, label: '山顶完工 (complete)' };
    }
    if (wStage >= 1 || w04 >= 1 || wProg > 0) {
      return { summitState: 'construction', wStage, w04, wProg, label: `山顶施工中 (${Math.round(wProg * 100)}% · 阶段 ${w04}/4)` };
    }
    return { summitState: 'empty', wStage, w04, wProg, label: '山顶空底 (empty · 0%)' };
  }

  /**
   * Main pure resolver for a single real or negative-test sample record.
   * Returns 4 clean top-level regression buckets:
   *   - 'ACTUAL_ALLOWED'        : Allowed to enter 35mm L3 (with explicit origin badge e.g. ART_DEMO_ONLY for H04)
   *   - 'CONSERVATIVE_FALLBACK' : Era 2 Land, blocked from 35mm L3 -> stays on L2 safe fallback
   *   - 'UNCOVERED'             : Non-Era-2 or Aquatic/Non-land habitat -> out of bronze_land coverage
   *   - 'ERROR_BLOCKED'         : Unknown ID, bad schemaVersion, missing fields, empty eraStyle, or unlock contradiction
   */
  function resolveFoundrySnapshot(snapshot, sampleMeta) {
    const meta = sampleMeta || {};
    const schema = validateSnapshotSchema(snapshot);
    if (!schema.ok) {
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'ERROR_BLOCKED',
        status: schema.code,
        l3Allowed: false,
        l2Allowed: false,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: 'BLOCKED',
        localIndustryAudit: null,
        summitAudit: null,
        blockedLeaks: [schema.reason],
        styleDoubts: [],
        weatherSeasonNote: null,
        reason: schema.reason,
        coverageSource: 'NONE',
      };
    }

    // 1. Habitat / Aquatic guard -> UNCOVERED
    if (snapshot.isAquatic === true || !VALID_LAND_HABITATS.has(snapshot.habitat)) {
      const reason = `生态不匹配：habitat="${snapshot.habitat}", isAquatic=${Boolean(snapshot.isAquatic)}；35mm 青铜陆地河港画稿未覆盖水栖/火山等生态。`;
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'UNCOVERED',
        status: 'UNCOVERED_HABITAT_OR_AQUATIC',
        l3Allowed: false,
        l2Allowed: false,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: 'NOT_APPLICABLE',
        localIndustryAudit: auditLocalIndustryMapping(snapshot),
        summitAudit: auditSummitState(snapshot),
        blockedLeaks: [reason],
        styleDoubts: [],
        weatherSeasonNote: `${snapshot.weather || '?'} / ${snapshot.season || '?'}`,
        reason,
        coverageSource: 'NONE',
      };
    }

    // 2. Era guard -> UNCOVERED
    if (snapshot.era !== 2) {
      const reason = snapshot.era === 1
        ? 'Era 1（石器时代）暂无 Style E 石器画稿，禁止加载青铜时代 35mm L3 或满建画面。'
        : `Era ${snapshot.era} 超出当前 Era 2 青铜陆地画稿覆盖范围，归入未覆盖安全阻断。`;
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'UNCOVERED',
        status: snapshot.era === 1 ? 'UNCOVERED_ERA1' : 'UNCOVERED_ERA_OTHER',
        l3Allowed: false,
        l2Allowed: false,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: 'NOT_APPLICABLE',
        localIndustryAudit: auditLocalIndustryMapping(snapshot),
        summitAudit: auditSummitState(snapshot),
        blockedLeaks: [reason],
        styleDoubts: [],
        weatherSeasonNote: `${snapshot.weather || '?'} / ${snapshot.season || '?'}`,
        reason,
        coverageSource: 'NONE',
      };
    }

    // 3. Era 2 Land: Strict completeness of zoneEraStyle & unlockedZones consistency!
    const zs = snapshot.zoneStages;
    const zes = snapshot.zoneEraStyle;
    const bt = snapshot.buildingTiers;
    const unlockedSet = new Set(snapshot.unlockedZones);

    const missingEraStyleZones = BRONZE_ART_ZONES.filter(z => typeof zes[z] !== 'number' || !Number.isFinite(zes[z]) || zes[z] < 1);
    if (missingEraStyleZones.length > 0) {
      const reason = `zoneEraStyle 字段不全，缺少或无效区域：${missingEraStyleZones.join(', ')}，已安全阻断。`;
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'ERROR_BLOCKED',
        status: 'REJECT_INCOMPLETE_ERA_STYLE',
        l3Allowed: false,
        l2Allowed: false,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: 'BLOCKED',
        localIndustryAudit: auditLocalIndustryMapping(snapshot),
        summitAudit: auditSummitState(snapshot),
        blockedLeaks: [reason],
        styleDoubts: [],
        weatherSeasonNote: `${snapshot.weather || '?'} / ${snapshot.season || '?'}`,
        reason,
        coverageSource: 'NONE',
      };
    }

    // Check unlock-stage contradiction across ALL zones (catches NEG_C13_FARM_LOCKED!)
    const unlockContradictions = [];
    for (const z of BRONZE_ART_ZONES) {
      const st = Number(zs[z]) || 0;
      if (st > 0 && !unlockedSet.has(z)) {
        unlockContradictions.push(`${z}（zoneStages.${z}=${st} 但未在 unlockedZones 中解锁）`);
      }
    }
    if (unlockContradictions.length > 0) {
      const reason = `区位解锁与建设阶段矛盾：${unlockContradictions.join('；')}。已安全阻断，绝不放行 35mm L3 或偷补解锁状态。`;
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'ERROR_BLOCKED',
        status: 'REJECT_UNLOCK_STAGE_CONTRADICTION',
        l3Allowed: false,
        l2Allowed: false,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: 'BLOCKED',
        localIndustryAudit: auditLocalIndustryMapping(snapshot),
        summitAudit: auditSummitState(snapshot),
        blockedLeaks: [reason],
        styleDoubts: [],
        weatherSeasonNote: `${snapshot.weather || '?'} / ${snapshot.season || '?'}`,
        reason,
        coverageSource: 'NONE',
      };
    }

    const localInd = auditLocalIndustryMapping(snapshot);
    const summit = auditSummitState(snapshot);
    const hasWharf = (Number(bt.harbor_wharf) || 0) >= 1;
    const hasWatermill = (Number(bt.watermill) || 0) >= 1;

    // 4. Full-Scene 35mm L3 Structural Gate (Summit 3-state + Foundry 4-state; Q/F/C/R still baked S2!)
    const structuralBlockers = [];
    if (!unlockedSet.has('river')) {
      structuralBlockers.push('river 未解锁（barter_law 未研，禁止显示斜桥/火盆/货港）');
    } else if ((Number(zs.river) || 0) < 2) {
      structuralBlockers.push(`river=S${Number(zs.river) || 0}（35mm 已烘入满建三拱桥、四火盆与右塔）`);
    } else if (!hasWharf) {
      structuralBlockers.push(hasWatermill
        ? 'river=S2 但仅由水磨达成，缺少 harbor_wharf（例 A 禁入 35mm 货港与装船）'
        : 'river=S2 但缺少 harbor_wharf');
    }

    if (!unlockedSet.has('center') || (Number(zs.center) || 0) < 2) {
      structuralBlockers.push(`center=S${Number(zs.center) || 0}（35mm 中远景已烘入 S2 卫城石墙）`);
    }
    if (!unlockedSet.has('farm') || (Number(zs.farm) || 0) < 2) {
      structuralBlockers.push(`farm=${unlockedSet.has('farm') ? 'S' + (Number(zs.farm) || 0) : '未解锁'}（35mm 右中景已烘入 S2 梯田，未补齐不得放行）`);
    }
    if (!unlockedSet.has('quarry') || (Number(zs.quarry) || 0) < 2) {
      structuralBlockers.push(`quarry=${unlockedSet.has('quarry') ? 'S' + (Number(zs.quarry) || 0) : '未解锁'}（35mm 左上已烘入 S2 采石吊架，未补齐不得放行）`);
    }
    if (!localInd.foundry35mmCovered) {
      structuralBlockers.push(`industry=${localInd.localFoundryState}（仅有土窑无青铜铸炉，缺独立 35mm 土窑层）`);
    }

    // 5. Cross-Era Style & Weather/Season Doubt Check on Baked S2 Zones!
    const styleDoubts = [];
    for (const z of BAKED_NON_SWITCHABLE_L3_ZONES) {
      if ((Number(zes[z]) || 0) !== 2) {
        styleDoubts.push(`${z}.zoneEraStyle=${zes[z]}（35mm 原画已烘入 Era 2 青铜样式）`);
      }
    }
    if (localInd.indStage > 0 && (Number(zes.industry) || 0) !== 2) {
      styleDoubts.push(`industry.zoneEraStyle=${zes.industry}`);
    }
    const weather = snapshot.weather || 'unknown';
    const season = snapshot.season || 'unknown';
    const weatherSeasonDiffersFromWarmSunset = !(weather === 'sunny' && season === 'spring');
    const weatherSeasonNote = weatherSeasonDiffersFromWarmSunset
      ? `快照气候 ${weather}/${season}（35mm 原画为晴朗暖阳黄昏，存在气候/季节画面差异注记）`
      : 'sunny / spring（与基准样本一致）';

    // If any structural blocker exists -> CONSERVATIVE_FALLBACK on L2
    if (structuralBlockers.length > 0) {
      let status = 'CONSERVATIVE_FALLBACK_L2_STRUCTURAL_GAP';
      if (!unlockedSet.has('river')) status = 'CONSERVATIVE_FALLBACK_L2_RIVER_LOCKED';
      else if ((Number(zs.river) || 0) === 2 && !hasWharf) status = 'CONSERVATIVE_FALLBACK_L2_WATERMILL_NO_WHARF';
      else if ((Number(zs.center) || 0) === 2 && (Number(zs.river) || 0) === 2 && hasWharf && ((Number(zs.farm) || 0) < 2 || (Number(zs.quarry) || 0) < 2)) {
        status = 'CONSERVATIVE_FALLBACK_L2_LOCAL_INDUSTRY_ONLY_QF_MISSING';
      }
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'CONSERVATIVE_FALLBACK',
        status,
        l3Allowed: false,
        l2Allowed: true,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: localInd.firingFieldStatus,
        localIndustryAudit: localInd,
        summitAudit: summit,
        blockedLeaks: structuralBlockers,
        styleDoubts,
        weatherSeasonNote,
        reason: `保守回退至 L2（阻断 35mm L3）：${structuralBlockers.join('；')}。`,
        coverageSource: 'L2_FALLBACK',
      };
    }

    // Structural gates ALL cleared! Now check style doubts (F05, F12, F16)!
    if (styleDoubts.length > 0) {
      const foundryClearedStructure = (localInd.localFoundryState === 'bare' || localInd.localFoundryState === 'woodcraft');
      return {
        sampleId: meta.id || null,
        category: meta.category || 'unknown',
        bucket: 'CONSERVATIVE_FALLBACK',
        status: foundryClearedStructure
          ? 'CONSERVATIVE_FALLBACK_L2_STYLE_DOUBT_AFTER_FOUNDRY'
          : 'CONSERVATIVE_FALLBACK_L2_STYLE_DOUBT',
        l3Allowed: false,
        l2Allowed: true,
        isArtDemoOnly: false,
        summitTarget: null,
        foundryTarget: null,
        firingFieldStatus: localInd.firingFieldStatus,
        localIndustryAudit: localInd,
        summitAudit: summit,
        blockedLeaks: [],
        styleDoubts,
        weatherSeasonNote,
        reason: foundryClearedStructure
          ? `左岸工业区已由本实验(${localInd.localFoundryState})解除结构阻断，但因跨时代样式疑点(${styleDoubts.join('、')})及气候(${weather}/${season})，仍保守回退 L2，不虚增 35mm 放行数。`
          : `结构齐备但存在跨时代样式疑点(${styleDoubts.join('、')})及气候(${weather}/${season})，保持 L2 保守回退。`,
        coverageSource: 'L2_STYLE_HOLD',
      };
    }

    // ALL structural + era-style gates PASSED -> ACTUAL_ALLOWED in 35mm L3!
    const isArtDemoOnly = meta.category === 'handcrafted_stress';
    const coverageSource = summit.summitState === 'complete'
      ? 'D_ORIGINAL_3'
      : 'SUMMIT_UNLOCKED_5';

    // Note: Foundry itself adds 0 newly allowed clean samples because all 8 passing samples already have bronze_smelter S2!
    const foundryTarget = localInd.localFoundryState === 'furnace_present'
      ? 'lit' // default visual reference is original lit; UI explicitly marks unlit/lit as DEMO_ONLY_NO_SIM_FIRING_FIELD!
      : localInd.localFoundryState;

    return {
      sampleId: meta.id || null,
      category: meta.category || 'unknown',
      bucket: 'ACTUAL_ALLOWED',
      status: isArtDemoOnly ? 'ALLOWED_L3_35MM_ART_DEMO_ONLY' : 'ALLOWED_L3_35MM',
      l3Allowed: true,
      l2Allowed: true,
      isArtDemoOnly,
      summitTarget: summit.summitState,
      foundryTarget,
      firingFieldStatus: localInd.firingFieldStatus,
      localIndustryAudit: localInd,
      summitAudit: summit,
      blockedLeaks: [],
      styleDoubts: [],
      weatherSeasonNote,
      reason: isArtDemoOnly
        ? `允许查看 35mm 满建参照（手填美术演示样本，非引擎可达存档）；${summit.label} + 左岸有铸炉（停火/点火属视觉演示）。`
        : `满足全部 35mm 门控条件：Q/F/C/R/I 均 S2 且 eraStyle=2 + harbor_wharf + bronze_smelter；${summit.label}（停火/点火属视觉演示，快照无点火字段）。`,
      coverageSource,
    };
  }

  /**
   * Resolves a URL/UI sample query against the loaded registry (61 real + 3 synthetic C13 negative clones).
   * CRITICAL FIX for summit_app.js:187-189:
   *   - null / undefined (no query param) -> defaults to DEFAULT_SAMPLE_ID ('C09_wonder_0pct')
   *   - explicit empty string '' or unknown ID -> ERROR_BLOCKED (NEVER redirects to C09!)
   */
  function resolveBySampleId(sampleIdParam, registryById) {
    const hasExplicitParam = sampleIdParam !== null && sampleIdParam !== undefined;
    if (!hasExplicitParam) {
      const rec = registryById[DEFAULT_SAMPLE_ID];
      if (!rec) {
        return {
          ok: false,
          defaultUsed: true,
          requestedId: null,
          resolvedId: null,
          sample: null,
          plan: {
            sampleId: null,
            category: 'system_error',
            bucket: 'ERROR_BLOCKED',
            status: 'REJECT_DEFAULT_MISSING',
            l3Allowed: false,
            l2Allowed: false,
            isArtDemoOnly: false,
            reason: `默认样本 ${DEFAULT_SAMPLE_ID} 不存在于注册表，已安全阻断。`,
            blockedLeaks: [`默认样本 ${DEFAULT_SAMPLE_ID} 缺失`],
            styleDoubts: [],
          },
        };
      }
      return {
        ok: true,
        defaultUsed: true,
        requestedId: null,
        resolvedId: rec.id,
        sample: rec,
        plan: resolveFoundrySnapshot(rec.snapshot, rec),
      };
    }

    const trimmed = String(sampleIdParam).trim();
    if (!trimmed || !Object.prototype.hasOwnProperty.call(registryById, trimmed)) {
      return {
        ok: false,
        defaultUsed: false,
        requestedId: sampleIdParam,
        resolvedId: null,
        sample: null,
        plan: {
          sampleId: trimmed || '(empty)',
          category: 'unknown_id',
          bucket: 'ERROR_BLOCKED',
          status: 'REJECT_UNKNOWN_SAMPLE_ID',
          l3Allowed: false,
          l2Allowed: false,
          isArtDemoOnly: false,
          summitTarget: null,
          foundryTarget: null,
          firingFieldStatus: 'BLOCKED',
          localIndustryAudit: null,
          summitAudit: null,
          blockedLeaks: [`显式请求的样本 ID "${trimmed || '(空字符串)'}" 未收录于 61 份真实快照或负例注册表`],
          styleDoubts: [],
          weatherSeasonNote: null,
          reason: `安全阻断：未收录样本 ID "${trimmed || '(空字符串)'}"。已修复旧版 summit_app.js:187-189 偷偷回退至 C09 的缺陷，拒绝显示任何城邦或炉区画面。`,
          coverageSource: 'NONE',
          neverRedirectedToC09: true,
        },
      };
    }

    const rec = registryById[trimmed];
    return {
      ok: true,
      defaultUsed: false,
      requestedId: trimmed,
      resolvedId: rec.id,
      sample: rec,
      plan: resolveFoundrySnapshot(rec.snapshot, rec),
    };
  }

  /**
   * Builds the 3 mandatory C13 negative-case clones required by Prerequisite 1:
   *   1) NEG_C13_UNKNOWN_VERSION : schemaVersion -> "9.9.9-unknown"
   *   2) NEG_C13_EMPTY_ERA_STYLE : zoneEraStyle -> {}
   *   3) NEG_C13_FARM_LOCKED     : remove "farm" from unlockedZones
   */
  function buildNegativeC13Clones(c13Sample) {
    const clone = (obj) => JSON.parse(JSON.stringify(obj));

    const negVer = clone(c13Sample);
    negVer.id = 'NEG_C13_UNKNOWN_VERSION';
    negVer.title = '负例 1：C13 副本改未知版本 (schemaVersion="9.9.9-unknown")';
    negVer.category = 'negative_test';
    negVer.snapshot.schemaVersion = '9.9.9-unknown';
    negVer.notes = '基于 C13 合法副本篡改 schemaVersion，验证严格版本门控必须安全阻断。';

    const negStyle = clone(c13Sample);
    negStyle.id = 'NEG_C13_EMPTY_ERA_STYLE';
    negStyle.title = '负例 2：C13 副本清空样式 (zoneEraStyle={})';
    negStyle.category = 'negative_test';
    negStyle.snapshot.zoneEraStyle = {};
    negStyle.notes = '基于 C13 合法副本清空 zoneEraStyle，验证空样式对象必须安全阻断。';

    const negFarm = clone(c13Sample);
    negFarm.id = 'NEG_C13_FARM_LOCKED';
    negFarm.title = '负例 3：C13 副本撤掉农区解锁 (unlockedZones 去 farm)';
    negFarm.category = 'negative_test';
    negFarm.snapshot.unlockedZones = (negFarm.snapshot.unlockedZones || []).filter(z => z !== 'farm');
    negFarm.notes = '基于 C13 合法副本移除 farm 解锁（保留 zoneStages.farm=2），验证旧版仅查 river 解锁的漏洞已修复且安全阻断。';

    return [negVer, negStyle, negFarm];
  }

  return {
    EXPECTED_SCHEMA_VERSION,
    DEFAULT_SAMPLE_ID,
    BRONZE_ART_ZONES,
    validateSnapshotSchema,
    auditLocalIndustryMapping,
    auditSummitState,
    resolveFoundrySnapshot,
    resolveBySampleId,
    buildNegativeC13Clones,
  };
});
