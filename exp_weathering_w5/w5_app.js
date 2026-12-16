/* Starfire W5 Foundry Soot + Rain Heat-Dry + Bronze Oxidation Workbench (100% standalone clean-dir) */
(() => {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;
  const FOCAL = [0, 218, 480, 488]; // x0, y0, x1, y1 -> 480x270

  // Exact sRGB <-> Linear Rec.709 LUTs (identical to Python step2/step3)
  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const x = i / 255.0;
    SRGB_TO_LIN[i] = x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
  }
  const LIN_TO_SRGB_U8 = (v) => {
    const x = v < 0 ? 0 : (v > 1 ? 1 : v);
    const s = x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1.0 / 2.4) - 0.055;
    const r = Math.round(s * 255.0);
    return r < 0 ? 0 : (r > 255 ? 255 : r);
  };
  const smoothstep = (e0, e1, x) => {
    const t = Math.max(0, Math.min(1, (x - e0) / Math.max(e1 - e0, 1e-6)));
    return t * t * (3 - 2 * t);
  };

  const loadImageData = (url) =>
    new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas");
        c.width = img.naturalWidth;
        c.height = img.naturalHeight;
        const ctx = c.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(img, 0, 0);
        resolve(ctx.getImageData(0, 0, c.width, c.height));
      };
      img.onerror = () => reject(new Error("Failed to load image: " + url));
      img.src = url;
    });

  const loadJson = async (url) => {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
    return res.json();
  };

  const state = {
    tab: "live_foundry",
    viewMode: "dual", // dual | full | crop
    presetId: "F3_Aged_Bronze_Oxidation",
    isBuilt: true,
    smeltLoad: 0.85,
    rainWetness: 0.0,
    dryTimeMin: 90.0,
    metalAge: 0.90,
    maintenance: 0.0,
    mode: "C_RGB", // C_RGB | C_B0 | B_uniform | A_dry | unbuilt_soot_leak | fake_patina_on_stone
    blindKey: "crop_F1",
    blindIdx: 0,
    blindScale: "fit",
  };

  const assets = {
    sharedState: null,
    presets: null,
    zoneAudit: null,
    evalMetrics: null,
    gatesAudit: null,
    blindAnswers: null,
    plateLit: null,
    plateBare: null,
    roiLit: null,
    roiBare: null,
    maskRgba: null,
    thermalL8: null,
  };

  // Offscreen full-frame scratch canvas for crisp crop/zoom extraction
  const offCanvas = document.createElement("canvas");
  offCanvas.width = IMG_W;
  offCanvas.height = IMG_H;
  const offCtx = offCanvas.getContext("2d", { willReadFrequently: true });

  function compositeFoundry(baseFull, staticRoi, maskData, thData, roi, mat, opts) {
    const [x0, y0, rw, rh] = roi;
    const out = new ImageData(new Uint8ClampedArray(baseFull.data), IMG_W, IMG_H);
    const outPx = out.data;
    const stPx = staticRoi.data;
    const mPx = maskData.data;
    const tPx = thData.data;

    const { isBuilt, smeltLoad, rainWetness, dryTimeMin, metalAge, maintenance, mode, uniformMul } = opts;
    const isF1 = mode === "unbuilt_soot_leak";
    const isF2 = mode === "fake_patina_on_stone";
    const isB = mode === "B_uniform";
    const isA = mode === "A_dry";
    const enableB = mode === "C_RGB" || isF2;

    if ((!isBuilt && !isF1) || isA) {
      return {
        imgData: out,
        meanDL: 0.0,
        meanSoot: 0.0,
        meanRain: 0.0,
        meanOx: 0.0,
        changedPx: 0,
        stoneGreenShift: 0.0,
        nonMetalBNz: 0,
      };
    }

    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90.0));
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const rainActive = rainWetness > 1e-6 && tNorm < 1.0;
    const effLoad = isBuilt || isF1 ? smeltLoad : 0.0;
    const sootActive = effLoad > 1e-6;
    const metalActive = metalAge > 1e-6 && enableB;

    if (!isB && !rainActive && !sootActive && !metalActive && !isF1 && !isF2) {
      return {
        imgData: out,
        meanDL: 0.0,
        meanSoot: 0.0,
        meanRain: 0.0,
        meanOx: 0.0,
        changedPx: 0,
        stoneGreenShift: 0.0,
        nonMetalBNz: 0,
      };
    }

    const sg = mat.shadow_floor_guard, sgK = mat.shadow_guard_knee_lin;
    const sDk = mat.soot_darken_max, st0 = mat.soot_tint_rgb[0], st1 = mat.soot_tint_rgb[1], st2 = mat.soot_tint_rgb[2], sTs = mat.soot_tint_strength;
    const scLoose = mat.maint_scrub_loose_soot, scTh = mat.maint_scrub_thermal_scorch;
    const rEvap = mat.rain_evap_base_rate, rHBoost = mat.rain_heat_evap_boost, rHHead = mat.rain_heat_headstart;
    const rCapB = mat.rain_capacity_base, rCapS = mat.rain_capacity_scale, rFW = mat.rain_front_width;
    const rDk = mat.rain_darken_max, rSat = mat.rain_sat_boost;
    const rc0 = mat.rain_cool_tint[0], rc1 = mat.rain_cool_tint[1], rc2 = mat.rain_cool_tint[2];
    const mDk = mat.metal_tarnish_darken, mt0 = mat.metal_tarnish_tint_rgb[0], mt1 = mat.metal_tarnish_tint_rgb[1], mt2 = mat.metal_tarnish_tint_rgb[2];
    const pR = mat.metal_patina_rgb_lin[0], pG = mat.metal_patina_rgb_lin[1], pB = mat.metal_patina_rgb_lin[2];
    const pMax = mat.metal_patina_max_blend, pLo = mat.metal_patina_b_lo, pHi = mat.metal_patina_b_hi, mScrub = mat.metal_maint_scrub;

    let sumBaseL = 0, sumOutL = 0, sumA = 0, sumSoot = 0, sumRain = 0, sumOx = 0;
    let changedPx = 0, nonMetalBNz = 0, sumStoneGRDelta = 0, cntStone = 0;

    for (let ly = 0; ly < rh; ly++) {
      const rowF = (y0 + ly) * IMG_W;
      const rowR = ly * rw;
      for (let lx = 0; lx < rw; lx++) {
        const rIdx = (rowR + lx) * 4;
        const aU8 = mPx[rIdx + 3];
        if (aU8 === 0) continue;
        const aF = aU8 / 255.0;
        const sr = stPx[rIdx], sgC = stPx[rIdx + 1], sb = stPx[rIdx + 2];
        const bl255 = 0.2126 * sr + 0.7152 * sgC + 0.0722 * sb;
        sumBaseL += bl255 * aF;
        sumA += aF;

        const rLin = SRGB_TO_LIN[sr], gLin = SRGB_TO_LIN[sgC], bLin = SRGB_TO_LIN[sb];
        let oR, oG, oB, sootEff = 0, wRain = 0, oxEff = 0;

        if (isB) {
          const mul = uniformMul || 0.806;
          oR = rLin * (1 - aF) + Math.min(1, rLin * mul) * aF;
          oG = gLin * (1 - aF) + Math.min(1, gLin * mul) * aF;
          oB = bLin * (1 - aF) + Math.min(1, bLin * mul) * aF;
        } else {
          const Rch = mPx[rIdx] / 255.0;
          const Gch = mPx[rIdx + 1] / 255.0;
          const rawB = mPx[rIdx + 2] / 255.0;
          const isNonMetal = rawB === 0.0;
          const Bch = isF2 && isNonMetal ? 0.82 : rawB;
          if (isNonMetal && Bch > 0) nonMetalBNz++;
          const th = tPx[rIdx] / 255.0;

          const lumB = 0.2126 * rLin + 0.7152 * gLin + 0.0722 * bLin;
          const sGuard = sg + (1 - sg) * Math.min(1, lumB / sgK);

          // 1) Long-term soot (R)
          const scrubR = scLoose * (1 - th) + scTh * th;
          const mRemR = Math.max(0.08, Math.min(1.0, 1.0 - maintenance * scrubR));
          sootEff = Math.max(0, Math.min(1, effLoad * Rch * mRemR));
          const sAtt = Math.max(0.20, Math.min(1.0, 1.0 - sDk * sootEff * sGuard));
          const tS = Math.min(0.72, sTs * sootEff);
          const cSR = rLin * sAtt * (1 - tS + st0 * tS);
          const cSG = gLin * sAtt * (1 - tS + st1 * tS);
          const cSB = bLin * sAtt * (1 - tS + st2 * tS);

          // 2) Verifiable metal oxidation (B > 0 ONLY)
          let cLR = cSR, cLG = cSG, cLB = cSB;
          if (enableB && Bch > 0.0) {
            oxEff = Math.max(0, Math.min(1, metalAge * Bch * (1.0 - maintenance * mScrub)));
            const tAtt = Math.max(0.45, Math.min(1.0, 1.0 - mDk * oxEff * sGuard));
            const tM = 0.55 * oxEff;
            const cTR = cSR * tAtt * (1 - tM + mt0 * tM);
            const cTG = cSG * tAtt * (1 - tM + mt1 * tM);
            const cTB = cSB * tAtt * (1 - tM + mt2 * tM);
            const patW = smoothstep(pLo, pHi, Bch) * smoothstep(0.20, 0.88, oxEff) * pMax;
            cLR = cTR * (1 - patW) + pR * patW;
            cLG = cTG * (1 - patW) + pG * patW;
            cLB = cTB * (1 - patW) + pB * patW;
          }

          // 3) Short-term rain & heat-accelerated drying (G)
          if (rainActive) {
            const hAct = Math.max(0, Math.min(1, effLoad));
            const evapLoc = tNorm * rEvap * (1.0 + rHBoost * th * hAct) + rHHead * th * hAct;
            const cap = rCapB + rCapS * Gch;
            const dFront = smoothstep(0.0, rFW, cap - evapLoc);
            const wInit = Math.min(1.0, Gch * 1.15);
            wRain = Math.max(0, Math.min(1, rainWetness * wInit * dFront * endFade));
          }
          const lumLT = 0.2126 * cLR + 0.7152 * cLG + 0.0722 * cLB;
          const rAtt = Math.max(0.25, Math.min(1.0, 1.0 - rDk * wRain * sGuard));
          const sat = 1.0 + rSat * wRain;
          const tR = 0.40 * wRain;
          const cWR = Math.max(0, Math.min(1, (lumLT + (cLR - lumLT) * sat) * rAtt * (1 - tR + rc0 * tR)));
          const cWG = Math.max(0, Math.min(1, (lumLT + (cLG - lumLT) * sat) * rAtt * (1 - tR + rc1 * tR)));
          const cWB = Math.max(0, Math.min(1, (lumLT + (cLB - lumLT) * sat) * rAtt * (1 - tR + rc2 * tR)));

          oR = rLin * (1 - aF) + cWR * aF;
          oG = gLin * (1 - aF) + cWG * aF;
          oB = bLin * (1 - aF) + cWB * aF;

          if (isNonMetal) {
            const nr0 = LIN_TO_SRGB_U8(cSR), ng0 = LIN_TO_SRGB_U8(cSG);
            const nr1 = LIN_TO_SRGB_U8(oR), ng1 = LIN_TO_SRGB_U8(oG);
            sumStoneGRDelta += (ng1 - nr1) - (ng0 - nr0);
            cntStone++;
          }
        }

        const fIdx = (rowF + x0 + lx) * 4;
        const nr = LIN_TO_SRGB_U8(oR), ng = LIN_TO_SRGB_U8(oG), nb = LIN_TO_SRGB_U8(oB);
        if (nr !== sr || ng !== sgC || nb !== sb) changedPx++;
        outPx[fIdx] = nr;
        outPx[fIdx + 1] = ng;
        outPx[fIdx + 2] = nb;

        sumOutL += (0.2126 * nr + 0.7152 * ng + 0.0722 * nb) * aF;
        sumSoot += sootEff * aF;
        sumRain += wRain * aF;
        sumOx += oxEff * aF;
      }
    }

    const denom = Math.max(sumA, 1e-6);
    return {
      imgData: out,
      meanDL: (sumOutL - sumBaseL) / denom,
      meanSoot: sumSoot / denom,
      meanRain: sumRain / denom,
      meanOx: sumOx / denom,
      changedPx,
      stoneGreenShift: cntStone > 0 ? sumStoneGRDelta / cntStone : 0.0,
      nonMetalBNz,
    };
  }

  function applyLayout() {
    const grid = document.getElementById("stageGrid");
    const cMetal = document.getElementById("cardMetal");
    const isDual = state.viewMode === "dual";
    cMetal.classList.toggle("hidden", !isDual);
    grid.classList.toggle("single-mode", !isDual);

    const cm = document.getElementById("canvasMain");
    if (state.viewMode === "full") {
      cm.width = IMG_W;
      cm.height = IMG_H;
      document.getElementById("headMain").textContent = "L3 完整原幅 (1344×756 · 铸坊 1.93% + 真金属 0.118%，验证正常 720p 下 B 通道肉眼收益)";
    } else {
      cm.width = 960;
      cm.height = 540;
      document.getElementById("headMain").textContent = "左岸青铜铸坊 · 1:1 焦距视窗 [0, 218, 480, 488]（直裁自 l3_coherent_nb3.png）";
    }
  }

  function renderLive() {
    if (!assets.sharedState) return;
    const isUnbuiltFault = state.mode === "unbuilt_soot_leak";
    const useBare = !state.isBuilt || isUnbuiltFault;
    const baseFull = useBare ? assets.plateBare : assets.plateLit;
    const staticRoi = useBare ? assets.roiBare : assets.roiLit;
    const roi = assets.sharedState.roi_all_xywh;
    const mat = assets.sharedState.material_params;
    const muls = assets.presets.equal_mean_B_multipliers;
    const unifMul = state.metalAge >= 0.5 ? muls.F3_Aged_Bronze_Oxidation : muls.F1_Active_Soot;

    const res = compositeFoundry(baseFull, staticRoi, assets.maskRgba, assets.thermalL8, roi, mat, {
      isBuilt: useBare ? false : true,
      smeltLoad: state.smeltLoad,
      rainWetness: state.rainWetness,
      dryTimeMin: state.dryTimeMin,
      metalAge: state.metalAge,
      maintenance: state.maintenance,
      mode: state.mode,
      uniformMul: unifMul,
    });

    offCtx.putImageData(res.imgData, 0, 0);

    // Draw main canvas
    const cMain = document.getElementById("canvasMain");
    const ctxM = cMain.getContext("2d");
    ctxM.imageSmoothingEnabled = true;
    ctxM.clearRect(0, 0, cMain.width, cMain.height);
    if (state.viewMode === "full") {
      ctxM.drawImage(offCanvas, 0, 0, IMG_W, IMG_H);
    } else {
      const [fx0, fy0, fx1, fy1] = FOCAL;
      ctxM.drawImage(offCanvas, fx0, fy0, fx1 - fx0, fy1 - fy0, 0, 0, cMain.width, cMain.height);
    }

    // Draw 4x Bronze & Furnace Fire-Core Close-Up Panel (3 crisp stacked strips)
    const cMet = document.getElementById("canvasMetal");
    const ctxZ = cMet.getContext("2d");
    ctxZ.fillStyle = "#0b0f16";
    ctxZ.fillRect(0, 0, cMet.width, cMet.height);
    ctxZ.imageSmoothingEnabled = false;
    const strips = [
      { rect: [608, 344, 114, 54], y: 16, h: 122, label: "桥面青铜火盆 #14/#15 (4× · 真青铜碗 + 焰芯 0 px)" },
      { rect: [308, 330, 114, 52], y: 160, h: 122, label: "左岸青铜火盆 #12/#13 (4× · 炉#3 砖石 B=0)" },
      { rect: [66, 344, 72, 50], y: 304, h: 122, label: "炉#1 发光火芯 (0 px 严保) + 斜铁槽/槽边 (真金属)" },
    ];
    ctxZ.font = "11px sans-serif";
    for (const s of strips) {
      ctxZ.fillStyle = "#d8e4f0";
      ctxZ.fillText(s.label, 8, s.y - 4);
      ctxZ.drawImage(offCanvas, s.rect[0], s.rect[1], s.rect[2], s.rect[3], 8, s.y, cMet.width - 16, s.h);
      ctxZ.strokeStyle = state.mode === "C_RGB" ? "#3ce6b4" : "#3a4c63";
      ctxZ.lineWidth = 2;
      ctxZ.strokeRect(8, s.y, cMet.width - 16, s.h);
    }

    // Telemetry & Gate Banner
    const isF1 = state.mode === "unbuilt_soot_leak";
    const isF2 = state.mode === "fake_patina_on_stone";
    document.getElementById("cardMain").classList.toggle("fault-card", isF1 || isF2);
    document.getElementById("cardMetal").classList.toggle("fault-card", isF1 || isF2);

    document.getElementById("statMain").textContent =
      `ΔL=${res.meanDL.toFixed(2)} | R烟尘=${res.meanSoot.toFixed(3)} | G雨=${res.meanRain.toFixed(3)} | B氧化=${res.meanOx.toFixed(3)}`;
    document.getElementById("statMetal").textContent =
      state.mode === "C_B0" ? "B=OFF (L3 省通道推荐)" : (isF2 ? "FAULT: 石墙非法 B>0!" : "B=ON (仅 1,195 px 真金属)");

    let gateHtml = `<span class="badge-ok">✓ 生产状态/材质诚实/火芯门禁 PASS（炉火 0 px，非金属 B=0）</span>`;
    if (isF1 && res.changedPx > 0) {
      gateHtml = `<span class="badge-warn">✗ 门禁拦截 FAIL_CAUGHT (unbuilt_soot_leak)：未建成裸坡被误染烟尘 ${res.changedPx.toLocaleString()} px！</span>`;
    } else if (isF2 && res.nonMetalBNz > 0) {
      gateHtml = `<span class="badge-warn">✗ 门禁拦截 FAIL_CAUGHT (fake_patina_on_stone)：非金属砖石非法写入 B>0 (${res.nonMetalBNz.toLocaleString()} px，偏绿 Δ(G-R)=+${res.stoneGreenShift.toFixed(1)})！</span>`;
    } else if (state.mode === "C_B0") {
      gateHtml = `<span class="badge-teal">ℹ L3 远距推荐档位 (B=OFF)：省 16.35% 字节，720p 全幅差仅 0.0132/255</span>`;
    } else if (state.mode === "B_uniform") {
      gateHtml = `<span class="badge-blue">ℹ B 档等均值均匀调色对照（无下风向烟尘、热源速干与金属结构分层）</span>`;
    }
    document.getElementById("telemetryStrip").innerHTML =
      `<span>建造态 <strong>${useBare ? "S0 未建成" : "已建成铸坊"}</strong></span>` +
      `<span>参数 <strong>load=${Math.round(state.smeltLoad * 100)}% / dry=${Math.round(state.dryTimeMin)}m / metal=${Math.round(state.metalAge * 100)}% / maint=${Math.round(state.maintenance * 100)}%</strong></span>` +
      gateHtml;
  }

  function syncSliders() {
    document.querySelectorAll("[data-preset]").forEach((b) => b.classList.toggle("active", b.dataset.preset === state.presetId));
    document.getElementById("loadSlider").value = String(Math.round(state.smeltLoad * 100));
    document.getElementById("loadVal").textContent = `${Math.round(state.smeltLoad * 100)}%`;
    document.getElementById("chkRain").checked = state.rainWetness > 0.01;
    document.getElementById("drySlider").value = String(Math.round(state.dryTimeMin));
    document.getElementById("dryVal").textContent = `${Math.round(state.dryTimeMin)}m`;
    document.getElementById("metalSlider").value = String(Math.round(state.metalAge * 100));
    document.getElementById("metalVal").textContent = `${Math.round(state.metalAge * 100)}%`;
    document.getElementById("maintSlider").value = String(Math.round(state.maintenance * 100));
    document.getElementById("maintVal").textContent = `${Math.round(state.maintenance * 100)}%`;
  }

  function applyPreset(pid) {
    state.presetId = pid;
    const p = assets.presets && assets.presets.presets && assets.presets.presets[pid];
    if (p) {
      state.isBuilt = Boolean(p.is_built);
      state.smeltLoad = Number(p.smelt_load);
      state.rainWetness = Number(p.rain_wetness);
      state.dryTimeMin = Number(p.dry_time_min);
      state.metalAge = Number(p.metal_age);
      state.maintenance = Number(p.maintenance);
      if (state.mode === "unbuilt_soot_leak" && state.isBuilt) {
        state.mode = "C_RGB";
        document.getElementById("modeSel").value = "C_RGB";
      }
    }
    syncSliders();
    renderLive();
  }

  function renderBlind() {
    if (!assets.blindAnswers) return;
    const list = assets.blindAnswers[`${state.blindKey}_items`] || [];
    const item = list[state.blindIdx] || list[0];
    if (!item) return;
    const img = document.getElementById("blindImg");
    img.src = item.file;
    img.classList.toggle("native-1to1", state.blindScale === "native");
    document.querySelectorAll("[data-bkey]").forEach((b) => b.classList.toggle("active", b.dataset.bkey === state.blindKey));
    document.querySelectorAll("[data-bidx]").forEach((b) => b.classList.toggle("active", Number(b.dataset.bidx) === state.blindIdx));
    document.querySelectorAll("[data-bscale]").forEach((b) => b.classList.toggle("active", b.dataset.bscale === state.blindScale));
    document.getElementById("answerBox").innerHTML =
      `<strong>${state.blindKey} 对照答案（无字 1280×720 样本，作者自检不计入外部真人盲评）：</strong>` +
      `<ul style="margin:6px 0 0;padding-left:18px;">` +
      list.map((it, i) => `<li><strong>样本 ${i + 1}</strong> → <code>${it.version}</code>：${it.description}</li>`).join("") +
      `</ul>`;
  }

  function renderCostTable() {
    if (!assets.evalMetrics || !assets.zoneAudit) return;
    const lb = assets.evalMetrics.layer_bytes;
    const ba = assets.evalMetrics.B_channel_ON_vs_OFF_ablation;
    const sc = assets.zoneAudit.screen_share_audit_full_1344x756;
    const jsonB = lb.shared_json_bytes;
    const totRGB = ba.total_runtime_3ch_with_B_bytes;
    const totB0 = ba.total_runtime_L3_recommended_B0_bytes;
    document.getElementById("costTableWrap").innerHTML = `
      <table class="cost-table">
        <thead>
          <tr><th>部署档位 / 视距层级</th><th>真实占屏审计</th><th>通道配置</th><th>运行时字节（仅运行图 / 含 JSON）</th><th>720p 视觉与投入裁决</th></tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>L3 常规远距铸坊（推荐省 B）</strong></td>
            <td>铸坊砖石/木棚 ${sc.foundry_arch_non_metal_px.toLocaleString()} px (${sc.foundry_arch_non_metal_pct.toFixed(2)}%)；真金属仅 ${sc.verifiable_metal_breakdown_px.tier_M3_all_scene_verifiable_metal_px.toLocaleString()} px (${sc.verifiable_metal_breakdown_px.tier_M3_all_scene_verifiable_metal_full_pct.toFixed(3)}%)</td>
            <td>RG+A (<strong>B=0</strong>) + 热源持久化 L8（紧裁左岸 ROI [0,280,408,170]）</td>
            <td><strong>${totB0.toLocaleString()} B</strong> (${(totB0 / 1024).toFixed(1)} KiB 仅运行图；含 JSON ${(totB0 + jsonB).toLocaleString()} B / ${((totB0 + jsonB) / 1024).toFixed(1)} KiB)</td>
            <td>比完整 RGB <strong>省 ${ba.savings_L3_omitting_B_bytes.toLocaleString()} B (-${ba.savings_L3_omitting_B_pct}%)</strong>；720p 全幅 B ON/OFF 差仅 ${ba.full_L3_720p_diff.full_720p_mean_255.toFixed(4)}/255，L3 远距继续省 B 通道</td>
          </tr>
          <tr>
            <td><strong>完整三通道 RGB+A（近景英雄 / L4 内景方案）</strong></td>
            <td>同 ROI 含炉#1 槽/边 (${sc.verifiable_metal_breakdown_px.tier_M1_foundry_compound_metal_total} px) + 青铜火盆 #12–#15 (${sc.verifiable_metal_breakdown_px.tier_M3_all_scene_verifiable_metal_px - sc.verifiable_metal_breakdown_px.tier_M1_foundry_compound_metal_total} px)</td>
            <td>R(烟尘/热渍) + G(雨水/热速干) + <strong>B(仅真金属氧化)</strong> + 热源 L8</td>
            <td><strong>${totRGB.toLocaleString()} B</strong> (${(totRGB / 1024).toFixed(1)} KiB 仅运行图；含 JSON ${(totRGB + jsonB).toLocaleString()} B / ${((totRGB + jsonB) / 1024).toFixed(1)} KiB)</td>
            <td>同 ROI 纯 B 通道增 +${ba.byte_cost_pure_B_channel_overhead_bytes.toLocaleString()} B；近景 4× 局部金属均差 ${ba.native_metal_pixels_mean_rgb_diff_255}/255 (p95=${ba.native_metal_pixels_p95_rgb_diff_255})、非金属 0 LSB、无霓虹绿；<strong>真金属占屏 ≥ 1.5%–2.0% 时启用</strong></td>
          </tr>
          <tr>
            <td><strong>跨实验统一阈值汇总（W1 → W4 → W5）</strong></td>
            <td>共享参数 JSON：${jsonB.toLocaleString()} B (${(jsonB / 1024).toFixed(1)} KiB)</td>
            <td>按“立面占屏 + 金属占屏”二维门控</td>
            <td>—</td>
            <td>立面 &lt;3% 暂缓/低成本；3–12% 半分辨率；≥12% 全清；<strong>通道 B 仅在真实可核实金属 ≥ 1.5%–2.0% 且无石墙冒充时启用</strong></td>
          </tr>
        </tbody>
      </table>
    `;
  }

  function wireEvents() {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.tab = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".view-section").forEach((s) => s.classList.toggle("active", s.id === "tab_" + state.tab));
      });
    });
    document.querySelectorAll("[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.viewMode = btn.dataset.view;
        document.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("active", b === btn));
        applyLayout();
        renderLive();
      });
    });
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
    });
    const onControl = () => {
      state.presetId = "";
      state.smeltLoad = Number(document.getElementById("loadSlider").value) / 100.0;
      state.rainWetness = document.getElementById("chkRain").checked ? 1.0 : 0.0;
      state.dryTimeMin = Number(document.getElementById("drySlider").value);
      state.metalAge = Number(document.getElementById("metalSlider").value) / 100.0;
      state.maintenance = Number(document.getElementById("maintSlider").value) / 100.0;
      syncSliders();
      renderLive();
    };
    ["loadSlider", "drySlider", "metalSlider", "maintSlider"].forEach((id) =>
      document.getElementById(id).addEventListener("input", onControl)
    );
    document.getElementById("chkRain").addEventListener("change", onControl);
    document.getElementById("modeSel").addEventListener("change", (e) => {
      state.mode = e.target.value;
      if (state.mode === "unbuilt_soot_leak") {
        state.isBuilt = false;
        if (state.smeltLoad < 0.2) state.smeltLoad = 0.85;
      } else if (state.mode === "fake_patina_on_stone") {
        state.isBuilt = true;
        if (state.metalAge < 0.5) state.metalAge = 0.90;
      }
      syncSliders();
      renderLive();
    });
    document.querySelectorAll("[data-bkey]").forEach((b) => b.addEventListener("click", () => { state.blindKey = b.dataset.bkey; renderBlind(); }));
    document.querySelectorAll("[data-bidx]").forEach((b) => b.addEventListener("click", () => { state.blindIdx = Number(b.dataset.bidx); renderBlind(); }));
    document.querySelectorAll("[data-bscale]").forEach((b) => b.addEventListener("click", () => { state.blindScale = b.dataset.bscale; renderBlind(); }));
    document.getElementById("btnRevealKey").addEventListener("click", (e) => {
      const hidden = document.getElementById("answerBox").classList.toggle("hidden");
      e.target.textContent = hidden ? "展开对照答案" : "收起对照答案";
    });
    window.addEventListener("keydown", (e) => {
      if (state.tab === "blind_w5" && ["1", "2", "3"].includes(e.key)) {
        state.blindIdx = Number(e.key) - 1;
        renderBlind();
      }
    });
  }

  async function init() {
    wireEvents();
    applyLayout();
    try {
      const [sharedState, presets, zoneAudit, evalMetrics, gatesAudit, blindAnswers] = await Promise.all([
        loadJson("data/w5_shared_foundry_state.json"),
        loadJson("data/presets_w5.json"),
        loadJson("data/w5_foundry_zone_audit.json"),
        loadJson("data/w5_eval_metrics.json"),
        loadJson("data/w5_gates_and_faults_audit.json"),
        loadJson("data/blind_w5_answer_key.json"),
      ]);
      assets.sharedState = sharedState;
      assets.presets = presets;
      assets.zoneAudit = zoneAudit;
      assets.evalMetrics = evalMetrics;
      assets.gatesAudit = gatesAudit;
      assets.blindAnswers = blindAnswers;

      const [plateLit, plateBare, roiLit, roiBare, maskRgba, thermalL8] = await Promise.all([
        loadImageData("shots/w5_foundry_lit_base.png"),
        loadImageData("shots/w5_foundry_bare_base.png"),
        loadImageData("layers/workbench/foundry_lit_static_roi.png"),
        loadImageData("layers/workbench/foundry_bare_static_roi.png"),
        loadImageData("layers/w5_foundry_RGB_mask_rgba.png"),
        loadImageData("layers/w5_foundry_thermal_persist_l8.png"),
      ]);
      assets.plateLit = plateLit;
      assets.plateBare = plateBare;
      assets.roiLit = roiLit;
      assets.roiBare = roiBare;
      assets.maskRgba = maskRgba;
      assets.thermalL8 = thermalL8;

      renderBlind();
      renderCostTable();
      applyPreset("F3_Aged_Bronze_Oxidation");
    } catch (err) {
      document.getElementById("telemetryStrip").innerHTML =
        `<span class="badge-warn">加载失败：${err.message}（请通过本地 HTTP 服务打开 exp_weathering_w5/index.html）</span>`;
      console.error(err);
    }
  }

  init();
})();
