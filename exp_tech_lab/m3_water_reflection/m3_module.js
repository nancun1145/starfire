/*
 * Module 3 — GPU Real-Time Planar Water Reflection Pass
 * Isolated experiment on branch exp/tech-frontier-lab (strictly read-only Style E assets).
 *
 * 2-Pass WebGL2 Pipeline:
 *   Pass 1: Offscreen PIXI.RenderTexture (reflectRT) rendering vertically mirrored dynamic
 *           entities around their physical waterlines (live bobbing/billowing 4x8 SimpleMesh
 *           hero ship + pennant, sailing bronze galley, swinging pier lantern, flickering
 *           bridge brazier columns, floating sky lanterns, and branching sky lightning).
 *   Pass 2: Custom WebGL2 Water Reflection Composite Shader (WATER_REFLECTION_FRAG) with
 *           Valve Flowmap dual-phase advected ripple distortion, anisotropic horizontal
 *           water-ribbon sampling, Fresnel angle attenuation, Beer-Lambert emerald-teal
 *           absorption, and strict water_mask.r clipping (zero dock/masonry leakage).
 *
 * Exposes window.TechLabM3:
 *   - mount(target, options) -> Promise<M3Controller>
 *   - Convenience singleton forwarding methods:
 *     setReflectionEnabled(bool), setMood('noon'|'dusk'|'night'|'storm'), setWind(0..1),
 *     triggerLightning(intensity), setSkyLanterns(bool), setReflectionScale(0.5|1.0),
 *     setTime(t), setPlaying(bool), renderOnce(), benchmarkGpuMs(frames), getStats(), destroy()
 */
