/**
 * Experiment 3 (T7): Hunyuan 3D V3.6 Ship Multi-View, Scene Fusion,
 * Real-Time WebGL2 Anisotropic Kuwahara Oil-Painting Filter (STRICTLY on the 3D ship FBO,
 * 0% background blur!), AND Zero-Dependency Pure WebGL2 GLB Orbit Viewer (`hero_ship_lod.glb`).
 */
(function (global) {
  'use strict';

  const SCREEN_VERT = `#version 300 es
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

  const FBO_VERT = `#version 300 es
  precision highp float;
  const vec2 POS[4] = vec2[4](
    vec2(-1.0, -1.0), vec2(1.0, -1.0),
    vec2(-1.0,  1.0), vec2(1.0,  1.0)
  );
  out vec2 vUv;
  void main() {
    vec2 p = POS[gl_VertexID];
    vUv = p * 0.5 + 0.5;
    gl_Position = vec4(p, 0.0, 1.0);
  }`;

  // Pass 1: Extract & place the 3D ship sprite onto a clean RGBA offscreen FBO (1344x756)
  // so Anisotropic Kuwahara runs ONLY on the 3D ship pixels — NEVER touching background!
  const SHIP_SPRITE_FRAG = `#version 300 es
  precision highp float;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uShipTex;
  uniform vec4 uAtlasRect;   // u0, v0, du, dv inside sprite/atlas
  uniform vec4 uDestRect;    // u0, v0, du, dv on 1344x756 scene
  uniform float uFlipX;

  void main() {
    vec2 local = (vUv - uDestRect.xy) / max(uDestRect.zw, vec2(0.0001));
    if (local.x < 0.0 || local.x > 1.0 || local.y < 0.0 || local.y > 1.0) {
      fragColor = vec4(0.0);
      return;
    }
    if (uFlipX > 0.5) local.x = 1.0 - local.x;
    vec2 sampleUv = uAtlasRect.xy + local * uAtlasRect.zw;
    fragColor = texture(uShipTex, sampleUv);
  }`;

  // Pass 2: Structure Tensor (Sobel E, F, G -> dominant tangent orientation + anisotropy) on Ship FBO
  const TENSOR_FRAG = `#version 300 es
  precision highp float;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uShipFbo;
  uniform vec2 uTexel;

  float lum(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }

  vec3 sampleSafe(vec2 uv) {
    vec4 s = texture(uShipFbo, uv);
    return s.a > 0.02 ? s.rgb : vec3(0.0);
  }

  void main() {
    vec4 center = texture(uShipFbo, vUv);
    if (center.a < 0.01) {
      fragColor = vec4(1.0, 0.0, 0.0, 0.0);
      return;
    }
    // 3x3 smoothed structure tensor from Sobel gradients
    float E = 0.0, F = 0.0, G = 0.0, wSum = 0.0;
    for (int dy = -1; dy <= 1; dy++) {
      for (int dx = -1; dx <= 1; dx++) {
        vec2 o = vec2(float(dx), float(dy)) * uTexel;
        vec2 p = vUv + o;
        float w = (dx == 0 && dy == 0) ? 4.0 : ((dx == 0 || dy == 0) ? 2.0 : 1.0);
        // Only count gradient if neighborhood lies on ship (prevents alpha-border gradient spike)
        float tl = lum(sampleSafe(p + vec2(-uTexel.x, -uTexel.y)));
        float tc = lum(sampleSafe(p + vec2(0.0,       -uTexel.y)));
        float tr = lum(sampleSafe(p + vec2( uTexel.x, -uTexel.y)));
        float ml = lum(sampleSafe(p + vec2(-uTexel.x,  0.0)));
        float mr = lum(sampleSafe(p + vec2( uTexel.x,  0.0)));
        float bl = lum(sampleSafe(p + vec2(-uTexel.x,  uTexel.y)));
        float bc = lum(sampleSafe(p + vec2(0.0,        uTexel.y)));
        float br = lum(sampleSafe(p + vec2( uTexel.x,  uTexel.y)));
        float gx = (-tl - 2.0 * ml - bl + tr + 2.0 * mr + br) * 0.25;
        float gy = (-tl - 2.0 * tc - tr + bl + 2.0 * bc + br) * 0.25;
        E += w * gx * gx;
        F += w * gx * gy;
        G += w * gy * gy;
        wSum += w;
      }
    }
    E /= wSum; F /= wSum; G /= wSum;
    float disc = sqrt(max((E - G) * (E - G) + 4.0 * F * F, 0.0));
    float l1 = 0.5 * (E + G + disc);
    float l2 = 0.5 * (E + G - disc);
    // Tangent direction (perpendicular to gradient = along plank/mast strokes)
    float phi = 0.5 * atan(2.0 * F, E - G) + 1.5707963;
    float aniso = clamp((l1 - l2) / max(l1 + l2, 1e-5), 0.0, 1.0);
    fragColor = vec4(cos(phi) * 0.5 + 0.5, sin(phi) * 0.5 + 0.5, aniso, center.a);
  }`;

  // Pass 3: 8-Sector Anisotropic Kuwahara Oil-Painting Filter (ONLY on Ship FBO!)
  // Preserves sharp silhouette alpha and thin rigging while coalescing 3D specular/wood gradients
  // into directional Style E impasto brushstrokes.
  const KUWAHARA_FRAG = `#version 300 es
  precision highp float;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uShipFbo;
  uniform sampler2D uTensorFbo;
  uniform vec2 uTexel;
  uniform float uRadius;       // 3.0 .. 7.0
  uniform float uMixWeight;    // 0.0 .. 1.0
  uniform float uStyleWarmth;  // subtle Style E pigment harmony
  uniform float uTimeMood;     // 0=dawn, 1=dusk, 2=night

  const float PI = 3.14159265359;

  void main() {
    vec4 orig = texture(uShipFbo, vUv);
    if (orig.a < 0.01) {
      fragColor = vec4(0.0);
      return;
    }
    if (uMixWeight <= 0.001) {
      fragColor = orig;
      return;
    }

    vec4 tInfo = texture(uTensorFbo, vUv);
    float cs = tInfo.r * 2.0 - 1.0;
    float sn = tInfo.g * 2.0 - 1.0;
    float aniso = tInfo.b;

    // Anisotropic ellipse axes aligned with dominant brushstroke tangent
    float alphaEcc = 1.0;
    float a = uRadius * (alphaEcc + aniso) / alphaEcc;
    float b = uRadius * alphaEcc / (alphaEcc + aniso);
    mat2 SR = mat2(cs / max(a, 1.0), -sn / max(a, 1.0),
                   sn / max(b, 1.0),  cs / max(b, 1.0));

    vec3 m[8];
    vec3 s[8];
    float wSum[8];
    for (int k = 0; k < 8; k++) {
      m[k] = vec3(0.0);
      s[k] = vec3(0.0);
      wSum[k] = 0.0;
    }

    int maxR = int(ceil(uRadius));
    // Fixed upper loop bound for WebGL2 static unroll safety (max radius = 7)
    for (int j = -7; j <= 7; j++) {
      if (abs(j) > maxR) continue;
      for (int i = -7; i <= 7; i++) {
        if (abs(i) > maxR) continue;
        vec2 offsetPx = vec2(float(i), float(j));
        vec2 v = SR * offsetPx;
        float r2 = dot(v, v);
        if (r2 > 1.0) continue;

        vec4 smp = texture(uShipFbo, vUv + offsetPx * uTexel);
        if (smp.a < 0.15) continue;

        float gWeight = exp(-2.2 * r2) * smp.a;
        float ang = atan(v.y, v.x);
        if (ang < 0.0) ang += 2.0 * PI;
        float sectorF = ang / (PI * 0.25); // 0..8
        int k0 = int(floor(sectorF)) & 7;
        int k1 = (k0 + 1) & 7;
        float frac = fract(sectorF);
        // Smooth sector overlap (Papari-style) avoids sharp angular artifacts
        float w0 = gWeight * (1.0 - smoothstep(0.35, 0.95, frac));
        float w1 = gWeight * smoothstep(0.05, 0.65, frac);

        vec3 c = smp.rgb;
        m[k0] += c * w0; s[k0] += c * c * w0; wSum[k0] += w0;
        m[k1] += c * w1; s[k1] += c * c * w1; wSum[k1] += w1;
      }
    }

    vec3 finalCol = vec3(0.0);
    float totalW = 0.0;
    const float q = 10.0;
    for (int k = 0; k < 8; k++) {
      if (wSum[k] < 1e-4) continue;
      vec3 meanC = m[k] / wSum[k];
      vec3 varC = max(s[k] / wSum[k] - meanC * meanC, vec3(0.0));
      float sigma2 = varC.r + varC.g + varC.b;
      float wk = 1.0 / (1.0 + pow(sigma2 * 3200.0, q * 0.5));
      finalCol += meanC * wk;
      totalW += wk;
    }
    vec3 kuw = totalW > 1e-4 ? (finalCol / totalW) : orig.rgb;

    // Preserve thin rigging / narrow silhouette crispness so ropes don't wash out
    float neighborAlpha =
      texture(uShipFbo, vUv + vec2(uTexel.x * 2.0, 0.0)).a +
      texture(uShipFbo, vUv - vec2(uTexel.x * 2.0, 0.0)).a +
      texture(uShipFbo, vUv + vec2(0.0, uTexel.y * 2.0)).a +
      texture(uShipFbo, vUv - vec2(0.0, uTexel.y * 2.0)).a;
    float thinRopeGuard = smoothstep(0.9, 3.3, neighborAlpha);

    // Subtle directional impasto brushstroke relief & Style E ochre/amber oil-glaze cohesion
    vec3 painted = kuw;
    if (uTimeMood < 0.5) {
      // Dawn cool painterly harmony
      painted = mix(painted, painted * vec3(0.94, 1.00, 1.08), 0.30 * uStyleWarmth);
    } else if (uTimeMood < 1.5) {
      // Style E golden dusk impasto glaze: gently lift warm umber/ochre richness & micro-contrast
      float luma = dot(painted, vec3(0.299, 0.587, 0.114));
      vec3 sat = mix(vec3(luma), painted, 1.18);
      painted = clamp((sat - 0.38) * 1.08 + 0.38, 0.0, 1.0) * vec3(1.06, 1.01, 0.90);
    } else {
      // Night moonlight + stern lantern warm contrast preserve
      float warmMask = smoothstep(0.14, 0.42, painted.r - painted.b);
      painted = mix(painted * vec3(0.90, 0.96, 1.08), painted * vec3(1.12, 1.02, 0.88), warmMask);
    }

    // Subtle canvas-weave & brush-bristle texture strictly inside opaque hull/sail strokes
    float strokePhase = (vUv.x * cs + vUv.y * sn) * 320.0;
    float crossPhase = (-vUv.x * sn + vUv.y * cs) * 980.0;
    float bristle = sin(crossPhase + sin(strokePhase) * 1.8) * 0.022;
    painted = clamp(painted + bristle * uStyleWarmth * thinRopeGuard, 0.0, 1.0);

    vec3 outRgb = mix(orig.rgb, mix(orig.rgb, painted, 0.42 + 0.58 * thinRopeGuard), uMixWeight);
    fragColor = vec4(outRgb, orig.a);
  }`;

  // Pass 4: Final Scene Compositor — composites UNTOUCHED sharp background + water reflection +
  // Cycles contact shadow + wake + Kuwahara-filtered 3D ship (or old 2D ship / split wipe) + dock occluder!
  const COMPOSITE_FRAG = `#version 300 es
  precision highp float;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uBgTex;
  uniform sampler2D uWaterMask;
  uniform sampler2D uDockOccTex;
  uniform sampler2D uOld2dTex;
  uniform sampler2D uShipRawFbo;
  uniform sampler2D uShipKuwFbo;
  uniform sampler2D uShadowTex;

  uniform int uSceneType;      // 0=L3 Harbor, 1=L2 Valley
  uniform int uCompareMode;    // 0=Kuwahara 3D, 1=Raw 3D, 2=Old 2D, 3=Split (Raw 3D | Kuwahara 3D), 4=Split (Old 2D | Kuwahara 3D)
  uniform float uSplitPos;
  uniform float uTime;
  uniform float uTimeMood;     // 0=dawn, 1=dusk, 2=night
  uniform vec2 uZoomCenter;
  uniform float uZoomFactor;

  uniform vec4 uShipDestRect;    // u0, v0, du, dv
  uniform vec4 uShadowAtlasRect; // u0, v0, du, dv
  uniform vec4 uOld2dDestRect;   // u0, v0, du, dv
  uniform vec4 uOld2dAtlasRect;  // u0, v0, du, dv
  uniform vec4 uDockOccRect;     // u0, v0, du, dv
  uniform float uWaterlineV;     // scene V where hull meets water (for subtle reflection & wake)
  uniform float uHasDockOcc;

  vec3 gradeBackground(vec3 bg, float isWater) {
    if (uTimeMood < 0.5) {
      // Dawn: crisp morning cool shadows + pale gold highlights
      float l = dot(bg, vec3(0.299, 0.587, 0.114));
      vec3 cool = bg * vec3(0.84, 0.94, 1.12);
      vec3 warmHi = bg * vec3(1.03, 0.99, 0.94);
      return clamp(mix(cool, warmHi, smoothstep(0.45, 0.85, l)) * 0.95, 0.0, 1.0);
    } else if (uTimeMood < 1.5) {
      // Dusk: native Style E golden dusk
      return bg;
    } else {
      // Night: cool indigo moonlight + subtle warm river/lantern bounce
      vec3 night = bg * vec3(0.26, 0.36, 0.58);
      if (isWater > 0.5) night *= vec3(0.90, 0.96, 1.12);
      return clamp(night, 0.0, 1.0);
    }
  }

  vec4 sampleOld2d(vec2 uv) {
    vec2 loc = (uv - uOld2dDestRect.xy) / max(uOld2dDestRect.zw, vec2(0.0001));
    if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0) return vec4(0.0);
    vec4 s = texture(uOld2dTex, uOld2dAtlasRect.xy + loc * uOld2dAtlasRect.zw);
    // Grade old 2D cutout naively by time mood (it cannot change 3D lighting!)
    s.rgb = gradeBackground(s.rgb, 0.0);
    return s;
  }

  float sampleShadowAlpha(vec2 uv) {
    vec2 loc = (uv - uShipDestRect.xy) / max(uShipDestRect.zw, vec2(0.0001));
    if (loc.x < 0.0 || loc.x > 1.0 || loc.y < 0.0 || loc.y > 1.0) return 0.0;
    vec4 sh = texture(uShadowTex, uShadowAtlasRect.xy + loc * uShadowAtlasRect.zw);
    return sh.a;
  }

  vec3 composeOne(vec2 uv, int whichMode) {
    // 0 = Kuwahara 3D, 1 = Raw 3D, 2 = Old 2D
    vec3 bgOrig = texture(uBgTex, uv).rgb;
    float wMask = texture(uWaterMask, uv).r;
    float isWater = smoothstep(0.35, 0.65, wMask);
    vec3 col = gradeBackground(bgOrig, isWater);

    if (whichMode == 2) {
      // Old 2D cutout baseline (no true 3D shadow or perspective change)
      vec4 oldS = sampleOld2d(uv);
      col = mix(col, oldS.rgb, oldS.a);
    } else {
      // Subtle, restrained water reflection strictly below waterline inside water mask
      if (isWater > 0.15 && uv.y > uWaterlineV - 0.02 && uv.y < uWaterlineV + 0.15) {
        float distBelow = max(uv.y - uWaterlineV, 0.0);
        float rippleX = sin(uv.y * 210.0 - uTime * 2.8) * (0.0022 + distBelow * 0.028);
        float mirrorV = uWaterlineV - (uv.y - uWaterlineV) * 0.92;
        vec2 rUv = vec2(uv.x + rippleX, mirrorV);
        vec4 reflS = (whichMode == 0) ? texture(uShipKuwFbo, rUv) : texture(uShipRawFbo, rUv);
        float fade = exp(-distBelow * 16.0) * smoothstep(0.14, 0.01, distBelow);
        float reflAlpha = reflS.a * fade * isWater * (uTimeMood > 1.5 ? 0.34 : 0.24);
        vec3 reflTint = reflS.rgb * (uTimeMood > 1.5 ? vec3(0.85, 0.80, 0.95) : vec3(0.66, 0.76, 0.74));
        col = mix(col, reflTint, reflAlpha);
      }

      // Cycles water contact shadow
      float shA = sampleShadowAlpha(uv) * (isWater * 0.85 + 0.15);
      float shOpacity = (uTimeMood > 1.5) ? 0.42 : 0.56;
      vec3 shColor = (uTimeMood < 0.5) ? vec3(0.10, 0.17, 0.26) :
                     (uTimeMood < 1.5) ? vec3(0.11, 0.13, 0.12) : vec3(0.03, 0.05, 0.12);
      col = mix(col, col * 0.35 + shColor * 0.25, shA * shOpacity);

      // Restrained waterline ripple / wake foam band right along hull contact
      if (isWater > 0.3) {
        vec2 wLoc = (uv - vec2(uShipDestRect.x + uShipDestRect.z * 0.5, uWaterlineV)) /
                    vec2(max(uShipDestRect.z * 0.36, 0.02), max(uShipDestRect.w * 0.055, 0.006));
        float ring = length(wLoc);
        float wake = exp(-pow(ring - 1.02, 2.0) * 14.0) *
                     (0.55 + 0.45 * sin(wLoc.x * 16.0 + uTime * 3.0)) *
                     smoothstep(1.35, 0.85, ring);
        vec3 wakeCol = (uTimeMood > 1.5) ? vec3(0.45, 0.58, 0.78) : vec3(0.88, 0.91, 0.86);
        col = mix(col, wakeCol, clamp(wake * 0.22 * isWater, 0.0, 0.28));
      }

      // Stern lantern warm water shimmer in Night mode
      if (uTimeMood > 1.5 && isWater > 0.2) {
        vec2 lantUv = vec2(uShipDestRect.x + uShipDestRect.z * 0.29, uWaterlineV + 0.015);
        vec2 ld = (uv - lantUv) * vec2(1.78, 1.0);
        float glow = exp(-length(ld) * 15.0) * (0.85 + 0.15 * sin(uTime * 6.5));
        col += vec3(1.0, 0.48, 0.12) * glow * 0.32 * isWater;
      }

      // Composite 3D Ship (Raw PBR or Kuwahara Oil-Fused!)
      vec4 shipS = (whichMode == 0) ? texture(uShipKuwFbo, uv) : texture(uShipRawFbo, uv);
      col = mix(col, shipS.rgb, shipS.a);
    }

    // Foreground wooden dock bollard occluder in L3 Harbor
    if (uHasDockOcc > 0.5) {
      vec2 dLoc = (uv - uDockOccRect.xy) / max(uDockOccRect.zw, vec2(0.0001));
      if (dLoc.x >= 0.0 && dLoc.x <= 1.0 && dLoc.y >= 0.0 && dLoc.y <= 1.0) {
        vec4 docc = texture(uDockOccTex, dLoc);
        vec3 dCol = gradeBackground(docc.rgb, 0.0);
        col = mix(col, dCol, docc.a);
      }
    }
    return col;
  }

  void main() {
    float zf = max(uZoomFactor, 1.0);
    float halfSpan = 0.5 / zf;
    vec2 zc = clamp(uZoomCenter, vec2(halfSpan), vec2(1.0 - halfSpan));
    vec2 uv = zc + (vUv - 0.5) / zf;
    uv = clamp(uv, vec2(0.0005), vec2(0.9995));

    vec3 outCol;
    if (uCompareMode <= 2) {
      outCol = composeOne(uv, uCompareMode);
    } else {
      int leftM = (uCompareMode == 3) ? 1 : 2;  // 3: Raw3D|Kuwahara, 4: Old2D|Kuwahara
      int rightM = 0;
      outCol = (vUv.x < uSplitPos) ? composeOne(uv, leftM) : composeOne(uv, rightM);
      float distPx = abs(vUv.x - uSplitPos) * 1344.0;
      if (distPx < 1.35) {
        outCol = mix(outCol, vec3(0.95, 0.80, 0.45), 0.92);
      }
    }
    fragColor = vec4(outCol, 1.0);
  }`;

  // =========================================================================
  // PURE WEBGL2 GLB 3D MESH SHADER (for bonus interactive hero_ship_lod.glb)
  // =========================================================================
  const GLB_VERT = `#version 300 es
  precision highp float;
  layout(location = 0) in vec3 aPos;
  layout(location = 1) in vec3 aNorm;
  layout(location = 2) in vec2 aUv;

  uniform mat4 uMvp;
  uniform mat4 uModel;
  uniform mat3 uNormalMat;

  out vec3 vWorldPos;
  out vec3 vNormal;
  out vec2 vUv;

  void main() {
    vec4 wp = uModel * vec4(aPos, 1.0);
    vWorldPos = wp.xyz;
    vNormal = normalize(uNormalMat * aNorm);
    vUv = aUv;
    gl_Position = uMvp * vec4(aPos, 1.0);
  }`;

  const GLB_FRAG = `#version 300 es
  precision highp float;
  in vec3 vWorldPos;
  in vec3 vNormal;
  in vec2 vUv;
  out vec4 fragColor;

  uniform sampler2D uBaseColor;
  uniform sampler2D uMetalRough;
  uniform vec3 uCamPos;
  uniform float uTimeMood;  // 0=dawn, 1=dusk, 2=night
  uniform float uTime;

  vec3 srgbToLin(vec3 c) { return pow(max(c, vec3(0.0)), vec3(2.2)); }
  vec3 linToSrgb(vec3 c) { return pow(max(c, vec3(0.0)), vec3(1.0 / 2.2)); }
  vec3 aces(vec3 x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }

  void main() {
    vec3 albedo = srgbToLin(texture(uBaseColor, vUv).rgb);
    vec2 mr = texture(uMetalRough, vUv).bg; // B=metal, G=roughness (glTF spec)
    float metal = mr.x;
    float rough = clamp(mr.y, 0.12, 0.96);

    vec3 N = normalize(vNormal);
    if (!gl_FrontFacing) N = -N;
    vec3 V = normalize(uCamPos - vWorldPos);

    vec3 L, sunCol, skyCol, gndCol;
    float sunI, ambI;
    if (uTimeMood < 0.5) {
      L = normalize(vec3(-0.78, 0.42, 0.46));
      sunCol = vec3(1.0, 0.88, 0.72); sunI = 2.4;
      skyCol = vec3(0.45, 0.65, 0.92); gndCol = vec3(0.24, 0.30, 0.38); ambI = 0.65;
    } else if (uTimeMood < 1.5) {
      L = normalize(vec3(0.80, 0.42, -0.42));
      sunCol = vec3(1.0, 0.68, 0.35); sunI = 2.7;
      skyCol = vec3(0.48, 0.44, 0.56); gndCol = vec3(0.38, 0.26, 0.18); ambI = 0.58;
    } else {
      L = normalize(vec3(-0.55, 0.72, 0.42));
      sunCol = vec3(0.48, 0.68, 1.0); sunI = 0.85;
      skyCol = vec3(0.10, 0.16, 0.30); gndCol = vec3(0.05, 0.08, 0.14); ambI = 0.36;
    }

    float ndl = max(dot(N, L), 0.0);
    vec3 H = normalize(V + L);
    float specPow = mix(96.0, 8.0, rough);
    float spec = pow(max(dot(N, H), 0.0), specPow) * (0.28 + 0.72 * (1.0 - rough));
    vec3 F0 = mix(vec3(0.04), albedo, metal);

    vec3 col = albedo * mix(gndCol, skyCol, N.y * 0.5 + 0.5) * ambI;
    col += (albedo * (1.0 - metal) * ndl + F0 * spec) * sunCol * sunI;

    // Real warm stern lantern point light in Night mode (stern sits around -X, Y~0.24)
    if (uTimeMood > 1.5) {
      vec3 lPos = vec3(-0.34, 0.24, 0.02);
      vec3 d = lPos - vWorldPos;
      float dist = length(d);
      vec3 pL = d / max(dist, 0.001);
      float pulse = 1.0 + 0.10 * sin(uTime * 6.5);
      float atten = 1.0 / (1.0 + 18.0 * dist * dist);
      float pNdl = max(dot(N, pL), 0.0) * 0.85 + 0.15;
      col += albedo * vec3(1.0, 0.42, 0.09) * (3.8 * pulse * atten * pNdl);
    }

    fragColor = vec4(linToSrgb(aces(col * 1.05)), 1.0);
  }`;

  // Simple math helpers for 3D GLB viewer
  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad * 0.5);
    const nf = 1.0 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0,
    ]);
  }
  function mat4LookAt(eye, target, up) {
    let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
    let zl = Math.hypot(zx, zy, zz) || 1;
    zx /= zl; zy /= zl; zz /= zl;
    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    let xl = Math.hypot(xx, xy, xz) || 1;
    xx /= xl; xy /= xl; xz /= xl;
    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;
    return new Float32Array([
      xx, yx, zx, 0,
      xy, yy, zy, 0,
      xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
      -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
      -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
      1,
    ]);
  }
  function mat4Mul(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        o[c * 4 + r] =
          a[0 * 4 + r] * b[c * 4 + 0] +
          a[1 * 4 + r] * b[c * 4 + 1] +
          a[2 * 4 + r] * b[c * 4 + 2] +
          a[3 * 4 + r] * b[c * 4 + 3];
      }
    }
    return o;
  }

  function compile(gl, type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      throw new Error('T7 Shader error: ' + gl.getShaderInfoLog(s));
    }
    return s;
  }
  function link(gl, vs, fs) {
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, vs));
    gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new Error('T7 Link error: ' + gl.getProgramInfoLog(p));
    }
    return p;
  }
  function loadImage(url) {
    return new Promise((res, rej) => {
      const i = new Image();
      i.crossOrigin = 'anonymous';
      i.onload = () => res(i);
      i.onerror = () => rej(new Error('Failed to load: ' + url));
      i.src = url;
    });
  }
  function makeTex(gl, src, clamp = true) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, clamp ? gl.CLAMP_TO_EDGE : gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, clamp ? gl.CLAMP_TO_EDGE : gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src);
    return t;
  }
  function makeFbo(gl, w, h, withDepth = false) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);

    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    let rb = null;
    if (withDepth) {
      rb = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, rb);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, w, h);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { fb, tex, rb, w, h };
  }

  class T7ShipLab {
    constructor(canvas) {
      this.canvas = canvas;
      this.gl = canvas.getContext('webgl2', {
        alpha: false,
        antialias: true,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!this.gl) throw new Error('WebGL2 not supported for T7ShipLab');
      this.ready = false;
      this.glbReady = false;
      this.textures = {};
      this.metrics = null;

      this.state = {
        subMode: 'l3_fusion',  // 'l3_fusion' | 'l2_fusion' | 'multiview' | 'glb_viewer'
        compareMode: 4,        // 0=Kuwahara 3D, 1=Raw 3D, 2=Old 2D, 3=Split(Raw3D|Kuw), 4=Split(Old2D|Kuw)
        splitPos: 0.5,
        headingIdx: 1,         // 0..7 (1 = 45° SE moored harbor pose)
        timeMood: 1,           // 0=dawn, 1=dusk, 2=night
        useCycles3Time: true,  // Use dedicated 768px Cycles dawn/dusk/night hero renders at heading 1 in L3
        kuwRadius: 4.5,        // 3..7
        kuwMix: 0.80,          // 0..1
        zoomFactor: 1.0,       // 1.0 or 2.0
        zoomCenter: [0.768, 0.66],
        // GLB viewer camera orbit state
        orbitYaw: 0.72,
        orbitPitch: 0.24,
        orbitDist: 1.55,
        autoRotate: false,
        time: 0,
      };

      const gl = this.gl;
      this.progSprite = link(gl, FBO_VERT, SHIP_SPRITE_FRAG);
      this.progBlit = link(gl, SCREEN_VERT, SHIP_SPRITE_FRAG);
      this.progTensor = link(gl, FBO_VERT, TENSOR_FRAG);
      this.progKuw = link(gl, FBO_VERT, KUWAHARA_FRAG);
      this.progComp = link(gl, SCREEN_VERT, COMPOSITE_FRAG);
      this.progGlb = link(gl, GLB_VERT, GLB_FRAG);
      this.quadVao = gl.createVertexArray();

      this.shipRawFbo = makeFbo(gl, 1344, 756, true);
      this.tensorFbo = makeFbo(gl, 1344, 756, false);
      this.shipKuwFbo = makeFbo(gl, 1344, 756, false);
    }

    async init() {
      const specs = [
        ['l3Bg', '../assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp'],
        ['l3Water', '../exp_concept_proxy/assets/l3/l3_water_mask_3d.webp'],
        ['l3DockOcc', '../assets/scenes_e/bronze_land_cinema_exp/props/prop_l3_dock_occluder.webp'],
        ['l3OldShip', '../assets/scenes_e/bronze_land_cinema_exp/props/prop_l3_ship.webp'],
        ['l2Bg', './exp1_l2_to_l3/l2_full_s2.webp'],
        ['l2Water', '../exp_concept_proxy/assets/l2/l2_water_mask_3d.webp'],
        ['l2OldShip', '../assets/scenes_e/bronze_land/bronze_galley_8dir_4f.webp'],
        ['l3AtlasCol', './exp3_t7_ship/ship_l3_8dir_color.webp'],
        ['l3AtlasNorm', './exp3_t7_ship/ship_l3_8dir_normal.webp'],
        ['l3AtlasShad', './exp3_t7_ship/ship_l3_8dir_shadow.webp'],
        ['l2AtlasCol', './exp3_t7_ship/ship_l2_8dir_color.webp'],
        ['l2AtlasNorm', './exp3_t7_ship/ship_l2_8dir_normal.webp'],
        ['l2AtlasShad', './exp3_t7_ship/ship_l2_8dir_shadow.webp'],
        ['litDawn', './exp3_t7_ship/ship_lit_dawn.webp'],
        ['litDawnShad', './exp3_t7_ship/ship_lit_dawn_shadow.webp'],
        ['litDusk', './exp3_t7_ship/ship_lit_dusk.webp'],
        ['litDuskShad', './exp3_t7_ship/ship_lit_dusk_shadow.webp'],
        ['litNight', './exp3_t7_ship/ship_lit_night.webp'],
        ['litNightShad', './exp3_t7_ship/ship_lit_night_shadow.webp'],
      ];

      const [imgs, metrics, glbBuf] = await Promise.all([
        Promise.all(specs.map(([, url]) => loadImage(url))),
        fetch('./exp3_t7_ship/exp3_metrics.json').then((r) => r.json()),
        fetch('./exp3_t7_ship/hero_ship_lod.glb').then((r) => r.arrayBuffer()),
      ]);

      specs.forEach(([k], i) => {
        this.textures[k] = makeTex(this.gl, imgs[i], true);
      });
      this.metrics = metrics;
      await this._loadGlbBuffer(glbBuf);
      this.ready = true;
      this.render(0);
    }

    async _loadGlbBuffer(buf) {
      const gl = this.gl;
      const dv = new DataView(buf);
      const magic = dv.getUint32(0, true);
      if (magic !== 0x46546c67) throw new Error('Invalid GLB magic');
      const jsonLen = dv.getUint32(12, true);
      const jsonBytes = new Uint8Array(buf, 20, jsonLen);
      const gltf = JSON.parse(new TextDecoder().decode(jsonBytes));
      const binStart = 20 + jsonLen + 8;
      const binLen = dv.getUint32(20 + jsonLen, true);
      const binBuf = buf.slice(binStart, binStart + binLen);

      const getSlice = (bvIdx) => {
        const bv = gltf.bufferViews[bvIdx];
        const off = bv.byteOffset || 0;
        return new Uint8Array(binBuf, off, bv.byteLength);
      };

      const prim = gltf.meshes[0].primitives[0];
      const posAcc = gltf.accessors[prim.attributes.POSITION];
      const normAcc = gltf.accessors[prim.attributes.NORMAL];
      const uvAcc = gltf.accessors[prim.attributes.TEXCOORD_0];
      const idxAcc = gltf.accessors[prim.indices];

      this.glbVao = gl.createVertexArray();
      gl.bindVertexArray(this.glbVao);

      const bindAttr = (loc, acc, comps) => {
        const b = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        gl.bufferData(gl.ARRAY_BUFFER, getSlice(acc.bufferView), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, comps, acc.componentType, false, 0, 0);
      };
      bindAttr(0, posAcc, 3);
      bindAttr(1, normAcc, 3);
      bindAttr(2, uvAcc, 2);

      const ib = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, getSlice(idxAcc.bufferView), gl.STATIC_DRAW);
      this.glbIndexCount = idxAcc.count;
      this.glbIndexType = idxAcc.componentType;
      gl.bindVertexArray(null);

      // Decode embedded 1K JPEG textures (baseColor=index 1, metalRough=index 2)
      const mat = gltf.materials[0];
      const bcImgIdx = gltf.textures[mat.pbrMetallicRoughness.baseColorTexture.index].source;
      const mrImgIdx = gltf.textures[mat.pbrMetallicRoughness.metallicRoughnessTexture.index].source;

      const decodeImg = async (imgIdx) => {
        const imgDef = gltf.images[imgIdx];
        const blob = new Blob([getSlice(imgDef.bufferView)], { type: imgDef.mimeType || 'image/jpeg' });
        const url = URL.createObjectURL(blob);
        try {
          const im = await loadImage(url);
          return makeTex(gl, im, false);
        } finally {
          URL.revokeObjectURL(url);
        }
      };

      const [bcTex, mrTex] = await Promise.all([decodeImg(bcImgIdx), decodeImg(mrImgIdx)]);
      this.glbBaseTex = bcTex;
      this.glbMrTex = mrTex;
      this.glbReady = true;
    }

    setState(patch) {
      Object.assign(this.state, patch);
      this.render(this.state.time);
    }

    _runKuwaharaOnShipFbo(scissorRect) {
      const gl = this.gl;
      const w = 1344, h = 756;

      // Clear target FBOs cheaply first, then restrict tensor + Kuwahara strictly to ship bbox!
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shipKuwFbo.fb);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      if (scissorRect) {
        const pad = 14;
        const sx = Math.max(0, Math.floor(scissorRect[0] * w) - pad);
        const sy = Math.max(0, Math.floor(scissorRect[1] * h) - pad);
        const sw = Math.min(w - sx, Math.ceil(scissorRect[2] * w) + pad * 2);
        const sh = Math.min(h - sy, Math.ceil(scissorRect[3] * h) + pad * 2);
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(sx, sy, Math.max(1, sw), Math.max(1, sh));
      }

      // Pass 2: Structure Tensor -> tensorFbo
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.tensorFbo.fb);
      gl.viewport(0, 0, w, h);
      gl.useProgram(this.progTensor);
      gl.bindVertexArray(this.quadVao);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.shipRawFbo.tex);
      gl.uniform1i(gl.getUniformLocation(this.progTensor, 'uShipFbo'), 0);
      gl.uniform2f(gl.getUniformLocation(this.progTensor, 'uTexel'), 1.0 / w, 1.0 / h);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // Pass 3: Anisotropic Kuwahara -> shipKuwFbo
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shipKuwFbo.fb);
      gl.viewport(0, 0, w, h);
      gl.useProgram(this.progKuw);
      gl.bindVertexArray(this.quadVao);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.shipRawFbo.tex);
      gl.uniform1i(gl.getUniformLocation(this.progKuw, 'uShipFbo'), 0);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.tensorFbo.tex);
      gl.uniform1i(gl.getUniformLocation(this.progKuw, 'uTensorFbo'), 1);
      gl.uniform2f(gl.getUniformLocation(this.progKuw, 'uTexel'), 1.0 / w, 1.0 / h);
      gl.uniform1f(gl.getUniformLocation(this.progKuw, 'uRadius'), this.state.kuwRadius);
      gl.uniform1f(gl.getUniformLocation(this.progKuw, 'uMixWeight'), this.state.kuwMix);
      gl.uniform1f(gl.getUniformLocation(this.progKuw, 'uStyleWarmth'), 1.0);
      gl.uniform1f(gl.getUniformLocation(this.progKuw, 'uTimeMood'), this.state.timeMood);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      if (scissorRect) gl.disable(gl.SCISSOR_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }

    _renderGlbMode(tSec) {
      if (!this.glbReady) return;
      const gl = this.gl;
      const w = 1344, h = 756;

      // Render 3D LOD GLB into shipRawFbo (transparent RGBA + depth) so Kuwahara works live on 3D too!
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shipRawFbo.fb);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);

      const yaw = this.state.orbitYaw + (this.state.autoRotate ? tSec * 0.45 : 0.0);
      const pitch = Math.max(-0.15, Math.min(1.25, this.state.orbitPitch));
      const dist = Math.max(0.75, Math.min(3.0, this.state.orbitDist));
      const target = [0.0, 0.27, 0.0];
      const eye = [
        target[0] + dist * Math.cos(pitch) * Math.sin(yaw),
        target[1] + dist * Math.sin(pitch),
        target[2] + dist * Math.cos(pitch) * Math.cos(yaw),
      ];

      const proj = mat4Perspective((36.0 * Math.PI) / 180.0, w / h, 0.05, 20.0);
      const view = mat4LookAt(eye, target, [0, 1, 0]);
      const mvp = mat4Mul(proj, view);
      const ident4 = new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]);
      const ident3 = new Float32Array([1,0,0, 0,1,0, 0,0,1]);

      gl.useProgram(this.progGlb);
      gl.bindVertexArray(this.glbVao);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progGlb, 'uMvp'), false, mvp);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.progGlb, 'uModel'), false, ident4);
      gl.uniformMatrix3fv(gl.getUniformLocation(this.progGlb, 'uNormalMat'), false, ident3);
      gl.uniform3f(gl.getUniformLocation(this.progGlb, 'uCamPos'), eye[0], eye[1], eye[2]);
      gl.uniform1f(gl.getUniformLocation(this.progGlb, 'uTimeMood'), this.state.timeMood);
      gl.uniform1f(gl.getUniformLocation(this.progGlb, 'uTime'), tSec);

      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.glbBaseTex);
      gl.uniform1i(gl.getUniformLocation(this.progGlb, 'uBaseColor'), 0);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.glbMrTex);
      gl.uniform1i(gl.getUniformLocation(this.progGlb, 'uMetalRough'), 1);

      gl.drawElements(gl.TRIANGLES, this.glbIndexCount, this.glbIndexType, 0);
      gl.disable(gl.DEPTH_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);

      // Run optional Kuwahara over the live 3D GLB FBO only when enabled!
      if (this.state.kuwMix > 0.02) {
        this._runKuwaharaOnShipFbo([0.15, 0.05, 0.70, 0.90]);
      }

      // Blit onto clean studio backdrop on main canvas
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      const bgColors = [
        [0.14, 0.22, 0.34], // dawn
        [0.18, 0.14, 0.11], // dusk
        [0.04, 0.06, 0.13], // night
      ];
      const bc = bgColors[Math.round(this.state.timeMood)] || bgColors[1];
      gl.clearColor(bc[0], bc[1], bc[2], 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

      gl.useProgram(this.progBlit);
      gl.bindVertexArray(this.quadVao);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.state.kuwMix > 0.02 ? this.shipKuwFbo.tex : this.shipRawFbo.tex);
      gl.uniform1i(gl.getUniformLocation(this.progBlit, 'uShipTex'), 0);
      // GLB projection puts +Y at FBO top (t=1), SCREEN_VERT puts screen top at vUv.y=0 -> flip V
      gl.uniform4f(gl.getUniformLocation(this.progBlit, 'uAtlasRect'), 0.0, 1.0, 1.0, -1.0);
      gl.uniform4f(gl.getUniformLocation(this.progBlit, 'uDestRect'), 0.0, 0.0, 1.0, 1.0);
      gl.uniform1f(gl.getUniformLocation(this.progBlit, 'uFlipX'), 0.0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disable(gl.BLEND);
    }

    render(tSec) {
      if (!this.ready) return;
      this.state.time = tSec;
      if (this.state.subMode === 'glb_viewer') {
        this._renderGlbMode(tSec);
        return;
      }

      const gl = this.gl;
      const W = 1344, H = 756;
      const isL2 = this.state.subMode === 'l2_fusion';
      const hIdx = ((this.state.headingIdx % 8) + 8) % 8;
      const col = hIdx % 4;
      const row = Math.floor(hIdx / 4);

      // Determine source ship texture & atlas rect
      let shipTex, shadowTex, atlasRect, destRect, waterlineV, old2dTex, old2dDest, old2dAtlas, hasDockOcc;
      if (isL2) {
        shipTex = this.textures.l2AtlasCol;
        shadowTex = this.textures.l2AtlasShad;
        atlasRect = [col * 0.25, row * 0.5, 0.25, 0.5];
        // Placed prominently in foreground L2 river channel (u=0.415, v=0.815)
        const sw = (384 * 0.44) / W;
        const sh = (384 * 0.44) / H;
        const cx = 0.405, cy = 0.800;
        destRect = [cx - sw * 0.5, cy - sh * 0.63, sw, sh];
        waterlineV = cy + sh * 0.06;

        old2dTex = this.textures.l2OldShip;
        // Old L2 sprite: 8 rows (directions) x 4 cols (frames)
        const oldRow = hIdx;
        old2dAtlas = [0.0, oldRow / 8.0, 0.25, 1.0 / 8.0];
        const osw = (128 * 1.18) / W;
        const osh = (128 * 1.18) / H;
        old2dDest = [cx - osw * 0.5, cy - osh * 0.72, osw, osh];
        hasDockOcc = 0.0;
      } else {
        // L3 Harbor Fusion
        const useDedicated = this.state.useCycles3Time && hIdx === 1;
        if (useDedicated) {
          if (this.state.timeMood < 0.5) {
            shipTex = this.textures.litDawn;
            shadowTex = this.textures.litDawnShad;
          } else if (this.state.timeMood < 1.5) {
            shipTex = this.textures.litDusk;
            shadowTex = this.textures.litDuskShad;
          } else {
            shipTex = this.textures.litNight;
            shadowTex = this.textures.litNightShad;
          }
          atlasRect = [0.0, 0.0, 1.0, 1.0];
        } else {
          shipTex = this.textures.l3AtlasCol;
          shadowTex = this.textures.l3AtlasShad;
          atlasRect = [col * 0.25, row * 0.5, 0.25, 0.5];
        }
        // Subtle gentle harbor bobbing
        const bobV = Math.sin(tSec * 1.35) * (2.2 / H);
        const sw = (512 * 1.06) / W;
        const sh = (512 * 1.06) / H;
        const cx = 0.780, cy = 0.796 + bobV;
        destRect = [cx - sw * 0.5, cy - sh * 0.6512, sw, sh];
        waterlineV = cy + sh * 0.055;

        // Exact L3 old 2D ship placement from props_meta.json ([834, 155, 413, 507])
        old2dTex = this.textures.l3OldShip;
        old2dAtlas = [0.0, 0.0, 1.0, 1.0];
        old2dDest = [834 / W, 155 / H + bobV, 413 / W, 507 / H];
        hasDockOcc = 1.0;
      }

      // Pass 1: Draw ONLY the 3D ship sprite into shipRawFbo (transparent outside hull!)
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shipRawFbo.fb);
      gl.viewport(0, 0, W, H);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(this.progSprite);
      gl.bindVertexArray(this.quadVao);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, shipTex);
      gl.uniform1i(gl.getUniformLocation(this.progSprite, 'uShipTex'), 0);
      gl.uniform4fv(gl.getUniformLocation(this.progSprite, 'uAtlasRect'), atlasRect);
      gl.uniform4fv(gl.getUniformLocation(this.progSprite, 'uDestRect'), destRect);
      gl.uniform1f(gl.getUniformLocation(this.progSprite, 'uFlipX'), 0.0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);

      // Passes 2 & 3: Structure Tensor + 8-Sector Anisotropic Kuwahara strictly on Ship FBO bbox!
      if (this.state.compareMode !== 1 && this.state.compareMode !== 2) {
        this._runKuwaharaOnShipFbo(destRect);
      }

      // Pass 4: Composite UNTOUCHED sharp background + water reflection + shadow + filtered ship + dock occluder!
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.useProgram(this.progComp);
      gl.bindVertexArray(this.quadVao);

      const bindList = [
        [isL2 ? this.textures.l2Bg : this.textures.l3Bg, 'uBgTex'],
        [isL2 ? this.textures.l2Water : this.textures.l3Water, 'uWaterMask'],
        [this.textures.l3DockOcc, 'uDockOccTex'],
        [old2dTex, 'uOld2dTex'],
        [this.shipRawFbo.tex, 'uShipRawFbo'],
        [this.shipKuwFbo.tex, 'uShipKuwFbo'],
        [shadowTex, 'uShadowTex'],
      ];
      bindList.forEach(([tex, uni], unit) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.uniform1i(gl.getUniformLocation(this.progComp, uni), unit);
      });

      gl.uniform1i(gl.getUniformLocation(this.progComp, 'uSceneType'), isL2 ? 1 : 0);
      gl.uniform1i(gl.getUniformLocation(this.progComp, 'uCompareMode'), this.state.compareMode);
      gl.uniform1f(gl.getUniformLocation(this.progComp, 'uSplitPos'), this.state.splitPos);
      gl.uniform1f(gl.getUniformLocation(this.progComp, 'uTime'), tSec);
      gl.uniform1f(gl.getUniformLocation(this.progComp, 'uTimeMood'), this.state.timeMood);
      gl.uniform2f(gl.getUniformLocation(this.progComp, 'uZoomCenter'), this.state.zoomCenter[0], this.state.zoomCenter[1]);
      gl.uniform1f(gl.getUniformLocation(this.progComp, 'uZoomFactor'), this.state.zoomFactor);

      gl.uniform4fv(gl.getUniformLocation(this.progComp, 'uShipDestRect'), destRect);
      gl.uniform4fv(gl.getUniformLocation(this.progComp, 'uShadowAtlasRect'), atlasRect);
      gl.uniform4fv(gl.getUniformLocation(this.progComp, 'uOld2dDestRect'), old2dDest);
      gl.uniform4fv(gl.getUniformLocation(this.progComp, 'uOld2dAtlasRect'), old2dAtlas);
      gl.uniform4f(gl.getUniformLocation(this.progComp, 'uDockOccRect'), 810 / W, 520 / H, 200 / W, 160 / H);
      gl.uniform1f(gl.getUniformLocation(this.progComp, 'uWaterlineV'), waterlineV);
      gl.uniform1f(gl.getUniformLocation(this.progComp, 'uHasDockOcc'), hasDockOcc);

      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
  }

  global.T7ShipLab = T7ShipLab;
})(window);
