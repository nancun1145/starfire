/**
 * Starfire WebGL2 Render Lab — T5: WebGL2 5-Level Radiance Cascades 2.5D Real-Time GI
 *
 * Implements Alexander Sannikov's 5-Level Radiance Cascades (C0..C4) at 512x288
 * (exact 16:9, divisible cleanly by b_c = 2, 4, 8, 16, 32 with zero remainder!)
 * with Jump Flooding Algorithm (JFA) 16-bit Euclidean SDF, O(1) batched additive
 * light stamping (5 native lights or 55+ multi-color Sci-Fi neon lights in 1 draw call),
 * strict zero-wall-leakage bilinear occlusion merge, and silky-smooth 256x144 GI resolve.
 *
 * Constraints honored:
 *   - Single shared PixiJS v7 WebGL2 renderer (zero extra WebGL contexts).
 *   - 100% strict GLSL ES 1.00 (compatible with PIXI.Shader.from on hardware GPU & ANGLE SwiftShader).
 *   - Standard RGBA8 RenderTextures only (Reinhard HDR encodeHDR/decodeHDR + RG16 SDF packing),
 *     zero float-FBO extension dependency.
 *   - Cached JFA SDF rebuilds ONLY when sdfDirty === true (0ms per-frame SDF cost during playback).
 */
