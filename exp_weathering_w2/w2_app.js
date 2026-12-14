/* W2 Real-Time Linear-Light Multi-Surface Weathering Workbench (Exact parity with verify_w2_weathering.py) */
(() => {
  "use strict";

  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const x = i / 255.0;
    SRGB_TO_LIN[i] = x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
  }
  const LIN_N = 4096;
  const LIN_TO_U8 = new Uint8Array(LIN_N + 1);
  for (let i = 0; i <= LIN_N; i++) {
    const x = i / LIN_N;
    const s = x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1.0 / 2.4) - 0.055;
    LIN_TO_U8[i] = Math.max(0, Math.min(255, Math.round(s * 255.0)));
  }
  const linToU8 = v => (v <= 0 ? 0 : v >= 1 ? 255 : LIN_TO_U8[(v * LIN_N + 0.5) | 0]);
  const clamp01 = v => (v < 0 ? 0 : v > 1 ? 1 : v);
  function smoothstep(e0, e1, x) {
    const t = clamp01((x - e0) / Math.max(e1 - e0, 1e-6));
    return t * t * (3.0 - 2.0 * t);
  }

  // Layer pipeline architecture: [Layer 0: Static Plate] -> [Layer 1: W2 Weathering Surface Layer] -> [Layer 2: Reserved Dynamic Slot (null)]
  const LAYER_PIPELINE = {
    layer0_static_plate: "exp_harbor_work_art/exchange/plate_v1/plate.png",
    layer1_weathering_surfaces: ["stone_quay", "wood_jetty"],
    layer2_dynamic_slot_reserved: null, // Intentionally empty: no E4/E5/E6 compositing
  };

  const state = {
    mode: "C",
    surfaceFilter: "both", // 'both' | 'stone_quay' | 'wood_jetty'
    view: "full",          // 'full' | 'stone_zoom' | 'wood_zoom' | 'mask'
    maskMode: "R",         // 'R' | 'G' | 'B' | 'A' | 'DIFF_CB' | 'FAULT_WATER'
    enabled: true,
    presetId: "S3_partial_damp",
    rainWetness: 1.0,
    dryTimeMin: 28.0,
    playing: false,
    speed: 1.0,
    playSec: 0.0,
    uiHidden: false,
  };

  let presetsDoc = null;
  let fullPlateCanvas = null;
  let fullPlateCtx = null;
  let waterFullData = null;
  let faultMaskData = null;
  const surfaces = {}; // id -> { spec, roi, maskData, protData, baseRoi, outC, outB, linBase }
  let lastTelemetry = {};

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

  function imgToData(img) {
    const c = document.createElement("canvas");
    c.width = img.naturalWidth || img.width;
    c.height = img.naturalHeight || img.height;
    const g = c.getContext("2d");
    g.drawImage(img, 0, 0);
    return g.getImageData(0, 0, c.width, c.height);
  }

  function colorize(valU8, palette) {
    const t = valU8 / 255.0;
    if (palette === "amber") return [(clamp01(t * 1.45) * 255) | 0, (clamp01((t - 0.15) * 1.15) * 255) | 0, (clamp01((t - 0.55) * 1.1) * 255) | 0];
    if (palette === "magenta") return [(clamp01(t * 1.35) * 255) | 0, (clamp01((t - 0.6) * 1.5) * 255) | 0, (clamp01(t * 1.1) * 255) | 0];
    return [valU8, valU8, valU8];
  }

  function compositeSurface(s, activeMaskOverride) {
    const [x0, y0, w, h] = s.roi;
    const N = w * h;
    const base = s.baseRoi.data;
    const mask = (activeMaskOverride || s.maskData).data;
    const prot = s.protData.data;
    const mat = s.spec.material_params;
    const outC = s.outC;
    const outB = s.outB;
    const linBase = s.linBase;

    const rain = clamp01(state.rainWetness);
    const tNorm = clamp01(state.dryTimeMin / 90.0);

    if (!state.enabled || rain <= 1e-6 || tNorm >= 1.0) {
      outC.set(base);
      outB.set(base);
      return { deltaC: 0.0, deltaB: 0.0, errBC: 0.0, protChanged: 0, waterChanged: 0 };
    }

    const capBase = mat.capacity_base;
    const capScale = mat.capacity_retain_scale;
    const frontW = mat.front_width;
    const evapBudget = tNorm * mat.evap_rate;
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const wetMax = mat.wet_darken_max;
    const puddleExtra = mat.puddle_extra_darken;
    const satBoost = mat.sat_boost;
    const rimDark = mat.capillary_rim_darken;
    const [coolR, coolG, coolB] = mat.cool_sky_tint;
    const sGuardBase = mat.shadow_floor_guard;

    let aSum = 0.0, baseLumaSum = 0.0, cLumaSum = 0.0;
    let numR = 0.0, numG = 0.0, numB = 0.0;
    let denR = 0.0, denG = 0.0, denB = 0.0;
    let protChanged = 0, waterChanged = 0;
    const waterFull = waterFullData ? waterFullData.data : null;

    for (let i = 0; i < N; i++) {
      const p4 = i << 2;
      const aU8 = mask[p4 + 3];
      const br = base[p4], bg = base[p4 + 1], bb = base[p4 + 2];

      if (aU8 === 0) {
        outC[p4] = br; outC[p4 + 1] = bg; outC[p4 + 2] = bb; outC[p4 + 3] = 255;
        continue;
      }

      const A = aU8 / 255.0;
      const pond = mask[p4] / 255.0;
      const edge = mask[p4 + 1] / 255.0;
      const sun = mask[p4 + 2] / 255.0;

      const retain = clamp01(0.56 * pond + 0.34 * (1.0 - sun) + 0.14 * edge * pond);
      const capacity = capBase + capScale * retain;
      const dryFront = smoothstep(0.0, frontW, capacity - evapBudget);
      const wetInit = clamp01(0.46 + 0.54 * (0.72 * pond + 0.28 * (1.0 - sun)) * (0.50 + 0.50 * edge));
      const W = clamp01(rain * wetInit * dryFront * endFade);

      const lr = SRGB_TO_LIN[br], lg = SRGB_TO_LIN[bg], lb = SRGB_TO_LIN[bb];
      const p3 = i * 3;
      linBase[p3] = lr; linBase[p3 + 1] = lg; linBase[p3 + 2] = lb;

      const lumB = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
      const sGuard = sGuardBase + (1.0 - sGuardBase) * clamp01(lumB / 0.14);
      const rim = Math.exp(-0.5 * Math.pow((W - 0.38) / 0.16, 2)) * smoothstep(0.05, 0.22, W) * (1.0 - smoothstep(0.68, 0.90, W));
      const puddleFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, pond);

      const atten = Math.max(0.14, 1.0 - (wetMax * W + puddleExtra * puddleFilm + rimDark * rim) * sGuard);
      const sat = 1.0 + satBoost * W * (1.0 - 0.35 * puddleFilm);
      const tw = 0.35 * W + 0.45 * puddleFilm;
      const tr = 1.0 - tw + tw * coolR;
      const tg = 1.0 - tw + tw * coolG;
      const tb = 1.0 - tw + tw * coolB;

      const cwr = clamp01((lumB + (lr - lumB) * sat) * atten * tr);
      const cwg = clamp01((lumB + (lg - lumB) * sat) * atten * tg);
      const cwb = clamp01((lumB + (lb - lumB) * sat) * atten * tb);

      const orU = linToU8(lr * (1.0 - A) + cwr * A);
      const ogU = linToU8(lg * (1.0 - A) + cwg * A);
      const obU = linToU8(lb * (1.0 - A) + cwb * A);
      outC[p4] = orU; outC[p4 + 1] = ogU; outC[p4 + 2] = obU; outC[p4 + 3] = 255;

      const changed = (orU !== br || ogU !== bg || obU !== bb);
      if (changed) {
        if (prot[p4] > 0) protChanged++;
        if (waterFull) {
          const lx = i % w;
          const ly = (i / w) | 0;
          const wp4 = ((y0 + ly) * 1344 + (x0 + lx)) << 2;
          if (waterFull[wp4] > 0) waterChanged++;
        }
      }

      aSum += A;
      baseLumaSum += (0.2126 * br + 0.7152 * bg + 0.0722 * bb) * A;
      cLumaSum += (0.2126 * orU + 0.7152 * ogU + 0.0722 * obU) * A;
      numR += cwr * A; numG += cwg * A; numB += cwb * A;
      denR += lr * A;  denG += lg * A;  denB += lb * A;
    }

    const meanBase = baseLumaSum / Math.max(aSum, 1e-6);
    const meanC = cLumaSum / Math.max(aSum, 1e-6);
    let meanB = meanC;

    if (!activeMaskOverride) {
      const rR = Math.max(0.12, Math.min(1.5, numR / Math.max(denR, 1e-6)));
      const rG = Math.max(0.12, Math.min(1.5, numG / Math.max(denG, 1e-6)));
      const rB = Math.max(0.12, Math.min(1.5, numB / Math.max(denB, 1e-6)));
      let k = 1.0;
      for (let it = 0; it < 4; it++) {
        let bSum = 0.0;
        for (let i = 0; i < N; i++) {
          const p4 = i << 2;
          const aU8 = mask[p4 + 3];
          if (aU8 === 0) continue;
          const A = aU8 / 255.0;
          const p3 = i * 3;
          const brU = linToU8(linBase[p3] * (1.0 - A) + clamp01(linBase[p3] * rR * k) * A);
          const bgU = linToU8(linBase[p3 + 1] * (1.0 - A) + clamp01(linBase[p3 + 1] * rG * k) * A);
          const bbU = linToU8(linBase[p3 + 2] * (1.0 - A) + clamp01(linBase[p3 + 2] * rB * k) * A);
          bSum += (0.2126 * brU + 0.7152 * bgU + 0.0722 * bbU) * A;
        }
        meanB = bSum / Math.max(aSum, 1e-6);
        if (Math.abs(meanC - meanB) < 0.015) break;
        k *= Math.max(0.7, Math.min(1.4, Math.pow(Math.max(meanC, 1.0) / Math.max(meanB, 1.0), 2.1)));
      }
      let bFinal = 0.0;
      for (let i = 0; i < N; i++) {
        const p4 = i << 2;
        const aU8 = mask[p4 + 3];
        if (aU8 === 0) {
          outB[p4] = base[p4]; outB[p4 + 1] = base[p4 + 1]; outB[p4 + 2] = base[p4 + 2]; outB[p4 + 3] = 255;
          continue;
        }
        const A = aU8 / 255.0;
        const p3 = i * 3;
        const brU = linToU8(linBase[p3] * (1.0 - A) + clamp01(linBase[p3] * rR * k) * A);
        const bgU = linToU8(linBase[p3 + 1] * (1.0 - A) + clamp01(linBase[p3 + 1] * rG * k) * A);
        const bbU = linToU8(linBase[p3 + 2] * (1.0 - A) + clamp01(linBase[p3 + 2] * rB * k) * A);
        outB[p4] = brU; outB[p4 + 1] = bgU; outB[p4 + 2] = bbU; outB[p4 + 3] = 255;
        bFinal += (0.2126 * brU + 0.7152 * bgU + 0.0722 * bbU) * A;
      }
      meanB = bFinal / Math.max(aSum, 1e-6);
    }

    return { deltaC: meanC - meanBase, deltaB: meanB - meanBase, errBC: Math.abs(meanB - meanC), protChanged, waterChanged };
  }

  function render() {
    if (!fullPlateCanvas || !surfaces.stone_quay) return;
    const t0 = performance.now();

    const activeIds = state.surfaceFilter === "both"
      ? ["stone_quay", "wood_jetty"].filter(id => surfaces[id])
      : [state.surfaceFilter].filter(id => surfaces[id]);

    const telMap = {};
    for (const id of activeIds) telMap[id] = compositeSurface(surfaces[id], null);

    let faultTel = null;
    const composedFull = document.createElement("canvas");
    composedFull.width = 1344; composedFull.height = 756;
    const gFull = composedFull.getContext("2d", { willReadFrequently: true });
    gFull.drawImage(fullPlateCanvas, 0, 0);

    if (state.mode !== "A") {
      const fullImg = gFull.getImageData(0, 0, 1344, 756);
      const dst = fullImg.data;
      for (const id of activeIds) {
        const s = surfaces[id];
        const [x0, y0, w, h] = s.roi;
        const src = state.mode === "B" ? s.outB : s.outC;
        const m = s.maskData.data;
        for (let ly = 0; ly < h; ly++) {
          const dstRow = (y0 + ly) * 1344 + x0;
          const srcRow = ly * w;
          for (let lx = 0; lx < w; lx++) {
            const sp4 = (srcRow + lx) << 2;
            if (m[sp4 + 3] === 0) continue;
            const dp4 = (dstRow + lx) << 2;
            dst[dp4] = src[sp4]; dst[dp4 + 1] = src[sp4 + 1]; dst[dp4 + 2] = src[sp4 + 2]; dst[dp4 + 3] = 255;
          }
        }
      }
      gFull.putImageData(fullImg, 0, 0);
    }

    if (state.view === "full") {
      canvas.width = 1344; canvas.height = 756;
      canvas.classList.remove("pixelated");
      ctx.drawImage(composedFull, 0, 0);
    } else if (state.view === "stone_zoom") {
      const [x0, y0, w, h] = surfaces.stone_quay.roi;
      canvas.width = w; canvas.height = h;
      canvas.classList.add("pixelated");
      ctx.drawImage(composedFull, x0, y0, w, h, 0, 0, w, h);
    } else if (state.view === "wood_zoom" && surfaces.wood_jetty) {
      const [x0, y0, w, h] = surfaces.wood_jetty.roi;
      canvas.width = w * 2; canvas.height = h * 2;
      canvas.classList.add("pixelated");
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(composedFull, x0, y0, w, h, 0, 0, w * 2, h * 2);
    } else if (state.view === "mask") {
      const targetId = state.maskMode === "FAULT_WATER"
        ? "stone_quay"
        : (state.surfaceFilter === "wood_jetty" && surfaces.wood_jetty ? "wood_jetty" : "stone_quay");
      const s = surfaces[targetId];
      const [x0, y0, w, h] = s.roi;
      const out = new ImageData(w, h);
      const dst = out.data;

      if (state.maskMode === "FAULT_WATER" && faultMaskData) {
        faultTel = compositeSurface(s, faultMaskData);
        const base = s.baseRoi.data;
        const wf = waterFullData ? waterFullData.data : null;
        for (let i = 0; i < w * h; i++) {
          const p4 = i << 2;
          const dMax = Math.max(Math.abs(s.outC[p4] - base[p4]), Math.abs(s.outC[p4 + 1] - base[p4 + 1]), Math.abs(s.outC[p4 + 2] - base[p4 + 2]));
          const lx = i % w, ly = (i / w) | 0;
          const wp4 = ((y0 + ly) * 1344 + (x0 + lx)) << 2;
          if (wf && wf[wp4] > 0 && dMax > 0) {
            dst[p4] = 255; dst[p4 + 1] = 45; dst[p4 + 2] = 220; dst[p4 + 3] = 255;
          } else {
            dst[p4] = (s.outC[p4] * 0.65) | 0; dst[p4 + 1] = (s.outC[p4 + 1] * 0.65) | 0; dst[p4 + 2] = (s.outC[p4 + 2] * 0.65) | 0; dst[p4 + 3] = 255;
          }
        }
      } else if (state.maskMode === "DIFF_CB") {
        for (let i = 0; i < w * h; i++) {
          const p4 = i << 2;
          const d = (Math.abs(s.outC[p4] - s.outB[p4]) + Math.abs(s.outC[p4 + 1] - s.outB[p4 + 1]) + Math.abs(s.outC[p4 + 2] - s.outB[p4 + 2])) / 3.0;
          const rgb = colorize(Math.min(255, Math.round(d * 5.0)), "magenta");
          dst[p4] = rgb[0]; dst[p4 + 1] = rgb[1]; dst[p4 + 2] = rgb[2]; dst[p4 + 3] = 255;
        }
      } else {
        const m = s.maskData.data;
        const pr = s.protData.data;
        for (let i = 0; i < w * h; i++) {
          const p4 = i << 2;
          const valid = m[p4 + 3] > 0;
          let rgb = [14, 17, 22];
          if (state.maskMode === "R") rgb = valid ? colorize(m[p4], "amber") : [14, 17, 22];
          else if (state.maskMode === "G") rgb = valid ? [m[p4 + 1], m[p4 + 1], m[p4 + 1]] : [14, 17, 22];
          else if (state.maskMode === "B") rgb = valid ? [m[p4 + 2], m[p4 + 2], m[p4 + 2]] : [14, 17, 22];
          else if (state.maskMode === "A") rgb = pr[p4] > 0 ? [118, 28, 36] : [m[p4 + 3], m[p4 + 3], m[p4 + 3]];
          dst[p4] = rgb[0]; dst[p4 + 1] = rgb[1]; dst[p4 + 2] = rgb[2]; dst[p4 + 3] = 255;
        }
      }
      const scale = targetId === "wood_jetty" ? 2 : 1;
      canvas.width = w * scale; canvas.height = h * scale;
      canvas.classList.add("pixelated");
      const tmp = document.createElement("canvas");
      tmp.width = w; tmp.height = h;
      tmp.getContext("2d").putImageData(out, 0, 0);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(tmp, 0, 0, w * scale, h * scale);
    }

    const frameMs = performance.now() - t0;
    const stTel = telMap.stone_quay || { deltaC: 0, deltaB: 0, errBC: 0, protChanged: 0, waterChanged: 0 };
    const wdTel = telMap.wood_jetty || { deltaC: 0, deltaB: 0, errBC: 0, protChanged: 0, waterChanged: 0 };
    const totProt = faultTel ? faultTel.protChanged : (stTel.protChanged + wdTel.protChanged);
    const totWater = faultTel ? faultTel.waterChanged : (stTel.waterChanged + wdTel.waterChanged);

    lastTelemetry = {
      stone: stTel,
      wood: wdTel,
      fault: faultTel,
      totalProtChanged: totProt,
      totalWaterChanged: totWater,
      frameMs,
      layerPipeline: LAYER_PIPELINE,
    };

    const modeNames = { A: "A · 原画", B: "B · 均匀湿润(分材质等均值)", C: "C · 结构湿润" };
    document.getElementById("badgeMode").textContent = modeNames[state.mode];
    const pObj = presetsDoc ? presetsDoc.presets.find(p => p.id === state.presetId) : null;
    document.getElementById("badgeState").textContent = !state.enabled ? "0 · 全关" : (pObj ? pObj.label_zh : `自定义 (雨${Math.round(state.rainWetness * 100)}% · ${Math.round(state.dryTimeMin)}m)`);
    document.getElementById("badgeLuma").textContent = `石ΔL=${stTel.deltaC.toFixed(1)}/${stTel.deltaB.toFixed(1)} · 木ΔL=${wdTel.deltaC.toFixed(1)}/${wdTel.deltaB.toFixed(1)}`;
    const bProt = document.getElementById("badgeProt");
    if (totWater > 0 || totProt > 0) {
      bProt.textContent = `⚠ 报警：河面泄漏 ${totWater} px / 保护区 ${totProt} px`;
      bProt.className = "pill-fail";
    } else {
      bProt.textContent = "保护区 / 河面 0 px";
      bProt.className = "pill-ok";
    }

    document.getElementById("telStoneLuma").textContent = `${stTel.deltaC.toFixed(2)} / ${stTel.deltaB.toFixed(2)}`;
    document.getElementById("telStoneErr").textContent = `${stTel.errBC.toFixed(3)} / 255`;
    document.getElementById("telWoodLuma").textContent = `${wdTel.deltaC.toFixed(2)} / ${wdTel.deltaB.toFixed(2)}`;
    document.getElementById("telWoodErr").textContent = `${wdTel.errBC.toFixed(3)} / 255`;
    document.getElementById("telProtWater").textContent = `${totProt} / ${totWater} px`;
    document.getElementById("telBackendMs").textContent = `Canvas2D · ${frameMs.toFixed(1)} ms`;
  }

  function syncUI() {
    document.querySelectorAll(".abc-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === state.mode));
    document.querySelectorAll("[data-surf]").forEach(b => b.classList.toggle("active", b.dataset.surf === state.surfaceFilter));
    document.querySelectorAll("[data-view]").forEach(b => b.classList.toggle("active", b.dataset.view === state.view));
    document.getElementById("maskModeSelect").style.display = state.view === "mask" ? "block" : "none";
    document.getElementById("maskModeSelect").value = state.maskMode;
    document.getElementById("slDry").value = String(Math.round(state.dryTimeMin));
    document.getElementById("valDry").textContent = `${Math.round(state.dryTimeMin)} min`;
    document.getElementById("slRain").value = String(Math.round(state.rainWetness * 100));
    document.getElementById("valRain").textContent = `${Math.round(state.rainWetness * 100)}%`;
    document.querySelectorAll(".preset-btn").forEach(b => b.classList.toggle("active", b.dataset.preset === state.presetId));
    document.getElementById("btnPlay").textContent = state.playing ? "⏸ 暂停演示" : "▶ 播放四时刻";
    document.getElementById("btnSpeed").textContent = `${state.speed.toFixed(1)}x`;
    document.body.classList.toggle("ui-hidden", state.uiHidden);
  }

  function applyPreset(pid) {
    const p = presetsDoc.presets.find(x => x.id === pid);
    if (!p) return;
    state.playing = false;
    state.presetId = p.id;
    state.enabled = !!p.enabled;
    state.rainWetness = p.rain_wetness;
    state.dryTimeMin = p.dry_time_min;
    syncUI();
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
        return { rainWetness: a.rain_wetness + (b.rain_wetness - a.rain_wetness) * u, dryTimeMin: a.dry_time_min + (b.dry_time_min - a.dry_time_min) * u };
      }
    }
    return { rainWetness: 0, dryTimeMin: 0 };
  }

  let lastTick = performance.now();
  function tick(now) {
    const dt = Math.min(0.1, (now - lastTick) / 1000.0);
    lastTick = now;
    if (state.playing && presetsDoc) {
      state.playSec += dt * state.speed;
      const st = sampleTimeline(state.playSec);
      state.enabled = true; state.presetId = "custom";
      state.rainWetness = st.rainWetness; state.dryTimeMin = st.dryTimeMin;
      syncUI(); render();
    }
    requestAnimationFrame(tick);
  }

  function attachBasePlate(plateImg) {
    fullPlateCanvas = document.createElement("canvas");
    fullPlateCanvas.width = 1344; fullPlateCanvas.height = 756;
    fullPlateCtx = fullPlateCanvas.getContext("2d", { willReadFrequently: true });
    fullPlateCtx.drawImage(plateImg, 0, 0, 1344, 756);
    for (const s of Object.values(surfaces)) {
      const [x0, y0, w, h] = s.roi;
      s.baseRoi = fullPlateCtx.getImageData(x0, y0, w, h);
    }
  }

  function bindEvents() {
    document.querySelectorAll(".abc-btn").forEach(b => b.addEventListener("click", () => { state.mode = b.dataset.mode; syncUI(); render(); }));
    document.querySelectorAll("[data-surf]").forEach(b => b.addEventListener("click", () => { state.surfaceFilter = b.dataset.surf; syncUI(); render(); }));
    document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => { state.view = b.dataset.view; syncUI(); render(); }));
    document.getElementById("maskModeSelect").addEventListener("change", e => { state.maskMode = e.target.value; render(); });
    document.getElementById("slDry").addEventListener("input", e => { state.playing = false; state.enabled = true; state.presetId = "custom"; state.dryTimeMin = Number(e.target.value); syncUI(); render(); });
    document.getElementById("slRain").addEventListener("input", e => { state.playing = false; state.enabled = true; state.presetId = "custom"; state.rainWetness = Number(e.target.value) / 100.0; syncUI(); render(); });
    document.getElementById("btnPlay").addEventListener("click", () => { state.playing = !state.playing; syncUI(); });
    document.getElementById("btnSpeed").addEventListener("click", () => { state.speed = state.speed >= 2.0 ? 0.5 : (state.speed >= 1.0 ? 2.0 : 1.0); syncUI(); });
    document.getElementById("btnCleanUi").addEventListener("click", () => { state.uiHidden = !state.uiHidden; syncUI(); });
    document.getElementById("btnReset").addEventListener("click", () => { state.mode = "C"; state.surfaceFilter = "both"; state.view = "full"; state.uiHidden = false; applyPreset("S3_partial_damp"); });
    window.addEventListener("keydown", e => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
      if (e.key === "1") { state.mode = "A"; syncUI(); render(); }
      else if (e.key === "2") { state.mode = "B"; syncUI(); render(); }
      else if (e.key === "3") { state.mode = "C"; syncUI(); render(); }
      else if (e.key === "0") { applyPreset("S0_off"); }
      else if (e.key === " ") { e.preventDefault(); state.playing = !state.playing; syncUI(); }
      else if (e.key === "h" || e.key === "H") { state.uiHidden = !state.uiHidden; syncUI(); }
      else if (e.key === "r" || e.key === "R") { state.mode = "C"; applyPreset("S3_partial_damp"); }
    });
    document.getElementById("plateFileInput").addEventListener("change", async e => {
      const f = e.target.files[0];
      if (!f) return;
      const img = await loadImage(URL.createObjectURL(f));
      attachBasePlate(img);
      document.getElementById("loadError").classList.remove("show");
      render();
    });
  }

  async function init() {
    bindEvents();
    const [pDoc, stSpec, wdSpec] = await Promise.all([
      fetch("./data/presets.json").then(r => r.json()),
      fetch("./data/stone_quay_v1.json").then(r => r.json()),
      fetch("./data/wood_jetty_v1.json").then(r => r.json()).catch(() => null),
    ]);
    presetsDoc = pDoc;

    const plist = document.getElementById("presetList");
    presetsDoc.presets.forEach(p => {
      const btn = document.createElement("button");
      btn.className = "preset-btn";
      btn.dataset.preset = p.id;
      btn.textContent = p.label_zh;
      btn.addEventListener("click", () => applyPreset(p.id));
      plist.appendChild(btn);
    });

    for (const sp of [stSpec, wdSpec].filter(Boolean)) {
      const sid = sp.surface_id;
      const [mImg, prImg] = await Promise.all([
        loadImage(`./layers/${sid}_mask_rgba.png`),
        loadImage(`./layers/${sid}_protected_roi.png`),
      ]);
      const [, , w, h] = sp.roi_xywh;
      surfaces[sid] = {
        spec: sp,
        roi: sp.roi_xywh,
        maskData: imgToData(mImg),
        protData: imgToData(prImg),
        baseRoi: null,
        outC: new Uint8ClampedArray(w * h * 4),
        outB: new Uint8ClampedArray(w * h * 4),
        linBase: new Float32Array(w * h * 3),
      };
    }

    faultMaskData = imgToData(await loadImage("./layers/fault_water_leak_stone_quay_rgba.png"));

    const q = new URLSearchParams(window.location.search);
    const plateCands = [q.get("plate"), "../exp_harbor_work_art/exchange/plate_v1/plate.png", "./assets_ro/plate.png"].filter(Boolean);
    let plateImg = null;
    for (const u of plateCands) {
      try { plateImg = await loadImage(u); break; } catch (_) {}
    }
    try {
      const wImg = await loadImage("../exp_harbor_work_art/exchange/plate_v1/water.png");
      waterFullData = imgToData(wImg);
    } catch (_) {}

    if (!plateImg) {
      document.getElementById("loadErrorMsg").textContent =
        "未在相对路径 ../exp_harbor_work_art/exchange/plate_v1/plate.png 找到只读底图（SHA-256: 42f62933fa336d21...）。请在仓库根目录运行 python3 -m http.server 8765，或手动选择本地 plate.png。";
      document.getElementById("loadError").classList.add("show");
      return;
    }

    attachBasePlate(plateImg);

    if (q.has("mode") && ["A", "B", "C"].includes(q.get("mode").toUpperCase())) state.mode = q.get("mode").toUpperCase();
    if (q.has("surf")) state.surfaceFilter = q.get("surf");
    if (q.has("view")) state.view = q.get("view");
    if (q.has("mask")) state.maskMode = q.get("mask");
    if (q.get("ui") === "0") state.uiHidden = true;
    applyPreset(q.get("state") || "S3_partial_damp");
    if (q.get("play") === "1") { state.playing = true; syncUI(); }

    window.__W2_API__ = {
      setState: opts => {
        if (opts.preset) applyPreset(opts.preset);
        if (opts.mode) state.mode = opts.mode;
        if (opts.surfaceFilter) state.surfaceFilter = opts.surfaceFilter;
        if (opts.view) state.view = opts.view;
        if (opts.maskMode) state.maskMode = opts.maskMode;
        if (typeof opts.uiHidden === "boolean") state.uiHidden = opts.uiHidden;
        syncUI(); render();
        return lastTelemetry;
      },
      getTelemetry: () => ({ ...lastTelemetry, state: { ...state } }),
      ready: true,
    };

    requestAnimationFrame(tick);
  }

  init().catch(err => {
    console.error(err);
    document.getElementById("loadErrorMsg").textContent = String(err);
    document.getElementById("loadError").classList.add("show");
  });
})();
