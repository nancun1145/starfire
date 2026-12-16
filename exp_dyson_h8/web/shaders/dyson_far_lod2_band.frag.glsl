#version 300 es
precision highp float;

// Starfire H8 — Far-Field LOD 2 Merged Multi-Band Dyson Shell Fragment Shader.
//
// Strictly uses 1 texture unit:
//   - Unit 0: uBrushTex (/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png)
//
// Analytically shades the 12-sector Dyson shell at View A (Dist = 14.0) with:
//   - Exact sunlit warm-gold inner concave arc vs shadowed cool-slate outer silhouette arc
//   - Per-sector live construction progress (uSectorBuild[12]) matching LOD 0/1 orbital sweep
//   - Per-sector switchable coating (uSectorCoating[12]: 0=ochre-gold, 1=ceramic radiator)
//   - fwidth()-band-limited Keplerian rotating collector array micro-structure (zero shimmer!)

in vec3 vWorldPos;
in vec3 vInwardNormal;
in float vAngleRad;
in float vAcrossV;
in float vSectorId;
in float vAngSpeed;
in float vBandLayer;

out vec4 fragColor;

uniform sampler2D uBrushTex;
uniform vec3 uCamPos;
uniform float uTime;
uniform float uEnableDistanceAA;
uniform float uSectorBuild[12];
uniform float uSectorCoating[12];
uniform float uSectorActive[12];
uniform float uSectorDensity[12];

const float TWO_PI = 6.28318530718;

