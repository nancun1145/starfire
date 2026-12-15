/**
 * Starfire Experiment H5b — Multi-Scale Float64 Orbit, Camera, Planet Basis & Tether Math.
 *
 * UMD module exposing `window.H5bOrbitMath` (browser) and `module.exports` (Node unit tests).
 *
 * Faithful float64 JavaScript port of:
 *   - exp_elevator_h5/tools/planet_ray_sphere_f64.py
 *   - exp_elevator_h5/tools/build_and_render_h5.py (Shot 1 Global L0, Shot 2 Mid Approach,
 *     Global L0 Display-Enhanced Optical Tether + 3 Pinpoint Glints, Tier 2 Tether Scale)
 *   - H5b 14.20 s unified multi-scale auto-demo route (Tier 1 -> Tier 2 -> Tier 3 H4d)
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H5bOrbitMath = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var DEG2RAD = Math.PI / 180.0;
  var RAD2DEG = 180.0 / Math.PI;

  var PLANET_R_EQ_KM = 6378.0;
  var PLANET_R_EQ_M = 6378000.0;
  var LEO_ALT_KM = 842.0;
  var LEO_ALT_M = 842000.0;
  var GEO_ALT_KM = 35786.0;
  var CW_ALT_KM = 62000.0;

  var Y_ANCHOR_RP = 0.0;
  var Y_LEO_RP = LEO_ALT_KM / PLANET_R_EQ_KM;
  var Y_GEO_RP = GEO_ALT_KM / PLANET_R_EQ_KM;
  var Y_CW_RP = CW_ALT_KM / PLANET_R_EQ_KM;

  var TIER1_PLANET_CENTER_RP = Object.freeze([0.0, -1.0, 0.0]);
  var TIER1_PLANET_RADIUS_RP = 1.0;

  var TIER2_PLANET_CENTER_M = Object.freeze([0.0, -(PLANET_R_EQ_M + LEO_ALT_M), 0.0]);
  var TIER2_PLANET_RADIUS_M = PLANET_R_EQ_M;

  var DEFAULT_ANCHOR_OUT_SF = Object.freeze([0.0, 1.0, 0.0]);
  var DEFAULT_SPIN_AXIS_SF = Object.freeze([-0.906308, 0.0, -0.422618]);
  var DEFAULT_ANCHOR_LON_DEG = 0.0;
  var DEFAULT_SUN_DIR_WORLD = Object.freeze([0.780146, 0.340064, 0.525098]);

  var AUTO_DEMO_CUT1_S = 2.80;
  var AUTO_DEMO_CUT2_S = 5.20;
  var AUTO_DEMO_H5_END_S = 9.40;
  var AUTO_DEMO_DOCK_STOP_S = 13.40;
  var AUTO_DEMO_DURATION_S = 14.20;

  var TIER1_DEFAULT_CAM = Object.freeze({
    start: Object.freeze({
      pos: Object.freeze([5.25, 1.95, 8.75]),
      tgt: Object.freeze([0.0, 1.88, 0.0]),
      up: Object.freeze([0.0, 1.0, 0.0]),
      fov_v_deg: 48.0,
    }),
    end: Object.freeze({
      pos: Object.freeze([1.45, 0.55, 3.16]),
      tgt: Object.freeze([0.0, 0.52, 0.0]),
      up: Object.freeze([0.0, 1.0, 0.0]),
      fov_v_deg: 42.0,
    }),
  });

  var TIER2_DEFAULT_CAM = Object.freeze({
    rStartM: 2400.0,
    rKeyM: 1800.0,
    rEndM: 840.7,
    azimuthDeg: 24.67,
    pitchDownDeg: 17.31,
    tgt: Object.freeze([0.0, 193.0, 0.0]),
    up: Object.freeze([0.0, 1.0, 0.0]),
    fov_v_deg: 41.3,
    near_m: 1.0,
    far_m: 20000.0,
  });

  var TETHER_PHYSICAL_WIDTH_M = 1.30;
  var TETHER_1PX_THRESHOLD_M = 1241.0;
  var TETHER_ENHANCE_FULL_M = 1500.0;

  function clamp(x, lo, hi) {
    return x < lo ? lo : (x > hi ? hi : x);
  }

  function smoothstep01(t) {
    var x = clamp(t, 0.0, 1.0);
    return x * x * (3.0 - 2.0 * x);
  }

  function invSmoothstep01(y) {
    var target = clamp(y, 0.0, 1.0);
    if (target <= 0.0) return 0.0;
    if (target >= 1.0) return 1.0;
    // Exact trigonometric inverse of 3u^2 - 2u^3 = y on [0, 1]
    return 0.5 - Math.sin(Math.asin(1.0 - 2.0 * target) / 3.0);
  }

  function lerp(a, b, u) {
    return a + (b - a) * u;
  }

  function lerpVec(a, b, u) {
    return [
      a[0] + (b[0] - a[0]) * u,
      a[1] + (b[1] - a[1]) * u,
      a[2] + (b[2] - a[2]) * u,
    ];
  }

  function vec3Dot(a, b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  }

  function vec3Cross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0],
    ];
  }

  function vec3Len(v) {
    return Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
  }

  function vec3Normalize(v) {
    var n = vec3Len(v);
    if (n < 1e-12) return [0.0, 0.0, 0.0];
    return [v[0] / n, v[1] / n, v[2] / n];
  }

  function vec3Sub(a, b) {
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  }

  /**
   * Multiply a column-major 3x3 matrix (GLSL mat3 layout) by a 3D vector: out = M * v.
   */
  function mat3MulVec3ColMajor(m, v) {
    return [
      m[0] * v[0] + m[3] * v[1] + m[6] * v[2],
      m[1] * v[0] + m[4] * v[1] + m[7] * v[2],
      m[2] * v[0] + m[5] * v[1] + m[8] * v[2],
    ];
  }

  /**
   * Build column-major Float32Array(9) for GLSL `uWorldToPlanetMat` matching
   * `planet_ray_sphere_f64.py::build_equatorial_planet_basis()` so that:
   *   - `uWorldToPlanetMat * n` equals Python `n @ mat.T`
   *   - Planet local +Y is `spinAxisSf`
   *   - `anchorOutSf` (+Y world) lies strictly on planet equator (`sn.y == 0`)
   *   - With `anchorLonDeg = 0.0`, `uWorldToPlanetMat * [0, 1, 0] == [0, 0, 1]`
   *     so `lon = atan(0, 1) = 0`, `lat = 0` -> `eqUv = (0.5, 0.5)`.
   */
  function buildEquatorialPlanetBasis(anchorOutSf, spinAxisSf, anchorLonDeg) {
    var aIn = anchorOutSf || DEFAULT_ANCHOR_OUT_SF;
    var sIn = spinAxisSf || DEFAULT_SPIN_AXIS_SF;
    var lonDeg = (typeof anchorLonDeg === 'number' && isFinite(anchorLonDeg))
      ? anchorLonDeg
      : DEFAULT_ANCHOR_LON_DEG;

    var pY = vec3Normalize([Number(sIn[0]), Number(sIn[1]), Number(sIn[2])]);
    var aDotPy = aIn[0] * pY[0] + aIn[1] * pY[1] + aIn[2] * pY[2];
    var a = vec3Normalize([
      Number(aIn[0]) - aDotPy * pY[0],
      Number(aIn[1]) - aDotPy * pY[1],
      Number(aIn[2]) - aDotPy * pY[2],
    ]);

    var pX0 = vec3Normalize(vec3Cross(pY, a));
    var pZ0 = a;

    var rad = lonDeg * DEG2RAD;
    var c = Math.cos(rad);
    var s = Math.sin(rad);
    var pX = [
      c * pX0[0] + s * pZ0[0],
      c * pX0[1] + s * pZ0[1],
      c * pX0[2] + s * pZ0[2],
    ];
    var pZ = [
      -s * pX0[0] + c * pZ0[0],
      -s * pX0[1] + c * pZ0[1],
      -s * pX0[2] + c * pZ0[2],
    ];

    // Row 0 = pX, Row 1 = pY, Row 2 = pZ -> stored column-major for GLSL mat3
    return new Float32Array([
      pX[0], pY[0], pZ[0],
      pX[1], pY[1], pZ[1],
      pX[2], pY[2], pZ[2],
    ]);
  }

  /**
   * Build column-major Float32Array(9) for GLSL `uWorldToPlanetMat` matching
   * `planet_ray_sphere_f64.py::build_h4b_local_basis(tiltRad, rotYRad)` and
   * H4b's `invTiltAndRot(v, tilt, rotY)`.
   */
  function buildH4bLocalBasis(tiltRad, rotYRad) {
    var tilt = (typeof tiltRad === 'number' && isFinite(tiltRad)) ? tiltRad : 0.22;
    var rotY = (typeof rotYRad === 'number' && isFinite(rotYRad)) ? rotYRad : 0.16;
    var ct = Math.cos(tilt);
    var st = Math.sin(tilt);
    var cr = Math.cos(rotY);
    var sr = Math.sin(rotY);

    // R = R_rotY @ R_tilt:
    //   Row 0: [cr,      sr * st, -sr * ct]
    //   Row 1: [0,       ct,       st     ]
    //   Row 2: [sr,     -cr * st,  cr * ct]
    // Stored column-major for GLSL mat3:
    return new Float32Array([
      cr,       0.0,  sr,
      sr * st,  ct,  -cr * st,
      -sr * ct, st,   cr * ct,
    ]);
  }

  /**
   * Compute float64 O(1) normalized ray-sphere and curved-horizon uniforms so the
   * WebGL2 float32 fragment shader suffers ZERO precision loss at both
   * Global L0 (`R = 1.0 Rp`) and physical Mid-Orbit (`R = 6,378,000 m @ h = 842,000 m`).
   */
  function computeRelativePlanetUniforms(camPos, planetCenter, planetRadius) {
    var R = Math.max(Number(planetRadius), 1e-12);
    var ocX = (Number(camPos[0]) - Number(planetCenter[0])) / R;
    var ocY = (Number(camPos[1]) - Number(planetCenter[1])) / R;
    var ocZ = (Number(camPos[2]) - Number(planetCenter[2])) / R;

    var ocNorm = [ocX, ocY, ocZ];
    var ocNormSq = ocX * ocX + ocY * ocY + ocZ * ocZ;
    var cNorm = ocNormSq - 1.0;
    var camDistRp = Math.sqrt(ocNormSq);
    var invDist = 1.0 / Math.max(camDistRp, 1e-12);
    var upPlanet = [ocX * invDist, ocY * invDist, ocZ * invDist];

    var sinAh = clamp(1.0 / Math.max(camDistRp, 1.0 + 1e-9), 0.0, 0.9999995);
    var cosAh = Math.sqrt(Math.max(1.0 - sinAh * sinAh, 0.0));
    var alphaH = Math.asin(sinAh);
    var scaleHalo = clamp(alphaH / (62.0 * DEG2RAD), 0.28, 1.0);

    return {
      ocNorm: ocNorm,
      ocNormF32: new Float32Array(ocNorm),
      cNorm: cNorm,
      upPlanet: upPlanet,
      upPlanetF32: new Float32Array(upPlanet),
      sinAh: sinAh,
      cosAh: cosAh,
      alphaH: alphaH,
      scaleHalo: scaleHalo,
      camDistRp: camDistRp,
      planetRadius: R,
    };
  }

  function extractCameraVectors(camSpec) {
    var c = camSpec || {};
    var pos = c.pos || c.eye || c.position_world_m || [0.0, 0.0, 10.0];
    var tgt = c.tgt || c.target || c.target_world_m || [0.0, 0.0, 0.0];
    var up = c.up || c.up_world || [0.0, 1.0, 0.0];
    var fovDeg = (typeof c.fov_v_deg === 'number' && isFinite(c.fov_v_deg))
      ? c.fov_v_deg
      : ((typeof c.vertical_fov_deg === 'number' && isFinite(c.vertical_fov_deg))
        ? c.vertical_fov_deg
        : ((typeof c.fovDeg === 'number' && isFinite(c.fovDeg)) ? c.fovDeg : 45.0));

    var p = [Number(pos[0]), Number(pos[1]), Number(pos[2])];
    var t = [Number(tgt[0]), Number(tgt[1]), Number(tgt[2])];
    var u = [Number(up[0]), Number(up[1]), Number(up[2])];

    var fwd = vec3Normalize(vec3Sub(t, p));
    var right = vec3Normalize(vec3Cross(fwd, u));
    var cup = vec3Cross(right, fwd);

    return {
      pos: p,
      tgt: t,
      up: u,
      fwd: fwd,
      right: right,
      cup: cup,
      fovDeg: fovDeg,
      tanHalfFov: Math.tan(fovDeg * DEG2RAD * 0.5),
    };
  }

  /**
   * Exact float64 projection of a 3D Starfire world point to top-down pixel coordinates
   * matching `build_and_render_h5.py::project_sf_point()`.
   */
  function projectPointFloat64(pt, camSpec, width, height) {
    var W = Math.max(1, Number(width) || 1280);
    var H = Math.max(1, Number(height) || 720);
    var aspect = W / H;
    var cam = extractCameraVectors(camSpec);

    var vx = Number(pt[0]) - cam.pos[0];
    var vy = Number(pt[1]) - cam.pos[1];
    var vz = Number(pt[2]) - cam.pos[2];

    var z = vx * cam.fwd[0] + vy * cam.fwd[1] + vz * cam.fwd[2];
    var dist3d = Math.sqrt(vx * vx + vy * vy + vz * vz);
    if (z <= 1e-9) {
      return { sx: -10000.0, sy: -10000.0, z: z, dist3d: dist3d, inFront: false };
    }
    var xProj = (vx * cam.right[0] + vy * cam.right[1] + vz * cam.right[2]) / (z * cam.tanHalfFov * aspect);
    var yProj = (vx * cam.cup[0] + vy * cam.cup[1] + vz * cam.cup[2]) / (z * cam.tanHalfFov);
    var sx = (xProj * 0.5 + 0.5) * W;
    var sy = (0.5 - yProj * 0.5) * H;
    return { sx: sx, sy: sy, z: z, dist3d: dist3d, inFront: true };
  }

  /**
   * Compute float64 screen-space uniforms for the Global L0 Display-Enhanced Optical Tether
   * (`[0, 0, 0]` -> `[0, 62000/6378, 0]`) and 3 sunlit pinpoint glints
   * (Anchor 0 km, LEO 842 km, GEO 35,786 km), faithfully matching
   * `build_and_render_h5.py::composite_global_tether_overlay()`.
   */
  function computeGlobalTetherOverlayUniforms(camSpec, width, height, displayEnhanced, sunDir) {
    var W = Math.max(1, Number(width) || 1280);
    var H = Math.max(1, Number(height) || 720);
    var aspect = W / H;
    var scaleRes = H / 720.0;
    var sDir = sunDir || DEFAULT_SUN_DIR_WORLD;
    var sunOnRight = Number(sDir[0]) >= 0.0 ? 1.0 : 0.0;

    var hiddenGlint = [-1000.0, -1000.0, -1.0, 0.0];
    if (!displayEnhanced) {
      return {
        drawGlobalTether: 0.0,
        hasSegment: false,
        p0Px: [0.0, 0.0],
        p1Px: [0.0, 0.0],
        sMinMax: [0.0, 0.0],
        dMinMax: [0.0, 0.0],
        tetherPxWidth: 0.0,
        sunOnRight: sunOnRight,
        glints: [hiddenGlint.slice(), hiddenGlint.slice(), hiddenGlint.slice()],
        nodes: null,
      };
    }

    var cam = extractCameraVectors(camSpec);
    var pos = cam.pos;
    var fwd = cam.fwd;
    var right = cam.right;
    var cup = cam.cup;
    var tanH = cam.tanHalfFov;
    var invDenX = 1.0 / (tanH * aspect);
    var invDenY = 1.0 / tanH;

    // Sample 2400 radial points along +Y from anchor (0) to outer counterweight (62000 / 6378 R_eq)
    var numSamples = 2400;
    var firstValid = false;
    var p0x = 0.0, p0y = 0.0, s0 = 0.0, d0 = 0.0;
    var p1x = 0.0, p1y = 0.0, s1 = 0.0, d1 = 0.0;
    var inFrameCount = 0;

    for (var i = 0; i < numSamples; i++) {
      var s = (i / (numSamples - 1)) * Y_CW_RP;
      var vx = -pos[0];
      var vy = s - pos[1];
      var vz = -pos[2];
      var z = vx * fwd[0] + vy * fwd[1] + vz * fwd[2];
      if (z <= 0.05) continue;
      var sx = (((vx * right[0] + vy * right[1] + vz * right[2]) / z) * invDenX * 0.5 + 0.5) * W;
      var sy = (0.5 - (((vx * cup[0] + vy * cup[1] + vz * cup[2]) / z) * invDenY) * 0.5) * H;
      if (sx >= -8.0 && sx <= W + 8.0 && sy >= -8.0 && sy <= H + 8.0) {
        var dist3d = Math.sqrt(vx * vx + vy * vy + vz * vz);
        if (!firstValid) {
          firstValid = true;
          p0x = sx; p0y = sy; s0 = s; d0 = dist3d;
        }
        p1x = sx; p1y = sy; s1 = s; d1 = dist3d;
        inFrameCount++;
      }
    }

    var hasSegment = inFrameCount >= 2;
    var tetherPxWidth = hasSegment ? (2.0 * scaleRes) : 0.0;

    // Project 3 pinpoint glints with exact float64 ray-sphere occlusion test against planet [0, -1, 0], R=1
    var nodeSpecs = [
      { id: 'anchor', yRp: Y_ANCHOR_RP, rCore: 2.0 * scaleRes, spikeLen: 0.0 },
      { id: 'leo',    yRp: Y_LEO_RP,    rCore: 1.7 * scaleRes, spikeLen: 4.5 * scaleRes },
      { id: 'geo',    yRp: Y_GEO_RP,    rCore: 2.4 * scaleRes, spikeLen: 9.5 * scaleRes },
    ];
    var ocX = pos[0];
    var ocY = pos[1] + 1.0;
    var ocZ = pos[2];
    var cSphere = ocX * ocX + ocY * ocY + ocZ * ocZ - 1.0;

    var glints = [];
    var nodesInfo = {};
    for (var k = 0; k < nodeSpecs.length; k++) {
      var ns = nodeSpecs[k];
      var pr = projectPointFloat64([0.0, ns.yRp, 0.0], camSpec, W, H);
      var occluded = false;
      if (pr.inFront && pr.dist3d > 1e-6) {
        var dx = (0.0 - pos[0]) / pr.dist3d;
        var dy = (ns.yRp - pos[1]) / pr.dist3d;
        var dz = (0.0 - pos[2]) / pr.dist3d;
        var bSphere = ocX * dx + ocY * dy + ocZ * dz;
        var disc = bSphere * bSphere - cSphere;
        if (disc >= 0.0) {
          var tHit = -bSphere - Math.sqrt(disc);
          if (ns.yRp < 0.02) {
            // Surface anchor is occluded only when camera lies behind its tangent horizon plane
            if (pos[1] < -0.02 && tHit > 0.0 && tHit + 0.02 < pr.dist3d) {
              occluded = true;
            }
          } else if (tHit > 0.0 && tHit + 0.015 < pr.dist3d) {
            occluded = true;
          }
        }
      }
      var vis = Boolean(
        pr.inFront &&
        pr.z > 0.05 &&
        pr.sx >= -20.0 && pr.sx <= W + 20.0 &&
        pr.sy >= -20.0 && pr.sy <= H + 20.0 &&
        !occluded
      );
      glints.push(vis ? [pr.sx, pr.sy, ns.rCore, ns.spikeLen] : hiddenGlint.slice());
      nodesInfo[ns.id] = {
        yRp: ns.yRp,
        sx: pr.sx,
        sy: pr.sy,
        z: pr.z,
        visible: vis,
        occluded: occluded,
      };
    }

    return {
      drawGlobalTether: 1.0,
      hasSegment: hasSegment,
      p0Px: [p0x, p0y],
      p1Px: [p1x, p1y],
      sMinMax: [s0, s1],
      dMinMax: [d0, d1],
      tetherPxWidth: tetherPxWidth,
      sunOnRight: sunOnRight,
      glints: glints,
      nodes: nodesInfo,
    };
  }

  /**
   * Tier 1 Global L0 orbital push-in camera evaluator (normalized R_eq = 1.0 units).
   * Exact match to `build_and_render_h5.py` lines 1074-1093.
   */
  function evalTier1GlobalCamera(u01, specOverride) {
    var c0 = (specOverride && specOverride.start) ? specOverride.start : TIER1_DEFAULT_CAM.start;
    var c1 = (specOverride && specOverride.end) ? specOverride.end : TIER1_DEFAULT_CAM.end;
    var uRaw = clamp(typeof u01 === 'number' && isFinite(u01) ? u01 : 0.0, 0.0, 1.0);
    var u = smoothstep01(uRaw);

    var az0 = Math.atan2(c0.pos[0], c0.pos[2]);
    var az1 = Math.atan2(c1.pos[0], c1.pos[2]);
    var r0 = Math.hypot(c0.pos[0], c0.pos[2]);
    var r1 = Math.hypot(c1.pos[0], c1.pos[2]);

    var rXz = Math.exp(lerp(Math.log(r0), Math.log(r1), u));
    var az = lerp(az0, az1, u);
    var eyeY = lerp(c0.pos[1], c1.pos[1], u);
    var pos = [rXz * Math.sin(az), eyeY, rXz * Math.cos(az)];
    var tgt = lerpVec(c0.tgt, c1.tgt, u);
    var fov = lerp(c0.fov_v_deg, c1.fov_v_deg, u);
    var up = [0.0, 1.0, 0.0];

    var distRp = Math.hypot(pos[0], pos[1] + 1.0, pos[2]);
    return {
      pos: pos,
      tgt: tgt,
      up: up,
      fov_v_deg: fov,
      eye: pos,
      target: tgt,
      position_world_m: pos,
      target_world_m: tgt,
      up_world: up,
      vertical_fov_deg: fov,
      uRaw: uRaw,
      uSmooth: u,
      radiusXzRp: rXz,
      azimuthDeg: az * RAD2DEG,
      distRp: distRp,
      altKm: (distRp - 1.0) * PLANET_R_EQ_KM,
    };
  }

  /**
   * Tier 2 Mid-Orbit physical 10-segment approach camera evaluator (meters, h = 842 km).
   * Exact match to `build_and_render_h5.py` lines 1108-1122:
   *   D = 2400 -> 840.7 m (log r_xz), az = 24.67 deg,
   *   eye_y = 193 + r_xz * tan(17.31 deg), tgt = [0, 193, 0], fov = 41.3 deg.
   */
  function evalTier2ApproachCamera(u01, specOverride) {
    var cfg = specOverride || TIER2_DEFAULT_CAM;
    var rStart = (typeof cfg.rStartM === 'number') ? cfg.rStartM : TIER2_DEFAULT_CAM.rStartM;
    var rEnd = (typeof cfg.rEndM === 'number') ? cfg.rEndM : TIER2_DEFAULT_CAM.rEndM;
    var azDeg = (typeof cfg.azimuthDeg === 'number') ? cfg.azimuthDeg : TIER2_DEFAULT_CAM.azimuthDeg;
    var pitchDownDeg = (typeof cfg.pitchDownDeg === 'number') ? cfg.pitchDownDeg : TIER2_DEFAULT_CAM.pitchDownDeg;
    var tgt = cfg.tgt ? [cfg.tgt[0], cfg.tgt[1], cfg.tgt[2]] : [0.0, 193.0, 0.0];
    var fov = (typeof cfg.fov_v_deg === 'number') ? cfg.fov_v_deg : TIER2_DEFAULT_CAM.fov_v_deg;

    var uRaw = clamp(typeof u01 === 'number' && isFinite(u01) ? u01 : 0.0, 0.0, 1.0);
    var u = smoothstep01(uRaw);

    var rXz = Math.exp(lerp(Math.log(rStart), Math.log(rEnd), u));
    var azRad = azDeg * DEG2RAD;
    var eyeY = tgt[1] + rXz * Math.tan(pitchDownDeg * DEG2RAD);
    var pos = [rXz * Math.sin(azRad), eyeY, rXz * Math.cos(azRad)];
    var up = [0.0, 1.0, 0.0];

    return {
      pos: pos,
      tgt: tgt,
      up: up,
      fov_v_deg: fov,
      eye: pos,
      target: tgt,
      position_world_m: pos,
      target_world_m: tgt,
      up_world: up,
      vertical_fov_deg: fov,
      near_m: 1.0,
      far_m: 20000.0,
      uRaw: uRaw,
      uSmooth: u,
      radiusXzM: rXz,
      azimuthDeg: azDeg,
      pitchDeg: -pitchDownDeg,
    };
  }

  /**
   * Solve for the raw Tier 2 parameter `u01 in [0, 1]` that yields a target `radiusXzM`.
   */
  function tier2UForRadius(targetRadiusM, specOverride) {
    var cfg = specOverride || TIER2_DEFAULT_CAM;
    var rStart = (typeof cfg.rStartM === 'number') ? cfg.rStartM : TIER2_DEFAULT_CAM.rStartM;
    var rEnd = (typeof cfg.rEndM === 'number') ? cfg.rEndM : TIER2_DEFAULT_CAM.rEndM;
    var r = clamp(Number(targetRadiusM), Math.min(rStart, rEnd), Math.max(rStart, rEnd));
    var uSmooth = (Math.log(r) - Math.log(rStart)) / (Math.log(rEnd) - Math.log(rStart));
    return invSmoothstep01(uSmooth);
  }

  function tier2UForPreset(presetName) {
    var key = String(presetName || '').trim().toLowerCase();
    if (key === 'start_2400m' || key === '2400' || key === '2400m' || key === 'start') {
      return 0.0;
    }
    if (key === 'end_841m' || key === '841' || key === '841m' || key === '840.7m' || key === 'end') {
      return 1.0;
    }
    // key_1800m (exact H5 Shot 2 static keyframe D = 1800 m -> [751.5, 754.0, 1635.5])
    return tier2UForRadius(1800.0);
  }

  /**
   * Compute Tier 2 tether readability metrics and XZ display scale factor:
   *   - Returns `1.0` in True Geometric mode or when `D <= 1,241 m` (physical 1.30 m tether >= 1.0 px at 720p).
   *   - Smoothly elevates ONLY `tether_core` XZ width to `1.95 * (H / 720)` px in Display-Enhanced mode
   *     for `D >= 1,500 m` (e.g. 2.826x at D = 1,800 m, 3.769x at D = 2,400 m), with C1 taper back to
   *     `1.0` at `D <= 1,241 m` so Cut 2 (`D = 840.7 m`) hands off to H4d at exact 1.0x geometry.
   */
  function computeTier2TetherMetrics(camPos, fovDeg, height, displayEnhanced) {
    var H = Math.max(1, Number(height) || 720);
    var fov = (typeof fovDeg === 'number' && isFinite(fovDeg)) ? fovDeg : TIER2_DEFAULT_CAM.fov_v_deg;
    var rXz = Math.hypot(Number(camPos[0]), Number(camPos[2]));
    var tanH = Math.tan(fov * DEG2RAD * 0.5);
    var pxPerM = H / (2.0 * Math.max(rXz, 1e-3) * tanH);
    var trueTetherPx = TETHER_PHYSICAL_WIDTH_M * pxPerM;
    var targetPx = 1.95 * (H / 720.0);

    var scaleXZ = 1.0;
    if (displayEnhanced && rXz > TETHER_1PX_THRESHOLD_M && trueTetherPx < targetPx) {
      var rawScale = Math.max(1.0, targetPx / Math.max(trueTetherPx, 0.05));
      var taper = smoothstep01((rXz - TETHER_1PX_THRESHOLD_M) / (TETHER_ENHANCE_FULL_M - TETHER_1PX_THRESHOLD_M));
      scaleXZ = 1.0 + (rawScale - 1.0) * taper;
    }

    return {
      scaleXZ: scaleXZ,
      trueTetherPx: trueTetherPx,
      effectiveTetherPx: trueTetherPx * scaleXZ,
      targetPx: targetPx,
      rXzM: rXz,
      enhanced: scaleXZ > 1.001,
    };
  }

  function computeTier2TetherScaleXZ(camPos, fovDeg, height, displayEnhanced) {
    return computeTier2TetherMetrics(camPos, fovDeg, height, displayEnhanced).scaleXZ;
  }

  /**
   * Apply interactive user orbit/zoom offsets (`dYawRad`, `dPitchRad`, `zoomScale`)
   * around a Tier 1 or Tier 2 camera's target point in float64.
   */
  function applyOrbitToCameraSpec(camSpec, orbitOverride) {
    if (!orbitOverride || !orbitOverride.active) {
      return camSpec;
    }
    var pos = camSpec.pos || camSpec.eye;
    var tgt = camSpec.tgt || camSpec.target;
    var rx = pos[0] - tgt[0];
    var ry = pos[1] - tgt[1];
    var rz = pos[2] - tgt[2];
    var r0 = Math.max(1e-4, Math.sqrt(rx * rx + ry * ry + rz * rz));
    var baseYaw = Math.atan2(rx, rz);
    var basePitch = Math.asin(clamp(ry / r0, -0.999, 0.999));

    var r = r0 * clamp(orbitOverride.zoomScale || 1.0, 0.15, 4.0);
    var yaw = baseYaw + (orbitOverride.dYawRad || 0.0);
    var pitch = clamp(basePitch + (orbitOverride.dPitchRad || 0.0), -1.48, 1.48);
    var cosP = Math.cos(pitch);
    var newPos = [
      tgt[0] + r * cosP * Math.sin(yaw),
      tgt[1] + r * Math.sin(pitch),
      tgt[2] + r * cosP * Math.cos(yaw),
    ];

    return Object.assign({}, camSpec, {
      pos: newPos,
      eye: newPos,
      position_world_m: newPos,
      tgt: [tgt[0], tgt[1], tgt[2]],
      target: [tgt[0], tgt[1], tgt[2]],
      target_world_m: [tgt[0], tgt[1], tgt[2]],
      radiusXzM: Math.hypot(newPos[0], newPos[2]),
      radiusXzRp: Math.hypot(newPos[0], newPos[2]),
    });
  }

  /**
   * Unified 14.20 s multi-scale Auto-Demo Route mapping (426 frames @ 30 fps):
   *   - [0.00, 2.80): tier1_global,   tierU = demoT / 2.80,            localT = 1.0
   *   - [2.80, 5.20): tier2_approach, tierU = (demoT - 2.80) / 2.40,   localT = 1.0
   *   - [5.20, 14.20]: tier3_local,   tierU = (demoT - 5.20) / 9.0,    localT = min(10.0, 1.0 + (demoT - 5.20))
   *     * demoT = 9.40 s  -> localT = 5.20 s (H5 offline reel end / post-ring reveal)
   *     * demoT = 13.40 s -> localT = 9.20 s (H4d clamped arrival stop)
   *     * demoT = 13.40..14.20 s -> stationary docked hold
   */
  function evalAutoDemoMapping(demoT) {
    var t = clamp(typeof demoT === 'number' && isFinite(demoT) ? demoT : 0.0, 0.0, AUTO_DEMO_DURATION_S);
    if (t < AUTO_DEMO_CUT1_S) {
      return {
        demoT: t,
        totalDurationS: AUTO_DEMO_DURATION_S,
        tier: 'tier1_global',
        tierIndex: 1,
        tierU: clamp(t / AUTO_DEMO_CUT1_S, 0.0, 1.0),
        localT: 1.0,
        segmentLabel: 'Tier 1 · Global L0 Panorama',
      };
    }
    if (t < AUTO_DEMO_CUT2_S) {
      return {
        demoT: t,
        totalDurationS: AUTO_DEMO_DURATION_S,
        tier: 'tier2_approach',
        tierIndex: 2,
        tierU: clamp((t - AUTO_DEMO_CUT1_S) / (AUTO_DEMO_CUT2_S - AUTO_DEMO_CUT1_S), 0.0, 1.0),
        localT: 1.0,
        segmentLabel: 'Tier 2 · Mid-Orbit Approach (2.4 → 0.84 km)',
      };
    }
    var localT = Math.min(10.0, 1.0 + (t - AUTO_DEMO_CUT2_S));
    return {
      demoT: t,
      totalDurationS: AUTO_DEMO_DURATION_S,
      tier: 'tier3_local',
      tierIndex: 3,
      tierU: clamp((t - AUTO_DEMO_CUT2_S) / (AUTO_DEMO_DURATION_S - AUTO_DEMO_CUT2_S), 0.0, 1.0),
      localT: localT,
      segmentLabel: localT >= 9.20
        ? 'Tier 3 · Docked Arrival Hold (H4d)'
        : 'Tier 3 · Local Ring-0 Crossing (H4d)',
    };
  }

  return {
    PLANET_R_EQ_KM: PLANET_R_EQ_KM,
    PLANET_R_EQ_M: PLANET_R_EQ_M,
    LEO_ALT_KM: LEO_ALT_KM,
    LEO_ALT_M: LEO_ALT_M,
    GEO_ALT_KM: GEO_ALT_KM,
    CW_ALT_KM: CW_ALT_KM,
    Y_ANCHOR_RP: Y_ANCHOR_RP,
    Y_LEO_RP: Y_LEO_RP,
    Y_GEO_RP: Y_GEO_RP,
    Y_CW_RP: Y_CW_RP,
    TIER1_PLANET_CENTER_RP: TIER1_PLANET_CENTER_RP,
    TIER1_PLANET_RADIUS_RP: TIER1_PLANET_RADIUS_RP,
    TIER2_PLANET_CENTER_M: TIER2_PLANET_CENTER_M,
    TIER2_PLANET_RADIUS_M: TIER2_PLANET_RADIUS_M,
    DEFAULT_ANCHOR_OUT_SF: DEFAULT_ANCHOR_OUT_SF,
    DEFAULT_SPIN_AXIS_SF: DEFAULT_SPIN_AXIS_SF,
    DEFAULT_ANCHOR_LON_DEG: DEFAULT_ANCHOR_LON_DEG,
    DEFAULT_SUN_DIR_WORLD: DEFAULT_SUN_DIR_WORLD,
    AUTO_DEMO_CUT1_S: AUTO_DEMO_CUT1_S,
    AUTO_DEMO_CUT2_S: AUTO_DEMO_CUT2_S,
    AUTO_DEMO_H5_END_S: AUTO_DEMO_H5_END_S,
    AUTO_DEMO_DOCK_STOP_S: AUTO_DEMO_DOCK_STOP_S,
    AUTO_DEMO_DURATION_S: AUTO_DEMO_DURATION_S,
    TIER1_DEFAULT_CAM: TIER1_DEFAULT_CAM,
    TIER2_DEFAULT_CAM: TIER2_DEFAULT_CAM,
    TETHER_PHYSICAL_WIDTH_M: TETHER_PHYSICAL_WIDTH_M,
    TETHER_1PX_THRESHOLD_M: TETHER_1PX_THRESHOLD_M,

    clamp: clamp,
    smoothstep01: smoothstep01,
    invSmoothstep01: invSmoothstep01,
    lerp: lerp,
    lerpVec: lerpVec,
    mat3MulVec3ColMajor: mat3MulVec3ColMajor,

    buildEquatorialPlanetBasis: buildEquatorialPlanetBasis,
    buildH4bLocalBasis: buildH4bLocalBasis,
    computeRelativePlanetUniforms: computeRelativePlanetUniforms,
    extractCameraVectors: extractCameraVectors,
    projectPointFloat64: projectPointFloat64,
    computeGlobalTetherOverlayUniforms: computeGlobalTetherOverlayUniforms,
    evalTier1GlobalCamera: evalTier1GlobalCamera,
    evalTier2ApproachCamera: evalTier2ApproachCamera,
    tier2UForRadius: tier2UForRadius,
    tier2UForPreset: tier2UForPreset,
    computeTier2TetherMetrics: computeTier2TetherMetrics,
    computeTier2TetherScaleXZ: computeTier2TetherScaleXZ,
    applyOrbitToCameraSpec: applyOrbitToCameraSpec,
    evalAutoDemoMapping: evalAutoDemoMapping,
  };
});
