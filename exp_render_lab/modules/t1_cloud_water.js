/**
 * Starfire WebGL2 Render Lab — T1 Module
 * Volumetric L2 Cloud Shadows + L3 Water SDF (Beer-Lambert Absorption,
 * 0–10px Pulsating Shoreline/Pier/Piling Foam, Refracted Sun Caustics,
 * Restrained Reflections, and T4 Kuwahara-Ready Water FX-Only Pass).
 *
 * Strictly GLSL ES 1.00 (PixiJS v7 PIXI.Shader.from compatible).
 * Attaches to: window.StarfireRenderLabModules.T1
 *
 * Expected MIDGROUND_CINEMA_FRAG splice points:
 *   1. Uniform declarations: splice T1.UNIFORMS_GLSL alongside midground uniforms.
 *   2. L2 cloud shadows: splice T1.CLOUD_SHADOW_GLSL right where baseline cloud
 *      shadows live (guard baseline cloud shadow with `uT1Enabled < 0.5`).
 *   3. L3 water SDF: splice T1.L3_WATER_SDF_GLSL immediately after the baseline
 *      `if (wCov > 0.02) { ... baseLit = mix(...); }` water block.
 *   4. T4 dynamicFXRT pass: compile PIXI.Shader.from(BASE_VERT, T1.L3_WATER_FX_ONLY_FRAG, uniforms)
 *      and set `uT4SuppressWaterFx = 1.0` on MIDGROUND_CINEMA_FRAG when T4 is active.
 */
