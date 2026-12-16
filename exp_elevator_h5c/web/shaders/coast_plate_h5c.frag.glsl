#version 300 es
precision highp float;

// Starfire H5c — Tier 0 Equatorial Coast Anchor Plate Shader (WebGL2 ES 3.00).
//
// Renders swappable H6/H6b unmarked coastal plates onto #glCanvas using a single
// fullscreen triangle (gl_VertexID) with:
//   - Aspect-preserving fit (uViewport, uTexSize) with exact 1:1 mapping at matching aspect
//   - Faithful sRGB pass-through (ZERO unwanted double-gamma or color grading shift)
//   - Clean procedural coastal-sky/sea/anchor fallback (uFallbackMode == 1) used ONLY
//     if the H6 coast plate fails to load (HTTP 404 or SHA-256 mismatch), guaranteeing
//     zero black screen and zero WebGL errors.

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uCoastTex;
uniform vec2 uViewport;
uniform vec2 uTexSize;
uniform int uFallbackMode;
uniform float uShotIndex;
uniform float uTime;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash21(i + vec2(0.0, 0.0));
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
  float v = 0.55 * vnoise2(p);
  v += 0.30 * vnoise2(p * 2.13 + vec2(4.2, 1.7));
  v += 0.15 * vnoise2(p * 4.41 + vec2(-2.9, 6.3));
  return v;
}

