#version 300 es
precision highp float;

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aUv;

uniform mat4 uModel;
uniform mat3 uNormalMat;
uniform mat4 uViewProj;

out vec3 vWorldPos;
out vec3 vWorldNormal;
out vec3 vObjPos;
out vec3 vObjNormal;
out vec2 vUv;

void main() {
  vec4 wp = uModel * vec4(aPos, 1.0);
  vWorldPos = wp.xyz;

  vec3 wn = uNormalMat * aNormal;
  float wnLen = length(wn);
  vWorldNormal = (wnLen > 1e-8) ? (wn / wnLen) : vec3(0.0, 0.0, 1.0);

  vObjPos = aPos;
  float onLen = length(aNormal);
  vObjNormal = (onLen > 1e-8) ? (aNormal / onLen) : vec3(0.0, 1.0, 0.0);

  vUv = aUv;
  gl_Position = uViewProj * wp;
}
