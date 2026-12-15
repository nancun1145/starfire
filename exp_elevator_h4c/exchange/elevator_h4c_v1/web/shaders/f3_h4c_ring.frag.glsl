#version 300 es
precision highp float;

// Starfire Experiment H4c — F1 + F3 Brushstroke Fragment Shader with Gated Local Coupling-Ring Structural Layer
// Strict Invariance Contract:
//   - When uRingStructActive < 0.5 (all non-ring meshes OR ring when B is OFF),
//     executes the EXACT H4 f3_elevator_brushstroke.frag.glsl math bit-identically (MAE = 0.0, max_abs = 0).
//   - When uRingStructActive > 0.5 (coupling_ring ONLY, B ON), samples ONE single shared 1024x1024
//     8-band local object-space structural map in (vObjPos, normalize(vObjNorm)):
//       * Preserves original albedo hue (ZERO warm shift / ZERO Tier C paint)
//       * AO modulates ambient/indirect terms FIRST to avoid double-darkening real-time sun shadows
//       * Emissive guide beacons (mat_beacon) are strictly excluded (0 px modified)
//       * Completely independent of world Y translation, instance count (ring_0 / ring_1 / ...), and camera

in vec3 vWorldPos;
in vec3 vWorldNorm;
in vec3 vWorldTan;
in float vTanSign;
in vec3 vObjPos;
in vec3 vObjNorm;
in vec2 vUv;
in vec4 vCol;
in float vPartId;
in vec4 vShadowCoord;

out vec4 fragColor;

uniform sampler2D uBaseColor;
uniform sampler2D uMetalRough;
uniform sampler2D uNormalMap;
uniform sampler2D uEmissive;
uniform sampler2D uCheckerTex;
uniform sampler2D uShadowMap;
uniform sampler2D uBrushTex;
uniform sampler2D uRingStructMap;

uniform float uHasEmissive;
uniform float uHasShadowMap;
uniform float uNormalStrength;
uniform float uExposure;
uniform float uObjectAlpha;
uniform vec4 uBaseColorFactor;
uniform float uMetallicFactor;
uniform float uRoughnessFactor;
uniform vec3 uEmissiveFactor;
uniform int uDiagMode;        // 0=normal, 1..6=H4 diags, 7=H4c part/protection mask
uniform int uPartGroup;
uniform float uPartHighlight;

uniform float uStrokeStrength;
uniform float uStrokeScale;
uniform int uF3Mode;          // 0=object_space_normal, 1=isolated_stroke_debug, 2=screen_locked_counterexample
uniform float uCloseupAutoFade;
uniform vec2 uViewportSize;

// H4c Coupling-Ring Local Structural Layer Uniforms (independent of instance count & camera)
uniform float uRingStructActive;   // 1.0 ONLY for formal coupling_ring when B is ON; 0.0 otherwise
uniform float uRingStructStrength; // 1.0 = standard B; 0.55 = optional B_soft; 0.0 = A
uniform float uRingStructFailMode; // 0.0 = clean single-piece B; 1.0 = deliberate climber-shadow Fail CE

uniform vec3 uCamPos;
uniform vec3 uSunDir;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uPlanetShineDir;
uniform vec3 uPlanetShineColor;
uniform float uPlanetShineIntensity;
uniform vec3 uAmbientSpaceRgb;

float srgbToLinCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.04045) ? (c / 12.92) : pow((c + 0.055) / 1.055, 2.4);
}
vec3 srgbToLin(vec3 c) { return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b)); }
float linToSrgbCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.0031308) ? (12.92 * c) : (1.055 * pow(c, 1.0 / 2.4) - 0.055);
}
vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }
vec3 aces(vec3 x) {
  x = max(x, vec3(0.0));
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

float sampleShadow(vec4 sc, float ndl) {
  if (uHasShadowMap < 0.5 || ndl <= 0.0) return 1.0;
  vec3 proj = sc.xyz / max(sc.w, 1e-5) * 0.5 + 0.5;
  if (proj.x < 0.002 || proj.x > 0.998 || proj.y < 0.002 || proj.y > 0.998 || proj.z > 0.999) return 1.0;
  float bias = max(0.0024, 0.0068 * (1.0 - ndl));
  vec2 texel = vec2(1.0 / 2048.0);
  float lit = 0.0;
  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      float d = texture(uShadowMap, proj.xy + vec2(float(dx), float(dy)) * texel).r;
      lit += (proj.z - bias <= d) ? 1.0 : 0.0;
    }
  }
  return lit / 9.0;
}

