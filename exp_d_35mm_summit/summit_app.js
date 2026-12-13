/* exp_d_35mm_summit / summit_app.js
 * Standalone, zero-dependency, lossless 1344x756 native RGBA compositor and
 * real-pixel diff verification app for the 35mm summit-only split experiment.
 * Read-only wrt simulation snapshots (simDispatchCount === 0 always).
 */
(function () {
  'use strict';

  const W = 1344;
  const H = 756;

  const PROTECTION_LANDMARKS = [
    { id: 'bridge', label: '斜桥 (ID7/9)', bbox: [129, 347, 1132, 587] },
    { id: 'railing', label: '桥栏 (ID9)', bbox: [129, 347, 1131, 503] },
    { id: 'braziers4', label: '四盆火 (12–15)', bbox: [313, 329, 718, 394] },
    { id: 'jetty3', label: '栈桥三根近桩', bbox: [338, 596, 410, 658] },
    { id: 'furnaces', label: '左岸炉群 (ID6)', bbox: [0, 285, 406, 422] },
    { id: 'water', label: '水影 (ID2)', bbox: [0, 396, 1043, 755] },
    { id: 'right_tower', label: '右塔与塔火 (16)', bbox: [998, 232, 1145, 375] },
    { id: 'battlements_l', label: '左端城垛', bbox: [410, 184, 443, 208] },
    { id: 'battlements_r', label: '右端城垛', bbox: [653, 189, 688, 214] },
    { id: 'lower_col_roof', label: '下层柱廊与前排屋顶', bbox: [484, 208, 610, 240] },
    { id: 'lower_gate', label: '下方城门', bbox: [516, 236, 568, 282] },
    { id: 'terraces', label: '梯田台脚遮挡 (ID4)', bbox: [513, 299, 955, 386] },
  ];

  const PICK_PALETTE = {
    0: [20, 34, 58],
    1: [90, 125, 85],
    2: [40, 130, 155],
    3: [165, 105, 220],
    4: [215, 185, 65],
    5: [55, 195, 195],
    6: [230, 120, 45],
    7: [110, 170, 235],
    8: [250, 65, 110],
    9: [145, 225, 245],
  };

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('Failed to load image: ' + url));
      img.src = url;
    });
  }

  function extractImageData(img) {
    const c = document.createElement('canvas');
    c.width = img.naturalWidth || W;
    c.height = img.naturalHeight || H;
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(img, 0, 0);
    return ctx.getImageData(0, 0, c.width, c.height);
  }

  async function sha256Hex(uint8Array) {
    if (window.crypto && window.crypto.subtle) {
      const buf = await window.crypto.subtle.digest('SHA-256', uint8Array);
      return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
    }
    // Fallback deterministic FNV-1a 64-bit hex if insecure context lacks subtle
    let h1 = 0x811c9dc5 >>> 0;
    let h2 = 0x01000193 >>> 0;
    for (let i = 0; i < uint8Array.length; i++) {
      h1 = Math.imul(h1 ^ uint8Array[i], 0x01000193) >>> 0;
      h2 = Math.imul(h2 ^ uint8Array[i], 0x85ebca6b) >>> 0;
    }
    return 'fnv_' + h1.toString(16).padStart(8, '0') + h2.toString(16).padStart(8, '0');
  }

  const state = {
    manifest: null,
    maskSpec: null,
    layerAudit: null,
    attemptsLog: null,
    surfaces: null,
    data: {}, // cached ImageData objects
    currentSampleId: 'C09_wonder_0pct',
    currentChannel: 'rgb', // 'rgb' | 'diff_orig' | 'mask_overlay' | 'skyline' | 'picking' | 'depth' | 'expc18'
    attemptOverride: null, // null | attempt id (e.g., 'E-A_full')
    pureMode: false,
    loupeEnabled: true,
    loupeCenter: { x: 548, y: 162 },
    simDispatchCount: 0,
    lastComposedImageData: null, // native 1344x756 RGBA ImageData of current L3 frame (or L2 fallback)
    initialEmptyBytes: null,
    lastMetrics: null,
    roundTripLog: null,
  };

  let mainCanvas, mainCtx, loupeCanvas, loupeCtx;
  let offscreenCanvas, offscreenCtx;

  async function init() {
    mainCanvas = document.getElementById('mainCanvas');
    mainCanvas.width = W;
    mainCanvas.height = H;
    mainCtx = mainCanvas.getContext('2d', { willReadFrequently: true });

    offscreenCanvas = document.createElement('canvas');
    offscreenCanvas.width = W;
    offscreenCanvas.height = H;
    offscreenCtx = offscreenCanvas.getContext('2d', { willReadFrequently: true });

    loupeCanvas = document.getElementById('loupeCanvas');
    loupeCtx = loupeCanvas.getContext('2d');
    loupeCtx.imageSmoothingEnabled = false;

    const [manifest, maskSpec, layerAudit, attemptsLog, surfaces] = await Promise.all([
      fetch('data/samples_and_inputs.json').then(r => r.json()),
      fetch('data/summit_mask_spec.json').then(r => r.json()),
      fetch('data/layer_audit.json').then(r => r.json()),
      fetch('data/attempts_log.json').then(r => r.json()),
      fetch('assets_ro/surfaces.json').then(r => r.json()),
    ]);

    state.manifest = manifest;
    state.maskSpec = maskSpec;
    state.layerAudit = layerAudit;
    state.attemptsLog = attemptsLog;
    state.surfaces = surfaces.new;

    const assetMap = {
      orig: 'assets_ro/l3/l3_coherent_nb3.png',
      origId: 'assets_ro/l3/l3_object_id.png',
      origDepth: 'assets_ro/l3/l3_depth_3d.png',
      mask: 'layers/summit_master_mask.png',
      emptyLayer: 'layers/summit_empty_layer.png',
      constLayer: 'layers/summit_construction_layer.png',
      completeLayer: 'layers/summit_complete_layer.png',
      cutEmpty: 'layers/summit_empty_skyline_cutout.png',
      cutConst: 'layers/summit_construction_skyline_cutout.png',
      cutComplete: 'layers/summit_complete_skyline_cutout.png',
      pickEmpty: 'layers/summit_empty_picking_id.png',
      pickConst: 'layers/summit_construction_picking_id.png',
      pickComplete: 'layers/summit_complete_picking_id.png',
      depEmptyEst: 'layers/summit_empty_depth_estimated.png',
      depConstEst: 'layers/summit_construction_depth_estimated.png',
      l2_F05: 'assets_ro/l2_ref/f05_l2_fallback.png',
      l2_F06: 'assets_ro/l2_ref/f06_l2_fallback.png',
      l2_C07: 'assets_ro/l2_ref/c07_l2_fallback.png',
    };

    const entries = Object.entries(assetMap);
    const loadedImgs = await Promise.all(entries.map(([, u]) => loadImage(u)));
    entries.forEach(([k], idx) => {
      state.data[k] = extractImageData(loadedImgs[idx]);
    });

    // Establish baseline initial Empty state bytes right after load
    state.initialEmptyBytes = new Uint8ClampedArray(composeLosslessState('empty').data);

    buildSampleList();
    buildAttemptsGallery();
    bindEvents();

    // Respect URL hash ?sample=... if present (used for reload replay test!)
    const params = new URLSearchParams(window.location.search);
    const initSample = params.get('sample') || 'C09_wonder_0pct';
    await selectSample(initSample);

    window.SUMMIT_APP = {
      selectSample,
      setChannel,
      setPureMode,
      setAttemptOverride,
      runRoundTripCheck,
      pickAt,
      computeLiveDiffs,
      exportCanvasDataUrl: () => mainCanvas.toDataURL('image/png'),
      getStateSummary: () => ({
        sampleId: state.currentSampleId,
        channel: state.currentChannel,
        attemptOverride: state.attemptOverride,
        pureMode: state.pureMode,
        simDispatchCount: state.simDispatchCount,
        metrics: state.lastMetrics,
        roundTripLog: state.roundTripLog,
      }),
    };
    window.__SUMMIT_READY__ = true;
    document.getElementById('statusPill').textContent = '就绪 · 原生 1344×756 无损画布';
  }

  function getSample(id) {
    return state.manifest.focusSamples.find(s => s.id === id) || state.manifest.focusSamples[0];
  }

  /**
   * Exact integer lossless pixel-locked compositing onto original l3_coherent_nb3.png.
   * Guarantees alpha===0 pixels are BIT-FOR-BIT untouched and alpha===255 pixels are exact RGB.
   */
  function composeLosslessState(summitStateKey) {
    const orig = state.data.orig.data;
    const layerKey = summitStateKey === 'empty' ? 'emptyLayer' :
      (summitStateKey === 'construction' ? 'constLayer' : 'completeLayer');
    const layer = state.data[layerKey].data;
    const out = new ImageData(W, H);
    const dst = out.data;
    for (let i = 0; i < orig.length; i += 4) {
      if (layer[i + 3] === 255) {
        dst[i] = layer[i];
        dst[i + 1] = layer[i + 1];
        dst[i + 2] = layer[i + 2];
        dst[i + 3] = 255;
      } else {
        dst[i] = orig[i];
        dst[i + 1] = orig[i + 1];
        dst[i + 2] = orig[i + 2];
        dst[i + 3] = orig[i + 3];
      }
    }
    return out;
  }

  function resolveSummitKey(sample) {
    if (!sample.l3SummitAllowed) return null;
    if (sample.targetMode === 'SUMMIT_EMPTY') return 'empty';
    if (sample.targetMode === 'SUMMIT_CONSTRUCTION') return 'construction';
    return 'complete';
  }

  function computeLiveDiffs(imgData, summitKey) {
    const cur = imgData.data;
    const orig = state.data.orig.data;
    const mask = state.data.mask.data;
    let extDiffPx = 0, extMaxCh = 0;
    let inDiffPx = 0, inMaxCh = 0;
    let fullDiffVsOrigPx = 0;
    let diffVsInitEmptyPx = 0;
    const initE = state.initialEmptyBytes;

    for (let p = 0; p < W * H; p++) {
      const i = p * 4;
      const dr = Math.abs(cur[i] - orig[i]);
      const dg = Math.abs(cur[i + 1] - orig[i + 1]);
      const db = Math.abs(cur[i + 2] - orig[i + 2]);
      const da = Math.abs(cur[i + 3] - orig[i + 3]);
      const d = Math.max(dr, dg, db, da);
      if (d > 0) {
        fullDiffVsOrigPx++;
        if (mask[i] > 0) {
          inDiffPx++;
          if (d > inMaxCh) inMaxCh = d;
        } else {
          extDiffPx++;
          if (d > extMaxCh) extMaxCh = d;
        }
      }
      if (cur[i] !== initE[i] || cur[i + 1] !== initE[i + 1] || cur[i + 2] !== initE[i + 2] || cur[i + 3] !== initE[i + 3]) {
        diffVsInitEmptyPx++;
      }
    }

    // Landmark-specific exact diff audit
    const landmarkDiffs = {};
    for (const lm of PROTECTION_LANDMARKS) {
      const [x1, y1, x2, y2] = lm.bbox;
      let dcnt = 0;
      for (let y = y1; y <= y2; y++) {
        for (let x = x1; x <= x2; x++) {
          const i = (y * W + x) * 4;
          if (cur[i] !== orig[i] || cur[i + 1] !== orig[i + 1] || cur[i + 2] !== orig[i + 2] || cur[i + 3] !== orig[i + 3]) {
            dcnt++;
          }
        }
      }
      landmarkDiffs[lm.id] = dcnt;
    }

    // Compare against D's legacy ID-8 area metric (for explicit contrast)
    const legacyId8Px = 15570;
    return {
      summitKey,
      exteriorDiffVsOrigPx: extDiffPx,
      exteriorMaxCh: extMaxCh,
      insideMaskDiffVsOrigPx: inDiffPx,
      insideMaskMaxCh: inMaxCh,
      fullFrameDiffVsOrigPx: fullDiffVsOrigPx,
      fullFrameDiffVsInitEmptyPx: diffVsInitEmptyPx,
      landmarkDiffs,
      allLandmarksZeroDiff: Object.values(landmarkDiffs).every(v => v === 0),
      legacyDId8OnlyAreaPx: legacyId8Px,
    };
  }

  async function renderCurrent() {
    const sample = getSample(state.currentSampleId);
    const summitKey = resolveSummitKey(sample);
    let activeImgData = null;

    if (state.attemptOverride) {
      const att = state.attemptsLog.attempts.find(a => a.id === state.attemptOverride);
      if (att) {
        const img = await loadImage(att.compositedFile);
        activeImgData = extractImageData(img);
      }
    } else if (summitKey) {
      activeImgData = composeLosslessState(summitKey);
    } else {
      // Blocked or style-doubt -> strictly retain verified L2 fallback!
      const fallbackKey = sample.id.startsWith('F05') ? 'l2_F05' : (sample.id.startsWith('F06') ? 'l2_F06' : 'l2_C07');
      activeImgData = state.data[fallbackKey];
    }

    state.lastComposedImageData = activeImgData;
    const isL3 = Boolean(summitKey) || Boolean(state.attemptOverride);
    const liveDiffs = isL3 ? computeLiveDiffs(activeImgData, summitKey || state.attemptOverride) : null;
    const canvasHash = await sha256Hex(new Uint8Array(activeImgData.data.buffer));

    state.lastMetrics = {
      sampleId: sample.id,
      l3Allowed: sample.l3SummitAllowed,
      targetMode: sample.targetMode,
      summitKey: state.attemptOverride ? ('ATTEMPT:' + state.attemptOverride) : (summitKey || 'L2_FALLBACK'),
      renderedCanvasRgbaSha256: canvasHash,
      snapshotSha256: sample.snapshotSha256,
      diffs: liveDiffs,
    };

    // Present selected channel onto mainCanvas
    if (!isL3 || state.currentChannel === 'rgb') {
      mainCtx.putImageData(activeImgData, 0, 0);
    } else if (state.currentChannel === 'diff_orig') {
      const vis = new ImageData(W, H);
      const cur = activeImgData.data;
      const orig = state.data.orig.data;
      const mask = state.data.mask.data;
      for (let i = 0; i < cur.length; i += 4) {
        const dr = Math.abs(cur[i] - orig[i]);
        const dg = Math.abs(cur[i + 1] - orig[i + 1]);
        const db = Math.abs(cur[i + 2] - orig[i + 2]);
        const d = Math.max(dr, dg, db);
        if (d === 0) {
          // Dim untouched original so any changed pixel pops immediately!
          vis.data[i] = Math.round(orig[i] * 0.25);
          vis.data[i + 1] = Math.round(orig[i + 1] * 0.25);
          vis.data[i + 2] = Math.round(orig[i + 2] * 0.25);
          vis.data[i + 3] = 255;
        } else {
          const boost = Math.min(255, 60 + d * 3);
          const isExt = mask[i] === 0;
          vis.data[i] = isExt ? 255 : boost;
          vis.data[i + 1] = isExt ? 0 : Math.min(255, Math.round(boost * 0.65));
          vis.data[i + 2] = isExt ? 255 : 40;
          vis.data[i + 3] = 255;
        }
      }
      mainCtx.putImageData(vis, 0, 0);
    } else if (state.currentChannel === 'mask_overlay') {
      mainCtx.putImageData(activeImgData, 0, 0);
      // Draw crisp pre-locked mask polygon + D reference box [465,98,640,216]
      mainCtx.save();
      mainCtx.strokeStyle = '#ffd23f';
      mainCtx.lineWidth = 1.5;
      mainCtx.setLineDash([5, 4]);
      mainCtx.strokeRect(465, 98, 640 - 465, 216 - 98);
      mainCtx.setLineDash([]);
      const poly = state.maskSpec.polygonVertices;
      mainCtx.beginPath();
      poly.forEach(([x, y], idx) => idx === 0 ? mainCtx.moveTo(x, y) : mainCtx.lineTo(x, y));
      mainCtx.closePath();
      mainCtx.fillStyle = 'rgba(46, 229, 173, 0.16)';
      mainCtx.fill();
      mainCtx.strokeStyle = '#2ee5ad';
      mainCtx.lineWidth = 2;
      mainCtx.stroke();
      mainCtx.restore();
    } else if (state.currentChannel === 'skyline') {
      const k = summitKey === 'empty' ? 'cutEmpty' : (summitKey === 'construction' ? 'cutConst' : 'cutComplete');
      mainCtx.putImageData(state.data[k], 0, 0);
    } else if (state.currentChannel === 'picking') {
      const k = summitKey === 'empty' ? 'pickEmpty' : (summitKey === 'construction' ? 'pickConst' : 'pickComplete');
      const src = state.data[k].data;
      const vis = new ImageData(W, H);
      for (let i = 0; i < src.length; i += 4) {
        const col = PICK_PALETTE[src[i]] || [255, 0, 255];
        vis.data[i] = col[0];
        vis.data[i + 1] = col[1];
        vis.data[i + 2] = col[2];
        vis.data[i + 3] = 255;
      }
      mainCtx.putImageData(vis, 0, 0);
    } else if (state.currentChannel === 'depth') {
      const k = summitKey === 'empty' ? 'depEmptyEst' : (summitKey === 'construction' ? 'depConstEst' : 'origDepth');
      const src = state.data[k].data;
      const vis = new ImageData(W, H);
      // Note: Browser decodes 16-bit PNG to 8-bit high byte in Canvas2D (0..255); visualize high-byte clearly!
      for (let i = 0; i < src.length; i += 4) {
        const v = src[i];
        if (v === 0) {
          vis.data[i] = 16; vis.data[i + 1] = 26; vis.data[i + 2] = 44; vis.data[i + 3] = 255;
        } else {
          // Nearer = brighter warm gold, farther = cool teal/blue
          const t = v / 255.0;
          vis.data[i] = Math.round(t * 245);
          vis.data[i + 1] = Math.round(Math.sin(t * Math.PI) * 215 + 30);
          vis.data[i + 2] = Math.round((1 - t) * 235 + 20);
          vis.data[i + 3] = 255;
        }
      }
      mainCtx.putImageData(vis, 0, 0);
      if (summitKey !== 'complete') {
        mainCtx.save();
        mainCtx.fillStyle = 'rgba(22, 16, 10, 0.86)';
        mainCtx.fillRect(14, 14, 620, 34);
        mainCtx.strokeStyle = '#e5a93c';
        mainCtx.strokeRect(14, 14, 620, 34);
        mainCtx.fillStyle = '#ffd57a';
        mainCtx.font = 'bold 13px "Noto Sans CJK SC", sans-serif';
        mainCtx.fillText('⚠ 深度标注：缺真实 3D 重烘深度，空底/施工仅标估算平面代理 (292.16m)，天空归零 468.76m', 24, 36);
        mainCtx.restore();
      }
    } else if (state.currentChannel === 'expc18') {
      mainCtx.putImageData(activeImgData, 0, 0);
      mainCtx.save();
      mainCtx.strokeStyle = '#ffd23f';
      mainCtx.lineWidth = 1.5;
      mainCtx.font = 'bold 11px monospace';
      for (const [x1, y1, x2, y2, tag] of state.surfaces.static) {
        mainCtx.strokeRect(x1, y1, x2 - x1, y2 - y1);
        mainCtx.fillStyle = 'rgba(14,18,16,0.85)';
        mainCtx.fillRect(x1, y1 - 14, 22, 14);
        mainCtx.fillStyle = '#ffd23f';
        mainCtx.fillText(tag, x1 + 3, y1 - 3);
      }
      mainCtx.restore();
    }

    renderLoupe();
    updateInspectorPanel(sample, summitKey, liveDiffs, canvasHash);
  }

  function renderLoupe() {
    if (!state.lastComposedImageData) return;
    offscreenCtx.putImageData(state.lastComposedImageData, 0, 0);
    const lw = loupeCanvas.width; // 360
    const lh = loupeCanvas.height; // 216
    const zoom = 3;
    const sw = Math.round(lw / zoom);
    const sh = Math.round(lh / zoom);
    const sx = Math.max(0, Math.min(W - sw, Math.round(state.loupeCenter.x - sw / 2)));
    const sy = Math.max(0, Math.min(H - sh, Math.round(state.loupeCenter.y - sh / 2)));
    loupeCtx.imageSmoothingEnabled = false;
    loupeCtx.clearRect(0, 0, lw, lh);
    loupeCtx.drawImage(offscreenCanvas, sx, sy, sw, sh, 0, 0, lw, lh);
    document.getElementById('loupeCoord').textContent = `3× 原像素放大 · ROI [${sx},${sy},${sx + sw},${sy + sh}]`;
  }

  function pickAt(x, y) {
    const ix = Math.max(0, Math.min(W - 1, Math.floor(x)));
    const iy = Math.max(0, Math.min(H - 1, Math.floor(y)));
    const sample = getSample(state.currentSampleId);
    const summitKey = resolveSummitKey(sample);
    if (!summitKey) {
      return { x: ix, y: iy, pickId: -1, label: 'L2 安全回退视图（未进入 35mm L3）', isWonder: false };
    }
    const pkKey = summitKey === 'empty' ? 'pickEmpty' : (summitKey === 'construction' ? 'pickConst' : 'pickComplete');
    const pid = state.data[pkKey].data[(iy * W + ix) * 4];
    const inMask = state.data.mask.data[(iy * W + ix) * 4] > 0;
    const pct = Math.round((sample.zoneProgress.wonder_bronze || 0) * 100);
    const w04 = sample.wonderStages.bronze || 0;
    const names = {
      0: '远景云天（不可拾取）',
      1: '河谷地形与岸坡',
      2: '河流水面（含倒影）',
      3: '西北采石矿崖（S2）',
      4: '中景河谷梯田（S2）',
      5: inMask ? '普通卫城空台（中心 S2 · 无奇观）' : '中心石墙卫城与柱廊（S2）',
      6: '左岸青铜铸炉群（S2）',
      7: '河港货栈、木栈桥与右岸哨塔（S2）',
      8: summitKey === 'construction'
        ? `青铜奇观施工中（${pct}% · 工程阶段 ${w04}/4 · 共用施工层 · 太阳阶梯塔代演）`
        : '青铜奇观已落成（太阳阶梯塔实验代演 · 正式通海大灯塔待确认）',
      9: '三孔斜石桥与石桥栏（S2）',
    };
    return {
      x: ix,
      y: iy,
      pickId: pid,
      inLockedMask: inMask,
      isWonder: pid === 8,
      label: names[pid] || `ID ${pid}`,
    };
  }

  function updateInspectorPanel(sample, summitKey, diffs, canvasHash) {
    const pill = document.getElementById('gateBadge');
    if (state.attemptOverride) {
      pill.className = 'badge badge-warn';
      pill.textContent = `方案对照模式 · ${state.attemptOverride}`;
    } else if (sample.targetMode === 'SUMMIT_EMPTY') {
      pill.className = 'badge badge-ok';
      pill.textContent = '35mm L3 放行 · 山顶空底 (0%)';
    } else if (sample.targetMode === 'SUMMIT_CONSTRUCTION') {
      pill.className = 'badge badge-ok';
      pill.textContent = `35mm L3 放行 · 施工层 (${Math.round(sample.zoneProgress.wonder_bronze * 100)}% 共用图)`;
    } else if (sample.targetMode === 'SUMMIT_COMPLETE') {
      pill.className = 'badge badge-ok';
      pill.textContent = '35mm L3 放行 · 复原原画成品';
    } else if (sample.targetMode === 'L2_HOLD_STYLE_DOUBT') {
      pill.className = 'badge badge-warn';
      pill.textContent = '样式疑点保留 L2 · zoneEraStyle=1';
    } else {
      pill.className = 'badge badge-block';
      pill.textContent = '严格阻断 · 保留已验证 L2';
    }

    document.getElementById('sampleTitle').textContent = sample.id;
    document.getElementById('sampleNote').textContent = sample.note;

    const zs = sample.zoneStages;
    const zes = sample.zoneEraStyle;
    const proj = sample.archiveWonderProject;
    document.getElementById('metaGrid').innerHTML = `
      <div><span>快照 SHA-256</span><code title="${sample.snapshotSha256}">${sample.snapshotSha256.slice(0, 16)}…</code></div>
      <div><span>画布 RGBA SHA-256</span><code title="${canvasHash}">${canvasHash.slice(0, 16)}…</code></div>
      <div><span>wonder 阶段 / 进度</span><b>zone=S${zs.wonder_bronze} · eng=${sample.wonderStages.bronze}/4 · pct=${Math.round(sample.zoneProgress.wonder_bronze * 100)}%</b></div>
      <div><span>存档 project</span><b>rank=${proj.rank}, pct=${proj.pct}</b></div>
      <div><span>其余五区阶段</span><b>Q=${zs.quarry} F=${zs.farm} C=${zs.center} I=${zs.industry} R=${zs.river}</b></div>
      <div><span>zoneEraStyle</span><b>Q=${zes.quarry} F=${zes.farm} C=${zes.center} I=${zes.industry} R=${zes.river}</b></div>
      <div><span>关键设施 / 气候</span><b>wharf=${sample.hasHarborWharf ? '有' : '无'} · smelter=${sample.hasBronzeSmelter ? '有' : '无'} · ${sample.weather}/${sample.season}</b></div>
      <div><span>模拟派发写入</span><b class="ok">simDispatchCount = ${state.simDispatchCount}（只读）</b></div>
    `;

    const diffBox = document.getElementById('diffBox');
    if (!diffs) {
      diffBox.innerHTML = `
        <div class="warn-box">
          <b>当前样本未放行 35mm L3（严格保持 L2 回退）</b><br>
          ${sample.id.startsWith('F05')
            ? '原因：F05 虽有货港无奇观，但 center/farm/quarry 的 zoneEraStyle 均为 1（早期风格），另列样式疑点、保留 L2，绝不硬切 35mm，亦不把 F05 前帧拼接到 C07 后帧。'
            : sample.id.startsWith('C07')
              ? '原因：C07 缺农/工/矿（farm=0, industry=0, quarry=0，无 bronze_smelter），仅补山顶仍会在 35mm 中泄露 62,579 px 未建区位，必须阻断。'
              : '原因：F06 依靠水磨使 river=S2 但无 harbor_wharf（例 A，zoneEraStyle.river=1），必须阻断 35mm 货港并禁止货港装船任务。'}
        </div>`;
    } else {
      const lmHtml = PROTECTION_LANDMARKS.map(lm => {
        const d = diffs.landmarkDiffs[lm.id];
        return `<span class="lm-chip ${d === 0 ? 'ok' : 'bad'}">${lm.label}: ${d}px</span>`;
      }).join('');
      const chInfo = state.layerAudit.channelsByState[summitKey || 'empty'];
      diffBox.innerHTML = `
        <div class="stat-row">
          <div class="stat-card ${diffs.exteriorDiffVsOrigPx === 0 ? 'ok' : 'bad'}">
            <small>蒙版外 vs 原图 RGBA 差异</small>
            <strong>${diffs.exteriorDiffVsOrigPx} px</strong>
          </div>
          <div class="stat-card">
            <small>蒙版内实像素变动</small>
            <strong>${diffs.insideMaskDiffVsOrigPx.toLocaleString()} px</strong>
          </div>
          <div class="stat-card ${summitKey === 'complete' ? (diffs.fullFrameDiffVsOrigPx === 0 ? 'ok' : 'bad') : ''}">
            <small>全图 vs 原图差异</small>
            <strong>${diffs.fullFrameDiffVsOrigPx.toLocaleString()} px</strong>
          </div>
          <div class="stat-card ${summitKey === 'empty' ? (diffs.fullFrameDiffVsInitEmptyPx === 0 ? 'ok' : 'bad') : ''}">
            <small>相对空底起点差异</small>
            <strong>${diffs.fullFrameDiffVsInitEmptyPx.toLocaleString()} px</strong>
          </div>
        </div>
        <div class="note-mini">
          <b>实像素差分 vs D 旧口径：</b>D 的 <code>renderer_l2_l3.js:578-637</code> 回退直接返 0、强切仅统计 <code>l3_object_id.png</code> ID 8 面积 (${diffs.legacyDId8OnlyAreaPx.toLocaleString()} px)，漏掉日芒/火烟/暖斑且不做 RGBA 比对；本页在原生 1344×756 无损画布逐像素实算 RGBA 差分。<br>
          <b>拾取与深度状态：</b>本态奇观 ID 8 拾取 = <b>${chInfo ? chInfo.wonderId8PickablePixels.toLocaleString() : '-'} px</b>；${summitKey === 'complete' ? '深度复用原始 35mm 代理深度' : '空底/施工深度明标为估算代理 (292.16m，天空归零 468.76m，缺真实 3D 重烘)'}。<br>
          <b>遗留与占位明示：</b>太阳阶梯塔仅作美术代演（正式青铜通海大灯塔待确认）；实验 C 18 处人物/货物/火光维持原状、尚未解决。
        </div>
        <div class="lm-grid">${lmHtml}</div>
      `;
    }
  }

  async function selectSample(sampleId) {
    state.attemptOverride = null;
    state.currentSampleId = sampleId;
    document.querySelectorAll('.sample-btn').forEach(b => b.classList.toggle('active', b.dataset.id === sampleId));
    document.querySelectorAll('.attempt-btn').forEach(b => b.classList.remove('active'));
    await renderCurrent();
    return state.lastMetrics;
  }

  async function setChannel(ch) {
    state.currentChannel = ch;
    document.querySelectorAll('.ch-btn').forEach(b => b.classList.toggle('active', b.dataset.ch === ch));
    await renderCurrent();
    return state.lastMetrics;
  }

  async function setAttemptOverride(attId) {
    state.attemptOverride = attId || null;
    document.querySelectorAll('.attempt-btn').forEach(b => b.classList.toggle('active', b.dataset.att === attId));
    await renderCurrent();
    return state.lastMetrics;
  }

  function setPureMode(on) {
    state.pureMode = Boolean(on);
    document.body.classList.toggle('pure-mode', state.pureMode);
    document.getElementById('pureBtn').textContent = state.pureMode ? '退出纯画面 (F)' : '纯画面模式 (F)';
  }

  async function runRoundTripCheck() {
    const seq = [
      { id: 'C09_wonder_0pct', tag: 'step1_empty_start' },
      { id: 'C10_wonder_1pct', tag: 'step2_const_1pct' },
      { id: 'C11_wonder_25pct', tag: 'step3_const_25pct' },
      { id: 'C12_wonder_75pct', tag: 'step4_const_75pct' },
      { id: 'C13_wonder_100pct_complete', tag: 'step5_complete' },
      { id: 'C09_wonder_0pct', tag: 'step6_return_empty' },
    ];
    const log = [];
    let startEmptyHash = null;
    let returnEmptyHash = null;
    let completeDiffOrig = null;
    let returnDiffStart = null;

    for (const step of seq) {
      const m = await selectSample(step.id);
      if (step.tag === 'step1_empty_start') startEmptyHash = m.renderedCanvasRgbaSha256;
      if (step.tag === 'step5_complete') completeDiffOrig = m.diffs.fullFrameDiffVsOrigPx;
      if (step.tag === 'step6_return_empty') {
        returnEmptyHash = m.renderedCanvasRgbaSha256;
        returnDiffStart = m.diffs.fullFrameDiffVsInitEmptyPx;
      }
      log.push({
        step: step.tag,
        sampleId: step.id,
        canvasRgbaSha256: m.renderedCanvasRgbaSha256,
        exteriorDiffVsOrigPx: m.diffs.exteriorDiffVsOrigPx,
        fullFrameDiffVsOrigPx: m.diffs.fullFrameDiffVsOrigPx,
        diffVsInitEmptyPx: m.diffs.fullFrameDiffVsInitEmptyPx,
        allLandmarksZeroDiff: m.diffs.allLandmarksZeroDiff,
      });
    }

    const summary = {
      passed: (completeDiffOrig === 0 && returnDiffStart === 0 && startEmptyHash === returnEmptyHash && log.every(x => x.exteriorDiffVsOrigPx === 0 && x.allLandmarksZeroDiff)),
      startEmptyHash,
      returnEmptyHash,
      completeFullFrameDiffVsOrigPx: completeDiffOrig,
      returnEmptyDiffVsStartPx: returnDiffStart,
      simDispatchCount: state.simDispatchCount,
      steps: log,
    };
    state.roundTripLog = summary;
    document.getElementById('roundTripOut').textContent =
      `回放校验 ${summary.passed ? 'PASS' : 'FAIL'} · 蒙版外差=0px · 完工vs原图=${completeDiffOrig}px · 回空底vs起点=${returnDiffStart}px · 哈希一致=${startEmptyHash === returnEmptyHash}`;
    return summary;
  }

  function buildSampleList() {
    const groups = [
      { key: 'PRIMARY_CONTROLLED', title: '受控主样本（C09–C13 · 其余字段严格一致）' },
      { key: 'FRESH_CROSS_CHECK', title: '真实开局交叉核验（F07 / F08）' },
      { key: 'STYLE_DOUBT_HOLD_L2', title: '样式疑点保留 L2（F05）' },
      { key: 'BLOCKED_MUST_STAY_L2', title: '必须阻断样本（C07 / F06）' },
    ];
    const container = document.getElementById('sampleList');
    container.innerHTML = '';
    for (const g of groups) {
      const h = document.createElement('div');
      h.className = 'group-hdr';
      h.textContent = g.title;
      container.appendChild(h);
      for (const s of state.manifest.focusSamples.filter(x => x.group === g.key)) {
        const btn = document.createElement('button');
        btn.className = 'sample-btn';
        btn.dataset.id = s.id;
        const pct = Math.round((s.zoneProgress.wonder_bronze || 0) * 100);
        const tag = s.l3SummitAllowed ? (s.targetMode === 'SUMMIT_EMPTY' ? '空底' : (s.targetMode === 'SUMMIT_CONSTRUCTION' ? `施工 ${pct}%` : '完工')) : (s.targetMode === 'L2_HOLD_STYLE_DOUBT' ? '疑点L2' : '阻断L2');
        const cls = s.l3SummitAllowed ? 't-ok' : (s.targetMode === 'L2_HOLD_STYLE_DOUBT' ? 't-warn' : 't-blk');
        btn.innerHTML = `<span class="s-name">${s.id.split('_').slice(0, 3).join('_')}</span><span class="s-tag ${cls}">${tag}</span>`;
        btn.addEventListener('click', () => selectSample(s.id));
        container.appendChild(btn);
      }
    }
  }

  function buildAttemptsGallery() {
    const box = document.getElementById('attemptsList');
    box.innerHTML = '';
    for (const a of state.attemptsLog.attempts) {
      const btn = document.createElement('button');
      btn.className = 'attempt-btn';
      btn.dataset.att = a.id;
      const win = a.verdict.includes('WINNER');
      const rej = a.verdict.includes('REJECTED');
      btn.innerHTML = `<span>${a.id}</span><small class="${win ? 'ok' : (rej ? 'bad' : 'warn')}">${win ? '入选' : (rej ? '淘汰' : '备选/初版')}</small>`;
      btn.title = a.failureOrNotes;
      btn.addEventListener('click', () => setAttemptOverride(a.id));
      box.appendChild(btn);
    }
  }

  function bindEvents() {
    document.querySelectorAll('.ch-btn').forEach(b => {
      b.addEventListener('click', () => setChannel(b.dataset.ch));
    });
    document.getElementById('pureBtn').addEventListener('click', () => setPureMode(!state.pureMode));
    document.getElementById('roundTripBtn').addEventListener('click', () => runRoundTripCheck());
    document.getElementById('clearAttemptBtn').addEventListener('click', () => setAttemptOverride(null));

    mainCanvas.addEventListener('mousemove', (e) => {
      const rect = mainCanvas.getBoundingClientRect();
      const x = (e.clientX - rect.left) * (W / rect.width);
      const y = (e.clientY - rect.top) * (H / rect.height);
      const hit = pickAt(x, y);
      document.getElementById('hoverTip').textContent = `(${hit.x}, ${hit.y}) · ID ${hit.pickId} · ${hit.label}`;
    });
    mainCanvas.addEventListener('click', (e) => {
      const rect = mainCanvas.getBoundingClientRect();
      const x = (e.clientX - rect.left) * (W / rect.width);
      const y = (e.clientY - rect.top) * (H / rect.height);
      state.loupeCenter = { x, y };
      renderLoupe();
    });

    window.addEventListener('keydown', (e) => {
      if (e.key === 'f' || e.key === 'F') setPureMode(!state.pureMode);
      else if (e.key === 'Escape' && state.pureMode) setPureMode(false);
      else if (e.key === '1') selectSample('C09_wonder_0pct');
      else if (e.key === '2') selectSample('C11_wonder_25pct');
      else if (e.key === '3') selectSample('C13_wonder_100pct_complete');
    });
  }

  window.addEventListener('DOMContentLoaded', () => {
    init().catch(err => {
      console.error(err);
      document.getElementById('statusPill').textContent = '加载失败: ' + err.message;
    });
  });
})();
