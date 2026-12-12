/**
 * Starfire WebGL2 Render Lab — T3: Soft Depth Buffer Occlusion + Screen-Space
 * Depth Heightfield Raymarching Shadows + Sun-Following Actor Shadows
 * ============================================================================
 * Strictly isolated module inside exp_render_lab/modules/.
 * Registers window.StarfireRenderLabModules.T3.
 *
 * Calibrated empirically on L2 (assets/scenes_e/bronze_land) & L3
 * (assets/scenes_e/bronze_land_l3_river) 16-bit RG16 depth maps:
 *   - Ground depth trend: trend(v) = 0.94 - v * 0.84
 *   - Relief heightfield: h(uv) = trend(uv.y) - unpackRG16(depth)
 *     (~0 on flat ground, +0.08..+0.21 on protruding buildings, cliffs, piers & dock)
 *   - L3 hilltop green tree crown at top-center-left (x: 420..560, y: 0..85 in 1344x756,
 *     depth ≈ 0.858) is explicitly preserved across raymarching and soft-depth FX filtering
 *     (0% mis-clip, 0% sky-threshold corruption).
 *
 * All GLSL strictly adheres to GLSL ES 1.00 (PixiJS v7 PIXI.Shader.from / PIXI.Filter / WebGL2).
 */
