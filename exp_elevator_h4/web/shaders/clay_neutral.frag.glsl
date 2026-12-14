#version 300 es
precision highp float;

// Starfire Experiment H4 (T8: Orbital Space Elevator — First Segment)
// Stage 1 Untextured Solid Matte Clay Shader for Passage, Clearance & Occlusion Proof:
//   - Zero surface textures (only 2048x2048 3x3 PCF directional shadow map)
//   - Clean stepped matte clay tones by uPartGroup so tether/truss/rails/cladding/ring/climber separate clearly
//   - Preserves high-visibility matte tracking bands on climber dorsal stripe & 6-spoke guide rollers
//   - Optional subtle warm coral warning tint when uFaultHighlight > 0.5 for CE inspection

in vec3 vWorldPos;
in vec3 vWorldNorm;
in vec3 vWorldTan;
in float vTanSign;
in vec3 vObjPos;
in vec3 vObjNorm;
in vec2 vUv;
in vec4 vCol;
in float vPartId;
in vec4 vShadowCoord;

out vec4 fragColor;

uniform sampler2D uShadowMap;
uniform float uHasShadowMap;
uniform float uExposure;
uniform float uObjectAlpha;
uniform int uDiagMode;        // 0=normal clay, 6=part_mask
uniform float uPartHighlight;
uniform int uPartGroup;       // 0=tether, 1=segment_core, 2=cladding, 3=ring, 4=climber_body, 5=climber_roller, 6=climber_brake
uniform float uFaultHighlight; // 0.0 normal clay, 1.0 subtle warm coral warning tint for CE inspection

uniform vec3 uCamPos;
uniform vec3 uSunDir;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uPlanetShineDir;
uniform vec3 uPlanetShineColor;
uniform float uPlanetShineIntensity;
uniform vec3 uAmbientSpaceRgb;

float linToSrgbCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.0031308) ? (12.92 * c) : (1.055 * pow(c, 1.0 / 2.4) - 0.055);
}
vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }
vec3 aces(vec3 x) {
  x = max(x, vec3(0.0));
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

float sampleShadow(vec4 sc, float ndl) {
  if (uHasShadowMap < 0.5 || ndl <= 0.0) return 1.0;
  vec3 proj = sc.xyz / max(sc.w, 1e-5) * 0.5 + 0.5;
  if (proj.x < 0.002 || proj.x > 0.998 || proj.y < 0.002 || proj.y > 0.998 || proj.z > 0.999) return 1.0;
  float bias = max(0.0024, 0.0068 * (1.0 - ndl));
  vec2 texel = vec2(1.0 / 2048.0);
  float lit = 0.0;
  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      float d = texture(uShadowMap, proj.xy + vec2(float(dx), float(dy)) * texel).r;
      lit += (proj.z - bias <= d) ? 1.0 : 0.0;
    }
  }
  return lit / 9.0;
}

