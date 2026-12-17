#version 300 es
precision highp float;

// Starfire H9 — Style E Classical Oil-Painted Prussian-Blue Deep Space + Blazing Golden Star
// with Procedural Fibrous Warm-Amber Magnetic Corona Prominences & Plasma Loops.
//
// Strictly 1 fullscreen triangle draw, 1 texture unit (uBrushTex on Unit 0), and writes exact
// projected `gl_FragDepth` on Star sphere hit (`R_star = 1.0`, `1.0` on miss) so all 4 orbiting
// Dyson rings & 8,192 hex sails depth-occlude behind the Star cleanly.
//
// Fast-path architecture:
//   - Single cube-face UV projection drives BOTH the oil-painted Prussian-blue sky brush relief
//     (1 texture lookup instead of 6 triplanar lookups) AND world-locked classical field stars.
//   - Fast 2D polar curl/streamer noise runs strictly inside `rNorm < 2.05` around the solar limb,
//     keeping far-field View A LOD 2 fast (>= 10x SwiftShader sync speedup vs 8,192 full LOD 0).
//
// Palette aligned with h8b_dyson_spec.json:
//   - Deep Prussian-blue classical oil-painted space sky: #0f2145 ([0.06, 0.13, 0.27])
//   - Blazing golden solar core: #ffe8ad ([1.00, 0.91, 0.68])
//   - Fibrous warm-amber magnetic corona prominences: #f58524 ([0.96, 0.52, 0.14])

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBrushTex;
uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform mat4 uViewProj;
uniform float uTime;
uniform float uStarRadius;

float hash21(vec2 p) {
  p = fract(p * vec2(234.34, 435.345));
  p += dot(p, p + 34.23);
  return fract(p.x * p.y);
}

float hash31(vec3 p) {
  p = fract(p * vec3(443.897, 441.423, 437.195));
  p += dot(p, p.yzx + 19.19);
  return fract((p.x + p.y) * p.z);
}

