/**
 * Starfire (《星火》) — WB2 WebGL2 Cinema Engine (Data-Driven, Zero-Hardcode)
 * =========================================================================
 * Reusable WebGL2 / PixiJS v7 flagship engine loading 100% of scene geometry,
 * lighting keyframes, zones, 3D walk paths, actor sheets, L3 rigid/cloth props,
 * and audio profiles from a manifest JSON (`wb2_manifest.json`).
 *
 * Key Subsystems:
 *  - Single-Ticker Enforcement (stops PIXI.Ticker.shared & system; activeRafLoops === 1)
 *  - M1 v2: 6-Frame Smooth Sun Shadow Interpolation (strictly 2 adjacent keyframes,
 *    0/255 sky leakage) + 0-AA Object-ID Picking & Architecture Highlight + 3D Walk Paths
 *  - M2 v2: Rigid Hardwood Ship Sprite + Pure Cloth SimpleMesh Sail + Anti-Twist Pennant
 *  - M3 v2: 2-Pass GPU Planar Water Reflection (default 0.75x RT, strict Z-order occlusion,
 *    Valve Flowmap ripples, calibrated night soft-knee energy cap, paired GPU benchmark)
 *  - 2.7K Anti-Alias Prefilter (zoom=1.0 RGSS, zoom=2.0 full crispness) + Symmetric Tilt-Shift DoF
 *  - L2 3-Stage Construction + Data-Driven Roof Fire Suppression + Immediate Spark Pruning
 *  - L2 <-> L3 Seamless 0.55s Radial-Blur Camera Dive + 5 Weathers + Ceremonies + M4 Audio Sync
 *
 * Exposes: window.WB2CinemaEngine (with WB2CinemaEngine.create(containerEl, options))
 */
