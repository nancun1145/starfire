#version 300 es
precision highp float;

// Starfire Experiment H4b (T8: Orbital Space Elevator — 10-Segment Instancing & Dual-Cascade Shadows)
// True 3D Ray-Sphere Home Planet + World-Locked 3D Starfield
// Preserved directly from H4's verified wrapped-textureGrad planet shader:
//   - Exact angular horizon elevation handles both low-orbit (|oc|/R ~ 1.05) and 10-segment high-orbit (|oc|/R ~ 1.13)
//   - Wrapped dFdx/dFdy textureGrad eliminates longitude wrap seam completely
//   - Crisp curved blue-grey limb & atmospheric halo responding to uSunDirWorld
//   - True 3D day/night terminator, orbital clouds, night city lights, and world-locked starfield

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uAlbedoTex;
uniform float uHasAlbedo;
uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec2 uResolution;

uniform vec3 uPlanetCenter;
uniform float uPlanetRadius;
uniform float uTime;
uniform float uRotY;
uniform float uTilt;
uniform vec3 uSunDirWorld;
uniform float uIsOcean;
uniform float uCityIntensity;
uniform vec3 uAtmoHaloRgb;
uniform vec3 uRimRgb;
uniform vec3 uNightCityTint;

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

float fbm3(vec3 p) {
  float v = 0.0;
  v += 0.52 * vnoise3(p);
  v += 0.26 * vnoise3(p * 2.06 + vec3(3.1, 7.4, 2.7));
  v += 0.14 * vnoise3(p * 4.18 + vec3(11.3, 1.9, 6.2));
  v += 0.08 * vnoise3(p * 8.31 + vec3(5.7, 13.1, 9.4));
  return v;
}

vec3 invTiltAndRot(vec3 v, float tilt, float rotY) {
  float ct = cos(tilt);
  float st = sin(tilt);
  vec3 t = vec3(v.x, v.y * ct + v.z * st, -v.y * st + v.z * ct);
  float cr = cos(rotY);
  float sr = sin(rotY);
  return vec3(t.x * cr - t.z * sr, t.y, t.x * sr + t.z * cr);
}

float landSignalFromAlbedo(vec3 c) {
  return max(c.g - c.b * 0.92, c.r - c.b * 0.86);
}

vec3 evalStarfield3D(vec3 dir, float starZone, float isOcean) {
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

  // Layer 1: crisp subtle background starfield (world-locked 3D cube projection)
  vec2 cell1 = floor(cpx / 18.0);
  vec2 local1 = fract(cpx / 18.0) * 18.0;
  float h1 = hash31(vec3(cell1, faceId * 7.3 + 3.1));
  if (h1 > 0.52) {
    vec2 starPos1 = vec2(2.5 + fract(h1 * 37.3) * 13.0, 2.5 + fract(h1 * 91.7) * 13.0);
    float d1 = length(local1 - starPos1);
    float isPx1 = 1.0 - smoothstep(0.32, 1.00, d1);
    float mag1 = smoothstep(0.52, 0.98, h1);
    float tw1 = 0.84 + 0.16 * sin(uTime * 0.62831853 * (2.0 + floor(fract(h1 * 53.0) * 3.0)) + h1 * 42.0);
    vec3 col1 = mix(vec3(0.74, 0.86, 1.0), mix(vec3(1.0, 0.93, 0.78), vec3(0.84, 0.96, 1.0), isOcean), fract(h1 * 17.9));
    spaceCol += col1 * isPx1 * mag1 * tw1 * 0.56 * starZone;
  }

  // Layer 2: sparse primary navigation stars
  vec2 shifted = cpx + vec2(17.0, 29.0);
  vec2 cell2 = floor(shifted / 48.0);
  vec2 local2 = fract(shifted / 48.0) * 48.0;
  float h2 = hash31(vec3(cell2, faceId * 13.1 + 9.7));
  if (h2 > 0.72) {
    vec2 starPos2 = vec2(5.0 + fract(h2 * 43.1) * 38.0, 5.0 + fract(h2 * 83.9) * 38.0);
    vec2 dv2 = abs(local2 - starPos2);
    float core2 = 1.0 - smoothstep(0.32, 1.10, length(dv2));
    float cross2 = (exp(-dv2.x * 1.15) * exp(-dv2.y * 4.0) + exp(-dv2.y * 1.15) * exp(-dv2.x * 4.0)) * 0.20 * step(0.88, h2);
    float tw2 = 0.88 + 0.12 * sin(uTime * 0.62831853 * (2.0 + floor(fract(h2 * 29.0) * 2.0)) + h2 * 31.0);
    vec3 col2 = mix(vec3(0.82, 0.92, 1.0), mix(vec3(1.0, 0.94, 0.82), vec3(0.88, 0.98, 1.0), isOcean), fract(h2 * 23.3));
    spaceCol += col2 * min(1.0, core2 + cross2) * tw2 * 0.74 * starZone;
  }

  return spaceCol;
}

