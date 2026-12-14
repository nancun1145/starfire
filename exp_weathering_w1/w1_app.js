/* W1 Interactive Linear-Light Weathering Workbench (Exact parity with verify_weathering_w1.py) */
(() => {
  "use strict";

  // Precomputed exact 256-entry sRGB -> Linear LUT & 4096-entry Linear -> sRGB LUT for sub-2ms ROI compositing
  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const x = i / 255.0;
    SRGB_TO_LIN[i] = x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
  }
  const LIN_LUT_N = 4096;
  const LIN_TO_SRGB_U8 = new Uint8Array(LIN_LUT_N + 1);
  for (let i = 0; i <= LIN_LUT_N; i++) {
    const x = i / LIN_LUT_N;
    const s = x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1.0 / 2.4) - 0.055;
    LIN_TO_SRGB_U8[i] = Math.max(0, Math.min(255, Math.round(s * 255.0)));
  }
  function linToU8(v) {
    if (v <= 0) return 0;
    if (v >= 1) return 255;
    return LIN_TO_SRGB_U8[(v * LIN_LUT_N + 0.5) | 0];
  }
  function clamp01(v) {
    return v < 0 ? 0 : v > 1 ? 1 : v;
  }

  const state = {
    mode: "C",          // 'A' | 'B' | 'C'
    view: "full",       // 'full' | 'closeup' | 'mask' | 'diff'
    zoom: 2,
    maskChannel: "G",
    diffMode: "CB",
    enabled: true,
    presetId: "S3_drying",
    rain: 1.0,
    dryTimeMin: 48.0,
    grime: 0.85,
    maintenance: 0.0,
    playing: false,
    speed: 1.0,
    playSec: 0.0,
    uiHidden: false,
  };

  let spec = null;
  let presetsDoc = null;
  let fullPlateCanvas = null;
  let fullPlateCtx = null;
  let baseRoiData = null;
  let maskData = null;
  let auxData = null;
  let protData = null;
  let archVoidData = null;
  let faultMaskData = null;
  let roiRect = [548, 356, 192, 256];
  let lastRenderTelemetry = {};

  // Reusable ROI buffers
  let roiOutC = null;
  let roiOutB = null;
  let roiOutFault = null;
  let roiLinBase = null;
  let roiLinC = null;

  const canvas = document.getElementById("viewport");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error(`Failed to load ${url}`));
      img.src = url;
    });
  }

  function imgToImageData(img) {
    const c = document.createElement("canvas");
    c.width = img.naturalWidth || img.width;
    c.height = img.naturalHeight || img.height;
    const g = c.getContext("2d");
    g.drawImage(img, 0, 0);
    return g.getImageData(0, 0, c.width, c.height);
  }

  function colorizePalette(valU8, palette) {
    const t = valU8 / 255.0;
    let r = t, g = t, b = t;
    if (palette === "amber") {
      r = clamp01(t * 1.45);
      g = clamp01((t - 0.15) * 1.15);
      b = clamp01((t - 0.55) * 1.1);
    } else if (palette === "cyan") {
      r = clamp01((t - 0.55) * 1.4);
      g = clamp01(t * 1.2);
      b = t > 0.005 ? clamp01(0.12 + t * 0.88) : 0;
    } else if (palette === "magenta") {
      r = clamp01(t * 1.35);
      g = clamp01((t - 0.6) * 1.5);
      b = clamp01(t * 1.1);
    } else if (palette === "emerald") {
      r = clamp01((t - 0.55) * 1.3);
      g = clamp01(t * 1.25);
      b = clamp01(t * 0.65);
    } else if (palette === "violet") {
      r = clamp01(t * 0.95);
      g = clamp01((t - 0.45) * 1.2);
      b = clamp01(t * 1.35);
    }
    return [(r * 255 + 0.5) | 0, (g * 255 + 0.5) | 0, (b * 255 + 0.5) | 0];
  }

  function computeROIWithMask(activeMaskRGBA, outTargetU8, computeBToo) {
    const [x0, y0, w, h] = roiRect;
    const N = w * h;
    const base = baseRoiData.data;
    const mask = activeMaskRGBA.data;
    const aux = auxData.data;
    const prot = protData.data;
    const arch = archVoidData.data;

    if (!state.enabled) {
      outTargetU8.set(base);
      if (computeBToo) roiOutB.set(base);
      return {
        meanDeltaC: 0.0,
        meanDeltaB: 0.0,
        errBC: 0.0,
        protChanged: 0,
        archLeaked: 0,
      };
    }

    const rain = clamp01(state.rain);
    const tNorm = clamp01(state.dryTimeMin / 90.0);
    const grime = clamp01(state.grime);
    const maint = clamp01(state.maintenance);

    let aSum = 0.0;
    let baseLumaSum = 0.0;
    let cLumaSum = 0.0;
    let numR = 0.0, numG = 0.0, numB = 0.0;
    let denR = 0.0, denG = 0.0, denB = 0.0;
    let protChanged = 0;
    let archLeaked = 0;

    for (let i = 0; i < N; i++) {
      const p4 = i << 2;
      const aU8 = mask[p4 + 3];
      const br = base[p4], bg = base[p4 + 1], bb = base[p4 + 2];

      if (aU8 === 0) {
        outTargetU8[p4] = br;
        outTargetU8[p4 + 1] = bg;
        outTargetU8[p4 + 2] = bb;
        outTargetU8[p4 + 3] = 255;
        continue;
      }

      const A = aU8 / 255.0;
      const R = mask[p4] / 255.0;
      const G = mask[p4 + 1] / 255.0;
      const cap = aux[p4] / 255.0;
      const ret = aux[p4 + 1] / 255.0;
      const cln = aux[p4 + 2] / 255.0;

      const drySpeed = 4.6 * (1.0 - ret) + 0.52 * ret;
      const wRain = rain * G * Math.exp(-tNorm * drySpeed);
      const wTide = cap * (0.26 * grime * (1.0 - 0.20 * maint));
      const wCapRain = cap * rain * (0.35 + 0.65 * Math.exp(-tNorm * 0.40));
      const W = clamp01(Math.max(wRain, wTide, wCapRain));
      const D = clamp01(grime * R * (1.0 - maint * 0.84 * cln));

      const lr = SRGB_TO_LIN[br];
      const lg = SRGB_TO_LIN[bg];
      const lb = SRGB_TO_LIN[bb];
      const p3 = i * 3;
      roiLinBase[p3] = lr;
      roiLinBase[p3 + 1] = lg;
      roiLinBase[p3 + 2] = lb;

      const capMix = clamp01(cap * 1.4);
      const gtr = 0.36 * (1.0 - capMix) + 0.27 * capMix;
      const gtg = 0.31 * (1.0 - capMix) + 0.33 * capMix;
      const gtb = 0.24 * (1.0 - capMix) + 0.22 * capMix;

      const dMix = D * 0.72;
      const cr = lr * (1.0 - dMix + dMix * gtr);
      const cg = lg * (1.0 - dMix + dMix * gtg);
      const cb = lb * (1.0 - dMix + dMix * gtb);

      const lumC = 0.2126 * cr + 0.7152 * cg + 0.0722 * cb;
      const sGuard = 0.65 + 0.35 * clamp01(lumC / 0.12);
      const wAtten = Math.max(0.15, 1.0 - 0.52 * W * sGuard);
      const sat = 1.0 + 0.22 * W;
      const wt = W * 0.7;
      const wtr = 1.0 - wt + wt * 0.94;
      const wtg = 1.0 - wt + wt * 0.97;
      const wtb = 1.0 - wt + wt * 1.03;

      const cwr = clamp01((lumC + (cr - lumC) * sat) * wAtten * wtr);
      const cwg = clamp01((lumC + (cg - lumC) * sat) * wAtten * wtg);
      const cwb = clamp01((lumC + (cb - lumC) * sat) * wAtten * wtb);

      const orLin = lr * (1.0 - A) + cwr * A;
      const ogLin = lg * (1.0 - A) + cwg * A;
      const obLin = lb * (1.0 - A) + cwb * A;

      const orU8 = linToU8(orLin);
      const ogU8 = linToU8(ogLin);
      const obU8 = linToU8(obLin);
      outTargetU8[p4] = orU8;
      outTargetU8[p4 + 1] = ogU8;
      outTargetU8[p4 + 2] = obU8;
      outTargetU8[p4 + 3] = 255;

      if (prot[p4] > 0 && (orU8 !== br || ogU8 !== bg || obU8 !== bb)) protChanged++;
      if (arch[p4] > 0 && (orU8 !== br || ogU8 !== bg || obU8 !== bb)) archLeaked++;

      aSum += A;
      baseLumaSum += (0.2126 * br + 0.7152 * bg + 0.0722 * bb) * A;
      cLumaSum += (0.2126 * orU8 + 0.7152 * ogU8 + 0.0722 * obU8) * A;
      numR += cwr * A; numG += cwg * A; numB += cwb * A;
      denR += lr * A;  denG += lg * A;  denB += lb * A;
    }

    const meanBase = baseLumaSum / Math.max(aSum, 1e-6);
    const meanC = cLumaSum / Math.max(aSum, 1e-6);
    let meanB = meanC;

    if (computeBToo) {
      const rR = Math.max(0.15, Math.min(1.5, numR / Math.max(denR, 1e-6)));
      const rG = Math.max(0.15, Math.min(1.5, numG / Math.max(denG, 1e-6)));
      const rB = Math.max(0.15, Math.min(1.5, numB / Math.max(denB, 1e-6)));

      let k = 1.0;
      for (let iter = 0; iter < 4; iter++) {
        let bLumaSum = 0.0;
        for (let i = 0; i < N; i++) {
          const p4 = i << 2;
          const aU8 = mask[p4 + 3];
          if (aU8 === 0) continue;
          const A = aU8 / 255.0;
          const p3 = i * 3;
          const lr = roiLinBase[p3], lg = roiLinBase[p3 + 1], lb = roiLinBase[p3 + 2];
          const brU = linToU8(lr * (1.0 - A) + clamp01(lr * rR * k) * A);
          const bgU = linToU8(lg * (1.0 - A) + clamp01(lg * rG * k) * A);
          const bbU = linToU8(lb * (1.0 - A) + clamp01(lb * rB * k) * A);
          bLumaSum += (0.2126 * brU + 0.7152 * bgU + 0.0722 * bbU) * A;
        }
        meanB = bLumaSum / Math.max(aSum, 1e-6);
        if (Math.abs(meanC - meanB) < 0.015) break;
        const factor = Math.pow(Math.max(meanC, 1.0) / Math.max(meanB, 1.0), 2.1);
        k *= Math.max(0.7, Math.min(1.4, factor));
      }

      let bFinalSum = 0.0;
      for (let i = 0; i < N; i++) {
        const p4 = i << 2;
        const aU8 = mask[p4 + 3];
        if (aU8 === 0) {
          roiOutB[p4] = base[p4];
          roiOutB[p4 + 1] = base[p4 + 1];
          roiOutB[p4 + 2] = base[p4 + 2];
          roiOutB[p4 + 3] = 255;
          continue;
        }
        const A = aU8 / 255.0;
        const p3 = i * 3;
        const lr = roiLinBase[p3], lg = roiLinBase[p3 + 1], lb = roiLinBase[p3 + 2];
        const brU = linToU8(lr * (1.0 - A) + clamp01(lr * rR * k) * A);
        const bgU = linToU8(lg * (1.0 - A) + clamp01(lg * rG * k) * A);
        const bbU = linToU8(lb * (1.0 - A) + clamp01(lb * rB * k) * A);
        roiOutB[p4] = brU;
        roiOutB[p4 + 1] = bgU;
        roiOutB[p4 + 2] = bbU;
        roiOutB[p4 + 3] = 255;
        bFinalSum += (0.2126 * brU + 0.7152 * bgU + 0.0722 * bbU) * A;
      }
      meanB = bFinalSum / Math.max(aSum, 1e-6);
    }

    return {
      meanDeltaC: meanC - meanBase,
      meanDeltaB: meanB - meanBase,
      errBC: Math.abs(meanB - meanC),
      protChanged,
      archLeaked,
    };
  }

  function renderMaskImageData() {
    const [, , w, h] = roiRect;
    const out = new ImageData(w, h);
    const dst = out.data;
    const m = maskData.data;
    const ax = auxData.data;
    const pr = protData.data;
    const ch = state.maskChannel;
    const facePalette = [
      [18, 22, 28], [255, 220, 80], [255, 160, 60], [180, 90, 255],
      [60, 220, 120], [110, 130, 255], [255, 240, 120], [50, 220, 240],
      [90, 200, 90], [255, 180, 110], [110, 230, 170], [255, 180, 110], [130, 220, 180]
    ];

    for (let i = 0; i < w * h; i++) {
      const p4 = i << 2;
      const valid = m[p4 + 3] > 0;
      let rgb = [16, 20, 26];
      if (ch === "R") {
        rgb = valid ? colorizePalette(m[p4], "amber") : [14, 17, 22];
      } else if (ch === "G") {
        rgb = valid ? colorizePalette(m[p4 + 1], "cyan") : [14, 17, 22];
      } else if (ch === "B") {
        const dilRing = !valid && (m[p4] > 0 || m[p4 + 1] > 0);
        rgb = dilRing ? [40, 80, 140] : valid ? [24, 30, 34] : [10, 12, 16];
      } else if (ch === "A") {
        if (pr[p4] > 0) rgb = [110, 26, 34];
        else rgb = [m[p4 + 3], m[p4 + 3], m[p4 + 3]];
      } else if (ch === "AUX_R") {
        rgb = valid ? colorizePalette(ax[p4], "cyan") : [14, 17, 22];
      } else if (ch === "AUX_G") {
        rgb = valid ? colorizePalette(ax[p4 + 1], "violet") : [14, 17, 22];
      } else if (ch === "AUX_B") {
        rgb = valid ? colorizePalette(ax[p4 + 2], "emerald") : [14, 17, 22];
      } else if (ch === "FACES") {
        const code = Math.round(ax[p4 + 3] / 20);
        rgb = valid ? (facePalette[code] || [200, 200, 200]) : (pr[p4] > 0 ? [95, 22, 28] : [14, 17, 22]);
      }
      dst[p4] = rgb[0]; dst[p4 + 1] = rgb[1]; dst[p4 + 2] = rgb[2]; dst[p4 + 3] = 255;
    }
    return out;
  }

  function renderDiffImageData(telClean) {
    const [, , w, h] = roiRect;
    const out = new ImageData(w, h);
    const dst = out.data;
    const base = baseRoiData.data;

    if (state.diffMode === "FAULT") {
      const ft = computeROIWithMask(faultMaskData, roiOutFault, false);
      const arch = archVoidData.data;
      const m = maskData.data;
      for (let i = 0; i < w * h; i++) {
        const p4 = i << 2;
        const dMax = Math.max(
          Math.abs(roiOutFault[p4] - base[p4]),
          Math.abs(roiOutFault[p4 + 1] - base[p4 + 1]),
          Math.abs(roiOutFault[p4 + 2] - base[p4 + 2])
        );
        if (arch[p4] > 0 && dMax > 0) {
          dst[p4] = 255; dst[p4 + 1] = 45; dst[p4 + 2] = 220; dst[p4 + 3] = 255;
        } else {
          const boost = m[p4 + 3] > 0 ? 0.65 : 0.45;
          dst[p4] = (roiOutFault[p4] * boost) | 0;
          dst[p4 + 1] = (roiOutFault[p4 + 1] * boost) | 0;
          dst[p4 + 2] = (roiOutFault[p4 + 2] * boost) | 0;
          dst[p4 + 3] = 255;
        }
      }
      return { imgData: out, faultTelemetry: ft };
    }

    const srcA = state.diffMode === "CB" ? roiOutB : base;
    const gain = state.diffMode === "CB" ? 6.0 : 4.0;
    for (let i = 0; i < w * h; i++) {
      const p4 = i << 2;
      const d = (
        Math.abs(roiOutC[p4] - srcA[p4]) +
        Math.abs(roiOutC[p4 + 1] - srcA[p4 + 1]) +
        Math.abs(roiOutC[p4 + 2] - srcA[p4 + 2])
      ) / 3.0;
      const rgb = colorizePalette(Math.min(255, Math.round(d * gain)), "magenta");
      dst[p4] = rgb[0]; dst[p4 + 1] = rgb[1]; dst[p4 + 2] = rgb[2]; dst[p4 + 3] = 255;
    }
    return { imgData: out, faultTelemetry: null };
  }

  function render() {
    if (!baseRoiData || !maskData || !auxData) return;
    const t0 = performance.now();
    const [x0, y0, w, h] = roiRect;

    const tel = computeROIWithMask(maskData, roiOutC, true);
    const frameMs = performance.now() - t0;

    let displayTel = tel;
    const activeRoiU8 = state.mode === "A" ? baseRoiData.data : (state.mode === "B" ? roiOutB : roiOutC);

    if (state.view === "full") {
      canvas.width = 1344;
      canvas.height = 756;
      canvas.classList.add("smooth");
      ctx.drawImage(fullPlateCanvas, 0, 0);
      const roiImg = new ImageData(new Uint8ClampedArray(activeRoiU8), w, h);
      ctx.putImageData(roiImg, x0, y0);
    } else if (state.view === "closeup") {
      const z = state.zoom;
      canvas.width = w * z;
      canvas.height = h * z;
      canvas.classList.remove("smooth");
      const tmp = document.createElement("canvas");
      tmp.width = w; tmp.height = h;
      tmp.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(activeRoiU8), w, h), 0, 0);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(tmp, 0, 0, w * z, h * z);
    } else if (state.view === "mask") {
      const z = 2;
      canvas.width = w * z;
      canvas.height = h * z;
      canvas.classList.remove("smooth");
      const tmp = document.createElement("canvas");
      tmp.width = w; tmp.height = h;
      tmp.getContext("2d").putImageData(renderMaskImageData(), 0, 0);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(tmp, 0, 0, w * z, h * z);
    } else if (state.view === "diff") {
      const z = 2;
      canvas.width = w * z;
      canvas.height = h * z;
      canvas.classList.remove("smooth");
      const { imgData, faultTelemetry } = renderDiffImageData(tel);
      if (faultTelemetry) displayTel = faultTelemetry;
      const tmp = document.createElement("canvas");
      tmp.width = w; tmp.height = h;
      tmp.getContext("2d").putImageData(imgData, 0, 0);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(tmp, 0, 0, w * z, h * z);
    }

    lastRenderTelemetry = { ...displayTel, frameMs };
    updateHUD(displayTel, frameMs);
  }

  function updateHUD(tel, frameMs) {
    const modeNames = { A: "A · 原画", B: "B · 均匀调色(等均值)", C: "C · 结构遮罩" };
    document.getElementById("badgeMode").textContent = modeNames[state.mode];
    const presetObj = presetsDoc ? presetsDoc.presets.find(p => p.id === state.presetId) : null;
    document.getElementById("badgeState").textContent = !state.enabled
      ? "S0 全关(原画)"
      : (presetObj ? presetObj.label_zh : `自定义 (雨${Math.round(state.rain * 100)}% 干${Math.round(state.dryTimeMin)}m)`);
    document.getElementById("badgeLuma").textContent =
      `ΔL(C)=${tel.meanDeltaC.toFixed(2)} / ΔL(B)=${tel.meanDeltaB.toFixed(2)}`;

    const badgeProt = document.getElementById("badgeProt");
    if (tel.archLeaked > 0 || tel.protChanged > 0) {
      badgeProt.textContent = `⚠ 检出泄漏: 拱洞 ${tel.archLeaked} px / 保护区 ${tel.protChanged} px`;
      badgeProt.className = "pill-fail";
    } else {
      badgeProt.textContent = "保护区 0 px 变化";
      badgeProt.className = "pill-ok";
    }

    document.getElementById("telDeltaC").textContent = `${tel.meanDeltaC.toFixed(2)} / 255`;
    document.getElementById("telDeltaB").textContent = `${tel.meanDeltaB.toFixed(2)} / 255`;
    document.getElementById("telErrBC").textContent = `${tel.errBC.toFixed(3)} / 255`;
    document.getElementById("telProtPx").textContent = `${tel.protChanged} px`;
    document.getElementById("telArchPx").textContent = `${tel.archLeaked} px`;
    document.getElementById("telFrameMs").textContent = `${frameMs.toFixed(2)} ms`;
  }

  function syncControlsFromState() {
    document.querySelectorAll(".abc-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === state.mode));
    document.querySelectorAll("[data-view]").forEach(b => b.classList.toggle("active", b.dataset.view === state.view));
    document.getElementById("zoomSelect").style.display = state.view === "closeup" ? "block" : "none";
    document.getElementById("maskChannelSelect").style.display = state.view === "mask" ? "block" : "none";
    document.getElementById("diffModeSelect").style.display = state.view === "diff" ? "block" : "none";
    document.getElementById("zoomSelect").value = String(state.zoom);
    document.getElementById("maskChannelSelect").value = state.maskChannel;
    document.getElementById("diffModeSelect").value = state.diffMode;

    document.getElementById("slRain").value = String(Math.round(state.rain * 100));
    document.getElementById("valRain").textContent = `${Math.round(state.rain * 100)}%`;
    document.getElementById("slDry").value = String(Math.round(state.dryTimeMin));
    document.getElementById("valDry").textContent = `${Math.round(state.dryTimeMin)} min`;
    document.getElementById("slGrime").value = String(Math.round(state.grime * 100));
    document.getElementById("valGrime").textContent = `${Math.round(state.grime * 100)}%`;
    document.getElementById("slMaint").value = String(Math.round(state.maintenance * 100));
    document.getElementById("valMaint").textContent = `${Math.round(state.maintenance * 100)}%`;

    document.querySelectorAll(".preset-btn").forEach(b => b.classList.toggle("active", b.dataset.preset === state.presetId));
    document.getElementById("btnPlay").textContent = state.playing ? "⏸ 暂停演示" : "▶ 自动播放四态";
    document.getElementById("btnSpeed").textContent = `${state.speed.toFixed(1)}x`;
    document.body.classList.toggle("ui-hidden", state.uiHidden);
  }

  function applyPreset(presetId) {
    if (!presetsDoc) return;
    const p = presetsDoc.presets.find(x => x.id === presetId);
    if (!p) return;
    state.playing = false;
    state.presetId = p.id;
    state.enabled = !!p.enabled;
    state.rain = p.rain;
    state.dryTimeMin = p.dry_time_min;
    state.grime = p.grime;
    state.maintenance = p.maintenance;
    syncControlsFromState();
    render();
  }

  function sampleTimeline(tSec) {
    const tl = presetsDoc.demo_timeline;
    const dur = tl[tl.length - 1].t_sec;
    const t = ((tSec % dur) + dur) % dur;
    for (let i = 0; i < tl.length - 1; i++) {
      const a = tl[i], b = tl[i + 1];
      if (t >= a.t_sec && t <= b.t_sec) {
        const u0 = (t - a.t_sec) / Math.max(b.t_sec - a.t_sec, 1e-6);
        const u = u0 * u0 * (3 - 2 * u0);
        return {
          rain: a.rain + (b.rain - a.rain) * u,
          dryTimeMin: a.dry_time_min + (b.dry_time_min - a.dry_time_min) * u,
          grime: a.grime + (b.grime - a.grime) * u,
          maintenance: a.maintenance + (b.maintenance - a.maintenance) * u,
        };
      }
    }
    return { rain: 0, dryTimeMin: 0, grime: 0.85, maintenance: 0 };
  }

  let lastTick = performance.now();
  function animLoop(now) {
    const dt = Math.min(0.1, (now - lastTick) / 1000.0);
    lastTick = now;
    if (state.playing && presetsDoc) {
      state.playSec += dt * state.speed;
      const st = sampleTimeline(state.playSec);
      state.enabled = true;
      state.presetId = "custom";
      state.rain = st.rain;
      state.dryTimeMin = st.dryTimeMin;
      state.grime = st.grime;
      state.maintenance = st.maintenance;
      syncControlsFromState();
      render();
    }
    requestAnimationFrame(animLoop);
  }

  function bindEvents() {
    document.querySelectorAll(".abc-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        state.mode = btn.dataset.mode;
        syncControlsFromState();
        render();
      });
    });
    document.querySelectorAll("[data-view]").forEach(btn => {
      btn.addEventListener("click", () => {
        state.view = btn.dataset.view;
        syncControlsFromState();
        render();
      });
    });
    document.getElementById("zoomSelect").addEventListener("change", e => {
      state.zoom = Number(e.target.value);
      render();
    });
    document.getElementById("maskChannelSelect").addEventListener("change", e => {
      state.maskChannel = e.target.value;
      render();
    });
    document.getElementById("diffModeSelect").addEventListener("change", e => {
      state.diffMode = e.target.value;
      render();
    });
    const bindSlider = (id, key, scale) => {
      document.getElementById(id).addEventListener("input", e => {
        state.playing = false;
        state.enabled = true;
        state.presetId = "custom";
        state[key] = Number(e.target.value) / scale;
        syncControlsFromState();
        render();
      });
    };
    bindSlider("slRain", "rain", 100);
    bindSlider("slDry", "dryTimeMin", 1);
    bindSlider("slGrime", "grime", 100);
    bindSlider("slMaint", "maintenance", 100);

    document.getElementById("btnPlay").addEventListener("click", () => {
      state.playing = !state.playing;
      syncControlsFromState();
    });
    document.getElementById("btnSpeed").addEventListener("click", () => {
      state.speed = state.speed >= 2.0 ? 0.5 : (state.speed >= 1.0 ? 2.0 : 1.0);
      syncControlsFromState();
    });
    document.getElementById("btnCleanUi").addEventListener("click", () => {
      state.uiHidden = !state.uiHidden;
      syncControlsFromState();
    });
    document.getElementById("btnReset").addEventListener("click", () => {
      state.mode = "C";
      state.view = "full";
      state.uiHidden = false;
      applyPreset("S3_drying");
    });

    window.addEventListener("keydown", e => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
      if (e.key === "1") { state.mode = "A"; syncControlsFromState(); render(); }
      else if (e.key === "2") { state.mode = "B"; syncControlsFromState(); render(); }
      else if (e.key === "3") { state.mode = "C"; syncControlsFromState(); render(); }
      else if (e.key === "0") { applyPreset("S0_off"); }
      else if (e.key === " ") { e.preventDefault(); state.playing = !state.playing; syncControlsFromState(); }
      else if (e.key === "h" || e.key === "H") { state.uiHidden = !state.uiHidden; syncControlsFromState(); }
      else if (e.key === "r" || e.key === "R") { state.mode = "C"; applyPreset("S3_drying"); }
    });

    document.getElementById("plateFileInput").addEventListener("change", async e => {
      const f = e.target.files[0];
      if (!f) return;
      const url = URL.createObjectURL(f);
      const img = await loadImage(url);
      attachBasePlate(img);
      document.getElementById("loadError").classList.remove("show");
      render();
    });
  }

  function attachBasePlate(plateImg) {
    fullPlateCanvas = document.createElement("canvas");
    fullPlateCanvas.width = 1344;
    fullPlateCanvas.height = 756;
    fullPlateCtx = fullPlateCanvas.getContext("2d", { willReadFrequently: true });
    fullPlateCtx.drawImage(plateImg, 0, 0, 1344, 756);
    const [x0, y0, w, h] = roiRect;
    baseRoiData = fullPlateCtx.getImageData(x0, y0, w, h);
    roiOutC = new Uint8ClampedArray(w * h * 4);
    roiOutB = new Uint8ClampedArray(w * h * 4);
    roiOutFault = new Uint8ClampedArray(w * h * 4);
    roiLinBase = new Float32Array(w * h * 3);
    roiLinC = new Float32Array(w * h * 3);
  }

  function applyQueryParams() {
    const q = new URLSearchParams(window.location.search);
    if (q.has("mode") && ["A", "B", "C"].includes(q.get("mode").toUpperCase())) state.mode = q.get("mode").toUpperCase();
    if (q.has("view") && ["full", "closeup", "mask", "diff"].includes(q.get("view"))) state.view = q.get("view");
    if (q.has("zoom")) state.zoom = Math.max(1, Math.min(3, Number(q.get("zoom")) || 2));
    if (q.has("channel")) state.maskChannel = q.get("channel");
    if (q.has("diff")) state.diffMode = q.get("diff");
    if (q.get("ui") === "0") state.uiHidden = true;
    if (q.has("state")) applyPreset(q.get("state"));
    else applyPreset("S3_drying");
    if (q.get("play") === "1") {
      state.playing = true;
      syncControlsFromState();
    }
  }

  async function init() {
    bindEvents();
    [spec, presetsDoc] = await Promise.all([
      fetch("./data/pier_surface_v1.json").then(r => r.json()),
      fetch("./data/presets.json").then(r => r.json()),
    ]);
    roiRect = spec.source_plate.roi_crop_xywh;

    // Populate preset buttons
    const plist = document.getElementById("presetList");
    presetsDoc.presets.forEach(p => {
      const btn = document.createElement("button");
      btn.className = "preset-btn";
      btn.dataset.preset = p.id;
      btn.innerHTML = `<span>${p.label_zh}</span>`;
      btn.addEventListener("click", () => applyPreset(p.id));
      plist.appendChild(btn);
    });

    // Load local W1 linear data masks
    const [mImg, aImg, pImg, avImg, fImg] = await Promise.all([
      loadImage("./layers/weathering_mask_rgba.png"),
      loadImage("./layers/weathering_aux_rgba.png"),
      loadImage("./layers/protected_mask_roi.png"),
      loadImage("./layers/arch_void_mask_roi.png"),
      loadImage("./layers/fault_arch_leak_mask_rgba.png"),
    ]);
    maskData = imgToImageData(mImg);
    auxData = imgToImageData(aImg);
    protData = imgToImageData(pImg);
    archVoidData = imgToImageData(avImg);
    faultMaskData = imgToImageData(fImg);

    // Verify B=0 oxidation channel live
    let bMax = 0;
    for (let i = 2; i < maskData.data.length; i += 4) if (maskData.data[i] > bMax) bMax = maskData.data[i];
    document.getElementById("telOxidMax").textContent = `${bMax} / 255`;

    // Load read-only external base plate without modifying or duplicating it
    const q = new URLSearchParams(window.location.search);
    const candidates = [
      q.get("plate"),
      "../exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png",
      "./assets_ro/l3_coherent_nb3.png",
    ].filter(Boolean);

    let loadedPlate = null;
    for (const url of candidates) {
      try {
        loadedPlate = await loadImage(url);
        break;
      } catch (_) {}
    }

    if (!loadedPlate) {
      document.getElementById("loadErrorMsg").textContent =
        "未在相对路径 ../exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png 找到只读基线原画（SHA-256: 450455226e03425f...）。请在仓库根目录启动 http.server，或点击下方按钮手动加载本地原画。";
      document.getElementById("loadError").classList.add("show");
      return;
    }

    attachBasePlate(loadedPlate);
    applyQueryParams();

    // Expose deterministic QA inspection hook for automated Playwright browser verification
    window.__W1_API__ = {
      setState: (opts) => {
        if (opts.preset) applyPreset(opts.preset);
        if (opts.mode) state.mode = opts.mode;
        if (opts.view) state.view = opts.view;
        if (opts.zoom) state.zoom = opts.zoom;
        if (opts.maskChannel) state.maskChannel = opts.maskChannel;
        if (opts.diffMode) state.diffMode = opts.diffMode;
        if (typeof opts.uiHidden === "boolean") state.uiHidden = opts.uiHidden;
        syncControlsFromState();
        render();
        return lastRenderTelemetry;
      },
      getTelemetry: () => ({ ...lastRenderTelemetry, state: { ...state } }),
      ready: true,
    };

    requestAnimationFrame(animLoop);
  }

  init().catch(err => {
    console.error(err);
    document.getElementById("loadErrorMsg").textContent = String(err);
    document.getElementById("loadError").classList.add("show");
  });
})();
