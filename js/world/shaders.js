// Starfire · PixiJS v7 WebGL1+WebGL2 Custom GPU Shader Pipelines
// Exposes window.STARFIRE_WORLD_SHADERS with 5 PIXI.Filter factories:
//   1. createBayerCloudFogFilter(fogTex, opts)   (BayerCloudFogFilter)
//   2. createPixelWaterFilter(opts)              (PixelWaterFilter)
//   3. createSeasonLightFilter(opts)             (SeasonLightFilter)
//   4. createEraDissolveFilter(opts)             (EraDissolveFilter)
//   5. createPlanetSphereFilter(opts)            (PlanetSphereFilter)
// All factories gracefully return null when WebGL is unavailable (Canvas fallback).
(function () {
  'use strict';

  const GLSL_PRECISION_HEADER = [
    '#ifdef GL_FRAGMENT_PRECISION_HIGH',
    'precision highp float;',
    '#else',
    'precision mediump float;',
    '#endif'
  ].join('\n');

  // Algebraic WebGL1+WebGL2 safe 4x4 Bayer ordered dither matrix (zero array indexing, exact match to BAYER4).
  const GLSL_BAYER4_SNIPPET = `
float bayer2(float a, float b) {
  return 2.0 * a + 3.0 * b - 4.0 * a * b;
}
float bayer4(vec2 px) {
  vec2 p = mod(floor(px), 4.0);
  float x0 = mod(p.x, 2.0);
  float y0 = mod(p.y, 2.0);
  float x1 = floor(p.x * 0.5);
  float y1 = floor(p.y * 0.5);
  return (4.0 * bayer2(x0, y0) + bayer2(x1, y1) + 0.5) / 16.0;
}
`;

  // Smooth 2D value noise + 2-octave fBM (WebGL1+WebGL2 safe).
  const GLSL_NOISE2D_SNIPPET = `
float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}
float vnoise2(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash21(i);
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}
float fbm2(vec2 p) {
  float v = 0.0;
  v += 0.65 * vnoise2(p);
  v += 0.35 * vnoise2(p * 2.07 + vec2(17.13, 9.27));
  return v;
}
`;

  // =========================================================================
  // 1. BayerCloudFogFilter: 4x4 Bayer Cloud Sea / Deep-Sea Mist Fog of War
  // =========================================================================
  const BAYER_CLOUD_FOG_FRAG = `${GLSL_PRECISION_HEADER}
varying vec2 vTextureCoord;

uniform sampler2D uSampler;
uniform sampler2D uFogMask;
uniform vec4 inputSize;
uniform vec4 outputFrame;

uniform float uTime;
uniform vec2 uWind;
uniform float uIsOcean;
uniform float uOpacity;
uniform float uPixelSize;
uniform vec4 uMapRect;

${GLSL_BAYER4_SNIPPET}
${GLSL_NOISE2D_SNIPPET}

void main(void) {
  vec4 base = texture2D(uSampler, vTextureCoord);
  if (uOpacity <= 0.001) {
    gl_FragColor = base;
    return;
  }

  vec2 screenPx = outputFrame.xy + vTextureCoord * inputSize.xy;
  vec2 worldUv;
  if (uMapRect.z > 0.5 && uMapRect.w > 0.5) {
    worldUv = (screenPx - uMapRect.xy) / uMapRect.zw;
  } else {
    worldUv = (vTextureCoord * inputSize.xy) / max(outputFrame.zw, vec2(1.0));
  }

  vec2 mUv = clamp(worldUv, vec2(0.004), vec2(0.996));
  // Soft 5-tap sample on 128x72 fog mask for silky organic exploration boundaries
  vec2 texel = vec2(1.0 / 128.0, 1.0 / 72.0);
  float visC = texture2D(uFogMask, mUv).r;
  float visAvg = (
    visC * 2.0 +
    texture2D(uFogMask, clamp(mUv + vec2(texel.x, 0.0), 0.004, 0.996)).r +
    texture2D(uFogMask, clamp(mUv - vec2(texel.x, 0.0), 0.004, 0.996)).r +
    texture2D(uFogMask, clamp(mUv + vec2(0.0, texel.y), 0.004, 0.996)).r +
    texture2D(uFogMask, clamp(mUv - vec2(0.0, texel.y), 0.004, 0.996)).r
  ) / 6.0;
  float vis = mix(visC, visAvg, 0.55);

  // Two-octave drifting procedural cloud sea + parallax wisp layer
  vec2 drift1 = worldUv * vec2(7.2, 4.1) + uTime * uWind;
  vec2 drift2 = worldUv * vec2(13.5, 7.6) - uTime * (uWind * 0.55) + vec2(4.2, 2.1);
  float cloud1 = fbm2(drift1);
  float cloud2 = fbm2(drift2);
  float cloudField = cloud1 * 0.68 + cloud2 * 0.32;

  // Keep fully explored core 100% clear; modulate frontier with drifting cloud billows
  float edgeMask = 1.0 - smoothstep(0.86, 0.995, vis);
  float rawFog = clamp((1.0 - vis) * 1.18 + (cloudField - 0.48) * 0.34 * edgeMask, 0.0, 1.0);
  rawFog *= clamp(uOpacity, 0.0, 1.0);

  // Exact 4x4 Bayer ordered dithering on quantized pixel grid
  float pxStep = max(1.0, uPixelSize);
  float bayer = bayer4(screenPx / pxStep);

  // Multi-tier Bayer dither for crisp pixel cloud transition without harsh jagged stair-stepping
  float ditherSolid = step(bayer, smoothstep(0.14, 0.88, rawFog));
  float ditherMist  = step(bayer, smoothstep(0.03, 0.56, rawFog));
  float fogAlpha = clamp(mix(ditherMist * 0.42, 0.96, ditherSolid) * smoothstep(0.01, 0.14, rawFog), 0.0, 0.97);

  // Cloud interior shading (sunlit cream-white land cloud sea vs deep-sea sapphire current mist)
  float puff = clamp(cloud1 * 0.72 + (cloud2 - 0.5) * 0.45, 0.0, 1.0);
  float shadeStep = step(bayer, smoothstep(0.28, 0.76, puff));
  float frontierRim = smoothstep(0.10, 0.48, rawFog) * (1.0 - smoothstep(0.55, 0.90, rawFog));

  vec3 landTop    = vec3(0.96, 0.94, 0.90);
  vec3 landBody   = vec3(0.93, 0.91, 0.86);
  vec3 landShadow = vec3(0.68, 0.74, 0.82);
  vec3 landCol = mix(landShadow, mix(landBody, landTop, shadeStep), smoothstep(0.22, 0.74, puff));
  landCol = mix(landCol, landShadow, frontierRim * 0.55);

  vec3 oceanDeep  = vec3(0.04, 0.11, 0.19);
  vec3 oceanBody  = vec3(0.06, 0.16, 0.25);
  vec3 oceanRim   = vec3(0.26, 0.64, 0.76);
  vec3 oceanCol = mix(oceanDeep, oceanBody, smoothstep(0.20, 0.75, puff));
  oceanCol = mix(oceanCol, oceanRim, clamp(frontierRim * 0.72 + shadeStep * 0.14, 0.0, 0.85));

  vec3 fogCol = mix(landCol, oceanCol, clamp(uIsOcean, 0.0, 1.0));

  // Unpremultiply base, blend fog cleanly, re-premultiply for PixiJS
  float baseA = base.a;
  vec3 baseRgb = baseA > 0.001 ? base.rgb / baseA : vec3(0.0);
  vec3 finalRgb = mix(baseRgb, fogCol, fogAlpha);
  float finalA = max(baseA, fogAlpha * step(0.001, baseA));
  gl_FragColor = vec4(finalRgb * finalA, finalA);
}
`;

  // =========================================================================
  // 2. PixelWaterFilter: Quantized Pixel Wave Sparkle, Shoreline Foam & Caustics
  // =========================================================================
  const PIXEL_WATER_FRAG = `${GLSL_PRECISION_HEADER}
varying vec2 vTextureCoord;

uniform sampler2D uSampler;
uniform vec4 inputSize;
uniform vec4 outputFrame;
uniform vec4 inputClamp;

uniform float uTime;
uniform float uPixelSize;
uniform float uIsOcean;
uniform float uStrength;
uniform float uAutoMask;

${GLSL_BAYER4_SNIPPET}
${GLSL_NOISE2D_SNIPPET}

float isWaterColor(vec3 c) {
  float bDom = c.b - max(c.r, c.g * 0.94);
  float tealDom = (c.b + c.g) * 0.5 - c.r;
  float mask1 = smoothstep(0.01, 0.10, bDom);
  float mask2 = smoothstep(0.05, 0.16, tealDom) * smoothstep(0.10, 0.35, c.b);
  return clamp(max(mask1, mask2), 0.0, 1.0);
}

void main(void) {
  float pxSize = max(1.0, uPixelSize);
  vec2 pixCoord = vTextureCoord * inputSize.xy;
  vec2 qPix = floor(pixCoord / pxSize) * pxSize + pxSize * 0.5;
  vec2 qUv = clamp(qPix * inputSize.zw, inputClamp.xy, inputClamp.zw);

  vec4 origSample = texture2D(uSampler, qUv);
  if (origSample.a <= 0.001 || uStrength <= 0.001) {
    gl_FragColor = origSample;
    return;
  }

  vec3 origRgb = origSample.rgb / origSample.a;
  float waterWeight = uAutoMask > 0.5 ? isWaterColor(origRgb) : 1.0;

  // Discrete pixel-stepped horizontal wave offset (never blurry!)
  float rowIdx = floor(qPix.y / pxSize);
  float wavePhase = rowIdx * 0.42 + uTime * (2.2 - 0.4 * uIsOcean) + floor(qPix.x / (pxSize * 4.0)) * 0.35;
  float waveSteps = floor(sin(wavePhase) * 1.45 + 0.5) * pxSize * waterWeight * clamp(uStrength, 0.0, 1.0);
  vec2 sampleUv = clamp((qPix + vec2(waveSteps * 0.65, 0.0)) * inputSize.zw, inputClamp.xy, inputClamp.zw);
  vec4 shifted = texture2D(uSampler, sampleUv);
  vec3 col = shifted.a > 0.001 ? shifted.rgb / shifted.a : origRgb;

  // Prevent bleeding non-water pixels into water when auto-masking
  if (uAutoMask > 0.5 && isWaterColor(col) < 0.35) {
    col = origRgb;
  }

  // Shoreline / shallow edge detection via quantized neighbor comparison
  vec2 stepUv = vec2(pxSize * 2.0) * inputSize.zw;
  vec4 nL = texture2D(uSampler, clamp(qUv - vec2(stepUv.x, 0.0), inputClamp.xy, inputClamp.zw));
  vec4 nR = texture2D(uSampler, clamp(qUv + vec2(stepUv.x, 0.0), inputClamp.xy, inputClamp.zw));
  vec4 nU = texture2D(uSampler, clamp(qUv - vec2(0.0, stepUv.y), inputClamp.xy, inputClamp.zw));
  vec4 nD = texture2D(uSampler, clamp(qUv + vec2(0.0, stepUv.y), inputClamp.xy, inputClamp.zw));

  float edgeShore = 0.0;
  if (uAutoMask > 0.5) {
    float nWater = (
      isWaterColor(nL.a > 0.001 ? nL.rgb / nL.a : vec3(0.0)) +
      isWaterColor(nR.a > 0.001 ? nR.rgb / nR.a : vec3(0.0)) +
      isWaterColor(nU.a > 0.001 ? nU.rgb / nU.a : vec3(0.0)) +
      isWaterColor(nD.a > 0.001 ? nD.rgb / nD.a : vec3(0.0))
    ) * 0.25;
    edgeShore = waterWeight * smoothstep(0.15, 0.65, 1.0 - nWater);
  } else {
    float alphaEdge = 1.0 - min(min(nL.a, nR.a), min(nU.a, nD.a));
    edgeShore = smoothstep(0.10, 0.60, alphaEdge);
  }

  // Animated quantized sparkle glints & caustic lattice
  vec2 cell = floor(qPix / pxSize);
  float bayer = bayer4(cell);
  float causticA = vnoise2(cell * vec2(0.09, 0.16) + vec2(uTime * 0.55, uTime * 0.28));
  float causticB = vnoise2(cell * vec2(0.13, 0.19) - vec2(uTime * 0.38, -uTime * 0.42) + vec2(5.1, 2.3));
  float causticNet = pow(clamp(1.0 - abs(causticA - causticB) * 2.4, 0.0, 1.0), 3.0);

  float sparkleNoise = hash21(floor(cell * vec2(0.35, 0.65)) + floor(uTime * 2.4) * 0.13);
  float glintBand = sin(cell.y * 0.35 + cell.x * 0.08 - uTime * 2.6) * 0.5 + 0.5;
  float sparkle = step(0.915, sparkleNoise * (0.72 + 0.34 * glintBand));

  // Shoreline animated whitecap pulse
  float foamPulse = sin(uTime * 2.8 + cell.x * 0.18 + cell.y * 0.22) * 0.5 + 0.5;
  float foam = edgeShore * step(bayer, 0.35 + 0.48 * foamPulse);

  float eff = waterWeight * clamp(uStrength, 0.0, 1.0);
  vec3 landSparkleCol = vec3(0.98, 0.99, 0.94);
  vec3 landFoamCol    = vec3(0.92, 0.97, 0.99);
  vec3 oceanCaustic   = vec3(0.42, 0.88, 0.96);
  vec3 oceanFoamCol   = vec3(0.58, 0.94, 0.98);

  vec3 causticCol = mix(vec3(0.76, 0.93, 0.98), oceanCaustic, clamp(uIsOcean, 0.0, 1.0));
  vec3 glintCol   = mix(landSparkleCol, oceanFoamCol, clamp(uIsOcean, 0.0, 1.0));
  vec3 foamCol    = mix(landFoamCol, oceanFoamCol, clamp(uIsOcean, 0.0, 1.0));

  float causticAmt = step(bayer, causticNet * (0.32 + 0.24 * uIsOcean)) * (0.14 + 0.12 * uIsOcean) * eff;
  col = mix(col, causticCol, causticAmt);
  col = mix(col, glintCol, sparkle * (0.48 + 0.18 * uIsOcean) * eff);
  col = mix(col, foamCol, foam * 0.68 * eff);

  gl_FragColor = vec4(clamp(col, 0.0, 1.0) * origSample.a, origSample.a);
}
`;

  // =========================================================================
  // 3. SeasonLightFilter: Smooth C1 Raised-Cosine Four Seasons + Warm Hearth Boost
  // =========================================================================
  const SEASON_LIGHT_FRAG = `${GLSL_PRECISION_HEADER}
varying vec2 vTextureCoord;

uniform sampler2D uSampler;
uniform vec4 inputSize;
uniform vec4 outputFrame;

uniform float uSeason;
uniform float uWarmBoost;
uniform float uIsOcean;
uniform float uVignette;
uniform float uTime;

const float PI = 3.14159265359;

float seasonBell(float sp, float center) {
  float d = abs(sp - center);
  d = min(d, 4.0 - d);
  float w = 1.0 - step(1.0, d);
  return w * 0.5 * (1.0 + cos(PI * d));
}

void main(void) {
  vec4 base = texture2D(uSampler, vTextureCoord);
  if (base.a <= 0.001) {
    gl_FragColor = base;
    return;
  }

  vec3 col = base.rgb / base.a;
  vec2 localUv = (vTextureCoord * inputSize.xy) / max(outputFrame.zw, vec2(1.0));

  // Continuous 0..4 cyclic raised-cosine season weights (never dark/black!)
  float sp = mod(mod(uSeason, 4.0) + 4.0, 4.0);
  float wSpring = seasonBell(sp, 0.5);
  float wSummer = seasonBell(sp, 1.5);
  float wAutumn = seasonBell(sp, 2.5);
  float wWinter = seasonBell(sp, 3.5);

  // Land sunlit seasonal multipliers (always crisp bright daylight)
  vec3 landMult =
    wSpring * vec3(1.01, 1.035, 0.99) +
    wSummer * vec3(1.055, 1.025, 0.955) +
    wAutumn * vec3(1.075, 0.995, 0.895) +
    wWinter * vec3(0.965, 1.01, 1.075);

  // Ocean sunlit reef / current seasonal multipliers
  vec3 oceanMult =
    wSpring * vec3(0.96, 1.045, 1.03) +
    wSummer * vec3(0.98, 1.05, 1.05) +
    wAutumn * vec3(1.04, 1.01, 0.97) +
    wWinter * vec3(0.95, 1.025, 1.09);

  vec3 gradeMult = mix(landMult, oceanMult, clamp(uIsOcean, 0.0, 1.0));
  col *= gradeMult;

  // Bright silver-daylight winter lift so winter is crisp snow-bright, never dark
  vec3 winterLift = mix(vec3(0.022, 0.028, 0.042), vec3(0.012, 0.032, 0.050), clamp(uIsOcean, 0.0, 1.0));
  col += winterLift * wWinter;

  // Warm hearth / lit window / molten forge radiance boost
  float autoWarm = clamp(wWinter * 0.55 + wAutumn * 0.20, 0.0, 1.0);
  float warmAmt = clamp(max(uWarmBoost, autoWarm * 0.45), 0.0, 1.25);
  if (warmAmt > 0.001) {
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    float flicker = 0.94 + 0.06 * sin(uTime * 5.2 + localUv.x * 11.0);
    float warmMaskLand = smoothstep(0.12, 0.48, col.r - col.b) * smoothstep(0.36, 0.82, luma);
    float warmMaskOcean = smoothstep(0.10, 0.45, max(col.r - col.b, col.g - col.r * 0.8)) * smoothstep(0.45, 0.86, luma);
    float warmMask = mix(warmMaskLand, warmMaskOcean, clamp(uIsOcean, 0.0, 1.0));
    vec3 glowTint = mix(vec3(0.26, 0.16, 0.04), vec3(0.10, 0.22, 0.24), clamp(uIsOcean, 0.0, 1.0));
    col += glowTint * warmMask * warmAmt * flicker;
  }

  // Subtle sunlit top-center lift + warm peripheral vignette
  vec2 centered = localUv - vec2(0.5, 0.46);
  float dist2 = dot(centered * vec2(1.15, 1.0), centered * vec2(1.15, 1.0));
  float vig = clamp(uVignette, 0.0, 0.45);
  float edgeDark = smoothstep(0.22, 0.72, dist2) * vig;
  vec3 sunTop = mix(vec3(0.026, 0.022, 0.012), vec3(0.010, 0.024, 0.032), clamp(uIsOcean, 0.0, 1.0));
  float topGlow = (1.0 - smoothstep(0.0, 0.45, length(localUv - vec2(0.5, 0.06))));
  col += sunTop * topGlow;
  col *= (1.0 - edgeDark * 0.55);

  gl_FragColor = vec4(clamp(col, 0.0, 1.0) * base.a, base.a);
}
`;

  // =========================================================================
  // 4. EraDissolveFilter: Radial 4x4 Bayer Era Evolution & Cloud-Dive Dissolve
  // =========================================================================
  const ERA_DISSOLVE_FRAG = `${GLSL_PRECISION_HEADER}
varying vec2 vTextureCoord;

uniform sampler2D uSampler;
uniform sampler2D uFromTex;
uniform vec4 inputSize;
uniform vec4 outputFrame;

uniform float uProgress;
uniform float uHasFromTex;
uniform vec2 uCenter;
uniform float uIsOcean;
uniform float uPixelSize;
uniform float uMode;

${GLSL_BAYER4_SNIPPET}

void main(void) {
  vec4 toCol = texture2D(uSampler, vTextureCoord);
  float prog = clamp(uProgress, 0.0, 1.0);
  if (prog <= 0.001 && uHasFromTex < 0.5) {
    gl_FragColor = toCol;
    return;
  }
  if (prog >= 0.999) {
    gl_FragColor = toCol;
    return;
  }

  vec2 screenPx = outputFrame.xy + vTextureCoord * inputSize.xy;
  vec2 localUv = (vTextureCoord * inputSize.xy) / max(outputFrame.zw, vec2(1.0));
  float aspect = outputFrame.z / max(outputFrame.w, 1.0);

  vec2 delta = (localUv - uCenter) * vec2(aspect, 1.0);
  float radialDist = length(delta);
  float maxRadius = length(vec2(aspect, 1.0)) * 0.86;
  float normDist = radialDist / max(maxRadius, 0.001);

  // Expanding radial wave front
  float bandWidth = mix(0.24, 0.34, clamp(uMode, 0.0, 1.0));
  float waveFront = prog * (1.0 + bandWidth) - bandWidth * 0.5;
  float edgeT = clamp((waveFront - normDist) / bandWidth + 0.5, 0.0, 1.0);

  float pxStep = max(1.0, uPixelSize);
  float bayer = bayer4(screenPx / pxStep);
  float reveal = step(bayer, edgeT);

  vec4 fromCol = toCol;
  if (uHasFromTex > 0.5) {
    fromCol = texture2D(uFromTex, clamp(localUv, vec2(0.0), vec2(1.0)));
  }

  vec3 toRgb   = toCol.a > 0.001 ? toCol.rgb / toCol.a : vec3(0.0);
  vec3 fromRgb = fromCol.a > 0.001 ? fromCol.rgb / fromCol.a : toRgb;

  // Golden imperial energy ribbon (land) or pale abyssal cyan shimmer (ocean)
  float rimBand = 1.0 - abs(edgeT * 2.0 - 1.0);
  rimBand = smoothstep(0.15, 0.92, rimBand);
  float rimDither = step(bayer, rimBand * 0.85);

  vec3 landHalo  = mix(vec3(1.0, 0.86, 0.42), vec3(0.98, 0.96, 0.91), clamp(uMode, 0.0, 1.0) * 0.65);
  vec3 oceanHalo = mix(vec3(0.38, 0.94, 0.96), vec3(0.76, 0.95, 0.99), clamp(uMode, 0.0, 1.0) * 0.55);
  vec3 haloCol = mix(landHalo, oceanHalo, clamp(uIsOcean, 0.0, 1.0));

  vec3 baseMix = uHasFromTex > 0.5 ? mix(fromRgb, toRgb, reveal) : toRgb;
  float baseAlpha = uHasFromTex > 0.5 ? mix(fromCol.a, toCol.a, reveal) : toCol.a;
  float haloStrength = uHasFromTex > 0.5 ? 0.72 : (0.82 * sin(prog * 3.14159265));
  vec3 finalRgb = mix(baseMix, haloCol, rimDither * haloStrength * rimBand);

  gl_FragColor = vec4(clamp(finalRgb, 0.0, 1.0) * baseAlpha, baseAlpha);
}
`;

  // =========================================================================
  // 5. PlanetSphereFilter: Authentic Orbital Ray-Sphere Astronomical Globe Shader
  // =========================================================================
  const PLANET_SPHERE_FRAG = `${GLSL_PRECISION_HEADER}
varying vec2 vTextureCoord;

uniform sampler2D uSampler;
uniform sampler2D uContinentTex;
uniform vec4 inputSize;
uniform vec4 outputFrame;

uniform float uTime;
uniform float uRotY;
uniform float uTilt;
uniform vec3 uSunDir;
uniform float uIsOcean;
uniform float uHasContinentTex;
uniform float uPlanetRadius;
uniform float uCityIntensity;
uniform vec2 uMarkerLonLat;

${GLSL_BAYER4_SNIPPET}

float hash31(vec3 p) {
  p = fract(p * vec3(443.897, 441.423, 437.195));
  p += dot(p, p.yzx + 19.19);
  return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
  vec3 i = floor(p);
  vec3 f = fract(p);
  vec3 u = f * f * (3.0 - 2.0 * f);
  float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
  float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
  float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
  float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
  float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
  float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
  float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
  float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
  float nx00 = mix(n000, n100, u.x);
  float nx10 = mix(n010, n110, u.x);
  float nx01 = mix(n001, n101, u.x);
  float nx11 = mix(n011, n111, u.x);
  return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

float fbm3(vec3 p) {
  float v = 0.0;
  v += 0.52 * vnoise3(p);
  v += 0.26 * vnoise3(p * 2.06 + vec3(3.1, 7.4, 2.7));
  v += 0.14 * vnoise3(p * 4.18 + vec3(11.3, 1.9, 6.2));
  v += 0.08 * vnoise3(p * 8.31 + vec3(5.7, 13.1, 9.4));
  return v;
}

vec3 invTiltAndRot(vec3 v, float tilt, float rotY) {
  float ct = cos(tilt);
  float st = sin(tilt);
  vec3 t = vec3(v.x, v.y * ct + v.z * st, -v.y * st + v.z * ct);
  float cr = cos(rotY);
  float sr = sin(rotY);
  return vec3(t.x * cr - t.z * sr, t.y, t.x * sr + t.z * cr);
}

float landSignalFromAlbedo(vec3 c) {
  return max(c.g - c.b * 0.92, c.r - c.b * 0.86);
}

void main(void) {
  vec2 screenPx = outputFrame.xy + vTextureCoord * inputSize.xy;
  vec2 spx = floor(screenPx);
  vec2 uv = (vTextureCoord * inputSize.xy) / max(outputFrame.zw, vec2(1.0));
  float aspect = outputFrame.z / max(outputFrame.w, 1.0);
  // +Y = North pole
  vec2 p = vec2((uv.x - 0.5) * aspect, -(uv.y - 0.5));
  float R = max(0.15, uPlanetRadius);
  float r2 = dot(p, p);
  float R2 = R * R;
  vec3 sunDir = normalize(uSunDir);
  float bayer = bayer4(spx);
  float isOcean = clamp(uIsOcean, 0.0, 1.0);

  // Silky deep-space navy backdrop with subtle galactic band
  float band = exp(-pow((p.y * 0.85 - p.x * 0.32 + 0.06) * 4.2, 2.0));
  vec3 spaceCol = mix(vec3(0.008, 0.016, 0.040), vec3(0.020, 0.036, 0.074), band * 0.65);

  // Clean cell-spaced distant starfield STRICTLY outside outer atmospheric halo (r2 > (R * 1.16)^2)
  float outerStarR = R * 1.16;
  float starZone = smoothstep(outerStarR * outerStarR, (R * 1.24) * (R * 1.24), r2);
  if (starZone > 0.001) {
    // Layer 1: subtle distant pinpoint stars on 18x18 spaced cells (zero clumping, zero limb clutter)
    vec2 cell1 = floor(spx / 18.0);
    vec2 local1 = mod(spx, 18.0);
    float h1 = hash31(vec3(cell1, 3.1));
    if (h1 > 0.44) {
      vec2 starPos1 = floor(vec2(2.0 + fract(h1 * 37.3) * 13.0, 2.0 + fract(h1 * 91.7) * 13.0));
      vec2 d1 = abs(local1 - starPos1);
      float isPx1 = step(d1.x, 0.5) * step(d1.y, 0.5);
      float mag1 = smoothstep(0.44, 0.98, h1);
      float tw1 = 0.78 + 0.22 * sin(uTime * (1.4 + fract(h1 * 53.0) * 1.8) + h1 * 42.0);
      vec3 col1 = mix(vec3(0.72, 0.86, 1.0), vec3(1.0, 0.93, 0.78), fract(h1 * 17.9));
      spaceCol += col1 * isPx1 * mag1 * tw1 * 0.70 * starZone;
    }

    // Layer 2: sparse crisp hero stars on 46x46 spaced cells
    vec2 shifted = spx + vec2(17.0, 29.0);
    vec2 cell2 = floor(shifted / 46.0);
    vec2 local2 = mod(shifted, 46.0);
    float h2 = hash31(vec3(cell2, 9.7));
    if (h2 > 0.64) {
      vec2 starPos2 = floor(vec2(4.0 + fract(h2 * 43.1) * 37.0, 4.0 + fract(h2 * 83.9) * 37.0));
      vec2 d2 = abs(local2 - starPos2);
      float core2 = step(d2.x, 0.5) * step(d2.y, 0.5);
      float cross2 = (step(d2.x, 1.5) * step(d2.y, 0.5) + step(d2.x, 0.5) * step(d2.y, 1.5)) * 0.22;
      float tw2 = 0.85 + 0.15 * sin(uTime * (1.1 + fract(h2 * 29.0) * 1.4) + h2 * 31.0);
      vec3 col2 = mix(vec3(0.80, 0.92, 1.0), vec3(1.0, 0.94, 0.80), fract(h2 * 23.3));
      spaceCol += col2 * min(1.0, core2 + cross2 * step(0.86, h2)) * tw2 * 0.86 * starZone;
    }
  }

  vec3 atmoHaloCol = mix(vec3(0.24, 0.62, 1.0), vec3(0.20, 0.80, 0.98), isOcean);

  if (r2 > R2) {
    // Crisp exponential Rayleigh blue outer atmospheric halo outside sphere edge (zero banding)
    float distOut = (sqrt(r2) - R) / R;
    vec2 limbDir = normalize(p);
    float sunSide = clamp(dot(vec3(limbDir, 0.22), sunDir) * 0.68 + 0.42, 0.10, 1.0);
    float halo = exp(-distOut * 13.0) * 0.82 + exp(-distOut * 5.0) * 0.14;
    vec3 outCol = spaceCol + atmoHaloCol * halo * sunSide;
    outCol += (bayer - 0.5) * (1.5 / 255.0);
    gl_FragColor = vec4(clamp(outCol, 0.0, 1.0), 1.0);
    return;
  }

  // Exact ray-sphere surface normal in view space & planet-fixed spherical normal
  float nz = sqrt(max(0.0, R2 - r2));
  vec3 n = vec3(p.x, p.y, nz) / R;
  vec3 sn = normalize(invTiltAndRot(n, uTilt, uRotY));

  // True spherical equirectangular UV projection over the entire 360-degree globe
  float lon = atan(sn.x, sn.z); // -PI..PI
  float lat = asin(clamp(sn.y, -1.0, 1.0)); // -PI/2..PI/2
  vec2 eqUv = vec2(fract(lon / (2.0 * 3.14159265) + 0.5), clamp(0.5 - lat / 3.14159265, 0.002, 0.998));

  vec3 surfCol;
  float isLand;
  float isIce;
  float habitable;
  float coastWeight;

  if (uHasContinentTex > 0.5) {
    surfCol = texture2D(uContinentTex, eqUv).rgb;
    float minC = min(surfCol.r, min(surfCol.g, surfCol.b));
    float polarMask = smoothstep(0.76, 0.88, abs(sn.y));
    isIce = max(smoothstep(0.60, 0.78, minC), polarMask * smoothstep(0.45, 0.65, minC));

    if (isOcean < 0.5) {
      // Derive land vs ocean directly from sampled equirectangular surface albedo
      float landSig = landSignalFromAlbedo(surfCol);
      isLand = smoothstep(0.02, 0.11, landSig) * (1.0 - isIce);

      // 4-tap coastline proximity for realistic coastal metropolitan city-light clusters
      vec2 du = vec2(0.0055, 0.0);
      vec2 dv = vec2(0.0, 0.0095);
      vec3 sL = texture2D(uContinentTex, vec2(fract(eqUv.x - du.x), eqUv.y)).rgb;
      vec3 sR = texture2D(uContinentTex, vec2(fract(eqUv.x + du.x), eqUv.y)).rgb;
      vec3 sU = texture2D(uContinentTex, vec2(eqUv.x, clamp(eqUv.y - dv.y, 0.002, 0.998))).rgb;
      vec3 sD = texture2D(uContinentTex, vec2(eqUv.x, clamp(eqUv.y + dv.y, 0.002, 0.998))).rgb;
      float nLand = (
        smoothstep(0.02, 0.11, landSignalFromAlbedo(sL)) +
        smoothstep(0.02, 0.11, landSignalFromAlbedo(sR)) +
        smoothstep(0.02, 0.11, landSignalFromAlbedo(sU)) +
        smoothstep(0.02, 0.11, landSignalFromAlbedo(sD))
      ) * 0.25;
      coastWeight = isLand * smoothstep(0.08, 0.72, 1.0 - nLand);
      habitable = isLand * (1.0 - isIce) * (1.0 - polarMask);
    } else {
      // Pure aquatic ocean world: specular sea everywhere except polar ice;
      // bioluminescent cyan reef-hub lights strictly on turquoise coral-shelf rings!
      isLand = 0.0;
      float cyanRatio = surfCol.g / max(surfCol.b, 0.05);
      float coralShelf = smoothstep(0.30, 0.56, surfCol.g) * smoothstep(0.58, 0.84, cyanRatio);
      float nonIce = (1.0 - smoothstep(0.52, 0.70, surfCol.r)) * (1.0 - polarMask);
      habitable = coralShelf * nonIce;
      coastWeight = habitable * smoothstep(0.42, 0.72, surfCol.g);
    }
  } else {
    // Graceful procedural spherical fallback before equirectangular texture finishes loading
    vec3 homeDir = vec3(
      cos(uMarkerLonLat.y) * sin(uMarkerLonLat.x),
      sin(uMarkerLonLat.y),
      cos(uMarkerLonLat.y) * cos(uMarkerLonLat.x)
    );
    float homeProx = smoothstep(0.76, 0.95, dot(sn, homeDir));
    float elev = fbm3(sn * 2.55 + vec3(1.4, -0.8, 2.1)) + homeProx * 0.24;
    float detail = fbm3(sn * 6.8 + vec3(8.2, 3.3, -4.1));
    float seaLevel = mix(0.515, 0.685, isOcean);
    isLand = smoothstep(seaLevel - 0.02, seaLevel + 0.025, elev);
    isIce = smoothstep(0.79, 0.90, abs(sn.y) + (detail - 0.5) * 0.14);

    vec3 lDeepSea  = vec3(0.04, 0.15, 0.36);
    vec3 lShelfSea = vec3(0.10, 0.44, 0.58);
    vec3 lCoast    = vec3(0.20, 0.48, 0.24);
    vec3 lHighland = vec3(0.56, 0.48, 0.28);
    vec3 lMountain = vec3(0.84, 0.86, 0.88);
    vec3 landSeaCol = mix(lDeepSea, lShelfSea, smoothstep(seaLevel - 0.16, seaLevel, elev));
    vec3 landGeoCol = mix(lCoast, lHighland, smoothstep(seaLevel + 0.05, seaLevel + 0.20, elev + detail * 0.09));
    landGeoCol = mix(landGeoCol, lMountain, smoothstep(seaLevel + 0.22, seaLevel + 0.34, elev));
    vec3 surfLand = mix(landSeaCol, landGeoCol, isLand);

    vec3 oAbyss = vec3(0.03, 0.12, 0.28);
    vec3 oRidge = vec3(0.07, 0.32, 0.48);
    vec3 oReef  = vec3(0.14, 0.66, 0.72);
    vec3 surfOcean = mix(oAbyss, oRidge, smoothstep(0.34, 0.56, elev));
    surfOcean = mix(surfOcean, oReef, smoothstep(0.56, 0.70, elev + homeProx * 0.12));

    surfCol = mix(surfLand, surfOcean, isOcean);
    surfCol = mix(surfCol, vec3(0.90, 0.95, 0.98), isIce);
    coastWeight = smoothstep(seaLevel - 0.01, seaLevel + 0.04, elev) * (1.0 - smoothstep(seaLevel + 0.05, seaLevel + 0.14, elev));
    habitable = mix(isLand * (1.0 - isIce), smoothstep(0.54, 0.70, elev + homeProx * 0.12) * (1.0 - isIce), isOcean);
    if (isOcean > 0.5) isLand = 0.0;
  }

  // Realistic multi-octave swirling atmospheric cloud wisps (Coriolis curl + soft cloud drop-shadows)
  vec3 snCloud = normalize(invTiltAndRot(n, uTilt, uRotY + uTime * 0.032));
  float latJet = sin(snCloud.y * 5.4) * 0.34;
  vec3 cWarp = vec3(
    fbm3(snCloud * 2.3 + vec3(4.1, 1.3, 2.7)) - 0.5,
    fbm3(snCloud * 2.3 + vec3(-2.8, 5.4, 1.9)) - 0.5,
    fbm3(snCloud * 2.3 + vec3(1.7, -3.6, 6.2)) - 0.5
  );
  vec3 cPos = snCloud + cWarp * 0.42 + vec3(latJet * snCloud.z, 0.0, -latJet * snCloud.x) * 0.28;
  float cMacro = fbm3(vec3(cPos.x * 2.7, cPos.y * 4.2, cPos.z * 2.7) + vec3(2.3, 0.5, 5.9));
  float cWisp = fbm3(cPos * 8.0 + vec3(-3.1, 2.7, 4.4));
  float cloudDensity = cMacro * 0.68 + cWisp * 0.32;
  float cloudMax = mix(0.75, 0.60, isOcean);
  float cloudCov = smoothstep(0.515, 0.77, cloudDensity) * cloudMax;

  // Soft sun-offset cloud shadow cast onto continents & oceans below
  vec3 sunInCloud = normalize(invTiltAndRot(sunDir, uTilt, uRotY + uTime * 0.032));
  vec3 cPosShadow = cPos - sunInCloud * 0.024;
  float cShMacro = fbm3(vec3(cPosShadow.x * 2.7, cPosShadow.y * 4.2, cPosShadow.z * 2.7) + vec3(2.3, 0.5, 5.9));
  float cloudShadow = smoothstep(0.525, 0.77, cShMacro) * cloudMax;

  // Day/night terminator lighting + ocean specular glint
  float ndotl = dot(n, sunDir);
  float dayLit = smoothstep(-0.08, 0.16, ndotl);
  float diffuse = max(ndotl, 0.0);
  vec3 halfV = normalize(sunDir + vec3(0.0, 0.0, 1.0));
  float waterSpecMask = (1.0 - isLand) * (1.0 - isIce) * (1.0 - cloudCov * 0.85);
  float spec = pow(max(dot(n, halfV), 0.0), 28.0) * waterSpecMask * dayLit * mix(0.36, 0.44, isOcean);

  float surfLight = 0.042 + 1.04 * pow(diffuse, 0.92) * dayLit;
  vec3 litSurf = surfCol * surfLight * (1.0 - cloudShadow * 0.28) + vec3(0.84, 0.94, 1.0) * spec;

  vec3 cloudDay = mix(vec3(0.98, 0.99, 1.0), vec3(0.90, 0.97, 1.0), isOcean * 0.48);
  vec3 cloudNight = vec3(0.035, 0.065, 0.14);
  vec3 cloudCol = mix(cloudNight, cloudDay, smoothstep(-0.10, 0.24, ndotl));
  vec3 col = mix(litSurf, cloudCol, cloudCov);

  // Tight, subtle sunset twilight scattering along day/night terminator (peaks on cloud wisps)
  float twilight = exp(-pow((ndotl + 0.01) * 8.2, 2.0));
  vec3 twilightCol = mix(vec3(0.18, 0.08, 0.03), vec3(0.08, 0.14, 0.22), isOcean * 0.72);
  col += twilightCol * twilight * (0.28 + 0.72 * cloudCov);

  // Clean night-side city lights STRICTLY inside dark hemisphere (ndotl < 0.02) & on habitable land/coral shelves
  float nightMask = smoothstep(0.02, -0.18, ndotl);
  if (nightMask > 0.001 && habitable > 0.01) {
    float regionMask = smoothstep(0.42, 0.72, fbm3(sn * 6.5 + vec3(3.4, -2.1, 7.8)));
    float hubCoarse = smoothstep(0.64, 0.86, vnoise3(sn * 26.0 + vec3(4.1, 8.7, 1.9)));
    float hubFine = smoothstep(0.73, 0.92, vnoise3(sn * 62.0 + vec3(13.2, 2.5, 9.8)));
    float cityPattern = clamp(hubCoarse * 0.65 + hubFine * 0.85, 0.0, 1.0) * (0.42 + 0.58 * regionMask);
    float cityDot = (cityPattern * 0.72 + coastWeight * (hubCoarse * 0.55 + hubFine * 0.95) * 0.88) * habitable;
    cityDot *= (1.0 - cloudCov * 0.62);
    vec3 cityWarm = mix(vec3(1.0, 0.74, 0.28), vec3(1.0, 0.92, 0.64), hubFine);
    vec3 cityAqua = mix(vec3(0.18, 0.88, 0.94), vec3(0.65, 1.0, 0.98), hubFine);
    vec3 cityTint = mix(cityWarm, cityAqua, isOcean);
    col += cityTint * clamp(cityDot, 0.0, 1.0) * nightMask * clamp(uCityIntensity, 0.0, 1.5);
  }

  // Crisp Rayleigh atmospheric blue Fresnel rim
  float fresnel = pow(1.0 - max(n.z, 0.0), 3.1);
  vec3 rimCol = mix(vec3(0.28, 0.68, 1.0), vec3(0.22, 0.84, 0.98), isOcean);
  float rimSun = 0.16 + 0.88 * smoothstep(-0.30, 0.62, ndotl);
  col += rimCol * fresnel * rimSun;

  // Smooth 1px anti-aliased limb blend into outer Rayleigh halo (zero jagged edge)
  float distToEdge = R - sqrt(r2);
  float limbAA = smoothstep(0.0, 0.0042, distToEdge);
  vec2 limbDirIn = normalize(p + vec2(1e-5, 0.0));
  float limbSunIn = clamp(dot(vec3(limbDirIn, 0.22), sunDir) * 0.68 + 0.42, 0.10, 1.0);
  vec3 edgeAtmoCol = spaceCol + atmoHaloCol * 0.96 * limbSunIn;
  col = mix(edgeAtmoCol, col, limbAA);

  // Subtle 4x4 Bayer micro-dither (eliminates 8-bit gradient banding)
  col += (bayer - 0.5) * (1.8 / 255.0);

  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

  // =========================================================================
  // WebGL Support Guard & Safe Filter Factory Wrapper
  // =========================================================================
  let boundRenderer = null;

  function isWebGLAvailable(appOrRenderer) {
    if (typeof window === 'undefined' || typeof window.PIXI === 'undefined' || !window.PIXI.Filter) {
      return false;
    }
    const target = appOrRenderer || boundRenderer;
    if (target) {
      const r = target.renderer || target;
      if (r && r.type !== undefined && window.PIXI.RENDERER_TYPE) {
        return r.type === window.PIXI.RENDERER_TYPE.WEBGL;
      }
    }
    if (window.PIXI.utils && typeof window.PIXI.utils.isWebGLSupported === 'function') {
      try {
        return !!window.PIXI.utils.isWebGLSupported();
      } catch (_) {
        return false;
      }
    }
    return true;
  }

  function safeCreateFilter(fragSrc, uniforms, opts) {
    const rendererHint = opts && (opts.renderer || opts.app);
    if (!isWebGLAvailable(rendererHint)) {
      return null;
    }
    try {
      const filter = new window.PIXI.Filter(undefined, fragSrc, uniforms);
      filter.resolution = 1;
      filter.autoFit = false;
      return filter;
    } catch (err) {
      if (typeof console !== 'undefined' && console.warn) {
        console.warn('[STARFIRE_WORLD_SHADERS] Failed to create WebGL filter:', err);
      }
      return null;
    }
  }

  // =========================================================================
  // Factory 1: BayerCloudFogFilter
  // =========================================================================
  function createBayerCloudFogFilter(fogTex, opts) {
    const o = opts || {};
    const wind = o.wind || [0.018, 0.006];
    const uniforms = {
      uFogMask: fogTex || (window.PIXI && window.PIXI.Texture ? window.PIXI.Texture.WHITE : null),
      uTime: typeof o.time === 'number' ? o.time : 0.0,
      uWind: new Float32Array([wind[0], wind[1]]),
      uIsOcean: o.isOcean ? 1.0 : 0.0,
      uOpacity: typeof o.opacity === 'number' ? o.opacity : 1.0,
      uPixelSize: typeof o.pixelSize === 'number' ? o.pixelSize : 1.0,
      uMapRect: new Float32Array(o.mapRect || [0, 0, 0, 0])
    };
    const filter = safeCreateFilter(BAYER_CLOUD_FOG_FRAG, uniforms, o);
    if (!filter) return null;

    filter.shaderName = 'BayerCloudFogFilter';
    filter.setFogTexture = function (tex) {
      if (tex) filter.uniforms.uFogMask = tex;
    };
    filter.setOcean = function (isOcean) {
      filter.uniforms.uIsOcean = isOcean ? 1.0 : 0.0;
    };
    filter.setTime = function (t) {
      filter.uniforms.uTime = t;
    };
    filter.setOpacity = function (v) {
      filter.uniforms.uOpacity = v;
    };
    filter.syncCamera = function (camera) {
      if (!camera || typeof camera.worldToScreen !== 'function') {
        filter.uniforms.uMapRect[2] = 0;
        filter.uniforms.uMapRect[3] = 0;
        return;
      }
      const tl = camera.worldToScreen(0, 0);
      filter.uniforms.uMapRect[0] = tl.x;
      filter.uniforms.uMapRect[1] = tl.y;
      filter.uniforms.uMapRect[2] = camera.worldW * camera.zoom;
      filter.uniforms.uMapRect[3] = camera.worldH * camera.zoom;
    };
    return filter;
  }

  // =========================================================================
  // Factory 2: PixelWaterFilter
  // =========================================================================
  function createPixelWaterFilter(opts) {
    const o = opts || {};
    const uniforms = {
      uTime: typeof o.time === 'number' ? o.time : 0.0,
      uPixelSize: typeof o.pixelSize === 'number' ? o.pixelSize : 1.0,
      uIsOcean: o.isOcean ? 1.0 : 0.0,
      uStrength: typeof o.strength === 'number' ? o.strength : 0.78,
      uAutoMask: o.autoMask ? 1.0 : 0.0
    };
    const filter = safeCreateFilter(PIXEL_WATER_FRAG, uniforms, o);
    if (!filter) return null;

    filter.shaderName = 'PixelWaterFilter';
    filter.setTime = function (t) { filter.uniforms.uTime = t; };
    filter.setOcean = function (isOcean) { filter.uniforms.uIsOcean = isOcean ? 1.0 : 0.0; };
    filter.setStrength = function (s) { filter.uniforms.uStrength = s; };
    filter.setAutoMask = function (enabled) { filter.uniforms.uAutoMask = enabled ? 1.0 : 0.0; };
    return filter;
  }

  // =========================================================================
  // Factory 3: SeasonLightFilter
  // =========================================================================
  function createSeasonLightFilter(opts) {
    const o = opts || {};
    const uniforms = {
      uSeason: typeof o.season === 'number' ? o.season : 0.5,
      uWarmBoost: typeof o.warmBoost === 'number' ? o.warmBoost : 0.0,
      uIsOcean: o.isOcean ? 1.0 : 0.0,
      uVignette: typeof o.vignette === 'number' ? o.vignette : 0.16,
      uTime: typeof o.time === 'number' ? o.time : 0.0
    };
    const filter = safeCreateFilter(SEASON_LIGHT_FRAG, uniforms, o);
    if (!filter) return null;

    filter.shaderName = 'SeasonLightFilter';
    filter.setSeason = function (sp) { filter.uniforms.uSeason = sp; };
    filter.setWarmBoost = function (w) { filter.uniforms.uWarmBoost = w; };
    filter.setOcean = function (isOcean) { filter.uniforms.uIsOcean = isOcean ? 1.0 : 0.0; };
    filter.setTime = function (t) { filter.uniforms.uTime = t; };
    return filter;
  }

  // =========================================================================
  // Factory 4: EraDissolveFilter
  // =========================================================================
  function createEraDissolveFilter(opts) {
    const o = opts || {};
    const center = o.center || [0.5, 0.5];
    const hasFrom = !!o.fromTex;
    const uniforms = {
      uFromTex: o.fromTex || (window.PIXI && window.PIXI.Texture ? window.PIXI.Texture.WHITE : null),
      uHasFromTex: hasFrom ? 1.0 : 0.0,
      uProgress: typeof o.progress === 'number' ? o.progress : 0.0,
      uCenter: new Float32Array([center[0], center[1]]),
      uIsOcean: o.isOcean ? 1.0 : 0.0,
      uPixelSize: typeof o.pixelSize === 'number' ? o.pixelSize : 2.0,
      uMode: o.mode === 'dive' || o.mode === 1 ? 1.0 : 0.0
    };
    const filter = safeCreateFilter(ERA_DISSOLVE_FRAG, uniforms, o);
    if (!filter) return null;

    filter.shaderName = 'EraDissolveFilter';
    filter.setFromTexture = function (tex) {
      if (tex) {
        filter.uniforms.uFromTex = tex;
        filter.uniforms.uHasFromTex = 1.0;
      } else {
        filter.uniforms.uFromTex = window.PIXI.Texture.WHITE;
        filter.uniforms.uHasFromTex = 0.0;
      }
    };
    filter.setProgress = function (p) { filter.uniforms.uProgress = p; };
    filter.setCenter = function (cx, cy) {
      filter.uniforms.uCenter[0] = cx;
      filter.uniforms.uCenter[1] = cy;
    };
    filter.setOcean = function (isOcean) { filter.uniforms.uIsOcean = isOcean ? 1.0 : 0.0; };
    filter.setMode = function (mode) { filter.uniforms.uMode = (mode === 'dive' || mode === 1) ? 1.0 : 0.0; };
    return filter;
  }

  // =========================================================================
  // Factory 5: PlanetSphereFilter
  // =========================================================================
  function createPlanetSphereFilter(opts) {
    const o = opts || {};
    const sun = o.sunDir || [0.74, 0.28, 0.61];
    const marker = o.markerLonLat || [0.0, 0.22];
    const hasTex = !!o.continentTex;
    const uniforms = {
      uContinentTex: o.continentTex || (window.PIXI && window.PIXI.Texture ? window.PIXI.Texture.WHITE : null),
      uHasContinentTex: hasTex ? 1.0 : 0.0,
      uTime: typeof o.time === 'number' ? o.time : 0.0,
      uRotY: typeof o.rotY === 'number' ? o.rotY : -0.18,
      uTilt: typeof o.tilt === 'number' ? o.tilt : 0.24,
      uSunDir: new Float32Array([sun[0], sun[1], sun[2]]),
      uIsOcean: o.isOcean ? 1.0 : 0.0,
      uPlanetRadius: typeof o.planetRadius === 'number' ? o.planetRadius : 0.39,
      uCityIntensity: typeof o.cityIntensity === 'number' ? o.cityIntensity : 0.90,
      uMarkerLonLat: new Float32Array([marker[0], marker[1]])
    };
    const filter = safeCreateFilter(PLANET_SPHERE_FRAG, uniforms, o);
    if (!filter) return null;

    filter.shaderName = 'PlanetSphereFilter';
    filter.setTime = function (t) { filter.uniforms.uTime = t; };
    filter.setRotY = function (r) { filter.uniforms.uRotY = r; };
    filter.setOcean = function (isOcean) { filter.uniforms.uIsOcean = isOcean ? 1.0 : 0.0; };
    filter.setCityIntensity = function (v) { filter.uniforms.uCityIntensity = v; };
    filter.setContinentTexture = function (tex) {
      if (tex && tex.baseTexture && tex.baseTexture.valid) {
        filter.uniforms.uContinentTex = tex;
        filter.uniforms.uHasContinentTex = 1.0;
      } else {
        filter.uniforms.uContinentTex = window.PIXI.Texture.WHITE;
        filter.uniforms.uHasContinentTex = 0.0;
      }
    };
    return filter;
  }

  window.STARFIRE_WORLD_SHADERS = {
    setRenderer: function (r) { boundRenderer = r; },
    isWebGLAvailable: isWebGLAvailable,
    createBayerCloudFogFilter: createBayerCloudFogFilter,
    createPixelWaterFilter: createPixelWaterFilter,
    createSeasonLightFilter: createSeasonLightFilter,
    createEraDissolveFilter: createEraDissolveFilter,
    createPlanetSphereFilter: createPlanetSphereFilter,
    BayerCloudFogFilter: createBayerCloudFogFilter,
    PixelWaterFilter: createPixelWaterFilter,
    SeasonLightFilter: createSeasonLightFilter,
    EraDissolveFilter: createEraDissolveFilter,
    PlanetSphereFilter: createPlanetSphereFilter,
    SOURCES: {
      BAYER_CLOUD_FOG_FRAG: BAYER_CLOUD_FOG_FRAG,
      PIXEL_WATER_FRAG: PIXEL_WATER_FRAG,
      SEASON_LIGHT_FRAG: SEASON_LIGHT_FRAG,
      ERA_DISSOLVE_FRAG: ERA_DISSOLVE_FRAG,
      PLANET_SPHERE_FRAG: PLANET_SPHERE_FRAG
    }
  };
})();
