/**
 * Starfire (《星火》) — Style E Painterly 2.5D Regional Unlock Engine
 * ==================================================================
 * Modular PixiJS v7.4.2 WebGL2/WebGL1 engine for zero-3D painterly dioramas:
 *   - Dynamic per-zone G-Buffer compositing (Albedo + RG16 Depth + Normal +
 *     Emissive + WaterMask) -> 0% ghost lights & 0% ghost shadows on unbuilt land
 *   - 1.2s Golden Starfire dust + feathered reveal animation in ANY build order
 *   - Painterly-aware real-time Dawn / Noon / Golden Dusk / Deep Night relighting
 *   - Restrained 2.5D depth micro-parallax + drag pan + cursor wheel zoom (0.85x-2.4x)
 *   - Zone-activated living FX: depth-occluded merchant galleys passing under stone
 *     arch bridge, soft translucent smelter chimney smoke, water ripples & cloud shadows
 *   - Zero-spoiler pixel-accurate hotspots (ONLY unlocked zones respond on hover)
 */
(function (global) {
  'use strict';

  // =========================================================================
  // 1. SHARED VERTEX SHADER & GLSL HELPERS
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
  `;

  // =========================================================================
  // 2. DYNAMIC G-BUFFER ZONE COMPOSITOR SHADERS (0% GHOST LIGHTS / SHADOWS)
  // =========================================================================

  // Shared reveal mask helper: organic center-out feathered wave with painterly noise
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
      // Radial expansion biased slightly upward from foundation + painterly fbm noise
      vec2 rel = (localUv - vec2(0.5, 0.58)) * vec2(1.15, 1.05);
      float dist = length(rel);
      float n = fbm2(localUv * 6.5 + vec2(seed * 7.3, seed * 3.1));
      float field = dist * 0.78 + n * 0.28;
      float front = progress * 1.38 - 0.14;
      float m = smoothstep(front + 0.16, front - 0.14, field);
      // Golden Starfire luminous edge band strictly during 0 < progress < 1
      float band = exp(-pow((field - front) / 0.085, 2.0)) * sin(progress * 3.14159265);
      edgeBand = clamp(band, 0.0, 1.0);
      return m;
    }
  `;

  // Composites zone Albedo, Normal, Emissive, or Water onto a full-scene RT via ping-pong
  const CHANNEL_COMP_FRAG = `
    precision highp float;
    varying vec2 vUv;
    uniform sampler2D uPrevTex;
    uniform sampler2D uZoneTex;
    uniform vec4  uZoneRect;    // xy = top-left UV, zw = size UV
    uniform float uProgress;
    uniform float uSeed;
    uniform int   uMode;        // 0=Albedo, 1=Normal, 2=Emissive, 3=Water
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
        // Albedo + delicate antique-gold reveal dust shimmer along advancing boundary
        vec3 col = mix(prev.rgb, zt.rgb, a);
        col += vec3(0.88, 0.66, 0.28) * (edgeBand * zt.a * 0.22);
        gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
      } else if (uMode == 1) {
        // Normal: smooth vector blend & re-normalize
        vec3 nPrev = prev.rgb * 2.0 - 1.0;
        vec3 nZone = zt.rgb * 2.0 - 1.0;
        vec3 nOut = normalize(mix(nPrev, nZone, a));
        gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
      } else if (uMode == 2) {
        // Emissive: strictly weighted by reveal alpha + delicate warm dust glint
        vec3 emi = mix(prev.rgb, zt.rgb, a);
        emi += vec3(0.95, 0.65, 0.22) * (edgeBand * zt.a * 0.18);
        gl_FragColor = vec4(clamp(emi, 0.0, 1.0), 1.0);
      } else {
        // Water mask replacement (bridge masonry suppresses water ripples; sculpted basin animates)
        float wBlend = smoothstep(0.18, 0.52, a);
        vec3 wOut = mix(prev.rgb, zt.rgb, wBlend);
        gl_FragColor = vec4(wOut, 1.0);
      }
    }
  `;

  // Lossless RG16 Depth Compositor (NEVER linearly blends RG16 bytes!)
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
      // Crisp float-space depth cut: keeps bridge arch & building silhouettes razor-sharp!
      float dPrev = unpackRG16(prev.rgb);
      float dZone = unpackRG16(zd.rgb);
      float dOut = (effA > 0.34) ? dZone : dPrev;
      vec2 rg = packRG16(dOut);
      gl_FragColor = vec4(rg, 0.0, 1.0);
    }
  `;

  // =========================================================================
  // 3. PAINTERLY-FRIENDLY REAL-TIME DAY/NIGHT + LIVING WATER SHADER
  // =========================================================================
  const PAINTERLY_LIT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uAlbedo;
    uniform sampler2D uDepth;
    uniform sampler2D uNormal;
    uniform sampler2D uEmissive;
    uniform sampler2D uWaterMask;
    uniform sampler2D uHoverMask;

    uniform vec2  uResolution;
    uniform float uTime;
    uniform int   uDebugView;     // 0=Final, 1=Albedo, 2=Depth, 3=Normal, 4=Emissive, 5=Water

    // Time-of-Day Painterly Atmosphere Uniforms
    uniform vec3  uSunRefDir;     // Painting's baked daylight sun direction
    uniform vec3  uSunDir;        // Live sun/moon direction
    uniform vec3  uKeyTint;       // Overall painterly key color multiplier
    uniform vec3  uShadowTint;    // Deep valley shadow color bias
    uniform vec3  uRimColor;      // Directional raking highlight color (dawn rose / dusk molten gold / night silver)
    uniform float uRimStrength;   // Strength of normal-guided raking relighting
    uniform vec3  uFogColor;      // Atmospheric perspective haze color
    uniform float uFogStrength;   // Haze intensity toward distant mountains
    uniform float uNightFactor;   // 0=Day, 0.5=Dusk, 1=Deep Night
    uniform float uCloudStrength; // Gentle drifting cloud shadows

    // Zone-Owned Dynamic Point Lights (STRICTLY ONLY unlocked zones!)
    uniform int   uLightCount;
    uniform vec4  uLightPosRad[16];  // xy=uv, z=radius, w=kind (0=window,1=brazier,2=forge)
    uniform vec4  uLightColInt[16];  // rgb=color, w=intensity

    // Zero-Spoiler Hover Highlight (ONLY active when hovering an UNLOCKED zone!)
    uniform float uHoverActive;
    uniform vec4  uHoverRect;
    uniform float uHoverPulse;

    ${GLSL_NOISE}

    void main(void) {
      vec3 albSrgb = texture2D(uAlbedo, vUv).rgb;
      float depthNorm = unpackRG16(texture2D(uDepth, vUv).rgb);
      vec3 nRaw = texture2D(uNormal, vUv).rgb;
      vec3 N = normalize(nRaw * 2.0 - 1.0);
      vec3 emiSrgb = texture2D(uEmissive, vUv).rgb;
      vec3 waterInfo = texture2D(uWaterMask, vUv).rgb;

      if (uDebugView == 1) { gl_FragColor = vec4(albSrgb, 1.0); return; }
      if (uDebugView == 2) {
        float inv = clamp(1.0 - depthNorm, 0.0, 1.0);
        vec3 ramp = mix(vec3(0.06, 0.05, 0.22), vec3(0.75, 0.22, 0.45), smoothstep(0.0, 0.55, inv));
        ramp = mix(ramp, vec3(0.99, 0.90, 0.54), smoothstep(0.50, 1.0, inv));
        gl_FragColor = vec4(ramp, 1.0);
        return;
      }
      if (uDebugView == 3) { gl_FragColor = vec4(nRaw, 1.0); return; }
      if (uDebugView == 4) { gl_FragColor = vec4(emiSrgb, 1.0); return; }
      if (uDebugView == 5) {
        vec3 wc = mix(albSrgb * 0.3, vec3(0.05, 0.85, 0.95), waterInfo.r);
        gl_FragColor = vec4(wc, 1.0);
        return;
      }

      // Linearize painterly pigment color
      vec3 albLin = pow(max(albSrgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float skyMask = smoothstep(0.90, 0.985, depthNorm);

      // 1. Painterly-Friendly Time-of-Day Color Grading & Directional Normal Relighting
      // Preserve thick impasto oil brushwork while shifting atmosphere cleanly!
      float refNdl = dot(N, normalize(uSunRefDir));
      float curNdl = dot(N, normalize(uSunDir));
      float relightDelta = clamp((curNdl - refNdl) * 0.85, -0.24, 0.34);

      // Smooth shadow/highlight painterly split (never crushes oil brushstrokes into flat grey!)
      float litWeight = smoothstep(0.04, 0.48, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litWeight);

      // Sky gently shifts with time of day (deep cobalt starry dusk/night sky, rose-gold dawn, golden sunset)
      vec3 skyTint = mix(uKeyTint * 0.92, uFogColor * 1.25, 0.52);
      vec3 baseLit = albLin * mix(gradeTint, skyTint, skyMask);

      // Normal-guided raking rim highlights (molten gold at sunset, rose at dawn, cool moonlight at night)
      float rimCatch = max(curNdl, 0.0) * (0.55 + 0.45 * litWeight) * (1.0 - skyMask);
      baseLit += albLin * uRimColor * (rimCatch * uRimStrength);
      // Subtle relief shading modulation from normal delta
      baseLit *= (1.0 + relightDelta * mix(0.28, 0.42, uNightFactor) * (1.0 - skyMask));

      // 2. Always-On Slow Drifting Valley Cloud Shadows (day & dawn/dusk)
      if (uCloudStrength > 0.01 && skyMask < 0.95) {
        vec2 cloudUv = vUv * vec2(3.8, 2.5) + vec2(uTime * 0.015, -uTime * 0.007);
        float c1 = fbm2(cloudUv);
        float c2 = fbm2(cloudUv * 1.65 - vec2(uTime * 0.009, uTime * 0.005));
        float cloudShadow = smoothstep(0.46, 0.80, c1 * 0.65 + c2 * 0.35);
        float cMod = 1.0 - cloudShadow * 0.24 * uCloudStrength * (1.0 - skyMask);
        baseLit *= cMod;
      }

      // 3. Always-On Living Painterly River Water (ripples, sky glint, warm firelight reflections!)
      float wCov = waterInfo.r;
      float wDepth = waterInfo.g;
      float wFoam = waterInfo.b;
      vec3 waterFireRefl = vec3(0.0);

      if (wCov > 0.02) {
        // Gentle downstream flow ripples respecting the oil-painted riverbed!
        vec2 flow = vec2(-0.82, 0.55);
        vec2 wp1 = vUv * vec2(34.0, 26.0) - flow * (uTime * 0.34);
        vec2 wp2 = vUv * vec2(68.0, 52.0) - flow * (uTime * 0.62) + vec2(5.2, 11.4);
        float h1 = fbm2(wp1);
        float h2 = fbm2(wp2);
        float h1x = fbm2(wp1 + vec2(0.14, 0.0));
        float h1y = fbm2(wp1 + vec2(0.0, 0.14));
        vec2 wGrad = vec2(h1x - h1, h1y - h1) * 3.2;
        vec3 Nw = normalize(vec3(-wGrad.x, -wGrad.y, 1.0));

        // Subtle painterly refraction sample of neighboring river brushstrokes
        vec2 refrUv = clamp(vUv + wGrad * (0.0022 * (0.35 + wDepth)), vec2(0.002), vec2(0.998));
        float refrIsW = texture2D(uWaterMask, refrUv).r;
        vec3 refrAlb = pow(max(texture2D(uAlbedo, mix(vUv, refrUv, refrIsW)).rgb, vec3(0.0)), vec3(2.2));
        vec3 waterCol = mix(baseLit, refrAlb * gradeTint, 0.55);

        // Soft sky / dusk / moonlight sheen + crisp wave-crest sparkles
        vec3 V = vec3(0.0, -0.45, 0.89);
        vec3 H = normalize(V + normalize(vec3(uSunDir.x * 0.7, -abs(uSunDir.y) * 0.6, max(uSunDir.z, 0.25))));
        float crest = smoothstep(0.54, 0.84, h2) * smoothstep(0.42, 0.78, h1);
        float spark = pow(max(dot(Nw, H), 0.0), 42.0) * crest;
        float sheen = pow(max(dot(Nw, H), 0.0), 10.0) * 0.14;

        vec3 sparkTint = mix(vec3(1.0, 0.94, 0.76), vec3(0.58, 0.76, 1.0), uNightFactor);
        sparkTint = mix(sparkTint, vec3(1.0, 0.62, 0.25), clamp(uRimStrength * 1.1, 0.0, 0.85) * (1.0 - uNightFactor));
        waterCol += sparkTint * (spark * mix(0.65, 0.38, uNightFactor) + sheen * (0.4 + 0.6 * wDepth));

        // Gentle moving shoreline ripple foam
        float foamWave = smoothstep(0.45, 0.86, wFoam + 0.15 * sin(uTime * 2.0 + h1 * 9.0));
        waterCol = mix(waterCol, mix(uKeyTint, uFogColor, 0.5) * 0.55, foamWave * 0.16 * (1.0 - uNightFactor * 0.6));

        // Narrow, ripple-broken vertical firelight shimmer streaks on water (ZERO milky blobs!)
        for (int i = 0; i < 16; i++) {
          if (i >= uLightCount) break;
          vec2 lp = uLightPosRad[i].xy;
          float lint = uLightColInt[i].w;
          if (lint <= 0.01 || lp.y < 0.46) continue;
          float dy = vUv.y - lp.y;
          if (dy > 0.005 && dy < 0.165) {
            float xSpread = 0.008 + dy * 0.11;
            float dx = abs(vUv.x - lp.x) / xSpread;
            if (dx < 2.2) {
              float horizEnv = exp(-dx * dx * 1.45);
              float vertEnv = smoothstep(0.005, 0.022, dy) * pow(clamp(1.0 - dy / 0.165, 0.0, 1.0), 1.65);
              // Crisp horizontal wave-broken shimmer glints (no solid milky base)
              float wave = 0.5 + 0.5 * sin(vUv.y * 235.0 - uTime * 4.0 + h1 * 11.0 + h2 * 6.0);
              float glint = pow(wave, 3.2);
              vec3 lcol = uLightColInt[i].rgb * vec3(1.05, 0.68, 0.28);
              waterFireRefl += lcol * (lint * horizEnv * vertEnv * glint * 1.15);
            }
          }
        }
        waterCol += waterFireRefl;
        baseLit = mix(baseLit, waterCol, smoothstep(0.06, 0.62, wCov));
      }

      // 4. Depth-Gated 2.5D Zone-Owned Local Point Lights (ZERO sky/mountain bleed & ZERO water fog!)
      vec3 pointAcc = vec3(0.0);
      float aspect = uResolution.x / max(uResolution.y, 1.0);
      float dryMask = (1.0 - skyMask) * (1.0 - smoothstep(0.10, 0.45, wCov));
      if (dryMask > 0.01) {
        for (int i = 0; i < 16; i++) {
          if (i >= uLightCount) break;
          vec2 lp = uLightPosRad[i].xy;
          float rad = uLightPosRad[i].z;
          vec3 lcol = uLightColInt[i].rgb;
          float lint = uLightColInt[i].w;
          if (lint <= 0.005) continue;
          vec2 dUv = vec2((vUv.x - lp.x) * aspect, vUv.y - lp.y);
          float d = length(dUv);
          if (d < rad) {
            // RG16 Depth Gate: light ONLY illuminates geometry at similar depth (never bleeds to far mountains!)
            float lightDepth = unpackRG16(texture2D(uDepth, lp).rgb);
            float dDiff = abs(depthNorm - lightDepth);
            float depthGate = exp(-pow(dDiff / 0.038, 2.0));
            if (depthGate > 0.01) {
              float normD = d / rad;
              float att = pow(clamp(1.0 - normD, 0.0, 1.0), 2.4) / (1.0 + 5.0 * normD * normD);
              vec3 L = normalize(vec3(-dUv.x, -dUv.y, 0.08));
              float wrapN = clamp((dot(N, L) + 0.35) / 1.35, 0.0, 1.0);
              pointAcc += albLin * lcol * (lint * att * wrapN * depthGate * 1.25);
            }
          }
        }
      }
      baseLit += pointAcc * dryMask;

      // 5. Auto Dusk/Night Self-Illumination (0 fake glow at noon; rich amber windows & molten fire at night!)
      vec3 emiLin = pow(max(emiSrgb, vec3(0.0)), vec3(2.2));
      float emiMag = max(emiSrgb.r, max(emiSrgb.g, emiSrgb.b));
      if (emiMag > 0.004) {
        float isFire = smoothstep(0.22, 0.55, emiSrgb.r - emiSrgb.b * 1.25);
        float breath = 0.94 + 0.06 * sin(uTime * 3.1 + vUv.x * 23.0 + vUv.y * 17.0);
        // Zero artificial glow in midday sunlight; firelight gently awakens at dusk, full glow at night!
        float fireCurve = smoothstep(0.24, 0.88, uNightFactor);
        float winCurve  = smoothstep(0.42, 0.92, uNightFactor);
        float emiGain = mix(winCurve * 1.75, (0.04 + fireCurve * 2.15), isFire) * breath;
        // Deep honey-amber windows & molten crimson-orange fires (never clips pale white-yellow!)
        vec3 warmShift = mix(vec3(1.04, 0.68, 0.24), vec3(1.10, 0.50, 0.14), isFire);
        baseLit += emiLin * warmShift * emiGain;
      }

      // 6. Depth-Based Atmospheric Perspective Haze (enhances grand mountain scale!)
      float hazeAmt = smoothstep(0.56, 0.96, depthNorm) * uFogStrength * (1.0 - skyMask * 0.55);
      baseLit = mix(baseLit, uFogColor, clamp(hazeAmt, 0.0, 0.58));

      // 7. Restrained Warm-Gold Hover Highlight (STRICTLY ONLY for unlocked zones!)
      if (uHoverActive > 0.01) {
        vec2 hLoc = (vUv - uHoverRect.xy) / uHoverRect.zw;
        if (hLoc.x >= 0.0 && hLoc.x <= 1.0 && hLoc.y >= 0.0 && hLoc.y <= 1.0) {
          float ha = texture2D(uHoverMask, hLoc).a;
          // Soft edge-weighted warm gold shimmer
          vec2 px = vec2(2.5) / (uHoverRect.zw * uResolution);
          float haN = texture2D(uHoverMask, clamp(hLoc + vec2(0.0, -px.y), 0.0, 1.0)).a;
          float haS = texture2D(uHoverMask, clamp(hLoc + vec2(0.0,  px.y), 0.0, 1.0)).a;
          float haE = texture2D(uHoverMask, clamp(hLoc + vec2( px.x, 0.0), 0.0, 1.0)).a;
          float haW = texture2D(uHoverMask, clamp(hLoc + vec2(-px.x, 0.0), 0.0, 1.0)).a;
          float rim = clamp((ha - min(min(haN, haS), min(haE, haW))) * 2.4, 0.0, 1.0);
          vec3 goldGlow = vec3(1.0, 0.80, 0.40);
          baseLit += (albLin * 0.14 + goldGlow * (0.04 + rim * 0.36)) * (ha * uHoverActive * uHoverPulse);
        }
      }

      // Reversible Reinhard HDR encoding -> RGBA8 RenderTexture (zero bright highlight clipping!)
      vec3 enc = baseLit / (vec3(1.0) + max(baseLit, vec3(0.0)));
      gl_FragColor = vec4(clamp(enc, 0.0, 0.992), 1.0);
    }
  `;

  // =========================================================================
  // 4. PIXEL-EXACT RG16 DEPTH-OCCLUDED MERCHANT GALLEY SHADER (UNDER BRIDGE!)
  // =========================================================================
  const SHIP_OCCLUDE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uAtlas;
    uniform sampler2D uDepth;
    uniform vec4  uFrameRect;
    uniform vec2  uScenePos;        // ship waterline anchor in scene UV [0..1]
    uniform vec2  uSceneSize;       // ship quad size in scene UV
    uniform vec2  uAnchor;
    uniform float uFlipX;
    uniform float uWaterDepth;      // exact river depthNorm at ship waterline
    uniform float uMastDepthSlope;  // slight depth pull upward along mast/sail
    uniform float uOpacity;
    uniform vec3  uKeyTint;
    uniform vec3  uRimColor;
    uniform float uNightFactor;
    uniform float uTime;
    uniform float uPhase;

    ${GLSL_NOISE}

    void main(void) {
      vec2 loc = vUv;
      // Subtle in-shader hull rock & wind-billowing linen sail (keeps RG16 bridge depth 100% pixel-exact!)
      float aboveWater = smoothstep(uAnchor.y, 0.12, loc.y);
      float sway = sin(uTime * 2.1 + uPhase) * 0.018 * aboveWater;
      float sailBillow = sin(uTime * 3.4 + loc.y * 10.0 + uPhase) * 0.010 * smoothstep(0.70, 0.22, loc.y);
      vec2 animLoc = vec2(loc.x + sway + sailBillow, loc.y);
      if (animLoc.x < 0.008 || animLoc.x > 0.992) discard;

      vec2 sampleLoc = vec2(uFlipX < 0.0 ? (1.0 - animLoc.x) : animLoc.x, animLoc.y);
      vec2 atlasUv = uFrameRect.xy + sampleLoc * uFrameRect.zw;
      vec4 tex = texture2D(uAtlas, atlasUv);

      // Cleanly strip faint baked drop shadow under hull so ship sits directly in emerald river
      if (loc.y > 0.76 && tex.a < 0.58) discard;
      if (tex.a < 0.16 || uOpacity < 0.01) discard;

      vec2 sceneUv = uScenePos + (loc - uAnchor) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      // PIXEL-EXACT RG16 DEPTH OCCLUSION!
      // Stone bridge arch & piers have sceneDepth < shipDepth -> razor-sharp 0px occlusion!
      float rise = max(0.0, uAnchor.y - loc.y);
      float shipDepth = uWaterDepth - rise * uMastDepthSlope;
      float sceneDepth = unpackRG16(texture2D(uDepth, sceneUv).rgb);
      if (sceneDepth < shipDepth - 0.003) discard;

      // Painterly atmospheric tinting matching Time-of-Day
      vec3 alb = pow(max(tex.rgb, vec3(0.0)), vec3(2.2));
      // Subtle cool darkening when close behind/under bridge vault shadow
      float nearArchShadow = smoothstep(0.045, 0.005, abs(sceneDepth - shipDepth));
      float shade = mix(1.0, 0.74, nearArchShadow * 0.45);
      // Warm painterly oil palette harmonization (harmonize wood & linen sail into bronze valley)
      vec3 lit = alb * uKeyTint * vec3(1.02, 0.96, 0.86) * shade;
      lit += alb * uRimColor * (0.28 * (1.0 - loc.y));

      // Subtle pinpoint bow lantern glow at dusk/night (never blows out distant ships!)
      if (uNightFactor > 0.28) {
        vec2 lPos = vec2(uFlipX > 0.0 ? 0.24 : 0.76, 0.62);
        float ld = length((loc - lPos) * vec2(1.1, 1.5));
        float flick = 0.88 + 0.12 * sin(uTime * 8.4 + uScenePos.x * 19.0);
        float glow = exp(-ld * ld * 95.0) * smoothstep(0.28, 0.90, uNightFactor) * flick;
        lit += vec3(1.0, 0.56, 0.16) * glow * 1.15;
      }

      vec3 enc = lit / (vec3(1.0) + max(lit, vec3(0.0)));
      float outA = tex.a * uOpacity;
      // PixiJS NORMAL blend uses premultiplied alpha (ONE, ONE_MINUS_SRC_ALPHA)
      gl_FragColor = vec4(clamp(enc, 0.0, 0.992) * outA, outA);
    }
  `;

  // Depth-Occluded & Water-Masked Ship Wake (V-bow wave, trailing ripple arcs, oar splashes & hull/lantern reflection!)
  const SHIP_WAKE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uDepth;
    uniform sampler2D uWaterMask;
    uniform vec2  uScenePos;        // ship waterline anchor in scene UV
    uniform vec2  uSceneSize;       // wake quad size in scene UV
    uniform vec2  uHeading;         // normalized 2D screen travel direction (bow direction)
    uniform float uHorizonY;
    uniform float uOpacity;
    uniform vec3  uKeyTint;
    uniform float uNightFactor;
    uniform float uTime;
    uniform float uPhase;

    ${GLSL_NOISE}

    void main(void) {
      if (uOpacity < 0.01) discard;
      vec2 sceneUv = uScenePos + (vUv - vec2(0.5, 0.5)) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      // Strictly mask to open emerald river water (NEVER paints white foam on stone bridge or banks!)
      float wCov = texture2D(uWaterMask, sceneUv).r;
      if (wCov < 0.22) discard;

      // Per-pixel RG16 depth occlusion against exact river water plane at sceneUv.y!
      // Clips cleanly behind stone bridge piers/arches WITHOUT false clipping downstream!
      float tw = clamp((1.0 - sceneUv.y) / max(1.0 - uHorizonY, 0.1), 0.0, 1.0);
      float expectedWaterDepth = 0.12 + 0.74 * pow(tw, 1.18) + 0.015;
      float sceneDepth = unpackRG16(texture2D(uDepth, sceneUv).rgb);
      if (sceneDepth < expectedWaterDepth - 0.012) discard;

      // Isotropic screen-pixel coordinates scaled in half-ship-length units (quad is 2.8 x 1.9 baseW)
      vec2 p = (vUv - vec2(0.5, 0.5)) * vec2(2.8, 1.9);
      vec2 fwdDir = normalize(uHeading);
      vec2 sideDir = vec2(-fwdDir.y, fwdDir.x);
      float fwd = dot(p, fwdDir);
      float side = abs(dot(p, sideDir));

      // 1. Soft darkened hull reflection right beneath the waterline
      float reflMask = exp(-((p.x / 0.42) * (p.x / 0.42) + ((p.y - 0.12) / 0.16) * ((p.y - 0.12) / 0.16)));
      float reflRipple = 0.68 + 0.32 * sin(sceneUv.y * 280.0 - uTime * 4.5 + uPhase);

      // 2. Bow cutwater crest + crisp V-shaped bow wave + trailing transverse wake ripples
      float behind = -fwd + 0.34; // 0 right at bow tip, increases toward stern & wake tail
      float wakeFoam = 0.0;
      if (behind > 0.0 && behind < 1.50) {
        float vSpread = 0.065 + behind * 0.245;
        float distToV = abs(side - vSpread);
        float n = fbm2(vec2(behind * 8.5 - uTime * 2.8 + uPhase, side * 13.0));
        // Primary V-arm foam crest
        float arm = exp(-pow(distToV / (0.036 + behind * 0.032), 2.0));
        // Secondary inner diverging wake crest
        float innerV = exp(-pow(abs(side - vSpread * 0.55) / (0.032 + behind * 0.028), 2.0)) * 0.42;
        // Trailing transverse wake ripples inside V-cone
        float insideV = smoothstep(vSpread + 0.03, vSpread - 0.04, side);
        float waveRings = pow(0.5 + 0.5 * sin(behind * 24.0 - uTime * 5.6 + n * 3.4), 3.2) * insideV * 0.52;
        // Crisp sunlit bow cutwater splash right at prow
        float bowCrest = exp(-pow((behind - 0.06) / 0.085, 2.0)) * exp(-pow(side / 0.10, 2.0)) * 0.82;
        float fade = smoothstep(0.0, 0.08, behind) * pow(clamp(1.0 - behind / 1.50, 0.0, 1.0), 1.55);
        wakeFoam = (arm * (0.58 + 0.42 * n) + innerV + waveRings) * fade + bowCrest;
      }

      // 3. Rhythmic oar-splash micro ripples pulsing along hull flanks
      float oarZone = exp(-pow((fwd + 0.04) / 0.28, 2.0)) * exp(-pow((side - 0.19) / 0.075, 2.0));
      float oarBeat = pow(0.5 + 0.5 * sin(uTime * 3.4 + fwd * 14.0 + uPhase), 3.2) * oarZone * 0.45;
      wakeFoam = clamp(wakeFoam + oarBeat, 0.0, 1.0);

      // 4. Subtle golden bow-lantern shimmer reflected on dark river water at dusk/night
      float lanternShimmer = 0.0;
      if (uNightFactor > 0.28) {
        vec2 bowWater = fwdDir * 0.28 + vec2(0.0, 0.15);
        vec2 dl = p - bowWater;
        float shimmerEnv = exp(-((dl.x / 0.13) * (dl.x / 0.13) + (dl.y / 0.18) * (dl.y / 0.18)));
        float waveBreak = pow(0.5 + 0.5 * sin(sceneUv.y * 260.0 - uTime * 4.8 + uPhase * 2.0), 2.5);
        lanternShimmer = shimmerEnv * waveBreak * smoothstep(0.28, 0.90, uNightFactor) * 0.65;
      }

      float waterMaskSmooth = smoothstep(0.22, 0.65, wCov);
      vec3 foamCol = mix(vec3(0.95, 1.02, 0.98), vec3(0.32, 0.52, 0.74), uNightFactor) * max(uKeyTint, vec3(0.38));
      vec3 darkRefl = vec3(0.015, 0.035, 0.045);
      vec3 lanternCol = vec3(1.15, 0.58, 0.16);

      float reflAlpha = reflMask * reflRipple * 0.42 * waterMaskSmooth * uOpacity;
      float foamAlpha = wakeFoam * mix(0.62, 0.38, uNightFactor) * waterMaskSmooth * uOpacity;
      float lantAlpha = lanternShimmer * waterMaskSmooth * uOpacity;
      float outAlpha = clamp(max(max(reflAlpha, foamAlpha), lantAlpha), 0.0, 0.72);
      if (outAlpha < 0.008) discard;

      vec3 col = mix(darkRefl, foamCol, clamp(foamAlpha / max(max(reflAlpha, foamAlpha), 0.001), 0.0, 1.0));
      col += lanternCol * (lanternShimmer * 1.45);
      vec3 enc = col / (vec3(1.0) + max(col, vec3(0.0)));
      // Premultiply RGB by outAlpha for silky translucent PixiJS WebGL blending!
      gl_FragColor = vec4(clamp(enc, 0.0, 0.99) * outAlpha, outAlpha);
    }
  `;

  // =========================================================================
  // 5. CINEMA POST-PROCESS: 2.5D MICRO-PARALLAX + HDR BLOOM + ACES FILMIC
  // =========================================================================
  const POST_PARALLAX_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uSceneTex;
    uniform sampler2D uDepthTex;
    uniform vec2  uTexelSize;
    uniform vec2  uParallax;        // Restrained mouse micro-parallax offset in UV
    uniform float uBloomStrength;
    uniform int   uDebugView;

    ${GLSL_NOISE}

    vec3 decodeHDR(vec3 enc) {
      vec3 c = clamp(enc, 0.0, 0.985);
      return c / max(vec3(1.0) - c, vec3(0.015));
    }

    vec3 acesFilmic(vec3 x) {
      x = max(x, vec3(0.0));
      const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
      return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    }

    vec3 sampleBright(vec2 uv) {
      vec3 h = decodeHDR(texture2D(uSceneTex, clamp(uv, vec2(0.002), vec2(0.998))).rgb);
      float lum = dot(h, vec3(0.2126, 0.7152, 0.0722));
      // Crisp HDR threshold: strictly blooms glowing night fires/windows without cloudy fog halos
      float knee = smoothstep(1.30, 2.75, lum);
      return h * knee;
    }

    void main(void) {
      // Subtle depth-weighted 2.5D parallax (foreground shifts subtly faster than mountains)
      float d0 = unpackRG16(texture2D(uDepthTex, vUv).rgb);
      vec2 pUv = vUv + uParallax * (0.48 - d0);
      // Second tap refinement reduces parallax edge smearing
      float d1 = unpackRG16(texture2D(uDepthTex, clamp(pUv, vec2(0.002), vec2(0.998))).rgb);
      vec2 uv = clamp(vUv + uParallax * (0.48 - mix(d0, d1, 0.5)), vec2(0.001), vec2(0.999));

      vec4 center = texture2D(uSceneTex, uv);
      if (uDebugView != 0) {
        gl_FragColor = vec4(center.rgb, 1.0);
        return;
      }

      // Gentle Contrast-Adaptive Sharpening preserving painterly brushstroke crispness
      vec3 n = texture2D(uSceneTex, uv + vec2(0.0, -uTexelSize.y)).rgb;
      vec3 s = texture2D(uSceneTex, uv + vec2(0.0,  uTexelSize.y)).rgb;
      vec3 e = texture2D(uSceneTex, uv + vec2( uTexelSize.x, 0.0)).rgb;
      vec3 w = texture2D(uSceneTex, uv + vec2(-uTexelSize.x, 0.0)).rgb;
      vec3 mn = min(center.rgb, min(min(n, s), min(e, w)));
      vec3 mx = max(center.rgb, max(max(n, s), max(e, w)));
      vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(0.001)), 0.0, 1.0);
      vec3 wt = sqrt(amp) * (-0.11);
      vec3 sharpEnc = clamp((center.rgb + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 0.985);
      vec3 hdr = decodeHDR(sharpEnc);

      // Restrained 2-ring Gaussian HDR Bloom for crisp candle/forge glow (no fuzzy fog balls!)
      vec3 bloom = sampleBright(uv) * 0.34;
      float totalW = 0.34;
      for (int r = 1; r <= 2; r++) {
        float rad = (r == 1) ? 1.6 : 4.0;
        float rw  = (r == 1) ? 0.44 : 0.22;
        for (int k = 0; k < 6; k++) {
          float ang = float(k) * 1.0471975 + float(r) * 0.5235988;
          vec2 off = vec2(cos(ang), sin(ang)) * (uTexelSize * rad);
          bloom += sampleBright(uv + off) * (rw / 6.0);
          totalW += rw / 6.0;
        }
      }
      bloom /= max(totalW, 0.001);
      hdr += bloom * uBloomStrength;

      // Balanced Filmic Tone Mapping + very subtle cinematic vignette
      vec3 mapped = acesFilmic(hdr * 1.08);
      vec2 vig = uv * 2.0 - 1.0;
      mapped *= clamp(1.0 - dot(vig, vig) * 0.065, 0.88, 1.0);
      vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
      gl_FragColor = vec4(srgb, 1.0);
    }
  `;

  // =========================================================================
  // 6. TIME-OF-DAY PAINTERLY ATMOSPHERE KEYFRAMES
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

  // Carefully calibrated for Style E impasto oil paintings:
  //   6.2  破晓 (Dawn)       : Rose-gold eastern sun, cool lavender mountain mist
  //   13.0 正午 (Noon)       : Radiant master oil painting fidelity + crisp daylight
  //   17.8 黄金夕阳 (Dusk)   : Molten bronze-amber low-angle raking light + indigo canyon shadows
  //   22.6 深夜灯火 (Night)  : Serene moonlit Prussian-blue oil painting + blazing zone lights
  const TOD_KEYS = [
    { h: 4.5,  sun: [-0.35, -0.45, 0.82], key: [0.10, 0.15, 0.30], shd: [0.04, 0.07, 0.16], rim: [0.24, 0.36, 0.68], rimS: 0.22, fog: [0.035, 0.065, 0.15], fogS: 0.38, night: 1.00, cloud: 0.04 },
    { h: 6.2,  sun: [ 0.72, -0.32, 0.61], key: [0.98, 0.90, 0.88], shd: [0.54, 0.62, 0.84], rim: [0.96, 0.66, 0.52], rimS: 0.22, fog: [0.46, 0.47, 0.58],  fogS: 0.28, night: 0.34, cloud: 0.45 },
    { h: 9.6,  sun: [ 0.25, -0.48, 0.84], key: [1.03, 1.03, 1.04], shd: [0.92, 0.95, 1.03], rim: [0.65, 0.65, 0.62], rimS: 0.07, fog: [0.52, 0.60, 0.72],  fogS: 0.13, night: 0.04, cloud: 0.75 },
    { h: 13.0, sun: [-0.56, -0.42, 0.71], key: [1.04, 1.04, 1.05], shd: [0.95, 0.97, 1.03], rim: [0.72, 0.70, 0.66], rimS: 0.05, fog: [0.54, 0.62, 0.74],  fogS: 0.10, night: 0.00, cloud: 0.82 },
    { h: 16.3, sun: [-0.74, -0.26, 0.62], key: [1.06, 0.97, 0.86], shd: [0.74, 0.76, 0.88], rim: [0.96, 0.72, 0.48], rimS: 0.15, fog: [0.48, 0.46, 0.52],  fogS: 0.18, night: 0.18, cloud: 0.58 },
    { h: 17.8, sun: [-0.84, -0.14, 0.52], key: [1.04, 0.85, 0.70], shd: [0.42, 0.46, 0.66], rim: [1.05, 0.66, 0.36], rimS: 0.22, fog: [0.36, 0.33, 0.44],  fogS: 0.24, night: 0.48, cloud: 0.30 },
    { h: 19.6, sun: [-0.62, -0.35, 0.70], key: [0.22, 0.29, 0.50], shd: [0.08, 0.12, 0.26], rim: [0.32, 0.42, 0.74], rimS: 0.24, fog: [0.06, 0.09, 0.20],  fogS: 0.36, night: 0.88, cloud: 0.06 },
    { h: 22.6, sun: [-0.42, -0.46, 0.78], key: [0.11, 0.17, 0.33], shd: [0.045, 0.075, 0.17], rim: [0.25, 0.38, 0.72], rimS: 0.24, fog: [0.038, 0.068, 0.16], fogS: 0.38, night: 1.00, cloud: 0.04 },
    { h: 24.0, sun: [-0.38, -0.45, 0.81], key: [0.10, 0.16, 0.31], shd: [0.04, 0.07, 0.16], rim: [0.24, 0.36, 0.68], rimS: 0.22, fog: [0.035, 0.065, 0.15], fogS: 0.38, night: 1.00, cloud: 0.04 },
  ];

  function evalTimeOfDay(hour) {
    let k0 = TOD_KEYS[0], k1 = TOD_KEYS[TOD_KEYS.length - 1];
    for (let i = 0; i < TOD_KEYS.length - 1; i++) {
      if (hour >= TOD_KEYS[i].h && hour <= TOD_KEYS[i + 1].h) {
        k0 = TOD_KEYS[i];
        k1 = TOD_KEYS[i + 1];
        break;
      }
    }
    const u = Math.max(0, Math.min(1, (hour - k0.h) / Math.max(0.001, k1.h - k0.h)));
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
    };
  }

  // =========================================================================
  // 7. PROCEDURAL PARTICLE TEXTURES (MULTI-LOBE SMOKE, FLAMES, RIPPLES, EMBERS)
  // =========================================================================
  function createSmokeVariants() {
    // 3 organic painterly curl-cloud smoke brush variants (zero uniform cotton-ball beads!)
    const layouts = [
      [[46, 50, 34, 0.34], [32, 42, 24, 0.26], [62, 46, 25, 0.24], [50, 32, 22, 0.22], [40, 62, 20, 0.18]],
      [[50, 46, 32, 0.32], [35, 54, 26, 0.25], [64, 38, 22, 0.24], [42, 34, 24, 0.20], [58, 60, 22, 0.19]],
      [[48, 48, 30, 0.30], [30, 48, 22, 0.24], [64, 52, 24, 0.24], [52, 30, 26, 0.22], [38, 36, 18, 0.18]],
    ];
    return layouts.map((blobs) => {
      const c = document.createElement('canvas');
      c.width = 96; c.height = 96;
      const ctx = c.getContext('2d');
      for (const [bx, by, br, ba] of blobs) {
        const g = ctx.createRadialGradient(bx, by, 1.5, bx, by, br);
        g.addColorStop(0.0, `rgba(255,255,255,${ba})`);
        g.addColorStop(0.45, `rgba(255,255,255,${ba * 0.52})`);
        g.addColorStop(0.78, `rgba(255,255,255,${ba * 0.14})`);
        g.addColorStop(1.0, 'rgba(255,255,255,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 96, 96);
      }
      return PIXI.Texture.from(c);
    });
  }

  function createFlameTexture() {
    // Organic flickering oil-painted flame tongue (tapered teardrop)
    const c = document.createElement('canvas');
    c.width = 32; c.height = 48;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(16, 34);
    ctx.scale(0.72, 1.0);
    const g = ctx.createRadialGradient(0, -4, 1, 0, -8, 22);
    g.addColorStop(0.0, 'rgba(255, 242, 178, 0.95)');
    g.addColorStop(0.32, 'rgba(255, 168, 52, 0.72)');
    g.addColorStop(0.68, 'rgba(220, 74, 16, 0.26)');
    g.addColorStop(1.0, 'rgba(180, 42, 8, 0.0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.moveTo(0, -32);
    ctx.quadraticCurveTo(18, -8, 12, 10);
    ctx.quadraticCurveTo(0, 14, -12, 10);
    ctx.quadraticCurveTo(-18, -8, 0, -32);
    ctx.fill();
    ctx.restore();
    return PIXI.Texture.from(c);
  }

  function createRippleRingTexture() {
    // Delicate perspective-foreshortened elliptical lapping ripple around harbor jetties
    const c = document.createElement('canvas');
    c.width = 64; c.height = 32;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(32, 16);
    ctx.scale(1.0, 0.48);
    ctx.strokeStyle = 'rgba(220, 242, 240, 0.75)';
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.arc(0, 0, 24, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(220, 242, 240, 0.28)';
    ctx.lineWidth = 4.5;
    ctx.beginPath();
    ctx.arc(0, 0, 24, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
    return PIXI.Texture.from(c);
  }

  function createSparkTexture() {
    // Crisp, delicate tapered ember mote / gold-leaf spark (never a fat round polka-dot!)
    const c = document.createElement('canvas');
    c.width = 16; c.height = 32;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(8, 16);
    ctx.scale(0.55, 1.0);
    const g = ctx.createRadialGradient(0, 0, 0.5, 0, 0, 13);
    g.addColorStop(0.0, 'rgba(255, 246, 205, 0.98)');
    g.addColorStop(0.22, 'rgba(255, 202, 102, 0.78)');
    g.addColorStop(0.55, 'rgba(232, 138, 44, 0.24)');
    g.addColorStop(1.0, 'rgba(220, 110, 20, 0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(-14, -16, 28, 32);
    ctx.restore();
    return PIXI.Texture.from(c);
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

  function makePixiTex(img, nearest) {
    const bt = PIXI.BaseTexture.from(img, {
      scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
      mipmap: PIXI.MIPMAP_MODES.OFF,
      wrapMode: PIXI.WRAP_MODES.CLAMP,
      alphaMode: PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA,
    });
    return new PIXI.Texture(bt);
  }

  function makeQuadGeo(w, h) {
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', [0, 0, w, 0, w, h, 0, h], 2)
      .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
      .addIndex([0, 1, 2, 0, 2, 3]);
  }

  function sampleRoute(pts, u) {
    const n = pts.length - 1;
    const f = Math.max(0, Math.min(1, u)) * n;
    const i = Math.min(n - 1, Math.floor(f));
    const t = f - i;
    // Catmull-Rom smooth interpolation for graceful curved river sailing
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[Math.min(n, i + 1)];
    const p3 = pts[Math.min(n, i + 2)];
    const t2 = t * t, t3 = t2 * t;
    const cr = (a, b, c, d) => 0.5 * (
      (2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3
    );
    return {
      u: cr(p0.u, p1.u, p2.u, p3.u),
      v: cr(p0.v, p1.v, p2.v, p3.v),
      depth: lerp(p1.depth, p2.depth, t),
      scale: lerp(p1.scale || 1, p2.scale || 1, t),
    };
  }

  // =========================================================================
  // 8. MAIN ENGINE CLASS
  // =========================================================================
  class PainterlyZoneEngine {
    constructor(opts) {
      this.container = opts.container;
      this.sceneDir = (opts.sceneDir || './assets/scenes_e/bronze_land').replace(/\/$/, '');
      this.atlasUrl = opts.atlasUrl || './assets/atlases/hd_actors_atlas.json';
      this.atlasImgUrl = opts.atlasImgUrl || './assets/atlases/hd_actors_atlas.webp';
      this.onHoverZone = opts.onHoverZone || null;
      this.onZoneStateChange = opts.onZoneStateChange || null;
      this.onZoomChange = opts.onZoomChange || null;
      this.onFps = opts.onFps || null;

      this.manifest = null;
      this.app = null;
      this.W = 1344;
      this.H = 756;

      this.state = {
        hour: 17.8,
        debugView: 0,
        zoom: 1.0,
        panX: 0,
        panY: 0,
        baseScale: 1.0,
        parallaxTarget: [0, 0],
        parallaxCur: [0, 0],
        mouseSceneUv: [0.5, 0.5],
        hoveredZoneId: null,
        hoverStrength: 0,
        pausedActors: false,
      };

      this.zones = new Map();       // id -> zone runtime record
      this.zoneOrder = [];          // sorted back-to-front by zOrder
      this.dirtyComposite = true;
      this.elapsed = 0;
      this._ships = [];
      this._smokePuffs = [];
      this._sparks = [];
      this._flames = [];
      this._banners = [];
      this._birds = [];
      this._ripples = [];
      this._smokeTimer = 0;
      this._beaconSmokeTimer = 0;
      this._brazierSmokeTimer = 0;
      this._emberTimer = 0;
      this._anvilTimer = 0;
      this._rippleTimer = 0;
      this._fpsFrames = 0;
      this._fpsLast = performance.now();
    }

    async init() {
      const bust = '?v=' + Date.now();
      const [manifest, atlasJson] = await Promise.all([
        fetch(`${this.sceneDir}/scene_manifest.json${bust}`).then((r) => {
          if (!r.ok) throw new Error('HTTP ' + r.status + ' loading scene_manifest.json');
          return r.json();
        }),
        fetch(this.atlasUrl).then((r) => {
          if (!r.ok) throw new Error('HTTP ' + r.status + ' loading actor atlas');
          return r.json();
        }),
      ]);
      this.manifest = manifest;
      this.atlasJson = atlasJson;
      this.W = manifest.resolution[0];
      this.H = manifest.resolution[1];

      // Load base_wild 5 channels + actor atlas
      const b = manifest.base;
      const [imgBaseAlb, imgBaseDep, imgBaseNrm, imgBaseEmi, imgWater, imgAtlas] = await Promise.all([
        loadImage(`${this.sceneDir}/${b.albedo}${bust}`),
        loadImage(`${this.sceneDir}/${b.depth}${bust}`),
        loadImage(`${this.sceneDir}/${b.normal}${bust}`),
        loadImage(`${this.sceneDir}/${b.emissive}${bust}`),
        loadImage(`${this.sceneDir}/${b.waterMask}${bust}`),
        loadImage(this.atlasImgUrl),
      ]);

      // Load all zone textures in parallel
      const zoneEntries = [...manifest.zones].sort((a, z) => a.zOrder - z.zOrder);
      const loadedZones = await Promise.all(zoneEntries.map(async (z) => {
        const promises = [
          loadImage(`${this.sceneDir}/${z.assets.albedo}${bust}`),
          loadImage(`${this.sceneDir}/${z.assets.depth}${bust}`),
          loadImage(`${this.sceneDir}/${z.assets.normal}${bust}`),
          loadImage(`${this.sceneDir}/${z.assets.emissive}${bust}`),
        ];
        if (z.assets.water) {
          promises.push(loadImage(`${this.sceneDir}/${z.assets.water}${bust}`));
        }
        const imgs = await Promise.all(promises);
        return { meta: z, imgs };
      }));

      // Initialize PixiJS Application
      this.app = new PIXI.Application({
        resizeTo: this.container,
        resolution: Math.min(window.devicePixelRatio || 1, 2),
        autoDensity: true,
        antialias: true,
        preserveDrawingBuffer: true,
        backgroundColor: 0x090b0f,
        powerPreference: 'high-performance',
      });
      this.container.appendChild(this.app.view);

      // Base GPU textures (NEAREST on RG16 depth is mandatory!)
      this.texBase = {
        albedo: makePixiTex(imgBaseAlb, false),
        depth: makePixiTex(imgBaseDep, true),
        normal: makePixiTex(imgBaseNrm, false),
        emissive: makePixiTex(imgBaseEmi, false),
        water: makePixiTex(imgWater, false),
      };
      this.texAtlas = makePixiTex(imgAtlas, false);
      this.texSmokeList = createSmokeVariants();
      this.texSmoke = this.texSmokeList[0];
      this.texFlame = createFlameTexture();
      this.texRipple = createRippleRingTexture();
      this.texSpark = createSparkTexture();

      // Build runtime zone records + CPU alpha hit-test canvases (for zero-spoiler hover!)
      loadedZones.forEach(({ meta, imgs }, idx) => {
        const hitCanvas = document.createElement('canvas');
        hitCanvas.width = meta.rect.w;
        hitCanvas.height = meta.rect.h;
        const hctx = hitCanvas.getContext('2d', { willReadFrequently: true });
        hctx.drawImage(imgs[0], 0, 0, meta.rect.w, meta.rect.h);
        const alphaData = hctx.getImageData(0, 0, meta.rect.w, meta.rect.h).data;

        const rec = {
          id: meta.id,
          meta,
          seed: (idx + 1) * 1.73,
          unlocked: false,
          progress: 0.0,         // 0..1 smooth reveal animation
          animating: false,
          animDir: 0,
          animElapsed: 0,
          animDuration: 1.2,
          rectNorm: new Float32Array([
            meta.rect.x / this.W,
            meta.rect.y / this.H,
            meta.rect.w / this.W,
            meta.rect.h / this.H,
          ]),
          textures: {
            albedo: makePixiTex(imgs[0], false),
            depth: makePixiTex(imgs[1], true),   // NEAREST for RG16!
            normal: makePixiTex(imgs[2], false),
            emissive: makePixiTex(imgs[3], false),
            water: imgs[4] ? makePixiTex(imgs[4], false) : null,
          },
          alphaData,
        };
        this.zones.set(meta.id, rec);
        this.zoneOrder.push(rec);
      });

      this._setupRenderTargetsAndShaders();
      this._setupLivingActors();
      this._setupCameraAndInput();

      // Initial pure-wilderness composite
      this.rebuildCompositeBuffers();

      this.app.ticker.add(() => {
        const dt = Math.min(0.05, this.app.ticker.deltaMS / 1000);
        this.step(dt);
      });
      return this.manifest;
    }

    _createRT(nearest) {
      return PIXI.RenderTexture.create({
        width: this.W,
        height: this.H,
        scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
        resolution: 1,
      });
    }

    _setupRenderTargetsAndShaders() {
      const W = this.W, H = this.H;
      this.quadGeo = makeQuadGeo(W, H);

      // Ping-pong composite targets for all 5 G-Buffer channels
      this.rt = {
        albedoA: this._createRT(false), albedoB: this._createRT(false),
        depthA: this._createRT(true),   depthB: this._createRT(true),
        normalA: this._createRT(false), normalB: this._createRT(false),
        emiA: this._createRT(false),    emiB: this._createRT(false),
        waterA: this._createRT(false),  waterB: this._createRT(false),
        sceneHDR: this._createRT(false),
      };
      this.curRT = {
        albedo: this.rt.albedoA,
        depth: this.rt.depthA,
        normal: this.rt.normalA,
        emissive: this.rt.emiA,
        water: this.rt.waterA,
      };

      // Compositor helper stage & meshes
      this.compUniforms = {
        uPrevTex: this.texBase.albedo,
        uZoneTex: this.texBase.albedo,
        uZoneRect: new Float32Array([0, 0, 1, 1]),
        uProgress: 0,
        uSeed: 1,
        uMode: 0,
      };
      this.compMesh = new PIXI.Mesh(
        this.quadGeo,
        PIXI.Shader.from(BASE_VERT, CHANNEL_COMP_FRAG, this.compUniforms)
      );

      this.depthCompUniforms = {
        uPrevDepth: this.texBase.depth,
        uZoneDepth: this.texBase.depth,
        uZoneRect: new Float32Array([0, 0, 1, 1]),
        uProgress: 0,
        uSeed: 1,
      };
      this.depthCompMesh = new PIXI.Mesh(
        this.quadGeo,
        PIXI.Shader.from(BASE_VERT, DEPTH_COMP_FRAG, this.depthCompUniforms)
      );

      this.copySprite = new PIXI.Sprite(this.texBase.albedo);
      this.copySprite.width = W;
      this.copySprite.height = H;

      // Main Painterly Lighting Scene Pass -> sceneHDR RT
      this.offscreenStage = new PIXI.Container();
      this.lightPosRad = new Float32Array(16 * 4);
      this.lightColInt = new Float32Array(16 * 4);

      this.litUniforms = {
        uAlbedo: this.curRT.albedo,
        uDepth: this.curRT.depth,
        uNormal: this.curRT.normal,
        uEmissive: this.curRT.emissive,
        uWaterMask: this.curRT.water,
        uHoverMask: this.texBase.albedo,
        uResolution: new Float32Array([W, H]),
        uTime: 0,
        uDebugView: 0,
        uSunRefDir: new Float32Array(this.manifest.sunRefDir || [-0.58, -0.42, 0.70]),
        uSunDir: new Float32Array([-0.58, -0.42, 0.70]),
        uKeyTint: new Float32Array([1.1, 1.08, 1.02]),
        uShadowTint: new Float32Array([0.95, 0.95, 0.98]),
        uRimColor: new Float32Array([0.9, 0.8, 0.65]),
        uRimStrength: 0.1,
        uFogColor: new Float32Array([0.55, 0.62, 0.72]),
        uFogStrength: 0.12,
        uNightFactor: 0.0,
        uCloudStrength: 0.8,
        uLightCount: 0,
        uLightPosRad: this.lightPosRad,
        uLightColInt: this.lightColInt,
        uHoverActive: 0.0,
        uHoverRect: new Float32Array([0, 0, 1, 1]),
        uHoverPulse: 1.0,
      };

      this.litMesh = new PIXI.Mesh(
        this.quadGeo,
        PIXI.Shader.from(BASE_VERT, PAINTERLY_LIT_FRAG, this.litUniforms)
      );
      this.offscreenStage.addChild(this.litMesh);

      // Living River & Atmospheric Layers inside sceneHDR (exact back-to-front ordering)
      this.rippleLayer = new PIXI.Container();
      this.offscreenStage.addChild(this.rippleLayer);

      this.wakeLayer = new PIXI.Container();
      this.offscreenStage.addChild(this.wakeLayer);

      this.shipLayer = new PIXI.Container();
      this.shipLayer.sortableChildren = true;
      this.offscreenStage.addChild(this.shipLayer);

      this.smokeLayer = new PIXI.Container();
      this.offscreenStage.addChild(this.smokeLayer);

      // Post-Process Display Pass (2.5D Micro-Parallax + HDR Bloom + ACES)
      this.postUniforms = {
        uSceneTex: this.rt.sceneHDR,
        uDepthTex: this.curRT.depth,
        uTexelSize: new Float32Array([1 / W, 1 / H]),
        uParallax: new Float32Array([0, 0]),
        uBloomStrength: 0.45,
        uDebugView: 0,
      };
      this.postMesh = new PIXI.Mesh(
        this.quadGeo,
        PIXI.Shader.from(BASE_VERT, POST_PARALLAX_FRAG, this.postUniforms)
      );
      this.displayContainer = new PIXI.Container();
      this.displayContainer.addChild(this.postMesh);

      // Crisp post-Reinhard living accents in exact 1344x756 scene space
      this.bannerLayer = new PIXI.Container();
      this.displayContainer.addChild(this.bannerLayer);

      this.flameLayer = new PIXI.Container();
      this.displayContainer.addChild(this.flameLayer);

      this.birdLayer = new PIXI.Container();
      this.displayContainer.addChild(this.birdLayer);

      this.sparkLayer = new PIXI.Container();
      this.displayContainer.addChild(this.sparkLayer);

      this.app.stage.addChild(this.displayContainer);
    }

    _setupLivingActors() {
      const riverRec = this.zones.get('river');
      const horizonY = this.manifest.horizonY || 0.135;

      // 1. River Merchant Fleet (3 depth-occluded galleys + matching V-bow wakes & hull reflections)
      if (riverRec && riverRec.meta.fx && riverRec.meta.fx.shipRoute) {
        const f = this.atlasJson.frames['hd_prop_galley'];
        if (f) {
          const atlasW = this.atlasJson.width || 512;
          const atlasH = this.atlasJson.height || 512;
          const baseH = 66;
          const baseW = baseH * (f.w / f.h);
          const wakeW = baseW * 2.8;
          const wakeH = baseW * 1.9;

          const shipConfigs = [
            { u: riverRec.meta.fx.bridgeShipU || 0.355, speed:  0.024, phase: 0.0, sizeMult: 1.05 },
            { u: 0.72,                                  speed: -0.021, phase: 2.6, sizeMult: 0.94 },
            { u: 0.90,                                  speed:  0.018, phase: 4.9, sizeMult: 0.88 },
          ];

          for (const cfg of shipConfigs) {
            const ax = f.anchorX || 0.5;
            const ay = f.anchorY || 0.86;
            const uniforms = {
              uAtlas: this.texAtlas,
              uDepth: this.curRT.depth,
              uFrameRect: new Float32Array([f.x / atlasW, f.y / atlasH, f.w / atlasW, f.h / atlasH]),
              uScenePos: new Float32Array([0.5, 0.5]),
              uSceneSize: new Float32Array([baseW / this.W, baseH / this.H]),
              uAnchor: new Float32Array([ax, ay]),
              uFlipX: 1.0,
              uWaterDepth: 0.35,
              uMastDepthSlope: 0.022,
              uOpacity: 0.0,
              uKeyTint: this.litUniforms.uKeyTint,
              uRimColor: this.litUniforms.uRimColor,
              uNightFactor: 0.0,
              uTime: 0.0,
              uPhase: cfg.phase,
            };
            const geo = new PIXI.Geometry()
              .addAttribute('aVertexPosition', [
                -baseW * ax,       -baseH * ay,
                 baseW * (1 - ax), -baseH * ay,
                 baseW * (1 - ax),  baseH * (1 - ay),
                -baseW * ax,        baseH * (1 - ay),
              ], 2)
              .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
              .addIndex([0, 1, 2, 0, 2, 3]);
            const mesh = new PIXI.Mesh(geo, PIXI.Shader.from(BASE_VERT, SHIP_OCCLUDE_FRAG, uniforms));
            this.shipLayer.addChild(mesh);

            const wakeUniforms = {
              uDepth: this.curRT.depth,
              uWaterMask: this.curRT.water,
              uScenePos: new Float32Array([0.5, 0.5]),
              uSceneSize: new Float32Array([wakeW / this.W, wakeH / this.H]),
              uHeading: new Float32Array([1.0, 0.0]),
              uHorizonY: horizonY,
              uOpacity: 0.0,
              uKeyTint: this.litUniforms.uKeyTint,
              uNightFactor: 0.0,
              uTime: 0.0,
              uPhase: cfg.phase,
            };
            const wakeGeo = new PIXI.Geometry()
              .addAttribute('aVertexPosition', [
                -wakeW * 0.5, -wakeH * 0.5,
                 wakeW * 0.5, -wakeH * 0.5,
                 wakeW * 0.5,  wakeH * 0.5,
                -wakeW * 0.5,  wakeH * 0.5,
              ], 2)
              .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
              .addIndex([0, 1, 2, 0, 2, 3]);
            const wakeMesh = new PIXI.Mesh(wakeGeo, PIXI.Shader.from(BASE_VERT, SHIP_WAKE_FRAG, wakeUniforms));
            this.wakeLayer.addChild(wakeMesh);

            this._ships.push({
              mesh,
              uniforms,
              wakeMesh,
              wakeUniforms,
              baseW,
              baseH,
              wakeW,
              wakeH,
              u: cfg.u,
              speed: cfg.speed,
              phase: cfg.phase,
              sizeMult: cfg.sizeMult,
            });
          }
        }
      }

      // 2. Live Dancing Painterly Fire Tongues (furnaces, temple braziers, bridge braziers & watchtower beacon)
      const addFlame = (zoneId, u, v, scale, kind) => {
        const outer = new PIXI.Sprite(this.texFlame);
        outer.anchor.set(0.5, 0.88);
        outer.blendMode = PIXI.BLEND_MODES.ADD;
        outer.position.set(u * this.W, v * this.H);
        outer.tint = (kind === 'forge') ? 0xff7020 : 0xff9a34;
        outer.alpha = 0;

        const core = new PIXI.Sprite(this.texFlame);
        core.anchor.set(0.5, 0.88);
        core.blendMode = PIXI.BLEND_MODES.ADD;
        core.position.set(u * this.W, v * this.H + 1);
        core.tint = 0xffe49c;
        core.alpha = 0;

        this.flameLayer.addChild(outer);
        this.flameLayer.addChild(core);
        this._flames.push({
          zoneId,
          kind,
          outer,
          core,
          baseX: u * this.W,
          baseY: v * this.H,
          scale,
          phase: Math.random() * 6.28,
        });
      };

      const indRec = this.zones.get('industry');
      if (indRec && indRec.meta.fx && indRec.meta.fx.furnaces) {
        for (const fn of indRec.meta.fx.furnaces) {
          addFlame('industry', fn.u, fn.v, 0.48 * (fn.scale || 1.0), 'forge');
        }
      }
      const cenRec = this.zones.get('center');
      if (cenRec && cenRec.meta.fx && cenRec.meta.fx.braziers) {
        for (const bz of cenRec.meta.fx.braziers) {
          addFlame('center', bz.u, bz.v, 0.28 * (bz.scale || 1.0), 'brazier');
        }
      }
      if (riverRec && riverRec.meta.fx) {
        if (riverRec.meta.fx.braziers) {
          for (const bz of riverRec.meta.fx.braziers) {
            addFlame('river', bz.u, bz.v, 0.32 * (bz.scale || 1.0), 'brazier');
          }
        }
        if (riverRec.meta.fx.beacon) {
          const bc = riverRec.meta.fx.beacon;
          addFlame('river', bc.u, bc.v, 0.46 * (bc.scale || 1.0), 'beacon');
        }
      }

      // 3. Citadel Royal Pennants fluttering in the valley wind (strictly tied to 'center' unlock)
      if (cenRec && cenRec.meta.fx && cenRec.meta.fx.banners) {
        for (const bn of cenRec.meta.fx.banners) {
          const gfx = new PIXI.Graphics();
          gfx.position.set(bn.u * this.W, bn.v * this.H);
          gfx.visible = false;
          this.bannerLayer.addChild(gfx);
          this._banners.push({
            zoneId: 'center',
            gfx,
            scale: bn.scale || 1.0,
            isCrimson: bn.color !== 'gold',
            phase: Math.random() * 6.28,
          });
        }
      }

      // 4. Always-On Soaring Canyon Birds (graceful thermals in daylight/dusk, fade completely at night!)
      const birdConfigs = [
        { cx: 0.24, cy: 0.19, rx: 0.085, ry: 0.024, speed:  0.14, phase: 0.4, size: 3.1, flapFreq: 5.4 },
        { cx: 0.28, cy: 0.21, rx: 0.075, ry: 0.022, speed:  0.15, phase: 1.2, size: 2.6, flapFreq: 6.1 },
        { cx: 0.62, cy: 0.16, rx: 0.110, ry: 0.028, speed: -0.12, phase: 2.5, size: 2.9, flapFreq: 5.0 },
        { cx: 0.72, cy: 0.23, rx: 0.095, ry: 0.030, speed:  0.13, phase: 4.1, size: 3.3, flapFreq: 5.7 },
        { cx: 0.48, cy: 0.14, rx: 0.120, ry: 0.020, speed: -0.11, phase: 5.2, size: 2.3, flapFreq: 6.4 },
      ];
      for (const bc of birdConfigs) {
        const gfx = new PIXI.Graphics();
        this.birdLayer.addChild(gfx);
        this._birds.push({ gfx, ...bc });
      }
    }

    // =========================================================================
    // Dynamic Multi-Channel Compositing (Executes ONLY when state/anim changes)
    // =========================================================================
    rebuildCompositeBuffers() {
      const r = this.app.renderer;
      const copyTo = (srcTex, dstRT) => {
        this.copySprite.texture = srcTex;
        r.render(this.copySprite, { renderTexture: dstRT, clear: true });
      };

      const compositeChannel = (baseTex, rtA, rtB, mode, texKey) => {
        copyTo(baseTex, rtA);
        let src = rtA, dst = rtB;
        for (const z of this.zoneOrder) {
          if (z.progress <= 0.001) continue;
          const zt = z.textures[texKey];
          if (!zt) continue;
          this.compUniforms.uPrevTex = src;
          this.compUniforms.uZoneTex = zt;
          this.compUniforms.uZoneRect = z.rectNorm;
          this.compUniforms.uProgress = z.progress;
          this.compUniforms.uSeed = z.seed;
          this.compUniforms.uMode = mode;
          r.render(this.compMesh, { renderTexture: dst, clear: true });
          const tmp = src; src = dst; dst = tmp;
        }
        return src;
      };

      // 1. Albedo, Normal, Emissive, Water
      this.curRT.albedo   = compositeChannel(this.texBase.albedo,   this.rt.albedoA, this.rt.albedoB, 0, 'albedo');
      this.curRT.normal   = compositeChannel(this.texBase.normal,   this.rt.normalA, this.rt.normalB, 1, 'normal');
      this.curRT.emissive = compositeChannel(this.texBase.emissive, this.rt.emiA,    this.rt.emiB,    2, 'emissive');
      this.curRT.water    = compositeChannel(this.texBase.water,    this.rt.waterA,  this.rt.waterB,  3, 'water');

      // 2. Lossless RG16 Depth (ping-pong NEAREST!)
      copyTo(this.texBase.depth, this.rt.depthA);
      let dSrc = this.rt.depthA, dDst = this.rt.depthB;
      for (const z of this.zoneOrder) {
        if (z.progress <= 0.001) continue;
        this.depthCompUniforms.uPrevDepth = dSrc;
        this.depthCompUniforms.uZoneDepth = z.textures.depth;
        this.depthCompUniforms.uZoneRect = z.rectNorm;
        this.depthCompUniforms.uProgress = z.progress;
        this.depthCompUniforms.uSeed = z.seed;
        r.render(this.depthCompMesh, { renderTexture: dDst, clear: true });
        const tmp = dSrc; dSrc = dDst; dDst = tmp;
      }
      this.curRT.depth = dSrc;

      // Bind active composited textures to Lighting, Ships, Wakes & Post shaders
      this.litUniforms.uAlbedo = this.curRT.albedo;
      this.litUniforms.uDepth = this.curRT.depth;
      this.litUniforms.uNormal = this.curRT.normal;
      this.litUniforms.uEmissive = this.curRT.emissive;
      this.litUniforms.uWaterMask = this.curRT.water;
      this.postUniforms.uDepthTex = this.curRT.depth;
      for (const s of this._ships) {
        s.uniforms.uDepth = this.curRT.depth;
        s.wakeUniforms.uDepth = this.curRT.depth;
        s.wakeUniforms.uWaterMask = this.curRT.water;
      }
      this.dirtyComposite = false;
    }

    // =========================================================================
    // Public Zone Unlock / Control API (Arbitrary Order, 1.2s Starfire Reveal)
    // =========================================================================
    setZoneUnlocked(zoneId, unlocked, opts = {}) {
      const rec = this.zones.get(zoneId);
      if (!rec) return false;
      const target = !!unlocked;
      const instant = !!opts.instant;

      if (rec.unlocked === target && (!instant || rec.progress === (target ? 1 : 0))) {
        return false;
      }
      rec.unlocked = target;
      if (instant) {
        rec.progress = target ? 1.0 : 0.0;
        rec.animating = false;
      } else {
        rec.animating = true;
        rec.animDir = target ? 1 : -1;
        rec.animElapsed = 0;
        rec.animDuration = target ? 1.2 : 0.45;
        if (target) {
          this._burstUnlockStarfire(rec);
        }
      }
      this.dirtyComposite = true;
      if (this.onZoneStateChange) this.onZoneStateChange(this.getUnlockedIds());
      return true;
    }

    toggleZone(zoneId) {
      const rec = this.zones.get(zoneId);
      if (!rec) return false;
      return this.setZoneUnlocked(zoneId, !rec.unlocked);
    }

    resetAllZones(opts = {}) {
      for (const z of this.zoneOrder) {
        this.setZoneUnlocked(z.id, false, opts);
      }
      if (this.state.hoveredZoneId) {
        this.state.hoveredZoneId = null;
        if (this.onHoverZone) this.onHoverZone(null, 0, 0);
      }
    }

    unlockAllZones(opts = {}) {
      let delay = 0;
      for (const z of this.zoneOrder) {
        if (opts.instant) {
          this.setZoneUnlocked(z.id, true, { instant: true });
        } else if (!z.unlocked) {
          const id = z.id;
          setTimeout(() => this.setZoneUnlocked(id, true), delay);
          delay += 180;
        }
      }
    }

    getUnlockedIds() {
      return this.zoneOrder.filter((z) => z.unlocked).map((z) => z.id);
    }

    setHour(h) {
      this.state.hour = Math.max(4.5, Math.min(23.8, Number(h)));
    }

    setDebugView(mode) {
      this.state.debugView = mode | 0;
      this.litUniforms.uDebugView = this.state.debugView;
      this.postUniforms.uDebugView = this.state.debugView;
      const showLive = (this.state.debugView === 0);
      this.rippleLayer.visible = showLive;
      this.wakeLayer.visible = showLive;
      this.shipLayer.visible = showLive;
      this.smokeLayer.visible = showLive;
      this.bannerLayer.visible = showLive;
      this.flameLayer.visible = showLive;
      this.birdLayer.visible = showLive;
      this.sparkLayer.visible = showLive;
    }

    // =========================================================================
    // Camera: Pan, Zoom (0.85x ~ 2.4x), Micro-Parallax & Zero-Spoiler Hover
    // =========================================================================
    _setupCameraAndInput() {
      const wrap = this.container;
      const fitCamera = () => {
        const vw = this.app.screen.width;
        const vh = this.app.screen.height;
        // Slight 1.015 cover margin prevents micro-parallax edge clamping
        this.state.baseScale = Math.max(vw / this.W, vh / this.H) * 1.015;
        this.applyCameraTransform();
      };
      this._fitCamera = fitCamera;

      let dragging = false, lastX = 0, lastY = 0;
      wrap.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        dragging = true;
        lastX = e.clientX;
        lastY = e.clientY;
        wrap.classList.add('dragging');
      });
      window.addEventListener('pointermove', (e) => {
        const rect = this.app.view.getBoundingClientRect();
        const nx = ((e.clientX - rect.left) / Math.max(rect.width, 1)) * 2 - 1;
        const ny = ((e.clientY - rect.top) / Math.max(rect.height, 1)) * 2 - 1;
        this.state.parallaxTarget[0] = Math.max(-1, Math.min(1, nx));
        this.state.parallaxTarget[1] = Math.max(-1, Math.min(1, ny));

        if (dragging) {
          this.state.panX += e.clientX - lastX;
          this.state.panY += e.clientY - lastY;
          lastX = e.clientX;
          lastY = e.clientY;
          this.applyCameraTransform();
          this._clearHover();
          return;
        }
        this._updateZeroSpoilerHover(e.clientX, e.clientY);
      });
      window.addEventListener('pointerup', () => {
        dragging = false;
        wrap.classList.remove('dragging');
      });
      wrap.addEventListener('pointerleave', () => {
        this.state.parallaxTarget[0] = 0;
        this.state.parallaxTarget[1] = 0;
        this._clearHover();
      });
      wrap.addEventListener('wheel', (e) => {
        e.preventDefault();
        const [uvx, uvy] = this.screenToSceneUV(e.clientX, e.clientY);
        const factor = e.deltaY < 0 ? 1.11 : 1 / 1.11;
        const nextZoom = Math.max(0.85, Math.min(2.4, this.state.zoom * factor));
        const rect = this.app.view.getBoundingClientRect();
        const sx = e.clientX - rect.left;
        const sy = e.clientY - rect.top;
        this.state.zoom = nextZoom;
        const sc = this.state.baseScale * this.state.zoom;
        this.state.panX = sx - uvx * this.W * sc - (this.app.screen.width - this.W * sc) * 0.5;
        this.state.panY = sy - uvy * this.H * sc - (this.app.screen.height - this.H * sc) * 0.5;
        this.applyCameraTransform();
      }, { passive: false });

      window.addEventListener('resize', fitCamera);
      fitCamera();
    }

    applyCameraTransform() {
      const vw = this.app.screen.width;
      const vh = this.app.screen.height;
      const sc = this.state.baseScale * this.state.zoom;
      const drawW = this.W * sc;
      const drawH = this.H * sc;
      const maxPanX = Math.max(0, (drawW - vw) * 0.5);
      const maxPanY = Math.max(0, (drawH - vh) * 0.5);
      this.state.panX = Math.max(-maxPanX, Math.min(maxPanX, this.state.panX));
      this.state.panY = Math.max(-maxPanY, Math.min(maxPanY, this.state.panY));
      this.displayContainer.scale.set(sc);
      this.displayContainer.position.set(
        (vw - drawW) * 0.5 + this.state.panX,
        (vh - drawH) * 0.5 + this.state.panY
      );
      if (this.onZoomChange) this.onZoomChange(this.state.zoom);
    }

    focusUV(uvx, uvy, targetZoom) {
      this.state.zoom = Math.max(0.85, Math.min(2.4, targetZoom));
      const sc = this.state.baseScale * this.state.zoom;
      this.state.panX = (0.5 - uvx) * this.W * sc;
      this.state.panY = (0.5 - uvy) * this.H * sc;
      this.applyCameraTransform();
    }

    resetCamera() {
      this.state.zoom = 1.0;
      this.state.panX = 0;
      this.state.panY = 0;
      this.applyCameraTransform();
    }

    screenToSceneUV(clientX, clientY) {
      const rect = this.app.view.getBoundingClientRect();
      const sx = clientX - rect.left;
      const sy = clientY - rect.top;
      const sc = this.displayContainer.scale.x || 1;
      const lx = (sx - this.displayContainer.position.x) / sc;
      const ly = (sy - this.displayContainer.position.y) / sc;
      return [lx / this.W, ly / this.H];
    }

    _clearHover() {
      if (this.state.hoveredZoneId !== null) {
        this.state.hoveredZoneId = null;
        this.container.style.cursor = '';
        if (this.onHoverZone) this.onHoverZone(null, 0, 0);
      }
    }

    _updateZeroSpoilerHover(clientX, clientY) {
      const [uvx, uvy] = this.screenToSceneUV(clientX, clientY);
      this.state.mouseSceneUv = [uvx, uvy];
      if (uvx < 0 || uvx > 1 || uvy < 0 || uvy > 1) {
        this._clearHover();
        return;
      }
      const px = Math.floor(uvx * this.W);
      const py = Math.floor(uvy * this.H);

      // Front-to-back pixel-accurate hit test STRICTLY on unlocked zones (0% spoiler on locked!)
      let hit = null;
      for (let i = this.zoneOrder.length - 1; i >= 0; i--) {
        const z = this.zoneOrder[i];
        if (!z.unlocked || z.progress < 0.55) continue;
        const r = z.meta.rect;
        if (px >= r.x && px < r.x + r.w && py >= r.y && py < r.y + r.h) {
          const lx = px - r.x;
          const ly = py - r.y;
          const a = z.alphaData[(ly * r.w + lx) * 4 + 3];
          if (a >= 52) {
            hit = z;
            break;
          }
        }
      }

      if (hit) {
        this.container.style.cursor = 'pointer';
        this.state.hoveredZoneId = hit.id;
        if (this.onHoverZone) this.onHoverZone(hit.meta, clientX, clientY);
      } else {
        this._clearHover();
      }
    }

    // =========================================================================
    // Living Particles: 1.2s Starfire Dust, Multi-Source Smoke, Sparks & Ripples
    // =========================================================================
    _burstUnlockStarfire(zoneRec) {
      const r = zoneRec.meta.rect;
      // 1. Subtle warm limestone-gold dust veil wisps rising gently from emerging masonry
      const dustCount = 20;
      let dSpawned = 0, dTries = 0;
      while (dSpawned < dustCount && dTries < dustCount * 6) {
        dTries++;
        const lx = Math.floor(Math.random() * r.w);
        const ly = Math.floor(Math.random() * r.h);
        if (zoneRec.alphaData[(ly * r.w + lx) * 4 + 3] < 70) continue;
        const dist = Math.hypot((lx / r.w - 0.5) * 1.15, (ly / r.h - 0.58) * 1.05);
        const tex = this.texSmokeList[Math.floor(Math.random() * this.texSmokeList.length)];
        const sp = new PIXI.Sprite(tex);
        sp.anchor.set(0.5);
        sp.position.set(r.x + lx, r.y + ly);
        const sc = 0.24 + Math.random() * 0.28;
        sp.scale.set(sc);
        sp.tint = Math.random() < 0.5 ? 0xdcb47c : 0xc89a64;
        sp.rotation = Math.random() * 6.28;
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp,
          zoneId: zoneRec.id,
          isDust: true,
          vx: 8 + Math.random() * 14,
          vy: -8 - Math.random() * 12,
          gravity: 0,
          life: 0,
          maxLife: 1.05 + Math.random() * 0.55,
          delay: Math.min(0.75, dist * 0.65) + Math.random() * 0.14,
          baseScale: sc,
          maxAlpha: 0.12 + Math.random() * 0.08,
          wobble: Math.random() * 6.28,
        });
        dSpawned++;
      }

      // 2. Fine wind-drifting gold-leaf ember motes synchronized with the expanding reveal wavefront
      const count = 150;
      let spawned = 0, tries = 0;
      const palette = [0xffe7a8, 0xf7c25e, 0xe89c38, 0xd87e28];
      while (spawned < count && tries < count * 5) {
        tries++;
        const lx = Math.floor(Math.random() * r.w);
        const ly = Math.floor(Math.random() * r.h);
        if (zoneRec.alphaData[(ly * r.w + lx) * 4 + 3] < 45) continue;
        const dist = Math.hypot((lx / r.w - 0.5) * 1.15, (ly / r.h - 0.58) * 1.05);
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(r.x + lx, r.y + ly);
        // Tiny crisp 2px-5px fine ember motes (never fat round orbs!)
        const sc = 0.13 + Math.random() * 0.21;
        sp.scale.set(sc * 0.85, sc * (1.05 + Math.random() * 0.45));
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp,
          zoneId: zoneRec.id,
          isDust: false,
          vx: 10 + (Math.random() - 0.35) * 28,
          vy: -18 - Math.random() * 34,
          gravity: 0,
          life: 0,
          maxLife: 0.72 + Math.random() * 0.72,
          delay: Math.min(0.82, dist * 0.68) + Math.random() * 0.16,
          baseScale: sc,
          maxAlpha: 0.48 + Math.random() * 0.42,
          wobble: Math.random() * 6.28,
        });
        spawned++;
      }
    }

    _spawnSmokePuff(origin, opts) {
      const tex = this.texSmokeList[Math.floor(Math.random() * this.texSmokeList.length)];
      const sp = new PIXI.Sprite(tex);
      sp.anchor.set(0.5);
      const spread = opts.spreadPx || 4;
      const sx = origin.u * this.W + (Math.random() - 0.5) * spread;
      const sy = origin.v * this.H - 2;
      sp.position.set(sx, sy);
      const scaleMult = (origin.scale || 1.0) * (opts.scale || 1.0);
      const initSc = (0.11 + Math.random() * 0.06) * scaleMult;
      sp.scale.set(initSc);
      sp.alpha = 0;
      sp.rotation = Math.random() * 6.28;
      this.smokeLayer.addChild(sp);
      this._smokePuffs.push({
        sp,
        zoneId: opts.zoneId,
        vx: (11 + Math.random() * 10) * (origin.driftX || opts.driftX || 0.42),
        vy: -(opts.riseSpeed || 13) * (0.82 + Math.random() * 0.36),
        rotSpeed: (Math.random() - 0.5) * 0.42,
        life: 0,
        maxLife: (opts.maxLife || 5.2) * (0.82 + Math.random() * 0.36),
        initSc,
        endSc: initSc * (opts.expand || 3.8 + Math.random() * 1.4),
        maxAlpha: (opts.maxAlpha || 0.12) * (0.82 + Math.random() * 0.36),
        curlAmp: opts.curlAmp || 7.5,
        underglow: !!opts.underglow,
        phase: Math.random() * 6.28,
      });
    }

    _spawnBrazierEmber(zoneId, u, v, isForge) {
      const sp = new PIXI.Sprite(this.texSpark);
      sp.anchor.set(0.5);
      sp.blendMode = PIXI.BLEND_MODES.ADD;
      sp.position.set(u * this.W + (Math.random() - 0.5) * 8, v * this.H);
      const sc = isForge ? (0.12 + Math.random() * 0.09) : (0.09 + Math.random() * 0.07);
      sp.scale.set(sc * 0.8, sc * 1.15);
      sp.tint = isForge ? 0xff7a24 : 0xffbe48;
      sp.alpha = 0;
      this.sparkLayer.addChild(sp);
      this._sparks.push({
        sp,
        zoneId,
        isDust: false,
        vx: 5 + (Math.random() - 0.35) * 14,
        vy: -14 - Math.random() * 16,
        gravity: 0,
        life: 0,
        maxLife: 0.72 + Math.random() * 0.62,
        delay: 0,
        baseScale: sc,
        maxAlpha: isForge ? 0.62 : 0.44,
        wobble: Math.random() * 6.28,
      });
    }

    _spawnAnvilSparks(anvil) {
      // Crisp parabolic hammer-strike spark shower at bronze foundry anvil
      const n = 7 + Math.floor(Math.random() * 4);
      const palette = [0xfff0b8, 0xffbd48, 0xff7c24];
      for (let i = 0; i < n; i++) {
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(anvil.u * this.W + (Math.random() - 0.5) * 4, anvil.v * this.H);
        const sc = 0.09 + Math.random() * 0.08;
        sp.scale.set(sc * 0.75, sc * 1.35);
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        const angle = -Math.PI * (0.20 + Math.random() * 0.60);
        const spd = 22 + Math.random() * 34;
        this._sparks.push({
          sp,
          zoneId: 'industry',
          isDust: false,
          vx: Math.cos(angle) * spd,
          vy: Math.sin(angle) * spd,
          gravity: 82,
          life: 0,
          maxLife: 0.42 + Math.random() * 0.34,
          delay: Math.random() * 0.05,
          baseScale: sc,
          maxAlpha: 0.82,
          wobble: Math.random() * 6.28,
        });
      }
    }

    _spawnJettyRipple(jetty) {
      const sp = new PIXI.Sprite(this.texRipple);
      sp.anchor.set(0.5);
      sp.position.set(
        jetty.u * this.W + (Math.random() - 0.5) * 5,
        jetty.v * this.H + (Math.random() - 0.5) * 3
      );
      const initSc = (0.30 + Math.random() * 0.10) * (jetty.scale || 1.0);
      sp.scale.set(initSc);
      sp.alpha = 0;
      this.rippleLayer.addChild(sp);
      this._ripples.push({
        sp,
        life: 0,
        maxLife: 2.6 + Math.random() * 0.8,
        initSc,
        endSc: initSc * (2.8 + Math.random() * 0.7),
        maxAlpha: 0.24 + Math.random() * 0.08,
      });
    }

    // =========================================================================
    // Main 60FPS Update & Render Loop
    // =========================================================================
    step(dtSec, skipRender) {
      this.elapsed += dtSec;

      // 1. Advance Zone 1.2s Reveal Animations
      for (const z of this.zoneOrder) {
        if (!z.animating) continue;
        z.animElapsed += dtSec;
        const raw = Math.min(1, z.animElapsed / z.animDuration);
        const smooth = raw * raw * (3 - 2 * raw);
        z.progress = z.animDir > 0 ? smooth : (1 - smooth);
        this.dirtyComposite = true;
        if (raw >= 1) {
          z.progress = z.animDir > 0 ? 1.0 : 0.0;
          z.animating = false;
        }
      }

      if (this.dirtyComposite && !skipRender) {
        this.rebuildCompositeBuffers();
      }

      // 2. Evaluate Time-of-Day Atmosphere
      const tod = evalTimeOfDay(this.state.hour);
      this.litUniforms.uTime = this.elapsed;
      this.litUniforms.uSunDir.set(tod.sunDir);
      this.litUniforms.uKeyTint.set(tod.keyTint);
      this.litUniforms.uShadowTint.set(tod.shadowTint);
      this.litUniforms.uRimColor.set(tod.rimColor);
      this.litUniforms.uRimStrength = tod.rimStrength;
      this.litUniforms.uFogColor.set(tod.fogColor);
      this.litUniforms.uFogStrength = tod.fogStrength;
      this.litUniforms.uNightFactor = tod.nightFactor;
      this.litUniforms.uCloudStrength = tod.cloudStrength;

      this.postUniforms.uBloomStrength = lerp(0.04, 0.34, tod.nightFactor);

      // 3. Populate ONLY Unlocked/Revealing Zones' Dynamic Point Lights (0 ghost lights, 0 noon flood!)
      let lCount = 0;
      for (const z of this.zoneOrder) {
        if (z.progress <= 0.01) continue;
        const zLights = z.meta.pointLights || [];
        for (let i = 0; i < zLights.length && lCount < 16; i++) {
          const l = zLights[i];
          const isForge = l.kind === 'forge';
          const isBrazier = l.kind === 'brazier' || l.kind === 'beacon';
          const todWeight = isForge
            ? lerp(0.06, 1.15, smoothstepJS(0.18, 0.90, tod.nightFactor))
            : isBrazier
              ? smoothstepJS(0.28, 0.88, tod.nightFactor)
              : smoothstepJS(0.40, 0.92, tod.nightFactor);
          const flick = 1.0 + (l.flicker || 0.1) * (
            Math.sin(this.elapsed * (4.8 + lCount * 1.1) + lCount * 2.1) * 0.65 +
            Math.sin(this.elapsed * (11.2 + lCount * 0.8)) * 0.35
          );
          const intensity = l.intensity * todWeight * flick * z.progress;
          this.lightPosRad[lCount * 4 + 0] = l.u;
          this.lightPosRad[lCount * 4 + 1] = l.v;
          this.lightPosRad[lCount * 4 + 2] = l.radius;
          this.lightPosRad[lCount * 4 + 3] = isForge ? 2 : (isBrazier ? 1 : 0);
          this.lightColInt[lCount * 4 + 0] = l.color[0];
          this.lightColInt[lCount * 4 + 1] = l.color[1];
          this.lightColInt[lCount * 4 + 2] = l.color[2];
          this.lightColInt[lCount * 4 + 3] = intensity;
          lCount++;
        }
      }
      this.litUniforms.uLightCount = lCount;

      // 4. Update Zero-Spoiler Hover Highlight Smoothly
      const hoveredRec = this.state.hoveredZoneId ? this.zones.get(this.state.hoveredZoneId) : null;
      const targetHover = (hoveredRec && hoveredRec.unlocked && hoveredRec.progress > 0.6) ? 1.0 : 0.0;
      this.state.hoverStrength = lerp(this.state.hoverStrength, targetHover, Math.min(1, dtSec * 12));
      this.litUniforms.uHoverActive = this.state.hoverStrength;
      if (hoveredRec) {
        this.litUniforms.uHoverMask = hoveredRec.textures.albedo;
        this.litUniforms.uHoverRect = hoveredRec.rectNorm;
      }
      this.litUniforms.uHoverPulse = 0.88 + 0.12 * Math.sin(this.elapsed * 3.6);

      const cenRec = this.zones.get('center');
      const cenProg = cenRec ? cenRec.progress : 0;
      const indRec = this.zones.get('industry');
      const indProg = indRec ? indRec.progress : 0;
      const riverRec = this.zones.get('river');
      const riverProgress = riverRec ? riverRec.progress : 0;

      // 5. Update River Merchant Fleet & Depth-Occluded V-Wakes (ONLY when 'river' is unlocked!)
      const route = riverRec && riverRec.meta.fx ? riverRec.meta.fx.shipRoute : null;
      if (route && this._ships.length) {
        for (const s of this._ships) {
          if (riverProgress > 0.02 && !this.state.pausedActors) {
            // Subtle rhythmic bronze-galley oar-stroke speed surge
            const oarSurge = 1.0 + 0.14 * Math.sin(this.elapsed * 2.5 + s.phase);
            s.u += s.speed * oarSurge * dtSec;
            if (s.u > 0.985) s.u = 0.015;
            if (s.u < 0.015) s.u = 0.985;
          }
          const pt = sampleRoute(route, s.u);
          const dirSign = Math.sign(s.speed) || 1;
          const uAhead = Math.max(0.001, Math.min(0.999, s.u + dirSign * 0.022));
          const uBehind = Math.max(0.001, Math.min(0.999, s.u - dirSign * 0.022));
          const ptAhead = sampleRoute(route, uAhead);
          const ptBehind = sampleRoute(route, uBehind);
          const dxPx = (ptAhead.u - ptBehind.u) * this.W;
          const dyPx = (ptAhead.v - ptBehind.v) * this.H;
          const hLen = Math.hypot(dxPx, dyPx) || 1.0;

          const sc = pt.scale * s.sizeMult;
          const bobPx = Math.sin(this.elapsed * 2.2 + s.phase) * 1.45;
          const wPx = s.baseW * sc;
          const hPx = s.baseH * sc;
          const wakeWPx = s.wakeW * sc;
          const wakeHPx = s.wakeH * sc;

          // Smooth spline-end fade prevents abrupt teleport pop at river horizon/edge
          const edgeFade = smoothstepJS(0.015, 0.085, s.u) * smoothstepJS(0.985, 0.915, s.u);
          const shipOpacity = smoothstepJS(0.15, 0.85, riverProgress) * edgeFade;
          const visible = riverProgress > 0.02 && shipOpacity > 0.005;

          s.mesh.visible = visible;
          s.mesh.scale.set(sc);
          s.mesh.position.set(pt.u * this.W, pt.v * this.H + bobPx);
          s.mesh.zIndex = Math.round((1.0 - pt.depth) * 10000);

          s.uniforms.uScenePos[0] = pt.u;
          s.uniforms.uScenePos[1] = pt.v + bobPx / this.H;
          s.uniforms.uSceneSize[0] = wPx / this.W;
          s.uniforms.uSceneSize[1] = hPx / this.H;
          s.uniforms.uWaterDepth = pt.depth;
          s.uniforms.uFlipX = dxPx >= 0 ? -1.0 : 1.0;
          s.uniforms.uOpacity = shipOpacity;
          s.uniforms.uNightFactor = tod.nightFactor;
          s.uniforms.uTime = this.elapsed;

          s.wakeMesh.visible = visible;
          s.wakeMesh.scale.set(sc);
          s.wakeMesh.position.set(pt.u * this.W, pt.v * this.H + 1.5);
          s.wakeUniforms.uScenePos[0] = pt.u;
          s.wakeUniforms.uScenePos[1] = pt.v + 1.5 / this.H;
          s.wakeUniforms.uSceneSize[0] = wakeWPx / this.W;
          s.wakeUniforms.uSceneSize[1] = wakeHPx / this.H;
          s.wakeUniforms.uHeading[0] = dxPx / hLen;
          s.wakeUniforms.uHeading[1] = dyPx / hLen;
          s.wakeUniforms.uOpacity = shipOpacity;
          s.wakeUniforms.uNightFactor = tod.nightFactor;
          s.wakeUniforms.uTime = this.elapsed;
        }
      }

      // 6. Harbor Jetty Lapping Ripples (ONLY when 'river' is unlocked!)
      if (riverProgress > 0.5 && riverRec.meta.fx && riverRec.meta.fx.jetties) {
        this._rippleTimer += dtSec;
        if (this._rippleTimer >= 0.72) {
          this._rippleTimer = 0;
          const jetties = riverRec.meta.fx.jetties;
          const j = jetties[Math.floor(Math.random() * jetties.length)];
          this._spawnJettyRipple(j);
        }
      }
      const ripR = Math.round(lerp(lerp(156, 178, tod.rimStrength), 58, tod.nightFactor));
      const ripG = Math.round(lerp(lerp(186, 154, tod.rimStrength), 86, tod.nightFactor));
      const ripB = Math.round(lerp(lerp(182, 128, tod.rimStrength), 120, tod.nightFactor));
      const rippleTint = (ripR << 16) | (ripG << 8) | ripB;
      for (let i = this._ripples.length - 1; i >= 0; i--) {
        const rp = this._ripples[i];
        rp.life += dtSec;
        if (rp.life >= rp.maxLife || riverProgress <= 0.02) {
          this.rippleLayer.removeChild(rp.sp);
          rp.sp.destroy();
          this._ripples.splice(i, 1);
          continue;
        }
        const t = rp.life / rp.maxLife;
        rp.sp.scale.set(lerp(rp.initSc, rp.endSc, Math.pow(t, 0.78)));
        rp.sp.alpha = rp.maxAlpha * smoothstepJS(0.0, 0.18, t) * (1.0 - smoothstepJS(0.32, 1.0, t)) * riverProgress;
        rp.sp.tint = rippleTint;
      }

      // 7. Multi-Source Curling Painterly Smoke Plumes (Smelter Chimneys + Watchtower Beacon + Braziers)
      if (indProg > 0.35 && indRec.meta.fx && indRec.meta.fx.chimneys) {
        this._smokeTimer += dtSec;
        if (this._smokeTimer >= 0.12) {
          this._smokeTimer = 0;
          for (const ch of indRec.meta.fx.chimneys) {
            if (Math.random() < 0.84) {
              this._spawnSmokePuff(ch, {
                zoneId: 'industry',
                scale: 1.08,
                riseSpeed: 13.5,
                maxLife: 5.8,
                expand: 4.2,
                maxAlpha: 0.145,
                curlAmp: 8.5,
                spreadPx: 4,
                underglow: true,
              });
            }
          }
        }
      }

      if (riverProgress > 0.35 && riverRec.meta.fx && riverRec.meta.fx.beacon) {
        this._beaconSmokeTimer += dtSec;
        if (this._beaconSmokeTimer >= 0.16) {
          this._beaconSmokeTimer = 0;
          this._spawnSmokePuff(riverRec.meta.fx.beacon, {
            zoneId: 'river',
            scale: 0.86,
            riseSpeed: 14.5,
            maxLife: 5.4,
            expand: 3.8,
            maxAlpha: 0.145,
            curlAmp: 9.2,
            spreadPx: 3,
            underglow: true,
          });
        }
      }

      this._brazierSmokeTimer += dtSec;
      if (this._brazierSmokeTimer >= 0.28) {
        this._brazierSmokeTimer = 0;
        if (riverProgress > 0.45 && riverRec.meta.fx && riverRec.meta.fx.braziers) {
          const bz = riverRec.meta.fx.braziers[Math.floor(Math.random() * riverRec.meta.fx.braziers.length)];
          this._spawnSmokePuff(bz, {
            zoneId: 'river',
            scale: 0.44,
            driftX: 0.38,
            riseSpeed: 10.5,
            maxLife: 3.0,
            expand: 2.9,
            maxAlpha: 0.068,
            curlAmp: 5.0,
            spreadPx: 2.5,
            underglow: true,
          });
        }
        if (cenProg > 0.45 && cenRec.meta.fx && cenRec.meta.fx.braziers) {
          const bz = cenRec.meta.fx.braziers[Math.floor(Math.random() * cenRec.meta.fx.braziers.length)];
          this._spawnSmokePuff(bz, {
            zoneId: 'center',
            scale: 0.38,
            driftX: 0.44,
            riseSpeed: 10.0,
            maxLife: 2.9,
            expand: 2.7,
            maxAlpha: 0.062,
            curlAmp: 4.8,
            spreadPx: 2.0,
            underglow: true,
          });
        }
      }

      // Moderate Reinhard-safe smoke palette (never clips white on decodeHDR!)
      const smokeR = Math.round(lerp(lerp(144, 158, tod.rimStrength), 38, tod.nightFactor));
      const smokeG = Math.round(lerp(lerp(136, 118, tod.rimStrength), 48, tod.nightFactor));
      const smokeB = Math.round(lerp(lerp(128, 96, tod.rimStrength), 72, tod.nightFactor));
      const glowR  = Math.round(lerp(smokeR, 178, smoothstepJS(0.25, 0.85, tod.nightFactor)));
      const glowG  = Math.round(lerp(smokeG,  88, smoothstepJS(0.25, 0.85, tod.nightFactor)));
      const glowB  = Math.round(lerp(smokeB,  42, smoothstepJS(0.25, 0.85, tod.nightFactor)));

      for (let i = this._smokePuffs.length - 1; i >= 0; i--) {
        const p = this._smokePuffs[i];
        const zRec = this.zones.get(p.zoneId);
        const zProg = zRec ? zRec.progress : 0;
        p.life += dtSec;
        if (p.life >= p.maxLife || zProg <= 0.02) {
          this.smokeLayer.removeChild(p.sp);
          p.sp.destroy();
          this._smokePuffs.splice(i, 1);
          continue;
        }
        const t = p.life / p.maxLife;
        // Layered sinusoidal valley-breeze curl turbulence (organic continuous ribbon!)
        const windShear = 1.0 + t * 0.72;
        const curlX = Math.sin(this.elapsed * 1.45 + t * 4.8 + p.phase) * p.curlAmp * (0.4 + t * 0.8);
        const curlY = Math.cos(this.elapsed * 1.10 + t * 3.5 + p.phase) * 2.2;
        p.sp.x += (p.vx * windShear + curlX) * dtSec;
        p.sp.y += (p.vy * (1.0 - t * 0.25) + curlY) * dtSec;
        p.sp.rotation += p.rotSpeed * dtSec;
        const sc = lerp(p.initSc, p.endSc, Math.pow(t, 0.76));
        p.sp.scale.set(sc * (1.0 + t * 0.18), sc * (1.0 - t * 0.08));
        const fadeIn = smoothstepJS(0.0, 0.14, t);
        const fadeOut = 1.0 - smoothstepJS(0.36, 1.0, t);
        p.sp.alpha = p.maxAlpha * fadeIn * fadeOut * zProg;

        // Warm firelight underglow near plume mouth at dusk & night
        const uMix = (p.underglow && t < 0.28) ? (1.0 - t / 0.28) * smoothstepJS(0.28, 0.88, tod.nightFactor) : 0.0;
        const r = Math.round(lerp(smokeR, glowR, uMix));
        const g = Math.round(lerp(smokeG, glowG, uMix));
        const b = Math.round(lerp(smokeB, glowB, uMix));
        p.sp.tint = (r << 16) | (g << 8) | b;
      }

      // 8. Live Embers & Blacksmith Anvil Hammer Spark Showers
      this._emberTimer += dtSec;
      if (this._emberTimer >= 0.17) {
        this._emberTimer = 0;
        if (indProg > 0.6 && indRec.meta.fx && indRec.meta.fx.furnaces) {
          const f = indRec.meta.fx.furnaces[Math.floor(Math.random() * indRec.meta.fx.furnaces.length)];
          this._spawnBrazierEmber('industry', f.u, f.v, true);
        }
        if (cenProg > 0.6 && cenRec.meta.fx && cenRec.meta.fx.braziers && Math.random() < 0.50) {
          const b = cenRec.meta.fx.braziers[Math.floor(Math.random() * cenRec.meta.fx.braziers.length)];
          this._spawnBrazierEmber('center', b.u, b.v, false);
        }
        if (riverProgress > 0.6 && riverRec.meta.fx && riverRec.meta.fx.beacon && Math.random() < 0.60) {
          const bc = riverRec.meta.fx.beacon;
          this._spawnBrazierEmber('river', bc.u, bc.v, true);
        }
      }

      if (indProg > 0.6 && indRec.meta.fx && indRec.meta.fx.anvils && indRec.meta.fx.anvils.length) {
        this._anvilTimer += dtSec;
        if (this._anvilTimer >= 2.2) {
          this._anvilTimer = 0;
          const anvils = indRec.meta.fx.anvils;
          this._spawnAnvilSparks(anvils[Math.floor(Math.random() * anvils.length)]);
        }
      }

      for (let i = this._sparks.length - 1; i >= 0; i--) {
        const p = this._sparks[i];
        const zRec = p.zoneId ? this.zones.get(p.zoneId) : null;
        if (zRec && !zRec.unlocked && zRec.progress <= 0.02) {
          this.sparkLayer.removeChild(p.sp);
          p.sp.destroy();
          this._sparks.splice(i, 1);
          continue;
        }
        if (p.delay > 0) {
          p.delay -= dtSec;
          p.sp.visible = false;
          continue;
        }
        p.sp.visible = true;
        p.life += dtSec;
        if (p.life >= p.maxLife) {
          this.sparkLayer.removeChild(p.sp);
          p.sp.destroy();
          this._sparks.splice(i, 1);
          continue;
        }
        const t = p.life / p.maxLife;
        if (p.isDust) {
          p.sp.x += p.vx * dtSec;
          p.sp.y += p.vy * dtSec;
          p.sp.rotation += 0.25 * dtSec;
          p.sp.scale.set(p.baseScale * (1.0 + t * 1.45));
          p.sp.alpha = (p.maxAlpha || 0.14) * smoothstepJS(0.0, 0.22, t) * (1.0 - smoothstepJS(0.42, 1.0, t));
        } else if (p.gravity > 0) {
          // Ballistic parabolic anvil spark arc
          p.vy += p.gravity * dtSec;
          p.sp.x += p.vx * dtSec;
          p.sp.y += p.vy * dtSec;
          p.sp.rotation = Math.atan2(p.vy, p.vx) + Math.PI * 0.5;
          const s = p.baseScale * (1.0 - t * 0.55);
          p.sp.scale.set(s * 0.72, s * 1.45);
          p.sp.alpha = (p.maxAlpha || 0.80) * (1.0 - smoothstepJS(0.35, 1.0, t));
        } else {
          const curVx = p.vx + Math.sin(this.elapsed * 4.8 + p.wobble) * 14;
          const curVy = p.vy * (1.0 - t * 0.28);
          p.sp.x += curVx * dtSec;
          p.sp.y += curVy * dtSec;
          // Align fine ember streak cleanly along drift velocity
          p.sp.rotation = Math.atan2(curVy, curVx) + Math.PI * 0.5;
          const s = p.baseScale * (1.0 - t * 0.45);
          p.sp.scale.set(s * 0.85, s * 1.25);
          const twinkle = 0.72 + 0.28 * Math.sin(this.elapsed * 14.0 + p.wobble * 3.0);
          p.sp.alpha = (p.maxAlpha || 0.75) * twinkle * smoothstepJS(0.0, 0.12, t) * (1.0 - smoothstepJS(0.45, 1.0, t));
        }
      }

      // 9. Live Dancing Painterly Fire Tongues (Furnaces, Braziers, Watchtower Beacon)
      for (const fl of this._flames) {
        const zRec = this.zones.get(fl.zoneId);
        const zProg = zRec ? zRec.progress : 0;
        const vis = zProg > 0.12;
        fl.outer.visible = vis;
        fl.core.visible = vis;
        if (!vis) continue;

        const f1 = Math.sin(this.elapsed * 8.6 + fl.phase);
        const f2 = Math.sin(this.elapsed * 14.3 + fl.phase * 1.9);
        const sway = (f1 * 0.14 + f2 * 0.08) + 0.09; // gentle rightward canyon breeze lean
        const stretchY = 1.0 + f1 * 0.16 + f2 * 0.10;
        const stretchX = 1.0 - f1 * 0.08;
        const dayVis = (fl.kind === 'forge')
          ? lerp(0.24, 0.76, smoothstepJS(0.22, 0.88, tod.nightFactor))
          : lerp(0.14, 0.72, smoothstepJS(0.26, 0.88, tod.nightFactor));
        const a = dayVis * smoothstepJS(0.12, 0.75, zProg) * (0.88 + 0.12 * f2);

        fl.outer.position.set(fl.baseX + sway * 2.2, fl.baseY);
        fl.outer.scale.set(fl.scale * stretchX, fl.scale * stretchY);
        fl.outer.rotation = sway * 0.65;
        fl.outer.alpha = a;

        fl.core.position.set(fl.baseX + sway * 1.4, fl.baseY + 0.8);
        fl.core.scale.set(fl.scale * 0.56 * stretchX, fl.scale * 0.64 * (1.0 + f2 * 0.15));
        fl.core.rotation = sway * 0.45;
        fl.core.alpha = a * 0.82;
      }

      // 10. Fluttering Royal Citadel Pennants (strictly on 'center' unlock, naturally lit by ToD)
      if (this._banners.length) {
        const bBright = lerp(1.0, 0.28, tod.nightFactor);
        const poleCol = (
          (Math.round(92 * tod.keyTint[0] * bBright) << 16) |
          (Math.round(74 * tod.keyTint[1] * bBright) << 8) |
           Math.round(58 * tod.keyTint[2] * bBright)
        );
        for (const bn of this._banners) {
          const vis = cenProg > 0.25;
          bn.gfx.visible = vis;
          if (!vis) continue;
          const s = bn.scale;
          const w1 = Math.sin(this.elapsed * 5.2 + bn.phase) * 1.4 * s;
          const w2 = Math.sin(this.elapsed * 5.2 - 1.3 + bn.phase) * 2.4 * s;
          const baseRGB = bn.isCrimson ? [174, 46, 34] : [206, 152, 54];
          const cr = Math.min(255, Math.round(baseRGB[0] * Math.min(1.1, tod.keyTint[0]) * bBright));
          const cg = Math.min(255, Math.round(baseRGB[1] * Math.min(1.1, tod.keyTint[1]) * bBright));
          const cb = Math.min(255, Math.round(baseRGB[2] * Math.min(1.1, tod.keyTint[2]) * bBright + tod.nightFactor * 18));
          const clothCol = (cr << 16) | (cg << 8) | cb;
          const alpha = smoothstepJS(0.25, 0.85, cenProg) * 0.92;

          const g = bn.gfx;
          g.clear();
          // Tiny timber/bronze banner mast
          g.lineStyle(1.1 * s, poleCol, alpha);
          g.moveTo(0, 0);
          g.lineTo(0, -10.5 * s);
          // Waving tapered royal pennant cloth fluttering downwind (+X)
          g.lineStyle(0);
          g.beginFill(clothCol, alpha);
          g.moveTo(0.4, -10.2 * s);
          g.lineTo(6.0 * s, -9.5 * s + w1 * 0.7);
          g.lineTo(12.2 * s, -8.3 * s + w2);
          g.lineTo(6.2 * s, -6.5 * s + w1 * 0.85);
          g.lineTo(0.4, -6.2 * s);
          g.closePath();
          g.endFill();
        }
      }

      // 11. Always-On Soaring Canyon Birds (graceful thermals in day/dusk, 0% at night!)
      const birdVis = 1.0 - smoothstepJS(0.46, 0.78, tod.nightFactor);
      if (this._birds.length) {
        const br = Math.round(lerp(56, 36, tod.nightFactor));
        const bg = Math.round(lerp(48, 34, tod.nightFactor));
        const bb = Math.round(lerp(46, 44, tod.nightFactor));
        const birdCol = (br << 16) | (bg << 8) | bb;
        for (const bd of this._birds) {
          if (birdVis <= 0.01) {
            bd.gfx.visible = false;
            continue;
          }
          bd.gfx.visible = true;
          const ang = this.elapsed * bd.speed + bd.phase;
          const bx = (bd.cx + Math.cos(ang) * bd.rx) * this.W;
          const by = (bd.cy + Math.sin(ang) * bd.ry) * this.H;
          const vx = -Math.sin(ang) * bd.rx * bd.speed;
          // Alternate lazy soaring glide and gentle rhythmic wingbeats
          const glideWave = Math.sin(this.elapsed * 0.62 + bd.phase * 1.7);
          const wingY = (glideWave > -0.10)
            ? Math.sin(this.elapsed * bd.flapFreq + bd.phase) * bd.size * 0.58
            : -bd.size * 0.24;
          const span = bd.size * (0.85 + 0.15 * Math.abs(Math.cos(ang)));
          const tilt = (vx >= 0 ? 1 : -1) * 0.12;

          const g = bd.gfx;
          g.clear();
          g.position.set(bx, by);
          g.rotation = tilt;
          g.lineStyle(1.15, birdCol, 0.58 * birdVis);
          g.moveTo(-span, wingY);
          g.quadraticCurveTo(-span * 0.45, -bd.size * 0.36, 0, 0);
          g.quadraticCurveTo( span * 0.45, -bd.size * 0.36, span, wingY);
        }
      }

      const zoomDamp = 1.0 - smoothstepJS(1.35, 2.05, this.state.zoom);
      this.state.parallaxCur[0] = lerp(this.state.parallaxCur[0], this.state.parallaxTarget[0] * zoomDamp, Math.min(1, dtSec * 5.5));
      this.state.parallaxCur[1] = lerp(this.state.parallaxCur[1], this.state.parallaxTarget[1] * zoomDamp, Math.min(1, dtSec * 5.5));
      this.postUniforms.uParallax[0] = this.state.parallaxCur[0] * 0.0082;
      this.postUniforms.uParallax[1] = this.state.parallaxCur[1] * 0.0052;

      if (!skipRender) {
        this.app.renderer.render(this.offscreenStage, { renderTexture: this.rt.sceneHDR, clear: true });
      }

      this._fpsFrames++;
      const now = performance.now();
      if (now - this._fpsLast >= 450) {
        if (this.onFps && this._fpsFrames >= 2) {
          this.onFps(Math.round((this._fpsFrames * 1000) / (now - this._fpsLast)));
        }
        this._fpsFrames = 0;
        this._fpsLast = now;
      }
    }

    focusBridgeWithShip(shipU) {
      const riverRec = this.zones.get('river');
      if (!riverRec) return;
      if (!riverRec.unlocked) {
        this.setZoneUnlocked('river', true, { instant: true });
      }
      const fx = riverRec.meta.fx || {};
      const focus = fx.bridgeFocusUV || [0.435, 0.755];
      const zoom = fx.bridgeMacroZoom || 2.2;
      this.state.parallaxTarget = [0, 0];
      this.state.parallaxCur = [0, 0];
      if (this._ships.length) {
        this.state.pausedActors = true;
        this._ships[0].u = (typeof shipU === 'number') ? shipU : (fx.bridgeShipU || 0.340);
        this._ships[0].speed = Math.abs(this._ships[0].speed);
      }
      this.focusUV(focus[0], focus[1], zoom);
      this.step(0.016, false);
    }

    /** Seed continuous smoke plumes, jetty ripples & ambient sparks immediately for deterministic captures */
    warmupEffects(steps = 60) {
      const prevPaused = this.state.pausedActors;
      this.state.pausedActors = true;
      for (let i = 0; i < steps; i++) {
        this.step(0.08, true);
      }
      this.state.pausedActors = prevPaused;
      this.step(0.016, false);
    }
  }

  global.StarfirePainterlyZoneEngine = PainterlyZoneEngine;
})(window);
