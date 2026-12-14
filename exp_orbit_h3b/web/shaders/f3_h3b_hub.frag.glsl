#version 300 es
precision highp float;

// Starfire 05 H3b — Fore-Hub Local Material Bake Extension of 04 H2 v2 F3 Shader
// Strict invariance contract:
//   - When uHubEnableB < 0.5 && uHubEnableC < 0.5 && uHubFailMode < 0.5 (and uDiagMode != 7),
//     executes the EXACT 04 H2 v2 F3 path bit-identically (MAE = 0.0 vs 04 P v2).
//   - Any B / C / Fail modification is strictly gated to Fore-Hub Sample Zone:
//     uAllowSampleZone > 0.5 (hub or cowl_P only) && vPartId in {101, 102, 22} && non-emissive.
//   - Zero modification to habitat ring, truss, shuttle, cargo pod, planet, aft/mid hub (PID 20,21,24..27),
//     or docking bore lamps (PID 103, 23).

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

// H3b Fore-Hub Sample Zone Baked Maps (4-band object-space cylindrical+axial atlas, 1024x1024)
uniform sampler2D uHubStructMap; // Tier B: R=BVH_AO, G=ConvexBevel, B=ConcaveCrease, A=Validity
uniform sampler2D uHubPaintMap;  // Tier C: RGB=Object-space transferable painterly shift/drybrush, A=Roughness/Ridge
uniform sampler2D uHubFailMap;   // Deliberate failure counterexample: fixed sun_default direct+spec baked into albedo

uniform float uHasEmissive;
uniform float uHasShadowMap;
uniform float uNormalStrength;
uniform float uExposure;
uniform float uObjectAlpha;
uniform vec4 uBaseColorFactor;
uniform float uMetallicFactor;
uniform float uRoughnessFactor;
uniform vec3 uEmissiveFactor;
uniform int uDiagMode;        // 0=normal, 1..6=H2 v2 diags, 7=H3b sample-zone PID mask
uniform int uIsLegacyH1;
uniform float uPartHighlight;

uniform float uStrokeStrength;
uniform float uStrokeScale;
uniform int uF3Mode;
uniform int uObjectSpaceKind;
uniform vec2 uViewportSize;

// H3b Independent Layer Controls (all 0.0 restores A bit-identically!)
uniform float uAllowSampleZone; // 1.0 ONLY for hub and cowl_P; 0.0 for ring, shuttle, cargo_pod
uniform float uHubEnableB;      // 0.0 or 1.0 — Tier B structural occlusion / bevel / crease
uniform float uHubEnableC;      // 0.0 or 1.0 — Tier C object-space transferable painterly brushwork
uniform float uHubFailMode;     // 0.0 or 1.0 — Deliberate baked fixed-sun/specular failure counterexample
uniform float uHubBStrength;    // default 1.0 (tuning scalar for B)
uniform float uHubCStrength;    // default 1.0 (tuning scalar for C)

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
  float bias = max(0.0018, 0.0045 * (1.0 - ndl));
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

// Exact shared 4-band object-space parameterization for Fore-Hub Sample Zone (PID 101, 102, 22).
// Matches tools/bake_hub_h3b.py to the exact half-texel with 16px dilated band gutters.
vec2 evalHubAtlasUv(vec3 p, vec3 ng) {
  float r = length(p.xy);
  float u = fract(atan(p.y, p.x) / 6.28318530718 + 0.5);
  float zn = clamp((p.z - 115.0) / 43.0, 0.0, 1.0);
  vec2 er = (r > 1e-5) ? (p.xy / r) : vec2(1.0, 0.0);
  float nr = dot(ng.xy, er);
  float nz = ng.z;

  float band = 0.0;
  float vl = zn;
  if (abs(nz) >= 0.78) {
    band = 2.0;
    float za = clamp(((p.z - 115.0) + 0.65 * (r - 15.8)) / 50.0, 0.0, 1.0);
    vl = (nz >= 0.0) ? (0.04 + 0.40 * za) : (0.56 + 0.40 * za);
  } else if (r < 18.5) {
    band = 1.0;
    vl = zn;
  } else if (nr > 0.12) {
    band = 0.0;
    vl = zn;
  } else {
    band = 3.0;
    vl = zn;
  }
  float vInStrip = 0.0625 + 0.875 * clamp(vl, 0.0, 1.0);
  float v = (band + vInStrip) * 0.25;
  return vec2(u, v);
}

