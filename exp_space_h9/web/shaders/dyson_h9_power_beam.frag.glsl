#version 300 es
precision highp float;

// Starfire H9 — Restrained Warm-Gold Industrial Energy Transmission Beam Fragment Shader (0 textures).
//
// Ultra-thin warm-gold (#f2c464) energy conduits connecting active sector relay nodes.
// Strictly restrained so Style E classical oil-painted space aesthetics remain clean (zero neon!).

in vec2 vBeamUv;
in float vSectorId;
in float vPhaseOffset;
in float vCamDist;

out vec4 fragColor;

uniform float uTime;
uniform float uBeamIntensity;
uniform float uSectorBuild[12];
uniform float uSectorActive[12];

void main() {
  int sid = clamp(int(floor(vSectorId + 0.5)), 0, 11);
  float activeF = uSectorActive[sid];
  float buildP  = uSectorBuild[sid];
  if (activeF < 0.5 || buildP < 0.25 || uBeamIntensity <= 0.001) {
    discard;
  }

  float across = abs(vBeamUv.y);
  float core = exp(-across * across * 24.0);
  float sheath = exp(-across * across * 5.0) * 0.12;

  float endFade = smoothstep(0.0, 0.18, vBeamUv.x) * smoothstep(1.0, 0.82, vBeamUv.x);
  float pulse = 0.84 + 0.16 * sin(vBeamUv.x * 15.70796 - uTime * 1.6 + vPhaseOffset * 6.28318);
  float distFade = mix(0.24, 0.82, 1.0 - smoothstep(3.5, 11.5, vCamDist));
  float buildGain = smoothstep(0.25, 0.85, buildP);

  float alpha = (core + sheath) * endFade * pulse * distFade * buildGain * uBeamIntensity;
  if (alpha <= 0.003) {
    discard;
  }

  vec3 colGoldCore = vec3(0.98, 0.85, 0.52);
  vec3 colGoldEdge = vec3(0.88, 0.62, 0.22);
  vec3 col = mix(colGoldEdge, colGoldCore, core);

  fragColor = vec4(col * alpha, alpha);
}
