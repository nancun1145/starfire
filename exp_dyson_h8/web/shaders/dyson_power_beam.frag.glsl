#version 300 es
precision highp float;

// Starfire H8 — Restrained Warm-Gold Energy Transmission Beam Fragment Shader (0 textures).
//
// Crisp industrial warm-gold (#f2c86b) filaments connecting active sector collector relay nodes.
// Gracefully attenuated by camera distance so View C/B show crisp architectural energy conduits
// while View A remains clean with zero neon blowout.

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

  // Crisp core filament falloff across ribbon width (restrained industrial conduit, zero neon bloom)
  float across = abs(vBeamUv.y);
  float core = exp(-across * across * 20.0);
  float sheath = exp(-across * across * 4.5) * 0.14;

  // Taper softly at beam endpoints
  float endFade = smoothstep(0.0, 0.16, vBeamUv.x) * smoothstep(1.0, 0.84, vBeamUv.x);

  // Subtle slow energy transmission pulse along filament
  float pulse = 0.82 + 0.18 * sin(vBeamUv.x * 18.84955 - uTime * 2.0 + vPhaseOffset * 6.28318);

  // Distance attenuation: sleek industrial gold in View C/B, whisper-subtle in View A
  float distFade = mix(0.28, 0.88, 1.0 - smoothstep(3.8, 13.0, vCamDist));
  float buildGain = smoothstep(0.25, 0.85, buildP);

  float alpha = (core + sheath) * endFade * pulse * distFade * buildGain * uBeamIntensity;
  if (alpha <= 0.003) {
    discard;
  }

  vec3 colGoldCore = vec3(0.96, 0.83, 0.50); // restrained warm amber-gold core
  vec3 colGoldEdge = vec3(0.86, 0.65, 0.28); // deep ochre-gold industrial edge
  vec3 col = mix(colGoldEdge, colGoldCore, core);

  fragColor = vec4(col * alpha, alpha);
}
