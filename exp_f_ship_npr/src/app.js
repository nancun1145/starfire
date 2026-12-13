// Interactive Technical-Art & Graphics Engineering WebGL2 Workstation
// Imports ShipNPRRenderer (./renderer.js) and deterministic timeline/camera constants (./camera_timeline.js)

import { ShipNPRRenderer } from './renderer.js';
import {
  TIMELINE_DURATION,
  SCENES,
  MODES,
  DIAG_MODES,
  evaluateTimeline,
} from './camera_timeline.js';

const FPS = 30;
const TOTAL_FRAMES = Math.round(TIMELINE_DURATION * FPS);

const DEFAULT_PARAMS = Object.freeze({
  kuwRadius: 4.5,
  kuwMix: 0.80,
  strokeStrength: 1.00,
  normalStrength: 0.60,
});

const MODE_META = Object.freeze({
  f0_off: {
    short: 'F0 关',
    label: 'F0 关 (T7 原始实时)',
    primary: true,
  },
  f0_on: {
    short: 'F0 开',
    label: 'F0 开 (T7 + Kuwahara 0.80)',
    primary: true,
  },
  f1: {
    short: 'F1',
    label: 'F1 (线性明暗大面+收束高光)',
    primary: true,
  },
  f3: {
    short: 'F3',
    label: 'F3 (F1 + 随形物体空间笔触)',
    primary: true,
  },
  f3_stroke: {
    short: 'F3 笔触层',
    label: 'F3 单独笔触层',
    primary: false,
  },
  f3_screen: {
    short: '屏幕反例',
    label: 'F3 屏幕固定纹理反例',
    primary: false,
  },
  f3_screen_stroke: {
    short: '反例笔触层',
    label: '反例单独笔触层',
    primary: false,
  },
  mask: {
    short: '覆盖蒙版',
    label: '原始网格覆盖蒙版 (AA)',
    primary: false,
  },
  depth: {
    short: '深度图',
    label: '深度缓冲 (Depth)',
    primary: false,
  },
  bg_only: {
    short: '纯底图',
    label: '无船底图基准 (BG Only)',
    primary: false,
  },
});

const ALL_MODES = Array.from(new Set([...Object.keys(MODE_META), ...MODES, ...(DIAG_MODES || [])]));

const SCENE_META = Object.freeze({
  neutral_stress: { label: '中性底 10s 压力测试' },
  harbor_cruise: { label: '港景 29mm 正常航速转向' },
  harbor_stress: { label: '港景 29mm 360° 压力测试' },
});

const LAYOUT_LABELS = Object.freeze({
  single: '单图',
  split: 'A/B 卷帘对比',
  quad: '四宫格同步',
});

const PHASE_META = Object.freeze({
  still_start: { label: '0–1s 静止', attr: 'static_start' },
  motion: { label: '1–6s 运动/转向', attr: 'motion' },
  lamp_sweep: { label: '6–9s 局部暖灯 L→R→L', attr: 'warm_light' },
  still_end: { label: '9–10s 静止复原', attr: 'static_end' },
});

const LANDMARK_STYLE = Object.freeze({
  plank: { color: '#4ec9b0', prefix: 'P' },
  gunwale: { color: '#f2c14e', prefix: 'G' },
  uv_seam: { color: '#ef6c57', prefix: 'S' },
});

// Application state (single source of truth)
const state = {
  scene: 'harbor_cruise',
  mode: 'f0_off',
  viewLayout: 'single',
  modeA: 'f0_off',
  modeB: 'f1',
  splitPos: 0.5,
  timeSec: 0.0,
  playing: false,
  loop: true,
  width: 1280,
  height: 720,
  kuwRadius: DEFAULT_PARAMS.kuwRadius,
  kuwMix: DEFAULT_PARAMS.kuwMix,
  strokeStrength: DEFAULT_PARAMS.strokeStrength,
  normalStrength: DEFAULT_PARAMS.normalStrength,
  fixMat2SR: false,
  t7FixedCropDiag: false,
  straightAlphaDiag: false,
  t7OriginalDiag: false,
  shipOnly: false,
  showLandmarks: false,
  loupeEnabled: false,
  loupeZoom: 3,
  loupePinned: false,
  loupeX: 640,
  loupeY: 360,
  headless: false,
};

// Runtime handles
let renderer = null;
let envInfo = null;
let loadedLandmarks = null;
let landmarksFetchPromise = null;
let rafId = 0;
let lastRafTs = 0;
let emaFrameMs = 0;
let lastFrameMetrics = null;
let benchmarkRunning = false;
let draggingSplit = false;
let pendingLoupeRaf = 0;

// DOM references
const dom = {};

function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function parseBoolParam(raw) {
  if (raw === null || raw === undefined) return null;
  const s = String(raw).trim().toLowerCase();
  if (s === '1' || s === 'true' || s === 'yes' || s === 'on') return true;
  if (s === '0' || s === 'false' || s === 'no' || s === 'off') return false;
  return null;
}

function parseNumParam(raw, lo, hi) {
  if (raw === null || raw === undefined || raw === '') return null;
  const n = Number(raw);
  if (!Number.isFinite(n)) return null;
  return clamp(n, lo, hi);
}

function parseUrlParams() {
  const sp = new URLSearchParams(window.location.search);

  const headless = parseBoolParam(sp.get('headless'));
  if (headless !== null) state.headless = headless;

  const w = parseNumParam(sp.get('w') ?? sp.get('width'), 64, 4096);
  const h = parseNumParam(sp.get('h') ?? sp.get('height'), 64, 4096);
  if (w !== null) state.width = Math.round(w);
  if (h !== null) state.height = Math.round(h);

  const scene = sp.get('scene');
  if (scene && SCENES.includes(scene)) state.scene = scene;

  const mode = sp.get('mode');
  if (mode && ALL_MODES.includes(mode)) state.mode = mode;

  const layout = sp.get('viewLayout') ?? sp.get('layout');
  if (layout && (layout === 'single' || layout === 'split' || layout === 'quad')) {
    state.viewLayout = layout;
  }

  const modeA = sp.get('modeA');
  if (modeA && ALL_MODES.includes(modeA)) state.modeA = modeA;

  const modeB = sp.get('modeB');
  if (modeB && ALL_MODES.includes(modeB)) state.modeB = modeB;

  const splitPos = parseNumParam(sp.get('splitPos') ?? sp.get('split'), 0.0, 1.0);
  if (splitPos !== null) state.splitPos = splitPos;

  const frameParam = parseNumParam(sp.get('frame'), 0, TOTAL_FRAMES);
  const timeParam = parseNumParam(sp.get('t') ?? sp.get('timeSec'), 0, TIMELINE_DURATION);
  if (timeParam !== null) {
    state.timeSec = timeParam;
  } else if (frameParam !== null) {
    state.timeSec = frameParam / FPS;
  }

  const kuwRadius = parseNumParam(sp.get('kuwRadius'), 1.0, 8.0);
  if (kuwRadius !== null) state.kuwRadius = kuwRadius;

  const kuwMix = parseNumParam(sp.get('kuwMix'), 0.0, 1.0);
  if (kuwMix !== null) state.kuwMix = kuwMix;

  const strokeStrength = parseNumParam(sp.get('strokeStrength'), 0.0, 2.0);
  if (strokeStrength !== null) state.strokeStrength = strokeStrength;

  const normalStrength = parseNumParam(sp.get('normalStrength'), 0.0, 1.5);
  if (normalStrength !== null) state.normalStrength = normalStrength;

  const boolKeys = [
    ['fixMat2SR', 'fixMat2SR'],
    ['t7FixedCropDiag', 't7FixedCropDiag'],
    ['straightAlphaDiag', 'straightAlphaDiag'],
    ['t7OriginalDiag', 't7OriginalDiag'],
    ['shipOnly', 'shipOnly'],
    ['showLandmarks', 'landmarks'],
    ['loop', 'loop'],
  ];
  for (const [key, alias] of boolKeys) {
    const val = parseBoolParam(sp.get(key) ?? sp.get(alias));
    if (val !== null) state[key] = val;
  }

  const playParam = parseBoolParam(sp.get('play') ?? sp.get('autoplay'));
  if (state.headless) {
    state.playing = false;
  } else if (playParam !== null) {
    state.playing = playParam;
  } else {
    state.playing = false;
  }

  state.loupeX = Math.round(state.width * 0.5);
  state.loupeY = Math.round(state.height * 0.5);
}

