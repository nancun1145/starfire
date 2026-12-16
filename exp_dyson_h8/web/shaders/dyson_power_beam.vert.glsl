#version 300 es
precision highp float;

// Starfire H8 — Restrained Warm-Gold Energy Transmission Beam Vertex Shader (1 draw call).
//
// Per-vertex attributes (32 B = 8 floats stride):
//   0 = aPos      (vec3: world position along thin industrial transmission filament)
//   1 = aBeamUv   (vec2: u = along beam [0..1], v = across beam [-1..+1])
//   2 = aBeamMeta (vec3: sectorId [0..11], phaseOffset, angularSpeedRadS)

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec2 aBeamUv;
layout(location = 2) in vec3 aBeamMeta;

uniform mat4 uViewProj;
uniform vec3 uCamPos;

out vec2 vBeamUv;
out float vSectorId;
out float vPhaseOffset;
out float vCamDist;

void main() {
  vBeamUv = aBeamUv;
  vSectorId = aBeamMeta.x;
  vPhaseOffset = aBeamMeta.y;
  vCamDist = length(uCamPos - aPos);
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
