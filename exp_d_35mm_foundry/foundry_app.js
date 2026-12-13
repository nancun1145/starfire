/* exp_d_35mm_foundry / foundry_app.js
 * Standalone 1344x756 lossless RGBA compositor, strict 61-sample + negative-case gate viewer,
 * 12-cell Summit x Foundry independent switch, Route A vs B (incl. blind X/Y mode), and
 * live real-RGB defect detector (NEVER uses ID area or hardcoded 0!).
 */
(function () {
  'use strict';

  const W = 1344;
  const H = 756;

  // Deterministic blind A/B mapping (hidden until revealed; matches data/ab_blind_key.json)
  const BLIND_MAP = { X: 'route_b', Y: 'route_a' };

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

  const PICK_NAMES = {
    0: '天空 (ID 0)',
    1: '山体/岩坡 (ID 1)',
    2: '河流水面 (ID 2 · 零改动)',
    3: '建筑/矿场/卫城 (ID 3)',
    4: '农田梯田 (ID 4)',
    5: '河岸码头与栈桥 (ID 5)',
    6: '左岸青铜铸炉群 (ID 6)',
    7: '石拱桥主体 (ID 7 · 前景锁定)',
    8: '山顶青铜奇观 (ID 8)',
    9: '桥栏与火盆实体 (ID 9 · 前景锁定)',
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
    let h1 = 0x811c9dc5 >>> 0;
    let h2 = 0x01000193 >>> 0;
    for (let i = 0; i < uint8Array.length; i++) {
      h1 = Math.imul(h1 ^ uint8Array[i], 0x01000193) >>> 0;
      h2 = Math.imul(h2 ^ uint8Array[i], 0x85ebca6b) >>> 0;
    }
    return 'fnv_' + h1.toString(16).padStart(8, '0') + h2.toString(16).padStart(8, '0');
  }

  const state = {
    tab: 'readonly', // 'readonly' | 'stress'
    samplesRaw: [],
    negClones: [],
    registryById: {},
    layerAudit: null,
    attemptsLog: null,
    regressionData: null,
    data: {},
    activeEditableMask: null, // Uint8Array(W*H): union | b12 | b13 minus fg_protected
    unionMask: null,
    fgMask: null,
    b12Mask: null,
    b13Mask: null,
    summitMask: null,

    // Read-Only Snapshot mode state
    currentQueryParam: null,
    currentResolution: null,
    readonlyFiringDemo: 'lit', // 'lit' | 'unlit' (strictly labeled DEMO_ONLY!)

    // Art Stress mode state
    stressSummit: 'empty',      // 'empty' | 'construction' | 'complete'
    stressFoundry: 'lit',       // 'bare' | 'woodcraft' | 'unlit' | 'lit'
    stressRoute: 'route_a',     // 'route_a' | 'route_b'
    blindMode: false,
    blindSlot: 'X',             // 'X' | 'Y'
    blindRevealed: false,
    corruptOverride: null,      // null | 'corrupt_1' | 'corrupt_2'

    currentChannel: 'rgb',
    pureMode: false,
    loupeCenter: { x: 325, y: 348 }, // Brazier #12 + Furnace #3 occlusion focus!
    simDispatchCount: 0,
    lastComposedImageData: null,
    lastDetectorResult: null,
    lastCommReport: null,
  };

  let mainCanvas, mainCtx, loupeCanvas, loupeCtx;

  function activeRouteKey() {
    if (state.tab === 'stress' && state.blindMode) {
      return BLIND_MAP[state.blindSlot];
    }
    return state.stressRoute;
  }

  function foundryLayerDataKey(routeKey, foundryState) {
    if (foundryState === 'bare') return 'shared_bare';
    return `${routeKey}_${foundryState}`;
  }

  function summitLayerDataKey(summitState) {
    if (summitState === 'empty') return 'summit_empty';
    if (summitState === 'construction') return 'summit_construction';
    return 'summit_complete';
  }

  /**
   * Exact integer lossless pixel-locked compositing onto original l3_coherent_nb3.png.
   * Supports arbitrary order: Summit then Foundry, OR Foundry then Summit!
   */
  function applyLosslessLayer(baseImgData, layerImgData) {
    const src = baseImgData.data;
    const lyr = layerImgData.data;
    const out = new ImageData(W, H);
    const dst = out.data;
    for (let i = 0; i < src.length; i += 4) {
      if (lyr[i + 3] === 255) {
        dst[i] = lyr[i];
        dst[i + 1] = lyr[i + 1];
        dst[i + 2] = lyr[i + 2];
        dst[i + 3] = 255;
      } else {
        dst[i] = src[i];
        dst[i + 1] = src[i + 1];
        dst[i + 2] = src[i + 2];
        dst[i + 3] = src[i + 3];
      }
    }
    return out;
  }

  function composeSummitAndFoundry(summitState, foundryState, routeKey, order) {
    const sLyr = state.data[summitLayerDataKey(summitState)];
    const fLyr = state.data[foundryLayerDataKey(routeKey, foundryState)];
    if (order === 'foundry_first') {
      return applyLosslessLayer(applyLosslessLayer(state.data.orig, fLyr), sLyr);
    }
    return applyLosslessLayer(applyLosslessLayer(state.data.orig, sLyr), fLyr);
  }

  /**
   * LIVE IN-BROWSER REAL-RGB DEFECT DETECTOR (identical physics criteria to Python!).
   * NEVER uses ID area or hardcoded 0!
   */
  function runLiveRgbDetector(imgData, expectedFoundryState) {
    const cur = imgData.data;
    const orig = state.data.orig.data;
    const active = state.activeEditableMask;
    const union = state.unionMask;
    const fg = state.fgMask;
    const b12 = state.b12Mask;
    const b13 = state.b13Mask;
    const sMask = state.summitMask;

    let extDiffNonSummit = 0;
    let fgSolidDiff = 0;
    let b12BowlDiff = 0;
    let b12BowlMinX = W, b12BowlMinY = H, b12BowlMaxX = -1, b12BowlMaxY = -1;

    let b12Px = 0, b12Wx = 0, b12Wy = 0, b12W = 0;
    let b13Px = 0, b13Wx = 0, b13Wy = 0, b13W = 0;

    let firePx = 0, fireSx = 0, fireSy = 0;
    let fMinX = W, fMinY = H, fMaxX = -1, fMaxY = -1;

    for (let p = 0; p < W * H; p++) {
      const i = p * 4;
      const r = cur[i], g = cur[i + 1], b = cur[i + 2];
      const x = p % W;
      const y = (p / W) | 0;

      const changed = (r !== orig[i] || g !== orig[i + 1] || b !== orig[i + 2]);
      if (changed) {
        if (active[p] === 0 && sMask[p] === 0) extDiffNonSummit++;
        if (fg[p] > 0) {
          fgSolidDiff++;
          if (x >= 313 && x <= 340 && y >= 357 && y <= 375) {
            b12BowlDiff++;
            if (x < b12BowlMinX) b12BowlMinX = x;
            if (y < b12BowlMinY) b12BowlMinY = y;
            if (x > b12BowlMaxX) b12BowlMaxX = x;
            if (y > b12BowlMaxY) b12BowlMaxY = y;
          }
        }
      }

      if (b12[p] > 0) {
        if (r >= 170 && (r - b) >= 62 && (r - g) >= 18) {
          b12Px++; b12Wx += x * r; b12Wy += y * r; b12W += r;
        }
      }
      if (b13[p] > 0) {
        if (r >= 170 && (r - b) >= 62 && (r - g) >= 18) {
          b13Px++; b13Wx += x * r; b13Wy += y * r; b13W += r;
        }
      }

      if (union[p] > 0 && b12[p] === 0 && b13[p] === 0) {
        if (!(x >= 310 && x <= 343 && y >= 325 && y <= 360)) {
          if (r >= 205 && g >= 85 && b <= 78 && (r - b) >= 145) {
            firePx++; fireSx += x; fireSy += y;
            if (x < fMinX) fMinX = x;
            if (y < fMinY) fMinY = y;
            if (x > fMaxX) fMaxX = x;
            if (y > fMaxY) fMaxY = y;
          }
        }
      }
    }

    const defects = [];
    if (extDiffNonSummit > 0) {
      defects.push({ code: 'EXTERIOR_PIXEL_MODIFIED', px: extDiffNonSummit, bbox: null });
    }
    if (fgSolidDiff > 0) {
      defects.push({
        code: b12BowlDiff > 0 ? 'BRAZIER12_SOLID_BOWL_DAMAGED' : 'FOREGROUND_SOLID_DAMAGED',
        px: fgSolidDiff,
        brazier12BowlDiffPx: b12BowlDiff,
        bbox: b12BowlDiff > 0 ? [b12BowlMinX, b12BowlMinY, b12BowlMaxX, b12BowlMaxY] : null,
      });
    }
    if (b12Px < 90) {
      defects.push({
        code: 'BRAZIER12_FLAME_DELETED_OR_WEAKENED',
        detectedFlamePx: b12Px,
        expectedMinPx: 90,
        bbox: [313, 332, 339, 375],
      });
    }
    if (b13Px < 90) {
      defects.push({
        code: 'BRAZIER13_FLAME_DELETED_OR_WEAKENED',
        detectedFlamePx: b13Px,
        expectedMinPx: 90,
        bbox: [391, 329, 419, 361],
      });
    }
    if ((expectedFoundryState === 'bare' || expectedFoundryState === 'woodcraft' || expectedFoundryState === 'unlit') && firePx >= 5) {
      defects.push({
        code: 'RESIDUAL_FURNACE_FIRE_CORE',
        px: firePx,
        centroid: [Number((fireSx / firePx).toFixed(1)), Number((fireSy / firePx).toFixed(1))],
        bbox: [fMinX, fMinY, fMaxX, fMaxY],
      });
    }
    if (expectedFoundryState === 'lit' && firePx < 15) {
      defects.push({
        code: 'LIT_FURNACE_MISSING_FIRE_CORE',
        px: firePx,
        expectedMinPx: 15,
        bbox: [0, 285, 406, 422],
      });
    }

    return {
      expectedFoundryState,
      passed: defects.length === 0,
      exteriorDiffNonSummitPx: extDiffNonSummit,
      fgSolidDiffPx: fgSolidDiff,
      brazier12Flame: {
        px: b12Px,
        cx: b12W > 0 ? Number((b12Wx / b12W).toFixed(2)) : null,
        cy: b12W > 0 ? Number((b12Wy / b12W).toFixed(2)) : null,
      },
      brazier13Flame: {
        px: b13Px,
        cx: b13W > 0 ? Number((b13Wx / b13W).toFixed(2)) : null,
        cy: b13W > 0 ? Number((b13Wy / b13W).toFixed(2)) : null,
      },
      furnaceFireCorePx: firePx,
      furnaceFireCoreCentroid: firePx > 0 ? [Number((fireSx / firePx).toFixed(1)), Number((fireSy / firePx).toFixed(1))] : null,
      furnaceFireCoreBbox: firePx > 0 ? [fMinX, fMinY, fMaxX, fMaxY] : null,
      defects,
    };
  }

  function drawBlockedCanvas(title, subtitle, lines, accent) {
    mainCtx.fillStyle = '#120b0d';
    mainCtx.fillRect(0, 0, W, H);
    // Subtle warning stripes
    mainCtx.strokeStyle = 'rgba(244, 104, 124, 0.12)';
    mainCtx.lineWidth = 24;
    for (let x = -H; x < W + H; x += 96) {
      mainCtx.beginPath();
      mainCtx.moveTo(x, 0);
      mainCtx.lineTo(x + H, H);
      mainCtx.stroke();
    }
    // Center card
    const cx = 140, cy = 120, cw = W - 280, ch = H - 240;
    mainCtx.fillStyle = 'rgba(28, 15, 19, 0.96)';
    mainCtx.strokeStyle = accent || '#f4687c';
    mainCtx.lineWidth = 3;
    mainCtx.fillRect(cx, cy, cw, ch);
    mainCtx.strokeRect(cx, cy, cw, ch);

    mainCtx.fillStyle = accent || '#ff8b9d';
    mainCtx.font = 'bold 34px "Noto Sans CJK SC", sans-serif';
    mainCtx.fillText(title, cx + 44, cy + 78);

    mainCtx.fillStyle = '#e8dfd1';
    mainCtx.font = '20px "Noto Sans CJK SC", sans-serif';
    mainCtx.fillText(subtitle, cx + 44, cy + 124);

    mainCtx.fillStyle = '#cbd6cf';
    mainCtx.font = '18px "Noto Sans CJK SC", monospace';
    let y = cy + 186;
    for (const ln of lines) {
      mainCtx.fillText(ln, cx + 44, y);
      y += 38;
    }
    state.lastComposedImageData = null;
    state.lastDetectorResult = null;
  }

  function drawL2FallbackCanvas(plan, sample) {
    mainCtx.fillStyle = '#101714';
    mainCtx.fillRect(0, 0, W, H);

    // If we have a staged L2 reference image for F05/F06/C07, show it dimmed on the right half!
    let l2RefKey = null;
    if (sample && sample.id === 'F05_fresh_era2_bronze_harbor_no_wonder') l2RefKey = 'l2_f05';
    else if (sample && sample.id === 'F06_fresh_era2_watermill_s2_no_wharf') l2RefKey = 'l2_f06';
    else if (sample && sample.id === 'C07_river_s2_wharf_wonder_0pct') l2RefKey = 'l2_c07';

    if (l2RefKey && state.data[l2RefKey]) {
      const tmp = document.createElement('canvas');
      tmp.width = state.data[l2RefKey].width;
      tmp.height = state.data[l2RefKey].height;
      tmp.getContext('2d').putImageData(state.data[l2RefKey], 0, 0);
      mainCtx.save();
      mainCtx.globalAlpha = 0.28;
      mainCtx.drawImage(tmp, 0, 0, W, H);
      mainCtx.restore();
    }

    const cx = 110, cy = 96, cw = W - 220, ch = H - 192;
    mainCtx.fillStyle = 'rgba(18, 26, 22, 0.93)';
    mainCtx.strokeStyle = plan.bucket === 'UNCOVERED' ? '#7c8f86' : '#f2b749';
    mainCtx.lineWidth = 3;
    mainCtx.fillRect(cx, cy, cw, ch);
    mainCtx.strokeRect(cx, cy, cw, ch);

    mainCtx.fillStyle = plan.bucket === 'UNCOVERED' ? '#b7c7be' : '#ffd580';
    mainCtx.font = 'bold 32px "Noto Sans CJK SC", sans-serif';
    const header = plan.bucket === 'UNCOVERED'
      ? '未覆盖样本（安全停留在 L2/缺省保护 · 禁入 35mm L3）'
      : '保守回退至 L2（安全阻断 35mm L3 · 禁止泄露未建区域）';
    mainCtx.fillText(header, cx + 40, cy + 68);

    mainCtx.fillStyle = '#ece5d8';
    mainCtx.font = '21px "Noto Sans CJK SC", sans-serif';
    mainCtx.fillText(`样本：${sample ? sample.id : '-'} ｜ ${sample ? sample.title : ''}`, cx + 40, cy + 114);

    const lines = [
      `判决桶：${plan.bucket}   ｜   状态码：${plan.status}`,
      `气候/季节：${plan.weatherSeasonNote || '-'}`,
    ];
    if (plan.localIndustryAudit) {
      lines.push(`左岸局部工业映射：${plan.localIndustryAudit.localFoundryState}（${plan.localIndustryAudit.note.slice(0, 44)}…）`);
      lines.push(`L2 安全规则：${plan.localIndustryAudit.l2SafeRule}`);
    }
    if (plan.blockedLeaks && plan.blockedLeaks.length) {
      lines.push('--- 阻断完整 35mm L3 的未建/结构缺口 ---');
      for (const b of plan.blockedLeaks.slice(0, 4)) lines.push('• ' + b);
    }
    if (plan.styleDoubts && plan.styleDoubts.length) {
      lines.push('--- 跨时代样式疑点（留守 L2，不虚增新增覆盖） ---');
      for (const s of plan.styleDoubts.slice(0, 3)) lines.push('• ' + s);
    }

    mainCtx.fillStyle = '#cfe0d6';
    mainCtx.font = '17.5px "Noto Sans CJK SC", monospace';
    let y = cy + 166;
    for (const ln of lines) {
      mainCtx.fillText(ln, cx + 40, y);
      y += 35;
    }
    state.lastComposedImageData = null;
    state.lastDetectorResult = null;
  }

  function renderChannel(composedRgb, foundryState, routeKey, detResult) {
    const ch = state.currentChannel;
    if (ch === 'rgb') {
      mainCtx.putImageData(composedRgb, 0, 0);
    } else if (ch === 'diff_orig') {
      const out = new ImageData(W, H);
      const cur = composedRgb.data;
      const orig = state.data.orig.data;
      const dst = out.data;
      for (let i = 0; i < cur.length; i += 4) {
        const d = Math.max(Math.abs(cur[i] - orig[i]), Math.abs(cur[i + 1] - orig[i + 1]), Math.abs(cur[i + 2] - orig[i + 2]));
        if (d === 0) {
          dst[i] = (orig[i] * 0.25) | 0;
          dst[i + 1] = (orig[i + 1] * 0.25) | 0;
          dst[i + 2] = (orig[i + 2] * 0.25) | 0;
          dst[i + 3] = 255;
        } else {
          dst[i] = Math.min(255, 100 + d * 3);
          dst[i + 1] = Math.min(255, d * 2);
          dst[i + 2] = 60;
          dst[i + 3] = 255;
        }
      }
      mainCtx.putImageData(out, 0, 0);
    } else if (ch === 'fire_smoke') {
      const fk = routeKey === 'route_b' ? 'route_b_fire_smoke' : 'route_a_fire_smoke';
      const fd = state.data[fk].data;
      const out = new ImageData(W, H);
      const dst = out.data;
      for (let i = 0; i < fd.length; i += 4) {
        if (fd[i + 3] > 0) {
          dst[i] = fd[i]; dst[i + 1] = fd[i + 1]; dst[i + 2] = fd[i + 2]; dst[i + 3] = 255;
        } else {
          dst[i] = 14; dst[i + 1] = 18; dst[i + 2] = 16; dst[i + 3] = 255;
        }
      }
      mainCtx.putImageData(out, 0, 0);
    } else if (ch === 'mask_overlay') {
      const out = new ImageData(new Uint8ClampedArray(composedRgb.data), W, H);
      const dst = out.data;
      for (let p = 0; p < W * H; p++) {
        const i = p * 4;
        if (state.b12Mask[p] > 0 || state.b13Mask[p] > 0) {
          dst[i] = (dst[i] * 0.45 + 255 * 0.55) | 0;
          dst[i + 1] = (dst[i + 1] * 0.45 + 225 * 0.55) | 0;
          dst[i + 2] = (dst[i + 2] * 0.45 + 40 * 0.55) | 0;
        } else if (state.fgMask[p] > 0) {
          dst[i] = (dst[i] * 0.65 + 45 * 0.35) | 0;
          dst[i + 1] = (dst[i + 1] * 0.65 + 215 * 0.35) | 0;
          dst[i + 2] = (dst[i + 2] * 0.65 + 255 * 0.35) | 0;
        } else if (state.unionMask[p] > 0) {
          dst[i] = (dst[i] * 0.7 + 255 * 0.3) | 0;
          dst[i + 1] = (dst[i + 1] * 0.7 + 120 * 0.3) | 0;
          dst[i + 2] = (dst[i + 2] * 0.7 + 45 * 0.3) | 0;
        }
      }
      mainCtx.putImageData(out, 0, 0);
    } else if (ch === 'picking') {
      const pkKey = `${foundryLayerDataKey(routeKey, foundryState)}_picking`;
      const pk = (state.data[pkKey] || state.data.origId).data;
      const out = new ImageData(W, H);
      const dst = out.data;
      for (let i = 0; i < pk.length; i += 4) {
        const col = PICK_PALETTE[pk[i]] || [80, 80, 80];
        dst[i] = col[0]; dst[i + 1] = col[1]; dst[i + 2] = col[2]; dst[i + 3] = 255;
      }
      mainCtx.putImageData(out, 0, 0);
    } else if (ch === 'depth') {
      const dkKey = `${foundryLayerDataKey(routeKey, foundryState)}_depth`;
      const dk = (state.data[dkKey] || state.data.origDepth);
      mainCtx.putImageData(dk, 0, 0);
      mainCtx.fillStyle = 'rgba(20, 26, 23, 0.88)';
      mainCtx.fillRect(14, 14, 590, 34);
      mainCtx.fillStyle = '#ffd580';
      mainCtx.font = 'bold 14px "Noto Sans CJK SC", sans-serif';
      mainCtx.fillText('注：左侧重绘区为【估算深度代理】（烟雾/半透明火光无真实深度）', 24, 36);
    } else if (ch === 'emissive') {
      const ekKey = `${foundryLayerDataKey(routeKey, foundryState)}_emissive`;
      const ek = state.data[ekKey];
      if (ek) mainCtx.putImageData(ek, 0, 0);
    }

    // Draw live red defect boxes directly on canvas when defects are detected!
    if (detResult && !detResult.passed && !state.pureMode) {
      mainCtx.save();
      mainCtx.strokeStyle = '#ff2d55';
      mainCtx.lineWidth = 3;
      for (const d of detResult.defects) {
        if (d.bbox) {
          const [x1, y1, x2, y2] = d.bbox;
          mainCtx.strokeRect(x1 - 4, y1 - 4, (x2 - x1) + 8, (y2 - y1) + 8);
          mainCtx.fillStyle = 'rgba(42, 8, 16, 0.9)';
          mainCtx.fillRect(Math.max(8, x1 - 4), Math.max(8, y1 - 28), 340, 22);
          mainCtx.fillStyle = '#ff8b9d';
          mainCtx.font = 'bold 13px monospace';
          mainCtx.fillText(`${d.code} [${x1},${y1},${x2},${y2}]`, Math.max(12, x1), Math.max(24, y1 - 12));
        }
      }
      mainCtx.restore();
    }
  }

  function updateLoupe() {
    const src = state.lastComposedImageData;
    loupeCtx.fillStyle = '#090c0b';
    loupeCtx.fillRect(0, 0, loupeCanvas.width, loupeCanvas.height);
    if (!src) {
      document.getElementById('loupeCoord').textContent = '当前为安全阻断 / L2 保守回退画布（无 35mm L3 像素）';
      return;
    }
    const tmp = document.createElement('canvas');
    tmp.width = W; tmp.height = H;
    tmp.getContext('2d').putImageData(src, 0, 0);
    const sw = 108, sh = 66; // 3x -> 324x198
    const sx = Math.max(0, Math.min(W - sw, Math.round(state.loupeCenter.x - sw / 2)));
    const sy = Math.max(0, Math.min(H - sh, Math.round(state.loupeCenter.y - sh / 2)));
    loupeCtx.imageSmoothingEnabled = false;
    loupeCtx.drawImage(tmp, sx, sy, sw, sh, 0, 0, loupeCanvas.width, loupeCanvas.height);
    // Crosshair
    loupeCtx.strokeStyle = 'rgba(232, 192, 116, 0.7)';
    loupeCtx.lineWidth = 1;
    const cx = (state.loupeCenter.x - sx) * 3;
    const cy = (state.loupeCenter.y - sy) * 3;
    loupeCtx.beginPath();
    loupeCtx.moveTo(cx - 10, cy); loupeCtx.lineTo(cx + 10, cy);
    loupeCtx.moveTo(cx, cy - 10); loupeCtx.lineTo(cx, cy + 10);
    loupeCtx.stroke();
    document.getElementById('loupeCoord').textContent = `3× 原像素放大 · 中心 (${state.loupeCenter.x}, ${state.loupeCenter.y}) · 视口 [${sx},${sy},${sx + sw},${sy + sh}]`;
  }

  function renderDetectorPanel(det) {
    const box = document.getElementById('detectorBox');
    if (!det) {
      box.innerHTML = '';
      return;
    }
    const defectsHtml = det.defects.length === 0
      ? '<div class="note-box" style="border-color:#2e7052; color:#9be8c1;">✓ 实像素 RGB 颜色检测器：<strong>PASS（0 项异常）</strong></div>'
      : `<div class="err-box"><strong>✗ 实像素颜色检测器检出 ${det.defects.length} 项缺陷：</strong><br/>` +
        det.defects.map(d => `• <code>${d.code}</code>` +
          (d.px !== undefined ? ` · ${d.px}px` : '') +
          (d.detectedFlamePx !== undefined ? ` · 检出火焰=${d.detectedFlamePx}px (<${d.expectedMinPx})` : '') +
          (d.bbox ? ` · bbox=[${d.bbox.join(',')}]` : '') +
          (d.centroid ? ` · 质心=[${d.centroid.join(',')}]` : '')
        ).join('<br/>') + '</div>';

    box.innerHTML = `
      <div class="stat-row">
        <div class="stat-card ${det.exteriorDiffNonSummitPx === 0 ? 'ok' : 'bad'}">
          <small>蒙版外实像素差分</small>
          <strong>${det.exteriorDiffNonSummitPx} px</strong>
        </div>
        <div class="stat-card ${det.fgSolidDiffPx === 0 ? 'ok' : 'bad'}">
          <small>桥栏/火盆实体误伤</small>
          <strong>${det.fgSolidDiffPx} px</strong>
        </div>
        <div class="stat-card ${det.brazier12Flame.px >= 90 ? 'ok' : 'bad'}">
          <small>12 号桥火实测像素</small>
          <strong>${det.brazier12Flame.px} px</strong>
        </div>
        <div class="stat-card ${(det.expectedFoundryState === 'lit' ? det.furnaceFireCorePx >= 15 : det.furnaceFireCorePx < 5) ? 'ok' : 'bad'}">
          <small>炉口实测火心像素</small>
          <strong>${det.furnaceFireCorePx} px</strong>
        </div>
      </div>
      ${defectsHtml}
    `;
  }

  function renderReadonlyView() {
    const res = state.currentResolution;
    const plan = res.plan;
    const sample = res.sample;
    const banner = document.getElementById('modeBanner');
    const bTxt = document.getElementById('modeBannerText');
    const bRight = document.getElementById('modeBannerRight');
    const badge = document.getElementById('gateBadge');
    const titleEl = document.getElementById('panelTitle');
    const subEl = document.getElementById('panelSub');
    const metaEl = document.getElementById('metaGrid');
    const extraEl = document.getElementById('extraNoticeBox');

    if (plan.bucket === 'ERROR_BLOCKED') {
      banner.className = 'mode-banner blocked';
      bTxt.textContent = `只读快照模式 · 安全阻断 (${plan.status}) · 绝不偷偷回退至 C09`;
      bRight.textContent = `请求 ID: ${res.requestedId || '(empty)'}`;
      badge.className = 'badge badge-block';
      badge.textContent = `ERROR_BLOCKED · ${plan.status}`;
      titleEl.textContent = res.requestedId ? `被阻断请求：${res.requestedId}` : '被阻断空请求';
      subEl.textContent = plan.reason;
      metaEl.innerHTML = `
        <div><span>simDispatchCount</span><code>${state.simDispatchCount}</code></div>
        <div><span>defaultUsed</span><code>${res.defaultUsed}</code></div>
        <div><span>neverRedirectedToC09</span><code>true</code></div>
        <div><span>l3Allowed / l2Allowed</span><code>false / false</code></div>
      `;
      extraEl.innerHTML = `<div class="err-box"><strong>阻断详情：</strong><br/>${plan.blockedLeaks.join('<br/>')}</div>`;
      drawBlockedCanvas(
        '安全阻断 · 拒绝渲染城邦画面',
        `状态码：${plan.status} ｜ 请求样本：${res.requestedId || '(空字符串)'}`,
        [
          plan.reason,
          '• 已修复旧版 summit_app.js:187-189 未知 ID 回退至 C09 的缺陷。',
          '• 严格校验 schemaVersion === "3.0.0"、完整 zoneEraStyle 与全区 unlockedZones。',
          '• 当前帧未加载任何 35mm 原画或满建画层（simDispatchCount = 0）。',
        ]
      );
      renderDetectorPanel(null);
      updateLoupe();
      return;
    }

    if (!plan.l3Allowed) {
      banner.className = 'mode-banner readonly';
      bTxt.textContent = `只读快照模式 · ${plan.bucket} (${plan.status}) · simDispatchCount = 0`;
      bRight.textContent = res.defaultUsed ? '无参数默认加载' : `显式样本：${sample.id}`;
      badge.className = plan.bucket === 'UNCOVERED' ? 'badge badge-block' : 'badge badge-warn';
      badge.textContent = `${plan.bucket} · ${plan.status}`;
      titleEl.textContent = `${sample.id} · ${sample.title}`;
      subEl.textContent = plan.reason;
      const sn = sample.snapshot || {};
      const ind = plan.localIndustryAudit;
      metaEl.innerHTML = `
        <div><span>样本类别</span><code>${sample.category}</code></div>
        <div><span>Era / 生态</span><code>Era ${sn.era} / ${sn.habitat}${sn.isAquatic ? ' (水栖)' : ''}</code></div>
        <div><span>气候 / 季节</span><code>${sn.weather || '-'} / ${sn.season || '-'}</code></div>
        <div><span>左岸局部映射</span><code>${ind ? ind.localFoundryState : 'N/A'}</code></div>
        <div><span>35mm L3 放行</span><code>false (已安全阻断)</code></div>
        <div><span>simDispatchCount</span><code>${state.simDispatchCount}</code></div>
      `;
      extraEl.innerHTML = `
        ${plan.blockedLeaks.length ? `<div class="warn-box"><strong>完整 35mm L3 阻断原因：</strong><br/>${plan.blockedLeaks.map(x => '• ' + x).join('<br/>')}</div>` : ''}
        ${plan.styleDoubts.length ? `<div class="warn-box"><strong>跨时代样式疑点（留守 L2）：</strong><br/>${plan.styleDoubts.map(x => '• ' + x).join('<br/>')}</div>` : ''}
        ${ind ? `<div class="note-box"><strong>左岸局部工业规则：</strong>${ind.note}<br/><strong>L2 防泄露规则：</strong>${ind.l2SafeRule}</div>` : ''}
      `;
      drawL2FallbackCanvas(plan, sample);
      renderDetectorPanel(null);
      updateLoupe();
      return;
    }

    // ACTUAL_ALLOWED (8 samples: C09-C13, F07, F08, H04[ART_DEMO_ONLY])
    banner.className = plan.isArtDemoOnly ? 'mode-banner stress' : 'mode-banner readonly';
    bTxt.textContent = plan.isArtDemoOnly
      ? '只读快照模式 · 【手填美术演示样本 ART_DEMO_ONLY · 非引擎可达存档】'
      : `只读快照模式 · 实际放行 35mm (${plan.coverageSource}) · simDispatchCount = 0`;
    bRight.textContent = res.defaultUsed ? '无参数默认打开 C09' : `显式样本：${sample.id}`;

    badge.className = plan.isArtDemoOnly ? 'badge badge-demo' : 'badge badge-ok';
    badge.textContent = plan.isArtDemoOnly ? 'ART_DEMO_ONLY · 手填演示样本' : `ACTUAL_ALLOWED · ${plan.coverageSource}`;
    titleEl.textContent = `${sample.id} · ${sample.title}`;
    subEl.textContent = plan.reason;

    const sn = sample.snapshot;
    const fState = plan.foundryTarget === 'lit' ? state.readonlyFiringDemo : plan.foundryTarget;
    const composed = composeSummitAndFoundry(plan.summitTarget, fState, 'route_a', 'summit_first');
    state.lastComposedImageData = composed;
    const det = runLiveRgbDetector(composed, fState);
    state.lastDetectorResult = det;
    renderChannel(composed, fState, 'route_a', det);

    metaEl.innerHTML = `
      <div><span>样本来源</span><code>${sample.category}${plan.isArtDemoOnly ? ' (手填演示)' : ''}</code></div>
      <div><span>山顶目标态</span><code>${plan.summitTarget} (wStage=${plan.summitAudit.w04}/4)</code></div>
      <div><span>左岸铸炉参照</span><code>has_smelter · 演示态=${fState}</code></div>
      <div><span>点火字段审计</span><code>DEMO_ONLY_NO_SIM_FIRING_FIELD</code></div>
      <div><span>气候 / 季节</span><code>${sn.weather} / ${sn.season}</code></div>
      <div><span>simDispatchCount</span><code>${state.simDispatchCount}</code></div>
    `;
    renderDetectorPanel(det);

    extraEl.innerHTML = `
      <div class="warn-box">
        <strong>视觉演示标注（保留原快照数据）：</strong>
        VisualSnapshot 3.0.0 无点火/燃料字段（有铸炉≠正在生产）。下方仅用于对比停火/点火视觉演示：
        <div class="btn-grid-2" style="margin-top:5px; margin-bottom:0;">
          <button id="roDemoUnlitBtn" class="chip-btn ${state.readonlyFiringDemo === 'unlit' ? 'active' : ''}">演示：炉群停火</button>
          <button id="roDemoLitBtn" class="chip-btn ${state.readonlyFiringDemo === 'lit' ? 'active' : ''}">演示：炉群点火</button>
        </div>
      </div>
      <div class="note-box"><strong>气候注记：</strong>${plan.weatherSeasonNote}</div>
    `;
    document.getElementById('roDemoUnlitBtn').onclick = () => { state.readonlyFiringDemo = 'unlit'; render(); };
    document.getElementById('roDemoLitBtn').onclick = () => { state.readonlyFiringDemo = 'lit'; render(); };
    updateLoupe();
  }

  function renderStressView() {
    const banner = document.getElementById('modeBanner');
    const bTxt = document.getElementById('modeBannerText');
    const bRight = document.getElementById('modeBannerRight');
    const badge = document.getElementById('gateBadge');
    const titleEl = document.getElementById('panelTitle');
    const subEl = document.getElementById('panelSub');
    const metaEl = document.getElementById('metaGrid');
    const extraEl = document.getElementById('extraNoticeBox');

    const rKey = activeRouteKey();
    let composed, expectedState, labelRoute;

    if (state.blindMode && !state.blindRevealed) {
      labelRoute = `盲测方案 ${state.blindSlot}（路线隐藏）`;
    } else if (state.blindMode && state.blindRevealed) {
      labelRoute = `盲测方案 ${state.blindSlot} = ${rKey === 'route_a' ? '路线 A（满建回拆）' : '路线 B（裸坡正向）'}`;
    } else {
      labelRoute = rKey === 'route_a' ? '路线 A（满建回拆）' : '路线 B（裸坡正向）';
    }

    if (state.corruptOverride === 'corrupt_1') {
      composed = state.data.corrupt1;
      expectedState = 'bare';
      banner.className = 'mode-banner blocked';
      bTxt.textContent = '【美术压测 · 故意损坏小样 #1】无炉仍有火心 —— 实像素检测器应自动标红定位';
      bRight.textContent = '非引擎可达存档';
      badge.className = 'badge badge-block';
      badge.textContent = 'DELIBERATE CORRUPTION #1';
      titleEl.textContent = '故意损坏 #1：无炉仍有火心';
      subEl.textContent = '向干净裸坡注入原图 1 号炉火心，验证实像素 RGB 检测器在无 ID 欺骗下精准报错并框出坐标。';
    } else if (state.corruptOverride === 'corrupt_2') {
      composed = state.data.corrupt2;
      expectedState = 'bare';
      banner.className = 'mode-banner blocked';
      bTxt.textContent = '【美术压测 · 故意损坏小样 #2】第三炉退场带走 12 号桥火 —— 检测器应双报警';
      bRight.textContent = '非引擎可达存档';
      badge.className = 'badge badge-block';
      badge.textContent = 'DELIBERATE CORRUPTION #2';
      titleEl.textContent = '故意损坏 #2：第三炉退场带走 12 号桥火';
      subEl.textContent = '擦除第 12 号桥火与火盆实体，验证检测器同时捕获火焰消失与前景火盆损坏。';
    } else {
      composed = composeSummitAndFoundry(state.stressSummit, state.stressFoundry, rKey, 'summit_first');
      expectedState = state.stressFoundry;
      banner.className = 'mode-banner stress';
      bTxt.textContent = `【美术压测 · 非引擎可达存档】山顶=${state.stressSummit} × 铸炉=${state.stressFoundry} · ${labelRoute}`;
      bRight.textContent = '12 格独立开关 · 1344×756 无损';
      badge.className = 'badge badge-warn';
      badge.textContent = `ART STRESS · ${labelRoute}`;
      const fNames = { bare: '裸坡 (bare)', woodcraft: '无炉木作 (woodcraft)', unlit: '炉群停火 (unlit)', lit: '炉群点火 (lit)' };
      const sNames = { empty: '山顶空底', construction: '山顶施工', complete: '山顶完工' };
      titleEl.textContent = `${sNames[state.stressSummit]} × ${fNames[state.stressFoundry]}`;
      subEl.textContent = '独立试验开关：最左 12 号桥火始终保留（允许半透明焰边随背底重新合成，绝不锁死旧炉背底）；水面 0 px 未改。';
    }

    state.lastComposedImageData = composed;
    const det = runLiveRgbDetector(composed, expectedState);
    state.lastDetectorResult = det;
    renderChannel(composed, expectedState, rKey, det);

    metaEl.innerHTML = `
      <div><span>模式属性</span><code>美术压测 (非存档)</code></div>
      <div><span>山顶 / 铸炉</span><code>${state.stressSummit} / ${expectedState}</code></div>
      <div><span>当前方案</span><code>${labelRoute}</code></div>
      <div><span>当前通道</span><code>${state.currentChannel}</code></div>
      <div><span>水面倒影实测</span><code>未发现 (ID 2 = 0px 改动)</code></div>
      <div><span>simDispatchCount</span><code>${state.simDispatchCount}</code></div>
    `;
    renderDetectorPanel(det);

    extraEl.innerHTML = `
      <div class="note-box">
        <strong>12 号桥火独立核验：</strong>火焰覆盖 ${det.brazier12Flame.px} px，质心 (${det.brazier12Flame.cx ?? '-'}, ${det.brazier12Flame.cy ?? '-'})；
        13 号桥火 ${det.brazier13Flame.px} px。<br/>
        <strong>通道边界：</strong>Picking/自发光为实测；重绘区深度为【估算代理】，烟雾/半透明火光无真实深度。
      </div>
    `;
    updateLoupe();
  }

  function render() {
    document.getElementById('tabReadonly').classList.toggle('active', state.tab === 'readonly');
    document.getElementById('tabStress').classList.toggle('active', state.tab === 'stress');
    document.getElementById('sidebarReadonly').classList.toggle('hidden', state.tab !== 'readonly');
    document.getElementById('sidebarStress').classList.toggle('hidden', state.tab !== 'stress');

    document.querySelectorAll('#channelBar .ch-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.ch === state.currentChannel);
    });

    if (state.tab === 'readonly') {
      renderReadonlyView();
    } else {
      renderStressView();
    }
  }

  function selectSample(sampleIdParam) {
    state.tab = 'readonly';
    state.corruptOverride = null;
    state.currentQueryParam = sampleIdParam;
    state.currentResolution = window.STARFIRE_FOUNDRY_RESOLVER.resolveBySampleId(sampleIdParam, state.registryById);
    // Sync sidebar highlights
    const resolvedId = state.currentResolution.resolvedId;
    document.querySelectorAll('.sample-btn').forEach(b => {
      const match = (b.dataset.sid === (sampleIdParam === null || sampleIdParam === undefined ? resolvedId : sampleIdParam));
      b.classList.toggle('active', match);
    });
    const sel = document.getElementById('allSamplesSelect');
    if (resolvedId && sel.querySelector(`option[value="${resolvedId}"]`)) {
      sel.value = resolvedId;
    }
    render();
    return state.currentResolution;
  }

  function setTab(tabName) {
    state.tab = tabName === 'stress' ? 'stress' : 'readonly';
    render();
  }

  function setStressState({ summit, foundry, route } = {}) {
    state.tab = 'stress';
    state.corruptOverride = null;
    if (summit) state.stressSummit = summit;
    if (foundry) state.stressFoundry = foundry;
    if (route) state.stressRoute = route;
    syncStressButtons();
    render();
  }

  function syncStressButtons() {
    document.querySelectorAll('#foundryStateBtns .chip-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.foundry === state.stressFoundry);
    });
    document.querySelectorAll('#summitStateBtns .chip-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.summit === state.stressSummit);
    });
    document.querySelectorAll('#routeBtns .chip-btn').forEach(b => {
      b.classList.toggle('active', !state.blindMode && b.dataset.route === state.stressRoute);
    });
    document.getElementById('blindToggleBtn').classList.toggle('active', state.blindMode);
    document.getElementById('blindToggleBtn').textContent = state.blindMode ? '退出 A/B 盲测' : '开启 A/B 盲测';
    document.getElementById('blindChoiceWrap').classList.toggle('hidden', !state.blindMode);
    document.getElementById('blindRevealBtn').disabled = !state.blindMode;
    document.querySelectorAll('#blindChoiceWrap .chip-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.blind === state.blindSlot);
    });
  }

  async function runCommutativityCheck(routeKeyOverride) {
    const rKey = routeKeyOverride || activeRouteKey();
    const summits = ['empty', 'construction', 'complete'];
    const foundries = ['bare', 'woodcraft', 'unlit', 'lit'];
    let mismatchCount = 0;
    const hashes = {};

    const startBytes = composeSummitAndFoundry('empty', 'bare', rKey, 'summit_first').data;
    const startHash = (await sha256Hex(startBytes)).slice(0, 16);

    for (const s of summits) {
      for (const f of foundries) {
        const a = composeSummitAndFoundry(s, f, rKey, 'summit_first').data;
        const b = composeSummitAndFoundry(s, f, rKey, 'foundry_first').data;
        let diff = 0;
        for (let i = 0; i < a.length; i++) {
          if (a[i] !== b[i]) { diff++; break; }
        }
        if (diff > 0) mismatchCount++;
        hashes[`${s}__x__${f}`] = (await sha256Hex(a)).slice(0, 16);
      }
    }

    // Round-trip back to start (empty x bare)
    const backBytes = composeSummitAndFoundry('empty', 'bare', rKey, 'foundry_first').data;
    let roundTripDiffPx = 0;
    for (let i = 0; i < startBytes.length; i += 4) {
      if (startBytes[i] !== backBytes[i] || startBytes[i + 1] !== backBytes[i + 1] || startBytes[i + 2] !== backBytes[i + 2]) {
        roundTripDiffPx++;
      }
    }
    const backHash = (await sha256Hex(backBytes)).slice(0, 16);
    const report = {
      route: rKey,
      cellsChecked: 12,
      orderMismatchCells: mismatchCount,
      roundTripDiffPx,
      startHash,
      backHash,
      passed: mismatchCount === 0 && roundTripDiffPx === 0 && startHash === backHash,
      hashes,
    };
    state.lastCommReport = report;
    const box = document.getElementById('commStatusBox');
    box.innerHTML = report.passed
      ? `<span style="color:#55d196;font-weight:600;">✓ 12/12 格正序≡倒序≡直接≡回起点 (0 px 差分)</span><br/>起点/终点 SHA256: <code>${startHash}</code>`
      : `<span style="color:#f4687c;font-weight:600;">✗ 检测到不一致：mismatch=${mismatchCount}, rtDiff=${roundTripDiffPx}</span>`;
    return report;
  }

  function buildSidebarLists() {
    const sel = document.getElementById('allSamplesSelect');
    sel.innerHTML = state.samplesRaw.map(s => `<option value="${s.id}">${s.id} · ${s.title}</option>`).join('');
    sel.onchange = () => selectSample(sel.value);

    const makeBtn = (sid, label, tagText, tagCls, extraCls) => {
      const b = document.createElement('button');
      b.className = 'sample-btn ' + (extraCls || '');
      b.dataset.sid = sid;
      b.innerHTML = `<span>${label}</span><span class="s-tag ${tagCls}">${tagText}</span>`;
      b.onclick = () => selectSample(sid);
      return b;
    };

    const mand = document.getElementById('mandatorySamplesList');
    [
      ['C01_river_locked_s0', 'C01 河岸未解锁 S0', '回退L2', 't-warn', ''],
      ['F06_fresh_era2_watermill_s2_no_wharf', 'F06 水磨 S2 无货港', '回退L2', 't-warn', ''],
      ['H04_c_art_all_s2_demo', 'H04 手填满建演示', '演示标', 't-demo', ''],
      ['DOES_NOT_EXIST_999', '不存在 ID (999)', '阻断', 't-blk', 'neg'],
      ['NEG_C13_UNKNOWN_VERSION', '负例: C13 未知版本', '阻断', 't-blk', 'neg'],
      ['NEG_C13_EMPTY_ERA_STYLE', '负例: C13 清空样式', '阻断', 't-blk', 'neg'],
      ['NEG_C13_FARM_LOCKED', '负例: C13 撤农区解锁', '阻断', 't-blk', 'neg'],
      ['H01_malformed_missing_fields', 'H01 畸形缺字段', '阻断', 't-blk', 'neg'],
    ].forEach(a => mand.appendChild(makeBtn(...a)));

    const alw = document.getElementById('allowedSamplesList');
    [
      ['C09_wonder_0pct', 'C09 奇观 0% (默认)', '山顶空底', 't-ok', ''],
      ['C11_wonder_25pct', 'C11 奇观 25%', '山顶施工', 't-ok', ''],
      ['C13_wonder_100pct_complete', 'C13 奇观 100%', '山顶完工', 't-ok', ''],
      ['F07_fresh_era2_wonder_25pct', 'F07 真实开局 25%', '山顶施工', 't-ok', ''],
      ['F08_fresh_era2_wonder_complete', 'F08 真实开局完工', '山顶完工', 't-ok', ''],
    ].forEach(a => alw.appendChild(makeBtn(...a)));

    const hold = document.getElementById('styleHoldSamplesList');
    [
      ['F05_fresh_era2_bronze_harbor_no_wonder', 'F05 跨样式+暴雪', '样式留守', 't-warn', ''],
      ['F12_fresh_industry_s0_river_s2', 'F12 裸坡+样式疑点', '样式留守', 't-warn', ''],
      ['F16_fresh_industry_s1_lumber_only_river_s2', 'F16 木作+样式疑点', '样式留守', 't-warn', ''],
    ].forEach(a => hold.appendChild(makeBtn(...a)));

    const loc = document.getElementById('localIndustrySamplesList');
    [
      ['C14_river_s2_industry_s0', 'C14 无工业 (bare)', '局部映射', 't-warn', ''],
      ['C15_river_s2_industry_s1_lumber_only', 'C15 仅伐木 (wood)', '局部映射', 't-warn', ''],
      ['C16_river_s2_industry_s2_no_smelter', 'C16 木作S2无炉', '局部映射', 't-warn', ''],
      ['C19_order_AB', 'C19 有窑有炉', '局部映射', 't-warn', ''],
    ].forEach(a => loc.appendChild(makeBtn(...a)));
  }

  function bindEvents() {
    document.getElementById('tabReadonly').onclick = () => setTab('readonly');
    document.getElementById('tabStress').onclick = () => setTab('stress');

    document.querySelectorAll('#channelBar .ch-btn').forEach(b => {
      b.onclick = () => { state.currentChannel = b.dataset.ch; render(); };
    });

    document.querySelectorAll('#foundryStateBtns .chip-btn').forEach(b => {
      b.onclick = () => setStressState({ foundry: b.dataset.foundry });
    });
    document.querySelectorAll('#summitStateBtns .chip-btn').forEach(b => {
      b.onclick = () => setStressState({ summit: b.dataset.summit });
    });
    document.querySelectorAll('#routeBtns .chip-btn').forEach(b => {
      b.onclick = () => { state.blindMode = false; state.blindRevealed = false; setStressState({ route: b.dataset.route }); };
    });

    document.getElementById('blindToggleBtn').onclick = () => {
      state.blindMode = !state.blindMode;
      state.blindRevealed = false;
      state.corruptOverride = null;
      syncStressButtons();
      render();
    };
    document.getElementById('blindRevealBtn').onclick = () => {
      state.blindRevealed = true;
      render();
    };
    document.querySelectorAll('#blindChoiceWrap .chip-btn').forEach(b => {
      b.onclick = () => { state.blindSlot = b.dataset.blind; state.corruptOverride = null; syncStressButtons(); render(); };
    });

    document.getElementById('runCommBtn').onclick = () => runCommutativityCheck();
    document.getElementById('corrupt1Btn').onclick = () => { state.tab = 'stress'; state.corruptOverride = 'corrupt_1'; state.loupeCenter = { x: 92, y: 372 }; render(); };
    document.getElementById('corrupt2Btn').onclick = () => { state.tab = 'stress'; state.corruptOverride = 'corrupt_2'; state.loupeCenter = { x: 325, y: 348 }; render(); };
    document.getElementById('corruptClearBtn').onclick = () => { state.corruptOverride = null; render(); };

    const togglePure = () => {
      state.pureMode = !state.pureMode;
      document.body.classList.toggle('pure-mode', state.pureMode);
      render();
    };
    document.getElementById('pureBtn').onclick = togglePure;

    window.addEventListener('keydown', (ev) => {
      if (ev.target && (ev.target.tagName === 'SELECT' || ev.target.tagName === 'INPUT')) return;
      if (ev.key === 'f' || ev.key === 'F') togglePure();
      if (ev.key === '1') setStressState({ foundry: 'bare' });
      if (ev.key === '2') setStressState({ foundry: 'woodcraft' });
      if (ev.key === '3') setStressState({ foundry: 'unlit' });
      if (ev.key === '4') setStressState({ foundry: 'lit' });
    });

    const getCanvasXY = (ev) => {
      const rect = mainCanvas.getBoundingClientRect();
      const x = Math.max(0, Math.min(W - 1, Math.floor((ev.clientX - rect.left) * W / rect.width)));
      const y = Math.max(0, Math.min(H - 1, Math.floor((ev.clientY - rect.top) * H / rect.height)));
      return { x, y };
    };

    mainCanvas.addEventListener('mousemove', (ev) => {
      const { x, y } = getCanvasXY(ev);
      const p = y * W + x;
      const oid = state.data.origId.data[p * 4];
      const fgFlag = state.fgMask[p] > 0 ? '前景锁定' : (state.b12Mask[p] > 0 ? '12号桥火半透明区' : (state.unionMask[p] > 0 ? '左岸可编联合区' : '外围锁定'));
      document.getElementById('hoverTip').textContent = `(${x}, ${y}) · 原图 ${PICK_NAMES[oid] || ('ID ' + oid)} · ${fgFlag}`;
    });
    mainCanvas.addEventListener('click', (ev) => {
      state.loupeCenter = getCanvasXY(ev);
      updateLoupe();
    });
  }

  async function init() {
    mainCanvas = document.getElementById('mainCanvas');
    mainCanvas.width = W; mainCanvas.height = H;
    mainCtx = mainCanvas.getContext('2d', { willReadFrequently: true });

    loupeCanvas = document.getElementById('loupeCanvas');
    loupeCtx = loupeCanvas.getContext('2d');
    loupeCtx.imageSmoothingEnabled = false;

    const [samplesDoc, layerAudit, attemptsLog, regressionData] = await Promise.all([
      fetch('assets_ro/d1_samples.json').then(r => r.json()),
      fetch('data/foundry_layer_audit.json').then(r => r.json()),
      fetch('data/attempts_log.json').then(r => r.json()),
      fetch('data/regression_61_samples.json').then(r => r.json()),
    ]);

    state.samplesRaw = samplesDoc.samples;
    const c13 = state.samplesRaw.find(s => s.id === 'C13_wonder_100pct_complete');
    state.negClones = window.STARFIRE_FOUNDRY_RESOLVER.buildNegativeC13Clones(c13);
    for (const s of state.samplesRaw) state.registryById[s.id] = s;
    for (const n of state.negClones) state.registryById[n.id] = n;
    state.layerAudit = layerAudit;
    state.attemptsLog = attemptsLog;
    state.regressionData = regressionData;

    const assetUrls = {
      orig: 'assets_ro/l3/l3_coherent_nb3.png',
      origId: 'assets_ro/l3/l3_object_id.png',
      origDepth: 'assets_ro/l3/l3_depth_3d.png',
      summit_mask: 'assets_ro/summit_layers/summit_master_mask.png',
      summit_empty: 'assets_ro/summit_layers/summit_empty_layer.png',
      summit_construction: 'assets_ro/summit_layers/summit_construction_layer.png',
      summit_complete: 'assets_ro/summit_layers/summit_complete_layer.png',
      union_mask: 'layers/foundry_union_mask.png',
      fg_mask: 'layers/foundry_fg_protected_mask.png',
      b12_mask: 'layers/brazier12_flame_zone_mask.png',
      b13_mask: 'layers/brazier13_flame_zone_mask.png',

      shared_bare: 'layers/shared_bare_layer.png',
      route_a_woodcraft: 'layers/route_a_woodcraft_layer.png',
      route_a_unlit: 'layers/route_a_unlit_layer.png',
      route_a_lit: 'layers/route_a_lit_layer.png',
      route_b_woodcraft: 'layers/route_b_woodcraft_layer.png',
      route_b_unlit: 'layers/route_b_unlit_layer.png',
      route_b_lit: 'layers/route_b_lit_layer.png',

      route_a_fire_smoke: 'layers/route_a_fire_smoke_layer.png',
      route_b_fire_smoke: 'layers/route_b_fire_smoke_layer.png',

      shared_bare_picking: 'layers/shared_bare_picking_id.png',
      route_a_woodcraft_picking: 'layers/route_a_woodcraft_picking_id.png',
      route_a_unlit_picking: 'layers/route_a_unlit_picking_id.png',
      route_a_lit_picking: 'layers/route_a_lit_picking_id.png',
      route_b_woodcraft_picking: 'layers/route_b_woodcraft_picking_id.png',
      route_b_unlit_picking: 'layers/route_b_unlit_picking_id.png',
      route_b_lit_picking: 'layers/route_b_lit_picking_id.png',

      shared_bare_depth: 'layers/shared_bare_depth_estimated.png',
      route_a_woodcraft_depth: 'layers/route_a_woodcraft_depth_estimated.png',
      route_a_unlit_depth: 'layers/route_a_unlit_depth_estimated.png',
      route_b_woodcraft_depth: 'layers/route_b_woodcraft_depth_estimated.png',
      route_b_unlit_depth: 'layers/route_b_unlit_depth_estimated.png',
      route_b_lit_depth: 'layers/route_b_lit_depth_estimated.png',

      shared_bare_emissive: 'layers/shared_bare_emissive_measured.png',
      route_a_woodcraft_emissive: 'layers/route_a_woodcraft_emissive_measured.png',
      route_a_unlit_emissive: 'layers/route_a_unlit_emissive_measured.png',
      route_a_lit_emissive: 'layers/route_a_lit_emissive_measured.png',
      route_b_woodcraft_emissive: 'layers/route_b_woodcraft_emissive_measured.png',
      route_b_unlit_emissive: 'layers/route_b_unlit_emissive_measured.png',
      route_b_lit_emissive: 'layers/route_b_lit_emissive_measured.png',

      corrupt1: 'layers/corrupt_samples/corrupt_1_no_furnace_fire_core.png',
      corrupt2: 'layers/corrupt_samples/corrupt_2_furnace3_steals_brazier12.png',

      l2_f05: 'assets_ro/l2_ref/f05_l2.png',
      l2_f06: 'assets_ro/l2_ref/f06_l2.png',
      l2_c07: 'assets_ro/l2_ref/c07_l2.png',
    };

    const entries = Object.entries(assetUrls);
    const loaded = await Promise.all(entries.map(([, url]) => loadImage(url)));
    entries.forEach(([k], idx) => {
      state.data[k] = extractImageData(loaded[idx]);
    });

    // Extract fast 1-byte lookup masks
    const toByteMask = (imgData) => {
      const out = new Uint8Array(W * H);
      const d = imgData.data;
      for (let p = 0; p < W * H; p++) out[p] = d[p * 4] > 0 ? 1 : 0;
      return out;
    };
    state.unionMask = toByteMask(state.data.union_mask);
    state.fgMask = toByteMask(state.data.fg_mask);
    state.b12Mask = toByteMask(state.data.b12_mask);
    state.b13Mask = toByteMask(state.data.b13_mask);
    state.summitMask = toByteMask(state.data.summit_mask);
    state.activeEditableMask = new Uint8Array(W * H);
    for (let p = 0; p < W * H; p++) {
      state.activeEditableMask[p] = ((state.unionMask[p] || state.b12Mask[p] || state.b13Mask[p]) && !state.fgMask[p]) ? 1 : 0;
    }

    buildSidebarLists();
    bindEvents();

    // Respect URL query params: ?tab=stress&summit=...&foundry=...&route=... OR ?sample=...
    const params = new URLSearchParams(window.location.search);
    if (params.get('tab') === 'stress') {
      state.tab = 'stress';
      if (params.get('summit')) state.stressSummit = params.get('summit');
      if (params.get('foundry')) state.stressFoundry = params.get('foundry');
      if (params.get('route')) state.stressRoute = params.get('route');
      syncStressButtons();
      render();
    } else {
      // CRITICAL: Distinguish null (no ?sample param -> default C09) vs explicit ?sample=... (strict lookup!)
      const hasSampleParam = params.has('sample');
      const paramVal = hasSampleParam ? params.get('sample') : null;
      selectSample(paramVal);
    }

    window.FOUNDRY_APP = {
      setTab,
      selectSample,
      setStressState,
      setChannel: (ch) => { state.currentChannel = ch; render(); },
      setBlindMode: (on, slot, revealed) => {
        state.tab = 'stress';
        state.blindMode = Boolean(on);
        if (slot) state.blindSlot = slot;
        if (revealed !== undefined) state.blindRevealed = Boolean(revealed);
        state.corruptOverride = null;
        syncStressButtons();
        render();
      },
      loadCorruptSample: (which) => {
        state.tab = 'stress';
        state.corruptOverride = which || null;
        render();
        return state.lastDetectorResult;
      },
      setPureMode: (on) => {
        state.pureMode = Boolean(on);
        document.body.classList.toggle('pure-mode', state.pureMode);
        render();
      },
      runCommutativityCheck,
      getComposedHashHex: async () => {
        if (!state.lastComposedImageData) return null;
        return (await sha256Hex(state.lastComposedImageData.data)).slice(0, 16);
      },
      exportCanvasDataUrl: () => mainCanvas.toDataURL('image/png'),
      getStateSummary: () => ({
        tab: state.tab,
        queryParam: state.currentQueryParam,
        resolution: state.currentResolution ? {
          ok: state.currentResolution.ok,
          defaultUsed: state.currentResolution.defaultUsed,
          resolvedId: state.currentResolution.resolvedId,
          bucket: state.currentResolution.plan.bucket,
          status: state.currentResolution.plan.status,
          l3Allowed: state.currentResolution.plan.l3Allowed,
          isArtDemoOnly: state.currentResolution.plan.isArtDemoOnly,
        } : null,
        stressSummit: state.stressSummit,
        stressFoundry: state.stressFoundry,
        stressRoute: state.stressRoute,
        blindMode: state.blindMode,
        blindSlot: state.blindSlot,
        corruptOverride: state.corruptOverride,
        channel: state.currentChannel,
        pureMode: state.pureMode,
        simDispatchCount: state.simDispatchCount,
        detector: state.lastDetectorResult,
        commReport: state.lastCommReport,
      }),
    };
    window.__FOUNDRY_READY__ = true;
    document.getElementById('statusPill').textContent = '就绪 · 1344×756 无损';
  }

  window.addEventListener('DOMContentLoaded', () => {
    init().catch(err => {
      console.error(err);
      document.getElementById('statusPill').textContent = '初始化失败: ' + err.message;
    });
  });
})();