vec3 strokeTangentGrad(vec3 N, vec3 dp1, vec3 dp2, vec2 uv, vec2 ridge) {
  vec2 duv1 = dFdx(uv);
  vec2 duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, N);
  vec3 dp1perp = cross(N, dp1);
  vec3 T = dp2perp * duv1.x + dp1perp * duv2.x;
  vec3 B = dp2perp * duv1.y + dp1perp * duv2.y;
  float t2 = dot(T, T);
  float b2 = dot(B, B);
  vec3 Tn = (t2 > 1e-10) ? (T * inversesqrt(t2)) : vec3(0.0);
  vec3 Bn = (b2 > 1e-10) ? (B * inversesqrt(b2)) : vec3(0.0);
  return Tn * ridge.x + Bn * ridge.y;
}

vec3 evalPainterlySpec(vec3 N, vec3 V, vec3 L, float ndlRaw, float effRough, float specGain, vec3 specColor) {
  float specGate = smoothstep(0.03, 0.24, ndlRaw);
  if (specGate <= 0.0001) return vec3(0.0);
  vec3 vl = V + L;
  vec3 H = (dot(vl, vl) > 1e-8) ? normalize(vl) : N;
  float ndh = max(dot(N, H), 0.0);
  float ndv = max(dot(N, V), 0.001);
  float vdh = max(dot(V, H), 0.0);
  float a = effRough * effRough;
  float a2 = a * a;
  float denom = ndh * ndh * (a2 - 1.0) + 1.0;
  float D = a2 / max(3.14159265 * denom * denom, 1e-4);
  float G = 1.0 / max(4.0 * max(ndlRaw, 0.14) * max(ndv, 0.18), 0.28);
  float omv = clamp(1.0 - vdh, 0.0, 1.0);
  float omv2 = omv * omv;
  float fresnelTerm = omv2 * omv2 * omv;
  vec3 fMax = clamp(specColor * 1.9 + vec3(0.14), 0.0, 0.72);
  vec3 F = specColor + (fMax - specColor) * (fresnelTerm * 0.36);
  float lobe = min(D * G, 2.8);
  return F * (lobe * specGain * specGate * max(ndlRaw, 0.0));
}

// Exact shared 8-band local object-space parameterization for coupling_ring.glb
// Matches tools/bake_coupling_ring_h4c.py identically; completely independent of world Y, instance count, and camera!
vec2 evalRingStructUv(vec3 p, vec3 no) {
  float ax = abs(p.x);
  float az = abs(p.z);
  float octApo = max(max(ax, az), (ax + az) * 0.7071067811865476);
  bool isSaddle = (ax >= 4.70) && (ax <= 6.26) && (az <= 1.07) && (abs(p.y) <= 2.60);

  if (isSaddle) {
    float halfBase = (p.x >= 0.0) ? 0.0 : 0.5;
    float tx = clamp((ax - 4.74) / (6.26 - 4.74), 0.0, 1.0);
    float ty = clamp((p.y + 2.58) / 5.16, 0.0, 1.0);
    float tz = clamp((p.z + 1.07) / 2.14, 0.0, 1.0);
    vec3 an = abs(no);
    float sub = 3.0;
    float ul = tz;
    float vl = ty;
    if (an.y >= an.x && an.y >= an.z) {
      sub = 0.0;
      ul = tx;
      vl = (no.y >= 0.0) ? (0.04 + 0.42 * tz) : (0.54 + 0.42 * tz);
    } else if (an.z >= an.x) {
      sub = (no.z >= 0.0) ? 1.0 : 2.0;
      ul = tx;
      vl = ty;
    }
    float u = halfBase + (sub + 0.08 + 0.84 * ul) * 0.125;
    float vInStrip = (10.5 / 128.0) + (1.0 - 21.0 / 128.0) * clamp(vl, 0.0, 1.0);
    return vec2(u, (7.0 + vInStrip) * 0.125);
  }

  float band = 3.0;
  if (octApo < 6.56 && abs(p.y) < 2.96) {
    band = 2.0;
  } else if (no.y >= 0.42) {
    band = (p.y > 0.60) ? 0.0 : 4.0;
  } else if (no.y <= -0.42) {
    band = (p.y < -0.60) ? 1.0 : 5.0;
  } else if (octApo < 9.0) {
    band = 2.0;
  } else {
    float rXz = max(length(p.xz), 1e-6);
    float radDot = dot(no.xz, p.xz) / rXz;
    band = (radDot >= 0.15) ? 3.0 : 6.0;
  }

  float u = fract(atan(p.z, p.x) / 6.28318530718 + 0.5);
  float vl = 0.5;
  if (band < 1.5) {
    vl = clamp((octApo - 6.15) / (12.45 - 6.15), 0.0, 1.0);
  } else if (band > 3.5 && band < 5.5) {
    vl = clamp((octApo - 11.90) / (12.45 - 11.90), 0.0, 1.0);
  } else {
    vl = clamp((p.y + 3.45) / 6.90, 0.0, 1.0);
  }
  float vInStrip = (10.5 / 128.0) + (1.0 - 21.0 / 128.0) * vl;
  return vec2(u, (band + vInStrip) * 0.125);
}

