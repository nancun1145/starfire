#version 300 es
precision highp float;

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
uniform int uIsLegacyH1;      // 1=H1 COLOR_0.a legacy fallback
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
  float rough = 0.65;
  float metal = 0.06;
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
    if (tag > 0.85) { emissive = albedo * 1.4; rough = 0.30; metal = 0.10; }
    else if (tag > 0.48) { rough = 0.42; metal = 0.52; }
    else if (tag > 0.22) { rough = 0.48; metal = 0.76; }
    else { rough = 0.72; metal = 0.06; }
  } else {
    vec3 rawBc = (uDiagMode == 1) ? texture(uCheckerTex, vUv).rgb : texture(uBaseColor, vUv).rgb;
    vec3 bcMul = (uDiagMode == 1) ? vec3(1.0) : (uBaseColorFactor.rgb * vCol.rgb);
    albedo = srgbToLin(rawBc) * bcMul;
    vec3 mr = texture(uMetalRough, vUv).rgb; // Linear: R=AO, G=Roughness, B=Metallic
    ao = clamp(mr.r, 0.25, 1.0);
    rough = clamp(mr.g * uRoughnessFactor, 0.14, 0.96);
    metal = clamp(mr.b * uMetallicFactor, 0.0, 1.0);
    if (uDiagMode == 2) {
      // Proof-of-path diagnostic: swap linear metallic and roughness channels!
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
  float ndl = max(dot(N, L), 0.0);
  float shad = sampleShadow(vShadowCoord, ndl);

  // Neutral GGX PBR baseline
  vec3 H = normalize(V + L);
  float ndh = max(dot(N, H), 0.0);
  float ndv = max(dot(N, V), 0.001);
  float vdh = max(dot(V, H), 0.0);
  float a = rough * rough;
  float a2 = a * a;
  float denom = ndh * ndh * (a2 - 1.0) + 1.0;
  float D = a2 / max(3.14159265 * denom * denom, 1e-4);
  float k = (rough + 1.0);
  float kG = (k * k) / 8.0;
  float G = (ndl / max(ndl * (1.0 - kG) + kG, 1e-4)) * (ndv / max(ndv * (1.0 - kG) + kG, 1e-4));
  vec3 F0 = mix(vec3(0.04), albedo, metal);
  vec3 F = F0 + (1.0 - F0) * pow(clamp(1.0 - vdh, 0.0, 1.0), 5.0);
  vec3 spec = (D * G * F) / max(4.0 * ndl * ndv, 0.05);
  spec = min(spec, vec3(3.2));
  vec3 kD = (1.0 - F) * (1.0 - metal);

  float planetBounce = clamp(dot(N, normalize(uPlanetShineDir)) * 0.5 + 0.5, 0.0, 1.0);
  vec3 amb = (uAmbientSpaceRgb + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.42)) * ao;

  vec3 col = albedo * (1.0 - metal * 0.55) * amb
           + (kD * albedo + spec) * ndl * shad * uSunColor * uSunIntensity
           + emissive;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
