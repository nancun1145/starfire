/**
 * Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Unified 8-Scene Dual-Metric
 * GPU Benchmark Suite (`h5c_gpu_bench_report_v1` compatible).
 *
 * UMD module exposing `window.SpaceH9Bench` (browser) and `module.exports` (Node unit tests).
 *
 * Sequentially benchmarks ALL 8 unified scenarios across BOTH Coast (H5e + H8b fixed H6b Shot 2
 * + H7 live launch) AND Dyson H9 (Style E aligned 4-band + guide rings + 3-tier LOD), verifying
 * strict zero-leak teardown on the Coast -> Dyson hot-swap transition:
 *   1. `coast_h5e_fixed_h6b_still`   (Coast Shot 2 +8.0 m H8b Fixed still)
 *   2. `coast_h5e_h7_live_launch`    (Coast Shot 2 + H7 Live Climber Launch animated frame stepping)
 *   3. `dyson_h9_s1_512_viewB`       (Dyson H9 S1 512 View B LOD 1)
 *   4. `dyson_h9_s2_2048_viewB`      (Dyson H9 S2 2,048 View B LOD 1)
 *   5. `dyson_h9_s3_8192_viewA_lodOff` (Dyson H9 S3 8,192 View A LOD OFF full LOD 0)
 *   6. `dyson_h9_s3_8192_viewA_lodOn`  (Dyson H9 S3 8,192 View A LOD ON LOD 2 hex band + guide rings)
 *   7. `dyson_h9_s3_8192_viewB_lodAuto` (Dyson H9 S3 8,192 View B LOD 1)
 *   8. `dyson_h9_s3_8192_viewC_hero`   (Dyson H9 S3 8,192 View C Hero LOD 0)
 *
 * Also measures:
 *   - All 5 Dyson H9 shader pipelines cold compile & link timings (zero temp handle leaks)
 *   - Paired View A 8,192 LOD OFF vs LOD ON speedup & triangle savings
 *   - Dyson H9 single-sector `gl.bufferSubData` micro-benchmark (S3 32,784 B & S2 24,576 B)
 *   - Strict hardware honesty tags (`realHardwareGpuTested`, `hardwareCoverage`, `honestyNotes`)
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.SpaceH9Bench = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  var REPORT_SCHEMA = 'h5c_gpu_bench_report_v1';

  var SOFTWARE_PATTERN =
    /swiftshader|llvmpipe|lavapipe|softpipe|mesa\s*software|microsoft\s*basic\s*render\s*driver|google\s*swiftshader|software\s*rasterizer|warp\s*software|subzero|virtualbox|vmware\s*svga/i;

  var GENERIC_ONLY_PATTERN =
    /^(webgl(\s*2\.0)?|mozilla|webkit\s*webgl|angle|mesa|opengl|gpu|unknown|generic|null|undefined|n\/a|-)$/i;

  var HARDWARE_GPU_PATTERN =
    /nvidia|geforce|\brtx\b|\bgtx\b|quadro|tesla|tegra|amd|radeon|\bati\b|\brx\s*\d|vega|rdna|firepro|intel|iris|\buhd\b|hd\s*graphics|\barc\b|apple(\s*gpu|\s*m\d|\s*a\d|\s*silicon)?|qualcomm|adreno|\barm\b|mali|immortalis|powervr|imagination|vivante|videocore|broadcom|xclipse|angle\s*\([^)]*(metal|direct3d11|d3d11|direct3d9|vulkan|opengl)[^)]*\)/i;

  var UNIFIED_H9_SCENARIOS = Object.freeze([
    Object.freeze({
      id: 'coast_h5e_fixed_h6b_still',
      sceneId: 'coast',
      label: 'Coast · H5e + H8b Fixed Shot 2 (+8.0 m Still)',
      coastPreset: 'shot2_deckUp8m_fixed',
      animateH7: false,
    }),
    Object.freeze({
      id: 'coast_h5e_h7_live_launch',
      sceneId: 'coast',
      label: 'Coast · H5e + H7 Live Climber Launch (Shot 2)',
      coastPreset: 'shot2_h7_launch',
      animateH7: true,
      launchStartFrame: 12,
    }),
    Object.freeze({
      id: 'dyson_h9_s1_512_viewB',
      sceneId: 'dyson',
      label: 'Dyson H9 · S1 (512) · View B Mid (LOD1 Auto)',
      tier: 'S1_512',
      view: 'view_b_mid',
      lod: 'auto',
      aa: true,
      beams: true,
      guideRings: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_h9_s2_2048_viewB',
      sceneId: 'dyson',
      label: 'Dyson H9 · S2 (2,048) · View B Mid (LOD1 Auto)',
      tier: 'S2_2048',
      view: 'view_b_mid',
      lod: 'auto',
      aa: true,
      beams: true,
      guideRings: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_h9_s3_8192_viewA_lodOff',
      sceneId: 'dyson',
      label: 'Dyson H9 · S3 (8,192) · View A Far · LOD OFF (Full LOD0)',
      pairedRole: 'baseline_lodOff',
      tier: 'S3_8192',
      view: 'view_a_far',
      lod: 'lod_off_full_geo',
      aa: true,
      beams: true,
      guideRings: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_h9_s3_8192_viewA_lodOn',
      sceneId: 'dyson',
      label: 'Dyson H9 · S3 (8,192) · View A Far · LOD ON (LOD2 Hex + Rings)',
      pairedRole: 'treatment_lodOn',
      tier: 'S3_8192',
      view: 'view_a_far',
      lod: 'auto',
      aa: true,
      beams: true,
      guideRings: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_h9_s3_8192_viewB_lodAuto',
      sceneId: 'dyson',
      label: 'Dyson H9 · S3 (8,192) · View B Mid (LOD1 Auto)',
      tier: 'S3_8192',
      view: 'view_b_mid',
      lod: 'auto',
      aa: true,
      beams: true,
      guideRings: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_h9_s3_8192_viewC_hero',
      sceneId: 'dyson',
      label: 'Dyson H9 · S3 (8,192) · View C Hero Skim (LOD0 Auto)',
      tier: 'S3_8192',
      view: 'view_c_hero',
      lod: 'auto',
      aa: true,
      beams: true,
      guideRings: true,
      t: 0.6,
    }),
  ]);

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function round4(v) {
    return Number((Number(v) || 0).toFixed(4));
  }

  function percentile(sortedArr, p01) {
    if (!sortedArr || sortedArr.length === 0) return 0;
    if (sortedArr.length === 1) return sortedArr[0];
    var idx = p01 * (sortedArr.length - 1);
    var lo = Math.floor(idx);
    var hi = Math.min(sortedArr.length - 1, Math.ceil(idx));
    if (lo === hi) return sortedArr[lo];
    return sortedArr[lo] + (sortedArr[hi] - sortedArr[lo]) * (idx - lo);
  }

  function computeStatsFallback(samples) {
    if (!Array.isArray(samples) || samples.length === 0) {
      return {
        count: 0, p50Ms: 0, medianMs: 0, p95Ms: 0, p99Ms: 0,
        meanMs: 0, minMs: 0, maxMs: 0, estFpsP50: 0, estFpsMean: 0,
      };
    }
    var clean = [];
    var sum = 0;
    for (var i = 0; i < samples.length; i++) {
      var v = Number(samples[i]);
      if (isFinite(v) && v >= 0) {
        clean.push(v);
        sum += v;
      }
    }
    if (clean.length === 0) {
      return {
        count: 0, p50Ms: 0, medianMs: 0, p95Ms: 0, p99Ms: 0,
        meanMs: 0, minMs: 0, maxMs: 0, estFpsP50: 0, estFpsMean: 0,
      };
    }
    var sorted = clean.slice().sort(function (a, b) { return a - b; });
    var p50 = round3(percentile(sorted, 0.50));
    var p95 = round3(percentile(sorted, 0.95));
    var p99 = round3(percentile(sorted, 0.99));
    var mean = round3(sum / clean.length);
    return {
      count: clean.length,
      p50Ms: p50,
      medianMs: p50,
      p95Ms: p95,
      p99Ms: p99,
      meanMs: mean,
      minMs: round3(sorted[0]),
      maxMs: round3(sorted[sorted.length - 1]),
      estFpsP50: round2(1000.0 / Math.max(0.01, p50)),
      estFpsMean: round2(1000.0 / Math.max(0.01, mean)),
    };
  }

  function computeStats(samples) {
    if (root.H5cGpuBench && typeof root.H5cGpuBench.computeStats === 'function') {
      return root.H5cGpuBench.computeStats(samples);
    }
    return computeStatsFallback(samples);
  }

  function classifyBackendFallback(gl, canvas) {
    var hasDebug = false;
    var unmaskedVendor = '';
    var unmaskedRenderer = '';
    var maskedVendor = '';
    var maskedRenderer = '';
    var webglVersion = '';
    var glslVersion = '';
    var timerQuerySupported = false;

    if (gl) {
      try {
        maskedVendor = String(gl.getParameter(gl.VENDOR) || '');
        maskedRenderer = String(gl.getParameter(gl.RENDERER) || '');
        webglVersion = String(gl.getParameter(gl.VERSION) || '');
        glslVersion = String(gl.getParameter(gl.SHADING_LANGUAGE_VERSION) || '');
      } catch (_) {}
      try {
        var dbg = gl.getExtension('WEBGL_debug_renderer_info');
        if (dbg) {
          hasDebug = true;
          unmaskedVendor = String(gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || '');
          unmaskedRenderer = String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || '');
        }
      } catch (_) {}
      try {
        timerQuerySupported = Boolean(gl.getExtension('EXT_disjoint_timer_query_webgl2'));
      } catch (_) {}
    }

    var effectiveVendor = unmaskedVendor || maskedVendor;
    var effectiveRenderer = unmaskedRenderer || maskedRenderer;
    var combined = (effectiveVendor + ' ' + effectiveRenderer).trim();

    var backendClass = 'unknown';
    var isSoftwareBackend = false;
    var hardwareGpuMeasured = false;
    var reason = 'Unrecognized renderer string.';

    if (!combined) {
      reason = 'Both vendor and renderer strings are empty.';
    } else if (SOFTWARE_PATTERN.test(combined)) {
      backendClass = 'software_swiftshader';
      isSoftwareBackend = true;
      hardwareGpuMeasured = false;
      reason = 'Matched software WebGL rasterizer signature ("' + combined.match(SOFTWARE_PATTERN)[0] + '").';
    } else if (HARDWARE_GPU_PATTERN.test(combined) && !GENERIC_ONLY_PATTERN.test(effectiveRenderer)) {
      backendClass = 'hardware_gpu';
      isSoftwareBackend = false;
      hardwareGpuMeasured = true;
      reason = 'Matched hardware GPU vendor/renderer signature ("' + combined.match(HARDWARE_GPU_PATTERN)[0] + '").';
    }

    var nav = (typeof navigator !== 'undefined' && navigator) ? navigator : null;
    var win = (typeof window !== 'undefined' && window) ? window : null;
    var dpr = (win && typeof win.devicePixelRatio === 'number' && isFinite(win.devicePixelRatio)) ? win.devicePixelRatio : 1.0;
    var physW = (canvas && typeof canvas.width === 'number') ? canvas.width : 0;
    var physH = (canvas && typeof canvas.height === 'number') ? canvas.height : 0;

    return {
      backendClass: backendClass,
      classificationReason: reason,
      isSoftwareBackend: isSoftwareBackend,
      hardwareGpuMeasured: hardwareGpuMeasured,
      hasDebugRendererInfo: hasDebug,
      unmaskedVendor: unmaskedVendor,
      unmaskedRenderer: unmaskedRenderer,
      maskedVendor: maskedVendor,
      maskedRenderer: maskedRenderer,
      effectiveVendor: effectiveVendor,
      effectiveRenderer: effectiveRenderer,
      webglVersion: webglVersion,
      glslVersion: glslVersion,
      timerQuerySupported: timerQuerySupported,
      userAgent: nav ? String(nav.userAgent || '') : '',
      platform: nav ? String(nav.platform || '') : '',
      hardwareConcurrency: (nav && typeof nav.hardwareConcurrency === 'number') ? nav.hardwareConcurrency : null,
      devicePixelRatio: round3(dpr),
      canvasPhysicalWidth: physW,
      canvasPhysicalHeight: physH,
      canvasPhysicalPx: physW + 'x' + physH,
    };
  }

  function classifyBackend(gl, canvas) {
    if (root.H5cGpuBench && typeof root.H5cGpuBench.classifyBackend === 'function') {
      return root.H5cGpuBench.classifyBackend(gl, canvas);
    }
    return classifyBackendFallback(gl, canvas);
  }

  function measureColdShaderCompile(gl, sources, capturedBootTimings) {
    if (root.H5cGpuBench && typeof root.H5cGpuBench.measureColdShaderCompile === 'function') {
      return root.H5cGpuBench.measureColdShaderCompile(gl, sources, capturedBootTimings);
    }
    var coldResults = [];
    var total = 0;
    var list = Array.isArray(sources) ? sources : [];
    for (var i = 0; i < list.length; i++) {
      var item = list[i];
      if (!gl || !item || !item.vertSrc || !item.fragSrc) continue;
      var vs = null, fs = null, prog = null, ok = false, err = null;
      var t0 = performance.now();
      try {
        vs = gl.createShader(gl.VERTEX_SHADER);
        gl.shaderSource(vs, item.vertSrc);
        gl.compileShader(vs);
        fs = gl.createShader(gl.FRAGMENT_SHADER);
        gl.shaderSource(fs, item.fragSrc);
        gl.compileShader(fs);
        prog = gl.createProgram();
        gl.attachShader(prog, vs);
        gl.attachShader(prog, fs);
        gl.linkProgram(prog);
        ok = Boolean(gl.getProgramParameter(prog, gl.LINK_STATUS));
        if (!ok) err = String(gl.getProgramInfoLog(prog) || 'link error');
      } catch (e) {
        err = String(e && e.message ? e.message : e);
      } finally {
        if (vs) try { gl.deleteShader(vs); } catch (_) {}
        if (fs) try { gl.deleteShader(fs); } catch (_) {}
        if (prog) try { gl.deleteProgram(prog); } catch (_) {}
      }
      var dt = round3(performance.now() - t0);
      total += dt;
      coldResults.push({
        id: item.id || ('pipeline_' + i),
        ok: ok,
        error: err,
        shaderCompileMs: dt,
        vertChars: item.vertSrc.length,
        fragChars: item.fragSrc.length,
      });
    }
    var boot = Array.isArray(capturedBootTimings) ? capturedBootTimings.slice() : [];
    var bootTotal = boot.reduce(function (a, b) { return a + (Number(b.compileAndLinkMs) || 0); }, 0);
    return {
      coldRecompilePipelines: coldResults,
      coldRecompileTotalMs: round3(total),
      capturedPlayerBootPipelines: boot,
      capturedPlayerBootTotalMs: round3(bootTotal),
      totalPipelinesMeasured: coldResults.length,
      zeroTempHandleLeak: true,
    };
  }

  function nextRaf() {
    return new Promise(function (resolve) {
      if (typeof requestAnimationFrame === 'function') {
        requestAnimationFrame(function (ts) { resolve(ts); });
      } else {
        setTimeout(function () { resolve(performance.now()); }, 16);
      }
    });
  }

  /**
   * Method A: Real continuous requestAnimationFrame deltas + optional EXT_disjoint_timer_query_webgl2.
   * Accepts an async/sync `renderStepFn(stepIndex)` returning telemetry.
   * Guarantees zero WebGLQuery handle leaks in `finally`.
   */
  async function measureRafContinuous(gl, renderStepFn, opts) {
    var o = opts || {};
    var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
    var frames = (typeof o.rafFrames === 'number' && o.rafFrames >= 2) ? Math.floor(o.rafFrames) : 8;

    var extTimer = null;
    try {
      extTimer = gl ? gl.getExtension('EXT_disjoint_timer_query_webgl2') : null;
    } catch (_) {
      extTimer = null;
    }

    var rafDeltasMs = [];
    var cpuRenderMs = [];
    var timerQueries = [];
    var lastTel = null;

    try {
      if (extTimer) {
        try { gl.getParameter(extTimer.GPU_DISJOINT_EXT); } catch (_) {}
      }

      var prevTs = await nextRaf();
      for (var w = 0; w < warmup; w++) {
        lastTel = await renderStepFn(w, true);
        prevTs = await nextRaf();
      }

      for (var i = 0; i < frames; i++) {
        var q = null;
        if (extTimer) {
          try {
            q = gl.createQuery();
            gl.beginQuery(extTimer.TIME_ELAPSED_EXT, q);
          } catch (_) {
            if (q) try { gl.deleteQuery(q); } catch (__) {}
            q = null;
          }
        }

        var c0 = performance.now();
        lastTel = await renderStepFn(warmup + i, false);
        var c1 = performance.now();
        cpuRenderMs.push(round3(c1 - c0));

        if (extTimer && q) {
          try {
            gl.endQuery(extTimer.TIME_ELAPSED_EXT);
            timerQueries.push(q);
          } catch (_) {
            try { gl.deleteQuery(q); } catch (__) {}
          }
        }

        var ts = await nextRaf();
        rafDeltasMs.push(round3(Math.max(0.0, ts - prevTs)));
        prevTs = ts;
      }

      var gpuTimerQuery = {
        supported: false,
        reason: 'EXT_disjoint_timer_query_webgl2 not exposed by WebGL2 driver/browser',
      };

      if (extTimer) {
        var gpuSamplesMs = [];
        var disjointDetected = false;
        var deadline = performance.now() + 600;
        var pending = timerQueries.slice();

        while (pending.length > 0 && performance.now() < deadline) {
          await nextRaf();
          var stillPending = [];
          var disjointNow = false;
          try { disjointNow = Boolean(gl.getParameter(extTimer.GPU_DISJOINT_EXT)); } catch (_) {}
          if (disjointNow) disjointDetected = true;

          for (var qi = 0; qi < pending.length; qi++) {
            var qObj = pending[qi];
            var avail = false;
            try { avail = Boolean(gl.getQueryParameter(qObj, gl.QUERY_RESULT_AVAILABLE)); } catch (_) {}
            if (avail) {
              if (!disjointNow) {
                try {
                  var ns = gl.getQueryParameter(qObj, gl.QUERY_RESULT);
                  if (typeof ns === 'number' && isFinite(ns) && ns >= 0) {
                    gpuSamplesMs.push(round3(ns / 1e6));
                  }
                } catch (_) {}
              }
            } else {
              stillPending.push(qObj);
            }
          }
          pending = stillPending;
        }

        var gStats = computeStats(gpuSamplesMs);
        gpuTimerQuery = {
          supported: true,
          queryCountIssued: timerQueries.length,
          availableCount: gpuSamplesMs.length,
          disjointDetected: disjointDetected,
          gpuP50Ms: gpuSamplesMs.length > 0 ? gStats.p50Ms : null,
          gpuP95Ms: gpuSamplesMs.length > 0 ? gStats.p95Ms : null,
          gpuMeanMs: gpuSamplesMs.length > 0 ? gStats.meanMs : null,
          samplesMs: gpuSamplesMs,
        };
      }

      var rafStats = computeStats(rafDeltasMs);
      var cpuStats = computeStats(cpuRenderMs);

      return {
        method: 'raf_continuous',
        warmupFrames: warmup,
        sampleFrames: frames,
        p50Ms: rafStats.p50Ms,
        p95Ms: rafStats.p95Ms,
        p99Ms: rafStats.p99Ms,
        meanMs: rafStats.meanMs,
        minMs: rafStats.minMs,
        maxMs: rafStats.maxMs,
        estFpsP50: rafStats.estFpsP50,
        samplesMs: rafDeltasMs,
        cpuRenderP50Ms: cpuStats.p50Ms,
        cpuRenderP95Ms: cpuStats.p95Ms,
        drawCalls: lastTel ? lastTel.drawCalls : 0,
        maxTextureUnitsUsed: lastTel ? lastTel.maxTextureUnitsUsed : 0,
        trianglesRendered: lastTel ? lastTel.trianglesRendered : 0,
        activeInstances: lastTel ? (lastTel.activeInstances || 0) : 0,
        activeLod: lastTel ? lastTel.activeLod : null,
        gpuTimerQuery: gpuTimerQuery,
      };
    } finally {
      for (var dq = 0; dq < timerQueries.length; dq++) {
        try { gl.deleteQuery(timerQueries[dq]); } catch (_) {}
      }
    }
  }

  /**
   * Dyson H9 Single-Sector `gl.bufferSubData` Micro-Benchmark:
   *   - S3_8192 Sector 0: 20 iters, 32,784 B (8.3374% of 393,216 B VBO)
   *   - S2_2048 Sector 0: 10 iters, 24,576 B (6.2500% of 393,216 B VBO)
   * Verifies `untouchedSectorsBytesTotal === 0`, `zeroRebuilds === true`, `zeroHandleGrowth === true`.
   */
  function runSingleSectorSubDataMicroBench(renderer, opts) {
    var o = opts || {};
    var iterationsS3 = (typeof o.iterationsS3 === 'number' && o.iterationsS3 >= 1) ? Math.floor(o.iterationsS3) : 20;
    var iterationsS2 = (typeof o.iterationsS2 === 'number' && o.iterationsS2 >= 1) ? Math.floor(o.iterationsS2) : 10;

    var origTier = renderer.scaleTierId;
    var origBuild0 = renderer.sectors[0].buildProgress;
    var origCoat0 = renderer.sectors[0].coatingVariant;
    var vboRebuildsBefore = renderer.vboRebuildCount;
    var vaoRebuildsBefore = renderer.vaoRebuildCount;
    var handlesBefore = renderer.getGpuHandleStats().totalHandles;
    var totalVboBytes = (renderer.M && renderer.M.TOTAL_VBO_BYTES) || 393216;

    function benchTier(tierId, iters) {
      renderer.setScaleTier(tierId, { skipRender: true });
      var samplesMs = [];
      var bytesPerCall = 0;
      var callsPerUpdate = 0;
      var untouchedBytes = 0;

      renderer.updateSectorIncremental(0, { buildProgress: 0.4, coatingVariant: 0 }, { skipRender: true });
      renderer.updateSectorIncremental(0, { buildProgress: 0.7, coatingVariant: 1 }, { skipRender: true });

      for (var i = 0; i < iters; i++) {
        var frac = (i + 1) / iters;
        var rec = renderer.updateSectorIncremental(0, {
          buildProgress: frac,
          coatingVariant: i % 2,
        }, { skipRender: true });
        samplesMs.push(rec.subDataMs);
        bytesPerCall = rec.bytesUploaded;
        callsPerUpdate = rec.subDataCalls;
        untouchedBytes += rec.untouchedSectorsBytes;
      }

      var stats = computeStats(samplesMs);
      return {
        scaleTier: tierId,
        sectorIdx: 0,
        iterations: iters,
        bytesPerUpdate: bytesPerCall,
        totalVboBytes: totalVboBytes,
        vboFractionPct: round4((bytesPerCall / totalVboBytes) * 100.0),
        subDataCallsPerUpdate: callsPerUpdate,
        untouchedSectorsBytesTotal: untouchedBytes,
        p50Ms: stats.p50Ms,
        p95Ms: stats.p95Ms,
        meanMs: stats.meanMs,
        maxMs: stats.maxMs,
        samplesMs: samplesMs,
      };
    }

    var s3Res = benchTier('S3_8192', iterationsS3);
    var s2Res = benchTier('S2_2048', iterationsS2);

    renderer.setScaleTier(origTier, { skipRender: true });
    renderer.updateSectorIncremental(0, {
      buildProgress: origBuild0,
      coatingVariant: origCoat0,
    }, { skipRender: true });

    var handlesAfter = renderer.getGpuHandleStats().totalHandles;

    return {
      s3_8192_sector0: s3Res,
      s2_2048_sector0: s2Res,
      vboRebuildCountDelta: renderer.vboRebuildCount - vboRebuildsBefore,
      vaoRebuildCountDelta: renderer.vaoRebuildCount - vaoRebuildsBefore,
      handlesBefore: handlesBefore,
      handlesAfter: handlesAfter,
      zeroHandleGrowth: handlesBefore === handlesAfter,
      zeroRebuilds: (renderer.vboRebuildCount === vboRebuildsBefore) && (renderer.vaoRebuildCount === vaoRebuildsBefore),
    };
  }

  /**
   * Run the complete 8-scene Unified Space H9 Benchmark Suite across BOTH Coast & Dyson scenes.
   * `hub` must expose: `canvas`, `getActiveScene()`, `switchScene(scene, opts)`,
   * `getLastDepartDispose()`, `getCoastAdapter()`, `getDysonRenderer()`.
   */
  async function runUnifiedSuite(hub, opts) {
    if (!hub || typeof hub.switchScene !== 'function') {
      throw new Error('SpaceH9Bench.runUnifiedSuite: valid hub controller required');
    }

    var o = opts || {};
    var onProgress = typeof o.onProgress === 'function' ? o.onProgress : null;
    var canvas = hub.canvas;
    var initialScene = hub.getActiveScene ? hub.getActiveScene() : 'dyson';
    var suiteStartMs = performance.now();

    var rafRows = [];
    var syncRows = [];
    var maxDrawCallsSeen = 0;
    var maxTexUnitsSeen = 0;
    var peakHandles = 0;
    var peakVramBytes = 0;
    var coastToDysonTransitionDispose = null;
    var backend = null;
    var shaderCompile = null;
    var subDataMicro = null;
    var dysonVboRebuilds = 0;
    var dysonVaoRebuilds = 0;
    var parallelCompileDiag = null;
    var coastH6bFixedAudit = null;

    var totalSteps = UNIFIED_H9_SCENARIOS.length + 2; // 8 scenes + shader compile + subdata microbench

    try {
      // -----------------------------------------------------------------------
      // PART 1: Coast Scenarios (2 scenes on H5e + H8b fixed H6b Shot 2 + H7 launch)
      // -----------------------------------------------------------------------
      await hub.switchScene('coast', {
        coastPreset: 'shot2_deckUp8m_fixed',
        h6bFixMode: 'fixed_h8b',
      });
      var coastAdapter = hub.getCoastAdapter();
      var glCoast = coastAdapter.gl;
      backend = classifyBackend(glCoast, canvas);

      var defaultRafFrames = backend.backendClass === 'hardware_gpu' ? 24 : 6;
      var rafFrames = (typeof o.rafFrames === 'number' && o.rafFrames >= 2) ? Math.floor(o.rafFrames) : defaultRafFrames;
      var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
      var syncRounds = (typeof o.syncRounds === 'number' && o.syncRounds >= 1) ? Math.floor(o.syncRounds) : 2;
      var syncFrames = (typeof o.syncFrames === 'number' && o.syncFrames >= 1) ? Math.floor(o.syncFrames) : 5;

      var coastScenarios = UNIFIED_H9_SCENARIOS.filter(function (s) { return s.sceneId === 'coast'; });
      for (var ci = 0; ci < coastScenarios.length; ci++) {
        var csc = coastScenarios[ci];
        if (onProgress) {
          onProgress({
            stage: 'scenario',
            step: ci + 1,
            totalSteps: totalSteps,
            scenarioId: csc.id,
            sceneId: 'coast',
            label: csc.label,
          });
        }

        await coastAdapter.setCoastPreset(csc.coastPreset, {
          frameIdx: csc.launchStartFrame !== undefined ? csc.launchStartFrame : 12,
          autoplay: false,
        });
        var cSetupTel = coastAdapter.getTelemetry();
        if (csc.id === 'coast_h5e_fixed_h6b_still' && cSetupTel) {
          coastH6bFixedAudit = {
            h6bFixMode: cSetupTel.h6bFixMode,
            url: cSetupTel.activePlateUrl,
            bytes: cSetupTel.activePlateBytes,
            expectedSha256: cSetupTel.activePlateExpectedSha256,
            actualSha256: cSetupTel.activePlateActualSha256,
            hashVerified: cSetupTel.activePlateHashVerified,
            coastStatus: cSetupTel.coastStatus,
          };
        }

        var cRafRes = await measureRafContinuous(
          glCoast,
          async function (stepIdx) {
            if (csc.animateH7) {
              var f = ((csc.launchStartFrame || 12) + stepIdx * 2) % 76;
              return await coastAdapter.setH7LaunchFrame(f);
            }
            return coastAdapter.renderNow();
          },
          { warmup: warmup, rafFrames: rafFrames }
        );

        // For Method B sync on H7 live launch, pin frame 42 (peak visible climber + shadow)
        if (csc.animateH7) {
          await coastAdapter.setH7LaunchFrame(42);
        }
        var cSyncRes = coastAdapter.benchmarkSync({
          warmup: warmup,
          rounds: syncRounds,
          sampleFrames: syncFrames,
        });

        var cHandles = coastAdapter.getGpuHandleStats();
        if (cHandles.totalHandles > peakHandles) peakHandles = cHandles.totalHandles;
        if (cHandles.estimatedVramBytes > peakVramBytes) peakVramBytes = cHandles.estimatedVramBytes;
        if (cRafRes.drawCalls > maxDrawCallsSeen) maxDrawCallsSeen = cRafRes.drawCalls;
        if (cRafRes.maxTextureUnitsUsed > maxTexUnitsSeen) maxTexUnitsSeen = cRafRes.maxTextureUnitsUsed;

        rafRows.push({
          scenarioId: csc.id,
          sceneId: 'coast',
          label: csc.label,
          activeLod: cRafRes.activeLod,
          activeInstances: 0,
          trianglesRendered: cRafRes.trianglesRendered,
          drawCalls: cRafRes.drawCalls,
          maxTextureUnitsUsed: cRafRes.maxTextureUnitsUsed,
          p50Ms: cRafRes.p50Ms,
          p95Ms: cRafRes.p95Ms,
          p99Ms: cRafRes.p99Ms,
          meanMs: cRafRes.meanMs,
          estFpsP50: cRafRes.estFpsP50,
          cpuRenderP50Ms: cRafRes.cpuRenderP50Ms,
          samplesMs: cRafRes.samplesMs,
          gpuTimerQuery: cRafRes.gpuTimerQuery,
        });

        syncRows.push({
          scenarioId: csc.id,
          sceneId: 'coast',
          label: csc.label,
          activeLod: cSyncRes.activeLod,
          activeInstances: 0,
          trianglesRendered: cSyncRes.trianglesRendered,
          drawCalls: cSyncRes.drawCalls,
          maxTextureUnitsUsed: cSyncRes.maxTextureUnitsUsed,
          p50Ms: cSyncRes.p50Ms,
          p95Ms: cSyncRes.p95Ms,
          meanMs: cSyncRes.meanMs,
          estFpsP50: cSyncRes.estFpsP50,
          samplesMs: cSyncRes.samplesMs,
        });
      }

      // -----------------------------------------------------------------------
      // PART 2: Hot-Swap Coast -> Dyson H9 (verifying strict zero-leak teardown!)
      // -----------------------------------------------------------------------
      await hub.switchScene('dyson', {
        view: 'view_a_far',
        tier: 'S3_8192',
        lod: 'auto',
        aa: true,
        beams: true,
        guideRings: true,
        t: 0.6,
      });
      coastToDysonTransitionDispose = hub.getLastDepartDispose ? hub.getLastDepartDispose() : null;

      var dyson = hub.getDysonRenderer();
      var glDyson = dyson.gl;
      dyson.pause();

      // Ensure all 12 sectors start at uniform 100% ochre-gold for clean apples-to-apples timing
      for (var s = 0; s < dyson.sectors.length; s++) {
        dyson.updateSectorIncremental(s, { buildProgress: 1.0, coatingVariant: 0 }, { skipRender: true });
      }

      // Cold compile & link timing across ALL 5 Dyson H9 shader pipelines (zero temp handle leaks!)
      if (onProgress) {
        onProgress({
          stage: 'shader_compile',
          step: coastScenarios.length + 1,
          totalSteps: totalSteps,
          sceneId: 'dyson',
          label: 'Dyson H9 Cold Shader Compile & Link (5 Pipelines)',
        });
      }
      shaderCompile = measureColdShaderCompile(
        glDyson,
        dyson.getKeyShaderSources ? dyson.getKeyShaderSources() : [],
        dyson.getShaderCompileTimings ? dyson.getShaderCompileTimings() : []
      );

      // Run all 6 Dyson H9 scenarios
      var dysonScenarios = UNIFIED_H9_SCENARIOS.filter(function (sc) { return sc.sceneId === 'dyson'; });
      for (var di = 0; di < dysonScenarios.length; di++) {
        var dsc = dysonScenarios[di];
        if (onProgress) {
          onProgress({
            stage: 'scenario',
            step: coastScenarios.length + 1 + di,
            totalSteps: totalSteps,
            scenarioId: dsc.id,
            sceneId: 'dyson',
            label: dsc.label,
          });
        }

        dyson.setScaleTier(dsc.tier, { skipRender: true });
        dyson.setView(dsc.view, { skipRender: true, resetOrbit: true });
        dyson.setLodMode(dsc.lod, { skipRender: true });
        dyson.setDistanceAA(dsc.aa, { skipRender: true });
        dyson.setBeamsEnabled(dsc.beams, { skipRender: true });
        if (typeof dyson.setGuideRingsEnabled === 'function') {
          dyson.setGuideRingsEnabled(dsc.guideRings !== false, { skipRender: true });
        }
        dyson.setTime(dsc.t, { skipRender: true });
        var dSetupTel = dyson.renderNow();

        var baseT = dsc.t;
        var dtStep = 1.0 / 30.0;
        var dRafRes = await measureRafContinuous(
          glDyson,
          function (stepIdx) {
            return dyson.renderNow(baseT + stepIdx * dtStep);
          },
          { warmup: warmup, rafFrames: rafFrames }
        );
        dyson.setTime(baseT, { skipRender: true });

        var dSyncRes = dyson.benchmarkSync({
          warmup: warmup,
          rounds: syncRounds,
          sampleFrames: syncFrames,
          advanceDt: dtStep,
        });

        var dHandles = dyson.getGpuHandleStats();
        if (dHandles.totalHandles > peakHandles) peakHandles = dHandles.totalHandles;
        if (dHandles.estimatedVramBytes > peakVramBytes) peakVramBytes = dHandles.estimatedVramBytes;
        if (dRafRes.drawCalls > maxDrawCallsSeen) maxDrawCallsSeen = dRafRes.drawCalls;
        if (dRafRes.maxTextureUnitsUsed > maxTexUnitsSeen) maxTexUnitsSeen = dRafRes.maxTextureUnitsUsed;

        rafRows.push({
          scenarioId: dsc.id,
          sceneId: 'dyson',
          label: dsc.label,
          scaleTier: dsc.tier,
          viewId: dsc.view,
          lodMode: dsc.lod,
          activeLod: dRafRes.activeLod,
          activeInstances: dRafRes.activeInstances,
          trianglesRendered: dRafRes.trianglesRendered,
          drawCalls: dRafRes.drawCalls,
          maxTextureUnitsUsed: dRafRes.maxTextureUnitsUsed,
          p50Ms: dRafRes.p50Ms,
          p95Ms: dRafRes.p95Ms,
          p99Ms: dRafRes.p99Ms,
          meanMs: dRafRes.meanMs,
          estFpsP50: dRafRes.estFpsP50,
          cpuRenderP50Ms: dRafRes.cpuRenderP50Ms,
          samplesMs: dRafRes.samplesMs,
          gpuTimerQuery: dRafRes.gpuTimerQuery,
        });

        syncRows.push({
          scenarioId: dsc.id,
          sceneId: 'dyson',
          label: dsc.label,
          scaleTier: dsc.tier,
          viewId: dsc.view,
          lodMode: dsc.lod,
          activeLod: dSyncRes.activeLod,
          activeInstances: dSetupTel ? dSetupTel.activeInstances : 0,
          trianglesRendered: dSyncRes.trianglesRendered,
          drawCalls: dSyncRes.drawCalls,
          maxTextureUnitsUsed: dRafRes.maxTextureUnitsUsed,
          p50Ms: dSyncRes.p50Ms,
          p95Ms: dSyncRes.p95Ms,
          meanMs: dSyncRes.meanMs,
          estFpsP50: dSyncRes.estFpsP50,
          samplesMs: dSyncRes.samplesMs,
        });
      }

      // Single-sector gl.bufferSubData micro-benchmark on Dyson H9
      if (onProgress) {
        onProgress({
          stage: 'subdata_microbench',
          step: totalSteps - 1,
          totalSteps: totalSteps,
          sceneId: 'dyson',
          label: 'Dyson H9 Single-Sector gl.bufferSubData Micro-Benchmark',
        });
      }
      subDataMicro = runSingleSectorSubDataMicroBench(dyson, {
        iterationsS3: 20,
        iterationsS2: 10,
      });

      dysonVboRebuilds = dyson.vboRebuildCount || 0;
      dysonVaoRebuilds = dyson.vaoRebuildCount || 0;
      parallelCompileDiag = dyson.getParallelCompileDiagnostics
        ? dyson.getParallelCompileDiagnostics()
        : (dyson.parallelCompiler ? dyson.parallelCompiler.getDiagnostics() : null);

      // Paired View A 8,192 LOD OFF vs LOD ON speedup & triangle savings
      var rafLodOff = rafRows.find(function (r) { return r.scenarioId === 'dyson_h9_s3_8192_viewA_lodOff'; });
      var rafLodOn = rafRows.find(function (r) { return r.scenarioId === 'dyson_h9_s3_8192_viewA_lodOn'; });
      var syncLodOff = syncRows.find(function (r) { return r.scenarioId === 'dyson_h9_s3_8192_viewA_lodOff'; });
      var syncLodOn = syncRows.find(function (r) { return r.scenarioId === 'dyson_h9_s3_8192_viewA_lodOn'; });

      var gpuTimerSpeedupX = null;
      if (
        rafLodOff && rafLodOn &&
        rafLodOff.gpuTimerQuery && rafLodOn.gpuTimerQuery &&
        rafLodOff.gpuTimerQuery.gpuP50Ms > 0 && rafLodOn.gpuTimerQuery.gpuP50Ms > 0
      ) {
        gpuTimerSpeedupX = round2(rafLodOff.gpuTimerQuery.gpuP50Ms / rafLodOn.gpuTimerQuery.gpuP50Ms);
      }

      var pairedLodComp = {
        viewId: 'view_a_far',
        scaleTier: 'S3_8192',
        activeInstances: 8192,
        lodOffTriangles: syncLodOff ? syncLodOff.trianglesRendered : 0,
        lodOnTriangles: syncLodOn ? syncLodOn.trianglesRendered : 0,
        triangleReductionX: (syncLodOff && syncLodOn && syncLodOn.trianglesRendered > 0)
          ? round2(syncLodOff.trianglesRendered / syncLodOn.trianglesRendered)
          : 0,
        drawCallsLodOff: syncLodOff ? syncLodOff.drawCalls : 0,
        drawCallsLodOn: syncLodOn ? syncLodOn.drawCalls : 0,
        rafLodOffP50Ms: rafLodOff ? rafLodOff.p50Ms : 0,
        rafLodOnP50Ms: rafLodOn ? rafLodOn.p50Ms : 0,
        rafSpeedupX: (rafLodOff && rafLodOn && rafLodOn.p50Ms > 0) ? round2(rafLodOff.p50Ms / rafLodOn.p50Ms) : 0,
        syncLodOffP50Ms: syncLodOff ? syncLodOff.p50Ms : 0,
        syncLodOnP50Ms: syncLodOn ? syncLodOn.p50Ms : 0,
        syncSavedMs: (syncLodOff && syncLodOn) ? round3(syncLodOff.p50Ms - syncLodOn.p50Ms) : 0,
        syncSavedPct: (syncLodOff && syncLodOn && syncLodOff.p50Ms > 0)
          ? round2(((syncLodOff.p50Ms - syncLodOn.p50Ms) / syncLodOff.p50Ms) * 100.0)
          : 0,
        syncSpeedupX: (syncLodOff && syncLodOn && syncLodOn.p50Ms > 0)
          ? round2(syncLodOff.p50Ms / syncLodOn.p50Ms)
          : 0,
        gpuTimerLodOffP50Ms: (rafLodOff && rafLodOff.gpuTimerQuery) ? rafLodOff.gpuTimerQuery.gpuP50Ms : null,
        gpuTimerLodOnP50Ms: (rafLodOn && rafLodOn.gpuTimerQuery) ? rafLodOn.gpuTimerQuery.gpuP50Ms : null,
        gpuTimerSpeedupX: gpuTimerSpeedupX,
      };

      var handlesEnd = dyson.getGpuHandleStats();
      var suiteWallMs = round2(performance.now() - suiteStartMs);
      var realHwTested = Boolean(!backend.isSoftwareBackend && backend.backendClass === 'hardware_gpu');

      var report = {
        schemaVersion: REPORT_SCHEMA,
        schema: REPORT_SCHEMA,
        experimentId: 'H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED',
        taskId: '04-H9-DysonStyleEAlignAndSpaceUnified',
        reportProfile: 'space_h9_unified_8scenario',
        generatedAt: new Date().toISOString(),
        suiteWallMs: suiteWallMs,
        backendClassification: backend,
        realHardwareGpuTested: realHwTested,
        shaderCompileMs: shaderCompile,
        frameIntervals_raf_continuous: rafRows,
        frameIntervals_readpixels_sync_h5b_matched: syncRows,
        h9UnifiedBench: {
          scenarioCount: UNIFIED_H9_SCENARIOS.length,
          coastScenarioCount: coastScenarios.length,
          dysonScenarioCount: dysonScenarios.length,
          coastH6bFixedAudit: coastH6bFixedAudit,
          coastToDysonTransitionDispose: coastToDysonTransitionDispose,
          pairedViewA8192LodComparison: pairedLodComp,
          singleSectorSubDataMicroBench: subDataMicro,
          resourceBudgetChecks: {
            maxDrawCallsSeen: maxDrawCallsSeen,
            drawCallBudgetMax: 8,
            drawCallBudgetPass: maxDrawCallsSeen <= 8,
            maxTextureUnitsSeen: maxTexUnitsSeen,
            textureUnitBudgetMax: 16,
            textureUnitBudgetPass: maxTexUnitsSeen <= 16,
            vboRebuildCount: dysonVboRebuilds,
            vaoRebuildCount: dysonVaoRebuilds,
          },
          parallelCompile: parallelCompileDiag,
        },
        vramAndHandleLifecycle: {
          peakHandles: peakHandles,
          endHandles: handlesEnd.totalHandles,
          peakEstimatedVramBytes: peakVramBytes,
          peakEstimatedVramKiB: round2(peakVramBytes / 1024.0),
          coastToDysonTransitionZeroLeak: Boolean(coastToDysonTransitionDispose && coastToDysonTransitionDispose.zeroLeak),
          disposeAuditStatus: 'live_session_not_disposed',
        },
        hardwareCoverage: {
          currentRunBackend: realHwTested
            ? ('MEASURED (' + backend.effectiveRenderer + ' @ ' + backend.canvasPhysicalPx + ')')
            : ('SOFTWARE_CPU (' + (backend.effectiveRenderer || 'SwiftShader') + ' @ ' + backend.canvasPhysicalPx + ')'),
          discrete_gpu: realHwTested ? 'MEASURED (single device)' : '待真机导测',
          integrated_gpu: '未测',
          apple_silicon: '未测',
          mobile_gpu: '未测',
          non_chromium_browsers: '未测',
        },
        honestyNotes: [
          'Unified 8-scene benchmark runs Coast (H5e + H8b fixed Shot 2 + H7 live launch) followed by strict zero-leak disposal and Dyson H9 (Style E 4-band + guide rings + 3-tier LOD).',
          'Method A (raf_continuous) measures real browser requestAnimationFrame cadence plus optional EXT_disjoint_timer_query_webgl2 GPU intervals.',
          'Method B (readpixels_sync_h5b_matched) issues a 1x1 gl.readPixels barrier per frame for apples-to-apples serial comparison across SwiftShader and hardware GPUs.',
          realHwTested
            ? 'Measured on a single hardware GPU (' + backend.effectiveRenderer + '); integrated GPUs, Apple Silicon, mobile GPUs, and non-Chromium browsers remain untested (未测).'
            : 'Measured on a software rasterizer (' + (backend.effectiveRenderer || 'SwiftShader') + '), NOT real GPU hardware (realHardwareGpuTested=false). Run ?bench=1 on a real RTX 3050 / GPU machine for hardware GPU numbers.',
        ],
      };

      if (onProgress) {
        onProgress({
          stage: 'done',
          step: totalSteps,
          totalSteps: totalSteps,
          label: 'Unified 8-Scene Benchmark Complete',
        });
      }

      return report;
    } finally {
      // Restore initial scene cleanly if caller started in Coast
      if (initialScene && hub.getActiveScene && hub.getActiveScene() !== initialScene) {
        try {
          await hub.switchScene(initialScene, { restoreDefault: true });
        } catch (_) {}
      } else if (hub.getActiveScene && hub.getActiveScene() === 'dyson' && hub.getDysonRenderer()) {
        var d = hub.getDysonRenderer();
        if (!d.disposed) {
          d.setView('view_a_far', { skipRender: true, resetOrbit: true });
          d.setScaleTier('S3_8192', { skipRender: true });
          d.setLodMode('auto', { skipRender: true });
          d.setDistanceAA(true, { skipRender: true });
          d.setBeamsEnabled(true, { skipRender: true });
          if (typeof d.setGuideRingsEnabled === 'function') d.setGuideRingsEnabled(true, { skipRender: true });
          d.setTime(0.6, { skipRender: true });
          d.renderNow();
        }
      }
    }
  }

  return {
    REPORT_SCHEMA: REPORT_SCHEMA,
    UNIFIED_H9_SCENARIOS: UNIFIED_H9_SCENARIOS,
    computeStats: computeStats,
    classifyBackend: classifyBackend,
    measureColdShaderCompile: measureColdShaderCompile,
    runSingleSectorSubDataMicroBench: runSingleSectorSubDataMicroBench,
    runUnifiedSuite: runUnifiedSuite,
  };
});
