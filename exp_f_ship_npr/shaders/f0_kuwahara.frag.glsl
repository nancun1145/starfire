#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uShipFbo;
uniform sampler2D uTensorFbo;
uniform vec2 uTexel;
uniform float uRadius;
uniform float uMixWeight;
uniform float uBristleStrength;
uniform int uFixMat2SR;
uniform int uPremultOutput;

const float PI = 3.14159265359;

void main() {
  // Strict outside-mask zero
  vec4 orig = texelFetch(uShipFbo, ivec2(gl_FragCoord.xy), 0);
  if (orig.a <= 0.0) {
    fragColor = vec4(0.0);
    return;
  }

  vec3 origRgb = (uPremultOutput == 1)
    ? clamp(orig.rgb / max(orig.a, 1e-4), 0.0, 1.0)
    : orig.rgb;

  if (uMixWeight <= 0.001) {
    fragColor = (uPremultOutput == 1) ? vec4(origRgb * orig.a, orig.a) : orig;
    return;
  }

  vec4 tInfo = texture(uTensorFbo, vUv);
  float cs = tInfo.r * 2.0 - 1.0;
  float sn = tInfo.g * 2.0 - 1.0;
  float dirLen = length(vec2(cs, sn));
  if (dirLen > 1e-4) {
    cs /= dirLen;
    sn /= dirLen;
  } else {
    cs = 1.0;
    sn = 0.0;
  }
  float aniso = clamp(tInfo.b, 0.0, 1.0);

  // Anisotropic ellipse axes aligned with dominant brushstroke tangent
  float alphaEcc = 1.0;
  float a = uRadius * (alphaEcc + aniso) / alphaEcc;
  float b = uRadius * alphaEcc / (alphaEcc + aniso);

  // T7 column-major matrix (preserved verbatim when uFixMat2SR == 0)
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

  int maxR = (uFixMat2SR == 1)
    ? min(9, int(ceil(a)))
    : min(7, int(ceil(uRadius)));

  // Fixed static upper bound [-9..9] for WebGL2 static unroll safety
  for (int j = -9; j <= 9; j++) {
    if (abs(j) > maxR) continue;
    for (int i = -9; i <= 9; i++) {
      if (abs(i) > maxR) continue;

      vec2 off = vec2(float(i), float(j));
      vec2 v;
      if (uFixMat2SR == 1) {
        vec2 rot = vec2(cs * off.x + sn * off.y, -sn * off.x + cs * off.y);
        v = vec2(rot.x / max(a, 1.0), rot.y / max(b, 1.0));
      } else {
        v = SR * off;
      }

      float r2 = dot(v, v);
      if (r2 > 1.0) continue;

      vec4 smp = texture(uShipFbo, vUv + off * uTexel);
      if (smp.a < 0.15) continue;

      vec3 c = (uPremultOutput == 1)
        ? clamp(smp.rgb / max(smp.a, 1e-4), 0.0, 1.0)
        : smp.rgb;

      float gWeight = exp(-2.2 * r2) * smp.a;
      if (r2 < 1e-8) {
        float wCenter = gWeight * 0.125;
        for (int k = 0; k < 8; k++) {
          m[k] += c * wCenter;
          s[k] += c * c * wCenter;
          wSum[k] += wCenter;
        }
        continue;
      }

      float ang = atan(v.y, v.x);
      if (ang < 0.0) ang += 2.0 * PI;
      float sectorF = ang / (PI * 0.25);
      int k0 = int(floor(sectorF)) & 7;
      int k1 = (k0 + 1) & 7;
      float frac = fract(sectorF);

      // Papari 8-sector smooth angular overlap
      float w0 = gWeight * (1.0 - smoothstep(0.35, 0.95, frac));
      float w1 = gWeight * smoothstep(0.05, 0.65, frac);

      m[k0] += c * w0; s[k0] += c * c * w0; wSum[k0] += w0;
      m[k1] += c * w1; s[k1] += c * c * w1; wSum[k1] += w1;
    }
  }

  vec3 finalCol = vec3(0.0);
  float totalW = 0.0;
  for (int k = 0; k < 8; k++) {
    if (wSum[k] < 1e-4) continue;
    vec3 meanC = m[k] / wSum[k];
    vec3 varC = max(s[k] / wSum[k] - meanC * meanC, vec3(0.0));
    float sigma2 = varC.r + varC.g + varC.b;
    float sv = min(sigma2 * 3200.0, 1e6);
    float sv2 = sv * sv;
    float wk = 1.0 / (1.0 + sv2 * sv2 * sv);
    finalCol += meanC * wk;
    totalW += wk;
  }
  vec3 kuw = (totalW > 1e-4) ? (finalCol / totalW) : origRgb;

  // Thin rigging / silhouette crispness guard (4 cardinal taps at +-2*uTexel)
  float neighborAlpha =
    texture(uShipFbo, vUv + vec2(uTexel.x * 2.0, 0.0)).a +
    texture(uShipFbo, vUv - vec2(uTexel.x * 2.0, 0.0)).a +
    texture(uShipFbo, vUv + vec2(0.0, uTexel.y * 2.0)).a +
    texture(uShipFbo, vUv - vec2(0.0, uTexel.y * 2.0)).a;
  float thinRopeGuard = smoothstep(0.9, 3.3, neighborAlpha);

  // Subtle neutral directional bristle noise (no time-mood color grading shift)
  float strokePhase = (vUv.x * cs + vUv.y * sn) * 320.0;
  float crossPhase = (-vUv.x * sn + vUv.y * cs) * 980.0;
  float bristle = sin(crossPhase + sin(strokePhase) * 1.8) * 0.022;
  vec3 painted = clamp(kuw + bristle * uBristleStrength * thinRopeGuard, 0.0, 1.0);

  vec3 outRgb = mix(origRgb, mix(origRgb, painted, 0.42 + 0.58 * thinRopeGuard), uMixWeight);
  fragColor = (uPremultOutput == 1) ? vec4(outRgb * orig.a, orig.a) : vec4(outRgb, orig.a);
}
