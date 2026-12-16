/**
 * exp_visual_states_s1 / s1_resolver.js
 * Unified Read-Only Visual State Resolver & Zero-Spoiler Gate (UMD: Node + Browser).
 *
 * Implements resolveVisualState(snapshot, opts) following v4 Ch.10 & exp_visual_states_d schema 3.0.0:
 *   - Supports dual-zone independent staging: summit in {S0, S1, S2} x foundry in {S0, S1, S2}
 *   - Strictly read-only: NEVER mutates input snapshot; simDispatchCount === 0 always.
 *   - Zero-spoiler fallback: unknown/illegal stage strings (e.g. "S9_FUTURE_ORBITAL"),
 *     missing fields, null/empty inputs, bad schemaVersion, locked zones (C01_river_locked_s0),
 *     non-Era-2, or aquatic habitats ALL safely fall back to S0 (zero S1/S2 exposure, 0 exceptions).
 *   - Never borrows wonder art for academy / wonder_stone / wonder_iron (tracked separately).
 *   - Enforces stage-coupled weathering / fire / shadow / water-bounce gates:
 *       S0 -> soot=0, rain_on_foundry=0, fire=0, shadow=0, water_bounce=0, picking_id6=0
 *       S1 -> smelt_effective=0 (NO smelting black smoke / NO fire / NO water bounce),
 *             construction dust & real rain G + scaffolding contact shadow + S1 picking_id6 allowed
 *       S2 -> full W5 left-bank R soot + G heat-dry + maintenance + furnace fire + S2-only nearshore water bounce
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_S1_RESOLVER = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const EXPECTED_SCHEMA_VERSION = '3.0.0';
  const VALID_STAGES = new Set(['S0', 'S1', 'S2']);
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

  function clampDry(v) {
    const n = Number(v);
    if (!Number.isFinite(n)) return 90;
    return Math.max(0, Math.min(90, n));
  }

  function parseExplicitStageToken(val) {
    if (typeof val === 'string' && VALID_STAGES.has(val)) {
      return { ok: true, stage: val };
    }
    if (typeof val === 'number' && (val === 0 || val === 1 || val === 2)) {
      return { ok: true, stage: `S${val}` };
    }
    return { ok: false, stage: 'S0', raw: val };
  }

  function buildStageEffects(summitStage, foundryStage, env, faultMode) {
    const smeltReq = clamp01(env.smelt_load);
    const rainReq = clamp01(env.rain_wetness);
    const dryMin = clampDry(env.dry_time_min !== undefined ? env.dry_time_min : 90);
    const maint = clamp01(env.maintenance);
    const dustReq = clamp01(env.construction_dust !== undefined ? env.construction_dust : 0.45);
    const waterGlowToggle = env.enable_water_bounce !== false;

    const isFaultS1Smoke = faultMode === 's1_premature_smoke_and_fire';

    let smeltEffective = 0.0;
    let w5SootAllowed = false;
    let s1DustRainAllowed = false;
    let furnaceFireAllowed = false;
    let foundryShadowMode = 'NONE';
    let waterBounceAllowed = false;
    let foundryPickingMode = 'NONE_ID6_0PX';

    if (foundryStage === 'S0') {
      smeltEffective = 0.0;
      w5SootAllowed = false;
      s1DustRainAllowed = false;
      furnaceFireAllowed = false;
      foundryShadowMode = 'NONE';
      waterBounceAllowed = false;
      foundryPickingMode = 'NONE_ID6_0PX';
    } else if (foundryStage === 'S1') {
      if (isFaultS1Smoke) {
        // Deliberate fault injection to prove machine gate catches premature S1 smoke & fire!
        smeltEffective = Math.max(smeltReq, 0.85);
        w5SootAllowed = true;
        s1DustRainAllowed = true;
        furnaceFireAllowed = true;
        foundryShadowMode = 'SCAFFOLDING_CONTACT';
        waterBounceAllowed = false;
        foundryPickingMode = 'S1_CONSTRUCTION_ID6';
      } else {
        smeltEffective = 0.0; // HARD GATE: S1 construction NEVER emits smelting soot!
        w5SootAllowed = false;
        s1DustRainAllowed = true;
        furnaceFireAllowed = false;
        foundryShadowMode = 'SCAFFOLDING_CONTACT';
        waterBounceAllowed = false;
        foundryPickingMode = 'S1_CONSTRUCTION_ID6';
      }
    } else if (foundryStage === 'S2') {
      smeltEffective = smeltReq;
      w5SootAllowed = true;
      s1DustRainAllowed = false;
      furnaceFireAllowed = true;
      foundryShadowMode = 'COMPLETE_FOUNDRY';
      waterBounceAllowed = waterGlowToggle && smeltEffective > 1e-6;
      foundryPickingMode = 'S2_COMPLETE_ID6';
    }

    const summitPickingMode =
      summitStage === 'S2'
        ? 'S2_COMPLETE_ID8'
        : (summitStage === 'S1' ? 'S1_CONSTRUCTION_ID8' : 'NONE_ID8_0PX');

    return {
      summitStage,
      foundryStage,
      smeltRequested: smeltReq,
      smeltEffective,
      w5SootAllowed,
      s1DustRainAllowed,
      constructionDust: foundryStage === 'S1' ? dustReq : 0.0,
      rainWetness: rainReq,
      dryTimeMin: dryMin,
      maintenance: maint,
      furnaceFireAllowed,
      foundryShadowMode,
      waterBounceAllowed,
      summitPickingMode,
      foundryPickingMode,
    };
  }

  /**
   * Unified read-only visual state resolver.
   * Supports:
   *   1) Full VisualSnapshot 3.0.0 objects (from d1_samples.json / sim-core-v3)
   *   2) Direct stage-command inputs ({ mode: 'stage_direct', summit: 'S1', foundry: 'S2', ... })
   * Any unknown/illegal stage string, missing fields, empty object, locked zone, or invalid schema
   * safely falls back to { summit: 'S0', foundry: 'S0' } with zero exceptions and simDispatchCount = 0.
   */
  function resolveVisualState(snapshot, opts) {
    const o = isPlainObject(opts) ? opts : {};
    const faultMode = typeof o.faultMode === 'string' ? o.faultMode : null;
    const env = {
      smelt_load: o.smelt_load !== undefined ? o.smelt_load : (isPlainObject(snapshot) && snapshot.smelt_load !== undefined ? snapshot.smelt_load : 0.0),
      rain_wetness: o.rain_wetness !== undefined ? o.rain_wetness : (isPlainObject(snapshot) && snapshot.rain_wetness !== undefined ? snapshot.rain_wetness : 0.0),
      dry_time_min: o.dry_time_min !== undefined ? o.dry_time_min : (isPlainObject(snapshot) && snapshot.dry_time_min !== undefined ? snapshot.dry_time_min : 90.0),
      maintenance: o.maintenance !== undefined ? o.maintenance : (isPlainObject(snapshot) && snapshot.maintenance !== undefined ? snapshot.maintenance : 0.0),
      construction_dust: o.construction_dust !== undefined ? o.construction_dust : 0.45,
      enable_water_bounce: o.enable_water_bounce !== false,
    };

    const makeFallback = (code, reason, uncoveredAudit) => {
      // Deliberate Fault 2: unknown_state_spoiler_leak ignores S0 fallback and leaks S2 wonder+foundry!
      const leaked = faultMode === 'unknown_state_spoiler_leak';
      const sSt = leaked ? 'S2' : 'S0';
      const fSt = leaked ? 'S2' : 'S0';
      return {
        ok: false,
        status: leaked ? 'FAULT_UNKNOWN_STATE_SPOILER_LEAK' : code,
        fallbackToS0: !leaked,
        spoilerExposed: leaked,
        simDispatchCount: 0,
        reason,
        uncoveredZonesAudit: uncoveredAudit || [],
        effects: buildStageEffects(sSt, fSt, env, faultMode),
      };
    };

    // Guard 0: null / non-object / empty object
    if (!isPlainObject(snapshot) || Object.keys(snapshot).length === 0) {
      return makeFallback('FALLBACK_S0_EMPTY_OR_NULL_INPUT', '输入为空或非对象，安全回退至双区 S0 空底（零剧透）。');
    }

    // Mode A: Direct stage-string resolution (used by 9-state matrix & unknown-stage string tests)
    if (snapshot.mode === 'stage_direct' || ('summit' in snapshot && !('schemaVersion' in snapshot))) {
      const sp = parseExplicitStageToken(snapshot.summit);
      const fp = parseExplicitStageToken(snapshot.foundry);
      if (!sp.ok || !fp.ok) {
        const bad = [];
        if (!sp.ok) bad.push(`summit="${String(sp.raw)}"`);
        if (!fp.ok) bad.push(`foundry="${String(fp.raw)}"`);
        return makeFallback(
          'FALLBACK_S0_UNKNOWN_STAGE_TOKEN',
          `检测到未知/非法阶段字符串（${bad.join(', ')}），强制安全回退至 S0 空底，严禁提前剧透未来建筑。`
        );
      }
      const uncovered = [];
      if (snapshot.academy && snapshot.academy !== 'S0') {
        uncovered.push({ zone: 'academy', requested: snapshot.academy, rendered: 'NONE_ZERO_PX', borrowWonderArt: false });
      }
      return {
        ok: true,
        status: faultMode === 's1_premature_smoke_and_fire' ? 'FAULT_S1_PREMATURE_SMOKE_AND_FIRE' : 'RESOLVED_STAGE_DIRECT',
        fallbackToS0: false,
        spoilerExposed: false,
        simDispatchCount: 0,
        reason: `合法直控双区状态：summit=${sp.stage}, foundry=${fp.stage}。`,
        uncoveredZonesAudit: uncovered,
        effects: buildStageEffects(sp.stage, fp.stage, env, faultMode),
      };
    }

    // Mode B: Full VisualSnapshot 3.0.0 read-only resolution
    if (snapshot.schemaVersion !== EXPECTED_SCHEMA_VERSION) {
      return makeFallback(
        'FALLBACK_S0_UNKNOWN_SCHEMA_VERSION',
        `未知快照版本 schemaVersion="${String(snapshot.schemaVersion)}"（仅支持 "${EXPECTED_SCHEMA_VERSION}"），安全回退至 S0 空底。`
      );
    }

    const reqChecks = [
      ['era', (v) => typeof v === 'number' && Number.isFinite(v)],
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

    // Track uncovered extra zones (academy / wonder_stone / wonder_iron) — NEVER borrow wonder art!
    const uncoveredAudit = [];
    for (const uz of UNCOVERED_EXTRA_ZONES) {
      const stVal = zs[uz];
      if (stVal !== undefined && stVal !== 0) {
        uncoveredAudit.push({
          zone: uz,
          stage: stVal,
          rendered: 'NONE_ZERO_PX',
          borrowWonderArt: false,
          note: `${uz} 为未覆盖区位，严禁借用山顶青铜奇观或铸坊素材。`,
        });
      }
    }

    // Validate no illegal string values inside zoneStages
    for (const z of BRONZE_SIX_ZONES) {
      const raw = zs[z];
      if (typeof raw === 'string' && !VALID_STAGES.has(raw)) {
        return makeFallback(
          'FALLBACK_S0_UNKNOWN_STAGE_TOKEN',
          `zoneStages.${z} 含未知阶段字符串 "${raw}"，安全回退至 S0 空底。`,
          uncoveredAudit
        );
      }
    }

    // Habitat & Era gate
    if (snapshot.isAquatic === true || !VALID_LAND_HABITATS.has(snapshot.habitat)) {
      return makeFallback('FALLBACK_S0_UNCOVERED_HABITAT', `生态 ${snapshot.habitat} (isAquatic=${snapshot.isAquatic}) 超出陆地青铜覆盖，安全回退至 S0。`, uncoveredAudit);
    }
    if (snapshot.era !== 2) {
      return makeFallback('FALLBACK_S0_NON_ERA2', `Era ${snapshot.era} 非 Era 2 青铜时代，安全回退至 S0（零青铜建筑剧透）。`, uncoveredAudit);
    }
    if (Object.keys(zes).length === 0) {
      return makeFallback('FALLBACK_S0_EMPTY_ERA_STYLE', 'zoneEraStyle 为空对象 {}，安全回退至 S0。', uncoveredAudit);
    }

    // Check unlock-stage contradictions (e.g. built stage > 0 while zone not in unlockedZones)
    for (const z of BRONZE_SIX_ZONES) {
      const stNum = typeof zs[z] === 'string' ? Number(zs[z].slice(1)) : (Number(zs[z]) || 0);
      if (stNum > 0 && !unlocked.has(z)) {
        return makeFallback(
          'FALLBACK_S0_UNLOCK_CONTRADICTION',
          `区位 ${z} 未解锁但 stage=${stNum}，存在解锁矛盾，安全回退至 S0 空底。`,
          uncoveredAudit
        );
      }
    }

    // Forbidden / locked river harbor gate (e.g., C01_river_locked_s0): never expose L3 bridge/foundry/wonder!
    if (!unlocked.has('river')) {
      return makeFallback(
        'FALLBACK_S0_RIVER_LOCKED',
        'river 未解锁（如 C01_river_locked_s0），禁止提前露出 35mm 河港/铸坊/奇观，安全回退至 S0 空底。',
        uncoveredAudit
      );
    }

    // Resolve Summit stage from dual fields (wonderStages.bronze + zoneStages.wonder_bronze + zoneProgress.wonder_bronze)
    // Strictly requires center === S2 to show wonder (per exp_visual_states_d contract)
    const centerStage = Number(zs.center) || 0;
    const wStage = Number(zs.wonder_bronze) || 0;
    const wProg = Number(zp.wonder_bronze) || 0;
    const w04 = Number(ws.bronze) || 0;
    let summitStage = 'S0';
    let summitConflict = null;
    if (wStage === 2 && w04 >= 4) {
      if (centerStage >= 2) summitStage = 'S2';
      else summitConflict = 'center<S2 冲突，隐藏奇观安全回退 S0';
    } else if (wStage >= 1 || w04 >= 1 || wProg > 0) {
      if (centerStage >= 2) summitStage = 'S1';
      else summitConflict = 'center<S2 冲突，隐藏奇观脚手架回退 S0';
    }

    // Resolve Foundry stage from industry zoneStages + buildingTiers (strictly checking kiln / bronze_smelter!)
    const indStage = Number(zs.industry) || 0;
    const indProg = Number(zp.industry) || 0;
    const hasKiln = (Number(bt.kiln) || 0) >= 1;
    const hasSmelter = (Number(bt.bronze_smelter) || 0) >= 1 || (Number(bt.blast_furnace) || 0) >= 1;
    const hasAnyIndustry =
      hasSmelter || hasKiln || (Number(bt.lumber_camp) || 0) >= 1 || (Number(bt.sawmill) || 0) >= 1 || (Number(bt.workshop) || 0) >= 1;

    let foundryStage = 'S0';
    if (!unlocked.has('industry') || indStage === 0) {
      foundryStage = 'S0';
    } else if (indStage >= 2 && hasSmelter) {
      foundryStage = 'S2';
    } else if (indStage >= 1 || indProg > 0 || hasAnyIndustry) {
      // Industry unlocked & under development (or S1 kiln/woodcraft without finished bronze smelter) -> S1 construction!
      foundryStage = 'S1';
    }

    // L3 full-frame entry eligibility (honest check: river wharf + center/farm/quarry S2)
    const hasWharf = (Number(bt.harbor_wharf) || 0) >= 1;
    const l3BakedContextReady =
      (Number(zs.river) || 0) >= 2 && hasWharf && centerStage >= 2 && (Number(zs.farm) || 0) >= 2 && (Number(zs.quarry) || 0) >= 2;

    const status = l3BakedContextReady ? 'RESOLVED_L3_ALLOWED' : 'RESOLVED_LOCAL_STAGES_L3_BAKED_HOLD';
    return {
      ok: true,
      status,
      l3BakedContextReady,
      fallbackToS0: false,
      spoilerExposed: false,
      simDispatchCount: 0,
      summitConflict,
      reason: l3BakedContextReady
        ? `快照通过 Era 2 陆地与完整 L3 门控：summit=${summitStage}, foundry=${foundryStage}。`
        : `局部阶段解析为 summit=${summitStage}, foundry=${foundryStage}（其余烘烤区未满建，按 D 规范在全景保持 L2 回退）。`,
      uncoveredZonesAudit: uncoveredAudit,
      effects: buildStageEffects(summitStage, foundryStage, env, faultMode),
    };
  }

  return {
    EXPECTED_SCHEMA_VERSION,
    VALID_STAGES: Array.from(VALID_STAGES),
    resolveVisualState,
  };
});
