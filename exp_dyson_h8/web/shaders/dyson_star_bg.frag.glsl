#version 300 es
precision highp float;

// Starfire H8 — World-Locked 3D Starfield + Blazing Sunlit Equatorial Star Shader.
//
// Renders the central Star at [0, 0, 0] (radius = uStarRadius = 1.0) in 1 fullscreen triangle
// draw with 0 textures, AND writes exact projected `gl_FragDepth` on sphere hit (1.0 on miss)
// so orbiting Dyson Swarm collectors passing behind the Star are 100% depth-occluded with
// zero extra draw calls.
//
// Style E Industrial Sci-Fi Palette:
//   - Limb-darkened warm ivory-gold photosphere + subtle convective granulation
//   - Warm golden corona halo (restrained optical glare; zero neon purple/cyan)
//   - Deep cool-slate starfield background

in vec2 vUv;
out vec4 fragColor;

uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform mat4 uViewProj;
uniform float uTime;
uniform float uStarRadius;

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

float fbmStar(vec3 p) {
  float v = 0.54 * vnoise3(p);
  v += 0.30 * vnoise3(p * 2.13 + vec3(3.7, -2.4, 5.1));
  v += 0.16 * vnoise3(p * 4.47 + vec3(-6.2, 4.9, 1.8));
  return v;
}

vec3 evalDeepSpaceStarfield(vec3 dir) {
  // Subtle cool-slate galactic dust plane (strictly restrained industrial deep space)
  float bandAxis = dot(dir, normalize(vec3(-0.30, 0.84, 0.45)));
  float band = exp(-pow((bandAxis + 0.04) * 3.6, 2.0));
  vec3 col = mix(vec3(0.010, 0.017, 0.032), vec3(0.024, 0.039, 0.068), band * 0.62);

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

  // Fine crisp background stars
  vec2 cell1 = floor(cpx / 20.0);
  vec2 loc1 = cpx - cell1 * 20.0;
  float h1 = hash31(vec3(cell1, faceId * 7.3 + 1.9));
  if (h1 > 0.58) {
    vec2 sp1 = vec2(3.0 + fract(h1 * 37.3) * 14.0, 3.0 + fract(h1 * 91.7) * 14.0);
    float d1 = length(loc1 - sp1);
    float px1 = 1.0 - smoothstep(0.32, 1.05, d1);
    float mag1 = smoothstep(0.58, 0.99, h1);
    vec3 sCol1 = mix(vec3(0.76, 0.85, 0.98), vec3(1.0, 0.92, 0.78), fract(h1 * 19.3));
    col += sCol1 * (px1 * mag1 * 0.52);
  }

  // Sparse bright navigation stars
  vec2 sh = cpx + vec2(19.0, 31.0);
  vec2 cell2 = floor(sh / 54.0);
  vec2 loc2 = sh - cell2 * 54.0;
  float h2 = hash31(vec3(cell2, faceId * 13.7 + 6.3));
  if (h2 > 0.76) {
    vec2 sp2 = vec2(6.0 + fract(h2 * 43.1) * 42.0, 6.0 + fract(h2 * 83.9) * 42.0);
    float d2 = length(loc2 - sp2);
    float core2 = 1.0 - smoothstep(0.30, 1.25, d2);
    vec3 sCol2 = mix(vec3(0.84, 0.91, 1.0), vec3(1.0, 0.94, 0.80), fract(h2 * 23.7));
    col += sCol2 * (core2 * 0.68);
  }

  return col;
}

