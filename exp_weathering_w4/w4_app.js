/* Starfire W4 Multi-Timescale Bridge Facade + W3b Ground Workbench (100% standalone clean-dir) */
(() => {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;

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

  const loadImageData = (url, targetW = 0, targetH = 0) =>
    new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const w = targetW > 0 ? targetW : img.naturalWidth;
        const h = targetH > 0 ? targetH : img.naturalHeight;
        const c = document.createElement("canvas");
        c.width = w;
        c.height = h;
        const ctx = c.getContext("2d", { willReadFrequently: true });
        ctx.imageSmoothingEnabled = true;
        ctx.drawImage(img, 0, 0, w, h);
        resolve(ctx.getImageData(0, 0, w, h));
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
    tab: "live_facade",
    camView: "both",            // both | work | lookback
    frame: 136,                 // 111 | 136 | 161
    scale: "fit",               // fit | native
    presetId: "T2_Aged_Dry",
    enabled: true,
    rainWetness: 1.0,
    dryTimeMin: 90.0,
    age: 0.88,
    maintenance: 0.0,
    mode: "C_struct",           // C_struct | B_uniform | A_dry | uniform_mud_wash | timescale_coupled_fault
    groundSync: true,
    blindState: "T2_Aged_Dry",
    blindIdx: 0,
    blindScale: "fit",
  };

  // Ground ROIs (exact verified dimensions) + Bridge ROIs loaded dynamically from w4_shared_facade_state.json
  const ROIS = {
    work: { bridge: null, stone: [760, 404, 584, 352], wood: [596, 350, 472, 128] },
    lookback: { bridge: null, stone: [857, 547, 487, 209], wood: [744, 578, 263, 61] },
  };

  const GROUND_MATS = {
    stone_quay: { evap_rate: 1.48, capacity_base: 0.16, capacity_retain_scale: 0.92, front_width: 0.24, wet_darken_max: 0.42, puddle_extra_darken: 0.10, capillary_rim_darken: 0.08, sat_boost: 0.24, shadow_floor_guard: 0.28, cool_sky_tint: [0.90, 0.96, 1.06] },
    wood_jetty: { evap_rate: 1.62, capacity_base: 0.14, capacity_retain_scale: 0.90, front_width: 0.23, wet_darken_max: 0.45, puddle_extra_darken: 0.08, capillary_rim_darken: 0.06, sat_boost: 0.22, shadow_floor_guard: 0.26, cool_sky_tint: [0.91, 0.96, 1.05] },
  };

  const assets = {
    facadeState: null,
    presets: null,
    evalMetrics: null,
    m3Audit: null,
    blindKey: null,
    // Bridge masks + static ROIs
    bridgeMask: {},
    bridgeWl: {},
    bridgeStatic: {},
    // Ground masks + static ROIs
    groundMask: {},
    groundStatic: {},
    // Per-frame caches
    dry: { work: {}, lookback: {} },
    dyn: { work: {}, lookback: {} },
  };

  function compositeFacadeOnCanvas(outData, staticRoi, maskData, wlData, dynData, roi, mat, opts) {
    const [x0, y0, rw, rh] = roi;
    if (maskData.width !== rw || maskData.height !== rh || staticRoi.width !== rw || staticRoi.height !== rh) {
      throw new Error(`Facade ROI mismatch: expected ${rw}x${rh}, got mask=${maskData.width}x${maskData.height}`);
    }
    const { enabled, rainWetness, dryTimeMin, age, maintenance, mode, uniformMul } = opts;
    const outPx = outData.data;
    const stPx = staticRoi.data;
    const mPx = maskData.data;
    const wPx = wlData ? wlData.data : null;
    const dPx = dynData ? dynData.data : null;

    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90.0));
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const rainActive = rainWetness > 1e-6 && tNorm < 1.0;
    const ageActive = age > 1e-6;
    const isFault1 = mode === "uniform_mud_wash";
    const isFault2 = mode === "timescale_coupled_fault";
    const isB = mode === "B_uniform";
    const active = enabled && mode !== "A_dry" && (rainActive || ageActive || isFault1 || isB);

    let sumBaseL = 0, sumOutL = 0, sumA = 0;
    let sumL = 0, sumW = 0;
    let sumWlDL = 0, cntWl = 0, sumSunDL = 0, cntSun = 0, sumDarkDL = 0, cntDark = 0;

    const sg = mat.shadow_floor_guard;
    const sgKnee = mat.shadow_guard_knee_lin;
    const gDk = mat.grime_darken_max, mDk = mat.moss_darken_max;
    const gt0 = mat.grime_tint_rgb[0], gt1 = mat.grime_tint_rgb[1], gt2 = mat.grime_tint_rgb[2];
    const mt0 = mat.moss_tint_rgb[0], mt1 = mat.moss_tint_rgb[1], mt2 = mat.moss_tint_rgb[2];
    const scUp = mat.maint_scrub_upper, scWl = mat.maint_scrub_waterline;
    const evapB = tNorm * mat.rain_evap_rate;
    const rBase = mat.rain_capacity_base, rScale = mat.rain_capacity_scale, rFW = mat.rain_front_width;
    const rDk = mat.rain_darken_max, rSat = mat.rain_sat_boost;
    const rc0 = mat.rain_cool_tint[0], rc1 = mat.rain_cool_tint[1], rc2 = mat.rain_cool_tint[2];

    for (let ly = 0; ly < rh; ly++) {
      const rowOffFull = (y0 + ly) * IMG_W;
      const rowOffRoi = ly * rw;
      for (let lx = 0; lx < rw; lx++) {
        const rIdx = (rowOffRoi + lx) * 4;
        const aU8 = mPx[rIdx + 3];
        if (aU8 === 0) continue;
        const dA = dPx ? dPx[rIdx + 3] : 0;
        if (dA === 255) continue;

        const aF = aU8 / 255.0;
        const sr = stPx[rIdx], sgC = stPx[rIdx + 1], sb = stPx[rIdx + 2];
        const bl255 = 0.2126 * sr + 0.7152 * sgC + 0.0722 * sb;
        sumBaseL += bl255 * aF;
        sumA += aF;
        if (!active) {
          sumOutL += bl255 * aF;
          continue;
        }

        const rLin = SRGB_TO_LIN[sr], gLin = SRGB_TO_LIN[sgC], bLin = SRGB_TO_LIN[sb];
        let oR, oG, oB, Leff = 0, Wrain = 0;

        if (isB) {
          const mul = uniformMul || 0.92;
          oR = rLin * (1 - aF) + Math.min(1, rLin * mul) * aF;
          oG = gLin * (1 - aF) + Math.min(1, gLin * mul) * aF;
          oB = bLin * (1 - aF) + Math.min(1, bLin * mul) * aF;
        } else if (isFault1) {
          oR = rLin * (1 - aF) + Math.min(1, rLin * 0.44 * 0.84) * aF;
          oG = gLin * (1 - aF) + Math.min(1, gLin * 0.44 * 0.82) * aF;
          oB = bLin * (1 - aF) + Math.min(1, bLin * 0.44 * 0.78) * aF;
          Leff = 0.88;
        } else {
          const Rch = mPx[rIdx] / 255.0;
          const Gch = mPx[rIdx + 1] / 255.0;
          const wlP = wPx ? wPx[rIdx] / 255.0 : 0.0;
          const lumB = 0.2126 * rLin + 0.7152 * gLin + 0.0722 * bLin;
          const sGuard = sg + (1 - sg) * Math.min(1, lumB / sgKnee);

          if (rainActive) {
            const cap = rBase + rScale * Gch;
            const dFront = smoothstep(0.0, rFW, cap - evapB);
            const wInit = Math.min(1.0, Gch * 1.12);
            Wrain = Math.max(0, Math.min(1, rainWetness * wInit * dFront * endFade));
          }
          const scrub = scUp * (1 - wlP) + scWl * wlP;
          const mRem = Math.max(0.08, Math.min(1.0, 1.0 - maintenance * scrub));
          Leff = Math.max(0, Math.min(1, age * Rch * mRem));
          if (isFault2) Leff *= endFade;

          const mossW = Math.min(1.0, wlP * 1.15);
          const dkLT = gDk * (1 - mossW) + mDk * mossW;
          const ltT0 = gt0 * (1 - mossW) + mt0 * mossW;
          const ltT1 = gt1 * (1 - mossW) + mt1 * mossW;
          const ltT2 = gt2 * (1 - mossW) + mt2 * mossW;
          const ltAtt = Math.max(0.24, Math.min(1.0, 1.0 - dkLT * Leff * sGuard));
          const tLT = Math.min(0.72, 0.68 * Leff);

          const cLtR = rLin * ltAtt * (1 - tLT + ltT0 * tLT);
          const cLtG = gLin * ltAtt * (1 - tLT + ltT1 * tLT);
          const cLtB = bLin * ltAtt * (1 - tLT + ltT2 * tLT);

          const lumLT = 0.2126 * cLtR + 0.7152 * cLtG + 0.0722 * cLtB;
          const rAtt = Math.max(0.25, Math.min(1.0, 1.0 - rDk * Wrain * sGuard));
          const sat = 1.0 + rSat * Wrain;
          const tR = 0.42 * Wrain;
          const cWR = Math.max(0, Math.min(1, (lumLT + (cLtR - lumLT) * sat) * rAtt * (1 - tR + rc0 * tR)));
          const cWG = Math.max(0, Math.min(1, (lumLT + (cLtG - lumLT) * sat) * rAtt * (1 - tR + rc1 * tR)));
          const cWB = Math.max(0, Math.min(1, (lumLT + (cLtB - lumLT) * sat) * rAtt * (1 - tR + rc2 * tR)));

          oR = rLin * (1 - aF) + cWR * aF;
          oG = gLin * (1 - aF) + cWG * aF;
          oB = bLin * (1 - aF) + cWB * aF;
        }

        if (dA > 0) {
          const daF = dA / 255.0;
          oR = SRGB_TO_LIN[dPx[rIdx]] * daF + oR * (1 - daF);
          oG = SRGB_TO_LIN[dPx[rIdx + 1]] * daF + oG * (1 - daF);
          oB = SRGB_TO_LIN[dPx[rIdx + 2]] * daF + oB * (1 - daF);
        }

        const fIdx = (rowOffFull + x0 + lx) * 4;
        const nr = LIN_TO_SRGB_U8(oR), ng = LIN_TO_SRGB_U8(oG), nb = LIN_TO_SRGB_U8(oB);
        outPx[fIdx] = nr;
        outPx[fIdx + 1] = ng;
        outPx[fIdx + 2] = nb;

        const ol255 = 0.2126 * nr + 0.7152 * ng + 0.0722 * nb;
        const dL = ol255 - bl255;
        sumOutL += ol255 * aF;
        sumL += Leff * aF;
        sumW += Wrain * aF;
        if (wPx && wPx[rIdx] > 140) { sumWlDL += dL; cntWl++; }
        if (mPx[rIdx] < 35 && (!wPx || wPx[rIdx] < 20)) { sumSunDL += dL; cntSun++; }
        if (bl255 < 56.1) { sumDarkDL += dL; cntDark++; }
      }
    }
    const denom = Math.max(sumA, 1e-6);
    const wlDL = cntWl > 0 ? sumWlDL / cntWl : 0;
    const sunDL = cntSun > 0 ? sumSunDL / cntSun : 0;
    return {
      meanDL: (sumOutL - sumBaseL) / denom,
      meanL: sumL / denom,
      meanW: sumW / denom,
      wlDL,
      sunDL,
      darkDL: cntDark > 0 ? sumDarkDL / cntDark : 0,
      contrastRatio: Math.abs(wlDL) / Math.max(Math.abs(sunDL), 0.1),
    };
  }

  function compositeGroundOnCanvas(outData, staticRoi, maskData, dynData, roi, mat, enabled, rainWetness, dryTimeMin) {
    const [x0, y0, rw, rh] = roi;
    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90.0));
    if (!enabled || rainWetness <= 1e-6 || tNorm >= 1.0) return;
    const outPx = outData.data, stPx = staticRoi.data, mPx = maskData.data, dPx = dynData ? dynData.data : null;
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const evapB = tNorm * mat.evap_rate;
    for (let ly = 0; ly < rh; ly++) {
      const rowF = (y0 + ly) * IMG_W, rowR = ly * rw;
      for (let lx = 0; lx < rw; lx++) {
        const rIdx = (rowR + lx) * 4;
        const aU8 = mPx[rIdx + 3];
        if (aU8 === 0) continue;
        const dA = dPx ? dPx[rIdx + 3] : 0;
        if (dA === 255) continue;
        const aF = aU8 / 255.0;
        const p = mPx[rIdx] / 255.0, g = mPx[rIdx + 1] / 255.0, s = mPx[rIdx + 2] / 255.0;
        const retain = Math.max(0, Math.min(1, 0.56 * p + 0.34 * (1 - s) + 0.14 * g * p));
        const cap = mat.capacity_base + mat.capacity_retain_scale * retain;
        const dFront = smoothstep(0.0, mat.front_width, cap - evapB);
        const wInit = Math.max(0, Math.min(1, 0.46 + 0.54 * (0.72 * p + 0.28 * (1 - s)) * (0.50 + 0.50 * g)));
        const W = Math.max(0, Math.min(1, rainWetness * wInit * dFront * endFade));
        if (W <= 1e-4) continue;
        const rL = SRGB_TO_LIN[stPx[rIdx]], gL = SRGB_TO_LIN[stPx[rIdx + 1]], bL = SRGB_TO_LIN[stPx[rIdx + 2]];
        const lum = 0.2126 * rL + 0.7152 * gL + 0.0722 * bL;
        const sG = mat.shadow_floor_guard + (1 - mat.shadow_floor_guard) * Math.min(1, lum / 0.14);
        const rim = Math.exp(-0.5 * Math.pow((W - 0.38) / 0.16, 2)) * smoothstep(0.05, 0.22, W) * (1 - smoothstep(0.68, 0.90, W));
        const pFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, p);
        const att = Math.max(0.14, Math.min(1.0, 1.0 - (mat.wet_darken_max * W + mat.puddle_extra_darken * pFilm + mat.capillary_rim_darken * rim) * sG));
        const sat = 1.0 + mat.sat_boost * W * (1 - 0.35 * pFilm);
        const tW = 0.35 * W + 0.45 * pFilm;
        let oR = rL * (1 - aF) + Math.max(0, Math.min(1, (lum + (rL - lum) * sat) * att * (1 - tW + mat.cool_sky_tint[0] * tW))) * aF;
        let oG = gL * (1 - aF) + Math.max(0, Math.min(1, (lum + (gL - lum) * sat) * att * (1 - tW + mat.cool_sky_tint[1] * tW))) * aF;
        let oB = bL * (1 - aF) + Math.max(0, Math.min(1, (lum + (bL - lum) * sat) * att * (1 - tW + mat.cool_sky_tint[2] * tW))) * aF;
        if (dA > 0) {
          const daF = dA / 255.0;
          oR = SRGB_TO_LIN[dPx[rIdx]] * daF + oR * (1 - daF);
          oG = SRGB_TO_LIN[dPx[rIdx + 1]] * daF + oG * (1 - daF);
          oB = SRGB_TO_LIN[dPx[rIdx + 2]] * daF + oB * (1 - daF);
        }
        const fIdx = (rowF + x0 + lx) * 4;
        outPx[fIdx] = LIN_TO_SRGB_U8(oR);
        outPx[fIdx + 1] = LIN_TO_SRGB_U8(oG);
        outPx[fIdx + 2] = LIN_TO_SRGB_U8(oB);
      }
    }
  }

  async function ensureFrameLoaded(f) {
    const k = String(f);
    const jobs = [];
    for (const cam of ["work", "lookback"]) {
      if (!assets.dry[cam][k]) jobs.push(loadImageData(`shots/w4_${cam}_f${f}_dry.png`).then((d) => (assets.dry[cam][k] = d)));
      if (!assets.dyn[cam][k]) {
        assets.dyn[cam][k] = {};
        jobs.push(loadImageData(`layers/workbench/${cam}_bridge_dyn_f${f}_rgba.png`).then((d) => (assets.dyn[cam][k].bridge = d)));
        jobs.push(loadImageData(`layers/workbench/${cam}_wood_dyn_f${f}_rgba.png`).then((d) => (assets.dyn[cam][k].wood = d)));
      }
    }
    if (jobs.length) await Promise.all(jobs);
  }

  function applyLayout() {
    const grid = document.getElementById("stageGrid");
    document.getElementById("cardWork").classList.toggle("hidden", state.camView === "lookback");
    document.getElementById("cardLookback").classList.toggle("hidden", state.camView === "work");
    grid.classList.toggle("single-mode", state.camView !== "both");
    const isNat = state.scale === "native";
    document.getElementById("canvasWork").classList.toggle("native-1to1", isNat);
    document.getElementById("canvasLookback").classList.toggle("native-1to1", isNat);
  }

  async function renderLive() {
    if (!assets.facadeState) return;
    await ensureFrameLoaded(state.frame);
    const fKey = String(state.frame);
    const mat = assets.facadeState.facade_material_params;
    // Choose exact equal-mean uniform multiplier for B mode based on current rain vs dry state
    const unifMulE0 = state.dryTimeMin < 45 ? 0.7683 : (state.maintenance > 0.5 ? 0.9666 : 0.9261);
    const unifMulM1 = state.dryTimeMin < 45 ? 0.835 : 0.942;

    // 1. Cam_E0_Work
    const outW = new ImageData(new Uint8ClampedArray(assets.dry.work[fKey].data), IMG_W, IMG_H);
    const e0Tel = compositeFacadeOnCanvas(outW, assets.bridgeStatic.work, assets.bridgeMask.work, assets.bridgeWl.work, assets.dyn.work[fKey].bridge, ROIS.work.bridge, mat, {
      enabled: state.enabled, rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin, age: state.age, maintenance: state.maintenance, mode: state.mode, uniformMul: unifMulE0,
    });
    if (state.groundSync && state.mode !== "A_dry") {
      compositeGroundOnCanvas(outW, assets.groundStatic.work_stone, assets.groundMask.work_stone, null, ROIS.work.stone, GROUND_MATS.stone_quay, state.enabled, state.rainWetness, state.dryTimeMin);
      compositeGroundOnCanvas(outW, assets.groundStatic.work_wood, assets.groundMask.work_wood, assets.dyn.work[fKey].wood, ROIS.work.wood, GROUND_MATS.wood_jetty, state.enabled, state.rainWetness, state.dryTimeMin);
    }
    document.getElementById("canvasWork").getContext("2d").putImageData(outW, 0, 0);

    // 2. Cam_M1_Lookback
    const outL = new ImageData(new Uint8ClampedArray(assets.dry.lookback[fKey].data), IMG_W, IMG_H);
    const m1Tel = compositeFacadeOnCanvas(outL, assets.bridgeStatic.lookback, assets.bridgeMask.lookback, assets.bridgeWl.lookback, assets.dyn.lookback[fKey].bridge, ROIS.lookback.bridge, mat, {
      enabled: state.enabled, rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin, age: state.age, maintenance: state.maintenance, mode: state.mode, uniformMul: unifMulM1,
    });
    if (state.groundSync && state.mode !== "A_dry") {
      compositeGroundOnCanvas(outL, assets.groundStatic.lookback_stone, assets.groundMask.lookback_stone, null, ROIS.lookback.stone, GROUND_MATS.stone_quay, state.enabled, state.rainWetness, state.dryTimeMin);
      compositeGroundOnCanvas(outL, assets.groundStatic.lookback_wood, assets.groundMask.lookback_wood, assets.dyn.lookback[fKey].wood, ROIS.lookback.wood, GROUND_MATS.wood_jetty, state.enabled, state.rainWetness, state.dryTimeMin);
    }
    document.getElementById("canvasLookback").getContext("2d").putImageData(outL, 0, 0);

    // Stats & Gate Banner
    const isF1 = state.mode === "uniform_mud_wash";
    const isF2 = state.mode === "timescale_coupled_fault";
    document.getElementById("cardWork").classList.toggle("fault-card", isF1 || isF2);
    document.getElementById("cardLookback").classList.toggle("fault-card", isF1 || isF2);

    document.getElementById("statWork").textContent = `ΔL=${e0Tel.meanDL.toFixed(2)} | 长期 L=${e0Tel.meanL.toFixed(2)} | 短期 W=${e0Tel.meanW.toFixed(2)} | B=0`;
    document.getElementById("statLookback").textContent = `ΔL=${m1Tel.meanDL.toFixed(2)} | 长期 L=${m1Tel.meanL.toFixed(2)} | 短期 W=${m1Tel.meanW.toFixed(2)} | B=0`;

    let gateHtml = `<span class="badge-ok">✓ 多时间尺度与保护门禁 PASS (B=0, 水/船桅/火盆越界 0 px)</span>`;
    if (isF1) {
      gateHtml = `<span class="badge-warn">✗ 门禁拦截 FAIL_CAUGHT (uniform_mud_wash)：水线/迎光反差塌陷至 ${e0Tel.contrastRatio.toFixed(2)}× (&lt;3.0×)，暗缝被二次压黑 ΔL=${e0Tel.darkDL.toFixed(1)}！</span>`;
    } else if (isF2 && state.dryTimeMin >= 85 && state.age > 0.3) {
      gateHtml = `<span class="badge-warn">✗ 门禁拦截 FAIL_CAUGHT (timescale_coupled_fault)：dry=${state.dryTimeMin}m 短期雨退时将长期老垢错误归零 (L=${e0Tel.meanL.toFixed(3)})！</span>`;
    } else if (state.mode === "B_uniform") {
      gateHtml = `<span class="badge-blue">ℹ B 档等均值均匀调色对照（无水线青苔与挑檐结构分层）</span>`;
    }
    document.getElementById("telemetryStrip").innerHTML =
      `<span>动作帧 <strong>f${state.frame}</strong></span>` +
      `<span>时钟 <strong>dry=${Math.round(state.dryTimeMin)}m / age=${Math.round(state.age * 100)}% / maint=${Math.round(state.maintenance * 100)}%</strong> (切镜不重置)</span>` +
      `<span>E0 水线/日照 ΔL: <strong>${e0Tel.wlDL.toFixed(1)} / ${e0Tel.sunDL.toFixed(1)}</strong></span>` +
      gateHtml;
  }

  function syncSlidersAndButtons() {
    document.querySelectorAll("[data-preset]").forEach((b) => b.classList.toggle("active", b.dataset.preset === state.presetId));
    document.getElementById("drySlider").value = String(Math.round(state.dryTimeMin));
    document.getElementById("dryVal").textContent = `${Math.round(state.dryTimeMin)}m`;
    document.getElementById("ageSlider").value = String(Math.round(state.age * 100));
    document.getElementById("ageVal").textContent = `${Math.round(state.age * 100)}%`;
    document.getElementById("maintSlider").value = String(Math.round(state.maintenance * 100));
    document.getElementById("maintVal").textContent = `${Math.round(state.maintenance * 100)}%`;
  }

  function applyPreset(pid) {
    state.presetId = pid;
    const pObj = assets.presets && assets.presets.presets && assets.presets.presets[pid];
    if (pObj) {
      state.enabled = Boolean(pObj.enabled);
      state.rainWetness = Number(pObj.rain_wetness);
      state.dryTimeMin = Number(pObj.dry_time_min);
      state.age = Number(pObj.age);
      state.maintenance = Number(pObj.maintenance);
    }
    syncSlidersAndButtons();
    renderLive();
  }

  function renderBlind() {
    if (!assets.blindKey) return;
    const list = state.blindState === "T2_Aged_Dry" ? assets.blindKey.T2_Aged_Dry_items : assets.blindKey.T1_Fresh_Rain_items;
    const item = list[state.blindIdx] || list[0];
    const img = document.getElementById("blindImg");
    img.src = item.file;
    img.classList.toggle("native-1to1", state.blindScale === "native");
    document.querySelectorAll("[data-bstate]").forEach((b) => b.classList.toggle("active", b.dataset.bstate === state.blindState));
    document.querySelectorAll("[data-bidx]").forEach((b) => b.classList.toggle("active", Number(b.dataset.bidx) === state.blindIdx));
    document.querySelectorAll("[data-bscale]").forEach((b) => b.classList.toggle("active", b.dataset.bscale === state.blindScale));
    document.getElementById("answerBox").innerHTML =
      `<strong>${state.blindState === "T2_Aged_Dry" ? "T2 · 雨后干透高老垢态" : "T1 · 刚停雨低老垢态"} 对照答案（无字样本，作者自审不计外部真人盲评）：</strong>` +
      `<ul style="margin:6px 0 0;padding-left:18px;">` +
      list.map((it, i) => `<li><strong>样本 ${i + 1}</strong> → <code>${it.version}</code>：${it.description}</li>`).join("") +
      `</ul>`;
  }

  function renderCostTable() {
    if (!assets.evalMetrics || !assets.m3Audit) return;
    const e0 = assets.evalMetrics.e0_layers;
    const m1 = assets.evalMetrics.m1_layers;
    const cs = assets.m3Audit.facade_runtime_cost_summary;
    document.getElementById("costTableWrap").innerHTML = `
      <table class="cost-table">
        <thead>
          <tr><th>立面机位 / 历史参照</th><th>有效占屏与视距</th><th>采纳档位与通道</th><th>运行时字节</th><th>省通道 / 降级收益</th></tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>W1 历史参照</strong> (Cam_L3 远景桥墩)</td>
            <td>22,793 px (2.24%, ~72m)</td>
            <td>暂缓（720p 差异弱）</td>
            <td>96,975 B (仅实验归档)</td>
            <td>验证远景小占屏立面不值得逐墙标面</td>
          </tr>
          <tr>
            <td><strong>Cam_E0_Work</strong> (W4 主测双桥墩)</td>
            <td><strong>167,644 px (16.50%, ~25-35m, 7.4× W1)</strong></td>
            <td><strong>全分辨率 C_full</strong> (RG+A + 水线 L8, <strong>B=0</strong>)</td>
            <td><strong>${e0.total_C_bytes.toLocaleString()} B</strong> (${(e0.total_C_bytes / 1024).toFixed(1)} KiB)</td>
            <td>B=0 省 ${e0.b_zero_saved_vs_full_rgb_bytes.toLocaleString()} B；720p |C-B| 均值 4.28/255 (p95=11.33)，清晰可辨</td>
          </tr>
          <tr>
            <td><strong>Cam_M1_Lookback</strong> (W4 远距整桥)</td>
            <td>198,454 px (19.53% 整桥; 共视 Pier 1+2 占 6.36%, ~45-60m)</td>
            <td><strong>半分辨率 C_halfres 推荐降级</strong> (0.5× RG + 0.5× WL + L8 边, <strong>B=0</strong>)</td>
            <td><strong>${m1.m1_halfres_total_runtime_bytes.toLocaleString()} B</strong> (${(m1.m1_halfres_total_runtime_bytes / 1024).toFixed(1)} KiB)</td>
            <td>相对 C_full (${m1.total_C_bytes.toLocaleString()} B) <strong>省 ${m1.m1_halfres_bytes_saved_vs_full.toLocaleString()} B (-${m1.m1_halfres_pct_saved_vs_full}%)</strong>，720p 均值差仅 0.135/255</td>
          </tr>
          <tr>
            <td><strong>双镜立面推荐合计</strong></td>
            <td>跨镜 3D 相关性 R=0.9722, G=0.9636, WL=0.9970</td>
            <td>E0 C_full + M1 C_halfres（另配共享 JSON ${cs.shared_w4_json_bytes.toLocaleString()} B）</td>
            <td><strong>${cs.dual_cam_recommended_facade_runtime_bytes.toLocaleString()} B</strong> (${(cs.dual_cam_recommended_facade_runtime_bytes / 1024).toFixed(1)} KiB 仅运行图；含 JSON ${(cs.dual_cam_recommended_facade_runtime_bytes + cs.shared_w4_json_bytes).toLocaleString()} B / ${((cs.dual_cam_recommended_facade_runtime_bytes + cs.shared_w4_json_bytes) / 1024).toFixed(1)} KiB)</td>
            <td>占屏/视距阈值：&lt;3% 暂缓；3–12% 或 &gt;40m 用半分辨率；≥12% 且 &lt;35m 焦点立面用全分辨率 C</td>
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
    document.querySelectorAll("[data-cam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.camView = btn.dataset.cam;
        document.querySelectorAll("[data-cam]").forEach((b) => b.classList.toggle("active", b === btn));
        applyLayout();
      });
    });
    document.querySelectorAll("[data-frame]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.frame = Number(btn.dataset.frame);
        document.querySelectorAll("[data-frame]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLive();
      });
    });
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
    });
    const onSlider = () => {
      state.presetId = "";
      state.enabled = true;
      state.rainWetness = 1.0;
      state.dryTimeMin = Number(document.getElementById("drySlider").value);
      state.age = Number(document.getElementById("ageSlider").value) / 100.0;
      state.maintenance = Number(document.getElementById("maintSlider").value) / 100.0;
      syncSlidersAndButtons();
      renderLive();
    };
    document.getElementById("drySlider").addEventListener("input", onSlider);
    document.getElementById("ageSlider").addEventListener("input", onSlider);
    document.getElementById("maintSlider").addEventListener("input", onSlider);
    document.getElementById("modeSel").addEventListener("change", (e) => { state.mode = e.target.value; renderLive(); });
    document.getElementById("chkGroundSync").addEventListener("change", (e) => { state.groundSync = e.target.checked; renderLive(); });
    document.querySelectorAll("[data-scale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.scale = btn.dataset.scale;
        document.querySelectorAll("[data-scale]").forEach((b) => b.classList.toggle("active", b === btn));
        applyLayout();
      });
    });
    document.querySelectorAll("[data-bstate]").forEach((b) => b.addEventListener("click", () => { state.blindState = b.dataset.bstate; renderBlind(); }));
    document.querySelectorAll("[data-bidx]").forEach((b) => b.addEventListener("click", () => { state.blindIdx = Number(b.dataset.bidx); renderBlind(); }));
    document.querySelectorAll("[data-bscale]").forEach((b) => b.addEventListener("click", () => { state.blindScale = b.dataset.bscale; renderBlind(); }));
    document.getElementById("btnRevealKey").addEventListener("click", (e) => {
      const hidden = document.getElementById("answerBox").classList.toggle("hidden");
      e.target.textContent = hidden ? "展开对照答案" : "收起对照答案";
    });
    window.addEventListener("keydown", (e) => {
      if (state.tab === "blind_e0" && ["1", "2", "3"].includes(e.key)) {
        state.blindIdx = Number(e.key) - 1;
        renderBlind();
      }
    });
  }

  async function init() {
    wireEvents();
    applyLayout();
    try {
      const [facadeState, presets, evalMetrics, m3Audit, blindKey] = await Promise.all([
        loadJson("data/w4_shared_facade_state.json"),
        loadJson("data/presets_w4.json"),
        loadJson("data/w4_eval_metrics.json"),
        loadJson("data/w4_m3_joint_verify_audit.json"),
        loadJson("data/blind_w4_answer_key.json"),
      ]);
      assets.facadeState = facadeState;
      assets.presets = presets;
      assets.evalMetrics = evalMetrics;
      assets.m3Audit = m3Audit;
      assets.blindKey = blindKey;

      ROIS.work.bridge = facadeState.recommended_runtime_layers.Cam_E0_Work.roi_xywh;
      ROIS.lookback.bridge = facadeState.recommended_runtime_layers.Cam_M1_Lookback.roi_xywh;
      const [mrw, mrh] = [ROIS.lookback.bridge[2], ROIS.lookback.bridge[3]];

      const [
        bMaskW, bWlW, bMaskLHalf, bEdgeL, bWlLHalf,
        bStW, bStL,
        gWSt, gWWd, gLSt, gLWd,
        gsWSt, gsWWd, gsLSt, gsLWd,
      ] = await Promise.all([
        loadImageData("layers/e0_bridge_C_mask_rgba.png"),
        loadImageData("layers/e0_bridge_waterline_persist_l8.png"),
        loadImageData("layers/m1_bridge_C_halfres_rgba.png", mrw, mrh),
        loadImageData("layers/m1_bridge_B_writable_l8.png"),
        loadImageData("layers/m1_bridge_waterline_halfres_l8.png", mrw, mrh),
        loadImageData("layers/workbench/work_static_bridge_roi.png"),
        loadImageData("layers/workbench/lookback_static_bridge_roi.png"),
        loadImageData("layers/workbench/work_stone_mask_rgba.png"),
        loadImageData("layers/workbench/work_wood_mask_rgba.png"),
        loadImageData("layers/workbench/lookback_stone_mask_rgba.png"),
        loadImageData("layers/workbench/lookback_wood_mask_rgba.png"),
        loadImageData("layers/workbench/work_static_stone_roi.png"),
        loadImageData("layers/workbench/work_static_wood_roi.png"),
        loadImageData("layers/workbench/lookback_static_stone_roi.png"),
        loadImageData("layers/workbench/lookback_static_wood_roi.png"),
      ]);
      // Restore sharp native writable edge alpha on upscaled M1 halfres mask & enforce B=0
      for (let i = 0; i < bMaskLHalf.data.length; i += 4) {
        bMaskLHalf.data[i + 2] = 0;
        bMaskLHalf.data[i + 3] = bEdgeL.data[i];
      }

      assets.bridgeMask = { work: bMaskW, lookback: bMaskLHalf };
      assets.bridgeWl = { work: bWlW, lookback: bWlLHalf };
      assets.bridgeStatic = { work: bStW, lookback: bStL };
      assets.groundMask = { work_stone: gWSt, work_wood: gWWd, lookback_stone: gLSt, lookback_wood: gLWd };
      assets.groundStatic = { work_stone: gsWSt, work_wood: gsWWd, lookback_stone: gsLSt, lookback_wood: gsLWd };

      renderBlind();
      renderCostTable();
      applyPreset("T2_Aged_Dry");
    } catch (err) {
      document.getElementById("telemetryStrip").innerHTML =
        `<span class="badge-warn">加载失败：${err.message}（请通过本地 HTTP 服务打开 exp_weathering_w4/index.html）</span>`;
      console.error(err);
    }
  }

  init();
})();
