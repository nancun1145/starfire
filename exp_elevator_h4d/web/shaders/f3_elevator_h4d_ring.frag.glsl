#version 300 es
precision highp float;

// Starfire Experiment H4d — F1 + F3 Object-Space Brushstroke Fragment Shader with Per-Ring Gated Tier-B Structural Layer
// Derived strictly from H4b f3_elevator_brushstroke.frag.glsl + H4c single-piece coupling_ring structural layer:
//   - Preserves Mode C dual-cascade shadow sampling (global unit 5 + texel-snapped local unit 7) & exact F3 brushwork
//   - Samples ONE single shared 1024x1024 coupling_ring_struct_B_1024.png on Texture Unit 8 (no collision with unit 7!)
//   - Strict bit-exact RingOff invariance: when vRingStructWeight <= 0.0005 || uRingStructReady < 0.5 ||
//     uDiagMode != 0 || uHasEmissive >= 0.5 || length(emissive) >= 0.05, structural block does NOT execute at all!
//   - Includes uDiagMode == 7 exact mutually-exclusive audit mask (beacons, mid-seam/groove, inner bore/saddles,
//     graphite deck, ceramic deck, climber, guide rails, truss core, cladding, tether).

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
in vec4 vLocalShadowCoord;

flat in float vPartHighlight;
flat in float vFaultHighlight;
flat in float vStrokeScale;
flat in float vPartGroup;
flat in float vRingStructWeight;

out vec4 fragColor;

uniform sampler2D uBaseColor;
uniform sampler2D uMetalRough;
uniform sampler2D uNormalMap;
uniform sampler2D uEmissive;
uniform sampler2D uCheckerTex;
uniform sampler2D uShadowMap;
uniform sampler2D uLocalShadowMap;
uniform sampler2D uBrushTex;
uniform sampler2D uRingStructMap;

uniform float uHasEmissive;
uniform float uHasShadowMap;
uniform float uShadowTexelSize;
uniform float uHasLocalShadowMap;
uniform float uLocalShadowWeight;
uniform float uLocalShadowTexelSize;

uniform float uRingStructReady;
uniform float uRingStructStrength;

uniform float uNormalStrength;
uniform float uExposure;
uniform float uObjectAlpha;
uniform vec4 uBaseColorFactor;
uniform float uMetallicFactor;
uniform float uRoughnessFactor;
uniform vec3 uEmissiveFactor;
uniform int uDiagMode;        // 0=normal, 1=uv_checker, 2=swap_metal_rough, 3=normal_off, 4=uniform_clay, 5=solid_replace, 6=part_mask, 7=h4d_audit_mask

uniform float uStrokeStrength;
uniform int uF3Mode;          // 0=object_space_normal, 1=isolated_stroke_debug, 2=screen_locked_counterexample
uniform float uCloseupAutoFade; // 0.0=uniform F3 at all distances; 1.0=full close-up (<55m), gently attenuating (>90m)
uniform vec2 uViewportSize;

uniform vec3 uCamPos;
uniform vec3 uSunDir;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uPlanetShineDir;
uniform vec3 uPlanetShineColor;
uniform float uPlanetShineIntensity;
uniform vec3 uAmbientSpaceRgb;

float srgbToLinCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.04045) ? (c / 12.92) : pow((c + 0.055) / 1.055, 2.4);
}
vec3 srgbToLin(vec3 c) { return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b)); }
float linToSrgbCh(float c) {
  c = max(c, 0.0);
  return (c <= 0.0031308) ? (12.92 * c) : (1.055 * pow(c, 1.0 / 2.4) - 0.055);
}
vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }
vec3 aces(vec3 x) {
  x = max(x, vec3(0.0));
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

float sampleShadowCascade(vec4 scGlobal, vec4 scLocal, float ndl) {
  if (ndl <= 0.0) return 1.0;

  float shadGlobal = 1.0;
  if (uHasShadowMap > 0.5) {
    vec3 proj = scGlobal.xyz / max(scGlobal.w, 1e-5) * 0.5 + 0.5;
    if (proj.x >= 0.002 && proj.x <= 0.998 && proj.y >= 0.002 && proj.y <= 0.998 && proj.z <= 0.999) {
      float bias = max(0.0024, 0.0068 * (1.0 - ndl));
      vec2 texel = (uShadowTexelSize > 1e-6) ? vec2(uShadowTexelSize) : vec2(1.0 / 2048.0);
      float lit = 0.0;
      for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
          float d = texture(uShadowMap, proj.xy + vec2(float(dx), float(dy)) * texel).r;
          lit += (proj.z - bias <= d) ? 1.0 : 0.0;
        }
      }
      shadGlobal = lit / 9.0;
    }
  }

  float localW = clamp(uLocalShadowWeight, 0.0, 1.0);
  if (uHasLocalShadowMap > 0.5 && localW > 0.001) {
    vec3 lp = scLocal.xyz / max(scLocal.w, 1e-5) * 0.5 + 0.5;
    if (lp.x > 0.01 && lp.x < 0.99 && lp.y > 0.01 && lp.y < 0.99 && lp.z > 0.01 && lp.z < 0.99) {
      float lBias = max(0.0014, 0.0038 * (1.0 - ndl));
      vec2 lTexel = (uLocalShadowTexelSize > 1e-6) ? vec2(uLocalShadowTexelSize) : vec2(1.0 / 2048.0);
      float lLit = 0.0;
      for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
          float d = texture(uLocalShadowMap, lp.xy + vec2(float(dx), float(dy)) * lTexel).r;
          lLit += (lp.z - lBias <= d) ? 1.0 : 0.0;
        }
      }
      float shadLocal = lLit / 9.0;
      float edgeW = smoothstep(0.01, 0.16, min(min(lp.x, 1.0 - lp.x), min(lp.y, 1.0 - lp.y)))
                  * smoothstep(0.01, 0.12, min(lp.z, 1.0 - lp.z));
      return mix(shadGlobal, shadLocal, edgeW * localW);
    }
  }

  return shadGlobal;
}

vec3 strokeTangentGrad(vec3 N, vec3 dp1, vec3 dp2, vec2 uv, vec2 ridge) {
  vec2 duv1 = dFdx(uv);
  vec2 duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, N);
  vec3 dp1perp = cross(N, dp1);
  vec3 T = dp2perp * duv1.x + dp1perp * duv2.x;
  vec3 B = dp2perp * duv1.y + dp1perp * duv2.y;
  float t2 = dot(T, T);
  float b2 = dot(B, B);
  vec3 Tn = (t2 > 1e-10) ? (T * inversesqrt(t2)) : vec3(0.0);
  vec3 Bn = (b2 > 1e-10) ? (B * inversesqrt(b2)) : vec3(0.0);
  return Tn * ridge.x + Bn * ridge.y;
}

vec3 evalPainterlySpec(vec3 N, vec3 V, vec3 L, float ndlRaw, float effRough, float specGain, vec3 specColor) {
  float specGate = smoothstep(0.03, 0.24, ndlRaw);
  if (specGate <= 0.0001) return vec3(0.0);
  vec3 vl = V + L;
  vec3 H = (dot(vl, vl) > 1e-8) ? normalize(vl) : N;
  float ndh = max(dot(N, H), 0.0);
  float ndv = max(dot(N, V), 0.001);
  float vdh = max(dot(V, H), 0.0);
  float a = effRough * effRough;
  float a2 = a * a;
  float denom = ndh * ndh * (a2 - 1.0) + 1.0;
  float D = a2 / max(3.14159265 * denom * denom, 1e-4);
  float G = 1.0 / max(4.0 * max(ndlRaw, 0.14) * max(ndv, 0.18), 0.28);
  float omv = clamp(1.0 - vdh, 0.0, 1.0);
  float omv2 = omv * omv;
  float fresnelTerm = omv2 * omv2 * omv;
  vec3 fMax = clamp(specColor * 1.9 + vec3(0.14), 0.0, 0.72);
  vec3 F = specColor + (fMax - specColor) * (fresnelTerm * 0.36);
  float lobe = min(D * G, 2.8);
  return F * (lobe * specGain * specGate * max(ndlRaw, 0.0));
}