function cacheDom() {
  const byId = (id) => document.getElementById(id);
  dom.glCanvas = byId('glCanvas');
  dom.overlayCanvas = byId('overlayCanvas');
  dom.viewportFrame = byId('viewportFrame');
  dom.viewportStage = byId('viewportStage');
  dom.stageStatus = byId('stageStatus');
  dom.stageStatusMsg = byId('stageStatusMsg');
  dom.stageStatusSub = byId('stageStatusSub');

  dom.rendererBadge = byId('rendererBadge');
  dom.rendererBadgeText = byId('rendererBadgeText');
  dom.resBtns = Array.from(document.querySelectorAll('.res-btn'));

  dom.singleHud = byId('singleHud');
  dom.hudModeLabel = byId('hudModeLabel');
  dom.hudSceneLabel = byId('hudSceneLabel');
  dom.hudResLabel = byId('hudResLabel');

  dom.splitOverlay = byId('splitOverlay');
  dom.splitDivider = byId('splitDivider');
  dom.splitTagA = byId('splitTagA');
  dom.splitTagB = byId('splitTagB');
  dom.quadOverlay = byId('quadOverlay');

  dom.modeBtns = Array.from(document.querySelectorAll('[data-mode]'));
  dom.layoutBtns = Array.from(document.querySelectorAll('[data-layout]'));
  dom.layoutHint = byId('layoutHint');
  dom.splitControls = byId('splitControls');
  dom.selectModeA = byId('selectModeA');
  dom.selectModeB = byId('selectModeB');
  dom.btnSwapAB = byId('btnSwapAB');
  dom.splitSlider = byId('splitSlider');
  dom.splitPosVal = byId('splitPosVal');

  dom.sceneBtns = Array.from(document.querySelectorAll('[data-scene]'));

  dom.btnPlayPause = byId('btnPlayPause');
  dom.playPauseLabel = byId('playPauseLabel');
  dom.btnReset = byId('btnReset');
  dom.btnLoop = byId('btnLoop');
  dom.btnPrevFrame = byId('btnPrevFrame');
  dom.btnNextFrame = byId('btnNextFrame');
  dom.timeReadout = byId('timeReadout');
  dom.frameReadout = byId('frameReadout');
  dom.phaseReadout = byId('phaseReadout');
  dom.timelineScrubber = byId('timelineScrubber');
  dom.presetBtns = Array.from(document.querySelectorAll('[data-jump]'));

  dom.btnToggleLoupe = byId('btnToggleLoupe');
  dom.loupePanel = byId('loupePanel');
  dom.loupeCanvas = byId('loupeCanvas');
  dom.loupePinTag = byId('loupePinTag');
  dom.loupeCloseBtn = byId('loupeCloseBtn');
  dom.loupeCoord = byId('loupeCoord');
  dom.loupeRgba = byId('loupeRgba');
  dom.loupeSwatch = byId('loupeSwatch');
  dom.loupeZoomBtns = Array.from(document.querySelectorAll('[data-loupe-zoom]'));

  dom.chkShipOnly = byId('chkShipOnly');
  dom.chkT7FixedCrop = byId('chkT7FixedCrop');
  dom.chkFixMat2SR = byId('chkFixMat2SR');
  dom.chkStraightAlpha = byId('chkStraightAlpha');
  dom.chkShowLandmarks = byId('chkShowLandmarks');
  dom.landmarkLegend = byId('landmarkLegend');
  dom.landmarkCount = byId('landmarkCount');

  dom.btnResetParams = byId('btnResetParams');
  dom.rngKuwRadius = byId('rngKuwRadius');
  dom.rngKuwMix = byId('rngKuwMix');
  dom.rngStrokeStrength = byId('rngStrokeStrength');
  dom.rngNormalStrength = byId('rngNormalStrength');
  dom.valKuwRadius = byId('valKuwRadius');
  dom.valKuwMix = byId('valKuwMix');
  dom.valStrokeStrength = byId('valStrokeStrength');
  dom.valNormalStrength = byId('valNormalStrength');

  dom.gpuTimerHint = byId('gpuTimerHint');
  dom.telFps = byId('telFps');
  dom.telGpu = byId('telGpu');
  dom.telDrawCalls = byId('telDrawCalls');
  dom.telShipBbox = byId('telShipBbox');
  dom.telScissor = byId('telScissor');
  dom.telVram = byId('telVram');

  dom.btnRunBenchmark = byId('btnRunBenchmark');
  dom.benchStatus = byId('benchStatus');
  dom.benchTableWrap = byId('benchTableWrap');
  dom.benchTableBody = byId('benchTableBody');
}

function populateSplitDropdowns() {
  const buildOptions = (sel) => {
    sel.innerHTML = '';
    for (const key of ALL_MODES) {
      const opt = document.createElement('option');
      opt.value = key;
      opt.textContent = MODE_META[key]?.label || key;
      sel.appendChild(opt);
    }
  };
  buildOptions(dom.selectModeA);
  buildOptions(dom.selectModeB);
}

function getPhaseDetails(timeSec) {
  const tl = evaluateTimeline(state.scene, timeSec);
  const info = PHASE_META[tl.phase] || PHASE_META.still_start;
  return { phase: tl.phase, phaseLabel: info.label, phaseAttr: info.attr };
}

