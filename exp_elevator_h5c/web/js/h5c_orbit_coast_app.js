/**
 * Starfire Experiment H5c (04-H5c-GpuBenchAndCoast) — 4-Tier Coast-to-Ring Interactive App & GPU Benchmark UI.
 *
 * Boots `H5cOrbitCoastPlayer` on `#glCanvas`, binds the 5-section interactive HUD (strictly hidden when `?headless=1`):
 *   1. 4-Tier Direct Navigation (`0 · Coast Anchor`, `1 · Global L0`, `2 · Approach`, `3 · Local Ring-0`)
 *      + Tier 0 2-shot switcher (`海岸建立镜` / `临水仰看镜`), Anchor Contract card, and live Orbital Transport bar
 *      + Tier 1 clickable equatorial anchor hotspot overlay dynamically projected from `projectGlobalAnchorToScreen()`
 *   2. Auto-Demo Route (`0.0-14.2 s`)
 *   3. Decoupled Transport Clock (`trip_h4b_seg0_to_seg1_local56m`, `0.0-10.0 s`)
 *   4. Real-Device GPU Benchmark Suite (`?bench=1`) with auto backend classification, live progress,
 *      compact result summary table, Download Benchmark JSON, and Copy JSON
 *   5. Scale, Diagnostics & Untouched Fallbacks (Display/True, RingAuto/On/Off, Slow-Net 900 ms,
 *      CE-H5C-1, Coast 404/Hash fallback toggles, Stage 0..4 telemetry, and H5b + H4d fallback links)
 *
 * Exposes `window.__ELEVATOR_H5C__` for automated verification and real-device benchmarking.
 */
