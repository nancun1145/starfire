/**
 * Starfire-I Orbital Station (Experiment 07 / H3)
 * Interactive P / O / K Same-Frame Player & Automated QA Controller (`window.__h3Player`).
 *
 * Features:
 *   - Same-frame instant toggle between P (Real-Time H2A WebGL2), O (Offline Cycles Layered),
 *     and K (Offline Cycles + Genuine Impasto Overpaint Layered), plus Split-Screen comparison
 *   - Play/Pause, exact -1f/+1f frame-step, 0..10.0s timeline scrub (30fps, 300f + t=10s probe)
 *   - Independent layer isolation toggles (Planet, Fixed Aft, Fixed Cowl, Ring, Shuttle)
 *   - Unified 8-state switches (Cam A/B x Sun Default/Relight x Cargo Empty/Installed) + Land/Ocean
 *   - Explicit Uncovered State Guard for O/K on unbaked full-sequence states (NEVER silently
 *     falls back to wrong painted plates; shows representative t=3.5s re-render or explicit warning!)
 *   - Intentional counterexample toggles (Cam B wrong light, Forced-Opaque shuttle bore, Wrong-plate fallback)
 *   - Zero-leak dispose() & remount() + 1x1 gl.readPixels synchronous GPU fence timing
 */
(function (global) {
  'use strict';

  const FPS = 30;
  const LOOP_S = 10.0;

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
  window.addEventListener('error', (e) => { consoleErrors++; consoleErrorLog.push(String(e && e.message || 'error')); });
  window.addEventListener('unhandledrejection', (e) => { consoleErrors++; consoleErrorLog.push(String(e && e.reason || 'rejection')); });

  const BASELINE = {
    viewMode: 'k',             // 'p' | 'o' | 'k' | 'split_pk' | 'split_ok'
    cameraId: 'camera_A',
    sunPreset: 'sun_default',
    habitat: 'land',
    cargoInstalled: false,
    fixedOnly: false,
    forceShuttleOpaque: false,
    bugCamBWrongLight: false,
    bugForceWrongKPlate: false, // Deliberate failure test: force Cam A K plate onto uncovered state!
    showPlanet: true,
    showAft: true,
    showCowl: true,
    showRing: true,
    showShuttle: true,
    playing: true,
    timeSec: 7.8,
    width: 1280,
    height: 720,
    hudHidden: false,
    cleanCapture: false,
  };

  const state = Object.assign({}, BASELINE);
  let pRenderer = null;
  let okCompositor = null;
  let rafId = null;
  let lastTick = 0;
  let ready = false;
  let mounted = false;
  let renderInFlight = false;

  const dom = {};

  function cacheDom() {
    dom.canvasP = document.getElementById('canvas-p');
    dom.canvasOK = document.getElementById('canvas-ok');
    dom.stageWrap = document.getElementById('stage-wrap');
    dom.uncoveredBanner = document.getElementById('uncovered-banner');
    dom.uncoveredTitle = document.getElementById('uncovered-title');
    dom.uncoveredDesc = document.getElementById('uncovered-desc');
    dom.badgeMode = document.getElementById('badge-mode');
    dom.badgeCoverage = document.getElementById('badge-coverage');
    dom.telTime = document.getElementById('tel-time');
    dom.telFrame = document.getElementById('tel-frame');
    dom.telRes = document.getElementById('tel-res');
    dom.telRaf = document.getElementById('tel-raf');
    dom.rngTime = document.getElementById('rng-time');
    dom.btnPlay = document.getElementById('btn-play');
    dom.chkPlanet = document.getElementById('chk-planet');
    dom.chkAft = document.getElementById('chk-aft');
    dom.chkCowl = document.getElementById('chk-cowl');
    dom.chkRing = document.getElementById('chk-ring');
    dom.chkShuttle = document.getElementById('chk-shuttle');
    dom.chkFixedOnly = document.getElementById('chk-fixed-only');
    dom.chkForceOpaque = document.getElementById('chk-force-opaque');
    dom.chkBugCamB = document.getElementById('chk-bug-camb');
    dom.chkBugWrongPlate = document.getElementById('chk-bug-wrong-plate');
    dom.paneLabelLeft = document.getElementById('pane-label-left');
    dom.paneLabelRight = document.getElementById('pane-label-right');
  }

  function stateId8() {
    const cam = state.cameraId === 'camera_B' ? 'B' : 'A';
    const sun = state.sunPreset === 'sun_relight_stress' ? 'rel' : 'def';
    const cg = state.cargoInstalled ? 'cargo' : 'empty';
    const idx = (cam === 'B' ? 4 : 0) + (sun === 'rel' ? 2 : 0) + (cg === 'cargo' ? 1 : 0);
    return `S${idx}_${cam}_${sun}_${cg}`;
  }

  function isApprovedFullOK() {
    return state.cameraId === 'camera_A' && state.sunPreset === 'sun_default' && !state.cargoInstalled;
  }

  function timeToFrameIdx(tSec) {
    const wrapped = ((tSec % LOOP_S) + LOOP_S) % LOOP_S;
    return Math.round(wrapped * FPS) % 300;
  }

  function updateUi() {
    document.body.classList.toggle('hud-hidden', !!state.hudHidden);
    document.body.classList.toggle('capture-clean', !!state.cleanCapture);

    const setGroup = (g, val) => {
      const box = document.querySelector(`[data-group="${g}"]`);
      if (!box) return;
      box.querySelectorAll('button').forEach((b) => b.classList.toggle('active', b.getAttribute('data-val') === String(val)));
    };
    setGroup('viewMode', state.viewMode);
    setGroup('cameraId', state.cameraId);
    setGroup('sunPreset', state.sunPreset);
    setGroup('habitat', state.habitat);
    setGroup('cargoInstalled', String(!!state.cargoInstalled));
    setGroup('res', `${state.width}x${state.height}`);

    const isSplit = state.viewMode === 'split_pk' || state.viewMode === 'split_ok';
    dom.stageWrap.classList.toggle('split-mode', isSplit);
    dom.canvasP.classList.toggle('hidden', state.viewMode === 'o' || state.viewMode === 'k');
    dom.canvasOK.classList.toggle('hidden', state.viewMode === 'p');

    if (state.viewMode === 'split_pk') {
      dom.paneLabelLeft.textContent = 'P · H2 实时 WebGL2 (F1+F3)';
      dom.paneLabelRight.textContent = 'K · 离线 Cycles + 真笔触精绘';
      dom.paneLabelLeft.classList.remove('hidden');
      dom.paneLabelRight.classList.remove('hidden');
    } else if (state.viewMode === 'split_ok') {
      dom.paneLabelLeft.textContent = 'P · H2 实时 WebGL2';
      dom.paneLabelRight.textContent = 'O · 离线 Cycles 分层直出';
      dom.paneLabelLeft.classList.remove('hidden');
      dom.paneLabelRight.classList.remove('hidden');
    } else {
      dom.paneLabelLeft.classList.add('hidden');
      dom.paneLabelRight.classList.add('hidden');
    }

    dom.btnPlay.textContent = state.playing ? '暂停' : '播放';
    dom.chkPlanet.checked = !!state.showPlanet;
    dom.chkAft.checked = !!state.showAft;
    dom.chkCowl.checked = !!state.showCowl;
    dom.chkRing.checked = !!state.showRing;
    dom.chkShuttle.checked = !!state.showShuttle;
    dom.chkFixedOnly.checked = !!state.fixedOnly;
    dom.chkForceOpaque.checked = !!state.forceShuttleOpaque;
    dom.chkBugCamB.checked = !!state.bugCamBWrongLight;
    dom.chkBugWrongPlate.checked = !!state.bugForceWrongKPlate;

    const modeLabels = { p: 'P 实时', o: 'O 离线分层', k: 'K 离线精绘', split_pk: '分屏 P|K', split_ok: '分屏 P|O' };
    dom.badgeMode.textContent = `${modeLabels[state.viewMode]} · ${state.cameraId === 'camera_B' ? '机位 B' : '机位 A'} · ${state.sunPreset === 'sun_relight_stress' ? '换光' : '默认光'}${state.cargoInstalled ? ' · 含货舱' : ''}`;

    const approved = isApprovedFullOK();
    if (state.viewMode === 'p') {
      dom.badgeCoverage.textContent = '全 8 态 300 帧覆盖';
      dom.badgeCoverage.className = 'badge ok';
    } else if (approved) {
      dom.badgeCoverage.textContent = '已批准全段 (Cam A 默认光)';
      dom.badgeCoverage.className = 'badge ok';
    } else if (state.bugForceWrongKPlate) {
      dom.badgeCoverage.textContent = '反例：强制错贴 Cam A K 绘片';
      dom.badgeCoverage.className = 'badge warn';
    } else {
      dom.badgeCoverage.textContent = '全段未覆盖（仅 t=3.5s O 代表帧）';
      dom.badgeCoverage.className = 'badge warn';
    }

    dom.telRes.textContent = `${state.width}×${state.height}`;
    dom.telRaf.textContent = rafId !== null ? '1' : '0';
  }

  async function renderAtTime(tSec) {
    if (!ready || !mounted || renderInFlight) return;
    renderInFlight = true;
    try {
      state.timeSec = tSec;
      const fi = timeToFrameIdx(tSec);
      dom.telTime.textContent = `${tSec.toFixed(2)} s`;
      dom.telFrame.textContent = `f ${fi} / 300`;
      dom.rngTime.value = String(Math.max(0, Math.min(LOOP_S, tSec)));

      pRenderer.resize(state.width, state.height);
      okCompositor.resize(state.width, state.height);

      const needOK = state.viewMode !== 'p';
      const approved = isApprovedFullOK();
      const sid = stateId8();
      const m = okCompositor.manifest;

      // 1. Always render P (or Planet-only on P canvas when only O/K is visible)
      const pNeedsFull = (state.viewMode === 'p' || state.viewMode === 'split_pk' || state.viewMode === 'split_ok');
      if (pNeedsFull) {
        pRenderer.setState({
          cameraId: state.cameraId,
          sunPreset: state.sunPreset,
          habitat: state.habitat,
          cargoInstalled: !!state.cargoInstalled,
          fixedOnly: !!state.fixedOnly,
          planetOnly: false,
          transparentBg: !state.showPlanet && !state.fixedOnly,
          hideRing: !state.showRing || state.fixedOnly,
          hideShuttle: !state.showShuttle || state.fixedOnly,
          layerFilter: (!state.showAft && !state.showCowl && state.showRing) ? 'ring' : 'all',
          forceShuttleOpaque: !!state.forceShuttleOpaque,
          bugCamBWrongLight: !!state.bugCamBWrongLight,
          exposure: 1.00,
        });
        pRenderer.render(tSec);
      } else if (state.showPlanet && !state.fixedOnly) {
        // Render exact project planet shader into P canvas as background source for O/K WebGL2 compositor!
        pRenderer.setState({
          cameraId: state.cameraId,
          sunPreset: state.sunPreset,
          habitat: state.habitat,
          planetOnly: true,
          fixedOnly: false,
          transparentBg: false,
        });
        pRenderer.render(0.0);
      }

      // 2. Render O / K via WebGL2 independent multi-layer depth-sorted compositor
      if (needOK) {
        const okMode = (state.viewMode === 'o' || state.viewMode === 'split_ok') ? 'o' : 'k';
        const hasRepFixed = m && m.representative_8state_o && m.representative_8state_o[`${sid}_fixed`];
        const hasRepFull = m && m.representative_8state_o && m.representative_8state_o[sid];

        // Check uncovered combination policy!
        if (!approved && !state.bugForceWrongKPlate) {
          // If fixedOnly in O mode (including bugCamBWrongLight test) or t≈3.5s O representative frame:
          if (okMode === 'o' && state.fixedOnly && hasRepFixed) {
            const fixedKey = (state.bugCamBWrongLight && state.cameraId === 'camera_B')
              ? (state.cargoInstalled ? 'S5_B_def_cargo_fixed' : 'S4_B_def_empty_fixed')
              : `${sid}_fixed`;
            const urlRel = m.representative_8state_o[fixedKey];
            await okCompositor.prepareFrame('o', fi, urlRel);
            okCompositor.render({
              mode: 'o', frameIdx: fi, useBg: false, repSingleMode: true,
              clearColor: [0.015, 0.020, 0.030],
            });
            dom.uncoveredBanner.classList.add('hidden');
          } else if (okMode === 'o' && Math.abs(tSec - 3.5) < 0.08 && hasRepFull) {
            // If split mode rendered full P on canvasP, generate planet-only first? Wait: in non-split canvasP has planet!
            if (pNeedsFull) {
              // Temporarily render planet onto offscreen? In split mode we only approve Cam A default; show banner on uncovered split!
              dom.uncoveredTitle.textContent = `${sid} · O/K 全段未覆盖（仅 t=3.5s 独立 O 代表帧）`;
              dom.uncoveredDesc.textContent = '禁止静默回落到 Cam A 默认光绘片；请切回 P 实时渲染查看全 8 态 300 帧，或切回单独 O 模式查看 t=3.5s 代表帧。';
              dom.uncoveredBanner.classList.remove('hidden');
            } else {
              await okCompositor.prepareFrame('o', fi, hasRepFull);
              okCompositor.render({
                mode: 'o', frameIdx: fi, useBg: state.showPlanet && !state.fixedOnly,
                bgSourceCanvas: dom.canvasP, repSingleMode: true,
              });
              dom.uncoveredBanner.classList.add('hidden');
            }
          } else {
            // Explicitly show UNCOVERED warning — NEVER silently show wrong Cam A K plate!
            const gl = okCompositor.gl;
            gl.clearColor(0.05, 0.06, 0.09, 1.0);
            gl.clear(gl.COLOR_BUFFER_BIT);
            dom.uncoveredTitle.textContent = `未覆盖组合：${sid} (${okMode.toUpperCase()} 模式 · t=${tSec.toFixed(2)}s)`;
            dom.uncoveredDesc.textContent = okMode === 'k'
              ? '本轮 H3 精绘 K 仅批准 Cam A + 默认太阳 + 空货舱整段。新增机位 / 换光 / 货舱会使 Cam A K 静态绘片失效，必须重渲并重画；系统拒绝偷偷回落到错误绘片（可勾选“反例：强贴 Cam A K 绘片”查看失效后果）。'
              : 'O 仅烘焙了 Cam A 默认光全段 300 帧及 8 态 t=3.5s 代表帧。请拉到 t=3.50s 查看该态 O 重渲代表帧，或切至 P 实时查看全段。';
            dom.uncoveredBanner.classList.remove('hidden');
          }
        } else {
          // Approved Cam A default full 300-frame layered sequence (OR deliberate wrong-plate counterexample!)
          dom.uncoveredBanner.classList.add('hidden');
          await okCompositor.prepareFrame(okMode, fi, null);

          let shOp = (m && m.shuttle_alpha_by_frame) ? m.shuttle_alpha_by_frame[fi] : 1.0;
          if (state.forceShuttleOpaque) {
            shOp = (tSec <= 9.25) ? 1.0 : 0.0;
          }
          // In split mode, P canvas has full station so we briefly render planet? Even better: in split mode we use cached planet on OK!
          // Wait: let's render planet-only first before P if split mode so OK gets clean planet without P station!
          if (pNeedsFull && state.showPlanet && !state.fixedOnly) {
            pRenderer.setState({ planetOnly: true, fixedOnly: false, transparentBg: false });
            pRenderer.render(0.0);
            okCompositor.render({
              mode: okMode,
              frameIdx: fi,
              useBg: true,
              bgSourceCanvas: dom.canvasP,
              showAft: state.showAft,
              showCowl: state.showCowl,
              showRing: state.showRing && !state.fixedOnly,
              showShuttle: state.showShuttle && !state.fixedOnly,
              shuttleOpacity: shOp,
              repSingleMode: false,
            });
            // Re-render full P into canvasP for left pane
            pRenderer.setState({
              planetOnly: false,
              fixedOnly: !!state.fixedOnly,
              transparentBg: !state.showPlanet && !state.fixedOnly,
              hideRing: !state.showRing || state.fixedOnly,
              hideShuttle: !state.showShuttle || state.fixedOnly,
              forceShuttleOpaque: !!state.forceShuttleOpaque,
              bugCamBWrongLight: !!state.bugCamBWrongLight,
            });
            pRenderer.render(tSec);
          } else {
            okCompositor.render({
              mode: okMode,
              frameIdx: fi,
              useBg: state.showPlanet && !state.fixedOnly,
              bgSourceCanvas: dom.canvasP,
              showAft: state.showAft,
              showCowl: state.showCowl,
              showRing: state.showRing && !state.fixedOnly,
              showShuttle: state.showShuttle && !state.fixedOnly,
              shuttleOpacity: shOp,
              repSingleMode: false,
              clearColor: [0.015, 0.020, 0.030],
            });
          }
        }
      } else {
        dom.uncoveredBanner.classList.add('hidden');
      }
    } finally {
      renderInFlight = false;
    }
  }

  function startRaf() {
    if (rafId !== null || !mounted) return;
    lastTick = performance.now();
    const step = (now) => {
      if (!mounted) { rafId = null; return; }
      const dt = Math.max(0, Math.min(0.1, (now - lastTick) * 0.001));
      lastTick = now;
      if (ready && state.playing && !renderInFlight) {
        renderAtTime((state.timeSec + dt) % LOOP_S);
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
    if (dom.telRaf) dom.telRaf.textContent = '0';
  }

  async function mount() {
    if (mounted) return;
    mounted = true;
    pRenderer = new window.H3RealtimePRenderer(dom.canvasP);
    okCompositor = new window.H3LayeredCompositorGL(dom.canvasOK, './web_layers');
    await Promise.all([pRenderer.init(), okCompositor.init()]);
    ready = true;
    updateUi();
    await renderAtTime(state.timeSec);
    if (state.playing) startRaf();
  }

  function unmount() {
    stopRaf();
    mounted = false;
    ready = false;
    if (pRenderer) { pRenderer.dispose(); }
    if (okCompositor) { okCompositor.dispose(); }
  }

  function bindUi() {
    document.querySelectorAll('[data-group]').forEach((box) => {
      const g = box.getAttribute('data-group');
      box.querySelectorAll('button').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const v = btn.getAttribute('data-val');
          if (g === 'cargoInstalled') state.cargoInstalled = (v === 'true');
          else if (g === 'res') {
            const parts = v.split('x').map(Number);
            state.width = parts[0]; state.height = parts[1];
          } else {
            state[g] = v;
          }
          updateUi();
          await renderAtTime(state.timeSec);
        });
      });
    });

    dom.btnPlay.addEventListener('click', () => {
      state.playing = !state.playing;
      if (state.playing) startRaf(); else stopRaf();
      updateUi();
    });
    document.getElementById('btn-prev-frame').addEventListener('click', async () => {
      state.playing = false; stopRaf();
      const nextT = ((state.timeSec - 1.0 / FPS) % LOOP_S + LOOP_S) % LOOP_S;
      updateUi(); await renderAtTime(nextT);
    });
    document.getElementById('btn-next-frame').addEventListener('click', async () => {
      state.playing = false; stopRaf();
      const nextT = (state.timeSec + 1.0 / FPS) % LOOP_S;
      updateUi(); await renderAtTime(nextT);
    });
    dom.rngTime.addEventListener('input', async (e) => {
      state.playing = false; stopRaf();
      updateUi(); await renderAtTime(parseFloat(e.target.value));
    });

    const bindChk = (el, key) => el.addEventListener('change', async () => {
      state[key] = !!el.checked; updateUi(); await renderAtTime(state.timeSec);
    });
    bindChk(dom.chkPlanet, 'showPlanet');
    bindChk(dom.chkAft, 'showAft');
    bindChk(dom.chkCowl, 'showCowl');
    bindChk(dom.chkRing, 'showRing');
    bindChk(dom.chkShuttle, 'showShuttle');
    bindChk(dom.chkFixedOnly, 'fixedOnly');
    bindChk(dom.chkForceOpaque, 'forceShuttleOpaque');
    bindChk(dom.chkBugCamB, 'bugCamBWrongLight');
    bindChk(dom.chkBugWrongPlate, 'bugForceWrongKPlate');

    document.getElementById('btn-reset').addEventListener('click', async () => {
      Object.assign(state, BASELINE, { playing: false });
      stopRaf(); updateUi(); await renderAtTime(state.timeSec);
    });
    document.getElementById('btn-hud-toggle').addEventListener('click', () => {
      state.hudHidden = !state.hudHidden; updateUi();
    });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'h' || e.key === 'H') { state.hudHidden = !state.hudHidden; updateUi(); }
      else if (e.key === ' ') { e.preventDefault(); dom.btnPlay.click(); }
      else if (e.key === 'ArrowLeft') document.getElementById('btn-prev-frame').click();
      else if (e.key === 'ArrowRight') document.getElementById('btn-next-frame').click();
      else if (e.key === '1') { state.viewMode = 'p'; updateUi(); renderAtTime(state.timeSec); }
      else if (e.key === '2') { state.viewMode = 'o'; updateUi(); renderAtTime(state.timeSec); }
      else if (e.key === '3') { state.viewMode = 'k'; updateUi(); renderAtTime(state.timeSec); }
    });
  }

  function applyQueryParams() {
    const q = new URLSearchParams(window.location.search);
    if (q.get('hud') === '0') { state.hudHidden = true; state.cleanCapture = true; }
    if (q.get('paused') === '1') state.playing = false;
    if (q.has('mode')) state.viewMode = q.get('mode');
    if (q.has('t')) { const tv = parseFloat(q.get('t')); if (isFinite(tv)) state.timeSec = tv; }
    if (q.get('res') === '1080') { state.width = 1920; state.height = 1080; }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    cacheDom();
    applyQueryParams();
    bindUi();
    await mount();
  });

  // Deterministic QA & Telemetry API
  global.__h3Player = {
    isReady: () => ready && mounted,
    getState: () => Object.assign({}, state),
    async resetBaseline() {
      Object.assign(state, BASELINE, { playing: false, hudHidden: state.hudHidden, cleanCapture: state.cleanCapture, width: state.width, height: state.height });
      stopRaf(); updateUi(); await renderAtTime(state.timeSec);
      return Object.assign({}, state);
    },
    async setState(partial) {
      Object.assign(state, partial || {});
      if (!state.playing) stopRaf();
      updateUi();
      await renderAtTime(state.timeSec);
      return Object.assign({}, state);
    },
    async renderAtTime(tSec) {
      state.playing = false; stopRaf();
      await renderAtTime(tSec);
      return { tSec, frameIdx: timeToFrameIdx(tSec), uncoveredVisible: !dom.uncoveredBanner.classList.contains('hidden') };
    },
    async benchmarkFrames(mode, nFrames, w, h) {
      state.playing = false; stopRaf();
      state.viewMode = mode; state.width = w; state.height = h;
      updateUi();
      // Warmup 3 frames
      for (let i = 0; i < 3; i++) await renderAtTime((i * 0.5) % LOOP_S);
      const gl = mode === 'p' ? pRenderer.gl : okCompositor.gl;
      const px = new Uint8Array(4);
      const times = [];
      const tStart = performance.now();
      for (let i = 0; i < nFrames; i++) {
        const ts = (i * (1.0 / FPS)) % LOOP_S;
        const t0 = performance.now();
        await renderAtTime(ts);
        // Synchronous 1x1 gl.readPixels GPU fence (prevents async Chromium false ~0.1ms!)
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        times.push(performance.now() - t0);
      }
      const totalMs = performance.now() - tStart;
      const sorted = times.slice().sort((a, b) => a - b);
      const pct = (p) => sorted[Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)))];
      return {
        mode, width: w, height: h, frames: nFrames,
        sampleDurationMs: +totalMs.toFixed(2),
        minMs: +sorted[0].toFixed(2),
        p50Ms: +pct(0.50).toFixed(2),
        p95Ms: +pct(0.95).toFixed(2),
        maxMs: +sorted[sorted.length - 1].toFixed(2),
        meanMs: +(times.reduce((a, b) => a + b, 0) / times.length).toFixed(2),
      };
    },
    getTelemetry() {
      return {
        ready, mounted,
        activeRafLoops: rafId !== null ? 1 : 0,
        consoleErrors,
        consoleErrorLog,
        pTelemetry: pRenderer ? pRenderer.getTelemetry() : null,
        okGpuResources: okCompositor ? okCompositor.getGpuResourceCounts() : null,
        manifest: okCompositor ? okCompositor.manifest : null,
      };
    },
    dispose() {
      unmount();
      return this.getTelemetry();
    },
    async remount() {
      await mount();
      return this.getTelemetry();
    },
  };
})(window);
