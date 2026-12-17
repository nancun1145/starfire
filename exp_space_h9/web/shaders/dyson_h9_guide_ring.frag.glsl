#version 300 es
precision highp float;

// Starfire H9 — Style E Bone-White Ceramic Guide Rings, Hero Sector 0 Sculpted Cathedral Arch,
// Warm-Gold Energy Focusing Drums & Dark-Steel-Blue Space-Frame Truss Fragment Shader.
//
// Strictly uses 1 texture unit:
//   - Unit 0: uBrushTex (/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png)
//
// Palette aligned with h8b_dyson_spec.json:
//   - partId 0: Bone-White Ceramic (#ded6c4 lit / cool cobalt-graphite shadow #383d4a)
//   - partId 1: Dark-Steel-Blue Space-Frame Truss (#384e70 lit / #1e2d44 shadow)
//   - partId 2: Warm-Gold Energy Focusing Drums (#e29a28 with soft golden core emissive)
//   - partId 3: Dark Graphite Architectural Bulkhead Trim (#2b3342)

in vec3 vWorldPos;
in vec3 vWorldNormal;
in vec2 vUv;
in float vBandId;
in float vSectorId;
in float vOrderFrac;
in float vPartId;

out vec4 fragColor;

uniform sampler2D uBrushTex;
uniform vec3 uCamPos;
uniform float uEnableDistanceAA;
uniform float uSectorBuild[12];
uniform float uSectorActive[12];

