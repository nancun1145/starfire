(() => {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;

  // Precompute sRGB <-> Linear Rec.709 LUTs matching W2 / M1b / E6
  const U8_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const c = i / 255.0;
    U8_TO_LIN[i] = c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }
  const LIN_TO_U8_N = 4096;
  const LIN_TO_U8 = new Uint8Array(LIN_TO_U8_N + 1);
  for (let i = 0; i <= LIN_TO_U8_N; i++) {
    const x = i / LIN_TO_U8_N;
    const s = x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1 / 2.4) - 0.055;
    LIN_TO_U8[i] = Math.max(0, Math.min(255, Math.round(s * 255)));
  }
  function linToU8(x) {
    if (x <= 0) return 0;
    if (x >= 1) return 255;
    return LIN_TO_U8[(x * LIN_TO_U8_N + 0.5) | 0];
  }
  function smoothstep(e0, e1, x) {
    const t = Math.max(0, Math.min(1, (x - e0) / Math.max(e1 - e0, 1e-6)));
    return t * t * (3 - 2 * t);
  }

  const BLIND_SPOTS = {
    full: [0, 0, IMG_W, IMG_H],
    stone_crown: [1030, 540, 128, 108],
    stone_main_seam: [904, 556, 136, 114],
    wood_plank: [768, 368, 112, 72],
    wood_joint_nail: [888, 384, 112, 76],
  };
  const E6_SPOTS = {
    full: [0, 0, IMG_W, IMG_H],
    lamp: [1032, 372, 180, 144],
    feet: [640, 280, 220, 176],
    wood_deck: [596, 348, 472, 130],
    waterline: [772, 530, 240, 192],
  };

  const state = {
    tab: "blind",          // 'blind' | 'e6' | 'live' | 'video'
    blindIdx: 1,           // 1 | 2 | 3
    blindDry: false,       // true -> show A dry plate
    revealKey: false,
    blindSpot: "full",
    e6Frame: 161,          // 111 | 130 | 136 | 161
    e6Mode: "wet",         // 'wet' | 'dry' | 'split'
    e6SplitPct: 50,
    e6Spot: "full",
    livePreset: "S3_partial_damp",
    liveEnabled: true,
    liveRain: 1.0,
    liveDryMin: 28.0,
    stoneOn: true,
    woodOn: true,
    faultOn: false,
    liveView: "composite",
    uiHidden: false,
  };

  const canvas = document.getElementById("mainCanvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const offCanvas = document.createElement("canvas");
  offCanvas.width = IMG_W;
  offCanvas.height = IMG_H;
  const offCtx = offCanvas.getContext("2d", { willReadFrequently: true });

  const assets = {
    blind: {},
    dryPlate: null,
    e6Dry: {},
    e6Wet: {},
    overlapBoard: null,
    macroImg: {},
    detailImg: {},
    specs: {},
    presetsDoc: null,
    answerKey: null,
    s3Metrics: null,
    e6Metrics: null,
    surfaces: {},
    faultMaskData: null,
    baseFullData: null,
    workBuf: null,
  };

  let lastTelemetry = {};

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error(`Failed to load ${url}`));
      img.src = url;
    });
  }

  function imgToData(img) {
    const c = document.createElement("canvas");
    c.width = img.naturalWidth || img.width;
    c.height = img.naturalHeight || img.height;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.drawImage(img, 0, 0);
    return x.getImageData(0, 0, c.width, c.height);
  }

  function drawCroppedToMain(srcCanvasOrImg, rect, pixelated = false) {
    const [sx, sy, sw, sh] = rect;
    canvas.classList.toggle("pixelated", pixelated);
    ctx.imageSmoothingEnabled = !pixelated;
    ctx.clearRect(0, 0, IMG_W, IMG_H);
    if (sx === 0 && sy === 0 && sw === IMG_W && sh === IMG_H) {
      ctx.drawImage(srcCanvasOrImg, 0, 0, IMG_W, IMG_H);
      return;
    }
    const scale = Math.min(IMG_W / sw, IMG_H / sh);
    const dw = Math.round(sw * scale);
    const dh = Math.round(sh * scale);
    const dx = Math.floor((IMG_W - dw) / 2);
    const dy = Math.floor((IMG_H - dh) / 2);
    ctx.fillStyle = "#0a0d12";
    ctx.fillRect(0, 0, IMG_W, IMG_H);
    ctx.drawImage(srcCanvasOrImg, sx, sy, sw, sh, dx, dy, dw, dh);
  }

  function compositeSurfaceLive(surf, maskData, dstFull, enabled, rainWet, dryMin) {
    const [x0, y0, rw, rh] = surf.roi;
    const mat = surf.spec.material_params_D;
    const m = maskData.data;
    const pr = surf.protData.data;
    const bFull = assets.baseFullData.data;
    const tNorm = Math.max(0, Math.min(1, dryMin / 90.0));
    const rain = Math.max(0, Math.min(1, rainWet));
    const active = enabled && rain > 1e-6 && tNorm < 1.0;

    let protChanged = 0;
    let sumBaseL = 0, sumOutL = 0, sumA = 0;

    if (!active) {
      return { deltaL: 0, protChanged: 0 };
    }

    const capBase = mat.capacity_base;
    const capScale = mat.capacity_retain_scale;
    const frontW = mat.front_width;
    const evapBudget = tNorm * mat.evap_rate;
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const wDarkMax = mat.wet_darken_max;
    const pudExtra = mat.puddle_extra_darken;
    const capRim = mat.capillary_rim_darken;
    const satBoost = mat.sat_boost;
    const shGuard = mat.shadow_floor_guard;
    const coolR = mat.cool_sky_tint[0], coolG = mat.cool_sky_tint[1], coolB = mat.cool_sky_tint[2];

    for (let y = 0; y < rh; y++) {
      const fy = y0 + y;
      for (let x = 0; x < rw; x++) {
        const p4 = (y * rw + x) * 4;
        const aU8 = m[p4 + 3];
        if (aU8 === 0) continue;
        const aF = aU8 / 255.0;
        const f4 = (fy * IMG_W + (x0 + x)) * 4;
        const br = bFull[f4], bg = bFull[f4 + 1], bb = bFull[f4 + 2];

        const ponding = m[p4] / 255.0;
        const edgeDrain = m[p4 + 1] / 255.0;
        const sunExp = m[p4 + 2] / 255.0;

        const retain = Math.max(0, Math.min(1, 0.56 * ponding + 0.34 * (1 - sunExp) + 0.14 * edgeDrain * ponding));
        const capacity = capBase + capScale * retain;
        const dryFront = smoothstep(0, frontW, capacity - evapBudget);
        const wetInit = Math.max(0, Math.min(1, 0.46 + 0.54 * (0.72 * ponding + 0.28 * (1 - sunExp)) * (0.5 + 0.5 * edgeDrain)));
        const W = Math.max(0, Math.min(1, rain * wetInit * dryFront * endFade));

        const lr = U8_TO_LIN[br], lg = U8_TO_LIN[bg], lb = U8_TO_LIN[bb];
        const lumB = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
        const sGuard = shGuard + (1 - shGuard) * Math.min(1, lumB / 0.14);
        const rim = Math.exp(-0.5 * Math.pow((W - 0.38) / 0.16, 2)) * smoothstep(0.05, 0.22, W) * (1 - smoothstep(0.68, 0.90, W));
        const pFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, ponding);
        const dark = (wDarkMax * W + pudExtra * pFilm + capRim * rim) * sGuard;
        const atten = Math.max(0.14, Math.min(1, 1 - dark));
        const sat = 1 + satBoost * W * (1 - 0.35 * pFilm);
        const tw = 0.35 * W + 0.45 * pFilm;
        const tr = 1 - tw + coolR * tw;
        const tg = 1 - tw + coolG * tw;
        const tb = 1 - tw + coolB * tw;

        const wr = Math.max(0, Math.min(1, (lumB + (lr - lumB) * sat) * atten * tr));
        const wg = Math.max(0, Math.min(1, (lumB + (lg - lumB) * sat) * atten * tg));
        const wb = Math.max(0, Math.min(1, (lumB + (lb - lumB) * sat) * atten * tb));

        const or = linToU8(lr * (1 - aF) + wr * aF);
        const og = linToU8(lg * (1 - aF) + wg * aF);
        const ob = linToU8(lb * (1 - aF) + wb * aF);

        if (pr[p4] > 0 && (or !== br || og !== bg || ob !== bb)) {
          protChanged++;
          // Visual red highlight in fault mode
          dstFull[f4] = Math.min(255, Math.round(or * 0.45 + 255 * 0.55));
          dstFull[f4 + 1] = Math.round(og * 0.45 + 42 * 0.55);
          dstFull[f4 + 2] = Math.round(ob * 0.45 + 50 * 0.55);
        } else {
          dstFull[f4] = or;
          dstFull[f4 + 1] = og;
          dstFull[f4 + 2] = ob;
        }
        sumBaseL += (0.2126 * br + 0.7152 * bg + 0.0722 * bb) * aF;
        sumOutL += (0.2126 * or + 0.7152 * og + 0.0722 * ob) * aF;
        sumA += aF;
      }
    }
    return {
      deltaL: sumA > 0 ? (sumOutL - sumBaseL) / sumA : 0,
      protChanged,
    };
  }

  function renderTelemetry() {
    const box = document.getElementById("telemetryBox");
    const rows = [];
    if (state.tab === "blind") {
      const st = assets.s3Metrics.surfaces.stone_quay;
      const wd = assets.s3Metrics.surfaces.wood_jetty;
      rows.push(["当前画面", state.blindDry ? "A · M1b 干画基准" : `盲测 ${state.blindIdx}（画布无标签）`, "ok"]);
      rows.push(["石岸 B/C/D ΔL 偏差", `${st.mean_luma_errors_255.max_BCD_spread} / 255`, "ok"]);
      rows.push(["木栈桥 B/C/D ΔL 偏差", `${wd.mean_luma_errors_255.max_BCD_spread} / 255`, "ok"]);
      rows.push(["石岸日照黑点降幅", `-${st.sunlit_speckle_suppression.hf_darkening_reduction_pct}%`, "ok"]);
      rows.push(["木板日照黑点降幅", `-${wd.sunlit_speckle_suppression.hf_darkening_reduction_pct}%`, "ok"]);
      rows.push(["真人盲评状态", "未测（仅提供盲切入口）", "warn"]);
    } else if (state.tab === "e6") {
      const fk = `f${state.e6Frame}`;
      const fm = assets.e6Metrics.per_frame[fk];
      const pr = fm.protection_dry_vs_wet_S3_D;
      const stab = assets.e6Metrics.static_ground_stability_across_4_frames;
      rows.push(["E6 成片 B 帧号", `${fk} (${fm.phaseE6})`, "ok"]);
      rows.push(["水域 / 桥石变动", `${pr.water_changed_px} / ${pr.bridge_stone_changed_px} px`, "ok"]);
      rows.push(["不透明动层变动", `${pr.opaque_dynamic_actors_changed_px} px`, "ok"]);
      rows.push(["半透明动层边（另列）", `${pr.semi_transparent_dynamic_edges_changed_px} px (max ${pr.semi_transparent_dynamic_edges_max_diff_lsb})`, "warn"]);
      rows.push(["湿木板动态影", `${pr.dynamic_deck_shadow_over_wet_wood_px} px`, ""]);
      rows.push(["静止地面跨帧漂移", `${stab.drifted_px} px (max ${stab.max_drift_lsb} LSB)`, "ok"]);
      rows.push(["全关 / 干透复原差", `0 / 0 LSB`, "ok"]);
    } else if (state.tab === "live") {
      rows.push(["干湿状态", state.liveEnabled ? `${state.liveDryMin.toFixed(1)} min (rain=${state.liveRain})` : "全关复原", "ok"]);
      rows.push(["石岸 D ΔL", `${(lastTelemetry.stoneDeltaL || 0).toFixed(2)} / 255`, ""]);
      rows.push(["木栈桥 D ΔL", `${(lastTelemetry.woodDeltaL || 0).toFixed(2)} / 255`, ""]);
      rows.push(["保护区越界像素", `${lastTelemetry.totalProtChanged || 0} px`, (lastTelemetry.totalProtChanged || 0) > 0 ? "bad" : "ok"]);
      rows.push(["软件合成耗时", `${(lastTelemetry.frameMs || 0).toFixed(1)} ms (Canvas2D CPU)`, ""]);
      rows.push(["去掉木板可省运行图", "41,296 B (40.3 KiB)", "warn"]);
    } else {
      rows.push(["胜出组合", "石岸 D + 木栈桥 D", "ok"]);
      rows.push(["视频规格", "1344×756 · 24fps · 12.0s", ""]);
      rows.push(["动作与干湿时钟", "完全分离（S3 恒定 28m 切 4 帧）", "ok"]);
      rows.push(["真机 GPU 帧率", "未测", "warn"]);
    }
    box.innerHTML = rows.map(([k, v, cls]) => `<div class="kv"><span>${k}</span><strong class="${cls}">${v}</strong></div>`).join("");
  }

  function render() {
    const t0 = performance.now();
    const isVideo = state.tab === "video";
    canvas.style.display = isVideo ? "none" : "block";
    document.getElementById("videoWrap").classList.toggle("show", isVideo);

    if (state.tab === "blind") {
      const img = state.blindDry ? assets.dryPlate : assets.blind[state.blindIdx];
      const rect = BLIND_SPOTS[state.blindSpot] || BLIND_SPOTS.full;
      drawCroppedToMain(img, rect, state.blindSpot !== "full");
      lastTelemetry = {
        tab: "blind",
        blindIdx: state.blindIdx,
        blindDry: state.blindDry,
        blindSpot: state.blindSpot,
        frameMs: performance.now() - t0,
      };
    } else if (state.tab === "e6") {
      const dryImg = assets.e6Dry[state.e6Frame];
      const wetImg = assets.e6Wet[state.e6Frame];
      offCtx.clearRect(0, 0, IMG_W, IMG_H);
      if (state.e6Mode === "dry") {
        offCtx.drawImage(dryImg, 0, 0);
      } else if (state.e6Mode === "wet") {
        offCtx.drawImage(wetImg, 0, 0);
      } else {
        const splitX = Math.round((state.e6SplitPct / 100) * IMG_W);
        offCtx.drawImage(wetImg, 0, 0);
        if (splitX > 0) {
          offCtx.drawImage(dryImg, 0, 0, splitX, IMG_H, 0, 0, splitX, IMG_H);
        }
        offCtx.strokeStyle = "#5ee0a0";
        offCtx.lineWidth = 2;
        offCtx.beginPath();
        offCtx.moveTo(splitX + 0.5, 0);
        offCtx.lineTo(splitX + 0.5, IMG_H);
        offCtx.stroke();
      }
      const rect = E6_SPOTS[state.e6Spot] || E6_SPOTS.full;
      drawCroppedToMain(offCanvas, rect, false);
      lastTelemetry = {
        tab: "e6",
        e6Frame: state.e6Frame,
        e6Mode: state.e6Mode,
        e6Spot: state.e6Spot,
        frameMs: performance.now() - t0,
      };
    } else if (state.tab === "live") {
      if (state.liveView === "overlap_board") {
        drawCroppedToMain(assets.overlapBoard, [0, 0, assets.overlapBoard.naturalWidth, assets.overlapBoard.naturalHeight], false);
        lastTelemetry = { tab: "live", liveView: state.liveView, totalProtChanged: 0, frameMs: performance.now() - t0 };
      } else if (state.liveView.startsWith("macro_") || state.liveView.startsWith("detail_")) {
        const isMacro = state.liveView.startsWith("macro_");
        const sid = state.liveView.endsWith("stone") ? "stone_quay" : "wood_jetty";
        const img = isMacro ? assets.macroImg[sid] : assets.detailImg[sid];
        offCtx.fillStyle = "#0e1218";
        offCtx.fillRect(0, 0, IMG_W, IMG_H);
        const [rx, ry, rw, rh] = assets.surfaces[sid].roi;
        offCtx.drawImage(assets.dryPlate, 0, 0);
        offCtx.fillStyle = "rgba(10,14,20,0.72)";
        offCtx.fillRect(0, 0, IMG_W, IMG_H);
        offCtx.drawImage(img, rx, ry, rw, rh);
        drawCroppedToMain(offCanvas, [rx, ry, rw, rh], false);
        lastTelemetry = { tab: "live", liveView: state.liveView, totalProtChanged: 0, frameMs: performance.now() - t0 };
      } else {
        // Real-time Canvas2D Linear Rec.709 compositing
        assets.workBuf.data.set(assets.baseFullData.data);
        let stTel = { deltaL: 0, protChanged: 0 };
        let wdTel = { deltaL: 0, protChanged: 0 };
        if (state.stoneOn) {
          const mUse = state.faultOn ? assets.faultMaskData : assets.surfaces.stone_quay.maskData;
          stTel = compositeSurfaceLive(assets.surfaces.stone_quay, mUse, assets.workBuf.data, state.liveEnabled, state.liveRain, state.liveDryMin);
        }
        if (state.woodOn) {
          wdTel = compositeSurfaceLive(assets.surfaces.wood_jetty, assets.surfaces.wood_jetty.maskData, assets.workBuf.data, state.liveEnabled, state.liveRain, state.liveDryMin);
        }
        offCtx.putImageData(assets.workBuf, 0, 0);
        drawCroppedToMain(offCanvas, [0, 0, IMG_W, IMG_H], false);
        lastTelemetry = {
          tab: "live",
          liveView: "composite",
          livePreset: state.livePreset,
          liveDryMin: state.liveDryMin,
          stoneDeltaL: stTel.deltaL,
          woodDeltaL: wdTel.deltaL,
          stoneProtChanged: stTel.protChanged,
          woodProtChanged: wdTel.protChanged,
          totalProtChanged: stTel.protChanged + wdTel.protChanged,
          faultOn: state.faultOn,
          frameMs: performance.now() - t0,
        };
      }
    } else {
      lastTelemetry = { tab: "video", frameMs: performance.now() - t0 };
    }
    renderTelemetry();
  }

  function syncUI() {
    document.body.classList.toggle("ui-hidden", state.uiHidden);
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === state.tab));
    document.getElementById("panelBlind").classList.toggle("hidden", state.tab !== "blind");
    document.getElementById("panelE6").classList.toggle("hidden", state.tab !== "e6");
    document.getElementById("panelLive").classList.toggle("hidden", state.tab !== "live");
    document.getElementById("panelVideo").classList.toggle("hidden", state.tab !== "video");

    document.querySelectorAll(".blind-btn").forEach(b => b.classList.toggle("active", !state.blindDry && Number(b.dataset.blind) === state.blindIdx));
    document.getElementById("btnDryToggle").classList.toggle("warn-active", state.blindDry);
    document.getElementById("btnRevealKey").classList.toggle("active", state.revealKey);
    document.getElementById("answerBox").classList.toggle("show", state.revealKey);
    document.querySelectorAll(".spot-btn").forEach(b => b.classList.toggle("active", b.dataset.spot === state.blindSpot));

    document.querySelectorAll(".e6-frame-btn").forEach(b => b.classList.toggle("active", Number(b.dataset.frame) === state.e6Frame));
    document.getElementById("btnE6Wet").classList.toggle("active", state.e6Mode === "wet");
    document.getElementById("btnE6Dry").classList.toggle("warn-active", state.e6Mode === "dry");
    document.getElementById("btnE6Split").classList.toggle("active", state.e6Mode === "split");
    document.getElementById("e6SplitWrap").style.display = state.e6Mode === "split" ? "flex" : "none";
    document.getElementById("e6SplitSlider").value = state.e6SplitPct;
    document.getElementById("e6SplitVal").textContent = `${state.e6SplitPct}%`;
    document.querySelectorAll(".e6-spot-btn").forEach(b => b.classList.toggle("active", b.dataset.e6spot === state.e6Spot));

    document.querySelectorAll(".live-preset-btn").forEach(b => b.classList.toggle("active", b.dataset.pid === state.livePreset));
    document.getElementById("liveDrySlider").value = state.liveDryMin;
    document.getElementById("liveDryVal").textContent = `${state.liveDryMin.toFixed(1)} min`;
    document.getElementById("btnSurfStone").classList.toggle("active", state.stoneOn);
    document.getElementById("btnSurfStone").textContent = state.stoneOn ? "石岸 D：开" : "石岸 D：关";
    document.getElementById("btnSurfWood").classList.toggle("active", state.woodOn);
    document.getElementById("btnSurfWood").textContent = state.woodOn ? "木栈桥 D：开" : "木栈桥 D：关";
    document.getElementById("btnFaultToggle").classList.toggle("danger-active", state.faultOn);
    document.getElementById("liveViewSelect").value = state.liveView;
  }

  function applyLivePreset(pid) {
    const p = assets.presetsDoc.presets.find(x => x.id === pid);
    if (!p) return;
    state.livePreset = p.id;
    state.liveEnabled = p.enabled;
    state.liveRain = p.rain_wetness;
    state.liveDryMin = p.dry_time_min;
    syncUI();
    render();
  }

  function bindEvents() {
    document.querySelectorAll(".tab-btn").forEach(b => b.addEventListener("click", () => { state.tab = b.dataset.tab; syncUI(); render(); }));
    document.getElementById("btnHideUi").addEventListener("click", () => { state.uiHidden = !state.uiHidden; syncUI(); });

    document.querySelectorAll(".blind-btn").forEach(b => b.addEventListener("click", () => { state.blindIdx = Number(b.dataset.blind); state.blindDry = false; syncUI(); render(); }));
    document.getElementById("btnDryToggle").addEventListener("click", () => { state.blindDry = !state.blindDry; syncUI(); render(); });
    document.getElementById("btnRevealKey").addEventListener("click", () => { state.revealKey = !state.revealKey; syncUI(); });
    document.querySelectorAll(".spot-btn").forEach(b => b.addEventListener("click", () => { state.blindSpot = b.dataset.spot; syncUI(); render(); }));

    document.querySelectorAll(".e6-frame-btn").forEach(b => b.addEventListener("click", () => { state.e6Frame = Number(b.dataset.frame); syncUI(); render(); }));
    document.getElementById("btnE6Wet").addEventListener("click", () => { state.e6Mode = "wet"; syncUI(); render(); });
    document.getElementById("btnE6Dry").addEventListener("click", () => { state.e6Mode = "dry"; syncUI(); render(); });
    document.getElementById("btnE6Split").addEventListener("click", () => { state.e6Mode = "split"; syncUI(); render(); });
    document.getElementById("e6SplitSlider").addEventListener("input", e => { state.e6SplitPct = Number(e.target.value); syncUI(); render(); });
    document.querySelectorAll(".e6-spot-btn").forEach(b => b.addEventListener("click", () => { state.e6Spot = b.dataset.e6spot; syncUI(); render(); }));

    document.getElementById("liveDrySlider").addEventListener("input", e => {
      state.livePreset = "custom";
      state.liveEnabled = true;
      state.liveRain = 1.0;
      state.liveDryMin = Number(e.target.value);
      syncUI();
      render();
    });
    document.getElementById("btnSurfStone").addEventListener("click", () => { state.stoneOn = !state.stoneOn; syncUI(); render(); });
    document.getElementById("btnSurfWood").addEventListener("click", () => { state.woodOn = !state.woodOn; syncUI(); render(); });
    document.getElementById("btnFaultToggle").addEventListener("click", () => { state.faultOn = !state.faultOn; if (state.faultOn) { state.liveEnabled = true; state.liveRain = 1.0; state.liveDryMin = 0.0; state.livePreset = "S2_just_stopped"; } syncUI(); render(); });
    document.getElementById("liveViewSelect").addEventListener("change", e => { state.liveView = e.target.value; syncUI(); render(); });

    document.querySelectorAll(".evo-jump").forEach(b => b.addEventListener("click", () => {
      const v = document.getElementById("evoVideo");
      v.currentTime = Number(b.dataset.sec);
      v.pause();
    }));

    window.addEventListener("keydown", e => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
      if (e.key === "1" || e.key === "2" || e.key === "3") {
        state.tab = "blind";
        state.blindIdx = Number(e.key);
        state.blindDry = false;
        syncUI(); render();
      } else if (e.key === "a" || e.key === "A") {
        if (state.tab === "blind") { state.blindDry = !state.blindDry; }
        else if (state.tab === "e6") { state.e6Mode = state.e6Mode === "dry" ? "wet" : "dry"; }
        syncUI(); render();
      } else if (e.key === "h" || e.key === "H") {
        state.uiHidden = !state.uiHidden;
        syncUI();
      } else if (e.key === "r" || e.key === "R") {
        state.tab = "blind"; state.blindIdx = 1; state.blindDry = false; state.blindSpot = "full"; state.uiHidden = false;
        syncUI(); render();
      }
    });
  }

  async function init() {
    try {
      bindEvents();
      const [presetsDoc, answerKey, s3Metrics, e6Metrics, stSpec, wdSpec] = await Promise.all([
        fetch("./data/presets_w2b.json").then(r => r.json()),
        fetch("./data/blind_answer_key.json").then(r => r.json()),
        fetch("./data/w2b_s3_metrics.json").then(r => r.json()),
        fetch("./data/w2b_e6_verification.json").then(r => r.json()),
        fetch("./data/stone_quay_w2b.json").then(r => r.json()),
        fetch("./data/wood_jetty_w2b.json").then(r => r.json()),
      ]);
      assets.presetsDoc = presetsDoc;
      assets.answerKey = answerKey;
      assets.s3Metrics = s3Metrics;
      assets.e6Metrics = e6Metrics;
      assets.specs = { stone_quay: stSpec, wood_jetty: wdSpec };

      // Populate blind answer box (hidden until user clicks reveal)
      document.getElementById("answerBox").innerHTML = answerKey.items
        .map((it, idx) => `<div><strong>盲测 ${idx + 1}</strong> = <code>${it.version}</code> · ${it.description}</div>`)
        .join("");

      // Populate live presets
      const prow = document.getElementById("livePresetRow");
      presetsDoc.presets.forEach(p => {
        const b = document.createElement("button");
        b.className = "live-preset-btn";
        b.dataset.pid = p.id;
        b.textContent = p.label_zh;
        b.addEventListener("click", () => applyLivePreset(p.id));
        prow.appendChild(b);
      });

      // Load images (100% self-contained inside exp_weathering_w2b/ — opens cleanly from an isolated clean directory!)
      const [b1, b2, b3, dryP, ovB,
        f111d, f111w, f130d, f130w, f136d, f136w, f161d, f161w,
        stMask, stProt, stMacro, stDetail,
        wdMask, wdProt, wdMacro, wdDetail,
        faultImg
      ] = await Promise.all([
        loadImage("./shots/blind_S3_01.png"),
        loadImage("./shots/blind_S3_02.png"),
        loadImage("./shots/blind_S3_03.png"),
        loadImage("./shots/native_S3_A_dry.png"),
        loadImage("./shots/board0_m1b_w2_overlap_audit.png"),
        loadImage("./shots/e6_f111_dry.png"), loadImage("./shots/e6_f111_wet_D.png"),
        loadImage("./shots/e6_f130_dry.png"), loadImage("./shots/e6_f130_wet_D.png"),
        loadImage("./shots/e6_f136_dry.png"), loadImage("./shots/e6_f136_wet_D.png"),
        loadImage("./shots/e6_f161_dry.png"), loadImage("./shots/e6_f161_wet_D.png"),
        loadImage("./layers/stone_quay_D_mask_rgba.png"),
        loadImage("./layers/stone_quay_protected_roi.png"),
        loadImage("./layers/stone_quay_D_macro_contrib.png"),
        loadImage("./layers/stone_quay_D_detail_contrib.png"),
        loadImage("./layers/wood_jetty_D_mask_rgba.png"),
        loadImage("./layers/wood_jetty_protected_roi.png"),
        loadImage("./layers/wood_jetty_D_macro_contrib.png"),
        loadImage("./layers/wood_jetty_D_detail_contrib.png"),
        loadImage("./layers/fault_expanded_stone_quay_D_rgba.png"),
      ]);

      assets.blind = { 1: b1, 2: b2, 3: b3 };
      assets.dryPlate = dryP;
      assets.overlapBoard = ovB;
      assets.e6Dry = { 111: f111d, 130: f130d, 136: f136d, 161: f161d };
      assets.e6Wet = { 111: f111w, 130: f130w, 136: f136w, 161: f161w };
      assets.macroImg = { stone_quay: stMacro, wood_jetty: wdMacro };
      assets.detailImg = { stone_quay: stDetail, wood_jetty: wdDetail };
      assets.baseFullData = imgToData(dryP);
      assets.workBuf = new ImageData(IMG_W, IMG_H);
      assets.faultMaskData = imgToData(faultImg);
      assets.surfaces = {
        stone_quay: { spec: stSpec, roi: stSpec.roi_xywh, maskData: imgToData(stMask), protData: imgToData(stProt) },
        wood_jetty: { spec: wdSpec, roi: wdSpec.roi_xywh, maskData: imgToData(wdMask), protData: imgToData(wdProt) },
      };

      // Parse URL parameters
      const q = new URLSearchParams(window.location.search);
      if (q.has("tab")) state.tab = q.get("tab");
      if (q.has("blind")) state.blindIdx = Number(q.get("blind"));
      if (q.get("dry") === "1") state.blindDry = true;
      if (q.get("reveal") === "1") state.revealKey = true;
      if (q.has("spot")) state.blindSpot = q.get("spot");
      if (q.has("frame")) state.e6Frame = Number(q.get("frame"));
      if (q.has("e6mode")) state.e6Mode = q.get("e6mode");
      if (q.has("e6spot")) state.e6Spot = q.get("e6spot");
      if (q.get("fault") === "1") state.faultOn = true;
      if (q.get("ui") === "0") state.uiHidden = true;
      if (q.has("state")) applyLivePreset(q.get("state"));
      else { syncUI(); render(); }

      window.__W2B_API__ = {
        ready: true,
        setState: opts => {
          Object.assign(state, opts);
          if (opts.livePreset && opts.livePreset !== "custom") {
            applyLivePreset(opts.livePreset);
          } else {
            syncUI();
            render();
          }
          return { ...lastTelemetry, state: { ...state } };
        },
        getTelemetry: () => ({ ...lastTelemetry, state: { ...state } }),
        getCanvasHash: () => {
          const d = ctx.getImageData(0, 0, IMG_W, IMG_H).data;
          let h = 2166136261 >>> 0;
          for (let i = 0; i < d.length; i += 16) {
            h ^= d[i]; h = Math.imul(h, 16777619) >>> 0;
            h ^= d[i + 1]; h = Math.imul(h, 16777619) >>> 0;
            h ^= d[i + 2]; h = Math.imul(h, 16777619) >>> 0;
          }
          return h.toString(16).padStart(8, "0");
        },
        measureLiveFrameMs: (runs = 8) => {
          const times = [];
          for (let i = 0; i < runs; i++) {
            const t0 = performance.now();
            render();
            times.push(performance.now() - t0);
          }
          times.sort((a, b) => a - b);
          return {
            medianMs: Number(times[Math.floor(times.length / 2)].toFixed(2)),
            maxMs: Number(times[times.length - 1].toFixed(2)),
          };
        },
      };
    } catch (err) {
      document.getElementById("loadBannerMsg").textContent = String(err);
      document.getElementById("loadBanner").classList.add("show");
      console.error(err);
    }
  }

  init();
})();
