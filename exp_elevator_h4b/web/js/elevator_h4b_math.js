/**
 * Starfire Experiment H4b (T8) — Orbital Space Elevator 10-Segment Scale,
 * Hardware Instancing & Dual-Cascade Shadow Math Module.
 *
 * Right-Handed WebGL2 Column-Major 3D Math, Gribb-Hartmann Frustum Culling,
 * Texel-Snapped Near-Climber Local Shadow Cascade, Continuous 10-Second
 * Log-Distance Scale Camera Rail, Bit-Exact H4 C2 Quintic Single-Trip Kinematics,
 * and Generalized 2 / 3 / 10-Segment Modular Assembly Builder.
 *
 * Coordinate Conventions (100% invariant with pinned H4 commit d9bd17eeecd9cb7d17a48611d119a113ccb64d72):
 * - Right-handed 3D world space in meters:
 *     +X = rail symmetry axis (starboard +X / port -X)
 *     +Y = outbound orbital axis (up along continuous tether)
 *     +Z = open viewing bay (toward primary observation cameras)
 * - Column-major WebGL2 mat4 (Float32Array(16)) and mat3 (Float32Array(9))
 * - WebGL2 camera view space: +X = right, +Y = upOrtho, -Z = forward
 * - WebGL2 clip/NDC space: x, y, z in [-1, +1]
 * - Right-hand-rule no-slip guide rollers (R_wheel = 0.70 m on |x| = 3.800 m):
 *     wheelRadRight = -s(t) / R_wheel
 *     wheelRadLeft  = +s(t) / R_wheel
 *
 * UMD module: exposes window.ElevatorH4bMath in browsers and module.exports in Node.js.
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.ElevatorH4bMath = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var DEG2RAD = Math.PI / 180.0;
  var RAD2DEG = 180.0 / Math.PI;
  var TWO_PI = Math.PI * 2.0;
  var EPS = 1e-12;

  // Canonical H4 / H4b metric geometry, kinematic, shadow & camera defaults
  var DEFAULTS = {
    defaultNumSegments: 10,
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
    defaultTargetY: 28.0,
    defaultNearM: 1.0,
    defaultFarM: 20000.0,
    defaultVerticalFovDeg: 40.0,
    localShadowHalfExtentM: 28.0,
    localShadowRes: 2048,
    localShadowDepthHalfM: 140.0,
    localShadowFadeStartM: 180.0,
    localShadowFadeFullM: 110.0,
    localShadowEdgeFadeFraction: 0.15
  };

  var DEFAULT_PROTOTYPE_BOUNDS = {
    tether_core: { min: [-0.65, -900.0, -0.18], max: [0.65, 900.0, 0.18] },
    standard_segment_core: { min: [-8.35, 0.0, -8.12], max: [8.35, 48.0, 8.12] },
    cladding_bone_ceramic_v1: { min: [-9.75, 4.2, -5.8], max: [9.75, 43.8, 5.8] },
    cladding_ochre_service_v1: { min: [-9.95, 4.2, -5.8], max: [9.95, 43.8, 5.8] },
    coupling_ring: { min: [-12.4, -3.4, -12.4], max: [12.4, 3.4, 12.4] },
    ce_coupling_ring_shrunk_bore: { min: [-12.4, -3.4, -12.4], max: [12.4, 3.4, 12.4] },
    climber_body: { min: [-3.45, -7.0, -2.75], max: [3.45, 7.0, 2.75] },
    climber_roller_wheel: { min: [-0.7, -0.7, -0.36], max: [0.7, 0.7, 0.36] },
    climber_brake_pad: { min: [-0.55, -0.95, 0.0], max: [0.55, 0.95, 0.5] }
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

  var DEFAULT_CAMERA_PRESETS = {
    cam_overview_10seg: {
      id: 'cam_overview_10seg',
      position_world_m: [351.0, 214.0, 764.0],
      target_world_m: [0.0, 193.0, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 41.3,
      near_m: 2.0,
      far_m: 20000.0,
      follow_climber: false
    },
    cam_mid_follow: {
      id: 'cam_mid_follow',
      position_world_m: [48.0, -14.0, 96.0],
      target_world_m: [0.0, -24.0, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 38.0,
      near_m: 1.0,
      far_m: 20000.0,
      follow_climber: true,
      dynamic_tracking: {
        anchor: 'climber_y',
        position_offset_m: [48.0, 14.0, 96.0],
        target_offset_m: [0.0, 4.0, 0.0]
      }
    },
    cam_diag_closeup: {
      id: 'cam_diag_closeup',
      position_world_m: [-16.5, 11.2, 24.5],
      target_world_m: [0.0, 0.8, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 38.0,
      near_m: 1.0,
      far_m: 20000.0,
      follow_climber: false
    },
    cam_roller_macro: {
      id: 'cam_roller_macro',
      position_world_m: [4.4, 4.6, 7.6],
      target_world_m: [3.4, 3.0, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 38.0,
      near_m: 0.4,
      far_m: 20000.0,
      follow_climber: true,
      dynamic_tracking: {
        anchor: 'climber_y',
        position_offset_m: [4.4, 4.6, 7.6],
        target_offset_m: [3.4, 3.0, 0.0]
      }
    },
    cam_rear_diag: {
      id: 'cam_rear_diag',
      position_world_m: [-42.0, 16.0, -54.0],
      target_world_m: [0.0, 4.0, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 36.0,
      near_m: 1.0,
      far_m: 20000.0,
      follow_climber: false
    },
    cam_hero_oblique_h4: {
      id: 'cam_hero_oblique_h4',
      position_world_m: [132.0, 42.0, 212.0],
      target_world_m: [0.0, 22.0, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 39.0,
      near_m: 1.0,
      far_m: 20000.0,
      follow_climber: false
    },
    cam_scale_tracking_10s: {
      id: 'cam_scale_tracking_10s',
      position_world_m: [351.0, 214.0, 764.0],
      target_world_m: [0.0, 193.0, 0.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 41.3,
      near_m: 1.0,
      far_m: 20000.0,
      follow_climber: false,
      is_scale_rail: true
    }
  };

  // Canonical 10-second scale-to-closeup rail knots (strictly aligned with elevator_h4b_spec.json)
  var DEFAULT_SCALE_CAMERA_KNOTS = [
    { t: 0.0,  radius_xz_m: 840.7, azimuth_deg:  24.67, eye_y_m: 214.0, target_y_m: 193.0, fov_deg: 41.3 },
    { t: 1.4,  radius_xz_m: 814.0, azimuth_deg:  22.00, eye_y_m: 208.0, target_y_m: 188.0, fov_deg: 41.3 },
    { t: 2.1,  radius_xz_m: 360.0, azimuth_deg:   4.00, eye_y_m:  82.0, target_y_m:  62.0, fov_deg: 40.5 },
    { t: 2.9,  radius_xz_m: 125.0, azimuth_deg: -16.00, eye_y_m:  -4.0, target_y_m: -15.5, fov_deg: 39.0 },
    { t: 3.6,  radius_xz_m:  44.0, azimuth_deg: -30.00, eye_y_m:  -6.5, target_y_m:  -7.5, fov_deg: 38.5 },
    { t: 4.3,  radius_xz_m:  31.0, azimuth_deg: -35.80, eye_y_m:  -2.5, target_y_m:  -1.2, fov_deg: 38.0 },
    { t: 5.1,  radius_xz_m:  29.4, azimuth_deg: -33.70, eye_y_m:  11.2, target_y_m:   2.2, fov_deg: 38.0 },
    { t: 6.0,  radius_xz_m:  36.0, azimuth_deg: -15.00, eye_y_m:  19.0, target_y_m:  11.0, fov_deg: 38.0 },
    { t: 7.6,  radius_xz_m:  54.0, azimuth_deg:  12.00, eye_y_m:  28.5, target_y_m:  21.5, fov_deg: 40.0 },
    { t: 9.2,  radius_xz_m:  78.8, azimuth_deg:  23.96, eye_y_m:  32.0, target_y_m:  24.0, fov_deg: 42.0 },
    { t: 10.0, radius_xz_m:  78.8, azimuth_deg:  23.96, eye_y_m:  32.0, target_y_m:  24.0, fov_deg: 42.0 }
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
  // 3. Gribb-Hartmann 6-Plane Frustum Culling (WebGL2 NDC [-1, +1]^3)
  // =========================================================================

  /**
   * Extracts 6 inward-pointing normalized frustum planes [a, b, c, d] from a
   * column-major WebGL2 viewProj matrix (a*x + b*y + c*z + d >= 0 is inside).
   * Order: [left, right, bottom, top, near, far].
   */
  function extractFrustumPlanes(viewProj) {
    var m = viewProj;
    var r0 = [m[0], m[4], m[8],  m[12]];
    var r1 = [m[1], m[5], m[9],  m[13]];
    var r2 = [m[2], m[6], m[10], m[14]];
    var r3 = [m[3], m[7], m[11], m[15]];

    var raw = [
      [r3[0] + r0[0], r3[1] + r0[1], r3[2] + r0[2], r3[3] + r0[3]], // Left
      [r3[0] - r0[0], r3[1] - r0[1], r3[2] - r0[2], r3[3] - r0[3]], // Right
      [r3[0] + r1[0], r3[1] + r1[1], r3[2] + r1[2], r3[3] + r1[3]], // Bottom
      [r3[0] - r1[0], r3[1] - r1[1], r3[2] - r1[2], r3[3] - r1[3]], // Top
      [r3[0] + r2[0], r3[1] + r2[1], r3[2] + r2[2], r3[3] + r2[3]], // Near
      [r3[0] - r2[0], r3[1] - r2[1], r3[2] - r2[2], r3[3] - r2[3]]  // Far
    ];

    var planes = new Array(6);
    for (var i = 0; i < 6; i++) {
      var p = raw[i];
      var len = Math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
      var inv = len > EPS ? (1.0 / len) : 1.0;
      planes[i] = [p[0] * inv, p[1] * inv, p[2] * inv, p[3] * inv];
    }
    return planes;
  }

  /**
   * Exact Arvo affine AABB transform by column-major mat4.
   * Returns { min: [x0, y0, z0], max: [x1, y1, z1] }.
   */
  function transformAabb(modelMat, localMin, localMax) {
    var cx = 0.5 * (localMin[0] + localMax[0]);
    var cy = 0.5 * (localMin[1] + localMax[1]);
    var cz = 0.5 * (localMin[2] + localMax[2]);
    var ex = 0.5 * (localMax[0] - localMin[0]);
    var ey = 0.5 * (localMax[1] - localMin[1]);
    var ez = 0.5 * (localMax[2] - localMin[2]);

    var m = modelMat;
    var wx = m[0] * cx + m[4] * cy + m[8]  * cz + m[12];
    var wy = m[1] * cx + m[5] * cy + m[9]  * cz + m[13];
    var wz = m[2] * cx + m[6] * cy + m[10] * cz + m[14];

    var rx = Math.abs(m[0]) * ex + Math.abs(m[4]) * ey + Math.abs(m[8])  * ez;
    var ry = Math.abs(m[1]) * ex + Math.abs(m[5]) * ey + Math.abs(m[9])  * ez;
    var rz = Math.abs(m[2]) * ex + Math.abs(m[6]) * ey + Math.abs(m[10]) * ez;

    return {
      min: [wx - rx, wy - ry, wz - rz],
      max: [wx + rx, wy + ry, wz + rz]
    };
  }

  /**
   * Tests a world-space AABB against 6 inward-pointing frustum planes.
   * Supports both isAabbInFrustum(planes, wMin, wMax) and isAabbInFrustum(planes, { min, max }).
   */
  function isAabbInFrustum(planes, wMin, wMax) {
    var lo = wMin;
    var hi = wMax;
    if (!hi && wMin && wMin.min && wMin.max) {
      lo = wMin.min;
      hi = wMin.max;
    }
    for (var i = 0; i < planes.length; i++) {
      var pl = planes[i];
      var a = pl[0], b = pl[1], c = pl[2], d = pl[3];
      var px = a >= 0.0 ? hi[0] : lo[0];
      var py = b >= 0.0 ? hi[1] : lo[1];
      var pz = c >= 0.0 ? hi[2] : lo[2];
      if (a * px + b * py + c * pz + d < 0.0) {
        return false;
      }
    }
    return true;
  }

  // =========================================================================
  // 4. Camera Basis, Projection, Screen Metrics, Planet & Shadow Cascades
  // =========================================================================

  function extractCameraVectors(camSpec) {
    var c = camSpec || {};
    var eyeSrc = c.position_world_m || c.eye || c.position || [365.0, 212.0, 795.0];
    var targetSrc = c.target_world_m || c.target || [0.0, 192.0, 0.0];
    var upSrc = c.up_world || c.up || [0.0, 1.0, 0.0];
    return {
      eye: [eyeSrc[0], eyeSrc[1], eyeSrc[2]],
      target: [targetSrc[0], targetSrc[1], targetSrc[2]],
      up: [upSrc[0], upSrc[1], upSrc[2]]
    };
  }

  function resolveCameraForClimber(camSpec, climberY) {
    if (!camSpec || !camSpec.follow_climber || !camSpec.dynamic_tracking) {
      return camSpec;
    }
    var y = (typeof climberY === 'number' && isFinite(climberY)) ? climberY : 0.0;
    var tr = camSpec.dynamic_tracking;
    var pOff = tr.position_offset_m || [48.0, 14.0, 96.0];
    var tOff = tr.target_offset_m || [0.0, 4.0, 0.0];
    var eye = [pOff[0], y + pOff[1], pOff[2]];
    var target = [tOff[0], y + tOff[1], tOff[2]];
    return Object.assign({}, camSpec, {
      position_world_m: eye,
      target_world_m: target,
      eye: eye,
      target: target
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
          : (typeof cams.default_vertical_fov_deg === 'number' ? cams.default_vertical_fov_deg : DEFAULTS.defaultVerticalFovDeg)));
    var near = (typeof c.near_m === 'number')
      ? c.near_m
      : (typeof c.near === 'number'
        ? c.near
        : (typeof cams.near_m === 'number' ? cams.near_m : DEFAULTS.defaultNearM));
    var far = (typeof c.far_m === 'number')
      ? c.far_m
      : (typeof c.far === 'number'
        ? c.far
        : (typeof cams.far_m === 'number' ? cams.far_m : DEFAULTS.defaultFarM));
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
        : (camSpec && typeof camSpec.vertical_fov_deg === 'number' ? camSpec.vertical_fov_deg : DEFAULTS.defaultVerticalFovDeg));
    var near = (camSpec && typeof camSpec.near === 'number')
      ? camSpec.near
      : ((camSpec && typeof camSpec.near_m === 'number') ? camSpec.near_m : DEFAULTS.defaultNearM);
    var far = (camSpec && typeof camSpec.far === 'number')
      ? camSpec.far
      : ((camSpec && typeof camSpec.far_m === 'number') ? camSpec.far_m : DEFAULTS.defaultFarM);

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
   * Projects all 8 corners of climber_body ([-3.45..3.45, y-7..y+7, -2.75..2.75])
   * into 2D screen coordinates and returns pixel/percentage coverage metrics.
   */
  function computeClimberScreenMetrics(climberY, camSpec, width, height) {
    var w = (typeof width === 'number' && width > 0) ? width : 1920.0;
    var h = (typeof height === 'number' && height > 0) ? height : 1080.0;
    var y = (typeof climberY === 'number' && isFinite(climberY)) ? climberY : 0.0;

    var minX = Infinity, minY = Infinity;
    var maxX = -Infinity, maxY = -Infinity;
    var frontCount = 0;
    var anyInDepth = false;

    var near = (camSpec && typeof camSpec.near === 'number')
      ? camSpec.near
      : ((camSpec && typeof camSpec.near_m === 'number') ? camSpec.near_m : DEFAULTS.defaultNearM);
    var far = (camSpec && typeof camSpec.far === 'number')
      ? camSpec.far
      : ((camSpec && typeof camSpec.far_m === 'number') ? camSpec.far_m : DEFAULTS.defaultFarM);

    var xs = [-3.45, 3.45];
    var ys = [y - 7.0, y + 7.0];
    var zs = [-2.75, 2.75];

    for (var ix = 0; ix < 2; ix++) {
      for (var iy = 0; iy < 2; iy++) {
        for (var iz = 0; iz < 2; iz++) {
          var pr = projectWorldToScreen([xs[ix], ys[iy], zs[iz]], camSpec, w, h);
          if (pr.depth > 1e-6) {
            frontCount++;
            if (pr.depth >= near && pr.depth <= far) {
              anyInDepth = true;
            }
            if (pr.sx < minX) minX = pr.sx;
            if (pr.sx > maxX) maxX = pr.sx;
            if (pr.sy < minY) minY = pr.sy;
            if (pr.sy > maxY) maxY = pr.sy;
          }
        }
      }
    }

    var centerProj = projectWorldToScreen([0.0, y, 0.0], camSpec, w, h);
    if (frontCount === 0) {
      return {
        widthPx: 0.0,
        heightPx: 0.0,
        widthPct: 0.0,
        heightPct: 0.0,
        centerPx: [centerProj.sx, centerProj.sy],
        minPx: [0.0, 0.0],
        maxPx: [0.0, 0.0],
        visible: false
      };
    }

    var widthPx = Math.max(0.0, maxX - minX);
    var heightPx = Math.max(0.0, maxY - minY);
    var overlapsViewport = (maxX >= 0.0 && minX <= w && maxY >= 0.0 && minY <= h);
    var visible = anyInDepth && overlapsViewport;

    return {
      widthPx: widthPx,
      heightPx: heightPx,
      widthPct: (widthPx / w) * 100.0,
      heightPct: (heightPx / h) * 100.0,
      centerPx: [centerProj.sx, centerProj.sy],
      minPx: [minX, minY],
      maxPx: [maxX, maxY],
      visible: visible
    };
  }

  /**
   * Standard directional-light orthographic shadow matrix builder (global cascade).
   */
  function buildLightViewProj(lightDirWorld, targetOrOpts, halfExtentArg, distanceArg, nearArg, farArg) {
    var L = vec3Normalize(lightDirWorld || [0.780146, 0.340064, 0.525098]);
    if (vec3Len(L) < EPS) {
      L = vec3Normalize([0.780146, 0.340064, 0.525098]);
    }

    var target = [0.0, 192.0, 0.0];
    var halfWidth = 48.0;
    var halfHeight = 256.0;
    var distance = 420.0;
    var near = 20.0;
    var far = 860.0;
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

  /**
   * Mode C Texel-Snapped Near-Climber Local Shadow Cascade.
   *
   * Snaps focusWorld onto an exact integer multiple of worldUnitsPerTexel along the
   * light-space basis axes (right, upOrtho, forward) so that as focusWorld moves along
   * the climber trajectory, every static world vertex shifts by an EXACT INTEGER number
   * of shadow map texels (ZERO sub-texel shadow swimming).
   *
   * Defaults: halfExtentM = 28.0 m, shadowRes = 2048 (~2.734375 cm/texel), depthHalfM = 140.0 m.
   */
  function buildTexelSnappedLocalShadow(sunDirWorld, focusWorld, halfExtentM, shadowRes, depthHalfM) {
    var L = vec3Normalize(sunDirWorld || [0.780146, 0.340064, 0.525098]);
    if (vec3Len(L) < EPS) {
      L = vec3Normalize([0.780146, 0.340064, 0.525098]);
    }
    var focus = focusWorld ? [focusWorld[0], focusWorld[1], focusWorld[2]] : [0.0, 0.0, 0.0];
    var hExt = (typeof halfExtentM === 'number' && halfExtentM > 0) ? halfExtentM : DEFAULTS.localShadowHalfExtentM;
    var res = (typeof shadowRes === 'number' && shadowRes > 0) ? shadowRes : DEFAULTS.localShadowRes;
    var dHalf = (typeof depthHalfM === 'number' && depthHalfM > 0) ? depthHalfM : DEFAULTS.localShadowDepthHalfM;

    var upHint = Math.abs(L[1]) < 0.92 ? [0.0, 1.0, 0.0] : [0.0, 0.0, 1.0];
    // Light looks FROM sun (+L) TOWARD scene (-L), so forward = -L.
    var forward = vec3Neg(L);
    var right = vec3Normalize(vec3Cross(forward, upHint));
    var upOrtho = vec3Normalize(vec3Cross(right, forward));

    var texelSizeWorldM = (2.0 * hExt) / res;

    var fx = vec3Dot(focus, right);
    var fy = vec3Dot(focus, upOrtho);
    var fz = vec3Dot(focus, forward);

    var snappedX = Math.floor(fx / texelSizeWorldM + 0.5) * texelSizeWorldM;
    var snappedY = Math.floor(fy / texelSizeWorldM + 0.5) * texelSizeWorldM;
    var snappedZ = Math.floor(fz / texelSizeWorldM + 0.5) * texelSizeWorldM;

    var snappedFocus = [
      right[0] * snappedX + upOrtho[0] * snappedY + forward[0] * snappedZ,
      right[1] * snappedX + upOrtho[1] * snappedY + forward[1] * snappedZ,
      right[2] * snappedX + upOrtho[2] * snappedY + forward[2] * snappedZ
    ];

    var eye = vec3Add(snappedFocus, vec3Scale(L, dHalf));
    var near = 1.0;
    var far = 2.0 * dHalf;

    // Build light view directly from invariant (right, upOrtho, forward) to eliminate any basis jitter
    var view = new Float32Array(16);
    view[0] = right[0];   view[1] = upOrtho[0]; view[2]  = -forward[0]; view[3]  = 0.0;
    view[4] = right[1];   view[5] = upOrtho[1]; view[6]  = -forward[1]; view[7]  = 0.0;
    view[8] = right[2];   view[9] = upOrtho[2]; view[10] = -forward[2]; view[11] = 0.0;
    view[12] = -vec3Dot(right, eye);
    view[13] = -vec3Dot(upOrtho, eye);
    view[14] = vec3Dot(forward, eye);
    view[15] = 1.0;

    var proj = mat4Ortho(-hExt, hExt, -hExt, hExt, near, far);
    var viewProj = mat4Mul(proj, view);

    var rotWorldToView3 = new Float32Array([
      view[0], view[1], view[2],
      view[4], view[5], view[6],
      view[8], view[9], view[10]
    ]);

    return {
      view: view,
      proj: proj,
      viewProj: viewProj,
      lightViewProj: viewProj,
      basis: {
        eye: eye,
        target: snappedFocus,
        up: upHint,
        forward: forward,
        right: right,
        upOrtho: upOrtho,
        viewMat: view,
        rotWorldToView3: rotWorldToView3
      },
      eye: eye,
      target: snappedFocus,
      snappedFocus: snappedFocus,
      focusWorld: focus,
      lightDir: L,
      halfExtentM: hExt,
      depthHalfM: dHalf,
      shadowRes: res,
      texelSizeWorldM: texelSizeWorldM,
      texelSizeCm: texelSizeWorldM * 100.0,
      left: -hExt,
      right: hExt,
      bottom: -hExt,
      top: hExt,
      near: near,
      far: far
    };
  }

  /**
   * Smooth C2 quintic activation ramp for Mode C near-climber local shadow cascade:
   *   - 0.0 for camDistToClimber >= fadeStartM (default 180.0 m)
   *   - Smooth C2 ramp 0.0 -> 1.0 over (180.0 m -> 110.0 m)
   *   - 1.0 for camDistToClimber <= fadeFullM  (default 110.0 m)
   */
  function computeLocalShadowWeight(camDistToClimber, spec) {
    var d = (typeof camDistToClimber === 'number' && isFinite(camDistToClimber)) ? camDistToClimber : Infinity;
    var lsc = spec
      && spec.render_modes
      && spec.render_modes.C_instanced_local_shadow
      && spec.render_modes.C_instanced_local_shadow.local_shadow_cascade;
    var fadeStart = (lsc && typeof lsc.distance_activation_fade_start_m === 'number')
      ? lsc.distance_activation_fade_start_m
      : DEFAULTS.localShadowFadeStartM;
    var fadeFull = (lsc && typeof lsc.distance_activation_fade_full_m === 'number')
      ? lsc.distance_activation_fade_full_m
      : DEFAULTS.localShadowFadeFullM;

    if (d >= fadeStart) return 0.0;
    if (d <= fadeFull) return 1.0;
    var u = (fadeStart - d) / Math.max(EPS, fadeStart - fadeFull);
    return quinticStep(u);
  }

  // =========================================================================
  // 5. Continuous 10-Second Scale-to-Closeup Camera Rail & Preset Resolver
  // =========================================================================

  function computePchipSlopes(xs, ys) {
    var n = xs.length;
    var hs = new Array(n - 1);
    var ds = new Array(n - 1);
    for (var i = 0; i < n - 1; i++) {
      hs[i] = xs[i + 1] - xs[i];
      ds[i] = Math.abs(hs[i]) > EPS ? ((ys[i + 1] - ys[i]) / hs[i]) : 0.0;
    }
    var ms = new Array(n);
    ms[0] = 0.0;
    ms[n - 1] = 0.0;
    for (var k = 1; k < n - 1; k++) {
      if (ds[k - 1] * ds[k] <= 0.0) {
        ms[k] = 0.0;
      } else {
        var w1 = 2.0 * hs[k] + hs[k - 1];
        var w2 = hs[k] + 2.0 * hs[k - 1];
        ms[k] = (w1 + w2) / (w1 / ds[k - 1] + w2 / ds[k]);
      }
    }
    return ms;
  }

  function evalPchipChannel(t, xs, ys, ms) {
    var n = xs.length;
    if (t <= xs[0]) return ys[0];
    if (t >= xs[n - 1]) return ys[n - 1];
    for (var i = 0; i < n - 1; i++) {
      if (t <= xs[i + 1]) {
        var h = xs[i + 1] - xs[i];
        if (h <= EPS) return ys[i + 1];
        var u = (t - xs[i]) / h;
        var u2 = u * u;
        var u3 = u2 * u;
        return (
          (2.0 * u3 - 3.0 * u2 + 1.0) * ys[i] +
          (u3 - 2.0 * u2 + u) * h * ms[i] +
          (-2.0 * u3 + 3.0 * u2) * ys[i + 1] +
          (u3 - u2) * h * ms[i + 1]
        );
      }
    }
    return ys[n - 1];
  }

  function buildScaleCameraCurve(knots) {
    var src = (Array.isArray(knots) && knots.length >= 2) ? knots : DEFAULT_SCALE_CAMERA_KNOTS;
    var n = src.length;
    var ts = new Array(n);
    var lnRs = new Array(n);
    var phis = new Array(n);
    var eYs = new Array(n);
    var tYs = new Array(n);
    var fovs = new Array(n);
    for (var i = 0; i < n; i++) {
      var k = src[i];
      ts[i] = k.t;
      lnRs[i] = Math.log(Math.max(1.0, k.radius_xz_m));
      phis[i] = k.azimuth_deg;
      eYs[i] = k.eye_y_m;
      tYs[i] = k.target_y_m;
      fovs[i] = k.fov_deg;
    }
    return {
      ts: ts,
      lnRs: lnRs,
      phis: phis,
      eYs: eYs,
      tYs: tYs,
      fovs: fovs,
      mLnR: computePchipSlopes(ts, lnRs),
      mPhi: computePchipSlopes(ts, phis),
      mEY: computePchipSlopes(ts, eYs),
      mTY: computePchipSlopes(ts, tYs),
      mFov: computePchipSlopes(ts, fovs)
    };
  }

  var DEFAULT_SCALE_CURVE = buildScaleCameraCurve(DEFAULT_SCALE_CAMERA_KNOTS);

  function classifyScaleStage(t) {
    if (t <= 1.4 + 1e-9) return 'far_overview';
    if (t <= 3.6 + 1e-9) return 'glide_to_mid';
    if (t <= 5.6 + 1e-9) return 'ring_crossing_closeup';
    if (t < 9.2 - 1e-9) return 'arrival_tracking';
    return 'arrived_hold';
  }

  /**
   * Evaluates the deterministic continuous 10-second scale-to-closeup camera rail
   * using logarithmic radial distance interpolation + monotone PCHIP cubic Hermite
   * easing (zero overshoot, zero structure collision, real ring_0 先遮后露 around t~4.6s).
   *
   * Returns { id, eye, target, up, position_world_m, target_world_m, up_world,
   *           vertical_fov_deg, near_m, far_m, stage, t, camDistToClimber, localShadowWeight }.
   */
  function evaluateScaleCamera(tSec, tripEval, spec) {
    var t = clamp((typeof tSec === 'number' && isFinite(tSec)) ? tSec : 0.0, 0.0, 10.0);
    var railSpec = spec && spec.cameras && spec.cameras.presets && spec.cameras.presets.cam_scale_tracking_10s;
    var curve = (railSpec && Array.isArray(railSpec.control_knots) && railSpec.control_knots.length >= 2)
      ? buildScaleCameraCurve(railSpec.control_knots)
      : DEFAULT_SCALE_CURVE;

    var radiusXZ = Math.exp(evalPchipChannel(t, curve.ts, curve.lnRs, curve.mLnR));
    var phiRad = evalPchipChannel(t, curve.ts, curve.phis, curve.mPhi) * DEG2RAD;
    var eyeY = evalPchipChannel(t, curve.ts, curve.eYs, curve.mEY);
    var tgtY = evalPchipChannel(t, curve.ts, curve.tYs, curve.mTY);
    var fovDeg = evalPchipChannel(t, curve.ts, curve.fovs, curve.mFov);

    var eye = [radiusXZ * Math.sin(phiRad), eyeY, radiusXZ * Math.cos(phiRad)];
    var target = [0.0, tgtY, 0.0];
    var up = [0.0, 1.0, 0.0];

    var nearM = (railSpec && typeof railSpec.near_m === 'number') ? railSpec.near_m : DEFAULTS.defaultNearM;
    var farM = (railSpec && typeof railSpec.far_m === 'number') ? railSpec.far_m : DEFAULTS.defaultFarM;

    var climberY;
    if (tripEval && typeof tripEval.y === 'number' && isFinite(tripEval.y)) {
      climberY = tripEval.y;
    } else if (typeof tripEval === 'number' && isFinite(tripEval)) {
      climberY = tripEval;
    } else {
      climberY = buildTripProfile(DEFAULTS.defaultStartY, DEFAULTS.defaultTargetY).evaluate(t).y;
    }

    var camDistToClimber = vec3Dist(eye, [0.0, climberY, 0.0]);
    var localShadowWeight = computeLocalShadowWeight(camDistToClimber, spec);
    var stage = classifyScaleStage(t);

    return {
      id: 'cam_scale_tracking_10s',
      eye: eye,
      target: target,
      up: up,
      position_world_m: eye,
      target_world_m: target,
      up_world: up,
      vertical_fov_deg: fovDeg,
      near_m: nearM,
      far_m: farM,
      stage: stage,
      t: t,
      camDistToClimber: camDistToClimber,
      localShadowWeight: localShadowWeight,
      follow_climber: false
    };
  }

  /**
   * Resolves any of the 7 H4b camera presets:
   *   cam_scale_tracking_10s, cam_overview_10seg, cam_mid_follow,
   *   cam_diag_closeup, cam_roller_macro, cam_rear_diag, cam_hero_oblique_h4.
   */
  function resolveCamera(cameraName, tSec, tripEval, spec) {
    var name = cameraName || (spec && spec.cameras && spec.cameras.default_camera) || 'cam_overview_10seg';
    if (name === 'cam_hero_oblique') {
      name = 'cam_hero_oblique_h4';
    }
    if (name === 'cam_scale_tracking_10s') {
      return evaluateScaleCamera(tSec, tripEval, spec);
    }

    var specPresets = (spec && spec.cameras && spec.cameras.presets) || {};
    var rawPreset = specPresets[name] || DEFAULT_CAMERA_PRESETS[name] || DEFAULT_CAMERA_PRESETS.cam_overview_10seg;
    var t = clamp((typeof tSec === 'number' && isFinite(tSec)) ? tSec : 0.0, 0.0, 10.0);

    var climberY;
    if (tripEval && typeof tripEval.y === 'number' && isFinite(tripEval.y)) {
      climberY = tripEval.y;
    } else if (typeof tripEval === 'number' && isFinite(tripEval)) {
      climberY = tripEval;
    } else {
      climberY = DEFAULTS.defaultStartY;
    }

    var resolved = resolveCameraForClimber(rawPreset, climberY);
    var vecs = extractCameraVectors(resolved);
    var fovDeg = (typeof resolved.vertical_fov_deg === 'number')
      ? resolved.vertical_fov_deg
      : DEFAULTS.defaultVerticalFovDeg;
    var nearM = (typeof resolved.near_m === 'number') ? resolved.near_m : DEFAULTS.defaultNearM;
    var farM = (typeof resolved.far_m === 'number') ? resolved.far_m : DEFAULTS.defaultFarM;

    var camDistToClimber = vec3Dist(vecs.eye, [0.0, climberY, 0.0]);
    var localShadowWeight = computeLocalShadowWeight(camDistToClimber, spec);

    return {
      id: resolved.id || name,
      eye: vecs.eye,
      target: vecs.target,
      up: vecs.up,
      position_world_m: vecs.eye,
      target_world_m: vecs.target,
      up_world: vecs.up,
      vertical_fov_deg: fovDeg,
      near_m: nearM,
      far_m: farM,
      stage: resolved.follow_climber ? 'follow_preset' : 'fixed_preset',
      t: t,
      camDistToClimber: camDistToClimber,
      localShadowWeight: localShadowWeight,
      follow_climber: Boolean(resolved.follow_climber)
    };
  }

  // =========================================================================
  // 6. Deterministic Metric Single-Trip Kinematic Profile Solver (Bit-Exact H4 Parity)
  // =========================================================================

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
  // 7. Generalized Modular Assembly Builder (2 / 3 / 10 Segments, Default 10)
  // =========================================================================

  function getPrototypeLocalBounds(protoKey) {
    var b = DEFAULT_PROTOTYPE_BOUNDS[protoKey];
    if (b) {
      return { min: [b.min[0], b.min[1], b.min[2]], max: [b.max[0], b.max[1], b.max[2]] };
    }
    return { min: [-1.0, -1.0, -1.0], max: [1.0, 1.0, 1.0] };
  }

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
    return protoKey.slice(-4) === '.glb' ? protoKey : ('../exp_elevator_h4/assets/meshes/' + protoKey + '.glb');
  }

  function extractSpecParams(spec) {
    var gc = (spec && spec.geometry_contract) || {};
    var sc = (spec && spec.scaling_contract) || {};
    var seg = gc.segment || {};
    var rails = gc.guide_rails || {};
    var ring = gc.coupling_ring || {};
    var ceRing = ring.counterexample_shrunk_bore || {};
    var climber = gc.climber || {};
    var rollers = climber.bogie_rollers || {};
    var brakes = climber.brake_calipers || {};
    var ko = (spec && spec.kinematics_and_operations) || {};
    var baseTrip = ko.baseline_trip || {};
    var ceG1 = (ko.counterexamples && ko.counterexamples.ce_g1_upper_joint_misaligned)
      || (ko.counterexamples && ko.counterexamples.ce_2_misaligned_rail)
      || {};

    var baseY = (typeof sc.base_y_m === 'number') ? sc.base_y_m : DEFAULTS.baseY;
    if (typeof sc.base_y_m !== 'number' && Array.isArray(seg.baseline_segments) && seg.baseline_segments.length > 0) {
      var s0 = seg.baseline_segments[0];
      if (s0 && Array.isArray(s0.origin_world_m)) {
        baseY = s0.origin_world_m[1];
      } else if (s0 && Array.isArray(s0.y_range_m)) {
        baseY = s0.y_range_m[0];
      }
    }

    var defaultNumSegments = (typeof sc.default_num_segments === 'number' && sc.default_num_segments >= 1)
      ? Math.floor(sc.default_num_segments)
      : DEFAULTS.defaultNumSegments;

    var rollerDefs = (Array.isArray(rollers.axles_local_m) && rollers.axles_local_m.length > 0)
      ? rollers.axles_local_m
      : DEFAULT_ROLLERS;
    var brakePads = (Array.isArray(brakes.pads) && brakes.pads.length > 0)
      ? brakes.pads
      : DEFAULT_BRAKE_PADS;

    return {
      defaultNumSegments: defaultNumSegments,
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
      ceMisalignedDxM: (typeof ceG1.offset_x_m === 'number') ? ceG1.offset_x_m : DEFAULTS.ceMisalignedDxM,
      ceMisalignedTiltDeg: (typeof ceG1.tilt_deg === 'number') ? ceG1.tilt_deg : DEFAULTS.ceMisalignedTiltDeg,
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
      prototypeId: pk.climberBody,
      glbFile: resolvePrototypeGlb(spec, pk.climberBody),
      modelMat: hullMat,
      normalMat: mat3NormalFromMat4(hullMat),
      localBounds: getPrototypeLocalBounds(pk.climberBody),
      socketId: 'climber_rail_carriage',
      parentId: 'tether_0',
      segmentId: null,
      partGroup: 'climber',
      isCladding: false,
      isRing: false,
      isClimber: true,
      isSegmentCore: false,
      isTether: false,
      climberPart: 'hull',
      faultInjected: false
    });

    // 2. Four 6-spoked guide rollers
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
        prototypeId: pk.climberRoller,
        glbFile: resolvePrototypeGlb(spec, pk.climberRoller),
        modelMat: rMat,
        normalMat: mat3NormalFromMat4(rMat),
        localBounds: getPrototypeLocalBounds(pk.climberRoller),
        socketId: 'climber_01.' + (rd.id || ('roller_' + r)),
        parentId: 'climber_01',
        segmentId: null,
        partGroup: 'climber_roller',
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

    // 3. Eight opposing brake caliper pads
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
        prototypeId: pk.climberBrakePad,
        glbFile: resolvePrototypeGlb(spec, pk.climberBrakePad),
        modelMat: bMat,
        normalMat: mat3NormalFromMat4(bMat),
        localBounds: getPrototypeLocalBounds(pk.climberBrakePad),
        socketId: 'climber_01.' + (bp.id || ('brake_pad_' + b)),
        parentId: 'climber_01',
        segmentId: null,
        partGroup: 'climber_brake',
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
   * Generalized deterministic modular elevator assembly builder for 2 / 3 / 10 segments.
   *
   * Supported config options:
   *   - numSegments: 2, 3, or 10 (default 10 for H4b)
   *   - claddingOverrides: e.g. { seg_5: 'cladding_ochre_service_v1' }
   *   - startY: -28.0 (baseline), etc.
   *   - targetStopY: +28.0 (baseline), +14.0, +72.0, etc.
   *   - ceShrunkRingBore: bool (injects ce_coupling_ring_shrunk_bore at ring index ceShrunkRingIndex, default 0)
   *   - ceShrunkRingIndex: int (default 0 -> ring_0)
   *   - ceMisalignedRail: bool (injects dx=+0.65m + 3.5deg tilt at segment ceMisalignedJointIndex + 1)
   *   - ceMisalignedJointIndex: int (default 0 -> joint_0/seg_1; set to 5 for joint_5/seg_6 CE_G1!)
   *   - tSec / initialTime_s: initial evaluation time (default 0.0)
   *   - tripOpts: optional overrides for buildTripProfile
   */
  function buildAssembly(spec, config) {
    var cfg = config || {};
    var params = extractSpecParams(spec);
    var pk = params.protoKeys;

    var numSegments = (typeof cfg.numSegments === 'number' && cfg.numSegments >= 1)
      ? Math.floor(cfg.numSegments)
      : params.defaultNumSegments;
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
    var ceShrunkRingIndex = (typeof cfg.ceShrunkRingIndex === 'number' && cfg.ceShrunkRingIndex >= 0)
      ? Math.floor(cfg.ceShrunkRingIndex)
      : 0;
    var ceMisalignedRail = Boolean(cfg.ceMisalignedRail);
    var ceMisalignedJointIndex = (typeof cfg.ceMisalignedJointIndex === 'number' && cfg.ceMisalignedJointIndex >= 0)
      ? Math.floor(cfg.ceMisalignedJointIndex)
      : 0;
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
      prototypeId: pk.tether,
      glbFile: resolvePrototypeGlb(spec, pk.tether),
      modelMat: tetherMat,
      normalMat: mat3NormalFromMat4(tetherMat),
      localBounds: getPrototypeLocalBounds(pk.tether),
      socketId: 'world_tether_axis',
      parentId: 'world',
      segmentId: null,
      partGroup: 'tether',
      isCladding: false,
      isRing: false,
      isClimber: false,
      isSegmentCore: false,
      isTether: true,
      climberPart: null,
      faultInjected: false
    });

    // 2. Standard Segment Cores + Replaceable Outer Cladding
    var faultSegIndex = ceMisalignedJointIndex + 1;
    for (var i = 0; i < numSegments; i++) {
      var segId = 'seg_' + i;
      var yBase = baseY + i * L_seg;
      var yTop = yBase + L_seg;
      var isFaultSeg = (ceMisalignedRail && i === faultSegIndex);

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
        prototypeId: pk.segmentCore,
        glbFile: resolvePrototypeGlb(spec, pk.segmentCore),
        modelMat: segMat,
        normalMat: mat3NormalFromMat4(segMat),
        localBounds: getPrototypeLocalBounds(pk.segmentCore),
        socketId: (i === 0) ? 'tether_anchor_0' : ('seg_' + (i - 1) + '.socket_top'),
        parentId: (i === 0) ? 'tether_0' : ('seg_' + (i - 1)),
        segmentId: segId,
        partGroup: 'segment_core',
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

      var cladProto = claddingOverrides[segId]
        || claddingOverrides[segId + '_cladding']
        || pk.claddingDefault;

      staticInstances.push({
        id: segId + '_cladding',
        prototype: cladProto,
        prototypeId: cladProto,
        glbFile: resolvePrototypeGlb(spec, cladProto),
        modelMat: mat4Clone(segMat),
        normalMat: mat3NormalFromMat4(segMat),
        localBounds: getPrototypeLocalBounds(cladProto),
        socketId: segId + '.cladding_sockets',
        parentId: segId,
        segmentId: segId,
        partGroup: 'cladding',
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

    // 3. Strengthened Coupling Rings strictly between adjacent segments (N - 1 rings)
    var joints = [];
    var railX = params.railWorkfaceX;

    for (var j = 0; j < numSegments - 1; j++) {
      var lowerSeg = segmentMats[j];
      var upperSeg = segmentMats[j + 1];
      var yJoint = lowerSeg.yTop;
      var ringId = 'ring_' + j;
      var isFaultRing = (ceShrunkRingBore && j === ceShrunkRingIndex);
      var ringProto = isFaultRing ? pk.ceShrunkRing : pk.couplingRing;
      var ringMat = mat4FromTranslation([0.0, yJoint, 0.0]);

      staticInstances.push({
        id: ringId,
        prototype: ringProto,
        prototypeId: ringProto,
        glbFile: resolvePrototypeGlb(spec, ringProto),
        modelMat: ringMat,
        normalMat: mat3NormalFromMat4(ringMat),
        localBounds: getPrototypeLocalBounds(ringProto),
        socketId: 'joint_' + j,
        parentId: lowerSeg.id,
        segmentId: null,
        partGroup: 'coupling_ring',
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
        index: j,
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
          label: 'Relocated stop dock on seg_1 (+14m)',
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
          label: 'Segment ' + sIdx + ' Dock (+' + dockY.toFixed(0) + 'm)',
          segmentId: 'seg_' + sIdx,
          yWorld: dockY,
          isStart: Math.abs(startY - dockY) < 1e-6,
          isTarget: Math.abs(targetStopY - dockY) < 1e-6
        });
      }
    }

    // 5. Climber dynamic instances at initialT + pure evaluator at any tSec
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
        ceShrunkRingIndex: ceShrunkRingIndex,
        ceMisalignedRail: ceMisalignedRail,
        ceMisalignedJointIndex: ceMisalignedJointIndex,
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
    DEFAULT_PROTOTYPE_BOUNDS: DEFAULT_PROTOTYPE_BOUNDS,
    DEFAULT_CAMERA_PRESETS: DEFAULT_CAMERA_PRESETS,
    DEFAULT_SCALE_CAMERA_KNOTS: DEFAULT_SCALE_CAMERA_KNOTS,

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

    // Frustum Culling (Gribb-Hartmann WebGL2 NDC [-1, 1]^3)
    extractFrustumPlanes: extractFrustumPlanes,
    transformAabb: transformAabb,
    isAabbInFrustum: isAabbInFrustum,

    // Camera, Screen Metrics, Planet & Shadow Cascades
    buildOrthonormalCameraAxes: buildOrthonormalCameraAxes,
    resolveCameraForClimber: resolveCameraForClimber,
    evaluateScaleCamera: evaluateScaleCamera,
    resolveCamera: resolveCamera,
    getCameraBasis: getCameraBasis,
    worldDirToCameraView: worldDirToCameraView,
    worldToPlanetFixed: worldToPlanetFixed,
    planetFixedToWorld: planetFixedToWorld,
    raySphereIntersect: raySphereIntersect,
    computeCameraProjectionMatrix: computeCameraProjectionMatrix,
    projectWorldToScreen: projectWorldToScreen,
    computeClimberScreenMetrics: computeClimberScreenMetrics,
    buildLightViewProj: buildLightViewProj,
    buildTexelSnappedLocalShadow: buildTexelSnappedLocalShadow,
    computeLocalShadowWeight: computeLocalShadowWeight,

    // Quintic Helpers & Single-Trip Kinematics (Bit-Exact H4 Parity)
    quinticStep: quinticStep,
    quinticStepDeriv: quinticStepDeriv,
    quinticStepDeriv2: quinticStepDeriv2,
    quinticStepIntegral: quinticStepIntegral,
    buildTripProfile: buildTripProfile,
    createTripController: createTripController,

    // Modular Assembly Builder
    getPrototypeLocalBounds: getPrototypeLocalBounds,
    resolvePrototypeGlb: resolvePrototypeGlb,
    buildAssembly: buildAssembly,
    evaluateAssemblyAt: evaluateAssemblyAt
  };
});
