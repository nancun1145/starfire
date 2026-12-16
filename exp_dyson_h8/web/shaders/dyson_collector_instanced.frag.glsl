#version 300 es
precision highp float;

// Starfire H8 — Style E F1 Industrial Sci-Fi Dyson Collector Fragment Shader (LOD 0 & LOD 1).
//
// Strictly uses 1 texture unit:
//   - Unit 0: uBrushTex (/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png)
//
// Palette & Lighting:
//   - Bone-White Ceramic structural ribs & spine (#ddd7c8)
//   - Ochre-Gold solar collector sails (#c99235) <-> Ceramic Radiator coating (#cfd5de)
//   - Warm-Bronze thermal concentrator core (#b87c2a)
//   - Deep Cool-Slate radiator back (#2a3a52) + Deep Space Cool Blue fill (#26446e)
//   - Distance AA (uEnableDistanceAA):
//       1 (healthy): fwidth()-filtered panel seams & progressive specular roughness widening
//       0 (CE-H8-1): un-filtered razor-sharp micro-grid & pow(96) glints reproducing severe
//                    sub-pixel moire shimmer when combined with LOD OFF at View A (8,192)!

in vec3 vWorldPos;
in vec3 vWorldNormal;
in vec3 vLocalPos;
in vec2 vUv;
in float vPartId;
in float vCoating;
in float vBuildStage;
in float vSeed;
in float vSectorId;

out vec4 fragColor;

uniform sampler2D uBrushTex;
uniform vec3 uCamPos;
uniform float uEnableDistanceAA;
uniform float uTime;