(function (global) {
  'use strict';

  const RC_W = 512;
  const RC_H = 288;
  const RESOLVE_W = 256;
  const RESOLVE_H = 144;
  const MAX_STAMP_LIGHTS = 128;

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
   * Batched O(1) Light Stamper (5 native lights OR 55+ vibrant neon lights in 1 draw call!)
   * Writes linear HDR scaled by 1/12 into rcLightRT with ADD blend so overlapping lights
   * accumulate linearly up to 12.0 per channel before Reinhard encoding in RC_SCENE_EXTRACT_FRAG.
   */
  const LIGHT_STAMP_VERT = `
    precision highp float;
    attribute vec2 aVertexPosition;
    attribute vec2 aLocalUv;
    attribute vec4 aLightColor;
    uniform mat3 translationMatrix;
    uniform mat3 projectionMatrix;
    varying vec2 vLocal;
    varying vec4 vColor;
    void main(void) {
      vLocal = aLocalUv;
      vColor = aLightColor;
      vec3 pos = projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0);
      gl_Position = vec4(pos.xy, 0.0, 1.0);
    }
  `;

  const LIGHT_STAMP_FRAG = `
    precision highp float;
    varying vec2 vLocal;
    varying vec4 vColor;
    void main(void) {
      float r2 = dot(vLocal, vLocal);
      if (r2 >= 1.0) discard;
      float r = sqrt(r2);
      // Bright emissive core + smooth halo envelope for crisp soft penumbras across C0..C4
      float core = exp(-r2 * 10.5) * 1.55 + exp(-r2 * 3.2) * 0.42;
      float edge = smoothstep(1.0, 0.30, r);
      vec3 linRad = vColor.rgb * (vColor.a * core * edge);
      // Encode linear [0..12] into RGBA8 [0..1] for lossless additive accumulation
      gl_FragColor = vec4(clamp(linRad * (1.0 / 12.0), 0.0, 1.0), 1.0);
    }
  `;

  /**
   * Step 1: RC_SCENE_EXTRACT_FRAG
   * Extracts:
   *   RGB = encodeHDR(sceneEmissive + stampedLights + 1-bounce colored albedo reflection)
   *   A   = solid architectural occluder mask (1.0 = solid wall/pier/post, 0.0 = open air/water/walkway)
   */
  const RC_SCENE_EXTRACT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uAlbedo;
    uniform sampler2D uDepth;
    uniform sampler2D uNormal;
    uniform sampler2D uEmissive;
    uniform sampler2D uWaterMask;
    uniform sampler2D uL3OccMask;
    uniform sampler2D uLightTex;
    uniform sampler2D uPrevGI;
    uniform vec2  uRCSize;
    uniform float uIsL3;
    uniform float uHasL3Occ;
    uniform float uEmissiveBoost;
    uniform float uLightBoost;
    uniform float uBounceStrength;

    ${GLSL_NOISE}

    float readDepth(vec2 uv) {
      return unpackRG16(texture2D(uDepth, clamp(uv, vec2(0.002), vec2(0.998))).rgb);
    }

    void main(void) {
      vec2 uv = vUv;
      vec2 texel = vec2(1.0) / uRCSize;

      vec3 alb = texture2D(uAlbedo, uv).rgb;
      vec3 albLin = pow(max(alb, vec3(0.0)), vec3(2.2));
      float dHere = readDepth(uv);
      vec3 nRaw = texture2D(uNormal, uv).rgb * 2.0 - 1.0;
      vec3 emiRaw = texture2D(uEmissive, uv).rgb;
      float water = texture2D(uWaterMask, uv).r;
      vec3 occTex = (uHasL3Occ > 0.5) ? texture2D(uL3OccMask, uv).rgb : vec3(0.0);

      float emiMax = max(emiRaw.r, max(emiRaw.g, emiRaw.b));
      float occ = 0.0;

      if (uIsL3 > 0.5) {
        // === L3 HARBOR SCENE ARCHITECTURAL OCCLUDERS ===
        // 1. Narrow vertical foreground wooden dock bollards/posts from uL3OccMask.b
        //    (keeps flat wooden dock planks open so light & post shadows sweep across them!)
        float bHere = occTex.b;
        float bLeft = texture2D(uL3OccMask, clamp(uv - vec2(11.0 * texel.x, 0.0), vec2(0.002), vec2(0.998))).b;
        float bRight = texture2D(uL3OccMask, clamp(uv + vec2(11.0 * texel.x, 0.0), vec2(0.002), vec2(0.998))).b;
        float dockPosts = step(0.5, bHere) * step(bLeft, 0.5) * step(bRight, 0.5);

        // 2. Narrow far-shore wooden jetty mooring posts from uL3OccMask.g (above v < 0.57)
        float gHere = occTex.g;
        float gLeft = texture2D(uL3OccMask, clamp(uv - vec2(6.0 * texel.x, 0.0), vec2(0.002), vec2(0.998))).g;
        float gRight = texture2D(uL3OccMask, clamp(uv + vec2(6.0 * texel.x, 0.0), vec2(0.002), vec2(0.998))).g;
        float jettyPosts = step(0.5, gHere) * step(uv.y, 0.57) * step(gLeft, 0.5) * step(gRight, 0.5);

        // 3. Stone bridge parapet, spandrel wall, left & right shore abutments, and the TWO
        //    massive stone bridge piers (carving open the 3 stone river arches so light shines
        //    cleanly through the arches and casts razor-sharp shadows behind both piers!)
        vec2 dAL = vec2((uv.x - 0.285) / 0.078, (uv.y - 0.465) / 0.142);
        vec2 dAC = vec2((uv.x - 0.524) / 0.066, (uv.y - 0.445) / 0.152);
        vec2 dAR = vec2((uv.x - 0.744) / 0.056, (uv.y - 0.450) / 0.118);
        float inArchL = step(dot(dAL, dAL), 1.0) * step(0.31, uv.y) * step(uv.y, 0.56);
        float inArchC = step(dot(dAC, dAC), 1.0) * step(0.29, uv.y) * step(uv.y, 0.56);
        float inArchR = step(dot(dAR, dAR), 1.0) * step(0.32, uv.y) * step(uv.y, 0.54);
        float inArch = clamp(inArchL + inArchC + inArchR, 0.0, 1.0);

        // Bridge masonry & piers from uL3OccMask.r (strictly on bridge/piers x in [0.145..0.885],
        // excluding left market steps, open water, dock deck, and the 3 open stone arches!)
        float bridgeSpanX = step(0.145, uv.x) * step(uv.x, 0.885);
        float bridgePiers = step(0.5, occTex.r) * bridgeSpanX * step(water, 0.26) * step(bHere, 0.5)
                          * step(uv.y, 0.58) * (1.0 - inArch);

        // 4. Vertical wooden hanging-lantern timber post on left shore (pixel-exact from waterMask)
        float lanternPost = step(0.235, uv.x) * step(uv.x, 0.295)
                          * step(0.44, uv.y) * step(uv.y, 0.65)
                          * step(water, 0.25);

        // Fallback depth-protrusion walls if uL3OccMask is absent
        float dUp = readDepth(uv - vec2(0.0, 6.0 * texel.y));
        float dLt = readDepth(uv - vec2(6.0 * texel.x, 0.0));
        float dDisc = max(abs(dUp - dHere), abs(dLt - dHere));
        float fallbackWall = (1.0 - uHasL3Occ) * step(water, 0.25) * step(0.14, uv.y)
                           * step(0.055, dDisc + abs(nRaw.x) * 0.25);

        occ = clamp(bridgePiers + lanternPost + dockPosts + jettyPosts + fallbackWall, 0.0, 1.0);

        // Keep bright brazier flames & glowing windows non-occluding so light escapes freely
        float flameOpen = smoothstep(0.10, 0.22, emiMax);
        occ *= (1.0 - flameOpen);
      } else {
        // === L2 CITY / CITADEL / SMELTER / BRIDGE SCENE AUTOMATIC ARCHITECTURAL OCCLUDERS ===
        // Multi-tap depth protrusion + depth discontinuity + steep normal walls + L2 bridge mask
        float dUp1 = readDepth(uv - vec2(0.0, 4.0 * texel.y));
        float dDn1 = readDepth(uv + vec2(0.0, 4.0 * texel.y));
        float dLt1 = readDepth(uv - vec2(4.0 * texel.x, 0.0));
        float dRt1 = readDepth(uv + vec2(4.0 * texel.x, 0.0));

        float dUp2 = readDepth(uv - vec2(0.0, 10.0 * texel.y));
        float dDn2 = readDepth(uv + vec2(0.0, 10.0 * texel.y));
        float dLt2 = readDepth(uv - vec2(10.0 * texel.x, 0.0));
        float dRt2 = readDepth(uv + vec2(10.0 * texel.x, 0.0));

        // Local height protrusion relative to surrounding ground & perspective ground plane
        float groundExpect = 0.94 - uv.y * 0.84;
        float hPlane = max(0.0, groundExpect - dHere);
        float avgN2 = 0.25 * (dUp2 + dDn2 + dLt2 + dRt2);
        float localProtr = max(0.0, avgN2 - dHere);
        float wallFaceUp = max(0.0, dUp2 - dHere);
        float disc = max(abs(dUp1 - dHere), abs(dLt1 - dHere));
        float steepN = abs(nRaw.x);

        float isWall = 0.0;
        isWall = max(isWall, smoothstep(0.036, 0.058, wallFaceUp));
        isWall = max(isWall, smoothstep(0.016, 0.030, localProtr));
        isWall = max(isWall, smoothstep(0.078, 0.115, hPlane));
        isWall = max(isWall, smoothstep(0.042, 0.072, disc));
        isWall = max(isWall, smoothstep(0.095, 0.180, steepN));

        // Include L2 foreground bridge occluder silhouette (if bound) strictly above water
        float l2Bridge = (uHasL3Occ > 0.5) ? (step(0.5, occTex.r) * step(water, 0.22) * step(uv.y, 0.72) * 0.65) : 0.0;
        occ = max(isWall, l2Bridge);

        // Keep sky (uv.y < 0.145), open river water, and bright emitters/furnace mouths open!
        float skyMask = smoothstep(0.135, 0.165, uv.y);
        float waterOpen = 1.0 - smoothstep(0.18, 0.34, water);
        float emiOpen = 1.0 - smoothstep(0.12, 0.26, emiMax);
        occ = step(0.5, occ * skyMask * waterOpen * emiOpen);
      }

      // Extract scene emissive (furnaces, braziers, lit windows, Sun Ziggurat sacred flame)
      vec3 sceneEmi = pow(max(emiRaw, vec3(0.0)), vec3(1.65)) * (4.6 * uEmissiveBoost);

      // Combine O(1) batched additive stamped lights (chroma-preserving shoulder prevents neon white-out!)
      vec3 rawStamp = texture2D(uLightTex, uv).rgb * (10.5 * uLightBoost);
      float stampMax = max(rawStamp.r, max(rawStamp.g, rawStamp.b));
      vec3 stampedHDR = rawStamp / (1.0 + stampMax * 0.32);

      // Subtle 1-bounce secondary colored reflection off solid architectural surfaces
      vec3 prevGI = decodeHDR(texture2D(uPrevGI, uv).rgb);
      vec3 bounce = albLin * prevGI * (uBounceStrength * (0.22 + 0.78 * occ));

      vec3 totalRaw = sceneEmi + stampedHDR + bounce;
      float totMax = max(totalRaw.r, max(totalRaw.g, totalRaw.b));
      vec3 totalRad = totalRaw / (1.0 + totMax * 0.24);
      gl_FragColor = vec4(encodeHDR(totalRad), occ);
    }
  `;

  /**
   * Step 2a: JFA_INIT_FRAG
   * Seeds occluder pixels (sceneRT.a > 0.5) with 16-bit packed pixel coordinates:
   *   RG = packCoord16(px.x), BA = packCoord16(px.y)
   * Non-occluders output sentinel (0, 0, 0, 0).
   */
  const JFA_INIT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSceneTex;
    uniform vec2 uRCSize;

    ${GLSL_NOISE}

    vec2 packCoord16(float coordPx, float maxDim) {
      float norm = clamp((coordPx + 1.0) / (maxDim + 2.0), 0.0, 1.0);
      return packRG16(norm);
    }

    void main(void) {
      vec2 px = floor(vUv * uRCSize);
      float occ = texture2D(uSceneTex, (px + 0.5) / uRCSize).a;
      if (occ > 0.5) {
        vec2 pxEnc = packCoord16(px.x, uRCSize.x);
        vec2 pyEnc = packCoord16(px.y, uRCSize.y);
        gl_FragColor = vec4(pxEnc.x, pxEnc.y, pyEnc.x, pyEnc.y);
      } else {
        gl_FragColor = vec4(0.0);
      }
    }
  `;

  /**
   * Step 2b: JFA_STEP_FRAG
   * Standard 9-tap Jump Flooding pass for step = 256, 128, 64, 32, 16, 8, 4, 2, 1.
   */
  const JFA_STEP_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uJfaTex;
    uniform vec2  uRCSize;
    uniform float uStepPx;

    float unpackCoord16(vec2 rg, float maxDim) {
      float norm = (rg.x * 65280.0 + rg.y * 255.0) / 65535.0;
      return norm * (maxDim + 2.0) - 1.0;
    }

    void main(void) {
      vec2 px = floor(vUv * uRCSize);
      vec4 bestSeed = vec4(0.0);
      float bestDist2 = 1e18;

      for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
          vec2 nPx = px + vec2(float(dx), float(dy)) * uStepPx;
          if (nPx.x < 0.0 || nPx.y < 0.0 || nPx.x >= uRCSize.x || nPx.y >= uRCSize.y) {
            continue;
          }
          vec4 s = texture2D(uJfaTex, (nPx + 0.5) / uRCSize);
          if ((s.r + s.g + s.b + s.a) > 0.001) {
            vec2 seedPx = vec2(
              unpackCoord16(s.rg, uRCSize.x),
              unpackCoord16(s.ba, uRCSize.y)
            );
            vec2 diff = seedPx - px;
            float d2 = dot(diff, diff);
            if (d2 < bestDist2) {
              bestDist2 = d2;
              bestSeed = s;
            }
          }
        }
      }

      gl_FragColor = bestSeed;
    }
  `;

  /**
   * Step 2c: JFA_DIST_FRAG
   * Computes exact Euclidean pixel distance distPx to nearest occluder, packs distPx / 512.0
   * into 16-bit RG (0.0078 px precision!), and stores occluder mask in B.
   */
  const JFA_DIST_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uJfaTex;
    uniform sampler2D uSceneTex;
    uniform vec2 uRCSize;

    ${GLSL_NOISE}

    float unpackCoord16(vec2 rg, float maxDim) {
      float norm = (rg.x * 65280.0 + rg.y * 255.0) / 65535.0;
      return norm * (maxDim + 2.0) - 1.0;
    }

    void main(void) {
      vec2 px = floor(vUv * uRCSize);
      vec2 uv = (px + 0.5) / uRCSize;
      float occ = texture2D(uSceneTex, uv).a;
      vec4 s = texture2D(uJfaTex, uv);

      float distPx = 512.0;
      if (occ > 0.5) {
        distPx = 0.0;
      } else if ((s.r + s.g + s.b + s.a) > 0.001) {
        vec2 seedPx = vec2(
          unpackCoord16(s.rg, uRCSize.x),
          unpackCoord16(s.ba, uRCSize.y)
        );
        distPx = length(seedPx - px);
      }

      vec2 rg = packRG16(clamp(distPx / 512.0, 0.0, 1.0));
      gl_FragColor = vec4(rg.x, rg.y, occ, 1.0);
    }
  `;

  /**
   * Step 3: RC_CASCADE_FRAG
   * True Alexander Sannikov 5-Level Radiance Cascades (C4 -> C3 -> C2 -> C1 -> C0):
   *   - Probe block side b = 2^(c + 1) => 2, 4, 8, 16, 32 on 512x288 (exact integer grids!)
   *   - Geometric 4x ray interval schedule [tStart, tEnd]:
   *       C0 [0, 2], C1 [2, 10], C2 [10, 42], C3 [42, 170], C4 [170, 682]
   *   - Hybrid SDF-guided sphere tracing (max 14 steps): steps tightly near walls for
   *     sub-pixel occluder stops (ZERO wall leakage!) while capping step size so open-space
   *     stamped lights are integrated with energy-conserving radiative transfer across all 5 levels!
   *   - Top-down 2D bilinear probe merge with 4 angular sub-rays (angUp = angIdx * 4 + 0..3)
   *     and midpoint occlusion gating (eliminates thin-wall light leaks across dock posts & piers!).
   */
  const RC_CASCADE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSceneTex;
    uniform sampler2D uSdfTex;
    uniform sampler2D uUpperCasc;
    uniform float uCascadeIdx;
    uniform float uIsTopCascade;
    uniform vec2  uRCSize;

    ${GLSL_NOISE}

    vec4 sampleUpperRay(vec2 pUp, float angUp, float bUp) {
      float upY = floor((angUp + 0.001) / bUp);
      float upX = floor(angUp - upY * bUp + 0.5);
      vec2 samplePx = pUp * bUp + vec2(upX, upY) + 0.5;
      return texture2D(uUpperCasc, samplePx / uRCSize);
    }

    void main(void) {
      float c = uCascadeIdx;
      float b = pow(2.0, c + 1.0);
      float numAngles = b * b;

      // Exact integer probe grid & local angular indices (epsilon-guarded for GPU/SwiftShader)
      vec2 px = floor(vUv * uRCSize);
      vec2 probeIdx = floor((px + 0.001) / b);
      vec2 angXY = floor(px - probeIdx * b + 0.5);
      float angIdx = angXY.y * b + angXY.x;

      vec2 probePos = (probeIdx + 0.5) * b;
      vec2 probeUv = probePos / uRCSize;

      // Check probe center occluder status
      vec4 startScene = texture2D(uSceneTex, probeUv);
      if (startScene.a > 0.5) {
        // Solid wall/pier interior: emit own surface emissive/bounce and block all transmission
        gl_FragColor = vec4(startScene.rgb, 0.0);
        return;
      }

      float theta = ((angIdx + 0.5) / numAngles) * 6.28318530718;
      vec2 dir = vec2(cos(theta), sin(theta));

      // Geometric 4x interval schedule covering full 587px diagonal across C0..C4
      float baseLen = 2.0;
      float pow4c = pow(4.0, c);
      float tStart = (c < 0.5) ? 0.0 : baseLen * (pow4c - 1.0) / 3.0;
      float tEnd   = baseLen * (pow4c * 4.0 - 1.0) / 3.0;
      float span   = max(tEnd - tStart, 1.0);

      // Cap open-space step so floating point/neon emitters are never stepped over,
      // while SDF distance shrinks step down to 1px near any solid wall/pier!
      float maxStep = max(1.25, span / 11.0);

      vec3 radiance = vec3(0.0);
      float vis = 1.0;
      float t = tStart + 0.35;

      // For C0 include emitter directly at the probe center
      if (c < 0.5) {
        vec3 emi0 = decodeHDR(startScene.rgb);
        float lum0 = dot(emi0, vec3(0.299, 0.587, 0.114));
        if (lum0 > 0.01) {
          float abs0 = 1.0 - exp(-clamp(lum0 * 0.09, 0.02, 0.45) * 0.65);
          radiance += emi0 * (abs0 * 1.45);
          vis *= (1.0 - abs0 * 0.70);
        }
      }

      // Hybrid SDF-guided raymarch along [tStart, tEnd] (constant bound = 14 steps)
      for (int i = 0; i < 14; i++) {
        if (t >= tEnd || vis < 0.008) break;

        vec2 p = probePos + dir * t;
        if (p.x < 0.5 || p.y < 0.5 || p.x >= uRCSize.x - 0.5 || p.y >= uRCSize.y - 0.5) {
          vis = 0.0;
          break;
        }

        vec2 pUv = p / uRCSize;
        vec4 sdfSmp = texture2D(uSdfTex, pUv);
        float sdfDistPx = unpackRG16(sdfSmp.rgb) * 512.0;
        vec4 sc = texture2D(uSceneTex, pUv);

        // STRICT OPAQUE OCCLUDER HIT: zero light leakage through piers, walls, or dock posts!
        if (sc.a > 0.5 || sdfDistPx < 0.55) {
          radiance += decodeHDR(sc.rgb) * vis;
          vis = 0.0;
          break;
        }

        float stepPx = clamp(sdfDistPx * 0.88, 1.0, maxStep);
        float ds = min(stepPx, tEnd - t);

        // Energy-conserving radiative transfer integration for non-occluding light emitters
        if (sc.r + sc.g + sc.b > 0.012) {
          vec3 emi = decodeHDR(sc.rgb);
          float emiLum = dot(emi, vec3(0.299, 0.587, 0.114));
          if (emiLum > 0.01) {
            float sigma = clamp(emiLum * 0.09, 0.02, 0.45);
            float absorb = 1.0 - exp(-sigma * ds);
            radiance += emi * (vis * absorb * 1.55);
            vis *= (1.0 - absorb * 0.82);
          }
        }

        t += ds;
      }

      // Top-down 2D Bilinear Spatial Merge with cascade (c + 1) + Midpoint Occlusion Gate
      if (uIsTopCascade < 0.5 && vis > 0.005) {
        float bUp = b * 2.0;
        vec2 gridUp = floor(uRCSize / bUp + 0.5);
        vec2 upCoord = (probePos / bUp) - 0.5;
        vec2 baseUp = floor(upCoord);
        vec2 f = clamp(upCoord - baseUp, 0.0, 1.0);

        vec3 upperRadSum = vec3(0.0);
        float upperVisSum = 0.0;
        float validW = 0.0;

        vec3 rawRadSum = vec3(0.0);
        float rawVisSum = 0.0;

        for (int oy = 0; oy <= 1; oy++) {
          float wy = (oy == 0) ? (1.0 - f.y) : f.y;
          for (int ox = 0; ox <= 1; ox++) {
            float wx = (ox == 0) ? (1.0 - f.x) : f.x;
            float wBil = wx * wy;

            vec2 pUp = clamp(baseUp + vec2(float(ox), float(oy)), vec2(0.0), gridUp - 1.0);
            vec2 pUpPos = (pUp + 0.5) * bUp;

            // Midpoint & parent occluder gate: prevents bilinear light bleeding across thin
            // dock posts and bridge piers while keeping lit faces smooth!
            float pOcc = texture2D(uSceneTex, pUpPos / uRCSize).a;
            float midOcc = texture2D(uSceneTex, mix(probePos, pUpPos, 0.5) / uRCSize).a;
            float openGate = (1.0 - step(0.5, pOcc)) * (1.0 - step(0.5, midOcc));

            // Average the 4 child angular sub-rays (angIdx * 4 + 0..3) in cascade c+1
            float baseAng = angIdx * 4.0;
            vec4 r0 = sampleUpperRay(pUp, baseAng + 0.0, bUp);
            vec4 r1 = sampleUpperRay(pUp, baseAng + 1.0, bUp);
            vec4 r2 = sampleUpperRay(pUp, baseAng + 2.0, bUp);
            vec4 r3 = sampleUpperRay(pUp, baseAng + 3.0, bUp);

            vec3 avgRad = 0.25 * (
              decodeHDR(r0.rgb) + decodeHDR(r1.rgb) +
              decodeHDR(r2.rgb) + decodeHDR(r3.rgb)
            );
            float avgVis = 0.25 * (r0.a + r1.a + r2.a + r3.a);

            rawRadSum += avgRad * wBil;
            rawVisSum += avgVis * wBil;

            float wEff = wBil * openGate;
            if (wEff > 1e-5) {
              upperRadSum += avgRad * wEff;
              upperVisSum += avgVis * wEff;
              validW += wEff;
            }
          }
        }

        vec3 upperRad = (validW > 0.01) ? (upperRadSum / validW) : rawRadSum;
        float upperVis = (validW > 0.01) ? (upperVisSum / validW) : rawVisSum;

        radiance += upperRad * vis;
        vis *= upperVis;
      }

      gl_FragColor = vec4(encodeHDR(radiance), clamp(vis, 0.0, 1.0));
    }
  `;

  /**
   * Step 4: RC_RESOLVE_FRAG (256x144)
   * Averages the 2x2 angular rays of each C0 probe + edge-aware open-space anti-ringing
   * smooth so the resolved GI lightmap is 100% noise-free and silky-smooth while keeping
   * stone pier & dock-post shadow silhouettes razor-sharp AND wrapping warm GI naturally
   * onto the lit faces of stone walls without leaking through them!
   */
  const RC_RESOLVE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uCasc0;
    uniform sampler2D uSceneTex;
    uniform vec2 uRCSize;
    uniform vec2 uResolveSize;

    ${GLSL_NOISE}

    vec3 readProbeGI(vec2 pIdx) {
      vec2 cp = clamp(pIdx, vec2(0.0), uResolveSize - 1.0);
      vec2 basePx = cp * 2.0;
      vec3 r0 = decodeHDR(texture2D(uCasc0, (basePx + vec2(0.5, 0.5)) / uRCSize).rgb);
      vec3 r1 = decodeHDR(texture2D(uCasc0, (basePx + vec2(1.5, 0.5)) / uRCSize).rgb);
      vec3 r2 = decodeHDR(texture2D(uCasc0, (basePx + vec2(0.5, 1.5)) / uRCSize).rgb);
      vec3 r3 = decodeHDR(texture2D(uCasc0, (basePx + vec2(1.5, 1.5)) / uRCSize).rgb);
      return 0.25 * (r0 + r1 + r2 + r3);
    }

    float readProbeOcc(vec2 pIdx) {
      vec2 cp = clamp(pIdx, vec2(0.0), uResolveSize - 1.0);
      vec2 uv = (cp * 2.0 + 1.0) / uRCSize;
      return texture2D(uSceneTex, uv).a;
    }

    void main(void) {
      vec2 pIdx = floor(vUv * uResolveSize);
      vec2 centerUv = (pIdx * 2.0 + 1.0) / uRCSize;
      vec4 centerScene = texture2D(uSceneTex, centerUv);
      float centerOcc = centerScene.a;
      vec3 giCenter = readProbeGI(pIdx);

      vec3 outGI = giCenter;

      if (centerOcc < 0.5) {
        // Open space: gentle 4-neighbor edge-aware smooth (NEVER blurs across occluders!)
        vec3 acc = giCenter * 0.44;
        float wAcc = 0.44;

        vec2 n0 = pIdx + vec2(-1.0,  0.0);
        vec2 n1 = pIdx + vec2( 1.0,  0.0);
        vec2 n2 = pIdx + vec2( 0.0, -1.0);
        vec2 n3 = pIdx + vec2( 0.0,  1.0);

        if (readProbeOcc(n0) < 0.5) { acc += readProbeGI(n0) * 0.14; wAcc += 0.14; }
        if (readProbeOcc(n1) < 0.5) { acc += readProbeGI(n1) * 0.14; wAcc += 0.14; }
        if (readProbeOcc(n2) < 0.5) { acc += readProbeGI(n2) * 0.14; wAcc += 0.14; }
        if (readProbeOcc(n3) < 0.5) { acc += readProbeGI(n3) * 0.14; wAcc += 0.14; }

        outGI = acc / max(wAcc, 1e-4);
      } else {
        // Solid occluder surface: pull irradiance ONLY from immediate open-space neighbors
        // so the lit front face of stone bridge piers glows warmly while the shadowed back
        // face stays dark — 100% zero light leakage through piers or walls!
        vec3 surfAcc = vec3(0.0);
        float surfW = 0.0;

        for (int oy = -2; oy <= 2; oy++) {
          for (int ox = -2; ox <= 2; ox++) {
            if (ox == 0 && oy == 0) continue;
            vec2 np = pIdx + vec2(float(ox), float(oy));
            if (readProbeOcc(np) < 0.5) {
              float d2 = float(ox * ox + oy * oy);
              float w = 1.0 / (d2 + 0.35);
              surfAcc += readProbeGI(np) * w;
              surfW += w;
            }
          }
        }

        vec3 ownEmi = decodeHDR(centerScene.rgb) * 0.45;
        if (surfW > 0.001) {
          float rimAtt = clamp(surfW * 0.32, 0.18, 0.88);
          outGI = (surfAcc / surfW) * rimAtt + ownEmi;
        } else {
          outGI = ownEmi;
        }
      }

      gl_FragColor = vec4(encodeHDR(outGI), 1.0);
    }
  `;

  /**
   * Optional debug visualizer shader (for Render Lab inspect overlays if requested):
   * Visualizes JFA SDF distance contours + solid occluder silhouettes cleanly.
   */
  const RC_DEBUG_SDF_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uSdfTex;
    ${GLSL_NOISE}
    void main(void) {
      vec4 s = texture2D(uSdfTex, vUv);
      float distPx = unpackRG16(s.rgb) * 512.0;
      float occ = s.b;
      float rings = 0.5 + 0.5 * sin(distPx * 0.42);
      vec3 openCol = mix(vec3(0.06, 0.14, 0.24), vec3(0.18, 0.58, 0.85), exp(-distPx * 0.025)) * (0.75 + 0.25 * rings);
      vec3 occCol = vec3(0.95, 0.36, 0.14);
      gl_FragColor = vec4(mix(openCol, occCol, step(0.5, occ)), 1.0);
    }
  `;

  // =========================================================================
  // CURATED 55-LIGHT MULTI-COLOR NEON STRESS SETS (O(1) LIGHT SCALING DEMO!)
  // Carefully placed in open non-occluded spaces across L3 and L2 so every
  // bridge pier, dock post, citadel tower, and cliff wall casts vivid colored shadows!
  // =========================================================================
  const NEON_PALETTE = [
    [0.05, 0.96, 1.00], // electric cyan
    [1.00, 0.12, 0.62], // hot magenta
    [0.62, 0.24, 1.00], // neon violet
    [0.10, 1.00, 0.56], // toxic emerald
    [1.00, 0.68, 0.08], // solar amber
    [1.00, 0.24, 0.28], // laser coral
    [0.18, 0.58, 1.00], // cobalt plasma
    [0.86, 1.00, 0.16], // acid chartreuse
  ];

  function buildNeonStressLights(isL3) {
    const out = [];
    if (isL3) {
      // 55 vibrant multi-color neon lights across L3 Harbor:
      // - Upper hillside & sky crest (12)
      // - Bridge deck & glowing parapet lanterns (9)
      // - Inside the 3 open stone arches (9) -> casts dramatic beams through arches!
      // - Open river water & pier flanks (13) -> casts crisp dual-pier shadows!
      // - Foreground wooden dock planks & left stone plaza (12) -> casts dock-post shadows!
      const anchors = [
        // Bridge-top & village terrace lanterns (keep dark night sky above v < 0.18!)
        [0.09, 0.20], [0.16, 0.22], [0.24, 0.21], [0.31, 0.20],
        [0.37, 0.20], [0.45, 0.19], [0.53, 0.19], [0.61, 0.20],
        [0.69, 0.21], [0.78, 0.22], [0.87, 0.21], [0.94, 0.24],
        // Upper merchant houses & parapets (v: 0.25..0.34)
        [0.08, 0.29], [0.14, 0.31], [0.22, 0.28], [0.41, 0.26],
        [0.57, 0.27], [0.76, 0.28], [0.85, 0.30], [0.92, 0.33], [0.95, 0.42],
        // Inside Left, Center, Right open stone arches (9 distinct colored arch beams!)
        [0.25, 0.43], [0.29, 0.40], [0.33, 0.46],
        [0.49, 0.42], [0.53, 0.39], [0.56, 0.46],
        [0.72, 0.42], [0.75, 0.46], [0.77, 0.40],
        // Open river surface & arch spill (13 crisp jewel-toned pools!)
        [0.21, 0.53], [0.28, 0.54], [0.34, 0.57], [0.47, 0.55],
        [0.52, 0.57], [0.57, 0.59], [0.69, 0.57], [0.74, 0.59],
        [0.82, 0.60], [0.90, 0.62], [0.95, 0.69], [0.87, 0.74], [0.79, 0.68],
        // Foreground wooden dock planks, lower river & left stone plaza (12 lights casting bollard shadows!)
        [0.09, 0.68], [0.16, 0.76], [0.11, 0.88], [0.23, 0.84],
        [0.34, 0.75], [0.43, 0.73], [0.53, 0.75], [0.62, 0.77],
        [0.46, 0.85], [0.66, 0.87], [0.78, 0.88], [0.91, 0.86],
      ];
      for (let i = 0; i < anchors.length; i++) {
        const col = NEON_PALETTE[i % NEON_PALETTE.length];
        const vPos = anchors[i][1];
        const isLower = vPos >= 0.35;
        out.push({
          u: anchors[i][0],
          v: vPos,
          color: col,
          radius: (isLower ? 0.064 : 0.044) + (i % 4) * 0.009,
          intensity: (isLower ? 0.64 : 0.28) + (i % 3) * (isLower ? 0.11 : 0.05),
          phase: i * 1.17,
          orbitU: (i % 3 === 0) ? 0.006 : 0.003,
          orbitV: (i % 2 === 0) ? 0.004 : 0.002,
        });
      }
    } else {
      // 55 vibrant multi-color neon lights across L2 Bronze Age Citadel, River, Quarry, Farms & Harbor
      const rows = 5;
      const cols = 11; // 5 * 11 = 55 lights distributed artistically below horizon (v: 0.24..0.92)
      let idx = 0;
      for (let r = 0; r < rows; r++) {
        const vBase = 0.25 + r * 0.162;
        for (let c = 0; c < cols; c++) {
          const uBase = 0.055 + c * 0.089 + ((r & 1) ? 0.032 : 0.0);
          const col = NEON_PALETTE[idx % NEON_PALETTE.length];
          out.push({
            u: Math.min(0.955, uBase),
            v: Math.min(0.93, vBase + Math.sin(c * 1.3 + r) * 0.022),
            color: col,
            radius: 0.052 + (idx % 4) * 0.009,
            intensity: 0.44 + (idx % 3) * 0.09,
            phase: idx * 0.93,
            orbitU: 0.005,
            orbitV: 0.003,
          });
          idx++;
        }
      }
    }
    return out;
  }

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

  function createAddBlendState() {
    const st = PIXI.State.for2d();
    st.blend = true;
    st.blendMode = PIXI.BLEND_MODES.ADD;
    return st;
  }

  class StarfireT5RadianceCascadesPass {
    /**
     * @param {PIXI.Renderer} renderer Shared PixiJS WebGL2 renderer
     * @param {number} [W=1344] Scene viewport width (for reference/composite convenience)
     * @param {number} [H=756] Scene viewport height
     */
    constructor(renderer, W = 1344, H = 756) {
      this.renderer = renderer;
      this.W = W | 0;
      this.H = H | 0;
      this.rcW = RC_W;
      this.rcH = RC_H;
      this.resolveW = RESOLVE_W;
      this.resolveH = RESOLVE_H;
      this.destroyed = false;

      // Render Targets (all standard RGBA8, resolution 1)
      this.rcLightRT = createRGBA8RT(RC_W, RC_H, false);      // LINEAR additive light emitter buffer
      this.sceneRT   = createRGBA8RT(RC_W, RC_H, false);      // LINEAR HDR emissive + A occluder
      this.jfaA      = createRGBA8RT(RC_W, RC_H, true);       // NEAREST 16-bit packed UV seeds
      this.jfaB      = createRGBA8RT(RC_W, RC_H, true);       // NEAREST ping-pong JFA buffer
      this.sdfRT     = createRGBA8RT(RC_W, RC_H, true);       // NEAREST RG16 distPx/512 + B occ
      this.cascA     = createRGBA8RT(RC_W, RC_H, true);       // NEAREST cascade ping-pong A
      this.cascB     = createRGBA8RT(RC_W, RC_H, true);       // NEAREST cascade ping-pong B
      this.finalRT   = createRGBA8RT(RESOLVE_W, RESOLVE_H, false); // LINEAR silky-smooth GI lightmap

      // Shared geometries & WebGL states
      this.rcQuadGeo = makeQuadGeo(0, 0, RC_W, RC_H);
      this.resolveQuadGeo = makeQuadGeo(0, 0, RESOLVE_W, RESOLVE_H);
      this._noBlendState = createNoBlendState();
      this._addBlendState = createAddBlendState();
      this._emptyClearContainer = new PIXI.Container();

      // Clear finalRT once so frame 0 has zero secondary bounce
      if (this.renderer) {
        this.renderer.render(this._emptyClearContainer, { renderTexture: this.finalRT, clear: true });
      }

      // O(1) Batched Light Stamp Geometry (up to MAX_STAMP_LIGHTS quads in 1 draw call!)
      this._lightPosArr = new Float32Array(MAX_STAMP_LIGHTS * 4 * 2);
      this._lightUvArr  = new Float32Array(MAX_STAMP_LIGHTS * 4 * 2);
      this._lightColArr = new Float32Array(MAX_STAMP_LIGHTS * 4 * 4);
      const idxArr = new Uint16Array(MAX_STAMP_LIGHTS * 6);
      for (let i = 0; i < MAX_STAMP_LIGHTS; i++) {
        const v0 = i * 4;
        const u0 = v0 * 2;
        this._lightUvArr[u0 + 0] = -1; this._lightUvArr[u0 + 1] = -1;
        this._lightUvArr[u0 + 2] =  1; this._lightUvArr[u0 + 3] = -1;
        this._lightUvArr[u0 + 4] =  1; this._lightUvArr[u0 + 5] =  1;
        this._lightUvArr[u0 + 6] = -1; this._lightUvArr[u0 + 7] =  1;
        const k = i * 6;
        idxArr[k + 0] = v0 + 0; idxArr[k + 1] = v0 + 1; idxArr[k + 2] = v0 + 2;
        idxArr[k + 3] = v0 + 0; idxArr[k + 4] = v0 + 2; idxArr[k + 5] = v0 + 3;
      }
      this._lightGeo = new PIXI.Geometry()
        .addAttribute('aVertexPosition', this._lightPosArr, 2)
        .addAttribute('aLocalUv', this._lightUvArr, 2)
        .addAttribute('aLightColor', this._lightColArr, 4)
        .addIndex(idxArr);
      this._lightShader = PIXI.Shader.from(LIGHT_STAMP_VERT, LIGHT_STAMP_FRAG, {});
      this._lightMesh = new PIXI.Mesh(this._lightGeo, this._lightShader, this._addBlendState);

      // Step 1: Scene Extract Mesh
      this.extractUniforms = {
        uAlbedo: PIXI.Texture.WHITE,
        uDepth: PIXI.Texture.WHITE,
        uNormal: PIXI.Texture.WHITE,
        uEmissive: PIXI.Texture.EMPTY,
        uWaterMask: PIXI.Texture.EMPTY,
        uL3OccMask: PIXI.Texture.EMPTY,
        uLightTex: this.rcLightRT,
        uPrevGI: this.finalRT,
        uRCSize: new Float32Array([RC_W, RC_H]),
        uIsL3: 0.0,
        uHasL3Occ: 0.0,
        uEmissiveBoost: 1.15,
        uLightBoost: 1.0,
        uBounceStrength: 0.24,
      };
      this.extractMesh = new PIXI.Mesh(
        this.rcQuadGeo,
        PIXI.Shader.from(BASE_VERT, RC_SCENE_EXTRACT_FRAG, this.extractUniforms),
        this._noBlendState
      );

      // Step 2: Cached Jump Flooding SDF Meshes
      this.jfaInitUniforms = {
        uSceneTex: this.sceneRT,
        uRCSize: new Float32Array([RC_W, RC_H]),
      };
      this.jfaInitMesh = new PIXI.Mesh(
        this.rcQuadGeo,
        PIXI.Shader.from(BASE_VERT, JFA_INIT_FRAG, this.jfaInitUniforms),
        this._noBlendState
      );

      this.jfaStepUniforms = {
        uJfaTex: this.jfaA,
        uRCSize: new Float32Array([RC_W, RC_H]),
        uStepPx: 256.0,
      };
      this.jfaStepMesh = new PIXI.Mesh(
        this.rcQuadGeo,
        PIXI.Shader.from(BASE_VERT, JFA_STEP_FRAG, this.jfaStepUniforms),
        this._noBlendState
      );

      this.jfaDistUniforms = {
        uJfaTex: this.jfaB,
        uSceneTex: this.sceneRT,
        uRCSize: new Float32Array([RC_W, RC_H]),
      };
      this.jfaDistMesh = new PIXI.Mesh(
        this.rcQuadGeo,
        PIXI.Shader.from(BASE_VERT, JFA_DIST_FRAG, this.jfaDistUniforms),
        this._noBlendState
      );

      // Step 3: 5-Level Radiance Cascades Mesh (C4 -> C3 -> C2 -> C1 -> C0)
      this.cascUniforms = {
        uSceneTex: this.sceneRT,
        uSdfTex: this.sdfRT,
        uUpperCasc: this.cascB,
        uCascadeIdx: 4.0,
        uIsTopCascade: 1.0,
        uRCSize: new Float32Array([RC_W, RC_H]),
      };
      this.cascMesh = new PIXI.Mesh(
        this.rcQuadGeo,
        PIXI.Shader.from(BASE_VERT, RC_CASCADE_FRAG, this.cascUniforms),
        this._noBlendState
      );

      // Step 4: Resolve Mesh (C0 -> finalRT at 256x144)
      this.resolveUniforms = {
        uCasc0: this.cascA,
        uSceneTex: this.sceneRT,
        uRCSize: new Float32Array([RC_W, RC_H]),
        uResolveSize: new Float32Array([RESOLVE_W, RESOLVE_H]),
      };
      this.resolveMesh = new PIXI.Mesh(
        this.resolveQuadGeo,
        PIXI.Shader.from(BASE_VERT, RC_RESOLVE_FRAG, this.resolveUniforms),
        this._noBlendState
      );

      // Cached SDF invalidation state
      this.sdfDirty = true;
      this._lastIsL3 = null;
      this._lastDepthTex = null;
      this._lastOccTex = null;
      this._lastSceneKey = null;

      // Prebuilt 55-light neon stress sets
      this._neonLightsL3 = buildNeonStressLights(true);
      this._neonLightsL2 = buildNeonStressLights(false);

      // Performance telemetry
      this._perf = {
        rcW: RC_W,
        rcH: RC_H,
        resolveW: RESOLVE_W,
        resolveH: RESOLVE_H,
        cascades: 5,
        lightCount: 0,
        neonStress: false,
        sdfRebuiltLastFrame: false,
        sdfBuildCount: 0,
        sdfRebuildMs: 0,
        lightStampMs: 0,
        sceneExtractMs: 0,
        cascadeMs: 0,
        resolveMs: 0,
        totalMs: 0,
        vramBytes: this.getVramBytes(),
      };
    }

    /**
     * Exact RGBA8 VRAM footprint of all T5 render targets:
     *   7 x (512x288x4) + 1 x (256x144x4) = 4,276,224 bytes (~4.08 MB).
     * @returns {number} Bytes
     */
    getVramBytes() {
      return (7 * this.rcW * this.rcH + this.resolveW * this.resolveH) * 4;
    }

    /**
     * Returns detailed timing and diagnostic metrics for Render Lab HUD / benchmarks.
     */
    getPerfTelemetry() {
      this._perf.vramBytes = this.getVramBytes();
      return Object.assign({}, this._perf);
    }

    /**
     * Marks the cached JFA SDF dirty so it rebuilds once on the next update().
     */
    markSdfDirty() {
      this.sdfDirty = true;
    }

    /**
     * Packs active native + optional 55-light neon stress emitters into the single batched
     * quad geometry and renders them into rcLightRT in ONE draw call (O(1) light scaling!).
     * @private
     */
    _stampLights(renderer, inputs) {
      const pos = this._lightPosArr;
      const col = this._lightColArr;
      const isL3 = !!(inputs && inputs.isL3);
      const neonStress = !!(inputs && inputs.neonStress);
      const time = (inputs && typeof inputs.time === 'number') ? inputs.time : 0.0;
      let count = 0;

      const pushLight = (u, v, r, g, b, radiusUv, intensity) => {
        if (count >= MAX_STAMP_LIGHTS) return;
        if (!(intensity > 0.005)) return;
        const cx = u * RC_W;
        const cy = v * RC_H;
        // Clamp physical emitter size in 512x288 for crisp-yet-soft penumbra shadows
        const halfPx = Math.max(5.5, Math.min(14.5, (radiusUv || 0.12) * 58.0));
        const x0 = cx - halfPx;
        const y0 = cy - halfPx;
        const x1 = cx + halfPx;
        const y1 = cy + halfPx;

        const pBase = count * 8;
        pos[pBase + 0] = x0; pos[pBase + 1] = y0;
        pos[pBase + 2] = x1; pos[pBase + 3] = y0;
        pos[pBase + 4] = x1; pos[pBase + 5] = y1;
        pos[pBase + 6] = x0; pos[pBase + 7] = y1;

        // Scale HDR core energy so 2D 1/(2*pi*r) solid-angle integration produces rich GI pools
        const gain = intensity * 6.2;
        const cBase = count * 16;
        for (let vi = 0; vi < 4; vi++) {
          const o = cBase + vi * 4;
          col[o + 0] = r;
          col[o + 1] = g;
          col[o + 2] = b;
          col[o + 3] = gain;
        }
        count++;
      };

      // 1. Accept JS array of light objects: [{ u, v, color:[r,g,b], radius, intensity }]
      const lights = inputs && inputs.lights;
      if (Array.isArray(lights)) {
        for (let i = 0; i < lights.length; i++) {
          const l = lights[i];
          if (!l) continue;
          const u = (l.u !== undefined) ? l.u : l.x;
          const v = (l.v !== undefined) ? l.v : l.y;
          if (typeof u !== 'number' || typeof v !== 'number') continue;
          const lr = Array.isArray(l.color) ? l.color[0] : (l.r !== undefined ? l.r : 1.0);
          const lg = Array.isArray(l.color) ? l.color[1] : (l.g !== undefined ? l.g : 0.6);
          const lb = Array.isArray(l.color) ? l.color[2] : (l.b !== undefined ? l.b : 0.2);
          pushLight(u, v, lr, lg, lb, l.radius || 0.12, l.intensity !== undefined ? l.intensity : 1.0);
        }
      } else if (lights && lights.posRad && lights.colInt) {
        // 2. Accept paired Float32Arrays { posRad, colInt, count } (painterly_cinema_exp format)
        const n = Math.min(lights.count || 0, Math.floor(lights.posRad.length / 4));
        for (let i = 0; i < n; i++) {
          const o = i * 4;
          pushLight(
            lights.posRad[o + 0], lights.posRad[o + 1],
            lights.colInt[o + 0], lights.colInt[o + 1], lights.colInt[o + 2],
            lights.posRad[o + 2], lights.colInt[o + 3]
          );
        }
      }

      // 3. Also accept direct flat arrays on inputs (inputs.lightPosRad, inputs.lightColInt, inputs.lightCount)
      if (inputs && inputs.lightPosRad && inputs.lightColInt && inputs.lightCount > 0) {
        const n = Math.min(inputs.lightCount, Math.floor(inputs.lightPosRad.length / 4));
        for (let i = 0; i < n; i++) {
          const o = i * 4;
          pushLight(
            inputs.lightPosRad[o + 0], inputs.lightPosRad[o + 1],
            inputs.lightColInt[o + 0], inputs.lightColInt[o + 1], inputs.lightColInt[o + 2],
            inputs.lightPosRad[o + 2], inputs.lightColInt[o + 3]
          );
        }
      }

      // 4. Optional 55-Light Multi-Color Neon Stress Test (O(1) light scaling proof!)
      if (neonStress) {
        const set = isL3 ? this._neonLightsL3 : this._neonLightsL2;
        for (let i = 0; i < set.length; i++) {
          const nl = set[i];
          const pulse = 0.78 + 0.32 * Math.sin(time * (2.2 + (i % 5) * 0.45) + nl.phase);
          const du = Math.sin(time * 0.85 + nl.phase) * nl.orbitU;
          const dv = Math.cos(time * 0.72 + nl.phase * 1.3) * nl.orbitV;
          pushLight(
            Math.max(0.02, Math.min(0.98, nl.u + du)),
            Math.max(0.04, Math.min(0.96, nl.v + dv)),
            nl.color[0], nl.color[1], nl.color[2],
            nl.radius,
            nl.intensity * pulse
          );
        }
      }

      // Clear rcLightRT to black, then draw all active lights in ONE additive draw call
      renderer.render(this._emptyClearContainer, { renderTexture: this.rcLightRT, clear: true });
      if (count > 0) {
        this._lightGeo.getBuffer('aVertexPosition').update();
        this._lightGeo.getBuffer('aLightColor').update();
        this._lightMesh.start = 0;
        this._lightMesh.size = count * 6;
        renderer.render(this._lightMesh, { renderTexture: this.rcLightRT, clear: false });
      }
      return count;
    }

    /**
     * Step 2: Rebuilds the cached 16-bit Euclidean SDF via Jump Flooding (1 init + 9 steps + 1 dist).
     * Runs ONLY when sdfDirty === true (0ms per-frame cost during steady playback!).
     * @param {PIXI.Renderer} [renderer]
     */
    rebuildSdf(renderer) {
      const r = renderer || this.renderer;
      if (!r || this.destroyed) return this.sdfRT;

      const t0 = performance.now();

      // JFA Init: seed occluder pixels from sceneRT.a > 0.5 into jfaA
      this.jfaInitUniforms.uSceneTex = this.sceneRT;
      r.render(this.jfaInitMesh, { renderTexture: this.jfaA, clear: true });

      // 9 JFA Jump Passes: step = 256, 128, 64, 32, 16, 8, 4, 2, 1 (512px -> 1px exact!)
      let src = this.jfaA;
      let dst = this.jfaB;
      const steps = [256, 128, 64, 32, 16, 8, 4, 2, 1];
      for (let i = 0; i < steps.length; i++) {
        this.jfaStepUniforms.uJfaTex = src;
        this.jfaStepUniforms.uStepPx = steps[i];
        r.render(this.jfaStepMesh, { renderTexture: dst, clear: true });
        const tmp = src;
        src = dst;
        dst = tmp;
      }

      // JFA Dist: compute exact Euclidean distance distPx/512 packed into RG16 + occ in B
      this.jfaDistUniforms.uJfaTex = src;
      this.jfaDistUniforms.uSceneTex = this.sceneRT;
      r.render(this.jfaDistMesh, { renderTexture: this.sdfRT, clear: true });

      this.sdfDirty = false;
      this._perf.sdfRebuildMs = performance.now() - t0;
      this._perf.sdfBuildCount += 1;
      return this.sdfRT;
    }

    /**
     * Executes the full 5-Level Radiance Cascades pipeline for the current frame:
     *   0. O(1) batched additive light stamping -> rcLightRT
     *   1. Scene occluder + emissive + 1-bounce extraction -> sceneRT
     *   2. Cached JFA SDF rebuild (ONLY when sdfDirty === true!) -> sdfRT
     *   3. Top-down 5-Level Radiance Cascades merge (C4 -> C3 -> C2 -> C1 -> C0) -> cascA
     *   4. Edge-aware C0 angular resolve -> finalRT (256x144)
     *
     * @param {PIXI.Renderer} renderer
     * @param {Object} inputs { albedo, depth, normal, emissive, waterMask, l3OccMask, isL3,
     *                          lights, neonStress, time, forceRebuildSdf, sceneKey,
     *                          emissiveBoost, lightBoost, bounceStrength }
     * @returns {PIXI.RenderTexture} finalRT (256x144 LINEAR Reinhard-HDR indirect GI lightmap)
     */
    update(renderer, inputs) {
      const r = renderer || this.renderer;
      if (!r || this.destroyed) return this.finalRT;

      const inp = inputs || {};
      const tFrame0 = performance.now();

      // Step 0: O(1) Light Stamping
      const tStamp0 = performance.now();
      const lightCount = this._stampLights(r, inp);
      const tStamp1 = performance.now();

      // Step 1: Scene Emissive & Occluder Extraction
      const isL3 = !!inp.isL3;
      const depthTex = inp.depth || PIXI.Texture.WHITE;
      const occTex = inp.l3OccMask || null;
      const hasOcc = !!(occTex && occTex !== PIXI.Texture.EMPTY);

      this.extractUniforms.uAlbedo = inp.albedo || PIXI.Texture.WHITE;
      this.extractUniforms.uDepth = depthTex;
      this.extractUniforms.uNormal = inp.normal || PIXI.Texture.WHITE;
      this.extractUniforms.uEmissive = inp.emissive || PIXI.Texture.EMPTY;
      this.extractUniforms.uWaterMask = inp.waterMask || PIXI.Texture.EMPTY;
      this.extractUniforms.uL3OccMask = hasOcc ? occTex : PIXI.Texture.EMPTY;
      this.extractUniforms.uLightTex = this.rcLightRT;
      this.extractUniforms.uPrevGI = this.finalRT;
      this.extractUniforms.uIsL3 = isL3 ? 1.0 : 0.0;
      this.extractUniforms.uHasL3Occ = hasOcc ? 1.0 : 0.0;
      this.extractUniforms.uEmissiveBoost = (typeof inp.emissiveBoost === 'number') ? inp.emissiveBoost : 1.15;
      this.extractUniforms.uLightBoost = (typeof inp.lightBoost === 'number') ? inp.lightBoost : 1.0;
      this.extractUniforms.uBounceStrength = (typeof inp.bounceStrength === 'number') ? inp.bounceStrength : 0.24;

      const tExt0 = performance.now();
      r.render(this.extractMesh, { renderTexture: this.sceneRT, clear: true });
      const tExt1 = performance.now();

      // Step 2: Cached JFA SDF Rebuild (strictly only when geometry/layer/stage changed or forced!)
      const sceneKey = inp.sceneKey !== undefined ? inp.sceneKey : null;
      if (
        inp.forceRebuildSdf ||
        this.sdfDirty ||
        isL3 !== this._lastIsL3 ||
        depthTex !== this._lastDepthTex ||
        occTex !== this._lastOccTex ||
        sceneKey !== this._lastSceneKey
      ) {
        this._lastIsL3 = isL3;
        this._lastDepthTex = depthTex;
        this._lastOccTex = occTex;
        this._lastSceneKey = sceneKey;
        this.rebuildSdf(r);
        this._perf.sdfRebuiltLastFrame = true;
      } else {
        this._perf.sdfRebuiltLastFrame = false;
      }

      // Step 3: 5-Level Top-Down Radiance Cascades (C4 -> C3 -> C2 -> C1 -> C0)
      // Target schedule ensures C0 ALWAYS lands in cascA:
      //   c=4 -> cascA, c=3 -> cascB, c=2 -> cascA, c=1 -> cascB, c=0 -> cascA
      const tCasc0 = performance.now();
      this.cascUniforms.uSceneTex = this.sceneRT;
      this.cascUniforms.uSdfTex = this.sdfRT;

      let prevCasc = this.cascB;
      let currCasc = this.cascA;
      for (let c = 4; c >= 0; c--) {
        this.cascUniforms.uCascadeIdx = c;
        this.cascUniforms.uIsTopCascade = (c === 4) ? 1.0 : 0.0;
        this.cascUniforms.uUpperCasc = prevCasc;
        r.render(this.cascMesh, { renderTexture: currCasc, clear: true });
        const tmp = prevCasc;
        prevCasc = currCasc;
        currCasc = tmp;
      }
      // After loop, prevCasc holds the just-written C0 cascade (cascA)
      const tCasc1 = performance.now();

      // Step 4: Resolve C0 -> finalRT (256x144 silky-smooth indirect GI lightmap)
      const tRes0 = performance.now();
      this.resolveUniforms.uCasc0 = prevCasc;
      this.resolveUniforms.uSceneTex = this.sceneRT;
      r.render(this.resolveMesh, { renderTexture: this.finalRT, clear: true });
      const tRes1 = performance.now();

      // Record telemetry
      this._perf.lightCount = lightCount;
      this._perf.neonStress = !!inp.neonStress;
      this._perf.lightStampMs = tStamp1 - tStamp0;
      this._perf.sceneExtractMs = tExt1 - tExt0;
      this._perf.cascadeMs = tCasc1 - tCasc0;
      this._perf.resolveMs = tRes1 - tRes0;
      this._perf.totalMs = tRes1 - tFrame0;

      return this.finalRT;
    }

    /**
     * Destroys all GPU render targets, geometries, meshes, and shaders owned by this pass.
     */
    destroy() {
      if (this.destroyed) return;
      this.destroyed = true;
      const meshes = [
        this._lightMesh, this.extractMesh, this.jfaInitMesh,
        this.jfaStepMesh, this.jfaDistMesh, this.cascMesh, this.resolveMesh,
      ];
      for (let i = 0; i < meshes.length; i++) {
        try { if (meshes[i]) meshes[i].destroy({ children: false }); } catch (_) {}
      }
      const geos = [this._lightGeo, this.rcQuadGeo, this.resolveQuadGeo];
      for (let i = 0; i < geos.length; i++) {
        try { if (geos[i]) geos[i].destroy(); } catch (_) {}
      }
      const rts = [
        this.rcLightRT, this.sceneRT, this.jfaA, this.jfaB,
        this.sdfRT, this.cascA, this.cascB, this.finalRT,
      ];
      for (let i = 0; i < rts.length; i++) {
        try { if (rts[i]) rts[i].destroy(true); } catch (_) {}
      }
      try { if (this._emptyClearContainer) this._emptyClearContainer.destroy({ children: false }); } catch (_) {}
      this.rcLightRT = null;
      this.sceneRT = null;
      this.jfaA = null;
      this.jfaB = null;
      this.sdfRT = null;
      this.cascA = null;
      this.cascB = null;
      this.finalRT = null;
    }
  }

  global.StarfireRenderLabModules = global.StarfireRenderLabModules || {};
  global.StarfireRenderLabModules.T5 = {
    BASE_VERT,
    GLSL_NOISE,
    LIGHT_STAMP_VERT,
    LIGHT_STAMP_FRAG,
    RC_SCENE_EXTRACT_FRAG,
    JFA_INIT_FRAG,
    JFA_STEP_FRAG,
    JFA_DIST_FRAG,
    RC_CASCADE_FRAG,
    RC_RESOLVE_FRAG,
    RC_DEBUG_SDF_FRAG,
    StarfireT5RadianceCascadesPass,
  };
})(typeof window !== 'undefined' ? window : globalThis);
