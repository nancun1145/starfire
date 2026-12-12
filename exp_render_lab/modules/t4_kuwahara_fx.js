/**
 * Starfire WebGL2 Render Lab — T4: Localized Anisotropic Kuwahara Brushstroke Unification
 *
 * IRON LAW:
 *   NEVER run Kuwahara on the 2.7K static oil painting!
 *   ONLY run it on the dedicated transparent dynamic FX offscreen buffer `dynamicFXRT`
 *   (1344x756 RGBA8), then composite the oil-painted FX cleanly over `l2HDR` / `l3HDR`.
 *
 * Architecture:
 *   - Uses the single shared PixiJS v7 WebGL2 renderer (zero extra WebGL contexts).
 *   - All GLSL strictly conforms to GLSL ES 1.00 (compatible with PIXI.Shader.from on both
 *     hardware GPU and ANGLE SwiftShader, standard RGBA8 RenderTextures only).
 *   - Pass 1 (`KUWAHARA_TENSOR_FRAG`): Di Zenzo color+alpha Sobel structure tensor (3x3
 *     Gaussian smoothed) -> dominant orientation angle `phi`, anisotropy `A`, and
 *     `maxNeighborhoodAlpha` with aggressive transparent early-out (< 0.004).
 *   - Pass 2 (`KUWAHARA_ANISO_FRAG`): 8-sector generalized Anisotropic Kuwahara filter
 *     (radius r = 2.6 px, strictly in 2.0-3.0 px) stretched along tangent direction,
 *     computed in alpha-weighted unpremultiplied space (zero dark halos), plus directional
 *     impasto oil-paint normal bump & bristle micro-relief (+12% grazing highlight on
 *     thick bright strokes: flames, forked lightning, cresting water foam).
 *   - `LIGHTNING_ONLY_FRAG`: Renders ONLY the forked storm lightning bolt + electric halo
 *     (matching PLANE0_SKY_FRAG) onto transparent premultiplied HDR RGBA for T4 routing.
 */