void main() {
  if (uObjectAlpha <= 0.002) discard;

  if (uDiagMode == 6) {
    fragColor = (uPartHighlight > 0.5) ? vec4(1.0, 0.0, 1.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }

  // DiagMode 7: Exact depth-tested H3b Sample-Zone & Protected-Lamps visualization
  //   PID 101 (cowl ceramic):   (0.10, 0.85, 0.95) cyan
  //   PID 102 (cowl graphite):  (0.20, 0.90, 0.35) emerald
  //   PID 22  (hub collar/bore):(1.00, 0.68, 0.10) amber
  //   PID 103 / 23 (lamps):     (1.00, 0.12, 0.85) magenta (PROTECTED 100%)
  //   Everything else:          (0.06, 0.07, 0.09) dark neutral (EXCLUDED 100%)
  if (uDiagMode == 7) {
    if (uAllowSampleZone > 0.5) {
      if (abs(vPartId - 101.0) < 0.5) { fragColor = vec4(0.10, 0.85, 0.95, 1.0); return; }
      if (abs(vPartId - 102.0) < 0.5) { fragColor = vec4(0.20, 0.90, 0.35, 1.0); return; }
      if (abs(vPartId - 22.0) < 0.5)  { fragColor = vec4(1.00, 0.68, 0.10, 1.0); return; }
      if (abs(vPartId - 103.0) < 0.5 || abs(vPartId - 23.0) < 0.5) {
        fragColor = vec4(1.00, 0.12, 0.85, 1.0);
        return;
      }
    }
    fragColor = vec4(0.05, 0.06, 0.08, 1.0);
    return;
  }

  vec3 dp1 = dFdx(vWorldPos);
  vec3 dp2 = dFdy(vWorldPos);

  vec3 Ng = normalize(vWorldNorm);
  if (!gl_FrontFacing) Ng = -Ng;

  float effNormalStr = (uDiagMode == 3 || uDiagMode == 4) ? 0.0 : uNormalStrength;
  vec3 baseN = Ng;
  if (effNormalStr > 0.001 && uIsLegacyH1 == 0) {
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

  // F3 Object-Space Impasto Brushstroke Sampling (verbatim 04 H2 v2)
  vec4 brush;
  float mipFade;
  vec3 worldRidge = vec3(0.0);

  if (uF3Mode == 2) {
    vec2 uvScr = gl_FragCoord.xy / vec2(96.0, 56.0);
    brush = texture(uBrushTex, uvScr);
    mipFade = 1.0;
    worldRidge = strokeTangentGrad(baseN, dp1, dp2, uvScr, (brush.gb - 0.5) * 2.0);
  } else {
    float onLen = length(vObjNorm);
    vec3 No = (onLen > 1e-6) ? (vObjNorm / onLen) : vec3(0.0, 1.0, 0.0);
    vec3 w = pow(abs(No) + vec3(1e-4), vec3(4.0));
    w /= (w.x + w.y + w.z);

    float sc = (uObjectSpaceKind == 1) ? (uStrokeScale * 0.85) : uStrokeScale;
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
    float sR = clamp(0.5 + (brush.r - 0.5) * 1.75 * mipFade * uStrokeStrength, 0.0, 1.0);
    float sG = clamp(0.5 + (brush.g - 0.5) * 1.75 * mipFade * uStrokeStrength, 0.0, 1.0);
    float sB = clamp(0.5 + (brush.a - 0.5) * 1.75 * mipFade * uStrokeStrength, 0.0, 1.0);
    fragColor = vec4(vec3(sR, sG, sB) * uObjectAlpha, uObjectAlpha);
    return;
  }

  vec3 albedo;
  float ao = 1.0;
  float rough = 0.68;
  float metal = 0.08;
  vec3 emissive = vec3(0.0);

  if (uDiagMode == 4) {
    albedo = vec3(0.52, 0.50, 0.47);
    rough = 0.68;
    metal = 0.04;
  } else if (uDiagMode == 5 && uPartHighlight > 0.5) {
    albedo = vec3(0.82, 0.07, 0.07);
    rough = 0.55;
    metal = 0.05;
    emissive = vec3(0.18, 0.02, 0.02);
  } else if (uIsLegacyH1 == 1) {
    albedo = srgbToLin(vCol.rgb);
    float tag = vCol.a;
    if (tag > 0.85) { emissive = albedo * 1.45; rough = 0.30; metal = 0.10; }
    else if (tag > 0.48) { rough = 0.42; metal = 0.52; }
    else if (tag > 0.22) { rough = 0.48; metal = 0.76; }
    else { rough = 0.74; metal = 0.06; }
  } else {
    vec3 rawBc = (uDiagMode == 1) ? texture(uCheckerTex, vUv).rgb : texture(uBaseColor, vUv).rgb;
    vec3 bcMul = (uDiagMode == 1) ? vec3(1.0) : (uBaseColorFactor.rgb * vCol.rgb);
    albedo = srgbToLin(rawBc) * bcMul;
    vec3 mr = texture(uMetalRough, vUv).rgb;
    ao = clamp(mr.r, 0.25, 1.0);
    rough = clamp(mr.g * uRoughnessFactor, 0.14, 0.96);
    metal = clamp(mr.b * uMetallicFactor, 0.0, 1.0);
    if (uDiagMode == 2) {
      float tmp = metal;
      metal = clamp(rough, 0.0, 1.0);
      rough = clamp(tmp, 0.14, 0.96);
    }
    if (uHasEmissive > 0.5 && uDiagMode != 1) {
      emissive = srgbToLin(texture(uEmissive, vUv).rgb) * uEmissiveFactor * 1.45;
    }
  }

  // Material masks computed from base PBR albedo (strokes never flip material class)
  float maxC = max(albedo.r, max(albedo.g, albedo.b));
  float minC = min(albedo.r, min(albedo.g, albedo.b));
  float chroma = (maxC - minC) / max(maxC, 1e-4);
  float ochreMask = clamp(smoothstep(0.42, 0.72, chroma) * smoothstep(0.18, 0.42, albedo.r) * (1.0 - smoothstep(0.14, 0.30, albedo.b)), 0.0, 1.0);
  float graphiteMask = clamp(smoothstep(0.38, 0.72, metal) * (1.0 - ochreMask * 0.8), 0.0, 1.0);
  float ceramicMask = clamp(1.0 - graphiteMask - ochreMask, 0.0, 1.0);

  float selectiveF3 = (uDiagMode == 4 || (uDiagMode == 5 && uPartHighlight > 0.5))
    ? 0.0
    : (ceramicMask * 1.00 + ochreMask * 0.92 + graphiteMask * 0.45) * (1.0 - step(0.15, length(emissive)));
  float effStroke = uStrokeStrength * mipFade * selectiveF3;

  vec3 N = normalize(baseN - worldRidge * (0.24 * effStroke));

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  float ndlRaw = dot(N, L);
  float shad = sampleShadow(vShadowCoord, max(ndlRaw, 0.0));
  float ndlEff = mix(min(ndlRaw, -0.08), ndlRaw, shad);
  float tMid = smoothstep(-0.08, 0.34, ndlEff);
  float tHigh = smoothstep(0.48, 0.88, ndlEff);
  float groupedDiff = mix(0.0, 0.48, tMid) + 0.34 * tHigh;
  float contLambert = max(ndlRaw, 0.0) * shad * 0.84;
  float diffPlane = mix(contLambert, groupedDiff, 0.78);

  float strokeVal = (brush.r - 0.5) * 2.0;
  float pigMod = 1.0 + strokeVal * 0.28 * effStroke * mix(0.80, 1.18, tMid);
  vec3 pigTint = vec3(1.0) + (brush.a - 0.5) * vec3(0.11, 0.03, -0.09) * effStroke;
  vec3 paintedAlbedo = max(albedo * pigMod * pigTint, vec3(0.0));

  float crevice = clamp(1.0 - ao, 0.0, 0.75);
  vec3 umberGlaze = mix(vec3(1.0), vec3(0.42, 0.34, 0.27), crevice * 1.15);

  vec3 pDir = normalize(uPlanetShineDir);
  float planetBounce = clamp(dot(N, pDir) * 0.5 + 0.5, 0.0, 1.0);
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y * 0.35 + 0.42, -L.z));
  float shadowRelief = mix(0.76, 1.24, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.76, 0.88, 1.08), shadowMask * 0.62);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.07, 1.01, 0.90), tMid * 0.58);
  float termTurn = exp(-pow((ndlEff - 0.07) * 4.6, 2.0)) * (ceramicMask + ochreMask * 0.5);
  vec3 termWarmth = mix(vec3(1.0), vec3(1.06, 0.94, 0.80), termTurn * 0.55);

  float effRough = ceramicMask * clamp(max(rough, 0.78), 0.78, 0.96)
                 + graphiteMask * clamp(rough * 0.86, 0.34, 0.60)
                 + ochreMask * clamp(rough * 0.76, 0.28, 0.52);
  float specGain = ceramicMask * 0.06 + graphiteMask * 0.52 + ochreMask * 0.68;
  vec3 specColor = ceramicMask * vec3(0.032)
                 + graphiteMask * mix(vec3(0.18, 0.22, 0.27), paintedAlbedo * 1.45, 0.58)
                 + ochreMask * mix(paintedAlbedo * 1.18, vec3(1.0, 0.84, 0.50), 0.45);
  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor) * shad;

  vec3 ambLight = (uAmbientSpaceRgb * 1.45 + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.62)) * ao;
  vec3 planetFill = paintedAlbedo * (1.0 - metal * 0.35) * uPlanetShineColor * (pow(planetBounce, 1.15) * uPlanetShineIntensity * 0.36 * shadowMask * ao);
  vec3 metalShadowFill = vec3(0.14, 0.19, 0.26) * graphiteMask * (0.20 + 0.35 * planetBounce) * shadowMask * ao;

  // =========================================================================
  // H3b Fore-Hub Sample Zone Strictly Gated Additive Path (Tier B / Tier C / Fail)
  // Zero execution when all flags are off -> guarantees bit-identical A (MAE = 0.0)
  // =========================================================================
  bool inSampleZone = (uAllowSampleZone > 0.5)
    && (uDiagMode == 0)
    && (length(emissive) < 0.15)
    && ((abs(vPartId - 101.0) < 0.5) || (abs(vPartId - 102.0) < 0.5) || (abs(vPartId - 22.0) < 0.5));

  if (inSampleZone && (uHubEnableB > 0.5 || uHubEnableC > 0.5 || uHubFailMode > 0.5)) {
    vec2 hubUv = evalHubAtlasUv(vWorldPos, Ng);
    // Continuous world-space footprint LOD (immune to atan branch cut & band jumps)
    float worldFootprintM = max(length(dp1), length(dp2));
    float hubLod = clamp(log2(max(worldFootprintM / 0.135, 1.0)), 0.0, 3.0);

    // Tier B: Purely view- & light-independent offline 3D structural bake
    //   R = 96-spp stratified Fibonacci BVH sky-visibility geometric AO
    //   G = 3D mesh convex bevel / chamfer curvature weight
    //   B = 3D mesh concave groove / crease weight
    //   A = sample-zone validity mask
    vec4 hStruct = textureLod(uHubStructMap, hubUv, 0.0);
    float bValid = hStruct.a;

    float curRough = effRough;
    float curSpecGain = specGain;
    float aoIndFactor = 1.0;
    float cavDepthFactor = 0.0;
    float grooveIndFactor = 1.0;

    if (uHubEnableB > 0.5 && bValid > 0.05) {
      float bs = clamp(uHubBStrength, 0.0, 1.5);
      float bakedAO = clamp(hStruct.r, 0.0, 1.0);
      float bakedBevel = clamp(hStruct.g, 0.0, 1.0);
      float bakedCrease = clamp(hStruct.b, 0.0, 1.0);

      // 1) Cavity AO prioritizes INDIRECT lighting (ambLight, planetFill, metalShadowFill)
      //    Outer hull keeps readable shadow detail (~0.32..1.0); deep inner bore drops cleanly (~0.08..0.28)
      float isInnerBore = step(length(vWorldPos.xy), 18.5);
      float aoIndirect = mix(mix(0.32, 1.0, pow(bakedAO, 1.15)), pow(bakedAO, 1.35) * 0.72, isInnerBore);
      aoIndirect = mix(1.0, aoIndirect, clamp(bs, 0.0, 1.0));
      aoIndFactor = aoIndirect;

      // Ground excessive cyan wash in deep cavities & bore without touching lit faces
      float cavDepth = clamp(1.0 - bakedAO, 0.0, 1.0) * bs;
      cavDepthFactor = cavDepth;
      shadowTint = mix(shadowTint, vec3(0.94, 0.94, 0.95), clamp(cavDepth * 0.85 + isInnerBore * 0.45, 0.0, 0.92));

      // Apply cavity AO to indirect terms ONLY first
      ambLight *= aoIndirect;
      planetFill *= aoIndirect * mix(1.0, 0.65, cavDepth);
      metalShadowFill *= aoIndirect * mix(1.0, 0.55, cavDepth);

      // 2) Concave groove / collar seam occlusion: heavy architectural depth on graphite collar/mid grooves,
      //    crisper/lighter seam definition on ceramic armor pockets so pockets never look muddy
      float grooveFactor = clamp(bakedCrease * bs, 0.0, 1.0);
      float grooveMatW = mix(0.76, 0.48, ceramicMask);
      vec3 grooveTint = mix(vec3(1.0), vec3(0.36, 0.32, 0.28), grooveFactor * grooveMatW);
      umberGlaze *= grooveTint;
      float grooveIndirect = mix(1.0, mix(0.38, 0.62, ceramicMask), grooveFactor);
      grooveIndFactor = grooveIndirect;
      ambLight *= grooveIndirect;
      planetFill *= grooveIndirect;
      metalShadowFill *= grooveIndirect;

      // 3) Convex bevel / chamfer edge turn (view- & sun-reactive ONLY — zero baked specular!)
      float bevelW = clamp(bakedBevel * bs, 0.0, 1.0);
      float liveBevelLit = smoothstep(-0.14, 0.62, ndlEff);
      float liveGrazing = pow(1.0 - max(dot(N, V), 0.0), 2.1);
      curRough = clamp(curRough - bevelW * (0.12 * ceramicMask + 0.10 * graphiteMask), 0.18, 0.96);
      curSpecGain = curSpecGain + bevelW * (0.12 * ceramicMask + 0.26 * graphiteMask);
      sunSpec = evalPainterlySpec(N, V, L, ndlRaw, curRough, curSpecGain, specColor) * shad;
      float bevelTone = 1.0 + bevelW * (0.22 * liveBevelLit + 0.09 * liveGrazing * (0.35 + 0.65 * liveBevelLit));
      litGlaze *= vec3(bevelTone);
    }

    // Tier C: Additive object-space transferable painterly materiality (warm-ivory ceramic shift,
    //         directional dry-brush along bevels, small tonal plate blocks from K paint_sources)
    //         Luminance-preserving & anti-olive balanced under cyan planet bounce!
    if (uHubEnableC > 0.5) {
      float cs = clamp(uHubCStrength, 0.0, 1.5);
      float paintPrefilter = 1.0 - smoothstep(1.8, 3.2, hubLod);
      vec4 hPaint = textureLod(uHubPaintMap, hubUv, hubLod);
      vec3 rawDelta = (hPaint.rgb - vec3(0.5)) * 2.0; // [-1..+1]
      // Extract luminance variation + controlled warm-stone chroma (avoid green excess when multiplied by cyan planet bounce!)
      float lumaVar = dot(rawDelta, vec3(0.30, 0.59, 0.11));
      vec3 chromaVar = rawDelta - vec3(lumaVar);
      // Warm stone-ivory balance on ceramic (+R, balanced G, gentle -B -> clean limestone, ZERO olive-green!)
      vec3 stoneShift = mix(vec3(-0.02, -0.02, -0.01), vec3(0.09, 0.025, -0.045), ceramicMask);
      vec3 cleanDelta = vec3(lumaVar) * 0.44 + chromaVar * vec3(0.40, 0.18, 0.24) + stoneShift;
      vec3 paintMul = clamp(
        vec3(1.0) + cleanDelta * cs * mix(0.76, 1.0, paintPrefilter),
        vec3(0.56), vec3(1.48)
      );
      paintedAlbedo = max(paintedAlbedo * paintMul, vec3(0.0));
      // Neutralize icy cyan shadow wash gently toward clean neutral-warm stone (not yellow-green!)
      shadowTint = mix(shadowTint, vec3(0.96, 0.94, 0.94), ceramicMask * 0.52 * clamp(cs, 0.0, 1.0));

      float brushRoughDelta = (hPaint.a - 0.5) * 2.0 * 0.18 * cs * paintPrefilter;
      curRough = clamp(curRough + brushRoughDelta, 0.20, 0.96);
      sunSpec = evalPainterlySpec(N, V, L, ndlRaw, curRough, curSpecGain, specColor) * shad;
      planetFill = paintedAlbedo * (1.0 - metal * 0.35) * uPlanetShineColor
                 * (pow(planetBounce, 1.15) * uPlanetShineIntensity * 0.36 * shadowMask * ao)
                 * aoIndFactor * mix(1.0, 0.65, cavDepthFactor) * grooveIndFactor;
    }

    // Deliberate Failure Counterexample: Baked Fixed sun_default Direct Light & Specular Highlight!
    // Under sun_default it deceptively looks punchy; under sun_relight_stress the frozen bright highlight
    // stays stuck on the dark side while the newly lit side stays stuck in baked shadow!
    if (uHubFailMode > 0.5 && bValid > 0.05) {
      vec4 fBaked = textureLod(uHubFailMap, hubUv, 0.0);
      vec3 bakedDirectLin = srgbToLin(fBaked.rgb);
      // Wrongly bake fixed sun_default lighting & specular highlight directly into surface emission/albedo!
      vec3 failCol = mix(
        paintedAlbedo * (ambLight + diffPlane * uSunColor * uSunIntensity * 0.35),
        bakedDirectLin * 1.15,
        0.78
      ) + emissive;
      vec3 srgbFail = linToSrgb(aces(failCol * uExposure));
      fragColor = vec4(srgbFail * uObjectAlpha, uObjectAlpha);
      return;
    }
  }

  vec3 col = paintedAlbedo * umberGlaze * (1.0 - metal * 0.48) * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + planetFill
           + metalShadowFill
           + (paintedAlbedo * umberGlaze * (1.0 - metal * 0.74) * diffPlane * litGlaze * termWarmth + sunSpec) * uSunColor * uSunIntensity
           + emissive;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