void main() {
  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rd = normalize(
    uCamFwd +
    uCamRight * (ndc.x * uAspect * uTanHalfFov) +
    uCamUp * (ndc.y * uTanHalfFov)
  );

  float R = max(uStarRadius, 0.1);
  float b = dot(uCamPos, rd);
  float camDist2 = dot(uCamPos, uCamPos);
  float c = camDist2 - R * R;
  float disc = b * b - c;

  bool hitStar = false;
  float tHit = -1.0;
  if (disc >= 0.0) {
    tHit = -b - sqrt(max(disc, 0.0));
    if (tHit > 0.0) hitStar = true;
  }

  if (hitStar) {
    vec3 hitPos = uCamPos + rd * tHit;
    vec4 clip = uViewProj * vec4(hitPos, 1.0);
    float ndcZ = clip.z / max(clip.w, 1e-6);
    gl_FragDepth = clamp(ndcZ * 0.5 + 0.5, 0.0, 1.0);

    vec3 n = normalize(hitPos);
    float mu = clamp(dot(n, -rd), 0.0, 1.0);

    // Subtle animated convective granulation on photosphere
    float rotA = uTime * 0.045;
    float cs = cos(rotA);
    float sn = sin(rotA);
    vec3 nRot = vec3(n.x * cs - n.z * sn, n.y, n.x * sn + n.z * cs);
    float granMacro = fbmStar(nRot * 5.6 + vec3(1.3, 0.7, -2.1));
    float granFine = vnoise3(nRot * 17.5 + vec3(uTime * 0.08, -uTime * 0.05, 4.2));
    float cell = clamp(granMacro * 0.72 + granFine * 0.28, 0.0, 1.0);

    // Eddington-style warm solar limb darkening
    float ld = 0.24 + 0.76 * pow(mu, 0.54);
    float hotFac = clamp(ld + (cell - 0.5) * 0.22 * (0.35 + 0.65 * mu), 0.0, 1.15);

    vec3 colLimb = vec3(0.84, 0.42, 0.12);
    vec3 colMid  = vec3(0.98, 0.76, 0.34);
    vec3 colCore = vec3(1.00, 0.96, 0.85);

    vec3 starCol = mix(colLimb, colMid, smoothstep(0.18, 0.62, hotFac));
    starCol = mix(starCol, colCore, smoothstep(0.58, 1.02, hotFac));
    // Subtle sunspot darkening patches for photosphere texture readability
    float spot = smoothstep(0.24, 0.14, granMacro) * smoothstep(0.15, 0.55, mu);
    starCol *= (1.0 - spot * 0.28);

    fragColor = vec4(clamp(starCol, 0.0, 1.0), 1.0);
    return;
  }

  // Miss: write far plane 1.0 so foreground collectors are never occluded
  gl_FragDepth = 1.0;
  vec3 bg = evalDeepSpaceStarfield(rd);

  // Restrained warm golden corona halo + soft equatorial coronal streamers
  float camDist = sqrt(max(camDist2, 1e-4));
  vec3 toStarDir = -uCamPos / camDist;
  float cosAng = clamp(dot(rd, toStarDir), -1.0, 1.0);
  float ang = acos(cosAng);
  float starHalfAng = asin(clamp(R / max(camDist, R + 0.01), 0.0, 0.999));
  float excessAng = max(0.0, ang - starHalfAng);
  float normExcess = excessAng / max(starHalfAng, 0.035);

  // Subtle radial streamer modulation around the star limb
  vec3 perp = rd - toStarDir * cosAng;
  float pLen = length(perp);
  vec3 perpN = pLen > 1e-5 ? (perp / pLen) : vec3(1.0, 0.0, 0.0);
  float streamNoise = 0.82 + 0.18 * vnoise3(perpN * 4.2 + vec3(uTime * 0.04, 0.0, -uTime * 0.03));

  float innerCorona = exp(-normExcess * 3.4) * 0.78 * streamNoise;
  float outerCorona = exp(-normExcess * 0.95) * 0.24;
  float wideGlare = exp(-normExcess * 0.28) * 0.065;

  vec3 coronaCol =
    vec3(1.00, 0.85, 0.54) * innerCorona +
    vec3(0.92, 0.62, 0.25) * outerCorona +
    vec3(0.55, 0.38, 0.18) * wideGlare;

  // Fade halo gently when star is behind camera
  float frontMask = smoothstep(-0.25, 0.25, cosAng);
  vec3 finalBg = bg + coronaCol * frontMask;

  fragColor = vec4(clamp(finalBg, 0.0, 1.0), 1.0);
}