void main() {
  vec2 spx = floor(vUv * uResolution);
  float bayer = bayer4(spx);
  float isOcean = clamp(uIsOcean, 0.0, 1.0);
  vec3 sunDir = normalize(uSunDirWorld);

  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rayDir = normalize(uCamFwd + uCamRight * (ndc.x * uAspect * uTanHalfFov) + uCamUp * (ndc.y * uTanHalfFov));

  vec3 oc = uCamPos - uPlanetCenter;
  float R = uPlanetRadius;
  float camDist = length(oc);
  vec3 upPlanet = oc / max(camDist, 1e-4);

  // Exact ray-sphere intersection
  float b = dot(oc, rayDir);
  float c = dot(oc, oc) - R * R;
  float disc = b * b - c;

  // Angular elevation above the curved planet horizon (works robustly in low orbit |oc|/R ~ 1.04 and 10-seg high orbit |oc|/R ~ 1.13!)
  float sinAlphaH = clamp(R / max(camDist, R + 1e-3), 0.0, 0.99995);
  float cosAlphaH = sqrt(max(1.0 - sinAlphaH * sinAlphaH, 0.0));
  float alphaH = asin(sinAlphaH);
  float alpha = acos(clamp(dot(rayDir, -upPlanet), -1.0, 1.0));
  float elevAngle = alpha - alphaH; // < 0 inside planet disk, 0 at limb, > 0 above horizon

  // Exact tangent surface normal along the horizon in this ray's azimuth
  vec3 horizVec = rayDir - upPlanet * dot(rayDir, upPlanet);
  float hLen = length(horizVec);
  vec3 horizDir = (hLen > 1e-5) ? (horizVec / hLen) : normalize(vec3(upPlanet.z, 0.0, -upPlanet.x) + vec3(1e-4, 0.0, 0.0));
  vec3 limbNorm = normalize(upPlanet * sinAlphaH + horizDir * cosAlphaH);
  float limbSun = clamp(dot(limbNorm, sunDir) * 0.74 + 0.36, 0.06, 1.0);
  // Subtle blue-grey orbital atmosphere tint (aligned with H4/H4b bone-white / dark-graphite palette)
  vec3 atmoTint = mix(uAtmoHaloRgb, vec3(0.54, 0.68, 0.84), 0.28);

  // Stars emerge cleanly above the bright limb haze
  float starZone = smoothstep(0.016, 0.072, elevAngle);
  vec3 spaceCol = evalStarfield3D(rayDir, starZone, isOcean);

  if (disc < 0.0) {
    float elevPos = max(0.0, elevAngle);
    // Crisp curved atmospheric halo hugging the limb and fading smoothly into deep space
    float haloCore = exp(-elevPos / 0.0165) * 0.82;
    float haloOuter = exp(-elevPos / 0.0520) * 0.16;
    float halo = (haloCore + haloOuter) * smoothstep(0.32, 0.0, elevPos);
    vec3 outCol = spaceCol + atmoTint * halo * limbSun;
    outCol += (bayer - 0.5) * (1.5 / 255.0);
    fragColor = vec4(clamp(outCol, 0.0, 1.0), 1.0);
    return;
  }

  float tHit = -b - sqrt(disc);
  if (tHit <= 0.0) {
    fragColor = vec4(spaceCol, 1.0);
    return;
  }

  vec3 hitPos = uCamPos + rayDir * tHit;
  vec3 n = normalize(hitPos - uPlanetCenter);
  vec3 viewDir = -rayDir;
  vec3 sn = normalize(invTiltAndRot(n, uTilt, uRotY));

  float lon = atan(sn.x, sn.z);
  float lat = asin(clamp(sn.y, -1.0, 1.0));
  vec2 eqUv = vec2(fract(lon / (2.0 * 3.14159265) + 0.5), clamp(0.5 - lat / 3.14159265, 0.002, 0.998));

  vec3 surfCol;
  float isLand;
  float isIce;
  float habitable;
  float coastWeight;

  if (uHasAlbedo > 0.5) {
    vec2 eqDdx = dFdx(eqUv);
    vec2 eqDdy = dFdy(eqUv);
    if (abs(eqDdx.x) > 0.5) eqDdx.x -= sign(eqDdx.x);
    if (abs(eqDdy.x) > 0.5) eqDdy.x -= sign(eqDdy.x);
    surfCol = textureGrad(uAlbedoTex, eqUv, eqDdx, eqDdy).rgb;
    float minC = min(surfCol.r, min(surfCol.g, surfCol.b));
    float polarMask = smoothstep(0.76, 0.88, abs(sn.y));
    isIce = max(smoothstep(0.60, 0.78, minC), polarMask * smoothstep(0.45, 0.65, minC));

    if (isOcean < 0.5) {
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
    } else {
      isLand = 0.0;
      float cyanRatio = surfCol.g / max(surfCol.b, 0.05);
      float coralShelf = smoothstep(0.30, 0.56, surfCol.g) * smoothstep(0.58, 0.84, cyanRatio);
      float nonIce = (1.0 - smoothstep(0.52, 0.70, surfCol.r)) * (1.0 - polarMask);
      habitable = coralShelf * nonIce;
      coastWeight = habitable * smoothstep(0.42, 0.72, surfCol.g);
    }
  } else {
    float elev = fbm3(sn * 2.55 + vec3(1.4, -0.8, 2.1));
    float detail = fbm3(sn * 6.8 + vec3(8.2, 3.3, -4.1));
    float seaLevel = mix(0.515, 0.685, isOcean);
    isLand = smoothstep(seaLevel - 0.02, seaLevel + 0.025, elev);
    isIce = smoothstep(0.79, 0.90, abs(sn.y) + (detail - 0.5) * 0.14);
    vec3 landSeaCol = mix(vec3(0.04, 0.15, 0.34), vec3(0.11, 0.40, 0.54), smoothstep(seaLevel - 0.16, seaLevel, elev));
    vec3 landGeoCol = mix(vec3(0.22, 0.44, 0.26), vec3(0.52, 0.46, 0.32), smoothstep(seaLevel + 0.05, seaLevel + 0.20, elev + detail * 0.09));
    landGeoCol = mix(landGeoCol, vec3(0.82, 0.85, 0.88), smoothstep(seaLevel + 0.22, seaLevel + 0.34, elev));
    vec3 surfLand = mix(landSeaCol, landGeoCol, isLand);
    vec3 surfOcean = mix(vec3(0.03, 0.12, 0.28), vec3(0.07, 0.32, 0.48), smoothstep(0.34, 0.56, elev));
    surfOcean = mix(surfOcean, vec3(0.14, 0.62, 0.70), smoothstep(0.56, 0.70, elev));
    surfCol = mix(surfLand, surfOcean, isOcean);
    surfCol = mix(surfCol, vec3(0.88, 0.93, 0.96), isIce);
    coastWeight = smoothstep(seaLevel - 0.01, seaLevel + 0.04, elev) * (1.0 - smoothstep(seaLevel + 0.05, seaLevel + 0.14, elev));
    habitable = mix(isLand * (1.0 - isIce), smoothstep(0.54, 0.70, elev) * (1.0 - isIce), isOcean);
    if (isOcean > 0.5) isLand = 0.0;
  }

  // Gentle orbital atmospheric desaturation so the blue-grey planet supports the hero elevator palette
  float surfLum = dot(surfCol, vec3(0.299, 0.587, 0.114));
  surfCol = mix(surfCol, vec3(surfLum * 0.86, surfLum * 0.96, surfLum * 1.12), 0.24);

  // Orbital cloud deck with sun-offset cloud shadows
  vec3 snCloud = normalize(invTiltAndRot(n, uTilt, uRotY + 0.04));
  float latJet = sin(snCloud.y * 5.4) * 0.34;
  vec3 cWarp = vec3(
    fbm3(snCloud * 2.3 + vec3(4.1, 1.3, 2.7)) - 0.5,
    fbm3(snCloud * 2.3 + vec3(-2.8, 5.4, 1.9)) - 0.5,
    fbm3(snCloud * 2.3 + vec3(1.7, -3.6, 6.2)) - 0.5
  );
  vec3 cPos = snCloud + cWarp * 0.42 + vec3(latJet * snCloud.z, 0.0, -latJet * snCloud.x) * 0.28;
  float cMacro = fbm3(vec3(cPos.x * 2.7, cPos.y * 4.2, cPos.z * 2.7) + vec3(2.3, 0.5, 5.9));
  float cWisp = fbm3(cPos * 8.0 + vec3(-3.1, 2.7, 4.4));
  float cloudDensity = cMacro * 0.68 + cWisp * 0.32;
  float cloudMax = mix(0.72, 0.58, isOcean);
  float cloudCov = smoothstep(0.50, 0.76, cloudDensity) * cloudMax;

  vec3 sunInCloud = normalize(invTiltAndRot(sunDir, uTilt, uRotY + 0.04));
  vec3 cPosShadow = cPos - sunInCloud * 0.022;
  float cShMacro = fbm3(vec3(cPosShadow.x * 2.7, cPosShadow.y * 4.2, cPosShadow.z * 2.7) + vec3(2.3, 0.5, 5.9));
  float cloudShadow = smoothstep(0.51, 0.76, cShMacro) * cloudMax;

  // Accurate day/night terminator driven strictly by uSunDirWorld
  float ndotl = dot(n, sunDir);
  float dayLit = smoothstep(-0.08, 0.18, ndotl);
  float diffuse = max(ndotl, 0.0);
  vec3 halfV = normalize(sunDir + viewDir);
  float waterSpecMask = (1.0 - isLand) * (1.0 - isIce) * (1.0 - cloudCov * 0.85);
  float spec = pow(max(dot(n, halfV), 0.0), 30.0) * waterSpecMask * dayLit * mix(0.32, 0.40, isOcean);

  float surfLight = 0.036 + 1.02 * pow(diffuse, 0.90) * dayLit;
  vec3 litSurf = surfCol * surfLight * (1.0 - cloudShadow * 0.28) + vec3(0.84, 0.92, 1.0) * spec;

  vec3 cloudDay = mix(vec3(0.92, 0.95, 0.98), vec3(0.88, 0.95, 0.99), isOcean * 0.45);
  vec3 cloudNight = vec3(0.028, 0.052, 0.115);
  vec3 cloudCol = mix(cloudNight, cloudDay, smoothstep(-0.10, 0.24, ndotl));
  vec3 col = mix(litSurf, cloudCol, cloudCov);

  // Subtle warm-amber/slate terminator twilight band
  float twilight = exp(-pow((ndotl + 0.01) * 8.4, 2.0));
  vec3 twilightCol = mix(vec3(0.16, 0.085, 0.04), vec3(0.08, 0.14, 0.22), isOcean * 0.72);
  col += twilightCol * twilight * (0.28 + 0.72 * cloudCov);

  // Nightside civilization city lights
  float nightMask = smoothstep(0.02, -0.18, ndotl);
  if (nightMask > 0.001 && habitable > 0.01) {
    float regionMask = smoothstep(0.42, 0.72, fbm3(sn * 6.5 + vec3(3.4, -2.1, 7.8)));
    float hubCoarse = smoothstep(0.64, 0.86, vnoise3(sn * 26.0 + vec3(4.1, 8.7, 1.9)));
    float hubFine = smoothstep(0.73, 0.92, vnoise3(sn * 62.0 + vec3(13.2, 2.5, 9.8)));
    float cityPattern = clamp(hubCoarse * 0.65 + hubFine * 0.85, 0.0, 1.0) * (0.42 + 0.58 * regionMask);
    float cityDot = (cityPattern * 0.72 + coastWeight * (hubCoarse * 0.55 + hubFine * 0.95) * 0.88) * habitable;
    cityDot *= (1.0 - cloudCov * 0.62);
    vec3 cityHot = mix(vec3(1.0, 0.92, 0.64), vec3(0.65, 1.0, 0.98), isOcean);
    vec3 cityTint = mix(uNightCityTint, cityHot, hubFine);
    col += cityTint * clamp(cityDot, 0.0, 1.0) * nightMask * clamp(uCityIntensity, 0.0, 1.5);
  }

  // Crisp blue-grey Fresnel atmospheric limb scatter
  float ndotv = max(dot(n, viewDir), 0.0);
  float fresnel = pow(1.0 - ndotv, 2.8);
  float rimSun = 0.14 + 0.88 * smoothstep(-0.28, 0.58, ndotl);
  vec3 rimTint = mix(uRimRgb, vec3(0.56, 0.72, 0.88), 0.25);
  col = mix(col, rimTint * 0.82 * rimSun, fresnel * 0.34);
  col += rimTint * fresnel * rimSun * 0.78;

  // Seamless anti-aliased limb edge transition matching the miss-side atmospheric halo
  float limbEdgeWidth = max(0.0026, fwidth(elevAngle) * 2.0);
  float limbAA = smoothstep(0.0, limbEdgeWidth, -elevAngle);
  vec3 edgeAtmoCol = spaceCol + atmoTint * 0.98 * limbSun;
  col = mix(edgeAtmoCol, col, limbAA);

  col += (bayer - 0.5) * (1.8 / 255.0);
  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
