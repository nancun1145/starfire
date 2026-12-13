#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uShipFbo;
uniform vec2 uTexel;
uniform int uT7OriginalMode;

float lum(vec3 c) {
  return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

vec3 sampleUnpremult(vec2 uv, vec3 fallbackRgb) {
  vec4 s = texture(uShipFbo, uv);
  if (uT7OriginalMode == 0) {
    return (s.a > 0.02) ? clamp(s.rgb / s.a, 0.0, 1.0) : fallbackRgb;
  }
  return (s.a > 0.02) ? s.rgb : vec3(0.0);
}

void main() {
  vec4 center = texture(uShipFbo, vUv);
  if (center.a <= 0.001) {
    fragColor = vec4(0.5, 0.5, 0.0, 0.0);
    return;
  }

  vec3 fallbackRgb = (uT7OriginalMode == 0)
    ? clamp(center.rgb / max(center.a, 1e-4), 0.0, 1.0)
    : center.rgb;

  // 3x3 Gaussian-weighted Sobel outer product structure tensor (E, F, G)
  float E = 0.0;
  float F = 0.0;
  float G = 0.0;
  float wSum = 0.0;

  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      vec2 o = vec2(float(dx), float(dy)) * uTexel;
      vec2 p = vUv + o;
      float w = (dx == 0 && dy == 0) ? 4.0 : ((dx == 0 || dy == 0) ? 2.0 : 1.0);

      float tl = lum(sampleUnpremult(p + vec2(-uTexel.x, -uTexel.y), fallbackRgb));
      float tc = lum(sampleUnpremult(p + vec2(0.0,       -uTexel.y), fallbackRgb));
      float tr = lum(sampleUnpremult(p + vec2( uTexel.x, -uTexel.y), fallbackRgb));
      float ml = lum(sampleUnpremult(p + vec2(-uTexel.x,  0.0),      fallbackRgb));
      float mr = lum(sampleUnpremult(p + vec2( uTexel.x,  0.0),      fallbackRgb));
      float bl = lum(sampleUnpremult(p + vec2(-uTexel.x,  uTexel.y), fallbackRgb));
      float bc = lum(sampleUnpremult(p + vec2(0.0,        uTexel.y), fallbackRgb));
      float br = lum(sampleUnpremult(p + vec2( uTexel.x,  uTexel.y), fallbackRgb));

      float gx = (-tl - 2.0 * ml - bl + tr + 2.0 * mr + br) * 0.25;
      float gy = (-tl - 2.0 * tc - tr + bl + 2.0 * bc + br) * 0.25;

      E += w * gx * gx;
      F += w * gx * gy;
      G += w * gy * gy;
      wSum += w;
    }
  }

  E /= wSum;
  F /= wSum;
  G /= wSum;

  float disc = sqrt(max((E - G) * (E - G) + 4.0 * F * F, 0.0));
  float l1 = 0.5 * (E + G + disc);
  float l2 = 0.5 * (E + G - disc);

  // Tangent direction perpendicular to dominant gradient, guarded against atan(0, 0)
  float phi = (abs(E - G) + abs(2.0 * F) < 1e-7)
    ? 0.0
    : (0.5 * atan(2.0 * F, E - G) + 1.5707963);
  float aniso = clamp((l1 - l2) / max(l1 + l2, 1e-5), 0.0, 1.0);

  fragColor = vec4(cos(phi) * 0.5 + 0.5, sin(phi) * 0.5 + 0.5, aniso, center.a);
}
