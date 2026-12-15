/**
 * Starfire Experiment H5b — Multi-Scale Orbit-to-Elevator Interactive App & QA Harness.
 *
 * Boots `H5bOrbitPlayer` on `#glCanvas`, binds the multi-scale interactive HUD:
 *   1. Direct Tier Navigation (`1 · Global L0`, `2 · Approach (2.4->0.84 km)`, `3 · Local Ring-0 (H4d)`)
 *      + Loading Hold indicator pill (Hold-Previous-Valid-Frame)
 *   2. Auto-Demo Route (`0.0-14.2 s`) with Play/Pause, Reset, Scrubber & Cut 1/Cut 2/H5 End/Dock markers
 *   3. Decoupled Transport Clock (`trip_h4b_seg0_to_seg1_local56m`, `0.0-10.0 s`) with Play/Pause,
 *      Scrubber, quick jumps (`1.0 s`, `4.6 s Crossing`, `4.8 s Peak`, `9.6 s Docked`), live y/v/phase,
 *      and honest scale fraction (`56 m = 11.7% of 480 m`)
 *   4. Scale, Material & Diagnostic Controls (`Display-Enhanced / True Geometric`, `RingAuto / RingOn / RingOff`,
 *      `Slow-Net 1200ms`, `CE-H5B-1 Stale Hijack`, Sun relight, seg_5 Ochre swap, Standalone H4d Fallback Link)
 *   5. Live Staged Loading & Handle Telemetry (Stage 1..4 bytes, GPU handles, VRAM, draws, active ring weights)
 *
 * URL query parameters:
 *   ?headless=1&w=1280&h=720&tier=tier1_global|tier2_approach|tier3_local
 *   &tier1U=...&tier2U=...&tier2Preset=start_2400m|key_1800m|end_841m
 *   &tLocal=...&demoT=...&mode=manual_tier|auto_demo
 *   &display=display_enhanced|true_geometric&ringMode=RingAuto|RingOn|RingOff
 *   &slowDelayMs=0&ceHijack=0&cam=...&sun=...&ochre=0&atmoGain=...
 *
 * Exposes `window.__ELEVATOR_H5B__` for automated Playwright verification.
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
    if (tier === 'tier2_approach') return 'Tier 2 · Approach (2.4→0.84 km)';
    if (tier === 'tier3_local') return 'Tier 3 · Local Ring-0 (H4d)';
    return 'Tier 1 · Global L0 (R=6,378 km)';
  }

  function formatTierShort(tier) {
    if (tier === 'tier2_approach') return 'Tier 2 Approach';
    if (tier === 'tier3_local') return 'Tier 3 Local H4d';
    return 'Tier 1 Global L0';
  }

  let resolveReady = null;
  let rejectReady = null;
  const readyPromise = new Promise((res, rej) => {
    resolveReady = res;
    rejectReady = rej;
  });

  // Expose shell API synchronously so Playwright can await window.__ELEVATOR_H5B__.readyPromise immediately
  const api = {
    ready: false,
    readyPromise,
    player: null,
  };
  global.__ELEVATOR_H5B__ = api;

  async function boot() {
    const qs = new URLSearchParams(global.location.search);
    const isHeadless = qs.get('headless') === '1' || qs.get('headless') === 'true';
    if (isHeadless) {
      document.body.classList.add('headless');
    }

    const canvas = byId('glCanvas');
    if (!canvas) {
      throw new Error('H5bOrbitApp: Missing #glCanvas element');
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

    const player = new global.H5bOrbitPlayer(canvas, {
      h5bSpecUrl: '../h5b_orbit_player_spec.json',
      h4dSpecUrl: '/exp_elevator_h4d/elevator_h4d_spec.json',
      shaderBaseUrl: '/exp_elevator_h4b/web/shaders',
      h4dShaderBaseUrl: '/exp_elevator_h4d/web/shaders',
      h5bShaderBaseUrl: './shaders',
      assetBaseUrl: '/exp_elevator_h4b',
      ringStructUrl: '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
    });
    api.player = player;

    const bootStatus = byId('bootStatus');
    if (bootStatus) bootStatus.textContent = 'Booting H5b Stage 1 (Global L0 · 141 KB)...';

    await player.init();

    // Parse URL query parameter overrides cleanly
    const initialPatch = {};

    const qMode = qs.get('mode');
    if (qMode) initialPatch.mode = qMode;

    const qDisplay = qs.get('display') || qs.get('displayMode');
    if (qDisplay) initialPatch.displayMode = qDisplay;

    const qSlowDelay = qs.get('slowDelayMs') || qs.get('simulatedSlowDelayMs');
    if (qSlowDelay !== null && qSlowDelay !== '') {
      const ms = parseFloat(qSlowDelay);
      if (isFinite(ms) && ms >= 0) initialPatch.simulatedSlowDelayMs = ms;
    }

    const qCeHijack = qs.get('ceHijack') || qs.get('ceStaleLoadHijack');
    if (qCeHijack !== null && qCeHijack !== '') {
      initialPatch.ceStaleLoadHijack = (qCeHijack === '1' || qCeHijack === 'true');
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
      await player.setH5bState(initialPatch);
    }

    // If cold-started on Tier 3 close-up where H4d triggered lazy ring texture load, wait cleanly
    if (player.h5bState.activeTier === 'tier3_local' && player._ringStructLoadPromise) {
      await player.waitForRingStructReady(10000);
    }

    if (bootStatus) bootStatus.textContent = '';

    // -----------------------------------------------------------------------
    // UI Sync & Live Engineering Telemetry HUD
    // -----------------------------------------------------------------------

    function updateLoadingHoldPill(pending) {
      const pill = byId('loadingHoldPill');
      if (!pill) return;
      if (pending && pending.active) {
        pill.textContent = `HOLDING ${formatTierShort(pending.heldTier).toUpperCase()} · LOADING ${formatTierShort(pending.targetTier).toUpperCase()}...`;
        pill.classList.add('visible');
      } else {
        pill.textContent = '';
        pill.classList.remove('visible');
      }
    }

    function syncControlsFromState() {
      const h5 = player.h5bState;
      const st = player.state;

      // Active Tier buttons
      document.querySelectorAll('[data-tier]').forEach((btn) => {
        const t = btn.getAttribute('data-tier');
        btn.classList.toggle('active', t === h5.activeTier);
      });

      // Tier-specific sub-controls visibility
      const rowT1 = byId('tier1Controls');
      const rowT2 = byId('tier2Controls');
      const rowT3 = byId('tier3Controls');
      if (rowT1) rowT1.style.display = (h5.activeTier === 'tier1_global') ? 'block' : 'none';
      if (rowT2) rowT2.style.display = (h5.activeTier === 'tier2_approach') ? 'block' : 'none';
      if (rowT3) rowT3.style.display = (h5.activeTier === 'tier3_local') ? 'block' : 'none';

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
        btnResetOrbit.disabled = !player._orbitOverride.active;
        btnResetOrbit.classList.toggle('active', Boolean(player._orbitOverride.active));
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

      // Scale & Material controls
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

      updateLoadingHoldPill(player.pendingLoadState);
    }

    function updateTelemetryHud(telemetry) {
      if (isHeadless) return;
      const tel = telemetry || player.getH5bTelemetry();
      if (!tel) return;

      const rep = player.getLoadingReport();
      const gh = rep.gpuHandles;
      const s = rep.stages;

      // Top-left brand subtitle
      const brandSub = byId('brandSub');
      if (brandSub) {
        const modeTxt = tel.displayMode === 'true_geometric' ? 'True Geometric' : 'Display-Enhanced';
        brandSub.textContent = `${formatTierName(tel.activeTier)} · ${modeTxt} · ${tel.facilityId}`;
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

      // Stage 1..4 Progressive Loading badges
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
      setStageBadge('st1Bytes', s.tier1_global, '0 B');
      setStageBadge('st2Bytes', s.tier2_approach, 'LAZY · 0 B');
      setStageBadge('st3Bytes', s.tier3_local, 'LAZY · 0 B');
      setStageBadge('st4Bytes', s.tier3_ring_struct, 'LAZY · 0 B');

      const telTotalBytes = byId('telTotalBytes');
      if (telTotalBytes) {
        telTotalBytes.textContent = `Init ${formatBytes(rep.initialBootDownloadBytes)} · Total ${formatBytes(rep.totalDownloadBytes)}`;
      }

      const telGpuHandles = byId('telGpuHandles');
      if (telGpuHandles) {
        const vramMb = (gh.totalGpuBytes / (1024 * 1024)).toFixed(2);
        telGpuHandles.textContent = `${gh.livePrototypes} protos · ${gh.totalHandles} handles · ${vramMb} MB VRAM`;
      }

      const telDraws = byId('telDraws');
      if (telDraws) {
        telDraws.textContent = `Total ${tel.drawCalls} (M:${tel.mainDraws} G:${tel.globalShadowDraws} L:${tel.localShadowDraws} P:${tel.planetDraws})`;
      }

      const telRingWeights = byId('telRingWeights');
      if (telRingWeights) {
        const audit = tel.ringStructAudit;
        const rows = (audit && audit.perRingTable) || [];
        const active = rows.filter((r) => r.effectiveWeight > 0.005);
        if (tel.activeTier !== 'tier3_local') {
          telRingWeights.textContent = `${tel.ringStructMode} (Tier ${tel.tierIndex} · 0 active)`;
        } else if (active.length === 0) {
          telRingWeights.textContent = `${tel.ringStructMode} · 0 active (${tel.ringStructStatus})`;
        } else {
          const summary = active.slice(0, 3).map((r) => `${r.id}:${r.effectiveWeight.toFixed(2)}`).join(' ');
          telRingWeights.textContent = `${active.length} active · ${summary}`;
        }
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

    syncControlsFromState();
    updateTelemetryHud(player.getH5bTelemetry());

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

    // Section 1: Direct Tier Jump buttons (NEVER reset decoupled transport clock!)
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
        await player.setH5bState({ mode: 'manual_tier', demoPlaying: false, activeTier: 'tier2_approach', tier2Preset: preset });
      });
    });

    document.querySelectorAll('[data-t3-cam]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const cam = btn.getAttribute('data-t3-cam');
        await player.setH5bState({ mode: 'manual_tier', demoPlaying: false, activeTier: 'tier3_local', camera: cam });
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
        await player.setH5bState({ mode: 'auto_demo', demoPlaying: false, demoT: val });
      }
    });

    document.querySelectorAll('[data-demo-jump]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const jt = parseFloat(btn.getAttribute('data-demo-jump') || '0');
        if (isFinite(jt)) {
          await player.setH5bState({ mode: 'auto_demo', demoPlaying: false, demoT: jt });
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

    // Section 4: Scale, Material & Diagnostic Controls
    document.querySelectorAll('[data-display-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const dm = btn.getAttribute('data-display-mode');
        await player.setH5bState({ displayMode: dm });
      });
    });

    document.querySelectorAll('[data-ring-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const rm = btn.getAttribute('data-ring-mode');
        await player.setH5bState({ ringStructMode: rm });
      });
    });

    document.querySelectorAll('[data-sun]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const sun = btn.getAttribute('data-sun');
        await player.setH5bState({ sunPreset: sun });
      });
    });

    const chkSeg5Ochre = byId('chkSeg5Ochre');
    bind(chkSeg5Ochre, 'change', async () => {
      const nextOverrides = { ...player.state.claddingOverrides };
      if (chkSeg5Ochre.checked) nextOverrides.seg_5 = 'cladding_ochre_service_v1';
      else delete nextOverrides.seg_5;
      await player.setH5bState({ claddingOverrides: nextOverrides });
    });

    const chkSlowNet = byId('chkSlowNet');
    bind(chkSlowNet, 'change', async () => {
      await player.setH5bState({ simulatedSlowDelayMs: chkSlowNet.checked ? 1200 : 0 });
    });

    const chkCeHijack = byId('chkCeHijack');
    bind(chkCeHijack, 'change', async () => {
      await player.setH5bState({ ceStaleLoadHijack: chkCeHijack.checked });
    });

    // Canvas mouse orbit, wheel zoom, double-click reset across all 3 tiers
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
      if (dragMovedPx >= 3) {
        player.orbitBy(dx, dy);
        syncControlsFromState();
      }
    });

    const endDrag = (e) => {
      if (!dragging) return;
      dragging = false;
      try { canvas.releasePointerCapture(e.pointerId); } catch (_) {}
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
      if (fixedResolution || isHeadless || player.disposed) return;
      const sz = computeCanvasSize();
      player.resize(sz.w, sz.h);
      player.renderNow();
    });

    // -----------------------------------------------------------------------
    // Automated Headless QA API: window.__ELEVATOR_H5B__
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

      async setH5bState(patch) {
        const tel = await player.setH5bState(patch);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      async setState(patch) {
        return this.setH5bState(patch);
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

      getH5bTelemetry() {
        return player.getH5bTelemetry();
      },

      getLoadingReport() {
        return player.getLoadingReport();
      },

      getGpuHandleStats() {
        return player.getGpuHandleStats();
      },

      benchmarkSync(opts) {
        return player.benchmarkSync(opts);
      },

      resize(w, h) {
        player.resize(w, h);
        return player.renderNow();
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
        const res = player.disposeAndVerify();
        api.ready = false;
        return res;
      },
    });

    resolveReady(api);
  }

  boot().catch((err) => {
    console.error('H5bOrbitApp boot failed:', err);
    const bootStatus = byId('bootStatus');
    if (bootStatus) {
      bootStatus.textContent = `BOOT ERROR: ${err.message}`;
      bootStatus.classList.add('error');
    }
    global.__h5bElevatorBootError = err.message;
    rejectReady(err);
  });
})(window);
