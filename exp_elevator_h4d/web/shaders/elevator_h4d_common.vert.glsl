#version 300 es
precision highp float;
invariant gl_Position;

// Starfire Experiment H4d — 10-Segment Instanced Elevator + Per-Ring Structural Layer
// Shared Vertex Shader supporting BOTH:
//   - uUseInstancing == 0: Mode A legacy per-draw uniform path (uModel, uNormalMat, uPartHighlight, uFaultHighlight, uStrokeScale, uPartGroup, uRingStructWeight)
//   - uUseInstancing == 1: Mode B/C WebGL2 hardware-instanced attribute path (aInstModel0..3, aInstMeta)
// Zero extra vertex attributes / zero extra VBO stride (remains 80 bytes/instance, 100% compatible with unmodified elevator_h4b_loader.js):
//   - aInstMeta.w packs integer partGroup + (partGroup == 3 ? ringStructWeight * 0.5 : 0.0)
// Always outputs both global (vShadowCoord) and local climber-centered (vLocalShadowCoord) shadow coordinates.

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNorm;
layout(location = 2) in vec4 aTan;
layout(location = 3) in vec2 aUv;
layout(location = 4) in vec4 aCol;
layout(location = 5) in float aPartId;

// Per-instance interleaved attributes (divisor 1, stride 80 bytes):
layout(location = 6) in vec4 aInstModel0;
layout(location = 7) in vec4 aInstModel1;
layout(location = 8) in vec4 aInstModel2;
layout(location = 9) in vec4 aInstModel3;
layout(location = 10) in vec4 aInstMeta; // x=partHighlight, y=faultHighlight, z=strokeScale, w=partGroup + (pg==3 ? 0.5*ringStructWeight : 0)

uniform int uUseInstancing;
uniform mat4 uModel;
uniform mat3 uNormalMat;
uniform float uPartHighlight;
uniform float uFaultHighlight;
uniform float uStrokeScale;
uniform int uPartGroup;
uniform float uRingStructWeight;

uniform mat4 uViewProj;
uniform mat4 uLightViewProj;
uniform mat4 uLocalLightViewProj;

out vec3 vWorldPos;
out vec3 vWorldNorm;
out vec3 vWorldTan;
out float vTanSign;
out vec3 vObjPos;
out vec3 vObjNorm;
out vec2 vUv;
out vec4 vCol;
out float vPartId;
out vec4 vShadowCoord;
out vec4 vLocalShadowCoord;

flat out float vPartHighlight;
flat out float vFaultHighlight;
flat out float vStrokeScale;
flat out float vPartGroup;
flat out float vRingStructWeight;

void main() {
  mat4 M;
  mat3 Nmat;
  if (uUseInstancing == 1) {
    M = mat4(aInstModel0, aInstModel1, aInstModel2, aInstModel3);
    Nmat = transpose(inverse(mat3(M)));
    vPartHighlight = aInstMeta.x;
    vFaultHighlight = aInstMeta.y;
    vStrokeScale = aInstMeta.z;
    float pgRaw = aInstMeta.w;
    vPartGroup = floor(pgRaw + 1e-4);
    vRingStructWeight = (abs(vPartGroup - 3.0) < 0.5)
      ? clamp((pgRaw - vPartGroup) * 2.0, 0.0, 1.0)
      : 0.0;
  } else {
    M = uModel;
    Nmat = uNormalMat;
    vPartHighlight = uPartHighlight;
    vFaultHighlight = uFaultHighlight;
    vStrokeScale = uStrokeScale;
    vPartGroup = float(uPartGroup);
    vRingStructWeight = uRingStructWeight;
  }

  vObjPos = aPos;
  vObjNorm = aNorm;

  vec4 wp = M * vec4(aPos, 1.0);
  vWorldPos = wp.xyz;

  vec3 wn = Nmat * aNorm;
  vWorldNorm = (dot(wn, wn) > 1e-10) ? normalize(wn) : vec3(0.0, 1.0, 0.0);

  vec3 wt = Nmat * aTan.xyz;
  vWorldTan = (dot(wt, wt) > 1e-10) ? normalize(wt) : vec3(1.0, 0.0, 0.0);

  vTanSign = aTan.w;
  vUv = aUv;
  vCol = aCol;
  vPartId = aPartId;

  vShadowCoord = uLightViewProj * wp;
  vLocalShadowCoord = uLocalLightViewProj * wp;
  gl_Position = uViewProj * wp;
}
