#version 300 es
precision highp float;

// Starfire H9 — Restrained Warm-Gold Industrial Energy Transmission Beam Vertex Shader (1 draw call).
//
// Per-vertex attributes (36 B = 9 floats stride):
//   0 = aPos      (vec3: world position along thin transmission filament at t = 0)
//   1 = aBeamUv   (vec2: u [0..1], v [-1..+1])
//   2 = aBeamMeta (vec4: sectorId [0..11], phaseOffset, bandId [0..3], orderFrac)

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec2 aBeamUv;
layout(location = 2) in vec4 aBeamMeta;

uniform mat4 uViewProj;
uniform mat3 uBandRot[4];
uniform vec3 uCamPos;

out vec2 vBeamUv;
out float vSectorId;
out float vPhaseOffset;
out float vCamDist;

void main() {
  int bid = clamp(int(floor(aBeamMeta.z + 0.5)), 0, 3);
  vec3 worldPos = uBandRot[bid] * aPos;

  vBeamUv = aBeamUv;
  vSectorId = aBeamMeta.x;
  vPhaseOffset = aBeamMeta.y;
  vCamDist = length(uCamPos - worldPos);
  gl_Position = uViewProj * vec4(worldPos, 1.0);
}
