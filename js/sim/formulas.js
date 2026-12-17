// 星火 Sim Core V3 · 纯数学公式核心（Era 0 演化、老建筑演化与高蠕变、物理仓容池 m³、产业网完整度与三域生态、三层制度与四大阶级、严格守恒产耗与透明账本）
// 0 DOM / 0 WebGL / 0 副作用
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/index'), require('./prestige'));
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    const v3 = root.STARFIRE_V3;
    v3.formulas = factory(v3.data, v3.prestige);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, PRESTIGE) {
  'use strict';

  function clamp(v, lo, hi) {
    if (!Number.isFinite(v)) return lo;
    return v < lo ? lo : (v > hi ? hi : v);
  }

  // =========================================================================
  // 0. Era 0 史前演化完整纯逻辑公式（A1 活体种群×5阶生态带 K + B 行星生态瓶 + 3 资源 + 32 器官 + 3 场冰汽式大考）
  // =========================================================================
  const _EVO_KINGDOM_NODES = DATA.EVO_NODES.filter(n => !!n.setsKingdom);
  const _EVO_LEAF_NODES = DATA.EVO_NODES.filter(n => n.isLeaf && !!n.species);
  const _EVO_GROUP_NODES = {};
  const _EVO_FLAG_NODES = {};
  for (const _n of DATA.EVO_NODES) {
    if (_n.group) {
      if (!_EVO_GROUP_NODES[_n.group]) _EVO_GROUP_NODES[_n.group] = [];
      _EVO_GROUP_NODES[_n.group].push(_n.id);
    }
    if (Array.isArray(_n.flags)) {
      for (const _fl of _n.flags) {
        if (!_EVO_FLAG_NODES[_fl]) _EVO_FLAG_NODES[_fl] = [];
        _EVO_FLAG_NODES[_fl].push(_n.id);
      }
    }
  }

  function getEvoKingdom(ev) {
    if (!ev || !ev.techs) return null;
    for (const n of _EVO_KINGDOM_NODES) {
      if (ev.techs[n.id]) return n.setsKingdom;
    }
    return null;
  }

  function hasEvoFlag(ev, flag) {
    if (!ev || !ev.techs) return false;
    const ids = _EVO_FLAG_NODES[flag];
    if (!ids) return false;
    for (const id of ids) {
      if (ev.techs[id]) return true;
    }
    return false;
  }

  function getEvoLeafSpecies(ev) {
    if (!ev || !ev.techs) return null;
    for (const n of _EVO_LEAF_NODES) {
      if (ev.techs[n.id]) return n.species;
    }
    return null;
  }

  function getActiveEvoTier(ev) {
    const titles = DATA.STRUCTURE_REALM_TITLES;
    if (!hasEvoFlag(ev, 'multicell')) return Object.assign({ realm: 'cell' }, titles.cell);
    const k = getEvoKingdom(ev) || 'animal';
    const t = (ev && ev.techs) || {};
    if (k === 'plant') {
      if (t.plant_vascular || t.kelp_float || t.kelp_forest) return Object.assign({ realm: 'plant_adv' }, titles.plant_adv);
      return Object.assign({ realm: 'plant_early' }, titles.plant_early);
    }
    if (k === 'fungi') {
      if (t.fungi_prototaxites || t.fungi_woodrot || t.lichen_rock || t.lichen_extreme) {
        return Object.assign({ realm: 'fungi_adv' }, titles.fungi_adv);
      }
      return Object.assign({ realm: 'fungi_early' }, titles.fungi_early);
    }
    if (t.mam_cetacean || t.mol_cephalopod || t.arth_sea || t.crust_armor || t.crust_tide) {
      return Object.assign({ realm: 'animal_sea' }, titles.animal_sea);
    }
    if (t.tetrapod_land || t.arth_land) {
      return Object.assign({ realm: 'animal_land' }, titles.animal_land);
    }
    return Object.assign({ realm: 'animal_early' }, titles.animal_early);
  }

  function hasReachedPenultimateNode(ev) {
    const t = (ev && ev.techs) || {};
    for (const nid of Object.keys(t)) {
      if (!t[nid]) continue;
      const n = DATA.EVO_NODE_BY_ID[nid];
      if (n && typeof n.distToLeaf === 'number' && n.distToLeaf <= 1) return true;
    }
    return false;
  }

  function getEvoEffects(ev) {
    const fx = {};
    for (const [k, rule] of Object.entries(DATA.EFFECT_RULES)) {
      fx[k] = rule === 'mul' ? 1 : (rule === 'flag' ? false : (DATA.EFFECT_DEFAULTS[k] || 0));
    }
    const t = (ev && ev.techs) || {};
    for (const n of DATA.EVO_NODES) {
      if (!t[n.id] || !n.effects) continue;
      for (const [k, v] of Object.entries(n.effects)) {
        const rule = DATA.EFFECT_RULES[k] || 'mul';
        if (rule === 'mul') fx[k] *= v;
        else if (rule === 'add') fx[k] += v;
        else if (rule === 'max') fx[k] = Math.max(fx[k], v);
        else if (rule === 'flag') fx[k] = fx[k] || !!v;
      }
    }
    return fx;
  }

  function getEvoStructEff(def, ev) {
    if (!def) return { rates: null, caps: null };
    if (def.id === 'mitochondrion' && ev && ev.techs && ev.techs.aerobic_respiration) {
      return { rates: def.aeroRates || def.rates || null, caps: def.aeroCaps || def.caps || null };
    }
    return { rates: def.rates || null, caps: def.caps || null };
  }

  function isEvoBiomeUnlocked(ev, biomeId) {
    const t = (ev && ev.techs) || {};
    if (biomeId === 'vent') return true;
    if (biomeId === 'photic_sea') return !!t.motility;
    if (biomeId === 'reef_abyss') return hasEvoFlag(ev, 'multicell');
    if (biomeId === 'intertidal_frontier') return getActiveEvoTier(ev).tier >= 3;
    if (biomeId === 'planetary_dominion') return hasReachedPenultimateNode(ev);
    return false;
  }

  function getEvoBiomesStatus(ev) {
    const unlocked = [];
    let nextBiome = null;
    for (const b of DATA.EVO_BIOMES) {
      if (isEvoBiomeUnlocked(ev, b.id)) {
        unlocked.push(b);
      } else if (!nextBiome) {
        nextBiome = b;
      }
    }
    const current = unlocked.length ? unlocked[unlocked.length - 1] : DATA.EVO_BIOMES[0];
    return { unlocked, current, nextBiome };
  }

  function getEvoCarryingCapacity(ev) {
    const status = getEvoBiomesStatus(ev);
    const structs = (ev && ev.structs) || {};
    let carryMult = 1.0;
    for (const d of DATA.EVO_STRUCTURES) {
      const cnt = structs[d.id] || 0;
      if (cnt > 0 && d.carryPct) carryMult += cnt * d.carryPct;
    }
    return Math.round(status.current.baseK * carryMult);
  }

  function getEvoDefenseLevel(ev) {
    const structs = (ev && ev.structs) || {};
    let lv = 0;
    for (const d of DATA.EVO_STRUCTURES) {
      if (d.defenseLv) lv += (structs[d.id] || 0) * d.defenseLv;
    }
    const fx = getEvoEffects(ev);
    if (fx.armor_bonus) lv += Math.round(fx.armor_bonus);
    return lv;
  }

  function getEvoArmorBenchmark(ev) {
    if (ev && ev.cataclysm && DATA.EVO_CATACLYSMS[ev.cataclysm.id]) {
      return DATA.EVO_CATACLYSMS[ev.cataclysm.id].reqArmorLv || 5;
    }
    const done = (ev && ev.completedCataclysms) || {};
    if (!done.great_oxidation) return 5;
    if (!done.snowball_earth) return 22;
    return 38;
  }

  // 分阶护甲减伤：面对高阶地质大考（reqLv = 5 / 22 / 38），低阶老细胞膜无法白嫖满减伤！
  function getEvoResilience(ev, reqArmorLv) {
    const lv = getEvoDefenseLevel(ev);
    const req = Math.max(1, reqArmorLv || getEvoArmorBenchmark(ev));
    return Math.min(0.74, 0.78 * (lv / (lv + req * 0.65)));
  }

  // 三幕对称大考触发：大考①真核细胞 → 大考②跨入 Tier 3 霸主门槛 → 大考③终阶前夜（绝不连环套娃）
  function getEvoPendingCataclysm(ev) {
    if (!ev || !ev.techs) return null;
    const done = ev.completedCataclysms || {};
    if (!done.great_oxidation && ev.techs.eukaryote) return 'great_oxidation';
    if (done.great_oxidation && !done.snowball_earth && getActiveEvoTier(ev).tier >= 3) return 'snowball_earth';
    if (done.snowball_earth && !done.cretaceous_impact && hasReachedPenultimateNode(ev)) return 'cretaceous_impact';
    return null;
  }

  function getEvoCataclysmProfile(catId, ev) {
    const def = DATA.EVO_CATACLYSMS[catId];
    if (!def) return null;
    const fx = getEvoEffects(ev);
    const t = (ev && ev.techs) || {};
    const bio = (ev && ev.biosphere) || null;
    const cat = (ev && ev.cataclysm && ev.cataclysm.id === catId) ? ev.cataclysm : null;
    const phase = cat ? cat.phase : 'peak';
    const kingdom = getEvoKingdom(ev);
    const tierInfo = getActiveEvoTier(ev);
    const reqArmorLv = def.reqArmorLv || 5;
    const defenseLv = getEvoDefenseLevel(ev);
    const resilience = getEvoResilience(ev, reqArmorLv);
    const armorFactor = Math.pow(Math.max(0.22, 1 - resilience), 1.35);
    // 欠甲穿透惩罚：护甲低于当期基准 reqArmorLv 时承受显著欠甲穿透（最高 ×3.4），彻底杜绝“0甲无视危机更快”！
    const underArmorRatio = defenseLv < reqArmorLv ? (reqArmorLv - defenseLv) / reqArmorLv : 0;
    const underArmorBreachMult = 1 + underArmorRatio * 2.4;
    const fungiFeastPct = defenseLv >= reqArmorLv * 0.6 ? 0.18 : 0.06;

    // 实时行星物理参数 → 连续强度 severity (0..1) 与仪表盘读数（零街机倒计时！）
    let severity = 1.0;
    let telemetry = null;
    if (catId === 'great_oxidation') {
      const oxy = bio ? (bio.oxygen || 0.2) : 16.0;
      severity = phase === 'boom' ? 0 : clamp((oxy - 4.0) / 12.0, 0, 1);
      if (phase === 'warning') {
        telemetry = {
          metricLabel: '大气游离氧浓度 O₂',
          valueText: `${oxy.toFixed(1)}%`,
          thresholdText: '压制起算 4.0% · 毒潮爆发 6.0% · 有氧破局 7.5%',
          rateText: `↑ +${(4.6 / def.warnSec).toFixed(2)}%/s`,
          barPct: Math.round(clamp((oxy - 1.4) / 4.6, 0, 1) * 100),
          debuffFormulaText: oxy > 4.0 && !t.aerobic_respiration
            ? `O₂ 超 4.0% 触发氧化压制（公式：(O₂-4)/12 = ${Math.round(severity * 100)}% 强度${t.antioxidant_enzymes ? ' · 抗氧化酶缓冲 -25%' : ''}）`
            : 'O₂ > 4.0% 将按 (O₂-4)/12 连续叠加氧化压制；先建抗氧化酶/胞吞膜系，峰期 O₂ ≥ 7.5% 可破局有氧免疫'
        };
      } else if (phase === 'peak') {
        telemetry = {
          metricLabel: '大气游离氧浓度 O₂',
          valueText: `${oxy.toFixed(1)}%`,
          thresholdText: oxy < 7.5 && !t.aerobic_respiration ? '毒潮区间 6.0% → 有氧破局线 7.5% → 16.0%' : '毒潮区间 6.0% → 富氧稳态 16.0%',
          rateText: `↑ +${(10.0 / def.peakSec).toFixed(2)}%/s`,
          barPct: Math.round(clamp((oxy - 6.0) / 10.0, 0, 1) * 100),
          debuffFormulaText: t.aerobic_respiration
            ? `内共生有氧适应（完全免疫 0 抽血）：ATP +${Math.round(45 * severity)}%（O₂=${oxy.toFixed(1)}%）`
            : `氧化毒性随 O₂ 实时飙升：强度 ${Math.round(severity * 100)}%${t.antioxidant_enzymes ? '（抗氧化酶系缓冲中）' : ''}${oxy >= 7.5 ? ' · ✔ O₂ ≥ 7.5% 已具备内共生选择压！' : ' · 距有氧破局线还差 ' + (7.5 - oxy).toFixed(1) + '%'}`
        };
      } else {
        const sat = Math.round(clamp(1 - (cat.remainingSec || 0) / Math.max(1, cat.totalSec || 60), 0, 1) * 100);
        telemetry = {
          metricLabel: '富氧生态位填充度',
          valueText: `${sat}%（O₂ ${oxy.toFixed(1)}%）`,
          thresholdText: '富氧新稳态达成 · 物种辐射窗口',
          rateText: '全产 ×2.0',
          barPct: 100 - sat,
          debuffFormulaText: '富氧辐射红利期'
        };
      }
    } else if (catId === 'snowball_earth') {
      const temp = (bio && typeof bio.globalTempC === 'number') ? bio.globalTempC : -38.0;
      severity = phase === 'boom' ? 0 : clamp((4.0 - temp) / 42.0, 0, 1);
      if (phase === 'warning') {
        telemetry = {
          metricLabel: '全球地表均温',
          valueText: `${temp >= 0 ? '+' : ''}${temp.toFixed(1)}°C`,
          thresholdText: '寒潮压制 +4.0°C · 冰封线 0.0°C',
          rateText: `↓ -${(15.6 / def.warnSec).toFixed(2)}°C/s`,
          barPct: Math.round(clamp((15.6 - temp) / 15.6, 0, 1) * 100),
          debuffFormulaText: temp < 4.0
            ? `均温低于 +4°C 触发低温压制（公式：(4-T)/42 = ${Math.round(severity * 100)}% 强度）`
            : '均温跌破 +4.0°C 将按 (4-T)/42 连续叠加低温代谢压制'
        };
      } else if (phase === 'peak') {
        const thawing = !!(cat && cat.thawing);
        const freezeRate = 38.0 / (def.peakSec * 0.64);
        const thawRate = 38.0 / (def.peakSec * 0.36);
        const legPct = thawing
          ? (64 + Math.round(clamp((temp + 38) / 38, 0, 1) * 36))
          : Math.round(clamp((0 - temp) / 38, 0, 1) * 64);
        telemetry = {
          metricLabel: '全球地表均温',
          valueText: `${temp >= 0 ? '+' : ''}${temp.toFixed(1)}°C`,
          thresholdText: thawing ? '火山 CO₂ 破冰回暖 → 0.0°C 解冻' : '反照率失控骤降 → 极寒谷底 -38.0°C',
          rateText: thawing ? `↑ +${thawRate.toFixed(1)}°C/s 回暖` : `↓ -${freezeRate.toFixed(1)}°C/s 急冻`,
          barPct: legPct,
          debuffFormulaText: fx.snow_immune
            ? '极寒共生地衣（完全免疫 0 损耗）'
            : `冰封严寒随零下温差实时演算：强度 ${Math.round(severity * 100)}%`
        };
      } else {
        const sat = Math.round(clamp(1 - (cat.remainingSec || 0) / Math.max(1, cat.totalSec || 65), 0, 1) * 100);
        telemetry = {
          metricLabel: '融冰生态位填充度',
          valueText: `${sat}%（均温 +${Math.max(0, temp).toFixed(1)}°C）`,
          thresholdText: '冰川消融 · 古生代陆海辐射窗口',
          rateText: '全产 ×2.2',
          barPct: 100 - sat,
          debuffFormulaText: '融冰大辐射红利期'
        };
      }
    } else if (catId === 'cretaceous_impact') {
      const distKm = (bio && typeof bio.asteroidKm === 'number') ? bio.asteroidKm : 0;
      const dust = (bio && typeof bio.dustPct === 'number') ? bio.dustPct : 95.0;
      if (phase === 'warning') {
        severity = distKm < 10.0 ? clamp((10.0 - distKm) / 10.0, 0, 1) * 0.22 : 0;
        telemetry = {
          metricLabel: '小行星轨道距离',
          valueText: `${distKm.toFixed(1)} 万 km`,
          thresholdText: '大气潮汐扰动 10 万 km · 撞击点 0 km',
          rateText: `↓ -${(38.0 / def.warnSec).toFixed(2)} 万 km/s`,
          barPct: Math.round(clamp((38.0 - distKm) / 38.0, 0, 1) * 100),
          debuffFormulaText: distKm < 10.0
            ? `近地引力与火流星扰动已起（强度 ${Math.round(severity * 100)}%）`
            : '距离跌破 10 万 km 启动扰动，0 km 撞击后尘埃飙至 95%'
        };
      } else if (phase === 'peak') {
        severity = clamp((dust - 15.0) / 80.0, 0, 1);
        telemetry = {
          metricLabel: '核冬尘埃遮蔽率',
          valueText: `${dust.toFixed(1)}%`,
          thresholdText: '撞击抛射 95% → 阳光重返海陆 15%',
          rateText: `↓ -${(80.0 / def.peakSec).toFixed(2)}%/s 沉降`,
          barPct: Math.round(clamp((dust - 15.0) / 80.0, 0, 1) * 100),
          debuffFormulaText: kingdom === 'fungi'
            ? `真菌腐木盛宴随尘埃凋零增益：全产 +${Math.round(fungiFeastPct * 100 * severity)}%`
            : `核冬压制与损血按 (尘埃%-15)/80 实时演算：强度 ${Math.round(severity * 100)}%`
        };
      } else {
        severity = 0;
        const sat = Math.round(clamp(1 - (cat.remainingSec || 0) / Math.max(1, cat.totalSec || 70), 0, 1) * 100);
        telemetry = {
          metricLabel: '新生代生态位填充度',
          valueText: `${sat}%（尘埃 ${dust.toFixed(1)}%）`,
          thresholdText: '晴空重返海陆 · 新生代霸主加冕',
          rateText: '全产 ×2.5',
          barPct: 100 - sat,
          debuffFormulaText: '新生代加冕红利期'
        };
      }
    }

    let dmgMult = fx.drain * armorFactor * underArmorBreachMult;
    let peakProdMult = 1 - (def.peakSuppress || 0.55) * severity * (1 - resilience * 0.35);
    const drainScale = phase === 'peak' ? (0.45 + 0.92 * severity) : 0;
    let targetDrainExtra = 1.08;
    let atpPeakMult = 1.0;
    let allPeakMult = 1.0;
    let immune = false;
    let immuneIcon = '';
    let immuneBadge = '';
    let traitNote = '';

    if (catId === 'great_oxidation') {
      if (t.aerobic_respiration) {
        immune = true;
        immuneIcon = '⚡';
        immuneBadge = `有氧适应 · 完全免疫 · ATP +${Math.round(45 * severity)}%`;
        dmgMult = 0;
        peakProdMult = 1.0;
        targetDrainExtra = 0;
        atpPeakMult = 1 + 0.45 * severity;
        traitNote = `内共生有氧适应：彻底免疫大氧化压制与抽血（0 损耗、种群照常繁衍），随 O₂ 飙升 ATP 反增 +${Math.round(45 * severity)}%！`;
      } else if (t.antioxidant_enzymes) {
        peakProdMult = 1 - (def.peakSuppress || 0.72) * 0.75 * severity * (1 - resilience * 0.25);
        targetDrainExtra = 0.96;
        dmgMult *= 0.78;
        traitNote = `抗氧化酶系缓冲中（当前代谢 ${Math.round(clamp(peakProdMult, 0.22, 1.0) * 100)}%，毒潮抽血 -22%）；完成「过氧化物酶体 → 胞吞囊泡」并在 O₂ ≥ 7.5% 突破「有氧呼吸」即可彻底免疫！`;
      } else {
        peakProdMult = 1 - (def.peakSuppress || 0.72) * severity * (1 - resilience * 0.22);
        targetDrainExtra = 1.45;
        dmgMult *= 1.48;
        traitNote = `尚未演化抗氧化防线，随 O₂ 浓度攀升正重创代谢 -${Math.round((1 - clamp(peakProdMult, 0.22, 1.0)) * 100)}%！速走「抗氧化酶系 → 过氧化物酶体 → 胞吞囊泡」并在 O₂ ≥ 7.5% 突破「有氧呼吸」！`;
      }
    } else if (catId === 'snowball_earth') {
      if (fx.snow_immune) {
        immune = true;
        immuneIcon = '❄️';
        immuneBadge = '极寒共生 · 完全免疫';
        dmgMult = 0;
        peakProdMult = 1.0;
        targetDrainExtra = 0;
        traitNote = '极寒共生体：彻底免疫古生代大冰封严寒损耗与代谢压制（0 损耗、种群照常繁衍）！';
      } else {
        traitNote = `低温压制随均温实时演算（当前代谢 ${Math.round(clamp(peakProdMult, 0.22, 1.0) * 100)}%）；护甲基准 Lv.${reqArmorLv}（当前 Lv.${defenseLv}，减伤 ${Math.round(resilience * 100)}%${underArmorRatio > 0 ? ' · ⚠ 欠甲穿透' : ''}）。`;
      }
    } else if (catId === 'cretaceous_impact') {
      if (kingdom === 'fungi') {
        immune = true;
        immuneIcon = '🍄';
        immuneBadge = `腐木盛宴 +${Math.round(fungiFeastPct * 100 * severity)}%`;
        dmgMult = 0;
        peakProdMult = 1.0;
        targetDrainExtra = 0;
        allPeakMult = 1 + fungiFeastPct * severity;
        traitNote = `真菌腐木盛宴：免疫撞击核冬损耗，当前全产出 +${Math.round(fungiFeastPct * 100 * severity)}%${defenseLv < reqArmorLv * 0.6 ? '（扩厚护甲达标可提至 +18%）' : ''}！`;
      } else if (tierInfo.realm === 'animal_sea' || t.plant_kelp || t.leaf_laminarian) {
        dmgMult *= 0.55;
        peakProdMult = Math.min(1.0, peakProdMult + 0.16 * severity);
        traitNote = `深海缓冲水层：隔绝火雨与剧烈温变，撞击伤害 -45%（护甲基准 Lv.${reqArmorLv}，当前 Lv.${defenseLv}）！`;
      } else if (t.sau_pterosaur) {
        dmgMult *= 1.35;
        traitNote = `巨翼滑翔风险：高空生态位受创最重，撞击伤害 +35%（须厚堆 Tier 3 护甲 Lv.${reqArmorLv}+）！`;
      } else if (kingdom === 'plant') {
        dmgMult *= 1.08;
        traitNote = `尘埃遮蔽日照：植物依赖厚实储能上限与木栓护甲（基准 Lv.${reqArmorLv}，当前 Lv.${defenseLv}）硬扛核冬天。`;
      } else {
        traitNote = `核冬黑夜随尘埃遮蔽率实时演算（当前代谢 ${Math.round(clamp(peakProdMult, 0.22, 1.0) * 100)}%），须凭护甲 Lv.${reqArmorLv}（当前 Lv.${defenseLv}）与生物质血包硬扛！`;
      }
    }

    if (telemetry) telemetry.severityPct = Math.round(severity * 100);

    return {
      def,
      reqArmorLv,
      effResilience: resilience,
      severity: Math.round(severity * 1000) / 1000,
      telemetry,
      dmgMult: Math.round(dmgMult * 1000) / 1000,
      peakProdMult: Math.round(clamp(peakProdMult, 0.22, 1.0) * 1000) / 1000,
      targetDrainExtra,
      popDrainRate: immune ? 0 : def.basePopDrain * dmgMult * (phase === 'peak' ? drainScale : 1),
      resDrainRate: immune ? 0 : def.baseResDrain * dmgMult * (phase === 'peak' ? drainScale : 1),
      targetRes: def.targetRes,
      atpPeakMult: Math.round(atpPeakMult * 1000) / 1000,
      allPeakMult: Math.round(allPeakMult * 1000) / 1000,
      immune,
      immuneIcon,
      immuneBadge,
      traitNote
    };
  }

  function getEvoGroupChoice(ev, groupId) {
    const t = (ev && ev.techs) || {};
    const ids = _EVO_GROUP_NODES[groupId];
    if (!ids) return null;
    for (const id of ids) {
      if (t[id]) return id;
    }
    return null;
  }

  function isEvoNodeLocked(ev, nodeOrId, visited) {
    const n = typeof nodeOrId === 'string' ? DATA.EVO_NODE_BY_ID[nodeOrId] : nodeOrId;
    const t = (ev && ev.techs) || {};
    if (!n || t[n.id]) return false;
    if (n.group) {
      const c = getEvoGroupChoice(ev, n.group);
      if (c && c !== n.id) return true;
    }
    if (n.kingdom) {
      const k = getEvoKingdom(ev);
      if (k && k !== n.kingdom) return true;
    }
    const seen = visited || new Set();
    if (seen.has(n.id)) return false;
    seen.add(n.id);
    for (const pid of (n.prereqs || [])) {
      if (isEvoNodeLocked(ev, pid, seen)) return true;
    }
    return false;
  }

  function getEvoNodeLockReason(ev, nodeOrId, visited) {
    const n = typeof nodeOrId === 'string' ? DATA.EVO_NODE_BY_ID[nodeOrId] : nodeOrId;
    const t = (ev && ev.techs) || {};
    if (!n || t[n.id]) return '';
    if (n.group) {
      const c = getEvoGroupChoice(ev, n.group);
      if (c && c !== n.id) {
        const cNode = DATA.EVO_NODE_BY_ID[c];
        const g = DATA.EVO_GROUPS[n.group];
        return `已在「${g ? g.title : n.group}」选择了「${cNode ? cNode.name : c}」`;
      }
    }
    if (n.kingdom) {
      const k = getEvoKingdom(ev);
      if (k && k !== n.kingdom) {
        return `已在生命大分岔选择了「${DATA.KINGDOM_NAMES[k] || k}」`;
      }
    }
    const seen = visited || new Set();
    if (seen.has(n.id)) return '';
    seen.add(n.id);
    for (const pid of (n.prereqs || [])) {
      const r = getEvoNodeLockReason(ev, pid, seen);
      if (r) return r;
    }
    return '';
  }

  function isEvoNodeAvailable(ev, nodeOrId) {
    const n = typeof nodeOrId === 'string' ? DATA.EVO_NODE_BY_ID[nodeOrId] : nodeOrId;
    const t = (ev && ev.techs) || {};
    if (!n || t[n.id] || isEvoNodeLocked(ev, n)) return false;
    if (n.kingdom && getEvoKingdom(ev) !== n.kingdom) return false;
    return (n.prereqs || []).every(pid => !!t[pid]);
  }

  function getEvoSpeciesRouteStatus(ev, speciesId) {
    const leaf = DATA.LEAF_BY_SPECIES[speciesId];
    if (!leaf) return { status: 'locked', reason: '未在进化树登记', stepsLeft: 99 };
    const t = (ev && ev.techs) || {};
    if (t[leaf.id]) return { status: 'determined', reason: '', stepsLeft: 0 };
    if (isEvoNodeLocked(ev, leaf)) {
      return { status: 'locked', reason: getEvoNodeLockReason(ev, leaf), stepsLeft: 99 };
    }
    const chain = DATA.getPathToEvoNode(leaf.id);
    const rem = chain.filter(id => !t[id]);
    return { status: 'reachable', reason: '', stepsLeft: rem.length };
  }

  function isEvoStructUnlocked(ev, def) {
    if (!def || !ev) return false;
    const tierInfo = getActiveEvoTier(ev);
    if (def.eraTier !== tierInfo.tier || def.realm !== tierInfo.realm) return false;
    const cond = def.unlockCond;
    if (!cond || cond.type === 'always') return true;
    const structs = ev.structs || {};
    const t = ev.techs || {};
    if (cond.type === 'struct_or_node') {
      return (structs[cond.structId] || 0) >= (cond.count || 1) || !!t[cond.nodeId];
    }
    if (cond.type === 'nodes') {
      return (cond.nodes || []).every(nid => !!t[nid]);
    }
    if (cond.type === 'realm') return tierInfo.realm === cond.realm;
    return false;
  }

  function getEvoStructScale(state, def) {
    const fx = getEvoEffects(state.evo);
    const delta = Math.max(0.08, (def.scale - 1) * fx.scale + PRESTIGE.getCreepDelta(state.prestige));
    return Math.round((1 + delta) * 1000) / 1000;
  }

  function getEvoStructCost(state, structId) {
    const def = DATA.EVO_STRUCT_BY_ID[structId];
    if (!def) return {};
    const ev = state.evo || {};
    const owned = (ev.structs && ev.structs[structId]) || 0;
    const boomMult = (ev.cataclysm && ev.cataclysm.phase === 'boom' && DATA.EVO_CATACLYSMS[ev.cataclysm.id])
      ? DATA.EVO_CATACLYSMS[ev.cataclysm.id].boomCostMult : 1.0;
    const factor = Math.pow(getEvoStructScale(state, def), owned) * PRESTIGE.getEvoCostMult(state.prestige) * boomMult;
    const out = {};
    for (const [k, base] of Object.entries(def.baseCost)) {
      out[k] = Math.max(1, Math.ceil(base * factor));
    }
    return out;
  }

  function getEvoNodeCost(state, nodeId) {
    const def = DATA.EVO_NODE_BY_ID[nodeId];
    if (!def || !def.cost) return {};
    const mult = PRESTIGE.getEvoCostMult(state.prestige);
    const out = {};
    for (const [k, v] of Object.entries(def.cost)) {
      out[k] = Math.max(1, Math.round(v * mult));
    }
    return out;
  }

  function getEvoClickMult(ev) {
    const fx = getEvoEffects(ev);
    const structs = (ev && ev.structs) || {};
    let bonus = 1;
    for (const d of DATA.EVO_STRUCTURES) {
      if (d.clickPct) bonus += (structs[d.id] || 0) * d.clickPct;
    }
    const lootClickBoost = Math.pow(fx.loot || 1, 0.45);
    return bonus * fx.click * lootClickBoost;
  }

  function computeEvoStats(state) {
    const ev = state.evo || {};
    const structs = ev.structs || {};
    const fx = getEvoEffects(ev);
    const tierInfo = getActiveEvoTier(ev);
    const kingdom = getEvoKingdom(ev);
    const isMulticell = hasEvoFlag(ev, 'multicell');
    const leafSpeciesId = getEvoLeafSpecies(ev);
    const speedMult = PRESTIGE.getEvoSpeedMult(state.prestige);
    const storeMult = PRESTIGE.getStorageMult(state.prestige);
    const season = DATA.EVO_SEASONS[(ev.seasonIdx || 0) % DATA.EVO_SEASONS.length];

    // 1. 5 阶行星生态带承载力 K 与 分阶抗逆减伤
    const biomes = getEvoBiomesStatus(ev);
    const carryingCap = getEvoCarryingCapacity(ev);
    const defenseLv = getEvoDefenseLevel(ev);
    const armorBenchmark = getEvoArmorBenchmark(ev);
    const resilience = getEvoResilience(ev, armorBenchmark);

    // 2. 3 场地质大灭绝大考实时状态（物理参数连续驱动 warning + peak 压制，以及峰期血包归零失能穿透！）
    const cat = ev.cataclysm || null;
    const catProfile = cat ? getEvoCataclysmProfile(cat.id, ev) : null;
    const isWarn = !!(cat && cat.phase === 'warning' && catProfile);
    const isPeak = !!(cat && cat.phase === 'peak' && catProfile);
    const isBoom = !!(cat && cat.phase === 'boom' && catProfile);
    const boomRateMult = isBoom ? catProfile.def.boomRateMult : 1.0;
    const peakAllMult = isPeak ? catProfile.allPeakMult : 1.0;
    const peakAtpMult = (isPeak || isWarn) ? catProfile.atpPeakMult : 1.0;
    const envProdMult = (isPeak || isWarn) ? catProfile.peakProdMult : 1.0;

    // 血包归零穿透检测：大考峰期非免疫状态下，目标血包资源（遗传/ATP/生物质）<= 0.5 即触发失温/失能穿透！
    const targetRes = catProfile ? catProfile.targetRes : null;
    const reserveDepleted = !!(isPeak && catProfile && !catProfile.immune && targetRes && ev.unlockedRes && ev.unlockedRes[targetRes] && (ev[targetRes] || 0) <= 0.5);
    const depletedResName = reserveDepleted && DATA.EVO_RES_BY_ID && DATA.EVO_RES_BY_ID[targetRes]
      ? DATA.EVO_RES_BY_ID[targetRes].name : null;

    // 3. 活体种群 N / K 拥挤状态（未解锁游动与趋化扩 K 器官前，保持初生均衡不触发过载警告！）
    const pop = Math.max(1, ev.pop || 2);
    const occ = clamp(pop / Math.max(1, carryingCap), 0, 1);
    const hasCarryUnlocked = !!(ev.techs && ev.techs.motility);
    let crowdingState = 'balanced';
    let crowdingLabel = hasCarryUnlocked ? '均衡生态' : '初生群落';
    let crowdingMult = 1.0;
    if (hasCarryUnlocked) {
      if (occ <= 0.75) {
        crowdingState = 'abundant';
        crowdingLabel = '宽裕生境';
        crowdingMult = 1.12;
      } else if (occ > 0.90) {
        crowdingState = 'overcrowded';
        crowdingLabel = '⚠ 生境过载';
        crowdingMult = clamp(1.0 - (occ - 0.90) * 2.2, 0.78, 1.0);
      }
    }

    // 4. 外轴：行星物理遥测（大气氧 O₂ / 全球均温 °C / 表层日照与尘埃）× 三界生态位法则（与 N/K 拥挤轴严格正交，零重复扣分！）
    const bio = ev.biosphere || { oxygen: 0.2, globalTempC: 16.0, asteroidKm: 0, dustPct: 0 };
    const globalTempC = typeof bio.globalTempC === 'number' ? bio.globalTempC : 16.0;
    const asteroidKm = typeof bio.asteroidKm === 'number' ? bio.asteroidKm : 0;
    const dustPct = typeof bio.dustPct === 'number' ? bio.dustPct : 0;
    let sunWeatherMult = season.sunMult || 1.0;
    if (dustPct > 5) sunWeatherMult *= clamp(1 - dustPct / 108, 0.08, 1.0);
    if (globalTempC < 0) sunWeatherMult *= clamp(1 - Math.abs(globalTempC) / 85, 0.52, 1.0);
    const sunlight = clamp(biomes.current.sunlight * sunWeatherMult, 0.05, 1.0);
    const ruleKey = kingdom || 'cell';
    const feedingRule = DATA.EVO_FEEDING_RULES[ruleKey] || DATA.EVO_FEEDING_RULES.cell;

    let nicheMult = 1.03;
    if (ruleKey === 'animal') {
      nicheMult = 1.10;
    } else if (ruleKey === 'plant') {
      nicheMult = 0.74 + sunlight * 0.50;
    } else if (ruleKey === 'fungi') {
      nicheMult = isPeak ? 1.24 : 1.06;
    }
    const envNicheMult = nicheMult * crowdingMult;

    // 5. 内轴：活体种群 Verhulst S 型繁殖与幂次驱动（0.70 + 0.30 × N^0.24）；血包归零时种群穿透流失 ×2.4！
    let growthR = 0.022;
    for (const d of DATA.EVO_STRUCTURES) {
      const cnt = structs[d.id] || 0;
      if (cnt > 0 && d.growthAdd) growthR += cnt * d.growthAdd;
    }
    growthR = Math.min(0.062, growthR);
    const crowdFactor = Math.max(0, 1 - pop / Math.max(10, carryingCap));
    const peakGrowthSuppress = (isPeak && !catProfile.immune) ? 0 : 1.0;
    const popGrowthRaw = (growthR * pop * crowdFactor * envNicheMult + (pop < 10 ? 0.24 * envNicheMult : 0)) *
      peakGrowthSuppress * (isBoom ? 1.75 : 1.0) * speedMult;
    const popDrainPerSec = isPeak ? (catProfile.popDrainRate * pop * (reserveDepleted ? 2.4 : 1.0)) : 0;
    const popGrowthPerSec = popGrowthRaw - popDrainPerSec;
    const popMetabolicMult = 0.70 + 0.30 * Math.pow(pop, 0.24);
    const popCapMult = 0.87 + 0.13 * Math.pow(pop, 0.22);

    // 6. 全局乘区（三阶所有已建器官永久固化叠加 + 活体种群幂次代谢 + 内轴拥挤 × 外轴生态位 + 辐射大爆发 + 物理参数环境压制）
    let structGlobalAdd = 0;
    for (const d of DATA.EVO_STRUCTURES) {
      if (d.globalPct && (structs[d.id] || 0) > 0) {
        structGlobalAdd += structs[d.id] * d.globalPct;
      }
    }
    const completedCatCount = Object.values(ev.completedCataclysms || {}).filter(Boolean).length;
    const globalMult = (1 + structGlobalAdd) * fx.global * popMetabolicMult * envNicheMult *
      boomRateMult * peakAllMult * envProdMult * (1 + completedCatCount * 0.08) * speedMult;

    // 7. 3 资源上限（三阶器官累加 × 种群规模生物储备系数 popCapMult，扩 K 养 N 同步撑开储量！）
    const baseCaps = {
      gene: DATA.EVO_RES_BY_ID.gene.baseCap,
      atp: DATA.EVO_RES_BY_ID.atp.baseCap,
      biomass: DATA.EVO_RES_BY_ID.biomass.baseCap
    };
    let structCapAll = 1.0;
    for (const d of DATA.EVO_STRUCTURES) {
      const cnt = structs[d.id] || 0;
      if (!cnt) continue;
      const eff = getEvoStructEff(d, ev);
      if (eff.caps) {
        for (const [k, v] of Object.entries(eff.caps)) {
          if (baseCaps[k] !== undefined) baseCaps[k] += cnt * v * storeMult;
        }
      }
      if (d.capAllPct) structCapAll += cnt * d.capAllPct * storeMult;
    }
    const capMult = fx.cap_all * structCapAll * popCapMult;
    const caps = {
      gene: Math.round(baseCaps.gene * capMult * (fx.cap_gene || 1)),
      atp: Math.round(baseCaps.atp * capMult),
      biomass: Math.round(baseCaps.biomass * capMult)
    };

    // 8. 3 资源产率与大考峰期净耗（接入 fx.loot 捕食/觅食增益；血包归零时其余非目标资源代谢僵直 ×0.50！）
    const baseRates = { gene: 0, atp: 0, biomass: 0 };
    for (const d of DATA.EVO_STRUCTURES) {
      const cnt = structs[d.id] || 0;
      if (!cnt) continue;
      const eff = getEvoStructEff(d, ev);
      if (!eff.rates) continue;
      for (const [k, v] of Object.entries(eff.rates)) {
        if (baseRates[k] !== undefined) baseRates[k] += cnt * v;
      }
    }
    const legacyGeneFx = Math.pow(fx.rate_rna * fx.rate_dna * fx.rate_protein, 0.72);
    const lootForageMult = Math.pow(fx.loot || 1, 0.55);
    const stallMult = (rk) => (reserveDepleted && rk !== targetRes) ? 0.50 : 1.0;
    const grossRates = {
      gene:    baseRates.gene    * season.geneMult * fx.rate_gene * legacyGeneFx * Math.pow(lootForageMult, 0.5) * globalMult * stallMult('gene'),
      atp:     baseRates.atp     * season.atpMult  * fx.rate_atp  * peakAtpMult  * globalMult * stallMult('atp'),
      biomass: baseRates.biomass                   * fx.rate_biomass * lootForageMult * globalMult * stallMult('biomass')
    };
    const peakDrains = { gene: 0, atp: 0, biomass: 0 };
    if (isPeak && !catProfile.immune && catProfile.resDrainRate > 0) {
      const tr = catProfile.targetRes;
      if (ev.unlockedRes && ev.unlockedRes[tr]) {
        const stockpileDrain = catProfile.resDrainRate * Math.max((caps[tr] || 60) * 0.45, ev[tr] || 0);
        const prodSiphon = (grossRates[tr] || 0) * (catProfile.targetDrainExtra || 1.0) * (1 - catProfile.effResilience * 0.35);
        peakDrains[tr] = stockpileDrain + prodSiphon;
      }
    }
    const rates = {
      gene:    grossRates.gene    - peakDrains.gene,
      atp:     grossRates.atp     - peakDrains.atp,
      biomass: grossRates.biomass - peakDrains.biomass
    };

    // 9. 3 资源手动催化数值（严格前置原料守恒 + 危机血包应急抢救催化！）
    const clickMult = getEvoClickMult(ev);
    const clickGene = Math.round(fx.click_gene_base * clickMult * speedMult * 100) / 100;
    const atpClickCost = Math.round(1.5 * fx.atp_click_cost * 100) / 100;
    const atpClickGain = Math.round(1.25 * fx.atp_click_gain * clickMult * speedMult * 100) / 100;
    const biomassClickCost = 2.0;
    const biomassClickGain = Math.round(1.5 * clickMult * speedMult * 100) / 100;
    const rescueTargetRes = (isPeak && catProfile && !catProfile.immune) ? catProfile.targetRes : null;
    const rescueActive = !!(rescueTargetRes && ev.unlockedRes && ev.unlockedRes[rescueTargetRes] && ((ev[rescueTargetRes] || 0) <= Math.max(10, (caps[rescueTargetRes] || 60) * 0.25) || reserveDepleted));
    const emergencyClickGain = rescueTargetRes ? Math.max(1, Math.round((caps[rescueTargetRes] || 60) * 0.045 * 10) / 10) : 0;

    // 10. 当前形态与地质场景信息（定型叶物种后立即以物种名刷新 stageLabel！）
    let stageLabel = '原始核酸世界';
    let sceneKey = 'map_ep1_hadean';
    let maxTierSeen = -1;
    for (const n of DATA.EVO_NODES) {
      if (!ev.techs || !ev.techs[n.id]) continue;
      if (n.stageLabel && (n.tier || 0) >= maxTierSeen) {
        maxTierSeen = n.tier || 0;
        stageLabel = n.stageLabel;
      }
      if (n.scene) sceneKey = n.scene;
    }
    if (leafSpeciesId && DATA.SPECIES_BY_ID && DATA.SPECIES_BY_ID[leafSpeciesId]) {
      stageLabel = `${DATA.SPECIES_BY_ID[leafSpeciesId].name}（已定型）`;
    }
    if (isPeak && catProfile.def.scene) sceneKey = catProfile.def.scene;

    return {
      caps,
      rates,
      grossRates,
      peakDrains,
      globalMult: Math.round(globalMult * 100) / 100,
      pop: Math.round(pop * 10) / 10,
      carryingCap,
      occupancyPct: Math.round(occ * 1000) / 10,
      crowdingState,
      crowdingLabel,
      crowdingMult: Math.round(crowdingMult * 100) / 100,
      popGrowthPerSec: Math.round(popGrowthPerSec * 100) / 100,
      popMetabolicMult: Math.round(popMetabolicMult * 100) / 100,
      popCapMult: Math.round(popCapMult * 100) / 100,
      biomes,
      biosphere: {
        oxygen: Math.round((bio.oxygen || 0) * 10) / 10,
        globalTempC: Math.round(globalTempC * 10) / 10,
        asteroidKm: Math.round(asteroidKm * 10) / 10,
        dustPct: Math.round(dustPct * 10) / 10,
        sunlightPct: Math.round(sunlight * 100),
        feedingRule,
        nicheMult: Math.round(nicheMult * 100) / 100
      },
      cataclysm: cat ? Object.assign({}, cat, {
        title: catProfile.def.title,
        boomTitle: catProfile.def.boomTitle,
        targetRes: catProfile.targetRes,
        reqArmorLv: catProfile.reqArmorLv,
        effResiliencePct: Math.round(catProfile.effResilience * 100),
        peakProdPct: Math.round(catProfile.peakProdMult * 100),
        severityPct: Math.round(catProfile.severity * 100),
        telemetry: catProfile.telemetry,
        reserveDepleted,
        depletedResName,
        desc: cat.phase === 'warning' ? catProfile.def.warnDesc : (cat.phase === 'peak' ? catProfile.def.peakDesc : catProfile.def.boomDesc),
        traitNote: catProfile.traitNote,
        immune: catProfile.immune,
        immuneIcon: catProfile.immuneIcon,
        immuneBadge: catProfile.immuneBadge,
        boomRateMult: catProfile.def.boomRateMult,
        boomCostMult: catProfile.def.boomCostMult
      }) : null,
      catProfile,
      reserveDepleted,
      rescueTargetRes,
      rescueActive,
      emergencyClickGain,
      defenseLv,
      armorBenchmark,
      resiliencePct: Math.round(resilience * 100),
      clickGene,
      atpClickCost,
      atpClickGain,
      biomassClickCost,
      biomassClickGain,
      tierInfo,
      kingdom,
      isMulticell,
      leafSpeciesId,
      stageLabel,
      sceneKey,
      ageMa: typeof ev.ageMa === 'number' ? ev.ageMa : 4000,
      season
    };
  }

  // =========================================================================
  // 1. 制度（体制 + 法典槽 + 法典共振 + 紧急法令）与 四大社会阶级
  // =========================================================================
  function getMaxCharterSlots(state) {
    if (!state.techs.tribal_customs) return 0;
    let slots = 1;
    if (state.techs.civic_classes) slots = 2;
    if (state.techs.charter_codex) slots = 3;
    if (state.techs.imperial_charter) slots = 4;
    const regime = DATA.REGIME_BY_ID[state.regime] || DATA.REGIME_BY_ID.tribal_council;
    slots += (regime.extraCharterSlots || 0);
    return Math.min(5, slots);
  }

  function getActiveResonances(state) {
    const eq = new Set(state.equippedCharters || []);
    const active = [];
    for (const r of DATA.CHARTER_RESONANCES) {
      if (eq.has(r.pair[0]) && eq.has(r.pair[1])) active.push(r);
    }
    return active;
  }

  function mergeMods(acc, mods) {
    if (!mods) return;
    for (const [k, v] of Object.entries(mods)) {
      if (k.endsWith('Mult') || k.endsWith('Boost')) {
        acc[k] = (acc[k] !== undefined ? acc[k] : 1.0) * v;
      } else {
        acc[k] = (acc[k] || 0) + v;
      }
    }
  }

  function computeCivicMods(state) {
    const acc = {
      foodMult: 1, lumberMult: 1, extractMult: 1, oreMult: 1, craftMult: 1, craftSpeedMult: 1,
      metalCraftMult: 1, glassCraftMult: 1,
      goldMult: 1, goldCapMult: 1, taxYieldMult: 1, taxPenaltyMult: 1,
      tradeDiscountMult: 1, tradeSellBonusMult: 1, contractCdMult: 1,
      contractMult: 1, knowledgeMult: 1, knowledgeCapMult: 1, obsKnowMult: 1,
      specimenMult: 1, bioSpecMult: 1, scoutSpeedMult: 1,
      armyPowerMult: 1, corridorMilMult: 1, projectCostMult: 1, buildCostMult: 1, capMult: 1,
      foodConsumeMult: 1, waterPowerMult: 1, ecoRegenMult: 1, ecoBiomassRegenMult: 1,
      ecoHydroRegenMult: 1, ecoAtmoRegenMult: 1, ecoGreenBoost: 1,
      moraleBonus: 0, webSynergyBonus: 0, webIntegrityBonus: 0, extraOrders: 0, breakthroughPctBonus: 0
    };

    const regime = DATA.REGIME_BY_ID[state.regime] || DATA.REGIME_BY_ID.tribal_council;
    mergeMods(acc, regime.mods);

    for (const cid of (state.equippedCharters || [])) {
      const ch = DATA.CHARTER_BY_ID[cid];
      if (ch) mergeMods(acc, ch.mods);
    }

    const resonances = getActiveResonances(state);
    for (const res of resonances) mergeMods(acc, res.mods);

    // 活跃紧急法令
    const activeDecrees = [];
    for (const [did, timer] of Object.entries(state.decreeActive || {})) {
      if (timer > 0) {
        const d = DATA.DECREE_BY_ID[did];
        if (d) {
          activeDecrees.push(d);
          mergeMods(acc, d.mods);
        }
      }
    }

    // 城邦一统永久红利
    let unifiedCount = 0;
    for (const pol of DATA.POLITIES) {
      const ps = state.polities && state.polities[pol.id];
      if (ps && ps.unified) {
        unifiedCount++;
        mergeMods(acc, pol.unifyMods);
      }
    }
    if (state.techs.continental_grid) {
      acc.contractMult *= 1.18;
      acc.extraOrders += 1;
    }
    if (state.techs.planetary_unification) {
      const uMult = 1.14 + unifiedCount * 0.03;
      acc.foodMult *= uMult;
      acc.extractMult *= uMult;
      acc.craftMult *= uMult;
      acc.goldMult *= uMult;
      acc.knowledgeMult *= uMult;
      acc.knowledgeCapMult *= (1.22 + unifiedCount * 0.04);
    }

    return { regime, resonances, activeDecrees, unifiedCount, mods: acc };
  }

  // 计算四大社会阶级：话语权 (clout) × 满意度 (approval) → 黄金红利
  function computeSocialClasses(state, civic, profile) {
    const unlocked = !!state.techs.civic_classes;
    const b = state.buildings;
    const j = state.jobs;
    const regime = civic.regime;
    const eco = state.eco || { biomass: 82, hydro: 84, atmo: 88 };

    // 1. 话语权按实际岗位 + 相关建筑 + 政体权重自然计算
    const rawClout = {
      labor: (3 + (j.farmer || 0) + (j.lumberjack || 0) + (j.quarry || 0) + (j.miner || 0) + (j.coal_miner || 0) + (b.farm || 0) * 0.7 + (b.metal_mine || 0) * 0.8) * (regime.cloutWeights.labor || 1),
      artisan: (1.5 + (j.artisan || 0) * 1.6 + (j.smelter || 0) * 1.8 + (b.workshop || 0) * 1.1 + (b.bronze_smelter || 0) * 1.4 + (b.blast_furnace || 0) * 1.8) * (regime.cloutWeights.artisan || 1),
      merchant: (1.2 + (j.banker || 0) * 1.8 + (j.merchant || 0) * 1.8 + (b.treasury_bank || 0) * 1.5 + (b.harbor_wharf || 0) * 1.5 + (b.amphitheatre || 0) * 1.0) * (regime.cloutWeights.merchant || 1),
      scholar: (1.2 + (j.scholar || 0) * 1.9 + (b.archive || 0) * 0.8 + (b.academy || 0) * 1.6 + (b.observatory || 0) * 1.6 + (b.printing_hall || 0) * 1.8) * (regime.cloutWeights.scholar || 1)
    };
    const sumClout = Math.max(1, rawClout.labor + rawClout.artisan + rawClout.merchant + rawClout.scholar);

    // 2. 满意度（严格保留 0% 税率，杜绝 || 15 误判！）
    const taxRateVal = (typeof state.taxRate === 'number' && Number.isFinite(state.taxRate)) ? state.taxRate : 15;
    const taxDelta = (15 - taxRateVal) * 0.85 * (civic.mods.taxPenaltyMult || 1);
    const hasLux = (state.res.resin_goods || 0) >= 2 || (b.luxury_atelier || 0) > 0;
    const amphBoost = Math.min(18, (b.amphitheatre || 0) * 4);

    const approval = {
      labor: 62 + taxDelta * 0.9 + (eco.biomass >= 75 ? 8 : (eco.biomass < 40 ? -14 : 0)),
      artisan: 60 + taxDelta * 0.6 + (eco.hydro >= 75 ? 6 : (eco.hydro < 40 ? -10 : 0)) + ((state.webIntegrity || 0) >= 75 ? 8 : 0),
      merchant: 58 + taxDelta * 1.1 + amphBoost * 0.6 + (hasLux ? 8 : 0) + (eco.atmo < 40 ? -10 : 0),
      scholar: 60 + taxDelta * 0.5 + (eco.atmo >= 75 ? 8 : (eco.atmo < 40 ? -14 : 0)) + Math.min(12, ((b.archive || 0) + (b.academy || 0)) * 2)
    };

    // 叠加政体、法典、共振、法令、请愿修正
    for (const cid of ['labor', 'artisan', 'merchant', 'scholar']) {
      if (regime.approvalMods && regime.approvalMods[cid]) approval[cid] += regime.approvalMods[cid];
      for (const chId of (state.equippedCharters || [])) {
        const ch = DATA.CHARTER_BY_ID[chId];
        if (ch && ch.approval && ch.approval[cid]) approval[cid] += ch.approval[cid];
      }
      for (const res of civic.resonances) {
        if (res.approval && res.approval[cid]) approval[cid] += res.approval[cid];
      }
      for (const dec of civic.activeDecrees) {
        if (dec.approvalBonus && dec.approvalBonus[cid]) approval[cid] += dec.approvalBonus[cid];
        if (dec.approvalPenalty && dec.approvalPenalty[cid]) approval[cid] += dec.approvalPenalty[cid];
      }
      if (state.classDrift && state.classDrift[cid]) approval[cid] += state.classDrift[cid];
      approval[cid] = Math.round(clamp(approval[cid], 5, 100));
    }

    const classes = {};
    const classMods = {
      foodMult: 1, extractMult: 1, popGrowthMult: 1,
      craftMult: 1, webSynergyBonus: 0, buildCostMult: 1,
      goldMult: 1, goldCapMult: 1, contractMult: 1,
      knowledgeMult: 1, knowledgeCapMult: 1, specimenMult: 1
    };

    for (const def of DATA.SOCIAL_CLASSES) {
      const id = def.id;
      const clout = rawClout[id] / sumClout;
      const app = approval[id];
      const golden = unlocked && app >= 70;
      const tense = unlocked && app < 55 && clout >= 0.16;
      // 高话语权 + 高满意按 clout 缩放黄金红利
      const strength = golden ? (0.06 + clout * 0.36) * ((app - 60) / 40) : 0;

      if (golden) {
        if (id === 'labor') {
          classMods.foodMult *= (1 + strength * 0.65);
          classMods.extractMult *= (1 + strength * 0.55);
          classMods.popGrowthMult *= (1 + strength * 0.45);
        } else if (id === 'artisan') {
          classMods.craftMult *= (1 + strength * 0.75);
          classMods.webSynergyBonus += strength * 0.22;
          classMods.buildCostMult *= Math.max(0.88, 1 - strength * 0.25);
        } else if (id === 'merchant') {
          classMods.goldMult *= (1 + strength * 0.75);
          classMods.goldCapMult *= (1 + strength * 0.65);
          classMods.contractMult *= (1 + strength * 0.70);
        } else if (id === 'scholar') {
          classMods.knowledgeMult *= (1 + strength * 0.70);
          classMods.knowledgeCapMult *= (1 + strength * 0.60);
          classMods.specimenMult *= (1 + strength * 0.85);
        }
      }

      classes[id] = {
        id,
        name: profile.isAquatic && def.oceanName ? def.oceanName : def.name,
        shortLabel: profile.isAquatic && def.oceanShortLabel ? def.oceanShortLabel : (def.shortLabel || def.name.slice(0, 2)),
        clout: Math.round(clout * 1000) / 10, // 0..100 %
        approval: app,
        golden,
        tense,
        bonusPct: Math.round(strength * 65),
        bonusLabel: (profile.isAquatic && def.oceanBonusLabel) ? def.oceanBonusLabel : def.bonusLabel
      };
    }

    return { unlocked, classes, classMods };
  }

  // =========================================================================
  // 2. 老建筑纵向演化 + 高分化/非对称原料蠕变造价公式
  // =========================================================================
  function getBuildingCost(state, bldId, profile, civic, social) {
    const bld = DATA.BUILDING_BY_ID[bldId];
    if (!bld) return {};
    const count = state.buildings[bldId] || 0;
    const ev = DATA.getBuildingEvolutionInfo(bld, state.techs);
    const creepDelta = ev.creepDelta + profile.mods.costScaleDelta + PRESTIGE.getCreepDelta(state.prestige);
    const isHighTemp = ['kiln', 'bronze_smelter', 'blast_furnace', 'glass_works', 'steam_engine'].includes(bldId);
    const globalCostMult = profile.mods.buildCostMult *
      PRESTIGE.getBuildCostMult(state.prestige) *
      (civic ? civic.mods.buildCostMult : 1) *
      (social ? social.classMods.buildCostMult : 1) *
      (isHighTemp ? profile.mods.fireSmeltCostMult : 1);

    const out = {};
    for (const [rawRes, baseAmt] of Object.entries(bld.baseCost)) {
      let targetRes = rawRes;
      let amt = baseAmt;
      if (ev.costReplacements[rawRes]) {
        targetRes = ev.costReplacements[rawRes].to;
        amt = baseAmt * ev.costReplacements[rawRes].mult;
      }
      const rawScale = (bld.scaleMap && bld.scaleMap[rawRes]) || bld.costScale || 1.35;
      const effScale = Math.max(1.12, rawScale + creepDelta);
      let val = amt * Math.pow(effScale, count) * globalCostMult;
      if (targetRes === 'stone') val *= profile.mods.stoneBuildCostMult;
      out[targetRes] = Math.max(1, Math.round(val));
    }

    // 跨阈值追料（前易后难）
    if (bld.thresholdExtras) {
      for (const ex of bld.thresholdExtras) {
        if (count >= ex.fromCount && (!ex.reqTech || state.techs[ex.reqTech])) {
          const steps = count - ex.fromCount;
          const effScale = Math.max(1.12, (ex.scale || 1.35) + creepDelta);
          for (const [r, baseAmt] of Object.entries(ex.cost)) {
            const val = Math.max(1, Math.round(baseAmt * Math.pow(effScale, steps) * globalCostMult));
            out[r] = (out[r] || 0) + val;
          }
        }
      }
    }
    return out;
  }

  function getBuildingEffectiveEffects(bld, techs) {
    const ev = DATA.getBuildingEvolutionInfo(bld, techs);
    const eff = Object.assign({}, bld.effects || {});
    for (const [k, v] of Object.entries(ev.extraEffects)) {
      eff[k] = (eff[k] || 0) + v;
    }
    return { eff, ev };
  }

  // =========================================================================
  // 3. 科技成本（含实证样本破壁折扣！）与 分期工程成本
  // =========================================================================
  function getTechCost(state, techId, profile, civic) {
    const tech = DATA.TECH_BY_ID[techId];
    if (!tech) return {};
    const disc = (state.techBreakthroughs && state.techBreakthroughs[techId]) ? state.techBreakthroughs[techId] : 0;
    const out = {};
    for (const [r, v] of Object.entries(tech.cost || {})) {
      let val = v * profile.mods.techCostMult;
      if (r === 'knowledge') val *= (1 - clamp(disc, 0, 0.45));
      out[r] = Math.max(1, Math.round(val));
    }
    return out;
  }

  function getSurveyCrewUsage(state) {
    const farExploreCrew = (state.surveyFarTask && state.surveyFarTask.crew) ? Math.max(0, Math.floor(state.surveyFarTask.crew)) : 0;
    let miningCrew = 0;
    const activeNodes = state.activeNodes || [];
    const levels = state.nodeLevels || {};
    for (const nid of activeNodes) {
      const node = DATA.SURVEY_NODE_BY_ID[nid];
      if (!node) continue;
      const lv = Math.floor(levels[nid] || 0);
      if (lv < 1) continue;
      miningCrew += Math.max(0, Math.floor(node.crewReq || 0));
    }
    return {
      farExploreCrew,
      miningCrew,
      totalSurveyCrew: farExploreCrew + miningCrew
    };
  }

  function getUnemployedPop(state) {
    const jobWorkers = Object.values(state.jobs || {}).reduce((a, v) => a + (v || 0), 0);
    const surveyCrew = getSurveyCrewUsage(state).totalSurveyCrew;
    return Math.max(0, Math.floor((state.pop || 0) - jobWorkers - surveyCrew));
  }

  function computeSurveyBonuses(state) {
    const bonuses = {
      foodMult: 1.0,
      lumberMult: 1.0,
      stoneMult: 1.0,
      oreMult: 1.0,
      smeltMult: 1.0,
      ironSteelMult: 1.0,
      specimenMult: 1.0,
      knowMult: 1.0,
      capMult: 1.0,
      lv2PlusCount: 0,
      lv3Count: 0,
      wonderDiscounts: {},
      tradeSpecialtyBonusPct: 0,
      tradeSpecialtyMult: 1.0
    };
    const discovered = state.discoveredNodes || [];
    const activeSet = new Set(state.activeNodes || []);
    const levels = state.nodeLevels || {};
    for (const nid of discovered) {
      const node = DATA.SURVEY_NODE_BY_ID[nid];
      if (!node) continue;
      const lv = clamp(Math.floor(levels[nid] || 0), 0, 3);
      if (lv < 2) continue;
      bonuses.lv2PlusCount++;
      if (lv >= 3) bonuses.lv3Count++;
      if (node.gradeBonus) {
        const pct = lv >= 3 ? node.gradeBonus.lv3Pct : node.gradeBonus.lv2Pct;
        const mult = 1 + (pct || 0) / 100;
        if (node.gradeBonus.category === 'food') bonuses.foodMult *= mult;
        else if (node.gradeBonus.category === 'lumber') bonuses.lumberMult *= mult;
        else if (node.gradeBonus.category === 'stone') bonuses.stoneMult *= mult;
        else if (node.gradeBonus.category === 'ore') bonuses.oreMult *= mult;
        else if (node.gradeBonus.category === 'smelt') bonuses.smeltMult *= mult;
        else if (node.gradeBonus.category === 'iron_steel') bonuses.ironSteelMult *= mult;
      }
      if (node.wonderDiscountId) {
        bonuses.wonderDiscounts[node.wonderDiscountId] = 0.20;
      }
      if (node.tradeSpecialtyBonus && activeSet.has(nid)) {
        const pct = lv >= 3 ? node.tradeSpecialtyBonus.lv3Pct : node.tradeSpecialtyBonus.lv2Pct;
        bonuses.tradeSpecialtyBonusPct += (pct || 0);
      }
    }
    bonuses.specimenMult = 1 + bonuses.lv2PlusCount * 0.03;
    bonuses.knowMult = 1 + bonuses.lv3Count * 0.025;
    bonuses.capMult = 1 + bonuses.lv3Count * 0.02;
    bonuses.tradeSpecialtyMult = 1 + bonuses.tradeSpecialtyBonusPct / 100;
    return bonuses;
  }

  function getProjectStepCost(state, projectId, pctStep, civic) {
    const pr = DATA.PROJECT_BY_ID[projectId];
    if (!pr) return {};
    const ps = (state.projects && state.projects[projectId]) || { rank: 0, pct: 0 };
    const rankMult = Math.pow(pr.scale || 1.08, ps.rank || 0);
    const civicMult = (civic && civic.mods.projectCostMult) || 1.0;
    const surveyBonuses = computeSurveyBonuses(state);
    const wonderDisc = (surveyBonuses.wonderDiscounts && surveyBonuses.wonderDiscounts[projectId]) || 0;
    const actualPct = Math.min(pctStep, Math.max(0, 100 - (ps.pct || 0)));
    const ratio = actualPct / 100;
    const out = {};
    for (const [r, v] of Object.entries(pr.totalCost)) {
      out[r] = Math.max(1, Math.round(v * rankMult * civicMult * (1 - wonderDisc) * ratio));
    }
    return out;
  }

  // =========================================================================
  // 4. 人口上限、岗位槽位与 支柱② 物理仓容池 (m³) 动态配额计算
  // =========================================================================
  function computePopAndJobsCap(state, profile) {
    const b = state.buildings;
    let rawPopCap = 2;
    let artisanSlots = 1;
    let scholarSlots = 0;
    let minerSlots = 0;
    let coalMinerSlots = 0;
    let smelterSlots = 0;
    let bankerSlots = 0;
    let merchantSlots = 0;
    let soldierSlots = 0;

    for (const bld of DATA.BUILDINGS) {
      const cnt = b[bld.id] || 0;
      if (cnt <= 0) continue;
      const { eff } = getBuildingEffectiveEffects(bld, state.techs);
      if (eff.popCap) rawPopCap += eff.popCap * cnt;
      if (eff.artisanSlots) artisanSlots += eff.artisanSlots * cnt;
      if (eff.scholarSlots) scholarSlots += eff.scholarSlots * cnt;
      if (eff.minerSlots) minerSlots += eff.minerSlots * cnt;
      if (eff.coalMinerSlots) coalMinerSlots += eff.coalMinerSlots * cnt;
      if (eff.smelterSlots) smelterSlots += eff.smelterSlots * cnt;
      if (eff.bankerSlots) bankerSlots += eff.bankerSlots * cnt;
      if (eff.merchantSlots) merchantSlots += eff.merchantSlots * cnt;
      if (eff.soldierSlots) soldierSlots += eff.soldierSlots * cnt;
    }

    const popCap = Math.max(2, Math.round(rawPopCap * profile.mods.housingCapMult));
    return {
      popCap,
      jobCaps: {
        farmer: popCap,
        lumberjack: popCap,
        quarry: popCap,
        artisan: artisanSlots,
        scholar: scholarSlots,
        miner: minerSlots,
        coal_miner: coalMinerSlots,
        smelter: smelterSlots,
        banker: bankerSlots,
        merchant: merchantSlots,
        soldier: soldierSlots
      }
    };
  }

  function isBaseResUnlocked(state, resDef) {
    if (!resDef.unlockTech) return true;
    return !!state.techs[resDef.unlockTech];
  }

  function getDefaultWarehouseWeight(resDef) {
    if (!resDef) return 0;
    if (resDef.isWaste) return 0; // 废料(灰/渣/焦油)默认不抢通用仓库 m³，仅用专属底座（玩家可按需手动拉高）
    if (resDef.id === 'food' || resDef.id === 'lumber' || resDef.id === 'stone') return 3;
    return 1;
  }

  function computeCaps(state, profile, civic, social, surveyBonusesOpt) {
    const b = state.buildings;
    const projs = state.projects || {};
    const storeCrispr = PRESTIGE.getStorageMult(state.prestige);
    const surveyBonuses = surveyBonusesOpt || computeSurveyBonuses(state);
    const wonderStone = (projs.wonder_stone && projs.wonder_stone.rank >= 1) ? 1 : 0;
    const wonderBronze = (projs.wonder_bronze && projs.wonder_bronze.rank >= 1) ? 1 : 0;
    const wonderIron = (projs.wonder_iron && projs.wonder_iron.rank >= 1) ? 1 : 0;

    // 1. 专属建筑仓容（如专属粮仓仅加 food） + 通用仓库物理仓容池（m³）
    let rawBulkVol = 150;
    let rawFoodDedicated = 0;
    let rawKnowCap = 45;
    let rawGoldCap = 240;

    for (const bld of DATA.BUILDINGS) {
      const cnt = b[bld.id] || 0;
      if (cnt <= 0) continue;
      const { eff } = getBuildingEffectiveEffects(bld, state.techs);
      if (eff.bulkVol) rawBulkVol += eff.bulkVol * cnt;
      if (eff.foodCap) rawFoodDedicated += eff.foodCap * cnt;
      if (eff.knowledgeCap) rawKnowCap += eff.knowledgeCap * cnt;
      if (eff.goldCap) rawGoldCap += eff.goldCap * cnt;
    }

    // 焦油防腐/光学双闭环仓容加成（与已激活闭环工艺平滑挂钩，绝不因瞬时焦油归零产生仓容断崖缩水！）
    const portRoute = getActiveProcessRoute(state, 'port_glass_proc');
    const portCapBonus = (portRoute && portRoute.capBonus) ? (1 + portRoute.capBonus) : 1.0;

    const globalCapMult =
      profile.mods.capMult *
      civic.mods.capMult *
      (surveyBonuses.capMult || 1.0) *
      (state.techs.continental_grid ? 1.18 : 1.0) *
      (wonderIron ? 1.22 : 1.0) *
      storeCrispr;

    const totalBulkVol = Math.round(rawBulkVol * globalCapMult * portCapBonus);

    // 2. 按「支柱② 固定/专属仓容 + 通用仓库每物资滑条（0..10）」计算（严格守恒：∑ allocatedVol === totalBulkVol！）
    const allocMap = state.warehouseAlloc || {};
    const bulkDefs = DATA.BASE_RESOURCES.filter(r => r.storageType === 'bulk' && isBaseResUnlocked(state, r));
    const allocWeights = {};
    let sumW = 0;
    for (const r of bulkDefs) {
      const defW = getDefaultWarehouseWeight(r);
      const rawW = allocMap[r.id] !== undefined ? clamp(Math.round(Number(allocMap[r.id]) || 0), 0, 10) : defW;
      allocWeights[r.id] = rawW;
      sumW += rawW;
    }

    const caps = {};
    const dedicatedCaps = {};
    const generalCaps = {};
    const allocatedVol = {};
    let usedVol = 0;

    // 精确最大余数整数分配，保证 ∑ allocatedVol[r] === totalBulkVol 零误差守恒
    const exactShares = [];
    let assignedSum = 0;
    for (const r of bulkDefs) {
      const effW = sumW > 0 ? allocWeights[r.id] : 1;
      const effSum = sumW > 0 ? sumW : Math.max(1, bulkDefs.length);
      const exact = totalBulkVol * (effW / effSum);
      const fl = Math.floor(exact);
      allocatedVol[r.id] = fl;
      assignedSum += fl;
      exactShares.push({ id: r.id, frac: exact - fl, w: effW });
    }
    let remVol = totalBulkVol - assignedSum;
    exactShares.sort((a, b) => (b.frac - a.frac) || (b.w - a.w));
    for (let i = 0; i < exactShares.length && remVol > 0; i++) {
      allocatedVol[exactShares[i].id] += 1;
      remVol -= 1;
    }

    for (const r of DATA.BASE_RESOURCES) {
      if (r.storageType === 'bulk') {
        if (!isBaseResUnlocked(state, r)) {
          caps[r.id] = 0;
          dedicatedCaps[r.id] = 0;
          generalCaps[r.id] = 0;
          allocatedVol[r.id] = 0;
        } else {
          const baseDed = (DATA.BASE_DEDICATED_CAPS && DATA.BASE_DEDICATED_CAPS[r.id]) || 70;
          const bldDed = r.id === 'food' ? rawFoodDedicated : 0;
          const foodSpecMult = r.id === 'food' ? (profile.mods.foodCapMult || 1.0) : 1.0;
          const dedCap = Math.round((baseDed + bldDed) * globalCapMult * foodSpecMult);
          const genCap = Math.floor((allocatedVol[r.id] || 0) / (r.vol || 1));
          dedicatedCaps[r.id] = dedCap;
          generalCaps[r.id] = genCap;
          caps[r.id] = dedCap + genCap;
          const overDed = Math.max(0, (state.res[r.id] || 0) - dedCap);
          usedVol += overDed * (r.vol || 1);
        }
      }
    }

    // 3. 精制品软库容（随时代/工坊/炉窑/仓库平滑扩容，满足所有工程单步投入同时杜绝 84,000+ 无上限滚雪球！）
    const craftCaps = {};
    const warehouseCount = (b.amphora_depot || 0) + (b.timber_storehouse || 0) + (b.iron_warehouse || 0);
    const craftCapScale = (1 + Math.max(0, (state.era || 1) - 1) * 0.55 + (b.workshop || 0) * 0.16 +
      ((b.bronze_smelter || 0) + (b.blast_furnace || 0)) * 0.14 + warehouseCount * 0.12) *
      (wonderIron ? 1.22 : 1.0) * storeCrispr;
    for (const c of DATA.CRAFT_RESOURCES) {
      craftCaps[c.id] = Math.round((c.baseCap || 240) * craftCapScale);
    }

    // 4. 知识上限（5 类互补科研建筑 + 入馆实证样本(上限40枚) + 皇家大典分期工程 + 奇观 + 学者阶级）
    const archivedSpecTotal = Object.values(state.archivedSpecimens || {}).reduce((a, v) => a + (v || 0), 0);
    const encyRank = (projs.proj_encyclopedia && projs.proj_encyclopedia.rank) || 0;
    const specCapBonus = Math.min(16, archivedSpecTotal) * 45 + Math.min(24, Math.max(0, archivedSpecTotal - 16)) * 20;
    rawKnowCap += specCapBonus;
    caps.knowledge = Math.round(
      rawKnowCap *
      profile.mods.knowledgeCapMult *
      civic.mods.knowledgeCapMult *
      social.classMods.knowledgeCapMult *
      (1 + encyRank * 0.14) *
      (wonderStone ? 1.15 : 1.0) *
      (wonderIron ? 1.22 : 1.0) *
      storeCrispr
    );

    // 5. 金币上限（5 条金税建筑 + 民户票据 + 大运河分期工程 + 商贾阶级）
    const canalRank = (projs.proj_canal_toll && projs.proj_canal_toll.rank) || 0;
    const citizenSafeBonus = state.techs.civic_notes ? (state.pop || 0) * 35 : 0;
    caps.gold = Math.round(
      (rawGoldCap + citizenSafeBonus) *
      civic.mods.goldCapMult *
      social.classMods.goldCapMult *
      (1 + canalRank * 0.12) *
      (wonderBronze ? 1.25 : 1.0) *
      (wonderIron ? 1.22 : 1.0) *
      storeCrispr
    );

    return {
      caps,
      craftCaps,
      dedicatedCaps,
      generalCaps,
      allocWeights,
      totalBulkVol,
      usedVol: Math.round(usedVol),
      allocatedVol
    };
  }

  // =========================================================================
  // 5. 支柱 ③ 产业网完整度 (0–100%) 与 三域生态红利
  // =========================================================================
  function getActiveProcessRoute(state, slotId) {
    const slot = DATA.PROCESS_SLOT_BY_ID[slotId];
    if (!slot) return null;
    if (slot.unlockTech && !state.techs[slot.unlockTech]) return null;
    const chosenId = (state.processRoutes && state.processRoutes[slotId]) || slot.defaultRoute;
    const r = slot.routes.find(x => x.id === chosenId && (!x.unlockTech || state.techs[x.unlockTech]));
    return r || slot.routes[0];
  }

  function computeIndustrialWeb(state, civic, social, capInfo, profile) {
    const isAq = !!(profile && profile.isAquatic);
    if (!state.techs.pottery_kiln) {
      return {
        unlocked: false,
        integrity: 0,
        synergyMult: 1.0,
        knowMult: 1.0,
        goldMult: 1.0,
        links: [],
        wasteLoadVol: 0,
        wasteOverflow: { ash: false, slag: false, tar: false, count: 0 }
      };
    }

    const masonryR = getActiveProcessRoute(state, 'masonry_proc');
    const agriR = getActiveProcessRoute(state, 'agri_proc');
    const charR = getActiveProcessRoute(state, 'charcoal_proc');
    const smeltR = getActiveProcessRoute(state, 'smelt_proc');
    const portR = getActiveProcessRoute(state, 'port_glass_proc');
    const scrubbers = state.buildings.scrubber_basin || 0;

    const links = [];
    let score = 38 + PRESTIGE.getWebBaseBonus(state.prestige) + (civic.mods.webIntegrityBonus || 0);
    if (state.projects && state.projects.wonder_iron && state.projects.wonder_iron.rank >= 1) score += 10;

    // 闭环 1：草木灰/矿碱沉渣（焙烧/烧炭副产 → 灰肥农田 / 光学玻璃闭环）
    const ashProduced = (masonryR && masonryR.id === 'kiln_brick') || !!charR;
    const ashConsumed = (agriR && (agriR.id === 'ash_rotation' || agriR.id === 'intensive_terrace')) || (portR && portR.id === 'optical_closed_loop') || (state.buildings.glass_works || 0) > 0;
    if (ashProduced) {
      if (ashConsumed) {
        score += 18;
        links.push({ id: 'ash_loop', label: isAq ? '矿碱沉渣 → 藻床/晶镜闭环' : '草木灰 → 灰肥/玻璃闭环', status: 'closed' });
      } else {
        score -= 8;
        links.push({ id: 'ash_loop', label: isAq ? '矿碱沉渣未闭环（滞留占仓）' : '草木灰未闭环（滞留占仓）', status: 'open' });
      }
    }

    // 闭环 2：冶炼矿渣（青铜/高炉副产 → 矿渣路基 / 矿渣火山灰水泥 / 洗涤站）
    const slagCementActive = !!(masonryR && masonryR.id === 'slag_cement_route');
    const slagRoadbedActive = !!(masonryR && masonryR.id === 'slag_roadbed');
    const slagConsumed = slagCementActive || slagRoadbedActive || scrubbers > 0;
    if (state.techs.bronze_smelting) {
      if (slagCementActive || scrubbers > 0) {
        score += 20;
        links.push({ id: 'slag_loop', label: isAq ? '压差矿渣 → 沉降礁泥闭环' : '冶炼矿渣 → 火山灰水泥闭环', status: 'closed' });
      } else if (slagRoadbedActive) {
        score += 14;
        links.push({ id: 'slag_loop', label: isAq ? '压差矿渣 → 填礁路基闭环' : '冶炼矿渣 → 矿渣路基闭环', status: 'closed' });
      } else {
        score -= 10;
        links.push({ id: 'slag_loop', label: isAq ? '压差矿渣未闭环（污染洋流且占仓）' : '冶炼矿渣未闭环（污染水文且占仓）', status: 'open' });
      }
    }

    // 闭环 3：木煤焦油/深海沥青胶（焖烧/焦化副产 → 河港防腐 / 光学双闭环 / 洗涤站）
    if (state.techs.retort_kiln && charR && (charR.id === 'retort_charcoal' || charR.id === 'coking_route')) {
      const tarConsumed = (portR && (portR.id === 'tar_waterproof' || portR.id === 'optical_closed_loop')) || scrubbers > 0;
      if (tarConsumed) {
        score += 16;
        links.push({ id: 'tar_loop', label: isAq ? '深海沥青胶 → 洋港封舱闭环' : '木煤焦油 → 港务防腐闭环', status: 'closed' });
      } else {
        score -= 8;
        links.push({ id: 'tar_loop', label: isAq ? '深海沥青胶未闭环（滞留占仓）' : '木煤焦油未闭环（滞留占仓）', status: 'open' });
      }
    }

    // 闭环 4：高纯硅砂与光学玻璃（Era 3）
    if (state.techs.optical_glass) {
      if ((state.buildings.glass_works || 0) > 0 && (state.buildings.observatory || 0) > 0) {
        score += 14;
        links.push({ id: 'optical_loop', label: isAq ? '晶砂+矿碱 → 深海晶镜→观测/刻藏' : '硅砂+灰碱 → 光学玻璃→观象/印刷', status: 'closed' });
      } else {
        links.push({ id: 'optical_loop', label: isAq ? '深海晶镜链待接通' : '光学玻璃链待接通', status: 'partial' });
      }
    }

    // 闭环 5：生态洗涤站主动兜底
    if (scrubbers > 0) {
      score += Math.min(16, scrubbers * 6);
    }

    // 检查废料堆积罚分：先对基础分封顶 [0, 100]，再扣减真实满溢罚分，彻底杜绝「100% 完整度 + ⚠ 废料满溢」自相矛盾！
    let wasteLoadVol = 0;
    const wasteOverflow = { ash: false, slag: false, tar: false, count: 0 };
    const closedMap = {
      ash: ashConsumed,
      slag: slagConsumed,
      tar: (portR && (portR.id === 'tar_waterproof' || portR.id === 'optical_closed_loop')) || scrubbers > 0
    };
    let overflowPenalty = 0;
    for (const wid of ['ash', 'slag', 'tar']) {
      const amt = state.res[wid] || 0;
      const cap = (capInfo.caps && capInfo.caps[wid]) || 0;
      const def = DATA.BASE_RES_BY_ID[wid];
      wasteLoadVol += amt * (def ? def.vol : 1);
      const isClosed = !!closedMap[wid];
      const jammed = cap > 0 && ((!isClosed && amt > cap * 0.75) || (isClosed && amt >= cap * 0.96));
      if (jammed) {
        wasteOverflow[wid] = true;
        wasteOverflow.count++;
        overflowPenalty += isClosed ? 6 : 12;
      }
    }

    const baseIntegrity = clamp(score, 0, 100);
    const integrity = Math.round(clamp(baseIntegrity - overflowPenalty, 0, 100));
    const maxSynergy = 0.28 + (state.techs.continental_grid ? 0.12 : 0) + (civic.mods.webSynergyBonus || 0) + (social.classMods.webSynergyBonus || 0);
    const synergyMult = 1 + (integrity / 100) * maxSynergy;
    const knowMult = 1 + (integrity / 100) * 0.22;
    const goldMult = 1 + (integrity / 100) * 0.16;

    return {
      unlocked: true,
      integrity,
      synergyMult,
      knowMult,
      goldMult,
      links,
      wasteLoadVol: Math.round(wasteLoadVol),
      wasteOverflow,
      routes: { masonryR, agriR, charR, smeltR, portR }
    };
  }

  function computeEcoMultipliers(state, civic) {
    const eco = state.eco || { biomass: 82, hydro: 84, atmo: 88 };
    const greenBoost = civic.mods.ecoGreenBoost || 1.0;

    const biomassZone = eco.biomass >= 75 ? 'green' : (eco.biomass < 40 ? 'red' : 'yellow');
    const hydroZone = eco.hydro >= 75 ? 'green' : (eco.hydro < 40 ? 'red' : 'yellow');
    const atmoZone = eco.atmo >= 75 ? 'green' : (eco.atmo < 40 ? 'red' : 'yellow');

    return {
      zones: { biomass: biomassZone, hydro: hydroZone, atmo: atmoZone },
      foodLumberMult: biomassZone === 'green' ? (1 + 0.12 * greenBoost) : (biomassZone === 'red' ? 0.85 : 1.0),
      hydroExtractMult: hydroZone === 'green' ? (1 + 0.10 * greenBoost) : (hydroZone === 'red' ? 0.88 : 1.0),
      hydroSmeltMult: hydroZone === 'red' ? 0.88 : 1.0,
      hydroTradeMult: hydroZone === 'green' ? (1 + 0.12 * greenBoost) : (hydroZone === 'red' ? 0.90 : 1.0),
      hydroPowerMult: hydroZone === 'green' ? (1 + 0.12 * greenBoost) : 1.0,
      atmoObsMult: atmoZone === 'green' ? (1 + 0.28 * greenBoost) : (atmoZone === 'red' ? 0.80 : 1.0),
      bioSpecGreenBonus: biomassZone === 'green' ? 0.010 * greenBoost : 0,
      engSpecGreenBonus: atmoZone === 'green' ? 0.012 * greenBoost : 0
    };
  }

  // =========================================================================
  // 6. 实时市场价格（含景气波动 + 跨周期严密防套利价差，绝不无限印钞！）
  // =========================================================================
  function getMarketPrices(state, profile, civic) {
    const shift = state.marketShift && DATA.MARKET_SHIFT_BY_ID[state.marketShift.id];
    const wharves = state.buildings.harbor_wharf || 0;
    const barters = state.buildings.barter_post || 0;
    const rateImprove = Math.min(0.32, wharves * 0.04 + barters * 0.02);
    const buyDisc = (profile.mods.tradeDiscountMult || 1) * (civic.mods.tradeDiscountMult || 1) * (1 - rateImprove * 0.40);
    const noBuyChallengeSellMult = (state.challenges && state.challenges.no_market_buy) ? 0.70 : 1.0;
    const sellBoost = (1 + rateImprove * 0.36) * (civic.mods.tradeSellBonusMult || 1) * noBuyChallengeSellMult;
    const prices = {};
    for (const r of DATA.BASE_RESOURCES) {
      if (!r.market) continue;
      const shiftMult = (shift && shift.res === r.id) ? shift.priceMult : 1.0;
      const bias = clamp((state.marketBias && state.marketBias[r.id]) || 0, -0.35, 0.65);
      const mid = r.basePrice * shiftMult * (1 + bias);
      const buy = Math.max(1, Math.round(mid * 1.28 * buyDisc * 10) / 10);
      // 严守：即使处于最高景气波峰，卖价也严低于常态基准买价 × 0.94，从数学上根绝跨波动囤货套利印钞！
      const baseNormalBuy = Math.max(1, r.basePrice * 1.28 * buyDisc);
      const rawSell = Math.round(mid * 0.62 * sellBoost * 10) / 10;
      const sell = Math.max(0.5, Math.min(buy * 0.72, Math.round(baseNormalBuy * 0.94 * 10) / 10, rawSell));
      prices[r.id] = { buy, sell, mid: Math.round(mid * 10) / 10, shiftMult };
    }
    return prices;
  }

  // =========================================================================
  // 7. 士气与战力计算
  // =========================================================================
  function computeMorale(state, profile, civic, social, popInfoOpt) {
    const b = state.buildings;
    const projs = state.projects || {};
    const season = DATA.SEASONS[state.seasonIdx || 0];
    const weather = DATA.WEATHERS[state.weatherIdx || 0];
    const monRank = (projs.proj_civic_monument && projs.proj_civic_monument.rank) || 0;
    const popInfo = popInfoOpt || computePopAndJobsCap(state, profile);

    let cap = 106 + (b.amphitheatre || 0) * 4 + monRank * 2;
    let m = 100 + (profile.mods.moraleBonus || 0) + (civic.mods.moraleBonus || 0);
    m += (b.amphitheatre || 0) * 5;

    // 税率影响（严格支持 0% 税率！）
    const taxRateVal = (typeof state.taxRate === 'number' && Number.isFinite(state.taxRate)) ? state.taxRate : 15;
    const taxPen = (taxRateVal - 10) * 0.55 * (civic.mods.taxPenaltyMult || 1);
    m -= taxPen;

    // 拥挤度士气修正（接通 overcrowdMoralePenaltyMult：高密群居减半、独行捕食放大！）
    if (popInfo && popInfo.popCap > 0 && (state.pop || 0) >= 8) {
      const occRatio = (state.pop || 0) / popInfo.popCap;
      if (occRatio > 0.90) {
        const overcrowdPen = ((occRatio - 0.90) / 0.10) * 5 * (profile.mods.overcrowdMoralePenaltyMult || 1);
        m -= overcrowdPen;
      }
    }

    // 天气与水栖豁免
    let wMorale = weather.morale || 0;
    if (wMorale < 0 && profile.mods.rainMoraleImmune && (weather.id === 'rain' || weather.id === 'storm')) {
      wMorale = 0;
    }
    m += wMorale;

    // 兵力压力（肉食族减半）
    const soldiers = (state.jobs && state.jobs.soldier) || 0;
    if (soldiers > 0) {
      m -= soldiers * 0.45 * (profile.mods.soldierMoralePenaltyMult || 1);
    }

    // 消费品供给与阶级整体凝聚
    if ((state.res.resin_goods || 0) >= 2) m += 4;
    if (social.unlocked) {
      const avgApp = (social.classes.labor.approval + social.classes.artisan.approval + social.classes.merchant.approval + social.classes.scholar.approval) / 4;
      m += (avgApp - 60) * 0.22;
    }

    // 饥荒重罚
    if ((state.res.food || 0) <= 0.1 && state.pop > 0) m -= 18;

    const raw = Math.round(m);
    const current = Math.round(clamp(m, 55, cap));
    // 士气转为产率乘区（100% -> 1.00，125% -> 1.18，70% -> 0.85）
    const prodMult = current >= 100 ? (1 + (current - 100) * 0.0072) : (1 - (100 - current) * 0.005);

    return { current, raw, cap, prodMult, season, weather };
  }

  function computeArmyPower(state, profile, civic) {
    const soldiers = (state.jobs && state.jobs.soldier) || 0;
    const garrisons = state.buildings.garrison || 0;
    const gEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.garrison, state.techs).eff;
    const techMult = 1 + (state.techs.bronze_smelting ? 0.35 : 0) + (state.techs.iron_smelting ? 0.45 : 0) + (state.techs.steel_crucible ? 0.35 : 0);
    const resilienceBonus = clamp(1 + (1 - (profile.mods.raidLossMult || 1)) * 0.15, 0.88, 1.12);
    const power = (soldiers * 6.5 + garrisons * (gEff.defenseFlat || 6)) * techMult * profile.mods.armyPowerMult * civic.mods.armyPowerMult * resilienceBonus;
    return Math.round(power * 10) / 10;
  }

  // =========================================================================
  // 8. 核心全量产耗计算（严格守恒 + 完整透明 breakdown 账本）
  // =========================================================================
  function computeRates(state, profile) {
    const b = state.buildings;
    const j = state.jobs;
    const t = state.techs;
    const projs = state.projects || {};
    const surveyBonuses = computeSurveyBonuses(state);
    const surveyCrew = getSurveyCrewUsage(state);
    const civic = computeCivicMods(state);
    const social = computeSocialClasses(state, civic, profile);
    const popInfo = computePopAndJobsCap(state, profile);
    const capInfo = computeCaps(state, profile, civic, social, surveyBonuses);
    const web = computeIndustrialWeb(state, civic, social, capInfo, profile);
    const ecoM = computeEcoMultipliers(state, civic);
    const morale = computeMorale(state, profile, civic, social, popInfo);
    const prices = getMarketPrices(state, profile, civic);
    const isAq = !!profile.isAquatic;
    const cladeId = profile.cladeRuleId || 'standard';

    const globalPreMult = PRESTIGE.getGlobalMult(state.prestige, state.challenges);
    const wonderStone = (projs.wonder_stone && projs.wonder_stone.rank >= 1) ? 1.06 : 1.0;
    const wonderBronze = (projs.wonder_bronze && projs.wonder_bronze.rank >= 1) ? 1.08 : 1.0;
    const wonderIron = (projs.wonder_iron && projs.wonder_iron.rank >= 1) ? 1.12 : 1.0;
    const wonderGlobal = wonderStone * wonderBronze * wonderIron;

    // 季节与天气乘区（补齐植物/两栖/真菌精细气候节律！）
    const season = morale.season;
    const weather = morale.weather;
    let seasonFoodMult = season.foodMult;
    if (season.id === 'winter') {
      if (profile.mods.winterImmune) seasonFoodMult = 1.0;
      else {
        const drop = (1 - seasonFoodMult) * profile.mods.winterPenaltyMult * (profile.mods.winterExtraCold ? 1.18 : 1.0);
        seasonFoodMult = Math.max(0.48, 1 - drop);
      }
    }
    if (weather.id === 'drought' && !profile.mods.droughtImmune) {
      seasonFoodMult *= (weather.foodMult || 0.84);
    }

    let weatherProdMult = weather.prodMult || 1.0;
    if (weatherProdMult < 1.0) {
      if (weather.id === 'storm' && profile.mods.snowImmune) weatherProdMult = 1.0;
      else weatherProdMult = 1 - (1 - weatherProdMult) * profile.mods.weatherPenaltyMult;
    }
    if (profile.mods.winterStormProdMult !== 1 && (season.id === 'winter' || weather.id === 'storm')) {
      weatherProdMult *= profile.mods.winterStormProdMult;
    }
    if (profile.mods.sunnyDayProdMult !== 1 && weather.id === 'sunny') {
      weatherProdMult *= profile.mods.sunnyDayProdMult;
    }
    if (profile.mods.cloudyRainProdMult !== 1 && (weather.id === 'cloudy' || weather.id === 'rain' || weather.id === 'storm' || season.id === 'winter')) {
      weatherProdMult *= profile.mods.cloudyRainProdMult;
    }
    if (profile.mods.rainProdMult !== 1 && weather.id === 'rain') {
      weatherProdMult *= profile.mods.rainProdMult;
    }
    if (profile.mods.summerProdBonus && (season.id === 'summer' || season.id === 'spring')) {
      weatherProdMult *= (1 + profile.mods.summerProdBonus);
    }
    // 植物类群光合节律：春夏晴朗/多云享光合峰；秋冬或阴雨风雪转入休眠节律
    if (cladeId === 'plant_photosyn') {
      if ((season.id === 'spring' || season.id === 'summer') && (weather.id === 'sunny' || weather.id === 'cloudy')) {
        weatherProdMult *= profile.mods.sunnySeasonProdMult;
      } else if (season.id === 'autumn' || season.id === 'winter' || weather.id === 'rain' || weather.id === 'storm') {
        weatherProdMult *= profile.mods.dimSeasonProdMult;
      }
    }

    const baseProdMult = globalPreMult * profile.mods.allProdMult * wonderGlobal * morale.prodMult * weatherProdMult;
    const workerEff = profile.mods.workerEffMult || 1.0;

    // 机械功率（严格连续守恒：水车纵向升维零燃料；蒸汽机严格按实时可烧煤炭比例出功，绝不允许 0.51 煤驱动 10 台满载！）
    const wmEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.watermill, t).eff;
    const waterPower = (b.watermill || 0) * (wmEff.mechPower || 0) * (season.waterMult || 1) * (weather.waterMult || 1) * (civic.mods.waterPowerMult || 1) * ecoM.hydroPowerMult;
    const steamCount = b.steam_engine || 0;
    const steamCoalNeed = steamCount * 0.75;
    const coalStock = Math.max(0, state.res.coal || 0);
    const coalSupplyEst = coalStock + ((b.coal_mine || 0) * 0.85 + (j.coal_miner || 0) * 0.92);
    const steamActiveRatio = (steamCount <= 0 || (coalStock <= 0.01 && (b.coal_mine || 0) === 0 && (j.coal_miner || 0) === 0))
      ? 0
      : clamp(coalSupplyEst / Math.max(0.01, steamCoalNeed), 0, 1);
    const steamPower = steamCount * 7.5 * steamActiveRatio;
    const steamSmeltPrintMult = 1 + steamCount * 0.18 * steamActiveRatio;
    const totalMechPower = waterPower + steamPower;
    // 机械功率平滑放大采掘与加工（对数软上限提至 +85%，让蒸汽机与水力轴成为 Era 3 关键引擎！）
    const mechBoostMult = 1 + Math.min(0.85, Math.log1p(totalMechPower * 0.35) * 0.28);

    // 初始化产耗字典与透明账本
    const rates = {};
    const grossProduced = {};
    const breakdown = {};
    const addRate = (resId, delta, label) => {
      if (!delta || Math.abs(delta) < 1e-6) return;
      rates[resId] = (rates[resId] || 0) + delta;
      if (delta > 0) grossProduced[resId] = (grossProduced[resId] || 0) + delta;
      if (!breakdown[resId]) breakdown[resId] = [];
      breakdown[resId].push({ label, delta: Math.round(delta * 100) / 100 });
    };

    const specimenRates = { geo: 0, bio: 0, eng: 0, soc: 0 };
    // 生态回复与生态损耗严格分账，确保「脆弱生物圈 (+45% 总消耗)」与物种减耗倍率作用于真实总耗而非净值！
    const ecoRegen = { biomass: 0.16, hydro: 0.18, atmo: 0.22 };
    const ecoDrain = { biomass: 0, hydro: 0, atmo: 0 };
    const addEco = (domain, val) => {
      if (!val || Math.abs(val) < 1e-6) return;
      if (val > 0) ecoRegen[domain] = (ecoRegen[domain] || 0) + val;
      else ecoDrain[domain] = (ecoDrain[domain] || 0) + (-val);
    };

    // 废料堆积生态惩罚（废料满溢时持续侵蚀三域生态，逼迫启用闭环工艺或建造洗涤生态站！）
    if (web.wasteOverflow && web.wasteOverflow.count > 0) {
      const scrubReduce = (b.scrubber_basin || 0) >= 2 ? 0.50 : 1.0;
      if (web.wasteOverflow.ash) addEco('biomass', -0.22 * scrubReduce);
      if (web.wasteOverflow.slag) addEco('hydro', -0.28 * scrubReduce);
      if (web.wasteOverflow.tar) {
        addEco('hydro', -0.22 * scrubReduce);
        addEco('atmo', -0.22 * scrubReduce);
      }
    }

    // ---------- A. 支柱 ① 地形探索与勘探驻队产出（严格 Lv.0 零产出；星球词缀 nodeMults 仅作用于地层节点，杜绝双重相乘！） ----------
    const activeNodes = state.activeNodes || [];
    const nodeMults = profile.mods.nodeMults || {};
    const extractBaseMult = baseProdMult * civic.mods.extractMult * social.classMods.extractMult * ecoM.hydroExtractMult * mechBoostMult;
    const foodInfraMult = (1 + (b.irrigation || 0) * 0.10 + (b.watermill || 0) * 0.12) * surveyBonuses.foodMult * civic.mods.foodMult * social.classMods.foodMult;
    for (const nid of activeNodes) {
      const node = DATA.SURVEY_NODE_BY_ID[nid];
      if (!node) continue;
      const lv = clamp(Math.floor((state.nodeLevels && state.nodeLevels[nid]) || 0), 0, 3);
      if (lv < 1) continue; // Lv.0 仅探明未投资：严守 0 产出、0 污染！
      const yieldMap = lv === 3 ? node.lv3Yield : (lv === 2 ? node.lv2Yield : node.lv1Yield);
      for (const [rId, amt] of Object.entries(yieldMap || {})) {
        const def = DATA.BASE_RES_BY_ID[rId];
        if (def && def.unlockTech && !t[def.unlockTech]) continue;
        const affixM = nodeMults[rId] || 1.0;
        const rMult = (rId === 'food' ? profile.mods.foodMult * ecoM.foodLumberMult * foodInfraMult
          : rId === 'lumber' ? profile.mods.lumberMult * ecoM.foodLumberMult
          : rId === 'stone' ? profile.mods.stoneMult
          : (rId === 'copper' || rId === 'tin' || rId === 'iron_ore') ? (profile.mods.oreMult * civic.mods.oreMult)
          : rId === 'coal' ? profile.mods.coalMult : 1.0);
        addRate(rId, amt * affixM * rMult * extractBaseMult, `开采小队(Lv.${lv}):${isAq ? node.oceanName : node.name}`);
      }
      const spec = lv === 3 ? node.lv3Specimen : (lv === 2 ? node.lv2Specimen : null);
      if (spec) specimenRates[spec.id] += spec.rate;
      const ecoMap = (node.ecoImpact && node.ecoImpact[lv]) || {};
      for (const [d, v] of Object.entries(ecoMap)) addEco(d, v);
    }

    // ---------- B. 食源与人口消耗（严守无 rations、四大类群真实分歧、灌渠与水车对全部食源链生效！） ----------
    const agriR = web.routes && web.routes.agriR;
    // 解锁硅砂分选后自动为光学玻璃科技(需 28 灰)预留 34 份灰/矿碱，避免拆闭环攒灰！
    const ashReserve = t.optical_glass ? 18 : (t.silica_sifting ? 34 : 2);
    const ashAvail = (state.res.ash || 0) >= ashReserve;
    const agriClosed = agriR && agriR.consumesWaste === 'ash' && ashAvail;
    const agriFoodMult = agriR ? (agriClosed ? agriR.foodMult : (agriR.consumesWaste ? 1.08 : agriR.foodMult)) : 1.0;
    if (agriR && agriR.ecoDelta) {
      for (const [d, v] of Object.entries(agriR.ecoDelta)) {
        addEco(d, (agriR.consumesWaste && !agriClosed && v > 0) ? v * 0.25 : v);
      }
    }

    const farmEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.farm, t).eff;
    const farmFoodMult = foodInfraMult * agriFoodMult * profile.mods.foodMult * ecoM.foodLumberMult * seasonFoodMult * baseProdMult;
    const farmerPer = cladeId === 'carnivore_hunt'
      ? (1.45 * (1 + (b.hunting_camp || 0) * 0.16) * workerEff)
      : ((t.farming ? 1.45 * profile.mods.farmMult : 1.35) * (1 + (b.farm || 0) * 0.12) * workerEff);
    if ((j.farmer || 0) > 0) {
      const fLabel = cladeId === 'carnivore_hunt' ? (isAq ? '深海捕捞' : '围猎采食') : DATA.getJobName('farmer', isAq, cladeId);
      addRate('food', j.farmer * farmerPer * farmFoodMult, fLabel);
    }
    if ((b.farm || 0) > 0) addRate('food', b.farm * (farmEff.foodFlat || 0.65) * profile.mods.farmMult * farmFoodMult, DATA.getBuildingName('farm', t, isAq, cladeId));
    if ((b.hunting_camp || 0) > 0) {
      const hMult = profile.mods.huntMult * profile.mods.huntBuildingMult * foodInfraMult * baseProdMult * profile.mods.foodMult;
      const hLabel = DATA.getBuildingName('hunting_camp', t, isAq, cladeId);
      addRate('food', b.hunting_camp * 0.72 * hMult, hLabel);
      if (t.hunting_craft) addRate('furs', b.hunting_camp * 0.34 * hMult, hLabel);
    }
    if ((b.pasture || 0) > 0) {
      const pMult = profile.mods.huntBuildingMult * foodInfraMult * baseProdMult * profile.mods.foodMult;
      const pLabel = DATA.getBuildingName('pasture', t, isAq, cladeId);
      addRate('food', b.pasture * 1.15 * pMult, pLabel);
      if (t.hunting_craft) addRate('furs', b.pasture * 0.48 * pMult, pLabel);
      specimenRates.bio += b.pasture * 0.008;
    }

    // 类群结构规则：真菌腐殖与堆肥转化、肉食卫士巡猎、植物根系/假根生物矿化（石料 + 陶土）
    if (profile.mods.lumberFoodPerWorker > 0 && (j.lumberjack || 0) > 0) {
      addRate('food', j.lumberjack * profile.mods.lumberFoodPerWorker * foodInfraMult * profile.mods.foodMult * ecoM.foodLumberMult * baseProdMult, isAq ? '菌丝腐殖(藻)' : '菌丝腐殖(林)');
    }
    if (profile.mods.quarryFoodPerWorker > 0 && (j.quarry || 0) > 0) {
      addRate('food', j.quarry * profile.mods.quarryFoodPerWorker * foodInfraMult * profile.mods.foodMult * ecoM.foodLumberMult * baseProdMult, isAq ? '菌丝腐殖(礁)' : '菌丝腐殖(石)');
    }
    if (profile.mods.compostMode && agriClosed && (state.res.lumber || 0) >= 25) {
      const compostRate = Math.min(0.60, 0.25 + (b.farm || 0) * 0.06);
      addRate('lumber', -compostRate, isAq ? '菌网藻材堆肥' : '菌网枯木堆肥');
      addRate('food', compostRate * 2.4 * baseProdMult, isAq ? '菌网堆肥转化' : '菌网堆肥转化');
    }
    if (profile.mods.guardFoodPerFreeSoldier > 0 && (j.soldier || 0) > 0) {
      addRate('food', j.soldier * profile.mods.guardFoodPerFreeSoldier * profile.mods.huntMult * foodInfraMult * baseProdMult, isAq ? '礁卫巡猎' : '卫士巡猎');
      if (t.hunting_craft) addRate('furs', j.soldier * profile.mods.guardFursPerFreeSoldier * baseProdMult, isAq ? '礁卫巡猎' : '卫士巡猎');
    }
    if (profile.mods.sappyStoneBase > 0) {
      const sapLabel = isAq ? '假根生物矿化' : '根系树脂矿化';
      addRate('stone', (profile.mods.sappyStoneBase + (state.pop || 0) * profile.mods.sappyStonePerPop) * baseProdMult, sapLabel);
      if (profile.mods.sappyClayBase > 0 && (t.quarrying || t.pottery_kiln)) {
        addRate('clay', (profile.mods.sappyClayBase + (state.pop || 0) * (profile.mods.sappyClayPerPop || 0)) * baseProdMult, sapLabel);
      }
    }

    // 人口口粮消耗
    let consumeMult = profile.mods.foodConsumeMult * civic.mods.foodConsumeMult;
    if (weather.id === 'sunny') consumeMult *= profile.mods.sunnyFoodConsumeMult;
    if (weather.id === 'drought') consumeMult *= profile.mods.droughtFoodConsumeMult;
    const foodConsume = (state.pop || 0) * 0.62 * consumeMult;
    if (foodConsume > 0) addRate('food', -foodConsume, isAq ? '族群藻贝消耗' : '人口口粮');

    // ---------- C. 林木、采石、矿井、煤矿（主城仅吃物种/制度/科技/地貌品级，绝不重复叠乘星球地层 nodeMults！） ----------
    const sawEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.sawmill, t).eff;
    const lumberMult = (1 + (b.lumber_camp || 0) * 0.10 + (b.sawmill || 0) * ((sawEff.lumberMultPct || 18) / 100)) * surveyBonuses.lumberMult * profile.mods.lumberMult * civic.mods.lumberMult * ecoM.foodLumberMult * extractBaseMult;
    if ((j.lumberjack || 0) > 0) addRate('lumber', j.lumberjack * 1.15 * workerEff * lumberMult, DATA.getJobName('lumberjack', isAq, cladeId));
    if ((b.lumber_camp || 0) > 0) addRate('lumber', b.lumber_camp * 0.78 * lumberMult, DATA.getBuildingName('lumber_camp', t, isAq, cladeId));
    if ((b.sawmill || 0) > 0) addRate('lumber', b.sawmill * 1.25 * lumberMult, DATA.getBuildingName('sawmill', t, isAq, cladeId));
    if ((b.forest_nursery || 0) > 0) {
      addRate('lumber', b.forest_nursery * 1.10 * baseProdMult * ecoM.foodLumberMult, isAq ? '巨藻保育床' : '育林复育场');
      addEco('biomass', b.forest_nursery * 0.32);
      specimenRates.bio += b.forest_nursery * 0.006;
    }

    const qEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.quarry_pit, t).eff;
    const swEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.stone_works, t).eff;
    const stoneMult = (1 + (b.quarry_pit || 0) * 0.10 + (b.stone_works || 0) * 0.14) * surveyBonuses.stoneMult * profile.mods.stoneMult * extractBaseMult;
    if ((j.quarry || 0) > 0) addRate('stone', j.quarry * 1.05 * workerEff * stoneMult, isAq ? '玄武采掘工' : '采石工');
    if ((b.quarry_pit || 0) > 0) {
      addRate('stone', b.quarry_pit * 0.68 * stoneMult, isAq ? '浅表玄武坑' : '浅层采石坑');
      if (qEff.clayFlat && t.pottery_kiln) addRate('clay', b.quarry_pit * qEff.clayFlat * stoneMult, isAq ? '玄武筛分硅泥' : '采石筛分陶土');
    }
    if ((b.stone_works || 0) > 0) {
      addRate('stone', b.stone_works * 1.45 * stoneMult, isAq ? '深崖采礁场' : '深层采石场');
      if (t.pottery_kiln) addRate('clay', b.stone_works * 0.62 * stoneMult, isAq ? '深崖礁场副产' : '深层石场副产');
      if (swEff.silicaFlat && t.silica_sifting) addRate('silica', b.stone_works * swEff.silicaFlat * stoneMult, isAq ? '晶砂分选副产' : '硅砂分选副产');
    }

    const mmEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.metal_mine, t).eff;
    const oreMult = surveyBonuses.oreMult * profile.mods.oreMult * civic.mods.oreMult * extractBaseMult;
    if ((j.miner || 0) > 0 && t.copper_mining) {
      const mLabel = isAq ? '热泉矿工' : '金属矿工';
      addRate('copper', j.miner * 0.62 * workerEff * oreMult, `${mLabel}(铜)`);
      if (t.tin_prospecting) addRate('tin', j.miner * 0.34 * workerEff * oreMult, `${mLabel}(锡)`);
      if (t.iron_mining) addRate('iron_ore', j.miner * 0.68 * workerEff * oreMult, `${mLabel}(铁)`);
    }
    if ((b.metal_mine || 0) > 0) {
      addRate('copper', b.metal_mine * 0.42 * oreMult, isAq ? '热泉矿井' : '铜锡矿井');
      if (mmEff.tinFlat && t.tin_prospecting) addRate('tin', b.metal_mine * mmEff.tinFlat * oreMult, isAq ? '热井伴生锡' : '矿井伴生锡');
      if (mmEff.ironOreFlat && t.iron_mining) addRate('iron_ore', b.metal_mine * mmEff.ironOreFlat * oreMult, isAq ? '深渊伴生磁铁' : '深井伴生铁');
    }

    const coalMult = profile.mods.coalMult * extractBaseMult;
    if ((j.coal_miner || 0) > 0 && t.coal_mining) addRate('coal', j.coal_miner * 0.92 * workerEff * coalMult, isAq ? '硫碳采掘工' : '深井煤矿工');
    if ((b.coal_mine || 0) > 0) addRate('coal', b.coal_mine * 0.85 * coalMult, isAq ? '深渊硫碳井' : '深井煤矿');

    // 蒸汽机耗煤（严格按 steamActiveRatio 连续守恒）
    if (steamActiveRatio > 0 && steamCoalNeed > 0) {
      addRate('coal', -steamCoalNeed * steamActiveRatio, isAq ? '热压涡轮耗热碳' : '蒸汽机耗煤');
      addEco('atmo', -steamCount * 0.50 * steamActiveRatio);
    }

    // ---------- D. 炭化/炼焦窑炉（严格守恒 + 满仓自动怠速，绝不空烧耗尽林木/原煤！） ----------
    const charR = web.routes && web.routes.charR;
    const kilns = b.kiln || 0;
    if (charR && kilns > 0 && t.charcoal_kiln) {
      const craftMultAll = baseProdMult * profile.mods.craftMult * civic.mods.craftMult * social.classMods.craftMult * web.synergyMult * mechBoostMult;
      const charFull = (state.res.charcoal || 0) >= (capInfo.caps.charcoal || 100) * 0.96;
      const runScale = kilns * (charFull ? 0.14 : 0.48) * craftMultAll;
      const inKey = Object.keys(charR.input)[0];
      const desiredNeed = charR.input[inKey] * runScale;
      const grossIn = Math.max(0, rates[inKey] || 0);
      const inStock = state.res[inKey] || 0;
      const inCap = capInfo.caps[inKey] || 200;
      // 严守：原料未达 70% 满仓前，炭窑最多占用当前毛产的 50%，绝不阻断木材/煤炭正常攒料建城！
      const maxAllowedBurn = inStock >= inCap * 0.70 ? desiredNeed : Math.max(0, grossIn * 0.50);
      const burnRatio = desiredNeed <= 0 ? 0 : clamp(maxAllowedBurn / desiredNeed, 0, 1);
      if (burnRatio > 0.02) {
        const crName = isAq && charR.oceanName ? charR.oceanName : charR.name;
        const cPrefix = isAq ? '硫碳舱' : '炭窑';
        addRate(inKey, -desiredNeed * burnRatio, `${cPrefix}:${crName}`);
        addRate('charcoal', charR.output.charcoal * runScale * burnRatio, `${cPrefix}:${crName}`);
        if (charR.byproduct) {
          for (const [bp, bpAmt] of Object.entries(charR.byproduct)) {
            const bpDef = DATA.BASE_RES_BY_ID[bp];
            if (bpDef && bpDef.unlockTech && !t[bpDef.unlockTech]) continue;
            addRate(bp, bpAmt * runScale * burnRatio, `副产:${crName}`);
          }
        }
        if (charR.ecoDelta) {
          for (const [d, v] of Object.entries(charR.ecoDelta)) addEco(d, v * Math.min(3.0, kilns * 0.50) * burnRatio);
        }
      }
    }

    // ---------- E. 工坊/窑炉/高炉/玻璃窑 自动精制品产线（严格原料守恒 + 公平配额 + 精制品满库怠速防浪费！） ----------
    const wsEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.workshop, t).eff;
    const craftYieldMult = PRESTIGE.getCraftYieldMult(state.prestige, state.challenges) * profile.mods.craftMult * civic.mods.craftMult * social.classMods.craftMult * web.synergyMult * (1 + (b.workshop || 0) * ((wsEff.craftEffPct || 8) / 100));
    const craftSpeedMult = PRESTIGE.getCraftSpeedMult(state.prestige) * profile.mods.craftSpeedMult * civic.mods.craftSpeedMult * mechBoostMult * (t.thermodynamic_law ? 1.16 : 1.0);
    const masonryR = web.routes && web.routes.masonryR;
    const smeltR = web.routes && web.routes.smeltR;
    const portR = web.routes && web.routes.portR;

    if ((b.irrigation || 0) > 0) {
      addEco('biomass', b.irrigation * 0.16);
      addEco('hydro', b.irrigation * 0.14);
    }
    if ((b.watermill || 0) > 0) addEco('hydro', b.watermill * 0.08);

    // 工匠精制（tools, fabric, pottery_brick, resin_goods, glass）按解锁公平平分产能，绝不让靠后产线饿死！
    const artisans = (j.artisan || 0) * workerEff;
    const activeArtisanLines = [];
    if (t.stone_tools) activeArtisanLines.push('tools');
    if (t.weaving_craft) activeArtisanLines.push('fabric');
    if (t.pottery_kiln) activeArtisanLines.push('pottery_brick');
    if (t.atelier_guild && (b.luxury_atelier || 0) > 0) activeArtisanLines.push('resin_goods');
    if (t.optical_glass && (b.glass_works || 0) > 0) activeArtisanLines.push('glass');

    if (artisans > 0 && activeArtisanLines.length > 0) {
      const share = artisans / activeArtisanLines.length;
      for (const cid of activeArtisanLines) {
        const cdef = DATA.CRAFT_RES_BY_ID[cid];
        const cName = DATA.getResName(cid, isAq, cladeId);
        // 精制品已达库容上限时自动停线不白烧原料！
        const cCap = (capInfo.craftCaps && capInfo.craftCaps[cid]) || 999999;
        if ((state.res[cid] || 0) >= cCap - 0.01) continue;

        let recipe = Object.assign({}, cdef.recipe);
        let lineMult = 1.0;
        let lineByproduct = null;

        if (cid === 'pottery_brick' && masonryR) {
          recipe = Object.assign({}, masonryR.brickInput);
          lineMult = masonryR.brickYield * (1 + (b.kiln || 0) * 0.22);
          lineByproduct = masonryR.byproduct;
          // 选矿渣路基时在未研「矿渣火山灰水泥(需38矿渣)」前自动保留 44 份矿渣研发储备，绝不逼玩家拆闭环攒渣！
          const slagMinBrick = (masonryR.id === 'slag_roadbed' && !t.slag_cement) ? 44 : 0.8;
          if ((masonryR.id === 'slag_cement_route' || masonryR.id === 'slag_roadbed') && (state.res.slag || 0) < slagMinBrick) {
            recipe = { stone: 5, clay: 3 };
            lineMult = 1.0;
          } else if (masonryR.ecoDelta) {
            for (const [d, v] of Object.entries(masonryR.ecoDelta)) addEco(d, v);
          }
        } else if (cid === 'resin_goods') {
          lineMult = 0.75 + (b.luxury_atelier || 0) * 0.35;
        } else if (cid === 'glass') {
          lineMult = (0.70 + (b.glass_works || 0) * 0.40) * profile.mods.glassCraftMult * civic.mods.glassCraftMult * (portR && portR.glassBonus ? (1 + portR.glassBonus) : 1.0);
        }

        const baseOps = share * 0.16 * craftSpeedMult * lineMult;
        let affordRatio = 1.0;
        for (const [inR, needPerOp] of Object.entries(recipe)) {
          const totalNeed = needPerOp * baseOps;
          const stock = state.res[inR] || 0;
          if (stock < 18) {
            const safeFlow = Math.max(0, rates[inR] || 0) * 0.45 + stock * 0.15;
            affordRatio = Math.min(affordRatio, clamp(safeFlow / Math.max(0.01, totalNeed), 0, 1));
          }
        }
        if (affordRatio > 0.01) {
          const ops = baseOps * affordRatio;
          for (const [inR, needPerOp] of Object.entries(recipe)) {
            addRate(inR, -needPerOp * ops, `${isAq ? '礁坊' : '工坊'}制${cName}`);
          }
          addRate(cid, ops * craftYieldMult, isAq ? '礁石精作坊' : '工艺工坊');
          if (lineByproduct) {
            for (const [bp, bpAmt] of Object.entries(lineByproduct)) {
              addRate(bp, bpAmt * ops, `副产(${cName})`);
            }
          }
        }
      }
    }

    // 冶金炉工产线（bronze, iron, steel — 严格消耗矿与燃料、受水文红区损耗影响并按炉况产矿渣！）
    const smelters = (j.smelter || 0) * workerEff;
    const activeSmeltLines = [];
    if (t.bronze_smelting && (b.bronze_smelter || 0) > 0) activeSmeltLines.push('bronze');
    if (t.iron_smelting && (b.blast_furnace || 0) > 0) activeSmeltLines.push('iron');
    if (t.steel_crucible && (b.blast_furnace || 0) > 0) activeSmeltLines.push('steel');

    if (smelters > 0 && activeSmeltLines.length > 0 && smeltR) {
      const share = smelters / activeSmeltLines.length;
      const fuelM = smeltR.fuelCostMult || 1.0;
      const metalMult = craftYieldMult * profile.mods.metalCraftMult * civic.mods.metalCraftMult * ecoM.hydroSmeltMult;
      const furnacePower = (b.bronze_smelter || 0) * 0.20 + (b.blast_furnace || 0) * 0.35;
      const smeltRouteName = isAq && smeltR.oceanName ? smeltR.oceanName : smeltR.name;

      const smeltDemandCount = {};
      const smeltInitGross = {};
      for (const mid of activeSmeltLines) {
        const mdef = DATA.CRAFT_RES_BY_ID[mid];
        for (const inR of Object.keys(mdef.recipe)) {
          smeltDemandCount[inR] = (smeltDemandCount[inR] || 0) + 1;
          if (smeltInitGross[inR] === undefined) smeltInitGross[inR] = Math.max(0, rates[inR] || 0);
        }
      }

      for (const mid of activeSmeltLines) {
        const mdef = DATA.CRAFT_RES_BY_ID[mid];
        const mCap = (capInfo.craftCaps && capInfo.craftCaps[mid]) || 999999;
        if ((state.res[mid] || 0) >= mCap - 0.01) continue;

        const mName = DATA.getResName(mid, isAq, cladeId);
        const recipe = {};
        for (const [inR, amt] of Object.entries(mdef.recipe)) {
          const isFuel = (inR === 'charcoal' || inR === 'coal');
          recipe[inR] = isFuel ? amt * fuelM : amt;
        }
        const hydroBonus = (smeltR.id === 'hydro_reduction') ? (1 + Math.min(0.35, waterPower * 0.05)) : 1.0;
        const steamFurnaceBonus = (mid === 'iron' || mid === 'steel') ? steamSmeltPrintMult : 1.0;
        const surveySmeltMult = surveyBonuses.smeltMult * ((mid === 'iron' || mid === 'steel') ? surveyBonuses.ironSteelMult : 1.0);
        const baseOps = share * 0.16 * craftSpeedMult * smeltR.smeltSpeedMult * surveySmeltMult * (1 + furnacePower) * hydroBonus * steamFurnaceBonus;

        let affordRatio = 1.0;
        for (const [inR, needPerOp] of Object.entries(recipe)) {
          const totalNeed = needPerOp * baseOps;
          const cnt = smeltDemandCount[inR] || 1;
          const stock = state.res[inR] || 0;
          const stockShare = stock / cnt;
          const grossShare = (smeltInitGross[inR] || 0) / cnt;
          const inCap = capInfo.caps[inR] || 200;
          const strictMax = stockShare + grossShare;
          let allowed = strictMax;
          if (stock < inCap * 0.45) {
            allowed = grossShare > 0.04
              ? Math.min(strictMax, grossShare * 0.72)
              : Math.min(strictMax, Math.max(0, stockShare - 2) * 0.35);
          }
          if (allowed < totalNeed) {
            affordRatio = Math.min(affordRatio, clamp(allowed / Math.max(0.01, totalNeed), 0, 1));
          }
        }
        if (affordRatio > 0.01) {
          const ops = baseOps * affordRatio;
          for (const [inR, needPerOp] of Object.entries(recipe)) {
            addRate(inR, -needPerOp * ops, `${isAq ? '熔析' : '冶炼'}${mName}`);
          }
          addRate(mid, ops * metalMult, `${isAq ? '熔析' : '冶金'}:${smeltRouteName}`);
          if (smeltR.slagPerSmelt) addRate('slag', ops * smeltR.slagPerSmelt, isAq ? '压差矿渣副产' : '冶炼矿渣副产');
          if (smeltR.silicaBonus && t.silica_sifting) addRate('silica', ops * smeltR.silicaBonus, isAq ? '热泉精炼副产晶砂' : '水力精炼副产硅砂');
          if (smeltR.geoSpecBonus) specimenRates.geo += smeltR.geoSpecBonus * affordRatio;
        }
      }
      if (smeltR.ecoDelta) {
        const scale = Math.min(3.0, ((b.bronze_smelter || 0) + (b.blast_furnace || 0)) * 0.45);
        for (const [d, v] of Object.entries(smeltR.ecoDelta)) addEco(d, v * scale);
      }
    }

    // ---------- E2. 闭环废料下游消纳（按上游毛副产动态伸缩，已闭环不爆仓、未闭环必满溢受罚！） ----------
    if (agriClosed && agriR.wasteBurnPerSec) {
      const ashBaseBurn = agriR.wasteBurnPerSec * (1 + (b.farm || 0) * 0.14 + (b.irrigation || 0) * 0.22);
      const ashUp = grossProduced.ash || 0;
      const ashBurn = Math.max(ashBaseBurn, (state.res.ash || 0) > ashReserve + 15 ? ashUp * 0.94 : ashUp * 0.78);
      addRate('ash', -ashBurn, isAq ? '矿碱藻床消纳' : '灰肥轮作消纳');
    }

    const tarAvail = (state.res.tar || 0) >= 0.3;
    const portTarClosed = portR && portR.consumesWaste === 'tar' && tarAvail;
    if (portTarClosed && portR.wasteBurnPerSec) {
      const tarBaseBurn = portR.wasteBurnPerSec * (1 + (b.harbor_wharf || 0) * 0.35 + (b.kiln || 0) * 0.18);
      const tarUp = grossProduced.tar || 0;
      const tarBurn = Math.max(tarBaseBurn, (state.res.tar || 0) > 15 ? tarUp * 0.96 : tarUp * 0.80);
      addRate('tar', -tarBurn, isAq ? '洋港封舱消纳' : '港务防腐消纳');
      if (portR.consumesWaste2 === 'ash' && ashAvail) {
        const optAshBurn = Math.max(portR.wasteBurnPerSec * 0.85 * (1 + (b.glass_works || 0) * 0.25), (grossProduced.ash || 0) * 0.30);
        addRate('ash', -optAshBurn, isAq ? '晶镜双闭环消纳' : '光学双闭环消纳');
      }
      if (portR.engSpecBonus) specimenRates.eng += portR.engSpecBonus;
    }
    if (portR && portR.ecoDelta && (!portR.consumesWaste || portTarClosed)) {
      for (const [d, v] of Object.entries(portR.ecoDelta)) addEco(d, v);
    }

    // 矿渣路基 / 矿渣火山灰水泥 闭环副产稳定消纳（未研矿渣水泥前预留 44 份矿渣储备，已研后紧控不爆仓！）
    const slagReserve = t.slag_cement ? 10 : 44;
    if (masonryR && (masonryR.id === 'slag_cement_route' || masonryR.id === 'slag_roadbed') && (state.res.slag || 0) > slagReserve) {
      const slagUp = grossProduced.slag || 0;
      const curSlagNet = rates.slag || 0;
      if (curSlagNet > 0.05) {
        const absorbRatio = masonryR.id === 'slag_cement_route' ? 0.94 : 0.82;
        const extraSlagAbsorb = Math.min(curSlagNet * absorbRatio, Math.max(0.45, slagUp * absorbRatio));
        addRate('slag', -extraSlagAbsorb, isAq ? '礁泥路基矿渣固结' : '建材矿渣固结消纳');
      }
    }

    // 洗涤生态站：主动回收矿渣/焦油/余灰并恢复水文与大气
    if ((b.scrubber_basin || 0) > 0) {
      const sc = b.scrubber_basin;
      const scLabel = isAq ? '沉降净化站回收' : '洗涤站回收';
      addEco('hydro', sc * 0.45);
      addEco('atmo', sc * 0.45);
      if ((state.res.slag || 0) > 1) addRate('slag', -Math.min(sc * 0.90 + Math.max(0, rates.slag || 0) * 0.45, (state.res.slag || 0) * 0.30), scLabel);
      if ((state.res.tar || 0) > 1) addRate('tar', -Math.min(sc * 0.60 + Math.max(0, rates.tar || 0) * 0.45, (state.res.tar || 0) * 0.30), scLabel);
      if ((state.res.ash || 0) > (t.optical_glass ? 25 : 40)) addRate('ash', -Math.min(sc * 0.45, (state.res.ash || 0) * 0.18), scLabel);
    }

    // ---------- F. 知识 5 类互补联动产率（接入产业网完整度知识协同、Lv.3 地形治污、丰碑、印刷坊双源动力连续守恒！） ----------
    if (t.oral_tradition) {
      const obsEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.observatory, t).eff;
      const encyRank = (projs.proj_encyclopedia && projs.proj_encyclopedia.rank) || 0;
      const monRank = (projs.proj_civic_monument && projs.proj_civic_monument.rank) || 0;
      const archives = b.archive || 0;
      const prints = b.printing_hall || 0;

      // 印刷坊耗木严格按连续比例守恒，并同时吃水力机械轴与蒸汽机功率加成！
      const printLumberNeed = prints * 0.65;
      const printLumberAvail = Math.max(0, state.res.lumber || 0) * 0.8 + Math.max(0, rates.lumber || 0);
      const printActiveRatio = (prints <= 0 || printLumberAvail <= 0.01) ? 0 : clamp(printLumberAvail / Math.max(0.01, printLumberNeed), 0, 1);
      if (printActiveRatio > 0.01) addRate('lumber', -printLumberNeed * printActiveRatio, isAq ? '晶纹刻藏局耗藻材' : '活字印刷耗纸木');
      const printPowerMult = 1 + Math.min(0.45, waterPower * 0.035) + (steamSmeltPrintMult - 1);

      const scholarAmp = 1 + archives * 0.06 + encyRank * 0.08 + (printActiveRatio > 0.01 ? prints * Math.max(1, j.scholar || 0) * 0.045 * printPowerMult * printActiveRatio : 0);
      const webKnowSynergy = (web.knowMult || 1.0) * PRESTIGE.getWebKnowMult(state.prestige, web);
      const knowGlobalMult = globalPreMult * profile.mods.knowledgeMult * civic.mods.knowledgeMult * social.classMods.knowledgeMult * webKnowSynergy * (surveyBonuses.knowMult || 1.0) * (1 + monRank * 0.04) * morale.prodMult * (t.thermodynamic_law ? 1.16 : 1.0);

      if ((j.scholar || 0) > 0) {
        addRate('knowledge', j.scholar * 0.72 * workerEff * scholarAmp * knowGlobalMult, isAq ? '铭典学者研学' : '学者研学');
      }
      if ((b.hearth_circle || 0) > 0) addRate('knowledge', b.hearth_circle * 0.25 * knowGlobalMult, DATA.getBuildingName('hearth_circle', t, isAq, cladeId));
      if ((b.academy || 0) > 0) addRate('knowledge', b.academy * 0.85 * knowGlobalMult, isAq ? '城礁学院' : '城邦书院');
      if ((b.observatory || 0) > 0) {
        // 观象台直吃大气清晰度绿区红利 + 晴空禁烟令 obsKnowMult + 天气观测系数！
        const obsRate = b.observatory * (obsEff.astroKnow || 1.35) * ecoM.atmoObsMult * (civic.mods.obsKnowMult || 1.0) * (weather.astroMult || 1.0) * knowGlobalMult;
        addRate('knowledge', obsRate, isAq ? '深海潮汐观测塔' : '天象观象台');
        specimenRates.eng += b.observatory * (obsEff.engSpecBonus || 0.015) * ecoM.atmoObsMult;
      }
      // 实体「联合学社」持续换回异域知识与社会样本（吃大陆统筹网络 +18%！）
      let acadOutposts = 0;
      for (const pol of DATA.POLITIES) {
        const ps = state.polities && state.polities[pol.id];
        if (ps && ps.outposts && ps.outposts.academy_hall) acadOutposts++;
      }
      if (acadOutposts > 0) {
        const oDef = DATA.POLITY_OUTPOST_BY_ID.academy_hall;
        const gridOutpostMult = t.continental_grid ? 1.18 : 1.0;
        addRate('knowledge', acadOutposts * (oDef.knowBase + state.era * oDef.knowPerEra) * gridOutpostMult * knowGlobalMult, isAq ? '深海联合学社' : '驻外联合学社');
        specimenRates.soc += acadOutposts * oDef.socSpecRate * gridOutpostMult;
      }
    }

    // ---------- G. 金币 5 条差异化创收链（接入产业网完整度商贸增效 + 修复 0% 税率！） ----------
    if (t.barter_law) {
      const goldGlobalMult = globalPreMult * profile.mods.goldMult * civic.mods.goldMult * social.classMods.goldMult * (web.goldMult || 1.0) * morale.prodMult;
      const taxRate = (typeof state.taxRate === 'number' && Number.isFinite(state.taxRate)) ? state.taxRate : 15;
      const bankerAmp = 1 + (j.banker || 0) * 0.16 * workerEff;
      // 1. 税收 + 票号司账
      const taxIncome = (state.pop || 0) * (taxRate / 100) * 0.95 * bankerAmp * civic.mods.taxYieldMult * goldGlobalMult;
      if (taxIncome > 0) addRate('gold', taxIncome, isAq ? '城礁税收与宝库' : '城邦税收与票号');
      // 2. 易物栈与掌柜商贸
      if ((b.barter_post || 0) > 0) addRate('gold', b.barter_post * 0.55 * goldGlobalMult, isAq ? '浅礁易物栈' : '易物商栈');
      if ((j.merchant || 0) > 0) {
        const portTarBoost = portTarClosed ? (1 + (portR.tradeBonus || 0)) : 1.0;
        addRate('gold', j.merchant * 1.35 * workerEff * profile.mods.tradeVolumeMult * ecoM.hydroTradeMult * portTarBoost * goldGlobalMult, isAq ? '洋流枢纽港商官' : '河海货港掌柜');
      }
      // 3. 精工消费品作坊现汇
      if ((b.luxury_atelier || 0) > 0) {
        addRate('gold', b.luxury_atelier * 1.8 * goldGlobalMult, isAq ? '珠晶精工坊售汇' : '消费品作坊售汇');
      }
      // 4. 剧场广场按奇观 + 分期丰碑阶数收商旅文旅税！
      if ((b.amphitheatre || 0) > 0) {
        const monRank = (projs.proj_civic_monument && projs.proj_civic_monument.rank) || 0;
        const wRankTotal = ['wonder_stone', 'wonder_bronze', 'wonder_iron'].reduce((a, k) => a + ((projs[k] && projs[k].rank) || 0) * 4, 0);
        const tourRate = b.amphitheatre * 1.2 * (1 + wRankTotal * 0.25 + monRank * 0.18) * goldGlobalMult;
        addRate('gold', tourRate, isAq ? '共鸣广场洋旅税' : '剧场奇观文旅税');
      }
      // 5. 实体「驻外商馆」持续顺差
      let tradeOutposts = 0;
      for (const pol of DATA.POLITIES) {
        const ps = state.polities && state.polities[pol.id];
        if (ps && ps.outposts && ps.outposts.trade_hall) tradeOutposts++;
      }
      if (tradeOutposts > 0) {
        const oDef = DATA.POLITY_OUTPOST_BY_ID.trade_hall;
        const gridOutpostMult = t.continental_grid ? 1.18 : 1.0;
        addRate('gold', tradeOutposts * (oDef.goldBase + state.era * oDef.goldPerEra) * profile.mods.tradeVolumeMult * gridOutpostMult * goldGlobalMult, isAq ? '洋流商馆顺差' : '驻外商馆顺差');
        specimenRates.soc += tradeOutposts * oDef.socSpecRate * gridOutpostMult;
      }
    }

    // ---------- H. 实证样本总产率（含高完整度产业网 + 绿区生态 + Lv.2+ 地形精采 + 林渔休养法 bioSpecMult） ----------
    if (web.unlocked && web.integrity >= 70) {
      const webSpec = ((web.integrity - 65) / 35) * 0.016;
      specimenRates.geo += webSpec;
      specimenRates.eng += webSpec * 0.85;
    }
    specimenRates.bio += ecoM.bioSpecGreenBonus;
    specimenRates.eng += ecoM.engSpecGreenBonus;
    const specMult = 0.16 * civic.mods.specimenMult * social.classMods.specimenMult * (surveyBonuses.specimenMult || 1.0) * PRESTIGE.getSpecimenMult(state.prestige);
    for (const k of Object.keys(specimenRates)) {
      const domainSpecMult = (k === 'bio' && civic.mods.bioSpecMult) ? civic.mods.bioSpecMult : 1.0;
      specimenRates[k] = Math.round(specimenRates[k] * specMult * domainSpecMult * 10000) / 10000;
    }

    // ---------- I. 三域生态最终净变化率（恢复乘区 × 总回复 − 损耗乘区 × 严苛挑战 × 总损耗） ----------
    const harshEco = (state.challenges && state.challenges.harsh_ecology) ? 1.45 : 1.0;
    const ecoDelta = {
      biomass: Math.round((ecoRegen.biomass * civic.mods.ecoRegenMult * civic.mods.ecoBiomassRegenMult * profile.mods.ecoBiomassRegenMult - ecoDrain.biomass * harshEco) * 100) / 100,
      hydro: Math.round((ecoRegen.hydro * civic.mods.ecoRegenMult * civic.mods.ecoHydroRegenMult - ecoDrain.hydro * profile.mods.ecoHydroDrainMult * harshEco) * 100) / 100,
      atmo: Math.round((ecoRegen.atmo * civic.mods.ecoRegenMult * civic.mods.ecoAtmoRegenMult - ecoDrain.atmo * profile.mods.ecoAtmoDrainMult * harshEco) * 100) / 100
    };

    const maxActiveContracts = Math.min(5,
      (t.barter_law ? 1 : 0) +
      (t.river_port ? 1 : 0) +
      Math.min(1, b.harbor_wharf || 0) +
      (profile.mods.freeTradeRoutes || 0) +
      (civic.mods.extraOrders || 0)
    );

    return {
      rates,
      breakdown,
      specimenRates,
      ecoDelta,
      caps: capInfo.caps,
      craftCaps: capInfo.craftCaps,
      storagePool: {
        totalBulkVol: capInfo.totalBulkVol,
        usedVol: capInfo.usedVol,
        allocatedVol: capInfo.allocatedVol,
        dedicatedCaps: capInfo.dedicatedCaps,
        generalCaps: capInfo.generalCaps,
        allocWeights: capInfo.allocWeights
      },
      popInfo,
      civic,
      social,
      web,
      ecoM,
      morale,
      prices,
      mechPower: {
        water: Math.round(waterPower * 10) / 10,
        steam: Math.round(steamPower * 10) / 10,
        total: Math.round(totalMechPower * 10) / 10,
        boostMult: Math.round(mechBoostMult * 100) / 100,
        smeltPrintBoostPct: Math.round((steamSmeltPrintMult - 1) * 100)
      },
      armyPower: computeArmyPower(state, profile, civic),
      surveyBonuses,
      surveyCrew,
      maxCharterSlots: getMaxCharterSlots(state),
      maxActiveContracts
    };
  }

  return {
    clamp,
    getEvoKingdom,
    hasEvoFlag,
    getEvoLeafSpecies,
    getActiveEvoTier,
    hasReachedPenultimateNode,
    getEvoEffects,
    getEvoStructEff,
    isEvoBiomeUnlocked,
    getEvoBiomesStatus,
    getEvoCarryingCapacity,
    getEvoDefenseLevel,
    getEvoResilience,
    getEvoPendingCataclysm,
    getEvoCataclysmProfile,
    getEvoGroupChoice,
    isEvoNodeLocked,
    getEvoNodeLockReason,
    isEvoNodeAvailable,
    getEvoSpeciesRouteStatus,
    isEvoStructUnlocked,
    getEvoStructScale,
    getEvoStructCost,
    getEvoNodeCost,
    getEvoClickMult,
    computeEvoStats,
    getMaxCharterSlots,
    getActiveResonances,
    computeCivicMods,
    computeSocialClasses,
    getBuildingCost,
    getBuildingEffectiveEffects,
    getTechCost,
    getSurveyCrewUsage,
    getUnemployedPop,
    computeSurveyBonuses,
    getProjectStepCost,
    computePopAndJobsCap,
    isBaseResUnlocked,
    computeCaps,
    getActiveProcessRoute,
    computeIndustrialWeb,
    computeEcoMultipliers,
    getMarketPrices,
    computeMorale,
    computeArmyPower,
    computeRates
  };
});
