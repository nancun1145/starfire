#version 300 es
precision highp float;

// Starfire H8 — Far-Field LOD 2 Merged Multi-Band Dyson Shell Vertex Shader (1 draw call).
//
// Per-vertex attributes (44 B = 11 floats stride):
//   0 = aPos       (vec3: world position on 12-sector multi-inclination orbital bands)
//   1 = aNormal    (vec3: inward star-facing normal of the orbital ribbon)
//   2 = aBandMeta0 (vec2: angleRad [0..2PI], acrossV [-1..+1])
//   3 = aBandMeta1 (vec3: sectorId [0..11], angularSpeedRadS, bandLayer [0..1])

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aBandMeta0;
layout(location = 3) in vec3 aBandMeta1;

uniform mat4 uViewProj;

out vec3 vWorldPos;
out vec3 vInwardNormal;
out float vAngleRad;
out float vAcrossV;
out float vSectorId;
out float vAngSpeed;
out float vBandLayer;

void main() {
  vWorldPos = aPos;
  vInwardNormal = normalize(aNormal);
  vAngleRad = aBandMeta0.x;
  vAcrossV = aBandMeta0.y;
  vSectorId = aBandMeta1.x;
  vAngSpeed = aBandMeta1.y;
  vBandLayer = aBandMeta1.z;
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
