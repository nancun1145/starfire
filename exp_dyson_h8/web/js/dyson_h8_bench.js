/**
 * Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Dual-Metric WebGL2 GPU Benchmark Suite
 * & Single-Sector `gl.bufferSubData` Micro-Benchmark.
 *
 * UMD module exposing `window.DysonH8Bench` (browser) and `module.exports` (Node unit tests).
 *
 * Schema Compatibility:
 *   Emits forward-compatible `schemaVersion: "h5c_gpu_bench_report_v1"` (reusing read-only
 *   `window.H5cGpuBench.classifyBackend` & `measureColdShaderCompile` when present) enriched
 *   with `h8DysonBench` covering all 6 Dyson scenarios:
 *     1. `dyson_s1_512_viewB`          (S1_512,  View B Mid,  LOD Auto -> LOD1)
 *     2. `dyson_s2_2048_viewB`         (S2_2048, View B Mid,  LOD Auto -> LOD1)
 *     3. `dyson_s3_8192_viewA_lodOff`  (S3_8192, View A Far,  LOD OFF  -> LOD0 8,192 full geo)
 *     4. `dyson_s3_8192_viewA_lodOn`   (S3_8192, View A Far,  LOD Auto -> LOD2 merged band shell)
 *     5. `dyson_s3_8192_viewB_lodAuto` (S3_8192, View B Mid,  LOD Auto -> LOD1 8,192 proxy)
 *     6. `dyson_s3_8192_viewC_hero`    (S3_8192, View C Hero, LOD Auto -> LOD0 8,192 hero skim)
 *   PLUS:
 *     - Paired View A 8,192 LOD OFF vs LOD ON speedup & triangle savings
 *     - Single-sector `gl.bufferSubData` micro-benchmark (S3 32,784 B & S2 24,576 B, 0 VBO/VAO rebuilds)
 *     - Strict hardware honesty tags (`realHardwareGpuTested`, `hardwareCoverage`, `honestyNotes`)
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.DysonH8Bench = api;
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

  var DYSON_H8_SCENARIOS = Object.freeze([
    Object.freeze({
      id: 'dyson_s1_512_viewB',
      label: 'S1 (512) · View B Mid (LOD1 Auto)',
      tier: 'S1_512',
      view: 'view_b_mid',
      lod: 'auto',
      aa: true,
      beams: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_s2_2048_viewB',
      label: 'S2 (2,048) · View B Mid (LOD1 Auto)',
      tier: 'S2_2048',
      view: 'view_b_mid',
      lod: 'auto',
      aa: true,
      beams: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_s3_8192_viewA_lodOff',
      label: 'S3 (8,192) · View A Far · LOD OFF (Full LOD0 Geo)',
      pairedRole: 'baseline_lodOff',
      tier: 'S3_8192',
      view: 'view_a_far',
      lod: 'lod_off_full_geo',
      aa: true,
      beams: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_s3_8192_viewA_lodOn',
      label: 'S3 (8,192) · View A Far · LOD ON (LOD2 Merged Band)',
      pairedRole: 'treatment_lodOn',
      tier: 'S3_8192',
      view: 'view_a_far',
      lod: 'auto',
      aa: true,
      beams: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_s3_8192_viewB_lodAuto',
      label: 'S3 (8,192) · View B Mid (LOD1 Auto)',
      tier: 'S3_8192',
      view: 'view_b_mid',
      lod: 'auto',
      aa: true,
      beams: true,
      t: 0.6,
    }),
    Object.freeze({
      id: 'dyson_s3_8192_viewC_hero',
      label: 'S3 (8,192) · View C Hero Skim (LOD0 Auto)',
      tier: 'S3_8192',
      view: 'view_c_hero',
      lod: 'auto',
      aa: true,
      beams: true,
      t: 0.6,
    }),
  ]);

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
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

  function computeStats(samples) {
    if (!Array.isArray(samples) || samples.length === 0) {
      return {
        count: 0,
        p50Ms: 0,
        medianMs: 0,
        p95Ms: 0,
        p99Ms: 0,
        meanMs: 0,
        minMs: 0,
        maxMs: 0,
        estFpsP50: 0,
        estFpsMean: 0,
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
    // Minimal zero-leak fallback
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
   * Zero query handle leaks guaranteed in `finally`.
   */
  async function measureRafContinuous(renderer, opts) {
    var gl = renderer.gl;
    var o = opts || {};
    var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
    var frames = (typeof o.rafFrames === 'number' && o.rafFrames >= 2) ? Math.floor(o.rafFrames) : 8;
    var advanceDt = (typeof o.advanceDt === 'number') ? o.advanceDt : (1.0 / 30.0);
    var baseT = renderer.t;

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
        lastTel = renderer.renderNow(baseT + w * advanceDt);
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
        lastTel = renderer.renderNow(baseT + (warmup + i) * advanceDt);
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
        activeInstances: lastTel ? lastTel.activeInstances : 0,
        activeLod: lastTel ? lastTel.activeLod : null,
        gpuTimerQuery: gpuTimerQuery,
      };
    } finally {
      for (var dq = 0; dq < timerQueries.length; dq++) {
        try { gl.deleteQuery(timerQueries[dq]); } catch (_) {}
      }
      renderer.t = baseT;
    }
  }

  /**
   * Single-sector `gl.bufferSubData` micro-benchmark proving strictly localized VBO updates
   * (`32,784 B` in S3_8192 and `24,576 B` in S2_2048; `0 B` untouched sectors; `0` VBO/VAO rebuilds).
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

    function benchTier(tierId, iters) {
      renderer.setScaleTier(tierId, { skipRender: true });
      var samplesMs = [];
      var bytesPerCall = 0;
      var callsPerUpdate = 0;
      var untouchedBytes = 0;

      // 2 warmup updates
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
        totalVboBytes: renderer.M.TOTAL_VBO_BYTES,
        vboFractionPct: round4((bytesPerCall / renderer.M.TOTAL_VBO_BYTES) * 100.0),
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

    // Restore original sector 0 & tier cleanly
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
   * Run complete H8 Dual-Methodology Benchmark Suite across all 6 scenarios + single-sector
   * `gl.bufferSubData` micro-benchmark + cold shader compile timings.
   */
  async function runSuite(renderer, opts) {
    if (!renderer || !renderer.initialized || renderer.disposed) {
      throw new Error('DysonH8Bench.runSuite: renderer must be initialized and not disposed.');
    }

    var o = opts || {};
    var onProgress = typeof o.onProgress === 'function' ? o.onProgress : null;
    var gl = renderer.gl;
    var canvas = renderer.canvas;

    // Save live interactive state so benchmark restores viewer cleanly in `finally`
    var savedState = {
      viewId: renderer.viewId,
      scaleTierId: renderer.scaleTierId,
      lodMode: renderer.lodMode,
      enableDistanceAA: renderer.enableDistanceAA,
      beamsEnabled: renderer.beamsEnabled,
      t: renderer.t,
      playing: renderer.playing,
      sectors: renderer.sectors.map(function (st) {
        return { buildProgress: st.buildProgress, coatingVariant: st.coatingVariant };
      }),
    };

    renderer.pause();

    var suiteStartMs = performance.now();
    var backend = classifyBackend(gl, canvas);
    var defaultRafFrames = backend.backendClass === 'hardware_gpu' ? 24 : 6;
    var rafFrames = (typeof o.rafFrames === 'number' && o.rafFrames >= 2) ? Math.floor(o.rafFrames) : defaultRafFrames;
    var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
    var syncRounds = (typeof o.syncRounds === 'number' && o.syncRounds >= 1) ? Math.floor(o.syncRounds) : 2;
    var syncFrames = (typeof o.syncFrames === 'number' && o.syncFrames >= 1) ? Math.floor(o.syncFrames) : 5;

    var rafRows = [];
    var syncRows = [];
    var maxDrawCallsSeen = 0;
    var maxTexUnitsSeen = 0;
    var peakHandles = renderer.getGpuHandleStats().totalHandles;
    var peakVramBytes = renderer.getGpuHandleStats().estimatedVramBytes;

    try {
      // Ensure all 12 sectors are at uniform 100% ochre-gold for clean apples-to-apples scenario timing
      for (var s = 0; s < renderer.sectors.length; s++) {
        renderer.updateSectorIncremental(s, { buildProgress: 1.0, coatingVariant: 0 }, { skipRender: true });
      }

      // 1. Cold shader compile & link timing (zero temp handle leaks)
      if (onProgress) onProgress({ stage: 'shader_compile', step: 0, totalSteps: DYSON_H8_SCENARIOS.length + 2, label: 'Cold Shader Compile & Link' });
      var shaderCompile = measureColdShaderCompile(
        gl,
        renderer.getKeyShaderSources(),
        renderer.getShaderCompileTimings()
      );

      // 2. Run all 6 Dyson scenarios with Method A (rAF + TimerQuery) & Method B (1x1 readPixels sync)
      for (var i = 0; i < DYSON_H8_SCENARIOS.length; i++) {
        var sc = DYSON_H8_SCENARIOS[i];
        if (onProgress) {
          onProgress({
            stage: 'scenario',
            step: i + 1,
            totalSteps: DYSON_H8_SCENARIOS.length + 2,
            scenarioId: sc.id,
            label: sc.label,
          });
        }

        renderer.setScaleTier(sc.tier, { skipRender: true });
        renderer.setView(sc.view, { skipRender: true, resetOrbit: true });
        renderer.setLodMode(sc.lod, { skipRender: true });
        renderer.setDistanceAA(sc.aa, { skipRender: true });
        renderer.setBeamsEnabled(sc.beams, { skipRender: true });
        renderer.setTime(sc.t, { skipRender: true });
        var setupTel = renderer.renderNow();

        var rafRes = await measureRafContinuous(renderer, {
          warmup: warmup,
          rafFrames: rafFrames,
          advanceDt: 1.0 / 30.0,
        });
        var syncRes = renderer.benchmarkSync({
          warmup: warmup,
          rounds: syncRounds,
          sampleFrames: syncFrames,
          advanceDt: 1.0 / 30.0,
        });

        var hNow = renderer.getGpuHandleStats();
        if (hNow.totalHandles > peakHandles) peakHandles = hNow.totalHandles;
        if (hNow.estimatedVramBytes > peakVramBytes) peakVramBytes = hNow.estimatedVramBytes;
        if (rafRes.drawCalls > maxDrawCallsSeen) maxDrawCallsSeen = rafRes.drawCalls;
        if (rafRes.maxTextureUnitsUsed > maxTexUnitsSeen) maxTexUnitsSeen = rafRes.maxTextureUnitsUsed;

        rafRows.push({
          scenarioId: sc.id,
          label: sc.label,
          scaleTier: sc.tier,
          viewId: sc.view,
          lodMode: sc.lod,
          activeLod: rafRes.activeLod,
          activeInstances: rafRes.activeInstances,
          trianglesRendered: rafRes.trianglesRendered,
          drawCalls: rafRes.drawCalls,
          maxTextureUnitsUsed: rafRes.maxTextureUnitsUsed,
          p50Ms: rafRes.p50Ms,
          p95Ms: rafRes.p95Ms,
          p99Ms: rafRes.p99Ms,
          meanMs: rafRes.meanMs,
          estFpsP50: rafRes.estFpsP50,
          cpuRenderP50Ms: rafRes.cpuRenderP50Ms,
          samplesMs: rafRes.samplesMs,
          gpuTimerQuery: rafRes.gpuTimerQuery,
        });

        syncRows.push({
          scenarioId: sc.id,
          label: sc.label,
          scaleTier: sc.tier,
          viewId: sc.view,
          lodMode: sc.lod,
          activeLod: syncRes.activeLod,
          activeInstances: setupTel ? setupTel.activeInstances : 0,
          trianglesRendered: syncRes.trianglesRendered,
          drawCalls: syncRes.drawCalls,
          p50Ms: syncRes.p50Ms,
          p95Ms: syncRes.p95Ms,
          meanMs: syncRes.meanMs,
          estFpsP50: syncRes.estFpsP50,
          samplesMs: syncRes.samplesMs,
        });
      }

      // 3. Single-sector gl.bufferSubData micro-benchmark
      if (onProgress) {
        onProgress({
          stage: 'subdata_microbench',
          step: DYSON_H8_SCENARIOS.length + 1,
          totalSteps: DYSON_H8_SCENARIOS.length + 2,
          label: 'Single-Sector gl.bufferSubData Micro-Benchmark',
        });
      }
      var subDataMicro = runSingleSectorSubDataMicroBench(renderer, {
        iterationsS3: 20,
        iterationsS2: 10,
      });

      // 4. Compute paired View A 8,192 LOD OFF vs LOD ON speedup & triangle savings
      var rafLodOff = rafRows.find(function (r) { return r.scenarioId === 'dyson_s3_8192_viewA_lodOff'; });
      var rafLodOn = rafRows.find(function (r) { return r.scenarioId === 'dyson_s3_8192_viewA_lodOn'; });
      var syncLodOff = syncRows.find(function (r) { return r.scenarioId === 'dyson_s3_8192_viewA_lodOff'; });
      var syncLodOn = syncRows.find(function (r) { return r.scenarioId === 'dyson_s3_8192_viewA_lodOn'; });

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

      var handlesEnd = renderer.getGpuHandleStats();
      var suiteWallMs = round2(performance.now() - suiteStartMs);

      var report = {
        schemaVersion: REPORT_SCHEMA,
        schema: REPORT_SCHEMA,
        experimentId: 'H8_DYSON_SECTOR_AND_FAR_LOD',
        taskId: '04-H8-DysonSectorAndFarLod',
        reportProfile: 'dyson_h8_6scenario',
        generatedAt: new Date().toISOString(),
        suiteWallMs: suiteWallMs,
        backendClassification: backend,
        realHardwareGpuTested: Boolean(backend.backendClass === 'hardware_gpu'),
        shaderCompileMs: shaderCompile,
        frameIntervals_raf_continuous: rafRows,
        frameIntervals_readpixels_sync_h5b_matched: syncRows,
        h8DysonBench: {
          scenarioCount: DYSON_H8_SCENARIOS.length,
          pairedViewA8192LodComparison: pairedLodComp,
          singleSectorSubDataMicroBench: subDataMicro,
          resourceBudgetChecks: {
            maxDrawCallsSeen: maxDrawCallsSeen,
            drawCallBudgetMax: 8,
            drawCallBudgetPass: maxDrawCallsSeen <= 8,
            maxTextureUnitsSeen: maxTexUnitsSeen,
            textureUnitBudgetMax: 16,
            textureUnitBudgetPass: maxTexUnitsSeen <= 16,
            vboRebuildCount: renderer.vboRebuildCount,
            vaoRebuildCount: renderer.vaoRebuildCount,
          },
          parallelCompile: renderer.parallelCompiler ? renderer.parallelCompiler.getDiagnostics() : null,
        },
        vramAndHandleLifecycle: {
          peakHandles: peakHandles,
          endHandles: handlesEnd.totalHandles,
          peakEstimatedVramBytes: peakVramBytes,
          peakEstimatedVramKiB: round2(peakVramBytes / 1024.0),
          disposeAuditStatus: 'live_session_not_disposed',
        },
        hardwareCoverage: {
          currentRunBackend: backend.backendClass === 'hardware_gpu'
            ? ('MEASURED (' + backend.effectiveRenderer + ' @ ' + backend.canvasPhysicalPx + ')')
            : ('SOFTWARE_CPU (' + (backend.effectiveRenderer || 'SwiftShader') + ' @ ' + backend.canvasPhysicalPx + ')'),
          discrete_gpu: backend.backendClass === 'hardware_gpu' ? 'MEASURED (single device)' : '待真机导测',
          integrated_gpu: '未测',
          apple_silicon: '未测',
          mobile_gpu: '未测',
          non_chromium_browsers: '未测',
        },
        honestyNotes: [
          'Method A (raf_continuous) reflects real browser compositor + vsync-paced frame cadence and optional EXT_disjoint_timer_query_webgl2 GPU execution intervals.',
          'Method B (readpixels_sync_h5b_matched) issues a 1x1 gl.readPixels fence per frame for apples-to-apples serial comparison across SwiftShader and hardware GPUs.',
          backend.backendClass === 'hardware_gpu'
            ? 'This report was measured on a single hardware GPU (' + backend.effectiveRenderer + '); integrated GPUs, Apple Silicon, mobile GPUs, and non-Chromium browsers remain untested (未测).'
            : 'This report was measured on a software rasterizer (' + (backend.effectiveRenderer || 'SwiftShader') + '), NOT real GPU hardware (realHardwareGpuTested=false). Use this page with ?bench=1 on a real GPU machine to obtain hardware GPU numbers.',
        ],
      };

      if (onProgress) {
        onProgress({
          stage: 'done',
          step: DYSON_H8_SCENARIOS.length + 2,
          totalSteps: DYSON_H8_SCENARIOS.length + 2,
          label: 'Benchmark Complete',
        });
      }

      return report;
    } finally {
      // Restore viewer to exact pre-benchmark state cleanly
      if (!renderer.disposed) {
        renderer.setScaleTier(savedState.scaleTierId, { skipRender: true });
        for (var rs = 0; rs < savedState.sectors.length; rs++) {
          renderer.updateSectorIncremental(rs, savedState.sectors[rs], { skipRender: true });
        }
        renderer.setView(savedState.viewId, { skipRender: true, resetOrbit: true });
        renderer.setLodMode(savedState.lodMode, { skipRender: true });
        renderer.setDistanceAA(savedState.enableDistanceAA, { skipRender: true });
        renderer.setBeamsEnabled(savedState.beamsEnabled, { skipRender: true });
        renderer.setTime(savedState.t, { skipRender: true });
        renderer.renderNow();
        if (savedState.playing) renderer.play();
      }
    }
  }

  return {
    REPORT_SCHEMA: REPORT_SCHEMA,
    DYSON_H8_SCENARIOS: DYSON_H8_SCENARIOS,
    computeStats: computeStats,
    classifyBackend: classifyBackend,
    measureColdShaderCompile: measureColdShaderCompile,
    runSingleSectorSubDataMicroBench: runSingleSectorSubDataMicroBench,
    runSuite: runSuite,
  };
});
