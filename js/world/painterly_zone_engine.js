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
    uniform float uIsOcean;     // 0.0=land (gold starfire), 1.0=ocean (cyan bioluminescence)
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
      vec3 revealEdgeCol = mix(vec3(0.88, 0.66, 0.28), vec3(0.14, 0.84, 0.96), step(0.5, uIsOcean));

      if (uMode == 0) {
        // Albedo + delicate antique-gold (land) or cyan bio-lum (ocean) reveal dust shimmer
        vec3 col = mix(prev.rgb, zt.rgb, a);
        col += revealEdgeCol * (edgeBand * zt.a * 0.22);
        gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
      } else if (uMode == 1) {
        // Normal: smooth vector blend & re-normalize
        vec3 nPrev = prev.rgb * 2.0 - 1.0;
        vec3 nZone = zt.rgb * 2.0 - 1.0;
        vec3 nOut = normalize(mix(nPrev, nZone, a));
        gl_FragColor = vec4(nOut * 0.5 + 0.5, 1.0);
      } else if (uMode == 2) {
        // Emissive: strictly weighted by reveal alpha + delicate dust glint
        vec3 emi = mix(prev.rgb, zt.rgb, a);
        vec3 emiEdge = mix(vec3(0.95, 0.65, 0.22), vec3(0.12, 0.88, 0.98), step(0.5, uIsOcean));
        emi += emiEdge * (edgeBand * zt.a * 0.18);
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
  // 3. PAINTERLY-FRIENDLY REAL-TIME DAY/NIGHT + WIND SWAY + HEAT HAZE + WATER
  //    + L3 60FPS PHYSICAL MICRO-MOTION + DUAL-TRACK LAND/OCEAN SHADER MODE
  // =========================================================================
  const PAINTERLY_LIT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uAlbedo;
    uniform sampler2D uDepth;
    uniform sampler2D uNormal;
    uniform sampler2D uEmissive;
    uniform sampler2D uWaterMask;
    uniform sampler2D uWindMask;
    uniform sampler2D uHoverMask;

    uniform vec2  uResolution;
    uniform float uTime;
    uniform int   uDebugView;     // 0=Final, 1=Albedo, 2=Depth, 3=Normal, 4=Emissive, 5=Water, 6=Wind
    uniform float uIsOcean;       // 0.0=land, 1.0=ocean (100% cool bioluminescent pipeline, warm_pct=0.0000%)

    // Time-of-Day Painterly Atmosphere Uniforms
    uniform vec3  uSunRefDir;     // Painting's baked daylight sun direction
    uniform vec3  uSunDir;        // Live sun/moon direction
    uniform vec3  uKeyTint;       // Overall painterly key color multiplier
    uniform vec3  uShadowTint;    // Deep valley / abyssal shadow color bias
    uniform vec3  uRimColor;      // Directional raking highlight color
    uniform float uRimStrength;   // Strength of normal-guided raking relighting
    uniform vec3  uFogColor;      // Atmospheric perspective haze / abyssal depth fog color
    uniform float uFogStrength;   // Haze intensity toward distant mountains / trench
    uniform float uNightFactor;   // 0=Day, 0.5=Dusk, 1=Deep Night
    uniform float uCloudStrength; // Gentle drifting cloud shadows / surface caustic shadows
    uniform float uDepthGateWidth;// 0.038 in L2 valley, 0.16 in L3 close-up
    uniform float uSunbeamStrength; // Subtle diagonal sunlit dust / underwater caustic shafts (L3 only)

    // Zone-Owned Dynamic Point Lights (STRICTLY ONLY unlocked zones!)
    uniform int   uLightCount;
    uniform vec4  uLightPosRad[24];  // xy=uv, z=radius, w=kind (0=window,1=brazier,2=forge)
    uniform vec4  uLightColInt[24];  // rgb=color, w=intensity

    // Zone-Owned Fire / Furnace Heat Haze Sources (ONLY unlocked zones / active L3 furnaces!)
    uniform int   uHeatCount;
    uniform vec4  uHeatSources[24];  // xy=uv, z=radius, w=strength

    // L3 Localized 60fps Physical Micro-Motion Regions (0 distortion, 0 edge bleed!)
    // kind: 1=banner_drape, 2=waterfall_cascade, 3=pendulum_sway, 4=ship_bob, 5=molten_flow
    uniform int   uMotionCount;
    uniform vec4  uMotionRect[6];    // (u0, v0, u1, v1)
    uniform vec4  uMotionParams[6];  // (kind, ampPx, freq, phase)

    // Zero-Spoiler Hover Highlight (ONLY active when hovering an UNLOCKED zone!)
    uniform float uHoverActive;
    uniform vec4  uHoverRect;
    uniform float uHoverPulse;

    ${GLSL_NOISE}

    void main(void) {
      float aspect = uResolution.x / max(uResolution.y, 1.0);
      bool isOcean = (uIsOcean > 0.5);
      bool isL3 = (uDepthGateWidth > 0.08);

      // --- LAYER 1A: Ultra-Subtle Native-Pixel Breeze (delicate sub-pixel sway + rolling wheat light; 0 jelly warp!) ---
      vec2 windInfo = texture2D(uWindMask, vUv).rg;
      float foliageW = windInfo.r;
      float wheatW   = windInfo.g;
      vec2 animUv = vUv;
      float wheatGust = 0.0;

      if (uDebugView == 0 && (foliageW > 0.015 || wheatW > 0.015)) {
        float gust = 0.62 + 0.38 * sin(uTime * 0.62 - vUv.x * 5.2 + vUv.y * 2.0);
        float wAmp = isL3 ? 0.88 : 0.66;
        float fSwayX = sin(uTime * 1.18 + vUv.x * 13.5 + vUv.y * 9.0) * 0.56 * gust;
        float fSwayY = cos(uTime * 0.92 + vUv.x * 10.5 - vUv.y * 7.5) * 0.16 * gust;
        float wWave  = sin(uTime * 1.48 - vUv.x * 21.0 + vUv.y * 7.0) * wAmp * gust;
        float wLift  = cos(uTime * 1.28 - vUv.x * 17.5 + vUv.y * 6.0) * (isL3 ? 0.24 : 0.18) * gust;
        vec2 pxOff = vec2(fSwayX * foliageW + wWave * wheatW, fSwayY * foliageW + wLift * wheatW);
        vec2 candUv = clamp(vUv + pxOff / uResolution, vec2(0.001), vec2(0.999));
        // Prevent pulling neighboring stone wall pixels into swaying foliage/wheat
        vec2 candWind = texture2D(uWindMask, candUv).rg;
        float candW = max(candWind.r, candWind.g);
        animUv = mix(vUv, candUv, smoothstep(0.06, 0.32, candW));
        wheatGust = wheatW * max(0.0, sin(uTime * 1.48 - vUv.x * 21.0 + vUv.y * 7.0)) * gust;
      }

      // --- LAYER 1A2: L3 Localized 60fps Physical Micro-Motion (banners, cranes, moored ship, lantern, waterfalls, molten bronze) ---
      float clothShadeMod = 1.0;
      float waterfallBoost = 0.0;
      float waterfallSplash = 0.0;
      float moltenFlowWave = 0.0;
      float moltenMask = 0.0;
      if (uDebugView == 0 && uMotionCount > 0) {
        for (int i = 0; i < 6; i++) {
          if (i >= uMotionCount) break;
          vec4 mr = uMotionRect[i];
          vec4 mp = uMotionParams[i];
          if (vUv.x < mr.x || vUv.x > mr.z || vUv.y < mr.y || vUv.y > mr.w) continue;
          float lu = (vUv.x - mr.x) / max(mr.z - mr.x, 0.001);
          float lv = (vUv.y - mr.y) / max(mr.w - mr.y, 0.001);
          float kind  = mp.x;
          float ampPx = mp.y;
          float freq  = mp.z;
          float ph    = mp.w;

          if (kind > 0.5 && kind < 1.5) {
            // Kind 1: banner_drape — top rod anchored at lv=0, lower fabric ripples gently in breeze
            float vPin  = smoothstep(0.05, 0.32, lv) * smoothstep(1.0, 0.90, lv);
            float hSoft = smoothstep(0.0, 0.16, lu) * smoothstep(1.0, 0.84, lu);
            float env = vPin * hSoft;
            if (env > 0.005) {
              float w1 = sin(uTime * freq - lv * 7.2 + ph);
              float w2 = sin(uTime * (freq * 1.65) - lv * 13.0 + lu * 3.2 + ph * 1.7) * 0.34;
              float dxPx = (w1 * 0.72 + w2) * ampPx * (0.28 + 0.72 * lv) * env;
              float dyPx = cos(uTime * freq - lv * 6.5 + ph) * (ampPx * 0.18) * lv * env;
              vec2 candUv = clamp(animUv + vec2(-dxPx, dyPx) / uResolution, vec2(0.001), vec2(0.999));
              // Color guard: only warp warm crimson/gold fabric pixels, keeping dark stone alcove rock-solid!
              vec3 cHere = texture2D(uAlbedo, animUv).rgb;
              vec3 cCand = texture2D(uAlbedo, candUv).rgb;
              float clothHere = smoothstep(0.05, 0.17, cHere.r - cHere.b);
              float clothCand = smoothstep(0.05, 0.17, cCand.r - cCand.b);
              float clothGate = min(clothHere, clothCand);
              animUv = mix(animUv, candUv, clothGate);
              clothShadeMod *= (1.0 + cos(uTime * freq - lv * 7.2 + ph) * 0.048 * env * clothGate);
            }
          } else if (kind > 1.5 && kind < 2.5) {
            // Kind 2: waterfall_cascade — accelerated cascading whitewater streaks & splash shimmer (strictly water-masked!)
            float hSoft = smoothstep(0.0, 0.16, lu) * smoothstep(1.0, 0.84, lu);
            float vSoft = smoothstep(0.0, 0.12, lv) * smoothstep(1.0, 0.88, lv);
            waterfallBoost = max(waterfallBoost, hSoft * vSoft * clamp(ampPx * 0.5, 0.4, 1.5));
            float splashZone = smoothstep(0.68, 0.90, lv) * smoothstep(1.0, 0.88, lv) * hSoft;
            waterfallSplash = max(waterfallSplash, splashZone * (0.65 + 0.35 * sin(uTime * (freq * 2.1) + lu * 14.0 + ph)));
          } else if (kind > 2.5 && kind < 3.5) {
            // Kind 3: pendulum_sway — fixed top pivot (pulley/hook at lv=0), gentle restrained pendulum arc below
            float vPend = smoothstep(0.03, 0.18, lv) * smoothstep(1.0, 0.91, lv);
            float hSoft = smoothstep(0.0, 0.16, lu) * smoothstep(1.0, 0.84, lu);
            float env = vPend * hSoft;
            if (env > 0.005) {
              float swing = sin(uTime * freq + ph) * 0.82 + sin(uTime * (freq * 1.93) + ph * 2.1) * 0.18;
              float lever = pow(lv, 0.92);
              float dxPx = swing * ampPx * lever * env;
              float dyPx = abs(swing) * (ampPx * 0.10) * lever * env;
              animUv = clamp(animUv + vec2(-dxPx, dyPx) / uResolution, vec2(0.001), vec2(0.999));
            }
          } else if (kind > 3.5 && kind < 4.5) {
            // Kind 4: ship_bob — gentle moored hull/mast heave & roll on river swell (strictly excludes wooden dock!)
            float hSoft = smoothstep(0.0, 0.10, lu) * smoothstep(1.0, 0.90, lu);
            float vSoft = smoothstep(0.0, 0.08, lv) * smoothstep(1.0, 0.90, lv);
            // Strictly keep foreground wooden dock & right corner piling (u < 0.746, v > 0.695) 100% rigid!
            float dockMask = smoothstep(0.762, 0.734, vUv.x) * smoothstep(0.678, 0.718, vUv.y);
            // Exclude open river water outside hull so surrounding water ripples stay clean
            float wHere = texture2D(uWaterMask, vUv).r;
            float hullAirGuard = 1.0 - smoothstep(0.42, 0.72, wHere);
            float env = hSoft * vSoft * (1.0 - dockMask) * hullAirGuard;
            if (env > 0.005) {
              float heave = sin(uTime * freq + ph);
              float roll  = cos(uTime * (freq * 0.78) + ph * 1.4);
              // Pivot roll gently around waterline v=0.76 -> mast rocks subtly opposite to keel
              float armY = clamp((0.76 - vUv.y) / 0.54, -0.25, 1.0);
              float dxPx = roll * (ampPx * 1.05) * armY * env;
              float dyPx = heave * ampPx * env;
              vec2 candUv = clamp(animUv + vec2(-dxPx, -dyPx) / uResolution, vec2(0.001), vec2(0.999));
              // Never pull pixels from wooden dock or open water into ship hull
              float candDock = smoothstep(0.762, 0.734, candUv.x) * smoothstep(0.678, 0.718, candUv.y);
              float candW = texture2D(uWaterMask, candUv).r;
              float safePull = (1.0 - candDock) * (1.0 - smoothstep(0.45, 0.78, candW));
              animUv = mix(animUv, candUv, safePull);
            }
          } else if (kind > 4.5 && kind < 5.5) {
            // Kind 5: molten_flow — incandescent flowing liquid bronze ripples STRICTLY inside glowing emissive channel!
            vec3 eHere = texture2D(uEmissive, animUv).rgb;
            float isMolten = smoothstep(0.14, 0.44, eHere.r - eHere.b * 0.85);
            if (isMolten > 0.02) {
              float isPour = smoothstep(0.78, 0.85, vUv.y);
              vec2 mDir = normalize(mix(vec2(0.78, 0.62), vec2(0.16, 0.98), isPour));
              float along = dot(vec2(vUv.x * aspect, vUv.y), mDir);
              float crossP = dot(vec2(vUv.x * aspect, vUv.y), vec2(-mDir.y, mDir.x));
              float nFlow1 = vnoise(vec2(along * 46.0 - uTime * (freq * 2.2) + ph, crossP * 32.0));
              float nFlow2 = vnoise(vec2(along * 88.0 - uTime * (freq * 3.6) + ph * 1.9, crossP * 54.0));
              float wave = (nFlow1 * 0.62 + nFlow2 * 0.38);
              vec2 offPx = (-mDir * (wave - 0.5) * ampPx * 1.15 + vec2(-mDir.y, mDir.x) * (nFlow2 - 0.5) * (ampPx * 0.45)) * isMolten;
              vec2 candUv = clamp(animUv + offPx / uResolution, vec2(0.001), vec2(0.999));
              vec3 eCand = texture2D(uEmissive, candUv).rgb;
              float candMolten = smoothstep(0.14, 0.44, eCand.r - eCand.b * 0.85);
              animUv = mix(animUv, candUv, candMolten);
              // Splash pool agitation where vertical pour hits ingot mold at (0.256, 0.945)
              float dPool = length((vUv - vec2(0.256, 0.945)) * vec2(aspect, 1.0));
              float poolPulse = exp(-dPool * dPool * 240.0) * (0.5 + 0.5 * sin(uTime * 11.5 + nFlow2 * 6.0));
              moltenFlowWave = max(moltenFlowWave, (wave - 0.45) * 1.45 + poolPulse * 0.55);
              moltenMask = max(moltenMask, isMolten);
            }
          }
        }
      }

      // --- LAYER 1B: Dancing Native-Pixel Oil Flames + Ultra-Subtle Rising Air Shimmer (0 stone wobble!) ---
      float heatPulse = 0.0;
      float flameFlickerBoost = 0.0;
      if (uDebugView == 0 && uHeatCount > 0) {
        vec2 totalHaze = vec2(0.0);
        vec2 totalFlameSway = vec2(0.0);
        float flameMaskAcc = 0.0;
        float pxScale = isL3 ? 0.50 : 0.34;
        float flameAmp = isL3 ? 2.8 : 2.3;

        for (int i = 0; i < 24; i++) {
          if (i >= uHeatCount) break;
          vec2 hp = uHeatSources[i].xy;
          float hrad = max(uHeatSources[i].z, 0.006);
          float hstr = uHeatSources[i].w;
          if (hstr <= 0.01) continue;
          float fi = float(i);
          float dx = (vUv.x - hp.x) * aspect;
          float aboveAir = hp.y - vUv.y;

          // 1) Restrained sub-pixel air heat shimmer strictly in empty air right above the flame / thermal vent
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

          // 2) True wind-swaying flame tongue motion strictly pinned at brazier rim & licking toward flame tip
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
              float moveX = (w1 * 0.68 + w2 * 0.32 + 0.32) * flameAmp * fEnv;
              float moveY = (lick * 0.72 + 0.20) * (flameAmp * 0.78) * fEnv;
              totalFlameSway += vec2(-moveX, moveY);
              flameMaskAcc = max(flameMaskAcc, fEnv);
              flameFlickerBoost += fEnv * (w1 * 0.55 + lick * 0.45);
            }
          }
        }

        // Apply air shimmer first, then gate flame-tongue dance STRICTLY to painted fire pixels (0 stone warp!)
        vec2 airUv = clamp(animUv + totalHaze / uResolution, vec2(0.001), vec2(0.999));
        if (flameMaskAcc > 0.01) {
          vec2 candFlameUv = clamp(animUv + totalFlameSway / uResolution, vec2(0.001), vec2(0.999));
          vec3 eHere = texture2D(uEmissive, animUv).rgb;
          vec3 ePull = texture2D(uEmissive, candFlameUv).rgb;
          float fHere = isOcean
            ? smoothstep(0.14, 0.46, max(eHere.g, eHere.b))
            : smoothstep(0.14, 0.46, eHere.r - eHere.b * 1.05);
          float fPull = isOcean
            ? smoothstep(0.14, 0.46, max(ePull.g, ePull.b))
            : smoothstep(0.14, 0.46, ePull.r - ePull.b * 1.05);
          float isPaintedFire = max(fHere, fPull);
          animUv = mix(airUv, candFlameUv, isPaintedFire);
        } else {
          animUv = airUv;
        }
      }

      vec3 albSrgb = texture2D(uAlbedo, animUv).rgb;
      float depthNorm = unpackRG16(texture2D(uDepth, vUv).rgb);
      vec3 nRaw = texture2D(uNormal, animUv).rgb;
      vec3 N = normalize(nRaw * 2.0 - 1.0);
      vec3 emiSrgb = texture2D(uEmissive, animUv).rgb;
      vec3 waterInfo = texture2D(uWaterMask, vUv).rgb;

      if (uDebugView == 1) { gl_FragColor = vec4(texture2D(uAlbedo, vUv).rgb, 1.0); return; }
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
        vec3 flowVis = vec3(waterInfo.g, waterInfo.b, 0.55);
        vec3 wc = mix(albSrgb * 0.25, flowVis, waterInfo.r);
        gl_FragColor = vec4(wc, 1.0);
        return;
      }
      if (uDebugView == 6) {
        vec3 wmVis = mix(albSrgb * 0.25, vec3(0.18, 0.88, 0.32), foliageW);
        wmVis = mix(wmVis, vec3(0.98, 0.78, 0.20), wheatW);
        gl_FragColor = vec4(wmVis, 1.0);
        return;
      }

      // Linearize painterly pigment color
      vec3 albLin = pow(max(albSrgb, vec3(0.0)), vec3(2.2));
      float lum = dot(albLin, vec3(0.2126, 0.7152, 0.0722));
      float skyMask = smoothstep(0.90, 0.985, depthNorm);

      // 1. Painterly-Friendly Time-of-Day Color Grading & Directional Normal Relighting
      float refNdl = dot(N, normalize(uSunRefDir));
      float curNdl = dot(N, normalize(uSunDir));
      float relightDelta = clamp((curNdl - refNdl) * 0.85, -0.24, 0.34);

      float litWeight = smoothstep(0.04, 0.48, lum);
      vec3 gradeTint = mix(uShadowTint, uKeyTint, litWeight);

      vec3 skyTint = mix(uKeyTint * 0.92, uFogColor * 1.25, 0.52);
      vec3 baseLit = albLin * mix(gradeTint, skyTint, skyMask) * clothShadeMod;

      float rimCatch = max(curNdl, 0.0) * (0.55 + 0.45 * litWeight) * (1.0 - skyMask);
      baseLit += albLin * uRimColor * (rimCatch * uRimStrength);
      baseLit *= (1.0 + relightDelta * mix(0.28, 0.42, uNightFactor) * (1.0 - skyMask));

      // Subtle sunlit golden breeze sheen (land) or cool kelp-teal caustic sheen (ocean)
      if (wheatGust > 0.01 && uNightFactor < 0.75) {
        vec3 breezeTint = isOcean ? vec3(0.18, 0.88, 0.86) : vec3(1.0, 0.88, 0.56);
        baseLit += albLin * breezeTint * (wheatGust * (isL3 ? 0.115 : 0.085) * (1.0 - uNightFactor));
      }

      // 2. Always-On Slow Drifting Valley Cloud Shadows (day & dawn/dusk) / Underwater Caustic Drift
      if (uCloudStrength > 0.01 && skyMask < 0.95) {
        vec2 cloudUv = vUv * vec2(3.8, 2.5) + vec2(uTime * 0.015, -uTime * 0.007);
        float c1 = fbm2(cloudUv);
        float c2 = fbm2(cloudUv * 1.65 - vec2(uTime * 0.009, uTime * 0.005));
        float cloudShadow = smoothstep(0.46, 0.80, c1 * 0.65 + c2 * 0.35);
        float cMod = 1.0 - cloudShadow * 0.24 * uCloudStrength * (1.0 - skyMask);
        baseLit *= cMod;
      }

      // 3. Curve-Following Dual-Phase Valve Flowmap River/Aqueduct Water + Waterfall Cascades
      float wCov = waterInfo.r;
      vec3 waterFireRefl = vec3(0.0);

      if (wCov > 0.02) {
        vec2 rawFlow = waterInfo.gb * 2.0 - 1.0;
        float flowSpeed = clamp(length(rawFlow), 0.18, 1.0);
        vec2 flowDir = (flowSpeed > 0.05) ? (rawFlow / flowSpeed) : normalize(vec2(-0.84, 0.54));
        vec2 uvFlow = vec2(flowDir.x / aspect, flowDir.y);
        vec2 pUv = vec2(vUv.x * aspect, vUv.y);

        // Accelerate dual-phase flow clock inside L3 stepped aqueduct waterfalls!
        float flowRate = 0.30 + waterfallBoost * 0.52;
        float jitter = vnoise(pUv * 7.5) * 0.22;
        float p0 = fract(uTime * flowRate + jitter);
        float p1 = fract(uTime * flowRate + 0.5 + jitter);
        float fBlend = abs(2.0 * p0 - 1.0);

        float advAmp = (0.022 + waterfallBoost * 0.016) * flowSpeed;
        vec2 advUv0 = clamp(vUv - uvFlow * (p0 - 0.5) * advAmp, vec2(0.002), vec2(0.998));
        vec2 advUv1 = clamp(vUv - uvFlow * (p1 - 0.5) * advAmp, vec2(0.002), vec2(0.998));
        float w0 = smoothstep(0.45, 0.90, texture2D(uWaterMask, advUv0).r);
        float w1 = smoothstep(0.45, 0.90, texture2D(uWaterMask, advUv1).r);
        vec3 alb0 = pow(max(texture2D(uAlbedo, mix(vUv, advUv0, w0)).rgb, vec3(0.0)), vec3(2.2));
        vec3 alb1 = pow(max(texture2D(uAlbedo, mix(vUv, advUv1, w1)).rgb, vec3(0.0)), vec3(2.2));
        vec3 advAlb = mix(alb0, alb1, fBlend);
        vec3 waterCol = max(vec3(0.0), baseLit + (advAlb - albLin) * gradeTint * 0.85);

        float persp = mix(1.42, 0.88, clamp((vUv.y - 0.48) / 0.50, 0.0, 1.0));
        float rDist = (0.062 + waterfallBoost * 0.045) * flowSpeed / persp;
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
        vec3 foamTint = isOcean
          ? (mix(vec3(0.24, 0.86, 0.94), vec3(0.10, 0.58, 0.76), uNightFactor) * max(uKeyTint, vec3(0.25, 0.45, 0.55)))
          : (mix(vec3(0.64, 0.80, 0.74), vec3(0.20, 0.36, 0.52), uNightFactor) * max(uKeyTint, vec3(0.36)));
        waterCol = mix(waterCol, foamTint, filament * mix(0.28, 0.18, uNightFactor));

        // L3 Aqueduct Waterfall vertical falling foam ribbons & base splash froth (strictly water-masked!)
        if (waterfallBoost > 0.02) {
          float fallRibbon = smoothstep(0.52, 0.84, nFlow) * smoothstep(0.44, 0.76, fFlow);
          vec3 fallFoamCol = isOcean
            ? vec3(0.28, 0.92, 0.98) * max(uKeyTint, vec3(0.26, 0.50, 0.62))
            : vec3(0.84, 0.94, 0.92) * max(uKeyTint, vec3(0.30));
          waterCol = mix(waterCol, fallFoamCol, fallRibbon * waterfallBoost * mix(0.40, 0.22, uNightFactor));
          if (waterfallSplash > 0.02) {
            float froth = smoothstep(0.45, 0.82, fFlow) * waterfallSplash;
            waterCol += fallFoamCol * (froth * mix(0.34, 0.16, uNightFactor));
          }
        }

        // Razor-sharp tiny 1-2px specular glints strictly on steepest flowing wave crests
        float glint = pow(clamp(nFlow, 0.0, 1.0), 8.0) * pow(clamp(fFlow, 0.0, 1.0), 6.0);
        vec3 sparkTint = isOcean
          ? vec3(0.28, 0.94, 1.0)
          : mix(vec3(1.0, 0.95, 0.80), vec3(0.55, 0.75, 1.0), uNightFactor);
        if (!isOcean) {
          sparkTint = mix(sparkTint, vec3(1.0, 0.68, 0.30), clamp(uRimStrength * 1.1, 0.0, 0.85) * (1.0 - uNightFactor));
        }
        waterCol += sparkTint * (glint * mix(0.65, 0.36, uNightFactor) * flowSpeed);

        float h1 = nFlow;
        float h2 = fFlow;

        float minReflY = isL3 ? 0.12 : 0.46;
        float maxReflDy = isL3 ? 0.58 : 0.165;
        for (int i = 0; i < 24; i++) {
          if (i >= uLightCount) break;
          vec2 lp = uLightPosRad[i].xy;
          float lint = uLightColInt[i].w;
          if (lint <= 0.01 || lp.y < minReflY) continue;
          float dy = vUv.y - lp.y;
          if (dy > 0.005 && dy < maxReflDy) {
            float xSpread = isL3 ? (0.014 + dy * 0.085) : (0.008 + dy * 0.11);
            float dx = abs(vUv.x - lp.x) / xSpread;
            if (dx < 2.2) {
              float horizEnv = exp(-dx * dx * 1.45);
              float vertEnv = smoothstep(0.005, 0.025, dy) * pow(clamp(1.0 - dy / maxReflDy, 0.0, 1.0), 1.45);
              float wave = 0.5 + 0.5 * sin(vUv.y * 235.0 - uTime * 4.0 + h1 * 11.0 + h2 * 6.0);
              float rGlint = pow(wave, 3.2);
              vec3 rawL = uLightColInt[i].rgb;
              float lLum = max(max(rawL.r, rawL.g), rawL.b);
              vec3 lcol = isOcean
                ? vec3(0.12, 0.88, 0.98) * max(lLum, 0.6)
                : (rawL * vec3(1.05, 0.68, 0.28));
              waterFireRefl += lcol * (lint * horizEnv * vertEnv * rGlint * 1.08);
            }
          }
        }
        waterCol += waterFireRefl;
        baseLit = mix(baseLit, waterCol, smoothstep(0.06, 0.62, wCov));
      }

      // 4. Depth-Gated 2.5D Zone-Owned Local Point Lights (ZERO sky/mountain bleed & ZERO water fog!)
      vec3 pointAcc = vec3(0.0);
      float dryMask = (1.0 - skyMask) * (1.0 - smoothstep(0.10, 0.45, wCov));
      if (dryMask > 0.01) {
        for (int i = 0; i < 24; i++) {
          if (i >= uLightCount) break;
          vec2 lp = uLightPosRad[i].xy;
          float rad = uLightPosRad[i].z;
          vec3 lcol = uLightColInt[i].rgb;
          float lint = uLightColInt[i].w;
          if (lint <= 0.005) continue;
          if (isOcean) {
            // Hard shader lock: project any point light into pure cool deep-sea cyan/emerald bioluminescence!
            float lLum = max(max(lcol.r, lcol.g), lcol.b);
            lcol = vec3(min(lcol.r, lcol.g * 0.28), max(lcol.g, lLum * 0.86), max(lcol.b, lLum * 1.02));
          }
          vec2 dUv = vec2((vUv.x - lp.x) * aspect, vUv.y - lp.y);
          float d = length(dUv);
          if (d < rad) {
            float lightDepth = unpackRG16(texture2D(uDepth, lp).rgb);
            float dDiff = abs(depthNorm - lightDepth);
            float depthGate = exp(-pow(dDiff / max(uDepthGateWidth, 0.02), 2.0));
            if (depthGate > 0.01) {
              float normD = d / rad;
              float att = pow(clamp(1.0 - normD, 0.0, 1.0), 2.3) / (1.0 + 4.8 * normD * normD);
              vec3 L = normalize(vec3(-dUv.x, -dUv.y, 0.09));
              float wrapN = clamp((dot(N, L) + 0.38) / 1.38, 0.0, 1.0);
              pointAcc += albLin * lcol * (lint * att * wrapN * depthGate * 1.28);
            }
          }
        }
      }
      baseLit += pointAcc * dryMask;

      // 5. Auto Dusk/Night Self-Illumination + Native Painted Fire / Molten Flow / Deep-Sea Bioluminescence
      vec3 emiLin = pow(max(emiSrgb, vec3(0.0)), vec3(2.2));
      float emiMag = max(emiSrgb.r, max(emiSrgb.g, emiSrgb.b));
      if (emiMag > 0.004) {
        float isFire = isOcean
          ? smoothstep(0.18, 0.52, max(emiSrgb.g, emiSrgb.b))
          : smoothstep(0.20, 0.52, emiSrgb.r - emiSrgb.b * 1.15);
        float breath = 0.88 + 0.10 * sin(uTime * 5.6 + vUv.x * 23.0 + vUv.y * 17.0)
                     + 0.06 * sin(uTime * 12.8 + vUv.y * 31.0)
                     + clamp(flameFlickerBoost, -0.35, 0.45) * 0.24
                     + clamp(heatPulse, 0.0, 1.0) * 0.06
                     + moltenFlowWave * 0.28 * moltenMask;
        // Subtle natural brightness flicker directly on painted flames & molten bronze even in daylight/dusk
        float moltenDayBoost = 1.0 + moltenFlowWave * 0.22 * moltenMask;
        baseLit *= mix(1.0, clamp(0.92 + clamp(flameFlickerBoost, -0.45, 0.55) * 0.22, 0.82, 1.16), isFire) * moltenDayBoost;
        float fireCurve = smoothstep(0.18, 0.86, uNightFactor);
        float winCurve  = smoothstep(0.42, 0.92, uNightFactor);
        float moltenMin = moltenMask * 0.32;
        float emiGain = mix(winCurve * 1.65, (0.04 + moltenMin + fireCurve * 2.15), max(isFire, moltenMask)) * max(breath, 0.55);
        if (isOcean) {
          // Strict ocean bioluminescence: zero warm orange/amber/red tones allowed!
          float emiLum = dot(emiLin, vec3(0.2126, 0.7152, 0.0722));
          vec3 bioShift = mix(vec3(0.14, 0.86, 0.98), vec3(0.10, 0.95, 0.78), isFire);
          baseLit += vec3(emiLum) * bioShift * emiGain;
        } else {
          vec3 warmShift = mix(vec3(1.04, 0.68, 0.24), vec3(1.12, 0.48, 0.12), isFire);
          baseLit += emiLin * warmShift * emiGain;
        }
      }

      // 6. Optional L3 Diagonal Sunbeam Dust Shafts (warm sunlit gold on land, cool aqua god-rays in ocean!)
      if (uSunbeamStrength > 0.01) {
        float diag = vUv.x * 0.72 - vUv.y * 0.58;
        float b1 = pow(0.5 + 0.5 * sin(diag * 19.0 + uTime * 0.14), 3.0);
        float b2 = pow(0.5 + 0.5 * sin(diag * 31.0 - uTime * 0.09 + 1.8), 4.0);
        float dust = fbm2(vUv * vec2(7.0, 5.0) + vec2(uTime * 0.04, -uTime * 0.025));
        float env = smoothstep(0.95, 0.10, vUv.y) * smoothstep(0.95, 0.15, vUv.x);
        vec3 beamCol = isOcean
          ? vec3(0.16, 0.84, 0.98)
          : mix(vec3(1.0, 0.84, 0.58), vec3(1.0, 0.62, 0.28), uRimStrength);
        baseLit += beamCol * ((b1 * 0.65 + b2 * 0.35) * (0.55 + 0.45 * dust) * env * 0.095 * uSunbeamStrength);
      }

      // 7. Depth-Based Atmospheric Perspective Haze
      float hazeAmt = smoothstep(0.56, 0.96, depthNorm) * uFogStrength * (1.0 - skyMask * 0.55);
      baseLit = mix(baseLit, uFogColor, clamp(hazeAmt, 0.0, 0.58));

      // 8. Restrained Hover Highlight (warm gold on land, cool cyan bioluminescence in ocean; STRICTLY unlocked zones!)
      if (uHoverActive > 0.01) {
        vec2 hLoc = (vUv - uHoverRect.xy) / uHoverRect.zw;
        if (hLoc.x >= 0.0 && hLoc.x <= 1.0 && hLoc.y >= 0.0 && hLoc.y <= 1.0) {
          float ha = texture2D(uHoverMask, hLoc).a;
          vec2 px = vec2(2.5) / (uHoverRect.zw * uResolution);
          float haN = texture2D(uHoverMask, clamp(hLoc + vec2(0.0, -px.y), 0.0, 1.0)).a;
          float haS = texture2D(uHoverMask, clamp(hLoc + vec2(0.0,  px.y), 0.0, 1.0)).a;
          float haE = texture2D(uHoverMask, clamp(hLoc + vec2( px.x, 0.0), 0.0, 1.0)).a;
          float haW = texture2D(uHoverMask, clamp(hLoc + vec2(-px.x, 0.0), 0.0, 1.0)).a;
          float rim = clamp((ha - min(min(haN, haS), min(haE, haW))) * 2.4, 0.0, 1.0);
          vec3 hoverGlow = isOcean ? vec3(0.20, 0.92, 0.98) : vec3(1.0, 0.80, 0.40);
          baseLit += (albLin * 0.14 + hoverGlow * (0.04 + rim * 0.36)) * (ha * uHoverActive * uHoverPulse);
        }
      }

      // 9. HARD SHADER-LEVEL REDLINE LOCK for Ocean Habitat: warm_pct = 0.0000% (ban ALL warm orange/yellow/red!)
      if (isOcean) {
        float coolCeil = max(baseLit.g, baseLit.b);
        baseLit.r = min(baseLit.r, coolCeil * 0.72);
      }

      // Reversible Reinhard HDR encoding -> RGBA8 RenderTexture
      vec3 enc = baseLit / (vec3(1.0) + max(baseLit, vec3(0.0)));
      gl_FragColor = vec4(clamp(enc, 0.0, 0.992), 1.0);
    }
  `;

  // =========================================================================
  // 4. 8-DIRECTION x 4-FRAME ROWING IMPASTO BRONZE GALLEY + DEPTH OCCLUSION
  // =========================================================================
  const SHIP_OCCLUDE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uShipAtlas;     // 8 cols (E,SE,S,SW,W,NW,N,NE) x 4 rows (rowing frames 0..3)
    uniform sampler2D uDepth;
    uniform float uDirA;              // primary compass index 0..7
    uniform float uDirB;              // secondary compass index 0..7 for smooth bend turn
    uniform float uDirBlend;          // 0..1 localized transition weight
    uniform float uRowFrame;          // 0..3 integer rowing cycle row
    uniform vec2  uBowUv;             // local bow lantern position for active heading
    uniform vec2  uScenePos;          // ship waterline anchor in scene UV [0..1]
    uniform vec2  uSceneSize;         // ship quad size in scene UV
    uniform vec2  uAnchor;
    uniform float uHorizonY;          // river depth projection horizon
    uniform float uWaterDepth;        // exact river depthNorm at ship waterline
    uniform float uMastDepthSlope;    // depth pull upward along mast/sail
    uniform float uOpacity;
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uNightFactor;
    uniform float uTime;
    uniform float uPhase;
    uniform float uIsOcean;

    ${GLSL_NOISE}

    vec4 sampleShipDir(float dirIdx, vec2 loc) {
      vec2 cellUv = vec2((dirIdx + clamp(loc.x, 0.008, 0.992)) / 8.0, (uRowFrame + clamp(loc.y, 0.008, 0.992)) / 4.0);
      return texture2D(uShipAtlas, cellUv);
    }

    void main(void) {
      if (uOpacity < 0.01) discard;
      bool isOcean = (uIsOcean > 0.5);
      vec2 loc = vUv;

      // Subtle in-shader hull roll & wind sail breathing (keeps RG16 bridge depth 100% pixel-exact!)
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

      // PIXEL-EXACT RG16 DEPTH OCCLUSION behind stone bridge arch & piers, NEVER clipped by river water plane!
      float tw = clamp((1.0 - sceneUv.y) / max(1.0 - uHorizonY, 0.1), 0.0, 1.0);
      float pixelWaterDepth = 0.12 + 0.74 * pow(tw, 1.18) + 0.014;
      float rise = max(0.0, uAnchor.y - loc.y);
      float shipDepth = min(uWaterDepth - rise * uMastDepthSlope, pixelWaterDepth - 0.005);
      float sceneDepth = unpackRG16(texture2D(uDepth, sceneUv).rgb);
      if (sceneDepth < shipDepth - 0.004) discard;

      // Muted impasto oil lighting harmonized 100% with the valley / deep-sea palette!
      vec3 alb = pow(max(tex.rgb, vec3(0.0)), vec3(2.2));
      float lum = dot(alb, vec3(0.2126, 0.7152, 0.0722));
      vec3 gradeTint = mix(uShadowTint, uKeyTint, smoothstep(0.04, 0.50, lum));
      float nearArchShadow = smoothstep(0.045, 0.005, abs(sceneDepth - shipDepth));
      float keelWet = smoothstep(0.66, 0.86, loc.y);
      float shade = mix(1.0, 0.72, nearArchShadow * 0.45) * mix(1.0, 0.78, keelWet);

      vec3 paletteMul = isOcean ? vec3(0.76, 0.96, 1.02) : vec3(0.95, 0.92, 0.86);
      vec3 lit = alb * gradeTint * paletteMul * shade;
      lit += alb * uRimColor * (0.20 * (1.0 - loc.y) * (1.0 - keelWet));

      // Subtle pinpoint bow lantern glow at dusk/night aligned to active compass bow UV
      if (uNightFactor > 0.30) {
        float ld = length((loc - uBowUv) * vec2(1.25, 1.45));
        float flick = 0.88 + 0.12 * sin(uTime * 8.2 + uScenePos.x * 19.0);
        float glow = exp(-ld * ld * 105.0) * smoothstep(0.30, 0.90, uNightFactor) * flick;
        vec3 bowCol = isOcean ? vec3(0.14, 0.90, 0.98) : vec3(1.0, 0.54, 0.15);
        lit += bowCol * glow * 1.05;
      }
      if (isOcean) {
        lit.r = min(lit.r, max(lit.g, lit.b) * 0.72);
      }

      vec3 enc = lit / (vec3(1.0) + max(lit, vec3(0.0)));
      float outA = tex.a * uOpacity;
      gl_FragColor = vec4(clamp(enc, 0.0, 0.992) * outA, outA);
    }
  `;

  // Depth-Occluded & Water-Masked Ship Wake (waterline immersion shadow, rippling hull reflection & trailing V-wake!)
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
    uniform float uIsOcean;

    ${GLSL_NOISE}

    void main(void) {
      if (uOpacity < 0.01) discard;
      bool isOcean = (uIsOcean > 0.5);
      vec2 sceneUv = uScenePos + (vUv - vec2(0.5, 0.5)) * uSceneSize;
      if (sceneUv.x < 0.002 || sceneUv.x > 0.998 || sceneUv.y < 0.002 || sceneUv.y > 0.998) discard;

      float wCov = texture2D(uWaterMask, sceneUv).r;
      if (wCov < 0.24) discard;

      // Per-pixel RG16 depth occlusion against river water plane at sceneUv.y
      float tw = clamp((1.0 - sceneUv.y) / max(1.0 - uHorizonY, 0.1), 0.0, 1.0);
      float expectedWaterDepth = 0.12 + 0.74 * pow(tw, 1.18) + 0.015;
      float sceneDepth = unpackRG16(texture2D(uDepth, sceneUv).rgb);
      if (sceneDepth < expectedWaterDepth - 0.012) discard;

      // Isotropic coordinates in half-ship-length units (quad is 2.8 x 1.9 baseW)
      vec2 p = (vUv - vec2(0.5, 0.5)) * vec2(2.8, 1.9);
      vec2 fwdDir = normalize(uHeading);
      vec2 sideDir = vec2(-fwdDir.y, fwdDir.x);
      float fwd = dot(p, fwdDir);
      float side = abs(dot(p, sideDir));

      // 1. Deep waterline draft shadow + gently waving dark hull/sail reflection directly beneath keel
      float draftShadow = exp(-pow(fwd / 0.42, 2.0) - pow(side / 0.16, 2.0));
      float hullRefl = exp(-pow((p.x) / 0.34, 2.0) - pow((p.y - 0.17) / 0.20, 2.0));
      float reflWave = 0.65 + 0.35 * sin(sceneUv.y * 270.0 - uTime * 4.4 + uPhase);
      float reflCombined = max(draftShadow * 0.82, hullRefl * reflWave * 0.55);

      // 2. Soft painterly V-shaped bow wave + trailing stern wake foam strictly behind -uHeading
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

      // 3. Synchronized oar-dip micro-ripples along flanks
      float oarZone = exp(-pow((fwd + 0.02) / 0.26, 2.0)) * exp(-pow((side - 0.17) / 0.070, 2.0));
      float oarBeat = pow(0.5 + 0.5 * sin(uTime * 3.8 + fwd * 12.0 + uPhase), 3.4) * oarZone * 0.36;
      wakeFoam = clamp(wakeFoam + oarBeat, 0.0, 1.0);

      // 4. Subtle bow-lantern shimmer on water at dusk/night
      float lanternShimmer = 0.0;
      if (uNightFactor > 0.30) {
        vec2 bowWater = fwdDir * 0.28 + vec2(0.0, 0.15);
        vec2 dl = p - bowWater;
        float shimmerEnv = exp(-((dl.x / 0.13) * (dl.x / 0.13) + (dl.y / 0.18) * (dl.y / 0.18)));
        float waveBreak = pow(0.5 + 0.5 * sin(sceneUv.y * 260.0 - uTime * 4.6 + uPhase * 2.0), 2.6);
        lanternShimmer = shimmerEnv * waveBreak * smoothstep(0.30, 0.90, uNightFactor) * 0.58;
      }

      float waterMaskSmooth = smoothstep(0.24, 0.66, wCov);
      vec3 foamCol = isOcean
        ? (mix(vec3(0.24, 0.86, 0.96), vec3(0.10, 0.58, 0.78), uNightFactor) * max(uKeyTint, vec3(0.26, 0.46, 0.56)))
        : (mix(vec3(0.76, 0.88, 0.84), vec3(0.24, 0.40, 0.60), uNightFactor) * max(uKeyTint, vec3(0.36)));
      vec3 darkRefl = vec3(0.012, 0.028, 0.036);
      vec3 lanternCol = isOcean ? vec3(0.14, 0.90, 0.98) : vec3(1.05, 0.54, 0.14);

      float reflAlpha = reflCombined * 0.52 * waterMaskSmooth * uOpacity;
      float foamAlpha = wakeFoam * mix(0.46, 0.28, uNightFactor) * waterMaskSmooth * uOpacity;
      float lantAlpha = lanternShimmer * waterMaskSmooth * uOpacity;
      float outAlpha = clamp(max(max(reflAlpha, foamAlpha), lantAlpha), 0.0, 0.70);
      if (outAlpha < 0.008) discard;

      vec3 col = mix(darkRefl, foamCol, clamp(foamAlpha / max(max(reflAlpha, foamAlpha), 0.001), 0.0, 1.0));
      col += lanternCol * (lanternShimmer * 1.35);
      if (isOcean) {
        col.r = min(col.r, max(col.g, col.b) * 0.72);
      }
      vec3 enc = col / (vec3(1.0) + max(col, vec3(0.0)));
      gl_FragColor = vec4(clamp(enc, 0.0, 0.99) * outAlpha, outAlpha);
    }
  `;

  // =========================================================================
  // 4B. L3 ANIMATED 15-FRAME (OR LEGACY 4-FRAME) OIL-PAINTED ACTOR SHADER
  // =========================================================================
  const ACTOR_LIT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uStripTex;      // cols x rows RGBA WebP spritesheet (e.g. 5x3 = 15 frames)
    uniform float uFrameIdx;          // 0..(frameCount-1)
    uniform float uGridCols;          // e.g. 5.0
    uniform float uGridRows;          // e.g. 3.0
    uniform vec2  uFootShadowPos;     // normalized anchor in cell UV for soft ground contact shadow
    uniform vec3  uKeyTint;
    uniform vec3  uShadowTint;
    uniform vec3  uRimColor;
    uniform float uNightFactor;
    uniform float uAnvilFlash;        // brief event flash (e.g. hammer strike / incense flare)
    uniform vec2  uBouncePos;         // local cell UV toward nearest forge/brazier/lantern
    uniform vec3  uBounceColor;       // warm firelight/lantern bounce tint (cool cyan in ocean mode)
    uniform float uBounceIntensity;   // harmonized night bounce gain
    uniform float uBounceFalloff;     // spatial tightness of bounce falloff
    uniform float uNightAmbientScale; // night shadow-side darkening to match surrounding static painting
    uniform float uTime;
    uniform float uIsOcean;

    void main(void) {
      bool isOcean = (uIsOcean > 0.5);
      vec2 loc = vUv;
      // Soft ground contact shadow right under planted boots/sandals
      float footShadow = exp(-pow((loc.x - uFootShadowPos.x) / 0.22, 2.0) - pow((loc.y - uFootShadowPos.y) / 0.036, 2.0)) * 0.40;

      float fIdx = floor(uFrameIdx + 0.5);
      float col = mod(fIdx, max(uGridCols, 1.0));
      float row = floor(fIdx / max(uGridCols, 1.0));
      vec2 cellUv = vec2(
        (col + clamp(loc.x, 0.004, 0.996)) / max(uGridCols, 1.0),
        (row + clamp(loc.y, 0.004, 0.996)) / max(uGridRows, 1.0)
      );
      vec4 tex = texture2D(uStripTex, cellUv);

      if (tex.a < 0.08) {
        if (footShadow < 0.01) discard;
        vec3 sc = isOcean ? vec3(0.006, 0.014, 0.022) : vec3(0.015, 0.012, 0.010);
        gl_FragColor = vec4(sc * footShadow, footShadow);
        return;
      }

      vec3 alb = pow(max(tex.rgb, vec3(0.0)), vec3(2.2));
      float lum = dot(alb, vec3(0.2126, 0.7152, 0.0722));
      vec3 gradeTint = mix(uShadowTint, uKeyTint, smoothstep(0.04, 0.50, lum));
      float nightHarm = mix(1.0, uNightAmbientScale, smoothstep(0.28, 0.92, uNightFactor));
      vec3 lit = alb * gradeTint * nightHarm;
      lit += alb * uRimColor * (0.13 * (1.0 - loc.y) * (1.0 - loc.x * 0.5) * nightHarm);

      // Restrained local bounce light from nearby hearth / brazier / dock lantern (cool bio-cyan in ocean!)
      if (uBounceIntensity > 0.005 || uAnvilFlash > 0.005) {
        float dB = length((loc - uBouncePos) * vec2(1.0, 1.25));
        float bounce = exp(-dB * dB * max(uBounceFalloff, 1.0));
        float flick = 0.92 + 0.08 * sin(uTime * 7.8);
        float bAmt = mix(uBounceIntensity * 0.14, uBounceIntensity, smoothstep(0.18, 0.92, uNightFactor)) * flick
                   + uAnvilFlash * 0.26;
        vec3 bCol = isOcean ? vec3(0.14, 0.90, 0.98) : uBounceColor;
        lit += alb * bCol * (bounce * bAmt);
      }
      if (isOcean) {
        lit.r = min(lit.r, max(lit.g, lit.b) * 0.72);
      }

      vec3 enc = lit / (vec3(1.0) + max(lit, vec3(0.0)));
      float outA = clamp(tex.a, 0.0, 1.0);
      gl_FragColor = vec4(clamp(enc, 0.0, 0.992) * outA, outA);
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
      float knee = smoothstep(1.30, 2.75, lum);
      return h * knee;
    }

    void main(void) {
      float d0 = unpackRG16(texture2D(uDepthTex, vUv).rgb);
      vec2 pUv = vUv + uParallax * (0.48 - d0);
      float d1 = unpackRG16(texture2D(uDepthTex, clamp(pUv, vec2(0.002), vec2(0.998))).rgb);
      vec2 uv = clamp(vUv + uParallax * (0.48 - mix(d0, d1, 0.5)), vec2(0.001), vec2(0.999));

      vec4 center = texture2D(uSceneTex, uv);
      if (uDebugView != 0) {
        gl_FragColor = vec4(center.rgb, 1.0);
        return;
      }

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

      vec3 mapped = acesFilmic(hdr * 1.08);
      vec2 vig = uv * 2.0 - 1.0;
      mapped *= clamp(1.0 - dot(vig, vig) * 0.065, 0.88, 1.0);
      vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
      gl_FragColor = vec4(srgb, 1.0);
    }
  `;

  // =========================================================================
  // 6. TIME-OF-DAY PAINTERLY ATMOSPHERE KEYFRAMES (LAND & DEEP-SEA OCEAN)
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
  function normalizeHabitat(h) {
    return (h === 'ocean' || h === 'aquatic') ? 'ocean' : 'land';
  }

  const TOD_KEYS = [
    { h: 0.0,  sun: [-0.38, -0.45, 0.81], key: [0.10, 0.16, 0.31], shd: [0.04, 0.07, 0.16], rim: [0.24, 0.36, 0.68], rimS: 0.22, fog: [0.035, 0.065, 0.15], fogS: 0.38, night: 1.00, cloud: 0.04 },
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

  // 100% Cool Deep-Sea Indigo / Emerald-Cyan Bioluminescent Curve (ZERO warm orange/red!)
  const TOD_KEYS_OCEAN = [
    { h: 0.0,  sun: [-0.36, -0.46, 0.81], key: [0.08, 0.24, 0.44], shd: [0.025, 0.09, 0.20], rim: [0.12, 0.78, 0.94], rimS: 0.26, fog: [0.02, 0.09, 0.20], fogS: 0.46, night: 1.00, cloud: 0.14 },
    { h: 4.5,  sun: [-0.34, -0.46, 0.82], key: [0.08, 0.24, 0.44], shd: [0.025, 0.09, 0.20], rim: [0.12, 0.78, 0.94], rimS: 0.26, fog: [0.02, 0.09, 0.20], fogS: 0.46, night: 1.00, cloud: 0.14 },
    { h: 6.2,  sun: [ 0.65, -0.36, 0.66], key: [0.34, 0.76, 0.96], shd: [0.10, 0.32, 0.54], rim: [0.16, 0.88, 0.98], rimS: 0.24, fog: [0.05, 0.22, 0.40], fogS: 0.36, night: 0.40, cloud: 0.42 },
    { h: 9.6,  sun: [ 0.24, -0.48, 0.84], key: [0.46, 0.90, 1.04], shd: [0.16, 0.44, 0.68], rim: [0.20, 0.92, 1.00], rimS: 0.14, fog: [0.07, 0.28, 0.48], fogS: 0.28, night: 0.08, cloud: 0.68 },
    { h: 13.0, sun: [-0.54, -0.44, 0.72], key: [0.50, 0.94, 1.06], shd: [0.18, 0.46, 0.70], rim: [0.22, 0.92, 1.00], rimS: 0.12, fog: [0.08, 0.30, 0.50], fogS: 0.26, night: 0.00, cloud: 0.74 },
    { h: 16.3, sun: [-0.70, -0.30, 0.64], key: [0.42, 0.84, 1.00], shd: [0.14, 0.38, 0.60], rim: [0.18, 0.88, 0.96], rimS: 0.18, fog: [0.06, 0.24, 0.44], fogS: 0.32, night: 0.20, cloud: 0.54 },
    { h: 17.8, sun: [-0.78, -0.22, 0.58], key: [0.32, 0.72, 0.94], shd: [0.09, 0.28, 0.50], rim: [0.16, 0.86, 0.96], rimS: 0.24, fog: [0.045, 0.19, 0.38], fogS: 0.38, night: 0.48, cloud: 0.34 },
    { h: 19.6, sun: [-0.60, -0.36, 0.71], key: [0.14, 0.38, 0.62], shd: [0.04, 0.14, 0.30], rim: [0.14, 0.82, 0.96], rimS: 0.28, fog: [0.026, 0.11, 0.24], fogS: 0.44, night: 0.88, cloud: 0.16 },
    { h: 22.6, sun: [-0.40, -0.46, 0.79], key: [0.09, 0.26, 0.46], shd: [0.028, 0.095, 0.21], rim: [0.12, 0.80, 0.95], rimS: 0.28, fog: [0.022, 0.095, 0.21], fogS: 0.46, night: 1.00, cloud: 0.14 },
    { h: 24.0, sun: [-0.36, -0.46, 0.81], key: [0.08, 0.24, 0.44], shd: [0.025, 0.09, 0.20], rim: [0.12, 0.78, 0.94], rimS: 0.26, fog: [0.02, 0.09, 0.20], fogS: 0.46, night: 1.00, cloud: 0.14 },
  ];

  function evalTimeOfDay(hour, habitat) {
    const keys = (normalizeHabitat(habitat) === 'ocean') ? TOD_KEYS_OCEAN : TOD_KEYS;
    const wrapped = (((Number(hour) || 0) % 24) + 24) % 24;
    let k0 = keys[0], k1 = keys[keys.length - 1];
    for (let i = 0; i < keys.length - 1; i++) {
      if (wrapped >= keys[i].h && wrapped <= keys[i + 1].h) {
        k0 = keys[i];
        k1 = keys[i + 1];
        break;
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
    };
  }

  // =========================================================================
  // 7. SOFT PAINTERLY PROCEDURAL TEXTURES (ZERO PLASTIC VECTORS!)
  // =========================================================================
  function createSmokeVariants() {
    // 3 organic multi-lobe impasto curl-cloud smoke brush variants
    const layouts = [
      [[46, 50, 34, 0.32], [32, 42, 24, 0.25], [62, 46, 25, 0.23], [50, 32, 22, 0.21], [40, 62, 20, 0.17]],
      [[50, 46, 32, 0.30], [35, 54, 26, 0.24], [64, 38, 22, 0.23], [42, 34, 24, 0.19], [58, 60, 22, 0.18]],
      [[48, 48, 30, 0.29], [30, 48, 22, 0.23], [64, 52, 24, 0.23], [52, 30, 26, 0.21], [38, 36, 18, 0.17]],
    ];
    return layouts.map((blobs) => {
      const c = document.createElement('canvas');
      c.width = 96; c.height = 96;
      const ctx = c.getContext('2d');
      for (const [bx, by, br, ba] of blobs) {
        const g = ctx.createRadialGradient(bx, by, 1.5, bx, by, br);
        g.addColorStop(0.0, `rgba(255,255,255,${ba})`);
        g.addColorStop(0.45, `rgba(255,255,255,${ba * 0.50})`);
        g.addColorStop(0.78, `rgba(255,255,255,${ba * 0.14})`);
        g.addColorStop(1.0, 'rgba(255,255,255,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 96, 96);
      }
      return PIXI.Texture.from(c);
    });
  }

  function createFlameTexture() {
    // Ultra-restrained warm amber night-only ember whisper (NEVER washes out painted flames in daylight!)
    const c = document.createElement('canvas');
    c.width = 32; c.height = 48;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(16, 34);
    ctx.scale(0.65, 1.0);
    const g = ctx.createRadialGradient(0, -4, 1, 0, -8, 20);
    g.addColorStop(0.0, 'rgba(255, 210, 118, 0.72)');
    g.addColorStop(0.38, 'rgba(245, 132, 34, 0.45)');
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
    // Soft broken painterly water-glint arcs (drawn at circular aspect here, flattened via scaleY=0.35*scaleX in 2.5D!)
    const c = document.createElement('canvas');
    c.width = 96; c.height = 96;
    const ctx = c.getContext('2d');
    ctx.save();
    ctx.translate(48, 48);
    const arcs = [
      [0.15, 1.45, 0.45, 3.0],
      [1.85, 2.95, 0.35, 2.5],
      [3.35, 4.75, 0.48, 3.0],
      [5.10, 6.05, 0.32, 2.2],
    ];
    for (const [a0, a1, alpha, lw] of arcs) {
      ctx.strokeStyle = `rgba(196, 224, 218, ${alpha * 0.42})`;
      ctx.lineWidth = lw + 3.5;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.arc(0, 0, 36, a0, a1);
      ctx.stroke();

      ctx.strokeStyle = `rgba(214, 236, 232, ${alpha})`;
      ctx.lineWidth = lw;
      ctx.beginPath();
      ctx.arc(0, 0, 36, a0, a1);
      ctx.stroke();
    }
    ctx.restore();
    return PIXI.Texture.from(c);
  }

  function createBannerFrames(isCrimson) {
    // 4-frame soft-edged miniature painterly cloth pennant textures (ZERO sharp black vector triangles!)
    const frames = [];
    const baseCol = isCrimson ? [146, 52, 40] : [178, 134, 62];
    const hiCol   = isCrimson ? [178, 76, 54] : [208, 168, 86];
    const shdCol  = isCrimson ? [96, 32, 26]  : [122, 86, 38];
    for (let f = 0; f < 4; f++) {
      const ph = (f / 4) * Math.PI * 2;
      const c = document.createElement('canvas');
      c.width = 28; c.height = 24;
      const ctx = c.getContext('2d');
      // Delicate weathered timber mast (anchored at x=4, y=22)
      ctx.strokeStyle = 'rgba(110, 88, 66, 0.85)';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(4, 22);
      ctx.lineTo(4, 4);
      ctx.stroke();

      // Multi-segment soft-feathered fluttering woven cloth ribbon
      const y1 = 7.5 + Math.sin(ph) * 1.4;
      const y2 = 8.4 + Math.sin(ph - 1.3) * 2.2;
      const y3 = 9.0 + Math.sin(ph - 2.5) * 2.6;
      const grad = ctx.createLinearGradient(5, 5, 22, 12);
      grad.addColorStop(0.0, `rgba(${hiCol[0]},${hiCol[1]},${hiCol[2]},0.90)`);
      grad.addColorStop(0.45, `rgba(${baseCol[0]},${baseCol[1]},${baseCol[2]},0.86)`);
      grad.addColorStop(0.85, `rgba(${shdCol[0]},${shdCol[1]},${shdCol[2]},0.72)`);
      grad.addColorStop(1.0, `rgba(${shdCol[0]},${shdCol[1]},${shdCol[2]},0.0)`);
      ctx.filter = 'blur(0.6px)';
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

  function createSparkTexture() {
    // Crisp, delicate tapered ember mote / gold-leaf spark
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
  // 8. MAIN ENGINE CLASS (SUPPORTS BOTH L2 MULTI-ZONE & L3 SINGLE-SCENE!)
  // =========================================================================
  const MOTION_KIND_MAP = {
    banner_drape: 1,
    waterfall_cascade: 2,
    pendulum_sway: 3,
    ship_bob: 4,
    molten_flow: 5,
  };

  class PainterlyZoneEngine {
    constructor(opts) {
      this.container = opts.container;
      this.sceneDir = (opts.sceneDir || './assets/scenes_e/bronze_land').replace(/\/$/, '');
      this.onHoverZone = opts.onHoverZone || null;
      this.onClickZone = opts.onClickZone || null;
      this.onZoneStateChange = opts.onZoneStateChange || null;
      this.onZoomChange = opts.onZoomChange || null;
      this.onFps = opts.onFps || null;

      // Dual-track habitat mode ('land' | 'ocean'); manifest.habitat can override if opts.habitat omitted
      this._explicitHabitat = opts.habitat ? normalizeHabitat(opts.habitat) : null;
      this.habitat = this._explicitHabitat || 'land';

      // Graceful hot-plug switch for L3 animated actor sprites (default false; ?actors=1 or opts.enableL3Actors=true enables)
      let urlActors = false;
      try {
        const sp = new URLSearchParams(window.location.search);
        urlActors = (sp.get('actors') === '1' || sp.get('actors') === 'true');
      } catch (_) {}
      this.enableL3Actors = (typeof opts.enableL3Actors === 'boolean') ? opts.enableL3Actors : urlActors;
      this._actorLoading = false;

      this.manifest = null;
      this.isSingleMode = false;
      this.pausedRender = false;
      this.shipMeta = null;
      this.texShipAtlas = null;
      this.texSmithStrip = null;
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
      this._smith = null;
      this._actor = null;
      this._smokePuffs = [];
      this._sparks = [];
      this._flames = [];
      this._banners = [];
      this._birds = [];
      this._ripples = [];
      this._smokeTimer = 0;
      this._steamTimer = 0;
      this._beaconSmokeTimer = 0;
      this._brazierSmokeTimer = 0;
      this._emberTimer = 0;
      this._anvilTimer = 0;
      this._rippleTimer = 0;
      this._mistTimer = 0;
      this._fpsFrames = 0;
      this._fpsLast = performance.now();
      this._destroyed = false;
    }

    _makeBlackTex() {
      const c = document.createElement('canvas');
      c.width = 2; c.height = 2;
      const ctx = c.getContext('2d');
      ctx.fillStyle = '#000000';
      ctx.fillRect(0, 0, 2, 2);
      return PIXI.Texture.from(c);
    }

    async init() {
      if (this._destroyed) return null;
      const bust = '?v=' + Date.now();
      const manifest = await fetch(`${this.sceneDir}/scene_manifest.json${bust}`).then((r) => {
        if (!r.ok) throw new Error('HTTP ' + r.status + ' loading scene_manifest.json');
        return r.json();
      });
      if (this._destroyed) return null;
      this.manifest = manifest;
      this.isSingleMode = (manifest.mode === 'single');
      this.habitat = this._explicitHabitat || normalizeHabitat(manifest.habitat || 'land');
      this.W = manifest.resolution[0];
      this.H = manifest.resolution[1];

      // Load base 6 channels (albedo, RG16 depth, soft normal, emissive, waterMask, windMask)
      const b = manifest.base;
      const basePromises = [
        loadImage(`${this.sceneDir}/${b.albedo}${bust}`),
        loadImage(`${this.sceneDir}/${b.depth}${bust}`),
        loadImage(`${this.sceneDir}/${b.normal}${bust}`),
        loadImage(`${this.sceneDir}/${b.emissive}${bust}`),
        loadImage(`${this.sceneDir}/${b.waterMask}${bust}`),
        b.windMask ? loadImage(`${this.sceneDir}/${b.windMask}${bust}`) : Promise.resolve(null),
      ];

      // Optional L2 8-direction x 4-frame impasto Bronze Galley sprite atlas
      let shipPromise = Promise.resolve(null);
      if (manifest.shipAtlas) {
        shipPromise = fetch(`${this.sceneDir}/${manifest.shipAtlas}${bust}`)
          .then((r) => {
            if (!r.ok) throw new Error('HTTP ' + r.status + ' loading ' + manifest.shipAtlas);
            return r.json();
          })
          .then(async (meta) => {
            const img = await loadImage(`${this.sceneDir}/${meta.image}${bust}`);
            return { meta, img };
          });
      }

      // Optional L3 animated oil-painted actor spritesheet (only loaded eagerly if enableL3Actors is true; hot-pluggable via setL3ActorsEnabled!)
      const actorCfg = (this.isSingleMode && manifest.fx) ? (manifest.fx.actor || manifest.fx.smithActor) : null;
      let smithPromise = Promise.resolve(null);
      if (this.enableL3Actors && actorCfg && actorCfg.image) {
        smithPromise = loadImage(`${this.sceneDir}/${actorCfg.image}${bust}`);
      }

      // Load all L2 zone textures in parallel (including wind & optional water replacement)
      const zoneEntries = [...(manifest.zones || [])].sort((a, z) => a.zOrder - z.zOrder);
      const zonesPromise = Promise.all(zoneEntries.map(async (z) => {
        const imgs = await Promise.all([
          loadImage(`${this.sceneDir}/${z.assets.albedo}${bust}`),
          loadImage(`${this.sceneDir}/${z.assets.depth}${bust}`),
          loadImage(`${this.sceneDir}/${z.assets.normal}${bust}`),
          loadImage(`${this.sceneDir}/${z.assets.emissive}${bust}`),
          z.assets.water ? loadImage(`${this.sceneDir}/${z.assets.water}${bust}`) : Promise.resolve(null),
          z.assets.wind ? loadImage(`${this.sceneDir}/${z.assets.wind}${bust}`) : Promise.resolve(null),
        ]);
        return { meta: z, imgs };
      }));

      const [baseImgs, shipLoaded, smithImg, loadedZones] = await Promise.all([
        Promise.all(basePromises),
        shipPromise,
        smithPromise,
        zonesPromise,
      ]);
      if (this._destroyed) return null;

      // Initialize PixiJS Application
      this.app = new PIXI.Application({
        resizeTo: this.container,
        resolution: Math.min(window.devicePixelRatio || 1, 2),
        autoDensity: true,
        antialias: true,
        preserveDrawingBuffer: true,
        backgroundColor: this.habitat === 'ocean' ? 0x04111c : 0x090b0f,
        powerPreference: 'high-performance',
      });
      this.container.appendChild(this.app.view);

      // Base GPU textures (NEAREST on RG16 depth is mandatory!)
      this.texBase = {
        albedo: makePixiTex(baseImgs[0], false),
        depth: makePixiTex(baseImgs[1], true),
        normal: makePixiTex(baseImgs[2], false),
        emissive: makePixiTex(baseImgs[3], false),
        water: makePixiTex(baseImgs[4], false),
        wind: baseImgs[5] ? makePixiTex(baseImgs[5], false) : this._makeBlackTex(),
      };
      if (shipLoaded) {
        this.shipMeta = shipLoaded.meta;
        this.texShipAtlas = makePixiTex(shipLoaded.img, false);
      }
      if (smithImg) {
        this.texSmithStrip = makePixiTex(smithImg, false);
      }

      this.texSmokeList = createSmokeVariants();
      this.texSmoke = this.texSmokeList[0];
      this.texFlame = createFlameTexture();
      this.texRipple = createRippleRingTexture();
      this.texBannerCrimson = createBannerFrames(true);
      this.texBannerGold = createBannerFrames(false);
      this.texSpark = createSparkTexture();

      // Build runtime zone records + CPU alpha hit-test canvases (for zero-spoiler hover & click!)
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
          animDuration: meta.revealDuration || 1.2,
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
            wind: imgs[5] ? makePixiTex(imgs[5], false) : null,
          },
          alphaData,
        };
        this.zones.set(meta.id, rec);
        this.zoneOrder.push(rec);
      });

      this._setupRenderTargetsAndShaders();
      this._setupLivingActors();
      this._setupCameraAndInput();

      // Initial G-buffer setup / pure-wilderness composite
      this.rebuildCompositeBuffers();

      this._tickerFn = () => {
        if (this.pausedRender || this._destroyed) return;
        const dt = Math.min(0.05, this.app.ticker.deltaMS / 1000);
        this.step(dt);
      };
      this.app.ticker.add(this._tickerFn);
      if (this.pausedRender && this.app.ticker) {
        this.app.ticker.stop();
      }
      return this.manifest;
    }

    setHabitat(habitat) {
      const next = normalizeHabitat(habitat);
      if (this.habitat === next) return this.habitat;
      this.habitat = next;
      const isOc = (this.habitat === 'ocean') ? 1.0 : 0.0;
      if (this.compUniforms) this.compUniforms.uIsOcean = isOc;
      if (this.litUniforms) this.litUniforms.uIsOcean = isOc;
      for (const s of this._ships) {
        s.uniforms.uIsOcean = isOc;
        s.wakeUniforms.uIsOcean = isOc;
      }
      if (this._smith && this._smith.uniforms) {
        this._smith.uniforms.uIsOcean = isOc;
      }
      for (const fl of this._flames) {
        if (fl.sp) {
          fl.sp.tint = (this.habitat === 'ocean')
            ? ((fl.kind === 'forge') ? 0x22d3ee : 0x5eead4)
            : ((fl.kind === 'forge') ? 0xff7020 : 0xff9834);
        }
      }
      this.dirtyComposite = true;
      return this.habitat;
    }

    async setL3ActorsEnabled(enabled) {
      this.enableL3Actors = !!enabled;
      if (!this.isSingleMode || this._destroyed) return this.enableL3Actors;
      if (!this.enableL3Actors) {
        if (this.smithLayer) this.smithLayer.visible = false;
        return false;
      }
      if (this._smith) {
        if (this.smithLayer) this.smithLayer.visible = (this.state.debugView === 0);
        return true;
      }
      const sa = (this.manifest && this.manifest.fx) ? (this.manifest.fx.actor || this.manifest.fx.smithActor) : null;
      if (!sa || !sa.image || this._actorLoading) return false;
      this._actorLoading = true;
      try {
        const img = await loadImage(`${this.sceneDir}/${sa.image}?v=${Date.now()}`);
        if (this._destroyed) return false;
        this.texSmithStrip = makePixiTex(img, false);
        this._buildL3ActorMesh(sa);
        if (this.smithLayer) {
          this.smithLayer.visible = this.enableL3Actors && (this.state.debugView === 0);
        }
        return this.enableL3Actors;
      } finally {
        this._actorLoading = false;
      }
    }

    setPausedRender(paused) {
      this.pausedRender = !!paused;
      if (this.app && this.app.ticker) {
        if (this.pausedRender) this.app.ticker.stop();
        else if (!this._destroyed) this.app.ticker.start();
      }
    }

    _createRT(nearest) {
      return PIXI.RenderTexture.create({
        width: this.W,
        height: this.H,
        scaleMode: nearest ? PIXI.SCALE_MODES.NEAREST : PIXI.SCALE_MODES.LINEAR,
        resolution: 1,
      });
    }

    _syncMicroMotionUniforms() {
      const list = (this.isSingleMode && this.manifest && this.manifest.fx && Array.isArray(this.manifest.fx.microMotion))
        ? this.manifest.fx.microMotion
        : [];
      let count = 0;
      for (let i = 0; i < list.length && count < 6; i++) {
        const m = list[i];
        const kindNum = (typeof m.kind === 'number') ? m.kind : (MOTION_KIND_MAP[m.kind] || 0);
        if (!kindNum || !Array.isArray(m.rect) || m.rect.length < 4) continue;
        this.motionRect[count * 4 + 0] = Number(m.rect[0]) || 0;
        this.motionRect[count * 4 + 1] = Number(m.rect[1]) || 0;
        this.motionRect[count * 4 + 2] = Number(m.rect[2]) || 0;
        this.motionRect[count * 4 + 3] = Number(m.rect[3]) || 0;
        this.motionParams[count * 4 + 0] = kindNum;
        this.motionParams[count * 4 + 1] = (typeof m.ampPx === 'number') ? m.ampPx : 1.6;
        this.motionParams[count * 4 + 2] = (typeof m.freq === 'number') ? m.freq : 1.6;
        this.motionParams[count * 4 + 3] = (typeof m.phase === 'number') ? m.phase : (count * 1.45);
        count++;
      }
      this.litUniforms.uMotionCount = count;
    }

    _setupRenderTargetsAndShaders() {
      const W = this.W, H = this.H;
      const isOc = (this.habitat === 'ocean') ? 1.0 : 0.0;
      this.quadGeo = makeQuadGeo(W, H);

      if (this.isSingleMode) {
        // L3 Single-Scene Mode: direct base textures -> only needs sceneHDR RT!
        this.rt = { sceneHDR: this._createRT(false) };
        this.curRT = {
          albedo: this.texBase.albedo,
          depth: this.texBase.depth,
          normal: this.texBase.normal,
          emissive: this.texBase.emissive,
          water: this.texBase.water,
          wind: this.texBase.wind,
        };
      } else {
        // L2 Multi-Zone Mode: ping-pong composite targets for all 6 G-Buffer channels
        this.rt = {
          albedoA: this._createRT(false), albedoB: this._createRT(false),
          depthA: this._createRT(true),   depthB: this._createRT(true),
          normalA: this._createRT(false), normalB: this._createRT(false),
          emiA: this._createRT(false),    emiB: this._createRT(false),
          waterA: this._createRT(false),  waterB: this._createRT(false),
          windA: this._createRT(false),   windB: this._createRT(false),
          sceneHDR: this._createRT(false),
        };
        this.curRT = {
          albedo: this.rt.albedoA,
          depth: this.rt.depthA,
          normal: this.rt.normalA,
          emissive: this.rt.emiA,
          water: this.rt.waterA,
          wind: this.rt.windA,
        };

        // Compositor helper meshes
        this.compUniforms = {
          uPrevTex: this.texBase.albedo,
          uZoneTex: this.texBase.albedo,
          uZoneRect: new Float32Array([0, 0, 1, 1]),
          uProgress: 0,
          uSeed: 1,
          uMode: 0,
          uIsOcean: isOc,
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
      }

      // Main Painterly Lighting + Wind Sway + Heat Haze + L3 Physical Micro-Motion Pass -> sceneHDR RT
      this.offscreenStage = new PIXI.Container();
      this.lightPosRad = new Float32Array(24 * 4);
      this.lightColInt = new Float32Array(24 * 4);
      this.heatSources = new Float32Array(24 * 4);
      this.motionRect = new Float32Array(6 * 4);
      this.motionParams = new Float32Array(6 * 4);

      this.litUniforms = {
        uAlbedo: this.curRT.albedo,
        uDepth: this.curRT.depth,
        uNormal: this.curRT.normal,
        uEmissive: this.curRT.emissive,
        uWaterMask: this.curRT.water,
        uWindMask: this.curRT.wind,
        uHoverMask: this.texBase.albedo,
        uResolution: new Float32Array([W, H]),
        uTime: 0,
        uDebugView: 0,
        uIsOcean: isOc,
        uSunRefDir: new Float32Array(this.manifest.sunRefDir || [-0.58, -0.42, 0.70]),
        uSunDir: new Float32Array([-0.58, -0.42, 0.70]),
        uKeyTint: new Float32Array([1.04, 1.04, 1.05]),
        uShadowTint: new Float32Array([0.95, 0.97, 1.03]),
        uRimColor: new Float32Array([0.72, 0.70, 0.66]),
        uRimStrength: 0.06,
        uFogColor: new Float32Array([0.54, 0.62, 0.74]),
        uFogStrength: 0.10,
        uNightFactor: 0.0,
        uCloudStrength: 0.8,
        uDepthGateWidth: this.isSingleMode ? 0.16 : 0.038,
        uSunbeamStrength: 0.0,
        uLightCount: 0,
        uLightPosRad: this.lightPosRad,
        uLightColInt: this.lightColInt,
        uHeatCount: 0,
        uHeatSources: this.heatSources,
        uMotionCount: 0,
        uMotionRect: this.motionRect,
        uMotionParams: this.motionParams,
        uHoverActive: 0.0,
        uHoverRect: new Float32Array([0, 0, 1, 1]),
        uHoverPulse: 1.0,
      };
      this._syncMicroMotionUniforms();

      this.litMesh = new PIXI.Mesh(
        this.quadGeo,
        PIXI.Shader.from(BASE_VERT, PAINTERLY_LIT_FRAG, this.litUniforms)
      );
      this.offscreenStage.addChild(this.litMesh);

      // L3 Oil-Painted Animated Protagonist inside HDR stage (inherits ACES, bloom & 2.5D parallax; gated by enableL3Actors!)
      this.smithLayer = new PIXI.Container();
      this.smithLayer.visible = this.enableL3Actors;
      this.offscreenStage.addChild(this.smithLayer);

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
        uBloomStrength: 0.30,
        uDebugView: 0,
      };
      this.postMesh = new PIXI.Mesh(
        this.quadGeo,
        PIXI.Shader.from(BASE_VERT, POST_PARALLAX_FRAG, this.postUniforms)
      );
      this.displayContainer = new PIXI.Container();
      this.displayContainer.addChild(this.postMesh);

      // Post-Reinhard living accents in exact 1344x756 scene space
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

    _buildL3ActorMesh(sa) {
      if (!this.texSmithStrip || !sa || !this.smithLayer) return;
      const isOc = (this.habitat === 'ocean') ? 1.0 : 0.0;
      const fw = sa.frameWidth || 256;
      const fh = sa.frameHeight || 256;
      const fCount = Number(sa.frameCount || 15);
      const cols = Number(sa.cols || (fCount === 15 ? 5 : fCount));
      const rows = Number(sa.rows || Math.max(1, Math.ceil(fCount / cols)));
      const ax = (sa.anchor && sa.anchor[0]) || Math.round(fw * 0.5);
      const ay = (sa.anchor && sa.anchor[1]) || Math.round(fh * 0.94);
      const bPos = sa.bouncePos || [0.86, 0.62];
      const bCol = sa.bounceColor || [1.02, 0.40, 0.08];
      const bInt = (typeof sa.bounceIntensity === 'number') ? sa.bounceIntensity : 0.96;
      const bFall = (typeof sa.bounceFalloff === 'number') ? sa.bounceFalloff : 3.2;
      const nightAmb = (typeof sa.nightAmbientScale === 'number') ? sa.nightAmbientScale : 0.85;

      const actorUniforms = {
        uStripTex: this.texSmithStrip,
        uFrameIdx: 0.0,
        uGridCols: cols,
        uGridRows: rows,
        uFootShadowPos: new Float32Array([ax / fw, Math.min(0.97, (ay + 2) / fh)]),
        uKeyTint: this.litUniforms.uKeyTint,
        uShadowTint: this.litUniforms.uShadowTint,
        uRimColor: this.litUniforms.uRimColor,
        uNightFactor: 0.0,
        uAnvilFlash: 0.0,
        uBouncePos: new Float32Array([bPos[0], bPos[1]]),
        uBounceColor: new Float32Array([bCol[0], bCol[1], bCol[2]]),
        uBounceIntensity: bInt,
        uBounceFalloff: bFall,
        uNightAmbientScale: nightAmb,
        uTime: 0.0,
        uIsOcean: isOc,
      };
      const actorGeo = new PIXI.Geometry()
        .addAttribute('aVertexPosition', [
          -ax,      -ay,
           fw - ax, -ay,
           fw - ax,  fh - ay,
          -ax,       fh - ay,
        ], 2)
        .addAttribute('aUvs', [0, 0, 1, 0, 1, 1, 0, 1], 2)
        .addIndex([0, 1, 2, 0, 2, 3]);
      const actorMesh = new PIXI.Mesh(
        actorGeo,
        PIXI.Shader.from(BASE_VERT, ACTOR_LIT_FRAG, actorUniforms)
      );
      actorMesh.position.set(sa.u * this.W, sa.v * this.H);
      actorMesh.scale.set(sa.scale || 0.92);
      this.smithLayer.addChild(actorMesh);

      const eventFrames = Array.isArray(sa.eventFrames)
        ? sa.eventFrames
        : (typeof sa.strikeFrame === 'number' ? [sa.strikeFrame] : []);

      this._smith = {
        mesh: actorMesh,
        uniforms: actorUniforms,
        cfg: sa,
        frameCount: fCount,
        cols,
        rows,
        fps: Number(sa.fps || (fCount >= 12 ? 13.5 : 0)),
        eventFrames,
        eventType: sa.eventType || 'anvil_sparks',
        eventU: (typeof sa.eventU === 'number') ? sa.eventU : (sa.strikeU ?? sa.u),
        eventV: (typeof sa.eventV === 'number') ? sa.eventV : (sa.strikeV ?? sa.v),
        currentFrame: 0,
        lastFrame: -1,
        flash: 0.0,
        lockedFrame: null,
      };
      this._actor = this._smith;
    }

    _setupLivingActors() {
      const riverRec = this.zones.get('river');
      const horizonY = this.manifest.horizonY || 0.135;
      const isOc = (this.habitat === 'ocean') ? 1.0 : 0.0;

      // 1. L2 River Merchant Fleet (8-dir x 4-frame impasto oil bronze galleys + depth-occluded wakes)
      if (!this.isSingleMode && this.texShipAtlas && this.shipMeta && riverRec && riverRec.meta.fx && riverRec.meta.fx.shipRoute) {
        const baseW = 74;
        const baseH = 74;
        const wakeW = baseW * 2.8;
        const wakeH = baseW * 1.9;
        const ax = (this.shipMeta.anchor && this.shipMeta.anchor[0]) || 0.50;
        const ay = (this.shipMeta.anchor && this.shipMeta.anchor[1]) || 0.76;

        const shipConfigs = [
          { u: riverRec.meta.fx.bridgeShipU || 0.352, speed:  0.021, phase: 0.0, sizeMult: 1.02 },
          { u: 0.695,                                 speed: -0.019, phase: 2.6, sizeMult: 0.94 },
          { u: 0.865,                                 speed:  0.021, phase: 4.9, sizeMult: 0.88 },
        ];

        for (const cfg of shipConfigs) {
          const uniforms = {
            uShipAtlas: this.texShipAtlas,
            uDepth: this.curRT.depth,
            uDirA: 7.0,
            uDirB: 7.0,
            uDirBlend: 0.0,
            uRowFrame: 0.0,
            uBowUv: new Float32Array([0.76, 0.56]),
            uScenePos: new Float32Array([0.5, 0.5]),
            uSceneSize: new Float32Array([baseW / this.W, baseH / this.H]),
            uAnchor: new Float32Array([ax, ay]),
            uHorizonY: horizonY,
            uWaterDepth: 0.25,
            uMastDepthSlope: 0.022,
            uOpacity: 0.0,
            uKeyTint: this.litUniforms.uKeyTint,
            uShadowTint: this.litUniforms.uShadowTint,
            uRimColor: this.litUniforms.uRimColor,
            uNightFactor: 0.0,
            uTime: 0.0,
            uPhase: cfg.phase,
            uIsOcean: isOc,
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
            uIsOcean: isOc,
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
            throttle: 1.0,
            phase: cfg.phase,
            sizeMult: cfg.sizeMult,
          });
        }
      }

      // 1B. L3 Animated 15-Frame (or legacy 4-Frame) Oil-Painted Protagonist Actor (gated by enableL3Actors!)
      const sa = (this.isSingleMode && this.manifest.fx) ? (this.manifest.fx.actor || this.manifest.fx.smithActor) : null;
      if (this.isSingleMode && this.enableL3Actors && this.texSmithStrip && sa) {
        this._buildL3ActorMesh(sa);
      }

      // 2. Dusk/Night-ONLY Ultra-Restrained Ember/Bio-Lum Whispers (0% daytime white washout!)
      const addFlame = (zoneId, u, v, scale, kind) => {
        const sp = new PIXI.Sprite(this.texFlame);
        sp.anchor.set(0.5, 0.88);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(u * this.W, v * this.H);
        sp.tint = (this.habitat === 'ocean')
          ? ((kind === 'forge') ? 0x22d3ee : 0x5eead4)
          : ((kind === 'forge') ? 0xff7020 : 0xff9834);
        sp.alpha = 0;
        this.flameLayer.addChild(sp);
        this._flames.push({
          zoneId,
          kind,
          sp,
          baseX: u * this.W,
          baseY: v * this.H,
          scale,
          phase: Math.random() * 6.28,
        });
      };

      const addBanners = (zoneId, banners, scaleMult) => {
        for (const bn of (banners || [])) {
          const isCrimson = bn.color !== 'gold';
          const frames = isCrimson ? this.texBannerCrimson : this.texBannerGold;
          const sp = new PIXI.Sprite(frames[0]);
          sp.anchor.set(4 / 28, 22 / 24);
          sp.position.set(bn.u * this.W, bn.v * this.H);
          sp.scale.set((bn.scale || 0.75) * scaleMult);
          sp.visible = zoneId === null;
          this.bannerLayer.addChild(sp);
          this._banners.push({
            zoneId,
            sp,
            frames,
            phase: Math.random() * 6.28,
          });
        }
      };

      if (this.isSingleMode) {
        const fx = this.manifest.fx || {};
        for (const fn of (fx.furnaces || [])) {
          addFlame(null, fn.u, fn.v, 0.56 * (fn.scale || 1.0), 'forge');
        }
        for (const bz of (fx.braziers || [])) {
          addFlame(null, bz.u, bz.v, 0.44 * (bz.scale || 1.0), 'brazier');
        }
        addBanners(null, fx.banners, 1.05);
      } else {
        for (const z of this.zoneOrder) {
          const zfx = z.meta.fx || {};
          for (const fn of (zfx.furnaces || [])) {
            addFlame(z.id, fn.u, fn.v, 0.36 * (fn.scale || 1.0), 'forge');
          }
          for (const bz of (zfx.braziers || [])) {
            const bScale = (z.id === 'river') ? 0.25 : 0.23;
            addFlame(z.id, bz.u, bz.v, bScale * (bz.scale || 1.0), 'brazier');
          }
          if (zfx.beacon) {
            const bc = zfx.beacon;
            addFlame(z.id, bc.u, bc.v, 0.36 * (bc.scale || 1.0), 'beacon');
          }
          if (z.id === 'quarry' && z.meta.pointLights) {
            for (const pl of z.meta.pointLights) {
              addFlame('quarry', pl.u, pl.v, 0.20, 'brazier');
            }
          }
          addBanners(z.id, zfx.banners, 0.78);
        }

        // 4. Distant Canyon-Scale Atmospheric Birds (tiny feathered silhouettes blended into haze!)
        const birdConfigs = [
          { cx: 0.24, cy: 0.18, rx: 0.085, ry: 0.022, speed:  0.14, phase: 0.4, size: 2.1, flapFreq: 5.4 },
          { cx: 0.28, cy: 0.20, rx: 0.075, ry: 0.020, speed:  0.15, phase: 1.2, size: 1.8, flapFreq: 6.1 },
          { cx: 0.62, cy: 0.15, rx: 0.110, ry: 0.026, speed: -0.12, phase: 2.5, size: 2.0, flapFreq: 5.0 },
          { cx: 0.72, cy: 0.22, rx: 0.095, ry: 0.028, speed:  0.13, phase: 4.1, size: 2.2, flapFreq: 5.7 },
          { cx: 0.48, cy: 0.13, rx: 0.120, ry: 0.018, speed: -0.11, phase: 5.2, size: 1.7, flapFreq: 6.4 },
        ];
        for (const bc of birdConfigs) {
          const gfx = new PIXI.Graphics();
          this.birdLayer.addChild(gfx);
          this._birds.push({ gfx, ...bc });
        }
      }
    }

    // =========================================================================
    // Dynamic Multi-Channel Compositing (Executes ONLY when state/anim changes)
    // =========================================================================
    rebuildCompositeBuffers() {
      if (this.isSingleMode) {
        this.litUniforms.uAlbedo = this.texBase.albedo;
        this.litUniforms.uDepth = this.texBase.depth;
        this.litUniforms.uNormal = this.texBase.normal;
        this.litUniforms.uEmissive = this.texBase.emissive;
        this.litUniforms.uWaterMask = this.texBase.water;
        this.litUniforms.uWindMask = this.texBase.wind;
        this.postUniforms.uDepthTex = this.texBase.depth;
        this.dirtyComposite = false;
        return;
      }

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

      // 1. Albedo, Normal, Emissive, Water, Wind
      this.curRT.albedo   = compositeChannel(this.texBase.albedo,   this.rt.albedoA, this.rt.albedoB, 0, 'albedo');
      this.curRT.normal   = compositeChannel(this.texBase.normal,   this.rt.normalA, this.rt.normalB, 1, 'normal');
      this.curRT.emissive = compositeChannel(this.texBase.emissive, this.rt.emiA,    this.rt.emiB,    2, 'emissive');
      this.curRT.water    = compositeChannel(this.texBase.water,    this.rt.waterA,  this.rt.waterB,  3, 'water');
      this.curRT.wind     = compositeChannel(this.texBase.wind,     this.rt.windA,   this.rt.windB,   3, 'wind');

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
      this.litUniforms.uWindMask = this.curRT.wind;
      this.postUniforms.uDepthTex = this.curRT.depth;
      for (const s of this._ships) {
        s.uniforms.uDepth = this.curRT.depth;
        s.wakeUniforms.uDepth = this.curRT.depth;
        s.wakeUniforms.uWaterMask = this.curRT.water;
      }
      this.dirtyComposite = false;
    }

    // =========================================================================
    // Public Zone Unlock / Control API (Arbitrary Order + Wonder Dependency)
    // =========================================================================
    setZoneUnlocked(zoneId, unlocked, opts = {}) {
      const rec = this.zones.get(zoneId);
      if (!rec) return false;
      const target = !!unlocked;
      const instant = !!opts.instant;

      // Enforce prerequisite dependency (e.g. wonder_bronze requires center!)
      if (target && rec.meta.requiresZone) {
        const req = this.zones.get(rec.meta.requiresZone);
        if (!req || !req.unlocked) return false;
      }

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
        rec.animDuration = target ? (rec.meta.revealDuration || 1.2) : 0.45;
        if (target) {
          this._burstUnlockStarfire(rec);
        }
      }

      // Cascade-hide any dependent zone (e.g. disabling center automatically hides wonder_bronze!)
      if (!target) {
        for (const dz of this.zoneOrder) {
          if (dz.meta.requiresZone === zoneId && (dz.unlocked || dz.progress > 0.001)) {
            this.setZoneUnlocked(dz.id, false, { ...opts, _silent: true });
          }
        }
      }

      this.dirtyComposite = true;
      if (!opts._silent && this.onZoneStateChange) this.onZoneStateChange(this.getUnlockedIds());
      return true;
    }

    toggleZone(zoneId) {
      const rec = this.zones.get(zoneId);
      if (!rec) return false;
      return this.setZoneUnlocked(zoneId, !rec.unlocked);
    }

    resetAllZones(opts = {}) {
      // Lock dependents first (reverse zOrder), then base districts
      for (let i = this.zoneOrder.length - 1; i >= 0; i--) {
        this.setZoneUnlocked(this.zoneOrder[i].id, false, { ...opts, _silent: true });
      }
      if (this.state.hoveredZoneId) {
        this.state.hoveredZoneId = null;
        if (this.onHoverZone) this.onHoverZone(null, 0, 0);
      }
      if (this.onZoneStateChange) this.onZoneStateChange(this.getUnlockedIds());
    }

    unlockAllZones(opts = {}) {
      let delay = 0;
      const includeWonder = !!opts.includeWonder;
      for (const z of this.zoneOrder) {
        if (z.meta.isWonder && !includeWonder) continue;
        if (opts.instant) {
          this.setZoneUnlocked(z.id, true, { instant: true });
        } else if (!z.unlocked) {
          const id = z.id;
          setTimeout(() => {
            if (!this._destroyed) this.setZoneUnlocked(id, true);
          }, delay);
          delay += 160;
        }
      }
    }

    getUnlockedIds() {
      return this.zoneOrder.filter((z) => z.unlocked).map((z) => z.id);
    }

    setHour(h) {
      const n = Number(h);
      if (!isFinite(n)) return;
      this.state.hour = ((n % 24) + 24) % 24;
    }

    setDebugView(mode) {
      this.state.debugView = mode | 0;
      this.litUniforms.uDebugView = this.state.debugView;
      this.postUniforms.uDebugView = this.state.debugView;
      const showLive = (this.state.debugView === 0);
      this.smithLayer.visible = showLive && this.enableL3Actors;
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
    // Camera: Pan, Zoom (0.85x ~ 2.4x), Micro-Parallax, Hover & Zone Click
    // =========================================================================
    _setupCameraAndInput() {
      const wrap = this.container;
      const fitCamera = () => {
        if (this._destroyed || !this.app || !this.app.screen) return;
        const vw = this.app.screen.width;
        const vh = this.app.screen.height;
        // Slight 1.015 cover margin prevents micro-parallax edge clamping
        this.state.baseScale = Math.max(vw / this.W, vh / this.H) * 1.015;
        this.applyCameraTransform();
      };
      this._fitCamera = fitCamera;

      let dragging = false, downX = 0, downY = 0, lastX = 0, lastY = 0, moved = false;
      const onPointerDown = (e) => {
        if (this.pausedRender || this._destroyed || e.button !== 0) return;
        dragging = true;
        moved = false;
        downX = lastX = e.clientX;
        downY = lastY = e.clientY;
        wrap.classList.add('dragging');
      };
      const onPointerMove = (e) => {
        if (this.pausedRender || this._destroyed || !this.app || !this.app.view) return;
        const rect = this.app.view.getBoundingClientRect();
        if (rect.width < 2 || rect.height < 2) return;
        const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        const ny = ((e.clientY - rect.top) / rect.height) * 2 - 1;
        this.state.parallaxTarget[0] = Math.max(-1, Math.min(1, nx));
        this.state.parallaxTarget[1] = Math.max(-1, Math.min(1, ny));

        if (dragging) {
          if (Math.hypot(e.clientX - downX, e.clientY - downY) > 5) moved = true;
          this.state.panX += e.clientX - lastX;
          this.state.panY += e.clientY - lastY;
          lastX = e.clientX;
          lastY = e.clientY;
          this.applyCameraTransform();
          this._clearHover();
          return;
        }
        if (!this.isSingleMode) {
          this._updateZeroSpoilerHover(e.clientX, e.clientY);
        }
      };
      const onPointerUp = (e) => {
        if (!dragging) return;
        dragging = false;
        wrap.classList.remove('dragging');
        if (!moved && !this.isSingleMode && !this.pausedRender && !this._destroyed && this.onClickZone) {
          this._updateZeroSpoilerHover(e.clientX, e.clientY);
          if (this.state.hoveredZoneId) {
            const rec = this.zones.get(this.state.hoveredZoneId);
            if (rec && rec.unlocked && rec.progress > 0.65) {
              this.onClickZone(rec.meta);
            }
          }
        }
      };
      const onPointerLeave = () => {
        this.state.parallaxTarget[0] = 0;
        this.state.parallaxTarget[1] = 0;
        this._clearHover();
      };
      const onWheel = (e) => {
        if (this.pausedRender || this._destroyed || !this.app || !this.app.view) return;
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
      };

      wrap.addEventListener('pointerdown', onPointerDown);
      window.addEventListener('pointermove', onPointerMove);
      window.addEventListener('pointerup', onPointerUp);
      wrap.addEventListener('pointerleave', onPointerLeave);
      wrap.addEventListener('wheel', onWheel, { passive: false });
      window.addEventListener('resize', fitCamera);

      this._cleanupListeners = () => {
        wrap.removeEventListener('pointerdown', onPointerDown);
        window.removeEventListener('pointermove', onPointerMove);
        window.removeEventListener('pointerup', onPointerUp);
        wrap.removeEventListener('pointerleave', onPointerLeave);
        wrap.removeEventListener('wheel', onWheel);
        window.removeEventListener('resize', fitCamera);
      };
      fitCamera();
    }

    applyCameraTransform() {
      if (this._destroyed || !this.app || !this.app.screen) return;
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
      if (this.onZoomChange && !this.pausedRender) this.onZoomChange(this.state.zoom);
    }

    zoomBy(delta) {
      if (this._destroyed || !this.app) return false;
      const d = Number(delta) || 0;
      if (Math.abs(d) < 1e-4) return false;
      const nextZoom = Math.max(0.85, Math.min(2.4, this.state.zoom + d));
      if (Math.abs(nextZoom - this.state.zoom) < 1e-4) return false;
      this.state.zoom = nextZoom;
      this.applyCameraTransform();
      return true;
    }

    resize() {
      if (this._destroyed || !this.app) return;
      if (typeof this.app.resize === 'function') {
        try { this.app.resize(); } catch (_) {}
      }
      if (typeof this._fitCamera === 'function') {
        this._fitCamera();
      }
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
    // Living Particles: Starfire Dust (1.2s Zone / 1.5s Grand Wonder), Smoke & FX
    // =========================================================================
    _burstUnlockStarfire(zoneRec) {
      const r = zoneRec.meta.rect;
      const isWonder = !!zoneRec.meta.isWonder;
      const isOc = (this.habitat === 'ocean');
      const durScale = (zoneRec.meta.revealDuration || 1.2) / 1.2;

      // 1. Subtle warm limestone-gold (land) or cool aqua-mist (ocean) dust veil wisps
      const dustCount = isWonder ? 34 : 20;
      let dSpawned = 0, dTries = 0;
      while (dSpawned < dustCount && dTries < dustCount * 6) {
        dTries++;
        const lx = Math.floor(Math.random() * r.w);
        const ly = Math.floor(Math.random() * r.h);
        if (zoneRec.alphaData[(ly * r.w + lx) * 4 + 3] < 60) continue;
        const dist = Math.hypot((lx / r.w - 0.5) * 1.15, (ly / r.h - 0.58) * 1.05);
        const tex = this.texSmokeList[Math.floor(Math.random() * this.texSmokeList.length)];
        const sp = new PIXI.Sprite(tex);
        sp.anchor.set(0.5);
        sp.position.set(r.x + lx, r.y + ly);
        const sc = (isWonder ? 0.28 : 0.24) + Math.random() * 0.28;
        sp.scale.set(sc);
        sp.tint = isOc
          ? (isWonder ? (Math.random() < 0.6 ? 0x67e8f9 : 0x2dd4bf) : (Math.random() < 0.5 ? 0x5eead4 : 0x38bdf8))
          : (isWonder ? (Math.random() < 0.6 ? 0xf2cb7c : 0xe0a958) : (Math.random() < 0.5 ? 0xdcb47c : 0xc89a64));
        sp.rotation = Math.random() * 6.28;
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp,
          zoneId: zoneRec.id,
          isDust: true,
          vx: (isWonder ? 5 : 8) + (Math.random() - 0.3) * 14,
          vy: (isWonder ? -14 : -8) - Math.random() * 14,
          gravity: 0,
          life: 0,
          maxLife: (1.05 + Math.random() * 0.58) * durScale,
          delay: Math.min(0.95, dist * 0.72 * durScale) + Math.random() * 0.16,
          baseScale: sc,
          maxAlpha: (isWonder ? 0.16 : 0.12) + Math.random() * 0.08,
          wobble: Math.random() * 6.28,
        });
        dSpawned++;
      }

      // 2. Fine wind-drifting gold-leaf (land) or cyan bio-lum (ocean) ember motes
      const count = isWonder ? 280 : 150;
      let spawned = 0, tries = 0;
      const palette = isOc
        ? (isWonder ? [0xccfbf1, 0x67e8f9, 0x22d3ee, 0x2dd4bf, 0x0ea5e9] : [0x99f6e4, 0x5eead4, 0x38bdf8, 0x22d3ee])
        : (isWonder ? [0xfff5cc, 0xffe28c, 0xf8c34c, 0xeb9b2e, 0xd87c24] : [0xffe7a8, 0xf7c25e, 0xe89c38, 0xd87e28]);
      while (spawned < count && tries < count * 5) {
        tries++;
        const lx = Math.floor(Math.random() * r.w);
        const ly = Math.floor(Math.random() * r.h);
        if (zoneRec.alphaData[(ly * r.w + lx) * 4 + 3] < 40) continue;
        const dist = Math.hypot((lx / r.w - 0.5) * 1.15, (ly / r.h - 0.58) * 1.05);
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(r.x + lx, r.y + ly);
        const sc = (isWonder ? 0.16 : 0.13) + Math.random() * (isWonder ? 0.25 : 0.21);
        sp.scale.set(sc * 0.85, sc * (1.05 + Math.random() * 0.50));
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp,
          zoneId: zoneRec.id,
          isDust: false,
          vx: (isWonder ? 6 : 10) + (Math.random() - 0.45) * 32,
          vy: (isWonder ? -26 : -18) - Math.random() * (isWonder ? 44 : 34),
          gravity: 0,
          life: 0,
          maxLife: (0.78 + Math.random() * 0.80) * durScale,
          delay: Math.min(1.12, dist * 0.78 * durScale) + Math.random() * 0.18,
          baseScale: sc,
          maxAlpha: (isWonder ? 0.62 : 0.48) + Math.random() * 0.36,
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
        zoneId: opts.zoneId || null,
        isSteam: !!opts.isSteam,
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

    _spawnBrazierEmber(zoneId, u, v, isForge, scaleBoost = 1.0) {
      const sp = new PIXI.Sprite(this.texSpark);
      sp.anchor.set(0.5);
      sp.blendMode = PIXI.BLEND_MODES.ADD;
      sp.position.set(u * this.W + (Math.random() - 0.5) * 10 * scaleBoost, v * this.H);
      const sc = (isForge ? (0.11 + Math.random() * 0.08) : (0.08 + Math.random() * 0.06)) * scaleBoost;
      sp.scale.set(sc * 0.8, sc * 1.15);
      sp.tint = (this.habitat === 'ocean')
        ? (isForge ? 0x22d3ee : 0x5eead4)
        : (isForge ? 0xff7a24 : 0xffbe48);
      sp.alpha = 0;
      this.sparkLayer.addChild(sp);
      this._sparks.push({
        sp,
        zoneId: zoneId || null,
        isDust: false,
        vx: (5 + (Math.random() - 0.35) * 14) * scaleBoost,
        vy: (-14 - Math.random() * 18) * scaleBoost,
        gravity: 0,
        life: 0,
        maxLife: 0.72 + Math.random() * 0.65,
        delay: 0,
        baseScale: sc,
        maxAlpha: isForge ? 0.58 : 0.40,
        wobble: Math.random() * 6.28,
      });
    }

    _spawnAnvilSparks(anvil, isCloseup = false) {
      // Crisp parabolic hammer-strike / molten splash spark shower
      const n = isCloseup ? (18 + Math.floor(Math.random() * 8)) : (7 + Math.floor(Math.random() * 4));
      const palette = (this.habitat === 'ocean')
        ? [0xccfbf1, 0x67e8f9, 0x22d3ee, 0x0ea5e9]
        : [0xfff4c2, 0xffc452, 0xff7e24, 0xe85614];
      for (let i = 0; i < n; i++) {
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        const spread = isCloseup ? 7 : 4;
        sp.position.set(anvil.u * this.W + (Math.random() - 0.5) * spread, anvil.v * this.H);
        const sc = isCloseup ? (0.15 + Math.random() * 0.14) : (0.09 + Math.random() * 0.07);
        sp.scale.set(sc * 0.72, sc * 1.45);
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        const angle = -Math.PI * (0.12 + Math.random() * 0.76);
        const spd = isCloseup ? (52 + Math.random() * 98) : (22 + Math.random() * 34);
        this._sparks.push({
          sp,
          zoneId: this.isSingleMode ? null : 'industry',
          isDust: false,
          vx: Math.cos(angle) * spd,
          vy: Math.sin(angle) * spd - (isCloseup ? 24 : 0),
          gravity: isCloseup ? 195 : 82,
          life: 0,
          maxLife: isCloseup ? (0.48 + Math.random() * 0.42) : (0.40 + Math.random() * 0.30),
          delay: Math.random() * 0.04,
          baseScale: sc,
          maxAlpha: isCloseup ? 0.94 : 0.78,
          wobble: Math.random() * 6.28,
        });
      }
    }

    _spawnRockChips(origin) {
      // Pickaxe strike on copper-veined quarry rock: tiny stone chips + subtle bronze-rock sparks + dust puff
      const n = 11 + Math.floor(Math.random() * 5);
      const isOc = (this.habitat === 'ocean');
      const palette = isOc
        ? [0x94a3b8, 0x64748b, 0x5eead4, 0x67e8f9, 0x22d3ee]
        : [0xd4b996, 0x9c8b78, 0x67a38c, 0xffd27a, 0xff9b3a];
      for (let i = 0; i < n; i++) {
        const isSpark = i < 4;
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        if (isSpark) sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(origin.u * this.W + (Math.random() - 0.5) * 8, origin.v * this.H + (Math.random() - 0.5) * 6);
        const sc = isSpark ? (0.12 + Math.random() * 0.10) : (0.10 + Math.random() * 0.09);
        sp.scale.set(sc * 0.85, sc * (isSpark ? 1.35 : 0.95));
        sp.tint = isSpark ? palette[3 + (i % 2)] : palette[i % 3];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        const angle = -Math.PI * (0.25 + Math.random() * 0.65);
        const spd = 38 + Math.random() * 72;
        this._sparks.push({
          sp,
          zoneId: null,
          isDust: false,
          vx: Math.cos(angle) * spd,
          vy: Math.sin(angle) * spd - 16,
          gravity: 225,
          life: 0,
          maxLife: 0.42 + Math.random() * 0.34,
          delay: Math.random() * 0.03,
          baseScale: sc,
          maxAlpha: isSpark ? 0.84 : 0.68,
          wobble: Math.random() * 6.28,
        });
      }
      // Subtle limestone impact dust wisp
      const tex = this.texSmokeList[Math.floor(Math.random() * this.texSmokeList.length)];
      const dsp = new PIXI.Sprite(tex);
      dsp.anchor.set(0.5);
      dsp.position.set(origin.u * this.W, origin.v * this.H);
      dsp.scale.set(0.22);
      dsp.tint = isOc ? 0x67e8f9 : 0xcbb698;
      dsp.alpha = 0;
      this.sparkLayer.addChild(dsp);
      this._sparks.push({
        sp: dsp, zoneId: null, isDust: true,
        vx: -10 + Math.random() * 14, vy: -14 - Math.random() * 10,
        gravity: 0, life: 0, maxLife: 0.95, delay: 0, baseScale: 0.22, maxAlpha: 0.18, wobble: 0,
      });
    }

    _spawnIncenseEmbers(origin) {
      // Sacred bronze altar incense offering: delicate rising golden incense motes + fragrant wisp
      const n = 10 + Math.floor(Math.random() * 5);
      const palette = (this.habitat === 'ocean')
        ? [0xccfbf1, 0x67e8f9, 0x2dd4bf]
        : [0xfff0b8, 0xffcc64, 0xf29a34];
      for (let i = 0; i < n; i++) {
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        sp.position.set(origin.u * this.W + (Math.random() - 0.5) * 18, origin.v * this.H + (Math.random() - 0.5) * 6);
        const sc = 0.11 + Math.random() * 0.10;
        sp.scale.set(sc * 0.85, sc * 1.25);
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp, zoneId: null, isDust: false,
          vx: 4 + (Math.random() - 0.45) * 18,
          vy: -22 - Math.random() * 28,
          gravity: 0, life: 0, maxLife: 0.85 + Math.random() * 0.72,
          delay: Math.random() * 0.08, baseScale: sc, maxAlpha: 0.65, wobble: Math.random() * 6.28,
        });
      }
      this._spawnSmokePuff({ u: origin.u, v: origin.v, scale: 0.85, driftX: 0.32 }, {
        zoneId: null, isSteam: true, scale: 0.68, riseSpeed: 14, maxLife: 3.0, expand: 2.8, maxAlpha: 0.095, curlAmp: 6.0, spreadPx: 10, underglow: true,
      });
    }

    _spawnWheatChaff(origin) {
      // Sickle reap sweep: soft sunlit golden wheat chaff motes drifting gently downwind
      const n = 7 + Math.floor(Math.random() * 4);
      const palette = (this.habitat === 'ocean')
        ? [0x5eead4, 0x2dd4bf, 0x38bdf8]
        : [0xf2cf74, 0xdfb152, 0xc9963e];
      for (let i = 0; i < n; i++) {
        const sp = new PIXI.Sprite(this.texSpark);
        sp.anchor.set(0.5);
        sp.position.set(origin.u * this.W + (Math.random() - 0.5) * 18, origin.v * this.H + (Math.random() - 0.5) * 12);
        const sc = 0.09 + Math.random() * 0.07;
        sp.scale.set(sc * 0.75, sc * 1.15);
        sp.tint = palette[Math.floor(Math.random() * palette.length)];
        sp.alpha = 0;
        this.sparkLayer.addChild(sp);
        this._sparks.push({
          sp, zoneId: null, isDust: false,
          vx: 14 + Math.random() * 22,
          vy: -12 - Math.random() * 14,
          gravity: 24, life: 0, maxLife: 0.85 + Math.random() * 0.55,
          delay: Math.random() * 0.06, baseScale: sc, maxAlpha: 0.55, wobble: Math.random() * 6.28,
        });
      }
    }

    _spawnAmbientDust(todNight) {
      // Gentle sun-caught canyon/courtyard motes (cool bio-plankton in ocean mode!)
      const sp = new PIXI.Sprite(this.texSpark);
      sp.anchor.set(0.5);
      sp.blendMode = PIXI.BLEND_MODES.ADD;
      sp.position.set(Math.random() * this.W, (0.15 + Math.random() * 0.72) * this.H);
      const sc = 0.09 + Math.random() * 0.09;
      sp.scale.set(sc, sc);
      sp.tint = (this.habitat === 'ocean')
        ? (Math.random() < 0.5 ? 0x67e8f9 : 0x5eead4)
        : (todNight > 0.6 ? 0x9ab8e8 : 0xfce0a4);
      sp.alpha = 0;
      this.sparkLayer.addChild(sp);
      this._sparks.push({
        sp, zoneId: null, isDust: false,
        vx: 8 + Math.random() * 12,
        vy: -3 + (Math.random() - 0.5) * 8,
        gravity: 0, life: 0, maxLife: 2.6 + Math.random() * 1.8,
        delay: 0, baseScale: sc, maxAlpha: lerp(0.24, 0.10, todNight), wobble: Math.random() * 6.28,
      });
    }

    _spawnWaterfallMist(wf, todNight) {
      // Soft painterly splash mist wisp hovering gently at the foot of an aqueduct waterfall
      const tex = this.texSmokeList[Math.floor(Math.random() * this.texSmokeList.length)];
      const sp = new PIXI.Sprite(tex);
      sp.anchor.set(0.5);
      sp.position.set(
        wf.u * this.W + (Math.random() - 0.5) * 18 * (wf.scale || 1.0),
        wf.v * this.H + (Math.random() - 0.5) * 6
      );
      const sc = (0.15 + Math.random() * 0.10) * (wf.scale || 1.0);
      sp.scale.set(sc);
      sp.tint = (this.habitat === 'ocean')
        ? 0x67e8f9
        : (todNight > 0.6 ? 0x6f96ba : 0xd8ebe6);
      sp.alpha = 0;
      sp.rotation = Math.random() * 6.28;
      this.sparkLayer.addChild(sp);
      this._sparks.push({
        sp, zoneId: null, isDust: true,
        vx: (Math.random() - 0.35) * 14,
        vy: -7 - Math.random() * 8,
        gravity: 0, life: 0, maxLife: 1.35 + Math.random() * 0.65,
        delay: 0, baseScale: sc, maxAlpha: lerp(0.14, 0.06, todNight), wobble: Math.random() * 6.28,
      });
    }

    _spawnJettyRipple(jetty) {
      const sp = new PIXI.Sprite(this.texRipple);
      sp.anchor.set(0.5);
      sp.position.set(
        jetty.u * this.W + (Math.random() - 0.5) * 5,
        jetty.v * this.H + (Math.random() - 0.5) * 2
      );
      const initSc = (0.28 + Math.random() * 0.09) * (jetty.scale || 1.0);
      // STRICT 2.5D flattened water-plane ellipse (NEVER circular rings!)
      sp.scale.set(initSc, initSc * 0.35);
      sp.alpha = 0;
      this.rippleLayer.addChild(sp);
      this._ripples.push({
        sp,
        life: 0,
        maxLife: 2.8 + Math.random() * 0.9,
        initSc,
        endSc: initSc * (2.5 + Math.random() * 0.6),
        maxAlpha: 0.11 + Math.random() * 0.05,
      });
    }

    // =========================================================================
    // Main 60FPS Update & Render Loop
    // =========================================================================
    step(dtSec, skipRender) {
      if (this._destroyed) return;
      this.elapsed += dtSec;

      // 1. Advance L2 Zone Reveal Animations (1.2s Districts / 1.5s Grand Wonder)
      if (!this.isSingleMode) {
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
      }

      if (this.dirtyComposite && !skipRender) {
        this.rebuildCompositeBuffers();
      }

      // 2. Evaluate Time-of-Day Atmosphere (shared identically across L2 & L3; habitat dual-track!)
      const isOc = (this.habitat === 'ocean');
      const tod = evalTimeOfDay(this.state.hour, this.habitat);
      this.litUniforms.uTime = this.elapsed;
      this.litUniforms.uIsOcean = isOc ? 1.0 : 0.0;
      this.litUniforms.uSunDir.set(tod.sunDir);
      this.litUniforms.uKeyTint.set(tod.keyTint);
      this.litUniforms.uShadowTint.set(tod.shadowTint);
      this.litUniforms.uRimColor.set(tod.rimColor);
      this.litUniforms.uRimStrength = tod.rimStrength;
      this.litUniforms.uFogColor.set(tod.fogColor);
      this.litUniforms.uFogStrength = this.isSingleMode ? tod.fogStrength * 0.32 : tod.fogStrength;
      this.litUniforms.uNightFactor = tod.nightFactor;
      this.litUniforms.uCloudStrength = this.isSingleMode ? tod.cloudStrength * 0.25 : tod.cloudStrength;
      this.litUniforms.uSunbeamStrength = (this.isSingleMode && this.manifest.fx && this.manifest.fx.sunbeams)
        ? (1.0 - smoothstepJS(0.42, 0.86, tod.nightFactor))
        : 0.0;

      this.postUniforms.uBloomStrength = lerp(0.04, this.isSingleMode ? 0.38 : 0.34, tod.nightFactor);

      // 3. Populate Dynamic Point Lights & Localized Fire Heat Haze Sources (up to 24 each!)
      let lCount = 0;
      let hCount = 0;
      const pushPointLights = (lights, progress) => {
        for (let i = 0; i < lights.length && lCount < 24; i++) {
          const l = lights[i];
          const isForge = l.kind === 'forge';
          const isBrazier = l.kind === 'brazier' || l.kind === 'beacon';
          const todWeight = isForge
            ? lerp(this.isSingleMode ? 0.14 : 0.06, 1.18, smoothstepJS(0.18, 0.90, tod.nightFactor))
            : isBrazier
              ? smoothstepJS(0.28, 0.88, tod.nightFactor)
              : smoothstepJS(0.40, 0.92, tod.nightFactor);
          const flick = 1.0 + (l.flicker || 0.1) * (
            Math.sin(this.elapsed * (4.8 + lCount * 1.1) + lCount * 2.1) * 0.65 +
            Math.sin(this.elapsed * (11.2 + lCount * 0.8)) * 0.35
          );
          const intensity = l.intensity * todWeight * flick * progress;
          // Optional subtle hanging lantern sway synchronized with pendulum microMotion
          const swayDu = (l.swayAmpU && l.swayFreq)
            ? Math.sin(this.elapsed * l.swayFreq + (l.swayPhase || 0)) * l.swayAmpU
            : 0;
          this.lightPosRad[lCount * 4 + 0] = l.u + swayDu;
          this.lightPosRad[lCount * 4 + 1] = l.v;
          this.lightPosRad[lCount * 4 + 2] = l.radius;
          this.lightPosRad[lCount * 4 + 3] = isForge ? 2 : (isBrazier ? 1 : 0);
          if (isOc) {
            this.lightColInt[lCount * 4 + 0] = 0.14;
            this.lightColInt[lCount * 4 + 1] = 0.88;
            this.lightColInt[lCount * 4 + 2] = 0.98;
          } else {
            this.lightColInt[lCount * 4 + 0] = l.color[0];
            this.lightColInt[lCount * 4 + 1] = l.color[1];
            this.lightColInt[lCount * 4 + 2] = l.color[2];
          }
          this.lightColInt[lCount * 4 + 3] = intensity;
          lCount++;
        }
      };
      const pushHeatSources = (sources, progress) => {
        for (let i = 0; i < sources.length && hCount < 24; i++) {
          const hs = sources[i];
          this.heatSources[hCount * 4 + 0] = hs.u;
          this.heatSources[hCount * 4 + 1] = hs.v;
          this.heatSources[hCount * 4 + 2] = hs.radius || 0.025;
          this.heatSources[hCount * 4 + 3] = (hs.strength || 1.0) * progress;
          hCount++;
        }
      };

      if (this.isSingleMode) {
        pushPointLights(this.manifest.pointLights || [], 1.0);
        pushHeatSources((this.manifest.fx && this.manifest.fx.heatSources) || [], 1.0);
      } else {
        for (const z of this.zoneOrder) {
          if (z.progress <= 0.01) continue;
          pushPointLights(z.meta.pointLights || [], z.progress);
          pushHeatSources((z.meta.fx && z.meta.fx.heatSources) || [], z.progress);
        }
      }
      this.litUniforms.uLightCount = lCount;
      this.litUniforms.uHeatCount = hCount;

      // 4. Update Zero-Spoiler Hover Highlight Smoothly (L2 only)
      const hoveredRec = (!this.isSingleMode && this.state.hoveredZoneId) ? this.zones.get(this.state.hoveredZoneId) : null;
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

      // 5. L2 River Merchant Fleet: Collision-Free Two-Way Lanes + Choke Right-of-Way + 8-Dir Rowing Galleys!
      const route = (!this.isSingleMode && riverRec && riverRec.meta.fx) ? riverRec.meta.fx.shipRoute : null;
      if (route && this._ships.length && this.shipMeta) {
        const bowUvs = this.shipMeta.bowUv || [];
        const evalLanePos = (uVal, dirSign) => {
          const pt = sampleRoute(route, uVal);
          // Always compute upstream (+u) river tangent so left/right banks are consistent
          const pA = sampleRoute(route, Math.min(0.999, uVal + 0.020));
          const pB = sampleRoute(route, Math.max(0.001, uVal - 0.020));
          const ux = (pA.u - pB.u) * this.W;
          const uy = (pA.v - pB.v) * this.H;
          const uLen = Math.hypot(ux, uy) || 1.0;
          const nx = -uy / uLen; // starboard normal for upstream (+u)
          const ny =  ux / uLen;
          // Separate starboard lanes strictly in wide open river basins (0 offset at protruding harbor jetty u=0.555!)
          const openLower  = smoothstepJS(0.04, 0.10, uVal) * smoothstepJS(0.25, 0.17, uVal);
          const openHarbor = smoothstepJS(0.565, 0.62, uVal) * smoothstepJS(0.81, 0.72, uVal);
          const laneHalfPx = openLower * 16.5 + openHarbor * 18.0;
          const offX = nx * laneHalfPx * dirSign;
          const offY = ny * laneHalfPx * dirSign;
          const actU = pt.u + offX / this.W;
          const actV = pt.v + offY / this.H;
          const hY = this.manifest.horizonY || 0.135;
          const tw = Math.max(0, Math.min(1, (1.0 - actV) / Math.max(1.0 - hY, 0.1)));
          const actDepth = 0.12 + 0.74 * Math.pow(tw, 1.18) + 0.014;
          return {
            x: pt.u * this.W + offX,
            y: pt.v * this.H + offY,
            u: actU,
            v: actV,
            depth: actDepth,
            scale: pt.scale,
          };
        };

        // Pass A: Deadlock-free asymmetric right-of-way at narrow chokes + wide-basin starboard passing
        if (riverProgress > 0.02 && !this.state.pausedActors) {
          // Strict asymmetric priority (upstream has tie-break priority -> mathematically impossible to deadlock!)
          const bridgeHasDown = () => this._ships.some((o) => o.speed < 0 && o.u > 0.21 && o.u < 0.62);
          const bridgeHasUp   = () => this._ships.some((o) => o.speed > 0 && o.u > 0.18 && o.u < 0.64);
          const upperHasDown  = () => this._ships.some((o) => o.speed < 0 && o.u > 0.76 && o.u < 0.965);
          const upperHasUp    = () => this._ships.some((o) => o.speed > 0 && o.u > 0.73 && o.u < 0.985);

          for (let idx = 0; idx < this._ships.length; idx++) {
            const s = this._ships[idx];
            const dirSign = Math.sign(s.speed) || 1;
            let targetThrottle = 1.0;

            // 1) Bridge arch single-file right-of-way (hold strictly inside full-width open basin!)
            if (dirSign > 0 && s.u >= 0.15 && s.u <= 0.21 && bridgeHasDown()) {
              targetThrottle = 0.0;
            } else if (dirSign < 0 && s.u >= 0.63 && s.u <= 0.69 && bridgeHasUp()) {
              targetThrottle = 0.0;
            }

            // 2) Narrow upper valley reach single-file right-of-way
            if (dirSign > 0 && s.u >= 0.70 && s.u <= 0.76 && upperHasDown()) {
              targetThrottle = 0.0;
            } else if (dirSign < 0 && s.u >= 0.965 && upperHasUp()) {
              targetThrottle = 0.0;
            }

            // 3) Same-direction minimum safety spacing (prevents overtaking/clipping!)
            for (let j = 0; j < this._ships.length; j++) {
              if (j === idx) continue;
              const o = this._ships[j];
              if (Math.sign(o.speed) !== dirSign) continue;
              let gap = (o.u - s.u) * dirSign;
              if (gap < 0) gap += 0.97;
              if (gap > 0.001 && gap < 0.36) {
                targetThrottle = Math.min(targetThrottle, smoothstepJS(0.24, 0.36, gap));
              }
            }

            s.throttle = lerp(s.throttle ?? 1.0, targetThrottle, Math.min(1, dtSec * 5.0));
            const oarSurge = 1.0 + 0.10 * Math.sin(this.elapsed * 3.8 + s.phase) * s.throttle;
            let nextU = s.u + s.speed * s.throttle * oarSurge * dtSec;
            if (nextU > 0.985) nextU = 0.015;
            if (nextU < 0.015) nextU = 0.985;

            // 4) Asymmetric 2D emergency guard (ONLY downstream yields if a passing edge ever comes too close)
            if (dirSign < 0 && nextU > 0.04 && nextU < 0.96) {
              const curPos = evalLanePos(s.u, dirSign);
              const candPos = evalLanePos(nextU, dirSign);
              const myRad = 16.5 * curPos.scale * s.sizeMult;
              let blocked = false;
              for (let j = 0; j < this._ships.length; j++) {
                if (j === idx) continue;
                const o = this._ships[j];
                if (o.u <= 0.04 || o.u >= 0.96) continue;
                const oPos = evalLanePos(o.u, Math.sign(o.speed) || 1);
                const minDist = myRad + 16.5 * oPos.scale * o.sizeMult;
                const curD = Math.hypot(curPos.x - oPos.x, curPos.y - oPos.y);
                const candD = Math.hypot(candPos.x - oPos.x, candPos.y - oPos.y);
                if (candD < minDist && candD < curD) {
                  blocked = true;
                  break;
                }
              }
              if (!blocked) s.u = nextU;
              else s.throttle *= 0.25;
            } else {
              s.u = nextU;
            }
          }
        }

        // Pass B: Render each galley & wake aligned to its true lane tangent & 2.5D compass angle
        for (const s of this._ships) {
          const dirSign = Math.sign(s.speed) || 1;
          const pos = evalLanePos(s.u, dirSign);
          const uAhead = Math.max(0.001, Math.min(0.999, s.u + dirSign * 0.024));
          const uBehind = Math.max(0.001, Math.min(0.999, s.u - dirSign * 0.024));
          const posAhead = evalLanePos(uAhead, dirSign);
          const posBehind = evalLanePos(uBehind, dirSign);
          const dxPx = posAhead.x - posBehind.x;
          const dyPx = posAhead.y - posBehind.y;
          const hLen = Math.hypot(dxPx, dyPx) || 1.0;

          // Map 2.5D un-foreshortened lane heading onto 8 compass cols: E(0), SE(1), S(2), SW(3), W(4), NW(5), N(6), NE(7)
          const ang = Math.atan2(dyPx * 1.65, dxPx);
          const dirFloat = ((((ang / (Math.PI * 2)) % 1) + 1) % 1) * 8.0;
          const dirA = Math.floor(dirFloat) % 8;
          const dirB = (dirA + 1) % 8;
          const frac = dirFloat - Math.floor(dirFloat);
          const dirBlend = smoothstepJS(0.36, 0.64, frac);
          const bowA = bowUvs[dirA] || [0.5, 0.6];
          const bowB = bowUvs[dirB] || [0.5, 0.6];
          const rowRate = lerp(1.2, 3.8, s.throttle ?? 1.0);
          const rowFrame = Math.floor((this.elapsed * rowRate + s.phase * 1.7) % 4);

          const sc = pos.scale * s.sizeMult;
          const bobPx = Math.sin(this.elapsed * 2.1 + s.phase) * 1.20;
          const wPx = s.baseW * sc;
          const hPx = s.baseH * sc;
          const wakeWPx = s.wakeW * sc;
          const wakeHPx = s.wakeH * sc;

          const edgeFade = smoothstepJS(0.015, 0.085, s.u) * smoothstepJS(0.985, 0.915, s.u);
          const shipOpacity = smoothstepJS(0.15, 0.85, riverProgress) * edgeFade;
          const visible = riverProgress > 0.02 && shipOpacity > 0.005;

          s.mesh.visible = visible;
          s.mesh.scale.set(sc);
          s.mesh.position.set(pos.x, pos.y + bobPx);
          s.mesh.zIndex = Math.round((1.0 - pos.depth) * 10000);

          s.uniforms.uDirA = dirA;
          s.uniforms.uDirB = dirB;
          s.uniforms.uDirBlend = dirBlend;
          s.uniforms.uRowFrame = rowFrame;
          s.uniforms.uBowUv[0] = lerp(bowA[0], bowB[0], dirBlend);
          s.uniforms.uBowUv[1] = lerp(bowA[1], bowB[1], dirBlend);
          s.uniforms.uScenePos[0] = pos.u;
          s.uniforms.uScenePos[1] = pos.v + bobPx / this.H;
          s.uniforms.uSceneSize[0] = wPx / this.W;
          s.uniforms.uSceneSize[1] = hPx / this.H;
          s.uniforms.uWaterDepth = pos.depth;
          s.uniforms.uOpacity = shipOpacity;
          s.uniforms.uNightFactor = tod.nightFactor;
          s.uniforms.uTime = this.elapsed;

          s.wakeMesh.visible = visible;
          s.wakeMesh.scale.set(sc);
          s.wakeMesh.position.set(pos.x, pos.y + 1.5);
          s.wakeUniforms.uScenePos[0] = pos.u;
          s.wakeUniforms.uScenePos[1] = pos.v + 1.5 / this.H;
          s.wakeUniforms.uSceneSize[0] = wakeWPx / this.W;
          s.wakeUniforms.uSceneSize[1] = wakeHPx / this.H;
          s.wakeUniforms.uHeading[0] = dxPx / hLen;
          s.wakeUniforms.uHeading[1] = dyPx / hLen;
          s.wakeUniforms.uOpacity = shipOpacity * lerp(0.45, 1.0, s.throttle ?? 1.0);
          s.wakeUniforms.uNightFactor = tod.nightFactor;
          s.wakeUniforms.uTime = this.elapsed;
        }
      }

      // 5B. L3 Animated 15-Frame (or legacy 4-Frame) Oil-Painted Protagonist + Event-Frame Particles (gated by enableL3Actors)
      if (this.enableL3Actors && this._smith) {
        const sm = this._smith;
        const sa = sm.cfg;
        let frameIdx;
        if (typeof sm.lockedFrame === 'number') {
          frameIdx = ((sm.lockedFrame % sm.frameCount) + sm.frameCount) % sm.frameCount;
        } else if (sm.fps > 0 && sm.frameCount >= 8) {
          frameIdx = Math.floor(this.elapsed * sm.fps) % sm.frameCount;
        } else {
          const cycle = (this.elapsed % (sa.cycleSec || 1.35)) / (sa.cycleSec || 1.35);
          if (cycle < 0.32) frameIdx = 0;
          else if (cycle < 0.60) frameIdx = 1;
          else if (cycle < 0.78) frameIdx = 2;
          else frameIdx = 3;
        }
        sm.currentFrame = frameIdx;

        // Dispatch particle/flash event cleanly on designated eventFrames (e.g. [8, 9] impact frames)
        const isEvent = sm.eventFrames.includes(frameIdx);
        const prevWasEvent = sm.eventFrames.includes(sm.lastFrame);
        if (isEvent && sm.lastFrame !== frameIdx && (!prevWasEvent || typeof sm.lockedFrame === 'number')) {
          const evOrigin = { u: sm.eventU, v: sm.eventV };
          if (sm.eventType === 'anvil_sparks') {
            sm.flash = 1.0;
            this._spawnAnvilSparks(evOrigin, true);
          } else if (sm.eventType === 'rock_chips') {
            sm.flash = 0.28;
            this._spawnRockChips(evOrigin);
          } else if (sm.eventType === 'incense_sparks') {
            sm.flash = 0.55;
            this._spawnIncenseEmbers(evOrigin);
          } else if (sm.eventType === 'wheat_chaff') {
            this._spawnWheatChaff(evOrigin);
          } else if (sm.eventType === 'water_splash') {
            this._spawnJettyRipple({ u: evOrigin.u, v: evOrigin.v, scale: 0.78 });
          }
        }
        sm.lastFrame = frameIdx;
        sm.flash = Math.max(0.0, sm.flash - dtSec * 4.2);

        sm.uniforms.uFrameIdx = frameIdx;
        sm.uniforms.uNightFactor = tod.nightFactor;
        sm.uniforms.uAnvilFlash = sm.flash;
        sm.uniforms.uTime = this.elapsed;
        sm.uniforms.uIsOcean = isOc ? 1.0 : 0.0;
      }

      // 6. Harbor Jetty & Sluice Flattened 2.5D Elliptical Ripples (L2 'river' & L3 water scenes!)
      const activeJetties = this.isSingleMode
        ? (this.manifest.fx && this.manifest.fx.jetties)
        : (riverProgress > 0.5 && riverRec && riverRec.meta.fx ? riverRec.meta.fx.jetties : null);
      const rippleMasterProg = this.isSingleMode ? 1.0 : riverProgress;
      if (activeJetties && activeJetties.length) {
        this._rippleTimer += dtSec;
        if (this._rippleTimer >= (this.isSingleMode ? 0.65 : 0.78)) {
          this._rippleTimer = 0;
          this._spawnJettyRipple(activeJetties[Math.floor(Math.random() * activeJetties.length)]);
        }
      }
      const ripR = isOc ? Math.round(lerp(42, 16, tod.nightFactor)) : Math.round(lerp(lerp(122, 146, tod.rimStrength), 40, tod.nightFactor));
      const ripG = isOc ? Math.round(lerp(178, 92, tod.nightFactor)) : Math.round(lerp(lerp(152, 124, tod.rimStrength), 62, tod.nightFactor));
      const ripB = isOc ? Math.round(lerp(208, 128, tod.nightFactor)) : Math.round(lerp(lerp(144, 98, tod.rimStrength), 86, tod.nightFactor));
      const rippleTint = (ripR << 16) | (ripG << 8) | ripB;
      for (let i = this._ripples.length - 1; i >= 0; i--) {
        const rp = this._ripples[i];
        rp.life += dtSec;
        if (rp.life >= rp.maxLife || rippleMasterProg <= 0.02) {
          this.rippleLayer.removeChild(rp.sp);
          rp.sp.destroy();
          this._ripples.splice(i, 1);
          continue;
        }
        const t = rp.life / rp.maxLife;
        const scX = lerp(rp.initSc, rp.endSc, Math.pow(t, 0.78));
        rp.sp.scale.set(scX, scX * 0.35);
        rp.sp.alpha = rp.maxAlpha * smoothstepJS(0.0, 0.20, t) * (1.0 - smoothstepJS(0.35, 1.0, t)) * rippleMasterProg;
        rp.sp.tint = rippleTint;
      }

      // 7. Multi-Source Curling Painterly Smoke Plumes & L3 Molten Trough / Brazier Steam
      if (this.isSingleMode) {
        const fx = this.manifest.fx || {};
        this._smokeTimer += dtSec;
        if (this._smokeTimer >= 0.14 && fx.chimneys && fx.chimneys.length) {
          this._smokeTimer = 0;
          for (const ch of fx.chimneys) {
            if (Math.random() < 0.85) {
              this._spawnSmokePuff(ch, {
                zoneId: null,
                scale: 1.55,
                riseSpeed: 18.0,
                maxLife: 5.4,
                expand: 4.0,
                maxAlpha: 0.145,
                curlAmp: 10.5,
                spreadPx: 8,
                underglow: true,
              });
            }
          }
        }
        this._steamTimer += dtSec;
        if (this._steamTimer >= 0.24 && fx.steamVents && fx.steamVents.length) {
          this._steamTimer = 0;
          const sv = fx.steamVents[Math.floor(Math.random() * fx.steamVents.length)];
          this._spawnSmokePuff(sv, {
            zoneId: null,
            isSteam: true,
            scale: 0.82,
            riseSpeed: 13.5,
            maxLife: 3.1,
            expand: 3.1,
            maxAlpha: 0.085,
            curlAmp: 6.5,
            spreadPx: 8,
            underglow: true,
          });
        }
        this._brazierSmokeTimer += dtSec;
        if (this._brazierSmokeTimer >= 0.26 && fx.braziers && fx.braziers.length) {
          this._brazierSmokeTimer = 0;
          const bz = fx.braziers[Math.floor(Math.random() * fx.braziers.length)];
          this._spawnSmokePuff(bz, {
            zoneId: null,
            isSteam: true,
            scale: 0.62,
            driftX: 0.34,
            riseSpeed: 13.0,
            maxLife: 3.2,
            expand: 2.9,
            maxAlpha: 0.072,
            curlAmp: 5.8,
            spreadPx: 6.0,
            underglow: true,
          });
        }
        // Subtle splash mist wisps at L3 aqueduct waterfall basins
        if (fx.waterfalls && fx.waterfalls.length) {
          this._mistTimer += dtSec;
          if (this._mistTimer >= 0.34) {
            this._mistTimer = 0;
            const wf = fx.waterfalls[Math.floor(Math.random() * fx.waterfalls.length)];
            this._spawnWaterfallMist(wf, tod.nightFactor);
          }
        }
      } else {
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
                  maxAlpha: 0.140,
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
              maxAlpha: 0.140,
              curlAmp: 9.2,
              spreadPx: 3,
              underglow: true,
            });
          }
        }
        this._brazierSmokeTimer += dtSec;
        if (this._brazierSmokeTimer >= 0.28) {
          this._brazierSmokeTimer = 0;
          for (const z of this.zoneOrder) {
            if (z.progress > 0.45 && z.meta.fx && z.meta.fx.braziers && z.meta.fx.braziers.length) {
              if (Math.random() < 0.65) {
                const bz = z.meta.fx.braziers[Math.floor(Math.random() * z.meta.fx.braziers.length)];
                this._spawnSmokePuff(bz, {
                  zoneId: z.id,
                  scale: z.id === 'river' ? 0.44 : 0.38,
                  driftX: 0.40,
                  riseSpeed: 10.2,
                  maxLife: 3.0,
                  expand: 2.8,
                  maxAlpha: 0.060,
                  curlAmp: 4.8,
                  spreadPx: 2.2,
                  underglow: true,
                });
              }
            }
          }
        }
      }

      // Moderate Reinhard-safe smoke / vent plume palette (strictly cool cyan-teal in ocean mode!)
      const smokeR = isOc ? Math.round(lerp(42, 16, tod.nightFactor)) : Math.round(lerp(lerp(142, 156, tod.rimStrength), 38, tod.nightFactor));
      const smokeG = isOc ? Math.round(lerp(142, 66, tod.nightFactor)) : Math.round(lerp(lerp(134, 116, tod.rimStrength), 48, tod.nightFactor));
      const smokeB = isOc ? Math.round(lerp(168, 96, tod.nightFactor)) : Math.round(lerp(lerp(126, 94, tod.rimStrength), 72, tod.nightFactor));
      const glowR  = isOc ? Math.round(lerp(smokeR,  28, smoothstepJS(0.22, 0.85, tod.nightFactor))) : Math.round(lerp(smokeR, 184, smoothstepJS(0.22, 0.85, tod.nightFactor)));
      const glowG  = isOc ? Math.round(lerp(smokeG, 184, smoothstepJS(0.22, 0.85, tod.nightFactor))) : Math.round(lerp(smokeG,  88, smoothstepJS(0.22, 0.85, tod.nightFactor)));
      const glowB  = isOc ? Math.round(lerp(smokeB, 214, smoothstepJS(0.22, 0.85, tod.nightFactor))) : Math.round(lerp(smokeB,  40, smoothstepJS(0.22, 0.85, tod.nightFactor)));

      for (let i = this._smokePuffs.length - 1; i >= 0; i--) {
        const p = this._smokePuffs[i];
        const zRec = p.zoneId ? this.zones.get(p.zoneId) : null;
        const zProg = p.zoneId ? (zRec ? zRec.progress : 0) : 1.0;
        p.life += dtSec;
        if (p.life >= p.maxLife || zProg <= 0.02) {
          this.smokeLayer.removeChild(p.sp);
          p.sp.destroy();
          this._smokePuffs.splice(i, 1);
          continue;
        }
        const t = p.life / p.maxLife;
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

        const uMix = (p.underglow && t < (p.isSteam ? 0.55 : 0.28))
          ? (1.0 - t / (p.isSteam ? 0.55 : 0.28)) * smoothstepJS(0.18, 0.88, tod.nightFactor)
          : 0.0;
        const r = Math.round(lerp(smokeR, glowR, uMix));
        const g = Math.round(lerp(smokeG, glowG, uMix));
        const b = Math.round(lerp(smokeB, glowB, uMix));
        p.sp.tint = (r << 16) | (g << 8) | b;
      }

      // 8. Sparse Rising Forge/Brazier Embers, Secondary Anvil / Molten Sparks & L3 Canyon Dust
      this._emberTimer += dtSec;
      if (this._emberTimer >= (this.isSingleMode ? 0.16 : 0.20)) {
        this._emberTimer = 0;
        if (this.isSingleMode) {
          const fx = this.manifest.fx || {};
          const fns = fx.furnaces || [];
          if (fns.length) {
            const f = fns[Math.floor(Math.random() * fns.length)];
            this._spawnBrazierEmber(null, f.u, f.v, true, 1.35);
          }
          const bzs = fx.braziers || [];
          if (bzs.length && Math.random() < 0.78) {
            const b = bzs[Math.floor(Math.random() * bzs.length)];
            this._spawnBrazierEmber(null, b.u, b.v - 0.012, false, 1.25);
          }
          if (fx.ambientDust && Math.random() < 0.52) {
            this._spawnAmbientDust(tod.nightFactor);
          }
        } else {
          for (const z of this.zoneOrder) {
            if (z.progress <= 0.6 || !z.meta.fx) continue;
            const zfx = z.meta.fx;
            if (zfx.furnaces && zfx.furnaces.length) {
              const f = zfx.furnaces[Math.floor(Math.random() * zfx.furnaces.length)];
              this._spawnBrazierEmber(z.id, f.u, f.v, true);
            }
            if (zfx.braziers && zfx.braziers.length && Math.random() < (z.meta.isWonder ? 0.72 : 0.52)) {
              const bz = zfx.braziers[Math.floor(Math.random() * zfx.braziers.length)];
              this._spawnBrazierEmber(z.id, bz.u, bz.v - 0.006, false, z.meta.isWonder ? 1.15 : 1.0);
            }
            if (zfx.beacon && Math.random() < 0.55) {
              const bc = zfx.beacon;
              this._spawnBrazierEmber(z.id, bc.u, bc.v, true);
            }
          }
        }
      }

      if (this.isSingleMode) {
        const allAnvils = (this.manifest.fx && this.manifest.fx.anvils) || [];
        const activeAnvils = this.enableL3Actors ? allAnvils.slice(1) : allAnvils;
        if (activeAnvils.length) {
          this._anvilTimer += dtSec;
          if (this._anvilTimer >= (this.enableL3Actors ? 2.8 : 2.1)) {
            this._anvilTimer = 0;
            this._spawnAnvilSparks(activeAnvils[Math.floor(Math.random() * activeAnvils.length)], false);
          }
        }
      } else if (indProg > 0.6 && indRec.meta.fx && indRec.meta.fx.anvils && indRec.meta.fx.anvils.length) {
        this._anvilTimer += dtSec;
        if (this._anvilTimer >= 2.2) {
          this._anvilTimer = 0;
          const anvils = indRec.meta.fx.anvils;
          this._spawnAnvilSparks(anvils[Math.floor(Math.random() * anvils.length)], false);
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
          p.vy += p.gravity * dtSec;
          p.sp.x += p.vx * dtSec;
          p.sp.y += p.vy * dtSec;
          p.sp.rotation = Math.atan2(p.vy, p.vx) + Math.PI * 0.5;
          const s = p.baseScale * (1.0 - t * 0.50);
          p.sp.scale.set(s * 0.72, s * 1.50);
          p.sp.alpha = (p.maxAlpha || 0.85) * (1.0 - smoothstepJS(0.35, 1.0, t));
        } else {
          const curVx = p.vx + Math.sin(this.elapsed * 4.8 + p.wobble) * 14;
          const curVy = p.vy * (1.0 - t * 0.28);
          p.sp.x += curVx * dtSec;
          p.sp.y += curVy * dtSec;
          p.sp.rotation = Math.atan2(curVy, curVx) + Math.PI * 0.5;
          const s = p.baseScale * (1.0 - t * 0.45);
          p.sp.scale.set(s * 0.85, s * 1.25);
          const twinkle = 0.72 + 0.28 * Math.sin(this.elapsed * 14.0 + p.wobble * 3.0);
          p.sp.alpha = (p.maxAlpha || 0.72) * twinkle * smoothstepJS(0.0, 0.12, t) * (1.0 - smoothstepJS(0.45, 1.0, t));
        }
      }

      // 9. Restrained Swaying Warm-Amber Flame-Tip Accents (pairs with native-pixel shader flame dance; 0 whiteout!)
      const flameEnv = lerp(0.45, 1.0, smoothstepJS(0.12, 0.88, tod.nightFactor));
      for (const fl of this._flames) {
        const zRec = fl.zoneId ? this.zones.get(fl.zoneId) : null;
        const zProg = fl.zoneId ? (zRec ? zRec.progress : 0) : 1.0;
        const vis = (zProg > 0.12);
        fl.sp.visible = vis;
        if (!vis) continue;

        const f1 = Math.sin(this.elapsed * 8.4 + fl.phase);
        const f2 = Math.sin(this.elapsed * 14.2 + fl.phase * 1.9);
        const sway = (f1 * 0.18 + f2 * 0.10) + 0.11; // gentle downwind breeze lean
        const stretchY = 1.0 + f1 * 0.20 + f2 * 0.12;
        const stretchX = 1.0 - f1 * 0.09;
        const cap = (fl.kind === 'forge') ? 0.34 : ((fl.kind === 'beacon') ? 0.38 : 0.32);
        const a = flameEnv * cap * smoothstepJS(0.12, 0.75, zProg) * (0.82 + 0.18 * f2);

        fl.sp.position.set(fl.baseX + sway * 2.4, fl.baseY - 1.5);
        fl.sp.scale.set(fl.scale * stretchX, fl.scale * stretchY);
        fl.sp.rotation = sway * 0.72;
        fl.sp.alpha = a;
      }

      // 10. Soft-Edged 4-Frame Painterly Citadel Pennants (harmonized into dusk & moonlit night; suppressed in ocean!)
      if (this._banners.length) {
        const bR = isOc ? 32 : Math.round(lerp(lerp(245, 224, tod.rimStrength), 76, tod.nightFactor));
        const bG = isOc ? 168 : Math.round(lerp(lerp(240, 184, tod.rimStrength), 94, tod.nightFactor));
        const bB = isOc ? 196 : Math.round(lerp(lerp(232, 152, tod.rimStrength), 134, tod.nightFactor));
        const bTint = (bR << 16) | (bG << 8) | bB;
        for (const bn of this._banners) {
          const zRec = bn.zoneId ? this.zones.get(bn.zoneId) : null;
          const prog = bn.zoneId ? (zRec ? zRec.progress : 0) : 1.0;
          const vis = !isOc && (prog > 0.25);
          bn.sp.visible = vis;
          if (!vis) continue;
          bn.sp.texture = bn.frames[Math.floor((this.elapsed * 5.2 + bn.phase) % 4)];
          bn.sp.tint = bTint;
          bn.sp.alpha = smoothstepJS(0.25, 0.85, prog) * lerp(0.86, 0.42, tod.nightFactor);
        }
      }

      // 11. Distant Canyon-Scale Atmospheric Birds (L2 land only; blended into mountain haze; 0% at night or ocean!)
      const birdVis = isOc ? 0.0 : (1.0 - smoothstepJS(0.32, 0.62, tod.nightFactor));
      if (this._birds.length) {
        const br = Math.round(lerp(68, Math.min(255, tod.fogColor[0] * 255), 0.56));
        const bg = Math.round(lerp(56, Math.min(255, tod.fogColor[1] * 255), 0.56));
        const bb = Math.round(lerp(52, Math.min(255, tod.fogColor[2] * 255), 0.56));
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
          const glideWave = Math.sin(this.elapsed * 0.62 + bd.phase * 1.7);
          const wingY = (glideWave > -0.10)
            ? Math.sin(this.elapsed * bd.flapFreq + bd.phase) * bd.size * 0.54
            : -bd.size * 0.22;
          const span = bd.size * (0.85 + 0.15 * Math.abs(Math.cos(ang)));
          const tilt = (vx >= 0 ? 1 : -1) * 0.10;

          const g = bd.gfx;
          g.clear();
          g.position.set(bx, by);
          g.rotation = tilt;
          // 2-pass feathered silhouette (soft outer atmospheric halo + delicate core)
          g.lineStyle(1.7, birdCol, 0.22 * birdVis);
          g.moveTo(-span, wingY);
          g.quadraticCurveTo(-span * 0.45, -bd.size * 0.34, 0, 0);
          g.quadraticCurveTo( span * 0.45, -bd.size * 0.34, span, wingY);
          g.lineStyle(0.85, birdCol, 0.46 * birdVis);
          g.moveTo(-span, wingY);
          g.quadraticCurveTo(-span * 0.45, -bd.size * 0.34, 0, 0);
          g.quadraticCurveTo( span * 0.45, -bd.size * 0.34, span, wingY);
        }
      }

      const zoomDamp = 1.0 - smoothstepJS(1.35, 2.05, this.state.zoom);
      this.state.parallaxCur[0] = lerp(this.state.parallaxCur[0], this.state.parallaxTarget[0] * zoomDamp, Math.min(1, dtSec * 5.5));
      this.state.parallaxCur[1] = lerp(this.state.parallaxCur[1], this.state.parallaxTarget[1] * zoomDamp, Math.min(1, dtSec * 5.5));
      const pX = this.isSingleMode ? 0.0068 : 0.0082;
      const pY = this.isSingleMode ? 0.0042 : 0.0052;
      this.postUniforms.uParallax[0] = this.state.parallaxCur[0] * pX;
      this.postUniforms.uParallax[1] = this.state.parallaxCur[1] * pY;

      if (!skipRender) {
        this.app.renderer.render(this.offscreenStage, { renderTexture: this.rt.sceneHDR, clear: true });
      }

      this._fpsFrames++;
      const now = performance.now();
      if (now - this._fpsLast >= 450) {
        if (this.onFps && this._fpsFrames >= 2 && !this.pausedRender) {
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
      const focus = fx.bridgeFocusUV || [0.43, 0.76];
      const zoom = fx.bridgeMacroZoom || 2.2;
      this.state.parallaxTarget = [0, 0];
      this.state.parallaxCur = [0, 0];
      if (this._ships.length) {
        this.state.pausedActors = true;
        this._ships[0].u = (typeof shipU === 'number') ? shipU : (fx.bridgeShipU || 0.315);
        this._ships[0].speed = Math.abs(this._ships[0].speed);
      }
      this.focusUV(focus[0], focus[1], zoom);
      this.step(0.016, false);
    }

    setShipPosition(index, u, speedSign) {
      const s = this._ships[index || 0];
      if (!s) return;
      this.state.pausedActors = true;
      s.u = Math.max(0.02, Math.min(0.98, u));
      if (typeof speedSign === 'number') {
        s.speed = Math.abs(s.speed) * (speedSign >= 0 ? 1 : -1);
      }
      this.step(0.016, false);
    }

    setL3ActorFrame(frameIdx) {
      if (!this._smith) return false;
      this._smith.lockedFrame = (typeof frameIdx === 'number') ? frameIdx : null;
      if (typeof frameIdx === 'number' && this._smith.eventFrames.includes(frameIdx)) {
        this._smith.lastFrame = -1; // triggers synced impact flash & particle burst on next step!
      }
      this.step(0.016, false);
      return true;
    }

    setSmithStrikeFrame(frameIdx) {
      return this.setL3ActorFrame(frameIdx);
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

    /** Cleanly free all GPU render targets, textures, listeners & PixiJS WebGL context (0 VRAM leak!) */
    destroy() {
      if (this._destroyed) return;
      this._destroyed = true;
      this.pausedRender = true;
      if (this._cleanupListeners) {
        this._cleanupListeners();
        this._cleanupListeners = null;
      }
      if (this.app && this._tickerFn) {
        this.app.ticker.remove(this._tickerFn);
      }
      const safeDestroyTex = (t) => {
        if (t && typeof t.destroy === 'function') {
          try { t.destroy(true); } catch (_) {}
        }
      };
      if (this.rt) {
        Object.values(this.rt).forEach(safeDestroyTex);
        this.rt = null;
      }
      if (this.texBase) {
        Object.values(this.texBase).forEach(safeDestroyTex);
        this.texBase = null;
      }
      safeDestroyTex(this.texShipAtlas);
      safeDestroyTex(this.texSmithStrip);
      safeDestroyTex(this.texFlame);
      safeDestroyTex(this.texRipple);
      safeDestroyTex(this.texSpark);
      (this.texSmokeList || []).forEach(safeDestroyTex);
      (this.texBannerCrimson || []).forEach(safeDestroyTex);
      (this.texBannerGold || []).forEach(safeDestroyTex);
      for (const z of this.zoneOrder) {
        if (z.textures) Object.values(z.textures).forEach(safeDestroyTex);
      }
      if (this.app) {
        const gl = this.app.renderer && this.app.renderer.gl;
        this.app.destroy(true, { children: true, texture: true, baseTexture: true });
        if (gl && typeof gl.getExtension === 'function') {
          const loseCtx = gl.getExtension('WEBGL_lose_context');
          if (loseCtx) { try { loseCtx.loseContext(); } catch (_) {} }
        }
        this.app = null;
      }
    }
  }

  global.StarfirePainterlyZoneEngine = PainterlyZoneEngine;
})(window);

