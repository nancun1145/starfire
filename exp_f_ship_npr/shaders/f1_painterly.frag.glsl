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

vec3 evalPainterlySpec(vec3 N, vec3 V, vec3 L, float ndlRaw, float effRough, float specGain, vec3 specColor) {
  float specGate = smoothstep(0.02, 0.22, ndlRaw);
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
  float G = 1.0 / max(4.0 * max(ndlRaw, 0.12) * max(ndv, 0.15), 0.25);
  float omv = clamp(1.0 - vdh, 0.0, 1.0);
  float omv2 = omv * omv;
  float fresnelTerm = omv2 * omv2 * omv;
  vec3 fMax = clamp(specColor * 2.2 + vec3(0.18), 0.0, 0.85);
  vec3 F = specColor + (fMax - specColor) * (fresnelTerm * 0.45);
  float lobe = min(D * G, 3.5);
  return F * (lobe * specGain * specGate * max(ndlRaw, 0.0));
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

  // Material differentiation directly from GLB albedo + metalRough
  float lum = dot(albedo, vec3(0.2126, 0.7152, 0.0722));
  float maxC = max(albedo.r, max(albedo.g, albedo.b));
  float minC = min(albedo.r, min(albedo.g, albedo.b));
  float chroma = (maxC - minC) / max(maxC, 1e-4);

  float clothMask = smoothstep(0.16, 0.38, lum)
                  * (1.0 - smoothstep(0.18, 0.42, chroma))
                  * (1.0 - metal);
  float goldBronzeMask = clamp(
    metal * 1.5
    + smoothstep(0.45, 0.78, chroma)
      * smoothstep(0.12, 0.30, albedo.r)
      * smoothstep(0.06, 0.20, albedo.g)
      * (1.0 - smoothstep(0.45, 0.72, rough)) * 0.7,
    0.0, 1.0
  );
  float woodMask = clamp(1.0 - clothMask - goldBronzeMask, 0.0, 1.0);

  // Broad painterly 3-plane oil value grouping in linear space (soft transitions, no cel steps)
  float ndlRaw = dot(N, L);
  float tMid = smoothstep(-0.10, 0.32, ndlRaw);
  float tHigh = smoothstep(0.46, 0.86, ndlRaw);
  float groupedDiff = mix(0.0, 0.58, tMid) + 0.42 * tHigh;
  float contLambert = max(ndlRaw, 0.0);
  float baseDiff = mix(contLambert, groupedDiff, 0.76);

  // Gentle subsurface wrap for linen sails / canvas cargo
  float clothWrap = clamp((ndlRaw + 0.24) / 1.24, 0.0, 1.0);
  float clothGrouped = mix(0.0, 0.64, smoothstep(-0.20, 0.32, ndlRaw))
                     + 0.36 * smoothstep(0.40, 0.88, ndlRaw);
  float clothDiff = mix(clothWrap * 0.94, clothGrouped, 0.72);
  float diffPlane = mix(baseDiff, clothDiff, clothMask);

  // Rich non-crushed shadow hierarchy harmonized with base.webp cool-umber & emerald water bounce
  float hemi = N.z * 0.5 + 0.5;
  vec3 ambLight = mix(uGroundColor, uSkyColor, hemi) * uAmbIntensity;
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y, 0.55));
  float shadowRelief = mix(0.76, 1.12, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.86, 0.94, 1.02), shadowMask * 0.42);
  vec3 shadowBounceLift = vec3(0.015, 0.020, 0.017) * shadowMask * shadowRelief * (1.0 - clothMask * 0.6);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.07, 1.01, 0.91), tMid * 0.55);

  // Material-constrained specular (strictly shadow-terminator gated; zero plastic timber shine)
  float effRough = mix(clamp(rough, 0.78, 0.96), clamp(rough * 0.62, 0.22, 0.52), goldBronzeMask);
  effRough = mix(effRough, 0.96, clothMask);
  float specGain = woodMask * 0.08 + clothMask * 0.02 + goldBronzeMask * 0.82;
  vec3 specColor = mix(vec3(0.030), mix(albedo * 1.15, vec3(1.0, 0.86, 0.62), 0.38), goldBronzeMask);

  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor);

  vec3 col = albedo * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + shadowBounceLift
           + (albedo * (1.0 - metal * 0.85) * diffPlane * litGlaze + sunSpec)
             * uSunColor * uSunIntensity;

  // Local warm point lamp with matching painterly value grouping & material-constrained specular
  if (uLampIntensity > 0.0001) {
    vec3 pVec = uLampPos - vWorldPos;
    float pDist = length(pVec);
    vec3 pL = pVec / max(pDist, 1e-4);
    float normDist = pDist / max(uLampRadius, 0.01);
    float atten = 1.0 / (1.0 + 2.4 * normDist * normDist);

    float pNdlRaw = dot(N, pL);
    float pTMid = smoothstep(-0.10, 0.32, pNdlRaw);
    float pTHigh = smoothstep(0.46, 0.86, pNdlRaw);
    float pGrouped = mix(0.0, 0.58, pTMid) + 0.42 * pTHigh;
    float pBaseDiff = mix(max(pNdlRaw, 0.0), pGrouped, 0.76);

    float pClothWrap = clamp((pNdlRaw + 0.24) / 1.24, 0.0, 1.0);
    float pClothGrouped = mix(0.0, 0.64, smoothstep(-0.20, 0.32, pNdlRaw))
                        + 0.36 * smoothstep(0.40, 0.88, pNdlRaw);
    float pDiff = mix(pBaseDiff, mix(pClothWrap * 0.94, pClothGrouped, 0.72), clothMask);

    vec3 pGlaze = mix(vec3(1.0), vec3(1.07, 1.01, 0.91), pTMid * 0.55);
    vec3 pSpec = evalPainterlySpec(N, V, pL, pNdlRaw, effRough, specGain, specColor);

    col += (albedo * (1.0 - metal * 0.85) * pDiff * pGlaze + pSpec)
         * uLampColor * (uLampIntensity * atten);
  }

  fragColor = vec4(linToSrgb(aces(col * uExposure)), 1.0);
}
