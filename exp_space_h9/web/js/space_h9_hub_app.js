/**
 * Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Unified Space Real-Time
 * Control Hub (`Dyson H9 Style E Aligned` <-> `Coast Elevator H5e + Fixed H6b Shot 2 + H7 Launch`).
 *
 * Exposes `window.__SPACE_H9__` for interactive control, automated QA, clip capture, and `?bench=1`.
 *
 * Single-Canvas Zero-Leak Hot-Swap Invariant:
 *   - Switching between `'dyson'` and `'coast'` increments monotonic `hubNavigationToken`,
 *     strictly calls `disposeAndVerify()` on the departing scene (`zeroLeak === true`),
 *     resets shared WebGL2 pipeline state on `#glCanvas`, and initializes the incoming scene
 *     with zero handle growth across arbitrary round-trips.
 */
(function (root) {
  'use strict';

  function byId(id) {
    return document.getElementById(id);
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function formatInt(n) {
    return Math.round(Number(n) || 0).toLocaleString('en-US');
  }

  function truncateStr(s, maxLen) {
    var str = String(s || '');
    if (str.length <= maxLen) return str;
    return str.slice(0, maxLen - 3) + '...';
  }

  function normalizeSceneId(raw) {
    var s = String(raw || '').trim().toLowerCase();
    if (s === 'coast' || s === 'elevator' || s === 'h5e' || s === 'ground') return 'coast';
    return 'dyson';
  }

  function parseQuery() {
    var params = new URLSearchParams(window.location.search || '');
    function boolParam(key, defVal) {
      if (!params.has(key)) return defVal;
      var v = String(params.get(key) || '').trim().toLowerCase();
      if (v === '0' || v === 'false' || v === 'off' || v === 'no') return false;
      return true;
    }
    function numParam(key, defVal) {
      if (!params.has(key)) return defVal;
      var n = Number(params.get(key));
      return isFinite(n) ? n : defVal;
    }
    return {
      scene: normalizeSceneId(params.get('scene') || 'dyson'),
      view: params.get('view') || 'view_a_far',
      tier: params.get('tier') || 'S3_8192',
      lod: params.get('lod') || 'auto',
      aa: boolParam('aa', true),
      beams: boolParam('beams', true),
      rings: boolParam('rings', true),
      coastPreset: params.get('coastPreset') || '',
      h6bFix: params.get('h6bFix') || 'fixed_h8b',
      t: numParam('t', 0.6),
      play: boolParam('play', false),
      bench: boolParam('bench', false),
      benchFrames: numParam('benchFrames', 0),
      syncRounds: numParam('syncRounds', 2),
      syncFrames: numParam('syncFrames', 5),
      headless: boolParam('headless', false),
      w: numParam('w', 0),
      h: numParam('h', 0),
      disableParallelCompile: boolParam('disableParallelCompile', false),
    };
  }

  /**
   * Cleanly reset shared WebGL2 pipeline bindings on `#glCanvas` between departing & incoming scenes
   * so neither scene leaks state (VAOs, textures, depth/blend flags, pixelStorei) into the other.
   */
  function resetSharedWebGL2State(canvas) {
    var gl = null;
    try {
      gl = canvas.getContext('webgl2', {
        alpha: false,
        antialias: true,
        depth: true,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
    } catch (_) {
      gl = null;
    }
    if (!gl) return;
    try {
      gl.bindVertexArray(null);
      gl.useProgram(null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindRenderbuffer(gl.RENDERBUFFER, null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
      for (var u = 0; u < 16; u++) {
        gl.activeTexture(gl.TEXTURE0 + u);
        gl.bindTexture(gl.TEXTURE_2D, null);
      }
      gl.activeTexture(gl.TEXTURE0);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.SCISSOR_TEST);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      gl.depthMask(true);
      gl.colorMask(true, true, true, true);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.viewport(0, 0, Math.max(1, canvas.width), Math.max(1, canvas.height));
      gl.clearColor(0.035, 0.075, 0.165, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      // Drain any pre-existing error code cleanly
      for (var k = 0; k < 8; k++) {
        if (gl.getError() === gl.NO_ERROR) break;
      }
    } catch (_) {}
  }

  var q = parseQuery();
  var canvas = byId('glCanvas');

  var activeScene = q.scene;
  var dysonRenderer = null;
  var coastAdapter = null;
  var selectedSector = 0;

  var hubNavigationToken = 0;
  var abortedStaleSwitches = 0;
  var sceneSwitchCount = 0;
  var lastDepartDispose = null;
  var switchInFlight = false;

  var lastBenchReport = null;
  var benchRunning = false;
  var benchPromise = null;

  var resolveReady = null;
  var rejectReady = null;
  var readyPromise = new Promise(function (res, rej) {
    resolveReady = res;
    rejectReady = rej;
  });

  if (q.headless) {
    document.body.classList.add('headless-mode');
  }

  function applyCanvasSize() {
    var w, h;
    if (q.w > 0 && q.h > 0) {
      w = Math.round(q.w);
      h = Math.round(q.h);
      canvas.style.width = w + 'px';
      canvas.style.height = h + 'px';
    } else if (q.headless) {
      w = 1280;
      h = 720;
      canvas.style.width = w + 'px';
      canvas.style.height = h + 'px';
    } else {
      var dpr = Math.min(2.0, window.devicePixelRatio || 1.0);
      w = Math.max(320, Math.round(window.innerWidth * dpr));
      h = Math.max(240, Math.round(window.innerHeight * dpr));
      canvas.style.width = '100%';
      canvas.style.height = '100%';
    }
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    if (activeScene === 'dyson' && dysonRenderer && dysonRenderer.initialized && !dysonRenderer.disposed) {
      dysonRenderer.renderNow();
    } else if (activeScene === 'coast' && coastAdapter && coastAdapter.initialized && !coastAdapter.disposed) {
      coastAdapter.resize(w, h);
    }
  }

  function setBtnActive(id, isActive) {
    var el = byId(id);
    if (el) el.classList.toggle('active', Boolean(isActive));
  }

  function populateSectorDropdown() {
    var sel = byId('selSector');
    if (!sel) return;
    sel.innerHTML = '';
    var defs = (root.DysonH9Math && root.DysonH9Math.SECTOR_DEFS) || null;
    for (var i = 0; i < 12; i++) {
      var opt = document.createElement('option');
      opt.value = String(i);
      opt.textContent = (defs && defs[i] && defs[i].name)
        ? defs[i].name
        : ('Sector ' + String(i).padStart(2, '0') + ' (' + (i * 30) + '°-' + ((i + 1) * 30) + '°)');
      sel.appendChild(opt);
    }
    sel.value = String(selectedSector);
  }

  function syncSceneVisibility() {
    if (q.headless) return;
    setBtnActive('btnSceneDyson', activeScene === 'dyson');
    setBtnActive('btnSceneCoast', activeScene === 'coast');
    var dg = byId('dysonControlsGroup');
    var cg = byId('coastControlsGroup');
    if (dg) dg.style.display = activeScene === 'dyson' ? 'flex' : 'none';
    if (cg) cg.style.display = activeScene === 'coast' ? 'flex' : 'none';
    if (activeScene !== 'dyson') {
      var cePill = byId('ceH81FloatingPill');
      if (cePill) cePill.style.display = 'none';
    }
  }

  function updateBackendHeader(glCtx) {
    if (!glCtx || q.headless || !root.SpaceH9Bench) return;
    var info = root.SpaceH9Bench.classifyBackend(glCtx, canvas);
    var elCls = byId('valBackendClass');
    if (elCls) {
      elCls.textContent = info.backendClass === 'hardware_gpu'
        ? 'hardware_gpu (真机独显/核显)'
        : (info.backendClass === 'software_swiftshader' ? 'software_swiftshader (软件光栅)' : info.backendClass);
    }
    var elRen = byId('valRendererStr');
    if (elRen) {
      elRen.textContent = truncateStr(info.effectiveRenderer || '-', 32);
      elRen.title = info.effectiveRenderer || '';
    }
    var elTq = byId('valTimerQuery');
    if (elTq) {
      elTq.textContent = info.timerQuerySupported ? '支持 (EXT_disjoint)' : '未暴露';
    }
    var elHonesty = byId('hwHonestyBanner');
    if (elHonesty) {
      elHonesty.innerHTML = info.backendClass === 'hardware_gpu'
        ? ('真机单点已测：<strong>' + escapeHtml(truncateStr(info.effectiveRenderer, 44)) + '</strong> (' + escapeHtml(info.canvasPhysicalPx) + ')；核显 / Apple Silicon / 移动端 / 非 Chromium 均<strong>未测</strong>。')
        : ('当前为软件渲染（<strong>' + escapeHtml(truncateStr(info.effectiveRenderer || 'SwiftShader', 36)) + '</strong>，realHardwareGpuTested=false）；真机独显/核显/Apple Silicon/移动端需在对应真机打开 <code>?bench=1</code> 实测。');
    }
  }

  function syncHudFromTelemetry(tel) {
    if (!tel || q.headless) return;
    syncSceneVisibility();

    // Top hard-budget telemetry strip
    var elDraws = byId('valDrawCalls');
    if (elDraws) {
      var dMax = tel.drawCallBudgetMax || 8;
      var dOk = tel.drawCalls <= dMax;
      elDraws.textContent = 'Draws: ' + tel.drawCalls + ' / ' + dMax;
      elDraws.className = 'stat-pill ' + (dOk ? 'ok' : 'warn');
    }
    var elTex = byId('valTexUnits');
    if (elTex) {
      var tMax = tel.textureUnitBudgetMax || 16;
      var tOk = tel.maxTextureUnitsUsed <= tMax;
      elTex.textContent = 'Tex: ' + tel.maxTextureUnitsUsed + ' / ' + tMax;
      elTex.className = 'stat-pill ' + (tOk ? 'ok' : 'warn');
    }
    var elLod = byId('valActiveLod');
    if (elLod) elLod.textContent = 'LOD: ' + (tel.activeLod || '-');

    var elHandles = byId('valGpuHandles');
    if (elHandles && tel.gpuHandles) {
      elHandles.textContent = 'Handles: ' + tel.gpuHandles.totalHandles;
    }
    var elVram = byId('valVramTop');
    if (elVram && tel.gpuHandles) {
      var kib = tel.gpuHandles.estimatedVramKiB !== undefined
        ? Number(tel.gpuHandles.estimatedVramKiB)
        : (Number(tel.vramBytes || 0) / 1024.0);
      elVram.textContent = 'VRAM: ' + (kib >= 1024 ? ((kib / 1024).toFixed(2) + ' MiB') : (kib.toFixed(0) + ' KiB'));
    }

    var elDepart = byId('valDepartDispose');
    if (elDepart && lastDepartDispose) {
      elDepart.textContent = (lastDepartDispose.zeroLeak ? 'ZERO LEAK (0 残余)' : 'LEAK DETECTED') +
        ' · ' + (lastDepartDispose.sceneId || 'prev');
    }

    if (activeScene === 'dyson') {
      setBtnActive('btnViewA', tel.viewId === 'view_a_far');
      setBtnActive('btnViewB', tel.viewId === 'view_b_mid');
      setBtnActive('btnViewC', tel.viewId === 'view_c_hero');

      var btnPlay = byId('btnPlayPause');
      if (btnPlay) btnPlay.textContent = tel.playing ? '暂停轨道' : '播放轨道';

      var slT = byId('sliderTime');
      if (slT && document.activeElement !== slT) slT.value = String((Number(tel.t || 0) % 40 + 40) % 40);
      var vT = byId('valTime');
      if (vT) vT.textContent = Number(tel.t || 0).toFixed(2) + ' s';

      setBtnActive('btnTierS1', tel.scaleTier === 'S1_512');
      setBtnActive('btnTierS2', tel.scaleTier === 'S2_2048');
      setBtnActive('btnTierS3', tel.scaleTier === 'S3_8192');

      var sec = tel.sectors && tel.sectors[selectedSector];
      if (sec) {
        var pct = Math.round(sec.buildProgress * 100);
        var slB = byId('sliderSectorBuild');
        if (slB && document.activeElement !== slB) slB.value = String(pct);
        var vB = byId('valSectorBuild');
        if (vB) vB.textContent = pct + '%';
        setBtnActive('btnCoatingOchre', sec.coatingVariant === 0);
        setBtnActive('btnCoatingCeramic', sec.coatingVariant === 1);
      }

      var vSubBytes = byId('valSubDataBytes');
      if (vSubBytes) {
        var vboTotal = tel.instanceVboBytes || 393216;
        var frac = ((Number(tel.lastSubDataBytes || 0) / vboTotal) * 100).toFixed(2);
        vSubBytes.textContent = formatInt(tel.lastSubDataBytes || 0) + ' B (' + frac + '%)';
      }
      var vSubMs = byId('valSubDataMs');
      if (vSubMs) vSubMs.textContent = Number(tel.lastSubDataMs || 0).toFixed(3) + ' ms';
      var vSubUnt = byId('valSubDataUntouched');
      if (vSubUnt) vSubUnt.textContent = (tel.lastSubDataUntouchedSectorsBytes || 0) + ' B (严格局部)';
      var vReb = byId('valVboRebuilds');
      if (vReb) vReb.textContent = (tel.vboRebuildCount || 0) + ' / ' + (tel.vaoRebuildCount || 0);

      setBtnActive('btnLodAuto', tel.lodMode === 'auto');
      setBtnActive('btnLodOff', tel.lodMode === 'lod_off_full_geo');
      setBtnActive('btnLodForce2', tel.lodMode === 'force_lod2_far');

      var chkAA = byId('chkDistanceAA');
      if (chkAA) chkAA.checked = Boolean(tel.enableDistanceAA);
      var chkRings = byId('chkGuideRings');
      if (chkRings) chkRings.checked = tel.guideRingsEnabled !== undefined ? Boolean(tel.guideRingsEnabled) : true;
      var chkBeams = byId('chkPowerBeams');
      if (chkBeams) chkBeams.checked = Boolean(tel.beamsEnabled);

      var isCeH81 = (tel.lodMode === 'lod_off_full_geo' && !tel.enableDistanceAA);
      var ceBanner = byId('ceH81Banner');
      if (ceBanner) ceBanner.style.display = isCeH81 ? 'block' : 'none';
      var cePill = byId('ceH81FloatingPill');
      if (cePill) cePill.style.display = isCeH81 ? 'block' : 'none';

      var vPsc = byId('valParallelCompile');
      if (vPsc && tel.parallelCompile) {
        vPsc.textContent = tel.parallelCompile.supported
          ? ('支持 (' + tel.parallelCompile.fallbackMode + ')')
          : '未暴露 (sync_on_demand_lazy)';
      }
    } else if (activeScene === 'coast') {
      setBtnActive('btnCoastShot2Fixed', tel.activePreset === 'shot2_deckUp8m_fixed' || tel.activePreset === 'shot2_deckUp8m_legacy');
      setBtnActive('btnCoastShot2Base', tel.activePreset === 'shot2_base');
      setBtnActive('btnCoastShot1Base', tel.activePreset === 'shot1_base');
      setBtnActive('btnCoastH7Launch', tel.activePreset === 'shot2_h7_launch');

      setBtnActive('btnH6bFixFixed', tel.h6bFixMode === 'fixed_h8b');
      setBtnActive('btnH6bFixLegacy', tel.h6bFixMode === 'legacy_h6b');

      var elMode = byId('valCoastFixMode');
      if (elMode) elMode.textContent = tel.h6bFixMode === 'fixed_h8b' ? 'fixed_h8b (H8b 修复定稿)' : 'legacy_h6b (旧瑕疵件)';
      var elSt = byId('valCoastStatus');
      if (elSt) elSt.textContent = tel.coastStatus + (tel.activePlateHashVerified ? ' · SHA OK' : '');
      var elBytes = byId('valCoastPlateBytes');
      if (elBytes) elBytes.textContent = formatInt(tel.activePlateBytes || 0) + ' B';
      var elSha = byId('valCoastPlateSha');
      if (elSha) {
        var sha = tel.activePlateActualSha256 || tel.activePlateExpectedSha256 || '-';
        elSha.textContent = sha.length > 16 ? (sha.slice(0, 12) + '...' + sha.slice(-6)) : sha;
        elSha.title = sha;
      }

      var h7 = tel.h7Launch || {};
      var btnH7Play = byId('btnH7PlayPause');
      if (btnH7Play) btnH7Play.textContent = h7.playing ? '暂停发射' : '播放发射 (24fps)';
      var fCur = Number(h7.currentFrame || 0);
      var slH7 = byId('sliderH7Frame');
      if (slH7 && document.activeElement !== slH7) slH7.value = String(fCur);
      var vH7F = byId('valH7Frame');
      if (vH7F) vH7F.textContent = 'f' + String(fCur).padStart(3, '0') + ' / 95';
      var vH7K = byId('valH7Kinematics');
      if (vH7K) {
        var k = h7.kinematics || {};
        vH7K.textContent = h7.dynamicLayerEnabled
          ? ('H7 ON · y=' + Number(k.y_center_m || 0).toFixed(1) + 'm · v=' + Number(k.v_m_s || 0).toFixed(1) + 'm/s · ' + (k.phase || ''))
          : 'STATIC 0 LSB · 动态层已关闭 (' + (h7.dynamicTexHandles || 0) + ' ROI tex)';
      }
    }
  }

  function renderBenchSummary(report) {
    var wrap = byId('benchSummaryWrap');
    if (!wrap || !report) return;
    var rafRows = report.frameIntervals_raf_continuous || [];
    var syncRows = report.frameIntervals_readpixels_sync_h5b_matched || [];
    var syncById = {};
    for (var i = 0; i < syncRows.length; i++) syncById[syncRows[i].scenarioId] = syncRows[i];

    var html = '<table class="bench-table"><thead><tr>' +
      '<th>场景 (8-Scene)</th><th>Draws</th><th>rAF p50</th><th>Sync p50</th></tr></thead><tbody>';

    for (var j = 0; j < rafRows.length; j++) {
      var r = rafRows[j];
      var sy = syncById[r.scenarioId] || {};
      var shortName = r.scenarioId
        .replace(/^coast_h5e_/, 'coast:')
        .replace(/^dyson_h9_/, 'dyson:');
      html += '<tr>' +
        '<td>' + escapeHtml(shortName) + '</td>' +
        '<td>' + r.drawCalls + '</td>' +
        '<td>' + Number(r.p50Ms).toFixed(1) + ' ms</td>' +
        '<td>' + Number(sy.p50Ms || 0).toFixed(1) + ' ms</td>' +
        '</tr>';
    }
    html += '</tbody></table>';

    var h9 = report.h9UnifiedBench || {};
    var pair = h9.pairedViewA8192LodComparison || {};
    var sub = (h9.singleSectorSubDataMicroBench || {}).s3_8192_sector0 || {};
    var trDisp = h9.coastToDysonTransitionDispose || {};
    html += '<div class="status-line" style="margin-top:5px;color:#ffe8ad;">' +
      'View A 8,192 LOD2 提速: <strong>' + Number(pair.syncSpeedupX || 0).toFixed(2) + 'x</strong>' +
      ' · 三角缩减 <strong>' + Number(pair.triangleReductionX || 0).toFixed(0) + 'x</strong><br/>' +
      '单扇区 subData (32,784 B): p50 <strong>' + Number(sub.p50Ms || 0).toFixed(3) + ' ms</strong> (0 重建)<br/>' +
      'Coast→Dyson 切场销毁: <strong>' + (trDisp.zeroLeak ? 'ZERO LEAK (0 残余)' : 'CHECK') + '</strong>' +
      '</div>';

    wrap.innerHTML = html;
  }

  function applyDysonPatch(renderer, p) {
    if (!renderer || renderer.disposed || !p) return null;
    if (p.tier !== undefined || p.scaleTier !== undefined) {
      renderer.setScaleTier(p.tier !== undefined ? p.tier : p.scaleTier, { skipRender: true });
    }
    if (p.view !== undefined || p.viewId !== undefined) {
      renderer.setView(p.view !== undefined ? p.view : p.viewId, { skipRender: true, resetOrbit: p.resetOrbit !== false });
    }
    if (p.lod !== undefined || p.lodMode !== undefined) {
      renderer.setLodMode(p.lod !== undefined ? p.lod : p.lodMode, { skipRender: true });
    }
    if (p.aa !== undefined || p.enableDistanceAA !== undefined) {
      renderer.setDistanceAA(p.aa !== undefined ? p.aa : p.enableDistanceAA, { skipRender: true });
    }
    if (p.beams !== undefined || p.beamsEnabled !== undefined) {
      renderer.setBeamsEnabled(p.beams !== undefined ? p.beams : p.beamsEnabled, { skipRender: true });
    }
    if ((p.guideRings !== undefined || p.guideRingsEnabled !== undefined || p.rings !== undefined) && typeof renderer.setGuideRingsEnabled === 'function') {
      var gr = p.guideRings !== undefined ? p.guideRings : (p.guideRingsEnabled !== undefined ? p.guideRingsEnabled : p.rings);
      renderer.setGuideRingsEnabled(Boolean(gr), { skipRender: true });
    }
    if (p.t !== undefined) {
      renderer.setTime(p.t, { skipRender: true });
    }
    if (p.ceStaleViewHijack !== undefined) {
      renderer.ceStaleViewHijack = Boolean(p.ceStaleViewHijack);
    }
    if (Array.isArray(p.sectors)) {
      for (var i = 0; i < p.sectors.length; i++) {
        var item = p.sectors[i];
        if (item && typeof item.id === 'number') {
          renderer.updateSectorIncremental(item.id, item, { skipRender: true });
        }
      }
    }
    if (p.playing === true) renderer.play();
    else if (p.playing === false) renderer.pause();
    return renderer.renderNow();
  }

  async function _performSceneSwitch(targetScene, opts, expectedToken) {
    var normTarget = normalizeSceneId(targetScene);
    var o = opts || {};

    // Already on target scene and healthy -> just apply options without reinit unless forced
    if (
      !o.forceReinit &&
      activeScene === normTarget &&
      ((normTarget === 'dyson' && dysonRenderer && dysonRenderer.initialized && !dysonRenderer.disposed) ||
        (normTarget === 'coast' && coastAdapter && coastAdapter.initialized && !coastAdapter.disposed))
    ) {
      if (normTarget === 'dyson') {
        var dtel = applyDysonPatch(dysonRenderer, o) || (dysonRenderer.getTelemetry ? dysonRenderer.getTelemetry() : dysonRenderer.lastTelemetry);
        syncHudFromTelemetry(dtel);
        return { switched: false, alreadyActive: true, abortedStale: false, activeScene: activeScene, telemetry: dtel };
      } else {
        if (o.h6bFixMode !== undefined) {
          await coastAdapter.setH6bShot2FixMode(o.h6bFixMode, { forceNavigate: false });
        }
        if (o.coastPreset !== undefined) {
          await coastAdapter.setCoastPreset(o.coastPreset, o);
        }
        var ctel = coastAdapter.renderNow();
        syncHudFromTelemetry(ctel);
        return { switched: false, alreadyActive: true, abortedStale: false, activeScene: activeScene, telemetry: ctel };
      }
    }

    switchInFlight = true;
    try {
      // 1. Strictly dispose departing scene and audit zero-leak!
      var departDispose = null;
      if (dysonRenderer) {
        departDispose = Object.assign({ sceneId: 'dyson' }, dysonRenderer.disposeAndVerify());
        dysonRenderer = null;
      } else if (coastAdapter) {
        departDispose = Object.assign({ sceneId: 'coast' }, coastAdapter.disposeAndVerify());
        coastAdapter = null;
      }
      if (departDispose) {
        lastDepartDispose = departDispose;
      }

      // 2. Clean shared WebGL2 state on #glCanvas
      resetSharedWebGL2State(canvas);

      // 3. Boot incoming scene on the SAME #glCanvas
      if (normTarget === 'dyson') {
        if (typeof root.DysonH9Renderer !== 'function') {
          throw new Error('SpaceH9Hub: window.DysonH9Renderer is not loaded');
        }
        var nextDyson = new root.DysonH9Renderer(canvas, {
          view: o.view || q.view || 'view_a_far',
          tier: o.tier || q.tier || 'S3_8192',
          lod: o.lod || q.lod || 'auto',
          aa: o.aa !== undefined ? o.aa : q.aa,
          beams: o.beams !== undefined ? o.beams : q.beams,
          guideRings: o.guideRings !== undefined ? o.guideRings : (o.rings !== undefined ? o.rings : q.rings),
          t: o.t !== undefined ? o.t : q.t,
          playing: Boolean(o.playing),
          disableParallelCompile: q.disableParallelCompile,
        });
        await nextDyson.init();

        // Stale navigation guard during async init -> dispose incoming cleanly (ZERO leak!)
        if (expectedToken !== hubNavigationToken) {
          nextDyson.disposeAndVerify();
          abortedStaleSwitches++;
          return {
            switched: false,
            abortedStale: true,
            abortedStaleSwitches: abortedStaleSwitches,
            activeScene: activeScene,
          };
        }

        dysonRenderer = nextDyson;
        activeScene = 'dyson';
        sceneSwitchCount++;

        if (typeof dysonRenderer.onFrame === 'function') {
          dysonRenderer.onFrame(function (tObj) {
            if (activeScene === 'dyson') syncHudFromTelemetry(tObj);
          });
        }
        if (typeof dysonRenderer.setGuideRingsEnabled === 'function' && (o.guideRings !== undefined || o.rings !== undefined)) {
          dysonRenderer.setGuideRingsEnabled(Boolean(o.guideRings !== undefined ? o.guideRings : o.rings), { skipRender: false });
        }
        updateBackendHeader(dysonRenderer.gl);
        var telD = dysonRenderer.getTelemetry ? dysonRenderer.getTelemetry() : dysonRenderer.lastTelemetry;
        syncHudFromTelemetry(telD);
        return {
          switched: true,
          abortedStale: false,
          activeScene: activeScene,
          departDispose: departDispose,
          telemetry: telD,
        };
      } else {
        if (typeof root.SpaceH9CoastAdapter !== 'function') {
          throw new Error('SpaceH9Hub: window.SpaceH9CoastAdapter is not loaded');
        }
        var fixMode = o.h6bFixMode || q.h6bFix || 'fixed_h8b';
        var initPreset = o.coastPreset || q.coastPreset || (fixMode === 'legacy_h6b' ? 'shot2_deckUp8m_legacy' : 'shot2_deckUp8m_fixed');
        var nextCoast = new root.SpaceH9CoastAdapter(canvas, {
          h6bFixMode: fixMode,
          initialPreset: initPreset,
          initialLaunchFrame: o.frameIdx !== undefined ? o.frameIdx : 12,
          autoplayLaunch: Boolean(o.autoplay),
          disableParallelCompile: q.disableParallelCompile,
        });
        await nextCoast.init();

        if (expectedToken !== hubNavigationToken) {
          nextCoast.disposeAndVerify();
          abortedStaleSwitches++;
          return {
            switched: false,
            abortedStale: true,
            abortedStaleSwitches: abortedStaleSwitches,
            activeScene: activeScene,
          };
        }

        coastAdapter = nextCoast;
        activeScene = 'coast';
        sceneSwitchCount++;

        coastAdapter.onFrame(function (tObj) {
          if (activeScene === 'coast') syncHudFromTelemetry(tObj);
        });
        updateBackendHeader(coastAdapter.gl);
        var telC = coastAdapter.getTelemetry();
        syncHudFromTelemetry(telC);
        return {
          switched: true,
          abortedStale: false,
          activeScene: activeScene,
          departDispose: departDispose,
          telemetry: telC,
        };
      }
    } finally {
      switchInFlight = false;
    }
  }

  async function switchScene(targetScene, opts) {
    var myToken = ++hubNavigationToken;
    return _performSceneSwitch(targetScene, opts, myToken);
  }

  async function navigateSceneWithDelay(targetScene, delayMs, opts) {
    var normTarget = normalizeSceneId(targetScene);
    var myToken = ++hubNavigationToken;
    var waitMs = Math.max(0, Number(delayMs) || 0);
    if (waitMs > 0) {
      await new Promise(function (resolve) { setTimeout(resolve, waitMs); });
    }
    if (myToken !== hubNavigationToken) {
      abortedStaleSwitches++;
      return {
        switched: false,
        abortedStale: true,
        abortedStaleSwitches: abortedStaleSwitches,
        activeScene: activeScene,
      };
    }
    return _performSceneSwitch(normTarget, opts, myToken);
  }

  async function runBenchSuiteInteractive(opts) {
    if (benchRunning && benchPromise) return benchPromise;
    benchRunning = true;

    var btnRun = byId('btnRunBench');
    var btnDl = byId('btnDownloadBench');
    var btnCopy = byId('btnCopyBench');
    var statusEl = byId('benchStatus');

    if (btnRun) btnRun.disabled = true;
    if (btnDl) btnDl.disabled = true;
    if (btnCopy) btnCopy.disabled = true;
    if (statusEl) statusEl.textContent = '正在执行 8 场景统一双口径 + 单扇区 subData 基准...';

    var runOpts = Object.assign({
      syncRounds: q.syncRounds,
      syncFrames: q.syncFrames,
      onProgress: function (p) {
        if (statusEl && p) {
          statusEl.textContent = '[' + p.step + '/' + p.totalSteps + '] ' + p.label;
        }
      },
    }, opts || {});

    if (q.benchFrames > 0 && !runOpts.rafFrames) {
      runOpts.rafFrames = q.benchFrames;
    }

    benchPromise = (async function () {
      try {
        var report = await root.SpaceH9Bench.runUnifiedSuite(api, runOpts);
        lastBenchReport = report;
        renderBenchSummary(report);
        if (statusEl) {
          statusEl.textContent = '8 场景基准完成 (' + report.backendClassification.backendClass +
            ', wall=' + (report.suiteWallMs / 1000).toFixed(1) + ' s)';
        }
        if (btnDl) btnDl.disabled = false;
        if (btnCopy) btnCopy.disabled = false;
        return report;
      } catch (err) {
        if (statusEl) statusEl.textContent = '基准失败: ' + String(err && err.message ? err.message : err);
        throw err;
      } finally {
        benchRunning = false;
        if (btnRun) btnRun.disabled = false;
      }
    })();

    api.benchPromise = benchPromise;
    return benchPromise;
  }

  function wireHudControls() {
    populateSectorDropdown();

    function onClick(id, fn) {
      var el = byId(id);
      if (el) el.addEventListener('click', fn);
    }

    // Top Scene Switcher
    onClick('btnSceneDyson', function () {
      if (switchInFlight || benchRunning) return;
      switchScene('dyson').catch(function (e) { console.error('[H9 Switch Error]', e); });
    });
    onClick('btnSceneCoast', function () {
      if (switchInFlight || benchRunning) return;
      switchScene('coast').catch(function (e) { console.error('[H9 Switch Error]', e); });
    });

    // Dyson Section 1: Views & Orbit
    onClick('btnViewA', function () { if (dysonRenderer) dysonRenderer.setView('view_a_far'); });
    onClick('btnViewB', function () { if (dysonRenderer) dysonRenderer.setView('view_b_mid'); });
    onClick('btnViewC', function () { if (dysonRenderer) dysonRenderer.setView('view_c_hero'); });
    onClick('btnPlayPause', function () {
      if (!dysonRenderer) return;
      if (dysonRenderer.playing) dysonRenderer.pause();
      else dysonRenderer.play();
      syncHudFromTelemetry(dysonRenderer.renderNow());
    });
    onClick('btnResetOrbit', function () { if (dysonRenderer) dysonRenderer.resetCameraOrbit(); });

    var slT = byId('sliderTime');
    if (slT) {
      slT.addEventListener('input', function () {
        if (!dysonRenderer) return;
        dysonRenderer.pause();
        dysonRenderer.setTime(Number(slT.value));
      });
    }

    // Dyson Section 2: Scale Tiers & Single-Sector Incremental gl.bufferSubData
    onClick('btnTierS1', function () { if (dysonRenderer) dysonRenderer.setScaleTier('S1_512'); });
    onClick('btnTierS2', function () { if (dysonRenderer) dysonRenderer.setScaleTier('S2_2048'); });
    onClick('btnTierS3', function () { if (dysonRenderer) dysonRenderer.setScaleTier('S3_8192'); });

    var selSec = byId('selSector');
    if (selSec) {
      selSec.addEventListener('change', function () {
        selectedSector = Math.max(0, Math.min(11, Number(selSec.value) | 0));
        if (dysonRenderer) {
          var tel = dysonRenderer.getTelemetry ? dysonRenderer.getTelemetry() : dysonRenderer.lastTelemetry;
          syncHudFromTelemetry(tel);
        }
      });
    }

    var slBuild = byId('sliderSectorBuild');
    if (slBuild) {
      slBuild.addEventListener('input', function () {
        if (!dysonRenderer) return;
        var pct = Math.max(0, Math.min(100, Number(slBuild.value) || 0));
        var vB = byId('valSectorBuild');
        if (vB) vB.textContent = Math.round(pct) + '%';
        dysonRenderer.updateSectorIncremental(selectedSector, { buildProgress: pct / 100.0 });
      });
    }

    onClick('btnCoatingOchre', function () {
      if (dysonRenderer) dysonRenderer.updateSectorIncremental(selectedSector, { coatingVariant: 0 });
    });
    onClick('btnCoatingCeramic', function () {
      if (dysonRenderer) dysonRenderer.updateSectorIncremental(selectedSector, { coatingVariant: 1 });
    });
    onClick('btnPresetWave', function () {
      if (!dysonRenderer) return;
      for (var s = 0; s < 12; s++) {
        var bp = Math.max(0.15, Math.min(1.0, 1.0 - (s % 4) * 0.22));
        var coat = (s % 3 === 1) ? 1 : 0;
        dysonRenderer.updateSectorIncremental(s, { buildProgress: bp, coatingVariant: coat }, { skipRender: s < 11 });
      }
    });
    onClick('btnPresetFull', function () {
      if (!dysonRenderer) return;
      for (var s = 0; s < 12; s++) {
        dysonRenderer.updateSectorIncremental(s, { buildProgress: 1.0, coatingVariant: 0 }, { skipRender: s < 11 });
      }
    });

    // Dyson Section 3: LOD, Guide Rings, AA & Beams
    onClick('btnLodAuto', function () { if (dysonRenderer) dysonRenderer.setLodMode('auto'); });
    onClick('btnLodOff', function () { if (dysonRenderer) dysonRenderer.setLodMode('lod_off_full_geo'); });
    onClick('btnLodForce2', function () { if (dysonRenderer) dysonRenderer.setLodMode('force_lod2_far'); });

    var chkAA = byId('chkDistanceAA');
    if (chkAA) {
      chkAA.addEventListener('change', function () {
        if (dysonRenderer) dysonRenderer.setDistanceAA(chkAA.checked);
      });
    }
    var chkRings = byId('chkGuideRings');
    if (chkRings) {
      chkRings.addEventListener('change', function () {
        if (dysonRenderer && typeof dysonRenderer.setGuideRingsEnabled === 'function') {
          dysonRenderer.setGuideRingsEnabled(chkRings.checked);
        }
      });
    }
    var chkBeams = byId('chkPowerBeams');
    if (chkBeams) {
      chkBeams.addEventListener('change', function () {
        if (dysonRenderer) dysonRenderer.setBeamsEnabled(chkBeams.checked);
      });
    }

    // Coast Controls
    onClick('btnCoastShot2Fixed', function () {
      if (coastAdapter) coastAdapter.setCoastPreset('shot2_deckUp8m_fixed').catch(console.error);
    });
    onClick('btnCoastShot2Base', function () {
      if (coastAdapter) coastAdapter.setCoastPreset('shot2_base').catch(console.error);
    });
    onClick('btnCoastShot1Base', function () {
      if (coastAdapter) coastAdapter.setCoastPreset('shot1_base').catch(console.error);
    });
    onClick('btnCoastH7Launch', function () {
      if (coastAdapter) coastAdapter.setCoastPreset('shot2_h7_launch', { frameIdx: 12 }).catch(console.error);
    });
    onClick('btnH6bFixFixed', function () {
      if (coastAdapter) coastAdapter.setH6bShot2FixMode('fixed_h8b', { forceNavigate: true }).catch(console.error);
    });
    onClick('btnH6bFixLegacy', function () {
      if (coastAdapter) coastAdapter.setH6bShot2FixMode('legacy_h6b', { forceNavigate: true }).catch(console.error);
    });
    onClick('btnH7PlayPause', function () {
      if (!coastAdapter) return;
      var tel = coastAdapter.getTelemetry();
      var playing = Boolean(tel && tel.h7Launch && tel.h7Launch.playing);
      coastAdapter.setH7LaunchPlaying(!playing).catch(console.error);
    });
    onClick('btnH7StopOff', function () {
      if (coastAdapter) coastAdapter.setH7LaunchEnabled(false).catch(console.error);
    });

    var slH7 = byId('sliderH7Frame');
    if (slH7) {
      slH7.addEventListener('input', function () {
        if (!coastAdapter) return;
        var f = Number(slH7.value) | 0;
        var vEl = byId('valH7Frame');
        if (vEl) vEl.textContent = 'f' + String(f).padStart(3, '0') + ' / 95';
        coastAdapter.setH7LaunchFrame(f).catch(console.error);
      });
    }

    // Unified Section 4: Benchmark Runner & Export
    onClick('btnRunBench', function () {
      runBenchSuiteInteractive().catch(function (err) {
        console.error('[H9 Bench Error]', err);
      });
    });

    onClick('btnDownloadBench', function () {
      if (!lastBenchReport) return;
      var ts = new Date().toISOString().replace(/[:.]/g, '-');
      var cls = (lastBenchReport.backendClassification && lastBenchReport.backendClassification.backendClass) || 'unknown';
      var fname = 'h9_space_unified_bench_' + cls + '_' + ts + '.json';
      var blob = new Blob([JSON.stringify(lastBenchReport, null, 2)], { type: 'application/json' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    });

    onClick('btnCopyBench', function () {
      if (!lastBenchReport) return;
      var txt = JSON.stringify(lastBenchReport, null, 2);
      var statusEl = byId('benchStatus');
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(function () {
          if (statusEl) statusEl.textContent = '已复制 8 场景基准 JSON 到剪贴板 (' + formatInt(txt.length) + ' chars)';
        }).catch(function () {});
      }
    });

    // Interactive Mouse Drag Orbit & Zoom (active when Dyson scene is displayed & non-headless)
    if (!q.headless) {
      var dragging = false;
      var lastX = 0;
      var lastY = 0;
      canvas.addEventListener('pointerdown', function (ev) {
        if (activeScene !== 'dyson' || !dysonRenderer) return;
        dragging = true;
        lastX = ev.clientX;
        lastY = ev.clientY;
        try { canvas.setPointerCapture(ev.pointerId); } catch (_) {}
      });
      canvas.addEventListener('pointermove', function (ev) {
        if (!dragging || activeScene !== 'dyson' || !dysonRenderer) return;
        var dx = ev.clientX - lastX;
        var dy = ev.clientY - lastY;
        lastX = ev.clientX;
        lastY = ev.clientY;
        dysonRenderer.orbitBy(-dx * 0.0055, dy * 0.0045);
      });
      var endDrag = function () { dragging = false; };
      canvas.addEventListener('pointerup', endDrag);
      canvas.addEventListener('pointercancel', endDrag);
      canvas.addEventListener('wheel', function (ev) {
        if (activeScene !== 'dyson' || !dysonRenderer) return;
        ev.preventDefault();
        dysonRenderer.zoomBy(ev.deltaY > 0 ? 0.08 : -0.08);
      }, { passive: false });
    }
  }

  // Expose full programmatic & QA API on window.__SPACE_H9__
  var api = {
    ready: false,
    readyPromise: readyPromise,
    benchPromise: null,
    canvas: canvas,
    getActiveScene: function () { return activeScene; },
    switchScene: switchScene,
    navigateSceneWithDelay: navigateSceneWithDelay,
    getLastDepartDispose: function () { return lastDepartDispose; },
    getNavigationStats: function () {
      return {
        hubNavigationToken: hubNavigationToken,
        abortedStaleSwitches: abortedStaleSwitches,
        sceneSwitchCount: sceneSwitchCount,
        activeScene: activeScene,
      };
    },
    getDysonRenderer: function () { return dysonRenderer; },
    getCoastAdapter: function () { return coastAdapter; },
    setDysonState: function (opts) {
      if (!dysonRenderer || dysonRenderer.disposed) return null;
      return applyDysonPatch(dysonRenderer, opts);
    },
    setCoastPreset: function (preset, opts) {
      if (!coastAdapter || coastAdapter.disposed) return Promise.resolve(null);
      return coastAdapter.setCoastPreset(preset, opts);
    },
    setH6bShot2FixMode: function (mode, opts) {
      if (!coastAdapter || coastAdapter.disposed) return Promise.resolve(null);
      return coastAdapter.setH6bShot2FixMode(mode, opts);
    },
    setH7LaunchEnabled: function (enabled, opts) {
      if (!coastAdapter || coastAdapter.disposed) return Promise.resolve(null);
      return coastAdapter.setH7LaunchEnabled(enabled, opts);
    },
    setH7LaunchFrame: function (idx) {
      if (!coastAdapter || coastAdapter.disposed) return Promise.resolve(null);
      return coastAdapter.setH7LaunchFrame(idx);
    },
    updateSectorIncremental: function (sectorIdx, patch, opts) {
      if (!dysonRenderer || dysonRenderer.disposed) return null;
      return dysonRenderer.updateSectorIncremental(sectorIdx, patch, opts);
    },
    renderNow: function (tOverride) {
      if (activeScene === 'dyson' && dysonRenderer && !dysonRenderer.disposed) {
        return dysonRenderer.renderNow(tOverride);
      }
      if (activeScene === 'coast' && coastAdapter && !coastAdapter.disposed) {
        return coastAdapter.renderNow();
      }
      return null;
    },
    getTelemetry: function () {
      if (activeScene === 'dyson' && dysonRenderer) {
        var dt = dysonRenderer.getTelemetry ? dysonRenderer.getTelemetry() : dysonRenderer.lastTelemetry;
        return dt ? Object.assign({ sceneId: 'dyson' }, dt) : null;
      }
      if (activeScene === 'coast' && coastAdapter) {
        return coastAdapter.getTelemetry();
      }
      return null;
    },
    getGpuHandleStats: function () {
      if (activeScene === 'dyson' && dysonRenderer) return dysonRenderer.getGpuHandleStats();
      if (activeScene === 'coast' && coastAdapter) return coastAdapter.getGpuHandleStats();
      return {
        vaos: 0, buffers: 0, textures: 0, programs: 0,
        totalHandles: 0, estimatedVramBytes: 0, estimatedVramKiB: 0, activeRafCount: 0,
      };
    },
    getSubDataHistory: function () {
      return (dysonRenderer && typeof dysonRenderer.getSubDataHistory === 'function')
        ? dysonRenderer.getSubDataHistory()
        : [];
    },
    getParallelCompileDiagnostics: function () {
      if (activeScene === 'dyson' && dysonRenderer) {
        if (typeof dysonRenderer.getParallelCompileDiagnostics === 'function') {
          return dysonRenderer.getParallelCompileDiagnostics();
        }
        return dysonRenderer.parallelCompiler ? dysonRenderer.parallelCompiler.getDiagnostics() : null;
      }
      if (activeScene === 'coast' && coastAdapter && coastAdapter.player && coastAdapter.player._parallelCompiler) {
        return coastAdapter.player._parallelCompiler.getDiagnostics();
      }
      return null;
    },
    simulateNaiveRebuildLeak: function (bytesArg) {
      return dysonRenderer ? dysonRenderer.simulateNaiveRebuildLeak(bytesArg) : null;
    },
    cleanupSimulatedLeaks: function () {
      return dysonRenderer ? dysonRenderer.cleanupSimulatedLeaks() : { cleaned: 0 };
    },
    runBenchSuite: function (opts) {
      return runBenchSuiteInteractive(opts);
    },
    getLastBenchReport: function () { return lastBenchReport; },
    resize: function (w, h) {
      var nw = Math.max(16, Math.round(Number(w) || 1280));
      var nh = Math.max(16, Math.round(Number(h) || 720));
      canvas.width = nw;
      canvas.height = nh;
      if (activeScene === 'dyson' && dysonRenderer) dysonRenderer.resize(nw, nh);
      else if (activeScene === 'coast' && coastAdapter) coastAdapter.resize(nw, nh);
    },
    getDataUrl: function (mime, quality) {
      return canvas.toDataURL(mime || 'image/png', quality);
    },
    disposeAndVerify: function () {
      var res = null;
      if (dysonRenderer) {
        res = Object.assign({ sceneId: 'dyson' }, dysonRenderer.disposeAndVerify());
        dysonRenderer = null;
      } else if (coastAdapter) {
        res = Object.assign({ sceneId: 'coast' }, coastAdapter.disposeAndVerify());
        coastAdapter = null;
      } else {
        res = {
          alreadyDisposed: true,
          sceneId: activeScene,
          totalRemainingHandles: 0,
          activeRafCount: 0,
          activeWorkerCount: 0,
          zeroLeak: true,
        };
      }
      lastDepartDispose = res;
      return res;
    },
  };

  root.__SPACE_H9__ = api;

  async function boot() {
    try {
      applyCanvasSize();
      wireHudControls();

      await switchScene(q.scene, {
        forceReinit: true,
        view: q.view,
        tier: q.tier,
        lod: q.lod,
        aa: q.aa,
        beams: q.beams,
        guideRings: q.rings,
        t: q.t,
        playing: q.play && !q.bench,
        coastPreset: q.coastPreset || undefined,
        h6bFixMode: q.h6bFix,
      });

      if (!q.headless) {
        window.addEventListener('resize', function () {
          if (q.w <= 0 || q.h <= 0) applyCanvasSize();
        });
      }

      api.ready = true;
      resolveReady(api);

      if (q.bench) {
        api.benchPromise = runBenchSuiteInteractive();
      }
    } catch (err) {
      console.error('[H9 Hub Boot Error]', err);
      var statusEl = byId('benchStatus');
      if (statusEl) statusEl.textContent = '初始化错误: ' + String(err && err.message ? err.message : err);
      rejectReady(err);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this));
