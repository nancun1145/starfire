#version 300 es
precision highp float;

// Starfire H5e (Optimization A) — Split-Variant Float64-Derived Real-Time Ray-Sphere
// Planet, Atmosphere, 3D World-Locked Starfield, and Optional Global L0 Optical Tether Shader.
//
// Faithful modular derivative of /exp_elevator_h5b/web/shaders/planet_orbit_h5b.frag.glsl
// supporting compile-time #define guards injected immediately after `#version 300 es`:
//   - H5E_HAS_ALBEDO_TEX (default 1):
//       1 -> Strips the 5-octave procedural terrain fallback (`fbm3_3` + `fbm3_2`) so ANGLE
//            D3D11/FXC never compiles or inlines dead procedural terrain code when
//            `planet_albedo_land.webp` is bound.
//       0 -> Lightweight procedural-only fallback (no albedo texture sampling).
//   - H5E_ENABLE_GLOBAL_TETHER (default 1):
//       1 -> `planet_orbit_h5e_display` (Tier 1 Global Display-Enhanced with optical tether
//            line & 3 sunlit pinpoint glints).
//       0 -> `planet_orbit_h5e_true_geo` (True Geometric / Tier 2 / Tier 3 planet backdrop,
//            completely stripping `addPinpointGlint()` and the 55-line tether overlay).
//
// Visual Parity Guarantee: 100% mathematically identical output (MAE = 0.000, max_rgb_diff = 0)
// vs `planet_orbit_h5b.frag.glsl` in both `display_enhanced` and `true_geometric` modes.

#ifndef H5E_HAS_ALBEDO_TEX
#define H5E_HAS_ALBEDO_TEX 1
#endif

#ifndef H5E_ENABLE_GLOBAL_TETHER
#define H5E_ENABLE_GLOBAL_TETHER 1
#endif

in vec2 vUv;
out vec4 fragColor;

#if H5E_HAS_ALBEDO_TEX
uniform sampler2D uAlbedoTex;
#endif
uniform float uHasAlbedo;

uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec2 uResolution;

// Float64-precomputed O(1) planet sphere & horizon uniforms (in R_p units)
uniform vec3 uOcNorm;
uniform float uCNorm;
uniform vec3 uUpPlanet;
uniform float uSinAh;
uniform float uCosAh;
uniform float uAlphaH;
uniform float uScaleHalo;
uniform mat3 uWorldToPlanetMat;

// Lighting, surface & atmosphere controls
uniform vec3 uSunDirWorld;
uniform vec3 uAtmoHaloRgb;
uniform vec3 uRimRgb;
uniform vec3 uNightCityTint;
uniform float uCityIntensity;
uniform float uCloudOpacity;
uniform float uDesatAmount;
uniform float uHorizonAtmoGain;
uniform float uTime;

#if H5E_ENABLE_GLOBAL_TETHER
// Optional Global L0 Display-Enhanced Optical Tether & 3 Pinpoint Glints
uniform float uDrawGlobalTether;
uniform vec2 uTetherP0Px;
uniform vec2 uTetherP1Px;
uniform vec2 uTetherSMinMax;
uniform vec2 uTetherDMinMax;
uniform float uTetherPxWidth;
uniform float uSunOnRight;
uniform vec4 uGlint0; // Anchor 0 km:    xy = top-down px, z = coreRadiusPx (<0 hidden), w = spikeLenPx
uniform vec4 uGlint1; // LEO 842 km:     xy = top-down px, z = coreRadiusPx (<0 hidden), w = spikeLenPx
uniform vec4 uGlint2; // GEO 35,786 km:  xy = top-down px, z = coreRadiusPx (<0 hidden), w = spikeLenPx
#endif

const float PI = 3.14159265359;
const float TWO_PI = 6.28318530718;
#if H5E_ENABLE_GLOBAL_TETHER
const float Y_GEO_RP = 35786.0 / 6378.0;
const float Y_CW_RP = 62000.0 / 6378.0;
#endif

float bayer2(float a, float b) {
  return 2.0 * a + 3.0 * b - 4.0 * a * b;
}