void main() {
  // Compute derivatives & impasto brush sample before any discard for clean 2x2 quad gradients
  float fw = length(fwidth(vUv));
  vec2 brushUv = vUv * 2.2 + vec2(vBandId * 0.37, vSectorId * 0.19);
  float brush = texture(uBrushTex, brushUv).r;

  int sid = clamp(int(floor(vSectorId + 0.5)), 0, 11);
  float activeF = uSectorActive[sid];
  float buildP  = uSectorBuild[sid];
  if (activeF < 0.5 || buildP <= 0.001) {
    discard;
  }

  // Exact progressive construction front synced with instanced hex sails & LOD 2 band shell
  float localBuild = clamp((buildP * 1.15 - vOrderFrac * 0.92) / 0.23, 0.0, 1.0);
  if (localBuild <= 0.02) {
    discard;
  }

  vec3 N = normalize(vWorldNormal) * (gl_FrontFacing ? 1.0 : -1.0);
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(-vWorldPos); // strictly toward central Star [0, 0, 0]
  vec3 H = normalize(L + V);

  // Distance-aware fwidth AA for architectural panel grooves & specular roughness
  float aaFade = (uEnableDistanceAA > 0.5)
    ? (1.0 - smoothstep(0.06, 0.30, fw))
    : 1.0;

  // Object-space Style E F3 impasto brushstroke relief
  float brushMod = mix(1.0, 0.88 + 0.24 * brush, 0.55 + 0.45 * aaFade);

  vec3 colBoneCeramic = vec3(0.871, 0.839, 0.769); // #ded6c4 exact H8b anchor
  vec3 colSteelTruss  = vec3(0.320, 0.440, 0.610); // crisp steel-blue cathedral truss
  vec3 colGoldDrum    = vec3(0.886, 0.604, 0.157); // #e29a28 warm energy focusing cylinder
  vec3 colDarkTrim    = vec3(0.220, 0.240, 0.290); // #383d4a dark truss graphite

  vec3 baseAlbedo = colBoneCeramic;
  float specGain = 0.24;
  float specExp = 20.0;
  vec3 emissive = vec3(0.0);

  if (vPartId < 0.5) {
    // Part 0: Bone-White Ceramic Guide Rails & Sculpted Cathedral Girder Arch Blocks
    vec2 panelFrac = abs(fract(vUv * vec2(4.0, 8.0)) - 0.5);
    float groove = max(
      1.0 - smoothstep(0.41, 0.50, panelFrac.x),
      1.0 - smoothstep(0.41, 0.50, panelFrac.y)
    );
    float blockTone = 0.94 + 0.10 * sin(floor(vUv.x * 4.0) * 1.7 + floor(vUv.y * 8.0) * 2.3);
    baseAlbedo = mix(colBoneCeramic * blockTone, colBoneCeramic * 0.66, groove * 0.44 * aaFade);
    specGain = 0.28;
    specExp = 22.0;
  } else if (vPartId < 1.5) {
    // Part 1: Dark-Steel-Blue Triangular Space-Frame Truss Cage (H8b Shot 1 & Shot 2!)
    baseAlbedo = colSteelTruss;
    specGain = 0.38;
    specExp = 28.0;
  } else if (vPartId < 2.5) {
    // Part 2: Warm-Gold Energy Focusing Drum Cylinders embedded in Cathedral Bays
    float bandRib = 0.86 + 0.14 * sin(vUv.y * 25.1327);
    baseAlbedo = colGoldDrum * mix(1.0, bandRib, aaFade);
    specGain = 0.52;
    specExp = 32.0;
    emissive = vec3(0.95, 0.64, 0.18) * (0.28 + 0.14 * brush);
  } else {
    // Part 3: Dark Architectural Bulkhead Trim
    baseAlbedo = colDarkTrim;
    specGain = 0.20;
    specExp = 18.0;
  }

  baseAlbedo *= brushMod;

  // Classical Style E 3-Tone Painterly Lighting:
  //   - Blazing warm golden Starlight key on star-facing facets
  //   - Cool graphite-cobalt space fill (#383d4a / #1e3354) on shadow facets (never muddy!)
  float ndl = dot(N, L);
  float keyDiff = max(ndl, 0.0);
  float f1Key = smoothstep(-0.10, 0.24, ndl) * (0.34 + 0.66 * pow(keyDiff, 0.80));
  float warmBounce = (1.0 - abs(ndl)) * 0.26 * smoothstep(-0.55, 0.45, ndl);
  float coolFill = 0.42 + 0.46 * max(-ndl, 0.0);

  vec3 keyLightCol  = vec3(1.12, 0.97, 0.78);
  vec3 bounceCol    = vec3(0.54, 0.38, 0.19);
  vec3 spaceFillCol = (vPartId > 1.5 && vPartId < 2.5)
    ? vec3(0.48, 0.26, 0.09)   // warm copper shadow on gold drums (zero olive-green!)
    : vec3(0.24, 0.33, 0.49);  // cool cobalt-slate shadow on bone-white ceramic & steel truss

  vec3 lit = baseAlbedo * (
    keyLightCol * f1Key +
    bounceCol * warmBounce +
    spaceFillCol * coolFill
  );

  // Distance-filtered architectural specular highlight
  float ndh = max(dot(N, H), 0.0);
  float filtExp = (uEnableDistanceAA > 0.5) ? mix(specExp, 8.0, smoothstep(0.06, 0.32, fw)) : specExp;
  float filtGain = (uEnableDistanceAA > 0.5) ? specGain * mix(1.0, 0.30, smoothstep(0.06, 0.35, fw)) : specGain;
  float specTerm = pow(ndh, filtExp) * filtGain * smoothstep(-0.08, 0.24, ndl);
  lit += vec3(1.00, 0.92, 0.74) * specTerm;

  // Crisp architectural rim catching warm starlight on near grazing edges & cool blue on space edges
  float ndv = max(dot(N, V), 0.0);
  float rim = pow(1.0 - ndv, 3.0);
  vec3 rimTint = mix(vec3(0.38, 0.54, 0.78), vec3(1.00, 0.84, 0.54), smoothstep(-0.25, 0.45, ndl));
  lit += rimTint * (rim * (0.16 + 0.18 * aaFade));

  // Subtle warm construction front highlight when scrubbing Sector buildProgress 0 -> 1
  float buildFront = smoothstep(0.02, 0.26, localBuild) * (1.0 - smoothstep(0.74, 0.98, localBuild));
  lit += vec3(0.96, 0.72, 0.32) * (buildFront * 0.28);

  lit += emissive;
  fragColor = vec4(clamp(lit, 0.0, 1.0), 1.0);
}
