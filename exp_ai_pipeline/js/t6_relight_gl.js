/**
 * Experiment 2 (T6): Real-Time WebGL2 PBR Relighting Lab on CrispAlbedo
 * - Baseline (left of wipe): Original baked-sunset L2 painting with traditional 2D tint/grade
 * - T6 Relight (right of wipe): CrispAlbedo + Cook-Torrance GGX specular + 6-channel 3D proxy
 *   soft sun shadows + 18 dynamic warm point lights (braziers/furnaces/windows/beacon) + river ripples
 * - Supports 4 time presets (Dawn 06:30, Noon 12:30, Dusk 17:30, Night 22:30),
 *   continuous sun azimuth/elevation sliders, channel inspector, and 200% sharpness loupe.
 */
(function (global) {
  'use strict';

  const PRESETS = {
    dawn: {
      id: 'dawn',
      label: '清晨 06:30',
      subtitle: '反向冷暖侧光（东侧低太阳）',
      azimuth: 165,
      elevation: 19,
      hour: 6.5,
      sunColor: [1.0, 0.84, 0.66],
      sunIntensity: 1.75,
      skyColor: [0.44, 0.60, 0.84],
      groundColor: [0.30, 0.32, 0.38],
      ambientIntensity: 0.60,
      skyTopTint: [0.74, 0.84, 1.02],
      skyHorizonTint: [1.06, 0.86, 0.74],
      nightFactor: 0.08,
      pointLightBoost: 0.42,
      baselineTint: [0.80, 0.90, 1.08],
      baselineExposure: 0.92,
      baselineContrast: 1.02,
      shadowStrength: 0.86,
      shadowTint: [0.54, 0.68, 0.94],
    },
    noon: {
      id: 'noon',
      label: '正午 12:30',
      subtitle: '高顶日光（中性白昼·桥洞提亮）',
      azimuth: 270,
      elevation: 62,
      hour: 12.5,
      sunColor: [1.0, 0.98, 0.92],
      sunIntensity: 1.82,
      skyColor: [0.56, 0.72, 0.92],
      groundColor: [0.44, 0.41, 0.36],
      ambientIntensity: 0.74,
      skyTopTint: [0.90, 0.98, 1.06],
      skyHorizonTint: [0.98, 1.00, 1.02],
      nightFactor: 0.0,
      pointLightBoost: 0.14,
      baselineTint: [0.96, 0.99, 1.05],
      baselineExposure: 1.04,
      baselineContrast: 0.98,
      shadowStrength: 0.64,
      shadowTint: [0.68, 0.76, 0.88],
    },
    dusk: {
      id: 'dusk',
      label: '黄昏 17:30',
      subtitle: '暖斜阳（西侧黄金落日）',
      azimuth: 18,
      elevation: 20,
      hour: 17.5,
      sunColor: [1.0, 0.66, 0.34],
      sunIntensity: 2.60,
      skyColor: [0.52, 0.47, 0.60],
      groundColor: [0.46, 0.31, 0.21],
      ambientIntensity: 0.66,
      skyTopTint: [0.98, 0.86, 0.78],
      skyHorizonTint: [1.14, 0.88, 0.64],
      nightFactor: 0.18,
      pointLightBoost: 0.82,
      baselineTint: [1.03, 0.97, 0.91],
      baselineExposure: 1.00,
      baselineContrast: 1.02,
      shadowStrength: 0.82,
      shadowTint: [0.55, 0.52, 0.72],
    },
    night: {
      id: 'night',
      label: '月夜 22:30',
      subtitle: '冷月光 + 18 处火盆/熔炉/窗灯点光源',
      azimuth: 145,
      elevation: 38,
      hour: 22.5,
      sunColor: [0.50, 0.68, 1.0],
      sunIntensity: 0.82,
      skyColor: [0.11, 0.17, 0.32],
      groundColor: [0.07, 0.10, 0.18],
      ambientIntensity: 0.36,
      skyTopTint: [0.16, 0.24, 0.44],
      skyHorizonTint: [0.24, 0.32, 0.50],
      nightFactor: 1.0,
      pointLightBoost: 2.25,
      baselineTint: [0.44, 0.56, 0.86],
      baselineExposure: 0.44,
      baselineContrast: 1.12,
      shadowStrength: 0.70,
      shadowTint: [0.30, 0.42, 0.68],
    },
  };

  const VERT_SRC = `#version 300 es
  precision highp float;
  const vec2 POS[4] = vec2[4](
    vec2(-1.0, -1.0), vec2(1.0, -1.0),
    vec2(-1.0,  1.0), vec2(1.0,  1.0)
  );
  out vec2 vUv;
  void main() {
    vec2 p = POS[gl_VertexID];
    vUv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
    gl_Position = vec4(p, 0.0, 1.0);
  }`;

  const FRAG_SRC = `#version 300 es
  precision highp float;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uOriginal;
  uniform sampler2D uCrispAlbedo;
  uniform sampler2D uRawAlbedoHyper;
  uniform sampler2D uRawAlbedoInterior;
  uniform sampler2D uShading;
  uniform sampler2D uRoughness;
  uniform sampler2D uMetallic;
  uniform sampler2D uNormal;
  uniform sampler2D uEmissive;
  uniform sampler2D uShadowAM;
  uniform sampler2D uShadowPM;
  uniform sampler2D uObjectId;
  uniform sampler2D uWaterMask;
  uniform sampler2D uMarigoldMetalRaw;

  uniform int uChannelMode;     // 0=Relight A/B, 1=Original, 2=RawHyper, 3=Crisp, 4=Shading, 5=Roughness, 6=Metallic, 7=Normal, 8=MarigoldMetalPitfall, 9=RawInterior
  uniform int uViewMode;        // 0=Split Wipe, 1=Baseline Only, 2=T6 PBR Only
  uniform float uSplitPos;      // 0..1
  uniform float uTime;
  uniform vec2 uZoomCenter;
  uniform float uZoomFactor;    // 1.0 or 2.0

  uniform vec3 uSunDir;         // +X right, +Y up, +Z toward camera
  uniform float uSunAzimuthDeg;
  uniform float uSunElevDeg;
  uniform vec3 uSunColor;
  uniform float uSunIntensity;
  uniform vec3 uSkyColor;
  uniform vec3 uGroundColor;
  uniform float uAmbientIntensity;
  uniform vec3 uSkyTopTint;
  uniform vec3 uSkyHorizonTint;
  uniform float uNightFactor;
  uniform float uPointLightBoost;
  uniform vec3 uBaselineTint;
  uniform float uBaselineExposure;
  uniform float uBaselineContrast;
  uniform float uShadowStrength;
  uniform vec3 uShadowTint;

  #define MAX_LIGHTS 18
  uniform int uNumLights;
  uniform vec4 uLightPosRad[MAX_LIGHTS];   // xy = uv, z = radius, w = flicker
  uniform vec4 uLightColInt[MAX_LIGHTS];   // rgb = color, w = intensity

  const float PI = 3.14159265359;

  vec3 srgbToLin(vec3 c) {
    return pow(max(c, vec3(0.0)), vec3(2.2));
  }
  vec3 linToSrgb(vec3 c) {
    return pow(max(c, vec3(0.0)), vec3(1.0 / 2.2));
  }
  vec3 acesToneMap(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
  }

  // Smoothly sample 6-channel Cycles shadow arc based on azimuth (East 166 -> Noon 270 -> West 14)
  float sampleShadowArc(vec2 uv, float azDeg) {
    vec3 am = texture(uShadowAM, uv).rgb; // R=06:15(166), G=08:30(198), B=11:00(238)
    vec3 pm = texture(uShadowPM, uv).rgb; // R=13:30(302), G=16:00(342), B=18:15(14 -> 374)
    // Unwrap azimuth into continuous solar arc [145..390]: values < 100 wrap +360
    float az = azDeg < 100.0 ? azDeg + 360.0 : azDeg;
    float s0 = am.r, s1 = am.g, s2 = am.b, s3 = pm.r, s4 = pm.g, s5 = pm.b;
    if (az <= 166.0) return s0;
    if (az <= 198.0) return mix(s0, s1, (az - 166.0) / 32.0);
    if (az <= 238.0) return mix(s1, s2, (az - 198.0) / 40.0);
    if (az <= 302.0) return mix(s2, s3, (az - 238.0) / 64.0);
    if (az <= 342.0) return mix(s3, s4, (az - 302.0) / 40.0);
    if (az <= 374.0) return mix(s4, s5, (az - 342.0) / 32.0);
    return s5;
  }

  // GGX NDF
  float distGGX(vec3 N, vec3 H, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float ndh = max(dot(N, H), 0.0);
    float denom = (ndh * ndh * (a2 - 1.0) + 1.0);
    return a2 / max(PI * denom * denom, 0.0001);
  }
  float geomSchlickGGX(float ndv, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    return ndv / max(ndv * (1.0 - k) + k, 0.0001);
  }
  float geomSmith(vec3 N, vec3 V, vec3 L, float rough) {
    return geomSchlickGGX(max(dot(N, V), 0.0), rough) *
           geomSchlickGGX(max(dot(N, L), 0.0), rough);
  }
  vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
  }

  vec3 viridis(float t) {
    t = clamp(t, 0.0, 1.0);
    vec3 c0 = vec3(0.267, 0.005, 0.329);
    vec3 c1 = vec3(0.229, 0.322, 0.545);
    vec3 c2 = vec3(0.128, 0.567, 0.551);
    vec3 c3 = vec3(0.369, 0.789, 0.383);
    vec3 c4 = vec3(0.993, 0.906, 0.144);
    if (t < 0.25) return mix(c0, c1, t * 4.0);
    if (t < 0.50) return mix(c1, c2, (t - 0.25) * 4.0);
    if (t < 0.75) return mix(c2, c3, (t - 0.50) * 4.0);
    return mix(c3, c4, (t - 0.75) * 4.0);
  }

  vec3 evalBaseline(vec2 uv, float isSky, vec3 emTex) {
    vec3 orig = texture(uOriginal, uv).rgb;
    vec3 lin = srgbToLin(orig);
    if (isSky > 0.5) {
      float skyGrad = clamp(uv.y / 0.28, 0.0, 1.0);
      vec3 st = mix(uSkyTopTint, uSkyHorizonTint, skyGrad);
      return linToSrgb(clamp(lin * st, 0.0, 1.25));
    }
    vec3 graded = lin * srgbToLin(uBaselineTint) * uBaselineExposure;
    // Simple 2D contrast & naive night emissive add (keeps baked shadows & warm sunlight!)
    vec3 srgb = linToSrgb(graded);
    srgb = clamp((srgb - 0.5) * uBaselineContrast + 0.5, 0.0, 1.0);
    srgb += emTex * (0.25 + 0.85 * uNightFactor);
    return clamp(srgb, 0.0, 1.0);
  }

  vec3 evalT6Relight(vec2 uv, float isSky, float isWater, vec3 emTex) {
    vec3 origSrgb = texture(uOriginal, uv).rgb;
    if (isSky > 0.5) {
      vec3 skyLin = srgbToLin(origSrgb);
      float skyGrad = clamp(uv.y / 0.28, 0.0, 1.0);
      vec3 st = mix(uSkyTopTint, uSkyHorizonTint, skyGrad);
      // Subtle sun glow on sky near sun azimuth
      float azRad = radians(uSunAzimuthDeg);
      float sunU = clamp(0.5 + cos(azRad) * 0.42, 0.05, 0.95);
      float sunV = clamp(0.14 - sin(radians(uSunElevDeg)) * 0.12, 0.02, 0.18);
      float dSun = length((uv - vec2(sunU, sunV)) * vec2(1.78, 1.0));
      vec3 sunGlow = uSunColor * exp(-dSun * 4.8) * (0.32 * (1.0 - 0.72 * uNightFactor));
      vec3 col = acesToneMap(skyLin * st * (1.0 - 0.10 * uNightFactor) + sunGlow);
      return linToSrgb(col);
    }

    vec3 albedo = srgbToLin(texture(uCrispAlbedo, uv).rgb);
    float rough = clamp(texture(uRoughness, uv).r, 0.05, 0.98);
    float metal = clamp(texture(uMetallic, uv).r, 0.0, 1.0);
    vec3 N = normalize(texture(uNormal, uv).rgb * 2.0 - 1.0);

    // Subtle animated ripples on river water surface
    if (isWater > 0.5) {
      vec2 flow = texture(uWaterMask, uv).gb * 2.0 - 1.0;
      float w1 = sin(uv.x * 165.0 + uv.y * 95.0 - uTime * 2.1 + flow.x * 3.0);
      float w2 = cos(uv.x * 115.0 - uv.y * 190.0 - uTime * 1.6 + flow.y * 3.0);
      float w3 = sin((uv.x + uv.y) * 240.0 + uTime * 2.8);
      N = normalize(vec3((w1 * 0.055 + w3 * 0.025), (w2 * 0.065 + w3 * 0.025), 1.0));
    } else {
      // Painterly normal moderation so coarse terrain facets stay silky while keeping crisp relief
      N = normalize(mix(vec3(0.0, 0.0, 1.0), N, 0.82));
    }

    vec3 V = normalize(vec3((0.5 - uv.x) * 0.25, (uv.y - 0.5) * 0.18, 1.0));
    vec3 L = normalize(uSunDir);
    vec3 H = normalize(V + L);

    float ndl = max(dot(N, L), 0.0);
    // Painterly wrapped half-Lambert support so curved masonry stays rich
    float ndlWrap = clamp((dot(N, L) + 0.14) / 1.14, 0.0, 1.0);
    float ndv = max(dot(N, V), 0.001);

    // 3D proxy soft shadow map synced with live sun azimuth!
    float shadRaw = sampleShadowArc(uv, uSunAzimuthDeg);
    // At high noon elevation (>50 deg) shorten cast shadows naturally
    float elevRelax = smoothstep(42.0, 68.0, uSunElevDeg) * 0.36;
    float shadVis = mix(1.0, clamp(mix(shadRaw, 1.0, elevRelax), 0.0, 1.0), uShadowStrength);

    // Cook-Torrance BRDF
    vec3 F0 = mix(vec3(0.04), albedo, metal);
    if (isWater > 0.5) F0 = vec3(0.045);

    float D = distGGX(N, H, rough);
    float G = geomSmith(N, V, L, rough);
    vec3 F = fresnelSchlick(max(dot(H, V), 0.0), F0);

    vec3 spec = (D * G * F) / max(4.0 * ndv * max(ndl, 0.05), 0.001);
    // Keep water glint and golden dome gleam cinematic without blowing out
    spec = min(spec, isWater > 0.5 ? vec3(3.2) : vec3(2.4));

    vec3 kD = (vec3(1.0) - F) * (1.0 - metal);
    vec3 diffuse = kD * albedo / PI;

    // Direct sun / moon radiance with shadow color tinting
    vec3 directCol = uSunColor * uSunIntensity;
    vec3 litSun = (diffuse * (PI * mix(ndlWrap, ndl, 0.65)) + spec * ndl * 1.15) * directCol * shadVis;

    // Hemispheric sky/ground ambient (cooler inside shadows)
    float hemi = N.y * 0.5 + 0.5;
    vec3 ambCol = mix(uGroundColor, uSkyColor, hemi);
    vec3 shadowColorMod = mix(uShadowTint, vec3(1.0), shadVis);
    vec3 ambient = albedo * (1.0 - 0.65 * metal) * ambCol * uAmbientIntensity * shadowColorMod;

    // Metallic golden dome & water IBL environment reflection approximation
    vec3 R = reflect(-V, N);
    vec3 envCol = mix(uGroundColor * 0.9, uSkyColor * 1.35, clamp(R.y * 0.5 + 0.5, 0.0, 1.0));
    vec3 F_env = fresnelSchlick(ndv, F0);
    float envScale = mix(0.18, 1.05, metal) * (1.0 - rough * 0.72);
    if (isWater > 0.5) envScale = 0.78;
    vec3 iblSpec = envCol * F_env * envScale * (0.45 + 0.55 * shadVis);

    vec3 color = ambient + litSun + iblSpec;

    // Dynamic Point Lights (braziers, foundry furnaces, beacon, harbor lanterns, citadel windows)
    float aspect = 1344.0 / 756.0;
    for (int i = 0; i < MAX_LIGHTS; i++) {
      if (i >= uNumLights) break;
      vec2 luv = uLightPosRad[i].xy;
      float rad = max(uLightPosRad[i].z, 0.015);
      float flick = uLightPosRad[i].w;
      vec3 lcol = uLightColInt[i].rgb;
      float lint = uLightColInt[i].w * uPointLightBoost;
      if (lint <= 0.01) continue;

      vec2 delta = (luv - uv) * vec2(aspect, 1.0);
      float effRad = rad * (1.65 + 0.95 * uNightFactor);
      float maxD = effRad * 2.2;
      if (abs(delta.x) > maxD || abs(delta.y) > maxD) continue;
      float dist = length(delta);
      if (dist < maxD) {
        float pulse = 1.0 + flick * 0.45 * sin(uTime * (5.2 + float(i) * 1.37) + float(i) * 2.1);
        float atten = 1.0 / (1.0 + pow(dist / max(effRad * 0.48, 0.006), 2.15));
        atten *= smoothstep(maxD, effRad * 0.35, dist);
        vec3 pL = normalize(vec3(delta.x, -delta.y, 0.095));
        float pNdl = clamp(dot(N, pL) * 0.75 + 0.35, 0.0, 1.0);
        vec3 pH = normalize(V + pL);
        float pSpec = distGGX(N, pH, max(rough, 0.14)) * 0.16;
        vec3 contrib = (albedo * (1.0 - 0.5 * metal) * pNdl + F0 * pSpec * (isWater > 0.5 ? 1.8 : 0.75));
        color += contrib * lcol * (lint * pulse * atten * 0.95);
      }
    }

    // Emissive flames / furnaces / glowing windows
    vec3 emLin = srgbToLin(emTex);
    float emStrength = 0.55 + 2.10 * uNightFactor;
    color += emLin * emStrength;

    // Gentle exposure calibration + ACES filmic tone map
    color = acesToneMap(color * 1.08);
    return linToSrgb(color);
  }

  void main() {
    // Safely clamp zoom center so 1x is always full frame and 2x never clamps image borders
    float zf = max(uZoomFactor, 1.0);
    float halfSpan = 0.5 / zf;
    vec2 zc = clamp(uZoomCenter, vec2(halfSpan), vec2(1.0 - halfSpan));
    vec2 uv = zc + (vUv - 0.5) / zf;
    uv = clamp(uv, vec2(0.0005), vec2(0.9995));

    if (uChannelMode == 1) { fragColor = vec4(texture(uOriginal, uv).rgb, 1.0); return; }
    if (uChannelMode == 2) { fragColor = vec4(texture(uRawAlbedoHyper, uv).rgb, 1.0); return; }
    if (uChannelMode == 3) { fragColor = vec4(texture(uCrispAlbedo, uv).rgb, 1.0); return; }
    if (uChannelMode == 4) { fragColor = vec4(texture(uShading, uv).rgb, 1.0); return; }
    if (uChannelMode == 5) { fragColor = vec4(viridis(texture(uRoughness, uv).r), 1.0); return; }
    if (uChannelMode == 6) {
      float m = texture(uMetallic, uv).r;
      vec3 base = texture(uOriginal, uv).rgb * 0.25;
      fragColor = vec4(mix(base, vec3(1.0, 0.82, 0.18), smoothstep(0.02, 0.85, m)), 1.0);
      return;
    }
    if (uChannelMode == 7) { fragColor = vec4(texture(uNormal, uv).rgb, 1.0); return; }
    if (uChannelMode == 8) { fragColor = vec4(viridis(texture(uMarigoldMetalRaw, uv).r), 1.0); return; }
    if (uChannelMode == 9) { fragColor = vec4(texture(uRawAlbedoInterior, uv).rgb, 1.0); return; }

    float idVal = floor(texture(uObjectId, uv).r * 255.0 + 0.5);
    float isSky = idVal < 0.5 ? 1.0 : 0.0;
    float isWater = abs(idVal - 2.0) < 0.5 ? 1.0 : 0.0;
    vec3 emTex = texture(uEmissive, uv).rgb;

    vec3 outCol;
    if (uViewMode == 1) {
      outCol = evalBaseline(uv, isSky, emTex);
    } else if (uViewMode == 2) {
      outCol = evalT6Relight(uv, isSky, isWater, emTex);
    } else {
      if (vUv.x < uSplitPos) {
        outCol = evalBaseline(uv, isSky, emTex);
      } else {
        outCol = evalT6Relight(uv, isSky, isWater, emTex);
      }
      // Crisp 2px gold divider line
      float distPx = abs(vUv.x - uSplitPos) * 1344.0;
      if (distPx < 1.35) {
        outCol = mix(outCol, vec3(0.95, 0.80, 0.45), 0.92);
      }
    }
    fragColor = vec4(outCol, 1.0);
  }`;

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error('T6 Shader compile error: ' + gl.getShaderInfoLog(sh));
    }
    return sh;
  }

  function createProgram(gl, vSrc, fSrc) {
    const p = gl.createProgram();
    gl.attachShader(p, compileShader(gl, gl.VERTEX_SHADER, vSrc));
    gl.attachShader(p, compileShader(gl, gl.FRAGMENT_SHADER, fSrc));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new Error('T6 Program link error: ' + gl.getProgramInfoLog(p));
    }
    return p;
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

  function makeTexture(gl, img, nearest) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, nearest ? gl.NEAREST : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, nearest ? gl.NEAREST : gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    return tex;
  }

  class T6RelightLab {
    constructor(canvas) {
      this.canvas = canvas;
      this.gl = canvas.getContext('webgl2', {
        alpha: false,
        antialias: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!this.gl) throw new Error('WebGL2 not supported for T6RelightLab');
      this.ready = false;
      this.textures = {};
      this.lights = [];
      this.state = {
        preset: 'dawn',
        azimuth: PRESETS.dawn.azimuth,
        elevation: PRESETS.dawn.elevation,
        viewMode: 0,      // 0=Split, 1=Baseline, 2=T6
        channelMode: 0,   // 0=Relight
        splitPos: 0.5,
        zoomFactor: 1.0,
        zoomCenter: [0.5, 0.5],
        time: 0,
        animate: true,
      };
      this.prog = createProgram(this.gl, VERT_SRC, FRAG_SRC);
      this.vao = this.gl.createVertexArray();
      this._cacheUniforms();
    }

    _cacheUniforms() {
      const gl = this.gl;
      const names = [
        'uOriginal', 'uCrispAlbedo', 'uRawAlbedoHyper', 'uRawAlbedoInterior',
        'uShading', 'uRoughness', 'uMetallic', 'uNormal', 'uEmissive',
        'uShadowAM', 'uShadowPM', 'uObjectId', 'uWaterMask', 'uMarigoldMetalRaw',
        'uChannelMode', 'uViewMode', 'uSplitPos', 'uTime', 'uZoomCenter', 'uZoomFactor',
        'uSunDir', 'uSunAzimuthDeg', 'uSunElevDeg', 'uSunColor', 'uSunIntensity',
        'uSkyColor', 'uGroundColor', 'uAmbientIntensity', 'uSkyTopTint', 'uSkyHorizonTint',
        'uNightFactor', 'uPointLightBoost', 'uBaselineTint', 'uBaselineExposure',
        'uBaselineContrast', 'uShadowStrength', 'uShadowTint',
        'uNumLights', 'uLightPosRad', 'uLightColInt',
      ];
      this.u = {};
      for (const n of names) {
        this.u[n] = gl.getUniformLocation(this.prog, n);
      }
    }

    async init() {
      const texSpecs = [
        ['original', './exp2_t6_relight/l2_original.webp', false],
        ['crisp', './exp2_t6_relight/crisp_albedo.webp', false],
        ['rawHyper', './exp2_t6_relight/raw_albedo_hypersim.webp', false],
        ['rawInterior', './exp2_t6_relight/raw_albedo_interior.webp', false],
        ['shading', './exp2_t6_relight/marigold_shading.webp', false],
        ['roughness', './exp2_t6_relight/pbr_roughness.webp', false],
        ['metallic', './exp2_t6_relight/pbr_metallic.webp', false],
        ['normal', './exp2_t6_relight/pbr_normal.webp', false],
        ['emissive', './exp2_t6_relight/l2_emissive.webp', false],
        ['shadowAM', '../exp_concept_proxy/assets/l2/l2_shadows_am.webp', false],
        ['shadowPM', '../exp_concept_proxy/assets/l2/l2_shadows_pm.webp', false],
        ['objectId', '../exp_concept_proxy/assets/l2/l2_object_id.png', true],
        ['waterMask', '../exp_concept_proxy/assets/l2/l2_water_mask_3d.webp', false],
        ['marigoldMetalRaw', './exp2_t6_relight/marigold_metallicity_raw.webp', false],
      ];

      const [imgs, lightsResp] = await Promise.all([
        Promise.all(texSpecs.map(([, url]) => loadImage(url))),
        fetch('./exp2_t6_relight/t6_lights.json').then((r) => r.json()),
      ]);

      texSpecs.forEach(([key, , nearest], i) => {
        this.textures[key] = makeTexture(this.gl, imgs[i], nearest);
      });
      this.lights = (lightsResp.lights || []).slice(0, 18);
      this.ready = true;
      this.render(0);
    }

    setPreset(presetId) {
      const p = PRESETS[presetId] || PRESETS.dusk;
      this.state.preset = p.id;
      this.state.azimuth = p.azimuth;
      this.state.elevation = p.elevation;
      this.render(this.state.time);
      return p;
    }

    setState(patch) {
      Object.assign(this.state, patch);
      this.render(this.state.time);
    }

    render(tSec) {
      if (!this.ready) return;
      this.state.time = tSec;
      const gl = this.gl;
      const p = PRESETS[this.state.preset] || PRESETS.dusk;

      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.useProgram(this.prog);
      gl.bindVertexArray(this.vao);

      const bindOrder = [
        ['original', 'uOriginal'],
        ['crisp', 'uCrispAlbedo'],
        ['rawHyper', 'uRawAlbedoHyper'],
        ['rawInterior', 'uRawAlbedoInterior'],
        ['shading', 'uShading'],
        ['roughness', 'uRoughness'],
        ['metallic', 'uMetallic'],
        ['normal', 'uNormal'],
        ['emissive', 'uEmissive'],
        ['shadowAM', 'uShadowAM'],
        ['shadowPM', 'uShadowPM'],
        ['objectId', 'uObjectId'],
        ['waterMask', 'uWaterMask'],
        ['marigoldMetalRaw', 'uMarigoldMetalRaw'],
      ];
      bindOrder.forEach(([key, uni], unit) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, this.textures[key]);
        gl.uniform1i(this.u[uni], unit);
      });

      // Compute OpenGL camera/tangent-space light vector (+X right, +Y up, +Z toward viewer)
      // In Blender L2: 0=+X right(West), 180=-X left(East), 90=+Y into valley(away), 270=-Y toward camera
      const az = (this.state.azimuth * Math.PI) / 180.0;
      const el = (this.state.elevation * Math.PI) / 180.0;
      const lx = Math.cos(az) * Math.cos(el);
      const ly = Math.sin(el);
      const lz = Math.max(0.18, -Math.sin(az) * Math.cos(el) * 0.55 + 0.42);
      const len = Math.hypot(lx, ly, lz);

      gl.uniform1i(this.u.uChannelMode, this.state.channelMode);
      gl.uniform1i(this.u.uViewMode, this.state.viewMode);
      gl.uniform1f(this.u.uSplitPos, this.state.splitPos);
      gl.uniform1f(this.u.uTime, tSec);
      gl.uniform2f(this.u.uZoomCenter, this.state.zoomCenter[0], this.state.zoomCenter[1]);
      gl.uniform1f(this.u.uZoomFactor, this.state.zoomFactor);

      gl.uniform3f(this.u.uSunDir, lx / len, ly / len, lz / len);
      gl.uniform1f(this.u.uSunAzimuthDeg, this.state.azimuth);
      gl.uniform1f(this.u.uSunElevDeg, this.state.elevation);
      gl.uniform3fv(this.u.uSunColor, p.sunColor);
      gl.uniform1f(this.u.uSunIntensity, p.sunIntensity);
      gl.uniform3fv(this.u.uSkyColor, p.skyColor);
      gl.uniform3fv(this.u.uGroundColor, p.groundColor);
      gl.uniform1f(this.u.uAmbientIntensity, p.ambientIntensity);
      gl.uniform3fv(this.u.uSkyTopTint, p.skyTopTint);
      gl.uniform3fv(this.u.uSkyHorizonTint, p.skyHorizonTint);
      gl.uniform1f(this.u.uNightFactor, p.nightFactor);
      gl.uniform1f(this.u.uPointLightBoost, p.pointLightBoost);
      gl.uniform3fv(this.u.uBaselineTint, p.baselineTint);
      gl.uniform1f(this.u.uBaselineExposure, p.baselineExposure);
      gl.uniform1f(this.u.uBaselineContrast, p.baselineContrast);
      gl.uniform1f(this.u.uShadowStrength, p.shadowStrength);
      gl.uniform3fv(this.u.uShadowTint, p.shadowTint);

      const posRad = new Float32Array(18 * 4);
      const colInt = new Float32Array(18 * 4);
      for (let i = 0; i < this.lights.length; i++) {
        const lt = this.lights[i];
        posRad[i * 4 + 0] = lt.u;
        posRad[i * 4 + 1] = lt.v;
        posRad[i * 4 + 2] = lt.radius || 0.04;
        posRad[i * 4 + 3] = lt.flicker || 0.15;
        colInt[i * 4 + 0] = lt.color[0];
        colInt[i * 4 + 1] = lt.color[1];
        colInt[i * 4 + 2] = lt.color[2];
        colInt[i * 4 + 3] = lt.intensity || 1.0;
      }
      gl.uniform1i(this.u.uNumLights, this.lights.length);
      gl.uniform4fv(this.u.uLightPosRad, posRad);
      gl.uniform4fv(this.u.uLightColInt, colInt);

      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
  }

  global.T6RelightLab = T6RelightLab;
  global.T6_PRESETS = PRESETS;
})(window);