vec3 renderProceduralCoastFallback(vec2 uv, float shotIdx, float tSec) {
  // Match H6 camera horizon fractions (Shot 1: 0.501 top-down -> 0.499 bottom-up;
  // Shot 2 waterline upward: 0.690 top-down -> 0.310 bottom-up).
  float horizonY = mix(0.499, 0.310, clamp(shotIdx, 0.0, 1.0));

  // Equatorial palette inherited from H4/H5/H6
  vec3 colZenith = vec3(0.122, 0.329, 0.580);      // #1f5494 equatorial cobalt zenith
  vec3 colSkyHorizon = vec3(0.675, 0.835, 0.905);  // warm sunlit marine horizon haze
  vec3 colSeaDeep = vec3(0.075, 0.255, 0.435);     // open equatorial ocean
  vec3 colSeaShallow = vec3(0.180, 0.659, 0.706);  // #2ea8b4 turquoise equatorial bay
  vec3 colBasalt = vec3(0.243, 0.259, 0.282);      // #3e4248 basalt marine caisson
  vec3 colCeramic = vec3(0.867, 0.843, 0.784);     // #ddd7c8 bone-white ceramic
  vec3 colOchre = vec3(0.788, 0.573, 0.208);       // #c99235 ochre-gold maintenance deck
  vec3 colTether = vec3(0.169, 0.188, 0.220);      // #2b3038 carbon tether ribbon

  // Upper-right front (+X/+Y) sun glow locked with H5/H6 lighting rule
  vec2 sunUv = vec2(0.80, horizonY + 0.30);
  float sunDist = length((uv - sunUv) * vec2(1.65, 1.0));
  float sunGlow = exp(-sunDist * 3.8) * 0.42 + exp(-sunDist * 14.0) * 0.38;

  vec3 col;
  if (uv.y >= horizonY) {
    float skyT = clamp((uv.y - horizonY) / max(1.0 - horizonY, 0.05), 0.0, 1.0);
    col = mix(colSkyHorizon, colZenith, pow(skyT, 0.68));
    col += vec3(1.0, 0.92, 0.76) * sunGlow;

    // Soft coastal cumulus band above horizon
    float cloudNoise = fbm2(vec2(uv.x * 5.2 + 0.4, skyT * 4.5 + shotIdx * 1.3));
    float cloudBand = smoothstep(0.04, 0.24, skyT) * (1.0 - smoothstep(0.45, 0.82, skyT));
    float cloudMask = smoothstep(0.48, 0.74, cloudNoise) * cloudBand * 0.58;
    vec3 cloudCol = mix(vec3(0.84, 0.88, 0.92), vec3(0.99, 0.96, 0.90), smoothstep(0.35, 0.85, uv.x));
    col = mix(col, cloudCol, cloudMask);
  } else {
    float seaT = clamp((horizonY - uv.y) / max(horizonY, 0.05), 0.0, 1.0);
    col = mix(colSeaDeep, colSeaShallow, smoothstep(0.08, 0.78, seaT));
    // Subtle sunlit water ripple sheen toward +X seaward side
    float wave = fbm2(vec2(uv.x * 16.0, seaT * 28.0 + tSec * 0.12));
    float sunColumn = exp(-pow((uv.x - 0.78) * 4.5, 2.0)) * (0.35 + 0.65 * smoothstep(0.42, 0.78, wave));
    col += vec3(0.96, 0.88, 0.68) * (sunColumn * (1.0 - 0.45 * seaT) * 0.26);
    col *= 0.92 + 0.14 * wave;
  }

  // Inland continental headland cliffs on -X left side (strict GLSL ES 3.00 edge0 < edge1)
  float inlandFactor = 1.0 - smoothstep(0.0, 0.44, uv.x);
  float ridgeBase = horizonY + 0.015 + 0.12 * inlandFactor;
  float ridgeDetail = (fbm2(vec2(uv.x * 9.0 + 1.5, 2.2)) - 0.5) * 0.045 * (1.0 - smoothstep(0.08, 0.48, uv.x));
  float cliffTop = ridgeBase + ridgeDetail;
  float cliffBottom = horizonY - 0.11 * (1.0 - smoothstep(0.0, 0.46, uv.x));
  if (uv.x < 0.46 && uv.y < cliffTop && uv.y > cliffBottom) {
    float cliffMask = 1.0 - smoothstep(0.34, 0.46, uv.x);
    vec3 cliffCol = mix(
      vec3(0.18, 0.25, 0.24),
      vec3(0.34, 0.40, 0.32),
      smoothstep(horizonY - 0.05, max(cliffTop, horizonY), uv.y)
    );
    col = mix(col, cliffCol, cliffMask);
  }

  // Anchor caisson & flared ceramic buttress silhouette at center (+Y vertical tether)
  float anchorX = mix(0.50, 0.48, clamp(shotIdx, 0.0, 1.0));
  float baseY = horizonY - mix(0.08, 0.12, clamp(shotIdx, 0.0, 1.0));
  float dx = uv.x - anchorX;
  float adx = abs(dx);

  // Basalt marine caisson plinth
  if (uv.y >= baseY - 0.04 && uv.y <= baseY + 0.035 && adx < 0.125) {
    float lit = smoothstep(-0.08, 0.09, dx);
    col = mix(colBasalt * 0.78, colBasalt * 1.18, lit);
  }

  // Flared bone-white ceramic weather-shielded buttress legs
  float pylonTopY = baseY + mix(0.16, 0.28, clamp(shotIdx, 0.0, 1.0));
  if (uv.y >= baseY + 0.025 && uv.y <= pylonTopY) {
    float hFrac = (uv.y - (baseY + 0.025)) / max(pylonTopY - (baseY + 0.025), 0.01);
    float halfSpan = mix(0.068, 0.024, hFrac);
    if (adx < halfSpan) {
      float lit = smoothstep(-halfSpan, halfSpan, dx);
      vec3 shieldCol = mix(colCeramic * 0.68, colCeramic * 1.04, lit);
      // Central graphite open truss cutout
      float trussMask = step(adx, halfSpan * 0.34);
      col = mix(shieldCol, vec3(0.22, 0.24, 0.27), trussMask * 0.72);
    }
  }

  // Cantilevered ochre-gold maintenance deck on +X starboard side
  float deckY = mix(baseY + 0.09, baseY + 0.16, clamp(shotIdx, 0.0, 1.0));
  if (dx > 0.022 && dx < 0.115 && abs(uv.y - deckY) < 0.014) {
    col = mix(colOchre * 0.85, colOchre * 1.12, smoothstep(0.022, 0.115, dx));
  }

  // Upper atmospheric tension collar (H4 coupling ring standard at y=+38 m)
  float collarY = pylonTopY + 0.018;
  if (abs(uv.y - collarY) < 0.013 && adx < 0.036) {
    col = mix(vec3(0.24, 0.26, 0.30), colCeramic * 0.92, smoothstep(-0.036, 0.036, dx));
  }

  // Continuous 1.30 m vertical carbon tether ribbon rising straight to +Y zenith
  if (uv.y >= baseY + 0.02) {
    float pxW = max(1.6 / max(uViewport.x, 1.0), mix(0.0024, 0.0042, clamp(shotIdx, 0.0, 1.0)));
    float ribbon = 1.0 - smoothstep(pxW * 0.45, pxW * 1.25, adx);
    float litEdge = smoothstep(-pxW, pxW, dx);
    vec3 tCol = mix(colTether, vec3(0.72, 0.76, 0.82), litEdge * 0.55);
    col = mix(col, tCol, ribbon * 0.92);
  }

  // Subtle horizon atmospheric haze blend
  float hBand = exp(-abs(uv.y - horizonY) * 28.0);
  col = mix(col, colSkyHorizon, hBand * 0.22);
  return clamp(col, 0.0, 1.0);
}

void main() {
  if (uFallbackMode != 0) {
    vec3 fbCol = renderProceduralCoastFallback(vUv, uShotIndex, uTime);
    fragColor = vec4(fbCol, 1.0);
    return;
  }

  vec2 vp = max(uViewport, vec2(1.0));
  vec2 ts = max(uTexSize, vec2(1.0));
  float vpAspect = vp.x / vp.y;
  float texAspect = ts.x / ts.y;

  vec2 fitScale = (vpAspect > texAspect)
    ? vec2(vpAspect / texAspect, 1.0)
    : vec2(1.0, texAspect / vpAspect);

  vec2 uvFit = (vUv - 0.5) * fitScale + 0.5;
  if (uvFit.x < 0.0 || uvFit.x > 1.0 || uvFit.y < 0.0 || uvFit.y > 1.0) {
    // Aspect-preserving letterbox/pillarbox margin (never stretches or crops coast plate)
    fragColor = vec4(0.024, 0.055, 0.105, 1.0);
    return;
  }

  // Faithful sRGB pass-through directly into WebGL2 sRGB default framebuffer
  vec4 texel = texture(uCoastTex, uvFit);
  fragColor = vec4(texel.rgb, 1.0);
}
