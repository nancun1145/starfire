/**
 * Experiment D3.3 · Post-Static T2 Classical Masonry Construction Reveal Adapter
 * Ported 1:1 from:
 *   exp/render-lab-t1-t5 @ 6076a9732e3e5227a8b30eeec51e8ff2930deb84
 *   exp_render_lab/modules/t2_construction_reveal.js (Mode A: CLASSICAL ONLY, uT2Style = 0.0)
 *
 * Strictly loaded ONLY AFTER D1 + D2 + D3.1-D3.2 static QA passes.
 * Keeps simulation zoneProgress (e.g. 0.72 at S2 entry) strictly separate from
 * one-shot view transition t01 in [0.0, 1.0].
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_D_T2_CLASSICAL = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const SOURCE_REF = {
    branch: 'exp/render-lab-t1-t5',
    commit: '6076a9732e3e5227a8b30eeec51e8ff2930deb84',
    file: 'exp_render_lab/modules/t2_construction_reveal.js',
    mode: 'CLASSICAL_ONLY (uT2Style = 0.0)',
    durationSec: 1.5
  };

  function fract(x) { return x - Math.floor(x); }
  function clamp(x, lo, hi) { return x < lo ? lo : (x > hi ? hi : x); }
  function mix(a, b, t) { return a + (b - a) * t; }
  function smoothstep(edge0, edge1, x) {
    const t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t);
  }

  // Exact GLSL_NOISE port from t2_construction_reveal.js:44-67
  function hash21(px, py) {
    let x = fract(px * 123.34);
    let y = fract(py * 456.21);
    const d = x * (x + 45.32) + y * (y + 45.32);
    x += d;
    y += d;
    return fract(x * y);
  }

  function vnoise(px, py) {
    const ix = Math.floor(px), iy = Math.floor(py);
    const fx = px - ix, fy = py - iy;
    const ux = fx * fx * (3.0 - 2.0 * fx);
    const uy = fy * fy * (3.0 - 2.0 * fy);
    const a = hash21(ix, iy);
    const b = hash21(ix + 1.0, iy);
    const c = hash21(ix, iy + 1.0);
    const d = hash21(ix + 1.0, iy + 1.0);
    return mix(mix(a, b, ux), mix(c, d, ux), uy);
  }

  function fbm2(px, py) {
    let v = 0.56 * vnoise(px, py);
    let nx = (0.80 * px - 0.60 * py) * 2.04 + 11.7;
    let ny = (0.60 * px + 0.80 * py) * 2.04 + 5.3;
    v += 0.29 * vnoise(nx, ny);
    const nx2 = (0.80 * nx - 0.60 * ny) * 2.06 + 3.1;
    const ny2 = (0.60 * nx + 0.80 * ny) * 2.06 + 17.9;
    v += 0.15 * vnoise(nx2, ny2);
    return v;
  }

  function unpackRG16(rByte, gByte) {
    return (rByte * 256.0 + gByte) / 65535.0;
  }

  /**
   * Exact port of evalT2ClassicalMask + Classical Mode A lighting/dust/sparks/sweep
   * from t2_construction_reveal.js:112-136 & 309-380.
   *
   * Returns exact pixel contribution for Albedo, Emissive, and Depth mask.
   * Guarantees BIT-CLEAN 0.0 at progress <= 0.001 and BIT-CLEAN 1.0 (0 effects) at progress >= 0.999!
   */
  function evalClassicalSample(u, v, zDepthNorm, zAlpha, progress, seed, uTime) {
    if (progress >= 0.999) {
      return {
        rMask: 1.0,
        edgeBand: 0.0,
        dustAlpha: 0.0,
        dustRgb: [0, 0, 0],
        sparkRgb: [0, 0, 0],
        sweepRgb: [0, 0, 0],
        emiSparkRgb: [0, 0, 0],
        emiSweepRgb: [0, 0, 0]
      };
    }
    if (progress <= 0.001) {
      return {
        rMask: 0.0,
        edgeBand: 0.0,
        dustAlpha: 0.0,
        dustRgb: [0, 0, 0],
        sparkRgb: [0, 0, 0],
        sweepRgb: [0, 0, 0],
        emiSparkRgb: [0, 0, 0],
        emiSweepRgb: [0, 0, 0]
      };
    }

    const riseY = clamp(1.0 - v, 0.0, 1.0);
    const courseRow = Math.floor(riseY * 26.0);
    const steppedY = courseRow / 26.0;
    const masonryY = mix(riseY, steppedY, 0.56);
    const depthRelief = clamp(1.0 - zDepthNorm, 0.0, 1.0);
    const brickCol = Math.floor(u * 34.0 + (courseRow % 2) * 0.5);
    const brickJitter = (hash21(brickCol, courseRow + seed * 13.7) - 0.5) * 0.038;
    const brushN = fbm2(u * 8.5 + seed * 7.3, v * 6.5 + seed * 3.1);
    const field = masonryY * 0.72 + depthRelief * 0.14 + brushN * 0.15 + brickJitter;
    const front = mix(-0.10, 1.18, progress);
    const distFront = field - front;
    const activeEnv = smoothstep(0.001, 0.075, progress) * smoothstep(0.999, 0.91, progress);
    const rMask = smoothstep(0.055, -0.045, distFront);

    // Rising masonry front band
    const edgeBand = Math.exp(-Math.pow(distFront / 0.062, 2.0)) * activeEnv;

    // Animated billowing limestone dust cloud along rising front
    const du = u * 11.5 + uTime * 0.28 + seed * 2.1;
    const dv = v * 9.2 + uTime * 0.58;
    const curlX = fbm2(du, dv) - 0.5;
    const curlY = fbm2(du + 5.2, dv + 1.7) - 0.5;
    const dustN = fbm2(du * 1.45 + curlX * 1.85, dv * 1.45 + curlY * 1.85);
    const dustBand = Math.exp(-Math.pow((distFront - 0.022) / 0.095, 2.0)) * activeEnv;
    const dustAlpha = clamp(dustBand * smoothstep(0.24, 0.78, dustN) * zAlpha * 0.72, 0.0, 0.76);
    const dustMul = 0.84 + 0.30 * dustN;
    const dustRgb = [0.88 * dustMul * 255, 0.76 * dustMul * 255, 0.58 * dustMul * 255];

    // Forge / chisel sparks along rising front
    const sgX = u * 78.0 + Math.sin(uTime * 3.4 + v * 18.0) * 0.65;
    const sgY = v * 56.0 + uTime * 11.2;
    const scX = Math.floor(sgX), scY = Math.floor(sgY);
    const sfX = sgX - scX - 0.5, sfY = sgY - scY - 0.5;
    const sTick = Math.floor(uTime * 14.0) * 0.13;
    const sRnd = hash21(scX + sTick + seed * 5.7, scY + seed * 9.1);
    const sSpark = (sRnd >= 0.82 ? 1.0 : 0.0) * Math.exp(-(sfX * sfX + sfY * sfY) * 24.0) * (0.65 + 0.35 * Math.sin(uTime * 28.0 + sRnd * 40.0));
    const sparkBand = Math.exp(-Math.pow(distFront / 0.036, 2.0)) * activeEnv * zAlpha;
    const sparkInt = sparkBand * (sSpark * 1.55 + edgeBand * 0.22);

    // Golden completion rim sweep (progress 0.78..0.99 -> exact 0 at >=0.999)
    let sweepGlow = 0.0;
    if (progress >= 0.78 && progress < 0.999) {
      const sweepPhase = clamp((progress - 0.78) / 0.21, 0.0, 1.0);
      const sweepEnv = Math.sin(sweepPhase * Math.PI) * smoothstep(0.999, 0.965, progress);
      const sweepPos = mix(-0.08, 1.08, sweepPhase);
      const sweepWave = Math.exp(-Math.pow((riseY - sweepPos) / 0.082, 2.0)) * sweepEnv * zAlpha * rMask;
      sweepGlow = sweepWave * 0.68;
    }

    return {
      rMask,
      edgeBand,
      dustAlpha,
      dustRgb,
      sparkRgb: [1.85 * sparkInt * 0.62 * 255, 0.96 * sparkInt * 0.62 * 255, 0.28 * sparkInt * 0.62 * 255],
      sweepRgb: [1.18 * sweepGlow * 0.44 * 255, 0.88 * sweepGlow * 0.44 * 255, 0.38 * sweepGlow * 0.44 * 255],
      emiSparkRgb: [1.0 * clamp(sparkInt * 0.95, 0, 1) * 255, 0.62 * clamp(sparkInt * 0.95, 0, 1) * 255, 0.18 * clamp(sparkInt * 0.95, 0, 1) * 255],
      emiSweepRgb: [1.0 * clamp(sweepGlow * 0.85, 0, 1) * 255, 0.76 * clamp(sweepGlow * 0.85, 0, 1) * 255, 0.24 * clamp(sweepGlow * 0.85, 0, 1) * 255]
    };
  }

  /**
   * Old S1 layer retirement weight during S1 -> S2 transition.
   * Ensures S1 is 100% present at t01=0.0, smoothly recedes as S2 grows, and is 0% (fully retired) at t01=1.0!
   */
  function evalOldLayerRetireAlpha(t01) {
    if (t01 <= 0.001) return 1.0;
    if (t01 >= 0.999) return 0.0;
    return 1.0 - smoothstep(0.45, 0.95, t01);
  }

  return {
    SOURCE_REF,
    unpackRG16,
    evalClassicalSample,
    evalOldLayerRetireAlpha
  };
});
