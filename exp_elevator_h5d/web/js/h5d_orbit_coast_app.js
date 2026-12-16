/**
 * Starfire Experiment H5d (04-H5d-CoastSwapAndStateSync) — 4-Tier Coast Swap, Cross-Tier Facility Sync,
 * RTX 3050 Real-Device Benchmark Comparison & Stage-2 Cold-Entry Profiler App.
 *
 * Boots `H5dOrbitCoastPlayer` on `#glCanvas`, binds the 5-section spacecraft HUD (strictly hidden
 * along with `#globalAnchorHotspot` when `?headless=1`):
 *   1. 4-Tier Direct Navigation & H6b Style E Coast Controls (Tier C default / Tier B comparison,
 *      Shot 1 / Shot 2, lazy 1080p hero toggle + explicit release, H6b Grade & SHA-256 badge,
 *      cross-tier orbitCladdingState echo, live orbital transport bar, Tier 1 floating anchor hotspot)
 *   2. Unified Facility Build State (`facilityBuildState`: Coast Deck 18.5 m / +8.0 m -> 26.5 m,
 *      Orbit Cladding Ceramic / seg_5 Ochre Upgrade — persisted across all 4 tiers!)
 *   3. Auto-Demo (14.2 s) & Decoupled Transport Clock (10.0 s)
 *   4. Real-Device GPU Benchmark (`?bench=1`), `KHR_parallel_shader_compile` Pill, Tier-2 Cold-Entry
 *      4-Phase Breakdown Strip, 1-Click RTX 3050 Archive Compare & Validated JSON Import
 *   5. Scale, Diagnostics (Display/True, RingAuto/On/Off, Slow-Net 900 ms, CE-H5D-1, Coast 404/Hash)
 *      & 3 Untouched Fallback Links (H5c, H5b, H4d)
 *
 * Exposes `window.__ELEVATOR_H5D__` for automated verification and real-device benchmarking.
 */