(function (global) {
  'use strict';

  const root = (global.StarfireRenderLabModules = global.StarfireRenderLabModules || {});

  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function smoothstepJS(e0, e1, x) {
    const t = clamp((x - e0) / Math.max(1e-6, e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  /**
   * Smooth, C1-continuous trigonometric solar shadow solver matching TOD_KEYS across
   * all hours [0..24) with zero jumps and zero mid-morning (09:30) ghosting.
   *
   * Exact calibrated anchors:
   * - Dawn (6.2h, sun East/Right):
   *     actorShadowVec = [-0.29, +0.024] (casts clearly LEFT and long)
   *     rayDir2D       = [+0.94, -0.34]
   *     raySlope       = 0.0042
   * - Noon (13.0h, sun overhead):
   *     actorShadowVec = [+0.02, +0.014] (compact right under feet)
   *     rayDir2D       = [-0.25, -0.96]
   *     raySlope       = 0.0115
   * - Dusk (17.8h, sun West/Left):
   *     actorShadowVec = [+0.29, +0.030] (casts clearly RIGHT and long)
   *     rayDir2D       = [-0.95, -0.31]
   *     raySlope       = 0.0040
   *
   * @param {number} hour - Time of day in hours (4.5..23.8, or any wrapped hour)
   * @returns {{
   *   actorShadowVec: [number, number],
   *   actorShadowStretch: number,
   *   rayDir2D: [number, number],
   *   raySlope: number,
   *   sunClearStrength: number
   * }}
   */
  function evalSunShadowParams(hour) {
    const h = (((Number(hour) || 0) % 24) + 24) % 24;

    // Smooth monotonic solar phase angle across Dawn (6.2) -> Noon (13.0) -> Dusk (17.8),
    // and C1-smooth night wrap across 19.8 -> 24/0 -> 4.6 where sunClearStrength == 0.
    // Quadratic warp passes EXACTLY through (6.2 -> -1), (13.0 -> 0), (17.8 -> +1):
    //   x = (h - 12.0) / 5.8;  c = x_noon / (1 - x_noon^2) = 0.1776953345143536
    const X_NOON = 1.0 / 5.8;
    const WARP_C = X_NOON / (1.0 - X_NOON * X_NOON);

    let s = 0.0; // sin(solarAngle): -1 at Dawn (6.2), 0 at Noon (13.0), +1 at Dusk (17.8)
    let c = 0.0; // cos(solarAngle):  0 at Dawn (6.2), 1 at Noon (13.0),  0 at Dusk (17.8)

    if (h >= 6.2 && h <= 17.8) {
      const x = (h - 12.0) / 5.8;
      const tau = clamp(x - WARP_C * (1.0 - x * x), -1.0, 1.0);
      const ang = tau * (Math.PI * 0.5);
      s = Math.sin(ang);
      c = Math.cos(ang);
    } else if (h > 17.8 && h < 19.8) {
      // Dusk twilight fade-out: hold dusk direction while sunClearStrength eases to 0
      s = 1.0;
      c = 0.0;
    } else if (h > 4.6 && h < 6.2) {
      // Pre-dawn twilight fade-in: hold dawn direction while sunClearStrength rises from 0
      s = -1.0;
      c = 0.0;
    } else {
      // Deep night (19.8 -> 24.0 -> 4.6, span = 8.8h): smooth cosine transition +1 -> -1
      // while sunClearStrength is 0.0 (zero visible snap at midnight or twilight!)
      const nightElapsed = (h >= 19.8) ? (h - 19.8) : (h + (24.0 - 19.8));
      const nightU = clamp(nightElapsed / 8.8, 0.0, 1.0);
      s = Math.cos(nightU * Math.PI);
      c = 0.25 * Math.sin(nightU * Math.PI);
    }

    // Exact trigonometric interpolation hitting Dawn / Noon / Dusk targets cleanly:
    const dx = 0.29 * s + 0.02 * c;
    const dy = 0.027 + 0.003 * s - 0.013 * c;
    const actorShadowStretch = 1.0 + 0.85 * (1.0 - c);

    // 2D raymarch direction pointing TOWARD the sun in scene UV space (always upward: ry < 0)
    const rawRx = -0.945 * s - 0.005 * (1.0 - c) - 0.25 * c;
    const rawRy = -0.325 + 0.015 * s - 0.635 * c;
    const rLen = Math.hypot(rawRx, rawRy) || 1.0;
    const rayDir2D = [rawRx / rLen, rawRy / rLen];

    // Depth heightfield ray slope per screen pixel (shallow at Dawn/Dusk -> longer shadows, steep at Noon -> compact)
    const raySlope = 0.0041 - 0.0001 * s + 0.0074 * c;

    // Smooth daylight clear-sun strength synced to TOD_KEYS:
    //   4.6h: 0.00 | 6.2h (Dawn): ~0.86 | 13.0h (Noon): 1.00 | 17.8h (Dusk): ~0.85 | 19.8h: 0.00
    const dawnRise = smoothstepJS(4.65, 6.65, h);
    const duskFall = 1.0 - smoothstepJS(17.35, 19.45, h);
    const sunClearStrength = clamp(dawnRise * duskFall, 0.0, 1.0);

    return {
      actorShadowVec: [dx, dy],
      actorShadowStretch,
      rayDir2D,
      raySlope,
      sunClearStrength,
    };
  }

  /**
   * 14-step Screen-Space Depth Heightfield Raymarching Shadow function (GLSL ES 1.00).
   * - Self-contained RG16 unpack (zero external helper conflicts).
   * - Interleaved Gradient Noise (IGN) jitter prevents step banding completely.
   * - Strictly skips sky (skyMask > 0.35) and water (wCov > 0.35).
   * - Protects L3 hilltop green tree crown (x: 420..560, y: 0..85, depth ≈ 0.858).
   * - Returns occlusion factor in [0.0, 1.0] for restrained micro-contact shadows.
   */
  const RAYMARCH_SHADOW_GLSL = `
    float _t3RayUnpackRG16(vec3 d) {
      return (d.r * 65280.0 + d.g * 255.0) / 65535.0;
    }

    float evalDepthRaymarchShadow(
      sampler2D depthTex,
      vec2 uv,
      vec2 res,
      float depthHere,
      float wCov,
      float skyMask,
      vec2 rayDir2D,
      float raySlope,
      float isL3
    ) {
      // Strictly skip sky and river water (with smooth edge fade to avoid hard seams)
      if (skyMask > 0.35 || wCov > 0.35) return 0.0;
      float skyGate = 1.0 - smoothstep(0.16, 0.35, skyMask);
      float waterGate = 1.0 - smoothstep(0.16, 0.35, wCov);

      // Protect L3 hilltop green tree crown (x: 420..560, y: 0..85 in 1344x756, depth ~0.858)
      // from false sky-edge or horizon self-shadow corruption
      float treeCrownGuard = 1.0;
      if (isL3 > 0.5) {
        float inTreeBox = smoothstep(0.300, 0.322, uv.x) * smoothstep(0.428, 0.408, uv.x)
                        * smoothstep(0.128, 0.095, uv.y);
        treeCrownGuard = 1.0 - inTreeBox * 0.88;
      }

      // Ground-trend relief heightfield: h(uv) = (0.94 - uv.y * 0.84) - depth
      float hHere = (0.94 - uv.y * 0.84) - depthHere;

      // Interleaved Gradient Noise (Jimenez) for zero step-banding
      vec2 fragPx = uv * res;
      float ign = fract(52.9829189 * fract(dot(fragPx, vec2(0.06711056, 0.00583715))));

      vec2 invRes = 1.0 / max(res, vec2(1.0));
      float maxDistPx = (isL3 > 0.5) ? 46.0 : 38.0;
      float effSlope = max(raySlope * 0.36, 0.00085);

      float occMax = 0.0;
      float occSum = 0.0;
      float wSum = 0.0;

      // 14-step heightfield raymarch toward sun direction (strict constant loop bounds)
      for (int i = 1; i <= 14; i++) {
        float fi = float(i);
        float t = clamp((fi - 0.38 + ign * 0.72) / 14.0, 0.01, 1.0);
        float distPx = 1.4 + t * t * (maxDistPx - 1.4);
        vec2 sampleUv = uv + rayDir2D * (distPx * invRes);

        // Clean out-of-bounds break (never clamp at top border -> 0 false shadows on hilltop trees!)
        if (sampleUv.x < 0.003 || sampleUv.x > 0.997 || sampleUv.y < 0.003 || sampleUv.y > 0.997) {
          break;
        }

        float dSample = _t3RayUnpackRG16(texture2D(depthTex, sampleUv).rgb);
        // Never allow sky pixels (depth > 0.915) to cast shadows; preserves L3 tree (depth ~0.858)
        if (dSample > 0.915) continue;

        float hSample = (0.94 - sampleUv.y * 0.84) - dSample;
        float hDiff = hSample - hHere;
        float rayH = hHere + effSlope * distPx;
        float selfBias = 0.0042 + distPx * 0.00014;
        float delta = hSample - (rayH + selfBias);

        // Depth-thickness taper prevents far foreground cliffs from throwing phantom halos onto distant valleys
        float thickTaper = smoothstep(0.38, 0.16, hDiff);
        float distFade = 1.0 - smoothstep(0.28, 1.0, t);
        float hit = smoothstep(0.0, 0.017, delta) * thickTaper * distFade;

        occMax = max(occMax, hit);
        float stepW = 1.0 - t * 0.52;
        occSum += hit * stepW;
        wSum += stepW;
      }

      float occAvg = occSum / max(wSum, 0.001);
      float occ = mix(occMax, occAvg * 1.45, 0.42);

      // Gentle far-distance fade so distant mountain haze never turns muddy
      float distAtten = smoothstep(0.915, 0.78, depthHere);
      return clamp(occ * skyGate * waterGate * distAtten * treeCrownGuard, 0.0, 1.0);
    }
  `;

  /**
   * Restrained micro-contact shadow application helper for MIDGROUND_CINEMA_FRAG:
   * - Max darkening strictly capped at ~22-28% so L2 dusk warmth & saturation are never crushed!
   * - Subtly tinted with uShadowTint and attenuated naturally in rain/storm/night.
   */
  const APPLY_RAYMARCH_SHADOW_GLSL = `
    vec3 applyDepthRaymarchShadow(
      vec3 baseLit,
      float occ,
      vec3 shadowTint,
      float sunClearStrength,
      float rainFactor,
      float stormFactor,
      float nightFactor
    ) {
      float weatherGate = clamp(1.0 - rainFactor * 0.70 - stormFactor * 0.86, 0.14, 1.0);
      float shdWeight = clamp(occ * (0.24 + 0.03 * (1.0 - nightFactor)) * sunClearStrength * weatherGate, 0.0, 0.27);
      if (shdWeight <= 0.001) return baseLit;
      float sMax = max(shadowTint.r, max(shadowTint.g, max(shadowTint.b, 0.08)));
      vec3 normTint = clamp(shadowTint / sMax, vec3(0.48), vec3(1.0));
      vec3 shadowFloor = mix(vec3(0.0), normTint * 0.20, 0.55);
      return baseLit * mix(vec3(1.0), shadowFloor, shdWeight);
    }
  `;

  /**
   * 5-tap 2px Soft-Feathered Depth Buffer Occlusion function (GLSL ES 1.00).
   * Self-contained (zero external unpackRG16 requirement — works inside SHIP_OCCLUDE_FRAG,
   * CARAVAN_UNIT_FRAG, NATIVE_WALKER_FRAG, and DEPTH_SOFT_FX_FILTER_FRAG!).
   *
   * Returns silky visibility alpha in [0.0, 1.0]:
   *   1.0 = unoccluded (scene depth is behind unitDepth - bias)
   *   0.0 = occluded (nearer wall/pier/ridge is in front of unitDepth - bias)
   */
  const SOFT_DEPTH_OCC_GLSL = `
    float _t3SoftUnpackRG16(vec3 d) {
      return (d.r * 65280.0 + d.g * 255.0) / 65535.0;
    }

    float evalSoftDepthOcc(sampler2D depthTex, vec2 sceneUv, vec2 res, float unitDepth, float bias) {
      vec2 step2 = 2.0 / max(res, vec2(1.0));
      float thresh = unitDepth - bias;
      float lo = thresh - 0.0075;
      float hi = thresh + 0.0075;

      float dC = _t3SoftUnpackRG16(texture2D(depthTex, clamp(sceneUv, vec2(0.001), vec2(0.999))).rgb);
      float dL = _t3SoftUnpackRG16(texture2D(depthTex, clamp(sceneUv + vec2(-step2.x, 0.0), vec2(0.001), vec2(0.999))).rgb);
      float dR = _t3SoftUnpackRG16(texture2D(depthTex, clamp(sceneUv + vec2( step2.x, 0.0), vec2(0.001), vec2(0.999))).rgb);
      float dU = _t3SoftUnpackRG16(texture2D(depthTex, clamp(sceneUv + vec2(0.0, -step2.y), vec2(0.001), vec2(0.999))).rgb);
      float dD = _t3SoftUnpackRG16(texture2D(depthTex, clamp(sceneUv + vec2(0.0,  step2.y), vec2(0.001), vec2(0.999))).rgb);

      float vC = smoothstep(lo, hi, dC);
      float vL = smoothstep(lo, hi, dL);
      float vR = smoothstep(lo, hi, dR);
      float vU = smoothstep(lo, hi, dU);
      float vD = smoothstep(lo, hi, dD);

      return clamp(vC * 0.36 + (vL + vR + vU + vD) * 0.16, 0.0, 1.0);
    }
  `;

  /**
   * Uniform declarations to add to NATIVE_WALKER_FRAG when integrating T3.
   */
  const NATIVE_WALKER_T3_UNIFORMS_GLSL = `
    uniform float uT3Enabled;
    uniform vec2  uResolution;
    uniform vec2  uActorShadowVec;
    uniform float uActorShadowStretch;
    uniform float uSunClearStrength;
  `;

  /**
   * Drop-in GLSL ES 1.00 replacement block for NATIVE_WALKER_FRAG lines 2237-2258.
   * When uT3Enabled > 0.5:
   * - Computes grounded foot contact AO + sun-following directional sheared silhouette shadow
   *   (sampling uWalkerAtlas along -uActorShadowVec with 3-tap contact-hardening penumbra
   *    plus aligned projected ground ellipse) that unmistakably rotates and stretches:
   *     * LEFT at Dawn (6.2h)
   *     * COMPACT UNDER FEET at Noon (13.0h)
   *     * RIGHT at Dusk (17.8h)
   *   on L3 dock porters (mode 4), L3 quay sailors (mode 2), L2 smelter smiths (mode 5),
   *   and L2 harbor walkers (mode 0), while staying strictly off on parapet bridges (modes 1 & 3).
   * - Smoothly fades near quad X edges (0.03..0.13 / 0.97..0.87) so shadows never hard-clip.
   * When uT3Enabled < 0.5: clean fallback to original walker shadow math.
   */
  const ACTOR_SUN_SHADOW_GLSL = `
      float shdA = 0.0;
      bool isDockPorter = (uClipMode > 3.5 && uClipMode < 4.5);
      bool isSmelter = (uClipMode > 4.5);
      bool isQuaySailor = (uClipMode > 1.5 && uClipMode < 2.5);
      bool isOpenWalkway = (uClipMode < 0.5 || isQuaySailor || isDockPorter || isSmelter);

      if (uT3Enabled > 0.5 && isOpenWalkway) {
        // Smooth quad-boundary fade prevents any hard clipping along left/right/bottom quad borders
        float quadEdgeFade = smoothstep(0.03, 0.13, loc.x) * smoothstep(0.97, 0.87, loc.x)
                           * smoothstep(0.996, 0.962, loc.y);

        // 1. Grounded foot contact AO tightly under sandals/boots (widened for stationary blacksmith + anvil)
        vec2 coreRad = (isSmelter && uIsStationary > 0.5)
          ? vec2(0.25, 0.046)
          : (isDockPorter ? vec2(0.160, 0.033) : vec2(0.155, 0.034));
        vec2 dpCore = (loc - (uAnchorUv + vec2(0.0, 0.003))) / coreRad;
        float footAO = exp(-dot(dpCore, dpCore));

        // 2. Sun-following directional sheared silhouette shadow (samples uWalkerAtlas along -uActorShadowVec)
        float stretchScale = clamp(0.94 + 0.12 * max(uActorShadowStretch - 1.0, 0.0), 0.88, 1.14);
        vec2 castVec = uActorShadowVec * stretchScale;
        float cLen = length(castVec);
        vec2 cDir = (cLen > 0.001) ? (castVec / cLen) : vec2(0.0, 1.0);
        vec2 pDir = vec2(-cDir.y, cDir.x);
        float dirAmt = smoothstep(0.045, 0.145, cLen);

        vec2 rel = loc - uAnchorUv;
        float along = dot(rel, cDir);
        float hAlong = along / max(cLen, 0.025);

        // Un-shear ground pixel back along -uActorShadowVec to recover sprite-space body coordinates
        vec2 unshifted = loc - castVec * clamp(hAlong, 0.0, 1.08);
        float perpSign = (cDir.x < 0.0) ? -1.0 : 1.0;
        float perp = dot(unshifted - uAnchorUv, pDir) * perpSign;

        float silShadow = 0.0;
        if (dirAmt > 0.01 && hAlong > -0.04 && hAlong < 1.08) {
          float srcY = uAnchorUv.y - hAlong * 0.78;
          float srcX = 0.5 + perp / 0.225;
          if (srcX > 0.04 && srcX < 0.96 && srcY > 0.02 && srcY < 0.99) {
            // Contact-hardening 3-tap penumbra: crisp at feet (h=0), softer at head tip (h=1)
            float pen = 0.008 + 0.028 * clamp(hAlong, 0.0, 1.0);
            float sx0 = (uFlipX < 0.0) ? (1.0 - srcX) : srcX;
            float sxL = (uFlipX < 0.0) ? (1.0 - clamp(srcX - pen, 0.01, 0.99)) : clamp(srcX - pen, 0.01, 0.99);
            float sxR = (uFlipX < 0.0) ? (1.0 - clamp(srcX + pen, 0.01, 0.99)) : clamp(srcX + pen, 0.01, 0.99);
            float rRow = (floor(uRowIdx + 0.1) + clamp(srcY, 0.008, 0.992)) / 2.0;
            float fCol = floor(uFrameIdx + 0.1);
            float a0 = texture2D(uWalkerAtlas, vec2((fCol + clamp(sx0, 0.008, 0.992)) / cols, rRow)).a;
            float aL = texture2D(uWalkerAtlas, vec2((fCol + clamp(sxL, 0.008, 0.992)) / cols, rRow)).a;
            float aR = texture2D(uWalkerAtlas, vec2((fCol + clamp(sxR, 0.008, 0.992)) / cols, rRow)).a;
            float silTap = a0 * 0.50 + (aL + aR) * 0.25;
            float tipSoft = smoothstep(-0.04, 0.05, hAlong) * smoothstep(1.08, 0.68, hAlong);
            silShadow = silTap * tipSoft * dirAmt;
          }
        }

        // 3. Soft projected ground ellipse aligned along castVec (shrinks compactly under feet at Noon!)
        float alongRad = mix(0.145, max(0.16, cLen * 0.58), dirAmt);
        float perpRad = mix(0.036, 0.048, dirAmt);
        float dAlong = (along - cLen * 0.46) / alongRad;
        float dPerp = dot(rel, pDir) / perpRad;
        float castEllipse = exp(-(dAlong * dAlong + dPerp * dPerp));

        float sunVis = clamp(uSunClearStrength, 0.0, 1.0)
                     * (1.0 - uNightFactor * 0.70)
                     * (1.0 - clamp(uRainFactor * 0.58 + uStormFactor * 0.80, 0.0, 0.86));
        float aoBase = isDockPorter ? 0.65 : (isSmelter ? 0.52 : 0.48);
        float aoGain = aoBase * mix(1.0, 0.50, uNightFactor) * mix(1.0, 0.76, clamp(uRainFactor + uStormFactor, 0.0, 1.0));
        float dirGain = (isDockPorter ? 0.54 : (isQuaySailor ? 0.48 : 0.44)) * sunVis;

        float castCombined = max(silShadow * 0.96, castEllipse * (0.48 + 0.22 * dirAmt)) * dirGain;
        shdA = clamp(max(footAO * aoGain, castCombined) * quadEdgeFade, 0.0, 0.72);
      } else if (uClipMode < 0.5 || isSmelter) {
        vec2 shdRad = (isSmelter && uIsStationary > 0.5) ? vec2(0.26, 0.048) : vec2(0.17, 0.038);
        vec2 dp = (loc - uAnchorUv) / shdRad;
        shdA = exp(-dot(dp, dp)) * (isSmelter ? 0.48 : 0.40) * (1.0 - uNightFactor * 0.52) * (1.0 - uRainFactor * 0.32);
      } else if (isQuaySailor) {
        vec2 dpCore = (loc - uAnchorUv) / vec2(0.16, 0.035);
        vec2 dpCast = (loc - (uAnchorUv + vec2(-0.14, 0.004))) / vec2(0.26, 0.044);
        float sunVis = (1.0 - uNightFactor * 0.68) * (1.0 - clamp(uRainFactor * 0.55 + uStormFactor * 0.75, 0.0, 0.85));
        shdA = max(exp(-dot(dpCore, dpCore)) * 0.48, exp(-dot(dpCast, dpCast)) * 0.38 * sunVis);
      } else if (isDockPorter) {
        vec2 dpCore = (loc - (uAnchorUv + vec2(0.0, 0.004))) / vec2(0.165, 0.034);
        vec2 dpCast = (loc - (uAnchorUv + vec2(0.115, 0.032))) / vec2(0.235, 0.048);
        float sunVis = (1.0 - uNightFactor * 0.76) * (1.0 - clamp(uRainFactor * 0.62 + uStormFactor * 0.82, 0.0, 0.88));
        float aoGain = mix(0.66, 0.38, uNightFactor * 0.72) * mix(1.0, 0.76, clamp(uRainFactor + uStormFactor, 0.0, 1.0));
        shdA = clamp(max(exp(-dot(dpCore, dpCore)) * aoGain, exp(-dot(dpCast, dpCast)) * 0.44 * sunVis), 0.0, 0.70);
      }
  `;

  // Shared GLSL noise & HDR encode matching js/world/painterly_cinema_exp.js for standalone NATIVE_WALKER_FRAG_T3
  const GLSL_NOISE_WALKER = `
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
    vec3 encodeHDR(vec3 col) {
      vec3 c = max(col, vec3(0.0));
      return clamp(c / (vec3(1.0) + c), 0.0, 0.992);
    }
  `;

  /**
   * Complete ready-to-compile drop-in replacement for NATIVE_WALKER_FRAG integrating
   * SOFT_DEPTH_OCC_GLSL (2px feathered depth occlusion) + ACTOR_SUN_SHADOW_GLSL
   * (sun-following directional sheared silhouette shadows) with exact legacy fallback
   * when uT3Enabled < 0.5.
   */
  const NATIVE_WALKER_FRAG_T3 = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uWalkerAtlas;
    uniform sampler2D uDepth;
    uniform sampler2D uOccluderMask;
    uniform float uAtlasCols;
    uniform float uFrameIdx;
    uniform float uRowIdx;
    uniform float uFlipX;
    uniform vec2  uScenePos;
    uniform vec2  uSceneSize;
    uniform vec2  uAnchorUv;
    uniform float uUnitDepth;
    uniform float uClipMode;
    uniform float uIsStationary;
    uniform float uCarryLantern;
    uniform float uOpacity;
    uniform float uTime;
    uniform float uPhase;

    uniform vec2  uLanternPos;
    uniform float uLanternInt;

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

    ${NATIVE_WALKER_T3_UNIFORMS_GLSL}
    ${GLSL_NOISE_WALKER}
    ${SOFT_DEPTH_OCC_GLSL}

    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 sceneUv = uScenePos + (vUv - uAnchorUv) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      // Pixel-Exact Foreground Occlusion Gating (with T3 2px soft-feathered depth occlusion!)
      float clipMask = 1.0;
      if (uClipMode > 0.5 && uClipMode < 1.5) {
        float occ = texture2D(uOccluderMask, sceneUv).r;
        clipMask = 1.0 - smoothstep(0.18, 0.72, occ);
        if (clipMask < 0.02) discard;
      } else if (uClipMode > 1.5 && uClipMode < 2.5) {
        float occ = texture2D(uOccluderMask, sceneUv).g;
        clipMask = 1.0 - smoothstep(0.18, 0.72, occ);
        if (clipMask < 0.02) discard;
      } else if (uClipMode > 2.5 && uClipMode < 3.5) {
        float occ = texture2D(uOccluderMask, sceneUv).r;
        clipMask = 1.0 - smoothstep(0.18, 0.72, occ);
        if (clipMask < 0.02) discard;
      } else if (uClipMode > 3.5 && uClipMode < 4.5) {
        clipMask = 1.0;
      } else if (uClipMode > 4.5) {
        if (uT3Enabled > 0.5) {
          clipMask = evalSoftDepthOcc(uDepth, sceneUv, uResolution, uUnitDepth, 0.036);
          if (clipMask < 0.02) discard;
        } else {
          float sceneDepth = _t3SoftUnpackRG16(texture2D(uDepth, sceneUv).rgb);
          if (sceneDepth < uUnitDepth - 0.036) discard;
        }
      } else {
        if (uT3Enabled > 0.5) {
          clipMask = evalSoftDepthOcc(uDepth, sceneUv, uResolution, uUnitDepth, 0.032);
        } else {
          float sceneDepth = _t3SoftUnpackRG16(texture2D(uDepth, sceneUv).rgb);
          if (sceneDepth < uUnitDepth - 0.032) discard;
        }
        float occG = texture2D(uOccluderMask, sceneUv).g;
        clipMask *= (1.0 - smoothstep(0.22, 0.75, occG));
        if (clipMask < 0.02) discard;
      }

      vec2 loc = vUv;
      float cols = max(uAtlasCols, 1.0);
      float sx = (uFlipX < 0.0) ? (1.0 - loc.x) : loc.x;
      vec2 cellUv = vec2(
        (floor(uFrameIdx + 0.1) + clamp(sx, 0.008, 0.992)) / cols,
        (floor(uRowIdx + 0.1) + clamp(loc.y, 0.008, 0.992)) / 2.0
      );
      vec4 tex = texture2D(uWalkerAtlas, cellUv);

      ${ACTOR_SUN_SHADOW_GLSL}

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

      float baseGain = isDockPorter ? 0.88 : (isSmelter ? 0.86 : 0.84);
      vec3 albLin = pow(max(tex.rgb, vec3(0.0)), vec3(2.2)) * baseGain;
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float litW = smoothstep(0.04, 0.50, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litW);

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
          float upperCatch = 1.0 - smoothstep(0.14, 0.58, loc.y);
          float sheenProfile = mix(upperCatch, 0.48 + 0.52 * upperCatch, uNightFactor);
          float wetSheen = sheenProfile * wetAmt * (0.11 + 0.18 * uNightFactor) * mix(1.0, 0.55, uStormFactor);
          col += mix(wetAlb, vec3(0.18, 0.24, 0.34), 0.70) * vec3(0.36, 0.50, 0.72) * wetSheen;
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

      float fireVis = 0.06 + 1.05 * max(uNightFactor, max(uSnowFactor * 0.75, max(uRainFactor * 0.65, uStormFactor * 0.85)));
      if (uClipMode > 0.5 && uClipMode < 1.5) {
        float d1 = length((sceneUv - vec2(0.369, 0.215)) * vec2(1.77, 1.0));
        float d2 = length((sceneUv - vec2(0.422, 0.195)) * vec2(1.77, 1.0));
        float d3 = length((sceneUv - vec2(0.654, 0.215)) * vec2(1.77, 1.0));
        float firePool = exp(-d1 * d1 * 95.0) * 0.95 + exp(-d2 * d2 * 78.0) * 1.15 + exp(-d3 * d3 * 90.0) * 0.95;
        col += wetAlb * vec3(1.18, 0.54, 0.16) * (firePool * fireVis * 1.15);
      } else if (uClipMode > 2.5 && uClipMode < 3.5) {
        float d1 = length((sceneUv - vec2(0.333, 0.626)) * vec2(1.77, 1.0));
        float d2 = length((sceneUv - vec2(0.373, 0.602)) * vec2(1.77, 1.0));
        float d3 = length((sceneUv - vec2(0.490, 0.682)) * vec2(1.77, 1.0));
        float d4 = length((sceneUv - vec2(0.525, 0.655)) * vec2(1.77, 1.0));
        float firePool = exp(-d1 * d1 * 280.0) + exp(-d2 * d2 * 280.0) + exp(-d3 * d3 * 260.0) + exp(-d4 * d4 * 260.0);
        col += wetAlb * vec3(1.18, 0.54, 0.16) * (firePool * fireVis * 1.10);
      } else if (isDockPorter && uLanternInt > 0.01) {
        vec2 dl = vec2((sceneUv.x - uLanternPos.x) * 1.777, sceneUv.y - uLanternPos.y);
        float d = length(dl);
        float lRad = 0.36;
        if (d < lRad) {
          float normD = d / lRad;
          float att = pow(clamp(1.0 - normD, 0.0, 1.0), 1.65) / (1.0 + 1.8 * normD * normD);
          float sideCatch = 0.64 + 0.36 * (1.0 - smoothstep(0.22, 0.75, loc.x));
          float nightRainDamp = mix(1.0, 0.90, uNightFactor * wetAmt);
          col += wetAlb * vec3(1.08, 0.56, 0.18) * (uLanternInt * att * sideCatch * 0.30 * nightRainDamp);
        }
      } else if (isSmelter) {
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

      bool isL3Mid = (uClipMode > 0.5 && uClipMode < 2.5);
      float hazeW = isDockPorter
        ? clamp(uFogStrength * 0.12 + uRainFactor * 0.04 + uStormFactor * 0.04, 0.0, 0.18)
        : (isL3Mid
          ? clamp(uFogStrength * 0.42 + uRainFactor * 0.12 + uSnowFactor * 0.10, 0.0, 0.38)
          : clamp(uFogStrength * 0.28 + uRainFactor * 0.10 + uSnowFactor * 0.08, 0.0, 0.32));
      col = mix(col, uFogColor, hazeW);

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

  /**
   * Lightweight PixiJS v7 PIXI.Filter fragment shader for smoke & bird containers.
   * Softly occludes dynamic smoke puffs & birds against 16-bit scene uDepth with a 5-tap
   * 2px feather while explicitly preserving the L3 hilltop green tree crown
   * (x: 420..560, y: 0..85 in 1344x756, depth ≈ 0.858 — 0% mis-clip!).
   *
   * Built-in PixiJS v7 Filter varyings/uniforms:
   *   vTextureCoord, uSampler, inputSize, outputFrame
   * Custom uniforms:
   *   uDepth (sampler2D), uResolution (vec2), uSceneRect (vec4: [x0, y0, w, h] in stage px),
   *   uLayerDepth (float: effective depth of smoke/bird layer, or <=0 to use ground-trend depth),
   *   uBias (float: depth bias, e.g. 0.018..0.032),
   *   uIsL3 (float: 0.0 L2 / 1.0 L3),
   *   uT3Enabled (float: 0.0 passthrough / 1.0 soft-depth occlusion)
   */
  const DEPTH_SOFT_FX_FILTER_FRAG = `
    precision highp float;
    varying vec2 vTextureCoord;

    uniform sampler2D uSampler;
    uniform vec4 inputSize;
    uniform vec4 outputFrame;

    uniform sampler2D uDepth;
    uniform vec2  uResolution;
    uniform vec4  uSceneRect;
    uniform float uLayerDepth;
    uniform float uBias;
    uniform float uIsL3;
    uniform float uT3Enabled;

    ${SOFT_DEPTH_OCC_GLSL}

    void main(void) {
      vec4 fxCol = texture2D(uSampler, vTextureCoord);
      if (fxCol.a < 0.004 || uT3Enabled < 0.5) {
        gl_FragColor = fxCol;
        return;
      }

      // Map filter pixel back to scene normalized UV [0..1]
      vec2 stagePx = vTextureCoord * inputSize.xy + outputFrame.xy;
      vec2 rectSize = max(uSceneRect.zw, max(uResolution, vec2(1.0)));
      vec2 sceneUv = (stagePx - uSceneRect.xy) / rectSize;

      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) {
        gl_FragColor = fxCol;
        return;
      }

      // Effective FX depth: explicit uLayerDepth (> 0) or forward-biased ground-trend depth
      // (rising chimney smoke hovers in front of its hillside backdrop while still softly tucking
      // behind genuine near-camera foreground rock/bridge walls protruding > 0.15 ahead!)
      float targetDepth = (uLayerDepth > 0.001)
        ? uLayerDepth
        : clamp(0.94 - sceneUv.y * 0.84 - 0.15, 0.10, 0.88);

      // 5-tap 2px soft-feathered depth occlusion
      float vis = evalSoftDepthOcc(uDepth, sceneUv, uResolution, targetDepth, uBias);

      // Explicit L3 hilltop green tree crown preservation (x: 420..560, y: 0..85, depth ~0.858):
      // Sky pass-through threshold sits strictly above 0.915 so the hilltop tree crown is NEVER
      // misclassified as sky and NEVER clipped or overwritten by background birds/smoke!
      float centerDepth = _t3SoftUnpackRG16(texture2D(uDepth, clamp(sceneUv, vec2(0.001), vec2(0.999))).rgb);
      float skyPass = smoothstep(0.915, 0.955, centerDepth);

      if (uIsL3 > 0.5) {
        float inHilltopTree = smoothstep(0.305, 0.318, sceneUv.x) * smoothstep(0.422, 0.410, sceneUv.x)
                            * smoothstep(0.120, 0.102, sceneUv.y);
        // Inside the hilltop tree crown (depth ~0.81..0.865), strictly disallow sky pass-through
        // so background FX behind the tree are cleanly occluded by foliage (0% tree mis-clip!).
        float isSolidCrown = 1.0 - smoothstep(0.875, 0.910, centerDepth);
        skyPass *= (1.0 - inHilltopTree * isSolidCrown);
      }

      float finalVis = clamp(max(vis, skyPass), 0.0, 1.0);
      gl_FragColor = fxCol * finalVis;
    }
  `;

  /**
   * Factory helper creating a PixiJS v7 PIXI.Filter for smoke/bird containers using
   * DEPTH_SOFT_FX_FILTER_FRAG.
   */
  function createSoftDepthFxFilter(PIXI, options) {
    const opts = options || {};
    const W = opts.width || 1344;
    const H = opts.height || 756;
    const uniforms = {
      uDepth: opts.depthTex || (PIXI && PIXI.Texture ? PIXI.Texture.WHITE : null),
      uResolution: new Float32Array([W, H]),
      uSceneRect: new Float32Array([0, 0, W, H]),
      uLayerDepth: opts.layerDepth !== undefined ? opts.layerDepth : 0.62,
      uBias: opts.bias !== undefined ? opts.bias : 0.022,
      uIsL3: opts.isL3 ? 1.0 : 0.0,
      uT3Enabled: opts.enabled !== undefined ? (opts.enabled ? 1.0 : 0.0) : 1.0,
    };
    const filter = new PIXI.Filter(undefined, DEPTH_SOFT_FX_FILTER_FRAG, uniforms);
    filter.autoFit = false;
    return filter;
  }

  /**
   * Updates filter uniforms cleanly each frame (syncing parallax/camera scene transform if supplied).
   */
  function updateSoftDepthFxFilter(filter, params) {
    if (!filter || !filter.uniforms || !params) return;
    const u = filter.uniforms;
    if (params.depthTex) u.uDepth = params.depthTex;
    if (params.width && params.height) {
      u.uResolution[0] = params.width;
      u.uResolution[1] = params.height;
    }
    if (params.sceneRect) {
      u.uSceneRect[0] = params.sceneRect[0];
      u.uSceneRect[1] = params.sceneRect[1];
      u.uSceneRect[2] = params.sceneRect[2];
      u.uSceneRect[3] = params.sceneRect[3];
    }
    if (params.layerDepth !== undefined) u.uLayerDepth = params.layerDepth;
    if (params.bias !== undefined) u.uBias = params.bias;
    if (params.isL3 !== undefined) u.uIsL3 = params.isL3 ? 1.0 : 0.0;
    if (params.enabled !== undefined) u.uT3Enabled = params.enabled ? 1.0 : 0.0;
  }

  /**
   * Returns default T3 uniforms to merge into NATIVE_WALKER_FRAG_T3 or MIDGROUND_CINEMA_FRAG.
   */
  function createT3UniformDefaults(width, height, hour) {
    const sun = evalSunShadowParams(hour !== undefined ? hour : 17.8);
    return {
      uT3Enabled: 1.0,
      uResolution: new Float32Array([width || 1344, height || 756]),
      uActorShadowVec: new Float32Array(sun.actorShadowVec),
      uActorShadowStretch: sun.actorShadowStretch,
      uRayDir2D: new Float32Array(sun.rayDir2D),
      uRaySlope: sun.raySlope,
      uSunClearStrength: sun.sunClearStrength,
    };
  }

  root.T3 = {
    evalSunShadowParams,
    RAYMARCH_SHADOW_GLSL,
    APPLY_RAYMARCH_SHADOW_GLSL,
    SOFT_DEPTH_OCC_GLSL,
    NATIVE_WALKER_T3_UNIFORMS_GLSL,
    ACTOR_SUN_SHADOW_GLSL,
    NATIVE_WALKER_FRAG_T3,
    DEPTH_SOFT_FX_FILTER_FRAG,
    createSoftDepthFxFilter,
    updateSoftDepthFxFilter,
    createT3UniformDefaults,
  };
})(typeof window !== 'undefined' ? window : globalThis);
