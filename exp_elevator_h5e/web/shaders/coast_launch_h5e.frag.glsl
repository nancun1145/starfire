#version 300 es
precision highp float;

// Starfire H5e (Goal 2) — Tier 0 Equatorial Coast Plate + H7 Tight-ROI Live Launch Compositor.
//
// Extends /exp_elevator_h5c/web/shaders/coast_plate_h5c.frag.glsl using ONLY 4 texture units
// (hard budget <= 16):
//   - Unit 0: uCoastTex         (static H6b Tier C or Tier B plate, 720p or 1080p, uploaded flipY=true)
//   - Unit 1: uLaunchReflTex    (H7 water reflection tight-ROI RGBA PNG, uploaded flipY=false)
//   - Unit 2: uLaunchShadowTex  (H7 deck/caisson shadow tight-ROI L/RGBA PNG, uploaded flipY=false)
//   - Unit 3: uLaunchClimberTex (H7 Holdout-occluded climber tight-ROI RGBA PNG, uploaded flipY=false)
//
// Exact H7 Compositing Parity (matching exp_elevator_h7/tools/composite_and_encode_h7.py lines 72-126):
//   - When uLaunchEnabled == 0: returns static H6b plate untouched (strictly 0 LSB).
//   - Pixels outside all 3 tight ROI bounding boxes (or with alpha == 0 / shadow == 0) NEVER
//     modify baseCol -> strictly 0 LSB static background stability guaranteed.
//   - Fallback mode (uFallbackMode != 0) renders procedural equatorial coastal scene with 0 errors.

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uCoastTex;
uniform vec2 uViewport;
uniform vec2 uTexSize;
uniform int uFallbackMode;
uniform float uShotIndex;
uniform float uTime;

