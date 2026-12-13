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

// F3 object-space impasto brushstroke uniforms
uniform sampler2D uBrushTex;
uniform float uStrokeStrength;
uniform vec2 uStrokeScale;
uniform int uF3Mode;
uniform vec2 uViewportSize;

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

vec3 applyNormalMap(vec3 Ng, vec3 dp1, vec3 dp2, vec2 uv, vec3 mapN, float strength) {
  if (strength <= 0.0001) return Ng;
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

  vec3 dp1 = dFdx(vWorldPos);
  vec3 dp2 = dFdy(vWorldPos);

  float nLen = length(vWorldNormal);
  vec3 Ng = (nLen > 1e-6) ? (vWorldNormal / nLen) : vec3(0.0, 0.0, 1.0);
  if (!gl_FrontFacing) Ng = -Ng;
  vec3 mapN = texture(uNormalMap, vUv).xyz * 2.0 - 1.0;
  vec3 baseN = applyNormalMap(Ng, dp1, dp2, vUv, mapN, uNormalStrength);

  // Brushstroke sampling: object-space plank-aligned triplanar (modes 0,1)
  // vs screen-locked counterexample (modes 2,3)
  vec4 brush;
  float mipFade;
  vec3 worldRidge = vec3(0.0);

  if (uF3Mode == 2 || uF3Mode == 3) {
    // Screen-locked counterexample (matching visible stroke scale, fixed to viewport pixels)
    vec2 vpGuard = max(uViewportSize, vec2(1.0));
    vec2 uvScr = (gl_FragCoord.xy + vpGuard * 0.0) / vec2(96.0, 56.0);
    brush = texture(uBrushTex, uvScr);
    mipFade = 1.0;
    vec2 ridgeScr = (brush.gb - 0.5) * 2.0;
    worldRidge = strokeTangentGrad(baseN, dp1, dp2, uvScr, ridgeScr);
  } else {
    // Object-space normal-guided plank-aligned brushstrokes (0 UV-seam dependency)
    float onLen = length(vObjNormal);
    vec3 No = (onLen > 1e-6) ? (vObjNormal / onLen) : vec3(0.0, 1.0, 0.0);
    vec3 w = pow(abs(No) + vec3(1e-4), vec3(4.0));
    w /= (w.x + w.y + w.z);

    float sheer = vObjPos.y - 0.10 * vObjPos.x * vObjPos.x;
    float mastMask = smoothstep(0.24, 0.34, vObjPos.y) * (1.0 - abs(No.y));

    vec2 uvZ = vec2(vObjPos.x, sheer) * uStrokeScale;
    vec2 uvX = vec2(vObjPos.z, sheer) * uStrokeScale;
    vec2 uvY = vec2(vObjPos.x, vObjPos.z) * uStrokeScale;
    // Vertical mast/spar strokes along object Y (paired with X on Z-faces and Z on X-faces)
    vec2 uvMastZ = vec2(vObjPos.y, vObjPos.x) * uStrokeScale;
    vec2 uvMastX = vec2(vObjPos.y, vObjPos.z) * uStrokeScale;

    float fwZ = mix(length(fwidth(uvZ)), length(fwidth(uvMastZ)), mastMask);
    float fwX = mix(length(fwidth(uvX)), length(fwidth(uvMastX)), mastMask);
    float fwY = length(fwidth(uvY));
    float fw = fwX * w.x + fwY * w.y + fwZ * w.z;
    // Full visibility at normal viewing distance (fw ~ 0.02..0.06); smooth fade at distant/grazing scale
    mipFade = 1.0 - smoothstep(0.08, 0.26, fw);

    vec4 rawZ = texture(uBrushTex, uvZ);
    vec4 rawX = texture(uBrushTex, uvX);
    vec4 rawY = texture(uBrushTex, uvY);
    vec4 rawMZ = texture(uBrushTex, uvMastZ);
    vec4 rawMX = texture(uBrushTex, uvMastX);

    vec4 bZ = mix(rawZ, rawMZ, mastMask);
    vec4 bX = mix(rawX, rawMX, mastMask);
    brush = bX * w.x + rawY * w.y + bZ * w.z;

    vec3 gZ = mix(
      strokeTangentGrad(baseN, dp1, dp2, uvZ, (rawZ.gb - 0.5) * 2.0),
      strokeTangentGrad(baseN, dp1, dp2, uvMastZ, (rawMZ.gb - 0.5) * 2.0),
      mastMask
    );
    vec3 gX = mix(
      strokeTangentGrad(baseN, dp1, dp2, uvX, (rawX.gb - 0.5) * 2.0),
      strokeTangentGrad(baseN, dp1, dp2, uvMastX, (rawMX.gb - 0.5) * 2.0),
      mastMask
    );
    vec3 gY = strokeTangentGrad(baseN, dp1, dp2, uvY, (rawY.gb - 0.5) * 2.0);
    worldRidge = gX * w.x + gY * w.y + gZ * w.z;
  }

  // Isolated lighting-invariant brushstroke layer for tracking verification
  if (uF3Mode == 1 || uF3Mode == 3) {
    float sR = clamp(0.5 + (brush.r - 0.5) * 1.65 * mipFade * uStrokeStrength, 0.0, 1.0);
    float sG = clamp(0.5 + (brush.g - 0.5) * 1.65 * mipFade * uStrokeStrength, 0.0, 1.0);
    float sB = clamp(0.5 + (brush.a - 0.5) * 1.65 * mipFade * uStrokeStrength, 0.0, 1.0);
    fragColor = vec4(sR, sG, sB, 1.0);
    return;
  }

  // Impasto micro-normal relief along world-space stroke ridge gradient
  vec3 N = normalize(baseN - worldRidge * (0.16 * uStrokeStrength * mipFade));

  vec3 albedo = srgbToLin(texture(uBaseColor, vUv).rgb) * waterDark;
  vec2 mr = texture(uMetalRough, vUv).bg;
  float metal = clamp(mr.x, 0.0, 1.0);
  float rough = clamp(mr.y, 0.12, 0.96);

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  // Exact F1 material masks (computed from base albedo so strokes never flip material class)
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

  // Exact F1 broad painterly value planes
  float ndlRaw = dot(N, L);
  float tMid = smoothstep(-0.10, 0.32, ndlRaw);
  float tHigh = smoothstep(0.46, 0.86, ndlRaw);
  float groupedDiff = mix(0.0, 0.58, tMid) + 0.42 * tHigh;
  float contLambert = max(ndlRaw, 0.0);
  float baseDiff = mix(contLambert, groupedDiff, 0.76);

  float clothWrap = clamp((ndlRaw + 0.24) / 1.24, 0.0, 1.0);
  float clothGrouped = mix(0.0, 0.64, smoothstep(-0.20, 0.32, ndlRaw))
                     + 0.36 * smoothstep(0.40, 0.88, ndlRaw);
  float clothDiff = mix(clothWrap * 0.94, clothGrouped, 0.72);
  float diffPlane = mix(baseDiff, clothDiff, clothMask);

  // F3 painterly pigment modulation in linear space (smoothly reduces to 1.0 when mipFade->0)
  float strokeVal = (brush.r - 0.5) * 2.0;
  float pigMod = 1.0 + strokeVal * 0.24 * uStrokeStrength * mipFade * mix(0.72, 1.18, tMid);
  vec3 pigTint = vec3(1.0) + (brush.a - 0.5) * vec3(0.09, 0.02, -0.07) * uStrokeStrength * mipFade;
  vec3 paintedAlbedo = max(albedo * pigMod * pigTint, vec3(0.0));

  // Exact F1 rich non-crushed shadow hierarchy
  float hemi = N.z * 0.5 + 0.5;
  vec3 ambLight = mix(uGroundColor, uSkyColor, hemi) * uAmbIntensity;
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y, 0.55));
  float shadowRelief = mix(0.76, 1.12, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.86, 0.94, 1.02), shadowMask * 0.42);
  vec3 shadowBounceLift = vec3(0.015, 0.020, 0.017) * shadowMask * shadowRelief * (1.0 - clothMask * 0.6);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.07, 1.01, 0.91), tMid * 0.55);

  // Exact F1 material-constrained specular (catches subtle impasto ridge glints via perturbed N)
  float effRough = mix(clamp(rough, 0.78, 0.96), clamp(rough * 0.62, 0.22, 0.52), goldBronzeMask);
  effRough = mix(effRough, 0.96, clothMask);
  float specGain = woodMask * 0.08 + clothMask * 0.02 + goldBronzeMask * 0.82;
  vec3 specColor = mix(vec3(0.030), mix(albedo * 1.15, vec3(1.0, 0.86, 0.62), 0.38), goldBronzeMask);

  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor);

  vec3 col = paintedAlbedo * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + shadowBounceLift
           + (paintedAlbedo * (1.0 - metal * 0.85) * diffPlane * litGlaze + sunSpec)
             * uSunColor * uSunIntensity;

  // Exact F1 local warm point lamp with impasto-perturbed N & paintedAlbedo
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

    col += (paintedAlbedo * (1.0 - metal * 0.85) * pDiff * pGlaze + pSpec)
         * uLampColor * (uLampIntensity * atten);
  }

  fragColor = vec4(linToSrgb(aces(col * uExposure)), 1.0);
}