(function (global) {
  'use strict';

  const SCENE_W = 1344;
  const SCENE_H = 756;

  // Read-only asset geometry from props_meta.json & bronze_galley_8dir_4f.json
  const SHIP_META = {
    width: 413,
    height: 507,
    sceneRect: [834, 155, 413, 507],
    pivotLocalPx: [243.18, 445.0],
    pivotScenePx: [1077.18, 600.0],
    cols: 4,
    rows: 8,
    uCols: [0.00, 0.22, 0.42, 0.74, 1.00],
    vRows: [0.000, 0.145, 0.225, 0.305, 0.455, 0.585, 0.725, 0.875, 1.000],
    weightGrid: [
      [0.72, 0.86, 0.78, 0.88, 0.55],
      [0.88, 0.96, 0.86, 0.96, 0.68],
      [0.95, 1.00, 0.94, 1.00, 0.74],
      [0.64, 0.82, 0.68, 0.84, 0.42],
      [0.00, 0.22, 0.18, 0.26, 0.00],
      [0.00, 0.00, 0.00, 0.00, 0.00],
      [0.00, 0.00, 0.00, 0.00, 0.00],
      [0.00, 0.00, 0.00, 0.00, 0.00],
      [0.00, 0.00, 0.00, 0.00, 0.00]
    ],
    mastheadLocalPx: [173.5, 34.0]
  };

  const DOCK_META = { sceneRect: [810, 520, 200, 160] };
  const LANTERN_META = {
    sceneRect: [354, 358, 40, 58],
    pivotLocalPx: [20.2, 2.5],
    pivotScenePx: [374.2, 360.5]
  };

  // Exact bridge brazier centroids from base_emissive.webp + pier waterline bases
  const BRAZIERS = [
    { x: 499, y: 158, waterY: 416, spread: 36, depth: 132, phase: 0.0 },
    { x: 566, y: 142, waterY: 426, spread: 44, depth: 160, phase: 1.7 },
    { x: 881, y: 159, waterY: 408, spread: 40, depth: 148, phase: 3.1 }
  ];

  // Mood presets: atmospheric color grade, water absorption tint, reflection & emissive strengths
  const MOOD_PRESETS = {
    noon: {
      baseMul: [1.02, 1.01, 0.98],
      baseAdd: [0.00, 0.00, 0.00],
      spriteTint: 0xFFFFFF,
      reflTint: 0xF2FBF9,
      waterTint: [0.46, 0.80, 0.78],
      waterDeep: [0.08, 0.34, 0.36],
      reflAlpha: 0.86,
      emissiveMul: 0.58,
      sparkle: 0.14,
      skyFlash: [0.70, 0.85, 1.00]
    },
    dusk: {
      baseMul: [0.86, 0.66, 0.58],
      baseAdd: [0.045, 0.014, 0.022],
      spriteTint: 0xE2AE96,
      reflTint: 0xF5D2B5,
      waterTint: [0.54, 0.68, 0.68],
      waterDeep: [0.10, 0.24, 0.30],
      reflAlpha: 0.92,
      emissiveMul: 1.48,
      sparkle: 0.16,
      skyFlash: [0.85, 0.72, 0.95]
    },
    night: {
      baseMul: [0.25, 0.33, 0.50],
      baseAdd: [0.004, 0.012, 0.032],
      spriteTint: 0x485F89,
      reflTint: 0x82A6D4,
      waterTint: [0.28, 0.54, 0.66],
      waterDeep: [0.03, 0.12, 0.20],
      reflAlpha: 0.97,
      emissiveMul: 2.40,
      sparkle: 0.12,
      skyFlash: [0.55, 0.78, 1.00]
    },
    storm: {
      baseMul: [0.28, 0.36, 0.46],
      baseAdd: [0.006, 0.016, 0.028],
      spriteTint: 0x526A84,
      reflTint: 0x88B4CE,
      waterTint: [0.30, 0.58, 0.64],
      waterDeep: [0.04, 0.16, 0.22],
      reflAlpha: 0.98,
      emissiveMul: 2.20,
      sparkle: 0.19,
      skyFlash: [0.65, 0.86, 1.00]
    }
  };

  // Shared fullscreen quad vertex shader
  const QUAD_VERT = `
    precision highp float;
    attribute vec2 aVertexPosition;
    attribute vec2 aUvs;
    uniform mat3 translationMatrix;
    uniform mat3 projectionMatrix;
    varying vec2 vUv;
    void main() {
      vUv = aUvs;
      gl_Position = vec4((projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0)).xy, 0.0, 1.0);
    }
  `;

  // Single-pass Base Scene + Mood Grade + Flickering Base Emissive + Storm Sky Flash
  const BASE_MOOD_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uBaseTex;
    uniform sampler2D uEmissiveTex;
    uniform vec3 uBaseMul;
    uniform vec3 uBaseAdd;
    uniform float uEmissiveMul;
    uniform float uTime;
    uniform float uLightning;
    uniform vec3 uSkyFlash;

    void main() {
      vec4 baseCol = texture2D(uBaseTex, vUv);
      vec3 emCol = texture2D(uEmissiveTex, vUv).rgb;

      // Subtle atmospheric mood grade
      vec3 col = baseCol.rgb * uBaseMul + uBaseAdd;

      // Sky/upper canyon illumination flash when lightning fires
      float skyMask = smoothstep(0.68, 0.02, vUv.y);
      col += baseCol.rgb * uSkyFlash * (uLightning * 0.62 * skyMask);
      col += uSkyFlash * (uLightning * 0.14 * smoothstep(0.45, 0.0, vUv.y));

      // Animated fire flicker on bridge braziers & distant cottage windows
      float flicker = 0.88 + 0.12 * sin(uTime * 11.5 + vUv.x * 28.0)
                           + 0.06 * cos(uTime * 19.3 - vUv.y * 14.0);
      vec3 warmEm = emCol * vec3(1.18, 0.96, 0.72) * uEmissiveMul * flicker;
      col += warmEm;

      gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }
  `;

  // Exact matching mood shader for foreground dock occluder (eliminates ANY seam in Night/Storm!)
  const DOCK_MOOD_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uDockTex;
    uniform vec3 uBaseMul;
    uniform vec3 uBaseAdd;
    uniform float uLightning;
    uniform vec3 uSkyFlash;
    uniform vec4 uSceneRectUv;

    void main() {
      vec4 tex = texture2D(uDockTex, vUv);
      if (tex.a < 0.01) discard;
      // Un-premultiply before linear mood grade so alpha edges stay razor clean
      vec3 rgb = tex.rgb / max(tex.a, 0.001);
      float sceneY = mix(uSceneRectUv.y, uSceneRectUv.w, vUv.y);
      vec3 col = rgb * uBaseMul + uBaseAdd;
      float skyMask = smoothstep(0.68, 0.02, sceneY);
      col += rgb * uSkyFlash * (uLightning * 0.62 * skyMask);
      col = clamp(col, 0.0, 1.0);
      gl_FragColor = vec4(col * tex.a, tex.a);
    }
  `;

  // Pass 2: GPU Real-Time Planar Water Reflection Composite Shader
  // Valve Flowmap dual-phase advection + anisotropic ripple ribbons + Fresnel + Beer-Lambert + strict water_mask.r clip
  const WATER_REFLECTION_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uWaterMask;
    uniform sampler2D uReflectTex;
    uniform float uTime;
    uniform float uWind;
    uniform float uEnabled;
    uniform float uReflAlpha;
    uniform float uSparkle;
    uniform float uLightning;
    uniform vec3 uWaterTint;
    uniform vec3 uWaterDeep;
    uniform vec2 uTexelSize;

    // Fast procedural multi-directional anisotropic water wavelet gradient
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

    void main() {
      if (uEnabled < 0.5) discard;

      vec4 wm = texture2D(uWaterMask, vUv);
      // Strict water_mask.r clipping: NEVER leak onto wooden dock planks, bollards, stone quay, or bridge masonry!
      if (wm.r < 0.05) discard;
      float waterCov = smoothstep(0.08, 0.58, wm.r);

      // Decode Valve Flowmap velocity (encoded 0.5 + 0.5 * v in G/B channels)
      vec2 flow = (wm.gb - 0.5) * 2.0;

      // Dual-phase Valve flow advection (eliminates periodic sawtooth reset!)
      float flowSpeed = 0.26 + uWind * 0.22;
      float phase0 = fract(uTime * flowSpeed);
      float phase1 = fract(uTime * flowSpeed + 0.5);
      float blend = abs(2.0 * phase0 - 1.0);

      vec2 baseCoord = vUv * vec2(15.0, 42.0);
      vec2 uv0 = baseCoord - flow * (phase0 * 2.2);
      vec2 uv1 = baseCoord - flow * (phase1 * 2.2);

      vec2 rip0 = waterRippleGrad(uv0, uTime * 1.35, uWind);
      vec2 rip1 = waterRippleGrad(uv1, uTime * 1.35 + 1.9, uWind);
      vec2 ripple = mix(rip0, rip1, blend);

      // Painterly horizontal water-ribbon scanline breakups scaled by perspective & wind
      float persp = clamp(smoothstep(0.35, 0.98, vUv.y), 0.18, 1.0);
      float windScale = 0.62 + uWind * 1.05;
      float scanWave = sin(vUv.y * 215.0 - uTime * (3.6 + uWind * 3.0) + flow.x * 5.0 + ripple.x * 2.6);
      float fineWave = sin(vUv.y * 420.0 + uTime * (5.2 + uWind * 4.0) - vUv.x * 18.0);

      vec2 distort = vec2(
        (ripple.x * 0.0102 + scanWave * 0.0033 + fineWave * 0.0012) * windScale * (0.45 + 0.55 * persp),
        (ripple.y * 0.0040 + scanWave * 0.0010) * windScale * (0.40 + 0.60 * persp)
      );

      vec2 sampleUv = clamp(vUv + distort, vec2(0.002), vec2(0.998));

      // Anisotropic 3-tap horizontal liquid-ribbon sample for painterly water reflection blur
      float smearX = (0.0022 + 0.0030 * uWind) * (0.45 + 0.55 * persp);
      vec4 c0 = texture2D(uReflectTex, sampleUv);
      vec4 cL = texture2D(uReflectTex, clamp(sampleUv - vec2(smearX, 0.0), vec2(0.002), vec2(0.998)));
      vec4 cR = texture2D(uReflectTex, clamp(sampleUv + vec2(smearX, 0.0), vec2(0.002), vec2(0.998)));
      vec4 refl = c0 * 0.54 + (cL + cR) * 0.23;

      // Un-premultiply safely where alpha > 0 to evaluate clean reflectance vs HDR emissive glow
      float reflA = clamp(refl.a, 0.0, 1.0);
      vec3 reflRgb = reflA > 0.004 ? clamp(refl.rgb / max(reflA, 0.06), 0.0, 2.2) : vec3(0.0);

      // Detect emissive / HDR light sources (lanterns, braziers, lightning) vs diffuse hull/sail
      float lum = max(reflRgb.r, max(reflRgb.g, reflRgb.b));
      float emissiveMask = smoothstep(0.50, 0.98, lum);

      // Oblique Schlick-style Fresnel attenuation (crisp ship/galley silhouettes + gentle grazing boost)
      float viewCos = clamp((vUv.y - 0.34) / 0.66, 0.0, 1.0);
      float fresnel = mix(0.92, 0.72, pow(viewCos, 0.90));

      // Beer-Lambert emerald-teal river absorption: preserves rich timber/red-stripe & sail identity while harmonizing in emerald water!
      vec3 waterHarm = mix(vec3(1.0), uWaterTint, 0.44);
      vec3 diffuseTinted = reflRgb * waterHarm * 0.96 + uWaterDeep * 0.22 * reflA;
      // Distinct painterly horizontal wave-trough ripples slicing cleanly across reflected ship & galley
      float troughMod = 0.76 + 0.34 * (0.5 + 0.5 * scanWave);
      diffuseTinted *= troughMod;

      // Vivid firelight & electric lightning reflections sparkle across horizontal wave facets
      float facetShimmer = 0.78 + 0.48 * pow(0.5 + 0.5 * scanWave, 1.4);
      vec3 emissiveTinted = reflRgb * vec3(1.16, 1.08, 1.02) * facetShimmer;
      vec3 finalRefl = mix(diffuseTinted, emissiveTinted, emissiveMask);

      // Subtle animated wave-crest specular shimmer driven by Valve flowmap
      float crest = smoothstep(0.58, 0.96, ripple.x * 0.65 + scanWave * 0.45);
      vec3 crestCol = mix(uWaterTint * 1.45, vec3(0.82, 0.94, 1.0), 0.45 + 0.5 * uLightning);
      float crestAmt = crest * (uSparkle + uLightning * 0.32) * waterCov;

      // Final alpha: crisp ship/galley reflectance + radiant emissive light + subtle wave sparkle
      float objAlpha = reflA * uReflAlpha * mix(fresnel, 1.0, emissiveMask * 0.85);
      float outAlpha = clamp(max(objAlpha, crestAmt * 0.62) * waterCov, 0.0, 0.96);

      // Blend emissive boost cleanly so glowing fire, sky lanterns & lightning blaze over dark water
      vec3 outCol = finalRefl * objAlpha + crestCol * crestAmt;
      outCol += emissiveTinted * (emissiveMask * reflA * 0.28 * waterCov);

      vec3 straightRgb = outAlpha > 0.002 ? clamp(outCol / max(outAlpha, 0.08), 0.0, 1.75) : vec3(0.0);
      gl_FragColor = vec4(straightRgb * outAlpha, outAlpha);
    }
  `;

  function loadImageTexture(url) {
    return new Promise(function (resolve, reject) {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = function () {
        const tex = PIXI.Texture.from(img);
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
        resolve(tex);
      };
      img.onerror = function () {
        reject(new Error('Failed to load texture: ' + url));
      };
      img.src = url;
    });
  }

  // Procedural Bronze-Age woven silk masthead pennant texture (matches Module 2!)
  function createPennantTexture() {
    if (global.TechLabM2 && typeof global.TechLabM2.createPennantTexture === 'function') {
      return global.TechLabM2.createPennantTexture();
    }
    const W = 192;
    const H = 56;
    const canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d');
    ctx.beginPath();
    ctx.moveTo(4, 5);
    ctx.quadraticCurveTo(W * 0.45, 7, W - 4, 11);
    ctx.lineTo(W - 34, H * 0.5);
    ctx.lineTo(W - 4, H - 11);
    ctx.quadraticCurveTo(W * 0.45, H - 7, 4, H - 5);
    ctx.closePath();
    ctx.clip();
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0.0, '#7B1E19');
    grad.addColorStop(0.35, '#B63326');
    grad.addColorStop(1.0, '#6B1813');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#E5B454';
    ctx.fillRect(4, 9, W - 10, 3.2);
    ctx.fillRect(4, H - 12.2, W - 10, 3.2);
    const tex = PIXI.Texture.from(canvas);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  // Soft radial glow sprite texture for flames, sky lanterns & specular water columns
  function createRadialGlowTexture(size, stops) {
    const c = document.createElement('canvas');
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d');
    const r = size * 0.5;
    const g = ctx.createRadialGradient(r, r, 0, r, r, r);
    for (let i = 0; i < stops.length; i++) {
      g.addColorStop(stops[i][0], stops[i][1]);
    }
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, size, size);
    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  // Painted glowing floating sky/harbor lantern sprite texture
  function createSkyLanternTexture() {
    const W = 64;
    const H = 80;
    const c = document.createElement('canvas');
    c.width = W;
    c.height = H;
    const ctx = c.getContext('2d');

    // Outer luminous golden-amber halo
    const halo = ctx.createRadialGradient(W * 0.5, H * 0.52, 3, W * 0.5, H * 0.52, 31);
    halo.addColorStop(0.0, 'rgba(255, 240, 170, 0.96)');
    halo.addColorStop(0.38, 'rgba(255, 172, 54, 0.52)');
    halo.addColorStop(0.75, 'rgba(255, 110, 22, 0.16)');
    halo.addColorStop(1.0, 'rgba(255, 80, 10, 0.0)');
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, W, H);

    // Tapered silk/paper lantern body
    ctx.beginPath();
    ctx.moveTo(W * 0.5 - 9, 17);
    ctx.quadraticCurveTo(W * 0.5, 12, W * 0.5 + 9, 17);
    ctx.quadraticCurveTo(W * 0.5 + 13, 35, W * 0.5 + 8, 55);
    ctx.lineTo(W * 0.5 - 8, 55);
    ctx.quadraticCurveTo(W * 0.5 - 13, 35, W * 0.5 - 9, 17);
    ctx.closePath();

    const bodyGrad = ctx.createLinearGradient(0, 15, 0, 56);
    bodyGrad.addColorStop(0.0, '#FF9E30');
    bodyGrad.addColorStop(0.45, '#FFD976');
    bodyGrad.addColorStop(1.0, '#FFFDF0');
    ctx.fillStyle = bodyGrad;
    ctx.fill();

    // Inner incandescent candle core at base
    const core = ctx.createRadialGradient(W * 0.5, 48, 1, W * 0.5, 48, 11);
    core.addColorStop(0.0, 'rgba(255, 255, 250, 1.0)');
    core.addColorStop(0.55, 'rgba(255, 222, 125, 0.85)');
    core.addColorStop(1.0, 'rgba(255, 140, 30, 0.0)');
    ctx.fillStyle = core;
    ctx.fillRect(W * 0.5 - 12, 36, 24, 24);

    // Bronze top cap & bottom rim
    ctx.fillStyle = '#583016';
    ctx.fillRect(W * 0.5 - 7.5, 15, 15, 3);
    ctx.fillRect(W * 0.5 - 7, 54.5, 14, 2.6);

    const tex = PIXI.Texture.from(c);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  // Curved keel waterline function derived from props_meta.json keelCurveUv
  // Returns scene Y waterline for a given scene X along the hero moored ship
  function heroShipWaterlineY(sceneX, bobPx) {
    // Smooth piecewise linear fit to props_meta.json keelCurveUv:
    // (853, 533) -> (950, 602) -> (1055, 638) -> (1136, 651) -> (1176, 654) -> (1220, 646)
    let y;
    if (sceneX <= 950) {
      const k = Math.max(0, (sceneX - 853) / (950 - 853));
      y = 533 + k * (602 - 533);
    } else if (sceneX <= 1055) {
      const k = (sceneX - 950) / (1055 - 950);
      y = 602 + k * (638 - 602);
    } else if (sceneX <= 1136) {
      const k = (sceneX - 1055) / (1136 - 1055);
      y = 638 + k * (651 - 638);
    } else if (sceneX <= 1176) {
      const k = (sceneX - 1136) / (1176 - 1136);
      y = 651 + k * (654 - 651);
    } else {
      const k = Math.min(1, (sceneX - 1176) / 60);
      y = 654 - k * 8;
    }
    // Slight -3.5px tuck behind keel ensures zero gap seam at any bob/roll phase
    return y - 3.5 + bobPx * 0.15;
  }

  // Deterministic PRNG for branching sky lightning bolts
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Build jagged branching lightning polyline segments [{x0,y0,x1,y1,thick}]
  function buildLightningTree(seed) {
    const rng = mulberry32(seed);
    const segments = [];

    function subdivideBolt(x0, y0, x1, y1, depth, jitter, thick) {
      if (depth <= 0) {
        segments.push({ x0, y0, x1, y1, thick });
        return;
      }
      const mx = (x0 + x1) * 0.5 + (rng() - 0.5) * jitter;
      const my = (y0 + y1) * 0.5 + (rng() - 0.5) * jitter * 0.35;
      subdivideBolt(x0, y0, mx, my, depth - 1, jitter * 0.56, thick);
      subdivideBolt(mx, my, x1, y1, depth - 1, jitter * 0.56, thick);

      // Spawn forked branches from main trunk at upper/mid depths
      if (thick >= 0.72 && depth >= 2 && rng() < 0.76) {
        const dir = rng() < 0.5 ? -1 : 1;
        const bLenX = dir * (48 + rng() * 92);
        const bLenY = 46 + rng() * 88;
        subdivideBolt(mx, my, mx + bLenX, Math.min(295, my + bLenY), depth - 1, jitter * 0.48, thick * 0.54);
      }
    }

    // Primary dramatic canyon lightning bolt centered over the stone bridge valley -> reflects through central arch & foreground river
    subdivideBolt(678, 0, 712, 268, 4, 86, 1.0);
    // Bold eastern storm bolt over right harbor bay -> reflects brilliantly across open emerald river x=1000..1260!
    subdivideBolt(1075, 0, 1138, 248, 4, 76, 0.86);
    // Tertiary left fork over western canyon
    subdivideBolt(590, 22, 468, 185, 3, 48, 0.52);

    return segments;
  }

  function drawLightningSegments(gfx, segments, intensity, mirrorHorizonY, mirrorScaleY) {
    gfx.clear();
    if (intensity <= 0.005 || !segments.length) return;

    const passes = mirrorHorizonY != null
      ? [
          { wMul: 28.0, color: 0x54C8FF, alpha: 0.28 * intensity },
          { wMul: 11.5, color: 0xB8F0FF, alpha: 0.64 * intensity },
          { wMul: 4.0,  color: 0xFFFFFF, alpha: 1.00 * intensity }
        ]
      : [
          { wMul: 24.0, color: 0x74B8FF, alpha: 0.22 * intensity },
          { wMul: 9.5,  color: 0xBCE8FF, alpha: 0.58 * intensity },
          { wMul: 3.0,  color: 0xFFFFFF, alpha: 1.00 * intensity }
        ];

    for (let p = 0; p < passes.length; p++) {
      const pass = passes[p];
      for (let i = 0; i < segments.length; i++) {
        const s = segments[i];
        let y0 = s.y0;
        let y1 = s.y1;
        if (mirrorHorizonY != null) {
          y0 = mirrorHorizonY + (mirrorHorizonY - s.y0) * mirrorScaleY;
          y1 = mirrorHorizonY + (mirrorHorizonY - s.y1) * mirrorScaleY;
        }
        gfx.lineStyle(Math.max(1.0, pass.wMul * s.thick), pass.color, Math.min(1.0, pass.alpha * (0.68 + 0.32 * s.thick)));
        gfx.moveTo(s.x0, y0);
        gfx.lineTo(s.x1, y1);
      }
    }
  }

  function createFullscreenQuadGeometry() {
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', [0, 0, SCENE_W, 0, SCENE_W, SCENE_H, 0, SCENE_H], 2)
      .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
  }

  let activeInstance = null;

  async function mount(target, options) {
    const opts = Object.assign({
      assetsBase: '../../assets/scenes_e/bronze_land_cinema_exp',
      galleyUrl: '../../assets/scenes_e/bronze_land/bronze_galley_8dir_4f.webp',
      mood: 'dusk',
      wind: 0.45,
      reflectionEnabled: true,
      reflectionScale: 0.75, // configurable: 0.5 (672x378, 0.97MB), 0.75 (1008x567, 2.18MB), 1.0 (1344x756, 3.88MB)
      skyLanterns: true,
      lightning: 0.0,
      autoPlay: false,
      preserveDrawingBuffer: true
    }, options || {});

    const hostEl = typeof target === 'string' ? document.querySelector(target) : target;
    if (!hostEl) throw new Error('TechLabM3.mount: target container not found');

    const app = new PIXI.Application({
      width: SCENE_W,
      height: SCENE_H,
      antialias: true,
      backgroundColor: 0x091119,
      resolution: 1,
      autoStart: false,
      preserveDrawingBuffer: !!opts.preserveDrawingBuffer
    });

    hostEl.innerHTML = '';
    hostEl.appendChild(app.view);
    app.view.style.width = '100%';
    app.view.style.height = 'auto';
    app.view.style.display = 'block';

    const baseUrl = opts.assetsBase.replace(/\/$/, '');
    const [
      baseTex,
      waterMaskTex,
      baseEmissiveTex,
      shipTex,
      dockTex,
      lanternTex,
      lanternEmissiveTex,
      galleySheetTex
    ] = await Promise.all([
      loadImageTexture(baseUrl + '/l3_river_clean/base.webp'),
      loadImageTexture(baseUrl + '/l3_river_clean/water_mask.webp'),
      loadImageTexture(baseUrl + '/l3_river_clean/base_emissive.webp'),
      loadImageTexture(baseUrl + '/props/prop_l3_ship.webp'),
      loadImageTexture(baseUrl + '/props/prop_l3_dock_occluder.webp'),
      loadImageTexture(baseUrl + '/props/prop_l3_lantern.webp'),
      loadImageTexture(baseUrl + '/props/prop_l3_lantern_emissive.webp'),
      loadImageTexture(opts.galleyUrl)
    ]);

    const pennantTex = createPennantTexture();
    const warmGlowTex = createRadialGlowTexture(128, [
      [0.0, 'rgba(255, 248, 200, 1.0)'],
      [0.25, 'rgba(255, 195, 86, 0.85)'],
      [0.60, 'rgba(255, 122, 26, 0.35)'],
      [1.0, 'rgba(255, 70, 0, 0.0)']
    ]);
    const skyLanternTex = createSkyLanternTexture();

    // Slice bronze galley 8-dir x 4-frame spritesheet (128x128 frames)
    const galleyFrames = { E: [], SE: [], W: [] };
    const dirColMap = { E: 0, SE: 1, W: 4 };
    Object.keys(dirColMap).forEach(function (dir) {
      const col = dirColMap[dir];
      for (let row = 0; row < 4; row++) {
        galleyFrames[dir].push(new PIXI.Texture(
          galleySheetTex.baseTexture,
          new PIXI.Rectangle(col * 128, row * 128, 128, 128)
        ));
      }
    });

    // --- Pass 1 Offscreen Planar Reflection Target (reflectRT) ---
    let reflectionScale = Math.max(0.25, Math.min(1.0, Number(opts.reflectionScale) || 0.75));
    let rtW = Math.round(SCENE_W * reflectionScale);
    let rtH = Math.round(SCENE_H * reflectionScale);
    let reflectRT = PIXI.RenderTexture.create({
      width: rtW,
      height: rtH,
      scaleMode: PIXI.SCALE_MODES.LINEAR,
      resolution: 1
    });

    const reflectStage = new PIXI.Container();
    const reflectWorld = new PIXI.Container();
    reflectStage.addChild(reflectWorld);

    // --- Main Stage Layer 0: Base + Mood Grade + Base Emissive ---
    const baseQuadGeo = createFullscreenQuadGeometry();
    const baseShader = PIXI.Shader.from(QUAD_VERT, BASE_MOOD_FRAG, {
      uBaseTex: baseTex,
      uEmissiveTex: baseEmissiveTex,
      uBaseMul: new Float32Array(MOOD_PRESETS.dusk.baseMul),
      uBaseAdd: new Float32Array(MOOD_PRESETS.dusk.baseAdd),
      uEmissiveMul: MOOD_PRESETS.dusk.emissiveMul,
      uTime: 0.0,
      uLightning: 0.0,
      uSkyFlash: new Float32Array(MOOD_PRESETS.dusk.skyFlash)
    });
    const baseMesh = new PIXI.Mesh(baseQuadGeo, baseShader);
    app.stage.addChild(baseMesh);

    // --- Main Stage Layer 1: Pass 2 GPU Real-Time Water Reflection Composite ---
    const waterQuadGeo = createFullscreenQuadGeometry();
    const waterReflShader = PIXI.Shader.from(QUAD_VERT, WATER_REFLECTION_FRAG, {
      uWaterMask: waterMaskTex,
      uReflectTex: reflectRT,
      uTime: 0.0,
      uWind: opts.wind,
      uEnabled: opts.reflectionEnabled ? 1.0 : 0.0,
      uReflAlpha: MOOD_PRESETS.dusk.reflAlpha,
      uSparkle: MOOD_PRESETS.dusk.sparkle,
      uLightning: 0.0,
      uWaterTint: new Float32Array(MOOD_PRESETS.dusk.waterTint),
      uWaterDeep: new Float32Array(MOOD_PRESETS.dusk.waterDeep),
      uTexelSize: new Float32Array([1.0 / SCENE_W, 1.0 / SCENE_H])
    });
    const waterReflMesh = new PIXI.Mesh(waterQuadGeo, waterReflShader);
    app.stage.addChild(waterReflMesh);

    // --- Build Live Hero Ship 4x8 SimpleMesh + Mirrored Reflection SimpleMesh ---
    const cols = SHIP_META.cols;
    const rows = SHIP_META.rows;
    const numColsV = cols + 1; // 5
    const numRowsV = rows + 1; // 9
    const numVerts = numColsV * numRowsV; // 45
    const numTris = cols * rows * 2; // 64
    const pivotX = SHIP_META.pivotLocalPx[0];
    const pivotY = SHIP_META.pivotLocalPx[1];

    const shipRestVerts = new Float32Array(numVerts * 2);
    const shipCurVerts = new Float32Array(numVerts * 2);
    const shipReflVerts = new Float32Array(numVerts * 2);
    const shipUvs = new Float32Array(numVerts * 2);
    const shipWeights = new Float32Array(numVerts);
    const shipIndices = new Uint16Array(numTris * 3);

    for (let j = 0; j < numRowsV; j++) {
      const v = SHIP_META.vRows[j];
      for (let i = 0; i < numColsV; i++) {
        const u = SHIP_META.uCols[i];
        const idx = j * numColsV + i;
        shipRestVerts[idx * 2] = u * SHIP_META.width - pivotX;
        shipRestVerts[idx * 2 + 1] = v * SHIP_META.height - pivotY;
        shipUvs[idx * 2] = u;
        shipUvs[idx * 2 + 1] = v;
        shipWeights[idx] = SHIP_META.weightGrid[j][i];
      }
    }
    let ptr = 0;
    for (let j = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++) {
        const i00 = j * numColsV + i;
        const i10 = i00 + 1;
        const i01 = i00 + numColsV;
        const i11 = i01 + 1;
        shipIndices[ptr++] = i00;
        shipIndices[ptr++] = i10;
        shipIndices[ptr++] = i11;
        shipIndices[ptr++] = i00;
        shipIndices[ptr++] = i11;
        shipIndices[ptr++] = i01;
      }
    }

    const shipMesh = new PIXI.SimpleMesh(shipTex, shipCurVerts, shipUvs, shipIndices, PIXI.DRAW_MODES.TRIANGLES);
    shipMesh.autoUpdate = true;

    // Mirrored reflection mesh in scene space (exact per-vertex planar mirror across curved keel!)
    const shipReflMesh = new PIXI.SimpleMesh(shipTex, shipReflVerts, shipUvs, shipIndices, PIXI.DRAW_MODES.TRIANGLES);
    shipReflMesh.autoUpdate = true;

    // Companion masthead silk pennant (8x2 SimpleMesh) + its mirror reflection
    const pCols = 8;
    const pRows = 2;
    const pNumColsV = pCols + 1;
    const pNumRowsV = pRows + 1;
    const pVertsCount = pNumColsV * pNumRowsV;
    const pTrisCount = pCols * pRows * 2;
    const pCurVerts = new Float32Array(pVertsCount * 2);
    const pReflVerts = new Float32Array(pVertsCount * 2);
    const pUvs = new Float32Array(pVertsCount * 2);
    const pWeights = new Float32Array(pVertsCount);
    const pIndices = new Uint16Array(pTrisCount * 3);

    for (let j = 0; j < pNumRowsV; j++) {
      const v = j / pRows;
      for (let i = 0; i < pNumColsV; i++) {
        const u = i / pCols;
        const idx = j * pNumColsV + i;
        pUvs[idx * 2] = u;
        pUvs[idx * 2 + 1] = v;
        pWeights[idx] = Math.pow(u, 1.12);
      }
    }
    let pPtr = 0;
    for (let j = 0; j < pRows; j++) {
      for (let i = 0; i < pCols; i++) {
        const i00 = j * pNumColsV + i;
        const i10 = i00 + 1;
        const i01 = i00 + pNumColsV;
        const i11 = i01 + 1;
        pIndices[pPtr++] = i00;
        pIndices[pPtr++] = i10;
        pIndices[pPtr++] = i11;
        pIndices[pPtr++] = i00;
        pIndices[pPtr++] = i11;
        pIndices[pPtr++] = i01;
      }
    }

    const pennantMesh = new PIXI.SimpleMesh(pennantTex, pCurVerts, pUvs, pIndices, PIXI.DRAW_MODES.TRIANGLES);
    pennantMesh.autoUpdate = true;
    const pennantReflMesh = new PIXI.SimpleMesh(pennantTex, pReflVerts, pUvs, pIndices, PIXI.DRAW_MODES.TRIANGLES);
    pennantReflMesh.autoUpdate = true;

    // --- Sailing Bronze Galley (mid-river in front of central stone bridge arch) ---
    const galleySprite = new PIXI.Sprite(galleyFrames.E[0]);
    galleySprite.anchor.set(0.5, 0.76);
    const galleyScale = 0.88;
    galleySprite.scale.set(galleyScale, galleyScale);

    // Subtle stern lantern glow on sailing galley (shines warmly at dusk/night/storm!)
    const galleyGlow = new PIXI.Sprite(warmGlowTex);
    galleyGlow.anchor.set(0.5, 0.5);
    galleyGlow.blendMode = PIXI.BLEND_MODES.ADD;

    // Subtle animated bow wake V-ripple under galley
    const galleyWakeGfx = new PIXI.Graphics();

    // Sailing galley mirror reflection (Pass 1)
    const galleyReflSprite = new PIXI.Sprite(galleyFrames.E[0]);
    galleyReflSprite.anchor.set(0.5, 0.76);
    const galleyReflGlow = new PIXI.Sprite(warmGlowTex);
    galleyReflGlow.anchor.set(0.5, 0.5);
    galleyReflGlow.blendMode = PIXI.BLEND_MODES.ADD;

    // --- Bridge Brazier Dynamic Flame Sprites + Vertical Water Reflection Columns ---
    const brazierFlames = [];
    const brazierReflCols = [];
    for (let b = 0; b < BRAZIERS.length; b++) {
      const bz = BRAZIERS[b];
      const flame = new PIXI.Sprite(warmGlowTex);
      flame.anchor.set(0.5, 0.55);
      flame.position.set(bz.x, bz.y);
      flame.blendMode = PIXI.BLEND_MODES.ADD;
      brazierFlames.push(flame);

      // Primary shimmer column starting right beneath the bridge pier base in water
      const colMain = new PIXI.Sprite(warmGlowTex);
      colMain.anchor.set(0.5, 0.14);
      colMain.position.set(bz.x, bz.waterY);
      colMain.blendMode = PIXI.BLEND_MODES.ADD;

      // Secondary deeper river shimmer (especially visible in night/storm across foreground water)
      const colDeep = new PIXI.Sprite(warmGlowTex);
      colDeep.anchor.set(0.5, 0.25);
      colDeep.position.set(bz.x + (b === 2 ? 12 : 4), bz.waterY + 125);
      colDeep.blendMode = PIXI.BLEND_MODES.ADD;

      brazierReflCols.push({ main: colMain, deep: colDeep, meta: bz });
    }

    // --- Swinging Pier Lantern (main + reflection column) ---
    const lanternContainer = new PIXI.Container();
    lanternContainer.position.set(LANTERN_META.pivotScenePx[0], LANTERN_META.pivotScenePx[1]);

    const lanternSprite = new PIXI.Sprite(lanternTex);
    lanternSprite.position.set(-LANTERN_META.pivotLocalPx[0], -LANTERN_META.pivotLocalPx[1]);
    const lanternEmSprite = new PIXI.Sprite(lanternEmissiveTex);
    lanternEmSprite.position.set(-LANTERN_META.pivotLocalPx[0], -LANTERN_META.pivotLocalPx[1]);
    lanternEmSprite.blendMode = PIXI.BLEND_MODES.ADD;
    const lanternHalo = new PIXI.Sprite(warmGlowTex);
    lanternHalo.anchor.set(0.5, 0.5);
    lanternHalo.position.set(0, 34);
    lanternHalo.blendMode = PIXI.BLEND_MODES.ADD;

    lanternContainer.addChild(lanternHalo);
    lanternContainer.addChild(lanternSprite);
    lanternContainer.addChild(lanternEmSprite);

    const lanternReflGlow = new PIXI.Sprite(warmGlowTex);
    lanternReflGlow.anchor.set(0.5, 0.12);
    lanternReflGlow.blendMode = PIXI.BLEND_MODES.ADD;

    // --- Floating Sky / Harbor Lanterns positioned over OPEN RIVER CORRIDORS + Exact Mirrored Reflections ---
    const SKY_LANTERN_SPECS = [
      // Left bridge arch bay (x=390..465 -> open water y=360..480)
      { bx: 416, by: 268, sx: 10, sy: 8,  scale: 0.68, speed: 0.42, ph: 0.2, mirrorY: 365 },
      { bx: 454, by: 210, sx: 12, sy: 9,  scale: 0.76, speed: 0.36, ph: 1.1, mirrorY: 365 },
      // Central bridge arch river channel (x=605..805 -> wide open water y=355..520)
      { bx: 622, by: 224, sx: 14, sy: 9,  scale: 0.76, speed: 0.34, ph: 0.7, mirrorY: 356 },
      { bx: 682, by: 162, sx: 16, sy: 10, scale: 0.84, speed: 0.31, ph: 2.3, mirrorY: 352 },
      { bx: 742, by: 248, sx: 13, sy: 8,  scale: 0.72, speed: 0.45, ph: 3.0, mirrorY: 362 },
      { bx: 794, by: 196, sx: 15, sy: 10, scale: 0.78, speed: 0.38, ph: 4.1, mirrorY: 356 },
      // Eastern open harbor channel & foreground river (x=965..1295 -> huge open water y=420..750!)
      { bx: 988,  by: 215, sx: 15, sy: 10, scale: 0.78, speed: 0.37, ph: 5.0, mirrorY: 382 },
      { bx: 1046, by: 142, sx: 18, sy: 12, scale: 0.88, speed: 0.29, ph: 2.7, mirrorY: 388 },
      { bx: 1126, by: 186, sx: 16, sy: 10, scale: 0.80, speed: 0.38, ph: 0.5, mirrorY: 392 },
      { bx: 1212, by: 222, sx: 15, sy: 10, scale: 0.76, speed: 0.44, ph: 3.8, mirrorY: 396 },
      { bx: 1278, by: 158, sx: 14, sy: 10, scale: 0.74, speed: 0.35, ph: 1.4, mirrorY: 398 },
      // Low-skimming harbor river lanterns glowing right above the open eastern & central water!
      { bx: 1286, by: 468, sx: 10, sy: 5,  scale: 0.70, speed: 0.48, ph: 2.0, mirrorY: 506 },
      { bx: 1018, by: 432, sx: 9,  sy: 5,  scale: 0.64, speed: 0.44, ph: 4.6, mirrorY: 468 }
    ];

    const skyLanternMainLayer = new PIXI.Container();
    const skyLanternReflLayer = new PIXI.Container();
    const skyLanternPairs = [];
    for (let i = 0; i < SKY_LANTERN_SPECS.length; i++) {
      const sp = SKY_LANTERN_SPECS[i];
      const mainSp = new PIXI.Sprite(skyLanternTex);
      mainSp.anchor.set(0.5, 0.5);
      mainSp.scale.set(sp.scale);
      skyLanternMainLayer.addChild(mainSp);

      // Reflected sky lantern: warm elongated water-column shimmer
      const reflSp = new PIXI.Sprite(warmGlowTex);
      reflSp.anchor.set(0.5, 0.5);
      reflSp.blendMode = PIXI.BLEND_MODES.ADD;
      skyLanternReflLayer.addChild(reflSp);

      skyLanternPairs.push({ spec: sp, main: mainSp, refl: reflSp });
    }

    // --- Branching Sky Lightning (main sky + mirrored river reflection) ---
    const lightningMainGfx = new PIXI.Graphics();
    lightningMainGfx.blendMode = PIXI.BLEND_MODES.ADD;
    const lightningReflGfx = new PIXI.Graphics();
    lightningReflGfx.blendMode = PIXI.BLEND_MODES.ADD;

    // Assemble Pass 1 Reflection World (order: diffuse ships first, then additive fire/lanterns/lightning)
    reflectWorld.addChild(galleyReflSprite);
    reflectWorld.addChild(shipReflMesh);
    reflectWorld.addChild(pennantReflMesh);
    reflectWorld.addChild(galleyReflGlow);
    for (let b = 0; b < brazierReflCols.length; b++) {
      reflectWorld.addChild(brazierReflCols[b].main);
      reflectWorld.addChild(brazierReflCols[b].deep);
    }
    reflectWorld.addChild(lanternReflGlow);
    reflectWorld.addChild(skyLanternReflLayer);
    reflectWorld.addChild(lightningReflGfx);

    // Assemble Main Stage Foreground Layers (strictly above Pass 2 Water Reflection Layer!)
    const brazierMainLayer = new PIXI.Container();
    for (let b = 0; b < brazierFlames.length; b++) {
      brazierMainLayer.addChild(brazierFlames[b]);
    }
    app.stage.addChild(brazierMainLayer);
    app.stage.addChild(galleyWakeGfx);
    app.stage.addChild(galleySprite);
    app.stage.addChild(galleyGlow);

    const heroShipContainer = new PIXI.Container();
    heroShipContainer.position.set(SHIP_META.pivotScenePx[0], SHIP_META.pivotScenePx[1]);
    heroShipContainer.addChild(pennantMesh);
    heroShipContainer.addChild(shipMesh);
    app.stage.addChild(heroShipContainer);

    // Foreground wooden dock occluder shaded with exact DOCK_MOOD_FRAG matching base.webp (zero seam in Night/Storm!)
    const dx0 = DOCK_META.sceneRect[0];
    const dy0 = DOCK_META.sceneRect[1];
    const dw = DOCK_META.sceneRect[2];
    const dh = DOCK_META.sceneRect[3];
    const dockGeo = new PIXI.Geometry()
      .addAttribute('aVertexPosition', [dx0, dy0, dx0 + dw, dy0, dx0 + dw, dy0 + dh, dx0, dy0 + dh], 2)
      .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
    const dockShader = PIXI.Shader.from(QUAD_VERT, DOCK_MOOD_FRAG, {
      uDockTex: dockTex,
      uBaseMul: new Float32Array(MOOD_PRESETS.dusk.baseMul),
      uBaseAdd: new Float32Array(MOOD_PRESETS.dusk.baseAdd),
      uLightning: 0.0,
      uSkyFlash: new Float32Array(MOOD_PRESETS.dusk.skyFlash),
      uSceneRectUv: new Float32Array([dx0 / SCENE_W, dy0 / SCENE_H, (dx0 + dw) / SCENE_W, (dy0 + dh) / SCENE_H])
    });
    const dockMesh = new PIXI.Mesh(dockGeo, dockShader);
    app.stage.addChild(dockMesh);

    app.stage.addChild(lanternContainer);
    app.stage.addChild(skyLanternMainLayer);
    app.stage.addChild(lightningMainGfx);

    // --- State ---
    const state = {
      mood: MOOD_PRESETS[opts.mood] ? opts.mood : 'dusk',
      wind: Math.max(0, Math.min(1, Number(opts.wind) || 0)),
      reflectionEnabled: !!opts.reflectionEnabled,
      skyLanterns: !!opts.skyLanterns,
      lightning: Math.max(0, Math.min(1, Number(opts.lightning) || 0)),
      lightningSeed: 133742,
      lightningSegments: buildLightningTree(133742),
      time: 0.0,
      playing: !!opts.autoPlay,
      rafId: null,
      lastFrameTs: 0,
      destroyed: false
    };

    const gl = app.renderer.gl;
    const dbgExt = gl ? gl.getExtension('WEBGL_debug_renderer_info') : null;
    const gpuInfo = {
      webglVersion: gl ? gl.getParameter(gl.VERSION) : 'unknown',
      vendor: gl ? (dbgExt ? gl.getParameter(dbgExt.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR)) : 'unknown',
      renderer: gl ? (dbgExt ? gl.getParameter(dbgExt.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)) : 'unknown'
    };

    function applyMoodUniforms() {
      const m = MOOD_PRESETS[state.mood] || MOOD_PRESETS.dusk;
      baseShader.uniforms.uBaseMul[0] = m.baseMul[0];
      baseShader.uniforms.uBaseMul[1] = m.baseMul[1];
      baseShader.uniforms.uBaseMul[2] = m.baseMul[2];
      baseShader.uniforms.uBaseAdd[0] = m.baseAdd[0];
      baseShader.uniforms.uBaseAdd[1] = m.baseAdd[1];
      baseShader.uniforms.uBaseAdd[2] = m.baseAdd[2];
      baseShader.uniforms.uEmissiveMul = m.emissiveMul;
      baseShader.uniforms.uSkyFlash[0] = m.skyFlash[0];
      baseShader.uniforms.uSkyFlash[1] = m.skyFlash[1];
      baseShader.uniforms.uSkyFlash[2] = m.skyFlash[2];

      dockShader.uniforms.uBaseMul[0] = m.baseMul[0];
      dockShader.uniforms.uBaseMul[1] = m.baseMul[1];
      dockShader.uniforms.uBaseMul[2] = m.baseMul[2];
      dockShader.uniforms.uBaseAdd[0] = m.baseAdd[0];
      dockShader.uniforms.uBaseAdd[1] = m.baseAdd[1];
      dockShader.uniforms.uBaseAdd[2] = m.baseAdd[2];
      dockShader.uniforms.uLightning = state.lightning;
      dockShader.uniforms.uSkyFlash[0] = m.skyFlash[0];
      dockShader.uniforms.uSkyFlash[1] = m.skyFlash[1];
      dockShader.uniforms.uSkyFlash[2] = m.skyFlash[2];

      waterReflShader.uniforms.uWaterTint[0] = m.waterTint[0];
      waterReflShader.uniforms.uWaterTint[1] = m.waterTint[1];
      waterReflShader.uniforms.uWaterTint[2] = m.waterTint[2];
      waterReflShader.uniforms.uWaterDeep[0] = m.waterDeep[0];
      waterReflShader.uniforms.uWaterDeep[1] = m.waterDeep[1];
      waterReflShader.uniforms.uWaterDeep[2] = m.waterDeep[2];
      waterReflShader.uniforms.uReflAlpha = m.reflAlpha;
      waterReflShader.uniforms.uSparkle = m.sparkle;

      // Apply cohesive mood tint to sprites (brightened subtly during active lightning flash!)
      const flash = state.lightning * 0.45;
      function tintWithFlash(hex) {
        if (flash <= 0.005) return hex;
        const r = Math.min(255, Math.round(((hex >> 16) & 255) + flash * 165));
        const g = Math.min(255, Math.round(((hex >> 8) & 255) + flash * 195));
        const b = Math.min(255, Math.round((hex & 255) + flash * 235));
        return (r << 16) | (g << 8) | b;
      }

      const sprTint = tintWithFlash(m.spriteTint);
      const rflTint = tintWithFlash(m.reflTint);
      shipMesh.tint = sprTint;
      pennantMesh.tint = sprTint;
      galleySprite.tint = sprTint;
      lanternSprite.tint = sprTint;

      shipReflMesh.tint = rflTint;
      pennantReflMesh.tint = rflTint;
      galleyReflSprite.tint = rflTint;
    }

    function updateSceneAndReflectPass() {
      const t = state.time;
      const wind = state.wind;
      const m = MOOD_PRESETS[state.mood] || MOOD_PRESETS.dusk;
      const isDark = (state.mood === 'night' || state.mood === 'storm');
      const isDusk = (state.mood === 'dusk');

      applyMoodUniforms();
      baseShader.uniforms.uTime = t;
      baseShader.uniforms.uLightning = state.lightning;
      waterReflShader.uniforms.uTime = t;
      waterReflShader.uniforms.uWind = wind;
      waterReflShader.uniforms.uEnabled = state.reflectionEnabled ? 1.0 : 0.0;
      waterReflShader.uniforms.uLightning = state.lightning;

      // 1. Update Hero Ship 4x8 SimpleMesh + Mirrored Planar Reflection Mesh
      const bobAmp = 1.8 + wind * 1.7;
      const rollAmp = 0.45 + wind * 0.65;
      const bobPx = Math.sin(t * 1.35 + 0.8) * bobAmp + Math.sin(t * 2.45 + 0.2) * (0.35 * wind);
      const rollRad = ((Math.sin(t * 1.05 + 0.35) * rollAmp + Math.cos(t * 2.1) * (0.14 * wind)) * Math.PI) / 180.0;
      const cosR = Math.cos(rollRad);
      const sinR = Math.sin(rollRad);
      const shipPivotX = SHIP_META.pivotScenePx[0];
      const shipPivotY = SHIP_META.pivotScenePx[1] + bobPx;

      heroShipContainer.position.set(shipPivotX, shipPivotY);
      heroShipContainer.rotation = rollRad;

      const omega1 = 3.2 + wind * 2.1878;
      const omega2 = 6.2 + wind * 4.55;
      const omega3 = 10.4 + wind * 6.2;
      const gust = 0.80 + 0.20 * Math.sin(t * 1.2 + 0.4);
      const kShipMirror = 0.72; // crisp oblique perspective vertical foreshortening for moored ship reflection

      const verts = shipMesh.vertices;
      const rVerts = shipReflMesh.vertices;
      for (let j = 0; j < numRowsV; j++) {
        const v = SHIP_META.vRows[j];
        for (let i = 0; i < numColsV; i++) {
          const u = SHIP_META.uCols[i];
          const idx = j * numColsV + i;
          const rx = shipRestVerts[idx * 2];
          const ry = shipRestVerts[idx * 2 + 1];
          const w = shipWeights[idx];
          let dx = 0;
          let dy = 0;
          if (w > 0.0 && wind > 0.0001) {
            const ph1 = t * omega1 - u * 5.8 + v * 3.4;
            const ph2 = t * omega2 - u * 11.4 - v * 4.6;
            const ph3 = t * omega3 + u * 14.5 + v * 8.2;
            dx = wind * wind * 6.5 * w + (Math.sin(ph1) * 9.2 + Math.sin(ph2) * 3.6 + Math.sin(ph3) * 1.3) * wind * gust * w;
            dy = (Math.cos(ph1 * 0.94 + 0.5) * 6.4 + Math.sin(ph2 + 1.0) * 2.6 + Math.cos(ph3) * 0.95) * wind * gust * w;
          }
          const lx = rx + dx;
          const ly = ry + dy;
          verts[idx * 2] = lx;
          verts[idx * 2 + 1] = ly;

          // Transform vertex to scene world coordinates, then mirror across curved ship keel waterline!
          const wx = shipPivotX + lx * cosR - ly * sinR;
          const wy = shipPivotY + lx * sinR + ly * cosR;
          const yWater = heroShipWaterlineY(wx, bobPx);
          const distAbove = yWater - wy;
          const mirY = distAbove >= 0
            ? yWater + distAbove * kShipMirror
            : yWater + distAbove * 0.25;

          rVerts[idx * 2] = wx;
          rVerts[idx * 2 + 1] = mirY;
        }
      }
      shipMesh.geometry.getBuffer('aVertexPosition').update();
      shipReflMesh.geometry.getBuffer('aVertexPosition').update();

      // Update Hero Ship Masthead Pennant + Mirrored Reflection Pennant
      const mastV0 = 0 * numColsV + 2;
      const mastV1 = 1 * numColsV + 2;
      const mastFrac = (SHIP_META.mastheadLocalPx[1] / SHIP_META.height) / SHIP_META.vRows[1];
      const mastDispX = (verts[mastV0 * 2] - shipRestVerts[mastV0 * 2]) * (1 - mastFrac) +
                        (verts[mastV1 * 2] - shipRestVerts[mastV1 * 2]) * mastFrac;
      const mastDispY = (verts[mastV0 * 2 + 1] - shipRestVerts[mastV0 * 2 + 1]) * (1 - mastFrac) +
                        (verts[mastV1 * 2 + 1] - shipRestVerts[mastV1 * 2 + 1]) * mastFrac;
      const pinX = (SHIP_META.mastheadLocalPx[0] - pivotX) + mastDispX;
      const pinY = (SHIP_META.mastheadLocalPx[1] - pivotY) + mastDispY;

      const pVerts = pennantMesh.vertices;
      const prVerts = pennantReflMesh.vertices;
      const pLen = 122;
      const pH = 34;
      const pScaleX = 0.64 + 0.36 * wind;
      for (let j = 0; j < pNumRowsV; j++) {
        const v = j / pRows;
        for (let i = 0; i < pNumColsV; i++) {
          const u = i / pCols;
          const idx = j * pNumColsV + i;
          const pw = pWeights[idx];
          const droopY = (1.0 - wind) * 26.0 * Math.pow(u, 1.35);
          const pPh1 = t * omega1 - u * 7.2 + v * 1.4;
          const pPh2 = t * (omega2 * 1.15) - u * 14.5 - v * 2.3;
          const flutterY = (Math.sin(pPh1) * 11.5 + Math.sin(pPh2) * 4.4) * wind * pw;
          const flutterX = (Math.cos(pPh1) * 3.4 - Math.abs(Math.sin(pPh1)) * 4.2) * wind * pw;
          const lx = pinX + u * pLen * pScaleX + flutterX;
          const ly = pinY + (v - 0.5) * pH * (1.0 - 0.22 * u) + droopY - wind * 4.5 * pw + flutterY;
          pVerts[idx * 2] = lx;
          pVerts[idx * 2 + 1] = ly;

          const wx = shipPivotX + lx * cosR - ly * sinR;
          const wy = shipPivotY + lx * sinR + ly * cosR;
          const yWater = heroShipWaterlineY(wx, bobPx);
          prVerts[idx * 2] = wx;
          prVerts[idx * 2 + 1] = yWater + Math.max(0, yWater - wy) * kShipMirror;
        }
      }
      pennantMesh.geometry.getBuffer('aVertexPosition').update();
      pennantReflMesh.geometry.getBuffer('aVertexPosition').update();

      // 2. Update Sailing Bronze Galley gliding smoothly in front of the central bridge arch
      // Smooth oscillation along open river channel x in [615..785], y ~ 456
      const gCycle = t * 0.24;
      const gx = 700 + Math.sin(gCycle) * 82;
      const gDir = Math.cos(gCycle) >= 0 ? 'E' : 'W';
      const gBob = Math.sin(t * 2.1 + 0.5) * 2.2;
      const gy = 456 + Math.cos(gCycle * 2.0) * 4.0 + gBob;
      const gFrameIdx = Math.floor(Math.abs(t * 5.2)) % 4;
      const gTex = galleyFrames[gDir][gFrameIdx];

      galleySprite.texture = gTex;
      galleySprite.position.set(gx, gy);
      galleySprite.rotation = Math.sin(t * 1.7) * (0.015 + 0.016 * wind);

      // Galley stern lantern glow (brighter at dusk/night/storm)
      const gLanternOffX = gDir === 'E' ? -30 : 30;
      const gGlowAlpha = isDark ? 0.92 : (isDusk ? 0.65 : 0.22);
      galleyGlow.position.set(gx + gLanternOffX, gy - 26);
      galleyGlow.scale.set(0.36 + 0.04 * Math.sin(t * 9.5));
      galleyGlow.alpha = gGlowAlpha;

      // Subtle animated bow wake V-ripple under galley
      galleyWakeGfx.clear();
      const bowX = gx + (gDir === 'E' ? 40 : -40);
      const wakeDir = gDir === 'E' ? -1 : 1;
      const wakeAlpha = isDark ? 0.20 : 0.34;
      for (let k = 0; k < 2; k++) {
        const wOff = ((t * 18 + k * 14) % 28);
        galleyWakeGfx.lineStyle(1.6, 0xDDF8F6, wakeAlpha * (1.0 - wOff / 28));
        galleyWakeGfx.moveTo(bowX + wakeDir * wOff, gy + 4);
        galleyWakeGfx.lineTo(bowX + wakeDir * (wOff + 34), gy + 11 + k * 3);
        galleyWakeGfx.moveTo(bowX + wakeDir * wOff, gy + 4);
        galleyWakeGfx.lineTo(bowX + wakeDir * (wOff + 30), gy - 2 - k * 2);
      }

      // Galley planar reflection (Pass 1) cleanly mirroring beneath its waterline!
      const gWaterY = gy + 6.0;
      galleyReflSprite.texture = gTex;
      galleyReflSprite.position.set(gx, gWaterY);
      galleyReflSprite.scale.set(galleyScale, -galleyScale * 0.84);
      galleyReflSprite.rotation = -galleySprite.rotation;

      galleyReflGlow.position.set(gx + gLanternOffX, gWaterY + 26 * 0.84 + 14);
      galleyReflGlow.scale.set(0.42, 0.95);
      galleyReflGlow.alpha = gGlowAlpha * 1.1;

      // 3. Update Swinging Pier Lantern + Mirrored Golden Reflection Column
      const swayAmp = 4.5 + wind * 6.5; // deg
      const lanternAngle = ((Math.sin(t * 1.85 + 1.2) * swayAmp + Math.sin(t * 3.7) * (1.2 * wind)) * Math.PI) / 180.0;
      lanternContainer.rotation = lanternAngle;
      const lFlick = 0.88 + 0.12 * Math.sin(t * 12.8 + 0.9);
      const lEmAlpha = Math.min(1.0, (isDark ? 1.0 : (isDusk ? 0.85 : 0.42)) * lFlick);
      lanternEmSprite.alpha = lEmAlpha;
      lanternHalo.alpha = (isDark ? 0.86 : (isDusk ? 0.56 : 0.20)) * lFlick;
      lanternHalo.scale.set((isDark ? 1.15 : 0.82) * (0.95 + 0.08 * lFlick));

      // Reflected lantern fire shimmer in adjacent open river water (x ~ 378..405, y ~ 410..480)
      const tipOffX = -Math.sin(lanternAngle) * 44;
      lanternReflGlow.position.set(LANTERN_META.pivotScenePx[0] + tipOffX + 12, 412);
      lanternReflGlow.scale.set(0.58 + 0.08 * wind, 1.35 + 0.25 * wind);
      lanternReflGlow.alpha = (isDark ? 1.0 : (isDusk ? 0.78 : 0.30)) * lFlick;

      // 4. Update 3 Flickering Bridge Braziers + Mirrored River Shimmer Columns
      for (let b = 0; b < BRAZIERS.length; b++) {
        const bz = BRAZIERS[b];
        const flk = 0.84 + 0.16 * Math.sin(t * 10.4 + bz.phase) + 0.07 * Math.cos(t * 18.2 + bz.phase * 1.7);
        const fSprite = brazierFlames[b];
        fSprite.alpha = (isDark ? 0.78 : (isDusk ? 0.56 : 0.24)) * flk;
        fSprite.scale.set((0.46 + 0.08 * flk) * (1.0 + 0.18 * wind), 0.56 + 0.10 * flk);
        fSprite.position.set(bz.x + wind * 4.0 * Math.sin(t * 7.5 + bz.phase), bz.y - 4);

        const rCol = brazierReflCols[b];
        const colIntensity = (isDark ? 0.96 : (isDusk ? 0.76 : 0.34)) * flk;
        rCol.main.position.set(bz.x + Math.sin(t * 4.5 + bz.phase) * 3.0, bz.waterY);
        rCol.main.scale.set((bz.spread / 64.0) * (1.0 + 0.30 * wind), (bz.depth / 64.0) * (0.95 + 0.12 * flk));
        rCol.main.alpha = colIntensity;

        // Deeper river fire ribbon (especially evocative in night/storm!)
        rCol.deep.position.set(bz.x + 8 + Math.sin(t * 3.1 + bz.phase) * 5.0, bz.waterY + 130);
        rCol.deep.scale.set((bz.spread / 46.0) * (1.15 + 0.35 * wind), 1.95);
        rCol.deep.alpha = colIntensity * (isDark ? 0.58 : (isDusk ? 0.34 : 0.10));
      }

      // 5. Update Floating Sky / Harbor Lanterns + Exact Planar Water Reflections
      skyLanternMainLayer.visible = state.skyLanterns;
      skyLanternReflLayer.visible = state.skyLanterns;
      if (state.skyLanterns) {
        const slAlpha = isDark ? 1.0 : (isDusk ? 0.94 : 0.45);
        for (let i = 0; i < skyLanternPairs.length; i++) {
          const item = skyLanternPairs[i];
          const sp = item.spec;
          const lx = sp.bx + Math.sin(t * sp.speed + sp.ph) * sp.sx + wind * 10.0 * Math.sin(t * 0.4 + sp.ph);
          const ly = sp.by + Math.cos(t * sp.speed * 0.85 + sp.ph * 1.3) * sp.sy;
          const flk = 0.88 + 0.12 * Math.sin(t * 8.4 + sp.ph * 2.1);

          item.main.position.set(lx, ly);
          item.main.alpha = slAlpha * flk;

          // Planar mirror reflection across local open-water river horizon -> vivid golden reflection ribbon!
          const ry = sp.mirrorY + (sp.mirrorY - ly) * 0.88;
          item.refl.position.set(lx, ry);
          item.refl.scale.set(sp.scale * (0.56 + 0.14 * wind), sp.scale * (1.42 + 0.28 * wind));
          item.refl.alpha = slAlpha * flk * (isDark ? 0.96 : (isDusk ? 0.78 : 0.28));
        }
      }

      // 6. Update Branching Sky Lightning + Exact Planar Mirror River Reflection
      drawLightningSegments(lightningMainGfx, state.lightningSegments, state.lightning, null, 1.0);
      drawLightningSegments(lightningReflGfx, state.lightningSegments, state.lightning * 1.25, 368, 1.04);

      // 7. Execute Pass 1: Render Reflection World into Offscreen reflectRT
      if (state.reflectionEnabled) {
        reflectStage.scale.set(reflectionScale, reflectionScale);
        app.renderer.render(reflectStage, { renderTexture: reflectRT, clear: true });
      }
    }

    function renderOnce() {
      if (state.destroyed) return;
      updateSceneAndReflectPass();
      app.renderer.render(app.stage);
    }

    function setReflectionScale(newScale) {
      const clamped = Math.max(0.25, Math.min(1.0, Number(newScale) || 0.75));
      const newW = Math.round(SCENE_W * clamped);
      const newH = Math.round(SCENE_H * clamped);
      if (newW !== rtW || newH !== rtH) {
        reflectionScale = clamped;
        rtW = newW;
        rtH = newH;
        const oldRT = reflectRT;
        reflectRT = PIXI.RenderTexture.create({
          width: rtW,
          height: rtH,
          scaleMode: PIXI.SCALE_MODES.LINEAR,
          resolution: 1
        });
        waterReflShader.uniforms.uReflectTex = reflectRT;
        oldRT.destroy(true);
      }
      renderOnce();
    }

    function computeVramBytes() {
      const reflectRtColorBytes = rtW * rtH * 4; // RGBA8 offscreen target
      const waterMaskBytes = SCENE_W * SCENE_H * 4; // RGBA8 flowmap + coverage mask
      const baseTexBytes = SCENE_W * SCENE_H * 4;
      const baseEmBytes = SCENE_W * SCENE_H * 4;
      const shipBytes = SHIP_META.width * SHIP_META.height * 4;
      const galleyBytes = 1024 * 512 * 4;
      return {
        reflectRtWidth: rtW,
        reflectRtHeight: rtH,
        reflectionScale: reflectionScale,
        reflectRtBytes: reflectRtColorBytes,
        reflectRtMB: Number((reflectRtColorBytes / (1024 * 1024)).toFixed(3)),
        waterMaskBytes: waterMaskBytes,
        waterMaskMB: Number((waterMaskBytes / (1024 * 1024)).toFixed(3)),
        m3DedicatedVramBytes: reflectRtColorBytes + waterMaskBytes,
        m3DedicatedVramMB: Number(((reflectRtColorBytes + waterMaskBytes) / (1024 * 1024)).toFixed(3)),
        sceneTotalVramMB: Number(((reflectRtColorBytes + waterMaskBytes + baseTexBytes + baseEmBytes + shipBytes + galleyBytes) / (1024 * 1024)).toFixed(3))
      };
    }

    function summarizeTimes(arr) {
      const sorted = arr.slice().sort(function (a, b) { return a - b; });
      const sum = sorted.reduce(function (acc, v) { return acc + v; }, 0);
      const avg = sum / sorted.length;
      const median = sorted[Math.floor(sorted.length * 0.5)];
      const p95 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))];
      return {
        frames: sorted.length,
        avgMs: Number(avg.toFixed(3)),
        medianMs: Number(median.toFixed(3)),
        p95Ms: Number(p95.toFixed(3)),
        minMs: Number(sorted[0].toFixed(3)),
        maxMs: Number(sorted[sorted.length - 1].toFixed(3))
      };
    }

    // Real WebGL2 frame-time benchmark: Paired interleaved Reflection OFF vs ON + exact VRAM accounting
    // Measures BOTH gl.finish() submit latency AND full pipeline sync (gl.finish() + 1x1 gl.readPixels fence)
    function benchmarkGpuMs(frames) {
      const nFinish = Math.max(10, Math.min(240, Number(frames) || 30));
      const nSync = Math.max(8, Math.min(20, Math.round(nFinish * 0.35)));
      const prevEnabled = state.reflectionEnabled;
      const prevTime = state.time;
      const syncPx = new Uint8Array(4);

      // Warmup 6 frames so WebGL2 shaders & FBO pipelines are compiled and JIT-hot
      state.reflectionEnabled = true;
      for (let w = 0; w < 6; w++) {
        state.time = prevTime + w * 0.016;
        renderOnce();
        if (gl) {
          gl.finish();
          if (w === 5) gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
        }
      }

      // 1. Interleaved gl.finish() submit pass (cancels transient background CPU load)
      const offFinish = [];
      const onFinish = [];
      const finishDeltas = [];
      for (let i = 0; i < nFinish; i++) {
        state.time = prevTime + i * 0.033;
        state.reflectionEnabled = false;
        const t0 = performance.now();
        renderOnce();
        if (gl) gl.finish();
        const dtOff = performance.now() - t0;

        state.reflectionEnabled = true;
        const t1 = performance.now();
        renderOnce();
        if (gl) gl.finish();
        const dtOn = performance.now() - t1;

        offFinish.push(dtOff);
        onFinish.push(dtOn);
        finishDeltas.push(dtOn - dtOff);
      }
      if (gl) gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);

      // 2. Interleaved true full-pipeline GPU/rasterizer fence (gl.finish() + 1x1 readPixels)
      const offSync = [];
      const onSync = [];
      const syncDeltas = [];
      for (let i = 0; i < nSync; i++) {
        state.time = prevTime + i * 0.033;

        state.reflectionEnabled = false;
        const t0 = performance.now();
        renderOnce();
        if (gl) {
          gl.finish();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
        }
        const dtOff = performance.now() - t0;

        state.reflectionEnabled = true;
        const t1 = performance.now();
        renderOnce();
        if (gl) {
          gl.finish();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
        }
        const dtOn = performance.now() - t1;

        offSync.push(dtOff);
        onSync.push(dtOn);
        syncDeltas.push(dtOn - dtOff);
      }

      // Restore previous state cleanly
      state.reflectionEnabled = prevEnabled;
      state.time = prevTime;
      renderOnce();

      const offStats = summarizeTimes(offFinish);
      const onStats = summarizeTimes(onFinish);
      const finDeltaStats = summarizeTimes(finishDeltas);
      const offSyncStats = summarizeTimes(offSync);
      const onSyncStats = summarizeTimes(onSync);
      const syncDeltaStats = summarizeTimes(syncDeltas);
      const syncOverheadPct = offSyncStats.medianMs > 0
        ? (syncDeltaStats.medianMs / offSyncStats.medianMs) * 100.0
        : 0.0;

      return {
        gpu: gpuInfo,
        vram: computeVramBytes(),
        mood: state.mood,
        wind: state.wind,
        lightning: state.lightning,
        skyLanterns: state.skyLanterns,
        reflectionOff: offStats,
        reflectionOn: onStats,
        overheadAvgMs: finDeltaStats.avgMs,
        overheadMedianMs: finDeltaStats.medianMs,
        pipelineSync: {
          method: 'Interleaved paired A/B gl.finish() + 1x1 gl.readPixels() fence',
          reflectionOff: offSyncStats,
          reflectionOn: onSyncStats,
          overheadMedianMs: Number(syncDeltaStats.medianMs.toFixed(2)),
          overheadAvgMs: Number(syncDeltaStats.avgMs.toFixed(2)),
          relativeOverheadPct: Number(syncOverheadPct.toFixed(1))
        }
      };
    }

    function tickLoop(ts) {
      if (state.destroyed || !state.playing) return;
      if (state.lastFrameTs > 0) {
        const dt = Math.min(0.05, (ts - state.lastFrameTs) * 0.001);
        state.time += dt;
      }
      state.lastFrameTs = ts;
      renderOnce();
      state.rafId = requestAnimationFrame(tickLoop);
    }

    const controller = {
      app: app,
      setReflectionEnabled: function (enabled) {
        state.reflectionEnabled = !!enabled;
        renderOnce();
        return controller;
      },
      setMood: function (moodName) {
        if (MOOD_PRESETS[moodName]) {
          state.mood = moodName;
          renderOnce();
        }
        return controller;
      },
      setWind: function (val) {
        state.wind = Math.max(0, Math.min(1, Number(val) || 0));
        renderOnce();
        return controller;
      },
      triggerLightning: function (intensity, seed) {
        state.lightning = Math.max(0, Math.min(1, Number(intensity == null ? 1.0 : intensity)));
        if (seed != null) {
          state.lightningSeed = Number(seed) >>> 0;
          state.lightningSegments = buildLightningTree(state.lightningSeed);
        }
        renderOnce();
        return controller;
      },
      setSkyLanterns: function (enabled) {
        state.skyLanterns = !!enabled;
        renderOnce();
        return controller;
      },
      setReflectionScale: function (scale) {
        setReflectionScale(scale);
        return controller;
      },
      setTime: function (t) {
        state.playing = false;
        if (state.rafId) {
          cancelAnimationFrame(state.rafId);
          state.rafId = null;
        }
        state.time = Number(t) || 0;
        renderOnce();
        return controller;
      },
      setPlaying: function (playing) {
        state.playing = !!playing;
        if (state.playing && !state.rafId) {
          state.lastFrameTs = 0;
          state.rafId = requestAnimationFrame(tickLoop);
        } else if (!state.playing && state.rafId) {
          cancelAnimationFrame(state.rafId);
          state.rafId = null;
        }
        return controller;
      },
      renderOnce: renderOnce,
      benchmarkGpuMs: benchmarkGpuMs,
      getStats: function () {
        return {
          module: 'M3_PlanarWaterReflection',
          resolution: [SCENE_W, SCENE_H],
          reflectionEnabled: state.reflectionEnabled,
          mood: state.mood,
          wind: state.wind,
          lightning: state.lightning,
          skyLanterns: state.skyLanterns,
          time: Number(state.time.toFixed(4)),
          vram: computeVramBytes(),
          gpu: gpuInfo
        };
      },
      destroy: function () {
        if (state.destroyed) return;
        state.destroyed = true;
        if (state.rafId) cancelAnimationFrame(state.rafId);
        reflectRT.destroy(true);
        pennantTex.destroy(true);
        warmGlowTex.destroy(true);
        skyLanternTex.destroy(true);
        app.destroy(true, { children: true, texture: true, baseTexture: true });
        if (activeInstance === controller) activeInstance = null;
      }
    };

    activeInstance = controller;
    renderOnce();
    if (state.playing) {
      state.rafId = requestAnimationFrame(tickLoop);
    }
    return controller;
  }

  function callActive(method, args) {
    if (!activeInstance) {
      throw new Error('TechLabM3: no mounted instance. Call TechLabM3.mount(target, options) first.');
    }
    return activeInstance[method].apply(activeInstance, args);
  }

  global.TechLabM3 = {
    MOOD_PRESETS: MOOD_PRESETS,
    mount: mount,
    getInstance: function () { return activeInstance; },
    setReflectionEnabled: function (b) { return callActive('setReflectionEnabled', [b]); },
    setMood: function (m) { return callActive('setMood', [m]); },
    setWind: function (w) { return callActive('setWind', [w]); },
    triggerLightning: function (i, s) { return callActive('triggerLightning', [i, s]); },
    setSkyLanterns: function (b) { return callActive('setSkyLanterns', [b]); },
    setReflectionScale: function (sc) { return callActive('setReflectionScale', [sc]); },
    setTime: function (t) { return callActive('setTime', [t]); },
    setPlaying: function (b) { return callActive('setPlaying', [b]); },
    renderOnce: function () { return callActive('renderOnce', []); },
    benchmarkGpuMs: function (n) { return callActive('benchmarkGpuMs', [n]); },
    getStats: function () { return callActive('getStats', []); },
    destroy: function () { return callActive('destroy', []); }
  };
})(window);
