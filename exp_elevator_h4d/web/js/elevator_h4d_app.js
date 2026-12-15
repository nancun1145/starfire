/**
 * Starfire Experiment H4d — 10-Segment Instanced Elevator (H4b Mode C)
 * + Per-Ring Adaptive Tier-B Structural Layer (H4c) Interactive App & QA Harness.
 *
 * Boots `ElevatorH4dRenderer` on `#glCanvas`, binds interactive HUD controls grouped by:
 *   - Group 1: Geometry & Shadow (Mode C vs Mode B, Frustum Culling, 2/3/10 Segs, F3/F1/Clay)
 *   - Group 2: Ring Structure Material (RingOff/RingOn/RingAuto, 1.0x/0.55x, Space A/B toggle,
 *              live per-ring weight & projection table, shared handle / bytes / SHA-256 badges)
 *   - Playback & Cameras (`cam_scale_tracking_10s` + keyframe jumps 0.5/2.9/4.6/4.8/5.6/9.6s,
 *              `cam_diag_closeup`, `cam_multiring_oblique`, `cam_overview_10seg`)
 *   - Relight, `seg_5` Ochre swap + restore, and diagnostic guards (CE-D1, Proto Mismatch, 404 Tex)
 *
 * Parses URL parameters (`?headless=1&w=1280&h=720&cam=...&t=...&ringMode=RingAuto&renderMode=...&cull=1&shading=f3&segs=10&strength=1.0&sun=sun_default`)
 * and exposes `window.__ELEVATOR_H4D__` for automated Playwright verification.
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

  function formatRingStatusBadge(audit) {
    if (!audit) return { text: 'INIT', cls: 'badge-hold' };
    const st = audit.ringStructStatus;
    if (st === 'fallback_proto_hash_mismatch') return { text: 'FALLBACK: PROTO SHA', cls: 'badge-brake' };
    if (st === 'fallback_tex_hash_mismatch') return { text: 'FALLBACK: TEX SHA', cls: 'badge-brake' };
    if (st === 'fallback_missing') return { text: 'FALLBACK: 404 MISS', cls: 'badge-brake' };
    if (st === 'loading') return { text: 'PREFETCHING...', cls: 'badge-warn' };
    if (st === 'ready') return { text: `READY (${audit.activeRingCount} active)`, cls: 'badge-cruise' };
    if (st === 'ready_disabled_ringoff' || st === 'idle_ringoff') return { text: 'RING OFF (BIT-EXACT)', cls: 'badge-hold' };
    if (st === 'released_no_rings') return { text: 'RELEASED (0 RINGS)', cls: 'badge-hold' };
    return { text: 'LAZY IDLE (0 B)', cls: 'badge-active' };
  }

  let resolveReady = null;
  let rejectReady = null;
  const readyPromise = new Promise((res, rej) => {
    resolveReady = res;
    rejectReady = rej;
  });

  // Expose shell handle synchronously so Playwright can await window.__ELEVATOR_H4D__.readyPromise immediately
  const api = {
    ready: false,
    readyPromise,
    renderer: null,
  };
  global.__ELEVATOR_H4D__ = api;

  async function boot() {
    const qs = new URLSearchParams(global.location.search);
    const isHeadless = qs.get('headless') === '1' || qs.get('headless') === 'true';
    if (isHeadless) {
      document.body.classList.add('headless');
    }

    const canvas = byId('glCanvas');
    if (!canvas) {
      throw new Error('ElevatorH4dApp: Missing #glCanvas element');
    }

    const qsW = parseInt(qs.get('w') || '', 10);
    const qsH = parseInt(qs.get('h') || '', 10);
    const fixedResolution = (isFinite(qsW) && qsW > 0 && isFinite(qsH) && qsH > 0);

    function computeCanvasSize() {
      if (fixedResolution) {
        return { w: qsW, h: qsH };
      }
      if (isHeadless) {
        return { w: 1280, h: 720 };
      }
      const vw = Math.max(320, global.innerWidth || 1280);
      const vh = Math.max(240, global.innerHeight || 720);
      const dpr = Math.min(2.0, global.devicePixelRatio || 1.0);
      return {
        w: Math.round(vw * dpr),
        h: Math.round(vh * dpr),
      };
    }

    const initSize = computeCanvasSize();
    canvas.width = initSize.w;
    canvas.height = initSize.h;
    if (fixedResolution) {
      canvas.style.width = `${initSize.w}px`;
      canvas.style.height = `${initSize.h}px`;
    }

    const renderer = new global.ElevatorH4dRenderer(canvas, {
      specUrl: '../elevator_h4d_spec.json',
      shaderBaseUrl: '/exp_elevator_h4b/web/shaders',
      h4dShaderBaseUrl: './shaders',
      assetBaseUrl: '..',
    });
    api.renderer = renderer;

    const bootStatus = byId('bootStatus');
    if (bootStatus) bootStatus.textContent = 'Initializing H4d WebGL2 (Mode C + Pinned SHA-256)...';

    await renderer.init();

    // Parse URL query parameter overrides cleanly via setState
    const initialPatch = {};

    const qSeg = qs.get('segs') || qs.get('segments') || qs.get('seg') || qs.get('numSegments');
    if (qSeg !== null && qSeg !== '') {
      const nSeg = parseInt(qSeg, 10);
      if (isFinite(nSeg) && nSeg >= 1) initialPatch.numSegments = nSeg;
    }

    const qRenderMode = qs.get('renderMode');
    const qMode = qs.get('mode');
    if (qRenderMode) {
      initialPatch.renderMode = qRenderMode;
    } else if (qMode) {
      if (/^(clay|neutral|f1|f3|f3_closeup_auto|f3_auto)$/i.test(qMode)) {
        initialPatch.shadingMode = qMode;
      } else {
        initialPatch.renderMode = qMode;
      }
    }

    const qShading = qs.get('shading') || qs.get('shader') || qs.get('shadingMode');
    if (qShading) initialPatch.shadingMode = qShading;

    const qCull = qs.get('cull') || qs.get('culling') || qs.get('frustumCulling');
    if (qCull !== null && qCull !== '') {
      initialPatch.frustumCulling = (qCull === '1' || qCull === 'true');
    }

    const qCam = qs.get('cam') || qs.get('camera');
    if (qCam) initialPatch.camera = qCam;

    const qRingMode = qs.get('ringMode') || qs.get('ringStructMode');
    if (qRingMode) initialPatch.ringStructMode = qRingMode;

    const qStrength = qs.get('strength') || qs.get('ringStructStrength');
    if (qStrength !== null && qStrength !== '') {
      const sv = parseFloat(qStrength);
      if (isFinite(sv)) initialPatch.ringStructStrength = sv;
    }

    const qSun = qs.get('sun') || qs.get('sunPreset');
    if (qSun) initialPatch.sunPreset = qSun;

    const qDiag = qs.get('diag') || qs.get('diagMode');
    if (qDiag !== null && qDiag !== '') {
      const dVal = parseInt(qDiag, 10);
      if (isFinite(dVal)) initialPatch.diagMode = dVal;
    }

    const qT = qs.get('t');
    if (qT !== null && qT !== '') {
      const tVal = parseFloat(qT);
      if (isFinite(tVal)) initialPatch.t = tVal;
    }

    const qStartY = qs.get('startY');
    if (qStartY !== null && qStartY !== '') {
      const sy = parseFloat(qStartY);
      if (isFinite(sy)) initialPatch.startY = sy;
    }

    const qStopY = qs.get('stopY') || qs.get('targetStopY');
    if (qStopY !== null && qStopY !== '') {
      const ty = parseFloat(qStopY);
      if (isFinite(ty)) initialPatch.targetStopY = ty;
    }

    if (qs.get('ceD1') === '1' || qs.get('ceRingGlobalCoupling') === '1') {
      initialPatch.ceRingGlobalCoupling = true;
    }
    if (qs.get('simProtoMismatch') === '1' || qs.get('simulateProtoHashMismatch') === '1') {
      initialPatch.simulateProtoHashMismatch = true;
    }
    if (qs.get('simMissingTex') === '1' || qs.get('simulateMissingRingTex') === '1') {
      initialPatch.simulateMissingRingTex = true;
    }
    if (qs.get('ochre') === '1' || qs.get('seg5_ochre') === '1') {
      initialPatch.claddingOverrides = { seg_5: 'cladding_ochre_service_v1' };
    }
    if (qs.get('bleed') === '1' || qs.get('ceb1') === '1') {
      initialPatch.ceInstancingBleed = true;
    }
    if (qs.get('ce1') === '1') initialPatch.ceShrunkRingBore = true;
    if (qs.get('ceg1') === '1' || qs.get('ce2') === '1') {
      initialPatch.ceMisalignedRail = true;
      initialPatch.ceMisalignedJointIndex = 5;
    }

    if (Object.keys(initialPatch).length > 0) {
      await renderer.setState(initialPatch);
    }

    // If initial state triggered ring texture loading (e.g. RingOn or close-up cam in RingAuto),
    // wait for it cleanly before resolving readyPromise. At Far Overview RingAuto, this triggers 0 fetches!
    if (renderer._ringStructLoadPromise) {
      await renderer.waitForRingStructReady(10000);
    }

    if (bootStatus) bootStatus.textContent = '';

    let lastPickInfo = null;
    let lastActiveRingMode = renderer.state.ringStructMode === 'RingOn' ? 'RingOn' : 'RingAuto';

    // -----------------------------------------------------------------------
    // UI Sync & Live Engineering Telemetry HUD
    // -----------------------------------------------------------------------

    function syncControlsFromState() {
      const st = renderer.getState();

      if (st.ringStructMode === 'RingAuto' || st.ringStructMode === 'RingOn') {
        lastActiveRingMode = st.ringStructMode;
      }

      // Group 1: Render mode, culling, segments, shading
      document.querySelectorAll('[data-render-mode]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-render-mode') === st.renderMode);
      });

      const chkFrustumCulling = byId('chkFrustumCulling');
      if (chkFrustumCulling) chkFrustumCulling.checked = Boolean(st.frustumCulling);

      document.querySelectorAll('[data-segments]').forEach((btn) => {
        const val = parseInt(btn.getAttribute('data-segments') || '', 10);
        btn.classList.toggle('active', val === st.numSegments);
      });

      document.querySelectorAll('[data-shading]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-shading') === st.shadingMode);
      });

      // Group 2: Ring Structure Material
      document.querySelectorAll('[data-ring-mode]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-ring-mode') === st.ringStructMode);
      });

      document.querySelectorAll('[data-ring-strength]').forEach((btn) => {
        const sv = parseFloat(btn.getAttribute('data-ring-strength') || '1.0');
        btn.classList.toggle('active', Math.abs(sv - st.ringStructStrength) < 0.05);
      });

      const btnRingAB = byId('btnRingABToggle');
      if (btnRingAB) {
        if (st.ringStructMode === 'RingOff') {
          btnRingAB.textContent = `Space A/B: Off → ${lastActiveRingMode}`;
          btnRingAB.classList.remove('active');
        } else {
          btnRingAB.textContent = `Space A/B: ${st.ringStructMode} → RingOff`;
          btnRingAB.classList.add('active');
        }
      }

      // Group 3: Playback & Cameras
      const rngTime = byId('rngTime');
      if (rngTime && document.activeElement !== rngTime) {
        rngTime.value = st.t.toFixed(2);
      }
      const lblTime = byId('lblTime');
      if (lblTime) {
        lblTime.textContent = `${st.t.toFixed(2)}s / 10.00s`;
      }

      const btnPlayPause = byId('btnPlayPause');
      if (btnPlayPause) {
        if (st.playing) {
          btnPlayPause.textContent = 'Pause';
          btnPlayPause.classList.add('active');
        } else if (st.t >= 9.999) {
          btnPlayPause.textContent = 'Arrived (Reset)';
          btnPlayPause.classList.remove('active');
        } else {
          btnPlayPause.textContent = 'Play Single Trip';
          btnPlayPause.classList.remove('active');
        }
      }

      document.querySelectorAll('[data-cam]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-cam') === st.camera);
      });

      document.querySelectorAll('[data-jump-t]').forEach((btn) => {
        const jt = parseFloat(btn.getAttribute('data-jump-t') || '-1');
        btn.classList.toggle(
          'active',
          st.camera === 'cam_scale_tracking_10s' && Math.abs(st.t - jt) < 0.06
        );
      });

      const btnResetOrbit = byId('btnResetOrbit');
      if (btnResetOrbit) {
        btnResetOrbit.disabled = !st.orbitActive;
        btnResetOrbit.classList.toggle('active', Boolean(st.orbitActive));
      }

      // Group 4: Lighting, Swap & Diagnostic Guards
      document.querySelectorAll('[data-sun]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-sun') === st.sunPreset);
      });

      const selDiagMode = byId('selDiagMode');
      if (selDiagMode) selDiagMode.value = String(st.diagMode | 0);

      const chkSeg5Ochre = byId('chkSeg5Ochre');
      if (chkSeg5Ochre) {
        chkSeg5Ochre.checked = Boolean(
          st.claddingOverrides && st.claddingOverrides.seg_5 === 'cladding_ochre_service_v1'
        );
      }

      const chkCeD1 = byId('chkCeD1');
      if (chkCeD1) chkCeD1.checked = Boolean(st.ceRingGlobalCoupling);

      const chkSimProtoMismatch = byId('chkSimProtoMismatch');
      if (chkSimProtoMismatch) chkSimProtoMismatch.checked = Boolean(st.simulateProtoHashMismatch);

      const chkSimMissingTex = byId('chkSimMissingTex');
      if (chkSimMissingTex) chkSimMissingTex.checked = Boolean(st.simulateMissingRingTex);
    }

    function updatePerRingTable(audit) {
      const tbody = byId('perRingTableBody');
      if (!tbody || !audit) return;
      const rows = audit.perRingTable || [];
      if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" class="muted-cell">No coupling rings (numSegments ≤ 1)</td></tr>';
        return;
      }
      const html = [];
      for (let i = 0; i < rows.length; i++) {
        const r = rows[i];
        const wPct = Math.round(r.effectiveWeight * 100);
        const diamPct = (r.diamFracH * 100).toFixed(1);
        const visCls = r.visibleInFrustum ? 'vis-yes' : 'vis-no';
        const visTxt = r.visibleInFrustum ? 'IN' : 'OUT';
        const rowCls = r.effectiveWeight > 0.005 ? 'ring-row-active' : '';
        html.push(
          `<tr class="${rowCls}">` +
            `<td class="col-id">${r.id}</td>` +
            `<td>${r.worldY.toFixed(0)}</td>` +
            `<td class="${visCls}">${visTxt}</td>` +
            `<td>${r.distM.toFixed(0)}m</td>` +
            `<td>${diamPct}%</td>` +
            `<td>${r.projectedOuterPx.toFixed(0)}</td>` +
            `<td class="col-w"><span class="w-bar-wrap"><span class="w-bar" style="width:${wPct}%"></span></span><span class="w-num">${r.effectiveWeight.toFixed(2)}</span></td>` +
          `</tr>`
        );
      }
      tbody.innerHTML = html.join('');
    }

    function updateTelemetryHud(telemetry) {
      if (isHeadless) return;
      const tel = telemetry || renderer.lastFrameTelemetry;
      if (!tel) return;

      const audit = tel.ringStructAudit || renderer.getRingStructAudit();
      const gh = renderer.getGpuHandleStats();

      // Phase & time
      const phaseBadge = byId('phaseBadge');
      if (phaseBadge) {
        phaseBadge.textContent = formatPhaseLabel(tel.phase);
        phaseBadge.className = `phase-badge ${getPhaseToneClass(tel.phase)}`;
      }
      const lblTime = byId('lblTime');
      if (lblTime) lblTime.textContent = `${tel.t.toFixed(2)}s / 10.00s`;
      const rngTime = byId('rngTime');
      if (rngTime && document.activeElement !== rngTime) {
        rngTime.value = tel.t.toFixed(2);
      }

      // Ring structure badges
      const stInfo = formatRingStatusBadge(audit);
      const elRingStatus = byId('badgeRingStatus');
      if (elRingStatus) {
        elRingStatus.textContent = stInfo.text;
        elRingStatus.className = `phase-badge ${stInfo.cls}`;
      }

      const elHandle = byId('badgeRingHandle');
      if (elHandle) {
        if (audit.ringStructLoaded) {
          elHandle.textContent = `Tex #${audit.ringStructTexHandleId} (shared=${audit.uniqueRingTexHandlesAcrossActiveRings})`;
          elHandle.className = 'mini-badge ok';
        } else {
          elHandle.textContent = 'Tex: Unloaded';
          elHandle.className = 'mini-badge';
        }
      }

      const elBytes = byId('badgeRingBytes');
      if (elBytes) {
        elBytes.textContent = `DL ${formatBytes(audit.ringStructDownloadBytes)} · VRAM ${formatBytes(audit.ringStructVramBytes)}`;
        elBytes.className = audit.ringStructDownloadBytes === 0 ? 'mini-badge info' : 'mini-badge ok';
      }

      const elProtoSha = byId('badgeProtoSha');
      if (elProtoSha) {
        const ok = audit.protoHashAudit && audit.protoHashAudit.effectiveMatch;
        elProtoSha.textContent = ok ? 'Proto SHA-256 OK' : 'Proto SHA MISMATCH';
        elProtoSha.className = ok ? 'mini-badge ok' : 'mini-badge fail';
      }

      const elTexSha = byId('badgeTexSha');
      if (elTexSha) {
        const ta = audit.texHashAudit || {};
        if (ta.match) {
          elTexSha.textContent = 'Tex SHA-256 OK';
          elTexSha.className = 'mini-badge ok';
        } else if (ta.status === 'fallback_missing') {
          elTexSha.textContent = 'Tex 404 Fallback';
          elTexSha.className = 'mini-badge fail';
        } else if (ta.status === 'fallback_tex_hash_mismatch') {
          elTexSha.textContent = 'Tex SHA MISMATCH';
          elTexSha.className = 'mini-badge fail';
        } else {
          elTexSha.textContent = 'Tex Lazy (0 B)';
          elTexSha.className = 'mini-badge info';
        }
      }

      // Per-ring weight & projection table
      updatePerRingTable(audit);

      // General telemetry
      const elInst = byId('telInstances');
      if (elInst) {
        elInst.textContent = `${tel.visibleInstances}/${tel.totalInstances} vis (sub ${tel.submittedMainInstances}, ${tel.visibleSegmentCount} segs)`;
      }

      const elDraws = byId('telDrawsTris');
      if (elDraws) {
        elDraws.textContent = `M:${tel.mainDraws} G:${tel.globalShadowDraws} L:${tel.localShadowDraws} | ${tel.triangles.toLocaleString()} tris`;
      }

      const elShadTex = byId('telShadowTexel');
      if (elShadTex) {
        const gCm = tel.globalShadowTexelCm.toFixed(1);
        const lCm = tel.localShadowTexelCm.toFixed(2);
        const wPct = Math.round(tel.localShadowWeight * 100);
        if (tel.localShadowActive) {
          elShadTex.textContent = `G ${gCm} cm → L ${lCm} cm (w=${wPct}%)`;
          elShadTex.className = 'val val-ok';
        } else {
          elShadTex.textContent = `G ${gCm} cm (L ${wPct}%)`;
          elShadTex.className = 'val';
        }
      }

      const elClimberY = byId('telClimberY');
      if (elClimberY) {
        elClimberY.textContent = `${tel.y >= 0 ? '+' : ''}${tel.y.toFixed(2)} m · ${tel.v.toFixed(2)} m/s`;
      }

      const elProtos = byId('telProtos');
      if (elProtos) {
        const gpuMb = (gh.totalGpuBytes / (1024 * 1024)).toFixed(2);
        elProtos.textContent = `${gh.livePrototypes} protos | ${gh.totalHandles} handles (${gpuMb} MB)`;
      }

      const elPick = byId('telPick');
      if (elPick) {
        if (lastPickInfo && lastPickInfo.hit) {
          elPick.textContent = `${lastPickInfo.instanceId} (${lastPickInfo.distanceM.toFixed(1)}m)`;
        } else if (lastPickInfo && !lastPickInfo.hit) {
          elPick.textContent = 'Space / Miss';
        } else {
          elPick.textContent = 'Click 3D viewport to pick';
        }
      }

      const btnPlayPause = byId('btnPlayPause');
      if (btnPlayPause) {
        if (tel.playing) {
          btnPlayPause.textContent = 'Pause';
          btnPlayPause.classList.add('active');
        } else if (tel.t >= 9.999) {
          btnPlayPause.textContent = 'Arrived (Reset)';
          btnPlayPause.classList.remove('active');
        } else {
          btnPlayPause.textContent = 'Play Single Trip';
          btnPlayPause.classList.remove('active');
        }
      }
    }

    const unsubscribeFrame = renderer.onFrame((tel) => {
      updateTelemetryHud(tel);
    });

    syncControlsFromState();
    updateTelemetryHud(renderer.lastFrameTelemetry);

    // -----------------------------------------------------------------------
    // Interactive DOM Bindings (tracked cleanly for zero-leak disposeAndVerify)
    // -----------------------------------------------------------------------

    const listeners = [];
    function bind(el, evt, fn, opts) {
      if (!el) return;
      el.addEventListener(evt, fn, opts);
      listeners.push({ el, evt, fn, opts });
    }

    // Sidebar collapse/expand
    const hudEl = byId('hud');
    const btnToggleHud = byId('btnToggleHud');
    bind(btnToggleHud, 'click', () => {
      if (!hudEl) return;
      const collapsed = hudEl.classList.toggle('collapsed');
      btnToggleHud.textContent = collapsed ? 'Show HUD' : 'Hide HUD';
      btnToggleHud.setAttribute('aria-expanded', String(!collapsed));
    });

    // Group 1: Render Mode (Mode C vs Mode B)
    document.querySelectorAll('[data-render-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const rm = btn.getAttribute('data-render-mode');
        await renderer.setState({ renderMode: rm });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Group 1: Frustum Culling
    const chkFrustumCulling = byId('chkFrustumCulling');
    bind(chkFrustumCulling, 'change', async () => {
      await renderer.setState({ frustumCulling: chkFrustumCulling.checked });
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Group 1: Segment Count (2 / 3 / 10)
    document.querySelectorAll('[data-segments]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const nSeg = parseInt(btn.getAttribute('data-segments') || '10', 10);
        const patch = { numSegments: nSeg };
        if (nSeg < 3 && (renderer.state.targetStopY > 40.0 || renderer.state.startY > 20.0)) {
          patch.startY = -28.0;
          patch.targetStopY = 28.0;
          patch.t = 0.0;
        }
        await renderer.setState(patch);
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Group 1: Shading (F3 / F1 / Clay)
    document.querySelectorAll('[data-shading]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const mode = btn.getAttribute('data-shading');
        await renderer.setState({ shadingMode: mode });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Group 2: Ring Structure Mode (RingOff / RingOn / RingAuto)
    document.querySelectorAll('[data-ring-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const rm = btn.getAttribute('data-ring-mode');
        if (rm === 'RingAuto' || rm === 'RingOn') lastActiveRingMode = rm;
        await renderer.setState({ ringStructMode: rm });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Group 2: Ring Structure Strength (1.0x / 0.55x)
    document.querySelectorAll('[data-ring-strength]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const sv = parseFloat(btn.getAttribute('data-ring-strength') || '1.0');
        await renderer.setState({ ringStructStrength: sv });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Group 2: Instant A/B toggle (button + Space shortcut)
    async function toggleRingAB() {
      if (renderer.disposed) return;
      const cur = renderer.state.ringStructMode;
      const next = (cur === 'RingOff') ? lastActiveRingMode : 'RingOff';
      await renderer.setState({ ringStructMode: next });
      syncControlsFromState();
      updateTelemetryHud();
    }

    bind(byId('btnRingABToggle'), 'click', () => {
      toggleRingAB();
    });

    bind(global, 'keydown', (e) => {
      if (isHeadless || renderer.disposed) return;
      if (e.code !== 'Space' && e.key !== ' ') return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const ae = document.activeElement;
      if (ae) {
        const tag = ae.tagName;
        if (tag === 'TEXTAREA' || tag === 'SELECT') return;
        if (tag === 'INPUT' && ae.type !== 'checkbox' && ae.type !== 'range') return;
      }
      e.preventDefault();
      toggleRingAB();
    });

    // Group 3: Playback & Cameras
    bind(byId('btnPlayPause'), 'click', () => {
      if (renderer.state.playing) {
        renderer.pause();
      } else {
        renderer.play();
      }
      syncControlsFromState();
      updateTelemetryHud();
    });

    bind(byId('btnResetTrip'), 'click', () => {
      renderer.resetTrip({ autoplay: false });
      syncControlsFromState();
      updateTelemetryHud();
    });

    const rngTime = byId('rngTime');
    bind(rngTime, 'input', () => {
      const val = parseFloat(rngTime.value);
      if (isFinite(val)) {
        if (renderer.state.playing) renderer.pause();
        renderer.scrubTo(val);
        syncControlsFromState();
        updateTelemetryHud();
      }
    });

    document.querySelectorAll('[data-cam]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const cam = btn.getAttribute('data-cam');
        await renderer.setState({ camera: cam });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    document.querySelectorAll('[data-jump-t]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const jt = parseFloat(btn.getAttribute('data-jump-t') || '0');
        if (!isFinite(jt)) return;
        if (renderer.state.playing) renderer.pause();
        await renderer.setState({ camera: 'cam_scale_tracking_10s', t: jt });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    bind(byId('btnResetOrbit'), 'click', () => {
      renderer.resetCameraOrbit();
      renderer.renderFrame(renderer.state.t);
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Group 4: Sun Relight, Swap, Diagnostics
    document.querySelectorAll('[data-sun]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const sun = btn.getAttribute('data-sun');
        await renderer.setState({ sunPreset: sun });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    const selDiagMode = byId('selDiagMode');
    bind(selDiagMode, 'change', async () => {
      const mode = parseInt(selDiagMode.value, 10);
      await renderer.setState({ diagMode: isFinite(mode) ? mode : 0 });
      syncControlsFromState();
      updateTelemetryHud();
    });

    bind(byId('btnBaseline'), 'click', async () => {
      lastPickInfo = null;
      lastActiveRingMode = 'RingAuto';
      await renderer.resetBaseline();
      syncControlsFromState();
      updateTelemetryHud();
    });

    const chkSeg5Ochre = byId('chkSeg5Ochre');
    bind(chkSeg5Ochre, 'change', async () => {
      const nextOverrides = { ...renderer.state.claddingOverrides };
      if (chkSeg5Ochre.checked) {
        nextOverrides.seg_5 = 'cladding_ochre_service_v1';
      } else {
        delete nextOverrides.seg_5;
      }
      await renderer.setState({ claddingOverrides: nextOverrides });
      syncControlsFromState();
      updateTelemetryHud();
    });

    const chkCeD1 = byId('chkCeD1');
    bind(chkCeD1, 'change', async () => {
      await renderer.setState({ ceRingGlobalCoupling: chkCeD1.checked });
      syncControlsFromState();
      updateTelemetryHud();
    });

    const chkSimProtoMismatch = byId('chkSimProtoMismatch');
    bind(chkSimProtoMismatch, 'change', async () => {
      await renderer.setState({ simulateProtoHashMismatch: chkSimProtoMismatch.checked });
      syncControlsFromState();
      updateTelemetryHud();
    });

    const chkSimMissingTex = byId('chkSimMissingTex');
    bind(chkSimMissingTex, 'change', async () => {
      await renderer.setState({ simulateMissingRingTex: chkSimMissingTex.checked });
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Canvas mouse orbit, wheel zoom, double-click reset, and click 3D ray-AABB picking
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
      if (!dragging || renderer.disposed) return;
      const dx = e.clientX - lastX;
      const dy = e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      dragMovedPx += Math.hypot(dx, dy);
      if (dragMovedPx >= 3) {
        renderer.orbitBy(dx, dy);
        syncControlsFromState();
      }
    });

    const endDrag = (e) => {
      if (!dragging) return;
      dragging = false;
      try { canvas.releasePointerCapture(e.pointerId); } catch (_) {}
      if (dragMovedPx < 4 && !renderer.disposed) {
        const rect = canvas.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          const sx = ((e.clientX - rect.left) / rect.width) * canvas.width;
          const sy = ((e.clientY - rect.top) / rect.height) * canvas.height;
          lastPickInfo = renderer.pickAtScreen(sx, sy);
          if (renderer.state.diagMode === 6) {
            renderer.setState({
              highlightPartId: lastPickInfo.hit ? lastPickInfo.instanceId : null,
            });
          }
          updateTelemetryHud();
        }
      }
    };

    bind(canvas, 'pointerup', endDrag);
    bind(canvas, 'pointercancel', () => { dragging = false; });

    bind(canvas, 'wheel', (e) => {
      if (renderer.disposed) return;
      e.preventDefault();
      renderer.zoomBy(e.deltaY);
      syncControlsFromState();
    }, { passive: false });

    bind(canvas, 'dblclick', () => {
      if (renderer.disposed) return;
      renderer.resetCameraOrbit();
      renderer.renderFrame(renderer.state.t);
      syncControlsFromState();
    });

    bind(global, 'resize', () => {
      if (fixedResolution || isHeadless || renderer.disposed) return;
      const sz = computeCanvasSize();
      renderer.resize(sz.w, sz.h);
      renderer.renderFrame(renderer.state.t);
    });

    // -----------------------------------------------------------------------
    // Automated Headless QA API: window.__ELEVATOR_H4D__
    // -----------------------------------------------------------------------

    function cleanupListeners() {
      unsubscribeFrame();
      for (let i = 0; i < listeners.length; i++) {
        const l = listeners[i];
        l.el.removeEventListener(l.evt, l.fn, l.opts);
      }
      listeners.length = 0;
    }

    Object.assign(api, {
      ready: true,
      readyPromise,
      renderer,

      async setState(patch) {
        const tel = await renderer.setState(patch);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      async resetBaseline() {
        lastPickInfo = null;
        lastActiveRingMode = 'RingAuto';
        const tel = await renderer.resetBaseline();
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      renderFrame(tOverride) {
        const tel = renderer.renderFrame(tOverride);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      getState() {
        return renderer.getState();
      },

      async waitForRingStructReady(timeoutMs) {
        const audit = await renderer.waitForRingStructReady(timeoutMs);
        syncControlsFromState();
        updateTelemetryHud();
        return audit;
      },

      getRingStructAudit() {
        return renderer.getRingStructAudit();
      },

      getAssemblyMetrics() {
        return renderer.getAssemblyMetrics();
      },

      getGpuHandleStats() {
        return renderer.getGpuHandleStats();
      },

      benchmarkSync(opts) {
        return renderer.benchmarkSync(opts);
      },

      pickAtScreen(sx, sy, opts) {
        return renderer.pickAtScreen(sx, sy, opts);
      },

      projectWorldPoint(worldPt) {
        return renderer.projectWorldPoint(worldPt);
      },

      resize(w, h) {
        renderer.resize(w, h);
        return renderer.renderFrame(renderer.state.t);
      },

      getDataUrl() {
        return canvas.toDataURL('image/png');
      },

      resetTrip(opts) {
        const tel = renderer.resetTrip(opts);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      play() {
        const tel = renderer.play();
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      pause() {
        const tel = renderer.pause();
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      scrubTo(tSec) {
        const tel = renderer.scrubTo(tSec);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      disposeAndVerify() {
        cleanupListeners();
        const before = renderer.getGpuHandleStats();
        const disposeRes = renderer.dispose();
        const after = renderer.getGpuHandleStats();
        api.ready = false;
        return {
          before,
          after,
          remainingHandles: disposeRes.remainingHandles,
          totalRemainingHandles: disposeRes.totalRemainingHandles,
          activeRafCount: disposeRes.activeRafCount,
          zeroLeak: disposeRes.totalRemainingHandles === 0 && disposeRes.activeRafCount === 0,
        };
      },
    });

    resolveReady(api);
  }

  boot().catch((err) => {
    console.error('ElevatorH4dApp boot failed:', err);
    const bootStatus = byId('bootStatus');
    if (bootStatus) {
      bootStatus.textContent = `BOOT ERROR: ${err.message}`;
      bootStatus.classList.add('error');
    }
    global.__h4dElevatorBootError = err.message;
    rejectReady(err);
  });
})(window);
