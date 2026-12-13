#version 300 es
precision highp float;

in vec3 vWorldPos;
in vec3 vWorldNormal;
in vec3 vObjPos;
in vec3 vObjNormal;
in vec2 vUv;

out vec4 fragColor;

uniform sampler2D uBaseColor;
uniform sampler2D uMetalRough;
uniform sampler2D uNormalMap;
uniform vec3 uCamPos;
uniform float uClipWaterline;
uniform float uWaterDarken;
uniform float uNormalStrength;
uniform float uExposure;
uniform vec3 uSunDir;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uSkyColor;
uniform vec3 uGroundColor;
uniform float uAmbIntensity;
uniform vec3 uLampPos;
uniform vec3 uLampColor;
uniform float uLampIntensity;
uniform float uLampRadius;

float srgbToLinCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.04045) ? (c / 12.92) : pow((c + 0.055) / 1.055, 2.4);
}

vec3 srgbToLin(vec3 c) {
  return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b));
}

float linToSrgbCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.0031308) ? (12.92 * c) : (1.055 * pow(c, 1.0 / 2.4) - 0.055);
}

vec3 linToSrgb(vec3 c) {
  return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b));
}

vec3 aces(vec3 x) {
  x = max(x, vec3(0.0));
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

vec3 applyNormalMap(vec3 Ng, vec3 pos, vec2 uv, vec3 mapN, float strength) {
  if (strength <= 0.0001) return Ng;
  vec3 dp1 = dFdx(pos);
  vec3 dp2 = dFdy(pos);
  vec2 duv1 = dFdx(uv);
  vec2 duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, Ng);
  vec3 dp1perp = cross(Ng, dp1);
  vec3 T = dp2perp * duv1.x + dp1perp * duv2.x;
  vec3 B = dp2perp * duv1.y + dp1perp * duv2.y;
  float invmax = max(dot(T, T), dot(B, B));
  if (invmax <= 1e-10) return Ng;
  float scale = inversesqrt(invmax);
  vec3 mn = mapN;
  mn.xy *= strength;
  mn.z = max(mn.z, 0.05);
  vec3 perturbed = T * (scale * mn.x) + B * (scale * mn.y) + Ng * mn.z;
  float pLen = length(perturbed);
  return (pLen > 1e-6) ? (perturbed / pLen) : Ng;
}

void main() {
  if (uClipWaterline > 0.5 && vWorldPos.z < 0.0) discard;
  float waterDark = (uWaterDarken > 0.5)
    ? mix(0.76, 1.0, smoothstep(0.0, 0.18, vWorldPos.z))
    : 1.0;

  vec3 albedo = srgbToLin(texture(uBaseColor, vUv).rgb) * waterDark;
  vec2 mr = texture(uMetalRough, vUv).bg;
  float metal = clamp(mr.x, 0.0, 1.0);
  float rough = clamp(mr.y, 0.12, 0.96);

  float nLen = length(vWorldNormal);
  vec3 Ng = (nLen > 1e-6) ? (vWorldNormal / nLen) : vec3(0.0, 0.0, 1.0);
  if (!gl_FrontFacing) Ng = -Ng;
  vec3 mapN = texture(uNormalMap, vUv).xyz * 2.0 - 1.0;
  vec3 N = applyNormalMap(Ng, vWorldPos, vUv, mapN, uNormalStrength);

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  float ndl = max(dot(N, L), 0.0);
  vec3 vl = V + L;
  vec3 H = (dot(vl, vl) > 1e-8) ? normalize(vl) : N;
  float specPow = mix(96.0, 8.0, rough);
  float spec = pow(max(dot(N, H), 1e-6), specPow) * (0.28 + 0.72 * (1.0 - rough));
  vec3 F0 = mix(vec3(0.04), albedo, metal);

  vec3 col = albedo * mix(uGroundColor, uSkyColor, N.z * 0.5 + 0.5) * uAmbIntensity
           + (albedo * (1.0 - metal) * ndl + F0 * spec) * uSunColor * uSunIntensity;

  if (uLampIntensity > 0.0001) {
    vec3 pVec = uLampPos - vWorldPos;
    float pDist = length(pVec);
    vec3 pL = pVec / max(pDist, 1e-4);
    float normDist = pDist / max(uLampRadius, 0.01);
    float atten = 1.0 / (1.0 + 2.4 * normDist * normDist);
    float pNdlRaw = dot(N, pL);
    float pNdl = max(pNdlRaw, 0.0);
    vec3 pvl = V + pL;
    vec3 pH = (dot(pvl, pvl) > 1e-8) ? normalize(pvl) : N;
    float pSpec = pow(max(dot(N, pH), 1e-6), specPow)
                * (0.28 + 0.72 * (1.0 - rough))
                * smoothstep(0.0, 0.12, pNdl);
    col += (albedo * (1.0 - metal) * (pNdl * 0.88 + 0.12 * smoothstep(-0.25, 0.25, pNdlRaw)) + F0 * pSpec)
         * uLampColor * (uLampIntensity * atten);
  }

  fragColor = vec4(linToSrgb(aces(col * uExposure)), 1.0);
}
