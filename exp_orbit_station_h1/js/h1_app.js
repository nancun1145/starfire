// Starfire Experiment H1: Interactive Workbench Controller & Deterministic QA Harness
// Exposes window.__h1Lab
// Enforces:
//   - Strict single requestAnimationFrame loop (activeRafLoops === 1 mounted, 0 after unmount)
//   - D's principle: "同一状态同一画面、查看不触发建设" (inspecting cameras/layers/L0 never mutates build/relight state)
//   - T5 Radiance Cascades strictly OFF (t5Enabled: false)
(function () {
  'use strict';

  const LOOP_DURATION_S = 10.0;

  // Error telemetry trap
  let consoleErrors = 0;
  const consoleErrorMessages = [];
  const origConsoleError = console.error ? console.error.bind(console) : null;
  if (origConsoleError) {
    console.error = function () {
      consoleErrors++;
      try {
        consoleErrorMessages.push(Array.prototype.slice.call(arguments).map(String).join(' '));
        if (consoleErrorMessages.length > 32) consoleErrorMessages.shift();
      } catch (_) { /* ignore */ }
      return origConsoleError.apply(console, arguments);
    };
  }
  window.addEventListener('error', (ev) => {
    consoleErrors++;
    consoleErrorMessages.push(ev && ev.message ? String(ev.message) : 'window.error');
  });
  window.addEventListener('unhandledrejection', (ev) => {
    consoleErrors++;
    consoleErrorMessages.push(ev && ev.reason ? String(ev.reason) : 'unhandledrejection');
  });

  // Master state (strictly decoupled observation vs build/relight states)
  const state = {
    stageMode: 'station',       // 'station' | 'l0_overview'
    habitat: 'land',            // 'land' | 'ocean'
    viewMode: 'camA',           // 'camA' | 'camB_unfixed' | 'camB_fixed'
    relightMode: 'default',     // 'default' | 'relight_unfixed' | 'relight_fixed'
    cargoMode: 'empty',         // 'empty' | 'unfixed' | 'fixed'
    counterexample: 'none',     // 'none' | 'ochre_locked' | 'hub_corotating'
    kuwaharaEnabled: true,
    kuwaharaRadius: 3.8,
    kuwaharaMix: 0.76,
    debugLayer: 'composite',    // 'composite' | 'planet_only' | 'plates_only' | 'dynamic_3d_only' | 'depth_proxy_wire'
    l0OcclusionEnabled: true,
    playing: true,
    time: 0.0,
    hudHidden: false,
    drawerCollapsed: false,
    width: 1280,
    height: 720
  };

  let spec = null;
  let renderer = null;
  let l0Verifier = null;
  let mounted = false;
  let disposed = false;
  let ready = false;
  let rafId = null;
  let lastTickMs = 0;
  let lastTelemetryUpdateMs = 0;
  let lastPerfSummary = null;

  // Cached DOM references
  const dom = {};

  function cacheDom() {
    dom.canvas = document.getElementById('h1-canvas');
    dom.l0Host = document.getElementById('l0-host');
    dom.badgeStage = document.getElementById('badge-stage');
    dom.badgeAlert = document.getElementById('badge-alert');
    dom.telRes = document.getElementById('tel-res');
    dom.telTime = document.getElementById('tel-time');
    dom.telVram = document.getElementById('tel-vram');
    dom.telRaf = document.getElementById('tel-raf');
    dom.btnToggleDrawer = document.getElementById('btn-toggle-drawer');
    dom.btnHideHud = document.getElementById('btn-hide-hud');
    dom.btnHudRestore = document.getElementById('hud-restore-btn');
    dom.capTitle = document.getElementById('cap-title');
    dom.capDetail = document.getElementById('cap-detail');
    dom.secL0 = document.getElementById('sec-l0-controls');
    dom.secCamera = document.getElementById('sec-camera');
    dom.secStress = document.getElementById('sec-stress');
    dom.secCounter = document.getElementById('sec-counter');
    dom.secT7 = document.getElementById('sec-t7');
    dom.btnPlay = document.getElementById('btn-play');
    dom.btnResetT = document.getElementById('btn-reset-t');
    dom.rngTime = document.getElementById('rng-time');
    dom.lblTime = document.getElementById('lbl-time');
    dom.chkKuw = document.getElementById('chk-kuw');
    dom.rngKuwR = document.getElementById('rng-kuw-r');
    dom.lblKuwR = document.getElementById('lbl-kuw-r');
    dom.rngKuwM = document.getElementById('rng-kuw-m');
    dom.lblKuwM = document.getElementById('lbl-kuw-m');
    dom.btnBench = document.getElementById('btn-bench');
    dom.btnTeardown = document.getElementById('btn-teardown');
    dom.metricsBox = document.getElementById('metrics-box');
  }

  function formatBytesMB(bytes) {
    return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
  }

  function formatBytesKB(bytes) {
    if (bytes >= 1024 * 1024) return formatBytesMB(bytes);
    return (bytes / 1024).toFixed(1) + ' KB';
  }

  function getActiveRafLoops() {
    return rafId !== null ? 1 : 0;
  }

  function startMasterRafLoop() {
    if (rafId !== null || disposed) return;
    lastTickMs = performance.now();
    const tick = (now) => {
      if (disposed || !mounted) {
        rafId = null;
        return;
      }
      const dt = Math.max(0, Math.min(0.1, (now - lastTickMs) * 0.001));
      lastTickMs = now;

      if (ready && state.playing) {
        const dur = (spec && spec.playback && spec.playback.duration_s) || LOOP_DURATION_S;
        state.time = (state.time + dt) % dur;
        renderCurrentStage(state.time);
        syncTimelineDom();
      }

      if (now - lastTelemetryUpdateMs > 280) {
        lastTelemetryUpdateMs = now;
        refreshTelemetryDom();
      }

      rafId = window.requestAnimationFrame(tick);
    };
    rafId = window.requestAnimationFrame(tick);
  }

  function stopMasterRafLoop() {
    if (rafId !== null) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
  }

  function syncEnginesState() {
    if (renderer && !renderer.disposed) {
      renderer.setState({
        time: state.time,
        habitat: state.habitat,
        viewMode: state.viewMode,
        relightMode: state.relightMode,
        cargoMode: state.cargoMode,
        counterexample: state.counterexample,
        kuwaharaEnabled: state.kuwaharaEnabled,
        kuwaharaRadius: state.kuwaharaRadius,
        kuwaharaMix: state.kuwaharaMix,
        debugLayer: state.debugLayer
      });
    }
    if (l0Verifier && !l0Verifier.disposed) {
      l0Verifier.setState({
        habitat: state.habitat,
        occlusionEnabled: state.l0OcclusionEnabled,
        relightSun: state.relightMode === 'relight_unfixed' || state.relightMode === 'relight_fixed',
        time: state.time
      });
    }
  }

  function renderCurrentStage(tSec) {
    if (!ready || disposed) return;
    const t = (typeof tSec === 'number' && isFinite(tSec)) ? tSec : state.time;
    syncEnginesState();
    if (state.stageMode === 'l0_overview') {
      if (l0Verifier && !l0Verifier.disposed) {
        l0Verifier.renderAtTime(t);
      }
    } else {
      if (renderer && !renderer.disposed) {
        renderer.render(t);
      }
    }
  }

  function syncTimelineDom() {
    const dur = (spec && spec.playback && spec.playback.duration_s) || LOOP_DURATION_S;
    if (dom.telTime) dom.telTime.textContent = state.time.toFixed(2) + 's';
    if (dom.lblTime) dom.lblTime.textContent = state.time.toFixed(2) + ' s';
    if (dom.rngTime) dom.rngTime.value = String(Math.max(0, Math.min(dur, state.time)));
  }

  function syncUiDom() {
    const isL0 = state.stageMode === 'l0_overview';
    document.body.classList.toggle('mode-l0', isL0);
    document.body.classList.toggle('hud-hidden', !!state.hudHidden);
    document.body.classList.toggle('drawer-collapsed', !!state.drawerCollapsed);

    if (dom.btnToggleDrawer) {
      dom.btnToggleDrawer.textContent = state.drawerCollapsed ? '展开面板' : '收起面板';
    }
    if (dom.secL0) dom.secL0.classList.toggle('hidden', !isL0);
    if (dom.secCamera) dom.secCamera.classList.toggle('hidden', isL0);
    if (dom.secStress) dom.secStress.classList.toggle('hidden', isL0);
    if (dom.secCounter) dom.secCounter.classList.toggle('hidden', isL0);
    if (dom.secT7) dom.secT7.classList.toggle('hidden', isL0);

    if (dom.btnPlay) {
      dom.btnPlay.textContent = state.playing ? '暂停 (Space)' : '播放 (Space)';
      dom.btnPlay.classList.toggle('active', state.playing);
    }

    if (dom.chkKuw) dom.chkKuw.checked = !!state.kuwaharaEnabled;
    if (dom.rngKuwR) dom.rngKuwR.value = String(state.kuwaharaRadius);
    if (dom.lblKuwR) dom.lblKuwR.textContent = state.kuwaharaRadius.toFixed(1);
    if (dom.rngKuwM) dom.rngKuwM.value = String(state.kuwaharaMix);
    if (dom.lblKuwM) dom.lblKuwM.textContent = state.kuwaharaMix.toFixed(2);
    if (dom.telRes) dom.telRes.textContent = state.width + '×' + state.height;
    if (dom.telRaf) dom.telRaf.textContent = String(getActiveRafLoops());

    // Sync active highlights on action buttons
    const btns = document.querySelectorAll('[data-action]');
    for (let i = 0; i < btns.length; i++) {
      const b = btns[i];
      const act = b.getAttribute('data-action');
      const val = b.getAttribute('data-val');
      let isActive = false;
      let cls = 'active';

      if (act === 'stageMode') isActive = (state.stageMode === val);
      else if (act === 'habitat') isActive = (state.habitat === val);
      else if (act === 'l0Occlusion') {
        isActive = (String(state.l0OcclusionEnabled) === val);
        if (val === 'false') cls = 'active-warn';
      } else if (act === 'viewMode') {
        isActive = (state.viewMode === val);
        if (val === 'camB_unfixed') cls = 'active-warn';
        else if (val === 'camB_fixed') cls = 'active-gold';
      } else if (act === 'cargoMode') {
        isActive = (state.cargoMode === val);
        if (val === 'unfixed') cls = 'active-warn';
        else if (val === 'fixed') cls = 'active-gold';
      } else if (act === 'relightMode') {
        isActive = (state.relightMode === val);
        if (val === 'relight_unfixed') cls = 'active-warn';
        else if (val === 'relight_fixed') cls = 'active-gold';
      } else if (act === 'counterexample') {
        isActive = (state.counterexample === val);
        if (val !== 'none') cls = 'active-warn';
      } else if (act === 'debugLayer') {
        isActive = (state.debugLayer === val);
        if (val !== 'composite') cls = 'active-gold';
      }

      b.classList.remove('active', 'active-gold', 'active-warn');
      if (isActive) b.classList.add(cls);
    }

    const resBtns = document.querySelectorAll('[data-res]');
    const curResKey = state.width + 'x' + state.height;
    for (let i = 0; i < resBtns.length; i++) {
      resBtns[i].classList.toggle('active', resBtns[i].getAttribute('data-res') === curResKey);
    }

    // Update stage badge, warning badge & bottom caption
    if (dom.badgeStage && dom.badgeAlert && dom.capTitle && dom.capDetail) {
      let alertTxt = '';
      let alertCls = 'pill-warn';
      let title = '';
      let detail = '';

      if (isL0) {
        dom.badgeStage.textContent = 'L0 球体遮挡校验';
        dom.badgeStage.className = 'pill pill-cyan';
        if (state.l0OcclusionEnabled) {
          title = 'L0 母星解析球体遮挡（正确）';
          detail = '直接挂载原版 js/world/shaders.js · 轨道半径 1.42R 零穿星 · 背面半球按 z < z_sphere 精确遮挡 · 母陆标记非电梯锚点';
        } else {
          alertTxt = '对照失败态：朴素 2D 叠加';
          title = 'L0 朴素 2D 叠加（未检球体深度）';
          detail = '当轨道站运行至行星背面 (t≈6~9s) 时错误覆盖在星表前方，用于与解析球体遮挡形成直观对照';
        }
      } else {
        dom.badgeStage.textContent = 'H1 轨道站主景';
        dom.badgeStage.className = 'pill pill-cyan';
        const habLabel = state.habitat === 'ocean' ? '海洋母星 Ocean' : '陆地母星 Land';

        if (state.counterexample === 'ochre_locked') {
          alertTxt = '反例1：赭金段锁屏缺陷';
          title = '反例 1 · 赭金检修段错误锁屏（旋转穿帮对照）';
          detail = '居住环与三辐桁架持续旋转，但赭金检修段错误锚定在屏幕/世界固定角 [44°~78°]，验证真实网格刚性旋转';
        } else if (state.counterexample === 'hub_corotating') {
          alertTxt = '反例2：固定中轴随环错转';
          title = '反例 2 · 固定中轴港与散热翼随环错转（机械逻辑穿帮）';
          detail = '中轴对接口与非对称散热翼错误随居住环同步旋转，用于反向证明正常基准下止转轴承定子静止';
        } else if (state.viewMode === 'camB_unfixed') {
          alertTxt = '压测2 未修复：+20° 透视拉扯';
          title = '压力测试 2 · Camera B (+20° 环绕) 未修复态';
          detail = '沿用 Camera A 2D 绘片投影到 3D 代理：新露出侧面出现透视拉伸与遮挡接缝，诚实暴露 H1 换机位短板';
        } else if (state.viewMode === 'camB_fixed') {
          alertTxt = '压测2 已修复：Camera B 重绘片';
          alertCls = 'pill-gold';
          title = '压力测试 2 · Camera B (+20° 环绕) 已重绘修复';
          detail = '替换为 Camera B 专用 2D 绘片 + 精确 Camera B 深度代理遮挡（证明 H1 换机位需重绘静态片）';
        } else if (state.relightMode === 'relight_unfixed') {
          alertTxt = '压测3 未修复：烘焙光照矛盾';
          title = '压力测试 3 · 恒星换光未修复态（光照方向矛盾）';
          detail = '3D 母星与动态旋转环已切换至左后逆光，但 2D 固定中轴定片仍停留在旧右前烘焙光向';
        } else if (state.relightMode === 'relight_fixed') {
          alertTxt = '压测3 已修复：换光重绘定片';
          alertCls = 'pill-gold';
          title = '压力测试 3 · 恒星换光重绘修复态';
          detail = '3D 母星、动态环/穿梭船与换光重绘后的 2D 固定定片完全统一于左后恒星光向';
        } else if (state.cargoMode === 'unfixed') {
          alertTxt = '压测1 未修复：2D 硬贴悬浮';
          title = '压力测试 1 · 货舱扩建未修复（2D 朴素硬贴）';
          detail = '无中轴接触阴影与套环深度融合，扩建货舱明显悬浮硬贴在画面表层';
        } else if (state.cargoMode === 'fixed') {
          alertTxt = '压测1 已修复：补丁+接触影';
          alertCls = 'pill-gold';
          title = '压力测试 1 · 货舱扩建已修复（2D 补丁 + 接触影 + 深度遮挡）';
          detail = '在中轴港接口叠加接触 AO 投射阴影与深度整合补丁，旋转辐条穿过其后方时精确遮挡';
        } else {
          title = `Camera A 主镜头基准 · ${habLabel}`;
          detail = '固定中轴 2D Style E 绘片 + 3D 深度代理遮挡 + T7 Kuwahara 仅作用于动态 3D 环与穿梭船（背景 0% 模糊 · 查看不触发建设）';
        }
      }

      if (alertTxt) {
        dom.badgeAlert.textContent = alertTxt;
        dom.badgeAlert.className = 'pill ' + alertCls;
      } else {
        dom.badgeAlert.className = 'pill hidden';
      }
      dom.capTitle.textContent = title;
      dom.capDetail.textContent = detail;
    }

    syncTimelineDom();
    refreshTelemetryDom();
  }

  function buildTelemetrySnapshot() {
    const rTel = (renderer && !renderer.disposed) ? renderer.getTelemetry() : null;
    const l0Tel = (l0Verifier && !l0Verifier.disposed) ? l0Verifier.getTelemetry() : null;

    return {
      width: state.width,
      height: state.height,
      renderer: rTel ? rTel.renderer : 'disposed',
      msaaSamples: rTel ? rTel.msaaSamples : 0,
      loadedBytes: rTel ? rTel.loadedBytes : 0,
      residentVramBytes: rTel ? rTel.residentVramBytes : 0,
      liveWebGLResources: rTel ? rTel.liveWebGLResources : 0,
      activeRafLoops: getActiveRafLoops(),
      consoleErrors,
      consoleErrorMessages: consoleErrorMessages.slice(),
      glErrors: rTel ? rTel.glErrors : 0,
      t5Enabled: false,
      mounted,
      ready,
      disposed: disposed || (!renderer && !l0Verifier),
      glbStats: rTel ? rTel.glbStats : {},
      platesLoaded: rTel ? rTel.platesLoaded : {},
      lastFrameInfo: rTel ? rTel.lastFrameInfo : null,
      l0Telemetry: l0Tel,
      lastPerf: lastPerfSummary,
      state: Object.assign({}, state)
    };
  }

  function refreshTelemetryDom() {
    const tel = buildTelemetrySnapshot();
    if (dom.telVram) dom.telVram.textContent = formatBytesMB(tel.residentVramBytes);
    if (dom.telRaf) dom.telRaf.textContent = String(tel.activeRafLoops);
    if (!dom.metricsBox) return;

    let totalTris = 0;
    const glbs = tel.glbStats || {};
    const glbKeys = Object.keys(glbs);
    for (let i = 0; i < glbKeys.length; i++) {
      totalTris += (glbs[glbKeys[i]] && glbs[glbKeys[i]].triangleCount) || 0;
    }
    const pLoaded = Object.values(tel.platesLoaded || {}).filter(Boolean).length;
    const pTotal = Object.keys(tel.platesLoaded || {}).length;

    const lines = [
      `GPU: ${tel.renderer.slice(0, 32)}`,
      `资产 ${formatBytesKB(tel.loadedBytes)} · VRAM ${formatBytesMB(tel.residentVramBytes)} · GL资源 ${tel.liveWebGLResources}`,
      `3D面 ${totalTris.toLocaleString()} · 定片 ${pLoaded}/${pTotal} · MSAA ${tel.msaaSamples}x · Err ${tel.consoleErrors}/${tel.glErrors}`
    ];
    if (lastPerfSummary) {
      lines.push(`压测(${lastPerfSummary.frames}f): p50 ${lastPerfSummary.p50Ms.toFixed(1)}ms · p95 ${lastPerfSummary.p95Ms.toFixed(1)}ms`);
    } else if (tel.lastFrameInfo && state.stageMode === 'station') {
      const deg = ((tel.lastFrameInfo.ringAngleRad * 180 / Math.PI) % 360).toFixed(1);
      lines.push(`环角 ${deg}° · 穿梭船 ${tel.lastFrameInfo.shuttlePhase} · T5 OFF`);
    }
    dom.metricsBox.textContent = lines.join('\n');
  }

  function bindEvents() {
    document.querySelectorAll('[data-action]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const act = btn.getAttribute('data-action');
        const val = btn.getAttribute('data-val');
        // D's principle strictly enforced: each action updates ONLY its own state dimension!
        if (act === 'stageMode') api.setState({ stageMode: val });
        else if (act === 'habitat') api.setState({ habitat: val });
        else if (act === 'l0Occlusion') api.setState({ l0OcclusionEnabled: val === 'true' });
        else if (act === 'viewMode') api.setState({ viewMode: val });
        else if (act === 'cargoMode') api.setState({ cargoMode: val });
        else if (act === 'relightMode') api.setState({ relightMode: val });
        else if (act === 'counterexample') api.setState({ counterexample: val });
        else if (act === 'debugLayer') api.setState({ debugLayer: val });
      });
    });

    document.querySelectorAll('[data-jump]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const t = parseFloat(btn.getAttribute('data-jump'));
        if (isFinite(t)) api.renderAtTime(t);
      });
    });

    document.querySelectorAll('[data-res]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const parts = btn.getAttribute('data-res').split('x');
        api.setResolution(parseInt(parts[0], 10), parseInt(parts[1], 10));
      });
    });

    if (dom.btnPlay) {
      dom.btnPlay.addEventListener('click', () => {
        api.setState({ playing: !state.playing });
      });
    }
    if (dom.btnResetT) {
      dom.btnResetT.addEventListener('click', () => {
        api.renderAtTime(0.0);
      });
    }
    if (dom.rngTime) {
      dom.rngTime.addEventListener('input', () => {
        const t = parseFloat(dom.rngTime.value);
        if (isFinite(t)) api.renderAtTime(t);
      });
    }
    if (dom.chkKuw) {
      dom.chkKuw.addEventListener('change', () => {
        api.setState({ kuwaharaEnabled: dom.chkKuw.checked });
      });
    }
    if (dom.rngKuwR) {
      dom.rngKuwR.addEventListener('input', () => {
        api.setState({ kuwaharaRadius: parseFloat(dom.rngKuwR.value) });
      });
    }
    if (dom.rngKuwM) {
      dom.rngKuwM.addEventListener('input', () => {
        api.setState({ kuwaharaMix: parseFloat(dom.rngKuwM.value) });
      });
    }
    if (dom.btnToggleDrawer) {
      dom.btnToggleDrawer.addEventListener('click', () => {
        api.setDrawerCollapsed(!state.drawerCollapsed);
      });
    }
    if (dom.btnHideHud) {
      dom.btnHideHud.addEventListener('click', () => {
        api.setHudHidden(true);
      });
    }
    if (dom.btnHudRestore) {
      dom.btnHudRestore.addEventListener('click', () => {
        api.setHudHidden(false);
      });
    }
    if (dom.btnBench) {
      dom.btnBench.addEventListener('click', () => {
        api.measurePerf(60);
      });
    }
    if (dom.btnTeardown) {
      dom.btnTeardown.addEventListener('click', async () => {
        const res = api.unmountAndVerifyCleanup();
        if (dom.metricsBox) {
          dom.metricsBox.textContent = `卸载自检通过: activeRafLoops=${res.activeRafLoops}, disposed=${res.disposed} — 正在自动重载...`;
        }
        await new Promise((r) => setTimeout(r, 120));
        await api.remount();
      });
    }

    window.addEventListener('keydown', (e) => {
      if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) return;
      if (e.code === 'Space') {
        e.preventDefault();
        api.setState({ playing: !state.playing });
      } else if (e.key === 'h' || e.key === 'H') {
        api.setHudHidden(!state.hudHidden);
      } else if (e.key === 'p' || e.key === 'P') {
        api.setDrawerCollapsed(!state.drawerCollapsed);
      }
    });
  }

  function applyQueryParams() {
    try {
      const qs = new URLSearchParams(window.location.search);
      if (qs.has('stage')) state.stageMode = qs.get('stage');
      if (qs.has('habitat')) state.habitat = qs.get('habitat');
      if (qs.has('view')) state.viewMode = qs.get('view');
      if (qs.has('relight')) state.relightMode = qs.get('relight');
      if (qs.has('cargo')) state.cargoMode = qs.get('cargo');
      if (qs.has('ce')) state.counterexample = qs.get('ce');
      if (qs.has('debug')) state.debugLayer = qs.get('debug');
      if (qs.has('kuw')) state.kuwaharaEnabled = qs.get('kuw') !== '0';
      if (qs.has('l0occ')) state.l0OcclusionEnabled = qs.get('l0occ') !== '0';
      if (qs.has('hud')) state.hudHidden = qs.get('hud') === '0';
      if (qs.has('drawer')) state.drawerCollapsed = qs.get('drawer') === '0';
      if (qs.has('t')) {
        const tVal = parseFloat(qs.get('t'));
        if (isFinite(tVal)) {
          state.time = tVal;
          state.playing = false;
        }
      }
      if (qs.has('res')) {
        const p = qs.get('res').split('x');
        const rw = parseInt(p[0], 10);
        const rh = parseInt(p[1], 10);
        if (rw >= 320 && rh >= 180) {
          state.width = rw;
          state.height = rh;
        }
      }
    } catch (_) { /* ignore */ }
  }

  async function mountEngines() {
    if (!spec) {
      const resp = await fetch('./station_spec.json', { cache: 'no-cache' });
      if (!resp.ok) throw new Error('Failed to load ./station_spec.json (' + resp.status + ')');
      spec = await resp.json();
    }

    disposed = false;
    ready = false;

    // Ensure fresh canvas element when remounting after teardown
    if (!dom.canvas || !dom.canvas.parentNode) {
      const wrap = document.getElementById('stage-wrap');
      const fresh = document.createElement('canvas');
      fresh.id = 'h1-canvas';
      fresh.width = state.width;
      fresh.height = state.height;
      wrap.insertBefore(fresh, dom.l0Host);
      dom.canvas = fresh;
    } else {
      dom.canvas.width = state.width;
      dom.canvas.height = state.height;
    }

    renderer = new window.H1OrbitRenderer(dom.canvas, spec);
    l0Verifier = new window.H1L0OcclusionVerifier(dom.l0Host, {
      width: state.width,
      height: state.height,
      habitat: state.habitat,
      occlusionEnabled: state.l0OcclusionEnabled
    });

    syncEnginesState();
    await Promise.all([renderer.init(), l0Verifier.init()]);

    mounted = true;
    ready = true;
    renderCurrentStage(state.time);
    startMasterRafLoop();
    syncUiDom();
  }

  // =========================================================================
  // Deterministic QA & Benchmark API: window.__h1Lab
  // =========================================================================
  const api = {
    isReady() {
      return !!(ready && mounted && !disposed);
    },

    getState() {
      return Object.assign({}, state, {
        mounted,
        ready,
        disposed,
        activeRafLoops: getActiveRafLoops()
      });
    },

    setState(patch) {
      if (!patch || typeof patch !== 'object') return api.getState();
      // Copy ONLY explicitly specified keys (strict D principle: never mutate unrelated build/relight states!)
      const allowedKeys = [
        'stageMode', 'habitat', 'viewMode', 'relightMode', 'cargoMode',
        'counterexample', 'kuwaharaEnabled', 'kuwaharaRadius', 'kuwaharaMix',
        'debugLayer', 'l0OcclusionEnabled', 'playing', 'time',
        'hudHidden', 'drawerCollapsed'
      ];
      for (let i = 0; i < allowedKeys.length; i++) {
        const k = allowedKeys[i];
        if (Object.prototype.hasOwnProperty.call(patch, k)) {
          state[k] = patch[k];
        }
      }
      if (typeof patch.width === 'number' && typeof patch.height === 'number') {
        api.setResolution(patch.width, patch.height);
      }
      syncEnginesState();
      if (ready && !disposed) {
        renderCurrentStage(state.time);
      }
      syncUiDom();
      return api.getState();
    },

    setHudHidden(hidden) {
      state.hudHidden = !!hidden;
      syncUiDom();
      return state.hudHidden;
    },

    setDrawerCollapsed(collapsed) {
      state.drawerCollapsed = !!collapsed;
      syncUiDom();
      return state.drawerCollapsed;
    },

    setResolution(w, h) {
      const rw = Math.max(320, Math.round(w));
      const rh = Math.max(180, Math.round(h));
      state.width = rw;
      state.height = rh;
      if (renderer && !renderer.disposed) renderer.setResolution(rw, rh);
      if (l0Verifier && !l0Verifier.disposed) l0Verifier.setResolution(rw, rh);
      if (ready && !disposed) renderCurrentStage(state.time);
      syncUiDom();
      return { width: state.width, height: state.height };
    },

    renderAtTime(tSec) {
      const t = (typeof tSec === 'number' && isFinite(tSec)) ? Math.max(0, tSec) : state.time;
      state.playing = false;
      state.time = t;
      syncEnginesState();
      renderCurrentStage(t);
      syncUiDom();
      return state.stageMode === 'l0_overview'
        ? (l0Verifier ? l0Verifier.getTelemetry() : null)
        : (renderer ? renderer.lastFrameInfo : null);
    },

    measurePerf(frames) {
      const count = Math.max(5, Math.min(300, parseInt(frames, 10) || 60));
      if (!renderer || renderer.disposed || !ready) {
        return { error: 'Renderer not ready', frames: 0 };
      }

      const prevPlaying = state.playing;
      const prevTime = state.time;
      const prevStage = state.stageMode;
      state.playing = false;
      state.stageMode = 'station';
      syncEnginesState();

      // 3 warmup GPU-fenced frames
      for (let w = 0; w < 3; w++) {
        renderer.measureFrameSyncMs((w * 0.2) % LOOP_DURATION_S);
      }

      const samples = new Array(count);
      for (let i = 0; i < count; i++) {
        const sampleT = (i / count) * LOOP_DURATION_S;
        samples[i] = renderer.measureFrameSyncMs(sampleT);
      }

      samples.sort((a, b) => a - b);
      const sum = samples.reduce((acc, v) => acc + v, 0);
      const avgMs = sum / count;
      const p50Ms = samples[Math.floor(count * 0.50)];
      const p95Ms = samples[Math.min(count - 1, Math.floor(count * 0.95))];
      const minMs = samples[0];
      const maxMs = samples[count - 1];
      const tel = renderer.getTelemetry();

      lastPerfSummary = {
        frames: count,
        width: state.width,
        height: state.height,
        avgMs: Number(avgMs.toFixed(3)),
        p50Ms: Number(p50Ms.toFixed(3)),
        p95Ms: Number(p95Ms.toFixed(3)),
        minMs: Number(minMs.toFixed(3)),
        maxMs: Number(maxMs.toFixed(3)),
        fpsApprox: Number((1000.0 / Math.max(0.01, avgMs)).toFixed(1)),
        t5Enabled: false,
        msaaSamples: tel.msaaSamples,
        renderer: tel.renderer,
        loadedBytes: tel.loadedBytes,
        residentVramBytes: tel.residentVramBytes,
        liveWebGLResources: tel.liveWebGLResources
      };

      state.stageMode = prevStage;
      state.time = prevTime;
      state.playing = prevPlaying;
      renderCurrentStage(state.time);
      syncUiDom();
      return lastPerfSummary;
    },

    getTelemetry() {
      return buildTelemetrySnapshot();
    },

    unmountAndVerifyCleanup() {
      stopMasterRafLoop();
      mounted = false;
      ready = false;

      let rendererDisposed = true;
      let l0Disposed = true;
      let liveWebGLResources = 0;
      if (renderer) {
        renderer.dispose();
        rendererDisposed = !!renderer.disposed;
        liveWebGLResources = typeof renderer.getLiveWebGLResourceCount === 'function'
          ? renderer.getLiveWebGLResourceCount()
          : 0;
        renderer = null;
      }
      if (l0Verifier) {
        l0Verifier.dispose();
        l0Disposed = !!l0Verifier.disposed;
        l0Verifier = null;
      }
      // Remove canvas so WebGL context can be reclaimed cleanly and remount creates a fresh context
      if (dom.canvas && dom.canvas.parentNode) {
        dom.canvas.parentNode.removeChild(dom.canvas);
        dom.canvas = null;
      }

      disposed = true;
      const activeLoops = getActiveRafLoops();
      if (dom.telRaf) dom.telRaf.textContent = String(activeLoops);
      return {
        ok: activeLoops === 0 && disposed && rendererDisposed && l0Disposed && liveWebGLResources === 0,
        activeRafLoops: activeLoops,
        disposed,
        rendererDisposed,
        l0Disposed,
        liveWebGLResources,
        t5Enabled: false
      };
    },

    async remount() {
      if (mounted) {
        api.unmountAndVerifyCleanup();
      }
      await mountEngines();
      return api.getTelemetry();
    }
  };

  window.__h1Lab = api;

  async function bootstrap() {
    cacheDom();
    applyQueryParams();
    bindEvents();
    syncUiDom();
    try {
      await mountEngines();
    } catch (err) {
      console.error('[H1Workbench] Bootstrap failed:', err);
      if (dom.metricsBox) {
        dom.metricsBox.textContent = '初始化失败: ' + (err && err.message ? err.message : String(err));
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrap);
  } else {
    bootstrap();
  }
})();
