#version 300 es
precision highp float;

in vec3 vWorldPos;
in vec3 vWorldNormal;
in vec3 vObjPos;
in vec3 vObjNormal;
in vec2 vUv;

out vec4 fragColor;

uniform float uClipWaterline;
uniform int uMaskMode;

void main() {
  if (uClipWaterline > 0.5 && vWorldPos.z < 0.0) discard;

  if (uMaskMode == 0) {
    fragColor = vec4(1.0, 1.0, 1.0, 1.0);
    return;
  }

  // Pack gl_FragCoord.z in [0, 1] into exact 24-bit RGB (1 / (2^24 - 1) precision)
  float z = clamp(gl_FragCoord.z, 0.0, 1.0);
  uint bits = min(uint(z * 16777215.0 + 0.5), 16777215u);
  float r = float((bits >> 16u) & 255u) / 255.0;
  float g = float((bits >> 8u) & 255u) / 255.0;
  float b = float(bits & 255u) / 255.0;
  fragColor = vec4(r, g, b, 1.0);
}
