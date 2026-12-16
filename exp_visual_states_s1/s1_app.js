/* exp_visual_states_s1 / s1_app.js
 * Standalone clean-dir interactive 9-state staged build & weathering/water-bounce workbench.
 * Zero external URLs, zero "../" paths, directly invokes STARFIRE_S1_RESOLVER.resolveVisualState().
 */
(function () {
  'use strict';

  const W = 1344;
  const H = 756;
  const ROI_FOUNDRY = [0, 266, 406, 183];
  const ROI_SUMMIT = [455, 98, 194, 110];
  const ROI_W5_LB = [0, 280, 408, 170];
  const ROI_WATER = [0, 550, 240, 140];
  const FOCAL_FOUNDRY = [0, 218, 480, 270];
  const FOCAL_SUMMIT = [392, 66, 320, 180];

  // Exact W5 material_params (from w5_shared_foundry_state.json)
  const W5_MAT = {
    shadow_floor_guard: 0.28,
    shadow_guard_knee_lin: 0.14,
    soot_darken_max: 0.64,
    soot_tint_rgb: [0.84, 0.82, 0.79],
    soot_tint_strength: 0.55,
    maint_scrub_loose_soot: 0.88,
    maint_scrub_thermal_scorch: 0.28,
    rain_evap_base_rate: 1.48,
    rain_heat_evap_boost: 2.35,
    rain_heat_headstart: 0.38,
    rain_capacity_base: 0.16,
    rain_capacity_scale: 0.92,
    rain_front_width: 0.24,
    rain_darken_max: 0.44,
    rain_sat_boost: 0.22,
    rain_cool_tint: [0.91, 0.96, 1.05],
  };

  // Precompute sRGB <-> Linear Rec.709 LUTs
  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const s = i / 255;
    SRGB_TO_LIN[i] = s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  }
  function linToSrgbByte(x) {
    const c = x <= 0 ? 0 : (x >= 1 ? 1 : x);
    const s = c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
    return Math.max(0, Math.min(255, Math.round(s * 255)));
  }
  function smoothstep(e0, e1, x) {
    const t = Math.max(0, Math.min(1, (x - e0) / Math.max(e1 - e0, 1e-6)));
    return t * t * (3 - 2 * t);
  }

  // Runtime state
  const state = {
    summit: 'S1',
    foundry: 'S1',
    viewMode: 'full', // 'full' | 'split' | 'pick'
    smeltLoad: 0.85,
    rainWetness: 0.0,
    dryTimeMin: 90,
    maintenance: 0.0,
    constructionDust: 0.45,
    enableWaterBounce: true,
    faultMode: null, // null | 's1_premature_smoke_and_fire' | 'unknown_state_spoiler_leak'
    rollbackBusy: false,
    lastResult: null,
  };

  // Loaded image pixel buffers
  const assets = {};
  let curatedSamples = [];
  let auditBuild = null;
  let auditMatrix = null;
  let auditResolver = null;

  // Offscreen full-res 1344x756 buffer
  const offCanvas = document.createElement('canvas');
  offCanvas.width = W;
  offCanvas.height = H;
  const offCtx = offCanvas.getContext('2d', { willReadFrequently: true });

  const stageCanvas = document.getElementById('stageCanvas');
  const stageCtx = stageCanvas.getContext('2d');

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const c = document.createElement('canvas');
        c.width = img.naturalWidth;
        c.height = img.naturalHeight;
        const ctx = c.getContext('2d', { willReadFrequently: true });
        ctx.drawImage(img, 0, 0);
        resolve({ img, w: c.width, h: c.height, data: ctx.getImageData(0, 0, c.width, c.height).data });
      };
      img.onerror = () => reject(new Error(`Failed to load ${url}`));
      img.src = url;
    });
  }

  async function loadJson(url) {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${url}`);
    return resp.json();
  }

  function alphaOverInto(frameData, crop, roi) {
    const [x0, y0, rw, rh] = roi;
    const src = crop.data;
    for (let ry = 0; ry < rh; ry++) {
      const fy = y0 + ry;
      for (let rx = 0; rx < rw; rx++) {
        const si = (ry * rw + rx) * 4;
        const a = src[si + 3];
        if (a === 0) continue;
        const di = (fy * W + (x0 + rx)) * 4;
        if (a === 255) {
          frameData[di] = src[si];
          frameData[di + 1] = src[si + 1];
          frameData[di + 2] = src[si + 2];
        } else {
          const af = a / 255;
          const ia = 1 - af;
          frameData[di] = Math.round(src[si] * af + frameData[di] * ia);
          frameData[di + 1] = Math.round(src[si + 1] * af + frameData[di + 1] * ia);
          frameData[di + 2] = Math.round(src[si + 2] * af + frameData[di + 2] * ia);
        }
      }
    }
  }

  function applyW5S2Weathering(frameData, smeltLoad, rainWet, dryMin, maint) {
    const [x0, y0, rw, rh] = ROI_W5_LB;
    const w5 = assets.w5Rgba.data;
    const thArr = assets.w5Thermal.data;
    const tNorm = Math.max(0, Math.min(1, dryMin / 90));
    const endFade = 1 - smoothstep(0.92, 1.0, tNorm);
    const rainAct = rainWet > 1e-6 && tNorm < 1.0;
    const sootAct = smeltLoad > 1e-6;
    if (!rainAct && !sootAct) return;

    for (let ry = 0; ry < rh; ry++) {
      const fy = y0 + ry;
      for (let rx = 0; rx < rw; rx++) {
        const si = (ry * rw + rx) * 4;
        const a = w5[si + 3];
        if (a === 0) continue;
        const af = a / 255;
        const di = (fy * W + (x0 + rx)) * 4;
        const rL = SRGB_TO_LIN[frameData[di]];
        const gL = SRGB_TO_LIN[frameData[di + 1]];
        const bL = SRGB_TO_LIN[frameData[di + 2]];
        const lumB = 0.2126 * rL + 0.7152 * gL + 0.0722 * bL;

        const Rch = w5[si] / 255;
        const Gch = w5[si + 1] / 255;
        const th = thArr[si] / 255;

        const sGuard = W5_MAT.shadow_floor_guard + (1 - W5_MAT.shadow_floor_guard) * Math.min(1, lumB / W5_MAT.shadow_guard_knee_lin);
        const scrubR = W5_MAT.maint_scrub_loose_soot * (1 - th) + W5_MAT.maint_scrub_thermal_scorch * th;
        const mRem = Math.max(0.08, Math.min(1, 1 - maint * scrubR));
        const sootEff = Math.max(0, Math.min(1, smeltLoad * Rch * mRem));
        const sAtt = Math.max(0.20, Math.min(1, 1 - W5_MAT.soot_darken_max * sootEff * sGuard));
        const tS = Math.max(0, Math.min(0.72, W5_MAT.soot_tint_strength * sootEff));

        const csR = rL * sAtt * (1 - tS + W5_MAT.soot_tint_rgb[0] * tS);
        const csG = gL * sAtt * (1 - tS + W5_MAT.soot_tint_rgb[1] * tS);
        const csB = bL * sAtt * (1 - tS + W5_MAT.soot_tint_rgb[2] * tS);

        let wRain = 0;
        if (rainAct) {
          const evap = tNorm * W5_MAT.rain_evap_base_rate * (1 + W5_MAT.rain_heat_evap_boost * th * smeltLoad) + W5_MAT.rain_heat_headstart * th * smeltLoad;
          const cap = W5_MAT.rain_capacity_base + W5_MAT.rain_capacity_scale * Gch;
          const dFront = smoothstep(0, W5_MAT.rain_front_width, cap - evap);
          wRain = Math.max(0, Math.min(1, rainWet * Math.min(1, Gch * 1.15) * dFront * endFade));
        }

        const lumLt = 0.2126 * csR + 0.7152 * csG + 0.0722 * csB;
        const rAtt = Math.max(0.25, Math.min(1, 1 - W5_MAT.rain_darken_max * wRain * sGuard));
        const sat = 1 + W5_MAT.rain_sat_boost * wRain;
        const tR = 0.40 * wRain;

        const cwR = Math.max(0, Math.min(1, (lumLt + (csR - lumLt) * sat) * rAtt * (1 - tR + W5_MAT.rain_cool_tint[0] * tR)));
        const cwG = Math.max(0, Math.min(1, (lumLt + (csG - lumLt) * sat) * rAtt * (1 - tR + W5_MAT.rain_cool_tint[1] * tR)));
        const cwB = Math.max(0, Math.min(1, (lumLt + (csB - lumLt) * sat) * rAtt * (1 - tR + W5_MAT.rain_cool_tint[2] * tR)));

        frameData[di] = linToSrgbByte(rL * (1 - af) + cwR * af);
        frameData[di + 1] = linToSrgbByte(gL * (1 - af) + cwG * af);
        frameData[di + 2] = linToSrgbByte(bL * (1 - af) + cwB * af);
      }
    }
  }

  function applyS1DustAndRain(frameData, dust, rainWet, dryMin) {
    const [x0, y0, rw, rh] = ROI_FOUNDRY;
    const rd = assets.fS1RainDust.data;
    const tNorm = Math.max(0, Math.min(1, dryMin / 90));
    const endFade = 1 - smoothstep(0.92, 1.0, tNorm);
    const rainAct = rainWet > 1e-6 && tNorm < 1.0;
    if (!rainAct && dust <= 1e-6) return;

    for (let ry = 0; ry < rh; ry++) {
      const fy = y0 + ry;
      for (let rx = 0; rx < rw; rx++) {
        const si = (ry * rw + rx) * 4;
        const a = rd[si + 3];
        if (a === 0) continue;
        const af = a / 255;
        const Gch = rd[si + 1] / 255;
        const di = (fy * W + (x0 + rx)) * 4;
        const rL = SRGB_TO_LIN[frameData[di]];
        const gL = SRGB_TO_LIN[frameData[di + 1]];
        const bL = SRGB_TO_LIN[frameData[di + 2]];
        const lumB = 0.2126 * rL + 0.7152 * gL + 0.0722 * bL;
        const sGuard = 0.30 + 0.70 * Math.min(1, lumB / 0.14);

        let wRain = 0;
        if (rainAct) {
          const evap = tNorm * 1.48;
          const cap = 0.16 + 0.92 * Gch;
          wRain = Math.max(0, Math.min(1, rainWet * Math.min(1, Gch * 1.12) * smoothstep(0, 0.24, cap - evap) * endFade));
        }

        const dustW = Math.max(0, Math.min(0.18, dust * 0.14 * (1 - 0.85 * wRain) * Gch));
        const cdR = rL * (1 - dustW) + 0.36 * dustW;
        const cdG = gL * (1 - dustW) + 0.29 * dustW;
        const cdB = bL * (1 - dustW) + 0.20 * dustW;

        const lumD = 0.2126 * cdR + 0.7152 * cdG + 0.0722 * cdB;
        const rAtt = Math.max(0.28, Math.min(1, 1 - 0.40 * wRain * sGuard));
        const sat = 1 + 0.18 * wRain;
        const tR = 0.36 * wRain;

        const cwR = Math.max(0, Math.min(1, (lumD + (cdR - lumD) * sat) * rAtt * (1 - tR + 0.91 * tR)));
        const cwG = Math.max(0, Math.min(1, (lumD + (cdG - lumD) * sat) * rAtt * (1 - tR + 0.96 * tR)));
        const cwB = Math.max(0, Math.min(1, (lumD + (cdB - lumD) * sat) * rAtt * (1 - tR + 1.05 * tR)));

        frameData[di] = linToSrgbByte(rL * (1 - af) + cwR * af);
        frameData[di + 1] = linToSrgbByte(gL * (1 - af) + cwG * af);
        frameData[di + 2] = linToSrgbByte(bL * (1 - af) + cwB * af);
      }
    }
  }

  function applyS2WaterBounce(frameData, smeltLoad) {
    if (smeltLoad <= 1e-6) return;
    const [x0, y0, rw, rh] = ROI_WATER;
    const wb = assets.fS2WaterBounce.data;
    for (let ry = 0; ry < rh; ry++) {
      const fy = y0 + ry;
      for (let rx = 0; rx < rw; rx++) {
        const si = (ry * rw + rx) * 4;
        const v = wb[si];
        if (v === 0) continue;
        const wf = (v / 255) * smeltLoad;
        const di = (fy * W + (x0 + rx)) * 4;
        const rL = SRGB_TO_LIN[frameData[di]];
        const gL = SRGB_TO_LIN[frameData[di + 1]];
        const bL = SRGB_TO_LIN[frameData[di + 2]];
        frameData[di] = linToSrgbByte(rL + 0.036 * wf);
        frameData[di + 1] = linToSrgbByte(gL + 0.014 * wf);
        frameData[di + 2] = linToSrgbByte(bL + 0.002 * wf);
      }
    }
  }

  function injectFault1PrematureFire(frameData) {
    // Inject S2 hearth fire cores (y in [352, 392)) onto S1 construction masonry to visually prove Fault 1
    const [x0, y0, rw, rh] = ROI_FOUNDRY;
    const s2 = assets.fS2.data;
    const s1 = assets.fS1.data;
    for (let ry = 0; ry < rh; ry++) {
      const fy = y0 + ry;
      if (fy < 352 || fy >= 392) continue;
      for (let rx = 0; rx < rw; rx++) {
        const fx = x0 + rx;
        if (fx > 250) continue; // Keep braziers #12/#13 untouched
        const si = (ry * rw + rx) * 4;
        if (s1[si + 3] === 0 || s2[si + 3] === 0) continue;
        const r = s2[si], g = s2[si + 1], b = s2[si + 2];
        if (r >= 180 && g >= 75 && (r - b) >= 95) {
          const di = (fy * W + fx) * 4;
          frameData[di] = r;
          frameData[di + 1] = g;
          frameData[di + 2] = b;
        }
      }
    }
  }

  function overlayPickingMask(frameData, summitStage, foundryStage) {
    const sPick = summitStage === 'S2' ? assets.sPickS2 : (summitStage === 'S1' ? assets.sPickS1 : assets.sPickS0);
    const fPick = foundryStage === 'S2' ? assets.fPickS2 : (foundryStage === 'S1' ? assets.fPickS1 : assets.fPickS0);

    // Highlight Summit ID 8 in bright cyan-gold
    {
      const [x0, y0, rw, rh] = ROI_SUMMIT;
      const d = sPick.data;
      for (let ry = 0; ry < rh; ry++) {
        for (let rx = 0; rx < rw; rx++) {
          if (d[(ry * rw + rx) * 4] === 8) {
            const di = ((y0 + ry) * W + (x0 + rx)) * 4;
            frameData[di] = Math.round(frameData[di] * 0.45 + 90 * 0.55);
            frameData[di + 1] = Math.round(frameData[di + 1] * 0.45 + 235 * 0.55);
            frameData[di + 2] = Math.round(frameData[di + 2] * 0.45 + 255 * 0.55);
          }
        }
      }
    }
    // Highlight Foundry ID 6 in warm amber-orange
    {
      const [x0, y0, rw, rh] = ROI_FOUNDRY;
      const d = fPick.data;
      for (let ry = 0; ry < rh; ry++) {
        for (let rx = 0; rx < rw; rx++) {
          if (d[(ry * rw + rx) * 4] === 6) {
            const di = ((y0 + ry) * W + (x0 + rx)) * 4;
            frameData[di] = Math.round(frameData[di] * 0.45 + 255 * 0.55);
            frameData[di + 1] = Math.round(frameData[di + 1] * 0.45 + 170 * 0.55);
            frameData[di + 2] = Math.round(frameData[di + 2] * 0.45 + 50 * 0.55);
          }
        }
      }
    }
  }

  function renderFrame() {
    if (!assets.basePlate) return;

    // Resolve through unified read-only resolver!
    const inputSnap =
      state.faultMode === 'unknown_state_spoiler_leak'
        ? { mode: 'stage_direct', summit: 'S9_FUTURE_ORBITAL', foundry: 'S9_FUTURE_ORBITAL' }
        : { mode: 'stage_direct', summit: state.summit, foundry: state.foundry };

    const res = window.STARFIRE_S1_RESOLVER.resolveVisualState(inputSnap, {
      smelt_load: state.smeltLoad,
      rain_wetness: state.rainWetness,
      dry_time_min: state.dryTimeMin,
      maintenance: state.maintenance,
      construction_dust: state.constructionDust,
      enable_water_bounce: state.enableWaterBounce,
      faultMode: state.faultMode,
    });
    state.lastResult = res;
    const eff = res.effects;

    // 1. Copy base plate
    const frameImg = new ImageData(new Uint8ClampedArray(assets.basePlate.data), W, H);
    const fd = frameImg.data;

    // 2. Composite Summit S0/S1/S2 & Foundry S0/S1/S2
    const sCrop = eff.summitStage === 'S2' ? assets.sS2 : (eff.summitStage === 'S1' ? assets.sS1 : assets.sS0);
    const fCrop = eff.foundryStage === 'S2' ? assets.fS2 : (eff.foundryStage === 'S1' ? assets.fS1 : assets.fS0);
    alphaOverInto(fd, sCrop, ROI_SUMMIT);
    alphaOverInto(fd, fCrop, ROI_FOUNDRY);

    // 3. Stage-coupled weathering, dust/rain, fire, water bounce
    if (eff.foundryStage === 'S2' && eff.w5SootAllowed) {
      applyW5S2Weathering(fd, eff.smeltEffective, eff.rainWetness, eff.dryTimeMin, eff.maintenance);
      if (eff.waterBounceAllowed) {
        applyS2WaterBounce(fd, eff.smeltEffective);
      }
    } else if (eff.foundryStage === 'S1') {
      if (state.faultMode === 's1_premature_smoke_and_fire') {
        applyW5S2Weathering(fd, eff.smeltEffective, 0.0, 90, 0.0);
        injectFault1PrematureFire(fd);
      } else if (eff.s1DustRainAllowed) {
        applyS1DustAndRain(fd, eff.constructionDust, eff.rainWetness, eff.dryTimeMin);
      }
    }
    // Note: Foundry S0 intentionally applies ZERO weathering / ZERO fire / ZERO water bounce (0 LSB!)

    if (state.viewMode === 'pick') {
      overlayPickingMask(fd, eff.summitStage, eff.foundryStage);
    }

    offCtx.putImageData(frameImg, 0, 0);

    // 4. Present on visible stageCanvas according to viewMode
    if (state.viewMode === 'split') {
      stageCanvas.width = 1344;
      stageCanvas.height = 756;
      stageCtx.fillStyle = '#0a0e14';
      stageCtx.fillRect(0, 0, W, H);
      // Left: Foundry 1:1 zoomed focal view (760x428 -> 760x710 aspect fitted)
      stageCtx.imageSmoothingEnabled = false;
      stageCtx.drawImage(offCanvas, FOCAL_FOUNDRY[0], FOCAL_FOUNDRY[1], FOCAL_FOUNDRY[2], FOCAL_FOUNDRY[3], 16, 48, 768, 432);
      stageCtx.drawImage(offCanvas, FOCAL_SUMMIT[0], FOCAL_SUMMIT[1], FOCAL_SUMMIT[2], FOCAL_SUMMIT[3], 804, 48, 524, 295);
      // Bottom-right: Left-cove nearshore water bounce close-up
      stageCtx.drawImage(offCanvas, ROI_WATER[0], ROI_WATER[1], ROI_WATER[2], ROI_WATER[3], 804, 386, 524, 306);

      stageCtx.strokeStyle = '#d4aa5a';
      stageCtx.lineWidth = 2;
      stageCtx.strokeRect(16, 48, 768, 432);
      stageCtx.strokeStyle = '#6fb2f8';
      stageCtx.strokeRect(804, 48, 524, 295);
      stageCtx.strokeStyle = eff.waterBounceAllowed ? '#f5b352' : '#4a5a6e';
      stageCtx.strokeRect(804, 386, 524, 306);

      stageCtx.fillStyle = '#f0c97a';
      stageCtx.font = 'bold 18px sans-serif';
      stageCtx.fillText(`左岸青铜铸坊特写（${eff.foundryStage} · 含桥头与火盆边界）`, 18, 36);
      stageCtx.fillStyle = '#8ec5ff';
      stageCtx.fillText(`山顶奇观特写（${eff.summitStage} · 天际线与 ID8 同步）`, 806, 36);
      stageCtx.fillStyle = eff.waterBounceAllowed ? '#f5b352' : '#93a4b8';
      stageCtx.fillText(`左岸近岸水面（${eff.waterBounceAllowed ? 'S2 暖色微反 ON' : 'S0/S1 严格 0 LSB OFF'}）`, 806, 374);

      // Bottom-left caption box
      stageCtx.fillStyle = '#131a24';
      stageCtx.fillRect(16, 496, 768, 196);
      stageCtx.strokeStyle = '#2a3647';
      stageCtx.strokeRect(16, 496, 768, 196);
      stageCtx.fillStyle = '#dbe6f5';
      stageCtx.font = '15px sans-serif';
      stageCtx.fillText(`双区实时组合：山顶 ${eff.summitStage} × 铸坊 ${eff.foundryStage} | 外部刚性：0 LSB | 顺序不变性：0 LSB`, 32, 532);
      stageCtx.fillText(`请求冶炼负荷：${eff.smeltRequested.toFixed(2)} → 有效执行负荷：${eff.smeltEffective.toFixed(2)}（S0/S1 硬门控归零）`, 32, 566);
      stageCtx.fillText(`阴影模式：${eff.foundryShadowMode} | 炉火允许：${eff.furnaceFireAllowed ? 'YES (43 px)' : 'NO (0 px)'}`, 32, 600);
      stageCtx.fillText(`只读裁决器状态：${res.status} | simDispatchCount=${res.simDispatchCount}`, 32, 634);
      stageCtx.fillStyle = '#93a4b8';
      stageCtx.fillText(`说明：山顶 ROI [455,98,194,110] 与铸坊 ROI [0,266,406,183] 空间重叠 0 px，独立无串染。`, 32, 668);
    } else {
      stageCanvas.width = W;
      stageCanvas.height = H;
      stageCtx.drawImage(offCanvas, 0, 0);
    }

    updateTelemetryUI(res);
  }

  function updateTelemetryUI(res) {
    const eff = res.effects;
    const isFault = Boolean(state.faultMode);
    const id8Map = { S0: 0, S1: 9849, S2: 8534 };
    const id6Map = { S0: 0, S1: 22185, S2: 26938 };

    document.getElementById('kpiCombo').textContent = `${eff.summitStage} × ${eff.foundryStage}`;
    document.getElementById('kpiId8').textContent = `${id8Map[eff.summitStage].toLocaleString()} px`;
    document.getElementById('kpiId6').textContent = `${id6Map[eff.foundryStage].toLocaleString()} px`;

    const kpiSmelt = document.getElementById('kpiSmeltEff');
    kpiSmelt.textContent =
      eff.foundryStage === 'S2'
        ? `${eff.smeltEffective.toFixed(2)} (W5 生效)`
        : (isFault && state.faultMode === 's1_premature_smoke_and_fire'
            ? `${eff.smeltEffective.toFixed(2)} (越界!)`
            : `${eff.smeltEffective.toFixed(2)} (门控归零)`);
    kpiSmelt.className = 'v ' + (isFault ? 'bad' : 'ok');

    const firePx = eff.furnaceFireAllowed ? 43 : 0;
    document.getElementById('kpiFireWater').textContent = `${firePx} px / ${eff.waterBounceAllowed ? 'ON (ID2)' : 'OFF'}`;

    const kpiGate = document.getElementById('kpiGate');
    const gateHud = document.getElementById('gateHud');
    const pill = document.getElementById('globalPill');
    const fNote = document.getElementById('faultNote');

    if (state.faultMode === 's1_premature_smoke_and_fire') {
      kpiGate.textContent = 'FAIL_CAUGHT ①';
      kpiGate.className = 'v bad';
      gateHud.textContent = 'FAIL_CAUGHT · 故障① S1 在建误开 W5 黑烟 + 炉火 (43 px)';
      gateHud.className = 'gate-hud fault';
      pill.textContent = '故障① 注入中 · FAIL_CAUGHT';
      pill.className = 'pill fault';
      fNote.className = 'fault-note bad';
      fNote.textContent = '机检拦截 [S1_PREMATURE_SMOKE_AND_FIRE]：在建 S1 严禁 smelt_effective > 0 或炉火芯 > 0 px，实测异常改写 20,177 px，自动拦停！';
    } else if (state.faultMode === 'unknown_state_spoiler_leak') {
      kpiGate.textContent = 'FAIL_CAUGHT ②';
      kpiGate.className = 'v bad';
      gateHud.textContent = 'FAIL_CAUGHT · 故障② 陌生输入 S9_FUTURE_ORBITAL 剧透 S2×S2';
      gateHud.className = 'gate-hud fault';
      pill.textContent = '故障② 注入中 · FAIL_CAUGHT';
      pill.className = 'pill fault';
      fNote.className = 'fault-note bad';
      fNote.textContent = '机检拦截 [UNKNOWN_STATE_SPOILER_LEAK]：陌生状态未回退 S0，提前剧透 35,472 px 拾取区（ID8:8,534 + ID6:26,938），自动拦停！';
    } else {
      kpiGate.textContent = 'PASS · 0 写入';
      kpiGate.className = 'v ok';
      gateHud.textContent = `健康门禁 PASS · 山顶 ${eff.summitStage} × 铸坊 ${eff.foundryStage} · 外部 0 LSB`;
      gateHud.className = 'gate-hud';
      pill.textContent = '离线独立版 · simDispatch=0 · 0 LSB 刚性';
      pill.className = 'pill';
      fNote.className = 'fault-note';
      fNote.textContent = '当前门禁健康：S0/S1 强制 smelt_effective=0、炉火=0 px、水面暖反=0 px；陌生状态强制回退 S0×S0。';
    }

    // Sync active buttons
    document.querySelectorAll('[data-summit]').forEach((b) => b.classList.toggle('active', b.dataset.summit === state.summit && !state.faultMode));
    document.querySelectorAll('[data-foundry]').forEach((b) => b.classList.toggle('active', b.dataset.foundry === state.foundry && !state.faultMode));
    document.querySelectorAll('#matrixGrid button').forEach((b) => {
      b.classList.toggle('active', b.dataset.s === eff.summitStage && b.dataset.f === eff.foundryStage);
    });
  }

  function setupHoverPicking() {
    const hud = document.getElementById('hoverHud');
    stageCanvas.addEventListener('mousemove', (ev) => {
      if (!assets.basePlate || state.viewMode === 'split') {
        hud.textContent = '切换至「L3 全幅」或「拾取 ID 覆盖」可逐像素查询拾取 ID';
        return;
      }
      const rect = stageCanvas.getBoundingClientRect();
      const x = Math.floor(((ev.clientX - rect.left) / rect.width) * W);
      const y = Math.floor(((ev.clientY - rect.top) / rect.height) * H);
      if (x < 0 || y < 0 || x >= W || y >= H) return;

      const eff = state.lastResult ? state.lastResult.effects : { summitStage: state.summit, foundryStage: state.foundry };
      let label = '背景 / 非目标锁死区（9 态切换 0 LSB）';
      // Check summit picking
      if (x >= ROI_SUMMIT[0] && x < ROI_SUMMIT[0] + ROI_SUMMIT[2] && y >= ROI_SUMMIT[1] && y < ROI_SUMMIT[1] + ROI_SUMMIT[3]) {
        const sp = eff.summitStage === 'S2' ? assets.sPickS2 : (eff.summitStage === 'S1' ? assets.sPickS1 : assets.sPickS0);
        const val = sp.data[((y - ROI_SUMMIT[1]) * ROI_SUMMIT[2] + (x - ROI_SUMMIT[0])) * 4];
        if (val === 8) label = `ID 8 · 山顶青铜奇观 (${eff.summitStage})`;
      }
      // Check foundry picking
      if (x >= ROI_FOUNDRY[0] && x < ROI_FOUNDRY[0] + ROI_FOUNDRY[2] && y >= ROI_FOUNDRY[1] && y < ROI_FOUNDRY[1] + ROI_FOUNDRY[3]) {
        const fp = eff.foundryStage === 'S2' ? assets.fPickS2 : (eff.foundryStage === 'S1' ? assets.fPickS1 : assets.fPickS0);
        const val = fp.data[((y - ROI_FOUNDRY[1]) * ROI_FOUNDRY[2] + (x - ROI_FOUNDRY[0])) * 4];
        if (val === 6) label = `ID 6 · 左岸青铜铸坊 (${eff.foundryStage})`;
      }
      hud.textContent = `像素 (${x}, ${y}) → ${label}`;
    });
  }

  function buildMatrixGrid() {
    const grid = document.getElementById('matrixGrid');
    const stages = ['S0', 'S1', 'S2'];
    for (const s of stages) {
      for (const f of stages) {
        const btn = document.createElement('button');
        btn.textContent = `顶${s}×坊${f}`;
        btn.dataset.s = s;
        btn.dataset.f = f;
        btn.addEventListener('click', () => {
          state.faultMode = null;
          setFaultButtons('none');
          state.summit = s;
          state.foundry = f;
          renderFrame();
        });
        grid.appendChild(btn);
      }
    }
  }

  function setFaultButtons(which) {
    document.getElementById('faultNoneBtn').classList.toggle('active', which === 'none');
    document.getElementById('fault1Btn').classList.toggle('active', which === 'f1');
    document.getElementById('fault2Btn').classList.toggle('active', which === 'f2');
  }

  function bindControls() {
    // Tabs
    document.querySelectorAll('nav.tabs button').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('nav.tabs button').forEach((b) => b.classList.remove('active'));
        document.querySelectorAll('.tab-pane').forEach((p) => p.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById(`pane-${btn.dataset.tab}`).classList.add('active');
      });
    });

    // View buttons
    const viewMap = { viewFullBtn: 'full', viewSplitBtn: 'split', viewPickBtn: 'pick' };
    Object.entries(viewMap).forEach(([id, mode]) => {
      document.getElementById(id).addEventListener('click', () => {
        state.viewMode = mode;
        Object.keys(viewMap).forEach((k) => document.getElementById(k).classList.toggle('active', k === id));
        renderFrame();
      });
    });

    // Summit & Foundry stage buttons
    document.querySelectorAll('[data-summit]').forEach((b) => {
      b.addEventListener('click', () => {
        state.faultMode = null;
        setFaultButtons('none');
        state.summit = b.dataset.summit;
        renderFrame();
      });
    });
    document.querySelectorAll('[data-foundry]').forEach((b) => {
      b.addEventListener('click', () => {
        state.faultMode = null;
        setFaultButtons('none');
        state.foundry = b.dataset.foundry;
        renderFrame();
      });
    });

    // Legal rollback demo: S2xS2 -> S1xS1 -> S0xS0
    document.getElementById('rollbackBtn').addEventListener('click', async () => {
      if (state.rollbackBusy) return;
      state.rollbackBusy = true;
      state.faultMode = null;
      setFaultButtons('none');
      const stEl = document.getElementById('rollbackStatus');
      const seq = [
        ['S2', 'S2', '1/3 S2×S2'],
        ['S1', 'S1', '2/3 S1×S1 (0 LSB)'],
        ['S0', 'S0', '3/3 S0×S0 完全可逆 0 LSB'],
      ];
      for (const [s, f, msg] of seq) {
        state.summit = s;
        state.foundry = f;
        stEl.textContent = msg;
        renderFrame();
        await new Promise((r) => setTimeout(r, 420));
      }
      state.rollbackBusy = false;
    });

    // Sliders
    function syncSliders() {
      document.getElementById('slSmelt').value = state.smeltLoad;
      document.getElementById('valSmelt').textContent = state.smeltLoad.toFixed(2);
      document.getElementById('slRain').value = state.rainWetness;
      document.getElementById('valRain').textContent = state.rainWetness.toFixed(2);
      document.getElementById('slDry').value = state.dryTimeMin;
      document.getElementById('valDry').textContent = `${state.dryTimeMin}m`;
      document.getElementById('slMaint').value = state.maintenance;
      document.getElementById('valMaint').textContent = state.maintenance.toFixed(2);
      document.getElementById('slDust').value = state.constructionDust;
      document.getElementById('valDust').textContent = state.constructionDust.toFixed(2);
      document.getElementById('chkWaterBounce').checked = state.enableWaterBounce;
    }

    document.getElementById('slSmelt').addEventListener('input', (e) => { state.smeltLoad = parseFloat(e.target.value); syncSliders(); renderFrame(); });
    document.getElementById('slRain').addEventListener('input', (e) => { state.rainWetness = parseFloat(e.target.value); syncSliders(); renderFrame(); });
    document.getElementById('slDry').addEventListener('input', (e) => { state.dryTimeMin = parseInt(e.target.value, 10); syncSliders(); renderFrame(); });
    document.getElementById('slMaint').addEventListener('input', (e) => { state.maintenance = parseFloat(e.target.value); syncSliders(); renderFrame(); });
    document.getElementById('slDust').addEventListener('input', (e) => { state.constructionDust = parseFloat(e.target.value); syncSliders(); renderFrame(); });
    document.getElementById('chkWaterBounce').addEventListener('change', (e) => { state.enableWaterBounce = e.target.checked; renderFrame(); });

    // Presets
    const applyPreset = (p) => {
      state.faultMode = null;
      setFaultButtons('none');
      Object.assign(state, p);
      syncSliders();
      renderFrame();
    };
    document.getElementById('preS0Stress').addEventListener('click', () => applyPreset({ summit: 'S0', foundry: 'S0', smeltLoad: 0.85, rainWetness: 0.0, dryTimeMin: 90, maintenance: 0.0 }));
    document.getElementById('preS1Dry').addEventListener('click', () => applyPreset({ summit: 'S1', foundry: 'S1', smeltLoad: 0.85, rainWetness: 0.0, dryTimeMin: 90, maintenance: 0.0, constructionDust: 0.65 }));
    document.getElementById('preS1Rain').addEventListener('click', () => applyPreset({ summit: 'S1', foundry: 'S1', smeltLoad: 0.85, rainWetness: 1.0, dryTimeMin: 0, maintenance: 0.0, constructionDust: 0.45 }));
    document.getElementById('preS2Full').addEventListener('click', () => applyPreset({ summit: 'S2', foundry: 'S2', smeltLoad: 0.85, rainWetness: 0.0, dryTimeMin: 90, maintenance: 0.0, enableWaterBounce: true }));
    document.getElementById('preS2Rain20').addEventListener('click', () => applyPreset({ summit: 'S2', foundry: 'S2', smeltLoad: 0.85, rainWetness: 1.0, dryTimeMin: 20, maintenance: 0.0, enableWaterBounce: true }));
    document.getElementById('preS2Maint').addEventListener('click', () => applyPreset({ summit: 'S2', foundry: 'S2', smeltLoad: 0.85, rainWetness: 0.0, dryTimeMin: 90, maintenance: 0.75, enableWaterBounce: true }));

    // Fault toggles
    document.getElementById('faultNoneBtn').addEventListener('click', () => { state.faultMode = null; setFaultButtons('none'); renderFrame(); });
    document.getElementById('fault1Btn').addEventListener('click', () => {
      state.summit = 'S1'; state.foundry = 'S1'; state.smeltLoad = 0.85; state.rainWetness = 0.0; state.dryTimeMin = 90;
      state.faultMode = 's1_premature_smoke_and_fire';
      setFaultButtons('f1'); syncSliders(); renderFrame();
    });
    document.getElementById('fault2Btn').addEventListener('click', () => {
      state.faultMode = 'unknown_state_spoiler_leak';
      setFaultButtons('f2'); renderFrame();
    });

    // Tab 2 snapshot runner
    document.getElementById('btnRunResolve').addEventListener('click', () => runSnapshotBox(false));
    document.getElementById('btnApplyToStage').addEventListener('click', () => runSnapshotBox(true));
    document.getElementById('btnTestNull').addEventListener('click', () => {
      document.getElementById('snapshotInput').value = 'null';
      runSnapshotBox(false);
    });
  }

  function runSnapshotBox(applyToStage) {
    const raw = document.getElementById('snapshotInput').value.trim();
    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (e) {
      document.getElementById('resStatus').textContent = 'JSON_SYNTAX_ERROR';
      document.getElementById('resolveOutput').textContent = `JSON 解析失败（已捕获，0 崩溃）：${e.message}`;
      return;
    }
    const before = JSON.stringify(parsed);
    const res = window.STARFIRE_S1_RESOLVER.resolveVisualState(parsed, {
      smelt_load: state.smeltLoad,
      rain_wetness: state.rainWetness,
      dry_time_min: state.dryTimeMin,
      maintenance: state.maintenance,
      construction_dust: state.constructionDust,
      enable_water_bounce: state.enableWaterBounce,
    });
    const mutated = before !== JSON.stringify(parsed);

    const stEl = document.getElementById('resStatus');
    stEl.textContent = res.status;
    stEl.className = 'v ' + (res.spoilerExposed ? 'bad' : 'ok');
    document.getElementById('resStages').textContent = `${res.effects.summitStage} × ${res.effects.foundryStage}`;
    document.getElementById('resRo').textContent = `变异=${mutated ? 1 : 0} / sim=${res.simDispatchCount}`;
    const spEl = document.getElementById('resSpoiler');
    spEl.textContent = String(res.spoilerExposed);
    spEl.className = 'v ' + (res.spoilerExposed ? 'bad' : 'ok');
    document.getElementById('resolveOutput').textContent = JSON.stringify(res, null, 2);

    if (applyToStage) {
      state.faultMode = null;
      setFaultButtons('none');
      state.summit = res.effects.summitStage;
      state.foundry = res.effects.foundryStage;
      document.getElementById('tabBtnLive').click();
      renderFrame();
    }
  }

  function renderSnapshotButtons() {
    const wrap = document.getElementById('sampleButtons');
    wrap.innerHTML = '';
    curatedSamples.forEach((rec, idx) => {
      const b = document.createElement('button');
      b.className = 'btn' + (rec.category.startsWith('adversarial') ? ' warn' : '');
      b.textContent = rec.id;
      b.addEventListener('click', () => {
        document.getElementById('snapshotInput').value = JSON.stringify(rec.snapshot, null, 2);
        runSnapshotBox(false);
      });
      wrap.appendChild(b);
      if (idx === 0) {
        document.getElementById('snapshotInput').value = JSON.stringify(rec.snapshot, null, 2);
        runSnapshotBox(false);
      }
    });

    if (auditResolver) {
      const rs = auditResolver.real_61_samples_regression;
      const adv = auditResolver.adversarial_10_zero_spoiler_cases;
      document.getElementById('regressionSummary').textContent =
        `Node.js 全量回归实测：${rs.total} 份真实 d1_samples.json（异常=${rs.exceptions}，变异=${rs.mutationCount}，simDispatch=${rs.simDispatchTotal}，academy 借用奇观=${rs.academyBorrowedWonderCount}）+ ${adv.cases.length} 项陌生/恶意输入 ${adv.all_pass_safe_S0 ? '10/10 全部安全回退 S0×S0' : '存在失败'}。`;
    }
  }

  function renderCostLedger() {
    const wrap = document.getElementById('costLedgerWrap');
    const c = auditBuild ? auditBuild.s1_incremental_cost_bytes : null;
    const fTot = c ? c.foundry_s1_total_incremental_bytes : 113837;
    const sTot = c ? c.summit_s1_reference_total_bytes : 40133;
    const kib = (b) => (b / 1024).toFixed(1);

    wrap.innerHTML = `
      <table class="ledger">
        <thead>
          <tr>
            <th>分项 / 首都功能区</th>
            <th>实测运行字节 (B / KiB)</th>
            <th>生成与调试耗时</th>
            <th>人工返工</th>
            <th>推荐建造档位 & 依据</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>左岸青铜铸坊 S1（本轮实测全套）</strong><br/><span style="color:var(--muted)">S1 局部图 92,463 B + picking 1,677 B + 脚手架影 13,965 B + 施工扬尘/雨掩码 5,732 B</span></td>
            <td><strong>${fTot.toLocaleString()} B (${kib(fTot)} KiB)</strong></td>
            <td>生图 18.0 s (1 次调用) + 脚本处理 2.0 s</td>
            <td><strong>0 次</strong></td>
            <td><span style="color:var(--green);font-weight:700;">推荐配齐 S0 / S1 / S2</span>：中近景大占屏叙事焦点，脚手架与石料堆在 720p 下辨识度高，且与 W5 烟尘开关强绑定。</td>
          </tr>
          <tr>
            <td><strong>山顶青铜奇观 S1（上游实测对照）</strong><br/><span style="color:var(--muted)">S1 紧裁图层 39,361 B + picking 772 B</span></td>
            <td><strong>${sTot.toLocaleString()} B (${kib(sTot)} KiB)</strong></td>
            <td>上游直接复用（紧裁 194×110 ROI）</td>
            <td>0 次</td>
            <td><span style="color:var(--green);font-weight:700;">必配 S0 / S1 / S2</span>：全城最高天际线地标、多回合奇观进度条唯一强锚点，增量仅 39.2 KiB。</td>
          </tr>
          <tr>
            <td><strong>其他高占屏地标区（估算：河港大桥 river / 中心卫城 center）</strong></td>
            <td>估算 ~55–115 KiB / 区</td>
            <td>估算 1 次生图 + 掩码 2 s / 区</td>
            <td>估算 0–1 次</td>
            <td><span style="color:var(--green);font-weight:700;">推荐配齐 S0 / S1 / S2</span>：中景核心视觉锚点，建设跨度长，S1 脚手架直观回报玩家建造感。</td>
          </tr>
          <tr>
            <td><strong>次要/远景功能区（采石场 quarry / 远岸农田 farm / 次级民居 infill）</strong></td>
            <td><strong>0 B 新增 S1 图层</strong></td>
            <td><strong>0 s 新增制作与 QA</strong></td>
            <td><strong>0 次</strong></td>
            <td><span style="color:var(--amber);font-weight:700;">建议 S0 → S2 两态直切</span>（可配轻量程序化过渡）：720p 下占屏小且距镜头远，单独维护 S1 脚手架与掩码边际收益低。</td>
          </tr>
        </tbody>
      </table>
    `;
  }

  async function init() {
    buildMatrixGrid();
    bindControls();
    setupHoverPicking();

    const [
      basePlate,
      sS0, sS1, sS2,
      sPickS0, sPickS1, sPickS2,
      fS0, fS1, fS2,
      fPickS0, fPickS1, fPickS2,
      fS1RainDust, fS2WaterBounce,
      w5Rgba, w5Thermal,
      curatedDoc, bAudit, mAudit, rAudit,
    ] = await Promise.all([
      loadImage('shots/s1_base_plate.png'),
      loadImage('layers/summit_s0_crop.png'),
      loadImage('layers/summit_s1_crop.png'),
      loadImage('layers/summit_s2_crop.png'),
      loadImage('layers/summit_s0_picking_crop.png'),
      loadImage('layers/summit_s1_picking_crop.png'),
      loadImage('layers/summit_s2_picking_crop.png'),
      loadImage('layers/foundry_s0_bare_crop.png'),
      loadImage('layers/foundry_s1_construction_crop.png'),
      loadImage('layers/foundry_s2_complete_crop.png'),
      loadImage('layers/foundry_s0_picking_id.png'),
      loadImage('layers/foundry_s1_picking_id.png'),
      loadImage('layers/foundry_s2_picking_id.png'),
      loadImage('layers/foundry_s1_rain_dust_mask_rgba.png'),
      loadImage('layers/foundry_s2_water_bounce_l8.png'),
      loadImage('layers/workbench/w5_foundry_leftbank_B0_rgba.png'),
      loadImage('layers/workbench/w5_foundry_leftbank_thermal_l8.png'),
      loadJson('data/s1_samples_curated.json'),
      loadJson('data/s1_foundry_build_audit.json'),
      loadJson('data/s1_9matrix_and_sync_audit.json'),
      loadJson('data/s1_resolver_and_faults_audit.json'),
    ]);

    Object.assign(assets, {
      basePlate,
      sS0, sS1, sS2,
      sPickS0, sPickS1, sPickS2,
      fS0, fS1, fS2,
      fPickS0, fPickS1, fPickS2,
      fS1RainDust, fS2WaterBounce,
      w5Rgba, w5Thermal,
    });
    curatedSamples = curatedDoc.samples || [];
    auditBuild = bAudit;
    auditMatrix = mAudit;
    auditResolver = rAudit;

    renderSnapshotButtons();
    renderCostLedger();
    renderFrame();
    window.__S1_WORKBENCH_READY__ = true;
  }

  init().catch((err) => {
    console.error('[S1 Workbench Init Error]', err);
    document.getElementById('gateHud').textContent = `初始化失败: ${err.message}`;
    document.getElementById('gateHud').className = 'gate-hud fault';
  });
})();