void main() {
  vec3 N = normalize(vWorldNormal);
  vec3 V = normalize(uCamPos - vWorldPos);
  // Starlight key direction strictly points toward central Star [0, 0, 0]
  vec3 L = normalize(-vWorldPos);
  vec3 H = normalize(L + V);

  // Screen-space derivative for distance-aware anti-aliasing
  vec2 dLocal = fwidth(vLocalPos.xy);
  float fw = length(dLocal);
  float aaFade = (uEnableDistanceAA > 0.5)
    ? (1.0 - smoothstep(0.055, 0.28, fw))
    : 1.0;

  // Object-space Style E F1 impasto brushstroke modulation (zero screen-space swim)
  vec2 brushUv = vUv * 2.1 + vec2(vSeed * 1.37, vSeed * 0.79);
  float brushSample = texture(uBrushTex, brushUv).r;
  float brushMod = mix(1.0, 0.90 + 0.20 * brushSample, 0.45 + 0.45 * aaFade);

  // Base industrial material selection by aPartId
  vec3 colBoneCeramic = vec3(0.867, 0.843, 0.784);  // #ddd7c8
  vec3 colOchreSail   = vec3(0.788, 0.573, 0.208);  // #c99235
  vec3 colCeramicCoat = vec3(0.812, 0.835, 0.871);  // #cfd5de
  vec3 colBronzeCore  = vec3(0.722, 0.486, 0.165);  // #b87c2a
  vec3 colRadiatorBk  = vec3(0.165, 0.227, 0.322);  // #2a3a52

  vec3 baseAlbedo = colBoneCeramic;
  float specGain = 0.28;
  float specExp = 26.0;
  vec3 emissive = vec3(0.0);

  if (vPartId < 0.5) {
    // Part 0: Bone-white ceramic spine & structural truss ribs
    baseAlbedo = colBoneCeramic * (0.95 + 0.08 * (vSeed - 0.5));
    specGain = 0.24;
    specExp = 24.0;
  } else if (vPartId < 1.5) {
    // Part 1: Solar collector sail (ochre-gold default <-> ceramic radiator coating)
    vec3 sailBase = mix(colOchreSail, colCeramicCoat, clamp(vCoating, 0.0, 1.0));
    sailBase *= (0.93 + 0.14 * vSeed);

    // Collector photovoltaic sub-panel ribs
    float freq = (uEnableDistanceAA > 0.5) ? 14.0 : 58.0;
    vec2 cellFrac = abs(fract(vLocalPos.xy * freq) - 0.5);
    float seamW = (uEnableDistanceAA > 0.5) ? 0.065 : 0.095;
    float seamLine = max(
      1.0 - smoothstep(0.5 - seamW, 0.5, cellFrac.x),
      1.0 - smoothstep(0.5 - seamW, 0.5, cellFrac.y)
    );
    float seamFactor = (uEnableDistanceAA > 0.5) ? (seamLine * 0.26 * aaFade) : (seamLine * 0.78);
    baseAlbedo = mix(sailBase, sailBase * 0.42, seamFactor);

    // Subtle warm metallic sheen on ochre sails, cooler satin on ceramic coating
    specGain = mix(0.46, 0.32, clamp(vCoating, 0.0, 1.0));
    specExp = mix(34.0, 22.0, clamp(vCoating, 0.0, 1.0));
  } else if (vPartId < 2.5) {
    // Part 2: Warm-bronze central power concentrator core
    baseAlbedo = colBronzeCore;
    specGain = 0.52;
    specExp = 36.0;
    // Restrained warm-gold concentrator aperture glow (only once core deployed)
    float rCore = length(vLocalPos.xy);
    float ringGlow = exp(-pow((rCore - 0.14) * 14.0, 2.0)) * smoothstep(0.65, 1.0, vBuildStage);
    emissive = vec3(0.95, 0.78, 0.42) * ringGlow * 0.42;
  } else {
    // Part 3: Deep cool-slate radiator backplate (shadow side facing deep space)
    baseAlbedo = colRadiatorBk * (0.94 + 0.12 * vSeed);
    float finPattern = sin(vLocalPos.x * 26.0) * 0.5 + 0.5;
    baseAlbedo *= mix(1.0, 0.82 + 0.26 * finPattern, aaFade);
    specGain = 0.16;
    specExp = 16.0;
  }

  baseAlbedo *= brushMod;

  // 3-Tone Style E F1 Lighting:
  //   1. Blazing warm Starlight key (facing star)
  //   2. Subtle warm inner-swarm bounce on side/grazing edges
  //   3. Cool deep-space shadow fill (#26446e) on star-away outer arcs
  float ndl = dot(N, L);
  float keyDiff = max(ndl, 0.0);
  // Crisp industrial 3-tone ramp (softened gently for clean macro readability)
  float f1Key = smoothstep(-0.06, 0.18, ndl) * (0.28 + 0.72 * pow(keyDiff, 0.82));
  float swarmBounce = (1.0 - abs(ndl)) * 0.24 * smoothstep(-0.45, 0.35, ndl);
  float coolFill = 0.36 + 0.44 * max(-ndl, 0.0);

  vec3 keyLightCol   = vec3(1.12, 0.96, 0.74);
  vec3 bounceCol     = vec3(0.56, 0.38, 0.18);
  vec3 spaceFillCol  = vec3(0.149, 0.267, 0.431); // #26446e deep space cool blue

  vec3 lit = baseAlbedo * (
    keyLightCol * f1Key +
    bounceCol * swarmBounce +
    spaceFillCol * coolFill
  );

  // Specular highlight: distance-filtered when AA ON, sharp high-frequency glint when CE-H8-1 AA OFF!
  float ndh = max(dot(N, H), 0.0);
  float specTerm;
  if (uEnableDistanceAA > 0.5) {
    float filtExp = mix(specExp, 7.0, smoothstep(0.05, 0.32, fw));
    float filtGain = specGain * mix(1.0, 0.28, smoothstep(0.06, 0.35, fw));
    specTerm = pow(ndh, filtExp) * filtGain * smoothstep(-0.02, 0.20, ndl);
  } else {
    // CE-H8-1 un-filtered harsh sub-pixel specular + high-frequency thin-line beat
    float microBeat = 0.5 + 0.5 * sin(vLocalPos.x * 115.0 + vLocalPos.y * 92.0 + vSeed * 40.0);
    specTerm = pow(ndh, 96.0) * 2.4 * (0.45 + 1.25 * microBeat) * step(0.0, ndl);
    // Sharp un-filtered rim glint across micro-facets
    float rimSpike = pow(1.0 - max(dot(N, V), 0.0), 5.0) * step(0.45, microBeat);
    lit += vec3(0.95, 0.88, 0.72) * rimSpike * 0.45;
  }

  vec3 specCol = mix(vec3(1.0, 0.90, 0.68), vec3(0.88, 0.93, 1.0), clamp(vCoating, 0.0, 1.0));
  lit += specCol * specTerm;

  // Subtle architectural Fresnel rim separating dark outer collectors cleanly against deep space
  float ndv = max(dot(N, V), 0.0);
  float rim = pow(1.0 - ndv, 3.4);
  vec3 rimTint = mix(vec3(0.28, 0.45, 0.68), vec3(0.98, 0.80, 0.48), smoothstep(-0.25, 0.45, ndl));
  lit += rimTint * (rim * (0.14 + 0.22 * aaFade));

  // Subtle construction deployment highlight at the unfolding frontier (0.05 < buildStage < 0.95)
  float buildFront = smoothstep(0.02, 0.25, vBuildStage) * (1.0 - smoothstep(0.75, 0.98, vBuildStage));
  lit += vec3(0.88, 0.68, 0.32) * (buildFront * 0.20);

  lit += emissive;
  fragColor = vec4(clamp(lit, 0.0, 1.0), 1.0);
}
