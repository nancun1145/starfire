#version 300 es
precision highp float;

// Starfire H9 — 4-Band Bone-White Ceramic Twin Guide Rails + Hero Sector 0 Cathedral Megastructure
// Arch & Dark-Steel-Blue Space-Frame Truss Vertex Shader (1 SINGLE Draw Call!).
//
// Per-vertex attributes (48 B = 12 floats stride):
//   0 = aPos      (vec3: world position at t = 0)
//   1 = aNormal   (vec3: world normal at t = 0)
//   2 = aUv       (vec2: architectural panel / brush UV)
//   3 = aRingMeta (vec4: bandId [0..3], sectorId [0..11], orderFrac [0..1], partId [0..3])

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aUv;
layout(location = 3) in vec4 aRingMeta;

uniform mat4 uViewProj;
uniform mat3 uBandRot[4];
uniform float uSectorActive[12];
uniform float uSectorBuild[12];

out vec3 vWorldPos;
out vec3 vWorldNormal;
out vec2 vUv;
out float vBandId;
out float vSectorId;
out float vOrderFrac;
out float vPartId;

void main() {
  int bid = clamp(int(floor(aRingMeta.x + 0.5)), 0, 3);
  int sid = clamp(int(floor(aRingMeta.y + 0.5)), 0, 11);

  float activeF = uSectorActive[sid];
  float buildP  = uSectorBuild[sid];

  // Collapse inactive or completely unbuilt sector guide rails cleanly outside clip space
  if (activeF < 0.5 || buildP <= 0.001) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    vWorldPos = vec3(0.0);
    vWorldNormal = vec3(0.0, 1.0, 0.0);
    vUv = vec2(0.0);
    vBandId = aRingMeta.x;
    vSectorId = aRingMeta.y;
    vOrderFrac = aRingMeta.z;
    vPartId = aRingMeta.w;
    return;
  }

  mat3 rotM = uBandRot[bid];
  vec3 worldPos = rotM * aPos;
  vec3 worldNormal = normalize(rotM * aNormal);

  vWorldPos = worldPos;
  vWorldNormal = worldNormal;
  vUv = aUv;
  vBandId = aRingMeta.x;
  vSectorId = aRingMeta.y;
  vOrderFrac = aRingMeta.z;
  vPartId = aRingMeta.w;

  gl_Position = uViewProj * vec4(worldPos, 1.0);
}
