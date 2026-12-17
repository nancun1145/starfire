#version 300 es
precision highp float;

// Starfire H9 — Far-Field LOD 2 4-Band Modular Hex-Bank Dyson Shell Vertex Shader.
//
// Per-vertex attributes (44 B = 11 floats stride):
//   0 = aPos       (vec3: world position on the 4 H8b orbital bands at t = 0)
//   1 = aNormal    (vec3: inward star-facing normal at t = 0)
//   2 = aBandMeta0 (vec2: thetaInBand [0..2PI], acrossV [-1..+1])
//   3 = aBandMeta1 (vec3: bandId [0..3], angularSpeedRadS, bandLayer [0..1])

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aBandMeta0;
layout(location = 3) in vec3 aBandMeta1;

uniform mat4 uViewProj;
uniform mat3 uBandRot[4];

out vec3 vWorldPos;
out vec3 vInwardNormal;
out float vThetaInBand;
out float vAcrossV;
out float vBandId;
out float vBandLayer;

void main() {
  int bid = clamp(int(floor(aBandMeta1.x + 0.5)), 0, 3);
  mat3 rotM = uBandRot[bid];

  vec3 worldPos = rotM * aPos;
  vec3 worldNorm = normalize(rotM * aNormal);

  vWorldPos = worldPos;
  vInwardNormal = worldNorm;
  vThetaInBand = aBandMeta0.x;
  vAcrossV = aBandMeta0.y;
  vBandId = aBandMeta1.x;
  vBandLayer = aBandMeta1.z;

  gl_Position = uViewProj * vec4(worldPos, 1.0);
}