// Exact shared 8-band local object-space parameterization for coupling_ring.glb
// Matches H4c f3_h4c_ring.frag.glsl & bake_coupling_ring_h4c.py verbatim; independent of world Y, instance count, and camera!
vec2 evalRingStructUv(vec3 p, vec3 no) {
  float ax = abs(p.x);
  float az = abs(p.z);
  float octApo = max(max(ax, az), (ax + az) * 0.7071067811865476);
  bool isSaddle = (ax >= 4.70) && (ax <= 6.26) && (az <= 1.07) && (abs(p.y) <= 2.60);

  if (isSaddle) {
    float halfBase = (p.x >= 0.0) ? 0.0 : 0.5;
    float tx = clamp((ax - 4.74) / (6.26 - 4.74), 0.0, 1.0);
    float ty = clamp((p.y + 2.58) / 5.16, 0.0, 1.0);
    float tz = clamp((p.z + 1.07) / 2.14, 0.0, 1.0);
    vec3 an = abs(no);
    float sub = 3.0;
    float ul = tz;
    float vl = ty;
    if (an.y >= an.x && an.y >= an.z) {
      sub = 0.0;
      ul = tx;
      vl = (no.y >= 0.0) ? (0.04 + 0.42 * tz) : (0.54 + 0.42 * tz);
    } else if (an.z >= an.x) {
      sub = (no.z >= 0.0) ? 1.0 : 2.0;
      ul = tx;
      vl = ty;
    }
    float u = halfBase + (sub + 0.08 + 0.84 * ul) * 0.125;
    float vInStrip = (10.5 / 128.0) + (1.0 - 21.0 / 128.0) * clamp(vl, 0.0, 1.0);
    return vec2(u, (7.0 + vInStrip) * 0.125);
  }

  float band = 3.0;
  if (octApo < 6.56 && abs(p.y) < 2.96) {
    band = 2.0;
  } else if (no.y >= 0.42) {
    band = (p.y > 0.60) ? 0.0 : 4.0;
  } else if (no.y <= -0.42) {
    band = (p.y < -0.60) ? 1.0 : 5.0;
  } else if (octApo < 9.0) {
    band = 2.0;
  } else {
    float rXz = max(length(p.xz), 1e-6);
    float radDot = dot(no.xz, p.xz) / rXz;
    band = (radDot >= 0.15) ? 3.0 : 6.0;
  }

  float u = fract(atan(p.z, p.x) / 6.28318530718 + 0.5);
  float vl = 0.5;
  if (band < 1.5) {
    vl = clamp((octApo - 6.15) / (12.45 - 6.15), 0.0, 1.0);
  } else if (band > 3.5 && band < 5.5) {
    vl = clamp((octApo - 11.90) / (12.45 - 11.90), 0.0, 1.0);
  } else {
    vl = clamp((p.y + 3.45) / 6.90, 0.0, 1.0);
  }
  float vInStrip = (10.5 / 128.0) + (1.0 - 21.0 / 128.0) * vl;
  return vec2(u, (band + vInStrip) * 0.125);
}

