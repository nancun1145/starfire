#version 300 es
precision highp float;

// Starfire H9 — Style E F1 + F3 Painterly Hexagonal Solar Sail Fragment Shader (LOD 0 & LOD 1).
//
// Strictly uses 1 texture unit:
//   - Unit 0: uBrushTex (/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png)
//
// Visual Alignment with H8b Shot 1 & H8b Shot 2:
//   - partId 0: Bold beveled dark-cobalt/graphite hexagonal outer frame rim (#22385c / #383d4a)
//   - partId 1: Recessed warm burnished copper-gold hexagonal sail face (#db9429 sunlit /
//               rich warm burnished copper-brown #7a4014 shadowed — ZERO muddy olive-green!).
//               Cleanly swaps to satin ceramic radiator (#d8dde5) when coatingVariant == 1.
//   - partId 2: Slender dark-slate mounting tripod struts (rear) + central bronze collector node (front)
//   - partId 3: Deep cool-cobalt-slate rear thermal radiator collar (#1e314f)
//   - Distance AA (uEnableDistanceAA):
//       1 (healthy): fwidth()-filtered subtle photovoltaic grid & progressive specular softening
//       0 (CE-H8-1): un-filtered razor-sharp micro-grid & pow(96) sub-pixel glints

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
  vec3 N = normalize(vWorldNormal) * (gl_FrontFacing ? 1.0 : -1.0);
  vec3 V = normalize(uCamPos - vWorldPos);
  // Starlight key direction strictly points toward central Star [0, 0, 0]
  vec3 L = normalize(-vWorldPos);
  vec3 H = normalize(L + V);

  // Distance-aware screen-space derivative for clean anti-aliasing
  vec2 dLocal = fwidth(vLocalPos.xy);
  float fw = length(dLocal);
  float aaFade = (uEnableDistanceAA > 0.5)
    ? (1.0 - smoothstep(0.055, 0.28, fw))
    : 1.0;

  // Object-space Style E F3 impasto brushstroke modulation (zero screen-space swim)
  vec2 brushUv = vUv * 2.4 + vec2(vSeed * 1.73, vSeed * 0.89);
  float brushSample = texture(uBrushTex, brushUv).r;
  float brushMod = mix(1.0, 0.86 + 0.28 * brushSample, 0.55 + 0.45 * aaFade);

  // H8b Style E Palette Anchors
  vec3 colCobaltRim   = vec3(0.145, 0.245, 0.425); // bold dark-cobalt beveled hex frame (#253f6c)
  vec3 colCopperLit   = vec3(0.860, 0.580, 0.160); // #db9429 sunlit ochre-gold sail
  vec3 colCopperDeep  = vec3(0.560, 0.275, 0.082); // rich burnished copper-amber shadow (ZERO green!)
  vec3 colCeramicCoat = vec3(0.847, 0.867, 0.898); // #d8dde5 satin ceramic radiator coating
  vec3 colBronzeNode  = vec3(0.760, 0.480, 0.145); // warm bronze central collector node
  vec3 colTripodSlate = vec3(0.220, 0.305, 0.440); // dark steel-slate tripod mounting struts
  vec3 colRadiatorBk  = vec3(0.118, 0.192, 0.310); // #1e314f cool-cobalt-slate rear collar

  float coating = clamp(vCoating, 0.0, 1.0);
  float ndl = dot(N, L);
  float ndv = max(dot(N, V), 0.0);
  float keyDiff = max(ndl, 0.0);

  vec3 lit;
  vec3 emissive = vec3(0.0);
  float specGain = 0.28;
  float specExp = 24.0;
  vec3 specCol = vec3(1.00, 0.88, 0.64);

  if (vPartId < 0.5) {
    // -------------------------------------------------------------------------
    // Part 0: Bold Beveled Dark-Cobalt / Graphite Hexagonal Outer Frame Rim
    // -------------------------------------------------------------------------
    vec3 rimAlbedo = colCobaltRim * (0.94 + 0.12 * vSeed) * brushMod;
    float f1Key = smoothstep(-0.14, 0.28, ndl) * (0.35 + 0.65 * pow(keyDiff, 0.80));
    float bevelSheen = pow(1.0 - ndv, 2.2) * 0.38;
    vec3 keyCol   = vec3(1.10, 0.94, 0.72);
    vec3 spaceCol = vec3(0.32, 0.48, 0.74); // keeps dark-cobalt rim rich royal-slate in shadow!
    lit = rimAlbedo * (keyCol * f1Key + spaceCol * (0.58 + 0.38 * max(-ndl, 0.0)));
    // Warm golden edge-catch on cobalt bevels facing star/corona (H8b Shot 2 look!)
    lit += vec3(0.55, 0.68, 0.88) * bevelSheen * 0.24;
    lit += vec3(0.88, 0.62, 0.28) * pow(1.0 - ndv, 3.4) * smoothstep(-0.6, 0.5, ndl) * 0.26;
    specGain = 0.42;
    specExp = 28.0;
    specCol = vec3(0.82, 0.90, 1.00);
  } else if (vPartId < 1.5) {
    // -------------------------------------------------------------------------
    // Part 1: Recessed Burnished Copper-Gold Hexagonal Solar Sail Face
    //         (Swaps cleanly to #d8dde5 Satin Ceramic Radiator when coating == 1)
    // -------------------------------------------------------------------------
    float freq = (uEnableDistanceAA > 0.5) ? 6.5 : 54.0;
    vec2 cellFrac = abs(fract(vLocalPos.xy * freq) - 0.5);
    float seamW = (uEnableDistanceAA > 0.5) ? 0.055 : 0.095;
    float seamLine = max(
      1.0 - smoothstep(0.5 - seamW, 0.5, cellFrac.x),
      1.0 - smoothstep(0.5 - seamW, 0.5, cellFrac.y)
    );
    float seamFactor = (uEnableDistanceAA > 0.5) ? (seamLine * 0.26 * aaFade) : (seamLine * 0.80);

    // Subtle radial depth darkening near beveled inner hex border (painterly recessed look!)
    float rHex = length(vLocalPos.xy);
    float recessAO = 1.0 - smoothstep(0.58, 0.82, rHex) * 0.22;

    // 1a. Warm burnished copper-gold shading (ZERO blue-on-yellow olive-green contamination!)
    float sunFacing = smoothstep(-0.18, 0.32, ndl);
    vec3 copperSunlit = colCopperLit * (0.94 + 0.14 * vSeed) * (vec3(1.18, 1.02, 0.72) * (0.58 + 0.52 * pow(keyDiff, 0.75)));
    // On space-facing shadow side (View C foreground & View A near side): rich burnished russet-copper
    // lit by warm corona scatter + inner-swarm golden reflection!
    float radialWarmth = 0.78 + 0.26 * (1.0 - rHex * 0.55) + 0.18 * ndv;
    vec3 copperShadow = colCopperDeep * (0.92 + 0.16 * vSeed) * vec3(1.14, 0.94, 0.76) * radialWarmth;
    vec3 copperLit = mix(copperShadow, copperSunlit, sunFacing);
    copperLit = mix(copperLit, copperLit * 0.52, seamFactor) * recessAO * brushMod;

    // 1b. Satin Ceramic Radiator coating shading (coatingVariant == 1)
    vec3 cerAlbedo = colCeramicCoat * (0.95 + 0.10 * vSeed) * recessAO * brushMod;
    cerAlbedo = mix(cerAlbedo, cerAlbedo * 0.65, seamFactor);
    vec3 cerLit = cerAlbedo * (
      vec3(1.08, 0.98, 0.86) * (smoothstep(-0.10, 0.25, ndl) * (0.34 + 0.66 * pow(keyDiff, 0.82))) +
      vec3(0.32, 0.44, 0.62) * (0.48 + 0.42 * max(-ndl, 0.0))
    );

    lit = mix(copperLit, cerLit, coating);
    specGain = mix(0.44, 0.32, coating);
    specExp = mix(28.0, 22.0, coating);
    specCol = mix(vec3(1.00, 0.82, 0.44), vec3(0.88, 0.94, 1.00), coating);
  } else if (vPartId < 2.5) {
    // -------------------------------------------------------------------------
    // Part 2: Central Front Bronze Collector Node (z > 0) vs Rear Tripod Struts (z <= 0)
    // -------------------------------------------------------------------------
    bool isFrontNode = (vLocalPos.z > 0.0);
    vec3 baseCol = isFrontNode ? colBronzeNode : colTripodSlate;
    baseCol *= brushMod;
    float f1Key = smoothstep(-0.12, 0.24, ndl) * (0.32 + 0.68 * pow(keyDiff, 0.82));
    vec3 fillCol = isFrontNode ? vec3(0.45, 0.24, 0.08) : vec3(0.28, 0.40, 0.60);
    lit = baseCol * (vec3(1.10, 0.94, 0.72) * f1Key + fillCol * (0.50 + 0.42 * max(-ndl, 0.0)));
    if (isFrontNode) {
      float rCore = length(vLocalPos.xy);
      float ringGlow = exp(-pow((rCore - 0.09) * 18.0, 2.0)) * smoothstep(0.65, 1.0, vBuildStage);
      emissive = vec3(0.98, 0.74, 0.32) * ringGlow * 0.44;
    }
    specGain = isFrontNode ? 0.50 : 0.34;
    specExp = 30.0;
  } else {
    // -------------------------------------------------------------------------
    // Part 3: Deep Cool-Cobalt-Slate Rear Thermal Radiator Collar (#1e314f)
    // -------------------------------------------------------------------------
    vec3 radAlbedo = colRadiatorBk * (0.94 + 0.12 * vSeed) * brushMod;
    float f1Key = smoothstep(-0.10, 0.25, ndl) * (0.28 + 0.72 * keyDiff);
    lit = radAlbedo * (vec3(1.05, 0.90, 0.70) * f1Key + vec3(0.32, 0.48, 0.72) * (0.55 + 0.45 * max(-ndl, 0.0)));
    specGain = 0.20;
    specExp = 18.0;
    specCol = vec3(0.74, 0.84, 1.00);
  }

  // Distance-filtered specular highlight vs CE-H8-1 un-filtered harsh sub-pixel sparkle
  float ndh = max(dot(N, H), 0.0);
  float specTerm;
  if (uEnableDistanceAA > 0.5) {
    float filtExp = mix(specExp, 7.0, smoothstep(0.05, 0.32, fw));
    float filtGain = specGain * mix(1.0, 0.26, smoothstep(0.06, 0.35, fw));
    specTerm = pow(ndh, filtExp) * filtGain * smoothstep(-0.08, 0.22, ndl);
  } else {
    // CE-H8-1 counterexample (analogous to H8b O0 un-governed roughness=0.08 thin-line aliasing):
    // Un-filtered sub-pixel metallic micro-bevel & grid ridges beat sharply against pixel centers during rotation!
    float microBeat = 0.5 + 0.5 * sin(
      vLocalPos.x * 168.0 + vLocalPos.y * 142.0 +
      vWorldPos.x * 46.0 + vWorldPos.y * 41.0 + vWorldPos.z * 37.0 + vSeed * 53.0
    );
    float thinRidge = step(0.68, microBeat);
    float darkGap   = step(microBeat, 0.26);
    specTerm = pow(ndh, 64.0) * 3.2 * (0.40 + 1.60 * thinRidge) + thinRidge * 1.15;
    float rimSpike = pow(1.0 - ndv, 2.2) * thinRidge;
    lit = mix(lit, lit * 0.18, darkGap * 0.78);
    lit += vec3(1.00, 0.92, 0.72) * (rimSpike * 0.85 + thinRidge * 0.55);
  }
  lit += specCol * specTerm;

  // Warm grazing corona rim on dark copper/cobalt sails silhouetted against the Star
  float rim = pow(1.0 - ndv, 3.2);
  vec3 rimTint = mix(
    vec3(0.88, 0.56, 0.22),
    vec3(1.00, 0.84, 0.50),
    smoothstep(-0.20, 0.45, ndl)
  );
  if (coating > 0.5 && vPartId > 0.5 && vPartId < 1.5) {
    rimTint = vec3(0.76, 0.86, 1.00);
  }
  lit += rimTint * (rim * (0.12 + 0.16 * aaFade));

  // Subtle construction unfolding warmth along active deployment frontier
  float buildFront = smoothstep(0.02, 0.25, vBuildStage) * (1.0 - smoothstep(0.75, 0.98, vBuildStage));
  lit += vec3(0.95, 0.72, 0.32) * (buildFront * 0.22);

  lit += emissive;
  fragColor = vec4(clamp(lit, 0.0, 1.0), 1.0);
}
