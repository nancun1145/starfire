/**
 * Starfire Experiment H4b (T8) — Orbital Space Elevator 10-Segment Scale,
 * Instancing & Dual-Cascade Shadow Interactive Workbench & Headless QA Harness.
 *
 * Boots ElevatorH4bRenderer on #glCanvas, binds all interactive controls, updates live
 * engineering telemetry HUD, parses URL query parameters
 * (?headless=1&w=1280&h=720&segments=10&mode=B_instanced&camera=cam_scale_tracking_10s&shading=f3&t=0),
 * and exposes window.__h4bElevator for automated Playwright verification.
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

  async function boot() {
    const qs = new URLSearchParams(global.location.search);
    const isHeadless = qs.get('headless') === '1' || qs.get('headless') === 'true';
    if (isHeadless) {
      document.body.classList.add('headless');
    }

    const canvas = byId('glCanvas');
    if (!canvas) {
      throw new Error('ElevatorH4bApp: Missing #glCanvas element');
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

    const renderer = new global.ElevatorH4bRenderer(canvas, {
      specUrl: '../elevator_h4b_spec.json',
      shaderBaseUrl: './shaders',
      assetBaseUrl: '..',
    });

    const bootStatus = byId('bootStatus');
    if (bootStatus) bootStatus.textContent = 'Initializing WebGL2 & 7 baseline prototypes...';

    await renderer.init();

    // Parse URL query parameter overrides cleanly via setState
    const initialPatch = {};

    const qSeg = qs.get('segments') || qs.get('seg') || qs.get('numSegments');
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

    const qCull = qs.get('frustumCulling') || qs.get('culling') || qs.get('cull');
    if (qCull !== null && qCull !== '') {
      initialPatch.frustumCulling = (qCull === '1' || qCull === 'true');
    }

    const qCam = qs.get('camera') || qs.get('cam');
    if (qCam) initialPatch.camera = qCam;

    const qSun = qs.get('sun');
    if (qSun) initialPatch.sunPreset = qSun;

    const qDiag = qs.get('diag');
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

    if (bootStatus) bootStatus.textContent = '';

    let lastPickInfo = null;

    // -----------------------------------------------------------------------
    // UI Sync & Live Engineering Telemetry HUD
    // -----------------------------------------------------------------------

    function syncControlsFromState() {
      const st = renderer.getState();

      // Segment count buttons (2 / 3 / 10)
      document.querySelectorAll('[data-segments]').forEach((btn) => {
        const val = parseInt(btn.getAttribute('data-segments') || '', 10);
        btn.classList.toggle('active', val === st.numSegments);
      });

      // Render mode buttons (A / B / C)
      document.querySelectorAll('[data-render-mode]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-render-mode') === st.renderMode);
      });

      // Frustum culling checkbox
      const chkFrustumCulling = byId('chkFrustumCulling');
      if (chkFrustumCulling) chkFrustumCulling.checked = Boolean(st.frustumCulling);

      // Timeline & Play button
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
          btnPlayPause.textContent = 'Arrived (Use Reset)';
          btnPlayPause.classList.remove('active');
        } else {
          btnPlayPause.textContent = 'Play Single Trip';
          btnPlayPause.classList.remove('active');
        }
      }

      // Camera preset buttons (7 cameras)
      document.querySelectorAll('[data-cam]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-cam') === st.camera);
      });

      const btnResetOrbit = byId('btnResetOrbit');
      if (btnResetOrbit) {
        btnResetOrbit.disabled = !st.orbitActive;
        btnResetOrbit.classList.toggle('active', Boolean(st.orbitActive));
      }

      // Shading mode buttons
      document.querySelectorAll('[data-shading]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-shading') === st.shadingMode);
      });

      // Sun preset buttons
      document.querySelectorAll('[data-sun]').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-sun') === st.sunPreset);
      });

      // Diagnostic dropdown
      const selDiagMode = byId('selDiagMode');
      if (selDiagMode) selDiagMode.value = String(st.diagMode | 0);

      // Mid seg_5 ochre swap & counterexamples
      const chkSeg5Ochre = byId('chkSeg5Ochre');
      if (chkSeg5Ochre) {
        chkSeg5Ochre.checked = Boolean(
          st.claddingOverrides && st.claddingOverrides.seg_5 === 'cladding_ochre_service_v1'
        );
      }

      const chkCeB1 = byId('chkCeB1');
      if (chkCeB1) chkCeB1.checked = Boolean(st.ceInstancingBleed);

      const chkCeG1 = byId('chkCeG1');
      if (chkCeG1) chkCeG1.checked = Boolean(st.ceMisalignedRail);

      const chkCe1 = byId('chkCe1');
      if (chkCe1) chkCe1.checked = Boolean(st.ceShrunkRingBore);
    }

    function updateTelemetryHud(telemetry) {
      if (isHeadless) return;
      const tel = telemetry || renderer.lastFrameTelemetry;
      if (!tel) return;

      const metrics = renderer.getAssemblyMetrics();
      const st = metrics.state;

      // Phase badge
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

      // Kinematics
      const elClimberY = byId('telClimberY');
      if (elClimberY) elClimberY.textContent = `${tel.y >= 0 ? '+' : ''}${tel.y.toFixed(2)} m`;

      const elClimberV = byId('telClimberV');
      if (elClimberV) elClimberV.textContent = `${tel.v.toFixed(2)} m/s`;

      const elWheel = byId('telWheelRad');
      if (elWheel) elWheel.textContent = `R ${tel.wheelRadRight.toFixed(2)} / L ${tel.wheelRadLeft.toFixed(2)} rad`;

      const elBrake = byId('telBrake');
      if (elBrake) {
        const pct = Math.round(tel.brakeClamp * 100);
        const gapMm = (tel.brakeGapM * 1000).toFixed(0);
        elBrake.textContent = `${pct}% (${gapMm} mm gap)`;
      }

      // Visible / Submitted Instances
      const elInst = byId('telInstances');
      if (elInst) {
        elInst.textContent =
          `${tel.visibleInstances}/${tel.totalInstances} vis (sub ${tel.submittedMainInstances}, ${tel.visibleSegmentCount} segs)`;
      }

      // Main / GlobalShadow / LocalShadow Draws & Triangles
      const elDraws = byId('telDrawsTris');
      if (elDraws) {
        elDraws.textContent =
          `M:${tel.mainDraws} G:${tel.globalShadowDraws} L:${tel.localShadowDraws} | ${tel.triangles.toLocaleString()} tris`;
      }

      // Instance Buffer Bytes
      const elInstBuf = byId('telInstBuf');
      if (elInstBuf) {
        elInstBuf.textContent =
          `${formatBytes(tel.mainInstanceBufferBytes)} main / ${formatBytes(tel.instanceBufferBytes)} total`;
      }

      // Global vs Local Shadow Texel cm
      const elShadTex = byId('telShadowTexel');
      if (elShadTex) {
        const gCm = tel.globalShadowTexelCm.toFixed(1);
        const lCm = tel.localShadowTexelCm.toFixed(2);
        const wPct = Math.round(tel.localShadowWeight * 100);
        if (tel.localShadowActive) {
          elShadTex.textContent = `G ${gCm} cm -> L ${lCm} cm (w=${wPct}%)`;
          elShadTex.className = 'val val-ok';
        } else {
          elShadTex.textContent = `G ${gCm} cm (L ${lCm} cm @ ${wPct}%)`;
          elShadTex.className = 'val';
        }
      }

      // Climber Screen px
      const elClimberPx = byId('telClimberPx');
      if (elClimberPx && tel.climberScreenMetrics) {
        const cm = tel.climberScreenMetrics;
        elClimberPx.textContent =
          `${cm.widthPx.toFixed(0)}×${cm.heightPx.toFixed(0)} px (${cm.heightPct.toFixed(1)}% H, d=${tel.camDistToClimber.toFixed(0)}m)`;
      }

      // Joint Seam / Fault Status
      const elJoint = byId('telJointSeam');
      if (elJoint) {
        const joints = metrics.joints || [];
        let maxOffMm = 0;
        let maxDeg = 0;
        for (let i = 0; i < joints.length; i++) {
          const j = joints[i];
          const offMm = Math.max(j.endpointMisalignmentM || 0, j.railEndpointMaxMisalignmentM || 0) * 1000.0;
          if (offMm > maxOffMm) maxOffMm = offMm;
          if ((j.tangentDeviationDeg || 0) > maxDeg) maxDeg = j.tangentDeviationDeg;
        }
        if (tel.batchSummary && tel.batchSummary.ceInstancingBleedActive) {
          elJoint.textContent = 'FAIL: CE-B1 Instancing Bleed (all ochre)';
          elJoint.className = 'val val-fail';
        } else if (st.ceShrunkRingBore) {
          elJoint.textContent = 'FAIL: CE-1 Bore 3.60m (clash)';
          elJoint.className = 'val val-fail';
        } else if (!metrics.allJointsWithinTolerance) {
          elJoint.textContent = `FAIL: ${maxOffMm.toFixed(1)}mm / ${maxDeg.toFixed(2)}°`;
          elJoint.className = 'val val-fail';
        } else {
          elJoint.textContent = `PASS (${joints.length} joints, ${maxOffMm.toFixed(2)}mm)`;
          elJoint.className = 'val val-ok';
        }
      }

      // Prototypes & GPU Handles
      const elProtos = byId('telProtos');
      if (elProtos) {
        const gh = metrics.gpuHandles;
        const gpuMb = (gh.totalGpuBytes / (1024 * 1024)).toFixed(2);
        elProtos.textContent = `${gh.livePrototypes} protos | ${gh.totalHandles} handles (${gpuMb} MB)`;
      }

      // Last Change Diff
      const diff = metrics.lastChangeDiff || {};
      const elDelta = byId('telChangeDelta');
      if (elDelta) {
        const rebuiltCount = (diff.rebuiltNodeIds || []).length;
        const addedCount = (diff.addedNodeIds || []).length;
        const removedCount = (diff.removedNodeIds || []).length;
        const deltaStr = formatBytes(diff.downloadDeltaBytes || 0);
        const opStr = typeof diff.opTimeMs === 'number' ? `${diff.opTimeMs.toFixed(1)}ms` : '-';
        elDelta.textContent = `${deltaStr} | +${addedCount}/-${removedCount} (rebuilt ${rebuiltCount}) ${opStr}`;
      }

      // 3D Pick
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

      // Keep Play button synced if trip naturally finished at t=10.0
      const btnPlayPause = byId('btnPlayPause');
      if (btnPlayPause) {
        if (tel.playing) {
          btnPlayPause.textContent = 'Pause';
          btnPlayPause.classList.add('active');
        } else if (tel.t >= 9.999) {
          btnPlayPause.textContent = 'Arrived (Use Reset)';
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
    // Interactive DOM Bindings (tracked for zero-leak disposeAndVerify cleanup)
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

    // Segment count buttons (2 / 3 / 10 Segments)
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

    // Render mode buttons (A Legacy / B Instanced / C Instanced+LocalShadow)
    document.querySelectorAll('[data-render-mode]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const rm = btn.getAttribute('data-render-mode');
        await renderer.setState({ renderMode: rm });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Frustum culling toggle
    const chkFrustumCulling = byId('chkFrustumCulling');
    bind(chkFrustumCulling, 'change', async () => {
      await renderer.setState({ frustumCulling: chkFrustumCulling.checked });
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Playback controls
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

    // Camera preset buttons
    document.querySelectorAll('[data-cam]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const cam = btn.getAttribute('data-cam');
        await renderer.setState({ camera: cam });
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

    // Shading mode buttons
    document.querySelectorAll('[data-shading]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const mode = btn.getAttribute('data-shading');
        await renderer.setState({ shadingMode: mode });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Sun preset buttons
    document.querySelectorAll('[data-sun]').forEach((btn) => {
      bind(btn, 'click', async () => {
        const sun = btn.getAttribute('data-sun');
        await renderer.setState({ sunPreset: sun });
        syncControlsFromState();
        updateTelemetryHud();
      });
    });

    // Diagnostic mode dropdown
    const selDiagMode = byId('selDiagMode');
    bind(selDiagMode, 'change', async () => {
      const mode = parseInt(selDiagMode.value, 10);
      await renderer.setState({ diagMode: isFinite(mode) ? mode : 0 });
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Baseline reset button
    bind(byId('btnBaseline'), 'click', async () => {
      lastPickInfo = null;
      await renderer.resetBaseline();
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Mid Seg_5 Ochre Swap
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

    // Counterexample CE-B1: Instancing Bleed
    const chkCeB1 = byId('chkCeB1');
    bind(chkCeB1, 'change', async () => {
      const enable = chkCeB1.checked;
      const patch = { ceInstancingBleed: enable };
      // In interactive UI, ensure seg_5 has an ochre override so the bleed fault is immediately visible
      if (enable && !(renderer.state.claddingOverrides && renderer.state.claddingOverrides.seg_5)) {
        patch.claddingOverrides = {
          ...renderer.state.claddingOverrides,
          seg_5: 'cladding_ochre_service_v1',
        };
      }
      await renderer.setState(patch);
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Counterexample CE-G1: Upper Joint_5 Misaligned (+0.65m, 3.5 deg)
    const chkCeG1 = byId('chkCeG1');
    bind(chkCeG1, 'change', async () => {
      await renderer.setState({
        ceMisalignedRail: chkCeG1.checked,
        ceMisalignedJointIndex: 5,
      });
      syncControlsFromState();
      updateTelemetryHud();
    });

    // Counterexample CE-1: Shrunk Ring Bore (3.6m)
    const chkCe1 = byId('chkCe1');
    bind(chkCe1, 'change', async () => {
      await renderer.setState({ ceShrunkRingBore: chkCe1.checked });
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
    // Automated Headless QA API: window.__h4bElevator
    // -----------------------------------------------------------------------

    function cleanupListeners() {
      unsubscribeFrame();
      for (let i = 0; i < listeners.length; i++) {
        const l = listeners[i];
        l.el.removeEventListener(l.evt, l.fn, l.opts);
      }
      listeners.length = 0;
    }

    global.__h4bElevator = {
      ready: true,
      renderer,

      async setState(patch) {
        const tel = await renderer.setState(patch);
        syncControlsFromState();
        updateTelemetryHud(tel);
        return tel;
      },

      async resetBaseline() {
        lastPickInfo = null;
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

      getAssemblyMetrics() {
        return renderer.getAssemblyMetrics();
      },

      getGpuHandleStats() {
        return renderer.getGpuHandleStats();
      },

      pickAtScreen(sx, sy, opts) {
        return renderer.pickAtScreen(sx, sy, opts);
      },

      projectWorldPoint(worldPt) {
        return renderer.projectWorldPoint(worldPt);
      },

      benchmarkSync(opts) {
        return renderer.benchmarkSync(opts);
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
        if (global.__h4bElevator) {
          global.__h4bElevator.ready = false;
        }
        return {
          before,
          after,
          remainingHandles: disposeRes.remainingHandles,
          totalRemainingHandles: disposeRes.totalRemainingHandles,
          activeRafCount: disposeRes.activeRafCount,
          zeroLeak: disposeRes.totalRemainingHandles === 0 && disposeRes.activeRafCount === 0,
        };
      },
    };
  }

  boot().catch((err) => {
    console.error('ElevatorH4bApp boot failed:', err);
    const bootStatus = byId('bootStatus');
    if (bootStatus) {
      bootStatus.textContent = `BOOT ERROR: ${err.message}`;
      bootStatus.classList.add('error');
    }
    global.__h4bElevatorBootError = err.message;
  });
})(window);
