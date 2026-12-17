// 星火 Sim Core V3 · 无头自动玩家压测机器人（自动玩通 Era 0 → Era 1 石器 → Era 2 青铜 → Era 3 铁器机械 → T1 星火点火）
'use strict';

const SIM = require('../../js/sim/index');
const D = SIM.data;

function runSpeciesSimulation(speciesId, opts) {
  const o = opts || {};
  const maxSimSec = o.maxSimSec || 36000; // 10h safety cap
  const includeEra0 = o.includeEra0 !== undefined ? !!o.includeEra0 : true;
  const eng = SIM.createEngine({
    skipEvolution: !includeEra0,
    speciesId,
    habitat: o.habitat,
    planetSeed: o.planetSeed || 104729,
    prestige: o.prestige,
    challenges: o.challenges
  });

  const milestones = { era0Sec: 0, era1Sec: null, era2Sec: null, era3Sec: null, totalSec: null };
  let peakGlobalMult = 1.0;

  // 若开启 Era 0，用真实点击 + A1活体种群×5生态带 + B动态生态瓶 + 3资源 + 32器官 + 3场冰汽式大考玩通 Era 0
  if (includeEra0) {
    const evoPath = D.getEvolutionPathForSpecies(speciesId);
    let t0 = 0;
    while (eng.state.era === 0 && t0 < 3600) {
      const ui0 = eng.getUISnapshot();
      const ev = ui0.evolution;

      // 1. 若已抵达终点物种且不在灭绝峰期，立即觉醒
      if (ev.canAwaken) {
        eng.dispatch({ type: 'evo_awaken', habitat: o.habitat });
        if (eng.state.era !== 0) break;
      }

      // 2. 沿目标物种精确古生物谱系推进可负担节点（大氧化期间优先走完 3 阶防御链并在 O₂ ≥ 7.5% 破局有氧呼吸！）
      let advancedNode = false;
      const priorityNodes = evoPath.slice();
      if (ev.cataclysm && ev.cataclysm.id === 'great_oxidation' && !eng.state.evo.techs.aerobic_respiration) {
        const goOrder = ['antioxidant_enzymes', 'peroxisome_envelope', 'phagocytosis_vesicle', 'aerobic_respiration'];
        for (let k = goOrder.length - 1; k >= 0; k--) {
          const gid = goOrder[k];
          const gi = priorityNodes.indexOf(gid);
          if (gi > 0) {
            priorityNodes.splice(gi, 1);
            priorityNodes.unshift(gid);
          }
        }
      }
      for (const nid of priorityNodes) {
        if (eng.state.evo.techs[nid]) continue;
        if (SIM.formulas.isEvoNodeAvailable(eng.state.evo, nid)) {
          const r = eng.dispatch({ type: 'evo_node', nodeId: nid });
          if (r.ok) { advancedNode = true; break; }
        }
      }
      if (eng.state.era !== 0) break;
      if (advancedNode) {
        eng.step(1);
        t0 += 1;
        continue;
      }

      // 3. 计算目标谱系下一节点成本、种群门槛与大考锁状态
      const uiNow = eng.getUISnapshot();
      const evNow = uiNow.evolution;
      if (evNow.canAwaken) {
        eng.dispatch({ type: 'evo_awaken', habitat: o.habitat });
        if (eng.state.era !== 0) break;
      }

      let targetNode = null;
      let targetCost = null;
      for (const nid of priorityNodes) {
        if (eng.state.evo.techs[nid]) continue;
        if (SIM.formulas.isEvoNodeAvailable(eng.state.evo, nid)) {
          targetNode = D.EVO_NODE_BY_ID[nid];
          targetCost = SIM.formulas.getEvoNodeCost(eng.state, nid);
          break;
        }
      }

      // 4. 适度拟人手点（3 资源严格守恒催化 + 大考血包归零急点抢救！）
      const st = SIM.formulas.computeEvoStats(eng.state);
      const resMap = Object.fromEntries(evNow.resources.map(r => [r.id, r]));
      if (evNow.cataclysm && evNow.cataclysm.phase === 'peak' && evNow.cataclysm.reserveDepleted) {
        const tr = evNow.cataclysm.targetRes;
        if (tr === 'biomass' && (eng.state.evo.atp || 0) < st.biomassClickCost) {
          if ((eng.state.evo.gene || 0) < st.atpClickCost) eng.dispatch({ type: 'evo_click', target: 'gene' });
          eng.dispatch({ type: 'evo_click', target: 'atp' });
        } else if (tr === 'atp' && (eng.state.evo.gene || 0) < st.atpClickCost) {
          eng.dispatch({ type: 'evo_click', target: 'gene' });
        }
        eng.dispatch({ type: 'evo_click', target: tr });
      }
      if ((eng.state.evo.gene || 0) < 30 || (st.rates.gene || 0) < 1.8) {
        eng.dispatch({ type: 'evo_click', target: 'gene' });
      }
      if (evNow.clicks.atpUnlocked && targetCost && targetCost.atp && (eng.state.evo.atp || 0) < targetCost.atp && (st.rates.atp || 0) < 2.5) {
        eng.dispatch({ type: 'evo_click', target: 'atp' });
      }
      if (evNow.clicks.biomassUnlocked && (((targetCost && targetCost.biomass && (eng.state.evo.biomass || 0) < targetCost.biomass) || (eng.state.evo.biomass || 0) < 60) && (st.rates.biomass || 0) < 2.5)) {
        eng.dispatch({ type: 'evo_click', target: 'biomass' });
      }

      // 5. 智能建造当前阶 4 座地道生物学器官（破上限硬墙 + 扩 K 解锁 minPop/解除拥挤过载 + 按分阶护甲基准备战大考 + 爆发期享造价折扣）
      const needPop = (targetNode && targetNode.minPop) || 0;
      const needMoreK = (needPop > 0 && st.carryingCap < needPop * 1.12) || st.crowdingState === 'overcrowded';
      const popWaiting = needPop > 0 && st.pop < needPop;
      const catGateBlocked = !!(targetNode && targetNode.requiresCataclysm && !(eng.state.evo.completedCataclysms && eng.state.evo.completedCataclysms[targetNode.requiresCataclysm]));
      const oxyBlocked = !!(targetNode && targetNode.minOxygen && ((st.biosphere && st.biosphere.oxygen) || 0) < targetNode.minOxygen);

      let capBottleneckRes = null;
      if (targetCost) {
        for (const [rk, rv] of Object.entries(targetCost)) {
          if ((st.caps[rk] || 0) < rv) {
            capBottleneckRes = rk;
            break;
          }
        }
      }
      let slowestRes = null;
      let slowestEta = 0;
      if (targetCost) {
        for (const [rk, rv] of Object.entries(targetCost)) {
          const have = eng.state.evo[rk] || 0;
          if (have >= rv) continue;
          const rate = Math.max(0.05, st.rates[rk] || 0);
          const eta = (rv - have) / rate;
          if (eta > slowestEta) { slowestEta = eta; slowestRes = rk; }
        }
      }

      const inWarning = !!(evNow.cataclysm && evNow.cataclysm.phase === 'warning');
      const inPeak = !!(evNow.cataclysm && evNow.cataclysm.phase === 'peak');
      const inBoom = !!(evNow.cataclysm && evNow.cataclysm.phase === 'boom');
      const armorDeficit = st.defenseLv < st.armorBenchmark;

      let bestStruct = null;
      let bestScore = -1;
      for (const sItem of evNow.activeStructs) {
        if (!sItem.affordable) continue;
        const def = D.EVO_STRUCT_BY_ID[sItem.id];
        if (!def) continue;
        if (o.skipEvoArmor && def.eraTier >= 2 && def.defenseLv) continue;
        const eff = SIM.formulas.getEvoStructEff(def, eng.state.evo);

        // 峰期非免疫时，留足目标被抽资源做血包（除非严重缺护甲）
        if (inPeak && !evNow.cataclysm.immune && evNow.cataclysm.targetRes) {
          const tr = evNow.cataclysm.targetRes;
          const costTr = (sItem.cost && sItem.cost[tr]) || 0;
          if (costTr > 0 && !(def.defenseLv && armorDeficit)) {
            if ((eng.state.evo[tr] || 0) - costTr < (st.caps[tr] || 60) * 0.45) continue;
          }
        }

        // 若目标节点仅差 O₂ 突破线（如等待 O₂ ≥ 7.5% 秒点有氧呼吸），且上限/护甲已达标，则保住该节点资源储备！
        if (oxyBlocked && targetCost && !capBottleneckRes && !armorDeficit && !needMoreK) {
          let wouldDipBelowTarget = false;
          for (const [rk, rv] of Object.entries(targetCost)) {
            const spend = (sItem.cost && sItem.cost[rk]) || 0;
            if (spend > 0 && (eng.state.evo[rk] || 0) - spend < rv) {
              wouldDipBelowTarget = true;
              break;
            }
          }
          if (wouldDipBelowTarget) continue;
        }

        // 若不卡上限/K/人口/大考锁且不处预警缺护甲，且目标 12s 内自然攒满，则留资源冲节点
        if (!capBottleneckRes && !needMoreK && !popWaiting && !catGateBlocked && !oxyBlocked && !(inWarning && armorDeficit) && slowestEta > 0 && slowestEta <= 12) continue;

        let score = 0;
        if (needMoreK && def.carryPct) {
          score += 135 + def.carryPct * 180;
        }
        if (capBottleneckRes) {
          if (eff.caps && eff.caps[capBottleneckRes]) score += 120 + eff.caps[capBottleneckRes] * 0.08;
          if (def.capAllPct) score += 105 + def.capAllPct * 340;
          if (def.carryPct) score += 75; // 扩 K 养 N 也能通过 popCapMult 同步拉高 3 资源储量上限！
          if (evNow.clicks.biomassUnlocked && (st.rates.biomass || 0) < 1.0 && eff.rates && eff.rates.biomass) score += 85;
        } else {
          if (sItem.count < 2) score += 42;
          else if (sItem.count < 4) score += 24;
          else if (sItem.count < 6) score += 11;
          else score += 2;

          if (inWarning && def.defenseLv && armorDeficit) score += 110;
          else if (armorDeficit && def.defenseLv && sItem.count < 4) score += 52;
          if (inBoom && sItem.count < 7) score += 20;
          if (slowestRes && eff.rates && eff.rates[slowestRes]) score += 48 + Math.min(60, eff.rates[slowestRes] * 6);
          if (slowestRes && eff.caps && eff.caps[slowestRes] && (resMap[slowestRes] && resMap[slowestRes].amount > resMap[slowestRes].cap * 0.85)) {
            score += 32;
          }
          if (def.carryPct && (sItem.count < 5 || st.occupancyPct > 84)) score += 36;
          if (def.globalPct && sItem.count < 5) score += 24;
          if (sItem.count >= 8) score -= 35;
        }
        if (score > bestScore) { bestScore = score; bestStruct = sItem; }
      }
      if (bestStruct && bestScore > 0) {
        eng.dispatch({ type: 'evo_buy', structId: bestStruct.id });
      }

      eng.step(1);
      t0 += 1;
    }
    milestones.era0Sec = Math.round(eng.state.simTime);
  }

  // Era 1–3 主循环（每 2s 决策一次，极速且拟人）
  const stepDt = 2;
  let elapsed = 0;
  let prevEra = eng.state.era;

  while (eng.state.era >= 1 && elapsed < maxSimSec && !eng.state.techs.spark_ignition) {
    const s = eng.state;
    const comp = eng.getComputed();
    const prof = eng.getProfile();
    const gMult = SIM.prestige.getGlobalMult(s.prestige, s.challenges) * comp.morale.prodMult * (comp.web.synergyMult || 1);
    if (gMult > peakGlobalMult) peakGlobalMult = gMult;

    // 1. 早期轻度手采（前 90 秒）
    if (elapsed < 90) {
      if ((s.res.lumber || 0) < 25) eng.dispatch({ type: 'gather', resId: 'lumber' });
      if ((s.res.stone || 0) < 20) eng.dispatch({ type: 'gather', resId: 'stone' });
      if ((s.res.food || 0) < 20) eng.dispatch({ type: 'gather', resId: 'food' });
    }

    // 2. 处理阶级请愿事件
    if (s.activeEvent) {
      const ok = eng.dispatch({ type: 'resolve_event', optionId: 'relief' }).ok;
      if (!ok) eng.dispatch({ type: 'resolve_event', optionId: 'enforce' });
    }

    // 3. 支柱 ① 地形探索与勘探：近郊 0 人直探 + 远郊派真实探险队 + Lv.0->1/2/3 开发与直升两级 + 真实人口开采小队轮换！
    const ui = eng.getUISnapshot();
    let reserveForFarExp = 0;
    if (ui.survey.unlocked) {
      // 3a. 近郊免人直探：有未探明的近郊地形立即开始
      if (!ui.survey.nearTask && ui.survey.nearUndiscovered.length > 0) {
        const nearPriority = ['clay_shoal', 'fertile_river_valley', 'flint_outcrop'];
        const pickNear = ui.survey.nearUndiscovered.slice().sort((a, b) => {
          const ia = nearPriority.indexOf(a.id);
          const ib = nearPriority.indexOf(b.id);
          return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
        })[0];
        if (pickNear) eng.dispatch({ type: 'survey_explore', nodeId: pickNear.id });
      }

      // 3b. 远郊派真实闲置人口探险：优先探明解锁主城建筑的远郊矿脉/遗迹层
      if (!ui.survey.farTask && ui.survey.farUndiscovered.length > 0) {
        const farPriority = ['copper_vein', 'tin_placer', 'fossil_bed', 'magnetite_seam', 'coal_basin', 'quartz_ridge'];
        const pickFar = ui.survey.farUndiscovered.slice().sort((a, b) => {
          const ia = farPriority.indexOf(a.id);
          const ib = farPriority.indexOf(b.id);
          return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
        })[0];
        if (pickFar) {
          if (SIM.formulas.getUnemployedPop(s) >= pickFar.exploreCrew) {
            eng.dispatch({ type: 'survey_explore', nodeId: pickFar.id });
          } else if (s.pop >= pickFar.exploreCrew + 4) {
            // 通知下方 rebalanceJobs 腾出探险队编制，下个 tick 立即出发！
            reserveForFarExp = pickFar.exploreCrew;
          }
        }
      }

      // 3c. 开发与升级（优先尝试直升两级跳过 Lv.1 高污，否则稳步升 0->1->2->3）
      const desiredNodes = s.era === 1
        ? ['clay_shoal', 'copper_vein', 'flint_outcrop', 'fertile_river_valley', 'alluvial_grove']
        : (s.era === 2
          ? ['tin_placer', 'copper_vein', 'fossil_bed', 'fertile_river_valley', 'clay_shoal', 'flint_outcrop', 'alluvial_grove']
          : ['magnetite_seam', 'coal_basin', 'quartz_ridge', 'tin_placer', 'copper_vein', 'fossil_bed', 'fertile_river_valley', 'flint_outcrop']);
      for (const want of desiredNodes) {
        const nodeUi = ui.survey.nodes.find(x => x.id === want);
        if (!nodeUi) continue;
        if (nodeUi.jumpAffordable) {
          eng.dispatch({ type: 'upgrade_node', nodeId: want, targetLevel: nodeUi.jumpLevel });
        } else if (nodeUi.upgradeAffordable) {
          eng.dispatch({ type: 'upgrade_node', nodeId: want, targetLevel: nodeUi.nextLevel });
        }
      }

      // 3d. 真实公民开采小队动态轮换（Era 1 pop>=5 即可派驻 1 支 2 人开采小队，Era 2+ 保底主城专家并按人口自然扩展至全兼顾！）
      const coreJobsReserve = s.era === 1
        ? 3
        : (5 + (s.techs.bronze_smelting ? 1 : 0) + (prof.cladeRuleId === 'carnivore_hunt' && s.techs.garrison_drill ? 1 : 0));
      const rawMiningBudget = s.pop < 5 ? 0 : (s.pop < 8 ? 2 : (s.pop < 12 ? 4 : (s.pop < 18 ? 6 : Math.min(28, Math.floor(s.pop * 0.28)))));
      const miningBudget = Math.max(0, Math.min(rawMiningBudget, s.pop - coreJobsReserve));
      const targetActive = [];
      let usedCrew = 0;
      for (const nid of desiredNodes) {
        const nd = D.SURVEY_NODE_BY_ID[nid];
        if (!nd || !s.discoveredNodes.includes(nid)) continue;
        if ((s.nodeLevels[nid] || 0) < 1) continue;
        const need = nd.crewReq || 2;
        if (usedCrew + need <= miningBudget) {
          targetActive.push(nid);
          usedCrew += need;
        }
      }
      // 若有远郊探险急需闲置人口且当前闲置不足，先临时撤出 1 支开采小队让路！
      if (reserveForFarExp > 0 && SIM.formulas.getUnemployedPop(s) < reserveForFarExp && s.activeNodes.length > 0) {
        eng.dispatch({ type: 'toggle_node', nodeId: s.activeNodes[s.activeNodes.length - 1] });
      }
      // 先撤出不在目标名单的开采小队（释放闲置人口）
      for (const cur of s.activeNodes.slice()) {
        if (!targetActive.includes(cur)) eng.dispatch({ type: 'toggle_node', nodeId: cur });
      }
      // 若空闲人口足够则派驻目标小队（若因主城岗位占满暂时不够，下方 rebalanceJobs 会预留编制）
      if (reserveForFarExp === 0) {
        for (const want of targetActive) {
          if (!s.activeNodes.includes(want)) eng.dispatch({ type: 'toggle_node', nodeId: want });
        }
        const needMoreCrewForActive = targetActive.reduce((acc, nid) => {
          if (s.activeNodes.includes(nid)) return acc;
          return acc + ((D.SURVEY_NODE_BY_ID[nid] && D.SURVEY_NODE_BY_ID[nid].crewReq) || 2);
        }, 0);
        if (needMoreCrewForActive > 0 && s.pop >= 5) {
          reserveForFarExp = Math.min(needMoreCrewForActive, Math.max(2, Math.floor(s.pop * 0.30)));
        }
      }
    }

    // 4. 支柱 ③ 自动配成高完整度闭环产业网（含 Era 2 早期矿渣路基消纳闭环）
    if (ui.ecology.unlocked) {
      const setProc = (sl, rt) => { if (s.processRoutes[sl] !== rt) eng.dispatch({ type: 'set_process_route', slotId: sl, routeId: rt }); };
      if (s.techs.slag_cement) setProc('masonry_proc', 'slag_cement_route');
      else if (s.techs.bronze_smelting && (s.res.slag || 0) >= 12) setProc('masonry_proc', 'slag_roadbed');
      else if (s.techs.pottery_kiln) setProc('masonry_proc', 'kiln_brick');

      if (s.techs.irrigation_canal) setProc('agri_proc', 'intensive_terrace');
      else if (s.techs.pottery_kiln) setProc('agri_proc', 'ash_rotation');

      if (s.techs.coking_process && (s.res.coal || 0) > 40) setProc('charcoal_proc', 'coking_route');
      else if (s.techs.retort_kiln) setProc('charcoal_proc', 'retort_charcoal');

      if (s.techs.steel_crucible) {
        setProc('smelt_proc', s.eco.atmo < 55 ? 'hydro_reduction' : 'overdrive_blast');
      }
      if (s.techs.optical_glass) setProc('port_glass_proc', 'optical_closed_loop');
      else if (s.techs.retort_kiln) setProc('port_glass_proc', 'tar_waterproof');
    }

    // 5. 支柱 ⑤ 体制与法典共振配置（支持外部指定测试政体，默认随物种自适应或理性共和）
    if (ui.governance.unlocked) {
      const wantRegime = o.regimeId || 'rational_republic';
      if (s.regime !== wantRegime) {
        const regObj = (ui.governance.regimes || []).find(r => r.id === wantRegime);
        if (regObj && !regObj.active) eng.dispatch({ type: 'set_regime', regimeId: wantRegime });
      }
      const wantCharters = ['open_debate', 'field_empiricism', 'guild_apprentices', 'slag_recycling_act', 'standard_weights'];
      for (const cid of wantCharters) {
        if (s.equippedCharters.length >= ui.governance.maxCharterSlots) break;
        const ch = ui.governance.charters.find(x => x.id === cid);
        if (ch && !ch.equipped) eng.dispatch({ type: 'equip_charter', charterId: cid });
      }
      if (ui.governance.taxUnlocked) {
        const targetTax = (s.res.gold || 0) < (comp.caps.gold || 500) * 0.45 ? 18 : 12;
        if (s.taxRate !== targetTax) eng.dispatch({ type: 'set_tax', rate: targetTax });
      }
    }

    // 6. 支柱 ④ 商帮订单接单/交单 + 实体驻外建设（商馆/联合学社） + 整合
    if (ui.trade.unlocked) {
      for (const ord of ui.trade.activeContracts) {
        if (ord.canDeliver) eng.dispatch({ type: 'deliver_contract', contractId: ord.id });
      }
      if (ui.trade.activeContracts.length < ui.trade.maxActiveContracts && ui.trade.availableContracts.length > 0) {
        const best = ui.trade.availableContracts.find(c => !D.CRAFT_RES_BY_ID[c.reqRes] || (s.res[c.reqRes] || 0) >= c.reqAmt * 0.5) || ui.trade.availableContracts[0];
        if (best) eng.dispatch({ type: 'accept_contract', contractId: best.id });
      }
      for (const rid of ['lumber', 'stone', 'food']) {
        const cap = comp.caps[rid] || 0;
        if (cap > 0 && (s.res[rid] || 0) > cap * 0.92 && (s.res.gold || 0) < (comp.caps.gold || 500) * 0.85) {
          eng.dispatch({ type: 'market_trade', side: 'sell', resId: rid, amount: 40 });
        }
      }
      if (ui.trade.corridorsUnlocked) {
        for (const p of ui.trade.polities) {
          if (p.canUnify) eng.dispatch({ type: 'unify_polity', polityId: p.id, mode: 'influence' });
          else if (p.canBuyout) eng.dispatch({ type: 'unify_polity', polityId: p.id, mode: 'buyout' });
          for (const op of p.outposts) {
            if (!op.built && op.affordable) {
              eng.dispatch({ type: 'build_outpost', polityId: p.id, outpostId: op.id });
            }
          }
          if (p.canRaid && p.estWinChance >= 65) {
            eng.dispatch({ type: 'launch_raid', polityId: p.id });
          }
        }
      }
    }

    // 7. 实证样本智能使用：有卡知识上限或已满 40 枚馆藏时优先破壁，否则入馆扩上限
    const archiveFull = ui.specimens.length > 0 && ui.specimens[0].archiveCapReached;
    for (const tk of ui.techsAvailable) {
      if (tk.canBreakthrough && tk.cost.knowledge && (archiveFull || tk.cost.knowledge > comp.caps.knowledge * 0.82)) {
        eng.dispatch({ type: 'specimen_breakthrough', techId: tk.id });
      }
    }
    for (const sp of ui.specimens) {
      if (sp.canArchive && sp.amount >= 2) {
        eng.dispatch({ type: 'specimen_archive', domain: sp.id });
      }
    }

    // 8. 优先研发所有负担得起的科技
    for (const tk of ui.techsAvailable) {
      if (tk.affordable) {
        eng.dispatch({ type: 'research', techId: tk.id });
      }
    }

    // 9. 智能手搓关键精制品（尊重软库容上限与 no_manual_craft 挑战）
    if (!(s.challenges && s.challenges.no_manual_craft)) {
      const craftTargets = [
        ['tools', (s.buildings.hearth_circle || 0) === 0 ? 2 : 12], ['fabric', 10], ['pottery_brick', 30], ['bronze', 24],
        ['resin_goods', 14], ['iron', 28], ['steel', 36], ['glass', 24]
      ];
      for (const [cid, want] of craftTargets) {
        if (D.CRAFT_RES_BY_ID[cid].unlockTech && !s.techs[D.CRAFT_RES_BY_ID[cid].unlockTech]) continue;
        if (cid === 'tools' && (s.buildings.hearth_circle || 0) === 0 && (s.res.stone || 0) < 38) continue;
        const cCap = (comp.craftCaps && comp.craftCaps[cid]) || 999;
        if ((s.res[cid] || 0) < Math.min(want, cCap - 1)) {
          eng.dispatch({ type: 'craft', craftId: cid, amount: 3 });
        }
      }
    }

    // 10. 支柱 ② 通用仓库滑条动态调配（若科技需求超过固定专属上限且库存未达标，则稳定维持高权重，避免来回清零截断！）
    const capBlockedRes = new Set();
    for (const tk of ui.techsAvailable) {
      for (const [r, v] of Object.entries(tk.cost || {})) {
        if (D.BASE_RES_BY_ID[r] && D.BASE_RES_BY_ID[r].storageType === 'bulk' && v > (comp.storagePool.dedicatedCaps[r] || 0) && (s.res[r] || 0) < v) {
          capBlockedRes.add(r);
        }
      }
    }
    const needCapBoost = ui.techsAvailable.some(tk =>
      Object.entries(tk.cost || {}).some(([r, v]) => D.BASE_RES_BY_ID[r] && D.BASE_RES_BY_ID[r].storageType === 'bulk' && v > (comp.caps[r] || 0))
    );
    if (ui.storagePool.unlocked) {
      for (const r of ui.resources) {
        if (r.storageType !== 'bulk') continue;
        const wantW = capBlockedRes.has(r.id) ? 9 : (r.isWaste ? 0 : (r.id === 'food' && (s.buildings.cellar || 0) >= 2 ? 1 : 2));
        if (r.allocWeight !== wantW) {
          eng.dispatch({ type: 'set_warehouse_alloc', resId: r.id, weight: wantW });
        }
      }
    }

    // 11. 智能建造策略（高蠕变停建，优先接力新建筑 + 补齐知识上限 & 仓容 & 金库 & 人口）
    const nextKnowGoal = ui.techsAvailable.reduce((m, tk) => (tk.cost.knowledge ? Math.min(m, tk.cost.knowledge) : m), Infinity);
    const needKnowCap = isFinite(nextKnowGoal) && nextKnowGoal > (comp.caps.knowledge || 0) * 0.96;
    const needGoldCap = ui.techsAvailable.some(tk => tk.cost.gold && tk.cost.gold > (comp.caps.gold || 0) * 0.95);
    const needPop = s.pop >= comp.popInfo.popCap;

    const buildPriorities = [];
    // 11a. 必须先建的核心功能首座（含蒸汽机与除尘池）
    for (const must1 of ['workshop', 'kiln', 'hearth_circle', 'archive', 'barter_post', 'metal_mine', 'bronze_smelter', 'treasury_bank', 'harbor_wharf', 'academy', 'luxury_atelier', 'amphitheatre', 'observatory', 'blast_furnace', 'coal_mine', 'glass_works', 'printing_hall', 'scrubber_basin', 'watermill', 'forest_nursery', 'irrigation', 'sawmill', 'stone_works']) {
      if ((s.buildings[must1] || 0) === 0) buildPriorities.push(must1);
    }
    if (s.techs.steam_power && (comp.rates.coal || 0) > 1.0 && (s.buildings.steam_engine || 0) < 2) {
      buildPriorities.push('steam_engine');
    }
    // 11b. 缺知识上限 → 5 类互补知识建筑 + 皇家大典分期工程！
    if (needKnowCap) {
      buildPriorities.push('printing_hall', 'observatory', 'academy', 'archive', 'hearth_circle');
      if (s.techs.imperial_encyclopedia) eng.dispatch({ type: 'invest_project', projectId: 'proj_encyclopedia', pct: 25 });
    }
    // 11c. 缺金币上限 → 5 条金税建筑 + 运河关税
    if (needGoldCap) {
      buildPriorities.push('treasury_bank', 'tenement', 'townhouse', 'harbor_wharf', 'amphitheatre', 'barter_post');
      if (s.techs.canal_toll_project) eng.dispatch({ type: 'invest_project', projectId: 'proj_canal_toll', pct: 25 });
    }
    // 11d. 缺仓容（粮仓仅扩粮食，通用仓库扩全物资池！）
    if (needCapBoost || comp.storagePool.usedVol > comp.storagePool.totalBulkVol * 0.80) {
      buildPriorities.push('iron_warehouse', 'timber_storehouse', 'amphora_depot');
    }
    if ((s.res.food || 0) > (comp.caps.food || 160) * 0.88 && (s.buildings.cellar || 0) < 3) {
      buildPriorities.push('cellar');
    }
    // 11e. 缺人口 → 按新接力住宅优先
    if (needPop) {
      buildPriorities.push('tenement', 'townhouse', 'longhouse', 'hut');
    }
    // 11f. 常规产能扩建（尊重高蠕变，粗放老建筑有合理软顶）
    const softCaps = {
      hut: 5, longhouse: 5, townhouse: 6, tenement: 6,
      cellar: 4, amphora_depot: 5, timber_storehouse: 6, iron_warehouse: 6,
      lumber_camp: 4, quarry_pit: 4, hearth_circle: 4, barter_post: 3,
      farm: prof.cladeRuleId === 'carnivore_hunt' ? 1 : (prof.cladeRuleId === 'fungi_compost' ? 3 : 6),
      hunting_camp: prof.cladeRuleId === 'carnivore_hunt' ? 5 : 3,
      pasture: 3, irrigation: 3, forest_nursery: 3, watermill: 4,
      sawmill: 5, stone_works: 5, metal_mine: 6, coal_mine: 5,
      workshop: 5, kiln: 4, bronze_smelter: 5, luxury_atelier: 3,
      blast_furnace: 5, glass_works: 4, steam_engine: 2, scrubber_basin: 3,
      archive: 10, academy: 6, observatory: 5, printing_hall: 5,
      treasury_bank: 6, harbor_wharf: 4, amphitheatre: 4, garrison: 3
    };
    buildPriorities.push(
      'hearth_circle', 'academy', 'observatory', 'printing_hall', 'archive',
      'farm', 'hunting_camp', 'pasture', 'sawmill', 'stone_works', 'metal_mine', 'coal_mine',
      'workshop', 'kiln', 'bronze_smelter', 'blast_furnace', 'glass_works', 'steam_engine', 'watermill',
      'treasury_bank', 'harbor_wharf', 'amphitheatre', 'luxury_atelier', 'scrubber_basin',
      'forest_nursery', 'irrigation', 'lumber_camp', 'quarry_pit', 'cellar',
      'amphora_depot', 'timber_storehouse', 'iron_warehouse',
      'hut', 'longhouse', 'townhouse', 'tenement', 'garrison'
    );

    let builtThisTick = 0;
    const seenB = new Set();
    for (const bid of buildPriorities) {
      if (builtThisTick >= 2 || seenB.has(bid)) continue;
      seenB.add(bid);
      const bObj = ui.buildings.find(x => x.id === bid);
      if (!bObj || !bObj.affordable) continue;
      const capLim = (needKnowCap && ['archive', 'academy', 'observatory', 'printing_hall'].includes(bid))
        ? (softCaps[bid] || 6) + 4
        : (softCaps[bid] || 5);
      if (bObj.count >= capLim) continue;
      if (eng.dispatch({ type: 'build', buildingId: bid }).ok) builtThisTick++;
    }

    // 11g. 分期奇观推进（顺手消耗溢流资源）
    for (const pid of ['wonder_stone', 'wonder_bronze', 'wonder_iron', 'proj_encyclopedia', 'proj_canal_toll', 'proj_civic_monument']) {
      const pr = ui.projects.find(p => p.id === pid);
      if (!pr || pr.maxed) continue;
      if (pr.kind === 'infra' && pr.rank >= 5) continue;
      if (pr.affordable25) eng.dispatch({ type: 'invest_project', projectId: pid, pct: 25 });
      else if (pr.affordable10) eng.dispatch({ type: 'invest_project', projectId: pid, pct: 10 });
    }

    // 12. 拟人智能人口分配（严守真实勘采小队占用 + 确保 0 饥荒 + 覆盖冶金/科研/商贸/采矿）
    rebalanceJobs(eng, reserveForFarExp);

    eng.step(stepDt);
    elapsed += stepDt;

    if (eng.state.era !== prevEra) {
      if (eng.state.era === 2 && milestones.era1Sec === null) milestones.era1Sec = Math.round(elapsed);
      if (eng.state.era === 3 && milestones.era2Sec === null) milestones.era2Sec = Math.round(elapsed - (milestones.era1Sec || 0));
      prevEra = eng.state.era;
    }
  }

  const finished = !!eng.state.techs.spark_ignition;
  if (finished) {
    milestones.era3Sec = Math.round(elapsed - (milestones.era1Sec || 0) - (milestones.era2Sec || 0));
    milestones.totalSec = Math.round(eng.state.simTime);
  }

  const finalComp = eng.getComputed();
  return {
    speciesId,
    speciesName: eng.state.origin.speciesName,
    isAquatic: eng.getProfile().isAquatic,
    clade: eng.getProfile().cladeRuleId,
    affix: eng.state.origin.planetAffixName,
    finished,
    eraReached: eng.state.era,
    milestones,
    starvationSec: Math.round(eng.state.stats.starvationSec),
    peakPop: eng.state.stats.peakPop,
    peakGlobalMult: Math.round(peakGlobalMult * 100) / 100,
    webIntegrity: finalComp ? finalComp.web.integrity : 0,
    eco: Object.assign({}, eng.state.eco),
    archives: eng.state.buildings.archive || 0,
    academies: eng.state.buildings.academy || 0,
    observatories: eng.state.buildings.observatory || 0,
    printHalls: eng.state.buildings.printing_hall || 0,
    steamEngines: eng.state.buildings.steam_engine || 0,
    contractsDone: eng.state.stats.contractsCompleted,
    specimensUsed: eng.state.stats.specimensUsed,
    resetEmbers: SIM.prestige.estimateResetReward(eng.state, 'T1_CRITICAL').embers,
    state: eng.state
  };
}

