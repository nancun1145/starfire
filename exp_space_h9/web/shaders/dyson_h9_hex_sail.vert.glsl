#version 300 es
precision highp float;

// Starfire H9 — GPU-Instanced Style E Regular Hexagonal Solar Sail Vertex Shader (LOD 0 & LOD 1).
//
// Per-vertex attributes (divisor 0, 36 B stride):
//   0 = aPos    (vec3)
//   1 = aNormal (vec3)
//   2 = aUv     (vec2)
//   3 = aPartId (float: 0=cobaltHexRim, 1=copperGoldSail, 2=tripodAndBronzeNode, 3=radiatorCollar)
//
// Per-instance attributes (divisor 1, 48 B = 12 floats stride, 8,192 x 48 B = 393,216 B VBO):
//   4 = aInstOrbit0 (vec4: radius, bandId [0..3], latOffset, phase0Rad)
//   5 = aInstOrbit1 (vec4: angularSpeedRadS, scale, tiltRollRad, sectorId [0..11])
//   6 = aInstMeta   (vec4: buildStage [0..1], coatingVariant [0=copperGold, 1=ceramic], activeFlag [0/1], seedHash)

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aUv;
layout(location = 3) in float aPartId;

layout(location = 4) in vec4 aInstOrbit0;
layout(location = 5) in vec4 aInstOrbit1;
layout(location = 6) in vec4 aInstMeta;

uniform mat4 uViewProj;
uniform float uTime;
uniform vec4 uBandParams[4]; // x=incRad, y=ascRad, z=rBase, w=angSpeed

out vec3 vWorldPos;
out vec3 vWorldNormal;
out vec3 vLocalPos;
out vec2 vUv;
out float vPartId;
out float vCoating;
out float vBuildStage;
out float vSeed;
out float vSectorId;

vec3 evalBandNormal(float inc, float asc) {
  float ci = cos(inc);
  float si = sin(inc);
  float ca = cos(asc);
  float sa = sin(asc);
  return vec3(sa * si, ci, ca * si);
}

vec3 evalOrbitPos(float r, float inc, float asc, float theta, float latOffset) {
  float ct = cos(theta);
  float st = sin(theta);
  float ci = cos(inc);
  float si = sin(inc);
  float ca = cos(asc);
  float sa = sin(asc);

  float x1 = r * ct;
  float z0 = r * st;
  float y1 = -z0 * si;
  float z1 =  z0 * ci;

  vec3 pos = vec3(
    x1 * ca + z1 * sa,
    y1,
    -x1 * sa + z1 * ca
  );
  return pos + evalBandNormal(inc, asc) * latOffset;
}

vec3 evalOrbitTangent(float inc, float asc, float theta) {
  float ct = cos(theta);
  float st = sin(theta);
  float ci = cos(inc);
  float si = sin(inc);
  float ca = cos(asc);
  float sa = sin(asc);

  float dx1 = -st;
  float dz0 =  ct;
  float dy1 = -dz0 * si;
  float dz1 =  dz0 * ci;

  return normalize(vec3(
    dx1 * ca + dz1 * sa,
    dy1,
    -dx1 * sa + dz1 * ca
  ));
}

void main() {
  float buildStage = aInstMeta.x;
  float activeFlag = aInstMeta.z;

  // Inactive or unbuilt collector collapses cleanly outside clip space (0 fragments)
  if (activeFlag < 0.5 || buildStage <= 0.001) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    vWorldPos = vec3(0.0);
    vWorldNormal = vec3(0.0, 0.0, 1.0);
    vLocalPos = vec3(0.0);
    vUv = vec2(0.0);
    vPartId = 0.0;
    vCoating = 0.0;
    vBuildStage = 0.0;
    vSeed = 0.0;
    vSectorId = 0.0;
    return;
  }

  float r = aInstOrbit0.x;
  int bid = clamp(int(floor(aInstOrbit0.y + 0.5)), 0, 3);
  float latOffset = aInstOrbit0.z;
  float phase0 = aInstOrbit0.w;

  vec4 bp = uBandParams[bid];
  float inc = bp.x;
  float asc = bp.y;

  float angSpeed = aInstOrbit1.x;
  float instScale = aInstOrbit1.y;
  float tiltRoll = aInstOrbit1.z;
  float sectorId = aInstOrbit1.w;

  float theta = phase0 + angSpeed * uTime;
  vec3 worldCenter = evalOrbitPos(r, inc, asc, theta, latOffset);
  vec3 toStar = normalize(-worldCenter);
  vec3 tangent = evalOrbitTangent(inc, asc, theta);

  // Precision-aligned star-facing hex frame:
  //   local +X strictly parallel to orbital guide rail tangent
  //   local +Y parallel to orbital band normal
  //   local +Z strictly facing central Star [0, 0, 0]
  vec3 axisX = normalize(tangent - toStar * dot(tangent, toStar));
  vec3 axisY = normalize(cross(toStar, axisX));

  float cr = cos(tiltRoll);
  float sr = sin(tiltRoll);
  vec3 rightVec = axisX * cr + axisY * sr;
  vec3 upVec    = -axisX * sr + axisY * cr;

  // Progressive mechanical unfolding by partId as buildStage sweeps 0 -> 1
  vec3 localP = aPos;
  if (aPartId < 0.5) {
    // 0: Dark-cobalt beveled hex frame deploys first
    float sRim = smoothstep(0.0, 0.52, buildStage);
    localP *= mix(0.22, 1.0, sRim);
  } else if (aPartId < 1.5) {
    // 1: Burnished copper-gold hexagonal sail membrane unfolds cleanly inside frame
    float sSail = smoothstep(0.24, 1.0, buildStage);
    localP.xy *= mix(0.12, 1.0, sSail);
  } else if (aPartId < 2.5) {
    // 2: Tripod mounting struts & central bronze node lock in early
    float sStrut = smoothstep(0.08, 0.62, buildStage);
    localP *= mix(0.30, 1.0, sStrut);
  } else {
    // 3: Rear radiator collar deploys with struts
    float sCollar = smoothstep(0.16, 0.84, buildStage);
    localP *= mix(0.28, 1.0, sCollar);
  }

  vec3 scaledLocal = localP * instScale;
  vec3 worldPos =
    worldCenter +
    rightVec * scaledLocal.x +
    upVec * scaledLocal.y +
    toStar * scaledLocal.z;

  vec3 worldNormal = normalize(
    rightVec * aNormal.x +
    upVec * aNormal.y +
    toStar * aNormal.z
  );

  vWorldPos = worldPos;
  vWorldNormal = worldNormal;
  vLocalPos = localP;
  vUv = aUv;
  vPartId = aPartId;
  vCoating = aInstMeta.y;
  vBuildStage = buildStage;
  vSeed = aInstMeta.w;
  vSectorId = sectorId;

  gl_Position = uViewProj * vec4(worldPos, 1.0);
}
