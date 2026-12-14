/**
 * Starfire-I Orbital Station (Experiment H2A)
 * Interactive Workbench Controller & Deterministic QA Harness (`window.__h2aLab`).
 */
(function (global) {
  'use strict';

  const LOOP_DURATION_S = 10.0;
  let consoleErrors = 0;
  const consoleErrorLog = [];
  const origErr = console.error ? console.error.bind(console) : null;
  if (origErr) {
    console.error = function () {
      consoleErrors++;
      try { consoleErrorLog.push(Array.prototype.slice.call(arguments).map(String).join(' ')); } catch (_) {}
      return origErr.apply(console, arguments);
    };
  }
  window.addEventListener('error', (e) => {
    consoleErrors++;
    consoleErrorLog.push(e && e.message ? String(e.message) : 'window.error');
  });
  window.addEventListener('unhandledrejection', (e) => {
    consoleErrors++;
    consoleErrorLog.push(e && e.reason ? String(e.reason) : 'unhandledrejection');
  });

  const BASELINE_STATE = {
    compareMode: 'h2a',        // 'h2a' | 'h1' | 'split'
    cameraId: 'camera_A',
    inspectView: 'spec',
    sunPreset: 'sun_default',
    habitat: 'land',
    cargoInstalled: false,
    shaderMode: 'f3',
    f3Mode: 0,
    strokeStrength: 0.90,
    strokeScale: 0.026,
    normalStrength: 1.35,
    diagMode: 0,
    legacyH1Mode: false,
    ringMode: 'full',
    cowlMode: 'cowl_v1',
    fixedOnly: false,
    forceShuttleOpaque: false,
    hideShuttle: false,
    bugCamBWrongLight: false,
    exposure: 1.00,
    playing: true,
    timeSec: 3.5,
    width: 1280,
    height: 720,
    hudHidden: false,
    cleanCapture: false,
  };

  const state = Object.assign({}, BASELINE_STATE);
  let renderer = null;
  let rafId = null;
  let lastTickMs = 0;
  let ready = false;
  let mounted = false;
  let h1IframeLoaded = false;

  const dom = {};

  function cacheDom() {
    dom.canvas = document.getElementById('h2a-canvas');
    dom.paneH1 = document.getElementById('pane-h1');
    dom.paneH2A = document.getElementById('pane-h2a');
    dom.h1Frame = document.getElementById('h1-frame');
    dom.h2aPaneTag = document.getElementById('h2a-pane-tag');
    dom.drawer = document.getElementById('drawer');
    dom.badgeMode = document.getElementById('badge-mode');
    dom.badgeWarn = document.getElementById('badge-warn');
    dom.telRes = document.getElementById('tel-res');
    dom.telTime = document.getElementById('tel-time');
    dom.telAngle = document.getElementById('tel-angle');
    dom.telDraw = document.getElementById('tel-draw');
    dom.telRaf = document.getElementById('tel-raf');
    dom.metricsOut = document.getElementById('metrics-out');
    dom.selInspect = document.getElementById('sel-inspect');
    dom.rngStroke = document.getElementById('rng-stroke');
    dom.lblStroke = document.getElementById('lbl-stroke');
    dom.rngTime = document.getElementById('rng-time');
    dom.lblTime = document.getElementById('lbl-time');
    dom.btnPlay = document.getElementById('btn-play');
    dom.chkLegacyH1 = document.getElementById('chk-legacy-h1');
    dom.chkFixedOnly = document.getElementById('chk-fixed-only');
    dom.chkForceOpaque = document.getElementById('chk-force-opaque');
    dom.chkBugCamB = document.getElementById('chk-bug-camb');
    dom.fileCowl = document.getElementById('file-cowl-input');
    dom.btnRes720 = document.getElementById('btn-res-720');
    dom.btnRes1080 = document.getElementById('btn-res-1080');
  }

  function applyQueryParams() {
    const q = new URLSearchParams(window.location.search);
    if (q.get('hud') === '0') {
      state.hudHidden = true;
      state.cleanCapture = true;
    }
    if (q.get('paused') === '1') state.playing = false;
    if (q.has('t')) {
      const tv = parseFloat(q.get('t'));
      if (isFinite(tv)) state.timeSec = tv;
    }
    if (q.get('res') === '1080') {
      state.width = 1920;
      state.height = 1080;
    }
  }

  function syncH1Iframe(tSec) {
    if (state.compareMode === 'h2a') return;
    if (!dom.h1Frame.src || dom.h1Frame.src === 'about:blank') {
      dom.h1Frame.src = '../exp_orbit_station_h1/index.html?hud=0&paused=1';
      dom.h1Frame.addEventListener('load', () => {
        h1IframeLoaded = true;
        syncH1Iframe(state.timeSec);
      }, { once: true });
      return;
    }
    try {
      const lab = dom.h1Frame.contentWindow && dom.h1Frame.contentWindow.__h1Lab;
      if (lab && lab.isReady && lab.isReady()) {
        lab.setState({
          stageMode: 'station',
          habitat: state.habitat,
          viewMode: state.cameraId === 'camera_B' ? 'camB_fixed' : 'camA',
          relightMode: state.sunPreset === 'sun_relight_stress' ? 'relight_fixed' : 'default',
          cargoMode: state.cargoInstalled ? 'fixed' : 'empty',
          debugLayer: state.fixedOnly ? 'plates_only' : 'composite',
          hudHidden: true,
          playing: false,
        });
        lab.renderAtTime(tSec);
      }
    } catch (_) { /* ignore cross-init race */ }
  }

  function syncRendererAndUi() {
    document.body.classList.toggle('hud-hidden', !!state.hudHidden);
    document.body.classList.toggle('capture-clean', !!state.cleanCapture);

    // Panes layout
    dom.paneH1.classList.toggle('hidden', state.compareMode === 'h2a');
    dom.paneH2A.classList.toggle('hidden', state.compareMode === 'h1');
    if (state.compareMode !== 'h2a') syncH1Iframe(state.timeSec);

    if (renderer && !renderer.disposed) {
      renderer.resize(state.width, state.height);
      renderer.setState({
        cameraId: state.cameraId,
        inspectView: state.inspectView,
        sunPreset: state.sunPreset,
        habitat: state.habitat,
        cargoInstalled: !!state.cargoInstalled,
        shaderMode: state.shaderMode,
        f3Mode: state.f3Mode | 0,
        strokeStrength: state.strokeStrength,
        strokeScale: state.strokeScale,
        normalStrength: state.normalStrength,
        diagMode: state.diagMode | 0,
        legacyH1Mode: !!state.legacyH1Mode,
        ringMode: state.ringMode,
        cowlMode: state.cowlMode,
        fixedOnly: !!state.fixedOnly,
        forceShuttleOpaque: !!state.forceShuttleOpaque,
        hideShuttle: !!state.hideShuttle,
        bugCamBWrongLight: !!state.bugCamBWrongLight,
        exposure: state.exposure,
        timeSec: state.timeSec,
      });
    }

    // Update active button classes
    const setGroup = (groupName, valStr) => {
      const box = document.querySelector(`[data-group="${groupName}"]`);
      if (!box) return;
      box.querySelectorAll('button').forEach((b) => {
        b.classList.toggle('active', b.getAttribute('data-val') === String(valStr));
      });
    };
    setGroup('compareMode', state.compareMode);
    setGroup('cameraId', state.cameraId);
    setGroup('sunPreset', state.sunPreset);
    setGroup('habitat', state.habitat);
    setGroup('cargoInstalled', String(!!state.cargoInstalled));
    setGroup('shaderMode', state.shaderMode);
    setGroup('f3Mode', state.f3Mode);
    setGroup('diagMode', state.diagMode);
    setGroup('ringMode', state.ringMode);
    setGroup('cowlMode', state.cowlMode);

    dom.selInspect.value = state.inspectView;
    dom.rngStroke.value = String(state.strokeStrength);
    dom.lblStroke.textContent = Number(state.strokeStrength).toFixed(2);
    dom.chkLegacyH1.checked = !!state.legacyH1Mode;
    dom.chkFixedOnly.checked = !!state.fixedOnly;
    dom.chkForceOpaque.checked = !!state.forceShuttleOpaque;
    dom.chkBugCamB.checked = !!state.bugCamBWrongLight;
    dom.btnPlay.textContent = state.playing ? '暂停' : '播放';
    dom.btnRes720.classList.toggle('active', state.width === 1280);
    dom.btnRes1080.classList.toggle('active', state.width === 1920);

    const shLabel = state.shaderMode === 'neutral'
      ? '中性 PBR'
      : (state.shaderMode === 'f1' ? 'F1 绘画明暗' : 'F1 + 选择性 F3');
    dom.h2aPaneTag.textContent = `H2A 正式参数化 3D（${shLabel} · ${state.cowlMode}）`;
    dom.badgeMode.textContent = `${state.cameraId === 'camera_B' ? '机位 B' : '机位 A'} · ${state.sunPreset === 'sun_relight_stress' ? '换光' : '默认光'} · ${shLabel}`;
    const hasWarn = state.diagMode !== 0 || state.f3Mode !== 0 || state.legacyH1Mode || state.bugCamBWrongLight || state.forceShuttleOpaque || state.fixedOnly;
    dom.badgeWarn.style.display = hasWarn ? '' : 'none';
    dom.telRes.textContent = `${state.width}×${state.height}`;
    dom.telRaf.textContent = rafId !== null ? '1' : '0';
  }

  function renderFrame(tSec) {
    state.timeSec = tSec;
    if (renderer && renderer.ready && !renderer.disposed) {
      renderer.render(tSec);
      const ds = renderer.lastDrawStats;
      dom.telTime.textContent = `${tSec.toFixed(2)} s`;
      dom.telAngle.textContent = `${ds.ringAngleDeg.toFixed(1)}°`;
      dom.telDraw.textContent = `${ds.drawCalls} / ${ds.trianglesDrawn}`;
    }
    if (state.compareMode !== 'h2a') syncH1Iframe(tSec);
    dom.rngTime.value = String(Math.max(0, Math.min(LOOP_DURATION_S, tSec)));
    dom.lblTime.textContent = `${tSec.toFixed(2)} s`;
  }

  function startRaf() {
    if (rafId !== null || !mounted) return;
    lastTickMs = performance.now();
    const step = (now) => {
      if (!mounted) { rafId = null; return; }
      const dt = Math.max(0, Math.min(0.1, (now - lastTickMs) * 0.001));
      lastTickMs = now;
      if (ready && state.playing) {
        const nextT = (state.timeSec + dt) % LOOP_DURATION_S;
        renderFrame(nextT);
      }
      rafId = window.requestAnimationFrame(step);
    };
    rafId = window.requestAnimationFrame(step);
    dom.telRaf.textContent = '1';
  }

  function stopRaf() {
    if (rafId !== null) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
    dom.telRaf.textContent = '0';
  }

  async function mountRenderer() {
    if (renderer && !renderer.disposed) return renderer.getTelemetry();
    renderer = new global.H2AStationRenderer(dom.canvas, {
      baseUrl: '.',
      h1BaseUrl: '../exp_orbit_station_h1',
      repoBaseUrl: '..',
    });
    const tel = await renderer.init();
    ready = true;
    mounted = true;
    syncRendererAndUi();
    renderFrame(state.timeSec);
    updateMetricsText(tel);
    startRaf();
    return tel;
  }

  function updateMetricsText(tel, extra) {
    if (!dom.metricsOut) return;
    const f = tel.formalAssetsSummary || {};
    const lines = [
      `后端: ${tel.rendererInfo ? tel.rendererInfo.renderer : 'unknown'}`,
      `初始化: ${tel.loadTimingsMs ? tel.loadTimingsMs.totalInitMs : '-'} ms (着色器 ${tel.loadTimingsMs ? tel.loadTimingsMs.shaderCompileMs : '-'} ms)`,
      `正式资产: ${(f.totalFileBytes / (1024 * 1024)).toFixed(2)} MB 文件 | 估测显存 ${(f.estimatedTotalGpuBytes / (1024 * 1024)).toFixed(1)} MB`,
      `当前帧: ${tel.lastDrawStats.drawCalls} 批次, ${tel.lastDrawStats.trianglesDrawn} 三角, ${tel.lastDrawStats.instancesDrawn} 对象`,
      `句柄存活: ${tel.gpuResources.totalLive} (consoleErr=${consoleErrors})`,
    ];
    if (extra) lines.push(extra);
    dom.metricsOut.textContent = lines.join('\n');
  }

  function measurePerf(sampleFrames) {
    const n = Math.max(10, sampleFrames | 0 || 30);
    const prevPlay = state.playing;
    state.playing = false;
    const gl = renderer.gl;
    const pxFence = new Uint8Array(4);
    const syncFence = () => {
      gl.flush();
      gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pxFence);
    };
    // Warmup 3 frames (primes cached planet FBO & pipelines)
    for (let i = 0; i < 3; i++) {
      renderFrame((state.timeSec + i * 0.033333) % LOOP_DURATION_S);
      syncFence();
    }
    const times = [];
    const tWall0 = performance.now();
    for (let i = 0; i < n; i++) {
      const tF = (i / 30.0) % LOOP_DURATION_S;
      const a = performance.now();
      renderFrame(tF);
      syncFence();
      times.push(performance.now() - a);
    }
    const wallMs = performance.now() - tWall0;
    // Also measure 1 cold camera-switch frame (Cam A -> Cam B planet ray-sphere cache miss)
    const prevCam = state.cameraId;
    const altCam = prevCam === 'camera_A' ? 'camera_B' : 'camera_A';
    const tc0 = performance.now();
    state.cameraId = altCam;
    syncRendererAndUi();
    renderFrame(3.5);
    syncFence();
    const camSwitchPeakMs = performance.now() - tc0;
    state.cameraId = prevCam;
    syncRendererAndUi();
    renderFrame(3.5);
    syncFence();

    state.playing = prevPlay;
    times.sort((a, b) => a - b);
    const pct = (p) => times[Math.min(times.length - 1, Math.floor(p * (times.length - 1)))];
    const mean = times.reduce((s, v) => s + v, 0) / times.length;
    const out = {
      width: state.width,
      height: state.height,
      shaderMode: state.shaderMode,
      sampleFrames: n,
      totalSamplingMs: +wallMs.toFixed(2),
      minMs: +times[0].toFixed(2),
      p50Ms: +pct(0.50).toFixed(2),
      p95Ms: +pct(0.95).toFixed(2),
      maxMs: +times[times.length - 1].toFixed(2),
      meanMs: +mean.toFixed(2),
      effectiveFps: +(1000.0 / Math.max(mean, 0.001)).toFixed(2),
      camSwitchPlanetRebuildMs: +camSwitchPeakMs.toFixed(2),
      syncFenceMethod: '1x1_gl_readPixels',
      renderer: renderer.rendererInfo.renderer,
      drawCalls: renderer.lastDrawStats.drawCalls,
      trianglesDrawn: renderer.lastDrawStats.trianglesDrawn,
    };
    updateMetricsText(renderer.getTelemetry(), `帧时 P50=${out.p50Ms}ms P95=${out.p95Ms}ms (${out.effectiveFps} fps)`);
    return out;
  }

  function bindUi() {
    const wireGroup = (groupName, parseFn) => {
      const box = document.querySelector(`[data-group="${groupName}"]`);
      if (!box) return;
      box.querySelectorAll('button').forEach((btn) => {
        btn.addEventListener('click', () => {
          state[groupName] = parseFn(btn.getAttribute('data-val'));
          syncRendererAndUi();
          renderFrame(state.timeSec);
        });
      });
    };
    wireGroup('compareMode', String);
    wireGroup('cameraId', String);
    wireGroup('sunPreset', String);
    wireGroup('habitat', String);
    wireGroup('cargoInstalled', (v) => v === 'true');
    wireGroup('shaderMode', String);
    wireGroup('f3Mode', (v) => parseInt(v, 10));
    wireGroup('diagMode', (v) => parseInt(v, 10));
    wireGroup('ringMode', String);
    wireGroup('cowlMode', String);

    dom.selInspect.addEventListener('change', () => {
      state.inspectView = dom.selInspect.value;
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });
    dom.rngStroke.addEventListener('input', () => {
      state.strokeStrength = parseFloat(dom.rngStroke.value);
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });
    dom.chkLegacyH1.addEventListener('change', () => {
      state.legacyH1Mode = dom.chkLegacyH1.checked;
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });
    dom.chkFixedOnly.addEventListener('change', () => {
      state.fixedOnly = dom.chkFixedOnly.checked;
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });
    dom.chkForceOpaque.addEventListener('change', () => {
      state.forceShuttleOpaque = dom.chkForceOpaque.checked;
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });
    dom.chkBugCamB.addEventListener('change', () => {
      state.bugCamBWrongLight = dom.chkBugCamB.checked;
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });

    dom.btnPlay.addEventListener('click', () => {
      state.playing = !state.playing;
      syncRendererAndUi();
    });
    document.getElementById('btn-t0').addEventListener('click', () => {
      state.playing = false;
      syncRendererAndUi();
      renderFrame(0.0);
    });
    document.querySelectorAll('button[data-ts]').forEach((b) => {
      b.addEventListener('click', () => {
        state.playing = false;
        syncRendererAndUi();
        renderFrame(parseFloat(b.getAttribute('data-ts')));
      });
    });
    dom.rngTime.addEventListener('input', () => {
      state.playing = false;
      syncRendererAndUi();
      renderFrame(parseFloat(dom.rngTime.value));
    });

    document.getElementById('btn-upload-cowl').addEventListener('click', () => dom.fileCowl.click());
    dom.fileCowl.addEventListener('change', async () => {
      const f = dom.fileCowl.files && dom.fileCowl.files[0];
      if (!f || !renderer) return;
      const buf = await f.arrayBuffer();
      const info = await renderer.loadCustomCowlBuffer(buf, f.name);
      state.cowlMode = 'custom';
      syncRendererAndUi();
      renderFrame(state.timeSec);
      updateMetricsText(renderer.getTelemetry(), `已热插拔外罩: ${info.name} (${info.triangles} tris)`);
    });

    document.getElementById('btn-restore-baseline').addEventListener('click', () => {
      Object.assign(state, BASELINE_STATE, { playing: false });
      syncRendererAndUi();
      renderFrame(state.timeSec);
    });

    document.getElementById('btn-hide-hud').addEventListener('click', () => {
      state.hudHidden = true;
      syncRendererAndUi();
    });
    document.getElementById('hud-restore-btn').addEventListener('click', () => {
      state.hudHidden = false;
      syncRendererAndUi();
    });
    document.getElementById('btn-collapse').addEventListener('click', () => {
      dom.drawer.classList.toggle('collapsed');
    });

    dom.btnRes720.addEventListener('click', () => {
      state.width = 1280; state.height = 720;
      syncRendererAndUi(); renderFrame(state.timeSec);
    });
    dom.btnRes1080.addEventListener('click', () => {
      state.width = 1920; state.height = 1080;
      syncRendererAndUi(); renderFrame(state.timeSec);
    });
    document.getElementById('btn-bench').addEventListener('click', () => {
      measurePerf(30);
    });
    document.getElementById('btn-cleanup').addEventListener('click', async () => {
      const res = await global.__h2aLab.unmountAndVerifyCleanup();
      await global.__h2aLab.remount();
      updateMetricsText(renderer.getTelemetry(), `卸载清理校验: totalLive=${res.afterDispose.totalLive}, raf=${res.activeRafLoopsAfterDispose}`);
    });
  }

  // Deterministic QA & Automation API
  global.__h2aLab = {
    isReady: () => ready && !!renderer && !renderer.disposed,
    getState: () => Object.assign({}, state),
    resetBaseline: () => {
      const keepClean = state.cleanCapture;
      const keepHud = state.hudHidden;
      const keepW = state.width;
      const keepH = state.height;
      Object.assign(state, BASELINE_STATE, { playing: false, cleanCapture: keepClean, hudHidden: keepHud, width: keepW, height: keepH });
      syncRendererAndUi();
      renderFrame(state.timeSec);
      return Object.assign({}, state);
    },
    setState: (partial) => {
      if (partial && typeof partial === 'object') Object.assign(state, partial);
      syncRendererAndUi();
      renderFrame(state.timeSec);
      return Object.assign({}, state);
    },
    setResolution: (w, h) => {
      const nw = w | 0;
      const nh = h | 0;
      if (state.width === nw && state.height === nh) return;
      state.width = nw;
      state.height = nh;
      syncRendererAndUi();
      renderFrame(state.timeSec);
    },
    setHudHidden: (flag, clean) => {
      state.hudHidden = !!flag;
      state.cleanCapture = clean !== undefined ? !!clean : !!flag;
      document.body.classList.toggle('hud-hidden', state.hudHidden);
      document.body.classList.toggle('capture-clean', state.cleanCapture);
    },
    renderAtTime: (tSec) => {
      state.playing = false;
      renderFrame(Number(tSec));
      if (renderer && renderer.gl) renderer.gl.finish();
      return renderer ? renderer.lastDrawStats : null;
    },
    measurePerf,
    getTelemetry: () => {
      const tel = renderer ? renderer.getTelemetry() : { ready: false, gpuResources: { totalLive: 0 } };
      tel.activeRafLoops = rafId !== null ? 1 : 0;
      tel.consoleErrors = consoleErrors;
      tel.consoleErrorLog = consoleErrorLog.slice();
      return tel;
    },
    unmountAndVerifyCleanup: async () => {
      stopRaf();
      mounted = false;
      ready = false;
      const before = renderer ? renderer.getTelemetry().gpuResources : { totalLive: 0 };
      if (renderer) renderer.dispose();
      const after = renderer ? renderer.getTelemetry().gpuResources : { totalLive: 0 };
      return {
        beforeDispose: before,
        afterDispose: after,
        activeRafLoopsAfterDispose: rafId !== null ? 1 : 0,
        cleanZeroLeak: after.totalLive === 0 && rafId === null,
      };
    },
    remount: async () => {
      renderer = null;
      return mountRenderer();
    },
  };

  window.addEventListener('DOMContentLoaded', async () => {
    cacheDom();
    applyQueryParams();
    bindUi();
    try {
      await mountRenderer();
    } catch (err) {
      console.error('H2A init failed:', err);
      if (dom.metricsOut) dom.metricsOut.textContent = `初始化失败: ${err && err.message ? err.message : err}`;
    }
  });
})(window);
