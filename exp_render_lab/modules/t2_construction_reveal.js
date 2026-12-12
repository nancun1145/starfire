/**
 * Starfire WebGL2 Render Lab — T2: Era-Adaptive Construction Reveal Shader
 * ========================================================================
 * Strictly isolated module inside exp_render_lab/modules/.
 * Registers window.StarfireRenderLabModules.T2.
 *
 * Features:
 * - 1.5s GPU construction growth (durationSec: 1.5) for L2 zone transitions S0 -> S1 -> S2
 * - Dual era-adaptive visual styles via uT2Style:
 *     0.0 = Classical Bronze / Iron Masonry:
 *           bottom-to-top rise driven by (1.0 - loc.y) + zone depth relief
 *           (1.0 - unpackRG16(zoneDepth)) + stepped 26-course masonry quantization
 *           + organic painterly FBM brushstroke noise + warm billowing limestone
 *           dust clouds + high-freq forge/chisel sparks + golden completion rim sweep
 *           (progress 0.78..0.99, fading to exact 0.0 at >= 0.999 for bit-clean 100%).
 *     1.0 = Sci-Fi Orbital / Fusion Hologram:
 *           cyan-blue 3D holographic wireframe blueprint above rising solidification
 *           front (isometric diagonal grid + horizontal scanlines + 3x3 Sobel edge
 *           extraction on uZoneTex luminance & uZoneDepth + silhouette contour +
 *           translucent holographic fill + animated vertical scan pulse), razor-sharp
 *           electric cyan-white plasma scan band at solidification front, and trailing
 *           cyan energy circuitry veins (structural edges + hexagonal grid) below front,
 *           smoothly fading into bit-clean solid architecture at progress >= 0.999.
 * - Clean fallback to original radial evalRevealMask when uT2Enabled < 0.5.
 * - Skyline cutout helper (evalCutoutT2MaskGLSL) and emissive helper (APPLY_T2_EMISSIVE_GLSL)
 *   so Sci-Fi holographic blueprints are never clipped by sky cutout and catch HDR bloom
 *   at all times of day.
 *
 * All GLSL strictly adheres to GLSL ES 1.00 (PixiJS v7 PIXI.Shader.from / WebGL2).
 */