void main() {
  if (uObjectAlpha <= 0.002) discard;

  if (uDiagMode == 6) {
    fragColor = (uPartHighlight > 0.5) ? vec4(1.0, 0.0, 1.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }

  vec3 N = normalize(vWorldNorm);
  if (!gl_FrontFacing) N = -N;

  // Detect explicit warm ochre/beacon tracking marks encoded in vertex COLOR_0 (if present)
  bool hasWarmVCol = (vCol.r > vCol.b + 0.06) && (vCol.r > 0.35);
  bool hasCoolGraphiteVCol = (vCol.b > vCol.r + 0.025);

  // Neutral matte clay tones slightly stepped by uPartGroup for crisp untextured structural separation
  vec3 clayAlbedo = vec3(0.46, 0.45, 0.43);
  vec3 subtleLift = vec3(0.0);

  if (uPartGroup == 0) {
    // 0: Continuous central tether (deep cool slate clay so tether transit is unmistakable)
    clayAlbedo = vec3(0.11, 0.12, 0.14);
  } else if (uPartGroup == 1) {
    // 1: Standard segment core (truss columns & precision dual guide rails)
    bool isRailTrack = (abs(vObjPos.x) >= 3.79 && abs(vObjPos.x) <= 4.76 && abs(vObjPos.z) <= 0.86);
    clayAlbedo = isRailTrack ? vec3(0.30, 0.32, 0.35) : vec3(0.22, 0.23, 0.25);
  } else if (uPartGroup == 2) {
    // 2: Outer cladding slabs (light warm limestone clay; subtly warmer buff on Change-2 service cladding)
    bool isOchreServiceClad = (vPartId > 3.5 && vPartId < 4.5);
    clayAlbedo = isOchreServiceClad ? vec3(0.55, 0.45, 0.31) : vec3(0.58, 0.56, 0.52);
    if (hasCoolGraphiteVCol) {
      clayAlbedo = vec3(0.25, 0.26, 0.29);
    }
  } else if (uPartGroup == 3) {
    // 3: Coupling ring (crisp stone outer armor + darkened recessed inner octagonal bore cavity)
    bool isInnerBore = (vCol.r < 0.82 && hasCoolGraphiteVCol);
    clayAlbedo = isInnerBore ? vec3(0.17, 0.18, 0.21) : vec3(0.48, 0.47, 0.44);
  } else if (uPartGroup == 4) {
    // 4: Climber body (bright ivory bridge pods, slate drive sponsons, high-vis matte dorsal tracking stripe)
    bool isDorsalStripe = (abs(vObjPos.z) > 2.665 && abs(vObjPos.x) <= 0.90 && abs(vObjPos.y) <= 5.20 && abs(abs(vObjPos.y) - 2.55) > 0.245);
    if (hasWarmVCol || isDorsalStripe) {
      clayAlbedo = vec3(0.70, 0.43, 0.12);
    } else if (hasCoolGraphiteVCol) {
      clayAlbedo = vec3(0.27, 0.29, 0.32);
    } else {
      clayAlbedo = vec3(0.67, 0.65, 0.60);
    }
  } else if (uPartGroup == 5) {
    // 5: Guide roller wheels (dark slate outer tire + high-vis matte ochre spokes + bright Spoke-0 index bar)
    bool isIndexBar = (vObjPos.x > 0.24 && abs(vObjPos.y) < 0.078 && abs(vObjPos.z) > 0.295);
    bool isSpokeZone = (!hasCoolGraphiteVCol && length(vObjPos.xy) < 0.585);
    if (isIndexBar) {
      clayAlbedo = vec3(0.92, 0.80, 0.46);
      subtleLift = vec3(0.05, 0.035, 0.01);
    } else if (hasWarmVCol || isSpokeZone) {
      clayAlbedo = vec3(0.72, 0.46, 0.14);
    } else {
      clayAlbedo = vec3(0.20, 0.22, 0.25);
    }
  } else if (uPartGroup == 6) {
    // 6: Brake caliper pads (dark slate friction face + high-vis matte ochre caliper housing)
    if (vCol.r < 0.85 && hasCoolGraphiteVCol) {
      clayAlbedo = vec3(0.18, 0.20, 0.23);
    } else if (hasWarmVCol || !hasCoolGraphiteVCol) {
      clayAlbedo = vec3(0.66, 0.43, 0.16);
    } else {
      clayAlbedo = vec3(0.32, 0.34, 0.37);
    }
  }

  // Optional subtle warm coral warning tint ONLY when CE fault highlight is explicitly requested
  if (uFaultHighlight > 0.5) {
    clayAlbedo = mix(clayAlbedo, vec3(0.74, 0.23, 0.17), 0.56);
    subtleLift += vec3(0.055, 0.014, 0.010);
  }

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);
  float ndlRaw = dot(N, L);
  float ndl = max(ndlRaw, 0.0);
  float shad = sampleShadow(vShadowCoord, ndl);

  // Clean matte clay shading with broad gentle wrap & subtle bevel definition
  float diff = ndl * shad;
  vec3 H = normalize(V + L);
  float ndh = max(dot(N, H), 0.0);
  float softSpec = pow(ndh, 14.0) * 0.032 * smoothstep(0.05, 0.28, ndlRaw) * shad;

  vec3 pDir = normalize(uPlanetShineDir);
  float planetBounce = clamp(dot(N, pDir) * 0.5 + 0.5, 0.0, 1.0);
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y * 0.35 + 0.40, -L.z));
  float shadowRelief = mix(0.78, 1.18, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));

  vec3 ambLight = uAmbientSpaceRgb * 1.40 + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.56);
  vec3 col = clayAlbedo * ambLight * shadowRelief
           + (clayAlbedo * diff * 0.88 + vec3(softSpec)) * uSunColor * uSunIntensity
           + subtleLift;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
