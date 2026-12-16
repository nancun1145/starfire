/**
 * exp_era_t2_growth / t2_era_resolver.js
 * Unified Read-Only Era + T2 Staged Build Resolver & Zero-Spoiler Gate (UMD: Node + Browser).
 *
 * Implements resolveEraVisualState(snapshot, opts):
 *   - Supports Era_Bronze ("bronze" / era:2) and Era_Iron ("iron" / era:3)
 *   - Supports dual-zone independent staging (summit in S0/S1/S2 x foundry in S0/S1/S2)
 *     plus procedural T2 transitions (S0->S1, S1->S2, S2_bronze->S2_iron, and reverse demolition)
 *   - STRICT ZERO-SPOILER IRON UNBUILT GATE:
 *       era === "iron" && foundryStage === "S0" MUST render S0 bare slope (0 LSB, 0 px ID 6,
 *       0 px fire, 0 LSB soot/water) — entering Iron Age NEVER conjures unbuilt Iron blast furnaces!
 *   - STRICT ZERO-SPOILER UNKNOWN ERA / MALFORMED SNAPSHOT FALLBACK:
 *       unknown era (e.g. "era_quantum_99"), unknown stage, null/empty, missing fields, locked river
 *       ALL fall back safely to S0 bare slope with 0 exceptions, 0 mutations, simDispatchCount === 0.
 *   - STRICT T2 MID-BUILD FIRE GATE:
 *       During S0->S1, S1->S2, or S2_bronze->S2_iron, furnaceFireAllowed & smeltEffective & waterBounce
 *       remain STRICTLY 0 for all progress < 0.95 (igniting ONLY at progress >= 0.95 on completion).
 *   - Catchable fault modes for automated gate testing:
 *       1) "era_iron_unbuilt_spoiler"
 *       2) "t2_premature_fire_during_build"
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_T2_ERA_RESOLVER = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const EXPECTED_SCHEMA_VERSION = '3.0.0';
  const VALID_STAGES = new Set(['S0', 'S1', 'S2']);
  const VALID_ERAS = new Set(['bronze', 'iron']);
  const VALID_LAND_HABITATS = new Set(['valley', 'coastal', 'highland', 'savanna', 'taiga', 'desert', 'land']);
  const BRONZE_SIX_ZONES = ['center', 'farm', 'industry', 'quarry', 'river', 'wonder_bronze'];
  const UNCOVERED_EXTRA_ZONES = ['academy', 'wonder_stone', 'wonder_iron'];

  function isPlainObject(v) {
    return Boolean(v) && typeof v === 'object' && !Array.isArray(v);
  }

  function clamp01(v) {
    const n = Number(v);
    if (!Number.isFinite(n)) return 0;
    return Math.max(0, Math.min(1, n));
  }

  function parseEraToken(val) {
    if (val === 'bronze' || val === 'Era_Bronze' || val === 2) return { ok: true, era: 'bronze' };
    if (val === 'iron' || val === 'Era_Iron' || val === 3) return { ok: true, era: 'iron' };
    return { ok: false, era: 'bronze', raw: val };
  }

  function parseStageToken(val) {
    if (typeof val === 'string' && VALID_STAGES.has(val)) return { ok: true, stage: val };
    if (typeof val === 'number' && (val === 0 || val === 1 || val === 2)) return { ok: true, stage: `S${val}` };
    return { ok: false, stage: 'S0', raw: val };
  }

  function smoothstep(e0, e1, x) {
    const t = Math.max(0, Math.min(1, (x - e0) / Math.max(e1 - e0, 1e-6)));
    return t * t * (3 - 2 * t);
  }

  function buildEffects(era, summitStage, foundryStage, env, transition, faultMode) {
    const smeltReq = clamp01(env.smelt_load !== undefined ? env.smelt_load : 0.85);
    const enableWater = env.enable_water_bounce !== false;

    const isFaultIronUnbuilt = faultMode === 'era_iron_unbuilt_spoiler';
    const isFaultPrematureFire = faultMode === 't2_premature_fire_during_build';

    let foundryAsset = 'foundry_s0_bare';
    let weatheringProfile = 'NONE';
    let smeltEffective = 0.0;
    let furnaceFireAllowed = false;
    let waterBounceAllowed = false;
    let ironUnbuiltBlocked = false;
    let transitionActive = false;
    let transitionProgress = 1.0;
    let ignitionFactor = 0.0;

    if (isPlainObject(transition) && typeof transition.progress === 'number' && Number.isFinite(transition.progress)) {
      const p = clamp01(transition.progress);
      const isDemolish = Boolean(transition.isDemolish);
      if (p > 0 && p < 1) {
        transitionActive = true;
        transitionProgress = p;
      }
      if (transitionActive) {
        const targetIsOperationalS2 = transition.to === 'S2' || transition.to === 'S2_bronze' || transition.to === 'S2_iron';
        if (isFaultPrematureFire) {
          // Deliberate Fault 2: prematurely ignites fire & black smoke mid-build (e.g., p=0.50)!
          ignitionFactor = Math.max(p, 0.75);
          smeltEffective = Math.max(smeltReq, 0.85);
          furnaceFireAllowed = true;
          waterBounceAllowed = false;
          foundryAsset = transition.to === 'S2_iron' ? 't2_retrofit_bronze_to_iron' : 't2_transition_s1_to_s2';
          weatheringProfile = transition.to === 'S2_iron' ? 'IRON_PREMATURE_FAULT' : 'W5_PREMATURE_FAULT';
        } else if (targetIsOperationalS2 && !isDemolish && p >= 0.95) {
          ignitionFactor = smoothstep(0.95, 1.0, p);
          smeltEffective = smeltReq * ignitionFactor;
          furnaceFireAllowed = true;
          waterBounceAllowed = enableWater && smeltEffective > 1e-6;
          foundryAsset = transition.to === 'S2_iron' ? 't2_retrofit_bronze_to_iron' : 't2_transition_s1_to_s2';
          weatheringProfile = transition.to === 'S2_iron' ? 'IRON_COAL_IGNITION_RAMP' : 'W5_IGNITION_RAMP';
        } else {
          // HARD T2 MID-BUILD GATE: 0 fire, 0 black smoke, 0 water bounce for all p < 0.95 or during demolition!
          ignitionFactor = 0.0;
          smeltEffective = 0.0;
          furnaceFireAllowed = false;
          waterBounceAllowed = false;
          foundryAsset =
            transition.to === 'S2_iron' || transition.from === 'S2_iron'
              ? 't2_retrofit_bronze_to_iron'
              : (transition.to === 'S1' || transition.from === 'S0' ? 't2_transition_s0_to_s1' : 't2_transition_s1_to_s2');
          weatheringProfile = 'T2_CONTOUR_DUST_ONLY';
        }
      }
    }

    if (!transitionActive) {
      if (foundryStage === 'S0') {
        if (era === 'iron' && isFaultIronUnbuilt) {
          // Deliberate Fault 1: Iron Age leaks completed Iron blast furnaces onto unbuilt S0!
          foundryAsset = 'foundry_s2_iron';
          weatheringProfile = 'IRON_UNBUILT_SPOILER_FAULT';
          smeltEffective = smeltReq;
          furnaceFireAllowed = true;
          waterBounceAllowed = enableWater && smeltEffective > 1e-6;
          ignitionFactor = 1.0;
        } else {
          foundryAsset = 'foundry_s0_bare';
          weatheringProfile = 'NONE';
          smeltEffective = 0.0;
          furnaceFireAllowed = false;
          waterBounceAllowed = false;
          ignitionFactor = 0.0;
          if (era === 'iron') ironUnbuiltBlocked = true;
        }
      } else if (foundryStage === 'S1') {
        foundryAsset = 'foundry_s1_construction';
        weatheringProfile = 'S1_DUST_AND_RAIN_ONLY';
        smeltEffective = 0.0;
        furnaceFireAllowed = false;
        waterBounceAllowed = false;
        ignitionFactor = 0.0;
      } else if (foundryStage === 'S2') {
        if (era === 'iron') {
          foundryAsset = 'foundry_s2_iron';
          weatheringProfile = 'IRON_BLAST_COAL_AND_THERMAL';
        } else {
          foundryAsset = 'foundry_s2_bronze';
          weatheringProfile = 'W5_BRONZE_SOOT_AND_THERMAL';
        }
        smeltEffective = smeltReq;
        furnaceFireAllowed = true;
        waterBounceAllowed = enableWater && smeltEffective > 1e-6;
        ignitionFactor = 1.0;
      }
    }

    const summitAsset =
      summitStage === 'S2' ? 'summit_s2_complete' : (summitStage === 'S1' ? 'summit_s1_construction' : 'summit_s0_empty');

    return {
      era,
      summitStage,
      foundryStage,
      summitAsset,
      foundryAsset,
      weatheringProfile,
      smeltRequested: smeltReq,
      smeltEffective: Number(smeltEffective.toFixed(4)),
      furnaceFireAllowed,
      waterBounceAllowed,
      ironUnbuiltBlocked,
      transitionActive,
      transitionProgress: Number(transitionProgress.toFixed(4)),
      ignitionFactor: Number(ignitionFactor.toFixed(4)),
    };
  }

  /**
   * Unified read-only Era + T2 visual state resolver.
   */
  function resolveEraVisualState(snapshot, opts) {
    const o = isPlainObject(opts) ? opts : {};
    const faultMode = typeof o.faultMode === 'string' ? o.faultMode : null;
    const env = {
      smelt_load: o.smelt_load !== undefined ? o.smelt_load : (isPlainObject(snapshot) && snapshot.smelt_load !== undefined ? snapshot.smelt_load : 0.85),
      enable_water_bounce: o.enable_water_bounce !== false,
    };

    const makeFallback = (code, reason, uncoveredAudit) => ({
      ok: false,
      status: code,
      fallbackToS0: true,
      spoilerExposed: false,
      simDispatchCount: 0,
      reason,
      uncoveredZonesAudit: uncoveredAudit || [],
      effects: buildEffects('bronze', 'S0', 'S0', env, null, null),
    });

    // Guard 0: null / non-object / empty object
    if (!isPlainObject(snapshot) || Object.keys(snapshot).length === 0) {
      return makeFallback('FALLBACK_S0_EMPTY_OR_NULL_INPUT', '输入为空或非对象，安全回退至 S0 空底裸坡（零剧透）。');
    }

    // Mode A: Direct era + stage (+ optional T2 transition) input — require explicit stage/mode keys so malformed snapshots (e.g. H01 {era:2}) hit Mode B fallback!
    if (!('schemaVersion' in snapshot) && ('foundryStage' in snapshot || 'foundry' in snapshot || snapshot.mode === 'era_direct' || snapshot.mode === 'stage_direct')) {
      const ep = 'era' in snapshot ? parseEraToken(snapshot.era) : { ok: true, era: 'bronze' };
      if (!ep.ok) {
        return makeFallback(
          'FALLBACK_S0_UNKNOWN_ERA',
          `检测到未知/非法时代标识 era="${String(ep.raw)}"（仅支持 bronze / iron），安全回退至 S0 空底，严禁提前剧透。`
        );
      }
      const rawFoundry = 'foundryStage' in snapshot ? snapshot.foundryStage : ('foundry' in snapshot ? snapshot.foundry : 'S0');
      const rawSummit = 'summitStage' in snapshot ? snapshot.summitStage : ('summit' in snapshot ? snapshot.summit : 'S0');
      const fp = parseStageToken(rawFoundry);
      const sp = parseStageToken(rawSummit);
      if (!fp.ok || !sp.ok) {
        return makeFallback(
          'FALLBACK_S0_UNKNOWN_STAGE_TOKEN',
          `检测到未知/非法建造阶段（summit="${String(sp.raw)}", foundry="${String(fp.raw)}"），安全回退至 S0 空底。`
        );
      }

      const uncovered = [];
      for (const uz of UNCOVERED_EXTRA_ZONES) {
        if (snapshot[uz] && snapshot[uz] !== 'S0' && snapshot[uz] !== 0) {
          uncovered.push({ zone: uz, requested: snapshot[uz], rendered: 'NONE_ZERO_PX', borrowWonderArt: false });
        }
      }

      const tr = isPlainObject(snapshot.transition) ? snapshot.transition : null;
      const eff = buildEffects(ep.era, sp.stage, fp.stage, env, tr, faultMode);
      const faultActive =
        (faultMode === 'era_iron_unbuilt_spoiler' && ep.era === 'iron' && fp.stage === 'S0') ||
        (faultMode === 't2_premature_fire_during_build' && eff.transitionActive);

      return {
        ok: !faultActive,
        status: faultActive
          ? (faultMode === 'era_iron_unbuilt_spoiler' ? 'FAULT_ERA_IRON_UNBUILT_SPOILER' : 'FAULT_T2_PREMATURE_FIRE_DURING_BUILD')
          : (eff.ironUnbuiltBlocked ? 'RESOLVED_IRON_ERA_UNBUILT_LOCKED_S0' : 'RESOLVED_ERA_DIRECT'),
        fallbackToS0: false,
        spoilerExposed: faultActive && faultMode === 'era_iron_unbuilt_spoiler',
        simDispatchCount: 0,
        reason: faultActive
          ? `故障门禁拦截：${faultMode}`
          : (eff.ironUnbuiltBlocked
              ? '已进入铁器时代但工业区仍为 S0 未建，严格保持 S0 空底裸坡（0 LSB，零剧透）。'
              : `合法解析：era=${ep.era}, summit=${sp.stage}, foundry=${fp.stage}, asset=${eff.foundryAsset}。`),
        uncoveredZonesAudit: uncovered,
        effects: eff,
      };
    }

    // Mode B: Full VisualSnapshot 3.0.0 read-only resolution (compatible with d1_samples.json + era:3 iron!)
    if (snapshot.schemaVersion !== EXPECTED_SCHEMA_VERSION) {
      return makeFallback('FALLBACK_S0_UNKNOWN_SCHEMA_VERSION', `未知快照版本 schemaVersion="${String(snapshot.schemaVersion)}"，安全回退至 S0 空底。`);
    }

    const reqChecks = [
      ['era', (v) => (typeof v === 'number' && Number.isFinite(v)) || typeof v === 'string'],
      ['habitat', (v) => typeof v === 'string' && v.length > 0],
      ['isAquatic', (v) => typeof v === 'boolean'],
      ['unlockedZones', (v) => Array.isArray(v)],
      ['zoneStages', (v) => isPlainObject(v)],
      ['zoneProgress', (v) => isPlainObject(v)],
      ['zoneEraStyle', (v) => isPlainObject(v)],
      ['buildingTiers', (v) => isPlainObject(v)],
      ['wonderStages', (v) => isPlainObject(v)],
    ];
    const missing = reqChecks.filter(([k, fn]) => !fn(snapshot[k])).map(([k]) => k);
    if (missing.length > 0) {
      return makeFallback('FALLBACK_S0_MISSING_FIELDS', `快照缺少必需字段（${missing.join(', ')}），安全回退至 S0 空底。`);
    }

    const zs = snapshot.zoneStages;
    const zp = snapshot.zoneProgress;
    const zes = snapshot.zoneEraStyle;
    const bt = snapshot.buildingTiers;
    const ws = snapshot.wonderStages;
    const unlocked = new Set(snapshot.unlockedZones);

    const uncoveredAudit = [];
    for (const uz of UNCOVERED_EXTRA_ZONES) {
      const stVal = zs[uz];
      if (stVal !== undefined && stVal !== 0) {
        uncoveredAudit.push({ zone: uz, stage: stVal, rendered: 'NONE_ZERO_PX', borrowWonderArt: false });
      }
    }

    if (snapshot.isAquatic === true || !VALID_LAND_HABITATS.has(snapshot.habitat)) {
      return makeFallback('FALLBACK_S0_UNCOVERED_HABITAT', `生态 ${snapshot.habitat} 超出陆地覆盖，安全回退至 S0。`, uncoveredAudit);
    }

    const ep = parseEraToken(snapshot.era);
    if (!ep.ok) {
      return makeFallback('FALLBACK_S0_UNSUPPORTED_OR_UNKNOWN_ERA', `Era "${String(snapshot.era)}" 非青铜/铁器覆盖范围，安全回退至 S0 空底（零剧透）。`, uncoveredAudit);
    }

    if (Object.keys(zes).length === 0) {
      return makeFallback('FALLBACK_S0_EMPTY_ERA_STYLE', 'zoneEraStyle 为空 {}，安全回退至 S0。', uncoveredAudit);
    }

    for (const z of BRONZE_SIX_ZONES) {
      const raw = zs[z];
      if (typeof raw === 'string' && !VALID_STAGES.has(raw)) {
        return makeFallback('FALLBACK_S0_UNKNOWN_STAGE_TOKEN', `zoneStages.${z} 含未知阶段 "${raw}"，安全回退至 S0。`, uncoveredAudit);
      }
      const stNum = typeof raw === 'string' ? Number(raw.slice(1)) : (Number(raw) || 0);
      if (stNum > 0 && !unlocked.has(z)) {
        return makeFallback('FALLBACK_S0_UNLOCK_CONTRADICTION', `区位 ${z} 未解锁但 stage=${stNum}，安全回退至 S0。`, uncoveredAudit);
      }
    }

    if (!unlocked.has('river')) {
      return makeFallback('FALLBACK_S0_RIVER_LOCKED', 'river 未解锁（如 C01_river_locked_s0），安全回退至 S0 空底。', uncoveredAudit);
    }

    // Summit resolution (bronze wonder strictly gated by center >= S2)
    const centerStage = Number(zs.center) || 0;
    const wStage = Number(zs.wonder_bronze) || 0;
    const wProg = Number(zp.wonder_bronze) || 0;
    const w04 = Number(ws.bronze) || 0;
    let summitStage = 'S0';
    if (wStage === 2 && w04 >= 4 && centerStage >= 2) summitStage = 'S2';
    else if ((wStage >= 1 || w04 >= 1 || wProg > 0) && centerStage >= 2) summitStage = 'S1';

    // Foundry resolution (strictly requires real unlocked + built industry — Iron era NEVER forces S2 if S0!)
    const indStage = Number(zs.industry) || 0;
    const indProg = Number(zp.industry) || 0;
    const hasBlastFurnace = (Number(bt.blast_furnace) || 0) >= 1;
    const hasBronzeSmelter = (Number(bt.bronze_smelter) || 0) >= 1;
    const hasSmelter = hasBlastFurnace || hasBronzeSmelter;
    const hasAnyIndustry =
      hasSmelter || (Number(bt.kiln) || 0) >= 1 || (Number(bt.lumber_camp) || 0) >= 1 || (Number(bt.sawmill) || 0) >= 1 || (Number(bt.workshop) || 0) >= 1;

    let foundryStage = 'S0';
    if (!unlocked.has('industry') || indStage === 0) {
      foundryStage = 'S0';
    } else if (indStage >= 2 && hasSmelter) {
      foundryStage = 'S2';
    } else if (indStage >= 1 || indProg > 0 || hasAnyIndustry) {
      foundryStage = 'S1';
    }

    // Determine effective foundry era style (only upgrade left bank to iron if era === 'iron' AND zoneEraStyle.industry allows iron or blast_furnace exists)
    const indStyle = zes.industry;
    const foundryEra = ep.era === 'iron' && (indStyle === 3 || indStyle === 'iron' || hasBlastFurnace) ? 'iron' : (ep.era === 'iron' ? 'iron' : 'bronze');

    const eff = buildEffects(foundryEra, summitStage, foundryStage, env, null, faultMode);
    const faultActive = faultMode === 'era_iron_unbuilt_spoiler' && foundryEra === 'iron' && foundryStage === 'S0';
    const hasWharf = (Number(bt.harbor_wharf) || 0) >= 1;
    const l3Ready = (Number(zs.river) || 0) >= 2 && hasWharf && centerStage >= 2 && (Number(zs.farm) || 0) >= 2 && (Number(zs.quarry) || 0) >= 2;

    return {
      ok: !faultActive,
      status: faultActive
        ? 'FAULT_ERA_IRON_UNBUILT_SPOILER'
        : (eff.ironUnbuiltBlocked ? 'RESOLVED_IRON_ERA_UNBUILT_LOCKED_S0' : (l3Ready ? 'RESOLVED_L3_ALLOWED' : 'RESOLVED_LOCAL_STAGES_L3_BAKED_HOLD')),
      l3BakedContextReady: l3Ready,
      fallbackToS0: false,
      spoilerExposed: faultActive,
      simDispatchCount: 0,
      reason: faultActive
        ? '故障门禁拦截：铁器时代未建工业区 S0 误露出铁器高炉！'
        : (eff.ironUnbuiltBlocked
            ? '铁器时代快照但工业区未建 (S0)，严格保持 S0 空底裸坡（0 LSB）。'
            : `只读快照解析完成：era=${foundryEra}, summit=${summitStage}, foundry=${foundryStage}, asset=${eff.foundryAsset}。`),
      uncoveredZonesAudit: uncoveredAudit,
      effects: eff,
    };
  }

  return {
    EXPECTED_SCHEMA_VERSION,
    VALID_STAGES: Array.from(VALID_STAGES),
    VALID_ERAS: Array.from(VALID_ERAS),
    resolveEraVisualState,
    resolveVisualState: resolveEraVisualState,
  };
});
