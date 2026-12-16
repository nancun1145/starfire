/**
 * Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Interactive Application & Headless QA Entry.
 *
 * Wires Style E HUD controls to `DysonH8Renderer` and `DysonH8Bench`, parses URL query flags,
 * handles interactive mouse orbit/zoom, auto-runs `?bench=1`, and exposes `window.__DYSON_H8__`.
 */
(function (root) {
  'use strict';

  function byId(id) {
    return document.getElementById(id);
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
      view: params.get('view') || 'view_a_far',
      tier: params.get('tier') || 'S3_8192',
      lod: params.get('lod') || 'auto',
      aa: boolParam('aa', true),
      beams: boolParam('beams', true),
      t: numParam('t', 0.0),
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

  var q = parseQuery();
  var canvas = byId('glCanvas');
  var renderer = null;
  var selectedSector = 0;
  var lastBenchReport = null;
  var benchRunning = false;
  var resolveReady = null;
  var rejectReady = null;
  var readyPromise = new Promise(function (res, rej) {
    resolveReady = res;
    rejectReady = rej;
  });
  var benchPromise = null;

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
    if (renderer && renderer.initialized && !renderer.disposed) {
      renderer.renderNow();
    }
  }

  function setBtnActive(id, isActive) {
    var el = byId(id);
    if (el) el.classList.toggle('active', Boolean(isActive));
  }

  function syncHudFromTelemetry(tel) {
    if (!tel || q.headless) return;

    // Top hard-budget telemetry pills
    var elDraws = byId('valDrawCalls');
    if (elDraws) {
      elDraws.textContent = 'Draws: ' + tel.drawCalls + ' / ' + tel.drawCallBudgetMax;
      elDraws.className = 'stat-pill ' + (tel.withinDrawBudget ? 'ok' : 'warn');
    }
    var elTex = byId('valTexUnits');
    if (elTex) {
      elTex.textContent = 'Tex: ' + tel.maxTextureUnitsUsed + ' / ' + tel.textureUnitBudgetMax;
      elTex.className = 'stat-pill ' + (tel.withinTextureBudget ? 'ok' : 'warn');
    }
    var elLod = byId('valActiveLod');
    if (elLod) elLod.textContent = 'LOD: ' + tel.activeLod;

    var elInst = byId('valInstances');
    if (elInst) elInst.textContent = 'Inst: ' + formatInt(tel.activeInstances);

    var elTris = byId('valTriangles');
    if (elTris) elTris.textContent = 'Tris: ' + formatInt(tel.trianglesRendered);

    var elHandles = byId('valGpuHandles');
    if (elHandles && tel.gpuHandles) {
      elHandles.textContent = 'Handles: ' + tel.gpuHandles.totalHandles;
    }

    // View & Playback controls
    setBtnActive('btnViewA', tel.viewId === 'view_a_far');
    setBtnActive('btnViewB', tel.viewId === 'view_b_mid');
    setBtnActive('btnViewC', tel.viewId === 'view_c_hero');

    var btnPlay = byId('btnPlayPause');
    if (btnPlay) btnPlay.textContent = tel.playing ? '暂停轨道' : '播放轨道';

    var sliderT = byId('sliderTime');
    if (sliderT) sliderT.value = String((tel.t % 40 + 40) % 40);
    var valT = byId('valTime');
    if (valT) valT.textContent = Number(tel.t).toFixed(2) + ' s';

    // Scale Tiers
    setBtnActive('btnTierS1', tel.scaleTier === 'S1_512');
    setBtnActive('btnTierS2', tel.scaleTier === 'S2_2048');
    setBtnActive('btnTierS3', tel.scaleTier === 'S3_8192');

    // Selected sector controls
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

    // SubData audit readout
    var vSubBytes = byId('valSubDataBytes');
    if (vSubBytes) {
      var frac = tel.instanceVboBytes > 0 ? ((tel.lastSubDataBytes / tel.instanceVboBytes) * 100).toFixed(2) : '0.00';
      vSubBytes.textContent = formatInt(tel.lastSubDataBytes) + ' B (' + frac + '%)';
    }
    var vSubMs = byId('valSubDataMs');
    if (vSubMs) vSubMs.textContent = Number(tel.lastSubDataMs || 0).toFixed(3) + ' ms';
    var vSubUnt = byId('valSubDataUntouched');
    if (vSubUnt) vSubUnt.textContent = tel.lastSubDataUntouchedSectorsBytes + ' B (严格局部)';
    var vReb = byId('valVboRebuilds');
    if (vReb) vReb.textContent = tel.vboRebuildCount + ' / ' + tel.vaoRebuildCount;

    // LOD & Anti-Shimmer (CE-H8-1)
    setBtnActive('btnLodAuto', tel.lodMode === 'auto');
    setBtnActive('btnLodOff', tel.lodMode === 'lod_off_full_geo');
    setBtnActive('btnLodForce2', tel.lodMode === 'force_lod2_far');

    var chkAA = byId('chkDistanceAA');
    if (chkAA) chkAA.checked = Boolean(tel.enableDistanceAA);
    var chkBeams = byId('chkPowerBeams');
    if (chkBeams) chkBeams.checked = Boolean(tel.beamsEnabled);

    var isCeH81 = (tel.lodMode === 'lod_off_full_geo' && !tel.enableDistanceAA);
    var ceBanner = byId('ceH81Banner');
    if (ceBanner) ceBanner.style.display = isCeH81 ? 'block' : 'none';
    var cePill = byId('ceH81FloatingPill');
    if (cePill) cePill.style.display = isCeH81 ? 'block' : 'none';

    // Parallel compile & VRAM status
    var vPsc = byId('valParallelCompile');
    if (vPsc && tel.parallelCompile) {
      vPsc.textContent = tel.parallelCompile.supported
        ? ('支持 (' + tel.parallelCompile.fallbackMode + ')')
        : '未暴露 (sync_on_demand_lazy)';
    }
    var vVram = byId('valVramKiB');
    if (vVram && tel.gpuHandles) {
      vVram.textContent = tel.gpuHandles.estimatedVramKiB.toFixed(1) + ' KiB';
    }
    var vBrush = byId('valBrushStatus');
    if (vBrush) {
      vBrush.textContent = tel.brushTextureStatus === 'ready'
        ? ('ready (' + formatInt(tel.brushTextureBytes) + ' B)')
        : tel.brushTextureStatus;
    }
  }

  function updateBackendHeader() {
    if (!renderer || q.headless) return;
    var info = root.DysonH8Bench.classifyBackend(renderer.gl, canvas);
    var elCls = byId('valBackendClass');
    if (elCls) {
      elCls.textContent = info.backendClass === 'hardware_gpu'
        ? 'hardware_gpu (真机独显/核显)'
        : (info.backendClass === 'software_swiftshader' ? 'software_swiftshader (软件光栅)' : info.backendClass);
    }
    var elRen = byId('valRendererStr');
    if (elRen) {
      elRen.textContent = truncateStr(info.effectiveRenderer || '-', 34);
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
        : ('当前为软件渲染（<strong>' + escapeHtml(truncateStr(info.effectiveRenderer || 'SwiftShader', 38)) + '</strong>，realHardwareGpuTested=false）；真机独显/核显/Apple Silicon/移动端均需在对应真机打开 <code>?bench=1</code> 实测。');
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
      '<th>场景</th><th>LOD</th><th>Draws</th><th>rAF p50</th><th>Sync p50</th></tr></thead><tbody>';

    for (var j = 0; j < rafRows.length; j++) {
      var r = rafRows[j];
      var sy = syncById[r.scenarioId] || {};
      var shortName = r.scenarioId.replace(/^dyson_/, '');
      var shortLod = String(r.activeLod || '').replace('_HERO_INSTANCED', '').replace('_MID_INSTANCED', '').replace('_FAR_BAND', '');
      html += '<tr>' +
        '<td>' + escapeHtml(shortName) + '</td>' +
        '<td>' + escapeHtml(shortLod) + '</td>' +
        '<td>' + r.drawCalls + '</td>' +
        '<td>' + Number(r.p50Ms).toFixed(1) + ' ms</td>' +
        '<td>' + Number(sy.p50Ms || 0).toFixed(1) + ' ms</td>' +
        '</tr>';
    }
    html += '</tbody></table>';

    var h8 = report.h8DysonBench || {};
    var pair = h8.pairedViewA8192LodComparison || {};
    var sub = (h8.singleSectorSubDataMicroBench || {}).s3_8192_sector0 || {};
    html += '<div class="status-line" style="margin-top:5px;color:#f2c86b;">' +
      'View A 8,192 LOD2 提速: <strong>' + Number(pair.syncSpeedupX || 0).toFixed(2) + 'x</strong>' +
      ' · 三角缩减 <strong>' + Number(pair.triangleReductionX || 0).toFixed(0) + 'x</strong>' +
      '<br/>单扇区 subData (32,784 B): p50 <strong>' + Number(sub.p50Ms || 0).toFixed(3) + ' ms</strong> (0 重建)' +
      '</div>';

    wrap.innerHTML = html;
  }

  async function runBenchSuiteInteractive(opts) {
    if (!renderer || renderer.disposed) {
      throw new Error('Renderer unavailable for benchmark.');
    }
    if (benchRunning && benchPromise) return benchPromise;
    benchRunning = true;

    var btnRun = byId('btnRunBench');
    var btnDl = byId('btnDownloadBench');
    var btnCopy = byId('btnCopyBench');
    var statusEl = byId('benchStatus');

    if (btnRun) btnRun.disabled = true;
    if (btnDl) btnDl.disabled = true;
    if (btnCopy) btnCopy.disabled = true;
    if (statusEl) statusEl.textContent = '正在执行 6 场景双口径 + 单扇区 subData 基准...';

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
        var report = await root.DysonH8Bench.runSuite(renderer, runOpts);
        lastBenchReport = report;
        renderBenchSummary(report);
        if (statusEl) {
          statusEl.textContent = '基准完成 (' + report.backendClassification.backendClass +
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

    return benchPromise;
  }

  function wireHudControls() {
    // Populate 12-sector dropdown
    var sel = byId('selSector');
    if (sel && root.DysonH8Math) {
      sel.innerHTML = '';
      var defs = root.DysonH8Math.SECTOR_DEFS;
      for (var i = 0; i < defs.length; i++) {
        var opt = document.createElement('option');
        opt.value = String(defs[i].id);
        opt.textContent = defs[i].name;
        sel.appendChild(opt);
      }
      sel.value = '0';
      sel.addEventListener('change', function () {
        selectedSector = Math.max(0, Math.min(11, Number(sel.value) | 0));
        if (renderer && renderer.lastTelemetry) syncHudFromTelemetry(renderer.lastTelemetry);
      });
    }

    function onClick(id, fn) {
      var el = byId(id);
      if (el) el.addEventListener('click', fn);
    }

    // Section 1: Views & Orbit
    onClick('btnViewA', function () { renderer.setView('view_a_far'); });
    onClick('btnViewB', function () { renderer.setView('view_b_mid'); });
    onClick('btnViewC', function () { renderer.setView('view_c_hero'); });
    onClick('btnPlayPause', function () {
      if (renderer.playing) renderer.pause();
      else renderer.play();
      syncHudFromTelemetry(renderer.renderNow());
    });
    onClick('btnResetOrbit', function () { renderer.resetCameraOrbit(); });

    var sliderT = byId('sliderTime');
    if (sliderT) {
      sliderT.addEventListener('input', function () {
        renderer.pause();
        renderer.setTime(Number(sliderT.value));
      });
    }

    // Section 2: Scale Tiers & Single-Sector Incremental Updates
    onClick('btnTierS1', function () { renderer.setScaleTier('S1_512'); });
    onClick('btnTierS2', function () { renderer.setScaleTier('S2_2048'); });
    onClick('btnTierS3', function () { renderer.setScaleTier('S3_8192'); });

    var slBuild = byId('sliderSectorBuild');
    if (slBuild) {
      slBuild.addEventListener('input', function () {
        var pct = Math.max(0, Math.min(100, Number(slBuild.value) || 0));
        var vEl = byId('valSectorBuild');
        if (vEl) vEl.textContent = Math.round(pct) + '%';
        renderer.updateSectorIncremental(selectedSector, { buildProgress: pct / 100.0 });
      });
    }

    onClick('btnCoatingOchre', function () {
      renderer.updateSectorIncremental(selectedSector, { coatingVariant: 0 });
    });
    onClick('btnCoatingCeramic', function () {
      renderer.updateSectorIncremental(selectedSector, { coatingVariant: 1 });
    });

    onClick('btnPresetWave', function () {
      // Showcase staggered multi-sector construction & alternating industrial coatings via gl.bufferSubData
      for (var s = 0; s < 12; s++) {
        var bp = Math.max(0.12, Math.min(1.0, 1.0 - (s % 4) * 0.24));
        var coat = (s % 3 === 1) ? 1 : 0;
        renderer.updateSectorIncremental(s, { buildProgress: bp, coatingVariant: coat }, { skipRender: s < 11 });
      }
    });
    onClick('btnPresetFull', function () {
      for (var s = 0; s < 12; s++) {
        renderer.updateSectorIncremental(s, { buildProgress: 1.0, coatingVariant: 0 }, { skipRender: s < 11 });
      }
    });

    // Section 3: LOD & Anti-Shimmer
    onClick('btnLodAuto', function () { renderer.setLodMode('auto'); });
    onClick('btnLodOff', function () { renderer.setLodMode('lod_off_full_geo'); });
    onClick('btnLodForce2', function () { renderer.setLodMode('force_lod2_far'); });

    var chkAA = byId('chkDistanceAA');
    if (chkAA) {
      chkAA.addEventListener('change', function () {
        renderer.setDistanceAA(chkAA.checked);
      });
    }
    var chkBeams = byId('chkPowerBeams');
    if (chkBeams) {
      chkBeams.addEventListener('change', function () {
        renderer.setBeamsEnabled(chkBeams.checked);
      });
    }

    // Section 4: Benchmark Runner & Export
    onClick('btnRunBench', function () {
      runBenchSuiteInteractive().catch(function (err) {
        console.error('[H8 Bench Error]', err);
      });
    });

    onClick('btnDownloadBench', function () {
      if (!lastBenchReport) return;
      var ts = new Date().toISOString().replace(/[:.]/g, '-');
      var cls = (lastBenchReport.backendClassification && lastBenchReport.backendClassification.backendClass) || 'unknown';
      var fname = 'h8_dyson_bench_' + cls + '_' + ts + '.json';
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
          if (statusEl) statusEl.textContent = '已复制基准 JSON 到剪贴板 (' + formatInt(txt.length) + ' chars)';
        }).catch(function () {});
      }
    });

    // Interactive Mouse Drag Orbit + Scroll Zoom on #glCanvas (non-headless)
    if (!q.headless) {
      var dragging = false;
      var lastX = 0;
      var lastY = 0;
      canvas.addEventListener('pointerdown', function (ev) {
        dragging = true;
        lastX = ev.clientX;
        lastY = ev.clientY;
        try { canvas.setPointerCapture(ev.pointerId); } catch (_) {}
      });
      canvas.addEventListener('pointermove', function (ev) {
        if (!dragging || !renderer) return;
        var dx = ev.clientX - lastX;
        var dy = ev.clientY - lastY;
        lastX = ev.clientX;
        lastY = ev.clientY;
        renderer.orbitBy(-dx * 0.0055, dy * 0.0045);
      });
      var endDrag = function () { dragging = false; };
      canvas.addEventListener('pointerup', endDrag);
      canvas.addEventListener('pointercancel', endDrag);
      canvas.addEventListener('wheel', function (ev) {
        if (!renderer) return;
        ev.preventDefault();
        renderer.zoomBy(ev.deltaY > 0 ? 0.08 : -0.08);
      }, { passive: false });
    }
  }

  // Expose full QA & programmatic control surface immediately
  var api = {
    ready: false,
    readyPromise: readyPromise,
    benchPromise: null,
    renderer: null,
    setState: function (patch) {
      if (!renderer || renderer.disposed) return null;
      var p = patch || {};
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
    },
    setView: function (viewId, opts) { return renderer.setView(viewId, opts); },
    navigateViewWithDelay: function (viewId, delayMs) { return renderer.navigateViewWithDelay(viewId, delayMs); },
    setScaleTier: function (tierId, opts) { return renderer.setScaleTier(tierId, opts); },
    setLodMode: function (mode, opts) { return renderer.setLodMode(mode, opts); },
    setDistanceAA: function (enabled, opts) { return renderer.setDistanceAA(enabled, opts); },
    setBeamsEnabled: function (enabled, opts) { return renderer.setBeamsEnabled(enabled, opts); },
    updateSectorIncremental: function (sectorIdx, patch, opts) { return renderer.updateSectorIncremental(sectorIdx, patch, opts); },
    setTime: function (t, opts) { return renderer.setTime(t, opts); },
    play: function () { renderer.play(); },
    pause: function () { renderer.pause(); },
    resetCameraOrbit: function () { renderer.resetCameraOrbit(); },
    renderNow: function (tOverride) { return renderer.renderNow(tOverride); },
    getTelemetry: function () { return renderer ? renderer.lastTelemetry : null; },
    getGpuHandleStats: function () { return renderer ? renderer.getGpuHandleStats() : null; },
    getSubDataHistory: function () { return renderer ? renderer.getSubDataHistory() : []; },
    getParallelCompileDiagnostics: function () {
      return (renderer && renderer.parallelCompiler) ? renderer.parallelCompiler.getDiagnostics() : null;
    },
    simulateNaiveRebuildLeak: function (bytesArg) { return renderer.simulateNaiveRebuildLeak(bytesArg); },
    cleanupSimulatedLeaks: function () { return renderer.cleanupSimulatedLeaks(); },
    runBenchSuite: function (opts) {
      var p = runBenchSuiteInteractive(opts);
      api.benchPromise = p;
      return p;
    },
    getLastBenchReport: function () { return lastBenchReport; },
    benchmarkSync: function (opts) { return renderer.benchmarkSync(opts); },
    resize: function (w, h) { renderer.resize(w, h); },
    getDataUrl: function (mime, quality) {
      if (renderer && renderer.initialized && !renderer.disposed) renderer.renderNow();
      return canvas.toDataURL(mime || 'image/png', quality);
    },
    disposeAndVerify: function () { return renderer ? renderer.disposeAndVerify() : null; },
  };

  root.__DYSON_H8__ = api;

  async function boot() {
    try {
      applyCanvasSize();
      renderer = new root.DysonH8Renderer(canvas, {
        view: q.view,
        tier: q.tier,
        lod: q.lod,
        aa: q.aa,
        beams: q.beams,
        t: q.t,
        playing: q.play,
        disableParallelCompile: q.disableParallelCompile,
      });
      api.renderer = renderer;

      renderer.onFrame(function (tel) {
        syncHudFromTelemetry(tel);
      });

      wireHudControls();
      await renderer.init();
      updateBackendHeader();
      syncHudFromTelemetry(renderer.lastTelemetry);

      if (!q.headless) {
        window.addEventListener('resize', function () {
          if (q.w <= 0 || q.h <= 0) applyCanvasSize();
        });
      }

      if (q.play && !q.bench) {
        renderer.play();
      }

      api.ready = true;
      resolveReady(api);

      if (q.bench) {
        api.benchPromise = runBenchSuiteInteractive();
      }
    } catch (err) {
      console.error('[H8 Boot Error]', err);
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