void main() {
  int sid = clamp(int(floor(vSectorId + 0.5)), 0, 11);
  float activeF = uSectorActive[sid];
  float buildP  = uSectorBuild[sid];
  if (activeF < 0.5 || buildP <= 0.001) {
    discard;
  }

  // Keplerian rotating orbital coordinate along the sector belt
  float thetaOrb = vAngleRad - vAngSpeed * uTime;
  float orderFrac = fract(thetaOrb / TWO_PI);

  // Exact same progressive orbital construction front as packSectorInstances()
  float localBuild = clamp((buildP * 1.15 - orderFrac * 0.92) / 0.23, 0.0, 1.0);
  if (localBuild <= 0.02) {
    discard;
  }

  // Keep band width aligned with collector orbital lanes & deployment unfolding
  float density = clamp(uSectorDensity[sid], 0.5, 1.0);
  float halfBand = mix(0.32, 0.98, localBuild) * mix(0.86, 1.0, density);
  if (abs(vAcrossV) > halfBand) {
    discard;
  }

  // Exact 4-lane staggered orbital collector structure matching dyson_h8_math.js:
  //   layer 0 (rBase - 0.024) carries even lanes 0 & 2;
  //   layer 1 (rBase + 0.024) carries odd  lanes 1 & 3.
  // Translucent inter-lane gaps let the blazing Star and sunlit inner arcs shine through
  // just like full 8,192 instanced geometry while fwidth() AA prevents all sub-pixel shimmer!
  float acrossNorm = vAcrossV / max(halfBand, 0.1);
  float fwAcross = max(fwidth(acrossNorm), 0.012);
  float aaEdge = (uEnableDistanceAA > 0.5) ? max(0.055, fwAcross * 1.45) : 0.025;

  float laneA = (vBandLayer < 0.5) ? -0.74 : -0.34;
  float laneB = (vBandLayer < 0.5) ?  0.24 :  0.72;
  float laneHalfW = (vBandLayer < 0.5) ? 0.165 : 0.195;

  float dLane = min(abs(acrossNorm - laneA), abs(acrossNorm - laneB));
  float laneMask = 1.0 - smoothstep(laneHalfW - aaEdge, laneHalfW + aaEdge, dLane);
  // Soft inner halo around each lane gives authentic 720p macro density when 8,192 collectors blend
  float laneFill = (1.0 - smoothstep(laneHalfW, laneHalfW + 0.24, dLane)) * 0.22 * density;
  float laneCov = clamp(laneMask + laneFill, 0.0, 1.0);
  if (laneCov <= 0.015) {
    discard;
  }

  // Longitudinal collector spacing along each orbital lane (fwidth()-filtered to eliminate rotation shimmer!)
  float cellU = (thetaOrb / TWO_PI) * mix(118.0, 168.0, density) + vBandLayer * 0.5;
  float fwU = fwidth(cellU);
  float filterU = (uEnableDistanceAA > 0.5)
    ? (1.0 - smoothstep(0.18, 0.65, fwU))
    : 1.0;

  // Converges smoothly to steady ~0.76 fill factor at far View A so orbital rotation has near-zero flicker
  float patU = 0.5 + 0.5 * cos(cellU * TWO_PI);
  float cellSignal = mix(0.76, 0.52 + 0.48 * patU, filterU);

  // Determine inner sunlit concave surface vs outer cool-slate shadowed backplate
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 N_in = normalize(vInwardNormal);
  vec3 L = normalize(-vWorldPos); // strictly toward central Star
  float facingInner = dot(N_in, V);
  bool isInnerSide = (facingInner >= 0.0);
  vec3 N = isInnerSide ? N_in : -N_in;

  // Object-space impasto brush modulation locked to rotating orbital coordinate (continuous UV for GL_REPEAT)
  vec2 brushUv = vec2((thetaOrb / TWO_PI) * 14.0, acrossNorm * 1.3 + vBandLayer * 0.37);
  float brush = texture(uBrushTex, brushUv).r;
  float brushMod = 0.92 + 0.16 * brush;

  float coating = clamp(uSectorCoating[sid], 0.0, 1.0);
  vec3 colBoneCeramic = vec3(0.867, 0.843, 0.784);  // #ddd7c8
  vec3 colOchreSail   = vec3(0.788, 0.573, 0.208);  // #c99235
  vec3 colCeramicCoat = vec3(0.812, 0.835, 0.871);  // #cfd5de
  vec3 colRadiatorBk  = vec3(0.165, 0.227, 0.322);  // #2a3a52
  vec3 colSpaceFill   = vec3(0.149, 0.267, 0.431);  // #26446e

  vec3 sailCol = mix(colOchreSail, colCeramicCoat, coating);
  // Macro average of collector sail (~74%) + bone-white ceramic structural spine (~26%), calibrated to LOD 0 View A
  vec3 macroInnerAlbedo = mix(colBoneCeramic * 0.90, sailCol, 0.74) * (0.84 + 0.22 * cellSignal) * brushMod;
  vec3 macroOuterAlbedo = mix(colRadiatorBk, colBoneCeramic * 0.44, 0.20 * cellSignal) * brushMod;

  vec3 col;
  float alpha;
  if (isInnerSide) {
    // Sunlit warm-ochre inner concave arc directly illuminated by central Star
    float ndl = max(dot(N, L), 0.0);
    float viewGrazing = clamp(abs(facingInner), 0.0, 1.0);
    vec3 keyLight = vec3(0.98, 0.81, 0.56) * (0.62 + 0.38 * ndl);
    vec3 bounce   = vec3(0.28, 0.19, 0.09) * (1.0 - viewGrazing * 0.45);
    col = macroInnerAlbedo * (keyLight + bounce + colSpaceFill * 0.20);

    // Subtle distance-filtered golden sheen along sunlit inner arc
    vec3 H = normalize(L + V);
    float ndh = max(dot(N, H), 0.0);
    float sheen = pow(ndh, 14.0) * mix(0.20, 0.14, coating);
    col += mix(vec3(0.98, 0.82, 0.50), vec3(0.86, 0.92, 1.0), coating) * sheen;

    alpha = laneCov * mix(0.68, 0.86, density) * (0.82 + 0.18 * cellSignal);
  } else {
    // Shadowed cool-slate dark outer silhouette arc facing deep space
    float ndv = max(dot(N, V), 0.0);
    float rim = pow(1.0 - ndv, 2.8);
    col = macroOuterAlbedo * (colSpaceFill * 1.12 + vec3(0.11, 0.16, 0.23));
    // Warm starlight rim bleed along outer grazing silhouette
    vec3 edgeRim = mix(vec3(0.24, 0.42, 0.66), vec3(0.76, 0.55, 0.26), 0.32 + 0.32 * vBandLayer);
    col += edgeRim * (rim * 0.38);

    alpha = laneCov * mix(0.72, 0.88, density) * (0.84 + 0.16 * cellSignal);
  }

  // Subtle bone-white ceramic structural spine accent down the center of each lane
  float spineCenter = 1.0 - smoothstep(0.02, 0.065, dLane);
  col = mix(col, colBoneCeramic * (isInnerSide ? 0.92 : 0.38), spineCenter * (isInnerSide ? 0.18 : 0.14));

  // Subtle construction front warmth where collectors are actively unfolding
  float buildFront = smoothstep(0.02, 0.30, localBuild) * (1.0 - smoothstep(0.72, 0.98, localBuild));
  col += vec3(0.90, 0.70, 0.32) * (buildFront * 0.24);

  fragColor = vec4(clamp(col, 0.0, 1.0), clamp(alpha, 0.0, 0.94));
}