(function (global) {
  'use strict';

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

  /**
   * LIGHTNING_ONLY_FRAG
   * Renders ONLY the forked storm lightning bolt + electric halo (exact geometry from
   * painterly_cinema_exp.js PLANE0_SKY_FRAG lines 309-342) onto transparent premultiplied
   * Reinhard-HDR RGBA so storm lightning can be routed into dynamicFXRT and painted with
   * impasto oil brushstrokes when T4 is enabled.
   */
  const LIGHTNING_ONLY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform vec2  uParallaxPx;
    uniform float uLightningFlash;
    uniform float uBoltX;
    uniform float uBoltSeed;
    uniform sampler2D uFarMountains;
    uniform sampler2D uCutoutMasks;
    uniform sampler2D uWonderCutout;
    uniform vec2  uSceneSize;
    uniform vec4  uMtnRect;
    uniform vec2  uMidParallaxUv;
    uniform float uOccActive;
    uniform float uQuarryCut;
    uniform float uCenterCut;
    uniform float uWonderCut;

    ${GLSL_NOISE}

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
      if (uLightningFlash <= 0.06 || uv.y >= 0.26 || uv.y < 0.0) {
        gl_FragColor = vec4(0.0);
        return;
      }

      // Strictly respect Plane 1 far mountain (1536x420 overscanned at uMtnRect) & Plane 2 Sun Ziggurat / Citadel skyline
      // so T4 Kuwahara-painted lightning stays 100% behind mountains & buildings (exact Z-order parity with orig!)
      float skyVis = 1.0;
      if (uOccActive > 0.5) {
        vec2 stagePx = vUv * uSceneSize;
        vec2 mtnUv = (stagePx - uMtnRect.xy) / max(uMtnRect.zw, vec2(1.0));
        float mtnA = (mtnUv.x >= 0.0 && mtnUv.x <= 1.0 && mtnUv.y >= 0.0 && mtnUv.y <= 1.0)
          ? texture2D(uFarMountains, mtnUv).a : 0.0;
        vec2 midUv = clamp(vUv - uMidParallaxUv, vec2(0.0), vec2(1.0));
        vec3 cm = texture2D(uCutoutMasks, midUv).rgb;
        float midA = max(cm.r, max(cm.g * uQuarryCut, cm.b * uCenterCut));
        if (uWonderCut > 0.001) {
          midA = max(midA, texture2D(uWonderCutout, midUv).r * uWonderCut);
        }
        skyVis = (1.0 - smoothstep(0.12, 0.48, mtnA)) * (1.0 - smoothstep(0.10, 0.42, midA));
        if (skyVis < 0.01) {
          gl_FragColor = vec4(0.0);
          return;
        }
      }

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
      float boltSum = (coreMain + boltF1 + boltF2 + boltF3) * boltFade * fPow;
      float haloSum = haloMain * boltFade * fPow;

      float outAlpha = clamp(max(boltSum * 1.35, haloSum * 1.55), 0.0, 1.0) * skyVis;
      if (outAlpha < 0.005) {
        gl_FragColor = vec4(0.0);
        return;
      }

      vec3 boltCoreCol = vec3(1.20, 1.32, 2.05);
      vec3 boltHaloCol = vec3(0.42, 0.58, 1.38);
      vec3 hdrCol = (boltCoreCol * boltSum + boltHaloCol * haloSum) * skyVis;
      // Preserve rich unpremultiplied electric chroma across soft halo edge (zero dark halo)
      vec3 unpremulHdr = hdrCol / max(outAlpha, 0.08);
      vec3 enc = encodeHDR(unpremulHdr);
      gl_FragColor = vec4(enc * outAlpha, outAlpha);
    }
  `;

  /**
   * Pass 1: KUWAHARA_TENSOR_FRAG
   * Computes smoothed 2x2 Di Zenzo structure tensor (E, F, G) combining luminance/RGB and
   * alpha silhouettes on dynamicFXRT. Outputs:
   *   R = cos(phi) * 0.5 + 0.5
   *   G = sin(phi) * 0.5 + 0.5
   *   B = Anisotropy A = (lambda1 - lambda2) / (lambda1 + lambda2 + 1e-5)
   *   A = maxNeighborhoodAlpha (gates Pass 2 early-out so untouched pixels are 0-cost!)
   */
  const KUWAHARA_TENSOR_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSrcTex;
    uniform vec2 uTexel;

    vec4 sampleFX(vec2 uv) {
      return texture2D(uSrcTex, clamp(uv, vec2(0.0005), vec2(0.9995)));
    }

    // Combined luminance + alpha signal so flames, lightning, foam, smoke, and dark birds
    // all produce crisp structure tensor gradients along their true silhouettes.
    vec4 fxFeature(vec4 s) {
      float lum = dot(s.rgb, vec3(0.299, 0.587, 0.114));
      return vec4(s.rgb, s.a * 1.15 + lum * 0.35);
    }

    void main(void) {
      // Fast 9-tap neighborhood alpha probe covering the full Kuwahara filter support (~2.6px)
      vec4 c0 = sampleFX(vUv);
      float maxA = c0.a;
      maxA = max(maxA, sampleFX(vUv + vec2( 2.5,  0.0) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2(-2.5,  0.0) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2( 0.0,  2.5) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2( 0.0, -2.5) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2( 1.9,  1.9) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2(-1.9,  1.9) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2( 1.9, -1.9) * uTexel).a);
      maxA = max(maxA, sampleFX(vUv + vec2(-1.9, -1.9) * uTexel).a);

      // Aggressive early-out: 85-95% of 1344x756 pixels have zero dynamic FX!
      if (maxA < 0.004) {
        gl_FragColor = vec4(0.5, 0.5, 0.0, 0.0);
        return;
      }

      // Compute 3x3 Gaussian-smoothed structure tensor (E, F, G) from local Sobel-equivalent
      // central differences: Gaussian(3x3) * CentralDiff == Smoothed Sobel tensor.
      float E = 0.0;
      float F = 0.0;
      float G = 0.0;

      for (int dy = -1; dy <= 1; dy++) {
        float wy = (dy == 0) ? 0.5 : 0.25;
        for (int dx = -1; dx <= 1; dx++) {
          float wx = (dx == 0) ? 0.5 : 0.25;
          float w = wx * wy;
          vec2 baseUv = vUv + vec2(float(dx), float(dy)) * uTexel;

          vec4 sR = sampleFX(baseUv + vec2(uTexel.x, 0.0));
          vec4 sL = sampleFX(baseUv - vec2(uTexel.x, 0.0));
          vec4 sD = sampleFX(baseUv + vec2(0.0, uTexel.y));
          vec4 sU = sampleFX(baseUv - vec2(0.0, uTexel.y));

          maxA = max(maxA, max(max(sR.a, sL.a), max(sD.a, sU.a)));

          vec4 gx = (fxFeature(sR) - fxFeature(sL)) * 0.5;
          vec4 gy = (fxFeature(sD) - fxFeature(sU)) * 0.5;

          E += dot(gx, gx) * w;
          F += dot(gx, gy) * w;
          G += dot(gy, gy) * w;
        }
      }

      // Eigenvalues of symmetric 2x2 structure tensor [[E, F], [F, G]]
      float trace = E + G;
      float diff = E - G;
      float disc = sqrt(max(diff * diff + 4.0 * F * F, 0.0));
      float lambda1 = 0.5 * (trace + disc);
      float lambda2 = max(0.5 * (trace - disc), 0.0);

      // Guard atan(0, 0) for strict GLSL ES 1.00 / SwiftShader numerical safety
      float phi = (abs(2.0 * F) + abs(diff) < 1e-7)
        ? 0.0
        : 0.5 * atan(2.0 * F, diff + 1e-6);
      float A = clamp((lambda1 - lambda2) / (lambda1 + lambda2 + 1e-5), 0.0, 1.0);

      gl_FragColor = vec4(cos(phi) * 0.5 + 0.5, sin(phi) * 0.5 + 0.5, A, clamp(maxA, 0.0, 1.0));
    }
  `;

  /**
   * Pass 2: KUWAHARA_ANISO_FRAG
   * Generalized 8-sector Anisotropic Kuwahara filter (r = 2.6 px, strictly inside 2.0-3.0 px)
   * stretched along brushstroke tangent with anisotropy A, computed in alpha-weighted
   * unpremultiplied space (zero dark halos), plus subtle directional impasto oil-paint
   * normal bump & bristle micro-relief (+12% warm-neutral grazing highlight on thick bright
   * strokes such as flames, lightning forks, and cresting water foam).
   */
  const KUWAHARA_ANISO_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSrcTex;
    uniform sampler2D uTensorTex;
    uniform vec2  uTexel;
    uniform float uRadius;
    uniform float uImpastoStrength;

    ${GLSL_NOISE}

    vec4 sampleFX(vec2 uv) {
      return texture2D(uSrcTex, clamp(uv, vec2(0.0005), vec2(0.9995)));
    }

    void main(void) {
      // Early-out guarantees 0% contamination of untouched 2.7K static painting + huge speed win!
      vec4 tInfo = texture2D(uTensorTex, vUv);
      if (tInfo.a < 0.006) {
        gl_FragColor = vec4(0.0);
        return;
      }

      // Recover dominant gradient direction (cos(phi), sin(phi)) and orthogonal tangent
      vec2 gradDir = tInfo.rg * 2.0 - 1.0;
      float gLen = length(gradDir);
      gradDir = (gLen > 0.001) ? (gradDir / gLen) : vec2(1.0, 0.0);
      vec2 tangent = vec2(-gradDir.y, gradDir.x); // along the oil brushstroke
      vec2 normalDir = gradDir;                    // across the oil brushstroke

      float A = clamp(tInfo.b, 0.0, 1.0);
      float scaleX = 1.0 + A * 0.85;
      float scaleY = 1.0 / scaleX;
      float radius = clamp(uRadius, 2.0, 3.0);

      vec4 centerS = sampleFX(vUv);
      vec3 centerCol = (centerS.a > 0.004) ? clamp(centerS.rgb / centerS.a, 0.0, 1.0) : vec3(0.0);

      // 8 overlapping directional sector accumulators (unrolled for strict GLSL ES 1.00):
      // m0..m7: weighted RGB sum, s0..s7: weighted RGB^2 sum
      // a0..a7: vec4(sumA, sumA2, sumWA, sumWC)
      vec3 m0 = vec3(0.0), m1 = vec3(0.0), m2 = vec3(0.0), m3 = vec3(0.0);
      vec3 m4 = vec3(0.0), m5 = vec3(0.0), m6 = vec3(0.0), m7 = vec3(0.0);
      vec3 s0 = vec3(0.0), s1 = vec3(0.0), s2 = vec3(0.0), s3 = vec3(0.0);
      vec3 s4 = vec3(0.0), s5 = vec3(0.0), s6 = vec3(0.0), s7 = vec3(0.0);
      vec4 a0 = vec4(0.0), a1 = vec4(0.0), a2 = vec4(0.0), a3 = vec4(0.0);
      vec4 a4 = vec4(0.0), a5 = vec4(0.0), a6 = vec4(0.0), a7 = vec4(0.0);

      // 5x5 circular disk in normalized brush-local coordinates p in [-1, 1]^2 (21 samples)
      for (int iy = -2; iy <= 2; iy++) {
        for (int ix = -2; ix <= 2; ix++) {
          vec2 p = vec2(float(ix), float(iy)) * 0.5;
          float r2 = dot(p, p);
          if (r2 > 1.15) continue;

          vec2 pxOff = (tangent * (p.x * scaleX) + normalDir * (p.y * scaleY)) * radius;
          vec4 smp = sampleFX(vUv + pxOff * uTexel);
          float sa = smp.a;
          vec3 sc = (sa > 0.004) ? clamp(smp.rgb / sa, 0.0, 1.0) : vec3(0.0);
          vec3 sc2 = sc * sc;

          float gRad = exp(-r2 * 1.35);

          // 8 smooth polynomial Kyprianidis sector weights aligned to (tangent, normalDir)
          float w0, w1, w2, w3, w4, w5, w6, w7;
          if (ix == 0 && iy == 0) {
            w0 = 0.14; w1 = 0.14; w2 = 0.14; w3 = 0.14;
            w4 = 0.14; w5 = 0.14; w6 = 0.14; w7 = 0.14;
          } else {
            vec2 q = vec2(p.x - p.y, p.x + p.y) * 0.70710678;
            float z0 = max(0.0,  p.x - 0.52 * abs(p.y));
            float z2 = max(0.0,  p.y - 0.52 * abs(p.x));
            float z4 = max(0.0, -p.x - 0.52 * abs(p.y));
            float z6 = max(0.0, -p.y - 0.52 * abs(p.x));
            float z1 = max(0.0,  q.x - 0.52 * abs(q.y));
            float z3 = max(0.0,  q.y - 0.52 * abs(q.x));
            float z5 = max(0.0, -q.x - 0.52 * abs(q.y));
            float z7 = max(0.0, -q.y - 0.52 * abs(q.x));
            w0 = z0 * z0 * gRad;
            w1 = z1 * z1 * gRad;
            w2 = z2 * z2 * gRad;
            w3 = z3 * z3 * gRad;
            w4 = z4 * z4 * gRad;
            w5 = z5 * z5 * gRad;
            w6 = z6 * z6 * gRad;
            w7 = z7 * z7 * gRad;
          }

          float wc;
          if (w0 > 1e-5) { wc = w0 * sa; m0 += sc * wc; s0 += sc2 * wc; a0 += vec4(sa * w0, sa * sa * w0, w0, wc); }
          if (w1 > 1e-5) { wc = w1 * sa; m1 += sc * wc; s1 += sc2 * wc; a1 += vec4(sa * w1, sa * sa * w1, w1, wc); }
          if (w2 > 1e-5) { wc = w2 * sa; m2 += sc * wc; s2 += sc2 * wc; a2 += vec4(sa * w2, sa * sa * w2, w2, wc); }
          if (w3 > 1e-5) { wc = w3 * sa; m3 += sc * wc; s3 += sc2 * wc; a3 += vec4(sa * w3, sa * sa * w3, w3, wc); }
          if (w4 > 1e-5) { wc = w4 * sa; m4 += sc * wc; s4 += sc2 * wc; a4 += vec4(sa * w4, sa * sa * w4, w4, wc); }
          if (w5 > 1e-5) { wc = w5 * sa; m5 += sc * wc; s5 += sc2 * wc; a5 += vec4(sa * w5, sa * sa * w5, w5, wc); }
          if (w6 > 1e-5) { wc = w6 * sa; m6 += sc * wc; s6 += sc2 * wc; a6 += vec4(sa * w6, sa * sa * w6, w6, wc); }
          if (w7 > 1e-5) { wc = w7 * sa; m7 += sc * wc; s7 += sc2 * wc; a7 += vec4(sa * w7, sa * sa * w7, w7, wc); }
        }
      }

      // Compute per-sector mean and variance in unpremultiplied color + alpha space,
      // blending sharp painterly brush sectors via w_k = pow(var_k + 0.0025, -4.0).
      vec3 colAcc = vec3(0.0);
      float colWAcc = 0.0;
      float alphaAcc = 0.0;
      float alphaWAcc = 0.0;

      // Helper macro-equivalent expanded cleanly for each of the 8 sectors
      {
        float invWA = 1.0 / max(a0.z, 1e-5);
        float meanA = a0.x * invWA;
        float varA = max(a0.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a0.w > 1e-4) ? (m0 / a0.w) : centerCol;
        vec3 varC = (a0.w > 1e-4) ? max(s0 / a0.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a0.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a1.z, 1e-5);
        float meanA = a1.x * invWA;
        float varA = max(a1.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a1.w > 1e-4) ? (m1 / a1.w) : centerCol;
        vec3 varC = (a1.w > 1e-4) ? max(s1 / a1.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a1.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a2.z, 1e-5);
        float meanA = a2.x * invWA;
        float varA = max(a2.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a2.w > 1e-4) ? (m2 / a2.w) : centerCol;
        vec3 varC = (a2.w > 1e-4) ? max(s2 / a2.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a2.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a3.z, 1e-5);
        float meanA = a3.x * invWA;
        float varA = max(a3.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a3.w > 1e-4) ? (m3 / a3.w) : centerCol;
        vec3 varC = (a3.w > 1e-4) ? max(s3 / a3.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a3.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a4.z, 1e-5);
        float meanA = a4.x * invWA;
        float varA = max(a4.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a4.w > 1e-4) ? (m4 / a4.w) : centerCol;
        vec3 varC = (a4.w > 1e-4) ? max(s4 / a4.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a4.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a5.z, 1e-5);
        float meanA = a5.x * invWA;
        float varA = max(a5.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a5.w > 1e-4) ? (m5 / a5.w) : centerCol;
        vec3 varC = (a5.w > 1e-4) ? max(s5 / a5.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a5.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a6.z, 1e-5);
        float meanA = a6.x * invWA;
        float varA = max(a6.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a6.w > 1e-4) ? (m6 / a6.w) : centerCol;
        vec3 varC = (a6.w > 1e-4) ? max(s6 / a6.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a6.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }
      {
        float invWA = 1.0 / max(a7.z, 1e-5);
        float meanA = a7.x * invWA;
        float varA = max(a7.y * invWA - meanA * meanA, 0.0);
        vec3 meanC = (a7.w > 1e-4) ? (m7 / a7.w) : centerCol;
        vec3 varC = (a7.w > 1e-4) ? max(s7 / a7.w - meanC * meanC, vec3(0.0)) : vec3(0.0);
        float vTot = dot(varC, vec3(0.35, 0.45, 0.20)) + varA * 0.65;
        float wk = pow(max(vTot + 0.0025, 0.0005), -4.0);
        alphaAcc += meanA * wk; alphaWAcc += wk;
        if (a7.w > 1e-4) { float wck = wk * meanA; colAcc += meanC * wck; colWAcc += wck; }
      }

      float outA = clamp(alphaAcc / max(alphaWAcc, 1e-5), 0.0, 1.0);
      // Preserve crisp 1-2px dynamic micro-details (sparks, thin lightning tips, distant birds)
      float microPreserve = smoothstep(0.14, 0.55, centerS.a) * (1.0 - smoothstep(0.04, 0.32, outA)) * 0.82;
      float finalA = clamp(mix(outA, centerS.a, microPreserve), 0.0, 1.0);

      if (finalA < 0.005) {
        gl_FragColor = vec4(0.0);
        return;
      }

      vec3 paintCol = (colWAcc > 1e-5) ? clamp(colAcc / colWAcc, 0.0, 0.992) : centerCol;
      paintCol = mix(paintCol, centerCol, microPreserve * 0.65);

      // Subtle Impasto Oil-Paint Normal Bump Relief aligned with brush angle phi!
      // Computes directional paint ridge normal across the stroke + elongated bristle grooves
      // so 300% zoom reveals genuine oil-paint brush relief on flames, lightning, and foam.
      if (uImpastoStrength > 0.01 && finalA > 0.04) {
        vec4 nPos = sampleFX(vUv + normalDir * 1.25 * uTexel);
        vec4 nNeg = sampleFX(vUv - normalDir * 1.25 * uTexel);
        vec4 tPos = sampleFX(vUv + tangent   * 1.25 * uTexel);
        vec4 tNeg = sampleFX(vUv - tangent   * 1.25 * uTexel);

        float hNPos = dot(nPos.rgb, vec3(0.30, 0.55, 0.15)) + nPos.a * 0.40;
        float hNNeg = dot(nNeg.rgb, vec3(0.30, 0.55, 0.15)) + nNeg.a * 0.40;
        float hTPos = dot(tPos.rgb, vec3(0.30, 0.55, 0.15)) + tPos.a * 0.40;
        float hTNeg = dot(tNeg.rgb, vec3(0.30, 0.55, 0.15)) + tNeg.a * 0.40;

        float dAcross = hNPos - hNNeg;
        float dAlong  = hTPos - hTNeg;

        // Fine bristle micro-texture stretched strictly along tangent, ribbed across normalDir
        vec2 pxCoord = vUv / max(uTexel, vec2(1e-6));
        float uAlong  = dot(pxCoord, tangent)   * 0.15;
        float uAcross = dot(pxCoord, normalDir) * 1.18;
        float b0 = vnoise(vec2(uAlong, uAcross));
        float b1 = vnoise(vec2(uAlong * 1.95 + 7.3, uAcross * 2.15 - 3.1));
        float bristleRidge = (b0 * 0.62 + b1 * 0.38) - 0.5;
        float bristleGrad  = vnoise(vec2(uAlong, uAcross + 0.36)) - vnoise(vec2(uAlong, uAcross - 0.36));

        vec2 ridgeXY = normalDir * (dAcross * 1.55 + bristleGrad * 0.46) + tangent * (dAlong * 0.42);
        vec3 impN = normalize(vec3(ridgeXY, 1.0));
        vec3 keyLight = normalize(vec3(-0.56, -0.62, 0.55));
        vec3 halfVec  = normalize(keyLight + vec3(0.0, 0.0, 1.0));

        float rakingDiff = dot(impN, keyLight) - 0.55;
        float specRidge  = pow(max(dot(impN, halfVec), 0.0), 16.0);

        float paintLum  = dot(paintCol, vec3(0.30, 0.55, 0.15));
        float thickMask = smoothstep(0.16, 0.72, paintLum * 0.72 + finalA * 0.45)
                        * smoothstep(0.06, 0.42, finalA)
                        * clamp(uImpastoStrength, 0.0, 2.0);
        // Warm-neutral studio specular on flames/foam; electric-white tint on cool lightning
        float coolTint = smoothstep(0.08, 0.38, paintCol.b - paintCol.r);
        vec3 ridgeTint = mix(vec3(1.0, 0.96, 0.88), vec3(0.90, 0.95, 1.0), coolTint);

        paintCol *= 1.0 + clamp(rakingDiff * 0.16 + bristleRidge * 0.085, -0.09, 0.12) * thickMask;
        paintCol += ridgeTint * (specRidge * 0.12 * thickMask * smoothstep(0.24, 0.82, paintLum));
        paintCol = clamp(paintCol, 0.0, 0.992);
      }

      // Output clean premultiplied RGBA ready for direct NORMAL-blend composite over l2HDR/l3HDR
      gl_FragColor = vec4(paintCol * finalA, finalA);
    }
  `;

  function makeQuadGeo(x0, y0, w, h) {
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', [x0, y0, x0 + w, y0, x0 + w, y0 + h, x0, y0 + h], 2)
      .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
  }

  function createRGBA8RT(w, h, nearest) {
    return PIXI.RenderTexture.create({
      width: w,
      height: h,
      scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
      resolution: 1,
    });
  }

  function createNoBlendState() {
    const st = PIXI.State.for2d();
    st.blend = false;
    return st;
  }

  class StarfireT4KuwaharaPass {
    /**
     * @param {PIXI.Renderer} renderer Shared PixiJS WebGL2 renderer
     * @param {number} [W=1344] Width of dynamic FX RT
     * @param {number} [H=756] Height of dynamic FX RT
     */
    constructor(renderer, W = 1344, H = 756) {
      this.renderer = renderer;
      this.W = W | 0;
      this.H = H | 0;
      this.destroyed = false;

      // Allocate 3 RGBA8 RTs at (W, H) = (1344, 756)
      // - dynamicFXRT: transparent offscreen dynamic FX buffer (flames, lightning, foam, birds, sparks)
      // - tensorRT: NEAREST structure tensor (cosPhi, sinPhi, anisotropy A, maxNeighborhoodAlpha)
      // - kuwaharaRT: oil-painted anisotropic Kuwahara + impasto FX output (premultiplied RGBA)
      this.dynamicFXRT = createRGBA8RT(this.W, this.H, false);
      this.tensorRT = createRGBA8RT(this.W, this.H, true);
      this.kuwaharaRT = createRGBA8RT(this.W, this.H, false);

      this.quadGeo = makeQuadGeo(0, 0, this.W, this.H);
      this._noBlendState = createNoBlendState();
      this._emptyClearContainer = new PIXI.Container();

      // Pass 1: Structure Tensor
      this.tensorUniforms = {
        uSrcTex: this.dynamicFXRT,
        uTexel: new Float32Array([1.0 / this.W, 1.0 / this.H]),
      };
      this.tensorShader = PIXI.Shader.from(BASE_VERT, KUWAHARA_TENSOR_FRAG, this.tensorUniforms);
      this.tensorMesh = new PIXI.Mesh(this.quadGeo, this.tensorShader, this._noBlendState);

      // Pass 2: Anisotropic Kuwahara + Impasto Relief
      this.anisoUniforms = {
        uSrcTex: this.dynamicFXRT,
        uTensorTex: this.tensorRT,
        uTexel: new Float32Array([1.0 / this.W, 1.0 / this.H]),
        uRadius: 2.6,
        uImpastoStrength: 1.0,
      };
      this.anisoShader = PIXI.Shader.from(BASE_VERT, KUWAHARA_ANISO_FRAG, this.anisoUniforms);
      this.anisoMesh = new PIXI.Mesh(this.quadGeo, this.anisoShader, this._noBlendState);

      // Composite sprite to draw premultiplied kuwaharaRT cleanly over l2HDR / l3HDR
      this.compositeSprite = new PIXI.Sprite(this.kuwaharaRT);
      this.compositeSprite.width = this.W;
      this.compositeSprite.height = this.H;
      this.compositeSprite.blendMode = PIXI.BLEND_MODES.NORMAL;

      // Lightweight telemetry
      this._perf = {
        tensorMs: 0,
        anisoMs: 0,
        totalMs: 0,
        radius: 2.6,
        vramBytes: this.getVramBytes(),
      };
    }

    /**
     * Exact RGBA8 VRAM footprint for all 3 render targets (dynamicFXRT + tensorRT + kuwaharaRT).
     * @returns {number} Bytes
     */
    getVramBytes() {
      return 3 * this.W * this.H * 4;
    }

    /**
     * Returns latest pass timing and configuration metrics.
     */
    getPerfTelemetry() {
      this._perf.radius = this.anisoUniforms.uRadius;
      this._perf.vramBytes = this.getVramBytes();
      return Object.assign({}, this._perf);
    }

    /**
     * Adjusts filter radius (clamped strictly to 2.0-3.0 px) and impasto relief gain.
     * @param {number} [radius=2.6]
     * @param {number} [impastoStrength=1.0]
     */
    setParams(radius, impastoStrength) {
      if (typeof radius === 'number' && isFinite(radius)) {
        this.anisoUniforms.uRadius = Math.max(2.0, Math.min(3.0, radius));
      }
      if (typeof impastoStrength === 'number' && isFinite(impastoStrength)) {
        this.anisoUniforms.uImpastoStrength = Math.max(0.0, Math.min(2.0, impastoStrength));
      }
    }

    /**
     * Clears dynamicFXRT to transparent black (0, 0, 0, 0) before rendering dynamic FX into it.
     * @param {PIXI.Renderer} [renderer]
     */
    clearDynamicFX(renderer) {
      const r = renderer || this.renderer;
      if (!r || this.destroyed) return;
      r.render(this._emptyClearContainer, { renderTexture: this.dynamicFXRT, clear: true });
    }

    /**
     * Convenience factory for a storm lightning-only PIXI.Mesh routed into dynamicFXRT.
     * @param {Object} [initialUniforms]
     * @returns {{ mesh: PIXI.Mesh, uniforms: Object }}
     */
    createLightningMesh(initialUniforms) {
      const uniforms = Object.assign({
        uParallaxPx: new Float32Array([0.0, 0.0]),
        uLightningFlash: 0.0,
        uBoltX: 0.5,
        uBoltSeed: 1.0,
        uFarMountains: PIXI.Texture.EMPTY,
        uCutoutMasks: PIXI.Texture.EMPTY,
        uWonderCutout: PIXI.Texture.EMPTY,
        uSceneSize: new Float32Array([this.W, this.H]),
        uMtnRect: new Float32Array([-96, 0, 1536, 420]),
        uMidParallaxUv: new Float32Array([0.0, 0.0]),
        uOccActive: 0.0,
        uQuarryCut: 1.0,
        uCenterCut: 1.0,
        uWonderCut: 1.0,
      }, initialUniforms || {});
      const shader = PIXI.Shader.from(BASE_VERT, LIGHTNING_ONLY_FRAG, uniforms);
      const mesh = new PIXI.Mesh(this.quadGeo, shader);
      mesh.blendMode = PIXI.BLEND_MODES.NORMAL;
      return { mesh, uniforms };
    }

    /**
     * Runs Pass 1 (dynamicFXRT -> tensorRT) and Pass 2 (tensorRT + dynamicFXRT -> kuwaharaRT).
     * @param {PIXI.Renderer} [renderer]
     * @returns {PIXI.RenderTexture} kuwaharaRT
     */
    process(renderer) {
      const r = renderer || this.renderer;
      if (!r || this.destroyed) return this.kuwaharaRT;

      const t0 = performance.now();
      r.render(this.tensorMesh, { renderTexture: this.tensorRT, clear: true });
      const t1 = performance.now();
      r.render(this.anisoMesh, { renderTexture: this.kuwaharaRT, clear: true });
      const t2 = performance.now();

      this._perf.tensorMs = t1 - t0;
      this._perf.anisoMs = t2 - t1;
      this._perf.totalMs = t2 - t0;
      return this.kuwaharaRT;
    }

    /**
     * Composites the oil-painted kuwaharaRT cleanly onto a target HDR render texture (l2HDR / l3HDR).
     * Automatically matches the target's logical width/height (works identically on 756p & 2.7K RTs).
     * @param {PIXI.Renderer} renderer
     * @param {PIXI.RenderTexture} targetHDR
     */
    composite(renderer, targetHDR) {
      const r = renderer || this.renderer;
      if (!r || !targetHDR || this.destroyed) return;
      this.compositeSprite.width = targetHDR.width || this.W;
      this.compositeSprite.height = targetHDR.height || this.H;
      r.render(this.compositeSprite, { renderTexture: targetHDR, clear: false });
    }

    /**
     * Destroys all GPU render targets, meshes, geometries, and sprites owned by this pass.
     */
    destroy() {
      if (this.destroyed) return;
      this.destroyed = true;
      try { if (this.compositeSprite) this.compositeSprite.destroy({ children: false, texture: false, baseTexture: false }); } catch (_) {}
      try { if (this.tensorMesh) this.tensorMesh.destroy({ children: false }); } catch (_) {}
      try { if (this.anisoMesh) this.anisoMesh.destroy({ children: false }); } catch (_) {}
      try { if (this.quadGeo) this.quadGeo.destroy(); } catch (_) {}
      try { if (this.dynamicFXRT) this.dynamicFXRT.destroy(true); } catch (_) {}
      try { if (this.tensorRT) this.tensorRT.destroy(true); } catch (_) {}
      try { if (this.kuwaharaRT) this.kuwaharaRT.destroy(true); } catch (_) {}
      try { if (this._emptyClearContainer) this._emptyClearContainer.destroy({ children: false }); } catch (_) {}
      this.dynamicFXRT = null;
      this.tensorRT = null;
      this.kuwaharaRT = null;
      this.tensorMesh = null;
      this.anisoMesh = null;
      this.compositeSprite = null;
      this.quadGeo = null;
    }
  }

  global.StarfireRenderLabModules = global.StarfireRenderLabModules || {};
  global.StarfireRenderLabModules.T4 = {
    BASE_VERT,
    GLSL_NOISE,
    LIGHTNING_ONLY_FRAG,
    KUWAHARA_TENSOR_FRAG,
    KUWAHARA_ANISO_FRAG,
    StarfireT4KuwaharaPass,
  };
})(typeof window !== 'undefined' ? window : globalThis);
