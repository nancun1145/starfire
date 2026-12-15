#version 300 es
precision highp float;
invariant gl_Position;

// Starfire Experiment H4b — Depth-Only Shadow Pass Vertex Shader
// Supports both Mode A legacy draws (uUseInstancing == 0 -> uModel)
// and Mode B/C WebGL2 hardware-instanced draws (uUseInstancing == 1 -> aInstModel0..3).

layout(location = 0) in vec3 aPos;
layout(location = 6) in vec4 aInstModel0;
layout(location = 7) in vec4 aInstModel1;
layout(location = 8) in vec4 aInstModel2;
layout(location = 9) in vec4 aInstModel3;

uniform int uUseInstancing;
uniform mat4 uLightViewProj;
uniform mat4 uModel;

void main() {
  mat4 M = (uUseInstancing == 1)
    ? mat4(aInstModel0, aInstModel1, aInstModel2, aInstModel3)
    : uModel;
  gl_Position = uLightViewProj * M * vec4(aPos, 1.0);
}