float bayer4(vec2 px) {
  vec2 p = mod(floor(px), 4.0);
  float x0 = mod(p.x, 2.0);
  float y0 = mod(p.y, 2.0);
  float x1 = floor(p.x * 0.5);
  float y1 = floor(p.y * 0.5);
  return (4.0 * bayer2(x0, y0) + bayer2(x1, y1) + 0.5) / 16.0;
}

float hash31(vec3 p) {
  p = fract(p * vec3(443.897, 441.423, 437.195));
  p += dot(p, p.yzx + 19.19);
  return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
  vec3 i = floor(p);
  vec3 f = fract(p);
  vec3 u = f * f * (3.0 - 2.0 * f);
  float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
  float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
  float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
  float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
  float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
  float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
  float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
  float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
  float nx00 = mix(n000, n100, u.x);
  float nx10 = mix(n010, n110, u.x);
  float nx01 = mix(n001, n101, u.x);
  float nx11 = mix(n011, n111, u.x);
  return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

float fbm3_2(vec3 p) {
  float v = 0.52 * vnoise3(p);
  v += 0.26 * vnoise3(p * 2.06 + vec3(3.1, 7.4, 2.7));
  return v;
}

float fbm3_3(vec3 p) {
  float v = 0.52 * vnoise3(p);
  v += 0.26 * vnoise3(p * 2.06 + vec3(3.1, 7.4, 2.7));
  v += 0.14 * vnoise3(p * 4.18 + vec3(11.3, 1.9, 6.2));
  return v;
}

#if H5E_HAS_ALBEDO_TEX
float landSignalFromAlbedo(vec3 c) {
  return max(c.g - c.b * 0.92, c.r - c.b * 0.86);
}
#endif

vec3 evalStarfield3D(vec3 dir, float starZone) {
  float bandAxis = dot(dir, normalize(vec3(-0.34, 0.82, 0.28)));
  float band = exp(-pow((bandAxis + 0.06) * 3.8, 2.0));
  vec3 spaceCol = mix(vec3(0.007, 0.013, 0.030), vec3(0.017, 0.030, 0.058), band * 0.58);

  if (starZone <= 0.001) return spaceCol;

  vec3 ad = abs(dir);
  vec2 faceUv;
  float faceId;
  if (ad.x >= ad.y && ad.x >= ad.z) {
    faceUv = dir.yz / max(ad.x, 1e-4);
    faceId = dir.x > 0.0 ? 1.0 : 2.0;
  } else if (ad.y >= ad.x && ad.y >= ad.z) {
    faceUv = dir.xz / max(ad.y, 1e-4);
    faceId = dir.y > 0.0 ? 3.0 : 4.0;
  } else {
    faceUv = dir.xy / max(ad.z, 1e-4);
    faceId = dir.z > 0.0 ? 5.0 : 6.0;
  }

  vec2 cpx = (faceUv * 0.5 + 0.5) * 1440.0;

  // Layer 1: crisp world-locked background starfield
  vec2 cell1 = floor(cpx / 18.0);
  vec2 local1 = cpx - cell1 * 18.0;
  float h1 = hash31(vec3(cell1, faceId * 7.3 + 3.1));
  if (h1 > 0.52) {
    vec2 starPos1 = vec2(2.5 + fract(h1 * 37.3) * 13.0, 2.5 + fract(h1 * 91.7) * 13.0);
    float d1 = length(local1 - starPos1);
    float isPx1 = 1.0 - smoothstep(0.32, 1.05, d1);
    float mag1 = smoothstep(0.52, 0.98, h1);
    float tw1 = 0.84 + 0.16 * sin(uTime * 0.62831853 * (2.0 + floor(fract(h1 * 53.0) * 3.0)) + h1 * 42.0);
    vec3 col1 = mix(vec3(0.74, 0.86, 1.0), vec3(1.0, 0.93, 0.78), fract(h1 * 17.9));
    spaceCol += col1 * (isPx1 * mag1 * tw1 * 0.56 * starZone);
  }

  // Layer 2: sparse primary navigation stars
  vec2 shifted = cpx + vec2(17.0, 29.0);
  vec2 cell2 = floor(shifted / 48.0);
  vec2 local2 = shifted - cell2 * 48.0;
  float h2 = hash31(vec3(cell2, faceId * 13.1 + 9.7));
  if (h2 > 0.72) {
    vec2 starPos2 = vec2(5.0 + fract(h2 * 43.1) * 38.0, 5.0 + fract(h2 * 83.9) * 38.0);
    vec2 dv2 = abs(local2 - starPos2);
    float core2 = 1.0 - smoothstep(0.32, 1.15, length(dv2));
    float cross2 = (exp(-dv2.x * 1.15) * exp(-dv2.y * 4.0) + exp(-dv2.y * 1.15) * exp(-dv2.x * 4.0)) * 0.20 * step(0.88, h2);
    float tw2 = 0.88 + 0.12 * sin(uTime * 0.62831853 * (2.0 + floor(fract(h2 * 29.0) * 2.0)) + h2 * 31.0);
    vec3 col2 = mix(vec3(0.82, 0.92, 1.0), vec3(1.0, 0.94, 0.82), fract(h2 * 23.3));
    spaceCol += col2 * (min(1.0, core2 + cross2) * tw2 * 0.74 * starZone);
  }

  return spaceCol;
}

#if H5E_ENABLE_GLOBAL_TETHER
vec3 addPinpointGlint(vec3 col, vec2 pPx, vec4 glint, vec3 rgb, float intensity, float scaleRes) {
  if (glint.z <= 0.0) return col;
  vec2 d = pPx - glint.xy;
  float rCore = max(glint.z, 0.5);
  float spikeLen = glint.w;
  float maxReach = max(rCore * 5.0, spikeLen * 2.5) + 4.0;
  if (abs(d.x) > maxReach || abs(d.y) > maxReach) return col;

  float rr = length(d);
  float glow = exp(-0.5 * (rr / rCore) * (rr / rCore)) * intensity;
  if (spikeLen > 0.5) {
    float spikeDen = max(spikeLen * 0.48, 0.25);
    float perpVar = max(1.0 * scaleRes, 0.35);
    float spikeH = exp(-abs(d.x) / spikeDen) * exp(-(d.y * d.y) / perpVar);
    float spikeV = exp(-abs(d.y) / spikeDen) * exp(-(d.x * d.x) / perpVar);
    glow = clamp(glow + (spikeH + spikeV) * 0.42 * intensity, 0.0, 1.2);
  }
  return clamp(col + rgb * glow, 0.0, 1.0);
}
#endif

void main() {
  vec2 spx = floor(gl_FragCoord.xy);
  float bayer = bayer4(spx);
  vec3 sunDir = normalize(uSunDirWorld);

  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rayDir = normalize(
    uCamFwd +
    uCamRight * (ndc.x * uAspect * uTanHalfFov) +
    uCamUp * (ndc.y * uTanHalfFov)
  );

  // Exact O(1) float64-derived ray-sphere intersection in R_p units
  float b = dot(rayDir, uOcNorm);
  float disc = b * b - uCNorm;
  float tHit = (disc >= 0.0) ? (-b - sqrt(max(disc, 0.0))) : -1.0;
  bool isHit = (disc >= 0.0) && (tHit > 0.0);

  // High-precision angular elevation above curved horizon (stable down to tiny alphaH)
  float alpha = atan(length(cross(rayDir, -uUpPlanet)), dot(rayDir, -uUpPlanet));
  float elevAngle = alpha - uAlphaH;

  // Limb tangent sun illumination factor
  vec3 horizVec = rayDir - uUpPlanet * dot(rayDir, uUpPlanet);
  float hLen = length(horizVec);
  vec3 fb = vec3(uUpPlanet.z, 0.0, -uUpPlanet.x);
  vec3 fallbackDir = (dot(fb, fb) > 1e-8) ? normalize(fb) : vec3(1.0, 0.0, 0.0);
  vec3 horizDir = (hLen > 1e-6) ? (horizVec / hLen) : fallbackDir;
  vec3 limbNorm = normalize(uUpPlanet * uSinAh + horizDir * uCosAh);
  float limbSun = clamp(dot(limbNorm, sunDir) * 0.74 + 0.36, 0.06, 1.0);

  vec3 atmoTint = mix(uAtmoHaloRgb, vec3(0.54, 0.68, 0.84), 0.28);
  vec3 rimTint = mix(uRimRgb, vec3(0.56, 0.72, 0.88), 0.25);

  float starZone = smoothstep(0.016 * uScaleHalo, 0.072 * uScaleHalo, elevAngle);
  vec3 spaceCol = evalStarfield3D(rayDir, starZone);

  // Compute planet surface normal & equirectangular UV derivatives in uniform control flow
  vec3 n = isHit ? normalize(uOcNorm + rayDir * tHit) : limbNorm;
  vec3 sn = normalize(uWorldToPlanetMat * n);
#if H5E_HAS_ALBEDO_TEX
  float lon = atan(sn.x, sn.z);
  float lat = asin(clamp(sn.y, -1.0, 1.0));
  vec2 eqUv = vec2(fract(lon / TWO_PI + 0.5), clamp(0.5 - lat / PI, 0.002, 0.998));

  vec2 eqDdx = dFdx(eqUv);
  vec2 eqDdy = dFdy(eqUv);
  if (abs(eqDdx.x) > 0.5) eqDdx.x -= sign(eqDdx.x);
  if (abs(eqDdy.x) > 0.5) eqDdy.x -= sign(eqDdy.x);
  eqDdx = clamp(eqDdx, vec2(-0.08), vec2(0.08));
  eqDdy = clamp(eqDdy, vec2(-0.08), vec2(0.08));
#endif

  float gainH = max(uHorizonAtmoGain, 0.0);
  // Single Stage-1 calibration: keep surface Fresnel brightness while matching H4d's 1.0x miss-side outer halo onset at Cut 2
  float outerHaloGain = min(gainH, 1.0);
  float haloDecayScale = (gainH > 1.05) ? (uScaleHalo * 0.48) : uScaleHalo;
  vec3 outCol;

  if (!isHit) {
    float ep = max(0.0, elevAngle);
    float haloCore = exp(-ep / (0.0165 * haloDecayScale)) * 0.82;
    float haloOuter = exp(-ep / (0.0520 * haloDecayScale)) * 0.16;
    float halo = (haloCore + haloOuter) * (1.0 - smoothstep(0.0, 0.32 * haloDecayScale, ep)) * outerHaloGain;
    outCol = spaceCol + atmoTint * (halo * limbSun);
  } else {
    vec3 viewDir = -rayDir;

    // Surface albedo & on-the-fly coastal/ice/land masks matching H4b & planet_ray_sphere_f64.py
    vec3 surfCol;
    float isLand;
    float isIce;
    float habitable;
    float coastWeight;

#if H5E_HAS_ALBEDO_TEX
    surfCol = textureGrad(uAlbedoTex, eqUv, eqDdx, eqDdy).rgb;
    float minC = min(surfCol.r, min(surfCol.g, surfCol.b));
    float polarMask = smoothstep(0.76, 0.88, abs(sn.y));
    isIce = max(smoothstep(0.60, 0.78, minC), polarMask * smoothstep(0.45, 0.65, minC));
    float landSig = landSignalFromAlbedo(surfCol);
    isLand = smoothstep(0.02, 0.11, landSig) * (1.0 - isIce);

    vec2 du = vec2(0.0055, 0.0);
    vec2 dv = vec2(0.0, 0.0095);
    vec3 sL = textureGrad(uAlbedoTex, vec2(fract(eqUv.x - du.x), eqUv.y), eqDdx, eqDdy).rgb;
    vec3 sR = textureGrad(uAlbedoTex, vec2(fract(eqUv.x + du.x), eqUv.y), eqDdx, eqDdy).rgb;
    vec3 sU = textureGrad(uAlbedoTex, vec2(eqUv.x, clamp(eqUv.y - dv.y, 0.002, 0.998)), eqDdx, eqDdy).rgb;
    vec3 sD = textureGrad(uAlbedoTex, vec2(eqUv.x, clamp(eqUv.y + dv.y, 0.002, 0.998)), eqDdx, eqDdy).rgb;
    float nLand = (
      smoothstep(0.02, 0.11, landSignalFromAlbedo(sL)) +
      smoothstep(0.02, 0.11, landSignalFromAlbedo(sR)) +
      smoothstep(0.02, 0.11, landSignalFromAlbedo(sU)) +
      smoothstep(0.02, 0.11, landSignalFromAlbedo(sD))
    ) * 0.25;
    coastWeight = isLand * smoothstep(0.08, 0.72, 1.0 - nLand);
    habitable = isLand * (1.0 - isIce) * (1.0 - polarMask);
#else
    float elev = fbm3_3(sn * 2.55 + vec3(1.4, -0.8, 2.1));
    float detail = fbm3_2(sn * 6.8 + vec3(8.2, 3.3, -4.1));
    float seaLevel = 0.515;
    isLand = smoothstep(seaLevel - 0.02, seaLevel + 0.025, elev);
    isIce = smoothstep(0.79, 0.90, abs(sn.y) + (detail - 0.5) * 0.14);
    vec3 landSeaCol = mix(vec3(0.04, 0.15, 0.34), vec3(0.11, 0.40, 0.54), smoothstep(seaLevel - 0.16, seaLevel, elev));
    vec3 landGeoCol = mix(vec3(0.22, 0.44, 0.26), vec3(0.52, 0.46, 0.32), smoothstep(seaLevel + 0.05, seaLevel + 0.20, elev + detail * 0.09));
    surfCol = mix(landSeaCol, landGeoCol, isLand);
    surfCol = mix(surfCol, vec3(0.88, 0.93, 0.96), isIce);
    coastWeight = smoothstep(seaLevel - 0.01, seaLevel + 0.04, elev) * (1.0 - smoothstep(seaLevel + 0.05, seaLevel + 0.14, elev));
    habitable = isLand * (1.0 - isIce);
#endif

    // Orbital atmospheric desaturation
    float surfLum = dot(surfCol, vec3(0.299, 0.587, 0.114));
    vec3 desatCol = vec3(surfLum * 0.86, surfLum * 0.96, surfLum * 1.12);
    surfCol = mix(surfCol, desatCol, clamp(uDesatAmount, 0.0, 1.0));

    // Orbital cloud deck (exact 0.04 rad planet-Y offset & 3-octave FBM from planet_ray_sphere_f64.py)
    const float cRot = 0.99920010666; // cos(0.04)
    const float sRot = 0.03998933418; // sin(0.04)
    vec3 snC = vec3(
      sn.x * cRot - sn.z * sRot,
      sn.y,
      sn.x * sRot + sn.z * cRot
    );
    float latJet = sin(snC.y * 5.4) * 0.34;
    vec3 cWarp = vec3(
      fbm3_3(snC * 2.3 + vec3(4.1, 1.3, 2.7)) - 0.5,
      fbm3_3(snC * 2.3 + vec3(-2.8, 5.4, 1.9)) - 0.5,
      fbm3_3(snC * 2.3 + vec3(1.7, -3.6, 6.2)) - 0.5
    );
    vec3 cPos = snC + cWarp * 0.42 + vec3(latJet * snC.z, 0.0, -latJet * snC.x) * 0.28;
    float cMacro = fbm3_3(vec3(cPos.x * 2.7, cPos.y * 4.2, cPos.z * 2.7) + vec3(2.3, 0.5, 5.9));
    float cWisp = fbm3_2(cPos * 8.0 + vec3(-3.1, 2.7, 4.4));
    float cloudCov = smoothstep(0.50, 0.76, cMacro * 0.68 + cWisp * 0.32) * uCloudOpacity;

    vec3 sunInP = uWorldToPlanetMat * sunDir;
    vec3 sunInC = vec3(
      sunInP.x * cRot - sunInP.z * sRot,
      sunInP.y,
      sunInP.x * sRot + sunInP.z * cRot
    );
    vec3 cPosSh = cPos - sunInC * 0.022;
    float cShMacro = fbm3_2(vec3(cPosSh.x * 2.7, cPosSh.y * 4.2, cPosSh.z * 2.7) + vec3(2.3, 0.5, 5.9));
    float cloudShadow = smoothstep(0.51, 0.76, cShMacro) * uCloudOpacity;

    // Day/night terminator strictly driven by uSunDirWorld
    float ndotl = dot(n, sunDir);
    float dayLit = smoothstep(-0.08, 0.18, ndotl);
    float diffuse = max(ndotl, 0.0);
    vec3 halfV = normalize(sunDir + viewDir);
    float waterSpecMask = (1.0 - isLand) * (1.0 - isIce) * (1.0 - cloudCov * 0.85);
    float spec = pow(max(dot(n, halfV), 0.0), 30.0) * waterSpecMask * dayLit * 0.32;

    float diffExp = (gainH <= 1.05) ? 0.90 : 0.58;
    float surfLight = 0.036 + 1.02 * pow(diffuse, diffExp) * dayLit * (1.0 + 0.25 * (gainH - 1.0));
    vec3 litSurf = surfCol * (surfLight * (1.0 - cloudShadow * 0.28)) + vec3(0.84, 0.92, 1.0) * spec;

    vec3 cloudDay = vec3(0.92, 0.95, 0.98);
    vec3 cloudNight = vec3(0.028, 0.052, 0.115);
    vec3 cloudCol = mix(cloudNight, cloudDay, smoothstep(-0.10, 0.24, ndotl));
    vec3 col = mix(litSurf, cloudCol, cloudCov);

    // Warm twilight terminator band
    float twilight = exp(-pow((ndotl + 0.01) * 8.4, 2.0));
    col += vec3(0.16, 0.085, 0.04) * (twilight * (0.28 + 0.72 * cloudCov));

    // Nightside coastal city lights (strict GLSL ES 3.00 edge0 < edge1)
    float nightMask = 1.0 - smoothstep(-0.18, 0.02, ndotl);
    if (nightMask > 0.001 && habitable > 0.01 && uCityIntensity > 0.0) {
      float reg = smoothstep(0.42, 0.72, fbm3_2(sn * 6.5 + vec3(3.4, -2.1, 7.8)));
      float hubC = smoothstep(0.64, 0.86, vnoise3(sn * 26.0 + vec3(4.1, 8.7, 1.9)));
      float hubF = smoothstep(0.73, 0.92, vnoise3(sn * 62.0 + vec3(13.2, 2.5, 9.8)));
      float cPat = clamp(hubC * 0.65 + hubF * 0.85, 0.0, 1.0) * (0.42 + 0.58 * reg);
      float cDot = (cPat * 0.72 + coastWeight * (hubC * 0.55 + hubF * 0.95) * 0.88) * habitable;
      cDot = clamp(cDot * (1.0 - cloudCov * 0.62), 0.0, 1.0);
      vec3 cTint = mix(uNightCityTint, vec3(1.0, 0.92, 0.64), hubF);
      col += cTint * (cDot * nightMask * clamp(uCityIntensity, 0.0, 1.5));
    }

    // Fresnel atmospheric rim
    float ndotv = max(dot(n, viewDir), 0.0);
    float fresExp = (gainH <= 1.05) ? 2.8 : 2.2;
    float fresnel = pow(1.0 - ndotv, fresExp);
    float rimSun = 0.14 + 0.88 * smoothstep(-0.28, 0.58, ndotl);
    col = mix(col, rimTint * (0.82 * rimSun * gainH), fresnel * 0.34);
    col += rimTint * (fresnel * rimSun * 0.78 * gainH);

    // Anti-aliased limb edge transition matching miss-side halo (C0-continuous at elevAngle == 0)
    float pxRad = (2.0 * uTanHalfFov) / max(uResolution.y, 1.0);
    float limbW = max(0.0022 * haloDecayScale, pxRad * 2.0);
    float limbAA = smoothstep(0.0, limbW, -elevAngle);
    vec3 edgeAtmo = spaceCol + atmoTint * (0.98 * limbSun * outerHaloGain);
    outCol = mix(edgeAtmo, col, limbAA);
  }

#if H5E_ENABLE_GLOBAL_TETHER
  // Optional Global L0 Display-Enhanced Optical Tether & 3 Pinpoint Glints
  // Exact port of composite_global_tether_overlay() from build_and_render_h5.py
  if (uDrawGlobalTether > 0.5) {
    vec2 pPx = vec2(gl_FragCoord.x, uResolution.y - gl_FragCoord.y);
    float scaleRes = uResolution.y / 720.0;
    float planetDepthRp = isHit ? tHit : 1e9;

    if (uTetherPxWidth > 0.05) {
      vec2 seg = uTetherP1Px - uTetherP0Px;
      float segLen2 = dot(seg, seg) + 1e-12;
      float tParam = dot(pPx - uTetherP0Px, seg) / segLen2;
      bool onSeg = (tParam >= 0.0) && (tParam <= 1.0);
      float tClamped = clamp(tParam, 0.0, 1.0);
      vec2 closest = uTetherP0Px + tClamped * seg;

      float invSegLen = inversesqrt(segLen2);
      vec2 lineN = vec2(-seg.y * invSegLen, seg.x * invSegLen);
      if (lineN.x < 0.0) lineN = -lineN;

      float signedD = dot(pPx - closest, lineN);
      float perpD = abs(signedD);

      float sPx = mix(uTetherSMinMax.x, uTetherSMinMax.y, tClamped);
      float dPx = mix(uTetherDMinMax.x, uTetherDMinMax.y, tClamped);

      bool vis = onSeg && ((dPx <= planetDepthRp + 0.015) || (sPx < 0.02));
      if (vis) {
        float beyondGeo = clamp((sPx - Y_GEO_RP) / max(Y_CW_RP - Y_GEO_RP, 1e-3), 0.0, 1.0);
        float halfW = (uTetherPxWidth * 0.5) * (1.0 - 0.25 * beyondGeo);

        float coreSig = max(halfW * 0.65, 0.35);
        float haloSig = max(halfW * 2.4, 1.2);
        float coreAlpha = exp(-0.5 * (perpD / coreSig) * (perpD / coreSig));
        float haloAlpha = exp(-0.5 * (perpD / haloSig) * (perpD / haloSig)) * 0.24;

        float sideSign = (uSunOnRight > 0.5) ? 1.0 : -1.0;
        float litSide = clamp(0.5 + 0.5 * (signedD * sideSign) / max(halfW, 0.5), 0.0, 1.0);
        vec3 coreCol = mix(vec3(0.46, 0.56, 0.70), vec3(0.96, 0.92, 0.84), litSide);
        float fadeOuter = 1.0 - 0.32 * beyondGeo;
        vec3 haloCol = vec3(0.52, 0.72, 0.94);

        float aCore = clamp(coreAlpha * 0.92 * fadeOuter, 0.0, 1.0);
        float aHalo = clamp(haloAlpha * fadeOuter, 0.0, 1.0);
        outCol = mix(outCol, coreCol, aCore);
        outCol = clamp(outCol + haloCol * aHalo, 0.0, 1.0);
      }
    }

    // 3 Sunlit Pinpoint Glints (Anchor 0 km, LEO 842 km, GEO 35,786 km)
    outCol = addPinpointGlint(outCol, pPx, uGlint0, vec3(1.00, 0.84, 0.52), 0.72, scaleRes);
    outCol = addPinpointGlint(outCol, pPx, uGlint1, vec3(0.94, 0.86, 0.68), 0.68, scaleRes);
    outCol = addPinpointGlint(outCol, pPx, uGlint2, vec3(1.00, 0.96, 0.88), 0.95, scaleRes);
  }
#endif

  // Bayer 4x4 dithering matching H4b & planet_ray_sphere_f64.py
  outCol = clamp(outCol + (bayer - 0.5) * (1.6 / 255.0), 0.0, 1.0);
  fragColor = vec4(outCol, 1.0);
}