void main() {
  if (uObjectAlpha <= 0.002) discard;

  if (uDiagMode == 6) {
    fragColor = (vPartHighlight > 0.5) ? vec4(1.0, 0.0, 1.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }

  // DiagMode 7: H4d Exact Mutually-Exclusive Audit Mask
  if (uDiagMode == 7) {
    int pg = int(vPartGroup + 0.5);
    if (pg == 3) {
      if (uHasEmissive > 0.5) {
        fragColor = vec4(255.0 / 255.0, 20.0 / 255.0, 220.0 / 255.0, 1.0);
        return;
      }
      float ax = abs(vObjPos.x);
      float az = abs(vObjPos.z);
      float octApo = max(max(ax, az), (ax + az) * 0.7071067811865476);
      bool isSaddle = (ax >= 4.70) && (ax <= 6.26) && (az <= 1.07) && (abs(vObjPos.y) <= 2.60);
      float mDiag = clamp(texture(uMetalRough, vUv).b * uMetallicFactor, 0.0, 1.0);
      if ((!isSaddle && abs(vObjPos.y) <= 0.62 && octApo >= 11.4) || (octApo < 6.56 && abs(vObjPos.y) <= 0.72)) {
        fragColor = vec4(20.0 / 255.0, 245.0 / 255.0, 90.0 / 255.0, 1.0);
      } else if (octApo < 6.56 || isSaddle) {
        fragColor = vec4(20.0 / 255.0, 160.0 / 255.0, 255.0 / 255.0, 1.0);
      } else if (mDiag > 0.45) {
        fragColor = vec4(140.0 / 255.0, 240.0 / 255.0, 40.0 / 255.0, 1.0);
      } else {
        fragColor = vec4(20.0 / 255.0, 235.0 / 255.0, 245.0 / 255.0, 1.0);
      }
      return;
    }
    if (pg >= 4 && pg <= 6) {
      fragColor = vec4(255.0 / 255.0, 170.0 / 255.0, 20.0 / 255.0, 1.0);
      return;
    }
    if (pg == 1) {
      if (abs(vObjPos.x) >= 3.79 && abs(vObjPos.x) <= 4.76 && abs(vObjPos.z) <= 0.86) {
        fragColor = vec4(255.0 / 255.0, 70.0 / 255.0, 70.0 / 255.0, 1.0);
      } else {
        fragColor = vec4(130.0 / 255.0, 100.0 / 255.0, 255.0 / 255.0, 1.0);
      }
      return;
    }
    if (pg == 2) {
      fragColor = vec4(195.0 / 255.0, 205.0 / 255.0, 220.0 / 255.0, 1.0);
      return;
    }
    fragColor = vec4(55.0 / 255.0, 65.0 / 255.0, 80.0 / 255.0, 1.0);
    return;
  }

  vec3 dp1 = dFdx(vWorldPos);
  vec3 dp2 = dFdy(vWorldPos);

  vec3 Ng = normalize(vWorldNorm);
  if (!gl_FrontFacing) Ng = -Ng;

  float effNormalStr = (uDiagMode == 3 || uDiagMode == 4) ? 0.0 : uNormalStrength;
  vec3 baseN = Ng;
  if (effNormalStr > 0.001) {
    vec3 T = vWorldTan - Ng * dot(Ng, vWorldTan);
    float tl = length(T);
    if (tl > 1e-5) {
      T /= tl;
      vec3 B = cross(Ng, T) * (abs(vTanSign) > 0.5 ? sign(vTanSign) : 1.0);
      vec3 mapN = texture(uNormalMap, vUv).xyz * 2.0 - 1.0;
      mapN.xy *= effNormalStr;
      mapN.z = max(mapN.z, 0.08);
      baseN = normalize(T * mapN.x + B * mapN.y + Ng * mapN.z);
    }
  }

  // Smooth close-up distance modulation (uCloseupAutoFade: 0=uniform all distances; 1=full <55m, gently fading >90m)
  float camDist = length(uCamPos - vWorldPos);
  float autoDistCurve = mix(0.22, 1.0, 1.0 - smoothstep(55.0, 90.0, camDist))
                      * mix(1.0, 0.55, smoothstep(90.0, 220.0, camDist));
  float distFade = mix(1.0, autoDistCurve, clamp(uCloseupAutoFade, 0.0, 1.0));

  // F3 Object-Space Triplanar Impasto Brushstroke Sampling (anchored strictly in local object coordinates)
  vec4 brush;
  float mipFade;
  vec3 worldRidge = vec3(0.0);

  if (uF3Mode == 2) {
    // Deliberate screen-locked counterexample (causes shower-door swimming during climber motion / camera orbit)
    vec2 vpNorm = max(uViewportSize, vec2(1.0)) / vec2(1280.0, 720.0);
    vec2 uvScr = gl_FragCoord.xy / (vec2(96.0, 56.0) * vpNorm);
    brush = texture(uBrushTex, uvScr);
    mipFade = 1.0;
    distFade = 1.0;
    worldRidge = strokeTangentGrad(baseN, dp1, dp2, uvScr, (brush.gb - 0.5) * 2.0);
  } else {
    float onLen = length(vObjNorm);
    vec3 No = (onLen > 1e-6) ? (vObjNorm / onLen) : vec3(0.0, 1.0, 0.0);
    vec3 w = pow(abs(No) + vec3(1e-4), vec3(4.0));
    w /= (w.x + w.y + w.z);

    float sc = vStrokeScale;
    vec2 uvZ = vec2(vObjPos.x, vObjPos.y) * sc;
    vec2 uvX = vec2(vObjPos.z, vObjPos.y) * sc;
    vec2 uvY = vec2(vObjPos.z, vObjPos.x) * sc;

    float fw = length(fwidth(uvX)) * w.x + length(fwidth(uvY)) * w.y + length(fwidth(uvZ)) * w.z;
    mipFade = 1.0 - smoothstep(0.14, 0.44, fw);

    vec4 bZ = texture(uBrushTex, uvZ);
    vec4 bX = texture(uBrushTex, uvX);
    vec4 bY = texture(uBrushTex, uvY);
    brush = bX * w.x + bY * w.y + bZ * w.z;
    worldRidge = strokeTangentGrad(baseN, dp1, dp2, uvX, (bX.gb - 0.5) * 2.0) * w.x
               + strokeTangentGrad(baseN, dp1, dp2, uvY, (bY.gb - 0.5) * 2.0) * w.y
               + strokeTangentGrad(baseN, dp1, dp2, uvZ, (bZ.gb - 0.5) * 2.0) * w.z;
  }

  if (uF3Mode == 1) {
    float dbgGain = 1.75 * mipFade * distFade * uStrokeStrength;
    float sR = clamp(0.5 + (brush.r - 0.5) * dbgGain, 0.0, 1.0);
    float sG = clamp(0.5 + (brush.g - 0.5) * dbgGain, 0.0, 1.0);
    float sB = clamp(0.5 + (brush.a - 0.5) * dbgGain, 0.0, 1.0);
    fragColor = vec4(vec3(sR, sG, sB) * uObjectAlpha, uObjectAlpha);
    return;
  }

  vec3 albedo;
  float ao = 1.0;
  float rough = 0.68;
  float metal = 0.08;
  vec3 emissive = vec3(0.0);

  if (uDiagMode == 4) {
    albedo = vec3(0.50, 0.48, 0.45);
    rough = 0.72;
    metal = 0.04;
  } else if (uDiagMode == 5 && vPartHighlight > 0.5) {
    albedo = vec3(0.82, 0.07, 0.07);
    rough = 0.55;
    metal = 0.05;
    emissive = vec3(0.18, 0.02, 0.02);
  } else {
    vec3 rawBc = (uDiagMode == 1) ? texture(uCheckerTex, vUv).rgb : texture(uBaseColor, vUv).rgb;
    vec3 bcMul = (uDiagMode == 1) ? vec3(1.0) : (uBaseColorFactor.rgb * vCol.rgb);
    albedo = srgbToLin(rawBc) * bcMul;
    vec3 mr = texture(uMetalRough, vUv).rgb;
    ao = clamp(mr.r, 0.22, 1.0);
    rough = clamp(mr.g * uRoughnessFactor, 0.14, 0.96);
    metal = clamp(mr.b * uMetallicFactor, 0.0, 1.0);
    if (uDiagMode == 2) {
      float tmp = metal;
      metal = clamp(rough, 0.0, 1.0);
      rough = clamp(tmp, 0.14, 0.96);
    }
    if (uHasEmissive > 0.5 && uDiagMode != 1) {
      emissive = srgbToLin(texture(uEmissive, vUv).rgb) * uEmissiveFactor * 1.35;
    }
  }

  // Material masks computed from base PBR albedo (strokes never flip material class)
  float maxC = max(albedo.r, max(albedo.g, albedo.b));
  float minC = min(albedo.r, min(albedo.g, albedo.b));
  float chroma = (maxC - minC) / max(maxC, 1e-4);
  float ochreMask = clamp(smoothstep(0.42, 0.72, chroma) * smoothstep(0.18, 0.42, albedo.r) * (1.0 - smoothstep(0.14, 0.30, albedo.b)), 0.0, 1.0);
  float graphiteMask = clamp(smoothstep(0.36, 0.70, metal) * (1.0 - ochreMask * 0.92), 0.0, 1.0);
  float ceramicMask = clamp(1.0 - graphiteMask - ochreMask, 0.0, 1.0);

  // Selective F3 strength: rich impasto on ceramic & ochre; restrained on graphite; 0 on emissives/clay/solid/checker
  float selectiveF3 = (uDiagMode == 1 || uDiagMode == 4 || (uDiagMode == 5 && vPartHighlight > 0.5))
    ? 0.0
    : (ceramicMask * 1.00 + ochreMask * 0.92 + graphiteMask * 0.45) * (1.0 - step(0.15, length(emissive)));
  float effStroke = uStrokeStrength * mipFade * distFade * selectiveF3;

  // Impasto micro-normal relief along world-space stroke ridge gradient
  vec3 N = normalize(baseN - worldRidge * (0.24 * effStroke));

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  // Exact F1 Linear-Space Broad 3-Plane Painterly Value Grouping (100% parity with f1_elevator_h4d_ring.frag.glsl)
  float ndlRaw = dot(N, L);
  float shad = sampleShadowCascade(vShadowCoord, vLocalShadowCoord, max(ndlRaw, 0.0));
  float ndlEff = mix(min(ndlRaw, -0.08), ndlRaw, shad);
  float tMid = smoothstep(-0.08, 0.34, ndlEff);
  float tHigh = smoothstep(0.48, 0.88, ndlEff);
  float groupedDiff = mix(0.0, 0.50, tMid) + 0.38 * tHigh;
  float contLambert = max(ndlRaw, 0.0) * shad * 0.88;
  float diffPlane = mix(contLambert, groupedDiff, 0.78);

  // F3 linear-space pigment & impasto value brushstroke modulation (converges identically to 1.0 as effStroke -> 0)
  float strokeVal = (brush.r - 0.5) * 2.0;
  float pigMod = 1.0 + strokeVal * 0.28 * effStroke * mix(0.80, 1.18, tMid);
  vec3 pigTint = vec3(1.0) + (brush.a - 0.5) * vec3(0.11, 0.03, -0.09) * effStroke;
  vec3 paintedAlbedo = max(albedo * pigMod * pigTint, vec3(0.0));

  float crevice = clamp(1.0 - ao, 0.0, 0.78);
  vec3 umberGlaze = mix(vec3(1.0), vec3(0.38, 0.31, 0.24), crevice * 1.20);

  vec3 pDir = normalize(uPlanetShineDir);
  float planetBounce = clamp(dot(N, pDir) * 0.5 + 0.5, 0.0, 1.0);
  float shadowMask = 1.0 - tMid;
  vec3 oppSunDir = normalize(vec3(-L.x, -L.y * 0.35 + 0.42, -L.z));
  float shadowRelief = mix(0.74, 1.24, 0.5 + 0.5 * clamp(dot(N, oppSunDir), -1.0, 1.0));
  vec3 shadowTint = mix(vec3(1.0), vec3(0.74, 0.86, 1.08), shadowMask * 0.64);
  vec3 litGlaze = mix(vec3(1.0), vec3(1.06, 1.01, 0.91), tMid * 0.56);
  float termTurn = exp(-pow((ndlEff - 0.07) * 4.6, 2.0)) * (ceramicMask + ochreMask * 0.5);
  vec3 termWarmth = mix(vec3(1.0), vec3(1.06, 0.94, 0.80), termTurn * 0.54);

  float effRough = ceramicMask * clamp(max(rough, 0.78), 0.78, 0.96)
                 + graphiteMask * clamp(rough * 0.86, 0.34, 0.60)
                 + ochreMask * clamp(rough * 0.78, 0.30, 0.54);
  float specGain = ceramicMask * 0.055 + graphiteMask * 0.52 + ochreMask * 0.62;
  vec3 specColor = ceramicMask * vec3(0.030)
                 + graphiteMask * mix(vec3(0.16, 0.20, 0.25), paintedAlbedo * 1.42, 0.56)
                 + ochreMask * mix(paintedAlbedo * 1.15, vec3(1.0, 0.82, 0.46), 0.42);
  vec3 sunSpec = evalPainterlySpec(N, V, L, ndlRaw, effRough, specGain, specColor) * shad;

  float cavityAo = ao * mix(1.0, ao, graphiteMask * 0.65);
  vec3 ambLight = (uAmbientSpaceRgb * 1.32 + uPlanetShineColor * (planetBounce * uPlanetShineIntensity * 0.56)) * cavityAo;
  vec3 planetFill = paintedAlbedo * (1.0 - metal * 0.42) * uPlanetShineColor * (pow(planetBounce, 1.15) * uPlanetShineIntensity * 0.34 * shadowMask * cavityAo);
  vec3 metalShadowFill = uPlanetShineColor * vec3(0.14, 0.16, 0.20) * graphiteMask * (0.16 + 0.58 * planetBounce) * uPlanetShineIntensity * shadowMask * (ao * ao);
  vec3 bevelAmbientLift = vec3(0.0);

  // =========================================================================
  // H4d Per-Ring Gated Coupling-Ring Local Structural Layer (H4c Tier B ONLY)
  // Strict bit-exact RingOff invariance: ZERO execution when disabled or inactive!
  // =========================================================================
  if (vRingStructWeight > 0.0005 && uRingStructReady > 0.5 && uDiagMode == 0 && uHasEmissive < 0.5 && length(emissive) < 0.05) {
    float bs = clamp(uRingStructStrength * vRingStructWeight, 0.0, 1.5);
    if (bs > 0.0005) {
      float onLen = length(vObjNorm);
      vec3 No = (onLen > 1e-6) ? (vObjNorm / onLen) : vec3(0.0, 1.0, 0.0);
      vec2 ringUv = evalRingStructUv(vObjPos, No);
      float worldFp = max(length(dp1), length(dp2));
      float ringLod = clamp(log2(max(worldFp / 0.085, 1.0)), 0.0, 2.2);
      vec4 rStruct = textureLod(uRingStructMap, ringUv, ringLod);

      if (rStruct.a > 0.05) {
        float bakedAO = clamp(rStruct.r, 0.0, 1.0);
        float bakedBevel = clamp(rStruct.g, 0.0, 1.0);
        float bakedCrease = clamp(rStruct.b, 0.0, 1.0);

        // 1) Local geometric AO prioritizes AMBIENT / INDIRECT lighting first
        float aoFloor = mix(0.36, 0.42, ceramicMask);
        float aoCurve = mix(aoFloor, 1.0, pow(bakedAO, 1.25));
        float aoInd = mix(1.0, aoCurve, clamp(bs, 0.0, 1.0));
        ambLight *= aoInd;
        planetFill *= mix(1.0, aoCurve * 0.90 + 0.10, clamp(bs, 0.0, 1.0));
        metalShadowFill *= mix(1.0, aoCurve * 0.86 + 0.14, clamp(bs, 0.0, 1.0));

        // 2) Concave groove / armor-step / mid-bore recess crease (neutral achromatic, gated by live shad)
        float grooveW = clamp(bakedCrease * bs, 0.0, 1.0);
        float grooveInd = mix(1.0, mix(0.42, 0.48, ceramicMask), grooveW);
        ambLight *= grooveInd;
        planetFill *= grooveInd;
        metalShadowFill *= grooveInd;
        float directGrooveMul = mix(1.0, mix(0.64, 0.66, ceramicMask), grooveW * mix(0.12, 1.0, shad));
        diffPlane *= directGrooveMul;

        // 3) Convex bevel / chamfer edge turn (live sun & view reactive — zero baked specular!)
        float bevelW = clamp(bakedBevel * bs, 0.0, 1.0);
        float liveBevelLit = smoothstep(-0.12, 0.60, ndlEff);
        float liveGrazing = pow(1.0 - max(dot(N, V), 0.0), 1.9);
        float curRough = clamp(effRough - bevelW * (0.12 * ceramicMask + 0.15 * graphiteMask), 0.18, 0.96);
        float curSpecGain = specGain + bevelW * (0.14 * ceramicMask + 0.34 * graphiteMask);
        sunSpec = evalPainterlySpec(N, V, L, ndlRaw, curRough, curSpecGain, specColor) * shad;
        float bevelTone = 1.0 + bevelW * (0.24 * liveBevelLit + 0.12 * liveGrazing * (0.35 + 0.65 * liveBevelLit));
        litGlaze *= vec3(bevelTone);
        vec3 edgeCatchCol = mix(uPlanetShineColor * vec3(0.28, 0.34, 0.42), paintedAlbedo * 0.16, ceramicMask);
        bevelAmbientLift = edgeCatchCol * (bevelW * (0.38 + 0.62 * liveGrazing) * (0.50 + 0.50 * planetBounce) * mix(0.55, 1.0, aoInd));
      }
    }
  }

  vec3 col = paintedAlbedo * umberGlaze * (1.0 - metal * 0.54) * ambLight * mix(1.0, shadowRelief, shadowMask) * shadowTint
           + planetFill
           + metalShadowFill
           + bevelAmbientLift
           + (paintedAlbedo * umberGlaze * (1.0 - metal * 0.72) * diffPlane * litGlaze * termWarmth + sunSpec) * uSunColor * uSunIntensity
           + emissive;

  vec3 srgb = linToSrgb(aces(col * uExposure));
  fragColor = vec4(srgb * uObjectAlpha, uObjectAlpha);
}
