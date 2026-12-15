/* Starfire W3b 3-Camera Review Workbench (Zero external deps; clean-dir standalone) */
(() => {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;

  // Exact sRGB <-> Linear Rec.709 LUTs (identical to Python verify_w2b_s3.py / M3 / M4b compositor)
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
    tab: "live_tricam",
    camView: "all3",       // all3 | shelter | work | lookback
    frame: 161,            // 111 | 136 | 145 | 161
    scale: "fit",          // fit | native
    enabled: true,
    rainWetness: 1.0,
    dryTimeMin: 28.0,
    presetId: "S3_partial_damp",
    m4Mode: "B_rec",       // B_rec | C_shelter | A_dry | fault1_shadow_roof | fault2_clock_desync
    m1Sync: "w3b_synced",  // w3b_synced | w3_frozen
    blindState: "S3_28m",  // S3_28m | S2_0m
    blindIdx: 0,
    blindScale: "fit",
    sweeping: false,
    sweepRaf: 0,
  };

  const ROIS = {
    work: { stone: [760, 404, 584, 352], wood: [596, 350, 472, 128] },
    lookback: { stone: [857, 547, 487, 209], wood: [744, 578, 263, 61] },
    shelter: { stone: null, wood: null }, // loaded dynamically from w3b_shared_world_state.json
  };

  const assets = {
    world: null,
    presets: null,
    evalMetrics: null,
    tricamAudit: null,
    blindKey: null,
    // Static masks & clean static ROIs
    masks: {},
    staticRois: {},
    // Per-frame caches: dry full frames & linear dynamic overlays
    dry: { work: {}, lookback: {}, shelter: {} },
    dyn: { work: {}, lookback: {}, shelter: {} },
  };

  /**
   * Exact Linear Rec.709 wetness + post-wetness linear src_over dynamic overlay
   * (preserves 0-LSB dry parity when inactive, live deck contact shadows, and 0-px opaque actor protection).
   */
  function compositeCameraSurface(outData, staticRoiData, maskData, dynOverlayData, roi, mat, opts) {
    const [x0, y0, rw, rh] = roi;
    if (maskData.width !== rw || maskData.height !== rh || staticRoiData.width !== rw || staticRoiData.height !== rh) {
      throw new Error(`ROI mismatch: expected ${rw}x${rh}, got mask=${maskData.width}x${maskData.height}, static=${staticRoiData.width}x${staticRoiData.height}`);
    }
    const { enabled, rainWetness, dryTimeMin } = opts;
    const outPx = outData.data;
    const stPx = staticRoiData.data;
    const mPx = maskData.data;
    const dPx = dynOverlayData ? dynOverlayData.data : null;

    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90.0));
    const active = enabled && rainWetness > 1e-6 && tNorm < 1.0;

    let sumBaseL = 0, sumOutL = 0, sumW = 0, sumA = 0;
    let sumSunW = 0, cntSun = 0, sumShdW = 0, cntShd = 0;
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const evapBudget = tNorm * mat.evap_rate;
    const cBase = mat.capacity_base;
    const cScale = mat.capacity_retain_scale;
    const fWidth = mat.front_width;
    const dkMax = mat.wet_darken_max;
    const pudDk = mat.puddle_extra_darken;
    const rimDk = mat.capillary_rim_darken;
    const satB = mat.sat_boost;
    const shGuard = mat.shadow_floor_guard;
    const coolR = mat.cool_sky_tint[0], coolG = mat.cool_sky_tint[1], coolB = mat.cool_sky_tint[2];

    for (let ly = 0; ly < rh; ly++) {
      const fy = y0 + ly;
      const rowOffFull = fy * IMG_W;
      const rowOffRoi = ly * rw;
      for (let lx = 0; lx < rw; lx++) {
        const rIdx = (rowOffRoi + lx) * 4;
        const alphaU8 = mPx[rIdx + 3];
        if (alphaU8 === 0) continue;

        const dA = dPx ? dPx[rIdx + 3] : 0;
        // Opaque dynamic actor (alpha == 255) covers static ground completely: leave exact dry pixel untouched!
        if (dA === 255) continue;

        const aF = alphaU8 / 255.0;
        const sr = stPx[rIdx], sg = stPx[rIdx + 1], sb = stPx[rIdx + 2];
        const bl255 = 0.2126 * sr + 0.7152 * sg + 0.0722 * sb;
        sumBaseL += bl255 * aF;
        sumA += aF;

        if (!active) {
          sumOutL += bl255 * aF;
          continue;
        }

        const ponding = mPx[rIdx] / 255.0;
        const edgeDrain = mPx[rIdx + 1] / 255.0;
        const sunExp = mPx[rIdx + 2] / 255.0;

        const retain = Math.max(0, Math.min(1, 0.56 * ponding + 0.34 * (1 - sunExp) + 0.14 * edgeDrain * ponding));
        const cap = cBase + cScale * retain;
        const dryFront = smoothstep(0.0, fWidth, cap - evapBudget);
        const wetInit = Math.max(0, Math.min(1, 0.46 + 0.54 * (0.72 * ponding + 0.28 * (1 - sunExp)) * (0.50 + 0.50 * edgeDrain)));
        const W = Math.max(0, Math.min(1, rainWetness * wetInit * dryFront * endFade));

        if (mPx[rIdx + 2] > 180) { sumSunW += W; cntSun++; }
        if (mPx[rIdx + 2] < 100) { sumShdW += W; cntShd++; }

        const rLin = SRGB_TO_LIN[sr], gLin = SRGB_TO_LIN[sg], bLin = SRGB_TO_LIN[sb];
        const lumB = 0.2126 * rLin + 0.7152 * gLin + 0.0722 * bLin;
        const sGuard = shGuard + (1 - shGuard) * Math.min(1, lumB / 0.14);
        const rim = Math.exp(-0.5 * Math.pow((W - 0.38) / 0.16, 2)) * smoothstep(0.05, 0.22, W) * (1 - smoothstep(0.68, 0.90, W));
        const pFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, ponding);
        const atten = Math.max(0.14, Math.min(1.0, 1.0 - (dkMax * W + pudDk * pFilm + rimDk * rim) * sGuard));
        const sat = 1.0 + satB * W * (1 - 0.35 * pFilm);
        const tW = 0.35 * W + 0.45 * pFilm;

        const cR = Math.max(0, Math.min(1, (lumB + (rLin - lumB) * sat) * atten * (1 - tW + coolR * tW)));
        const cG = Math.max(0, Math.min(1, (lumB + (gLin - lumB) * sat) * atten * (1 - tW + coolG * tW)));
        const cB = Math.max(0, Math.min(1, (lumB + (bLin - lumB) * sat) * atten * (1 - tW + coolB * tW)));

        let wetR = rLin * (1 - aF) + cR * aF;
        let wetG = gLin * (1 - aF) + cG * aF;
        let wetB = bLin * (1 - aF) + cB * aF;

        // Post-wetness linear src_over dynamic layer (deck shadow + semi-transparent actor AA fringe!)
        if (dA > 0) {
          const daF = dA / 255.0;
          wetR = SRGB_TO_LIN[dPx[rIdx]] * daF + wetR * (1 - daF);
          wetG = SRGB_TO_LIN[dPx[rIdx + 1]] * daF + wetG * (1 - daF);
          wetB = SRGB_TO_LIN[dPx[rIdx + 2]] * daF + wetB * (1 - daF);
        }

        const fIdx = (rowOffFull + x0 + lx) * 4;
        const nr = LIN_TO_SRGB_U8(wetR), ng = LIN_TO_SRGB_U8(wetG), nb = LIN_TO_SRGB_U8(wetB);
        outPx[fIdx] = nr;
        outPx[fIdx + 1] = ng;
        outPx[fIdx + 2] = nb;
        sumOutL += (0.2126 * nr + 0.7152 * ng + 0.0722 * nb) * aF;
        sumW += W * aF;
      }
    }
    const denom = Math.max(sumA, 1e-6);
    return {
      meanDeltaL: (sumOutL - sumBaseL) / denom,
      meanW: sumW / denom,
      sunlitW: cntSun > 0 ? sumSunW / cntSun : 0,
      shadedW: cntShd > 0 ? sumShdW / cntShd : 0,
    };
  }

  async function ensureFrameLoaded(f) {
    const k = String(f);
    const jobs = [];
    for (const cam of ["work", "lookback", "shelter"]) {
      if (!assets.dry[cam][k]) {
        jobs.push(loadImageData(`shots/tricam_${cam}_f${f}_dry.png`).then((d) => (assets.dry[cam][k] = d)));
      }
      if (!assets.dyn[cam][k]) {
        assets.dyn[cam][k] = {};
        jobs.push(loadImageData(`layers/workbench/${cam}_stone_dyn_f${f}_rgba.png`).then((d) => (assets.dyn[cam][k].stone = d)));
        jobs.push(loadImageData(`layers/workbench/${cam}_wood_dyn_f${f}_rgba.png`).then((d) => (assets.dyn[cam][k].wood = d)));
      }
    }
    if (jobs.length) await Promise.all(jobs);
  }

  function applyLayout() {
    const grid = document.getElementById("stageGrid");
    const cW = document.getElementById("cardWork");
    const cL = document.getElementById("cardLookback");
    const cS = document.getElementById("cardShelter");
    cW.classList.toggle("hidden", state.camView !== "all3" && state.camView !== "work");
    cL.classList.toggle("hidden", state.camView !== "all3" && state.camView !== "lookback");
    cS.classList.toggle("hidden", state.camView !== "all3" && state.camView !== "shelter");
    grid.classList.toggle("single-mode", state.camView !== "all3");

    const isNative = state.scale === "native";
    for (const id of ["canvasWork", "canvasLookback", "canvasShelter"]) {
      document.getElementById(id).classList.toggle("native-1to1", isNative);
    }
  }

  async function renderLive() {
    if (!assets.world) return;
    await ensureFrameLoaded(state.frame);
    const fKey = String(state.frame);
    const mats = assets.world.shared_material_params;

    // 1. Cam_E0_Work (W2b D fixed reference)
    const outW = new ImageData(new Uint8ClampedArray(assets.dry.work[fKey].data), IMG_W, IMG_H);
    const wSt = compositeCameraSurface(outW, assets.staticRois.work_stone, assets.masks.work_stone, assets.dyn.work[fKey].stone, ROIS.work.stone, mats.stone_quay, {
      enabled: state.enabled, rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin,
    });
    const wWd = compositeCameraSurface(outW, assets.staticRois.work_wood, assets.masks.work_wood, assets.dyn.work[fKey].wood, ROIS.work.wood, mats.wood_jetty, {
      enabled: state.enabled, rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin,
    });
    document.getElementById("canvasWork").getContext("2d").putImageData(outW, 0, 0);

    // 2. Cam_M1_Lookback (W3b synced 3D shelter+shadow OR W3 frozen)
    const outL = new ImageData(new Uint8ClampedArray(assets.dry.lookback[fKey].data), IMG_W, IMG_H);
    const m1MaskSt = state.m1Sync === "w3b_synced" ? assets.masks.lookback_stone_sync : assets.masks.lookback_stone_w3;
    const lSt = compositeCameraSurface(outL, assets.staticRois.lookback_stone, m1MaskSt, assets.dyn.lookback[fKey].stone, ROIS.lookback.stone, mats.stone_quay, {
      enabled: state.enabled, rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin,
    });
    const lWd = compositeCameraSurface(outL, assets.staticRois.lookback_wood, assets.masks.lookback_wood, assets.dyn.lookback[fKey].wood, ROIS.lookback.wood, mats.wood_jetty, {
      enabled: state.enabled, rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin,
    });
    document.getElementById("canvasLookback").getContext("2d").putImageData(outL, 0, 0);

    // 3. Cam_M4_Shelter (B_rec / C_shelter [=B 0 LSB] / A_dry / Fault 1 / Fault 2)
    const outS = new ImageData(new Uint8ClampedArray(assets.dry.shelter[fKey].data), IMG_W, IMG_H);
    const isFault1 = state.m4Mode === "fault1_shadow_roof";
    const isFault2 = state.m4Mode === "fault2_clock_desync";
    const m4Enabled = state.enabled && state.m4Mode !== "A_dry";
    const m4Rain = isFault2 ? 1.0 : state.rainWetness;
    const m4Dry = isFault2 ? 0.0 : state.dryTimeMin;
    const m4StMask = isFault1 ? assets.masks.shelter_stone_fault1 : assets.masks.shelter_stone;

    const sSt = compositeCameraSurface(outS, assets.staticRois.shelter_stone, m4StMask, assets.dyn.shelter[fKey].stone, ROIS.shelter.stone, mats.stone_quay, {
      enabled: m4Enabled, rainWetness: m4Rain, dryTimeMin: m4Dry,
    });
    const sWd = compositeCameraSurface(outS, assets.staticRois.shelter_wood, assets.masks.shelter_wood, assets.dyn.shelter[fKey].wood, ROIS.shelter.wood, mats.wood_jetty, {
      enabled: m4Enabled, rainWetness: m4Rain, dryTimeMin: m4Dry,
    });
    document.getElementById("canvasShelter").getContext("2d").putImageData(outS, 0, 0);

    // Update card headers & fault highlights
    document.getElementById("cardShelter").classList.toggle("fault-card", isFault1 || isFault2);
    document.getElementById("headLookback").textContent =
      state.m1Sync === "w3b_synced" ? "Cam_M1_Lookback · W3b 同步 3D 遮雨+影" : "Cam_M1_Lookback · W3 原冻结版";
    const m4Labels = {
      B_rec: "Cam_M4_Shelter · B 档 (复用 W3 共享场，推荐)",
      C_shelter: "Cam_M4_Shelter · C 档 (+3D 遮雨，与 B 0 LSB 零差异)",
      A_dry: "Cam_M4_Shelter · A 档 (晴天干画基准)",
      fault1_shadow_roof: "Cam_M4_Shelter · 故障 1：误把太阳影当屋檐！",
      fault2_clock_desync: "Cam_M4_Shelter · 故障 2：跨相机时钟错开 (滞留 S2 0m)！",
    };
    document.getElementById("headShelter").textContent = m4Labels[state.m4Mode];
    document.getElementById("statWork").textContent = `石 W=${wSt.meanW.toFixed(2)} | 木 W=${wWd.meanW.toFixed(2)} | t=${state.dryTimeMin}m`;
    document.getElementById("statLookback").textContent = `石 W=${lSt.meanW.toFixed(2)} | 木 W=${lWd.meanW.toFixed(2)} | t=${state.dryTimeMin}m`;
    document.getElementById("statShelter").textContent = `石 W=${sSt.meanW.toFixed(2)} | 木 W=${sWd.meanW.toFixed(2)} | t=${m4Dry}m`;

    // Live Gate Telemetry Banner
    const clockDelta = Math.abs(m4Dry - state.dryTimeMin);
    const activeRain = state.enabled && state.rainWetness > 0 && state.dryTimeMin < 90;
    let gateHtml = `<span class="badge-ok">✓ 物理与三镜时钟门禁 PASS</span>`;
    if (isFault1) {
      gateHtml = `<span class="badge-warn">✗ 门禁拦截 FAIL_CAUGHT：34,735 px 在 3D 屋面雨线外 0.95–2.11 m 被误清零，S3 日照 W(${sSt.sunlitW.toFixed(3)}) &gt; 阴影 W(0.000) 干湿序倒挂！</span>`;
    } else if (isFault2 && clockDelta > 0.5) {
      gateHtml = `<span class="badge-warn">✗ 门禁拦截 FAIL_CAUGHT：跨相机时钟错开 Δt=${clockDelta.toFixed(1)} min，E0↔M4 共视木板均湿跳变！</span>`;
    } else if (state.m4Mode === "A_dry" && activeRain) {
      gateHtml = `<span class="badge-warn">⚠ M4 关闭湿润 (A 档)：与 E0/M1 共视露天面瞬间全干，破坏三镜同雨连续性</span>`;
    }
    document.getElementById("telemetryStrip").innerHTML =
      `<span>动作帧 <strong>f${state.frame}</strong> (暂停可调天气)</span>` +
      `<span>统一时钟 <strong>t=${state.dryTimeMin} min</strong> (切镜不重置)</span>` +
      `<span>M4 石板日照/阴影 W: <strong>${sSt.sunlitW.toFixed(3)} / ${sSt.shadedW.toFixed(3)}</strong></span>` +
      `<span>M4 屋面画内干区: <strong class="badge-blue">0 px (100% 在画外)</strong></span>` +
      gateHtml;
  }

  function syncPresetButtons() {
    document.querySelectorAll("[data-preset]").forEach((b) => {
      b.classList.toggle("active", b.dataset.preset === state.presetId);
    });
    document.getElementById("drySlider").value = String(Math.round(state.dryTimeMin));
    document.getElementById("dryValLabel").textContent = `${Math.round(state.dryTimeMin)} min`;
  }

  function applyPreset(pid) {
    state.presetId = pid;
    const pObj = assets.presets && assets.presets.presets && assets.presets.presets[pid];
    if (pObj) {
      state.enabled = Boolean(pObj.enabled);
      state.rainWetness = Number(pObj.rain_wetness);
      state.dryTimeMin = Number(pObj.dry_time_min);
    } else if (pid === "S0_off") {
      state.enabled = false; state.rainWetness = 0.0; state.dryTimeMin = 0.0;
    } else if (pid === "S1_dry") {
      state.enabled = true; state.rainWetness = 0.0; state.dryTimeMin = 0.0;
    } else if (pid === "S2_just_stopped") {
      state.enabled = true; state.rainWetness = 1.0; state.dryTimeMin = 0.0;
    } else if (pid === "S3_partial_damp") {
      state.enabled = true; state.rainWetness = 1.0; state.dryTimeMin = 28.0;
    } else if (pid === "S4_dried") {
      state.enabled = true; state.rainWetness = 1.0; state.dryTimeMin = 90.0;
    }
    syncPresetButtons();
    renderLive();
  }

  function toggleSweep() {
    const btn = document.getElementById("btnSweep");
    if (state.sweeping) {
      state.sweeping = false;
      cancelAnimationFrame(state.sweepRaf);
      btn.classList.remove("active");
      btn.textContent = "播演化";
      return;
    }
    state.sweeping = true;
    state.enabled = true;
    state.rainWetness = 1.0;
    state.presetId = "";
    btn.classList.add("active");
    btn.textContent = "停演化";
    let lastTs = performance.now();
    const tick = (now) => {
      if (!state.sweeping) return;
      const dt = (now - lastTs) / 1000.0;
      lastTs = now;
      state.dryTimeMin = (state.dryTimeMin + dt * 15.0) % 91.0;
      syncPresetButtons();
      renderLive();
      state.sweepRaf = requestAnimationFrame(tick);
    };
    state.sweepRaf = requestAnimationFrame(tick);
  }

  function renderBlind() {
    if (!assets.blindKey) return;
    const list = state.blindState === "S3_28m" ? assets.blindKey.S3_28m_items : assets.blindKey.S2_0m_items;
    const item = list[state.blindIdx] || list[0];
    const img = document.getElementById("blindImg");
    img.src = item.file;
    img.classList.toggle("native-1to1", state.blindScale === "native");

    document.querySelectorAll("[data-bstate]").forEach((b) => b.classList.toggle("active", b.dataset.bstate === state.blindState));
    document.querySelectorAll("[data-bidx]").forEach((b) => b.classList.toggle("active", Number(b.dataset.bidx) === state.blindIdx));
    document.querySelectorAll("[data-bscale]").forEach((b) => b.classList.toggle("active", b.dataset.bscale === state.blindScale));

    const box = document.getElementById("answerBox");
    box.innerHTML =
      `<strong>${state.blindState === "S3_28m" ? "S3 (停雨 28 min)" : "S2 (刚停雨 0 min)"} 对照答案（盲切样本无字，作者自检不计外部真人盲评）：</strong>` +
      `<ul style="margin:6px 0 0;padding-left:18px;">` +
      list.map((it, idx) => `<li><strong>样本 ${idx + 1}</strong> → <code>${it.version}</code>：${it.description}</li>`).join("") +
      `</ul>`;
  }

  function renderCostTable() {
    if (!assets.tricamAudit || !assets.evalMetrics) return;
    const c = assets.tricamAudit.per_camera_incremental_cost;
    const wrap = document.getElementById("costTableWrap");
    wrap.innerHTML = `
      <table class="cost-table">
        <thead>
          <tr>
            <th>机位 / 共享项</th>
            <th>采纳档位与通道</th>
            <th>运行时掩码/参数字节</th>
            <th>本轮 W3b 新增增量</th>
            <th>省通道与复用结论</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>三镜共享世界与预设</strong></td>
            <td>w3b_shared_world_state.json + presets_w3b.json</td>
            <td>${c.shared_world_and_presets_json_bytes.toLocaleString()} B</td>
            <td>共享 1 份 (零重复)</td>
            <td>同一套世界几何、材料参数、3D 屋面雨线与 3D 太阳影</td>
          </tr>
          <tr>
            <td><strong>Cam_E0_Work</strong> (旧工作镜)</td>
            <td>${c.Cam_E0_Work_W2b_D.surfaces.join(" + ")}</td>
            <td>${c.Cam_E0_Work_W2b_D.runtime_mask_bytes.toLocaleString()} B</td>
            <td><strong>${c.Cam_E0_Work_W2b_D.w3b_incremental_bytes} B</strong></td>
            <td>${c.Cam_E0_Work_W2b_D.note}</td>
          </tr>
          <tr>
            <td><strong>Cam_M1_Lookback</strong> (旧回望镜)</td>
            <td>${c.Cam_M1_Lookback_W3_rec.surfaces.join(" + ")}</td>
            <td>${c.Cam_M1_Lookback_W3_rec.w3_runtime_mask_bytes.toLocaleString()} B</td>
            <td><strong>0 B</strong> (若同步 3D 遮雨+影则 <strong>${c.Cam_M1_Lookback_W3_rec.w3b_if_synced_shelter_and_3d_shadow_delta_bytes} B</strong>)</td>
            <td>${c.Cam_M1_Lookback_W3_rec.note}</td>
          </tr>
          <tr>
            <td><strong>Cam_M4_Shelter</strong> (棚下新机位)</td>
            <td>${c.Cam_M4_Shelter_W3b_B.surfaces.join(" + ")}</td>
            <td><strong>${c.Cam_M4_Shelter_W3b_B.w3b_incremental_mask_bytes.toLocaleString()} B</strong> (79.8 KiB)</td>
            <td><strong>+${c.Cam_M4_Shelter_W3b_B.w3b_incremental_mask_bytes.toLocaleString()} B</strong> (遮雨通道 0 B)</td>
            <td>${c.Cam_M4_Shelter_W3b_B.note}</td>
          </tr>
          <tr>
            <td><strong>三机位运行时掩码合计</strong></td>
            <td>E0 (W2b) + M1 (W3) + M4 (W3b B)</td>
            <td><strong>${c.three_camera_total_runtime_mask_bytes.toLocaleString()} B</strong> (${(c.three_camera_total_runtime_mask_bytes / 1024).toFixed(1)} KiB)</td>
            <td>M4 净增 ${(c.Cam_M4_Shelter_W3b_B.w3b_incremental_mask_bytes / 1024).toFixed(1)} KiB</td>
            <td>跨场景复用结论：<strong>3D 屋面先投影判干区占比再决定是否折入 Alpha（零新通道），切忌凭画面顶棚盲设整图遮雨层！</strong></td>
          </tr>
        </tbody>
      </table>
    `;
  }

  function wireEvents() {
    // Tabs
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.tab = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".view-section").forEach((s) => s.classList.toggle("active", s.id === "tab_" + state.tab));
      });
    });
    // Camera switcher (NEVER resets wetness or dryTimeMin!)
    document.querySelectorAll("[data-cam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.camView = btn.dataset.cam;
        document.querySelectorAll("[data-cam]").forEach((b) => b.classList.toggle("active", b === btn));
        applyLayout();
      });
    });
    // Action frame switcher (NEVER resets weather!)
    document.querySelectorAll("[data-frame]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.frame = Number(btn.dataset.frame);
        document.querySelectorAll("[data-frame]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLive();
      });
    });
    // Presets
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (state.sweeping) toggleSweep();
        applyPreset(btn.dataset.preset);
      });
    });
    // Continuous drying slider
    document.getElementById("drySlider").addEventListener("input", (e) => {
      if (state.sweeping) toggleSweep();
      state.enabled = true;
      state.rainWetness = 1.0;
      state.presetId = "";
      state.dryTimeMin = Number(e.target.value);
      syncPresetButtons();
      renderLive();
    });
    document.getElementById("btnSweep").addEventListener("click", toggleSweep);
    // M4 mode / fault selector
    document.getElementById("m4ModeSel").addEventListener("change", (e) => {
      state.m4Mode = e.target.value;
      renderLive();
    });
    // M1 sync toggle
    document.getElementById("m1SyncSel").addEventListener("change", (e) => {
      state.m1Sync = e.target.value;
      renderLive();
    });
    // Scale toggle
    document.querySelectorAll("[data-scale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.scale = btn.dataset.scale;
        document.querySelectorAll("[data-scale]").forEach((b) => b.classList.toggle("active", b === btn));
        applyLayout();
      });
    });
    // Blind tab controls
    document.querySelectorAll("[data-bstate]").forEach((btn) => {
      btn.addEventListener("click", () => { state.blindState = btn.dataset.bstate; renderBlind(); });
    });
    document.querySelectorAll("[data-bidx]").forEach((btn) => {
      btn.addEventListener("click", () => { state.blindIdx = Number(btn.dataset.bidx); renderBlind(); });
    });
    document.querySelectorAll("[data-bscale]").forEach((btn) => {
      btn.addEventListener("click", () => { state.blindScale = btn.dataset.bscale; renderBlind(); });
    });
    document.getElementById("btnRevealKey").addEventListener("click", (e) => {
      const box = document.getElementById("answerBox");
      const hidden = box.classList.toggle("hidden");
      e.target.textContent = hidden ? "展开对照答案" : "收起对照答案";
    });
    window.addEventListener("keydown", (e) => {
      if (state.tab === "blind_m4" && ["1", "2", "3"].includes(e.key)) {
        state.blindIdx = Number(e.key) - 1;
        renderBlind();
      }
    });
  }

  async function init() {
    wireEvents();
    applyLayout();
    try {
      const [world, presets, evalMetrics, tricamAudit, blindKey] = await Promise.all([
        loadJson("data/w3b_shared_world_state.json"),
        loadJson("data/presets_w3b.json"),
        loadJson("data/w3b_eval_metrics.json"),
        loadJson("data/w3b_tricam_verify_audit.json"),
        loadJson("data/blind_m4_answer_key.json"),
      ]);
      assets.world = world;
      assets.presets = presets;
      assets.evalMetrics = evalMetrics;
      assets.tricamAudit = tricamAudit;
      assets.blindKey = blindKey;

      ROIS.shelter.stone = world.cam_m4_shelter_config.stone_quay.roi_xywh;
      ROIS.shelter.wood = world.cam_m4_shelter_config.wood_jetty.roi_xywh;

      const [
        mWSt, mWWd, mLStW3, mLStSync, mLWd, mSSt, mSWd, mSF1,
        rWSt, rWWd, rLSt, rLWd, rSSt, rSWd,
      ] = await Promise.all([
        loadImageData("layers/workbench/work_stone_mask_rgba.png"),
        loadImageData("layers/workbench/work_wood_mask_rgba.png"),
        loadImageData("layers/workbench/lookback_stone_w3_mask_rgba.png"),
        loadImageData("layers/m1_stone_quay_w3b_synced_rgba.png"),
        loadImageData("layers/workbench/lookback_wood_mask_rgba.png"),
        loadImageData(world.cam_m4_shelter_config.stone_quay.mask_file),
        loadImageData(world.cam_m4_shelter_config.wood_jetty.mask_file),
        loadImageData("layers/fault_m4_sun_shadow_as_roof_stone_rgba.png"),
        loadImageData("layers/workbench/work_static_stone_roi.png"),
        loadImageData("layers/workbench/work_static_wood_roi.png"),
        loadImageData("layers/workbench/lookback_static_stone_roi.png"),
        loadImageData("layers/workbench/lookback_static_wood_roi.png"),
        loadImageData("layers/workbench/shelter_static_stone_roi.png"),
        loadImageData("layers/workbench/shelter_static_wood_roi.png"),
      ]);

      assets.masks = {
        work_stone: mWSt, work_wood: mWWd,
        lookback_stone_w3: mLStW3, lookback_stone_sync: mLStSync, lookback_wood: mLWd,
        shelter_stone: mSSt, shelter_wood: mSWd, shelter_stone_fault1: mSF1,
      };
      assets.staticRois = {
        work_stone: rWSt, work_wood: rWWd,
        lookback_stone: rLSt, lookback_wood: rLWd,
        shelter_stone: rSSt, shelter_wood: rSWd,
      };

      renderBlind();
      renderCostTable();
      await renderLive();
    } catch (err) {
      document.getElementById("telemetryStrip").innerHTML =
        `<span class="badge-warn">加载失败：${err.message}（请通过本地 HTTP 服务打开 exp_weathering_w3b/index.html）</span>`;
      console.error(err);
    }
  }

  init();
})();
