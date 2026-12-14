/**
 * Starfire 04 H2B: WebGL2 Real-PBR Probe & Assembly Viewer
 *
 * Uses exact H1 station_spec.json cameras (A/B, vfov=37.8 deg), world-space sun
 * presets (sun_default / sun_relight_stress), shuttle docking keyframes, and
 * spherical homeworld background, plus dedicated close-up / front / rear /
 * axial-cutaway views and all PBR read/write diagnostic probes.
 */

(function () {
  'use strict';

  const DEG2RAD = Math.PI / 180.0;

  // =========================================================================
  // Minimal Right-Handed 3D Matrix Math (matches H1 js/station_math.js)
  // =========================================================================
  function vec3Sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function vec3Cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  }
  function vec3Dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vec3Norm(a) {
    const l = Math.hypot(a[0], a[1], a[2]) || 1.0;
    return [a[0] / l, a[1] / l, a[2] / l];
  }

  function mat4Perspective(vfovDeg, aspect, near, far) {
    const f = 1.0 / Math.tan((vfovDeg * DEG2RAD) * 0.5);
    const nf = 1.0 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0,
    ]);
  }

  function mat4LookAt(eye, target, up) {
    const z = vec3Norm(vec3Sub(eye, target)); // camera backward (+Z in view)
    const x = vec3Norm(vec3Cross(up, z));
    const y = vec3Cross(z, x);
    return {
      view: new Float32Array([
        x[0], y[0], z[0], 0,
        x[1], y[1], z[1], 0,
        x[2], y[2], z[2], 0,
        -vec3Dot(x, eye), -vec3Dot(y, eye), -vec3Dot(z, eye), 1,
      ]),
      right: x,
      up: y,
      fwd: [-z[0], -z[1], -z[2]],
    };
  }

  function mat4FromEulerYXZ(pos, yawDeg, pitchDeg, rollDeg) {
    const cy = Math.cos(yawDeg * DEG2RAD), sy = Math.sin(yawDeg * DEG2RAD);
    const cx = Math.cos(pitchDeg * DEG2RAD), sx = Math.sin(pitchDeg * DEG2RAD);
    const cz = Math.cos(rollDeg * DEG2RAD), sz = Math.sin(rollDeg * DEG2RAD);
    // R = Ry * Rx * Rz (matches H1 station_math.js)
    const m00 = cy * cz + sy * sx * sz;
    const m01 = -cy * sz + sy * sx * cz;
    const m02 = sy * cx;
    const m10 = cx * sz;
    const m11 = cx * cz;
    const m12 = -sx;
    const m20 = -sy * cz + cy * sx * sz;
    const m21 = sy * sz + cy * sx * cz;
    const m22 = cy * cx;
    return new Float32Array([
      m00, m10, m20, 0,
      m01, m11, m21, 0,
      m02, m12, m22, 0,
      pos[0], pos[1], pos[2], 1,
    ]);
  }

  function mat4RotZ(rad) {
    const c = Math.cos(rad), s = Math.sin(rad);
    return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  function mat4Mul(a, b) {
    return window.H2BGlbPbrLoader.mat4Mul(a, b);
  }

  // =========================================================================
  // Shaders (WebGL2 / GLSL ES 3.00)
  // =========================================================================
  const QUAD_VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  const vec2 pos[4] = vec2[4](vec2(-1.0,-1.0), vec2(1.0,-1.0), vec2(-1.0,1.0), vec2(1.0,1.0));
  vec2 p = pos[gl_VertexID];
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

  // Exact H1 spherical planet + deep space ray-sphere backdrop (plus studio backdrop modes)
  const PLANET_BG_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uPlanetAlbedo;
uniform float uHasPlanetTex;
uniform int uBgMode; // 0 = H1 spherical planet + space, 1 = studio neutral dark, 2 = studio pure white
uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec3 uPlanetCenter;
uniform float uPlanetRadius;
uniform float uRotY;
uniform float uTilt;
uniform vec3 uSunDirWorld;
uniform vec3 uAtmoHaloRgb;
uniform vec3 uRimRgb;

float hash31(vec3 p) {
  p = fract(p * vec3(443.897, 441.423, 437.195));
  p += dot(p, p.yzx + 19.19);
  return fract((p.x + p.y) * p.z);
}

vec3 invTiltAndRot(vec3 v, float tilt, float rotY) {
  float ct = cos(tilt), st = sin(tilt);
  vec3 t = vec3(v.x, v.y * ct + v.z * st, -v.y * st + v.z * ct);
  float cr = cos(rotY), sr = sin(rotY);
  return vec3(t.x * cr - t.z * sr, t.y, t.x * sr + t.z * cr);
}

vec3 evalStars(vec3 dir, float starZone) {
  float bandAxis = dot(dir, normalize(vec3(-0.32, 0.85, 0.24)));
  float band = exp(-pow((bandAxis + 0.08) * 3.8, 2.0));
  vec3 col = mix(vec3(0.010, 0.017, 0.038), vec3(0.022, 0.036, 0.072), band * 0.65);
  if (starZone <= 0.001) return col;
  vec3 ad = abs(dir);
  vec2 fuv;
  float fid;
  if (ad.x >= ad.y && ad.x >= ad.z) { fuv = dir.yz / max(ad.x, 1e-4); fid = dir.x > 0.0 ? 1.0 : 2.0; }
  else if (ad.y >= ad.x && ad.y >= ad.z) { fuv = dir.xz / max(ad.y, 1e-4); fid = dir.y > 0.0 ? 3.0 : 4.0; }
  else { fuv = dir.xy / max(ad.z, 1e-4); fid = dir.z > 0.0 ? 5.0 : 6.0; }
  vec2 cpx = (fuv * 0.5 + 0.5) * 1440.0;
  vec2 cell = floor(cpx / 22.0);
  vec2 loc = fract(cpx / 22.0) * 22.0;
  float h = hash31(vec3(cell, fid * 7.3 + 3.1));
  if (h > 0.54) {
    vec2 sp = vec2(3.0 + fract(h * 37.3) * 16.0, 3.0 + fract(h * 91.7) * 16.0);
    float d = length(loc - sp);
    float px = 1.0 - smoothstep(0.35, 1.15, d);
    float mag = smoothstep(0.54, 0.98, h);
    vec3 sc = mix(vec3(0.76, 0.88, 1.0), vec3(1.0, 0.93, 0.78), fract(h * 17.9));
    col += sc * px * mag * 0.75 * starZone;
  }
  return col;
}

void main() {
  if (uBgMode == 2) {
    fragColor = vec4(0.95, 0.955, 0.96, 1.0);
    return;
  }
  if (uBgMode == 1) {
    float g = mix(0.10, 0.16, vUv.y);
    fragColor = vec4(g * 0.95, g * 1.0, g * 1.12, 1.0);
    return;
  }

  vec3 sunDir = normalize(uSunDirWorld);
  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rayDir = normalize(uCamFwd + uCamRight * (ndc.x * uAspect * uTanHalfFov) + uCamUp * (ndc.y * uTanHalfFov));

  vec3 oc = uCamPos - uPlanetCenter;
  float R = uPlanetRadius;
  float b = dot(oc, rayDir);
  float c = dot(oc, oc) - R * R;
  float disc = b * b - c;

  float tClosest = max(0.0, -b);
  vec3 closestOffset = oc + rayDir * tClosest;
  float closestDist = length(closestOffset);
  float starZone = smoothstep(R * 1.10, R * 1.22, closestDist);
  vec3 spaceCol = evalStars(rayDir, starZone);

  if (disc < 0.0) {
    float distOut = max(0.0, (closestDist - R) / R);
    vec3 limbDir = normalize(closestOffset);
    float sunSide = clamp(dot(limbDir, sunDir) * 0.68 + 0.42, 0.10, 1.0);
    float halo = exp(-distOut * 13.5) * 0.80 + exp(-distOut * 5.0) * 0.16;
    fragColor = vec4(clamp(spaceCol + uAtmoHaloRgb * halo * sunSide, 0.0, 1.0), 1.0);
    return;
  }

  float tHit = -b - sqrt(disc);
  if (tHit <= 0.0) {
    fragColor = vec4(spaceCol, 1.0);
    return;
  }

  vec3 hitPos = uCamPos + rayDir * tHit;
  vec3 n = normalize(hitPos - uPlanetCenter);
  vec3 viewDir = -rayDir;
  vec3 sn = normalize(invTiltAndRot(n, uTilt, uRotY));
  float lon = atan(sn.x, sn.z);
  float lat = asin(clamp(sn.y, -1.0, 1.0));
  vec2 eqUv = vec2(fract(lon / 6.2831853 + 0.5), clamp(0.5 - lat / 3.14159265, 0.002, 0.998));

  vec3 albedo = uHasPlanetTex > 0.5
    ? texture(uPlanetAlbedo, eqUv).rgb
    : mix(vec3(0.08, 0.22, 0.42), vec3(0.28, 0.42, 0.34), smoothstep(-0.2, 0.3, sin(lon * 3.0) * cos(lat * 2.5)));

  float ndl = dot(n, sunDir);
  float day = smoothstep(-0.14, 0.18, ndl);
  float ndv = max(0.0, dot(n, viewDir));
  float fresnel = pow(1.0 - ndv, 3.2);
  vec3 dayCol = albedo * (0.20 + 0.92 * max(0.0, ndl));
  vec3 nightCol = albedo * vec3(0.05, 0.08, 0.14);
  vec3 col = mix(nightCol, dayCol, day);
  col += uRimRgb * fresnel * (0.24 + 0.65 * day);
  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

  const MESH_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec4 aTangent;
layout(location = 3) in vec2 aUv0;
layout(location = 4) in vec4 aColor0;

uniform mat4 uModel;
uniform mat4 uViewProj;

out vec3 vWorldPos;
out vec3 vWorldNormal;
out vec4 vWorldTangent;
out vec2 vUv0;
out vec4 vColor0;

void main() {
  vec4 wp = uModel * vec4(aPos, 1.0);
  vWorldPos = wp.xyz;
  mat3 nMat = mat3(uModel);
  vWorldNormal = normalize(nMat * aNormal);
  vWorldTangent = vec4(normalize(nMat * aTangent.xyz), aTangent.w);
  vUv0 = aUv0;
  vColor0 = aColor0;
  gl_Position = uViewProj * wp;
}
`;

  const MESH_FRAG = `#version 300 es
precision highp float;

in vec3 vWorldPos;
in vec3 vWorldNormal;
in vec4 vWorldTangent;
in vec2 vUv0;
in vec4 vColor0;

out vec4 fragColor;

// Real glTF PBR textures (baseColor & emissive uploaded as SRGB8_ALPHA8 -> already linear!)
// metallicRoughness & normal uploaded as RGBA8 -> linear!
uniform sampler2D uBaseColorTex;
uniform sampler2D uMRTex;
uniform sampler2D uNormalTex;
uniform sampler2D uEmissiveTex;

uniform vec4 uBaseColorFactor;
uniform float uMetallicFactor;
uniform float uRoughnessFactor;
uniform float uNormalScale;
uniform vec3 uEmissiveFactor;

uniform float uHasBaseColorTex;
uniform float uHasMRTex;
uniform float uHasNormalTex;
uniform float uHasEmissiveTex;
uniform float uHasTangent;

// Mode flags:
// 0 = pbr_npr (Full real PBR textures -> linear painterly NPR lighting)
// 1 = probe_checkerboard (UV0 checkerboard override)
// 2 = probe_mr_swap (Swap G=roughness and B=metallic from metallicRoughnessTexture)
// 3 = probe_normal_off (Disable tangent-space normal map)
// 4 = probe_h1_legacy (Legacy H1 COLOR_0.a tag path, ignores all PBR textures & UV0)
// 5 = neutral_clay (Uniform matte bone-gray clay to isolate 3D silhouette/shape)
uniform int uRenderMode;
uniform int uForceH1Legacy; // 1 for H1 vertex-colored meshes (shuttle, local core, habitat ring)

uniform vec3 uCamPos;
uniform vec3 uSunDirWorld;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uPlanetBounceDir;
uniform vec3 uPlanetBounceColor;
uniform vec3 uAmbientSpace;
uniform float uCutawayX; // > 0.5 discards worldPos.x < 0.0

const float PI = 3.14159265;

vec3 srgbToLinear(vec3 c) {
  return pow(max(c, vec3(0.0)), vec3(2.2));
}

vec3 acesFilm(vec3 x) {
  const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

mat3 cotangentFrame(vec3 N, vec3 p, vec2 uv) {
  vec3 dp1 = dFdx(p);
  vec3 dp2 = dFdy(p);
  vec2 duv1 = dFdx(uv);
  vec2 duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, N);
  vec3 dp1perp = cross(N, dp1);
  vec3 T = dp2perp * duv1.x + dp1perp * duv2.x;
  vec3 B = dp2perp * duv1.y + dp1perp * duv2.y;
  float invmax = inversesqrt(max(dot(T, T), dot(B, B)) + 1e-10);
  return mat3(T * invmax, B * invmax, N);
}

void main() {
  if (uCutawayX > 0.5 && vWorldPos.x < 0.0) {
    discard;
  }

  vec3 Ngeom = normalize(vWorldNormal);
  bool isBackface = !gl_FrontFacing;
  if (isBackface) Ngeom = -Ngeom;

  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDirWorld);
  vec3 H = normalize(V + L);

  vec3 baseColorLin = vec3(0.72);
  float roughness = 0.58;
  float metallic = 0.10;
  vec3 emissiveLin = vec3(0.0);
  vec3 N = Ngeom;

  int effMode = (uForceH1Legacy == 1 && uRenderMode != 5) ? 4 : uRenderMode;

  if (effMode == 5) {
    // Neutral uniform clay for shape-only isolation
    baseColorLin = vec3(0.46, 0.44, 0.41);
    roughness = 0.66;
    metallic = 0.04;
    emissiveLin = vec3(0.0);
  } else if (effMode == 4) {
    // H1 LEGACY READ PATH: reads COLOR_0.rgb (sRGB) + COLOR_0.a material tag, ignores PBR textures & UV0
    baseColorLin = srgbToLinear(vColor0.rgb);
    float tag = vColor0.a;
    if (tag > 0.85) {
      roughness = 0.25;
      metallic = 0.05;
      emissiveLin = baseColorLin * 1.45;
    } else if (tag > 0.48) {
      // Ochre gold maintenance
      roughness = 0.38;
      metallic = 0.52;
    } else if (tag > 0.22) {
      // Graphite metal
      roughness = 0.44;
      metallic = 0.78;
    } else {
      // Bone-white ceramic
      roughness = 0.62;
      metallic = 0.06;
    }
  } else {
    // REAL PBR READ PATH (sRGB->linear baseColor & emissive; linear MR & normal)
    vec3 bcSample = texture(uBaseColorTex, vUv0).rgb;
    baseColorLin = bcSample * uBaseColorFactor.rgb;

    if (effMode != 1) {
      vec3 mrSample = texture(uMRTex, vUv0).rgb;
      if (effMode == 2) {
        // MR-SWAP PROBE: deliberately swap G (roughness) and B (metallic) to prove MR channel path!
        roughness = clamp(mrSample.b * uRoughnessFactor, 0.04, 0.99);
        metallic = clamp(mrSample.g * uMetallicFactor, 0.0, 1.0);
      } else {
        roughness = clamp(mrSample.g * uRoughnessFactor, 0.04, 0.99);
        metallic = clamp(mrSample.b * uMetallicFactor, 0.0, 1.0);
      }

      if (uHasEmissiveTex > 0.5) {
        emissiveLin = texture(uEmissiveTex, vUv0).rgb * uEmissiveFactor;
      } else {
        emissiveLin = uEmissiveFactor;
      }

      // Tangent-space normal perturbation (disabled in mode 3 = probe_normal_off)
      if (effMode != 3 && uHasNormalTex > 0.5) {
        vec3 nMap = texture(uNormalTex, vUv0).rgb * 2.0 - 1.0;
        nMap.xy *= uNormalScale;
        nMap = normalize(nMap);
        if (uHasTangent > 0.5 && length(vWorldTangent.xyz) > 0.1) {
          vec3 T = normalize(vWorldTangent.xyz - Ngeom * dot(Ngeom, vWorldTangent.xyz));
          vec3 B = cross(Ngeom, T) * (vWorldTangent.w >= 0.0 ? 1.0 : -1.0);
          N = normalize(mat3(T, B, Ngeom) * nMap);
        } else {
          N = normalize(cotangentFrame(Ngeom, vWorldPos, vUv0) * nMap);
        }
      }
    } else {
      // Checkerboard probe: crisp unperturbed matte-ish surface so UV grid & distortion are crystal clear
      roughness = 0.55;
      metallic = 0.08;
    }
  }

  // Cutaway interior wall cross-section tint so sliced thickness stands out unmistakably
  if (uCutawayX > 0.5 && isBackface) {
    baseColorLin = mix(baseColorLin, vec3(0.09, 0.12, 0.16), 0.55);
    roughness = 0.80;
    metallic = 0.15;
  }

  // =========================================================================
  // Linear PBR + Painterly-Harmonized Orbital NPR Lighting (World-Space Sun)
  // =========================================================================
  float NdotL_raw = dot(N, L);
  float NdotL = max(NdotL_raw, 0.0);
  float NdotV = max(dot(N, V), 0.001);
  float NdotH = max(dot(N, H), 0.0);
  float VdotH = max(dot(V, H), 0.0);

  // Soft painterly terminator compression (keeps crisp sculptural planes without harsh digital plastic)
  float paintedLit = smoothstep(-0.08, 0.18, NdotL_raw) * (0.28 + 0.72 * NdotL);
  float sunRamp = mix(NdotL, paintedLit, 0.42);

  // GGX Microfacet Specular (clearly distinguishes metallic/roughness & MR-swap probe!)
  float a = max(roughness * roughness, 0.003);
  float a2 = a * a;
  float denom = NdotH * NdotH * (a2 - 1.0) + 1.0;
  float D = a2 / (PI * denom * denom + 1e-6);
  float k = (roughness + 1.0) * (roughness + 1.0) / 8.0;
  float Gv = NdotV / (NdotV * (1.0 - k) + k);
  float Gl = NdotL / (NdotL * (1.0 - k) + k);
  float G = Gv * Gl;
  vec3 F0 = mix(vec3(0.04), baseColorLin, metallic);
  vec3 F = F0 + (1.0 - F0) * pow(1.0 - VdotH, 5.0);
  vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 0.001);
  // Broad glossy highlight contribution for metallic orbital structures
  vec3 kD = (1.0 - F) * (1.0 - metallic);
  vec3 diff = kD * baseColorLin / PI;

  vec3 directSun = (diff * sunRamp * PI * 0.92 + spec * NdotL * 1.15) * uSunColor * uSunIntensity;

  // Planet-shine upward blue-slate bounce + warm/cool orbital skylight ambient
  float bounceFac = max(dot(N, normalize(uPlanetBounceDir)), 0.0) * 0.65 + 0.35;
  vec3 envSpec = F0 * mix(uAmbientSpace * 2.2, uPlanetBounceColor * 0.85, bounceFac) * (1.0 - roughness * 0.72);
  vec3 bounceDiff = kD * baseColorLin * (uPlanetBounceColor * bounceFac * 0.55 + uAmbientSpace * 1.85);

  // Subtle painter's rim light on grazing edges facing the sun hemisphere
  float rim = pow(1.0 - NdotV, 3.6) * smoothstep(-0.25, 0.6, NdotL_raw) * (0.16 + 0.30 * metallic);
  vec3 rimCol = mix(uSunColor, uPlanetBounceColor, 0.35) * rim;

  vec3 hdr = directSun + bounceDiff + envSpec + rimCol + emissiveLin;
  vec3 mapped = acesFilm(hdr * 0.92);
  vec3 srgb = pow(clamp(mapped, 0.0, 1.0), vec3(1.0 / 2.2));
  fragColor = vec4(srgb, 1.0);
}
`;

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error(`Shader compile error: ${gl.getShaderInfoLog(sh)}`);
    }
    return sh;
  }

  function createProgram(gl, vsSrc, fsSrc) {
    const prog = gl.createProgram();
    gl.attachShader(prog, compileShader(gl, gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, compileShader(gl, gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error(`Program link error: ${gl.getProgramInfoLog(prog)}`);
    }
    return prog;
  }

  // =========================================================================
  // Viewer Controller
  // =========================================================================
  class H2BViewer {
    constructor(canvas) {
      this.canvas = canvas;
      const gl = canvas.getContext('webgl2', {
        antialias: true,
        alpha: true,
        premultipliedAlpha: true,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) throw new Error('WebGL2 unavailable');
      this.gl = gl;

      this.extDebug = gl.getExtension('WEBGL_debug_renderer_info');
      this.extTimer = gl.getExtension('EXT_disjoint_timer_query_webgl2');

      this.defaults = window.H2BGlbPbrLoader.createDefaults(gl);
      this.bgProg = createProgram(gl, QUAD_VERT, PLANET_BG_FRAG);
      this.meshProg = createProgram(gl, MESH_VERT, MESH_FRAG);
      this.emptyVao = gl.createVertexArray();

      this.spec = null;
      this.planetTex = null;
      this.models = {}; // cache by key -> loaded GLB
      this.state = {
        candidateKey: 'debug_cowl_proxy',
        candidateUrl: '../preflight/debug_proxy/debug_cowl_proxy.glb',
        candidateBindMatrix: null, // optional 16-float column-major mat4 applied ONCE (e.g. fit.json T(0,0,126))
        stationContext: 'preflight', // 'preflight' (Phase-1 H1/debug) | 'formal_03' (Phase-2 03 formal station PBR)
        renderMode: 'pbr_npr', // pbr_npr | probe_checkerboard | probe_mr_swap | probe_normal_off | probe_h1_legacy | neutral_clay
        clayCandidateOnly: false,
        cameraPreset: 'hero_cowl',
        sunPreset: 'sun_default',
        bgMode: 'planet', // planet | studio_dark | studio_light
        timeSec: 7.5,
        cutawayX: false,
        showCore: true,
        showShuttle: true,
        showRing: false,
        orbitYawDeg: 0.0,
        overrideTextures: null,
      };
      this.ready = false;
      this._rafId = 0;
    }

    async init() {
      // Load exact H1 station_spec.json
      const specResp = await fetch('../../exp_orbit_station_h1/station_spec.json');
      this.spec = await specResp.json();

      // Load H1 homeworld planet albedo texture
      try {
        const resp = await fetch('../../assets/maps/planet_albedo_land.webp');
        if (resp.ok) {
          const blob = await resp.blob();
          const bmp = await createImageBitmap(blob);
          const gl = this.gl;
          const tex = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, tex);
          gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, bmp);
          gl.generateMipmap(gl.TEXTURE_2D);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          if (bmp.close) bmp.close();
          this.planetTex = tex;
        }
      } catch (e) {
        console.warn('Planet albedo load fallback:', e);
      }

      // Preload default Phase-1 debug assets (kept for Phase-1 backward compatibility)
      await Promise.all([
        this.loadModel('debug_cowl_proxy', '../preflight/debug_proxy/debug_cowl_proxy.glb'),
        this.loadModel('debug_local_core', '../preflight/debug_proxy/debug_local_core.glb'),
        this.loadModel('cargo_shuttle_01', '../../exp_orbit_station_h1/assets/meshes/cargo_shuttle_01.glb'),
      ]);
      this.ready = true;
    }

    async loadModel(key, url, overrideTextures = null) {
      const cacheKey = overrideTextures ? `${key}::${JSON.stringify(overrideTextures)}` : `${key}::${url}`;
      if (this.models[cacheKey]) {
        this.models[key] = this.models[cacheKey];
        return this.models[key];
      }
      const m = await window.H2BGlbPbrLoader.loadGlbPbr(this.gl, url, this.defaults, overrideTextures);
      this.models[cacheKey] = m;
      this.models[key] = m;
      return m;
    }

    async setState(patch) {
      Object.assign(this.state, patch || {});
      if (patch && (patch.candidateUrl || patch.candidateKey || patch.overrideTextures !== undefined)) {
        const key = this.state.candidateKey;
        const url = this.state.candidateUrl;
        await this.loadModel(key, url, this.state.overrideTextures || null);
      }
      if (this.state.stationContext === 'formal_03') {
        const loads = [];
        if (this.state.showCore && !this.models['formal_hub_fixed']) {
          loads.push(this.loadModel('formal_hub_fixed', '../../exp_orbit_h2a/exchange/station_v1/assets/meshes/hub_fixed_body_formal.glb'));
        }
        if (this.state.showShuttle && !this.models['formal_shuttle']) {
          loads.push(this.loadModel('formal_shuttle', '../../exp_orbit_h2a/exchange/cowl_v1/shuttle_collision_ref.glb'));
        }
        if (this.state.showRing && !this.models['formal_ring']) {
          loads.push(this.loadModel('formal_ring', '../../exp_orbit_h2a/exchange/station_v1/assets/meshes/habitat_ring_formal.glb'));
        }
        if (loads.length) await Promise.all(loads);
      } else {
        if (this.state.showRing && !this.models['habitat_ring_dynamic']) {
          await this.loadModel('habitat_ring_dynamic', '../../exp_orbit_station_h1/assets/meshes/habitat_ring_dynamic.glb');
        }
      }
    }

    _pchipEval(ts, ys, t) {
      const n = ts.length;
      if (t <= ts[0]) return ys[0];
      if (t >= ts[n - 1]) return ys[n - 1];
      const h = [], d = [];
      for (let i = 0; i < n - 1; i++) {
        h.push(ts[i + 1] - ts[i]);
        d.push((ys[i + 1] - ys[i]) / Math.max(1e-9, ts[i + 1] - ts[i]));
      }
      const m = new Array(n).fill(0);
      for (let i = 1; i < n - 1; i++) {
        if (d[i - 1] * d[i] > 0) {
          const w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1];
          m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
        }
      }
      let m0 = ((2 * h[0] + h[1]) * d[0] - h[0] * d[1]) / Math.max(1e-9, h[0] + h[1]);
      if (m0 * d[0] <= 0) m0 = 0; else if (Math.abs(m0) > 3 * Math.abs(d[0])) m0 = 3 * d[0];
      m[0] = m0;
      let mn = ((2 * h[n - 2] + h[n - 3]) * d[n - 2] - h[n - 2] * d[n - 3]) / Math.max(1e-9, h[n - 2] + h[n - 3]);
      if (mn * d[n - 2] <= 0) mn = 0; else if (Math.abs(mn) > 3 * Math.abs(d[n - 2])) mn = 3 * d[n - 2];
      m[n - 1] = mn;
      let idx = 0;
      for (let i = 0; i < n - 1; i++) { if (t >= ts[i] && t <= ts[i + 1]) { idx = i; break; } }
      const s = (t - ts[idx]) / Math.max(1e-9, h[idx]);
      const s2 = s * s, s3 = s2 * s;
      return (2 * s3 - 3 * s2 + 1) * ys[idx] + (s3 - 2 * s2 + s) * h[idx] * m[idx] + (-2 * s3 + 3 * s2) * ys[idx + 1] + (s3 - s2) * h[idx] * m[idx + 1];
    }

    evalShuttleTransform(t) {
      const kfs = this.spec.playback.shuttle_keyframes;
      const active = (kfs[kfs.length - 1].phase === 'loop_reset') ? kfs.slice(0, -1) : kfs;
      const tc = ((t % 10.0) + 10.0) % 10.0;
      const ts = active.map(k => k.t);
      if (tc > ts[ts.length - 1] && kfs.length > active.length) {
        const ka = kfs[kfs.length - 2], kb = kfs[kfs.length - 1];
        const u = Math.max(0, Math.min(1, (tc - ka.t) / Math.max(1e-6, kb.t - ka.t)));
        const s = u * u * (3 - 2 * u);
        return mat4FromEulerYXZ(
          [ka.pos_m[0] + (kb.pos_m[0] - ka.pos_m[0]) * s, ka.pos_m[1] + (kb.pos_m[1] - ka.pos_m[1]) * s, ka.pos_m[2] + (kb.pos_m[2] - ka.pos_m[2]) * s],
          ka.yaw_deg + (kb.yaw_deg - ka.yaw_deg) * s,
          ka.pitch_deg + (kb.pitch_deg - ka.pitch_deg) * s,
          ka.roll_deg + (kb.roll_deg - ka.roll_deg) * s,
        );
      }
      const ev = (fn) => this._pchipEval(ts, active.map(fn), tc);
      return mat4FromEulerYXZ(
        [ev(k => k.pos_m[0]), ev(k => k.pos_m[1]), ev(k => k.pos_m[2])],
        ev(k => k.yaw_deg), ev(k => k.pitch_deg), ev(k => k.roll_deg),
      );
    }

    getCameraSpec() {
      const s = this.spec;
      const vfovDefault = s.cameras.vertical_fov_deg; // exact 37.8 deg
      const p = this.state.cameraPreset;
      if (p === 'camera_A') {
        return { eye: s.cameras.camera_A.position_world_m, target: s.cameras.camera_A.target_world_m, vfov: vfovDefault };
      }
      if (p === 'camera_B') {
        return { eye: s.cameras.camera_B.position_world_m, target: s.cameras.camera_B.target_world_m, vfov: vfovDefault };
      }
      if (p === 'hero_cowl') {
        return { eye: [-44.0, 22.0, 208.0], target: [0.0, 0.0, 142.0], vfov: vfovDefault };
      }
      if (p === 'hero_cowl_lit') {
        // Sunlit +X/+Y/+Z 3/4 view matching sun_default so ceramic/ochre surface relief is crystal clear
        return { eye: [46.0, 24.0, 208.0], target: [0.0, 0.0, 142.0], vfov: vfovDefault };
      }
      if (p === 'closeup_crop') {
        return { eye: [-30.0, 15.0, 180.0], target: [-5.0, 3.0, 144.0], vfov: 32.0 };
      }
      if (p === 'closeup_lit') {
        return { eye: [32.0, 16.0, 178.0], target: [4.0, 3.0, 144.0], vfov: 32.0 };
      }
      if (p === 'front_view') {
        return { eye: [0.0, 3.0, 214.0], target: [0.0, 0.0, 140.0], vfov: vfovDefault };
      }
      if (p === 'side_rear') {
        return { eye: [-70.0, 22.0, 76.0], target: [0.0, 0.0, 130.0], vfov: vfovDefault };
      }
      if (p === 'cutaway_axial') {
        return { eye: [-72.0, 10.0, 142.0], target: [0.0, 0.0, 142.0], vfov: vfovDefault };
      }
      if (p === 'shuttle_entry') {
        return { eye: [-42.0, 16.0, 218.0], target: [0.0, 0.0, 148.0], vfov: vfovDefault };
      }
      if (p === 'orbit_turntable') {
        const rad = this.state.orbitYawDeg * DEG2RAD;
        const dist = 78.0;
        return {
          eye: [Math.sin(rad) * dist, 18.0, 142.0 + Math.cos(rad) * dist],
          target: [0.0, 0.0, 142.0],
          vfov: vfovDefault,
        };
      }
      return { eye: [-44.0, 22.0, 208.0], target: [0.0, 0.0, 142.0], vfov: vfovDefault };
    }

    renderNow() {
      if (!this.ready) return;
      const gl = this.gl;
      const w = this.canvas.width;
      const h = this.canvas.height;
      gl.viewport(0, 0, w, h);

      const cam = this.getCameraSpec();
      const aspect = w / Math.max(1, h);
      const proj = mat4Perspective(cam.vfov, aspect, 1.5, 16000.0);
      const look = mat4LookAt(cam.eye, cam.target, [0, 1, 0]);
      const viewProj = mat4Mul(proj, look.view);

      const sun = this.spec.lighting.presets[this.state.sunPreset] || this.spec.lighting.presets.sun_default;
      const pl = this.spec.planet;

      // Pass 0: Background (H1 spherical planet + space OR studio background)
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.useProgram(this.bgProg);
      gl.bindVertexArray(this.emptyVao);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.planetTex || this.defaults.whiteSrgb);
      gl.uniform1i(gl.getUniformLocation(this.bgProg, 'uPlanetAlbedo'), 0);
      gl.uniform1f(gl.getUniformLocation(this.bgProg, 'uHasPlanetTex'), this.planetTex ? 1.0 : 0.0);
      const bgModeInt = this.state.bgMode === 'studio_light' ? 2 : (this.state.bgMode === 'studio_dark' ? 1 : 0);
      gl.uniform1i(gl.getUniformLocation(this.bgProg, 'uBgMode'), bgModeInt);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uCamPos'), cam.eye);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uCamRight'), look.right);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uCamUp'), look.up);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uCamFwd'), look.fwd);
      gl.uniform1f(gl.getUniformLocation(this.bgProg, 'uAspect'), aspect);
      gl.uniform1f(gl.getUniformLocation(this.bgProg, 'uTanHalfFov'), Math.tan(cam.vfov * DEG2RAD * 0.5));
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uPlanetCenter'), pl.center_world_m);
      gl.uniform1f(gl.getUniformLocation(this.bgProg, 'uPlanetRadius'), pl.radius_world_m);
      const rotY = (this.state.stationContext === 'formal_03')
        ? pl.rot_y_fixed_rad
        : (pl.rot_y_fixed_rad + pl.rot_speed_rad_s * this.state.timeSec);
      gl.uniform1f(gl.getUniformLocation(this.bgProg, 'uRotY'), rotY);
      gl.uniform1f(gl.getUniformLocation(this.bgProg, 'uTilt'), pl.axial_tilt_rad);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uSunDirWorld'), sun.sun_dir_world);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uAtmoHaloRgb'), pl.land_mode_color_constraints.atmo_halo_rgb);
      gl.uniform3fv(gl.getUniformLocation(this.bgProg, 'uRimRgb'), pl.land_mode_color_constraints.rim_rgb);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // Pass 1: 3D Meshes
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      gl.useProgram(this.meshProg);

      const modeMap = {
        pbr_npr: 0,
        probe_checkerboard: 1,
        probe_mr_swap: 2,
        probe_normal_off: 3,
        probe_h1_legacy: 4,
        neutral_clay: 5,
      };
      const renderModeInt = modeMap[this.state.renderMode] !== undefined ? modeMap[this.state.renderMode] : 0;

      gl.uniformMatrix4fv(gl.getUniformLocation(this.meshProg, 'uViewProj'), false, viewProj);
      gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uCamPos'), cam.eye);
      gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uSunDirWorld'), sun.sun_dir_world);
      gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uSunColor'), sun.sun_color_linear);
      gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uSunIntensity'), sun.sun_intensity);
      gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uPlanetBounceDir'), sun.planet_shine_dir_world);
      gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uPlanetBounceColor'), pl.land_mode_color_constraints.planet_shine_bounce_rgb);
      gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uAmbientSpace'), sun.ambient_space_rgb);

      const drawModel = (model, worldMat, forceLegacy, allowCutaway, modeOverride = null) => {
        if (!model) return;
        const cutOn = allowCutaway && this.state.cutawayX;
        const effRenderMode = modeOverride !== null ? modeOverride : renderModeInt;
        gl.uniform1i(gl.getUniformLocation(this.meshProg, 'uRenderMode'), effRenderMode);
        gl.uniform1i(gl.getUniformLocation(this.meshProg, 'uForceH1Legacy'), forceLegacy ? 1 : 0);
        gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uCutawayX'), cutOn ? 1.0 : 0.0);

        for (const item of model.drawItems) {
          const fullModel = mat4Mul(worldMat, item.nodeMatrix);
          const mat = item.material;

          if (cutOn || mat.doubleSided) {
            gl.disable(gl.CULL_FACE);
          } else {
            gl.enable(gl.CULL_FACE);
            gl.cullFace(gl.BACK);
          }

          gl.uniformMatrix4fv(gl.getUniformLocation(this.meshProg, 'uModel'), false, fullModel);
          gl.uniform4fv(gl.getUniformLocation(this.meshProg, 'uBaseColorFactor'), mat.baseColorFactor);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uMetallicFactor'), mat.metallicFactor);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uRoughnessFactor'), mat.roughnessFactor);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uNormalScale'), mat.normalScale);
          gl.uniform3fv(gl.getUniformLocation(this.meshProg, 'uEmissiveFactor'), mat.emissiveFactor);

          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uHasBaseColorTex'), mat.hasBaseColorTex ? 1.0 : 0.0);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uHasMRTex'), mat.hasMRTex ? 1.0 : 0.0);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uHasNormalTex'), mat.hasNormalTex ? 1.0 : 0.0);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uHasEmissiveTex'), mat.hasEmissiveTex ? 1.0 : 0.0);
          gl.uniform1f(gl.getUniformLocation(this.meshProg, 'uHasTangent'), item.hasTangent ? 1.0 : 0.0);

          // Bind textures (swap baseColor for UV checkerboard in probe_checkerboard mode!)
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, (!forceLegacy && effRenderMode === 1) ? this.defaults.checkerboardSrgb : mat.baseColorTex);
          gl.uniform1i(gl.getUniformLocation(this.meshProg, 'uBaseColorTex'), 0);

          gl.activeTexture(gl.TEXTURE1);
          gl.bindTexture(gl.TEXTURE_2D, mat.mrTex);
          gl.uniform1i(gl.getUniformLocation(this.meshProg, 'uMRTex'), 1);

          gl.activeTexture(gl.TEXTURE2);
          gl.bindTexture(gl.TEXTURE_2D, mat.normalTex);
          gl.uniform1i(gl.getUniformLocation(this.meshProg, 'uNormalTex'), 2);

          gl.activeTexture(gl.TEXTURE3);
          gl.bindTexture(gl.TEXTURE_2D, mat.emissiveTex);
          gl.uniform1i(gl.getUniformLocation(this.meshProg, 'uEmissiveTex'), 3);

          gl.bindVertexArray(item.vao);
          if (item.indexed) {
            gl.drawElements(gl.TRIANGLES, item.count, item.idxType, 0);
          } else {
            gl.drawArrays(gl.TRIANGLES, 0, item.count);
          }
        }
      };

      const ident = window.H2BGlbPbrLoader.mat4Identity();
      const candMat = this.state.candidateBindMatrix
        ? new Float32Array(this.state.candidateBindMatrix)
        : ident;
      const ctxMode = (this.state.clayCandidateOnly && renderModeInt === 5) ? 0 : (renderModeInt === 5 ? 5 : 0);

      // 1. Candidate Cowl (bind matrix applied ONCE; never double-translated!)
      drawModel(this.models[this.state.candidateKey], candMat, false, true, renderModeInt);

      if (this.state.stationContext === 'formal_03') {
        // 2. Formal 03 Fixed Hub Spine (cowl excluded, real PBR, hollow to z=115m, r_face>=14.53m)
        if (this.state.showCore) {
          drawModel(this.models['formal_hub_fixed'], ident, false, true, ctxMode);
        }
        // 3. Formal 03 Cargo Shuttle (real PBR, forced opaque for bore inspection!)
        if (this.state.showShuttle) {
          const shMat = this.evalShuttleTransform(this.state.timeSec);
          drawModel(this.models['formal_shuttle'], shMat, false, false, ctxMode);
        }
        // 4. Formal 03 Rotating Habitat Ring (real PBR, 36 deg/s)
        if (this.state.showRing && this.models['formal_ring']) {
          const ringMat = mat4RotZ(this.state.timeSec * (2.0 * Math.PI / 10.0));
          drawModel(this.models['formal_ring'], ringMat, false, false, ctxMode);
        }
      } else {
        // Phase-1 Preflight context (H1 legacy vertex-colored reference assets)
        if (this.state.showCore) {
          drawModel(this.models['debug_local_core'], ident, true, true, renderModeInt);
        }
        if (this.state.showShuttle) {
          const shMat = this.evalShuttleTransform(this.state.timeSec);
          drawModel(this.models['cargo_shuttle_01'], shMat, true, false, renderModeInt);
        }
        if (this.state.showRing && this.models['habitat_ring_dynamic']) {
          const ringMat = mat4RotZ(this.state.timeSec * (2.0 * Math.PI / 10.0));
          drawModel(this.models['habitat_ring_dynamic'], ringMat, true, false, renderModeInt);
        }
      }

      gl.bindVertexArray(null);
    }

    getTelemetryEnv() {
      const gl = this.gl;
      const renderer = this.extDebug ? gl.getParameter(this.extDebug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
      const vendor = this.extDebug ? gl.getParameter(this.extDebug.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR);
      return {
        renderer,
        vendor,
        webglVersion: gl.getParameter(gl.VERSION),
        canvasWidth: this.canvas.width,
        canvasHeight: this.canvas.height,
        hasTimerQuery: !!this.extTimer,
        userAgent: navigator.userAgent,
      };
    }

    benchmarkSync(frames = 40) {
      const gl = this.gl;
      const px = new Uint8Array(4);
      // Warmup 4 frames
      for (let i = 0; i < 4; i++) {
        this.renderNow();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      }
      const times = [];
      const tStart = performance.now();
      for (let i = 0; i < frames; i++) {
        const f0 = performance.now();
        this.renderNow();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); // true sync barrier for SwiftShader honesty
        times.push(performance.now() - f0);
      }
      const totalMs = performance.now() - tStart;
      const sorted = [...times].sort((a, b) => a - b);
      const q = (p) => sorted[Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)))];
      const mean = times.reduce((a, b) => a + b, 0) / times.length;
      return {
        ...this.getTelemetryEnv(),
        frames,
        sampleDurationMs: Number(totalMs.toFixed(2)),
        syncMethod: '1x1 gl.readPixels barrier (honest software/GPU frame completion)',
        p50Ms: Number(q(0.50).toFixed(2)),
        p95Ms: Number(q(0.95).toFixed(2)),
        meanMs: Number(mean.toFixed(2)),
        minMs: Number(sorted[0].toFixed(2)),
        maxMs: Number(sorted[sorted.length - 1].toFixed(2)),
        estFpsP50: Number((1000.0 / Math.max(0.01, q(0.50))).toFixed(2)),
      };
    }

    getCandidateDiagnostics() {
      const m = this.models[this.state.candidateKey];
      return m ? m.diagnostics : null;
    }
  }

  window.H2BViewer = H2BViewer;
})();