(function (global) {
  'use strict';

  const DEFAULT_BASELINE_SWIFTSHADER_URL =
    '/exp_elevator_h5c/deliverables/h5c_gpu_bench_swiftshader.json';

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
    if (tier === 'tier0_coast') return 'Tier 0 · Coast Anchor (0 km · H6b Style E)';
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
      case 'ready': return 'READY · SHA-256 OK';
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

  function formatDeckShort(deckState) {
    return deckState === 'upgraded_26_5m' ? '+8.0m → 26.5m' : 'Base 18.5m';
  }

  function formatCladdingShort(claddingState) {
    return claddingState === 'seg5_ochre_upgrade' ? 'seg_5 赭金升级' : '骨白陶瓷';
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

  // Expose shell API synchronously so Playwright & benchmarks can await window.__ELEVATOR_H5D__.readyPromise
  const api = {
    ready: false,
    readyPromise,
    benchPromise: null,
    player: null,
  };
  global.__ELEVATOR_H5D__ = api;

  async function boot() {
    const qs = new URLSearchParams(global.location.search);
    const isHeadless = qs.get('headless') === '1' || qs.get('headless') === 'true';
    if (isHeadless) {
      document.body.classList.add('headless');
    }

    const canvas = byId('glCanvas');
    if (!canvas) {
      throw new Error('H5dOrbitCoastApp: Missing #glCanvas element');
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

    const player = new global.H5dOrbitCoastPlayer(canvas, {
      h5dSpecUrl: '../h5d_coast_sync_spec.json',
      h5cSpecUrl: '/exp_elevator_h5c/h5c_gpu_coast_spec.json',
      h5cShaderBaseUrl: '/exp_elevator_h5c/web/shaders',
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
    if (bootStatus) {
      bootStatus.textContent = 'Booting H5d Stage 1 (Global L0 · 141 KB · 0 GLBs · 0 H6b PNGs)...';
    }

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

    const qCeHijack = qs.get('ceHijack') || qs.get('ceStaleLoadHijack') || qs.get('ceH5d1') || qs.get('ceH5c1');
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

    const qCoastTier = qs.get('coastTier') || qs.get('coastQualityTier');
    if (qCoastTier) initialPatch.coastQualityTier = qCoastTier;

    const qCoast1080p = qs.get('coast1080p') || qs.get('hero1080p') || qs.get('coastHero1080p');
    if (qCoast1080p !== null && qCoast1080p !== '') {
      initialPatch.coastHero1080p = (qCoast1080p === '1' || qCoast1080p === 'true');
    }

    const qDeckState = qs.get('deckState') || qs.get('coastDeckState');
    if (qDeckState) initialPatch.coastDeckState = qDeckState;

    const qCladdingState = qs.get('claddingState') || qs.get('orbitCladdingState');
    if (qCladdingState) {
      initialPatch.orbitCladdingState = qCladdingState;
    } else if (qs.get('ochre') === '1' || qs.get('seg5_ochre') === '1') {
      initialPatch.orbitCladdingState = 'seg5_ochre_upgrade';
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

    const qTier = qs.get('tier') || qs.get('activeTier');
    if (qTier) initialPatch.activeTier = qTier;

    if (Object.keys(initialPatch).length > 0) {
      await player.setH5dState(initialPatch);
    }

    if (player.h5bState.activeTier === 'tier3_local' && player._ringStructLoadPromise) {
      await player.waitForRingStructReady(10000);
    }

    if (bootStatus) bootStatus.textContent = '';

    // -----------------------------------------------------------------------
    // GPU Benchmark Suite, Tier-2 4-Phase Breakdown & RTX 3050 Compare State
    // -----------------------------------------------------------------------

    let lastBenchReport = null;
    let lastComparison = null;
    let baselineSwiftshaderCache = null;
    let benchRunning = false;

    function refreshBenchEnvDisplay() {
      if (isHeadless || !global.H5cGpuBench || player.disposed) return;
      const env = global.H5cGpuBench.classifyBackend(player.gl, canvas);
      const psc = player.getParallelShaderCompileInfo();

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

      const pscPill = byId('pscSupportPill');
      if (pscPill && psc) {
        if (psc.supported) {
          pscPill.textContent = `KHR_parallel_shader_compile: YES (${psc.completionStatusHex || '0x91B1'})`;
          pscPill.className = 'phase-badge badge-cruise';
        } else {
          pscPill.textContent = 'KHR_parallel_shader_compile: NO (Sync Compile)';
          pscPill.className = 'phase-badge badge-hold';
        }
      }
    }

    function updateTier2BreakdownStrip() {
      if (isHeadless || player.disposed) return;
      const bd = player.getTier2Breakdown();
      const statusEl = byId('t2BreakdownStatus');
      const setTxt = (id, txt) => {
        const el = byId(id);
        if (el) el.textContent = txt;
      };

      if (!bd || !bd.measured) {
        if (statusEl) statusEl.textContent = 'LAZY (Visit Tier 2 to measure)';
        setTxt('t2FetchMs', '-');
        setTxt('t2ParseMs', '-');
        setTxt('t2CompileMs', '-');
        setTxt('t2UploadMs', '-');
        setTxt('t2OtherMs', '-');
        setTxt('t2TotalMs', '-');
        return;
      }

      if (statusEl) statusEl.textContent = `MEASURED (${bd.assets.length} assets)`;
      setTxt('t2FetchMs', `${bd.networkFetchMs.toFixed(1)} ms`);
      setTxt('t2ParseMs', `${bd.glbParseMs.toFixed(1)} ms`);
      setTxt('t2CompileMs', `${bd.shaderCompileMs.toFixed(1)} ms`);
      setTxt('t2UploadMs', `${bd.textureUploadMs.toFixed(1)} ms`);
      setTxt('t2OtherMs', `${bd.otherSetupMs.toFixed(1)} ms`);
      setTxt('t2TotalMs', `${bd.totalTier2FirstEntryMs.toFixed(1)} ms`);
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

      const shortLabels = (global.H5dBenchCompare && global.H5dBenchCompare.SCENARIO_SHORT_LABELS) || {};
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

      if (compileEl && report.shaderCompileMs) {
        const scObj = report.shaderCompileMs;
        const hwTag = report.realHardwareGpuTested ? 'HW GPU Verified' : 'Software/Unknown (NOT HW GPU)';
        const peaks = report.vramAndHandleLifecycle || report.resourcePeaks || { peakGpuHandles: 0, peakEstimatedVramMb: 0 };
        compileEl.textContent =
          `Boot compile ${scObj.capturedPlayerBootTotalMs.toFixed(1)}ms · Cold ${scObj.coldRecompileTotalMs.toFixed(1)}ms · Peak ${peaks.peakGpuHandles} handles (${peaks.peakEstimatedVramMb.toFixed(1)} MB) · ${hwTag}`;
      }
    }

    function showCompareError(errorCode, reasons) {
      const errBox = byId('benchCompareError');
      if (!errBox) return;
      if (!errorCode && (!reasons || reasons.length === 0)) {
        errBox.style.display = 'none';
        errBox.textContent = '';
        return;
      }
      const list = Array.isArray(reasons) ? reasons : [String(reasons || 'Validation failed')];
      errBox.style.display = 'block';
      errBox.textContent = `[${errorCode || 'VALIDATION_ERROR'}] ${list.join(' | ')}`;
    }

    function renderComparisonResult(cmp) {
      const wrap = byId('benchCompareWrap');
      const covPill = byId('benchCoveragePill');
      const metaEl = byId('benchCompareMeta');
      const compileEl = byId('benchCompareCompile');
      const tbody = byId('benchCompareBody');
      const ringEl = byId('benchCompareRingDelta');

      if (!cmp || !cmp.ok) {
        showCompareError(cmp && cmp.errorCode, cmp && cmp.reasons);
        return;
      }

      showCompareError(null, null);
      if (!wrap || !tbody) return;
      wrap.style.display = 'block';

      if (covPill) {
        covPill.textContent = '已测: RTX 3050 独显 | 未测: 核显 / Apple Silicon / 移动端';
      }

      if (metaEl) {
        const b = cmp.baseline;
        const imp = cmp.imported;
        const rs = cmp.resolutionScaling;
        metaEl.textContent =
          `Baseline [${b.backendClass} · ${rs.baselinePx}] vs Imported [${imp.backendClass} · ${rs.importedPx} (${rs.pixelCountRatio.toFixed(2)}× px)] · Sync speedup ${cmp.speedupSummary.minSyncSpeedupX.toFixed(0)}×–${cmp.speedupSummary.maxSyncSpeedupX.toFixed(0)}×`;
      }

      if (compileEl && cmp.shaderCompileComparison) {
        const sc = cmp.shaderCompileComparison;
        const pOrbitImp = sc.imported.planetOrbitBootCompileMs !== null
          ? ` (planet_orbit ${sc.imported.planetOrbitBootCompileMs.toFixed(1)}ms)`
          : '';
        compileEl.textContent =
          `Compile Boot: Base ${sc.baseline.capturedPlayerBootTotalMs.toFixed(1)}ms vs Imp ${sc.imported.capturedPlayerBootTotalMs.toFixed(1)}ms${pOrbitImp} · Cold ${sc.baseline.coldRecompileTotalMs.toFixed(1)} vs ${sc.imported.coldRecompileTotalMs.toFixed(1)}ms`;
      }

      tbody.innerHTML = '';
      for (let i = 0; i < cmp.scenarios.length; i++) {
        const row = cmp.scenarios[i];
        const tr = document.createElement('tr');

        const tdName = document.createElement('td');
        tdName.textContent = row.shortLabel;

        const tdBaseSync = document.createElement('td');
        tdBaseSync.textContent = `${row.baseline.syncP50Ms.toFixed(1)}`;

        const tdImpRafTq = document.createElement('td');
        const tqStr = row.imported.gpuP50Ms !== null
          ? `${row.imported.gpuP50Ms.toFixed(2)}`
          : 'n/a';
        tdImpRafTq.textContent = `${row.imported.rafP50Ms.toFixed(1)}/${tqStr}`;

        const tdImpSync = document.createElement('td');
        tdImpSync.textContent = `${row.imported.syncP50Ms.toFixed(2)}`;

        const tdSpd = document.createElement('td');
        tdSpd.textContent = `${row.syncSpeedupX.toFixed(0)}×`;
        tdSpd.style.color = '#7ee7af';

        const tdNorm = document.createElement('td');
        tdNorm.textContent = `${row.pixelNormSpeedupX.toFixed(0)}×`;
        tdNorm.style.color = '#ffe3a8';

        tr.appendChild(tdName);
        tr.appendChild(tdBaseSync);
        tr.appendChild(tdImpRafTq);
        tr.appendChild(tdImpSync);
        tr.appendChild(tdSpd);
        tr.appendChild(tdNorm);
        tbody.appendChild(tr);
      }

      if (ringEl && cmp.pairedRingAutoComparison) {
        const rb = cmp.pairedRingAutoComparison.baseline;
        const ri = cmp.pairedRingAutoComparison.imported;
        const tqDelta = ri.deltaGpuTimerMs !== null
          ? ` · TQ GPU ${ri.deltaGpuTimerMs >= 0 ? '+' : ''}${ri.deltaGpuTimerMs.toFixed(3)}ms (${ri.deltaGpuTimerPct >= 0 ? '+' : ''}${ri.deltaGpuTimerPct.toFixed(2)}%)`
          : '';
        ringEl.textContent =
          `RingAuto Δ (t=4.8s): Base Sync ${rb.deltaSyncMs >= 0 ? '+' : ''}${rb.deltaSyncMs.toFixed(2)}ms (${rb.deltaSyncPct.toFixed(2)}%) | Imp Sync ${ri.deltaSyncMs >= 0 ? '+' : ''}${ri.deltaSyncMs.toFixed(2)}ms (${ri.deltaSyncPct.toFixed(2)}%)${tqDelta}`;
      }
    }

    async function resolveBaselineReport(explicitBaseline) {
      if (explicitBaseline) return explicitBaseline;
      if (lastBenchReport) return lastBenchReport;
      if (baselineSwiftshaderCache) return baselineSwiftshaderCache;
      const resp = await fetch(DEFAULT_BASELINE_SWIFTSHADER_URL, { cache: 'no-cache' });
      if (!resp.ok) {
        throw new Error(`Failed to fetch SwiftShader baseline (${resp.status}) from ${DEFAULT_BASELINE_SWIFTSHADER_URL}`);
      }
      baselineSwiftshaderCache = await resp.json();
      return baselineSwiftshaderCache;
    }

    async function loadRtx3050ArchiveAndCompare(opts) {
      if (!global.H5dBenchCompare) {
        throw new Error('H5dOrbitCoastApp: window.H5dBenchCompare is not loaded');
      }
      const o = opts || {};
      const url = o.archiveUrl || player.rtx3050ArchiveUrl;
      const resp = await fetch(url, { cache: 'no-cache' });
      if (!resp.ok) {
        const err = {
          ok: false,
          errorCode: 'ARCHIVE_FETCH_FAILED',
          reasons: [`Failed to fetch RTX 3050 archive from ${url} (HTTP ${resp.status})`],
        };
        showCompareError(err.errorCode, err.reasons);
        return err;
      }
      const rtxReport = await resp.json();
      const baseline = await resolveBaselineReport(o.baselineReport);
      const cmp = global.H5dBenchCompare.compareReports(baseline, rtxReport);
      if (cmp.ok) {
        lastComparison = cmp;
        renderComparisonResult(cmp);
      } else {
        showCompareError(cmp.errorCode, cmp.reasons);
      }
      return cmp;
    }

    async function importAndValidateBenchJson(rawJsonOrObj, opts) {
      if (!global.H5dBenchCompare) {
        throw new Error('H5dOrbitCoastApp: window.H5dBenchCompare is not loaded');
      }
      const o = opts || {};
      const val = global.H5dBenchCompare.validateBenchReport(rawJsonOrObj);
      if (!val.ok) {
        showCompareError(val.errorCode, val.reasons);
        return val;
      }
      const baseline = await resolveBaselineReport(o.baselineReport);
      const cmp = global.H5dBenchCompare.compareReports(baseline, val.report);
      if (cmp.ok) {
        lastComparison = cmp;
        renderComparisonResult(cmp);
      } else {
        showCompareError(cmp.errorCode, cmp.reasons);
      }
      return cmp;
    }

    async function runH5dBenchSuite(opts) {
      if (!global.H5dBenchCompare || !global.H5cGpuBench) {
        throw new Error('H5dOrbitCoastApp: H5cGpuBench and H5dBenchCompare must be loaded');
      }
      if (benchRunning && api.benchPromise) {
        return api.benchPromise;
      }
      benchRunning = true;
      const btnRun = byId('btnRunBench');
      const progEl = byId('benchProgress');
      if (btnRun) {
        btnRun.disabled = true;
        btnRun.textContent = 'Running H5d Benchmark...';
      }
      if (progEl) {
        progEl.style.display = 'block';
        progEl.textContent = 'Starting H5d GPU Benchmark Suite...';
      }

      const runPromise = (async () => {
        try {
          const userOpts = opts || {};
          const report = await global.H5dBenchCompare.runH5dBenchSuite(player, {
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
          updateTier2BreakdownStrip();
          renderBenchReportSummary(report);
          if (progEl) {
            progEl.textContent =
              `Done in ${(report.totalSuiteWallMs / 1000).toFixed(2)}s · ${report.environment.backendClass} · schema ${report.schemaVersion}`;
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
    // Tier 1 Clickable Global Anchor Hotspot Overlay (echoes facilityBuildState!)
    // -----------------------------------------------------------------------

    function updateGlobalAnchorHotspot(telemetry) {
      const hotspot = byId('globalAnchorHotspot');
      if (!hotspot) return;
      if (isHeadless || player.disposed) {
        hotspot.classList.remove('visible');
        return;
      }
      const tel = telemetry || player.getH5dTelemetry();
      const proj = (tel && tel.globalAnchorProjection) || player.projectGlobalAnchorToScreen();
      if (!proj || !proj.visible || player.h5bState.activeTier !== 'tier1_global') {
        hotspot.classList.remove('visible');
        return;
      }

      const fbs = player.getFacilityBuildState();
      const metaEl = byId('anchorHotspotMeta');
      if (metaEl) {
        metaEl.textContent = `Deck ${formatDeckShort(fbs.coastDeckState)} · Orbit ${formatCladdingShort(fbs.orbitCladdingState)}`;
      }

      const box = computeCanvasContentRect(canvas);
      const cssX = box.left + proj.normX * box.width;
      const cssY = box.top + proj.normY * box.height;
      hotspot.style.left = `${cssX.toFixed(1)}px`;
      hotspot.style.top = `${cssY.toFixed(1)}px`;
      hotspot.classList.add('visible');

      const hudEl = byId('hud');
      const hudVisible = hudEl && !hudEl.classList.contains('hidden');
      const rightLimit = hudVisible
        ? Math.min(window.innerWidth - 12, hudEl.getBoundingClientRect().left - 10)
        : (window.innerWidth - 12);
      const pillW = Math.max(hotspot.offsetWidth || 0, 270);
      const shouldFlip = (cssX + pillW - 11) > rightLimit && cssX > (pillW + 16);
      hotspot.classList.toggle('flip-left', shouldFlip);
    }

    // -----------------------------------------------------------------------
    // UI Sync & Live 4-Tier Engineering Telemetry HUD
    // -----------------------------------------------------------------------

    function updateLoadingHoldPill(pending) {
      const pill = byId('loadingHoldPill');
      if (!pill) return;
      if (pending && pending.active) {
        const varTxt = pending.targetVariantKey
          ? ` [${pending.targetVariantKey}]`
          : (pending.targetShot ? ` (${pending.targetShot === 'coast_waterline_upward' ? 'Shot 2' : 'Shot 1'})` : '');
        pill.textContent = `HOLDING ${formatTierShort(pending.heldTier).toUpperCase()} · LOADING ${formatTierShort(pending.targetTier).toUpperCase()}${varTxt}...`;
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
      const h5d = player.h5dState;
      const fbs = player.getFacilityBuildState();
      const st = player.state;

      // Active 4-Tier buttons
      document.querySelectorAll('[data-tier]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-tier') === h5.activeTier);
      });

      const rowT0 = byId('tier0Controls');
      const rowT1 = byId('tier1Controls');
      const rowT2 = byId('tier2Controls');
      const rowT3 = byId('tier3Controls');
      if (rowT0) rowT0.style.display = (h5.activeTier === 'tier0_coast') ? 'block' : 'none';
      if (rowT1) rowT1.style.display = (h5.activeTier === 'tier1_global') ? 'block' : 'none';
      if (rowT2) rowT2.style.display = (h5.activeTier === 'tier2_approach') ? 'block' : 'none';
      if (rowT3) rowT3.style.display = (h5.activeTier === 'tier3_local') ? 'block' : 'none';

      // H6b Coast Quality Tier (C / B) & 2-Shot switcher
      document.querySelectorAll('[data-coast-tier]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-coast-tier') === h5d.coastQualityTier);
      });
      document.querySelectorAll('[data-coast-shot]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-coast-shot') === h5c.coastShot);
      });

      const chkCoast1080p = byId('chkCoast1080p');
      if (chkCoast1080p) {
        chkCoast1080p.checked = Boolean(h5d.coastHero1080p);
      }

      // Section 2: Unified Facility Build State buttons
      document.querySelectorAll('[data-deck-state]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-deck-state') === fbs.coastDeckState);
      });
      document.querySelectorAll('[data-cladding-state]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-cladding-state') === fbs.orbitCladdingState);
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
      const tel = telemetry || player.getH5dTelemetry();
      updateGlobalAnchorHotspot(tel);
      if (isHeadless || !tel) return;

      const rep = player.getLoadingReport();
      const gh = rep.gpuHandles;
      const s = rep.stages;
      const fbs = tel.facilityBuildState || player.getFacilityBuildState();

      // Top-left brand subtitle
      const brandSub = byId('brandSub');
      if (brandSub) {
        const extraTxt = tel.activeTier === 'tier0_coast'
          ? `Tier ${tel.coastQualityTier} · ${tel.coastActiveResolution} · ${formatDeckShort(fbs.coastDeckState)}`
          : `${tel.displayMode === 'true_geometric' ? 'True Geometric' : 'Display-Enhanced'} · ${formatCladdingShort(fbs.orbitCladdingState)}`;
        brandSub.textContent = `${formatTierName(tel.activeTier)} · ${extraTxt} · ${tel.facilityId}`;
      }

      // Tier 0 H6b Contract Card + 1080p readout + cross-tier orbitCladding echo + transport bar
      const coastStatusBadge = byId('coastStatusBadge');
      if (coastStatusBadge) {
        coastStatusBadge.textContent = formatCoastStatusLabel(tel.coastStatus);
        coastStatusBadge.className = `phase-badge ${getCoastStatusTone(tel.coastStatus)}`;
      }
      const coastGradeBadge = byId('coastGradeBadge');
      if (coastGradeBadge) {
        coastGradeBadge.textContent = tel.coastAssetGradeLabel || 'H6b Style E · C 档 (默认)';
      }

      const coast1080pMeta = byId('coast1080pMeta');
      if (coast1080pMeta) {
        const availNote = tel.coastHero1080pSupportedForActive
          ? (tel.coastHero1080p ? 'Active 1920×1080' : 'Shot 1 Base Ready')
          : 'Shot 1 Base Only (720p active)';
        coast1080pMeta.textContent =
          `${availNote} · DL ${formatBytes(tel.coast1080pDownloadBytes)} · ${tel.coast1080pTexHandles} tex · rel ${tel.released1080pTexCount}`;
      }

      const coastDeckStateVal = byId('coastDeckStateVal');
      if (coastDeckStateVal) {
        coastDeckStateVal.textContent = fbs.coastDeckState === 'upgraded_26_5m'
          ? '升位 +8.0 m (26.5 m)'
          : '基准 18.5 m';
      }

      const coastOrbitCladdingEcho = byId('coastOrbitCladdingEcho');
      if (coastOrbitCladdingEcho) {
        coastOrbitCladdingEcho.textContent = fbs.orbitCladdingState === 'seg5_ochre_upgrade'
          ? 'seg_5 赭金升级 (同步至 Tier 2/3)'
          : '骨白陶瓷默认 (Tier 2/3)';
      }

      const coastShaSummary = byId('coastShaSummary');
      if (coastShaSummary) {
        const shaShort = tel.coastActivePlateSha256 ? `${tel.coastActivePlateSha256.slice(0, 12)}…` : 'n/a';
        coastShaSummary.textContent = `${tel.coastActivePlateWidth}×${tel.coastActivePlateHeight} · sha256 ${shaShort}`;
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

      // Section 2 Unified Facility Build State summary
      const facilitySyncBadge = byId('facilitySyncBadge');
      if (facilitySyncBadge) {
        const anyUpgraded = (fbs.coastDeckState === 'upgraded_26_5m' || fbs.orbitCladdingState === 'seg5_ochre_upgrade');
        facilitySyncBadge.textContent = anyUpgraded ? 'MODIFIED SYNCED' : 'BASELINE SYNCED';
        facilitySyncBadge.className = anyUpgraded ? 'phase-badge badge-arrived' : 'phase-badge badge-cruise';
      }
      const facilitySyncSummary = byId('facilitySyncSummary');
      if (facilitySyncSummary) {
        const deferredTag = fbs.pendingOrbitCladdingSync ? ' · 赭金GLB按需挂起' : '';
        facilitySyncSummary.textContent =
          `海岸甲板 ${formatDeckShort(fbs.coastDeckState)} | 轨道包壳 ${formatCladdingShort(fbs.orbitCladdingState)}${deferredTag} · 切换绝不重置传输时钟`;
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
        telTransportLive.textContent =
          `y = ${sign}${tel.y.toFixed(2)} m · v = ${tel.v.toFixed(2)} m/s · ${formatPhaseLabel(tel.phase)}`;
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
          `${gh.livePrototypes} protos · ${gh.coastTexHandles} coast (${gh.coast1080pTexHandles} 1080p) · ${gh.totalHandles} handles · ${vramMb} MB`;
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

      updateTier2BreakdownStrip();
      updateLoadingHoldPill(player.pendingLoadState);
      syncControlsFromState();
    }

    const unsubFrame = player.onFrame((tel) => updateTelemetryHud(tel));
    const unsubNav = player.onNavStatus((pending) => updateLoadingHoldPill(pending));

    refreshBenchEnvDisplay();
    updateTier2BreakdownStrip();
    syncControlsFromState();
    updateTelemetryHud(player.getH5dTelemetry());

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

    // Section 1: 4-Tier Direct Navigation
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

    // H6b Tier C / Tier B switcher
    document.querySelectorAll('[data-coast-tier]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const qTierBtn = btn.getAttribute('data-coast-tier');
        await player.setCoastVariant({ coastQualityTier: qTierBtn });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Tier 0 2-shot switcher (Shot 1 / Shot 2)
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

    // Lazy 1080p Hero checkbox (auto-releases 1080p WebGLTextures when unchecked!)
    const chkCoast1080p = byId('chkCoast1080p');
    bind(chkCoast1080p, 'change', async () => {
      await player.setCoastVariant({ coastHero1080p: Boolean(chkCoast1080p.checked) });
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Section 2: Unified Facility Build State controls
    document.querySelectorAll('[data-deck-state]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const ds = btn.getAttribute('data-deck-state');
        await player.setFacilityBuildState({ coastDeckState: ds });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    document.querySelectorAll('[data-cladding-state]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const cs = btn.getAttribute('data-cladding-state');
        await player.setFacilityBuildState({ orbitCladdingState: cs });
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
        await player.setH5dState({ mode: 'manual_tier', demoPlaying: false, activeTier: 'tier2_approach', tier2Preset: preset });
      });
    });

    document.querySelectorAll('[data-t3-cam]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const cam = btn.getAttribute('data-t3-cam');
        await player.setH5dState({ mode: 'manual_tier', demoPlaying: false, activeTier: 'tier3_local', camera: cam });
      });
    });

    bind(byId('btnResetOrbit'), 'click', () => {
      player.resetCameraOrbit();
      player.renderNow();
    });

    // Section 3: Auto-Demo & Decoupled Transport Clock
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
        await player.setH5dState({ mode: 'auto_demo', demoPlaying: false, demoT: val });
      }
    });

    document.querySelectorAll('[data-demo-jump]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const jt = parseFloat(btn.getAttribute('data-demo-jump') || '0');
        if (isFinite(jt)) {
          await player.setH5dState({ mode: 'auto_demo', demoPlaying: false, demoT: jt });
        }
      });
    });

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

    // Section 4: GPU Benchmark Suite + RTX 3050 Archive + Validated JSON Import
    bind(byId('btnRunBench'), 'click', () => {
      runH5dBenchSuite().catch((err) => {
        console.error('H5d GPU Benchmark Suite failed:', err);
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
      a.download = `h5d_gpu_bench_${cls}_${ts}.json`;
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

    bind(byId('btnLoadRtx3050'), 'click', async () => {
      const btn = byId('btnLoadRtx3050');
      if (btn) btn.disabled = true;
      try {
        await loadRtx3050ArchiveAndCompare();
      } catch (err) {
        showCompareError('ARCHIVE_COMPARE_ERROR', [err.message]);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    const fileInput = byId('fileImportBenchJson');
    bind(byId('btnImportBenchJson'), 'click', () => {
      if (fileInput) {
        fileInput.value = '';
        fileInput.click();
      }
    });

    bind(fileInput, 'change', async () => {
      const file = fileInput && fileInput.files && fileInput.files[0];
      if (!file) return;
      try {
        const text = await file.text();
        await importAndValidateBenchJson(text);
      } catch (err) {
        showCompareError('IMPORT_READ_ERROR', [err.message]);
      }
    });

    // Section 5: Scale & Diagnostics
    document.querySelectorAll('[data-display-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        await player.setH5dState({ displayMode: btn.getAttribute('data-display-mode') });
      });
    });

    document.querySelectorAll('[data-ring-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        await player.setH5dState({ ringStructMode: btn.getAttribute('data-ring-mode') });
      });
    });

    document.querySelectorAll('[data-sun]').forEach((btn) => {
      bind(btn, 'click', async () => {
        await player.setH5dState({ sunPreset: btn.getAttribute('data-sun') });
      });
    });

    const chkSlowNet = byId('chkSlowNet');
    bind(chkSlowNet, 'change', async () => {
      await player.setH5dState({ simulatedSlowDelayMs: chkSlowNet.checked ? 900 : 0 });
    });

    const chkCeHijack = byId('chkCeHijack');
    bind(chkCeHijack, 'change', async () => {
      await player.setH5dState({ ceStaleLoadHijack: chkCeHijack.checked });
    });

    const chkSimMissingCoast = byId('chkSimMissingCoast');
    bind(chkSimMissingCoast, 'change', async () => {
      await player.setH5dState({ simulateMissingCoastUrl: chkSimMissingCoast.checked });
    });

    const chkSimCoastHash = byId('chkSimCoastHash');
    bind(chkSimCoastHash, 'change', async () => {
      await player.setH5dState({ simulateCoastHashMismatch: chkSimCoastHash.checked });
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
    // Automated Verification & Benchmark API: window.__ELEVATOR_H5D__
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

      async setH5dState(patch) {
        const tel = await player.setH5dState(patch);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      async setH5cState(patch) {
        return this.setH5dState(patch);
      },

      async setH5bState(patch) {
        return this.setH5dState(patch);
      },

      async setFacilityBuildState(patch, opts) {
        const res = await player.setFacilityBuildState(patch, opts);
        syncControlsFromState();
        updateTelemetryHud(res.telemetry);
        return res;
      },

      getFacilityBuildState() {
        return player.getFacilityBuildState();
      },

      async setCoastVariant(patch, opts) {
        const res = await player.setCoastVariant(patch, opts);
        syncControlsFromState();
        updateTelemetryHud(res.telemetry);
        return res;
      },

      async setCoastAssetPack(pack, opts) {
        const res = await player.setCoastAssetPack(pack, opts);
        syncControlsFromState();
        updateTelemetryHud();
        return res;
      },

      release1080pTextures() {
        const res = player.release1080pTextures();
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

      getH5dTelemetry() {
        return player.getH5dTelemetry();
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

      getTier2Breakdown() {
        return player.getTier2Breakdown();
      },

      getParallelShaderCompileInfo() {
        return player.getParallelShaderCompileInfo();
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
          navigation = await player.navigateToTier('tier0_coast', {
            coastShot: o.coastShot,
            coastQualityTier: o.coastQualityTier,
            coastDeckState: o.coastDeckState,
            coastHero1080p: o.coastHero1080p,
          });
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

      runH5dBenchSuite(opts) {
        return runH5dBenchSuite(opts);
      },

      runGpuBenchSuite(opts) {
        return runH5dBenchSuite(opts);
      },

      getLastBenchReport() {
        return lastBenchReport;
      },

      loadRtx3050ArchiveAndCompare(opts) {
        return loadRtx3050ArchiveAndCompare(opts);
      },

      importAndValidateBenchJson(rawJsonOrObj, opts) {
        return importAndValidateBenchJson(rawJsonOrObj, opts);
      },

      getLastComparison() {
        return lastComparison;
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

    // Auto-run GPU Benchmark Suite if URL includes ?bench=1
    const autoBench = qs.get('bench') === '1' || qs.get('bench') === 'true';
    const autoCompareRtx = qs.get('compareRtx3050') === '1' || qs.get('compareRtx3050') === 'true';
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
      runH5dBenchSuite(benchOpts)
        .then(async (rep) => {
          if (autoCompareRtx && rep) {
            await loadRtx3050ArchiveAndCompare({ baselineReport: rep });
          }
          return rep;
        })
        .catch((err) => {
          console.error('H5d auto-benchmark (?bench=1) failed:', err);
          global.__h5dBenchError = err.message;
        });
    } else if (autoCompareRtx) {
      loadRtx3050ArchiveAndCompare().catch((err) => {
        console.error('H5d auto RTX 3050 compare failed:', err);
      });
    }

    resolveReady(api);
  }

  boot().catch((err) => {
    console.error('H5dOrbitCoastApp boot failed:', err);
    const bootStatus = byId('bootStatus');
    if (bootStatus) {
      bootStatus.textContent = `BOOT ERROR: ${err.message}`;
      bootStatus.classList.add('error');
    }
    global.__h5dElevatorBootError = err.message;
    rejectReady(err);
  });
})(window);
