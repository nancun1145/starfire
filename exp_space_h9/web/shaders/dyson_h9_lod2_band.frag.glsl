#version 300 es
precision highp float;

// Starfire H9 — Far-Field LOD 2 4-Band Modular 12-Sector Hex-Sail Bank Fragment Shader.
//
// Strictly uses 1 texture unit:
//   - Unit 0: uBrushTex (/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png)
//
// Visual Alignment with H8b Shot 1 + Anti-Shimmer Hard Gate (24-frame HF Laplacian RMS <= 10.0):
//   - 12 discrete 30° longitude sector banks per orbital band with crisp 4.5° inter-sector
//     engineering gaps showing the slender twin bone-white ceramic guide rails.
//   - Open central twin-rail channel flanked by 2 staggered upper + 2 staggered lower modular
//     hex-sail rows (plus outer flank rows when S3_8192 expansion density is active).
//   - Strictly fwidth()-band-limited hexagonal cell modulation so front/back faces read as crisp
//     modular golden/copper hex rows while grazing ring limbs stay rock-steady during rotation.
//   - 2-pass face-culled compositing (gl.BACK -> far sunlit pale-gold inner rows; gl.FRONT ->
//     near dark burnished copper-bronze hex silhouettes against the blazing golden Star).

in vec3 vWorldPos;
in vec3 vInwardNormal;
in float vThetaInBand;
in float vAcrossV;
in float vBandId;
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
  // Continuous coordinates, derivatives & brush lookup hoisted before any discard for clean 2x2 quads!
  float secCoord = (vThetaInBand / TWO_PI) * 12.0;
  float fwSec = max(fwidth(secCoord), 0.004);
  float fwV = max(fwidth(vAcrossV), 0.012);
  float fwCol = max(fwidth(secCoord * 16.0), 0.02);
  vec2 brushUv = vec2(secCoord * 1.4, vAcrossV * 1.5 + vBandLayer * 0.41);
  float brush = texture(uBrushTex, brushUv).r;

  int sid = clamp(int(floor(mod(secCoord, 12.0))), 0, 11);

  float activeF = uSectorActive[sid];
  float buildP  = uSectorBuild[sid];
  if (activeF < 0.5 || buildP <= 0.001) {
    discard;
  }

  float secFrac = fract(secCoord); // 0..1 across this 30° longitude sector

  // Crisp 4.5° inter-sector engineering gaps (2.25° = 0.075 margin at each sector end, H8b Shot 1!)
  float gapMargin = 0.075;
  float gapAA = max(0.032, fwSec * 2.5);
  float gapMask =
    smoothstep(gapMargin - gapAA, gapMargin + gapAA, secFrac) *
    (1.0 - smoothstep(1.0 - gapMargin - gapAA, 1.0 - gapMargin + gapAA, secFrac));
  if (gapMask <= 0.015) {
    discard;
  }

  // Exact progressive construction front synced with instanced hex sails & guide rails
  float orderFrac = clamp((secFrac - gapMargin) / (1.0 - 2.0 * gapMargin), 0.0, 1.0);
  float localBuild = clamp((buildP * 1.15 - orderFrac * 0.92) / 0.23, 0.0, 1.0);
  if (localBuild <= 0.02) {
    discard;
  }

  // Central twin-rail opening (widened gently on Hero Sector 0 Band_A_Eq so the 3D sculpted
  // cathedral arch & steel-blue truss stand proudly unobstructed!)
  float absV = abs(vAcrossV);
  float aaV = (uEnableDistanceAA > 0.5) ? max(0.068, fwV * 1.75) : 0.022;

  bool isHeroCathedral = (vBandId < 0.5 && sid == 0);
  float centerGap = isHeroCathedral ? 0.54 : 0.24;
  if (absV < centerGap - aaV) {
    discard;
  }

  float density = clamp(uSectorDensity[sid], 0.5, 1.0);
  float outerLimit = mix(0.86, 1.00, smoothstep(0.76, 0.96, density)) * mix(0.45, 1.0, localBuild);
  if (absV > outerLimit + aaV) {
    discard;
  }

  // Staggered modular hex rows flanking the twin guide rails:
  //   Inner pair at +/-0.41, Outer pair at +/-0.72 (plus subtle outer expansion flank at +/-0.94 in S3)
  float rowA = isHeroCathedral ? 0.66 : 0.41;
  float rowB = isHeroCathedral ? 0.90 : 0.72;
  float dRowA = abs(absV - rowA);
  float dRowB = abs(absV - rowB);
  float dRow = min(dRowA, dRowB);
  bool isOuterRow = (dRowB < dRowA);

  // Subtle S3 expansion outer flank row when density == 1.0
  float expMask = 0.0;
  if (!isHeroCathedral && density > 0.85) {
    float dRowExp = abs(absV - 0.94);
    expMask = (1.0 - smoothstep(0.07 - aaV, 0.07 + aaV, dRowExp)) * smoothstep(0.85, 0.98, density);
  }

  float rowHalfW = 0.118;
  float rowMask = 1.0 - smoothstep(rowHalfW - aaV, rowHalfW + aaV, dRow);
  rowMask = max(rowMask, expMask);
  if (rowMask <= 0.015) {
    discard;
  }

  // Strictly Nyquist-safe fwidth() band-limiting of longitudinal hex beads (eliminates rotation flicker!)
  float colCoord = secCoord * 16.0 + (isOuterRow ? 0.5 : 0.0) + vBandLayer * 0.25;
  float filterCol = (uEnableDistanceAA > 0.5)
    ? (1.0 - smoothstep(0.025, 0.12, fwCol))
    : 1.0;

  // Smooth hexagonal cell envelope: crisp hex beads where well-resolved, silky rhythmic fill at View A!
  float cellU = abs(fract(colCoord) - 0.5) * 2.0; // 0 at hex center, 1 at gap
  float cellV = clamp(dRow / max(rowHalfW, 0.05), 0.0, 1.0);
  float hexD = max(cellV, cellV * 0.5 + cellU * 0.866);
  float hexEdgeAA = max(0.24, fwCol * 1.45);
  float hexSolid = 1.0 - smoothstep(0.84 - hexEdgeAA, 0.84 + hexEdgeAA, hexD);
  float hexRimRing = smoothstep(0.58 - hexEdgeAA, 0.70 + hexEdgeAA, hexD) * hexSolid;

  // Energy-conserving band-limit convergence to steady 0.80 fill factor at far distance
  float cellCov = mix(0.80, hexSolid, filterCol);
  float rimFactor = mix(0.26, hexRimRing, filterCol);

  float totalCov = gapMask * rowMask * cellCov;
  if (totalCov <= 0.02) {
    discard;
  }

  // Determine sunlit far inner concave wall vs shadowed near outer silhouette wall
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 N_in = normalize(vInwardNormal);
  vec3 L = normalize(-vWorldPos); // strictly toward central Star [0, 0, 0]
  float facingInner = dot(N_in, V);
  bool isInnerSide = (facingInner >= 0.0);
  vec3 N = isInnerSide ? N_in : -N_in;

  float brushMod = 0.90 + 0.20 * brush;

  float coating = clamp(uSectorCoating[sid], 0.0, 1.0);

  // H8b Shot 1 exact palette:
  //   - Far sunlit inner rows: gleaming pale warm-gold (#f5dc82 / #e4b64c)
  //   - Near shadowed outer rows: rich burnished dark copper-bronze (#743b16) + dark cobalt hex rim (#1d3254)
  //     (ZERO muddy olive-green!)
  //   - Ceramic swap (coating == 1): crisp satin silver-ceramic (#dce2ea lit / #647894 shadow)
  vec3 colGoldInner   = vec3(0.955, 0.825, 0.445);
  vec3 colCopperOuter = vec3(0.490, 0.245, 0.088);
  vec3 colCobaltRim   = vec3(0.115, 0.200, 0.345);
  vec3 colCerInner    = vec3(0.865, 0.890, 0.930);
  vec3 colCerOuter    = vec3(0.390, 0.470, 0.590);

  vec3 col;
  float alpha;
  if (isInnerSide) {
    // Sunlit far inner wall directly illuminated by the blazing Star
    float ndl = max(dot(N, L), 0.0);
    vec3 faceCol = mix(colGoldInner, colCerInner, coating);
    vec3 rimCol  = mix(vec3(0.48, 0.36, 0.20), vec3(0.38, 0.48, 0.64), coating);
    col = mix(faceCol, rimCol, rimFactor * 0.36) * (0.76 + 0.32 * ndl) * brushMod;

    // Gentle distance-filtered golden sheen on sunlit hex rows
    vec3 H = normalize(L + V);
    float ndh = max(dot(N, H), 0.0);
    float sheen = pow(ndh, 12.0) * mix(0.22, 0.14, coating);
    col += mix(vec3(1.00, 0.88, 0.56), vec3(0.88, 0.94, 1.00), coating) * sheen;

    alpha = totalCov * mix(0.82, 0.94, density);
  } else {
    // Shadowed near outer wall silhouetted dramatically across the blazing Star & amber corona!
    float ndv = max(dot(N, V), 0.0);
    float rim = pow(1.0 - ndv, 2.6);
    vec3 faceCol = mix(colCopperOuter, colCerOuter, coating);
    col = mix(faceCol, colCobaltRim, rimFactor * 0.58) * (0.86 + 0.24 * ndv) * brushMod;
    // Warm amber corona edge-bleed along grazing silhouette (H8b Shot 1 foreground hexagons!)
    vec3 edgeGlow = mix(vec3(0.78, 0.42, 0.14), vec3(0.42, 0.58, 0.80), coating);
    col += edgeGlow * (rim * 0.26);

    alpha = totalCov * mix(0.86, 0.95, density);
  }

  // Subtle construction front warmth when Sector buildProgress is scrubbed 0 -> 1
  float buildFront = smoothstep(0.02, 0.28, localBuild) * (1.0 - smoothstep(0.72, 0.98, localBuild));
  col += vec3(0.96, 0.72, 0.32) * (buildFront * 0.28);

  fragColor = vec4(clamp(col, 0.0, 1.0), clamp(alpha, 0.0, 0.96));
}