function setStatus(message, sub = '', isError = false) {
  dom.stageStatus.classList.remove('is-hidden');
  dom.stageStatus.classList.toggle('is-error', isError);
  dom.stageStatusMsg.textContent = message;
  dom.stageStatusSub.textContent = sub;
}

function hideStatus() {
  dom.stageStatus.classList.add('is-hidden');
  dom.stageStatus.classList.remove('is-error');
}

function updateRendererBadge(info) {
  if (!info) return;
  const rendererStr = String(info.unmaskedRenderer || info.renderer || 'WebGL2');
  const isSoftware =
    Boolean(info.isSoftware) ||
    /swiftshader|llvmpipe|softpipe|software|basic render/i.test(rendererStr);

  const shortGpu = rendererStr
    .replace(/^ANGLE\s*\([^,]+,\s*/i, '')
    .replace(/,\s*OpenGL.*$/i, '')
    .replace(/\)$/, '')
    .trim();

  const label = isSoftware
    ? `Software · ${shortGpu.slice(0, 26)}`
    : `GPU · ${shortGpu.slice(0, 26)}`;

  dom.rendererBadge.classList.toggle('badge--sw', isSoftware);
  dom.rendererBadge.classList.toggle('badge--gpu', !isSoftware);
  dom.rendererBadgeText.textContent = label;
  dom.rendererBadge.title = `Renderer: ${rendererStr}\nVendor: ${info.unmaskedVendor || info.vendor || 'N/A'}`;

  const hasTimer = Boolean(info.hasGpuTimer || info.hasTimerQuery || info.gpuTimerExt);
  dom.gpuTimerHint.textContent = hasTimer ? 'GPU 计时可用' : '无 GPU 计时扩展';
}

function updateParamReadout(el, value, defaultVal, decimals) {
  const isDefault = Math.abs(value - defaultVal) < 1e-4;
  el.classList.toggle('is-modified', !isDefault);
  el.innerHTML = `${value.toFixed(decimals)}<span class="lock-tag">${isDefault ? '默认' : '已调'}</span>`;
}

function syncUiFromState() {
  // Resolution buttons
  const resKey = `${state.width}x${state.height}`;
  for (const btn of dom.resBtns) {
    btn.classList.toggle('is-active', btn.dataset.res === resKey);
  }
  dom.hudResLabel.textContent = `${state.width}×${state.height}`;

  // Shading mode buttons (primary + diagnostic)
  for (const btn of dom.modeBtns) {
    btn.classList.toggle('is-active', btn.dataset.mode === state.mode);
  }

  // View layout
  for (const btn of dom.layoutBtns) {
    btn.classList.toggle('is-active', btn.dataset.layout === state.viewLayout);
  }
  dom.layoutHint.textContent = LAYOUT_LABELS[state.viewLayout] || state.viewLayout;
  dom.splitControls.classList.toggle('is-visible', state.viewLayout === 'split');

  // Viewport overlays visibility
  dom.singleHud.style.display = state.viewLayout === 'single' ? 'inline-flex' : 'none';
  dom.splitOverlay.classList.toggle('is-visible', state.viewLayout === 'split');
  dom.quadOverlay.classList.toggle('is-visible', state.viewLayout === 'quad');

  // HUD labels
  const mInfo = MODE_META[state.mode] || { short: state.mode, label: state.mode };
  const sInfo = SCENE_META[state.scene] || { label: state.scene };
  dom.hudModeLabel.textContent = mInfo.label;
  dom.hudSceneLabel.textContent = sInfo.label;

  // Split controls & curtain
  dom.selectModeA.value = state.modeA;
  dom.selectModeB.value = state.modeB;
  dom.splitSlider.value = String(state.splitPos);
  const pct = Math.round(state.splitPos * 100);
  dom.splitPosVal.textContent = `${pct}%`;
  dom.splitDivider.style.left = `${(state.splitPos * 100).toFixed(2)}%`;
  const mA = MODE_META[state.modeA] || { short: state.modeA };
  const mB = MODE_META[state.modeB] || { short: state.modeB };
  dom.splitTagA.innerHTML = `<strong>A</strong><span>${mA.short}</span>`;
  dom.splitTagB.innerHTML = `<strong>B</strong><span>${mB.short}</span>`;

  // Scene buttons
  for (const btn of dom.sceneBtns) {
    btn.classList.toggle('is-active', btn.dataset.scene === state.scene);
  }

  // Playback & timeline
  dom.playPauseLabel.textContent = state.playing ? '❚❚ 暂停' : '▶ 播放';
  dom.btnLoop.classList.toggle('is-active', state.loop);

  const frameIdx = Math.round(state.timeSec * FPS);
  dom.timelineScrubber.value = String(clamp(frameIdx, 0, TOTAL_FRAMES));
  dom.timeReadout.textContent = `${state.timeSec.toFixed(2)} s`;
  dom.frameReadout.textContent = `${String(frameIdx).padStart(3, '0')} / ${TOTAL_FRAMES} 帧`;

  const { phaseLabel, phaseAttr } = getPhaseDetails(state.timeSec);
  dom.phaseReadout.textContent = phaseLabel;
  dom.phaseReadout.dataset.phase = phaseAttr;

  for (const btn of dom.presetBtns) {
    const jt = Number(btn.dataset.jump);
    btn.classList.toggle('is-active', Math.abs(state.timeSec - jt) < 0.02);
  }

  // Diagnostic toggles
  dom.chkShipOnly.checked = state.shipOnly;
  dom.viewportFrame.classList.toggle('is-checkerboard', state.shipOnly);
  dom.chkT7FixedCrop.checked = state.t7FixedCropDiag;
  dom.chkFixMat2SR.checked = state.fixMat2SR;
  dom.chkStraightAlpha.checked = state.straightAlphaDiag;
  dom.chkShowLandmarks.checked = state.showLandmarks;
  dom.landmarkLegend.classList.toggle('is-visible', state.showLandmarks);

  // Parameter sliders
  dom.rngKuwRadius.value = String(state.kuwRadius);
  dom.rngKuwMix.value = String(state.kuwMix);
  dom.rngStrokeStrength.value = String(state.strokeStrength);
  dom.rngNormalStrength.value = String(state.normalStrength);
  updateParamReadout(dom.valKuwRadius, state.kuwRadius, DEFAULT_PARAMS.kuwRadius, 1);
  updateParamReadout(dom.valKuwMix, state.kuwMix, DEFAULT_PARAMS.kuwMix, 2);
  updateParamReadout(dom.valStrokeStrength, state.strokeStrength, DEFAULT_PARAMS.strokeStrength, 2);
  updateParamReadout(dom.valNormalStrength, state.normalStrength, DEFAULT_PARAMS.normalStrength, 2);

  // Loupe UI
  dom.btnToggleLoupe.classList.toggle('is-active', state.loupeEnabled);
  dom.loupePanel.classList.toggle('is-visible', state.loupeEnabled);
  dom.loupePinTag.textContent = state.loupePinned ? '已锁定' : '悬停追踪';
  dom.loupePinTag.classList.toggle('is-pinned', state.loupePinned);
  for (const btn of dom.loupeZoomBtns) {
    btn.classList.toggle('is-active', Number(btn.dataset.loupeZoom) === state.loupeZoom);
  }
}

