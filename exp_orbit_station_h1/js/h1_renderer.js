// Starfire Experiment H1: Pure WebGL2 Multi-Pass Orbital Station Renderer
// Exposes window.H1OrbitRenderer
// Strictly T5 Radiance Cascades OFF (t5Enabled = false).
// Pipeline:
//   Pass 0  : Live 3D Ray-Sphere Home Planet + Deep Space (-> bgPlanetFbo) + Analytic Planet Depth Prepass (-> dynamic depth)
//   Pass 1  : Fixed Structure Depth Proxy (fixed_occluder_proxy.glb -> dynamic depth) & Projective/Debug Fixed Pass (-> fixedPlateFbo)
//   Pass 2  : Local 3D Dynamic Meshes (habitat_ring_dynamic.glb + cargo_shuttle_01.glb + RCS/guide lights -> dynamicFbo)
//   Pass 3  : T7 Dynamic-Layer Isolation — Structure Tensor + 8-Sector Anisotropic Kuwahara STRICTLY on dynamicFbo (0% blur on planet/plates)
//   Pass 4  : Final Scene Compositor (Planet -> Fixed 2D Painted Plates -> Cargo Patch/Shadow -> Kuwahara Dynamic 3D -> Optional Debug Layer)
(function () {
  'use strict';

  const DEG2RAD = Math.PI / 180.0;

  // =========================================================================
  // GLSL Shaders (WebGL2 / GLSL ES 3.00)
  // =========================================================================

  const QUAD_VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  const vec2 pos[4] = vec2[4](
    vec2(-1.0, -1.0),
    vec2( 1.0, -1.0),
    vec2(-1.0,  1.0),
    vec2( 1.0,  1.0)
  );
  vec2 p = pos[gl_VertexID];
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

  // Pass 0a: True 3D Perspective Ray-Sphere Home Planet + Deep Space Starfield
  // Reproduces js/world/shaders.js PLANET_SPHERE_FRAG math along true 3D camera rays.
  const PLANET_BG_FRAG = `#version 300 es
precision highp float;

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

// 3D world-locked cube-projected starfield so stars orbit cleanly between Camera A and Camera B
vec3 evalStarfield3D(vec3 dir, float starZone, float isOcean) {
  // Subtle deep-space navy gradient + faint 3D galactic band
  float bandAxis = dot(dir, normalize(vec3(-0.32, 0.85, 0.24)));
  float band = exp(-pow((bandAxis + 0.08) * 3.8, 2.0));
  vec3 spaceCol = mix(vec3(0.008, 0.015, 0.036), vec3(0.020, 0.035, 0.070), band * 0.65);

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

  // Virtual celestial grid scaled for crisp 1px pinpoints at 720p/1080p
  vec2 cpx = (faceUv * 0.5 + 0.5) * 1440.0;

  // Layer 1: subtle distant pinpoint stars on 18x18 spaced cells
  vec2 cell1 = floor(cpx / 18.0);
  vec2 local1 = fract(cpx / 18.0) * 18.0;
  float h1 = hash31(vec3(cell1, faceId * 7.3 + 3.1));
  if (h1 > 0.48) {
    vec2 starPos1 = vec2(2.5 + fract(h1 * 37.3) * 13.0, 2.5 + fract(h1 * 91.7) * 13.0);
    float d1 = length(local1 - starPos1);
    float isPx1 = 1.0 - smoothstep(0.35, 1.05, d1);
    float mag1 = smoothstep(0.48, 0.98, h1);
    float tw1 = 0.80 + 0.20 * sin(uTime * 0.62831853 * (2.0 + floor(fract(h1 * 53.0) * 3.0)) + h1 * 42.0);
    vec3 col1 = mix(vec3(0.72, 0.86, 1.0), mix(vec3(1.0, 0.93, 0.78), vec3(0.84, 0.96, 1.0), isOcean), fract(h1 * 17.9));
    spaceCol += col1 * isPx1 * mag1 * tw1 * 0.68 * starZone;
  }

  // Layer 2: sparse crisp hero stars on 46x46 spaced cells
  vec2 shifted = cpx + vec2(17.0, 29.0);
  vec2 cell2 = floor(shifted / 46.0);
  vec2 local2 = fract(shifted / 46.0) * 46.0;
  float h2 = hash31(vec3(cell2, faceId * 13.1 + 9.7));
  if (h2 > 0.68) {
    vec2 starPos2 = vec2(5.0 + fract(h2 * 43.1) * 36.0, 5.0 + fract(h2 * 83.9) * 36.0);
    vec2 dv2 = abs(local2 - starPos2);
    float core2 = 1.0 - smoothstep(0.35, 1.15, length(dv2));
    float cross2 = (exp(-dv2.x * 1.1) * exp(-dv2.y * 3.8) + exp(-dv2.y * 1.1) * exp(-dv2.x * 3.8)) * 0.24 * step(0.86, h2);
    float tw2 = 0.86 + 0.14 * sin(uTime * 0.62831853 * (2.0 + floor(fract(h2 * 29.0) * 2.0)) + h2 * 31.0);
    vec3 col2 = mix(vec3(0.80, 0.92, 1.0), mix(vec3(1.0, 0.94, 0.80), vec3(0.88, 0.98, 1.0), isOcean), fract(h2 * 23.3));
    spaceCol += col2 * min(1.0, core2 + cross2) * tw2 * 0.84 * starZone;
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
  float b = dot(oc, rayDir);
  float c = dot(oc, oc) - R * R;
  float disc = b * b - c;

  float tClosest = max(0.0, -b);
  vec3 closestOffset = oc + rayDir * tClosest;
  float closestDist = length(closestOffset);

  // Suppress starfield strictly outside outer atmospheric halo
  float starZone = smoothstep(R * 1.12, R * 1.22, closestDist);
  vec3 spaceCol = evalStarfield3D(rayDir, starZone, isOcean);

  if (disc < 0.0) {
    float distOut = max(0.0, (closestDist - R) / R);
    vec3 limbDir = normalize(closestOffset);
    float sunSide = clamp(dot(limbDir, sunDir) * 0.68 + 0.42, 0.10, 1.0);
    float halo = exp(-distOut * 13.5) * 0.84 + exp(-distOut * 5.0) * 0.15;
    vec3 outCol = spaceCol + uAtmoHaloRgb * halo * sunSide;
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
    surfCol = texture(uAlbedoTex, eqUv).rgb;
    float minC = min(surfCol.r, min(surfCol.g, surfCol.b));
    float polarMask = smoothstep(0.76, 0.88, abs(sn.y));
    isIce = max(smoothstep(0.60, 0.78, minC), polarMask * smoothstep(0.45, 0.65, minC));

    if (isOcean < 0.5) {
      float landSig = landSignalFromAlbedo(surfCol);
      isLand = smoothstep(0.02, 0.11, landSig) * (1.0 - isIce);

      vec2 du = vec2(0.0055, 0.0);
      vec2 dv = vec2(0.0, 0.0095);
      vec3 sL = texture(uAlbedoTex, vec2(fract(eqUv.x - du.x), eqUv.y)).rgb;
      vec3 sR = texture(uAlbedoTex, vec2(fract(eqUv.x + du.x), eqUv.y)).rgb;
      vec3 sU = texture(uAlbedoTex, vec2(eqUv.x, clamp(eqUv.y - dv.y, 0.002, 0.998))).rgb;
      vec3 sD = texture(uAlbedoTex, vec2(eqUv.x, clamp(eqUv.y + dv.y, 0.002, 0.998))).rgb;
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

    vec3 landSeaCol = mix(vec3(0.04, 0.15, 0.36), vec3(0.10, 0.44, 0.58), smoothstep(seaLevel - 0.16, seaLevel, elev));
    vec3 landGeoCol = mix(vec3(0.20, 0.48, 0.24), vec3(0.56, 0.48, 0.28), smoothstep(seaLevel + 0.05, seaLevel + 0.20, elev + detail * 0.09));
    landGeoCol = mix(landGeoCol, vec3(0.84, 0.86, 0.88), smoothstep(seaLevel + 0.22, seaLevel + 0.34, elev));
    vec3 surfLand = mix(landSeaCol, landGeoCol, isLand);

    vec3 surfOcean = mix(vec3(0.03, 0.12, 0.28), vec3(0.07, 0.32, 0.48), smoothstep(0.34, 0.56, elev));
    surfOcean = mix(surfOcean, vec3(0.14, 0.66, 0.72), smoothstep(0.56, 0.70, elev));

    surfCol = mix(surfLand, surfOcean, isOcean);
    surfCol = mix(surfCol, vec3(0.90, 0.95, 0.98), isIce);
    coastWeight = smoothstep(seaLevel - 0.01, seaLevel + 0.04, elev) * (1.0 - smoothstep(seaLevel + 0.05, seaLevel + 0.14, elev));
    habitable = mix(isLand * (1.0 - isIce), smoothstep(0.54, 0.70, elev) * (1.0 - isIce), isOcean);
    if (isOcean > 0.5) isLand = 0.0;
  }

  // Multi-octave swirling Coriolis cloud deck + cloud shadows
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
  float cloudMax = mix(0.75, 0.60, isOcean);
  float cloudCov = smoothstep(0.515, 0.77, cloudDensity) * cloudMax;

  vec3 sunInCloud = normalize(invTiltAndRot(sunDir, uTilt, uRotY + 0.04));
  vec3 cPosShadow = cPos - sunInCloud * 0.024;
  float cShMacro = fbm3(vec3(cPosShadow.x * 2.7, cPosShadow.y * 4.2, cPosShadow.z * 2.7) + vec3(2.3, 0.5, 5.9));
  float cloudShadow = smoothstep(0.525, 0.77, cShMacro) * cloudMax;

  // Day/night terminator + ocean specular glint
  float ndotl = dot(n, sunDir);
  float dayLit = smoothstep(-0.08, 0.16, ndotl);
  float diffuse = max(ndotl, 0.0);
  vec3 halfV = normalize(sunDir + viewDir);
  float waterSpecMask = (1.0 - isLand) * (1.0 - isIce) * (1.0 - cloudCov * 0.85);
  float spec = pow(max(dot(n, halfV), 0.0), 28.0) * waterSpecMask * dayLit * mix(0.36, 0.44, isOcean);

  float surfLight = 0.042 + 1.04 * pow(diffuse, 0.92) * dayLit;
  vec3 litSurf = surfCol * surfLight * (1.0 - cloudShadow * 0.28) + vec3(0.84, 0.94, 1.0) * spec;

  vec3 cloudDay = mix(vec3(0.98, 0.99, 1.0), vec3(0.90, 0.97, 1.0), isOcean * 0.48);
  vec3 cloudNight = vec3(0.035, 0.065, 0.14);
  vec3 cloudCol = mix(cloudNight, cloudDay, smoothstep(-0.10, 0.24, ndotl));
  vec3 col = mix(litSurf, cloudCol, cloudCov);

  // Sunset twilight band along terminator
  float twilight = exp(-pow((ndotl + 0.01) * 8.2, 2.0));
  vec3 twilightCol = mix(vec3(0.18, 0.08, 0.03), vec3(0.08, 0.14, 0.22), isOcean * 0.72);
  col += twilightCol * twilight * (0.28 + 0.72 * cloudCov);

  // Night-side city lights (warm gold for Land, bioluminescent cyan coral reefs for Ocean)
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

  // Rayleigh blue atmospheric Fresnel rim
  float ndotv = max(dot(n, viewDir), 0.0);
  float fresnel = pow(1.0 - ndotv, 3.1);
  float rimSun = 0.16 + 0.88 * smoothstep(-0.30, 0.62, ndotl);
  col += uRimRgb * fresnel * rimSun;

  // Smooth anti-aliased limb blend into outer atmospheric halo
  float distToEdge = max(0.0, 1.0 - closestDist / R);
  float limbAA = smoothstep(0.0, 0.0038, distToEdge);
  vec3 limbDirIn = normalize(closestOffset + vec3(1e-5, 0.0, 0.0));
  float limbSunIn = clamp(dot(limbDirIn, sunDir) * 0.68 + 0.42, 0.10, 1.0);
  vec3 edgeAtmoCol = spaceCol + uAtmoHaloRgb * 0.96 * limbSunIn;
  col = mix(edgeAtmoCol, col, limbAA);

  col += (bayer - 0.5) * (1.8 / 255.0);
  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

  // Pass 0b: Analytic Planet Sphere Clip-Space Depth Prepass
  const PLANET_DEPTH_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec3 uPlanetCenter;
uniform float uPlanetRadius;
uniform mat4 uViewProj;

void main() {
  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rayDir = normalize(uCamFwd + uCamRight * (ndc.x * uAspect * uTanHalfFov) + uCamUp * (ndc.y * uTanHalfFov));
  vec3 oc = uCamPos - uPlanetCenter;
  float b = dot(oc, rayDir);
  float c = dot(oc, oc) - uPlanetRadius * uPlanetRadius;
  float disc = b * b - c;
  if (disc < 0.0) {
    gl_FragDepth = 1.0;
    fragColor = vec4(0.0);
    return;
  }
  float tHit = -b - sqrt(disc);
  if (tHit <= 0.0) {
    gl_FragDepth = 1.0;
    fragColor = vec4(0.0);
    return;
  }
  vec3 hitPos = uCamPos + rayDir * tHit;
  vec4 clip = uViewProj * vec4(hitPos, 1.0);
  float ndcZ = clip.z / clip.w;
  gl_FragDepth = clamp(ndcZ * 0.5 + 0.5, 0.0, 1.0);
  fragColor = vec4(0.0);
}
`;

  // Pass 1a: Hardware Depth-Only Occluder Proxy Shader
  const DEPTH_ONLY_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
uniform mat4 uModel;
uniform mat4 uViewProj;
void main() {
  gl_Position = uViewProj * uModel * vec4(aPos, 1.0);
}
`;

  const DEPTH_ONLY_FRAG = `#version 300 es
precision highp float;
out vec4 fragColor;
void main() {
  fragColor = vec4(0.0);
}
`;

  // Pass 1b: Projective Plate Reprojection & Debug Wireframe Proxy Shader
  // Used for:
  //   - camB_unfixed (honest Camera-A plate projected onto 3D proxy viewed from Camera B -> real stretch/disocclusion failure!)
  //   - counterexample 'hub_corotating' (fixed hub & radiators erroneously spinning with the ring!)
  //   - debugLayer 'depth_proxy_wire' (color-coded proxy part inspector)
  //   - fallback when painted plates are not yet present
  const PROXY_PROJECT_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNorm;
layout(location = 2) in vec4 aColor;
layout(location = 3) in vec2 aUv;

uniform mat4 uModel;
uniform mat3 uNormalMat;
uniform mat4 uViewProj;
uniform mat4 uCamAViewProj;
uniform int uProjectRestPose; // 1 = project unrotated aPos (hub_corotating), 0 = project worldPos (camB_unfixed)

out vec3 vWorldPos;
out vec3 vWorldNorm;
out vec3 vLocalPos;
out vec4 vColor;
out float vPartId;
out vec4 vClipA;

void main() {
  vec4 worldPos = uModel * vec4(aPos, 1.0);
  vWorldPos = worldPos.xyz;
  vWorldNorm = normalize(uNormalMat * aNorm);
  vLocalPos = aPos;
  vColor = aColor;
  vPartId = aUv.y;
  vec4 projPos = (uProjectRestPose == 1) ? vec4(aPos, 1.0) : worldPos;
  vClipA = uCamAViewProj * projPos;
  gl_Position = uViewProj * worldPos;
}
`;

  const PROXY_PROJECT_FRAG = `#version 300 es
precision highp float;

in vec3 vWorldPos;
in vec3 vWorldNorm;
in vec3 vLocalPos;
in vec4 vColor;
in float vPartId;
in vec4 vClipA;

out vec4 fragColor;

uniform sampler2D uPlateAft;
uniform sampler2D uPlateFore;
uniform float uHasAft;
uniform float uHasFore;
uniform vec3 uCamPos;
uniform vec3 uCamAPos;
uniform vec3 uSunDirWorld;
uniform vec3 uPlanetShineDirWorld;
uniform vec3 uPlanetShineRgb;
uniform int uMode; // 0 = camB_unfixed projective, 1 = hub_corotating, 2 = debug_proxy_wire, 3 = fallback_shaded

void main() {
  vec3 N = normalize(vWorldNorm);
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDirWorld);

  if (uMode == 2) {
    // Diagnostic proxy wireframe/contour view colored by aUv.y part ID
    vec3 partCol;
    if (vPartId < 0.25) {
      partCol = vec3(0.16, 0.72, 0.76);      // aft spine & radiator wings (teal)
    } else if (vPartId < 0.62) {
      partCol = vec3(0.95, 0.68, 0.22);      // bearing yoke (amber)
    } else if (vPartId < 0.88) {
      partCol = vec3(0.28, 0.88, 0.98);      // cargo port (cyan)
    } else {
      partCol = vec3(0.68, 0.48, 0.96);      // fore hub & docking bay (violet)
    }
    float ndl = max(dot(N, L), 0.0) * 0.65 + 0.35;
    float fres = pow(1.0 - max(dot(N, V), 0.0), 2.2);
    // Clean 10m metric contour grid lines
    vec3 g = abs(fract(vLocalPos * 0.1 - 0.5) - 0.5) / max(fwidth(vLocalPos * 0.1), vec3(0.001));
    float gridLine = 1.0 - min(min(g.x, g.y), g.z);
    gridLine = smoothstep(0.15, 0.9, gridLine);
    vec3 col = partCol * (0.45 + 0.55 * ndl) + vec3(0.95, 0.98, 1.0) * (fres * 0.45 + gridLine * 0.35);
    fragColor = vec4(clamp(col, 0.0, 1.0), 0.92);
    return;
  }

  vec2 uvA = (vClipA.xy / max(vClipA.w, 1e-4)) * 0.5 + 0.5;
  bool isAft = (vPartId < 0.25);
  bool hasPlate = isAft ? (uHasAft > 0.5) : (uHasFore > 0.5);

  if (uMode == 3 || !hasPlate) {
    // Clean fallback shading when painted plates are not yet loaded
    vec3 baseCol = vColor.rgb;
    if (length(baseCol) < 0.05) {
      baseCol = isAft ? vec3(0.32, 0.35, 0.39) : vec3(0.76, 0.74, 0.69);
    }
    float ndl = max(dot(N, L), 0.0);
    float planetBounce = clamp(dot(N, normalize(uPlanetShineDirWorld)) * 0.5 + 0.5, 0.0, 1.0);
    vec3 lit = baseCol * (0.08 + ndl * 1.15) + baseCol * uPlanetShineRgb * planetBounce * 0.28;
    fragColor = vec4(clamp(lit, 0.0, 1.0), 1.0);
    return;
  }

  vec2 clampedUv = clamp(uvA, vec2(0.002), vec2(0.998));
  vec4 smp = isAft ? texture(uPlateAft, clampedUv) : texture(uPlateFore, clampedUv);

  if (uMode == 1) {
    // Counterexample 2: hub_corotating — preserve painted plate look while spinning rigidly with ring
    if (smp.a < 0.08) {
      // Newly rotated back face shows dark graphite underside
      float ndl = max(dot(N, L), 0.0);
      vec3 backFill = vec3(0.24, 0.26, 0.29) * (0.14 + 0.65 * ndl);
      fragColor = vec4(backFill, 1.0);
      return;
    }
    fragColor = vec4(smp.rgb, 1.0);
    return;
  }

  // uMode == 0: Camera B Unfixed H1 Reprojection — honestly exposes projective stretching,
  // grazing-angle shear, and Camera-A disocclusion seams when orbiting +20 deg without repainting!
  vec3 viewA = normalize(uCamAPos - vWorldPos);
  float facingA = dot(N, viewA);
  // Newly exposed side faces that were grazing or hidden from Camera A tear/smear visibly
  float stretchBand = 1.0 - smoothstep(0.04, 0.26, facingA);
  float outOfBounds = (uvA.x < 0.0 || uvA.x > 1.0 || uvA.y < 0.0 || uvA.y > 1.0) ? 1.0 : 0.0;

  // Smeared grazing texel pull along projection distortion
  vec2 smearUv = clamp(clampedUv + vec2(0.014, -0.006) * stretchBand, vec2(0.002), vec2(0.998));
  vec4 smearSmp = isAft ? texture(uPlateAft, smearUv) : texture(uPlateFore, smearUv);
  vec3 projRgb = mix(smp.rgb, smearSmp.rgb, stretchBand * 0.72);

  // Disoccluded back-face / alpha-miss region exposes raw dark stretched proxy seam
  float missAlpha = max(1.0 - smoothstep(0.15, 0.65, smp.a), outOfBounds);
  float disoccSeam = max(missAlpha, (1.0 - smoothstep(-0.08, 0.06, facingA)) * 0.85);
  vec3 seamCol = vec3(0.11, 0.13, 0.17) + vec3(0.08, 0.06, 0.05) * stretchBand;
  vec3 finalRgb = mix(projRgb, seamCol, clamp(disoccSeam, 0.0, 0.92));

  fragColor = vec4(clamp(finalRgb, 0.0, 1.0), 1.0);
}
`;

  // Pass 2: Local 3D Dynamic Meshes Shader (Habitat Ring + Cargo Shuttle + optional 3D Cargo Pod)
  // Outputs PREMULTIPLIED RGBA into dynamicFbo so MSAA resolve & additive RCS blend seamlessly.
  const DYNAMIC_3D_VERT = `#version 300 es
precision highp float;

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNorm;
layout(location = 2) in vec4 aColor;
layout(location = 3) in vec2 aUv;

uniform mat4 uModel;
uniform mat3 uNormalMat;
uniform mat4 uViewProj;

out vec3 vLocalPos;
out vec3 vWorldPos;
out vec3 vWorldNorm;
out vec4 vColor;
out vec2 vUv;

void main() {
  vLocalPos = aPos;
  vec4 wp = uModel * vec4(aPos, 1.0);
  vWorldPos = wp.xyz;
  vWorldNorm = normalize(uNormalMat * aNorm);
  vColor = aColor;
  vUv = aUv;
  gl_Position = uViewProj * wp;
}
`;

  const DYNAMIC_3D_FRAG = `#version 300 es
precision highp float;

in vec3 vLocalPos;
in vec3 vWorldPos;
in vec3 vWorldNorm;
in vec4 vColor;
in vec2 vUv;

out vec4 fragColor;

uniform vec3 uCamPos;
uniform vec3 uSunDirWorld;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uPlanetShineDirWorld;
uniform vec3 uPlanetShineColor;
uniform float uPlanetShineIntensity;
uniform vec3 uAmbientSpaceRgb;
uniform int uObjectType;      // 0 = habitat_ring, 1 = cargo_shuttle, 2 = cargo_pod
uniform int uCounterexample;  // 0 = none, 1 = ochre_locked, 2 = hub_corotating
uniform float uObjectAlpha;   // shuttle fade alpha
uniform float uRcsBrake;      // shuttle braking glow intensity
uniform float uTime;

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
  return mix(
    mix(mix(n000, n100, u.x), mix(n010, n110, u.x), u.y),
    mix(mix(n001, n101, u.x), mix(n011, n111, u.x), u.y),
    u.z
  );
}

// Analytic soft shadow cast by stationary axial hub cylinder (R=24.5m, z in [-195, 158]) onto dynamic 3D meshes
float evalHubCylinderShadow(vec3 p, vec3 L) {
  vec2 ro = p.xy;
  vec2 rd = L.xy;
  float a = dot(rd, rd);
  if (a < 1e-5) return 1.0;
  float b = dot(ro, rd);
  float cylR = 25.0;
  float c = dot(ro, ro) - cylR * cylR;
  float disc = b * b - a * c;
  if (disc <= 0.0) return 1.0;
  float sq = sqrt(disc);
  float t0 = (-b - sq) / a;
  float t1 = (-b + sq) / a;
  float tHit = t0 > 2.0 ? t0 : (t1 > 2.0 ? t1 : -1.0);
  if (tHit < 0.0) return 1.0;
  float zHit = p.z + L.z * tHit;
  float inZ = smoothstep(-202.0, -186.0, zHit) * (1.0 - smoothstep(150.0, 164.0, zHit));
  // Soft penumbra from grazing distance to cylinder wall
  float penumbra = smoothstep(0.0, 0.35, sq / (sqrt(a) * cylR));
  return 1.0 - 0.72 * inZ * penumbra;
}

vec3 acesToneMap(vec3 x) {
  const float a = 2.51;
  const float b = 0.03;
  const float c = 2.43;
  const float d = 0.59;
  const float e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
  if (uObjectAlpha <= 0.005) discard;

  vec3 N = normalize(vWorldNorm);
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDirWorld);
  vec3 H = normalize(L + V);

  // Decode material class from vertex color alpha (0.10 ceramic, 0.35 graphite, 0.60 ochre, 0.95 porthole)
  float matCode = vColor.a;
  bool isPorthole = (matCode >= 0.78);
  bool isOchre = (!isPorthole && (matCode >= 0.48 || (uObjectType == 0 && vUv.y > 0.5)));
  bool isGraphite = (!isPorthole && !isOchre && matCode >= 0.22);

  vec3 baseRgb = vColor.rgb;
  // Ensure sane fallback if vertex color was black
  if (dot(baseRgb, baseRgb) < 0.002) {
    baseRgb = isPorthole ? vec3(0.965, 0.835, 0.580)
            : (isOchre ? vec3(0.788, 0.573, 0.208)
            : (isGraphite ? vec3(0.239, 0.259, 0.286) : vec3(0.867, 0.843, 0.784)));
  }

  float roughness = isGraphite ? 0.44 : (isOchre ? 0.38 : 0.62);
  float metallic  = isGraphite ? 0.78 : (isOchre ? 0.52 : 0.06);

  // =========================================================================
  // Counterexample 1: Ochre Maintenance Sector Screen/World-Angle Locked!
  // Mesh & spokes physically spin, while ochre paint stays glued to [44, 78] deg in world space!
  // =========================================================================
  if (uObjectType == 0 && uCounterexample == 1 && !isPorthole) {
    // First strip mesh-attached ochre back to bone-white ceramic
    if (isOchre) {
      isOchre = false;
      baseRgb = vec3(0.867, 0.843, 0.784);
      roughness = 0.62;
      metallic = 0.06;
    }
    // Re-apply ochre strictly at UNROTATED world angle [44..78 deg] on main ring radial band
    float radial = length(vWorldPos.xy);
    float worldAng = degrees(atan(vWorldPos.y, vWorldPos.x));
    if (worldAng < 0.0) worldAng += 360.0;
    float inBand = smoothstep(43.2, 44.4, worldAng) * (1.0 - smoothstep(77.6, 78.8, worldAng));
    float onRing = smoothstep(101.0, 106.0, radial) * (1.0 - smoothstep(149.0, 154.0, radial));
    float lockMask = inBand * onRing;
    if (lockMask > 0.01) {
      baseRgb = mix(baseRgb, vec3(0.788, 0.573, 0.208), lockMask);
      roughness = mix(roughness, 0.38, lockMask);
      metallic = mix(metallic, 0.52, lockMask);
      isOchre = lockMask > 0.5;
    }
  }

  // Convert sRGB palette to linear
  vec3 albedoLin = pow(clamp(baseRgb, 0.0, 1.0), vec3(2.2));

  // Object-space micro-panel & painterly ceramic brush grain (rigidly rotates with mesh!)
  float grainCoarse = vnoise3(vLocalPos * 0.14) - 0.5;
  float grainFine = vnoise3(vLocalPos * 0.58) - 0.5;
  float seamNoise = abs(sin(vLocalPos.x * 0.45) * sin(vLocalPos.y * 0.45) * sin(vLocalPos.z * 0.55));
  float panelSeam = smoothstep(0.02, 0.08, seamNoise);
  float grainMod = 1.0 + grainCoarse * 0.14 + grainFine * 0.07;
  if (!isPorthole) {
    albedoLin *= grainMod * mix(0.86, 1.0, panelSeam);
    roughness = clamp(roughness + grainFine * 0.12, 0.18, 0.88);
  }

  // Subtle ambient occlusion near hub/bearing crevices & shuttle underside
  float ao = 1.0;
  if (uObjectType == 0) {
    float rxy = length(vLocalPos.xy);
    ao *= mix(0.70, 1.0, smoothstep(26.0, 44.0, rxy));
    ao *= mix(0.88, 1.0, smoothstep(0.0, 14.0, abs(vLocalPos.z)));
  } else if (uObjectType == 1) {
    // Darken slightly as shuttle slips deeper inside the enclosed docking bay (z < 158)
    float bayDarken = smoothstep(134.0, 162.0, vWorldPos.z);
    ao *= mix(0.32, 1.0, bayDarken);
  }

  // Analytic shadow cast by stationary axial hub cylinder onto rotating ring/spokes
  float hubShadow = (uObjectType == 0) ? evalHubCylinderShadow(vWorldPos, L) : 1.0;

  // Key Starlight (wrapped Style E hard-sci-fi diffuse + metallic GGX-like specular)
  float ndlRaw = dot(N, L);
  float ndl = max(ndlRaw, 0.0);
  float ndv = max(dot(N, V), 0.001);
  float ndh = max(dot(N, H), 0.0);

  vec3 F0 = mix(vec3(0.04), albedoLin, metallic);
  vec3 F = F0 + (1.0 - F0) * pow(1.0 - max(dot(H, V), 0.0), 5.0);
  float specExp = mix(110.0, 14.0, roughness * roughness);
  float specNorm = (specExp + 8.0) / 25.13274;
  float specTerm = pow(ndh, specExp) * specNorm * smoothstep(-0.05, 0.12, ndlRaw);

  vec3 kD = (vec3(1.0) - F) * (1.0 - metallic);
  vec3 directSun = (kD * albedoLin * (ndl * 0.92 + smoothstep(-0.18, 0.35, ndlRaw) * 0.08) + F * specTerm * 0.42)
                 * uSunColor * uSunIntensity * hubShadow;

  // Painterly warm ochre-amber terminator inflection (cohesion with Style E 2D plates)
  float termBand = exp(-pow((ndlRaw - 0.06) * 4.5, 2.0)) * hubShadow;
  vec3 termTint = vec3(0.24, 0.14, 0.05) * termBand * albedoLin * (1.0 - metallic * 0.5);

  // Home Planet Bounce Light (Land slate-blue vs Ocean cyan-teal from planet_shine_dir_world!)
  vec3 pDir = normalize(uPlanetShineDirWorld);
  float pWrap = clamp(dot(N, pDir) * 0.55 + 0.45, 0.0, 1.0);
  float pFacing = max(dot(N, pDir), 0.0);
  vec3 planetBounce = albedoLin * uPlanetShineColor * (0.35 * pWrap + 0.65 * pFacing) * uPlanetShineIntensity * ao;

  // Deep space ambient + crisp silhouette rim so dark graphite trusses read clearly against space
  float rim = pow(1.0 - ndv, 3.0);
  float rimSun = 0.25 + 0.75 * smoothstep(-0.35, 0.55, ndlRaw);
  vec3 rimCol = mix(uPlanetShineColor * 0.65, uSunColor * 0.85, rimSun);
  vec3 ambientCol = albedoLin * uAmbientSpaceRgb * 1.45 * ao + rimCol * rim * (0.14 + 0.16 * metallic) * ao;

  vec3 linearCol = directSun + termTint + planetBounce + ambientCol;

  // Sparse warm porthole emissive cabin lights & shuttle navigation beacons
  if (isPorthole) {
    float twinkle = 0.92 + 0.08 * sin(uTime * 2.51327412 + dot(vLocalPos, vec3(0.17, 0.23, 0.11)));
    vec3 emissiveLin = pow(vec3(0.965, 0.835, 0.580), vec3(2.2)) * 2.4 * twinkle;
    linearCol = mix(linearCol, emissiveLin, 0.88);
  }

  // Subtle bow thruster reflection glow on shuttle during heavy braking
  if (uObjectType == 1 && uRcsBrake > 0.02 && vLocalPos.z < -8.0) {
    float bowGlow = smoothstep(-8.0, -21.0, vLocalPos.z) * uRcsBrake;
    linearCol += vec3(0.28, 0.52, 0.72) * bowGlow * 0.45;
  }

  // Filmic ACES tonemap + sRGB encode
  vec3 srgb = pow(acesToneMap(linearCol * 0.86), vec3(1.0 / 2.2));
  // Subtle Style E oil-glaze pigment contrast lift
  float lum = dot(srgb, vec3(0.299, 0.587, 0.114));
  srgb = clamp(mix(vec3(lum), srgb, 1.06), 0.0, 1.0);

  // Output PREMULTIPLIED RGBA
  float outA = clamp(uObjectAlpha, 0.0, 1.0);
  fragColor = vec4(srgb * outA, outA);
}
`;

  // Additive billboard sprite shader for Shuttle Cold-Gas RCS Braking Puffs & Docking Guide Lights
  const FX_SPRITE_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec2 aQuad;
uniform vec3 uWorldCenter;
uniform vec3 uRightAxis;
uniform vec3 uUpAxis;
uniform vec2 uSize;
uniform mat4 uViewProj;
out vec2 vLocal;
void main() {
  vLocal = aQuad;
  vec3 wp = uWorldCenter + uRightAxis * (aQuad.x * uSize.x) + uUpAxis * (aQuad.y * uSize.y);
  gl_Position = uViewProj * vec4(wp, 1.0);
}
`;

  const FX_SPRITE_FRAG = `#version 300 es
precision highp float;
in vec2 vLocal;
out vec4 fragColor;
uniform vec3 uColor;
uniform float uIntensity;
uniform int uShape; // 0 = soft radial beacon, 1 = tapered RCS cold-gas plume
void main() {
  float glow = 0.0;
  if (uShape == 0) {
    float r = length(vLocal);
    if (r > 1.0) discard;
    glow = exp(-r * r * 5.2) * 0.85 + exp(-r * r * 18.0) * 0.55;
  } else {
    // Tapered cone plume extending from y = -1 (nozzle) to y = +1 (tip)
    float axial = clamp(vLocal.y * 0.5 + 0.5, 0.0, 1.0);
    float width = mix(0.24, 0.92, axial);
    float lat = abs(vLocal.x) / max(width, 0.05);
    if (lat > 1.0) discard;
    float radialFade = pow(1.0 - lat * lat, 1.8);
    float axialFade = smoothstep(0.0, 0.14, axial) * pow(1.0 - axial, 1.35);
    glow = radialFade * axialFade;
  }
  vec3 rgb = uColor * glow * uIntensity;
  // Pure additive premultiplied output (alpha = 0.0) so Kuwahara leaves glow un-muddied
  fragColor = vec4(rgb, 0.0);
}
`;

  // Pass 3a: Structure Tensor (Sobel E, F, G -> dominant brushstroke tangent + anisotropy)
  // Strictly isolated to dynamicFbo! Handles premultiplied RGBA safely.
  const TENSOR_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uDynFbo;
uniform vec2 uTexel;

float lum(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }

vec3 unpremul(vec4 s, vec3 fallbackRgb) {
  return s.a > 0.04 ? (s.rgb / s.a) : fallbackRgb;
}

void main() {
  vec4 center = texture(uDynFbo, vUv);
  if (center.a < 0.015) {
    fragColor = vec4(1.0, 0.5, 0.0, 0.0);
    return;
  }
  vec3 centerRgb = center.rgb / max(center.a, 1e-4);

  float E = 0.0, F = 0.0, G = 0.0, wSum = 0.0;
  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      vec2 p = vUv + vec2(float(dx), float(dy)) * uTexel;
      float w = (dx == 0 && dy == 0) ? 4.0 : ((dx == 0 || dy == 0) ? 2.0 : 1.0);
      float tl = lum(unpremul(texture(uDynFbo, p + vec2(-uTexel.x, -uTexel.y)), centerRgb));
      float tc = lum(unpremul(texture(uDynFbo, p + vec2(0.0,       -uTexel.y)), centerRgb));
      float tr = lum(unpremul(texture(uDynFbo, p + vec2( uTexel.x, -uTexel.y)), centerRgb));
      float ml = lum(unpremul(texture(uDynFbo, p + vec2(-uTexel.x,  0.0)),      centerRgb));
      float mr = lum(unpremul(texture(uDynFbo, p + vec2( uTexel.x,  0.0)),      centerRgb));
      float bl = lum(unpremul(texture(uDynFbo, p + vec2(-uTexel.x,  uTexel.y)), centerRgb));
      float bc = lum(unpremul(texture(uDynFbo, p + vec2(0.0,        uTexel.y)), centerRgb));
      float br = lum(unpremul(texture(uDynFbo, p + vec2( uTexel.x,  uTexel.y)), centerRgb));
      float gx = (-tl - 2.0 * ml - bl + tr + 2.0 * mr + br) * 0.25;
      float gy = (-tl - 2.0 * tc - tr + bl + 2.0 * bc + br) * 0.25;
      E += w * gx * gx;
      F += w * gx * gy;
      G += w * gy * gy;
      wSum += w;
    }
  }
  E /= wSum; F /= wSum; G /= wSum;
  float disc = sqrt(max((E - G) * (E - G) + 4.0 * F * F, 0.0));
  float l1 = 0.5 * (E + G + disc);
  float l2 = 0.5 * (E + G - disc);
  float phi = 0.5 * atan(2.0 * F, E - G) + 1.5707963;
  float aniso = clamp((l1 - l2) / max(l1 + l2, 1e-5), 0.0, 1.0);
  fragColor = vec4(cos(phi) * 0.5 + 0.5, sin(phi) * 0.5 + 0.5, aniso, center.a);
}
`;

  // Pass 3b: 8-Sector Anisotropic Kuwahara Oil-Painting Filter (STRICTLY on dynamicFbo!)
  // Adapted directly from t7_kuwahara_gl.js with premultiplied-alpha & emissive porthole preservation.
  const KUWAHARA_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uDynFbo;
uniform sampler2D uTensorFbo;
uniform vec2 uTexel;
uniform float uRadius;       // 2.0 .. 7.0
uniform float uMixWeight;    // 0.0 .. 1.0
uniform float uStyleWarmth;  // 0.0 .. 1.0

const float PI = 3.14159265359;

void main() {
  vec4 orig = texture(uDynFbo, vUv);
  // Pure additive glow pixels (RCS cold-gas plumes, alpha ~ 0, rgb > 0) pass through untouched
  if (orig.a < 0.015) {
    fragColor = vec4(orig.rgb, 0.0);
    return;
  }
  if (uMixWeight <= 0.001) {
    fragColor = orig;
    return;
  }

  vec3 origRgb = orig.rgb / max(orig.a, 1e-4);

  vec4 tInfo = texture(uTensorFbo, vUv);
  float cs = tInfo.r * 2.0 - 1.0;
  float sn = tInfo.g * 2.0 - 1.0;
  float aniso = tInfo.b;

  float alphaEcc = 1.0;
  float a = uRadius * (alphaEcc + aniso) / alphaEcc;
  float b = uRadius * alphaEcc / (alphaEcc + aniso);
  mat2 SR = mat2(cs / max(a, 1.0), -sn / max(a, 1.0),
                 sn / max(b, 1.0),  cs / max(b, 1.0));

  vec3 m[8];
  vec3 s[8];
  float wSum[8];
  for (int k = 0; k < 8; k++) {
    m[k] = vec3(0.0);
    s[k] = vec3(0.0);
    wSum[k] = 0.0;
  }

  int maxR = int(ceil(clamp(uRadius, 1.0, 7.0)));
  for (int j = -7; j <= 7; j++) {
    if (abs(j) > maxR) continue;
    for (int i = -7; i <= 7; i++) {
      if (abs(i) > maxR) continue;
      vec2 offsetPx = vec2(float(i), float(j));
      vec2 v = SR * offsetPx;
      float r2 = dot(v, v);
      if (r2 > 1.0) continue;

      vec4 smp = texture(uDynFbo, vUv + offsetPx * uTexel);
      if (smp.a < 0.15) continue;

      float gWeight = exp(-2.2 * r2) * smp.a;
      float ang = atan(v.y, v.x);
      if (ang < 0.0) ang += 2.0 * PI;
      float sectorF = ang / (PI * 0.25);
      int k0 = int(floor(sectorF)) & 7;
      int k1 = (k0 + 1) & 7;
      float frac = fract(sectorF);
      float w0 = gWeight * (1.0 - smoothstep(0.35, 0.95, frac));
      float w1 = gWeight * smoothstep(0.05, 0.65, frac);

      vec3 c = smp.rgb / max(smp.a, 1e-4);
      m[k0] += c * w0; s[k0] += c * c * w0; wSum[k0] += w0;
      m[k1] += c * w1; s[k1] += c * c * w1; wSum[k1] += w1;
    }
  }

  vec3 finalCol = vec3(0.0);
  float totalW = 0.0;
  const float q = 10.0;
  for (int k = 0; k < 8; k++) {
    if (wSum[k] < 1e-4) continue;
    vec3 meanC = m[k] / wSum[k];
    vec3 varC = max(s[k] / wSum[k] - meanC * meanC, vec3(0.0));
    float sigma2 = varC.r + varC.g + varC.b;
    float wk = 1.0 / (1.0 + pow(sigma2 * 3200.0, q * 0.5));
    finalCol += meanC * wk;
    totalW += wk;
  }
  vec3 kuw = totalW > 1e-4 ? (finalCol / totalW) : origRgb;

  // Preserve narrow truss/spoke silhouettes so thin geometry never washes out
  float neighborAlpha =
    texture(uDynFbo, vUv + vec2(uTexel.x * 2.0, 0.0)).a +
    texture(uDynFbo, vUv - vec2(uTexel.x * 2.0, 0.0)).a +
    texture(uDynFbo, vUv + vec2(0.0, uTexel.y * 2.0)).a +
    texture(uDynFbo, vUv - vec2(0.0, uTexel.y * 2.0)).a;
  float thinGuard = smoothstep(0.9, 3.3, neighborAlpha);

  // Preserve warm emissive cabin porthole highlights cleanly
  float warmHighlight = smoothstep(0.76, 0.96, origRgb.r) * smoothstep(0.14, 0.34, origRgb.r - origRgb.b);

  // Subtle Style E oil-paint impasto cohesion & directional brush bristle relief
  vec3 painted = kuw;
  float luma = dot(painted, vec3(0.299, 0.587, 0.114));
  vec3 sat = mix(vec3(luma), painted, 1.08);
  painted = clamp((sat - 0.38) * 1.04 + 0.38, 0.0, 1.0);

  float strokePhase = (vUv.x * cs + vUv.y * sn) * 320.0;
  float crossPhase = (-vUv.x * sn + vUv.y * cs) * 980.0;
  float bristle = sin(crossPhase + sin(strokePhase) * 1.8) * 0.016;
  painted = clamp(painted + bristle * uStyleWarmth * thinGuard, 0.0, 1.0);

  float effMix = uMixWeight * (0.42 + 0.58 * thinGuard) * (1.0 - warmHighlight * 0.78);
  vec3 outRgb = mix(origRgb, painted, effMix);
  fragColor = vec4(outRgb * orig.a, orig.a);
}
`;

  // Pass 4: Final Scene Compositor
  const COMPOSITE_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBgPlanetTex;
uniform sampler2D uPlateAftTex;
uniform sampler2D uPlateForeTex;
uniform sampler2D uFixedProxyTex;
uniform float uUseFixedProxy;
uniform sampler2D uCargoShadowTex;
uniform sampler2D uCargoPodTex;
uniform int uCargoMode;     // 0=empty, 1=unfixed_2d_paste, 2=fixed_2d_patch, 3=fixed_3d_in_dynamic
uniform sampler2D uDynamicTex;
uniform sampler2D uDebugWireTex;
uniform int uDebugLayer;    // 0=composite, 1=planet_only, 2=plates_only, 3=dynamic_3d_only, 4=depth_proxy_wire

void main() {
  vec3 col = texture(uBgPlanetTex, vUv).rgb;
  if (uDebugLayer == 1) {
    fragColor = vec4(col, 1.0);
    return;
  }

  vec4 fixedCol = vec4(0.0);
  if (uUseFixedProxy > 0.5) {
    fixedCol = texture(uFixedProxyTex, vUv);
  } else {
    vec4 aft = texture(uPlateAftTex, vUv);
    vec4 fore = texture(uPlateForeTex, vUv);

    // Apply contact AO & cast shadow strictly onto the fore hub plate in cargoMode == 2 (fixed 2D patch)
    if (uCargoMode == 2) {
      vec4 shad = texture(uCargoShadowTex, vUv);
      float shadMask = shad.a * fore.a;
      fore.rgb = mix(fore.rgb, fore.rgb * mix(vec3(0.20, 0.24, 0.30), shad.rgb, 0.35), clamp(shadMask * 0.88, 0.0, 0.88));
    }

    float outA = fore.a + aft.a * (1.0 - fore.a);
    vec3 outRgb = outA > 1e-4 ? (fore.rgb * fore.a + aft.rgb * aft.a * (1.0 - fore.a)) / outA : vec3(0.0);
    fixedCol = vec4(outRgb, outA);

    if (uCargoMode == 2) {
      vec4 pod = texture(uCargoPodTex, vUv);
      float podOutA = pod.a + fixedCol.a * (1.0 - pod.a);
      vec3 podOutRgb = podOutA > 1e-4 ? (pod.rgb * pod.a + fixedCol.rgb * fixedCol.a * (1.0 - pod.a)) / podOutA : vec3(0.0);
      fixedCol = vec4(podOutRgb, podOutA);
    }
  }

  if (uDebugLayer == 2) {
    vec3 bgDark = vec3(0.024, 0.036, 0.060);
    fragColor = vec4(mix(bgDark, fixedCol.rgb, fixedCol.a), 1.0);
    return;
  }

  // Dynamic layer is premultiplied RGBA (and pure additive glow where a == 0, rgb > 0)
  vec4 dyn = texture(uDynamicTex, vUv);
  if (uDebugLayer == 3) {
    vec3 bgDark = vec3(0.024, 0.036, 0.060);
    fragColor = vec4(clamp(bgDark * (1.0 - dyn.a) + dyn.rgb, 0.0, 1.0), 1.0);
    return;
  }

  // Layer 1: Fixed 2D painted plates over live 3D planet
  col = mix(col, fixedCol.rgb, fixedCol.a);

  // Layer 2: Depth-occluded Kuwahara 3D dynamic meshes (premultiplied blend + additive plumes)
  col = col * (1.0 - dyn.a) + dyn.rgb;

  // Stress Test 1 Unfixed: naively stamp 2D cargo pod ON TOP without shadow or collar depth!
  if (uCargoMode == 1) {
    vec4 unfixedPod = texture(uCargoPodTex, vUv);
    col = mix(col, unfixedPod.rgb, unfixedPod.a);
  }

  // Optional depth proxy inspection overlay
  if (uDebugLayer == 4) {
    vec4 wire = texture(uDebugWireTex, vUv);
    col = mix(col, wire.rgb, wire.a * 0.74);
  }

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

  // =========================================================================
  // WebGL2 Helpers
  // =========================================================================

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      const log = gl.getShaderInfoLog(sh) || 'Unknown shader compile error';
      gl.deleteShader(sh);
      throw new Error('Shader compile failed: ' + log);
    }
    return sh;
  }

  function linkProgram(gl, vsSrc, fsSrc) {
    const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc);
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      const log = gl.getProgramInfoLog(prog) || 'Unknown link error';
      gl.deleteProgram(prog);
      throw new Error('Program link failed: ' + log);
    }
    return prog;
  }

  function createTransparent1x1Texture(gl) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
    gl.bindTexture(gl.TEXTURE_2D, null);
    return { tex, width: 1, height: 1, byteLength: 0, vramBytes: 4, loaded: false };
  }

  async function loadTextureGraceful(gl, url, opts) {
    const flipY = !!(opts && opts.flipY);
    const wrapRepeatS = !!(opts && opts.wrapRepeatS);
    const fallback = createTransparent1x1Texture(gl);
    try {
      const resp = await fetch(url, { cache: 'no-cache' });
      if (!resp.ok) return fallback;
      const blob = await resp.blob();
      const byteLength = blob.size || 0;

      let source = null;
      let width = 1;
      let height = 1;
      let isBitmap = false;

      if (typeof createImageBitmap === 'function') {
        try {
          source = await createImageBitmap(blob, {
            imageOrientation: flipY ? 'flipY' : 'none',
            premultiplyAlpha: 'none',
            colorSpaceConversion: 'none'
          });
          width = source.width;
          height = source.height;
          isBitmap = true;
        } catch (_) {
          source = null;
        }
      }

      if (!source) {
        const objUrl = URL.createObjectURL(blob);
        try {
          source = await new Promise((resolve, reject) => {
            const img = new Image();
            img.onload = () => resolve(img);
            img.onerror = (e) => reject(e);
            img.src = objUrl;
          });
          width = source.naturalWidth || source.width || 1;
          height = source.naturalHeight || source.height || 1;
        } finally {
          URL.revokeObjectURL(objUrl);
        }
      }

      gl.bindTexture(gl.TEXTURE_2D, fallback.tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, isBitmap ? false : flipY);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapRepeatS ? gl.REPEAT : gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.bindTexture(gl.TEXTURE_2D, null);

      if (isBitmap && typeof source.close === 'function') {
        source.close();
      }

      fallback.width = width;
      fallback.height = height;
      fallback.byteLength = byteLength;
      fallback.vramBytes = width * height * 4;
      fallback.loaded = true;
      return fallback;
    } catch (_) {
      return fallback;
    }
  }

  function createColorFbo(gl, w, h, withDepth) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.bindTexture(gl.TEXTURE_2D, null);

    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);

    let depthRb = null;
    let vramBytes = w * h * 4;
    if (withDepth) {
      depthRb = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, depthRb);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depthRb);
      gl.bindRenderbuffer(gl.RENDERBUFFER, null);
      vramBytes += w * h * 4;
    }

    const status = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (status !== gl.FRAMEBUFFER_COMPLETE) {
      throw new Error('FBO incomplete: 0x' + status.toString(16));
    }
    return { fb, tex, depthRb, width: w, height: h, vramBytes };
  }

  function createMsaaFbo(gl, w, h, requestedSamples) {
    const maxSamples = gl.getParameter(gl.MAX_SAMPLES) || 0;
    const samples = Math.min(requestedSamples || 4, maxSamples);
    if (samples <= 1) return null;

    const colorRb = gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER, colorRb);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, gl.RGBA8, w, h);

    const depthRb = gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER, depthRb);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, gl.DEPTH_COMPONENT24, w, h);
    gl.bindRenderbuffer(gl.RENDERBUFFER, null);

    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, colorRb);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depthRb);

    const status = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (status !== gl.FRAMEBUFFER_COMPLETE) {
      gl.deleteFramebuffer(fb);
      gl.deleteRenderbuffer(colorRb);
      gl.deleteRenderbuffer(depthRb);
      return null;
    }
    const vramBytes = w * h * (4 + 4) * samples;
    return { fb, colorRb, depthRb, width: w, height: h, samples, vramBytes };
  }

  function destroyFbo(gl, fbo) {
    if (!fbo) return;
    if (fbo.fb) gl.deleteFramebuffer(fbo.fb);
    if (fbo.tex) gl.deleteTexture(fbo.tex);
    if (fbo.colorRb) gl.deleteRenderbuffer(fbo.colorRb);
    if (fbo.depthRb) gl.deleteRenderbuffer(fbo.depthRb);
  }

  // =========================================================================
  // Math Adapters (delegates to window.H1StationMath with safe fallbacks)
  // =========================================================================

  function getMath() {
    return window.H1StationMath || null;
  }

  function vec3Normalize(v) {
    const M = getMath();
    if (M && typeof M.vec3Normalize === 'function') return M.vec3Normalize(v);
    const len = Math.hypot(v[0], v[1], v[2]) || 1;
    return [v[0] / len, v[1] / len, v[2] / len];
  }

  function vec3Sub(a, b) {
    const M = getMath();
    if (M && typeof M.vec3Sub === 'function') return M.vec3Sub(a, b);
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  }

  function vec3Cross(a, b) {
    const M = getMath();
    if (M && typeof M.vec3Cross === 'function') return M.vec3Cross(a, b);
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0]
    ];
  }

  function mat4Identity() {
    const M = getMath();
    if (M && typeof M.mat4Identity === 'function') return M.mat4Identity();
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  function mat4Mul(a, b) {
    const M = getMath();
    if (M && typeof M.mat4Mul === 'function') return M.mat4Mul(a, b);
    const out = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        out[c * 4 + r] =
          a[0 * 4 + r] * b[c * 4 + 0] +
          a[1 * 4 + r] * b[c * 4 + 1] +
          a[2 * 4 + r] * b[c * 4 + 2] +
          a[3 * 4 + r] * b[c * 4 + 3];
      }
    }
    return out;
  }

  function mat4PerspectiveDeg(vfovDeg, aspect, near, far) {
    const M = getMath();
    if (M && typeof M.mat4Perspective === 'function') return M.mat4Perspective(vfovDeg, aspect, near, far);
    const f = 1.0 / Math.tan((vfovDeg * DEG2RAD) * 0.5);
    const nf = 1.0 / (near - far);
    const out = new Float32Array(16);
    out[0] = f / aspect;
    out[5] = f;
    out[10] = (far + near) * nf;
    out[11] = -1;
    out[14] = 2 * far * near * nf;
    return out;
  }

  function mat4LookAt(eye, target, up) {
    const M = getMath();
    if (M && typeof M.mat4LookAt === 'function') return M.mat4LookAt(eye, target, up);
    const z = vec3Normalize(vec3Sub(eye, target));
    const x = vec3Normalize(vec3Cross(up, z));
    const y = vec3Cross(z, x);
    const out = new Float32Array(16);
    out[0] = x[0]; out[1] = y[0]; out[2] = z[0]; out[3] = 0;
    out[4] = x[1]; out[5] = y[1]; out[6] = z[1]; out[7] = 0;
    out[8] = x[2]; out[9] = y[2]; out[10] = z[2]; out[11] = 0;
    out[12] = -(x[0] * eye[0] + x[1] * eye[1] + x[2] * eye[2]);
    out[13] = -(y[0] * eye[0] + y[1] * eye[1] + y[2] * eye[2]);
    out[14] = -(z[0] * eye[0] + z[1] * eye[1] + z[2] * eye[2]);
    out[15] = 1;
    return out;
  }

  function mat4FromTranslation(t) {
    const M = getMath();
    if (M && typeof M.mat4FromTranslation === 'function') return M.mat4FromTranslation(t);
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, t[0], t[1], t[2], 1]);
  }

  function mat4FromRotationZ(rad) {
    const M = getMath();
    if (M && typeof M.mat4FromRotationZ === 'function') return M.mat4FromRotationZ(rad);
    const c = Math.cos(rad), s = Math.sin(rad);
    return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  function mat4FromEulerYXZDeg(yawDeg, pitchDeg, rollDeg) {
    const M = getMath();
    if (M && typeof M.mat4FromEulerYXZ === 'function') {
      return M.mat4FromEulerYXZ(yawDeg, pitchDeg, rollDeg);
    }
    const yawRad = yawDeg * DEG2RAD;
    const pitchRad = pitchDeg * DEG2RAD;
    const rollRad = rollDeg * DEG2RAD;
    const cy = Math.cos(yawRad), sy = Math.sin(yawRad);
    const cx = Math.cos(pitchRad), sx = Math.sin(pitchRad);
    const cz = Math.cos(rollRad), sz = Math.sin(rollRad);
    const out = new Float32Array(16);
    out[0] = cy * cz + sy * sx * sz;
    out[1] = cx * sz;
    out[2] = -sy * cz + cy * sx * sz;
    out[3] = 0;
    out[4] = -cy * sz + sy * sx * cz;
    out[5] = cx * cz;
    out[6] = sy * sz + cy * sx * cz;
    out[7] = 0;
    out[8] = sy * cx;
    out[9] = -sx;
    out[10] = cy * cx;
    out[11] = 0;
    out[15] = 1;
    return out;
  }

  function mat3NormalFromMat4(m) {
    const M = getMath();
    if (M && typeof M.mat3NormalFromMat4 === 'function') return M.mat3NormalFromMat4(m);
    const a00 = m[0], a01 = m[1], a02 = m[2];
    const a10 = m[4], a11 = m[5], a12 = m[6];
    const a20 = m[8], a21 = m[9], a22 = m[10];
    const b01 = a22 * a11 - a12 * a21;
    const b11 = -a22 * a10 + a12 * a20;
    const b21 = a21 * a10 - a11 * a20;
    const det = a00 * b01 + a01 * b11 + a02 * b21;
    if (Math.abs(det) < 1e-8) return new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1]);
    const invDet = 1.0 / det;
    return new Float32Array([
      b01 * invDet,
      (-a22 * a01 + a02 * a21) * invDet,
      (a12 * a01 - a02 * a11) * invDet,
      b11 * invDet,
      (a22 * a00 - a02 * a20) * invDet,
      (-a12 * a00 + a02 * a10) * invDet,
      b21 * invDet,
      (-a21 * a00 + a01 * a20) * invDet,
      (a11 * a00 - a01 * a10) * invDet
    ]);
  }

  function computeCameraData(spec, camId, aspect) {
    const cams = spec.cameras;
    const camDef = camId === 'camera_B' ? cams.camera_B : cams.camera_A;
    const vfovDeg = cams.vertical_fov_deg || 37.8;
    const fovRad = vfovDeg * DEG2RAD;
    const near = cams.near_m || 10.0;
    const far = cams.far_m || 16000.0;

    const M = getMath();
    if (M && typeof M.computeCameraProjectionMatrix === 'function') {
      const pack = M.computeCameraProjectionMatrix(camDef, aspect, spec);
      if (pack && pack.viewProj && pack.basis) {
        return {
          eye: pack.basis.eye,
          target: pack.basis.target,
          up: pack.basis.up,
          fovRad,
          tanHalfFov: Math.tan(fovRad * 0.5),
          aspect,
          near,
          far,
          right: pack.basis.right,
          camUp: pack.basis.upOrtho,
          fwd: pack.basis.forward,
          view: pack.view,
          proj: pack.proj,
          viewProj: pack.viewProj
        };
      }
    }

    const eye = camDef.position_world_m;
    const target = camDef.target_world_m;
    const up = camDef.up_world || [0, 1, 0];
    const fwd = vec3Normalize(vec3Sub(target, eye));
    const right = vec3Normalize(vec3Cross(fwd, up));
    const trueUp = vec3Normalize(vec3Cross(right, fwd));
    const view = mat4LookAt(eye, target, up);
    const proj = mat4PerspectiveDeg(vfovDeg, aspect, near, far);
    const viewProj = mat4Mul(proj, view);
    return {
      eye,
      target,
      up,
      fovRad,
      tanHalfFov: Math.tan(fovRad * 0.5),
      aspect,
      near,
      far,
      right,
      camUp: trueUp,
      fwd,
      view,
      proj,
      viewProj
    };
  }

  function evalRingAngle(spec, tSec) {
    const M = getMath();
    if (M && typeof M.evaluateRingAngle === 'function') {
      return M.evaluateRingAngle(spec, tSec);
    }
    const duration = (spec.playback && spec.playback.duration_s) || 10.0;
    const tLoop = ((tSec % duration) + duration) % duration;
    const ring = spec.objects && spec.objects.habitat_ring_rotating;
    const initA = ring ? (ring.initial_angle_rad || 0) : 0;
    const omega = ring ? (ring.angular_velocity_rad_s || (Math.PI * 2 / 10.0)) : (Math.PI * 2 / 10.0);
    return initA + omega * tLoop;
  }

  function evalShuttle(spec, tSec) {
    const M = getMath();
    if (M && typeof M.evaluateShuttleState === 'function') {
      const s = M.evaluateShuttleState(spec, tSec);
      if (s && s.pos) {
        return {
          pos: s.pos,
          yawDeg: s.yawDeg || 0,
          pitchDeg: s.pitchDeg || 0,
          rollDeg: s.rollDeg || 0,
          rcsBrake: s.rcsBrake !== undefined ? s.rcsBrake : 0,
          alpha: s.alpha !== undefined ? s.alpha : 1.0,
          phase: s.phase || 'approach',
          speedMps: s.speedMps || 0,
          modelMat: s.modelMat || mat4Mul(
            mat4FromTranslation(s.pos),
            mat4FromEulerYXZDeg(s.yawDeg || 0, s.pitchDeg || 0, s.rollDeg || 0)
          )
        };
      }
    }

    const duration = (spec.playback && spec.playback.duration_s) || 10.0;
    const tLoop = ((tSec % duration) + duration) % duration;
    const kfs = (spec.playback && spec.playback.shuttle_keyframes) || [];
    if (!kfs.length) {
      return {
        pos: [0, 0, 220], yawDeg: 0, pitchDeg: 0, rollDeg: 0,
        rcsBrake: 0, alpha: 1, phase: 'idle', speedMps: 0,
        modelMat: mat4FromTranslation([0, 0, 220])
      };
    }
    let k0 = kfs[0];
    let k1 = kfs[kfs.length - 1];
    for (let i = 0; i < kfs.length - 1; i++) {
      if (tLoop >= kfs[i].t && tLoop <= kfs[i + 1].t) {
        k0 = kfs[i];
        k1 = kfs[i + 1];
        break;
      }
    }
    const span = Math.max(1e-5, k1.t - k0.t);
    const u = Math.max(0, Math.min(1, (tLoop - k0.t) / span));
    const sm = u * u * (3 - 2 * u);
    const lerp = (a, b, f) => a + (b - a) * f;
    const pos = [
      lerp(k0.pos_m[0], k1.pos_m[0], sm),
      lerp(k0.pos_m[1], k1.pos_m[1], sm),
      lerp(k0.pos_m[2], k1.pos_m[2], sm)
    ];
    const yawDeg = lerp(k0.yaw_deg, k1.yaw_deg, sm);
    const pitchDeg = lerp(k0.pitch_deg, k1.pitch_deg, sm);
    const rollDeg = lerp(k0.roll_deg, k1.roll_deg, sm);
    return {
      pos,
      yawDeg,
      pitchDeg,
      rollDeg,
      rcsBrake: lerp(k0.rcs_brake, k1.rcs_brake, sm),
      alpha: lerp(k0.alpha, k1.alpha, u),
      phase: k0.phase,
      speedMps: 0,
      modelMat: mat4Mul(mat4FromTranslation(pos), mat4FromEulerYXZDeg(yawDeg, pitchDeg, rollDeg))
    };
  }

  function transformPointMat4(m, p) {
    const x = p[0], y = p[1], z = p[2];
    const cx = m[0] * x + m[4] * y + m[8] * z + m[12];
    const cy = m[1] * x + m[5] * y + m[9] * z + m[13];
    const cz = m[2] * x + m[6] * y + m[10] * z + m[14];
    const cw = m[3] * x + m[7] * y + m[11] * z + m[15];
    return [cx, cy, cz, cw];
  }

  // =========================================================================
  // H1OrbitRenderer Class
  // =========================================================================

  class H1OrbitRenderer {
    constructor(canvas, spec) {
      this.canvas = canvas;
      this.spec = spec;
      this.width = canvas.width || 1280;
      this.height = canvas.height || 720;

      const gl = canvas.getContext('webgl2', {
        alpha: false,
        antialias: false,
        depth: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance'
      });
      if (!gl) {
        throw new Error('WebGL2 context unavailable for H1OrbitRenderer');
      }
      this.gl = gl;
      this.disposed = false;
      this.ready = false;
      this.t5Enabled = false;
      this.glErrors = 0;

      this.state = {
        time: 0.0,
        habitat: (spec.planet && spec.planet.default_habitat) || 'land', // 'land' | 'ocean'
        viewMode: 'camA',            // 'camA' | 'camB_unfixed' | 'camB_fixed'
        relightMode: 'default',      // 'default' | 'relight_unfixed' | 'relight_fixed'
        cargoMode: 'empty',          // 'empty' | 'unfixed' | 'fixed'
        counterexample: 'none',      // 'none' | 'ochre_locked' | 'hub_corotating'
        kuwaharaEnabled: true,
        kuwaharaRadius: 3.8,
        kuwaharaMix: 0.76,
        debugLayer: 'composite'      // 'composite' | 'planet_only' | 'plates_only' | 'dynamic_3d_only' | 'depth_proxy_wire'
      };

      this.textures = {};
      this.meshes = {};
      this.fbos = {};
      this.programs = {};
      this.uniforms = {};
      this._fencePixel = new Uint8Array(4);
      this.lastFrameInfo = {
        time: 0,
        ringAngleRad: 0,
        shuttlePhase: 'far_entry',
        shuttlePos: [0, 0, 0]
      };

      this._initPrograms();
      this._initGeometry();
      this._initFbos(this.width, this.height);
      this._checkGlErrors();
    }

    _checkGlErrors() {
      const gl = this.gl;
      if (!gl || this.disposed) return;
      let err = gl.getError();
      let guard = 0;
      while (err !== gl.NO_ERROR && guard < 16) {
        this.glErrors++;
        err = gl.getError();
        guard++;
      }
    }

    _cacheUniforms(name, prog, list) {
      const gl = this.gl;
      const map = {};
      for (let i = 0; i < list.length; i++) {
        map[list[i]] = gl.getUniformLocation(prog, list[i]);
      }
      this.uniforms[name] = map;
    }

    _initPrograms() {
      const gl = this.gl;
      this.programs.planetBg = linkProgram(gl, QUAD_VERT, PLANET_BG_FRAG);
      this.programs.planetDepth = linkProgram(gl, QUAD_VERT, PLANET_DEPTH_FRAG);
      this.programs.depthOnly = linkProgram(gl, DEPTH_ONLY_VERT, DEPTH_ONLY_FRAG);
      this.programs.proxyProject = linkProgram(gl, PROXY_PROJECT_VERT, PROXY_PROJECT_FRAG);
      this.programs.dynamic3d = linkProgram(gl, DYNAMIC_3D_VERT, DYNAMIC_3D_FRAG);
      this.programs.fxSprite = linkProgram(gl, FX_SPRITE_VERT, FX_SPRITE_FRAG);
      this.programs.tensor = linkProgram(gl, QUAD_VERT, TENSOR_FRAG);
      this.programs.kuwahara = linkProgram(gl, QUAD_VERT, KUWAHARA_FRAG);
      this.programs.composite = linkProgram(gl, QUAD_VERT, COMPOSITE_FRAG);

      this._cacheUniforms('planetBg', this.programs.planetBg, [
        'uAlbedoTex', 'uHasAlbedo', 'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
        'uAspect', 'uTanHalfFov', 'uResolution', 'uPlanetCenter', 'uPlanetRadius',
        'uTime', 'uRotY', 'uTilt', 'uSunDirWorld', 'uIsOcean', 'uCityIntensity',
        'uAtmoHaloRgb', 'uRimRgb', 'uNightCityTint'
      ]);
      this._cacheUniforms('planetDepth', this.programs.planetDepth, [
        'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd', 'uAspect', 'uTanHalfFov',
        'uPlanetCenter', 'uPlanetRadius', 'uViewProj'
      ]);
      this._cacheUniforms('depthOnly', this.programs.depthOnly, ['uModel', 'uViewProj']);
      this._cacheUniforms('proxyProject', this.programs.proxyProject, [
        'uModel', 'uNormalMat', 'uViewProj', 'uCamAViewProj', 'uProjectRestPose',
        'uPlateAft', 'uPlateFore', 'uHasAft', 'uHasFore', 'uCamPos', 'uCamAPos',
        'uSunDirWorld', 'uPlanetShineDirWorld', 'uPlanetShineRgb', 'uMode'
      ]);
      this._cacheUniforms('dynamic3d', this.programs.dynamic3d, [
        'uModel', 'uNormalMat', 'uViewProj', 'uCamPos', 'uSunDirWorld', 'uSunColor',
        'uSunIntensity', 'uPlanetShineDirWorld', 'uPlanetShineColor', 'uPlanetShineIntensity',
        'uAmbientSpaceRgb', 'uObjectType', 'uCounterexample', 'uObjectAlpha', 'uRcsBrake', 'uTime'
      ]);
      this._cacheUniforms('fxSprite', this.programs.fxSprite, [
        'uWorldCenter', 'uRightAxis', 'uUpAxis', 'uSize', 'uViewProj', 'uColor', 'uIntensity', 'uShape'
      ]);
      this._cacheUniforms('tensor', this.programs.tensor, ['uDynFbo', 'uTexel']);
      this._cacheUniforms('kuwahara', this.programs.kuwahara, [
        'uDynFbo', 'uTensorFbo', 'uTexel', 'uRadius', 'uMixWeight', 'uStyleWarmth'
      ]);
      this._cacheUniforms('composite', this.programs.composite, [
        'uBgPlanetTex', 'uPlateAftTex', 'uPlateForeTex', 'uFixedProxyTex', 'uUseFixedProxy',
        'uCargoShadowTex', 'uCargoPodTex', 'uCargoMode', 'uDynamicTex', 'uDebugWireTex', 'uDebugLayer'
      ]);
    }

    _initGeometry() {
      const gl = this.gl;
      this.quadVao = gl.createVertexArray();

      this.fxVao = gl.createVertexArray();
      this.fxVbo = gl.createBuffer();
      gl.bindVertexArray(this.fxVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.fxVbo);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
    }

    _initFbos(w, h) {
      const gl = this.gl;
      this._destroyFbos();
      this.width = w;
      this.height = h;
      this.canvas.width = w;
      this.canvas.height = h;

      this.fbos.bgPlanet = createColorFbo(gl, w, h, false);
      this.fbos.fixedPlate = createColorFbo(gl, w, h, true);
      this.fbos.dynamicMsaa = createMsaaFbo(gl, w, h, 4);
      this.fbos.dynamicResolve = createColorFbo(gl, w, h, !this.fbos.dynamicMsaa);
      this.fbos.tensor = createColorFbo(gl, w, h, false);
      this.fbos.dynamicKuw = createColorFbo(gl, w, h, false);
      this._bgPlanetCacheKey = null;
    }

    _destroyFbos() {
      const gl = this.gl;
      const keys = Object.keys(this.fbos);
      for (let i = 0; i < keys.length; i++) {
        destroyFbo(gl, this.fbos[keys[i]]);
      }
      this.fbos = {};
      this._bgPlanetCacheKey = null;
    }

    setResolution(w, h) {
      if (this.disposed) return;
      const rw = Math.max(320, Math.round(w));
      const rh = Math.max(180, Math.round(h));
      if (rw === this.width && rh === this.height) return;
      this._initFbos(rw, rh);
      this._checkGlErrors();
      if (this.ready) {
        this.render(this.state.time);
      }
    }

    async init() {
      if (this.disposed) return;
      const gl = this.gl;
      const spec = this.spec;
      const landUrl = (spec.planet && spec.planet.albedo_land_url) || '../assets/maps/planet_albedo_land.webp';
      const oceanUrl = (spec.planet && spec.planet.albedo_ocean_url) || '../assets/maps/planet_albedo_ocean.webp';

      const texEntries = [
        ['planetLand', landUrl, { flipY: false, wrapRepeatS: true }],
        ['planetOcean', oceanUrl, { flipY: false, wrapRepeatS: true }],
        ['plateCamAAft', './assets/plates/plate_camA_fixed_aft.png', { flipY: true }],
        ['plateCamAFore', './assets/plates/plate_camA_fixed_fore.png', { flipY: true }],
        ['plateCamBAft', './assets/plates/plate_camB_fixed_aft.png', { flipY: true }],
        ['plateCamBFore', './assets/plates/plate_camB_fixed_fore.png', { flipY: true }],
        ['plateRelightAft', './assets/plates/plate_camA_relight_fixed_aft.png', { flipY: true }],
        ['plateRelightFore', './assets/plates/plate_camA_relight_fixed_fore.png', { flipY: true }],
        ['plateCargoUnfixed', './assets/plates/plate_camA_cargo_pod_unfixed.png', { flipY: true }],
        ['plateCargoFixed', './assets/plates/plate_camA_cargo_pod_fixed.png', { flipY: true }],
        ['plateCargoShadow', './assets/plates/plate_camA_cargo_shadow.png', { flipY: true }]
      ];

      const meshEntries = [
        ['habitatRing', './assets/meshes/habitat_ring_dynamic.glb'],
        ['cargoShuttle', './assets/meshes/cargo_shuttle_01.glb'],
        ['fixedOccluder', './assets/meshes/fixed_occluder_proxy.glb'],
        ['cargoPod', './assets/meshes/cargo_pod_01.glb']
      ];

      const loadGlbSafe = async (url) => {
        if (!window.H1GlbLoader || typeof window.H1GlbLoader.loadGlb !== 'function') {
          return null;
        }
        try {
          return await window.H1GlbLoader.loadGlb(gl, url);
        } catch (_) {
          return null;
        }
      };

      const [loadedTex, loadedMeshes] = await Promise.all([
        Promise.all(texEntries.map(([, url, opts]) => loadTextureGraceful(gl, url, opts))),
        Promise.all(meshEntries.map(([, url]) => loadGlbSafe(url)))
      ]);

      if (this.disposed) {
        loadedTex.forEach((t) => { if (t && t.tex) gl.deleteTexture(t.tex); });
        loadedMeshes.forEach((m) => { if (m && typeof m.dispose === 'function') m.dispose(); });
        return;
      }

      texEntries.forEach(([key], i) => {
        this.textures[key] = loadedTex[i];
      });
      meshEntries.forEach(([key], i) => {
        this.meshes[key] = loadedMeshes[i];
      });

      this.ready = true;
      this._checkGlErrors();
      this.render(this.state.time);
    }

    setState(patch) {
      if (!patch || this.disposed) return;
      Object.assign(this.state, patch);
    }

    getActiveLighting() {
      const presets = (this.spec.lighting && this.spec.lighting.presets) || {};
      const useRelight = (this.state.relightMode === 'relight_unfixed' || this.state.relightMode === 'relight_fixed');
      const preset = useRelight
        ? (presets.sun_relight_stress || presets.sun_default)
        : (presets.sun_default || presets.sun_relight_stress);
      const isOcean = this.state.habitat === 'ocean';
      const colorConstraints = isOcean
        ? (this.spec.planet && this.spec.planet.ocean_mode_color_constraints)
        : (this.spec.planet && this.spec.planet.land_mode_color_constraints);

      return {
        sunDirWorld: vec3Normalize(preset.sun_dir_world || [0.8226, 0.2408, 0.5150]),
        sunColor: preset.sun_color_linear || [1.0, 0.94, 0.84],
        sunIntensity: preset.sun_intensity !== undefined ? preset.sun_intensity : 2.35,
        planetShineDirWorld: vec3Normalize(preset.planet_shine_dir_world || [-0.078, -0.942, -0.328]),
        planetShineIntensity: preset.planet_shine_intensity !== undefined ? preset.planet_shine_intensity : 0.58,
        ambientSpaceRgb: preset.ambient_space_rgb || [0.035, 0.048, 0.078],
        atmoHaloRgb: (colorConstraints && colorConstraints.atmo_halo_rgb) || (isOcean ? [0.20, 0.80, 0.98] : [0.24, 0.62, 1.00]),
        rimRgb: (colorConstraints && colorConstraints.rim_rgb) || (isOcean ? [0.22, 0.84, 0.98] : [0.28, 0.68, 1.00]),
        planetShineColor: (colorConstraints && colorConstraints.planet_shine_bounce_rgb) || (isOcean ? [0.22, 0.62, 0.82] : [0.34, 0.56, 0.82]),
        nightCityTint: (colorConstraints && colorConstraints.night_city_tint_rgb) || (isOcean ? [0.18, 0.88, 0.94] : [1.00, 0.78, 0.36])
      };
    }

    _selectFixedPlates() {
      const vm = this.state.viewMode;
      const rm = this.state.relightMode;
      if (vm === 'camB_fixed') {
        return {
          aft: this.textures.plateCamBAft,
          fore: this.textures.plateCamBFore
        };
      }
      if (vm === 'camA' && rm === 'relight_fixed') {
        return {
          aft: this.textures.plateRelightAft && this.textures.plateRelightAft.loaded ? this.textures.plateRelightAft : this.textures.plateCamAAft,
          fore: this.textures.plateRelightFore && this.textures.plateRelightFore.loaded ? this.textures.plateRelightFore : this.textures.plateCamAFore
        };
      }
      // camA default, camA relight_unfixed, or camB_unfixed source plate
      return {
        aft: this.textures.plateCamAAft,
        fore: this.textures.plateCamAFore
      };
    }

    _computeDynamicScissorRect(cam, shuttle, includeCargoPod) {
      // Conservative 3D world bounds enclosing the rotating habitat ring (radius 155, z in [-28, 28]),
      // shuttle trajectory point (+28m margin), and optional cargo pod.
      let minU = 1.0, minV = 1.0, maxU = 0.0, maxV = 0.0;
      const expandBox = (bx0, bx1, by0, by1, bz0, bz1) => {
        const xs = [bx0, bx1], ys = [by0, by1], zs = [bz0, bz1];
        for (let ix = 0; ix < 2; ix++) {
          for (let iy = 0; iy < 2; iy++) {
            for (let iz = 0; iz < 2; iz++) {
              const clip = transformPointMat4(cam.viewProj, [xs[ix], ys[iy], zs[iz]]);
              if (clip[3] <= 1e-4) {
                minU = 0; minV = 0; maxU = 1; maxV = 1;
                return;
              }
              const u = (clip[0] / clip[3]) * 0.5 + 0.5;
              const v = (clip[1] / clip[3]) * 0.5 + 0.5;
              if (u < minU) minU = u;
              if (v < minV) minV = v;
              if (u > maxU) maxU = u;
              if (v > maxV) maxV = v;
            }
          }
        }
      };

      // Rotating habitat ring + spokes
      expandBox(-158, 158, -158, 158, -28, 28);
      // Docking bay indicator lights around mouth
      expandBox(-22, 22, -22, 22, 150, 166);
      // Cargo shuttle when visible
      if (shuttle && shuttle.alpha > 0.005) {
        const p = shuttle.pos;
        expandBox(p[0] - 28, p[0] + 28, p[1] - 24, p[1] + 24, p[2] - 32, p[2] + 32);
      }
      if (includeCargoPod) {
        expandBox(-82, -16, -54, -2, 66, 110);
      }

      minU = Math.max(0, Math.min(1, minU));
      minV = Math.max(0, Math.min(1, minV));
      maxU = Math.max(0, Math.min(1, maxU));
      maxV = Math.max(0, Math.min(1, maxV));
      if (maxU <= minU || maxV <= minV) return null;
      return [minU, minV, maxU - minU, maxV - minV];
    }

    _drawMesh(mesh) {
      if (!mesh || !mesh.vao || !mesh.indexCount) return;
      const gl = this.gl;
      gl.bindVertexArray(mesh.vao);
      gl.drawElements(gl.TRIANGLES, mesh.indexCount, mesh.indexType || gl.UNSIGNED_SHORT, 0);
      gl.bindVertexArray(null);
    }

    render(tSec) {
      if (this.disposed || !this.ready) return;
      const gl = this.gl;
      const w = this.width;
      const h = this.height;
      const aspect = w / Math.max(1, h);
      const t = (typeof tSec === 'number' && isFinite(tSec)) ? tSec : this.state.time;
      const duration = (this.spec.playback && this.spec.playback.duration_s) || 10.0;
      const tLoop = ((t % duration) + duration) % duration;
      this.state.time = t;

      const camId = (this.state.viewMode === 'camB_unfixed' || this.state.viewMode === 'camB_fixed')
        ? 'camera_B' : 'camera_A';
      const cam = computeCameraData(this.spec, camId, aspect);
      const camA = camId === 'camera_A' ? cam : computeCameraData(this.spec, 'camera_A', aspect);
      const light = this.getActiveLighting();

      const ringAngle = evalRingAngle(this.spec, tLoop);
      const shuttle = evalShuttle(this.spec, tLoop);
      this.lastFrameInfo = {
        time: t,
        loopTime: tLoop,
        ringAngleRad: ringAngle,
        shuttlePhase: shuttle.phase,
        shuttlePos: shuttle.pos
      };

      const planet = this.spec.planet || {};
      const planetCenter = planet.center_world_m || [-340.0, -4080.0, -1420.0];
      const planetRadius = planet.radius_world_m || 3600.0;
      const planetTilt = planet.axial_tilt_rad !== undefined ? planet.axial_tilt_rad : 0.22;
      // In 10s station hero loop, anchor planet rotation to rot_y_fixed_rad so t=0/10/20/30s loop seamlessly with zero pop
      // (continuous planet self-rotation is verified independently in L0 Overview via H1L0OcclusionVerifier).
      const planetRotY = planet.rot_y_fixed_rad !== undefined ? planet.rot_y_fixed_rad : 0.16;
      const isOcean = this.state.habitat === 'ocean' ? 1.0 : 0.0;

      const plates = this._selectFixedPlates();
      const platesLoaded = !!(plates.aft && plates.aft.loaded && plates.fore && plates.fore.loaded);

      const isHubCorotating = this.state.counterexample === 'hub_corotating';
      const isCamBUnfixed = this.state.viewMode === 'camB_unfixed';
      const isDebugWire = this.state.debugLayer === 'depth_proxy_wire';
      const useFixedProxyColor = isCamBUnfixed || isHubCorotating || !platesLoaded;

      const fixedModel = isHubCorotating ? mat4FromRotationZ(ringAngle) : mat4Identity();
      const fixedNormalMat = mat3NormalFromMat4(fixedModel);
      const ringModel = mat4FromRotationZ(ringAngle);
      const ringNormalMat = mat3NormalFromMat4(ringModel);

      const shuttleModel = shuttle.modelMat || mat4Mul(
        mat4FromTranslation(shuttle.pos),
        mat4FromEulerYXZDeg(shuttle.yawDeg, shuttle.pitchDeg, shuttle.rollDeg)
      );
      const shuttleNormalMat = mat3NormalFromMat4(shuttleModel);

      // Determine cargo pod integration mode
      const cargoPodFixedPlateReady = !!(this.textures.plateCargoFixed && this.textures.plateCargoFixed.loaded);
      const cargoPodUnfixedPlateReady = !!(this.textures.plateCargoUnfixed && this.textures.plateCargoUnfixed.loaded);
      let compCargoMode = 0;
      let renderCargoPodIn3D = false;
      let occludeCargoPodDepth = false;

      if (this.state.cargoMode === 'unfixed') {
        compCargoMode = cargoPodUnfixedPlateReady ? 1 : 0;
        if (!cargoPodUnfixedPlateReady) {
          // Graceful fallback if unfixed PNG not yet built
          renderCargoPodIn3D = true;
        }
      } else if (this.state.cargoMode === 'fixed') {
        if (camId === 'camera_A' && !isHubCorotating && cargoPodFixedPlateReady) {
          compCargoMode = 2; // Genuine H1 2D patch + contact shadow on hub + 3D depth occlusion!
          occludeCargoPodDepth = true;
        } else {
          // In Camera B fixed (or hub_corotating or plate fallback), render 3D cargo_pod_01.glb with Kuwahara!
          compCargoMode = 3;
          renderCargoPodIn3D = true;
        }
      }

      gl.disable(gl.SCISSOR_TEST);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);

      // =====================================================================
      // PASS 0a: Live 3D Ray-Sphere Home Planet + Deep Space -> bgPlanetFbo
      // Dirty-cached per (resolution, camera, habitat, relight, planetRotY, albedoLoaded)
      // =====================================================================
      const albedoTex = isOcean > 0.5 ? this.textures.planetOcean : this.textures.planetLand;
      const hasAlbedo = albedoTex && albedoTex.loaded ? 1 : 0;
      const bgKey = `${w}x${h}|${camId}|${this.state.habitat}|${this.state.relightMode}|${planetRotY.toFixed(6)}|${hasAlbedo}`;
      if (this._bgPlanetCacheKey !== bgKey) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbos.bgPlanet.fb);
        gl.viewport(0, 0, w, h);
        gl.disable(gl.DEPTH_TEST);
        gl.useProgram(this.programs.planetBg);
        const uP = this.uniforms.planetBg;
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, albedoTex ? albedoTex.tex : null);
        gl.uniform1i(uP.uAlbedoTex, 0);
        gl.uniform1f(uP.uHasAlbedo, hasAlbedo ? 1.0 : 0.0);
        gl.uniform3fv(uP.uCamPos, cam.eye);
        gl.uniform3fv(uP.uCamRight, cam.right);
        gl.uniform3fv(uP.uCamUp, cam.camUp);
        gl.uniform3fv(uP.uCamFwd, cam.fwd);
        gl.uniform1f(uP.uAspect, aspect);
        gl.uniform1f(uP.uTanHalfFov, cam.tanHalfFov);
        gl.uniform2f(uP.uResolution, w, h);
        gl.uniform3fv(uP.uPlanetCenter, planetCenter);
        gl.uniform1f(uP.uPlanetRadius, planetRadius);
        gl.uniform1f(uP.uTime, 0.0);
        gl.uniform1f(uP.uRotY, planetRotY);
        gl.uniform1f(uP.uTilt, planetTilt);
        gl.uniform3fv(uP.uSunDirWorld, light.sunDirWorld);
        gl.uniform1f(uP.uIsOcean, isOcean);
        gl.uniform1f(uP.uCityIntensity, 1.15);
        gl.uniform3fv(uP.uAtmoHaloRgb, light.atmoHaloRgb);
        gl.uniform3fv(uP.uRimRgb, light.rimRgb);
        gl.uniform3fv(uP.uNightCityTint, light.nightCityTint);
        gl.bindVertexArray(this.quadVao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        gl.bindVertexArray(null);
        this._bgPlanetCacheKey = bgKey;
      }

      // =====================================================================
      // PASS 1b (when needed): Fixed Proxy Projective / Corotating / Debug Wire -> fixedPlateFbo
      // =====================================================================
      if ((useFixedProxyColor || isDebugWire) && this.meshes.fixedOccluder) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbos.fixedPlate.fb);
        gl.viewport(0, 0, w, h);
        gl.clearColor(0.0, 0.0, 0.0, 0.0);
        gl.clearDepth(1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LESS);
        gl.depthMask(true);

        gl.useProgram(this.programs.proxyProject);
        const uPr = this.uniforms.proxyProject;
        gl.uniformMatrix4fv(uPr.uModel, false, fixedModel);
        gl.uniformMatrix3fv(uPr.uNormalMat, false, fixedNormalMat);
        gl.uniformMatrix4fv(uPr.uViewProj, false, cam.viewProj);
        gl.uniformMatrix4fv(uPr.uCamAViewProj, false, camA.viewProj);
        gl.uniform1i(uPr.uProjectRestPose, isHubCorotating ? 1 : 0);

        const srcAft = (this.state.relightMode === 'relight_fixed' && this.textures.plateRelightAft && this.textures.plateRelightAft.loaded)
          ? this.textures.plateRelightAft : this.textures.plateCamAAft;
        const srcFore = (this.state.relightMode === 'relight_fixed' && this.textures.plateRelightFore && this.textures.plateRelightFore.loaded)
          ? this.textures.plateRelightFore : this.textures.plateCamAFore;

        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, srcAft ? srcAft.tex : null);
        gl.uniform1i(uPr.uPlateAft, 0);
        gl.activeTexture(gl.TEXTURE1);
        gl.bindTexture(gl.TEXTURE_2D, srcFore ? srcFore.tex : null);
        gl.uniform1i(uPr.uPlateFore, 1);
        gl.uniform1f(uPr.uHasAft, srcAft && srcAft.loaded ? 1.0 : 0.0);
        gl.uniform1f(uPr.uHasFore, srcFore && srcFore.loaded ? 1.0 : 0.0);
        gl.uniform3fv(uPr.uCamPos, cam.eye);
        gl.uniform3fv(uPr.uCamAPos, camA.eye);
        gl.uniform3fv(uPr.uSunDirWorld, light.sunDirWorld);
        gl.uniform3fv(uPr.uPlanetShineDirWorld, light.planetShineDirWorld);
        gl.uniform3fv(uPr.uPlanetShineRgb, light.planetShineColor);

        let proxyMode = 3;
        if (isDebugWire) proxyMode = 2;
        else if (isHubCorotating) proxyMode = 1;
        else if (isCamBUnfixed) proxyMode = 0;
        gl.uniform1i(uPr.uMode, proxyMode);

        this._drawMesh(this.meshes.fixedOccluder);
      }

      // =====================================================================
      // PASS 0b + PASS 1a + PASS 2: Dynamic 3D FBO (with shared Hardware Depth!)
      // =====================================================================
      const dynTarget = this.fbos.dynamicMsaa || this.fbos.dynamicResolve;
      gl.bindFramebuffer(gl.FRAMEBUFFER, dynTarget.fb);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      // Step 2.1: Depth-Prepass A — Analytic Planet Sphere Depth (colorMask OFF)
      gl.colorMask(false, false, false, false);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.ALWAYS);
      gl.useProgram(this.programs.planetDepth);
      const uPd = this.uniforms.planetDepth;
      gl.uniform3fv(uPd.uCamPos, cam.eye);
      gl.uniform3fv(uPd.uCamRight, cam.right);
      gl.uniform3fv(uPd.uCamUp, cam.camUp);
      gl.uniform3fv(uPd.uCamFwd, cam.fwd);
      gl.uniform1f(uPd.uAspect, aspect);
      gl.uniform1f(uPd.uTanHalfFov, cam.tanHalfFov);
      gl.uniform3fv(uPd.uPlanetCenter, planetCenter);
      gl.uniform1f(uPd.uPlanetRadius, planetRadius);
      gl.uniformMatrix4fv(uPd.uViewProj, false, cam.viewProj);
      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);

      // Step 2.2: Depth-Prepass B — Fixed Occluder Proxy (+ optional fixed Cargo Pod) Depth Only!
      gl.depthFunc(gl.LESS);
      gl.useProgram(this.programs.depthOnly);
      const uDo = this.uniforms.depthOnly;
      gl.uniformMatrix4fv(uDo.uViewProj, false, cam.viewProj);
      if (this.meshes.fixedOccluder) {
        gl.uniformMatrix4fv(uDo.uModel, false, fixedModel);
        this._drawMesh(this.meshes.fixedOccluder);
      }
      if (occludeCargoPodDepth && this.meshes.cargoPod) {
        gl.uniformMatrix4fv(uDo.uModel, false, fixedModel);
        this._drawMesh(this.meshes.cargoPod);
      }

      // Step 2.3: Render Local 3D Dynamic Meshes (depth-tested against Planet + Fixed Hub!)
      gl.colorMask(true, true, true, true);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.useProgram(this.programs.dynamic3d);
      const uD = this.uniforms.dynamic3d;
      gl.uniformMatrix4fv(uD.uViewProj, false, cam.viewProj);
      gl.uniform3fv(uD.uCamPos, cam.eye);
      gl.uniform3fv(uD.uSunDirWorld, light.sunDirWorld);
      gl.uniform3fv(uD.uSunColor, light.sunColor);
      gl.uniform1f(uD.uSunIntensity, light.sunIntensity);
      gl.uniform3fv(uD.uPlanetShineDirWorld, light.planetShineDirWorld);
      gl.uniform3fv(uD.uPlanetShineColor, light.planetShineColor);
      gl.uniform1f(uD.uPlanetShineIntensity, light.planetShineIntensity);
      gl.uniform3fv(uD.uAmbientSpaceRgb, light.ambientSpaceRgb);
      gl.uniform1i(uD.uCounterexample, this.state.counterexample === 'ochre_locked' ? 1 : (isHubCorotating ? 2 : 0));
      gl.uniform1f(uD.uTime, tLoop);

      // 2.3a Rotating Habitat Ring + 3 Spokes + Ochre Maintenance Sector
      if (this.meshes.habitatRing) {
        gl.uniformMatrix4fv(uD.uModel, false, ringModel);
        gl.uniformMatrix3fv(uD.uNormalMat, false, ringNormalMat);
        gl.uniform1i(uD.uObjectType, 0);
        gl.uniform1f(uD.uObjectAlpha, 1.0);
        gl.uniform1f(uD.uRcsBrake, 0.0);
        this._drawMesh(this.meshes.habitatRing);
      }

      // 2.3b Optional 3D Cargo Pod (in Camera B fixed or fallback)
      if (renderCargoPodIn3D && this.meshes.cargoPod) {
        gl.uniformMatrix4fv(uD.uModel, false, fixedModel);
        gl.uniformMatrix3fv(uD.uNormalMat, false, fixedNormalMat);
        gl.uniform1i(uD.uObjectType, 2);
        gl.uniform1f(uD.uObjectAlpha, 1.0);
        gl.uniform1f(uD.uRcsBrake, 0.0);
        this._drawMesh(this.meshes.cargoPod);
      }

      // 2.3c Approaching Cargo Shuttle (supports smooth entry/enclosure alpha fade)
      if (this.meshes.cargoShuttle && shuttle.alpha > 0.005) {
        if (shuttle.alpha < 0.995) {
          gl.enable(gl.BLEND);
          gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
        }
        gl.uniformMatrix4fv(uD.uModel, false, shuttleModel);
        gl.uniformMatrix3fv(uD.uNormalMat, false, shuttleNormalMat);
        gl.uniform1i(uD.uObjectType, 1);
        gl.uniform1f(uD.uObjectAlpha, shuttle.alpha);
        gl.uniform1f(uD.uRcsBrake, shuttle.rcsBrake);
        this._drawMesh(this.meshes.cargoShuttle);
        gl.disable(gl.BLEND);
      }

      // Step 2.4: Additive Cold-Gas RCS Braking Puffs & Docking Guide Lights
      this._renderAdditiveFx(cam, shuttle, fixedModel, shuttleModel, tLoop);

      // Resolve MSAA -> dynamicResolve.tex if MSAA is active
      if (this.fbos.dynamicMsaa) {
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.fbos.dynamicMsaa.fb);
        gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, this.fbos.dynamicResolve.fb);
        gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
        gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
      }

      // =====================================================================
      // PASS 3: T7 Dynamic Layer Isolation — Structure Tensor + Anisotropic Kuwahara
      // Runs STRICTLY on dynamicResolve (0% blur on Planet or 2D Painted Fixed Plates!)
      // =====================================================================
      let finalDynamicTex = this.fbos.dynamicResolve.tex;
      if (this.state.kuwaharaEnabled && this.state.kuwaharaMix > 0.001) {
        const scissor = this._computeDynamicScissorRect(cam, shuttle, renderCargoPodIn3D);
        this._runKuwaharaPass(scissor);
        finalDynamicTex = this.fbos.dynamicKuw.tex;
      }

      // =====================================================================
      // PASS 4: Final Scene Compositor -> Default Screen Framebuffer
      // =====================================================================
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.BLEND);
      gl.disable(gl.SCISSOR_TEST);

      gl.useProgram(this.programs.composite);
      const uC = this.uniforms.composite;

      const bindTex = (unit, loc, texObj) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, texObj || null);
        gl.uniform1i(loc, unit);
      };

      bindTex(0, uC.uBgPlanetTex, this.fbos.bgPlanet.tex);
      bindTex(1, uC.uPlateAftTex, plates.aft ? plates.aft.tex : null);
      bindTex(2, uC.uPlateForeTex, plates.fore ? plates.fore.tex : null);
      bindTex(3, uC.uFixedProxyTex, this.fbos.fixedPlate.tex);
      gl.uniform1f(uC.uUseFixedProxy, useFixedProxyColor ? 1.0 : 0.0);

      bindTex(4, uC.uCargoShadowTex, this.textures.plateCargoShadow ? this.textures.plateCargoShadow.tex : null);
      const cargoTex = compCargoMode === 1
        ? (this.textures.plateCargoUnfixed ? this.textures.plateCargoUnfixed.tex : null)
        : (this.textures.plateCargoFixed ? this.textures.plateCargoFixed.tex : null);
      bindTex(5, uC.uCargoPodTex, cargoTex);
      gl.uniform1i(uC.uCargoMode, compCargoMode);

      bindTex(6, uC.uDynamicTex, finalDynamicTex);
      bindTex(7, uC.uDebugWireTex, this.fbos.fixedPlate.tex);

      const debugMap = {
        composite: 0,
        planet_only: 1,
        plates_only: 2,
        dynamic_3d_only: 3,
        depth_proxy_wire: 4
      };
      gl.uniform1i(uC.uDebugLayer, debugMap[this.state.debugLayer] || 0);

      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);
    }

    _renderAdditiveFx(cam, shuttle, fixedModel, shuttleModel, t) {
      const gl = this.gl;
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(false);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);

      gl.useProgram(this.programs.fxSprite);
      const uF = this.uniforms.fxSprite;
      gl.uniformMatrix4fv(uF.uViewProj, false, cam.viewProj);
      gl.bindVertexArray(this.fxVao);

      // 1. Docking bay guide beacons around mouth (z = 158.6m, radius 15.6m)
      // Shift from warm amber during approach to crisp docking-green when shuttle crosses threshold
      const dockedRatio = Math.max(0, Math.min(1, (176.0 - shuttle.pos[2]) / 22.0));
      const beaconCol = [
        0.96 * (1 - dockedRatio) + 0.28 * dockedRatio,
        0.74 * (1 - dockedRatio) + 0.94 * dockedRatio,
        0.34 * (1 - dockedRatio) + 0.72 * dockedRatio
      ];
      const pulse = 0.78 + 0.22 * Math.sin(t * (Math.PI * 2.0 * 7.0 / 10.0));
      gl.uniform3fv(uF.uRightAxis, cam.right);
      gl.uniform3fv(uF.uUpAxis, cam.camUp);
      gl.uniform3fv(uF.uColor, beaconCol);
      gl.uniform1f(uF.uIntensity, 0.75 * pulse);
      gl.uniform1i(uF.uShape, 0);
      gl.uniform2f(uF.uSize, 3.2, 3.2);

      const angles = [Math.PI * 0.25, Math.PI * 0.75, Math.PI * 1.25, Math.PI * 1.75];
      for (let i = 0; i < angles.length; i++) {
        const lx = Math.cos(angles[i]) * 15.6;
        const ly = Math.sin(angles[i]) * 15.6;
        const wp = transformPointMat4(fixedModel, [lx, ly, 158.8]);
        gl.uniform3f(uF.uWorldCenter, wp[0], wp[1], wp[2]);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }

      // 2. Shuttle forward cold-gas RCS braking plumes
      if (shuttle.rcsBrake > 0.05 && shuttle.alpha > 0.05) {
        // Shuttle nose points along local -Z, so braking jets fire forward (-Z)
        const fwdAxis = vec3Normalize([
          -shuttleModel[8],
          -shuttleModel[9],
          -shuttleModel[10]
        ]);
        const toCam = vec3Normalize(vec3Sub(cam.eye, shuttle.pos));
        const sideAxis = vec3Normalize(vec3Cross(fwdAxis, toCam));
        const plumeLen = 5.5 + shuttle.rcsBrake * 10.5;
        const plumeWidth = 2.0 + shuttle.rcsBrake * 1.6;
        const flicker = 0.88 + 0.12 * Math.sin(t * (Math.PI * 2.0 * 54.0 / 10.0));

        gl.uniform3fv(uF.uRightAxis, sideAxis);
        gl.uniform3fv(uF.uUpAxis, fwdAxis);
        gl.uniform3f(uF.uColor, 0.72, 0.88, 1.0);
        gl.uniform1f(uF.uIntensity, shuttle.rcsBrake * shuttle.alpha * 0.58 * flicker);
        gl.uniform1i(uF.uShape, 1);
        gl.uniform2f(uF.uSize, plumeWidth, plumeLen);

        const nozzles = [
          [-7.2,  4.4, -19.5],
          [ 7.2,  4.4, -19.5],
          [-7.2, -4.4, -19.5],
          [ 7.2, -4.4, -19.5]
        ];
        for (let i = 0; i < nozzles.length; i++) {
          const n = nozzles[i];
          const wp = transformPointMat4(shuttleModel, [n[0], n[1], n[2] - plumeLen * 0.85]);
          gl.uniform3f(uF.uWorldCenter, wp[0], wp[1], wp[2]);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        }
      }

      gl.bindVertexArray(null);
      gl.disable(gl.BLEND);
      gl.depthMask(true);
    }

    _runKuwaharaPass(scissorRect) {
      const gl = this.gl;
      const w = this.width;
      const h = this.height;

      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.BLEND);

      // Clear target FBO cleanly before scissor-restricted passes
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbos.dynamicKuw.fb);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      if (scissorRect) {
        const pad = 16;
        const sx = Math.max(0, Math.floor(scissorRect[0] * w) - pad);
        const sy = Math.max(0, Math.floor(scissorRect[1] * h) - pad);
        const sw = Math.min(w - sx, Math.ceil(scissorRect[2] * w) + pad * 2);
        const sh = Math.min(h - sy, Math.ceil(scissorRect[3] * h) + pad * 2);
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(sx, sy, Math.max(1, sw), Math.max(1, sh));
      }

      // Pass 3a: Structure Tensor -> tensorFbo
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbos.tensor.fb);
      gl.viewport(0, 0, w, h);
      gl.useProgram(this.programs.tensor);
      const uT = this.uniforms.tensor;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.fbos.dynamicResolve.tex);
      gl.uniform1i(uT.uDynFbo, 0);
      gl.uniform2f(uT.uTexel, 1.0 / w, 1.0 / h);
      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // Pass 3b: 8-Sector Anisotropic Kuwahara -> dynamicKuwFbo
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbos.dynamicKuw.fb);
      gl.viewport(0, 0, w, h);
      gl.useProgram(this.programs.kuwahara);
      const uK = this.uniforms.kuwahara;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.fbos.dynamicResolve.tex);
      gl.uniform1i(uK.uDynFbo, 0);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.fbos.tensor.tex);
      gl.uniform1i(uK.uTensorFbo, 1);
      gl.uniform2f(uK.uTexel, 1.0 / w, 1.0 / h);
      gl.uniform1f(uK.uRadius, this.state.kuwaharaRadius);
      gl.uniform1f(uK.uMixWeight, this.state.kuwaharaMix);
      gl.uniform1f(uK.uStyleWarmth, 1.0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);

      if (scissorRect) {
        gl.disable(gl.SCISSOR_TEST);
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }

    // GPU-fenced single frame measurement (1x1 gl.readPixels forces full GPU drain)
    measureFrameSyncMs(tSec) {
      if (this.disposed || !this.ready) return 0;
      const gl = this.gl;
      const t0 = performance.now();
      this.render(tSec !== undefined ? tSec : this.state.time);
      gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this._fencePixel);
      return performance.now() - t0;
    }

    getLiveWebGLResourceCount() {
      if (this.disposed) return 0;
      let count = 0;
      const texKeys = Object.keys(this.textures || {});
      for (let i = 0; i < texKeys.length; i++) {
        if (this.textures[texKeys[i]] && this.textures[texKeys[i]].tex) count++;
      }
      const fboKeys = Object.keys(this.fbos || {});
      for (let i = 0; i < fboKeys.length; i++) {
        const f = this.fbos[fboKeys[i]];
        if (!f) continue;
        if (f.fb) count++;
        if (f.tex) count++;
        if (f.colorRb) count++;
        if (f.depthRb) count++;
      }
      const meshKeys = Object.keys(this.meshes || {});
      for (let i = 0; i < meshKeys.length; i++) {
        const m = this.meshes[meshKeys[i]];
        if (!m) continue;
        if (m.vao) count++;
        if (m.indexBuffer) count++;
        if (m.vertexBuffers) count += m.vertexBuffers.length;
      }
      const progKeys = Object.keys(this.programs || {});
      for (let i = 0; i < progKeys.length; i++) {
        if (this.programs[progKeys[i]]) count++;
      }
      if (this.quadVao) count++;
      if (this.fxVao) count++;
      if (this.fxVbo) count++;
      return count;
    }

    getTelemetry() {
      let loadedBytes = 0;
      let residentVramBytes = 0;
      const platesLoaded = {};

      const texKeys = Object.keys(this.textures);
      for (let i = 0; i < texKeys.length; i++) {
        const k = texKeys[i];
        const t = this.textures[k];
        if (!t) continue;
        loadedBytes += t.byteLength || 0;
        residentVramBytes += t.vramBytes || 0;
        if (k.indexOf('plate') === 0) {
          platesLoaded[k] = !!t.loaded;
        }
      }

      const fboKeys = Object.keys(this.fbos);
      for (let i = 0; i < fboKeys.length; i++) {
        const f = this.fbos[fboKeys[i]];
        if (f) residentVramBytes += f.vramBytes || 0;
      }

      const glbStats = {};
      const meshKeys = Object.keys(this.meshes);
      for (let i = 0; i < meshKeys.length; i++) {
        const k = meshKeys[i];
        const m = this.meshes[k];
        if (!m) {
          glbStats[k] = { loaded: false, byteLength: 0, gpuBytes: 0, triangleCount: 0, vertexCount: 0 };
          continue;
        }
        const bLen = m.byteLength || 0;
        const gBytes = m.gpuBytes || 0;
        loadedBytes += bLen;
        residentVramBytes += gBytes;
        glbStats[k] = {
          loaded: true,
          byteLength: bLen,
          gpuBytes: gBytes,
          triangleCount: m.triangleCount || 0,
          vertexCount: m.vertexCount || 0
        };
      }

      this._checkGlErrors();

      let glRenderer = 'WebGL2';
      if (this.gl && !this.disposed) {
        try {
          const dbg = this.gl.getExtension('WEBGL_debug_renderer_info');
          glRenderer = dbg
            ? this.gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL)
            : this.gl.getParameter(this.gl.RENDERER);
        } catch (_) {
          glRenderer = 'WebGL2';
        }
      }

      return {
        width: this.width,
        height: this.height,
        renderer: String(glRenderer || 'WebGL2'),
        msaaSamples: this.fbos.dynamicMsaa ? this.fbos.dynamicMsaa.samples : 1,
        loadedBytes,
        residentVramBytes,
        liveWebGLResources: this.getLiveWebGLResourceCount(),
        glErrors: this.glErrors,
        t5Enabled: false,
        disposed: this.disposed,
        platesLoaded,
        glbStats,
        lastFrameInfo: this.lastFrameInfo
      };
    }

    dispose() {
      if (this.disposed) return;
      this.disposed = true;
      this.ready = false;
      const gl = this.gl;
      if (!gl) return;

      this._destroyFbos();

      const texKeys = Object.keys(this.textures);
      for (let i = 0; i < texKeys.length; i++) {
        const t = this.textures[texKeys[i]];
        if (t && t.tex) gl.deleteTexture(t.tex);
      }
      this.textures = {};

      const meshKeys = Object.keys(this.meshes);
      for (let i = 0; i < meshKeys.length; i++) {
        const m = this.meshes[meshKeys[i]];
        if (m && typeof m.dispose === 'function') {
          try { m.dispose(); } catch (_) { /* ignore */ }
        }
      }
      this.meshes = {};

      const progKeys = Object.keys(this.programs);
      for (let i = 0; i < progKeys.length; i++) {
        if (this.programs[progKeys[i]]) gl.deleteProgram(this.programs[progKeys[i]]);
      }
      this.programs = {};
      this.uniforms = {};

      if (this.quadVao) { gl.deleteVertexArray(this.quadVao); this.quadVao = null; }
      if (this.fxVao) { gl.deleteVertexArray(this.fxVao); this.fxVao = null; }
      if (this.fxVbo) { gl.deleteBuffer(this.fxVbo); this.fxVbo = null; }
    }
  }

  window.H1OrbitRenderer = H1OrbitRenderer;
})();