// H7 Tight-ROI Dynamic Launch Layer Uniforms (Units 1, 2, 3)
uniform sampler2D uLaunchReflTex;
uniform sampler2D uLaunchShadowTex;
uniform sampler2D uLaunchClimberTex;
uniform int uLaunchEnabled;
uniform vec2 uRefSize; // Reference H7 ROI coordinate space: vec2(1280.0, 720.0)
uniform int uHasRefl;
uniform ivec4 uReflBbox; // [x0, y0, w, h] in top-down uRefSize pixel space
uniform int uHasShadow;
uniform ivec4 uShadowBbox;
uniform int uHasClimber;
uniform ivec4 uClimberBbox;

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
  float horizonY = mix(0.499, 0.310, clamp(shotIdx, 0.0, 1.0));

  vec3 colZenith = vec3(0.122, 0.329, 0.580);
  vec3 colSkyHorizon = vec3(0.675, 0.835, 0.905);
  vec3 colSeaDeep = vec3(0.075, 0.255, 0.435);
  vec3 colSeaShallow = vec3(0.180, 0.659, 0.706);
  vec3 colBasalt = vec3(0.243, 0.259, 0.282);
  vec3 colCeramic = vec3(0.867, 0.843, 0.784);
  vec3 colOchre = vec3(0.788, 0.573, 0.208);
  vec3 colTether = vec3(0.169, 0.188, 0.220);

  vec2 sunUv = vec2(0.80, horizonY + 0.30);
  float sunDist = length((uv - sunUv) * vec2(1.65, 1.0));
  float sunGlow = exp(-sunDist * 3.8) * 0.42 + exp(-sunDist * 14.0) * 0.38;

  vec3 col;
  if (uv.y >= horizonY) {
    float skyT = clamp((uv.y - horizonY) / max(1.0 - horizonY, 0.05), 0.0, 1.0);
    col = mix(colSkyHorizon, colZenith, pow(skyT, 0.68));
    col += vec3(1.0, 0.92, 0.76) * sunGlow;

    float cloudNoise = fbm2(vec2(uv.x * 5.2 + 0.4, skyT * 4.5 + shotIdx * 1.3));
    float cloudBand = smoothstep(0.04, 0.24, skyT) * (1.0 - smoothstep(0.45, 0.82, skyT));
    float cloudMask = smoothstep(0.48, 0.74, cloudNoise) * cloudBand * 0.58;
    vec3 cloudCol = mix(vec3(0.84, 0.88, 0.92), vec3(0.99, 0.96, 0.90), smoothstep(0.35, 0.85, uv.x));
    col = mix(col, cloudCol, cloudMask);
  } else {
    float seaT = clamp((horizonY - uv.y) / max(horizonY, 0.05), 0.0, 1.0);
    col = mix(colSeaDeep, colSeaShallow, smoothstep(0.08, 0.78, seaT));
    float wave = fbm2(vec2(uv.x * 16.0, seaT * 28.0 + tSec * 0.12));
    float sunColumn = exp(-pow((uv.x - 0.78) * 4.5, 2.0)) * (0.35 + 0.65 * smoothstep(0.42, 0.78, wave));
    col += vec3(0.96, 0.88, 0.68) * (sunColumn * (1.0 - 0.45 * seaT) * 0.26);
    col *= 0.92 + 0.14 * wave;
  }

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

  float anchorX = mix(0.50, 0.48, clamp(shotIdx, 0.0, 1.0));
  float baseY = horizonY - mix(0.08, 0.12, clamp(shotIdx, 0.0, 1.0));
  float dx = uv.x - anchorX;
  float adx = abs(dx);

  if (uv.y >= baseY - 0.04 && uv.y <= baseY + 0.035 && adx < 0.125) {
    float lit = smoothstep(-0.08, 0.09, dx);
    col = mix(colBasalt * 0.78, colBasalt * 1.18, lit);
  }

  float pylonTopY = baseY + mix(0.16, 0.28, clamp(shotIdx, 0.0, 1.0));
  if (uv.y >= baseY + 0.025 && uv.y <= pylonTopY) {
    float hFrac = (uv.y - (baseY + 0.025)) / max(pylonTopY - (baseY + 0.025), 0.01);
    float halfSpan = mix(0.068, 0.024, hFrac);
    if (adx < halfSpan) {
      float lit = smoothstep(-halfSpan, halfSpan, dx);
      vec3 shieldCol = mix(colCeramic * 0.68, colCeramic * 1.04, lit);
      float trussMask = step(adx, halfSpan * 0.34);
      col = mix(shieldCol, vec3(0.22, 0.24, 0.27), trussMask * 0.72);
    }
  }

  float deckY = mix(baseY + 0.09, baseY + 0.16, clamp(shotIdx, 0.0, 1.0));
  if (dx > 0.022 && dx < 0.115 && abs(uv.y - deckY) < 0.014) {
    col = mix(colOchre * 0.85, colOchre * 1.12, smoothstep(0.022, 0.115, dx));
  }

  float collarY = pylonTopY + 0.018;
  if (abs(uv.y - collarY) < 0.013 && adx < 0.036) {
    col = mix(vec3(0.24, 0.26, 0.30), colCeramic * 0.92, smoothstep(-0.036, 0.036, dx));
  }

  if (uv.y >= baseY + 0.02) {
    float pxW = max(1.6 / max(uViewport.x, 1.0), mix(0.0024, 0.0042, clamp(shotIdx, 0.0, 1.0)));
    float ribbon = 1.0 - smoothstep(pxW * 0.45, pxW * 1.25, adx);
    float litEdge = smoothstep(-pxW, pxW, dx);
    vec3 tCol = mix(colTether, vec3(0.72, 0.76, 0.82), litEdge * 0.55);
    col = mix(col, tCol, ribbon * 0.92);
  }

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
    fragColor = vec4(0.024, 0.055, 0.105, 1.0);
    return;
  }

  // Faithful sRGB pass-through of static H6b Coast plate (unit 0)
  vec3 baseCol = texture(uCoastTex, uvFit).rgb;
  if (uLaunchEnabled == 0) {
    fragColor = vec4(baseCol, 1.0);
    return;
  }

  vec3 col = baseCol;
  vec2 refSz = max(uRefSize, vec2(1.0));
  int refW = int(refSz.x);
  int refH = int(refSz.y);

  // uCoastTex is uploaded flipY=true (uvFit.y=1.0 is top py=0; uvFit.y=0.0 is bottom py=719).
  // H7 ROI PNGs are uploaded flipY=false so texel (0, 0) is top-left of bbox_xywh.
  int px = clamp(int(floor(uvFit.x * refSz.x)), 0, refW - 1);
  int py = clamp(int(floor((1.0 - uvFit.y) * refSz.y)), 0, refH - 1);

  // Layer 1 (Unit 1): H7 Water Reflection ROI (darkens water slightly then straight-alpha over)
  if (uHasRefl != 0 &&
      px >= uReflBbox.x && px < (uReflBbox.x + uReflBbox.z) &&
      py >= uReflBbox.y && py < (uReflBbox.y + uReflBbox.w)) {
    vec4 r = texelFetch(uLaunchReflTex, ivec2(px - uReflBbox.x, py - uReflBbox.y), 0);
    if (r.a > 0.0) {
      vec3 bgD = col * (1.0 - r.a * 0.22);
      col = bgD * (1.0 - r.a) + r.rgb * r.a;
    }
  }

  // Layer 2 (Unit 2): H7 Shadow ROI (SHADOW_STRENGTH=0.56, SHADOW_TINT=(0.66,0.77,0.94), MIX=0.22)
  if (uHasShadow != 0 &&
      px >= uShadowBbox.x && px < (uShadowBbox.x + uShadowBbox.z) &&
      py >= uShadowBbox.y && py < (uShadowBbox.y + uShadowBbox.w)) {
    float s = texelFetch(uLaunchShadowTex, ivec2(px - uShadowBbox.x, py - uShadowBbox.y), 0).r;
    if (s > 0.0) {
      float dk = 1.0 - s * 0.56;
      col = col * dk * (1.0 - s * 0.22) + (col * dk * vec3(0.66, 0.77, 0.94)) * (s * 0.22);
    }
  }

  // Layer 3 (Unit 3): H7 Holdout-Occluded Climber ROI (straight-alpha over)
  if (uHasClimber != 0 &&
      px >= uClimberBbox.x && px < (uClimberBbox.x + uClimberBbox.z) &&
      py >= uClimberBbox.y && py < (uClimberBbox.y + uClimberBbox.w)) {
    vec4 c = texelFetch(uLaunchClimberTex, ivec2(px - uClimberBbox.x, py - uClimberBbox.y), 0);
    if (c.a > 0.0) {
      col = c.rgb * c.a + col * (1.0 - c.a);
    }
  }

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