(function (global) {
  'use strict';

  // =========================================================================
  // 1. MATH, TIME-OF-DAY & DATA-NORMALIZATION UTILITIES
  // =========================================================================
  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }
  function lerp(a, b, t) {
    return a + (b - a) * t;
  }
  function lerp3(a, b, t) {
    return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
  }
  function smoothstep(e0, e1, x) {
    const t = clamp((x - e0) / Math.max(e1 - e0, 1e-6), 0, 1);
    return t * t * (3 - 2 * t);
  }
  function norm3(v) {
    const l = Math.hypot(v[0], v[1], v[2]) || 1;
    return [v[0] / l, v[1] / l, v[2] / l];
  }
  function normalizeRect(r, fallbackW, fallbackH) {
    if (!r) return { x: 0, y: 0, w: fallbackW || 1344, h: fallbackH || 756 };
    if (Array.isArray(r)) {
      return {
        x: Number(r[0]) || 0,
        y: Number(r[1]) || 0,
        w: Number(r[2]) || (fallbackW || 1),
        h: Number(r[3]) || (fallbackH || 1),
      };
    }
    return {
      x: Number(r.x) || 0,
      y: Number(r.y) || 0,
      w: Number(r.w ?? r.width) || (fallbackW || 1),
      h: Number(r.h ?? r.height) || (fallbackH || 1),
    };
  }
  function normalizeUV(p, defU, defV) {
    if (!p) return [defU, defV];
    if (Array.isArray(p)) return [Number(p[0]) || defU, Number(p[1]) || defV];
    return [Number(p.u ?? p.x ?? defU), Number(p.v ?? p.y ?? defV)];
  }
  function resolveCoordY(val, H, defaultFrac) {
    if (val == null || !isFinite(Number(val))) return H * (defaultFrac ?? 0.72);
    const n = Number(val);
    return n <= 1.5 ? n * H : n;
  }
  function mulberry32(seed) {
    let a = (seed >>> 0) || 0x1337c0de;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Continuous 24h atmospheric ToD keyframes (universal physical daylight/twilight/night model)
  const TOD_KEYS = [
    {
      h: 0.0, key: [0.11, 0.17, 0.34], shd: [0.048, 0.078, 0.175], rim: [0.24, 0.36, 0.70], rimS: 0.22,
      fog: [0.032, 0.056, 0.138], fogS: 0.36, night: 1.00, cloud: 0.05,
      skyZ: [0.012, 0.022, 0.072], skyH: [0.040, 0.070, 0.172], sunGlow: [0.20, 0.32, 0.65],
      cLit: [0.10, 0.15, 0.30], cShd: [0.024, 0.042, 0.10],
    },
    {
      h: 4.8, key: [0.12, 0.18, 0.35], shd: [0.052, 0.082, 0.18], rim: [0.26, 0.38, 0.72], rimS: 0.22,
      fog: [0.038, 0.062, 0.145], fogS: 0.34, night: 0.96, cloud: 0.08,
      skyZ: [0.016, 0.028, 0.085], skyH: [0.055, 0.085, 0.19], sunGlow: [0.26, 0.38, 0.68],
      cLit: [0.14, 0.18, 0.34], cShd: [0.032, 0.050, 0.115],
    },
    {
      h: 6.25, key: [1.14, 0.94, 0.78], shd: [0.46, 0.54, 0.78], rim: [1.10, 0.66, 0.42], rimS: 0.28,
      fog: [0.44, 0.39, 0.48], fogS: 0.26, night: 0.24, cloud: 0.45,
      skyZ: [0.11, 0.20, 0.46], skyH: [0.96, 0.54, 0.32], sunGlow: [1.34, 0.66, 0.26],
      cLit: [1.14, 0.70, 0.48], cShd: [0.24, 0.22, 0.36],
    },
    {
      h: 8.5, key: [1.08, 1.03, 0.96], shd: [0.64, 0.72, 0.88], rim: [0.88, 0.78, 0.64], rimS: 0.16,
      fog: [0.50, 0.56, 0.70], fogS: 0.18, night: 0.04, cloud: 0.68,
      skyZ: [0.14, 0.36, 0.72], skyH: [0.68, 0.78, 0.86], sunGlow: [1.12, 0.92, 0.68],
      cLit: [1.04, 0.96, 0.86], cShd: [0.40, 0.48, 0.64],
    },
    {
      h: 12.25, key: [1.05, 1.04, 1.02], shd: [0.68, 0.74, 0.86], rim: [0.72, 0.70, 0.66], rimS: 0.08,
      fog: [0.52, 0.60, 0.74], fogS: 0.12, night: 0.00, cloud: 0.80,
      skyZ: [0.12, 0.36, 0.74], skyH: [0.66, 0.78, 0.86], sunGlow: [1.05, 0.96, 0.76],
      cLit: [1.04, 0.99, 0.92], cShd: [0.46, 0.54, 0.68],
    },
    {
      h: 16.0, key: [1.12, 0.96, 0.78], shd: [0.56, 0.64, 0.82], rim: [1.04, 0.72, 0.42], rimS: 0.22,
      fog: [0.48, 0.44, 0.50], fogS: 0.20, night: 0.12, cloud: 0.60,
      skyZ: [0.10, 0.25, 0.58], skyH: [0.92, 0.60, 0.32], sunGlow: [1.30, 0.74, 0.28],
      cLit: [1.12, 0.78, 0.46], cShd: [0.30, 0.30, 0.46],
    },
    {
      h: 18.25, key: [1.18, 0.84, 0.60], shd: [0.38, 0.44, 0.68], rim: [1.14, 0.56, 0.28], rimS: 0.30,
      fog: [0.40, 0.30, 0.38], fogS: 0.28, night: 0.38, cloud: 0.38,
      skyZ: [0.06, 0.13, 0.36], skyH: [0.90, 0.42, 0.24], sunGlow: [1.36, 0.54, 0.20],
      cLit: [1.10, 0.58, 0.32], cShd: [0.18, 0.16, 0.32],
    },
    {
      h: 20.2, key: [0.22, 0.28, 0.48], shd: [0.10, 0.15, 0.30], rim: [0.32, 0.44, 0.76], rimS: 0.24,
      fog: [0.06, 0.09, 0.20], fogS: 0.34, night: 0.86, cloud: 0.12,
      skyZ: [0.018, 0.032, 0.10], skyH: [0.075, 0.105, 0.24], sunGlow: [0.28, 0.36, 0.68],
      cLit: [0.18, 0.24, 0.42], cShd: [0.04, 0.06, 0.14],
    },
    {
      h: 22.4, key: [0.12, 0.18, 0.36], shd: [0.052, 0.084, 0.185], rim: [0.24, 0.36, 0.70], rimS: 0.22,
      fog: [0.034, 0.058, 0.142], fogS: 0.36, night: 0.99, cloud: 0.05,
      skyZ: [0.012, 0.022, 0.072], skyH: [0.040, 0.070, 0.172], sunGlow: [0.20, 0.32, 0.65],
      cLit: [0.10, 0.15, 0.30], cShd: [0.024, 0.042, 0.10],
    },
    {
      h: 24.0, key: [0.11, 0.17, 0.34], shd: [0.048, 0.078, 0.175], rim: [0.24, 0.36, 0.70], rimS: 0.22,
      fog: [0.032, 0.056, 0.138], fogS: 0.36, night: 1.00, cloud: 0.05,
      skyZ: [0.012, 0.022, 0.072], skyH: [0.040, 0.070, 0.172], sunGlow: [0.20, 0.32, 0.65],
      cLit: [0.10, 0.15, 0.30], cShd: [0.024, 0.042, 0.10],
    },
  ];

  function evalTodPalette(hour) {
    const h = ((Number(hour) % 24) + 24) % 24;
    let i0 = 0;
    for (let i = 0; i < TOD_KEYS.length - 1; i++) {
      if (h >= TOD_KEYS[i].h && h <= TOD_KEYS[i + 1].h) {
        i0 = i;
        break;
      }
    }
    const a = TOD_KEYS[i0];
    const b = TOD_KEYS[Math.min(i0 + 1, TOD_KEYS.length - 1)];
    const span = Math.max(b.h - a.h, 1e-6);
    const t = smoothstep(0, 1, (h - a.h) / span);
    return {
      hour: h,
      keyTint: lerp3(a.key, b.key, t),
      shadowTint: lerp3(a.shd, b.shd, t),
      rimColor: lerp3(a.rim, b.rim, t),
      rimStrength: lerp(a.rimS, b.rimS, t),
      fogColor: lerp3(a.fog, b.fog, t),
      fogStrength: lerp(a.fogS, b.fogS, t),
      nightFactor: lerp(a.night, b.night, t),
      cloudStrength: lerp(a.cloud, b.cloud, t),
      skyZenith: lerp3(a.skyZ, b.skyZ, t),
      skyHorizon: lerp3(a.skyH, b.skyH, t),
      sunGlow: lerp3(a.sunGlow, b.sunGlow, t),
      cloudLit: lerp3(a.cLit, b.cLit, t),
      cloudShd: lerp3(a.cShd, b.cShd, t),
    };
  }

  /**
   * 6-Frame Smooth Shadow Interpolation (M1 v2)
   * Strictly mixes ONLY the 2 adjacent keyframes (k0, k1) from manifest.sunKeyframes!
   * Guarantee: weightsAm[0..2] + weightsPm[0..2] sum to 1.0, and at most 2 adjacent channels are non-zero.
   */
  function compute6FrameSunWeights(hour, sortedKeyframes) {
    const h = ((Number(hour) % 24) + 24) % 24;
    const weightsAm = [0, 0, 0];
    const weightsPm = [0, 0, 0];

    if (!sortedKeyframes || !sortedKeyframes.length) {
      weightsAm[1] = 1.0;
      return {
        weightsAm,
        weightsPm,
        t: 0,
        activeKeyframes: ['default'],
        azimuthDeg: 140,
        elevationDeg: 45,
        sunDir: norm3([0.3, -0.5, 0.8]),
        sunScreenPos: [0.5, 0.1],
        sunShadowStrength: 0.75,
      };
    }

    const n = sortedKeyframes.length;
    let k0 = sortedKeyframes[0];
    let k1 = sortedKeyframes[0];
    let t = 0.0;

    if (h <= sortedKeyframes[0].hour) {
      k0 = sortedKeyframes[0];
      k1 = sortedKeyframes[0];
      t = 0.0;
    } else if (h >= sortedKeyframes[n - 1].hour) {
      k0 = sortedKeyframes[n - 1];
      k1 = sortedKeyframes[n - 1];
      t = 0.0;
    } else {
      for (let i = 0; i < n - 1; i++) {
        if (h >= sortedKeyframes[i].hour && h <= sortedKeyframes[i + 1].hour) {
          k0 = sortedKeyframes[i];
          k1 = sortedKeyframes[i + 1];
          const span = Math.max(k1.hour - k0.hour, 1e-6);
          const rawT = clamp((h - k0.hour) / span, 0, 1);
          t = smoothstep(0, 1, rawT);
          break;
        }
      }
    }

    const addWeight = (kf, w) => {
      if (w <= 0) return;
      const ch = clamp(Math.round(Number(kf.channel) || 0), 0, 2);
      if (String(kf.pack || 'am').toLowerCase() === 'pm') weightsPm[ch] += w;
      else weightsAm[ch] += w;
    };

    if (k0 === k1 || t <= 0.000001) {
      addWeight(k0, 1.0);
      t = 0.0;
    } else if (t >= 0.999999) {
      addWeight(k1, 1.0);
      t = 1.0;
    } else {
      addWeight(k0, 1.0 - t);
      addWeight(k1, t);
    }

    const az = lerp(Number(k0.azimuthDeg ?? 90), Number(k1.azimuthDeg ?? 90), t);
    const el = lerp(Number(k0.elevationDeg ?? 35), Number(k1.elevationDeg ?? 35), t);
    const azRad = (az * Math.PI) / 180;
    const elRad = (el * Math.PI) / 180;
    const sunDir = norm3([
      Math.cos(elRad) * Math.sin(azRad),
      -Math.sin(elRad),
      Math.max(0.18, Math.cos(elRad) * Math.cos(azRad)),
    ]);

    // Map sunrise->sunset across screen X cleanly
    const daySpan = Math.max(sortedKeyframes[n - 1].hour - sortedKeyframes[0].hour, 1);
    const dayFrac = clamp((h - sortedKeyframes[0].hour) / daySpan, 0, 1);
    const sunScreenPos = [
      lerp(0.82, 0.18, dayFrac),
      lerp(0.18, 0.04, Math.sin(dayFrac * Math.PI)),
    ];

    // Smoothly attenuate directional sun shadow before dawn and after dusk
    const dawnGate = smoothstep(sortedKeyframes[0].hour - 1.1, sortedKeyframes[0].hour + 0.15, h);
    const duskGate = 1.0 - smoothstep(sortedKeyframes[n - 1].hour - 0.15, sortedKeyframes[n - 1].hour + 1.1, h);
    const lowSunDrama = lerp(0.95, 0.72, Math.sin(dayFrac * Math.PI));
    const sunShadowStrength = clamp(dawnGate * duskGate * lowSunDrama, 0.0, 1.0);

    return {
      weightsAm,
      weightsPm,
      t,
      activeKeyframes: k0 === k1 ? [k0.label || String(k0.hour)] : [k0.label || String(k0.hour), k1.label || String(k1.hour)],
      azimuthDeg: az,
      elevationDeg: el,
      sunDir,
      sunScreenPos,
      sunShadowStrength,
    };
  }

  /** Normalize 3D projected route points so u, v, px, depth, perspectiveScale, t always exist */
  function normalizeRoute(route, W, H) {
    const rawPts = Array.isArray(route.points) ? route.points : [];
    if (!rawPts.length) return null;
    const pts = rawPts.map((p) => {
      const px0 = Array.isArray(p.px) ? Number(p.px[0]) : (Number(p.u) || 0) * W;
      const py0 = Array.isArray(p.px) ? Number(p.px[1]) : (Number(p.v) || 0) * H;
      const u = p.u != null ? Number(p.u) : px0 / W;
      const v = p.v != null ? Number(p.v) : py0 / H;
      return {
        u,
        v,
        px: [px0, py0],
        depth: p.depth != null ? Number(p.depth) : 0.5,
        perspectiveScale: p.perspectiveScale != null ? Number(p.perspectiveScale) : (p.scale != null ? Number(p.scale) : 1.0),
        t: p.t != null ? Number(p.t) : null,
        occluderId: p.occluderId != null ? Number(p.occluderId) : (route.occluderId != null ? Number(route.occluderId) : 0),
      };
    });

    if (pts.some((p) => p.t == null || !isFinite(p.t))) {
      let acc = 0;
      const lens = [0];
      for (let i = 1; i < pts.length; i++) {
        acc += Math.hypot(pts[i].px[0] - pts[i - 1].px[0], pts[i].px[1] - pts[i - 1].px[1]);
        lens.push(acc);
      }
      const total = Math.max(acc, 1e-6);
      for (let i = 0; i < pts.length; i++) pts[i].t = lens[i] / total;
    }

    return {
      id: route.id || 'route',
      label: route.label || route.id || 'Route',
      zh: route.zh || route.label || route.id || '',
      color: route.color || '#ffd46e',
      occluderId: Number(route.occluderId) || 0,
      points: pts,
    };
  }

  function sampleRouteAt(route, tRaw) {
    const pts = route.points;
    const t = clamp(tRaw, 0, 1);
    if (pts.length === 1) {
      return { ...pts[0], dirX: 1, dirY: 0 };
    }
    if (t <= pts[0].t) {
      return { ...pts[0], dirX: pts[1].px[0] - pts[0].px[0], dirY: pts[1].px[1] - pts[0].px[1] };
    }
    const last = pts.length - 1;
    if (t >= pts[last].t) {
      return { ...pts[last], dirX: pts[last].px[0] - pts[last - 1].px[0], dirY: pts[last].px[1] - pts[last - 1].px[1] };
    }
    let lo = 0;
    let hi = last;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >> 1;
      if (pts[mid].t <= t) lo = mid;
      else hi = mid;
    }
    const a = pts[lo];
    const b = pts[hi];
    const f = (t - a.t) / Math.max(b.t - a.t, 1e-6);
    return {
      u: lerp(a.u, b.u, f),
      v: lerp(a.v, b.v, f),
      px: [lerp(a.px[0], b.px[0], f), lerp(a.px[1], b.px[1], f)],
      depth: lerp(a.depth, b.depth, f),
      perspectiveScale: lerp(a.perspectiveScale, b.perspectiveScale, f),
      occluderId: f < 0.5 ? a.occluderId : b.occluderId,
      dirX: b.px[0] - a.px[0],
      dirY: b.px[1] - a.px[1],
    };
  }

  /**
   * Build deterministic ping-pong + pause timeline for an actor along [0.02, 0.98].
   * Guarantees zero walking-in-place during pauses and exact reproducibility at any simTime.
   */
  function buildActorTimeline(speed, pauseAtRaw, defaultPauseSec, tMinRaw, tMaxRaw) {
    const spd = Math.max(0.005, Number(speed) || 0.05);
    const pSec = Math.max(0, Number(pauseSecVal(defaultPauseSec)));
    const tMin = clamp(tMinRaw != null ? Number(tMinRaw) : 0.02, 0.01, 0.95);
    const tMax = clamp(tMaxRaw != null ? Number(tMaxRaw) : 0.98, tMin + 0.04, 0.99);
    const stops = [];
    if (Array.isArray(pauseAtRaw)) {
      for (const item of pauseAtRaw) {
        if (typeof item === 'number' && isFinite(item)) {
          stops.push({ t: clamp(item, tMin + 0.01, tMax - 0.01), sec: pSec || 1.6 });
        } else if (item && typeof item === 'object' && isFinite(Number(item.t))) {
          stops.push({ t: clamp(Number(item.t), tMin + 0.01, tMax - 0.01), sec: Math.max(0, Number(item.sec ?? pSec) || 1.6) });
        }
      }
    }
    stops.sort((a, b) => a.t - b.t);

    const segs = [];
    let curTime = 0;
    const addMove = (t0, t1, dirSign) => {
      const dist = Math.abs(t1 - t0);
      if (dist < 1e-5) return;
      const dur = dist / spd;
      segs.push({ kind: 'move', tStart: curTime, tEnd: curTime + dur, a: t0, b: t1, dir: dirSign });
      curTime += dur;
    };
    const addPause = (tPos, dur, dirSign) => {
      if (dur <= 0.001) return;
      segs.push({ kind: 'pause', tStart: curTime, tEnd: curTime + dur, a: tPos, b: tPos, dir: dirSign });
      curTime += dur;
    };

    // Forward leg
    let pos = tMin;
    for (let i = 0; i < stops.length; i++) {
      addMove(pos, stops[i].t, 1);
      addPause(stops[i].t, stops[i].sec, 1);
      pos = stops[i].t;
    }
    addMove(pos, tMax, 1);
    if (pSec > 0 && stops.length === 0) addPause(tMax, pSec * 0.5, 1);

    // Return leg
    pos = tMax;
    for (let i = stops.length - 1; i >= 0; i--) {
      addMove(pos, stops[i].t, -1);
      addPause(stops[i].t, stops[i].sec, -1);
      pos = stops[i].t;
    }
    addMove(pos, tMin, -1);
    if (pSec > 0 && stops.length === 0) addPause(tMin, pSec * 0.5, -1);

    return { segs, totalDuration: Math.max(curTime, 0.1) };
  }
  function pauseSecVal(v) {
    return (v == null || !isFinite(Number(v))) ? 0 : Number(v);
  }

  function evalActorTimeline(timeline, tSec, startFrac, initialDir) {
    const dur = timeline.totalDuration;
    const offset = clamp(Number(startFrac) || 0, 0, 1) * (dur * 0.5) + (initialDir < 0 ? dur * 0.5 : 0);
    const local = (((tSec + offset) % dur) + dur) % dur;
    const segs = timeline.segs;
    for (let i = 0; i < segs.length; i++) {
      const s = segs[i];
      if (local <= s.tEnd || i === segs.length - 1) {
        if (s.kind === 'pause') {
          return { tArc: s.a, isPaused: true, dir: s.dir, segTime: local - s.tStart };
        }
        const f = clamp((local - s.tStart) / Math.max(s.tEnd - s.tStart, 1e-6), 0, 1);
        return { tArc: lerp(s.a, s.b, f), isPaused: false, dir: s.dir, segTime: local - s.tStart };
      }
    }
    return { tArc: 0.5, isPaused: true, dir: 1, segTime: 0 };
  }

  /** Normalize Object-ID legend JSON of any shape into Map<int, { id, key, label, zh, color }> */
  function normalizeObjectIdLegend(raw) {
    const map = new Map();
    if (!raw) return map;
    const src = raw.classes || raw.objects || raw.legend || raw;
    if (Array.isArray(src)) {
      for (const item of src) {
        if (!item || item.id == null) continue;
        const id = Math.round(Number(item.id));
        if (!isFinite(id) || id <= 0) continue;
        map.set(id, {
          ...item,
          id,
          key: item.key || item.name || ('id_' + id),
          label: item.label || item.name || item.zh || ('Object ' + id),
          zh: item.zh || item.label || item.name || ('地标 ' + id),
        });
      }
    } else if (typeof src === 'object') {
      for (const [k, item] of Object.entries(src)) {
        const id = item && item.id != null ? Math.round(Number(item.id)) : Math.round(Number(k));
        if (!isFinite(id) || id <= 0) continue;
        if (typeof item === 'string') {
          map.set(id, { id, key: 'id_' + id, label: item, zh: item });
        } else if (item && typeof item === 'object') {
          map.set(id, {
            ...item,
            id,
            key: item.key || item.name || ('id_' + id),
            label: item.label || item.name || item.zh || ('Object ' + id),
            zh: item.zh || item.label || item.name || ('地标 ' + id),
          });
        }
      }
    }
    return map;
  }

  // =========================================================================
  // 2. PROCEDURAL TEXTURES & FALLBACK SYNTHESIZERS
  // =========================================================================
  function makeSolidTex(r, g, b, a, nearest) {
    const c = document.createElement('canvas');
    c.width = 4; c.height = 4;
    const ctx = c.getContext('2d');
    ctx.fillStyle = `rgba(${r},${g},${b},${a})`;
    ctx.fillRect(0, 0, 4, 4);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR;
    tex.baseTexture.mipmap = PIXI.MIPMAP_MODES.OFF;
    return tex;
  }

  function makePixiTex(img, nearest, repeat) {
    if (!img) return null;
    const tex = PIXI.Texture.from(img);
    tex.baseTexture.scaleMode = nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR;
    tex.baseTexture.mipmap = PIXI.MIPMAP_MODES.OFF;
    tex.baseTexture.wrapMode = repeat ? PIXI.WRAP_MODES.REPEAT : PIXI.WRAP_MODES.CLAMP;
    return tex;
  }

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('Failed to load image: ' + url));
      img.src = url;
    });
  }

  function createProceduralCloudsTex() {
    const W = 512, H = 256;
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const ctx = c.getContext('2d');
    ctx.clearRect(0, 0, W, H);
    const rng = mulberry32(88421);
    for (let i = 0; i < 42; i++) {
      const cx = rng() * W;
      const cy = 28 + rng() * (H - 64);
      const rx = 38 + rng() * 78;
      const ry = 14 + rng() * 28;
      const a = 0.08 + rng() * 0.14;
      for (const wrapX of [-W, 0, W]) {
        const g = ctx.createRadialGradient(cx + wrapX, cy, rx * 0.1, cx + wrapX, cy, rx);
        g.addColorStop(0, `rgba(255,250,242,${a})`);
        g.addColorStop(0.55, `rgba(232,230,234,${a * 0.55})`);
        g.addColorStop(1, 'rgba(220,225,235,0)');
        ctx.save();
        ctx.translate(cx + wrapX, cy);
        ctx.scale(1, ry / rx);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(0, 0, rx, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
    return tex;
  }

  function createProceduralCanvasGrainTex() {
    const S = 256;
    const c = document.createElement('canvas');
    c.width = S; c.height = S;
    const ctx = c.getContext('2d');
    const img = ctx.createImageData(S, S);
    const d = img.data;
    const rng = mulberry32(42191);
    for (let y = 0; y < S; y++) {
      const warp = Math.sin(y * Math.PI * 0.5) * 10;
      for (let x = 0; x < S; x++) {
        const weft = Math.sin(x * Math.PI * 0.5) * 10;
        const n = (rng() - 0.5) * 24;
        const v = clamp(Math.round(128 + warp + weft + n), 0, 255);
        const idx = (y * S + x) * 4;
        d[idx] = d[idx + 1] = d[idx + 2] = v;
        d[idx + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
    return tex;
  }

  function createRadialGlowTex(size, stops) {
    const c = document.createElement('canvas');
    c.width = size; c.height = size;
    const ctx = c.getContext('2d');
    const r = size * 0.5;
    const g = ctx.createRadialGradient(r, r, 0, r, r, r);
    for (let i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, size, size);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function createSmokeTex() {
    const S = 96;
    const c = document.createElement('canvas');
    c.width = S; c.height = S;
    const ctx = c.getContext('2d');
    const rng = mulberry32(5513);
    for (let i = 0; i < 7; i++) {
      const cx = S * 0.5 + (rng() - 0.5) * 20;
      const cy = S * 0.5 + (rng() - 0.5) * 20;
      const r = 22 + rng() * 18;
      const g = ctx.createRadialGradient(cx, cy, 2, cx, cy, r);
      g.addColorStop(0, 'rgba(255,255,255,0.38)');
      g.addColorStop(0.55, 'rgba(235,235,240,0.16)');
      g.addColorStop(1, 'rgba(220,220,230,0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
    }
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function createRainTex() {
    const c = document.createElement('canvas');
    c.width = 12; c.height = 64;
    const ctx = c.getContext('2d');
    const g = ctx.createLinearGradient(0, 0, 0, 64);
    g.addColorStop(0, 'rgba(220,235,255,0)');
    g.addColorStop(0.35, 'rgba(225,240,255,0.65)');
    g.addColorStop(0.85, 'rgba(255,255,255,0.92)');
    g.addColorStop(1, 'rgba(220,235,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(5, 0, 2, 64);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function createSnowTex(bokeh) {
    const S = 32;
    const c = document.createElement('canvas');
    c.width = S; c.height = S;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(S / 2, S / 2, bokeh ? 2 : 0.5, S / 2, S / 2, S * 0.46);
    g.addColorStop(0, 'rgba(255,255,255,0.95)');
    g.addColorStop(bokeh ? 0.65 : 0.42, bokeh ? 'rgba(230,242,255,0.45)' : 'rgba(238,246,255,0.72)');
    g.addColorStop(1, 'rgba(220,236,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, S, S);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function createLeafTex() {
    const c = document.createElement('canvas');
    c.width = 24; c.height = 24;
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.moveTo(12, 2);
    ctx.quadraticCurveTo(21, 9, 12, 22);
    ctx.quadraticCurveTo(3, 9, 12, 2);
    ctx.closePath();
    ctx.fill();
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function createSkyLanternTex() {
    const W = 48, H = 60;
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const ctx = c.getContext('2d');
    const halo = ctx.createRadialGradient(W * 0.5, H * 0.52, 2, W * 0.5, H * 0.52, 23);
    halo.addColorStop(0.0, 'rgba(255,236,162,0.95)');
    halo.addColorStop(0.42, 'rgba(255,164,48,0.48)');
    halo.addColorStop(1.0, 'rgba(255,90,14,0)');
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, W, H);
    ctx.beginPath();
    ctx.moveTo(W * 0.5 - 6.5, 13);
    ctx.quadraticCurveTo(W * 0.5, 9, W * 0.5 + 6.5, 13);
    ctx.quadraticCurveTo(W * 0.5 + 9.5, 27, W * 0.5 + 6, 41);
    ctx.lineTo(W * 0.5 - 6, 41);
    ctx.quadraticCurveTo(W * 0.5 - 9.5, 27, W * 0.5 - 6.5, 13);
    ctx.closePath();
    const body = ctx.createLinearGradient(0, 11, 0, 42);
    body.addColorStop(0, '#ff9c2c');
    body.addColorStop(0.5, '#ffd978');
    body.addColorStop(1, '#fffceb');
    ctx.fillStyle = body;
    ctx.fill();
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function createFallbackPennantTex() {
    const W = 192, H = 56;
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const ctx = c.getContext('2d');
    ctx.beginPath();
    ctx.moveTo(3, 5);
    ctx.quadraticCurveTo(W * 0.45, 7, W - 4, 11);
    ctx.lineTo(W - 34, H * 0.5);
    ctx.lineTo(W - 4, H - 11);
    ctx.quadraticCurveTo(W * 0.45, H - 7, 3, H - 5);
    ctx.closePath();
    ctx.clip();
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, '#7b1e19');
    g.addColorStop(0.4, '#b83526');
    g.addColorStop(1, '#681813');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#e6b655';
    ctx.fillRect(3, 9, W - 9, 3);
    ctx.fillRect(3, H - 12, W - 9, 3);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  function buildLightningTree(seed, W, H, centerXFrac) {
    const rng = mulberry32(seed);
    const segs = [];
    function subdiv(x0, y0, x1, y1, depth, jitter, thick) {
      if (depth <= 0) {
        segs.push({ x0, y0, x1, y1, thick });
        return;
      }
      const mx = (x0 + x1) * 0.5 + (rng() - 0.5) * jitter;
      const my = (y0 + y1) * 0.5 + (rng() - 0.5) * jitter * 0.32;
      subdiv(x0, y0, mx, my, depth - 1, jitter * 0.55, thick);
      subdiv(mx, my, x1, y1, depth - 1, jitter * 0.55, thick);
      if (thick >= 0.68 && depth >= 2 && rng() < 0.72) {
        const dir = rng() < 0.5 ? -1 : 1;
        const bx = mx + dir * (36 + rng() * 78);
        const by = Math.min(H * 0.40, my + 38 + rng() * 74);
        subdiv(mx, my, bx, by, depth - 1, jitter * 0.45, thick * 0.52);
      }
    }
    const cx = clamp(centerXFrac ?? 0.52, 0.18, 0.84) * W;
    subdiv(cx, 0, cx + (rng() - 0.5) * 65, H * 0.34, 4, 72, 1.0);
    const bx2 = clamp(cx + (cx > W * 0.55 ? -W * 0.24 : W * 0.24), W * 0.14, W * 0.88);
    subdiv(bx2, 0, bx2 + (rng() - 0.5) * 52, H * 0.30, 4, 62, 0.78);
    return segs;
  }

  function drawLightningSegs(gfx, segs, intensity, mirrorY, mirrorScaleY) {
    gfx.clear();
    if (intensity <= 0.005 || !segs || !segs.length) return;
    const passes = mirrorY != null
      ? [
          { wMul: 18.0, color: 0x54c6ff, alpha: 0.22 * intensity },
          { wMul: 8.0,  color: 0xb4eeff, alpha: 0.52 * intensity },
          { wMul: 3.0,  color: 0xffffff, alpha: 0.85 * intensity },
        ]
      : [
          { wMul: 20.0, color: 0x72b6ff, alpha: 0.22 * intensity },
          { wMul: 8.5,  color: 0xbce8ff, alpha: 0.58 * intensity },
          { wMul: 2.8,  color: 0xffffff, alpha: 0.96 * intensity },
        ];
    for (let p = 0; p < passes.length; p++) {
      const pass = passes[p];
      for (let i = 0; i < segs.length; i++) {
        const s = segs[i];
        let y0 = s.y0;
        let y1 = s.y1;
        if (mirrorY != null) {
          y0 = mirrorY + (mirrorY - s.y0) * mirrorScaleY;
          y1 = mirrorY + (mirrorY - s.y1) * mirrorScaleY;
        }
        gfx.lineStyle(Math.max(1.0, pass.wMul * s.thick), pass.color, Math.min(1.0, pass.alpha * (0.68 + 0.32 * s.thick)));
        gfx.moveTo(s.x0, y0);
        gfx.lineTo(s.x1, y1);
      }
    }
  }

  // =========================================================================
  // 3. WEBGL2 / GLSL SHADERS
  // =========================================================================
  const BASE_VERT = `
    precision highp float;
    attribute vec2 aVertexPosition;
    attribute vec2 aUvs;
    uniform mat3 translationMatrix;
    uniform mat3 projectionMatrix;
    varying vec2 vUv;
    void main(void) {
      vUv = aUvs;
      vec3 pos = projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0);
      gl_Position = vec4(pos.xy, 0.0, 1.0);
    }
  `;

  const GLSL_COMMON = `
    float hash21(vec2 p) {
      p = fract(p * vec2(123.34, 456.21));
      p += dot(p, p + 45.32);
      return fract(p.x * p.y);
    }
    float vnoise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      vec2 u = f * f * (3.0 - 2.0 * f);
      return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
        u.y
      );
    }
    float fbm2(vec2 p) {
      mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
      float v = 0.56 * vnoise(p);
      p = rot * p * 2.04 + vec2(11.7, 5.3);
      v += 0.29 * vnoise(p);
      p = rot * p * 2.06 + vec2(3.1, 17.9);
      v += 0.15 * vnoise(p);
      return v;
    }
    float unpackRG16(vec3 d) {
      return (d.r * 65280.0 + d.g * 255.0) / 65535.0;
    }
    vec2 packRG16(float v) {
      float q = floor(clamp(v, 0.0, 1.0) * 65535.0 + 0.5);
      float hi = floor(q / 256.0);
      float lo = q - hi * 256.0;
      return vec2(hi / 255.0, lo / 255.0);
    }
    vec3 encodeHDR(vec3 col) {
      vec3 c = max(col, vec3(0.0));
      return clamp(c / (vec3(1.0) + c), 0.0, 0.992);
    }
    vec3 decodeHDR(vec3 enc) {
      vec3 c = clamp(enc, 0.0, 0.988);
      return c / max(vec3(1.0) - c, vec3(0.012));
    }
    // Data-agnostic deterministic semantic palette for any integer Object-ID >= 1
    vec3 idColor(float id) {
      float h = fract(id * 0.61803398875 + 0.13);
      vec3 k = abs(fract(vec3(h, h + 0.3333, h + 0.6667)) * 6.0 - 3.0) - 1.0;
      return mix(vec3(0.55), clamp(k, 0.0, 1.0), 0.78);
    }
  `;

  const REVEAL_MASK_GLSL = `
    float evalRevealMask(vec2 localUv, float progress, float seed, out float edgeBand) {
      if (progress >= 0.999) { edgeBand = 0.0; return 1.0; }
      if (progress <= 0.001) { edgeBand = 0.0; return 0.0; }
      vec2 rel = (localUv - vec2(0.5, 0.58)) * vec2(1.15, 1.05);
      float dist = length(rel);
      float n = fbm2(localUv * 6.5 + vec2(seed * 7.3, seed * 3.1));
      float field = dist * 0.78 + n * 0.28;
      float front = progress * 1.38 - 0.14;
      float m = smoothstep(front + 0.16, front - 0.14, field);
      float band = exp(-pow((field - front) / 0.085, 2.0)) * sin(progress * 3.14159265);
      edgeBand = clamp(band, 0.0, 1.0);
      return m;
    }
  `;

  const CHANNEL_COMP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uPrevTex;
    uniform sampler2D uZoneTex;
    uniform sampler2D uZoneAlphaTex;
    uniform vec4  uZoneRect;
    uniform float uProgress;
    uniform float uSeed;
    uniform int   uMode;
    ${GLSL_COMMON}
    ${REVEAL_MASK_GLSL}
    void main(void) {
      vec4 prev = texture2D(uPrevTex, vUv);
      vec2 loc = (vUv - uZoneRect.xy) / max(uZoneRect.zw, vec2(0.0001));
      if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0 || uProgress <= 0.001) {
        gl_FragColor = prev;
        return;
      }
      vec4 zt = texture2D(uZoneTex, loc);
      float maskA = texture2D(uZoneAlphaTex, loc).a;
      float srcA = min(zt.a, maskA);
      vec3 zStraight = (zt.a > 0.004) ? clamp(zt.rgb / max(zt.a, 0.004), 0.0, 1.0) : zt.rgb;
      float edgeBand = 0.0;
      float rMask = evalRevealMask(loc, uProgress, uSeed, edgeBand);
      float a = clamp(srcA * rMask, 0.0, 1.0);
      if (uMode == 0) {
        vec3 col = mix(prev.rgb, zStraight, a);
        col += vec3(0.95, 0.72, 0.30) * (edgeBand * srcA * 0.26);
        gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
      } else if (uMode == 1) {
        vec3 nPrev = prev.rgb * 2.0 - 1.0;
        vec3 nZone = zStraight * 2.0 - 1.0;
        vec3 nOut = normalize(mix(nPrev, nZone, a));
        gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
      } else if (uMode == 2) {
        vec3 emi = mix(prev.rgb, zStraight, a);
        emi += vec3(1.0, 0.72, 0.24) * (edgeBand * srcA * 0.22);
        gl_FragColor = vec4(clamp(emi, 0.0, 1.0), 1.0);
      } else {
        // Mode 3: shadow mix / cutout mask accumulation in R channel
        float curW = max(prev.r, a * uSeed);
        gl_FragColor = vec4(curW, curW, curW, 1.0);
      }
    }
  `;

  const DEPTH_COMP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uPrevDepth;
    uniform sampler2D uZoneDepth;
    uniform sampler2D uZoneAlphaTex;
    uniform vec4  uZoneRect;
    uniform float uProgress;
    uniform float uSeed;
    ${GLSL_COMMON}
    ${REVEAL_MASK_GLSL}
    void main(void) {
      vec4 prev = texture2D(uPrevDepth, vUv);
      vec2 loc = (vUv - uZoneRect.xy) / max(uZoneRect.zw, vec2(0.0001));
      if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0 || uProgress <= 0.001) {
        gl_FragColor = prev;
        return;
      }
      vec4 zd = texture2D(uZoneDepth, loc);
      float maskA = texture2D(uZoneAlphaTex, loc).a;
      float edgeBand = 0.0;
      float rMask = evalRevealMask(loc, uProgress, uSeed, edgeBand);
      float effA = min(zd.a, maskA) * rMask;
      float dPrev = unpackRG16(prev.rgb);
      float dZone = unpackRG16(zd.rgb);
      float dOut = (effA > 0.34) ? dZone : dPrev;
      gl_FragColor = vec4(packRG16(dOut), 0.0, 1.0);
    }
  `;

  const PLANE0_SKY_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uCloudTex;
    uniform float uTime;
    uniform float uHorizonY;
    uniform vec2  uParallaxUv;
    uniform vec3  uSkyZenith;
    uniform vec3  uSkyHorizon;
    uniform vec3  uSunGlowCol;
    uniform vec2  uSunScreenPos;
    uniform vec3  uCloudLitCol;
    uniform vec3  uCloudShdCol;
    uniform float uCloudOpacity;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uBoltX;
    uniform float uBoltSeed;
    ${GLSL_COMMON}

    float boltOffset(float t, float seed) {
      float s1 = floor(t * 7.0);
      float f1 = fract(t * 7.0);
      float j1 = mix(hash21(vec2(s1, seed)) - 0.5, hash21(vec2(s1 + 1.0, seed)) - 0.5, f1);
      float s2 = floor(t * 19.0);
      float f2 = fract(t * 19.0);
      float j2 = mix(hash21(vec2(s2, seed + 17.3)) - 0.5, hash21(vec2(s2 + 1.0, seed + 17.3)) - 0.5, f2);
      return j1 * 0.045 + j2 * 0.014;
    }

    void main(void) {
      vec2 uv = vUv + uParallaxUv;
      float hDiv = max(uHorizonY, 0.22);
      float skyT = clamp(uv.y / hDiv, 0.0, 1.0);
      vec3 sky = mix(uSkyZenith, uSkyHorizon, pow(skyT, 0.78));

      // Overcast weather darkening in sky
      float overcast = clamp(uRainFactor * 0.65 + uStormFactor * 0.92 + uSnowFactor * 0.55 + uRaidFactor * 0.55, 0.0, 0.95);
      vec3 ovCol = mix(vec3(0.28, 0.34, 0.44), vec3(0.08, 0.12, 0.22), max(uNightFactor, uStormFactor * 0.75));
      sky = mix(sky, ovCol, overcast * 0.72);

      // Sun halo (suppressed in overcast/night)
      vec2 dSun = vec2((uv.x - uSunScreenPos.x) * 1.45, (uv.y - uSunScreenPos.y) * 2.4);
      float sunHalo = exp(-dot(dSun, dSun) * 3.8);
      float sunCore = exp(-dot(dSun, dSun) * 36.0);
      float clearVis = clamp(1.0 - overcast * 1.05, 0.02, 1.0);
      sky += uSunGlowCol * (sunHalo * 0.48 + sunCore * 0.40) * clearVis * (1.0 - uNightFactor * 0.72);

      // Raid warm ember sky band
      if (uRaidFactor > 0.01) {
        float warBand = smoothstep(0.02, hDiv * 0.85, uv.y) * smoothstep(hDiv * 1.2, hDiv * 0.55, uv.y);
        sky += vec3(0.34, 0.085, 0.032) * (warBand * uRaidFactor * 0.68);
      }

      // Stars on clear night sky
      float starVis = smoothstep(0.52, 0.94, uNightFactor) * clamp(1.0 - overcast * 1.1, 0.0, 1.0);
      if (starVis > 0.01 && uv.y < hDiv) {
        vec2 sg = uv * vec2(220.0, 124.0);
        vec2 cell = floor(sg);
        vec2 f = fract(sg) - 0.5;
        float rnd = hash21(cell);
        if (rnd > 0.956) {
          vec2 jit = vec2(hash21(cell + 13.7) - 0.5, hash21(cell + 29.1) - 0.5) * 0.55;
          float d = length(f - jit);
          float tw = 0.55 + 0.45 * sin(uTime * (2.2 + rnd * 5.0) + rnd * 90.0);
          float st = exp(-d * d * 42.0) * tw * smoothstep(hDiv * 0.92, 0.02, uv.y);
          sky += mix(vec3(0.74, 0.86, 1.0), vec3(1.0, 0.92, 0.76), hash21(cell + 7.1)) * (st * starVis * 0.95);
        }
      }

      // Dual drifting cloud bands
      if (uv.y < hDiv * 1.25) {
        vec2 cUv1 = vec2(fract(uv.x * 1.2 + uTime * 0.008), clamp(uv.y / (hDiv * 1.2), 0.02, 0.98));
        vec2 cUv2 = vec2(fract(uv.x * 1.85 - uTime * 0.005 + 0.37), clamp(uv.y / (hDiv * 1.2), 0.02, 0.98));
        float c1 = texture2D(uCloudTex, cUv1).a;
        float c2 = texture2D(uCloudTex, cUv2).a;
        float cDen = clamp((c1 * 0.65 + c2 * 0.50) * (uCloudOpacity + overcast * 0.45), 0.0, 0.92);
        vec3 cCol = mix(uCloudShdCol, uCloudLitCol, clamp(c1 * 0.8 + (1.0 - skyT) * 0.3, 0.0, 1.0));
        cCol += vec3(0.45, 0.65, 1.05) * (uLightningFlash * 0.45);
        sky = mix(sky, cCol, cDen * smoothstep(hDiv * 1.2, hDiv * 0.35, uv.y));
      }

      // Forked L2 sky lightning bolt
      if (uLightningFlash > 0.01 && uv.y < hDiv * 1.1) {
        float bt = clamp(uv.y / max(hDiv, 0.18), 0.0, 1.0);
        float bx = uBoltX + boltOffset(bt, uBoltSeed);
        float dist = abs(uv.x - bx);
        float core = exp(-dist * dist * 165000.0);
        float glow = exp(-dist * dist * 5500.0);
        float boltFade = smoothstep(1.0, 0.72, bt);
        sky += vec3(0.58, 0.82, 1.25) * (glow * 0.62 * uLightningFlash * boltFade);
        sky += vec3(1.4, 1.5, 1.7) * (core * 1.65 * uLightningFlash * boltFade);
        sky += vec3(0.28, 0.44, 0.82) * (uLightningFlash * 0.24 * smoothstep(hDiv, 0.0, uv.y));
      }

      gl_FragColor = vec4(encodeHDR(sky), 1.0);
    }
  `;

  const PLANE1_FAR_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uTex;
    uniform vec3  uKeyTint;
    uniform vec3  uFogColor;
    uniform float uFogStrength;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    ${GLSL_COMMON}
    void main(void) {
      vec4 tex = texture2D(uTex, vUv);
      if (tex.a < 0.02) discard;
      vec3 straight = clamp(tex.rgb / max(tex.a, 0.004), 0.0, 1.0);
      vec3 lin = pow(straight, vec3(2.2)) * uKeyTint;
      float overcast = clamp(uRainFactor * 0.7 + uStormFactor * 0.9 + uRaidFactor * 0.7, 0.0, 0.92);
      lin *= mix(vec3(1.0), vec3(0.45, 0.56, 0.76), overcast * 0.75);
      if (uSnowFactor > 0.01) {
        lin = mix(lin, mix(vec3(0.68, 0.78, 0.94), vec3(0.10, 0.18, 0.36), uNightFactor), uSnowFactor * 0.45);
      }
      if (uLightningFlash > 0.01) {
        lin += straight * vec3(0.38, 0.58, 1.02) * (uLightningFlash * 0.34);
      }
      float haze = clamp(uFogStrength * 0.82 + uRainFactor * 0.22 + uStormFactor * 0.20 + uSnowFactor * 0.16, 0.0, 0.76);
      lin = mix(lin, uFogColor, haze);
      vec3 enc = encodeHDR(lin);
      gl_FragColor = vec4(enc * tex.a, tex.a);
    }
  `;

  // Unified L2 & L3 Architecture/Terrain Stage Shader (M1 v2 6-Frame Sun Shadows + 0-AA Object-ID + 5 Weathers)
  const WB2_STAGE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uAlbedo;
    uniform sampler2D uDepth;
    uniform sampler2D uNormal;
    uniform sampler2D uEmissive;
    uniform sampler2D uWaterMask;
    uniform sampler2D uObjectIdTex;     // NEAREST! R*255 = exact integer ID (0 = sky)
    uniform sampler2D uShadowsAm;       // RGB = 3 morning sun keyframes
    uniform sampler2D uShadowsPm;       // RGB = 3 afternoon sun keyframes
    uniform sampler2D uShadowsS2Am;     // L2 Stage 2 shadows AM
    uniform sampler2D uShadowsS2Pm;     // L2 Stage 2 shadows PM
    uniform sampler2D uStageShadowMix;  // R = per-pixel S0->S2 shadow blend
    uniform sampler2D uCutoutMask;      // L2 Plane 2 cutout mask (1.0 in L3)

    uniform vec2  uLogicalRes;
    uniform float uTime;
    uniform float uIsL3;
    uniform float uUseCutout;

    // M1 v2 6-Frame Sun Shadows (strictly 2 adjacent keyframes active, sum = 1.0)
    uniform vec3  uShadowWeightsAm;
    uniform vec3  uShadowWeightsPm;
    uniform float uShadowsEnabled;
    uniform float uShadowStrength;
    uniform float uGlobalShadowMix;     // 0=all S0, 1=all S2

    // 0-AA Object-ID Highlight & Semantic Overlay
    uniform float uShowObjectIdOverlay;
    uniform float uHoverId;
    uniform float uSelectedId;

    // ToD & Weather Grading
    uniform vec3  uSunDir;
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uRimStrength;
    uniform vec3  uFogColor;
    uniform float uFogStrength;
    uniform float uNightFactor;
    uniform float uCloudStrength;

    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uWonderGlow;
    uniform vec2  uWonderGlowUV;

    // Zone-Owned Dynamic Point Lights (up to 16)
    uniform int   uLightCount;
    uniform vec4  uLightPosRad[16];     // xy=uv, z=radius, w=kind
    uniform vec4  uLightColInt[16];     // rgb=color, w=intensity

    ${GLSL_COMMON}

    float readObjId(vec2 uv) {
      return floor(texture2D(uObjectIdTex, clamp(uv, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5);
    }

    float sampleSunVis(vec2 uv, float s2Mix) {
      vec3 am0 = texture2D(uShadowsAm, uv).rgb;
      vec3 pm0 = texture2D(uShadowsPm, uv).rgb;
      float v0 = dot(am0, uShadowWeightsAm) + dot(pm0, uShadowWeightsPm);
      if (uIsL3 < 0.5 && s2Mix > 0.005) {
        vec3 am2 = texture2D(uShadowsS2Am, uv).rgb;
        vec3 pm2 = texture2D(uShadowsS2Pm, uv).rgb;
        float v2 = dot(am2, uShadowWeightsAm) + dot(pm2, uShadowWeightsPm);
        return clamp(mix(v0, v2, s2Mix), 0.0, 1.0);
      }
      return clamp(v0, 0.0, 1.0);
    }

    float evalRainRipples(vec2 uv, float aspect, float t) {
      vec2 p = vec2(uv.x * aspect, uv.y * (uIsL3 > 0.5 ? 2.45 : 2.70)) * (uIsL3 > 0.5 ? 28.0 : 38.0);
      float acc = 0.0;
      for (int layer = 0; layer < 2; layer++) {
        float fl = float(layer);
        vec2 q = p * (1.0 + fl * 0.52) + vec2(fl * 17.3, fl * 11.9);
        vec2 cell = floor(q);
        vec2 f = fract(q);
        float rnd = hash21(cell + fl * 31.7);
        float phase = fract(t * (1.15 + rnd * 0.55) + rnd * 13.7);
        vec2 center = vec2(0.22 + 0.56 * hash21(cell + 3.1), 0.22 + 0.56 * hash21(cell + 8.7));
        float dist = length(f - center);
        float rad = phase * 0.42;
        float ring = exp(-pow((dist - rad) / 0.022, 2.0));
        float splash = exp(-dist * dist * 200.0) * smoothstep(0.12, 0.0, phase) * 0.65;
        float fade = smoothstep(0.0, 0.09, phase) * pow(1.0 - phase, 1.65);
        acc += (ring * fade + splash) * step(0.40, rnd);
      }
      return clamp(acc, 0.0, 1.0);
    }

    void main(void) {
      float aspect = uLogicalRes.x / max(uLogicalRes.y, 1.0);
      vec2 texel = 1.0 / max(uLogicalRes, vec2(1.0));
      bool isL3 = (uIsL3 > 0.5);

      // L2 Plane-2 Cutout Alpha
      float midA = 1.0;
      if (uUseCutout > 0.5 && !isL3) {
        midA = clamp(texture2D(uCutoutMask, vUv).r, 0.0, 1.0);
        if (midA < 0.015) discard;
      }

      float objId = readObjId(vUv);
      bool isSky = (objId < 0.5);

      vec3 albSrgb = texture2D(uAlbedo, vUv).rgb;
      float depthNorm = unpackRG16(texture2D(uDepth, vUv).rgb);
      vec3 N = normalize(texture2D(uNormal, vUv).rgb * 2.0 - 1.0);
      vec3 emiSrgb = texture2D(uEmissive, vUv).rgb;
      vec3 waterInfo = texture2D(uWaterMask, vUv).rgb;
      float wCov = waterInfo.r;
      float dryMask = 1.0 - smoothstep(0.06, 0.28, wCov);
      float lSrgb = dot(albSrgb, vec3(0.299, 0.587, 0.114));

      // Autumn painterly foliage color shift strictly on dry non-sky land
      if (uAutumnFactor > 0.01 && !isSky && wCov < 0.05) {
        float notWaterHue = smoothstep(-0.01, 0.065, albSrgb.r - albSrgb.b);
        float greenMask = smoothstep(0.015, 0.085, albSrgb.g - albSrgb.b)
                        * smoothstep(0.12, -0.01, albSrgb.r - albSrgb.g)
                        * smoothstep(0.68, 0.34, lSrgb) * notWaterHue * dryMask;
        if (greenMask > 0.02) {
          float pIdx = clamp(fbm2(vUv * vec2(18.0, 13.0)), 0.0, 1.0);
          float sh = 0.28 + 1.62 * lSrgb;
          vec3 cCrim = vec3(0.76, 0.16, 0.07) * sh;
          vec3 cGold = vec3(0.94, 0.62, 0.14) * sh;
          vec3 aut = mix(cCrim, cGold, pIdx);
          albSrgb = mix(albSrgb, clamp(aut, 0.0, 1.0), greenMask * uAutumnFactor * 0.84);
        }
      }

      vec3 albLin = pow(max(albSrgb, vec3(0.0)), vec3(2.2));

      // --- M1 v2 6-Frame Sun Shadow Transmittance (0/255 SKY LEAKAGE GUARANTEED!) ---
      float sunVis = 1.0;
      float weatherShadowGate = clamp(1.0 - uRainFactor * 0.72 - uStormFactor * 0.90 - uSnowFactor * 0.65 - uRaidFactor * 0.55, 0.05, 1.0);
      float effShadowStrength = uShadowStrength * weatherShadowGate;

      if (!isSky && uShadowsEnabled > 0.5 && effShadowStrength > 0.005) {
        float localS2 = isL3 ? 0.0 : texture2D(uStageShadowMix, vUv).r;
        float s2Mix = isL3 ? 0.0 : clamp(max(uGlobalShadowMix, localS2), 0.0, 1.0);
        // Blender 4.0 Cycles already baked 7.0-deg soft penumbras + bilateral polish;
        // 1-tap hardware LINEAR fetch is 5x faster and preserves crisp architectural silhouettes with 0/255 sky leakage.
        sunVis = sampleSunVis(vUv, s2Mix);
      }

      // Wet-surface darkening & overcast desaturation
      float wetAmt = clamp(uRainFactor * 0.90 + uStormFactor, 0.0, 1.0) * dryMask * (isSky ? 0.0 : 1.0);
      float wetDark = mix(1.0, 0.60, uRainFactor * dryMask * (isSky ? 0.0 : 1.0))
                    * mix(1.0, 0.52, uStormFactor * dryMask * (isSky ? 0.0 : 1.0));
      vec3 wetAlb = albLin * wetDark;
      float wLum = dot(wetAlb, vec3(0.2126, 0.7152, 0.0722));
      float overcastDesat = clamp(uRainFactor * 0.38 + uStormFactor * 0.38 + uRaidFactor * 0.40, 0.0, 0.52) * (isSky ? 0.0 : 1.0);
      wetAlb = mix(wetAlb, vec3(wLum), overcastDesat);

      vec3 baseLit;
      if (isSky) {
        // Sky is NEVER shadowed by cast shadows; smoothly graded by ToD + weather
        vec3 skyGrade = mix(uKeyTint * 0.95, uFogColor * 1.25, 0.45);
        baseLit = albLin * skyGrade;
        if (uRainFactor > 0.01 || uStormFactor > 0.01) {
          vec3 rm = mix(vec3(0.58, 0.69, 0.85), vec3(0.28, 0.40, 0.64), uStormFactor);
          baseLit *= mix(vec3(1.0), rm, clamp(uRainFactor * 0.78 + uStormFactor * 0.90, 0.0, 0.90));
        }
        if (uLightningFlash > 0.01) {
          baseLit += vec3(0.32, 0.48, 0.88) * (uLightningFlash * 0.28);
        }
      } else {
        float lum = dot(wetAlb, vec3(0.2126, 0.7152, 0.0722));
        float litWeight = smoothstep(0.04, 0.48, lum);
        vec3 flatGrade = mix(uShadowTint, uKeyTint, litWeight);

        if (uShadowsEnabled > 0.5 && effShadowStrength > 0.005) {
          float litFactor = smoothstep(0.05, 0.92, sunVis);
          // Rich cool blue skylight shadow fill vs warm golden sunlit lift
          vec3 shFill = wetAlb * uShadowTint * 0.74;
          vec3 coolBounce = vec3(lum) * uShadowTint * 0.22;
          vec3 shadowedCol = shFill + coolBounce;
          vec3 sunlitCol = wetAlb * uKeyTint * 1.12;
          vec3 dirCol = mix(shadowedCol, sunlitCol, litFactor);
          baseLit = mix(wetAlb * flatGrade, dirCol, effShadowStrength);
        } else {
          baseLit = wetAlb * flatGrade;
        }

        // Subtle directional rim sheen on sunlit faces
        float clearRimGate = clamp(1.0 - uRainFactor * 0.90 - uStormFactor * 0.98 - uRaidFactor * 0.85, 0.0, 1.0);
        float ndl = max(dot(N, normalize(uSunDir)), 0.0);
        baseLit += wetAlb * uRimColor * (ndl * uRimStrength * clearRimGate * (0.35 + 0.65 * sunVis) * 0.65);

        if (uAutumnFactor > 0.01) {
          vec3 autG = mix(vec3(0.86, 0.90, 1.04), vec3(1.14, 0.94, 0.72), litWeight);
          baseLit *= mix(vec3(1.0), autG, uAutumnFactor * (1.0 - uNightFactor * 0.55) * 0.62);
        }
        if (uRainFactor > 0.01 || uStormFactor > 0.01) {
          vec3 rainMood = mix(vec3(0.58, 0.69, 0.85), vec3(0.30, 0.42, 0.66), uStormFactor);
          baseLit *= mix(vec3(1.0), rainMood, clamp(uRainFactor * 0.84 + uStormFactor * 0.94, 0.0, 0.94));
        }
        if (uRaidFactor > 0.01) {
          baseLit *= mix(vec3(1.0), vec3(0.38, 0.30, 0.31), uRaidFactor * 0.86);
        }

        // Wet specular sheen in Rain/Storm
        if (wetAmt > 0.02) {
          vec3 wetN = normalize(vec3(N.x * 3.2, N.y * 3.8 + 0.35, 0.88));
          vec3 H = normalize(vec3(-0.18, 0.56, 0.80));
          float spec = pow(max(dot(wetN, H), 0.0), 26.0);
          float puddle = smoothstep(0.35, 0.78, fbm2(vUv * vec2(24.0, 16.0)));
          vec3 wetSky = mix(vec3(0.32, 0.42, 0.56), vec3(0.09, 0.14, 0.26), max(uNightFactor, uStormFactor * 0.75));
          baseLit += wetSky * ((puddle * 0.18 + spec * 0.22) * wetAmt * (isL3 ? 1.15 : 0.90));
        }

        // Winter frost & snow on upward-facing surfaces (melts near emissive heat!)
        if (uSnowFactor > 0.01 && dryMask > 0.02) {
          float upFace = smoothstep(0.35, 0.82, N.y * 4.5 + smoothstep(0.34, 0.72, lSrgb) * 0.58);
          float emiHeat = smoothstep(0.06, 0.30, max(emiSrgb.r, emiSrgb.g));
          float drift = 0.78 + 0.30 * fbm2(vUv * vec2(20.0, 14.0));
          float snowW = clamp(upFace * dryMask * (1.0 - emiHeat) * drift * uSnowFactor, 0.0, 0.86);
          float wLNow = dot(baseLit, vec3(0.2126, 0.7152, 0.0722));
          baseLit = mix(baseLit, vec3(wLNow), uSnowFactor * 0.34);
          baseLit *= mix(vec3(1.0), mix(vec3(0.60, 0.76, 1.04), vec3(0.48, 0.66, 1.04), uNightFactor), uSnowFactor * 0.72);
          vec3 snowAlb = mix(vec3(0.76, 0.87, 1.02), vec3(0.14, 0.24, 0.44), uNightFactor);
          baseLit = mix(baseLit, snowAlb, snowW * 0.80);
        }

        // Storm lightning ground flash (subtle nocturnal fill so sky bolts stay strictly behind architecture)
        if (uLightningFlash > 0.01) {
          float lNdl = clamp((dot(N, normalize(vec3(0.22, -0.58, 0.78))) + 0.28) / 1.28, 0.0, 1.0);
          baseLit += wetAlb * vec3(0.40, 0.56, 0.90) * (uLightningFlash * (0.22 + 0.78 * lNdl) * 0.14);
        }

        // Drifting cloud shadows in clear/autumn daytime (fast 2-tap noise)
        float effCloud = uCloudStrength * (1.0 - uRainFactor * 0.85 - uStormFactor * 0.95 - uSnowFactor * 0.75);
        if (effCloud > 0.01) {
          vec2 cp = vUv * vec2(3.8, 2.5) + vec2(uTime * 0.014, -uTime * 0.006);
          float c1 = vnoise(cp) * 0.68 + vnoise(cp * 2.1 + vec2(4.2, 1.7)) * 0.32;
          baseLit *= (1.0 - smoothstep(0.48, 0.82, c1) * 0.18 * effCloud);
        }

        // Animated Valve Flowmap River Water + Raindrop Ripples
        if (wCov > 0.02) {
          vec2 rawFlow = waterInfo.gb * 2.0 - 1.0;
          float fSpd = clamp(length(rawFlow), 0.18, 1.0);
          vec2 fDir = (fSpd > 0.05) ? (rawFlow / fSpd) : normalize(vec2(-0.84, 0.54));
          vec2 uvFlow = vec2(fDir.x / aspect, fDir.y);
          float fRate = 0.28 * (1.0 + uStormFactor * 0.42 + uRainFactor * 0.18);
          float jit = vnoise(vec2(vUv.x * aspect, vUv.y) * 7.5) * 0.22;
          float p0 = fract(uTime * fRate + jit);
          float p1 = fract(uTime * fRate + 0.5 + jit);
          float fb = abs(2.0 * p0 - 1.0);
          vec2 a0 = clamp(vUv - uvFlow * (p0 - 0.5) * 0.018 * fSpd, vec2(0.002), vec2(0.998));
          vec2 a1 = clamp(vUv - uvFlow * (p1 - 0.5) * 0.018 * fSpd, vec2(0.002), vec2(0.998));
          vec3 wAlb = mix(
            pow(max(texture2D(uAlbedo, a0).rgb, vec3(0.0)), vec3(2.2)),
            pow(max(texture2D(uAlbedo, a1).rgb, vec3(0.0)), vec3(2.2)),
            fb
          );
          vec3 waterCol = max(vec3(0.0), baseLit + (wAlb - albLin) * flatGrade * 0.72);
          float rip = mix(
            vnoise((vUv - uvFlow * p0 * 0.04) * vec2(80.0, 56.0)),
            vnoise((vUv - uvFlow * p1 * 0.04) * vec2(80.0, 56.0)),
            fb
          );
          waterCol *= (0.90 + 0.22 * rip);
          float rainRip = clamp(uRainFactor + uStormFactor * 1.15, 0.0, 1.15) * smoothstep(0.30, 0.60, wCov);
          if (rainRip > 0.02) {
            float rr = evalRainRipples(vUv, aspect, uTime);
            vec3 rCol = mix(vec3(0.46, 0.60, 0.76), vec3(0.20, 0.36, 0.58), max(uNightFactor, uStormFactor * 0.72));
            waterCol += rCol * (rr * rainRip * 0.18);
          }
          baseLit = mix(baseLit, waterCol, smoothstep(0.06, 0.55, wCov));
        }

        // Dynamic Zone Point Lights (dry land/structures)
        float warmBoost = 1.0 + uSnowFactor * 0.45 + uRainFactor * 0.35 + uStormFactor * 0.50 + uRaidFactor * 0.40;
        if (dryMask > 0.01 && uLightCount > 0) {
          vec3 pAcc = vec3(0.0);
          for (int i = 0; i < 16; i++) {
            if (i >= uLightCount) break;
            vec2 lp = uLightPosRad[i].xy;
            float rad = max(uLightPosRad[i].z, 0.01);
            float lint = uLightColInt[i].w * warmBoost;
            if (lint <= 0.005) continue;
            vec2 dUv = vec2((vUv.x - lp.x) * aspect, vUv.y - lp.y);
            float d = length(dUv);
            if (d < rad) {
              float nd = d / rad;
              float att = pow(clamp(1.0 - nd, 0.0, 1.0), 2.1) / (1.0 + 4.0 * nd * nd);
              pAcc += wetAlb * uLightColInt[i].rgb * (lint * att * 1.22);
            }
          }
          baseLit += pAcc * dryMask;
        }

        // Self-Illumination (fires, windows, braziers)
        float emiMag = max(emiSrgb.r, max(emiSrgb.g, emiSrgb.b));
        if (emiMag > 0.005) {
          vec3 emiLin = pow(max(emiSrgb, vec3(0.0)), vec3(2.2));
          float isFire = smoothstep(0.18, 0.50, emiSrgb.r - emiSrgb.b * 1.12);
          float flick = 0.88 + 0.10 * sin(uTime * 6.2 + vUv.x * 24.0 + vUv.y * 16.0);
          float fCurve = smoothstep(0.12, 0.84, max(uNightFactor, uSnowFactor * 0.72 + uRainFactor * 0.58 + uStormFactor * 0.82 + uRaidFactor * 0.86));
          float wCurve = smoothstep(0.32, 0.88, max(uNightFactor, uSnowFactor * 0.60 + uRainFactor * 0.50 + uStormFactor * 0.72));
          float gain = mix(wCurve * 1.85, 0.16 + fCurve * 2.35, isFire) * flick * warmBoost;
          vec3 wShift = mix(vec3(1.08, 0.72, 0.26), vec3(1.20, 0.50, 0.12), isFire);
          baseLit += emiLin * wShift * gain;
        }

        // Wonder Ceremony gilded highlight (driven by manifest wonder hotspot UV!)
        if (!isL3 && uWonderGlow > 0.01) {
          vec2 dw = (vUv - uWonderGlowUV) * vec2(aspect, 1.0);
          float gHalo = exp(-dot(dw, dw) * 240.0);
          baseLit += vec3(1.35, 0.88, 0.26) * (gHalo * uWonderGlow * 0.38);
        }

        // Depth atmospheric perspective haze
        float hazeAmt = smoothstep(0.50, 0.96, depthNorm) * (uFogStrength + uRainFactor * 0.24 + uStormFactor * 0.22 + uSnowFactor * 0.18 + uRaidFactor * 0.14);
        baseLit = mix(baseLit, uFogColor, clamp(hazeAmt, 0.0, 0.58));
      }

      // --- 0-AA Semantic Object-ID Overlay (Architecture/Terrain ONLY, never sky!) ---
      if (uShowObjectIdOverlay > 0.5 && !isSky) {
        vec3 palLin = pow(idColor(objId), vec3(2.2));
        float idL = readObjId(vUv - vec2(texel.x, 0.0));
        float idR = readObjId(vUv + vec2(texel.x, 0.0));
        float idU = readObjId(vUv - vec2(0.0, texel.y));
        float idD = readObjId(vUv + vec2(0.0, texel.y));
        float isBorder = step(0.5, abs(objId - idL) + abs(objId - idR) + abs(objId - idU) + abs(objId - idD));
        baseLit = mix(baseLit, palLin * 0.85, 0.36);
        baseLit = mix(baseLit, vec3(0.02, 0.03, 0.05), isBorder * 0.78);
      }

      // --- 0-AA Pixel-Exact Architecture Hover / Click Highlight (NEVER wraps walkers!) ---
      float activeId = (uSelectedId > 0.5) ? uSelectedId : uHoverId;
      if (activeId > 0.5 && !isSky && abs(objId - activeId) < 0.5) {
        bool isLocked = (uSelectedId > 0.5 && abs(activeId - uSelectedId) < 0.5);
        vec3 hiCol = isLocked ? vec3(1.25, 0.86, 0.20) : vec3(0.32, 0.98, 1.15);
        float e1 =
          abs(readObjId(vUv - vec2(texel.x, 0.0)) - activeId) +
          abs(readObjId(vUv + vec2(texel.x, 0.0)) - activeId) +
          abs(readObjId(vUv - vec2(0.0, texel.y)) - activeId) +
          abs(readObjId(vUv + vec2(0.0, texel.y)) - activeId);
        float e2 =
          abs(readObjId(vUv - vec2(texel.x * 2.0, 0.0)) - activeId) +
          abs(readObjId(vUv + vec2(texel.x * 2.0, 0.0)) - activeId) +
          abs(readObjId(vUv - vec2(0.0, texel.y * 2.0)) - activeId) +
          abs(readObjId(vUv + vec2(0.0, texel.y * 2.0)) - activeId);
        float rim = step(0.5, e1 + e2);
        baseLit = mix(baseLit, baseLit * 0.78 + hiCol * 0.34, isLocked ? 0.38 : 0.26);
        baseLit = mix(baseLit, hiCol, rim * (isLocked ? 0.92 : 0.80));
      }

      vec3 enc = encodeHDR(baseLit);
      gl_FragColor = vec4(enc * midA, midA);
    }
  `;

  // L3 Sky FX Mask Composite Shader (strictly masks lightning & sky lanterns behind stone bridge/cliffs/ship!)
  const WB2_SKY_MASK_COMPOSITE_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uSkyFxTex;
    uniform sampler2D uSkyMask;
    uniform sampler2D uObjectIdTex;
    uniform float uHasSkyMask;
    uniform float uFxBoost;
    ${GLSL_COMMON}
    void main(void) {
      vec4 fx = texture2D(uSkyFxTex, vUv);
      if (fx.a < 0.004) discard;
      float oid = floor(texture2D(uObjectIdTex, vUv).r * 255.0 + 0.5);
      float isBgSky = (oid < 0.5 || abs(oid - 3.0) < 0.5) ? 1.0 : 0.0;
      float skyCov;
      if (uHasSkyMask > 0.5) {
        skyCov = smoothstep(0.24, 0.62, texture2D(uSkyMask, vUv).r) * isBgSky;
      } else {
        skyCov = isBgSky;
      }
      if (skyCov < 0.01) discard;
      vec3 straight = clamp(fx.rgb / max(fx.a, 0.004), 0.0, 1.0);
      vec3 lin = pow(straight, vec3(2.2)) * uFxBoost;
      float outA = clamp(fx.a * skyCov, 0.0, 1.0);
      vec3 enc = encodeHDR(lin);
      gl_FragColor = vec4(enc * outA, outA);
    }
  `;

  // M3 v2 Pass 2: GPU Real-Time Planar Water Reflection Composite Shader
  // Strict water_mask.r clipping + Valve Flowmap dual-phase ripples + Fresnel + Beer-Lambert + Calibrated Night Cap!
  const WATER_REFLECTION_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uWaterMask;
    uniform sampler2D uReflectTex;
    uniform float uTime;
    uniform float uWind;
    uniform float uEnabled;
    uniform float uReflAlpha;      // Capped <= 0.62!
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uLightning;
    uniform vec3  uWaterTint;
    uniform vec3  uWaterDeep;
    ${GLSL_COMMON}

    vec2 waterRippleGrad(vec2 p, float t, float wind) {
      float w1 = sin(p.x * 1.15 + p.y * 2.65 - t * 2.4);
      float w2 = cos(p.x * 2.35 - p.y * 4.10 + t * 3.1 + w1 * 0.55);
      float w3 = sin(p.x * 4.80 + p.y * 7.80 - t * (4.4 + wind * 2.6));
      float w4 = cos(p.x * 0.65 + p.y * 11.5 - t * (3.6 + wind * 2.2));
      float gx = w1 * 0.34 + w2 * 0.30 + w3 * 0.22 + w4 * 0.14;
      float gy = cos(p.x * 1.35 + p.y * 3.40 - t * 2.7) * 0.48
               + sin(p.x * 3.10 + p.y * 6.50 + t * 3.8) * 0.34
               + w3 * 0.18;
      return vec2(gx, gy);
    }

    void main(void) {
      if (uEnabled < 0.5) discard;

      vec4 wm = texture2D(uWaterMask, vUv);
      // Strict water_mask.r gating -> 0/255 leakage onto dockFgOccluder, stone bridge, or banks!
      if (wm.r < 0.08) discard;
      float waterCov = smoothstep(0.08, 0.25, wm.r);
      if (waterCov < 0.005) discard;

      // Valve Flowmap dual-phase ripple advection
      vec2 flow = (wm.gb - 0.5) * 2.0;
      float flowSpeed = 0.25 + uWind * 0.22;
      float phase0 = fract(uTime * flowSpeed);
      float phase1 = fract(uTime * flowSpeed + 0.5);
      float blend = abs(2.0 * phase0 - 1.0);

      vec2 baseCoord = vUv * vec2(15.0, 40.0);
      vec2 rip0 = waterRippleGrad(baseCoord - flow * (phase0 * 2.1), uTime * 1.30, uWind);
      vec2 rip1 = waterRippleGrad(baseCoord - flow * (phase1 * 2.1), uTime * 1.30 + 1.9, uWind);
      vec2 ripple = mix(rip0, rip1, blend);

      float persp = clamp(smoothstep(0.32, 0.98, vUv.y), 0.18, 1.0);
      float windScale = 0.58 + uWind * 1.02 + uStormFactor * 0.25;
      float scanWave = sin(vUv.y * 210.0 - uTime * (3.5 + uWind * 2.8) + flow.x * 4.8 + ripple.x * 2.4);
      float fineWave = sin(vUv.y * 410.0 + uTime * (5.0 + uWind * 3.6) - vUv.x * 16.0);

      vec2 distort = vec2(
        (ripple.x * 0.0095 + scanWave * 0.0030 + fineWave * 0.0011) * windScale * (0.45 + 0.55 * persp),
        (ripple.y * 0.0038 + scanWave * 0.0009) * windScale * (0.40 + 0.60 * persp)
      );
      vec2 sampleUv = clamp(vUv + distort, vec2(0.002), vec2(0.998));

      // 3-tap horizontal anisotropic liquid-ribbon blur
      float smearX = (0.0020 + 0.0028 * uWind) * (0.45 + 0.55 * persp);
      vec4 c0 = texture2D(uReflectTex, sampleUv);
      vec4 cL = texture2D(uReflectTex, clamp(sampleUv - vec2(smearX, 0.0), vec2(0.002), vec2(0.998)));
      vec4 cR = texture2D(uReflectTex, clamp(sampleUv + vec2(smearX, 0.0), vec2(0.002), vec2(0.998)));
      vec4 refl = c0 * 0.54 + (cL + cR) * 0.23;

      float reflA = clamp(refl.a, 0.0, 1.0);
      if (reflA < 0.005) discard;

      // Safe un-premultiply (NO 1.75x boost, NO double-add emissive!)
      vec3 reflRgb = clamp(refl.rgb / max(reflA, 0.08), 0.0, 1.35);
      // Calibrated soft-knee night energy cap: prevents blown-out white / neon-yellow blotches!
      reflRgb = reflRgb / (vec3(1.0) + reflRgb * 0.85);

      // Linearize and apply emerald Beer-Lambert river absorption + wave trough modulation
      vec3 reflLin = pow(max(reflRgb, vec3(0.0)), vec3(2.2));
      float viewCos = clamp((vUv.y - 0.34) / 0.66, 0.0, 1.0);
      float fresnel = mix(0.86, 0.64, pow(viewCos, 0.90));

      vec3 waterHarm = mix(vec3(1.0), uWaterTint, 0.46);
      float troughMod = 0.78 + 0.28 * (0.5 + 0.5 * scanWave);
      vec3 finalLin = (reflLin * waterHarm + uWaterDeep * 0.08 * reflA) * troughMod;

      // Slight cool-mood attenuation in dark rain/night so reflections remain rich & layered
      float nightDamp = mix(1.0, 0.82, uNightFactor * 0.65 + uStormFactor * 0.35);
      finalLin *= nightDamp;

      // Strict alpha ceiling <= 0.62!
      float outAlpha = clamp(reflA * min(uReflAlpha, 0.62) * fresnel * waterCov, 0.0, 0.62);
      if (outAlpha < 0.004) discard;

      vec3 enc = encodeHDR(finalLin);
      gl_FragColor = vec4(enc * outAlpha, outAlpha);
    }
  `;

  // Shared L3 Prop & Occluder Shader (used on shipCloth, shipPennant, shipRigid filter, lantern, and L3 occluders)
  const WB2_PROP_FRAG = `
    precision highp float;
    varying vec2 vTextureCoord;
    uniform sampler2D uSampler;
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uEncodeHdr;    // 1.0 for main HDR sceneRT, 0.0 for Pass 1 sRGB reflectRT
    uniform float uSilDarken;    // < 1.0 for dark ship body silhouette in reflectRT
    ${GLSL_COMMON}

    void main(void) {
      vec4 tex = texture2D(uSampler, vTextureCoord);
      if (tex.a < 0.008) discard;
      vec3 straight = clamp(tex.rgb / max(tex.a, 0.004), 0.0, 1.0);
      vec3 albLin = pow(straight, vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float litW = smoothstep(0.04, 0.50, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litW);

      float wetDark = mix(1.0, 0.64, uRainFactor) * mix(1.0, 0.54, uStormFactor);
      vec3 wetAlb = albLin * wetDark;
      float wL = dot(wetAlb, vec3(0.2126, 0.7152, 0.0722));
      wetAlb = mix(wetAlb, vec3(wL), clamp(uRainFactor * 0.36 + uStormFactor * 0.36 + uRaidFactor * 0.38, 0.0, 0.50));
      vec3 col = wetAlb * gradeTint;

      if (uAutumnFactor > 0.01) {
        vec3 autG = mix(vec3(0.88, 0.91, 1.03), vec3(1.12, 0.94, 0.74), litW);
        col *= mix(vec3(1.0), autG, uAutumnFactor * (1.0 - uNightFactor * 0.55) * 0.55);
      }
      if (uRainFactor > 0.01 || uStormFactor > 0.01) {
        vec3 rM = mix(vec3(0.58, 0.69, 0.85), vec3(0.30, 0.42, 0.66), uStormFactor);
        col *= mix(vec3(1.0), rM, clamp(uRainFactor * 0.82 + uStormFactor * 0.92, 0.0, 0.92));
      }
      if (uRaidFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(0.38, 0.30, 0.31), uRaidFactor * 0.84);
      }
      if (uSnowFactor > 0.01) {
        float swL = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = mix(col, vec3(swL), uSnowFactor * 0.34);
        col *= mix(vec3(1.0), mix(vec3(0.60, 0.75, 1.04), vec3(0.48, 0.66, 1.04), uNightFactor), uSnowFactor * 0.72);
      }
      if (uLightningFlash > 0.01) {
        col += wetAlb * vec3(0.38, 0.54, 0.88) * (uLightningFlash * 0.13);
      }
      col *= uSilDarken;

      vec3 outRgb = (uEncodeHdr > 0.5)
        ? encodeHDR(col)
        : clamp(pow(max(col, vec3(0.0)), vec3(1.0 / 2.2)), 0.0, 1.0);
      gl_FragColor = vec4(outRgb * tex.a, tex.a);
    }
  `;

  // SimpleMesh vertex shader matching PixiJS MeshMaterial convention (supplies vTextureCoord)
  const WB2_PROP_MESH_VERT = `
    precision highp float;
    attribute vec2 aVertexPosition;
    attribute vec2 aTextureCoord;
    uniform mat3 translationMatrix;
    uniform mat3 projectionMatrix;
    varying vec2 vTextureCoord;
    void main(void) {
      vTextureCoord = aTextureCoord;
      vec3 pos = projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0);
      gl_Position = vec4(pos.xy, 0.0, 1.0);
    }
  `;

  // Calibrated Native Walker Shader (100% Data-Driven! Includes L3 Night-Rain 22.4h Dual Porter Luminance Parity!)
  const WB2_ACTOR_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uWalkerAtlas;
    uniform sampler2D uDepth;
    uniform sampler2D uObjectIdTex;     // NEAREST! For exact 0-AA object-ID occlusion
    uniform sampler2D uGroundBaseTex;   // Scene base albedo for physically grounded hemisphere bounce
    uniform float uAtlasCols;
    uniform float uAtlasRows;
    uniform float uFrameIdx;            // Strict integer frame (ZERO interpolation!)
    uniform float uRowIdx;
    uniform float uFlipX;
    uniform vec2  uScenePos;            // foot anchor in scene UV
    uniform vec2  uSceneSize;           // quad size in scene UV
    uniform vec2  uAnchorUv;
    uniform float uUnitDepth;
    uniform float uClipMode;            // 0=L2 open, 1=L3 bridge, 2=L3 quay, 3=L2 bridge, 4=L3 dockPorter, 5=L2 industrial
    uniform vec4  uOccluderIds;         // Up to 4 integer Object-IDs that occlude this actor (0 = unused)
    uniform float uUseDepthClip;
    uniform float uOpacity;
    uniform float uTime;
    uniform float uPhase;

    // Live L3 swinging hanging lantern (used for dock porters!)
    uniform vec2  uLanternPos;
    uniform float uLanternInt;

    // Up to 6 dynamic manifest local fire/brazier lights (ZERO hardcoded coords!)
    uniform int   uLocalLightCount;
    uniform vec4  uLocalLights[6];      // xy=uv, z=radius, w=intensity

    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uRimStrength;
    uniform vec3  uFogColor;
    uniform float uFogStrength;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;

    ${GLSL_COMMON}

    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 sceneUv = uScenePos + (vUv - uAnchorUv) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      // Exact 0-AA Object-ID Occlusion (data-driven from manifest occluderObjectIds!)
      float oid = floor(texture2D(uObjectIdTex, sceneUv).r * 255.0 + 0.5);
      if (uOccluderIds.x > 0.5 && abs(oid - uOccluderIds.x) < 0.5) discard;
      if (uOccluderIds.y > 0.5 && abs(oid - uOccluderIds.y) < 0.5) discard;
      if (uOccluderIds.z > 0.5 && abs(oid - uOccluderIds.z) < 0.5) discard;
      if (uOccluderIds.w > 0.5 && abs(oid - uOccluderIds.w) < 0.5) discard;

      if (uUseDepthClip > 0.5) {
        float sceneDepth = unpackRG16(texture2D(uDepth, sceneUv).rgb);
        if (sceneDepth < uUnitDepth - 0.036) discard;
      }

      // Discrete sprite cell sampling
      vec2 loc = vUv;
      float cols = max(uAtlasCols, 1.0);
      float rows = max(uAtlasRows, 1.0);
      float sx = (uFlipX < 0.0) ? (1.0 - loc.x) : loc.x;
      vec2 cellUv = vec2(
        (floor(uFrameIdx + 0.1) + clamp(sx, 0.008, 0.992)) / cols,
        (floor(uRowIdx + 0.1) + clamp(loc.y, 0.008, 0.992)) / rows
      );
      vec4 tex = texture2D(uWalkerAtlas, cellUv);

      bool isDockPorter = (uClipMode > 3.5 && uClipMode < 4.5);
      bool isBridge = ((uClipMode > 0.5 && uClipMode < 1.5) || (uClipMode > 2.5 && uClipMode < 3.5));

      // Grounded contact shadow (disabled on parapet-occluded bridge modes)
      float shdA = 0.0;
      if (!isBridge) {
        if (isDockPorter) {
          vec2 dpCore = (loc - (uAnchorUv + vec2(0.0, 0.004))) / vec2(0.165, 0.034);
          vec2 dpCast = (loc - (uAnchorUv + vec2(0.115, 0.032))) / vec2(0.235, 0.048);
          float sunVis = (1.0 - uNightFactor * 0.76) * (1.0 - clamp(uRainFactor * 0.62 + uStormFactor * 0.82, 0.0, 0.88));
          float aoGain = mix(0.66, 0.38, uNightFactor * 0.72) * mix(1.0, 0.76, clamp(uRainFactor + uStormFactor, 0.0, 1.0));
          shdA = clamp(max(exp(-dot(dpCore, dpCore)) * aoGain, exp(-dot(dpCast, dpCast)) * 0.44 * sunVis), 0.0, 0.70);
        } else {
          vec2 dp = (loc - uAnchorUv) / vec2(0.17, 0.038);
          shdA = exp(-dot(dp, dp)) * 0.42 * (1.0 - uNightFactor * 0.52) * (1.0 - uRainFactor * 0.32);
        }
      }

      if (tex.a < 0.04 && shdA < 0.02) discard;

      vec3 straight = (tex.a > 0.004) ? clamp(tex.rgb / max(tex.a, 0.004), 0.0, 1.0) : tex.rgb;
      float baseGain = isDockPorter ? 0.88 : 0.85;
      vec3 albLin = pow(max(straight, vec3(0.0)), vec3(2.2)) * baseGain;
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float litW = smoothstep(0.04, 0.50, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litW);

      // Calibrated wetDark + physical ground-albedo indirect hemisphere bounce (100% data-driven!)
      float wetAmt = clamp(uRainFactor * 0.90 + uStormFactor, 0.0, 1.0);
      float gndBounce = 0.50;
      if (isDockPorter && wetAmt > 0.02) {
        vec2 gUvC = clamp(uScenePos + vec2(0.0, 0.004), vec2(0.005), vec2(0.995));
        vec2 gUvL = clamp(uScenePos + vec2(-0.024, 0.004), vec2(0.005), vec2(0.995));
        vec2 gUvR = clamp(uScenePos + vec2( 0.024, 0.004), vec2(0.005), vec2(0.995));
        vec3 gLin = (pow(max(texture2D(uGroundBaseTex, gUvC).rgb, vec3(0.0)), vec3(2.2))
                   + pow(max(texture2D(uGroundBaseTex, gUvL).rgb, vec3(0.0)), vec3(2.2))
                   + pow(max(texture2D(uGroundBaseTex, gUvR).rgb, vec3(0.0)), vec3(2.2))) / 3.0;
        float gndY = dot(gLin, vec3(0.2126, 0.7152, 0.0722));
        gndBounce = smoothstep(0.24, 0.44, gndY);
      }

      float wetDark = isDockPorter
        ? (mix(1.0, 0.66, uRainFactor) * mix(1.0, 0.52, uStormFactor))
        : (mix(1.0, 0.60, uRainFactor) * mix(1.0, 0.52, uStormFactor));
      vec3 wetAlb = albLin * wetDark;
      float wL = dot(wetAlb, vec3(0.2126, 0.7152, 0.0722));
      wetAlb = mix(wetAlb, vec3(wL), clamp(uRainFactor * 0.38 + uStormFactor * 0.38 + uRaidFactor * 0.40, 0.0, 0.52));
      vec3 col = wetAlb * gradeTint;

      float clearRimGate = clamp(1.0 - uRainFactor * 0.92 - uStormFactor * 0.98 - uRaidFactor * 0.85, 0.0, 1.0);
      col += wetAlb * uRimColor * ((isDockPorter ? 0.14 : 0.10) * uRimStrength * clearRimGate);

      if (uAutumnFactor > 0.01) {
        vec3 autG = mix(vec3(0.88, 0.91, 1.03), vec3(1.14, 0.94, 0.72), litW);
        col *= mix(vec3(1.0), autG, uAutumnFactor * (1.0 - uNightFactor * 0.55) * 0.62);
      }
      if (uRainFactor > 0.01 || uStormFactor > 0.01) {
        vec3 rM = mix(vec3(0.58, 0.69, 0.85), vec3(0.30, 0.42, 0.66), uStormFactor);
        col *= mix(vec3(1.0), rM, clamp(uRainFactor * 0.84 + uStormFactor * 0.94, 0.0, 0.94));
        if (isDockPorter) {
          // Physically grounded cool wet-sheen & indirect ground-albedo bounce
          col *= mix(1.0, 0.64 + 0.84 * gndBounce, uNightFactor * wetAmt);
          float upperCatch = 1.0 - smoothstep(0.14, 0.58, loc.y);
          float sheenProfile = mix(upperCatch, 0.52 + 0.48 * upperCatch, uNightFactor);
          float gndSheenMod = mix(1.0, 0.08 + 2.95 * gndBounce, uNightFactor);
          float wetSheen = sheenProfile * wetAmt * (0.10 + 0.18 * uNightFactor) * mix(1.0, 0.55, uStormFactor) * gndSheenMod;
          col += mix(wetAlb, vec3(0.18, 0.24, 0.34), 0.72) * vec3(0.36, 0.50, 0.72) * wetSheen;
        }
      }
      if (uRaidFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(0.38, 0.30, 0.31), uRaidFactor * 0.86);
      }
      if (uSnowFactor > 0.01) {
        float swL = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = mix(col, vec3(swL), uSnowFactor * 0.36);
        col *= mix(vec3(1.0), mix(vec3(0.58, 0.74, 1.04), vec3(0.48, 0.66, 1.04), uNightFactor), uSnowFactor * 0.76);
        float topHat = 1.0 - smoothstep(0.13, 0.28, loc.y);
        vec3 sCol = mix(vec3(0.78, 0.88, 1.02), vec3(0.14, 0.24, 0.44), uNightFactor);
        col = mix(col, sCol, topHat * uSnowFactor * (isDockPorter ? 0.24 : 0.30));
      }
      if (uLightningFlash > 0.01) {
        col += wetAlb * vec3(0.40, 0.56, 0.90) * (uLightningFlash * 0.14);
      }

      // Synced L3 hanging lantern warm bounce for dock porters
      if (isDockPorter && uLanternInt > 0.01) {
        vec2 dl = vec2((sceneUv.x - uLanternPos.x) * 1.777, sceneUv.y - uLanternPos.y);
        float d = length(dl);
        float lRad = 0.36;
        if (d < lRad) {
          float normD = d / lRad;
          float att = pow(clamp(1.0 - normD, 0.0, 1.0), 1.65) / (1.0 + 1.8 * normD * normD);
          float sideCatch = 0.64 + 0.36 * (1.0 - smoothstep(0.22, 0.75, loc.x));
          float nightRainDamp = mix(1.0, 0.14, uNightFactor * wetAmt);
          col += wetAlb * vec3(1.08, 0.56, 0.18) * (uLanternInt * att * sideCatch * 0.30 * nightRainDamp);
        }
      }

      // Data-driven local fire/brazier/furnace warm light bounce (from manifest!)
      if (!isDockPorter && uLocalLightCount > 0) {
        float fireVis = 0.08 + 0.95 * max(uNightFactor, max(uSnowFactor * 0.72, max(uRainFactor * 0.60, uStormFactor * 0.82)));
        float pool = 0.0;
        for (int i = 0; i < 6; i++) {
          if (i >= uLocalLightCount) break;
          vec2 lp = uLocalLights[i].xy;
          float lr = max(uLocalLights[i].z, 0.04);
          float li = uLocalLights[i].w;
          float d = length((sceneUv - lp) * vec2(1.777, 1.0));
          if (d < lr) {
            float nd = d / lr;
            pool += exp(-nd * nd * 3.8) * li;
          }
        }
        col += wetAlb * vec3(1.16, 0.54, 0.16) * (pool * fireVis * 0.72);
      }

      // Distance atmospheric haze
      float hazeW = isDockPorter
        ? clamp(uFogStrength * 0.12 + uRainFactor * 0.04 + uStormFactor * 0.04, 0.0, 0.18)
        : clamp(uFogStrength * 0.32 + uRainFactor * 0.10 + uSnowFactor * 0.08, 0.0, 0.34);
      col = mix(col, uFogColor, hazeW);

      vec3 shdRgb = mix(vec3(0.016, 0.012, 0.009), vec3(0.022, 0.044, 0.092), uSnowFactor * (1.0 - uNightFactor * 0.5));
      float baseA = max(shdA, tex.a);
      vec3 outCol = mix(shdRgb, col, smoothstep(0.04, 0.35, tex.a));
      float outA = baseA * uOpacity;
      if (outA < 0.01) discard;

      vec3 enc = encodeHDR(outCol);
      gl_FragColor = vec4(enc * outA, outA);
    }
  `;

  const PLANE3_FG_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uTex;
    uniform float uTime;
    uniform float uWind;
    uniform vec3  uKeyTint;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uLightningFlash;
    ${GLSL_COMMON}
    void main(void) {
      vec2 sway = vec2(sin(uTime * 1.4 + vUv.y * 5.0), cos(uTime * 1.1 + vUv.x * 4.0) * 0.3) * (0.0018 * (0.4 + uWind + uStormFactor));
      vec4 tex = texture2D(uTex, clamp(vUv + sway, vec2(0.0), vec2(1.0)));
      if (tex.a < 0.02) discard;
      vec3 straight = clamp(tex.rgb / max(tex.a, 0.004), 0.0, 1.0);
      vec3 col = pow(straight, vec3(2.2)) * uKeyTint * mix(1.0, 0.62, uNightFactor);
      if (uRainFactor > 0.01 || uStormFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(0.45, 0.55, 0.72), clamp(uRainFactor * 0.75 + uStormFactor * 0.90, 0.0, 0.90));
      }
      if (uSnowFactor > 0.01) {
        col = mix(col, mix(vec3(0.72, 0.84, 1.0), vec3(0.12, 0.22, 0.42), uNightFactor), uSnowFactor * 0.28);
      }
      if (uLightningFlash > 0.01) {
        col += straight * vec3(0.36, 0.54, 0.96) * (uLightningFlash * 0.22);
      }
      vec3 enc = encodeHDR(col);
      gl_FragColor = vec4(enc * tex.a, tex.a);
    }
  `;

  const BLOOM_EXTRACT_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uSceneTex;
    uniform float uThreshold;
    uniform float uKnee;
    ${GLSL_COMMON}
    void main(void) {
      vec3 hdr = decodeHDR(texture2D(uSceneTex, vUv).rgb);
      float lum = dot(hdr, vec3(0.2126, 0.7152, 0.0722));
      float soft = smoothstep(uThreshold, uThreshold + uKnee, lum);
      float warmBias = smoothstep(0.0, 0.35, hdr.r - hdr.b);
      vec3 tint = mix(vec3(0.90, 0.96, 1.08), vec3(1.14, 0.88, 0.56), warmBias);
      vec3 bright = min(hdr * soft * tint, vec3(4.5));
      gl_FragColor = vec4(encodeHDR(bright), 1.0);
    }
  `;

  const BLOOM_BLUR_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uTex;
    uniform vec2 uDir;
    ${GLSL_COMMON}
    void main(void) {
      vec3 acc = decodeHDR(texture2D(uTex, vUv).rgb) * 0.227027;
      acc += decodeHDR(texture2D(uTex, clamp(vUv + uDir * 1.0, 0.002, 0.998)).rgb) * 0.1945946;
      acc += decodeHDR(texture2D(uTex, clamp(vUv - uDir * 1.0, 0.002, 0.998)).rgb) * 0.1945946;
      acc += decodeHDR(texture2D(uTex, clamp(vUv + uDir * 2.0, 0.002, 0.998)).rgb) * 0.1216216;
      acc += decodeHDR(texture2D(uTex, clamp(vUv - uDir * 2.0, 0.002, 0.998)).rgb) * 0.1216216;
      acc += decodeHDR(texture2D(uTex, clamp(vUv + uDir * 3.0, 0.002, 0.998)).rgb) * 0.054054;
      acc += decodeHDR(texture2D(uTex, clamp(vUv - uDir * 3.0, 0.002, 0.998)).rgb) * 0.054054;
      acc += decodeHDR(texture2D(uTex, clamp(vUv + uDir * 4.0, 0.002, 0.998)).rgb) * 0.016216;
      acc += decodeHDR(texture2D(uTex, clamp(vUv - uDir * 4.0, 0.002, 0.998)).rgb) * 0.016216;
      gl_FragColor = vec4(encodeHDR(acc), 1.0);
    }
  `;

  // Final Cinema Post Shader:
  // - 2.7K zoom=1.0 4-tap RGSS anti-alias prefilter (LapVar4 hd2k/sd756 <= 1.35x at 1x, >= 4.0x at 2x!)
  // - Symmetric top/bottom Tilt-Shift DoF in FIXED logical texels (1/1344, 1/756)
  // - 0.55s Radial Zoom-Blur L2 <-> L3 Transition + Warm Bloom + ACES Filmic + Linen Grain
  const WB2_POST_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSceneTex;
    uniform sampler2D uTransTex;
    uniform sampler2D uBloomTex;
    uniform sampler2D uGrainTex;
    uniform vec2  uTexelSize;          // 1 / renderTargetPixels (1/2688,1/1512 in hd2k; 1/1344,1/756 in sd756)
    uniform vec2  uLogicalRes;         // [1344, 756] — FIXED logical resolution for symmetric DoF!
    uniform vec2  uResolution;
    uniform float uIsHd2k;
    uniform float uZoom;
    uniform float uDofEnabled;
    uniform float uGrainEnabled;
    uniform float uBloomStrength;
    uniform float uTransMix;
    uniform float uTransBlur;
    uniform vec2  uTransFocus;
    ${GLSL_COMMON}

    vec3 acesFilmic(vec3 x) {
      x = max(x, vec3(0.0));
      const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
      return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    }

    vec3 sampleEnc(sampler2D t, vec2 p) {
      return texture2D(t, clamp(p, vec2(0.001), vec2(0.999))).rgb;
    }

    vec3 sampleRadial(sampler2D tex, vec2 uv, vec2 focus, float amt) {
      vec2 dir = (uv - focus) * amt * 0.045;
      vec3 sum = decodeHDR(sampleEnc(tex, uv)) * 0.28;
      sum += decodeHDR(sampleEnc(tex, uv - dir * 0.35)) * 0.22;
      sum += decodeHDR(sampleEnc(tex, uv - dir * 0.70)) * 0.18;
      sum += decodeHDR(sampleEnc(tex, uv + dir * 0.35)) * 0.18;
      sum += decodeHDR(sampleEnc(tex, uv + dir * 0.75)) * 0.14;
      return sum;
    }

    void main(void) {
      vec2 uv = vUv;
      vec3 hdr;

      if (uTransBlur > 0.005 || uTransMix > 0.005) {
        float zoomA = 1.0 + uTransMix * 0.34;
        vec2 uvA = clamp(uTransFocus + (uv - uTransFocus) / zoomA, vec2(0.002), vec2(0.998));
        float zoomB = 0.84 + uTransMix * 0.16;
        vec2 uvB = clamp(vec2(0.5) + (uv - vec2(0.5)) / zoomB, vec2(0.002), vec2(0.998));
        vec3 colA = sampleRadial(uSceneTex, uvA, uTransFocus, uTransBlur);
        vec3 colB = sampleRadial(uTransTex, uvB, vec2(0.5), uTransBlur * 0.75);
        hdr = mix(colA, colB, smoothstep(0.12, 0.88, uTransMix));
      } else {
        // 1. 2.7K zoom=1.0 4-tap RGSS sub-texel anti-alias prefilter (0.0 at zoom >= 1.28!)
        vec3 center = sampleEnc(uSceneTex, uv);
        float aaWeight = uIsHd2k * (1.0 - smoothstep(1.0, 1.28, uZoom));
        if (aaWeight > 0.001) {
          vec2 step2 = uTexelSize * 2.0;
          vec3 rgss = (
            sampleEnc(uSceneTex, uv + vec2( 0.38,  0.14) * step2) +
            sampleEnc(uSceneTex, uv + vec2(-0.38, -0.14) * step2) +
            sampleEnc(uSceneTex, uv + vec2(-0.14,  0.38) * step2) +
            sampleEnc(uSceneTex, uv + vec2( 0.14, -0.38) * step2)
          ) * 0.25;
          center = mix(center, rgss, aaWeight);
        }

        // 2. Zoom-aware CAS sharpening (attenuated to 0 at zoom=1.0 in hd2k, full at zoom >= 1.55!)
        float casScale = mix(1.0, smoothstep(1.18, 1.55, uZoom), uIsHd2k);
        vec3 sharpEnc = center;
        if (casScale > 0.005) {
          vec3 n = sampleEnc(uSceneTex, uv + vec2(0.0, -uTexelSize.y));
          vec3 s = sampleEnc(uSceneTex, uv + vec2(0.0,  uTexelSize.y));
          vec3 e = sampleEnc(uSceneTex, uv + vec2( uTexelSize.x, 0.0));
          vec3 w = sampleEnc(uSceneTex, uv + vec2(-uTexelSize.x, 0.0));
          vec3 mn = min(center, min(min(n, s), min(e, w)));
          vec3 mx = max(center, max(max(n, s), max(e, w)));
          vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(0.001)), 0.0, 1.0);
          vec3 wt = sqrt(amp) * (-0.11 * casScale);
          sharpEnc = clamp((center + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 0.988);
        }
        hdr = decodeHDR(sharpEnc);

        // 3. Strictly Symmetric Top & Bottom Tilt-Shift DoF in FIXED logical texels (1/1344, 1/756)!
        if (uDofEnabled > 0.5) {
          float topBlur = smoothstep(0.14, 0.01, uv.y) * 0.50;
          float botBlur = smoothstep(0.86, 0.99, uv.y) * 0.50;
          float coc = clamp(max(topBlur, botBlur), 0.0, 1.0);
          if (coc > 0.01) {
            float rad = 1.55 * coc;
            vec2 dofStep = (vec2(1.0) / max(uLogicalRes, vec2(1.0))) * rad;
            vec3 bSum = hdr * 0.24;
            for (int k = 0; k < 8; k++) {
              float ang = float(k) * 0.78539816;
              vec2 off = vec2(cos(ang), sin(ang)) * dofStep;
              bSum += decodeHDR(sampleEnc(uSceneTex, uv + off)) * 0.095;
            }
            hdr = mix(hdr, bSum, coc * 0.78);
          }
        }
      }

      // Warm HDR Bloom
      if (uBloomStrength > 0.001) {
        hdr += decodeHDR(texture2D(uBloomTex, uv).rgb) * uBloomStrength;
      }

      // ACES Filmic Tone Mapping + subtle cinema vignette
      vec3 mapped = acesFilmic(hdr * 1.06);
      vec2 vig = uv * 2.0 - 1.0;
      mapped *= clamp(1.0 - dot(vig, vig) * 0.075, 0.86, 1.0);
      vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));

      // Subtle museum linen grain (attenuated in highlights)
      if (uGrainEnabled > 0.5) {
        vec2 gUv = fract(uv * (uLogicalRes / 256.0) * 1.10);
        float weave = texture2D(uGrainTex, gUv).r - 0.5;
        float sLum = dot(srgb, vec3(0.299, 0.587, 0.114));
        float hiAtten = 1.0 - smoothstep(0.66, 0.94, sLum) * 0.68;
        srgb = clamp(srgb + vec3(weave * 0.036 * hiAtten), 0.0, 1.0);
      }

      gl_FragColor = vec4(srgb, 1.0);
    }
  `;

  function createQuadGeo(w, h) {
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', [0, 0, w, 0, w, h, 0, h], 2)
      .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
  }

  function createPropQuadGeo(w, h) {
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', [0, 0, w, 0, w, h, 0, h], 2)
      .addAttribute('aTextureCoord', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
  }

  let _cachedPropProgram = null;
  function getPropProgram() {
    if (!_cachedPropProgram) {
      _cachedPropProgram = PIXI.Program.from(WB2_PROP_MESH_VERT, WB2_PROP_FRAG);
    }
    return _cachedPropProgram;
  }

  function buildPropMaterial(tex, sharedUniforms) {
    return new PIXI.MeshMaterial(tex || PIXI.Texture.EMPTY, {
      program: getPropProgram(),
      uniforms: Object.assign({}, sharedUniforms),
    });
  }

  function createPropFilter(sharedUniforms) {
    const f = new PIXI.Filter(undefined, WB2_PROP_FRAG, Object.assign({}, sharedUniforms));
    f.padding = 0;
    return f;
  }

  // =========================================================================
  // 4. MAIN WB2 CINEMA ENGINE CLASS (100% DATA-DRIVEN)
  // =========================================================================
  class WB2CinemaEngine {
    constructor(containerEl, options) {
      if (!containerEl) throw new Error('WB2CinemaEngine requires a valid containerEl');
      if (typeof global.PIXI === 'undefined') {
        throw new Error('PIXI is not loaded. Include ./js/vendor/pixi-legacy.min.js first.');
      }
      const opts = options || {};
      this.container = containerEl;
      this.manifestUrl = opts.manifestUrl;
      if (!this.manifestUrl) throw new Error('WB2CinemaEngine requires options.manifestUrl');
      this.soundscape = opts.soundscape || null;

      this.onStateChange = typeof opts.onStateChange === 'function' ? opts.onStateChange : null;
      this.onFps = typeof opts.onFps === 'function' ? opts.onFps : null;
      this.onProgress = typeof opts.onProgress === 'function' ? opts.onProgress : null;
      this.onHotzoneHover = typeof opts.onHotzoneHover === 'function' ? opts.onHotzoneHover : null;
      this.onHotzoneClick = typeof opts.onHotzoneClick === 'function' ? opts.onHotzoneClick : null;

      const absManifest = new URL(this.manifestUrl, global.location ? global.location.href : 'http://localhost/');
      this._manifestHref = absManifest.href;
      this._manifestDirHref = new URL('./', absManifest).href;

      this.W = 1344;
      this.H = 756;
      this.hdW = 2688;
      this.hdH = 1512;
      this.safePadX = 36;
      this.safePadY = 16;

      this.manifest = null;
      this.sunKeyframes = [];
      this.app = null;
      this._destroyed = false;
      this._ready = false;
      this._tickerFn = null;
      this._cleanupListeners = null;

      this.state = {
        layer: 'L2',               // 'L2' | 'L3'
        resMode: 'hd2k',           // 'hd2k' | 'sd756'
        hour: 11.0,                // 0..24
        shadowsEnabled: true,
        objectIdOverlay: false,
        walkPathsOverlay: false,
        weather: 'clear',
        wind: 0.45,
        event: 'none',             // 'none' | 'raid' | 'festival' | 'wonder'
        reflectionEnabled: true,
        reflectionScale: 0.75,     // default 0.75x (supports 0.50, 0.75, 1.00)
        dofEnabled: true,
        grainEnabled: true,
        zoom: 1.0,
        panX: 0,
        panY: 0,
        baseScale: 1.0,
        parallaxTarget: [0, 0],
        parallaxCur: [0, 0],
        hoverId: 0,
        selectedId: 0,
        captureFreeze: false,
        rigidityTestMode: false,
      };

      this.wWeights = { clear: 1, rain: 0, storm: 0, snow: 0, autumn: 0 };
      this.raidWeight = 0;
      this.festivalWeight = 0;

      // Deterministic QA & animation state
      this.elapsed = 0;
      this._lockedAnimPhase = null;
      this._frozenTime = 0.0;
      this._lightningAge = 99.0;
      this._lightningPeak = 0.0;
      this._lightningFlash = 0.0;
      this._lightningTimer = 4.2;
      this._boltX = 0.54;
      this._boltSeed = 133742;
      this._lightningSegs = [];

      // Transition & Ceremony
      this._trans = { active: false, from: 'L2', to: 'L3', elapsed: 0, duration: 0.55, focusUV: [0.5, 0.65] };
      this._ceremony = { active: false, elapsed: 0, glow: 0 };

      // Runtime assets & collections
      this.zones = new Map();
      this.zoneOrder = [];
      this.dirtyComposite = true;
      this._activeResMode = null;
      this._actorSheets = new Map();
      this._l2Routes = new Map();
      this._l3Routes = new Map();
      this._l2Actors = [];
      this._l3Actors = [];
      this._l2Legend = new Map();
      this._l3Legend = new Map();
      this._l2OidPixels = null;
      this._l3OidPixels = null;

      // Particles & dynamic FX
      this._sparks = [];
      this._flames = [];
      this._smokePuffs = [];
      this._weatherParts = [];
      this._l2Lanterns = [];
      this._l3SkyLanterns = [];
      this._l3Braziers = [];
      this._emberTimer = 0;
      this._smokeTimer = 0;
      this._lanternTimer = 0;

      // L3 live lantern & reflection benchmark cache
      this._liveLanternPos = [0.28, 0.52];
      this._liveLanternInt = 0.0;
      this._reflectRtW = Math.round(1344 * 0.75);
      this._reflectRtH = Math.round(756 * 0.75);
      this._lastReflBench = null;
      this._shipBounds = { x: 0, y: 0, w: 0, h: 0 };

      this._fpsFrames = 0;
      this._fpsLast = performance.now();
      this.ready = null;
    }

    _resolveUrl(relPath) {
      if (!relPath) return null;
      const s = String(relPath).trim();
      if (!s) return null;
      if (/^(https?:|data:|blob:|\/)/i.test(s)) {
        return new URL(s, global.location ? global.location.href : this._manifestHref).href;
      }
      const baseDir = this.manifest && this.manifest.baseDir ? String(this.manifest.baseDir).replace(/^\.\/|\/$/g, '') : '';
      if (baseDir && baseDir !== '.' && (s.startsWith(baseDir + '/') || s === baseDir)) {
        return new URL(s, global.location ? global.location.href : this._manifestHref).href;
      }
      return new URL(s, this._manifestDirHref).href;
    }

    async init() {
      let loadDone = 0;
      let loadTotal = 2;
      const emitProg = (label) => {
        if (this.onProgress) this.onProgress(loadDone, loadTotal, label || '');
      };
      const optImg = (relPath) => {
        const url = this._resolveUrl(relPath);
        if (!url) return Promise.resolve(null);
        loadTotal++;
        return loadImage(url)
          .then((img) => { loadDone++; emitProg(); return img; })
          .catch(() => { loadDone++; emitProg(); return null; });
      };
      const optJson = (relPath) => {
        const url = this._resolveUrl(relPath);
        if (!url) return Promise.resolve(null);
        loadTotal++;
        return fetch(url)
          .then((r) => (r.ok ? r.json() : null))
          .then((j) => { loadDone++; emitProg(); return j; })
          .catch(() => { loadDone++; emitProg(); return null; });
      };

      emitProg('Fetching WB2 manifest...');
      const resp = await fetch(this._manifestHref);
      if (!resp.ok) throw new Error(`Failed to fetch manifest (${resp.status}): ${this._manifestHref}`);
      this.manifest = await resp.json();
      if (this._destroyed) return this;
      loadDone = 1;

      const m = this.manifest;
      if (Array.isArray(m.logicalResolution) && m.logicalResolution.length >= 2) {
        this.W = Math.round(Number(m.logicalResolution[0]) || 1344);
        this.H = Math.round(Number(m.logicalResolution[1]) || 756);
      }
      if (Array.isArray(m.hd2kResolution) && m.hd2kResolution.length >= 2) {
        this.hdW = Math.round(Number(m.hd2kResolution[0]) || this.W * 2);
        this.hdH = Math.round(Number(m.hd2kResolution[1]) || this.H * 2);
      } else {
        this.hdW = this.W * 2;
        this.hdH = this.H * 2;
      }

      this.sunKeyframes = Array.isArray(m.sunKeyframes)
        ? m.sunKeyframes.slice().sort((a, b) => Number(a.hour) - Number(b.hour))
        : [];

      const l2 = m.l2 || {};
      const l2a = l2.assets || {};
      const l3 = m.l3 || {};
      const l3a = l3.assets || {};
      const l3p = l3.props || {};
      const actorEntries = Object.entries(m.actors || {});
      const zoneEntries = Array.isArray(l2.zones)
        ? l2.zones.slice().sort((a, b) => (Number(a.zOrder) || 0) - (Number(b.zOrder) || 0))
        : [];

      emitProg('Loading scene textures & metadata...');
      const [
        l2BaseImgs,
        l3BaseImgs,
        l3PropImgs,
        l2LegendJson,
        l3LegendJson,
        l2PathsJson,
        l3PathsJson,
        loadedZones,
        loadedActors,
      ] = await Promise.all([
        Promise.all([
          optImg(l2a.s0Base),            // 0
          optImg(l2a.s0Base2k),          // 1
          optImg(l2a.s0Depth),           // 2
          optImg(l2a.s0Normal),          // 3
          optImg(l2a.s0ShadowsAm),       // 4
          optImg(l2a.s0ShadowsPm),       // 5
          optImg(l2a.s2ShadowsAm),       // 6
          optImg(l2a.s2ShadowsPm),       // 7
          optImg(l2a.waterMask),         // 8
          optImg(l2a.objectId),          // 9
          optImg(l2a.plane1Far),         // 10
          optImg(l2a.plane1Far2k),       // 11
          optImg(l2a.plane2MaskS0),      // 12
          optImg(l2a.plane2MaskS1),      // 13
          optImg(l2a.plane2MaskS2),      // 14
          optImg(l2a.plane3Fg),          // 15
          optImg(l2a.plane3Fg2k),        // 16
          optImg(l2a.skyCloudsTile),     // 17
          optImg(l2a.canvasGrain),       // 18
        ]),
        Promise.all([
          optImg(l3a.cleanBase),                // 0
          optImg(l3a.cleanBase2k),              // 1
          optImg(l3a.depth),                    // 2
          optImg(l3a.normal),                   // 3
          optImg(l3a.emissive),                 // 4
          optImg(l3a.waterMask),                // 5
          optImg(l3a.skyMask),                  // 6
          optImg(l3a.shadowsAm),                // 7
          optImg(l3a.shadowsPm),                // 8
          optImg(l3a.objectId),                 // 9
          optImg(l3a.dockFgOccluder),           // 10
          optImg(l3a.dockFgOccluder2k),         // 11
          optImg(l3a.bridgeParapetOccluder),    // 12
          optImg(l3a.bridgeParapetOccluder2k),  // 13
          optImg(l3a.harborPropsOccluder),      // 14
          optImg(l3a.harborPropsOccluder2k),    // 15
          optImg(l3a.plane3Fg),                 // 16
          optImg(l3a.plane3Fg2k),               // 17
        ]),
        Promise.all([
          optImg(l3p.shipRigid && l3p.shipRigid.albedo),         // 0
          optImg(l3p.shipRigid && l3p.shipRigid.albedo2k),       // 1
          optImg(l3p.shipCloth && l3p.shipCloth.albedo),         // 2
          optImg(l3p.shipCloth && l3p.shipCloth.albedo2k),       // 3
          optImg(l3p.shipPennant && l3p.shipPennant.albedo),     // 4
          optImg(l3p.shipPennant && l3p.shipPennant.albedo2k),   // 5
          optImg(l3p.lantern && l3p.lantern.albedo),             // 6
          optImg(l3p.lantern && l3p.lantern.albedo2k),           // 7
          optImg(l3p.lantern && l3p.lantern.emissive),           // 8
        ]),
        optJson(l2a.objectIdLegend),
        optJson(l3a.objectIdLegend),
        optJson(l2.walkPathsFile),
        optJson(l3.walkPathsFile),
        Promise.all(zoneEntries.map(async (z) => {
          const st1 = z.stages && (z.stages['1'] || z.stages[1]);
          const st2 = z.stages && (z.stages['2'] || z.stages[2]);
          const loadStage = async (st) => {
            if (!st) return null;
            const [alb, alb2k, dep, nrm, emi] = await Promise.all([
              optImg(st.albedo),
              optImg(st.albedo2k),
              optImg(st.depth),
              optImg(st.normal),
              optImg(st.emissive),
            ]);
            return { meta: st, imgs: { alb, alb2k, dep, nrm, emi } };
          };
          const [s1, s2] = await Promise.all([loadStage(st1), loadStage(st2)]);
          return { meta: z, s1, s2 };
        })),
        Promise.all(actorEntries.map(async ([name, cfg]) => {
          const [img, img2k, meta] = await Promise.all([
            optImg(cfg.image),
            optImg(cfg.image2k),
            typeof cfg.meta === 'string' ? optJson(cfg.meta) : Promise.resolve(cfg.meta || null),
          ]);
          return { name, img, img2k, meta: meta || {} };
        })),
      ]);

      if (this._destroyed) return this;
      emitProg('Initializing WebGL2 pipeline...');

      // ---------------------------------------------------------------------
      // SINGLE-TICKER ENFORCEMENT: Explicitly stop PIXI.Ticker.shared & system!
      // ---------------------------------------------------------------------
      if (PIXI.Ticker) {
        if (PIXI.Ticker.shared) {
          PIXI.Ticker.shared.autoStart = false;
          PIXI.Ticker.shared.stop();
        }
        if (PIXI.Ticker.system) {
          PIXI.Ticker.system.autoStart = false;
          PIXI.Ticker.system.stop();
        }
      }

      this.app = new PIXI.Application({
        resizeTo: this.container,
        resolution: Math.min(global.devicePixelRatio || 1, 2),
        autoDensity: true,
        antialias: true,
        sharedTicker: false,
        autoStart: true,
        preserveDrawingBuffer: true,
        backgroundColor: 0x090b0f,
        powerPreference: 'high-performance',
      });
      // Re-enforce shared/system tickers remain stopped after Application plugins mount
      if (PIXI.Ticker) {
        if (PIXI.Ticker.shared) { PIXI.Ticker.shared.autoStart = false; PIXI.Ticker.shared.stop(); }
        if (PIXI.Ticker.system) { PIXI.Ticker.system.autoStart = false; PIXI.Ticker.system.stop(); }
      }

      this.container.innerHTML = '';
      this.container.appendChild(this.app.view);
      this.app.view.style.display = 'block';
      this.app.view.style.width = '100%';
      this.app.view.style.height = '100%';

      // Common fallback GPU textures
      this.texWhite = makeSolidTex(255, 255, 255, 1, false);
      this.texBlack = makeSolidTex(0, 0, 0, 1, false);
      this.texTransparent = makeSolidTex(0, 0, 0, 0, false);
      this.texFlatNormal = makeSolidTex(128, 128, 255, 1, false);
      this.texMidDepth = makeSolidTex(128, 0, 0, 1, true);
      this.texZeroWater = makeSolidTex(0, 128, 128, 1, false);
      this.texZeroOid = makeSolidTex(0, 0, 0, 1, true);

      // Procedural FX textures
      this.texClouds = l2BaseImgs[17] ? makePixiTex(l2BaseImgs[17], false, true) : createProceduralCloudsTex();
      this.texGrain = l2BaseImgs[18] ? makePixiTex(l2BaseImgs[18], false, true) : createProceduralCanvasGrainTex();
      this.texWarmGlow = createRadialGlowTex(128, [
        [0.0, 'rgba(255,246,198,1.0)'],
        [0.28, 'rgba(255,186,78,0.78)'],
        [0.62, 'rgba(255,112,24,0.28)'],
        [1.0, 'rgba(255,64,0,0.0)'],
      ]);
      this.texSpark = createRadialGlowTex(32, [
        [0.0, 'rgba(255,252,230,1.0)'],
        [0.4, 'rgba(255,196,82,0.85)'],
        [1.0, 'rgba(255,110,16,0.0)'],
      ]);
      this.texFlame = createRadialGlowTex(64, [
        [0.0, 'rgba(255,250,210,1.0)'],
        [0.32, 'rgba(255,172,56,0.84)'],
        [0.72, 'rgba(230,78,18,0.32)'],
        [1.0, 'rgba(180,36,0,0.0)'],
      ]);
      this.texSmoke = createSmokeTex();
      this.texRain = createRainTex();
      this.texSnowSharp = createSnowTex(false);
      this.texSnowBokeh = createSnowTex(true);
      this.texLeaf = createLeafTex();
      this.texSkyLantern = createSkyLanternTex();

      // Extract CPU 0-AA Object-ID lookup arrays (imageSmoothingEnabled = false!)
      const extractOidCpu = (img) => {
        if (!img) return null;
        const c = document.createElement('canvas');
        c.width = this.W; c.height = this.H;
        const ctx = c.getContext('2d', { willReadFrequently: true });
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(img, 0, 0, this.W, this.H);
        return ctx.getImageData(0, 0, this.W, this.H).data;
      };
      this._l2OidPixels = extractOidCpu(l2BaseImgs[9]);
      this._l3OidPixels = extractOidCpu(l3BaseImgs[9]);
      this._l2Legend = normalizeObjectIdLegend(l2LegendJson);
      this._l3Legend = normalizeObjectIdLegend(l3LegendJson);

      // L2 GPU textures
      this.texL2 = {
        s0Base: makePixiTex(l2BaseImgs[0], false, false) || this.texBlack,
        s0Base2k: makePixiTex(l2BaseImgs[1], false, false),
        s0Depth: makePixiTex(l2BaseImgs[2], true, false) || this.texMidDepth,
        s0Normal: makePixiTex(l2BaseImgs[3], false, false) || this.texFlatNormal,
        s0ShadowsAm: makePixiTex(l2BaseImgs[4], false, false) || this.texWhite,
        s0ShadowsPm: makePixiTex(l2BaseImgs[5], false, false) || this.texWhite,
        s2ShadowsAm: makePixiTex(l2BaseImgs[6], false, false) || makePixiTex(l2BaseImgs[4], false, false) || this.texWhite,
        s2ShadowsPm: makePixiTex(l2BaseImgs[7], false, false) || makePixiTex(l2BaseImgs[5], false, false) || this.texWhite,
        waterMask: makePixiTex(l2BaseImgs[8], false, false) || this.texZeroWater,
        objectId: makePixiTex(l2BaseImgs[9], true, false) || this.texZeroOid,
        plane1Far: makePixiTex(l2BaseImgs[10], false, false),
        plane1Far2k: makePixiTex(l2BaseImgs[11], false, false),
        plane2MaskS0: makePixiTex(l2BaseImgs[12], false, false),
        plane2MaskS1: makePixiTex(l2BaseImgs[13], false, false),
        plane2MaskS2: makePixiTex(l2BaseImgs[14], false, false),
        plane3Fg: makePixiTex(l2BaseImgs[15], false, false),
        plane3Fg2k: makePixiTex(l2BaseImgs[16], false, false),
      };

      // L3 GPU textures
      this.texL3 = {
        cleanBase: makePixiTex(l3BaseImgs[0], false, false) || this.texBlack,
        cleanBase2k: makePixiTex(l3BaseImgs[1], false, false),
        depth: makePixiTex(l3BaseImgs[2], true, false) || this.texMidDepth,
        normal: makePixiTex(l3BaseImgs[3], false, false) || this.texFlatNormal,
        emissive: makePixiTex(l3BaseImgs[4], false, false) || this.texBlack,
        waterMask: makePixiTex(l3BaseImgs[5], false, false) || this.texZeroWater,
        skyMask: makePixiTex(l3BaseImgs[6], false, false),
        shadowsAm: makePixiTex(l3BaseImgs[7], false, false) || this.texWhite,
        shadowsPm: makePixiTex(l3BaseImgs[8], false, false) || this.texWhite,
        objectId: makePixiTex(l3BaseImgs[9], true, false) || this.texZeroOid,
        dockFgOccluder: makePixiTex(l3BaseImgs[10], false, false),
        dockFgOccluder2k: makePixiTex(l3BaseImgs[11], false, false),
        bridgeParapetOccluder: makePixiTex(l3BaseImgs[12], false, false),
        bridgeParapetOccluder2k: makePixiTex(l3BaseImgs[13], false, false),
        harborPropsOccluder: makePixiTex(l3BaseImgs[14], false, false),
        harborPropsOccluder2k: makePixiTex(l3BaseImgs[15], false, false),
        plane3Fg: makePixiTex(l3BaseImgs[16], false, false),
        plane3Fg2k: makePixiTex(l3BaseImgs[17], false, false),
      };

      this.texL3Props = {
        shipRigid: makePixiTex(l3PropImgs[0], false, false),
        shipRigid2k: makePixiTex(l3PropImgs[1], false, false),
        shipCloth: makePixiTex(l3PropImgs[2], false, false),
        shipCloth2k: makePixiTex(l3PropImgs[3], false, false),
        shipPennant: makePixiTex(l3PropImgs[4], false, false) || (l3p.shipPennant ? createFallbackPennantTex() : null),
        shipPennant2k: makePixiTex(l3PropImgs[5], false, false),
        lantern: makePixiTex(l3PropImgs[6], false, false),
        lantern2k: makePixiTex(l3PropImgs[7], false, false),
        lanternEmi: makePixiTex(l3PropImgs[8], false, false),
      };

      this.hasHd2k = Boolean(this.texL2.s0Base2k || this.texL3.cleanBase2k);
      if (!this.hasHd2k) this.state.resMode = 'sd756';

      // Register actor sprite sheets
      for (const a of loadedActors) {
        if (!a.img && !a.img2k) continue;
        const meta = a.meta || {};
        const cols = Math.max(1, Number(meta.cols) || 6);
        const rows = Math.max(1, Number(meta.rows) || 2);
        const fw = Number(meta.frameWidth) || (a.img ? Math.round(a.img.width / cols) : 128);
        const fh = Number(meta.frameHeight) || (a.img ? Math.round(a.img.height / rows) : 128);
        const anchorArr = Array.isArray(meta.anchor) ? meta.anchor : [fw * 0.5, fh * 0.94];
        const walkFrames = Array.isArray(meta.walkFrames) && meta.walkFrames.length
          ? meta.walkFrames.map(Number)
          : Array.from({ length: cols }, (_, i) => i);
        const idleFrames = Array.isArray(meta.idleFrames) && meta.idleFrames.length
          ? meta.idleFrames.map(Number)
          : [walkFrames[0] || 0];
        this._actorSheets.set(a.name, {
          name: a.name,
          tex: makePixiTex(a.img || a.img2k, false, false),
          tex2k: makePixiTex(a.img2k, false, false),
          cols,
          rows,
          fw,
          fh,
          anchorUv: [clamp(anchorArr[0] / fw, 0, 1), clamp(anchorArr[1] / fh, 0, 1)],
          fps: Number(meta.fps) || 6.8,
          facing: String(meta.facing || 'right').toLowerCase() === 'left' ? -1 : 1,
          walkFrames,
          idleFrames,
          variants: meta.variants || null,
        });
      }

      // Register L2 & L3 3D projected routes
      if (l2PathsJson && Array.isArray(l2PathsJson.routes)) {
        for (const r of l2PathsJson.routes) {
          const nr = normalizeRoute(r, this.W, this.H);
          if (nr) this._l2Routes.set(nr.id, nr);
        }
      }
      if (l3PathsJson && Array.isArray(l3PathsJson.routes)) {
        for (const r of l3PathsJson.routes) {
          const nr = normalizeRoute(r, this.W, this.H);
          if (nr) this._l3Routes.set(nr.id, nr);
        }
      }

      // Register all manifest L2 zones (ZERO hardcoding!)
      loadedZones.forEach(({ meta, s1, s2 }, idx) => {
        const buildStageRec = (stObj, stageNum) => {
          if (!stObj) return null;
          const r = normalizeRect(stObj.meta.rect, this.W, this.H);
          return {
            meta: stObj.meta,
            rect: r,
            rectNorm: new Float32Array([r.x / this.W, r.y / this.H, r.w / this.W, r.h / this.H]),
            seed: (idx + 1) * (stageNum === 1 ? 2.31 : 1.73),
            tex: {
              albedo: makePixiTex(stObj.imgs.alb, false, false),
              albedo2k: makePixiTex(stObj.imgs.alb2k, false, false),
              depth: makePixiTex(stObj.imgs.dep, true, false),
              normal: makePixiTex(stObj.imgs.nrm, false, false),
              emissive: makePixiTex(stObj.imgs.emi, false, false),
            },
          };
        };
        const rec = {
          id: meta.id,
          meta,
          stage1: buildStageRec(s1, 1),
          stage2: buildStageRec(s2, 2),
          stage: 2,
          s1Progress: 0.0,
          s2Progress: s2 ? 1.0 : 0.0,
          progress: s2 ? 1.0 : 0.0,
          anim: null,
        };
        this.zones.set(rec.id, rec);
        this.zoneOrder.push(rec);
      });

      // Resolve audio profile defaults if provided
      const ap = m.audioProfile || {};
      this._audioProfile = {
        defaultLayer: ap.defaultLayer || 'L2',
        l2Layer: ap.l2Layer || 'L2',
        l3Layer: ap.l3Layer || 'L3',
        defaultWeather: ap.defaultWeather || 'clear',
      };
      if (this.soundscape) {
        try {
          this.soundscape.setLayer(this._audioProfile.l2Layer, true);
          this.soundscape.setWeather(this.state.weather, true);
        } catch (_) {}
      }

      // Build render targets, scene graphs, actors, props, and interaction bindings
      this._initRenderTargets();
      this._initCompositors();
      this._initL2Scene();
      this._initL3Scene();
      this._initWeatherParticles();
      this._initPostPipeline();
      this._initInteraction();

      this._syncResolutionTextures(true);
      this.rebuildCompositeBuffers();
      this._lightningSegs = buildLightningTree(this._boltSeed, this.W, this.H, this._boltX);

      // Remove Pixi's unthrottled render callback so _tickerFn controls step+render with non-blocking WebGL2 GPU backpressure pacing
      try { this.app.ticker.remove(this.app.render, this.app); } catch (_) {}
      this._gpuSync = null;
      this._lastTickWallMs = performance.now();
      this._tickerFn = () => {
        if (this._destroyed || this.state.captureFreeze) return;
        const gl = this.app && this.app.renderer && this.app.renderer.gl;
        if (this._gpuSync && gl && typeof gl.clientWaitSync === 'function') {
          const st = gl.clientWaitSync(this._gpuSync, 0, 0);
          if (st === gl.TIMEOUT_EXPIRED) {
            return; // Previous GPU frame still rasterizing — never pile up GPU backlog!
          }
          try { gl.deleteSync(this._gpuSync); } catch (_) {}
          this._gpuSync = null;
        }
        const now = performance.now();
        const wallSec = Math.max(0.001, (now - (this._lastTickWallMs || now)) / 1000.0);
        this._lastTickWallMs = now;
        const dt = Math.min((this.app.ticker.deltaMS || 16.67) / 1000.0, 0.1);
        const transDt = Math.min(wallSec, 0.65);
        this.step(dt, false, transDt);
        this.app.render();
        if (gl && typeof gl.fenceSync === 'function') {
          try {
            this._gpuSync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
            gl.flush();
          } catch (_) {
            this._gpuSync = null;
          }
        }
        this._fpsFrames++;
        if (now - this._fpsLast >= 500) {
          const fps = Math.round((this._fpsFrames * 1000) / Math.max(now - this._fpsLast, 1));
          this._fpsFrames = 0;
          this._fpsLast = now;
          if (this.onFps) this.onFps(fps);
        }
      };
      this.app.ticker.add(this._tickerFn, null, PIXI.UPDATE_PRIORITY.NORMAL);

      this._ready = true;
      this.step(0.016, false);
      this.app.render();
      this._emitState();
      return this;
    }

    _isHd2kActive() {
      return this.state.resMode === 'hd2k' && this.hasHd2k;
    }

    _initRenderTargets() {
      const mkRT = (w, h, res, nearest) => PIXI.RenderTexture.create({
        width: w,
        height: h,
        resolution: res || 1,
        scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
        mipmap: PIXI.MIPMAP_MODES.OFF,
      });

      const sceneRes = this._isHd2kActive() ? 2 : 1;
      this.sceneRT = mkRT(this.W, this.H, sceneRes, false);
      this.transRT = mkRT(this.W, this.H, sceneRes, false);

      // Bloom quarter-res ping-pong
      const bw = Math.max(128, Math.round(this.W * 0.25));
      const bh = Math.max(72, Math.round(this.H * 0.25));
      this.bloomRT1 = mkRT(bw, bh, 1, false);
      this.bloomRT2 = mkRT(bw, bh, 1, false);
      this._bloomW = bw;
      this._bloomH = bh;

      // L2 Composite G-buffer ping-pong RTs
      this.compAlbA = mkRT(this.W, this.H, sceneRes, false);
      this.compAlbB = mkRT(this.W, this.H, sceneRes, false);
      this.compDepA = mkRT(this.W, this.H, 1, true);
      this.compDepB = mkRT(this.W, this.H, 1, true);
      this.compNrmA = mkRT(this.W, this.H, 1, false);
      this.compNrmB = mkRT(this.W, this.H, 1, false);
      this.compEmiA = mkRT(this.W, this.H, 1, false);
      this.compEmiB = mkRT(this.W, this.H, 1, false);
      this.compShdA = mkRT(this.W, this.H, 1, false);
      this.compShdB = mkRT(this.W, this.H, 1, false);
      this.compCutA = mkRT(this.W, this.H, 1, false);
      this.compCutB = mkRT(this.W, this.H, 1, false);

      // L3 Sky FX mask RT (for lightning + far sky lanterns strictly behind stone bridge/cliffs/ship)
      this.l3SkyFxRT = mkRT(this.W, this.H, 1, false);

      // M3 v2 Pass 1 Planar Water Reflection RT (default 0.75x!)
      this._reflectRtW = Math.max(128, Math.round(this.W * this.state.reflectionScale));
      this._reflectRtH = Math.max(72, Math.round(this.H * this.state.reflectionScale));
      this.reflectRT = mkRT(this._reflectRtW, this._reflectRtH, 1, false);
    }

    _rebuildSceneResTargets() {
      const sceneRes = this._isHd2kActive() ? 2 : 1;
      const replaceRT = (oldRT, w, h) => {
        const next = PIXI.RenderTexture.create({
          width: w, height: h, resolution: sceneRes,
          scaleMode: PIXI.SCALE_MODES.LINEAR, mipmap: PIXI.MIPMAP_MODES.OFF,
        });
        if (oldRT) oldRT.destroy(true);
        return next;
      };
      this.sceneRT = replaceRT(this.sceneRT, this.W, this.H);
      this.transRT = replaceRT(this.transRT, this.W, this.H);
      this.compAlbA = replaceRT(this.compAlbA, this.W, this.H);
      this.compAlbB = replaceRT(this.compAlbB, this.W, this.H);
      if (this.postUniforms) {
        this.postUniforms.uSceneTex = this.sceneRT;
        this.postUniforms.uTransTex = this.transRT;
      }
      if (this.bloomExtractUniforms) {
        this.bloomExtractUniforms.uSceneTex = this.sceneRT;
      }
      this.dirtyComposite = true;
    }

    _initCompositors() {
      const geo = createQuadGeo(this.W, this.H);
      this._compChanUniforms = {
        uPrevTex: this.texBlack,
        uZoneTex: this.texBlack,
        uZoneAlphaTex: this.texWhite,
        uZoneRect: new Float32Array([0, 0, 1, 1]),
        uProgress: 0,
        uSeed: 1.0,
        uMode: 0,
      };
      this._compChanMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, CHANNEL_COMP_FRAG, this._compChanUniforms));

      this._compDepthUniforms = {
        uPrevDepth: this.texMidDepth,
        uZoneDepth: this.texMidDepth,
        uZoneAlphaTex: this.texWhite,
        uZoneRect: new Float32Array([0, 0, 1, 1]),
        uProgress: 0,
        uSeed: 1.0,
      };
      this._compDepthMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, DEPTH_COMP_FRAG, this._compDepthUniforms));

      this._copySprite = new PIXI.Sprite(this.texBlack);
      this._copySprite.width = this.W;
      this._copySprite.height = this.H;
    }

    _copyTexToRT(tex, targetRT) {
      this._copySprite.texture = tex || this.texBlack;
      this._copySprite.width = this.W;
      this._copySprite.height = this.H;
      this.app.renderer.render(this._copySprite, { renderTexture: targetRT, clear: true });
    }

    rebuildCompositeBuffers() {
      const is2k = this._isHd2kActive();
      const baseAlb = (is2k && this.texL2.s0Base2k) ? this.texL2.s0Base2k : this.texL2.s0Base;
      this._copyTexToRT(baseAlb, this.compAlbA);
      this._copyTexToRT(this.texL2.s0Depth, this.compDepA);
      this._copyTexToRT(this.texL2.s0Normal, this.compNrmA);
      this._copyTexToRT(this.texBlack, this.compEmiA);
      this._copyTexToRT(this.texBlack, this.compShdA);
      this._copyTexToRT(this.texL2.plane2MaskS0 || this.texWhite, this.compCutA);

      let albSrc = this.compAlbA, albDst = this.compAlbB;
      let depSrc = this.compDepA, depDst = this.compDepB;
      let nrmSrc = this.compNrmA, nrmDst = this.compNrmB;
      let emiSrc = this.compEmiA, emiDst = this.compEmiB;
      let shdSrc = this.compShdA, shdDst = this.compShdB;
      let cutSrc = this.compCutA, cutDst = this.compCutB;

      const applyStage = (st, prog, shadowW, maskTex, suppressEmi = false) => {
        if (!st || prog <= 0.001) return;
        const albTex = (is2k && st.tex.albedo2k) ? st.tex.albedo2k : st.tex.albedo;
        const alphaTex = st.tex.albedo || albTex || this.texWhite;
        if (albTex) {
          this._compChanUniforms.uPrevTex = albSrc;
          this._compChanUniforms.uZoneTex = albTex;
          this._compChanUniforms.uZoneAlphaTex = albTex;
          this._compChanUniforms.uZoneRect = st.rectNorm;
          this._compChanUniforms.uProgress = prog;
          this._compChanUniforms.uSeed = st.seed;
          this._compChanUniforms.uMode = 0;
          this.app.renderer.render(this._compChanMesh, { renderTexture: albDst, clear: true });
          [albSrc, albDst] = [albDst, albSrc];
        }
        if (st.tex.depth) {
          this._compDepthUniforms.uPrevDepth = depSrc;
          this._compDepthUniforms.uZoneDepth = st.tex.depth;
          this._compDepthUniforms.uZoneAlphaTex = alphaTex;
          this._compDepthUniforms.uZoneRect = st.rectNorm;
          this._compDepthUniforms.uProgress = prog;
          this._compDepthUniforms.uSeed = st.seed;
          this.app.renderer.render(this._compDepthMesh, { renderTexture: depDst, clear: true });
          [depSrc, depDst] = [depDst, depSrc];
        }
        if (st.tex.normal) {
          this._compChanUniforms.uPrevTex = nrmSrc;
          this._compChanUniforms.uZoneTex = st.tex.normal;
          this._compChanUniforms.uZoneAlphaTex = alphaTex;
          this._compChanUniforms.uZoneRect = st.rectNorm;
          this._compChanUniforms.uProgress = prog;
          this._compChanUniforms.uSeed = st.seed;
          this._compChanUniforms.uMode = 1;
          this.app.renderer.render(this._compChanMesh, { renderTexture: nrmDst, clear: true });
          [nrmSrc, nrmDst] = [nrmDst, nrmSrc];
        }
        if (st.tex.emissive && !suppressEmi) {
          this._compChanUniforms.uPrevTex = emiSrc;
          this._compChanUniforms.uZoneTex = st.tex.emissive;
          this._compChanUniforms.uZoneAlphaTex = alphaTex;
          this._compChanUniforms.uZoneRect = st.rectNorm;
          this._compChanUniforms.uProgress = prog;
          this._compChanUniforms.uSeed = st.seed;
          this._compChanUniforms.uMode = 2;
          this.app.renderer.render(this._compChanMesh, { renderTexture: emiDst, clear: true });
          [emiSrc, emiDst] = [emiDst, emiSrc];
        }
        if (albTex) {
          // Accumulate local S2 shadow blend mask
          this._compChanUniforms.uPrevTex = shdSrc;
          this._compChanUniforms.uZoneTex = alphaTex;
          this._compChanUniforms.uZoneAlphaTex = alphaTex;
          this._compChanUniforms.uZoneRect = st.rectNorm;
          this._compChanUniforms.uProgress = prog;
          this._compChanUniforms.uSeed = shadowW;
          this._compChanUniforms.uMode = 3;
          this.app.renderer.render(this._compChanMesh, { renderTexture: shdDst, clear: true });
          [shdSrc, shdDst] = [shdDst, shdSrc];

          // Expand L2 Plane 2 skyline cutout mask cleanly where this built zone rises
          if (this.texL2.plane2MaskS0) {
            this._compChanUniforms.uPrevTex = cutSrc;
            this._compChanUniforms.uZoneTex = alphaTex;
            this._compChanUniforms.uZoneAlphaTex = alphaTex;
            this._compChanUniforms.uZoneRect = st.rectNorm;
            this._compChanUniforms.uProgress = prog;
            this._compChanUniforms.uSeed = 1.0;
            this._compChanUniforms.uMode = 3;
            this.app.renderer.render(this._compChanMesh, { renderTexture: cutDst, clear: true });
            [cutSrc, cutDst] = [cutDst, cutSrc];
          }
        }
        void maskTex;
      };

      for (const z of this.zoneOrder) {
        const supRoofEmi = this._getRoofFireSuppression(z.id) > 0.15;
        if (z.s1Progress > 0.001) applyStage(z.stage1, z.s1Progress, 0.55, this.texL2.plane2MaskS1, false);
        if (z.s2Progress > 0.001) applyStage(z.stage2, z.s2Progress, 1.0, this.texL2.plane2MaskS2, supRoofEmi);
      }

      if (this.l2StageUniforms) {
        this.l2StageUniforms.uAlbedo = albSrc;
        this.l2StageUniforms.uDepth = depSrc;
        this.l2StageUniforms.uNormal = nrmSrc;
        this.l2StageUniforms.uEmissive = emiSrc;
        this.l2StageUniforms.uStageShadowMix = shdSrc;
        this.l2StageUniforms.uCutoutMask = cutSrc;
      }
      this._curL2Depth = depSrc;
      this.dirtyComposite = false;
    }

    _makeStageUniforms(isL3) {
      const zeroPos = new Float32Array(16 * 4);
      const zeroCol = new Float32Array(16 * 4);
      return {
        uAlbedo: isL3 ? this.texL3.cleanBase : this.compAlbA,
        uDepth: isL3 ? this.texL3.depth : this.compDepA,
        uNormal: isL3 ? this.texL3.normal : this.compNrmA,
        uEmissive: isL3 ? this.texL3.emissive : this.compEmiA,
        uWaterMask: isL3 ? this.texL3.waterMask : this.texL2.waterMask,
        uObjectIdTex: isL3 ? this.texL3.objectId : this.texL2.objectId,
        uShadowsAm: isL3 ? this.texL3.shadowsAm : this.texL2.s0ShadowsAm,
        uShadowsPm: isL3 ? this.texL3.shadowsPm : this.texL2.s0ShadowsPm,
        uShadowsS2Am: isL3 ? this.texL3.shadowsAm : this.texL2.s2ShadowsAm,
        uShadowsS2Pm: isL3 ? this.texL3.shadowsPm : this.texL2.s2ShadowsPm,
        uStageShadowMix: this.compShdA,
        uCutoutMask: isL3 ? this.texWhite : this.compCutA,
        uLogicalRes: new Float32Array([this.W, this.H]),
        uTime: 0.0,
        uIsL3: isL3 ? 1.0 : 0.0,
        uUseCutout: (!isL3 && !!this.texL2.plane2MaskS0) ? 1.0 : 0.0,
        uShadowWeightsAm: new Float32Array([0, 1, 0]),
        uShadowWeightsPm: new Float32Array([0, 0, 0]),
        uShadowsEnabled: 1.0,
        uShadowStrength: 0.8,
        uGlobalShadowMix: 1.0,
        uShowObjectIdOverlay: 0.0,
        uHoverId: 0.0,
        uSelectedId: 0.0,
        uSunDir: new Float32Array([0.3, -0.5, 0.8]),
        uKeyTint: new Float32Array([1, 1, 1]),
        uShadowTint: new Float32Array([0.55, 0.62, 0.80]),
        uRimColor: new Float32Array([1.0, 0.82, 0.56]),
        uRimStrength: 0.16,
        uFogColor: new Float32Array([0.5, 0.56, 0.70]),
        uFogStrength: 0.16,
        uNightFactor: 0.0,
        uCloudStrength: 0.6,
        uRainFactor: 0.0,
        uStormFactor: 0.0,
        uSnowFactor: 0.0,
        uAutumnFactor: 0.0,
        uRaidFactor: 0.0,
        uLightningFlash: 0.0,
        uWonderGlow: 0.0,
        uWonderGlowUV: new Float32Array([0.5, 0.25]),
        uLightCount: 0,
        uLightPosRad: zeroPos,
        uLightColInt: zeroCol,
      };
    }

    _initL2Scene() {
      const l2 = this.manifest.l2 || {};
      this.l2Root = new PIXI.Container();
      const geo = createQuadGeo(this.W, this.H);

      // Plane 0: Dynamic Skybox
      this.l2SkyUniforms = {
        uCloudTex: this.texClouds,
        uTime: 0,
        uHorizonY: Number(l2.horizonY) || 0.26,
        uParallaxUv: new Float32Array([0, 0]),
        uSkyZenith: new Float32Array([0.12, 0.36, 0.74]),
        uSkyHorizon: new Float32Array([0.66, 0.78, 0.86]),
        uSunGlowCol: new Float32Array([1.05, 0.96, 0.76]),
        uSunScreenPos: new Float32Array([0.5, 0.08]),
        uCloudLitCol: new Float32Array([1.02, 0.98, 0.90]),
        uCloudShdCol: new Float32Array([0.44, 0.52, 0.66]),
        uCloudOpacity: 0.55,
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uSnowFactor: 0,
        uRaidFactor: 0,
        uLightningFlash: 0,
        uBoltX: 0.52,
        uBoltSeed: 1.7,
      };
      this.l2SkyMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, PLANE0_SKY_FRAG, this.l2SkyUniforms));
      this.l2Root.addChild(this.l2SkyMesh);

      // Plane 1: Far Mountains
      this.l2Plane1Layer = new PIXI.Container();
      this.l2FarUniforms = {
        uTex: this.texL2.plane1Far || this.texTransparent,
        uKeyTint: new Float32Array([1, 1, 1]),
        uFogColor: new Float32Array([0.5, 0.56, 0.70]),
        uFogStrength: 0.2,
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uSnowFactor: 0,
        uRaidFactor: 0,
        uLightningFlash: 0,
      };
      this.l2FarMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, PLANE1_FAR_FRAG, this.l2FarUniforms));
      this.l2FarMesh.visible = !!this.texL2.plane1Far;
      this.l2Plane1Layer.addChild(this.l2FarMesh);
      this.l2Root.addChild(this.l2Plane1Layer);

      // Plane 2: Midground Stage + FX + Actors
      this.l2Plane2Layer = new PIXI.Container();
      this.l2StageUniforms = this._makeStageUniforms(false);
      // Set wonder hotspot UV from manifest (zero hardcode!)
      const wonderZone = this.zoneOrder.find((z) => z.meta && z.meta.isWonder);
      if (wonderZone && wonderZone.meta.hotspot) {
        const huv = normalizeUV(wonderZone.meta.hotspot, 0.5, 0.25);
        this.l2StageUniforms.uWonderGlowUV[0] = huv[0];
        this.l2StageUniforms.uWonderGlowUV[1] = huv[1];
      }
      this.l2StageMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, WB2_STAGE_FRAG, this.l2StageUniforms));
      this.l2Plane2Layer.addChild(this.l2StageMesh);

      this.l2SmokeLayer = new PIXI.Container();
      this.l2FlameLayer = new PIXI.Container();
      this.l2SparkLayer = new PIXI.Container();
      this.l2ActorLayer = new PIXI.Container();
      this.l2ActorLayer.sortableChildren = true;
      this.l2LanternLayer = new PIXI.Container();
      this.l2Plane2Layer.addChild(this.l2SmokeLayer);
      this.l2Plane2Layer.addChild(this.l2FlameLayer);
      this.l2Plane2Layer.addChild(this.l2ActorLayer);
      this.l2Plane2Layer.addChild(this.l2SparkLayer);
      this.l2Plane2Layer.addChild(this.l2LanternLayer);
      this.l2Root.addChild(this.l2Plane2Layer);

      // Plane 3: Foreground Framing
      this.l2Plane3Layer = new PIXI.Container();
      this.l2FgUniforms = {
        uTex: this.texL2.plane3Fg || this.texTransparent,
        uTime: 0,
        uWind: 0.45,
        uKeyTint: new Float32Array([1, 1, 1]),
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uSnowFactor: 0,
        uLightningFlash: 0,
      };
      this.l2FgMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, PLANE3_FG_FRAG, this.l2FgUniforms));
      this.l2FgMesh.visible = !!this.texL2.plane3Fg;
      this.l2Plane3Layer.addChild(this.l2FgMesh);
      this.l2Root.addChild(this.l2Plane3Layer);

      // L2 Weather & Walk Paths Debug
      this.l2WeatherLayer = new PIXI.Container();
      this.l2Root.addChild(this.l2WeatherLayer);
      this.l2PathsGfx = new PIXI.Graphics();
      this.l2PathsLabels = new PIXI.Container();
      this.l2Plane2Layer.addChild(this.l2PathsGfx);
      this.l2Plane2Layer.addChild(this.l2PathsLabels);

      // Instantiate manifest zone braziers / flames
      this._initL2ZoneFlames();
      // Instantiate manifest L2 actors on 3D routes
      this._initLayerActors(false);
    }

    _initL2ZoneFlames() {
      for (const z of this.zoneOrder) {
        for (const [stNum, stRec] of [[1, z.stage1], [2, z.stage2]]) {
          if (!stRec || !stRec.meta || !stRec.meta.fx) continue;
          const fx = stRec.meta.fx;
          const addFlame = (pt, kind) => {
            const [u, v] = normalizeUV(pt, 0.5, 0.5);
            const sp = new PIXI.Sprite(this.texFlame);
            sp.anchor.set(0.5, 0.72);
            sp.blendMode = PIXI.BLEND_MODES.ADD;
            sp.position.set(u * this.W, v * this.H);
            this.l2FlameLayer.addChild(sp);
            this._flames.push({
              sp,
              zoneId: z.id,
              stageGate: stNum,
              kind,
              isRoofBrazier: kind === 'brazier' && stNum === 2,
              baseX: u * this.W,
              baseY: v * this.H,
              scale: Number(pt.scale) || (kind === 'furnace' ? 0.34 : 0.26),
              phase: Math.random() * Math.PI * 2,
            });
          };
          if (Array.isArray(fx.braziers)) fx.braziers.forEach((b) => addFlame(b, 'brazier'));
          if (Array.isArray(fx.furnaces)) fx.furnaces.forEach((f) => addFlame(f, 'furnace'));
        }
      }
    }

    _initL3Scene() {
      const l3 = this.manifest.l3 || {};
      const l3p = l3.props || {};
      this.l3Root = new PIXI.Container();
      const geo = createQuadGeo(this.W, this.H);
      const propGeo = createPropQuadGeo(this.W, this.H);
      this._l3PropMaterials = [];
      this._l3ReflPropMaterials = [];

      // Shared uniform object for L3 props & occluders (exact ToD/weather parity!)
      this._l3PropShared = {
        uKeyTint: new Float32Array([1, 1, 1]),
        uShadowTint: new Float32Array([0.55, 0.62, 0.80]),
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uSnowFactor: 0,
        uAutumnFactor: 0,
        uRaidFactor: 0,
        uLightningFlash: 0,
        uEncodeHdr: 1.0,
        uSilDarken: 1.0,
      };
      this._l3ReflPropShared = {
        uKeyTint: new Float32Array([0.82, 0.86, 0.92]),
        uShadowTint: new Float32Array([0.42, 0.48, 0.62]),
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uSnowFactor: 0,
        uAutumnFactor: 0,
        uRaidFactor: 0,
        uLightningFlash: 0,
        uEncodeHdr: 0.0,
        uSilDarken: 0.78, // Dark hull/sail reflection body cleanly occludes lightning behind ship!
      };

      // --- STRICT L3 Z-ORDER ---
      // 1. Base Architecture/Terrain/Water Stage (with 6-frame shadows + 0-AA Object-ID)
      this.l3StageUniforms = this._makeStageUniforms(true);
      this.l3StageMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, WB2_STAGE_FRAG, this.l3StageUniforms));
      this.l3Root.addChild(this.l3StageMesh);

      // 2. L3 Sky FX Layer (branching lightning + far sky lanterns STRICTLY MASKED by l3_sky_mask!)
      //    Positioned strictly BEHIND stone bridge, cliffs, harbor warehouses, AND l3ShipGroup!
      this.l3SkyFxStage = new PIXI.Container();
      this.l3SkyLightningGfx = new PIXI.Graphics();
      this.l3SkyLightningGfx.blendMode = PIXI.BLEND_MODES.ADD;
      this.l3SkyLanternMainLayer = new PIXI.Container();
      this.l3SkyFxStage.addChild(this.l3SkyLightningGfx);
      this.l3SkyFxStage.addChild(this.l3SkyLanternMainLayer);

      this.l3SkyMaskUniforms = {
        uSkyFxTex: this.l3SkyFxRT,
        uSkyMask: this.texL3.skyMask || this.texBlack,
        uObjectIdTex: this.texL3.objectId,
        uHasSkyMask: this.texL3.skyMask ? 1.0 : 0.0,
        uFxBoost: 1.35,
      };
      this.l3SkyFxCompositeMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, WB2_SKY_MASK_COMPOSITE_FRAG, this.l3SkyMaskUniforms));
      this.l3Root.addChild(this.l3SkyFxCompositeMesh);

      // 3. M3 v2 Pass 2: GPU Real-Time Water Reflection Composite (strict water_mask.r clip + night cap!)
      this.waterReflUniforms = {
        uWaterMask: this.texL3.waterMask,
        uReflectTex: this.reflectRT,
        uTime: 0,
        uWind: this.state.wind,
        uEnabled: this.state.reflectionEnabled ? 1.0 : 0.0,
        uReflAlpha: 0.56,
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uLightning: 0,
        uWaterTint: new Float32Array([0.46, 0.78, 0.76]),
        uWaterDeep: new Float32Array([0.06, 0.24, 0.28]),
      };
      this.l3WaterReflMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, WATER_REFLECTION_FRAG, this.waterReflUniforms));
      this.l3Root.addChild(this.l3WaterReflMesh);

      // 4. Bridge Actors -> Bridge Parapet Occluder -> Bridge Brazier Flames
      this.l3BridgeActorsLayer = new PIXI.Container();
      this.l3BridgeActorsLayer.sortableChildren = true;
      this.l3Root.addChild(this.l3BridgeActorsLayer);

      this.l3BridgeParapetShader = buildPropMaterial(this.texL3.bridgeParapetOccluder || this.texTransparent, this._l3PropShared);
      this._l3PropMaterials.push(this.l3BridgeParapetShader);
      this.l3BridgeParapetMesh = new PIXI.Mesh(propGeo, this.l3BridgeParapetShader);
      this.l3BridgeParapetMesh.visible = !!this.texL3.bridgeParapetOccluder;
      this.l3Root.addChild(this.l3BridgeParapetMesh);

      this.l3BrazierMainLayer = new PIXI.Container();
      this.l3Root.addChild(this.l3BrazierMainLayer);

      // 5. Quay Actors -> Harbor Props Occluder
      this.l3QuayActorsLayer = new PIXI.Container();
      this.l3QuayActorsLayer.sortableChildren = true;
      this.l3Root.addChild(this.l3QuayActorsLayer);

      this.l3HarborPropsShader = buildPropMaterial(this.texL3.harborPropsOccluder || this.texTransparent, this._l3PropShared);
      this._l3PropMaterials.push(this.l3HarborPropsShader);
      this.l3HarborPropsMesh = new PIXI.Mesh(propGeo, this.l3HarborPropsShader);
      this.l3HarborPropsMesh.visible = !!this.texL3.harborPropsOccluder;
      this.l3Root.addChild(this.l3HarborPropsMesh);

      // 6. M2 v2 Rigid Hardwood Ship + Pure Cloth SimpleMesh Sail + Anti-Twist Pennant!
      this._initL3ShipRig(l3p);
      this.l3Root.addChild(this.l3ShipGroup);

      // 7. Dock Porters -> Foreground Dock Occluder
      this.l3DockActorsLayer = new PIXI.Container();
      this.l3DockActorsLayer.sortableChildren = true;
      this.l3Root.addChild(this.l3DockActorsLayer);

      this.l3DockFgShader = buildPropMaterial(this.texL3.dockFgOccluder || this.texTransparent, this._l3PropShared);
      this._l3PropMaterials.push(this.l3DockFgShader);
      this.l3DockFgMesh = new PIXI.Mesh(propGeo, this.l3DockFgShader);
      this.l3DockFgMesh.visible = !!this.texL3.dockFgOccluder;
      this.l3Root.addChild(this.l3DockFgMesh);

      // 8. Hanging Pier Lantern
      this._initL3Lantern(l3p.lantern);
      this.l3Root.addChild(this.l3LanternGroup);

      // 9. Open Actors + Plane 3 FG + Weather + Walk Paths Debug
      this.l3OpenActorsLayer = new PIXI.Container();
      this.l3OpenActorsLayer.sortableChildren = true;
      this.l3Root.addChild(this.l3OpenActorsLayer);

      this.l3FgUniforms = {
        uTex: this.texL3.plane3Fg || this.texTransparent,
        uTime: 0,
        uWind: 0.45,
        uKeyTint: new Float32Array([1, 1, 1]),
        uNightFactor: 0,
        uRainFactor: 0,
        uStormFactor: 0,
        uSnowFactor: 0,
        uLightningFlash: 0,
      };
      this.l3FgMesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, PLANE3_FG_FRAG, this.l3FgUniforms));
      this.l3FgMesh.visible = !!this.texL3.plane3Fg;
      this.l3Root.addChild(this.l3FgMesh);

      this.l3WeatherLayer = new PIXI.Container();
      this.l3Root.addChild(this.l3WeatherLayer);

      this.l3PathsGfx = new PIXI.Graphics();
      this.l3PathsLabels = new PIXI.Container();
      this.l3Root.addChild(this.l3PathsGfx);
      this.l3Root.addChild(this.l3PathsLabels);

      // --- M3 v2 PASS 1 REFLECTION STAGE (STRICT BACK-TO-FRONT OCCLUSION ORDER!) ---
      // 1st: Flipped sky lightning + far sky lanterns (background reflection)
      // 2nd: Flipped l3ShipReflGroup (dark hull/sail silhouette OCCLUDES lightning behind ship!)
      // 3rd: Flipped bridge brazier flames + hanging lantern glow (moderate alpha, zero blowout!)
      this.reflectStage = new PIXI.Container();
      this.reflectWorld = new PIXI.Container();
      this.reflectStage.addChild(this.reflectWorld);

      this.reflSkyLightningGfx = new PIXI.Graphics();
      this.reflSkyLightningGfx.blendMode = PIXI.BLEND_MODES.ADD;
      this.reflSkyLanternLayer = new PIXI.Container();
      this.reflectWorld.addChild(this.reflSkyLightningGfx);
      this.reflectWorld.addChild(this.reflSkyLanternLayer);

      if (this.l3ShipReflGroup) {
        this.reflectWorld.addChild(this.l3ShipReflGroup);
      }

      this.reflBrazierLayer = new PIXI.Container();
      this.reflectWorld.addChild(this.reflBrazierLayer);

      this.reflLanternGlow = new PIXI.Sprite(this.texWarmGlow);
      this.reflLanternGlow.anchor.set(0.5, 0.14);
      this.reflLanternGlow.blendMode = PIXI.BLEND_MODES.ADD;
      this.reflLanternGlow.visible = false;
      this.reflectWorld.addChild(this.reflLanternGlow);

      // Populate L3 braziers & sky lanterns from manifest
      this._initL3BraziersAndSkyLanterns(l3);
      // Instantiate manifest L3 actors
      this._initLayerActors(true);
    }

    _initL3ShipRig(l3p) {
      this.l3ShipGroup = new PIXI.Container();
      this.l3ShipReflGroup = new PIXI.Container();
      this._shipRig = null;

      const rigidCfg = l3p && l3p.shipRigid;
      if (!rigidCfg) return;

      const rRect = normalizeRect(rigidCfg.rect, 400, 480);
      const pUv = normalizeUV(rigidCfg.pivotUV, 0.5, 0.88);
      const pivotLocalX = pUv[0] * rRect.w;
      const pivotLocalY = pUv[1] * rRect.h;
      const pivotSceneX = rRect.x + pivotLocalX;
      const pivotSceneY = rRect.y + pivotLocalY;
      const waterlineY = resolveCoordY(rigidCfg.waterlineY, this.H, (rRect.y + rRect.h * 0.92) / this.H);

      // Track exact ship union bounding box (used to guarantee 0.000000 exterior diff in rigidityTestMode!)
      let minX = rRect.x, minY = rRect.y, maxX = rRect.x + rRect.w, maxY = rRect.y + rRect.h;

      this.l3ShipGroup.position.set(pivotSceneX, pivotSceneY);

      // 1. RIGID HARDWOOD SHIP SPRITE (standard PIXI.Sprite, ZERO deformation mesh!)
      const rigidTex = this.texL3Props.shipRigid || this.texTransparent;
      const shipRigidSprite = new PIXI.Sprite(rigidTex);
      shipRigidSprite.position.set(-pivotLocalX, -pivotLocalY);
      shipRigidSprite.width = rRect.w;
      shipRigidSprite.height = rRect.h;
      this._shipRigidFilter = createPropFilter(this._l3PropShared);
      shipRigidSprite.filters = [this._shipRigidFilter];
      this.l3ShipGroup.addChild(shipRigidSprite);

      // Mirrored reflection sprite for shipRigid (dark body silhouette occludes lightning behind ship!)
      const shipRigidReflSprite = new PIXI.Sprite(rigidTex);
      shipRigidReflSprite.position.set(-pivotLocalX, -pivotLocalY);
      shipRigidReflSprite.width = rRect.w;
      shipRigidReflSprite.height = rRect.h;
      this._shipRigidReflFilter = createPropFilter(this._l3ReflPropShared);
      shipRigidReflSprite.filters = [this._shipRigidReflFilter];
      this.l3ShipReflGroup.addChild(shipRigidReflSprite);

      // 2. PURE CLOTH SAIL (PIXI.SimpleMesh, top row j===0 pinned with weight=0.0!)
      let clothRec = null;
      const clothCfg = l3p.shipCloth;
      if (clothCfg && (this.texL3Props.shipCloth || this.texL3Props.shipCloth2k)) {
        const cRect = normalizeRect(clothCfg.rect, rRect.w * 0.5, rRect.h * 0.4);
        minX = Math.min(minX, cRect.x); minY = Math.min(minY, cRect.y);
        maxX = Math.max(maxX, cRect.x + cRect.w); maxY = Math.max(maxY, cRect.y + cRect.h);

        const cols = Math.max(2, Math.round(Number(clothCfg.gridCols) || 6));
        const rows = Math.max(2, Math.round(Number(clothCfg.gridRows) || 6));
        const nC = cols + 1, nR = rows + 1, nV = nC * nR, nT = cols * rows * 2;
        const restVerts = new Float32Array(nV * 2);
        const curVerts = new Float32Array(nV * 2);
        const reflVerts = new Float32Array(nV * 2);
        const uvs = new Float32Array(nV * 2);
        const weights = new Float32Array(nV);
        const indices = new Uint16Array(nT * 3);

        const ox = cRect.x - pivotSceneX;
        const oy = cRect.y - pivotSceneY;
        const pinTop = clothCfg.pinnedTopRow !== false;

        for (let j = 0; j < nR; j++) {
          const v = j / rows;
          for (let i = 0; i < nC; i++) {
            const u = i / cols;
            const idx = j * nC + i;
            const lx = ox + u * cRect.w;
            const ly = oy + v * cRect.h;
            restVerts[idx * 2] = curVerts[idx * 2] = reflVerts[idx * 2] = lx;
            restVerts[idx * 2 + 1] = curVerts[idx * 2 + 1] = reflVerts[idx * 2 + 1] = ly;
            uvs[idx * 2] = u;
            uvs[idx * 2 + 1] = v;
            // Pin top row j===0 strictly at weight = 0.0 (attached to rigid wooden yardarm!)
            const rowW = (pinTop && j === 0) ? 0.0 : Math.pow(v, 0.85);
            // Smoothly taper horizontal edges so mesh stays strictly inside cloth rect bounds
            const edgeGuard = (i === 0 || i === cols) ? 0.35 : (0.55 + 0.45 * Math.sin(u * Math.PI));
            weights[idx] = rowW * edgeGuard;
          }
        }
        let ptr = 0;
        for (let j = 0; j < rows; j++) {
          for (let i = 0; i < cols; i++) {
            const a = j * nC + i, b = a + 1, c = a + nC, d = c + 1;
            indices[ptr++] = a; indices[ptr++] = b; indices[ptr++] = d;
            indices[ptr++] = a; indices[ptr++] = d; indices[ptr++] = c;
          }
        }

        const cTex = this.texL3Props.shipCloth || this.texL3Props.shipCloth2k;
        const mesh = new PIXI.SimpleMesh(cTex, curVerts, uvs, indices, PIXI.DRAW_MODES.TRIANGLES);
        mesh.autoUpdate = true;
        mesh.shader = buildPropMaterial(cTex, this._l3PropShared);
        this._l3PropMaterials.push(mesh.shader);
        this.l3ShipGroup.addChild(mesh);

        const reflMesh = new PIXI.SimpleMesh(cTex, reflVerts, uvs, indices, PIXI.DRAW_MODES.TRIANGLES);
        reflMesh.autoUpdate = true;
        reflMesh.shader = buildPropMaterial(cTex, this._l3ReflPropShared);
        this._l3ReflPropMaterials.push(reflMesh.shader);
        this.l3ShipReflGroup.addChild(reflMesh);

        clothRec = {
          mesh, reflMesh, restVerts, weights, cols, rows, nC, nR,
          rect: cRect, ox, oy,
          waveAmpX: Number(clothCfg.waveAmpX) || 10.0,
          waveAmpY: Number(clothCfg.waveAmpY) || 5.5,
          windFreq: Number(clothCfg.windFreq) || 3.4,
        };
      }

      // 3. BRONZE SILK SWALLOWTAIL PENNANT (PIXI.SimpleMesh 8x2, Anti-Twist u-only centerline wave!)
      let pennantRec = null;
      const penCfg = l3p.shipPennant;
      if (penCfg && (this.texL3Props.shipPennant || this.texL3Props.shipPennant2k)) {
        const pRect = normalizeRect(penCfg.rect, 110, 32);
        minX = Math.min(minX, pRect.x); minY = Math.min(minY, pRect.y);
        maxX = Math.max(maxX, pRect.x + pRect.w); maxY = Math.max(maxY, pRect.y + pRect.h);

        const cols = Math.max(2, Math.round(Number(penCfg.gridCols) || 8));
        const rows = Math.max(2, Math.round(Number(penCfg.gridRows) || 2));
        const nC = cols + 1, nR = rows + 1, nV = nC * nR, nT = cols * rows * 2;
        const curVerts = new Float32Array(nV * 2);
        const reflVerts = new Float32Array(nV * 2);
        const uvs = new Float32Array(nV * 2);
        const indices = new Uint16Array(nT * 3);

        const ox = pRect.x - pivotSceneX;
        const oy = pRect.y - pivotSceneY;
        const hoistRight = String(penCfg.hoistSide || 'left').toLowerCase() === 'right';

        for (let j = 0; j < nR; j++) {
          const v = j / rows;
          for (let i = 0; i < nC; i++) {
            const u = i / cols;
            const idx = j * nC + i;
            uvs[idx * 2] = u;
            uvs[idx * 2 + 1] = v;
            curVerts[idx * 2] = reflVerts[idx * 2] = ox + u * pRect.w;
            curVerts[idx * 2 + 1] = reflVerts[idx * 2 + 1] = oy + v * pRect.h;
          }
        }
        let ptr = 0;
        for (let j = 0; j < rows; j++) {
          for (let i = 0; i < cols; i++) {
            const a = j * nC + i, b = a + 1, c = a + nC, d = c + 1;
            indices[ptr++] = a; indices[ptr++] = b; indices[ptr++] = d;
            indices[ptr++] = a; indices[ptr++] = d; indices[ptr++] = c;
          }
        }

        const pTex = this.texL3Props.shipPennant || this.texL3Props.shipPennant2k;
        const mesh = new PIXI.SimpleMesh(pTex, curVerts, uvs, indices, PIXI.DRAW_MODES.TRIANGLES);
        mesh.autoUpdate = true;
        mesh.shader = buildPropMaterial(pTex, this._l3PropShared);
        this._l3PropMaterials.push(mesh.shader);
        this.l3ShipGroup.addChild(mesh);

        const reflMesh = new PIXI.SimpleMesh(pTex, reflVerts, uvs, indices, PIXI.DRAW_MODES.TRIANGLES);
        reflMesh.autoUpdate = true;
        reflMesh.shader = buildPropMaterial(pTex, this._l3ReflPropShared);
        this._l3ReflPropMaterials.push(reflMesh.shader);
        this.l3ShipReflGroup.addChild(reflMesh);

        pennantRec = {
          mesh, reflMesh, cols, rows, nC, nR,
          rect: pRect, ox, oy, hoistRight,
          waveAmpY: Number(penCfg.waveAmpY) || 8.0,
          windFreq: Number(penCfg.windFreq) || 4.6,
        };
      }

      this._shipBounds = { x: minX, y: minY, w: maxX - minX, h: maxY - minY };
      this._shipRig = {
        rigidSprite: shipRigidSprite,
        rigidReflSprite: shipRigidReflSprite,
        rect: rRect,
        pivotLocalX,
        pivotLocalY,
        pivotSceneX,
        pivotSceneY,
        waterlineY,
        bobAmpPx: Number(rigidCfg.bobAmpPx) || 2.4,
        rollAmpRad: Number(rigidCfg.rollAmpRad) || 0.012,
        bobFreq: Number(rigidCfg.bobFreq) || 1.35,
        cloth: clothRec,
        pennant: pennantRec,
        lastBobPx: 0,
        lastRollRad: 0,
        lastMaxClothDispPx: 0,
      };
    }

    _initL3Lantern(lanternCfg) {
      this.l3LanternGroup = new PIXI.Container();
      this._lanternRig = null;
      if (!lanternCfg) return;

      const lRect = normalizeRect(lanternCfg.rect, 40, 58);
      const pUv = normalizeUV(lanternCfg.pivotLocalUV, 0.5, 0.05);
      const lightUv = normalizeUV(lanternCfg.lightAnchorUV, 0.5, 0.65);
      const pLocalX = pUv[0] * lRect.w;
      const pLocalY = pUv[1] * lRect.h;
      const pSceneX = lRect.x + pLocalX;
      const pSceneY = lRect.y + pLocalY;

      this.l3LanternGroup.position.set(pSceneX, pSceneY);

      const spr = new PIXI.Sprite(this.texL3Props.lantern || this.texTransparent);
      spr.position.set(-pLocalX, -pLocalY);
      spr.width = lRect.w;
      spr.height = lRect.h;
      this._lanternFilter = createPropFilter(this._l3PropShared);
      spr.filters = [this._lanternFilter];
      this.l3LanternGroup.addChild(spr);

      let emiSpr = null;
      if (this.texL3Props.lanternEmi) {
        emiSpr = new PIXI.Sprite(this.texL3Props.lanternEmi);
        emiSpr.position.set(-pLocalX, -pLocalY);
        emiSpr.width = lRect.w;
        emiSpr.height = lRect.h;
        emiSpr.blendMode = PIXI.BLEND_MODES.ADD;
        this.l3LanternGroup.addChild(emiSpr);
      }

      // Additive flame glow centered inside the hanging lantern glass cage (drawn OVER spr!)
      const halo = new PIXI.Sprite(this.texWarmGlow);
      halo.anchor.set(0.5, 0.5);
      halo.position.set(lightUv[0] * lRect.w - pLocalX, lightUv[1] * lRect.h - pLocalY);
      halo.blendMode = PIXI.BLEND_MODES.ADD;
      this.l3LanternGroup.addChild(halo);

      this._liveLanternPos = [(lRect.x + lightUv[0] * lRect.w) / this.W, (lRect.y + lightUv[1] * lRect.h) / this.H];
      this._lanternRig = {
        spr, emiSpr, halo, rect: lRect,
        pSceneX, pSceneY,
        lightOffX: lightUv[0] * lRect.w - pLocalX,
        lightOffY: lightUv[1] * lRect.h - pLocalY,
        swingAmpRad: (lanternCfg.swingAmpRad != null && Number.isFinite(Number(lanternCfg.swingAmpRad))) ? Number(lanternCfg.swingAmpRad) : 0.0,
        swingFreq: Number(lanternCfg.swingFreq) || 1.55,
      };
    }

    _initL3BraziersAndSkyLanterns(l3) {
      const bzList = Array.isArray(l3.braziers) ? l3.braziers : [];
      const defaultWaterY = resolveCoordY(l3.reflectWaterlineUV ?? l3.waterlineY, this.H, 0.56);
      for (let i = 0; i < bzList.length; i++) {
        const b = bzList[i];
        const bx = (Number(b.u) || 0.5) * this.W;
        const by = (Number(b.v) || 0.25) * this.H;
        const sc = Number(b.scale) || 1.0;
        const waterY = resolveCoordY(b.reflectWaterlineY ?? b.waterlineY, this.H, defaultWaterY / this.H);

        const mainSp = new PIXI.Sprite(this.texFlame);
        mainSp.anchor.set(0.5, 0.65);
        mainSp.position.set(bx, by);
        mainSp.blendMode = PIXI.BLEND_MODES.ADD;
        this.l3BrazierMainLayer.addChild(mainSp);

        // Moderate controlled brazier water reflection column (NO blown-out neon blotches!)
        const reflSp = new PIXI.Sprite(this.texWarmGlow);
        reflSp.anchor.set(0.5, 0.14);
        reflSp.position.set(bx, waterY);
        reflSp.blendMode = PIXI.BLEND_MODES.ADD;
        this.reflBrazierLayer.addChild(reflSp);

        this._l3Braziers.push({ bx, by, sc, waterY, mainSp, reflSp, phase: i * 1.9 + 0.4 });
      }

      // Floating far sky lanterns driven by manifest.l3.skyLanternZones
      const zones = Array.isArray(l3.skyLanternZones) && l3.skyLanternZones.length
        ? l3.skyLanternZones
        : [{ uMin: 0.22, uMax: 0.86, vMin: 0.06, vMax: 0.30 }];
      const rng = mulberry32(90210);
      const countPerZone = Math.max(3, Math.round(10 / zones.length));
      for (const zn of zones) {
        const u0 = Number(zn.uMin ?? 0.2), u1 = Number(zn.uMax ?? 0.8);
        const v0 = Number(zn.vMin ?? 0.06), v1 = Number(zn.vMax ?? 0.28);
        for (let k = 0; k < countPerZone; k++) {
          const bx = lerp(u0, u1, (k + 0.2 + rng() * 0.6) / countPerZone) * this.W;
          const by = lerp(v0, v1, rng()) * this.H;
          const sc = 0.50 + rng() * 0.28;
          const mainSp = new PIXI.Sprite(this.texSkyLantern);
          mainSp.anchor.set(0.5);
          mainSp.scale.set(sc);
          this.l3SkyLanternMainLayer.addChild(mainSp);

          const reflSp = new PIXI.Sprite(this.texWarmGlow);
          reflSp.anchor.set(0.5);
          reflSp.blendMode = PIXI.BLEND_MODES.ADD;
          this.reflSkyLanternLayer.addChild(reflSp);

          this._l3SkyLanterns.push({
            bx, by, sc,
            sx: 9 + rng() * 8,
            sy: 5 + rng() * 6,
            speed: 0.28 + rng() * 0.20,
            ph: rng() * Math.PI * 2,
            mirrorY: defaultWaterY,
            mainSp, reflSp,
          });
        }
      }
    }

    _resolveActorVariantRow(sheet, variantVal) {
      if (variantVal == null) return 0;
      if (typeof variantVal === 'number' && isFinite(variantVal)) {
        return clamp(Math.round(variantVal), 0, Math.max(0, sheet.rows - 1));
      }
      const key = String(variantVal);
      if (sheet.variants) {
        if (Array.isArray(sheet.variants)) {
          const idx = sheet.variants.indexOf(key);
          if (idx >= 0) return clamp(idx, 0, Math.max(0, sheet.rows - 1));
        } else if (typeof sheet.variants === 'object' && sheet.variants[key] != null) {
          const v = sheet.variants[key];
          return clamp(Number(typeof v === 'object' ? (v.row ?? 0) : v) || 0, 0, Math.max(0, sheet.rows - 1));
        }
      }
      const parsed = Number(key);
      return isFinite(parsed) ? clamp(Math.round(parsed), 0, Math.max(0, sheet.rows - 1)) : 0;
    }

    _initLayerActors(isL3) {
      const cfg = isL3 ? (this.manifest.l3 || {}) : (this.manifest.l2 || {});
      const spawns = Array.isArray(cfg.actorSpawns) ? cfg.actorSpawns : [];
      const routesMap = isL3 ? this._l3Routes : this._l2Routes;
      const outList = isL3 ? this._l3Actors : this._l2Actors;
      const quadGeo = createQuadGeo(1, 1);

      for (let i = 0; i < spawns.length; i++) {
        const sp = spawns[i];
        const sheet = this._actorSheets.get(sp.sheet);
        const route = routesMap.get(sp.routeId);
        if (!sheet || !route) continue;

        const variantRow = this._resolveActorVariantRow(sheet, sp.variant);
        const occIds = Array.isArray(sp.occluderObjectIds) ? sp.occluderObjectIds.map(Number) : [];
        const occVec = new Float32Array([occIds[0] || 0, occIds[1] || 0, occIds[2] || 0, occIds[3] || 0]);

        // Determine clipMode cleanly from manifest (supports both numeric and string clipMode tokens!)
        let clipMode = 0;
        const rawClip = sp.clipMode;
        if (typeof rawClip === 'number' && Number.isFinite(rawClip)) {
          clipMode = rawClip;
        } else if (typeof rawClip === 'string' && rawClip.trim() !== '') {
          const cl = rawClip.trim().toLowerCase();
          if (cl === 'dockporter' || cl === 'dock_porter' || cl === 'porter') clipMode = 4;
          else if (cl === 'bridge') clipMode = isL3 ? 1 : 3;
          else if (cl === 'farquay' || cl === 'far_quay' || cl === 'quay') clipMode = 2;
          else if (cl === 'industrial' || cl === 'foundry') clipMode = 5;
          else if (cl === 'open' || cl === 'none') clipMode = 0;
          else if (Number.isFinite(Number(cl))) clipMode = Number(cl);
        } else {
          const roleL = String(sp.role || '').toLowerCase();
          const occL = String(sp.occluderLayer || '').toLowerCase();
          if (isL3 && (roleL.includes('dock') || roleL.includes('porter') || occL.includes('dock'))) clipMode = 4;
          else if (isL3 && occL.includes('bridge')) clipMode = 1;
          else if (isL3 && (occL.includes('harbor') || occL.includes('quay'))) clipMode = 2;
        }

        const uniforms = {
          uWalkerAtlas: sheet.tex || this.texTransparent,
          uDepth: isL3 ? this.texL3.depth : this.compDepA,
          uObjectIdTex: isL3 ? this.texL3.objectId : this.texL2.objectId,
          uGroundBaseTex: isL3 ? (this.texL3.cleanBase || this.texBlack) : (this.compAlbA || this.texBlack),
          uAtlasCols: sheet.cols,
          uAtlasRows: sheet.rows,
          uFrameIdx: sheet.idleFrames[0] || 0,
          uRowIdx: variantRow,
          uFlipX: 1.0,
          uScenePos: new Float32Array([0.5, 0.5]),
          uSceneSize: new Float32Array([0.04, 0.08]),
          uAnchorUv: new Float32Array(sheet.anchorUv),
          uUnitDepth: 0.5,
          uClipMode: clipMode,
          uOccluderIds: occVec,
          uUseDepthClip: (!isL3 && occIds.length === 0) ? 1.0 : 0.0,
          uOpacity: 1.0,
          uTime: 0.0,
          uPhase: i * 1.37,
          uLanternPos: new Float32Array(this._liveLanternPos),
          uLanternInt: 0.0,
          uLocalLightCount: 0,
          uLocalLights: new Float32Array(6 * 4),
          uKeyTint: new Float32Array([1, 1, 1]),
          uShadowTint: new Float32Array([0.55, 0.62, 0.80]),
          uRimColor: new Float32Array([1, 0.85, 0.6]),
          uRimStrength: 0.14,
          uFogColor: new Float32Array([0.5, 0.56, 0.7]),
          uFogStrength: 0.16,
          uNightFactor: 0.0,
          uRainFactor: 0.0,
          uStormFactor: 0.0,
          uSnowFactor: 0.0,
          uAutumnFactor: 0.0,
          uRaidFactor: 0.0,
          uLightningFlash: 0.0,
        };

        const mesh = new PIXI.Mesh(quadGeo, PIXI.Shader.from(BASE_VERT, WB2_ACTOR_FRAG, uniforms));

        // Mount actor in exact depth-occluded layer (strictly honoring occluderLayer === 'none'!)
        let parentLayer = this.l2ActorLayer;
        if (isL3) {
          const occL = String(sp.occluderLayer || '').toLowerCase();
          if (occL === 'none') parentLayer = this.l3OpenActorsLayer;
          else if (occL.includes('bridge') || clipMode === 1) parentLayer = this.l3BridgeActorsLayer;
          else if (occL.includes('harbor') || occL.includes('props') || occL.includes('quay') || clipMode === 2) parentLayer = this.l3QuayActorsLayer;
          else if (occL.includes('dock') || clipMode === 4) parentLayer = this.l3DockActorsLayer;
          else parentLayer = this.l3OpenActorsLayer;
        }
        parentLayer.addChild(mesh);

        const timeline = buildActorTimeline(sp.speed, sp.pauseAt, sp.pauseSec, sp.tMin, sp.tMax);
        outList.push({
          id: sp.id || ('actor_' + i),
          role: sp.role || 'walker',
          sheet,
          route,
          timeline,
          spawn: sp,
          zoneId: sp.zoneId || null,
          minStage: sp.minStage != null ? Number(sp.minStage) : 0,
          startT: sp.startT != null ? Number(sp.startT) : (sp.phase != null ? Number(sp.phase) : (i * 0.19) % 1),
          dir: Number(sp.dir) < 0 ? -1 : 1,
          baseHeightPx: Number(sp.baseHeightPx) || (isL3 ? 46 : 26),
          action: sp.action || 'walk',
          clipMode,
          mesh,
          uniforms,
          parentLayer,
          lastSample: null,
          lastPaused: false,
          lastFrame: sheet.idleFrames[0] || 0,
        });
      }
    }

    _initWeatherParticles() {
      const rng = mulberry32(77331);
      const leafTints = [0xd4381c, 0xe86c1e, 0xf2a824, 0xc22a1a, 0xdf8220];
      const count = 135;
      for (let i = 0; i < count; i++) {
        const tier = i < 38 ? 0 : (i < 102 ? 1 : 2);
        const spL2 = new PIXI.Sprite(this.texRain);
        const spL3 = new PIXI.Sprite(this.texRain);
        spL2.anchor.set(0.5); spL3.anchor.set(0.5);
        spL2.visible = false; spL3.visible = false;
        this.l2WeatherLayer.addChild(spL2);
        this.l3WeatherLayer.addChild(spL3);
        this._weatherParts.push({
          spL2, spL3,
          depthTier: tier,
          x: rng() * this.W,
          y: rng() * this.H,
          spdVar: 0.78 + rng() * 0.48,
          sizeVar: 0.78 + rng() * 0.46,
          seed: rng() * Math.PI * 2,
          leafTint: leafTints[i % leafTints.length],
        });
      }
    }

    _initPostPipeline() {
      const bGeo = createQuadGeo(this._bloomW, this._bloomH);
      this.bloomExtractUniforms = {
        uSceneTex: this.sceneRT,
        uThreshold: 1.08,
        uKnee: 0.65,
      };
      this.bloomExtractMesh = new PIXI.Mesh(bGeo, PIXI.Shader.from(BASE_VERT, BLOOM_EXTRACT_FRAG, this.bloomExtractUniforms));

      this.bloomBlurUniforms = {
        uTex: this.bloomRT1,
        uDir: new Float32Array([1.5 / this._bloomW, 0]),
      };
      this.bloomBlurMesh = new PIXI.Mesh(bGeo, PIXI.Shader.from(BASE_VERT, BLOOM_BLUR_FRAG, this.bloomBlurUniforms));

      // Final display container on app.stage
      this.displayContainer = new PIXI.Container();
      const postGeo = createQuadGeo(this.W, this.H);
      const is2k = this._isHd2kActive();
      this.postUniforms = {
        uSceneTex: this.sceneRT,
        uTransTex: this.transRT,
        uBloomTex: this.bloomRT1,
        uGrainTex: this.texGrain,
        uTexelSize: new Float32Array([1 / (is2k ? this.hdW : this.W), 1 / (is2k ? this.hdH : this.H)]),
        uLogicalRes: new Float32Array([this.W, this.H]),
        uResolution: new Float32Array([is2k ? this.hdW : this.W, is2k ? this.hdH : this.H]),
        uIsHd2k: is2k ? 1.0 : 0.0,
        uZoom: 1.0,
        uDofEnabled: this.state.dofEnabled ? 1.0 : 0.0,
        uGrainEnabled: this.state.grainEnabled ? 1.0 : 0.0,
        uBloomStrength: 0.34,
        uTransMix: 0.0,
        uTransBlur: 0.0,
        uTransFocus: new Float32Array([0.5, 0.65]),
      };
      this.postMesh = new PIXI.Mesh(postGeo, PIXI.Shader.from(BASE_VERT, WB2_POST_FRAG, this.postUniforms));
      this.displayContainer.addChild(this.postMesh);
      this.app.stage.addChild(this.displayContainer);
    }

    _syncResolutionTextures(force) {
      const want2k = this._isHd2kActive();
      if (!force && this._activeResMode === want2k) return;
      this._activeResMode = want2k;

      if (!force) {
        this._rebuildSceneResTargets();
      }

      if (this.l2FarUniforms) {
        const farT = (want2k && this.texL2.plane1Far2k) ? this.texL2.plane1Far2k : (this.texL2.plane1Far || this.texTransparent);
        this.l2FarUniforms.uTex = farT;
      }
      if (this.l2FgUniforms) {
        const fgT = (want2k && this.texL2.plane3Fg2k) ? this.texL2.plane3Fg2k : (this.texL2.plane3Fg || this.texTransparent);
        this.l2FgUniforms.uTex = fgT;
      }
      if (this.l3StageUniforms) {
        this.l3StageUniforms.uAlbedo = (want2k && this.texL3.cleanBase2k) ? this.texL3.cleanBase2k : this.texL3.cleanBase;
      }
      if (this.l3DockFgShader) {
        this.l3DockFgShader.texture = (want2k && this.texL3.dockFgOccluder2k) ? this.texL3.dockFgOccluder2k : (this.texL3.dockFgOccluder || this.texTransparent);
      }
      if (this.l3BridgeParapetShader) {
        this.l3BridgeParapetShader.texture = (want2k && this.texL3.bridgeParapetOccluder2k) ? this.texL3.bridgeParapetOccluder2k : (this.texL3.bridgeParapetOccluder || this.texTransparent);
      }
      if (this.l3HarborPropsShader) {
        this.l3HarborPropsShader.texture = (want2k && this.texL3.harborPropsOccluder2k) ? this.texL3.harborPropsOccluder2k : (this.texL3.harborPropsOccluder || this.texTransparent);
      }
      if (this.l3FgUniforms) {
        this.l3FgUniforms.uTex = (want2k && this.texL3.plane3Fg2k) ? this.texL3.plane3Fg2k : (this.texL3.plane3Fg || this.texTransparent);
      }
      if (this._shipRig) {
        const rT = (want2k && this.texL3Props.shipRigid2k) ? this.texL3Props.shipRigid2k : (this.texL3Props.shipRigid || this.texTransparent);
        const rRect = this._shipRig.rect;
        this._shipRig.rigidSprite.texture = rT;
        this._shipRig.rigidSprite.width = rRect.w;
        this._shipRig.rigidSprite.height = rRect.h;
        this._shipRig.rigidReflSprite.texture = this.texL3Props.shipRigid || rT;
        this._shipRig.rigidReflSprite.width = rRect.w;
        this._shipRig.rigidReflSprite.height = rRect.h;
        if (this._shipRig.cloth) {
          const cT = (want2k && this.texL3Props.shipCloth2k) ? this.texL3Props.shipCloth2k : (this.texL3Props.shipCloth || this.texTransparent);
          this._shipRig.cloth.mesh.shader.texture = cT;
          this._shipRig.cloth.reflMesh.shader.texture = this.texL3Props.shipCloth || cT;
        }
        if (this._shipRig.pennant) {
          const pT = (want2k && this.texL3Props.shipPennant2k) ? this.texL3Props.shipPennant2k : (this.texL3Props.shipPennant || this.texTransparent);
          this._shipRig.pennant.mesh.shader.texture = pT;
          this._shipRig.pennant.reflMesh.shader.texture = this.texL3Props.shipPennant || pT;
        }
      }
      if (this._lanternRig) {
        const lRect = this._lanternRig.rect;
        this._lanternRig.spr.texture = (want2k && this.texL3Props.lantern2k) ? this.texL3Props.lantern2k : (this.texL3Props.lantern || this.texTransparent);
        this._lanternRig.spr.width = lRect.w;
        this._lanternRig.spr.height = lRect.h;
      }

      // Swap actor sprite sheets between 2K & SD
      for (const list of [this._l2Actors, this._l3Actors]) {
        for (const a of list) {
          a.uniforms.uWalkerAtlas = (want2k && a.sheet.tex2k) ? a.sheet.tex2k : (a.sheet.tex || this.texTransparent);
        }
      }

      if (this.postUniforms) {
        const rw = want2k ? this.hdW : this.W;
        const rh = want2k ? this.hdH : this.H;
        this.postUniforms.uTexelSize[0] = 1 / rw;
        this.postUniforms.uTexelSize[1] = 1 / rh;
        this.postUniforms.uResolution[0] = rw;
        this.postUniforms.uResolution[1] = rh;
        this.postUniforms.uIsHd2k = want2k ? 1.0 : 0.0;
      }

      this.dirtyComposite = true;
    }

    // =========================================================================
    // 5. POINTER INTERACTION, 0-AA OBJECT-ID PICKING & CAMERA NAVIGATION
    // =========================================================================
    _clientToLogicalPx(clientX, clientY) {
      if (!this.app || !this.app.view || !this.displayContainer) return null;
      const rect = this.app.view.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return null;
      const sx = clientX - rect.left;
      const sy = clientY - rect.top;
      const scX = this.displayContainer.scale.x || 1;
      const scY = this.displayContainer.scale.y || 1;
      const lx = (sx - this.displayContainer.position.x) / scX;
      const ly = (sy - this.displayContainer.position.y) / scY;
      if (lx < 0 || lx >= this.W || ly < 0 || ly >= this.H) return null;
      return { px: Math.floor(lx), py: Math.floor(ly), u: lx / this.W, v: ly / this.H };
    }

    _lookupObjectIdAt(px, py) {
      const buf = this.state.layer === 'L3' ? this._l3OidPixels : this._l2OidPixels;
      if (!buf) return 0;
      const cx = clamp(Math.floor(px), 0, this.W - 1);
      const cy = clamp(Math.floor(py), 0, this.H - 1);
      return buf[(cy * this.W + cx) * 4] || 0;
    }

    _lookupObjectInfo(id) {
      const numId = Math.round(Number(id) || 0);
      if (numId <= 0) return null;
      const legend = this.state.layer === 'L3' ? this._l3Legend : this._l2Legend;
      const entry = legend.get(numId);
      if (entry) return { ...entry };
      return { id: numId, key: 'object_' + numId, label: 'Object #' + numId, zh: '地标 #' + numId };
    }

    _initInteraction() {
      const view = this.app.view;
      let dragging = false;
      let downX = 0, downY = 0, startPanX = 0, startPanY = 0, moved = false;

      const fitCamera = () => {
        if (this._destroyed || !this.app) return;
        const vw = this.container.clientWidth || this.app.screen.width || this.W;
        const vh = this.container.clientHeight || this.app.screen.height || this.H;
        // Contain-fit 16:9 canvas cleanly inside stage container
        this.state.baseScale = Math.min(vw / this.W, vh / this.H);
        this.applyCameraTransform();
      };

      const onPointerDown = (ev) => {
        if (!this._ready || this._destroyed || ev.button !== 0) return;
        dragging = true;
        moved = false;
        downX = ev.clientX;
        downY = ev.clientY;
        startPanX = this.state.panX;
        startPanY = this.state.panY;
      };

      const onPointerMove = (ev) => {
        if (!this._ready || this._destroyed) return;
        const rect = view.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          const nx = clamp(((ev.clientX - rect.left) / rect.width) * 2 - 1, -1, 1);
          const ny = clamp(((ev.clientY - rect.top) / rect.height) * 2 - 1, -1, 1);
          this.state.parallaxTarget = [nx, ny];
        }

        if (dragging) {
          const dx = ev.clientX - downX;
          const dy = ev.clientY - downY;
          if (Math.hypot(dx, dy) > 4) moved = true;
          if (moved && this.state.zoom > 1.01) {
            this.state.panX = startPanX + dx;
            this.state.panY = startPanY + dy;
            this.applyCameraTransform();
          }
          return;
        }

        const pt = this._clientToLogicalPx(ev.clientX, ev.clientY);
        const id = pt ? this._lookupObjectIdAt(pt.px, pt.py) : 0;
        if (id !== this.state.hoverId) {
          this.state.hoverId = id;
          const info = this._lookupObjectInfo(id);
          if (this.onHotzoneHover) this.onHotzoneHover(id, info);
          this._emitState();
          if (this.state.captureFreeze) this.renderNow();
        }
      };

      const onPointerUp = (ev) => {
        if (!dragging) return;
        dragging = false;
        if (!moved && this._ready && !this._destroyed) {
          const pt = this._clientToLogicalPx(ev.clientX, ev.clientY);
          if (pt) {
            const id = this._lookupObjectIdAt(pt.px, pt.py);
            this.state.selectedId = (id === 0 || id === this.state.selectedId) ? 0 : id;
            const info = this._lookupObjectInfo(this.state.selectedId);
            if (this.onHotzoneClick) this.onHotzoneClick(this.state.selectedId, info);
            this._emitState();
            if (this.state.captureFreeze) this.renderNow();
          }
        }
      };

      const onPointerLeave = () => {
        dragging = false;
        this.state.parallaxTarget = [0, 0];
        if (this.state.hoverId !== 0) {
          this.state.hoverId = 0;
          if (this.onHotzoneHover) this.onHotzoneHover(0, null);
          this._emitState();
          if (this.state.captureFreeze) this.renderNow();
        }
      };

      const onWheel = (ev) => {
        if (!this._ready || this._destroyed) return;
        ev.preventDefault();
        const factor = ev.deltaY < 0 ? 1.12 : 0.89;
        const pt = this._clientToLogicalPx(ev.clientX, ev.clientY);
        const nextZoom = this.state.zoom * factor;

        // Data-driven L2 -> L3 wheel dive over l3EntryZone!
        const entry = this.manifest && this.manifest.l2 && this.manifest.l2.l3EntryZone;
        if (this.state.layer === 'L2' && !this._trans.active && entry && pt && ev.deltaY < 0) {
          const thresh = Number(entry.wheelZoomInThreshold) || 1.65;
          const r = entry.uvRect;
          const inRect = Array.isArray(r) && r.length >= 4
            ? (pt.u >= r[0] && pt.u <= r[0] + r[2] && pt.v >= r[1] && pt.v <= r[1] + r[3])
            : true;
          if (inRect && nextZoom > thresh) {
            this.setLayer('L3', false);
            return;
          }
        }
        // L3 -> L2 wheel zoom-out below 0.90x!
        if (this.state.layer === 'L3' && !this._trans.active && ev.deltaY > 0 && nextZoom < 0.90) {
          this.setLayer('L2', false);
          return;
        }

        this.state.zoom = clamp(nextZoom, 1.0, 2.6);
        if (this.state.zoom <= 1.01) {
          this.state.panX = 0;
          this.state.panY = 0;
        }
        this.applyCameraTransform();
      };

      const onKeyDown = (ev) => {
        if (ev.key === 'Escape' && this.state.layer === 'L3') {
          this.setLayer('L2', false);
        }
      };

      view.addEventListener('pointerdown', onPointerDown);
      view.addEventListener('pointermove', onPointerMove);
      view.addEventListener('pointerleave', onPointerLeave);
      global.addEventListener('pointerup', onPointerUp);
      view.addEventListener('wheel', onWheel, { passive: false });
      global.addEventListener('resize', fitCamera);
      global.addEventListener('keydown', onKeyDown);

      this._cleanupListeners = () => {
        view.removeEventListener('pointerdown', onPointerDown);
        view.removeEventListener('pointermove', onPointerMove);
        view.removeEventListener('pointerleave', onPointerLeave);
        global.removeEventListener('pointerup', onPointerUp);
        view.removeEventListener('wheel', onWheel);
        global.removeEventListener('resize', fitCamera);
        global.removeEventListener('keydown', onKeyDown);
      };
      fitCamera();
    }

    resize() {
      if (this._destroyed || !this.app || !this.container) return;
      if (typeof this.app.resize === 'function') this.app.resize();
      const vw = this.container.clientWidth || this.app.screen.width || this.W;
      const vh = this.container.clientHeight || this.app.screen.height || this.H;
      this.state.baseScale = Math.min(vw / this.W, vh / this.H);
      this.applyCameraTransform();
      if (this.state.captureFreeze) this.renderNow();
    }

    applyCameraTransform() {
      if (this._destroyed || !this.app || !this.displayContainer) return;
      const vw = this.container.clientWidth || this.app.screen.width || this.W;
      const vh = this.container.clientHeight || this.app.screen.height || this.H;
      if (this.app.screen && (Math.abs(this.app.screen.width - vw) > 1 || Math.abs(this.app.screen.height - vh) > 1)) {
        if (typeof this.app.resize === 'function') this.app.resize();
      }
      this.state.baseScale = Math.min(vw / this.W, vh / this.H);
      const sc = this.state.baseScale * this.state.zoom;
      const drawW = this.W * sc;
      const drawH = this.H * sc;
      const maxPanX = Math.max(0, (drawW - vw) * 0.5);
      const maxPanY = Math.max(0, (drawH - vh) * 0.5);
      this.state.panX = clamp(this.state.panX, -maxPanX, maxPanX);
      this.state.panY = clamp(this.state.panY, -maxPanY, maxPanY);
      this.displayContainer.scale.set(sc);
      this.displayContainer.position.set(
        (vw - drawW) * 0.5 + this.state.panX,
        (vh - drawH) * 0.5 + this.state.panY
      );
      this._emitState();
    }

    // =========================================================================
    // 6. DATA-DRIVEN ZONE STAGES, ROOF FIRE SUPPRESSION & SPARK PRUNING
    // =========================================================================
    _getRoofFireSuppression(zoneId) {
      let sup = 0.0;
      for (const w of this.zoneOrder) {
        if (w.meta && w.meta.suppressesRoofFireOfZone === zoneId) {
          sup = Math.max(sup, Math.max(w.s1Progress, w.s2Progress));
        }
      }
      return sup;
    }

    _isSparkActive(p) {
      if (!p || !p.zoneId) return true;
      const z = this.zones.get(p.zoneId);
      if (!z) return false;
      const toS1 = z.anim ? z.anim.toS1 : 0;
      const toS2 = z.anim ? z.anim.toS2 : 0;
      if (z.progress <= 0.02 && Math.max(toS1, toS2) <= 0.02) return false;
      if (p.stageGate === 2 && z.stage !== 2 && toS2 <= 0.02) return false;
      if (p.stageGate === 1 && z.stage !== 1 && toS1 <= 0.02) return false;
      if (p.stageGate === 2 && z.s2Progress <= 0.02 && toS2 <= 0.02) return false;
      if (p.stageGate === 1 && z.s1Progress <= 0.02 && toS1 <= 0.02) return false;
      if (p.isSuppressedBrazier && this._getRoofFireSuppression(p.zoneId) > 0.15) return false;
      return true;
    }

    _pruneInactiveSparks() {
      for (let i = this._sparks.length - 1; i >= 0; i--) {
        const p = this._sparks[i];
        if (!this._isSparkActive(p)) {
          if (p.sp) {
            this.l2SparkLayer.removeChild(p.sp);
            p.sp.destroy();
          }
          this._sparks.splice(i, 1);
        }
      }
    }

    _spawnSpark(u, v, zoneId, stageGate, isSuppressedBrazier, scaleMul) {
      if (this._sparks.length > 140) return;
      const sp = new PIXI.Sprite(this.texSpark);
      sp.anchor.set(0.5);
      sp.blendMode = PIXI.BLEND_MODES.ADD;
      sp.position.set(u * this.W + (Math.random() - 0.5) * 6, v * this.H);
      sp.tint = Math.random() < 0.5 ? 0xffd272 : 0xff8a2c;
      sp.alpha = 0;
      this.l2SparkLayer.addChild(sp);
      this._sparks.push({
        sp,
        zoneId,
        stageGate,
        isSuppressedBrazier: !!isSuppressedBrazier,
        vx: (Math.random() - 0.35) * 18,
        vy: -22 - Math.random() * 28,
        life: 0,
        maxLife: 0.9 + Math.random() * 0.9,
        baseScale: (0.14 + Math.random() * 0.14) * (scaleMul || 1),
        wobble: Math.random() * Math.PI * 2,
      });
    }

    _updateL2ZoneEffects(dtSec, tod, effStorm, effRaid) {
      // Spawn embers on active zone braziers & furnaces (strictly obeying suppressesRoofFireOfZone!)
      this._emberTimer += dtSec;
      if (this._emberTimer >= 0.22) {
        this._emberTimer = 0;
        for (const z of this.zoneOrder) {
          const roofSup = this._getRoofFireSuppression(z.id);
          for (const [stNum, stRec, prog] of [[1, z.stage1, z.s1Progress], [2, z.stage2, z.s2Progress]]) {
            if (!stRec || prog <= 0.55 || !stRec.meta || !stRec.meta.fx) continue;
            const fx = stRec.meta.fx;
            if (Array.isArray(fx.furnaces) && fx.furnaces.length && Math.random() < 0.45) {
              const f = fx.furnaces[Math.floor(Math.random() * fx.furnaces.length)];
              const [u, v] = normalizeUV(f, 0.5, 0.5);
              this._spawnSpark(u, v, z.id, stNum, false, 1.0);
            }
            if (Array.isArray(fx.braziers) && fx.braziers.length) {
              const isSupBrazier = stNum === 2 && roofSup > 0.15;
              if (!isSupBrazier && Math.random() < 0.42) {
                const b = fx.braziers[Math.floor(Math.random() * fx.braziers.length)];
                const [u, v] = normalizeUV(b, 0.5, 0.5);
                this._spawnSpark(u, v - 0.005, z.id, stNum, stNum === 2, 0.9);
              }
            }
          }
        }
      }

      // Immediately prune inactive sparks EVERY frame
      this._pruneInactiveSparks();
      for (let i = this._sparks.length - 1; i >= 0; i--) {
        const p = this._sparks[i];
        p.life += dtSec;
        if (p.life >= p.maxLife) {
          this.l2SparkLayer.removeChild(p.sp);
          p.sp.destroy();
          this._sparks.splice(i, 1);
          continue;
        }
        const t = p.life / p.maxLife;
        p.sp.x += (p.vx + Math.sin(this.elapsed * 4.5 + p.wobble) * 12) * dtSec;
        p.sp.y += p.vy * (1 - t * 0.25) * dtSec;
        const s = p.baseScale * (1 - t * 0.45);
        p.sp.scale.set(s, s * 1.25);
        p.sp.alpha = 0.85 * smoothstep(0.0, 0.14, t) * (1 - smoothstep(0.45, 1.0, t));
        p.sp.visible = true;
      }

      // Update swaying flames with data-driven suppressesRoofFireOfZone gating!
      const flameEnv = lerp(0.42, 0.95, smoothstep(0.12, 0.88, Math.max(tod.nightFactor, effStorm * 0.85, effRaid * 0.90)));
      for (const fl of this._flames) {
        const z = this.zones.get(fl.zoneId);
        let prog = z ? (fl.stageGate === 1 ? z.s1Progress : z.s2Progress) : 0;
        if (fl.isRoofBrazier) {
          const sup = this._getRoofFireSuppression(fl.zoneId);
          if (sup > 0.15) prog = 0;
          else prog *= (1 - sup);
        }
        fl.sp.visible = prog > 0.12;
        if (!fl.sp.visible) continue;
        const f1 = Math.sin(this.elapsed * 8.2 + fl.phase);
        const f2 = Math.sin(this.elapsed * 14.0 + fl.phase * 1.8);
        const sway = (f1 * 0.16 + f2 * 0.08) + 0.08 + effStorm * 0.28 + effRaid * 0.14;
        const raidBoost = (effRaid > 0.05 && fl.kind === 'brazier') ? (1 + effRaid * 0.55) : 1.0;
        fl.sp.position.set(fl.baseX + sway * 2.4, fl.baseY - 1.5);
        fl.sp.scale.set(fl.scale * (1 - f1 * 0.08), fl.scale * raidBoost * (1 + f1 * 0.20));
        fl.sp.rotation = sway * 0.7;
        fl.sp.alpha = clamp(flameEnv * 0.44 * raidBoost * smoothstep(0.12, 0.72, prog), 0, 0.86);
      }

      // Update L2 smoke (chimneys & raid beacons)
      this._smokeTimer += dtSec;
      if (this._smokeTimer >= (effRaid > 0.3 ? 0.14 : 0.34) && this._smokePuffs.length < 70) {
        this._smokeTimer = 0;
        for (const z of this.zoneOrder) {
          const roofSup = this._getRoofFireSuppression(z.id);
          const stRec = z.s2Progress > 0.4 ? z.stage2 : (z.s1Progress > 0.4 ? z.stage1 : null);
          const fx = stRec && stRec.meta && stRec.meta.fx;
          if (!fx) continue;
          const list = (effRaid > 0.3 && Array.isArray(fx.braziers) && !(z.s2Progress > 0.4 && roofSup > 0.15))
            ? fx.braziers
            : (Array.isArray(fx.chimneys) ? fx.chimneys : []);
          if (!list.length || Math.random() > 0.48) continue;
          const pt = list[Math.floor(Math.random() * list.length)];
          const [u, v] = normalizeUV(pt, 0.5, 0.5);
          const sp = new PIXI.Sprite(this.texSmoke);
          sp.anchor.set(0.5);
          sp.position.set(u * this.W, v * this.H);
          sp.alpha = 0;
          this.l2SmokeLayer.addChild(sp);
          this._smokePuffs.push({
            sp,
            isRaid: effRaid > 0.3,
            vx: 14 + this.state.wind * 26 + (Math.random() - 0.5) * 8,
            vy: -18 - Math.random() * 14,
            life: 0,
            maxLife: 3.4 + Math.random() * 1.8,
            initSc: 0.18,
            endSc: effRaid > 0.3 ? 0.95 : 0.62,
          });
        }
      }
      for (let i = this._smokePuffs.length - 1; i >= 0; i--) {
        const p = this._smokePuffs[i];
        p.life += dtSec;
        if (p.life >= p.maxLife) {
          this.l2SmokeLayer.removeChild(p.sp);
          p.sp.destroy();
          this._smokePuffs.splice(i, 1);
          continue;
        }
        const t = p.life / p.maxLife;
        p.sp.x += p.vx * dtSec;
        p.sp.y += p.vy * dtSec;
        const sc = lerp(p.initSc, p.endSc, Math.pow(t, 0.72));
        p.sp.scale.set(sc);
        p.sp.tint = p.isRaid ? (t < 0.12 ? 0xa83814 : 0x1a171b) : (tod.nightFactor > 0.5 ? 0x3b4860 : 0xc6c2bc);
        p.sp.alpha = (p.isRaid ? 0.55 : 0.28) * smoothstep(0.0, 0.15, t) * (1 - smoothstep(0.45, 1.0, t));
      }

      // L2 Festival Sky Lanterns
      if (this.festivalWeight > 0.15) {
        this._lanternTimer += dtSec;
        if (this._lanternTimer >= 0.28 && this._l2Lanterns.length < 36) {
          this._lanternTimer = 0;
          const sp = new PIXI.Sprite(this.texSkyLantern);
          sp.anchor.set(0.5);
          sp.position.set((0.18 + Math.random() * 0.64) * this.W, (0.55 + Math.random() * 0.25) * this.H);
          const sc = 0.28 + Math.random() * 0.24;
          sp.scale.set(sc);
          this.l2LanternLayer.addChild(sp);
          this._l2Lanterns.push({
            sp, baseSc: sc, vx: (Math.random() - 0.5) * 14 + this.state.wind * 12,
            vy: -24 - Math.random() * 18, life: 0, maxLife: 6.5 + Math.random() * 3.0, ph: Math.random() * 6.28,
          });
        }
      }
      for (let i = this._l2Lanterns.length - 1; i >= 0; i--) {
        const l = this._l2Lanterns[i];
        l.life += dtSec;
        if (l.life >= l.maxLife || (this.festivalWeight < 0.02 && l.life > 0.6)) {
          this.l2LanternLayer.removeChild(l.sp);
          l.sp.destroy();
          this._l2Lanterns.splice(i, 1);
          continue;
        }
        const t = l.life / l.maxLife;
        l.sp.x += (l.vx + Math.sin(this.elapsed + l.ph) * 8) * dtSec;
        l.sp.y += l.vy * dtSec;
        l.sp.scale.set(l.baseSc * lerp(1.0, 0.48, t));
        l.sp.alpha = smoothstep(0.0, 0.12, t) * (1 - smoothstep(0.75, 1.0, t)) * Math.max(0.15, this.festivalWeight);
      }
    }

    // =========================================================================
    // 7. CORE FRAME UPDATE & RENDERING PIPELINE
    // =========================================================================
    _syncLocalLightsForStage(isL3, tod, effRaid) {
      const u = isL3 ? this.l3StageUniforms : this.l2StageUniforms;
      const posArr = u.uLightPosRad;
      const colArr = u.uLightColInt;
      let count = 0;

      const pushLight = (lu, lv, rad, col, intensity) => {
        if (count >= 16 || intensity <= 0.005) return;
        const base = count * 4;
        posArr[base] = lu;
        posArr[base + 1] = lv;
        posArr[base + 2] = rad;
        posArr[base + 3] = 1.0;
        colArr[base] = col[0];
        colArr[base + 1] = col[1];
        colArr[base + 2] = col[2];
        colArr[base + 3] = intensity;
        count++;
      };

      const nightBoost = 0.22 + 0.95 * Math.max(tod.nightFactor, effRaid * 0.85, this.wWeights.rain * 0.5, this.wWeights.storm * 0.75);

      if (!isL3) {
        for (const z of this.zoneOrder) {
          const roofSup = this._getRoofFireSuppression(z.id);
          for (const [stNum, stRec, prog] of [[1, z.stage1, z.s1Progress], [2, z.stage2, z.s2Progress]]) {
            if (!stRec || prog <= 0.05 || !stRec.meta) continue;
            const supGate = (stNum === 2 && roofSup > 0.15) ? 0.0 : (stNum === 2 ? (1.0 - roofSup) : 1.0);
            if (Array.isArray(stRec.meta.pointLights)) {
              for (const pl of stRec.meta.pointLights) {
                const isRoof = pl.isRoof || pl.kind === 'roofBrazier' || (stNum === 2 && roofSup > 0.15);
                const g = isRoof ? supGate : 1.0;
                const [lu, lv] = normalizeUV(pl, 0.5, 0.5);
                const c = Array.isArray(pl.color) ? pl.color : [1.0, 0.62, 0.24];
                pushLight(lu, lv, Number(pl.radius) || 0.12, c, (Number(pl.intensity) || 0.8) * prog * g * nightBoost);
              }
            }
          }
        }
      } else {
        for (const bz of this._l3Braziers) {
          pushLight(bz.bx / this.W, bz.by / this.H, 0.14, [1.05, 0.58, 0.20], 0.85 * nightBoost);
        }
        if (this._lanternRig && this._liveLanternInt > 0.01) {
          pushLight(this._liveLanternPos[0], this._liveLanternPos[1], 0.26, [1.10, 0.68, 0.26], this._liveLanternInt * 0.85);
        }
      }
      u.uLightCount = count;
    }

    _updateL3PropsAndReflect(tRig, tEnv, tod) {
      const wind = this.state.wind;
      const rigidMode = this.state.rigidityTestMode;

      // Sync shared L3 prop uniforms to ALL MeshMaterials & Filters (scalar uniforms must be pushed per-material!)
      const syncShared = (obj) => {
        obj.uKeyTint[0] = tod.keyTint[0]; obj.uKeyTint[1] = tod.keyTint[1]; obj.uKeyTint[2] = tod.keyTint[2];
        obj.uShadowTint[0] = tod.shadowTint[0]; obj.uShadowTint[1] = tod.shadowTint[1]; obj.uShadowTint[2] = tod.shadowTint[2];
        obj.uNightFactor = tod.nightFactor;
        obj.uRainFactor = this.wWeights.rain;
        obj.uStormFactor = this.wWeights.storm;
        obj.uSnowFactor = this.wWeights.snow;
        obj.uAutumnFactor = this.wWeights.autumn;
        obj.uRaidFactor = this.raidWeight;
        obj.uLightningFlash = this._lightningFlash;
      };
      const pushUniforms = (u, src) => {
        if (!u) return;
        u.uKeyTint[0] = src.uKeyTint[0]; u.uKeyTint[1] = src.uKeyTint[1]; u.uKeyTint[2] = src.uKeyTint[2];
        u.uShadowTint[0] = src.uShadowTint[0]; u.uShadowTint[1] = src.uShadowTint[1]; u.uShadowTint[2] = src.uShadowTint[2];
        u.uNightFactor = src.uNightFactor;
        u.uRainFactor = src.uRainFactor;
        u.uStormFactor = src.uStormFactor;
        u.uSnowFactor = src.uSnowFactor;
        u.uAutumnFactor = src.uAutumnFactor;
        u.uRaidFactor = src.uRaidFactor;
        u.uLightningFlash = src.uLightningFlash;
        u.uEncodeHdr = src.uEncodeHdr;
        u.uSilDarken = src.uSilDarken;
      };
      syncShared(this._l3PropShared);
      syncShared(this._l3ReflPropShared);
      if (this._l3PropMaterials) {
        for (let i = 0; i < this._l3PropMaterials.length; i++) {
          pushUniforms(this._l3PropMaterials[i].uniforms, this._l3PropShared);
        }
      }
      if (this._l3ReflPropMaterials) {
        for (let i = 0; i < this._l3ReflPropMaterials.length; i++) {
          pushUniforms(this._l3ReflPropMaterials[i].uniforms, this._l3ReflPropShared);
        }
      }
      if (this._shipRigidFilter) pushUniforms(this._shipRigidFilter.uniforms, this._l3PropShared);
      if (this._shipRigidReflFilter) pushUniforms(this._shipRigidReflFilter.uniforms, this._l3ReflPropShared);
      if (this._lanternFilter) pushUniforms(this._lanternFilter.uniforms, this._l3PropShared);

      // --- M2 v2: Rigid Ship + Pure Cloth Sail + Anti-Twist Swallowtail Pennant ---
      if (this._shipRig) {
        const rig = this._shipRig;
        let bobPx = 0.0;
        let rollRad = 0.0;
        if (!rigidMode) {
          const bAmp = rig.bobAmpPx * (0.75 + 0.65 * wind);
          const rAmp = rig.rollAmpRad * (0.65 + 0.85 * wind);
          bobPx = Math.sin(tEnv * rig.bobFreq + 0.7) * bAmp + Math.sin(tEnv * (rig.bobFreq * 1.8) + 0.2) * (0.28 * wind);
          rollRad = Math.sin(tEnv * (rig.bobFreq * 0.78) + 0.35) * rAmp;
        }
        rig.lastBobPx = bobPx;
        rig.lastRollRad = rollRad;

        this.l3ShipGroup.position.set(rig.pivotSceneX, rig.pivotSceneY + bobPx);
        this.l3ShipGroup.rotation = rollRad;

        // Exact planar mirror for Pass 1 reflection around waterlineY with k=0.78 foreshortening
        const kMirror = 0.78;
        this.l3ShipReflGroup.position.set(
          rig.pivotSceneX,
          rig.waterlineY + kMirror * (rig.waterlineY - (rig.pivotSceneY + bobPx))
        );
        this.l3ShipReflGroup.scale.set(1.0, -kMirror);
        this.l3ShipReflGroup.rotation = -rollRad;

        let maxClothDisp = 0.0;

        // Update shipCloth SimpleMesh (pinned top row j===0 strictly at weight=0.0; bounded strictly inside cloth rect!)
        if (rig.cloth) {
          const c = rig.cloth;
          const verts = c.mesh.vertices;
          const rVerts = c.reflMesh.vertices;
          const om1 = c.windFreq * (0.85 + 0.55 * wind);
          const om2 = om1 * 1.92;
          const gust = 0.82 + 0.18 * Math.sin(tRig * 1.25 + 0.4);
          const pad = 2.5;
          const minLX = c.ox + pad, maxLX = c.ox + Math.max(pad + 1, c.rect.w - pad);
          const minLY = c.oy + pad, maxLY = c.oy + Math.max(pad + 1, c.rect.h - pad);

          for (let j = 0; j < c.nR; j++) {
            const v = j / c.rows;
            for (let i = 0; i < c.nC; i++) {
              const u = i / c.cols;
              const idx = j * c.nC + i;
              const rx = c.restVerts[idx * 2];
              const ry = c.restVerts[idx * 2 + 1];
              const w = c.weights[idx]; // j===0 strictly 0.0!
              let nx = rx, ny = ry;
              if (w > 0.0 && wind > 0.0001) {
                const ph1 = tRig * om1 - u * 5.6 + v * 3.2;
                const ph2 = tRig * om2 - u * 10.8 - v * 4.4;
                const dx = (Math.sin(ph1) * 0.72 + Math.sin(ph2) * 0.28) * c.waveAmpX * wind * gust * w
                         + wind * wind * (c.waveAmpX * 0.28) * w;
                const dy = (Math.cos(ph1 * 0.92 + 0.4) * 0.72 + Math.sin(ph2 + 0.9) * 0.28) * c.waveAmpY * wind * gust * w;
                nx = clamp(rx + dx, minLX, maxLX);
                ny = clamp(ry + dy, minLY, maxLY);
              }
              const disp = Math.hypot(nx - rx, ny - ry);
              if (disp > maxClothDisp) maxClothDisp = disp;
              verts[idx * 2] = nx;
              verts[idx * 2 + 1] = ny;
              if (!rigidMode) {
                rVerts[idx * 2] = nx;
                rVerts[idx * 2 + 1] = ny;
              }
            }
          }
          c.mesh.geometry.getBuffer('aVertexPosition').update();
          if (!rigidMode) c.reflMesh.geometry.getBuffer('aVertexPosition').update();
        }

        // Update shipPennant SimpleMesh (8x2, hoist i===0 pinned, CRITICAL ANTI-TWIST u-only centerline wave!)
        if (rig.pennant) {
          const p = rig.pennant;
          const verts = p.mesh.vertices;
          const rVerts = p.reflMesh.vertices;
          const om1 = p.windFreq * (0.85 + 0.65 * wind);
          const om2 = om1 * 1.96;
          // Union ship local bounds with 3px inset to guarantee 0.000000 exterior diff even against 2px post taps
          const uMinX = this._shipBounds.x - rig.pivotSceneX + 3.0;
          const uMaxX = this._shipBounds.x + this._shipBounds.w - rig.pivotSceneX - 3.0;
          const uMinY = this._shipBounds.y - rig.pivotSceneY + 3.0;
          const uMaxY = this._shipBounds.y + this._shipBounds.h - rig.pivotSceneY - 3.0;

          for (let i = 0; i < p.nC; i++) {
            const u = i / p.cols;
            const uPin = p.hoistRight ? (1.0 - u) : u;
            const pw = uPin <= 0.0001 ? 0.0 : Math.pow(uPin, 1.15);

            // STRICT u-ONLY centerline wave cy(u, t) — ZERO cross-height v phase offset!
            // Guarantees top (v=0), mid (v=0.5), bottom (v=1) NEVER cross or self-intersect at wind=1.0!
            const restX = p.ox + u * p.rect.w;
            const restCy = p.oy + p.rect.h * 0.5;
            let cx = restX;
            let cy = restCy;
            const localH = p.rect.h * (1.0 - 0.08 * uPin);
            const halfH = localH * 0.5;

            if (pw > 0.0) {
              const ph1 = tRig * om1 - uPin * 6.8;
              const ph2 = tRig * om2 - uPin * 13.4;
              const waveY = (Math.sin(ph1) * 0.72 + Math.sin(ph2) * 0.28) * p.waveAmpY * wind * pw;
              const droopY = (1.0 - wind) * Math.min(p.rect.h * 0.24, 6.0) * Math.pow(uPin, 1.35);
              const waveX = (Math.cos(ph1) * 0.18 - Math.abs(Math.sin(ph1)) * 0.22) * p.waveAmpY * wind * pw;
              cy = clamp(restCy + droopY + waveY, Math.min(restCy, uMinY + halfH), Math.max(restCy, uMaxY - halfH));
              cx = clamp(restX + waveX, Math.min(restX, uMinX), Math.max(restX, uMaxX));
            }

            const disp = Math.hypot(cx - restX, cy - restCy);
            if (disp > maxClothDisp) maxClothDisp = disp;

            for (let j = 0; j < p.nR; j++) {
              const v = j / p.rows;
              const idx = j * p.nC + i;
              // Exact centerline + signed half-height: strictly monotonic in v -> mathematically ZERO twist!
              const vy = cy + (v - 0.5) * localH;
              verts[idx * 2] = cx;
              verts[idx * 2 + 1] = vy;
              if (!rigidMode) {
                rVerts[idx * 2] = cx;
                rVerts[idx * 2 + 1] = vy;
              }
            }
          }
          p.mesh.geometry.getBuffer('aVertexPosition').update();
          if (!rigidMode) p.reflMesh.geometry.getBuffer('aVertexPosition').update();
        }
        rig.lastMaxClothDispPx = Number(maxClothDisp.toFixed(2));
      }

      // --- Hanging Pier Lantern (frozen in rigidityTestMode) ---
      const nightOrDark = Math.max(tod.nightFactor, this.wWeights.storm * 0.75, this.wWeights.rain * 0.45, this.raidWeight * 0.7);
      if (this._lanternRig) {
        const lr = this._lanternRig;
        const swayAmp = lr.swingAmpRad * (0.65 + 0.95 * wind);
        const ang = rigidMode ? 0.0 : (Math.sin(tEnv * lr.swingFreq + 1.1) * swayAmp + Math.sin(tEnv * lr.swingFreq * 2.0) * swayAmp * 0.18 * wind);
        this.l3LanternGroup.rotation = ang;
        const flk = 0.90 + 0.10 * Math.sin(tEnv * 11.4 + 0.8);
        const lInt = clamp((0.18 + 0.92 * nightOrDark) * flk, 0, 1.15);
        this._liveLanternInt = lInt;

        const cosA = Math.cos(ang), sinA = Math.sin(ang);
        const wx = lr.pSceneX + lr.lightOffX * cosA - lr.lightOffY * sinA;
        const wy = lr.pSceneY + lr.lightOffX * sinA + lr.lightOffY * cosA;
        this._liveLanternPos[0] = wx / this.W;
        this._liveLanternPos[1] = wy / this.H;

        if (lr.emiSpr) lr.emiSpr.alpha = clamp(lInt * 0.92, 0, 1.0);
        lr.halo.alpha = clamp(lInt * 0.48, 0, 0.56);
        lr.halo.scale.set(0.38 + 0.16 * nightOrDark);

        // Controlled moderate lantern glow in Pass 1 reflectRT directly below the hanging lantern cage
        const reflWaterY = resolveCoordY(this.manifest.l3 && (this.manifest.l3.reflectWaterlineUV ?? this.manifest.l3.waterlineY), this.H, 0.56);
        this.reflLanternGlow.visible = lInt > 0.08;
        this.reflLanternGlow.position.set(wx, Math.max(wy + 36, reflWaterY));
        this.reflLanternGlow.scale.set(0.30 + 0.05 * wind, 0.68 + 0.12 * wind);
        this.reflLanternGlow.alpha = clamp(lInt * 0.36, 0, 0.40);
      }

      // --- L3 Bridge Braziers (controlled moderate reflection alpha!) ---
      for (const bz of this._l3Braziers) {
        const flk = 0.86 + 0.14 * Math.sin(tEnv * 10.2 + bz.phase);
        const bInt = clamp((0.20 + 0.85 * nightOrDark) * flk, 0, 1.05);
        bz.mainSp.alpha = clamp(bInt * 0.62, 0, 0.68);
        bz.mainSp.scale.set(0.38 * bz.sc * (1 + 0.12 * wind), 0.48 * bz.sc * flk);
        bz.reflSp.position.set(bz.bx + Math.sin(tEnv * 3.8 + bz.phase) * 2.5, bz.waterY);
        bz.reflSp.scale.set(0.38 * bz.sc * (1 + 0.18 * wind), 1.05 * bz.sc);
        bz.reflSp.alpha = clamp(bInt * 0.42, 0, 0.48); // Moderate night cap!
      }

      // --- L3 Sky FX (Lightning + Far Sky Lanterns, strictly masked behind bridge/cliffs/ship!) ---
      const skyLanternVis = clamp(Math.max(this.festivalWeight, tod.nightFactor * 0.65), 0, 1);
      this.l3SkyLanternMainLayer.visible = skyLanternVis > 0.03;
      this.reflSkyLanternLayer.visible = skyLanternVis > 0.03;
      if (skyLanternVis > 0.03) {
        for (const sl of this._l3SkyLanterns) {
          const lx = sl.bx + Math.sin(tEnv * sl.speed + sl.ph) * sl.sx + wind * 8 * Math.sin(tEnv * 0.35 + sl.ph);
          const ly = sl.by + Math.cos(tEnv * sl.speed * 0.85 + sl.ph * 1.3) * sl.sy;
          const flk = 0.88 + 0.12 * Math.sin(tEnv * 7.8 + sl.ph * 2.1);
          sl.mainSp.position.set(lx, ly);
          sl.mainSp.alpha = clamp(skyLanternVis * flk * 0.92, 0, 0.95);

          const ry = sl.mirrorY + (sl.mirrorY - ly) * 0.82;
          sl.reflSp.position.set(lx, ry);
          sl.reflSp.scale.set(sl.sc * 0.42, sl.sc * 0.92);
          sl.reflSp.alpha = clamp(skyLanternVis * flk * 0.44, 0, 0.48); // Controlled reflection cap!
        }
      }

      // Branching lightning bolts on L3 sky + Pass 1 reflection (drawn BEFORE l3ShipReflGroup!)
      drawLightningSegs(this.l3SkyLightningGfx, this._lightningSegs, this._lightningFlash, null, 1.0);
      const reflHorizonY = resolveCoordY(this.manifest.l3 && (this.manifest.l3.reflectWaterlineUV ?? this.manifest.l3.waterlineY), this.H, 0.50);
      drawLightningSegs(this.reflSkyLightningGfx, this._lightningSegs, this._lightningFlash * 0.95, reflHorizonY, 0.95);

      const hasSkyFx = skyLanternVis > 0.03 || this._lightningFlash > 0.005;
      this.l3SkyFxCompositeMesh.visible = hasSkyFx;
      if (hasSkyFx && !rigidMode) {
        this.app.renderer.render(this.l3SkyFxStage, { renderTexture: this.l3SkyFxRT, clear: true });
      }

      // --- Pass 1: Render Planar Reflection RT (skipped in rigidityTestMode so exterior pixels stay frozen!) ---
      const uW = this.waterReflUniforms;
      uW.uTime = tEnv;
      uW.uWind = wind;
      uW.uEnabled = this.state.reflectionEnabled ? 1.0 : 0.0;
      uW.uReflAlpha = clamp(lerp(0.52, 0.58, tod.nightFactor), 0.35, 0.62);
      uW.uNightFactor = tod.nightFactor;
      uW.uRainFactor = this.wWeights.rain;
      uW.uStormFactor = this.wWeights.storm;
      uW.uLightning = this._lightningFlash;

      if (this.state.reflectionEnabled && !rigidMode) {
        this.reflectStage.scale.set(this.state.reflectionScale, this.state.reflectionScale);
        this.app.renderer.render(this.reflectStage, { renderTexture: this.reflectRT, clear: true });
      }
    }

    _updateActorsForLayer(isL3, tActors, tod) {
      const list = isL3 ? this._l3Actors : this._l2Actors;
      if (!list.length) return;

      // Gather up to 6 active local fire/brazier lights from manifest for actor bounce lighting
      const localLights = new Float32Array(6 * 4);
      let lc = 0;
      if (isL3) {
        for (let i = 0; i < this._l3Braziers.length && lc < 6; i++) {
          const bz = this._l3Braziers[i];
          localLights[lc * 4] = bz.bx / this.W;
          localLights[lc * 4 + 1] = bz.by / this.H;
          localLights[lc * 4 + 2] = 0.24;
          localLights[lc * 4 + 3] = 1.0;
          lc++;
        }
      } else {
        for (const z of this.zoneOrder) {
          const stRec = z.s2Progress > 0.4 ? z.stage2 : (z.s1Progress > 0.4 ? z.stage1 : null);
          const fx = stRec && stRec.meta && stRec.meta.fx;
          if (!fx) continue;
          const srcs = [].concat(fx.furnaces || [], fx.braziers || []);
          for (let i = 0; i < srcs.length && lc < 6; i++) {
            const [lu, lv] = normalizeUV(srcs[i], 0.5, 0.5);
            localLights[lc * 4] = lu;
            localLights[lc * 4 + 1] = lv;
            localLights[lc * 4 + 2] = 0.16;
            localLights[lc * 4 + 3] = 0.9;
            lc++;
          }
        }
      }

      const dirtyLayers = new Set();
      for (let i = 0; i < list.length; i++) {
        const a = list[i];
        // Gate L2 actors by manifest zoneId & minStage
        let visible = true;
        let opacity = 1.0;
        if (!isL3 && a.zoneId) {
          const z = this.zones.get(a.zoneId);
          if (!z || z.stage < a.minStage) {
            visible = false;
          } else {
            const prog = a.minStage >= 2 ? z.s2Progress : Math.max(z.s1Progress, z.s2Progress);
            opacity = smoothstep(0.25, 0.75, prog);
            visible = opacity > 0.02;
          }
        }
        a.mesh.visible = visible;
        if (!visible) continue;

        const evalRes = evalActorTimeline(a.timeline, tActors, a.startT, a.dir);
        const pt = sampleRouteAt(a.route, evalRes.tArc);
        a.lastSample = pt;
        a.lastPaused = evalRes.isPaused;

        const moveDirX = evalRes.dir >= 0 ? pt.dirX : -pt.dirX;
        const flipX = (moveDirX >= 0 ? 1 : -1) * a.sheet.facing;

        // STRICT ZERO WALKING-IN-PLACE: lock frame to idleFrames during pauses!
        let frameIdx;
        if (evalRes.isPaused) {
          const idleArr = a.sheet.idleFrames;
          if (a.action === 'unload' && idleArr.length > 1) {
            const slowIdx = Math.floor(evalRes.segTime * 2.2) % idleArr.length;
            frameIdx = idleArr[slowIdx];
          } else {
            frameIdx = idleArr[0];
          }
        } else {
          const wf = a.sheet.walkFrames;
          const idx = Math.floor(Math.abs(tActors * a.sheet.fps + i * 1.7)) % wf.length;
          frameIdx = wf[idx];
        }
        a.lastFrame = frameIdx;

        const pxH = a.baseHeightPx * pt.perspectiveScale;
        const pxW = pxH * (a.sheet.fw / Math.max(a.sheet.fh, 1));
        const anchorX = a.sheet.anchorUv[0];
        const anchorY = a.sheet.anchorUv[1];
        a.mesh.position.set(pt.px[0] - anchorX * pxW, pt.px[1] - anchorY * pxH);
        a.mesh.scale.set(pxW, pxH);
        a.mesh.zIndex = 1000 - pt.depth * 100;
        dirtyLayers.add(a.parentLayer);

        const u = a.uniforms;
        if (!isL3 && this._curL2Depth) u.uDepth = this._curL2Depth;
        u.uFrameIdx = frameIdx;
        u.uFlipX = flipX;
        u.uScenePos[0] = pt.u;
        u.uScenePos[1] = pt.v;
        u.uSceneSize[0] = pxW / this.W;
        u.uSceneSize[1] = pxH / this.H;
        u.uUnitDepth = pt.depth;
        u.uOpacity = opacity;
        u.uTime = tActors;
        u.uLanternPos[0] = this._liveLanternPos[0];
        u.uLanternPos[1] = this._liveLanternPos[1];
        u.uLanternInt = this._liveLanternInt;
        u.uLocalLightCount = lc;
        u.uLocalLights = localLights;
        u.uKeyTint[0] = tod.keyTint[0]; u.uKeyTint[1] = tod.keyTint[1]; u.uKeyTint[2] = tod.keyTint[2];
        u.uShadowTint[0] = tod.shadowTint[0]; u.uShadowTint[1] = tod.shadowTint[1]; u.uShadowTint[2] = tod.shadowTint[2];
        u.uRimColor[0] = tod.rimColor[0]; u.uRimColor[1] = tod.rimColor[1]; u.uRimColor[2] = tod.rimColor[2];
        u.uRimStrength = tod.rimStrength;
        u.uFogColor[0] = tod.fogColor[0]; u.uFogColor[1] = tod.fogColor[1]; u.uFogColor[2] = tod.fogColor[2];
        u.uFogStrength = tod.fogStrength;
        u.uNightFactor = tod.nightFactor;
        u.uRainFactor = this.wWeights.rain;
        u.uStormFactor = this.wWeights.storm;
        u.uSnowFactor = this.wWeights.snow;
        u.uAutumnFactor = this.wWeights.autumn;
        u.uRaidFactor = this.raidWeight;
        u.uLightningFlash = this._lightningFlash;
      }
      dirtyLayers.forEach((lyr) => { if (lyr && lyr.sortChildren) lyr.sortChildren(); });
    }

    _updateWeatherParticles(dtSec, tod, renderL2, renderL3) {
      const wRain = this.wWeights.rain;
      const wStorm = this.wWeights.storm;
      const wSnow = this.wWeights.snow;
      const wAutumn = this.wWeights.autumn;
      const rainPow = Math.max(wRain, wStorm);
      const mode = wSnow > 0.25 ? 'snow' : (rainPow > 0.25 ? 'rain' : (wAutumn > 0.25 ? 'autumn' : 'none'));
      const masterA = mode === 'snow' ? wSnow : (mode === 'rain' ? rainPow : (mode === 'autumn' ? wAutumn : 0));

      const rainTint = this._lightningFlash > 0.1
        ? 0xcce2ff
        : ((Math.round(lerp(182, 96, tod.nightFactor)) << 16) | (Math.round(lerp(202, 124, tod.nightFactor)) << 8) | Math.round(lerp(224, 174, tod.nightFactor)));
      const snowTint = ((Math.round(lerp(240, 148, tod.nightFactor)) << 16) | (Math.round(lerp(246, 174, tod.nightFactor)) << 8) | Math.round(lerp(255, 224, tod.nightFactor)));

      for (const p of this._weatherParts) {
        if (masterA < 0.02) {
          p.spL2.visible = false;
          p.spL3.visible = false;
          continue;
        }
        const ts = p.depthTier === 0 ? 0.52 : (p.depthTier === 1 ? 0.90 : 1.44);
        if (mode === 'rain') {
          const isStorm = wStorm > 0.38;
          const slant = (isStorm ? 0.40 : 0.18) + this.state.wind * 0.16;
          const vy = (isStorm ? 820 : 540) * ts * p.spdVar;
          const vx = vy * slant;
          p.x += vx * dtSec; p.y += vy * dtSec;
          if (p.y > this.H + 50) { p.y = -45; p.x = Math.random() * (this.W + 240) - 180; }
          if (p.x > this.W + 100) p.x -= (this.W + 240);
          const rot = -Math.atan2(vx, vy);
          const scX = (0.14 + 0.09 * ts) * p.sizeVar;
          const scY = (isStorm ? 1.08 : 0.76) * ts * p.sizeVar;
          const al = clamp(masterA * (p.depthTier === 1 ? 0.28 : 0.18) * (1 + this._lightningFlash * 0.3), 0, 0.52);
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = this.texRain; p.spL2.position.set(p.x, p.y);
            p.spL2.scale.set(scX, scY); p.spL2.rotation = rot; p.spL2.tint = rainTint; p.spL2.alpha = al;
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = this.texRain; p.spL3.position.set(p.x, p.y);
            p.spL3.scale.set(scX * 1.08, scY * 1.08); p.spL3.rotation = rot; p.spL3.tint = rainTint; p.spL3.alpha = al;
          }
        } else if (mode === 'snow') {
          const vy = 44 * ts * p.spdVar;
          const vx = (22 + this.state.wind * 42) * ts + Math.sin(this.elapsed * 1.4 + p.seed) * 22 * ts;
          p.x += vx * dtSec; p.y += vy * dtSec;
          if (p.y > this.H + 35) { p.y = -30; p.x = Math.random() * (this.W + 140) - 70; }
          if (p.x > this.W + 80) p.x -= (this.W + 160);
          const tex = p.depthTier === 2 ? this.texSnowBokeh : this.texSnowSharp;
          const sc = (p.depthTier === 0 ? 0.16 : (p.depthTier === 1 ? 0.28 : 0.46)) * p.sizeVar;
          const al = masterA * (p.depthTier === 1 ? 0.68 : 0.42);
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = tex; p.spL2.position.set(p.x, p.y);
            p.spL2.scale.set(sc); p.spL2.rotation = p.seed + this.elapsed * 0.5; p.spL2.tint = snowTint; p.spL2.alpha = al;
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = tex; p.spL3.position.set(p.x, p.y);
            p.spL3.scale.set(sc * 1.12); p.spL3.rotation = p.seed + this.elapsed * 0.5; p.spL3.tint = snowTint; p.spL3.alpha = al;
          }
        } else if (mode === 'autumn') {
          const vy = 30 * ts * p.spdVar;
          const vx = (48 + this.state.wind * 55) * ts * p.spdVar + Math.sin(this.elapsed * 2.5 + p.seed) * 30 * ts;
          p.x += vx * dtSec; p.y += vy * dtSec;
          if (p.y > this.H + 35 || p.x > this.W + 80) {
            p.y = Math.random() < 0.5 ? -20 : Math.random() * this.H * 0.72;
            p.x = Math.random() < 0.5 ? Math.random() * this.W : -35;
          }
          const tumble = Math.cos(this.elapsed * 3.6 + p.seed * 1.7);
          const sc = (p.depthTier === 0 ? 0.20 : (p.depthTier === 1 ? 0.34 : 0.52)) * p.sizeVar;
          const rot = Math.sin(this.elapsed * 2.0 + p.seed) * 1.7 + p.seed;
          const al = masterA * 0.76 * lerp(1.0, 0.36, tod.nightFactor);
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = this.texLeaf; p.spL2.position.set(p.x, p.y);
            p.spL2.scale.set(sc, sc * (0.38 + 0.62 * Math.abs(tumble))); p.spL2.rotation = rot; p.spL2.tint = p.leafTint; p.spL2.alpha = al;
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = this.texLeaf; p.spL3.position.set(p.x, p.y);
            p.spL3.scale.set(sc * 1.12, sc * 1.12 * (0.38 + 0.62 * Math.abs(tumble))); p.spL3.rotation = rot; p.spL3.tint = p.leafTint; p.spL3.alpha = al;
          }
        }
      }
    }

    _drawWalkPathsOverlay() {
      const drawFor = (gfx, labels, routesMap) => {
        gfx.clear();
        labels.removeChildren();
        gfx.visible = this.state.walkPathsOverlay;
        labels.visible = this.state.walkPathsOverlay;
        if (!this.state.walkPathsOverlay) return;
        for (const route of routesMap.values()) {
          const pts = route.points;
          if (!pts || pts.length < 2) continue;
          const hex = parseInt(String(route.color || '#ffd46e').replace('#', ''), 16) || 0xffd46e;
          gfx.lineStyle(4.5, 0x0b0f16, 0.78);
          gfx.moveTo(pts[0].px[0], pts[0].px[1]);
          for (let i = 1; i < pts.length; i++) gfx.lineTo(pts[i].px[0], pts[i].px[1]);
          gfx.lineStyle(2.2, hex, 0.95);
          gfx.moveTo(pts[0].px[0], pts[0].px[1]);
          for (let i = 1; i < pts.length; i++) gfx.lineTo(pts[i].px[0], pts[i].px[1]);
          const stepIdx = Math.max(1, Math.floor(pts.length / 8));
          for (let i = 0; i < pts.length; i += stepIdx) {
            const p = pts[i];
            const stickH = 22 * p.perspectiveScale;
            gfx.lineStyle(1.6, hex, 0.85);
            gfx.moveTo(p.px[0], p.px[1]);
            gfx.lineTo(p.px[0], p.px[1] - stickH);
            gfx.beginFill(hex, 0.95);
            gfx.drawCircle(p.px[0], p.px[1], Math.max(2.5, 4.0 * p.perspectiveScale));
            gfx.endFill();
          }
          const mid = pts[Math.floor(pts.length * 0.5)];
          const lbl = new PIXI.Text(route.zh || route.label || route.id, {
            fontFamily: 'system-ui,-apple-system,sans-serif',
            fontSize: 11, fontWeight: '700', fill: route.color || '#ffd46e',
            stroke: '#0a0d12', strokeThickness: 3,
          });
          lbl.anchor.set(0.5, 1.0);
          lbl.position.set(clamp(mid.px[0], 70, this.W - 70), clamp(mid.px[1] - 26, 20, this.H - 16));
          labels.addChild(lbl);
        }
      };
      drawFor(this.l2PathsGfx, this.l2PathsLabels, this._l2Routes);
      drawFor(this.l3PathsGfx, this.l3PathsLabels, this._l3Routes);
    }

    step(dtSec, skipRender, transDtSec) {
      if (this._destroyed || !this.app) return;
      const dt = Math.max(0, Number(dtSec) || 0);
      const transDt = transDtSec != null ? Math.max(0, Number(transDtSec) || 0) : dt;
      const rigidMode = this.state.rigidityTestMode;

      if (!rigidMode) {
        this.elapsed += dt;
      }

      // 1. Smooth weather & event weight blending
      const wKeys = ['clear', 'rain', 'storm', 'snow', 'autumn'];
      const blendRate = dt > 0 ? Math.min(1, dt * 2.4) : 0;
      for (const wk of wKeys) {
        const tgt = this.state.weather === wk ? 1.0 : 0.0;
        if (blendRate > 0) this.wWeights[wk] = lerp(this.wWeights[wk], tgt, blendRate);
      }
      if (blendRate > 0) {
        this.raidWeight = lerp(this.raidWeight, this.state.event === 'raid' ? 1.0 : 0.0, blendRate);
        this.festivalWeight = lerp(this.festivalWeight, this.state.event === 'festival' ? 1.0 : 0.0, blendRate);
      }

      // 2. Lightning 0.18s double-peak decay (NEVER latches!)
      if (dt > 0 && !rigidMode) {
        if (this.wWeights.storm > 0.55) {
          this._lightningTimer -= dt;
          if (this._lightningTimer <= 0) {
            this.triggerLightning(0.85 + Math.random() * 0.15, 0.28 + Math.random() * 0.44);
          }
        }
        if (this._lightningAge < 0.25) {
          this._lightningAge += dt;
        }
      }
      if (this._lightningAge >= 0.18) {
        this._lightningFlash = 0.0;
      } else if (this._lightningAge <= 0.0001) {
        this._lightningFlash = this._lightningPeak;
      } else if (this._lightningAge < 0.045) {
        this._lightningFlash = this._lightningPeak * (1.0 - (this._lightningAge / 0.045) * 0.45);
      } else if (this._lightningAge < 0.085) {
        const sub = (this._lightningAge - 0.045) / 0.040;
        this._lightningFlash = this._lightningPeak * (0.55 + Math.sin(sub * Math.PI) * 0.40);
      } else {
        const tail = (this._lightningAge - 0.085) / 0.095;
        this._lightningFlash = this._lightningPeak * 0.55 * Math.pow(Math.max(0, 1.0 - tail), 2.2);
      }

      // 3. L2 Zone Stage Animations
      let anyZoneAnim = false;
      for (const z of this.zoneOrder) {
        if (!z.anim) continue;
        z.anim.elapsed += dt;
        const p = clamp(z.anim.elapsed / Math.max(z.anim.duration, 0.01), 0, 1);
        const s = p * p * (3 - 2 * p);
        z.s1Progress = lerp(z.anim.fromS1, z.anim.toS1, s);
        z.s2Progress = lerp(z.anim.fromS2, z.anim.toS2, s);
        z.progress = Math.max(z.s1Progress, z.s2Progress);
        if (p >= 1) {
          z.s1Progress = z.anim.toS1;
          z.s2Progress = z.anim.toS2;
          z.progress = Math.max(z.s1Progress, z.s2Progress);
          z.anim = null;
        }
        anyZoneAnim = true;
      }
      if (anyZoneAnim) this.dirtyComposite = true;

      // 4. Wonder Reveal Ceremony
      if (this._ceremony.active) {
        this._ceremony.elapsed += dt;
        const ce = this._ceremony.elapsed;
        this._ceremony.glow = ce < 0.4 ? smoothstep(0, 0.4, ce) : (ce < 2.2 ? 1.0 : Math.max(0, 1 - (ce - 2.2) / 0.9));
        if (ce >= 3.1) {
          this._ceremony.active = false;
          this._ceremony.glow = 0;
          if (this.state.event === 'wonder') this.state.event = 'none';
          this._emitState();
        }
      }

      // 5. L2 <-> L3 0.55s Radial-Blur Dive Transition
      if (this._trans.active) {
        this._trans.elapsed += transDt;
        const tp = clamp(this._trans.elapsed / this._trans.duration, 0, 1);
        if (tp >= 1.0) {
          this._trans.active = false;
          this.state.layer = this._trans.to;
          this.state.zoom = 1.0;
          this.state.panX = 0;
          this.state.panY = 0;
          this.state.hoverId = 0;
          this.state.selectedId = 0;
          this.applyCameraTransform();
          this._emitState();
        }
      }

      // 6. Smooth parallax interpolation
      const pRate = dt > 0 ? Math.min(1, dt * 6.5) : 0;
      if (pRate > 0 && !rigidMode) {
        this.state.parallaxCur[0] = lerp(this.state.parallaxCur[0], this.state.parallaxTarget[0], pRate);
        this.state.parallaxCur[1] = lerp(this.state.parallaxCur[1], this.state.parallaxTarget[1], pRate);
      }

      // 7. Compute 6-Frame Sun Lighting + ToD Atmospheric Palette
      const tod = evalTodPalette(this.state.hour);
      const sun = compute6FrameSunWeights(this.state.hour, this.sunKeyframes);
      this._lastSun = sun;

      const renderL2 = this.state.layer === 'L2' || this._trans.active;
      const renderL3 = this.state.layer === 'L3' || this._trans.active;

      // Global L2 S0->S2 shadow mix factor
      let stageSum = 0;
      for (const z of this.zoneOrder) stageSum += (z.s2Progress + z.s1Progress * 0.45);
      const globalS2Mix = this.zoneOrder.length ? clamp(stageSum / this.zoneOrder.length, 0, 1) : 0;

      const tEnv = rigidMode ? this._frozenTime : (this._lockedAnimPhase != null ? this._lockedAnimPhase : this.elapsed);
      const tRig = this._lockedAnimPhase != null ? this._lockedAnimPhase : this.elapsed;

      const syncStageCommon = (u, isL3) => {
        u.uTime = tEnv;
        u.uShadowWeightsAm[0] = sun.weightsAm[0]; u.uShadowWeightsAm[1] = sun.weightsAm[1]; u.uShadowWeightsAm[2] = sun.weightsAm[2];
        u.uShadowWeightsPm[0] = sun.weightsPm[0]; u.uShadowWeightsPm[1] = sun.weightsPm[1]; u.uShadowWeightsPm[2] = sun.weightsPm[2];
        u.uShadowsEnabled = this.state.shadowsEnabled ? 1.0 : 0.0;
        u.uShadowStrength = sun.sunShadowStrength;
        u.uGlobalShadowMix = isL3 ? 0.0 : globalS2Mix;
        u.uShowObjectIdOverlay = this.state.objectIdOverlay ? 1.0 : 0.0;
        const isCurrent = (isL3 ? 'L3' : 'L2') === this.state.layer;
        u.uHoverId = isCurrent ? this.state.hoverId : 0;
        u.uSelectedId = isCurrent ? this.state.selectedId : 0;
        u.uSunDir[0] = sun.sunDir[0]; u.uSunDir[1] = sun.sunDir[1]; u.uSunDir[2] = sun.sunDir[2];
        u.uKeyTint[0] = tod.keyTint[0]; u.uKeyTint[1] = tod.keyTint[1]; u.uKeyTint[2] = tod.keyTint[2];
        u.uShadowTint[0] = tod.shadowTint[0]; u.uShadowTint[1] = tod.shadowTint[1]; u.uShadowTint[2] = tod.shadowTint[2];
        u.uRimColor[0] = tod.rimColor[0]; u.uRimColor[1] = tod.rimColor[1]; u.uRimColor[2] = tod.rimColor[2];
        u.uRimStrength = tod.rimStrength;
        u.uFogColor[0] = tod.fogColor[0]; u.uFogColor[1] = tod.fogColor[1]; u.uFogColor[2] = tod.fogColor[2];
        u.uFogStrength = tod.fogStrength;
        u.uNightFactor = tod.nightFactor;
        u.uCloudStrength = tod.cloudStrength;
        u.uRainFactor = this.wWeights.rain;
        u.uStormFactor = this.wWeights.storm;
        u.uSnowFactor = this.wWeights.snow;
        u.uAutumnFactor = this.wWeights.autumn;
        u.uRaidFactor = this.raidWeight;
        u.uLightningFlash = this._lightningFlash;
        u.uWonderGlow = this._ceremony.glow;
      };

      // Update L2
      if (renderL2) {
        if (this.dirtyComposite) this.rebuildCompositeBuffers();
        syncStageCommon(this.l2StageUniforms, false);
        this._syncLocalLightsForStage(false, tod, this.raidWeight);

        const px = this.state.parallaxCur[0];
        const py = this.state.parallaxCur[1];
        const pCfg = (this.manifest.l2 && this.manifest.l2.parallax) || {};
        const pSky = Number(pCfg.plane0 ?? 0.15);
        const pFar = Number(pCfg.plane1 ?? 0.42);
        const pFg = Number(pCfg.plane3 ?? 1.38);

        this.l2SkyUniforms.uTime = tEnv;
        this.l2SkyUniforms.uParallaxUv[0] = px * 0.012 * pSky;
        this.l2SkyUniforms.uParallaxUv[1] = py * 0.006 * pSky;
        this.l2SkyUniforms.uSkyZenith.set(tod.skyZenith);
        this.l2SkyUniforms.uSkyHorizon.set(tod.skyHorizon);
        this.l2SkyUniforms.uSunGlowCol.set(tod.sunGlow);
        this.l2SkyUniforms.uSunScreenPos.set(sun.sunScreenPos);
        this.l2SkyUniforms.uCloudLitCol.set(tod.cloudLit);
        this.l2SkyUniforms.uCloudShdCol.set(tod.cloudShd);
        this.l2SkyUniforms.uNightFactor = tod.nightFactor;
        this.l2SkyUniforms.uRainFactor = this.wWeights.rain;
        this.l2SkyUniforms.uStormFactor = this.wWeights.storm;
        this.l2SkyUniforms.uSnowFactor = this.wWeights.snow;
        this.l2SkyUniforms.uRaidFactor = this.raidWeight;
        this.l2SkyUniforms.uLightningFlash = this._lightningFlash;
        this.l2SkyUniforms.uBoltX = this._boltX;
        this.l2SkyUniforms.uBoltSeed = this._boltSeed % 997;

        this.l2Plane1Layer.position.set(-px * 18 * pFar, -py * 8 * pFar);
        this.l2FarUniforms.uKeyTint.set(tod.keyTint);
        this.l2FarUniforms.uFogColor.set(tod.fogColor);
        this.l2FarUniforms.uFogStrength = tod.fogStrength;
        this.l2FarUniforms.uNightFactor = tod.nightFactor;
        this.l2FarUniforms.uRainFactor = this.wWeights.rain;
        this.l2FarUniforms.uStormFactor = this.wWeights.storm;
        this.l2FarUniforms.uSnowFactor = this.wWeights.snow;
        this.l2FarUniforms.uRaidFactor = this.raidWeight;
        this.l2FarUniforms.uLightningFlash = this._lightningFlash;

        this.l2Plane3Layer.position.set(-px * 22 * pFg, -py * 10 * pFg);
        this.l2FgUniforms.uTime = tEnv;
        this.l2FgUniforms.uWind = this.state.wind;
        this.l2FgUniforms.uKeyTint.set(tod.keyTint);
        this.l2FgUniforms.uNightFactor = tod.nightFactor;
        this.l2FgUniforms.uRainFactor = this.wWeights.rain;
        this.l2FgUniforms.uStormFactor = this.wWeights.storm;
        this.l2FgUniforms.uSnowFactor = this.wWeights.snow;
        this.l2FgUniforms.uLightningFlash = this._lightningFlash;

        if (!rigidMode) {
          this._updateL2ZoneEffects(dt, tod, this.wWeights.storm, this.raidWeight);
        } else {
          this._pruneInactiveSparks();
        }
        this._updateActorsForLayer(false, tEnv, tod);
      }

      // Update L3
      if (renderL3) {
        syncStageCommon(this.l3StageUniforms, true);
        this._updateL3PropsAndReflect(tRig, tEnv, tod);
        this._syncLocalLightsForStage(true, tod, this.raidWeight);
        this._updateActorsForLayer(true, tEnv, tod);

        const px = this.state.parallaxCur[0];
        const py = this.state.parallaxCur[1];
        this.l3FgUniforms.uTime = tEnv;
        this.l3FgUniforms.uWind = this.state.wind;
        this.l3FgUniforms.uKeyTint.set(tod.keyTint);
        this.l3FgUniforms.uNightFactor = tod.nightFactor;
        this.l3FgUniforms.uRainFactor = this.wWeights.rain;
        this.l3FgUniforms.uStormFactor = this.wWeights.storm;
        this.l3FgUniforms.uSnowFactor = this.wWeights.snow;
        this.l3FgUniforms.uLightningFlash = this._lightningFlash;
        this.l3FgMesh.position.set(-px * 16, -py * 8);
      }

      if (!rigidMode) {
        this._updateWeatherParticles(dt, tod, renderL2, renderL3);
      }

      if (skipRender) return;

      // Render active scene(s) into HDR RenderTarget(s)
      if (this._trans.active) {
        const tp = clamp(this._trans.elapsed / this._trans.duration, 0, 1);
        const fromRoot = this._trans.from === 'L3' ? this.l3Root : this.l2Root;
        const toRoot = this._trans.to === 'L3' ? this.l3Root : this.l2Root;
        if (!this._trans.fromCaptured) {
          this.app.renderer.render(fromRoot, { renderTexture: this.sceneRT, clear: true });
          this._trans.fromCaptured = true;
        }
        this.app.renderer.render(toRoot, { renderTexture: this.transRT, clear: true });
        this.postUniforms.uTransMix = tp;
        this.postUniforms.uTransBlur = Math.sin(tp * Math.PI);
        this.postUniforms.uTransFocus[0] = this._trans.focusUV[0];
        this.postUniforms.uTransFocus[1] = this._trans.focusUV[1];
      } else {
        const activeRoot = this.state.layer === 'L3' ? this.l3Root : this.l2Root;
        this.app.renderer.render(activeRoot, { renderTexture: this.sceneRT, clear: true });
        this.postUniforms.uTransMix = 0.0;
        this.postUniforms.uTransBlur = 0.0;
      }

      // Warm HDR Bloom Pass (skip in rigidityTestMode so bloom never halo-bleeds outside ship bounds!)
      if (!rigidMode) {
        this.app.renderer.render(this.bloomExtractMesh, { renderTexture: this.bloomRT1, clear: true });
        this.bloomBlurUniforms.uTex = this.bloomRT1;
        this.bloomBlurUniforms.uDir[0] = 1.6 / this._bloomW;
        this.bloomBlurUniforms.uDir[1] = 0.0;
        this.app.renderer.render(this.bloomBlurMesh, { renderTexture: this.bloomRT2, clear: true });
        this.bloomBlurUniforms.uTex = this.bloomRT2;
        this.bloomBlurUniforms.uDir[0] = 0.0;
        this.bloomBlurUniforms.uDir[1] = 1.6 / this._bloomH;
        this.app.renderer.render(this.bloomBlurMesh, { renderTexture: this.bloomRT1, clear: true });
        this.postUniforms.uBloomStrength = 0.34;
      } else {
        this.postUniforms.uBloomStrength = 0.0;
      }

      // Sync post shader uniforms
      this.postUniforms.uZoom = this.state.zoom;
      this.postUniforms.uDofEnabled = (!rigidMode && this.state.dofEnabled) ? 1.0 : 0.0;
      this.postUniforms.uGrainEnabled = (!rigidMode && this.state.grainEnabled) ? 1.0 : 0.0;
    }

    // =========================================================================
    // 8. PUBLIC CONTROL, BENCHMARK & QA DIAGNOSTIC API
    // =========================================================================
    _emitState() {
      if (this.onStateChange) this.onStateChange(this.getState());
    }

    isReady() {
      return this._ready && !this._destroyed;
    }

    getZones() {
      return this.zoneOrder.map((z) => ({
        id: z.id,
        name: z.meta.name || z.id,
        stage1Name: z.meta.stage1Name || 'Stage 1',
        stage2Name: z.meta.stage2Name || 'Stage 2',
        stage: z.stage,
        isWonder: !!z.meta.isWonder,
        requiresZone: z.meta.requiresZone || null,
        requiresStage: z.meta.requiresStage != null ? Number(z.meta.requiresStage) : 2,
        suppressesRoofFireOfZone: z.meta.suppressesRoofFireOfZone || null,
      }));
    }

    getState() {
      const zoneStages = {};
      for (const z of this.zoneOrder) zoneStages[z.id] = z.stage;
      const is2k = this._isHd2kActive();
      const activeHover = this._lookupObjectInfo(this.state.hoverId);
      const activeSelected = this._lookupObjectInfo(this.state.selectedId);
      return {
        ready: this._ready,
        layer: this.state.layer,
        resMode: is2k ? 'hd2k' : 'sd756',
        renderResolution: is2k ? [this.hdW, this.hdH] : [this.W, this.H],
        logicalResolution: [this.W, this.H],
        hour: Number(this.state.hour.toFixed(3)),
        shadowsEnabled: this.state.shadowsEnabled,
        objectIdOverlay: this.state.objectIdOverlay,
        walkPathsOverlay: this.state.walkPathsOverlay,
        weather: this.state.weather,
        wind: Number(this.state.wind.toFixed(3)),
        event: this.state.event,
        reflectionEnabled: this.state.reflectionEnabled,
        reflectionScale: this.state.reflectionScale,
        dofEnabled: this.state.dofEnabled,
        grainEnabled: this.state.grainEnabled,
        zoom: Number(this.state.zoom.toFixed(3)),
        zoneStages,
        hoverId: this.state.hoverId,
        hoverInfo: activeHover,
        selectedId: this.state.selectedId,
        selectedInfo: activeSelected,
        lightningFlash: Number(this._lightningFlash.toFixed(4)),
        visibleSparks: this._sparks.filter((p) => p.sp && p.sp.visible).length,
        captureFreeze: this.state.captureFreeze,
        rigidityTestMode: this.state.rigidityTestMode,
        lockedAnimPhase: this._lockedAnimPhase,
        transitioning: this._trans.active,
        ceremonyActive: this._ceremony.active,
      };
    }

    getDiagnostics() {
      const gl = this.app && this.app.renderer ? this.app.renderer.gl : null;
      const activeRafLoops = (this.app && this.app.ticker && this.app.ticker.started && !this._destroyed) ? 1 : 0;
      const sharedStarted = !!(PIXI.Ticker && PIXI.Ticker.shared && PIXI.Ticker.shared.started);
      const systemStarted = !!(PIXI.Ticker && PIXI.Ticker.system && PIXI.Ticker.system.started);
      const reflectBytes = this._reflectRtW * this._reflectRtH * 4;
      const waterMaskBytes = this.W * this.H * 4;
      const sun = this._lastSun || compute6FrameSunWeights(this.state.hour, this.sunKeyframes);
      const is2k = this._isHd2kActive();

      return {
        ready: this._ready,
        activeRafLoops: activeRafLoops + (sharedStarted ? 1 : 0) + (systemStarted ? 1 : 0),
        appTickerStarted: activeRafLoops === 1,
        sharedTickerStarted: sharedStarted,
        systemTickerStarted: systemStarted,
        renderer: gl ? gl.getParameter(gl.VERSION) : 'none',
        layer: this.state.layer,
        resMode: is2k ? 'hd2k' : 'sd756',
        renderResolution: is2k ? [this.hdW, this.hdH] : [this.W, this.H],
        logicalResolution: [this.W, this.H],
        sun: {
          hour: Number(this.state.hour.toFixed(3)),
          shadowsEnabled: this.state.shadowsEnabled,
          activeKeyframes: sun.activeKeyframes,
          weightsAm: sun.weightsAm.map((v) => Number(v.toFixed(4))),
          weightsPm: sun.weightsPm.map((v) => Number(v.toFixed(4))),
          nonZeroChannels: [...sun.weightsAm, ...sun.weightsPm].filter((w) => w > 1e-6).length,
          weightSum: Number((sun.weightsAm[0] + sun.weightsAm[1] + sun.weightsAm[2] + sun.weightsPm[0] + sun.weightsPm[1] + sun.weightsPm[2]).toFixed(6)),
          azimuthDeg: Number(sun.azimuthDeg.toFixed(1)),
          elevationDeg: Number(sun.elevationDeg.toFixed(1)),
        },
        reflection: {
          enabled: this.state.reflectionEnabled,
          scale: this.state.reflectionScale,
          width: this._reflectRtW,
          height: this._reflectRtH,
          vram: {
            reflectRtMB: Number((reflectBytes / (1024 * 1024)).toFixed(3)),
            waterMaskMB: Number((waterMaskBytes / (1024 * 1024)).toFixed(3)),
            totalMB: Number(((reflectBytes + waterMaskBytes) / (1024 * 1024)).toFixed(3)),
          },
          overheadMedianMs: this._lastReflBench ? this._lastReflBench.overheadMedianMs : null,
        },
        shipRig: this._shipRig ? {
          shipBounds: { ...this._shipBounds },
          bobPx: Number(this._shipRig.lastBobPx.toFixed(3)),
          rollRad: Number(this._shipRig.lastRollRad.toFixed(5)),
          maxClothDispPx: this._shipRig.lastMaxClothDispPx,
          hasClothMesh: !!this._shipRig.cloth,
          hasPennantMesh: !!this._shipRig.pennant,
          rigidIsSprite: this._shipRig.rigidSprite instanceof PIXI.Sprite,
          clothIsSimpleMesh: !!(this._shipRig.cloth && this._shipRig.cloth.mesh instanceof PIXI.SimpleMesh),
          pennantIsSimpleMesh: !!(this._shipRig.pennant && this._shipRig.pennant.mesh instanceof PIXI.SimpleMesh),
        } : null,
        visibleSparks: this._sparks.filter((p) => p.sp && p.sp.visible).length,
        lightningFlash: Number(this._lightningFlash.toFixed(4)),
        actors: {
          l2Count: this._l2Actors.length,
          l3Count: this._l3Actors.length,
          active: (this.state.layer === 'L3' ? this._l3Actors : this._l2Actors).map((a) => ({
            id: a.id,
            role: a.role,
            visible: a.mesh.visible,
            paused: a.lastPaused,
            frame: a.lastFrame,
            px: a.lastSample ? [Number(a.lastSample.px[0].toFixed(1)), Number(a.lastSample.px[1].toFixed(1))] : null,
          })),
        },
        audio: this.soundscape && typeof this.soundscape.getState === 'function' ? this.soundscape.getState() : null,
      };
    }

    setCaptureFreeze(frozen) {
      this.state.captureFreeze = !!frozen;
      if (this.app && this.app.ticker) {
        if (this.state.captureFreeze) this.app.ticker.stop();
        else this.app.ticker.start();
      }
      this._emitState();
    }

    stepFrames(n = 15, dt = 0.05, skipRender = false) {
      const count = Math.max(1, Math.round(Number(n) || 1));
      const stepDt = Math.max(0, Number(dt) || 0.016);
      for (let i = 0; i < count; i++) {
        this.step(stepDt, skipRender ? true : (i < count - 1));
      }
      if (!skipRender && this.app) this.app.render();
    }

    renderNow() {
      this.step(0.0, false);
      if (this.app) this.app.render();
    }

    setResMode(mode) {
      const next = (mode === 'sd756') ? 'sd756' : 'hd2k';
      const target = (next === 'hd2k' && this.hasHd2k) ? 'hd2k' : 'sd756';
      if (this.state.resMode === target) return;
      this.state.resMode = target;
      this._syncResolutionTextures(false);
      this.dirtyComposite = true;
      this._emitState();
    }

    setLayer(layer, instant = false) {
      const next = String(layer || 'L2').toUpperCase() === 'L3' ? 'L3' : 'L2';
      if (this.soundscape) {
        try {
          this.soundscape.setLayer(next === 'L3' ? this._audioProfile.l3Layer : this._audioProfile.l2Layer);
        } catch (_) {}
      }
      if (this.state.layer === next && !this._trans.active) return true;
      const entry = this.manifest && this.manifest.l2 && this.manifest.l2.l3EntryZone;
      const focusUV = entry && entry.focusUV ? normalizeUV(entry.focusUV, 0.5, 0.65) : [0.5, 0.65];

      if (instant || this.state.captureFreeze) {
        this._trans.active = false;
        this.state.layer = next;
        this.state.zoom = 1.0;
        this.state.panX = 0;
        this.state.panY = 0;
        this.state.hoverId = 0;
        this.state.selectedId = 0;
        this.applyCameraTransform();
        this._drawWalkPathsOverlay();
        this._emitState();
        if (!this.state.captureFreeze) this.renderNow();
        return true;
      }

      this._trans = {
        active: true,
        from: this.state.layer,
        to: next,
        elapsed: 0,
        duration: 0.55,
        focusUV,
        fromCaptured: false,
      };
      this._emitState();
      return true;
    }

    setZoneStage(zoneId, stage, opts = {}) {
      const rec = this.zones.get(zoneId);
      if (!rec) return false;
      const target = clamp(Math.round(Number(stage) || 0), 0, 2);

      // Data-driven prerequisite enforcement (requiresZone / requiresStage)
      if (target > 0 && rec.meta.requiresZone) {
        const reqStage = rec.meta.requiresStage != null ? Number(rec.meta.requiresStage) : 2;
        const reqRec = this.zones.get(rec.meta.requiresZone);
        if (reqRec && reqRec.stage < reqStage) {
          if (opts.autoDeps === false) return false;
          this.setZoneStage(rec.meta.requiresZone, reqStage, { instant: !!opts.instant, _batch: true });
        }
      }

      // Data-driven reverse cascade if a prerequisite zone drops below required stage
      for (const dep of this.zoneOrder) {
        if (dep.meta.requiresZone === zoneId) {
          const reqStage = dep.meta.requiresStage != null ? Number(dep.meta.requiresStage) : 2;
          if (target < reqStage && dep.stage > 0) {
            this.setZoneStage(dep.id, 0, { instant: true, _batch: true });
          }
        }
      }

      const prev = rec.stage;
      rec.stage = target;
      const toS1 = (target === 1 && rec.stage1) ? 1.0 : 0.0;
      const toS2 = (target === 2 && rec.stage2) ? 1.0 : 0.0;

      if (opts.instant || this.state.captureFreeze || (prev === target && !rec.anim)) {
        rec.s1Progress = toS1;
        rec.s2Progress = toS2;
        rec.progress = Math.max(toS1, toS2);
        rec.anim = null;
      } else {
        rec.anim = {
          fromS1: rec.s1Progress,
          fromS2: rec.s2Progress,
          toS1,
          toS2,
          elapsed: 0,
          duration: target > prev ? 0.95 : 0.45,
        };
      }

      this._pruneInactiveSparks();
      this.dirtyComposite = true;
      if (!opts._batch) {
        this._emitState();
      }
      return true;
    }

    setAllStages(stage, opts = {}) {
      const target = clamp(Math.round(Number(stage) || 0), 0, 2);
      const dependent = this.zoneOrder.filter((z) => !!z.meta.requiresZone);
      const primary = this.zoneOrder.filter((z) => !z.meta.requiresZone);
      const batchOpts = Object.assign({}, opts, { _batch: true });

      if (target === 0) {
        for (const z of dependent) this.setZoneStage(z.id, 0, { instant: true, _batch: true });
        for (const z of primary) this.setZoneStage(z.id, 0, batchOpts);
      } else if (target === 1) {
        for (const z of dependent) this.setZoneStage(z.id, 0, { instant: true, _batch: true });
        for (const z of primary) this.setZoneStage(z.id, 1, batchOpts);
      } else {
        for (const z of primary) this.setZoneStage(z.id, 2, batchOpts);
        for (const z of dependent) this.setZoneStage(z.id, 2, batchOpts);
      }

      this._pruneInactiveSparks();
      this.dirtyComposite = true;
      this._emitState();
      return true;
    }

    setHour(hour) {
      const h = Number(hour);
      if (!isFinite(h)) return;
      this.state.hour = ((h % 24) + 24) % 24;
      this._emitState();
    }

    setShadowsEnabled(enabled) {
      this.state.shadowsEnabled = !!enabled;
      this._emitState();
    }

    setObjectIdOverlay(enabled) {
      this.state.objectIdOverlay = !!enabled;
      this._emitState();
    }

    setWalkPathsOverlay(enabled) {
      this.state.walkPathsOverlay = !!enabled;
      this._drawWalkPathsOverlay();
      this._emitState();
    }

    setWeather(weather, instant = false) {
      const w = String(weather || 'clear').toLowerCase();
      const allowed = Array.isArray(this.manifest && this.manifest.weathers)
        ? this.manifest.weathers
        : ['clear', 'rain', 'storm', 'snow', 'autumn'];
      const target = allowed.includes(w) ? w : 'clear';
      this.state.weather = target;
      if (instant || this.state.captureFreeze) {
        for (const k of ['clear', 'rain', 'storm', 'snow', 'autumn']) {
          this.wWeights[k] = k === target ? 1.0 : 0.0;
        }
      }
      if (this.soundscape) {
        try { this.soundscape.setWeather(target, !!instant); } catch (_) {}
      }
      this._emitState();
    }

    setWind(wind) {
      this.state.wind = clamp(Number(wind) || 0, 0, 1);
      this._emitState();
    }

    setEvent(ev, opts = {}) {
      const raw = String(ev || 'none').toLowerCase();
      let next = 'none';
      if (raw === 'raid' || raw === 'beacon') next = 'raid';
      else if (raw === 'festival' || raw === 'lanterns') next = 'festival';
      else if (raw === 'wonder') next = 'wonder';

      this.state.event = next;
      if (opts.instant || this.state.captureFreeze) {
        this.raidWeight = next === 'raid' ? 1.0 : 0.0;
        this.festivalWeight = next === 'festival' ? 1.0 : 0.0;
      }

      if (next === 'raid') {
        if (this.soundscape) { try { this.soundscape.playRaidHorn(); } catch (_) {} }
      } else if (next === 'wonder') {
        this._ceremony = { active: true, elapsed: 0, glow: 0.85 };
        if (this.soundscape) { try { this.soundscape.playWonderChime(); } catch (_) {} }
      } else {
        this._ceremony.active = false;
        this._ceremony.glow = 0;
      }

      this._emitState();
    }

    triggerLightning(strength = 1.0, boltX) {
      const s = clamp(Number(strength == null ? 1.0 : strength), 0.1, 1.0);
      this._lightningAge = 0.0;
      this._lightningPeak = s;
      this._lightningFlash = s;
      this._boltX = boltX != null ? clamp(Number(boltX), 0.18, 0.84) : (0.34 + Math.random() * 0.36);
      this._boltSeed = ((this._boltSeed * 1664525 + 1013904223) >>> 0) || 133742;
      this._lightningSegs = buildLightningTree(this._boltSeed, this.W, this.H, this._boltX);
      this._lightningTimer = 4.6 + Math.random() * 3.2;

      if (this.soundscape) {
        try {
          const distM = 310 + Math.random() * 440;
          this.soundscape.triggerLightning(distM);
        } catch (_) {}
      }
      this._emitState();
    }

    setReflectionEnabled(enabled) {
      this.state.reflectionEnabled = !!enabled;
      if (this.waterReflUniforms) this.waterReflUniforms.uEnabled = this.state.reflectionEnabled ? 1.0 : 0.0;
      this._emitState();
    }

    setReflectionScale(scale) {
      const clamped = clamp(Number(scale) || 0.75, 0.25, 1.0);
      const nw = Math.max(128, Math.round(this.W * clamped));
      const nh = Math.max(72, Math.round(this.H * clamped));
      this.state.reflectionScale = clamped;
      if (nw !== this._reflectRtW || nh !== this._reflectRtH) {
        this._reflectRtW = nw;
        this._reflectRtH = nh;
        const oldRT = this.reflectRT;
        this.reflectRT = PIXI.RenderTexture.create({
          width: nw, height: nh, resolution: 1,
          scaleMode: PIXI.SCALE_MODES.LINEAR, mipmap: PIXI.MIPMAP_MODES.OFF,
        });
        if (this.waterReflUniforms) this.waterReflUniforms.uReflectTex = this.reflectRT;
        if (oldRT) oldRT.destroy(true);
      }
      this._emitState();
    }

    runReflectionBenchmark(frames = 8) {
      const n = clamp(Math.round(Number(frames) || 8), 4, 60);
      const gl = this.app && this.app.renderer ? this.app.renderer.gl : null;
      const prevLayer = this.state.layer;
      const prevRefl = this.state.reflectionEnabled;
      const prevElapsed = this.elapsed;

      this.state.layer = 'L3';
      const syncPx = new Uint8Array(4);
      const syncGpu = () => {
        if (!gl) return;
        gl.finish();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
      };

      // Warmup 1 frame so shaders & FBO pipelines are hot before timing
      this.state.reflectionEnabled = true;
      this.elapsed = prevElapsed;
      this.step(0, false);
      this.app.render();
      syncGpu();

      const benchStart = performance.now();
      const maxBudgetMs = 3500;
      const minPairs = Math.min(n, 4);
      const offMs = [];
      const onMs = [];
      const deltas = [];
      for (let i = 0; i < n; i++) {
        if (i >= minPairs && (performance.now() - benchStart) >= maxBudgetMs) break;
        this.elapsed = prevElapsed + i * 0.033;

        this.state.reflectionEnabled = false;
        const t0 = performance.now();
        this.step(0, false);
        this.app.render();
        syncGpu();
        const dtOff = performance.now() - t0;

        this.state.reflectionEnabled = true;
        const t1 = performance.now();
        this.step(0, false);
        this.app.render();
        syncGpu();
        const dtOn = performance.now() - t1;

        offMs.push(dtOff);
        onMs.push(dtOn);
        deltas.push(dtOn - dtOff);
      }

      // Restore exact previous state
      this.state.layer = prevLayer;
      this.state.reflectionEnabled = prevRefl;
      this.elapsed = prevElapsed;
      this.step(0, false);
      this.app.render();

      const medianOf = (arr) => {
        const s = arr.slice().sort((a, b) => a - b);
        return s[Math.floor(s.length * 0.5)];
      };
      const avgOf = (arr) => arr.reduce((a, b) => a + b, 0) / Math.max(arr.length, 1);

      const reflectBytes = this._reflectRtW * this._reflectRtH * 4;
      const waterMaskBytes = this.W * this.H * 4;
      const result = {
        scale: this.state.reflectionScale,
        width: this._reflectRtW,
        height: this._reflectRtH,
        frames: offMs.length,
        vram: {
          reflectRtMB: Number((reflectBytes / (1024 * 1024)).toFixed(3)),
          waterMaskMB: Number((waterMaskBytes / (1024 * 1024)).toFixed(3)),
          totalMB: Number(((reflectBytes + waterMaskBytes) / (1024 * 1024)).toFixed(3)),
        },
        offMedianMs: Number(medianOf(offMs).toFixed(3)),
        onMedianMs: Number(medianOf(onMs).toFixed(3)),
        overheadMedianMs: Number(medianOf(deltas).toFixed(3)),
        overheadAvgMs: Number(avgOf(deltas).toFixed(3)),
      };
      this._lastReflBench = result;
      return result;
    }

    setDofEnabled(enabled) {
      this.state.dofEnabled = !!enabled;
      this._emitState();
    }

    setCameraZoom(zoom = 2.0, focusUV = [0.5, 0.5]) {
      const z = clamp(Number(zoom) || 1.0, 1.0, 2.6);
      const [fu, fv] = normalizeUV(focusUV, 0.5, 0.5);
      this.state.zoom = z;
      const sc = this.state.baseScale * z;
      this.state.panX = (0.5 - fu) * this.W * sc;
      this.state.panY = (0.5 - fv) * this.H * sc;
      this.applyCameraTransform();
    }

    resetCamera() {
      this.state.zoom = 1.0;
      this.state.panX = 0;
      this.state.panY = 0;
      this.state.parallaxTarget = [0, 0];
      this.state.parallaxCur = [0, 0];
      this.applyCameraTransform();
    }

    setAnimPhase(rad) {
      this._lockedAnimPhase = Number(rad) || 0.0;
      this._emitState();
    }

    clearAnimPhase() {
      this._lockedAnimPhase = null;
      this._emitState();
    }

    setRigidityTestMode(enabled) {
      const next = !!enabled;
      if (next && !this.state.rigidityTestMode) {
        this._frozenTime = this.elapsed;
        this.state.parallaxCur = [0, 0];
        this.state.parallaxTarget = [0, 0];
      }
      this.state.rigidityTestMode = next;
      this._emitState();
    }

    hoverCanvasUV(u, v) {
      const px = clamp(Math.floor((Number(u) || 0) * this.W), 0, this.W - 1);
      const py = clamp(Math.floor((Number(v) || 0) * this.H), 0, this.H - 1);
      const id = this._lookupObjectIdAt(px, py);
      this.state.hoverId = id;
      const info = this._lookupObjectInfo(id);
      if (this.onHotzoneHover) this.onHotzoneHover(id, info);
      this._emitState();
      if (!this.state.captureFreeze) this.renderNow();
      return { id, info };
    }

    clickCanvasUV(u, v) {
      const px = clamp(Math.floor((Number(u) || 0) * this.W), 0, this.W - 1);
      const py = clamp(Math.floor((Number(v) || 0) * this.H), 0, this.H - 1);
      const id = this._lookupObjectIdAt(px, py);
      this.state.selectedId = (id === 0 || id === this.state.selectedId) ? 0 : id;
      const info = this._lookupObjectInfo(this.state.selectedId);
      if (this.onHotzoneClick) this.onHotzoneClick(this.state.selectedId, info);
      this._emitState();
      if (!this.state.captureFreeze) this.renderNow();
      return { id: this.state.selectedId, info };
    }

    destroy() {
      if (this._destroyed) return;
      this._destroyed = true;
      this._ready = false;
      if (this._cleanupListeners) {
        this._cleanupListeners();
        this._cleanupListeners = null;
      }
      if (this.app && this._tickerFn) {
        this.app.ticker.remove(this._tickerFn);
        this._tickerFn = null;
      }
      const rts = [
        this.sceneRT, this.transRT, this.bloomRT1, this.bloomRT2,
        this.compAlbA, this.compAlbB, this.compDepA, this.compDepB,
        this.compNrmA, this.compNrmB, this.compEmiA, this.compEmiB,
        this.compShdA, this.compShdB, this.compCutA, this.compCutB,
        this.l3SkyFxRT, this.reflectRT,
      ];
      for (const rt of rts) {
        if (rt) { try { rt.destroy(true); } catch (_) {} }
      }
      if (this.app) {
        const gl = this.app.renderer && this.app.renderer.gl;
        if (this._gpuSync && gl && typeof gl.deleteSync === 'function') {
          try { gl.deleteSync(this._gpuSync); } catch (_) {}
          this._gpuSync = null;
        }
        try { this.app.destroy(true, { children: true, texture: true, baseTexture: true }); } catch (_) {}
        if (gl && typeof gl.getExtension === 'function') {
          const lc = gl.getExtension('WEBGL_lose_context');
          if (lc) { try { lc.loseContext(); } catch (_) {} }
        }
        this.app = null;
      }
    }
  }

  WB2CinemaEngine.VERSION = '2.0.0';
  WB2CinemaEngine.create = function create(containerEl, options) {
    const engine = new WB2CinemaEngine(containerEl, options);
    const readyPromise = engine.init().then(() => {
      engine.ready = Promise.resolve(engine);
      return engine;
    });
    engine.ready = readyPromise;
    readyPromise.ready = readyPromise;
    readyPromise.instance = engine;
    return readyPromise;
  };

  global.WB2CinemaEngine = WB2CinemaEngine;
})(typeof window !== 'undefined' ? window : globalThis);
