/**
 * Starfire 06 H2 Compare — Workbench UI & Deterministic Headless QA Harness
 * Exposes window.__h2Compare for automated Playwright verification.
 */
(function (global) {
  'use strict';

  async function boot() {
    const qs = new URLSearchParams(location.search);
    const isHeadless = qs.get('headless') === '1';
    if (isHeadless) document.body.classList.add('headless');

    const canvas = document.getElementById('gl');
    const w = parseInt(qs.get('w') || '1280', 10);
    const h = parseInt(qs.get('h') || '720', 10);
    canvas.width = w;
    canvas.height = h;

    const renderer = new global.H2CompareRenderer(canvas);
    await renderer.init();

    // Optional URL param for quick fallback-to-P or preset launch
    if (qs.get('candidate')) renderer.setState({ cowlCandidate: qs.get('candidate') });
    if (qs.get('shader')) renderer.setState({ shaderMode: qs.get('shader') });
    if (qs.get('cam')) renderer.setState({ cameraId: qs.get('cam') });
    if (qs.get('sun')) renderer.setState({ sunPreset: qs.get('sun') });

    renderer.render();

    let playing = false;
    let rafId = 0;
    let activeRafLoops = 0;
    let lastTs = 0;

    function stopLoop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
        activeRafLoops = 0;
      }
      playing = false;
    }

    function tick(ts) {
      if (!playing || renderer.disposed) {
        rafId = 0;
        activeRafLoops = 0;
        return;
      }
      if (lastTs > 0) {
        const dt = Math.min(0.1, (ts - lastTs) / 1000.0);
        renderer.state.timeSec = (renderer.state.timeSec + dt) % 10.0;
        const rng = document.getElementById('rngTime');
        if (rng) rng.value = renderer.state.timeSec.toFixed(2);
        const tv = document.getElementById('tVal');
        if (tv) tv.textContent = renderer.state.timeSec.toFixed(2);
      }
      lastTs = ts;
      renderer.render();
      rafId = requestAnimationFrame(tick);
    }

    function updateHud() {
      const diag = document.getElementById('diag');
      if (!diag) return;
      const st = renderer.state;
      const fs = renderer.lastFrameStats;
      const rs = renderer.getResourceStats();
      const env = renderer.getTelemetryEnv();
      diag.textContent =
        `Backend: ${env.renderer}\n` +
        `Canvas: ${fs.width}x${fs.height} | Draws: ${fs.draws} (Shad ${fs.shadowDraws} + Main ${fs.mainDraws})\n` +
        `Tris: ${fs.tris.toLocaleString()} | Handles: ${rs.totalHandles} (VRAM ~${rs.textureVramMB} MB)\n` +
        `Cowl: ${st.cowlCandidate} | Shader: ${st.shaderMode} | Diag: ${st.diagMode}\n` +
        `Cam: ${st.inspectView === 'spec' ? st.cameraId : st.inspectView} | Sun: ${st.sunPreset} | Cargo: ${st.cargoInstalled}`;
    }
    updateHud();

    // Wire UI controls if visible
    const byId = (id) => document.getElementById(id);
    const controls = [
      'selCandidate', 'selShader', 'selCam', 'selInspect', 'selSun',
      'selDiag', 'selLayer', 'selRing', 'rngTime', 'chkCargo',
      'chkOpaque', 'chkLegacyCowl', 'chkBugCamB', 'chkBugDoubleT', 'chkBugFreeze',
    ];

    function syncFromUi() {
      const s = {
        cowlCandidate: byId('selCandidate').value,
        shaderMode: byId('selShader').value,
        cameraId: byId('selCam').value,
        inspectView: byId('selInspect').value,
        sunPreset: byId('selSun').value,
        diagMode: parseInt(byId('selDiag').value, 10),
        layerFilter: byId('selLayer').value,
        ringMode: byId('selRing').value,
        timeSec: parseFloat(byId('rngTime').value),
        cargoInstalled: byId('chkCargo').checked,
        forceShuttleOpaque: byId('chkOpaque').checked,
        forceH1LegacyOnCowl: byId('chkLegacyCowl').checked,
        bugCamBWrongLight: byId('chkBugCamB').checked,
        bugCowlDoubleTranslate: byId('chkBugDoubleT').checked,
        bugOchreStaticFreeze: byId('chkBugFreeze').checked,
      };
      byId('tVal').textContent = s.timeSec.toFixed(2);
      renderer.setState(s);
      renderer.render();
      updateHud();
    }

    for (const id of controls) {
      const el = byId(id);
      if (el) {
        el.addEventListener('change', syncFromUi);
        el.addEventListener('input', syncFromUi);
      }
    }

    const btnPlay = byId('btnPlay');
    if (btnPlay) {
      btnPlay.addEventListener('click', () => {
        if (playing) {
          stopLoop();
          btnPlay.textContent = '播放 10s 循环';
        } else {
          playing = true;
          lastTs = 0;
          activeRafLoops = 1;
          rafId = requestAnimationFrame(tick);
          btnPlay.textContent = '暂停';
        }
      });
    }
    const btnReset = byId('btnReset');
    if (btnReset) {
      btnReset.addEventListener('click', () => {
        stopLoop();
        renderer.resetBaseline();
        byId('selCandidate').value = 'P';
        byId('selShader').value = 'f3';
        byId('selCam').value = 'camera_A';
        byId('selInspect').value = 'spec';
        byId('selSun').value = 'sun_default';
        byId('selDiag').value = '0';
        byId('selLayer').value = 'all';
        byId('selRing').value = 'full';
        byId('rngTime').value = '0';
        byId('chkCargo').checked = false;
        byId('chkOpaque').checked = false;
        byId('chkLegacyCowl').checked = false;
        byId('chkBugCamB').checked = false;
        byId('chkBugDoubleT').checked = false;
        byId('chkBugFreeze').checked = false;
        byId('tVal').textContent = '0.00';
        renderer.render();
        updateHud();
      });
    }

    // Deterministic Headless QA API
    global.__h2Compare = {
      ready: true,
      renderer,
      availability: renderer.availability,
      initTimingMs: renderer.initTimingMs,
      resetBaseline() {
        stopLoop();
        renderer.resetBaseline();
        renderer.render();
        return { ...renderer.lastFrameStats };
      },
      setState(patch) {
        renderer.setState(patch);
        renderer.render();
        return { ...renderer.lastFrameStats };
      },
      renderAt(tSec) {
        renderer.render(tSec);
        return { ...renderer.lastFrameStats };
      },
      resize(width, height) {
        renderer.resize(width, height);
        renderer.render();
      },
      getDataUrl() {
        return canvas.toDataURL('image/png');
      },
      captureState(patch) {
        if (patch) renderer.setState(patch);
        renderer.render();
        return canvas.toDataURL('image/png');
      },
      snapshotAt(tSec) {
        renderer.render(tSec);
        return canvas.toDataURL('image/png');
      },
      resetStateOnly() {
        stopLoop();
        renderer.resetBaseline();
      },
      countMagentaPixels() {
        const gl = renderer.gl;
        const cw = canvas.width, ch = canvas.height;
        const buf = new Uint8Array(cw * ch * 4);
        gl.readPixels(0, 0, cw, ch, gl.RGBA, gl.UNSIGNED_BYTE, buf);
        let count = 0;
        let minX = cw, maxX = -1, minY = ch, maxY = -1;
        for (let y = 0; y < ch; y++) {
          for (let x = 0; x < cw; x++) {
            const idx = (y * cw + x) * 4;
            if (buf[idx] > 200 && buf[idx + 1] < 50 && buf[idx + 2] > 200) {
              count++;
              if (x < minX) minX = x;
              if (x > maxX) maxX = x;
              if (y < minY) minY = y;
              if (y > maxY) maxY = y;
            }
          }
        }
        return {
          pixels: count,
          totalPixels: cw * ch,
          pctFrame: Number((100.0 * count / Math.max(1, cw * ch)).toFixed(4)),
          bboxPx: count > 0 ? [minX, ch - 1 - maxY, maxX, ch - 1 - minY] : null,
          bboxW: count > 0 ? (maxX - minX + 1) : 0,
          bboxH: count > 0 ? (maxY - minY + 1) : 0,
        };
      },
      measureSwapLatency(targetCandidate, repeats = 6) {
        const gl = renderer.gl;
        const px = new Uint8Array(4);
        const orig = renderer.state.cowlCandidate;
        const times = [];
        for (let i = 0; i < repeats; i++) {
          renderer.setState({ cowlCandidate: orig });
          renderer.render();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
          const t0 = performance.now();
          renderer.setState({ cowlCandidate: targetCandidate });
          renderer.render();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
          times.push(performance.now() - t0);
        }
        renderer.setState({ cowlCandidate: orig });
        renderer.render();
        const sorted = [...times].sort((a, b) => a - b);
        return {
          from: orig,
          to: targetCandidate,
          repeats,
          p50Ms: Number(sorted[Math.floor(sorted.length / 2)].toFixed(2)),
          maxMs: Number(sorted[sorted.length - 1].toFixed(2)),
        };
      },
      benchmarkSync(frames, advanceTime) {
        return renderer.benchmarkSync(frames || 16, advanceTime !== false);
      },
      getResourceStats() {
        return { ...renderer.getResourceStats(), activeRafLoops };
      },
      getTelemetryEnv() {
        return renderer.getTelemetryEnv();
      },
      disposeAndVerify() {
        stopLoop();
        const before = { ...renderer.getResourceStats(), activeRafLoops };
        renderer.dispose();
        const after = { ...renderer.getResourceStats(), activeRafLoops };
        return { before, after, zeroLeak: after.totalHandles === 0 && after.activeRafLoops === 0 };
      },
    };
  }

  boot().catch((err) => {
    console.error('H2Compare boot failed:', err);
    const diag = document.getElementById('diag');
    if (diag) diag.textContent = 'BOOT ERROR: ' + err.message;
  });
})(window);