(function (global) {
  'use strict';

  const modules = (global.StarfireRenderLabModules = global.StarfireRenderLabModules || {});

  // =========================================================================
  // 0. EXTRA UNIFORMS FOR MIDGROUND_CINEMA_FRAG
  // =========================================================================
  const UNIFORMS_GLSL = `
    uniform sampler2D uWaterSdf;
    uniform sampler2D uL3OccMask;
    uniform float uT1Enabled;
    uniform float uT4SuppressWaterFx;
  `;

  // =========================================================================
  // 1. L2 VOLUMETRIC CLOUD SHADOWS (GLSL ES 1.00 snippet for MIDGROUND_CINEMA_FRAG)
  // =========================================================================
  const CLOUD_SHADOW_GLSL = `
      // --- T1: Volumetric 2-Layer Perspective-Foreshortened L2 Valley Cloud Shadows ---
      if (uT1Enabled > 0.5 && !isL3 && skyMask < 0.98) {
        float t1WeatherGate = clamp(1.0 - uRainFactor * 0.92 - uStormFactor * 0.98 - uSnowFactor * 0.85 - uRaidFactor * 0.72, 0.0, 1.0);
        float t1NightGate = 1.0 - smoothstep(0.58, 0.90, uNightFactor);
        // Strictly non-sky even when uUseCutout == 0.0 (depthNorm >= 0.86 horizon guard)
        float t1LandOnly = (1.0 - skyMask) * (1.0 - smoothstep(0.84, 0.92, depthNorm));
        float t1CloudAmp = smoothstep(0.06, 0.28, uCloudStrength) * t1WeatherGate * t1NightGate * t1LandOnly;
        if (t1CloudAmp > 0.005) {
          // Perspective foreshortening across valley depth: broad foreground wheat bands -> compressed far ridge bands
          float t1DepthClamped = clamp(depthNorm, 0.0, 1.0);
          float t1DepthPersp = mix(0.76, 1.95, t1DepthClamped);
          vec2 t1GroundUv = vec2(
            (vUv.x - 0.5) * (1.0 + t1DepthClamped * 0.58) + 0.5,
            vUv.y * t1DepthPersp + t1DepthClamped * 0.34
          );

          // Diagonal wind drift aligned with L2 valley wind & sun shafts (clearly sweeps across t0 -> t1 -> t2)
          float t1WindMul = clamp(0.90 + 0.30 * uWindBoost, 0.90, 1.70);
          vec2 t1Drift1 = vec2(-uTime * 0.145 * t1WindMul, -uTime * 0.056 * t1WindMul);
          vec2 t1Drift2 = vec2(-uTime * 0.215 * t1WindMul + 4.3, -uTime * 0.082 * t1WindMul + 1.9);

          // 2 layers of large-scale low-frequency FBM + sculptural cumulus front wave for unmistakable valley bands
          vec2 t1Uv1 = t1GroundUv * vec2(2.35, 1.55) + t1Drift1;
          float t1C1 = fbm2(t1Uv1);
          vec2 t1Uv2 = t1GroundUv * vec2(3.65, 2.35) + t1Drift2 + vec2(t1C1 * 0.42, -t1C1 * 0.26);
          float t1C2 = fbm2(t1Uv2);
          float t1Front = 0.5 + 0.5 * sin(t1Uv1.x * 2.45 + t1Uv1.y * 1.55 + (t1C1 - 0.5) * 5.2);
          float t1CloudField = clamp((t1C1 * 0.65 + t1C2 * 0.35) * 0.62 + t1Front * 0.38, 0.0, 1.0);

          // Distinct sweeping shadow bands vs warm sunlit valley gaps
          float t1ShadowBand = smoothstep(0.49, 0.67, t1CloudField);
          float t1SunGap = smoothstep(0.48, 0.29, t1CloudField);

          // Modulate by terrain normal (curNdl): sun-facing slopes carry full contrast; self-shadowed faces stay rich
          float t1SlopeMod = mix(0.62, 1.0, smoothstep(-0.32, 0.36, curNdl));
          float t1DuskMix = smoothstep(0.15, 0.55, uNightFactor);

          // Cool-tinted cloud shadow (-26% lum, preserves Monet cool shadow chromatic richness)
          vec3 t1CoolShadowMul = mix(vec3(0.66, 0.73, 0.85), vec3(0.64, 0.71, 0.87), t1DuskMix);
          // Subtle warm sunlit gap lift (+5% lum, preserves & lifts L2 dusk saturation and contrast >= 94%)
          vec3 t1WarmGapMul = mix(vec3(1.070, 1.048, 1.015), vec3(1.092, 1.048, 0.990), t1DuskMix);

          vec3 t1CloudMul = mix(vec3(1.0), t1CoolShadowMul, t1ShadowBand * t1SlopeMod * t1CloudAmp);
          t1CloudMul *= mix(vec3(1.0), t1WarmGapMul, t1SunGap * t1SlopeMod * t1CloudAmp);
          baseLit *= t1CloudMul;
        }
      }
  `;

  // =========================================================================
  // 2. L3 WATER SDF: BEER-LAMBERT + FOAM + CAUSTICS + RESTRAINED REFLECTIONS
  //    (GLSL ES 1.00 snippet for MIDGROUND_CINEMA_FRAG)
  // =========================================================================
  const L3_WATER_SDF_GLSL = `
      // --- T1: L3 Exact SDF Water (Beer-Lambert + 0-10px Foam + Refracted Caustics + Restrained Reflections) ---
      if (uT1Enabled > 0.5 && isL3 && (wCov > 0.02 || texture2D(uWaterSdf, vUv).b > 0.02)) {
        vec3 t1Sdf = texture2D(uWaterSdf, vUv).rgb;
        float t1DockBlock = texture2D(uL3OccMask, vUv).b;
        float t1WaterSafe = t1Sdf.b * (1.0 - smoothstep(0.05, 0.25, t1DockBlock));

        if (t1WaterSafe > 0.015) {
          float t1DistPx = t1Sdf.r * 24.0;
          float t1DeepNorm = t1Sdf.g;
          float t1DistFull = max(t1DistPx, t1DeepNorm * 120.0);

          // Flow direction from waterInfo.gb (with clean river-channel fallback where legacy mask had holes)
          vec2 t1RawFlow = waterInfo.gb * 2.0 - 1.0;
          float t1FlowLen = length(t1RawFlow);
          vec2 t1FlowDir = (t1FlowLen > 0.08 && wCov > 0.15) ? (t1RawFlow / t1FlowLen) : normalize(vec2(0.34, 0.94));
          float t1FlowSpd = clamp((wCov > 0.15) ? t1FlowLen : 0.62, 0.25, 1.0);

          // Detect elevated foreground wooden dock occluding distant water directly above its top deck / back bollards
          float t1DockBelowNear = texture2D(uL3OccMask, clamp(vUv + vec2(0.0, 5.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
          float t1DockBelowMid  = texture2D(uL3OccMask, clamp(vUv + vec2(0.0, 14.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
          float t1DockSideL = texture2D(uL3OccMask, clamp(vUv + vec2(-6.0 / uResolution.x, 4.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
          float t1DockSideR = texture2D(uL3OccMask, clamp(vUv + vec2( 6.0 / uResolution.x, 4.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
          // Elevated back-edge / back-bollard silhouette strictly above dock deck (y < 0.76)
          float t1AboveDockDeck = smoothstep(0.77, 0.71, vUv.y) * smoothstep(0.20, 0.60, max(max(t1DockBelowNear, t1DockBelowMid), max(t1DockSideL, t1DockSideR)));

          vec3 t1WaterCol = baseLit;
          float t1BaseLum = dot(baseLit, vec3(0.2126, 0.7152, 0.0722));
          float t1KeyLum = dot(uKeyTint, vec3(0.2126, 0.7152, 0.0722));
          float t1DayVis = 1.0 - smoothstep(0.56, 0.92, uNightFactor);
          float t1ClearEmerald = clamp(1.0 - uRainFactor * 0.55 - uStormFactor * 0.72 - uSnowFactor * 0.65 - uRaidFactor * 0.50, 0.20, 1.0);

          // (A) Beer-Lambert shallow-to-deep emerald absorption
          // Shallow (< 24px): luminous translucent jade-turquoise (zero halo on elevated dock back-edge or dark night shadows!)
          // River heart (deepNorm > 0.35): rich deep emerald transmittance — NEVER turns grey/white!
          float t1ShallowW = (1.0 - smoothstep(1.5, 24.0, t1DistPx)) * smoothstep(0.0, 1.5, t1DistPx) * (1.0 - t1AboveDockDeck);
          float t1DeepW = smoothstep(0.16, 0.88, t1DeepNorm);
          vec3 t1BeerTrans = exp(-vec3(0.58, 0.08, 0.19) * (t1DeepW * (0.45 + 0.55 * t1ClearEmerald)));
          t1WaterCol *= t1BeerTrans;

          // Translucent shallow jade-turquoise clarity strictly on sunlit waterlines
          float t1SunlitWater = smoothstep(0.025, 0.16, t1BaseLum);
          t1WaterCol *= mix(vec3(1.0), vec3(0.93, 1.15, 1.11), t1ShallowW * t1ClearEmerald * t1DayVis);
          t1WaterCol += vec3(0.010, 0.036, 0.032) * (t1ShallowW * t1SunlitWater * max(t1KeyLum, 0.15) * t1ClearEmerald * t1DayVis);

          // Deep river heart rich jewel-emerald transmittance (deepNorm > 0.35 -> NEVER grey/white!)
          float t1HeartW = smoothstep(0.35, 0.92, t1DeepNorm);
          vec3 t1EmeraldHeart = mix(vec3(0.010, 0.056, 0.048), vec3(0.004, 0.018, 0.028), uNightFactor) * max(t1KeyLum, 0.20);
          t1WaterCol = mix(t1WaterCol, max(t1WaterCol * vec3(0.84, 1.07, 0.97), t1EmeraldHeart), t1HeartW * 0.44 * t1ClearEmerald);

          // (B) Restrained dynamic reflections (vertical water-top trace + wave ripple + emerald tint + Fresnel 0.22..0.36)
          float t1EdgeY = vUv.y;
          float t1FoundEdge = 0.0;
          float t1HitDock = 0.0;
          float t1PrevY = vUv.y;
          float t1StepY = 0.026;
          for (int t1Step = 1; t1Step <= 16; t1Step++) {
            float t1ProbeY = vUv.y - float(t1Step) * t1StepY;
            if (t1ProbeY < 0.06) break;
            float t1ProbeDock = texture2D(uL3OccMask, vec2(vUv.x, t1ProbeY)).b;
            if (t1ProbeDock > 0.20) {
              t1HitDock = 1.0;
              break;
            }
            float t1ProbeW = texture2D(uWaterSdf, vec2(vUv.x, t1ProbeY)).b;
            if (t1ProbeW < 0.45) {
              // Binary refine water top edge to ~2px precision
              float t1Lo = t1ProbeY;
              float t1Hi = t1PrevY;
              for (int t1Bin = 0; t1Bin < 3; t1Bin++) {
                float t1Mid = 0.5 * (t1Lo + t1Hi);
                float t1MidW = texture2D(uWaterSdf, vec2(vUv.x, t1Mid)).b;
                if (t1MidW < 0.45) {
                  t1Lo = t1Mid;
                } else {
                  t1Hi = t1Mid;
                }
              }
              t1EdgeY = 0.5 * (t1Lo + t1Hi);
              t1FoundEdge = 1.0;
              break;
            }
            t1PrevY = t1ProbeY;
          }

          if (t1FoundEdge > 0.5 && t1HitDock < 0.5) {
            float t1Dy = max(0.0, vUv.y - t1EdgeY);
            float t1RipNoise = vnoise(vec2(vUv.x * aspect, vUv.y) * 32.0 - t1FlowDir * (uTime * 1.15));
            float t1WaveRip = sin(vUv.y * 195.0 - uTime * 3.1 + t1RipNoise * 9.5) * 0.65
                            + cos(vUv.x * 112.0 + vUv.y * 138.0 + uTime * 2.3) * 0.35;
            vec2 t1ReflUv = vec2(
              clamp(vUv.x + t1WaveRip * (0.0030 + t1Dy * 0.017), 0.002, 0.998),
              clamp(t1EdgeY - t1Dy * 0.86 + t1WaveRip * (0.0016 + t1Dy * 0.0065), 0.002, 0.998)
            );

            // Strictly reject water and wooden dock pixels in the reflection source
            float t1ReflIsWater = texture2D(uWaterSdf, t1ReflUv).b;
            float t1ReflIsDock = texture2D(uL3OccMask, t1ReflUv).b;
            float t1ReflValid = (1.0 - smoothstep(0.10, 0.35, t1ReflIsWater))
                              * (1.0 - smoothstep(0.05, 0.20, t1ReflIsDock));

            if (t1ReflValid > 0.02) {
              vec2 t1BlurOff = vec2(0.0, 2.2 / uResolution.y);
              vec3 t1ReflAlbSrgb = texture2D(uAlbedo, t1ReflUv).rgb * 0.60
                                 + texture2D(uAlbedo, clamp(t1ReflUv - t1BlurOff, vec2(0.002), vec2(0.998))).rgb * 0.20
                                 + texture2D(uAlbedo, clamp(t1ReflUv + t1BlurOff, vec2(0.002), vec2(0.998))).rgb * 0.20;
              vec3 t1ReflEmiSrgb = texture2D(uEmissive, t1ReflUv).rgb;

              vec3 t1ReflLin = pow(max(t1ReflAlbSrgb, vec3(0.0)), vec3(2.2));
              float t1ReflLum = dot(t1ReflLin, vec3(0.2126, 0.7152, 0.0722));
              vec3 t1ReflLit = t1ReflLin * mix(uShadowTint, uKeyTint, smoothstep(0.04, 0.48, t1ReflLum));
              t1ReflLit *= mix(vec3(1.0), vec3(0.52, 0.62, 0.76), uRainFactor * 0.75);
              t1ReflLit *= mix(vec3(1.0), vec3(0.28, 0.38, 0.58), uStormFactor * 0.85);
              t1ReflLit *= mix(vec3(1.0), vec3(0.56, 0.72, 0.96), uSnowFactor * 0.65);
              t1ReflLit *= mix(vec3(1.0), vec3(0.38, 0.30, 0.31), uRaidFactor * 0.80);

              vec3 t1ReflEmiLin = pow(max(t1ReflEmiSrgb, vec3(0.0)), vec3(2.2));
              float t1ReflFireVis = 0.28 + smoothstep(0.15, 0.85, max(uNightFactor, uStormFactor * 0.75 + uSnowFactor * 0.60)) * 1.95;
              t1ReflLit += t1ReflEmiLin * vec3(1.18, 0.60, 0.16) * t1ReflFireVis;

              // Emerald tint multiplication keeps river deep & jewel-toned
              vec3 t1ReflTinted = t1ReflLit * vec3(0.42, 0.68, 0.65);

              // Fresnel alpha STRICTLY clamped to 0.22..0.36 * waterSafe * vertical fade
              float t1Grazing = clamp((0.95 - vUv.y) / 0.58, 0.0, 1.0);
              float t1Fresnel = clamp(0.22 + 0.14 * pow(t1Grazing, 1.35), 0.22, 0.36);
              float t1VertFade = smoothstep(0.002, 0.018, t1Dy) * pow(clamp(1.0 - t1Dy / 0.38, 0.0, 1.0), 1.25);
              float t1ReflAlpha = t1Fresnel * t1WaterSafe * t1VertFade * t1ReflValid;

              t1WaterCol = mix(t1WaterCol, t1ReflTinted, t1ReflAlpha);
            }
          }

          // (C) Crisp 0-10px SDF Foam + Refracted Sun Caustics + Surface Glints
          // Suppressed here when uT4SuppressWaterFx > 0.5 (routed to dynamicFXRT via L3_WATER_FX_ONLY_FRAG!)
          float t1FxMix = 1.0 - clamp(uT4SuppressWaterFx, 0.0, 1.0);
          if (t1FxMix > 0.01) {
            // (C1) 0-10px pulsating painterly shoreline / bridge pier / wooden piling foam
            if (t1DistPx < 13.5) {
              vec2 t1Px = 1.5 / uResolution;
              float t1R_r = texture2D(uWaterSdf, clamp(vUv + vec2(t1Px.x, 0.0), vec2(0.0), vec2(1.0))).r;
              float t1R_l = texture2D(uWaterSdf, clamp(vUv - vec2(t1Px.x, 0.0), vec2(0.0), vec2(1.0))).r;
              float t1R_d = texture2D(uWaterSdf, clamp(vUv + vec2(0.0, t1Px.y), vec2(0.0), vec2(1.0))).r;
              float t1R_u = texture2D(uWaterSdf, clamp(vUv - vec2(0.0, t1Px.y), vec2(0.0), vec2(1.0))).r;
              vec2 t1SdfGrad = vec2(t1R_r - t1R_l, t1R_d - t1R_u);
              float t1GradLen = length(t1SdfGrad);
              vec2 t1ShoreNormal = (t1GradLen > 0.0005) ? (t1SdfGrad / t1GradLen) : vec2(0.0, 1.0);

              // Stronger foam on horizontal waterlines & submerged piling bases; suppress floating halo above back dock bollards & vertical pier air-edges
              float t1FlowImpact = clamp(0.72 - 0.32 * dot(t1ShoreNormal, t1FlowDir), 0.40, 1.15);
              float t1IsPilingZone = smoothstep(0.70, 0.78, vUv.y);
              float t1WaterlineOrient = mix(mix(0.28, 1.0, smoothstep(-0.10, 0.50, t1ShoreNormal.y)), 1.0, t1IsPilingZone);
              float t1ContactWeight = (1.0 - t1AboveDockDeck) * t1WaterlineOrient;

              // Horizontally stretched water-lap FBM brush breakup
              vec2 t1FoamCoord = vec2(vUv.x * aspect * 0.78, vUv.y * 1.85);
              float t1Brush1 = fbm2(t1FoamCoord * 42.0 - t1FlowDir * (uTime * 0.45) + t1ShoreNormal * 1.25);
              float t1Brush2 = fbm2(t1FoamCoord * 92.0 - t1FlowDir * (uTime * 0.72) + vec2(7.3, 4.1));
              float t1BrushBreakup = clamp(t1Brush1 * 0.58 + t1Brush2 * 0.42, 0.0, 1.0);

              float t1D = t1DistPx + (t1BrushBreakup - 0.5) * 3.2;
              // 0.5-4.5px crisp painterly shoreline / pier / piling contact collar
              float t1CollarPulse = 0.78 + 0.22 * sin(uTime * 2.25 + t1Brush1 * 6.2831);
              float t1ContactCollar = smoothstep(0.25, 1.05, t1DistPx) * smoothstep(4.5, 1.2, t1D)
                                    * smoothstep(0.32, 0.68, t1BrushBreakup) * t1CollarPulse;
              // 3.5-10.5px flow-driven pulsing wave lap
              float t1LapPhase = uTime * 2.05 - t1DistPx * 0.56 + t1Brush1 * 4.8 + dot(vec2(vUv.x * aspect, vUv.y), t1FlowDir) * 8.5;
              float t1LapWave = pow(0.5 + 0.5 * sin(t1LapPhase), 2.5);
              float t1LapBand = smoothstep(2.8, 5.2, t1DistPx) * smoothstep(10.5, 5.8, t1D)
                              * t1LapWave * smoothstep(0.36, 0.74, t1BrushBreakup);

              float t1FoamMask = clamp((t1ContactCollar * 0.95 + t1LapBand * 0.70) * t1FlowImpact * t1ContactWeight * (1.0 + uStormFactor * 0.25), 0.0, 1.0);

              vec3 t1FoamBase = mix(vec3(0.92, 0.99, 0.96), vec3(0.22, 0.36, 0.54), uNightFactor);
              t1FoamBase = mix(t1FoamBase, vec3(1.04, 0.86, 0.66), clamp(uRimStrength * clearRimGate * 1.15, 0.0, 0.68) * (1.0 - uNightFactor * 0.75));
              t1FoamBase = mix(t1FoamBase, vec3(0.60, 0.72, 0.84), clamp(uRainFactor * 0.65 + uStormFactor * 0.80 + uSnowFactor * 0.55, 0.0, 0.85));
              vec3 t1FoamCol = t1FoamBase * max(uKeyTint, vec3(0.30));
              t1FoamCol += vec3(0.45, 0.66, 1.15) * (uLightningFlash * 0.45);

              t1WaterCol = mix(t1WaterCol, t1FoamCol, t1FoamMask * mix(0.84, 0.46, uNightFactor) * t1FxMix);
            }

            // (C2) Daytime / dusk refracted underwater sun caustics (organic liquid-warped dual-layer Voronoi web, dist 2..56px)
            float t1CaustVis = (1.0 - smoothstep(0.54, 0.86, uNightFactor))
                             * clamp(1.0 - uStormFactor * 0.96 - uRainFactor * 0.82 - uSnowFactor * 0.72 - uRaidFactor * 0.65, 0.0, 1.0);
            float t1CaustDepthEnv = smoothstep(2.0, 9.0, t1DistFull) * smoothstep(58.0, 16.0, t1DistFull);
            float t1CaustSunGate = smoothstep(0.035, 0.19, t1BaseLum);
            if (t1CaustVis * t1CaustDepthEnv * t1CaustSunGate > 0.01) {
              float t1Persp = mix(1.45, 0.80, clamp((vUv.y - 0.36) / 0.62, 0.0, 1.0));
              vec2 t1CaustBase = vec2(vUv.x * aspect, vUv.y * 2.05) * (25.0 * t1Persp);
              float t1WobX = (fbm2(t1CaustBase * 0.24 - t1FlowDir * (uTime * 0.26)) - 0.5) * 1.15;
              float t1WobY = (fbm2(t1CaustBase * 0.24 - t1FlowDir * (uTime * 0.22) + vec2(9.4, 3.7)) - 0.5) * 1.15;
              vec2 t1Wob = vec2(t1WobX, t1WobY);

              // Layer 1: Voronoi ridge cellular caustic web advected along flowDir
              vec2 t1P1 = t1CaustBase - t1FlowDir * (uTime * 0.65) + t1Wob;
              vec2 t1N1 = floor(t1P1);
              vec2 t1F1 = fract(t1P1);
              float t1Md1A = 8.0;
              float t1Md2A = 8.0;
              for (int t1Cy1 = -1; t1Cy1 <= 1; t1Cy1++) {
                for (int t1Cx1 = -1; t1Cx1 <= 1; t1Cx1++) {
                  vec2 t1G1 = vec2(float(t1Cx1), float(t1Cy1));
                  vec2 t1Cell1 = t1N1 + t1G1;
                  float t1H1a = hash21(t1Cell1);
                  float t1H1b = hash21(t1Cell1 + vec2(37.2, 19.7));
                  vec2 t1O1 = 0.5 + 0.40 * sin(uTime * 1.10 + 6.2831 * vec2(t1H1a, t1H1b));
                  vec2 t1R1 = t1G1 + t1O1 - t1F1;
                  float t1D1 = dot(t1R1, t1R1);
                  if (t1D1 < t1Md1A) {
                    t1Md2A = t1Md1A;
                    t1Md1A = t1D1;
                  } else if (t1D1 < t1Md2A) {
                    t1Md2A = t1D1;
                  }
                }
              }
              float t1WebA = exp(-(sqrt(t1Md2A) - sqrt(t1Md1A)) * 8.2);

              // Layer 2: Rotated secondary cellular caustic web
              vec2 t1P2 = mat2(0.80, -0.60, 0.60, 0.80) * (t1CaustBase * 1.32) - t1FlowDir * (uTime * 0.48) + t1Wob * 0.85 + vec2(7.3, 11.9);
              vec2 t1N2 = floor(t1P2);
              vec2 t1F2 = fract(t1P2);
              float t1Md1B = 8.0;
              float t1Md2B = 8.0;
              for (int t1Cy2 = -1; t1Cy2 <= 1; t1Cy2++) {
                for (int t1Cx2 = -1; t1Cx2 <= 1; t1Cx2++) {
                  vec2 t1G2 = vec2(float(t1Cx2), float(t1Cy2));
                  vec2 t1Cell2 = t1N2 + t1G2;
                  float t1H2a = hash21(t1Cell2 + vec2(13.1, 5.4));
                  float t1H2b = hash21(t1Cell2 + vec2(41.9, 29.3));
                  vec2 t1O2 = 0.5 + 0.40 * cos(uTime * 1.30 + 6.2831 * vec2(t1H2a, t1H2b));
                  vec2 t1R2 = t1G2 + t1O2 - t1F2;
                  float t1D2 = dot(t1R2, t1R2);
                  if (t1D2 < t1Md1B) {
                    t1Md2B = t1Md1B;
                    t1Md1B = t1D2;
                  } else if (t1D2 < t1Md2B) {
                    t1Md2B = t1D2;
                  }
                }
              }
              float t1WebB = exp(-(sqrt(t1Md2B) - sqrt(t1Md1B)) * 9.0);

              float t1PatchMod = 0.45 + 0.55 * fbm2(vec2(vUv.x * aspect, vUv.y) * 9.0 - t1FlowDir * (uTime * 0.18));
              float t1CausticWeb = clamp((t1WebA * 0.45 + t1WebB * 0.35 + t1WebA * t1WebB * 1.15) * t1PatchMod, 0.0, 1.0);
              vec3 t1CaustTint = mix(vec3(0.38, 0.92, 0.82), vec3(1.00, 0.76, 0.38), clamp(uRimStrength * 1.45, 0.0, 0.72)) * max(uKeyTint, vec3(0.20));
              t1WaterCol += t1CaustTint * (t1CausticWeb * t1CaustDepthEnv * t1CaustSunGate * t1CaustVis * 0.155 * t1FxMix);
            }

            // (C3) Painterly horizontally-elongated water-ripple surface glints (never round polka dots!)
            vec2 t1GlintP = vec2(vUv.x * aspect * 22.0, vUv.y * 128.0);
            float t1G1 = vnoise(t1GlintP - vec2(t1FlowDir.x * 1.2, t1FlowDir.y * 2.2) * uTime);
            float t1G2 = vnoise(t1GlintP * vec2(1.45, 1.85) - vec2(t1FlowDir.x * 1.8, t1FlowDir.y * 3.1) * uTime + vec2(4.7, 9.1));
            float t1Glint = pow(clamp(t1G1 * t1G2, 0.0, 1.0), 6.2) * t1FlowSpd * (0.45 + 0.55 * t1SunlitWater);
            vec3 t1GlintCol = mix(vec3(1.00, 0.95, 0.80), vec3(0.45, 0.68, 0.96), uNightFactor);
            t1GlintCol = mix(t1GlintCol, vec3(1.00, 0.70, 0.34), clamp(uRimStrength * clearRimGate * 1.2, 0.0, 0.82) * (1.0 - uNightFactor));
            t1WaterCol += t1GlintCol * (t1Glint * mix(0.48, 0.20, uNightFactor) * (0.35 + 0.65 * clearRimGate) * t1FxMix);
          }

          baseLit = mix(baseLit, t1WaterCol, t1WaterSafe);
        }
      }
  `;

  // =========================================================================
  // 3. STANDALONE WATER FX-ONLY FRAGMENT SHADER FOR T4 KUWAHARA dynamicFXRT
  //    (Compatible with BASE_VERT; outputs premultiplied Reinhard HDR RGBA
  //     strictly masked by waterSafe so static stone/wood/dock stay untouched!)
  // =========================================================================
  const L3_WATER_FX_ONLY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uWaterSdf;
    uniform sampler2D uL3OccMask;
    uniform sampler2D uWaterMask;
    uniform vec2  uResolution;
    uniform float uTime;
    uniform float uT1Enabled;
    uniform vec3  uKeyTint;
    uniform float uRimStrength;
    uniform float uNightFactor;
    uniform float uRainFactor;
    uniform float uStormFactor;
    uniform float uSnowFactor;
    uniform float uRaidFactor;
    uniform float uLightningFlash;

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

    float evalVoronoiCaustic(vec2 p, float t, vec2 seedOff, float sharpness) {
      vec2 n = floor(p);
      vec2 f = fract(p);
      float md1 = 8.0;
      float md2 = 8.0;
      for (int cy = -1; cy <= 1; cy++) {
        for (int cx = -1; cx <= 1; cx++) {
          vec2 g = vec2(float(cx), float(cy));
          vec2 cell = n + g;
          float ha = hash21(cell + seedOff);
          float hb = hash21(cell + seedOff + vec2(37.2, 19.7));
          vec2 o = 0.5 + 0.40 * sin(t + 6.2831 * vec2(ha, hb));
          vec2 r = g + o - f;
          float d = dot(r, r);
          if (d < md1) {
            md2 = md1;
            md1 = d;
          } else if (d < md2) {
            md2 = d;
          }
        }
      }
      return exp(-(sqrt(md2) - sqrt(md1)) * sharpness);
    }

    void main(void) {
      if (uT1Enabled < 0.5) discard;

      vec3 sdf = texture2D(uWaterSdf, vUv).rgb;
      float dockBlock = texture2D(uL3OccMask, vUv).b;
      float waterSafe = sdf.b * (1.0 - smoothstep(0.05, 0.25, dockBlock));
      if (waterSafe < 0.015) discard;

      float aspect = uResolution.x / max(uResolution.y, 1.0);
      float distPx = sdf.r * 24.0;
      float deepNorm = sdf.g;
      float distFull = max(distPx, deepNorm * 120.0);

      vec3 waterInfo = texture2D(uWaterMask, vUv).rgb;
      float wCov = waterInfo.r;
      vec2 rawFlow = waterInfo.gb * 2.0 - 1.0;
      float flowLen = length(rawFlow);
      vec2 flowDir = (flowLen > 0.08 && wCov > 0.15) ? (rawFlow / flowLen) : normalize(vec2(0.34, 0.94));
      float flowSpd = clamp((wCov > 0.15) ? flowLen : 0.62, 0.25, 1.0);

      float clearRimGate = clamp(1.0 - uRainFactor * 0.92 - uStormFactor * 0.98 - uRaidFactor * 0.85, 0.0, 1.0);

      float dockBelowNear = texture2D(uL3OccMask, clamp(vUv + vec2(0.0, 5.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
      float dockBelowMid  = texture2D(uL3OccMask, clamp(vUv + vec2(0.0, 14.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
      float dockSideL = texture2D(uL3OccMask, clamp(vUv + vec2(-6.0 / uResolution.x, 4.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
      float dockSideR = texture2D(uL3OccMask, clamp(vUv + vec2( 6.0 / uResolution.x, 4.0 / uResolution.y), vec2(0.0), vec2(1.0))).b;
      float aboveDockDeck = smoothstep(0.77, 0.71, vUv.y) * smoothstep(0.20, 0.60, max(max(dockBelowNear, dockBelowMid), max(dockSideL, dockSideR)));

      // 1. 0-10px Pulsating Painterly Shoreline / Bridge Pier / Wooden Piling Foam
      float foamAlpha = 0.0;
      vec3 foamCol = vec3(0.0);
      if (distPx < 13.5) {
        vec2 px = 1.5 / uResolution;
        float rR = texture2D(uWaterSdf, clamp(vUv + vec2(px.x, 0.0), vec2(0.0), vec2(1.0))).r;
        float rL = texture2D(uWaterSdf, clamp(vUv - vec2(px.x, 0.0), vec2(0.0), vec2(1.0))).r;
        float rD = texture2D(uWaterSdf, clamp(vUv + vec2(0.0, px.y), vec2(0.0), vec2(1.0))).r;
        float rU = texture2D(uWaterSdf, clamp(vUv - vec2(0.0, px.y), vec2(0.0), vec2(1.0))).r;
        vec2 sdfGrad = vec2(rR - rL, rD - rU);
        float gradLen = length(sdfGrad);
        vec2 shoreNormal = (gradLen > 0.0005) ? (sdfGrad / gradLen) : vec2(0.0, 1.0);

        float flowImpact = clamp(0.72 - 0.32 * dot(shoreNormal, flowDir), 0.40, 1.15);
        float isPilingZone = smoothstep(0.70, 0.78, vUv.y);
        float waterlineOrient = mix(mix(0.28, 1.0, smoothstep(-0.10, 0.50, shoreNormal.y)), 1.0, isPilingZone);
        float contactWeight = (1.0 - aboveDockDeck) * waterlineOrient;

        vec2 foamCoord = vec2(vUv.x * aspect * 0.78, vUv.y * 1.85);
        float brush1 = fbm2(foamCoord * 42.0 - flowDir * (uTime * 0.45) + shoreNormal * 1.25);
        float brush2 = fbm2(foamCoord * 92.0 - flowDir * (uTime * 0.72) + vec2(7.3, 4.1));
        float brushBreakup = clamp(brush1 * 0.58 + brush2 * 0.42, 0.0, 1.0);

        float dMod = distPx + (brushBreakup - 0.5) * 3.2;
        float collarPulse = 0.78 + 0.22 * sin(uTime * 2.25 + brush1 * 6.2831);
        float contactCollar = smoothstep(0.25, 1.05, distPx) * smoothstep(4.5, 1.2, dMod)
                            * smoothstep(0.32, 0.68, brushBreakup) * collarPulse;

        float lapPhase = uTime * 2.05 - distPx * 0.56 + brush1 * 4.8 + dot(vec2(vUv.x * aspect, vUv.y), flowDir) * 8.5;
        float lapWave = pow(0.5 + 0.5 * sin(lapPhase), 2.5);
        float lapBand = smoothstep(2.8, 5.2, distPx) * smoothstep(10.5, 5.8, dMod)
                      * lapWave * smoothstep(0.36, 0.74, brushBreakup);

        float foamMask = clamp((contactCollar * 0.95 + lapBand * 0.70) * flowImpact * contactWeight * (1.0 + uStormFactor * 0.25), 0.0, 1.0);
        foamAlpha = foamMask * mix(0.84, 0.46, uNightFactor);

        vec3 foamBase = mix(vec3(0.92, 0.99, 0.96), vec3(0.22, 0.36, 0.54), uNightFactor);
        foamBase = mix(foamBase, vec3(1.04, 0.86, 0.66), clamp(uRimStrength * clearRimGate * 1.15, 0.0, 0.68) * (1.0 - uNightFactor * 0.75));
        foamBase = mix(foamBase, vec3(0.60, 0.72, 0.84), clamp(uRainFactor * 0.65 + uStormFactor * 0.80 + uSnowFactor * 0.55, 0.0, 0.85));
        foamCol = foamBase * max(uKeyTint, vec3(0.30)) + vec3(0.45, 0.66, 1.15) * (uLightningFlash * 0.45);
      }

      // 2. Daytime / Dusk Refracted Underwater Sun Caustics (organic liquid-warped dual-layer Voronoi web, 2..56px)
      float caustVis = (1.0 - smoothstep(0.54, 0.86, uNightFactor))
                     * clamp(1.0 - uStormFactor * 0.96 - uRainFactor * 0.82 - uSnowFactor * 0.72 - uRaidFactor * 0.65, 0.0, 1.0);
      float caustDepthEnv = smoothstep(2.0, 9.0, distFull) * smoothstep(58.0, 16.0, distFull);
      float caustAlpha = 0.0;
      vec3 caustCol = vec3(0.0);
      if (caustVis * caustDepthEnv > 0.01) {
        float persp = mix(1.45, 0.80, clamp((vUv.y - 0.36) / 0.62, 0.0, 1.0));
        vec2 caustBase = vec2(vUv.x * aspect, vUv.y * 2.05) * (25.0 * persp);
        float wobX = (fbm2(caustBase * 0.24 - flowDir * (uTime * 0.26)) - 0.5) * 1.15;
        float wobY = (fbm2(caustBase * 0.24 - flowDir * (uTime * 0.22) + vec2(9.4, 3.7)) - 0.5) * 1.15;
        vec2 wob = vec2(wobX, wobY);

        vec2 p1 = caustBase - flowDir * (uTime * 0.65) + wob;
        float webA = evalVoronoiCaustic(p1, uTime * 1.10, vec2(0.0, 0.0), 8.2);

        vec2 p2 = mat2(0.80, -0.60, 0.60, 0.80) * (caustBase * 1.32) - flowDir * (uTime * 0.48) + wob * 0.85 + vec2(7.3, 11.9);
        float webB = evalVoronoiCaustic(p2, uTime * 1.30 + 1.57, vec2(13.1, 5.4), 9.0);

        float patchMod = 0.45 + 0.55 * fbm2(vec2(vUv.x * aspect, vUv.y) * 9.0 - flowDir * (uTime * 0.18));
        float causticWeb = clamp((webA * 0.45 + webB * 0.35 + webA * webB * 1.15) * patchMod, 0.0, 1.0);
        caustAlpha = causticWeb * caustDepthEnv * caustVis * 0.30;
        caustCol = mix(vec3(0.38, 0.92, 0.82), vec3(1.00, 0.76, 0.38), clamp(uRimStrength * 1.45, 0.0, 0.72)) * max(uKeyTint, vec3(0.22));
      }

      // 3. Horizontally-elongated Painterly Water-Ripple Glints
      vec2 glintP = vec2(vUv.x * aspect * 22.0, vUv.y * 128.0);
      float g1 = vnoise(glintP - vec2(flowDir.x * 1.2, flowDir.y * 2.2) * uTime);
      float g2 = vnoise(glintP * vec2(1.45, 1.85) - vec2(flowDir.x * 1.8, flowDir.y * 3.1) * uTime + vec2(4.7, 9.1));
      float glint = pow(clamp(g1 * g2, 0.0, 1.0), 6.2) * flowSpd;
      float glintAlpha = glint * mix(0.46, 0.20, uNightFactor) * (0.35 + 0.65 * clearRimGate);
      vec3 glintCol = mix(vec3(1.00, 0.95, 0.80), vec3(0.45, 0.68, 0.96), uNightFactor);
      glintCol = mix(glintCol, vec3(1.00, 0.70, 0.34), clamp(uRimStrength * clearRimGate * 1.2, 0.0, 0.82) * (1.0 - uNightFactor));

      float rawAlpha = foamAlpha + caustAlpha + glintAlpha;
      float outAlpha = clamp(rawAlpha * waterSafe, 0.0, 0.92);
      if (outAlpha < 0.005) discard;

      vec3 outCol = (foamCol * foamAlpha + caustCol * caustAlpha + glintCol * glintAlpha) / max(rawAlpha, 0.001);
      gl_FragColor = vec4(encodeHDR(outCol) * outAlpha, outAlpha);
    }
  `;

  function createWaterFxUniforms(opts) {
    const o = opts || {};
    return {
      uWaterSdf: o.uWaterSdf || null,
      uL3OccMask: o.uL3OccMask || null,
      uWaterMask: o.uWaterMask || null,
      uResolution: o.uResolution || new Float32Array([1344, 756]),
      uTime: typeof o.uTime === 'number' ? o.uTime : 0.0,
      uT1Enabled: typeof o.uT1Enabled === 'number' ? o.uT1Enabled : 1.0,
      uKeyTint: o.uKeyTint || new Float32Array([1.04, 1.04, 1.05]),
      uRimStrength: typeof o.uRimStrength === 'number' ? o.uRimStrength : 0.08,
      uNightFactor: typeof o.uNightFactor === 'number' ? o.uNightFactor : 0.0,
      uRainFactor: typeof o.uRainFactor === 'number' ? o.uRainFactor : 0.0,
      uStormFactor: typeof o.uStormFactor === 'number' ? o.uStormFactor : 0.0,
      uSnowFactor: typeof o.uSnowFactor === 'number' ? o.uSnowFactor : 0.0,
      uRaidFactor: typeof o.uRaidFactor === 'number' ? o.uRaidFactor : 0.0,
      uLightningFlash: typeof o.uLightningFlash === 'number' ? o.uLightningFlash : 0.0,
    };
  }

  modules.T1 = {
    UNIFORMS_GLSL,
    CLOUD_SHADOW_GLSL,
    L3_WATER_SDF_GLSL,
    L3_WATER_FX_ONLY_FRAG,
    SDF_ASSET_PATH: 'exp_render_lab/assets/l3_water_sdf.webp',
    SDF_META_PATH: 'exp_render_lab/assets/l3_water_sdf_meta.json',
    createWaterFxUniforms,
  };
})(typeof window !== 'undefined' ? window : globalThis);