void main() {
  if (uObjectAlpha <= 0.002) discard;

  if (uDiagMode == 6) {
    fragColor = (uPartHighlight > 0.5) ? vec4(1.0, 0.0, 1.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }

  // DiagMode 7: H4c Exact Mutually Exclusive Part & Protection Mask
  if (uDiagMode == 7) {
    if (uPartGroup == 3) {
      if (uHasEmissive > 0.5) {
        fragColor = vec4(1.0, 31.0 / 255.0, 217.0 / 255.0, 1.0);
        return;
      }
      vec3 mrDiag = texture(uMetalRough, vUv).rgb;
      float mDiag = clamp(mrDiag.b * uMetallicFactor, 0.0, 1.0);
      if (mDiag > 0.45) {
        fragColor = vec4(51.0 / 255.0, 230.0 / 255.0, 89.0 / 255.0, 1.0);
      } else {
        fragColor = vec4(26.0 / 255.0, 217.0 / 255.0, 242.0 / 255.0, 1.0);
      }
      return;
    }
    if (uPartGroup >= 4 && uPartGroup <= 6) {
      fragColor = vec4(1.0, 173.0 / 255.0, 26.0 / 255.0, 1.0);
      return;
    }
    if (uPartGroup == 1) {
      fragColor = vec4(130.0 / 255.0, 115.0 / 255.0, 1.0, 1.0);
      return;
    }
    if (uPartGroup == 2) {
      fragColor = vec4(180.0 / 255.0, 195.0 / 255.0, 210.0 / 255.0, 1.0);
      return;
    }
    fragColor = vec4(40.0 / 255.0, 48.0 / 255.0, 60.0 / 255.0, 1.0);
    return;
  }

  vec3 dp1 = dFdx(vWorldPos);
  vec3 dp2 = dFdy(vWorldPos);

  vec3 Ng = normalize(vWorldNorm);
  if (!gl_FrontFacing) Ng = -Ng;

  float effNormalStr = (uDiagMode == 3 || uDiagMode == 4) ? 0.0 : uNormalStrength;
  vec3 baseN = Ng;
  if (effNormalStr > 0.001) {
    vec3 T = vWorldTan - Ng * dot(Ng, vWorldTan);
    float tl = length(T);
    if (tl > 1e-5) {
      T /= tl;
      vec3 B = cross(Ng, T) * (abs(vTanSign) > 0.5 ? sign(vTanSign) : 1.0);
      vec3 mapN = texture(uNormalMap, vUv).xyz * 2.0 - 1.0;
      mapN.xy *= effNormalStr;
      mapN.z = max(mapN.z, 0.08);
      baseN = normalize(T * mapN.x + B * mapN.y + Ng * mapN.z);
    }
  }

  float camDist = length(uCamPos - vWorldPos);
  float autoDistCurve = mix(0.22, 1.0, 1.0 - smoothstep(55.0, 90.0, camDist))
                      * mix(1.0, 0.55, smoothstep(90.0, 220.0, camDist));
  float distFade = mix(1.0, autoDistCurve, clamp(uCloseupAutoFade, 0.0, 1.0));

  vec4 brush;
  float mipFade;
  vec3 worldRidge = vec3(0.0);

  if (uF3Mode == 2) {
    vec2 vpNorm = max(uViewportSize, vec2(1.0)) / vec2(1280.0, 720.0);
    vec2 uvScr = gl_FragCoord.xy / (vec2(96.0, 56.0) * vpNorm);
    brush = texture(uBrushTex, uvScr);
    mipFade = 1.0;
    distFade = 1.0;
    worldRidge = strokeTangentGrad(baseN, dp1, dp2, uvScr, (brush.gb - 0.5) * 2.0);
  } else {
    float onLen = length(vObjNorm);
    vec3 No = (onLen > 1e-6) ? (vObjNorm / onLen) : vec3(0.0, 1.0, 0.0);
    vec3 w = pow(abs(No) + vec3(1e-4), vec3(4.0));
    w /= (w.x + w.y + w.z);

    float sc = uStrokeScale;
    vec2 uvZ = vec2(vObjPos.x, vObjPos.y) * sc;
    vec2 uvX = vec2(vObjPos.z, vObjPos.y) * sc;
    vec2 uvY = vec2(vObjPos.z, vObjPos.x) * sc;

    float fw = length(fwidth(uvX)) * w.x + length(fwidth(uvY)) * w.y + length(fwidth(uvZ)) * w.z;
    mipFade = 1.0 - smoothstep(0.14, 0.44, fw);

    vec4 bZ = texture(uBrushTex, uvZ);
    vec4 bX = texture(uBrushTex, uvX);
    vec4 bY = texture(uBrushTex, uvY);
    brush = bX * w.x + bY * w.y + bZ * w.z;
    worldRidge = strokeTangentGrad(baseN, dp1, dp2, uvX, (bX.gb - 0.5) * 2.0) * w.x
               + strokeTangentGrad(baseN, dp1, dp2, uvY, (bY.gb - 0.5) * 2.0) * w.y
               + strokeTangentGrad(baseN, dp1, dp2, uvZ, (bZ.gb - 0.5) * 2.0) * w.z;
  }

  if (uF3Mode == 1) {
    float dbgGain = 1.75 * mipFade * distFade * uStrokeStrength;
    float sR = clamp(0.5 + (brush.r - 0.5) * dbgGain, 0.0, 1.0);
    float sG = clamp(0.5 + (brush.g - 0.5) * dbgGain, 0.0, 1.0);
    float sB = clamp(0.5 + (brush.a - 0.5) * dbgGain, 0.0, 1.0);
    fragColor = vec4(vec3(sR, sG, sB) * uObjectAlpha, uObjectAlpha);
    return;
  }

  vec3 albedo;
  float ao = 1.0;
  float rough = 0.68;
  float metal = 0.08;
  vec3 emissive = vec3(0.0);

  if (uDiagMode == 4) {
    albedo = vec3(0.50, 0.48, 0.45);
    rough = 0.72;
    metal = 0.04;
  } else if (uDiagMode == 5 && uPartHighlight > 0.5) {
    albedo = vec3(0.82, 0.07, 0.07);
    rough = 0.55;
    metal = 0.05;
    emissive = vec3(0.18, 0.02, 0.02);
  } else {
    vec3 rawBc = (uDiagMode == 1) ? texture(uCheckerTex, vUv).rgb : texture(uBaseColor, vUv).rgb;
    vec3 bcMul = (uDiagMode == 1) ? vec3(1.0) : (uBaseColorFactor.rgb * vCol.rgb);
    albedo = srgbToLin(rawBc) * bcMul;
    vec3 mr = texture(uMetalRough, vUv).rgb;
    ao = clamp(mr.r, 0.22, 1.0);
    rough = clamp(mr.g * uRoughnessFactor, 0.14, 0.96);
    metal = clamp(mr.b * uMetallicFactor, 0.0, 1.0);
    if (uDiagMode == 2) {
      float tmp = metal;
      metal = clamp(rough, 0.0, 1.0);
      rough = clamp(tmp, 0.14, 0.96);
    }
    if (uHasEmissive > 0.5 && uDiagMode != 1) {
      emissive = srgbToLin(texture(uEmissive, vUv).rgb) * uEmissiveFactor * 1.35;
    }
  }

  float maxC = max(albedo.r, max(albedo.g, albedo.b));
  float minC = min(albedo.r, min(albedo.g, albedo.b));
  float chroma = (maxC - minC) / max(maxC, 1e-4);
  float ochreMask = clamp(smoothstep(0.42, 0.72, chroma) * smoothstep(0.18, 0.42, albedo.r) * (1.0 - smoothstep(0.14, 0.30, albedo.b)), 0.0, 1.0);
  float graphiteMask = clamp(smoothstep(0.36, 0.70, metal) * (1.0 - ochreMask * 0.92), 0.0, 1.0);
  float ceramicMask = clamp(1.0 - graphiteMask - ochreMask, 0.0, 1.0);

  float selectiveF3 = (uDiagMode == 1 || uDiagMode == 4 || (uDiagMode == 5 && uPartHighlight > 0.5))
    ? 0.0
    : (ceramicMask * 1.00 + ochreMask * 0.92 + graphiteMask * 0.45) * (1.0 - step(0.15, length(emissive)));
  float effStroke = uStrokeStrength * mipFade * distFade * selectiveF3;

  vec3 N = normalize(baseN - worldRidge * (0.24 * effStroke));

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  float ndlRaw = dot(N, L);
  float shad = sampleShadow(vShadowCoord, max(ndlRaw, 0.0));
  float ndlEff = mix(min(ndlRaw, -0.08), ndlRaw, shad);
  float tMid = smoothstep(-0.08, 0.34, ndlEff);
  float tHigh = smoothstep(0.48, 0.88, ndlEff);
  float groupedDiff = mix(0.0, 0.50, tMid) + 0.38 * tHigh;
  float contLambert = max(ndlRaw, 0.0) * shad * 0.88;
  float diffPlane = mix(contLambert, groupedDiff, 0.78);

  float strokeVal = (brush.r - 0.5) * 2.0;
  float pigMod = 1.0 + strokeVal * 0.28 * effStroke * mix(0.80, 1.18, tMid);
  vec3 pigTint = vec3(1.0) + (brush.a - 0.5) * vec3(0.11, 0.03, -0.09) * effStroke;
  vec3 paintedAlbedo = max(albedo * pigMod * pigTint, vec3(0.0));

  float crevice = clamp(1.0 - ao, 0.0, 0.78);
  vec3 umberGlaze = mix(vec3(1.0), vec3(0.38, 0.31, 0.24), crevice * 1.20);

  vec3 pDir = normalize(uPlanetShineDir);
  float planetBounce = clamp(dot(N, pDir) * 0.5 + 0.5, 0.0, 1.0);
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y * 0.35 + 0.42, -L.z));
  float shadowRelief = mix(0.74, 1.24, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.74, 0.86, 1.08), shadowMask * 0.64);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.06, 1.01, 0.91), tMid * 0.56);
  float termTurn = exp(-pow((ndlEff - 0.07) * 4.6, 2.0)) * (ceramicMask + ochreMask * 0.5);
  vec3 termWarmth = mix(vec3(1.0), vec3(1.06, 0.94, 0.80), termTurn * 0.54);

  float effRough = ceramicMask * clamp(max(rough, 0.78), 0.78, 0.96)
                 + graphiteMask * clamp(rough * 0.86, 0.34, 0.60)
                 + ochreMask * clamp(rough * 0.78, 0.30, 0.54);
  float specGain = ceramicMask * 0.055 + graphiteMask * 0.52 + ochreMask * 0.62;
  vec3 specColor = ceramicMask * vec3(0.030)
                 + graphiteMask * mix(vec3(0.16, 0.20, 0.25), paintedAlbedo * 1.42, 0.56)
                 + ochreMask * mix(paintedAlbedo * 1.15, vec3(1.0, 0.82, 0.46), 0.42);
  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor) * shad;

  float cavityAo = ao * mix(1.0, ao, graphiteMask * 0.65);
  vec3 ambLight = (uAmbientSpaceRgb * 1.32 + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.56)) * cavityAo;
  vec3 planetFill = paintedAlbedo * (1.0 - metal * 0.42) * uPlanetShineColor * (pow(planetBounce, 1.15) * uPlanetShineIntensity * 0.34 * shadowMask * cavityAo);
  vec3 metalShadowFill = uPlanetShineColor * vec3(0.14, 0.16, 0.20) * graphiteMask * (0.16 + 0.58 * planetBounce) * uPlanetShineIntensity * shadowMask * (ao * ao);
  vec3 bevelAmbientLift = vec3(0.0);

  // =========================================================================
  // H4c Coupling-Ring Single-Piece Local Structural Layer (Tier B ONLY)
  // ZERO execution when uRingStructActive < 0.5 -> bit-identical H4 A!
  // =========================================================================
  if (uRingStructActive > 0.5 && uDiagMode == 0 && uHasEmissive < 0.5 && length(emissive) < 0.05) {
    float onLen = length(vObjNorm);
    vec3 No = (onLen > 1e-6) ? (vObjNorm / onLen) : vec3(0.0, 1.0, 0.0);
    vec2 ringUv = evalRingStructUv(vObjPos, No);
    float worldFp = max(length(dp1), length(dp2));
    float ringLod = clamp(log2(max(worldFp / 0.085, 1.0)), 0.0, 2.2);
    vec4 rStruct = textureLod(uRingStructMap, ringUv, ringLod);

    if (rStruct.a > 0.05) {
      float bs = clamp(uRingStructStrength, 0.0, 1.5);
      float bakedAO = clamp(rStruct.r, 0.0, 1.0);
      float bakedBevel = clamp(rStruct.g, 0.0, 1.0);
      float bakedCrease = clamp(rStruct.b, 0.0, 1.0);

      // 1) Local geometric AO prioritizes AMBIENT / INDIRECT lighting first!
      //    Floor kept legible (>= 0.36 on graphite, >= 0.42 on ceramic) so inner octagonal bore wall,
      //    mid-bore recess, and saddles read as solid 3D machined metal — NEVER crushed to pure black!
      float aoFloor = mix(0.36, 0.42, ceramicMask);
      float aoCurve = mix(aoFloor, 1.0, pow(bakedAO, 1.25));
      float aoInd = mix(1.0, aoCurve, clamp(bs, 0.0, 1.0));
      ambLight *= aoInd;
      planetFill *= mix(1.0, aoCurve * 0.90 + 0.10, clamp(bs, 0.0, 1.0));
      metalShadowFill *= mix(1.0, aoCurve * 0.86 + 0.14, clamp(bs, 0.0, 1.0));

      // 2) Concave groove / armor-step / mid-bore recess crease (neutral achromatic — preserves original hue;
      //    direct sun contribution strictly gated by real-time `shad` to avoid double-darkening real shadows!)
      float grooveW = clamp(bakedCrease * bs, 0.0, 1.0);
      float grooveInd = mix(1.0, mix(0.42, 0.48, ceramicMask), grooveW);
      ambLight *= grooveInd;
      planetFill *= grooveInd;
      metalShadowFill *= grooveInd;
      float directGrooveMul = mix(1.0, mix(0.64, 0.66, ceramicMask), grooveW * mix(0.12, 1.0, shad));
      diffPlane *= directGrooveMul;

      // 3) Convex bevel / chamfer edge turn (live sun & view reactive — zero baked specular!)
      //    Clarifies outer octagonal deck bevels, proud armor block edges, inner bore lip, mid-bore step, and saddle flanges!
      float bevelW = clamp(bakedBevel * bs, 0.0, 1.0);
      float liveBevelLit = smoothstep(-0.12, 0.60, ndlEff);
      float liveGrazing = pow(1.0 - max(dot(N, V), 0.0), 1.9);
      float curRough = clamp(effRough - bevelW * (0.12 * ceramicMask + 0.15 * graphiteMask), 0.18, 0.96);
      float curSpecGain = specGain + bevelW * (0.14 * ceramicMask + 0.34 * graphiteMask);
      sunSpec = evalPainterlySpec(N, V, L, ndlRaw, curRough, curSpecGain, specColor) * shad;
      float bevelTone = 1.0 + bevelW * (0.24 * liveBevelLit + 0.12 * liveGrazing * (0.35 + 0.65 * liveBevelLit));
      litGlaze *= vec3(bevelTone);
      // Cool planet-bounce edge catch on shadowed inner bore lip / mid-bore step / saddle flanges so solid wall depth reads clearly!
      vec3 edgeCatchCol = mix(uPlanetShineColor * vec3(0.28, 0.34, 0.42), paintedAlbedo * 0.16, ceramicMask);
      bevelAmbientLift = edgeCatchCol * (bevelW * (0.38 + 0.62 * liveGrazing) * (0.50 + 0.50 * planetBounce) * mix(0.55, 1.0, aoInd));

      // Deliberate Failure Counterexample ONLY: wrongly apply frozen climber shadow directly to lit diffuse!
      if (uRingStructFailMode > 0.5) {
        float failShadow = clamp(bakedAO, 0.05, 1.0);
        diffPlane *= mix(0.18, 1.0, smoothstep(0.18, 0.78, failShadow));
        ambLight *= mix(0.20, 1.0, failShadow);
        planetFill *= mix(0.20, 1.0, failShadow);
        metalShadowFill *= mix(0.20, 1.0, failShadow);
      }
    }
  }

  vec3 col = paintedAlbedo * umberGlaze * (1.0 - metal * 0.54) * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + planetFill
           + metalShadowFill
           + bevelAmbientLift
           + (paintedAlbedo * umberGlaze * (1.0 - metal * 0.72) * diffPlane * litGlaze * termWarmth + sunSpec) * uSunColor * uSunIntensity
           + emissive;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
