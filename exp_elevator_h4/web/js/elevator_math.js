/**
 * Starfire Experiment H4 (T8) — Orbital Space Elevator First Segment
 * Right-Handed WebGL2 Column-Major 3D Math, Shadow Light Projection,
 * Deterministic C2 Quintic Single-Trip Kinematic Solver, and Modular Assembly Builder.
 *
 * Coordinate Conventions (aligned with CONCEPT_DECISIONS.md, elevator_spec.json & H1 station_math.js):
 * - Right-handed 3D world space in meters:
 *     +X = rail symmetry axis (starboard +X / port -X)
 *     +Y = outbound orbital axis (up along continuous tether)
 *     +Z = open viewing bay (toward primary observation cameras)
 * - Column-major WebGL2 mat4 (Float32Array(16)) and mat3 (Float32Array(9))
 * - WebGL2 camera view space: +X = right, +Y = upOrtho, -Z = forward
 * - Right-hand-rule no-slip guide rollers (R_wheel = 0.70 m on |x| = 3.800 m):
 *     wheelRadRight = -s(t) / R_wheel
 *     wheelRadLeft  = +s(t) / R_wheel
 *
 * UMD module: exposes window.ElevatorMath in browsers and module.exports in Node.js.
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.ElevatorMath = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var DEG2RAD = Math.PI / 180.0;
  var RAD2DEG = 180.0 / Math.PI;
  var TWO_PI = Math.PI * 2.0;
  var EPS = 1e-12;

  // Canonical H4 metric geometry & kinematic defaults (CONCEPT_DECISIONS.md & elevator_spec.json)
  var DEFAULTS = {
    segmentLengthM: 48.0,
    baseY: -48.0,
    railWorkfaceX: 3.80,
    railOuterX: 4.75,
    railBrakeCheekZ: 0.85,
    wheelRadiusM: 0.70,
    rollerAxleX: 3.10,
    rollerAxleY: 4.20,
    brakeOpenGapM: 0.22,
    brakePadCenterX: 4.15,
    brakeStationYOffsets: [-1.60, 1.60],
    ringBoreRadiusM: 6.20,
    ringOuterRadiusM: 12.40,
    ringHalfHeightM: 3.40,
    ceShrunkRingBoreRadiusM: 3.60,
    ceMisalignedDxM: 0.65,
    ceMisalignedTiltDeg: 3.5,
    climberHalfLengthM: 7.0,
    climberMarginM: 0.5,
    jointEndpointTolM: 0.005,
    jointTangentTolDeg: 0.10,
    duration_s: 10.0,
    fps: 30,
    startHold_s: 0.40,
    endHold_s: 0.80,
    accelDur: 2.6,
    decelDur: 2.6,
    defaultStartY: -28.0,
    defaultTargetY: 28.0
  };

  var DEFAULT_ROLLERS = [
    { id: 'roller_negX_lower', side_x: -1, pos_m: [-3.10, -4.20, 0.0], spin_sign: 1.0 },
    { id: 'roller_negX_upper', side_x: -1, pos_m: [-3.10, 4.20, 0.0], spin_sign: 1.0 },
    { id: 'roller_posX_lower', side_x: 1, pos_m: [3.10, -4.20, 0.0], spin_sign: -1.0 },
    { id: 'roller_posX_upper', side_x: 1, pos_m: [3.10, 4.20, 0.0], spin_sign: -1.0 }
  ];

  var DEFAULT_BRAKE_PADS = [
    { id: 'brake_negX_lower_posZ', side_x: -1, y_m: -1.60, cheek_z: 1, x_m: -4.15, rot_y_rad: 0.0 },
    { id: 'brake_negX_lower_negZ', side_x: -1, y_m: -1.60, cheek_z: -1, x_m: -4.15, rot_y_rad: Math.PI },
    { id: 'brake_negX_upper_posZ', side_x: -1, y_m: 1.60, cheek_z: 1, x_m: -4.15, rot_y_rad: 0.0 },
    { id: 'brake_negX_upper_negZ', side_x: -1, y_m: 1.60, cheek_z: -1, x_m: -4.15, rot_y_rad: Math.PI },
    { id: 'brake_posX_lower_posZ', side_x: 1, y_m: -1.60, cheek_z: 1, x_m: 4.15, rot_y_rad: 0.0 },
    { id: 'brake_posX_lower_negZ', side_x: 1, y_m: -1.60, cheek_z: -1, x_m: 4.15, rot_y_rad: Math.PI },
    { id: 'brake_posX_upper_posZ', side_x: 1, y_m: 1.60, cheek_z: 1, x_m: 4.15, rot_y_rad: 0.0 },
    { id: 'brake_posX_upper_negZ', side_x: 1, y_m: 1.60, cheek_z: -1, x_m: 4.15, rot_y_rad: Math.PI }
  ];

  // =========================================================================
  // 1. Vector3 Math (Right-Handed, Immutable 3-Tuple Returns)
  // =========================================================================

  function vec3Len(v) {
    var x = v[0], y = v[1], z = v[2];
    return Math.sqrt(x * x + y * y + z * z);
  }

  function vec3Normalize(v) {
    var x = v[0], y = v[1], z = v[2];
    var len = Math.sqrt(x * x + y * y + z * z);
    if (len < EPS) {
      return [0.0, 0.0, 0.0];
    }
    var inv = 1.0 / len;
    return [x * inv, y * inv, z * inv];
  }

  function vec3Sub(a, b) {
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  }

  function vec3Add(a, b) {
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  }

  function vec3Scale(v, s) {
    return [v[0] * s, v[1] * s, v[2] * s];
  }

  function vec3Neg(v) {
    return [-v[0], -v[1], -v[2]];
  }

  function vec3Dot(a, b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  }

  function vec3Cross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0]
    ];
  }

  function vec3Dist(a, b) {
    var dx = a[0] - b[0];
    var dy = a[1] - b[1];
    var dz = a[2] - b[2];
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }

  function vec3Lerp(a, b, t) {
    return [
      a[0] + (b[0] - a[0]) * t,
      a[1] + (b[1] - a[1]) * t,
      a[2] + (b[2] - a[2]) * t
    ];
  }

  function clamp(v, lo, hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
  }

  // =========================================================================
  // 2. Column-Major WebGL2 Mat4 & Mat3 Math
  // =========================================================================

  function mat4Identity() {
    var out = new Float32Array(16);
    out[0] = 1.0;
    out[5] = 1.0;
    out[10] = 1.0;
    out[15] = 1.0;
    return out;
  }

  function mat4Clone(m) {
    return new Float32Array(m);
  }

  /**
   * Column-major matrix multiplication: out = a * b.
   * Element at (row r, col c) is stored at index c * 4 + r.
   */
  function mat4Mul(a, b) {
    var out = new Float32Array(16);
    var a00 = a[0],  a10 = a[1],  a20 = a[2],  a30 = a[3];
    var a01 = a[4],  a11 = a[5],  a21 = a[6],  a31 = a[7];
    var a02 = a[8],  a12 = a[9],  a22 = a[10], a32 = a[11];
    var a03 = a[12], a13 = a[13], a23 = a[14], a33 = a[15];

    for (var col = 0; col < 4; col++) {
      var off = col * 4;
      var b0 = b[off];
      var b1 = b[off + 1];
      var b2 = b[off + 2];
      var b3 = b[off + 3];
      out[off]     = a00 * b0 + a01 * b1 + a02 * b2 + a03 * b3;
      out[off + 1] = a10 * b0 + a11 * b1 + a12 * b2 + a13 * b3;
      out[off + 2] = a20 * b0 + a21 * b1 + a22 * b2 + a23 * b3;
      out[off + 3] = a30 * b0 + a31 * b1 + a32 * b2 + a33 * b3;
    }
    return out;
  }

  /**
   * Standard right-handed WebGL2 perspective projection (NDC z in [-1, +1]).
   * Camera looks down -Z in view space.
   */
  function mat4Perspective(vfovDeg, aspect, near, far) {
    var out = new Float32Array(16);
    var f = 1.0 / Math.tan((vfovDeg * DEG2RAD) * 0.5);
    var nf = 1.0 / (near - far);

    out[0] = f / aspect;
    out[5] = f;
    out[10] = (far + near) * nf;
    out[11] = -1.0;
    out[14] = (2.0 * far * near) * nf;
    out[15] = 0.0;
    return out;
  }

  /**
   * Standard right-handed WebGL2 orthographic projection (NDC x,y,z in [-1, +1]).
   * Maps view-space z in [-near, -far] to NDC z in [-1, +1].
   */
  function mat4Ortho(left, right, bottom, top, near, far) {
    var out = new Float32Array(16);
    var lr = 1.0 / (right - left);
    var bt = 1.0 / (top - bottom);
    var nf = 1.0 / (far - near);

    out[0] = 2.0 * lr;
    out[5] = 2.0 * bt;
    out[10] = -2.0 * nf;
    out[12] = -(right + left) * lr;
    out[13] = -(top + bottom) * bt;
    out[14] = -(far + near) * nf;
    out[15] = 1.0;
    return out;
  }

  function buildOrthonormalCameraAxes(eye, target, upHint) {
    var upIn = upHint || [0.0, 1.0, 0.0];
    var forward = vec3Normalize(vec3Sub(target, eye));
    if (vec3Len(forward) < EPS) {
      forward = [0.0, 0.0, -1.0];
    }

    var rightRaw = vec3Cross(forward, upIn);
    if (vec3Len(rightRaw) < 1e-8) {
      var altUp = Math.abs(forward[1]) < 0.9 ? [0.0, 1.0, 0.0] : [0.0, 0.0, -1.0];
      rightRaw = vec3Cross(forward, altUp);
    }
    var right = vec3Normalize(rightRaw);
    var upOrtho = vec3Normalize(vec3Cross(right, forward));
    return {
      forward: forward,
      right: right,
      upOrtho: upOrtho
    };
  }

  /**
   * Right-handed lookAt view matrix (World -> Camera View Space).
   * In view space: +X = right, +Y = upOrtho, +Z = -forward (camera looks down -Z).
   */
  function mat4LookAt(eye, target, up) {
    var axes = buildOrthonormalCameraAxes(eye, target, up);
    var r = axes.right;
    var u = axes.upOrtho;
    var f = axes.forward;

    var out = new Float32Array(16);
    out[0] = r[0];  out[1] = u[0];  out[2] = -f[0];  out[3] = 0.0;
    out[4] = r[1];  out[5] = u[1];  out[6] = -f[1];  out[7] = 0.0;
    out[8] = r[2];  out[9] = u[2];  out[10] = -f[2]; out[11] = 0.0;
    out[12] = -vec3Dot(r, eye);
    out[13] = -vec3Dot(u, eye);
    out[14] = vec3Dot(f, eye);
    out[15] = 1.0;
    return out;
  }

  /**
   * Translation matrix. Accepts either mat4FromTranslation([x, y, z]) or mat4FromTranslation(x, y, z).
   */
  function mat4FromTranslation(t, y, z) {
    var out = mat4Identity();
    if (Array.isArray(t) || (t && typeof t.length === 'number')) {
      out[12] = t[0] || 0.0;
      out[13] = t[1] || 0.0;
      out[14] = t[2] || 0.0;
    } else {
      out[12] = t || 0.0;
      out[13] = y || 0.0;
      out[14] = z || 0.0;
    }
    return out;
  }

  function mat4FromScale(s, sy, sz) {
    var out = mat4Identity();
    if (Array.isArray(s) || (s && typeof s.length === 'number')) {
      out[0] = s[0];
      out[5] = s[1];
      out[10] = s[2];
    } else if (typeof sy === 'number') {
      out[0] = s;
      out[5] = sy;
      out[10] = typeof sz === 'number' ? sz : s;
    } else {
      out[0] = s;
      out[5] = s;
      out[10] = s;
    }
    return out;
  }

  function mat4FromRotationX(rad) {
    var c = Math.cos(rad);
    var s = Math.sin(rad);
    var out = mat4Identity();
    out[5] = c;
    out[6] = s;
    out[9] = -s;
    out[10] = c;
    return out;
  }

  function mat4FromRotationY(rad) {
    var c = Math.cos(rad);
    var s = Math.sin(rad);
    var out = mat4Identity();
    out[0] = c;
    out[2] = -s;
    out[8] = s;
    out[10] = c;
    return out;
  }

  function mat4FromRotationZ(rad) {
    var c = Math.cos(rad);
    var s = Math.sin(rad);
    var out = mat4Identity();
    out[0] = c;
    out[1] = s;
    out[4] = -s;
    out[5] = c;
    return out;
  }

  function mat4FromEulerYXZ(yawDeg, pitchDeg, rollDeg) {
    var y = yawDeg * DEG2RAD;
    var x = pitchDeg * DEG2RAD;
    var z = rollDeg * DEG2RAD;

    var cy = Math.cos(y), sy = Math.sin(y);
    var cx = Math.cos(x), sx = Math.sin(x);
    var cz = Math.cos(z), sz = Math.sin(z);

    var out = new Float32Array(16);
    out[0] = cy * cz + sy * sx * sz;
    out[1] = cx * sz;
    out[2] = -sy * cz + cy * sx * sz;
    out[3] = 0.0;

    out[4] = -cy * sz + sy * sx * cz;
    out[5] = cx * cz;
    out[6] = sy * sz + cy * sx * cz;
    out[7] = 0.0;

    out[8] = sy * cx;
    out[9] = -sx;
    out[10] = cy * cx;
    out[11] = 0.0;

    out[12] = 0.0;
    out[13] = 0.0;
    out[14] = 0.0;
    out[15] = 1.0;
    return out;
  }

  function mat4InvertRigid(m) {
    var out = new Float32Array(16);
    var r00 = m[0], r10 = m[1], r20 = m[2];
    var r01 = m[4], r11 = m[5], r21 = m[6];
    var r02 = m[8], r12 = m[9], r22 = m[10];
    var tx = m[12], ty = m[13], tz = m[14];

    out[0] = r00; out[1] = r01; out[2] = r02; out[3] = 0.0;
    out[4] = r10; out[5] = r11; out[6] = r12; out[7] = 0.0;
    out[8] = r20; out[9] = r21; out[10] = r22; out[11] = 0.0;

    out[12] = -(r00 * tx + r10 * ty + r20 * tz);
    out[13] = -(r01 * tx + r11 * ty + r21 * tz);
    out[14] = -(r02 * tx + r12 * ty + r22 * tz);
    out[15] = 1.0;
    return out;
  }

  /**
   * Column-major 3x3 normal matrix = inverse(transpose(upper3x3(m))) = cofactor(A) / det(A).
   */
  function mat3NormalFromMat4(m) {
    var c0 = [m[0], m[1], m[2]];
    var c1 = [m[4], m[5], m[6]];
    var c2 = [m[8], m[9], m[10]];

    var cof0 = vec3Cross(c1, c2);
    var cof1 = vec3Cross(c2, c0);
    var cof2 = vec3Cross(c0, c1);

    var det = vec3Dot(c0, cof0);
    var out = new Float32Array(9);
    if (Math.abs(det) < EPS) {
      out[0] = 1.0;
      out[4] = 1.0;
      out[8] = 1.0;
      return out;
    }

    var invDet = 1.0 / det;
    out[0] = cof0[0] * invDet; out[1] = cof0[1] * invDet; out[2] = cof0[2] * invDet;
    out[3] = cof1[0] * invDet; out[4] = cof1[1] * invDet; out[5] = cof1[2] * invDet;
    out[6] = cof2[0] * invDet; out[7] = cof2[1] * invDet; out[8] = cof2[2] * invDet;
    return out;
  }

  function mat4TransformPoint(m, p) {
    var x = p[0], y = p[1], z = p[2];
    var w = m[3] * x + m[7] * y + m[11] * z + m[15];
    var invW = Math.abs(w) > EPS ? (1.0 / w) : 1.0;
    return [
      (m[0] * x + m[4] * y + m[8] * z + m[12]) * invW,
      (m[1] * x + m[5] * y + m[9] * z + m[13]) * invW,
      (m[2] * x + m[6] * y + m[10] * z + m[14]) * invW
    ];
  }

  function mat4TransformDir(m, d) {
    var x = d[0], y = d[1], z = d[2];
    return [
      m[0] * x + m[4] * y + m[8] * z,
      m[1] * x + m[5] * y + m[9] * z,
      m[2] * x + m[6] * y + m[10] * z
    ];
  }

  function mat3MulVec3(m3, v) {
    var x = v[0], y = v[1], z = v[2];
    return [
      m3[0] * x + m3[3] * y + m3[6] * z,
      m3[1] * x + m3[4] * y + m3[7] * z,
      m3[2] * x + m3[5] * y + m3[8] * z
    ];
  }

  // =========================================================================
  // 3. Camera Basis, Projection, Planet Ray-Sphere & Shadow Light Projection
  // =========================================================================

  function extractCameraVectors(camSpec) {
    var c = camSpec || {};
    var eyeSrc = c.position_world_m || c.eye || c.position || [112.0, 34.0, 172.0];
    var targetSrc = c.target_world_m || c.target || [0.0, 14.0, 0.0];
    var upSrc = c.up_world || c.up || [0.0, 1.0, 0.0];
    return {
      eye: [eyeSrc[0], eyeSrc[1], eyeSrc[2]],
      target: [targetSrc[0], targetSrc[1], targetSrc[2]],
      up: [upSrc[0], upSrc[1], upSrc[2]]
    };
  }

  /**
   * Resolves a camera preset for a given climber world Y (supporting dynamic_tracking presets
   * like cam_roller_macro that follow climber_y).
   */
  function resolveCameraForClimber(camSpec, climberY) {
    if (!camSpec || !camSpec.follow_climber || !camSpec.dynamic_tracking) {
      return camSpec;
    }
    var y = (typeof climberY === 'number' && isFinite(climberY)) ? climberY : 0.0;
    var tr = camSpec.dynamic_tracking;
    var pOff = tr.position_offset_m || [12.8, 2.0, 13.2];
    var tOff = tr.target_offset_m || [2.6, 0.4, 0.0];
    return Object.assign({}, camSpec, {
      position_world_m: [pOff[0], y + pOff[1], pOff[2]],
      target_world_m: [tOff[0], y + tOff[1], tOff[2]]
    });
  }

  function getCameraBasis(camSpec) {
    var vecs = extractCameraVectors(camSpec);
    var axes = buildOrthonormalCameraAxes(vecs.eye, vecs.target, vecs.up);
    var viewMat = mat4LookAt(vecs.eye, vecs.target, vecs.up);

    var rotWorldToView3 = new Float32Array([
      viewMat[0], viewMat[1], viewMat[2],
      viewMat[4], viewMat[5], viewMat[6],
      viewMat[8], viewMat[9], viewMat[10]
    ]);

    return {
      eye: vecs.eye,
      target: vecs.target,
      up: vecs.up,
      forward: axes.forward,
      right: axes.right,
      upOrtho: axes.upOrtho,
      viewMat: viewMat,
      rotWorldToView3: rotWorldToView3
    };
  }

  function worldDirToCameraView(dirWorld, camBasis) {
    var basis = (camBasis && camBasis.right && camBasis.upOrtho && camBasis.forward)
      ? camBasis
      : getCameraBasis(camBasis);
    return [
      vec3Dot(dirWorld, basis.right),
      vec3Dot(dirWorld, basis.upOrtho),
      -vec3Dot(dirWorld, basis.forward)
    ];
  }

  function worldToPlanetFixed(nWorld, tilt, rotY) {
    var ct = Math.cos(tilt);
    var st = Math.sin(tilt);
    var tx = nWorld[0];
    var ty = nWorld[1] * ct + nWorld[2] * st;
    var tz = -nWorld[1] * st + nWorld[2] * ct;

    var cr = Math.cos(rotY);
    var sr = Math.sin(rotY);
    return [
      tx * cr - tz * sr,
      ty,
      tx * sr + tz * cr
    ];
  }

  function planetFixedToWorld(sn, tilt, rotY) {
    var cr = Math.cos(rotY);
    var sr = Math.sin(rotY);
    var tx = sn[0] * cr + sn[2] * sr;
    var ty = sn[1];
    var tz = -sn[0] * sr + sn[2] * cr;

    var ct = Math.cos(tilt);
    var st = Math.sin(tilt);
    return [
      tx,
      ty * ct - tz * st,
      ty * st + tz * ct
    ];
  }

  function raySphereIntersect(ro, rd, center, radius) {
    var d = vec3Normalize(rd);
    if (vec3Len(d) < EPS || radius <= 0.0) {
      return { hit: false, tNear: Infinity, tFar: Infinity, hitPoint: null, hitNormal: null };
    }
    var oc = vec3Sub(ro, center);
    var b = vec3Dot(oc, d);
    var c = vec3Dot(oc, oc) - radius * radius;
    var disc = b * b - c;
    if (disc < 0.0) {
      return { hit: false, tNear: Infinity, tFar: Infinity, hitPoint: null, hitNormal: null };
    }
    var sqrtD = Math.sqrt(disc);
    var tNear = -b - sqrtD;
    var tFar = -b + sqrtD;
    if (tFar < 0.0) {
      return { hit: false, tNear: tNear, tFar: tFar, hitPoint: null, hitNormal: null };
    }
    var tHit = tNear >= 0.0 ? tNear : tFar;
    var hitPoint = vec3Add(ro, vec3Scale(d, tHit));
    var hitNormal = vec3Normalize(vec3Sub(hitPoint, center));
    return {
      hit: true,
      tNear: tNear,
      tFar: tFar,
      hitPoint: hitPoint,
      hitNormal: hitNormal
    };
  }

  /**
   * Builds full camera view, perspective projection, combined viewProj, and orthonormal basis.
   */
  function computeCameraProjectionMatrix(camSpec, aspect, spec) {
    var c = camSpec || {};
    var basis = getCameraBasis(c);
    var cams = (spec && spec.cameras) ? spec.cameras : {};
    var vfovDeg = (typeof c.vertical_fov_deg === 'number')
      ? c.vertical_fov_deg
      : (typeof c.fovDeg === 'number'
        ? c.fovDeg
        : (typeof cams.vertical_fov_deg === 'number'
          ? cams.vertical_fov_deg
          : (typeof cams.default_vertical_fov_deg === 'number' ? cams.default_vertical_fov_deg : 37.8)));
    var near = (typeof c.near_m === 'number')
      ? c.near_m
      : (typeof c.near === 'number'
        ? c.near
        : (typeof cams.near_m === 'number' ? cams.near_m : 2.0));
    var far = (typeof c.far_m === 'number')
      ? c.far_m
      : (typeof c.far === 'number'
        ? c.far
        : (typeof cams.far_m === 'number' ? cams.far_m : 16000.0));
    var asp = (typeof aspect === 'number' && isFinite(aspect) && aspect > 0)
      ? aspect
      : (typeof cams.aspect_ratio === 'number' ? cams.aspect_ratio : (16.0 / 9.0));

    var view = basis.viewMat;
    var proj = mat4Perspective(vfovDeg, asp, near, far);
    var viewProj = mat4Mul(proj, view);
    return {
      view: view,
      proj: proj,
      viewProj: viewProj,
      basis: basis,
      vfovDeg: vfovDeg,
      aspect: asp,
      near: near,
      far: far
    };
  }

  /**
   * Projects a 3D world-space point into 2D screen coordinates (top-left origin).
   * Returns { sx, sy, u, v, depth, ndcX, ndcY, visible } with zero NaNs even behind camera.
   */
  function projectWorldToScreen(ptWorld, camSpec, width, height, vfovDeg) {
    var src = (camSpec && camSpec.basis) ? camSpec.basis : camSpec;
    var basis = (src && src.right && src.upOrtho && src.forward && src.eye)
      ? src
      : getCameraBasis(src);
    var w = (typeof width === 'number' && width > 0) ? width : 1920.0;
    var h = (typeof height === 'number' && height > 0) ? height : 1080.0;
    var vfov = (typeof vfovDeg === 'number' && isFinite(vfovDeg))
      ? vfovDeg
      : (camSpec && typeof camSpec.vfovDeg === 'number'
        ? camSpec.vfovDeg
        : (camSpec && typeof camSpec.vertical_fov_deg === 'number' ? camSpec.vertical_fov_deg : 37.8));
    var near = (camSpec && typeof camSpec.near === 'number')
      ? camSpec.near
      : ((camSpec && typeof camSpec.near_m === 'number') ? camSpec.near_m : 2.0);
    var far = (camSpec && typeof camSpec.far === 'number')
      ? camSpec.far
      : ((camSpec && typeof camSpec.far_m === 'number') ? camSpec.far_m : 16000.0);

    var aspect = w / h;
    var rel = vec3Sub(ptWorld, basis.eye);
    var vx = vec3Dot(rel, basis.right);
    var vy = vec3Dot(rel, basis.upOrtho);
    var depth = vec3Dot(rel, basis.forward);

    if (depth <= 1e-6) {
      return {
        sx: w * 0.5,
        sy: h * 0.5,
        u: 0.5,
        v: 0.5,
        depth: depth,
        ndcX: 0.0,
        ndcY: 0.0,
        visible: false
      };
    }

    var f = 1.0 / Math.tan((vfov * DEG2RAD) * 0.5);
    var ndcX = (vx * (f / aspect)) / depth;
    var ndcY = (vy * f) / depth;
    var u = (ndcX + 1.0) * 0.5;
    var v = (1.0 - ndcY) * 0.5;
    var sx = u * w;
    var sy = v * h;

    var visible = (
      depth >= near &&
      depth <= far &&
      ndcX >= -1.0 && ndcX <= 1.0 &&
      ndcY >= -1.0 && ndcY <= 1.0
    );

    return {
      sx: sx,
      sy: sy,
      u: u,
      v: v,
      depth: depth,
      ndcX: ndcX,
      ndcY: ndcY,
      visible: visible
    };
  }

  /**
   * Builds a right-handed orthographic directional-light shadow matrix pair.
   * Convention: lightDirWorld points FROM scene TOWARD the sun (standard lighting L vector).
   */
  function buildLightViewProj(lightDirWorld, targetOrOpts, halfExtentArg, distanceArg, nearArg, farArg) {
    var L = vec3Normalize(lightDirWorld || [0.780146, 0.340064, 0.525098]);
    if (vec3Len(L) < EPS) {
      L = vec3Normalize([0.780146, 0.340064, 0.525098]);
    }

    var target = [0.0, 12.0, 0.0];
    var halfWidth = 42.0;
    var halfHeight = 96.0;
    var distance = 220.0;
    var near = 20.0;
    var far = 460.0;
    var left = null, right = null, bottom = null, top = null;
    var upHint = null;

    if (Array.isArray(targetOrOpts) || (targetOrOpts && typeof targetOrOpts.length === 'number')) {
      target = [targetOrOpts[0], targetOrOpts[1], targetOrOpts[2]];
      if (typeof halfExtentArg === 'number' && halfExtentArg > 0) {
        halfWidth = halfExtentArg;
        halfHeight = halfExtentArg;
      }
      if (typeof distanceArg === 'number' && distanceArg > 0) {
        distance = distanceArg;
      }
      if (typeof nearArg === 'number') near = nearArg;
      if (typeof farArg === 'number') far = farArg;
    } else if (targetOrOpts && typeof targetOrOpts === 'object') {
      var o = targetOrOpts;
      var tSrc = o.target || o.center || o.target_world_m;
      if (tSrc) target = [tSrc[0], tSrc[1], tSrc[2]];
      if (typeof o.halfExtent === 'number' && o.halfExtent > 0) {
        halfWidth = o.halfExtent;
        halfHeight = o.halfExtent;
      }
      if (typeof o.halfWidth === 'number' && o.halfWidth > 0) halfWidth = o.halfWidth;
      if (typeof o.halfHeight === 'number' && o.halfHeight > 0) halfHeight = o.halfHeight;
      if (typeof o.left === 'number') left = o.left;
      if (typeof o.right === 'number') right = o.right;
      if (typeof o.bottom === 'number') bottom = o.bottom;
      if (typeof o.top === 'number') top = o.top;
      if (typeof o.distance === 'number' && o.distance > 0) distance = o.distance;
      if (typeof o.near === 'number') near = o.near;
      if (typeof o.far === 'number') far = o.far;
      if (o.up) upHint = o.up;
    }

    if (left === null) left = -halfWidth;
    if (right === null) right = halfWidth;
    if (bottom === null) bottom = -halfHeight;
    if (top === null) top = halfHeight;

    if (!upHint) {
      upHint = Math.abs(L[1]) < 0.92 ? [0.0, 1.0, 0.0] : [0.0, 0.0, 1.0];
    }

    var eye = vec3Add(target, vec3Scale(L, distance));
    var basis = getCameraBasis({ eye: eye, target: target, up: upHint });
    var view = basis.viewMat;
    var proj = mat4Ortho(left, right, bottom, top, near, far);
    var viewProj = mat4Mul(proj, view);

    return {
      view: view,
      proj: proj,
      viewProj: viewProj,
      lightViewProj: viewProj,
      basis: basis,
      eye: eye,
      target: target,
      lightDir: L,
      left: left,
      right: right,
      bottom: bottom,
      top: top,
      near: near,
      far: far
    };
  }

  // =========================================================================
  // 4. Deterministic Metric Single-Trip Kinematic Profile Solver
  // =========================================================================

  /**
   * C2 quintic smootherstep S_5(u) on u in [0, 1]:
   *   S_5(0)=0, S_5(1)=1, S_5'(0)=S_5'(1)=0, S_5''(0)=S_5''(1)=0.
   * Exact antiderivative I_5(u) = 2.5 u^4 - 3 u^5 + u^6, with I_5(1) = 0.5 exactly.
   */
  function quinticStep(u) {
    var x = clamp(u, 0.0, 1.0);
    return x * x * x * (10.0 + x * (-15.0 + 6.0 * x));
  }

  function quinticStepDeriv(u) {
    var x = clamp(u, 0.0, 1.0);
    var omx = 1.0 - x;
    return 30.0 * x * x * omx * omx;
  }

  function quinticStepDeriv2(u) {
    var x = clamp(u, 0.0, 1.0);
    return 60.0 * x * (1.0 - x) * (1.0 - 2.0 * x);
  }

  function quinticStepIntegral(u) {
    var x = clamp(u, 0.0, 1.0);
    var x4 = x * x * x * x;
    return x4 * (2.5 + x * (-3.0 + x));
  }

  /**
   * Evaluates brake caliper clamp factor in [0, 1]:
   *   - 1.0 during start hold [0, 0.25]
   *   - Smooth C2 release 1.0 -> 0.0 over [0.25, 0.50]
   *   - 0.0 during accel & cruise [0.50, tStop - 1.4]
   *   - Smooth C2 engage 0.0 -> 1.0 over [tStop - 1.4, tStop]
   *   - 1.0 during arrived hold [tStop, duration_s]
   */
  function evalBrakeClamp(t, params) {
    if (Math.abs(params.deltaY) < 1e-12) {
      return 1.0;
    }
    var relStart = params.brakeReleaseStart;
    var relEnd = params.brakeReleaseEnd;
    var engStart = params.brakeEngageStart;
    var engEnd = params.brakeEngageEnd;

    if (t <= relStart + 1e-12) return 1.0;
    if (t < relEnd - 1e-12) {
      var uRel = (t - relStart) / Math.max(EPS, relEnd - relStart);
      return 1.0 - quinticStep(uRel);
    }
    if (t <= engStart + 1e-12) return 0.0;
    if (t < engEnd - 1e-12) {
      var uEng = (t - engStart) / Math.max(EPS, engEnd - engStart);
      return quinticStep(uEng);
    }
    return 1.0;
  }

  /**
   * Builds a deterministic C2 quintic S-curve single-trip kinematic profile
   * from yStart to yTarget with ZERO end-frame teleport (clamped at start/target holds).
   */
  function buildTripProfile(yStart, yTarget, opts) {
    var o = opts || {};
    var y0 = (typeof yStart === 'number' && isFinite(yStart)) ? yStart : DEFAULTS.defaultStartY;
    var y1 = (typeof yTarget === 'number' && isFinite(yTarget)) ? yTarget : DEFAULTS.defaultTargetY;
    var deltaY = y1 - y0;

    var duration_s = (typeof o.duration_s === 'number' && o.duration_s > 0) ? o.duration_s : DEFAULTS.duration_s;
    var fps = (typeof o.fps === 'number' && o.fps > 0) ? o.fps : DEFAULTS.fps;
    var startHold_s = (typeof o.startHold_s === 'number' && o.startHold_s >= 0) ? o.startHold_s : DEFAULTS.startHold_s;
    var endHold_s = (typeof o.endHold_s === 'number' && o.endHold_s >= 0) ? o.endHold_s : DEFAULTS.endHold_s;

    if (startHold_s + endHold_s >= duration_s - 0.1) {
      var holdScale = (duration_s * 0.25) / Math.max(EPS, startHold_s + endHold_s);
      startHold_s *= holdScale;
      endHold_s *= holdScale;
    }

    var tStart = startHold_s;
    var tStop = duration_s - endHold_s;
    var moveDur = tStop - tStart;

    var accelDur = (typeof o.accelDur === 'number' && o.accelDur > 0) ? o.accelDur : DEFAULTS.accelDur;
    var decelDur = (typeof o.decelDur === 'number' && o.decelDur > 0) ? o.decelDur : DEFAULTS.decelDur;

    if (accelDur + decelDur > moveDur) {
      var rampScale = moveDur / (accelDur + decelDur);
      accelDur *= rampScale;
      decelDur *= rampScale;
    }

    var cruiseDur = Math.max(0.0, moveDur - accelDur - decelDur);
    var tAccelEnd = tStart + accelDur;
    var tDecelStart = tStop - decelDur;

    var effectiveDur = 0.5 * accelDur + cruiseDur + 0.5 * decelDur;
    var vCruise = effectiveDur > EPS ? (deltaY / effectiveDur) : 0.0;
    var aMax = accelDur > EPS ? (Math.abs(vCruise) * 1.875 / accelDur) : 0.0;

    var wheelRadiusM = (typeof o.wheelRadiusM === 'number' && o.wheelRadiusM > 0)
      ? o.wheelRadiusM
      : DEFAULTS.wheelRadiusM;
    var railWorkfaceX = (typeof o.railWorkfaceX === 'number' && o.railWorkfaceX > 0)
      ? o.railWorkfaceX
      : DEFAULTS.railWorkfaceX;
    var railBrakeCheekZ = (typeof o.railBrakeCheekZ === 'number' && o.railBrakeCheekZ > 0)
      ? o.railBrakeCheekZ
      : DEFAULTS.railBrakeCheekZ;
    var brakeOpenGapM = (typeof o.brakeOpenGapM === 'number' && o.brakeOpenGapM >= 0)
      ? o.brakeOpenGapM
      : DEFAULTS.brakeOpenGapM;

    var brakeReleaseStart = (typeof o.brakeReleaseStart === 'number') ? o.brakeReleaseStart : Math.min(0.25, tStart);
    var brakeReleaseEnd = (typeof o.brakeReleaseEnd === 'number') ? o.brakeReleaseEnd : Math.min(0.50, tStop - 0.1);
    var brakeEngageLead = (typeof o.brakeEngageLead === 'number') ? o.brakeEngageLead : 1.40;
    var brakeEngageEnd = tStop;
    var brakeEngageStart = Math.max(brakeReleaseEnd, tStop - brakeEngageLead);

    var brakeParams = {
      deltaY: deltaY,
      brakeReleaseStart: brakeReleaseStart,
      brakeReleaseEnd: brakeReleaseEnd,
      brakeEngageStart: brakeEngageStart,
      brakeEngageEnd: brakeEngageEnd
    };

    var totalFrames = Math.round(duration_s * fps);
    var dAccelEnd = 0.5 * vCruise * accelDur;
    var dCruiseEnd = dAccelEnd + vCruise * cruiseDur;

    function evaluate(tSec) {
      var t = clamp(typeof tSec === 'number' && isFinite(tSec) ? tSec : 0.0, 0.0, duration_s);
      var s, y, v, a, jerk, phase;

      if (t <= tStart) {
        s = 0.0;
        y = y0;
        v = 0.0;
        a = 0.0;
        jerk = 0.0;
        phase = (t < brakeReleaseStart) ? 'start_hold' : 'brake_release';
      } else if (t < tAccelEnd) {
        var uA = (t - tStart) / accelDur;
        s = vCruise * accelDur * quinticStepIntegral(uA);
        y = y0 + s;
        v = vCruise * quinticStep(uA);
        a = (vCruise / accelDur) * quinticStepDeriv(uA);
        jerk = (vCruise / (accelDur * accelDur)) * quinticStepDeriv2(uA);
        phase = (t < brakeReleaseEnd) ? 'brake_release' : 'accel';
      } else if (t <= tDecelStart) {
        s = dAccelEnd + vCruise * (t - tAccelEnd);
        y = y0 + s;
        v = vCruise;
        a = 0.0;
        jerk = 0.0;
        phase = 'cruise';
      } else if (t < tStop) {
        var uD = (t - tDecelStart) / decelDur;
        s = dCruiseEnd + vCruise * decelDur * (uD - quinticStepIntegral(uD));
        y = y0 + s;
        v = vCruise * (1.0 - quinticStep(uD));
        a = -(vCruise / decelDur) * quinticStepDeriv(uD);
        jerk = -(vCruise / (decelDur * decelDur)) * quinticStepDeriv2(uD);
        phase = (t >= brakeEngageStart) ? 'braking' : 'decel';
      } else {
        s = deltaY;
        y = y1;
        v = 0.0;
        a = 0.0;
        jerk = 0.0;
        phase = 'arrived_hold';
      }

      var wheelRadRight = -s / wheelRadiusM;
      var wheelRadLeft = s / wheelRadiusM;
      var wheelOmegaRight = -v / wheelRadiusM;
      var wheelOmegaLeft = v / wheelRadiusM;

      var brakeClamp = evalBrakeClamp(t, brakeParams);
      var brakeGapM = (1.0 - brakeClamp) * brakeOpenGapM;
      var brakePadInnerZ = railBrakeCheekZ + brakeGapM;

      var progress = Math.abs(deltaY) > EPS ? clamp(s / deltaY, 0.0, 1.0) : 1.0;

      return {
        t: t,
        frameIndex: Math.round(t * fps),
        progress: progress,
        timeProgress: duration_s > EPS ? (t / duration_s) : 1.0,
        y: y,
        s: s,
        absS: Math.abs(s),
        v: v,
        speed: Math.abs(v),
        a: a,
        jerk: jerk,
        wheelRadRight: wheelRadRight,
        wheelRadLeft: wheelRadLeft,
        wheelOmegaRight: wheelOmegaRight,
        wheelOmegaLeft: wheelOmegaLeft,
        brakeClamp: brakeClamp,
        brakeGapM: brakeGapM,
        brakePadInnerZ: brakePadInnerZ,
        phase: phase,
        atStart: t <= 1e-12,
        atEnd: t >= duration_s - 1e-9,
        isHoldingTarget: t >= tStop - 1e-9,
        modelMat: mat4FromTranslation([0.0, y, 0.0])
      };
    }

    function evaluateFrame(frameIdx) {
      var idx = clamp(frameIdx, 0, totalFrames);
      return evaluate(idx / fps);
    }

    function sampleTrajectory(numFrames) {
      var count = (typeof numFrames === 'number' && numFrames >= 1) ? Math.floor(numFrames) : totalFrames;
      var out = new Array(count + 1);
      for (var i = 0; i <= count; i++) {
        out[i] = evaluate((i / count) * duration_s);
      }
      return out;
    }

    var profile = {
      yStart: y0,
      yTarget: y1,
      deltaY: deltaY,
      distanceM: Math.abs(deltaY),
      direction: deltaY >= 0.0 ? 1 : -1,
      duration_s: duration_s,
      fps: fps,
      totalFrames: totalFrames,
      startHold_s: startHold_s,
      endHold_s: endHold_s,
      tStart: tStart,
      tAccelEnd: tAccelEnd,
      tDecelStart: tDecelStart,
      tStop: tStop,
      accelDur: accelDur,
      cruiseDur: cruiseDur,
      decelDur: decelDur,
      moveDur: moveDur,
      effectiveDur: effectiveDur,
      vCruise: vCruise,
      vMax: Math.abs(vCruise),
      aMax: aMax,
      wheelRadiusM: wheelRadiusM,
      railWorkfaceX: railWorkfaceX,
      railBrakeCheekZ: railBrakeCheekZ,
      brakeOpenGapM: brakeOpenGapM,
      brakeReleaseStart: brakeReleaseStart,
      brakeReleaseEnd: brakeReleaseEnd,
      brakeEngageStart: brakeEngageStart,
      brakeEngageEnd: brakeEngageEnd,
      evaluate: evaluate,
      evaluateFrame: evaluateFrame,
      sampleTrajectory: sampleTrajectory
    };

    var ctrl = createTripController(profile);
    profile.createController = function (ctrlOpts) {
      return createTripController(profile, ctrlOpts);
    };
    profile.controller = ctrl;
    profile.play = function () { return ctrl.play(); };
    profile.pause = function () { return ctrl.pause(); };
    profile.step = function (dt) { return ctrl.step(dt); };
    profile.scrubTo = function (tSec) { return ctrl.scrubTo(tSec); };
    profile.scrubToFrame = function (frameIdx) { return ctrl.scrubToFrame(frameIdx); };
    profile.resetTrip = function (resetOpts) { return ctrl.resetTrip(resetOpts); };
    profile.getPlaybackState = function () { return ctrl.getState(); };

    return profile;
  }

  /**
   * Stateful single-trip playback controller supporting play, pause,
   * deterministic forward/backward scrubbing, clamped arrival (ZERO teleport),
   * and explicit resetTrip().
   */
  function createTripController(profile, opts) {
    var o = opts || {};
    var activeProfile = profile;
    var t = clamp(typeof o.initialT === 'number' ? o.initialT : 0.0, 0.0, activeProfile.duration_s);
    var playing = Boolean(o.playing);
    var rate = (typeof o.rate === 'number' && isFinite(o.rate)) ? o.rate : 1.0;

    function getState() {
      var ev = activeProfile.evaluate(t);
      return {
        t: t,
        playing: playing,
        rate: rate,
        finished: (rate >= 0.0) ? (t >= activeProfile.duration_s - 1e-9) : (t <= 1e-9),
        eval: ev
      };
    }

    function play() {
      if (rate >= 0.0 && t >= activeProfile.duration_s - 1e-9) {
        playing = false;
      } else {
        playing = true;
      }
      return getState();
    }

    function pause() {
      playing = false;
      return getState();
    }

    function togglePlay() {
      return playing ? pause() : play();
    }

    function setPlaying(flag) {
      return flag ? play() : pause();
    }

    function setRate(newRate) {
      if (typeof newRate === 'number' && isFinite(newRate)) {
        rate = newRate;
      }
      return getState();
    }

    function step(dtSec) {
      if (playing && typeof dtSec === 'number' && isFinite(dtSec)) {
        var nextT = t + dtSec * rate;
        if (rate >= 0.0 && nextT >= activeProfile.duration_s) {
          t = activeProfile.duration_s;
          playing = false;
        } else if (rate < 0.0 && nextT <= 0.0) {
          t = 0.0;
          playing = false;
        } else {
          t = clamp(nextT, 0.0, activeProfile.duration_s);
        }
      }
      return activeProfile.evaluate(t);
    }

    function scrubTo(tSec) {
      if (typeof tSec === 'number' && isFinite(tSec)) {
        t = clamp(tSec, 0.0, activeProfile.duration_s);
      }
      return activeProfile.evaluate(t);
    }

    function scrubToFrame(frameIdx) {
      var idx = clamp(frameIdx, 0, activeProfile.totalFrames);
      t = clamp(idx / activeProfile.fps, 0.0, activeProfile.duration_s);
      return activeProfile.evaluate(t);
    }

    function resetTrip(resetOpts) {
      var ro = resetOpts || {};
      t = 0.0;
      playing = Boolean(ro.autoplay);
      return activeProfile.evaluate(t);
    }

    function setProfile(newProfile, swapOpts) {
      var so = swapOpts || {};
      activeProfile = newProfile;
      if (so.preserveTime) {
        t = clamp(t, 0.0, activeProfile.duration_s);
      } else {
        t = 0.0;
        playing = Boolean(so.autoplay);
      }
      return getState();
    }

    return {
      get t() { return t; },
      get playing() { return playing; },
      get rate() { return rate; },
      get profile() { return activeProfile; },
      play: play,
      pause: pause,
      togglePlay: togglePlay,
      setPlaying: setPlaying,
      setRate: setRate,
      step: step,
      scrubTo: scrubTo,
      scrubToFrame: scrubToFrame,
      resetTrip: resetTrip,
      setProfile: setProfile,
      getState: getState
    };
  }

  // =========================================================================
  // 5. Deterministic Modular Assembly Builder (aligned with elevator_spec.json)
  // =========================================================================

  function buildGlbLookup(spec) {
    var map = {};
    if (!spec) return map;

    var gc = spec.geometry_contract || {};
    if (gc.tether && gc.tether.prototype_id && gc.tether.glb_path) {
      map[gc.tether.prototype_id] = gc.tether.glb_path;
    }
    if (gc.segment && gc.segment.prototype_id && gc.segment.glb_path) {
      map[gc.segment.prototype_id] = gc.segment.glb_path;
    }
    if (gc.cladding_variants) {
      var cvKeys = Object.keys(gc.cladding_variants);
      for (var i = 0; i < cvKeys.length; i++) {
        var cv = gc.cladding_variants[cvKeys[i]];
        if (cv && cv.glb_path) {
          map[cv.prototype_id || cvKeys[i]] = cv.glb_path;
        }
      }
    }
    if (gc.coupling_ring) {
      if (gc.coupling_ring.prototype_id && gc.coupling_ring.glb_path) {
        map[gc.coupling_ring.prototype_id] = gc.coupling_ring.glb_path;
      }
      var ceRing = gc.coupling_ring.counterexample_shrunk_bore;
      if (ceRing && ceRing.prototype_id && ceRing.glb_path) {
        map[ceRing.prototype_id] = ceRing.glb_path;
      }
    }
    if (gc.climber) {
      if (gc.climber.body_prototype_id && gc.climber.body_glb_path) {
        map[gc.climber.body_prototype_id] = gc.climber.body_glb_path;
      }
      if (gc.climber.roller_prototype_id && gc.climber.roller_glb_path) {
        map[gc.climber.roller_prototype_id] = gc.climber.roller_glb_path;
      }
      if (gc.climber.brake_pad_prototype_id && gc.climber.brake_pad_glb_path) {
        map[gc.climber.brake_pad_prototype_id] = gc.climber.brake_pad_glb_path;
      }
    }
    return map;
  }

  function resolvePrototypeGlb(spec, protoKey) {
    var lookup = buildGlbLookup(spec);
    if (lookup[protoKey]) {
      return lookup[protoKey];
    }
    return protoKey.slice(-4) === '.glb' ? protoKey : ('./assets/meshes/' + protoKey + '.glb');
  }

  function extractSpecParams(spec) {
    var gc = (spec && spec.geometry_contract) || {};
    var seg = gc.segment || {};
    var rails = gc.guide_rails || {};
    var ring = gc.coupling_ring || {};
    var ceRing = ring.counterexample_shrunk_bore || {};
    var climber = gc.climber || {};
    var rollers = climber.bogie_rollers || {};
    var brakes = climber.brake_calipers || {};
    var ko = (spec && spec.kinematics_and_operations) || {};
    var baseTrip = ko.baseline_trip || {};
    var ce2 = (ko.counterexamples && ko.counterexamples.ce_2_misaligned_rail) || {};

    var baseY = DEFAULTS.baseY;
    if (Array.isArray(seg.baseline_segments) && seg.baseline_segments.length > 0) {
      var s0 = seg.baseline_segments[0];
      if (s0 && Array.isArray(s0.origin_world_m)) {
        baseY = s0.origin_world_m[1];
      } else if (s0 && Array.isArray(s0.y_range_m)) {
        baseY = s0.y_range_m[0];
      }
    }

    var rollerDefs = (Array.isArray(rollers.axles_local_m) && rollers.axles_local_m.length > 0)
      ? rollers.axles_local_m
      : DEFAULT_ROLLERS;
    var brakePads = (Array.isArray(brakes.pads) && brakes.pads.length > 0)
      ? brakes.pads
      : DEFAULT_BRAKE_PADS;

    return {
      segmentLengthM: (typeof seg.L_seg_m === 'number') ? seg.L_seg_m : DEFAULTS.segmentLengthM,
      baseY: baseY,
      railWorkfaceX: (typeof rails.working_face_abs_x_m === 'number') ? rails.working_face_abs_x_m : DEFAULTS.railWorkfaceX,
      railBrakeCheekZ: (typeof rails.braking_cheek_abs_z_m === 'number') ? rails.braking_cheek_abs_z_m : DEFAULTS.railBrakeCheekZ,
      seamOffsetTolM: (typeof rails.seam_offset_tolerance_m === 'number') ? rails.seam_offset_tolerance_m : DEFAULTS.jointEndpointTolM,
      seamTangentTolDeg: (typeof rails.seam_tangent_tolerance_deg === 'number') ? rails.seam_tangent_tolerance_deg : DEFAULTS.jointTangentTolDeg,
      wheelRadiusM: (typeof rollers.R_wheel_m === 'number') ? rollers.R_wheel_m : DEFAULTS.wheelRadiusM,
      brakeOpenGapM: (typeof brakes.open_gap_m === 'number') ? brakes.open_gap_m : DEFAULTS.brakeOpenGapM,
      ringBoreRadiusM: (typeof ring.R_bore_m === 'number') ? ring.R_bore_m : DEFAULTS.ringBoreRadiusM,
      ceShrunkRingBoreRadiusM: (typeof ceRing.R_bore_m === 'number') ? ceRing.R_bore_m : DEFAULTS.ceShrunkRingBoreRadiusM,
      ceMisalignedDxM: (typeof ce2.offset_x_m === 'number') ? ce2.offset_x_m : DEFAULTS.ceMisalignedDxM,
      ceMisalignedTiltDeg: (typeof ce2.tilt_deg === 'number') ? ce2.tilt_deg : DEFAULTS.ceMisalignedTiltDeg,
      climberHalfLengthM: (typeof climber.length_y_m === 'number') ? (climber.length_y_m * 0.5) : DEFAULTS.climberHalfLengthM,
      defaultStartY: (typeof baseTrip.start_y_m === 'number') ? baseTrip.start_y_m : DEFAULTS.defaultStartY,
      defaultTargetY: (typeof baseTrip.stop_y_m === 'number') ? baseTrip.stop_y_m : DEFAULTS.defaultTargetY,
      rollerDefs: rollerDefs,
      brakePads: brakePads,
      protoKeys: {
        tether: (gc.tether && gc.tether.prototype_id) || 'tether_core',
        segmentCore: seg.prototype_id || 'standard_segment_core',
        claddingDefault: 'cladding_bone_ceramic_v1',
        couplingRing: ring.prototype_id || 'coupling_ring',
        ceShrunkRing: ceRing.prototype_id || 'ce_coupling_ring_shrunk_bore',
        climberBody: climber.body_prototype_id || 'climber_body',
        climberRoller: climber.roller_prototype_id || 'climber_roller_wheel',
        climberBrakePad: climber.brake_pad_prototype_id || 'climber_brake_pad'
      }
    };
  }

  function buildClimberDynamicInstances(tripEval, params, spec) {
    var y = tripEval.y;
    var pk = params.protoKeys;
    var out = [];

    // 1. Climber body / chassis + bogie yokes
    var hullMat = mat4FromTranslation([0.0, y, 0.0]);
    out.push({
      id: 'climber_01',
      prototype: pk.climberBody,
      glbFile: resolvePrototypeGlb(spec, pk.climberBody),
      modelMat: hullMat,
      normalMat: mat3NormalFromMat4(hullMat),
      socketId: 'climber_rail_carriage',
      parentId: 'tether_0',
      segmentId: null,
      isCladding: false,
      isRing: false,
      isClimber: true,
      isSegmentCore: false,
      isTether: false,
      climberPart: 'hull',
      faultInjected: false
    });

    // 2. Four 6-spoked guide rollers (R_wheel = 0.70 m, axles at x = +/-3.10, y_local = +/-4.20)
    for (var r = 0; r < params.rollerDefs.length; r++) {
      var rd = params.rollerDefs[r];
      var pos = rd.pos_m || [rd.side_x * DEFAULTS.rollerAxleX, 0.0, 0.0];
      var sideSign = (typeof rd.side_x === 'number') ? rd.side_x : (pos[0] >= 0 ? 1 : -1);
      var rad = (sideSign > 0) ? tripEval.wheelRadRight : tripEval.wheelRadLeft;
      var rMat = mat4Mul(
        mat4FromTranslation([pos[0], y + pos[1], pos[2] || 0.0]),
        mat4FromRotationZ(rad)
      );
      out.push({
        id: rd.id || ('roller_' + r),
        prototype: pk.climberRoller,
        glbFile: resolvePrototypeGlb(spec, pk.climberRoller),
        modelMat: rMat,
        normalMat: mat3NormalFromMat4(rMat),
        socketId: 'climber_01.' + (rd.id || ('roller_' + r)),
        parentId: 'climber_01',
        segmentId: null,
        isCladding: false,
        isRing: false,
        isClimber: true,
        isSegmentCore: false,
        isTether: false,
        climberPart: 'roller',
        rollerSide: sideSign > 0 ? 'right' : 'left',
        sideX: sideSign,
        wheelAngleRad: rad,
        axleLocal: [pos[0], pos[1], pos[2] || 0.0],
        axleWorld: [pos[0], y + pos[1], pos[2] || 0.0],
        faultInjected: false
      });
    }

    // 3. Eight opposing brake caliper pads (4 caliper stations x +/-Z rail cheeks)
    // Inner friction face in pad local space is z_local = 0.0 (pad body extends z_local in [0.0, +0.50]).
    var innerZ = tripEval.brakePadInnerZ;
    for (var b = 0; b < params.brakePads.length; b++) {
      var bp = params.brakePads[b];
      var cheekZ = bp.cheek_z >= 0 ? 1 : -1;
      var rotY = (typeof bp.rot_y_rad === 'number') ? bp.rot_y_rad : (cheekZ > 0 ? 0.0 : Math.PI);
      var bx = bp.x_m;
      var by = y + bp.y_m;
      var bz = cheekZ * innerZ;
      var bMat = Math.abs(rotY) > EPS
        ? mat4Mul(mat4FromTranslation([bx, by, bz]), mat4FromRotationY(rotY))
        : mat4FromTranslation([bx, by, bz]);
      out.push({
        id: bp.id || ('brake_pad_' + b),
        prototype: pk.climberBrakePad,
        glbFile: resolvePrototypeGlb(spec, pk.climberBrakePad),
        modelMat: bMat,
        normalMat: mat3NormalFromMat4(bMat),
        socketId: 'climber_01.' + (bp.id || ('brake_pad_' + b)),
        parentId: 'climber_01',
        segmentId: null,
        isCladding: false,
        isRing: false,
        isClimber: true,
        isSegmentCore: false,
        isTether: false,
        climberPart: 'brake',
        sideX: bp.side_x,
        cheekZ: cheekZ,
        brakeClamp: tripEval.brakeClamp,
        brakeGapM: tripEval.brakeGapM,
        brakePadInnerZ: innerZ,
        faultInjected: false
      });
    }

    return out;
  }

  /**
   * Builds the complete deterministic modular elevator assembly from spec & config.
   *
   * Supported config options:
   *   - numSegments: 2 (baseline) or 3 (Change 1: +1 segment)
   *   - claddingOverrides: e.g. { seg_1: 'cladding_ochre_service_v1' } (Change 2)
   *   - startY: -28.0 (baseline), +28.0 (Change 1 trial)
   *   - targetStopY: +28.0 (baseline), +14.0 (Change 3), +72.0 (Change 1 trial)
   *   - ceShrunkRingBore: bool (injects ce_coupling_ring_shrunk_bore.glb at ring_0)
   *   - ceMisalignedRail: bool (injects dx=+0.65m + 3.5 deg rail tilt on seg_1)
   *   - initialTime_s / tSec: initial evaluation timestamp for climber instances (default 0.0)
   *   - tripOpts: optional overrides for buildTripProfile
   */
  function buildAssembly(spec, config) {
    var cfg = config || {};
    var params = extractSpecParams(spec);
    var pk = params.protoKeys;

    var numSegments = (typeof cfg.numSegments === 'number' && cfg.numSegments >= 1)
      ? Math.floor(cfg.numSegments)
      : 2;
    var claddingOverrides = (cfg.claddingOverrides && typeof cfg.claddingOverrides === 'object')
      ? cfg.claddingOverrides
      : {};
    var startY = (typeof cfg.startY === 'number' && isFinite(cfg.startY))
      ? cfg.startY
      : params.defaultStartY;
    var targetStopY = (typeof cfg.targetStopY === 'number' && isFinite(cfg.targetStopY))
      ? cfg.targetStopY
      : params.defaultTargetY;
    var ceShrunkRingBore = Boolean(cfg.ceShrunkRingBore);
    var ceMisalignedRail = Boolean(cfg.ceMisalignedRail);
    var ceDxM = (typeof cfg.ceMisalignedDxM === 'number') ? cfg.ceMisalignedDxM : params.ceMisalignedDxM;
    var ceTiltDeg = (typeof cfg.ceMisalignedTiltDeg === 'number') ? cfg.ceMisalignedTiltDeg : params.ceMisalignedTiltDeg;
    var initialT = (typeof cfg.tSec === 'number') ? cfg.tSec : ((typeof cfg.initialTime_s === 'number') ? cfg.initialTime_s : 0.0);

    var L_seg = params.segmentLengthM;
    var baseY = params.baseY;

    var tripOpts = Object.assign({
      wheelRadiusM: params.wheelRadiusM,
      railWorkfaceX: params.railWorkfaceX,
      railBrakeCheekZ: params.railBrakeCheekZ,
      brakeOpenGapM: params.brakeOpenGapM
    }, cfg.tripOpts || {});

    var trip = buildTripProfile(startY, targetStopY, tripOpts);

    var staticInstances = [];
    var segmentMats = [];

    // 1. Continuous Tether Core (y in [-900, +900] m)
    var tetherMat = mat4Identity();
    staticInstances.push({
      id: 'tether_0',
      prototype: pk.tether,
      glbFile: resolvePrototypeGlb(spec, pk.tether),
      modelMat: tetherMat,
      normalMat: mat3NormalFromMat4(tetherMat),
      socketId: 'world_tether_axis',
      parentId: 'world',
      segmentId: null,
      isCladding: false,
      isRing: false,
      isClimber: false,
      isSegmentCore: false,
      isTether: true,
      climberPart: null,
      faultInjected: false
    });

    // 2. Standard Segment Cores + Replaceable Outer Cladding (segment-local GLB mounted on each segment)
    for (var i = 0; i < numSegments; i++) {
      var segId = 'seg_' + i;
      var yBase = baseY + i * L_seg;
      var yTop = yBase + L_seg;
      var isFaultSeg = (ceMisalignedRail && i === 1);

      var segMat;
      if (isFaultSeg) {
        segMat = mat4Mul(
          mat4FromTranslation([ceDxM, yBase, 0.0]),
          mat4FromRotationZ(ceTiltDeg * DEG2RAD)
        );
      } else {
        segMat = mat4FromTranslation([0.0, yBase, 0.0]);
      }

      segmentMats.push({
        id: segId,
        index: i,
        yBase: yBase,
        yTop: yTop,
        modelMat: segMat,
        faultInjected: isFaultSeg
      });

      staticInstances.push({
        id: segId,
        prototype: pk.segmentCore,
        glbFile: resolvePrototypeGlb(spec, pk.segmentCore),
        modelMat: segMat,
        normalMat: mat3NormalFromMat4(segMat),
        socketId: (i === 0) ? 'tether_anchor_0' : ('seg_' + (i - 1) + '.socket_top'),
        parentId: (i === 0) ? 'tether_0' : ('seg_' + (i - 1)),
        segmentId: segId,
        yBase: yBase,
        yTop: yTop,
        isCladding: false,
        isRing: false,
        isClimber: false,
        isSegmentCore: true,
        isTether: false,
        climberPart: null,
        faultInjected: isFaultSeg
      });

      // Replaceable cladding set for this segment (authored in segment-local coords y_local in [4.2, 43.8], |x| in [8.35, 9.75/9.95])
      var cladProto = claddingOverrides[segId]
        || claddingOverrides[segId + '_cladding']
        || pk.claddingDefault;

      staticInstances.push({
        id: segId + '_cladding',
        prototype: cladProto,
        glbFile: resolvePrototypeGlb(spec, cladProto),
        modelMat: mat4Clone(segMat),
        normalMat: mat3NormalFromMat4(segMat),
        socketId: segId + '.cladding_sockets',
        parentId: segId,
        segmentId: segId,
        yBase: yBase,
        yTop: yTop,
        isCladding: true,
        isRing: false,
        isClimber: false,
        isSegmentCore: false,
        isTether: false,
        climberPart: null,
        faultInjected: isFaultSeg
      });
    }

    // 3. Strengthened Coupling Rings & Inter-Segment Joints
    var joints = [];
    var railX = params.railWorkfaceX;

    for (var j = 0; j < numSegments - 1; j++) {
      var lowerSeg = segmentMats[j];
      var upperSeg = segmentMats[j + 1];
      var yJoint = lowerSeg.yTop;
      var ringId = 'ring_' + j;
      var isFaultRing = (ceShrunkRingBore && j === 0);
      var ringProto = isFaultRing ? pk.ceShrunkRing : pk.couplingRing;
      var ringMat = mat4FromTranslation([0.0, yJoint, 0.0]);

      staticInstances.push({
        id: ringId,
        prototype: ringProto,
        glbFile: resolvePrototypeGlb(spec, ringProto),
        modelMat: ringMat,
        normalMat: mat3NormalFromMat4(ringMat),
        socketId: 'joint_' + j,
        parentId: lowerSeg.id,
        segmentId: null,
        lowerSegmentId: lowerSeg.id,
        upperSegmentId: upperSeg.id,
        yWorld: yJoint,
        boreRadiusM: isFaultRing ? params.ceShrunkRingBoreRadiusM : params.ringBoreRadiusM,
        isCladding: false,
        isRing: true,
        isClimber: false,
        isSegmentCore: false,
        isTether: false,
        climberPart: null,
        faultInjected: isFaultRing
      });

      var pLowerTop = mat4TransformPoint(lowerSeg.modelMat, [0.0, L_seg, 0.0]);
      var pUpperBot = mat4TransformPoint(upperSeg.modelMat, [0.0, 0.0, 0.0]);
      var tLower = vec3Normalize(mat4TransformDir(lowerSeg.modelMat, [0.0, 1.0, 0.0]));
      var tUpper = vec3Normalize(mat4TransformDir(upperSeg.modelMat, [0.0, 1.0, 0.0]));

      var railRTop = mat4TransformPoint(lowerSeg.modelMat, [+railX, L_seg, 0.0]);
      var railRBot = mat4TransformPoint(upperSeg.modelMat, [+railX, 0.0, 0.0]);
      var railLTop = mat4TransformPoint(lowerSeg.modelMat, [-railX, L_seg, 0.0]);
      var railLBot = mat4TransformPoint(upperSeg.modelMat, [-railX, 0.0, 0.0]);

      var centerMismatch = vec3Dist(pLowerTop, pUpperBot);
      var railRMismatch = vec3Dist(railRTop, railRBot);
      var railLMismatch = vec3Dist(railLTop, railLBot);
      var railMaxMismatch = Math.max(railRMismatch, railLMismatch);
      var cosAng = clamp(vec3Dot(tLower, tUpper), -1.0, 1.0);
      var tangentDevDeg = Math.acos(cosAng) * RAD2DEG;

      joints.push({
        id: 'joint_' + j,
        lowerSegmentId: lowerSeg.id,
        upperSegmentId: upperSeg.id,
        ringId: ringId,
        ringPrototype: ringProto,
        nominalY: yJoint,
        lowerSocketWorld: pLowerTop,
        upperSocketWorld: pUpperBot,
        lowerTangentWorld: tLower,
        upperTangentWorld: tUpper,
        endpointMisalignmentM: centerMismatch,
        railRightMismatchM: railRMismatch,
        railLeftMismatchM: railLMismatch,
        railEndpointMaxMisalignmentM: railMaxMismatch,
        tangentDeviationDeg: tangentDevDeg,
        withinTolerance: (
          centerMismatch < params.seamOffsetTolM &&
          railMaxMismatch < params.seamOffsetTolM &&
          tangentDevDeg < params.seamTangentTolDeg
        )
      });
    }

    // 4. Legal Dock / Stop Stations along assembled guide rails
    var railMinY = baseY;
    var railMaxY = baseY + numSegments * L_seg;
    var legalMinY = railMinY + params.climberHalfLengthM + DEFAULTS.climberMarginM;
    var legalMaxY = railMaxY - params.climberHalfLengthM - DEFAULTS.climberMarginM;

    var docks = [];
    var specDocks = spec && spec.kinematics_and_operations && spec.kinematics_and_operations.legal_dock_benchmarks;
    if (Array.isArray(specDocks) && specDocks.length > 0) {
      for (var d = 0; d < specDocks.length; d++) {
        var sd = specDocks[d];
        var reqSegs = (typeof sd.requires_segments === 'number') ? sd.requires_segments : 1;
        if (numSegments >= reqSegs) {
          docks.push({
            id: sd.id,
            label: sd.role || sd.id,
            segmentId: sd.segment_id,
            yWorld: sd.y_world_m,
            isStart: Math.abs(startY - sd.y_world_m) < 1e-6,
            isTarget: Math.abs(targetStopY - sd.y_world_m) < 1e-6
          });
        }
      }
    } else {
      if (numSegments >= 1) {
        docks.push({
          id: 'dock_seg0_lower',
          label: 'Baseline departure dock on seg_0 (-28m)',
          segmentId: 'seg_0',
          yWorld: -28.0,
          isStart: Math.abs(startY - (-28.0)) < 1e-6,
          isTarget: Math.abs(targetStopY - (-28.0)) < 1e-6
        });
      }
      if (numSegments >= 2) {
        docks.push({
          id: 'dock_seg1_mid',
          label: 'Change-3 relocated stop dock on seg_1 (+14m)',
          segmentId: 'seg_1',
          yWorld: 14.0,
          isStart: Math.abs(startY - 14.0) < 1e-6,
          isTarget: Math.abs(targetStopY - 14.0) < 1e-6
        });
        docks.push({
          id: 'dock_seg1_upper',
          label: 'Baseline arrival stop dock on seg_1 (+28m)',
          segmentId: 'seg_1',
          yWorld: 28.0,
          isStart: Math.abs(startY - 28.0) < 1e-6,
          isTarget: Math.abs(targetStopY - 28.0) < 1e-6
        });
      }
      for (var sIdx = 2; sIdx < numSegments; sIdx++) {
        var dockY = baseY + sIdx * L_seg + 24.0;
        docks.push({
          id: 'dock_seg' + sIdx + '_upper',
          label: 'Extended Segment ' + sIdx + ' Dock (+' + dockY.toFixed(0) + 'm)',
          segmentId: 'seg_' + sIdx,
          yWorld: dockY,
          isStart: Math.abs(startY - dockY) < 1e-6,
          isTarget: Math.abs(targetStopY - dockY) < 1e-6
        });
      }
    }

    // 5. Climber dynamic instances at initialT (plus pure evaluator at any tSec)
    var initialTripEval = trip.evaluate(initialT);
    var climberInitInstances = buildClimberDynamicInstances(initialTripEval, params, spec);
    var instances = staticInstances.concat(climberInitInstances);

    function evaluateAt(tSec) {
      var ev = trip.evaluate(tSec);
      var dynInstances = buildClimberDynamicInstances(ev, params, spec);
      return {
        t: ev.t,
        tripEval: ev,
        climberInstances: dynInstances,
        instances: staticInstances.concat(dynInstances)
      };
    }

    return {
      config: {
        numSegments: numSegments,
        claddingOverrides: Object.assign({}, claddingOverrides),
        startY: startY,
        targetStopY: targetStopY,
        ceShrunkRingBore: ceShrunkRingBore,
        ceMisalignedRail: ceMisalignedRail,
        ceMisalignedDxM: ceDxM,
        ceMisalignedTiltDeg: ceTiltDeg
      },
      params: params,
      protoKeys: pk,
      railBoundsY: [railMinY, railMaxY],
      legalClimberBoundsY: [legalMinY, legalMaxY],
      isStartLegal: (startY >= legalMinY - 1e-6 && startY <= legalMaxY + 1e-6),
      isTargetLegal: (targetStopY >= legalMinY - 1e-6 && targetStopY <= legalMaxY + 1e-6),
      staticInstances: staticInstances,
      instances: instances,
      joints: joints,
      docks: docks,
      trip: trip,
      evaluateAt: evaluateAt
    };
  }

  function evaluateAssemblyAt(assembly, tSec) {
    return assembly.evaluateAt(tSec);
  }

  return {
    DEG2RAD: DEG2RAD,
    RAD2DEG: RAD2DEG,
    TWO_PI: TWO_PI,
    DEFAULTS: DEFAULTS,

    // Vector3
    vec3Len: vec3Len,
    vec3Normalize: vec3Normalize,
    vec3Sub: vec3Sub,
    vec3Add: vec3Add,
    vec3Scale: vec3Scale,
    vec3Neg: vec3Neg,
    vec3Dot: vec3Dot,
    vec3Cross: vec3Cross,
    vec3Dist: vec3Dist,
    vec3Lerp: vec3Lerp,

    // Matrix4 & Matrix3 (WebGL2 Column-Major, Right-Handed)
    mat4Identity: mat4Identity,
    mat4Clone: mat4Clone,
    mat4Mul: mat4Mul,
    mat4Perspective: mat4Perspective,
    mat4Ortho: mat4Ortho,
    mat4LookAt: mat4LookAt,
    mat4FromTranslation: mat4FromTranslation,
    mat4FromScale: mat4FromScale,
    mat4FromRotationX: mat4FromRotationX,
    mat4FromRotationY: mat4FromRotationY,
    mat4FromRotationZ: mat4FromRotationZ,
    mat4FromEulerYXZ: mat4FromEulerYXZ,
    mat4InvertRigid: mat4InvertRigid,
    mat3NormalFromMat4: mat3NormalFromMat4,
    mat4TransformPoint: mat4TransformPoint,
    mat4TransformDir: mat4TransformDir,
    mat3MulVec3: mat3MulVec3,

    // Camera, Planet & Light Shadow Projection
    buildOrthonormalCameraAxes: buildOrthonormalCameraAxes,
    resolveCameraForClimber: resolveCameraForClimber,
    getCameraBasis: getCameraBasis,
    worldDirToCameraView: worldDirToCameraView,
    worldToPlanetFixed: worldToPlanetFixed,
    planetFixedToWorld: planetFixedToWorld,
    raySphereIntersect: raySphereIntersect,
    computeCameraProjectionMatrix: computeCameraProjectionMatrix,
    projectWorldToScreen: projectWorldToScreen,
    buildLightViewProj: buildLightViewProj,

    // Quintic Helpers & Single-Trip Kinematics
    quinticStep: quinticStep,
    quinticStepDeriv: quinticStepDeriv,
    quinticStepDeriv2: quinticStepDeriv2,
    quinticStepIntegral: quinticStepIntegral,
    buildTripProfile: buildTripProfile,
    createTripController: createTripController,

    // Modular Assembly Builder
    resolvePrototypeGlb: resolvePrototypeGlb,
    buildAssembly: buildAssembly,
    evaluateAssemblyAt: evaluateAssemblyAt
  };
});
