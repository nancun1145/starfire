#version 300 es
precision highp float;

// Starfire Experiment H4b (T8: Orbital Space Elevator — 10-Segment Instancing & Dual-Cascade Shadows)
// F1 Hard Sci-Fi Industrial Painterly PBR Fragment Shader:
//   - Adapted cleanly from H4's verified f1_elevator_painterly.frag.glsl:
//     * Reads per-instance vPartHighlight from vertex shader (Mode A/B pixel-identical)
//     * Mode C dual-cascade shadow sampling (global 3x3 PCF + smooth local climber-centered 3x3 PCF blend)
//     * Crisp warm bone-white ceramic lit planes (#ddd7c8)
//     * Deep rich charcoal graphite shadow cavities lifted by cool -Y planet-shine bounce
//     * Controlled ochre-gold metallic sheen & restrained warm amber beacons
//   - Strict sRGB baseColor/emissive vs Linear metallicRoughness (R=AO, G=Roughness, B=Metallic) & normalMap decoding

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
in vec4 vLocalShadowCoord;

flat in float vPartHighlight;
flat in float vFaultHighlight;
flat in float vStrokeScale;
flat in float vPartGroup;

out vec4 fragColor;

uniform sampler2D uBaseColor;
uniform sampler2D uMetalRough;
uniform sampler2D uNormalMap;
uniform sampler2D uEmissive;
uniform sampler2D uCheckerTex;
uniform sampler2D uShadowMap;
uniform sampler2D uLocalShadowMap;

uniform float uHasEmissive;
uniform float uHasShadowMap;
uniform float uShadowTexelSize;
uniform float uHasLocalShadowMap;
uniform float uLocalShadowWeight;
uniform float uLocalShadowTexelSize;

uniform float uNormalStrength;
uniform float uExposure;
uniform float uObjectAlpha;
uniform vec4 uBaseColorFactor;
uniform float uMetallicFactor;
uniform float uRoughnessFactor;
uniform vec3 uEmissiveFactor;
uniform int uDiagMode;        // 0=normal, 1=uv_checker, 2=swap_metal_rough, 3=normal_off, 4=uniform_clay, 5=solid_replace, 6=part_mask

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

float sampleShadowCascade(vec4 scGlobal, vec4 scLocal, float ndl) {
  if (ndl <= 0.0) return 1.0;

  float shadGlobal = 1.0;
  if (uHasShadowMap > 0.5) {
    vec3 proj = scGlobal.xyz / max(scGlobal.w, 1e-5) * 0.5 + 0.5;
    if (proj.x >= 0.002 && proj.x <= 0.998 && proj.y >= 0.002 && proj.y <= 0.998 && proj.z <= 0.999) {
      float bias = max(0.0024, 0.0068 * (1.0 - ndl));
      vec2 texel = (uShadowTexelSize > 1e-6) ? vec2(uShadowTexelSize) : vec2(1.0 / 2048.0);
      float lit = 0.0;
      for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
          float d = texture(uShadowMap, proj.xy + vec2(float(dx), float(dy)) * texel).r;
          lit += (proj.z - bias <= d) ? 1.0 : 0.0;
        }
      }
      shadGlobal = lit / 9.0;
    }
  }

  float localW = clamp(uLocalShadowWeight, 0.0, 1.0);
  if (uHasLocalShadowMap > 0.5 && localW > 0.001) {
    vec3 lp = scLocal.xyz / max(scLocal.w, 1e-5) * 0.5 + 0.5;
    if (lp.x > 0.01 && lp.x < 0.99 && lp.y > 0.01 && lp.y < 0.99 && lp.z > 0.01 && lp.z < 0.99) {
      float lBias = max(0.0014, 0.0038 * (1.0 - ndl));
      vec2 lTexel = (uLocalShadowTexelSize > 1e-6) ? vec2(uLocalShadowTexelSize) : vec2(1.0 / 2048.0);
      float lLit = 0.0;
      for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
          float d = texture(uLocalShadowMap, lp.xy + vec2(float(dx), float(dy)) * lTexel).r;
          lLit += (lp.z - lBias <= d) ? 1.0 : 0.0;
        }
      }
      float shadLocal = lLit / 9.0;
      float edgeW = smoothstep(0.01, 0.16, min(min(lp.x, 1.0 - lp.x), min(lp.y, 1.0 - lp.y)))
                  * smoothstep(0.01, 0.12, min(lp.z, 1.0 - lp.z));
      return mix(shadGlobal, shadLocal, edgeW * localW);
    }
  }

  return shadGlobal;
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

