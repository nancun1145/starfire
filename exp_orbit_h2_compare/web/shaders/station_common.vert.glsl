#version 300 es
precision highp float;
invariant gl_Position;

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNorm;
layout(location = 2) in vec4 aTan;
layout(location = 3) in vec2 aUv;
layout(location = 4) in vec4 aCol;
layout(location = 5) in float aPartId;

uniform mat4 uModel;
uniform mat3 uNormalMat;
uniform mat4 uViewProj;
uniform mat4 uLightViewProj;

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

void main() {
  vObjPos = aPos;
  vObjNorm = aNorm;
  vec4 wp = uModel * vec4(aPos, 1.0);
  vWorldPos = wp.xyz;
  vWorldNorm = normalize(uNormalMat * aNorm);
  vWorldTan = normalize(uNormalMat * aTan.xyz);
  vTanSign = aTan.w;
  vUv = aUv;
  vCol = aCol;
  vPartId = aPartId;
  vShadowCoord = uLightViewProj * wp;
  gl_Position = uViewProj * wp;
}
