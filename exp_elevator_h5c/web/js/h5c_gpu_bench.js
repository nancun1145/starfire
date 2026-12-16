/**
 * Starfire Experiment H5c (04-H5c-GpuBenchAndCoast) — Real-Device Hardware GPU Benchmark Suite.
 *
 * UMD module exposing `window.H5cGpuBench` (browser) and `module.exports` (Node unit tests).
 *
 * Key engineering invariants:
 *   1. Honest Backend Classification (`classifyBackend`):
 *      - Strictly distinguishes `software_swiftshader`, `hardware_gpu`, and `unknown`.
 *      - Flags `hardwareGpuMeasured` / `realHardwareGpuTested` explicitly so software rasterizer
 *        timings are NEVER misreported as real hardware GPU measurements.
 *   2. Zero-Leak Cold Shader Compile & Link Timing (`measureColdShaderCompile`):
 *      - Compiles & links temporary shader/program objects (`planet_orbit_h5b`, `coast_plate_h5c`, ...)
 *        and deletes every temporary handle in `finally` (ZERO handle leaks).
 *      - Merges actual player boot compile/link timings captured during `H5cOrbitCoastPlayer.init()`.
 *   3. Dual-Methodology Steady-State Frame Benchmarks (`runSuite`) across all 4 tiers / 6 core scenarios:
 *      - Method A (`raf_continuous`): Real `requestAnimationFrame` inter-frame deltas (p50/p95/p99/mean/FPS)
 *        + optional `EXT_disjoint_timer_query_webgl2` (`TIME_ELAPSED_EXT`) async GPU timing (zero query leaks).
 *      - Method B (`readpixels_sync_h5b_matched`): Strict `1x1 gl.readPixels` barrier matching H5b's exact
 *        serial benchmark (`forceShadowRedraw=true`, `warmup=2`, `rounds=2`, `sampleFrames=5`) for
 *        apples-to-apples comparison on SwiftShader and hardware GPUs.
 *   4. Emits schema `"h5c_gpu_bench_report_v1"` with progressive first-valid-frame load waits,
 *      peak GPU handles, peak estimated VRAM, optional `disposeAndVerify()` leak audit, and explicit honestyNotes.
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H5cGpuBench = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var REPORT_SCHEMA = 'h5c_gpu_bench_report_v1';
  var REPORT_SCHEMA_VERSION = '1.0.0';

  // Software rasterizer signatures (checked FIRST so "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device ...))"
  // is ALWAYS classified as software_swiftshader, NEVER hardware_gpu!)
  var SOFTWARE_PATTERN =
    /swiftshader|llvmpipe|lavapipe|softpipe|mesa\s*software|microsoft\s*basic\s*render\s*driver|google\s*swiftshader|software\s*rasterizer|warp\s*software|subzero|virtualbox|vmware\s*svga/i;

  // Empty, masked, or generic-only renderer strings that do not disclose real GPU hardware
  var GENERIC_ONLY_PATTERN =
    /^(webgl(\s*2\.0)?|mozilla|webkit\s*webgl|angle|mesa|opengl|gpu|unknown|generic|null|undefined|n\/a|-)$/i;

  // Known real hardware GPU vendors, architectures, or non-software ANGLE hardware backends
  var HARDWARE_GPU_PATTERN =
    /nvidia|geforce|\brtx\b|\bgtx\b|quadro|tesla|tegra|amd|radeon|\bati\b|\brx\s*\d|vega|rdna|firepro|intel|iris|\buhd\b|hd\s*graphics|\barc\b|apple(\s*gpu|\s*m\d|\s*a\d|\s*silicon)?|qualcomm|adreno|\barm\b|mali|immortalis|powervr|imagination|vivante|videocore|broadcom|xclipse|angle\s*\([^)]*(metal|direct3d11|d3d11|direct3d9|vulkan|opengl)[^)]*\)/i;

  var CORE_SCENARIOS = Object.freeze([
    {
      id: 'tier0_coast_shot1',
      scenarioGroup: 1,
      label: 'Tier 0 Coast · Shot 1 Establishing',
      tier: 'tier0_coast',
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier0_coast',
        coastShot: 'coast_establishing',
        simulateMissingCoastUrl: false,
        simulateCoastHashMismatch: false,
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: false },
    },
    {
      id: 'tier1_global_u0',
      scenarioGroup: 2,
      label: 'Tier 1 Global L0 · u=0.0 Display',
      tier: 'tier1_global',
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier1_global',
        tier1U: 0.0,
        displayMode: 'display_enhanced',
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: false },
    },
    {
      id: 'tier2_approach_1800m',
      scenarioGroup: 3,
      label: 'Tier 2 Approach · D=1800 m Display',
      tier: 'tier2_approach',
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier2_approach',
        tier2Preset: 'key_1800m',
        displayMode: 'display_enhanced',
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: true },
    },
    {
      id: 'tier3_overview_t1p0',
      scenarioGroup: 4,
      label: 'Tier 3 Local Overview · t=1.0 s RingAuto w=0',
      tier: 'tier3_local',
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier3_local',
        camera: 'cam_scale_tracking_10s',
        tLocal: 1.0,
        ringStructMode: 'RingAuto',
        ringStructStrength: 1.0,
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: true, t: 1.0 },
    },
    {
      id: 'tier3_crossing_t4p8_ringOff',
      scenarioGroup: 5,
      pairedRole: 'baseline_ringOff',
      label: 'Tier 3 Crossing · t=4.8 s RingOff',
      tier: 'tier3_local',
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier3_local',
        camera: 'cam_scale_tracking_10s',
        tLocal: 4.8,
        ringStructMode: 'RingOff',
        ringStructStrength: 1.0,
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: true, t: 4.8 },
    },
    {
      id: 'tier3_crossing_t4p8_ringAuto',
      scenarioGroup: 5,
      pairedRole: 'treatment_ringAuto',
      label: 'Tier 3 Crossing · t=4.8 s RingAuto w=1.0',
      tier: 'tier3_local',
      waitForRingReady: true,
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier3_local',
        camera: 'cam_scale_tracking_10s',
        tLocal: 4.8,
        ringStructMode: 'RingAuto',
        ringStructStrength: 1.0,
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: true, t: 4.8 },
    },
    {
      id: 'tier3_docked_t9p6',
      scenarioGroup: 6,
      label: 'Tier 3 Docked Hold · t=9.6 s RingAuto',
      tier: 'tier3_local',
      waitForRingReady: true,
      setupPatch: {
        mode: 'manual_tier',
        demoPlaying: false,
        activeTier: 'tier3_local',
        camera: 'cam_scale_tracking_10s',
        tLocal: 9.6,
        ringStructMode: 'RingAuto',
        ringStructStrength: 1.0,
      },
      syncOpts: { advanceTime: false, forceShadowRedraw: true, t: 9.6 },
    },
  ]);

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  function percentile(sortedArr, p01) {
    if (!sortedArr || sortedArr.length === 0) return 0;
    if (sortedArr.length === 1) return sortedArr[0];
    var idx = p01 * (sortedArr.length - 1);
    var lo = Math.floor(idx);
    var hi = Math.min(sortedArr.length - 1, Math.ceil(idx));
    if (lo === hi) return sortedArr[lo];
    var frac = idx - lo;
    return sortedArr[lo] + (sortedArr[hi] - sortedArr[lo]) * frac;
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
    var sorted = clean.slice().sort(function (a, b) { return a - b; });
    var p50 = round3(percentile(sorted, 0.50));
    var p95 = round3(percentile(sorted, 0.95));
    var p99 = round3(percentile(sorted, 0.99));
    var mean = round3(sum / clean.length);
    var minV = round3(sorted[0]);
    var maxV = round3(sorted[sorted.length - 1]);
    return {
      count: clean.length,
      p50Ms: p50,
      medianMs: p50,
      p95Ms: p95,
      p99Ms: p99,
      meanMs: mean,
      minMs: minV,
      maxMs: maxV,
      estFpsP50: round2(1000.0 / Math.max(0.01, p50)),
      estFpsMean: round2(1000.0 / Math.max(0.01, mean)),
    };
  }

  /**
   * Pure classifier helper (unit-testable in Node without a WebGL2 context).
   */
  function classifyBackendFromStrings(vendorStr, rendererStr) {
    var vendor = String(vendorStr || '').trim();
    var renderer = String(rendererStr || '').trim();
    var combined = (vendor + ' ' + renderer).trim();

    if (!renderer && !vendor) {
      return {
        backendClass: 'unknown',
        isSoftwareBackend: false,
        hardwareGpuMeasured: false,
        classificationReason: 'Both vendor and renderer strings are empty or unavailable.',
      };
    }

    var swMatch = combined.match(SOFTWARE_PATTERN);
    if (swMatch) {
      return {
        backendClass: 'software_swiftshader',
        isSoftwareBackend: true,
        hardwareGpuMeasured: false,
        classificationReason: 'Matched software WebGL rasterizer signature ("' + swMatch[0] + '").',
      };
    }

    var isGenericRenderer = !renderer || GENERIC_ONLY_PATTERN.test(renderer);
    var isGenericVendor = !vendor || GENERIC_ONLY_PATTERN.test(vendor);
    var hwMatch = combined.match(HARDWARE_GPU_PATTERN);

    if (isGenericRenderer && (!hwMatch || isGenericVendor)) {
      return {
        backendClass: 'unknown',
        isSoftwareBackend: false,
        hardwareGpuMeasured: false,
        classificationReason: 'Renderer string is empty, masked, or generic-only ("' + (renderer || vendor) + '").',
      };
    }

    if (hwMatch) {
      return {
        backendClass: 'hardware_gpu',
        isSoftwareBackend: false,
        hardwareGpuMeasured: true,
        classificationReason: 'Matched hardware GPU vendor/renderer signature ("' + hwMatch[0] + '").',
      };
    }

    return {
      backendClass: 'unknown',
      isSoftwareBackend: false,
      hardwareGpuMeasured: false,
      classificationReason: 'Unrecognized GPU renderer string ("' + renderer + '"); conservatively classified as unknown.',
    };
  }

  /**
   * Automatic WebGL2 Backend & Device Environment Detection.
   */
  function classifyBackend(gl, canvas, overrideStrings) {
    var hasDebugRendererInfo = false;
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
          hasDebugRendererInfo = true;
          unmaskedVendor = String(gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || '');
          unmaskedRenderer = String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || '');
        }
      } catch (_) {}

      try {
        timerQuerySupported = Boolean(gl.getExtension('EXT_disjoint_timer_query_webgl2'));
      } catch (_) {
        timerQuerySupported = false;
      }
    }

    if (overrideStrings && typeof overrideStrings === 'object') {
      if (overrideStrings.unmaskedVendor !== undefined) unmaskedVendor = String(overrideStrings.unmaskedVendor || '');
      if (overrideStrings.unmaskedRenderer !== undefined) unmaskedRenderer = String(overrideStrings.unmaskedRenderer || '');
      if (overrideStrings.maskedVendor !== undefined) maskedVendor = String(overrideStrings.maskedVendor || '');
      if (overrideStrings.maskedRenderer !== undefined) maskedRenderer = String(overrideStrings.maskedRenderer || '');
    }

    var effectiveVendor = unmaskedVendor || maskedVendor;
    var effectiveRenderer = unmaskedRenderer || maskedRenderer;
    var cls = classifyBackendFromStrings(effectiveVendor, effectiveRenderer);

    var nav = (typeof navigator !== 'undefined' && navigator) ? navigator : null;
    var win = (typeof window !== 'undefined' && window) ? window : null;
    var dpr = (win && typeof win.devicePixelRatio === 'number' && isFinite(win.devicePixelRatio))
      ? win.devicePixelRatio
      : 1.0;
    var physW = (canvas && typeof canvas.width === 'number') ? canvas.width : 0;
    var physH = (canvas && typeof canvas.height === 'number') ? canvas.height : 0;
    var cssW = (canvas && typeof canvas.clientWidth === 'number' && canvas.clientWidth > 0)
      ? Math.round(canvas.clientWidth)
      : Math.round(physW / Math.max(dpr, 0.01));
    var cssH = (canvas && typeof canvas.clientHeight === 'number' && canvas.clientHeight > 0)
      ? Math.round(canvas.clientHeight)
      : Math.round(physH / Math.max(dpr, 0.01));

    return {
      backendClass: cls.backendClass,
      classificationReason: cls.classificationReason,
      isSoftwareBackend: cls.isSoftwareBackend,
      hardwareGpuMeasured: cls.hardwareGpuMeasured,
      hasDebugRendererInfo: hasDebugRendererInfo,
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
      canvasCssWidth: cssW,
      canvasCssHeight: cssH,
    };
  }

  /**
   * Cold Shader Compile & Link Timing on temporary shader/program objects.
   * Guarantees ZERO leaked WebGLShader or WebGLProgram handles via strict `finally` cleanup.
   * Merges captured player boot compile/link timings if supplied.
   */
  function measureColdShaderCompile(gl, sources, capturedBootTimings) {
    var list = [];
    if (Array.isArray(sources)) {
      list = sources.slice();
    } else if (sources && typeof sources === 'object') {
      var keys = Object.keys(sources);
      for (var k = 0; k < keys.length; k++) {
        var entry = sources[keys[k]];
        if (entry && entry.vertSrc && entry.fragSrc) {
          list.push({
            id: entry.id || keys[k],
            vertSrc: entry.vertSrc,
            fragSrc: entry.fragSrc,
          });
        }
      }
    }

    var coldResults = [];
    var coldTotalMs = 0;

    if (gl) {
      for (var i = 0; i < list.length; i++) {
        var item = list[i];
        if (!item || !item.vertSrc || !item.fragSrc) continue;

        var vs = null;
        var fs = null;
        var prog = null;
        var ok = false;
        var errorMsg = null;
        var compileVertMs = 0;
        var compileFragMs = 0;
        var linkMs = 0;
        var totalMs = 0;

        var tAll0 = performance.now();
        try {
          var tv0 = performance.now();
          vs = gl.createShader(gl.VERTEX_SHADER);
          gl.shaderSource(vs, item.vertSrc);
          gl.compileShader(vs);
          var vsOk = Boolean(gl.getShaderParameter(vs, gl.COMPILE_STATUS));
          compileVertMs = round3(performance.now() - tv0);
          if (!vsOk) {
            errorMsg = 'vert: ' + String(gl.getShaderInfoLog(vs) || 'compile error');
          }

          var tf0 = performance.now();
          fs = gl.createShader(gl.FRAGMENT_SHADER);
          gl.shaderSource(fs, item.fragSrc);
          gl.compileShader(fs);
          var fsOk = Boolean(gl.getShaderParameter(fs, gl.COMPILE_STATUS));
          compileFragMs = round3(performance.now() - tf0);
          if (!fsOk && !errorMsg) {
            errorMsg = 'frag: ' + String(gl.getShaderInfoLog(fs) || 'compile error');
          }

          if (vsOk && fsOk) {
            var tl0 = performance.now();
            prog = gl.createProgram();
            gl.attachShader(prog, vs);
            gl.attachShader(prog, fs);
            gl.linkProgram(prog);
            var linkOk = Boolean(gl.getProgramParameter(prog, gl.LINK_STATUS));
            linkMs = round3(performance.now() - tl0);
            if (!linkOk) {
              errorMsg = 'link: ' + String(gl.getProgramInfoLog(prog) || 'link error');
            } else {
              ok = true;
            }
          }
          totalMs = round3(performance.now() - tAll0);
        } catch (err) {
          errorMsg = String(err && err.message ? err.message : err);
          totalMs = round3(performance.now() - tAll0);
        } finally {
          if (vs) {
            try { gl.deleteShader(vs); } catch (_) {}
          }
          if (fs) {
            try { gl.deleteShader(fs); } catch (_) {}
          }
          if (prog) {
            try { gl.deleteProgram(prog); } catch (_) {}
          }
        }

        coldTotalMs += totalMs;
        coldResults.push({
          id: item.id || ('pipeline_' + i),
          ok: ok,
          error: errorMsg,
          compileVertMs: compileVertMs,
          compileFragMs: compileFragMs,
          linkMs: linkMs,
          shaderCompileMs: totalMs,
          vertChars: item.vertSrc.length,
          fragChars: item.fragSrc.length,
        });
      }
    }

    var bootPipelines = Array.isArray(capturedBootTimings)
      ? capturedBootTimings.map(function (b) {
        return {
          label: b.label,
          compileAndLinkMs: round3(b.compileAndLinkMs),
          atMs: round2(b.atMs),
          vertChars: b.vertChars || 0,
          fragChars: b.fragChars || 0,
        };
      })
      : [];

    var bootTotalMs = 0;
    for (var bIdx = 0; bIdx < bootPipelines.length; bIdx++) {
      bootTotalMs += bootPipelines[bIdx].compileAndLinkMs || 0;
    }

    return {
      coldRecompilePipelines: coldResults,
      coldRecompileTotalMs: round3(coldTotalMs),
      capturedPlayerBootPipelines: bootPipelines,
      capturedPlayerBootTotalMs: round3(bootTotalMs),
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

  function extractDrawsFromTelemetry(tel) {
    if (!tel) {
      return { total: 0, main: 0, globalShadow: 0, localShadow: 0, planet: 0, coast: 0 };
    }
    return {
      total: tel.drawCalls || 0,
      main: tel.mainDraws || 0,
      globalShadow: tel.globalShadowDraws || 0,
      localShadow: tel.localShadowDraws || 0,
      planet: tel.planetDraws || 0,
      coast: tel.coastDraws || 0,
    };
  }

  /**
   * Method A: Real `requestAnimationFrame` continuous inter-frame deltas
   * + optional `EXT_disjoint_timer_query_webgl2` (`TIME_ELAPSED_EXT`) GPU timestamp query.
   */
  async function measureRafContinuous(player, opts) {
    var gl = player.gl;
    var o = opts || {};
    var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
    var frames = (typeof o.rafFrames === 'number' && o.rafFrames >= 2) ? Math.floor(o.rafFrames) : 12;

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
      // Clear any sticky disjoint flag before beginning timed frames
      if (extTimer) {
        try { gl.getParameter(extTimer.GPU_DISJOINT_EXT); } catch (_) {}
      }

      // Warmup frames (not recorded)
      var prevTs = await nextRaf();
      for (var w = 0; w < warmup; w++) {
        lastTel = player.renderNow();
        prevTs = await nextRaf();
      }

      // Measured continuous rAF frames
      for (var i = 0; i < frames; i++) {
        var q = null;
        if (extTimer) {
          try {
            q = gl.createQuery();
            gl.beginQuery(extTimer.TIME_ELAPSED_EXT, q);
          } catch (_) {
            if (q) {
              try { gl.deleteQuery(q); } catch (__) {}
              q = null;
            }
          }
        }

        var c0 = performance.now();
        lastTel = player.renderNow();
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
        var deltaMs = Math.max(0.0, ts - prevTs);
        rafDeltasMs.push(round3(deltaMs));
        prevTs = ts;
      }

      // Harvest EXT_disjoint_timer_query_webgl2 results asynchronously (bounded wait)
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
          try {
            disjointNow = Boolean(gl.getParameter(extTimer.GPU_DISJOINT_EXT));
          } catch (_) {}
          if (disjointNow) disjointDetected = true;

          for (var qi = 0; qi < pending.length; qi++) {
            var qObj = pending[qi];
            var avail = false;
            try {
              avail = Boolean(gl.getQueryParameter(qObj, gl.QUERY_RESULT_AVAILABLE));
            } catch (_) {
              avail = false;
            }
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

        var gpuStats = computeStats(gpuSamplesMs);
        gpuTimerQuery = {
          supported: true,
          queryCountIssued: timerQueries.length,
          availableCount: gpuSamplesMs.length,
          disjointDetected: disjointDetected,
          gpuP50Ms: gpuSamplesMs.length > 0 ? gpuStats.p50Ms : null,
          gpuP95Ms: gpuSamplesMs.length > 0 ? gpuStats.p95Ms : null,
          gpuMeanMs: gpuSamplesMs.length > 0 ? gpuStats.meanMs : null,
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
        draws: extractDrawsFromTelemetry(lastTel),
        gpuTimerQuery: gpuTimerQuery,
      };
    } finally {
      // Strictly delete EVERY WebGLQuery handle (zero leaks guaranteed)
      for (var dq = 0; dq < timerQueries.length; dq++) {
        try { gl.deleteQuery(timerQueries[dq]); } catch (_) {}
      }
      timerQueries.length = 0;
    }
  }

  /**
   * Method B: Strict `1x1 gl.readPixels` synchronous GPU-barrier benchmark matching H5b.
   * Defaults: `forceShadowRedraw = true`, `warmup = 2`, `rounds = 2`, `sampleFrames = 5`.
   */
  function measureReadPixelsSyncH5bMatched(player, scenario, opts) {
    var o = opts || {};
    var warmup = (typeof o.syncWarmup === 'number' && o.syncWarmup >= 0) ? Math.floor(o.syncWarmup) : 2;
    var rounds = (typeof o.syncRounds === 'number' && o.syncRounds >= 1) ? Math.floor(o.syncRounds) : 2;
    var sampleFrames = (typeof o.syncFrames === 'number' && o.syncFrames >= 1) ? Math.floor(o.syncFrames) : 5;
    var forceShadowRedraw = (scenario && scenario.syncOpts && scenario.syncOpts.forceShadowRedraw !== undefined)
      ? Boolean(scenario.syncOpts.forceShadowRedraw)
      : true;

    var allSamplesMs = [];
    var roundMediansMs = [];
    var lastRes = null;

    for (var r = 0; r < rounds; r++) {
      var benchOpts = Object.assign({}, (scenario && scenario.syncOpts) || {}, {
        warmupFrames: warmup,
        sampleFrames: sampleFrames,
        advanceTime: false,
        forceShadowRedraw: forceShadowRedraw,
      });
      var res = player.benchmarkSync(benchOpts);
      lastRes = res;
      if (res && Array.isArray(res.samplesMs)) {
        for (var i = 0; i < res.samplesMs.length; i++) {
          allSamplesMs.push(res.samplesMs[i]);
        }
      }
      if (res && typeof res.medianMs === 'number') {
        roundMediansMs.push(round3(res.medianMs));
      }
    }

    var stats = computeStats(allSamplesMs);
    return {
      method: 'readpixels_sync_h5b_matched',
      syncMethod: '1x1 gl.readPixels barrier',
      forceShadowRedraw: forceShadowRedraw,
      warmupFrames: warmup,
      rounds: rounds,
      sampleFramesPerRound: sampleFrames,
      totalSampleFrames: allSamplesMs.length,
      p50Ms: stats.p50Ms,
      medianMs: stats.p50Ms,
      p95Ms: stats.p95Ms,
      p99Ms: stats.p99Ms,
      meanMs: stats.meanMs,
      minMs: stats.minMs,
      maxMs: stats.maxMs,
      estFpsP50: stats.estFpsP50,
      roundMediansMs: roundMediansMs,
      samplesMs: allSamplesMs,
      draws: lastRes
        ? {
          total: round2(lastRes.avgTotalDraws || 0),
          main: round2(lastRes.avgMainDraws || 0),
          globalShadow: round2(lastRes.avgGlobalShadowDraws || 0),
          localShadow: round2(lastRes.avgLocalShadowDraws || 0),
          planet: (player.lastFrameTelemetry && player.lastFrameTelemetry.planetDraws) || 0,
          coast: (player.lastFrameTelemetry && player.lastFrameTelemetry.coastDraws) || 0,
        }
        : extractDrawsFromTelemetry(player.lastFrameTelemetry),
    };
  }

  function snapshotPlayerState(player) {
    var h5b = player.h5bState || {};
    var h5c = player.h5cState || {};
    var st = player.state || {};
    return {
      mode: h5b.mode || 'manual_tier',
      activeTier: h5b.activeTier || 'tier1_global',
      coastShot: h5c.coastShot || 'coast_establishing',
      tier1U: typeof h5b.tier1U === 'number' ? h5b.tier1U : 0.0,
      tier2U: typeof h5b.tier2U === 'number' ? h5b.tier2U : 0.345,
      tier2Preset: h5b.tier2Preset || 'key_1800m',
      demoT: typeof h5b.demoT === 'number' ? h5b.demoT : 0.0,
      demoPlaying: Boolean(h5b.demoPlaying),
      transportPlaying: Boolean(h5b.transportPlaying),
      displayMode: h5b.displayMode || 'display_enhanced',
      tLocal: typeof st.t === 'number' ? st.t : 0.0,
      camera: st.camera || 'cam_scale_tracking_10s',
      ringStructMode: st.ringStructMode || 'RingAuto',
      ringStructStrength: typeof st.ringStructStrength === 'number' ? st.ringStructStrength : 1.0,
      simulateMissingCoastUrl: Boolean(h5c.simulateMissingCoastUrl),
      simulateCoastHashMismatch: Boolean(h5c.simulateCoastHashMismatch),
    };
  }

  function buildHonestyNotes(env, rafFrames, syncRounds, syncFrames) {
    var notes = [];
    if (env.backendClass === 'hardware_gpu') {
      notes.push(
        'REAL HARDWARE GPU MEASURED: WebGL2 renderer "' + env.effectiveRenderer +
        '" was classified as hardware_gpu (realHardwareGpuTested=true).'
      );
    } else if (env.backendClass === 'software_swiftshader') {
      notes.push(
        'SOFTWARE RASTERIZER WARNING: WebGL2 renderer "' + env.effectiveRenderer +
        '" is a CPU software rasterizer (software_swiftshader, realHardwareGpuTested=false). ' +
        'Frame times reflect CPU emulation and MUST NOT be reported as real hardware GPU performance.'
      );
    } else {
      notes.push(
        'UNKNOWN BACKEND WARNING: WebGL2 renderer string was masked/generic/unrecognized ' +
        '(backendClass=unknown, realHardwareGpuTested=false). Verify hardware GPU manually on host.'
      );
    }

    notes.push(
      'METHODOLOGY SEPARATION — Method A (raf_continuous, ' + rafFrames +
      ' frames): measures real requestAnimationFrame inter-frame cadence (compositor/vsync paced on real displays; reflects interactive smoothness).'
    );
    notes.push(
      'METHODOLOGY SEPARATION — Method B (readpixels_sync_h5b_matched, ' + syncRounds + 'x' + syncFrames +
      ' frames, forceShadowRedraw=true): injects a synchronous 1x1 gl.readPixels pipeline flush after every frame to match H5b serial benchmarks apples-to-apples; on real GPUs this stall adds readback overhead not present in rAF playback.'
    );
    if (env.timerQuerySupported) {
      notes.push(
        'GPU TIMER QUERY: EXT_disjoint_timer_query_webgl2 (TIME_ELAPSED_EXT) is supported and reported alongside Method A for asynchronous GPU execution timing (disjoint frames excluded).'
      );
    } else {
      notes.push(
        'GPU TIMER QUERY: EXT_disjoint_timer_query_webgl2 is NOT exposed by this driver/browser; Method A reports rAF wall-clock inter-frame cadence and CPU submission time separately.'
      );
    }
    notes.push(
      'TIER 0 COAST ASSET GRADE: Tier 0 Coast renders swappable H6 unmarked 720p plate placeholders via h5c_gpu_coast_spec.json / setCoastAssetPack(), ready for zero-code swap to H6b art-polish assets.'
    );
    return notes;
  }

  /**
   * Run the full 4-tier, 6-core-scenario dual-methodology benchmark suite.
   */
  async function runSuite(player, opts) {
    if (!player || !player.ready || player.disposed) {
      throw new Error('H5cGpuBench.runSuite: player must be initialized and not disposed');
    }

    var o = opts || {};
    var onProgress = (typeof o.onProgress === 'function') ? o.onProgress : null;
    var gl = player.gl;
    var canvas = player.canvas;
    var suiteStartMs = performance.now();

    // 1. Environment & backend classification
    var env = classifyBackend(gl, canvas);
    var defaultRafFrames = env.backendClass === 'hardware_gpu'
      ? 24
      : (env.backendClass === 'software_swiftshader' ? 6 : 12);

    var urlBenchFrames = null;
    if (typeof window !== 'undefined' && window.location && window.location.search) {
      try {
        var qs = new URLSearchParams(window.location.search);
        var rawBf = parseInt(qs.get('benchFrames') || '', 10);
        if (isFinite(rawBf) && rawBf >= 2) urlBenchFrames = rawBf;
      } catch (_) {}
    }

    var rafFrames = (typeof o.rafFrames === 'number' && isFinite(o.rafFrames) && o.rafFrames >= 2)
      ? Math.floor(o.rafFrames)
      : (urlBenchFrames || defaultRafFrames);
    var rafWarmup = (typeof o.rafWarmup === 'number' && isFinite(o.rafWarmup) && o.rafWarmup >= 0)
      ? Math.floor(o.rafWarmup)
      : 2;
    var syncWarmup = (typeof o.syncWarmup === 'number' && isFinite(o.syncWarmup) && o.syncWarmup >= 0)
      ? Math.floor(o.syncWarmup)
      : 2;
    var syncRounds = (typeof o.syncRounds === 'number' && isFinite(o.syncRounds) && o.syncRounds >= 1)
      ? Math.floor(o.syncRounds)
      : 2;
    var syncFrames = (typeof o.syncFrames === 'number' && isFinite(o.syncFrames) && o.syncFrames >= 1)
      ? Math.floor(o.syncFrames)
      : 5;

    // Preserve pre-bench state so live viewer can be restored cleanly
    var savedState = snapshotPlayerState(player);
    if (typeof player.pauseDemo === 'function') player.pauseDemo();
    if (typeof player.pauseTransport === 'function') player.pauseTransport();

    if (onProgress) {
      onProgress({ phase: 'shader_compile', step: 0, totalSteps: CORE_SCENARIOS.length + 1, label: 'Cold Shader Compile & Link' });
    }

    // 2. Cold shader compile & link timing (key pipelines + merged captured boot timings)
    var shaderSources = (typeof player.getKeyShaderSources === 'function')
      ? player.getKeyShaderSources()
      : [];
    var bootTimings = (typeof player.getShaderCompileTimings === 'function')
      ? player.getShaderCompileTimings()
      : [];
    var shaderCompile = measureColdShaderCompile(gl, shaderSources, bootTimings);

    // 3. Run all 6 core scenarios (7 scenario entries including paired RingOff vs RingAuto)
    var scenariosOut = [];
    var scenariosById = {};
    var peakGpuHandles = 0;
    var peakEstimatedVramBytes = 0;
    var perTierHandleSnapshots = {};

    function recordResourceSnapshot(tag) {
      var gh = player.getGpuHandleStats();
      if (!gh) return;
      if (gh.totalHandles > peakGpuHandles) peakGpuHandles = gh.totalHandles;
      if (gh.totalGpuBytes > peakEstimatedVramBytes) peakEstimatedVramBytes = gh.totalGpuBytes;
      perTierHandleSnapshots[tag] = {
        totalHandles: gh.totalHandles,
        vaos: gh.vaos,
        buffers: gh.buffers,
        textures: gh.textures,
        programs: gh.programs,
        framebuffers: gh.framebuffers,
        livePrototypes: gh.livePrototypes,
        coastTexHandles: gh.coastTexHandles || 0,
        totalGpuBytes: gh.totalGpuBytes,
      };
    }

    recordResourceSnapshot('pre_suite_' + (player.h5bState ? player.h5bState.activeTier : 'tier1_global'));

    for (var sIdx = 0; sIdx < CORE_SCENARIOS.length; sIdx++) {
      var sc = CORE_SCENARIOS[sIdx];
      if (onProgress) {
        onProgress({
          phase: 'scenario',
          step: sIdx + 1,
          totalSteps: CORE_SCENARIOS.length + 1,
          scenarioId: sc.id,
          label: sc.label,
        });
      }

      var navT0 = performance.now();
      if (typeof player.setH5cState === 'function') {
        await player.setH5cState(sc.setupPatch);
      } else {
        await player.setH5bState(sc.setupPatch);
      }
      if (sc.waitForRingReady && typeof player.waitForRingStructReady === 'function') {
        await player.waitForRingStructReady(10000);
      }
      var telAfterSetup = player.renderNow();
      var setupAndFirstFrameMs = round3(performance.now() - navT0);

      recordResourceSnapshot(sc.id);

      // Method A: Continuous rAF (+ optional EXT_disjoint_timer_query_webgl2)
      var rafRes = await measureRafContinuous(player, {
        warmup: rafWarmup,
        rafFrames: rafFrames,
      });

      // Method B: H5b-matched 1x1 readPixels barrier
      var syncRes = measureReadPixelsSyncH5bMatched(player, sc, {
        syncWarmup: syncWarmup,
        syncRounds: syncRounds,
        syncFrames: syncFrames,
      });

      var ringAudit = (typeof player.getRingStructAudit === 'function') ? player.getRingStructAudit() : null;
      var ring0Row = null;
      if (ringAudit && Array.isArray(ringAudit.perRingTable)) {
        for (var ri = 0; ri < ringAudit.perRingTable.length; ri++) {
          if (ringAudit.perRingTable[ri].id === 'ring_0') {
            ring0Row = ringAudit.perRingTable[ri];
            break;
          }
        }
      }

      var record = {
        id: sc.id,
        scenarioGroup: sc.scenarioGroup,
        label: sc.label,
        tier: sc.tier,
        setupAndFirstFrameMs: setupAndFirstFrameMs,
        raf_continuous: rafRes,
        readpixels_sync_h5b_matched: syncRes,
        telemetrySummary: {
          activeTier: telAfterSetup ? telAfterSetup.activeTier : sc.tier,
          camera: telAfterSetup ? telAfterSetup.camera : null,
          tLocal: telAfterSetup ? telAfterSetup.t : 0,
          displayMode: telAfterSetup ? telAfterSetup.displayMode : null,
          ringStructMode: telAfterSetup ? telAfterSetup.ringStructMode : null,
          ringStructReady: telAfterSetup ? Boolean(telAfterSetup.ringStructReady) : false,
          ring0EffectiveWeight: ring0Row ? round3(ring0Row.effectiveWeight) : 0,
          coastStatus: telAfterSetup ? (telAfterSetup.coastStatus || null) : null,
          coastFallbackActive: telAfterSetup ? Boolean(telAfterSetup.coastFallbackActive) : false,
          drawCalls: telAfterSetup ? telAfterSetup.drawCalls : 0,
          triangles: telAfterSetup ? telAfterSetup.triangles : 0,
        },
      };

      scenariosOut.push(record);
      scenariosById[sc.id] = record;
    }

    // 4. Compute paired delta for Scenario 5 (t=4.8 s RingOff vs RingAuto w=1.0)
    var scOff = scenariosById.tier3_crossing_t4p8_ringOff || null;
    var scAuto = scenariosById.tier3_crossing_t4p8_ringAuto || null;
    var pairedRingAutoDelta = null;
    if (scOff && scAuto) {
      var rafOffP50 = scOff.raf_continuous.p50Ms;
      var rafAutoP50 = scAuto.raf_continuous.p50Ms;
      var rafDeltaP50Ms = round3(rafAutoP50 - rafOffP50);
      var rafDeltaP50Pct = rafOffP50 > 0 ? round2((rafDeltaP50Ms / rafOffP50) * 100.0) : 0;

      var rafOffMean = scOff.raf_continuous.meanMs;
      var rafAutoMean = scAuto.raf_continuous.meanMs;
      var rafDeltaMeanMs = round3(rafAutoMean - rafOffMean);
      var rafDeltaMeanPct = rafOffMean > 0 ? round2((rafDeltaMeanMs / rafOffMean) * 100.0) : 0;

      var syncOffP50 = scOff.readpixels_sync_h5b_matched.p50Ms;
      var syncAutoP50 = scAuto.readpixels_sync_h5b_matched.p50Ms;
      var syncDeltaP50Ms = round3(syncAutoP50 - syncOffP50);
      var syncDeltaP50Pct = syncOffP50 > 0 ? round2((syncDeltaP50Ms / syncOffP50) * 100.0) : 0;

      var syncOffMean = scOff.readpixels_sync_h5b_matched.meanMs;
      var syncAutoMean = scAuto.readpixels_sync_h5b_matched.meanMs;
      var syncDeltaMeanMs = round3(syncAutoMean - syncOffMean);
      var syncDeltaMeanPct = syncOffMean > 0 ? round2((syncDeltaMeanMs / syncOffMean) * 100.0) : 0;

      var gpuDeltaMs = null;
      var gpuDeltaPct = null;
      if (
        scOff.raf_continuous.gpuTimerQuery &&
        scOff.raf_continuous.gpuTimerQuery.supported &&
        typeof scOff.raf_continuous.gpuTimerQuery.gpuP50Ms === 'number' &&
        scAuto.raf_continuous.gpuTimerQuery &&
        scAuto.raf_continuous.gpuTimerQuery.supported &&
        typeof scAuto.raf_continuous.gpuTimerQuery.gpuP50Ms === 'number'
      ) {
        gpuDeltaMs = round3(scAuto.raf_continuous.gpuTimerQuery.gpuP50Ms - scOff.raf_continuous.gpuTimerQuery.gpuP50Ms);
        gpuDeltaPct = scOff.raf_continuous.gpuTimerQuery.gpuP50Ms > 0
          ? round2((gpuDeltaMs / scOff.raf_continuous.gpuTimerQuery.gpuP50Ms) * 100.0)
          : 0;
      }

      pairedRingAutoDelta = {
        baselineId: scOff.id,
        treatmentId: scAuto.id,
        ring0WeightOff: scOff.telemetrySummary.ring0EffectiveWeight,
        ring0WeightAuto: scAuto.telemetrySummary.ring0EffectiveWeight,
        raf_continuous: {
          ringOffP50Ms: rafOffP50,
          ringAutoP50Ms: rafAutoP50,
          deltaP50Ms: rafDeltaP50Ms,
          deltaP50Pct: rafDeltaP50Pct,
          ringOffMeanMs: rafOffMean,
          ringAutoMeanMs: rafAutoMean,
          deltaMeanMs: rafDeltaMeanMs,
          deltaMeanPct: rafDeltaMeanPct,
          gpuTimerDeltaP50Ms: gpuDeltaMs,
          gpuTimerDeltaP50Pct: gpuDeltaPct,
        },
        readpixels_sync_h5b_matched: {
          ringOffP50Ms: syncOffP50,
          ringAutoP50Ms: syncAutoP50,
          deltaP50Ms: syncDeltaP50Ms,
          deltaP50Pct: syncDeltaP50Pct,
          ringOffMeanMs: syncOffMean,
          ringAutoMeanMs: syncAutoMean,
          deltaMeanMs: syncDeltaMeanMs,
          deltaMeanPct: syncDeltaMeanPct,
        },
      };
    }

    // 5. Progressive first-valid-frame load report & resource peaks
    var loadRep = (typeof player.getLoadingReport === 'function') ? player.getLoadingReport() : null;
    var progressiveLoading = loadRep
      ? {
        initialBootDownloadBytes: loadRep.initialBootDownloadBytes || 0,
        coastDownloadBytes: loadRep.coastDownloadBytes || 0,
        orbitalGlbDownloadBytes: loadRep.orbitalGlbDownloadBytes || 0,
        totalDownloadBytes: loadRep.totalDownloadBytes || 0,
        totalVramBytes: loadRep.totalVramBytes || 0,
        loadedStages: loadRep.loadedStages || {},
        firstValidFrameWaitsMs: loadRep.firstValidFrameWaitsMs || {},
        stageUploadMs: {
          tier0_coast: (loadRep.stages && loadRep.stages.tier0_coast && loadRep.stages.tier0_coast.uploadMs) || 0,
          tier1_global: (loadRep.stages && loadRep.stages.tier1_global && loadRep.stages.tier1_global.uploadMs) || 0,
          tier2_approach: (loadRep.stages && loadRep.stages.tier2_approach && loadRep.stages.tier2_approach.uploadMs) || 0,
          tier3_local: (loadRep.stages && loadRep.stages.tier3_local && loadRep.stages.tier3_local.uploadMs) || 0,
        },
      }
      : null;

    // 6. Lifecycle: optional dispose audit OR restore live session cleanly
    var lifecycle = null;
    if (o.includeDisposeAudit === true) {
      var disposeRes = player.disposeAndVerify();
      lifecycle = {
        status: disposeRes.zeroLeak ? 'disposed_zero_leak' : 'disposed_leak_detected',
        performed: true,
        totalRemainingHandles: disposeRes.totalRemainingHandles,
        activeRafCount: disposeRes.activeRafCount,
        zeroLeak: Boolean(disposeRes.zeroLeak),
        remainingHandles: disposeRes.remainingHandles,
        beforeHandles: disposeRes.before ? disposeRes.before.totalHandles : null,
        afterHandles: disposeRes.after ? disposeRes.after.totalHandles : null,
      };
    } else {
      // Restore pre-benchmark viewer state cleanly without breaking the live session
      try {
        if (typeof player.setH5cState === 'function') {
          await player.setH5cState({
            mode: savedState.mode,
            activeTier: savedState.activeTier,
            coastShot: savedState.coastShot,
            tier1U: savedState.tier1U,
            tier2U: savedState.tier2U,
            tier2Preset: savedState.tier2Preset,
            displayMode: savedState.displayMode,
            tLocal: savedState.tLocal,
            camera: savedState.camera,
            ringStructMode: savedState.ringStructMode,
            ringStructStrength: savedState.ringStructStrength,
            simulateMissingCoastUrl: savedState.simulateMissingCoastUrl,
            simulateCoastHashMismatch: savedState.simulateCoastHashMismatch,
            demoPlaying: savedState.demoPlaying,
            transportPlaying: savedState.transportPlaying,
          });
        }
      } catch (_) {}
      lifecycle = {
        status: 'live_session_not_disposed',
        performed: false,
        note: 'Live viewer retained active after benchmark; pass includeDisposeAudit=true or invoke disposeAndVerify() to verify zero-leak disposal.',
      };
    }

    var totalSuiteWallMs = round2(performance.now() - suiteStartMs);

    var frameIntervalsRaf = scenariosOut.map(function (rec) {
      var r = rec.raf_continuous;
      return {
        scenarioId: rec.id,
        scenarioGroup: rec.scenarioGroup,
        label: rec.label,
        tier: rec.tier,
        p50Ms: r.p50Ms,
        p95Ms: r.p95Ms,
        p99Ms: r.p99Ms,
        meanMs: r.meanMs,
        minMs: r.minMs,
        maxMs: r.maxMs,
        estFpsP50: r.estFpsP50,
        cpuRenderP50Ms: r.cpuRenderP50Ms,
        samplesMs: r.samplesMs,
        draws: r.draws,
        totalDraws: r.draws ? r.draws.total : 0,
        mainDraws: r.draws ? r.draws.main : 0,
        globalShadowDraws: r.draws ? r.draws.globalShadow : 0,
        localShadowDraws: r.draws ? r.draws.localShadow : 0,
        ring0EffectiveWeight: rec.telemetrySummary ? rec.telemetrySummary.ring0EffectiveWeight : 0,
        gpuTimerQuery: r.gpuTimerQuery,
      };
    });

    var frameIntervalsSync = scenariosOut.map(function (rec) {
      var s = rec.readpixels_sync_h5b_matched;
      return {
        scenarioId: rec.id,
        scenarioGroup: rec.scenarioGroup,
        label: rec.label,
        tier: rec.tier,
        p50Ms: s.p50Ms,
        medianMs: s.medianMs,
        p95Ms: s.p95Ms,
        p99Ms: s.p99Ms,
        meanMs: s.meanMs,
        minMs: s.minMs,
        maxMs: s.maxMs,
        estFpsP50: s.estFpsP50,
        roundMediansMs: s.roundMediansMs,
        samplesMs: s.samplesMs,
        forceShadowRedraw: s.forceShadowRedraw,
        rounds: s.rounds,
        sampleFramesPerRound: s.sampleFramesPerRound,
        draws: s.draws,
        totalDraws: s.draws ? s.draws.total : 0,
        mainDraws: s.draws ? s.draws.main : 0,
        globalShadowDraws: s.draws ? s.draws.globalShadow : 0,
        localShadowDraws: s.draws ? s.draws.localShadow : 0,
        ring0EffectiveWeight: rec.telemetrySummary ? rec.telemetrySummary.ring0EffectiveWeight : 0,
      };
    });

    var totalCompileLinkMs = round3(
      (shaderCompile.coldRecompileTotalMs || 0) + (shaderCompile.capturedPlayerBootTotalMs || 0)
    );

    var shaderCompileMs = {
      totalCompileLinkMs: totalCompileLinkMs,
      coldRecompileTotalMs: shaderCompile.coldRecompileTotalMs,
      capturedPlayerBootTotalMs: shaderCompile.capturedPlayerBootTotalMs,
      coldRecompilePipelines: shaderCompile.coldRecompilePipelines,
      capturedPlayerBootPipelines: shaderCompile.capturedPlayerBootPipelines,
      zeroTempHandleLeak: shaderCompile.zeroTempHandleLeak,
    };

    var progressiveLoadWaitsMs = {
      ...(progressiveLoading ? progressiveLoading.firstValidFrameWaitsMs : {}),
      stageUploadMs: progressiveLoading ? progressiveLoading.stageUploadMs : {},
      initialBootDownloadBytes: progressiveLoading ? progressiveLoading.initialBootDownloadBytes : 0,
      coastDownloadBytes: progressiveLoading ? progressiveLoading.coastDownloadBytes : 0,
      orbitalGlbDownloadBytes: progressiveLoading ? progressiveLoading.orbitalGlbDownloadBytes : 0,
      totalDownloadBytes: progressiveLoading ? progressiveLoading.totalDownloadBytes : 0,
    };

    var resourcePeaks = {
      peakGpuHandles: peakGpuHandles,
      peakEstimatedVramBytes: peakEstimatedVramBytes,
      peakEstimatedVramMb: round2(peakEstimatedVramBytes / (1024 * 1024)),
      perTierHandleSnapshots: perTierHandleSnapshots,
    };

    var report = {
      schema: REPORT_SCHEMA,
      schemaVersion: REPORT_SCHEMA,
      formatVersion: REPORT_SCHEMA_VERSION,
      generatedAtIso: new Date().toISOString(),
      totalSuiteWallMs: totalSuiteWallMs,
      realHardwareGpuTested: (env.backendClass === 'hardware_gpu'),
      backendClassification: {
        backendClass: env.backendClass,
        classificationReason: env.classificationReason,
        isSoftwareBackend: env.isSoftwareBackend,
        hardwareGpuMeasured: env.hardwareGpuMeasured,
        unmaskedVendor: env.unmaskedVendor,
        unmaskedRenderer: env.unmaskedRenderer,
        effectiveVendor: env.effectiveVendor,
        effectiveRenderer: env.effectiveRenderer,
        timerQuerySupported: env.timerQuerySupported,
        devicePixelRatio: env.devicePixelRatio,
        canvasPhysicalPx: env.canvasPhysicalPx,
        hardwareConcurrency: env.hardwareConcurrency,
        userAgent: env.userAgent,
      },
      environment: env,
      benchmarkConfig: {
        rafWarmup: rafWarmup,
        rafFrames: rafFrames,
        syncWarmup: syncWarmup,
        syncRounds: syncRounds,
        syncFramesPerRound: syncFrames,
        includeDisposeAudit: Boolean(o.includeDisposeAudit),
      },
      shaderCompileMs: shaderCompileMs,
      shaderCompile: shaderCompile,
      frameIntervals_raf_continuous: frameIntervalsRaf,
      frameIntervals_readpixels_sync_h5b_matched: frameIntervalsSync,
      scenarios: scenariosOut,
      scenariosById: scenariosById,
      pairedRingAutoDelta: pairedRingAutoDelta,
      progressiveLoadWaitsMs: progressiveLoadWaitsMs,
      progressiveLoading: progressiveLoading,
      vramAndHandleLifecycle: {
        ...resourcePeaks,
        lifecycle: lifecycle,
      },
      resourcePeaks: resourcePeaks,
      lifecycle: lifecycle,
      honestyNotes: buildHonestyNotes(env, rafFrames, syncRounds, syncFrames),
    };

    if (onProgress) {
      onProgress({
        phase: 'complete',
        step: CORE_SCENARIOS.length + 1,
        totalSteps: CORE_SCENARIOS.length + 1,
        label: 'Benchmark Complete',
        report: report,
      });
    }

    return report;
  }

  return {
    REPORT_SCHEMA: REPORT_SCHEMA,
    REPORT_SCHEMA_VERSION: REPORT_SCHEMA_VERSION,
    CORE_SCENARIOS: CORE_SCENARIOS,
    computeStats: computeStats,
    classifyBackendFromStrings: classifyBackendFromStrings,
    classifyBackend: classifyBackend,
    measureColdShaderCompile: measureColdShaderCompile,
    runSuite: runSuite,
  };
});