(function (global) {
  'use strict';

  function byId(id) {
    return document.getElementById(id);
  }

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return '0 B';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatPhaseLabel(phase) {
    switch (phase) {
      case 'start_hold': return 'START HOLD';
      case 'brake_release': return 'BRAKE RELEASE';
      case 'accel': return 'ACCEL';
      case 'cruise': return 'CRUISE';
      case 'decel': return 'DECEL';
      case 'braking': return 'BRAKING';
      case 'arrived_hold': return 'ARRIVED HOLD';
      default: return String(phase || 'IDLE').toUpperCase();
    }
  }

  function getPhaseToneClass(phase) {
    switch (phase) {
      case 'start_hold': return 'badge-hold';
      case 'brake_release': return 'badge-warn';
      case 'accel': return 'badge-active';
      case 'cruise': return 'badge-cruise';
      case 'decel': return 'badge-warn';
      case 'braking': return 'badge-brake';
      case 'arrived_hold': return 'badge-arrived';
      default: return 'badge-hold';
    }
  }

  function formatTierName(tier) {
    if (tier === 'tier0_coast') return 'Tier 0 · Coast Anchor (0 km · H6 Plate)';
    if (tier === 'tier2_approach') return 'Tier 2 · Approach (2.4→0.84 km)';
    if (tier === 'tier3_local') return 'Tier 3 · Local Ring-0 (H4d)';
    return 'Tier 1 · Global L0 (R=6,378 km)';
  }

  function formatTierShort(tier) {
    if (tier === 'tier0_coast') return 'Tier 0 Coast';
    if (tier === 'tier2_approach') return 'Tier 2 Approach';
    if (tier === 'tier3_local') return 'Tier 3 Local H4d';
    return 'Tier 1 Global L0';
  }

  function formatCoastStatusLabel(status) {
    switch (status) {
      case 'ready': return 'READY (SHA-256 OK)';
      case 'fallback_missing': return 'FALLBACK (404 MISSING)';
      case 'fallback_hash_mismatch': return 'FALLBACK (SHA MISMATCH)';
      case 'idle_not_loaded': return 'IDLE · LAZY 0 B';
      default: return String(status || 'IDLE').toUpperCase();
    }
  }

  function getCoastStatusTone(status) {
    if (status === 'ready') return 'badge-cruise';
    if (status === 'fallback_missing' || status === 'fallback_hash_mismatch') return 'badge-warn';
    return 'badge-hold';
  }

  function computeCanvasContentRect(canvas) {
    const rect = canvas.getBoundingClientRect();
    const cw = Math.max(1, canvas.width || 1280);
    const ch = Math.max(1, canvas.height || 720);
    const boxW = Math.max(1, rect.width || cw);
    const boxH = Math.max(1, rect.height || ch);
    const boxAspect = boxW / boxH;
    const contentAspect = cw / ch;

    let drawW = boxW;
    let drawH = boxH;
    let offX = rect.left;
    let offY = rect.top;

    if (boxAspect > contentAspect + 1e-4) {
      drawH = boxH;
      drawW = drawH * contentAspect;
      offX = rect.left + (boxW - drawW) * 0.5;
    } else if (contentAspect > boxAspect + 1e-4) {
      drawW = boxW;
      drawH = drawW / contentAspect;
      offY = rect.top + (boxH - drawH) * 0.5;
    }
    return { left: offX, top: offY, width: drawW, height: drawH, canvasW: cw, canvasH: ch };
  }

  let resolveReady = null;
  let rejectReady = null;
  const readyPromise = new Promise((res, rej) => {
    resolveReady = res;
    rejectReady = rej;
  });

  // Expose shell API synchronously so Playwright & benchmarks can await window.__ELEVATOR_H5C__.readyPromise
  const api = {
    ready: false,
    readyPromise,
    benchPromise: null,
    player: null,
  };
  global.__ELEVATOR_H5C__ = api;

  async function boot() {
    const qs = new URLSearchParams(global.location.search);
    const isHeadless = qs.get('headless') === '1' || qs.get('headless') === 'true';
    if (isHeadless) {
      document.body.classList.add('headless');
    }

    const canvas = byId('glCanvas');
    if (!canvas) {
      throw new Error('H5cOrbitCoastApp: Missing #glCanvas element');
    }

    const qsW = parseInt(qs.get('w') || '', 10);
    const qsH = parseInt(qs.get('h') || '', 10);
    const fixedResolution = (isFinite(qsW) && qsW > 0 && isFinite(qsH) && qsH > 0);

    function computeCanvasSize() {
      if (fixedResolution) return { w: qsW, h: qsH };
      if (isHeadless) return { w: 1280, h: 720 };
      const vw = Math.max(320, global.innerWidth || 1280);
      const vh = Math.max(240, global.innerHeight || 720);
      const dpr = Math.min(2.0, global.devicePixelRatio || 1.0);
      return { w: Math.round(vw * dpr), h: Math.round(vh * dpr) };
    }

    const initSize = computeCanvasSize();
    canvas.width = initSize.w;
    canvas.height = initSize.h;
    if (fixedResolution) {
      canvas.style.width = `${initSize.w}px`;
      canvas.style.height = `${initSize.h}px`;
    }

    const player = new global.H5cOrbitCoastPlayer(canvas, {
      h5cSpecUrl: '../h5c_gpu_coast_spec.json',
      h5cShaderBaseUrl: './shaders',
      h5bSpecUrl: '/exp_elevator_h5b/h5b_orbit_player_spec.json',
      h5bShaderBaseUrl: '/exp_elevator_h5b/web/shaders',
      h4dSpecUrl: '/exp_elevator_h4d/elevator_h4d_spec.json',
      shaderBaseUrl: '/exp_elevator_h4b/web/shaders',
      h4dShaderBaseUrl: '/exp_elevator_h4d/web/shaders',
      assetBaseUrl: '/exp_elevator_h4b',
      ringStructUrl: '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
    });
    api.player = player;

    const bootStatus = byId('bootStatus');
    if (bootStatus) bootStatus.textContent = 'Booting H5c Stage 1 (Global L0 · 141 KB · 0 GLBs · 0 Coast PNGs)...';

    await player.init();

    // Parse URL query parameter overrides cleanly
    const initialPatch = {};

    const qMode = qs.get('mode');
    if (qMode) initialPatch.mode = qMode;

    const qDisplay = qs.get('display') || qs.get('displayMode');
    if (qDisplay) initialPatch.displayMode = qDisplay;

    const qSlowDelay = qs.get('slowDelayMs') || qs.get('simulatedSlowDelayMs') || qs.get('delay_ms');
    if (qSlowDelay !== null && qSlowDelay !== '') {
      const ms = parseFloat(qSlowDelay);
      if (isFinite(ms) && ms >= 0) initialPatch.simulatedSlowDelayMs = ms;
    }

    const qCeHijack = qs.get('ceHijack') || qs.get('ceStaleLoadHijack') || qs.get('ceH5c1');
    if (qCeHijack !== null && qCeHijack !== '') {
      initialPatch.ceStaleLoadHijack = (qCeHijack === '1' || qCeHijack === 'true');
    }

    const qSimMissing = qs.get('simMissingCoast') || qs.get('simulateMissingCoastUrl');
    if (qSimMissing !== null && qSimMissing !== '') {
      initialPatch.simulateMissingCoastUrl = (qSimMissing === '1' || qSimMissing === 'true');
    }

    const qSimHash = qs.get('simCoastHashMismatch') || qs.get('simulateCoastHashMismatch');
    if (qSimHash !== null && qSimHash !== '') {
      initialPatch.simulateCoastHashMismatch = (qSimHash === '1' || qSimHash === 'true');
    }

    const qAtmoGain = qs.get('atmoGain') || qs.get('orbitAtmoGainOverride');
    if (qAtmoGain !== null && qAtmoGain !== '') {
      const gv = parseFloat(qAtmoGain);
      if (isFinite(gv) && gv > 0) initialPatch.orbitAtmoGainOverride = gv;
    }

    const qTier1U = qs.get('tier1U');
    if (qTier1U !== null && qTier1U !== '') {
      const v = parseFloat(qTier1U);
      if (isFinite(v)) initialPatch.tier1U = v;
    }

    const qTier2Preset = qs.get('tier2Preset');
    if (qTier2Preset) initialPatch.tier2Preset = qTier2Preset;

    const qTier2U = qs.get('tier2U');
    if (qTier2U !== null && qTier2U !== '') {
      const v = parseFloat(qTier2U);
      if (isFinite(v)) initialPatch.tier2U = v;
    }

    const qCoastShot = qs.get('coastShot') || qs.get('shot');
    if (qCoastShot) initialPatch.coastShot = qCoastShot;

    const qTLocal = qs.get('tLocal') !== null ? qs.get('tLocal') : qs.get('t');
    if (qTLocal !== null && qTLocal !== '') {
      const tv = parseFloat(qTLocal);
      if (isFinite(tv)) initialPatch.tLocal = tv;
    }

    const qDemoT = qs.get('demoT');
    if (qDemoT !== null && qDemoT !== '') {
      const dv = parseFloat(qDemoT);
      if (isFinite(dv)) {
        initialPatch.demoT = dv;
        if (!qMode) initialPatch.mode = 'auto_demo';
      }
    }

    const qRingMode = qs.get('ringMode') || qs.get('ringStructMode');
    if (qRingMode) initialPatch.ringStructMode = qRingMode;

    const qStrength = qs.get('strength') || qs.get('ringStructStrength');
    if (qStrength !== null && qStrength !== '') {
      const sv = parseFloat(qStrength);
      if (isFinite(sv)) initialPatch.ringStructStrength = sv;
    }

    const qCam = qs.get('cam') || qs.get('camera');
    if (qCam) initialPatch.camera = qCam;

    const qSun = qs.get('sun') || qs.get('sunPreset');
    if (qSun) initialPatch.sunPreset = qSun;

    if (qs.get('ochre') === '1' || qs.get('seg5_ochre') === '1') {
      initialPatch.claddingOverrides = { seg_5: 'cladding_ochre_service_v1' };
    }

    const qTier = qs.get('tier') || qs.get('activeTier');
    if (qTier) initialPatch.activeTier = qTier;

    if (Object.keys(initialPatch).length > 0) {
      await player.setH5cState(initialPatch);
    }

    if (player.h5bState.activeTier === 'tier3_local' && player._ringStructLoadPromise) {
      await player.waitForRingStructReady(10000);
    }

    if (bootStatus) bootStatus.textContent = '';

    // -----------------------------------------------------------------------
    // Real-Device GPU Environment Banner & Benchmark Suite State
    // -----------------------------------------------------------------------

    let lastBenchReport = null;
    let benchRunning = false;

    function refreshBenchEnvDisplay() {
      if (isHeadless || !global.H5cGpuBench || player.disposed) return;
      const env = global.H5cGpuBench.classifyBackend(player.gl, canvas);

      const badge = byId('benchBackendBadge');
      if (badge) {
        if (env.backendClass === 'hardware_gpu') {
          badge.textContent = 'HARDWARE GPU';
          badge.className = 'phase-badge badge-cruise';
        } else if (env.backendClass === 'software_swiftshader') {
          badge.textContent = 'SOFTWARE SWIFTSHADER';
          badge.className = 'phase-badge badge-warn';
        } else {
          badge.textContent = 'UNKNOWN BACKEND';
          badge.className = 'phase-badge badge-hold';
        }
      }

      const elRenderer = byId('benchEnvRenderer');
      if (elRenderer) elRenderer.textContent = env.effectiveRenderer || '(masked/unknown)';
      const elDprPx = byId('benchEnvDprPx');
      if (elDprPx) elDprPx.textContent = `DPR ${env.devicePixelRatio} · ${env.canvasPhysicalPx} px`;
      const elCoresTimer = byId('benchEnvCoresTimer');
      if (elCoresTimer) {
        const cores = env.hardwareConcurrency !== null ? `${env.hardwareConcurrency} cores` : 'cores n/a';
        const tq = env.timerQuerySupported ? 'TimerQuery YES' : 'TimerQuery NO';
        elCoresTimer.textContent = `${cores} · ${tq}`;
      }
    }

    function renderBenchReportSummary(report) {
      const container = byId('benchSummaryWrap');
      const tbody = byId('benchSummaryBody');
      const deltaEl = byId('benchDeltaNote');
      const compileEl = byId('benchCompileNote');
      const btnDl = byId('btnDownloadBenchJson');
      const btnCp = byId('btnCopyBenchJson');

      if (btnDl) btnDl.disabled = !report;
      if (btnCp) btnCp.disabled = !report;
      if (!report || !container || !tbody) return;

      container.style.display = 'block';
      tbody.innerHTML = '';

      const shortLabels = {
        tier0_coast_shot1: 'T0 Coast S1',
        tier1_global_u0: 'T1 Global u0',
        tier2_approach_1800m: 'T2 1800m',
        tier3_overview_t1p0: 'T3 Ov t=1.0',
        tier3_crossing_t4p8_ringOff: 'T3 4.8 Off',
        tier3_crossing_t4p8_ringAuto: 'T3 4.8 Auto',
        tier3_docked_t9p6: 'T3 Dock 9.6',
      };

      const rows = report.scenarios || [];
      for (let i = 0; i < rows.length; i++) {
        const sc = rows[i];
        const tr = document.createElement('tr');
        const tdName = document.createElement('td');
        tdName.textContent = shortLabels[sc.id] || sc.id;
        const tdRaf = document.createElement('td');
        tdRaf.textContent = `${sc.raf_continuous.p50Ms.toFixed(1)}/${sc.raf_continuous.p95Ms.toFixed(1)}`;
        const tdSync = document.createElement('td');
        tdSync.textContent = `${sc.readpixels_sync_h5b_matched.p50Ms.toFixed(1)}`;
        const tdDraws = document.createElement('td');
        tdDraws.textContent = `${sc.raf_continuous.draws ? sc.raf_continuous.draws.total : 0}`;
        tr.appendChild(tdName);
        tr.appendChild(tdRaf);
        tr.appendChild(tdSync);
        tr.appendChild(tdDraws);
        tbody.appendChild(tr);
      }

      if (deltaEl && report.pairedRingAutoDelta) {
        const dRaf = report.pairedRingAutoDelta.raf_continuous;
        const dSync = report.pairedRingAutoDelta.readpixels_sync_h5b_matched;
        const signR = dRaf.deltaP50Ms >= 0 ? '+' : '';
        const signS = dSync.deltaP50Ms >= 0 ? '+' : '';
        deltaEl.textContent =
          `RingAuto Δ (t=4.8s): rAF ${signR}${dRaf.deltaP50Ms.toFixed(2)}ms (${signR}${dRaf.deltaP50Pct.toFixed(1)}%) · Sync ${signS}${dSync.deltaP50Ms.toFixed(2)}ms (${signS}${dSync.deltaP50Pct.toFixed(1)}%)`;
      }

      if (compileEl && report.shaderCompile) {
        const scObj = report.shaderCompile;
        const hwTag = report.realHardwareGpuTested ? 'HW GPU Verified' : 'Software/Unknown (NOT HW GPU)';
        compileEl.textContent =
          `Cold compile ${scObj.coldRecompileTotalMs.toFixed(1)}ms · Peak ${report.resourcePeaks.peakGpuHandles} handles (${report.resourcePeaks.peakEstimatedVramMb.toFixed(1)} MB) · ${hwTag}`;
      }
    }

    async function runGpuBenchSuite(opts) {
      if (!global.H5cGpuBench) {
        throw new Error('H5cOrbitCoastApp: window.H5cGpuBench is not loaded');
      }
      if (benchRunning && api.benchPromise) {
        return api.benchPromise;
      }
      benchRunning = true;
      const btnRun = byId('btnRunBench');
      const progEl = byId('benchProgress');
      if (btnRun) {
        btnRun.disabled = true;
        btnRun.textContent = 'Running Benchmark...';
      }
      if (progEl) {
        progEl.style.display = 'block';
        progEl.textContent = 'Starting GPU Benchmark Suite...';
      }

      const runPromise = (async () => {
        try {
          const userOpts = opts || {};
          const report = await global.H5cGpuBench.runSuite(player, {
            ...userOpts,
            onProgress: (info) => {
              if (progEl && info) {
                progEl.textContent = `[${info.step}/${info.totalSteps}] ${info.label}`;
              }
              if (typeof userOpts.onProgress === 'function') {
                userOpts.onProgress(info);
              }
            },
          });
          lastBenchReport = report;
          refreshBenchEnvDisplay();
          renderBenchReportSummary(report);
          if (progEl) {
            progEl.textContent = `Done in ${(report.totalSuiteWallMs / 1000).toFixed(2)}s · ${report.environment.backendClass} · schema ${report.schema}`;
          }
          if (!player.disposed) {
            syncControlsFromState();
            updateTelemetryHud();
          }
          return report;
        } finally {
          benchRunning = false;
          if (btnRun) {
            btnRun.disabled = player.disposed;
            btnRun.textContent = 'Run GPU Benchmark Suite';
          }
        }
      })();

      api.benchPromise = runPromise;
      return runPromise;
    }

    // -----------------------------------------------------------------------
    // Tier 1 Clickable Global Anchor Hotspot Overlay Positioning
    // -----------------------------------------------------------------------

    function updateGlobalAnchorHotspot(telemetry) {
      const hotspot = byId('globalAnchorHotspot');
      if (!hotspot) return;
      if (isHeadless || player.disposed) {
        hotspot.classList.remove('visible');
        return;
      }
      const tel = telemetry || player.getH5cTelemetry();
      const proj = (tel && tel.globalAnchorProjection) || player.projectGlobalAnchorToScreen();
      if (!proj || !proj.visible || player.h5bState.activeTier !== 'tier1_global') {
        hotspot.classList.remove('visible');
        return;
      }

      const box = computeCanvasContentRect(canvas);
      const cssX = box.left + proj.normX * box.width;
      const cssY = box.top + proj.normY * box.height;
      hotspot.style.left = `${cssX.toFixed(1)}px`;
      hotspot.style.top = `${cssY.toFixed(1)}px`;
      hotspot.classList.add('visible');
    }

    // -----------------------------------------------------------------------
    // UI Sync & Live 4-Tier Engineering Telemetry HUD
    // -----------------------------------------------------------------------

    function updateLoadingHoldPill(pending) {
      const pill = byId('loadingHoldPill');
      if (!pill) return;
      if (pending && pending.active) {
        const shotTxt = pending.targetShot ? ` (${pending.targetShot === 'coast_waterline_upward' ? 'Shot 2' : 'Shot 1'})` : '';
        pill.textContent = `HOLDING ${formatTierShort(pending.heldTier).toUpperCase()} · LOADING ${formatTierShort(pending.targetTier).toUpperCase()}${shotTxt}...`;
        pill.classList.add('visible');
      } else {
        pill.textContent = '';
        pill.classList.remove('visible');
      }
    }

    function syncControlsFromState() {
      if (player.disposed) return;
      const h5 = player.h5bState;
      const h5c = player.h5cState;
      const st = player.state;

      // Active 4-Tier buttons
      document.querySelectorAll('[data-tier]').forEach((btn) => {
        const t = btn.getAttribute('data-tier');
        btn.classList.toggle('active', t === h5.activeTier);
      });

      // Tier-specific sub-controls visibility
      const rowT0 = byId('tier0Controls');
      const rowT1 = byId('tier1Controls');
      const rowT2 = byId('tier2Controls');
      const rowT3 = byId('tier3Controls');
      if (rowT0) rowT0.style.display = (h5.activeTier === 'tier0_coast') ? 'block' : 'none';
      if (rowT1) rowT1.style.display = (h5.activeTier === 'tier1_global') ? 'block' : 'none';
      if (rowT2) rowT2.style.display = (h5.activeTier === 'tier2_approach') ? 'block' : 'none';
      if (rowT3) rowT3.style.display = (h5.activeTier === 'tier3_local') ? 'block' : 'none';

      // Tier 0 2-shot switcher
      document.querySelectorAll('[data-coast-shot]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-coast-shot') === h5c.coastShot);
      });

      const rngTier1U = byId('rngTier1U');
      if (rngTier1U && document.activeElement !== rngTier1U) rngTier1U.value = h5.tier1U.toFixed(3);
      const lblTier1U = byId('lblTier1U');
      if (lblTier1U) lblTier1U.textContent = `${Math.round(h5.tier1U * 100)}%`;

      const rngTier2U = byId('rngTier2U');
      if (rngTier2U && document.activeElement !== rngTier2U) rngTier2U.value = h5.tier2U.toFixed(3);

      document.querySelectorAll('[data-tier2-preset]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-tier2-preset') === h5.tier2Preset);
      });

      document.querySelectorAll('[data-t3-cam]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-t3-cam') === st.camera);
      });

      const btnResetOrbit = byId('btnResetOrbit');
      if (btnResetOrbit) {
        btnResetOrbit.disabled = !player._orbitOverride.active || h5.activeTier === 'tier0_coast';
        btnResetOrbit.classList.toggle('active', Boolean(player._orbitOverride.active && h5.activeTier !== 'tier0_coast'));
      }

      // Auto-Demo controls
      const rngDemoT = byId('rngDemoT');
      if (rngDemoT && document.activeElement !== rngDemoT) rngDemoT.value = h5.demoT.toFixed(2);
      const lblDemoT = byId('lblDemoT');
      if (lblDemoT) lblDemoT.textContent = `${h5.demoT.toFixed(2)}s / 14.20s`;

      const btnDemoPlay = byId('btnDemoPlay');
      if (btnDemoPlay) {
        btnDemoPlay.textContent = h5.demoPlaying
          ? 'Pause Auto-Demo'
          : (h5.demoT >= 14.19 ? 'Replay 14.2s Route' : 'Play 14.2s Route');
        btnDemoPlay.classList.toggle('active', Boolean(h5.demoPlaying));
      }

      document.querySelectorAll('[data-demo-jump]').forEach((btn) => {
        const jt = parseFloat(btn.getAttribute('data-demo-jump') || '-1');
        btn.classList.toggle('active', h5.mode === 'auto_demo' && Math.abs(h5.demoT - jt) < 0.08);
      });

      // Decoupled Transport Clock controls
      const rngTransportT = byId('rngTransportT');
      if (rngTransportT && document.activeElement !== rngTransportT) rngTransportT.value = st.t.toFixed(2);
      const lblTransportT = byId('lblTransportT');
      if (lblTransportT) lblTransportT.textContent = `${st.t.toFixed(2)}s / 10.00s`;

      const btnTransportPlay = byId('btnTransportPlay');
      if (btnTransportPlay) {
        btnTransportPlay.textContent = h5.transportPlaying
          ? 'Pause Trip'
          : (st.t >= 9.999 ? 'Arrived (Replay)' : 'Play Local Trip');
        btnTransportPlay.classList.toggle('active', Boolean(h5.transportPlaying));
      }

      document.querySelectorAll('[data-local-jump]').forEach((btn) => {
        const jt = parseFloat(btn.getAttribute('data-local-jump') || '-1');
        btn.classList.toggle('active', Math.abs(st.t - jt) < 0.06);
      });

      // Scale, Material & Diagnostic controls
      document.querySelectorAll('[data-display-mode]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-display-mode') === h5.displayMode);
      });

      document.querySelectorAll('[data-ring-mode]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-ring-mode') === st.ringStructMode);
      });

      document.querySelectorAll('[data-sun]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-sun') === st.sunPreset);
      });

      const chkSeg5Ochre = byId('chkSeg5Ochre');
      if (chkSeg5Ochre) {
        chkSeg5Ochre.checked = Boolean(st.claddingOverrides && st.claddingOverrides.seg_5 === 'cladding_ochre_service_v1');
      }

      const chkSlowNet = byId('chkSlowNet');
      if (chkSlowNet) chkSlowNet.checked = h5.simulatedSlowDelayMs >= 500;

      const chkCeHijack = byId('chkCeHijack');
      if (chkCeHijack) chkCeHijack.checked = Boolean(h5.ceStaleLoadHijack);

      const chkSimMissingCoast = byId('chkSimMissingCoast');
      if (chkSimMissingCoast) chkSimMissingCoast.checked = Boolean(h5c.simulateMissingCoastUrl);

      const chkSimCoastHash = byId('chkSimCoastHash');
      if (chkSimCoastHash) chkSimCoastHash.checked = Boolean(h5c.simulateCoastHashMismatch);

      updateLoadingHoldPill(player.pendingLoadState);
    }

    function updateTelemetryHud(telemetry) {
      if (player.disposed) return;
      const tel = telemetry || player.getH5cTelemetry();
      updateGlobalAnchorHotspot(tel);
      if (isHeadless || !tel) return;

      const rep = player.getLoadingReport();
      const gh = rep.gpuHandles;
      const s = rep.stages;

      // Top-left brand subtitle
      const brandSub = byId('brandSub');
      if (brandSub) {
        const extraTxt = tel.activeTier === 'tier0_coast'
          ? `${tel.coastShotLabelZh || tel.coastShot} · ${tel.coastStatus}`
          : (tel.displayMode === 'true_geometric' ? 'True Geometric' : 'Display-Enhanced');
        brandSub.textContent = `${formatTierName(tel.activeTier)} · ${extraTxt} · ${tel.facilityId}`;
      }

      // Tier 0 Anchor Contract Card + Live Orbital Transport Progress Bar
      const coastStatusBadge = byId('coastStatusBadge');
      if (coastStatusBadge) {
        coastStatusBadge.textContent = formatCoastStatusLabel(tel.coastStatus);
        coastStatusBadge.className = `phase-badge ${getCoastStatusTone(tel.coastStatus)}`;
      }
      const coastGradeBadge = byId('coastGradeBadge');
      if (coastGradeBadge) {
        coastGradeBadge.textContent = tel.coastAssetGradeLabel || 'H6 Placeholder (Swappable for H6b)';
      }
      const coastTransportFill = byId('coastTransportFill');
      if (coastTransportFill) {
        const pct = Math.min(100, Math.max(0, (tel.t / 10.0) * 100.0));
        coastTransportFill.style.width = `${pct.toFixed(1)}%`;
      }
      const coastTransportTxt = byId('coastTransportTxt');
      if (coastTransportTxt) {
        const sign = tel.y >= 0 ? '+' : '';
        coastTransportTxt.textContent =
          `t=${tel.t.toFixed(2)}s · y=${sign}${tel.y.toFixed(1)}m · v=${tel.v.toFixed(1)}m/s · ${formatPhaseLabel(tel.phase)}`;
      }

      const lblTier2Dist = byId('lblTier2Dist');
      if (lblTier2Dist) {
        const cam2 = global.H5bOrbitMath.evalTier2ApproachCamera(player.h5bState.tier2U);
        lblTier2Dist.textContent = `D = ${cam2.radiusXzM.toFixed(0)} m`;
      }

      // Transport clock telemetry
      const phaseBadge = byId('phaseBadge');
      if (phaseBadge) {
        phaseBadge.textContent = formatPhaseLabel(tel.phase);
        phaseBadge.className = `phase-badge ${getPhaseToneClass(tel.phase)}`;
      }
      const lblTransportT = byId('lblTransportT');
      if (lblTransportT) lblTransportT.textContent = `${tel.t.toFixed(2)}s / 10.00s`;
      const rngTransportT = byId('rngTransportT');
      if (rngTransportT && document.activeElement !== rngTransportT) rngTransportT.value = tel.t.toFixed(2);

      const telTransportLive = byId('telTransportLive');
      if (telTransportLive) {
        const sign = tel.y >= 0 ? '+' : '';
        telTransportLive.textContent = `y = ${sign}${tel.y.toFixed(2)} m · v = ${tel.v.toFixed(2)} m/s · ${formatPhaseLabel(tel.phase)}`;
      }

      // Auto-Demo slider sync
      const rngDemoT = byId('rngDemoT');
      if (rngDemoT && document.activeElement !== rngDemoT) rngDemoT.value = tel.demoT.toFixed(2);
      const lblDemoT = byId('lblDemoT');
      if (lblDemoT) lblDemoT.textContent = `${tel.demoT.toFixed(2)}s / 14.20s`;

      // Stage 0..4 Progressive Loading badges
      function setStageBadge(id, stageObj, lazyLabel) {
        const el = byId(id);
        if (!el) return;
        if (stageObj && stageObj.loaded) {
          el.textContent = formatBytes(stageObj.downloadBytes);
          el.className = 'stage-val loaded';
        } else {
          el.textContent = lazyLabel || 'LAZY · 0 B';
          el.className = 'stage-val lazy';
        }
      }
      setStageBadge('st0Bytes', s.tier0_coast, 'LAZY · 0 B');
      setStageBadge('st1Bytes', s.tier1_global, '0 B');
      setStageBadge('st2Bytes', s.tier2_approach, 'LAZY · 0 B');
      setStageBadge('st3Bytes', s.tier3_local, 'LAZY · 0 B');
      setStageBadge('st4Bytes', s.tier3_ring_struct, 'LAZY · 0 B');

      const telTotalBytes = byId('telTotalBytes');
      if (telTotalBytes) {
        telTotalBytes.textContent =
          `Init ${formatBytes(rep.initialBootDownloadBytes)} · Coast ${formatBytes(rep.coastDownloadBytes)} · GLB ${formatBytes(rep.orbitalGlbDownloadBytes)}`;
      }

      const telGpuHandles = byId('telGpuHandles');
      if (telGpuHandles) {
        const vramMb = (gh.totalGpuBytes / (1024 * 1024)).toFixed(2);
        telGpuHandles.textContent =
          `${gh.livePrototypes} protos · ${gh.coastTexHandles} coast · ${gh.totalHandles} handles · ${vramMb} MB`;
      }

      const telDraws = byId('telDraws');
      if (telDraws) {
        telDraws.textContent =
          `Total ${tel.drawCalls} (C:${tel.coastDraws || 0} P:${tel.planetDraws} M:${tel.mainDraws} G:${tel.globalShadowDraws} L:${tel.localShadowDraws})`;
      }

      const telNavGuard = byId('telNavGuard');
      if (telNavGuard) {
        if (rep.staleHijackOccurred) {
          telNavGuard.textContent = `HIJACK DETECTED (${rep.staleHijackCount}) · tok #${rep.navToken}`;
          telNavGuard.className = 'val val-fail';
        } else {
          telNavGuard.textContent = `OK · ${rep.abortedStaleSwitches} stale aborted · tok #${rep.navToken}`;
          telNavGuard.className = 'val val-ok';
        }
      }

      updateLoadingHoldPill(player.pendingLoadState);
      syncControlsFromState();
    }

    const unsubFrame = player.onFrame((tel) => updateTelemetryHud(tel));
    const unsubNav = player.onNavStatus((pending) => updateLoadingHoldPill(pending));

    refreshBenchEnvDisplay();
    syncControlsFromState();
    updateTelemetryHud(player.getH5cTelemetry());

    // -----------------------------------------------------------------------
    // Interactive DOM Bindings (tracked cleanly for zero-leak disposeAndVerify)
    // -----------------------------------------------------------------------

    const listeners = [];
    function bind(el, evt, fn, opts) {
      if (!el) return;
      el.addEventListener(evt, fn, opts);
      listeners.push({ el, evt, fn, opts });
    }

    const hudEl = byId('hud');
    const btnToggleHud = byId('btnToggleHud');
    bind(btnToggleHud, 'click', () => {
      if (!hudEl) return;
      const collapsed = hudEl.classList.toggle('collapsed');
      btnToggleHud.textContent = collapsed ? 'Show HUD' : 'Hide HUD';
      btnToggleHud.setAttribute('aria-expanded', String(!collapsed));
    });

    // Tier 1 Global Anchor Hotspot button -> jump straight to Tier 0 Coast
    bind(byId('globalAnchorHotspot'), 'click', async (e) => {
      e.stopPropagation();
      player.h5bState.mode = 'manual_tier';
      player.h5bState.demoPlaying = false;
      player._syncUnifiedRafState();
      await player.navigateToTier('tier0_coast');
      syncControlsFromState();
      updateTelemetryHud();
    });

    bind(byId('btnJumpAnchorFromT1'), 'click', async () => {
      player.h5bState.mode = 'manual_tier';
      player.h5bState.demoPlaying = false;
      player._syncUnifiedRafState();
      await player.navigateToTier('tier0_coast');
      syncControlsFromState();
      updateTelemetryHud();
    });

    bind(byId('btnJumpT3FromCoast'), 'click', async () => {
      player.h5bState.mode = 'manual_tier';
      player.h5bState.demoPlaying = false;
      player._syncUnifiedRafState();
      await player.navigateToTier('tier3_local');
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Section 1: Direct 4-Tier Navigation buttons (NEVER reset decoupled transport clock!)
    document.querySelectorAll('[data-tier]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const tier = btn.getAttribute('data-tier');
        player.h5bState.mode = 'manual_tier';
        player.h5bState.demoPlaying = false;
        player._syncUnifiedRafState();
        await player.navigateToTier(tier);
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Tier 0 2-shot switcher (海岸建立镜 / 临水仰看镜)
    document.querySelectorAll('[data-coast-shot]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const shot = btn.getAttribute('data-coast-shot');
        player.h5bState.mode = 'manual_tier';
        player.h5bState.demoPlaying = false;
        player._syncUnifiedRafState();
        await player.navigateToTier('tier0_coast', { coastShot: shot });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    const rngTier1U = byId('rngTier1U');
    bind(rngTier1U, 'input', () => {
      const v = parseFloat(rngTier1U.value);
      if (isFinite(v)) {
        player.h5bState.mode = 'manual_tier';
        player.h5bState.demoPlaying = false;
        player.h5bState.tier1U = v;
        player.renderNow();
      }
    });

    const rngTier2U = byId('rngTier2U');
    bind(rngTier2U, 'input', () => {
      const v = parseFloat(rngTier2U.value);
      if (isFinite(v)) {
        player.h5bState.mode = 'manual_tier';
        player.h5bState.demoPlaying = false;
        player.h5bState.tier2U = v;
        player.h5bState.tier2Preset = 'custom';
        player.renderNow();
      }
    });

    document.querySelectorAll('[data-tier2-preset]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const preset = btn.getAttribute('data-tier2-preset');
        await player.setH5cState({ mode: 'manual_tier', demoPlaying: false, activeTier: 'tier2_approach', tier2Preset: preset });
      });
    });

    document.querySelectorAll('[data-t3-cam]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const cam = btn.getAttribute('data-t3-cam');
        await player.setH5cState({ mode: 'manual_tier', demoPlaying: false, activeTier: 'tier3_local', camera: cam });
      });
    });

    bind(byId('btnResetOrbit'), 'click', () => {
      player.resetCameraOrbit();
      player.renderNow();
    });

    // Section 2: Auto-Demo Route (0.0-14.2 s)
    bind(byId('btnDemoPlay'), 'click', () => {
      if (player.h5bState.demoPlaying) player.pauseDemo();
      else player.playDemo();
      syncControlsFromState();
    });

    bind(byId('btnDemoReset'), 'click', () => {
      player.resetDemo({ autoplay: false });
      syncControlsFromState();
    });

    const rngDemoT = byId('rngDemoT');
    bind(rngDemoT, 'input', async () => {
      const val = parseFloat(rngDemoT.value);
      if (isFinite(val)) {
        await player.setH5cState({ mode: 'auto_demo', demoPlaying: false, demoT: val });
      }
    });

    document.querySelectorAll('[data-demo-jump]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const jt = parseFloat(btn.getAttribute('data-demo-jump') || '0');
        if (isFinite(jt)) {
          await player.setH5cState({ mode: 'auto_demo', demoPlaying: false, demoT: jt });
        }
      });
    });

    // Section 3: Decoupled Transport Clock (0.0-10.0 s)
    bind(byId('btnTransportPlay'), 'click', () => {
      if (player.h5bState.transportPlaying) player.pauseTransport();
      else player.playTransport();
      syncControlsFromState();
    });

    bind(byId('btnTransportReset'), 'click', () => {
      player.resetTransport({ autoplay: false });
      syncControlsFromState();
    });

    const rngTransportT = byId('rngTransportT');
    bind(rngTransportT, 'input', () => {
      const val = parseFloat(rngTransportT.value);
      if (isFinite(val)) {
        if (player.h5bState.transportPlaying) player.pauseTransport();
        player.scrubTo(val);
        syncControlsFromState();
      }
    });

    document.querySelectorAll('[data-local-jump]').forEach((btn) => {
      bind(btn, 'click', () => {
        const jt = parseFloat(btn.getAttribute('data-local-jump') || '0');
        if (isFinite(jt)) {
          if (player.h5bState.transportPlaying) player.pauseTransport();
          player.scrubTo(jt);
          syncControlsFromState();
        }
      });
    });

    // Section 4: Real-Device GPU Benchmark Suite controls
    bind(byId('btnRunBench'), 'click', () => {
      runGpuBenchSuite().catch((err) => {
        console.error('H5c GPU Benchmark Suite failed:', err);
        const progEl = byId('benchProgress');
        if (progEl) {
          progEl.style.display = 'block';
          progEl.textContent = `Benchmark error: ${err.message}`;
        }
      });
    });

    bind(byId('btnDownloadBenchJson'), 'click', () => {
      if (!lastBenchReport) return;
      const jsonStr = JSON.stringify(lastBenchReport, null, 2);
      const blob = new Blob([jsonStr], { type: 'application/json;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      const cls = (lastBenchReport.environment && lastBenchReport.environment.backendClass) || 'unknown';
      const ts = new Date().toISOString().replace(/[:.]/g, '-');
      a.href = url;
      a.download = `h5c_gpu_bench_${cls}_${ts}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });

    bind(byId('btnCopyBenchJson'), 'click', async () => {
      if (!lastBenchReport) return;
      const jsonStr = JSON.stringify(lastBenchReport, null, 2);
      const btn = byId('btnCopyBenchJson');
      let copied = false;
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        try {
          await navigator.clipboard.writeText(jsonStr);
          copied = true;
        } catch (_) {}
      }
      if (!copied) {
        const ta = document.createElement('textarea');
        ta.value = jsonStr;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        try { copied = document.execCommand('copy'); } catch (_) {}
        document.body.removeChild(ta);
      }
      if (btn) {
        const orig = btn.textContent;
        btn.textContent = copied ? 'Copied!' : 'Copy Failed';
        setTimeout(() => { btn.textContent = orig; }, 1400);
      }
    });

    // Section 5: Scale, Diagnostics & Untouched Fallbacks
    document.querySelectorAll('[data-display-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const dm = btn.getAttribute('data-display-mode');
        await player.setH5cState({ displayMode: dm });
      });
    });

    document.querySelectorAll('[data-ring-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const rm = btn.getAttribute('data-ring-mode');
        await player.setH5cState({ ringStructMode: rm });
      });
    });

    document.querySelectorAll('[data-sun]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const sun = btn.getAttribute('data-sun');
        await player.setH5cState({ sunPreset: sun });
      });
    });

    const chkSeg5Ochre = byId('chkSeg5Ochre');
    bind(chkSeg5Ochre, 'change', async () => {
      const nextOverrides = { ...player.state.claddingOverrides };
      if (chkSeg5Ochre.checked) nextOverrides.seg_5 = 'cladding_ochre_service_v1';
      else delete nextOverrides.seg_5;
      await player.setH5cState({ claddingOverrides: nextOverrides });
    });

    const chkSlowNet = byId('chkSlowNet');
    bind(chkSlowNet, 'change', async () => {
      await player.setH5cState({ simulatedSlowDelayMs: chkSlowNet.checked ? 900 : 0 });
    });

    const chkCeHijack = byId('chkCeHijack');
    bind(chkCeHijack, 'change', async () => {
      await player.setH5cState({ ceStaleLoadHijack: chkCeHijack.checked });
    });

    const chkSimMissingCoast = byId('chkSimMissingCoast');
    bind(chkSimMissingCoast, 'change', async () => {
      await player.setH5cState({ simulateMissingCoastUrl: chkSimMissingCoast.checked });
    });

    const chkSimCoastHash = byId('chkSimCoastHash');
    bind(chkSimCoastHash, 'change', async () => {
      await player.setH5cState({ simulateCoastHashMismatch: chkSimCoastHash.checked });
    });

    // Canvas mouse orbit, wheel zoom, double-click reset & Tier 1 anchor click-to-enter Coast
    let dragging = false;
    let dragMovedPx = 0;
    let lastX = 0;
    let lastY = 0;

    bind(canvas, 'pointerdown', (e) => {
      if (e.button !== 0) return;
      dragging = true;
      dragMovedPx = 0;
      lastX = e.clientX;
      lastY = e.clientY;
      try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
    });

    bind(canvas, 'pointermove', (e) => {
      if (!dragging || player.disposed) return;
      const dx = e.clientX - lastX;
      const dy = e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      dragMovedPx += Math.hypot(dx, dy);
      if (dragMovedPx >= 4) {
        player.orbitBy(dx, dy);
        syncControlsFromState();
      }
    });

    const endDrag = async (e) => {
      if (!dragging) return;
      dragging = false;
      try { canvas.releasePointerCapture(e.pointerId); } catch (_) {}

      // Direct click on Tier 1 equatorial anchor pinpoint glint jumps to Tier 0 Coast!
      if (dragMovedPx < 5 && !player.disposed && player.h5bState.activeTier === 'tier1_global') {
        const box = computeCanvasContentRect(canvas);
        const canvasX = ((e.clientX - box.left) / Math.max(1, box.width)) * box.canvasW;
        const canvasY = ((e.clientY - box.top) / Math.max(1, box.height)) * box.canvasH;
        const hitRes = player.hitTestGlobalAnchor(canvasX, canvasY, 28);
        if (hitRes.hit) {
          player.h5bState.mode = 'manual_tier';
          player.h5bState.demoPlaying = false;
          player._syncUnifiedRafState();
          await player.navigateToTier('tier0_coast');
          syncControlsFromState();
          updateTelemetryHud();
        }
      }
    };
    bind(canvas, 'pointerup', endDrag);
    bind(canvas, 'pointercancel', () => { dragging = false; });

    bind(canvas, 'wheel', (e) => {
      if (player.disposed) return;
      e.preventDefault();
      player.zoomBy(e.deltaY);
      syncControlsFromState();
    }, { passive: false });

    bind(canvas, 'dblclick', () => {
      if (player.disposed) return;
      player.resetCameraOrbit();
      player.renderNow();
      syncControlsFromState();
    });

    bind(global, 'resize', () => {
      if (player.disposed) return;
      if (!fixedResolution && !isHeadless) {
        const sz = computeCanvasSize();
        player.resize(sz.w, sz.h);
        player.renderNow();
      }
      refreshBenchEnvDisplay();
      updateGlobalAnchorHotspot();
    });

    // -----------------------------------------------------------------------
    // Automated Verification & Real-Device Benchmark API: window.__ELEVATOR_H5C__
    // -----------------------------------------------------------------------

    function cleanupListeners() {
      unsubFrame();
      unsubNav();
      for (let i = 0; i < listeners.length; i++) {
        const l = listeners[i];
        l.el.removeEventListener(l.evt, l.fn, l.opts);
      }
      listeners.length = 0;
    }

    Object.assign(api, {
      ready: true,
      readyPromise,
      player,

      async navigateToTier(targetTier, opts) {
        const res = await player.navigateToTier(targetTier, opts);
        syncControlsFromState();
        updateTelemetryHud();
        return res;
      },

      async setH5cState(patch) {
        const tel = await player.setH5cState(patch);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      async setH5bState(patch) {
        return this.setH5cState(patch);
      },

      async setState(patch) {
        return this.setH5cState(patch);
      },

      async setCoastAssetPack(pack, opts) {
        const res = await player.setCoastAssetPack(pack, opts);
        syncControlsFromState();
        updateTelemetryHud();
        return res;
      },

      async ensureTier0CoastShotLoaded(shotId, opts) {
        const res = await player.ensureTier0CoastShotLoaded(shotId, opts);
        syncControlsFromState();
        updateTelemetryHud();
        return res;
      },

      renderNow() {
        const tel = player.renderNow();
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      async waitForRingStructReady(timeoutMs) {
        const audit = await player.waitForRingStructReady(timeoutMs);
        syncControlsFromState();
        updateTelemetryHud();
        return audit;
      },

      getH5cTelemetry() {
        return player.getH5cTelemetry();
      },

      getH5bTelemetry() {
        return player.getH5bTelemetry();
      },

      getLoadingReport() {
        return player.getLoadingReport();
      },

      getGpuHandleStats() {
        return player.getGpuHandleStats();
      },

      projectGlobalAnchorToScreen() {
        return player.projectGlobalAnchorToScreen();
      },

      async clickGlobalAnchor(opts) {
        const o = opts || {};
        const proj = player.projectGlobalAnchorToScreen();
        const cx = (typeof o.canvasX === 'number' && isFinite(o.canvasX)) ? o.canvasX : proj.xPx;
        const cy = (typeof o.canvasY === 'number' && isFinite(o.canvasY)) ? o.canvasY : proj.yPx;
        const radius = (typeof o.radiusPx === 'number' && isFinite(o.radiusPx)) ? o.radiusPx : 28;
        const hitRes = player.hitTestGlobalAnchor(cx, cy, radius);
        let navigation = null;
        if (hitRes.hit) {
          player.h5bState.mode = 'manual_tier';
          player.h5bState.demoPlaying = false;
          player._syncUnifiedRafState();
          navigation = await player.navigateToTier('tier0_coast', { coastShot: o.coastShot });
          syncControlsFromState();
          updateTelemetryHud();
        }
        return {
          hit: hitRes.hit,
          distPx: hitRes.distPx,
          radiusPx: hitRes.radiusPx,
          projection: hitRes.projection,
          navigation,
        };
      },

      runGpuBenchSuite(opts) {
        return runGpuBenchSuite(opts);
      },

      getLastBenchReport() {
        return lastBenchReport;
      },

      benchmarkSync(opts) {
        return player.benchmarkSync(opts);
      },

      resize(w, h) {
        player.resize(w, h);
        const tel = player.renderNow();
        refreshBenchEnvDisplay();
        updateGlobalAnchorHotspot(tel);
        return tel;
      },

      getDataUrl() {
        return canvas.toDataURL('image/png');
      },

      playDemo() {
        const tel = player.playDemo();
        syncControlsFromState();
        return tel;
      },

      pauseDemo() {
        const tel = player.pauseDemo();
        syncControlsFromState();
        return tel;
      },

      resetDemo(opts) {
        const tel = player.resetDemo(opts);
        syncControlsFromState();
        return tel;
      },

      playTransport() {
        const tel = player.playTransport();
        syncControlsFromState();
        return tel;
      },

      pauseTransport() {
        const tel = player.pauseTransport();
        syncControlsFromState();
        return tel;
      },

      resetTransport(opts) {
        const tel = player.resetTransport(opts);
        syncControlsFromState();
        return tel;
      },

      disposeAndVerify() {
        cleanupListeners();
        const hotspot = byId('globalAnchorHotspot');
        if (hotspot) hotspot.classList.remove('visible');
        const res = player.disposeAndVerify();
        api.ready = false;
        return res;
      },
    });

    // Auto-run Real-Device GPU Benchmark Suite if URL includes ?bench=1
    // Start before resolveReady so api.benchPromise is already set the instant ready === true!
    const autoBench = qs.get('bench') === '1' || qs.get('bench') === 'true';
    if (autoBench) {
      const benchOpts = {};
      const bf = parseInt(qs.get('benchFrames') || qs.get('rafFrames') || '', 10);
      if (isFinite(bf) && bf >= 2) benchOpts.rafFrames = bf;
      const bsf = parseInt(qs.get('benchSyncFrames') || qs.get('syncFrames') || '', 10);
      if (isFinite(bsf) && bsf >= 1) benchOpts.syncFrames = bsf;
      const bsr = parseInt(qs.get('benchSyncRounds') || qs.get('syncRounds') || '', 10);
      if (isFinite(bsr) && bsr >= 1) benchOpts.syncRounds = bsr;
      if (qs.get('benchDispose') === '1' || qs.get('benchDispose') === 'true') {
        benchOpts.includeDisposeAudit = true;
      }
      runGpuBenchSuite(benchOpts).catch((err) => {
        console.error('H5c auto-benchmark (?bench=1) failed:', err);
        global.__h5cBenchError = err.message;
      });
    }

    resolveReady(api);
  }

  boot().catch((err) => {
    console.error('H5cOrbitCoastApp boot failed:', err);
    const bootStatus = byId('bootStatus');
    if (bootStatus) {
      bootStatus.textContent = `BOOT ERROR: ${err.message}`;
      bootStatus.classList.add('error');
    }
    global.__h5cElevatorBootError = err.message;
    rejectReady(err);
  });
})(window);