void main() {
  if (uObjectAlpha <= 0.002) discard;

  if (uDiagMode == 6) {
    fragColor = (vPartHighlight > 0.5) ? vec4(1.0, 0.0, 1.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }

  vec3 Ng = normalize(vWorldNorm);
  if (!gl_FrontFacing) Ng = -Ng;

  float effNormalStr = (uDiagMode == 3 || uDiagMode == 4) ? 0.0 : uNormalStrength;
  vec3 N = Ng;
  if (effNormalStr > 0.001) {
    vec3 T = vWorldTan - Ng * dot(Ng, vWorldTan);
    float tl = length(T);
    if (tl > 1e-5) {
      T /= tl;
      vec3 B = cross(Ng, T) * (abs(vTanSign) > 0.5 ? sign(vTanSign) : 1.0);
      vec3 mapN = texture(uNormalMap, vUv).xyz * 2.0 - 1.0;
      mapN.xy *= effNormalStr;
      mapN.z = max(mapN.z, 0.08);
      N = normalize(T * mapN.x + B * mapN.y + Ng * mapN.z);
    }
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
  } else if (uDiagMode == 5 && vPartHighlight > 0.5) {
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

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  // Hard-sci-fi material masks directly from linear PBR textures
  float maxC = max(albedo.r, max(albedo.g, albedo.b));
  float minC = min(albedo.r, min(albedo.g, albedo.b));
  float chroma = (maxC - minC) / max(maxC, 1e-4);
  float ochreMask = clamp(smoothstep(0.42, 0.72, chroma) * smoothstep(0.18, 0.42, albedo.r) * (1.0 - smoothstep(0.14, 0.30, albedo.b)), 0.0, 1.0);
  float graphiteMask = clamp(smoothstep(0.36, 0.70, metal) * (1.0 - ochreMask * 0.92), 0.0, 1.0);
  float ceramicMask = clamp(1.0 - graphiteMask - ochreMask, 0.0, 1.0);

  // F1 Linear-Space Broad 3-Plane Painterly Value Grouping (crisp bone-white lit planes & rich shadow contrast)
  float ndlRaw = dot(N, L);
  float shad = sampleShadowCascade(vShadowCoord, vLocalShadowCoord, max(ndlRaw, 0.0));
  float ndlEff = mix(min(ndlRaw, -0.08), ndlRaw, shad);
  float tMid = smoothstep(-0.08, 0.34, ndlEff);
  float tHigh = smoothstep(0.48, 0.88, ndlEff);
  float groupedDiff = mix(0.0, 0.50, tMid) + 0.38 * tHigh;
  float contLambert = max(ndlRaw, 0.0) * shad * 0.88;
  float diffPlane = mix(contLambert, groupedDiff, 0.78);

  // Classical impasto warm-umber crevice glaze from PBR AO (deepens panel seams & recessed cavities)
  float crevice = clamp(1.0 - ao, 0.0, 0.78);
  vec3 umberGlaze = mix(vec3(1.0), vec3(0.38, 0.31, 0.24), crevice * 1.20);

  // H3 O/K depth-layering: deep charcoal graphite shadow cavities lifted gently by cool -Y planet-shine bounce
  vec3 pDir = normalize(uPlanetShineDir);
  float planetBounce = clamp(dot(N, pDir) * 0.5 + 0.5, 0.0, 1.0);
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y * 0.35 + 0.42, -L.z));
  float shadowRelief = mix(0.74, 1.24, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.74, 0.86, 1.08), shadowMask * 0.64);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.06, 1.01, 0.91), tMid * 0.56);

  // Terminator warm raw-umber turn band
  float termTurn = exp(-pow((ndlEff - 0.07) * 4.6, 2.0)) * (ceramicMask + ochreMask * 0.5);
  vec3 termWarmth = mix(vec3(1.0), vec3(1.06, 0.94, 0.80), termTurn * 0.54);

  // Material-constrained painterly GGX specular (matte ceramic, machined graphite glints, controlled ochre-gold sheen)
  float effRough = ceramicMask * clamp(max(rough, 0.78), 0.78, 0.96)
                 + graphiteMask * clamp(rough * 0.86, 0.34, 0.60)
                 + ochreMask * clamp(rough * 0.78, 0.30, 0.54);
  float specGain = ceramicMask * 0.055 + graphiteMask * 0.52 + ochreMask * 0.62;
  vec3 specColor = ceramicMask * vec3(0.030)
                 + graphiteMask * mix(vec3(0.16, 0.20, 0.25), albedo * 1.42, 0.56)
                 + ochreMask * mix(albedo * 1.15, vec3(1.0, 0.82, 0.46), 0.42);
  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor) * shad;

  float cavityAo = ao * mix(1.0, ao, graphiteMask * 0.65);
  vec3 ambLight = (uAmbientSpaceRgb * 1.32 + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.56)) * cavityAo;
  vec3 planetFill = albedo * (1.0 - metal * 0.42) * uPlanetShineColor * (pow(planetBounce, 1.15) * uPlanetShineIntensity * 0.34 * shadowMask * cavityAo);
  // Restrained cool -Y planet-shine bounce on dark graphite cavities (rich depth without washed-out grey shadow)
  vec3 metalShadowFill = uPlanetShineColor * vec3(0.14, 0.16, 0.20) * graphiteMask * (0.16 + 0.58 * planetBounce) * uPlanetShineIntensity * shadowMask * (ao * ao);

  vec3 col = albedo * umberGlaze * (1.0 - metal * 0.54) * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + planetFill
           + metalShadowFill
           + (albedo * umberGlaze * (1.0 - metal * 0.72) * diffPlane * litGlaze * termWarmth + sunSpec) * uSunColor * uSunIntensity
           + emissive;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