function applyCanvasSize(width, height) {
  const w = Math.max(64, Math.round(width));
  const h = Math.max(64, Math.round(height));
  state.width = w;
  state.height = h;
  if (dom.glCanvas.width !== w || dom.glCanvas.height !== h) {
    dom.glCanvas.width = w;
    dom.glCanvas.height = h;
  }
  if (dom.overlayCanvas.width !== w || dom.overlayCanvas.height !== h) {
    dom.overlayCanvas.width = w;
    dom.overlayCanvas.height = h;
  }
  if (renderer && typeof renderer.resize === 'function') {
    renderer.resize(w, h);
  }
  state.loupeX = clamp(state.loupeX, 0, w - 1);
  state.loupeY = clamp(state.loupeY, 0, h - 1);
}

async function ensureLandmarksLoaded() {
  if (loadedLandmarks) return loadedLandmarks;
  if (!landmarksFetchPromise) {
    landmarksFetchPromise = fetch('./logs/landmarks.json', { cache: 'no-store' })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        const list = Array.isArray(data) ? data : (data.landmarks || []);
        loadedLandmarks = list;
        return list;
      })
      .catch((err) => {
        console.warn('[exp_f] landmarks.json not available:', err);
        loadedLandmarks = [];
        return [];
      });
  }
  return landmarksFetchPromise;
}

function buildRenderOptions() {
  return {
    scene: state.scene,
    mode: state.mode,
    viewLayout: state.viewLayout,
    modeA: state.modeA,
    modeB: state.modeB,
    splitPos: state.splitPos,
    timeSec: state.timeSec,
    kuwRadius: state.kuwRadius,
    kuwMix: state.kuwMix,
    strokeStrength: state.strokeStrength,
    normalStrength: state.normalStrength,
    fixMat2SR: state.fixMat2SR,
    t7FixedCropDiag: state.t7FixedCropDiag,
    straightAlphaDiag: state.straightAlphaDiag,
    t7OriginalDiag: state.t7OriginalDiag,
    shipOnly: state.shipOnly,
  };
}

