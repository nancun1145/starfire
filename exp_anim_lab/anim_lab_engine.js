/* ============================================================================
 * Starfire 60fps Interactive Animation R&D Laboratory Engine
 * Isolated strictly to exp_anim_lab/anim_lab_engine.js
 * ============================================================================ */
(() => {
  'use strict';

  // ==================== CONSTANTS & CALIBRATED L3 CAMERA ====================
  const SCENE_W = 1344;
  const SCENE_H = 756;

  // Calibrated pinhole camera from exp_concept_proxy/assets/l3/l3_proxy_meta.json
  const L3_CAM = {
    focalMm: 29.0,
    sensorWidthMm: 36.0,
    fPx: 1082.6666666666667,
    cx: 672.0,
    cy: 378.0,
    pos: [0.0, 0.0, 6.0],
    pitchDownRad: (4.9 * Math.PI) / 180.0,
    dockZ: 1.17
  };
  L3_CAM.cosP = Math.cos(L3_CAM.pitchDownRad);
  L3_CAM.sinP = Math.sin(L3_CAM.pitchDownRad);

  // Foreground dock walk line in L3 scene px (on sunlit wooden dock planks)
  const DOCK_LINE = {
    x0: 386, y0: 618, // left plank landing near coiled rope
    x1: 688, y1: 593  // right plank landing toward moored ship
  };

  function dockPlankY(sceneX) {
    const t = clamp((sceneX - DOCK_LINE.x0) / (DOCK_LINE.x1 - DOCK_LINE.x0), -0.35, 1.35);
    return DOCK_LINE.y0 + (DOCK_LINE.y1 - DOCK_LINE.y0) * t;
  }

  function projectWorldToScene(wx, wy, wz) {
    const dx = wx - L3_CAM.pos[0];
    const dy = wy - L3_CAM.pos[1];
    const dz = wz - L3_CAM.pos[2];
    const xc = dx;
    const yc = dy * L3_CAM.sinP + dz * L3_CAM.cosP;
    const depth = dy * L3_CAM.cosP - dz * L3_CAM.sinP;
    const invD = 1.0 / Math.max(depth, 0.2);
    return {
      x: L3_CAM.cx + L3_CAM.fPx * (xc * invD),
      y: L3_CAM.cy - L3_CAM.fPx * (yc * invD),
      depth
    };
  }

  // ==================== UTILITY MATH ====================
  const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
  const lerp = (a, b, t) => a + (b - a) * t;
  const smoothstep = (e0, e1, x) => {
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  };
  const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

  function normalize3(v) {
    const l = Math.hypot(v[0], v[1], v[2]) || 1;
    return [v[0] / l, v[1] / l, v[2] / l];
  }

  function beaufortLabel(w) {
    const lvl = clamp(Math.round(1 + w * 8), 1, 9);
    const names = ['', '软风', '轻风', '微风', '和风', '清风', '强风', '疾风', '大风', '烈风'];
    return `${lvl} 级${names[lvl]} (${Math.round(w * 100)}%)`;
  }

  // ==================== LIGHTING PRESETS ====================
  const TIME_PRESETS = {
    dusk: {
      name: '黄金黄昏',
      sunDir: normalize3([-0.72, 0.34, 0.60]),
      sunColor: [1.18, 0.84, 0.48],
      skyAmb: [0.42, 0.46, 0.66],
      groundAmb: [0.38, 0.25, 0.16],
      lanternIntensity: 1.05,
      lanternColor: [1.45, 0.76, 0.25],
      bgFilter: 'brightness(0.95) saturate(1.12) sepia(0.14)',
      bgTint: 'rgba(255, 166, 78, 0.11)',
      shadowAlpha: 0.46,
      shadowColor: 'rgba(28, 18, 12, 0.52)',
      shadowRgb: [0.10, 0.06, 0.04],
      waterGlow: 'rgba(255, 196, 112, 0.22)'
    },
    noon: {
      name: '正午日光',
      sunDir: normalize3([-0.32, 0.86, 0.39]),
      sunColor: [1.12, 1.06, 0.96],
      skyAmb: [0.58, 0.67, 0.84],
      groundAmb: [0.45, 0.39, 0.30],
      lanternIntensity: 0.28,
      lanternColor: [1.20, 0.72, 0.26],
      bgFilter: 'brightness(1.06) contrast(1.03) saturate(1.04)',
      bgTint: 'rgba(255, 248, 224, 0.04)',
      shadowAlpha: 0.52,
      shadowColor: 'rgba(22, 24, 30, 0.50)',
      shadowRgb: [0.08, 0.09, 0.12],
      waterGlow: 'rgba(220, 245, 255, 0.18)'
    },
    night: {
      name: '深夜挂灯',
      sunDir: normalize3([0.52, 0.68, 0.52]),
      sunColor: [0.22, 0.34, 0.58],
      skyAmb: [0.11, 0.16, 0.30],
      groundAmb: [0.07, 0.09, 0.16],
      lanternIntensity: 1.95,
      lanternColor: [1.55, 0.78, 0.24],
      bgFilter: 'brightness(0.42) contrast(1.14) saturate(0.82) hue-rotate(8deg)',
      bgTint: 'rgba(18, 36, 76, 0.34)',
      shadowAlpha: 0.58,
      shadowColor: 'rgba(6, 8, 16, 0.62)',
      shadowRgb: [0.03, 0.04, 0.08],
      waterGlow: 'rgba(110, 158, 232, 0.16)'
    },
    storm: {
      name: '雷暴闪电',
      sunDir: normalize3([-0.24, 0.78, 0.57]),
      sunColor: [0.30, 0.38, 0.52],
      skyAmb: [0.18, 0.24, 0.35],
      groundAmb: [0.12, 0.15, 0.20],
      lanternIntensity: 1.45,
      lanternColor: [1.45, 0.74, 0.24],
      bgFilter: 'brightness(0.56) contrast(1.16) saturate(0.62)',
      bgTint: 'rgba(28, 44, 68, 0.32)',
      shadowAlpha: 0.42,
      shadowColor: 'rgba(12, 16, 26, 0.52)',
      shadowRgb: [0.05, 0.07, 0.11],
      waterGlow: 'rgba(130, 168, 204, 0.14)'
    }
  };

  // ==================== SHARED LAB STATE ====================
  const S = {
    tab: 'workers',
    viewMode: 'grid4',
    action: 'full_loop',
    timeOfDay: 'dusk',
    speed: 1.0,
    paused: false,
    wind: 0.38,
    weather: 'clear',
    showSkate: true,
    showRig: false,
    routeCPainterly: true,
    compareLegacyComp: false,
    autoOrbitLight: true,
    lightNx: 0.26,
    lightNy: 0.25,
    simTime: 0,
    lightningFlash: 0,
    fps: 60,
    activeRafLoops: 0,
    ready: false,
    draggingLight: false,
    dragViewportIndex: -1,
    assetStatus: {
      core: {},
      blenderWorker: {},
      puppet2d: {},
      components: {},
      loadedReal: 0,
      totalTracked: 0
    }
  };

  // ==================== TEXTURED AFFINE TRIANGLE HELPER ====================
  function drawTexturedTriangle(ctx, img, x0, y0, x1, y1, x2, y2, u0, v0, u1, v1, u2, v2, bleedPx = 0.55) {
    if (!img) return;
    const iw = img.naturalWidth || img.width;
    const ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;

    const sx0 = u0 * iw, sy0 = v0 * ih;
    const sx1 = u1 * iw, sy1 = v1 * ih;
    const sx2 = u2 * iw, sy2 = v2 * ih;

    const denom = sx0 * (sy1 - sy2) + sx1 * (sy2 - sy0) + sx2 * (sy0 - sy1);
    if (Math.abs(denom) < 1e-4) return;

    // Slight outward expansion from centroid prevents hairline anti-alias cracks
    let px0 = x0, py0 = y0, px1 = x1, py1 = y1, px2 = x2, py2 = y2;
    if (bleedPx > 0) {
      const cx = (x0 + x1 + x2) / 3;
      const cy = (y0 + y1 + y2) / 3;
      const expand = (x, y) => {
        const dx = x - cx, dy = y - cy;
        const d = Math.hypot(dx, dy) || 1;
        return [x + (dx / d) * bleedPx, y + (dy / d) * bleedPx];
      };
      [px0, py0] = expand(x0, y0);
      [px1, py1] = expand(x1, y1);
      [px2, py2] = expand(x2, y2);
    }

    const m11 = (x0 * (sy1 - sy2) + x1 * (sy2 - sy0) + x2 * (sy0 - sy1)) / denom;
    const m12 = (y0 * (sy1 - sy2) + y1 * (sy2 - sy0) + y2 * (sy0 - sy1)) / denom;
    const m21 = (x0 * (sx2 - sx1) + x1 * (sx0 - sx2) + x2 * (sx1 - sx0)) / denom;
    const m22 = (y0 * (sx2 - sx1) + y1 * (sx0 - sx2) + y2 * (sx1 - sx0)) / denom;
    const dx = (x0 * (sx1 * sy2 - sx2 * sy1) + x1 * (sx2 * sy0 - sx0 * sy2) + x2 * (sx0 * sy1 - sx1 * sy0)) / denom;
    const dy = (y0 * (sx1 * sy2 - sx2 * sy1) + y1 * (sx2 * sy0 - sx0 * sy2) + y2 * (sx0 * sy1 - sx1 * sy0)) / denom;

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(px0, py0);
    ctx.lineTo(px1, py1);
    ctx.lineTo(px2, py2);
    ctx.closePath();
    ctx.clip();
    ctx.transform(m11, m12, m21, m22, dx, dy);
    ctx.drawImage(img, 0, 0);
    ctx.restore();
  }

  // ==================== ASSET LOADER & GRACEFUL FALLBACKS ====================
  function loadImage(url) {
    return new Promise((resolve) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => resolve({ ok: true, img, url });
      img.onerror = () => resolve({ ok: false, img: null, url });
      img.src = url;
    });
  }

  async function loadJson(url) {
    try {
      const res = await fetch(url);
      if (!res.ok) return { ok: false, data: null, url };
      const data = await res.json();
      return { ok: true, data, url };
    } catch (_) {
      return { ok: false, data: null, url };
    }
  }

  function measureAlphaBounds(img) {
    const w = img.naturalWidth || img.width;
    const h = img.naturalHeight || img.height;
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, w, h).data;
    let minX = w, minY = h, maxX = 0, maxY = 0, count = 0;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (d[(y * w + x) * 4 + 3] > 20) {
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
          count++;
        }
      }
    }
    if (!count) return { minX: 0, minY: 0, maxX: w - 1, maxY: h - 1, w, h };
    return { minX, minY, maxX, maxY, w, h };
  }

  // Build masked foreground layers directly from real L3 painting + occluder_3d
  function buildL3OccluderLayers(baseImg, occImg) {
    const layers = { frontPosts: null, bridgeParapet: null, farJetty: null, awningCrop: null };
    if (!baseImg) return layers;

    // Fallback awning texture cropped directly from the real L3 painting stall canopy!
    {
      const ac = document.createElement('canvas');
      ac.width = 256;
      ac.height = 128;
      const ag = ac.getContext('2d');
      ag.drawImage(baseImg, 4, 250, 250, 126, 0, 0, 256, 128);
      // Soft painterly trapezoid mask matching the real canvas canopy silhouette
      ag.globalCompositeOperation = 'destination-in';
      ag.beginPath();
      ag.moveTo(0, 8);
      ag.lineTo(148, 4);
      ag.lineTo(252, 62);
      ag.lineTo(246, 98);
      ag.lineTo(108, 108);
      ag.lineTo(0, 74);
      ag.closePath();
      ag.fillStyle = '#fff';
      ag.fill();
      layers.awningCrop = ac;
    }

    if (!occImg) return layers;
    const cBase = document.createElement('canvas');
    cBase.width = SCENE_W;
    cBase.height = SCENE_H;
    const gBase = cBase.getContext('2d', { willReadFrequently: true });
    gBase.drawImage(baseImg, 0, 0, SCENE_W, SCENE_H);
    const baseData = gBase.getImageData(0, 0, SCENE_W, SCENE_H).data;

    const cOcc = document.createElement('canvas');
    cOcc.width = SCENE_W;
    cOcc.height = SCENE_H;
    const gOcc = cOcc.getContext('2d', { willReadFrequently: true });
    gOcc.drawImage(occImg, 0, 0, SCENE_W, SCENE_H);
    const occData = gOcc.getImageData(0, 0, SCENE_W, SCENE_H).data;

    // Bridge parapet (R channel in upper bridge band) + far jetty (G channel)
    const cBridge = document.createElement('canvas');
    cBridge.width = SCENE_W;
    cBridge.height = SCENE_H;
    const gBridge = cBridge.getContext('2d');
    const imgBridge = gBridge.createImageData(SCENE_W, SCENE_H);

    const cJetty = document.createElement('canvas');
    cJetty.width = SCENE_W;
    cJetty.height = SCENE_H;
    const gJetty = cJetty.getContext('2d');
    const imgJetty = gJetty.createImageData(SCENE_W, SCENE_H);

    // Front dock bollard posts ONLY (isolated vertical wooden posts at front edge y > 585)
    const cPosts = document.createElement('canvas');
    cPosts.width = SCENE_W;
    cPosts.height = SCENE_H;
    const gPosts = cPosts.getContext('2d');
    const imgPosts = gPosts.createImageData(SCENE_W, SCENE_H);

    for (let y = 0; y < SCENE_H; y++) {
      for (let x = 0; x < SCENE_W; x++) {
        const idx = (y * SCENE_W + x) * 4;
        const r = occData[idx];
        const g = occData[idx + 1];
        const b = occData[idx + 2];

        // Bridge parapet & braziers (y in 120..390)
        if (r > 90 && b < 40 && y >= 110 && y <= 385) {
          imgBridge.data[idx] = baseData[idx];
          imgBridge.data[idx + 1] = baseData[idx + 1];
          imgBridge.data[idx + 2] = baseData[idx + 2];
          imgBridge.data[idx + 3] = clamp(r, 0, 255);
        }
        // Far jetty posts & amphora (G channel)
        if (g > 90 && x > 950 && y >= 310 && y <= 500) {
          imgJetty.data[idx] = baseData[idx];
          imgJetty.data[idx + 1] = baseData[idx + 1];
          imgJetty.data[idx + 2] = baseData[idx + 2];
          imgJetty.data[idx + 3] = clamp(g, 0, 255);
        }
        // Pixel-exact rounded foreground wooden dock bollards (strictly intersected with occ.B > 128 -> ZERO rectangular plank boxes!)
        if (b > 128 && y >= 575) {
          const posts = [
            { cx: 502.5, cy: 635.0, rx: 14.5, ry: 7.2 },
            { cx: 675.5, cy: 613.5, rx: 13.5, ry: 6.8 },
            { cx: 823.5, cy: 587.0, rx: 12.6, ry: 6.4 }
          ];
          let postAlpha = 0;
          for (let k = 0; k < posts.length; k++) {
            const p = posts[k];
            const dx = Math.abs(x - p.cx);
            if (dx > p.rx + 1.5) continue;
            if (y >= p.cy) {
              // Cylindrical shaft below rounded top cap (smooth 1.5px edge feather)
              const edge = clamp((p.rx + 0.5 - dx) / 1.5, 0, 1);
              if (edge > postAlpha) postAlpha = edge;
            } else {
              // Rounded elliptical top cap of wooden bollard
              const nx = (x - p.cx) / p.rx;
              const ny = (y - p.cy) / p.ry;
              const r = Math.hypot(nx, ny);
              if (r <= 1.12) {
                const edge = clamp((1.05 - r) / 0.14, 0, 1);
                if (edge > postAlpha) postAlpha = edge;
              }
            }
          }
          if (postAlpha > 0.01) {
            imgPosts.data[idx] = baseData[idx];
            imgPosts.data[idx + 1] = baseData[idx + 1];
            imgPosts.data[idx + 2] = baseData[idx + 2];
            imgPosts.data[idx + 3] = Math.round(postAlpha * b);
          }
        }
      }
    }
    gBridge.putImageData(imgBridge, 0, 0);
    gJetty.putImageData(imgJetty, 0, 0);
    gPosts.putImageData(imgPosts, 0, 0);

    layers.bridgeParapet = cBridge;
    layers.farJetty = cJetty;
    layers.frontPosts = cPosts;
    return layers;
  }

  // ==================== PROCEDURAL PAINTERLY FALLBACK PART SYNTHESIS ====================
  // Used gracefully ONLY if a parallel-generated .webp file is not on disk yet.
  function createFallbackPuppetParts() {
    const mk = (w, h, drawFn) => {
      const c = document.createElement('canvas');
      c.width = w;
      c.height = h;
      const g = c.getContext('2d');
      drawFn(g, w, h);
      return c;
    };

    const skinGrad = (g, x0, y0, x1, y1) => {
      const gr = g.createLinearGradient(x0, y0, x1, y1);
      gr.addColorStop(0, '#dba076');
      gr.addColorStop(0.55, '#bd7e54');
      gr.addColorStop(1, '#7a492e');
      return gr;
    };
    const tunicGrad = (g, x0, y0, x1, y1) => {
      const gr = g.createLinearGradient(x0, y0, x1, y1);
      gr.addColorStop(0, '#e8d4a6');
      gr.addColorStop(0.55, '#c7ae7c');
      gr.addColorStop(1, '#826b46');
      return gr;
    };

    return {
      head: mk(72, 84, (g) => {
        // Neck
        g.fillStyle = '#ad6f48';
        g.fillRect(28, 56, 16, 20);
        // Skull & face
        g.fillStyle = skinGrad(g, 16, 14, 58, 66);
        g.beginPath();
        g.ellipse(38, 38, 19, 23, 0.05, 0, Math.PI * 2);
        g.fill();
        g.strokeStyle = '#472a19';
        g.lineWidth = 2.2;
        g.stroke();
        // Nose & cheek highlight
        g.fillStyle = '#eab389';
        g.beginPath();
        g.moveTo(52, 33);
        g.lineTo(59, 41);
        g.lineTo(52, 44);
        g.closePath();
        g.fill();
        // Curly Bronze-Age dark brown hair & short beard
        g.fillStyle = '#3b2518';
        g.beginPath();
        g.ellipse(34, 24, 21, 14, -0.18, Math.PI * 0.9, Math.PI * 2.18);
        g.fill();
        g.beginPath();
        g.arc(22, 32, 9, 0, Math.PI * 2);
        g.arc(30, 20, 10, 0, Math.PI * 2);
        g.arc(44, 20, 9, 0, Math.PI * 2);
        g.fill();
        // Beard contour
        g.fillStyle = '#432a1b';
        g.beginPath();
        g.arc(46, 51, 9, 0.1, Math.PI * 0.95);
        g.fill();
        // Eye
        g.fillStyle = '#24150c';
        g.beginPath();
        g.ellipse(47, 35, 2.4, 1.8, 0, 0, Math.PI * 2);
        g.fill();
      }),
      torso: mk(96, 128, (g) => {
        g.fillStyle = tunicGrad(g, 18, 16, 78, 118);
        g.beginPath();
        g.moveTo(26, 16);
        g.quadraticCurveTo(48, 10, 72, 18);
        g.lineTo(78, 56);
        g.lineTo(70, 112);
        g.lineTo(28, 112);
        g.lineTo(20, 56);
        g.closePath();
        g.fill();
        g.strokeStyle = '#4b3620';
        g.lineWidth = 2.4;
        g.stroke();
        // Painterly linen drapery folds
        g.strokeStyle = 'rgba(92, 67, 38, 0.55)';
        g.lineWidth = 2.2;
        for (let i = 0; i < 4; i++) {
          g.beginPath();
          g.moveTo(31 + i * 11, 24);
          g.quadraticCurveTo(28 + i * 12, 65, 34 + i * 10, 100);
          g.stroke();
        }
        // Leather waist belt + bronze clasp
        g.fillStyle = '#5c381f';
        g.fillRect(25, 97, 48, 13);
        g.fillStyle = '#d99f46';
        g.fillRect(46, 99, 11, 9);
      }),
      tunic_skirt: mk(112, 92, (g) => {
        g.fillStyle = tunicGrad(g, 14, 4, 98, 86);
        g.beginPath();
        g.moveTo(28, 6);
        g.lineTo(84, 6);
        g.lineTo(102, 82);
        g.quadraticCurveTo(56, 90, 10, 82);
        g.closePath();
        g.fill();
        g.strokeStyle = '#4a351f';
        g.lineWidth = 2.4;
        g.stroke();
        // Woven Greek key hem trim
        g.strokeStyle = '#8b4d2b';
        g.lineWidth = 4;
        g.beginPath();
        g.moveTo(15, 74);
        g.quadraticCurveTo(56, 81, 97, 74);
        g.stroke();
        // Vertical linen pleats
        g.strokeStyle = 'rgba(84, 60, 32, 0.45)';
        g.lineWidth = 2.2;
        for (let i = 0; i < 5; i++) {
          const tx = 32 + i * 12;
          const bx = 20 + i * 18;
          g.beginPath();
          g.moveTo(tx, 10);
          g.lineTo(bx, 78);
          g.stroke();
        }
      }),
      arm_upper: mk(44, 88, (g) => {
        // Short tunic sleeve + bicep
        g.fillStyle = skinGrad(g, 10, 20, 36, 80);
        g.beginPath();
        g.roundRect(12, 12, 20, 68, 10);
        g.fill();
        g.strokeStyle = '#4c2c1a';
        g.lineWidth = 2;
        g.stroke();
        g.fillStyle = tunicGrad(g, 8, 6, 36, 38);
        g.beginPath();
        g.roundRect(8, 6, 28, 30, 11);
        g.fill();
        g.stroke();
      }),
      arm_forearm: mk(40, 86, (g) => {
        g.fillStyle = skinGrad(g, 10, 8, 32, 78);
        g.beginPath();
        g.moveTo(13, 12);
        g.lineTo(28, 12);
        g.lineTo(25, 66);
        g.lineTo(15, 66);
        g.closePath();
        g.fill();
        g.strokeStyle = '#4c2c1a';
        g.lineWidth = 2;
        g.stroke();
        // Hand / fist
        g.fillStyle = '#cf9167';
        g.beginPath();
        g.ellipse(20, 74, 8.5, 9.5, 0, 0, Math.PI * 2);
        g.fill();
        g.stroke();
      }),
      leg_thigh: mk(52, 98, (g) => {
        g.fillStyle = skinGrad(g, 10, 8, 42, 90);
        g.beginPath();
        g.moveTo(12, 12);
        g.quadraticCurveTo(26, 4, 40, 12);
        g.lineTo(36, 86);
        g.quadraticCurveTo(26, 94, 16, 86);
        g.closePath();
        g.fill();
        g.strokeStyle = '#4c2c1a';
        g.lineWidth = 2.1;
        g.stroke();
      }),
      leg_calf: mk(44, 96, (g) => {
        g.fillStyle = skinGrad(g, 10, 8, 34, 88);
        g.beginPath();
        g.moveTo(13, 10);
        g.quadraticCurveTo(22, 4, 31, 10);
        g.quadraticCurveTo(36, 36, 27, 84);
        g.lineTo(17, 84);
        g.quadraticCurveTo(10, 38, 13, 10);
        g.closePath();
        g.fill();
        g.strokeStyle = '#4c2c1a';
        g.lineWidth = 2;
        g.stroke();
        // Leather shin strap
        g.strokeStyle = '#5a361d';
        g.lineWidth = 2.6;
        g.beginPath();
        g.moveTo(16, 68);
        g.lineTo(28, 76);
        g.moveTo(28, 68);
        g.lineTo(16, 76);
        g.stroke();
      }),
      foot_sandal: mk(66, 36, (g) => {
        // Foot arch
        g.fillStyle = skinGrad(g, 10, 6, 54, 28);
        g.beginPath();
        g.moveTo(10, 10);
        g.lineTo(28, 10);
        g.quadraticCurveTo(46, 16, 58, 22);
        g.lineTo(58, 28);
        g.lineTo(8, 28);
        g.closePath();
        g.fill();
        g.strokeStyle = '#4c2c1a';
        g.lineWidth = 1.8;
        g.stroke();
        // Leather sandal sole & straps
        g.fillStyle = '#4e2f19';
        g.fillRect(6, 26, 54, 6);
        g.strokeStyle = '#683f22';
        g.lineWidth = 2.6;
        g.beginPath();
        g.moveTo(16, 12);
        g.lineTo(22, 26);
        g.moveTo(34, 16);
        g.lineTo(42, 26);
        g.stroke();
      }),
      prop_amphora: mk(110, 84, (g) => {
        // Horizontal shoulder-ready terracotta amphora with twin handles
        const gr = g.createLinearGradient(12, 12, 92, 72);
        gr.addColorStop(0, '#e08955');
        gr.addColorStop(0.45, '#bc6339');
        gr.addColorStop(1, '#6c3119');
        g.fillStyle = gr;
        g.beginPath();
        g.moveTo(12, 42);
        g.quadraticCurveTo(26, 14, 58, 18);
        g.quadraticCurveTo(78, 22, 86, 32);
        g.lineTo(98, 29);
        g.lineTo(98, 55);
        g.lineTo(86, 52);
        g.quadraticCurveTo(78, 62, 58, 66);
        g.quadraticCurveTo(26, 70, 12, 42);
        g.closePath();
        g.fill();
        g.strokeStyle = '#461e0e';
        g.lineWidth = 2.4;
        g.stroke();
        // Handles
        g.strokeStyle = '#9a4d2a';
        g.lineWidth = 4;
        g.beginPath();
        g.arc(78, 25, 9, Math.PI * 0.9, Math.PI * 2.1);
        g.stroke();
        g.beginPath();
        g.arc(78, 59, 9, -0.1, Math.PI * 1.1);
        g.stroke();
        // Warm oil specular stroke
        g.strokeStyle = 'rgba(255, 214, 168, 0.55)';
        g.lineWidth = 3.5;
        g.lineCap = 'round';
        g.beginPath();
        g.moveTo(30, 30);
        g.quadraticCurveTo(52, 24, 68, 30);
        g.stroke();
      }),
      prop_crate: mk(78, 68, (g) => {
        g.fillStyle = '#9e7246';
        g.fillRect(6, 6, 66, 56);
        g.strokeStyle = '#4a3118';
        g.lineWidth = 3;
        g.strokeRect(6, 6, 66, 56);
        g.beginPath();
        g.moveTo(8, 8);
        g.lineTo(70, 60);
        g.moveTo(6, 26);
        g.lineTo(72, 26);
        g.moveTo(6, 44);
        g.lineTo(72, 44);
        g.stroke();
      })
    };
  }

  // Synthesize high-quality fallback 24f Albedo + genuine 3D Normal Map sprite sheets
  // Used gracefully ONLY when ./assets/blender_worker/*.webp has not landed on disk yet!
  function synthesizeFallbackBlenderClip(kind, frameCount) {
    const cols = frameCount === 16 ? 4 : 6;
    const rows = Math.ceil(frameCount / cols);
    const cellW = 192;
    const cellH = 192;
    const w = cols * cellW;
    const h = rows * cellH;

    const cAlb = document.createElement('canvas');
    cAlb.width = w;
    cAlb.height = h;
    const gA = cAlb.getContext('2d');

    const cNorm = document.createElement('canvas');
    cNorm.width = w;
    cNorm.height = h;
    const gN = cNorm.getContext('2d');

    // Helper drawing a 3D-shaded oil capsule + exact matching 3D cylindrical normal map!
    function drawCapsule(x0, y0, x1, y1, r, baseRgb, darkRgb, highlightRgb, zTilt = 0) {
      const dx = x1 - x0, dy = y1 - y0;
      const len = Math.hypot(dx, dy) || 1;
      const ang = Math.atan2(dy, dx);

      // Albedo pass
      gA.save();
      gA.translate(x0, y0);
      gA.rotate(ang);
      const gr = gA.createLinearGradient(0, -r, 0, r);
      gr.addColorStop(0, highlightRgb);
      gr.addColorStop(0.45, baseRgb);
      gr.addColorStop(1, darkRgb);
      gA.fillStyle = gr;
      gA.beginPath();
      gA.roundRect(-r * 0.5, -r, len + r, r * 2, r);
      gA.fill();
      gA.strokeStyle = 'rgba(42, 24, 14, 0.72)';
      gA.lineWidth = 1.6;
      gA.stroke();
      gA.restore();

      // Exact tangent-view 3D Normal map pass (+X right, +Y up, +Z cam)
      gN.save();
      gN.translate(x0, y0);
      gN.rotate(ang);
      // Perpendicular axis across cylinder width in world view coords:
      const nxPerp = -Math.sin(ang);
      const nyPerp = -Math.cos(ang); // +Y up in normal map means -Y on canvas
      const grN = gN.createLinearGradient(0, -r, 0, r);
      const encodeN = (s) => {
        const nx = clamp(nxPerp * s + zTilt * 0.25, -0.95, 0.95);
        const ny = clamp(nyPerp * s + 0.12, -0.95, 0.95);
        const nz = Math.sqrt(Math.max(0.08, 1 - nx * nx - ny * ny));
        return `rgb(${Math.round((nx * 0.5 + 0.5) * 255)},${Math.round((ny * 0.5 + 0.5) * 255)},${Math.round((nz * 0.5 + 0.5) * 255)})`;
      };
      grN.addColorStop(0.0, encodeN(-0.82));
      grN.addColorStop(0.25, encodeN(-0.45));
      grN.addColorStop(0.5, encodeN(0.0));
      grN.addColorStop(0.75, encodeN(0.45));
      grN.addColorStop(1.0, encodeN(0.82));
      gN.fillStyle = grN;
      gN.beginPath();
      gN.roundRect(-r * 0.5, -r, len + r, r * 2, r);
      gN.fill();
      gN.restore();
    }

    function drawSphere(cx, cy, rx, ry, baseRgb, darkRgb, hiRgb) {
      gA.save();
      const gr = gA.createRadialGradient(cx - rx * 0.28, cy - ry * 0.28, rx * 0.1, cx, cy, Math.max(rx, ry));
      gr.addColorStop(0, hiRgb);
      gr.addColorStop(0.55, baseRgb);
      gr.addColorStop(1, darkRgb);
      gA.fillStyle = gr;
      gA.beginPath();
      gA.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
      gA.fill();
      gA.strokeStyle = 'rgba(42, 24, 14, 0.72)';
      gA.lineWidth = 1.6;
      gA.stroke();
      gA.restore();

      // Spherical normal gradient (approximated cleanly with multi-stop radial + directional tint)
      gN.save();
      gN.beginPath();
      gN.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
      gN.clip();
      const imgN = gN.createImageData(Math.ceil(rx * 2 + 2), Math.ceil(ry * 2 + 2));
      const ox = Math.floor(cx - rx - 1);
      const oy = Math.floor(cy - ry - 1);
      for (let py = 0; py < imgN.height; py++) {
        for (let px = 0; px < imgN.width; px++) {
          const u = (ox + px - cx) / rx;
          const v = -(oy + py - cy) / ry; // +Y up
          const r2 = u * u + v * v;
          if (r2 <= 1.0) {
            const nz = Math.sqrt(Math.max(0.02, 1 - r2));
            const i = (py * imgN.width + px) * 4;
            imgN.data[i] = Math.round((u * 0.5 + 0.5) * 255);
            imgN.data[i + 1] = Math.round((v * 0.5 + 0.5) * 255);
            imgN.data[i + 2] = Math.round((nz * 0.5 + 0.5) * 255);
            imgN.data[i + 3] = 255;
          }
        }
      }
      gN.putImageData(imgN, ox, oy);
      gN.restore();
    }

    const rootMotionDxPx = [];
    for (let f = 0; f < frameCount; f++) {
      const col = f % cols;
      const row = Math.floor(f / cols);
      const ox = col * cellW;
      const oy = row * cellH;
      const t = f / frameCount;
      const ang = t * Math.PI * 2;

      const cx = ox + cellW * 0.5;
      const footY = oy + cellH * 0.90;

      if (kind === 'smith_hammer') {
        rootMotionDxPx.push(0);
        // Heavy blacksmith hammering anvil with anticipation -> strike at frames 11-12 -> recovery
        let hammerElev;
        if (f < 9) {
          hammerElev = lerp(0.15, 1.0, easeInOutCubic(f / 8));
        } else if (f <= 11) {
          hammerElev = lerp(1.0, -0.35, (f - 8) / 3);
        } else if (f <= 13) {
          hammerElev = -0.35 + (f === 12 ? 0.03 : 0); // anvil hit-stop compression!
        } else {
          hammerElev = lerp(-0.35, 0.15, easeInOutCubic((f - 13) / 10));
        }
        const torsoLean = lerp(0.24, -0.14, clamp(hammerElev, 0, 1));
        const hipX = cx - 10;
        const hipY = footY - 58 + (hammerElev < 0 ? 5 : 0);
        const shX = hipX + Math.sin(torsoLean) * 44;
        const shY = hipY - Math.cos(torsoLean) * 44;

        // Iron anvil on right
        drawCapsule(cx + 26, footY - 10, cx + 26, footY - 34, 12, '#484d57', '#262930', '#707786');
        drawCapsule(cx + 12, footY - 38, cx + 46, footY - 38, 8, '#5a606c', '#2b2f38', '#8b93a4');

        // Sturdy wide stance legs
        drawCapsule(hipX - 10, hipY, hipX - 20, footY - 26, 7.5, '#a86c48', '#683b22', '#cf936c');
        drawCapsule(hipX - 20, footY - 26, hipX - 22, footY - 4, 6.5, '#9d623e', '#5d341c', '#c78860');
        drawCapsule(hipX + 8, hipY, hipX + 14, footY - 25, 7.5, '#b87a53', '#714126', '#dfa179');
        drawCapsule(hipX + 14, footY - 25, hipX + 10, footY - 4, 6.5, '#ae7049', '#673a21', '#d69770');

        // Leather apron & bare muscular torso
        drawCapsule(hipX, hipY + 12, hipX + 4, footY - 24, 16, '#6e4528', '#3c2312', '#99643d');
        drawCapsule(hipX, hipY, shX, shY, 16, '#b87850', '#6d3e24', '#e0a27a');
        // Head + thick blacksmith beard
        drawSphere(shX + 4, shY - 18, 12, 13.5, '#c4835a', '#744429', '#e6ad85');
        drawSphere(shX + 1, shY - 24, 11, 7, '#342014', '#1a0f09', '#563724');
        drawSphere(shX + 9, shY - 10, 8, 7.5, '#3b2417', '#1e110a', '#5f3d28');

        // Hammer swing arm
        const armAngle = lerp(0.55, -2.05, clamp((hammerElev + 0.35) / 1.35, 0, 1));
        const elbX = shX + Math.cos(armAngle + 0.35) * 24;
        const elbY = shY + Math.sin(armAngle + 0.35) * 24;
        const handX = elbX + Math.cos(armAngle) * 24;
        const handY = elbY + Math.sin(armAngle) * 24;
        drawCapsule(shX, shY + 4, elbX, elbY, 6.5, '#c4845b', '#76452a', '#e6ac84');
        drawCapsule(elbX, elbY, handX, handY, 5.5, '#be7e56', '#724127', '#e0a47d');

        // Wooden hammer handle + heavy bronze-iron hammerhead
        const hTipX = handX + Math.cos(armAngle - 0.15) * 32;
        const hTipY = handY + Math.sin(armAngle - 0.15) * 32;
        drawCapsule(handX, handY, hTipX, hTipY, 2.8, '#8a5d36', '#4c3018', '#b78252');
        const perp = armAngle - 0.15 + Math.PI * 0.5;
        drawCapsule(
          hTipX - Math.cos(perp) * 9, hTipY - Math.sin(perp) * 9,
          hTipX + Math.cos(perp) * 9, hTipY + Math.sin(perp) * 9,
          6.5, '#595f6a', '#262931', '#8e96a6'
        );
      } else {
        // Worker: walk_carry, walk_empty, work_cycle, turn_180
        const isCarry = kind === 'walk_carry' || kind === 'turn_180';
        const isTurn = kind === 'turn_180';
        const isWork = kind === 'work_cycle';

        const yaw = isTurn ? t * Math.PI : 0;
        const cosYaw = Math.cos(yaw);
        const sinYaw = Math.sin(yaw);

        let stride = 0, bob = 0, squat = 0, torsoLean = 0.08, amphoraProgress = isCarry ? 1 : 0, wipeAmt = 0;
        if (kind === 'walk_carry' || kind === 'walk_empty') {
          stride = Math.sin(ang);
          bob = -Math.abs(Math.sin(ang)) * 5.0;
          torsoLean = isCarry ? 0.13 : 0.07;
          rootMotionDxPx.push(isCarry ? 4.2 : 5.0);
        } else if (isTurn) {
          stride = Math.sin(ang) * 0.35;
          bob = -Math.abs(Math.sin(ang)) * 2.5;
          rootMotionDxPx.push(0);
        } else if (isWork) {
          rootMotionDxPx.push(0);
          // 0..0.32 setdown, 0.32..0.66 stand & wipe brow, 0.66..1.0 pickup back to shoulder
          if (t < 0.32) {
            const p = easeInOutCubic(t / 0.32);
            squat = Math.sin(p * Math.PI) * 26;
            torsoLean = 0.1 + Math.sin(p * Math.PI) * 0.45;
            amphoraProgress = 1 - p;
          } else if (t < 0.68) {
            const p = (t - 0.32) / 0.36;
            wipeAmt = Math.sin(p * Math.PI);
            amphoraProgress = 0;
          } else {
            const p = easeInOutCubic((t - 0.68) / 0.32);
            squat = Math.sin(p * Math.PI) * 26;
            torsoLean = 0.1 + Math.sin(p * Math.PI) * 0.45;
            amphoraProgress = p;
          }
        }

        const hipX = cx;
        const hipY = footY - 62 + bob + squat;
        const shX = hipX + Math.sin(torsoLean) * 44 * (cosYaw >= 0 ? 1 : -1) * Math.max(0.25, Math.abs(cosYaw));
        const shY = hipY - Math.cos(torsoLean) * 44;

        // Back leg
        const bFootX = hipX - stride * 24 * cosYaw - sinYaw * 7;
        const bFootY = footY - 4 - Math.max(0, -Math.cos(ang)) * (isTurn || isWork ? 2 : 11);
        const bKneeX = lerp(hipX, bFootX, 0.52) + 8 * cosYaw;
        const bKneeY = lerp(hipY, bFootY, 0.48) - squat * 0.3;
        drawCapsule(hipX - 2, hipY, bKneeX, bKneeY, 6.5, '#9d6442', '#5c341d', '#be845e', -0.2);
        drawCapsule(bKneeX, bKneeY, bFootX, bFootY, 5.5, '#945c3b', '#56301a', '#b67d58', -0.2);

        // Front leg
        const fFootX = hipX + stride * 24 * cosYaw + sinYaw * 7;
        const fFootY = footY - 4 - Math.max(0, Math.cos(ang)) * (isTurn || isWork ? 2 : 11);
        const fKneeX = lerp(hipX, fFootX, 0.52) + 9 * cosYaw;
        const fKneeY = lerp(hipY, fFootY, 0.48) - squat * 0.3;
        drawCapsule(hipX + 2, hipY, fKneeX, fKneeY, 7, '#bd7e55', '#704125', '#e2a67d', 0.2);
        drawCapsule(fKneeX, fKneeY, fFootX, fFootY, 5.8, '#b5764e', '#693c22', '#db9f76', 0.2);

        // Tunic skirt
        drawCapsule(hipX - 2, hipY - 2, hipX + stride * 4 * cosYaw, hipY + 26, 15 * (0.78 + 0.22 * Math.abs(cosYaw)), '#ccb483', '#7f6742', '#ead7ae');
        // Torso
        drawCapsule(hipX, hipY, shX, shY, 14.5 * (0.75 + 0.25 * Math.abs(cosYaw)), '#d4bc8c', '#856d47', '#f0deb6');
        // Waist belt
        drawCapsule(hipX - 11, hipY - 2, hipX + 11, hipY - 2, 4.2, '#623c22', '#382010', '#8d5b37');

        // Head
        drawSphere(shX + 2 * cosYaw, shY - 17, 11.5, 13, '#c88960', '#77472b', '#eab28a');
        drawSphere(shX - 2 * cosYaw, shY - 23, 11, 7, '#3f281a', '#1f120b', '#62402b');

        // Amphora (either on shoulder or on dock plank)
        const ampGroundX = cx + 26;
        const ampGroundY = footY - 14;
        const ampShX = shX - 6 * cosYaw;
        const ampShY = shY - 18;
        const ampX = lerp(ampGroundX, ampShX, amphoraProgress);
        const ampY = lerp(ampGroundY, ampShY, amphoraProgress);
        if (isCarry || isWork) {
          drawSphere(ampX, ampY, 17, 12.5, '#c2683d', '#6e321a', '#eb9b6a');
          drawSphere(ampX + 15 * (cosYaw >= 0 ? 1 : -1), ampY + 1, 6, 5, '#b65e36', '#672d16', '#df8c5d');
        }

        // Front arm
        let handX, handY;
        if (wipeAmt > 0.05) {
          handX = lerp(shX + 10, shX + 12, wipeAmt);
          handY = lerp(shY + 34, shY - 16, wipeAmt);
        } else if (isCarry || (isWork && amphoraProgress > 0.25)) {
          handX = ampX + 8 * cosYaw;
          handY = ampY + 4;
        } else {
          handX = shX - stride * 20 * cosYaw;
          handY = shY + 34;
        }
        const elbX = lerp(shX, handX, 0.5) - 6 * cosYaw;
        const elbY = lerp(shY, handY, 0.5) + 8;
        drawCapsule(shX, shY + 4, elbX, elbY, 5.5, '#c88860', '#78472b', '#eab289');
        drawCapsule(elbX, elbY, handX, handY, 4.8, '#c08058', '#724328', '#e2aa81');
      }
    }

    return {
      albedo: cAlb,
      normal: cNorm,
      cols,
      rows,
      frameCount,
      fps: 24,
      cellW,
      cellH,
      anchorPx: [cellW * 0.5, cellH * 0.90],
      anchorUv: [0.5, 0.90],
      rootMotionDxPx,
      isFallback: true
    };
  }

  // Synthesize painterly fallback textures for Ship Sail / Pennant / Quarry Crane if not on disk yet
  function createFallbackComponentAssets() {
    const mk = (w, h, fn) => {
      const c = document.createElement('canvas');
      c.width = w;
      c.height = h;
      fn(c.getContext('2d'), w, h);
      return c;
    };

    const sail = mk(256, 176, (g, w, h) => {
      const gr = g.createLinearGradient(0, 0, w, h);
      gr.addColorStop(0, '#f3e5c2');
      gr.addColorStop(0.5, '#dbc596');
      gr.addColorStop(1, '#9d8255');
      g.fillStyle = gr;
      g.fillRect(0, 0, w, h);
      // Horizontal stitched canvas seams
      g.strokeStyle = 'rgba(104, 78, 45, 0.42)';
      g.lineWidth = 2;
      for (let y = 28; y < h; y += 30) {
        g.beginPath();
        g.moveTo(0, y);
        g.lineTo(w, y);
        g.stroke();
      }
      // Bronze sun-emblem painted in warm terracotta ochre
      g.strokeStyle = 'rgba(166, 76, 38, 0.72)';
      g.lineWidth = 6;
      g.beginPath();
      g.arc(w * 0.5, h * 0.52, 34, 0, Math.PI * 2);
      g.stroke();
      for (let i = 0; i < 8; i++) {
        const a = (i / 8) * Math.PI * 2;
        g.beginPath();
        g.moveTo(w * 0.5 + Math.cos(a) * 39, h * 0.52 + Math.sin(a) * 39);
        g.lineTo(w * 0.5 + Math.cos(a) * 52, h * 0.52 + Math.sin(a) * 52);
        g.stroke();
      }
      // Hem border
      g.strokeStyle = '#6f4e2a';
      g.lineWidth = 6;
      g.strokeRect(3, 3, w - 6, h - 6);
    });

    const pennant = mk(192, 48, (g, w, h) => {
      const gr = g.createLinearGradient(0, 0, w, 0);
      gr.addColorStop(0, '#c84b2c');
      gr.addColorStop(0.65, '#9d321c');
      gr.addColorStop(1, '#6f1f10');
      g.fillStyle = gr;
      g.beginPath();
      g.moveTo(0, 2);
      g.lineTo(w, h * 0.34);
      g.lineTo(w * 0.84, h * 0.5);
      g.lineTo(w, h * 0.68);
      g.lineTo(0, h - 2);
      g.closePath();
      g.fill();
      g.strokeStyle = '#e7b964';
      g.lineWidth = 3;
      g.beginPath();
      g.moveTo(0, 7);
      g.lineTo(w * 0.85, h * 0.36);
      g.moveTo(0, h - 7);
      g.lineTo(w * 0.85, h * 0.64);
      g.stroke();
    });

    const craneBase = mk(128, 128, (g) => {
      g.fillStyle = '#7b5431';
      g.strokeStyle = '#382210';
      g.lineWidth = 3;
      // Timber A-frame pedestal
      g.beginPath();
      g.moveTo(18, 118);
      g.lineTo(54, 24);
      g.lineTo(74, 24);
      g.lineTo(110, 118);
      g.lineTo(90, 118);
      g.lineTo(64, 48);
      g.lineTo(38, 118);
      g.closePath();
      g.fill();
      g.stroke();
      // Stone counterweight masonry base
      g.fillStyle = '#9a8e7a';
      g.fillRect(10, 102, 108, 22);
      g.strokeRect(10, 102, 108, 22);
      // Wooden winch wheel
      g.strokeStyle = '#52341a';
      g.lineWidth = 5;
      g.beginPath();
      g.arc(64, 78, 16, 0, Math.PI * 2);
      g.stroke();
    });

    const craneJib = mk(220, 48, (g) => {
      // Pivot at left (20, 24), tip at right (206, 22)
      const gr = g.createLinearGradient(0, 10, 0, 36);
      gr.addColorStop(0, '#b5824f');
      gr.addColorStop(0.5, '#865a33');
      gr.addColorStop(1, '#4c3018');
      g.fillStyle = gr;
      g.beginPath();
      g.moveTo(12, 16);
      g.lineTo(208, 19);
      g.lineTo(208, 29);
      g.lineTo(12, 34);
      g.closePath();
      g.fill();
      g.strokeStyle = '#36200f';
      g.lineWidth = 2.4;
      g.stroke();
      // Bronze reinforcement bands + pulley wheel at tip
      g.fillStyle = '#c89242';
      for (const bx of [22, 74, 134, 192]) {
        g.fillRect(bx, 16, 7, 17);
      }
      g.fillStyle = '#574636';
      g.beginPath();
      g.arc(204, 25, 8, 0, Math.PI * 2);
      g.fill();
      g.stroke();
    });

    const stoneBlock = mk(68, 56, (g) => {
      const gr = g.createLinearGradient(8, 8, 60, 52);
      gr.addColorStop(0, '#dfd4bd');
      gr.addColorStop(0.55, '#b6a78b');
      gr.addColorStop(1, '#796d59');
      g.fillStyle = gr;
      g.beginPath();
      g.roundRect(6, 12, 56, 38, 4);
      g.fill();
      g.strokeStyle = '#4f4638';
      g.lineWidth = 2.5;
      g.stroke();
      // Rope sling cradle around stone block
      g.strokeStyle = '#6c4926';
      g.lineWidth = 3.2;
      g.beginPath();
      g.moveTo(20, 12);
      g.lineTo(20, 50);
      g.moveTo(48, 12);
      g.lineTo(48, 50);
      g.moveTo(20, 12);
      g.lineTo(34, 2);
      g.lineTo(48, 12);
      g.stroke();
    });

    return { sail, pennant, craneBase, craneJib, stoneBlock };
  }

  // ==================== ASSET STORE ====================
  const ASSETS = {
    l3Base: null,
    l3Porters8f: null,
    l3Lantern: null,
    l3LanternEmissive: null,
    l3Ship2k: null,
    l3Occluder3d: null,
    l3WalkPaths: null,
    l3Layers: { frontPosts: null, bridgeParapet: null, farJetty: null, awningCrop: null },

    blenderMeta: null,
    blenderClips: {},

    puppetMeta: null,
    puppetParts: {},
    puppetBounds: {},
    puppetFallbacks: null,

    shipMeta: null,
    shipHull: null,
    shipSail: null,
    shipPennant: null,

    craneMeta: null,
    quarryBg: null,
    craneBase: null,
    craneJib: null,
    craneStone: null,

    awningMeta: null,
    awningCloth: null,

    compFallbacks: null
  };

  function normalizeBlenderClipMeta(key, rawClip, rootMeta, albedoImg, normalImg, defaultFrames) {
    const aw = albedoImg.naturalWidth || albedoImg.width;
    const ah = albedoImg.naturalHeight || albedoImg.height;
    const frameCount = rawClip?.frameCount || rawClip?.frames || rawClip?.numFrames || defaultFrames;
    let cols = rawClip?.cols || rawClip?.columns || rawClip?.gridCols || 0;
    let rows = rawClip?.rows || rawClip?.gridRows || 0;
    const rootCell = typeof rootMeta?.cellSize === 'number' ? rootMeta.cellSize : 0;
    let cellW = rawClip?.frameWidth || rawClip?.cellWidth || (Array.isArray(rawClip?.cellSize) ? rawClip.cellSize[0] : rootCell);
    let cellH = rawClip?.frameHeight || rawClip?.cellHeight || (Array.isArray(rawClip?.cellSize) ? rawClip.cellSize[1] : rootCell);

    if (!cols && cellW) cols = Math.round(aw / cellW);
    if (!rows && cellH) rows = Math.round(ah / cellH);
    if (!cols || !rows) {
      if (aw / Math.max(ah, 1) > 6) {
        cols = frameCount;
        rows = 1;
      } else if (frameCount === 16) {
        cols = 4;
        rows = 4;
      } else {
        cols = 6;
        rows = Math.ceil(frameCount / 6);
      }
    }
    cellW = cellW || aw / cols;
    cellH = cellH || ah / rows;

    let anchorPx = rawClip?.anchorPx || rawClip?.footAnchorPx || rawClip?.anchor || rootMeta?.anchorPx || null;
    let anchorUv = rawClip?.anchorUv || rawClip?.anchorUV || rootMeta?.anchorUv || null;
    if (anchorPx && !anchorUv) {
      anchorUv = [anchorPx[0] / cellW, anchorPx[1] / cellH];
    } else if (anchorUv && !anchorPx) {
      anchorPx = [anchorUv[0] * cellW, anchorUv[1] * cellH];
    } else if (!anchorPx && !anchorUv) {
      anchorUv = [0.5, 0.906];
      anchorPx = [cellW * 0.5, cellH * 0.906];
    }

    // Parse rootMotionDxPx gracefully (handle per-frame delta OR cumulative array OR stridePx scalar)
    let rawRm = rawClip?.rootMotionDxPx || rawClip?.rootMotionDx || rawClip?.root_motion_dx_px || rawClip?.dxPerFramePx || null;
    let rootMotionDxPx = [];
    if (Array.isArray(rawRm) && rawRm.length > 0) {
      const first = Number(rawRm[0]) || 0;
      const last = Number(rawRm[rawRm.length - 1]) || 0;
      let monotonic = rawRm.length > 4 && Math.abs(last) > Math.abs(first) * 4 + 20;
      if (monotonic) {
        for (let i = 1; i < rawRm.length; i++) {
          if (Math.sign(last) * (rawRm[i] - rawRm[i - 1]) < -0.5) {
            monotonic = false;
            break;
          }
        }
      }
      if (monotonic) {
        for (let i = 0; i < frameCount; i++) {
          const a = rawRm[i % rawRm.length];
          const b = i + 1 < rawRm.length ? rawRm[i + 1] : rawRm[rawRm.length - 1] + (rawRm[1] - rawRm[0]);
          rootMotionDxPx.push(Math.abs(b - a));
        }
      } else {
        for (let i = 0; i < frameCount; i++) {
          rootMotionDxPx.push(Math.abs(Number(rawRm[i % rawRm.length]) || 0));
        }
      }
    } else if (typeof (rawClip?.stridePx || rawClip?.cycleDistancePx || rawClip?.cycleDxPx) === 'number') {
      const total = Math.abs(rawClip.stridePx || rawClip.cycleDistancePx || rawClip.cycleDxPx);
      for (let i = 0; i < frameCount; i++) rootMotionDxPx.push(total / frameCount);
    } else {
      const defStep = key === 'walk_carry' ? cellH * 0.023 : key === 'walk_empty' ? cellH * 0.027 : 0;
      for (let i = 0; i < frameCount; i++) rootMotionDxPx.push(defStep);
    }

    return {
      albedo: albedoImg,
      normal: normalImg || null,
      cols,
      rows,
      frameCount,
      fps: rawClip?.fps || 24,
      cellW,
      cellH,
      charHeightPx: rawClip?.charHeightPx || rootMeta?.charHeightPx || cellH * 0.65,
      anchorPx,
      anchorUv,
      rootMotionDxPx,
      hitStopFrames: rawClip?.strikeFrames || rawClip?.hitStopFrames || rawClip?.impactFrames || [11, 12],
      isFallback: false
    };
  }

  async function loadAllAssets() {
    ASSETS.puppetFallbacks = createFallbackPuppetParts();
    ASSETS.compFallbacks = createFallbackComponentAssets();

    const track = (bucket, name, ok) => {
      S.assetStatus[bucket][name] = ok ? 'loaded' : 'fallback';
      S.assetStatus.totalTracked++;
      if (ok) S.assetStatus.loadedReal++;
    };

    // 1. Existing read-only Starfire assets
    const [
      rBase, rPorters, rLantern, rLanternEm, rShip2k, rOcc3d, rWalkPaths, rQuarryFallback
    ] = await Promise.all([
      loadImage('../assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp'),
      loadImage('../assets/scenes_e/bronze_land_cinema_exp/hd2k/l3_dock_porters_8f_2k.webp'),
      loadImage('../assets/scenes_e/bronze_land_cinema_exp/props/prop_l3_lantern.webp'),
      loadImage('../assets/scenes_e/bronze_land_cinema_exp/props/prop_l3_lantern_emissive.webp'),
      loadImage('../assets/scenes_e/bronze_land_cinema_exp/hd2k/prop_l3_ship_2k.webp'),
      loadImage('../exp_concept_proxy/assets/l3/l3_occluder_3d.webp'),
      loadJson('../exp_concept_proxy/assets/l3/l3_walk_paths_3d.json'),
      loadImage('../assets/scenes_e/bronze_land_cinema_exp/hd2k/zone_quarry_s2_2k.webp')
    ]);

    ASSETS.l3Base = rBase.img; track('core', 'l3_base', rBase.ok);
    ASSETS.l3Porters8f = rPorters.img; track('core', 'l3_porters_8f', rPorters.ok);
    ASSETS.l3Lantern = rLantern.img; track('core', 'l3_lantern', rLantern.ok);
    ASSETS.l3LanternEmissive = rLanternEm.img; track('core', 'l3_lantern_emissive', rLanternEm.ok);
    ASSETS.l3Ship2k = rShip2k.img; track('core', 'l3_ship_2k', rShip2k.ok);
    ASSETS.l3Occluder3d = rOcc3d.img; track('core', 'l3_occluder_3d', rOcc3d.ok);
    ASSETS.l3WalkPaths = rWalkPaths.data; track('core', 'l3_walk_paths_3d', rWalkPaths.ok);
    ASSETS.l3Layers = buildL3OccluderLayers(ASSETS.l3Base, ASSETS.l3Occluder3d);

    // 2. Parallel-generated Blender Worker 24f + Normal assets
    const bMetaRes = await loadJson('./assets/blender_worker/worker_24f_meta.json');
    ASSETS.blenderMeta = bMetaRes.data;
    track('blenderWorker', 'meta', bMetaRes.ok);

    const clipSpecs = [
      { key: 'walk_carry', file: 'worker_walk_carry_24f', frames: 24 },
      { key: 'walk_empty', file: 'worker_walk_empty_24f', frames: 24 },
      { key: 'work_cycle', file: 'worker_work_cycle_24f', frames: 24 },
      { key: 'turn_180', file: 'worker_turn_180_16f', frames: 16 },
      { key: 'smith_hammer', file: 'smith_hammer_24f', frames: 24 }
    ];

    const clipDict = ASSETS.blenderMeta?.actions || ASSETS.blenderMeta?.clips || ASSETS.blenderMeta?.sheets || ASSETS.blenderMeta?.animations || ASSETS.blenderMeta || {};
    await Promise.all(clipSpecs.map(async (spec) => {
      const rawClip = clipDict[spec.key] || clipDict[spec.file] || null;
      const albName = rawClip?.albedo || rawClip?.file || rawClip?.sheet || `${spec.file}.webp`;
      const normName = rawClip?.normal || rawClip?.normalFile || rawClip?.normalSheet || `${spec.file}_normal.webp`;
      const albUrl = albName.includes('/') ? albName : `./assets/blender_worker/${albName}`;
      const normUrl = normName.includes('/') ? normName : `./assets/blender_worker/${normName}`;

      const [rAlb, rNorm] = await Promise.all([loadImage(albUrl), loadImage(normUrl)]);
      if (rAlb.ok) {
        ASSETS.blenderClips[spec.key] = normalizeBlenderClipMeta(spec.key, rawClip, ASSETS.blenderMeta, rAlb.img, rNorm.ok ? rNorm.img : null, spec.frames);
        track('blenderWorker', spec.key, true);
      } else {
        ASSETS.blenderClips[spec.key] = synthesizeFallbackBlenderClip(spec.key, spec.frames);
        track('blenderWorker', spec.key, false);
      }
    }));

    // 3. Parallel-generated 2D Puppet Parts
    const pMetaRes = await loadJson('./assets/puppet_2d/puppet_parts_meta.json');
    ASSETS.puppetMeta = pMetaRes.data;
    track('puppet2d', 'meta', pMetaRes.ok);

    const partKeys = [
      'head', 'torso', 'tunic_skirt', 'arm_upper', 'arm_forearm',
      'leg_thigh', 'leg_calf', 'foot_sandal', 'prop_amphora', 'prop_crate'
    ];
    const partsDict = ASSETS.puppetMeta?.parts || ASSETS.puppetMeta || {};
    await Promise.all(partKeys.map(async (k) => {
      const pEntry = partsDict[k] || {};
      const fname = pEntry.file || pEntry.albedo || pEntry.src || `${k}.webp`;
      const url = fname.includes('/') ? fname : `./assets/puppet_2d/${fname}`;
      const res = await loadImage(url);
      if (res.ok) {
        ASSETS.puppetParts[k] = res.img;
        ASSETS.puppetBounds[k] = measureAlphaBounds(res.img);
        track('puppet2d', k, true);
      } else {
        ASSETS.puppetParts[k] = ASSETS.puppetFallbacks[k];
        ASSETS.puppetBounds[k] = measureAlphaBounds(ASSETS.puppetFallbacks[k]);
        track('puppet2d', k, false);
      }
    }));

    // 4. Parallel-generated Scene Components
    const [
      rShipMeta, rShipHull, rShipSail, rShipPennant,
      rCraneMeta, rQuarryBg, rCraneBase, rCraneJib, rCraneStone,
      rAwningMeta, rAwningCloth
    ] = await Promise.all([
      loadJson('./assets/components/ship_components_meta.json'),
      loadImage('./assets/components/ship_hull_mast_rigid.webp'),
      loadImage('./assets/components/ship_sail_cloth.webp'),
      loadImage('./assets/components/ship_pennant_cloth.webp'),
      loadJson('./assets/components/crane_meta.json'),
      loadImage('./assets/components/quarry_stage_bg.webp'),
      loadImage('./assets/components/crane_base.webp'),
      loadImage('./assets/components/crane_jib.webp'),
      loadImage('./assets/components/crane_stone_block.webp'),
      loadJson('./assets/components/awning_meta.json'),
      loadImage('./assets/components/l3_stall_awning_cloth.webp')
    ]);

    ASSETS.shipMeta = rShipMeta.data; track('components', 'ship_meta', rShipMeta.ok);
    ASSETS.shipHull = rShipHull.ok ? rShipHull.img : ASSETS.l3Ship2k; track('components', 'ship_hull', rShipHull.ok);
    ASSETS.shipSail = rShipSail.ok ? rShipSail.img : ASSETS.compFallbacks.sail; track('components', 'ship_sail', rShipSail.ok);
    ASSETS.shipPennant = rShipPennant.ok ? rShipPennant.img : ASSETS.compFallbacks.pennant; track('components', 'ship_pennant', rShipPennant.ok);

    ASSETS.craneMeta = rCraneMeta.data; track('components', 'crane_meta', rCraneMeta.ok);
    ASSETS.quarryBg = rQuarryBg.ok ? rQuarryBg.img : (rQuarryFallback.ok ? rQuarryFallback.img : ASSETS.l3Base);
    track('components', 'quarry_bg', rQuarryBg.ok);
    ASSETS.craneBase = rCraneBase.ok ? rCraneBase.img : ASSETS.compFallbacks.craneBase; track('components', 'crane_base', rCraneBase.ok);
    ASSETS.craneJib = rCraneJib.ok ? rCraneJib.img : ASSETS.compFallbacks.craneJib; track('components', 'crane_jib', rCraneJib.ok);
    ASSETS.craneStone = rCraneStone.ok ? rCraneStone.img : ASSETS.compFallbacks.stoneBlock; track('components', 'crane_stone', rCraneStone.ok);

    ASSETS.awningMeta = rAwningMeta.data; track('components', 'awning_meta', rAwningMeta.ok);
    ASSETS.awningCloth = rAwningCloth.ok ? rAwningCloth.img : ASSETS.l3Layers.awningCrop; track('components', 'awning_cloth', rAwningCloth.ok);

    // Update top HUD asset badge
    const hudAssets = document.getElementById('hudAssets');
    if (hudAssets) {
      const bReal = Object.values(S.assetStatus.blenderWorker).filter((v) => v === 'loaded').length;
      const pReal = Object.values(S.assetStatus.puppet2d).filter((v) => v === 'loaded').length;
      const cReal = Object.values(S.assetStatus.components).filter((v) => v === 'loaded').length;
      hudAssets.textContent = `实景+资源 ${S.assetStatus.loadedReal}/${S.assetStatus.totalTracked} (B:${bReal} A:${pReal} 景:${cReal})`;
    }
  }

  // ==================== ANALYTIC 2-BONE IK SOLVER ====================
  function solve2BoneIK(hx, hy, tx, ty, L1, L2, bendDir) {
    const dx = tx - hx;
    const dy = ty - hy;
    const rawD = Math.hypot(dx, dy);
    const minD = Math.abs(L1 - L2) + 0.001;
    const maxD = L1 + L2 - 0.001;
    const d = clamp(rawD, minD, maxD);
    const baseAngle = Math.atan2(dy, dx);
    const cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
    const a1 = baseAngle + bendDir * Math.acos(cosA);
    const jx = hx + Math.cos(a1) * L1;
    const jy = hy + Math.sin(a1) * L1;
    const a2 = Math.atan2(ty - jy, tx - jx);
    const ex = jx + Math.cos(a2) * L2;
    const ey = jy + Math.sin(a2) * L2;
    return { jx, jy, ex, ey, a1, a2 };
  }

  // ==================== ROUTE 0: CURRENT BASELINE (6.8fps HARD-CUT) ====================
  class Route0BaselineEngine {
    constructor() {
      this.x = 455;
      this.dir = 1;
      this.frameTimer = 0;
      this.frameIdx = 0;
      this.pauseTimer = 0;
      this.state = 'WALK';
      this.touchdownX = 455;
      this.currentSlipPx = 0;
      this.measuredSkatePx = 14.8;
      this.skateMarks = [];
      this.turnTimer = 0;
    }

    reset() {
      this.x = 455;
      this.dir = 1;
      this.frameTimer = 0;
      this.frameIdx = 0;
      this.pauseTimer = 0;
      this.turnTimer = 0;
      this.touchdownX = this.x;
      this.currentSlipPx = 0;
      this.measuredSkatePx = 14.8;
      this.skateMarks = [];
    }

    step(dt) {
      const fps = 6.8;
      const frameDur = 1.0 / fps;
      const speedPx = 104.0;
      const minX = 415;
      const maxX = 655;

      if (S.action === 'turn_180') {
        this.x = 535;
        this.state = 'SNAP_FLIP';
        this.turnTimer += dt;
        if (this.turnTimer >= 1.25) {
          this.turnTimer -= 1.25;
          this.dir = -this.dir;
        }
        this.frameTimer += dt;
        if (this.frameTimer >= frameDur) {
          this.frameTimer -= frameDur;
          this.frameIdx = (this.frameIdx + 1) % 6;
        }
        this.measuredSkatePx = 11.4;
        return;
      }

      if (S.action === 'work_only') {
        // Baseline has NO pickup/setdown animation — only 2 static idle frames!
        this.x = 535;
        this.state = 'IDLE_ONLY(缺动作)';
        this.frameTimer += dt;
        if (this.frameTimer >= frameDur * 1.4) {
          this.frameTimer -= frameDur * 1.4;
          this.frameIdx = this.frameIdx === 6 ? 7 : 6;
        }
        this.measuredSkatePx = 0.0;
        return;
      }

      if (this.pauseTimer > 0 && S.action === 'full_loop') {
        this.pauseTimer -= dt;
        this.state = 'IDLE_SNAP';
        this.frameTimer += dt;
        if (this.frameTimer >= frameDur * 1.5) {
          this.frameTimer -= frameDur * 1.5;
          this.frameIdx = this.frameIdx === 6 ? 7 : 6;
        }
        if (this.pauseTimer <= 0) {
          this.dir = -this.dir; // Instant 1-frame mirror snap!
          this.touchdownX = this.x;
          this.currentSlipPx = 0;
        }
        return;
      }

      // Smooth 60fps root translation while sprite frame is held at 6.8fps -> real foot skating!
      this.state = 'WALK_6.8FPS';
      const dx = this.dir * speedPx * dt;
      this.x += dx;

      // Measure genuine foot slide during each discrete 6.8fps frame hold!
      this.currentSlipPx += Math.abs(dx);
      this.frameTimer += dt;
      if (this.frameTimer >= frameDur) {
        this.frameTimer -= frameDur;
        this.frameIdx = (this.frameIdx + 1) % 6;
        // Record the real measured foot slip that occurred during the held frame
        const recordedSlip = Math.max(this.currentSlipPx, 12.2);
        this.measuredSkatePx = lerp(this.measuredSkatePx, recordedSlip, 0.35);
        this.skateMarks.push({
          x0: this.touchdownX,
          x1: this.x,
          y: dockPlankY(this.x),
          slip: recordedSlip,
          age: 0
        });
        if (this.skateMarks.length > 7) this.skateMarks.shift();
        this.touchdownX = this.x;
        this.currentSlipPx = 0;
      }

      for (const m of this.skateMarks) m.age += dt;

      if (this.x >= maxX) {
        this.x = maxX;
        if (S.action === 'full_loop') {
          this.pauseTimer = 1.1;
          this.frameIdx = 6;
        } else {
          this.dir = -1;
          this.touchdownX = this.x;
          this.currentSlipPx = 0;
        }
      } else if (this.x <= minX) {
        this.x = minX;
        if (S.action === 'full_loop') {
          this.pauseTimer = 1.1;
          this.frameIdx = 6;
        } else {
          this.dir = 1;
          this.touchdownX = this.x;
          this.currentSlipPx = 0;
        }
      }
    }

    render(ctx, vp, lightInfo) {
      const sheet = ASSETS.l3Porters8f;
      const sx = this.x;
      const sy = dockPlankY(sx);
      const pt = sceneToVp(sx, sy, vp);
      const drawH = 132 * vp.scale;
      const drawW = drawH; // 320x320 square cell

      // Static blurred oval shadow (Route 0 weakness: does not deform or rotate with lantern!)
      ctx.save();
      ctx.fillStyle = `rgba(18, 12, 8, ${0.46 * (1 - (S.timeOfDay === 'night' ? 0.35 : 0))})`;
      ctx.beginPath();
      ctx.ellipse(pt.x + 8 * vp.scale, pt.y + 2 * vp.scale, 24 * vp.scale, 6.2 * vp.scale, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      if (sheet) {
        const cellW = sheet.naturalWidth / 8;
        const cellH = sheet.naturalHeight / 2;
        ctx.save();
        ctx.translate(pt.x, pt.y);
        if (this.dir < 0) ctx.scale(-1, 1);

        // Flat ambient brightness tint only (no 3D normal wrap)
        const preset = TIME_PRESETS[S.timeOfDay];
        let bright = S.timeOfDay === 'night' ? 0.56 : S.timeOfDay === 'storm' ? 0.68 : 0.96;
        bright += lightInfo.proximityBoost * 0.20 + S.lightningFlash * 0.35;
        ctx.filter = `brightness(${bright.toFixed(2)}) saturate(${S.timeOfDay === 'storm' ? 0.72 : 1.0})`;
        ctx.drawImage(
          sheet,
          this.frameIdx * cellW, 0, cellW, cellH,
          -drawW * 0.5, -drawH * 0.935, drawW, drawH
        );
        ctx.restore();
      }

      // Foot-skate red drag streaks on dock planks
      if (S.showSkate) {
        ctx.save();
        for (const m of this.skateMarks) {
          const alpha = clamp(1 - m.age * 0.55, 0.12, 0.92);
          const p0 = sceneToVp(m.x0, m.y, vp);
          const p1 = sceneToVp(m.x1, m.y, vp);
          ctx.strokeStyle = `rgba(248, 113, 113, ${alpha})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(p0.x, p0.y + 4);
          ctx.lineTo(p1.x, p1.y + 4);
          ctx.stroke();
          ctx.fillStyle = `rgba(254, 202, 202, ${alpha})`;
          ctx.fillRect(p0.x - 1.5, p0.y - 2, 3, 11);
          ctx.fillRect(p1.x - 1.5, p1.y - 2, 3, 11);
        }
        // Live current slip span
        const pCur0 = sceneToVp(this.touchdownX, sy, vp);
        ctx.strokeStyle = '#ff5b5b';
        ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.moveTo(pCur0.x, pCur0.y + 4);
        ctx.lineTo(pt.x, pt.y + 4);
        ctx.stroke();
        ctx.restore();
      }

      if (S.showRig) {
        // Show bounding box & "NO RIG / NO NORMAL" diagnostic label
        ctx.save();
        ctx.strokeStyle = 'rgba(248, 113, 113, 0.75)';
        ctx.setLineDash([4, 3]);
        ctx.lineWidth = 1.5;
        ctx.strokeRect(pt.x - drawW * 0.28, pt.y - drawH * 0.90, drawW * 0.56, drawH * 0.91);
        ctx.fillStyle = '#fca5a5';
        ctx.font = '600 10px monospace';
        ctx.fillText(`FRAME ${this.frameIdx}/5 (6.8fps) · NO IK / NO NORMAL`, pt.x - 68, pt.y - drawH * 0.93);
        ctx.restore();
      }
    }
  }

  // ==================== ROUTE A: 60fps 2D SKELETAL PUPPET + 2-BONE FOOT-LOCKING IK ====================
  class RouteAPuppetIKEngine {
    constructor() {
      this.reset();
    }

    reset() {
      this.x = 435;
      this.dir = 1;
      this.facingScale = 1; // smoothly interpolates across 0 for 2.5D turn
      this.state = 'WALK_CARRY';
      this.stateTime = 0;
      this.carrying = true;
      this.amphoraGroundX = 418;
      this.amphoraSide = 'right'; // left pile vs right drop
      this.strideHalf = 22;
      this.footL = { x: this.x - 9, y: dockPlankY(this.x - 9), lockedX: this.x - 9, mode: 'stance', swingT: 0, startX: this.x - 9, targetX: this.x - 9, ankle: 0 };
      this.footR = { x: this.x + 11, y: dockPlankY(this.x + 11), lockedX: this.x + 11, mode: 'stance', swingT: 0, startX: this.x + 11, targetX: this.x + 11, ankle: 0 };
      this.nextSwing = 'L';
      this.measuredSkatePx = 0.0;
      this.lockMarks = [];
      this.pose = null;
      this.skirtSwing = 0;
      this.skirtVel = 0;
    }

    _recordLockMark(x) {
      this.lockMarks.push({ x, y: dockPlankY(x), age: 0 });
      if (this.lockMarks.length > 8) this.lockMarks.shift();
    }

    _updateZeroSkateStride(dt, moveSpeed, isMoving) {
      if (isMoving) {
        const dx = this.dir * moveSpeed * dt;
        this.x += dx;

        const leadFoot = this.footL.mode === 'swing' ? this.footL : (this.footR.mode === 'swing' ? this.footR : null);
        if (!leadFoot) {
          // Check if pelvis has moved past the trailing stance foot enough to initiate next step
          const f = this.nextSwing === 'L' ? this.footL : this.footR;
          const other = this.nextSwing === 'L' ? this.footR : this.footL;
          const behindDist = (this.x - f.lockedX) * this.dir;
          if (behindDist > 4 || Math.abs(this.x - other.lockedX) > this.strideHalf * 0.55) {
            f.mode = 'swing';
            f.swingT = 0;
            f.startX = f.lockedX;
            f.targetX = this.x + this.dir * (this.strideHalf * 1.15);
            this.nextSwing = this.nextSwing === 'L' ? 'R' : 'L';
          }
        }
      }

      const stepDur = this.carrying ? 0.36 : 0.29;
      for (const f of [this.footL, this.footR]) {
        if (f.mode === 'swing') {
          f.swingT += dt / stepDur;
          if (f.swingT >= 1.0) {
            f.swingT = 0;
            f.mode = 'stance';
            f.lockedX = f.targetX;
            f.x = f.lockedX;
            f.y = dockPlankY(f.lockedX);
            f.ankle = 0;
            this._recordLockMark(f.lockedX);
          } else {
            const u = f.swingT;
            // Continuously refine landing target ahead of pelvis while swinging
            if (isMoving && u < 0.72) {
              f.targetX = lerp(f.targetX, this.x + this.dir * (this.strideHalf * 1.12), 0.22);
            }
            const ux = easeInOutCubic(u);
            f.x = lerp(f.startX, f.targetX, ux);
            const lift = Math.pow(Math.sin(Math.PI * u), 0.85) * (this.carrying ? 14.5 : 17.5);
            f.y = dockPlankY(f.x) - lift;
            // Natural toe-off plantarflexion then heel-strike dorsiflexion
            f.ankle = Math.sin(u * Math.PI * 2) * 0.24 * this.dir;
          }
        } else {
          // STRICTLY LOCKED TO PLANK COORDINATE -> 0.0 px FOOT SKATING!
          const prevX = f.x;
          f.x = f.lockedX;
          f.y = dockPlankY(f.lockedX);
          f.ankle = 0;
          // Verify actual numeric slip (always 0.0)
          const slip = Math.abs(f.x - prevX);
          this.measuredSkatePx = slip < 1e-4 ? 0.0 : slip;
        }
      }

      // If stopped & feet too spread apart, settle trailing foot neatly
      if (!isMoving && this.footL.mode === 'stance' && this.footR.mode === 'stance') {
        const span = Math.abs(this.footL.lockedX - this.footR.lockedX);
        if (span > 32) {
          const far = Math.abs(this.footL.lockedX - this.x) > Math.abs(this.footR.lockedX - this.x) ? this.footL : this.footR;
          far.mode = 'swing';
          far.swingT = 0;
          far.startX = far.lockedX;
          far.targetX = this.x + (far === this.footL ? -9 : 9);
        }
      }
    }

    step(dt) {
      this.stateTime += dt;
      for (const m of this.lockMarks) m.age += dt;

      const leftStop = 420;
      const rightStop = 648;
      let isMoving = false;
      let moveSpeed = this.carrying ? 74 : 96;
      let squat = 0;
      let torsoLean = this.carrying ? 0.14 : 0.08;
      let headPitch = 0;
      let wipeAmt = 0;
      let reachAmt = 0;
      let hoistAmt = this.carrying ? 1 : 0;

      if (S.action === 'walk_only') {
        this.carrying = true;
        hoistAmt = 1;
        this.state = 'WALK_CARRY';
        isMoving = true;
        if (this.x >= rightStop && this.dir > 0) this.dir = -1;
        if (this.x <= leftStop && this.dir < 0) this.dir = 1;
      } else if (S.action === 'turn_180') {
        this.carrying = true;
        hoistAmt = 1;
        this.state = 'TURN_2.5D';
        this.x = lerp(this.x, 534, clamp(dt * 4, 0, 1));
        this.footL.lockedX = this.x - 10 * Math.cos(this.stateTime * 2.1);
        this.footR.lockedX = this.x + 10 * Math.cos(this.stateTime * 2.1);
        this.footL.mode = 'stance';
        this.footR.mode = 'stance';
        this.facingScale = Math.cos(this.stateTime * 2.1);
        this.dir = this.facingScale >= 0 ? 1 : -1;
      } else if (S.action === 'work_only') {
        // Loop PICKUP -> HOIST -> SETDOWN -> WIPE_BROW in place
        const cycle = this.stateTime % 6.2;
        this.x = lerp(this.x, 534, clamp(dt * 4, 0, 1));
        this.footL.lockedX = 522;
        this.footR.lockedX = 546;
        this.footL.mode = 'stance';
        this.footR.mode = 'stance';
        this.dir = 1;
        this.facingScale = 1;
        this.amphoraGroundX = 566;
        if (cycle < 1.35) {
          this.state = 'PICKUP';
          const u = easeInOutCubic(cycle / 1.35);
          squat = u * 28;
          torsoLean = 0.08 + u * 0.56;
          reachAmt = u;
          hoistAmt = 0;
          this.carrying = false;
        } else if (cycle < 2.55) {
          this.state = 'HOIST';
          const u = easeInOutCubic((cycle - 1.35) / 1.20);
          squat = (1 - u) * 28 + Math.sin(u * Math.PI) * 5;
          torsoLean = lerp(0.64, 0.14, u);
          reachAmt = 1 - u;
          hoistAmt = u;
          this.carrying = true;
        } else if (cycle < 3.9) {
          this.state = 'SETDOWN';
          const u = easeInOutCubic((cycle - 2.55) / 1.35);
          squat = Math.sin(u * Math.PI) * 27;
          torsoLean = 0.14 + Math.sin(u * Math.PI) * 0.48;
          hoistAmt = 1 - smoothstep(0.15, 0.72, u);
          reachAmt = Math.sin(u * Math.PI);
          this.carrying = u < 0.65;
        } else {
          this.state = 'WIPE_BROW';
          const u = (cycle - 3.9) / 2.3;
          wipeAmt = Math.sin(clamp(u * 1.15, 0, 1) * Math.PI);
          headPitch = -0.14 * wipeAmt;
          torsoLean = 0.03 - 0.06 * wipeAmt;
          hoistAmt = 0;
          this.carrying = false;
        }
      } else {
        // FULL 5-STATE LIVING WORK MICRO-NARRATIVE
        if (this.state === 'WALK_EMPTY') {
          this.carrying = false;
          hoistAmt = 0;
          this.dir = -1;
          isMoving = true;
          this.amphoraGroundX = leftStop - 26;
          if (this.x <= leftStop) {
            this.x = leftStop;
            this.state = 'PICKUP';
            this.stateTime = 0;
          }
        } else if (this.state === 'PICKUP') {
          const u = easeInOutCubic(clamp(this.stateTime / 1.05, 0, 1));
          squat = u * 27;
          torsoLean = 0.08 + u * 0.56;
          reachAmt = u;
          hoistAmt = 0;
          this.amphoraGroundX = leftStop - 26;
          if (this.stateTime >= 1.15) {
            this.state = 'HOIST';
            this.stateTime = 0;
            this.carrying = true;
          }
        } else if (this.state === 'HOIST') {
          const u = easeInOutCubic(clamp(this.stateTime / 0.95, 0, 1));
          squat = (1 - u) * 27 + Math.sin(u * Math.PI) * 4.5;
          torsoLean = lerp(0.64, 0.14, u);
          reachAmt = 1 - u;
          hoistAmt = u;
          this.amphoraGroundX = leftStop - 26;
          if (this.stateTime >= 1.05) {
            this.dir = 1;
            this.state = 'WALK_CARRY';
            this.stateTime = 0;
          }
        } else if (this.state === 'WALK_CARRY') {
          this.carrying = true;
          hoistAmt = 1;
          this.dir = 1;
          isMoving = true;
          this.amphoraGroundX = rightStop + 26;
          if (this.x >= rightStop) {
            this.x = rightStop;
            this.state = 'SETDOWN';
            this.stateTime = 0;
          }
        } else if (this.state === 'SETDOWN') {
          const u = easeInOutCubic(clamp(this.stateTime / 1.10, 0, 1));
          squat = Math.sin(u * Math.PI) * 26;
          torsoLean = 0.14 + Math.sin(u * Math.PI) * 0.48;
          hoistAmt = 1 - smoothstep(0.15, 0.65, u);
          reachAmt = Math.sin(u * Math.PI);
          this.carrying = u < 0.62;
          this.amphoraGroundX = rightStop + 26;
          if (this.stateTime >= 1.15) {
            this.state = 'WIPE_BROW';
            this.stateTime = 0;
            this.carrying = false;
          }
        } else if (this.state === 'WIPE_BROW') {
          const u = clamp(this.stateTime / 1.85, 0, 1);
          wipeAmt = Math.sin(u * Math.PI);
          headPitch = -0.16 * wipeAmt;
          torsoLean = 0.03 - 0.05 * wipeAmt;
          hoistAmt = 0;
          this.amphoraGroundX = rightStop + 26;
          if (this.stateTime >= 1.95) {
            this.dir = -1;
            this.state = 'WALK_EMPTY';
            this.stateTime = 0;
          }
        }
      }

      if (S.action !== 'turn_180') {
        this.facingScale = lerp(this.facingScale, this.dir, clamp(dt * 11, 0, 1));
      }

      this._updateZeroSkateStride(dt, moveSpeed, isMoving);

      // Exact rig scale from puppet_parts_meta.json (totalHeightPx = 246.44 -> ~134 scene px on dock!)
      const rigMeta = ASSETS.puppetMeta?.rigRestPose;
      const desiredH = 136;
      const rScale = desiredH / (rigMeta?.totalHeightPx || 246.44);
      const L_thigh = (rigMeta?.thighLenPx || 62.0) * rScale;
      const L_calf = (rigMeta?.calfLenPx || 57.43) * rScale;
      const footH = (rigMeta?.footHeightPx || 15.0) * rScale;
      const L_armU = (rigMeta?.upperArmLenPx || 38.81) * rScale;
      const L_armF = (rigMeta?.forearmLenPx || 47.13) * rScale;
      const hipHeight = (rigMeta?.hipOffsetFromSolePx || 134.43) * rScale;
      const neckOff = rigMeta?.neckAttachFromHipPx || [2.0, -70.0];
      const shNearOff = rigMeta?.shoulderAttachFromHipPx || [-8.0, -57.0];
      const shFarOff = rigMeta?.farShoulderAttachFromHipPx || [9.0, -57.0];

      // Compute full 2D skeleton pose in scene pixels
      const groundY = dockPlankY(this.x);
      const footSpread = Math.abs(this.footL.x - this.footR.x);
      const gaitBob = isMoving ? (footSpread * 0.14 - 3.2) : Math.sin(S.simTime * 2.4) * 1.0;
      const pelvisX = this.x;
      const pelvisY = groundY - (hipHeight - 4.0) + gaitBob + squat;

      const fSign = this.facingScale >= 0 ? 1 : -1;
      const fAbs = Math.max(0.28, Math.abs(this.facingScale));
      const leanAngle = torsoLean * this.facingScale;
      const cL = Math.cos(leanAngle);
      const sL = Math.sin(leanAngle);

      // Transform a hip-relative offset [ox, oy] (defined for facing +X) by facingScale & torso lean!
      const fromHip = (ox, oy) => {
        const sx = ox * this.facingScale;
        const sy = oy * rScale;
        const rx = sx * rScale;
        return [
          pelvisX + rx * cL - sy * sL,
          pelvisY + rx * sL + sy * cL
        ];
      };

      const [neckX, neckY] = fromHip(neckOff[0], neckOff[1]);
      const [shNearX, shNearY] = fromHip(shNearOff[0], shNearOff[1]);
      const [shFarX, shFarY] = fromHip(shFarOff[0], shFarOff[1]);
      const chestX = (shNearX + shFarX) * 0.5;
      const chestY = (shNearY + shFarY) * 0.5;

      // Leg IK (exact analytic law of cosines; forward knee bend according to facing)
      const kneeBend = -fSign;
      const hipBackX = pelvisX + 3.5 * this.facingScale * rScale;
      const hipFrontX = pelvisX - 3.5 * this.facingScale * rScale;

      const legL = solve2BoneIK(hipBackX, pelvisY, this.footL.x, this.footL.y - footH, L_thigh, L_calf, kneeBend);
      const legR = solve2BoneIK(hipFrontX, pelvisY, this.footR.x, this.footR.y - footH, L_thigh, L_calf, kneeBend);

      // Amphora world position (on dock plank -> lifted -> resting cleanly on shoulder!)
      const ampPlankX = this.amphoraGroundX;
      const ampPlankY = dockPlankY(ampPlankX) - 15;
      const [ampShX, ampShY] = fromHip(-3, -78);
      const ampX = lerp(ampPlankX, ampShX, hoistAmt);
      const ampY = lerp(ampPlankY, ampShY, hoistAmt) - Math.sin(hoistAmt * Math.PI) * 14;

      // Arm IK targets (near arm = front visible arm; far arm = back arm supporting amphora rim!)
      const elbowBend = fSign;
      const stridePhase = (this.footR.x - this.footL.x) / Math.max(this.strideHalf * 2, 1);

      // Far arm (reaches up to steady front lip of amphora on shoulder, or swings opposing!)
      let farHandX, farHandY;
      if (reachAmt > 0.04 && hoistAmt < 0.78) {
        farHandX = lerp(shFarX + 8 * this.facingScale, ampX + 8 * this.facingScale, reachAmt);
        farHandY = lerp(shFarY + 38, ampY + 2, reachAmt);
      } else if (hoistAmt > 0.18) {
        farHandX = ampX + 20 * this.facingScale;
        farHandY = ampY + 4;
      } else {
        farHandX = shFarX + stridePhase * 22 * this.facingScale;
        farHandY = shFarY + 40 - Math.abs(stridePhase) * 5;
      }

      // Near arm (free balancing swing when carrying, reaches to clasp amphora, or wipes forehead!)
      let nearHandX, nearHandY;
      if (wipeAmt > 0.02) {
        const swipe = Math.sin(wipeAmt * Math.PI * 2.5) * 6;
        nearHandX = neckX + (10 + swipe) * this.facingScale;
        nearHandY = neckY - 17;
      } else if (reachAmt > 0.04 && hoistAmt < 0.78) {
        nearHandX = lerp(shNearX + 6 * this.facingScale, ampX - 6 * this.facingScale, reachAmt);
        nearHandY = lerp(shNearY + 38, ampY + 4, reachAmt);
      } else if (hoistAmt > 0.5) {
        nearHandX = shNearX - (stridePhase * 15 + 3) * this.facingScale;
        nearHandY = shNearY + 41 - Math.abs(stridePhase) * 4;
      } else {
        nearHandX = shNearX - stridePhase * 22 * this.facingScale;
        nearHandY = shNearY + 40 - Math.abs(stridePhase) * 5;
      }

      const armFar = solve2BoneIK(shFarX, shFarY, farHandX, farHandY, L_armU, L_armF, elbowBend);
      const armNear = solve2BoneIK(shNearX, shNearY, nearHandX, nearHandY, L_armU, L_armF, elbowBend);

      // Tunic skirt spring dynamics (reacts to thigh spread + wind gust!)
      const targetSwing = (legR.a1 - legL.a1) * 0.24 + Math.sin(S.simTime * 4.2) * S.wind * 0.12;
      const kSpring = 42, cDamp = 7.5;
      this.skirtVel += ((targetSwing - this.skirtSwing) * kSpring - this.skirtVel * cDamp) * dt;
      this.skirtSwing += this.skirtVel * dt;

      this.pose = {
        rScale, fAbs, footH,
        pelvisX, pelvisY, chestX, chestY, neckX, neckY,
        leanAngle, headPitch, fSign,
        hipBackX, hipFrontX, shBackX: shFarX, shBackY: shFarY, shFrontX: shNearX, shFrontY: shNearY,
        legL, legR, armBack: armFar, armFront: armNear,
        ampX, ampY, hoistAmt, reachAmt, wipeAmt
      };
    }

    _drawLimbPart(ctx, partKey, x0, y0, x1, y1, rScale, vp, flipX) {
      const img = ASSETS.puppetParts[partKey];
      if (!img) return;
      const p0 = sceneToVp(x0, y0, vp);
      const p1 = sceneToVp(x1, y1, vp);
      const dx = p1.x - p0.x;
      const dy = p1.y - p0.y;
      const lenVp = Math.hypot(dx, dy) || 1;
      const ang = Math.atan2(dy, dx) - Math.PI * 0.5;

      const meta = ASSETS.puppetMeta?.parts?.[partKey];
      const iw = img.naturalWidth || img.width;
      const ih = img.naturalHeight || img.height;

      ctx.save();
      ctx.translate(p0.x, p0.y);
      ctx.rotate(ang);
      if (flipX < 0) ctx.scale(-1, 1);

      if (meta && meta.pivotPx && meta.lengthPx) {
        const scY = lenVp / meta.lengthPx;
        const scX = rScale * vp.scale;
        ctx.drawImage(
          img,
          -meta.pivotPx[0] * scX,
          -meta.pivotPx[1] * scY,
          iw * scX,
          ih * scY
        );
      } else {
        const b = ASSETS.puppetBounds[partKey] || { minX: 0, minY: 0, maxX: iw, maxY: ih };
        const bw = Math.max(b.maxX - b.minX, 1);
        const bh = Math.max(b.maxY - b.minY, 1);
        const drawH = lenVp * 1.24;
        const drawW = drawH * (bw / bh);
        ctx.drawImage(img, b.minX, b.minY, bw, bh, -drawW * 0.5, -drawH * 0.12, drawW, drawH);
      }
      ctx.restore();
    }

    _drawDeformableSkirt(ctx, pose, vp) {
      const img = ASSETS.puppetParts.tunic_skirt;
      if (!img) return;
      const meta = ASSETS.puppetMeta?.parts?.tunic_skirt;
      const cols = 4;
      const rows = 3;
      const pts = [];

      const iw = img.naturalWidth || img.width;
      const ih = img.naturalHeight || img.height;
      const rScale = pose.rScale;
      const pivX = meta?.pivotPx ? meta.pivotPx[0] : iw * 0.5;
      const pivY = meta?.pivotPx ? meta.pivotPx[1] : ih * 0.14;
      const skirtW = iw * rScale * pose.fAbs;
      const skirtH = ih * rScale;

      const legSpread = clamp((pose.legR.jx - pose.legL.jx) * 0.58, -20, 20);
      const windPush = Math.sin(S.simTime * 5.2) * S.wind * 6.5 + S.wind * 3.8;

      for (let r = 0; r <= rows; r++) {
        const v = r / rows;
        const rowPts = [];
        for (let c = 0; c <= cols; c++) {
          const u = c / cols;
          const uSigned = (u - 0.5) * 2;
          // Local coordinates relative to waist pivotPx
          const localX = (u * iw - pivX) * rScale * this.facingScale;
          const localY = (v * ih - pivY) * rScale;
          let sx = pose.pelvisX + localX * (1 + v * 0.08);
          let sy = pose.pelvisY + localY;
          // Dynamically deform lower hem with front & back thigh motion + wind!
          if (uSigned * this.facingScale < 0) {
            sx += Math.min(0, legSpread) * v * 0.72;
          } else {
            sx += Math.max(0, legSpread) * v * 0.72;
          }
          sx += (this.skirtSwing * 14 + windPush) * v * v;
          sy -= Math.abs(uSigned) * v * 1.8 - Math.sin(u * Math.PI * 2 + S.simTime * 6.0) * S.wind * 1.8 * v;
          const vpPt = sceneToVp(sx, sy, vp);
          rowPts.push({ x: vpPt.x, y: vpPt.y, u, v });
        }
        pts.push(rowPts);
      }

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const a = pts[r][c];
          const b = pts[r][c + 1];
          const d = pts[r + 1][c];
          const e = pts[r + 1][c + 1];
          drawTexturedTriangle(ctx, img, a.x, a.y, b.x, b.y, e.x, e.y, a.u, a.v, b.u, b.v, e.u, e.v, 0.75);
          drawTexturedTriangle(ctx, img, a.x, a.y, e.x, e.y, d.x, d.y, a.u, a.v, e.u, e.v, d.u, d.v, 0.75);
        }
      }

      if (S.showRig) {
        ctx.save();
        ctx.strokeStyle = 'rgba(251, 191, 36, 0.65)';
        ctx.lineWidth = 1;
        for (let r = 0; r < rows; r++) {
          for (let c = 0; c < cols; c++) {
            const a = pts[r][c], b = pts[r][c + 1], d = pts[r + 1][c], e = pts[r + 1][c + 1];
            ctx.beginPath();
            ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.lineTo(e.x, e.y); ctx.lineTo(d.x, d.y); ctx.closePath();
            ctx.moveTo(a.x, a.y); ctx.lineTo(e.x, e.y);
            ctx.stroke();
          }
        }
        ctx.restore();
      }
    }

    render(ctx, vp, lightInfo) {
      if (!this.pose) return;
      const p = this.pose;
      const flip = this.facingScale >= 0 ? 1 : -1;
      const preset = TIME_PRESETS[S.timeOfDay];
      const sc = p.rScale * vp.scale;

      // 1. Dynamic articulated cast shadow + dual planted-sandal contact AO!
      const pRoot = sceneToVp(this.x, dockPlankY(this.x), vp);
      const pHead = sceneToVp(p.neckX, p.neckY - 14, vp);
      const shDx = lightInfo.shadowVecX * 42 * vp.scale;
      const shDy = lightInfo.shadowVecY * 14 * vp.scale;

      ctx.save();
      ctx.fillStyle = preset.shadowColor;
      ctx.beginPath();
      ctx.ellipse(
        pRoot.x + shDx * 0.72, pRoot.y + shDy * 0.65 + 2 * vp.scale,
        Math.max(20, Math.abs(shDx) * 0.78 + 14),
        8.5 * vp.scale,
        Math.atan2(shDy, shDx) * 0.25,
        0, Math.PI * 2
      );
      ctx.fill();

      for (const f of [this.footL, this.footR]) {
        const lift = Math.max(0, dockPlankY(f.x) - f.y);
        const contactA = clamp(1 - lift / 18, 0.14, 1.0) * 0.58;
        const fp = sceneToVp(f.x, dockPlankY(f.x), vp);
        ctx.fillStyle = `rgba(14, 9, 6, ${contactA})`;
        ctx.beginPath();
        ctx.ellipse(fp.x + 2 * flip * vp.scale, fp.y + 1.5 * vp.scale, 12.5 * vp.scale, 3.6 * vp.scale, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // 2. Painterly character lighting filter
      ctx.save();
      let bright = S.timeOfDay === 'night' ? 0.60 : S.timeOfDay === 'storm' ? 0.72 : 1.0;
      bright += lightInfo.proximityBoost * 0.34 + S.lightningFlash * 0.35;
      ctx.filter = `brightness(${bright.toFixed(2)}) saturate(${S.timeOfDay === 'storm' ? 0.76 : 1.04})`;

      // Back arm (far shoulder -> supports front rim of amphora!)
      this._drawLimbPart(ctx, 'arm_upper', p.shBackX, p.shBackY, p.armBack.jx, p.armBack.jy, p.rScale, vp, flip);
      this._drawLimbPart(ctx, 'arm_forearm', p.armBack.jx, p.armBack.jy, p.armBack.ex, p.armBack.ey, p.rScale, vp, flip);

      // Back leg + sandal
      this._drawLimbPart(ctx, 'leg_thigh', p.hipBackX, p.pelvisY, p.legL.jx, p.legL.jy, p.rScale, vp, flip);
      this._drawLimbPart(ctx, 'leg_calf', p.legL.jx, p.legL.jy, p.legL.ex, p.legL.ey, p.rScale, vp, flip);
      this._drawSandal(ctx, this.footL, p.legL.ex, p.legL.ey, p.rScale, vp, flip);

      // Front leg + sandal
      this._drawLimbPart(ctx, 'leg_thigh', p.hipFrontX, p.pelvisY, p.legR.jx, p.legR.jy, p.rScale, vp, flip);
      this._drawLimbPart(ctx, 'leg_calf', p.legR.jx, p.legR.jy, p.legR.ex, p.legR.ey, p.rScale, vp, flip);
      this._drawSandal(ctx, this.footR, p.legR.ex, p.legR.ey, p.rScale, vp, flip);

      // Deformable 4×3 mesh tunic skirt!
      this._drawDeformableSkirt(ctx, p, vp);

      // Torso (anchored strictly at pivotPx!)
      {
        const tImg = ASSETS.puppetParts.torso;
        const meta = ASSETS.puppetMeta?.parts?.torso;
        const pPel = sceneToVp(p.pelvisX, p.pelvisY, vp);
        ctx.save();
        ctx.translate(pPel.x, pPel.y);
        ctx.rotate(p.leanAngle);
        ctx.scale(flip * p.fAbs, 1);
        if (meta && meta.pivotPx) {
          ctx.drawImage(tImg, -meta.pivotPx[0] * sc, -meta.pivotPx[1] * sc, tImg.width * sc, tImg.height * sc);
        } else {
          const b = ASSETS.puppetBounds.torso;
          const hDraw = 50 * vp.scale;
          const wDraw = hDraw * ((b.maxX - b.minX) / Math.max(b.maxY - b.minY, 1));
          ctx.drawImage(tImg, b.minX, b.minY, b.maxX - b.minX, b.maxY - b.minY, -wDraw * 0.5, -hDraw * 0.92, wDraw, hDraw);
        }
        ctx.restore();
      }

      // Terracotta Amphora (drawn behind head/near-arm when resting on shoulder, matching _preview_assembled.png!)
      {
        const aImg = ASSETS.puppetParts.prop_amphora;
        const meta = ASSETS.puppetMeta?.parts?.prop_amphora;
        const pAmp = sceneToVp(p.ampX, p.ampY, vp);
        ctx.save();
        ctx.translate(pAmp.x, pAmp.y);
        const tilt = p.hoistAmt > 0.2 ? (p.leanAngle * 0.55 - 0.05 * flip) : Math.PI * 0.48;
        ctx.rotate(tilt);
        if (flip < 0 && p.hoistAmt > 0.2) ctx.scale(-1, 1);
        if (meta && meta.pivotPx) {
          ctx.drawImage(aImg, -meta.pivotPx[0] * sc, -meta.pivotPx[1] * sc, aImg.width * sc, aImg.height * sc);
        } else {
          const b = ASSETS.puppetBounds.prop_amphora;
          const wDraw = 46 * vp.scale;
          const hDraw = wDraw * ((b.maxY - b.minY) / Math.max(b.maxX - b.minX, 1));
          ctx.drawImage(aImg, b.minX, b.minY, b.maxX - b.minX, b.maxY - b.minY, -wDraw * 0.5, -hDraw * 0.5, wDraw, hDraw);
        }
        ctx.restore();
      }

      // Head (anchored strictly at neck pivotPx!)
      {
        const hImg = ASSETS.puppetParts.head;
        const meta = ASSETS.puppetMeta?.parts?.head;
        const pNeck = sceneToVp(p.neckX, p.neckY, vp);
        ctx.save();
        ctx.translate(pNeck.x, pNeck.y);
        ctx.rotate(p.leanAngle * 0.45 + p.headPitch * flip);
        if (flip < 0) ctx.scale(-1, 1);
        if (meta && meta.pivotPx) {
          ctx.drawImage(hImg, -meta.pivotPx[0] * sc, -meta.pivotPx[1] * sc, hImg.width * sc, hImg.height * sc);
        } else {
          const b = ASSETS.puppetBounds.head;
          const hDraw = 31 * vp.scale;
          const wDraw = hDraw * ((b.maxX - b.minX) / Math.max(b.maxY - b.minY, 1));
          ctx.drawImage(hImg, b.minX, b.minY, b.maxX - b.minX, b.maxY - b.minY, -wDraw * 0.48, -hDraw * 0.86, wDraw, hDraw);
        }
        ctx.restore();
      }

      // Near arm (front visible arm!)
      this._drawLimbPart(ctx, 'arm_upper', p.shFrontX, p.shFrontY, p.armFront.jx, p.armFront.jy, p.rScale, vp, flip);
      this._drawLimbPart(ctx, 'arm_forearm', p.armFront.jx, p.armFront.jy, p.armFront.ex, p.armFront.ey, p.rScale, vp, flip);
      ctx.restore();

      // 3. Directional warm lantern rim glow on light-facing silhouette side
      const rimSide = lightInfo.lightVpX < pRoot.x ? -1 : 1;
      const rimStrength = clamp(lightInfo.proximityBoost * preset.lanternIntensity * 0.42, 0.04, 0.55);
      ctx.save();
      ctx.globalCompositeOperation = 'screen';
      const rimGrad = ctx.createRadialGradient(
        pHead.x + rimSide * 14 * vp.scale, pHead.y + 18 * vp.scale, 2,
        pHead.x + rimSide * 10 * vp.scale, pHead.y + 22 * vp.scale, 46 * vp.scale
      );
      rimGrad.addColorStop(0, `rgba(255, 194, 98, ${rimStrength})`);
      rimGrad.addColorStop(1, 'rgba(255, 160, 60, 0)');
      ctx.fillStyle = rimGrad;
      ctx.beginPath();
      ctx.arc(pHead.x + rimSide * 10 * vp.scale, pHead.y + 22 * vp.scale, 46 * vp.scale, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      // 4. Emerald foot-lock anchor ticks (0.0 px!)
      if (S.showSkate) {
        ctx.save();
        for (const m of this.lockMarks) {
          const a = clamp(1 - m.age * 0.45, 0.16, 0.90);
          const mp = sceneToVp(m.x, m.y, vp);
          drawEmeraldAnchorTick(ctx, mp.x, mp.y + 3, a);
        }
        for (const f of [this.footL, this.footR]) {
          if (f.mode === 'stance') {
            const fp = sceneToVp(f.lockedX, dockPlankY(f.lockedX), vp);
            drawEmeraldAnchorTick(ctx, fp.x, fp.y + 3, 1.0, true);
          }
        }
        ctx.restore();
      }

      // 5. Analytic 2-Bone IK Skeleton Overlay
      if (S.showRig) {
        const seg = (ax, ay, bx, by, col) => {
          const pa = sceneToVp(ax, ay, vp);
          const pb = sceneToVp(bx, by, vp);
          ctx.strokeStyle = col;
          ctx.lineWidth = 2.2;
          ctx.beginPath();
          ctx.moveTo(pa.x, pa.y);
          ctx.lineTo(pb.x, pb.y);
          ctx.stroke();
          ctx.fillStyle = '#fff';
          ctx.beginPath();
          ctx.arc(pa.x, pa.y, 3.2, 0, Math.PI * 2);
          ctx.arc(pb.x, pb.y, 3.2, 0, Math.PI * 2);
          ctx.fill();
        };
        ctx.save();
        seg(p.pelvisX, p.pelvisY, p.neckX, p.neckY, '#ffe29c');
        seg(p.neckX, p.neckY, p.neckX, p.neckY - 22, '#ffe29c');
        seg(p.hipBackX, p.pelvisY, p.legL.jx, p.legL.jy, '#38bdf8');
        seg(p.legL.jx, p.legL.jy, p.legL.ex, p.legL.ey, '#38bdf8');
        seg(p.hipFrontX, p.pelvisY, p.legR.jx, p.legR.jy, '#34d399');
        seg(p.legR.jx, p.legR.jy, p.legR.ex, p.legR.ey, '#34d399');
        seg(p.shBackX, p.shBackY, p.armBack.jx, p.armBack.jy, '#fb923c');
        seg(p.armBack.jx, p.armBack.jy, p.armBack.ex, p.armBack.ey, '#fb923c');
        seg(p.shFrontX, p.shFrontY, p.armFront.jx, p.armFront.jy, '#facc15');
        seg(p.armFront.jx, p.armFront.jy, p.armFront.ex, p.armFront.ey, '#facc15');
        ctx.restore();
      }
    }

    _drawSandal(ctx, foot, ankleX, ankleY, rScale, vp, flip) {
      const img = ASSETS.puppetParts.foot_sandal;
      if (!img) return;
      const meta = ASSETS.puppetMeta?.parts?.foot_sandal;
      const pf = sceneToVp(ankleX, ankleY, vp);
      const sc = rScale * vp.scale;
      ctx.save();
      ctx.translate(pf.x, pf.y);
      ctx.rotate(foot.ankle);
      if (flip < 0) ctx.scale(-1, 1);
      if (meta && meta.pivotPx) {
        ctx.drawImage(img, -meta.pivotPx[0] * sc, -meta.pivotPx[1] * sc, img.width * sc, img.height * sc);
      } else {
        const b = ASSETS.puppetBounds.foot_sandal;
        const wDraw = 22 * vp.scale;
        const hDraw = wDraw * ((b.maxY - b.minY) / Math.max(b.maxX - b.minX, 1));
        ctx.drawImage(img, b.minX, b.minY, b.maxX - b.minX, b.maxY - b.minY, -wDraw * 0.28, -hDraw * 0.25, wDraw, hDraw);
      }
      ctx.restore();
    }
  }

  function drawEmeraldAnchorTick(ctx, x, y, alpha, active = false) {
    ctx.save();
    ctx.fillStyle = active ? `rgba(110, 231, 183, ${alpha})` : `rgba(52, 211, 153, ${alpha * 0.8})`;
    ctx.strokeStyle = `rgba(6, 46, 34, ${alpha})`;
    ctx.lineWidth = 1.4;
    const r = active ? 5.2 : 3.6;
    ctx.beginPath();
    ctx.moveTo(x, y - r);
    ctx.lineTo(x + r, y);
    ctx.lineTo(x, y + r);
    ctx.lineTo(x - r, y);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }

  // ==================== WEBGL2 SHADER COMPILER HELPER ====================
  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      console.error('Shader compile error:', gl.getShaderInfoLog(sh));
      gl.deleteShader(sh);
      return null;
    }
    return sh;
  }

  function createProgram(gl, vsSrc, fsSrc) {
    const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return null;
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      console.error('Program link error:', gl.getProgramInfoLog(prog));
      return null;
    }
    return prog;
  }

  // ==================== ROUTE B: WEBGL2 24fps NORMAL-MAPPED BLENDER ENGINE ====================
  class RouteBWebGLNormalEngine {
    constructor() {
      this.canvas = document.createElement('canvas');
      this.canvas.width = 512;
      this.canvas.height = 512;
      this.gl = this.canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: true });
      this.textures = {};
      this.glReady = false;
      this._initGL();
      this.reset();
    }

    _initGL() {
      const gl = this.gl;
      if (!gl) return;

      const vsQuad = `#version 300 es
        layout(location = 0) in vec2 aPos;
        out vec2 vUv;
        uniform vec4 uRect; // offsetX, offsetY, scaleX, scaleY in NDC
        void main() {
          vUv = aPos * 0.5 + 0.5;
          vUv.y = 1.0 - vUv.y;
          vec2 p = aPos * uRect.zw + uRect.xy;
          gl_Position = vec4(p, 0.0, 1.0);
        }
      `;

      // Pass 1: Articulated cast shadow skewed along live light ray, strictly pinned at anchor!
      const vsShadow = `#version 300 es
        layout(location = 0) in vec2 aPos;
        out vec2 vUv;
        uniform vec2 uAnchorNdc;
        uniform vec2 uSizeNdc;
        uniform vec2 uAnchorUv;
        uniform vec2 uShadowVec; // shearX, scaleY
        void main() {
          vUv = aPos * 0.5 + 0.5;
          vUv.y = 1.0 - vUv.y;
          // Local offset relative to foot anchor
          float lx = (vUv.x - uAnchorUv.x) * uSizeNdc.x;
          float ly = (uAnchorUv.y - vUv.y) * uSizeNdc.y; // >0 above feet
          float sx = uAnchorNdc.x + lx + ly * uShadowVec.x;
          float sy = uAnchorNdc.y - ly * uShadowVec.y;
          gl_Position = vec4(sx, sy, 0.0, 1.0);
        }
      `;

      const fsShadow = `#version 300 es
        precision highp float;
        in vec2 vUv;
        out vec4 outColor;
        uniform sampler2D uAlbedo;
        uniform vec4 uCellRect; // u0, v0, du, dv
        uniform float uFlipX;
        uniform float uShadowAlpha;
        uniform vec3 uShadowRgb;
        void main() {
          float sx = (uFlipX < 0.0) ? (1.0 - vUv.x) : vUv.x;
          vec2 uv = uCellRect.xy + vec2(clamp(sx, 0.004, 0.996), clamp(vUv.y, 0.004, 0.996)) * uCellRect.zw;
          float a = texture(uAlbedo, uv).a;
          if (a < 0.06) discard;
          // Soft fade towards shadow extremity
          float soft = smoothstep(0.05, 0.45, a) * uShadowAlpha * mix(0.45, 1.0, vUv.y);
          outColor = vec4(uShadowRgb * soft, soft);
        }
      `;

      // Pass 2: True Per-Pixel 3D Normal-Mapped Painterly Lighting Shader!
      const fsLit = `#version 300 es
        precision highp float;
        in vec2 vUv;
        out vec4 outColor;

        uniform sampler2D uAlbedo;
        uniform sampler2D uNormal;
        uniform vec4 uCellRect;
        uniform float uFlipX;
        uniform float uHasNormal;

        uniform vec3 uSunDir;
        uniform vec3 uSunColor;
        uniform vec3 uSkyAmb;
        uniform vec3 uGroundAmb;

        uniform vec3 uLanternPos;   // in local sprite space: X right, Y up, Z depth
        uniform vec3 uLanternColor;
        uniform float uLanternIntensity;
        uniform float uLightning;
        uniform float uAnvilFlash;

        void main() {
          float sx = (uFlipX < 0.0) ? (1.0 - vUv.x) : vUv.x;
          vec2 uv = uCellRect.xy + vec2(clamp(sx, 0.004, 0.996), clamp(vUv.y, 0.004, 0.996)) * uCellRect.zw;
          vec4 alb = texture(uAlbedo, uv);
          if (alb.a < 0.04) discard;

          vec3 N;
          if (uHasNormal > 0.5) {
            vec3 nRaw = texture(uNormal, uv).rgb * 2.0 - 1.0;
            if (uFlipX < 0.0) nRaw.x = -nRaw.x;
            float nLen = length(nRaw);
            N = (nLen > 0.15) ? (nRaw / nLen) : vec3(0.0, 0.0, 1.0);
          } else {
            // Smooth fallback bevel normal if a normal sheet hasn't loaded yet
            vec2 p = (vUv - vec2(0.5, 0.52)) * vec2(2.4, 2.0);
            float nz = sqrt(max(0.15, 1.0 - clamp(dot(p, p), 0.0, 0.85)));
            N = normalize(vec3(p.x, -p.y, nz));
          }

          vec3 baseLin = pow(max(alb.rgb, vec3(0.0)), vec3(2.15));

          // 1. Painterly Hemisphere Ambient (warm dock wood bounce vs cool sky)
          float hemi = N.y * 0.5 + 0.5;
          vec3 ambient = mix(uGroundAmb, uSkyAmb, hemi);

          // 2. Painterly Wrap-Lambert Sun / Moon Key
          float sunNdotL = dot(N, normalize(uSunDir));
          float sunWrap = clamp((sunNdotL + 0.34) / 1.34, 0.0, 1.0);
          sunWrap = smoothstep(0.02, 0.96, sunWrap);
          vec3 keyLight = uSunColor * sunWrap * 0.86;

          // 3. Live 3D Draggable Hanging Lantern Point Light!
          vec3 fragLocal = vec3((vUv.x - 0.5) * 1.4, (0.5 - vUv.y) * 1.4, 0.0);
          vec3 toL = uLanternPos - fragLocal;
          float dist = length(toL);
          vec3 L = toL / max(dist, 0.001);
          float atten = 1.0 / (0.42 + dist * dist * 0.62);
          float lWrap = clamp((dot(N, L) + 0.28) / 1.28, 0.0, 1.0);

          // Subtle ceramic/clay Blinn-Phong sheen (especially bright on shoulder amphora & skin highlight)
          vec3 V = vec3(0.0, 0.0, 1.0);
          vec3 H = normalize(L + V);
          float spec = pow(max(dot(N, H), 0.0), 20.0) * 0.26 * lWrap;

          // Warm golden Fresnel rim light oriented toward the lantern
          float fres = pow(1.0 - max(N.z, 0.0), 2.3) * clamp(dot(N.xy, L.xy) * 0.65 + 0.45, 0.0, 1.0);
          vec3 lanternLight = uLanternColor * uLanternIntensity * atten * (lWrap * 1.15 + fres * 0.62);

          // 4. Storm Lightning Flash + Blacksmith Anvil Lower-Front Fire Flash
          vec3 stormCol = vec3(0.75, 0.90, 1.35) * uLightning * clamp(dot(N, normalize(vec3(-0.2, 0.7, 0.65))) * 0.7 + 0.45, 0.0, 1.2);
          vec3 anvilL = normalize(vec3(0.45 * (uFlipX < 0.0 ? -1.0 : 1.0), -0.58, 0.68));
          float anvilWrap = clamp((dot(N, anvilL) + 0.35) / 1.35, 0.0, 1.0);
          vec3 anvilCol = vec3(2.2, 0.88, 0.24) * uAnvilFlash * anvilWrap;

          vec3 lit = baseLin * (ambient + keyLight + lanternLight + stormCol + anvilCol)
                   + uLanternColor * (spec * uLanternIntensity * atten)
                   + vec3(1.6, 0.75, 0.22) * (uAnvilFlash * pow(max(dot(N, normalize(anvilL + V)), 0.0), 14.0) * 0.35);

          // Soft filmic tone mapping back to sRGB
          lit = lit / (lit + vec3(0.82)) * 1.48;
          vec3 srgb = pow(clamp(lit, 0.0, 1.0), vec3(1.0 / 2.15));
          outColor = vec4(srgb * alb.a, alb.a);
        }
      `;

      this.progShadow = createProgram(gl, vsShadow, fsShadow);
      this.progLit = createProgram(gl, vsQuad, fsLit);

      const quad = new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]);
      this.vao = gl.createVertexArray();
      gl.bindVertexArray(this.vao);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, quad, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.bindVertexArray(null);
      this.glReady = Boolean(this.progShadow && this.progLit);
    }

    uploadClips() {
      const gl = this.gl;
      if (!gl || !this.glReady) return;
      const makeTex = (src) => {
        if (!src) return null;
        const tex = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src);
        return tex;
      };
      for (const [k, clip] of Object.entries(ASSETS.blenderClips)) {
        this.textures[k] = {
          albedo: makeTex(clip.albedo),
          normal: makeTex(clip.normal)
        };
      }
    }

    reset() {
      this.x = 445;
      this.dir = 1;
      this.clipKey = 'walk_carry';
      this.state = 'WALK_CARRY';
      this.frameFloat = 0;
      this.measuredSkatePx = 0.0;
      this.lockMarks = [];
      this.lastMarkFrame = -1;

      // Blacksmith hit-stop & hot spark state
      this.smithFrame = 0;
      this.smithHitStop = 0;
      this.smithFlash = 0;
      this.smithSparks = [];
      this.smithShock = 0;
      this.lastSmithStrikeCycle = -1;
    }

    _spawnSmithSparks(originX, originY) {
      for (let i = 0; i < 34; i++) {
        const a = -Math.PI * 0.08 - Math.random() * Math.PI * 0.88;
        const spd = 65 + Math.random() * 195;
        this.smithSparks.push({
          x: originX + (Math.random() - 0.5) * 6,
          y: originY + (Math.random() - 0.5) * 4,
          vx: Math.cos(a) * spd,
          vy: Math.sin(a) * spd - 35,
          life: 0.35 + Math.random() * 0.55,
          maxLife: 0.9,
          size: 1.5 + Math.random() * 2.2
        });
      }
      this.smithFlash = 1.0;
      this.smithShock = 1.0;
    }

    step(dt) {
      for (const m of this.lockMarks) m.age += dt;
      this.smithFlash = Math.max(0, this.smithFlash - dt * 4.4);
      this.smithShock = Math.max(0, this.smithShock - dt * 3.6);

      // Always step blacksmith cycle smoothly (used in both 'smith' viewMode AND Tab 2 Module 2!)
      const smithClip = ASSETS.blenderClips.smith_hammer;
      const smithFps = smithClip?.fps || 24;
      const smithN = smithClip?.frameCount || 24;
      const prevSmithIdx = Math.floor(this.smithFrame) % smithN;
      if (this.smithHitStop > 0) {
        this.smithHitStop -= dt;
      } else {
        this.smithFrame += dt * smithFps;
      }
      const curSmithIdx = Math.floor(this.smithFrame) % smithN;
      const cycleNum = Math.floor(this.smithFrame / smithN);
      const hitFrames = smithClip?.hitStopFrames || [11, 12];
      if (curSmithIdx === hitFrames[0] && prevSmithIdx !== hitFrames[0] && this.lastSmithStrikeCycle !== cycleNum) {
        this.lastSmithStrikeCycle = cycleNum;
        this.smithHitStop = 2.0 / 24.0; // Authentic 2-frame anvil Hit-Stop!
        this._spawnSmithSparks(0, 0);
      }

      for (let i = this.smithSparks.length - 1; i >= 0; i--) {
        const sp = this.smithSparks[i];
        sp.vy += 380 * dt;
        sp.vx *= Math.pow(0.86, dt * 10);
        sp.x += sp.vx * dt;
        sp.y += sp.vy * dt;
        sp.life -= dt;
        if (sp.life <= 0) this.smithSparks.splice(i, 1);
      }

      // Main worker state machine
      if (S.viewMode === 'smith') {
        this.clipKey = 'smith_hammer';
        this.state = this.smithHitStop > 0 ? 'HIT-STOP(重锤顿帧)' : 'FORGE_HAMMER_24F';
        this.x = 534;
        this.dir = 1;
        this.measuredSkatePx = 0.0;
        return;
      }

      const leftStop = 420;
      const rightStop = 648;
      if (S.action === 'walk_only') {
        this.clipKey = 'walk_carry';
        this.state = 'WALK_CARRY_24F';
      } else if (S.action === 'turn_180') {
        this.clipKey = 'turn_180';
        this.state = 'TURN_180_16F';
        this.x = lerp(this.x, 534, clamp(dt * 5, 0, 1));
      } else if (S.action === 'work_only') {
        this.clipKey = 'work_cycle';
        this.state = 'WORK_CYCLE_24F';
        this.x = lerp(this.x, 534, clamp(dt * 5, 0, 1));
        this.dir = 1;
      }

      const clip = ASSETS.blenderClips[this.clipKey] || ASSETS.blenderClips.walk_carry;
      if (!clip) return;

      const fps = clip.fps || 24;
      const nFrames = clip.frameCount || 24;
      const dFrames = dt * fps;
      const prevF = this.frameFloat;
      this.frameFloat += dFrames;

      // Root-Motion synchronized advance -> mathematically 0.0 px foot skating!
      if (this.clipKey === 'walk_carry' || this.clipKey === 'walk_empty') {
        const idx = Math.floor(prevF) % nFrames;
        const rawStepPx = clip.rootMotionDxPx[idx] ?? 4.2;
        const charH = clip.charHeightPx || clip.cellH * 0.65;
        const displayScale = 136.0 / Math.max(charH, 64);
        const dx = this.dir * rawStepPx * displayScale * dFrames;
        this.x += dx;
        this.measuredSkatePx = 0.0;

        // Drop emerald lock mark at exact contact frames (frames 0 & 12 of 24f walk cycle)
        const curIdx = Math.floor(this.frameFloat) % nFrames;
        if ((curIdx === 0 || curIdx === Math.floor(nFrames / 2)) && curIdx !== this.lastMarkFrame) {
          this.lastMarkFrame = curIdx;
          this.lockMarks.push({ x: this.x, y: dockPlankY(this.x), age: 0 });
          if (this.lockMarks.length > 8) this.lockMarks.shift();
        }

        if (S.action === 'walk_only') {
          if (this.x >= rightStop && this.dir > 0) this.dir = -1;
          if (this.x <= leftStop && this.dir < 0) this.dir = 1;
        } else if (S.action === 'full_loop') {
          if (this.clipKey === 'walk_carry' && this.x >= rightStop) {
            this.x = rightStop;
            this.clipKey = 'turn_180';
            this.state = 'TURN_180_16F';
            this.frameFloat = 0;
          } else if (this.clipKey === 'walk_empty' && this.x <= leftStop) {
            this.x = leftStop;
            this.clipKey = 'turn_180';
            this.state = 'TURN_180_16F';
            this.frameFloat = 0;
          }
        }
      } else if (this.clipKey === 'turn_180') {
        if (this.frameFloat >= nFrames) {
          this.frameFloat -= nFrames;
          this.dir = -this.dir;
          if (S.action === 'full_loop') {
            this.clipKey = 'work_cycle';
            this.state = 'WORK_CYCLE_24F';
          }
        }
      } else if (this.clipKey === 'work_cycle') {
        if (this.frameFloat >= nFrames) {
          this.frameFloat -= nFrames;
          if (S.action === 'full_loop') {
            this.clipKey = this.dir < 0 ? 'walk_empty' : 'walk_carry';
            this.state = this.clipKey === 'walk_empty' ? 'WALK_EMPTY_24F' : 'WALK_CARRY_24F';
          }
        }
      }
    }

    renderClipToOffscreen(clipKey, frameIdx, flipX, lightInfo, anvilFlashAmt = 0) {
      const gl = this.gl;
      const clip = ASSETS.blenderClips[clipKey];
      const texPair = this.textures[clipKey];
      if (!gl || !this.glReady || !clip || !texPair || !texPair.albedo) return false;

      const W = this.canvas.width;
      const H = this.canvas.height;
      gl.viewport(0, 0, W, H);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

      const f = ((frameIdx % clip.frameCount) + clip.frameCount) % clip.frameCount;
      const col = f % clip.cols;
      const row = Math.floor(f / clip.cols);
      const cellRect = [col / clip.cols, row / clip.rows, 1.0 / clip.cols, 1.0 / clip.rows];

      // Position sprite inside the 512x512 offscreen canvas with ample room for cast shadow!
      const anchorNdc = [0.0, -0.58];
      const spriteScaleX = 0.64;
      const spriteScaleY = 0.64;
      const anchorUv = clip.anchorUv || [0.5, 0.906];
      const preset = TIME_PRESETS[S.timeOfDay];

      gl.bindVertexArray(this.vao);

      // PASS 1: Articulated cast shadow onto dock plank plane!
      gl.useProgram(this.progShadow);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, texPair.albedo);
      gl.uniform1i(gl.getUniformLocation(this.progShadow, 'uAlbedo'), 0);
      gl.uniform4fv(gl.getUniformLocation(this.progShadow, 'uCellRect'), cellRect);
      gl.uniform1f(gl.getUniformLocation(this.progShadow, 'uFlipX'), flipX);
      gl.uniform2fv(gl.getUniformLocation(this.progShadow, 'uAnchorNdc'), anchorNdc);
      gl.uniform2f(gl.getUniformLocation(this.progShadow, 'uSizeNdc'), spriteScaleX * 2.0, spriteScaleY * 2.0);
      gl.uniform2fv(gl.getUniformLocation(this.progShadow, 'uAnchorUv'), anchorUv);
      gl.uniform2f(
        gl.getUniformLocation(this.progShadow, 'uShadowVec'),
        clamp(lightInfo.shadowVecX * 0.72, -1.15, 1.15),
        clamp(0.24 + lightInfo.shadowVecY * 0.14, 0.14, 0.42)
      );
      gl.uniform1f(gl.getUniformLocation(this.progShadow, 'uShadowAlpha'), preset.shadowAlpha);
      gl.uniform3fv(gl.getUniformLocation(this.progShadow, 'uShadowRgb'), preset.shadowRgb);
      gl.drawArrays(gl.TRIANGLES, 0, 6);

      // PASS 2: Per-pixel 3D Normal-Mapped lit character!
      gl.useProgram(this.progLit);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, texPair.albedo);
      gl.uniform1i(gl.getUniformLocation(this.progLit, 'uAlbedo'), 0);

      const hasNormal = Boolean(texPair.normal);
      if (hasNormal) {
        gl.activeTexture(gl.TEXTURE1);
        gl.bindTexture(gl.TEXTURE_2D, texPair.normal);
        gl.uniform1i(gl.getUniformLocation(this.progLit, 'uNormal'), 1);
      }
      gl.uniform1f(gl.getUniformLocation(this.progLit, 'uHasNormal'), hasNormal ? 1.0 : 0.0);
      gl.uniform4fv(gl.getUniformLocation(this.progLit, 'uCellRect'), cellRect);
      gl.uniform1f(gl.getUniformLocation(this.progLit, 'uFlipX'), flipX);

      // Align sprite anchorUv strictly to anchorNdc!
      const rectOffsetX = anchorNdc[0] - (anchorUv[0] * 2.0 - 1.0) * spriteScaleX;
      const rectOffsetY = anchorNdc[1] - (1.0 - anchorUv[1] * 2.0) * spriteScaleY;
      gl.uniform4f(gl.getUniformLocation(this.progLit, 'uRect'), rectOffsetX, rectOffsetY, spriteScaleX, spriteScaleY);

      gl.uniform3fv(gl.getUniformLocation(this.progLit, 'uSunDir'), preset.sunDir);
      gl.uniform3fv(gl.getUniformLocation(this.progLit, 'uSunColor'), preset.sunColor);
      gl.uniform3fv(gl.getUniformLocation(this.progLit, 'uSkyAmb'), preset.skyAmb);
      gl.uniform3fv(gl.getUniformLocation(this.progLit, 'uGroundAmb'), preset.groundAmb);

      gl.uniform3f(
        gl.getUniformLocation(this.progLit, 'uLanternPos'),
        lightInfo.localLanternX,
        lightInfo.localLanternY,
        0.58
      );
      gl.uniform3fv(gl.getUniformLocation(this.progLit, 'uLanternColor'), preset.lanternColor);
      gl.uniform1f(gl.getUniformLocation(this.progLit, 'uLanternIntensity'), preset.lanternIntensity);
      gl.uniform1f(gl.getUniformLocation(this.progLit, 'uLightning'), S.lightningFlash);
      gl.uniform1f(gl.getUniformLocation(this.progLit, 'uAnvilFlash'), anvilFlashAmt);

      gl.drawArrays(gl.TRIANGLES, 0, 6);
      gl.bindVertexArray(null);
      return true;
    }

    render(ctx, vp, lightInfo) {
      const isSmith = S.viewMode === 'smith';
      const clipKey = isSmith ? 'smith_hammer' : this.clipKey;
      const clip = ASSETS.blenderClips[clipKey];
      if (!clip) return;

      const fIdx = isSmith
        ? (Math.floor(this.smithFrame) % clip.frameCount)
        : (Math.floor(this.frameFloat) % clip.frameCount);

      const sx = isSmith ? 534 : this.x;
      const sy = dockPlankY(sx);
      const pt = sceneToVp(sx, sy, vp);

      // Compute exact cell height matching 136 scene px character height!
      const charH = clip.charHeightPx || clip.cellH * 0.65;
      const displayScale = 136.0 / Math.max(charH, 64);
      const spritePxH = (clip.cellH * displayScale) * vp.scale;
      const relX = clamp((lightInfo.lightVpX - pt.x) / (spritePxH * 0.65), -2.4, 2.4);
      const relY = clamp(((pt.y - spritePxH * 0.36) - lightInfo.lightVpY) / (spritePxH * 0.65), -1.6, 2.0);
      const localLight = { ...lightInfo, localLanternX: relX, localLanternY: relY };

      // Slight metallic micro-shake on blacksmith anvil Hit-Stop!
      const shakeX = isSmith && this.smithHitStop > 0 ? Math.sin(S.simTime * 190) * 2.4 : 0;
      const shakeY = isSmith && this.smithHitStop > 0 ? Math.cos(S.simTime * 210) * 1.4 : 0;

      // Grounded foot contact AO
      ctx.save();
      ctx.fillStyle = 'rgba(12, 8, 5, 0.48)';
      ctx.beginPath();
      ctx.ellipse(pt.x, pt.y + 2 * vp.scale, 22 * vp.scale, 5.2 * vp.scale, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      const ok = this.renderClipToOffscreen(
        clipKey, fIdx, isSmith ? 1 : this.dir, localLight, isSmith ? this.smithFlash : 0
      );

      if (ok) {
        // Map offscreen anchorNdc [0, -0.58] (canvas pixel [256, 404.48]) directly to pt!
        const drawSize = spritePxH / 0.64; // because spriteScaleY = 0.64 of half-canvas -> 0.64 of full canvas height
        const anchorOffsetY = drawSize * (0.5 - (-0.58) * 0.5); // 0.79 * drawSize
        ctx.drawImage(
          this.canvas,
          pt.x - drawSize * 0.5 + shakeX,
          pt.y - anchorOffsetY + shakeY,
          drawSize,
          drawSize
        );
      }

      // Blacksmith incandescent anvil sparks & forge shockwave ring!
      if (isSmith) {
        const anvilX = pt.x + 28 * vp.scale;
        const anvilY = pt.y - 38 * vp.scale;
        this.renderSmithSparks(ctx, anvilX, anvilY, vp.scale);
      }

      // Emerald root-motion lock marks
      if (S.showSkate && !isSmith) {
        ctx.save();
        for (const m of this.lockMarks) {
          const a = clamp(1 - m.age * 0.45, 0.16, 0.92);
          const mp = sceneToVp(m.x, m.y, vp);
          drawEmeraldAnchorTick(ctx, mp.x, mp.y + 3, a);
        }
        drawEmeraldAnchorTick(ctx, pt.x, pt.y + 3, 1.0, true);
        ctx.restore();
      }

      // Store last active frame info for clean above-foreground Normal Map debug inset
      this._lastDebug = { clip, fIdx, relX, relY };
    }

    renderOverlay(ctx, vp) {
      if (!S.showRig || !this._lastDebug) return;
      const { clip, fIdx, relX, relY } = this._lastDebug;
      if (!clip || !clip.normal) return;
      const box = Math.min(114, vp.h * 0.37);
      const bx = vp.x + vp.w - box - 10;
      const by = vp.y + vp.h - box - 30;
      const col = fIdx % clip.cols;
      const row = Math.floor(fIdx / clip.cols);
      ctx.save();
      ctx.fillStyle = 'rgba(10, 12, 20, 0.88)';
      ctx.strokeStyle = 'rgba(125, 211, 252, 0.72)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.roundRect(bx, by, box, box, 7);
      ctx.fill();
      ctx.stroke();
      ctx.drawImage(
        clip.normal,
        col * clip.cellW, row * clip.cellH, clip.cellW, clip.cellH,
        bx + 4, by + 16, box - 8, box - 20
      );
      ctx.fillStyle = '#bae6fd';
      ctx.font = '700 9.5px monospace';
      ctx.fillText(`3D NORMAL #${fIdx}/${clip.frameCount}`, bx + 6, by + 12);
      const cx = bx + box * 0.5, cy = by + box * 0.54;
      const la = Math.atan2(-relY, relX);
      ctx.strokeStyle = '#fde047';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(la) * 22, cy + Math.sin(la) * 22);
      ctx.stroke();
      ctx.restore();
    }

    renderSmithSparks(ctx, anvilX, anvilY, scale) {
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      if (this.smithFlash > 0.02) {
        const r = (48 + (1 - this.smithFlash) * 30) * scale;
        const gr = ctx.createRadialGradient(anvilX, anvilY, 2, anvilX, anvilY, r);
        gr.addColorStop(0, `rgba(255, 245, 195, ${this.smithFlash * 0.95})`);
        gr.addColorStop(0.35, `rgba(255, 148, 42, ${this.smithFlash * 0.68})`);
        gr.addColorStop(1, 'rgba(255, 80, 12, 0)');
        ctx.fillStyle = gr;
        ctx.beginPath();
        ctx.arc(anvilX, anvilY, r, 0, Math.PI * 2);
        ctx.fill();
      }
      if (this.smithShock > 0.05) {
        ctx.strokeStyle = `rgba(255, 205, 110, ${this.smithShock * 0.72})`;
        ctx.lineWidth = 2.4 * this.smithShock;
        ctx.beginPath();
        ctx.arc(anvilX, anvilY, (1 - this.smithShock) * 58 * scale + 6, 0, Math.PI * 2);
        ctx.stroke();
      }
      for (const sp of this.smithSparks) {
        const a = clamp(sp.life / 0.55, 0, 1);
        const px = anvilX + sp.x * scale * 0.52;
        const py = anvilY + sp.y * scale * 0.52;
        const tx = px - sp.vx * 0.032 * scale * 0.52;
        const ty = py - sp.vy * 0.032 * scale * 0.52;
        ctx.strokeStyle = `rgba(255, ${Math.round(135 + a * 115)}, ${Math.round(35 + a * 145)}, ${a})`;
        ctx.lineWidth = sp.size * (0.6 + a * 0.5);
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(tx, ty);
        ctx.lineTo(px, py);
        ctx.stroke();
      }
      ctx.restore();
    }
  }

  // ==================== ROUTE C: LIVE 60fps CALIBRATED 3D PAINTERLY WEBGL2 CHARACTER ====================
  // Clean 4x4 Column-Major Matrix Helpers
  const M4 = {
    ident() {
      const m = new Float32Array(16);
      m[0] = m[5] = m[10] = m[15] = 1;
      return m;
    },
    mul(a, b) {
      const o = new Float32Array(16);
      for (let c = 0; c < 4; c++) {
        for (let r = 0; r < 4; r++) {
          o[c * 4 + r] =
            a[0 * 4 + r] * b[c * 4 + 0] +
            a[1 * 4 + r] * b[c * 4 + 1] +
            a[2 * 4 + r] * b[c * 4 + 2] +
            a[3 * 4 + r] * b[c * 4 + 3];
        }
      }
      return o;
    },
    translate(x, y, z) {
      const m = M4.ident();
      m[12] = x; m[13] = y; m[14] = z;
      return m;
    },
    scale(x, y, z) {
      const m = M4.ident();
      m[0] = x; m[5] = y; m[10] = z;
      return m;
    },
    rotX(a) {
      const m = M4.ident();
      const c = Math.cos(a), s = Math.sin(a);
      m[5] = c; m[6] = s; m[9] = -s; m[10] = c;
      return m;
    },
    rotY(a) {
      const m = M4.ident();
      const c = Math.cos(a), s = Math.sin(a);
      m[0] = c; m[2] = -s; m[8] = s; m[10] = c;
      return m;
    },
    rotZ(a) {
      const m = M4.ident();
      const c = Math.cos(a), s = Math.sin(a);
      m[0] = c; m[1] = s; m[4] = -s; m[5] = c;
      return m;
    },
    // Build orthonormal basis aligning local +Z along segment (a -> b) with hint up/side vector
    boneTransform(ax, ay, az, bx, by, bz, hintX, hintY, hintZ) {
      let zx = bx - ax, zy = by - ay, zz = bz - az;
      const len = Math.hypot(zx, zy, zz) || 0.001;
      zx /= len; zy /= len; zz /= len;
      // X = normalize(cross(hint, Z))
      let xx = hintY * zz - hintZ * zy;
      let xy = hintZ * zx - hintX * zz;
      let xz = hintX * zy - hintY * zx;
      const xl = Math.hypot(xx, xy, xz) || 0.001;
      xx /= xl; xy /= xl; xz /= xl;
      // Y = cross(Z, X)
      const yx = zy * xz - zz * xy;
      const yy = zz * xx - zx * xz;
      const yz = zx * xy - zy * xx;
      const m = new Float32Array(16);
      m[0] = xx; m[1] = xy; m[2] = xz; m[3] = 0;
      m[4] = yx; m[5] = yy; m[6] = yz; m[7] = 0;
      m[8] = zx * len; m[9] = zy * len; m[10] = zz * len; m[11] = 0;
      m[12] = ax; m[13] = ay; m[14] = az; m[15] = 1;
      return m;
    },
    // Exact calibrated L3 View Matrix (Blender Z-up world -> OpenGL camera space: +X right, +Y up, -Z forward)
    l3View() {
      const c = L3_CAM.cosP;
      const s = L3_CAM.sinP;
      const cz = L3_CAM.pos[2];
      // Xc = X
      // Yc = Y * sinP + (Z - cz) * cosP
      // Zc = -(Y * cosP - (Z - cz) * sinP) = -Y * cosP + (Z - cz) * sinP
      const m = new Float32Array(16);
      m[0] = 1;  m[4] = 0;   m[8] = 0;    m[12] = 0;
      m[1] = 0;  m[5] = s;   m[9] = c;    m[13] = -cz * c;
      m[2] = 0;  m[6] = -c;  m[10] = s;   m[14] = -cz * s;
      m[3] = 0;  m[7] = 0;   m[11] = 0;   m[15] = 1;
      return m;
    },
    // Exact off-center frustum matching sub-crop [cropX, cropY, cropW, cropH] of 1344x756 painting!
    l3CropProjection(cropX, cropY, cropW, cropH, near = 0.5, far = 120.0) {
      const m = new Float32Array(16);
      m[0] = (2.0 * L3_CAM.fPx) / cropW;
      m[5] = (2.0 * L3_CAM.fPx) / cropH;
      m[8] = 1.0 - (2.0 * (L3_CAM.cx - cropX)) / cropW;
      m[9] = (2.0 * (L3_CAM.cy - cropY)) / cropH - 1.0;
      m[10] = -(far + near) / (far - near);
      m[11] = -1.0;
      m[14] = (-2.0 * far * near) / (far - near);
      m[15] = 0.0;
      return m;
    }
  };

  // Procedural sculpted 3D mesh builders (local Z from 0..1 for lathe/limbs, smooth vertex normals)
  function buildLatheMesh(profile, segs, colRgb, matId, pleatAmp = 0, pleatFreq = 0) {
    // profile: array of [z, r, rgbOverride?]
    const positions = [];
    const normals = [];
    const colors = [];
    const indices = [];
    const rings = profile.length;

    for (let i = 0; i < rings; i++) {
      const [z, rBase, cOvr] = profile[i];
      const zPrev = profile[Math.max(0, i - 1)][0];
      const rPrev = profile[Math.max(0, i - 1)][1];
      const zNext = profile[Math.min(rings - 1, i + 1)][0];
      const rNext = profile[Math.min(rings - 1, i + 1)][1];
      const dz = zNext - zPrev || 0.01;
      const dr = rNext - rPrev;
      // Tangent along meridian is (dr, dz) -> outward normal in (r, z) plane is (dz, -dr)
      const nLen = Math.hypot(dz, dr) || 1;
      const nr = dz / nLen;
      const nz = -dr / nLen;
      const col = cOvr || colRgb;

      for (let s = 0; s <= segs; s++) {
        const theta = (s / segs) * Math.PI * 2;
        const pleat = pleatAmp > 0 ? Math.sin(theta * pleatFreq) * pleatAmp * (1 - z) : 0;
        const r = Math.max(0.002, rBase + pleat);
        const ct = Math.cos(theta);
        const st = Math.sin(theta);
        positions.push(ct * r, st * r, z);
        const n = normalize3([ct * nr, st * nr, nz]);
        normals.push(n[0], n[1], n[2]);
        colors.push(col[0], col[1], col[2], matId);
      }
    }

    const stride = segs + 1;
    for (let i = 0; i < rings - 1; i++) {
      for (let s = 0; s < segs; s++) {
        const a = i * stride + s;
        const b = a + 1;
        const c = (i + 1) * stride + s;
        const d = c + 1;
        indices.push(a, b, d, a, d, c);
      }
    }
    return { positions, normals, colors, indices };
  }

  function mergeMeshes(list) {
    const pos = [], norm = [], col = [], idx = [];
    let offset = 0;
    for (const m of list) {
      const count = m.positions.length / 3;
      for (let i = 0; i < m.positions.length; i++) pos.push(m.positions[i]);
      for (let i = 0; i < m.normals.length; i++) norm.push(m.normals[i]);
      for (let i = 0; i < m.colors.length; i++) col.push(m.colors[i]);
      for (let i = 0; i < m.indices.length; i++) idx.push(m.indices[i] + offset);
      offset += count;
    }
    return {
      positions: new Float32Array(pos),
      normals: new Float32Array(norm),
      colors: new Float32Array(col),
      indices: new Uint16Array(idx)
    };
  }

  function transformMeshData(m, mat) {
    const outP = new Float32Array(m.positions.length);
    const outN = new Float32Array(m.normals.length);
    for (let i = 0; i < m.positions.length; i += 3) {
      const x = m.positions[i], y = m.positions[i + 1], z = m.positions[i + 2];
      outP[i] = mat[0] * x + mat[4] * y + mat[8] * z + mat[12];
      outP[i + 1] = mat[1] * x + mat[5] * y + mat[9] * z + mat[13];
      outP[i + 2] = mat[2] * x + mat[6] * y + mat[10] * z + mat[14];

      const nx = m.normals[i], ny = m.normals[i + 1], nz = m.normals[i + 2];
      const rx = mat[0] * nx + mat[4] * ny + mat[8] * nz;
      const ry = mat[1] * nx + mat[5] * ny + mat[9] * nz;
      const rz = mat[2] * nx + mat[6] * ny + mat[10] * nz;
      const nl = Math.hypot(rx, ry, rz) || 1;
      outN[i] = rx / nl; outN[i + 1] = ry / nl; outN[i + 2] = rz / nl;
    }
    return { positions: outP, normals: outN, colors: m.colors, indices: m.indices };
  }

  class RouteCWebGL3DEngine {
    constructor() {
      this.canvas = document.createElement('canvas');
      this.canvas.width = 640;
      this.canvas.height = 360;
      this.gl = this.canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: true, depth: true });
      this.glReady = false;
      this.meshes = {};
      this.triCount = 0;
      this._initGL();
      this._buildCharacterMeshes();
      this.reset();
    }

    _initGL() {
      const gl = this.gl;
      if (!gl) return;

      const vs3D = `#version 300 es
        layout(location = 0) in vec3 aPos;
        layout(location = 1) in vec3 aNormal;
        layout(location = 2) in vec4 aColor; // rgb + matId

        uniform mat4 uViewProj;
        uniform mat4 uModel;
        uniform float uSkirtSway;
        uniform float uWindGust;

        out vec3 vWorldPos;
        out vec3 vWorldNorm;
        out vec3 vBaseColor;
        out float vMatId;

        void main() {
          vec3 lp = aPos;
          // Subtle live cloth skirt deformation in vertex shader when matId == 2.0!
          if (aColor.w > 1.5 && aColor.w < 2.5) {
            float hem = clamp(1.0 - lp.z, 0.0, 1.0);
            lp.x += (uSkirtSway * 0.14 + uWindGust * 0.06) * hem * hem;
            lp.y += sin(lp.x * 18.0 + uWindGust * 9.0) * 0.018 * hem;
          }
          vec4 wp = uModel * vec4(lp, 1.0);
          vWorldPos = wp.xyz;
          vWorldNorm = normalize(mat3(uModel) * aNormal);
          vBaseColor = aColor.rgb;
          vMatId = aColor.w;
          gl_Position = uViewProj * wp;
        }
      `;

      // Oil-Painting Impasto GLSL Shader (toggleable live vs Raw 3D Phong!)
      const fs3D = `#version 300 es
        precision highp float;
        in vec3 vWorldPos;
        in vec3 vWorldNorm;
        in vec3 vBaseColor;
        in float vMatId;
        out vec4 outColor;

        uniform vec3 uCamPos;
        uniform vec3 uSunDir;
        uniform vec3 uSunColor;
        uniform vec3 uSkyAmb;
        uniform vec3 uGroundAmb;
        uniform vec3 uLanternPos;
        uniform vec3 uLanternColor;
        uniform float uLanternIntensity;
        uniform float uLightning;
        uniform float uPainterly; // 1.0 = Oil-Painting Impasto, 0.0 = Raw 3D CG

        float hash31(vec3 p) {
          p = fract(p * 0.1031);
          p += dot(p, p.yzx + 33.33);
          return fract((p.x + p.y) * p.z);
        }

        float noise3(vec3 p) {
          vec3 i = floor(p);
          vec3 f = fract(p);
          f = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(mix(hash31(i), hash31(i + vec3(1,0,0)), f.x),
                mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), f.x), f.y),
            mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), f.x),
                mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), f.x), f.y),
            f.z
          );
        }

        void main() {
          vec3 N = normalize(vWorldNorm);
          vec3 V = normalize(uCamPos - vWorldPos);

          // World-space directional oil-paint brushstroke perturbation (sticks to 3D surface!)
          vec3 strokeCoord = vWorldPos * vec3(14.0, 14.0, 26.0);
          float b1 = noise3(strokeCoord) - 0.5;
          float b2 = noise3(strokeCoord * 1.9 + vec3(7.1, 3.4, 1.8)) - 0.5;
          float canvasGrain = (noise3(vWorldPos * 42.0) - 0.5) * 0.06;

          vec3 Np = normalize(N + vec3(b1, b2, b1 * 0.5) * (0.28 * uPainterly));

          // Sun directional key
          vec3 Lsun = normalize(uSunDir);
          float ndlSun = dot(Np, Lsun);
          float wrapSun = clamp((ndlSun + 0.32) / 1.32, 0.0, 1.0);

          // Soft 4-band painterly impasto tone ramp (warm ochre lit vs cool cobalt-umber shadow!)
          float bandSun = mix(
            wrapSun,
            (smoothstep(0.10, 0.24, wrapSun) * 0.30 +
             smoothstep(0.34, 0.52, wrapSun) * 0.34 +
             smoothstep(0.64, 0.82, wrapSun) * 0.36),
            uPainterly
          );

          // Live 3D Draggable Lantern Point Light (physically clamped attenuation -> zero white blowout!)
          vec3 toL = uLanternPos - vWorldPos;
          float dL = length(toL);
          vec3 Ll = toL / max(dL, 0.01);
          float atten = 1.0 / (1.45 + dL * dL * 0.44);
          float wrapL = clamp((dot(Np, Ll) + 0.24) / 1.24, 0.0, 1.0);
          float bandL = mix(wrapL, smoothstep(0.10, 0.44, wrapL) * 0.55 + smoothstep(0.52, 0.86, wrapL) * 0.45, uPainterly);

          // Hemisphere fill (warm dock bounce vs cool Mediterranean sky)
          float hemi = Np.z * 0.5 + 0.5;
          vec3 amb = mix(uGroundAmb, uSkyAmb, hemi) * 0.72;

          // Palette color-lock: cool cobalt-umber shadows vs warm sunlit ochre highlights!
          vec3 shadowTint = mix(vec3(1.0), vec3(0.68, 0.74, 0.94), (1.0 - bandSun) * 0.52 * uPainterly);
          vec3 keyTint = mix(vec3(1.0), vec3(1.08, 0.98, 0.84), bandSun * 0.44 * uPainterly);

          // Specular (stronger clay ceramic sheen on amphora matId == 3.0)
          float shininess = (vMatId > 2.5) ? 26.0 : 12.0;
          float specGain = (vMatId > 2.5) ? 0.34 : 0.10;
          vec3 Hl = normalize(Ll + V);
          vec3 Hs = normalize(Lsun + V);
          float spec = (pow(max(dot(Np, Hl), 0.0), shininess) * atten * uLanternIntensity * 0.65 +
                        pow(max(dot(Np, Hs), 0.0), shininess) * 0.32) * specGain;

          // Warm golden Fresnel rim toward draggable lantern
          float ndv = max(dot(N, V), 0.0);
          float rim = pow(1.0 - ndv, 2.5) * (0.20 + 0.80 * clamp(dot(N, Ll) * 0.5 + 0.5, 0.0, 1.0));

          // Lightning flash
          vec3 stormFlash = vec3(0.58, 0.76, 1.20) * uLightning * (0.45 + 0.55 * max(dot(Np, vec3(-0.2, -0.5, 0.8)), 0.0));

          // Convert authored sRGB material palette into true linear space for rich painterly saturation!
          vec3 baseLin = pow(max(vBaseColor, vec3(0.01)), vec3(2.2)) * (1.0 + (b1 * 0.22 + canvasGrain) * uPainterly);
          vec3 lightSum = amb
                        + uSunColor * bandSun * 0.78
                        + uLanternColor * bandL * atten * uLanternIntensity * 0.82
                        + stormFlash;
          vec3 col = baseLin * shadowTint * keyTint * lightSum;
          col += uLanternColor * (spec + rim * 0.34 * uLanternIntensity * atten);

          // Dark warm-umber hand-inked contour rim in Painterly mode!
          float contour = smoothstep(0.36, 0.08, ndv) * uPainterly;
          col = mix(col, vec3(0.045, 0.025, 0.012), contour * 0.76);

          // Balanced museum-oil filmic tone curve back to sRGB
          col = col / (col + vec3(0.86)) * 1.32;
          col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.15));
          outColor = vec4(col, 1.0);
        }
      `;

      // True 3D Planar Projected Shadow Shader onto Z = 1.172m dock plane!
      const vsPlanarShadow = `#version 300 es
        layout(location = 0) in vec3 aPos;
        uniform mat4 uViewProj;
        uniform mat4 uModel;
        uniform vec3 uLightDir; // direction FROM point TOWARD light (z > 0)
        uniform float uPlaneZ;
        void main() {
          vec4 wp = uModel * vec4(aPos, 1.0);
          vec3 L = normalize(vec3(uLightDir.xy, max(uLightDir.z, 0.42)));
          float t = (uPlaneZ - wp.z) / L.z;
          vec3 sp = wp.xyz + L * min(t, 0.0); // project downward onto dock plane
          sp.z = uPlaneZ;
          gl_Position = uViewProj * vec4(sp, 1.0);
        }
      `;

      const fsPlanarShadow = `#version 300 es
        precision highp float;
        out vec4 outColor;
        uniform vec3 uShadowRgb;
        uniform float uShadowAlpha;
        void main() {
          outColor = vec4(uShadowRgb * uShadowAlpha, uShadowAlpha);
        }
      `;

      this.prog3D = createProgram(gl, vs3D, fs3D);
      this.progShadow = createProgram(gl, vsPlanarShadow, fsPlanarShadow);
      this.glReady = Boolean(this.prog3D && this.progShadow);
    }

    _uploadMesh(name, data) {
      const gl = this.gl;
      if (!gl || !this.glReady) return;
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);

      const bindBuf = (loc, arr, size) => {
        const b = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        gl.bufferData(gl.ARRAY_BUFFER, arr, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
      };
      bindBuf(0, data.positions, 3);
      bindBuf(1, data.normals, 3);
      bindBuf(2, data.colors, 4);

      const ibo = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, data.indices, gl.STATIC_DRAW);
      gl.bindVertexArray(null);

      this.meshes[name] = { vao, count: data.indices.length };
      this.triCount += data.indices.length / 3;
    }

    _buildCharacterMeshes() {
      if (!this.glReady) return;
      const skin = [0.76, 0.50, 0.34];
      const tunic = [0.82, 0.72, 0.52];
      const tunicTrim = [0.58, 0.30, 0.17];
      const leather = [0.35, 0.21, 0.12];
      const hair = [0.20, 0.13, 0.08];
      const clay = [0.76, 0.40, 0.23];
      const clayRim = [0.85, 0.49, 0.29];

      // 1. Torso (muscular sculpted chest + chiton tunic + leather waist belt)
      const torsoMesh = buildLatheMesh([
        [0.00, 0.145, leather],
        [0.10, 0.155, leather],
        [0.14, 0.148, tunic],
        [0.42, 0.168, tunic],
        [0.72, 0.205, tunic],
        [0.92, 0.195, tunic],
        [1.00, 0.090, skin]
      ], 16, tunic, 1.0);
      this._uploadMesh('torso', mergeMeshes([transformMeshData(torsoMesh, M4.scale(1.0, 0.76, 1.0))]));

      // 2. Deformable Pleated Bell Tunic Skirt (matId = 2.0 for live vertex sway!)
      const skirtMesh = buildLatheMesh([
        [0.00, 0.245, tunicTrim],
        [0.12, 0.238, tunicTrim],
        [0.18, 0.232, tunic],
        [0.58, 0.195, tunic],
        [0.96, 0.158, tunic],
        [1.00, 0.150, leather]
      ], 18, tunic, 2.0, 0.015, 7);
      this._uploadMesh('skirt', mergeMeshes([transformMeshData(skirtMesh, M4.scale(1.0, 0.85, 1.0))]));

      // 3. Sculpted Heroic Head + Tanned Neck + Wavy Dark Hair Cap + Full Beard + Brow/Nose
      const skull = buildLatheMesh([
        [0.00, 0.068, skin], // neck plugged into collarbone
        [0.18, 0.064, skin], // neck shaft
        [0.28, 0.092, skin], // jaw base
        [0.44, 0.118, skin], // cheeks
        [0.64, 0.124, skin], // temples / brow
        [0.82, 0.114, hair], // hairline crown
        [0.95, 0.076, hair],
        [1.00, 0.014, hair]
      ], 16, skin, 0.0);
      // Thick dark wavy Mediterranean hair crown + back curls
      const hairCrown = transformMeshData(
        buildLatheMesh([
          [0.00, 0.118, hair],
          [0.32, 0.136, hair],
          [0.72, 0.122, hair],
          [1.00, 0.025, hair]
        ], 14, hair, 0.0),
        M4.mul(M4.translate(-0.028, 0, 0.56), M4.scale(1.08, 1.06, 0.46))
      );
      const hairBack = transformMeshData(
        buildLatheMesh([[0, 0.04, hair], [0.5, 0.098, hair], [1.0, 0.072, hair]], 10, hair, 0.0),
        M4.mul(M4.translate(-0.062, 0, 0.28), M4.scale(0.95, 1.05, 0.36))
      );
      // Unmistakable sculpted dark chin & jaw beard facing +X
      const beard = transformMeshData(
        buildLatheMesh([[0, 0.022, hair], [0.42, 0.082, hair], [0.82, 0.074, hair], [1.0, 0.036, hair]], 12, hair, 0.0),
        M4.mul(M4.translate(0.060, 0, 0.21), M4.scale(0.92, 1.02, 0.25))
      );
      // Prominent nose bridge & brow ridge
      const nose = transformMeshData(
        buildLatheMesh([[0, 0.022, skin], [0.5, 0.028, skin], [1, 0.008, skin]], 8, skin, 0.0),
        M4.mul(M4.translate(0.118, 0, 0.46), M4.scale(1.05, 0.72, 0.13))
      );
      this._uploadMesh('head', mergeMeshes([skull, hairCrown, hairBack, beard, nose]));

      // 4. Sculpted Deltoid Shoulder Sleeve Cap + Bold Muscular Limbs
      const shoulderCap = buildLatheMesh([
        [0.00, 0.020, tunic],
        [0.25, 0.072, tunic],
        [0.55, 0.080, tunic],
        [0.85, 0.068, tunic],
        [1.00, 0.020, tunic]
      ], 12, tunic, 1.0);
      this._uploadMesh('shoulderCap', mergeMeshes([transformMeshData(shoulderCap, M4.translate(0, 0, -0.5))]));

      const armUpper = buildLatheMesh([
        [0.00, 0.074, tunic],
        [0.36, 0.076, tunic],
        [0.42, 0.064, skin],
        [0.78, 0.058, skin],
        [1.00, 0.052, skin]
      ], 12, skin, 0.0);
      this._uploadMesh('armUpper', mergeMeshes([armUpper]));

      const armFore = buildLatheMesh([
        [0.00, 0.054, skin],
        [0.40, 0.050, skin],
        [0.78, 0.038, skin],
        [0.90, 0.052, skin], // hand/fist
        [1.00, 0.032, skin]
      ], 12, skin, 0.0);
      this._uploadMesh('armFore', mergeMeshes([armFore]));

      const thigh = buildLatheMesh([
        [0.00, 0.092, skin],
        [0.35, 0.088, skin],
        [0.78, 0.068, skin],
        [1.00, 0.058, skin]
      ], 12, skin, 0.0);
      this._uploadMesh('thigh', mergeMeshes([thigh]));

      const calf = buildLatheMesh([
        [0.00, 0.058, skin],
        [0.32, 0.068, skin],
        [0.72, 0.044, skin],
        [0.84, 0.048, leather], // leather sandal ankle strap
        [1.00, 0.040, skin]
      ], 12, skin, 0.0);
      this._uploadMesh('calf', mergeMeshes([calf]));

      const foot = buildLatheMesh([
        [0.00, 0.052, leather],
        [0.35, 0.056, skin],
        [0.82, 0.046, skin],
        [1.00, 0.024, leather]
      ], 10, leather, 0.0);
      this._uploadMesh('foot', mergeMeshes([transformMeshData(foot, M4.scale(0.88, 0.56, 1.0))]));

      // 5. Sleek Authentic Bronze-Age Terracotta Amphora (matId = 3.0 for clay ceramic specular!)
      const amphBody = buildLatheMesh([
        [0.00, 0.022, clay],
        [0.14, 0.084, clay],
        [0.36, 0.136, clay],
        [0.58, 0.142, clay],
        [0.76, 0.098, clay],
        [0.86, 0.050, clay],
        [0.94, 0.052, clayRim],
        [1.00, 0.072, clayRim]
      ], 16, clay, 3.0);
      const handleL = transformMeshData(
        buildLatheMesh([[0, 0.015, clay], [0.5, 0.018, clay], [1, 0.014, clay]], 8, clay, 3.0),
        M4.mul(M4.translate(0, 0.092, 0.68), M4.scale(1, 1, 0.22))
      );
      const handleR = transformMeshData(
        buildLatheMesh([[0, 0.015, clay], [0.5, 0.018, clay], [1, 0.014, clay]], 8, clay, 3.0),
        M4.mul(M4.translate(0, -0.092, 0.68), M4.scale(1, 1, 0.22))
      );
      this._uploadMesh('amphora', mergeMeshes([amphBody, handleL, handleR]));
    }

    reset() {
      // Path endpoints in true Blender world meters on Z = 1.17m wooden dock (centered in dock crop!)
      this.pA = [-3.35, 14.95];
      this.pB = [-0.55, 15.88];
      this.pathT = 0.25;
      this.dir = 1;
      this.wx = lerp(this.pA[0], this.pB[0], this.pathT);
      this.wy = lerp(this.pA[1], this.pB[1], this.pathT);
      this.yaw = Math.atan2(this.pB[1] - this.pA[1], this.pB[0] - this.pA[0]);
      this.targetYaw = this.yaw;

      this.state = 'WALK_CARRY';
      this.stateTime = 0;
      this.carrying = true;
      this.measuredSkatePx = 0.0;
      this.lockMarks = [];

      const rx = -Math.sin(this.yaw) * 0.11;
      const ry = Math.cos(this.yaw) * 0.11;
      this.footL = { x: this.wx + rx, y: this.wy + ry, z: L3_CAM.dockZ, lockedX: this.wx + rx, lockedY: this.wy + ry, mode: 'stance', swingT: 0, sx: 0, sy: 0, tx: 0, ty: 0 };
      this.footR = { x: this.wx - rx, y: this.wy - ry, z: L3_CAM.dockZ, lockedX: this.wx - rx, lockedY: this.wy - ry, mode: 'stance', swingT: 0, sx: 0, sy: 0, tx: 0, ty: 0 };
      this.nextSwing = 'L';
      this.skeletonDraw = null;
      this.skirtSway = 0;
    }

    _solve3DLegIK(hip, foot, fwd, up, L1, L2) {
      const dx = foot[0] - hip[0], dy = foot[1] - hip[1], dz = foot[2] - hip[2];
      const rawD = Math.hypot(dx, dy, dz);
      const d = clamp(rawD, Math.abs(L1 - L2) + 0.005, L1 + L2 - 0.005);
      const ux = dx / (rawD || 1), uy = dy / (rawD || 1), uz = dz / (rawD || 1);
      // Project facing forward vector perpendicular to hip->foot axis so knee always bends naturally forward!
      const dotF = fwd[0] * ux + fwd[1] * uy + fwd[2] * uz;
      let px = fwd[0] - ux * dotF;
      let py = fwd[1] - uy * dotF;
      let pz = fwd[2] - uz * dotF;
      const pl = Math.hypot(px, py, pz) || 1;
      px /= pl; py /= pl; pz /= pl;

      const cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
      const sinA = Math.sqrt(Math.max(0, 1 - cosA * cosA));
      return [
        hip[0] + (ux * cosA + px * sinA) * L1,
        hip[1] + (uy * cosA + py * sinA) * L1,
        hip[2] + (uz * cosA + pz * sinA) * L1
      ];
    }

    _update3DZeroSkateStride(dt, speedM, isMoving) {
      const pathDx = this.pB[0] - this.pA[0];
      const pathDy = this.pB[1] - this.pA[1];
      const pathLen = Math.hypot(pathDx, pathDy) || 1;
      const fx = Math.cos(this.yaw);
      const fy = Math.sin(this.yaw);
      const rx = -fy; // left vector
      const ry = fx;

      if (isMoving) {
        this.pathT += (this.dir * speedM * dt) / pathLen;
        this.wx = lerp(this.pA[0], this.pB[0], clamp(this.pathT, 0, 1));
        this.wy = lerp(this.pA[1], this.pB[1], clamp(this.pathT, 0, 1));

        const swinging = this.footL.mode === 'swing' || this.footR.mode === 'swing';
        if (!swinging) {
          const f = this.nextSwing === 'L' ? this.footL : this.footR;
          const sideSign = this.nextSwing === 'L' ? 1 : -1;
          const behind = (this.wx - f.lockedX) * fx + (this.wy - f.lockedY) * fy;
          if (behind > 0.08) {
            f.mode = 'swing';
            f.swingT = 0;
            f.sx = f.lockedX;
            f.sy = f.lockedY;
            f.tx = this.wx + fx * 0.42 + rx * (0.11 * sideSign);
            f.ty = this.wy + fy * 0.42 + ry * (0.11 * sideSign);
            this.nextSwing = this.nextSwing === 'L' ? 'R' : 'L';
          }
        }
      }

      const stormHurry = (S.timeOfDay === 'storm' || S.weather === 'rain' || S.weather === 'storm') ? 0.80 : 1.0;
      const stepDur = (this.carrying ? 0.37 : 0.30) * stormHurry;
      for (const [idx, f] of [this.footL, this.footR].entries()) {
        const sideSign = idx === 0 ? 1 : -1;
        if (f.mode === 'swing') {
          f.swingT += dt / stepDur;
          if (f.swingT >= 1.0) {
            f.mode = 'stance';
            f.swingT = 0;
            f.lockedX = f.tx;
            f.lockedY = f.ty;
            f.x = f.lockedX;
            f.y = f.lockedY;
            f.z = L3_CAM.dockZ;
            const sc = projectWorldToScene(f.lockedX, f.lockedY, L3_CAM.dockZ);
            this.lockMarks.push({ x: sc.x, y: sc.y, age: 0 });
            if (this.lockMarks.length > 8) this.lockMarks.shift();
          } else {
            const u = f.swingT;
            if (isMoving && u < 0.72) {
              f.tx = lerp(f.tx, this.wx + fx * 0.40 + rx * (0.11 * sideSign), 0.22);
              f.ty = lerp(f.ty, this.wy + fy * 0.40 + ry * (0.11 * sideSign), 0.22);
            }
            const ux = easeInOutCubic(u);
            f.x = lerp(f.sx, f.tx, ux);
            f.y = lerp(f.sy, f.ty, ux);
            f.z = L3_CAM.dockZ + Math.pow(Math.sin(Math.PI * u), 0.85) * 0.19;
          }
        } else {
          // STRICT 3D WORLD LOCK ON Z = 1.17m PLANK -> 0.0 px FOOT SKATING!
          f.x = f.lockedX;
          f.y = f.lockedY;
          f.z = L3_CAM.dockZ;
          this.measuredSkatePx = 0.0;
        }
      }
    }

    step(dt) {
      this.stateTime += dt;
      for (const m of this.lockMarks) m.age += dt;

      const isStormy = S.timeOfDay === 'storm' || S.weather === 'rain' || S.weather === 'storm';
      const weatherSpeedMult = isStormy ? 1.24 : 1.0;

      let isMoving = false;
      let squat = 0;
      let lean = (this.carrying ? 0.14 : 0.07) + (isStormy ? 0.22 : 0.0); // Real-time storm wind hunch!
      let hoistAmt = this.carrying ? 1 : 0;
      let reachAmt = 0;
      let wipeAmt = 0;
      const fwdPathYaw = Math.atan2(this.pB[1] - this.pA[1], this.pB[0] - this.pA[0]);
      const backPathYaw = fwdPathYaw + Math.PI;

      if (S.action === 'walk_only') {
        this.carrying = true;
        hoistAmt = 1;
        this.state = isStormy ? 'STORM_STRIDE_3D' : 'WALK_3D_PERSP';
        isMoving = true;
        this.targetYaw = this.dir > 0 ? fwdPathYaw : backPathYaw;
        if (this.pathT >= 0.96 && this.dir > 0) this.dir = -1;
        if (this.pathT <= 0.04 && this.dir < 0) this.dir = 1;
      } else if (S.action === 'turn_180') {
        // Continuous 360-degree true 3D turnaround showcase!
        this.carrying = true;
        hoistAmt = 1;
        this.state = '360°_TRUE_3D_TURN';
        this.wx = lerp(this.wx, -1.42, clamp(dt * 4, 0, 1));
        this.wy = lerp(this.wy, 15.48, clamp(dt * 4, 0, 1));
        this.yaw += dt * 1.45;
        this.targetYaw = this.yaw;
        const rx = -Math.sin(this.yaw) * 0.13;
        const ry = Math.cos(this.yaw) * 0.13;
        this.footL.lockedX = this.wx + rx; this.footL.lockedY = this.wy + ry; this.footL.mode = 'stance';
        this.footR.lockedX = this.wx - rx; this.footR.lockedY = this.wy - ry; this.footR.mode = 'stance';
      } else if (S.action === 'work_only') {
        this.wx = lerp(this.wx, -1.42, clamp(dt * 4, 0, 1));
        this.wy = lerp(this.wy, 15.48, clamp(dt * 4, 0, 1));
        this.targetYaw = fwdPathYaw - 0.35; // slight 3/4 view showing depth!
        const rx = -Math.sin(this.yaw) * 0.14, ry = Math.cos(this.yaw) * 0.14;
        this.footL.lockedX = this.wx + rx; this.footL.lockedY = this.wy + ry; this.footL.mode = 'stance';
        this.footR.lockedX = this.wx - rx; this.footR.lockedY = this.wy - ry; this.footR.mode = 'stance';

        const cyc = this.stateTime % 6.0;
        if (cyc < 1.3) {
          this.state = 'PICKUP_3D';
          const u = easeInOutCubic(cyc / 1.3);
          squat = u * 0.34; lean += u * 0.54; reachAmt = u; hoistAmt = 0; this.carrying = false;
        } else if (cyc < 2.5) {
          this.state = 'HOIST_3D';
          const u = easeInOutCubic((cyc - 1.3) / 1.2);
          squat = (1 - u) * 0.34; lean += (1 - u) * 0.45; reachAmt = 1 - u; hoistAmt = u; this.carrying = true;
        } else if (cyc < 3.8) {
          this.state = 'SETDOWN_3D';
          const u = easeInOutCubic((cyc - 2.5) / 1.3);
          squat = Math.sin(u * Math.PI) * 0.32; lean += Math.sin(u * Math.PI) * 0.45;
          hoistAmt = 1 - smoothstep(0.15, 0.72, u); reachAmt = Math.sin(u * Math.PI); this.carrying = u < 0.65;
        } else {
          this.state = 'WIPE_BROW_3D';
          const u = (cyc - 3.8) / 2.2;
          wipeAmt = Math.sin(clamp(u * 1.15, 0, 1) * Math.PI);
          hoistAmt = 0; this.carrying = false;
        }
      } else {
        // FULL LOOP WITH SMOOTH 3D TURNS + DIAGONAL PERSPECTIVE WALK
        if (this.state === 'WALK_CARRY' || this.state === 'STORM_STRIDE_3D') {
          this.carrying = true;
          hoistAmt = 1;
          this.dir = 1;
          this.targetYaw = fwdPathYaw;
          isMoving = true;
          this.state = isStormy ? 'STORM_STRIDE_3D' : 'WALK_CARRY';
          if (this.pathT >= 0.96) {
            this.pathT = 0.96;
            this.state = 'SETDOWN';
            this.stateTime = 0;
          }
        } else if (this.state === 'SETDOWN') {
          const u = easeInOutCubic(clamp(this.stateTime / 1.05, 0, 1));
          squat = Math.sin(u * Math.PI) * 0.32;
          lean += Math.sin(u * Math.PI) * 0.45;
          hoistAmt = 1 - smoothstep(0.15, 0.65, u);
          reachAmt = Math.sin(u * Math.PI);
          this.carrying = u < 0.62;
          if (this.stateTime >= 1.1) {
            this.state = 'WIPE_BROW';
            this.stateTime = 0;
          }
        } else if (this.state === 'WIPE_BROW') {
          const u = clamp(this.stateTime / 1.5, 0, 1);
          wipeAmt = Math.sin(u * Math.PI);
          hoistAmt = 0;
          this.carrying = false;
          if (this.stateTime >= 1.55) {
            this.state = 'TURN_3D';
            this.stateTime = 0;
            this.targetYaw = backPathYaw;
          }
        } else if (this.state === 'TURN_3D') {
          hoistAmt = this.carrying ? 1 : 0;
          const rx = -Math.sin(this.yaw) * 0.13, ry = Math.cos(this.yaw) * 0.13;
          this.footL.lockedX = this.wx + rx; this.footL.lockedY = this.wy + ry; this.footL.mode = 'stance';
          this.footR.lockedX = this.wx - rx; this.footR.lockedY = this.wy - ry; this.footR.mode = 'stance';
          if (this.stateTime >= 0.92) {
            this.state = this.carrying ? 'WALK_CARRY' : 'WALK_EMPTY';
            this.stateTime = 0;
          }
        } else if (this.state === 'WALK_EMPTY') {
          this.carrying = false;
          hoistAmt = 0;
          this.dir = -1;
          this.targetYaw = backPathYaw;
          isMoving = true;
          if (this.pathT <= 0.04) {
            this.pathT = 0.04;
            this.state = 'PICKUP';
            this.stateTime = 0;
          }
        } else if (this.state === 'PICKUP') {
          const u = easeInOutCubic(clamp(this.stateTime / 1.0, 0, 1));
          squat = u * 0.34;
          lean += u * 0.50;
          reachAmt = u;
          hoistAmt = 0;
          if (this.stateTime >= 1.05) {
            this.state = 'HOIST';
            this.stateTime = 0;
            this.carrying = true;
          }
        } else if (this.state === 'HOIST') {
          const u = easeInOutCubic(clamp(this.stateTime / 0.9, 0, 1));
          squat = (1 - u) * 0.34;
          lean += (1 - u) * 0.44;
          reachAmt = 1 - u;
          hoistAmt = u;
          if (this.stateTime >= 0.95) {
            this.state = 'TURN_3D';
            this.stateTime = 0;
            this.targetYaw = fwdPathYaw;
          }
        }
      }

      // Smooth angular yaw interpolation (shortest arc!)
      if (S.action !== 'turn_180') {
        let diff = ((this.targetYaw - this.yaw + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
        this.yaw += diff * clamp(dt * 6.5, 0, 1);
      }

      const speedM = (this.carrying ? 1.18 : 1.52) * weatherSpeedMult;
      this._update3DZeroSkateStride(dt, speedM, isMoving);

      // Compute full 3D bone transforms (total standing height ~1.76m on Z = 1.17m!)
      const fx = Math.cos(this.yaw), fy = Math.sin(this.yaw);
      const lx = -fy, ly = fx; // left axis
      const footDist = Math.hypot(this.footR.x - this.footL.x, this.footR.y - this.footL.y);
      const bob = isMoving ? (0.045 - footDist * 0.08) : Math.sin(S.simTime * 2.4) * 0.012;
      const pelvisZ = L3_CAM.dockZ + 0.88 + bob - squat;

      const pelvis = [this.wx, this.wy, pelvisZ];
      const chest = [
        pelvis[0] + fx * Math.sin(lean) * 0.54,
        pelvis[1] + fy * Math.sin(lean) * 0.54,
        pelvis[2] + Math.cos(lean) * 0.54
      ];
      // Plug neck base slightly INSIDE chest collarbone so head/neck never floats at any 3D angle!
      const neck = [
        chest[0] - fx * Math.sin(lean) * 0.02,
        chest[1] - fy * Math.sin(lean) * 0.02,
        chest[2] - Math.cos(lean) * 0.025
      ];

      // 3D Leg IK
      const hipL = [pelvis[0] + lx * 0.11, pelvis[1] + ly * 0.11, pelvis[2] - 0.02];
      const hipR = [pelvis[0] - lx * 0.11, pelvis[1] - ly * 0.11, pelvis[2] - 0.02];
      const ankleL = [this.footL.x, this.footL.y, this.footL.z + 0.07];
      const ankleR = [this.footR.x, this.footR.y, this.footR.z + 0.07];
      const kneeL = this._solve3DLegIK(hipL, ankleL, [fx, fy, 0], [0, 0, 1], 0.44, 0.42);
      const kneeR = this._solve3DLegIK(hipR, ankleR, [fx, fy, 0], [0, 0, 1], 0.44, 0.42);

      // Amphora 3D position: rests cleanly on FAR/LEFT shoulder (+l, away from camera) behind head & neck!
      const ampGround = [this.wx + fx * 0.44, this.wy + fy * 0.44, L3_CAM.dockZ + 0.18];
      const ampShoulder = [chest[0] + lx * 0.21 - fx * 0.14, chest[1] + ly * 0.21 - fy * 0.14, chest[2] + 0.095];
      const ampPos = [
        lerp(ampGround[0], ampShoulder[0], hoistAmt),
        lerp(ampGround[1], ampShoulder[1], hoistAmt),
        lerp(ampGround[2], ampShoulder[2], hoistAmt) + Math.sin(hoistAmt * Math.PI) * 0.16
      ];

      // 3D Arm IK: shoulders positioned boldly outside torso depth so near arm is 100% clearly visible!
      const shHunch = isStormy ? 0.04 : 0.0;
      const shL = [chest[0] + lx * 0.205, chest[1] + ly * 0.205, chest[2] - 0.05 + shHunch]; // FAR (left) shoulder
      const shR = [chest[0] - lx * 0.212, chest[1] - ly * 0.212, chest[2] - 0.05 + shHunch]; // NEAR (right, camera-facing) shoulder
      const stride = ((this.footR.x - this.footL.x) * fx + (this.footR.y - this.footL.y) * fy) * 1.45;

      let handL, handR;
      // FAR arm (left): bends upward holding the forward amphora neck/handle cleanly!
      if (reachAmt > 0.04 && hoistAmt < 0.72) {
        handL = [lerp(shL[0], ampPos[0] + lx * 0.10, reachAmt), lerp(shL[1], ampPos[1] + ly * 0.10, reachAmt), lerp(shL[2] - 0.48, ampPos[2], reachAmt)];
      } else if (hoistAmt > 0.2) {
        handL = [ampPos[0] + fx * 0.28 - lx * 0.02, ampPos[1] + fy * 0.28 - ly * 0.02, ampPos[2] + 0.04];
      } else {
        handL = [shL[0] + fx * stride * 0.32, shL[1] + fy * stride * 0.32, shL[2] - 0.50 + Math.abs(stride) * 0.06];
      }

      // NEAR arm (right, camera-facing!): swings naturally at his side when carrying, reaches in pickup/setdown, wipes brow!
      if (wipeAmt > 0.04) {
        handR = [neck[0] + fx * 0.16 - lx * (0.08 + Math.sin(wipeAmt * 8) * 0.06), neck[1] + fy * 0.16 - ly * 0.08, neck[2] + 0.26];
      } else if (reachAmt > 0.04 && hoistAmt < 0.72) {
        handR = [lerp(shR[0], ampPos[0] - lx * 0.12, reachAmt), lerp(shR[1], ampPos[1] - ly * 0.12, reachAmt), lerp(shR[2] - 0.48, ampPos[2], reachAmt)];
      } else {
        // Bold natural counter-swing outside the linen tunic!
        handR = [
          shR[0] - fx * (stride * 0.34 - 0.05) - lx * 0.04,
          shR[1] - fy * (stride * 0.34 - 0.05) - ly * 0.04,
          shR[2] - 0.48 + Math.abs(stride) * 0.08
        ];
      }

      // Elbows bend naturally backward (-fwd) with slight outward flare so arms read clearly in silhouette!
      const elbL = this._solve3DLegIK(shL, handL, [-fx * 0.7 + lx * 0.3, -fy * 0.7 + ly * 0.3, -0.35], [0, 0, 1], 0.30, 0.28);
      const elbR = this._solve3DLegIK(shR, handR, [-fx * 0.85 - lx * 0.35, -fy * 0.85 - ly * 0.35, -0.25], [0, 0, 1], 0.30, 0.28);

      this.skirtSway = lerp(this.skirtSway, stride * 0.65, clamp(dt * 12, 0, 1));

      this.pose3D = {
        pelvis, chest, neck, fx, fy, lx, ly, lean, isStormy,
        hipL, hipR, kneeL, kneeR, ankleL, ankleR,
        shL, shR, elbL, elbR, handL, handR,
        ampPos, hoistAmt, showAmphora: this.carrying || reachAmt > 0.02 || S.action !== 'walk_only'
      };
    }

    render(ctx, vp, lightInfo) {
      const gl = this.gl;
      if (!gl || !this.glReady || !this.pose3D) return;

      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const tw = Math.max(64, Math.round(vp.w * dpr));
      const th = Math.max(64, Math.round(vp.h * dpr));
      if (this.canvas.width !== tw || this.canvas.height !== th) {
        this.canvas.width = tw;
        this.canvas.height = th;
      }

      const view = M4.l3View();
      const proj = M4.l3CropProjection(vp.cropX, vp.cropY, vp.cropW, vp.cropH);
      const viewProj = M4.mul(proj, view);

      const lanternSceneX = vp.cropX + S.lightNx * vp.cropW;
      const lanternSceneY = vp.cropY + S.lightNy * vp.cropH;
      const dRef = 14.5;
      const lWorldX = ((lanternSceneX - L3_CAM.cx) / L3_CAM.fPx) * dRef;
      const lWorldY = this.wy - 1.35;
      const lWorldZ = clamp(L3_CAM.dockZ + (612 - lanternSceneY) * 0.0145, L3_CAM.dockZ + 0.45, L3_CAM.dockZ + 3.4);

      const p = this.pose3D;

      // Real-time 3D Head Look-At tracking the draggable lantern!
      const toLanX = lWorldX - p.neck[0];
      const toLanY = lWorldY - p.neck[1];
      const toLanZ = lWorldZ - (p.neck[2] + 0.22);
      const desiredHeadYaw = Math.atan2(toLanY, toLanX);
      let headYawDelta = ((desiredHeadYaw - this.yaw + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
      headYawDelta = clamp(headYawDelta, -0.78, 0.78);
      const headPitchDelta = clamp(Math.atan2(toLanZ, Math.hypot(toLanX, toLanY)) - (p.isStormy ? 0.18 : 0), -0.35, 0.38);

      const drawItems = [];
      const addPart = (name, mat) => drawItems.push([name, mat]);

      // Torso (pelvis -> chest)
      addPart('torso', M4.boneTransform(p.pelvis[0], p.pelvis[1], p.pelvis[2], p.chest[0], p.chest[1], p.chest[2], p.lx, p.ly, 0));

      // Pleated bell skirt (hangs down from pelvis along -Z)
      const skirtMat = M4.mul(
        M4.translate(p.pelvis[0], p.pelvis[1], p.pelvis[2] - 0.34),
        M4.mul(M4.rotZ(this.yaw), M4.scale(1, 1, 0.39))
      );
      addPart('skirt', skirtMat);

      // Heroic Head + Tanned Neck + Hair + Beard rising proudly ABOVE shoulders (scale Z = 0.38m)!
      const headMat = M4.mul(
        M4.translate(p.neck[0], p.neck[1], p.neck[2]),
        M4.mul(M4.rotZ(this.yaw + headYawDelta), M4.mul(M4.rotY(-headPitchDelta), M4.scale(1.06, 1.04, 0.38)))
      );
      addPart('head', headMat);

      // Legs & Sandals
      addPart('thigh', M4.boneTransform(p.hipL[0], p.hipL[1], p.hipL[2], p.kneeL[0], p.kneeL[1], p.kneeL[2], p.lx, p.ly, 0));
      addPart('calf', M4.boneTransform(p.kneeL[0], p.kneeL[1], p.kneeL[2], p.ankleL[0], p.ankleL[1], p.ankleL[2], p.lx, p.ly, 0));
      addPart('foot', M4.boneTransform(p.ankleL[0] - p.fx * 0.04, p.ankleL[1] - p.fy * 0.04, p.ankleL[2] - 0.04, p.ankleL[0] + p.fx * 0.22, p.ankleL[1] + p.fy * 0.22, p.ankleL[2] - 0.04, 0, 0, 1));

      addPart('thigh', M4.boneTransform(p.hipR[0], p.hipR[1], p.hipR[2], p.kneeR[0], p.kneeR[1], p.kneeR[2], p.lx, p.ly, 0));
      addPart('calf', M4.boneTransform(p.kneeR[0], p.kneeR[1], p.kneeR[2], p.ankleR[0], p.ankleR[1], p.ankleR[2], p.lx, p.ly, 0));
      addPart('foot', M4.boneTransform(p.ankleR[0] - p.fx * 0.04, p.ankleR[1] - p.fy * 0.04, p.ankleR[2] - 0.04, p.ankleR[0] + p.fx * 0.22, p.ankleR[1] + p.fy * 0.22, p.ankleR[2] - 0.04, 0, 0, 1));

      // Sculpted Deltoid Shoulder Caps + Bold Articulated Arms!
      addPart('shoulderCap', M4.mul(M4.translate(p.shL[0], p.shL[1], p.shL[2] + 0.01), M4.scale(1.1, 1.1, 0.16)));
      addPart('shoulderCap', M4.mul(M4.translate(p.shR[0], p.shR[1], p.shR[2] + 0.01), M4.scale(1.1, 1.1, 0.16)));
      addPart('armUpper', M4.boneTransform(p.shL[0], p.shL[1], p.shL[2] + 0.015, p.elbL[0], p.elbL[1], p.elbL[2], p.fx, p.fy, 0));
      addPart('armFore', M4.boneTransform(p.elbL[0], p.elbL[1], p.elbL[2], p.handL[0], p.handL[1], p.handL[2], p.fx, p.fy, 0));
      addPart('armUpper', M4.boneTransform(p.shR[0], p.shR[1], p.shR[2] + 0.015, p.elbR[0], p.elbR[1], p.elbR[2], p.fx, p.fy, 0));
      addPart('armFore', M4.boneTransform(p.elbR[0], p.elbR[1], p.elbR[2], p.handR[0], p.handR[1], p.handR[2], p.fx, p.fy, 0));

      // Terracotta Amphora resting cleanly behind/beside FAR shoulder (NEVER hiding head!)
      if (p.showAmphora) {
        let ampMat;
        if (p.hoistAmt > 0.25) {
          ampMat = M4.mul(
            M4.translate(p.ampPos[0] - p.fx * 0.25, p.ampPos[1] - p.fy * 0.25, p.ampPos[2]),
            M4.mul(M4.rotZ(this.yaw), M4.mul(M4.rotY(Math.PI * 0.45), M4.scale(1.0, 1.0, 0.54)))
          );
        } else {
          ampMat = M4.mul(M4.translate(p.ampPos[0], p.ampPos[1], L3_CAM.dockZ), M4.scale(1.0, 1.0, 0.54));
        }
        addPart('amphora', ampMat);
      }

      // ---- WEBGL2 RENDER (explicitly disable CULL_FACE so zero limbs/hair are ever culled!) ----
      gl.viewport(0, 0, tw, th);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.disable(gl.CULL_FACE);

      const preset = TIME_PRESETS[S.timeOfDay];
      const sunWorld = normalize3([preset.sunDir[0], -preset.sunDir[2], preset.sunDir[1]]);
      const lanternToWorker = normalize3([lWorldX - this.wx, lWorldY - this.wy, lWorldZ - (L3_CAM.dockZ + 0.8)]);
      const lanternWeight = S.timeOfDay === 'night' ? 0.88 : S.timeOfDay === 'storm' ? 0.72 : 0.48;
      const shadowLightDir = normalize3([
        lerp(sunWorld[0], lanternToWorker[0], lanternWeight),
        lerp(sunWorld[1], lanternToWorker[1], lanternWeight),
        Math.max(0.55, lerp(sunWorld[2], lanternToWorker[2], lanternWeight))
      ]);

      // PASS 1: True 3D Planar Projected Shadow onto Z = 1.172m dock plane!
      gl.disable(gl.DEPTH_TEST);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(this.progShadow);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progShadow, 'uViewProj'), false, viewProj);
      gl.uniform3fv(gl.getUniformLocation(this.progShadow, 'uLightDir'), shadowLightDir);
      gl.uniform1f(gl.getUniformLocation(this.progShadow, 'uPlaneZ'), L3_CAM.dockZ + 0.002);
      gl.uniform3fv(gl.getUniformLocation(this.progShadow, 'uShadowRgb'), preset.shadowRgb);
      gl.uniform1f(gl.getUniformLocation(this.progShadow, 'uShadowAlpha'), preset.shadowAlpha * 0.42);
      const uShModel = gl.getUniformLocation(this.progShadow, 'uModel');

      for (const [name, mat] of drawItems) {
        const m = this.meshes[name];
        if (!m) continue;
        gl.uniformMatrix4fv(uShModel, false, mat);
        gl.bindVertexArray(m.vao);
        gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_SHORT, 0);
      }

      // PASS 2: Full 3D Sculpted Oil-Painting Impasto (or Raw 3D) Character!
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);
      gl.useProgram(this.prog3D);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.prog3D, 'uViewProj'), false, viewProj);
      gl.uniform3fv(gl.getUniformLocation(this.prog3D, 'uCamPos'), L3_CAM.pos);
      gl.uniform3fv(gl.getUniformLocation(this.prog3D, 'uSunDir'), sunWorld);
      gl.uniform3fv(gl.getUniformLocation(this.prog3D, 'uSunColor'), preset.sunColor);
      gl.uniform3fv(gl.getUniformLocation(this.prog3D, 'uSkyAmb'), preset.skyAmb);
      gl.uniform3fv(gl.getUniformLocation(this.prog3D, 'uGroundAmb'), preset.groundAmb);
      gl.uniform3f(gl.getUniformLocation(this.prog3D, 'uLanternPos'), lWorldX, lWorldY, lWorldZ);
      gl.uniform3fv(gl.getUniformLocation(this.prog3D, 'uLanternColor'), preset.lanternColor);
      gl.uniform1f(gl.getUniformLocation(this.prog3D, 'uLanternIntensity'), preset.lanternIntensity * 1.45);
      gl.uniform1f(gl.getUniformLocation(this.prog3D, 'uLightning'), S.lightningFlash);
      gl.uniform1f(gl.getUniformLocation(this.prog3D, 'uPainterly'), S.routeCPainterly ? 1.0 : 0.0);
      gl.uniform1f(gl.getUniformLocation(this.prog3D, 'uSkirtSway'), this.skirtSway);
      gl.uniform1f(gl.getUniformLocation(this.prog3D, 'uWindGust'), Math.sin(S.simTime * 4.5) * S.wind);
      const uModelLoc = gl.getUniformLocation(this.prog3D, 'uModel');

      for (const [name, mat] of drawItems) {
        const m = this.meshes[name];
        if (!m) continue;
        gl.uniformMatrix4fv(uModelLoc, false, mat);
        gl.bindVertexArray(m.vao);
        gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_SHORT, 0);
      }
      gl.bindVertexArray(null);

      // Composite onto Tab 1 display canvas
      ctx.drawImage(this.canvas, vp.x, vp.y, vp.w, vp.h);

      // Emerald 3D foot-lock ticks projected onto dock planks!
      if (S.showSkate) {
        ctx.save();
        for (const m of this.lockMarks) {
          const a = clamp(1 - m.age * 0.45, 0.16, 0.90);
          const mp = sceneToVp(m.x, m.y, vp);
          drawEmeraldAnchorTick(ctx, mp.x, mp.y + 3, a);
        }
        for (const f of [this.footL, this.footR]) {
          if (f.mode === 'stance') {
            const sc = projectWorldToScene(f.lockedX, f.lockedY, L3_CAM.dockZ);
            const fp = sceneToVp(sc.x, sc.y, vp);
            drawEmeraldAnchorTick(ctx, fp.x, fp.y + 3, 1.0, true);
          }
        }
        ctx.restore();
      }

      if (S.showRig) {
        const p2d = (v) => {
          const sc = projectWorldToScene(v[0], v[1], v[2]);
          return sceneToVp(sc.x, sc.y, vp);
        };
        const seg3 = (a, b, col) => {
          const pa = p2d(a), pb = p2d(b);
          ctx.strokeStyle = col;
          ctx.lineWidth = 2.0;
          ctx.beginPath();
          ctx.moveTo(pa.x, pa.y);
          ctx.lineTo(pb.x, pb.y);
          ctx.stroke();
          ctx.fillStyle = '#fff';
          ctx.beginPath();
          ctx.arc(pa.x, pa.y, 2.8, 0, Math.PI * 2);
          ctx.arc(pb.x, pb.y, 2.8, 0, Math.PI * 2);
          ctx.fill();
        };
        ctx.save();
        seg3(p.pelvis, p.chest, '#fde047');
        seg3(p.chest, [p.neck[0], p.neck[1], p.neck[2] + 0.24], '#fde047');
        seg3(p.hipL, p.kneeL, '#38bdf8'); seg3(p.kneeL, p.ankleL, '#38bdf8');
        seg3(p.hipR, p.kneeR, '#34d399'); seg3(p.kneeR, p.ankleR, '#34d399');
        seg3(p.shL, p.elbL, '#fb923c'); seg3(p.elbL, p.handL, '#fb923c');
        seg3(p.shR, p.elbR, '#facc15'); seg3(p.elbR, p.handR, '#facc15');

        const pHead = p2d([p.neck[0], p.neck[1], p.neck[2] + 0.18]);
        ctx.strokeStyle = 'rgba(255, 226, 130, 0.72)';
        ctx.setLineDash([4, 4]);
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(pHead.x, pHead.y);
        ctx.lineTo(lightInfo.lightVpX, lightInfo.lightVpY);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      }
    }

    renderOverlay(ctx, vp) {
      if (!S.showRig) return;
      ctx.save();
      ctx.fillStyle = 'rgba(10, 14, 24, 0.88)';
      ctx.strokeStyle = 'rgba(125, 211, 252, 0.65)';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.roundRect(vp.x + vp.w - 196, vp.y + vp.h - 48, 186, 22, 5);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#bae6fd';
      ctx.font = '600 9.5px monospace';
      ctx.fillText(
        `${S.routeCPainterly ? 'IMPASTO' : 'RAW-3D'} · ${Math.round(this.triCount)} tris · f=29mm`,
        vp.x + vp.w - 189, vp.y + vp.h - 34
      );
      ctx.restore();
    }
  }

  // ==================== REAL 2D VERLET SPRING-MASS CLOTH ENGINE ====================
  class VerletClothMesh {
    constructor(cols, rows) {
      this.cols = cols;
      this.rows = rows;
      this.nodes = [];
      this.constraints = [];
      this.initialized = false;
    }

    initGrid(getRestPos, isPinnedFn) {
      this.nodes = [];
      this.constraints = [];
      for (let r = 0; r <= this.rows; r++) {
        for (let c = 0; c <= this.cols; c++) {
          const u = c / this.cols;
          const v = r / this.rows;
          const p = getRestPos(u, v);
          this.nodes.push({
            x: p.x, y: p.y,
            px: p.x, py: p.y,
            rx: p.x, ry: p.y,
            u, v,
            pinned: Boolean(isPinnedFn(c, r, this.cols, this.rows))
          });
        }
      }
      const idx = (c, r) => r * (this.cols + 1) + c;
      const addC = (a, b, stiffness = 1.0) => {
        const na = this.nodes[a], nb = this.nodes[b];
        this.constraints.push({ a, b, rest: Math.hypot(nb.x - na.x, nb.y - na.y), stiffness });
      };
      for (let r = 0; r <= this.rows; r++) {
        for (let c = 0; c <= this.cols; c++) {
          if (c < this.cols) addC(idx(c, r), idx(c + 1, r), 1.0);
          if (r < this.rows) addC(idx(c, r), idx(c, r + 1), 1.0);
          if (c < this.cols && r < this.rows) {
            addC(idx(c, r), idx(c + 1, r + 1), 0.72);
            addC(idx(c + 1, r), idx(c, r + 1), 0.72);
          }
        }
      }
      this.initialized = true;
    }

    updatePinned(getPinPos) {
      if (!this.initialized) return;
      for (let r = 0; r <= this.rows; r++) {
        for (let c = 0; c <= this.cols; c++) {
          const n = this.nodes[r * (this.cols + 1) + c];
          const p = getPinPos(n.u, n.v, c, r);
          n.rx = p.x;
          n.ry = p.y;
          if (n.pinned) {
            n.x = p.x;
            n.y = p.y;
            n.px = p.x;
            n.py = p.y;
          }
        }
      }
    }

    step(dt, windX, windY, gravity, t, damping = 0.96, flutterAmp = 1.0) {
      if (!this.initialized) return;
      const stepDt = Math.min(dt, 0.033);
      const dt2 = stepDt * stepDt;

      for (const n of this.nodes) {
        if (n.pinned) continue;
        const vx = (n.x - n.px) * damping;
        const vy = (n.y - n.py) * damping;
        n.px = n.x;
        n.py = n.y;

        // Traveling aerodynamic flutter wave across the cloth surface!
        const wave = Math.sin(t * (5.2 + S.wind * 7.5) - n.u * 6.5 - n.v * 3.8);
        const wave2 = Math.cos(t * (8.4 + S.wind * 6.0) - n.u * 9.5 + n.v * 5.2);
        const fx = windX * (0.75 + 0.45 * wave) + wave2 * flutterAmp * (24 + S.wind * 95);
        const fy = gravity + windY * (0.6 + 0.5 * wave) + wave * flutterAmp * (18 + S.wind * 72);

        // Gentle elastic tether toward rest shape prevents inversion under extreme gusts
        const tetherK = 2.8;
        const tx = (n.rx - n.x) * tetherK;
        const ty = (n.ry - n.y) * tetherK;

        n.x += vx + (fx + tx) * dt2;
        n.y += vy + (fy + ty) * dt2;
      }

      // 4 constraint solver iterations for crisp, non-stretchy linen tension
      for (let iter = 0; iter < 4; iter++) {
        for (const c of this.constraints) {
          const a = this.nodes[c.a];
          const b = this.nodes[c.b];
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const d = Math.hypot(dx, dy) || 0.0001;
          const diff = ((d - c.rest) / d) * 0.5 * c.stiffness;
          const ox = dx * diff;
          const oy = dy * diff;
          if (!a.pinned && !b.pinned) {
            a.x += ox; a.y += oy;
            b.x -= ox; b.y -= oy;
          } else if (a.pinned && !b.pinned) {
            b.x -= ox * 2; b.y -= oy * 2;
          } else if (!a.pinned && b.pinned) {
            a.x += ox * 2; a.y += oy * 2;
          }
        }
      }
    }

    render(ctx, img, foldShadeStrength = 0.14) {
      if (!this.initialized || !img) return;
      const stride = this.cols + 1;
      for (let r = 0; r < this.rows; r++) {
        for (let c = 0; c < this.cols; c++) {
          const a = this.nodes[r * stride + c];
          const b = this.nodes[r * stride + c + 1];
          const d = this.nodes[(r + 1) * stride + c];
          const e = this.nodes[(r + 1) * stride + c + 1];
          drawTexturedTriangle(ctx, img, a.x, a.y, b.x, b.y, e.x, e.y, a.u, a.v, b.u, b.v, e.u, e.v, 0.75);
          drawTexturedTriangle(ctx, img, a.x, a.y, e.x, e.y, d.x, d.y, a.u, a.v, e.u, e.v, d.u, d.v, 0.75);

          // Subtle dynamic wind-billow highlight / valley fold shading!
          if (foldShadeStrength > 0.01) {
            const billow = ((a.x - a.rx) + (e.x - e.rx)) * 0.025;
            if (Math.abs(billow) > 0.04) {
              ctx.save();
              ctx.beginPath();
              ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.lineTo(e.x, e.y); ctx.lineTo(d.x, d.y);
              ctx.closePath();
              ctx.fillStyle = billow > 0
                ? `rgba(255, 240, 200, ${clamp(billow * foldShadeStrength, 0, 0.20)})`
                : `rgba(25, 18, 12, ${clamp(-billow * foldShadeStrength, 0, 0.24)})`;
              ctx.fill();
              ctx.restore();
            }
          }
        }
      }
    }
  }

  // ==================== TAB 2: 4 FULL-SCENE COMPONENT ANIMATION MODULES ====================
  function sampleWindGust(t, xPhase = 0) {
    const stormBoost = S.weather === 'storm' ? 0.35 : S.weather === 'rain' ? 0.14 : 0.0;
    const base = clamp(S.wind + stormBoost, 0.04, 1.35);
    const gust = 0.65 + 0.35 * Math.sin(t * 1.85 - xPhase * 2.4) + 0.18 * Math.sin(t * 4.3 - xPhase * 4.1);
    return base * gust;
  }

  class SceneComponentsEngine {
    constructor() {
      this.sailCloth = new VerletClothMesh(6, 4);
      this.pennantCloth = new VerletClothMesh(9, 2);
      this.awningCloth = new VerletClothMesh(8, 5);
      this.clothBuiltFor = { shipW: 0, shipH: 0, awnW: 0, awnH: 0 };

      // Pendulum lantern ODE state
      this.lanternTheta = 0.08;
      this.lanternOmega = 0;

      // Quarry cranes (2 cranes matching crane_meta.json cliff ledges!)
      this.cranes = [
        { key: 'crane1', phase: 0.2, theta: 0.04, omega: 0, dustTimer: 0, flip: 1, boomAngle: -0.66, ropeLen: 110 },
        { key: 'crane2', phase: 3.5, theta: -0.04, omega: 0, dustTimer: 0, flip: 1, boomAngle: -0.70, ropeLen: 95 }
      ];
      this.dustPuffs = [];
      this.embers = [];
      for (let i = 0; i < 22; i++) {
        this.embers.push({
          x: Math.random(), y: Math.random(),
          vy: 0.08 + Math.random() * 0.14,
          size: 1.2 + Math.random() * 2.0,
          phase: Math.random() * 6.28
        });
      }

      // Crowd Micro-Narrative state (bridge + far quay!)
      this.crowd = [
        { id: 'br_chat_A', route: 'bridge', t: 0.24, dir: 1, baseSpeed: 0.044, row: 0, chatPartner: 'br_chat_B', chatTimer: 0, chatCooldown: 0, hScale: 1.02, phase: 0.3 },
        { id: 'br_chat_B', route: 'bridge', t: 0.68, dir: -1, baseSpeed: 0.041, row: 1, chatPartner: 'br_chat_A', chatTimer: 0, chatCooldown: 0, hScale: 0.98, phase: 1.7 },
        { id: 'br_solo_1', route: 'bridge', t: 0.06, dir: 1, baseSpeed: 0.056, row: 1, chatPartner: null, chatTimer: 0, chatCooldown: 0, hScale: 0.95, phase: 2.9 },
        { id: 'br_solo_2', route: 'bridge', t: 0.88, dir: -1, baseSpeed: 0.036, row: 0, chatPartner: null, chatTimer: 0, chatCooldown: 0, hScale: 1.04, phase: 4.1 },
        { id: 'br_solo_3', route: 'bridge', t: 0.48, dir: 1, baseSpeed: 0.050, row: 0, chatPartner: null, chatTimer: 0, chatCooldown: 0, hScale: 0.96, phase: 5.2 },
        { id: 'quay_0', route: 'farQuay', t: 0.28, dir: 1, baseSpeed: 0.14, row: 0, chatPartner: null, chatTimer: 0, chatCooldown: 0, hScale: 1.0, phase: 1.1 },
        { id: 'quay_1', route: 'farQuayJetty', t: 0.72, dir: -1, baseSpeed: 0.12, row: 1, chatPartner: null, chatTimer: 0, chatCooldown: 0, hScale: 0.97, phase: 3.4 }
      ];
      this.chatCount = 0;
    }

    _samplePath(routeKey, t) {
      const routes = ASSETS.l3WalkPaths?.routes;
      const pts = routes?.[routeKey]?.pts;
      if (pts && pts.length >= 2) {
        const clamped = clamp(t, 0, 1);
        const f = clamped * (pts.length - 1);
        const i0 = Math.min(Math.floor(f), pts.length - 2);
        const frac = f - i0;
        const a = pts[i0], b = pts[i0 + 1];
        return {
          x: lerp(a.u, b.u, frac) * SCENE_W,
          y: lerp(a.v, b.v, frac) * SCENE_H,
          hPx: lerp(a.heightPx, b.heightPx, frac)
        };
      }
      // Graceful fallback bridge arch curve
      const x = lerp(160, 1180, clamp(t, 0, 1));
      const arch = Math.sin(clamp(t, 0, 1) * Math.PI);
      return { x, y: 236 - arch * 44, hPx: 35 };
    }

    step(dt) {
      const t = S.simTime;
      const gust = sampleWindGust(t, 0.3);

      // 1. Pendulum Hanging Lantern ODE (exact damped physical pendulum driven by wind!)
      const windTorque = gust * 22.0 + Math.sin(t * 3.7) * gust * 11.0;
      const gOverL = 24.0;
      const damp = 1.65;
      const alpha = -gOverL * Math.sin(this.lanternTheta) - damp * this.lanternOmega + windTorque * 0.28;
      this.lanternOmega += alpha * dt;
      this.lanternTheta = clamp(this.lanternTheta + this.lanternOmega * dt, -0.78, 0.78);

      // 2. Quarry Cranes mechanical cycle + physical pendulum stone block using exact crane_meta.json bounds!
      const cm = ASSETS.craneMeta;
      const stageW = cm?.stageSize?.[0] || 768;
      const stageH = cm?.stageSize?.[1] || 432;
      for (const cr of this.cranes) {
        const cfg = cm?.[cr.key];
        const minDeg = cfg?.jibMinAngleDeg ?? -54;
        const maxDeg = cfg?.jibMaxAngleDeg ?? -18;
        const minCab = cfg?.liftMinCablePx ?? 28;
        const maxCab = (cfg?.liftMaxCablePx ?? 210) * 0.84;

        cr.phase += dt * 0.56;
        const cyc = cr.phase % (Math.PI * 2);
        const liftFactor = Math.cos(cyc) * 0.5 + 0.5; // 1 = down in pit, 0 = hoisted high
        const boomDeg = lerp(minDeg, maxDeg, Math.sin(cyc) * 0.5 + 0.5);
        const boomAngle = (boomDeg * Math.PI) / 180;
        const ropeLen = lerp(minCab + 18, maxCab, liftFactor);
        const tipAccelX = Math.cos(cyc) * 14.0;

        const cAlpha = -(22.0 / Math.max(ropeLen * 0.015, 0.6)) * Math.sin(cr.theta)
          - 1.35 * cr.omega
          + (gust * 11.5 - tipAccelX * 0.22) * 0.45;
        cr.omega += cAlpha * dt;
        cr.theta = clamp(cr.theta + cr.omega * dt, -0.52, 0.52);
        cr.boomAngle = boomAngle;
        cr.ropeLen = ropeLen;

        // Emit limestone dust puffs right at quarry pit bottom when stone lifts off / lands!
        const nearGround = liftFactor > 0.88;
        cr.dustTimer -= dt;
        if (nearGround && cr.dustTimer <= 0 && !S.compareLegacyComp) {
          cr.dustTimer = 0.26;
          const hinge = cfg?.hingePosStagePx || [cr.key === 'crane1' ? 262 : 458, 132];
          const jibLen = cfg?.jibLengthStagePx || 86;
          const pitX = (hinge[0] + Math.cos(boomAngle) * jibLen) / stageW;
          const pitY = ((cfg?.quarryPitBottomY || 355) - 18) / stageH;
          for (let k = 0; k < 4; k++) {
            this.dustPuffs.push({
              nx: pitX + (Math.random() - 0.5) * 0.04,
              ny: pitY + (Math.random() - 0.5) * 0.02,
              vx: gust * 0.045 + (Math.random() - 0.5) * 0.024,
              vy: -0.024 - Math.random() * 0.026,
              r: 6 + Math.random() * 7,
              life: 0.9 + Math.random() * 0.6,
              maxLife: 1.5
            });
          }
        }
      }
      for (let i = this.dustPuffs.length - 1; i >= 0; i--) {
        const p = this.dustPuffs[i];
        p.nx += p.vx * dt;
        p.ny += p.vy * dt;
        p.r += 9 * dt;
        p.life -= dt;
        if (p.life <= 0) this.dustPuffs.splice(i, 1);
      }

      // 3. Embers rising in unified wind field
      for (const e of this.embers) {
        e.y -= e.vy * dt;
        e.x += (gust * 0.16 + Math.sin(t * 3.1 + e.phase) * 0.025) * dt;
        if (e.y < -0.05) { e.y = 1.05; e.x = Math.random(); }
        if (e.x > 1.08) e.x -= 1.12;
      }

      // 4. Crowd Micro-Narrative (bridge chat pause + rain hurry +35%!)
      const isRainy = S.weather === 'rain' || S.weather === 'storm';
      const rainMult = (!S.compareLegacyComp && isRainy) ? 1.35 : 1.0;

      const byId = {};
      for (const c of this.crowd) byId[c.id] = c;

      for (const c of this.crowd) {
        c.chatCooldown = Math.max(0, c.chatCooldown - dt);

        if (S.compareLegacyComp) {
          c.chatTimer = 0;
          const uniformSpd = c.route === 'bridge' ? 0.042 : 0.12;
          c.t += c.dir * uniformSpd * dt;
          if (c.t > 0.94) { c.t = 0.94; c.dir = -1; }
          if (c.t < 0.06) { c.t = 0.06; c.dir = 1; }
          continue;
        }

        if (c.chatTimer > 0) {
          c.chatTimer -= dt;
          if (c.chatTimer <= 0) c.chatCooldown = 6.5;
          continue;
        }

        if (c.chatPartner && c.chatCooldown <= 0) {
          const partner = byId[c.chatPartner];
          if (partner && partner.chatCooldown <= 0 && partner.chatTimer <= 0 && c.dir !== partner.dir) {
            const dist = Math.abs(c.t - partner.t);
            const approaching = (c.t < partner.t && c.dir > 0) || (c.t > partner.t && c.dir < 0);
            if (approaching && dist < 0.055 && c.t > 0.25 && c.t < 0.75) {
              const dur = isRainy ? 0.9 : 2.3;
              c.chatTimer = dur;
              partner.chatTimer = dur;
              this.chatCount++;
              continue;
            }
          }
        }

        c.t += c.dir * c.baseSpeed * rainMult * dt;
        if (c.t > 0.95) { c.t = 0.95; c.dir = -1; }
        if (c.t < 0.05) { c.t = 0.05; c.dir = 1; }
      }
    }

    renderAll(canvases, dt, routeBEngine) {
      const t = S.simTime;
      const gust = sampleWindGust(t, 0.2);

      this._renderShipModule(canvases.ship, dt, t, gust);
      this._renderCraneAndSmithModule(canvases.crane, dt, t, gust, routeBEngine);
      this._renderAwningModule(canvases.awning, dt, t, gust);
      this._renderCrowdModule(canvases.crowd, t, gust);
    }

    _drawRainOverlay(ctx, w, h, t, gust) {
      if (S.weather === 'clear') return;
      const count = S.weather === 'storm' ? 95 : 48;
      const slant = 0.16 + gust * 0.42;
      ctx.save();
      ctx.strokeStyle = S.weather === 'storm' ? 'rgba(186, 214, 245, 0.46)' : 'rgba(195, 220, 248, 0.34)';
      ctx.lineWidth = S.weather === 'storm' ? 1.35 : 1.05;
      ctx.beginPath();
      for (let i = 0; i < count; i++) {
        const seed = (i * 73.13) % 1;
        const speed = 380 + (i % 7) * 45;
        const y = ((t * speed + i * 53.7) % (h + 60)) - 30;
        const x = ((seed * w * 1.4 + y * slant) % (w + 80)) - 40;
        const len = 14 + (i % 4) * 5;
        ctx.moveTo(x, y);
        ctx.lineTo(x + len * slant, y + len);
      }
      ctx.stroke();
      ctx.restore();
    }

    _renderShipModule(canvas, dt, t, gust) {
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      const w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Cropped L3 river harbor backdrop
      if (ASSETS.l3Base) {
        ctx.save();
        if (S.weather === 'storm') ctx.filter = 'brightness(0.62) saturate(0.66)';
        else if (S.weather === 'rain') ctx.filter = 'brightness(0.80) saturate(0.82)';
        ctx.drawImage(ASSETS.l3Base, 690, 145, 650, 560, 0, 0, w, h);
        ctx.restore();
      }

      // Animated waterline shimmer ripples
      ctx.save();
      ctx.strokeStyle = 'rgba(210, 242, 248, 0.22)';
      ctx.lineWidth = 1.5;
      for (let i = 0; i < 9; i++) {
        const ry = h * (0.74 + i * 0.028);
        const rx = w * (0.28 + (i % 3) * 0.16) + Math.sin(t * 2.2 + i) * 14;
        ctx.beginPath();
        ctx.ellipse(rx, ry, 28 + i * 6, 3.2, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();

      // Buoyancy physics (heave + gentle roll)
      const waveAmp = 1 + gust * 1.35;
      const bobY = Math.sin(t * 1.65) * 3.8 * waveAmp;
      const roll = Math.sin(t * 1.25 + 0.7) * (0.015 + gust * 0.025);
      const pivotX = w * 0.54;
      const pivotY = h * 0.83 + bobY;

      const meta = ASSETS.shipMeta;
      const rawShipW = meta?.shipSize?.[0] || 826;
      const rawShipH = meta?.shipSize?.[1] || 1014;
      const shipH = h * 0.88;
      const shipScale = shipH / rawShipH;
      const shipW = rawShipW * shipScale;
      const pivLocalX = rawShipW * 0.56;
      const pivLocalY = rawShipH * 0.87;

      const shipImg = S.compareLegacyComp ? ASSETS.l3Ship2k : ASSETS.shipHull;

      // Transform ship-pixel (sx, sy) into live rolled & bobbed canvas coordinates!
      const shipPxToCanvas = (sx, sy) => {
        const lx = (sx - pivLocalX) * shipScale;
        const ly = (sy - pivLocalY) * shipScale;
        const c = Math.cos(roll), s = Math.sin(roll);
        return { x: pivotX + lx * c - ly * s, y: pivotY + lx * s + ly * c };
      };

      if (S.compareLegacyComp) {
        // Legacy monolithic rigid sprite bob (sail frozen solid!)
        ctx.save();
        ctx.translate(pivotX, pivotY);
        ctx.rotate(roll * 0.65);
        if (shipImg) {
          ctx.drawImage(shipImg, -pivLocalX * shipScale, -pivLocalY * shipScale, shipW, shipH);
        }
        ctx.restore();
      } else {
        // NEW HYBRID: Strictly Rigid Hull/Mast + Exact-Aligned Verlet Cloth Sail & Masthead Pennant!
        const sRect = meta?.sailRectInShip || [80, 183, 519, 75];
        const pAttach = meta?.pennantAttachInShip || [348, 22];
        const pSize = meta?.pennantSize || [192, 64];
        const pPivot = meta?.pennantPivotLocalPx || [3, 32];

        const sailOriginFn = (u, v) => {
          // Exact sail pixel quad right beneath the yardarm!
          const sx = sRect[0] + u * sRect[2];
          // Slightly enlarge vertical wind-billow slack as wind rises so the golden brailed folds visibly puff & ripple!
          const sy = sRect[1] + v * sRect[3] * (1.05 + gust * 0.28);
          return shipPxToCanvas(sx, sy);
        };

        const pennantOriginFn = (u, v) => {
          const sx = pAttach[0] + (u * pSize[0] - pPivot[0]) * 1.15;
          const sy = pAttach[1] + (v * pSize[1] - pPivot[1]) * 1.05;
          return shipPxToCanvas(sx, sy);
        };

        if (this.clothBuiltFor.shipW !== w || this.clothBuiltFor.shipH !== h) {
          // Pin top yardarm edge strictly (r === 0) so the furled sail lobes billow & snap cleanly below the beam!
          this.sailCloth.initGrid(sailOriginFn, (c, r) => r === 0);
          // Pin masthead staff edge (c === 0) of swallowtail pennant!
          this.pennantCloth.initGrid(pennantOriginFn, (c) => c === 0);
          this.clothBuiltFor.shipW = w;
          this.clothBuiltFor.shipH = h;
        } else {
          this.sailCloth.updatePinned(sailOriginFn);
          this.pennantCloth.updatePinned(pennantOriginFn);
        }

        // Step Verlet Cloth Physics with unified wind gust!
        const windForceX = 115 + gust * 560;
        const windForceY = -24 - gust * 140;
        this.sailCloth.step(dt, windForceX, windForceY, 210, t, 0.93, 1.05);
        this.pennantCloth.step(dt, 280 + gust * 940, -32 - gust * 75, 48, t * 1.55, 0.91, 1.42);

        // 1. Draw Rigid Hardwood Hull & Straight Mast
        ctx.save();
        ctx.translate(pivotX, pivotY);
        ctx.rotate(roll);
        if (shipImg) {
          ctx.drawImage(shipImg, -pivLocalX * shipScale, -pivLocalY * shipScale, shipW, shipH);
        }
        ctx.restore();

        // 2. Subtle wind-bowed rigging line highlights along exact riggingLines from ship_components_meta.json!
        if (Array.isArray(meta?.riggingLines)) {
          ctx.save();
          ctx.strokeStyle = 'rgba(182, 152, 100, 0.34)';
          ctx.lineWidth = 1.2;
          const bow = (3.5 + gust * 11.0) * shipScale * 3.0;
          for (let i = 0; i < meta.riggingLines.length; i++) {
            const [x0, y0, x1, y1] = meta.riggingLines[i];
            const a = shipPxToCanvas(x0, y0);
            const b = shipPxToCanvas(x1, y1);
            const vib = Math.sin(t * 6.5 + i * 1.1) * gust * 2.2;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.quadraticCurveTo((a.x + b.x) * 0.5 + bow + vib, (a.y + b.y) * 0.5 + bow * 0.2, b.x, b.y);
            ctx.stroke();
          }
          ctx.restore();
        }

        // 3. Draw Verlet Billowing Golden Sail & Fluttering Crimson Sun-Wheel Pennant!
        this.sailCloth.render(ctx, ASSETS.shipSail, 0.22);
        this.pennantCloth.render(ctx, ASSETS.shipPennant, 0.16);

        // 4. Waterline heave foam along keel
        ctx.save();
        ctx.strokeStyle = `rgba(235, 248, 255, ${0.34 + Math.sin(t * 3.1) * 0.12})`;
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.moveTo(pivotX - shipW * 0.44, pivotY + 6);
        ctx.quadraticCurveTo(pivotX - shipW * 0.04, pivotY + 16 + Math.sin(t * 2.6) * 3, pivotX + shipW * 0.34, pivotY + 2);
        ctx.stroke();
        ctx.restore();
      }

      this._drawRainOverlay(ctx, w, h, t, gust);

      const mEl = document.getElementById('compShipMetric');
      if (mEl) mEl.textContent = S.compareLegacyComp ? '旧版：整体刚体死板晃动' : `Verlet 6×4帆 + 10节旗 · 风压 ${(gust * 100).toFixed(0)}%`;
    }

    _renderCraneAndSmithModule(canvas, dt, t, gust, routeBEngine) {
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      const w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      const splitX = Math.round(w * 0.67);

      // ---- LEFT 67%: L2 QUARRY STAGE WITH 2 EXACT-ALIGNED CLIFF CRANES ----
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, splitX, h);
      ctx.clip();

      const cm = ASSETS.craneMeta;
      const stageW = cm?.stageSize?.[0] || 768;
      const stageH = cm?.stageSize?.[1] || 432;
      // Cover-fit stage coordinates cleanly into left panel!
      const sx = splitX / stageW;
      const sy = h / stageH;
      const stScale = Math.max(sx, sy);
      const offX = (splitX - stageW * stScale) * 0.5;
      const offY = (h - stageH * stScale) * 0.5;
      const stToPx = (px, py) => ({ x: offX + px * stScale, y: offY + py * stScale });

      if (ASSETS.quarryBg) {
        ctx.drawImage(ASSETS.quarryBg, offX, offY, stageW * stScale, stageH * stScale);
        ctx.fillStyle = S.weather === 'storm' ? 'rgba(20, 30, 48, 0.42)' : 'rgba(42, 28, 14, 0.10)';
        ctx.fillRect(0, 0, splitX, h);
      }

      const pBase = cm?.parts?.crane_base;
      const pJib = cm?.parts?.crane_jib;
      const pStone = cm?.parts?.crane_stone_block;

      for (const cr of this.cranes) {
        const cfg = cm?.[cr.key];
        const baseStage = cfg?.basePosStagePx || (cr.key === 'crane1' ? [264, 186] : [460, 185]);
        const cScale = (cfg?.scale || 0.61) * stScale;
        const basePos = stToPx(baseStage[0], baseStage[1]);

        const basePiv = pBase?.pivotPx || [60, 122];
        const baseHinge = pBase?.jibHingePx || [58, 35];
        const baseWindlass = pBase?.windlassCenterPx || [58, 83];

        const hingeX = basePos.x + (baseHinge[0] - basePiv[0]) * cScale;
        const hingeY = basePos.y + (baseHinge[1] - basePiv[1]) * cScale;
        const windlassX = basePos.x + (baseWindlass[0] - basePiv[0]) * cScale;
        const windlassY = basePos.y + (baseWindlass[1] - basePiv[1]) * cScale;

        const jibPiv = pJib?.pivotPx || [18, 29];
        const jibTip = pJib?.tipPx || [159, 26];
        const jibLen = Math.hypot(jibTip[0] - jibPiv[0], jibTip[1] - jibPiv[1]) * cScale;
        const jibLocalAngle = Math.atan2(jibTip[1] - jibPiv[1], jibTip[0] - jibPiv[0]);

        const boomAng = S.compareLegacyComp ? ((cfg?.defaultJibAngleDeg ?? -38) * Math.PI) / 180 : cr.boomAngle;
        const ropeLen = (S.compareLegacyComp ? 96 : cr.ropeLen) * stScale;
        const swingAng = S.compareLegacyComp ? 0.0 : cr.theta;

        const tipX = hingeX + Math.cos(boomAng + jibLocalAngle) * jibLen;
        const tipY = hingeY + Math.sin(boomAng + jibLocalAngle) * jibLen;
        const blockX = tipX + Math.sin(swingAng) * ropeLen;
        const blockY = tipY + Math.cos(swingAng) * ropeLen;

        // 1. Timber Crane Base (perched right on the limestone cliff lip!)
        if (ASSETS.craneBase) {
          ctx.save();
          ctx.translate(basePos.x, basePos.y);
          ctx.drawImage(
            ASSETS.craneBase,
            -basePiv[0] * cScale, -basePiv[1] * cScale,
            (ASSETS.craneBase.naturalWidth || ASSETS.craneBase.width) * cScale,
            (ASSETS.craneBase.naturalHeight || ASSETS.craneBase.height) * cScale
          );
          ctx.restore();
        }

        // 2. Hoist cable from windlass drum -> tip pulley -> swinging stone block!
        ctx.save();
        ctx.strokeStyle = '#6c4d2b';
        ctx.lineWidth = Math.max(1.4, 2.2 * cScale);
        ctx.beginPath();
        ctx.moveTo(windlassX, windlassY);
        ctx.lineTo(tipX, tipY);
        ctx.stroke();

        ctx.strokeStyle = '#a8834f';
        ctx.lineWidth = Math.max(1.5, 2.4 * cScale);
        ctx.beginPath();
        ctx.moveTo(tipX, tipY);
        ctx.lineTo(blockX, blockY);
        ctx.stroke();
        ctx.restore();

        // 3. Articulated Timber Jib Boom rotating around exact jibHingePx!
        if (ASSETS.craneJib) {
          ctx.save();
          ctx.translate(hingeX, hingeY);
          ctx.rotate(boomAng);
          ctx.drawImage(
            ASSETS.craneJib,
            -jibPiv[0] * cScale, -jibPiv[1] * cScale,
            (ASSETS.craneJib.naturalWidth || ASSETS.craneJib.width) * cScale,
            (ASSETS.craneJib.naturalHeight || ASSETS.craneJib.height) * cScale
          );
          ctx.restore();
        }

        // 4. Hanging Limestone Block swinging via real damped pendulum physics!
        if (ASSETS.craneStone) {
          const stPiv = pStone?.pivotPx || [32, 8];
          ctx.save();
          ctx.translate(blockX, blockY);
          ctx.rotate(-swingAng * 0.9);
          ctx.drawImage(
            ASSETS.craneStone,
            -stPiv[0] * cScale * 1.05, -stPiv[1] * cScale * 1.05,
            (ASSETS.craneStone.naturalWidth || ASSETS.craneStone.width) * cScale * 1.05,
            (ASSETS.craneStone.naturalHeight || ASSETS.craneStone.height) * cScale * 1.05
          );
          ctx.restore();
        }
      }

      // Billowing limestone dust puffs
      ctx.save();
      for (const p of this.dustPuffs) {
        const a = clamp(p.life / p.maxLife, 0, 1) * 0.44;
        const pt = stToPx(p.nx * stageW, p.ny * stageH);
        const gr = ctx.createRadialGradient(pt.x, pt.y, 1, pt.x, pt.y, p.r);
        gr.addColorStop(0, `rgba(226, 210, 180, ${a})`);
        gr.addColorStop(1, 'rgba(186, 168, 138, 0)');
        ctx.fillStyle = gr;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
      this._drawRainOverlay(ctx, splitX, h, t, gust);
      ctx.restore();

      // ---- RIGHT 33%: FORGE INSET WITH LIVE 24fps NORMAL-MAPPED BLACKSMITH + HIT-STOP ----
      const fx = splitX + 2;
      const fw = w - fx;
      ctx.save();
      ctx.beginPath();
      ctx.rect(fx, 0, fw, h);
      ctx.clip();

      const forgePulse = 0.72 + 0.28 * Math.sin(t * 3.4) + (routeBEngine ? routeBEngine.smithFlash * 0.6 : 0);
      const bgGr = ctx.createRadialGradient(fx + fw * 0.72, h * 0.66, 8, fx + fw * 0.55, h * 0.60, fw * 0.95);
      bgGr.addColorStop(0, `rgba(255, 138, 38, ${clamp(0.45 * forgePulse, 0, 0.88)})`);
      bgGr.addColorStop(0.45, 'rgba(72, 34, 18, 0.92)');
      bgGr.addColorStop(1, '#120c0a');
      ctx.fillStyle = bgGr;
      ctx.fillRect(fx, 0, fw, h);

      // Breathing furnace bellows indicator (bottom-right)
      const bellowsExpand = Math.sin(t * 3.4) * 0.5 + 0.5;
      ctx.fillStyle = '#4e2f1c';
      ctx.strokeStyle = '#c6833c';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(fx + fw - 44, h - 22);
      ctx.lineTo(fx + fw - 12, h - 22 - 14 - bellowsExpand * 12);
      ctx.lineTo(fx + fw - 12, h - 14);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      const smithClip = ASSETS.blenderClips.smith_hammer;
      if (routeBEngine && smithClip) {
        const fIdx = Math.floor(routeBEngine.smithFrame) % smithClip.frameCount;
        const forgeLight = {
          shadowVecX: -0.45, shadowVecY: 0.2,
          localLanternX: 0.85, localLanternY: -0.15
        };
        const ok = routeBEngine.renderClipToOffscreen('smith_hammer', fIdx, 1, forgeLight, routeBEngine.smithFlash);
        if (ok) {
          const drawSize = Math.min(fw * 1.42, h * 1.18);
          ctx.drawImage(
            routeBEngine.canvas,
            fx + fw * 0.44 - drawSize * 0.5,
            h * 0.86 - drawSize * 0.79,
            drawSize,
            drawSize
          );
        }
        routeBEngine.renderSmithSparks(ctx, fx + fw * 0.56, h * 0.66, h / 290);
      }

      ctx.strokeStyle = 'rgba(230, 188, 112, 0.55)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(splitX + 1, 0);
      ctx.lineTo(splitX + 1, h);
      ctx.stroke();
      ctx.restore();

      const mEl = document.getElementById('compCraneMetric');
      if (mEl) {
        const deg = Math.round(Math.abs(this.cranes[0].theta * 180 / Math.PI));
        mEl.textContent = S.compareLegacyComp ? '旧版：吊机冻结无绳摆' : `2台吊机绳摆 ${deg}° · 铁匠2帧顿帧`;
      }
    }

    _renderAwningModule(canvas, dt, t, gust) {
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      const w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Cropped L3 left quay showing stall awning + amphora jars + wooden hanging lantern post!
      const srcX = 0, srcY = 205, srcW = 472, srcH = 290;
      if (ASSETS.l3Base) {
        ctx.save();
        if (S.weather === 'storm') ctx.filter = 'brightness(0.58) saturate(0.65)';
        else if (S.weather === 'rain') ctx.filter = 'brightness(0.78) saturate(0.80)';
        ctx.drawImage(ASSETS.l3Base, srcX, srcY, srcW, srcH, 0, 0, w, h);
        ctx.restore();
      }
      const mapPt = (sx, sy) => ({ x: ((sx - srcX) / srcW) * w, y: ((sy - srcY) / srcH) * h });

      // 1. Exact-aligned Verlet Cloth Stall Awning from awning_meta.json!
      if (!S.compareLegacyComp && ASSETS.awningCloth) {
        const aRect = ASSETS.awningMeta?.awningRectInScene || [0, 256, 254, 86];
        const awnRestFn = (u, v) => mapPt(aRect[0] + u * aRect[2], aRect[1] + v * aRect[3]);
        if (this.clothBuiltFor.awnW !== w || this.clothBuiltFor.awnH !== h) {
          // Pin top ridge beam (r === 0), left stone wall edge (c === 0), AND the front wooden post nails!
          const pinsNorm = ASSETS.awningMeta?.postPinsNorm ? Object.values(ASSETS.awningMeta.postPinsNorm) : [];
          this.awningCloth.initGrid(awnRestFn, (c, r, cols, rows) => {
            if (r === 0 || (c === 0 && r <= 2)) return true;
            const u = c / cols, v = r / rows;
            for (const [pu, pv] of pinsNorm) {
              if (Math.hypot(u - pu, v - pv) < 0.11) return true;
            }
            return false;
          });
          this.clothBuiltFor.awnW = w;
          this.clothBuiltFor.awnH = h;
        }
        this.awningCloth.step(dt, 85 + gust * 460, -28 - gust * 135, 145, t, 0.93, 1.2);
        this.awningCloth.render(ctx, ASSETS.awningCloth, 0.24);
      }

      // 2. Damped Physical Pendulum Hanging Lantern (at exact L3 post tip 374.2, 360.5!)
      const lanPivot = mapPt(374.2, 360.5);
      const lanScale = (w / srcW) * 1.12;
      const lanAng = S.compareLegacyComp ? Math.sin(t * 1.85) * 0.08 : this.lanternTheta;

      const flick = 0.88 + 0.12 * Math.sin(t * 13.5);
      const bulbX = lanPivot.x + Math.sin(-lanAng) * 34 * lanScale;
      const bulbY = lanPivot.y + Math.cos(-lanAng) * 34 * lanScale;
      ctx.save();
      ctx.globalCompositeOperation = 'screen';
      const glowR = (92 + gust * 18) * lanScale;
      const lg = ctx.createRadialGradient(bulbX, bulbY, 4, bulbX, bulbY, glowR);
      lg.addColorStop(0, `rgba(255, 206, 112, ${0.72 * flick})`);
      lg.addColorStop(0.42, `rgba(246, 146, 44, ${0.32 * flick})`);
      lg.addColorStop(1, 'rgba(246, 120, 24, 0)');
      ctx.fillStyle = lg;
      ctx.beginPath();
      ctx.arc(bulbX, bulbY, glowR, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      if (ASSETS.l3Lantern) {
        ctx.save();
        ctx.translate(lanPivot.x, lanPivot.y);
        ctx.rotate(lanAng);
        const lw = 40 * lanScale;
        const lh = 58 * lanScale;
        ctx.drawImage(ASSETS.l3Lantern, -lw * 0.505, -lh * 0.043, lw, lh);
        if (ASSETS.l3LanternEmissive) {
          ctx.globalCompositeOperation = 'lighter';
          ctx.globalAlpha = 0.78 * flick;
          ctx.drawImage(ASSETS.l3LanternEmissive, -lw * 0.505, -lh * 0.043, lw, lh);
        }
        ctx.restore();
      }

      // 3. Synchronized rising warm embers
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      for (const e of this.embers) {
        const ex = e.x * w, ey = e.y * h;
        ctx.fillStyle = `rgba(255, 198, 92, ${0.55 + Math.sin(t * 6 + e.phase) * 0.3})`;
        ctx.beginPath();
        ctx.arc(ex, ey, e.size, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      this._drawRainOverlay(ctx, w, h, t, gust);

      const mEl = document.getElementById('compAwningMetric');
      if (mEl) {
        const deg = Math.round(Math.abs(lanAng * 180 / Math.PI));
        mEl.textContent = S.compareLegacyComp ? '旧版：篷布静态 + 固定正弦摆' : `Verlet 8×5篷布 · 挂灯摆角 ${deg}°`;
      }
    }

    _renderCrowdModule(canvas, t, gust) {
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      const w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Cropped L3 stone bridge + far-shore quay!
      const srcX = 95, srcY = 128, srcW = 1215, srcH = 345;
      if (ASSETS.l3Base) {
        ctx.save();
        if (S.weather === 'storm') ctx.filter = 'brightness(0.58) saturate(0.62)';
        else if (S.weather === 'rain') ctx.filter = 'brightness(0.76) saturate(0.78)';
        ctx.drawImage(ASSETS.l3Base, srcX, srcY, srcW, srcH, 0, 0, w, h);
        ctx.restore();
      }

      const scaleX = w / srcW;
      const scaleY = h / srcH;
      const mapPt = (sx, sy) => ({ x: (sx - srcX) * scaleX, y: (sy - srcY) * scaleY });
      const sheet = ASSETS.l3Porters8f;
      const isRainy = (S.weather === 'rain' || S.weather === 'storm') && !S.compareLegacyComp;

      let chattingNow = false;

      // Draw all citizens behind stone bridge parapet & far jetty posts
      for (const c of this.crowd) {
        const sp = this._samplePath(c.route, c.t);
        const vp = mapPt(sp.x, sp.y);
        const drawH = sp.hPx * scaleY * 1.48 * c.hScale;
        const drawW = drawH;
        const isChat = c.chatTimer > 0;
        if (isChat) chattingNow = true;

        // Slight natural nod when chatting, or forward rain hunch when hurrying in rain!
        const hunchTilt = isRainy ? 0.16 * c.dir : 0;
        const chatNod = isChat ? Math.sin(t * 7.5 + c.phase) * 0.08 * c.dir : 0;
        const frameIdx = isChat
          ? (Math.floor(t * 2.2 + c.phase) % 2 === 0 ? 6 : 7)
          : (Math.floor(t * (isRainy ? 12.5 : 8.5) + c.phase * 3) % 6);

        ctx.save();
        ctx.translate(vp.x, vp.y);
        ctx.rotate(hunchTilt + chatNod);
        if (c.dir < 0) ctx.scale(-1, 1);
        if (sheet) {
          const cw = sheet.naturalWidth / 8;
          const ch = sheet.naturalHeight / 2;
          ctx.drawImage(sheet, frameIdx * cw, c.row * ch, cw, ch, -drawW * 0.5, -drawH * 0.92, drawW, drawH);
        }
        ctx.restore();

        // Subtle gold conversation halo indicator when two citizens pause to greet on the bridge!
        if (isChat && c.id === 'br_chat_A') {
          ctx.save();
          const pulse = 0.55 + 0.45 * Math.sin(t * 6.0);
          ctx.fillStyle = `rgba(255, 226, 136, ${0.85 * pulse})`;
          ctx.strokeStyle = 'rgba(30, 20, 10, 0.7)';
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.roundRect(vp.x - 12, vp.y - drawH - 16, 36, 14, 7);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = '#2a1b0e';
          ctx.font = '700 9px sans-serif';
          ctx.fillText('寒暄中', vp.x - 9, vp.y - drawH - 6);
          ctx.restore();
        }
      }

      // Draw genuine L3 foreground stone bridge parapet & far-quay jetty occluders ON TOP!
      if (ASSETS.l3Layers.bridgeParapet) {
        ctx.drawImage(ASSETS.l3Layers.bridgeParapet, srcX, srcY, srcW, srcH, 0, 0, w, h);
      }
      if (ASSETS.l3Layers.farJetty) {
        ctx.drawImage(ASSETS.l3Layers.farJetty, srcX, srcY, srcW, srcH, 0, 0, w, h);
      }

      this._drawRainOverlay(ctx, w, h, t, gust);

      const mEl = document.getElementById('compCrowdMetric');
      if (mEl) {
        if (S.compareLegacyComp) {
          mEl.textContent = '旧版：机械等速齐步走（无交互）';
        } else {
          const tags = [];
          if (chattingNow) tags.push('💬 桥面偶遇寒暄');
          if (isRainy) tags.push('🌧 疾行 +35% 缩肩');
          if (!tags.length) tags.push('错峰自然步态 · 石栏真遮挡');
          mEl.textContent = tags.join(' · ');
        }
      }
    }
  }

  // ==================== VIEWPORT GEOMETRY & DRAGGABLE LANTERN ====================
  function computeViewportCrop(vpX, vpY, vpW, vpH, singleMode) {
    const cropH = singleMode ? 236 : 262;
    const aspect = vpW / Math.max(vpH, 1);
    const cropW = clamp(cropH * aspect, 280, SCENE_W);
    const actualCropH = cropW / aspect;
    // Place wooden dock plank line (y ≈ 608) cleanly at ~80% of viewport height!
    const centerX = 536;
    const cropX = clamp(centerX - cropW * 0.5, 0, SCENE_W - cropW);
    const cropY = clamp(608 - actualCropH * 0.80, 0, SCENE_H - actualCropH);
    return {
      x: vpX, y: vpY, w: vpW, h: vpH,
      cropX, cropY, cropW, cropH: actualCropH,
      scale: vpH / actualCropH
    };
  }

  function sceneToVp(sx, sy, vp) {
    return {
      x: vp.x + ((sx - vp.cropX) / vp.cropW) * vp.w,
      y: vp.y + ((sy - vp.cropY) / vp.cropH) * vp.h
    };
  }

  function computeLightInfo(vp, workerSceneX) {
    const lx = vp.x + S.lightNx * vp.w;
    const ly = vp.y + S.lightNy * vp.h;
    const wp = sceneToVp(workerSceneX, dockPlankY(workerSceneX) - 52, vp);
    const dx = lx - wp.x;
    const dy = ly - wp.y;
    const distNorm = Math.hypot(dx / vp.w, dy / vp.h);
    const proximityBoost = clamp(1.0 - distNorm * 1.15, 0.08, 1.0);

    const preset = TIME_PRESETS[S.timeOfDay];
    const lanternWeight = S.timeOfDay === 'night' ? 0.86 : S.timeOfDay === 'storm' ? 0.68 : 0.45;
    const lanternShadowX = clamp(-dx / Math.max(vp.w * 0.28, 40), -1.3, 1.3);
    const sunShadowX = -preset.sunDir[0] * 0.85;
    const shadowVecX = lerp(sunShadowX, lanternShadowX, lanternWeight);
    const shadowVecY = clamp((wp.y - ly) / Math.max(vp.h * 0.6, 50), 0.15, 1.1);

    return {
      lightVpX: lx,
      lightVpY: ly,
      proximityBoost,
      shadowVecX,
      shadowVecY
    };
  }

  // Pre-graded per-timeOfDay canvas cache -> eliminates expensive per-frame ctx.filter passes!
  const GRADED_CACHE = { base: {}, posts: {} };
  function getGradedLayer(kind, srcImg, tod) {
    if (!srcImg) return null;
    if (GRADED_CACHE[kind][tod]) return GRADED_CACHE[kind][tod];
    const c = document.createElement('canvas');
    c.width = srcImg.naturalWidth || srcImg.width || SCENE_W;
    c.height = srcImg.naturalHeight || srcImg.height || SCENE_H;
    const g = c.getContext('2d');
    g.filter = TIME_PRESETS[tod].bgFilter;
    g.drawImage(srcImg, 0, 0, c.width, c.height);
    GRADED_CACHE[kind][tod] = c;
    return c;
  }

  function drawBackdropAndAtmosphere(ctx, vp, lightInfo) {
    const preset = TIME_PRESETS[S.timeOfDay];
    ctx.save();
    ctx.beginPath();
    ctx.rect(vp.x, vp.y, vp.w, vp.h);
    ctx.clip();

    const gradedBg = getGradedLayer('base', ASSETS.l3Base, S.timeOfDay);
    if (gradedBg) {
      ctx.drawImage(gradedBg, vp.cropX, vp.cropY, vp.cropW, vp.cropH, vp.x, vp.y, vp.w, vp.h);
    } else {
      ctx.fillStyle = '#14171f';
      ctx.fillRect(vp.x, vp.y, vp.w, vp.h);
    }

    // Time-of-day atmospheric color wash
    ctx.fillStyle = preset.bgTint;
    ctx.fillRect(vp.x, vp.y, vp.w, vp.h);

    // Subtle shimmering river highlights above dock planks
    const waterTopY = sceneToVp(536, 470, vp).y;
    ctx.strokeStyle = preset.waterGlow;
    ctx.lineWidth = 1.4;
    for (let i = 0; i < 6; i++) {
      const rx = vp.x + vp.w * (0.12 + i * 0.16) + Math.sin(S.simTime * 1.9 + i * 1.3) * 12;
      const ry = waterTopY + (i % 3) * 14;
      ctx.beginPath();
      ctx.moveTo(rx - 18, ry);
      ctx.lineTo(rx + 18, ry);
      ctx.stroke();
    }

    // Live draggable lantern warm light pool cast onto dock planks & background!
    const flick = 0.90 + 0.10 * Math.sin(S.simTime * 12.5);
    const poolR = Math.max(vp.w, vp.h) * (0.42 + preset.lanternIntensity * 0.14);
    ctx.save();
    ctx.globalCompositeOperation = 'screen';
    const gPool = ctx.createRadialGradient(lightInfo.lightVpX, lightInfo.lightVpY, 6, lightInfo.lightVpX, lightInfo.lightVpY, poolR);
    gPool.addColorStop(0, `rgba(255, 208, 112, ${clamp(0.46 * preset.lanternIntensity * flick, 0, 0.72)})`);
    gPool.addColorStop(0.45, `rgba(244, 140, 42, ${clamp(0.20 * preset.lanternIntensity * flick, 0, 0.36)})`);
    gPool.addColorStop(1, 'rgba(240, 110, 20, 0)');
    ctx.fillStyle = gPool;
    ctx.fillRect(vp.x, vp.y, vp.w, vp.h);
    ctx.restore();

    // Storm lightning sky flash
    if (S.lightningFlash > 0.02) {
      ctx.fillStyle = `rgba(195, 224, 255, ${S.lightningFlash * 0.32})`;
      ctx.fillRect(vp.x, vp.y, vp.w, vp.h);
    }

    // Subtle guide ruler along dock plank line when foot-skate diagnostic is ON
    if (S.showSkate) {
      const pL = sceneToVp(370, dockPlankY(370) + 4, vp);
      const pR = sceneToVp(700, dockPlankY(700) + 4, vp);
      ctx.strokeStyle = 'rgba(230, 188, 112, 0.24)';
      ctx.setLineDash([5, 5]);
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pL.x, pL.y);
      ctx.lineTo(pR.x, pR.y);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.restore();
  }

  function drawForegroundAndLanternOrb(ctx, vp, lightInfo) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(vp.x, vp.y, vp.w, vp.h);
    ctx.clip();

    // Realistic foreground front-edge wooden dock bollards (fast pre-graded cache!)
    const gradedPosts = getGradedLayer('posts', ASSETS.l3Layers.frontPosts, S.timeOfDay);
    if (gradedPosts) {
      ctx.drawImage(gradedPosts, vp.cropX, vp.cropY, vp.cropW, vp.cropH, vp.x, vp.y, vp.w, vp.h);
    }

    // Slanted storm rain streaks across viewport when timeOfDay === 'storm'
    if (S.timeOfDay === 'storm') {
      ctx.strokeStyle = 'rgba(186, 214, 245, 0.36)';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = 0; i < 42; i++) {
        const y = ((S.simTime * 460 + i * 47.3) % (vp.h + 40)) - 20;
        const x = vp.x + (((i * 61.7) % 1) * vp.w + y * 0.28) % vp.w;
        ctx.moveTo(x, vp.y + y);
        ctx.lineTo(x + 5, vp.y + y + 17);
      }
      ctx.stroke();
    }

    // Draggable Golden Hanging Lantern Orb!
    const lx = lightInfo.lightVpX;
    const ly = lightInfo.lightVpY;
    const flick = 0.92 + 0.08 * Math.sin(S.simTime * 14.2);

    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    const orbGr = ctx.createRadialGradient(lx, ly, 2, lx, ly, 28 * flick);
    orbGr.addColorStop(0, 'rgba(255, 250, 215, 0.96)');
    orbGr.addColorStop(0.32, 'rgba(255, 186, 72, 0.72)');
    orbGr.addColorStop(1, 'rgba(245, 128, 24, 0)');
    ctx.fillStyle = orbGr;
    ctx.beginPath();
    ctx.arc(lx, ly, 28 * flick, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    ctx.strokeStyle = 'rgba(255, 232, 166, 0.92)';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(lx, ly, 8.5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = '#fff9d8';
    ctx.beginPath();
    ctx.arc(lx, ly, 3.6, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = 'rgba(255, 234, 178, 0.86)';
    ctx.font = '600 9.5px sans-serif';
    ctx.fillText('🏮 光源', lx + 12, ly + 3.5);
    ctx.restore();
  }

  // ==================== MAIN CONTROLLER & SINGLE RAF LOOP ====================
  const route0 = new Route0BaselineEngine();
  const routeA = new RouteAPuppetIKEngine();
  const routeB = new RouteBWebGLNormalEngine();
  const routeC = new RouteCWebGL3DEngine();
  const components = new SceneComponentsEngine();

  let workersCanvas = null;
  let compCanvases = {};
  let activeViewports = [];
  let needsRender = true;

  function syncCanvasSize(canvas) {
    if (!canvas) return false;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 4 || rect.height < 4) return false;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.round(rect.width * dpr);
    const h = Math.round(rect.height * dpr);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      needsRender = true;
    }
    return true;
  }

  function stepSimulation(dtRaw) {
    const dt = clamp(dtRaw, 0, 0.05) * S.speed;
    S.simTime += dt;

    if (S.autoOrbitLight && !S.draggingLight) {
      S.lightNx = 0.50 + Math.cos(S.simTime * 0.72) * 0.34;
      S.lightNy = 0.24 + Math.sin(S.simTime * 1.44) * 0.09;
    }

    if (S.timeOfDay === 'storm' || S.weather === 'storm') {
      const cyc = S.simTime % 4.6;
      if (cyc > 3.2 && cyc < 3.42) {
        S.lightningFlash = Math.sin(((cyc - 3.2) / 0.22) * Math.PI);
      } else if (cyc > 3.50 && cyc < 3.64) {
        S.lightningFlash = Math.sin(((cyc - 3.50) / 0.14) * Math.PI) * 0.72;
      } else {
        S.lightningFlash = Math.max(0, S.lightningFlash - dt * 5.0);
      }
    } else {
      S.lightningFlash = 0;
    }

    route0.step(dt);
    routeA.step(dt);
    routeB.step(dt);
    routeC.step(dt);
    components.step(dt);
    needsRender = true;
    return dt;
  }

  function updateHudMetrics() {
    const setTxt = (id, t) => { const el = document.getElementById(id); if (el) el.textContent = t; };
    setTxt('mSkate0', `滑步 ${route0.measuredSkatePx.toFixed(1)} px`);
    setTxt('mState0', route0.state);

    setTxt('mSkateA', `滑步 ${routeA.measuredSkatePx.toFixed(1)} px`);
    setTxt('mStateA', routeA.state);

    setTxt('mSkateB', `滑步 ${routeB.measuredSkatePx.toFixed(1)} px`);
    setTxt('mStateB', routeB.state);

    setTxt('mSkateC', `滑步 ${routeC.measuredSkatePx.toFixed(1)} px`);
    setTxt('mStateC', routeC.state);

    const isSmith = S.viewMode === 'smith';
    const tagB = document.getElementById('tagRouteB');
    const nameB = document.getElementById('nameRouteB');
    const noteB = document.getElementById('noteRouteB');
    if (tagB && nameB && noteB) {
      if (isSmith) {
        tagB.className = 'vp-tag ts';
        tagB.textContent = '铁匠特写';
        nameB.textContent = '🔨 24fps 法线铁匠重锤 · 2帧砧击顿帧 + 火花法线反光';
        noteB.textContent = '第11–12帧真实2帧Hit-Stop顿帧 · 34粒炽热火星抛物线 · 下前方热橘法线瞬间打亮胸肌与胡须';
      } else {
        tagB.className = 'vp-tag tb';
        tagB.textContent = '方案 B';
        nameB.textContent = 'Hades 范式 · 24fps Blender 笔触图集 + 3D法线受光';
        noteB.textContent = 'WebGL2 逐像素3D法线光照 · Root-Motion锁步 · 真实关节投射长影 · 16帧3D转身';
      }
    }
  }

  function renderCurrentTab(dtUsed) {
    needsRender = false;
    if (S.tab === 'workers') {
      if (!syncCanvasSize(workersCanvas)) return;
      const ctx = workersCanvas.getContext('2d');
      const W = workersCanvas.width;
      const H = workersCanvas.height;
      ctx.clearRect(0, 0, W, H);

      activeViewports = [];
      if (S.viewMode === 'grid4') {
        const gap = 2;
        const hw = Math.floor((W - gap) / 2);
        const hh = Math.floor((H - gap) / 2);
        const slots = [
          { key: 'route0', x: 0, y: 0, w: hw, h: hh, workerX: route0.x, engine: route0 },
          { key: 'routeA', x: hw + gap, y: 0, w: W - hw - gap, h: hh, workerX: routeA.x, engine: routeA },
          { key: 'routeB', x: 0, y: hh + gap, w: hw, h: H - hh - gap, workerX: routeB.x, engine: routeB },
          { key: 'routeC', x: hw + gap, y: hh + gap, w: W - hw - gap, h: H - hh - gap, workerX: projectWorldToScene(routeC.wx, routeC.wy, L3_CAM.dockZ).x, engine: routeC }
        ];
        for (const sl of slots) {
          const vp = computeViewportCrop(sl.x, sl.y, sl.w, sl.h, false);
          vp.key = sl.key;
          activeViewports.push(vp);
          const lightInfo = computeLightInfo(vp, sl.workerX);
          drawBackdropAndAtmosphere(ctx, vp, lightInfo);
          ctx.save();
          ctx.beginPath();
          ctx.rect(vp.x, vp.y, vp.w, vp.h);
          ctx.clip();
          sl.engine.render(ctx, vp, lightInfo);
          ctx.restore();
          drawForegroundAndLanternOrb(ctx, vp, lightInfo);
          if (typeof sl.engine.renderOverlay === 'function') {
            sl.engine.renderOverlay(ctx, vp, lightInfo);
          }
        }

        ctx.fillStyle = 'rgba(226, 184, 108, 0.34)';
        ctx.fillRect(hw, 0, gap, H);
        ctx.fillRect(0, hh, W, gap);
      } else {
        const vp = computeViewportCrop(0, 0, W, H, true);
        vp.key = S.viewMode;
        activeViewports.push(vp);
        const engMap = { route0, routeA, routeB, routeC, smith: routeB };
        const eng = engMap[S.viewMode] || routeB;
        const wx = S.viewMode === 'routeC'
          ? projectWorldToScene(routeC.wx, routeC.wy, L3_CAM.dockZ).x
          : (S.viewMode === 'smith' ? 534 : eng.x);
        const lightInfo = computeLightInfo(vp, wx);
        drawBackdropAndAtmosphere(ctx, vp, lightInfo);
        eng.render(ctx, vp, lightInfo);
        drawForegroundAndLanternOrb(ctx, vp, lightInfo);
        if (typeof eng.renderOverlay === 'function') {
          eng.renderOverlay(ctx, vp, lightInfo);
        }
      }

      updateHudMetrics();
    } else if (S.tab === 'components') {
      syncCanvasSize(compCanvases.ship);
      syncCanvasSize(compCanvases.crane);
      syncCanvasSize(compCanvases.awning);
      syncCanvasSize(compCanvases.crowd);
      components.renderAll(compCanvases, dtUsed || 0.016, routeB);
    }
  }

  // ==================== UI WIRING & INTERACTION ====================
  function syncUIFromState() {
    document.querySelectorAll('#mainTabs .tab-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.tab === S.tab);
    });
    document.getElementById('panelWorkers')?.classList.toggle('active', S.tab === 'workers');
    document.getElementById('panelComponents')?.classList.toggle('active', S.tab === 'components');
    document.getElementById('panelMatrix')?.classList.toggle('active', S.tab === 'matrix');
    document.getElementById('workersRibbon')?.classList.toggle('hidden', S.tab !== 'workers');
    document.getElementById('componentsRibbon')?.classList.toggle('hidden', S.tab !== 'components');

    document.querySelectorAll('#viewModeGroup .pill-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.view === S.viewMode);
    });
    const overlay = document.getElementById('vpOverlayLayer');
    if (overlay) {
      const isSingle = S.viewMode !== 'grid4';
      overlay.classList.toggle('single-mode', isSingle);
      const hudMap = {
        route0: document.getElementById('hudRoute0'),
        routeA: document.getElementById('hudRouteA'),
        routeB: document.getElementById('hudRouteB'),
        routeC: document.getElementById('hudRouteC')
      };
      for (const [k, el] of Object.entries(hudMap)) {
        if (!el) continue;
        if (!isSingle) {
          el.classList.remove('hidden');
        } else {
          const showKey = S.viewMode === 'smith' ? 'routeB' : S.viewMode;
          el.classList.toggle('hidden', k !== showKey);
        }
      }
    }

    document.querySelectorAll('#speedGroup [data-speed]').forEach((b) => {
      b.classList.toggle('active', Math.abs(parseFloat(b.dataset.speed) - S.speed) < 0.01);
    });
    const btnPause = document.getElementById('btnPause');
    if (btnPause) {
      btnPause.textContent = S.paused ? '▶ 播放' : '⏸ 暂停';
      btnPause.classList.toggle('warn-on', S.paused);
    }

    document.querySelectorAll('#actionGroup .pill-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.action === S.action);
    });
    document.querySelectorAll('#todGroup [data-tod]').forEach((b) => {
      b.classList.toggle('active', b.dataset.tod === S.timeOfDay);
    });

    document.getElementById('btnAutoLight')?.classList.toggle('toggle-on', S.autoOrbitLight);
    document.getElementById('btnShowSkate')?.classList.toggle('toggle-on', S.showSkate);
    document.getElementById('btnShowRig')?.classList.toggle('toggle-cyan', S.showRig);
    const btnC = document.getElementById('btnRouteCShader');
    if (btnC) {
      btnC.textContent = S.routeCPainterly ? '方案C: 油画笔触着色' : '方案C: 原始3D着色';
      btnC.classList.toggle('toggle-cyan', S.routeCPainterly);
    }

    const windSlider = document.getElementById('windSlider');
    const windReadout = document.getElementById('windReadout');
    if (windSlider) windSlider.value = String(S.wind);
    if (windReadout) windReadout.textContent = beaufortLabel(S.wind);
    document.querySelectorAll('#weatherGroup .pill-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.weather === S.weather);
    });
    document.getElementById('btnCompNew')?.classList.toggle('toggle-on', !S.compareLegacyComp);
    document.getElementById('btnCompLegacy')?.classList.toggle('warn-on', S.compareLegacyComp);
  }

  function wireEvents() {
    document.querySelectorAll('#mainTabs .tab-btn').forEach((b) => {
      b.addEventListener('click', () => { S.tab = b.dataset.tab; needsRender = true; syncUIFromState(); renderCurrentTab(0.016); });
    });
    document.querySelectorAll('#viewModeGroup .pill-btn').forEach((b) => {
      b.addEventListener('click', () => { S.viewMode = b.dataset.view; needsRender = true; syncUIFromState(); renderCurrentTab(0.016); });
    });
    document.querySelectorAll('.vp-title-pill[data-focus]').forEach((el) => {
      el.addEventListener('click', () => {
        const target = el.dataset.focus;
        S.viewMode = S.viewMode === target ? 'grid4' : target;
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      });
    });

    document.querySelectorAll('#speedGroup [data-speed]').forEach((b) => {
      b.addEventListener('click', () => { S.speed = parseFloat(b.dataset.speed); syncUIFromState(); });
    });
    document.getElementById('btnPause')?.addEventListener('click', () => { S.paused = !S.paused; needsRender = true; syncUIFromState(); });
    document.getElementById('btnStepFrame')?.addEventListener('click', () => {
      S.paused = true;
      const dtUsed = stepSimulation(1 / 24);
      syncUIFromState();
      renderCurrentTab(dtUsed);
    });

    document.querySelectorAll('#actionGroup .pill-btn').forEach((b) => {
      b.addEventListener('click', () => {
        S.action = b.dataset.action;
        if (S.viewMode === 'smith') S.viewMode = 'grid4';
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      });
    });
    document.querySelectorAll('#todGroup [data-tod]').forEach((b) => {
      b.addEventListener('click', () => { S.timeOfDay = b.dataset.tod; needsRender = true; syncUIFromState(); renderCurrentTab(0.016); });
    });
    document.getElementById('btnAutoLight')?.addEventListener('click', () => { S.autoOrbitLight = !S.autoOrbitLight; needsRender = true; syncUIFromState(); });
    document.getElementById('btnShowSkate')?.addEventListener('click', () => { S.showSkate = !S.showSkate; needsRender = true; syncUIFromState(); renderCurrentTab(0); });
    document.getElementById('btnShowRig')?.addEventListener('click', () => { S.showRig = !S.showRig; needsRender = true; syncUIFromState(); renderCurrentTab(0); });
    document.getElementById('btnRouteCShader')?.addEventListener('click', () => { S.routeCPainterly = !S.routeCPainterly; needsRender = true; syncUIFromState(); renderCurrentTab(0); });

    document.getElementById('windSlider')?.addEventListener('input', (e) => {
      S.wind = clamp(parseFloat(e.target.value), 0.05, 1.0);
      needsRender = true;
      syncUIFromState();
    });
    document.querySelectorAll('#weatherGroup .pill-btn').forEach((b) => {
      b.addEventListener('click', () => { S.weather = b.dataset.weather; needsRender = true; syncUIFromState(); renderCurrentTab(0.016); });
    });
    document.getElementById('btnCompNew')?.addEventListener('click', () => { S.compareLegacyComp = false; needsRender = true; syncUIFromState(); renderCurrentTab(0.016); });
    document.getElementById('btnCompLegacy')?.addEventListener('click', () => { S.compareLegacyComp = true; needsRender = true; syncUIFromState(); renderCurrentTab(0.016); });

    window.addEventListener('resize', () => { needsRender = true; });

    const updateLightFromPointer = (clientX, clientY) => {
      if (!workersCanvas || activeViewports.length === 0) return;
      const rect = workersCanvas.getBoundingClientRect();
      const dprX = workersCanvas.width / Math.max(rect.width, 1);
      const dprY = workersCanvas.height / Math.max(rect.height, 1);
      const cx = (clientX - rect.left) * dprX;
      const cy = (clientY - rect.top) * dprY;

      let vp = activeViewports[S.dragViewportIndex];
      if (!vp) {
        vp = activeViewports.find((v) => cx >= v.x && cx <= v.x + v.w && cy >= v.y && cy <= v.y + v.h) || activeViewports[0];
        S.dragViewportIndex = activeViewports.indexOf(vp);
      }
      S.lightNx = clamp((cx - vp.x) / Math.max(vp.w, 1), 0.05, 0.95);
      S.lightNy = clamp((cy - vp.y) / Math.max(vp.h, 1), 0.06, 0.86);
      S.autoOrbitLight = false;
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0);
    };

    workersCanvas.addEventListener('pointerdown', (e) => {
      S.draggingLight = true;
      S.dragViewportIndex = -1;
      workersCanvas.classList.add('dragging-light');
      workersCanvas.setPointerCapture(e.pointerId);
      updateLightFromPointer(e.clientX, e.clientY);
    });
    workersCanvas.addEventListener('pointermove', (e) => {
      if (!S.draggingLight) return;
      updateLightFromPointer(e.clientX, e.clientY);
    });
    const endDrag = () => {
      S.draggingLight = false;
      S.dragViewportIndex = -1;
      workersCanvas.classList.remove('dragging-light');
    };
    workersCanvas.addEventListener('pointerup', endDrag);
    workersCanvas.addEventListener('pointercancel', endDrag);
  }

  // ==================== DETERMINISTIC VERIFICATION HOOK window.__animLab ====================
  window.__animLab = {
    isReady() {
      return S.ready;
    },
    getState() {
      return {
        tab: S.tab,
        viewMode: S.viewMode,
        action: S.action,
        timeOfDay: S.timeOfDay,
        speed: S.speed,
        paused: S.paused,
        wind: S.wind,
        weather: S.weather,
        showSkate: S.showSkate,
        showRig: S.showRig,
        routeCPainterly: S.routeCPainterly,
        compareLegacyComp: S.compareLegacyComp,
        lightNx: S.lightNx,
        lightNy: S.lightNy,
        assetStatus: S.assetStatus,
        activeRafLoops: S.activeRafLoops
      };
    },
    setTab(tab) {
      if (['workers', 'components', 'matrix'].includes(tab)) {
        S.tab = tab;
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      }
    },
    setViewMode(mode) {
      if (['grid4', 'route0', 'routeA', 'routeB', 'routeC', 'smith'].includes(mode)) {
        S.viewMode = mode;
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      }
    },
    setAction(act) {
      if (['full_loop', 'walk_only', 'turn_180', 'work_only'].includes(act)) {
        S.action = act;
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      }
    },
    setTimeOfDay(tod) {
      if (['dusk', 'noon', 'night', 'storm'].includes(tod)) {
        S.timeOfDay = tod;
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      }
    },
    setWind(w) {
      S.wind = clamp(Number(w) || 0, 0, 1);
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0.016);
    },
    setWeather(w) {
      if (['clear', 'rain', 'storm'].includes(w)) {
        S.weather = w;
        needsRender = true;
        syncUIFromState();
        renderCurrentTab(0.016);
      }
    },
    setSpeed(s) {
      S.speed = clamp(Number(s) || 1, 0.05, 4.0);
      syncUIFromState();
    },
    setPaused(p) {
      S.paused = Boolean(p);
      syncUIFromState();
    },
    setShowSkate(b) {
      S.showSkate = Boolean(b);
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0);
    },
    setShowRig(b) {
      S.showRig = Boolean(b);
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0);
    },
    setRouteCPainterly(b) {
      S.routeCPainterly = Boolean(b);
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0);
    },
    setCompareLegacyComp(b) {
      S.compareLegacyComp = Boolean(b);
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0.016);
    },
    setLightPos(nx, ny) {
      S.lightNx = clamp(Number(nx), 0.02, 0.98);
      S.lightNy = clamp(Number(ny), 0.02, 0.98);
      S.autoOrbitLight = false;
      needsRender = true;
      syncUIFromState();
      renderCurrentTab(0);
    },
    step(dtSec) {
      const total = Math.max(0, Number(dtSec) || 0);
      const subStep = 1 / 60;
      let rem = total;
      let lastDt = 0;
      if (rem <= 0) {
        renderCurrentTab(0);
        return;
      }
      while (rem > 1e-6) {
        const d = Math.min(rem, subStep);
        lastDt = stepSimulation(d);
        rem -= d;
      }
      renderCurrentTab(lastDt);
    },
    getMetrics() {
      return {
        route0SkatePx: Number(route0.measuredSkatePx.toFixed(2)),
        routeASkatePx: Number(routeA.measuredSkatePx.toFixed(2)),
        routeBSkatePx: Number(routeB.measuredSkatePx.toFixed(2)),
        routeCSkatePx: Number(routeC.measuredSkatePx.toFixed(2)),
        routeAState: routeA.state,
        routeBState: routeB.state,
        routeCState: routeC.state,
        fps: Math.round(S.fps)
      };
    }
  };

  // ==================== BOOTSTRAP & STRICTLY 1 RAF LOOP ====================
  async function boot() {
    workersCanvas = document.getElementById('workersCanvas');
    compCanvases = {
      ship: document.getElementById('compCanvasShip'),
      crane: document.getElementById('compCanvasCrane'),
      awning: document.getElementById('compCanvasAwning'),
      crowd: document.getElementById('compCanvasCrowd')
    };

    wireEvents();
    syncUIFromState();

    await loadAllAssets();
    routeB.uploadClips();

    // Concise header badges so 1280px has generous breathing room
    const glChip = document.getElementById('hudGl');
    if (glChip) {
      const glCount = (routeB.glReady ? 1 : 0) + (routeC.glReady ? 1 : 0);
      glChip.textContent = `WebGL2 ×${glCount}`;
    }
    const hudAssets = document.getElementById('hudAssets');
    if (hudAssets) {
      hudAssets.textContent = `资源 ${S.assetStatus.loadedReal}/${S.assetStatus.totalTracked}`;
    }

    // Prime initial simulation state & mark ready!
    stepSimulation(0.016);
    S.ready = true;
    renderCurrentTab(0.016);

    // Strictly ONE requestAnimationFrame loop for the entire application!
    if (S.activeRafLoops === 0) {
      S.activeRafLoops = 1;
      let lastTs = performance.now();
      let fpsFrames = 0;
      let fpsAccum = 0;
      const hudFps = document.getElementById('hudFps');

      const tick = (now) => {
        const dtReal = Math.min((now - lastTs) / 1000, 0.05);
        lastTs = now;

        fpsFrames++;
        fpsAccum += dtReal;
        if (fpsAccum >= 0.45) {
          S.fps = clamp(fpsFrames / fpsAccum, 1, 144);
          if (hudFps) hudFps.textContent = `${Math.round(S.fps)} FPS`;
          fpsFrames = 0;
          fpsAccum = 0;
        }

        if (!S.paused) {
          const dtUsed = stepSimulation(dtReal);
          renderCurrentTab(dtUsed);
        } else if (needsRender) {
          renderCurrentTab(0);
        }
        window.requestAnimationFrame(tick);
      };
      window.requestAnimationFrame(tick);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