function rebalanceJobs(eng, reserveForSurvey) {
  const s = eng.state;
  const comp = eng.getComputed();
  const caps = comp.popInfo.jobCaps;
  const pop = s.pop;
  if (pop <= 0) return;

  const surveyUsed = SIM.formulas.getSurveyCrewUsage(s).totalSurveyCrew;
  const extraReserve = Math.max(0, Math.min(Math.max(0, pop - surveyUsed - 2), Math.floor(reserveForSurvey || 0)));
  const availPop = Math.max(0, pop - surveyUsed - extraReserve);

  for (const j of D.JOBS) s.jobs[j.id] = 0;
  let rem = availPop;
  const put = (id, wantAdd) => {
    const jdef = D.JOB_BY_ID[id];
    if (!jdef || (jdef.unlockTech && !s.techs[jdef.unlockTech])) return 0;
    const cur = s.jobs[id] || 0;
    const room = Math.max(0, (caps[id] || 0) - cur);
    const n = Math.min(rem, room, Math.max(0, Math.floor(wantAdd)));
    s.jobs[id] = cur + n;
    rem -= n;
    return n;
  };

  // 1. 粮食底座（肉食靠围猎营+卫士巡猎，真菌靠枯木分解员+碎石降解员堆肥产粮！）
  const isFungi = eng.getProfile().cladeRuleId === 'fungi_compost';
  const isCarn = eng.getProfile().cladeRuleId === 'carnivore_hunt';
  if (isFungi) {
    put('lumberjack', Math.max(1, Math.ceil(pop * 0.16)));
    if (s.techs.stone_tools) put('quarry', Math.max(1, Math.ceil(pop * 0.08)));
  } else {
    const foodNeed = isCarn ? Math.max(1, Math.ceil(pop * 0.18)) : Math.max(1, Math.ceil(pop * 0.26));
    put('farmer', foodNeed);
  }
  if (isCarn && s.techs.garrison_drill) put('soldier', Math.min(2, Math.max(1, Math.floor(availPop * 0.12))));

  // 1b. 低人口期先保底 1 采石 + 1 林木，绝不卡死首座窝棚/学社原材
  if (!isFungi) {
    if (s.techs.stone_tools && (s.res.stone || 0) < 40) {
      put('quarry', 1);
      put('lumberjack', 1);
    } else {
      put('lumberjack', 1);
      if (s.techs.stone_tools) put('quarry', 1);
    }
  }

  // 2. 核心专业岗：先保底冶金炉工与学者；禁手搓挑战下有工坊必须先保底 1 技师！
  if (s.challenges && s.challenges.no_manual_craft && (s.buildings.workshop || 0) > 0) {
    put('artisan', Math.min(caps.artisan || 0, 1));
  }
  put('smelter', Math.min(caps.smelter || 0, 1));
  put('scholar', Math.min(caps.scholar || 0, 1));
  if ((s.buildings.hearth_circle || 0) > 0 || (s.res.lumber || 0) >= 60) {
    put('artisan', Math.min(caps.artisan || 0, 1));
  }
  put('scholar', Math.min(caps.scholar || 0, Math.max(0, Math.floor(availPop * 0.20) - 1)));
  put('smelter', Math.min(caps.smelter || 0, Math.max(0, Math.floor(availPop * 0.14) - 1)));
  if ((s.buildings.hearth_circle || 0) > 0) {
    put('artisan', Math.min(caps.artisan || 0, Math.max(0, Math.floor(availPop * 0.14) - 1)));
  }
  put('banker', Math.min(caps.banker || 0, Math.max(1, Math.floor(availPop * 0.08))));
  put('merchant', Math.min(caps.merchant || 0, Math.max(1, Math.floor(availPop * 0.08))));

  // 3. 采矿与煤矿
  put('miner', Math.min(caps.miner || 0, Math.max(1, Math.floor(availPop * 0.12))));
  put('coal_miner', Math.min(caps.coal_miner || 0, Math.max(1, Math.floor(availPop * 0.10))));

  // 4. 剩余人口按短缺分配给伐木与采石
  const lumShare = Math.ceil(rem * 0.55);
  put('lumberjack', lumShare);
  put('quarry', rem);
  if (rem > 0) put('farmer', rem);
  eng._refreshDerived();

  // 5. 动态防饥荒护栏：若粮食库存告急(<60)或净产大幅为负，临时从非核心岗位调人补农夫（真菌优先补枯木分解员！）
  let guard = 0;
  const needFoodRescue = () => ((eng.getComputed().rates.food || 0) < 0.2) && ((s.res.food || 0) < 60 || (eng.getComputed().rates.food || 0) < -0.6);
  while (needFoodRescue() && guard < 12) {
    guard++;
    const donors = ((s.res.stone || 0) < 40 && (s.res.food || 0) > 25)
      ? ['artisan', 'merchant', 'banker', 'miner', 'lumberjack', 'quarry']
      : ['artisan', 'merchant', 'banker', 'miner', 'quarry', 'lumberjack'];
    const targetFoodJob = (isFungi && (s.jobs.lumberjack || 0) < (caps.lumberjack || 0)) ? 'lumberjack' : 'farmer';
    let moved = false;
    for (const d of donors) {
      if (d === targetFoodJob) continue;
      if ((s.jobs[d] || 0) > 0 && (s.jobs[targetFoodJob] || 0) < (caps[targetFoodJob] || 0)) {
        s.jobs[d]--;
        s.jobs[targetFoodJob]++;
        moved = true;
        break;
      }
    }
    if (!moved) break;
    eng._refreshDerived();
  }
}

module.exports = { runSpeciesSimulation };