function drawOverlay() {
  const canvas = dom.overlayCanvas;
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  // 1. Surface tracking landmarks
  if (state.showLandmarks && renderer && loadedLandmarks && loadedLandmarks.length > 0) {
    let projected = [];
    try {
      projected = renderer.projectLandmarks(loadedLandmarks, state.scene, state.timeSec) || [];
    } catch (err) {
      console.warn('[exp_f] projectLandmarks error:', err);
    }

    let visibleCount = 0;
    const drawSet = (offsetX, offsetY, scaleX, scaleY, showLabels) => {
      for (let i = 0; i < projected.length; i++) {
        const p = projected[i];
        const sx = p.sx ?? p.x ?? p.screenX;
        const sy = p.sy ?? p.y ?? p.screenY;
        if (!Number.isFinite(sx) || !Number.isFinite(sy)) continue;

        const inBounds = p.inBounds !== undefined ? p.inBounds : (sx >= 0 && sx < w && sy >= 0 && sy < h);
        if (!inBounds) continue;

        const isVisible = p.visible !== undefined
          ? Boolean(p.visible)
          : (p.occluded !== undefined ? !p.occluded : true);

        const cat = p.category || loadedLandmarks[i]?.category || 'plank';
        const style = LANDMARK_STYLE[cat] || LANDMARK_STYLE.plank;
        const px = offsetX + sx * scaleX;
        const py = offsetY + sy * scaleY;

        if (isVisible) {
          if (offsetX === 0 && offsetY === 0) visibleCount++;
          ctx.save();
          ctx.strokeStyle = 'rgba(10, 12, 16, 0.88)';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(px, py, 5, 0, Math.PI * 2);
          ctx.stroke();

          ctx.strokeStyle = style.color;
          ctx.fillStyle = style.color;
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.arc(px, py, 5, 0, Math.PI * 2);
          ctx.stroke();

          ctx.beginPath();
          ctx.arc(px, py, 1.8, 0, Math.PI * 2);
          ctx.fill();

          if (showLabels) {
            const idText = String(p.id || loadedLandmarks[i]?.id || `${style.prefix}${i + 1}`)
              .replace(/^plank_/, 'P')
              .replace(/^gunwale_/, 'G')
              .replace(/^uv_seam_/, 'S');
            ctx.font = '600 10px "JetBrains Mono", Consolas, monospace';
            const tw = ctx.measureText(idText).width;
            const lx = px + 8;
            const ly = py - 8;
            ctx.fillStyle = 'rgba(14, 16, 20, 0.82)';
            ctx.fillRect(lx - 2, ly - 9, tw + 4, 12);
            ctx.fillStyle = style.color;
            ctx.fillText(idText, lx, ly);
          }
          ctx.restore();
        } else {
          // Subtle hollow marker for occluded points so occlusion culling is visually verifiable
          ctx.save();
          ctx.globalAlpha = 0.28;
          ctx.strokeStyle = style.color;
          ctx.lineWidth = 1;
          ctx.setLineDash([2, 2]);
          ctx.beginPath();
          ctx.arc(px, py, 4, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        }
      }
    };

    if (state.viewLayout === 'quad') {
      drawSet(0, 0, 0.5, 0.5, false);
      drawSet(w * 0.5, 0, 0.5, 0.5, false);
      drawSet(0, h * 0.5, 0.5, 0.5, false);
      drawSet(w * 0.5, h * 0.5, 0.5, 0.5, false);
    } else {
      drawSet(0, 0, 1, 1, true);
    }
    dom.landmarkCount.textContent = `可见 ${visibleCount}/${projected.length}`;
  }

  // 2. Loupe focus reticle on main canvas
  if (state.loupeEnabled) {
    const lw = dom.loupeCanvas.width;
    const lh = dom.loupeCanvas.height;
    const cropW = lw / state.loupeZoom;
    const cropH = lh / state.loupeZoom;
    const rx = state.loupeX - cropW * 0.5;
    const ry = state.loupeY - cropH * 0.5;

    ctx.save();
    ctx.strokeStyle = 'rgba(0, 0, 0, 0.72)';
    ctx.lineWidth = 3;
    ctx.strokeRect(rx, ry, cropW, cropH);

    ctx.strokeStyle = state.loupePinned ? '#f2c14e' : '#d89b4b';
    ctx.lineWidth = 1.5;
    if (!state.loupePinned) ctx.setLineDash([4, 3]);
    ctx.strokeRect(rx, ry, cropW, cropH);
    ctx.restore();
  }
}

function updateLoupeFromGlCanvas() {
  if (!state.loupeEnabled) return;
  const src = dom.glCanvas;
  const dst = dom.loupeCanvas;
  const ctx = dst.getContext('2d', { willReadFrequently: true });
  const lw = dst.width;
  const lh = dst.height;
  const zoom = state.loupeZoom;

  const cropW = lw / zoom;
  const cropH = lh / zoom;
  const cx = clamp(Math.round(state.loupeX), 0, src.width - 1);
  const cy = clamp(Math.round(state.loupeY), 0, src.height - 1);
  const sx = cx - cropW * 0.5;
  const sy = cy - cropH * 0.5;

  ctx.save();
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = '#0e1013';
  ctx.fillRect(0, 0, lw, lh);
  ctx.drawImage(src, sx, sy, cropW, cropH, 0, 0, lw, lh);
  ctx.restore();

  dom.loupeCoord.textContent = `px (${cx}, ${cy})`;
  try {
    const px = ctx.getImageData(Math.floor(lw * 0.5), Math.floor(lh * 0.5), 1, 1).data;
    const r = px[0];
    const g = px[1];
    const b = px[2];
    const a = px[3];
    const hex = '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('').toUpperCase();
    dom.loupeRgba.innerHTML = `<i class="loupe-swatch" style="background:rgba(${r},${g},${b},${(a / 255).toFixed(2)})"></i>${hex} a:${a}`;
  } catch {
    dom.loupeRgba.textContent = '--';
  }
}

function updateTelemetry(metrics, cpuRenderMs) {
  if (Number.isFinite(cpuRenderMs) && cpuRenderMs > 0) {
    emaFrameMs = emaFrameMs <= 0 ? cpuRenderMs : emaFrameMs * 0.8 + cpuRenderMs * 0.2;
  }

  const fpsVal = emaFrameMs > 0 ? Math.min(999, 1000 / emaFrameMs) : 0;
  dom.telFps.textContent = emaFrameMs > 0
    ? `${fpsVal.toFixed(1)} fps / ${emaFrameMs.toFixed(1)} ms`
    : '-- fps / -- ms';

  const gpuMs = metrics?.gpuTimeMs ?? metrics?.gpuMs ?? metrics?.lastGpuMs;
  if (Number.isFinite(gpuMs) && gpuMs >= 0) {
    dom.telGpu.textContent = `${gpuMs.toFixed(2)} ms`;
  } else {
    dom.telGpu.textContent = 'N/A';
  }

  const draws = metrics?.drawCalls;
  dom.telDrawCalls.textContent = Number.isFinite(draws) ? String(draws) : '--';

  const bbox = metrics?.shipBboxPx;
  if (bbox && Number.isFinite(bbox.width ?? bbox.w)) {
    const bw = Math.round(bbox.width ?? bbox.w);
    const bh = Math.round(bbox.height ?? bbox.h ?? 0);
    dom.telShipBbox.textContent = `${bw} × ${bh} px`;
  } else if (Array.isArray(bbox) && bbox.length >= 4) {
    dom.telShipBbox.textContent = `${Math.round(bbox[2])} × ${Math.round(bbox[3])} px`;
  } else {
    dom.telShipBbox.textContent = '-- px';
  }

  const sc = metrics?.scissorRectGl;
  if (sc && Number.isFinite(sc.width ?? sc.w)) {
    const sw = Math.round(sc.width ?? sc.w);
    const sh = Math.round(sc.height ?? sc.h ?? 0);
    const pct = state.width * state.height > 0
      ? Math.round((sw * sh * 100) / (state.width * state.height))
      : 0;
    dom.telScissor.textContent = `${sw}×${sh} (${pct}%)`;
  } else if (Array.isArray(sc) && sc.length >= 4) {
    const sw = Math.round(sc[2]);
    const sh = Math.round(sc[3]);
    const pct = state.width * state.height > 0
      ? Math.round((sw * sh * 100) / (state.width * state.height))
      : 0;
    dom.telScissor.textContent = `${sw}×${sh} (${pct}%)`;
  } else {
    dom.telScissor.textContent = '未裁剪 / N/A';
  }

  const vram = metrics?.vramBytesEstimate;
  if (Number.isFinite(vram) && vram > 0) {
    dom.telVram.textContent = `${(vram / (1024 * 1024)).toFixed(2)} MB`;
  } else {
    dom.telVram.textContent = '-- MB';
  }
}

function renderCurrentFrame(opts = {}) {
  if (!renderer) return null;

  const t0 = performance.now();
  const rawMetrics = renderer.renderFrame(buildRenderOptions()) || {};
  const elapsedMs = performance.now() - t0;

  const { phase, phaseLabel } = getPhaseDetails(state.timeSec);
  const frameMetrics = {
    ...rawMetrics,
    drawCalls: rawMetrics.drawCalls ?? 0,
    shipBboxPx: rawMetrics.shipBboxPx ?? null,
    scissorRectGl: rawMetrics.scissorRectGl ?? null,
    vramBytesEstimate: rawMetrics.vramBytesEstimate ?? 0,
    phase: rawMetrics.phase ?? phase,
    phaseLabel: rawMetrics.phaseLabel ?? phaseLabel,
    cpuFrameMs: elapsedMs,
  };
  lastFrameMetrics = frameMetrics;

  // Update loupe synchronously right after WebGL draw while drawing buffer is live
  if (state.loupeEnabled) {
    updateLoupeFromGlCanvas();
  }

  drawOverlay();

  if (!opts.skipTelemetry) {
    updateTelemetry(frameMetrics, opts.intervalMs ?? elapsedMs);
  }
  return frameMetrics;
}

function stopLoop() {
  state.playing = false;
  if (rafId) {
    cancelAnimationFrame(rafId);
    rafId = 0;
  }
  lastRafTs = 0;
  syncUiFromState();
}

function startLoop() {
  if (state.playing && rafId) return;
  state.playing = true;
  lastRafTs = performance.now();
  syncUiFromState();

  const tick = (now) => {
    if (!state.playing) {
      rafId = 0;
      return;
    }
    const dtMs = Math.max(0.0, now - lastRafTs);
    lastRafTs = now;
    const dtSec = Math.min(dtMs / 1000, 0.1);

    let nextT = state.timeSec + dtSec;
    if (nextT >= TIMELINE_DURATION) {
      if (state.loop) {
        nextT = nextT % TIMELINE_DURATION;
      } else {
        nextT = TIMELINE_DURATION;
        state.timeSec = nextT;
        syncUiFromState();
        renderCurrentFrame({ intervalMs: dtMs });
        stopLoop();
        return;
      }
    }

    state.timeSec = nextT;
    syncUiFromState();
    renderCurrentFrame({ intervalMs: dtMs });
    rafId = requestAnimationFrame(tick);
  };

  rafId = requestAnimationFrame(tick);
}

function stepFrames(deltaFrames) {
  stopLoop();
  const curFrame = Math.round(state.timeSec * FPS);
  let nextFrame = curFrame + deltaFrames;
  if (state.loop) {
    nextFrame = ((nextFrame % (TOTAL_FRAMES + 1)) + (TOTAL_FRAMES + 1)) % (TOTAL_FRAMES + 1);
  } else {
    nextFrame = clamp(nextFrame, 0, TOTAL_FRAMES);
  }
  state.timeSec = nextFrame / FPS;
  syncUiFromState();
  renderCurrentFrame();
}

function jumpToTime(tSec) {
  stopLoop();
  state.timeSec = clamp(tSec, 0.0, TIMELINE_DURATION);
  syncUiFromState();
  renderCurrentFrame();
}

function setMode(mode) {
  if (!ALL_MODES.includes(mode)) return;
  state.mode = mode;
  // If user hits 1-4 while in quad, switch cleanly to single so mode switch is immediately visible
  if (state.viewLayout === 'quad') {
    state.viewLayout = 'single';
  }
  syncUiFromState();
  renderCurrentFrame();
}

function scheduleLoupeRefresh() {
  if (!state.loupeEnabled) return;
  if (state.playing) return; // playback loop already refreshes loupe every frame
  if (pendingLoupeRaf) return;
  pendingLoupeRaf = requestAnimationFrame(() => {
    pendingLoupeRaf = 0;
    const gl = renderer?.gl || dom.glCanvas.getContext('webgl2');
    const preserved = Boolean(gl?.getContextAttributes?.()?.preserveDrawingBuffer);
    if (preserved) {
      updateLoupeFromGlCanvas();
      drawOverlay();
    } else {
      renderCurrentFrame({ skipTelemetry: true });
    }
  });
}

function pointerEventToCanvasPx(e) {
  const rect = dom.viewportFrame.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;
  const nx = clamp((e.clientX - rect.left) / rect.width, 0, 1);
  const ny = clamp((e.clientY - rect.top) / rect.height, 0, 1);
  return {
    nx,
    ny,
    x: nx * state.width,
    y: ny * state.height,
  };
}

function renderBenchmarkResults(raw) {
  const rows = [];
  if (Array.isArray(raw)) {
    rows.push(...raw);
  } else if (raw && Array.isArray(raw.results)) {
    rows.push(...raw.results);
  } else if (raw && Array.isArray(raw.entries)) {
    rows.push(...raw.entries);
  } else if (raw && typeof raw === 'object') {
    // Support nested shape { "1280x720": { f0_off: {...}, ... } }
    for (const [k, v] of Object.entries(raw)) {
      if (v && typeof v === 'object' && !Array.isArray(v)) {
        if ('medianMs' in v || 'p95Ms' in v || 'medianFrameMs' in v) {
          rows.push({ label: k, ...v });
        } else {
          for (const [mk, mv] of Object.entries(v)) {
            if (mv && typeof mv === 'object') {
              rows.push({ resolution: k, mode: mk, ...mv });
            }
          }
        }
      }
    }
  }

  dom.benchTableBody.innerHTML = '';
  for (const r of rows) {
    const resStr = r.resolution || (r.width && r.height ? `${r.width}×${r.height}` : '');
    const modeKey = r.mode || r.label || '--';
    const modeShort = MODE_META[modeKey]?.short || modeKey;
    const title = resStr ? `${modeShort} (${resStr.replace('1280x720', '720p').replace('1920x1080', '1080p')})` : modeShort;

    const med = r.medianMs ?? r.medianFrameMs ?? r.frameMsMedian ?? r.median;
    const p95 = r.p95Ms ?? r.p95FrameMs ?? r.frameMsP95 ?? r.p95;
    const gpu = r.gpuMedianMs ?? r.gpuTimeMs ?? r.gpuMs;
    const draws = r.drawCalls;
    const shipW = r.shipWidthPx ?? r.shipBboxPx?.width ?? r.shipBboxPx?.w;

    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${title}</td>
      <td>${Number.isFinite(med) ? med.toFixed(2) : '--'}</td>
      <td>${Number.isFinite(p95) ? p95.toFixed(2) : '--'}</td>
      <td>${Number.isFinite(gpu) ? gpu.toFixed(2) : 'N/A'}</td>
      <td>${Number.isFinite(draws) ? draws : '--'}</td>
      <td>${Number.isFinite(shipW) ? Math.round(shipW) : '--'}</td>
    `;
    dom.benchTableBody.appendChild(tr);
  }
  dom.benchTableWrap.classList.toggle('is-visible', rows.length > 0);
}

async function handleRunBenchmark() {
  if (!renderer || benchmarkRunning) return;
  benchmarkRunning = true;
  const wasPlaying = state.playing;
  stopLoop();
  const prevW = state.width;
  const prevH = state.height;

  dom.btnRunBenchmark.disabled = true;
  dom.benchStatus.classList.add('is-visible');
  dom.benchStatus.textContent = '基准测试运行中 (720p & 1080p · 每档预热后 3 轮)…';

  try {
    const res = await renderer.runBenchmark({
      resolutions: [
        [1280, 720],
        [1920, 1080],
      ],
      modes: [...MODES],
      scene: state.scene,
      rounds: 3,
      warmupFrames: 10,
      measureFrames: 30,
      onProgress: (info) => {
        if (typeof info === 'string') {
          dom.benchStatus.textContent = info;
        } else if (info && info.mode) {
          dom.benchStatus.textContent = `测试中: ${info.width}×${info.height} · ${info.mode} (第 ${info.round ?? 1} 轮)…`;
        }
      },
    });
    renderBenchmarkResults(res);
    dom.benchStatus.textContent = '基准测试完成 (结果已汇总于下表)';
    window.__EXP_F_LAST_BENCHMARK__ = res;
  } catch (err) {
    console.error('[exp_f] Benchmark failed:', err);
    dom.benchStatus.textContent = `基准测试失败: ${err?.message || err}`;
  } finally {
    applyCanvasSize(prevW, prevH);
    syncUiFromState();
    renderCurrentFrame();
    benchmarkRunning = false;
    dom.btnRunBenchmark.disabled = false;
    if (wasPlaying) startLoop();
  }
}

function bindEvents() {
  // Resolution switcher
  for (const btn of dom.resBtns) {
    btn.addEventListener('click', () => {
      const [w, h] = btn.dataset.res.split('x').map(Number);
      applyCanvasSize(w, h);
      syncUiFromState();
      renderCurrentFrame();
    });
  }

  // Shading mode buttons (primary + diagnostic)
  for (const btn of dom.modeBtns) {
    btn.addEventListener('click', () => {
      setMode(btn.dataset.mode);
    });
  }

  // View layout buttons
  for (const btn of dom.layoutBtns) {
    btn.addEventListener('click', () => {
      state.viewLayout = btn.dataset.layout;
      syncUiFromState();
      renderCurrentFrame();
    });
  }

  // Split controls
  dom.selectModeA.addEventListener('change', () => {
    state.modeA = dom.selectModeA.value;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.selectModeB.addEventListener('change', () => {
    state.modeB = dom.selectModeB.value;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.btnSwapAB.addEventListener('click', () => {
    const tmp = state.modeA;
    state.modeA = state.modeB;
    state.modeB = tmp;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.splitSlider.addEventListener('input', () => {
    state.splitPos = clamp(Number(dom.splitSlider.value), 0.05, 0.95);
    syncUiFromState();
    renderCurrentFrame();
  });

  // Draggable split divider right on canvas
  const updateSplitFromPointer = (e) => {
    const pt = pointerEventToCanvasPx(e);
    if (!pt) return;
    state.splitPos = clamp(pt.nx, 0.02, 0.98);
    syncUiFromState();
    renderCurrentFrame();
  };

  dom.splitDivider.addEventListener('pointerdown', (e) => {
    if (state.viewLayout !== 'split') return;
    e.preventDefault();
    e.stopPropagation();
    draggingSplit = true;
    dom.splitDivider.setPointerCapture?.(e.pointerId);
    updateSplitFromPointer(e);
  });

  window.addEventListener('pointermove', (e) => {
    if (!draggingSplit) return;
    updateSplitFromPointer(e);
  });

  window.addEventListener('pointerup', () => {
    draggingSplit = false;
  });

  // Scene selector
  for (const btn of dom.sceneBtns) {
    btn.addEventListener('click', () => {
      const nextScene = btn.dataset.scene;
      if (!SCENES.includes(nextScene)) return;
      state.scene = nextScene;
      syncUiFromState();
      renderCurrentFrame();
    });
  }

  // Transport controls
  dom.btnPlayPause.addEventListener('click', () => {
    if (state.playing) stopLoop();
    else startLoop();
  });

  dom.btnReset.addEventListener('click', () => {
    jumpToTime(0.0);
  });

  dom.btnLoop.addEventListener('click', () => {
    state.loop = !state.loop;
    syncUiFromState();
  });

  dom.btnPrevFrame.addEventListener('click', () => stepFrames(-1));
  dom.btnNextFrame.addEventListener('click', () => stepFrames(+1));

  dom.timelineScrubber.addEventListener('input', () => {
    stopLoop();
    const f = clamp(Number(dom.timelineScrubber.value), 0, TOTAL_FRAMES);
    state.timeSec = f / FPS;
    syncUiFromState();
    renderCurrentFrame();
  });

  for (const btn of dom.presetBtns) {
    btn.addEventListener('click', () => {
      jumpToTime(Number(btn.dataset.jump));
    });
  }

  // Magnifier / Zoom Loupe
  const toggleLoupe = (force) => {
    state.loupeEnabled = force !== undefined ? Boolean(force) : !state.loupeEnabled;
    syncUiFromState();
    renderCurrentFrame();
  };

  dom.btnToggleLoupe.addEventListener('click', () => toggleLoupe());
  dom.loupeCloseBtn.addEventListener('click', () => toggleLoupe(false));

  for (const btn of dom.loupeZoomBtns) {
    btn.addEventListener('click', () => {
      state.loupeZoom = Number(btn.dataset.loupeZoom) || 3;
      if (!state.loupeEnabled) state.loupeEnabled = true;
      syncUiFromState();
      scheduleLoupeRefresh();
    });
  }

  dom.viewportFrame.addEventListener('pointermove', (e) => {
    if (!state.loupeEnabled || state.loupePinned || draggingSplit) return;
    const pt = pointerEventToCanvasPx(e);
    if (!pt) return;
    state.loupeX = pt.x;
    state.loupeY = pt.y;
    scheduleLoupeRefresh();
  });

  dom.viewportFrame.addEventListener('click', (e) => {
    if (!state.loupeEnabled || draggingSplit) return;
    if (e.target.closest('.split-divider')) return;
    const pt = pointerEventToCanvasPx(e);
    if (!pt) return;
    state.loupeX = pt.x;
    state.loupeY = pt.y;
    state.loupePinned = !state.loupePinned;
    syncUiFromState();
    scheduleLoupeRefresh();
  });

  // Diagnostic switches
  dom.chkShipOnly.addEventListener('change', () => {
    state.shipOnly = dom.chkShipOnly.checked;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.chkT7FixedCrop.addEventListener('change', () => {
    state.t7FixedCropDiag = dom.chkT7FixedCrop.checked;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.chkFixMat2SR.addEventListener('change', () => {
    state.fixMat2SR = dom.chkFixMat2SR.checked;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.chkStraightAlpha.addEventListener('change', () => {
    state.straightAlphaDiag = dom.chkStraightAlpha.checked;
    syncUiFromState();
    renderCurrentFrame();
  });

  dom.chkShowLandmarks.addEventListener('change', async () => {
    state.showLandmarks = dom.chkShowLandmarks.checked;
    if (state.showLandmarks) {
      await ensureLandmarksLoaded();
    }
    syncUiFromState();
    renderCurrentFrame();
  });

  // Parameter sliders
  const bindSlider = (el, key) => {
    el.addEventListener('input', () => {
      state[key] = Number(el.value);
      syncUiFromState();
      renderCurrentFrame();
    });
  };
  bindSlider(dom.rngKuwRadius, 'kuwRadius');
  bindSlider(dom.rngKuwMix, 'kuwMix');
  bindSlider(dom.rngStrokeStrength, 'strokeStrength');
  bindSlider(dom.rngNormalStrength, 'normalStrength');

  dom.btnResetParams.addEventListener('click', () => {
    state.kuwRadius = DEFAULT_PARAMS.kuwRadius;
    state.kuwMix = DEFAULT_PARAMS.kuwMix;
    state.strokeStrength = DEFAULT_PARAMS.strokeStrength;
    state.normalStrength = DEFAULT_PARAMS.normalStrength;
    syncUiFromState();
    renderCurrentFrame();
  });

  // Benchmark button
  dom.btnRunBenchmark.addEventListener('click', handleRunBenchmark);

  // Keyboard shortcuts
  window.addEventListener('keydown', (e) => {
    const tag = e.target?.tagName;
    if (tag === 'SELECT' || tag === 'TEXTAREA') return;
    if (tag === 'INPUT' && e.target.type !== 'range' && e.target.type !== 'checkbox') return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;

    if (e.key === '1') {
      e.preventDefault();
      setMode('f0_off');
    } else if (e.key === '2') {
      e.preventDefault();
      setMode('f0_on');
    } else if (e.key === '3') {
      e.preventDefault();
      setMode('f1');
    } else if (e.key === '4') {
      e.preventDefault();
      setMode('f3');
    } else if (e.code === 'Space' || e.key === ' ') {
      e.preventDefault();
      if (state.playing) stopLoop();
      else startLoop();
    } else if (e.key === 'r' || e.key === 'R') {
      e.preventDefault();
      jumpToTime(0.0);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      stepFrames(e.shiftKey ? -10 : -1);
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      stepFrames(e.shiftKey ? +10 : +1);
    } else if (e.key === 'z' || e.key === 'Z') {
      e.preventDefault();
      toggleLoupe();
    } else if (e.key === 'Escape' && state.loupeEnabled) {
      e.preventDefault();
      if (state.loupePinned) {
        state.loupePinned = false;
        syncUiFromState();
        drawOverlay();
      } else {
        toggleLoupe(false);
      }
    }
  });
}

function getCanvasDataUrlSafe() {
  if (renderer) {
    const gl = renderer.gl || dom.glCanvas.getContext('webgl2');
    const preserved = Boolean(gl?.getContextAttributes?.()?.preserveDrawingBuffer);
    if (!preserved) {
      renderCurrentFrame({ skipTelemetry: true });
    }
  }
  return dom.glCanvas.toDataURL('image/png');
}

function exposeHeadlessApi() {
  window.__EXP_F__ = {
    get renderer() {
      return renderer;
    },
    getState() {
      return { ...state };
    },
    setState(patch = {}) {
      // Stop auto-play for deterministic headless capture unless explicitly requested
      if (patch.playing !== true) {
        stopLoop();
      }

      const prevW = state.width;
      const prevH = state.height;

      if (patch.scene !== undefined && SCENES.includes(patch.scene)) {
        state.scene = patch.scene;
      }
      if (patch.mode !== undefined && ALL_MODES.includes(patch.mode)) {
        state.mode = patch.mode;
      }
      if (patch.viewLayout !== undefined && (patch.viewLayout === 'single' || patch.viewLayout === 'split' || patch.viewLayout === 'quad')) {
        state.viewLayout = patch.viewLayout;
      }
      if (patch.modeA !== undefined && ALL_MODES.includes(patch.modeA)) {
        state.modeA = patch.modeA;
      }
      if (patch.modeB !== undefined && ALL_MODES.includes(patch.modeB)) {
        state.modeB = patch.modeB;
      }
      if (patch.splitPos !== undefined && Number.isFinite(Number(patch.splitPos))) {
        state.splitPos = clamp(Number(patch.splitPos), 0.0, 1.0);
      }
      if (patch.timeSec !== undefined && Number.isFinite(Number(patch.timeSec))) {
        state.timeSec = clamp(Number(patch.timeSec), 0.0, TIMELINE_DURATION);
      }
      if (patch.kuwRadius !== undefined && Number.isFinite(Number(patch.kuwRadius))) {
        state.kuwRadius = Number(patch.kuwRadius);
      }
      if (patch.kuwMix !== undefined && Number.isFinite(Number(patch.kuwMix))) {
        state.kuwMix = Number(patch.kuwMix);
      }
      if (patch.strokeStrength !== undefined && Number.isFinite(Number(patch.strokeStrength))) {
        state.strokeStrength = Number(patch.strokeStrength);
      }
      if (patch.normalStrength !== undefined && Number.isFinite(Number(patch.normalStrength))) {
        state.normalStrength = Number(patch.normalStrength);
      }
      if (patch.fixMat2SR !== undefined) state.fixMat2SR = Boolean(patch.fixMat2SR);
      if (patch.t7FixedCropDiag !== undefined) state.t7FixedCropDiag = Boolean(patch.t7FixedCropDiag);
      if (patch.straightAlphaDiag !== undefined) state.straightAlphaDiag = Boolean(patch.straightAlphaDiag);
      if (patch.t7OriginalDiag !== undefined) state.t7OriginalDiag = Boolean(patch.t7OriginalDiag);
      if (patch.shipOnly !== undefined) state.shipOnly = Boolean(patch.shipOnly);
      if (patch.showLandmarks !== undefined) state.showLandmarks = Boolean(patch.showLandmarks);
      if (patch.loop !== undefined) state.loop = Boolean(patch.loop);

      const nextW = patch.width !== undefined && Number.isFinite(Number(patch.width)) ? Math.round(Number(patch.width)) : prevW;
      const nextH = patch.height !== undefined && Number.isFinite(Number(patch.height)) ? Math.round(Number(patch.height)) : prevH;
      if (nextW !== prevW || nextH !== prevH) {
        applyCanvasSize(nextW, nextH);
      }

      syncUiFromState();
      if (patch.playing === true) {
        startLoop();
      }
      return { ...state };
    },
    renderNow() {
      return renderCurrentFrame();
    },
    getEnv() {
      return renderer ? renderer.getEnvironmentInfo() : null;
    },
    projectLandmarks(landmarks) {
      if (!renderer) return [];
      const pts = landmarks || loadedLandmarks || [];
      return renderer.projectLandmarks(pts, state.scene, state.timeSec);
    },
    getCanvasDataUrl() {
      return getCanvasDataUrlSafe();
    },
    readPixelsBase64() {
      return getCanvasDataUrlSafe();
    },
    async runBenchmark(cfg) {
      if (!renderer) throw new Error('Renderer not initialized');
      stopLoop();
      const res = await renderer.runBenchmark(cfg);
      renderBenchmarkResults(res);
      return res;
    },
  };
  window.__EXP_F_READY__ = true;
}

async function init() {
  cacheDom();
  populateSplitDropdowns();
  parseUrlParams();
  applyCanvasSize(state.width, state.height);
  syncUiFromState();
  bindEvents();

  setStatus('正在载入货船模型与 WebGL2 着色器…', 'assets/hero_ship_lod.glb · shaders/*.glsl');

  try {
    renderer = new ShipNPRRenderer(dom.glCanvas, {
      width: state.width,
      height: state.height,
    });
    await renderer.init();

    // Ensure backing size matches parsed query dimensions
    applyCanvasSize(state.width, state.height);

    envInfo = renderer.getEnvironmentInfo();
    updateRendererBadge(envInfo);

    if (state.showLandmarks) {
      await ensureLandmarksLoaded();
    }

    hideStatus();
    syncUiFromState();
    renderCurrentFrame();

    exposeHeadlessApi();

    if (state.playing && !state.headless) {
      startLoop();
    }
  } catch (err) {
    console.error('[exp_f] Initialization failed:', err);
    window.__EXP_F_ERROR__ = String(err?.stack || err?.message || err);
    setStatus(
      'WebGL2 对照台初始化失败',
      String(err?.message || err),
      true,
    );
  }
}

init();
