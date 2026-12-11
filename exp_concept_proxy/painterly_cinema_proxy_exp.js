/**
 * Starfire (《星火》) — Style E Cinema 4-Plane Depth + Weather + Camera Language Experiment
 * ========================================================================================
 * Strictly isolated standalone WebGL2/PixiJS v7 experiment engine.
 * - Single shared PIXI.Application & single active WebGL2 ticker (ALWAYS === 1!)
 * - True 4-plane multi-plane parallax camera (0.15x / 0.42x / 1.00x / 1.38x)
 *   with inter-layer volumetric valley mist, slanted Tyndall god-rays, and soaring birds
 *   physically sandwiched between Plane 1 (far mountains) and Plane 2 (midground Bronze City).
 * - Seamless 0.55s GPU radial-blur depth-of-field dive between L2 Valley & L3 River Harbor
 *   (enableL3Actors: false, preserving 60fps physical micro-motion + 1.40x L3 FG framing).
 * - True 5-weather system (clear / rain / storm / snow / autumn) 100% synced across L2 & L3.
 * - Road-spline miniature caravans & night lanterns (depth-occluded, zero-spoiler gated).
 * - Multi-pass warm-gold HDR Bloom, optional micro tilt-shift DoF, 2.5% oil-canvas linen grain.
 * - Wonder Reveal Ceremony (1.8s push-in + golden Starfire pillar) + Raid & Festival events.
 * - Instant A/B comparison toggle: Cinema 4-Plane Full FX <-> Legacy Single-Layer Baseline.
 */
(function (global) {
  'use strict';

  // =========================================================================
  // 1. SHARED GLSL VERTEX SHADER & MATH HELPERS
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

  const GLSL_NOISE = `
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
  `;

  const REVEAL_MASK_FN = `
    float evalRevealMask(vec2 localUv, float progress, float seed, out float edgeBand) {
      if (progress >= 0.999) {
        edgeBand = 0.0;
        return 1.0;
      }
      if (progress <= 0.001) {
        edgeBand = 0.0;
        return 0.0;
      }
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

  // =========================================================================
  // 2. G-BUFFER DYNAMIC ZONE COMPOSITORS (ZERO-COPY REUSE OF BRONZE_LAND!)
  // =========================================================================
  const CHANNEL_COMP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uPrevTex;
    uniform sampler2D uZoneTex;
    uniform vec4  uZoneRect;
    uniform float uProgress;
    uniform float uSeed;
    uniform int   uMode;
    ${GLSL_NOISE}
    ${REVEAL_MASK_FN}

    void main(void) {
      vec4 prev = texture2D(uPrevTex, vUv);
      vec2 loc = (vUv - uZoneRect.xy) / uZoneRect.zw;
      if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0 || uProgress <= 0.001) {
        gl_FragColor = prev;
        return;
      }
      vec4 zt = texture2D(uZoneTex, loc);
      float edgeBand = 0.0;
      float rMask = evalRevealMask(loc, uProgress, uSeed, edgeBand);
      float a = clamp(zt.a * rMask, 0.0, 1.0);

      if (uMode == 0) {
        vec3 col = mix(prev.rgb, zt.rgb, a);
        col += vec3(0.95, 0.72, 0.30) * (edgeBand * zt.a * 0.28);
        gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
      } else if (uMode == 1) {
        vec3 nPrev = prev.rgb * 2.0 - 1.0;
        vec3 nZone = zt.rgb * 2.0 - 1.0;
        vec3 nOut = normalize(mix(nPrev, nZone, a));
        gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
      } else if (uMode == 2) {
        vec3 emi = mix(prev.rgb, zt.rgb, a);
        emi += vec3(1.0, 0.72, 0.24) * (edgeBand * zt.a * 0.24);
        gl_FragColor = vec4(clamp(emi, 0.0, 1.0), 1.0);
      } else {
        float wBlend = smoothstep(0.18, 0.52, a);
        gl_FragColor = vec4(mix(prev.rgb, zt.rgb, wBlend), 1.0);
      }
    }
  `;

  const DEPTH_COMP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uPrevDepth;
    uniform sampler2D uZoneDepth;
    uniform vec4  uZoneRect;
    uniform float uProgress;
    uniform float uSeed;
    ${GLSL_NOISE}
    ${REVEAL_MASK_FN}

    void main(void) {
      vec4 prev = texture2D(uPrevDepth, vUv);
      vec2 loc = (vUv - uZoneRect.xy) / uZoneRect.zw;
      if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0 || uProgress <= 0.001) {
        gl_FragColor = prev;
        return;
      }
      vec4 zd = texture2D(uZoneDepth, loc);
      float edgeBand = 0.0;
      float rMask = evalRevealMask(loc, uProgress, uSeed, edgeBand);
      float effA = zd.a * rMask;
      float dPrev = unpackRG16(prev.rgb);
      float dZone = unpackRG16(zd.rgb);
      float dOut = (effA > 0.34) ? dZone : dPrev;
      gl_FragColor = vec4(packRG16(dOut), 0.0, 1.0);
    }
  `;

  // =========================================================================
  // 3. PLANE 0: DYNAMIC OIL SKYBOX + STARS + DUAL-LAYER DRIFTING CLOUDS + FORKED LIGHTNING
  // =========================================================================
  const PLANE0_SKY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uCloudTex;
    uniform float uTime;
    uniform vec2  uParallaxPx;       // Plane 0 parallax offset in UV space
    uniform vec3  uSkyZenith;        // Linear RGB zenith sky color
    uniform vec3  uSkyHorizon;       // Linear RGB horizon sky color
    uniform vec3  uSunGlowCol;       // Linear RGB sun/dusk horizon glow
    uniform vec2  uSunScreenPos;     // Sun/moon anchor in upper sky UV
    uniform vec3  uCloudLitCol;      // Linear RGB cloud lit top tint
    uniform vec3  uCloudShdCol;      // Linear RGB cloud underside tint
    uniform float uCloudOpacity;     // Cloud coverage intensity
    uniform float uNightFactor;      // 0=day .. 1=night
    uniform float uStormFactor;      // 0..1 storm overcast density
    uniform float uRainFactor;       // 0..1 rain overcast density
    uniform float uSnowFactor;       // 0..1 winter pale overcast
    uniform float uRaidFactor;       // 0..1 brooding war sky
    uniform float uLightningFlash;   // 0..1 flash pulse
    uniform float uBoltX;            // Horizontal UV of active lightning bolt
    uniform float uBoltSeed;         // Random bolt shape seed

    ${GLSL_NOISE}

    // Crisp piece-wise jagged fractal lightning path helper
    float boltOffset(float t, float seed) {
      float s1 = floor(t * 7.0);
      float f1 = fract(t * 7.0);
      float j1 = mix(hash21(vec2(s1, seed)) - 0.5, hash21(vec2(s1 + 1.0, seed)) - 0.5, f1);
      float s2 = floor(t * 21.0);
      float f2 = fract(t * 21.0);
      float j2 = mix(hash21(vec2(s2, seed + 19.3)) - 0.5, hash21(vec2(s2 + 1.0, seed + 19.3)) - 0.5, f2);
      return j1 * 0.048 + j2 * 0.015;
    }

    void main(void) {
      vec2 uv = vUv + uParallaxPx;
      float skyT = clamp(uv.y / 0.25, 0.0, 1.0);
      vec3 sky = mix(uSkyZenith, uSkyHorizon, pow(skyT, 0.78));

      // Rich solar/dusk horizon radiance (strictly suppressed under rain/storm/snow/raid overcast!)
      vec2 dSun = vec2((uv.x - uSunScreenPos.x) * 1.45, (uv.y - uSunScreenPos.y) * 2.4);
      float sunHalo = exp(-dot(dSun, dSun) * 3.8);
      float sunCore = exp(-dot(dSun, dSun) * 38.0);
      float clearVis = clamp(1.0 - uStormFactor * 0.98 - uRainFactor * 0.92 - uSnowFactor * 0.88 - uRaidFactor * 0.82, 0.02, 1.0);
      sky += uSunGlowCol * (sunHalo * 0.52 + sunCore * 0.45) * clearVis * (1.0 - uNightFactor * 0.68);

      // Brooding dull crimson-ember horizon glow during Raid war alert
      if (uRaidFactor > 0.01) {
        float warBand = smoothstep(0.02, 0.22, uv.y) * smoothstep(0.30, 0.14, uv.y);
        float warNoise = 0.65 + 0.35 * fbm2(vec2(uv.x * 5.0 - uTime * 0.02, uv.y * 8.0));
        sky += vec3(0.34, 0.085, 0.030) * (warBand * warNoise * uRaidFactor * 0.72);
      }

      // Subtle starry night sky (strictly in upper sky during clear/autumn nights!)
      float starVis = smoothstep(0.50, 0.94, uNightFactor) * clamp(1.0 - uStormFactor * 0.98 - uRainFactor * 0.92 - uSnowFactor * 0.82 - uRaidFactor * 0.75, 0.0, 1.0);
      if (starVis > 0.01 && uv.y < 0.22) {
        vec2 starGrid = uv * vec2(220.0, 124.0);
        vec2 cell = floor(starGrid);
        vec2 f = fract(starGrid) - 0.5;
        float rnd = hash21(cell);
        if (rnd > 0.956) {
          vec2 jitter = vec2(hash21(cell + 13.7) - 0.5, hash21(cell + 29.1) - 0.5) * 0.55;
          float d = length(f - jitter);
          float twinkle = 0.55 + 0.45 * sin(uTime * (2.2 + rnd * 5.0) + rnd * 90.0);
          float mag = smoothstep(0.956, 0.998, rnd);
          float star = exp(-d * d * 42.0) * twinkle * (0.48 + 0.92 * mag) * smoothstep(0.20, 0.02, uv.y);
          vec3 starCol = mix(vec3(0.74, 0.86, 1.0), vec3(1.0, 0.92, 0.76), hash21(cell + 7.1));
          sky += starCol * star * starVis * 1.25;
        }
      }

      // Localized internal thunderhead glow RIGHT around the lightning strike (keeps the rest of the storm sky DARK!)
      float localFlashGlow = 0.0;
      if (uLightningFlash > 0.01) {
        float lx = (uv.x - uBoltX) * 4.2;
        float ly = (uv.y - 0.08) * 6.5;
        localFlashGlow = exp(-(lx * lx * 1.45 + ly * ly * 1.35)) * uLightningFlash;
        sky += vec3(0.26, 0.36, 0.68) * (localFlashGlow * 0.78);
      }

      // Dual-layer cross-speed drifting thick impasto oil clouds (horizontal seamless repeat!)
      float cloudSpd = 1.0 + uStormFactor * 2.2 + uRainFactor * 0.85 + uRaidFactor * 0.9;
      float bandA = clamp((uv.y + 0.015) / 0.23, 0.0, 1.0);
      vec2 cUvA = vec2(fract(uv.x * 0.85 + uTime * 0.0042 * cloudSpd + 0.37), bandA);
      vec4 rawA = texture2D(uCloudTex, cUvA);
      float cMaskA = rawA.a * smoothstep(0.25, 0.14, uv.y) * smoothstep(-0.02, 0.015, uv.y);

      float bandB = clamp((uv.y - 0.004) / 0.20, 0.0, 1.0);
      vec2 cUvB = vec2(fract(uv.x * 1.08 + uTime * 0.0086 * cloudSpd), bandB);
      vec4 rawB = texture2D(uCloudTex, cUvB);
      float cMaskB = rawB.a * smoothstep(0.23, 0.12, uv.y) * smoothstep(-0.01, 0.015, uv.y);

      // In rain/storm/snow/raid, thicken cloud deck seamlessly across the entire sky so zero sunny gaps peek through!
      float heavyDeck = clamp(uStormFactor * 0.92 + uRainFactor * 0.78 + uSnowFactor * 0.65 + uRaidFactor * 0.68, 0.0, 0.95);
      float deckNoise = fbm2(vec2(uv.x * 6.5 + uTime * 0.025 * cloudSpd, uv.y * 14.0));
      if (heavyDeck > 0.01) {
        vec3 deckCol = mix(uCloudShdCol, uCloudLitCol, smoothstep(0.24, 0.78, deckNoise));
        deckCol += vec3(0.28, 0.40, 0.72) * (localFlashGlow * (0.28 + 0.52 * deckNoise));
        sky = mix(sky, deckCol, heavyDeck * smoothstep(0.26, 0.04, uv.y) * 0.84);
      }

      vec3 cLinA = pow(max(rawA.rgb, vec3(0.0)), vec3(2.2));
      float cLumA = dot(cLinA, vec3(0.299, 0.587, 0.114));
      vec3 cColA = mix(uCloudShdCol, uCloudLitCol, smoothstep(0.20, 0.80, cLumA));
      float sunNearA = exp(-pow((uv.x - uSunScreenPos.x) * 2.0, 2.0));
      cColA += uSunGlowCol * (sunNearA * 0.34 * smoothstep(0.35, 0.85, cLumA) * clearVis * (1.0 - uNightFactor * 0.65));
      if (localFlashGlow > 0.005) {
        // Under-lit cloud edges near the lightning bolt ONLY!
        float edgeA = smoothstep(0.18, 0.72, cLumA);
        cColA += vec3(0.38, 0.54, 0.96) * (localFlashGlow * (0.18 + 0.72 * edgeA));
      }
      sky = mix(sky, cColA, clamp(cMaskA * uCloudOpacity * 0.76, 0.0, 0.92));

      vec3 cLinB = pow(max(rawB.rgb, vec3(0.0)), vec3(2.2));
      float cLumB = dot(cLinB, vec3(0.299, 0.587, 0.114));
      vec3 cColB = mix(uCloudShdCol * 0.88, uCloudLitCol * 1.06, smoothstep(0.18, 0.78, cLumB));
      float sunNearB = exp(-pow((uv.x - uSunScreenPos.x) * 2.2, 2.0));
      cColB += uSunGlowCol * (sunNearB * 0.42 * smoothstep(0.32, 0.82, cLumB) * clearVis * (1.0 - uNightFactor * 0.68));
      if (localFlashGlow > 0.005) {
        float edgeB = smoothstep(0.16, 0.70, cLumB);
        cColB += vec3(0.46, 0.64, 1.12) * (localFlashGlow * (0.22 + 0.88 * edgeB));
      }
      sky = mix(sky, cColB, clamp(cMaskB * uCloudOpacity * 0.90, 0.0, 0.96));

      // RAZOR-SHARP FORKED LIGHTNING BOLT tearing down through dark storm clouds!
      if (uLightningFlash > 0.06 && uv.y < 0.26) {
        float tBolt = clamp(uv.y / 0.22, 0.0, 1.0);
        float mainX = uBoltX + boltOffset(tBolt, uBoltSeed) + (tBolt - 0.35) * 0.036;
        float dMain = abs(uv.x - mainX);
        float coreMain = exp(-dMain * dMain * 460000.0) * 10.5 + exp(-dMain * dMain * 36000.0) * 1.45;
        float haloMain = exp(-dMain * dMain * 2200.0) * 0.44;

        // Right primary fork (branches at t=0.20 -> 0.88)
        float f1T = clamp((tBolt - 0.20) / 0.68, 0.0, 1.0);
        float f1Mask = smoothstep(0.18, 0.23, tBolt) * smoothstep(0.92, 0.60, tBolt);
        float f1X = mainX + f1T * 0.072 + boltOffset(f1T, uBoltSeed + 7.1) * 0.58;
        float dF1 = abs(uv.x - f1X);
        float boltF1 = (exp(-dF1 * dF1 * 760000.0) * 6.0 + exp(-dF1 * dF1 * 56000.0) * 0.88) * f1Mask;

        // Left secondary fork (branches at t=0.34 -> 0.94)
        float f2T = clamp((tBolt - 0.34) / 0.60, 0.0, 1.0);
        float f2Mask = smoothstep(0.32, 0.38, tBolt) * smoothstep(0.96, 0.66, tBolt);
        float f2X = mainX - f2T * 0.060 + boltOffset(f2T, uBoltSeed + 15.7) * 0.52;
        float dF2 = abs(uv.x - f2X);
        float boltF2 = (exp(-dF2 * dF2 * 920000.0) * 4.8 + exp(-dF2 * dF2 * 68000.0) * 0.66) * f2Mask;

        // Upper-left twig fork (branches at t=0.12 -> 0.50)
        float f3T = clamp((tBolt - 0.12) / 0.38, 0.0, 1.0);
        float f3Mask = smoothstep(0.10, 0.15, tBolt) * smoothstep(0.54, 0.32, tBolt);
        float f3X = mainX - f3T * 0.042 + boltOffset(f3T, uBoltSeed + 23.4) * 0.38;
        float dF3 = abs(uv.x - f3X);
        float boltF3 = (exp(-dF3 * dF3 * 1100000.0) * 3.6 + exp(-dF3 * dF3 * 82000.0) * 0.48) * f3Mask;

        float boltFade = smoothstep(0.0, 0.010, uv.y) * smoothstep(0.25, 0.16, uv.y);
        float fPow = smoothstep(0.06, 0.42, uLightningFlash);
        vec3 boltCoreCol = vec3(1.20, 1.32, 2.05);
        vec3 boltHaloCol = vec3(0.42, 0.58, 1.38);
        sky += (boltCoreCol * (coreMain + boltF1 + boltF2 + boltF3) + boltHaloCol * haloMain) * boltFade * fPow;
      }

      gl_FragColor = vec4(encodeHDR(sky), 1.0);
    }
  `;

  // =========================================================================
  // 4. PLANE 1: DISTANT MOUNTAINS (0.42x PARALLAX, OVERSCANNED, WEATHER-REACTIVE)
  // =========================================================================
  const PLANE1_MOUNTAIN_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uMtnTex;
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uRimStrength;
    uniform vec3  uFogColor;
    uniform float uFogStrength;
    uniform float uNightFactor;
    uniform float uSnowFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uBoltX;
    uniform float uDofSoft;
    uniform vec2  uTexelSize;

    ${GLSL_NOISE}

    void main(void) {
      vec4 raw = texture2D(uMtnTex, vUv);
      if (raw.a < 0.01) discard;

      vec3 srgb = raw.rgb;
      if (uDofSoft > 0.01) {
        vec2 o = uTexelSize * (1.25 * uDofSoft);
        vec3 b = raw.rgb * 0.36
               + texture2D(uMtnTex, vUv + vec2( o.x,  0.0)).rgb * 0.16
               + texture2D(uMtnTex, vUv + vec2(-o.x,  0.0)).rgb * 0.16
               + texture2D(uMtnTex, vUv + vec2( 0.0,  o.y)).rgb * 0.16
               + texture2D(uMtnTex, vUv + vec2( 0.0, -o.y)).rgb * 0.16;
        srgb = mix(raw.rgb, b, 0.58 * uDofSoft);
      }

      vec3 albLin = pow(max(srgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float litW = smoothstep(0.05, 0.50, lum);
      vec3 grade = mix(uShadowTint, uKeyTint, litW);
      vec3 col = albLin * grade;

      // Autumn crisp warm russet sunlit ridges contrasting cool cobalt shadows
      if (uAutumnFactor > 0.01) {
        vec3 autMtn = mix(vec3(0.84, 0.88, 1.04), vec3(1.18, 0.84, 0.62), litW);
        col *= mix(vec3(1.0), autMtn, uAutumnFactor * 0.72);
      }

      // Smooth alpine winter snow blankets on upper mountain slopes & ridges
      if (uSnowFactor > 0.01) {
        float lUp = dot(pow(max(texture2D(uMtnTex, clamp(vUv - vec2(0.0, uTexelSize.y * 5.0), 0.0, 1.0)).rgb, vec3(0.0)), vec3(2.2)), vec3(0.299, 0.587, 0.114));
        float lDn = dot(pow(max(texture2D(uMtnTex, clamp(vUv + vec2(0.0, uTexelSize.y * 6.0), 0.0, 1.0)).rgb, vec3(0.0)), vec3(2.2)), vec3(0.299, 0.587, 0.114));
        float slope = smoothstep(-0.02, 0.09, (lum - lDn) * 0.85 + (lum - lUp) * 0.25) + smoothstep(0.18, 0.46, lum) * 0.72;
        float elev = smoothstep(0.82, 0.16, vUv.y);
        float snowNoise = fbm2(vUv * vec2(18.0, 11.0));
        float snowW = smoothstep(0.32, 0.78, slope * (0.62 + 0.58 * elev) * (0.76 + 0.42 * snowNoise)) * uSnowFactor;
        vec3 snowLit = mix(vec3(0.76, 0.86, 1.00), vec3(0.13, 0.22, 0.40), uNightFactor);
        vec3 snowShd = mix(vec3(0.34, 0.48, 0.70), vec3(0.06, 0.11, 0.24), uNightFactor);
        vec3 snowCol = mix(snowShd, snowLit, smoothstep(0.10, 0.48, lum));
        col *= mix(vec3(1.0), vec3(0.58, 0.74, 0.96), uSnowFactor * 0.65);
        col = mix(col, snowCol, clamp(snowW * 0.82, 0.0, 0.86));
      }

      // Overcast desaturation & moody darkening in Rain / Storm / Raid
      float overcastMix = clamp(uRainFactor * 0.76 + uStormFactor * 0.88 + uRaidFactor * 0.82, 0.0, 1.0);
      if (overcastMix > 0.01) {
        float cLum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = mix(col, vec3(cLum), overcastMix * 0.46);
        vec3 moodTint = vec3(1.0);
        moodTint = mix(moodTint, vec3(0.48, 0.58, 0.72), uRainFactor * 0.85);
        moodTint = mix(moodTint, vec3(0.24, 0.33, 0.50), uStormFactor * 0.92);
        moodTint = mix(moodTint, vec3(0.34, 0.26, 0.26), uRaidFactor * 0.90);
        col *= moodTint;
      }

      // Soft warm backlit ridge scatter strictly in clear golden hour (NEVER draws a white neon wire!)
      float aAbove = texture2D(uMtnTex, clamp(vUv - vec2(0.0, uTexelSize.y * 4.0), 0.0, 1.0)).a;
      float ridgeRim = smoothstep(0.12, 0.85, raw.a - aAbove);
      float clearRimGate = clamp(1.0 - uRainFactor * 0.94 - uStormFactor * 1.0 - uRaidFactor * 0.90, 0.0, 1.0);
      col += uRimColor * (ridgeRim * (0.08 + 0.24 * uRimStrength) * clearRimGate);

      // Atmospheric perspective haze matching weather fog color
      float farHaze = clamp(uFogStrength * 1.18 + uRainFactor * 0.32 + uSnowFactor * 0.26 + uStormFactor * 0.26 + uRaidFactor * 0.22, 0.0, 0.74);
      col = mix(col, uFogColor, farHaze);

      // Soft volumetric atmospheric backlight on mountain slopes directly beneath the lightning strike (ZERO neon edge outline!)
      if (uLightningFlash > 0.01) {
        float lNear = exp(-pow((vUv.x - uBoltX) * 3.0, 2.0));
        float upperSlope = smoothstep(0.42, 0.09, vUv.y);
        col += vec3(0.36, 0.52, 0.96) * (uLightningFlash * lNear * upperSlope * (0.08 + 0.22 * litW));
      }

      vec3 enc = encodeHDR(col);
      gl_FragColor = vec4(enc * raw.a, raw.a);
    }
  `;

  // =========================================================================
  // 5A. LAYER 1.5A: INTER-LAYER VOLUMETRIC VALLEY MIST / CLOUD SEA (NORMAL BLEND)
  //     (PHYSICALLY SANDWICHED BETWEEN PLANE 1 MOUNTAINS & PLANE 2 BRONZE CITY!)
  // =========================================================================
  const INTER_MIST_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform float uTime;
    uniform vec3  uMistColor;
    uniform float uMistDensity;
    uniform float uNightFactor;
    uniform float uStormFactor;
    uniform float uRainFactor;
    uniform float uSnowFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uBoltX;

    ${GLSL_NOISE}

    void main(void) {
      // Sculpted luminous valley mist & cloud-sea hugging the visible canyon passes (y = 0.08..0.40)
      float vBand = smoothstep(0.068, 0.160, vUv.y) * smoothstep(0.42, 0.22, vUv.y);
      if (vBand < 0.004 || uMistDensity < 0.01) discard;

      float notchL = exp(-pow((vUv.x - 0.21) / 0.16, 2.0));
      float notchC = exp(-pow((vUv.x - 0.50) / 0.28, 2.0)) * 0.82;
      float notchR = exp(-pow((vUv.x - 0.81) / 0.17, 2.0));
      float pool = 0.50 + 0.68 * clamp(notchL + notchC + notchR, 0.0, 1.35);

      float spd = 1.0 + uStormFactor * 2.0 + uRainFactor * 0.8 + uSnowFactor * 0.6;
      vec2 mUv1 = vec2(vUv.x * 4.2 - uTime * 0.019 * spd, vUv.y * 9.8 + sin(vUv.x * 6.5) * 0.18);
      vec2 mUv2 = vec2(vUv.x * 8.0 - uTime * 0.032 * spd + 3.1, vUv.y * 14.5 - uTime * 0.008);
      float m1 = fbm2(mUv1);
      float m2 = fbm2(mUv2);
      float wisps = smoothstep(0.20, 0.78, m1 * 0.60 + m2 * 0.40);

      float mistA = clamp(vBand * pool * wisps * uMistDensity, 0.0, 0.78);
      if (mistA < 0.004) discard;

      vec3 mCol = uMistColor;
      if (uLightningFlash > 0.01) {
        float lNear = exp(-pow((vUv.x - uBoltX) * 2.8, 2.0));
        mCol += vec3(0.32, 0.48, 0.92) * (uLightningFlash * (0.12 + 0.48 * lNear));
      }

      vec3 enc = encodeHDR(mCol);
      gl_FragColor = vec4(enc * mistA, mistA);
    }
  `;

  // =========================================================================
  // 5B. LAYER 1.5B: SLANTED VOLUMETRIC TYNDALL GOD-RAYS & WONDER SUN-PILLAR (ADD BLEND!)
  // =========================================================================
  const INTER_GODRAY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform float uTime;
    uniform vec3  uGodRayColor;
    uniform float uGodRayStrength;
    uniform float uWonderGlow;       // Crisp golden Starfire light pillar behind Ziggurat!

    ${GLSL_NOISE}

    void main(void) {
      float rayPower = uGodRayStrength + uWonderGlow * 0.65;
      if (rayPower < 0.01 || vUv.y > 0.60) discard;

      // Dramatic diagonal Tyndall sunbeams pouring through upper-left mountain pass behind Citadel & Ziggurat!
      vec2 src = vec2(0.14, -0.07);
      vec2 rel = vUv - src;
      float ang = atan(rel.y, rel.x);
      float dist = length(rel);

      float r1 = pow(0.5 + 0.5 * sin(ang * 20.0 + uTime * 0.08 + 0.4), 2.6);
      float r2 = pow(0.5 + 0.5 * sin(ang * 37.0 - uTime * 0.06 + 1.9), 3.6);
      float diag = (vUv.x - 0.26) * 0.80 - (vUv.y - 0.02) * 0.60;
      float d1 = pow(0.5 + 0.5 * sin(diag * 17.0 + uTime * 0.08), 2.4);
      float d2 = pow(0.5 + 0.5 * sin(diag * 31.0 - uTime * 0.06 + 1.2), 3.2);

      float cloudGate = 0.58 + 0.42 * fbm2(vec2(vUv.x * 4.0 + uTime * 0.014, vUv.y * 2.8));
      float centerFocus = 0.42 + 0.68 * exp(-pow((vUv.x - 0.45) / 0.40, 2.0));
      float vertFade = smoothstep(0.0, 0.04, vUv.y) * smoothstep(0.54, 0.12, vUv.y) * smoothstep(1.12, 0.10, dist);
      float shafts = (r1 * 0.38 + r2 * 0.22 + d1 * 0.26 + d2 * 0.14) * cloudGate * centerFocus * vertFade;

      // Majestic Starfire Sun-Pillar & Radial Crown strictly BEHIND the Sun Ziggurat during Ceremony!
      float pillar = 0.0;
      if (uWonderGlow > 0.01) {
        vec2 dw = vec2((vUv.x - 0.484) * 1.77, vUv.y - 0.135);
        float wAng = atan(dw.y, dw.x);
        float wDist = length(dw);
        float crownRays = pow(0.5 + 0.5 * sin(wAng * 14.0 + uTime * 0.45), 3.2) * exp(-wDist * 3.6) * smoothstep(0.26, 0.06, vUv.y);
        float dxW = abs(vUv.x - 0.484);
        float tightPillar = exp(-dxW * dxW * 820.0) * smoothstep(0.23, 0.00, vUv.y);
        float softPillar  = exp(-dxW * dxW * 130.0) * smoothstep(0.28, 0.01, vUv.y) * 0.36;
        pillar = (tightPillar * 0.78 + softPillar + crownRays * 0.64) * uWonderGlow;
      }

      vec3 addRgb = uGodRayColor * (shafts * 0.58 * uGodRayStrength)
                  + vec3(1.22, 0.78, 0.24) * (pillar * 0.64);
      if (max(addRgb.r, max(addRgb.g, addRgb.b)) < 0.003) discard;
      gl_FragColor = vec4(addRgb, 1.0);
    }
  `;

  // =========================================================================
  // 5C. LAYER 2.5A: GPU MULTI-LAYER RAIN CURTAINS, SNOW SPINDRIFT & RAID ASH (NORMAL BLEND!)
  //     Rendered between Plane 2 (City / L3 Harbor) & Plane 3 (Foreground Framing)
  // =========================================================================
  const AERIAL_ATMO_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform float uTime;
    uniform float uIsL3;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;

    ${GLSL_NOISE}

    // Silky fine procedural slanted rain-curtain layer (delicate film filaments, NOT thick white scratch lines!)
    float rainLayer(vec2 uv, float cols, float rows, float speed, float slant, float t, float seed) {
      vec2 p = vec2(uv.x - uv.y * slant, uv.y);
      p.y -= t * speed;
      p.x += sin(uv.y * 3.0 + t * 0.6 + seed) * 0.007;
      vec2 grid = vec2(p.x * cols, p.y * rows);
      vec2 cell = floor(grid);
      vec2 f = fract(grid);
      float rnd = hash21(cell + seed);
      if (rnd < 0.42) return 0.0;
      float xOff = 0.18 + 0.64 * hash21(cell + seed + 17.3);
      float dx = abs(f.x - xOff);
      float width = 0.034 + 0.028 * hash21(cell + seed + 31.7);
      float streakX = smoothstep(width, 0.0, dx);
      float len = 0.34 + 0.46 * hash21(cell + seed + 53.1);
      float yHead = fract(rnd * 7.3 + 0.15);
      float dy = fract(f.y - yHead);
      float streakY = smoothstep(0.0, 0.16, dy) * smoothstep(len, 0.08, dy);
      return streakX * streakY * (0.35 + 0.65 * rnd);
    }

    // Fine distant blowing winter snow flurry curtain
    float snowFlurryLayer(vec2 uv, float scale, float vx, float vy, float t, float seed) {
      vec2 p = uv * vec2(1.77, 1.0) * scale;
      p.x -= t * vx + sin(uv.y * 5.0 + t * 1.4 + seed) * 0.45;
      p.y -= t * vy;
      vec2 cell = floor(p);
      vec2 f = fract(p) - 0.5;
      float rnd = hash21(cell + seed);
      if (rnd < 0.56) return 0.0;
      vec2 off = (vec2(hash21(cell + 11.3), hash21(cell + 27.9)) - 0.5) * 0.68;
      float d = length(f - off);
      float r = 0.07 + 0.08 * hash21(cell + 43.1);
      return smoothstep(r, r * 0.18, d) * (0.40 + 0.60 * rnd);
    }

    void main(void) {
      vec3 outCol = vec3(0.0);
      float outA = 0.0;

      // 1. Silky Multi-Layer Rain & Storm Curtains + Sweeping Rain-Squall Mist
      float rainPow = max(uRainFactor, uStormFactor);
      if (rainPow > 0.01) {
        float slant = mix(0.20, 0.44, uStormFactor);
        float spdMult = mix(1.0, 1.55, uStormFactor);
        float l3Scale = uIsL3 > 0.5 ? 0.80 : 1.0;

        float rFar  = rainLayer(vUv, 155.0 * l3Scale, 13.5, 1.55 * spdMult, slant, uTime, 1.3);
        float rMid  = rainLayer(vUv, 102.0 * l3Scale,  9.2, 2.25 * spdMult, slant * 1.06, uTime, 9.7);
        float rNear = rainLayer(vUv,  64.0 * l3Scale,  6.4, 3.05 * spdMult, slant * 1.12, uTime, 21.4);

        // Sweeping wind-driven rain-squall mist curtains across valley & hills
        float gust = fbm2(vec2(vUv.x * 3.6 - uTime * (0.14 + uStormFactor * 0.22), vUv.y * 2.8 - uTime * 0.08));
        float mistBand = smoothstep(0.95, 0.16, vUv.y) * smoothstep(0.30, 0.78, gust);
        float squallA = mistBand * (uRainFactor * 0.16 + uStormFactor * 0.20) * (uIsL3 > 0.5 ? 0.72 : 1.0);

        float streakA = (rFar * 0.22 + rMid * 0.30 + rNear * 0.24) * (uRainFactor * 0.46 + uStormFactor * 0.64);
        vec3 rainCol = mix(vec3(0.56, 0.66, 0.78), vec3(0.18, 0.26, 0.42), uNightFactor);
        rainCol = mix(rainCol, vec3(0.42, 0.54, 0.72), uStormFactor * 0.55);
        rainCol += vec3(0.26, 0.40, 0.74) * (uLightningFlash * 0.42);

        vec3 mistCol = mix(vec3(0.28, 0.35, 0.44), vec3(0.06, 0.09, 0.16), uNightFactor);
        mistCol = mix(mistCol, vec3(0.14, 0.20, 0.30), uStormFactor * 0.75);
        mistCol += vec3(0.18, 0.28, 0.56) * (uLightningFlash * 0.22);

        float totRainA = clamp(squallA + streakA, 0.0, 0.56);
        vec3 mixCol = (mistCol * squallA + rainCol * streakA) / max(totRainA, 0.001);
        outCol = mixCol;
        outA = totRainA;
      }

      // 2. Drifting Winter Blowing Snow Spindrift & Fine Flurry Curtain
      if (uSnowFactor > 0.01) {
        float sf1 = snowFlurryLayer(vUv, 26.0, 0.65, 0.95, uTime, 3.1);
        float sf2 = snowFlurryLayer(vUv, 42.0, 0.42, 0.62, uTime, 14.8);
        float drift = fbm2(vec2(vUv.x * 4.5 - uTime * 0.11, vUv.y * 5.5 - uTime * 0.04));
        float spindriftA = smoothstep(0.42, 0.86, drift) * smoothstep(0.95, 0.22, vUv.y) * uSnowFactor * 0.14;
        float flurryA = (sf1 * 0.42 + sf2 * 0.28) * uSnowFactor;
        vec3 snowCol = mix(vec3(0.84, 0.91, 1.00), vec3(0.28, 0.40, 0.64), uNightFactor);
        float sA = clamp(spindriftA + flurryA, 0.0, 0.55);
        outCol = mix(outCol, snowCol, sA / max(outA + sA, 0.001));
        outA = clamp(outA + sA, 0.0, 0.68);
      }

      // 3. Ominous Drifting War-Ash Haze during Raid Event
      if (uRaidFactor > 0.01) {
        float ash = fbm2(vec2(vUv.x * 4.2 - uTime * 0.09, vUv.y * 3.8 + uTime * 0.03));
        float ashA = smoothstep(0.32, 0.82, ash) * (0.28 + 0.72 * smoothstep(0.85, 0.14, vUv.y)) * uRaidFactor * 0.26;
        vec3 ashCol = vec3(0.11, 0.075, 0.070);
        outCol = mix(outCol, ashCol, ashA / max(outA + ashA, 0.001));
        outA = clamp(outA + ashA, 0.0, 0.65);
      }

      if (outA < 0.004) discard;
      vec3 enc = encodeHDR(outCol);
      gl_FragColor = vec4(enc * outA, outA);
    }
  `;

  // =========================================================================
  // 5D. LAYER 2.5B: AERIAL GOLDEN SUN-SHAFT WRAP OVER VALLEY (ADD BLEND!)
  // =========================================================================
  const AERIAL_RAY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform float uTime;
    uniform vec3  uGodRayColor;
    uniform float uRayWrapStrength;

    ${GLSL_NOISE}

    void main(void) {
      if (uRayWrapStrength < 0.01) discard;
      float diag = (vUv.x - 0.22) * 0.78 - (vUv.y - 0.04) * 0.62;
      float b1 = pow(0.5 + 0.5 * sin(diag * 15.0 + uTime * 0.08), 2.8);
      float b2 = pow(0.5 + 0.5 * sin(diag * 27.0 - uTime * 0.06 + 1.5), 3.6);
      float dust = 0.60 + 0.40 * fbm2(vec2(vUv.x * 4.5 + uTime * 0.018, vUv.y * 3.2 - uTime * 0.01));
      float env = smoothstep(0.0, 0.10, vUv.y) * smoothstep(0.86, 0.15, vUv.y) * smoothstep(0.96, 0.08, vUv.x);
      float shaft = (b1 * 0.58 + b2 * 0.42) * dust * env;
      vec3 addRgb = uGodRayColor * (shaft * 0.24 * uRayWrapStrength);
      if (max(addRgb.r, max(addRgb.g, addRgb.b)) < 0.002) discard;
      gl_FragColor = vec4(addRgb, 1.0);
    }
  `;

  // =========================================================================
  // 6. PLANE 2 (L2 MIDGROUND CITY & L3 RIVER HARBOR) + FULL 5-WEATHER SHADER
  // =========================================================================
  const MIDGROUND_CINEMA_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uAlbedo;
    uniform sampler2D uDepth;
    uniform sampler2D uNormal;
    uniform sampler2D uEmissive;
    uniform sampler2D uWaterMask;
    uniform sampler2D uWindMask;
    uniform sampler2D uCutoutMasks;        // Opaque RGB: R=wild, G=quarry S2, B=center S2
    uniform sampler2D uWonderCutout;       // Opaque R: wonder_bronze S2 silhouette
    uniform sampler2D uStage1CutoutMasks;  // Opaque RGB: R=quarry S1, G=center S1, B=wonder_bronze S1
    uniform sampler2D uObjectId;           // 0-AA NEAREST uint8 Object-ID (L2 or L3)
    uniform float     uHasObjectId;        // 1.0 when uObjectId loaded
    uniform sampler2D uShadowAM;           // 1344x756 RGB: R=06:15, G=08:30, B=11:00 (sky=255)
    uniform sampler2D uShadowPM;           // 1344x756 RGB: R=13:30, G=16:00, B=18:15 (sky=255)
    uniform vec3      uShadowWeightsAM;    // Strict 2-adjacent-frame weights (sum of AM+PM == 1.0)
    uniform vec3      uShadowWeightsPM;
    uniform float     uUse3dShadows;       // Switch 1: 1.0 = L2 6-frame soft penumbra sun shadows
    uniform float     uSunHour;            // Current hour for low-sun golden warmth lift
    uniform float     uUseProxyId;         // Switch 2: 1.0 = L2 0-AA hover/selected contour
    uniform float     uHoverObjId;         // Currently hovered L2 Object-ID (0 or 3..9)
    uniform float     uSelectedObjId;      // Currently selected L2 Object-ID (0 or 3..9)
    uniform float     uUseL3SkyCutout;     // Switch 3: 1.0 = L3 sky gap ID=0 cutout (strict Z-order behind bridge/cliffs)

    uniform vec2  uResolution;
    uniform float uTime;
    uniform float uIsL3;
    uniform float uUseCutout;        // 1.0 in L2 cinema multi-plane mode, 0.0 in L3 or baseline mode
    uniform float uQuarryCut;        // 0..1 quarry S2 silhouette weight
    uniform float uCenterCut;        // 0..1 center S2 silhouette weight
    uniform float uWonderCut;        // 0..1 wonder S2 silhouette weight
    uniform float uQuarryS1Cut;      // 0..1 quarry S1 silhouette weight
    uniform float uCenterS1Cut;      // 0..1 center S1 silhouette weight
    uniform float uWonderS1Cut;      // 0..1 wonder S1 scaffolding/crane silhouette weight
    uniform vec4  uWonderS1Rect;     // [u0, v0, u1, v1] replaces center S2 dome cap when wonder S1 active
    uniform vec4  uWonderRect;       // wonder S2 UV rect for smooth reveal mask match
    uniform float uWonderProg;       // 0..1 live wonder S2 reveal progress
    uniform float uWonderSeed;

    // Time-of-Day Painterly Atmosphere Uniforms
    uniform vec3  uSunRefDir;
    uniform vec3  uSunDir;
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uRimStrength;
    uniform vec3  uFogColor;
    uniform float uFogStrength;
    uniform float uNightFactor;
    uniform float uCloudStrength;
    uniform float uDepthGateWidth;
    uniform float uSunbeamStrength;

    // Weather & Event Uniforms (0..1 smoothly blended!)
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uWindBoost;        // 1.0 normal, up to 2.6 in storm!
    uniform float uWonderGlow;       // Golden light boost during wonder ceremony

    // Zone-Owned Dynamic Point Lights & Heat Sources
    uniform int   uLightCount;
    uniform vec4  uLightPosRad[24];
    uniform vec4  uLightColInt[24];
    uniform int   uHeatCount;
    uniform vec4  uHeatSources[24];

    // L3 Localized 60fps Physical Micro-Motion Regions (used ONLY in legacy_uv A/B comparison mode!)
    uniform int   uMotionCount;
    uniform float uMotionTime;
    uniform vec4  uMotionRect[6];
    uniform vec4  uMotionParams[6];

    ${GLSL_NOISE}
    ${REVEAL_MASK_FN}

    // Procedural perspective-foreshortened raindrop ripples strictly on river water (waterMask.r > 0.30)
    float evalRainRipples(vec2 uv, float aspect, float t) {
      vec2 p = vec2(uv.x * aspect, uv.y * (uIsL3 > 0.5 ? 2.45 : 2.70)) * (uIsL3 > 0.5 ? 28.0 : 40.0);
      float acc = 0.0;
      for (int layer = 0; layer < 3; layer++) {
        float fl = float(layer);
        vec2 q = p * (1.0 + fl * 0.48) + vec2(fl * 17.3, fl * 11.9);
        vec2 cell = floor(q);
        vec2 f = fract(q);
        float rnd = hash21(cell + fl * 31.7);
        float phase = fract(t * (1.15 + rnd * 0.55) + rnd * 13.7);
        vec2 center = vec2(0.22 + 0.56 * hash21(cell + 3.1), 0.22 + 0.56 * hash21(cell + 8.7));
        float dist = length(f - center);
        float rad = phase * 0.42;
        float ring = exp(-pow((dist - rad) / 0.020, 2.0));
        float ring2 = exp(-pow((dist - max(0.0, rad - 0.075)) / 0.019, 2.0)) * 0.44;
        float splash = exp(-dist * dist * 210.0) * smoothstep(0.12, 0.0, phase) * 0.72;
        float fade = smoothstep(0.0, 0.09, phase) * pow(1.0 - phase, 1.65);
        acc += ((ring + ring2) * fade + splash) * step(0.38, rnd);
      }
      return clamp(acc, 0.0, 1.15);
    }

    void main(void) {
      float aspect = uResolution.x / max(uResolution.y, 1.0);
      bool isL3 = (uIsL3 > 0.5);

      // --- 0. SURGICAL PLANE-2 CUTOUT ALPHA (L2 Multi-Plane Mode: 0 sky bleed, 0 cropped Stage 1/2 silhouettes!) ---
      float midA = 1.0;
      if (uUseCutout > 0.5 && !isL3) {
        vec3 cm  = texture2D(uCutoutMasks, vUv).rgb;
        vec3 cm1 = texture2D(uStage1CutoutMasks, vUv).rgb;
        float cenMask = cm.b;
        if (uWonderS1Cut > 0.001) {
          float inRep = step(uWonderS1Rect.x, vUv.x) * step(vUv.x, uWonderS1Rect.z)
                      * step(uWonderS1Rect.y, vUv.y) * step(vUv.y, uWonderS1Rect.w);
          cenMask *= (1.0 - inRep * uWonderS1Cut);
        }
        float a = cm.r;
        a = max(a, cm1.r * uQuarryS1Cut);
        a = max(a, cm.g  * uQuarryCut);
        a = max(a, cm1.g * uCenterS1Cut);
        a = max(a, cenMask * uCenterCut);
        a = max(a, cm1.b * uWonderS1Cut);
        if (uWonderCut > 0.001) {
          float wSil = texture2D(uWonderCutout, vUv).r;
          float wMask = uWonderCut;
          if (uWonderProg > 0.001 && uWonderProg < 0.999) {
            vec2 wLoc = (vUv - uWonderRect.xy) / uWonderRect.zw;
            float dummyBand = 0.0;
            wMask = evalRevealMask(clamp(wLoc, 0.0, 1.0), uWonderProg, uWonderSeed, dummyBand);
          }
          a = max(a, wSil * wMask);
        }
        midA = clamp(a, 0.0, 1.0);
        if (midA < 0.015) discard;
      } else if (isL3 && uUseL3SkyCutout > 0.5 && uHasObjectId > 0.5) {
        // Strict Z-order L3 sky gap cutout: sky & forked lightning live in Child 0 BEHIND stone bridge, cliffs & ship!
        float l3Id = floor(texture2D(uObjectId, vUv).r * 255.0 + 0.5);
        if (l3Id < 0.5 && vUv.y < 0.24) discard;
      }

      // --- 1A. Native-Pixel Breeze (accelerated dynamically in Rain / Storm!) ---
      vec2 windInfo = texture2D(uWindMask, vUv).rg;
      float foliageW = windInfo.r;
      float wheatW   = windInfo.g;
      vec2 animUv = vUv;
      float wheatGust = 0.0;
      float wSpeed = mix(1.0, 1.95, clamp(uStormFactor + uRainFactor * 0.35, 0.0, 1.0));
      float wGain = uWindBoost;

      if (foliageW > 0.015 || wheatW > 0.015) {
        float gust = 0.62 + 0.38 * sin(uTime * 0.62 * wSpeed - vUv.x * 5.2 + vUv.y * 2.0);
        float wAmp = (isL3 ? 0.88 : 0.66) * wGain;
        float fSwayX = sin(uTime * 1.18 * wSpeed + vUv.x * 13.5 + vUv.y * 9.0) * 0.56 * gust * wGain;
        float fSwayY = cos(uTime * 0.92 * wSpeed + vUv.x * 10.5 - vUv.y * 7.5) * 0.16 * gust * wGain;
        float wWave  = sin(uTime * 1.48 * wSpeed - vUv.x * 21.0 + vUv.y * 7.0) * wAmp * gust;
        float wLift  = cos(uTime * 1.28 * wSpeed - vUv.x * 17.5 + vUv.y * 6.0) * (isL3 ? 0.24 : 0.18) * gust * wGain;
        vec2 pxOff = vec2(fSwayX * foliageW + wWave * wheatW, fSwayY * foliageW + wLift * wheatW);
        vec2 candUv = clamp(vUv + pxOff / uResolution, vec2(0.001), vec2(0.999));
        vec2 candWind = texture2D(uWindMask, candUv).rg;
        float candW = max(candWind.r, candWind.g);
        animUv = mix(vUv, candUv, smoothstep(0.06, 0.32, candW));
        wheatGust = wheatW * max(0.0, sin(uTime * 1.48 * wSpeed - vUv.x * 21.0 + vUv.y * 7.0)) * gust;
      }

      // --- 1A2. L3 Legacy UV Micro-Motion (DISABLED in cutout mode; retained ONLY for A/B comparison!) ---
      if (isL3 && uMotionCount > 0) {
        for (int i = 0; i < 6; i++) {
          if (i >= uMotionCount) break;
          vec4 mr = uMotionRect[i];
          vec4 mp = uMotionParams[i];
          if (vUv.x < mr.x || vUv.x > mr.z || vUv.y < mr.y || vUv.y > mr.w) continue;
          float lu = (vUv.x - mr.x) / max(mr.z - mr.x, 0.001);
          float lv = (vUv.y - mr.y) / max(mr.w - mr.y, 0.001);
          float kind = mp.x;
          float ampPx = mp.y * (1.0 + uStormFactor * 0.75);
          float freq = mp.z * (1.0 + uStormFactor * 0.35);
          float ph = mp.w;

          if (kind > 2.5 && kind < 3.5) {
            float vPend = smoothstep(0.03, 0.18, lv) * smoothstep(1.0, 0.91, lv);
            float hSoft = smoothstep(0.0, 0.16, lu) * smoothstep(1.0, 0.84, lu);
            float env = vPend * hSoft;
            if (env > 0.005) {
              float swing = sin(uMotionTime * freq + ph) * 0.82 + sin(uMotionTime * (freq * 1.93) + ph * 2.1) * 0.18;
              float lever = pow(lv, 0.92);
              float dxPx = swing * ampPx * lever * env;
              float dyPx = abs(swing) * (ampPx * 0.10) * lever * env;
              animUv = clamp(animUv + vec2(-dxPx, dyPx) / uResolution, vec2(0.001), vec2(0.999));
            }
          } else if (kind > 3.5 && kind < 4.5) {
            float hSoft = smoothstep(0.0, 0.10, lu) * smoothstep(1.0, 0.90, lu);
            float vSoft = smoothstep(0.0, 0.08, lv) * smoothstep(1.0, 0.90, lv);
            float dockMask = smoothstep(0.762, 0.734, vUv.x) * smoothstep(0.678, 0.718, vUv.y);
            float wHere = texture2D(uWaterMask, vUv).r;
            float hullAirGuard = 1.0 - smoothstep(0.42, 0.72, wHere);
            float env = hSoft * vSoft * (1.0 - dockMask) * hullAirGuard;
            if (env > 0.005) {
              float heave = sin(uMotionTime * freq + ph);
              float roll  = cos(uMotionTime * (freq * 0.78) + ph * 1.4);
              float armY = clamp((0.76 - vUv.y) / 0.54, -0.25, 1.0);
              float dxPx = roll * (ampPx * 1.05) * armY * env;
              float dyPx = heave * ampPx * env;
              vec2 candUv = clamp(animUv + vec2(-dxPx, -dyPx) / uResolution, vec2(0.001), vec2(0.999));
              float candDock = smoothstep(0.762, 0.734, candUv.x) * smoothstep(0.678, 0.718, candUv.y);
              float candW = texture2D(uWaterMask, candUv).r;
              float safePull = (1.0 - candDock) * (1.0 - smoothstep(0.45, 0.78, candW));
              animUv = mix(animUv, candUv, safePull);
            }
          }
        }
      }

      // --- 1B. Native-Pixel Flame Dance & Heat Shimmer + Thermal Melt Radius for Winter Snow! ---
      float heatPulse = 0.0;
      float flameFlickerBoost = 0.0;
      float heatMelt = 0.0;
      if (uHeatCount > 0) {
        vec2 totalHaze = vec2(0.0);
        vec2 totalFlameSway = vec2(0.0);
        float flameMaskAcc = 0.0;
        float pxScale = isL3 ? 0.50 : 0.34;
        float flameAmp = (isL3 ? 2.8 : 2.3) * (1.0 + uStormFactor * 0.45);

        for (int i = 0; i < 24; i++) {
          if (i >= uHeatCount) break;
          vec2 hp = uHeatSources[i].xy;
          float hrad = max(uHeatSources[i].z, 0.006);
          float hstr = uHeatSources[i].w;
          if (hstr <= 0.01) continue;
          float fi = float(i);
          float dx = (vUv.x - hp.x) * aspect;
          float dy = (vUv.y - hp.y);
          float aboveAir = -dy;

          // Thermal snow-melt radius around furnaces, braziers, beacons & Sun Ziggurat dome
          if (uSnowFactor > 0.01) {
            float dHeat = length(vec2(dx, dy));
            float mRad = hrad * (isL3 ? 2.4 : 2.9);
            if (dHeat < mRad) {
              heatMelt = max(heatMelt, exp(-pow(dHeat / max(mRad * 0.48, 0.005), 2.0)) * clamp(hstr, 0.0, 1.25));
            }
          }

          if (abs(dx) < hrad * 0.72 && aboveAir > -hrad * 0.16 && aboveAir < hrad * 0.88) {
            float horizEnv = exp(-pow(dx / (hrad * 0.36), 2.0));
            float vertEnv = smoothstep(-hrad * 0.15, hrad * 0.12, aboveAir)
                          * smoothstep(hrad * 0.88, hrad * 0.16, aboveAir);
            float env = horizEnv * vertEnv * hstr;
            if (env > 0.008) {
              vec2 nUv1 = vUv * vec2(84.0, 62.0) + vec2(0.0, uTime * 4.2 + fi * 1.3);
              vec2 nUv2 = vUv * vec2(155.0, 118.0) + vec2(uTime * 0.7, uTime * 6.5);
              float nx = (vnoise(nUv1) - 0.5) * 1.05 + (vnoise(nUv2) - 0.5) * 0.45;
              float ny = (vnoise(nUv1 + vec2(17.3, 9.1)) - 0.5) * 0.40;
              totalHaze += vec2(nx, ny) * (pxScale * env);
              heatPulse += env * (0.5 + nx * 0.55);
            }
          }

          float baseV = hp.y + hrad * 0.40;
          float aboveRim = baseV - vUv.y;
          if (abs(dx) < hrad * 0.80 && aboveRim > 0.0 && aboveRim < hrad * 1.15) {
            float fHoriz = exp(-pow(dx / (hrad * 0.42), 2.0));
            float tipFrac = smoothstep(0.0, hrad * 0.52, aboveRim) * smoothstep(hrad * 1.15, hrad * 0.45, aboveRim);
            float fEnv = fHoriz * tipFrac * hstr;
            if (fEnv > 0.01) {
              float w1 = sin(uTime * 7.6 + aboveRim * 220.0 + fi * 2.3);
              float w2 = sin(uTime * 13.2 - aboveRim * 360.0 + fi * 4.7);
              float lick = sin(uTime * 9.4 + fi * 3.1) * 0.65 + cos(uTime * 15.8 + fi * 1.9) * 0.35;
              float moveX = (w1 * 0.68 + w2 * 0.32 + 0.32 + uStormFactor * 0.45) * flameAmp * fEnv;
              float moveY = (lick * 0.72 + 0.20) * (flameAmp * 0.78) * fEnv;
              totalFlameSway += vec2(-moveX, moveY);
              flameMaskAcc = max(flameMaskAcc, fEnv);
              flameFlickerBoost += fEnv * (w1 * 0.55 + lick * 0.45);
            }
          }
        }

        vec2 airUv = clamp(animUv + totalHaze / uResolution, vec2(0.001), vec2(0.999));
        if (flameMaskAcc > 0.01) {
          vec2 candFlameUv = clamp(animUv + totalFlameSway / uResolution, vec2(0.001), vec2(0.999));
          vec3 eHere = texture2D(uEmissive, animUv).rgb;
          vec3 ePull = texture2D(uEmissive, candFlameUv).rgb;
          float fHere = smoothstep(0.14, 0.46, eHere.r - eHere.b * 1.05);
          float fPull = smoothstep(0.14, 0.46, ePull.r - ePull.b * 1.05);
          animUv = mix(airUv, candFlameUv, max(fHere, fPull));
        } else {
          animUv = airUv;
        }
      }

      // Edge sky-decontamination along Plane 2 cutout rim (2px neighbor check kills opaque daytime sky bleed at dusk/night!)
      vec3 albSrgb = texture2D(uAlbedo, animUv).rgb;
      if (uUseCutout > 0.5 && !isL3) {
        vec2 upUv = clamp(vUv - vec2(0.0, 2.0 / uResolution.y), 0.0, 1.0);
        vec3 cmUp  = texture2D(uCutoutMasks, upUv).rgb;
        vec3 cm1Up = texture2D(uStage1CutoutMasks, upUv).rgb;
        float cenUp = cmUp.b;
        if (uWonderS1Cut > 0.001) {
          float inRepU = step(uWonderS1Rect.x, upUv.x) * step(upUv.x, uWonderS1Rect.z)
                       * step(uWonderS1Rect.y, upUv.y) * step(upUv.y, uWonderS1Rect.w);
          cenUp *= (1.0 - inRepU * uWonderS1Cut);
        }
        float upA = max(cmUp.r, max(cm1Up.r * uQuarryS1Cut, max(cmUp.g * uQuarryCut, max(cm1Up.g * uCenterS1Cut, max(cenUp * uCenterCut, cm1Up.b * uWonderS1Cut)))));
        if (uWonderCut > 0.001) upA = max(upA, texture2D(uWonderCutout, upUv).r * uWonderCut);
        float rimA = min(midA, upA);
        if (rimA < 0.88) {
          vec3 albBelow = texture2D(uAlbedo, clamp(animUv + vec2(0.0, 2.5 / uResolution.y), 0.0, 1.0)).rgb;
          float skyish = smoothstep(0.54, 0.78, albSrgb.b) * smoothstep(0.10, -0.02, albSrgb.r - albSrgb.b);
          albSrgb = mix(albSrgb, albBelow, clamp(skyish * (1.0 - rimA * 0.85) * 1.45, 0.0, 0.94));
        }
      } else if (isL3 && uUseL3SkyCutout > 0.5 && uHasObjectId > 0.5 && vUv.y < 0.24) {
        vec2 upUv = clamp(vUv - vec2(0.0, 2.0 / uResolution.y), 0.0, 1.0);
        float upId = floor(texture2D(uObjectId, upUv).r * 255.0 + 0.5);
        if (upId < 0.5) {
          vec3 albBelow = texture2D(uAlbedo, clamp(animUv + vec2(0.0, 2.5 / uResolution.y), 0.0, 1.0)).rgb;
          float skyish = smoothstep(0.50, 0.76, albSrgb.b) * smoothstep(0.10, -0.02, albSrgb.r - albSrgb.b);
          albSrgb = mix(albSrgb, albBelow, clamp(skyish * 0.90, 0.0, 0.90));
        }
      }

      float depthNorm = unpackRG16(texture2D(uDepth, vUv).rgb);
      vec3 nRaw = texture2D(uNormal, animUv).rgb;
      vec3 N = normalize(nRaw * 2.0 - 1.0);
      vec3 emiSrgb = texture2D(uEmissive, animUv).rgb;
      vec3 waterInfo = texture2D(uWaterMask, vUv).rgb;
      float wCov = waterInfo.r;
      float dryMask = (1.0 - smoothstep(0.06, 0.30, wCov));
      float lSrgb = dot(albSrgb, vec3(0.299, 0.587, 0.114));

      // --- 1C. AUTUMN FOLIAGE TAPESTRY (Crimson Maple, Burnt Copper-Orange & Golden Amber strictly on land!) ---
      if (uAutumnFactor > 0.01 && wCov < 0.05) {
        // 5-tap expanded water guard + cyan-water hue reject guarantees ZERO orange paint ever touches river banks!
        vec2 wPx = 5.0 / uResolution;
        float maxW = max(wCov, max(
          max(texture2D(uWaterMask, clamp(vUv + vec2(wPx.x, 0.0), 0.0, 1.0)).r,
              texture2D(uWaterMask, clamp(vUv - vec2(wPx.x, 0.0), 0.0, 1.0)).r),
          max(texture2D(uWaterMask, clamp(vUv + vec2(0.0, wPx.y), 0.0, 1.0)).r,
              texture2D(uWaterMask, clamp(vUv - vec2(0.0, wPx.y), 0.0, 1.0)).r)
        ));
        float strictDry = 1.0 - smoothstep(0.005, 0.045, maxW);
        // Reject teal/cyan river reflection hues (where blue is close to or exceeds red)
        float notWaterHue = smoothstep(-0.01, 0.065, albSrgb.r - albSrgb.b);

        if (strictDry > 0.02 && notWaterHue > 0.02) {
          float oliveGreen = smoothstep(0.018, 0.090, albSrgb.g - albSrgb.b)
                           * smoothstep(0.115, -0.012, albSrgb.r - albSrgb.g)
                           * smoothstep(0.64, 0.36, lSrgb)
                           * notWaterHue;
          float grassWarm = smoothstep(0.06, 0.18, albSrgb.g - albSrgb.b)
                          * smoothstep(0.16, 0.03, albSrgb.r - albSrgb.g)
                          * smoothstep(0.72, 0.44, lSrgb) * 0.55 * notWaterHue;
          float vegWeight = clamp(max(smoothstep(0.06, 0.40, foliageW) * notWaterHue, max(oliveGreen * 0.96, grassWarm)) * strictDry, 0.0, 1.0);

          float patchMacro = fbm2(vUv * vec2(20.0, 14.0));
          float patchFine  = vnoise(vUv * vec2(62.0, 44.0));
          float pIdx = clamp(patchMacro * 0.72 + patchFine * 0.28, 0.0, 1.0);
          float shade = 0.26 + 1.66 * lSrgb;

          vec3 cCrimson = vec3(0.74, 0.15, 0.07) * shade;
          vec3 cRusset  = vec3(0.88, 0.36, 0.09) * shade;
          vec3 cGold    = vec3(0.94, 0.64, 0.14) * shade;
          vec3 autLeaf = (pIdx < 0.44)
            ? mix(cCrimson, cRusset, pIdx / 0.44)
            : mix(cRusset, cGold, (pIdx - 0.44) / 0.56);

          albSrgb = mix(albSrgb, clamp(autLeaf, 0.0, 1.0), vegWeight * uAutumnFactor * 0.88);
        }

        // Harvest-amber deepen on wheat terraces
        if (wheatW > 0.04) {
          vec3 autWheat = vec3(min(1.0, albSrgb.r * 1.12), albSrgb.g * 0.80, albSrgb.b * 0.45);
          albSrgb = mix(albSrgb, autWheat, smoothstep(0.04, 0.45, wheatW) * uAutumnFactor * 0.72);
        }
      }

      // Linearize painterly pigment
      vec3 albLin = pow(max(albSrgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float skyMask = (uUseCutout > 0.5 && !isL3) ? 0.0 : smoothstep(0.90, 0.985, depthNorm);

      // --- 2. Time-of-Day + Weather Relighting & Color Grading ---
      float refNdl = dot(N, normalize(uSunRefDir));
      float curNdl = dot(N, normalize(uSunDir));
      float relightDelta = clamp((curNdl - refNdl) * 0.85, -0.24, 0.34);

      float litWeight = smoothstep(0.04, 0.48, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litWeight);
      vec3 skyTint = mix(uKeyTint * 0.92, uFogColor * 1.25, 0.52);

      // Soaked wet-stone albedo darkening & painterly overcast desaturation (preserves rich dark oil color, ZERO B&W photocopy!)
      float wetAmt = clamp(uRainFactor * 0.90 + uStormFactor * 1.0, 0.0, 1.0) * dryMask * (1.0 - skyMask);
      float wetDark = mix(1.0, 0.60, uRainFactor * dryMask * (1.0 - skyMask));
      wetDark *= mix(1.0, 0.52, uStormFactor * dryMask * (1.0 - skyMask));
      vec3 wetAlb = albLin * wetDark;
      float wLum = dot(wetAlb, vec3(0.2126, 0.7152, 0.0722));
      float overcastDesat = clamp(uRainFactor * 0.38 + uStormFactor * 0.38 + uRaidFactor * 0.40, 0.0, 0.52) * (1.0 - skyMask);
      wetAlb = mix(wetAlb, vec3(wLum), overcastDesat);

      vec3 baseLit = wetAlb * mix(gradeTint, skyTint, skyMask);

      // Kill warm sunlit rim completely during heavy rain/storm/raid!
      float clearRimGate = clamp(1.0 - uRainFactor * 0.92 - uStormFactor * 0.98 - uRaidFactor * 0.85, 0.0, 1.0);
      float rimCatch = max(curNdl, 0.0) * (0.55 + 0.45 * litWeight) * (1.0 - skyMask);
      baseLit += wetAlb * uRimColor * (rimCatch * uRimStrength * clearRimGate);
      baseLit *= (1.0 + relightDelta * mix(0.28, 0.42, uNightFactor) * (1.0 - skyMask) * (0.30 + 0.70 * clearRimGate));

      // Autumn crisp warm low-sun highlight vs cool cobalt shadow contrast
      if (uAutumnFactor > 0.01) {
        vec3 autGrade = mix(vec3(0.86, 0.90, 1.04), vec3(1.14, 0.94, 0.72), litWeight);
        baseLit *= mix(vec3(1.0), autGrade, uAutumnFactor * (1.0 - uNightFactor * 0.55) * 0.68);
      }

      // Cool rainy slate & rich deep stormy indigo overcast ambient shift!
      if (uRainFactor > 0.01 || uStormFactor > 0.01) {
        vec3 rainMood = mix(vec3(0.58, 0.69, 0.85), vec3(0.30, 0.42, 0.66), uStormFactor);
        baseLit *= mix(vec3(1.0), rainMood, clamp(uRainFactor * 0.84 + uStormFactor * 0.94, 0.0, 0.94));
      }

      // Ominous dark smoky war-twilight darkening during Raid event!
      if (uRaidFactor > 0.01) {
        baseLit *= mix(vec3(1.0), vec3(0.38, 0.30, 0.31), uRaidFactor * 0.88);
      }

      // --- 2B. Wet-Surface Specular & Puddle Sky-Reflection Sheen (Rain & Storm: gleaming wet roofs, stone bridge & wet wood planks!) ---
      float wetCrispSpec = 0.0;
      float wetUpFace = 0.0;
      if (wetAmt > 0.02) {
        vec2 px = 1.0 / uResolution;
        float lB3 = (
          dot(texture2D(uAlbedo, clamp(animUv + vec2(-px.x * 2.0, px.y * 3.0), 0.0, 1.0)).rgb, vec3(0.299, 0.587, 0.114)) +
          dot(texture2D(uAlbedo, clamp(animUv + vec2(0.0,         px.y * 3.0), 0.0, 1.0)).rgb, vec3(0.299, 0.587, 0.114)) +
          dot(texture2D(uAlbedo, clamp(animUv + vec2( px.x * 2.0, px.y * 3.0), 0.0, 1.0)).rgb, vec3(0.299, 0.587, 0.114))
        ) / 3.0;
        float lR2 = dot(texture2D(uAlbedo, clamp(animUv + vec2(px.x * 2.0, 0.0), 0.0, 1.0)).rgb, vec3(0.299, 0.587, 0.114));
        float lL2 = dot(texture2D(uAlbedo, clamp(animUv - vec2(px.x * 2.0, 0.0), 0.0, 1.0)).rgb, vec3(0.299, 0.587, 0.114));
        float upSlope = max(0.0, lSrgb - lB3);
        vec3 wetN = normalize(vec3(N.x * 3.8 + (lL2 - lR2) * 1.4, N.y * 4.5 + upSlope * 3.2, 0.88));
        vec3 viewDir = normalize(vec3(0.0, 0.25, 0.97));
        vec3 skyLightDir = normalize(vec3(-0.22, 0.78, 0.58));
        vec3 H = normalize(viewDir + skyLightDir);
        float specTight = pow(max(dot(wetN, H), 0.0), 30.0);
        float puddleNoise = smoothstep(0.32, 0.76, fbm2(vUv * vec2(26.0, 18.0)));
        float stoneMask = (1.0 - foliageW * 0.85) * smoothstep(0.14, 0.52, lSrgb);
        wetUpFace = clamp((smoothstep(0.018, 0.12, upSlope) * 0.72 + smoothstep(0.38, 0.74, lSrgb) * 0.40) * stoneMask * puddleNoise, 0.0, 1.0);
        wetCrispSpec = specTight * wetAmt * stoneMask * (0.55 + 0.45 * puddleNoise);

        // Cool wet-sky Fresnel sheen strictly on glossy wet flat stone/roofs/dock wood!
        vec3 wetSkyRefl = mix(vec3(0.32, 0.42, 0.56), vec3(0.09, 0.14, 0.26), max(uNightFactor, uStormFactor * 0.75));
        baseLit += wetSkyRefl * (wetUpFace * wetAmt * (isL3 ? 0.26 : 0.18) + wetCrispSpec * 0.24);
      }

      // --- 2C. Cohesive Painterly Upward-Facing Roof / Ridge / Parapet Winter Frost & Snow ---
      // Smooth 5-tap blurred vertical slope prevents single-pixel brick/plank static noise!
      // NEVER contaminates vertical stone walls or river water; melts warmly around hearths/furnaces!
      if (uSnowFactor > 0.01 && dryMask > 0.02 && skyMask < 0.5) {
        vec2 px = 1.0 / uResolution;
        float lT = (
          dot(texture2D(uAlbedo, clamp(animUv + vec2(-px.x * 2.0, 0.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722)) +
          lSrgb * 2.0 +
          dot(texture2D(uAlbedo, clamp(animUv + vec2( px.x * 2.0, 0.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722))
        ) * 0.25;
        float lB4 = (
          dot(texture2D(uAlbedo, clamp(animUv + vec2(-px.x * 2.5, px.y * 4.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722)) +
          dot(texture2D(uAlbedo, clamp(animUv + vec2(0.0,         px.y * 4.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722)) +
          dot(texture2D(uAlbedo, clamp(animUv + vec2( px.x * 2.5, px.y * 4.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722))
        ) / 3.0;
        float lB8 = (
          dot(texture2D(uAlbedo, clamp(animUv + vec2(-px.x * 3.0, px.y * 8.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722)) +
          dot(texture2D(uAlbedo, clamp(animUv + vec2(0.0,         px.y * 8.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722)) +
          dot(texture2D(uAlbedo, clamp(animUv + vec2( px.x * 3.0, px.y * 8.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722))
        ) / 3.0;
        float lL3 = dot(texture2D(uAlbedo, clamp(animUv + vec2(-px.x * 3.0, 0.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722));
        float lR3 = dot(texture2D(uAlbedo, clamp(animUv + vec2( px.x * 3.0, 0.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722));

        float topLedge = max(0.0, lT - lB4) * 2.6 + max(0.0, lT - lB8) * 1.8;
        float horizGrad = abs(lR3 - lL3);
        float flatBias = isL3 ? smoothstep(0.38, 0.74, lT) * 0.50 : smoothstep(0.30, 0.68, lT) * 0.62;
        float effNy = clamp(N.y * 7.2 + topLedge * 1.25 + flatBias - horizGrad * (isL3 ? 1.55 : 1.15), 0.0, 1.0);
        float snowMask = smoothstep(0.42, 0.85, effNy);

        float notShadowWall = smoothstep(0.16, 0.42, lT + topLedge * 0.45);
        float emiHeat = smoothstep(0.06, 0.30, max(emiSrgb.r, emiSrgb.g));
        float melt = clamp(max(heatMelt * 1.18, emiHeat), 0.0, 1.0);
        float driftTex = 0.78 + 0.32 * fbm2(vUv * vec2(22.0, 15.0));
        float snowW = clamp(snowMask * notShadowWall * dryMask * (1.0 - melt) * driftTex * uSnowFactor, 0.0, 0.90);

        // Cold Nordic blue-slate winter lighting on non-snow rocks/walls (kills summer orange warmth except near fires!)
        float wLumNow = dot(baseLit, vec3(0.2126, 0.7152, 0.0722));
        baseLit = mix(baseLit, vec3(wLumNow), uSnowFactor * (1.0 - melt * 0.85) * 0.36);
        vec3 winterGrade = mix(vec3(0.58, 0.74, 1.04), vec3(0.48, 0.66, 1.04), uNightFactor);
        baseLit *= mix(vec3(1.0), winterGrade, uSnowFactor * (1.0 - melt * 0.80) * 0.76);

        // Monet/Frostpunk painterly snow shading: icy cobalt shadow vs crisp sunlit snow crest!
        vec3 snowShd = mix(vec3(0.30, 0.45, 0.68), vec3(0.05, 0.10, 0.24), uNightFactor);
        vec3 snowLit = mix(vec3(0.80, 0.89, 1.02), vec3(0.13, 0.22, 0.42), uNightFactor);
        vec3 snowAlbedo = mix(snowShd, snowLit, smoothstep(0.24, 0.68, lT + topLedge * 0.35));
        baseLit = mix(baseLit, snowAlbedo, snowW * 0.84);
      }

      // --- 2D. Cinematic 0.18s Storm Lightning Illumination (Rich Stormy Color + Natural Wet Roof Glint, ZERO B&W Woodcut!) ---
      if (uLightningFlash > 0.01) {
        vec3 boltDir = normalize(vec3(0.22, -0.58, 0.78));
        float lNdl = clamp((dot(N, boltDir) + 0.28) / 1.28, 0.0, 1.0);
        float softKey = 0.22 + 0.78 * lNdl;
        vec3 flashCol = vec3(0.44, 0.62, 1.06);
        // Smooth painterly cold-blue key flash preserving full dark wet bronze/stone color depth!
        baseLit += wetAlb * flashCol * (uLightningFlash * softKey * 0.30)
                 + vec3(0.46, 0.68, 1.18) * ((wetCrispSpec * 0.20 + wetUpFace * 0.045) * uLightningFlash);
      }

      // Sunlit breeze sheen on wheat/foliage
      if (wheatGust > 0.01 && uNightFactor < 0.75 && uSnowFactor < 0.5 && uRainFactor < 0.5 && uStormFactor < 0.5) {
        vec3 breezeTint = mix(vec3(1.0, 0.88, 0.56), vec3(1.12, 0.68, 0.28), uAutumnFactor);
        baseLit += albLin * breezeTint * (wheatGust * (isL3 ? 0.115 : 0.085) * (1.0 - uNightFactor));
      }

      // Drifting valley cloud shadows (clear/autumn day & dusk)
      float effCloudShd = uCloudStrength * (1.0 - uRainFactor * 0.85 - uStormFactor * 0.95 - uSnowFactor * 0.75);
      if (effCloudShd > 0.01 && skyMask < 0.95) {
        vec2 cloudUv = vUv * vec2(3.8, 2.5) + vec2(uTime * 0.015, -uTime * 0.007);
        float c1 = fbm2(cloudUv);
        float c2 = fbm2(cloudUv * 1.65 - vec2(uTime * 0.009, uTime * 0.005));
        float cloudShadow = smoothstep(0.46, 0.80, c1 * 0.65 + c2 * 0.35);
        baseLit *= (1.0 - cloudShadow * 0.24 * effCloudShd * (1.0 - skyMask));
      }

      // --- 2E. Switch 1: L2 6-Frame Soft Penumbra Dynamic Sun Shadows (Oil-Painting Warm/Cool Grading, ZERO Sky Leakage!) ---
      if (!isL3 && uUse3dShadows > 0.5) {
        float objIdByte = (uHasObjectId > 0.5) ? floor(texture2D(uObjectId, vUv).r * 255.0 + 0.5) : 1.0;
        bool nearSky = (objIdByte < 0.5);
        if (!nearSky && uHasObjectId > 0.5) {
          // 9-tap 2.0-texel sky boundary guard guarantees ZERO DoF/resample/prefilter bleed into raw ID==0 sky!
          vec2 skyPad = vec2(2.0 / 1344.0, 2.0 / 756.0);
          float idN  = floor(texture2D(uObjectId, clamp(vUv + vec2(0.0, -skyPad.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idS  = floor(texture2D(uObjectId, clamp(vUv + vec2(0.0,  skyPad.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idW  = floor(texture2D(uObjectId, clamp(vUv + vec2(-skyPad.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
          float idE  = floor(texture2D(uObjectId, clamp(vUv + vec2( skyPad.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
          float idNW = floor(texture2D(uObjectId, clamp(vUv + vec2(-skyPad.x, -skyPad.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idNE = floor(texture2D(uObjectId, clamp(vUv + vec2( skyPad.x, -skyPad.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idSW = floor(texture2D(uObjectId, clamp(vUv + vec2(-skyPad.x,  skyPad.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idSE = floor(texture2D(uObjectId, clamp(vUv + vec2( skyPad.x,  skyPad.y), 0.0, 1.0)).r * 255.0 + 0.5);
          if (min(min(min(idN, idS), min(idW, idE)), min(min(idNW, idNE), min(idSW, idSE))) < 0.5) {
            nearSky = true;
          }
        }
        if (!nearSky) {
          vec3 shdAM = texture2D(uShadowAM, vUv).rgb;
          vec3 shdPM = texture2D(uShadowPM, vUv).rgb;
          float s3d = clamp(dot(shdAM, uShadowWeightsAM) + dot(shdPM, uShadowWeightsPM), 0.0, 1.0);
          float sunVis = (1.0 - smoothstep(0.42, 0.84, uNightFactor))
                       * clamp(1.0 - uRainFactor * 0.65 - uStormFactor * 0.85 - uSnowFactor * 0.55 - uRaidFactor * 0.50, 0.0, 1.0)
                       * (1.0 - skyMask);
          float lowSun = smoothstep(2.5, 5.8, abs(uSunHour - 12.25));
          float preLum = dot(baseLit, vec3(0.2126, 0.7152, 0.0722));
          // Highlight-preserving rolloff prevents bright Sun Temple peaks from crossing bloom uThreshold (1.18) into sky!
          float shdAmt = clamp(1.0 - s3d, 0.0, 1.0) * sunVis * (1.0 - smoothstep(1.06, 1.20, preLum));
          float litAmt = smoothstep(0.58, 0.98, s3d) * sunVis * (1.0 - smoothstep(0.78, 1.04, preLum));
          vec3 shdGrade = mix(vec3(1.0), vec3(0.75, 0.80, 0.91), shdAmt * 0.88);
          vec3 litGrade = mix(vec3(1.0), vec3(1.13, 1.09, 1.02), litAmt * (0.76 + 0.34 * lowSun));
          baseLit *= shdGrade * litGrade;
        }
      }

      // --- 3. Curve-Following Dual-Phase Valve Flowmap River Water + Raindrop Ripples ---
      if (wCov > 0.02) {
        vec2 rawFlow = waterInfo.gb * 2.0 - 1.0;
        float flowSpeed = clamp(length(rawFlow), 0.18, 1.0);
        vec2 flowDir = (flowSpeed > 0.05) ? (rawFlow / flowSpeed) : normalize(vec2(-0.84, 0.54));
        vec2 uvFlow = vec2(flowDir.x / aspect, flowDir.y);
        vec2 pUv = vec2(vUv.x * aspect, vUv.y);

        float flowRate = 0.30 * (1.0 + uStormFactor * 0.45 + uRainFactor * 0.18);
        float jitter = vnoise(pUv * 7.5) * 0.22;
        float p0 = fract(uTime * flowRate + jitter);
        float p1 = fract(uTime * flowRate + 0.5 + jitter);
        float fBlend = abs(2.0 * p0 - 1.0);

        float advAmp = 0.022 * flowSpeed;
        vec2 advUv0 = clamp(vUv - uvFlow * (p0 - 0.5) * advAmp, vec2(0.002), vec2(0.998));
        vec2 advUv1 = clamp(vUv - uvFlow * (p1 - 0.5) * advAmp, vec2(0.002), vec2(0.998));
        float w0 = smoothstep(0.45, 0.90, texture2D(uWaterMask, advUv0).r);
        float w1 = smoothstep(0.45, 0.90, texture2D(uWaterMask, advUv1).r);
        vec3 alb0 = pow(max(texture2D(uAlbedo, mix(vUv, advUv0, w0)).rgb, vec3(0.0)), vec3(2.2));
        vec3 alb1 = pow(max(texture2D(uAlbedo, mix(vUv, advUv1, w1)).rgb, vec3(0.0)), vec3(2.2));
        vec3 advAlb = mix(alb0, alb1, fBlend);
        vec3 waterCol = max(vec3(0.0), baseLit + (advAlb - albLin) * gradeTint * 0.85);

        // Weather-accurate water color & sky reflection:
        // - Rain/Storm: dark overcast slate-teal (NO bright sunny emerald!)
        // - Snow: frigid glacial deep steel-blue (NEVER snowy white!)
        // - Autumn: crisp clear deep sapphire-teal contrasting fiery crimson/gold trees!
        if (uRainFactor > 0.01 || uStormFactor > 0.01) {
          float rwLum = dot(waterCol, vec3(0.2126, 0.7152, 0.0722));
          waterCol = mix(waterCol, vec3(rwLum) * vec3(0.68, 0.82, 0.96), clamp(uRainFactor * 0.42 + uStormFactor * 0.46, 0.0, 0.56));
          waterCol *= mix(vec3(1.0), vec3(0.56, 0.66, 0.78), uRainFactor * 0.75);
          waterCol *= mix(vec3(1.0), vec3(0.32, 0.44, 0.62), uStormFactor * 0.86);
        }
        if (uSnowFactor > 0.01) {
          float swLum = dot(waterCol, vec3(0.2126, 0.7152, 0.0722));
          waterCol = mix(waterCol, vec3(swLum) * vec3(0.44, 0.68, 0.92), uSnowFactor * 0.58);
          waterCol *= mix(vec3(1.0), vec3(0.46, 0.66, 0.92), uSnowFactor * 0.74);
        }
        if (uAutumnFactor > 0.01) {
          waterCol *= mix(vec3(1.0), vec3(0.84, 0.96, 1.12), uAutumnFactor * 0.42);
        }

        float persp = mix(1.42, 0.88, clamp((vUv.y - 0.48) / 0.50, 0.0, 1.0));
        float rDist = 0.062 * flowSpeed / persp;
        vec2 rUv0 = pUv - flowDir * p0 * rDist;
        vec2 rUv1 = pUv - flowDir * p1 * rDist;
        float rFreq = 68.0 * persp;
        vec2 stepF = flowDir * (0.0075 / persp);
        float n0 = (
          vnoise((rUv0 - stepF * 2.0) * rFreq) +
          vnoise((rUv0 - stepF) * rFreq) +
          vnoise(rUv0 * rFreq) +
          vnoise((rUv0 + stepF) * rFreq) +
          vnoise((rUv0 + stepF * 2.0) * rFreq)
        ) * 0.20;
        float n1 = (
          vnoise((rUv1 - stepF * 2.0) * rFreq) +
          vnoise((rUv1 - stepF) * rFreq) +
          vnoise(rUv1 * rFreq) +
          vnoise((rUv1 + stepF) * rFreq) +
          vnoise((rUv1 + stepF * 2.0) * rFreq)
        ) * 0.20;
        float nFlow = mix(n0, n1, fBlend);

        float fFreq = 136.0 * persp;
        vec2 fUv0 = pUv - flowDir * p0 * rDist * 1.40 + vec2(6.3, 11.7);
        vec2 fUv1 = pUv - flowDir * p1 * rDist * 1.40 + vec2(6.3, 11.7);
        vec2 stepF2 = flowDir * (0.0042 / persp);
        float f0 = (vnoise((fUv0 - stepF2) * fFreq) + vnoise(fUv0 * fFreq) + vnoise((fUv0 + stepF2) * fFreq)) / 3.0;
        float f1 = (vnoise((fUv1 - stepF2) * fFreq) + vnoise(fUv1 * fFreq) + vnoise((fUv1 + stepF2) * fFreq)) / 3.0;
        float fFlow = mix(f0, f1, fBlend);

        waterCol *= (1.0 + ((nFlow - 0.5) * 0.30 + (fFlow - 0.5) * 0.16) * flowSpeed);

        float filament = smoothstep(0.63, 0.80, nFlow) * smoothstep(0.54, 0.78, fFlow) * smoothstep(0.38, 0.92, flowSpeed);
        vec3 foamTint = mix(vec3(0.60, 0.74, 0.74), vec3(0.18, 0.32, 0.48), max(uNightFactor, uStormFactor * 0.8)) * max(uKeyTint, vec3(0.30));
        waterCol = mix(waterCol, foamTint, filament * mix(0.26, 0.16, uNightFactor));

        float glint = pow(clamp(nFlow, 0.0, 1.0), 8.0) * pow(clamp(fFlow, 0.0, 1.0), 6.0);
        vec3 sparkTint = mix(vec3(1.0, 0.95, 0.80), vec3(0.55, 0.75, 1.0), uNightFactor);
        sparkTint = mix(sparkTint, vec3(1.0, 0.68, 0.30), clamp(uRimStrength * clearRimGate * 1.1, 0.0, 0.85) * (1.0 - uNightFactor));
        waterCol += sparkTint * (glint * mix(0.62, 0.32, uNightFactor) * flowSpeed * (0.35 + 0.65 * clearRimGate));

        // Delicate foreshortened raindrop ripples strictly on water_mask.r > 0.30!
        float rainRipPower = clamp(uRainFactor + uStormFactor * 1.15, 0.0, 1.15) * smoothstep(0.30, 0.60, wCov);
        if (rainRipPower > 0.02) {
          float rr = evalRainRipples(vUv, aspect, uTime);
          vec3 ripCol = mix(vec3(0.50, 0.64, 0.78), vec3(0.22, 0.38, 0.60), max(uNightFactor, uStormFactor * 0.72));
          ripCol += vec3(0.36, 0.56, 1.02) * (uLightningFlash * 0.55);
          waterCol += ripCol * (rr * rainRipPower * mix(0.22, 0.16, uNightFactor));
        }

        // Dynamic brazier/lantern fire reflections on river water (extra vivid in rain/storm/snow!)
        vec3 waterFireRefl = vec3(0.0);
        float minReflY = isL3 ? 0.12 : 0.46;
        float maxReflDy = isL3 ? 0.58 : 0.165;
        float weatherReflBoost = 1.0 + uRainFactor * 0.45 + uStormFactor * 0.55 + uSnowFactor * 0.40;
        for (int i = 0; i < 24; i++) {
          if (i >= uLightCount) break;
          vec2 lp = uLightPosRad[i].xy;
          float lint = uLightColInt[i].w;
          if (lint <= 0.01 || lp.y < minReflY) continue;
          float dy = vUv.y - lp.y;
          bool isL3Lantern = isL3 && (uLightPosRad[i].w < 0.5);
          float minDy = isL3Lantern ? 0.036 : 0.005;
          if (dy > minDy && dy < maxReflDy) {
            float xSpread = isL3 ? (0.014 + dy * 0.085) : (0.008 + dy * 0.11);
            float dx = abs(vUv.x - lp.x) / xSpread;
            if (dx < 2.2) {
              float horizEnv = exp(-dx * dx * 1.45);
              float vertEnv = smoothstep(minDy, minDy + 0.022, dy) * pow(clamp(1.0 - dy / maxReflDy, 0.0, 1.0), 1.45);
              float wave = 0.5 + 0.5 * sin(vUv.y * 235.0 - uTime * 4.0 + nFlow * 11.0 + fFlow * 6.0);
              float rGlint = pow(wave, 3.0);
              waterFireRefl += (uLightColInt[i].rgb * vec3(1.10, 0.68, 0.24)) * (lint * horizEnv * vertEnv * rGlint * 1.18 * weatherReflBoost);
            }
          }
        }
        waterCol += waterFireRefl;
        // Crisp wave-crest lightning reflection shimmer (dark churning storm water, NEVER opaque baby-blue milk!)
        if (uLightningFlash > 0.01) {
          float waveSpark = pow(clamp(nFlow, 0.0, 1.0), 4.0) * 0.65 + pow(clamp(fFlow, 0.0, 1.0), 6.0) * 0.45;
          waterCol += vec3(0.45, 0.68, 1.18) * (uLightningFlash * (0.05 + 0.36 * waveSpark));
        }
        baseLit = mix(baseLit, waterCol, smoothstep(0.06, 0.62, wCov));
      }

      // --- 4. Depth-Gated 2.5D Zone-Owned Dynamic Point Lights (Rich warm pools in Rain/Storm/Snow/Night!) ---
      float warmMoodBoost = 1.0 + uSnowFactor * 0.48 + uRainFactor * 0.38 + uStormFactor * 0.55 + uRaidFactor * 0.42;
      vec3 pointAcc = vec3(0.0);
      float dryL = (1.0 - skyMask) * (1.0 - smoothstep(0.10, 0.45, wCov));
      if (dryL > 0.01) {
        for (int i = 0; i < 24; i++) {
          if (i >= uLightCount) break;
          vec2 lp = uLightPosRad[i].xy;
          float rad = uLightPosRad[i].z;
          vec3 lcol = uLightColInt[i].rgb;
          float lint = uLightColInt[i].w * warmMoodBoost;
          if (lint <= 0.005) continue;
          vec2 dUv = vec2((vUv.x - lp.x) * aspect, vUv.y - lp.y);
          float d = length(dUv);
          if (d < rad) {
            float lightDepth = unpackRG16(texture2D(uDepth, lp).rgb);
            float dDiff = abs(depthNorm - lightDepth);
            float depthGate = exp(-pow(dDiff / max(uDepthGateWidth, 0.02), 2.0));
            if (depthGate > 0.01) {
              float normD = d / rad;
              float att = pow(clamp(1.0 - normD, 0.0, 1.0), 2.2) / (1.0 + 4.4 * normD * normD);
              vec3 L = normalize(vec3(-dUv.x, -dUv.y, 0.09));
              float wrapN = clamp((dot(N, L) + 0.38) / 1.38, 0.0, 1.0);
              // Wet stone & dock planks catch extra warm firelight specular bounce!
              float wetFireBounce = 1.0 + wetUpFace * wetAmt * 0.85;
              pointAcc += wetAlb * lcol * (lint * att * wrapN * depthGate * 1.36 * wetFireBounce);
            }
          }
        }
      }
      baseLit += pointAcc * dryL;

      // --- 5. Self-Illumination (Hearths, Furnaces, Braziers, Sun Ziggurat Gold — Frostpunk & Storm contrast!) ---
      vec3 emiLin = pow(max(emiSrgb, vec3(0.0)), vec3(2.2));
      float emiMag = max(emiSrgb.r, max(emiSrgb.g, emiSrgb.b));
      if (emiMag > 0.004) {
        float isFire = smoothstep(0.20, 0.52, emiSrgb.r - emiSrgb.b * 1.15);
        float breath = 0.88 + 0.10 * sin(uTime * 5.6 + vUv.x * 23.0 + vUv.y * 17.0)
                     + 0.06 * sin(uTime * 12.8 + vUv.y * 31.0)
                     + clamp(flameFlickerBoost, -0.35, 0.45) * 0.24
                     + clamp(heatPulse, 0.0, 1.0) * 0.06;
        baseLit *= mix(1.0, clamp(0.92 + clamp(flameFlickerBoost, -0.45, 0.55) * 0.22, 0.82, 1.16), isFire);
        float fireCurve = smoothstep(0.12, 0.84, max(uNightFactor, uSnowFactor * 0.78 + uRainFactor * 0.62 + uStormFactor * 0.85 + uRaidFactor * 0.88));
        float winCurve  = smoothstep(0.32, 0.88, max(uNightFactor, uSnowFactor * 0.65 + uRainFactor * 0.55 + uStormFactor * 0.75 + uRaidFactor * 0.50));
        float emiGain = mix(winCurve * 2.05, (0.16 + fireCurve * 2.75), isFire) * max(breath, 0.58) * warmMoodBoost;
        vec3 warmShift = mix(vec3(1.10, 0.72, 0.24), vec3(1.22, 0.48, 0.10), isFire);
        baseLit += emiLin * warmShift * emiGain;
      }

      // Tight gilded highlight on the Sun Ziggurat dome during Wonder Ceremony (preserves crisp architecture!)
      if (!isL3 && uWonderGlow > 0.01) {
        vec2 dw = (vUv - vec2(0.484, 0.122)) * vec2(aspect, 1.0);
        float gHalo = exp(-dot(dw, dw) * 260.0);
        baseLit += vec3(1.35, 0.88, 0.26) * (gHalo * uWonderGlow * 0.36);
      }

      // --- 6. L3 Diagonal Sunbeam Dust Shafts ---
      if (isL3 && uSunbeamStrength > 0.01) {
        float diag = vUv.x * 0.72 - vUv.y * 0.58;
        float b1 = pow(0.5 + 0.5 * sin(diag * 19.0 + uTime * 0.14), 3.0);
        float b2 = pow(0.5 + 0.5 * sin(diag * 31.0 - uTime * 0.09 + 1.8), 4.0);
        float dust = fbm2(vUv * vec2(7.0, 5.0) + vec2(uTime * 0.04, -uTime * 0.025));
        float env = smoothstep(0.95, 0.10, vUv.y) * smoothstep(0.95, 0.15, vUv.x);
        vec3 beamCol = mix(vec3(1.0, 0.84, 0.58), vec3(1.0, 0.62, 0.28), uRimStrength);
        baseLit += beamCol * ((b1 * 0.65 + b2 * 0.35) * (0.55 + 0.45 * dust) * env * 0.12 * uSunbeamStrength);
      }

      // --- 7. Depth-Based Atmospheric Perspective Haze (matches rain mist / storm gloom / winter frost!) ---
      float hazeAmt = smoothstep(0.50, 0.96, depthNorm) * (uFogStrength + uRainFactor * 0.28 + uStormFactor * 0.24 + uSnowFactor * 0.20 + uRaidFactor * 0.16) * (1.0 - skyMask * 0.55);
      baseLit = mix(baseLit, uFogColor, clamp(hazeAmt, 0.0, 0.62));

      // --- 8. Switch 2: L2 0-AA Object-ID Crisp Golden Silhouette Contour & Subtle Interior Highlight ---
      if (!isL3 && uUseProxyId > 0.5 && uHasObjectId > 0.5 && (uHoverObjId > 2.5 || uSelectedObjId > 2.5)) {
        float curId = floor(texture2D(uObjectId, vUv).r * 255.0 + 0.5);
        bool matchHover = (uHoverObjId > 2.5) && (abs(curId - uHoverObjId) < 0.5);
        bool matchSel = (uSelectedObjId > 2.5) && (abs(curId - uSelectedObjId) < 0.5);
        if (matchHover || matchSel) {
          float activeId = matchHover ? uHoverObjId : uSelectedObjId;
          float boost = matchHover ? 1.0 : 0.78;
          vec2 px1 = 1.0 / uResolution;
          vec2 px2 = 2.0 / uResolution;
          float idL1 = floor(texture2D(uObjectId, clamp(vUv + vec2(-px1.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
          float idR1 = floor(texture2D(uObjectId, clamp(vUv + vec2( px1.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
          float idU1 = floor(texture2D(uObjectId, clamp(vUv + vec2(0.0, -px1.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idD1 = floor(texture2D(uObjectId, clamp(vUv + vec2(0.0,  px1.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idL2 = floor(texture2D(uObjectId, clamp(vUv + vec2(-px2.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
          float idR2 = floor(texture2D(uObjectId, clamp(vUv + vec2( px2.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
          float idU2 = floor(texture2D(uObjectId, clamp(vUv + vec2(0.0, -px2.y), 0.0, 1.0)).r * 255.0 + 0.5);
          float idD2 = floor(texture2D(uObjectId, clamp(vUv + vec2(0.0,  px2.y), 0.0, 1.0)).r * 255.0 + 0.5);
          bool edge1 = (abs(idL1 - activeId) > 0.5) || (abs(idR1 - activeId) > 0.5) ||
                       (abs(idU1 - activeId) > 0.5) || (abs(idD1 - activeId) > 0.5);
          bool edge2 = (abs(idL2 - activeId) > 0.5) || (abs(idR2 - activeId) > 0.5) ||
                       (abs(idU2 - activeId) > 0.5) || (abs(idD2 - activeId) > 0.5);
          // Subtle 6% sunlit lift strictly inside the exact 3D-fitted zone silhouette
          baseLit = baseLit * (1.0 + 0.06 * boost) + vec3(0.026, 0.018, 0.006) * boost;
          float pulse = 0.90 + 0.10 * sin(uTime * 3.8);
          if (edge1) {
            baseLit = mix(baseLit, vec3(1.65, 1.18, 0.42) * pulse * boost, 0.86);
          } else if (edge2) {
            baseLit = mix(baseLit, vec3(1.32, 0.90, 0.30) * pulse * boost, 0.48);
          }
        }
      }

      vec3 enc = encodeHDR(baseLit);
      gl_FragColor = vec4(enc * midA, midA);
    }
  `;

  // =========================================================================
  // 7. PLANE 3: FOREGROUND FRAMING SILHOUETTE (1.38x / 1.40x + WIND + DOF + WEATHER)
  // =========================================================================
  const FOREGROUND_FRAMING_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uFgTex;
    uniform vec2  uTexelSize;
    uniform float uTime;
    uniform float uDofBlurPx;        // 0.0 when DoF off, ~1.15px crisp lens softness when DoF on
    uniform float uWindBoost;        // 1.0 calm .. 2.7 storm
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uRimStrength;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uIsL3;

    ${GLSL_NOISE}

    vec4 sampleFgSway(vec2 uv) {
      if (uv.x < 0.002 || uv.x > 0.998 || uv.y < 0.002 || uv.y > 0.998) return vec4(0.0);
      float isTopBranch = smoothstep(0.32, 0.04, uv.y);
      float isL2RightTree = (1.0 - uIsL3) * smoothstep(0.72, 0.88, uv.x) * smoothstep(0.95, 0.62, uv.y);
      float tipWeight = clamp(isTopBranch * (0.45 + 0.55 * smoothstep(0.03, 0.20, min(uv.x, 1.0 - uv.x))) + isL2RightTree * 0.72, 0.0, 1.0);
      if (tipWeight > 0.01) {
        float spd = mix(1.0, 2.05, clamp(uStormFactor + uRainFactor * 0.3, 0.0, 1.0));
        float sx = sin(uTime * 1.45 * spd + uv.x * 8.5 + uv.y * 6.0) * 3.2 * uWindBoost;
        float sy = cos(uTime * 1.12 * spd + uv.x * 6.0 - uv.y * 5.0) * 1.4 * uWindBoost;
        uv = uv + vec2(sx, sy) * uTexelSize * tipWeight;
        if (uv.x < 0.002 || uv.x > 0.998 || uv.y < 0.002 || uv.y > 0.998) return vec4(0.0);
      }
      return texture2D(uFgTex, uv);
    }

    void main(void) {
      vec4 raw = sampleFgSway(vUv);
      vec4 accum = raw;

      // Delicate optical foreground lens softness (keeps painterly leaf & cliff detail crisp, zero muddy mush!)
      if (uDofBlurPx > 0.1) {
        vec4 pmSum = vec4(raw.rgb * raw.a, raw.a) * 0.32;
        float wSum = 0.32;
        for (int k = 0; k < 8; k++) {
          float ang = float(k) * 0.78539816;
          vec2 off = vec2(cos(ang), sin(ang)) * uTexelSize * uDofBlurPx;
          vec4 s = sampleFgSway(clamp(vUv + off, vec2(0.002), vec2(0.998)));
          pmSum += vec4(s.rgb * s.a, s.a) * 0.085;
          wSum += 0.085;
        }
        float outA = pmSum.a / max(wSum, 0.001);
        vec3 outRgb = (outA > 0.005) ? (pmSum.rgb / max(pmSum.a, 0.005)) : raw.rgb;
        accum = vec4(outRgb, outA);
      }

      if (accum.a < 0.015) discard;

      vec3 srgb = accum.rgb;
      float lFg = dot(srgb, vec3(0.299, 0.587, 0.114));

      // Vivid autumn crimson, burnt-orange & copper-gold transformation on foreground olive/pine branches!
      if (uAutumnFactor > 0.01) {
        float isLeaf = smoothstep(-0.01, 0.08, srgb.g - srgb.b) * smoothstep(0.14, -0.02, srgb.r - srgb.g);
        float isBranchArea = (1.0 - uIsL3) * max(smoothstep(0.32, 0.05, vUv.y), smoothstep(0.68, 0.82, vUv.x) * smoothstep(0.55, 0.80, vUv.y));
        float autW = clamp(max(isLeaf, isBranchArea * 0.85), 0.0, 1.0);
        float pN = fbm2(vUv * vec2(18.0, 14.0));
        float sh = 0.30 + 1.65 * lFg;
        vec3 autC = mix(vec3(0.78, 0.16, 0.07) * sh, vec3(0.95, 0.48, 0.11) * sh, pN);
        srgb = mix(srgb, clamp(autC, 0.0, 1.0), autW * uAutumnFactor * 0.88);
      }

      vec3 albLin = pow(max(srgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      // Deep atmospheric foreground silhouette contrast
      vec3 grade = mix(uShadowTint * 0.78, uKeyTint * 0.88, smoothstep(0.04, 0.52, lum));
      vec3 col = albLin * grade;

      // Wet darkening & moody overcast shift in Rain / Storm / Raid
      float wet = clamp(uRainFactor * 0.90 + uStormFactor, 0.0, 1.0);
      if (wet > 0.01) {
        float cL = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = mix(col, vec3(cL), wet * 0.36);
        col *= mix(vec3(1.0), vec3(0.46, 0.56, 0.70), uRainFactor * 0.74);
        col *= mix(vec3(1.0), vec3(0.22, 0.30, 0.46), uStormFactor * 0.88);
        // Subtle glossy rain sheen strictly inside opaque leaf/rock highlights
        col += mix(vec3(0.26, 0.38, 0.56), vec3(0.10, 0.18, 0.34), max(uNightFactor, uStormFactor * 0.8))
             * (smoothstep(0.16, 0.48, lum) * smoothstep(0.84, 0.99, accum.a) * wet * 0.14);
      }
      if (uRaidFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(0.36, 0.28, 0.28), uRaidFactor * 0.84);
      }

      // Crisp cohesive snow cap on upper edges of foreground pine branches, mossy rock & mooring post top!
      float aUp = sampleFgSway(clamp(vUv - vec2(0.0, uTexelSize.y * 4.5), 0.002, 0.998)).a;
      float topRim = smoothstep(0.06, 0.58, accum.a - aUp);
      if (uSnowFactor > 0.01) {
        float topBright = smoothstep(0.16, 0.44, lum);
        float frost = clamp((topRim * 0.90 + topBright * 0.30) * uSnowFactor, 0.0, 0.82);
        vec3 frostCol = mix(vec3(0.76, 0.87, 1.02), vec3(0.13, 0.23, 0.42), uNightFactor);
        col = mix(col * vec3(0.62, 0.76, 0.98), frostCol, frost * 0.78);
      }

      // Warm backlit silhouette rim along clear/autumn outer edges (strictly off in rain/storm!)
      float clearRimGate = clamp(1.0 - uRainFactor * 0.92 - uStormFactor * 0.98 - uRaidFactor * 0.85, 0.0, 1.0);
      col += (albLin * 0.22 + vec3(0.10) * topRim) * uRimColor * (uRimStrength * clearRimGate * 1.15);

      // Storm lightning flash: keep foreground rocks/branches rich dramatic dark silhouettes (ZERO neon cutout wire!)
      if (uLightningFlash > 0.01) {
        float innerHi = smoothstep(0.24, 0.64, lum) * smoothstep(0.88, 0.99, accum.a);
        col += vec3(0.28, 0.44, 0.86) * (uLightningFlash * innerHi * 0.16);
      }

      vec3 enc = encodeHDR(col);
      gl_FragColor = vec4(enc * accum.a, accum.a);
    }
  `;

  // =========================================================================
  // 8. DEPTH-OCCLUDED SHIPS, WAKES & MINIATURE ROAD CARAVANS + NIGHT LANTERNS
  // =========================================================================
  const SHIP_OCCLUDE_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uShipAtlas;
    uniform sampler2D uDepth;
    uniform float uDirA, uDirB, uDirBlend, uRowFrame;
    uniform vec2  uBowUv, uScenePos, uSceneSize, uAnchor;
    uniform float uHorizonY, uWaterDepth, uMastDepthSlope, uOpacity;
    uniform vec3  uKeyTint, uShadowTint, uRimColor;
    uniform float uNightFactor, uTime, uPhase, uLightningFlash;

    vec4 sampleShipDir(float dirIdx, vec2 loc) {
      vec2 cellUv = vec2((dirIdx + clamp(loc.x, 0.008, 0.992)) / 8.0, (uRowFrame + clamp(loc.y, 0.008, 0.992)) / 4.0);
      return texture2D(uShipAtlas, cellUv);
    }
    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 loc = vUv;
      float aboveWater = smoothstep(uAnchor.y, 0.14, loc.y);
      float sway = sin(uTime * 2.0 + uPhase) * 0.013 * aboveWater;
      float sailBreath = sin(uTime * 3.1 + loc.y * 8.5 + uPhase) * 0.007 * smoothstep(0.66, 0.22, loc.y);
      vec2 animLoc = vec2(loc.x + sway + sailBreath, loc.y);
      if (animLoc.x < 0.01 || animLoc.x > 0.99) discard;

      vec4 texA = sampleShipDir(uDirA, animLoc);
      vec4 tex = texA;
      if (uDirBlend > 0.01) {
        vec4 texB = sampleShipDir(uDirB, animLoc);
        float aMix = mix(texA.a, texB.a, uDirBlend);
        vec3 rgbMix = (texA.rgb * texA.a * (1.0 - uDirBlend) + texB.rgb * texB.a * uDirBlend) / max(aMix, 0.001);
        tex = vec4(rgbMix, aMix);
      }
      if (tex.a < 0.14) discard;

      vec2 sceneUv = uScenePos + (loc - uAnchor) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      float tw = clamp((1.0 - sceneUv.y) / max(1.0 - uHorizonY, 0.1), 0.0, 1.0);
      float pixelWaterDepth = 0.12 + 0.74 * pow(tw, 1.18) + 0.014;
      float rise = max(0.0, uAnchor.y - loc.y);
      float shipDepth = min(uWaterDepth - rise * uMastDepthSlope, pixelWaterDepth - 0.005);
      float sceneDepth = (texture2D(uDepth, sceneUv).r * 65280.0 + texture2D(uDepth, sceneUv).g * 255.0) / 65535.0;
      if (sceneDepth < shipDepth - 0.004) discard;

      vec3 alb = pow(max(tex.rgb, vec3(0.0)), vec3(2.2));
      float lum = dot(alb, vec3(0.2126, 0.7152, 0.0722));
      vec3 gradeTint = mix(uShadowTint, uKeyTint, smoothstep(0.04, 0.50, lum));
      float nearArchShadow = smoothstep(0.045, 0.005, abs(sceneDepth - shipDepth));
      float keelWet = smoothstep(0.66, 0.86, loc.y);
      float shade = mix(1.0, 0.72, nearArchShadow * 0.45) * mix(1.0, 0.78, keelWet);
      vec3 lit = alb * gradeTint * vec3(0.95, 0.92, 0.86) * shade;
      lit += alb * uRimColor * (0.20 * (1.0 - loc.y) * (1.0 - keelWet));
      if (uNightFactor > 0.25) {
        float ld = length((loc - uBowUv) * vec2(1.25, 1.45));
        float flick = 0.88 + 0.12 * sin(uTime * 8.2 + uScenePos.x * 19.0);
        float glow = exp(-ld * ld * 105.0) * smoothstep(0.25, 0.90, uNightFactor) * flick;
        lit += vec3(1.15, 0.58, 0.16) * glow * 1.25;
      }
      if (uLightningFlash > 0.01) {
        lit += alb * vec3(0.65, 0.82, 1.25) * uLightningFlash * 0.85;
      }
      vec3 enc = clamp(lit / (vec3(1.0) + max(lit, vec3(0.0))), 0.0, 0.992);
      float outA = tex.a * uOpacity;
      gl_FragColor = vec4(enc * outA, outA);
    }
  `;

  const SHIP_WAKE_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uDepth;
    uniform sampler2D uWaterMask;
    uniform vec2  uScenePos, uSceneSize, uHeading;
    uniform float uHorizonY, uOpacity, uNightFactor, uTime, uPhase;
    uniform vec3  uKeyTint;
    ${GLSL_NOISE}
    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 sceneUv = uScenePos + (vUv - vec2(0.5, 0.5)) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;
      float wCov = texture2D(uWaterMask, sceneUv).r;
      if (wCov < 0.24) discard;
      float tw = clamp((1.0 - sceneUv.y) / max(1.0 - uHorizonY, 0.1), 0.0, 1.0);
      float expectedWaterDepth = 0.12 + 0.74 * pow(tw, 1.18) + 0.015;
      float sceneDepth = unpackRG16(texture2D(uDepth, sceneUv).rgb);
      if (sceneDepth < expectedWaterDepth - 0.012) discard;

      vec2 p = (vUv - vec2(0.5, 0.5)) * vec2(2.8, 1.9);
      vec2 fwdDir = normalize(uHeading);
      vec2 sideDir = vec2(-fwdDir.y, fwdDir.x);
      float fwd = dot(p, fwdDir);
      float side = abs(dot(p, sideDir));
      float draftShadow = exp(-pow(fwd / 0.42, 2.0) - pow(side / 0.16, 2.0));
      float hullRefl = exp(-pow(p.x / 0.34, 2.0) - pow((p.y - 0.17) / 0.20, 2.0));
      float reflCombined = max(draftShadow * 0.82, hullRefl * (0.65 + 0.35 * sin(sceneUv.y * 270.0 - uTime * 4.4 + uPhase)) * 0.55);

      float behind = -fwd + 0.30;
      float wakeFoam = 0.0;
      if (behind > 0.0 && behind < 1.48) {
        float vSpread = 0.060 + behind * 0.235;
        float distToV = abs(side - vSpread);
        float n = fbm2(vec2(behind * 8.0 - uTime * 2.5 + uPhase, side * 12.0));
        float arm = exp(-pow(distToV / (0.036 + behind * 0.032), 2.0));
        float innerV = exp(-pow(abs(side - vSpread * 0.55) / (0.032 + behind * 0.028), 2.0)) * 0.38;
        float insideV = smoothstep(vSpread + 0.03, vSpread - 0.04, side);
        float waveRings = pow(0.5 + 0.5 * sin(behind * 22.0 - uTime * 5.2 + n * 3.2), 3.2) * insideV * 0.44;
        float bowCrest = exp(-pow((behind - 0.05) / 0.08, 2.0)) * exp(-pow(side / 0.095, 2.0)) * 0.68;
        float fade = smoothstep(0.0, 0.09, behind) * pow(clamp(1.0 - behind / 1.48, 0.0, 1.0), 1.65);
        wakeFoam = (arm * (0.55 + 0.45 * n) + innerV + waveRings) * fade + bowCrest;
      }
      float waterMaskSmooth = smoothstep(0.24, 0.66, wCov);
      vec3 foamCol = mix(vec3(0.76, 0.88, 0.84), vec3(0.24, 0.40, 0.60), uNightFactor) * max(uKeyTint, vec3(0.36));
      float reflAlpha = reflCombined * 0.52 * waterMaskSmooth * uOpacity;
      float foamAlpha = wakeFoam * mix(0.46, 0.28, uNightFactor) * waterMaskSmooth * uOpacity;
      float outAlpha = clamp(max(reflAlpha, foamAlpha), 0.0, 0.68);
      if (outAlpha < 0.008) discard;
      vec3 col = mix(vec3(0.012, 0.028, 0.036), foamCol, clamp(foamAlpha / max(outAlpha, 0.001), 0.0, 1.0));
      gl_FragColor = vec4(encodeHDR(col) * outAlpha, outAlpha);
    }
  `;

  // Depth-Occluded Miniature Road Caravan / Ore-Cart / Wall-Sentry Torch Shader (6~10px painterly dots, 0 ghosting!)
  const CARAVAN_UNIT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uDepth;
    uniform sampler2D uWaterMask;
    uniform vec2  uScenePos;      // unit foot anchor in scene UV
    uniform vec2  uSceneSize;     // quad size in scene UV
    uniform float uUnitDepth;     // expected road depth at unit position
    uniform float uDirX;          // +1 moving right, -1 moving left
    uniform float uKind;          // 0=ore cart/mule, 1=merchant caravan, 2=wall sentry torch
    uniform float uNightFactor;
    uniform float uSnowFactor;
    uniform float uOpacity;
    uniform float uTime;
    uniform float uPhase;
    uniform vec3  uKeyTint;

    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 sceneUv = uScenePos + (vUv - vec2(0.5, 0.72)) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;
      if (texture2D(uWaterMask, sceneUv).r > 0.15) discard;

      // Respect uDepth occlusion behind nearer ridges/towers/chimneys
      float sceneDepth = (texture2D(uDepth, sceneUv).r * 65280.0 + texture2D(uDepth, sceneUv).g * 255.0) / 65535.0;
      if (sceneDepth < uUnitDepth - 0.035) discard;

      // Local coordinates centered on miniature figure/cart
      vec2 p = (vUv - vec2(0.5, 0.72)) * vec2(uDirX, 1.0);
      float bob = sin(uTime * 6.4 + uPhase) * 0.018;
      float lanternVis = smoothstep(0.24, 0.82, max(uNightFactor, uSnowFactor * 0.35));

      vec3 col = vec3(0.0);
      float a = 0.0;

      if (uKind < 1.5) {
        // Miniature painterly silhouette (cart/pack mule + driver OR merchant caravan)
        // Soft ground contact shadow
        float shd = exp(-pow(p.x / 0.14, 2.0) - pow((p.y - 0.03) / 0.04, 2.0)) * 0.42;
        // Pack body (dark weathered umber oil dab)
        float body = exp(-pow((p.x + 0.02) / 0.095, 2.0) - pow((p.y + 0.045 - bob) / 0.068, 2.0));
        // Secondary cart / lead figure dab
        float lead = exp(-pow((p.x - 0.10) / 0.048, 2.0) - pow((p.y + 0.055 + bob) / 0.072, 2.0));
        float sil = smoothstep(0.28, 0.72, max(body, lead));
        vec3 silCol = mix(vec3(0.09, 0.065, 0.045), vec3(0.14, 0.10, 0.065), uKind) * max(uKeyTint, vec3(0.22));
        // Tiny warm-ochre cargo highlight on upper back
        float packHi = exp(-pow((p.x + 0.03) / 0.055, 2.0) - pow((p.y + 0.085 - bob) / 0.032, 2.0));
        silCol += vec3(0.22, 0.16, 0.08) * max(uKeyTint, vec3(0.15)) * packHi * 0.55;

        col = silCol;
        a = max(shd * (1.0 - uNightFactor * 0.6), sil * 0.88);

        // Accompanying warm amber lantern pinpoint & road light pool at dusk, night & snow!
        if (lanternVis > 0.02) {
          float flick = 0.86 + 0.14 * sin(uTime * 9.5 + uPhase * 3.0);
          vec2 lp = p - vec2(0.11, -0.075);
          float lCore = exp(-dot(lp, lp) * 380.0);
          float lHalo = exp(-dot(lp, lp) * 20.0);
          vec2 gp = p - vec2(0.06, 0.02);
          float roadPool = exp(-pow(gp.x / 0.24, 2.0) - pow(gp.y / 0.10, 2.0)) * 0.48;
          vec3 lCol = vec3(2.25, 1.12, 0.30) * flick;
          col += lCol * (lCore * 2.15 + lHalo * 0.85 + roadPool * 0.55) * lanternVis;
          a = max(a, clamp((lCore + lHalo * 0.65 + roadPool * 0.42) * lanternVis, 0.0, 0.96));
        }
      } else {
        // Kind 2: Citadel wall rampart sentry patrol torch (subtle silhouette + dusk/night torch glint!)
        float visN = smoothstep(0.22, 0.78, max(uNightFactor, uSnowFactor * 0.35));
        if (visN < 0.02) discard;
        float flick = 0.84 + 0.16 * sin(uTime * 11.2 + uPhase * 4.1);
        float guard = smoothstep(0.35, 0.75, exp(-pow(p.x / 0.042, 2.0) - pow((p.y + 0.055 - bob) / 0.075, 2.0)));
        vec2 tp = p - vec2(0.03, -0.105);
        float tCore = exp(-dot(tp, tp) * 340.0);
        float tHalo = exp(-dot(tp, tp) * 18.0);
        col = vec3(0.06, 0.05, 0.06) * guard + vec3(2.45, 1.14, 0.28) * flick * (tCore * 2.35 + tHalo * 0.85);
        a = max(guard * 0.65, clamp((tCore + tHalo * 0.72), 0.0, 0.96)) * visN;
      }

      a *= uOpacity;
      if (a < 0.01) discard;
      vec3 enc = clamp(col / (vec3(1.0) + max(col, vec3(0.0))), 0.0, 0.992);
      gl_FragColor = vec4(enc * a, a);
    }
  `;

  // =========================================================================
  // 8B. PHASE 2: INDEPENDENT CUTOUT RIGID PROPS + SKELETAL BOATMAN + NATIVE 6-FRAME WALKERS
  // =========================================================================
  const PROP_SCENE_VERT = `
    precision highp float;
    attribute vec2 aVertexPosition;
    attribute vec2 aUvs;
    uniform mat3 translationMatrix;
    uniform mat3 projectionMatrix;
    uniform vec2 uPlaneOffset;
    uniform vec2 uSceneRes;
    varying vec2 vUv;
    varying vec2 vSceneUv;
    void main(void) {
      vUv = aUvs;
      vec3 worldPos = translationMatrix * vec3(aVertexPosition, 1.0);
      vSceneUv = (worldPos.xy - uPlaneOffset) / max(uSceneRes, vec2(1.0));
      vec3 pos = projectionMatrix * worldPos;
      gl_Position = vec4(pos.xy, 0.0, 1.0);
    }
  `;

  // Synchronized under-ship waterline shadow, wavy mirrored hull reflection & expanding heave ripples
  const L3_SHIP_WATER_FRAG = `
    precision highp float;
    varying vec2 vUv;
    varying vec2 vSceneUv;

    uniform sampler2D uShipTex;
    uniform sampler2D uWaterMask;
    uniform sampler2D uDockOccTex;
    uniform vec4  uDockOccRect;   // [x/W, y/H, w/W, h/H]
    uniform vec4  uShipRect;      // [x/W, y/H, w/W, h/H]
    uniform vec2  uShipPivotPx;   // [1077.18, 600.0]
    uniform vec2  uShipOffsetPx;  // [swayX, dy]
    uniform float uShipRollRad;
    uniform vec2  uSceneRes;
    uniform float uTime;
    uniform float uHeaveNorm;     // -1 (up) .. +1 (down)
    uniform float uM3WaterActive; // 1.0 when Switch 3 M3 2-Pass reflection handles full-scene mirror
    uniform float uUse3dWaterGuard; // 1.0 when clean 3D water mask is active (prevents dock seam diff on M3 toggle)
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uLightningFlash;

    ${GLSL_NOISE}

    // Exact 10-point measured bottom-keel curve of prop_l3_ship.webp (±0.5px accuracy from stern to bow!)
    float evalShipKeelV(float u) {
      if (u < 0.665) return mix(0.70455, 0.76506, clamp((u - 0.635) / 0.030, 0.0, 1.0));
      if (u < 0.695) return mix(0.76506, 0.79191, (u - 0.665) / 0.030);
      if (u < 0.725) return mix(0.79191, 0.81289, (u - 0.695) / 0.030);
      if (u < 0.755) return mix(0.81289, 0.83097, (u - 0.725) / 0.030);
      if (u < 0.785) return mix(0.83097, 0.84327, (u - 0.755) / 0.030);
      if (u < 0.815) return mix(0.84327, 0.85390, (u - 0.785) / 0.030);
      if (u < 0.845) return mix(0.85390, 0.86308, (u - 0.815) / 0.030);
      if (u < 0.875) return mix(0.86308, 0.86670, (u - 0.845) / 0.030);
      return mix(0.86670, 0.81931, clamp((u - 0.875) / 0.030, 0.0, 1.0));
    }

    void main(void) {
      vec2 suv = vSceneUv;
      if (suv.x < 0.58 || suv.x > 0.99 || suv.y < 0.62 || suv.y > 0.99) discard;

      float wCov = texture2D(uWaterMask, suv).r;
      if (wCov < 0.22) discard;

      // Never draw ship water shadow/reflection on top of the foreground wooden dock planks or bollard!
      vec2 dUv = (suv - uDockOccRect.xy) / uDockOccRect.zw;
      float dockOcc = 0.0;
      if (dUv.x >= 0.0 && dUv.x <= 1.0 && dUv.y >= 0.0 && dUv.y <= 1.0) {
        dockOcc = texture2D(uDockOccTex, dUv).a;
      }
      if (dockOcc > 0.85) discard;

      // Exact measured curved waterline keel + full rigid ship heave, sway & roll around pivot!
      float origU = clamp((suv.x * uSceneRes.x - uShipOffsetPx.x) / uSceneRes.x, 0.635, 0.905);
      float keelV0 = evalShipKeelV(origU);
      vec2 keelRel = vec2(origU * uSceneRes.x, keelV0 * uSceneRes.y) - uShipPivotPx;
      float rotKeelY = keelRel.x * sin(uShipRollRad) + keelRel.y * cos(uShipRollRad);
      float baseKeelV = (uShipPivotPx.y + rotKeelY + uShipOffsetPx.y) / uSceneRes.y;
      float tx = clamp((origU - 0.635) / 0.270, 0.0, 1.0);
      float dv = suv.y - baseKeelV;

      // 1. Contact waterline shadow directly hugging the hull keel (tightens as hull dips down!)
      float horizEnv = smoothstep(0.622, 0.652, origU) * smoothstep(0.916, 0.888, origU);
      float dipGain = 0.90 + 0.18 * uHeaveNorm;
      float shdA = exp(-pow(dv / (0.020 + tx * 0.008), 2.0)) * horizEnv * 0.48 * dipGain;
      shdA *= smoothstep(-0.014, 0.003, dv);

      // 2. Wavy mirrored hull reflection below the curved waterline (attenuated when M3 Pass-2 handles full-scene reflection!)
      float reflA = 0.0;
      vec3 reflCol = vec3(0.03, 0.06, 0.07);
      bool allowLegacyRefl = (uM3WaterActive < 0.5 && dv > -0.008 && dv < 0.145);
      if (uUse3dWaterGuard > 0.5 && (wCov < 0.88 || dockOcc > 0.02)) allowLegacyRefl = false;
      if (allowLegacyRefl) {
        float waveX = sin(suv.y * 230.0 - uTime * 3.6 + suv.x * 26.0) * 0.0038
                    + sin(suv.y * 125.0 + uTime * 2.1) * 0.0022;
        float mirrorV = baseKeelV - dv * 1.08;
        vec2 mirPx = vec2((suv.x + waveX) * uSceneRes.x, mirrorV * uSceneRes.y);
        // Undo ship rigid transform around pivot to sample prop_l3_ship.webp accurately
        vec2 rel = mirPx - (uShipPivotPx + uShipOffsetPx);
        float c = cos(-uShipRollRad), s = sin(-uShipRollRad);
        vec2 rotRel = vec2(rel.x * c - rel.y * s, rel.x * s + rel.y * c);
        vec2 origPx = rotRel + uShipPivotPx;
        vec2 shipUv = (origPx / uSceneRes - uShipRect.xy) / uShipRect.zw;
        if (shipUv.x > 0.01 && shipUv.x < 0.99 && shipUv.y > 0.01 && shipUv.y < 0.99) {
          vec4 sSample = texture2D(uShipTex, shipUv);
          if (sSample.a > 0.15) {
            float fadeD = smoothstep(-0.006, 0.006, dv) * pow(clamp(1.0 - dv / 0.145, 0.0, 1.0), 1.55);
            float rippleBreak = 0.72 + 0.28 * sin(suv.y * 280.0 - uTime * 4.2 + vnoise(suv * 36.0) * 4.5);
            vec3 sLin = pow(max(sSample.rgb, vec3(0.0)), vec3(2.2));
            vec3 grade = mix(uShadowTint, uKeyTint, 0.42);
            reflCol = sLin * grade * vec3(0.56, 0.70, 0.68);
            reflCol *= mix(vec3(1.0), vec3(0.54, 0.66, 0.80), clamp(uRainFactor * 0.7 + uStormFactor * 0.85, 0.0, 0.9));
            reflCol *= mix(vec3(1.0), vec3(0.52, 0.72, 0.96), uSnowFactor * 0.75);
            reflA = sSample.a * fadeD * rippleBreak * mix(0.32, 0.20, uNightFactor) * horizEnv;
          }
        }
      }

      // 3. Soft concentric waterline ripples expanding gently from the bobbing hull
      vec2 ell = vec2((suv.x - 0.785) / 0.195, (suv.y - (baseKeelV + 0.010)) / 0.044);
      float rEll = length(ell);
      float ripAcc = 0.0;
      if (rEll > 0.72 && rEll < 1.58) {
        float phase0 = fract(uTime * 0.38);
        float phase1 = fract(uTime * 0.38 + 0.5);
        float rad0 = 0.86 + phase0 * 0.56;
        float rad1 = 0.86 + phase1 * 0.56;
        float w0 = exp(-pow((rEll - rad0) / 0.042, 2.0)) * smoothstep(0.0, 0.16, phase0) * pow(1.0 - phase0, 1.5);
        float w1 = exp(-pow((rEll - rad1) / 0.042, 2.0)) * smoothstep(0.0, 0.16, phase1) * pow(1.0 - phase1, 1.5);
        float nBreak = 0.58 + 0.42 * vnoise(vec2(suv.x * 48.0, suv.y * 74.0 - uTime * 0.9));
        ripAcc = (w0 + w1) * nBreak * smoothstep(0.62, 0.74, suv.y) * (0.85 + 0.22 * abs(uHeaveNorm));
      }

      float waterEdge = smoothstep(0.22, 0.64, wCov) * (1.0 - dockOcc);
      vec3 shdCol = mix(vec3(0.014, 0.036, 0.044), vec3(0.005, 0.012, 0.024), uNightFactor);
      vec3 foamCol = mix(vec3(0.68, 0.82, 0.80), vec3(0.22, 0.36, 0.54), max(uNightFactor, uStormFactor * 0.75)) * max(uKeyTint, vec3(0.30));
      foamCol += vec3(0.32, 0.50, 0.90) * (uLightningFlash * 0.35);

      float darkA = max(shdA, reflA);
      vec3 darkCol = mix(shdCol, reflCol, clamp(reflA / max(darkA, 0.001), 0.0, 1.0));
      float foamA = ripAcc * mix(0.26, 0.16, uNightFactor) * (1.0 + uStormFactor * 0.45);
      float outA = clamp(max(darkA, foamA) * waterEdge, 0.0, 0.66);
      if (outA < 0.006) discard;
      vec3 outCol = mix(darkCol, foamCol, clamp(foamA / max(darkA + foamA, 0.001), 0.0, 1.0));
      gl_FragColor = vec4(encodeHDR(outCol) * outA, outA);
    }
  `;

  // M3 Pass 2: Full-Scene GPU 2-Pass Water Reflection Shader (0-Hole 3D Water Mask + Strict Zero Non-Water Leakage!)
  const L3_M3_WATER_REFL_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uReflectRT;     // 0.75x (1008x567) real GPU Pass-1 scene (sky+lightning, bridge, braziers, ship, lantern, actors)
    uniform sampler2D uWaterMask3d;   // R = clean 0-hole 3D water mask, G/B = 3D Valve flowmap
    uniform sampler2D uL3ObjectId;    // 0-AA NEAREST uint8 Object-ID (2 = water)
    uniform float     uHasL3ObjId;
    uniform sampler2D uL3Occ3d;       // R = bridge parapet, G = farQuay posts/jetty, B = fg dock+posts
    uniform float     uHasL3Occ3d;
    uniform sampler2D uDockOccTex;
    uniform vec4      uDockOccRect;

    uniform vec2  uSceneRes;
    uniform vec2  uShipPivotPx;
    uniform vec2  uShipOffsetPx;
    uniform float uShipRollRad;
    uniform vec2  uLanternPos;
    uniform float uLanternInt;

    uniform float uTime;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;
    uniform float uBoltX;

    ${GLSL_NOISE}

    float evalShipKeelV(float u) {
      if (u < 0.665) return mix(0.70455, 0.76506, clamp((u - 0.635) / 0.030, 0.0, 1.0));
      if (u < 0.695) return mix(0.76506, 0.79191, (u - 0.665) / 0.030);
      if (u < 0.725) return mix(0.79191, 0.81289, (u - 0.695) / 0.030);
      if (u < 0.755) return mix(0.81289, 0.83097, (u - 0.725) / 0.030);
      if (u < 0.785) return mix(0.83097, 0.84327, (u - 0.755) / 0.030);
      if (u < 0.815) return mix(0.84327, 0.85390, (u - 0.785) / 0.030);
      if (u < 0.845) return mix(0.85390, 0.86308, (u - 0.815) / 0.030);
      if (u < 0.875) return mix(0.86308, 0.86670, (u - 0.845) / 0.030);
      return mix(0.86670, 0.81931, clamp((u - 0.875) / 0.030, 0.0, 1.0));
    }

    float evalWaterlineV(float u) {
      float v = 0.515;
      if (u < 0.36) {
        v = mix(0.505, 0.528, smoothstep(0.18, 0.36, u));
      } else if (u < 0.44) {
        float p1 = exp(-pow((u - 0.40) / 0.032, 2.0));
        v = mix(0.510, 0.552, p1);
      } else if (u < 0.61) {
        float a2 = exp(-pow((u - 0.525) / 0.075, 2.0));
        v = mix(0.518, 0.482, a2);
      } else if (u < 0.69) {
        float p2 = exp(-pow((u - 0.652) / 0.028, 2.0));
        v = mix(0.516, 0.538, p2);
      } else {
        v = mix(0.516, 0.530, smoothstep(0.69, 0.94, u));
      }
      return v;
    }

    void main(void) {
      // 1. STRICT ZERO NON-WATER LEAKAGE GUARD (0/255 diff on 1px-eroded fg_dock & stone bridge!)
      vec3 waterInfo = texture2D(uWaterMask3d, vUv).rgb;
      float wCov = waterInfo.r;
      if (wCov < 0.12) discard;

      if (uHasL3ObjId > 0.5) {
        float idC = floor(texture2D(uL3ObjectId, vUv).r * 255.0 + 0.5);
        // ONLY ID == 2 (water) receives GPU water reflection!
        if (abs(idC - 2.0) > 0.5) discard;
        // 8-connected 1.5-texel neighbor guard prevents cover-fit bilinear & prefilter bleed into fg_dock (5), bridge (3,4), jetty (8)!
        vec2 pxG = 1.5 / uSceneRes;
        float idL  = floor(texture2D(uL3ObjectId, clamp(vUv + vec2(-pxG.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
        float idR  = floor(texture2D(uL3ObjectId, clamp(vUv + vec2( pxG.x, 0.0), 0.0, 1.0)).r * 255.0 + 0.5);
        float idU  = floor(texture2D(uL3ObjectId, clamp(vUv + vec2(0.0, -pxG.y), 0.0, 1.0)).r * 255.0 + 0.5);
        float idD  = floor(texture2D(uL3ObjectId, clamp(vUv + vec2(0.0,  pxG.y), 0.0, 1.0)).r * 255.0 + 0.5);
        float idUL = floor(texture2D(uL3ObjectId, clamp(vUv + vec2(-pxG.x, -pxG.y), 0.0, 1.0)).r * 255.0 + 0.5);
        float idUR = floor(texture2D(uL3ObjectId, clamp(vUv + vec2( pxG.x, -pxG.y), 0.0, 1.0)).r * 255.0 + 0.5);
        float idDL = floor(texture2D(uL3ObjectId, clamp(vUv + vec2(-pxG.x,  pxG.y), 0.0, 1.0)).r * 255.0 + 0.5);
        float idDR = floor(texture2D(uL3ObjectId, clamp(vUv + vec2( pxG.x,  pxG.y), 0.0, 1.0)).r * 255.0 + 0.5);
        bool nearSolid = (abs(idL  - 2.0) > 0.5) || (abs(idR  - 2.0) > 0.5)
                      || (abs(idU  - 2.0) > 0.5) || (abs(idD  - 2.0) > 0.5)
                      || (abs(idUL - 2.0) > 0.5) || (abs(idUR - 2.0) > 0.5)
                      || (abs(idDL - 2.0) > 0.5) || (abs(idDR - 2.0) > 0.5);
        if (nearSolid) discard;
      }

      if (uHasL3Occ3d > 0.5) {
        vec3 occ3 = texture2D(uL3Occ3d, vUv).rgb;
        if (occ3.r > 0.02 || occ3.g > 0.02 || occ3.b > 0.02) discard;
      }

      vec2 dUv = (vUv - uDockOccRect.xy) / uDockOccRect.zw;
      if (dUv.x >= 0.0 && dUv.x <= 1.0 && dUv.y >= 0.0 && dUv.y <= 1.0) {
        if (texture2D(uDockOccTex, dUv).a > 0.02) discard;
      }

      // 2. Per-Column Perspective Waterline Reflection Pivot (Bridge Arches + Quay + Live Bobbing Ship Keel!)
      float vPivot = evalWaterlineV(vUv.x);
      float underShip = 0.0;
      if (vUv.x > 0.625 && vUv.x < 0.920) {
        float origU = clamp((vUv.x * uSceneRes.x - uShipOffsetPx.x) / uSceneRes.x, 0.635, 0.905);
        float keelV0 = evalShipKeelV(origU);
        vec2 keelRel = vec2(origU * uSceneRes.x, keelV0 * uSceneRes.y) - uShipPivotPx;
        float rotKeelY = keelRel.x * sin(uShipRollRad) + keelRel.y * cos(uShipRollRad);
        float shipKeelV = (uShipPivotPx.y + rotKeelY + uShipOffsetPx.y) / uSceneRes.y;
        float shipHoriz = smoothstep(0.625, 0.650, vUv.x) * smoothstep(0.920, 0.892, vUv.x);
        float belowKeel = smoothstep(shipKeelV - 0.016, shipKeelV + 0.008, vUv.y);
        underShip = shipHoriz * belowKeel;
        vPivot = mix(vPivot, shipKeelV, underShip);
      }

      float dv = max(0.0, vUv.y - vPivot);
      float mirrorV = (vUv.y >= vPivot)
        ? clamp(vPivot - dv * 0.92, 0.008, 0.990)
        : clamp(vUv.y - 0.095 - (vPivot - vUv.y) * 1.10, 0.008, 0.440);

      // 3. 3D Valve Flowmap + Dual-Phase Animated Water Wave Perturbation
      vec2 rawFlow = waterInfo.gb * 2.0 - 1.0;
      float flowSpd = clamp(length(rawFlow), 0.20, 1.0);
      vec2 flowDir = (flowSpd > 0.05) ? (rawFlow / flowSpd) : normalize(vec2(-0.78, 0.62));
      float waveRate = 1.0 + uStormFactor * 0.85 + uRainFactor * 0.32;
      float distGain = 0.36 + 1.15 * smoothstep(0.0, 0.36, dv);
      float nWave1 = sin(vUv.y * 195.0 - uTime * 3.4 * waveRate + vUv.x * 28.0 + flowDir.x * 4.0);
      float nWave2 = sin(vUv.y * 112.0 + uTime * 2.1 * waveRate - vUv.x * 19.0);
      float nTurb  = (vnoise(vec2(vUv.x * 38.0 - flowDir.x * uTime * 1.4, vUv.y * 62.0 - flowDir.y * uTime * 1.8)) - 0.5) * 2.0;

      float stormRip = 1.0 + uStormFactor * 0.65 + uRainFactor * 0.25;
      float waveX = (nWave1 * 0.0044 + nWave2 * 0.0024 + nTurb * 0.0036) * distGain * stormRip;
      float waveY = (nWave2 * 0.0046 + nTurb * 0.0038) * distGain * (1.0 + uStormFactor * 0.50);

      // 4. 3-Tap Vertical-Softened Ripple Kernel Sampling Pass-1 GPU Render Target
      vec2 reflUv = vec2(clamp(vUv.x + waveX, 0.008, 0.992), clamp(mirrorV + waveY, 0.008, 0.990));
      float hitWater = texture2D(uWaterMask3d, reflUv).r;
      if (hitWater > 0.45 && underShip < 0.5) {
        reflUv.y = clamp(reflUv.y - 0.068 * hitWater, 0.008, 0.985);
      }
      float vSpread = (0.0045 + 0.011 * smoothstep(0.0, 0.36, dv)) * (1.0 + uStormFactor * 0.45);
      vec3 rMid = decodeHDR(texture2D(uReflectRT, reflUv).rgb);
      vec3 rUp  = decodeHDR(texture2D(uReflectRT, vec2(clamp(reflUv.x - waveX * 0.45, 0.008, 0.992), clamp(reflUv.y - vSpread, 0.008, 0.990))).rgb);
      vec3 rDn  = decodeHDR(texture2D(uReflectRT, vec2(clamp(reflUv.x + waveX * 0.45, 0.008, 0.992), clamp(reflUv.y + vSpread, 0.008, 0.990))).rgb);
      vec3 sceneRefl = rMid * 0.48 + rUp * 0.26 + rDn * 0.26;

      // 5. Dedicated Grazing Sky, Moonlit Sheen & Storm Forked-Lightning Reflection Ray
      vec2 skyReflUv = vec2(clamp(vUv.x + waveX * 1.45, 0.010, 0.990), clamp(0.018 + dv * 0.34, 0.010, 0.220));
      vec3 skyRefl = decodeHDR(texture2D(uReflectRT, skyReflUv).rgb);
      float fresnel = clamp(0.26 + 0.48 * smoothstep(0.45, 0.96, vUv.y) + 0.14 * (1.0 - smoothstep(0.0, 0.14, dv)), 0.20, 0.85);
      float ripCrest = 0.72 + 0.28 * sin(vUv.y * 235.0 - uTime * 4.0 * waveRate + nTurb * 4.4);

      float skyShare = mix(0.24, 0.42, fresnel) * (1.0 - underShip * 0.65);
      sceneRefl = mix(sceneRefl, skyRefl, skyShare * 0.56);

      // Moonlit silver-indigo grazing bay reflection at night (adds crisp contrast vs dark bridge/ship silhouettes, NEVER blows out!)
      float moonVis = uNightFactor * (1.0 - uStormFactor * 0.80) * (1.0 - uRaidFactor * 0.70) * (1.0 - underShip * 0.60);
      if (moonVis > 0.02) {
        float openBay = smoothstep(0.46, 0.78, vUv.y);
        float moonWave = 0.50 + 0.50 * pow(clamp(ripCrest, 0.0, 1.0), 1.8);
        sceneRefl += vec3(0.055, 0.098, 0.225) * (moonVis * (0.45 + 0.55 * openBay) * fresnel * moonWave);
      }

      // Live Swaying Hanging Dock Lantern & 3 Bridge Braziers Anisotropic Vertical Shimmer Columns
      float fireMood = max(uNightFactor, max(uRainFactor * 0.65, max(uStormFactor * 0.85, uSnowFactor * 0.70)));
      if (uLanternInt > 0.02 && vUv.y > uLanternPos.y + 0.02) {
        float dyL = vUv.y - uLanternPos.y;
        float dxL = abs(vUv.x - uLanternPos.x + waveX * 1.8) / (0.020 + dyL * 0.11);
        if (dxL < 2.4 && dyL < 0.46) {
          float lEnv = exp(-dxL * dxL * 1.45) * smoothstep(0.02, 0.06, dyL) * pow(clamp(1.0 - dyL / 0.46, 0.0, 1.0), 1.35);
          float lWave = 0.35 + 0.65 * pow(0.5 + 0.5 * sin(vUv.y * 245.0 - uTime * 4.4 + nTurb * 5.0), 2.4);
          sceneRefl += vec3(0.95, 0.56, 0.18) * (uLanternInt * lEnv * lWave * 0.55);
        }
      }
      if (fireMood > 0.12 && vUv.y > 0.44) {
        float bWave = 0.38 + 0.62 * pow(0.5 + 0.5 * sin(vUv.y * 225.0 - uTime * 3.8 + nTurb * 4.6), 2.2);
        float dyB = clamp((vUv.y - 0.44) / 0.48, 0.0, 1.0);
        float spreadB = 0.018 + dyB * 0.055;
        float b1 = exp(-pow((vUv.x - 0.369 + waveX * 1.6) / spreadB, 2.0));
        float b2 = exp(-pow((vUv.x - 0.422 + waveX * 1.6) / spreadB, 2.0)) * 1.15;
        float b3 = exp(-pow((vUv.x - 0.654 + waveX * 1.6) / spreadB, 2.0));
        float bVert = smoothstep(0.44, 0.52, vUv.y) * pow(1.0 - dyB, 1.25);
        sceneRefl += vec3(1.05, 0.52, 0.14) * ((b1 + b2 + b3) * bVert * bWave * fireMood * 0.38);
      }

      // Dramatic Dark Churning Storm Basin with Focused Electric-Blue Forked-Lightning Ripples (NEVER milky pale!)
      if (uLightningFlash > 0.03) {
        float boltBand = exp(-pow((vUv.x - uBoltX + waveX * 3.4) * 3.6, 2.0));
        float boltCore = exp(-pow((vUv.x - uBoltX + waveX * 2.4) * 9.0, 2.0));
        float boltRipple = 0.30 + 0.70 * pow(0.5 + 0.5 * sin(vUv.y * 225.0 - uTime * 5.6 + nTurb * 5.8), 1.85);
        vec3 boltCol = skyRefl * (0.44 + 0.56 * boltBand)
                     + vec3(0.28, 0.48, 1.05) * (uLightningFlash * (0.09 + 0.54 * boltBand + 0.36 * boltCore) * boltRipple);
        sceneRefl = mix(sceneRefl, max(sceneRefl * 0.76, boltCol), clamp(0.32 + uLightningFlash * 0.46, 0.0, 0.76));
      }

      // 6. Painterly Water Absorption Tint + Smooth Soft-Shoulder Energy & Sub-Bloom Luminance Clamp
      //    (Moody dramatic storm basin + GUARANTEES nightBay p99 <= 190 & ZERO HDR bloom bleed onto dock/bridge!)
      vec3 waterTint = mix(vec3(0.84, 0.92, 0.90), vec3(0.64, 0.76, 0.92), uNightFactor);
      waterTint = mix(waterTint, vec3(0.45, 0.57, 0.75), clamp(uRainFactor * 0.55 + uStormFactor * 0.85, 0.0, 0.88));
      waterTint = mix(waterTint, vec3(0.68, 0.84, 1.00), uSnowFactor * 0.55);
      vec3 reflCol = sceneRefl * waterTint * (0.86 + 0.22 * ripCrest);

      // Soft-shoulder Reinhard clamp + strict sub-bloom luminance cap (<= 0.70 day / <= 0.56 night&storm < uThreshold 0.78!)
      float shoulder = mix(0.32, 0.78, max(uNightFactor, uStormFactor * 0.75));
      reflCol = reflCol / (vec3(1.0) + reflCol * shoulder);
      float maxReflLum = mix(0.70, 0.56, max(uNightFactor, uStormFactor * 0.75));
      float rLum = dot(reflCol, vec3(0.2126, 0.7152, 0.0722));
      if (rLum > maxReflLum) {
        reflCol *= maxReflLum / max(rLum, 0.0001);
      }

      // 7. Calibrated Cinematic Fresnel Composite Alpha (vivid >=75% water coverage!)
      float baseMix = mix(0.48, 0.62, uNightFactor);
      baseMix = mix(baseMix, 0.64, uStormFactor * 0.85);
      baseMix += uLightningFlash * 0.12;
      float edgeSoft = smoothstep(0.12, 0.46, wCov);
      float outA = clamp(baseMix * (0.76 + 0.30 * fresnel) * edgeSoft, 0.0, 0.78);
      if (outA < 0.008) discard;

      gl_FragColor = vec4(encodeHDR(reflCol) * outA, outA);
    }
  `;

  // Independent Rigid-Body L3 Moored Bronze Ship (full normal/weather/snow/rain/point-light parity + dock occlusion!)
  const L3_SHIP_PROP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    varying vec2 vSceneUv;

    uniform sampler2D uShipTex;
    uniform sampler2D uShipNormal;
    uniform sampler2D uDockOccTex;
    uniform vec4  uDockOccRect;
    uniform vec2  uTexelSize;
    uniform vec2  uSceneRes;
    uniform float uShipRollRad;

    uniform vec3  uSunRefDir;
    uniform vec3  uSunDir;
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

    uniform int   uLightCount;
    uniform vec4  uLightPosRad[24];
    uniform vec4  uLightColInt[24];

    ${GLSL_NOISE}

    void main(void) {
      vec4 raw = texture2D(uShipTex, vUv);
      if (raw.a < 0.02) discard;

      // Exact single-pixel occlusion behind the weather-shaded foreground wooden dock & corner bollard!
      float occA = 0.0;
      vec2 dUv = (vSceneUv - uDockOccRect.xy) / uDockOccRect.zw;
      if (dUv.x >= 0.0 && dUv.x <= 1.0 && dUv.y >= 0.0 && dUv.y <= 1.0) {
        occA = texture2D(uDockOccTex, dUv).a;
      }
      float outA = raw.a * (1.0 - occA);
      if (outA < 0.015) discard;

      vec3 albSrgb = raw.rgb;
      float lSrgb = dot(albSrgb, vec3(0.299, 0.587, 0.114));
      vec3 albLin = pow(max(albSrgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));

      vec3 nRaw = texture2D(uShipNormal, vUv).rgb * 2.0 - 1.0;
      float cr = cos(uShipRollRad), sr = sin(uShipRollRad);
      vec3 N = normalize(vec3(nRaw.x * cr - nRaw.y * sr, nRaw.x * sr + nRaw.y * cr, max(nRaw.z, 0.25)));

      // Time-of-day directional relighting & painterly grading (100% matching MIDGROUND_CINEMA_FRAG!)
      float refNdl = dot(N, normalize(uSunRefDir));
      float curNdl = dot(N, normalize(uSunDir));
      float relightDelta = clamp((curNdl - refNdl) * 0.85, -0.22, 0.30);

      float litWeight = smoothstep(0.04, 0.48, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litWeight);

      float wetAmt = clamp(uRainFactor * 0.90 + uStormFactor * 1.0, 0.0, 1.0);
      float wetDark = mix(1.0, 0.60, uRainFactor) * mix(1.0, 0.52, uStormFactor);
      vec3 wetAlb = albLin * wetDark;
      float wLum = dot(wetAlb, vec3(0.2126, 0.7152, 0.0722));
      float overcastDesat = clamp(uRainFactor * 0.38 + uStormFactor * 0.38 + uRaidFactor * 0.40, 0.0, 0.52);
      wetAlb = mix(wetAlb, vec3(wLum), overcastDesat);

      vec3 col = wetAlb * gradeTint;

      float clearRimGate = clamp(1.0 - uRainFactor * 0.92 - uStormFactor * 0.98 - uRaidFactor * 0.85, 0.0, 1.0);
      float rimCatch = max(curNdl, 0.0) * (0.55 + 0.45 * litWeight);
      col += wetAlb * uRimColor * (rimCatch * uRimStrength * clearRimGate);
      col *= (1.0 + relightDelta * mix(0.26, 0.40, uNightFactor) * (0.30 + 0.70 * clearRimGate));

      if (uAutumnFactor > 0.01) {
        vec3 autGrade = mix(vec3(0.86, 0.90, 1.04), vec3(1.14, 0.94, 0.72), litWeight);
        col *= mix(vec3(1.0), autGrade, uAutumnFactor * (1.0 - uNightFactor * 0.55) * 0.68);
      }
      if (uRainFactor > 0.01 || uStormFactor > 0.01) {
        vec3 rainMood = mix(vec3(0.58, 0.69, 0.85), vec3(0.30, 0.42, 0.66), uStormFactor);
        col *= mix(vec3(1.0), rainMood, clamp(uRainFactor * 0.84 + uStormFactor * 0.94, 0.0, 0.94));
      }
      if (uRaidFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(0.38, 0.30, 0.31), uRaidFactor * 0.88);
      }

      // Wet-timber & bronze gunwale specular sheen in Rain & Storm
      float wetCrispSpec = 0.0;
      float wetUpFace = 0.0;
      if (wetAmt > 0.02) {
        vec3 wetN = normalize(vec3(N.x * 3.0, N.y * 3.8, 0.88));
        vec3 H = normalize(normalize(vec3(0.0, 0.25, 0.97)) + normalize(vec3(-0.22, 0.78, 0.58)));
        float specTight = pow(max(dot(wetN, H), 0.0), 28.0);
        float woodPuddle = smoothstep(0.28, 0.74, fbm2(vUv * vec2(14.0, 18.0)));
        float upSlope = smoothstep(0.10, 0.58, N.y);
        wetUpFace = clamp((upSlope * 0.70 + smoothstep(0.38, 0.74, lSrgb) * 0.35) * woodPuddle, 0.0, 1.0);
        wetCrispSpec = specTight * wetAmt * (0.55 + 0.45 * woodPuddle);
        vec3 wetSkyRefl = mix(vec3(0.32, 0.42, 0.56), vec3(0.09, 0.14, 0.26), max(uNightFactor, uStormFactor * 0.75));
        col += wetSkyRefl * (wetUpFace * wetAmt * 0.24 + wetCrispSpec * 0.24);
      }

      // Winter Frostpunk upward-facing frost/snow strictly on thick horizontal surfaces (yardarm, sail top, gunwale, benches — NEVER thin rigging ropes!)
      if (uSnowFactor > 0.01) {
        float aUp = texture2D(uShipTex, clamp(vUv - vec2(0.0, uTexelSize.y * 4.0), 0.0, 1.0)).a;
        float aDn = texture2D(uShipTex, clamp(vUv + vec2(0.0, uTexelSize.y * 4.5), 0.0, 1.0)).a;
        float solidThickness = smoothstep(0.45, 0.88, aDn);
        float topEdge = smoothstep(0.08, 0.62, raw.a - aUp) * solidThickness;
        float lDn = dot(texture2D(uShipTex, clamp(vUv + vec2(0.0, uTexelSize.y * 5.0), 0.0, 1.0)).rgb, vec3(0.2126, 0.7152, 0.0722));
        float topLedge = max(0.0, lSrgb - lDn) * 2.1 * solidThickness;
        float effNy = clamp(N.y * 4.2 + topEdge * 0.78 + topLedge * 0.90 + smoothstep(0.48, 0.80, lSrgb) * 0.28 * solidThickness, 0.0, 1.0);
        float snowMask = smoothstep(0.44, 0.86, effNy) * smoothstep(0.25, 0.75, aDn);
        float notDarkHull = smoothstep(0.16, 0.44, lSrgb + topEdge * 0.34);
        float drift = 0.78 + 0.30 * fbm2(vUv * vec2(12.0, 16.0));
        float snowW = clamp(snowMask * notDarkHull * drift * uSnowFactor, 0.0, 0.84);

        float wLumNow = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = mix(col, vec3(wLumNow), uSnowFactor * 0.36);
        vec3 winterGrade = mix(vec3(0.58, 0.74, 1.04), vec3(0.48, 0.66, 1.04), uNightFactor);
        col *= mix(vec3(1.0), winterGrade, uSnowFactor * 0.76);

        vec3 snowShd = mix(vec3(0.30, 0.45, 0.68), vec3(0.05, 0.10, 0.24), uNightFactor);
        vec3 snowLit = mix(vec3(0.80, 0.89, 1.02), vec3(0.13, 0.22, 0.42), uNightFactor);
        vec3 snowCol = mix(snowShd, snowLit, smoothstep(0.22, 0.68, lSrgb + topEdge * 0.3));
        col = mix(col, snowCol, snowW * 0.82);
      }

      // Storm lightning illumination
      if (uLightningFlash > 0.01) {
        vec3 boltDir = normalize(vec3(0.22, -0.58, 0.78));
        float softKey = 0.22 + 0.78 * clamp((dot(N, boltDir) + 0.28) / 1.28, 0.0, 1.0);
        col += wetAlb * vec3(0.44, 0.62, 1.06) * (uLightningFlash * softKey * 0.30)
             + vec3(0.46, 0.68, 1.18) * ((wetCrispSpec * 0.22 + wetUpFace * 0.05) * uLightningFlash);
      }

      // L3 Dynamic Point Lights (bridge braziers + swaying dock lantern + harbor window bounce!)
      float aspect = uSceneRes.x / max(uSceneRes.y, 1.0);
      float warmMoodBoost = 1.0 + uSnowFactor * 0.48 + uRainFactor * 0.38 + uStormFactor * 0.55 + uRaidFactor * 0.42;
      vec3 pointAcc = vec3(0.0);
      for (int i = 0; i < 24; i++) {
        if (i >= uLightCount) break;
        vec2 lp = uLightPosRad[i].xy;
        float rad = uLightPosRad[i].z * 1.05;
        float lint = uLightColInt[i].w * warmMoodBoost;
        if (lint <= 0.005) continue;
        vec2 dUvL = vec2((vSceneUv.x - lp.x) * aspect, vSceneUv.y - lp.y);
        float d = length(dUvL);
        if (d < rad) {
          float normD = d / rad;
          float att = pow(clamp(1.0 - normD, 0.0, 1.0), 2.1) / (1.0 + 3.8 * normD * normD);
          vec3 L = normalize(vec3(-dUvL.x, -dUvL.y, 0.18));
          float wrapN = clamp((dot(N, L) + 0.45) / 1.45, 0.0, 1.0);
          pointAcc += wetAlb * uLightColInt[i].rgb * (lint * att * wrapN * 1.05 * (1.0 + wetUpFace * wetAmt * 0.7));
        }
      }
      col += pointAcc;

      // Subtle atmospheric perspective matching L3 depth ~0.22
      col = mix(col, uFogColor, clamp(uFogStrength * 0.16 + uRainFactor * 0.05 + uStormFactor * 0.05, 0.0, 0.25));

      vec3 enc = encodeHDR(col);
      gl_FragColor = vec4(enc * outA, outA);
    }
  `;

  // Independent Rigid-Pendulum L3 Dock Hanging Lantern (2x supersampled bronze hood + crisp top frost + HDR bloom!)
  const L3_LANTERN_PROP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    varying vec2 vSceneUv;

    uniform sampler2D uLanternTex;
    uniform sampler2D uLanternEmi;
    uniform vec2  uTexelSize;
    uniform float uTime;
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uAutumnFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;

    ${GLSL_NOISE}

    void main(void) {
      vec4 raw = texture2D(uLanternTex, vUv);
      if (raw.a < 0.02) discard;

      float lSrgb = dot(raw.rgb, vec3(0.299, 0.587, 0.114));
      vec3 albLin = pow(max(raw.rgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      vec3 gradeTint = mix(uShadowTint, uKeyTint, smoothstep(0.04, 0.50, lum));
      float wetDark = mix(1.0, 0.66, uRainFactor) * mix(1.0, 0.56, uStormFactor);
      vec3 col = albLin * wetDark * gradeTint;

      if (uRainFactor > 0.01 || uStormFactor > 0.01) {
        vec3 rainMood = mix(vec3(0.60, 0.70, 0.85), vec3(0.34, 0.46, 0.68), uStormFactor);
        col *= mix(vec3(1.0), rainMood, clamp(uRainFactor * 0.80 + uStormFactor * 0.90, 0.0, 0.90));
      }
      if (uSnowFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(0.60, 0.75, 1.02), uSnowFactor * 0.72);
        // Crisp organic frost cap strictly along upper sloped bronze hood crown (NO flat grey band sticker!)
        float aUp = texture2D(uLanternTex, clamp(vUv - vec2(0.0, uTexelSize.y * 4.5), 0.0, 1.0)).a;
        float topEdge = smoothstep(0.08, 0.62, raw.a - aUp);
        float hoodBand = smoothstep(0.19, 0.28, vUv.y) * smoothstep(0.42, 0.31, vUv.y);
        float frostMask = hoodBand * clamp(topEdge * 0.85 + smoothstep(0.36, 0.62, lSrgb) * 0.25, 0.0, 1.0);
        vec3 frostCol = mix(vec3(0.78, 0.89, 1.02), vec3(0.14, 0.24, 0.44), uNightFactor);
        col = mix(col, frostCol, frostMask * uSnowFactor * 0.68);
      }
      if (uAutumnFactor > 0.01) {
        col *= mix(vec3(1.0), vec3(1.08, 0.92, 0.76), uAutumnFactor * 0.45);
      }
      if (uLightningFlash > 0.01) {
        col += albLin * vec3(0.45, 0.62, 1.05) * (uLightningFlash * 0.30);
      }

      // Warm HDR incandescent glass panes feeding directly into Multi-Pass Warm-Gold Bloom!
      vec3 emiSrgb = texture2D(uLanternEmi, vUv).rgb;
      float emiMag = max(emiSrgb.r, max(emiSrgb.g, emiSrgb.b));
      if (emiMag > 0.01) {
        vec3 emiLin = pow(max(emiSrgb, vec3(0.0)), vec3(2.2));
        float flick = 0.92 + 0.08 * sin(uTime * 6.8 + 1.2) + 0.05 * sin(uTime * 13.4);
        float mood = max(uNightFactor, max(uSnowFactor * 0.78, max(uRainFactor * 0.68, max(uStormFactor * 0.90, uRaidFactor * 0.85))));
        float glowGain = (0.38 + smoothstep(0.08, 0.82, mood) * 2.85) * flick;
        col += emiLin * vec3(1.26, 0.78, 0.26) * glowGain;
      }

      vec3 enc = encodeHDR(col);
      gl_FragColor = vec4(enc * raw.a, raw.a);
    }
  `;

  // Unified Native 6/8-Frame Zero-Optical-Flow Actor Shader
  // Supports:
  //   uClipMode 0 = L2 Harbor walkers (depth + stall/crate G-mask)
  //   uClipMode 1 = L3 Stone Bridge walkers (R parapet/piers/braziers mask + 3-brazier light)
  //   uClipMode 2 = L3 Far-Shore Quay & Small-Jetty sailors (G posts/stair/amphora mask + grounded cast shadow)
  //   uClipMode 3 = L2 Stone Bridge walkers (R near parapet/braziers mask + 4-brazier light)
  //   uClipMode 4 = L3 Foreground Wooden Dock Porters (8-col atlas: 6 walk + 2 unload/load, grounded shadow + calibrated Night/Rain parity + clamped lantern bounce)
  //   uClipMode 5 = L2 Bronze Smelter Smiths & Ore Haulers (depth occlusion + grounded shadow + 3-furnace forge firelight)
  const NATIVE_WALKER_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uWalkerAtlas;
    uniform sampler2D uDepth;
    uniform sampler2D uOccluderMask;
    uniform float uAtlasCols;      // 6.0 (walkers_6f / l2_smiths_6f) or 8.0 (l3_dock_porters_8f)
    uniform float uFrameIdx;       // Strict integer (ZERO interpolation / ZERO optical flow!)
    uniform float uRowIdx;         // 0 or 1
    uniform float uFlipX;          // +1 facing right, -1 facing left
    uniform vec2  uScenePos;       // foot anchor in scene UV
    uniform vec2  uSceneSize;      // quad size in scene UV
    uniform vec2  uAnchorUv;       // [0.5, 120/128] or [0.5, 150/160]
    uniform float uUnitDepth;      // expected walkway depth
    uniform float uClipMode;       // 0..5
    uniform float uIsStationary;   // 1.0 for stationary anvil blacksmith (widens grounded anvil+sandal shadow)
    uniform float uCarryLantern;   // 1.0 for selective L2 night walkers
    uniform float uOpacity;
    uniform float uTime;
    uniform float uPhase;

    uniform vec2  uLanternPos;     // Live swinging L3 dock hanging lantern UV (used in mode 4)
    uniform float uLanternInt;     // Live L3 dock hanging lantern intensity (used in mode 4)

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
    uniform float uFixPolish;

    ${GLSL_NOISE}

    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 sceneUv = uScenePos + (vUv - uAnchorUv) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      // Pixel-Exact Foreground Occlusion Gating!
      float clipMask = 1.0;
      if (uClipMode > 0.5 && uClipMode < 1.5) {
        // Mode 1: L3 Stone Bridge (exact parapet coping + Pier 2/3 step-ups + tight bronze brazier bowls/flames + right bush!)
        float occ = texture2D(uOccluderMask, sceneUv).r;
        clipMask = 1.0 - smoothstep(0.18, 0.72, occ);
        if (clipMask < 0.02) discard;
      } else if (uClipMode > 1.5 && uClipMode < 2.5) {
        // Mode 2: L3 Far-Shore Quay & Small Jetty (exact 4 wooden jetty mooring posts + stone stair lip + right amphora!)
        float occ = texture2D(uOccluderMask, sceneUv).g;
        clipMask = 1.0 - smoothstep(0.18, 0.72, occ);
        if (clipMask < 0.02) discard;
      } else if (uClipMode > 2.5 && uClipMode < 3.5) {
        // Mode 3: L2 Stone Bridge (exact near stone parapet wall + 2 front bronze braziers/piers/flames!)
        float occ = texture2D(uOccluderMask, sceneUv).r;
        clipMask = 1.0 - smoothstep(0.18, 0.72, occ);
        if (clipMask < 0.02) discard;
      } else if (uClipMode > 3.5 && uClipMode < 4.5) {
        // Mode 4: L3 Foreground Wooden Dock Porters (open dock planking strictly behind front bollards & in front of ship!)
        clipMask = 1.0;
      } else if (uClipMode > 4.5) {
        // Mode 5: L2 Bronze Smelter Smiths & Ore Haulers (depth-occluded behind walls, sheds & blast furnaces!)
        float sceneDepth = (texture2D(uDepth, sceneUv).r * 65280.0 + texture2D(uDepth, sceneUv).g * 255.0) / 65535.0;
        if (sceneDepth < uUnitDepth - 0.036) discard;
      } else {
        // Mode 0: L2 Harbor Walkways (depth map + foreground market stall/crate/awning G-channel safety occluder!)
        float sceneDepth = (texture2D(uDepth, sceneUv).r * 65280.0 + texture2D(uDepth, sceneUv).g * 255.0) / 65535.0;
        if (sceneDepth < uUnitDepth - 0.032) discard;
        float occG = texture2D(uOccluderMask, sceneUv).g;
        clipMask = 1.0 - smoothstep(0.22, 0.75, occG);
        if (clipMask < 0.02) discard;
      }

      // Sample native discrete sprite cell with horizontal flip (ZERO optical-flow interpolation!)
      vec2 loc = vUv;
      float cols = max(uAtlasCols, 1.0);
      float sx = (uFlipX < 0.0) ? (1.0 - loc.x) : loc.x;
      vec2 cellUv = vec2(
        (floor(uFrameIdx + 0.1) + clamp(sx, 0.008, 0.992)) / cols,
        (floor(uRowIdx + 0.1) + clamp(loc.y, 0.008, 0.992)) / 2.0
      );
      vec4 tex = texture2D(uWalkerAtlas, cellUv);

      // Grounded Contact AO & Directional Cast Shadow on open walkways (strictly disabled on parapet-occluded bridge modes 1 & 3!)
      float shdA = 0.0;
      bool isDockPorter = (uClipMode > 3.5 && uClipMode < 4.5);
      bool isSmelter = (uClipMode > 4.5);
      if (uClipMode < 0.5 || isSmelter) {
        // L2 harbor & smelter walkways: soft contact shadow under sandals (widened for stationary blacksmith + anvil base!)
        vec2 shdRad = (isSmelter && uIsStationary > 0.5) ? vec2(0.26, 0.048) : vec2(0.17, 0.038);
        vec2 dp = (loc - uAnchorUv) / shdRad;
        shdA = exp(-dot(dp, dp)) * (isSmelter ? 0.48 : 0.40) * (1.0 - uNightFactor * 0.52) * (1.0 - uRainFactor * 0.32);
      } else if (uClipMode > 1.5 && uClipMode < 2.5) {
        // L3 far-shore quay & jetty: crisp leftward warm-brown sun shadow matching the quay awning post!
        vec2 dpCore = (loc - uAnchorUv) / vec2(0.16, 0.035);
        vec2 dpCast = (loc - (uAnchorUv + vec2(-0.14, 0.004))) / vec2(0.26, 0.044);
        float sunVis = (1.0 - uNightFactor * 0.68) * (1.0 - clamp(uRainFactor * 0.55 + uStormFactor * 0.75, 0.0, 0.85));
        shdA = max(exp(-dot(dpCore, dpCore)) * 0.48, exp(-dot(dpCast, dpCast)) * 0.38 * sunVis);
      } else if (isDockPorter) {
        // L3 foreground wooden dock porters: solid foot contact AO + lower-right directional sun shadow matching dock bollards!
        vec2 dpCore = (loc - (uAnchorUv + vec2(0.0, 0.004))) / vec2(0.165, 0.034);
        vec2 dpCast = (loc - (uAnchorUv + vec2(0.115, 0.032))) / vec2(0.235, 0.048);
        float sunVis = (1.0 - uNightFactor * 0.76) * (1.0 - clamp(uRainFactor * 0.62 + uStormFactor * 0.82, 0.0, 0.88));
        float aoGain = mix(0.66, 0.38, uNightFactor * 0.72) * mix(1.0, 0.76, clamp(uRainFactor + uStormFactor, 0.0, 1.0));
        shdA = clamp(max(exp(-dot(dpCore, dpCore)) * aoGain, exp(-dot(dpCast, dpCast)) * 0.44 * sunVis), 0.0, 0.70);
      }

      // Selective restrained L2 night lantern pinpoint (hand-held, NEVER a blown-out fireball!)
      float lanternA = 0.0;
      vec3 lanternRgb = vec3(0.0);
      if (uCarryLantern > 0.5) {
        float lVis = smoothstep(0.28, 0.84, max(uNightFactor, max(uSnowFactor * 0.42, max(uRainFactor * 0.32, uStormFactor * 0.50))));
        if (lVis > 0.02) {
          vec2 lp = (loc - vec2(0.5 + 0.19 * uFlipX, 0.62));
          float flick = 0.88 + 0.12 * sin(uTime * 9.0 + uPhase * 3.1);
          float lCore = exp(-dot(lp, lp) * 950.0);
          float lHalo = exp(-dot(lp, lp) * 95.0);
          lanternRgb = vec3(1.18, 0.58, 0.15) * flick * (lCore * 0.95 + lHalo * 0.24) * lVis;
          lanternA = clamp((lCore + lHalo * 0.34) * lVis, 0.0, 0.88);
        }
      }

      if (tex.a < 0.04 && shdA < 0.02 && lanternA < 0.02) discard;

      // Shade actor with calibrated Bronze-Age painterly exposure matching dock timber, stone & crowds!
      float baseGain = isDockPorter ? 0.88 : (isSmelter ? 0.86 : 0.84);
      vec3 albLin = pow(max(tex.rgb, vec3(0.0)), vec3(2.2)) * baseGain;
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float litW = smoothstep(0.04, 0.50, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litW);

      // Calibrated wetDark & overcastDesat parity with MIDGROUND_CINEMA_FRAG wet timber & stone!
      float wetAmt = clamp(uRainFactor * 0.90 + uStormFactor, 0.0, 1.0);
      float wetDark = isDockPorter
        ? (mix(1.0, 0.72, uRainFactor) * mix(1.0, 0.54, uStormFactor))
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
          // Cool-blue rain-night sky wet-sheen along head/shoulders/upper torso + subtle wet-plank night sky bounce
          // Keeps both 2K dock porters harmoniously within -16% ~ +14% of MIDGROUND_CINEMA_FRAG wet timber planks!
          float upperCatch = 1.0 - smoothstep(0.14, 0.58, loc.y);
          float sheenProfile = mix(upperCatch, 0.48 + 0.52 * upperCatch, uNightFactor);
          float wetSheen = sheenProfile * wetAmt * (0.11 + 0.18 * uNightFactor) * mix(1.0, 0.55, uStormFactor);
          col += mix(wetAlb, vec3(0.18, 0.24, 0.34), 0.70) * vec3(0.36, 0.50, 0.72) * wetSheen;

          // Switch 4: L3 Night-Rain right-dock (dockUpper, u >= 0.485) calibrated linear-HDR wet-bay bounce!
          // Strictly isolated past u=0.455 so dockMain (u <= 0.422) right half is NEVER lifted!
          if (uFixPolish > 0.5) {
            float rightOpen = smoothstep(0.455, 0.505, sceneUv.x);
            float nightRain = uNightFactor * clamp(uRainFactor + uStormFactor * 0.65, 0.0, 1.0);
            if (nightRain > 0.02 && rightOpen > 0.01) {
              float bodyFill = 0.64 + 0.36 * (1.0 - smoothstep(0.10, 0.72, loc.y));
              col += mix(wetAlb, vec3(0.24, 0.30, 0.40), 0.45) * vec3(0.46, 0.58, 0.78) * (rightOpen * nightRain * bodyFill * 0.055);
            }
          }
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
        float clump = isDockPorter ? (0.45 + 0.55 * smoothstep(0.25, 0.75, fbm2(loc * 24.0))) : 1.0;
        vec3 sCol = mix(vec3(0.78, 0.88, 1.02), vec3(0.14, 0.24, 0.44), uNightFactor);
        col = mix(col, sCol, topHat * clump * uSnowFactor * (isDockPorter ? 0.24 : 0.30));
      }
      if (uLightningFlash > 0.01) {
        col += wetAlb * vec3(0.44, 0.62, 1.05) * (uLightningFlash * 0.28);
      }

      // Localized Physically-Clamped Firelight Bounce!
      float fireVis = 0.06 + 1.05 * max(uNightFactor, max(uSnowFactor * 0.75, max(uRainFactor * 0.65, uStormFactor * 0.85)));
      if (uClipMode > 0.5 && uClipMode < 1.5) {
        // L3 Bridge 3 braziers
        float d1 = length((sceneUv - vec2(0.369, 0.215)) * vec2(1.77, 1.0));
        float d2 = length((sceneUv - vec2(0.422, 0.195)) * vec2(1.77, 1.0));
        float d3 = length((sceneUv - vec2(0.654, 0.215)) * vec2(1.77, 1.0));
        float firePool = exp(-d1 * d1 * 95.0) * 0.95 + exp(-d2 * d2 * 78.0) * 1.15 + exp(-d3 * d3 * 90.0) * 0.95;
        col += wetAlb * vec3(1.18, 0.54, 0.16) * (firePool * fireVis * 1.15);
      } else if (uClipMode > 2.5 && uClipMode < 3.5) {
        // L2 Bridge 4 braziers
        float d1 = length((sceneUv - vec2(0.333, 0.626)) * vec2(1.77, 1.0));
        float d2 = length((sceneUv - vec2(0.373, 0.602)) * vec2(1.77, 1.0));
        float d3 = length((sceneUv - vec2(0.490, 0.682)) * vec2(1.77, 1.0));
        float d4 = length((sceneUv - vec2(0.525, 0.655)) * vec2(1.77, 1.0));
        float firePool = exp(-d1 * d1 * 280.0) + exp(-d2 * d2 * 280.0) + exp(-d3 * d3 * 260.0) + exp(-d4 * d4 * 260.0);
        col += wetAlb * vec3(1.18, 0.54, 0.16) * (firePool * fireVis * 1.10);
      } else if (isDockPorter && uLanternInt > 0.01) {
        // L3 Dock Porters: directional warm bounce from swaying hanging lantern (loc.x=0 is ALWAYS screen-left facing lantern!)
        vec2 dl = vec2((sceneUv.x - uLanternPos.x) * 1.777, sceneUv.y - uLanternPos.y);
        float d = length(dl);
        if (uFixPolish > 0.5) {
          float lRad = 0.48;
          // Human torso occupies loc.x in ~[0.35..0.65] inside square sprite quad; align chiaroscuro to torso center!
          float rightShadowGate = smoothstep(0.47, 0.42, sceneUv.x) * uNightFactor * wetAmt;
          float rightSide = smoothstep(0.46, 0.58, loc.x);
          col *= mix(1.0, 0.62, rightSide * rightShadowGate);
          if (d < lRad) {
            float normD = d / lRad;
            float att = pow(clamp(1.0 - normD, 0.0, 1.0), 1.50) / (1.0 + 1.5 * normD * normD);
            float leftFace = 1.0 - smoothstep(0.43, 0.55, loc.x);
            float sideCatch = 0.03 + 0.97 * leftFace;
            col += wetAlb * vec3(1.18, 0.62, 0.20) * (uLanternInt * att * sideCatch * 0.40);
          }
        } else {
          float lRad = 0.36;
          if (d < lRad) {
            float normD = d / lRad;
            float att = pow(clamp(1.0 - normD, 0.0, 1.0), 1.65) / (1.0 + 1.8 * normD * normD);
            float sideCatch = 0.64 + 0.36 * (1.0 - smoothstep(0.22, 0.75, loc.x));
            float nightRainDamp = mix(1.0, 0.90, uNightFactor * wetAmt);
            col += wetAlb * vec3(1.08, 0.56, 0.18) * (uLanternInt * att * sideCatch * 0.30 * nightRainDamp);
          }
        }
      } else if (isSmelter) {
        // L2 Bronze Smelter: directional warm amber forge firelight from all 3 blast furnaces (warm facing side, shaded back!)
        vec2 v1 = vec2(0.183, 0.557) - sceneUv;
        vec2 v2 = vec2(0.243, 0.524) - sceneUv;
        vec2 v3 = vec2(0.339, 0.557) - sceneUv;
        float f1 = length(v1 * vec2(1.777, 1.0));
        float f2 = length(v2 * vec2(1.777, 1.0));
        float f3 = length(v3 * vec2(1.777, 1.0));
        float w1 = exp(-f1 * f1 * 380.0) * 0.95;
        float w2 = exp(-f2 * f2 * 400.0) * 0.85;
        float w3 = exp(-f3 * f3 * 380.0) * 0.90;
        float forgePool = w1 + w2 + w3;
        vec2 fDir = v1 * w1 + v2 * w2 + v3 * w3;
        float fDirX = fDir.x / max(length(fDir), 0.0001);
        float faceFactor = clamp(0.5 + (loc.x - 0.5) * fDirX * 2.2, 0.0, 1.0);
        float forgeVis = 0.16 + 0.76 * max(uNightFactor, max(uSnowFactor * 0.72, max(uRainFactor * 0.60, uStormFactor * 0.82)));
        col += wetAlb * vec3(1.10, 0.48, 0.15) * (forgePool * forgeVis * 0.58 * (0.42 + 0.58 * faceFactor));
      }

      // Atmospheric haze matching scene distance (dock porters are foreground ~0.12; bridge/farQuay mid-far!)
      bool isL3Mid = (uClipMode > 0.5 && uClipMode < 2.5);
      float hazeW = isDockPorter
        ? clamp(uFogStrength * 0.12 + uRainFactor * 0.04 + uStormFactor * 0.04, 0.0, 0.18)
        : (isL3Mid
          ? clamp(uFogStrength * 0.42 + uRainFactor * 0.12 + uSnowFactor * 0.10, 0.0, 0.38)
          : clamp(uFogStrength * 0.28 + uRainFactor * 0.10 + uSnowFactor * 0.08, 0.0, 0.32));
      col = mix(col, uFogColor, hazeW);

      // Composite contact shadow -> actor body -> optional restrained L2 night lantern
      vec3 shdRgb = mix(vec3(0.016, 0.012, 0.009), vec3(0.022, 0.044, 0.092), uSnowFactor * (1.0 - uNightFactor * 0.5));
      float bodyA = tex.a * clipMask;
      float baseA = max(shdA * clipMask, bodyA);
      vec3 outCol = mix(shdRgb, col, smoothstep(0.04, 0.35, bodyA));
      outCol += lanternRgb * clipMask;
      float outA = max(baseA, lanternA * clipMask) * uOpacity;
      if (outA < 0.01) discard;

      vec3 enc = encodeHDR(outCol);
      gl_FragColor = vec4(enc * outA, outA);
    }
  `;

  // =========================================================================
  // 9. MULTI-PASS WARM-GOLD HDR BLOOM & FINAL CINEMA POST-PROCESS + L2<->L3 RADIAL BLUR
  // =========================================================================
  const BLOOM_EXTRACT_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uSceneTex;
    uniform sampler2D uActiveObjId;
    uniform vec2  uObjIdUvShift;
    uniform float uL3WaterBloomGuard; // 1.0 in L3 proxy mode: suppresses water-basin bloom so M3 reflections never bleed bloom onto dock/bridge
    uniform float uThreshold;
    uniform float uKnee;
    ${GLSL_NOISE}
    void main(void) {
      vec3 hdr = decodeHDR(texture2D(uSceneTex, vUv).rgb);
      float lum = dot(hdr, vec3(0.2126, 0.7152, 0.0722));
      float soft = smoothstep(uThreshold, uThreshold + uKnee, lum);
      if (uL3WaterBloomGuard > 0.5 && soft > 0.0) {
        vec2 oUv = clamp(vUv + uObjIdUvShift, vec2(0.0), vec2(1.0));
        float oid = floor(texture2D(uActiveObjId, oUv).r * 255.0 + 0.5);
        if (abs(oid - 2.0) < 0.5) soft = 0.0;
      }
      // Favor warm golden fires/lanterns/ziggurat while preserving clean cool lightning flashes
      float warmBias = smoothstep(0.0, 0.35, hdr.r - hdr.b);
      vec3 tint = mix(vec3(0.90, 0.96, 1.08), vec3(1.16, 0.88, 0.54), warmBias);
      vec3 bright = min(hdr * soft * tint, vec3(5.0));
      gl_FragColor = vec4(encodeHDR(bright), 1.0);
    }
  `;

  const BLOOM_BLUR_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uTex;
    uniform vec2 uDir; // texelStep * direction * radius
    ${GLSL_NOISE}
    void main(void) {
      // 9-tap separable Gaussian in linear HDR space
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

  const CINEMA_POST_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSceneTex;
    uniform sampler2D uTransTex;       // Secondary scene during 0.55s radial-blur L2<->L3 transition
    uniform sampler2D uBloomTex;
    uniform sampler2D uDepthTex;
    uniform sampler2D uGrainTex;
    uniform sampler2D uActiveObjId;    // 0-AA NEAREST Object-ID for bilateral sky/water seam protection
    uniform float     uHasActiveObjId; // 1.0 when proxy mode active & Object-ID loaded (0.0 in original d250732)
    uniform vec2      uObjIdUvShift;   // Plane-2 parallax UV shift for exact Object-ID alignment
    uniform vec2  uTexelSize;
    uniform vec2  uResolution;
    uniform vec2  uBaseParallax;       // Used ONLY in legacy baseline A/B mode!
    uniform float uIsBaseline;         // 1.0 = old single-layer baseline, 0.0 = cinema full FX
    uniform float uBloomStrength;
    uniform float uDofEnabled;
    uniform float uGrainEnabled;
    uniform float uZoom;               // Current camera zoom (attenuates hd2k CAS at 1.0x to prevent downscale shimmer)
    uniform float uIsHd2k;             // 1.0 when rendering 2688x1512 HDR target, 0.0 for 1344x756
    uniform float uFixPolish;          // Switch 4: 1.0 = 4-tap hd2k prefilter + fixed bottom DoF, 0.0 = original d250732
    uniform float uPrefilterRad;       // Default 0.62 diagonal texel radius for hd2k 1.0x downscale prefilter
    uniform float uTransMix;           // 0 = pure uSceneTex, 0..1 = crossfade to uTransTex
    uniform float uTransBlur;          // 0..1 radial zoom-blur peak during L2<->L3 dive
    uniform vec2  uTransFocus;         // Radial blur focus UV (harbor [0.56, 0.735])

    ${GLSL_NOISE}

    vec3 acesFilmic(vec3 x) {
      x = max(x, vec3(0.0));
      const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
      return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    }

    vec3 sampleRadial(sampler2D tex, vec2 uv, vec2 focus, float amt) {
      vec2 dir = (uv - focus) * amt * 0.045;
      vec3 sum = decodeHDR(texture2D(tex, uv).rgb) * 0.28;
      sum += decodeHDR(texture2D(tex, clamp(uv - dir * 0.35, 0.002, 0.998)).rgb) * 0.22;
      sum += decodeHDR(texture2D(tex, clamp(uv - dir * 0.70, 0.002, 0.998)).rgb) * 0.18;
      sum += decodeHDR(texture2D(tex, clamp(uv + dir * 0.35, 0.002, 0.998)).rgb) * 0.18;
      sum += decodeHDR(texture2D(tex, clamp(uv + dir * 0.75, 0.002, 0.998)).rgb) * 0.14;
      return sum;
    }

    vec3 sampleLegacyBright(vec2 uv) {
      vec3 h = decodeHDR(texture2D(uSceneTex, clamp(uv, vec2(0.002), vec2(0.998))).rgb);
      float lum = dot(h, vec3(0.2126, 0.7152, 0.0722));
      return h * smoothstep(1.30, 2.75, lum);
    }

    void main(void) {
      vec2 uv = vUv;

      // --- LEGACY SINGLE-LAYER BASELINE MODE (100% Apples-to-Apples A/B Reference!) ---
      if (uIsBaseline > 0.5) {
        float d0 = unpackRG16(texture2D(uDepthTex, vUv).rgb);
        vec2 pUv = vUv + uBaseParallax * (0.48 - d0);
        float d1 = unpackRG16(texture2D(uDepthTex, clamp(pUv, vec2(0.002), vec2(0.998))).rgb);
        uv = clamp(vUv + uBaseParallax * (0.48 - mix(d0, d1, 0.5)), vec2(0.001), vec2(0.999));

        vec3 center = texture2D(uSceneTex, uv).rgb;
        vec3 n = texture2D(uSceneTex, uv + vec2(0.0, -uTexelSize.y)).rgb;
        vec3 s = texture2D(uSceneTex, uv + vec2(0.0,  uTexelSize.y)).rgb;
        vec3 e = texture2D(uSceneTex, uv + vec2( uTexelSize.x, 0.0)).rgb;
        vec3 w = texture2D(uSceneTex, uv + vec2(-uTexelSize.x, 0.0)).rgb;
        vec3 mn = min(center, min(min(n, s), min(e, w)));
        vec3 mx = max(center, max(max(n, s), max(e, w)));
        vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(0.001)), 0.0, 1.0);
        vec3 wt = sqrt(amp) * (-0.11);
        vec3 sharpEnc = clamp((center + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 0.985);
        vec3 hdr = decodeHDR(sharpEnc);

        vec3 bloom = sampleLegacyBright(uv) * 0.34;
        float totalW = 0.34;
        for (int r = 1; r <= 2; r++) {
          float rad = (r == 1) ? 1.6 : 4.0;
          float rw = (r == 1) ? 0.44 : 0.22;
          for (int k = 0; k < 6; k++) {
            float ang = float(k) * 1.0471975 + float(r) * 0.5235988;
            vec2 off = vec2(cos(ang), sin(ang)) * (uTexelSize * rad);
            bloom += sampleLegacyBright(uv + off) * (rw / 6.0);
            totalW += rw / 6.0;
          }
        }
        hdr += (bloom / max(totalW, 0.001)) * uBloomStrength;
        vec3 mapped = acesFilmic(hdr * 1.08);
        vec2 vig = uv * 2.0 - 1.0;
        mapped *= clamp(1.0 - dot(vig, vig) * 0.065, 0.88, 1.0);
        gl_FragColor = vec4(pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2)), 1.0);
        return;
      }

      // --- CINEMA FULL-FX POST-PROCESS ---
      vec3 hdr;
      if (uTransBlur > 0.005 || uTransMix > 0.005) {
        // 0.55s Seamless Radial Depth-of-Field Zoom-Blur Transition between L2 & L3!
        float zoomA = 1.0 + uTransMix * 0.34;
        vec2 uvA = clamp(uTransFocus + (uv - uTransFocus) / zoomA, vec2(0.002), vec2(0.998));
        float zoomB = 0.84 + uTransMix * 0.16;
        vec2 uvB = clamp(vec2(0.5) + (uv - vec2(0.5)) / zoomB, vec2(0.002), vec2(0.998));
        vec3 colA = sampleRadial(uSceneTex, uvA, uTransFocus, uTransBlur);
        vec3 colB = sampleRadial(uTransTex, uvB, vec2(0.5), uTransBlur * 0.75);
        hdr = mix(colA, colB, smoothstep(0.12, 0.88, uTransMix));
      } else {
        // Zoom-aware CAS sharpening (+ Switch 4 Object-ID-aware bilateral 4-tap diagonal hd2k prefilter!)
        vec3 center = texture2D(uSceneTex, uv).rgb;
        vec3 n = texture2D(uSceneTex, uv + vec2(0.0, -uTexelSize.y)).rgb;
        vec3 s = texture2D(uSceneTex, uv + vec2(0.0,  uTexelSize.y)).rgb;
        vec3 e = texture2D(uSceneTex, uv + vec2( uTexelSize.x, 0.0)).rgb;
        vec3 w = texture2D(uSceneTex, uv + vec2(-uTexelSize.x, 0.0)).rgb;
        vec3 mn = min(center, min(min(n, s), min(e, w)));
        vec3 mx = max(center, max(max(n, s), max(e, w)));
        vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(0.001)), 0.0, 1.0);
        float centerId = (uHasActiveObjId > 0.5)
          ? floor(texture2D(uActiveObjId, clamp(uv + uObjIdUvShift, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5)
          : -1.0;
        bool cSky = (uHasActiveObjId > 0.5) && (centerId < 0.5);
        bool cWat = (uHasActiveObjId > 0.5) && (abs(centerId - 2.0) < 0.5);

        vec3 sharpEnc;
        if (uFixPolish > 0.5) {
          vec3 baseEnc = center;
          if (uIsHd2k > 0.5 && uZoom < 1.25) {
            float pfW = smoothstep(1.25, 1.00, uZoom);
            vec2 pfOff = uTexelSize * (uPrefilterRad * pfW);
            vec2 uv0 = clamp(uv + vec2(-pfOff.x, -pfOff.y), vec2(0.001), vec2(0.999));
            vec2 uv1 = clamp(uv + vec2( pfOff.x, -pfOff.y), vec2(0.001), vec2(0.999));
            vec2 uv2 = clamp(uv + vec2(-pfOff.x,  pfOff.y), vec2(0.001), vec2(0.999));
            vec2 uv3 = clamp(uv + vec2( pfOff.x,  pfOff.y), vec2(0.001), vec2(0.999));
            vec3 t0 = texture2D(uSceneTex, uv0).rgb;
            vec3 t1 = texture2D(uSceneTex, uv1).rgb;
            vec3 t2 = texture2D(uSceneTex, uv2).rgb;
            vec3 t3 = texture2D(uSceneTex, uv3).rgb;
            if (uHasActiveObjId > 0.5) {
              float id0 = floor(texture2D(uActiveObjId, clamp(uv0 + uObjIdUvShift, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5);
              float id1 = floor(texture2D(uActiveObjId, clamp(uv1 + uObjIdUvShift, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5);
              float id2 = floor(texture2D(uActiveObjId, clamp(uv2 + uObjIdUvShift, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5);
              float id3 = floor(texture2D(uActiveObjId, clamp(uv3 + uObjIdUvShift, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5);
              if (((id0 < 0.5) != cSky) || ((abs(id0 - 2.0) < 0.5) != cWat)) t0 = center;
              if (((id1 < 0.5) != cSky) || ((abs(id1 - 2.0) < 0.5) != cWat)) t1 = center;
              if (((id2 < 0.5) != cSky) || ((abs(id2 - 2.0) < 0.5) != cWat)) t2 = center;
              if (((id3 < 0.5) != cSky) || ((abs(id3 - 2.0) < 0.5) != cWat)) t3 = center;
            }
            vec3 pf = (t0 + t1 + t2 + t3) * 0.25;
            baseEnc = mix(center, pf, pfW * 0.72);
          }
          float casScale = mix(1.0, mix(0.0, 1.0, smoothstep(1.18, 1.50, uZoom)), uIsHd2k);
          vec3 wt = sqrt(amp) * (-0.11 * casScale);
          sharpEnc = clamp((baseEnc + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 0.988);
        } else {
          float casScale = mix(1.0, mix(0.015, 1.0, smoothstep(1.12, 1.50, uZoom)), uIsHd2k);
          vec3 wt = sqrt(amp) * (-0.11 * casScale);
          sharpEnc = clamp((center + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 0.988);
        }
        hdr = decodeHDR(sharpEnc);

        if (uDofEnabled > 0.5) {
          float topBlur, botBlur;
          if (uFixPolish > 0.5) {
            float zoomDofGate = smoothstep(1.65, 1.02, uZoom);
            topBlur = smoothstep(0.14, 0.015, uv.y) * 0.52 * zoomDofGate;
            botBlur = smoothstep(0.955, 0.998, uv.y) * 0.18 * zoomDofGate;
          } else {
            topBlur = smoothstep(0.15, 0.015, uv.y) * 0.58;
            botBlur = smoothstep(0.91, 0.995, uv.y) * 0.42;
          }
          float coc = clamp(max(topBlur, botBlur), 0.0, 1.0);
          if (coc > 0.02) {
            float rad = 1.35 * coc;
            vec2 dofStep = vec2(1.0 / 1344.0, 1.0 / 756.0) * rad;
            vec3 bSum = hdr * 0.28;
            for (int k = 0; k < 8; k++) {
              float ang = float(k) * 0.78539816;
              vec2 tapUv = clamp(uv + vec2(cos(ang), sin(ang)) * dofStep, 0.002, 0.998);
              vec3 tapH = decodeHDR(texture2D(uSceneTex, tapUv).rgb);
              if (uHasActiveObjId > 0.5) {
                float tid = floor(texture2D(uActiveObjId, clamp(tapUv + uObjIdUvShift, vec2(0.0), vec2(1.0))).r * 255.0 + 0.5);
                if (((tid < 0.5) != cSky) || ((abs(tid - 2.0) < 0.5) != cWat)) {
                  tapH = hdr;
                }
              }
              bSum += tapH * 0.09;
            }
            hdr = mix(hdr, bSum, coc * 0.75);
          }
        }
      }

      // Silky Multi-Pass Warm-Gold HDR Bloom
      vec3 bloom = decodeHDR(texture2D(uBloomTex, uv).rgb);
      hdr += bloom * uBloomStrength;

      // ACES Filmic Tone Mapping + Restrained Cinema Vignette
      vec3 mapped = acesFilmic(hdr * 1.08);
      vec2 vig = uv * 2.0 - 1.0;
      mapped *= clamp(1.0 - dot(vig, vig) * 0.085, 0.84, 1.0);
      vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));

      // 2.5% Museum Oil-Canvas Linen Weave Grain (attenuated in bright highlights so skies stay clean & silky!)
      if (uGrainEnabled > 0.5) {
        vec2 gUv = fract(uv * (uResolution / 256.0) * 1.15);
        float weave = texture2D(uGrainTex, gUv).r - 0.5;
        float sLum = dot(srgb, vec3(0.299, 0.587, 0.114));
        float hiAtten = 1.0 - smoothstep(0.66, 0.94, sLum) * 0.68;
        srgb = clamp(srgb + vec3(weave * 0.044 * hiAtten) * vec3(1.02, 1.00, 0.96), 0.0, 1.0);
      }

      gl_FragColor = vec4(srgb, 1.0);
    }
  `;

  // =========================================================================
  // 10. TIME-OF-DAY & SKY KEYFRAMES + UTILITY HELPERS
  // =========================================================================
  function lerp(a, b, t) { return a + (b - a) * t; }
  function lerp3(a, b, t) { return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)]; }
  function smoothstepJS(e0, e1, x) {
    const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0)));
    return t * t * (3 - 2 * t);
  }
  function norm3(v) {
    const l = Math.hypot(v[0], v[1], v[2]) || 1;
    return [v[0] / l, v[1] / l, v[2] / l];
  }

  const TOD_KEYS = [
    {
      h: 0.0, sun: [-0.38, -0.45, 0.81], key: [0.08, 0.13, 0.27], shd: [0.032, 0.058, 0.14],
      rim: [0.22, 0.34, 0.68], rimS: 0.22, fog: [0.028, 0.052, 0.13], fogS: 0.38, night: 1.00, cloud: 0.04,
      skyZ: [0.010, 0.020, 0.068], skyH: [0.036, 0.066, 0.165], sunGlow: [0.20, 0.32, 0.65], sunPos: [0.24, 0.07],
      cLit: [0.09, 0.14, 0.29], cShd: [0.022, 0.038, 0.095], mist: [0.048, 0.085, 0.21], ray: [0.24, 0.38, 0.72], rayS: 0.16,
    },
    {
      h: 4.5, sun: [-0.35, -0.45, 0.82], key: [0.08, 0.13, 0.27], shd: [0.032, 0.058, 0.14],
      rim: [0.22, 0.34, 0.68], rimS: 0.22, fog: [0.028, 0.052, 0.13], fogS: 0.38, night: 1.00, cloud: 0.04,
      skyZ: [0.012, 0.022, 0.075], skyH: [0.042, 0.072, 0.175], sunGlow: [0.22, 0.34, 0.68], sunPos: [0.24, 0.07],
      cLit: [0.10, 0.15, 0.30], cShd: [0.026, 0.044, 0.105], mist: [0.055, 0.092, 0.22], ray: [0.26, 0.40, 0.74], rayS: 0.16,
    },
    {
      h: 6.2, sun: [0.72, -0.32, 0.61], key: [0.98, 0.88, 0.84], shd: [0.46, 0.54, 0.78],
      rim: [1.05, 0.62, 0.44], rimS: 0.26, fog: [0.44, 0.38, 0.48], fogS: 0.28, night: 0.34, cloud: 0.45,
      skyZ: [0.10, 0.18, 0.42], skyH: [0.95, 0.50, 0.30], sunGlow: [1.35, 0.62, 0.24], sunPos: [0.74, 0.10],
      cLit: [1.14, 0.68, 0.46], cShd: [0.22, 0.20, 0.34], mist: [0.78, 0.46, 0.34], ray: [1.26, 0.72, 0.38], rayS: 0.85,
    },
    {
      h: 9.6, sun: [0.25, -0.48, 0.84], key: [1.03, 1.03, 1.04], shd: [0.90, 0.94, 1.03],
      rim: [0.65, 0.65, 0.62], rimS: 0.08, fog: [0.50, 0.58, 0.72], fogS: 0.14, night: 0.04, cloud: 0.75,
      skyZ: [0.14, 0.38, 0.76], skyH: [0.64, 0.78, 0.88], sunGlow: [1.04, 0.94, 0.72], sunPos: [0.34, 0.04],
      cLit: [1.02, 0.98, 0.90], cShd: [0.44, 0.52, 0.66], mist: [0.64, 0.76, 0.86], ray: [1.04, 0.94, 0.72], rayS: 0.46,
    },
    {
      h: 13.0, sun: [-0.56, -0.42, 0.71], key: [1.04, 1.04, 1.05], shd: [0.94, 0.96, 1.04],
      rim: [0.72, 0.70, 0.66], rimS: 0.06, fog: [0.52, 0.60, 0.74], fogS: 0.12, night: 0.00, cloud: 0.82,
      skyZ: [0.12, 0.36, 0.74], skyH: [0.66, 0.78, 0.86], sunGlow: [1.05, 0.96, 0.76], sunPos: [0.26, 0.03],
      cLit: [1.04, 0.99, 0.92], cShd: [0.46, 0.54, 0.68], mist: [0.66, 0.78, 0.88], ray: [1.06, 0.96, 0.74], rayS: 0.40,
    },
    {
      h: 16.3, sun: [-0.74, -0.26, 0.62], key: [1.06, 0.95, 0.82], shd: [0.62, 0.68, 0.84],
      rim: [1.02, 0.70, 0.40], rimS: 0.22, fog: [0.46, 0.42, 0.48], fogS: 0.22, night: 0.18, cloud: 0.58,
      skyZ: [0.09, 0.24, 0.56], skyH: [0.92, 0.58, 0.30], sunGlow: [1.32, 0.74, 0.28], sunPos: [0.22, 0.08],
      cLit: [1.14, 0.78, 0.44], cShd: [0.30, 0.30, 0.44], mist: [0.78, 0.54, 0.36], ray: [1.28, 0.82, 0.36], rayS: 0.82,
    },
    {
      h: 17.8, sun: [-0.84, -0.14, 0.52], key: [1.06, 0.82, 0.64], shd: [0.34, 0.38, 0.58],
      rim: [1.22, 0.62, 0.24], rimS: 0.32, fog: [0.38, 0.26, 0.34], fogS: 0.26, night: 0.46, cloud: 0.32,
      skyZ: [0.020, 0.042, 0.165], skyH: [1.04, 0.34, 0.10], sunGlow: [1.52, 0.56, 0.14], sunPos: [0.19, 0.10],
      cLit: [1.38, 0.56, 0.20], cShd: [0.095, 0.078, 0.175], mist: [0.92, 0.46, 0.22], ray: [1.46, 0.78, 0.26], rayS: 1.24,
    },
    {
      h: 19.6, sun: [-0.62, -0.35, 0.70], key: [0.18, 0.25, 0.44], shd: [0.065, 0.10, 0.22],
      rim: [0.30, 0.40, 0.72], rimS: 0.24, fog: [0.048, 0.075, 0.18], fogS: 0.36, night: 0.90, cloud: 0.06,
      skyZ: [0.016, 0.028, 0.095], skyH: [0.10, 0.088, 0.21], sunGlow: [0.38, 0.22, 0.30], sunPos: [0.24, 0.10],
      cLit: [0.18, 0.18, 0.32], cShd: [0.032, 0.046, 0.11], mist: [0.085, 0.115, 0.24], ray: [0.32, 0.42, 0.72], rayS: 0.22,
    },
    {
      h: 22.6, sun: [-0.42, -0.46, 0.78], key: [0.085, 0.14, 0.28], shd: [0.034, 0.060, 0.145],
      rim: [0.23, 0.36, 0.70], rimS: 0.24, fog: [0.028, 0.054, 0.135], fogS: 0.38, night: 1.00, cloud: 0.04,
      skyZ: [0.009, 0.018, 0.064], skyH: [0.034, 0.062, 0.155], sunGlow: [0.20, 0.32, 0.66], sunPos: [0.26, 0.07],
      cLit: [0.09, 0.14, 0.29], cShd: [0.022, 0.038, 0.095], mist: [0.048, 0.084, 0.21], ray: [0.24, 0.38, 0.74], rayS: 0.16,
    },
    {
      h: 24.0, sun: [-0.38, -0.45, 0.81], key: [0.08, 0.13, 0.27], shd: [0.032, 0.058, 0.14],
      rim: [0.22, 0.34, 0.68], rimS: 0.22, fog: [0.028, 0.052, 0.13], fogS: 0.38, night: 1.00, cloud: 0.04,
      skyZ: [0.010, 0.020, 0.068], skyH: [0.036, 0.066, 0.165], sunGlow: [0.20, 0.32, 0.65], sunPos: [0.24, 0.07],
      cLit: [0.09, 0.14, 0.29], cShd: [0.022, 0.038, 0.095], mist: [0.048, 0.085, 0.21], ray: [0.24, 0.38, 0.72], rayS: 0.16,
    },
  ];

  function evalTimeOfDay(hour) {
    const wrapped = (((Number(hour) || 0) % 24) + 24) % 24;
    let k0 = TOD_KEYS[0], k1 = TOD_KEYS[TOD_KEYS.length - 1];
    for (let i = 0; i < TOD_KEYS.length - 1; i++) {
      if (wrapped >= TOD_KEYS[i].h && wrapped <= TOD_KEYS[i + 1].h) {
        k0 = TOD_KEYS[i]; k1 = TOD_KEYS[i + 1]; break;
      }
    }
    const u = Math.max(0, Math.min(1, (wrapped - k0.h) / Math.max(0.001, k1.h - k0.h)));
    const s = u * u * (3 - 2 * u);
    return {
      sunDir: norm3(lerp3(k0.sun, k1.sun, s)),
      keyTint: lerp3(k0.key, k1.key, s),
      shadowTint: lerp3(k0.shd, k1.shd, s),
      rimColor: lerp3(k0.rim, k1.rim, s),
      rimStrength: lerp(k0.rimS, k1.rimS, s),
      fogColor: lerp3(k0.fog, k1.fog, s),
      fogStrength: lerp(k0.fogS, k1.fogS, s),
      nightFactor: lerp(k0.night, k1.night, s),
      cloudStrength: lerp(k0.cloud, k1.cloud, s),
      skyZenith: lerp3(k0.skyZ, k1.skyZ, s),
      skyHorizon: lerp3(k0.skyH, k1.skyH, s),
      sunGlow: lerp3(k0.sunGlow, k1.sunGlow, s),
      sunPos: [lerp(k0.sunPos[0], k1.sunPos[0], s), lerp(k0.sunPos[1], k1.sunPos[1], s)],
      cloudLit: lerp3(k0.cLit, k1.cLit, s),
      cloudShd: lerp3(k0.cShd, k1.cShd, s),
      mistCol: lerp3(k0.mist, k1.mist, s),
      rayCol: lerp3(k0.ray, k1.ray, s),
      rayStr: lerp(k0.rayS, k1.rayS, s),
    };
  }

  // =========================================================================
  // 11. PROCEDURAL PAINTERLY PARTICLE TEXTURES (SMOKE, RAIN, SNOW, LEAVES, LANTERNS)
  // =========================================================================
  function createSmokeVariants() {
    const layouts = [
      [[46, 50, 34, 0.42], [30, 42, 25, 0.34], [64, 46, 26, 0.32], [50, 30, 24, 0.28], [40, 64, 22, 0.24]],
      [[50, 46, 33, 0.40], [34, 54, 27, 0.32], [65, 38, 24, 0.30], [42, 32, 25, 0.26], [58, 62, 23, 0.24]],
      [[48, 48, 32, 0.38], [28, 48, 24, 0.32], [65, 52, 26, 0.30], [52, 28, 26, 0.28], [38, 36, 20, 0.24]],
    ];
    return layouts.map((blobs) => {
      const c = document.createElement('canvas');
      c.width = 96; c.height = 96;
      const ctx = c.getContext('2d');
      for (const [bx, by, br, ba] of blobs) {
        const g = ctx.createRadialGradient(bx, by, 1.5, bx, by, br);
        g.addColorStop(0.0, `rgba(255,255,255,${ba})`);
        g.addColorStop(0.45, `rgba(255,255,255,${ba * 0.56})`);
        g.addColorStop(0.78, `rgba(255,255,255,${ba * 0.16})`);
        g.addColorStop(1.0, 'rgba(255,255,255,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 96, 96);
      }
      return PIXI.Texture.from(c);
    });
  }

  function createRainStreakTex() {
    const c = document.createElement('canvas');
    c.width = 6; c.height = 72;
    const ctx = c.getContext('2d');
    const g = ctx.createLinearGradient(3, 0, 3, 72);
    g.addColorStop(0.0, 'rgba(215,232,250,0.0)');
    g.addColorStop(0.24, 'rgba(220,236,252,0.42)');
    g.addColorStop(0.80, 'rgba(242,250,255,0.92)');
    g.addColorStop(0.95, 'rgba(255,255,255,0.98)');
    g.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.ellipse(3, 38, 0.95, 34, 0, 0, Math.PI * 2);
    ctx.fill();
    return PIXI.Texture.from(c);
  }

  function createSnowflakeTex(softBokeh) {
    // Organic painterly snow cluster dab (NOT giant uniform Photoshop circle!)
    const c = document.createElement('canvas');
    c.width = 24; c.height = 24;
    const ctx = c.getContext('2d');
    const dabs = softBokeh
      ? [[12, 12, 8.5, 0.52], [9.5, 11, 5.5, 0.34], [14.5, 13.5, 5.5, 0.30]]
      : [[12, 12, 5.5, 0.94], [10.5, 11, 3.8, 0.65], [13.5, 13, 3.4, 0.58]];
    for (const [x, y, r, a] of dabs) {
      const g = ctx.createRadialGradient(x, y, 0.4, x, y, r);
      g.addColorStop(0.0, `rgba(255,255,255,${a})`);
      g.addColorStop(0.50, `rgba(235,245,255,${a * 0.55})`);
      g.addColorStop(1.0, 'rgba(215,234,255,0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 24, 24);
    }
    return PIXI.Texture.from(c);
  }

  function createAutumnLeafVariants() {
    // 3 authentic oil-brushstroke autumn leaves (ZERO cartoon stars, ZERO ink outlines!)
    const drawLeaf = (kind) => {
      const c = document.createElement('canvas');
      c.width = 36; c.height = 36;
      const ctx = c.getContext('2d');
      ctx.save();
      ctx.translate(18, 18);
      ctx.shadowColor = 'rgba(42, 16, 8, 0.35)';
      ctx.shadowBlur = 2.0;
      const g = ctx.createLinearGradient(-12, -9, 12, 9);
      g.addColorStop(0.0, 'rgba(255, 244, 218, 0.96)');
      g.addColorStop(0.45, 'rgba(232, 206, 178, 0.95)');
      g.addColorStop(1.0, 'rgba(128, 86, 66, 0.90)');
      ctx.fillStyle = g;
      ctx.beginPath();
      if (kind === 0) {
        // Gracefully curved Mediterranean olive / laurel leaf brushstroke
        ctx.moveTo(-14, 3);
        ctx.bezierCurveTo(-6, -8, 6, -9, 14, -2);
        ctx.bezierCurveTo(6, 6, -5, 8, -14, 3);
        ctx.closePath();
      } else if (kind === 1) {
        // Soft wind-curled broad oak/fig leaf (organic curves, no harsh spikes)
        ctx.moveTo(-13, 2);
        ctx.bezierCurveTo(-10, -8, -1, -11, 5, -7);
        ctx.bezierCurveTo(11, -5, 14, 0, 12, 3);
        ctx.bezierCurveTo(7, 9, -2, 10, -8, 6);
        ctx.bezierCurveTo(-11, 5, -13, 4, -13, 2);
        ctx.closePath();
      } else {
        // Cupped asymmetric falling teardrop poplar leaf
        ctx.moveTo(-12, 4);
        ctx.quadraticCurveTo(-4, -10, 11, -5);
        ctx.quadraticCurveTo(10, 5, -2, 8);
        ctx.quadraticCurveTo(-9, 8, -12, 4);
        ctx.closePath();
      }
      ctx.fill();
      ctx.shadowBlur = 0;
      // Soft painterly warm-umber central rib
      ctx.strokeStyle = 'rgba(84, 38, 22, 0.32)';
      ctx.lineWidth = 0.85;
      ctx.beginPath();
      ctx.moveTo(-10, 2);
      ctx.quadraticCurveTo(0, -1, 10, -2);
      ctx.stroke();
      ctx.restore();
      return PIXI.Texture.from(c);
    };
    return [drawLeaf(0), drawLeaf(1), drawLeaf(2)];
  }

  function createSkyLanternTex() {
    // High-detail unmistakable glowing warm rice-paper Kongming sky lantern (rich golden-amber paper crown!)
    const c = document.createElement('canvas');
    c.width = 96; c.height = 112;
    const ctx = c.getContext('2d');

    // Outer soft warm ambient halo
    const halo = ctx.createRadialGradient(48, 56, 6, 48, 56, 44);
    halo.addColorStop(0.0, 'rgba(255, 192, 84, 0.50)');
    halo.addColorStop(0.36, 'rgba(255, 134, 30, 0.24)');
    halo.addColorStop(0.72, 'rgba(214, 78, 16, 0.07)');
    halo.addColorStop(1.0, 'rgba(190, 56, 10, 0.0)');
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, 96, 112);

    // Classic tapered glowing amber-ochre rice-paper Kongming lantern dome
    const body = ctx.createRadialGradient(48, 67, 2, 48, 50, 31);
    body.addColorStop(0.0, 'rgba(255, 246, 206, 1.0)');
    body.addColorStop(0.24, 'rgba(255, 204, 96, 0.99)');
    body.addColorStop(0.58, 'rgba(232, 124, 30, 0.96)');
    body.addColorStop(1.0, 'rgba(154, 48, 14, 0.94)');
    ctx.fillStyle = body;
    ctx.beginPath();
    ctx.moveTo(31, 35);
    ctx.quadraticCurveTo(48, 22, 65, 35);
    ctx.quadraticCurveTo(68, 54, 59, 73);
    ctx.lineTo(37, 73);
    ctx.quadraticCurveTo(28, 54, 31, 35);
    ctx.closePath();
    ctx.fill();

    // Subtle delicate paper rib lines for unmistakable lantern geometry
    ctx.strokeStyle = 'rgba(122, 38, 12, 0.48)';
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(41, 29); ctx.quadraticCurveTo(38, 52, 42, 73);
    ctx.moveTo(55, 29); ctx.quadraticCurveTo(58, 52, 54, 73);
    ctx.stroke();

    // Bottom dark bamboo rim + bright golden flame core inside opening!
    ctx.strokeStyle = 'rgba(64, 24, 10, 0.88)';
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.ellipse(48, 73, 11, 2.8, 0, 0, Math.PI * 2);
    ctx.stroke();

    const flame = ctx.createRadialGradient(48, 71, 1, 48, 70, 8.5);
    flame.addColorStop(0.0, 'rgba(255, 255, 236, 1.0)');
    flame.addColorStop(0.48, 'rgba(255, 206, 94, 0.86)');
    flame.addColorStop(1.0, 'rgba(255, 128, 24, 0.0)');
    ctx.fillStyle = flame;
    ctx.beginPath();
    ctx.arc(48, 70, 8.5, 0, Math.PI * 2);
    ctx.fill();

    return PIXI.Texture.from(c);
  }

  function createFlameTexture() {
    const c = document.createElement('canvas');
    c.width = 32; c.height = 48;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(16, 34);
    ctx.scale(0.65, 1.0);
    const g = ctx.createRadialGradient(0, -4, 1, 0, -8, 20);
    g.addColorStop(0.0, 'rgba(255, 215, 128, 0.78)');
    g.addColorStop(0.38, 'rgba(245, 132, 34, 0.48)');
    g.addColorStop(0.74, 'rgba(195, 58, 12, 0.14)');
    g.addColorStop(1.0, 'rgba(160, 34, 6, 0.0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.moveTo(0, -28);
    ctx.quadraticCurveTo(15, -6, 10, 8);
    ctx.quadraticCurveTo(0, 12, -10, 8);
    ctx.quadraticCurveTo(-15, -6, 0, -28);
    ctx.fill();
    ctx.restore();
    return PIXI.Texture.from(c);
  }

  function createRippleRingTexture() {
    const c = document.createElement('canvas');
    c.width = 96; c.height = 96;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(48, 48);
    const arcs = [[0.15, 1.45, 0.45, 3.0], [1.85, 2.95, 0.35, 2.5], [3.35, 4.75, 0.48, 3.0], [5.10, 6.05, 0.32, 2.2]];
    for (const [a0, a1, alpha, lw] of arcs) {
      ctx.strokeStyle = `rgba(196, 224, 218, ${alpha * 0.42})`;
      ctx.lineWidth = lw + 3.5; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.arc(0, 0, 36, a0, a1); ctx.stroke();
      ctx.strokeStyle = `rgba(214, 236, 232, ${alpha})`;
      ctx.lineWidth = lw;
      ctx.beginPath(); ctx.arc(0, 0, 36, a0, a1); ctx.stroke();
    }
    ctx.restore();
    return PIXI.Texture.from(c);
  }

  function createSparkTexture() {
    const c = document.createElement('canvas');
    c.width = 16; c.height = 32;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(8, 16);
    ctx.scale(0.55, 1.0);
    const g = ctx.createRadialGradient(0, 0, 0.5, 0, 0, 13);
    g.addColorStop(0.0, 'rgba(255, 248, 212, 0.98)');
    g.addColorStop(0.24, 'rgba(255, 204, 102, 0.80)');
    g.addColorStop(0.58, 'rgba(232, 138, 44, 0.24)');
    g.addColorStop(1.0, 'rgba(220, 110, 20, 0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(-14, -16, 28, 32);
    ctx.restore();
    return PIXI.Texture.from(c);
  }

  function createBannerFrames(isCrimson) {
    const frames = [];
    const baseCol = isCrimson ? [146, 52, 40] : [178, 134, 62];
    const hiCol   = isCrimson ? [178, 76, 54] : [208, 168, 86];
    const shdCol  = isCrimson ? [96, 32, 26]  : [122, 86, 38];
    for (let f = 0; f < 4; f++) {
      const ph = (f / 4) * Math.PI * 2;
      const c = document.createElement('canvas');
      c.width = 28; c.height = 24;
      const ctx = c.getContext('2d');
      ctx.strokeStyle = 'rgba(110, 88, 66, 0.85)';
      ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.moveTo(4, 22); ctx.lineTo(4, 4); ctx.stroke();
      const y1 = 7.5 + Math.sin(ph) * 1.4;
      const y2 = 8.4 + Math.sin(ph - 1.3) * 2.2;
      const y3 = 9.0 + Math.sin(ph - 2.5) * 2.6;
      const grad = ctx.createLinearGradient(5, 5, 22, 12);
      grad.addColorStop(0.0, `rgba(${hiCol[0]},${hiCol[1]},${hiCol[2]},0.90)`);
      grad.addColorStop(0.45, `rgba(${baseCol[0]},${baseCol[1]},${baseCol[2]},0.86)`);
      grad.addColorStop(0.85, `rgba(${shdCol[0]},${shdCol[1]},${shdCol[2]},0.72)`);
      grad.addColorStop(1.0, `rgba(${shdCol[0]},${shdCol[1]},${shdCol[2]},0.0)`);
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(4.5, 4.8);
      ctx.quadraticCurveTo(11, y1 - 2.2, 16, y2 - 1.5);
      ctx.quadraticCurveTo(20, y3 - 0.6, 23.5, y3);
      ctx.quadraticCurveTo(19, y2 + 1.4, 15, y2 + 1.8);
      ctx.quadraticCurveTo(10, y1 + 2.4, 4.5, 10.2);
      ctx.closePath();
      ctx.fill();
      frames.push(PIXI.Texture.from(c));
    }
    return frames;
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

  function makePixiTex(img, nearest, repeat, useMipmap) {
    const bt = PIXI.BaseTexture.from(img, {
      scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
      mipmap: (!nearest && useMipmap) ? PIXI.MIPMAP_MODES.ON : PIXI.MIPMAP_MODES.OFF,
      wrapMode: repeat ? PIXI.WRAP_MODES.REPEAT : PIXI.WRAP_MODES.CLAMP,
      alphaMode: PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA,
    });
    return new PIXI.Texture(bt);
  }

  function makeQuadGeo(x0, y0, w, h) {
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', [x0, y0, x0 + w, y0, x0 + w, y0 + h, x0, y0 + h], 2)
      .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
  }

  function sampleRoute(pts, u) {
    const n = pts.length - 1;
    const f = Math.max(0, Math.min(1, u)) * n;
    const i = Math.min(n - 1, Math.floor(f));
    const t = f - i;
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[Math.min(n, i + 1)];
    const p3 = pts[Math.min(n, i + 2)];
    const t2 = t * t, t3 = t2 * t;
    const cr = (a, b, c, d) => 0.5 * (
      (2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3
    );
    const out = {
      u: cr(p0.u, p1.u, p2.u, p3.u),
      v: cr(p0.v, p1.v, p2.v, p3.v),
      depth: lerp(p1.depth ?? 0.5, p2.depth ?? 0.5, t),
      scale: lerp(p1.scale || 1, p2.scale || 1, t),
    };
    if (p1.heightPx !== undefined || p2.heightPx !== undefined) {
      out.heightPx = lerp(p1.heightPx ?? p2.heightPx, p2.heightPx ?? p1.heightPx, t);
    }
    if (p1.physHeightM !== undefined || p2.physHeightM !== undefined) {
      out.physHeightM = lerp(p1.physHeightM ?? p2.physHeightM, p2.physHeightM ?? p1.physHeightM, t);
    }
    if (p1.camDistM !== undefined || p2.camDistM !== undefined) {
      out.camDistM = lerp(p1.camDistM ?? p2.camDistM, p2.camDistM ?? p1.camDistM, t);
    }
    if (p1.parapetVisibleFrac !== undefined || p2.parapetVisibleFrac !== undefined) {
      out.parapetVisibleFrac = lerp(p1.parapetVisibleFrac ?? p2.parapetVisibleFrac, p2.parapetVisibleFrac ?? p1.parapetVisibleFrac, t);
    }
    if (Array.isArray(p1.worldPos) && Array.isArray(p2.worldPos)) {
      out.worldPos = lerp3(p1.worldPos, p2.worldPos, t);
    }
    return out;
  }

  // =========================================================================
  // 11B. 3D CONCEPT PROXY HELPERS (6-FRAME SHADOW BRACKETING & OBJECT-ID MAPS)
  // =========================================================================
  const SHADOW_HOURS = [6.25, 8.5, 11.0, 13.5, 16.0, 18.25];

  function evalShadowWeights(hour) {
    const h = Number(hour);
    const w = [0, 0, 0, 0, 0, 0];
    if (!isFinite(h) || h <= SHADOW_HOURS[0]) {
      w[0] = 1.0;
    } else if (h >= SHADOW_HOURS[5]) {
      w[5] = 1.0;
    } else {
      for (let i = 0; i < 5; i++) {
        const h0 = SHADOW_HOURS[i];
        const h1 = SHADOW_HOURS[i + 1];
        if (h >= h0 && h <= h1) {
          const t = (h - h0) / (h1 - h0);
          w[i] = 1.0 - t;
          w[i + 1] = t;
          break;
        }
      }
    }
    const activeChannels = w.filter((x) => x > 1e-6).length;
    return {
      weightsAM: [w[0], w[1], w[2]],
      weightsPM: [w[3], w[4], w[5]],
      activeChannels,
    };
  }

  const L2_OBJECT_ID_INFO = {
    0: { zoneId: null, label: '天空背景' },
    1: { zoneId: null, label: '山谷地形' },
    2: { zoneId: null, label: '青铜运河水域' },
    3: { zoneId: 'quarry', label: '铜锡矿堡' },
    4: { zoneId: 'farm', label: '灌溉良田' },
    5: { zoneId: 'center', label: '城邦王庭' },
    6: { zoneId: 'industry', label: '青铜铸造坊' },
    7: { zoneId: 'river', label: '河港商栈' },
    8: { zoneId: 'wonder_bronze', label: '太阳神殿奇观' },
    9: { zoneId: 'river', label: '三拱石桥与火盆' },
  };

  const L3_OBJECT_ID_INFO = {
    0: { zoneId: null, label: '峡谷天空' },
    1: { zoneId: null, label: '远景崖壁' },
    2: { zoneId: null, label: '河港水域' },
    3: { zoneId: 'river', label: '三拱石桥桥体' },
    4: { zoneId: 'river', label: '石桥胸墙与火盆' },
    5: { zoneId: 'river', label: '近景木栈道与系船柱' },
    6: { zoneId: 'river', label: '左侧货摊与木桶' },
    7: { zoneId: 'river', label: '对岸商栈与货桶' },
    8: { zoneId: 'river', label: '对岸小木栈' },
    9: { zoneId: 'river', label: '码头吊灯杆' },
  };

  // =========================================================================
  // 12. ROAD SPLINES (MODULE 3: REAL PAINTED ROADS, ZERO-SPOILER GATED!)
  // =========================================================================
  const ROAD_ROUTES = {
    // ① Quarry cliff -> Bronze Smelter switchback dirt track (ends cleanly at smelter yard, ZERO chimney/furnace crossing!)
    quarryToSmelter: {
      requires: ['quarry', 'industry'],
      kind: 0,
      pts: [
        { u: 0.180, v: 0.270, depth: 0.695, scale: 0.72 },
        { u: 0.212, v: 0.292, depth: 0.668, scale: 0.76 },
        { u: 0.165, v: 0.324, depth: 0.635, scale: 0.80 },
        { u: 0.112, v: 0.356, depth: 0.600, scale: 0.84 },
        { u: 0.082, v: 0.398, depth: 0.556, scale: 0.88 },
        { u: 0.114, v: 0.436, depth: 0.520, scale: 0.90 },
        { u: 0.138, v: 0.466, depth: 0.492, scale: 0.92 },
        { u: 0.152, v: 0.492, depth: 0.470, scale: 0.94 },
      ],
    },
    // ② West Bridge Approach -> Winding Hillside Road -> Citadel Main Gate (bridge is handled by native 6f walkers!)
    bridgeToCitadel: {
      requires: ['river', 'center'],
      kind: 1,
      pts: [
        { u: 0.258, v: 0.606, depth: 0.362, scale: 0.88 },
        { u: 0.335, v: 0.592, depth: 0.380, scale: 0.85 },
        { u: 0.408, v: 0.548, depth: 0.422, scale: 0.82 },
        { u: 0.380, v: 0.490, depth: 0.470, scale: 0.80 },
        { u: 0.368, v: 0.450, depth: 0.506, scale: 0.78 },
        { u: 0.414, v: 0.410, depth: 0.545, scale: 0.74 },
        { u: 0.465, v: 0.390, depth: 0.564, scale: 0.70 },
        { u: 0.444, v: 0.366, depth: 0.588, scale: 0.68 },
        { u: 0.471, v: 0.324, depth: 0.628, scale: 0.64 },
      ],
    },
    // ③A Citadel Left Curtain Wall Battlement Sentry Patrol (strictly west of Main Gate gap!)
    citadelWallLeft: {
      requires: ['center'],
      kind: 2,
      pts: [
        { u: 0.312, v: 0.239, depth: 0.715, scale: 0.70 },
        { u: 0.358, v: 0.256, depth: 0.700, scale: 0.72 },
        { u: 0.404, v: 0.289, depth: 0.672, scale: 0.74 },
      ],
    },
    // ③B Citadel Right Curtain Wall Battlement Sentry Patrol (strictly east of Main Gate gap, behind flanking towers!)
    citadelWallRight: {
      requires: ['center'],
      kind: 2,
      pts: [
        { u: 0.484, v: 0.292, depth: 0.668, scale: 0.74 },
        { u: 0.540, v: 0.295, depth: 0.664, scale: 0.74 },
        { u: 0.600, v: 0.292, depth: 0.668, scale: 0.72 },
        { u: 0.660, v: 0.273, depth: 0.686, scale: 0.70 },
        { u: 0.722, v: 0.258, depth: 0.698, scale: 0.68 },
      ],
    },
  };

  // Phase 2 & 3: Native 6/8-Frame Zero-Optical-Flow Actor Paths (Pixel-Exact Mask Occluded!)
  const L3_WALKER_ROUTES = {
    bridge: {
      clipMode: 1,
      // Calibrated strictly below measured l3_occluder_masks.R parapet coping (right slope u>=0.76 raised -0.008 so 4th walker exposes natural head+shoulders!)
      pts: [
        { u: 0.110, v: 0.292, depth: 0.54, scale: 0.94 },
        { u: 0.200, v: 0.287, depth: 0.54, scale: 0.98 },
        { u: 0.300, v: 0.273, depth: 0.54, scale: 1.02 },
        { u: 0.448, v: 0.254, depth: 0.54, scale: 1.05 },
        { u: 0.543, v: 0.242, depth: 0.54, scale: 1.07 },
        { u: 0.648, v: 0.268, depth: 0.54, scale: 1.03 },
        { u: 0.750, v: 0.298, depth: 0.54, scale: 0.98 },
        { u: 0.800, v: 0.305, depth: 0.54, scale: 0.96 },
        { u: 0.850, v: 0.320, depth: 0.54, scale: 0.94 },
        { u: 0.945, v: 0.325, depth: 0.54, scale: 0.91 },
      ],
    },
    farQuay: {
      clipMode: 2,
      // Sandstone quay walkway strictly left of awning wooden support post (u<=0.905 < 0.910) & clear of barrels!
      pts: [
        { u: 0.860, v: 0.514, depth: 0.48, scale: 0.95 },
        { u: 0.883, v: 0.510, depth: 0.48, scale: 0.98 },
        { u: 0.905, v: 0.506, depth: 0.48, scale: 1.00 },
      ],
    },
    farQuayJetty: {
      clipMode: 2,
      // Phase 3: Full-body sailor moving cleanly along the small wooden jetty behind mooring posts!
      pts: [
        { u: 0.822, v: 0.528, depth: 0.46, scale: 0.98 },
        { u: 0.845, v: 0.525, depth: 0.46, scale: 1.00 },
        { u: 0.868, v: 0.522, depth: 0.47, scale: 1.02 },
      ],
    },
    // Phase 3: Foreground wooden dock porters on horizontally non-overlapping segmented lanes (ZERO head-on body overlap!)
    // dockMain (left stone steps/amphora landing <-> mid-dock transfer, u in [0.270..0.425], >=76px horizontal buffer from dockUpper!)
    dockMain: {
      clipMode: 4,
      pts: [
        { u: 0.270, v: 0.822, depth: 0.14, scale: 1.02 },
        { u: 0.348, v: 0.815, depth: 0.15, scale: 1.00 },
        { u: 0.425, v: 0.808, depth: 0.15, scale: 0.98 },
      ],
    },
    // dockUpper (mid-right dock transfer <-> moored ship gunwale, u in [0.482..0.598], strictly behind dockMain via sortableChildren!)
    dockUpper: {
      clipMode: 4,
      pts: [
        { u: 0.482, v: 0.774, depth: 0.17, scale: 0.91 },
        { u: 0.540, v: 0.767, depth: 0.17, scale: 0.89 },
        { u: 0.598, v: 0.760, depth: 0.18, scale: 0.87 },
      ],
    },
  };

  const L2_WALKER_ROUTES = {
    bridge: {
      requires: ['river'],
      requiresStage: 2,
      clipMode: 3, // Pixel-exact L2 near stone parapet + 2 front braziers mask!
      pts: [
        { u: 0.275, v: 0.635, depth: 0.228, scale: 0.80 },
        { u: 0.365, v: 0.641, depth: 0.210, scale: 0.86 },
        { u: 0.460, v: 0.664, depth: 0.178, scale: 0.94 },
        { u: 0.555, v: 0.719, depth: 0.160, scale: 1.02 },
        { u: 0.645, v: 0.770, depth: 0.148, scale: 1.08 },
        { u: 0.712, v: 0.806, depth: 0.142, scale: 1.12 },
      ],
    },
    fgDock: {
      requires: ['river'],
      requiresStage: 2,
      clipMode: 0, // Depth + G-channel stall/crate safety mask; stays strictly on sunlit flagstones!
      pts: [
        { u: 0.456, v: 0.938, depth: 0.170, scale: 1.10 },
        { u: 0.488, v: 0.916, depth: 0.160, scale: 1.06 },
        { u: 0.520, v: 0.896, depth: 0.190, scale: 1.02 },
      ],
    },
    innerQuay: {
      requires: ['river'],
      requiresStage: 2,
      clipMode: 0, // Trimmed clear of left warehouse porch awning post!
      pts: [
        { u: 0.585, v: 0.649, depth: 0.326, scale: 0.80 },
        { u: 0.624, v: 0.640, depth: 0.332, scale: 0.78 },
        { u: 0.660, v: 0.628, depth: 0.358, scale: 0.76 },
      ],
    },
    rightPlaza: {
      requires: ['river'],
      requiresStage: 2,
      clipMode: 0, // Trimmed strictly west of house porch awning post & terracotta amphorae!
      pts: [
        { u: 0.732, v: 0.808, depth: 0.155, scale: 1.04 },
        { u: 0.755, v: 0.802, depth: 0.218, scale: 1.00 },
        { u: 0.776, v: 0.797, depth: 0.238, scale: 0.96 },
      ],
    },
    // Phase 3: L2 Bronze Smelter Live Native Blacksmith & Ore Haulers (strictly gated on industry Stage 2!)
    smelterAnvil: {
      requires: ['industry'],
      requiresStage: 2,
      clipMode: 5,
      pts: [
        { u: 0.206, v: 0.572, depth: 0.460, scale: 1.00 },
        { u: 0.206, v: 0.572, depth: 0.460, scale: 1.00 },
      ],
    },
    smelterMid: {
      requires: ['industry'],
      requiresStage: 2,
      clipMode: 5,
      // Open flat sunlit dirt courtyard directly in front of Furnace 2 (clear of ore pile, stone step pedestal block & middle shed!)
      pts: [
        { u: 0.226, v: 0.560, depth: 0.445, scale: 0.96 },
        { u: 0.248, v: 0.556, depth: 0.455, scale: 0.94 },
        { u: 0.268, v: 0.552, depth: 0.470, scale: 0.92 },
      ],
    },
    smelterRight: {
      requires: ['industry'],
      requiresStage: 2,
      clipMode: 5,
      pts: [
        { u: 0.350, v: 0.582, depth: 0.424, scale: 0.98 },
        { u: 0.372, v: 0.588, depth: 0.420, scale: 1.00 },
        { u: 0.392, v: 0.594, depth: 0.415, scale: 1.02 },
      ],
    },
  };

  // =========================================================================
  // 13. MAIN STANDALONE CINEMA EXPERIMENT ENGINE (SINGLE WEBGL2 CONTEXT & TICKER)
  // =========================================================================
  const WEATHERS = ['clear', 'rain', 'storm', 'snow', 'autumn'];

  class StarfireCinemaExpEngine {
    constructor(opts) {
      this.container = opts.container;
      this.proxyDir = (opts.proxyDir || './assets').replace(/\/$/, '');
      this.expDir = (opts.expDir || './assets/scenes_e/bronze_land_cinema_exp').replace(/\/$/, '');
      this.l2Dir = (opts.l2Dir || './assets/scenes_e/bronze_land').replace(/\/$/, '');
      this.l3Dir = (opts.l3Dir || './assets/scenes_e/bronze_land_l3_river').replace(/\/$/, '');

      this.onStateChange = opts.onStateChange || null;
      this.onPickChange = opts.onPickChange || null;
      this.onFps = opts.onFps || null;
      this.onProgress = opts.onProgress || null;

      // Hard rule: NEVER enable legacy optical-flow L3 ghosting standing actors!
      this.enableL3Actors = false;

      this.W = 1344;
      this.H = 756;
      this.safePadX = 46; // Strictly > max |baseDx| (39.6px) so Plane 2/3 edges NEVER enter viewport!
      this.safePadY = 20; // Strictly > max |baseDy| (15.4px)
      this.app = null;
      this._destroyed = false;

      this.state = {
        mode: 'cinema',            // 'cinema' | 'baseline'
        proxyMode: 'enhanced',     // 'enhanced' | 'original' | 'custom'
        proxyFlags: {
          shadows3d: true,         // Switch 1: L2 6-Frame Soft Penumbra Dynamic Sun Shadows
          proxyIdAndPaths: true,   // Switch 2: 0-AA Object-ID Hotspots + L3 3D Raycast Walk Paths
          m3WaterRefl: true,       // Switch 3: M3 Full-Scene GPU 2-Pass Water Reflection + 0-Hole Mask + L3 Sky Z-Order
          polishFixes: true,       // Switch 4: 2.7K 4-tap Prefilter + Bottom DOF Fix + L3 Night-Rain dockUpper Fill
        },
        hoverObjId: 0,
        selectedObjId: 0,
        lastPick: null,
        resMode: 'hd2k',           // 'hd2k' (true 2688x1512 neural SR FBO!) | 'sd756' (original 1344x756)
        propAnimMode: 'cutout',    // 'cutout' (Phase 2/3 rigid props + live native walkers) | 'legacy_uv' (old single-plate UV warp)
        layer: 'L2',               // 'L2' | 'L3'
        weather: 'clear',          // 'clear' | 'rain' | 'storm' | 'snow' | 'autumn'
        hour: 17.8,                // Default golden dusk for immediate cinema drama
        event: 'none',             // 'none' | 'raid' | 'festival'
        flags: {
          multiPlane: true,
          volumetricAtmo: true,
          tiltShiftDof: true,
          canvasGrain: true,
          roadCaravans: true,
        },
        zoom: 1.0,
        panX: 0,
        panY: 0,
        baseScale: 1.0,
        parallaxTarget: [0, 0],
        parallaxCur: [0, 0],
        parallaxLocked: null,      // [nx, ny] when forced by deterministic test API
        idleTime: 0,
        interacting: false,
      };

      // Smoothly interpolated weather weights (0..1)
      this.wWeights = { clear: 1, rain: 0, storm: 0, snow: 0, autumn: 0 };
      this.raidWeight = 0;
      this.festivalWeight = 0;

      // Deterministic Phase 2/3 & Proxy QA verification controls
      this._lockedAnimPhase = null;
      this._diffFreeze = false;
      this._frozenBgTime = 1.25;
      this._activeCleanPlate = null;
      this._activeResMode = null;
      this._activeM3Water = null;
      this._active3dOcc = null;
      this._prefilterRad = 0.62;
      this._idBuffers = { l2: null, l3: null };
      this.texProxy = {};
      this.l2ProxyMeta = null;
      this.l3ProxyMeta = null;
      this.l3WalkPaths3d = null;
      this._liveLanternPos = [0.278, 0.520];
      this._liveLanternInt = 0.0;

      // Storm lightning runtime
      this._lightningTimer = 3.2;
      this._lightningFlash = 0;
      this._lightningAge = 99;
      this._boltX = 0.56;
      this._boltSeed = 1.7;

      // L2 <-> L3 0.55s radial-blur dive transition state
      this._trans = { active: false, from: 'L2', to: 'L3', elapsed: 0, duration: 0.55, focusUV: [0.56, 0.735] };

      // Wonder Reveal Ceremony (1.8s push-in + golden Starfire pillar + smooth pullback)
      this._ceremony = { active: false, elapsed: 0, glow: 0 };

      // Phase 3: Full 3-Stage Evolution Demo Choreography (Wilderness -> Stage 1 -> Stage 2 -> Wonder S1 -> Wonder S2 Ceremony!)
      this._evoDemo = { active: false, elapsed: 0, stepIdx: 0 };

      // Runtime entities
      this.zones = new Map();
      this.zoneOrder = [];
      this.dirtyComposite = true;
      this.elapsed = 0;
      this._ships = [];
      this._caravans = [];
      this._l2Walkers = [];
      this._l2Smiths = [];
      this._l3Walkers = [];
      this._l3DockPorters = [];
      this._smokePuffs = [];
      this._sparks = [];
      this._flames = [];
      this._stage1Flames = [];
      this._banners = [];
      this._birds = [];
      this._ripples = [];
      this._lanterns = [];
      this._l3SkyLanterns = [];
      this._weatherParts = [];
      this._l3Ripples = [];
      this._l3Flames = [];
      this._l3Smoke = [];
      this._l3Sparks = [];

      // Timers
      this._smokeTimer = 0;
      this._s1SmokeTimer = 0;
      this._beaconSmokeTimer = 0;
      this._brazierSmokeTimer = 0;
      this._raidSmokeTimer = 0;
      this._hearthSmokeTimer = 0;
      this._emberTimer = 0;
      this._anvilTimer = 0;
      this._rippleTimer = 0;
      this._lanternTimer = 0;
      this._l3LanternTimer = 0;
      this._l3SmokeTimer = 0;
      this._l3RippleTimer = 0;
      this._l3EmberTimer = 0;
      this._fpsFrames = 0;
      this._fpsLast = performance.now();
    }

    async init() {
      // Static version tag preserves CDN/browser cache while ensuring clean Phase 3 + Proxy asset freshness
      const bust = '?v=p3';
      const proxyBust = '?v=proxy1';
      let loadDone = 0;
      let loadTotal = 1;
      const emitProg = (label) => {
        if (this.onProgress) this.onProgress(loadDone, loadTotal, label || '');
      };
      const trackImg = (url) => {
        loadTotal++;
        return loadImage(url).then((img) => {
          loadDone++;
          emitProg();
          return img;
        });
      };
      const trackOptionalImg = (url) => {
        loadTotal++;
        return loadImage(url).then((img) => {
          loadDone++;
          emitProg();
          return img;
        }).catch(() => {
          loadDone++;
          emitProg();
          return null;
        });
      };
      const fetchOptJson = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
      const resolveActorAssetUrl = (relPath) => {
        if (!relPath) return null;
        const clean = String(relPath).replace(/^\.\//, '');
        if (clean.startsWith('../')) return `${this.expDir}/${clean.slice(3)}`;
        if (clean.startsWith('hd2k/') || clean.startsWith('actors/')) return `${this.expDir}/${clean}`;
        return `${this.expDir}/actors/${clean}`;
      };

      emitProg('正在读取场景清单...');
      const [expMan, l2Man, l3Man] = await Promise.all([
        fetch(`${this.expDir}/cinema_exp_manifest.json${bust}`).then((r) => r.json()),
        fetch(`${this.l2Dir}/scene_manifest.json${bust}`).then((r) => r.json()),
        fetch(`${this.l3Dir}/scene_manifest.json${bust}`).then((r) => r.json()),
      ]);
      if (this._destroyed) return null;
      this.expMan = expMan;
      this.l2Man = l2Man;
      this.l3Man = l3Man;
      this.W = l2Man.resolution[0];
      this.H = l2Man.resolution[1];

      // Fetch Phase 2/3 & 3D Proxy sub-manifests in parallel first so total image count is accurate!
      const [
        propsMeta, walkersMeta, dockPortersMeta, l2SmithsMeta, shipMeta, stagesMan, hd2kMan,
        l2ProxyMeta, l3WalkPaths3d, l3ProxyMeta,
      ] = await Promise.all([
        expMan.propsMeta ? fetch(`${this.expDir}/${expMan.propsMeta}${bust}`).then((r) => r.json()) : Promise.resolve(null),
        expMan.walkersMeta ? fetch(`${this.expDir}/${expMan.walkersMeta}${bust}`).then((r) => r.json()) : Promise.resolve(null),
        expMan.l3DockPortersMeta ? fetch(`${this.expDir}/${expMan.l3DockPortersMeta}${bust}`).then((r) => r.json()) : Promise.resolve(null),
        expMan.l2SmithsMeta ? fetch(`${this.expDir}/${expMan.l2SmithsMeta}${bust}`).then((r) => r.json()) : Promise.resolve(null),
        fetch(`${this.l2Dir}/${l2Man.shipAtlas}${bust}`).then((r) => r.json()),
        expMan.stagesMeta ? fetch(`${this.expDir}/${expMan.stagesMeta}${bust}`).then((r) => r.json()) : Promise.resolve(null),
        expMan.hd2kMeta ? fetch(`${this.expDir}/${expMan.hd2kMeta}${bust}`).then((r) => r.json()) : Promise.resolve(null),
        fetchOptJson(`${this.proxyDir}/l2/l2_proxy_meta.json${proxyBust}`),
        fetchOptJson(`${this.proxyDir}/l3/l3_walk_paths_3d.json${proxyBust}`),
        fetchOptJson(`${this.proxyDir}/l3/l3_proxy_meta.json${proxyBust}`),
      ]);
      if (this._destroyed) return null;

      this.propsMeta = propsMeta;
      this.walkersMeta = walkersMeta;
      this.dockPortersMeta = dockPortersMeta;
      this.l2SmithsMeta = l2SmithsMeta;
      this.shipMeta = shipMeta;
      this.stagesMan = stagesMan;
      this.hd2kMan = hd2kMan;
      this.l2ProxyMeta = l2ProxyMeta;
      this.l3WalkPaths3d = l3WalkPaths3d;
      this.l3ProxyMeta = l3ProxyMeta;
      loadDone = 1;

      const b2 = l2Man.base;
      const b3 = l3Man.base;
      const ea = expMan.assets;
      const c3 = expMan.l3RiverClean;
      const zoneEntries = [...(l2Man.zones || [])].sort((a, b) => a.zOrder - b.zOrder);
      const s1Map = new Map();
      if (stagesMan && stagesMan.zones) {
        for (const sz of stagesMan.zones) s1Map.set(sz.id, sz);
      }
      const hdDir = `${this.expDir}/hd2k`;
      const s1Dir = `${this.expDir}/stages`;
      const dockPorters2kUrl = (dockPortersMeta && dockPortersMeta.image2k)
        ? `${resolveActorAssetUrl(dockPortersMeta.image2k)}${bust}`
        : null;

      // Load ALL image assets (including optional 3D Proxy L2/L3 textures) in parallel with real-time progress reporting
      const [
        expImgs, l2BaseImgs, l3BaseImgs, l3CleanImgs, propsImgs,
        walkersImg, dockPortersImg, dockPorters2kImg, l2SmithsImg, shipImg,
        stage1CutoutImg, loadedZones, hd2kLoaded, proxyImgs,
      ] = await Promise.all([
        Promise.all([
          trackImg(`${this.expDir}/${ea.skyCloudsTile}${bust}`),
          trackImg(`${this.expDir}/${ea.farMountains}${bust}`),
          trackImg(`${this.expDir}/${ea.midCutoutMasks}${bust}`),
          trackImg(`${this.expDir}/${ea.midCutoutWonder}${bust}`),
          trackImg(`${this.expDir}/${ea.fgFramingL2}${bust}`),
          trackImg(`${this.expDir}/${ea.fgFramingL3River}${bust}`),
          trackImg(`${this.expDir}/${ea.canvasGrain}${bust}`),
          ea.l2RiverCleanPeople ? trackImg(`${this.expDir}/${ea.l2RiverCleanPeople}${bust}`) : Promise.resolve(null),
          ea.l2IndustryCleanPeople ? trackImg(`${this.expDir}/${ea.l2IndustryCleanPeople}${bust}`) : Promise.resolve(null),
          ea.l2BridgeOccluderMask ? trackImg(`${this.expDir}/${ea.l2BridgeOccluderMask}${bust}`) : Promise.resolve(null),
        ]),
        Promise.all([
          trackImg(`${this.l2Dir}/${b2.albedo}${bust}`),
          trackImg(`${this.l2Dir}/${b2.depth}${bust}`),
          trackImg(`${this.l2Dir}/${b2.normal}${bust}`),
          trackImg(`${this.l2Dir}/${b2.emissive}${bust}`),
          trackImg(`${this.l2Dir}/${b2.waterMask}${bust}`),
          trackImg(`${this.l2Dir}/${b2.windMask}${bust}`),
        ]),
        Promise.all([
          trackImg(`${this.l3Dir}/${b3.albedo}${bust}`),
          trackImg(`${this.l3Dir}/${b3.depth}${bust}`),
          trackImg(`${this.l3Dir}/${b3.normal}${bust}`),
          trackImg(`${this.l3Dir}/${b3.emissive}${bust}`),
          trackImg(`${this.l3Dir}/${b3.waterMask}${bust}`),
          trackImg(`${this.l3Dir}/${b3.windMask}${bust}`),
        ]),
        c3 ? Promise.all([
          trackImg(`${this.expDir}/${c3.dir}/${c3.albedo}${bust}`),
          trackImg(`${this.expDir}/${c3.dir}/${c3.depth}${bust}`),
          trackImg(`${this.expDir}/${c3.dir}/${c3.normal}${bust}`),
          trackImg(`${this.expDir}/${c3.dir}/${c3.emissive}${bust}`),
          trackImg(`${this.expDir}/${c3.dir}/${c3.waterMask}${bust}`),
          c3.occluderMasks ? trackImg(`${this.expDir}/${c3.dir}/${c3.occluderMasks}${bust}`) : Promise.resolve(null),
        ]) : Promise.resolve(null),
        propsMeta ? Promise.all([
          trackImg(`${this.expDir}/props/${propsMeta.ship.albedo}${bust}`),
          trackImg(`${this.expDir}/props/${propsMeta.ship.normal}${bust}`),
          trackImg(`${this.expDir}/props/${propsMeta.ship.dockOccluder.albedo}${bust}`),
          trackImg(`${this.expDir}/props/${propsMeta.lantern.albedo}${bust}`),
          trackImg(`${this.expDir}/props/${propsMeta.lantern.emissive}${bust}`),
        ]) : Promise.resolve(null),
        walkersMeta ? trackImg(`${this.expDir}/actors/${walkersMeta.image}${bust}`) : Promise.resolve(null),
        dockPortersMeta ? trackImg(`${this.expDir}/actors/${dockPortersMeta.image}${bust}`) : Promise.resolve(null),
        dockPorters2kUrl ? trackOptionalImg(dockPorters2kUrl) : Promise.resolve(null),
        l2SmithsMeta ? trackImg(`${this.expDir}/actors/${l2SmithsMeta.image}${bust}`) : Promise.resolve(null),
        trackImg(`${this.l2Dir}/${shipMeta.image}${bust}`),
        (stagesMan && stagesMan.cutoutMasks && stagesMan.cutoutMasks.file)
          ? trackImg(`${s1Dir}/${stagesMan.cutoutMasks.file}${bust}`)
          : Promise.resolve(null),
        Promise.all(zoneEntries.map(async (z) => {
          const s1 = s1Map.get(z.id) || null;
          const [s2Imgs, s1Imgs] = await Promise.all([
            Promise.all([
              trackImg(`${this.l2Dir}/${z.assets.albedo}${bust}`),
              trackImg(`${this.l2Dir}/${z.assets.depth}${bust}`),
              trackImg(`${this.l2Dir}/${z.assets.normal}${bust}`),
              trackImg(`${this.l2Dir}/${z.assets.emissive}${bust}`),
              z.assets.water ? trackImg(`${this.l2Dir}/${z.assets.water}${bust}`) : Promise.resolve(null),
              z.assets.wind ? trackImg(`${this.l2Dir}/${z.assets.wind}${bust}`) : Promise.resolve(null),
            ]),
            s1 ? Promise.all([
              trackImg(`${s1Dir}/${s1.assets.albedo}${bust}`),
              trackImg(`${s1Dir}/${s1.assets.depth}${bust}`),
              trackImg(`${s1Dir}/${s1.assets.normal}${bust}`),
              trackImg(`${s1Dir}/${s1.assets.emissive}${bust}`),
              s1.assets.water ? trackImg(`${s1Dir}/${s1.assets.water}${bust}`) : Promise.resolve(null),
              s1.assets.wind ? trackImg(`${s1Dir}/${s1.assets.wind}${bust}`) : Promise.resolve(null),
            ]) : Promise.resolve(null),
          ]);
          return { meta: z, imgs: s2Imgs, s1Meta: s1, s1Imgs };
        })),
        hd2kMan ? Promise.all([
          trackImg(`${hdDir}/${hd2kMan.l2Base.file}${bust}`),
          trackImg(`${hdDir}/${hd2kMan.l3RiverCleanBase.file}${bust}`),
          trackImg(`${hdDir}/${hd2kMan.l3Props.ship.file}${bust}`),
          trackImg(`${hdDir}/${hd2kMan.l3Props.dockOccluder.file}${bust}`),
          trackImg(`${hdDir}/${hd2kMan.l3Props.lantern.file}${bust}`),
          Promise.all(zoneEntries.map((z) => {
            const e2 = hd2kMan.zonesStage2 && hd2kMan.zonesStage2[z.id];
            const e1 = hd2kMan.zonesStage1 && hd2kMan.zonesStage1[z.id];
            return Promise.all([
              e2 ? trackImg(`${hdDir}/${e2.file}${bust}`) : Promise.resolve(null),
              e1 ? trackImg(`${hdDir}/${e1.file}${bust}`) : Promise.resolve(null),
            ]);
          })),
        ]) : Promise.resolve(null),
        Promise.all([
          trackOptionalImg(`${this.proxyDir}/l2/l2_object_id.png${proxyBust}`),
          trackOptionalImg(`${this.proxyDir}/l2/l2_shadows_am.webp${proxyBust}`),
          trackOptionalImg(`${this.proxyDir}/l2/l2_shadows_pm.webp${proxyBust}`),
          trackOptionalImg(`${this.proxyDir}/l3/l3_water_mask_3d.webp${proxyBust}`),
          trackOptionalImg(`${this.proxyDir}/l3/l3_object_id.png${proxyBust}`),
          trackOptionalImg(`${this.proxyDir}/l3/l3_occluder_3d.webp${proxyBust}`),
        ]),
      ]);
      if (this._destroyed) return null;
      emitProg('正在初始化 WebGL2 2.7K + 3D 代理渲染管线...');

      // Single WebGL2 Application & Single Ticker (stop PixiJS v7 system/shared tickers so activeRafLoops === 1!)
      const stopAuxiliaryPixiTickers = () => {
        if (window.PIXI && PIXI.Ticker) {
          if (PIXI.Ticker.system) { PIXI.Ticker.system.autoStart = false; PIXI.Ticker.system.stop(); }
          if (PIXI.Ticker.shared) { PIXI.Ticker.shared.autoStart = false; PIXI.Ticker.shared.stop(); }
        }
      };
      this._stopAuxiliaryPixiTickers = stopAuxiliaryPixiTickers;
      stopAuxiliaryPixiTickers();
      this.app = new PIXI.Application({
        resizeTo: this.container,
        resolution: Math.min(window.devicePixelRatio || 1, 2),
        autoDensity: true,
        antialias: true,
        preserveDrawingBuffer: true,
        backgroundColor: 0x090b0f,
        powerPreference: 'high-performance',
      });
      stopAuxiliaryPixiTickers();
      this.container.appendChild(this.app.view);

      // 1x1 solid fallback textures for graceful optional proxy handling
      const makeSolid1x1 = (rgbaCss) => {
        const c = document.createElement('canvas');
        c.width = 1; c.height = 1;
        const ctx = c.getContext('2d');
        ctx.fillStyle = rgbaCss;
        ctx.fillRect(0, 0, 1, 1);
        return makePixiTex(c, true, false, false);
      };
      this._texWhite1x1 = makeSolid1x1('rgba(255,255,255,1)');
      this._texBlack1x1 = makeSolid1x1('rgba(0,0,0,1)');

      // Build 3D Proxy GPU textures (STRICTLY NEAREST for 0-AA Object-ID maps!) + CPU pixel buffers
      const extractIdPixels = (img) => {
        if (!img) return null;
        const w = img.naturalWidth || img.width;
        const h = img.naturalHeight || img.height;
        const c = document.createElement('canvas');
        c.width = w; c.height = h;
        const ctx = c.getContext('2d', { willReadFrequently: true });
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(img, 0, 0, w, h);
        return { data: ctx.getImageData(0, 0, w, h).data, width: w, height: h };
      };
      this.texProxy = {
        l2ObjectId: proxyImgs[0] ? makePixiTex(proxyImgs[0], true, false, false) : null,
        l2ShadowsAM: proxyImgs[1] ? makePixiTex(proxyImgs[1], false, false, false) : null,
        l2ShadowsPM: proxyImgs[2] ? makePixiTex(proxyImgs[2], false, false, false) : null,
        l3WaterMask3d: proxyImgs[3] ? makePixiTex(proxyImgs[3], false, false, false) : null,
        l3ObjectId: proxyImgs[4] ? makePixiTex(proxyImgs[4], true, false, false) : null,
        l3Occluder3d: proxyImgs[5] ? makePixiTex(proxyImgs[5], false, false, false) : null,
      };
      this._idBuffers = {
        l2: extractIdPixels(proxyImgs[0]),
        l3: extractIdPixels(proxyImgs[4]),
      };

      // Build GPU textures
      this.texExp = {
        skyClouds: makePixiTex(expImgs[0], false, true),     // REPEAT horizontally!
        farMountains: makePixiTex(expImgs[1], false, false),
        midCutoutMasks: makePixiTex(expImgs[2], false, false),
        midCutoutWonder: makePixiTex(expImgs[3], false, false),
        midCutoutStage1Masks: stage1CutoutImg ? makePixiTex(stage1CutoutImg, false, false) : PIXI.Texture.EMPTY,
        fgL2: makePixiTex(expImgs[4], false, false),
        fgL3River: makePixiTex(expImgs[5], false, false),
        canvasGrain: makePixiTex(expImgs[6], false, true),   // REPEAT tile!
        l2RiverClean: expImgs[7] ? makePixiTex(expImgs[7], false, false) : null,
        l2IndustryClean: expImgs[8] ? makePixiTex(expImgs[8], false, false) : null,
        l2BridgeOccluderMask: expImgs[9] ? makePixiTex(expImgs[9], false, false) : null,
      };
      this.texL2Base = {
        albedo: makePixiTex(l2BaseImgs[0], false, false),
        albedo2k: hd2kLoaded ? makePixiTex(hd2kLoaded[0], false, false) : null,
        depth: makePixiTex(l2BaseImgs[1], true, false),      // NEAREST RG16!
        normal: makePixiTex(l2BaseImgs[2], false, false),
        emissive: makePixiTex(l2BaseImgs[3], false, false),
        water: makePixiTex(l2BaseImgs[4], false, false),
        wind: makePixiTex(l2BaseImgs[5], false, false),
      };
      this.texL3Base = {
        albedo: makePixiTex(l3BaseImgs[0], false, false),
        depth: makePixiTex(l3BaseImgs[1], true, false),      // NEAREST RG16!
        normal: makePixiTex(l3BaseImgs[2], false, false),
        emissive: makePixiTex(l3BaseImgs[3], false, false),
        water: makePixiTex(l3BaseImgs[4], false, false),
        wind: makePixiTex(l3BaseImgs[5], false, false),
      };
      this.texL3Clean = l3CleanImgs ? {
        albedo: makePixiTex(l3CleanImgs[0], false, false),
        albedo2k: hd2kLoaded ? makePixiTex(hd2kLoaded[1], false, false) : null,
        depth: makePixiTex(l3CleanImgs[1], true, false),     // NEAREST RG16!
        normal: makePixiTex(l3CleanImgs[2], false, false),
        emissive: makePixiTex(l3CleanImgs[3], false, false),
        water: makePixiTex(l3CleanImgs[4], false, false),
        occluderMasks: l3CleanImgs[5] ? makePixiTex(l3CleanImgs[5], false, false) : null,
        wind: this.texL3Base.wind,
      } : this.texL3Base;

      this.texProps = propsImgs ? {
        ship: makePixiTex(propsImgs[0], false, false),
        ship2k: hd2kLoaded ? makePixiTex(hd2kLoaded[2], false, false) : null,
        shipNormal: makePixiTex(propsImgs[1], false, false),
        dockOcc: makePixiTex(propsImgs[2], false, false),
        dockOcc2k: hd2kLoaded ? makePixiTex(hd2kLoaded[3], false, false) : null,
        lantern: makePixiTex(propsImgs[3], false, false),
        lantern2k: hd2kLoaded ? makePixiTex(hd2kLoaded[4], false, false) : null,
        lanternEmi: makePixiTex(propsImgs[4], false, false),
      } : null;

      this.texWalkers = walkersImg ? makePixiTex(walkersImg, false, false) : null;
      this.texDockPorters = dockPortersImg ? makePixiTex(dockPortersImg, false, false, false) : null;
      this.texDockPorters2k = dockPorters2kImg ? makePixiTex(dockPorters2kImg, false, false, false) : null;
      this.texL2Smiths = l2SmithsImg ? makePixiTex(l2SmithsImg, false, false) : null;
      this.texShipAtlas = makePixiTex(shipImg, false, false);

      this.hasHd2k = !!hd2kLoaded;
      if (!this.hasHd2k) this.state.resMode = 'sd756';

      // Procedural painterly sprites
      this.texSmokeList = createSmokeVariants();
      this.texRain = createRainStreakTex();
      this.texSnowSharp = createSnowflakeTex(false);
      this.texSnowBokeh = createSnowflakeTex(true);
      this.texLeafList = createAutumnLeafVariants();
      this.texLantern = createSkyLanternTex();
      this.texFlame = createFlameTexture();
      this.texRipple = createRippleRingTexture();
      this.texSpark = createSparkTexture();
      this.texBannerCrimson = createBannerFrames(true);
      this.texBannerGold = createBannerFrames(false);

      // Register all 6 L2 zones with full 3-stage support (Stage 0 wild -> Stage 1 early -> Stage 2 bronze!)
      // Default boot state: Stage 2 (full prosperous bronze city + completed Sun Ziggurat)
      const hd2kZoneImgs = hd2kLoaded ? hd2kLoaded[5] : [];
      loadedZones.forEach(({ meta, imgs, s1Meta, s1Imgs }, idx) => {
        const extractAlpha = (img, w, h) => {
          const hitCanvas = document.createElement('canvas');
          hitCanvas.width = w; hitCanvas.height = h;
          const hctx = hitCanvas.getContext('2d', { willReadFrequently: true });
          hctx.drawImage(img, 0, 0, w, h);
          return hctx.getImageData(0, 0, w, h).data;
        };
        const alphaData = extractAlpha(imgs[0], meta.rect.w, meta.rect.h);
        const origAlbedoTex = makePixiTex(imgs[0], false, false);
        const cleanAlbedoTex = (meta.id === 'river' && this.texExp.l2RiverClean)
          ? this.texExp.l2RiverClean
          : ((meta.id === 'industry' && this.texExp.l2IndustryClean) ? this.texExp.l2IndustryClean : null);
        const zHd = hd2kZoneImgs[idx] || [null, null];
        const s2Albedo2k = zHd[0] ? makePixiTex(zHd[0], false, false) : null;
        const s1Albedo2k = zHd[1] ? makePixiTex(zHd[1], false, false) : null;

        const stage1 = (s1Meta && s1Imgs) ? {
          meta: s1Meta,
          seed: (idx + 1) * 2.41 + 0.5,
          rectNorm: new Float32Array([
            s1Meta.rect.x / this.W,
            s1Meta.rect.y / this.H,
            s1Meta.rect.w / this.W,
            s1Meta.rect.h / this.H,
          ]),
          textures: {
            albedo: makePixiTex(s1Imgs[0], false, false),
            albedo2k: s1Albedo2k,
            depth: makePixiTex(s1Imgs[1], true, false),
            normal: makePixiTex(s1Imgs[2], false, false),
            emissive: makePixiTex(s1Imgs[3], false, false),
            water: s1Imgs[4] ? makePixiTex(s1Imgs[4], false, false) : null,
            wind: s1Imgs[5] ? makePixiTex(s1Imgs[5], false, false) : null,
          },
          alphaData: extractAlpha(s1Imgs[0], s1Meta.rect.w, s1Meta.rect.h),
        } : null;

        const rec = {
          id: meta.id,
          meta,
          stage1,
          seed: (idx + 1) * 1.73,
          stage: 2,
          unlocked: true,
          progress: 1.0,
          s1Progress: 0.0,
          s2Progress: 1.0,
          anim: null,
          rectNorm: new Float32Array([
            meta.rect.x / this.W,
            meta.rect.y / this.H,
            meta.rect.w / this.W,
            meta.rect.h / this.H,
          ]),
          textures: {
            albedo: cleanAlbedoTex || origAlbedoTex,
            albedoOriginal: origAlbedoTex,
            albedoClean: cleanAlbedoTex,
            albedo2k: s2Albedo2k,
            depth: makePixiTex(imgs[1], true, false),
            normal: makePixiTex(imgs[2], false, false),
            emissive: makePixiTex(imgs[3], false, false),
            water: imgs[4] ? makePixiTex(imgs[4], false, false) : null,
            wind: imgs[5] ? makePixiTex(imgs[5], false, false) : null,
          },
          alphaData,
        };
        this.zones.set(meta.id, rec);
        this.zoneOrder.push(rec);
      });

      this._setupRenderTargetsAndStages();
      this._setupLivingEcosystem();
      this._setupWeatherParticlePool();
      this._setupCameraAndInput();

      // Initial G-buffer composite + warm up living plumes/ripples so frame 1 is rich & alive!
      this._syncCleanPlateMode(true);
      this.rebuildCompositeBuffers();
      this.warmupEffects(48);

      // Single WebGL2 Ticker
      this._tickerFn = () => {
        if (this._destroyed) return;
        if (window.PIXI && PIXI.Ticker) {
          if (PIXI.Ticker.system && PIXI.Ticker.system.started && PIXI.Ticker.system !== this.app.ticker) {
            PIXI.Ticker.system.autoStart = false;
            PIXI.Ticker.system.stop();
          }
          if (PIXI.Ticker.shared && PIXI.Ticker.shared.started && PIXI.Ticker.shared !== this.app.ticker) {
            PIXI.Ticker.shared.autoStart = false;
            PIXI.Ticker.shared.stop();
          }
        }
        const dt = Math.min(0.05, this.app.ticker.deltaMS / 1000);
        this.step(dt, false);
      };
      this.app.ticker.add(this._tickerFn);
      stopAuxiliaryPixiTickers();
      this._emitState();
      return { expMan, l2Man, l3Man, stagesMan, hd2kMan };
    }

    _createRT(w, h, nearest, resolution = 1) {
      return PIXI.RenderTexture.create({
        width: w,
        height: h,
        scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
        resolution,
      });
    }

    _setupRenderTargetsAndStages() {
      const W = this.W, H = this.H;
      this.quadGeo = makeQuadGeo(0, 0, W, H);

      // G-buffer ping-pong RTs (756p + TRUE 2.7K resolution:2 backing FBOs!) + Multi-Pass Bloom + 0.75x M3 Reflection RT
      this.rt = {
        albedoA: this._createRT(W, H, false, 1), albedoB: this._createRT(W, H, false, 1),
        albedo2kA: this.hasHd2k ? this._createRT(W, H, false, 2) : null,
        albedo2kB: this.hasHd2k ? this._createRT(W, H, false, 2) : null,
        depthA: this._createRT(W, H, true, 1),   depthB: this._createRT(W, H, true, 1),
        normalA: this._createRT(W, H, false, 1), normalB: this._createRT(W, H, false, 1),
        emiA: this._createRT(W, H, false, 1),    emiB: this._createRT(W, H, false, 1),
        waterA: this._createRT(W, H, false, 1),  waterB: this._createRT(W, H, false, 1),
        windA: this._createRT(W, H, false, 1),   windB: this._createRT(W, H, false, 1),
        l2HDR: this._createRT(W, H, false, 1),
        l3HDR: this._createRT(W, H, false, 1),
        l2HDR_2k: this.hasHd2k ? this._createRT(W, H, false, 2) : null,
        l3HDR_2k: this.hasHd2k ? this._createRT(W, H, false, 2) : null,
        l3ReflectRT: this._createRT(Math.round(W * 0.75), Math.round(H * 0.75), false, 1),
        bloomHalf: this._createRT(W >> 1, H >> 1, false, 1),
        bloomQtrA: this._createRT(W >> 2, H >> 2, false, 1),
        bloomQtrB: this._createRT(W >> 2, H >> 2, false, 1),
      };
      this.curRT = {
        albedo: this.rt.albedo2kA || this.rt.albedoA,
        depth: this.rt.depthA, normal: this.rt.normalA,
        emissive: this.rt.emiA, water: this.rt.waterA, wind: this.rt.windA,
      };

      // Compositor helper meshes
      this.compUniforms = {
        uPrevTex: this.texL2Base.albedo,
        uZoneTex: this.texL2Base.albedo,
        uZoneRect: new Float32Array([0, 0, 1, 1]),
        uProgress: 0, uSeed: 1, uMode: 0,
      };
      this.compMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, CHANNEL_COMP_FRAG, this.compUniforms));

      this.depthCompUniforms = {
        uPrevDepth: this.texL2Base.depth,
        uZoneDepth: this.texL2Base.depth,
        uZoneRect: new Float32Array([0, 0, 1, 1]),
        uProgress: 0, uSeed: 1,
      };
      this.depthCompMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, DEPTH_COMP_FRAG, this.depthCompUniforms));

      this.copySprite = new PIXI.Sprite(this.texL2Base.albedo);
      this.copySprite.width = W; this.copySprite.height = H;

      // =====================================================================
      // L2 MULTI-PLANE STAGE (Plane 0 -> Plane 1 -> Layer 1.5 -> Plane 2 -> Layer 2.5 -> Plane 3)
      // =====================================================================
      this.l2Stage = new PIXI.Container();

      // --- PLANE 0: Dynamic Oil Skybox + Dual Drifting Clouds + Forked Storm Lightning ---
      this.plane0Container = new PIXI.Container();
      this.skyUniforms = {
        uCloudTex: this.texExp.skyClouds,
        uTime: 0,
        uParallaxPx: new Float32Array([0, 0]),
        uSkyZenith: new Float32Array([0.034, 0.056, 0.19]),
        uSkyHorizon: new Float32Array([0.96, 0.35, 0.11]),
        uSunGlowCol: new Float32Array([1.42, 0.54, 0.14]),
        uSunScreenPos: new Float32Array([0.22, 0.11]),
        uCloudLitCol: new Float32Array([1.28, 0.54, 0.20]),
        uCloudShdCol: new Float32Array([0.11, 0.085, 0.17]),
        uCloudOpacity: 0.78,
        uNightFactor: 0.46,
        uStormFactor: 0, uRainFactor: 0, uSnowFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uBoltX: 0.68, uBoltSeed: 2.3,
      };
      this.skyMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, PLANE0_SKY_FRAG, this.skyUniforms));
      this.plane0Container.addChild(this.skyMesh);
      this.l2Stage.addChild(this.plane0Container);

      // --- PLANE 1: Overscanned Distant Mountains (1536 x 420, anchored at x = -96, y = 0!) ---
      this.plane1Container = new PIXI.Container();
      const p1Meta = this.expMan.plane1 || { plane1Width: 1536, plane1Height: 420, plane1PadX: 96 };
      this.mtnUniforms = {
        uMtnTex: this.texExp.farMountains,
        uKeyTint: new Float32Array([1.06, 0.82, 0.64]),
        uShadowTint: new Float32Array([0.34, 0.38, 0.58]),
        uRimColor: new Float32Array([1.22, 0.62, 0.24]),
        uRimStrength: 0.32,
        uFogColor: new Float32Array([0.38, 0.26, 0.34]),
        uFogStrength: 0.26,
        uNightFactor: 0.46,
        uSnowFactor: 0, uRainFactor: 0, uStormFactor: 0, uAutumnFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uBoltX: 0.68,
        uDofSoft: 1.0,
        uTexelSize: new Float32Array([1 / p1Meta.plane1Width, 1 / p1Meta.plane1Height]),
      };
      this.mtnGeo = makeQuadGeo(-p1Meta.plane1PadX, 0, p1Meta.plane1Width, p1Meta.plane1Height);
      this.mtnMesh = new PIXI.Mesh(this.mtnGeo, PIXI.Shader.from(BASE_VERT, PLANE1_MOUNTAIN_FRAG, this.mtnUniforms));
      this.plane1Container.addChild(this.mtnMesh);
      this.l2Stage.addChild(this.plane1Container);

      // --- LAYER 1.5: Inter-Layer Volumetric Mist (NORMAL) + Tyndall God-Rays (ADD) + Birds + Far Weather & Far Lanterns ---
      this.plane15Container = new PIXI.Container();
      const interGeo = makeQuadGeo(-72, -24, W + 144, H + 48);
      this.interMistUniforms = {
        uTime: 0,
        uMistColor: new Float32Array([0.84, 0.42, 0.22]),
        uMistDensity: 0.54,
        uNightFactor: 0.46,
        uStormFactor: 0, uRainFactor: 0, uSnowFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uBoltX: 0.68,
      };
      this.interMistMesh = new PIXI.Mesh(interGeo, PIXI.Shader.from(BASE_VERT, INTER_MIST_FRAG, this.interMistUniforms));
      this.plane15Container.addChild(this.interMistMesh);

      this.interGodRayUniforms = {
        uTime: 0,
        uGodRayColor: new Float32Array([1.42, 0.76, 0.28]),
        uGodRayStrength: 1.08,
        uWonderGlow: 0,
      };
      this.interGodRayMesh = new PIXI.Mesh(interGeo, PIXI.Shader.from(BASE_VERT, INTER_GODRAY_FRAG, this.interGodRayUniforms));
      this.interGodRayMesh.blendMode = PIXI.BLEND_MODES.ADD;
      this.plane15Container.addChild(this.interGodRayMesh);

      this.farLanternLayer = new PIXI.Container();
      this.plane15Container.addChild(this.farLanternLayer);
      this.birdLayer = new PIXI.Container();
      this.plane15Container.addChild(this.birdLayer);
      this.farWeatherLayer = new PIXI.Container();
      this.plane15Container.addChild(this.farWeatherLayer);
      this.l2Stage.addChild(this.plane15Container);

      // --- PLANE 2: Midground Bronze City + River + Ships + Road Caravans + Volumetric Smoke ---
      this.plane2Container = new PIXI.Container();
      this.l2LightPosRad = new Float32Array(24 * 4);
      this.l2LightColInt = new Float32Array(24 * 4);
      this.l2HeatSources = new Float32Array(24 * 4);
      const wRec = this.zones.get('wonder_bronze');
      const wS1RepRect = (wRec && wRec.stage1 && wRec.stage1.meta && wRec.stage1.meta.replacesCenterCutoutRect)
        ? wRec.stage1.meta.replacesCenterCutoutRect
        : [0.430, 0.080, 0.545, 0.175];

      this.l2LitUniforms = {
        uAlbedo: this.curRT.albedo,
        uDepth: this.curRT.depth,
        uNormal: this.curRT.normal,
        uEmissive: this.curRT.emissive,
        uWaterMask: this.curRT.water,
        uWindMask: this.curRT.wind,
        uCutoutMasks: this.texExp.midCutoutMasks,
        uWonderCutout: this.texExp.midCutoutWonder,
        uStage1CutoutMasks: this.texExp.midCutoutStage1Masks,
        uObjectId: (this.texProxy && this.texProxy.l2ObjectId) || this._texBlack1x1,
        uHasObjectId: (this.texProxy && this.texProxy.l2ObjectId) ? 1.0 : 0.0,
        uShadowAM: (this.texProxy && this.texProxy.l2ShadowsAM) || this._texWhite1x1,
        uShadowPM: (this.texProxy && this.texProxy.l2ShadowsPM) || this._texWhite1x1,
        uShadowWeightsAM: new Float32Array([0, 0, 0]),
        uShadowWeightsPM: new Float32Array([0, 0.2, 0.8]),
        uUse3dShadows: 0.0,
        uSunHour: this.state.hour,
        uUseProxyId: 0.0,
        uHoverObjId: 0.0,
        uSelectedObjId: 0.0,
        uUseL3SkyCutout: 0.0,
        uResolution: new Float32Array([W, H]),
        uTime: 0,
        uIsL3: 0.0,
        uUseCutout: 1.0,
        uQuarryCut: 1.0,
        uCenterCut: 1.0,
        uWonderCut: 1.0,
        uQuarryS1Cut: 0.0,
        uCenterS1Cut: 0.0,
        uWonderS1Cut: 0.0,
        uWonderS1Rect: new Float32Array(wS1RepRect),
        uWonderRect: wRec ? wRec.rectNorm : new Float32Array([0, 0, 1, 1]),
        uWonderProg: 1.0,
        uWonderSeed: wRec ? wRec.seed : 10.0,
        uSunRefDir: new Float32Array(this.l2Man.sunRefDir || [-0.58, -0.42, 0.70]),
        uSunDir: new Float32Array([-0.84, -0.14, 0.52]),
        uKeyTint: new Float32Array([1.06, 0.82, 0.64]),
        uShadowTint: new Float32Array([0.34, 0.38, 0.58]),
        uRimColor: new Float32Array([1.22, 0.62, 0.24]),
        uRimStrength: 0.32,
        uFogColor: new Float32Array([0.38, 0.26, 0.34]),
        uFogStrength: 0.26,
        uNightFactor: 0.46,
        uCloudStrength: 0.32,
        uDepthGateWidth: 0.038,
        uSunbeamStrength: 0.0,
        uRainFactor: 0, uStormFactor: 0, uSnowFactor: 0, uAutumnFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uWindBoost: 1.0, uWonderGlow: 0.0,
        uLightCount: 0,
        uLightPosRad: this.l2LightPosRad,
        uLightColInt: this.l2LightColInt,
        uHeatCount: 0,
        uHeatSources: this.l2HeatSources,
        uMotionCount: 0,
        uMotionTime: 0.0,
        uMotionRect: new Float32Array(6 * 4),
        uMotionParams: new Float32Array(6 * 4),
      };
      this.l2LitMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, MIDGROUND_CINEMA_FRAG, this.l2LitUniforms));
      this.plane2Container.addChild(this.l2LitMesh);

      this.rippleLayer = new PIXI.Container();
      this.wakeLayer = new PIXI.Container();
      this.shipLayer = new PIXI.Container();
      this.shipLayer.sortableChildren = true;
      this.caravanLayer = new PIXI.Container();
      this.l2WalkerLayer = new PIXI.Container();
      this.l2WalkerLayer.sortableChildren = true;
      this.bannerLayer = new PIXI.Container();
      this.smokeLayer = new PIXI.Container();
      this.flameLayer = new PIXI.Container();
      this.sparkLayer = new PIXI.Container();
      this.nearLanternLayer = new PIXI.Container();
      this.midWeatherLayer = new PIXI.Container();
      this.plane2Container.addChild(
        this.rippleLayer, this.wakeLayer, this.shipLayer, this.caravanLayer, this.l2WalkerLayer,
        this.bannerLayer, this.smokeLayer, this.flameLayer, this.sparkLayer,
        this.nearLanternLayer, this.midWeatherLayer
      );
      this.l2Stage.addChild(this.plane2Container);

      // --- LAYER 2.5: GPU Dense Rain Curtains / Snow Spindrift / Raid Ash + Subtle Aerial Sun-Shaft Wrap ---
      this.plane25Container = new PIXI.Container();
      const aerialGeo = makeQuadGeo(-64, -24, W + 128, H + 48);
      this.l2AerialAtmoUniforms = {
        uTime: 0, uIsL3: 0.0, uNightFactor: 0.46,
        uRainFactor: 0, uStormFactor: 0, uSnowFactor: 0, uRaidFactor: 0, uLightningFlash: 0,
      };
      this.l2AerialAtmoMesh = new PIXI.Mesh(aerialGeo, PIXI.Shader.from(BASE_VERT, AERIAL_ATMO_FRAG, this.l2AerialAtmoUniforms));
      this.plane25Container.addChild(this.l2AerialAtmoMesh);

      this.l2AerialRayUniforms = {
        uTime: 0,
        uGodRayColor: new Float32Array([1.42, 0.76, 0.28]),
        uRayWrapStrength: 0.9,
      };
      this.l2AerialRayMesh = new PIXI.Mesh(aerialGeo, PIXI.Shader.from(BASE_VERT, AERIAL_RAY_FRAG, this.l2AerialRayUniforms));
      this.l2AerialRayMesh.blendMode = PIXI.BLEND_MODES.ADD;
      this.plane25Container.addChild(this.l2AerialRayMesh);
      this.l2Stage.addChild(this.plane25Container);

      // --- PLANE 3: L2 Foreground Framing Silhouette (1.38x parallax + Wind + DoF + Weather) ---
      this.plane3Container = new PIXI.Container();
      const fg2 = this.expMan.fgL2 || { width: 1440, height: 810, padX: 48, padY: 27 };
      this.fg2Uniforms = {
        uFgTex: this.texExp.fgL2,
        uTexelSize: new Float32Array([1 / fg2.width, 1 / fg2.height]),
        uTime: 0,
        uDofBlurPx: 1.15,
        uWindBoost: 1.0,
        uKeyTint: this.l2LitUniforms.uKeyTint,
        uShadowTint: this.l2LitUniforms.uShadowTint,
        uRimColor: this.l2LitUniforms.uRimColor,
        uRimStrength: 0.32,
        uNightFactor: 0.46,
        uRainFactor: 0, uStormFactor: 0, uSnowFactor: 0, uAutumnFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0,
        uIsL3: 0.0,
      };
      this.fg2Mesh = new PIXI.Mesh(
        makeQuadGeo(-fg2.padX - 14, -fg2.padY - 8, fg2.width + 28, fg2.height + 16),
        PIXI.Shader.from(BASE_VERT, FOREGROUND_FRAMING_FRAG, this.fg2Uniforms)
      );
      this.plane3Container.addChild(this.fg2Mesh);
      this.fgWeatherLayer = new PIXI.Container();
      this.plane3Container.addChild(this.fgWeatherLayer);
      this.l2Stage.addChild(this.plane3Container);

      // =====================================================================
      // L3 RIVER HARBOR STAGE (Strict Z-Order Sky + Clean Plate + M3 2-Pass Water Refl + Rigid Cutouts + Walkers!)
      // =====================================================================
      this.l3Stage = new PIXI.Container();

      // --- L3 CHILD 0: Live Sky + Forked Lightning + Far Sky Lanterns (Strictly BEHIND Stone Bridge, Cliffs & Ship!) ---
      this.l3SkyLayer = new PIXI.Container();
      this.l3SkyUniforms = {
        uCloudTex: this.texExp.skyClouds,
        uTime: 0,
        uParallaxPx: new Float32Array([0, 0]),
        uSkyZenith: new Float32Array([0.034, 0.056, 0.19]),
        uSkyHorizon: new Float32Array([0.96, 0.35, 0.11]),
        uSunGlowCol: new Float32Array([1.42, 0.54, 0.14]),
        uSunScreenPos: new Float32Array([0.22, 0.11]),
        uCloudLitCol: new Float32Array([1.28, 0.54, 0.20]),
        uCloudShdCol: new Float32Array([0.11, 0.085, 0.17]),
        uCloudOpacity: 0.78,
        uNightFactor: 0.46,
        uStormFactor: 0, uRainFactor: 0, uSnowFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uBoltX: 0.56, uBoltSeed: 2.3,
      };
      this.l3SkyMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, PLANE0_SKY_FRAG, this.l3SkyUniforms));
      this.l3SkyLayer.addChild(this.l3SkyMesh);
      this.l3FarLanternLayer = new PIXI.Container();
      this.l3SkyLayer.addChild(this.l3FarLanternLayer);
      this.l3SkyLayer.visible = false;
      this.l3Stage.addChild(this.l3SkyLayer);

      // --- L3 CHILD 1: Midground Harbor + M3 Water Reflection Pass 2 + Independent Cutouts + Actors ---
      this.l3Plane2 = new PIXI.Container();
      this.l3LightPosRad = new Float32Array(24 * 4);
      this.l3LightColInt = new Float32Array(24 * 4);
      this.l3HeatSources = new Float32Array(24 * 4);
      this.l3MotionRect = new Float32Array(6 * 4);
      this.l3MotionParams = new Float32Array(6 * 4);
      const motionKindMap = { banner_drape: 1, waterfall_cascade: 2, pendulum_sway: 3, ship_bob: 4, molten_flow: 5 };
      const mList = (this.l3Man.fx && this.l3Man.fx.microMotion) || [];
      let mCnt = 0;
      for (let i = 0; i < mList.length && mCnt < 6; i++) {
        const m = mList[i];
        const k = motionKindMap[m.kind] || 0;
        if (!k || !m.rect) continue;
        this.l3MotionRect.set([m.rect[0], m.rect[1], m.rect[2], m.rect[3]], mCnt * 4);
        this.l3MotionParams.set([k, m.ampPx ?? 1.5, m.freq ?? 1.5, m.phase ?? 0], mCnt * 4);
        mCnt++;
      }
      this._l3LegacyMotionCount = mCnt;

      this.l3LitUniforms = {
        uAlbedo: this.texL3Clean.albedo2k || this.texL3Clean.albedo,
        uDepth: this.texL3Clean.depth,
        uNormal: this.texL3Clean.normal,
        uEmissive: this.texL3Clean.emissive,
        uWaterMask: this.texL3Clean.water,
        uWindMask: this.texL3Clean.wind,
        uCutoutMasks: this.texExp.midCutoutMasks,
        uWonderCutout: this.texExp.midCutoutWonder,
        uStage1CutoutMasks: this.texExp.midCutoutStage1Masks,
        uObjectId: (this.texProxy && this.texProxy.l3ObjectId) || this._texBlack1x1,
        uHasObjectId: (this.texProxy && this.texProxy.l3ObjectId) ? 1.0 : 0.0,
        uShadowAM: this._texWhite1x1,
        uShadowPM: this._texWhite1x1,
        uShadowWeightsAM: new Float32Array([0, 0, 0]),
        uShadowWeightsPM: new Float32Array([0, 0, 1]),
        uUse3dShadows: 0.0,
        uSunHour: this.state.hour,
        uUseProxyId: 0.0,
        uHoverObjId: 0.0,
        uSelectedObjId: 0.0,
        uUseL3SkyCutout: 0.0,
        uResolution: new Float32Array([W, H]),
        uTime: 0,
        uIsL3: 1.0,
        uUseCutout: 0.0,
        uQuarryCut: 0, uCenterCut: 0, uWonderCut: 0,
        uQuarryS1Cut: 0, uCenterS1Cut: 0, uWonderS1Cut: 0,
        uWonderS1Rect: new Float32Array([0, 0, 0, 0]),
        uWonderRect: new Float32Array([0, 0, 1, 1]),
        uWonderProg: 0, uWonderSeed: 1,
        uSunRefDir: new Float32Array(this.l3Man.sunRefDir || [-0.58, -0.42, 0.70]),
        uSunDir: new Float32Array([-0.84, -0.14, 0.52]),
        uKeyTint: new Float32Array([1.06, 0.82, 0.64]),
        uShadowTint: new Float32Array([0.34, 0.38, 0.58]),
        uRimColor: new Float32Array([1.22, 0.62, 0.24]),
        uRimStrength: 0.32,
        uFogColor: new Float32Array([0.38, 0.26, 0.34]),
        uFogStrength: 0.08,
        uNightFactor: 0.46,
        uCloudStrength: 0.08,
        uDepthGateWidth: 0.16,
        uSunbeamStrength: 0.55,
        uRainFactor: 0, uStormFactor: 0, uSnowFactor: 0, uAutumnFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uWindBoost: 1.0, uWonderGlow: 0.0,
        uLightCount: 0,
        uLightPosRad: this.l3LightPosRad,
        uLightColInt: this.l3LightColInt,
        uHeatCount: 0,
        uHeatSources: this.l3HeatSources,
        uMotionCount: 0,
        uMotionTime: 0.0,
        uMotionRect: this.l3MotionRect,
        uMotionParams: this.l3MotionParams,
      };
      this.l3LitMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, MIDGROUND_CINEMA_FRAG, this.l3LitUniforms));
      this.l3Plane2.addChild(this.l3LitMesh);

      // M3 Pass 2: Full-Scene GPU Water Reflection Overlay (strictly AFTER l3LitMesh, BEFORE ripples/actors/props!)
      const pmShip = (this.propsMeta && this.propsMeta.ship) ? this.propsMeta.ship : null;
      const drRefl = (pmShip && pmShip.dockOccluder) ? pmShip.dockOccluder.sceneRect : [810, 520, 200, 160];
      const dockOccRectNormRefl = new Float32Array([drRefl[0] / W, drRefl[1] / H, drRefl[2] / W, drRefl[3] / H]);
      this.l3WaterReflUniforms = {
        uReflectRT: this.rt.l3ReflectRT,
        uWaterMask3d: (this.texProxy && this.texProxy.l3WaterMask3d) || this.texL3Clean.water,
        uL3ObjectId: (this.texProxy && this.texProxy.l3ObjectId) || this._texBlack1x1,
        uHasL3ObjId: (this.texProxy && this.texProxy.l3ObjectId) ? 1.0 : 0.0,
        uL3Occ3d: (this.texProxy && this.texProxy.l3Occluder3d) || this._texBlack1x1,
        uHasL3Occ3d: (this.texProxy && this.texProxy.l3Occluder3d) ? 1.0 : 0.0,
        uDockOccTex: (this.texProps && (this.texProps.dockOcc2k || this.texProps.dockOcc)) || PIXI.Texture.EMPTY,
        uDockOccRect: dockOccRectNormRefl,
        uSceneRes: new Float32Array([W, H]),
        uShipPivotPx: new Float32Array((pmShip && pmShip.pivotScenePx) || [1077.18, 600.0]),
        uShipOffsetPx: new Float32Array([0, 0]),
        uShipRollRad: 0.0,
        uLanternPos: new Float32Array([0.278, 0.520]),
        uLanternInt: 0.0,
        uTime: 0.0,
        uNightFactor: 0.46,
        uRainFactor: 0.0,
        uStormFactor: 0.0,
        uSnowFactor: 0.0,
        uAutumnFactor: 0.0,
        uRaidFactor: 0.0,
        uLightningFlash: 0.0,
        uBoltX: 0.56,
      };
      this.l3WaterReflMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, L3_M3_WATER_REFL_FRAG, this.l3WaterReflUniforms));
      this.l3WaterReflMesh.visible = false;
      this.l3Plane2.addChild(this.l3WaterReflMesh);

      // M3 Pass 1: 0.75x Offscreen Reflection Scene Stage (1008x567, ~2.18 MB VRAM!)
      this.l3ReflectStage = new PIXI.Container();
      this.l3ReflectStage.scale.set(0.75);
      this.l3ReflSkyUniforms = {
        uCloudTex: this.texExp.skyClouds,
        uTime: 0,
        uParallaxPx: new Float32Array([0, 0]),
        uSkyZenith: this.l3SkyUniforms.uSkyZenith,
        uSkyHorizon: this.l3SkyUniforms.uSkyHorizon,
        uSunGlowCol: this.l3SkyUniforms.uSunGlowCol,
        uSunScreenPos: this.l3SkyUniforms.uSunScreenPos,
        uCloudLitCol: this.l3SkyUniforms.uCloudLitCol,
        uCloudShdCol: this.l3SkyUniforms.uCloudShdCol,
        uCloudOpacity: 0.78,
        uNightFactor: 0.46,
        uStormFactor: 0, uRainFactor: 0, uSnowFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0, uBoltX: 0.56, uBoltSeed: 2.3,
      };
      this.l3ReflSkyMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, PLANE0_SKY_FRAG, this.l3ReflSkyUniforms));
      this.l3ReflectStage.addChild(this.l3ReflSkyMesh);

      this.l3ReflBgUniforms = {
        ...this.l3LitUniforms,
        uAlbedo: this.texL3Clean.albedo,
        uUseL3SkyCutout: (this.texProxy && this.texProxy.l3ObjectId) ? 1.0 : 0.0,
      };
      this.l3ReflBgMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, MIDGROUND_CINEMA_FRAG, this.l3ReflBgUniforms));
      this.l3ReflectStage.addChild(this.l3ReflBgMesh);

      this.l3ReflFlameLayer = new PIXI.Container();
      this.l3ReflectStage.addChild(this.l3ReflFlameLayer);
      this.l3ReflPropsLayer = new PIXI.Container();
      this.l3ReflectStage.addChild(this.l3ReflPropsLayer);
      this.l3ReflActorLayer = new PIXI.Container();
      this.l3ReflActorLayer.sortableChildren = true;
      this.l3ReflectStage.addChild(this.l3ReflActorLayer);

      this.l3RippleLayer = new PIXI.Container();
      this.l3ShipWaterLayer = new PIXI.Container();
      this.l3WalkerBackLayer = new PIXI.Container();
      this.l3WalkerBackLayer.sortableChildren = true;
      this.l3PropsLayer = new PIXI.Container();
      this.l3DockPorterLayer = new PIXI.Container();
      this.l3DockPorterLayer.sortableChildren = true;
      this.l3SmokeLayer = new PIXI.Container();
      this.l3FlameLayer = new PIXI.Container();
      this.l3SparkLayer = new PIXI.Container();
      this.l3WeatherMidLayer = new PIXI.Container();
      this.l3Plane2.addChild(
        this.l3RippleLayer, this.l3ShipWaterLayer, this.l3WalkerBackLayer, this.l3PropsLayer,
        this.l3DockPorterLayer, this.l3SmokeLayer, this.l3FlameLayer, this.l3SparkLayer, this.l3WeatherMidLayer
      );
      this._setupL3IndependentProps();
      this.l3Stage.addChild(this.l3Plane2);

      // L3 Layer 2.5 GPU Weather Curtain (Rain Sheets / Storm Squalls / Winter Snow Spindrift synced!)
      this.l3Plane25 = new PIXI.Container();
      this.l3AerialAtmoUniforms = {
        uTime: 0, uIsL3: 1.0, uNightFactor: 0.46,
        uRainFactor: 0, uStormFactor: 0, uSnowFactor: 0, uRaidFactor: 0, uLightningFlash: 0,
      };
      this.l3AerialAtmoMesh = new PIXI.Mesh(aerialGeo, PIXI.Shader.from(BASE_VERT, AERIAL_ATMO_FRAG, this.l3AerialAtmoUniforms));
      this.l3Plane25.addChild(this.l3AerialAtmoMesh);
      this.l3Stage.addChild(this.l3Plane25);

      // L3 Plane 3 Foreground Framing (1.40x parallax + optical lens softness + weather sync!)
      this.l3Plane3 = new PIXI.Container();
      const fg3 = this.expMan.fgL3River || { width: 1440, height: 810, padX: 48, padY: 27 };
      this.fg3Uniforms = {
        uFgTex: this.texExp.fgL3River,
        uTexelSize: new Float32Array([1 / fg3.width, 1 / fg3.height]),
        uTime: 0,
        uDofBlurPx: 1.25,
        uWindBoost: 1.0,
        uKeyTint: this.l3LitUniforms.uKeyTint,
        uShadowTint: this.l3LitUniforms.uShadowTint,
        uRimColor: this.l3LitUniforms.uRimColor,
        uRimStrength: 0.32,
        uNightFactor: 0.46,
        uRainFactor: 0, uStormFactor: 0, uSnowFactor: 0, uAutumnFactor: 0, uRaidFactor: 0,
        uLightningFlash: 0,
        uIsL3: 1.0,
      };
      this.fg3Mesh = new PIXI.Mesh(
        makeQuadGeo(-fg3.padX - 14, -fg3.padY - 8, fg3.width + 28, fg3.height + 16),
        PIXI.Shader.from(BASE_VERT, FOREGROUND_FRAMING_FRAG, this.fg3Uniforms)
      );
      this.l3Plane3.addChild(this.fg3Mesh);
      this.l3WeatherFgLayer = new PIXI.Container();
      this.l3Plane3.addChild(this.l3WeatherFgLayer);
      this.l3Stage.addChild(this.l3Plane3);

      // =====================================================================
      // MULTI-PASS BLOOM & FINAL CINEMA DISPLAY STAGE
      // =====================================================================
      this.bloomExtUniforms = {
        uSceneTex: this.rt.l2HDR,
        uActiveObjId: (this.texProxy && this.texProxy.l2ObjectId) || this._texBlack1x1,
        uObjIdUvShift: new Float32Array([0, 0]),
        uL3WaterBloomGuard: 0.0,
        uThreshold: 0.92,
        uKnee: 0.85,
      };
      this.bloomExtMesh = new PIXI.Mesh(
        makeQuadGeo(0, 0, W >> 1, H >> 1),
        PIXI.Shader.from(BASE_VERT, BLOOM_EXTRACT_FRAG, this.bloomExtUniforms)
      );

      this.bloomBlurUniforms = { uTex: this.rt.bloomHalf, uDir: new Float32Array([1 / (W >> 2), 0]) };
      this.bloomBlurMesh = new PIXI.Mesh(
        makeQuadGeo(0, 0, W >> 2, H >> 2),
        PIXI.Shader.from(BASE_VERT, BLOOM_BLUR_FRAG, this.bloomBlurUniforms)
      );

      this.postUniforms = {
        uSceneTex: this.rt.l2HDR,
        uTransTex: this.rt.l3HDR,
        uBloomTex: this.rt.bloomQtrB,
        uDepthTex: this.curRT.depth,
        uGrainTex: this.texExp.canvasGrain,
        uActiveObjId: (this.texProxy && this.texProxy.l2ObjectId) || this._texBlack1x1,
        uHasActiveObjId: 0.0,
        uObjIdUvShift: new Float32Array([0, 0]),
        uTexelSize: new Float32Array([1 / W, 1 / H]),
        uResolution: new Float32Array([W, H]),
        uBaseParallax: new Float32Array([0, 0]),
        uIsBaseline: 0.0,
        uBloomStrength: 0.42,
        uDofEnabled: 1.0,
        uGrainEnabled: 1.0,
        uZoom: 1.0,
        uIsHd2k: 1.0,
        uFixPolish: 0.0,
        uPrefilterRad: this._prefilterRad,
        uTransMix: 0.0,
        uTransBlur: 0.0,
        uTransFocus: new Float32Array([0.56, 0.735]),
      };
      this.postMesh = new PIXI.Mesh(this.quadGeo, PIXI.Shader.from(BASE_VERT, CINEMA_POST_FRAG, this.postUniforms));
      this.displayContainer = new PIXI.Container();
      this.displayContainer.addChild(this.postMesh);
      this.app.stage.addChild(this.displayContainer);
    }

    _setupL3IndependentProps() {
      if (!this.propsMeta || !this.texProps) return;
      const W = this.W, H = this.H;
      const pm = this.propsMeta;
      const tp = this.texProps;
      this.l3PropPlaneOffset = new Float32Array([0, 0]);
      const sceneRes = new Float32Array([W, H]);

      const sr = pm.ship.sceneRect;
      const dr = pm.ship.dockOccluder.sceneRect;
      const dockOccRectNorm = new Float32Array([dr[0] / W, dr[1] / H, dr[2] / W, dr[3] / H]);
      const shipRectNorm = new Float32Array([sr[0] / W, sr[1] / H, sr[2] / W, sr[3] / H]);

      // 1. Under-ship dynamic water shadow + wavy mirrored hull reflection + heave ripples
      this.l3ShipWaterUniforms = {
        uPlaneOffset: this.l3PropPlaneOffset,
        uSceneRes: sceneRes,
        uShipTex: tp.ship2k || tp.ship,
        uWaterMask: this.texL3Clean.water,
        uDockOccTex: tp.dockOcc2k || tp.dockOcc,
        uDockOccRect: dockOccRectNorm,
        uShipRect: shipRectNorm,
        uShipPivotPx: new Float32Array(pm.ship.pivotScenePx),
        uShipOffsetPx: new Float32Array([0, 0]),
        uShipRollRad: 0.0,
        uTime: 0.0,
        uHeaveNorm: 0.0,
        uM3WaterActive: 0.0,
        uUse3dWaterGuard: 0.0,
        uKeyTint: this.l3LitUniforms.uKeyTint,
        uShadowTint: this.l3LitUniforms.uShadowTint,
        uNightFactor: 0.46,
        uRainFactor: 0.0,
        uStormFactor: 0.0,
        uSnowFactor: 0.0,
        uLightningFlash: 0.0,
      };
      this.l3ShipWaterMesh = new PIXI.Mesh(
        makeQuadGeo(790, 480, 520, 276),
        PIXI.Shader.from(PROP_SCENE_VERT, L3_SHIP_WATER_FRAG, this.l3ShipWaterUniforms)
      );
      this.l3ShipWaterLayer.addChild(this.l3ShipWaterMesh);

      // 2. Independent Rigid-Body Moored Bronze Ship (pivoted at exact waterline pivot; zero BG warp!)
      const spiv = pm.ship.pivotLocalPx;
      this.l3ShipPropUniforms = {
        uPlaneOffset: this.l3PropPlaneOffset,
        uSceneRes: sceneRes,
        uShipTex: tp.ship2k || tp.ship,
        uShipNormal: tp.shipNormal,
        uDockOccTex: tp.dockOcc2k || tp.dockOcc,
        uDockOccRect: dockOccRectNorm,
        uTexelSize: new Float32Array([1 / pm.ship.width, 1 / pm.ship.height]),
        uShipRollRad: 0.0,
        uSunRefDir: this.l3LitUniforms.uSunRefDir,
        uSunDir: this.l3LitUniforms.uSunDir,
        uKeyTint: this.l3LitUniforms.uKeyTint,
        uShadowTint: this.l3LitUniforms.uShadowTint,
        uRimColor: this.l3LitUniforms.uRimColor,
        uRimStrength: 0.32,
        uFogColor: this.l3LitUniforms.uFogColor,
        uFogStrength: 0.08,
        uNightFactor: 0.46,
        uRainFactor: 0.0, uStormFactor: 0.0, uSnowFactor: 0.0, uAutumnFactor: 0.0, uRaidFactor: 0.0,
        uLightningFlash: 0.0,
        uLightCount: 0,
        uLightPosRad: this.l3LightPosRad,
        uLightColInt: this.l3LightColInt,
      };
      this.l3ShipMesh = new PIXI.Mesh(
        makeQuadGeo(-spiv[0], -spiv[1], pm.ship.width, pm.ship.height),
        PIXI.Shader.from(PROP_SCENE_VERT, L3_SHIP_PROP_FRAG, this.l3ShipPropUniforms)
      );
      this.l3ShipMesh.position.set(pm.ship.pivotScenePx[0], pm.ship.pivotScenePx[1]);
      this.l3PropsLayer.addChild(this.l3ShipMesh);

      // 3. Independent Rigid-Pendulum Dock Hanging Lantern (pivoted at exact hook, 2x supersampled!)
      const lpiv = pm.lantern.pivotLocalPx;
      const lTexW = (pm.lantern.sizePx && pm.lantern.sizePx[0]) || pm.lantern.width;
      const lTexH = (pm.lantern.sizePx && pm.lantern.sizePx[1]) || pm.lantern.height;
      this.l3LanternPropUniforms = {
        uPlaneOffset: this.l3PropPlaneOffset,
        uSceneRes: sceneRes,
        uLanternTex: tp.lantern2k || tp.lantern,
        uLanternEmi: tp.lanternEmi,
        uTexelSize: new Float32Array([1 / lTexW, 1 / lTexH]),
        uTime: 0.0,
        uKeyTint: this.l3LitUniforms.uKeyTint,
        uShadowTint: this.l3LitUniforms.uShadowTint,
        uNightFactor: 0.46,
        uRainFactor: 0.0, uStormFactor: 0.0, uSnowFactor: 0.0, uAutumnFactor: 0.0, uRaidFactor: 0.0,
        uLightningFlash: 0.0,
      };
      this.l3LanternMesh = new PIXI.Mesh(
        makeQuadGeo(-lpiv[0], -lpiv[1], pm.lantern.width, pm.lantern.height),
        PIXI.Shader.from(PROP_SCENE_VERT, L3_LANTERN_PROP_FRAG, this.l3LanternPropUniforms)
      );
      this.l3LanternMesh.position.set(pm.lantern.pivotScenePx[0], pm.lantern.pivotScenePx[1]);
      this.l3PropsLayer.addChild(this.l3LanternMesh);

      // 4. Pass-1 M3 Reflection Copies of Bobbing Ship & Swaying Hanging Lantern!
      //    NOTE: l3ReflectStage is scaled by 0.75, so uSceneRes MUST be [W*0.75, H*0.75] and uPlaneOffset=[0,0]
      //    so PROP_SCENE_VERT computes exact 1:1 vSceneUv for dock occlusion & point lights!
      if (this.l3ReflPropsLayer) {
        const reflSceneRes = new Float32Array([W * 0.75, H * 0.75]);
        const zeroOff = new Float32Array([0, 0]);
        this.l3ReflShipUniforms = {
          ...this.l3ShipPropUniforms,
          uPlaneOffset: zeroOff,
          uSceneRes: reflSceneRes,
          uShipTex: tp.ship,
          uDockOccTex: tp.dockOcc,
        };
        this.l3ReflShipMesh = new PIXI.Mesh(
          makeQuadGeo(-spiv[0], -spiv[1], pm.ship.width, pm.ship.height),
          PIXI.Shader.from(PROP_SCENE_VERT, L3_SHIP_PROP_FRAG, this.l3ReflShipUniforms)
        );
        this.l3ReflShipMesh.position.set(pm.ship.pivotScenePx[0], pm.ship.pivotScenePx[1]);
        this.l3ReflPropsLayer.addChild(this.l3ReflShipMesh);

        this.l3ReflLanternUniforms = {
          ...this.l3LanternPropUniforms,
          uPlaneOffset: zeroOff,
          uSceneRes: reflSceneRes,
          uLanternTex: tp.lantern,
        };
        this.l3ReflLanternMesh = new PIXI.Mesh(
          makeQuadGeo(-lpiv[0], -lpiv[1], pm.lantern.width, pm.lantern.height),
          PIXI.Shader.from(PROP_SCENE_VERT, L3_LANTERN_PROP_FRAG, this.l3ReflLanternUniforms)
        );
        this.l3ReflLanternMesh.position.set(pm.lantern.pivotScenePx[0], pm.lantern.pivotScenePx[1]);
        this.l3ReflPropsLayer.addChild(this.l3ReflLanternMesh);

        this.l3ReflLanternGlow = new PIXI.Sprite(this.texFlame);
        this.l3ReflLanternGlow.anchor.set(0.5, 0.5);
        this.l3ReflLanternGlow.blendMode = PIXI.BLEND_MODES.ADD;
        this.l3ReflLanternGlow.tint = 0xffb848;
        this.l3ReflLanternGlow.position.set(pm.lantern.pivotScenePx[0], pm.lantern.pivotScenePx[1] + 31);
        this.l3ReflPropsLayer.addChild(this.l3ReflLanternGlow);
      }
    }

    _getStage1FireSources(z) {
      const s1fx = (z && z.stage1 && z.stage1.meta && z.stage1.meta.fx) || {};
      let braziers = (s1fx.braziers && s1fx.braziers.length) ? s1fx.braziers : [];
      let furnaces = (s1fx.furnaces && s1fx.furnaces.length) ? s1fx.furnaces : [];
      if (!braziers.length && z && z.id === 'center') {
        braziers = [{ u: 0.620, v: 0.236, scale: 0.48 }];
      }
      if (!furnaces.length && z && z.id === 'industry') {
        furnaces = [{ u: 0.234, v: 0.573, scale: 0.50 }];
      }
      return { braziers, furnaces };
    }

    _setupLivingEcosystem() {
      const riverRec = this.zones.get('river');
      const horizonY = this.l2Man.horizonY || 0.135;

      // 1. L2 S-curve 8-dir x 4-frame Bronze Merchant Galleys + Wakes
      if (this.texShipAtlas && this.shipMeta && riverRec && riverRec.meta.fx && riverRec.meta.fx.shipRoute) {
        const baseW = 74, baseH = 74, wakeW = baseW * 2.8, wakeH = baseW * 1.9;
        const ax = (this.shipMeta.anchor && this.shipMeta.anchor[0]) || 0.50;
        const ay = (this.shipMeta.anchor && this.shipMeta.anchor[1]) || 0.76;
        const shipConfigs = [
          { u: 0.352, speed:  0.021, phase: 0.0, sizeMult: 1.02 },
          { u: 0.695, speed: -0.019, phase: 2.6, sizeMult: 0.94 },
          { u: 0.865, speed:  0.021, phase: 4.9, sizeMult: 0.88 },
        ];
        for (const cfg of shipConfigs) {
          const uniforms = {
            uShipAtlas: this.texShipAtlas, uDepth: this.curRT.depth,
            uDirA: 7.0, uDirB: 7.0, uDirBlend: 0.0, uRowFrame: 0.0,
            uBowUv: new Float32Array([0.76, 0.56]),
            uScenePos: new Float32Array([0.5, 0.5]),
            uSceneSize: new Float32Array([baseW / this.W, baseH / this.H]),
            uAnchor: new Float32Array([ax, ay]),
            uHorizonY: horizonY, uWaterDepth: 0.25, uMastDepthSlope: 0.022,
            uOpacity: 0.0,
            uKeyTint: this.l2LitUniforms.uKeyTint,
            uShadowTint: this.l2LitUniforms.uShadowTint,
            uRimColor: this.l2LitUniforms.uRimColor,
            uNightFactor: 0.0, uTime: 0.0, uPhase: cfg.phase, uLightningFlash: 0.0,
          };
          const geo = makeQuadGeo(-baseW * ax, -baseH * ay, baseW, baseH);
          const mesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, SHIP_OCCLUDE_FRAG, uniforms));
          this.shipLayer.addChild(mesh);

          const wakeUniforms = {
            uDepth: this.curRT.depth, uWaterMask: this.curRT.water,
            uScenePos: new Float32Array([0.5, 0.5]),
            uSceneSize: new Float32Array([wakeW / this.W, wakeH / this.H]),
            uHeading: new Float32Array([1.0, 0.0]),
            uHorizonY: horizonY, uOpacity: 0.0,
            uKeyTint: this.l2LitUniforms.uKeyTint,
            uNightFactor: 0.0, uTime: 0.0, uPhase: cfg.phase,
          };
          const wakeMesh = new PIXI.Mesh(
            makeQuadGeo(-wakeW * 0.5, -wakeH * 0.5, wakeW, wakeH),
            PIXI.Shader.from(BASE_VERT, SHIP_WAKE_FRAG, wakeUniforms)
          );
          this.wakeLayer.addChild(wakeMesh);
          this._ships.push({ mesh, uniforms, wakeMesh, wakeUniforms, baseW, baseH, wakeW, wakeH, ...cfg, u0: cfg.u, throttle: 1.0 });
        }
      }

      // 2. Module 3: Road-Spline Miniature Caravans & Wall Sentry Patrols (strictly gated on Stage 2!)
      const caravanDefs = [
        { routeKey: 'quarryToSmelter', u: 0.20, speed:  0.030, pingPong: false, phase: 0.5, basePx: 30 },
        { routeKey: 'quarryToSmelter', u: 0.68, speed:  0.026, pingPong: false, phase: 3.1, basePx: 28 },
        { routeKey: 'bridgeToCitadel', u: 0.16, speed:  0.024, pingPong: false, phase: 1.1, basePx: 32 },
        { routeKey: 'bridgeToCitadel', u: 0.52, speed: -0.022, pingPong: false, phase: 2.7, basePx: 30 },
        { routeKey: 'bridgeToCitadel', u: 0.80, speed:  0.022, pingPong: false, phase: 4.8, basePx: 28 },
        { routeKey: 'citadelWallLeft',  u: 0.32, speed:  0.032, pingPong: true, phase: 0.9, basePx: 24 },
        { routeKey: 'citadelWallRight', u: 0.28, speed:  0.024, pingPong: true, phase: 3.4, basePx: 24 },
        { routeKey: 'citadelWallRight', u: 0.78, speed: -0.026, pingPong: true, phase: 5.2, basePx: 24 },
      ];
      for (const cd of caravanDefs) {
        const routeDef = ROAD_ROUTES[cd.routeKey];
        const sz = cd.basePx;
        const uniforms = {
          uDepth: this.curRT.depth,
          uWaterMask: this.curRT.water,
          uScenePos: new Float32Array([0.5, 0.5]),
          uSceneSize: new Float32Array([sz / this.W, sz / this.H]),
          uUnitDepth: 0.5,
          uDirX: 1.0,
          uKind: routeDef.kind,
          uNightFactor: 0.46,
          uSnowFactor: 0.0,
          uOpacity: 0.0,
          uTime: 0.0,
          uPhase: cd.phase,
          uKeyTint: this.l2LitUniforms.uKeyTint,
        };
        const geo = makeQuadGeo(-sz * 0.5, -sz * 0.72, sz, sz);
        const mesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, CARAVAN_UNIT_FRAG, uniforms));
        this.caravanLayer.addChild(mesh);
        this._caravans.push({ ...cd, u0: cd.u, speed0: cd.speed, routeDef, mesh, uniforms });
      }

      // Helper to spawn any native 6-frame or 8-frame zero-optical-flow actor!
      const spawnNativeActor = (targetLayer, arr, def, atlasTex, atlasMeta, isL3) => {
        const fw = atlasMeta.frameWidth || 128;
        const fh = atlasMeta.frameHeight || 128;
        const cols = atlasMeta.cols || 6;
        const ax = (atlasMeta.anchor ? atlasMeta.anchor[0] : fw * 0.5) / fw;
        const ay = (atlasMeta.anchor ? atlasMeta.anchor[1] : fh * 0.9375) / fh;
        const variant = (atlasMeta.variants && atlasMeta.variants[def.row]) || {};
        const charHFrac = (variant.charHeightPx || (fh * 0.80)) / fh;
        const quadPx = def.charPx / charHFrac;
        const litRef = isL3 ? this.l3LitUniforms : this.l2LitUniforms;
        const occTex = isL3
          ? (this.texL3Clean.occluderMasks || PIXI.Texture.EMPTY)
          : (this.texExp.l2BridgeOccluderMask || PIXI.Texture.EMPTY);
        const walkFrames = (variant.walkFrames && variant.walkFrames.length)
          ? variant.walkFrames
          : (atlasMeta.walkFrames || [0, 1, 2, 3, 4, 5]);
        let idleFrames = (variant.idleFrames && variant.idleFrames.length)
          ? variant.idleFrames
          : (atlasMeta.idleFrames || [1]);
        // Guard against moonwalking on walking variants whose legacy atlasMeta copied walkFrames into idleFrames
        if (!variant.idleFrames && variant.action === 'walk' && idleFrames.length >= walkFrames.length && idleFrames.length > 2) {
          idleFrames = [idleFrames[1] !== undefined ? idleFrames[1] : idleFrames[0]];
        }
        const strikeFrame = (variant.strikeFrame !== undefined)
          ? variant.strikeFrame
          : ((def.strikeFrame !== undefined) ? def.strikeFrame : 3);
        const uniforms = {
          uWalkerAtlas: atlasTex,
          uDepth: isL3 ? this.texL3Clean.depth : this.curRT.depth,
          uOccluderMask: occTex,
          uAtlasCols: cols,
          uFrameIdx: 0.0,
          uRowIdx: def.row,
          uFlipX: def.fixedFlipX || (def.speed >= 0 ? 1.0 : -1.0),
          uScenePos: new Float32Array([0.5, 0.5]),
          uSceneSize: new Float32Array([quadPx / this.W, quadPx / this.H]),
          uAnchorUv: new Float32Array([ax, ay]),
          uUnitDepth: 0.5,
          uClipMode: def.routeDef.clipMode !== undefined ? def.routeDef.clipMode : 0.0,
          uIsStationary: def.stationary ? 1.0 : 0.0,
          uCarryLantern: (!isL3 && def.carryLantern) ? 1.0 : 0.0,
          uOpacity: 0.0,
          uTime: 0.0,
          uPhase: def.phase,
          uLanternPos: new Float32Array([0.278, 0.520]),
          uLanternInt: 0.0,
          uKeyTint: litRef.uKeyTint,
          uShadowTint: litRef.uShadowTint,
          uRimColor: litRef.uRimColor,
          uRimStrength: 0.32,
          uFogColor: litRef.uFogColor,
          uFogStrength: isL3 ? 0.08 : 0.26,
          uNightFactor: 0.46,
          uRainFactor: 0.0, uStormFactor: 0.0, uSnowFactor: 0.0, uAutumnFactor: 0.0, uRaidFactor: 0.0,
          uLightningFlash: 0.0,
          uFixPolish: 0.0,
        };
        const geo = makeQuadGeo(-quadPx * ax, -quadPx * ay, quadPx, quadPx);
        const mesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, NATIVE_WALKER_FRAG, uniforms));
        targetLayer.addChild(mesh);
        arr.push({
          ...def,
          u0: def.u,
          speed0: def.speed,
          quadPx,
          ax,
          ay,
          cols,
          mesh,
          uniforms,
          fps: def.fps || variant.fps || atlasMeta.fps || 6.8,
          walkFrames,
          idleFrames,
          strikeFrame,
          pauseTimer: 0,
          lastFrameIdx: -1,
        });
      };

      // 2B. Native 6-Frame Zero-Optical-Flow Walkers (L3 Bridge + Boosted Right-Shore Quay/Jetty + L2 Bridge/Harbor!)
      if (this.texWalkers && this.walkersMeta) {
        // 6 L3 Bridge & Right-Shore Quay/Jetty Walkers:
        //   4 on stone bridge behind high parapet + 2 staggered full-body sailors on right-shore quay & small wooden jetty!
        const l3WalkerDefs = [
          { id3d: 'bridge_0',       routeKey: 'bridge',       routeDef: L3_WALKER_ROUTES.bridge,       row: 0, u: 0.16, speed:  0.028, pingPong: false, phase: 0.2, charPx: 32.0, laneOffsetV: -0.0022 },
          { id3d: 'bridge_1',       routeKey: 'bridge',       routeDef: L3_WALKER_ROUTES.bridge,       row: 1, u: 0.44, speed:  0.024, pingPong: false, phase: 1.9, charPx: 33.0, laneOffsetV: -0.0022 },
          { id3d: 'bridge_2',       routeKey: 'bridge',       routeDef: L3_WALKER_ROUTES.bridge,       row: 0, u: 0.64, speed: -0.026, pingPong: false, phase: 3.4, charPx: 32.0, laneOffsetV:  0.0022 },
          { id3d: 'bridge_3',       routeKey: 'bridge',       routeDef: L3_WALKER_ROUTES.bridge,       row: 1, u: 0.84, speed: -0.022, pingPong: false, phase: 4.8, charPx: 31.5, laneOffsetV:  0.0022 },
          { id3d: 'farQuay_0',      routeKey: 'farQuay',      routeDef: L3_WALKER_ROUTES.farQuay,      row: 0, u: 0.30, speed:  0.058, pingPong: true,  phase: 1.4, charPx: 36.5, laneOffsetV:  0.0, turnPauseSec: 0.85 },
          { id3d: 'farQuayJetty_0', routeKey: 'farQuayJetty', routeDef: L3_WALKER_ROUTES.farQuayJetty, row: 1, u: 0.65, speed: -0.052, pingPong: true,  phase: 4.1, charPx: 38.5, laneOffsetV:  0.0, turnPauseSec: 1.05 },
        ];
        const w3dMap = new Map();
        if (this.l3WalkPaths3d && Array.isArray(this.l3WalkPaths3d.walkers)) {
          for (const entry of this.l3WalkPaths3d.walkers) {
            if (entry && entry.id) w3dMap.set(entry.id, entry);
          }
        }
        for (const d of l3WalkerDefs) {
          const m3 = w3dMap.get(d.id3d);
          if (m3 && typeof m3.laneOffsetV === 'number') d.laneOffsetV3d = m3.laneOffsetV;
          spawnNativeActor(this.l3WalkerBackLayer, this._l3Walkers, d, this.texWalkers, this.walkersMeta, true);
        }

        // 9 L2 Miniature Walkers (~13-16.5px) on L2 bridge & harbor (gated on river Stage 2!)
        const l2WalkerDefs = [
          { routeKey: 'bridge',     routeDef: L2_WALKER_ROUTES.bridge,     row: 0, u: 0.24, speed:  0.036, pingPong: false, phase: 0.4, charPx: 15.5, laneOffsetV: -0.0025, carryLantern: true },
          { routeKey: 'bridge',     routeDef: L2_WALKER_ROUTES.bridge,     row: 1, u: 0.56, speed: -0.030, pingPong: false, phase: 2.2, charPx: 16.0, laneOffsetV:  0.0025, carryLantern: false },
          { routeKey: 'bridge',     routeDef: L2_WALKER_ROUTES.bridge,     row: 0, u: 0.82, speed:  0.032, pingPong: false, phase: 4.1, charPx: 16.0, laneOffsetV: -0.0025, carryLantern: false },
          { routeKey: 'fgDock',     routeDef: L2_WALKER_ROUTES.fgDock,     row: 0, u: 0.25, speed:  0.060, pingPong: true,  phase: 1.1, charPx: 16.0, laneOffsetV: -0.0022, carryLantern: true,  turnPauseSec: 0.7 },
          { routeKey: 'fgDock',     routeDef: L2_WALKER_ROUTES.fgDock,     row: 1, u: 0.74, speed: -0.052, pingPong: true,  phase: 3.6, charPx: 15.5, laneOffsetV:  0.0022, carryLantern: false, turnPauseSec: 0.8 },
          { routeKey: 'innerQuay',  routeDef: L2_WALKER_ROUTES.innerQuay,  row: 0, u: 0.25, speed:  0.066, pingPong: true,  phase: 0.8, charPx: 14.2, laneOffsetV: -0.0018, carryLantern: true,  turnPauseSec: 0.7 },
          { routeKey: 'innerQuay',  routeDef: L2_WALKER_ROUTES.innerQuay,  row: 1, u: 0.74, speed: -0.058, pingPong: true,  phase: 2.9, charPx: 14.2, laneOffsetV:  0.0018, carryLantern: false, turnPauseSec: 0.9 },
          { routeKey: 'rightPlaza', routeDef: L2_WALKER_ROUTES.rightPlaza, row: 1, u: 0.28, speed:  0.062, pingPong: true,  phase: 1.7, charPx: 15.0, laneOffsetV: -0.0018, carryLantern: true,  turnPauseSec: 0.8 },
          { routeKey: 'rightPlaza', routeDef: L2_WALKER_ROUTES.rightPlaza, row: 0, u: 0.74, speed: -0.068, pingPong: true,  phase: 4.5, charPx: 14.6, laneOffsetV:  0.0018, carryLantern: false, turnPauseSec: 0.7 },
        ];
        for (const d of l2WalkerDefs) spawnNativeActor(this.l2WalkerLayer, this._l2Walkers, d, this.texWalkers, this.walkersMeta, false);
      }

      // 2C. Phase 3: L3 Foreground Wooden Dock Porters (Native 8-Frame Zero-Optical-Flow, non-overlapping segmented lanes!)
      if (this.texDockPorters && this.dockPortersMeta) {
        const initDockTex = (this._isHd2kActive() && this.texDockPorters2k) ? this.texDockPorters2k : this.texDockPorters;
        const l3DockPorterDefs = [
          // Porter 1: Amphora carrier patrolling left-to-mid dock lane [0.270..0.425] (zero overlap with Sailor 2!)
          { routeKey: 'dockMain',  routeDef: L3_WALKER_ROUTES.dockMain,  row: 0, u: 0.36, speed:  0.115, pingPong: true, phase: 0.3, charPx: 118.0, laneOffsetV: 0.0, turnPauseSec: 1.35 },
          // Sailor 2: Crate sailor patrolling mid-right dock lane [0.482..0.598] (strictly behind Porter 1!)
          { routeKey: 'dockUpper', routeDef: L3_WALKER_ROUTES.dockUpper, row: 1, u: 0.74, speed: -0.105, pingPong: true, phase: 2.9, charPx: 112.0, laneOffsetV: 0.0, turnPauseSec: 1.20 },
        ];
        for (const d of l3DockPorterDefs) {
          spawnNativeActor(this.l3DockPorterLayer, this._l3DockPorters, d, initDockTex, this.dockPortersMeta, true);
        }
      }

      // 2D. Phase 3: L2 Bronze Smelter Live Native Blacksmith & Ore Haulers (gated on industry Stage 2!)
      if (this.texL2Smiths && this.l2SmithsMeta) {
        const l2SmithDefs = [
          // Anvil blacksmith hammering steadily in front of Furnace 1 (emits anvil sparks on strikeFrame!)
          { routeKey: 'smelterAnvil', routeDef: L2_WALKER_ROUTES.smelterAnvil, row: 0, u: 0.5, speed: 0.0, stationary: true, fixedFlipX: 1.0, emitAnvilSparks: true, phase: 0.4, charPx: 15.0, fps: 6.4 },
          // Ore hauler 1 shuttling across open flat dirt courtyard in front of Furnace 2
          { routeKey: 'smelterMid',   routeDef: L2_WALKER_ROUTES.smelterMid,   row: 1, u: 0.35, speed:  0.085, pingPong: true, phase: 1.8, charPx: 14.0, turnPauseSec: 0.85 },
          // Ore hauler 2 shuttling in front of Furnace 3 & ore cart
          { routeKey: 'smelterRight', routeDef: L2_WALKER_ROUTES.smelterRight, row: 1, u: 0.65, speed: -0.082, pingPong: true, phase: 3.7, charPx: 14.5, turnPauseSec: 0.90 },
        ];
        for (const d of l2SmithDefs) {
          spawnNativeActor(this.l2WalkerLayer, this._l2Smiths, d, this.texL2Smiths, this.l2SmithsMeta, false);
        }
      }

      // 3. L2 Stage 2 & Stage 1 Flames & Banners
      const addFlame = (targetLayer, arr, zoneId, u, v, scale, kind, stageGate = 2) => {
        const sp = new PIXI.Sprite(this.texFlame);
        sp.anchor.set(0.5, 0.88);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(u * this.W, v * this.H);
        sp.tint = (kind === 'forge') ? 0xff7020 : 0xff9834;
        sp.alpha = 0;
        targetLayer.addChild(sp);
        arr.push({ zoneId, kind, stageGate, sp, baseX: u * this.W, baseY: v * this.H, scale, phase: Math.random() * 6.28 });
      };

      for (const z of this.zoneOrder) {
        const zfx = z.meta.fx || {};
        for (const fn of (zfx.furnaces || [])) addFlame(this.flameLayer, this._flames, z.id, fn.u, fn.v, 0.36 * (fn.scale || 1), 'forge', 2);
        for (const bz of (zfx.braziers || [])) addFlame(this.flameLayer, this._flames, z.id, bz.u, bz.v, (z.id === 'river' ? 0.26 : 0.24) * (bz.scale || 1), 'brazier', 2);
        if (zfx.beacon) addFlame(this.flameLayer, this._flames, z.id, zfx.beacon.u, zfx.beacon.v, 0.38 * (zfx.beacon.scale || 1), 'beacon', 2);
        for (const bn of (zfx.banners || [])) {
          const frames = (bn.color !== 'gold') ? this.texBannerCrimson : this.texBannerGold;
          const sp = new PIXI.Sprite(frames[0]);
          sp.anchor.set(4 / 28, 22 / 24);
          sp.position.set(bn.u * this.W, bn.v * this.H);
          sp.scale.set((bn.scale || 0.75) * 0.78);
          this.bannerLayer.addChild(sp);
          this._banners.push({ zoneId: z.id, sp, frames, phase: Math.random() * 6.28 });
        }
        // Stage 1 flames (wonder_bronze S1 braziers + center S1 campfire + industry S1 kiln mouth, deduplicated!)
        if (z.stage1 && z.stage1.meta) {
          const { braziers: s1Braziers, furnaces: s1Furnaces } = this._getStage1FireSources(z);
          for (const bz of s1Braziers) addFlame(this.flameLayer, this._stage1Flames, z.id, bz.u, bz.v, 0.22 * (bz.scale || 1), 'brazier', 1);
          for (const fn of s1Furnaces) addFlame(this.flameLayer, this._stage1Flames, z.id, fn.u, fn.v, 0.26 * (fn.scale || 1), 'forge', 1);
        }
      }

      // 4. L3 River Harbor Flames
      for (const bz of ((this.l3Man.fx && this.l3Man.fx.braziers) || [])) {
        addFlame(this.l3FlameLayer, this._l3Flames, null, bz.u, bz.v, 0.44 * (bz.scale || 1), 'brazier', 2);
      }

      // 4B. Populate Pass-1 M3 Reflection Stage with Mirrored L3 Bridge Flames & L3 Walkers/Dock Porters!
      this._setupL3ReflectActorsAndFlames();

      // 5. Distant Soaring Bird Flock (PHYSICALLY SANDWICHED BETWEEN PLANE 1 & PLANE 2!)
      const birdConfigs = [
        { cx: 0.23, cy: 0.145, rx: 0.080, ry: 0.020, speed:  0.14, phase: 0.3, size: 2.3, flapFreq: 5.4 },
        { cx: 0.25, cy: 0.155, rx: 0.075, ry: 0.018, speed:  0.145, phase: 0.7, size: 1.9, flapFreq: 6.0 },
        { cx: 0.27, cy: 0.162, rx: 0.070, ry: 0.017, speed:  0.142, phase: 1.1, size: 1.8, flapFreq: 6.3 },
        { cx: 0.66, cy: 0.138, rx: 0.105, ry: 0.022, speed: -0.125, phase: 2.1, size: 2.1, flapFreq: 5.1 },
        { cx: 0.69, cy: 0.146, rx: 0.098, ry: 0.020, speed: -0.128, phase: 2.5, size: 1.8, flapFreq: 5.7 },
        { cx: 0.72, cy: 0.155, rx: 0.090, ry: 0.019, speed: -0.122, phase: 2.9, size: 2.0, flapFreq: 5.5 },
        { cx: 0.44, cy: 0.125, rx: 0.115, ry: 0.016, speed:  0.115, phase: 4.2, size: 1.7, flapFreq: 6.5 },
        { cx: 0.47, cy: 0.132, rx: 0.110, ry: 0.016, speed:  0.118, phase: 4.6, size: 1.6, flapFreq: 6.2 },
      ];
      for (const bc of birdConfigs) {
        const gfx = new PIXI.Graphics();
        this.birdLayer.addChild(gfx);
        this._birds.push({ gfx, ...bc });
      }
    }

    _setupL3ReflectActorsAndFlames() {
      this._l3ReflFlames = [];
      this._l3ReflActors = [];
      if (this.l3ReflFlameLayer) {
        for (const fl of this._l3Flames) {
          const sp = new PIXI.Sprite(this.texFlame);
          sp.anchor.set(0.5, 0.88);
          sp.blendMode = PIXI.BLEND_MODES.ADD;
          sp.position.set(fl.baseX, fl.baseY);
          sp.tint = 0xffa63c;
          sp.alpha = 0;
          this.l3ReflFlameLayer.addChild(sp);
          this._l3ReflFlames.push(sp);
        }
      }
      if (this.l3ReflActorLayer) {
        const allL3 = [...this._l3Walkers, ...this._l3DockPorters];
        for (const src of allL3) {
          const su = src.uniforms;
          const uniforms = {
            uWalkerAtlas: su.uWalkerAtlas,
            uDepth: su.uDepth,
            uOccluderMask: su.uOccluderMask,
            uAtlasCols: su.uAtlasCols,
            uFrameIdx: 0.0,
            uRowIdx: su.uRowIdx,
            uFlipX: su.uFlipX,
            uScenePos: new Float32Array([0.5, 0.5]),
            uSceneSize: new Float32Array([su.uSceneSize[0], su.uSceneSize[1]]),
            uAnchorUv: new Float32Array([src.ax, src.ay]),
            uUnitDepth: 0.5,
            uClipMode: su.uClipMode,
            uIsStationary: su.uIsStationary,
            uCarryLantern: 0.0,
            uOpacity: 0.0,
            uTime: 0.0,
            uPhase: su.uPhase,
            uLanternPos: new Float32Array([0.278, 0.520]),
            uLanternInt: 0.0,
            uKeyTint: this.l3LitUniforms.uKeyTint,
            uShadowTint: this.l3LitUniforms.uShadowTint,
            uRimColor: this.l3LitUniforms.uRimColor,
            uRimStrength: 0.32,
            uFogColor: this.l3LitUniforms.uFogColor,
            uFogStrength: 0.08,
            uNightFactor: 0.46,
            uRainFactor: 0.0, uStormFactor: 0.0, uSnowFactor: 0.0, uAutumnFactor: 0.0, uRaidFactor: 0.0,
            uLightningFlash: 0.0,
            uFixPolish: 0.0,
          };
          const geo = makeQuadGeo(-src.quadPx * src.ax, -src.quadPx * src.ay, src.quadPx, src.quadPx);
          const mesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, NATIVE_WALKER_FRAG, uniforms));
          this.l3ReflActorLayer.addChild(mesh);
          this._l3ReflActors.push({ src, mesh, uniforms });
        }
      }
    }

    _setupWeatherParticlePool() {
      // Pre-allocated pooled sprites across 3 physical depth layers (Far, Mid, Foreground)
      // Zero per-frame GC allocation & synchronized identically across L2 and L3!
      const autumnTints = [0xb82814, 0xd44618, 0xa21e14, 0xd97a1e, 0xc43816, 0xc8641a];
      const makePool = (count, depthTier) => {
        const arr = [];
        const l2Parent = depthTier === 0 ? this.farWeatherLayer : (depthTier === 1 ? this.midWeatherLayer : this.fgWeatherLayer);
        const l3Parent = depthTier <= 1 ? this.l3WeatherMidLayer : this.l3WeatherFgLayer;
        for (let i = 0; i < count; i++) {
          const spL2 = new PIXI.Sprite(this.texRain);
          spL2.anchor.set(0.5);
          spL2.visible = false;
          l2Parent.addChild(spL2);

          const spL3 = new PIXI.Sprite(this.texRain);
          spL3.anchor.set(0.5);
          spL3.visible = false;
          l3Parent.addChild(spL3);

          arr.push({
            spL2, spL3, depthTier,
            x: Math.random() * (this.W + 180) - 90,
            y: Math.random() * (this.H + 120) - 60,
            seed: Math.random() * 100,
            spdVar: 0.78 + Math.random() * 0.46,
            sizeVar: 0.72 + Math.random() * 0.58,
            leafVariant: i % 3,
            leafTint: autumnTints[i % autumnTints.length],
          });
        }
        return arr;
      };
      // Far (96), Mid (152), Foreground (58) = 306 crisp depth-layered particles complementing GPU rain/snow curtains!
      this._weatherParts = [
        ...makePool(96, 0),
        ...makePool(152, 1),
        ...makePool(58, 2),
      ];
    }

    // =========================================================================
    // G-BUFFER COMPOSITOR (3-STAGE + TRUE 2.7K ALBEDO FBO SUPPORT!)
    // =========================================================================
    _isHd2kActive() {
      return (this.hasHd2k && this.state.resMode === 'hd2k' && !!this.rt.albedo2kA);
    }

    rebuildCompositeBuffers(albedoOnly = false) {
      const r = this.app.renderer;
      const use2k = this._isHd2kActive();
      const wantClean = this._useCleanCutout();

      const copyTo = (srcTex, dstRT) => {
        this.copySprite.texture = srcTex;
        this.copySprite.width = this.W;
        this.copySprite.height = this.H;
        r.render(this.copySprite, { renderTexture: dstRT, clear: true });
      };
      const compositePass = (src, dst, zt, rectNorm, prog, seed, mode) => {
        this.compUniforms.uPrevTex = src;
        this.compUniforms.uZoneTex = zt;
        this.compUniforms.uZoneRect = rectNorm;
        this.compUniforms.uProgress = prog;
        this.compUniforms.uSeed = seed;
        this.compUniforms.uMode = mode;
        r.render(this.compMesh, { renderTexture: dst, clear: true });
        return dst;
      };
      const compositeChannel = (baseTex, rtA, rtB, mode, texKey, isAlbedo) => {
        copyTo(baseTex, rtA);
        let src = rtA, dst = rtB;
        for (const z of this.zoneOrder) {
          // 1. Stage 1 intermediate layer (drawn first!)
          if (z.stage1 && z.s1Progress > 0.001) {
            const zt1 = (isAlbedo && use2k && z.stage1.textures.albedo2k)
              ? z.stage1.textures.albedo2k
              : z.stage1.textures[texKey];
            if (zt1) {
              const out = compositePass(src, dst, zt1, z.stage1.rectNorm, z.s1Progress, z.stage1.seed, mode);
              const tmp = src; src = out; dst = tmp;
            }
          }
          // 2. Stage 2 prosperous layer (drawn on top of Stage 1 during 1->2 transition!)
          if (z.s2Progress > 0.001) {
            let zt2 = z.textures[texKey];
            if (isAlbedo) {
              if (use2k && wantClean && z.textures.albedo2k) zt2 = z.textures.albedo2k;
              else if (use2k && !wantClean && z.id !== 'river' && z.id !== 'industry' && z.textures.albedo2k) zt2 = z.textures.albedo2k;
            }
            if (zt2) {
              const out = compositePass(src, dst, zt2, z.rectNorm, z.s2Progress, z.seed, mode);
              const tmp = src; src = out; dst = tmp;
            }
          }
        }
        return src;
      };

      const baseAlbedo = (use2k && this.texL2Base.albedo2k) ? this.texL2Base.albedo2k : this.texL2Base.albedo;
      const albA = use2k ? this.rt.albedo2kA : this.rt.albedoA;
      const albB = use2k ? this.rt.albedo2kB : this.rt.albedoB;

      this.curRT.albedo = compositeChannel(baseAlbedo, albA, albB, 0, 'albedo', true);
      this.l2LitUniforms.uAlbedo = this.curRT.albedo;

      if (albedoOnly && this._hasFullComposite) {
        this.dirtyComposite = false;
        return;
      }

      this.curRT.normal   = compositeChannel(this.texL2Base.normal,   this.rt.normalA, this.rt.normalB, 1, 'normal',   false);
      this.curRT.emissive = compositeChannel(this.texL2Base.emissive, this.rt.emiA,    this.rt.emiB,    2, 'emissive', false);
      this.curRT.water    = compositeChannel(this.texL2Base.water,    this.rt.waterA,  this.rt.waterB,  3, 'water',    false);
      this.curRT.wind     = compositeChannel(this.texL2Base.wind,     this.rt.windA,   this.rt.windB,   3, 'wind',     false);

      copyTo(this.texL2Base.depth, this.rt.depthA);
      let dSrc = this.rt.depthA, dDst = this.rt.depthB;
      const depthPass = (zt, rectNorm, prog, seed) => {
        this.depthCompUniforms.uPrevDepth = dSrc;
        this.depthCompUniforms.uZoneDepth = zt;
        this.depthCompUniforms.uZoneRect = rectNorm;
        this.depthCompUniforms.uProgress = prog;
        this.depthCompUniforms.uSeed = seed;
        r.render(this.depthCompMesh, { renderTexture: dDst, clear: true });
        const tmp = dSrc; dSrc = dDst; dDst = tmp;
      };
      for (const z of this.zoneOrder) {
        if (z.stage1 && z.s1Progress > 0.001) {
          depthPass(z.stage1.textures.depth, z.stage1.rectNorm, z.s1Progress, z.stage1.seed);
        }
        if (z.s2Progress > 0.001) {
          depthPass(z.textures.depth, z.rectNorm, z.s2Progress, z.seed);
        }
      }
      this.curRT.depth = dSrc;

      this.l2LitUniforms.uDepth = this.curRT.depth;
      this.l2LitUniforms.uNormal = this.curRT.normal;
      this.l2LitUniforms.uEmissive = this.curRT.emissive;
      this.l2LitUniforms.uWaterMask = this.curRT.water;
      this.l2LitUniforms.uWindMask = this.curRT.wind;
      for (const s of this._ships) {
        s.uniforms.uDepth = this.curRT.depth;
        s.wakeUniforms.uDepth = this.curRT.depth;
        s.wakeUniforms.uWaterMask = this.curRT.water;
      }
      for (const c of this._caravans) {
        c.uniforms.uDepth = this.curRT.depth;
        c.uniforms.uWaterMask = this.curRT.water;
      }
      for (const w of this._l2Walkers) {
        w.uniforms.uDepth = this.curRT.depth;
      }
      for (const sm of this._l2Smiths) {
        sm.uniforms.uDepth = this.curRT.depth;
      }
      this._hasFullComposite = true;
      this.dirtyComposite = false;
    }

    // =========================================================================
    // CAMERA, INPUT, SEAMLESS WHEEL L3 DIVE & IDLE BREATHING
    // =========================================================================
    _setupCameraAndInput() {
      const wrap = this.container;
      const fitCamera = () => {
        if (this._destroyed || !this.app || !this.app.screen) return;
        if (typeof this.app.resize === 'function') this.app.resize();
        const vw = this.container.clientWidth || this.app.screen.width;
        const vh = this.container.clientHeight || this.app.screen.height;
        const safeW = this.W - this.safePadX * 2;
        const safeH = this.H - this.safePadY * 2;
        this.state.baseScale = Math.max(vw / safeW, vh / safeH);
        this.applyCameraTransform();
      };
      this._fitCamera = fitCamera;

      let dragging = false, lastX = 0, lastY = 0;
      let downX = 0, downY = 0, downTime = 0, downOnStage = false;
      const onPointerDown = (e) => {
        if (this._destroyed || e.button !== 0) return;
        dragging = true;
        lastX = e.clientX; lastY = e.clientY;
        downX = e.clientX; downY = e.clientY;
        downTime = performance.now();
        downOnStage = true;
        this.state.interacting = true;
        this.state.idleTime = 0;
        this.state.parallaxLocked = null;
        if (this._ceremony.active) this._ceremony.active = false;
        if (this._evoDemo.active) this._evoDemo.active = false;
        wrap.classList.add('dragging');
      };
      const onPointerMove = (e) => {
        if (this._destroyed || !this.app || !this.app.view) return;
        const rect = this.app.view.getBoundingClientRect();
        if (rect.width < 2 || rect.height < 2) return;
        const nx = Math.max(-1, Math.min(1, ((e.clientX - rect.left) / rect.width) * 2 - 1));
        const ny = Math.max(-1, Math.min(1, ((e.clientY - rect.top) / rect.height) * 2 - 1));
        if (this.state.parallaxLocked === null) {
          this.state.parallaxTarget[0] = nx;
          this.state.parallaxTarget[1] = ny;
        }
        if (dragging) {
          this.state.idleTime = 0;
          this.state.panX += e.clientX - lastX;
          this.state.panY += e.clientY - lastY;
          lastX = e.clientX; lastY = e.clientY;
          this.applyCameraTransform();
        } else if (this._isProxyFeatureOn('proxyIdAndPaths') && (e.target === this.app.view || e.target === wrap)) {
          const uv = this._clientToSceneUV(e.clientX, e.clientY);
          if (uv && uv[0] >= 0 && uv[0] <= 1 && uv[1] >= 0 && uv[1] <= 1) {
            const hit = this.pickObjectId(uv[0], uv[1]);
            this.state.lastPick = hit;
            if (this.state.layer === 'L2') {
              const nextHover = (hit.id >= 3) ? hit.id : 0;
              if (nextHover !== this.state.hoverObjId) {
                this.state.hoverObjId = nextHover;
                wrap.style.cursor = nextHover >= 3 ? 'pointer' : '';
              }
            } else {
              wrap.style.cursor = '';
            }
            if (this.onPickChange) this.onPickChange(hit);
          }
        } else {
          wrap.style.cursor = '';
        }
      };
      const onPointerUp = (e) => {
        if (!dragging) return;
        dragging = false;
        this.state.interacting = false;
        wrap.classList.remove('dragging');
        if (downOnStage && this._isProxyFeatureOn('proxyIdAndPaths') && this.state.layer === 'L2') {
          const dist = Math.hypot((e.clientX || 0) - downX, (e.clientY || 0) - downY);
          const dtMs = performance.now() - downTime;
          if (dist < 6 && dtMs < 380) {
            const uv = this._clientToSceneUV(e.clientX, e.clientY);
            if (uv && uv[0] >= 0 && uv[0] <= 1 && uv[1] >= 0 && uv[1] <= 1) {
              const hit = this.pickObjectId(uv[0], uv[1]);
              this.state.lastPick = hit;
              this.state.selectedObjId = (hit.id >= 3) ? hit.id : 0;
              if (this.onPickChange) this.onPickChange(hit);
              this._emitState();
            }
          }
        }
        downOnStage = false;
      };
      const onDblClick = (e) => {
        if (this._destroyed || !this._isProxyFeatureOn('proxyIdAndPaths') || this.state.layer !== 'L2') return;
        const uv = this._clientToSceneUV(e.clientX, e.clientY);
        if (!uv || uv[0] < 0 || uv[0] > 1 || uv[1] < 0 || uv[1] > 1) return;
        const hit = this.pickObjectId(uv[0], uv[1]);
        if (hit && (hit.id === 7 || hit.id === 9)) {
          const rivRec = this.zones.get('river');
          if (rivRec && rivRec.stage < 2) this.setZoneStage('river', 2, { instant: true });
          const diveFocus = [Math.max(0.25, Math.min(0.85, uv[0])), Math.max(0.25, Math.min(0.85, uv[1]))];
          this.enterL3(false, diveFocus);
        }
      };
      const onWheel = (e) => {
        if (this._destroyed || !this.app || !this.app.view) return;
        e.preventDefault();
        this.state.idleTime = 0;
        if (this._ceremony.active) this._ceremony.active = false;
        if (this._evoDemo.active) this._evoDemo.active = false;
        if (this._trans.active) return;

        const rect = this.app.view.getBoundingClientRect();
        const sx = e.clientX - rect.left;
        const sy = e.clientY - rect.top;
        const scOld = this.displayContainer.scale.x || 1;
        const uvx = (sx - this.displayContainer.position.x) / (scOld * this.W);
        const uvy = (sy - this.displayContainer.position.y) / (scOld * this.H);

        const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
        const rawNextZoom = this.state.zoom * factor;

        // Seamless LOD Wheel Dive: L2 zoom > 1.65x over River Harbor (or > 2.45x anywhere) -> 0.55s radial-blur dive to L3!
        // Allows smooth 2.0x detail inspection of upper citadel/smelter walls without accidental L3 jump!
        const overRiverHarbor = (uvx >= 0.24 && uvx <= 0.94 && uvy >= 0.50);
        if (this.state.layer === 'L2' && e.deltaY < 0 && ((overRiverHarbor && rawNextZoom > 1.65) || rawNextZoom > 2.48)) {
          const rivRec = this.zones.get('river');
          if (rivRec && rivRec.stage < 2) this.setZoneStage('river', 2, { instant: true });
          const diveFocus = [Math.max(0.25, Math.min(0.85, uvx)), Math.max(0.25, Math.min(0.85, uvy))];
          this.enterL3(false, diveFocus);
          return;
        }
        // Seamless LOD Wheel Emerge: L3 zoom < 0.90x -> 0.55s radial-blur pull back to L2 Valley!
        if (this.state.layer === 'L3' && e.deltaY > 0 && rawNextZoom < 0.90) {
          this.exitL3(false);
          return;
        }

        // Clamp visual zoom in [1.0, 2.45] for crisp 2.7K macro inspection with zero overscan gutter exposure!
        const nextZoom = Math.max(1.0, Math.min(2.45, rawNextZoom));
        this.state.zoom = nextZoom;
        const sc = this.state.baseScale * this.state.zoom;
        const vw = this.container.clientWidth || this.app.screen.width;
        const vh = this.container.clientHeight || this.app.screen.height;
        this.state.panX = sx - uvx * this.W * sc - (vw - this.W * sc) * 0.5;
        this.state.panY = sy - uvy * this.H * sc - (vh - this.H * sc) * 0.5;
        this.applyCameraTransform();
      };
      const onKeyDown = (e) => {
        if (e.key === 'Escape' && this.state.layer === 'L3') {
          this.exitL3(false);
        }
      };

      wrap.addEventListener('pointerdown', onPointerDown);
      wrap.addEventListener('dblclick', onDblClick);
      window.addEventListener('pointermove', onPointerMove);
      window.addEventListener('pointerup', onPointerUp);
      wrap.addEventListener('wheel', onWheel, { passive: false });
      window.addEventListener('resize', fitCamera);
      window.addEventListener('keydown', onKeyDown);

      this._cleanupListeners = () => {
        wrap.removeEventListener('pointerdown', onPointerDown);
        wrap.removeEventListener('dblclick', onDblClick);
        window.removeEventListener('pointermove', onPointerMove);
        window.removeEventListener('pointerup', onPointerUp);
        wrap.removeEventListener('wheel', onWheel);
        window.removeEventListener('resize', fitCamera);
        window.removeEventListener('keydown', onKeyDown);
      };
      fitCamera();
    }

    _clientToSceneUV(clientX, clientY) {
      if (!this.app || !this.app.view || !this.displayContainer) return null;
      const rect = this.app.view.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) return null;
      const sx = clientX - rect.left;
      const sy = clientY - rect.top;
      const sc = this.displayContainer.scale.x || 1;
      let sceneX = (sx - this.displayContainer.position.x) / sc;
      let sceneY = (sy - this.displayContainer.position.y) / sc;
      if (this.state.layer === 'L2' && this.plane2Container) {
        sceneX -= this.plane2Container.position.x;
        sceneY -= this.plane2Container.position.y;
      } else if (this.state.layer === 'L3' && this.l3Plane2) {
        sceneX -= this.l3Plane2.position.x;
        sceneY -= this.l3Plane2.position.y;
      }
      return [sceneX / this.W, sceneY / this.H];
    }

    setCameraZoom(zoom = 2.0, focusUV = [0.5, 0.5]) {
      this._ceremony.active = false;
      this._evoDemo.active = false;
      const z = Math.max(1.0, Math.min(2.6, Number(zoom) || 1.0));
      const fu = Math.max(0.05, Math.min(0.95, focusUV ? Number(focusUV[0]) : 0.5));
      const fv = Math.max(0.05, Math.min(0.95, focusUV ? Number(focusUV[1]) : 0.5));
      this.state.zoom = z;
      const sc = this.state.baseScale * z;
      this.state.panX = (0.5 - fu) * this.W * sc;
      this.state.panY = (0.5 - fv) * this.H * sc;
      this.applyCameraTransform();
    }

    applyCameraTransform() {
      if (this._destroyed || !this.app || !this.app.screen) return;
      const vw = this.container.clientWidth || this.app.screen.width;
      const vh = this.container.clientHeight || this.app.screen.height;
      const sc = this.state.baseScale * this.state.zoom;
      const drawW = this.W * sc;
      const drawH = this.H * sc;
      const safeDrawW = (this.W - this.safePadX * 2) * sc;
      const safeDrawH = (this.H - this.safePadY * 2) * sc;
      const maxPanX = Math.max(0, (safeDrawW - vw) * 0.5);
      const maxPanY = Math.max(0, (safeDrawH - vh) * 0.5);
      this.state.panX = Math.max(-maxPanX, Math.min(maxPanX, this.state.panX));
      this.state.panY = Math.max(-maxPanY, Math.min(maxPanY, this.state.panY));
      this.displayContainer.scale.set(sc);
      this.displayContainer.position.set(
        (vw - drawW) * 0.5 + this.state.panX,
        (vh - drawH) * 0.5 + this.state.panY
      );
      this._emitState();
    }

    // =========================================================================
    // PUBLIC CONTROLS & CHOREOGRAPHY API
    // =========================================================================
    _emitState() {
      if (this.onStateChange) this.onStateChange(this.getState());
    }

    _isProxyFeatureOn(flagName) {
      if (this.state.mode === 'baseline') return false;
      return !!(this.state.proxyFlags && this.state.proxyFlags[flagName]);
    }

    _recomputeProxyMode() {
      const vals = Object.values(this.state.proxyFlags);
      if (vals.every(Boolean)) this.state.proxyMode = 'enhanced';
      else if (vals.every((v) => !v)) this.state.proxyMode = 'original';
      else this.state.proxyMode = 'custom';
    }

    setProxyMode(mode) {
      const enableAll = (mode !== 'original');
      for (const k of Object.keys(this.state.proxyFlags)) {
        this.state.proxyFlags[k] = enableAll;
      }
      this.state.proxyMode = enableAll ? 'enhanced' : 'original';
      if (!enableAll) {
        this.state.hoverObjId = 0;
        this.state.selectedObjId = 0;
        if (this.container) this.container.style.cursor = '';
      }
      this._syncCleanPlateMode(true);
      this._emitState();
    }

    setProxyFlag(key, value) {
      if (!(key in this.state.proxyFlags)) return;
      this.state.proxyFlags[key] = !!value;
      this._recomputeProxyMode();
      if (!this.state.proxyFlags.proxyIdAndPaths) {
        this.state.hoverObjId = 0;
        this.state.selectedObjId = 0;
        if (this.container) this.container.style.cursor = '';
      }
      this._syncCleanPlateMode(true);
      this._emitState();
    }

    setProxyFlags(obj) {
      if (!obj || typeof obj !== 'object') return;
      for (const [k, v] of Object.entries(obj)) {
        if (k in this.state.proxyFlags) this.state.proxyFlags[k] = !!v;
      }
      this._recomputeProxyMode();
      if (!this.state.proxyFlags.proxyIdAndPaths) {
        this.state.hoverObjId = 0;
        this.state.selectedObjId = 0;
      }
      this._syncCleanPlateMode(true);
      this._emitState();
    }

    setHoverObjId(id) {
      const n = Math.max(0, Math.min(255, Math.round(Number(id) || 0)));
      this.state.hoverObjId = n;
      this._emitState();
    }

    setPrefilterRad(rad) {
      const r = Number(rad);
      if (!isFinite(r)) return;
      this._prefilterRad = Math.max(0.0, Math.min(2.0, r));
      if (this.postUniforms) this.postUniforms.uPrefilterRad = this._prefilterRad;
      this._emitState();
    }

    pickObjectId(u, v, layerOverride) {
      const layer = layerOverride || this.state.layer;
      const buf = (layer === 'L3') ? (this._idBuffers && this._idBuffers.l3) : (this._idBuffers && this._idBuffers.l2);
      const table = (layer === 'L3') ? L3_OBJECT_ID_INFO : L2_OBJECT_ID_INFO;
      if (!buf || !buf.data) {
        return { id: 0, zoneId: null, label: '未加载', layer };
      }
      const cu = Math.max(0, Math.min(1, Number(u) || 0));
      const cv = Math.max(0, Math.min(1, Number(v) || 0));
      const px = Math.max(0, Math.min(buf.width - 1, Math.floor(cu * buf.width)));
      const py = Math.max(0, Math.min(buf.height - 1, Math.floor(cv * buf.height)));
      const id = buf.data[(py * buf.width + px) * 4];
      const info = table[id] || { zoneId: null, label: `对象 #${id}` };
      return { id, zoneId: info.zoneId, label: info.label, layer };
    }

    getL3ActorAudit() {
      const want3dPaths = this._isProxyFeatureOn('proxyIdAndPaths') && !!(this.l3WalkPaths3d && this.l3WalkPaths3d.routes);
      const scDisp = this.displayContainer ? (this.displayContainer.scale.x || 1) : 1;
      const dispX = this.displayContainer ? this.displayContainer.position.x : 0;
      const dispY = this.displayContainer ? this.displayContainer.position.y : 0;
      const p2x = this.l3Plane2 ? this.l3Plane2.position.x : 0;
      const p2y = this.l3Plane2 ? this.l3Plane2.position.y : 0;
      const all = [...this._l3Walkers, ...this._l3DockPorters];
      return all.map((w, index) => {
        const route3d = (want3dPaths && w.routeKey) ? this.l3WalkPaths3d.routes[w.routeKey] : null;
        const use3dPath = !!(route3d && Array.isArray(route3d.pts) && route3d.pts.length >= 2);
        if (w._audit && w._audit.using3dPath === use3dPath && Math.abs((w._audit.routeU ?? -1) - w.u) < 1e-6) {
          return { index, ...w._audit };
        }
        const activeRouteDef = use3dPath ? route3d : w.routeDef;
        const pos = sampleRoute(activeRouteDef.pts, w.u);
        const sc = (use3dPath && pos.heightPx > 0) ? (pos.heightPx / w.charPx) : (pos.scale || 1.0);
        const laneOff = (use3dPath && w.laneOffsetV3d !== undefined) ? w.laneOffsetV3d : (w.laneOffsetV || 0);
        const vPos = pos.v + laneOff;
        const sceneX = pos.u * this.W;
        const sceneY = vPos * this.H;
        return {
          route: w.routeKey || 'unknown',
          index,
          u: pos.u,
          v: vPos,
          routeU: w.u,
          sceneX,
          sceneY,
          screenX: (sceneX + p2x) * scDisp + dispX,
          screenY: (sceneY + p2y) * scDisp + dispY,
          visibleHeightPx: w.charPx * sc,
          physHeightM: pos.physHeightM !== undefined ? pos.physHeightM : null,
          camDistM: pos.camDistM !== undefined ? pos.camDistM : null,
          frameIdx: w.uniforms ? w.uniforms.uFrameIdx : 0,
          isPaused: !!(w.pauseTimer && w.pauseTimer > 0),
          parapetVisibleFrac: pos.parapetVisibleFrac !== undefined ? pos.parapetVisibleFrac : null,
          using3dPath: use3dPath,
        };
      });
    }

    getLanternState() {
      const pm = this.propsMeta && this.propsMeta.lantern;
      const baseDeg = (pm && pm.motion && pm.motion.swayAmpDeg) || 5.5;
      const effStorm = (this.state.mode === 'baseline') ? 0 : (this.wWeights.storm || 0);
      const swayAmpDeg = lerp(baseDeg, baseDeg * 1.65, effStorm);
      const swingAmpRad = swayAmpDeg * Math.PI / 180;
      const rotRad = this.l3LanternMesh ? this.l3LanternMesh.rotation : 0;
      const pivotScenePx = (pm && pm.pivotScenePx) ? [...pm.pivotScenePx] : [374.2, 360.5];
      return { swingAmpRad, rotRad, pivotScenePx, swayAmpDeg };
    }

    getShadowState() {
      const enabled = this._isProxyFeatureOn('shadows3d') && !!(this.texProxy && this.texProxy.l2ShadowsAM && this.texProxy.l2ShadowsPM);
      const sw = evalShadowWeights(this.state.hour);
      return {
        enabled,
        hour: this.state.hour,
        activeChannels: enabled ? sw.activeChannels : 0,
        weightsAM: sw.weightsAM,
        weightsPM: sw.weightsPM,
      };
    }

    getReflectStats() {
      const enabled = this._isProxyFeatureOn('m3WaterRefl') && !!(this.rt && this.rt.l3ReflectRT);
      const rtW = (this.rt && this.rt.l3ReflectRT) ? this.rt.l3ReflectRT.width : 0;
      const rtH = (this.rt && this.rt.l3ReflectRT) ? this.rt.l3ReflectRT.height : 0;
      return {
        enabled,
        rtWidth: rtW,
        rtHeight: rtH,
        rtBytesMB: Number(((rtW * rtH * 4) / (1024 * 1024)).toFixed(2)),
        using3dWaterMask: enabled && !!(this.texProxy && this.texProxy.l3WaterMask3d),
      };
    }

    setSimTime(sec) {
      const target = Math.max(0, Number(sec) || 0);
      this.elapsed = 0;
      const resetActorList = (list) => {
        for (const w of list) {
          if (w.u0 !== undefined) w.u = w.u0;
          if (w.speed0 !== undefined) w.speed = w.speed0;
          w.pauseTimer = 0;
          w.lastFrameIdx = -1;
        }
      };
      resetActorList(this._l3Walkers);
      resetActorList(this._l3DockPorters);
      resetActorList(this._l2Walkers);
      resetActorList(this._l2Smiths);
      for (const c of this._caravans) {
        if (c.u0 !== undefined) c.u = c.u0;
        if (c.speed0 !== undefined) c.speed = c.speed0;
      }
      for (const s of this._ships) {
        if (s.u0 !== undefined) s.u = s.u0;
      }
      const prevFreeze = this._diffFreeze;
      this._diffFreeze = false;
      const stepDt = 0.05;
      let rem = target;
      while (rem > stepDt + 1e-6) {
        this.step(stepDt, true);
        rem -= stepDt;
      }
      this.step(rem, false);
      this._diffFreeze = prevFreeze;
      if (prevFreeze) this._frozenBgTime = this.elapsed;
      if (this.app) this.app.render();
    }

    getState() {
      let activeTickers = 0;
      const appTicker = (this.app && this.app.ticker) || null;
      if (appTicker && appTicker.started && !this._destroyed) activeTickers++;
      if (window.PIXI && PIXI.Ticker) {
        if (PIXI.Ticker.system && PIXI.Ticker.system.started && PIXI.Ticker.system !== appTicker) activeTickers++;
        if (PIXI.Ticker.shared && PIXI.Ticker.shared.started && PIXI.Ticker.shared !== appTicker) activeTickers++;
      }
      const zoneStages = {};
      for (const z of this.zoneOrder) zoneStages[z.id] = z.stage;
      const is2k = this._isHd2kActive();
      const tp = this.texProxy || {};
      return {
        mode: this.state.mode,
        proxyMode: this.state.proxyMode,
        proxyFlags: { ...this.state.proxyFlags },
        hoverObjId: this.state.hoverObjId,
        selectedObjId: this.state.selectedObjId,
        prefilterRad: this._prefilterRad,
        proxyAssetsLoaded: {
          l2ObjectId: !!tp.l2ObjectId,
          l2ShadowsAM: !!tp.l2ShadowsAM,
          l2ShadowsPM: !!tp.l2ShadowsPM,
          l2ProxyMeta: !!this.l2ProxyMeta,
          l3WaterMask3d: !!tp.l3WaterMask3d,
          l3ObjectId: !!tp.l3ObjectId,
          l3Occluder3d: !!tp.l3Occluder3d,
          l3WalkPaths3d: !!this.l3WalkPaths3d,
          l3ProxyMeta: !!this.l3ProxyMeta,
        },
        resMode: is2k ? 'hd2k' : 'sd756',
        renderResolution: is2k ? [this.W * 2, this.H * 2] : [this.W, this.H],
        propAnimMode: this.state.propAnimMode,
        layer: this.state.layer,
        weather: this.state.weather,
        hour: this.state.hour,
        event: this.state.event,
        zoom: this.state.zoom,
        flags: { ...this.state.flags },
        parallax: [...this.state.parallaxCur],
        zoneStages,
        unlockedZones: this.zoneOrder.filter((z) => z.stage > 0).map((z) => z.id),
        ceremonyActive: this._ceremony.active,
        evolutionActive: this._evoDemo.active,
        transitioning: this._trans.active,
        enableL3Actors: this.enableL3Actors,
        activeTickers,
        lightningFlash: this._lightningFlash,
        lanternCount: this._lanterns.length,
        smokeCount: this._smokePuffs.length,
        visibleSparks: this._sparks.filter((p) => p.sp && p.sp.visible).length,
        l3WalkerCount: this._l3Walkers.length,
        l3DockPorterCount: this._l3DockPorters.length,
        l2WalkerCount: this._l2Walkers.length,
        l2SmithCount: this._l2Smiths.length,
        lockedAnimPhase: this._lockedAnimPhase,
        diffFreeze: this._diffFreeze,
      };
    }

    _useCleanCutout() {
      return (this.state.mode !== 'baseline' && this.state.propAnimMode === 'cutout' && !!this.texProps);
    }

    _syncCleanPlateMode(force = false) {
      const wantClean = this._useCleanCutout();
      const want2k = this._isHd2kActive();
      // Keep clean 0-hole 3D water mask bound whenever ANY L3 3D proxy feature (Switch 2 or Switch 3) is active,
      // while proxyMode === 'original' (all 4 OFF) uses legacy d250732 water_mask.webp 1:1!
      const want3dWaterMask = (this._isProxyFeatureOn('m3WaterRefl') || this._isProxyFeatureOn('proxyIdAndPaths'))
        && !!(this.texProxy && this.texProxy.l3WaterMask3d);
      const want3dOcc = this._isProxyFeatureOn('proxyIdAndPaths') && !!(this.texProxy && this.texProxy.l3Occluder3d);
      if (
        !force &&
        this._activeCleanPlate === wantClean &&
        this._activeResMode === want2k &&
        this._activeM3Water === want3dWaterMask &&
        this._active3dOcc === want3dOcc
      ) return;
      const cleanOrResChanged = (this._activeCleanPlate !== wantClean || this._activeResMode !== want2k);
      this._activeCleanPlate = wantClean;
      this._activeResMode = want2k;
      this._activeM3Water = want3dWaterMask;
      this._active3dOcc = want3dOcc;

      // 1. Swap L2 river & industry Stage 2 SD albedos between people-erased clean plates and original painted statues
      if (force || cleanOrResChanged) {
        for (const zId of ['river', 'industry']) {
          const zRec = this.zones.get(zId);
          if (zRec && zRec.textures.albedoClean && zRec.textures.albedoOriginal) {
            const nextTex = wantClean ? zRec.textures.albedoClean : zRec.textures.albedoOriginal;
            zRec.textures.albedo = nextTex;
          }
        }
        if (cleanOrResChanged) this.dirtyComposite = true;
      }

      // 2. Swap L3 river background G-buffers (2.7K vs 756p + clean plate vs legacy UV + 0-hole 3D water mask!)
      if (this.l3LitUniforms) {
        const src = wantClean ? this.texL3Clean : this.texL3Base;
        this.l3LitUniforms.uAlbedo = (wantClean && want2k && src.albedo2k) ? src.albedo2k : src.albedo;
        this.l3LitUniforms.uDepth = src.depth;
        this.l3LitUniforms.uNormal = src.normal;
        this.l3LitUniforms.uEmissive = src.emissive;
        this.l3LitUniforms.uWaterMask = want3dWaterMask ? this.texProxy.l3WaterMask3d : src.water;
        this.l3LitUniforms.uWindMask = src.wind;
        this.l3LitUniforms.uMotionCount = wantClean ? 0 : (this._l3LegacyMotionCount || 0);
      }

      // 3. Swap L3 independent cutout props & 2K dock porters atlas between 2.7K neural SR and 756p originals!
      if (this.texProps) {
        const shipTex = (want2k && this.texProps.ship2k) ? this.texProps.ship2k : this.texProps.ship;
        const dockTex = (want2k && this.texProps.dockOcc2k) ? this.texProps.dockOcc2k : this.texProps.dockOcc;
        const lantTex = (want2k && this.texProps.lantern2k) ? this.texProps.lantern2k : this.texProps.lantern;
        if (this.l3ShipWaterUniforms) {
          this.l3ShipWaterUniforms.uShipTex = shipTex;
          this.l3ShipWaterUniforms.uDockOccTex = dockTex;
          this.l3ShipWaterUniforms.uWaterMask = want3dWaterMask ? this.texProxy.l3WaterMask3d : this.texL3Clean.water;
          this.l3ShipWaterUniforms.uUse3dWaterGuard = want3dWaterMask ? 1.0 : 0.0;
        }
        if (this.l3ShipPropUniforms) {
          this.l3ShipPropUniforms.uShipTex = shipTex;
          this.l3ShipPropUniforms.uDockOccTex = dockTex;
        }
        if (this.l3LanternPropUniforms) {
          this.l3LanternPropUniforms.uLanternTex = lantTex;
        }
      }
      if (this.l3WaterReflUniforms) {
        this.l3WaterReflUniforms.uWaterMask3d = want3dWaterMask
          ? this.texProxy.l3WaterMask3d
          : this.texL3Clean.water;
        if (this.texProps) {
          this.l3WaterReflUniforms.uDockOccTex = (want2k && this.texProps.dockOcc2k) ? this.texProps.dockOcc2k : this.texProps.dockOcc;
        }
      }
      const l3OccTex = want3dOcc ? this.texProxy.l3Occluder3d : (this.texL3Clean.occluderMasks || PIXI.Texture.EMPTY);
      for (const w of this._l3Walkers) {
        if (w.uniforms) w.uniforms.uOccluderMask = l3OccTex;
      }
      if (this._l3DockPorters && this._l3DockPorters.length && this.texDockPorters) {
        const dpTex = (want2k && this.texDockPorters2k) ? this.texDockPorters2k : this.texDockPorters;
        for (const w of this._l3DockPorters) {
          if (w.uniforms) {
            w.uniforms.uWalkerAtlas = dpTex;
            w.uniforms.uOccluderMask = l3OccTex;
          }
        }
      }

      if (this.l3ShipWaterLayer) this.l3ShipWaterLayer.visible = wantClean;
      if (this.l3WalkerBackLayer) this.l3WalkerBackLayer.visible = wantClean;
      if (this.l3PropsLayer) this.l3PropsLayer.visible = wantClean;
      if (this.l3DockPorterLayer) this.l3DockPorterLayer.visible = wantClean;
      if (this.l2WalkerLayer) this.l2WalkerLayer.visible = wantClean;
    }

    setMode(mode) {
      this.state.mode = (mode === 'baseline') ? 'baseline' : 'cinema';
      this._syncCleanPlateMode(false);
      this._emitState();
    }

    setResMode(mode) {
      const next = (mode === 'sd756' || !this.hasHd2k) ? 'sd756' : 'hd2k';
      if (this.state.resMode === next) return;
      this.state.resMode = next;
      this._syncCleanPlateMode(true);
      this.rebuildCompositeBuffers(true);
      this._emitState();
    }

    setPropAnimMode(mode) {
      this.state.propAnimMode = (mode === 'legacy_uv') ? 'legacy_uv' : 'cutout';
      this._syncCleanPlateMode(false);
      this._emitState();
    }

    setAnimPhase(rad) {
      if (rad === null || rad === undefined || !isFinite(Number(rad))) {
        this._lockedAnimPhase = null;
      } else {
        this._lockedAnimPhase = Number(rad);
      }
      this._emitState();
    }

    clearAnimPhase() {
      this._lockedAnimPhase = null;
      this._emitState();
    }

    setDiffFreeze(frozen) {
      const next = !!frozen;
      if (next && !this._diffFreeze) {
        this._frozenBgTime = this.elapsed;
      }
      this._diffFreeze = next;
      this._emitState();
    }

    setWeather(weather, instant = false) {
      if (!WEATHERS.includes(weather)) return;
      this.state.weather = weather;
      if (instant) {
        for (const k of WEATHERS) this.wWeights[k] = (k === weather) ? 1.0 : 0.0;
        if (weather === 'storm') {
          this._lightningTimer = 2.4;
        } else {
          this._lightningFlash = 0;
        }
      }
      this._emitState();
    }

    setHour(h) {
      const n = Number(h);
      if (!isFinite(n)) return;
      this.state.hour = Math.max(4.5, Math.min(23.8, n));
      this._emitState();
    }

    setFlag(key, value) {
      if (key in this.state.flags) {
        this.state.flags[key] = !!value;
        this._emitState();
      }
    }

    _clearRaidSmoke() {
      for (let i = this._smokePuffs.length - 1; i >= 0; i--) {
        if (this._smokePuffs[i].isRaid) {
          this.smokeLayer.removeChild(this._smokePuffs[i].sp);
          this._smokePuffs[i].sp.destroy();
          this._smokePuffs.splice(i, 1);
        }
      }
    }

    _getRaidOrigins() {
      const riverRec = this.zones.get('river');
      const cenRec = this.zones.get('center');
      const origins = [];
      // Emit from REAL burning sanctuary braziers & riverside watchtower:
      //   LEFT sanctuary brazier (0.432, 0.172, driftX=-0.68 -> drifts UP-LEFT away from central Sun Ziggurat golden dome!)
      //   RIGHT sanctuary brazier (0.534, 0.168, driftX=+1.05 -> drifts UP-RIGHT away from dome!)
      //   RIVERSIDE watchtower beacon (0.812, 0.398, driftX=+1.05)!
      if (riverRec && riverRec.s2Progress > 0.35) {
        origins.push({ u: 0.812, v: 0.398, scale: 1.15, driftX: 1.05, zoneId: 'river', stageGate: 2, maxLife: 6.0 });
      }
      if (cenRec && cenRec.s2Progress > 0.35) {
        origins.push({ u: 0.432, v: 0.172, scale: 1.00, driftX: -0.68, zoneId: 'center', stageGate: 2, maxLife: 5.2 });
        origins.push({ u: 0.534, v: 0.168, scale: 1.06, driftX: 1.05, zoneId: 'center', stageGate: 2, maxLife: 5.8 });
      } else if (cenRec && cenRec.s1Progress > 0.35) {
        origins.push({ u: 0.620, v: 0.236, scale: 0.85, driftX: 0.85, zoneId: 'center', stageGate: 1, maxLife: 5.0 });
      }
      return origins;
    }

    _seedRaidSmoke() {
      this._clearRaidSmoke();
      // Immediately suppress any pre-existing pale grey normal watchtower beacon puffs during Raid!
      for (let i = this._smokePuffs.length - 1; i >= 0; i--) {
        if (this._smokePuffs[i].isNormalBeacon) {
          this.smokeLayer.removeChild(this._smokePuffs[i].sp);
          this._smokePuffs[i].sp.destroy();
          this._smokePuffs.splice(i, 1);
        }
      }
      const origins = this._getRaidOrigins();
      for (const ro of origins) {
        for (let k = 0; k < 28; k++) {
          const ageFrac = (k + Math.random() * 0.6) / 28;
          this._spawnSmokePuff(this.smokeLayer, this._smokePuffs, ro, {
            zoneId: ro.zoneId, stageGate: ro.stageGate || 2, isRaid: true, scale: 0.82, riseSpeed: 26.0, maxLife: ro.maxLife || 5.8,
            expand: 5.4, maxAlpha: 0.66, curlAmp: 15.0, spreadPx: 4, underglow: true,
          });
          const p = this._smokePuffs[this._smokePuffs.length - 1];
          const age = ageFrac * p.maxLife * 0.86;
          p.life = age;
          const t = age / p.maxLife;
          p.sp.x += p.vx * (1.0 + t * 0.9) * age;
          p.sp.y += p.vy * (1.0 - t * 0.14) * age;
        }
      }
    }

    setEvent(ev, opts = {}) {
      const next = (ev === 'raid' || ev === 'festival') ? ev : 'none';
      this.state.event = next;
      if (opts.instant) {
        this.raidWeight = next === 'raid' ? 1.0 : 0.0;
        this.festivalWeight = next === 'festival' ? 1.0 : 0.0;
      }
      if (next === 'festival' && this.state.hour > 8.0 && this.state.hour < 16.8 && !opts.keepHour) {
        this.state.hour = 20.6;
      }
      if (next === 'festival' && opts.instant) {
        this._clearRaidSmoke();
        this._seedFestivalLanterns(36);
      }
      if (next === 'raid' && opts.instant) {
        this._clearLanterns();
        this._seedRaidSmoke();
      }
      if (next === 'none' && opts.instant) {
        this._clearLanterns();
        this._clearRaidSmoke();
      }
      this._emitState();
    }

    triggerLightning(strength = 1.0, boltX = 0.56) {
      this._lightningAge = 0.0;
      this._lightningFlash = strength;
      this._boltX = boltX;
      this._boltSeed = 1.3 + Math.random() * 17.0;
      this._lightningTimer = 4.8 + Math.random() * 3.0;
    }

    setParallax(nx, ny, instant = false) {
      const cx = Math.max(-1, Math.min(1, Number(nx) || 0));
      const cy = Math.max(-1, Math.min(1, Number(ny) || 0));
      this.state.parallaxLocked = [cx, cy];
      this.state.parallaxTarget = [cx, cy];
      if (instant) {
        this.state.parallaxCur = [cx, cy];
      }
    }

    releaseParallax() {
      this.state.parallaxLocked = null;
      this.state.parallaxTarget = [0, 0];
    }

    resetCamera() {
      this._ceremony.active = false;
      this._evoDemo.active = false;
      this.state.zoom = 1.0;
      this.state.panX = 0;
      this.state.panY = 0;
      this.state.parallaxLocked = null;
      this.state.parallaxTarget = [0, 0];
      this.applyCameraTransform();
    }

    // Phase 3: Full 3-Stage Construction State Machine (0 = wild, 1 = early foundation, 2 = full bronze!)
    setZoneStage(zoneId, stage, opts = {}) {
      const rec = this.zones.get(zoneId);
      if (!rec) return false;
      const target = Math.max(0, Math.min(2, Math.round(Number(stage) || 0)));

      // Enforce Wonder dependency: wonder_bronze Stage 1 & 2 require center Stage 2!
      if (target > 0 && rec.meta.requiresZone) {
        const req = this.zones.get(rec.meta.requiresZone);
        if (req && req.stage < 2) {
          if (opts.autoDeps === false) return false;
          this.setZoneStage(rec.meta.requiresZone, 2, { instant: !!opts.instant });
        }
      }
      // If center drops below Stage 2, automatically reset wonder_bronze to Stage 0!
      if (zoneId === 'center' && target < 2) {
        const wRec = this.zones.get('wonder_bronze');
        if (wRec && wRec.stage > 0) {
          this.setZoneStage('wonder_bronze', 0, { instant: true });
        }
      }

      const prevStage = rec.stage;
      rec.stage = target;
      rec.unlocked = target > 0;

      const toS1 = (target === 1 && rec.stage1) ? 1.0 : 0.0;
      const toS2 = (target === 2) ? 1.0 : 0.0;

      if (opts.instant || (prevStage === target && !rec.anim)) {
        rec.s1Progress = toS1;
        rec.s2Progress = toS2;
        rec.progress = Math.max(toS1, toS2);
        rec.anim = null;
      } else {
        const isUp = target > prevStage;
        const dur = isUp
          ? (target === 2 ? (rec.meta.revealDuration || 1.2) : ((rec.stage1 && rec.stage1.meta.revealDuration) || 1.2))
          : 0.50;
        let kind = 'direct';
        if (prevStage === 1 && target === 2) kind = 'upgrade_1to2';
        else if (prevStage === 2 && target === 1) kind = 'downgrade_2to1';
        rec.anim = {
          kind,
          fromS1: rec.s1Progress,
          fromS2: rec.s2Progress,
          toS1,
          toS2,
          elapsed: 0,
          duration: dur,
        };
        if (isUp) this._burstUnlockStarfire(rec, target);
      }

      if (opts.instant || target < prevStage) {
        this._pruneInactiveSparks();
      }
      this.dirtyComposite = true;
      this._emitState();
      return true;
    }

    setAllStages(stage, opts = {}) {
      const target = Math.max(0, Math.min(2, Math.round(Number(stage) || 0)));
      const regular = ['quarry', 'farm', 'center', 'industry', 'river'];
      if (target === 0) {
        this.setZoneStage('wonder_bronze', 0, opts);
        for (const id of regular) this.setZoneStage(id, 0, opts);
      } else if (target === 1) {
        this.setZoneStage('wonder_bronze', 0, { instant: true });
        for (const id of regular) this.setZoneStage(id, 1, opts);
      } else {
        for (const id of regular) this.setZoneStage(id, 2, opts);
        this.setZoneStage('wonder_bronze', 2, opts);
      }
      this._pruneInactiveSparks();
      if (opts.instant) this.rebuildCompositeBuffers();
      this._emitState();
      return true;
    }

    _isSparkActive(p) {
      if (!p || !p.zoneId) return true;
      const z = this.zones.get(p.zoneId);
      if (!z) return false;
      const animToS1 = z.anim ? z.anim.toS1 : 0;
      const animToS2 = z.anim ? z.anim.toS2 : 0;
      if (z.progress <= 0.02 && Math.max(animToS1, animToS2) <= 0.02) return false;
      if (p.stageGate === 2 && z.s2Progress <= 0.02 && animToS2 <= 0.02) return false;
      if (p.stageGate === 1 && z.s1Progress <= 0.02 && animToS1 <= 0.02) return false;
      if (p.stageGate === 2 && z.stage !== 2 && animToS2 <= 0.02) return false;
      if (p.stageGate === 1 && z.stage !== 1 && animToS1 <= 0.02) return false;
      if (p.isCenterBrazier) {
        const wRec = this.zones.get('wonder_bronze');
        if (wRec && Math.max(wRec.s1Progress, wRec.s2Progress) > 0.15) return false;
      }
      return true;
    }

    _pruneInactiveSparks() {
      for (let i = this._sparks.length - 1; i >= 0; i--) {
        const p = this._sparks[i];
        if (!this._isSparkActive(p)) {
          if (p.sp) {
            this.sparkLayer.removeChild(p.sp);
            p.sp.destroy();
          }
          this._sparks.splice(i, 1);
        }
      }
    }

    setZoneUnlocked(zoneId, unlocked, opts = {}) {
      return this.setZoneStage(zoneId, unlocked ? 2 : 0, opts);
    }

    playWonderCeremony(fromStage = 0) {
      if (this.state.layer === 'L3') this.exitL3(true);
      this.setMode('cinema');
      this._clearRaidSmoke();
      this._clearLanterns();
      this.state.event = 'none';
      this.raidWeight = 0;
      this.setZoneStage('center', 2, { instant: true });
      this.setZoneStage('wonder_bronze', fromStage === 1 ? 1 : 0, { instant: true });
      this.rebuildCompositeBuffers();
      this.state.zoom = 1.0;
      this.state.panX = 0;
      this.state.panY = 0;
      this.applyCameraTransform();

      this._ceremony = { active: true, elapsed: 0, glow: 0, triggeredReveal: false };
      this._emitState();
    }

    // Phase 3: Full 3-Stage Evolution Demo (Wilderness -> Stage 1 -> Stage 2 -> Wonder S1 Scaffolding -> Wonder S2 Ceremony!)
    playEvolutionDemo() {
      if (this.state.layer === 'L3') this.exitL3(true);
      this.setMode('cinema');
      this._clearRaidSmoke();
      this._clearLanterns();
      this.state.event = 'none';
      this.raidWeight = 0;
      this._ceremony.active = false;
      this.setAllStages(0, { instant: true });
      this.state.zoom = 1.0;
      this.state.panX = 0;
      this.state.panY = 0;
      this.applyCameraTransform();

      this._evoDemo = { active: true, elapsed: 0, stepIdx: 0 };
      this._emitState();
    }

    enterL3(instant = false, focusUV = [0.56, 0.735]) {
      if (this.state.layer === 'L3' && !this._trans.active) return true;
      this._ceremony.active = false;
      this._evoDemo.active = false;
      if (instant) {
        this._trans.active = false;
        this.state.layer = 'L3';
        this.state.zoom = 1.0;
        this.state.panX = 0;
        this.state.panY = 0;
        this.applyCameraTransform();
        this.step(0.016, false);
        this._emitState();
        return true;
      }
      this._trans = {
        active: true, from: 'L2', to: 'L3', elapsed: 0, duration: 0.55, focusUV: focusUV || [0.56, 0.735],
      };
      this._emitState();
      return true;
    }

    exitL3(instant = false) {
      if (this.state.layer === 'L2' && !this._trans.active) return true;
      if (instant) {
        this._trans.active = false;
        this.state.layer = 'L2';
        this.state.zoom = 1.0;
        this.state.panX = 0;
        this.state.panY = 0;
        this.applyCameraTransform();
        this.step(0.016, false);
        this._emitState();
        return true;
      }
      this._trans = {
        active: true, from: 'L3', to: 'L2', elapsed: 0, duration: 0.55, focusUV: [0.56, 0.735],
      };
      this._emitState();
      return true;
    }

    // =========================================================================
    // LIVING FX SPAWNERS (SMOKE, RAID SIGNAL FIRES, FESTIVAL SKY LANTERNS, SPARKS)
    // =========================================================================
    _burstUnlockStarfire(zoneRec, stage = 2) {
      const useS1 = (stage === 1 && zoneRec.stage1);
      const r = useS1 ? zoneRec.stage1.meta.rect : zoneRec.meta.rect;
      const alphaData = useS1 ? zoneRec.stage1.alphaData : zoneRec.alphaData;
      const isWonder = !!zoneRec.meta.isWonder;
      const count = isWonder ? (useS1 ? 160 : 260) : (useS1 ? 80 : 120);
      const palette = [0xfff5cc, 0xffe28c, 0xf8c34c, 0xeb9b2e, 0xd87c24];
      let spawned = 0, tries = 0;
      while (spawned < count && tries < count * 4) {
        tries++;
        const lx = Math.floor(Math.random() * r.w);
        const ly = Math.floor(Math.random() * r.h);
        if (alphaData[(ly * r.w + lx) * 4 + 3] < 40) continue;
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(r.x + lx, r.y + ly);
        const sc = (isWonder ? 0.18 : 0.13) + Math.random() * 0.25;
        sp.scale.set(sc * 0.85, sc * 1.35);
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp,
          zoneId: zoneRec.id,
          stageGate: stage,
          vx: (Math.random() - 0.45) * 28, vy: -24 - Math.random() * 48,
          gravity: 0, life: 0, maxLife: 1.0 + Math.random() * 1.1,
          delay: Math.random() * 0.65, baseScale: sc, maxAlpha: 0.78, wobble: Math.random() * 6.28,
        });
        spawned++;
      }
    }

    _spawnSmokePuff(targetLayer, arr, origin, opts) {
      const tex = this.texSmokeList[Math.floor(Math.random() * this.texSmokeList.length)];
      const sp = new PIXI.Sprite(tex);
      sp.anchor.set(0.5);
      sp.position.set(
        origin.u * this.W + (Math.random() - 0.5) * (opts.spreadPx || 4),
        origin.v * this.H - 2
      );
      const initSc = (0.12 + Math.random() * 0.06) * (origin.scale || 1.0) * (opts.scale || 1.0);
      sp.scale.set(initSc);
      sp.alpha = 0;
      sp.rotation = Math.random() * 6.28;
      targetLayer.addChild(sp);
      const driftX = (origin.driftX !== undefined) ? origin.driftX : ((opts.driftX !== undefined) ? opts.driftX : 0.42);
      arr.push({
        sp,
        zoneId: opts.zoneId || null,
        stageGate: opts.stageGate || 0,
        isRaid: !!opts.isRaid,
        isNormalBeacon: !!opts.isNormalBeacon,
        vx: (11 + Math.random() * 10) * driftX,
        vy: -(opts.riseSpeed || 13.5) * (0.82 + Math.random() * 0.36),
        rotSpeed: (Math.random() - 0.5) * 0.45,
        life: 0,
        maxLife: (opts.maxLife || 5.2) * (0.82 + Math.random() * 0.36),
        initSc,
        endSc: initSc * (opts.expand || 4.0 + Math.random() * 1.4),
        maxAlpha: (opts.maxAlpha || 0.16) * (0.82 + Math.random() * 0.36),
        curlAmp: opts.curlAmp || 8.0,
        underglow: !!opts.underglow,
        phase: Math.random() * 6.28,
      });
    }

    _spawnEmber(targetLayer, arr, u, v, isForge, scaleBoost = 1.0, zoneId = null, stageGate = 0, driftSign = 1, isCenterBrazier = false) {
      const sp = new PIXI.Sprite(this.texSpark);
      sp.anchor.set(0.5);
      sp.blendMode = PIXI.BLEND_MODES.ADD;
      sp.position.set(u * this.W + (Math.random() - 0.5) * 10 * scaleBoost, v * this.H);
      const sc = (isForge ? 0.12 : 0.09) * (0.8 + Math.random() * 0.6) * scaleBoost;
      sp.scale.set(sc * 0.8, sc * 1.2);
      sp.tint = isForge ? 0xff7620 : 0xffc048;
      sp.alpha = 0;
      targetLayer.addChild(sp);
      const ds = driftSign < 0 ? -1 : 1;
      arr.push({
        sp,
        zoneId: zoneId || null,
        stageGate: stageGate || 0,
        isCenterBrazier: !!isCenterBrazier,
        vx: (6 * ds + (Math.random() - (ds < 0 ? 0.65 : 0.35)) * 16) * scaleBoost,
        vy: (-15 - Math.random() * 20) * scaleBoost,
        gravity: 0, life: 0, maxLife: 0.78 + Math.random() * 0.70,
        delay: 0, baseScale: sc, maxAlpha: isForge ? 0.68 : 0.48, wobble: Math.random() * 6.28,
      });
    }

    _spawnJettyRipple(targetLayer, arr, jetty) {
      const sp = new PIXI.Sprite(this.texRipple);
      sp.anchor.set(0.5);
      sp.position.set(jetty.u * this.W + (Math.random() - 0.5) * 5, jetty.v * this.H + (Math.random() - 0.5) * 2);
      const initSc = (0.28 + Math.random() * 0.09) * (jetty.scale || 1.0);
      sp.scale.set(initSc, initSc * 0.35);
      sp.alpha = 0;
      targetLayer.addChild(sp);
      arr.push({ sp, life: 0, maxLife: 2.8 + Math.random() * 0.9, initSc, endSc: initSc * 2.7, maxAlpha: 0.12 });
    }

    _spawnFestivalLantern(preAge = 0) {
      const isFar = Math.random() < 0.42;
      const parent = isFar ? this.farLanternLayer : this.nearLanternLayer;
      const sp = new PIXI.Sprite(this.texLantern);
      sp.anchor.set(0.5);
      sp.blendMode = PIXI.BLEND_MODES.NORMAL;
      // Rise organically from citadel steps & terraces toward the distant mountain night sky
      const startU = isFar ? (0.28 + Math.random() * 0.46) : (0.32 + Math.random() * 0.36);
      const startV = isFar ? (0.24 + Math.random() * 0.10) : (0.30 + Math.random() * 0.14);
      // Capped strictly <= 0.20 (max 0.196) so low-altitude lanterns harmonize delicately with citadel stairs!
      const baseSc = isFar ? (0.095 + Math.random() * 0.065) : (0.128 + Math.random() * 0.068);
      const maxLife = 13.0 + Math.random() * 9.0;
      const life = Math.min(maxLife * 0.85, preAge);
      const vy = -(11.5 + Math.random() * 9.5) * (isFar ? 0.72 : 1.0);
      const vx = (Math.random() - 0.40) * 10.0;
      const phase = Math.random() * 6.28;
      sp.position.set(
        startU * this.W + vx * life + Math.sin(life * 0.8 + phase) * 11,
        startV * this.H + vy * life
      );
      sp.scale.set(baseSc);
      sp.tint = [0xfff8e6, 0xffe8c0, 0xffd89c][Math.floor(Math.random() * 3)];
      parent.addChild(sp);
      this._lanterns.push({ sp, parent, isFar, vx, vy, baseSc, life, maxLife, phase });
    }

    _seedFestivalLanterns(count = 44) {
      this._clearLanterns();
      for (let i = 0; i < count; i++) {
        this._spawnFestivalLantern(Math.random() * 12.5);
      }
    }

    _clearLanterns() {
      for (const l of this._lanterns) {
        l.parent.removeChild(l.sp);
        l.sp.destroy();
      }
      this._lanterns.length = 0;
    }

    // =========================================================================
    // MAIN 60FPS UPDATE & SINGLE-TICKER RENDER LOOP
    // =========================================================================
    step(dtSec, skipRender) {
      if (this._destroyed) return;
      const dtSim = this._diffFreeze ? 0.0 : dtSec;
      this.elapsed += dtSim;
      const bgTime = this._diffFreeze ? this._frozenBgTime : this.elapsed;

      this._syncCleanPlateMode(false);
      const useClean = this._useCleanCutout();

      // 1. Smooth weather & event weight interpolation
      const wLerp = Math.min(1, dtSec * 2.8);
      for (const k of WEATHERS) {
        this.wWeights[k] = lerp(this.wWeights[k], (this.state.weather === k ? 1.0 : 0.0), wLerp);
      }
      this.raidWeight = lerp(this.raidWeight, this.state.event === 'raid' ? 1.0 : 0.0, Math.min(1, dtSec * 2.5));
      this.festivalWeight = lerp(this.festivalWeight, this.state.event === 'festival' ? 1.0 : 0.0, Math.min(1, dtSec * 2.5));

      const wRain = this.wWeights.rain;
      const wStorm = this.wWeights.storm;
      const wSnow = this.wWeights.snow;
      const wAutumn = this.wWeights.autumn;
      const wClear = this.wWeights.clear;
      const isBaseline = (this.state.mode === 'baseline');

      // 2. Storm Lightning State Machine (real 0.18s double-flicker strike!)
      if (!isBaseline && !this._diffFreeze && wStorm > 0.35) {
        this._lightningTimer -= dtSim;
        if (this._lightningTimer <= 0) {
          this.triggerLightning(1.0, 0.22 + Math.random() * 0.56);
        }
      }
      if (!this._diffFreeze) {
        if (this._lightningAge < 0.32) {
          this._lightningAge += dtSim;
          // Crisp 0.18s dramatic double-peak lightning envelope
          const t = this._lightningAge;
          const p1 = Math.exp(-Math.pow((t - 0.03) / 0.035, 2.0));
          const p2 = Math.exp(-Math.pow((t - 0.12) / 0.045, 2.0)) * 0.78;
          this._lightningFlash = Math.max(0, Math.min(1.15, p1 + p2));
        } else {
          this._lightningFlash = Math.max(0, this._lightningFlash - dtSim * 9.0);
        }
      }
      const lFlash = isBaseline ? 0.0 : this._lightningFlash;

      // 3. Advance L2 3-Stage Zone Construction Animations (Stage 0 <-> 1 <-> 2!)
      for (const z of this.zoneOrder) {
        if (!z.anim) continue;
        z.anim.elapsed += dtSim;
        const raw = Math.min(1, z.anim.elapsed / Math.max(0.001, z.anim.duration));
        const smooth = raw * raw * (3 - 2 * raw);
        if (z.anim.kind === 'upgrade_1to2') {
          // Hold Stage 1 underneath while Stage 2 sweeps in, then cleanly fade Stage 1 out
          z.s1Progress = lerp(z.anim.fromS1, 0.0, smoothstepJS(0.62, 1.0, raw));
          z.s2Progress = lerp(z.anim.fromS2, 1.0, smooth);
        } else if (z.anim.kind === 'downgrade_2to1') {
          z.s1Progress = lerp(z.anim.fromS1, 1.0, smoothstepJS(0.0, 0.50, raw));
          z.s2Progress = lerp(z.anim.fromS2, 0.0, smooth);
        } else {
          z.s1Progress = lerp(z.anim.fromS1, z.anim.toS1, smooth);
          z.s2Progress = lerp(z.anim.fromS2, z.anim.toS2, smooth);
        }
        z.progress = Math.max(z.s1Progress, z.s2Progress);
        this.dirtyComposite = true;
        if (raw >= 1) {
          z.s1Progress = z.anim.toS1;
          z.s2Progress = z.anim.toS2;
          z.progress = Math.max(z.s1Progress, z.s2Progress);
          z.anim = null;
        }
      }
      if (this.dirtyComposite && !skipRender) {
        this.rebuildCompositeBuffers();
      }

      // 4A. Phase 3 Full 3-Stage Evolution Demo Timeline (Wilderness -> S1 -> S2 -> Wonder S1 -> Wonder S2 Ceremony!)
      if (this._evoDemo && this._evoDemo.active) {
        this._evoDemo.elapsed += dtSim;
        const evoSteps = [
          { t: 0.45, run: () => this.setZoneStage('quarry', 1) },
          { t: 1.05, run: () => this.setZoneStage('farm', 1) },
          { t: 1.65, run: () => this.setZoneStage('center', 1) },
          { t: 2.25, run: () => this.setZoneStage('industry', 1) },
          { t: 2.85, run: () => this.setZoneStage('river', 1) },
          { t: 4.55, run: () => this.setZoneStage('quarry', 2) },
          { t: 5.15, run: () => this.setZoneStage('farm', 2) },
          { t: 5.75, run: () => this.setZoneStage('center', 2) },
          { t: 6.35, run: () => this.setZoneStage('industry', 2) },
          { t: 6.95, run: () => this.setZoneStage('river', 2) },
          { t: 8.45, run: () => this.setZoneStage('wonder_bronze', 1) },
          {
            t: 10.35,
            run: () => {
              this._evoDemo.active = false;
              this._ceremony = { active: true, elapsed: 0, glow: 0, triggeredReveal: false };
              this._emitState();
            },
          },
        ];
        while (this._evoDemo.active && this._evoDemo.stepIdx < evoSteps.length && this._evoDemo.elapsed >= evoSteps[this._evoDemo.stepIdx].t) {
          const st = evoSteps[this._evoDemo.stepIdx];
          this._evoDemo.stepIdx++;
          st.run();
        }
      }

      // 4B. Wonder Reveal Ceremony Choreography (1.8s silky push-in -> hold -> smooth pullback!)
      if (this._ceremony.active) {
        this._ceremony.elapsed += dtSim;
        const ce = this._ceremony.elapsed;
        if (ce > 0.15 && !this._ceremony.triggeredReveal) {
          this._ceremony.triggeredReveal = true;
          this.setZoneStage('wonder_bronze', 2, { instant: false });
        }
        const focusU = 0.484, focusV = 0.168;
        if (ce <= 1.8) {
          const p = smoothstepJS(0.0, 1.8, ce);
          this.state.zoom = lerp(1.0, 1.52, p);
          const sc = this.state.baseScale * this.state.zoom;
          this.state.panX = (0.5 - focusU) * this.W * sc * p;
          this.state.panY = (0.5 - focusV) * this.H * sc * p;
          this._ceremony.glow = Math.sin(p * Math.PI * 0.85);
          this.applyCameraTransform();
        } else if (ce <= 2.75) {
          this._ceremony.glow = lerp(0.92, 0.55, (ce - 1.8) / 0.95);
        } else if (ce <= 4.35) {
          const p = smoothstepJS(2.75, 4.35, ce);
          this.state.zoom = lerp(1.52, 1.0, p);
          const sc = this.state.baseScale * this.state.zoom;
          this.state.panX = (0.5 - focusU) * this.W * sc * (1 - p);
          this.state.panY = (0.5 - focusV) * this.H * sc * (1 - p);
          this._ceremony.glow = lerp(0.55, 0.0, p);
          this.applyCameraTransform();
        } else {
          this._ceremony.active = false;
          this._ceremony.glow = 0;
          this.state.zoom = 1.0; this.state.panX = 0; this.state.panY = 0;
          this.applyCameraTransform();
          this._emitState();
        }
      } else {
        this._ceremony.glow = Math.max(0, this._ceremony.glow - dtSim * 2.5);
      }

      // 5. L2 <-> L3 Seamless 0.55s Radial-Blur Transition
      if (this._trans.active) {
        this._trans.elapsed += dtSec;
        const p = Math.min(1, this._trans.elapsed / this._trans.duration);
        if (p >= 1) {
          this._trans.active = false;
          this.state.layer = this._trans.to;
          this.state.zoom = 1.0; this.state.panX = 0; this.state.panY = 0;
          this.applyCameraTransform();
          this._emitState();
        }
      }

      // 6. Idle Micro-Breathing Camera + Multi-Plane Parallax Offset
      if (!this.state.interacting && this.state.parallaxLocked === null && !this._ceremony.active && !this._diffFreeze) {
        this.state.idleTime += dtSim;
      }
      const breathRamp = (!isBaseline && !this._diffFreeze && this.state.parallaxLocked === null && !this._ceremony.active)
        ? smoothstepJS(0.6, 2.4, this.state.idleTime)
        : 0.0;
      const breathX = Math.sin(bgTime * 0.42) * 0.24 * breathRamp;
      const breathY = Math.cos(bgTime * 0.31) * 0.16 * breathRamp;

      const targetPx = Math.max(-1, Math.min(1, this.state.parallaxTarget[0] + breathX));
      const targetPy = Math.max(-1, Math.min(1, this.state.parallaxTarget[1] + breathY));
      const pSmooth = (this.state.parallaxLocked !== null || this._diffFreeze) ? 1.0 : Math.min(1, dtSec * 5.2);
      this.state.parallaxCur[0] = lerp(this.state.parallaxCur[0], targetPx, pSmooth);
      this.state.parallaxCur[1] = lerp(this.state.parallaxCur[1], targetPy, pSmooth);

      // Combine mouse parallax + drag-pan parallax contribution (strictly < safePadX=46 / safePadY=20!)
      const panRatioX = this.app ? Math.max(-0.5, Math.min(0.5, -this.state.panX / (this.W * 0.85))) : 0;
      const panRatioY = this.app ? Math.max(-0.5, Math.min(0.5, -this.state.panY / (this.H * 0.85))) : 0;
      const camShiftX = Math.max(-1.10, Math.min(1.10, this.state.parallaxCur[0] + panRatioX * 0.36));
      const camShiftY = Math.max(-1.10, Math.min(1.10, this.state.parallaxCur[1] + panRatioY * 0.30));

      const useMulti = !isBaseline && this.state.flags.multiPlane;
      const baseDx = useMulti ? camShiftX * 36.0 : 0.0;
      const baseDy = useMulti ? camShiftY * 14.0 : 0.0;

      // Apply exact physical 4-plane parallax multipliers (0.15x / 0.42x / 0.68x / 1.00x / 1.12x / 1.38x)
      // All relative to viewport center so Plane 2 shifts cleanly inside our 1.068 cover overscan!
      this.skyUniforms.uParallaxPx[0] = -(baseDx * 0.15) / this.W;
      this.skyUniforms.uParallaxPx[1] = -(baseDy * 0.15) / this.H;
      this.plane1Container.position.set(baseDx * 0.42, baseDy * 0.42);
      this.plane15Container.position.set(baseDx * 0.68, baseDy * 0.68);
      this.plane2Container.position.set(baseDx * 1.00, baseDy * 1.00);
      this.plane25Container.position.set(baseDx * 1.12, baseDy * 1.12);
      this.plane3Container.position.set(baseDx * 1.38, baseDy * 1.38);

      // L3 2-plane parallax (Sky 0.15x, Midground 1.00x, Aerial 1.12x, Foreground framing 1.40x!)
      const l3Dx = useMulti ? camShiftX * 28.0 : 0.0;
      const l3Dy = useMulti ? camShiftY * 11.0 : 0.0;
      if (this.l3SkyUniforms) {
        this.l3SkyUniforms.uParallaxPx[0] = -(l3Dx * 0.15) / this.W;
        this.l3SkyUniforms.uParallaxPx[1] = -(l3Dy * 0.15) / this.H;
      }
      this.l3Plane2.position.set(l3Dx * 1.00, l3Dy * 1.00);
      this.l3Plane25.position.set(l3Dx * 1.12, l3Dy * 1.12);
      this.l3Plane3.position.set(l3Dx * 1.40, l3Dy * 1.40);
      if (this.l3PropPlaneOffset) {
        this.l3PropPlaneOffset[0] = l3Dx;
        this.l3PropPlaneOffset[1] = l3Dy;
      }

      // Proxy enhancement feature gates (ALL strictly OFF when proxyMode === 'original' or mode === 'baseline'!)
      const useShadows3d = this._isProxyFeatureOn('shadows3d') && !!(this.texProxy && this.texProxy.l2ShadowsAM && this.texProxy.l2ShadowsPM);
      const useProxyId = this._isProxyFeatureOn('proxyIdAndPaths') && !!(this.texProxy && this.texProxy.l2ObjectId);
      const useL3Proxy3d = this._isProxyFeatureOn('proxyIdAndPaths');
      const useM3Water = this._isProxyFeatureOn('m3WaterRefl') && !!this.rt.l3ReflectRT;
      const useL3SkyCut = (useM3Water || useL3Proxy3d) && !!(this.texProxy && this.texProxy.l3ObjectId);
      const usePolish = this._isProxyFeatureOn('polishFixes');

      // Visibility toggles for A/B baseline vs cinema feature switches
      this.plane0Container.visible = useMulti;
      this.plane1Container.visible = useMulti;
      this.plane15Container.visible = !isBaseline && (this.state.flags.volumetricAtmo || wRain > 0.02 || wStorm > 0.02 || wSnow > 0.02 || this.festivalWeight > 0.02);
      this.interMistMesh.visible = !isBaseline && this.state.flags.volumetricAtmo;
      this.interGodRayMesh.visible = !isBaseline && (this.state.flags.volumetricAtmo || this._ceremony.glow > 0.01);
      this.plane25Container.visible = !isBaseline;
      this.l2AerialAtmoMesh.visible = !isBaseline && (wRain > 0.01 || wStorm > 0.01 || wSnow > 0.01 || this.raidWeight > 0.01);
      this.l2AerialRayMesh.visible = !isBaseline && this.state.flags.volumetricAtmo;
      if (this.l3SkyLayer) this.l3SkyLayer.visible = useL3SkyCut;
      if (this.l3WaterReflMesh) this.l3WaterReflMesh.visible = useM3Water;
      this.l3Plane25.visible = !isBaseline && (wRain > 0.01 || wStorm > 0.01 || wSnow > 0.01 || this.raidWeight > 0.01);
      this.plane3Container.visible = useMulti;
      this.l3Plane3.visible = useMulti;
      this.caravanLayer.visible = !isBaseline && this.state.flags.roadCaravans;
      this.l2WalkerLayer.visible = useClean;
      if (this.l3DockPorterLayer) this.l3DockPorterLayer.visible = useClean;
      this.midWeatherLayer.visible = !isBaseline;
      this.farWeatherLayer.visible = !isBaseline;
      this.fgWeatherLayer.visible = !isBaseline;
      this.l3WeatherMidLayer.visible = !isBaseline;
      this.l3WeatherFgLayer.visible = !isBaseline;

      // 7. Evaluate Time-of-Day + Weather Atmosphere Uniforms
      const tod = evalTimeOfDay(this.state.hour);
      const effRain = isBaseline ? 0 : wRain;
      const effStorm = isBaseline ? 0 : wStorm;
      const effSnow = isBaseline ? 0 : wSnow;
      const effAutumn = isBaseline ? 0 : wAutumn;
      const effRaid = isBaseline ? 0 : this.raidWeight;
      const windBoost = 1.0 + effRain * 0.55 + effStorm * 1.85 + effAutumn * 0.40;

      // Weather-accurate sky & fog palettes (kills warm peach dusk bleed in rain/storm/snow/raid!)
      const rainSkyZ  = lerp3([0.055, 0.078, 0.115], [0.010, 0.016, 0.032], tod.nightFactor);
      const rainSkyH  = lerp3([0.165, 0.205, 0.265], [0.028, 0.042, 0.072], tod.nightFactor);
      const stormSkyZ = lerp3([0.010, 0.016, 0.034], [0.005, 0.008, 0.020], tod.nightFactor);
      const stormSkyH = lerp3([0.036, 0.050, 0.088], [0.014, 0.022, 0.046], tod.nightFactor);
      const snowSkyZ  = lerp3([0.095, 0.165, 0.285], [0.016, 0.030, 0.074], tod.nightFactor);
      const snowSkyH  = lerp3([0.420, 0.515, 0.655], [0.055, 0.088, 0.175], tod.nightFactor);
      const autSkyZ   = lerp3([0.045, 0.155, 0.460], [0.010, 0.020, 0.068], tod.nightFactor);
      const autSkyH   = lerp3([0.880, 0.440, 0.160], [0.038, 0.062, 0.155], tod.nightFactor);
      const raidSkyZ  = [0.015, 0.014, 0.024];
      const raidSkyH  = [0.165, 0.056, 0.042];

      let skyZ = tod.skyZenith;
      let skyH = tod.skyHorizon;
      if (effAutumn > 0.01) {
        skyZ = lerp3(skyZ, autSkyZ, effAutumn * 0.72);
        skyH = lerp3(skyH, autSkyH, effAutumn * 0.58);
      }
      if (effRain > 0.01) {
        skyZ = lerp3(skyZ, rainSkyZ, effRain * 0.94);
        skyH = lerp3(skyH, rainSkyH, effRain * 0.94);
      }
      if (effSnow > 0.01) {
        skyZ = lerp3(skyZ, snowSkyZ, effSnow * 0.92);
        skyH = lerp3(skyH, snowSkyH, effSnow * 0.92);
      }
      if (effStorm > 0.01) {
        skyZ = lerp3(skyZ, stormSkyZ, effStorm * 0.98);
        skyH = lerp3(skyH, stormSkyH, effStorm * 0.98);
      }
      if (effRaid > 0.01) {
        skyZ = lerp3(skyZ, raidSkyZ, effRaid * 0.92);
        skyH = lerp3(skyH, raidSkyH, effRaid * 0.90);
      }

      let cLit = tod.cloudLit;
      let cShd = tod.cloudShd;
      if (effAutumn > 0.01) {
        cLit = lerp3(cLit, lerp3([1.18, 0.68, 0.28], [0.09, 0.14, 0.28], tod.nightFactor), effAutumn * 0.55);
      }
      if (effRain > 0.01) {
        cLit = lerp3(cLit, lerp3([0.23, 0.27, 0.34], [0.04, 0.06, 0.10], tod.nightFactor), effRain * 0.94);
        cShd = lerp3(cShd, lerp3([0.065, 0.085, 0.125], [0.014, 0.020, 0.038], tod.nightFactor), effRain * 0.96);
      }
      if (effSnow > 0.01) {
        cLit = lerp3(cLit, lerp3([0.56, 0.65, 0.78], [0.075, 0.115, 0.22], tod.nightFactor), effSnow * 0.92);
        cShd = lerp3(cShd, lerp3([0.20, 0.27, 0.40], [0.025, 0.042, 0.095], tod.nightFactor), effSnow * 0.92);
      }
      if (effStorm > 0.01) {
        cLit = lerp3(cLit, [0.068, 0.088, 0.138], effStorm * 0.97);
        cShd = lerp3(cShd, [0.014, 0.020, 0.038], effStorm * 0.98);
      }
      if (effRaid > 0.01) {
        cLit = lerp3(cLit, [0.105, 0.062, 0.058], effRaid * 0.92);
        cShd = lerp3(cShd, [0.018, 0.014, 0.020], effRaid * 0.94);
      }

      // Weather-matched atmospheric perspective fog color (synced across Plane 1, Plane 2 & L3!)
      let effFogCol = tod.fogColor;
      if (effAutumn > 0.01) effFogCol = lerp3(effFogCol, lerp3([0.54, 0.34, 0.20], [0.03, 0.055, 0.13], tod.nightFactor), effAutumn * 0.55);
      if (effRain > 0.01)   effFogCol = lerp3(effFogCol, lerp3([0.19, 0.24, 0.31], [0.026, 0.042, 0.078], tod.nightFactor), effRain * 0.92);
      if (effSnow > 0.01)   effFogCol = lerp3(effFogCol, lerp3([0.44, 0.54, 0.68], [0.045, 0.082, 0.175], tod.nightFactor), effSnow * 0.92);
      if (effStorm > 0.01)  effFogCol = lerp3(effFogCol, lerp3([0.055, 0.078, 0.128], [0.018, 0.028, 0.056], tod.nightFactor), effStorm * 0.96);
      if (effRaid > 0.01)   effFogCol = lerp3(effFogCol, [0.12, 0.066, 0.060], effRaid * 0.88);

      // Plane 0 Sky uniforms (L2 + L3 canyon sky gap synced identically!)
      const cloudOp = Math.min(0.98, 0.74 + effRain * 0.22 + effStorm * 0.24 + effSnow * 0.18 + effRaid * 0.18);
      for (const skU of (this.l3SkyUniforms ? [this.skyUniforms, this.l3SkyUniforms] : [this.skyUniforms])) {
        skU.uTime = bgTime;
        skU.uSkyZenith.set(skyZ);
        skU.uSkyHorizon.set(skyH);
        skU.uSunGlowCol.set(tod.sunGlow);
        skU.uSunScreenPos.set(tod.sunPos);
        skU.uCloudLitCol.set(cLit);
        skU.uCloudShdCol.set(cShd);
        skU.uCloudOpacity = cloudOp;
        skU.uNightFactor = tod.nightFactor;
        skU.uStormFactor = effStorm;
        skU.uRainFactor = effRain;
        skU.uSnowFactor = effSnow;
        skU.uRaidFactor = effRaid;
        skU.uLightningFlash = lFlash;
        skU.uBoltX = this._boltX;
        skU.uBoltSeed = this._boltSeed;
      }

      // Plane 1 Far Mountain uniforms
      this.mtnUniforms.uKeyTint.set(tod.keyTint);
      this.mtnUniforms.uShadowTint.set(tod.shadowTint);
      this.mtnUniforms.uRimColor.set(tod.rimColor);
      this.mtnUniforms.uRimStrength = tod.rimStrength;
      this.mtnUniforms.uFogColor.set(effFogCol);
      this.mtnUniforms.uFogStrength = tod.fogStrength;
      this.mtnUniforms.uNightFactor = tod.nightFactor;
      this.mtnUniforms.uSnowFactor = effSnow;
      this.mtnUniforms.uRainFactor = effRain;
      this.mtnUniforms.uStormFactor = effStorm;
      this.mtnUniforms.uAutumnFactor = effAutumn;
      this.mtnUniforms.uRaidFactor = effRaid;
      this.mtnUniforms.uLightningFlash = lFlash;
      this.mtnUniforms.uBoltX = this._boltX;
      this.mtnUniforms.uDofSoft = (!isBaseline && this.state.flags.tiltShiftDof) ? 1.0 : 0.0;

      // Layer 1.5A Inter-Layer Volumetric Valley Mist + 1.5B Additive Tyndall God-Rays
      let mistCol = tod.mistCol;
      if (effAutumn > 0.01) mistCol = lerp3(mistCol, lerp3([0.86, 0.48, 0.20], [0.05, 0.08, 0.18], tod.nightFactor), effAutumn * 0.60);
      if (effRain > 0.01)   mistCol = lerp3(mistCol, lerp3([0.28, 0.35, 0.44], [0.04, 0.06, 0.11], tod.nightFactor), effRain * 0.92);
      if (effSnow > 0.01)   mistCol = lerp3(mistCol, lerp3([0.58, 0.68, 0.82], [0.06, 0.11, 0.23], tod.nightFactor), effSnow * 0.92);
      if (effStorm > 0.01)  mistCol = lerp3(mistCol, [0.08, 0.11, 0.18], effStorm * 0.95);
      if (effRaid > 0.01)   mistCol = lerp3(mistCol, [0.14, 0.074, 0.064], effRaid * 0.88);

      this.interMistUniforms.uTime = bgTime;
      this.interMistUniforms.uMistColor.set(mistCol);
      this.interMistUniforms.uMistDensity = Math.min(0.84, 0.64 + effRain * 0.22 + effSnow * 0.20 + effStorm * 0.18 + effRaid * 0.18);
      this.interMistUniforms.uNightFactor = tod.nightFactor;
      this.interMistUniforms.uStormFactor = effStorm;
      this.interMistUniforms.uRainFactor = effRain;
      this.interMistUniforms.uSnowFactor = effSnow;
      this.interMistUniforms.uRaidFactor = effRaid;
      this.interMistUniforms.uLightningFlash = lFlash;
      this.interMistUniforms.uBoltX = this._boltX;

      const rayWeatherGate = Math.max(0.0, 1.0 - effRain * 0.94 - effStorm * 0.98 - effSnow * 0.78 - effRaid * 0.86);
      const effRayStr = tod.rayStr * rayWeatherGate * (1.0 + effAutumn * 0.22);
      this.interGodRayUniforms.uTime = bgTime;
      this.interGodRayUniforms.uGodRayColor.set(tod.rayCol);
      this.interGodRayUniforms.uGodRayStrength = effRayStr;
      this.interGodRayUniforms.uWonderGlow = this._ceremony.glow;

      // Plane 2 L2 Midground uniforms (including dynamic Stage 1 + Stage 2 skyline cutouts + 3D Proxy Shadows & ID!)
      const qRec = this.zones.get('quarry');
      const cRec = this.zones.get('center');
      const wRec = this.zones.get('wonder_bronze');
      const shdW = evalShadowWeights(this.state.hour);
      this.l2LitUniforms.uTime = bgTime;
      this.l2LitUniforms.uMotionTime = bgTime;
      this.l2LitUniforms.uUseCutout = useMulti ? 1.0 : 0.0;
      this.l2LitUniforms.uQuarryCut = qRec ? qRec.s2Progress : 0.0;
      this.l2LitUniforms.uCenterCut = cRec ? cRec.s2Progress : 0.0;
      this.l2LitUniforms.uWonderCut = wRec ? (wRec.s2Progress > 0.001 ? 1.0 : 0.0) : 0.0;
      this.l2LitUniforms.uWonderProg = wRec ? wRec.s2Progress : 0.0;
      this.l2LitUniforms.uQuarryS1Cut = qRec ? qRec.s1Progress : 0.0;
      this.l2LitUniforms.uCenterS1Cut = cRec ? cRec.s1Progress : 0.0;
      this.l2LitUniforms.uWonderS1Cut = wRec ? wRec.s1Progress : 0.0;
      this.l2LitUniforms.uSunDir.set(tod.sunDir);
      this.l2LitUniforms.uKeyTint.set(tod.keyTint);
      this.l2LitUniforms.uShadowTint.set(tod.shadowTint);
      this.l2LitUniforms.uRimColor.set(tod.rimColor);
      this.l2LitUniforms.uRimStrength = tod.rimStrength;
      this.l2LitUniforms.uFogColor.set(effFogCol);
      this.l2LitUniforms.uFogStrength = tod.fogStrength;
      this.l2LitUniforms.uNightFactor = tod.nightFactor;
      this.l2LitUniforms.uCloudStrength = tod.cloudStrength;
      this.l2LitUniforms.uRainFactor = effRain;
      this.l2LitUniforms.uStormFactor = effStorm;
      this.l2LitUniforms.uSnowFactor = effSnow;
      this.l2LitUniforms.uAutumnFactor = effAutumn;
      this.l2LitUniforms.uRaidFactor = effRaid;
      this.l2LitUniforms.uLightningFlash = lFlash;
      this.l2LitUniforms.uWindBoost = windBoost;
      this.l2LitUniforms.uWonderGlow = this._ceremony.glow;
      this.l2LitUniforms.uUse3dShadows = useShadows3d ? 1.0 : 0.0;
      this.l2LitUniforms.uShadowWeightsAM.set(shdW.weightsAM);
      this.l2LitUniforms.uShadowWeightsPM.set(shdW.weightsPM);
      this.l2LitUniforms.uSunHour = this.state.hour;
      this.l2LitUniforms.uUseProxyId = useProxyId ? 1.0 : 0.0;
      this.l2LitUniforms.uHoverObjId = useProxyId ? this.state.hoverObjId : 0.0;
      this.l2LitUniforms.uSelectedObjId = useProxyId ? this.state.selectedObjId : 0.0;

      // Layer 2.5 GPU Weather Curtains & Aerial Sun-Shaft Wrap (both L2 & L3 synced!)
      for (const aU of [this.l2AerialAtmoUniforms, this.l3AerialAtmoUniforms]) {
        aU.uTime = bgTime;
        aU.uNightFactor = tod.nightFactor;
        aU.uRainFactor = effRain;
        aU.uStormFactor = effStorm;
        aU.uSnowFactor = effSnow;
        aU.uRaidFactor = effRaid;
        aU.uLightningFlash = lFlash;
      }
      this.l2AerialRayUniforms.uTime = bgTime;
      this.l2AerialRayUniforms.uGodRayColor.set(tod.rayCol);
      this.l2AerialRayUniforms.uRayWrapStrength = effRayStr * (1.0 - tod.nightFactor * 0.72);

      // Sync L3 River Harbor uniforms 100% identically!
      this.l3LitUniforms.uTime = bgTime;
      // When lockedAnimPhase is set in legacy_uv mode, map phase into ship_bob's (uMotionTime * 1.42 + 0.8)
      this.l3LitUniforms.uMotionTime = (this._lockedAnimPhase !== null)
        ? ((this._lockedAnimPhase - 0.8) / 1.42)
        : bgTime;
      this.l3LitUniforms.uSunDir.set(tod.sunDir);
      this.l3LitUniforms.uKeyTint.set(tod.keyTint);
      this.l3LitUniforms.uShadowTint.set(tod.shadowTint);
      this.l3LitUniforms.uRimColor.set(tod.rimColor);
      this.l3LitUniforms.uRimStrength = tod.rimStrength;
      this.l3LitUniforms.uFogColor.set(effFogCol);
      this.l3LitUniforms.uFogStrength = tod.fogStrength * 0.34;
      this.l3LitUniforms.uNightFactor = tod.nightFactor;
      this.l3LitUniforms.uCloudStrength = tod.cloudStrength * 0.25;
      this.l3LitUniforms.uSunbeamStrength = (1.0 - smoothstepJS(0.42, 0.86, tod.nightFactor)) * rayWeatherGate;
      this.l3LitUniforms.uRainFactor = effRain;
      this.l3LitUniforms.uStormFactor = effStorm;
      this.l3LitUniforms.uSnowFactor = effSnow;
      this.l3LitUniforms.uAutumnFactor = effAutumn;
      this.l3LitUniforms.uRaidFactor = effRaid;
      this.l3LitUniforms.uLightningFlash = lFlash;
      this.l3LitUniforms.uWindBoost = windBoost;
      this.l3LitUniforms.uUseL3SkyCutout = useL3SkyCut ? 1.0 : 0.0;

      // Plane 3 Foreground Framing uniforms (both L2 & L3, delicate optical softness without mush!)
      for (const fgU of [this.fg2Uniforms, this.fg3Uniforms]) {
        fgU.uTime = bgTime;
        fgU.uDofBlurPx = this.state.flags.tiltShiftDof ? (fgU.uIsL3 > 0.5 ? 1.25 : 1.15) : 0.0;
        fgU.uWindBoost = windBoost;
        fgU.uRimStrength = tod.rimStrength;
        fgU.uNightFactor = tod.nightFactor;
        fgU.uRainFactor = effRain;
        fgU.uStormFactor = effStorm;
        fgU.uSnowFactor = effSnow;
        fgU.uAutumnFactor = effAutumn;
        fgU.uRaidFactor = effRaid;
        fgU.uLightningFlash = lFlash;
      }

      // 8. Compute L3 Independent Rigid Prop Transforms FIRST (so swinging lantern light position is exact!),
      //    then populate L2 & L3 Dynamic Point Lights + Heat Sources!
      const renderL2 = (this.state.layer === 'L2' || this._trans.active);
      const renderL3 = (this.state.layer === 'L3' || this._trans.active);

      if (renderL3 && useClean) {
        this._computeL3PropTransforms(bgTime, effStorm);
      }
      this._updateLightsAndHeat(tod, effRain, effStorm, effSnow, effRaid, bgTime, useClean);

      // 9. Update Living Ecosystem (Ships, Road Caravans, Native Walkers, Dock Porters, Smelter Smiths, Props, Smoke, Birds, Weather)
      if (renderL2) {
        this._updateShips(dtSim, tod, lFlash);
        this._updateCaravans(dtSim, tod, effSnow);
        if (useClean) {
          this._updateWalkers(this._l2Walkers, dtSim, bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, false);
          this._updateWalkers(this._l2Smiths, dtSim, bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, false);
        }
        this._updateL2Particles(dtSim, tod, effStorm, effSnow, effRaid);
        this._updateBirds(dtSim, tod, effStorm, effRain, effRaid, isBaseline);
        this._updateFestivalLanterns(dtSim, isBaseline);
      }
      if (renderL3) {
        if (useClean) {
          this._updateL3IndependentProps(bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash);
          this._updateWalkers(this._l3Walkers, dtSim, bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, true);
          this._updateWalkers(this._l3DockPorters, dtSim, bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, true);
        }
        if (this.l3ShipWaterUniforms) {
          this.l3ShipWaterUniforms.uM3WaterActive = useM3Water ? 1.0 : 0.0;
        }
        if (this.l3WaterReflUniforms && useM3Water) {
          const st = this._curShipState || { dx: 0, dy: 0, rollRad: 0, heaveNorm: 0 };
          const wr = this.l3WaterReflUniforms;
          wr.uTime = bgTime;
          wr.uShipOffsetPx[0] = st.dx;
          wr.uShipOffsetPx[1] = st.dy;
          wr.uShipRollRad = st.rollRad;
          wr.uLanternPos[0] = this._liveLanternPos[0];
          wr.uLanternPos[1] = this._liveLanternPos[1];
          wr.uLanternInt = this._liveLanternInt;
          wr.uNightFactor = tod.nightFactor;
          wr.uRainFactor = effRain;
          wr.uStormFactor = effStorm;
          wr.uSnowFactor = effSnow;
          wr.uAutumnFactor = effAutumn;
          wr.uRaidFactor = effRaid;
          wr.uLightningFlash = lFlash;
          wr.uBoltX = this._boltX;
        }
        this._updateL3Particles(dtSim, tod, effStorm);
        this._updateL3SkyLanterns(dtSim, isBaseline);
      }
      if (!isBaseline) {
        this._updateWeatherParticles(dtSim, tod, wRain, wStorm, wSnow, wAutumn, lFlash, renderL2, renderL3);
      }

      // 10. Post-Process Uniforms + TRUE 2.7K Native HDR Render Targets (NEVER downsampled to 756p!)
      const use2k = this._isHd2kActive();
      const l2HDR = (use2k && this.rt.l2HDR_2k) ? this.rt.l2HDR_2k : this.rt.l2HDR;
      const l3HDR = (use2k && this.rt.l3HDR_2k) ? this.rt.l3HDR_2k : this.rt.l3HDR;
      this.postUniforms.uTexelSize[0] = 1 / (use2k ? this.W * 2 : this.W);
      this.postUniforms.uTexelSize[1] = 1 / (use2k ? this.H * 2 : this.H);

      this.postUniforms.uIsBaseline = isBaseline ? 1.0 : 0.0;
      this.postUniforms.uDofEnabled = (!isBaseline && this.state.flags.tiltShiftDof) ? 1.0 : 0.0;
      this.postUniforms.uGrainEnabled = (!isBaseline && this.state.flags.canvasGrain) ? 1.0 : 0.0;
      this.postUniforms.uZoom = this.state.zoom;
      this.postUniforms.uIsHd2k = use2k ? 1.0 : 0.0;
      this.postUniforms.uFixPolish = usePolish ? 1.0 : 0.0;
      this.postUniforms.uPrefilterRad = this._prefilterRad;
      const isL3Post = (this.state.layer === 'L3' && !this._trans.active);
      const activeObjTex = isL3Post
        ? (this.texProxy && this.texProxy.l3ObjectId)
        : (this.texProxy && this.texProxy.l2ObjectId);
      const objShiftX = isL3Post ? (-l3Dx / this.W) : (-baseDx / this.W);
      const objShiftY = isL3Post ? (-l3Dy / this.H) : (-baseDy / this.H);
      this.postUniforms.uActiveObjId = activeObjTex || this._texBlack1x1;
      this.postUniforms.uHasActiveObjId = (usePolish && !this._trans.active && !!activeObjTex) ? 1.0 : 0.0;
      this.postUniforms.uObjIdUvShift[0] = objShiftX;
      this.postUniforms.uObjIdUvShift[1] = objShiftY;
      const pMult = this.state.layer === 'L3' ? 0.0068 : 0.0082;
      this.postUniforms.uBaseParallax[0] = this.state.parallaxCur[0] * pMult;
      this.postUniforms.uBaseParallax[1] = this.state.parallaxCur[1] * (pMult * 0.64);
      const extraBloom = (this.festivalWeight * 0.22 + effSnow * 0.14 + effRain * 0.10 + effStorm * 0.14 + this._ceremony.glow * 0.15 + lFlash * 0.18);
      this.postUniforms.uBloomStrength = isBaseline
        ? lerp(0.04, 0.34, tod.nightFactor)
        : lerp(0.18, 0.52, tod.nightFactor) + extraBloom;

      if (this._trans.active) {
        const tp = Math.min(1, this._trans.elapsed / this._trans.duration);
        const s = tp * tp * (3 - 2 * tp);
        const isEnteringL3 = (this._trans.to === 'L3');
        this.postUniforms.uSceneTex = isEnteringL3 ? l2HDR : l3HDR;
        this.postUniforms.uTransTex = isEnteringL3 ? l3HDR : l2HDR;
        this.postUniforms.uTransMix = s;
        this.postUniforms.uTransBlur = Math.sin(s * Math.PI);
        this.postUniforms.uTransFocus[0] = this._trans.focusUV[0];
        this.postUniforms.uTransFocus[1] = this._trans.focusUV[1];
      } else {
        this.postUniforms.uSceneTex = (this.state.layer === 'L3') ? l3HDR : l2HDR;
        this.postUniforms.uDepthTex = (this.state.layer === 'L3')
          ? (useClean ? this.texL3Clean.depth : this.texL3Base.depth)
          : this.curRT.depth;
        this.postUniforms.uTransMix = 0.0;
        this.postUniforms.uTransBlur = 0.0;
      }

      // 11. Render Passes (Single WebGL2 Renderer, Zero Extra Contexts!)
      if (!skipRender) {
        const r = this.app.renderer;
        if (renderL2) {
          r.render(this.l2Stage, { renderTexture: l2HDR, clear: true });
        }
        if (renderL3) {
          if (useM3Water && this.l3ReflectStage && this.rt.l3ReflectRT) {
            this._syncL3ReflectStage(bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, useClean);
            r.render(this.l3ReflectStage, { renderTexture: this.rt.l3ReflectRT, clear: true });
          }
          r.render(this.l3Stage, { renderTexture: l3HDR, clear: true });
        }
        if (!isBaseline) {
          // Multi-Pass True Warm-Gold HDR Bloom (Half Extract -> Quarter H/V -> Wide Quarter H/V)
          const activeHDR = isL3Post ? l3HDR : l2HDR;
          this.bloomExtUniforms.uSceneTex = activeHDR;
          this.bloomExtUniforms.uActiveObjId = activeObjTex || this._texBlack1x1;
          this.bloomExtUniforms.uObjIdUvShift[0] = objShiftX;
          this.bloomExtUniforms.uObjIdUvShift[1] = objShiftY;
          this.bloomExtUniforms.uL3WaterBloomGuard = (isL3Post && (useM3Water || useL3Proxy3d) && !!activeObjTex) ? 1.0 : 0.0;
          this.bloomExtUniforms.uThreshold = lerp(1.18, 0.78, Math.max(tod.nightFactor, this.festivalWeight * 0.65));
          this.bloomExtUniforms.uKnee = 0.72;
          r.render(this.bloomExtMesh, { renderTexture: this.rt.bloomHalf, clear: true });

          const qw = this.W >> 2, qh = this.H >> 2;
          // Pass 1 H & V
          this.bloomBlurUniforms.uTex = this.rt.bloomHalf;
          this.bloomBlurUniforms.uDir[0] = 1.7 / qw; this.bloomBlurUniforms.uDir[1] = 0;
          r.render(this.bloomBlurMesh, { renderTexture: this.rt.bloomQtrA, clear: true });

          this.bloomBlurUniforms.uTex = this.rt.bloomQtrA;
          this.bloomBlurUniforms.uDir[0] = 0; this.bloomBlurUniforms.uDir[1] = 1.7 / qh;
          r.render(this.bloomBlurMesh, { renderTexture: this.rt.bloomQtrB, clear: true });

          // Pass 2 Wide H & V for velvety cinema falloff!
          this.bloomBlurUniforms.uTex = this.rt.bloomQtrB;
          this.bloomBlurUniforms.uDir[0] = 3.2 / qw; this.bloomBlurUniforms.uDir[1] = 0;
          r.render(this.bloomBlurMesh, { renderTexture: this.rt.bloomQtrA, clear: true });

          this.bloomBlurUniforms.uTex = this.rt.bloomQtrA;
          this.bloomBlurUniforms.uDir[0] = 0; this.bloomBlurUniforms.uDir[1] = 3.2 / qh;
          r.render(this.bloomBlurMesh, { renderTexture: this.rt.bloomQtrB, clear: true });
        }
      }

      // FPS counter (only during real live renders)
      if (!skipRender) {
        this._fpsFrames++;
        const now = performance.now();
        if (now - this._fpsLast >= 450) {
          if (this.onFps && this._fpsFrames >= 2) {
            const fps = Math.max(1, Math.round((this._fpsFrames * 1000) / (now - this._fpsLast)));
            this.onFps(fps);
          }
          this._fpsFrames = 0;
          this._fpsLast = now;
        }
      }
    }

    _computeL3PropTransforms(bgTime, effStorm) {
      if (!this.propsMeta || !this.l3ShipMesh || !this.l3LanternMesh) return;
      const pm = this.propsMeta;
      const stormGain = 1.0 + effStorm * 0.55;
      const locked = this._lockedAnimPhase;

      // 1. Independent Rigid-Body Ship (driven directly from props_meta.json motion params!)
      let heave, rollWave, swayWave;
      if (locked !== null) {
        heave = Math.sin(locked);
        rollWave = Math.sin(locked);
        swayWave = Math.sin(locked);
      } else {
        const sFreq = (pm.ship.motion ? pm.ship.motion.freq : 1.35) * (1.0 + effStorm * 0.25);
        const sPh = pm.ship.motion ? pm.ship.motion.phase : 0.8;
        heave = Math.sin(bgTime * sFreq + sPh);
        rollWave = Math.cos(bgTime * (sFreq * 0.78) + sPh * 1.4);
        swayWave = Math.sin(bgTime * (sFreq * 0.65) + sPh * 0.7);
      }
      const bobAmpPx = (pm.ship.motion && pm.ship.motion.bobAmpPx) || 3.5;
      const rollAmpDeg = (pm.ship.motion && pm.ship.motion.rollAmpDeg) || 0.9;
      const shipDy = -heave * bobAmpPx * stormGain; // +pi/2 -> rises, -pi/2 -> dips
      const shipDx = swayWave * 1.15 * stormGain;
      const shipRollRad = rollWave * (rollAmpDeg * Math.PI / 180) * stormGain;

      this._curShipState = { dx: shipDx, dy: shipDy, rollRad: shipRollRad, heaveNorm: -heave };
      this.l3ShipMesh.position.set(pm.ship.pivotScenePx[0] + shipDx, pm.ship.pivotScenePx[1] + shipDy);
      this.l3ShipMesh.rotation = shipRollRad;

      // 2. Independent Rigid-Pendulum Hanging Lantern (driven from props_meta.json, storm-boosted!)
      const baseLanternDeg = (pm.lantern.motion && pm.lantern.motion.swayAmpDeg) || 5.5;
      const lanternDeg = lerp(baseLanternDeg, baseLanternDeg * 1.65, effStorm);
      let lSwing;
      if (locked !== null) {
        lSwing = Math.sin(locked);
      } else {
        const lFreq = (pm.lantern.motion ? pm.lantern.motion.freq : 1.85) * (1.0 + effStorm * 0.30);
        const lPh = pm.lantern.motion ? pm.lantern.motion.phase : 1.2;
        lSwing = Math.sin(bgTime * lFreq + lPh) * 0.86 + Math.sin(bgTime * (lFreq * 1.92) + lPh * 2.1) * 0.14;
      }
      const lanternRotRad = lSwing * (lanternDeg * Math.PI / 180);
      this.l3LanternMesh.position.set(pm.lantern.pivotScenePx[0], pm.lantern.pivotScenePx[1]);
      this.l3LanternMesh.rotation = lanternRotRad;

      // Exact pendulum-arc glass center in scene UV for synced point light & dock porter bounce!
      const armLenPx = 31.0;
      const lCenterPxX = pm.lantern.pivotScenePx[0] - Math.sin(lanternRotRad) * armLenPx;
      const lCenterPxY = pm.lantern.pivotScenePx[1] + Math.cos(lanternRotRad) * armLenPx;
      this._liveLanternPos[0] = lCenterPxX / this.W;
      this._liveLanternPos[1] = lCenterPxY / this.H;
    }

    _updateL3IndependentProps(bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash) {
      if (!this.l3ShipPropUniforms || !this.l3LanternPropUniforms) return;
      const st = this._curShipState || { dx: 0, dy: 0, rollRad: 0, heaveNorm: 0 };

      // 1. Update Under-Ship Water Shadow, Mirrored Hull Reflection & Ripples
      const sw = this.l3ShipWaterUniforms;
      sw.uShipOffsetPx[0] = st.dx;
      sw.uShipOffsetPx[1] = st.dy;
      sw.uShipRollRad = st.rollRad;
      sw.uTime = bgTime;
      sw.uHeaveNorm = st.heaveNorm;
      sw.uNightFactor = tod.nightFactor;
      sw.uRainFactor = effRain;
      sw.uStormFactor = effStorm;
      sw.uSnowFactor = effSnow;
      sw.uLightningFlash = lFlash;

      // 2. Update Independent Moored Ship Weather/Lighting Shader
      const sp = this.l3ShipPropUniforms;
      sp.uShipRollRad = st.rollRad;
      sp.uRimStrength = tod.rimStrength;
      sp.uFogStrength = tod.fogStrength * 0.34;
      sp.uNightFactor = tod.nightFactor;
      sp.uRainFactor = effRain;
      sp.uStormFactor = effStorm;
      sp.uSnowFactor = effSnow;
      sp.uAutumnFactor = effAutumn;
      sp.uRaidFactor = effRaid;
      sp.uLightningFlash = lFlash;
      sp.uLightCount = this.l3LitUniforms.uLightCount;

      // 3. Update Independent Rigid-Pendulum Hanging Lantern Shader
      const lp = this.l3LanternPropUniforms;
      lp.uTime = bgTime;
      lp.uNightFactor = tod.nightFactor;
      lp.uRainFactor = effRain;
      lp.uStormFactor = effStorm;
      lp.uSnowFactor = effSnow;
      lp.uAutumnFactor = effAutumn;
      lp.uRaidFactor = effRaid;
      lp.uLightningFlash = lFlash;
    }

    _updateWalkers(list, dtSim, bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, isL3) {
      if (!list || !list.length) return;
      const want3dPaths = isL3 && this._isProxyFeatureOn('proxyIdAndPaths') && !!(this.l3WalkPaths3d && this.l3WalkPaths3d.routes);
      const wantPolish = this._isProxyFeatureOn('polishFixes');
      const l3OccTex = (isL3 && this._isProxyFeatureOn('proxyIdAndPaths') && this.texProxy && this.texProxy.l3Occluder3d)
        ? this.texProxy.l3Occluder3d
        : (this.texL3Clean ? (this.texL3Clean.occluderMasks || PIXI.Texture.EMPTY) : PIXI.Texture.EMPTY);
      const scDisp = this.displayContainer ? (this.displayContainer.scale.x || 1) : 1;
      const dispX = this.displayContainer ? this.displayContainer.position.x : 0;
      const dispY = this.displayContainer ? this.displayContainer.position.y : 0;
      const p2x = (isL3 && this.l3Plane2) ? this.l3Plane2.position.x : 0;
      const p2y = (isL3 && this.l3Plane2) ? this.l3Plane2.position.y : 0;

      for (const w of list) {
        let minProg = 1.0;
        if (!isL3 && w.routeDef.requires) {
          const reqStage = w.routeDef.requiresStage || 2;
          for (const reqId of w.routeDef.requires) {
            const zRec = this.zones.get(reqId);
            const zp = !zRec ? 0.0 : (reqStage === 2 ? zRec.s2Progress : (reqStage === 1 ? zRec.s1Progress : zRec.progress));
            minProg = Math.min(minProg, zp);
          }
        }
        if (minProg <= 0.05) {
          w.mesh.visible = false;
          continue;
        }

        let isPaused = false;
        if (!w.stationary && dtSim > 0) {
          if (w.pauseTimer && w.pauseTimer > 0) {
            w.pauseTimer = Math.max(0, w.pauseTimer - dtSim);
            isPaused = true;
          } else {
            w.u += w.speed * dtSim;
            if (w.pingPong) {
              if (w.u > 0.96) {
                w.u = 0.96;
                w.speed = -Math.abs(w.speed);
                if (w.turnPauseSec) { w.pauseTimer = w.turnPauseSec; isPaused = true; }
              } else if (w.u < 0.04) {
                w.u = 0.04;
                w.speed = Math.abs(w.speed);
                if (w.turnPauseSec) { w.pauseTimer = w.turnPauseSec; isPaused = true; }
              }
            } else {
              if (w.u > 0.99) w.u = 0.01;
              if (w.u < 0.01) w.u = 0.99;
            }
          }
        } else if (!w.stationary && w.pauseTimer && w.pauseTimer > 0) {
          isPaused = true;
        }

        const route3d = (want3dPaths && w.routeKey) ? this.l3WalkPaths3d.routes[w.routeKey] : null;
        const use3dPath = !!(route3d && Array.isArray(route3d.pts) && route3d.pts.length >= 2);
        const activeRouteDef = use3dPath ? route3d : w.routeDef;

        const dirSign = Math.sign(w.speed) || 1;
        const pos = sampleRoute(activeRouteDef.pts, w.u);
        let flipX = w.fixedFlipX || 1.0;
        if (!w.stationary) {
          const ahead = sampleRoute(activeRouteDef.pts, Math.max(0.001, Math.min(0.999, w.u + dirSign * 0.02)));
          flipX = (ahead.u >= pos.u) ? 1.0 : -1.0;
        }
        const edgeFade = (w.pingPong || w.stationary) ? 1.0 : (smoothstepJS(0.01, 0.06, w.u) * smoothstepJS(0.99, 0.94, w.u));
        const op = smoothstepJS(0.15, 0.85, minProg) * edgeFade;

        // Pure native 6/8-frame discrete hard-cut playback (ZERO optical-flow interpolation; single-frame idle freezes cleanly!)
        const wFrames = w.walkFrames || [0, 1, 2, 3, 4, 5];
        const iFrames = w.idleFrames || [1];
        const frameIdx = isPaused
          ? (iFrames.length === 1 ? iFrames[0] : iFrames[Math.floor((bgTime * 2.1 + w.phase) % iFrames.length)])
          : wFrames[Math.floor((bgTime * w.fps + w.phase * 1.7) % wFrames.length)];

        // ZERO DOUBLE-SCALING: when 3D raycast heightPx is present, visibleHeightPx === w.charPx * sc === pos.heightPx!
        const sc = (use3dPath && pos.heightPx > 0) ? (pos.heightPx / w.charPx) : (pos.scale || 1.0);
        const laneOff = (use3dPath && w.laneOffsetV3d !== undefined) ? w.laneOffsetV3d : (w.laneOffsetV || 0);
        const vPos = pos.v + laneOff;

        // Emit subtle warm orange forge hammer sparks on anvil impact strikeFrame (default 3)!
        const strikeIdx = (w.strikeFrame !== undefined) ? w.strikeFrame : 3;
        if (w.emitAnvilSparks && dtSim > 0 && frameIdx === strikeIdx && w.lastFrameIdx !== strikeIdx && op > 0.5) {
          for (let k = 0; k < 3; k++) {
            this._spawnEmber(this.sparkLayer, this._sparks, pos.u + 0.004 * flipX, vPos - 0.008, true, 0.58, 'industry', 2);
          }
        }
        w.lastFrameIdx = frameIdx;

        w.mesh.visible = op > 0.01;
        w.mesh.scale.set(sc);
        w.mesh.position.set(pos.u * this.W, vPos * this.H);
        w.mesh.zIndex = Math.round(vPos * 10000);

        const u = w.uniforms;
        if (isL3) {
          u.uOccluderMask = l3OccTex;
          if (activeRouteDef.clipMode !== undefined) {
            u.uClipMode = activeRouteDef.clipMode;
          } else if (w.routeDef.clipMode !== undefined) {
            u.uClipMode = w.routeDef.clipMode;
          }
        }
        u.uFrameIdx = frameIdx;
        u.uFlipX = flipX;
        u.uScenePos[0] = pos.u;
        u.uScenePos[1] = vPos;
        u.uSceneSize[0] = (w.quadPx * sc) / this.W;
        u.uSceneSize[1] = (w.quadPx * sc) / this.H;
        u.uUnitDepth = pos.depth;
        u.uOpacity = op;
        u.uTime = bgTime;
        u.uLanternPos[0] = this._liveLanternPos[0];
        u.uLanternPos[1] = this._liveLanternPos[1];
        u.uLanternInt = this._liveLanternInt;
        u.uRimStrength = tod.rimStrength;
        u.uFogStrength = isL3 ? (tod.fogStrength * 0.34) : tod.fogStrength;
        u.uNightFactor = tod.nightFactor;
        u.uRainFactor = effRain;
        u.uStormFactor = effStorm;
        u.uSnowFactor = effSnow;
        u.uAutumnFactor = effAutumn;
        u.uRaidFactor = effRaid;
        u.uLightningFlash = lFlash;
        u.uFixPolish = wantPolish ? 1.0 : 0.0;

        if (isL3) {
          const sceneX = pos.u * this.W;
          const sceneY = vPos * this.H;
          w._audit = {
            route: w.routeKey || 'unknown',
            u: pos.u,
            v: vPos,
            routeU: w.u,
            sceneX,
            sceneY,
            screenX: (sceneX + p2x) * scDisp + dispX,
            screenY: (sceneY + p2y) * scDisp + dispY,
            visibleHeightPx: w.charPx * sc,
            physHeightM: pos.physHeightM !== undefined ? pos.physHeightM : null,
            camDistM: pos.camDistM !== undefined ? pos.camDistM : null,
            frameIdx,
            isPaused,
            parapetVisibleFrac: pos.parapetVisibleFrac !== undefined ? pos.parapetVisibleFrac : null,
            using3dPath: use3dPath,
          };
        }
      }
    }

    _syncL3ReflectStage(bgTime, tod, effRain, effStorm, effSnow, effAutumn, effRaid, lFlash, useClean) {
      if (!this.l3ReflectStage) return;

      // 1. Sync Pass-1 Reflection Sky (zero parallax so reflection aligns 1:1 with l3Plane2 columns!)
      if (this.l3ReflSkyUniforms && this.l3SkyUniforms) {
        const rs = this.l3ReflSkyUniforms;
        const ls = this.l3SkyUniforms;
        rs.uTime = ls.uTime;
        rs.uCloudOpacity = ls.uCloudOpacity;
        rs.uNightFactor = ls.uNightFactor;
        rs.uStormFactor = ls.uStormFactor;
        rs.uRainFactor = ls.uRainFactor;
        rs.uSnowFactor = ls.uSnowFactor;
        rs.uRaidFactor = ls.uRaidFactor;
        rs.uLightningFlash = ls.uLightningFlash;
        rs.uBoltX = ls.uBoltX;
        rs.uBoltSeed = ls.uBoltSeed;
      }

      // 2. Sync Pass-1 Reflection L3 Midground (Bridge, Arches, Cliffs, Harbor Houses & Glowing Windows)
      if (this.l3ReflBgUniforms && this.l3LitUniforms) {
        const rb = this.l3ReflBgUniforms;
        const lb = this.l3LitUniforms;
        rb.uAlbedo = useClean ? this.texL3Clean.albedo : this.texL3Base.albedo;
        rb.uDepth = lb.uDepth;
        rb.uNormal = lb.uNormal;
        rb.uEmissive = lb.uEmissive;
        rb.uWaterMask = lb.uWaterMask;
        rb.uWindMask = lb.uWindMask;
        rb.uObjectId = lb.uObjectId;
        rb.uHasObjectId = lb.uHasObjectId;
        rb.uUseL3SkyCutout = (this.texProxy && this.texProxy.l3ObjectId) ? 1.0 : 0.0;
        rb.uTime = lb.uTime;
        rb.uMotionTime = lb.uMotionTime;
        rb.uMotionCount = lb.uMotionCount;
        rb.uRimStrength = lb.uRimStrength;
        rb.uFogStrength = lb.uFogStrength;
        rb.uNightFactor = lb.uNightFactor;
        rb.uCloudStrength = lb.uCloudStrength;
        rb.uSunbeamStrength = lb.uSunbeamStrength;
        rb.uRainFactor = lb.uRainFactor;
        rb.uStormFactor = lb.uStormFactor;
        rb.uSnowFactor = lb.uSnowFactor;
        rb.uAutumnFactor = lb.uAutumnFactor;
        rb.uRaidFactor = lb.uRaidFactor;
        rb.uLightningFlash = lb.uLightningFlash;
        rb.uWindBoost = lb.uWindBoost;
        rb.uLightCount = lb.uLightCount;
        rb.uHeatCount = lb.uHeatCount;
      }

      // 3. Sync Pass-1 Reflection Bridge Brazier Flames (3 flickering flames)
      if (this._l3ReflFlames && this._l3Flames) {
        for (let i = 0; i < this._l3ReflFlames.length && i < this._l3Flames.length; i++) {
          const src = this._l3Flames[i].sp;
          const dst = this._l3ReflFlames[i];
          dst.visible = src.visible;
          dst.position.set(src.x, src.y);
          dst.scale.set(src.scale.x * 1.28, src.scale.y * 1.32);
          dst.rotation = src.rotation;
          dst.alpha = Math.min(0.96, src.alpha * 1.55);
        }
      }

      // 4. Sync Pass-1 Reflection Bobbing Merchant Ship
      if (this.l3ReflShipMesh && this.l3ShipMesh && this.l3ReflShipUniforms && this.l3ShipPropUniforms) {
        this.l3ReflShipMesh.visible = useClean && this.l3PropsLayer.visible;
        this.l3ReflShipMesh.position.set(this.l3ShipMesh.x, this.l3ShipMesh.y);
        this.l3ReflShipMesh.rotation = this.l3ShipMesh.rotation;
        const rs = this.l3ReflShipUniforms;
        const ls = this.l3ShipPropUniforms;
        rs.uShipRollRad = ls.uShipRollRad;
        rs.uRimStrength = ls.uRimStrength;
        rs.uFogStrength = ls.uFogStrength;
        rs.uNightFactor = ls.uNightFactor;
        rs.uRainFactor = ls.uRainFactor;
        rs.uStormFactor = ls.uStormFactor;
        rs.uSnowFactor = ls.uSnowFactor;
        rs.uAutumnFactor = ls.uAutumnFactor;
        rs.uRaidFactor = ls.uRaidFactor;
        rs.uLightningFlash = ls.uLightningFlash;
        rs.uLightCount = ls.uLightCount;
      }

      // 5. Sync Pass-1 Reflection Swaying Hanging Dock Lantern + Warm Emissive Halo
      if (this.l3ReflLanternMesh && this.l3LanternMesh && this.l3ReflLanternUniforms && this.l3LanternPropUniforms) {
        this.l3ReflLanternMesh.visible = useClean && this.l3PropsLayer.visible;
        this.l3ReflLanternMesh.position.set(this.l3LanternMesh.x, this.l3LanternMesh.y);
        this.l3ReflLanternMesh.rotation = this.l3LanternMesh.rotation;
        const rl = this.l3ReflLanternUniforms;
        const ll = this.l3LanternPropUniforms;
        rl.uTime = ll.uTime;
        rl.uNightFactor = ll.uNightFactor;
        rl.uRainFactor = ll.uRainFactor;
        rl.uStormFactor = ll.uStormFactor;
        rl.uSnowFactor = ll.uSnowFactor;
        rl.uAutumnFactor = ll.uAutumnFactor;
        rl.uRaidFactor = ll.uRaidFactor;
        rl.uLightningFlash = ll.uLightningFlash;
      }
      if (this.l3ReflLanternGlow) {
        this.l3ReflLanternGlow.visible = useClean && this.l3PropsLayer.visible;
        this.l3ReflLanternGlow.position.set(this._liveLanternPos[0] * this.W, this._liveLanternPos[1] * this.H);
        const mood = Math.max(tod.nightFactor, effStorm * 0.85, effRain * 0.65, effSnow * 0.72);
        this.l3ReflLanternGlow.alpha = Math.min(0.92, 0.22 + mood * 0.68);
        const sc = 0.85 + mood * 0.45;
        this.l3ReflLanternGlow.scale.set(sc, sc * 1.35);
      }

      // 6. Sync Pass-1 Reflection Actors (L3 Walkers + Dock Porters)
      if (this._l3ReflActors && this._l3ReflActors.length) {
        for (const pair of this._l3ReflActors) {
          const src = pair.src;
          const dstMesh = pair.mesh;
          const dstU = pair.uniforms;
          const srcU = src.uniforms;
          dstMesh.visible = useClean && src.mesh.visible;
          if (!dstMesh.visible) continue;
          dstMesh.position.set(src.mesh.x, src.mesh.y);
          dstMesh.scale.set(src.mesh.scale.x, src.mesh.scale.y);
          dstMesh.zIndex = src.mesh.zIndex;
          dstU.uWalkerAtlas = srcU.uWalkerAtlas;
          dstU.uOccluderMask = srcU.uOccluderMask;
          dstU.uClipMode = srcU.uClipMode;
          dstU.uFrameIdx = srcU.uFrameIdx;
          dstU.uFlipX = srcU.uFlipX;
          dstU.uScenePos[0] = srcU.uScenePos[0];
          dstU.uScenePos[1] = srcU.uScenePos[1];
          dstU.uSceneSize[0] = srcU.uSceneSize[0];
          dstU.uSceneSize[1] = srcU.uSceneSize[1];
          dstU.uUnitDepth = srcU.uUnitDepth;
          dstU.uOpacity = srcU.uOpacity;
          dstU.uTime = srcU.uTime;
          dstU.uLanternPos[0] = srcU.uLanternPos[0];
          dstU.uLanternPos[1] = srcU.uLanternPos[1];
          dstU.uLanternInt = srcU.uLanternInt;
          dstU.uRimStrength = srcU.uRimStrength;
          dstU.uFogStrength = srcU.uFogStrength;
          dstU.uNightFactor = srcU.uNightFactor;
          dstU.uRainFactor = srcU.uRainFactor;
          dstU.uStormFactor = srcU.uStormFactor;
          dstU.uSnowFactor = srcU.uSnowFactor;
          dstU.uAutumnFactor = srcU.uAutumnFactor;
          dstU.uRaidFactor = srcU.uRaidFactor;
          dstU.uLightningFlash = srcU.uLightningFlash;
          dstU.uFixPolish = srcU.uFixPolish;
        }
      }
    }

    _updateLightsAndHeat(tod, effRain, effStorm, effSnow, effRaid, bgTime, useClean) {
      const tLight = (bgTime !== undefined) ? bgTime : this.elapsed;
      const pushList = (lights, prog, posRad, colInt, stateObj, isL3) => {
        for (let i = 0; i < lights.length && stateObj.l < 24; i++) {
          const l = lights[i];
          const isForge = l.kind === 'forge';
          const isBeacon = l.kind === 'beacon';
          const isBrazier = l.kind === 'brazier' || isBeacon;
          const isLantern = l.kind === 'lantern';
          const darkMood = Math.max(
            tod.nightFactor,
            effSnow * 0.72,
            effRain * 0.68,
            effStorm * 0.92,
            (isBeacon || isBrazier) ? effRaid * 0.95 : effRaid * 0.45
          );
          const todW = isForge
            ? lerp(isL3 ? 0.16 : 0.10, 1.28, smoothstepJS(0.14, 0.88, darkMood))
            : isBrazier
              ? smoothstepJS(0.20, 0.84, darkMood)
              : isLantern
                ? lerp(0.14, 1.15, smoothstepJS(0.18, 0.88, darkMood))
                : smoothstepJS(0.32, 0.90, darkMood);
          const flick = 1.0 + (l.flicker || 0.1) * (
            Math.sin(tLight * (4.8 + stateObj.l * 1.1) + stateObj.l * 2.1) * 0.65 +
            Math.sin(tLight * (11.2 + stateObj.l * 0.8)) * 0.35
          );
          const raidGain = (isBeacon || isBrazier) ? (1.0 + effRaid * 0.72) : 1.0;
          let lx = l.u;
          let ly = l.v;
          if (isL3 && isLantern && useClean) {
            // Sync dock hanging lantern point light 100% with the independent rigid pendulum arc!
            lx = this._liveLanternPos[0];
            ly = this._liveLanternPos[1];
          } else if (l.swayAmpU && l.swayFreq) {
            lx += Math.sin(tLight * l.swayFreq + (l.swayPhase || 0)) * l.swayAmpU;
          }
          const finalInt = l.intensity * todW * flick * prog * raidGain;
          if (isL3 && isLantern) {
            this._liveLanternInt = finalInt;
          }
          posRad[stateObj.l * 4 + 0] = lx;
          posRad[stateObj.l * 4 + 1] = ly;
          posRad[stateObj.l * 4 + 2] = l.radius;
          posRad[stateObj.l * 4 + 3] = isForge ? 2 : (isBrazier ? 1 : 0);
          colInt[stateObj.l * 4 + 0] = l.color[0];
          colInt[stateObj.l * 4 + 1] = l.color[1];
          colInt[stateObj.l * 4 + 2] = l.color[2];
          colInt[stateObj.l * 4 + 3] = finalInt;
          stateObj.l++;
        }
      };
      const pushHeat = (sources, prog, outArr, stateObj) => {
        for (let i = 0; i < sources.length && stateObj.h < 24; i++) {
          const hs = sources[i];
          outArr[stateObj.h * 4 + 0] = hs.u;
          outArr[stateObj.h * 4 + 1] = hs.v;
          outArr[stateObj.h * 4 + 2] = hs.radius || 0.025;
          outArr[stateObj.h * 4 + 3] = (hs.strength || 1.0) * prog;
          stateObj.h++;
        }
      };

      const st2 = { l: 0, h: 0 };
      const wRec = this.zones.get('wonder_bronze');
      const wonderCover = wRec ? Math.max(wRec.s1Progress, wRec.s2Progress) : 0.0;
      for (const z of this.zoneOrder) {
        if (z.stage1 && z.s1Progress > 0.01) {
          pushList(z.stage1.meta.pointLights || [], z.s1Progress, this.l2LightPosRad, this.l2LightColInt, st2, false);
          pushHeat((z.stage1.meta.fx && z.stage1.meta.fx.heatSources) || [], z.s1Progress, this.l2HeatSources, st2);
        }
        if (z.s2Progress > 0.01) {
          const s2Eff = (z.id === 'center') ? (z.s2Progress * (1.0 - wonderCover)) : z.s2Progress;
          if (s2Eff > 0.01) {
            pushList(z.meta.pointLights || [], s2Eff, this.l2LightPosRad, this.l2LightColInt, st2, false);
            pushHeat((z.meta.fx && z.meta.fx.heatSources) || [], s2Eff, this.l2HeatSources, st2);
          }
        }
      }
      this.l2LitUniforms.uLightCount = st2.l;
      this.l2LitUniforms.uHeatCount = st2.h;

      const st3 = { l: 0, h: 0 };
      pushList(this.l3Man.pointLights || [], 1.0, this.l3LightPosRad, this.l3LightColInt, st3, true);
      pushHeat((this.l3Man.fx && this.l3Man.fx.heatSources) || [], 1.0, this.l3HeatSources, st3);
      this.l3LitUniforms.uLightCount = st3.l;
      this.l3LitUniforms.uHeatCount = st3.h;
    }

    _updateShips(dtSec, tod, lFlash) {
      const riverRec = this.zones.get('river');
      // Bronze merchant galleys only sail when the prosperous Stage 2 River Harbor is built!
      const riverProgress = riverRec ? riverRec.s2Progress : 0;
      const route = (riverRec && riverRec.meta.fx) ? riverRec.meta.fx.shipRoute : null;
      if (!route || !this._ships.length || !this.shipMeta) return;
      const bowUvs = this.shipMeta.bowUv || [];
      const hY = this.l2Man.horizonY || 0.135;

      const evalLanePos = (uVal, dirSign) => {
        const pt = sampleRoute(route, uVal);
        const pA = sampleRoute(route, Math.min(0.999, uVal + 0.020));
        const pB = sampleRoute(route, Math.max(0.001, uVal - 0.020));
        const ux = (pA.u - pB.u) * this.W, uy = (pA.v - pB.v) * this.H;
        const uLen = Math.hypot(ux, uy) || 1.0;
        const nx = -uy / uLen, ny = ux / uLen;
        const openLower = smoothstepJS(0.04, 0.10, uVal) * smoothstepJS(0.25, 0.17, uVal);
        const openHarbor = smoothstepJS(0.565, 0.62, uVal) * smoothstepJS(0.81, 0.72, uVal);
        const laneHalfPx = openLower * 16.5 + openHarbor * 18.0;
        const offX = nx * laneHalfPx * dirSign, offY = ny * laneHalfPx * dirSign;
        const actU = pt.u + offX / this.W, actV = pt.v + offY / this.H;
        const tw = Math.max(0, Math.min(1, (1.0 - actV) / Math.max(1.0 - hY, 0.1)));
        return { x: pt.u * this.W + offX, y: pt.v * this.H + offY, u: actU, v: actV, depth: 0.12 + 0.74 * Math.pow(tw, 1.18) + 0.014, scale: pt.scale };
      };

      if (riverProgress > 0.02) {
        for (const s of this._ships) {
          let nextU = s.u + s.speed * dtSec;
          if (nextU > 0.985) nextU = 0.015;
          if (nextU < 0.015) nextU = 0.985;
          s.u = nextU;
        }
      }

      for (const s of this._ships) {
        const dirSign = Math.sign(s.speed) || 1;
        const pos = evalLanePos(s.u, dirSign);
        const posAhead = evalLanePos(Math.max(0.001, Math.min(0.999, s.u + dirSign * 0.024)), dirSign);
        const posBehind = evalLanePos(Math.max(0.001, Math.min(0.999, s.u - dirSign * 0.024)), dirSign);
        const dxPx = posAhead.x - posBehind.x, dyPx = posAhead.y - posBehind.y;
        const hLen = Math.hypot(dxPx, dyPx) || 1.0;

        const ang = Math.atan2(dyPx * 1.65, dxPx);
        const dirFloat = ((((ang / (Math.PI * 2)) % 1) + 1) % 1) * 8.0;
        const dirA = Math.floor(dirFloat) % 8;
        const dirB = (dirA + 1) % 8;
        const dirBlend = smoothstepJS(0.36, 0.64, dirFloat - Math.floor(dirFloat));
        const bowA = bowUvs[dirA] || [0.5, 0.6], bowB = bowUvs[dirB] || [0.5, 0.6];
        const rowFrame = Math.floor((this.elapsed * 3.4 + s.phase * 1.7) % 4);
        const sc = pos.scale * s.sizeMult;
        const bobPx = Math.sin(this.elapsed * 2.1 + s.phase) * 1.2;
        const edgeFade = smoothstepJS(0.015, 0.085, s.u) * smoothstepJS(0.985, 0.915, s.u);
        const op = smoothstepJS(0.15, 0.85, riverProgress) * edgeFade;

        s.mesh.visible = op > 0.005;
        s.mesh.scale.set(sc);
        s.mesh.position.set(pos.x, pos.y + bobPx);
        s.mesh.zIndex = Math.round((1.0 - pos.depth) * 10000);
        s.uniforms.uDirA = dirA; s.uniforms.uDirB = dirB; s.uniforms.uDirBlend = dirBlend;
        s.uniforms.uRowFrame = rowFrame;
        s.uniforms.uBowUv[0] = lerp(bowA[0], bowB[0], dirBlend);
        s.uniforms.uBowUv[1] = lerp(bowA[1], bowB[1], dirBlend);
        s.uniforms.uScenePos[0] = pos.u; s.uniforms.uScenePos[1] = pos.v + bobPx / this.H;
        s.uniforms.uSceneSize[0] = (s.baseW * sc) / this.W; s.uniforms.uSceneSize[1] = (s.baseH * sc) / this.H;
        s.uniforms.uWaterDepth = pos.depth; s.uniforms.uOpacity = op;
        s.uniforms.uNightFactor = tod.nightFactor; s.uniforms.uTime = this.elapsed; s.uniforms.uLightningFlash = lFlash;

        s.wakeMesh.visible = op > 0.005;
        s.wakeMesh.scale.set(sc);
        s.wakeMesh.position.set(pos.x, pos.y + 1.5);
        s.wakeUniforms.uScenePos[0] = pos.u; s.wakeUniforms.uScenePos[1] = pos.v + 1.5 / this.H;
        s.wakeUniforms.uSceneSize[0] = (s.wakeW * sc) / this.W; s.wakeUniforms.uSceneSize[1] = (s.wakeH * sc) / this.H;
        s.wakeUniforms.uHeading[0] = dxPx / hLen; s.wakeUniforms.uHeading[1] = dyPx / hLen;
        s.wakeUniforms.uOpacity = op; s.wakeUniforms.uNightFactor = tod.nightFactor; s.wakeUniforms.uTime = this.elapsed;
      }
    }

    _updateCaravans(dtSec, tod, effSnow) {
      for (const c of this._caravans) {
        // Strict Stage 2 gate: stone-bridge caravans, smelter ore carts & citadel wall patrols require Stage 2!
        let minProg = 1.0;
        for (const reqId of c.routeDef.requires) {
          const zRec = this.zones.get(reqId);
          minProg = Math.min(minProg, zRec ? zRec.s2Progress : 0.0);
        }
        if (minProg <= 0.05) {
          c.mesh.visible = false;
          continue;
        }
        c.u += c.speed * dtSec;
        if (c.pingPong) {
          if (c.u > 0.96) { c.u = 0.96; c.speed = -Math.abs(c.speed); }
          if (c.u < 0.04) { c.u = 0.04; c.speed = Math.abs(c.speed); }
        } else {
          if (c.u > 0.99) c.u = 0.01;
          if (c.u < 0.01) c.u = 0.99;
        }

        const dirSign = Math.sign(c.speed) || 1;
        const pos = sampleRoute(c.routeDef.pts, c.u);
        const ahead = sampleRoute(c.routeDef.pts, Math.max(0.001, Math.min(0.999, c.u + dirSign * 0.02)));
        const dirX = (ahead.u >= pos.u) ? 1.0 : -1.0;
        const edgeFade = c.pingPong ? 1.0 : (smoothstepJS(0.01, 0.07, c.u) * smoothstepJS(0.99, 0.93, c.u));
        const op = smoothstepJS(0.15, 0.85, minProg) * edgeFade;

        c.mesh.visible = op > 0.01;
        const sc = pos.scale;
        c.mesh.scale.set(sc);
        c.mesh.position.set(pos.u * this.W, pos.v * this.H);
        c.uniforms.uScenePos[0] = pos.u;
        c.uniforms.uScenePos[1] = pos.v;
        c.uniforms.uSceneSize[0] = (c.basePx * sc) / this.W;
        c.uniforms.uSceneSize[1] = (c.basePx * sc) / this.H;
        c.uniforms.uUnitDepth = pos.depth;
        c.uniforms.uDirX = dirX;
        c.uniforms.uNightFactor = tod.nightFactor;
        c.uniforms.uSnowFactor = effSnow;
        c.uniforms.uOpacity = op;
        c.uniforms.uTime = this.elapsed;
      }
    }

    _updateL2Particles(dtSec, tod, effStorm, effSnow, effRaid) {
      const indRec = this.zones.get('industry');
      const cenRec = this.zones.get('center');
      const riverRec = this.zones.get('river');
      const indProg = indRec ? indRec.s2Progress : 0;
      const indS1Prog = indRec ? indRec.s1Progress : 0;
      const cenProg = cenRec ? cenRec.s2Progress : 0;
      const riverProg = riverRec ? riverRec.s2Progress : 0;

      // Stage 2 Jetty ripples
      if (riverProg > 0.5 && riverRec.meta.fx && riverRec.meta.fx.jetties) {
        this._rippleTimer += dtSec;
        if (this._rippleTimer >= 0.78) {
          this._rippleTimer = 0;
          const jts = riverRec.meta.fx.jetties;
          this._spawnJettyRipple(this.rippleLayer, this._ripples, jts[Math.floor(Math.random() * jts.length)]);
        }
      }
      this._stepRipples(this.rippleLayer, this._ripples, dtSec, tod, riverProg);

      // Stage 2 Volumetric smelter chimney smoke (3 grand bronze furnaces)
      if (indProg > 0.35 && indRec.meta.fx && indRec.meta.fx.chimneys) {
        this._smokeTimer += dtSec;
        if (this._smokeTimer >= 0.11) {
          this._smokeTimer = 0;
          for (const ch of indRec.meta.fx.chimneys) {
            if (Math.random() < 0.88) {
              this._spawnSmokePuff(this.smokeLayer, this._smokePuffs, ch, {
                zoneId: 'industry', stageGate: 2, scale: 1.15, riseSpeed: 14.0, maxLife: 5.8,
                expand: 4.3, maxAlpha: 0.175, curlAmp: 9.0, spreadPx: 4, underglow: true,
              });
            }
          }
        }
      }
      // Stage 1 Early Kiln gentle smoke wisp (strictly 1 single low mudbrick kiln!)
      if (indS1Prog > 0.35 && indRec.stage1 && indRec.stage1.meta.fx && indRec.stage1.meta.fx.chimneys) {
        this._s1SmokeTimer = (this._s1SmokeTimer || 0) + dtSec;
        if (this._s1SmokeTimer >= 0.24) {
          this._s1SmokeTimer = 0;
          for (const ch of indRec.stage1.meta.fx.chimneys) {
            this._spawnSmokePuff(this.smokeLayer, this._smokePuffs, ch, {
              zoneId: 'industry', stageGate: 1, scale: 0.72, riseSpeed: 10.5, maxLife: 4.4,
              expand: 3.1, maxAlpha: 0.125, curlAmp: 6.0, spreadPx: 2.5, underglow: true,
            });
          }
        }
      }
      // Stage 2 Subtle residential citadel hearth chimneys
      if (cenProg > 0.5) {
        this._hearthSmokeTimer += dtSec;
        if (this._hearthSmokeTimer >= 0.38) {
          this._hearthSmokeTimer = 0;
          const hearths = [{ u: 0.398, v: 0.245, scale: 0.55 }, { u: 0.618, v: 0.242, scale: 0.52 }];
          const h = hearths[Math.floor(Math.random() * hearths.length)];
          this._spawnSmokePuff(this.smokeLayer, this._smokePuffs, h, {
            zoneId: 'center', stageGate: 2, scale: 0.85, driftX: 0.48, riseSpeed: 11.5, maxLife: 4.8,
            expand: 3.4, maxAlpha: 0.115, curlAmp: 6.5, spreadPx: 3, underglow: true,
          });
        }
      }
      // Stage 2 Watchtower beacon normal smoke (strictly suppressed during Raid so dark war-smoke dominates cleanly!)
      if (riverProg > 0.35 && effRaid <= 0.15 && riverRec.meta.fx && riverRec.meta.fx.beacon) {
        this._beaconSmokeTimer += dtSec;
        if (this._beaconSmokeTimer >= 0.16) {
          this._beaconSmokeTimer = 0;
          this._spawnSmokePuff(this.smokeLayer, this._smokePuffs, riverRec.meta.fx.beacon, {
            zoneId: 'river', stageGate: 2, isNormalBeacon: true, scale: 0.92, riseSpeed: 14.5, maxLife: 5.4,
            expand: 3.8, maxAlpha: 0.155, curlAmp: 9.0, spreadPx: 3, underglow: true,
          });
        }
      }
      // RAID EVENT: Real burning sanctuary braziers & riverside watchtower war-smoke (keeps central Sun Ziggurat golden dome 100% clear!)
      if (effRaid > 0.15) {
        this._raidSmokeTimer += dtSec;
        if (this._raidSmokeTimer >= 0.052) {
          this._raidSmokeTimer = 0;
          const raidOrigins = this._getRaidOrigins();
          for (const ro of raidOrigins) {
            this._spawnSmokePuff(this.smokeLayer, this._smokePuffs, ro, {
              zoneId: ro.zoneId, stageGate: ro.stageGate || 2, isRaid: true, scale: 0.82, riseSpeed: 26.0, maxLife: ro.maxLife || 5.8,
              expand: 5.4, maxAlpha: 0.66 * effRaid, curlAmp: 15.0, spreadPx: 4, underglow: true,
            });
            // Crisp blazing orange-red cinders swept high into the dark soot plume (respecting plume drift direction!)
            const dSign = (ro.driftX < 0) ? -1 : 1;
            const sGate = ro.stageGate || 2;
            this._spawnEmber(this.sparkLayer, this._sparks, ro.u, ro.v - 0.005, true, 1.15, ro.zoneId, sGate, dSign);
            if (Math.random() < 0.70) {
              this._spawnEmber(this.sparkLayer, this._sparks, ro.u + (Math.random() - (dSign < 0 ? 0.75 : 0.25)) * 0.012, ro.v - 0.012, true, 0.95, ro.zoneId, sGate, dSign);
            }
          }
        }
      }

      // Update volumetric smoke puffs (ToD coral-gold dusk rim + crimson-orange night furnace underglow + storm wind shear!)
      this._stepSmoke(this.smokeLayer, this._smokePuffs, dtSec, tod, effStorm);

      const wRec = this.zones.get('wonder_bronze');
      const wonderCover = wRec ? Math.max(wRec.s1Progress, wRec.s2Progress) : 0.0;

      // Rising forge/brazier embers (strictly stage-gated across Stage 1 & Stage 2; suppresses covered center S2 rooftop braziers!)
      this._emberTimer += dtSec;
      if (this._emberTimer >= 0.19) {
        this._emberTimer = 0;
        for (const z of this.zoneOrder) {
          if (z.stage1 && z.s1Progress > 0.55) {
            const { braziers: s1Braziers, furnaces: s1Furnaces } = this._getStage1FireSources(z);
            if (s1Furnaces.length && Math.random() < 0.45) {
              const f = s1Furnaces[Math.floor(Math.random() * s1Furnaces.length)];
              this._spawnEmber(this.sparkLayer, this._sparks, f.u, f.v, true, 0.72 + effSnow * 0.18, z.id, 1);
            }
            if (s1Braziers.length && Math.random() < 0.42) {
              const bz = s1Braziers[Math.floor(Math.random() * s1Braziers.length)];
              this._spawnEmber(this.sparkLayer, this._sparks, bz.u, bz.v - 0.005, false, 0.75, z.id, 1);
            }
          }
          if (z.s2Progress <= 0.6 || !z.meta.fx) continue;
          const zfx = z.meta.fx;
          if (zfx.furnaces && zfx.furnaces.length) {
            const f = zfx.furnaces[Math.floor(Math.random() * zfx.furnaces.length)];
            this._spawnEmber(this.sparkLayer, this._sparks, f.u, f.v, true, 1.0 + effSnow * 0.25, z.id, 2);
          }
          if (zfx.braziers && zfx.braziers.length) {
            if (z.id === 'center' && wonderCover > 0.15) continue;
            const bzProb = (z.id === 'center') ? (0.55 * (1.0 - wonderCover)) : 0.55;
            if (Math.random() < bzProb) {
              const bz = zfx.braziers[Math.floor(Math.random() * zfx.braziers.length)];
              this._spawnEmber(this.sparkLayer, this._sparks, bz.u, bz.v - 0.006, false, 1.0, z.id, 2, 1, z.id === 'center');
            }
          }
        }
      }
      this._stepSparks(this.sparkLayer, this._sparks, dtSec);

      // Swaying warm flames (strictly Stage 2 for _flames, Stage 1 for _stage1Flames; suppresses covered center S2 rooftop braziers!)
      const flameEnv = lerp(0.45, 1.0, smoothstepJS(0.12, 0.88, Math.max(tod.nightFactor, effSnow * 0.72, effStorm * 0.85, effRaid * 0.92)));
      const stepFlameList = (arr, isStage1) => {
        for (const fl of arr) {
          const zRec = fl.zoneId ? this.zones.get(fl.zoneId) : null;
          let zProg = zRec ? (isStage1 ? zRec.s1Progress : zRec.s2Progress) : 1.0;
          if (!isStage1 && fl.zoneId === 'center') {
            zProg *= (1.0 - wonderCover);
          }
          fl.sp.visible = zProg > 0.12;
          if (!fl.sp.visible) continue;
          const f1 = Math.sin(this.elapsed * 8.4 + fl.phase);
          const f2 = Math.sin(this.elapsed * 14.2 + fl.phase * 1.9);
          const sway = (f1 * 0.18 + f2 * 0.10) + 0.11 + effStorm * 0.30 + effRaid * 0.14;
          const isWonderFlank = (!isStage1 && fl.zoneId === 'wonder_bronze' && Math.abs(fl.baseX / this.W - 0.478) > 0.02);
          const isRaidFlame = !isStage1 && (fl.kind === 'beacon' || fl.zoneId === 'center' || isWonderFlank);
          const raidScX = isRaidFlame ? (1.0 + effRaid * 0.28) : 1.0;
          const raidScY = isRaidFlame ? (1.0 + effRaid * 0.68) : 1.0;
          fl.sp.position.set(fl.baseX + sway * 2.6, fl.baseY - 1.5);
          fl.sp.scale.set(fl.scale * raidScX * (1.0 - f1 * 0.09), fl.scale * raidScY * (1.0 + f1 * 0.22 + f2 * 0.12));
          fl.sp.rotation = sway * 0.78;
          fl.sp.alpha = Math.min(0.88, flameEnv * 0.40 * (isRaidFlame ? (1.0 + effRaid * 0.55) : 1.0) * smoothstepJS(0.12, 0.75, zProg) * (0.82 + 0.18 * f2));
        }
      };
      stepFlameList(this._flames, false);
      stepFlameList(this._stage1Flames, true);

      // Stage 2 citadel & harbor banners
      const bR = Math.round(lerp(lerp(245, 224, tod.rimStrength), 76, tod.nightFactor));
      const bG = Math.round(lerp(lerp(240, 184, tod.rimStrength), 94, tod.nightFactor));
      const bB = Math.round(lerp(lerp(232, 152, tod.rimStrength), 134, tod.nightFactor));
      const bTint = (bR << 16) | (bG << 8) | bB;
      for (const bn of this._banners) {
        const zRec = this.zones.get(bn.zoneId);
        const prog = zRec ? zRec.s2Progress : 0;
        bn.sp.visible = prog > 0.25;
        if (!bn.sp.visible) continue;
        bn.sp.texture = bn.frames[Math.floor((this.elapsed * (5.2 + effStorm * 6.5) + bn.phase) % 4)];
        bn.sp.tint = bTint;
        bn.sp.alpha = smoothstepJS(0.25, 0.85, prog) * lerp(0.86, 0.42, tod.nightFactor);
      }
    }

    _updateL3Particles(dtSec, tod, effStorm) {
      const fx = this.l3Man.fx || {};
      if (fx.jetties && fx.jetties.length) {
        this._l3RippleTimer += dtSec;
        if (this._l3RippleTimer >= 0.62) {
          this._l3RippleTimer = 0;
          this._spawnJettyRipple(this.l3RippleLayer, this._l3Ripples, fx.jetties[Math.floor(Math.random() * fx.jetties.length)]);
        }
      }
      this._stepRipples(this.l3RippleLayer, this._l3Ripples, dtSec, tod, 1.0);

      if (fx.braziers && fx.braziers.length) {
        this._l3SmokeTimer += dtSec;
        if (this._l3SmokeTimer >= 0.22) {
          this._l3SmokeTimer = 0;
          const bz = fx.braziers[Math.floor(Math.random() * fx.braziers.length)];
          this._spawnSmokePuff(this.l3SmokeLayer, this._l3Smoke, bz, {
            scale: 0.72, driftX: 0.38, riseSpeed: 14.0, maxLife: 3.4, expand: 3.0, maxAlpha: 0.09, curlAmp: 6.5, spreadPx: 6, underglow: true,
          });
        }
        this._l3EmberTimer += dtSec;
        if (this._l3EmberTimer >= 0.18) {
          this._l3EmberTimer = 0;
          const bz = fx.braziers[Math.floor(Math.random() * fx.braziers.length)];
          this._spawnEmber(this.l3SparkLayer, this._l3Sparks, bz.u, bz.v - 0.012, false, 1.30);
        }
      }
      this._stepSmoke(this.l3SmokeLayer, this._l3Smoke, dtSec, tod, effStorm);
      this._stepSparks(this.l3SparkLayer, this._l3Sparks, dtSec);

      const flameEnv = lerp(0.45, 1.0, smoothstepJS(0.12, 0.88, Math.max(tod.nightFactor, this.wWeights.snow * 0.72, this.wWeights.rain * 0.65, effStorm * 0.85)));
      for (const fl of this._l3Flames) {
        const f1 = Math.sin(this.elapsed * 8.4 + fl.phase);
        const f2 = Math.sin(this.elapsed * 14.2 + fl.phase * 1.9);
        const sway = (f1 * 0.18 + f2 * 0.10) + 0.12 + effStorm * 0.28;
        fl.sp.position.set(fl.baseX + sway * 3.0, fl.baseY - 2.0);
        fl.sp.scale.set(fl.scale * (1.0 - f1 * 0.09), fl.scale * (1.0 + f1 * 0.22 + f2 * 0.12));
        fl.sp.rotation = sway * 0.75;
        fl.sp.alpha = flameEnv * 0.38 * (0.82 + 0.18 * f2);
      }
    }

    _stepRipples(layer, arr, dtSec, tod, masterProg) {
      const ripR = Math.round(lerp(lerp(122, 146, tod.rimStrength), 40, tod.nightFactor));
      const ripG = Math.round(lerp(lerp(152, 124, tod.rimStrength), 62, tod.nightFactor));
      const ripB = Math.round(lerp(lerp(144, 98, tod.rimStrength), 86, tod.nightFactor));
      const tint = (ripR << 16) | (ripG << 8) | ripB;
      for (let i = arr.length - 1; i >= 0; i--) {
        const rp = arr[i];
        rp.life += dtSec;
        if (rp.life >= rp.maxLife || masterProg <= 0.02) {
          layer.removeChild(rp.sp); rp.sp.destroy(); arr.splice(i, 1); continue;
        }
        const t = rp.life / rp.maxLife;
        const scX = lerp(rp.initSc, rp.endSc, Math.pow(t, 0.78));
        rp.sp.scale.set(scX, scX * 0.35);
        rp.sp.alpha = rp.maxAlpha * smoothstepJS(0.0, 0.20, t) * (1.0 - smoothstepJS(0.35, 1.0, t)) * masterProg;
        rp.sp.tint = tint;
      }
    }

    _stepSmoke(layer, arr, dtSec, tod, effStorm) {
      // Dusk coral-gold edge tinting + deep crimson-orange furnace underglow at night!
      const duskAmt = Math.max(0, Math.min(1, tod.rimStrength * 3.2 * (1.0 - tod.nightFactor * 0.45)));
      const smokeR = Math.round(lerp(lerp(150, 212, duskAmt), 42, tod.nightFactor));
      const smokeG = Math.round(lerp(lerp(142, 134, duskAmt), 50, tod.nightFactor));
      const smokeB = Math.round(lerp(lerp(134, 102, duskAmt), 76, tod.nightFactor));
      const glowR = Math.round(lerp(smokeR, 224, smoothstepJS(0.18, 0.85, tod.nightFactor)));
      const glowG = Math.round(lerp(smokeG,  96, smoothstepJS(0.18, 0.85, tod.nightFactor)));
      const glowB = Math.round(lerp(smokeB,  36, smoothstepJS(0.18, 0.85, tod.nightFactor)));
      const windShearMult = 1.0 + effStorm * 2.4;

      for (let i = arr.length - 1; i >= 0; i--) {
        const p = arr[i];
        const zRec = p.zoneId ? this.zones.get(p.zoneId) : null;
        const zProg = p.zoneId
          ? (zRec ? (p.stageGate === 1 ? zRec.s1Progress : (p.stageGate === 2 ? zRec.s2Progress : zRec.progress)) : 0)
          : 1.0;
        p.life += dtSec;
        if (p.life >= p.maxLife || zProg <= 0.02 || (p.isNormalBeacon && this.raidWeight > 0.15)) {
          layer.removeChild(p.sp); p.sp.destroy(); arr.splice(i, 1); continue;
        }
        const t = p.life / p.maxLife;
        const shear = (1.0 + t * (p.isRaid ? 1.55 : 0.85)) * windShearMult;
        const curlX = Math.sin(this.elapsed * 1.65 + t * 5.6 + p.phase) * p.curlAmp * (0.45 + t * 1.15);
        p.sp.x += (p.vx * shear + curlX) * dtSec;
        p.sp.y += (p.vy * (1.0 - t * 0.24 - effStorm * 0.25)) * dtSec;
        p.sp.rotation += p.rotSpeed * dtSec;
        const sc = lerp(p.initSc, p.endSc, Math.pow(t, 0.72));
        p.sp.scale.set(sc * (1.0 + t * (p.isRaid ? 0.45 : 0.24) + effStorm * 0.35), sc * (1.0 - t * 0.06));
        p.sp.alpha = p.maxAlpha * smoothstepJS(0.0, 0.14, t) * (1.0 - smoothstepJS(0.38, 1.0, t)) * zProg;

        if (p.isRaid) {
          // Billowing dark charcoal war-smoke plume with tight, restrained glowing crimson-ember underlit base!
          const fireBase = t < 0.085 ? Math.pow(1.0 - t / 0.085, 1.8) : 0.0;
          const r = Math.round(lerp(18, 178, fireBase));
          const g = Math.round(lerp(15,  54, fireBase));
          const b = Math.round(lerp(18,  16, fireBase));
          p.sp.tint = (r << 16) | (g << 8) | b;
          p.sp.alpha = Math.min(0.84, p.maxAlpha * 1.32) * smoothstepJS(0.0, 0.07, t) * (1.0 - smoothstepJS(0.50, 1.0, t)) * zProg;
        } else {
          const uMix = (p.underglow && t < 0.34) ? (1.0 - t / 0.34) * smoothstepJS(0.18, 0.88, tod.nightFactor) : 0.0;
          const r = Math.round(lerp(smokeR, glowR, uMix));
          const g = Math.round(lerp(smokeG, glowG, uMix));
          const b = Math.round(lerp(smokeB, glowB, uMix));
          p.sp.tint = (r << 16) | (g << 8) | b;
        }
      }
    }

    _stepSparks(layer, arr, dtSec) {
      const checkZones = (arr === this._sparks);
      for (let i = arr.length - 1; i >= 0; i--) {
        const p = arr[i];
        if (checkZones && !this._isSparkActive(p)) {
          layer.removeChild(p.sp); p.sp.destroy(); arr.splice(i, 1); continue;
        }
        if (p.delay > 0) { p.delay -= dtSec; p.sp.visible = false; continue; }
        p.sp.visible = true;
        p.life += dtSec;
        if (p.life >= p.maxLife) { layer.removeChild(p.sp); p.sp.destroy(); arr.splice(i, 1); continue; }
        const t = p.life / p.maxLife;
        const curVx = p.vx + Math.sin(this.elapsed * 4.8 + p.wobble) * 14;
        const curVy = p.vy * (1.0 - t * 0.25);
        p.sp.x += curVx * dtSec; p.sp.y += curVy * dtSec;
        p.sp.rotation = Math.atan2(curVy, curVx) + Math.PI * 0.5;
        const s = p.baseScale * (1.0 - t * 0.45);
        p.sp.scale.set(s * 0.85, s * 1.25);
        const tw = 0.72 + 0.28 * Math.sin(this.elapsed * 14.0 + p.wobble * 3.0);
        p.sp.alpha = p.maxAlpha * tw * smoothstepJS(0.0, 0.12, t) * (1.0 - smoothstepJS(0.45, 1.0, t));
      }
    }

    _updateBirds(dtSec, tod, effStorm, effRain, effRaid, isBaseline) {
      // Flocking birds sandwiched between Plane 1 & Plane 2: visible during day/dusk, auto-hide at night, storm & raid!
      const birdVis = isBaseline ? 0.0
        : (1.0 - smoothstepJS(0.38, 0.68, tod.nightFactor))
          * (1.0 - smoothstepJS(0.15, 0.55, effStorm + effRain * 0.6))
          * (1.0 - smoothstepJS(0.08, 0.42, effRaid || 0));
      const br = Math.round(lerp(56, Math.min(255, tod.fogColor[0] * 255), 0.52));
      const bg = Math.round(lerp(48, Math.min(255, tod.fogColor[1] * 255), 0.52));
      const bb = Math.round(lerp(46, Math.min(255, tod.fogColor[2] * 255), 0.52));
      const birdCol = (br << 16) | (bg << 8) | bb;

      for (const bd of this._birds) {
        if (birdVis <= 0.01) { bd.gfx.visible = false; continue; }
        bd.gfx.visible = true;
        const ang = this.elapsed * bd.speed + bd.phase;
        const bx = (bd.cx + Math.cos(ang) * bd.rx) * this.W;
        const by = (bd.cy + Math.sin(ang) * bd.ry) * this.H;
        const vx = -Math.sin(ang) * bd.rx * bd.speed;
        const glideWave = Math.sin(this.elapsed * 0.62 + bd.phase * 1.7);
        const wingY = (glideWave > -0.10) ? Math.sin(this.elapsed * bd.flapFreq + bd.phase) * bd.size * 0.56 : -bd.size * 0.22;
        const span = bd.size * (0.85 + 0.15 * Math.abs(Math.cos(ang)));
        const g = bd.gfx;
        g.clear();
        g.position.set(bx, by);
        g.rotation = (vx >= 0 ? 1 : -1) * 0.10;
        g.lineStyle(1.7, birdCol, 0.24 * birdVis);
        g.moveTo(-span, wingY);
        g.quadraticCurveTo(-span * 0.45, -bd.size * 0.34, 0, 0);
        g.quadraticCurveTo( span * 0.45, -bd.size * 0.34, span, wingY);
        g.lineStyle(0.9, birdCol, 0.52 * birdVis);
        g.moveTo(-span, wingY);
        g.quadraticCurveTo(-span * 0.45, -bd.size * 0.34, 0, 0);
        g.quadraticCurveTo( span * 0.45, -bd.size * 0.34, span, wingY);
      }
    }

    _updateFestivalLanterns(dtSec, isBaseline) {
      if (isBaseline) {
        this.farLanternLayer.visible = false;
        this.nearLanternLayer.visible = false;
        return;
      }
      this.farLanternLayer.visible = true;
      this.nearLanternLayer.visible = true;

      if (this.festivalWeight > 0.2) {
        this._lanternTimer += dtSec;
        if (this._lanternTimer >= 0.26 && this._lanterns.length < 52) {
          this._lanternTimer = 0;
          this._spawnFestivalLantern(0);
        }
      }
      for (let i = this._lanterns.length - 1; i >= 0; i--) {
        const l = this._lanterns[i];
        l.life += dtSec;
        if (l.life >= l.maxLife || (this.festivalWeight < 0.02 && l.life > 1.2)) {
          l.parent.removeChild(l.sp); l.sp.destroy(); this._lanterns.splice(i, 1); continue;
        }
        const t = l.life / l.maxLife;
        const swayX = Math.sin(this.elapsed * 0.95 + l.phase) * 10.5;
        l.sp.x += (l.vx + swayX * 0.45) * dtSec;
        l.sp.y += l.vy * (0.85 + 0.25 * (1 - t)) * dtSec;
        // Phase 3: natural altitude perspective scale decay as lanterns ascend into night sky!
        const sc = l.baseSc * lerp(1.0, 0.46, Math.pow(t, 0.85));
        l.sp.scale.set(sc);
        l.sp.rotation = Math.sin(this.elapsed * 1.15 + l.phase) * 0.09;
        const flick = 0.90 + 0.10 * Math.sin(this.elapsed * 6.5 + l.phase * 2.0);
        const env = smoothstepJS(0.0, 0.10, t) * (1.0 - smoothstepJS(0.76, 1.0, t));
        l.sp.alpha = Math.min(0.98, env * flick * Math.max(0.15, this.festivalWeight));
      }
    }

    _updateL3SkyLanterns(dtSec, isBaseline) {
      if (!this.l3FarLanternLayer) return;
      const show = !isBaseline && this.l3SkyLayer && this.l3SkyLayer.visible && this.festivalWeight > 0.02;
      this.l3FarLanternLayer.visible = show;
      if (!show) {
        if (this._l3SkyLanterns && this._l3SkyLanterns.length && this.festivalWeight < 0.01) {
          for (const l of this._l3SkyLanterns) {
            this.l3FarLanternLayer.removeChild(l.sp);
            l.sp.destroy();
          }
          this._l3SkyLanterns.length = 0;
        }
        return;
      }
      if (!this._l3SkyLanterns) this._l3SkyLanterns = [];
      this._l3LanternTimer = (this._l3LanternTimer || 0) + dtSec;
      while (this._l3SkyLanterns.length < 10 && this._l3LanternTimer >= 0.35) {
        this._l3LanternTimer = 0;
        const sp = new PIXI.Sprite(this.texLantern);
        sp.anchor.set(0.5);
        const startU = 0.16 + Math.random() * 0.68;
        const startV = 0.14 + Math.random() * 0.05;
        const baseSc = 0.068 + Math.random() * 0.048;
        sp.position.set(startU * this.W, startV * this.H);
        sp.scale.set(baseSc);
        sp.tint = [0xfff8e6, 0xffe8c0, 0xffd89c][Math.floor(Math.random() * 3)];
        this.l3FarLanternLayer.addChild(sp);
        this._l3SkyLanterns.push({
          sp, baseSc, life: 0, maxLife: 9.0 + Math.random() * 6.0,
          vx: (Math.random() - 0.42) * 8.0, vy: -(7.5 + Math.random() * 6.5),
          phase: Math.random() * 6.28,
        });
      }
      for (let i = this._l3SkyLanterns.length - 1; i >= 0; i--) {
        const l = this._l3SkyLanterns[i];
        l.life += dtSec;
        if (l.life >= l.maxLife || l.sp.y < -12) {
          this.l3FarLanternLayer.removeChild(l.sp);
          l.sp.destroy();
          this._l3SkyLanterns.splice(i, 1);
          continue;
        }
        const t = l.life / l.maxLife;
        l.sp.x += (l.vx + Math.sin(this.elapsed * 0.9 + l.phase) * 5.0) * dtSec;
        l.sp.y += l.vy * dtSec;
        l.sp.scale.set(l.baseSc * lerp(1.0, 0.55, t));
        const flick = 0.90 + 0.10 * Math.sin(this.elapsed * 6.4 + l.phase * 2.0);
        l.sp.alpha = smoothstepJS(0.0, 0.14, t) * (1.0 - smoothstepJS(0.75, 1.0, t)) * flick * this.festivalWeight;
      }
    }

    _updateWeatherParticles(dtSec, tod, wRain, wStorm, wSnow, wAutumn, lFlash, renderL2, renderL3) {
      const rainPow = Math.max(wRain, wStorm);
      const activeMode = (wSnow > 0.25) ? 'snow' : (rainPow > 0.25 ? 'rain' : (wAutumn > 0.25 ? 'autumn' : 'dust'));
      const masterA = activeMode === 'snow' ? wSnow : (activeMode === 'rain' ? rainPow : (activeMode === 'autumn' ? wAutumn : (1.0 - smoothstepJS(0.45, 0.85, tod.nightFactor)) * 0.35));

      const rainTint = lFlash > 0.1
        ? 0xcce2ff
        : ((Math.round(lerp(182, 96, tod.nightFactor)) << 16) | (Math.round(lerp(202, 124, tod.nightFactor)) << 8) | Math.round(lerp(224, 174, tod.nightFactor)));
      const snowTint = ((Math.round(lerp(240, 148, tod.nightFactor)) << 16) | (Math.round(lerp(246, 174, tod.nightFactor)) << 8) | Math.round(lerp(255, 224, tod.nightFactor)));

      const W = this.W, H = this.H;
      for (const p of this._weatherParts) {
        const tierScale = p.depthTier === 0 ? 0.50 : (p.depthTier === 1 ? 0.90 : 1.48);
        if (masterA < 0.02 || (activeMode === 'dust' && p.depthTier !== 1)) {
          p.spL2.visible = false; p.spL3.visible = false;
          continue;
        }

        if (activeMode === 'rain') {
          const isStorm = wStorm > 0.4;
          const slant = isStorm ? 0.44 : 0.20;
          const vy = (isStorm ? 840 : 560) * tierScale * p.spdVar;
          const vx = vy * slant;
          p.x += vx * dtSec; p.y += vy * dtSec;
          if (p.y > H + 60) { p.y = -50; p.x = Math.random() * (W + 280) - 200; }
          if (p.x > W + 120) p.x -= (W + 280);

          const rot = -Math.atan2(vx, vy);
          const scX = (0.14 + 0.10 * tierScale) * p.sizeVar;
          const scY = (isStorm ? 1.12 : 0.78) * tierScale * p.sizeVar;
          const al = masterA * (p.depthTier === 0 ? 0.14 : (p.depthTier === 1 ? 0.26 : 0.20)) * (1.0 + lFlash * 0.28);
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = this.texRain; p.spL2.blendMode = PIXI.BLEND_MODES.NORMAL;
            p.spL2.position.set(p.x, p.y); p.spL2.scale.set(scX, scY); p.spL2.rotation = rot; p.spL2.tint = rainTint; p.spL2.alpha = Math.min(0.54, al);
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = this.texRain; p.spL3.blendMode = PIXI.BLEND_MODES.NORMAL;
            p.spL3.position.set(p.x, p.y); p.spL3.scale.set(scX * 1.08, scY * 1.08); p.spL3.rotation = rot; p.spL3.tint = rainTint; p.spL3.alpha = Math.min(0.54, al);
          }
        } else if (activeMode === 'snow') {
          const vy = 44 * tierScale * p.spdVar;
          const sway = Math.sin(this.elapsed * (1.3 + p.depthTier * 0.4) + p.seed) * 24 * tierScale;
          const vx = (28 * tierScale) + sway;
          p.x += vx * dtSec; p.y += vy * dtSec;
          if (p.y > H + 40) { p.y = -35; p.x = Math.random() * (W + 160) - 80; }
          if (p.x > W + 90) p.x -= (W + 180);
          if (p.x < -90) p.x += (W + 180);

          const tex = (p.depthTier === 2) ? this.texSnowBokeh : this.texSnowSharp;
          // Refined natural snowflake scale (crisp organic flakes, zero oversized blurry polka dots!)
          const sc = (p.depthTier === 0 ? 0.16 : (p.depthTier === 1 ? 0.28 : 0.48)) * p.sizeVar;
          const al = masterA * (p.depthTier === 0 ? 0.40 : (p.depthTier === 1 ? 0.70 : 0.42));
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = tex; p.spL2.blendMode = PIXI.BLEND_MODES.NORMAL;
            p.spL2.position.set(p.x, p.y); p.spL2.scale.set(sc); p.spL2.rotation = p.seed + this.elapsed * 0.5; p.spL2.tint = snowTint; p.spL2.alpha = al;
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = tex; p.spL3.blendMode = PIXI.BLEND_MODES.NORMAL;
            p.spL3.position.set(p.x, p.y); p.spL3.scale.set(sc * 1.14); p.spL3.rotation = p.seed + this.elapsed * 0.5; p.spL3.tint = snowTint; p.spL3.alpha = al;
          }
        } else if (activeMode === 'autumn') {
          const vy = 32 * tierScale * p.spdVar;
          const flutter = Math.sin(this.elapsed * 2.6 + p.seed) * 34 * tierScale;
          const vx = 62 * tierScale * p.spdVar + flutter;
          p.x += vx * dtSec; p.y += vy * dtSec;
          if (p.y > H + 40 || p.x > W + 90) {
            p.y = Math.random() < 0.5 ? -25 : Math.random() * H * 0.72;
            p.x = Math.random() < 0.5 ? Math.random() * W : -40;
          }
          const tumble = Math.cos(this.elapsed * 3.8 + p.seed * 1.7);
          const sc = (p.depthTier === 0 ? 0.19 : (p.depthTier === 1 ? 0.34 : 0.56)) * p.sizeVar;
          const rot = Math.sin(this.elapsed * 2.1 + p.seed) * 1.8 + p.seed;
          const al = masterA * (p.depthTier === 0 ? 0.52 : (p.depthTier === 1 ? 0.84 : 0.78)) * lerp(1.0, 0.35, tod.nightFactor);
          const lTex = this.texLeafList[p.leafVariant];
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = lTex; p.spL2.blendMode = PIXI.BLEND_MODES.NORMAL;
            p.spL2.position.set(p.x, p.y); p.spL2.scale.set(sc, sc * (0.38 + 0.62 * Math.abs(tumble))); p.spL2.rotation = rot; p.spL2.tint = p.leafTint; p.spL2.alpha = al;
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = lTex; p.spL3.blendMode = PIXI.BLEND_MODES.NORMAL;
            p.spL3.position.set(p.x, p.y); p.spL3.scale.set(sc * 1.15, sc * 1.15 * (0.38 + 0.62 * Math.abs(tumble))); p.spL3.rotation = rot; p.spL3.tint = p.leafTint; p.spL3.alpha = al;
          }
        } else {
          // Clear weather: subtle warm floating sunlit dust motes
          p.x += (12 + Math.sin(this.elapsed * 0.7 + p.seed) * 8) * dtSec;
          p.y += (-4 + Math.cos(this.elapsed * 0.6 + p.seed) * 6) * dtSec;
          if (p.x > W + 30) p.x = -20;
          if (p.y < -20) p.y = H + 15;
          if (p.y > H + 20) p.y = -15;
          const tw = 0.55 + 0.45 * Math.sin(this.elapsed * 2.2 + p.seed);
          const sc = 0.14 * p.sizeVar;
          const al = masterA * tw * 0.55;
          if (renderL2) {
            p.spL2.visible = true; p.spL2.texture = this.texSpark; p.spL2.blendMode = PIXI.BLEND_MODES.ADD;
            p.spL2.position.set(p.x, p.y); p.spL2.scale.set(sc); p.spL2.rotation = 0; p.spL2.tint = 0xffe4a0; p.spL2.alpha = al;
          }
          if (renderL3) {
            p.spL3.visible = true; p.spL3.texture = this.texSpark; p.spL3.blendMode = PIXI.BLEND_MODES.ADD;
            p.spL3.position.set(p.x, p.y); p.spL3.scale.set(sc * 1.2); p.spL3.rotation = 0; p.spL3.tint = 0xffe4a0; p.spL3.alpha = al;
          }
        }
      }
    }

    warmupEffects(steps = 45) {
      for (let i = 0; i < steps; i++) {
        this.step(0.08, true);
      }
      this.step(0.016, false);
    }

    destroy() {
      if (this._destroyed) return;
      this._destroyed = true;
      if (this._cleanupListeners) this._cleanupListeners();
      if (this.app && this._tickerFn) this.app.ticker.remove(this._tickerFn);
      if (this.app) {
        const gl = this.app.renderer && this.app.renderer.gl;
        this.app.destroy(true, { children: true, texture: true, baseTexture: true });
        if (gl && typeof gl.getExtension === 'function') {
          const lc = gl.getExtension('WEBGL_lose_context');
          if (lc) { try { lc.loseContext(); } catch (_) {} }
        }
        this.app = null;
      }
    }
  }

  global.StarfireCinemaExpEngine = StarfireCinemaExpEngine;
  global.StarfireCinemaProxyExpEngine = StarfireCinemaExpEngine;
})(window);