float vnoise2(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash21(i);
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
  float v = 0.65 * vnoise2(p);
  v += 0.35 * vnoise2(p * 2.13 + vec2(3.7, -2.4));
  return v;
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

vec3 evalPrussianPaintedSky(vec3 dir, out float brushVal) {
  // Classical oil-painted Prussian-blue base (#0f2145 = [0.06, 0.13, 0.27])
  vec3 colDeepPrussian = vec3(0.038, 0.084, 0.185);
  vec3 colMidPrussian  = vec3(0.062, 0.132, 0.272); // exact #0f2145 anchor!
  vec3 colCobaltCloud  = vec3(0.095, 0.188, 0.355);

  // Dominant cube-face projection (world-locked, shared across sky brush & pinpoint stars!)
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

  // Single world-locked impasto canvas brush sample (GL_REPEAT seamless!)
  brushVal = texture(uBrushTex, faceUv * 2.2 + vec2(faceId * 0.19, faceId * 0.37)).r;

  // Subtle diagonal cosmic dust axis matching H8b Shot 1 (upper-left to lower-right)
  float bandAxis = dot(dir, normalize(vec3(0.48, 0.78, 0.40)));
  float band = exp(-pow((bandAxis + 0.06) * 2.8, 2.0));

  float nebMacro = fbm2(faceUv * 3.1 + vec2(faceId * 4.3 + 1.4, -0.8));
  float nebDetail = vnoise2(faceUv * 6.8 + vec2(-2.3, faceId * 2.7 + 3.1));

  vec3 col = mix(colDeepPrussian, colMidPrussian, 0.42 + 0.58 * nebMacro);
  col = mix(col, colCobaltCloud, band * smoothstep(0.38, 0.78, nebDetail) * 0.46);

  // Delicate warm dusty amber-ochre cosmic nebula wisps (visible upper-left & lower-right in H8b Shot 1)
  float dustWisp = band * smoothstep(0.46, 0.82, nebMacro * 0.6 + nebDetail * 0.4);
  vec3 warmDustCol = vec3(0.32, 0.22, 0.12);
  col += warmDustCol * dustWisp * (0.16 + 0.16 * brushVal);

  // Subtle classical oil-painting brushstroke relief across the Prussian sky
  col *= (0.87 + 0.26 * brushVal);

  // World-locked cube-face fine stars (crisp, restrained, classical astronomical feel)
  vec2 cpx = (faceUv * 0.5 + 0.5) * 1440.0;

  vec2 cell1 = floor(cpx / 22.0);
  vec2 loc1 = cpx - cell1 * 22.0;
  float h1 = hash21(cell1 + vec2(faceId * 17.3, faceId * 9.1));
  if (h1 > 0.60) {
    vec2 sp1 = vec2(3.5 + fract(h1 * 37.3) * 15.0, 3.5 + fract(h1 * 91.7) * 15.0);
    float d1 = length(loc1 - sp1);
    float px1 = 1.0 - smoothstep(0.30, 1.05, d1);
    float mag1 = smoothstep(0.60, 0.99, h1);
    vec3 sCol1 = mix(vec3(0.76, 0.86, 1.00), vec3(1.00, 0.92, 0.78), fract(h1 * 19.3));
    col += sCol1 * (px1 * mag1 * 0.50);
  }

  vec2 sh = cpx + vec2(19.0, 31.0);
  vec2 cell2 = floor(sh / 58.0);
  vec2 loc2 = sh - cell2 * 58.0;
  float h2 = hash21(cell2 + vec2(faceId * 29.7, faceId * 13.3));
  if (h2 > 0.78) {
    vec2 sp2 = vec2(7.0 + fract(h2 * 43.1) * 44.0, 7.0 + fract(h2 * 83.9) * 44.0);
    float d2 = length(loc2 - sp2);
    float core2 = 1.0 - smoothstep(0.28, 1.25, d2);
    vec3 sCol2 = mix(vec3(0.84, 0.91, 1.00), vec3(1.00, 0.94, 0.80), fract(h2 * 23.7));
    col += sCol2 * (core2 * 0.66);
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

    // Slow dignified solar rotation + painterly convective granulation
    float rotA = uTime * 0.032;
    float cs = cos(rotA);
    float sn = sin(rotA);
    vec3 nRot = vec3(n.x * cs - n.z * sn, n.y, n.x * sn + n.z * cs);

    float granMacro = 0.62 * vnoise3(nRot * 4.8 + vec3(1.3, 0.7, -2.1))
                    + 0.38 * vnoise3(nRot * 9.8 + vec3(-3.1, 2.4, 4.2));
    vec2 starUv = vec2(atan(nRot.z, nRot.x) * 0.6366, nRot.y * 1.4);
    float brushStar = texture(uBrushTex, starUv * 1.8).r;
    float cell = clamp(granMacro * 0.76 + brushStar * 0.24, 0.0, 1.0);

    // Classical painterly Eddington limb darkening aligned to #ffe8ad core -> #f58524 amber limb
    float ld = 0.28 + 0.72 * pow(mu, 0.46);
    float hotFac = clamp(ld + (cell - 0.5) * 0.26 * (0.40 + 0.60 * mu), 0.0, 1.18);

    vec3 colLimb = vec3(0.92, 0.48, 0.13);
    vec3 colMid  = vec3(0.99, 0.78, 0.34);
    vec3 colCore = vec3(1.00, 0.94, 0.76);

    vec3 starCol = mix(colLimb, colMid, smoothstep(0.16, 0.60, hotFac));
    starCol = mix(starCol, colCore, smoothstep(0.56, 1.00, hotFac));

    float mottle = smoothstep(0.32, 0.16, granMacro) * smoothstep(0.12, 0.65, mu);
    starCol = mix(starCol, vec3(0.90, 0.50, 0.14), mottle * 0.28);

    float limbEdge = pow(1.0 - mu, 3.2);
    starCol += vec3(0.98, 0.68, 0.22) * limbEdge * 0.24;

    fragColor = vec4(clamp(starCol, 0.0, 1.0), 1.0);
    return;
  }

  // Miss: write far depth 1.0 so all foreground & mid Dyson structures depth-test cleanly
  gl_FragDepth = 1.0;
  float brushSky = 0.5;
  vec3 bg = evalPrussianPaintedSky(rd, brushSky);

  // ---------------------------------------------------------------------------
  // Procedural Fibrous Warm-Amber Magnetic Corona Prominences & Plasma Loops (#f58524)
  // Fast seamless 2D polar curl noise restricted to rNorm < 2.05 around Star limb
  // ---------------------------------------------------------------------------
  float camDist = sqrt(max(camDist2, 1e-4));
  vec3 toStarDir = -uCamPos / camDist;
  float cosAng = clamp(dot(rd, toStarDir), -1.0, 1.0);
  float ang = acos(cosAng);
  float starHalfAng = asin(clamp(R / max(camDist, R + 0.01), 0.0, 0.999));
  float excessAng = max(0.0, ang - starHalfAng);
  float rNorm = excessAng / max(starHalfAng, 0.035);

  float frontMask = smoothstep(-0.22, 0.24, cosAng);
  if (frontMask > 0.001 && rNorm < 3.6) {
    float radialTaper = smoothstep(3.6, 1.45, rNorm);
    vec3 colChromosphere = vec3(1.00, 0.91, 0.66); // #ffe8ad
    vec3 colAmberCorona  = vec3(0.96, 0.52, 0.14); // #f58524 exact H8b anchor!
    vec3 colBurntOuter   = vec3(0.76, 0.33, 0.09);

    vec3 coronaCol = colBurntOuter * (exp(-rNorm * 1.05) * 0.17 + exp(-rNorm * 0.60) * 0.038) * radialTaper;

    if (rNorm < 2.05) {
      // Stable world-locked tangent basis around toStarDir
      vec3 worldUpRef = abs(toStarDir.y) < 0.92 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
      vec3 starTanU = normalize(cross(worldUpRef, toStarDir));
      vec3 starTanV = normalize(cross(toStarDir, starTanU));

      vec3 perp = rd - toStarDir * cosAng;
      float px = dot(perp, starTanU);
      float py = dot(perp, starTanV);
      float phi = atan(py, px);
      vec2 limb2 = vec2(cos(phi), sin(phi));

      // Seamless 2D periodic polar curl & coronal streamers (zero +/-PI seam!)
      float curlA = fbm2(limb2 * 2.9 + vec2(rNorm * 1.4, uTime * 0.035 - rNorm * 0.7)) - 0.5;
      float phiWarped = phi + curlA * 0.68 * smoothstep(0.0, 0.55, rNorm);
      vec2 warped2 = vec2(cos(phiWarped), sin(phiWarped));

      float stream1 = fbm2(warped2 * 5.8 + vec2(rNorm * 1.25 - uTime * 0.025, 1.7));
      float stream2 = vnoise2(warped2 * 12.2 + vec2(rNorm * 2.3 - uTime * 0.04, -3.1));
      float fibers = smoothstep(0.32, 0.78, stream1 * 0.62 + stream2 * 0.38);

      // Arching magnetic prominence loops hugging rNorm in [0.06 .. 0.48]
      float loopWave = 0.5 + 0.5 * sin(phiWarped * 5.0 + curlA * 4.5);
      float loopArchH = 0.14 + 0.32 * pow(loopWave, 1.7) * (0.65 + 0.70 * stream1);
      float loopBand = exp(-pow((rNorm - loopArchH) * 8.5, 2.0)) * smoothstep(0.36, 0.82, loopWave) * (0.45 + 0.75 * fibers);
      float wispTails = exp(-rNorm * 2.35) * pow(fibers, 1.35) * 0.88;

      float painterlyMask = 0.82 + 0.36 * brushSky;
      float innerRim = exp(-rNorm * 6.2) * 0.95;
      float midCorona = exp(-rNorm * 2.15) * (0.42 + 0.52 * fibers) * painterlyMask;
      float innerFade = smoothstep(2.05, 1.35, rNorm);

      coronaCol += (
        colChromosphere * innerRim +
        mix(colAmberCorona, colChromosphere, 0.28) * (loopBand * 0.80 + wispTails * 0.60) +
        colAmberCorona * midCorona * 0.62
      ) * innerFade;
    }

    bg += coronaCol * frontMask * radialTaper;
  }

  fragColor = vec4(clamp(bg, 0.0, 1.0), 1.0);
}
