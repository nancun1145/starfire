/**
 * Module 5: KTX2 / Basis Universal GPU Compressed Texture Benchmark & Interactive WebGL2 Comparator
 * Public API: window.TechLabM5 = { create(containerEl, options) }
 *
 * Renders genuine WebGL2 GPU-uploaded textures:
 *  - Original WebP (RGBA8 uncompressed, 4.0 B/px -> 15.50 MB VRAM)
 *  - KTX2 UASTC + Zstd (transcoded to native BC7 / ASTC 4x4, 1.0 B/px -> 3.88 MB VRAM, 4x reduction)
 *  - KTX2 ETC1S + BasisLZ (transcoded to native ETC2 / BC1, 0.5 B/px -> 1.94 MB VRAM, 8x reduction)
 */
(function (root) {
  'use strict';

  const CURRENT_SCRIPT_SRC = (typeof document !== 'undefined' && document.currentScript)
    ? document.currentScript.src
    : '';

  function inferBasePath() {
    if (CURRENT_SCRIPT_SRC) {
      return CURRENT_SCRIPT_SRC.slice(0, CURRENT_SCRIPT_SRC.lastIndexOf('/') + 1);
    }
    return './';
  }

  function loadScriptOnce(url, globalCheck) {
    if (globalCheck()) return Promise.resolve();
    return new Promise(function (resolve, reject) {
      const existing = document.querySelector('script[data-m5-src="' + url + '"]');
      if (existing) {
        if (globalCheck()) return resolve();
        existing.addEventListener('load', function () { resolve(); });
        existing.addEventListener('error', reject);
        return;
      }
      const s = document.createElement('script');
      s.src = url;
      s.async = false;
      s.setAttribute('data-m5-src', url);
      s.onload = function () { resolve(); };
      s.onerror = function (e) { reject(new Error('Failed to load script: ' + url)); };
      document.head.appendChild(s);
    });
  }

  const HOTSPOTS = [
    { id: 'cliff', name: 'A. Ochre Cliff Impasto', u: 0.1376, v: 0.7143, desc: 'Palette-knife rock ridges & high-contrast warm shadows' },
    { id: 'river', name: 'B. Emerald River & Reeds', u: 0.5915, v: 0.7474, desc: 'Subtle water ripples, reed verticals & sand gradient' },
    { id: 'horizon', name: 'C. Olive Trees & Horizon', u: 0.6027, v: 0.2249, desc: 'Distant misty hills, fine olive foliage & sky transitions' },
  ];

  const VERT_SRC = `#version 300 es
  precision highp float;
  const vec2 POS[4] = vec2[4](
    vec2(-1.0, -1.0),
    vec2( 1.0, -1.0),
    vec2(-1.0,  1.0),
    vec2( 1.0,  1.0)
  );
  out vec2 vUv;
  void main() {
    vec2 p = POS[gl_VertexID];
    vUv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
    gl_Position = vec4(p, 0.0, 1.0);
  }`;

  const FRAG_SRC = `#version 300 es
  precision highp float;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uTex0; // WebP
  uniform sampler2D uTex1; // UASTC
  uniform sampler2D uTex2; // ETC1S

  uniform int uLeftIdx;
  uniform int uRightIdx;
  uniform int uMode;         // 0 = split+loupe, 1 = 10x diff heatmap, 2 = full 200% zoom split
  uniform float uSplitX;     // 0..1
  uniform vec2 uLoupeUv;     // 0..1 focal point
  uniform float uZoom;       // 2.0, 3.0, 4.0
  uniform int uShowLoupe;    // 0 or 1
  uniform vec2 uCanvasSize;
  uniform vec2 uTexSize;

  vec3 sampleIdx(int idx, vec2 uv, bool nearest) {
    vec2 suv = clamp(uv, vec2(0.0), vec2(1.0));
    if (nearest) {
      suv = (floor(suv * uTexSize) + 0.5) / uTexSize;
    }
    if (idx == 0) return texture(uTex0, suv).rgb;
    if (idx == 1) return texture(uTex1, suv).rgb;
    return texture(uTex2, suv).rgb;
  }

  vec3 heatmap(float t) {
    // Perceptual dark-indigo -> crimson -> gold -> white ramp
    t = clamp(t, 0.0, 1.0);
    vec3 c0 = vec3(0.05, 0.04, 0.14);
    vec3 c1 = vec3(0.55, 0.10, 0.38);
    vec3 c2 = vec3(0.93, 0.45, 0.12);
    vec3 c3 = vec3(0.99, 0.94, 0.68);
    if (t < 0.33) return mix(c0, c1, t / 0.33);
    if (t < 0.66) return mix(c1, c2, (t - 0.33) / 0.33);
    return mix(c2, c3, (t - 0.66) / 0.34);
  }

  void main() {
    vec2 px = vUv * uCanvasSize;
    vec3 color;

    if (uMode == 1) {
      // Full-frame 10x amplified absolute error heatmap (Left vs Right)
      vec3 a = sampleIdx(uLeftIdx, vUv, false);
      vec3 b = sampleIdx(uRightIdx, vUv, false);
      vec3 d = abs(a - b);
      float err = max(d.r, max(d.g, d.b)) * 10.0;
      color = heatmap(err);
    } else if (uMode == 2) {
      // Full-viewport 200%+ nearest-neighbor zoom centered on uLoupeUv
      vec2 relPx = px - (uCanvasSize * 0.5);
      vec2 texUv = uLoupeUv + (relPx / uZoom) / uTexSize;
      bool isLeft = vUv.x < uSplitX;
      color = sampleIdx(isLeft ? uLeftIdx : uRightIdx, texUv, true);
      if (abs(vUv.x - uSplitX) * uCanvasSize.x < 1.5) {
        color = vec3(0.92, 0.72, 0.36);
      }
    } else {
      // Split-screen wipe + crisp split loupe magnifier inset
      bool isLeft = vUv.x < uSplitX;
      color = sampleIdx(isLeft ? uLeftIdx : uRightIdx, vUv, false);
      if (abs(vUv.x - uSplitX) * uCanvasSize.x < 1.5) {
        color = vec3(0.92, 0.72, 0.36);
      }

      if (uShowLoupe == 1) {
        // Draw crosshair box around uLoupeUv on main view
        vec2 boxSize = vec2(260.0, 170.0);
        vec2 boxCenter = vec2(uCanvasSize.x - 150.0, 106.0);
        vec2 targetPx = uLoupeUv * uCanvasSize;
        vec2 srcHalf = (boxSize * 0.5) / uZoom * (uCanvasSize / uTexSize);
        vec2 dTarget = abs(px - targetPx);
        bool onTargetBorder = (dTarget.x < srcHalf.x + 1.5 && dTarget.y < srcHalf.y + 1.5)
                           && (dTarget.x > srcHalf.x - 1.5 || dTarget.y > srcHalf.y - 1.5);
        if (onTargetBorder) {
          color = vec3(0.92, 0.72, 0.36);
        }

        // Loupe inset panel in top-right corner
        vec2 dBox = px - boxCenter;
        if (abs(dBox.x) <= boxSize.x * 0.5 + 2.0 && abs(dBox.y) <= boxSize.y * 0.5 + 2.0) {
          if (abs(dBox.x) > boxSize.x * 0.5 || abs(dBox.y) > boxSize.y * 0.5) {
            color = vec3(0.86, 0.66, 0.34);
          } else {
            vec2 texUv = uLoupeUv + (dBox / uZoom) / uTexSize;
            bool lSide = dBox.x < 0.0;
            color = sampleIdx(lSide ? uLeftIdx : uRightIdx, texUv, true);
            if (abs(dBox.x) < 1.0) {
              color = vec3(0.92, 0.72, 0.36);
            }
          }
        }
      }
    }

    fragColor = vec4(color, 1.0);
  }`;

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      const log = gl.getShaderInfoLog(sh);
      gl.deleteShader(sh);
      throw new Error('Shader compile failed: ' + log);
    }
    return sh;
  }

  function createProgram(gl) {
    const vs = compileShader(gl, gl.VERTEX_SHADER, VERT_SRC);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, FRAG_SRC);
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error('Program link failed: ' + gl.getProgramInfoLog(prog));
    }
    return prog;
  }

  function injectStyles() {
    if (document.getElementById('techlab-m5-styles')) return;
    const style = document.createElement('style');
    style.id = 'techlab-m5-styles';
    style.textContent = `
      .m5-root {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        color: #ece6da;
        background: #0d1015;
        border: 1px solid rgba(212, 162, 89, 0.25);
        border-radius: 12px;
        padding: 18px 20px;
        box-sizing: border-box;
      }
      .m5-root * { box-sizing: border-box; }
      .m5-header {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        border-bottom: 1px solid rgba(212, 162, 89, 0.18);
        padding-bottom: 12px;
        margin-bottom: 14px;
      }
      .m5-title {
        margin: 0;
        font-size: 18px;
        font-weight: 700;
        color: #f3dfb8;
        letter-spacing: 0.02em;
      }
      .m5-subtitle {
        margin: 3px 0 0;
        font-size: 12px;
        color: #9ba5b4;
      }
      .m5-ext-bar {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        align-items: center;
      }
      .m5-pill {
        font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
        font-size: 11px;
        padding: 3px 8px;
        border-radius: 999px;
        border: 1px solid rgba(255,255,255,0.12);
        background: rgba(255,255,255,0.04);
        color: #7c8594;
      }
      .m5-pill.ok {
        border-color: rgba(52, 211, 153, 0.45);
        background: rgba(16, 185, 129, 0.14);
        color: #6ee7b7;
      }
      .m5-pill.active-target {
        border-color: rgba(245, 158, 11, 0.65);
        background: rgba(245, 158, 11, 0.18);
        color: #fcd34d;
      }
      .m5-toolbar {
        display: flex;
        flex-wrap: wrap;
        gap: 8px 12px;
        align-items: center;
        margin-bottom: 10px;
        padding: 10px 12px;
        background: #141922;
        border-radius: 8px;
        border: 1px solid rgba(255,255,255,0.07);
        font-size: 12px;
      }
      .m5-group {
        display: flex;
        align-items: center;
        gap: 6px;
      }
      .m5-label {
        color: #9ba5b4;
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 0.04em;
      }
      .m5-select, .m5-btn {
        background: #1d2431;
        color: #ece6da;
        border: 1px solid rgba(212, 162, 89, 0.3);
        border-radius: 6px;
        padding: 5px 9px;
        font-size: 12px;
        cursor: pointer;
      }
      .m5-btn:hover { background: #273041; border-color: rgba(212, 162, 89, 0.6); }
      .m5-btn.primary {
        background: linear-gradient(135deg, #b88234, #d4a259);
        color: #111318;
        font-weight: 600;
        border: none;
      }
      .m5-btn.active {
        background: rgba(212, 162, 89, 0.25);
        border-color: #d4a259;
        color: #f8e4be;
      }
      .m5-viewport-wrap {
        position: relative;
        width: 100%;
        aspect-ratio: 16 / 9;
        background: #07090d;
        border-radius: 10px;
        overflow: hidden;
        border: 1px solid rgba(212, 162, 89, 0.28);
        user-select: none;
        cursor: ew-resize;
      }
      .m5-canvas {
        width: 100%;
        height: 100%;
        display: block;
      }
      .m5-badge-overlay {
        position: absolute;
        bottom: 10px;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 11px;
        font-weight: 600;
        background: rgba(10, 13, 18, 0.82);
        border: 1px solid rgba(212, 162, 89, 0.4);
        color: #f3dfb8;
        pointer-events: none;
      }
      .m5-badge-left { left: 10px; }
      .m5-badge-right { right: 10px; }
      .m5-badge-loupe {
        position: absolute;
        top: 8px;
        right: 12px;
        font-size: 10px;
        font-family: ui-monospace, Menlo, monospace;
        background: rgba(10, 13, 18, 0.85);
        padding: 2px 7px;
        border-radius: 4px;
        color: #fcd34d;
        pointer-events: none;
      }
      .m5-grid-2 {
        display: grid;
        grid-template-columns: 1fr 1.45fr;
        gap: 14px;
        margin-top: 14px;
      }
      @media (max-width: 900px) {
        .m5-grid-2 { grid-template-columns: 1fr; }
      }
      .m5-card {
        background: #141922;
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 9px;
        padding: 12px 14px;
      }
      .m5-card h4 {
        margin: 0 0 10px;
        font-size: 13px;
        color: #f3dfb8;
        letter-spacing: 0.02em;
      }
      .m5-vram-row { margin-bottom: 10px; }
      .m5-vram-meta {
        display: flex;
        justify-content: space-between;
        font-size: 12px;
        margin-bottom: 4px;
      }
      .m5-vram-track {
        height: 12px;
        background: rgba(255,255,255,0.06);
        border-radius: 6px;
        overflow: hidden;
      }
      .m5-vram-fill {
        height: 100%;
        border-radius: 6px;
        transition: width 0.35s ease;
      }
      .m5-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 12px;
        font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
      }
      .m5-table th, .m5-table td {
        padding: 6px 8px;
        text-align: right;
        border-bottom: 1px solid rgba(255,255,255,0.06);
      }
      .m5-table th:first-child, .m5-table td:first-child { text-align: left; }
      .m5-table th {
        color: #9ba5b4;
        font-weight: 600;
        font-size: 11px;
      }
      .m5-status {
        margin-top: 8px;
        font-size: 11px;
        color: #9ba5b4;
        font-family: ui-monospace, Menlo, monospace;
      }
    `;
    document.head.appendChild(style);
  }

  function median(arr) {
    if (!arr.length) return 0;
    const s = arr.slice().sort(function (a, b) { return a - b; });
    const mid = Math.floor(s.length / 2);
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) * 0.5;
  }

  function mean(arr) {
    if (!arr.length) return 0;
    return arr.reduce(function (a, b) { return a + b; }, 0) / arr.length;
  }

  function create(containerEl, options) {
    if (!containerEl) throw new Error('TechLabM5.create requires a containerEl');
    injectStyles();

    const opts = options || {};
    const basePath = (opts.basePath || inferBasePath()).replace(/\/?$/, '/');
    const webpUrl = opts.webpUrl || (basePath + '../../assets/scenes_e/bronze_land_cinema_exp/hd2k/l2_base_wild_2k.webp');
    const uastcUrl = opts.uastcUrl || (basePath + 'assets/l2_base_wild_2k_uastc.ktx2');
    const etc1sUrl = opts.etc1sUrl || (basePath + 'assets/l2_base_wild_2k_etc1s.ktx2');
    const metricsUrl = opts.metricsUrl || (basePath + 'm5_metrics.json');

    containerEl.innerHTML = '';
    const root = document.createElement('div');
    root.className = 'm5-root';
    root.innerHTML = `
      <div class="m5-header">
        <div>
          <h3 class="m5-title">Module 5 · KTX2 / Basis Universal GPU Compressed Texture Lab</h3>
          <p class="m5-subtitle" data-m5-renderer>Initializing WebGL2 &amp; Khronos WASM Transcoder…</p>
        </div>
        <div class="m5-ext-bar" data-m5-exts></div>
      </div>

      <div class="m5-toolbar">
        <div class="m5-group">
          <span class="m5-label">Left</span>
          <select class="m5-select" data-m5-left>
            <option value="0" selected>Original WebP (RGBA8)</option>
            <option value="1">KTX2 UASTC+Zstd</option>
            <option value="2">KTX2 ETC1S+BasisLZ</option>
          </select>
        </div>
        <div class="m5-group">
          <span class="m5-label">Right</span>
          <select class="m5-select" data-m5-right>
            <option value="0">Original WebP (RGBA8)</option>
            <option value="1" selected>KTX2 UASTC+Zstd</option>
            <option value="2">KTX2 ETC1S+BasisLZ</option>
          </select>
        </div>
        <div class="m5-group">
          <span class="m5-label">View</span>
          <button class="m5-btn active" data-m5-mode="0">Split + 200% Loupe</button>
          <button class="m5-btn" data-m5-mode="2">Full 200% Zoom</button>
          <button class="m5-btn" data-m5-mode="1">10× Diff Heatmap</button>
        </div>
        <div class="m5-group">
          <span class="m5-label">Hotspot</span>
          <button class="m5-btn active" data-m5-hotspot="0">A. Cliff</button>
          <button class="m5-btn" data-m5-hotspot="1">B. River</button>
          <button class="m5-btn" data-m5-hotspot="2">C. Horizon</button>
          <button class="m5-btn" data-m5-zoom="2">200%</button>
          <button class="m5-btn" data-m5-zoom="4">400%</button>
        </div>
        <div class="m5-group" style="margin-left:auto;">
          <button class="m5-btn primary" data-m5-runbench>Run 5-Trial GPU Bench</button>
        </div>
      </div>

      <div class="m5-viewport-wrap" data-m5-wrap>
        <canvas class="m5-canvas" data-m5-canvas width="1280" height="720"></canvas>
        <div class="m5-badge-overlay m5-badge-left" data-m5-badge-left>Left: Original WebP</div>
        <div class="m5-badge-overlay m5-badge-right" data-m5-badge-right>Right: KTX2 UASTC</div>
        <div class="m5-badge-loupe" data-m5-badge-loupe>200% SPLIT LOUPE · A. Ochre Cliff Impasto</div>
      </div>

      <div class="m5-grid-2">
        <div class="m5-card">
          <h4>GPU VRAM Footprint (2688×1512 Single Layer &amp; 4-Layer Scene)</h4>
          <div data-m5-vram-bars></div>
          <div class="m5-status" data-m5-status>Loading assets…</div>
        </div>
        <div class="m5-card">
          <h4>Live WebGL2 Benchmark &amp; Pixel Fidelity Telemetry</h4>
          <table class="m5-table">
            <thead>
              <tr>
                <th>Format</th>
                <th>Disk KB</th>
                <th>GPU VRAM</th>
                <th>GPU Target</th>
                <th>Load+GPU ms</th>
                <th>PSNR / SSIM</th>
              </tr>
            </thead>
            <tbody data-m5-tbody>
              <tr><td colspan="6" style="text-align:center;color:#9ba5b4;">Waiting for WebGL2 upload…</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    `;
    containerEl.appendChild(root);

    const canvas = root.querySelector('[data-m5-canvas]');
    const wrap = root.querySelector('[data-m5-wrap]');
    const statusEl = root.querySelector('[data-m5-status]');
    const rendererEl = root.querySelector('[data-m5-renderer]');
    const extsEl = root.querySelector('[data-m5-exts]');
    const vramBarsEl = root.querySelector('[data-m5-vram-bars]');
    const tbodyEl = root.querySelector('[data-m5-tbody]');
    const badgeLeft = root.querySelector('[data-m5-badge-left]');
    const badgeRight = root.querySelector('[data-m5-badge-right]');
    const badgeLoupe = root.querySelector('[data-m5-badge-loupe]');

    const gl = canvas.getContext('webgl2', { antialias: false, preserveDrawingBuffer: true });
    if (!gl) {
      statusEl.textContent = 'WebGL2 is unavailable in this browser context.';
      return { destroy: function () {}, readyPromise: Promise.reject(new Error('No WebGL2')) };
    }

    const program = createProgram(gl);
    const vao = gl.createVertexArray();
    const uLoc = {
      uTex0: gl.getUniformLocation(program, 'uTex0'),
      uTex1: gl.getUniformLocation(program, 'uTex1'),
      uTex2: gl.getUniformLocation(program, 'uTex2'),
      uLeftIdx: gl.getUniformLocation(program, 'uLeftIdx'),
      uRightIdx: gl.getUniformLocation(program, 'uRightIdx'),
      uMode: gl.getUniformLocation(program, 'uMode'),
      uSplitX: gl.getUniformLocation(program, 'uSplitX'),
      uLoupeUv: gl.getUniformLocation(program, 'uLoupeUv'),
      uZoom: gl.getUniformLocation(program, 'uZoom'),
      uShowLoupe: gl.getUniformLocation(program, 'uShowLoupe'),
      uCanvasSize: gl.getUniformLocation(program, 'uCanvasSize'),
      uTexSize: gl.getUniformLocation(program, 'uTexSize'),
    };

    const state = {
      leftIdx: 0,
      rightIdx: 1,
      mode: 0,
      splitX: 0.5,
      loupeU: HOTSPOTS[0].u,
      loupeV: HOTSPOTS[0].v,
      hotspotLabel: HOTSPOTS[0].name,
      zoom: 2.0,
      showLoupe: 1,
      texWidth: 2688,
      texHeight: 1512,
      support: null,
      msc: null,
      textures: [null, null, null],
      buffers: { webp: null, uastc: null, etc1s: null },
      liveStats: {},
      offlineMetrics: null,
      destroyed: false,
    };

    const LABELS = ['Original WebP (RGBA8)', 'KTX2 UASTC+Zstd', 'KTX2 ETC1S+BasisLZ'];

    function render() {
      if (state.destroyed || !state.textures[0]) return;
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.useProgram(program);
      gl.bindVertexArray(vao);

      for (let i = 0; i < 3; i++) {
        gl.activeTexture(gl.TEXTURE0 + i);
        gl.bindTexture(gl.TEXTURE_2D, state.textures[i] || state.textures[0]);
      }
      gl.uniform1i(uLoc.uTex0, 0);
      gl.uniform1i(uLoc.uTex1, 1);
      gl.uniform1i(uLoc.uTex2, 2);
      gl.uniform1i(uLoc.uLeftIdx, state.leftIdx);
      gl.uniform1i(uLoc.uRightIdx, state.rightIdx);
      gl.uniform1i(uLoc.uMode, state.mode);
      gl.uniform1f(uLoc.uSplitX, state.splitX);
      gl.uniform2f(uLoc.uLoupeUv, state.loupeU, state.loupeV);
      gl.uniform1f(uLoc.uZoom, state.zoom);
      gl.uniform1i(uLoc.uShowLoupe, state.showLoupe);
      gl.uniform2f(uLoc.uCanvasSize, canvas.width, canvas.height);
      gl.uniform2f(uLoc.uTexSize, state.texWidth, state.texHeight);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      badgeLeft.textContent = 'Left: ' + LABELS[state.leftIdx];
      badgeRight.textContent = 'Right: ' + LABELS[state.rightIdx];
      const modeName = state.mode === 1 ? '10× DIFF HEATMAP' : (Math.round(state.zoom * 100) + '% SPLIT LOUPE');
      badgeLoupe.textContent = modeName + ' · ' + state.hotspotLabel;
    }

    function updateExtensionBadges() {
      if (!state.support) return;
      rendererEl.textContent = 'WebGL2 Renderer: ' + state.support.renderer;
      const e = state.support.extensions;
      const uTarget = state.liveStats.uastc ? state.liveStats.uastc.targetId : '';
      const eTarget = state.liveStats.etc1s ? state.liveStats.etc1s.targetId : '';
      const items = [
        { k: 'bptc', label: 'BPTC / BC7', ok: e.bptc, active: uTarget === 'bc7' || eTarget === 'bc7' },
        { k: 'astc', label: 'ASTC 4×4', ok: e.astc, active: uTarget === 'astc' || eTarget === 'astc' },
        { k: 'etc2', label: 'ETC2', ok: e.etc2, active: uTarget === 'etc2' || eTarget === 'etc2' },
        { k: 's3tc', label: 'S3TC / BC1-3', ok: e.s3tc, active: uTarget === 'bc1' || eTarget === 'bc1' },
        { k: 'rgtc', label: 'RGTC', ok: e.rgtc, active: false },
        { k: 'pvrtc', label: 'PVRTC', ok: e.pvrtc, active: false },
      ];
      extsEl.innerHTML = items.map(function (it) {
        const cls = it.active ? 'm5-pill active-target' : (it.ok ? 'm5-pill ok' : 'm5-pill');
        const mark = it.active ? '★ ' : (it.ok ? '✓ ' : '× ');
        return '<span class="' + cls + '">' + mark + it.label + '</span>';
      }).join('');
    }

    function updateVramAndTable() {
      const w = state.texWidth;
      const h = state.texHeight;
      const rgbaMB = (w * h * 4) / (1024 * 1024);
      const uStat = state.liveStats.uastc;
      const eStat = state.liveStats.etc1s;
      const wStat = state.liveStats.webp;

      const uVramMB = uStat ? (uStat.gpuBytes / (1024 * 1024)) : ((w * h * 1.0) / (1024 * 1024));
      const eVramMB = eStat ? (eStat.gpuBytes / (1024 * 1024)) : ((w * h * 0.5) / (1024 * 1024));

      const rows = [
        { label: 'WebP → RGBA8 (Uncompressed)', mb: rgbaMB, pct: 100, color: '#ef4444', note: '1.0× (4L: ' + (rgbaMB * 4).toFixed(1) + ' MB)' },
        { label: 'UASTC → ' + (uStat ? uStat.targetId.toUpperCase() : 'BC7/ASTC'), mb: uVramMB, pct: (uVramMB / rgbaMB) * 100, color: '#d4a259', note: (rgbaMB / uVramMB).toFixed(1) + '× less (4L: ' + (uVramMB * 4).toFixed(1) + ' MB)' },
        { label: 'ETC1S → ' + (eStat ? eStat.targetId.toUpperCase() : 'ETC2/BC1'), mb: eVramMB, pct: (eVramMB / rgbaMB) * 100, color: '#34d399', note: (rgbaMB / eVramMB).toFixed(1) + '× less (4L: ' + (eVramMB * 4).toFixed(1) + ' MB)' },
      ];
      vramBarsEl.innerHTML = rows.map(function (r) {
        return '<div class="m5-vram-row">'
          + '<div class="m5-vram-meta"><span>' + r.label + '</span><span style="color:#cbd5e1;font-family:monospace;">' + r.mb.toFixed(2) + ' MB · ' + r.note + '</span></div>'
          + '<div class="m5-vram-track"><div class="m5-vram-fill" style="width:' + Math.max(4, r.pct).toFixed(1) + '%;background:' + r.color + ';"></div></div>'
          + '</div>';
      }).join('');

      const q = (state.offlineMetrics && state.offlineMetrics.quality) || {};
      function fmtQ(key) {
        if (key === 'webp') return 'Ref (∞ / 1.000)';
        const item = q[key];
        if (!item) return '—';
        return item.psnr_db.toFixed(2) + ' dB / ' + item.ssim.toFixed(4);
      }

      const tRows = [
        {
          name: 'Original WebP',
          disk: wStat ? (wStat.diskBytes / 1024).toFixed(1) + ' KB' : '—',
          vram: rgbaMB.toFixed(2) + ' MB',
          target: 'RGBA8 (4 B/px)',
          ms: wStat ? wStat.totalMs.toFixed(1) + ' ms' : '—',
          qual: fmtQ('webp'),
        },
        {
          name: 'KTX2 UASTC+Zstd',
          disk: uStat ? (uStat.diskBytes / 1024).toFixed(1) + ' KB' : '—',
          vram: uVramMB.toFixed(2) + ' MB',
          target: uStat ? uStat.targetLabel : '—',
          ms: uStat ? uStat.totalMs.toFixed(1) + ' ms' : '—',
          qual: fmtQ('uastc'),
        },
        {
          name: 'KTX2 ETC1S+BasisLZ',
          disk: eStat ? (eStat.diskBytes / 1024).toFixed(1) + ' KB' : '—',
          vram: eVramMB.toFixed(2) + ' MB',
          target: eStat ? eStat.targetLabel : '—',
          ms: eStat ? eStat.totalMs.toFixed(1) + ' ms' : '—',
          qual: fmtQ('etc1s'),
        },
      ];
      tbodyEl.innerHTML = tRows.map(function (r) {
        return '<tr><td>' + r.name + '</td><td>' + r.disk + '</td><td>' + r.vram + '</td><td>' + r.target + '</td><td>' + r.ms + '</td><td>' + r.qual + '</td></tr>';
      }).join('');
    }

    async function loadWebpOnce(keepTexture) {
      const t0 = performance.now();
      const resp = await fetch(webpUrl, { cache: 'no-store' });
      const blob = await resp.blob();
      const tFetch = performance.now();
      const bitmap = await createImageBitmap(blob);
      const tDecode = performance.now();

      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

      const tu0 = performance.now();
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, bitmap);
      const submitMs = performance.now() - tu0;
      gl.finish();
      const uploadFinishMs = performance.now() - tu0;
      const w = bitmap.width;
      const h = bitmap.height;
      bitmap.close();

      if (keepTexture) {
        if (state.textures[0]) gl.deleteTexture(state.textures[0]);
        state.textures[0] = tex;
        state.texWidth = w;
        state.texHeight = h;
      } else {
        gl.deleteTexture(tex);
      }

      return {
        diskBytes: blob.size,
        gpuBytes: w * h * 4,
        width: w,
        height: h,
        targetId: 'rgba8',
        targetLabel: 'RGBA8 (4.0 B/px)',
        fetchMs: tFetch - t0,
        decodeMs: tDecode - tFetch,
        zstdMs: 0,
        transcodeMs: 0,
        submitMs,
        uploadFinishMs,
        totalMs: (tFetch - t0) + (tDecode - tFetch) + uploadFinishMs,
      };
    }

    async function loadKtx2Once(url, slotIdx, preferredTarget, keepTexture) {
      const KTX = window.KTX2LoaderM5;
      const t0 = performance.now();
      const resp = await fetch(url, { cache: 'no-store' });
      const ab = await resp.arrayBuffer();
      const tFetch = performance.now();

      const parsed = KTX.parseKTX2(ab);
      const targetSpec = KTX.selectTranscodeTarget(
        state.msc,
        state.support,
        parsed.colorModel,
        parsed.hasAlpha,
        preferredTarget || 'auto'
      );
      const transcoded = KTX.transcodeKTX2Buffer(state.msc, window.fzstd, ab, targetSpec, parsed);
      const up = KTX.uploadToWebGL2(gl, transcoded);

      if (keepTexture) {
        if (state.textures[slotIdx]) gl.deleteTexture(state.textures[slotIdx]);
        state.textures[slotIdx] = up.texture;
      } else {
        gl.deleteTexture(up.texture);
      }

      return {
        diskBytes: ab.byteLength,
        gpuBytes: transcoded.data.byteLength,
        width: transcoded.width,
        height: transcoded.height,
        colorModel: transcoded.colorModel,
        targetId: targetSpec.id,
        targetLabel: targetSpec.label,
        compressed: targetSpec.compressed,
        bytesPerPixel: targetSpec.bytesPerPixel,
        fetchMs: tFetch - t0,
        parseMs: transcoded.timings.parseMs,
        zstdMs: transcoded.timings.zstdMs,
        transcodeMs: transcoded.timings.transcodeMs,
        submitMs: up.submitMs,
        uploadFinishMs: up.uploadFinishMs,
        totalMs: (tFetch - t0) + transcoded.timings.totalCpuMs + up.uploadFinishMs,
      };
    }

    /**
     * Render a single texture slot into an offscreen FBO and read back a 64x36 thumbnail
     * or full-frame pixel buffer (used by automated verification to prove real GPU sampling).
     */
    function verifyGpuSample(slotIdx) {
      const tex = state.textures[slotIdx];
      if (!tex) return null;
      const prevLeft = state.leftIdx;
      const prevRight = state.rightIdx;
      const prevMode = state.mode;
      const prevLoupe = state.showLoupe;
      const prevSplit = state.splitX;

      state.leftIdx = slotIdx;
      state.rightIdx = slotIdx;
      state.mode = 0;
      state.showLoupe = 0;
      state.splitX = 0.5;
      render();
      gl.finish();

      const w = canvas.width;
      const h = canvas.height;
      const px = new Uint8Array(w * h * 4);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);

      // Compute summary checksum & mean RGB across sampled pixels
      let sumR = 0, sumG = 0, sumB = 0, n = 0;
      for (let i = 0; i < px.length; i += 64) {
        sumR += px[i];
        sumG += px[i + 1];
        sumB += px[i + 2];
        n++;
      }

      state.leftIdx = prevLeft;
      state.rightIdx = prevRight;
      state.mode = prevMode;
      state.showLoupe = prevLoupe;
      state.splitX = prevSplit;
      render();

      return {
        meanRGB: [+(sumR / n).toFixed(2), +(sumG / n).toFixed(2), +(sumB / n).toFixed(2)],
        nonZeroPixels: (sumR + sumG + sumB) > 0,
      };
    }

    async function runFullBenchmark(benchOpts) {
      const trials = (benchOpts && benchOpts.trials) || 5;
      statusEl.textContent = 'Running 1 warmup + ' + trials + ' warm trials across WebP, UASTC, and ETC1S…';

      const summarize = function (runs) {
        const last = runs[runs.length - 1];
        return {
          trials: runs.length,
          diskBytes: last.diskBytes,
          diskKB: +(last.diskBytes / 1024).toFixed(2),
          gpuBytes: last.gpuBytes,
          gpuMB: +(last.gpuBytes / (1024 * 1024)).toFixed(3),
          gpuMipMB: +((last.gpuBytes * 4 / 3) / (1024 * 1024)).toFixed(3),
          targetId: last.targetId,
          targetLabel: last.targetLabel,
          compressed: last.compressed !== undefined ? last.compressed : false,
          fetchMsMedian: +median(runs.map(function (r) { return r.fetchMs; })).toFixed(2),
          decodeOrZstdMsMedian: +median(runs.map(function (r) { return r.decodeMs || r.zstdMs || 0; })).toFixed(2),
          transcodeMsMedian: +median(runs.map(function (r) { return r.transcodeMs || 0; })).toFixed(2),
          uploadFinishMsMedian: +median(runs.map(function (r) { return r.uploadFinishMs; })).toFixed(2),
          totalMsMedian: +median(runs.map(function (r) { return r.totalMs; })).toFixed(2),
          totalMsMean: +mean(runs.map(function (r) { return r.totalMs; })).toFixed(2),
          rawTrialsTotalMs: runs.map(function (r) { return +r.totalMs.toFixed(2); }),
        };
      };

      // Warmup
      await loadWebpOnce(false);
      await loadKtx2Once(uastcUrl, 1, 'auto', false);
      await loadKtx2Once(etc1sUrl, 2, 'auto', false);

      const webpRuns = [];
      for (let i = 0; i < trials; i++) webpRuns.push(await loadWebpOnce(i === trials - 1));

      const uastcBc7Runs = [];
      const uastcAstcRuns = [];
      const etc1sEtc2Runs = [];
      const etc1sBc1Runs = [];

      const uPrimaryTarget = state.support.extensions.bptc ? 'bc7' : 'auto';
      for (let i = 0; i < trials; i++) {
        uastcBc7Runs.push(await loadKtx2Once(uastcUrl, 1, uPrimaryTarget, i === trials - 1));
      }
      if (state.support.extensions.astc) {
        await loadKtx2Once(uastcUrl, 1, 'astc', false);
        for (let i = 0; i < trials; i++) {
          uastcAstcRuns.push(await loadKtx2Once(uastcUrl, 1, 'astc', false));
        }
      }

      const ePrimaryTarget = state.support.extensions.etc2 ? 'etc2' : 'auto';
      for (let i = 0; i < trials; i++) {
        etc1sEtc2Runs.push(await loadKtx2Once(etc1sUrl, 2, ePrimaryTarget, i === trials - 1));
      }
      if (state.support.extensions.s3tc) {
        await loadKtx2Once(etc1sUrl, 2, 'bc1', false);
        for (let i = 0; i < trials; i++) {
          etc1sBc1Runs.push(await loadKtx2Once(etc1sUrl, 2, 'bc1', false));
        }
      }

      // Update displayed liveStats with median timings
      const sumWebp = summarize(webpRuns);
      const sumUastc = summarize(uastcBc7Runs);
      const sumEtc1s = summarize(etc1sEtc2Runs);

      state.liveStats.webp = Object.assign({}, webpRuns[trials - 1], { totalMs: sumWebp.totalMsMedian });
      state.liveStats.uastc = Object.assign({}, uastcBc7Runs[trials - 1], { totalMs: sumUastc.totalMsMedian });
      state.liveStats.etc1s = Object.assign({}, etc1sEtc2Runs[trials - 1], { totalMs: sumEtc1s.totalMsMedian });

      updateExtensionBadges();
      updateVramAndTable();
      render();

      const gpuVerify = {
        webp: verifyGpuSample(0),
        uastc: verifyGpuSample(1),
        etc1s: verifyGpuSample(2),
      };

      statusEl.textContent = 'Benchmark complete (' + trials + ' warm trials) · WebP '
        + sumWebp.totalMsMedian + ' ms | UASTC→' + sumUastc.targetId.toUpperCase() + ' ' + sumUastc.totalMsMedian + ' ms | ETC1S→' + sumEtc1s.targetId.toUpperCase() + ' ' + sumEtc1s.totalMsMedian + ' ms';

      return {
        renderer: state.support.renderer,
        vendor: state.support.vendor,
        supportedExtensions: state.support.extensions,
        rawCompressedExtensions: state.support.rawExtensions,
        dimensions: { width: state.texWidth, height: state.texHeight },
        results: {
          webp_rgba8: sumWebp,
          uastc_primary: sumUastc,
          uastc_astc4x4: uastcAstcRuns.length ? summarize(uastcAstcRuns) : null,
          etc1s_primary: sumEtc1s,
          etc1s_bc1: etc1sBc1Runs.length ? summarize(etc1sBc1Runs) : null,
        },
        gpuPixelVerification: gpuVerify,
      };
    }

    // Wire interactive UI controls
    root.querySelector('[data-m5-left]').addEventListener('change', function (e) {
      state.leftIdx = Number(e.target.value);
      render();
    });
    root.querySelector('[data-m5-right]').addEventListener('change', function (e) {
      state.rightIdx = Number(e.target.value);
      render();
    });
    root.querySelectorAll('[data-m5-mode]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.mode = Number(btn.getAttribute('data-m5-mode'));
        root.querySelectorAll('[data-m5-mode]').forEach(function (b) { b.classList.remove('active'); });
        btn.classList.add('active');
        render();
      });
    });
    root.querySelectorAll('[data-m5-hotspot]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const hs = HOTSPOTS[Number(btn.getAttribute('data-m5-hotspot'))];
        state.loupeU = hs.u;
        state.loupeV = hs.v;
        state.hotspotLabel = hs.name;
        root.querySelectorAll('[data-m5-hotspot]').forEach(function (b) { b.classList.remove('active'); });
        btn.classList.add('active');
        render();
      });
    });
    root.querySelectorAll('[data-m5-zoom]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.zoom = Number(btn.getAttribute('data-m5-zoom'));
        render();
      });
    });
    root.querySelector('[data-m5-runbench]').addEventListener('click', function () {
      runFullBenchmark({ trials: 5 }).catch(function (err) {
        statusEl.textContent = 'Benchmark error: ' + err.message;
      });
    });

    let dragging = false;
    function updatePointer(ev) {
      const rect = wrap.getBoundingClientRect();
      const nx = Math.max(0.02, Math.min(0.98, (ev.clientX - rect.left) / rect.width));
      const ny = Math.max(0.02, Math.min(0.98, (ev.clientY - rect.top) / rect.height));
      if (dragging) {
        state.splitX = nx;
        render();
      } else if (ev.shiftKey) {
        state.loupeU = nx;
        state.loupeV = ny;
        state.hotspotLabel = 'Cursor (' + Math.round(nx * state.texWidth) + ', ' + Math.round(ny * state.texHeight) + ')';
        render();
      }
    }
    wrap.addEventListener('pointerdown', function (ev) { dragging = true; updatePointer(ev); });
    window.addEventListener('pointerup', function () { dragging = false; });
    wrap.addEventListener('pointermove', updatePointer);

    const readyPromise = (async function init() {
      await loadScriptOnce(basePath + 'vendor/fzstd.umd.js', function () { return typeof window.fzstd !== 'undefined'; });
      await loadScriptOnce(basePath + 'vendor/msc_basis_transcoder.js', function () { return typeof window.MSC_TRANSCODER === 'function'; });
      await loadScriptOnce(basePath + 'ktx2_loader.js', function () { return typeof window.KTX2LoaderM5 !== 'undefined'; });

      state.support = window.KTX2LoaderM5.detectWebGL2CompressedSupport(gl);
      updateExtensionBadges();

      try {
        const mResp = await fetch(metricsUrl);
        if (mResp.ok) state.offlineMetrics = await mResp.json();
      } catch (_) {}

      statusEl.textContent = 'Initializing Khronos MSC Basis Universal WASM transcoder…';
      state.msc = await window.KTX2LoaderM5.initTranscoder(basePath + 'vendor/');

      statusEl.textContent = 'Loading & uploading WebP, KTX2 UASTC, and KTX2 ETC1S to WebGL2…';
      state.liveStats.webp = await loadWebpOnce(true);
      state.liveStats.uastc = await loadKtx2Once(uastcUrl, 1, 'auto', true);
      state.liveStats.etc1s = await loadKtx2Once(etc1sUrl, 2, 'auto', true);

      updateExtensionBadges();
      updateVramAndTable();
      render();
      statusEl.textContent = 'Ready · Drag viewport to wipe split divider · Hold Shift + move to aim 200% loupe';
      return state;
    })();

    return {
      readyPromise: readyPromise,
      runBenchmark: runFullBenchmark,
      setMode: function (mode) { state.mode = mode; render(); },
      setComparePair: function (leftIdx, rightIdx) {
        state.leftIdx = leftIdx;
        state.rightIdx = rightIdx;
        root.querySelector('[data-m5-left]').value = String(leftIdx);
        root.querySelector('[data-m5-right]').value = String(rightIdx);
        render();
      },
      setLoupe: function (u, v, zoom) {
        if (typeof u === 'number') state.loupeU = u;
        if (typeof v === 'number') state.loupeV = v;
        if (typeof zoom === 'number') state.zoom = zoom;
        render();
      },
      getState: function () { return state; },
      destroy: function () {
        state.destroyed = true;
        state.textures.forEach(function (t) { if (t) gl.deleteTexture(t); });
        gl.deleteVertexArray(vao);
        gl.deleteProgram(program);
        containerEl.innerHTML = '';
      },
    };
  }

  root.TechLabM5 = { create: create, HOTSPOTS: HOTSPOTS };
}(typeof window !== 'undefined' ? window : this));