(function (global) {
  'use strict';

  const root = (global.StarfireRenderLabModules = global.StarfireRenderLabModules || {});

  const DURATION_SEC = 1.5;
  const STYLES = Object.freeze({
    CLASSICAL: 0,
    SCIFI: 1,
  });

  // Exact match to js/world/painterly_cinema_exp.js GLSL_NOISE & REVEAL_MASK_FN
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

  // Shared T2 growth field evaluators used by BOTH CHANNEL_COMP_FRAG_T2 & DEPTH_COMP_FRAG_T2
  // so albedo, normal, emissive, water, wind, and depth composites stay 100% locked in sync.
  const T2_REVEAL_CORE_GLSL = `
    float evalT2ClassicalMask(vec2 loc, float zDepth, float progress, float seed, out float distFront, out float activeEnv) {
      if (progress >= 0.999) {
        distFront = -1.0;
        activeEnv = 0.0;
        return 1.0;
      }
      if (progress <= 0.001) {
        distFront = 1.0;
        activeEnv = 0.0;
        return 0.0;
      }
      float riseY = clamp(1.0 - loc.y, 0.0, 1.0);
      float courseRow = floor(riseY * 26.0);
      float steppedY = courseRow / 26.0;
      float masonryY = mix(riseY, steppedY, 0.56);
      float depthRelief = clamp(1.0 - zDepth, 0.0, 1.0);
      float brickCol = floor(loc.x * 34.0 + mod(courseRow, 2.0) * 0.5);
      float brickJitter = (hash21(vec2(brickCol, courseRow + seed * 13.7)) - 0.5) * 0.038;
      float brushN = fbm2(loc * vec2(8.5, 6.5) + vec2(seed * 7.3, seed * 3.1));
      float field = masonryY * 0.72 + depthRelief * 0.14 + brushN * 0.15 + brickJitter;
      float front = mix(-0.10, 1.18, progress);
      distFront = field - front;
      activeEnv = smoothstep(0.001, 0.075, progress) * smoothstep(0.999, 0.91, progress);
      return smoothstep(0.055, -0.045, distFront);
    }

    float evalT2ScifiMask(vec2 loc, float zDepth, float progress, out float distFront, out float activeEnv) {
      if (progress >= 0.999) {
        distFront = -1.0;
        activeEnv = 0.0;
        return 1.0;
      }
      if (progress <= 0.001) {
        distFront = 1.0;
        activeEnv = 0.0;
        return 0.0;
      }
      float riseY = clamp(1.0 - loc.y, 0.0, 1.0);
      float depthRelief = clamp(1.0 - zDepth, 0.0, 1.0);
      float sField = riseY + depthRelief * 0.045;
      float front = mix(-0.08, 1.12, progress);
      distFront = sField - front;
      activeEnv = smoothstep(0.001, 0.055, progress) * smoothstep(0.999, 0.945, progress);
      return smoothstep(0.024, -0.016, distFront);
    }

    float evalHexCircuitEdge(vec2 p) {
      vec2 r = vec2(1.0, 1.7320508);
      vec2 h = r * 0.5;
      vec2 a = mod(p, r) - h;
      vec2 b = mod(p - h, r) - h;
      vec2 gv = (dot(a, a) < dot(b, b)) ? a : b;
      float edgeD = max(abs(gv.x), dot(abs(gv), vec2(0.5, 0.8660254)));
      return smoothstep(0.425, 0.492, edgeD);
    }
  `;

  /**
   * Drop-in replacement for CHANNEL_COMP_FRAG.
   * Accepts all original uniforms plus:
   *   uZoneDepth (sampler2D), uT2Enabled (float), uT2Style (float: 0.0 classical, 1.0 scifi),
   *   uTime (float), uZoneTexel (vec2)
   */
  const CHANNEL_COMP_FRAG_T2 = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uPrevTex;
    uniform sampler2D uZoneTex;
    uniform sampler2D uZoneDepth;
    uniform vec4  uZoneRect;
    uniform float uProgress;
    uniform float uSeed;
    uniform int   uMode;
    uniform float uT2Enabled;
    uniform float uT2Style;
    uniform float uTime;
    uniform vec2  uZoneTexel;

    ${GLSL_NOISE}
    ${REVEAL_MASK_FN}
    ${T2_REVEAL_CORE_GLSL}

    // 3x3 Sobel structural edge extractor on uZoneTex luminance + uZoneDepth + silhouette alpha.
    // Uses 756p-aligned texel step for uZoneDepth so 2.7K hd2k albedo passes keep full depth-edge contrast.
    // Constant loop bounds & explicit floats for strict GLSL ES 1.00 compliance.
    float evalT2SobelEdges(vec2 loc, vec2 tx, vec2 dTx, bool useTexLum) {
      float gxL = 0.0, gyL = 0.0;
      float gxD = 0.0, gyD = 0.0;
      float gxA = 0.0, gyA = 0.0;

      for (int iy = -1; iy <= 1; iy++) {
        for (int ix = -1; ix <= 1; ix++) {
          if (ix == 0 && iy == 0) continue;
          float fx = float(ix);
          float fy = float(iy);
          float wx = fx * (2.0 - abs(fy));
          float wy = fy * (2.0 - abs(fx));

          vec2 dUv = clamp(loc + vec2(fx, fy) * dTx, vec2(0.002), vec2(0.998));
          vec4 dSample = texture2D(uZoneDepth, dUv);
          float dVal = unpackRG16(dSample.rgb);
          gxD += dVal * wx;
          gyD += dVal * wy;
          gxA += dSample.a * wx;
          gyA += dSample.a * wy;

          if (useTexLum) {
            vec2 cUv = clamp(loc + vec2(fx, fy) * tx, vec2(0.002), vec2(0.998));
            vec4 cSample = texture2D(uZoneTex, cUv);
            float lVal = dot(cSample.rgb, vec3(0.299, 0.587, 0.114)) * cSample.a;
            gxL += lVal * wx;
            gyL += lVal * wy;
          }
        }
      }

      float dMag = length(vec2(gxD, gyD));
      float aMag = length(vec2(gxA, gyA));
      float dEdge = smoothstep(0.007, 0.048, dMag);
      float aEdge = smoothstep(0.20, 0.95, aMag);

      if (useTexLum) {
        float lMag = length(vec2(gxL, gyL));
        float lEdge = smoothstep(0.16, 0.68, lMag);
        return clamp(max(aEdge * 1.15, max(dEdge * 1.10, lEdge * 0.92)), 0.0, 1.0);
      }
      return clamp(max(aEdge * 1.22, dEdge * 1.32), 0.0, 1.0);
    }

    void main(void) {
      vec4 prev = texture2D(uPrevTex, vUv);
      vec2 loc = (vUv - uZoneRect.xy) / max(uZoneRect.zw, vec2(0.0001));
      if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0 || uProgress <= 0.001) {
        gl_FragColor = prev;
        return;
      }

      vec4 zt = texture2D(uZoneTex, loc);

      // --- LEGACY FALLBACK (uT2Enabled < 0.5) ---
      if (uT2Enabled < 0.5) {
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
        return;
      }

      // --- BIT-CLEAN 100% COMPLETION FAST PATH ---
      if (uProgress >= 0.999) {
        float aFull = clamp(zt.a, 0.0, 1.0);
        if (uMode == 0) {
          gl_FragColor = vec4(clamp(mix(prev.rgb, zt.rgb, aFull), 0.0, 1.0), 1.0);
        } else if (uMode == 1) {
          vec3 nPrev = prev.rgb * 2.0 - 1.0;
          vec3 nZone = zt.rgb * 2.0 - 1.0;
          vec3 nOut = normalize(mix(nPrev, nZone, aFull));
          gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
        } else if (uMode == 2) {
          gl_FragColor = vec4(clamp(mix(prev.rgb, zt.rgb, aFull), 0.0, 1.0), 1.0);
        } else {
          float wBlend = smoothstep(0.18, 0.52, aFull);
          gl_FragColor = vec4(mix(prev.rgb, zt.rgb, wBlend), 1.0);
        }
        return;
      }

      vec4 zd = texture2D(uZoneDepth, loc);
      float zDepth = unpackRG16(zd.rgb);
      float zoneAlpha = max(zt.a, zd.a);
      vec2 baseDepthTx = vec2(1.0 / max(uZoneRect.z * 1344.0, 128.0), 1.0 / max(uZoneRect.w * 756.0, 128.0));
      vec2 tx = (uZoneTexel.x > 0.00001 && uZoneTexel.y > 0.00001)
        ? clamp(uZoneTexel, vec2(0.0004), vec2(0.015))
        : baseDepthTx;
      vec2 dTx = clamp(max(tx, baseDepthTx), vec2(0.0006), vec2(0.015));
      float riseY = clamp(1.0 - loc.y, 0.0, 1.0);

      // =====================================================================
      // MODE A: CLASSICAL BRONZE / IRON MASONRY (uT2Style < 0.5)
      // =====================================================================
      if (uT2Style < 0.5) {
        float distFront = 0.0;
        float activeEnv = 0.0;
        float rMask = evalT2ClassicalMask(loc, zDepth, uProgress, uSeed, distFront, activeEnv);
        float a = clamp(zt.a * rMask, 0.0, 1.0);

        if (uMode == 1) {
          vec3 nPrev = prev.rgb * 2.0 - 1.0;
          vec3 nZone = zt.rgb * 2.0 - 1.0;
          vec3 nOut = normalize(mix(nPrev, nZone, a));
          gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
          return;
        }
        if (uMode == 3) {
          float wBlend = smoothstep(0.18, 0.52, a);
          gl_FragColor = vec4(mix(prev.rgb, zt.rgb, wBlend), 1.0);
          return;
        }

        // Active rising masonry front band
        float edgeBand = exp(-pow(distFront / 0.062, 2.0)) * activeEnv;

        // Animated billowing limestone dust clouds (curl-warped FBM along rising front)
        vec2 dustUv = loc * vec2(11.5, 9.2) + vec2(uTime * 0.28 + uSeed * 2.1, uTime * 0.58);
        float curlX = fbm2(dustUv) - 0.5;
        float curlY = fbm2(dustUv + vec2(5.2, 1.7)) - 0.5;
        float dustN = fbm2(dustUv * 1.45 + vec2(curlX, curlY) * 1.85);
        float dustBand = exp(-pow((distFront - 0.022) / 0.095, 2.0)) * activeEnv;
        float dustAlpha = clamp(dustBand * smoothstep(0.24, 0.78, dustN) * zoneAlpha * 0.72, 0.0, 0.76);
        vec3 dustCol = vec3(0.88, 0.76, 0.58) * (0.84 + 0.30 * dustN);

        // Bright glowing forge / chisel sparks right along the rising front
        vec2 sparkGrid = loc * vec2(78.0, 56.0) + vec2(sin(uTime * 3.4 + loc.y * 18.0) * 0.65, uTime * 11.2);
        vec2 sCell = floor(sparkGrid);
        vec2 sF = fract(sparkGrid) - 0.5;
        float sTick = floor(uTime * 14.0) * 0.13;
        float sRnd = hash21(sCell + vec2(sTick + uSeed * 5.7, uSeed * 9.1));
        float sSpark = step(0.82, sRnd) * exp(-dot(sF, sF) * 24.0) * (0.65 + 0.35 * sin(uTime * 28.0 + sRnd * 40.0));
        float sparkBand = exp(-pow(distFront / 0.036, 2.0)) * activeEnv * zoneAlpha;
        float sparkInt = sparkBand * (sSpark * 1.55 + edgeBand * 0.22);
        vec3 sparkCol = vec3(1.85, 0.96, 0.28);

        // Golden completion rim sweep across freshly finished architecture (progress 0.78..0.99 -> exact 0 at >=0.999)
        float sweepPhase = clamp((uProgress - 0.78) / 0.21, 0.0, 1.0);
        float sweepEnv = sin(sweepPhase * 3.14159265) * step(0.78, uProgress) * smoothstep(0.999, 0.965, uProgress);
        float sweepPos = mix(-0.08, 1.08, sweepPhase);
        float sweepWave = exp(-pow((riseY - sweepPos) / 0.082, 2.0)) * sweepEnv * zoneAlpha * rMask;
        float rimAccent = 0.45;
        if (sweepWave > 0.01) {
          float structEdge = evalT2SobelEdges(loc, tx, dTx, (uMode == 0));
          rimAccent = 0.42 + 0.68 * structEdge;
        }
        float sweepGlow = sweepWave * rimAccent;

        if (uMode == 0) {
          vec3 col = mix(prev.rgb, zt.rgb, a);
          // Warm freshly cut stone edge highlight
          col += vec3(0.96, 0.78, 0.46) * (edgeBand * zoneAlpha * 0.22);
          // Billowing limestone dust cloud
          col = mix(col, dustCol, dustAlpha);
          // Forge & chisel sparks + golden completion sweep
          col += sparkCol * (sparkInt * 0.62);
          col += vec3(1.18, 0.88, 0.38) * (sweepGlow * 0.44);
          gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
        } else {
          // uMode == 2: HDR bloom-catching sparks + golden completion sweep
          vec3 emi = mix(prev.rgb, zt.rgb, a);
          emi += vec3(1.0, 0.62, 0.18) * clamp(sparkInt * 0.95, 0.0, 1.0);
          emi += vec3(1.0, 0.76, 0.24) * clamp(sweepGlow * 0.85, 0.0, 1.0);
          gl_FragColor = vec4(clamp(emi, 0.0, 1.0), 1.0);
        }
        return;
      }

      // =====================================================================
      // MODE B: SCI-FI ORBITAL / FUSION HOLOGRAM (uT2Style >= 0.5)
      // =====================================================================
      float distFront = 0.0;
      float activeEnv = 0.0;
      float solidMask = evalT2ScifiMask(loc, zDepth, uProgress, distFront, activeEnv);
      float aSolid = clamp(zt.a * solidMask, 0.0, 1.0);

      if (uMode == 1) {
        vec3 nPrev = prev.rgb * 2.0 - 1.0;
        vec3 nZone = zt.rgb * 2.0 - 1.0;
        vec3 nOut = normalize(mix(nPrev, nZone, aSolid));
        gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
        return;
      }
      if (uMode == 3) {
        float wBlend = smoothstep(0.18, 0.52, aSolid);
        gl_FragColor = vec4(mix(prev.rgb, zt.rgb, wBlend), 1.0);
        return;
      }

      // Uniform screen-pixel isometric blueprint coordinates
      vec2 zonePxSize = vec2(max(uZoneRect.z * 1344.0, 160.0), max(uZoneRect.w * 756.0, 120.0));
      vec2 isoP = (loc * zonePxSize) / 16.0;

      // 3x3 Sobel structural wireframe (uZoneTex luminance + uZoneDepth + silhouette alpha)
      float wireEdge = evalT2SobelEdges(loc, tx, dTx, (uMode == 0));

      // Above solidification front: translucent cyan-blue 3D holographic wireframe blueprint
      float holoPresence = smoothstep(0.06, 0.20, zoneAlpha) * (1.0 - solidMask) * activeEnv;
      float isoA = abs(fract(isoP.x * 0.5 + isoP.y * 0.8660254) - 0.5);
      float isoB = abs(fract(isoP.x * 0.5 - isoP.y * 0.8660254) - 0.5);
      float isoGrid = max(smoothstep(0.070, 0.014, isoA), smoothstep(0.070, 0.014, isoB));

      float pxY = loc.y * zonePxSize.y;
      float scanLine = 0.62 + 0.38 * sin(pxY * 1.65 - uTime * 9.5);
      float fineScan = smoothstep(0.74, 0.98, 0.5 + 0.5 * sin(pxY * 2.40 - uTime * 13.0));
      float pulsePos = fract(uTime * 0.72 + uSeed * 0.37);
      float scanPulse = exp(-pow((riseY - pulsePos) / 0.075, 2.0));
      float holoFlicker = 0.92 + 0.08 * sin(uTime * 19.0 + loc.y * 26.0);

      // Razor-sharp bright electric cyan-white plasma scan band right at solidification front
      float plasmaCore = exp(-pow(distFront / 0.014, 2.0));
      float plasmaHalo = exp(-pow(distFront / 0.050, 2.0));
      float plasmaRipple = 0.86 + 0.14 * sin(loc.x * 84.0 + uTime * 24.0);
      float plasmaVis = smoothstep(0.05, 0.18, zoneAlpha) * activeEnv * plasmaRipple;

      // Trailing cyan energy circuitry veins immediately below solidification front (inside newly solid masonry)
      float trailDist = max(0.0, -distFront);
      float trailBand = exp(-pow(trailDist / 0.175, 2.0)) * solidMask * smoothstep(0.999, 0.90, uProgress) * smoothstep(0.001, 0.07, uProgress);
      float hexLines = evalHexCircuitEdge(isoP * 1.15);
      float veinFlow = 0.64 + 0.36 * sin(uTime * 8.5 - riseY * 24.0 + isoP.x * 2.4);
      float veinStr = clamp(max(wireEdge * 0.96, hexLines * 0.74) * trailBand * veinFlow * zoneAlpha, 0.0, 1.0);

      vec3 holoFillCol = vec3(0.04, 0.36, 0.62);
      vec3 holoWireCol = vec3(0.18, 0.88, 1.0);
      vec3 plasmaCoreCol = vec3(0.72, 0.98, 1.0);

      if (uMode == 0) {
        vec3 col = mix(prev.rgb, zt.rgb, aSolid);

        // Blend translucent holographic interior + bright wireframe + isometric blueprint grid + scan pulse
        if (holoPresence > 0.005) {
          float fillA = clamp(holoPresence * (0.34 + 0.16 * scanPulse) * scanLine, 0.0, 0.62);
          col = mix(col, holoFillCol * (0.85 + 0.45 * scanPulse), fillA);
          float wireNet = clamp(max(wireEdge * 1.15, max(isoGrid * 0.54, fineScan * 0.28)), 0.0, 1.0);
          vec3 wireRgb = mix(holoWireCol, vec3(0.56, 0.96, 1.0), clamp(scanPulse * 0.70 + wireEdge * 0.35, 0.0, 1.0));
          col += wireRgb * (wireNet * holoPresence * (0.88 + 0.35 * scanPulse) * holoFlicker);
        }

        // Trailing cyan circuitry veins on newly solidified masonry
        col += vec3(0.14, 0.86, 1.0) * (veinStr * 0.85);

        // Razor-sharp electric cyan-white plasma solidification front (controlled bloom peak!)
        col += vec3(0.12, 0.80, 1.0) * (plasmaHalo * plasmaVis * 0.44);
        col += plasmaCoreCol * (plasmaCore * plasmaVis * 0.88);

        gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
      } else {
        // uMode == 2: Strong cyan emissive so HDR bloom illuminates holographic blueprint, veins & plasma scanline!
        // Keep B significantly above R (B - R > 0.20) so cool cyan bloom & daytime T2 emissive gate catch cleanly.
        vec3 emi = mix(prev.rgb, zt.rgb, aSolid);

        float wireEmi = clamp(max(wireEdge * 1.15, max(isoGrid * 0.48, fineScan * 0.22)), 0.0, 1.0);
        vec3 holoEmi = holoWireCol * (holoPresence * (0.14 * scanLine + wireEmi * (0.60 + 0.25 * scanPulse)) * holoFlicker);
        vec3 veinEmi = vec3(0.10, 0.80, 1.0) * (veinStr * 0.68);
        vec3 plasmaEmi = vec3(0.10, 0.76, 1.0) * (plasmaHalo * plasmaVis * 0.44)
                       + vec3(0.36, 0.90, 1.0) * (plasmaCore * plasmaVis * 0.72);

        emi += holoEmi + veinEmi + plasmaEmi;
        gl_FragColor = vec4(clamp(emi, 0.0, 1.0), 1.0);
      }
    }
  `;

  /**
   * Drop-in replacement for DEPTH_COMP_FRAG.
   * Accepts all original uniforms plus:
   *   uT2Enabled (float), uT2Style (float), uTime (float), uZoneTexel (vec2)
   */
  const DEPTH_COMP_FRAG_T2 = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uPrevDepth;
    uniform sampler2D uZoneDepth;
    uniform vec4  uZoneRect;
    uniform float uProgress;
    uniform float uSeed;
    uniform float uT2Enabled;
    uniform float uT2Style;
    uniform float uTime;
    uniform vec2  uZoneTexel;

    ${GLSL_NOISE}
    ${REVEAL_MASK_FN}
    ${T2_REVEAL_CORE_GLSL}

    void main(void) {
      vec4 prev = texture2D(uPrevDepth, vUv);
      vec2 loc = (vUv - uZoneRect.xy) / max(uZoneRect.zw, vec2(0.0001));
      if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0 || uProgress <= 0.001) {
        gl_FragColor = prev;
        return;
      }

      vec4 zd = texture2D(uZoneDepth, loc);
      float dPrev = unpackRG16(prev.rgb);
      float dZone = unpackRG16(zd.rgb);

      float rMask = 0.0;
      if (uT2Enabled < 0.5) {
        float edgeBand = 0.0;
        rMask = evalRevealMask(loc, uProgress, uSeed, edgeBand);
      } else if (uProgress >= 0.999) {
        rMask = 1.0;
      } else if (uT2Style < 0.5) {
        float distFront = 0.0;
        float activeEnv = 0.0;
        rMask = evalT2ClassicalMask(loc, dZone, uProgress, uSeed, distFront, activeEnv);
      } else {
        // Sci-Fi mode: write solid architectural depth strictly below solidification front
        float distFront = 0.0;
        float activeEnv = 0.0;
        rMask = evalT2ScifiMask(loc, dZone, uProgress, distFront, activeEnv);
      }

      float effA = zd.a * rMask;
      float dOut = (effA > 0.34) ? dZone : dPrev;
      gl_FragColor = vec4(packRG16(dOut), 0.0, 1.0);
    }
  `;

  /**
   * Helper GLSL for MIDGROUND_CINEMA_FRAG skyline cutout so that:
   * - When uT2Enabled < 0.5: behaves identically to original evalRevealMask.
   * - When uT2Enabled > 0.5 && uT2Style >= 0.5 (Sci-Fi) and progress is in 0.02..0.99:
   *   keeps the full silhouette unclipped (1.0) so the holographic wireframe blueprint
   *   extending into the sky is NEVER clipped by the Plane-2 skyline cutout!
   * - When uT2Enabled > 0.5 && uT2Style < 0.5 (Classical): matches bottom-to-top masonry
   *   rise + limestone dust cloud envelope cleanly against the sky.
   */
  const evalCutoutT2MaskGLSL = `
    float evalCutoutT2Mask(vec2 localUv, float progress, float seed, float t2Enabled, float t2Style) {
      if (progress >= 0.999) return 1.0;
      if (progress <= 0.001) return 0.0;
      if (t2Enabled < 0.5) {
        float dummyBand = 0.0;
        return evalRevealMask(clamp(localUv, 0.0, 1.0), progress, seed, dummyBand);
      }
      if (t2Style >= 0.5) {
        // Sci-Fi Hologram: keep full skyline silhouette unclipped for progress in [0.02, 0.99]
        return smoothstep(0.002, 0.020, progress);
      }
      // Classical Masonry: bottom-to-top growth envelope matching CHANNEL_COMP_FRAG_T2 + dust band
      float riseY = clamp(1.0 - localUv.y, 0.0, 1.0);
      float steppedY = floor(riseY * 26.0) / 26.0;
      float brushN = fbm2(localUv * vec2(8.5, 6.5) + vec2(seed * 7.3, seed * 3.1));
      float field = mix(riseY, steppedY, 0.56) * 0.72 + brushN * 0.15;
      float front = mix(-0.10, 1.18, progress);
      return clamp(smoothstep(front + 0.13, front - 0.04, field), 0.0, 1.0);
    }

    float evalZoneCutoutT2Weight(float zoneProg, float t2Enabled, float t2Style) {
      if (zoneProg >= 0.999) return 1.0;
      if (zoneProg <= 0.001) return 0.0;
      if (t2Enabled > 0.5 && t2Style >= 0.5 && zoneProg > 0.02 && zoneProg < 0.99) {
        return 1.0;
      }
      if (t2Enabled > 0.5 && t2Style >= 0.5) {
        return smoothstep(0.002, 0.020, zoneProg);
      }
      if (t2Enabled > 0.5) {
        return smoothstep(0.002, 0.080, zoneProg);
      }
      return zoneProg;
    }
  `;

  /**
   * Optional MIDGROUND_CINEMA_FRAG emissive helper so Sci-Fi cyan hologram emissive
   * (where emiSrgb.b > emiSrgb.r + 0.14) radiates true HDR electric cyan & catches bloom
   * at ALL times of day (Dawn, Noon, Dusk, Night) instead of being warmth-shifted or
   * suppressed by daytime winCurve, while classical spark/sweep emissive only boosts
   * when t2TransitionActive > 0.01 (0% impact on steady-state scenes!).
   */
  const APPLY_T2_EMISSIVE_GLSL = `
    vec3 evalT2EmissiveContribution(vec3 emiSrgb, vec3 emiLin, float t2Enabled, float t2Style, float t2TransitionActive, float nightFactor) {
      if (t2Enabled < 0.5) return vec3(0.0);
      if (t2Style >= 0.5) {
        float isHoloCyan = smoothstep(0.14, 0.34, emiSrgb.b - emiSrgb.r);
        if (isHoloCyan > 0.005) {
          float holoGain = mix(1.95, 2.55, nightFactor);
          return emiLin * vec3(0.75, 1.12, 1.32) * (isHoloCyan * holoGain);
        }
      } else if (t2TransitionActive > 0.01) {
        float isGoldSpark = smoothstep(0.26, 0.58, emiSrgb.r - emiSrgb.b) * smoothstep(0.22, 0.52, emiSrgb.g);
        return emiLin * vec3(1.22, 0.78, 0.24) * (isGoldSpark * mix(1.15, 0.55, nightFactor) * t2TransitionActive);
      }
      return vec3(0.0);
    }
  `;

  /**
   * Smoothly steps a zone's transition progress toward target (0 or 1) using T2's 1.5s duration.
   */
  function stepZoneProgress(current, target, dtSec, t2Enabled, durationSec) {
    const dur = (t2Enabled ? (durationSec || DURATION_SEC) : 0.85);
    const step = Math.max(0, dtSec) / Math.max(0.05, dur);
    if (current < target) return Math.min(target, current + step);
    if (current > target) return Math.max(target, current - step);
    return target;
  }

  /**
   * Computes zone texel size [1/w, 1/h] from a Pixi Texture or fallback dimensions.
   */
  function getZoneTexelSize(tex, fallbackW, fallbackH) {
    const w = (tex && tex.baseTexture && tex.baseTexture.realWidth) || (tex && tex.width) || fallbackW || 480;
    const h = (tex && tex.baseTexture && tex.baseTexture.realHeight) || (tex && tex.height) || fallbackH || 260;
    return [1.0 / Math.max(1, w), 1.0 / Math.max(1, h)];
  }

  /**
   * Returns default extra uniforms to merge into compUniforms / depthCompUniforms.
   */
  function createT2UniformDefaults(fallbackDepthTex) {
    return {
      uZoneDepth: fallbackDepthTex || null,
      uT2Enabled: 1.0,
      uT2Style: 0.0,
      uTime: 0.0,
      uZoneTexel: new Float32Array([1.0 / 480.0, 1.0 / 260.0]),
    };
  }

  root.T2 = {
    durationSec: DURATION_SEC,
    styles: STYLES,
    GLSL_NOISE,
    REVEAL_MASK_FN,
    T2_REVEAL_CORE_GLSL,
    CHANNEL_COMP_FRAG_T2,
    DEPTH_COMP_FRAG_T2,
    evalCutoutT2MaskGLSL,
    APPLY_T2_EMISSIVE_GLSL,
    stepZoneProgress,
    getZoneTexelSize,
    createT2UniformDefaults,
  };
})(typeof window !== 'undefined' ? window : globalThis);
