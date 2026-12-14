#version 300 es
precision highp float;

// Migrated from exp/f-ship-npr (feb35f8) f1_painterly.frag.glsl -> Hard Sci-Fi Orbital Station H2A:
//   - Linear-space 3-plane painterly value grouping (no cel-step artifacts)
//   - Material-constrained GGX specular (terminator-gated, damped Fresnel, zero plastic/tangent rim)
//   - Rich non-crushed shadow hierarchy with warm starlight oil glaze & cool planet-shine bounce
//   - Strict sRGB baseColor/emissive vs Linear metallicRoughness/normalMap decoding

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

uniform float uHasEmissive;
uniform float uHasShadowMap;
uniform float uNormalStrength;
uniform float uExposure;
uniform float uObjectAlpha;
uniform vec4 uBaseColorFactor;
uniform float uMetallicFactor;
uniform float uRoughnessFactor;
uniform vec3 uEmissiveFactor;
uniform int uDiagMode;        // 0=normal, 1=uv_checker, 2=swap_metal_rough, 3=normal_off, 4=uniform_clay, 5=solid_replace, 6=part_mask
uniform int uIsLegacyH1;
uniform float uPartHighlight; // 1.0 for active replaceable cowl, 0.0 for other parts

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
    fragColor = (uPartHighlight > 0.5) ? vec4(1.0, 0.0, 1.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }

  vec3 Ng = normalize(vWorldNorm);
  if (!gl_FrontFacing) Ng = -Ng;

  float effNormalStr = (uDiagMode == 3 || uDiagMode == 4) ? 0.0 : uNormalStrength;
  vec3 N = Ng;
  if (effNormalStr > 0.001 && uIsLegacyH1 == 0) {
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

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  // Hard-sci-fi material masks directly from linear PBR textures
  float maxC = max(albedo.r, max(albedo.g, albedo.b));
  float minC = min(albedo.r, min(albedo.g, albedo.b));
  float chroma = (maxC - minC) / max(maxC, 1e-4);
  float ochreMask = clamp(smoothstep(0.42, 0.72, chroma) * smoothstep(0.18, 0.42, albedo.r) * (1.0 - smoothstep(0.14, 0.30, albedo.b)), 0.0, 1.0);
  float graphiteMask = clamp(smoothstep(0.38, 0.72, metal) * (1.0 - ochreMask * 0.8), 0.0, 1.0);
  float ceramicMask = clamp(1.0 - graphiteMask - ochreMask, 0.0, 1.0);

  // F1 Linear-Space Broad 3-Plane Painterly Value Grouping (soft oil steps, calibrated to concept_art_hero!)
  float ndlRaw = dot(N, L);
  float shad = sampleShadow(vShadowCoord, max(ndlRaw, 0.0));
  float ndlEff = mix(min(ndlRaw, -0.08), ndlRaw, shad);
  float tMid = smoothstep(-0.08, 0.34, ndlEff);
  float tHigh = smoothstep(0.48, 0.88, ndlEff);
  // Keep sunlit ceramic in rich warm bone-parchment (~0.84) rather than blown-out chalky white!
  float groupedDiff = mix(0.0, 0.48, tMid) + 0.34 * tHigh;
  float contLambert = max(ndlRaw, 0.0) * shad * 0.84;
  float diffPlane = mix(contLambert, groupedDiff, 0.78);

  // Classical impasto warm-umber crevice glaze from PBR AO (deepens architectural panel seams!)
  float crevice = clamp(1.0 - ao, 0.0, 0.75);
  vec3 umberGlaze = mix(vec3(1.0), vec3(0.42, 0.34, 0.27), crevice * 1.15);

  // Rich luminous non-crushed oil shadow hierarchy + cool cerulean planet-shine bounce + warm sunlit glaze
  vec3 pDir = normalize(uPlanetShineDir);
  float planetBounce = clamp(dot(N, pDir) * 0.5 + 0.5, 0.0, 1.0);
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y * 0.35 + 0.42, -L.z));
  float shadowRelief = mix(0.76, 1.24, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.76, 0.88, 1.08), shadowMask * 0.62);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.07, 1.01, 0.90), tMid * 0.58);

  // Terminator warm raw-umber turn band (signature classical impasto oil look!)
  float termTurn = exp(-pow((ndlEff - 0.07) * 4.6, 2.0)) * (ceramicMask + ochreMask * 0.5);
  vec3 termWarmth = mix(vec3(1.0), vec3(1.06, 0.94, 0.80), termTurn * 0.55);

  // Material-constrained painterly specular (ceramic stays dry matte oil; graphite & ochre catch crisp glints)
  float effRough = ceramicMask * clamp(max(rough, 0.78), 0.78, 0.96)
                 + graphiteMask * clamp(rough * 0.86, 0.34, 0.60)
                 + ochreMask * clamp(rough * 0.76, 0.28, 0.52);
  float specGain = ceramicMask * 0.06 + graphiteMask * 0.52 + ochreMask * 0.68;
  vec3 specColor = ceramicMask * vec3(0.032)
                 + graphiteMask * mix(vec3(0.18, 0.22, 0.27), albedo * 1.45, 0.58)
                 + ochreMask * mix(albedo * 1.18, vec3(1.0, 0.84, 0.50), 0.45);
  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor) * shad;

  vec3 ambLight = (uAmbientSpaceRgb * 1.45 + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.62)) * ao;
  vec3 planetFill = albedo * (1.0 - metal * 0.35) * uPlanetShineColor * (pow(planetBounce, 1.15) * uPlanetShineIntensity * 0.36 * shadowMask * ao);
  // Subtle cool graphite metallic sky-bounce so shadowed trusses & hub facets read clearly like concept_art_hero
  vec3 metalShadowFill = vec3(0.14, 0.19, 0.26) * graphiteMask * (0.20 + 0.35 * planetBounce) * shadowMask * ao;

  vec3 col = albedo * umberGlaze * (1.0 - metal * 0.48) * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + planetFill
           + metalShadowFill
           + (albedo * umberGlaze * (1.0 - metal * 0.74) * diffPlane * litGlaze * termWarmth + sunSpec) * uSunColor * uSunIntensity
           + emissive;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
