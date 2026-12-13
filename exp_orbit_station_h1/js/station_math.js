/**
 * Starfire-I Orbital Ring Logistics Station (Experiment H1)
 * Exact Right-Handed 3D Math, Camera Projection, Planet-Fixed Transform,
 * Ray-Sphere Intersection, and Deterministic Loop Evaluators.
 *
 * Conventions (aligned with station_spec.json, js/world/layer0_planet.js, js/world/shaders.js):
 * - Right-handed 3D world space (+X starboard, +Y orbital up, +Z forward docking axis)
 * - Column-major WebGL mat4 (Float32Array(16)) and mat3 (Float32Array(9))
 * - WebGL camera view space: +X = right, +Y = upOrtho, -Z = forward (so +Z = -forward)
 * - Strict 3D lighting rule: sun_dir_view = R_world_to_view * sun_dir_world
 *
 * Exposes window.H1StationMath in browser environments and module.exports in Node/CommonJS.
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H1StationMath = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var DEG2RAD = Math.PI / 180.0;
  var RAD2DEG = 180.0 / Math.PI;
  var TWO_PI = Math.PI * 2.0;
  var EPS = 1e-12;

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

  // =========================================================================
  // 2. Column-Major WebGL Mat4 & Mat3 Math
  // =========================================================================

  function mat4Identity() {
    var out = new Float32Array(16);
    out[0] = 1.0;
    out[5] = 1.0;
    out[10] = 1.0;
    out[15] = 1.0;
    return out;
  }

  /**
   * Column-major matrix multiplication: out = a * b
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
   * Standard right-handed WebGL perspective projection (NDC z in [-1, +1]).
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

  function buildOrthonormalCameraAxes(eye, target, upHint) {
    var upIn = upHint || [0.0, 1.0, 0.0];
    var forward = vec3Normalize(vec3Sub(target, eye));
    if (vec3Len(forward) < EPS) {
      forward = [0.0, 0.0, -1.0];
    }

    var rightRaw = vec3Cross(forward, upIn);
    if (vec3Len(rightRaw) < 1e-8) {
      // Degenerate fallback when viewing straight along upHint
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
    // Column 0
    out[0] = r[0];
    out[1] = u[0];
    out[2] = -f[0];
    out[3] = 0.0;
    // Column 1
    out[4] = r[1];
    out[5] = u[1];
    out[6] = -f[1];
    out[7] = 0.0;
    // Column 2
    out[8] = r[2];
    out[9] = u[2];
    out[10] = -f[2];
    out[11] = 0.0;
    // Column 3 (translation = -R_world_to_view * eye)
    out[12] = -vec3Dot(r, eye);
    out[13] = -vec3Dot(u, eye);
    out[14] = vec3Dot(f, eye);
    out[15] = 1.0;
    return out;
  }

  function mat4FromTranslation(t) {
    var out = mat4Identity();
    out[12] = t[0];
    out[13] = t[1];
    out[14] = t[2];
    return out;
  }

  /**
   * Right-handed rotation about +Z axis by rad radians.
   */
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

  /**
   * Intrinsic Y-X-Z Euler rotation matrix: R = R_y(yaw) * R_x(pitch) * R_z(roll).
   * Angles are in degrees, right-handed about +Y, +X, +Z respectively.
   */
  function mat4FromEulerYXZ(yawDeg, pitchDeg, rollDeg) {
    var y = yawDeg * DEG2RAD;
    var x = pitchDeg * DEG2RAD;
    var z = rollDeg * DEG2RAD;

    var cy = Math.cos(y), sy = Math.sin(y);
    var cx = Math.cos(x), sx = Math.sin(x);
    var cz = Math.cos(z), sz = Math.sin(z);

    var out = new Float32Array(16);
    // Column 0
    out[0] = cy * cz + sy * sx * sz;
    out[1] = cx * sz;
    out[2] = -sy * cz + cy * sx * sz;
    out[3] = 0.0;
    // Column 1
    out[4] = -cy * sz + sy * sx * cz;
    out[5] = cx * cz;
    out[6] = sy * sz + cy * sx * cz;
    out[7] = 0.0;
    // Column 2
    out[8] = sy * cx;
    out[9] = -sx;
    out[10] = cy * cx;
    out[11] = 0.0;
    // Column 3
    out[12] = 0.0;
    out[13] = 0.0;
    out[14] = 0.0;
    out[15] = 1.0;
    return out;
  }

  /**
   * Exact inverse of a rigid-body transform M = [R | t; 0 | 1] where R is orthonormal:
   * M^-1 = [R^T | -R^T * t; 0 | 1].
   */
  function mat4InvertRigid(m) {
    var out = new Float32Array(16);
    var r00 = m[0], r10 = m[1], r20 = m[2];
    var r01 = m[4], r11 = m[5], r21 = m[6];
    var r02 = m[8], r12 = m[9], r22 = m[10];
    var tx = m[12], ty = m[13], tz = m[14];

    // Transpose upper 3x3
    out[0] = r00; out[1] = r01; out[2] = r02; out[3] = 0.0;
    out[4] = r10; out[5] = r11; out[6] = r12; out[7] = 0.0;
    out[8] = r20; out[9] = r21; out[10] = r22; out[11] = 0.0;

    // -R^T * t
    out[12] = -(r00 * tx + r10 * ty + r20 * tz);
    out[13] = -(r01 * tx + r11 * ty + r21 * tz);
    out[14] = -(r02 * tx + r12 * ty + r22 * tz);
    out[15] = 1.0;
    return out;
  }

  /**
   * Column-major 3x3 normal matrix = inverse(transpose(upper3x3(m))) = cofactor(A) / det(A).
   * Preserves exact normals for both rigid transforms and non-uniformly scaled models.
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
  // 3. Camera Basis, Lighting Space Transform, & Projection
  // =========================================================================

  function extractCameraVectors(camSpec) {
    var eyeSrc = camSpec.position_world_m || camSpec.eye || camSpec.position || [0.0, 0.0, 100.0];
    var targetSrc = camSpec.target_world_m || camSpec.target || [0.0, 0.0, 0.0];
    var upSrc = camSpec.up_world || camSpec.up || [0.0, 1.0, 0.0];
    return {
      eye: [eyeSrc[0], eyeSrc[1], eyeSrc[2]],
      target: [targetSrc[0], targetSrc[1], targetSrc[2]],
      up: [upSrc[0], upSrc[1], upSrc[2]]
    };
  }

  /**
   * Computes orthonormal camera basis and world->view transforms from a camera spec.
   */
  function getCameraBasis(camSpec) {
    var vecs = extractCameraVectors(camSpec);
    var axes = buildOrthonormalCameraAxes(vecs.eye, vecs.target, vecs.up);
    var viewMat = mat4LookAt(vecs.eye, vecs.target, vecs.up);

    // Column-major 3x3 rotation R_world_to_view (upper-left of viewMat)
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

  /**
   * Transforms a 3D world-space direction vector into WebGL camera view space:
   *   vx =  dot(d, right)
   *   vy =  dot(d, upOrtho)
   *   vz = -dot(d, forward)
   * Strictly enforces 3D world-to-view lighting invariance across Camera A / B.
   */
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

  /**
   * Exact analytical match to js/world/shaders.js `invTiltAndRot(v, tilt, rotY)`.
   * Transforms a world/view-aligned unit normal into planet-fixed coordinates:
   *   1. t  = R_x(+tilt) * nWorld
   *   2. sn = R_y(-rotY) * t
   */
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

  /**
   * Exact inverse of worldToPlanetFixed (matches js/world/layer0_planet.js projectLonLatToScreen).
   */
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

  /**
   * Builds full camera view, projection, combined viewProj, and orthonormal basis.
   */
  function computeCameraProjectionMatrix(camSpec, aspect, spec) {
    var basis = getCameraBasis(camSpec);
    var cams = (spec && spec.cameras) ? spec.cameras : {};
    var vfovDeg = (typeof camSpec.vertical_fov_deg === 'number')
      ? camSpec.vertical_fov_deg
      : (typeof cams.vertical_fov_deg === 'number' ? cams.vertical_fov_deg : 37.8);
    var near = (typeof camSpec.near_m === 'number')
      ? camSpec.near_m
      : (typeof cams.near_m === 'number' ? cams.near_m : 10.0);
    var far = (typeof camSpec.far_m === 'number')
      ? camSpec.far_m
      : (typeof cams.far_m === 'number' ? cams.far_m : 16000.0);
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
      basis: basis
    };
  }

  /**
   * Projects a 3D world-space point into 2D screen coordinates (top-left origin).
   * Returns { sx, sy, u, v, depth, ndcX, ndcY, visible } with zero NaNs even behind camera.
   */
  function projectWorldToScreen(ptWorld, camSpec, width, height, vfovDeg) {
    var basis = (camSpec && camSpec.right && camSpec.upOrtho && camSpec.forward && camSpec.eye)
      ? camSpec
      : getCameraBasis(camSpec);
    var w = (typeof width === 'number' && width > 0) ? width : 1920.0;
    var h = (typeof height === 'number' && height > 0) ? height : 1080.0;
    var vfov = (typeof vfovDeg === 'number' && isFinite(vfovDeg))
      ? vfovDeg
      : (typeof camSpec.vertical_fov_deg === 'number' ? camSpec.vertical_fov_deg : 37.8);
    var near = (typeof camSpec.near_m === 'number') ? camSpec.near_m : 10.0;
    var far = (typeof camSpec.far_m === 'number') ? camSpec.far_m : 16000.0;

    var aspect = w / h;
    var rel = vec3Sub(ptWorld, basis.eye);
    var vx = vec3Dot(rel, basis.right);
    var vy = vec3Dot(rel, basis.upOrtho);
    var depth = vec3Dot(rel, basis.forward); // = -vz (> 0 in front of camera)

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

  // =========================================================================
  // 4. Analytical Ray-Sphere Intersection (Exact Metric Occlusion)
  // =========================================================================

  /**
   * Analytical ray-sphere intersection.
   * Normalizes rd so tNear and tFar are exact metric distances in world units.
   * Returns { hit, tNear, tFar, hitPoint, hitNormal }.
   */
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

  // =========================================================================
  // 5. Deterministic Loop Evaluators (Habitat Ring & Cargo Shuttle)
  // =========================================================================

  function wrapLoopTime(tSec, duration) {
    var d = (typeof duration === 'number' && isFinite(duration) && duration > 0.0) ? duration : 10.0;
    var t = ((tSec % d) + d) % d;
    return t === 0.0 ? 0.0 : t;
  }

  /**
   * Evaluates rotating habitat ring angle in radians at time tSec.
   * Exact loop wrap at t = 0 and t = duration_s (10.0 s -> 2*PI rad -> identical state).
   */
  function evaluateRingAngle(spec, tSec) {
    var ring = spec && spec.objects && spec.objects.habitat_ring_rotating;
    var duration = (spec && spec.playback && spec.playback.duration_s) || 10.0;
    var initAngle = (ring && typeof ring.initial_angle_rad === 'number') ? ring.initial_angle_rad : 0.0;
    var omega = (ring && typeof ring.angular_velocity_rad_s === 'number') ? ring.angular_velocity_rad_s : (TWO_PI / duration);
    var tWrapped = wrapLoopTime(tSec, duration);
    return initAngle + omega * tWrapped;
  }

  // --- Fritsch-Carlson Monotone Cubic Hermite (PCHIP) Cache for Shuttle Keyframes ---

  var shuttleSplineCache = typeof WeakMap === 'function' ? new WeakMap() : null;

  function computePchipSlopes(ts, ys) {
    var n = ts.length;
    var m = new Array(n);
    if (n <= 1) {
      if (n === 1) m[0] = 0.0;
      return m;
    }

    var h = new Array(n - 1);
    var d = new Array(n - 1);
    for (var i = 0; i < n - 1; i++) {
      h[i] = Math.max(EPS, ts[i + 1] - ts[i]);
      d[i] = (ys[i + 1] - ys[i]) / h[i];
    }

    if (n === 2) {
      m[0] = d[0];
      m[1] = d[0];
      return m;
    }

    // Interior knots: weighted harmonic mean (strictly monotone, zero overshoot on plateaus)
    for (var k = 1; k < n - 1; k++) {
      if (d[k - 1] * d[k] <= 0.0) {
        m[k] = 0.0;
      } else {
        var w1 = 2.0 * h[k] + h[k - 1];
        var w2 = h[k] + 2.0 * h[k - 1];
        m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k]);
      }
    }

    // Left endpoint (shape-preserving 3-point estimate)
    var d0 = ((2.0 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1]);
    if (d0 * d[0] <= 0.0) {
      d0 = 0.0;
    } else if (d[0] * d[1] <= 0.0 && Math.abs(d0) > 3.0 * Math.abs(d[0])) {
      d0 = 3.0 * d[0];
    }
    m[0] = d0;

    // Right endpoint (shape-preserving 3-point estimate)
    var last = n - 2;
    var dn = ((2.0 * h[last] + h[last - 1]) * d[last] - h[last] * d[last - 1]) / (h[last] + h[last - 1]);
    if (dn * d[last] <= 0.0) {
      dn = 0.0;
    } else if (d[last] * d[last - 1] <= 0.0 && Math.abs(dn) > 3.0 * Math.abs(d[last])) {
      dn = 3.0 * d[last];
    }
    m[n - 1] = dn;

    return m;
  }

  function evalHermite(t, t0, t1, y0, y1, m0, m1) {
    var h = Math.max(EPS, t1 - t0);
    var s = Math.max(0.0, Math.min(1.0, (t - t0) / h));
    var s2 = s * s;
    var s3 = s2 * s;

    var h00 = 2.0 * s3 - 3.0 * s2 + 1.0;
    var h10 = s3 - 2.0 * s2 + s;
    var h01 = -2.0 * s3 + 3.0 * s2;
    var h11 = s3 - s2;
    var val = h00 * y0 + h10 * h * m0 + h01 * y1 + h11 * h * m1;

    var dh00 = (6.0 * s2 - 6.0 * s) / h;
    var dh10 = 3.0 * s2 - 4.0 * s + 1.0;
    var dh01 = (-6.0 * s2 + 6.0 * s) / h;
    var dh11 = 3.0 * s2 - 2.0 * s;
    var deriv = dh00 * y0 + dh10 * m0 + dh01 * y1 + dh11 * m1;

    return { val: val, deriv: deriv };
  }

  function buildShuttleSplineData(keyframes) {
    var n = keyframes.length;
    // Detect trailing invisible loop_reset transition so its teleport jump never pollutes docking tangents.
    var hasHiddenReset = (
      n >= 3 && (
        keyframes[n - 1].phase === 'loop_reset' ||
        (keyframes[n - 2].alpha === 0.0 && keyframes[n - 1].alpha === 0.0)
      )
    );
    var activeCount = hasHiddenReset ? (n - 1) : n;

    var ts = new Array(activeCount);
    var px = new Array(activeCount);
    var py = new Array(activeCount);
    var pz = new Array(activeCount);
    var yaw = new Array(activeCount);
    var pitch = new Array(activeCount);
    var roll = new Array(activeCount);
    var rcs = new Array(activeCount);
    var alpha = new Array(activeCount);

    for (var i = 0; i < activeCount; i++) {
      var kf = keyframes[i];
      ts[i] = kf.t;
      px[i] = kf.pos_m[0];
      py[i] = kf.pos_m[1];
      pz[i] = kf.pos_m[2];
      yaw[i] = kf.yaw_deg;
      pitch[i] = kf.pitch_deg;
      roll[i] = kf.roll_deg;
      rcs[i] = kf.rcs_brake;
      alpha[i] = kf.alpha;
    }

    return {
      keyframes: keyframes,
      activeCount: activeCount,
      hasHiddenReset: hasHiddenReset,
      activeEndT: ts[activeCount - 1],
      ts: ts,
      channels: {
        px: { y: px, m: computePchipSlopes(ts, px) },
        py: { y: py, m: computePchipSlopes(ts, py) },
        pz: { y: pz, m: computePchipSlopes(ts, pz) },
        yaw: { y: yaw, m: computePchipSlopes(ts, yaw) },
        pitch: { y: pitch, m: computePchipSlopes(ts, pitch) },
        roll: { y: roll, m: computePchipSlopes(ts, roll) },
        rcs: { y: rcs, m: computePchipSlopes(ts, rcs) },
        alpha: { y: alpha, m: computePchipSlopes(ts, alpha) }
      }
    };
  }

  function getShuttleSplineData(keyframes) {
    if (shuttleSplineCache && shuttleSplineCache.has(keyframes)) {
      return shuttleSplineCache.get(keyframes);
    }
    var data = buildShuttleSplineData(keyframes);
    if (shuttleSplineCache) {
      shuttleSplineCache.set(keyframes, data);
    }
    return data;
  }

  /**
   * Evaluates cargo shuttle 6-DOF pose, RCS brake intensity, visibility alpha,
   * flight phase, instantaneous speed (m/s), and modelMat at time tSec.
   *
   * Uses Fritsch-Carlson monotone cubic Hermite (PCHIP) across the visible docking
   * corridor (guaranteeing zero lateral wobble/overshoot inside the docking bay) and
   * smoothstep across the enclosed invisible loop_reset interval, with exact loop
   * wrap continuity between t = 0.0 and t = duration_s (10.0 s).
   */
  function evaluateShuttleState(spec, tSec) {
    var playback = (spec && spec.playback) ? spec.playback : {};
    var duration = (typeof playback.duration_s === 'number' && playback.duration_s > 0) ? playback.duration_s : 10.0;
    var keyframes = playback.shuttle_keyframes;
    if (!keyframes || keyframes.length === 0) {
      var idMat = mat4Identity();
      return {
        pos: [0.0, 0.0, 0.0],
        yawDeg: 0.0,
        pitchDeg: 0.0,
        rollDeg: 0.0,
        rcsBrake: 0.0,
        alpha: 0.0,
        phase: 'idle',
        speedMps: 0.0,
        modelMat: idMat
      };
    }

    var t = wrapLoopTime(tSec, duration);
    var data = getShuttleSplineData(keyframes);

    var pos, yawDeg, pitchDeg, rollDeg, rcsBrake, alpha, phase, speedMps;

    if (data.hasHiddenReset && t > data.activeEndT) {
      // Hidden reset segment (shuttle enclosed at alpha = 0 -> returns smoothly to t = 0 start)
      var kA = keyframes[data.activeCount - 1];
      var kB = keyframes[data.activeCount];
      var span = Math.max(EPS, kB.t - kA.t);
      var u = Math.max(0.0, Math.min(1.0, (t - kA.t) / span));
      var s = u * u * (3.0 - 2.0 * u);

      pos = vec3Lerp(kA.pos_m, kB.pos_m, s);
      yawDeg = kA.yaw_deg + (kB.yaw_deg - kA.yaw_deg) * s;
      pitchDeg = kA.pitch_deg + (kB.pitch_deg - kA.pitch_deg) * s;
      rollDeg = kA.roll_deg + (kB.roll_deg - kA.roll_deg) * s;
      rcsBrake = kA.rcs_brake + (kB.rcs_brake - kA.rcs_brake) * s;
      alpha = Math.max(0.0, Math.min(1.0, kA.alpha + (kB.alpha - kA.alpha) * s));
      phase = (u >= 0.999999) ? kB.phase : kA.phase;
      speedMps = 0.0;
    } else {
      // Locate active flight segment [idx, idx + 1]
      var ts = data.ts;
      var lastActive = data.activeCount - 1;
      var idx = 0;
      if (t >= ts[lastActive]) {
        idx = Math.max(0, lastActive - 1);
      } else {
        for (var i = 0; i < lastActive; i++) {
          if (t >= ts[i] && t <= ts[i + 1]) {
            idx = i;
            break;
          }
        }
      }

      var t0 = ts[idx];
      var t1 = ts[idx + 1];
      var ch = data.channels;
      var ex = evalHermite(t, t0, t1, ch.px.y[idx], ch.px.y[idx + 1], ch.px.m[idx], ch.px.m[idx + 1]);
      var ey = evalHermite(t, t0, t1, ch.py.y[idx], ch.py.y[idx + 1], ch.py.m[idx], ch.py.m[idx + 1]);
      var ez = evalHermite(t, t0, t1, ch.pz.y[idx], ch.pz.y[idx + 1], ch.pz.m[idx], ch.pz.m[idx + 1]);
      var eYaw = evalHermite(t, t0, t1, ch.yaw.y[idx], ch.yaw.y[idx + 1], ch.yaw.m[idx], ch.yaw.m[idx + 1]);
      var ePitch = evalHermite(t, t0, t1, ch.pitch.y[idx], ch.pitch.y[idx + 1], ch.pitch.m[idx], ch.pitch.m[idx + 1]);
      var eRoll = evalHermite(t, t0, t1, ch.roll.y[idx], ch.roll.y[idx + 1], ch.roll.m[idx], ch.roll.m[idx + 1]);
      var eRcs = evalHermite(t, t0, t1, ch.rcs.y[idx], ch.rcs.y[idx + 1], ch.rcs.m[idx], ch.rcs.m[idx + 1]);
      var eAlpha = evalHermite(t, t0, t1, ch.alpha.y[idx], ch.alpha.y[idx + 1], ch.alpha.m[idx], ch.alpha.m[idx + 1]);

      pos = [ex.val, ey.val, ez.val];
      yawDeg = eYaw.val;
      pitchDeg = ePitch.val;
      rollDeg = eRoll.val;
      rcsBrake = Math.max(0.0, Math.min(1.0, eRcs.val));
      alpha = Math.max(0.0, Math.min(1.0, eAlpha.val));
      speedMps = Math.sqrt(ex.deriv * ex.deriv + ey.deriv * ey.deriv + ez.deriv * ez.deriv);
      phase = (Math.abs(t - t1) < 1e-9) ? keyframes[idx + 1].phase : keyframes[idx].phase;
    }

    var modelMat = mat4Mul(
      mat4FromTranslation(pos),
      mat4FromEulerYXZ(yawDeg, pitchDeg, rollDeg)
    );

    return {
      pos: pos,
      yawDeg: yawDeg,
      pitchDeg: pitchDeg,
      rollDeg: rollDeg,
      rcsBrake: rcsBrake,
      alpha: alpha,
      phase: phase,
      speedMps: speedMps,
      modelMat: modelMat
    };
  }

  // =========================================================================
  // 6. Spec Diagnostic Helpers (Clearance & Orbit Delta Verification)
  // =========================================================================

  /**
   * Computes conservative bounding-sphere and exact cylinder-to-sphere clearance
   * between the rotating habitat ring and the planet surface.
   */
  function computePlanetRingClearance(spec) {
    var pc = spec.planet.center_world_m;
    var pr = spec.planet.radius_world_m;
    var ring = spec.objects.habitat_ring_rotating;
    var ringR = ring.outer_radius_m;
    var ringHalfZ = ring.axial_thickness_m * 0.5;

    var originDist = vec3Len(pc);
    var boundingSphereClearanceM = originDist - pr - ringR;

    var pxy = Math.sqrt(pc[0] * pc[0] + pc[1] * pc[1]);
    var clampedXY = Math.min(pxy, ringR);
    var scale = pxy > EPS ? (clampedXY / pxy) : 0.0;
    var qx = pc[0] * scale;
    var qy = pc[1] * scale;
    var qz = Math.max(-ringHalfZ, Math.min(ringHalfZ, pc[2]));
    var exactSurfaceClearanceM = vec3Dist(pc, [qx, qy, qz]) - pr;

    return {
      originToSurfaceM: originDist - pr,
      boundingSphereClearanceM: boundingSphereClearanceM,
      exactSurfaceClearanceM: exactSurfaceClearanceM
    };
  }

  /**
   * Computes signed azimuth orbit delta (degrees around world +Y) from camA to camB.
   */
  function computeCameraOrbitDeltaDeg(camA, camB) {
    var pA = extractCameraVectors(camA).eye;
    var pB = extractCameraVectors(camB).eye;
    var azA = Math.atan2(pA[0], pA[2]);
    var azB = Math.atan2(pB[0], pB[2]);
    var delta = (azB - azA) * RAD2DEG;
    while (delta > 180.0) delta -= 360.0;
    while (delta < -180.0) delta += 360.0;
    return delta;
  }

  return {
    DEG2RAD: DEG2RAD,
    RAD2DEG: RAD2DEG,
    TWO_PI: TWO_PI,

    vec3Normalize: vec3Normalize,
    vec3Sub: vec3Sub,
    vec3Add: vec3Add,
    vec3Scale: vec3Scale,
    vec3Dot: vec3Dot,
    vec3Cross: vec3Cross,
    vec3Len: vec3Len,
    vec3Dist: vec3Dist,
    vec3Lerp: vec3Lerp,

    mat4Identity: mat4Identity,
    mat4Mul: mat4Mul,
    mat4Perspective: mat4Perspective,
    mat4LookAt: mat4LookAt,
    mat4FromTranslation: mat4FromTranslation,
    mat4FromRotationZ: mat4FromRotationZ,
    mat4FromEulerYXZ: mat4FromEulerYXZ,
    mat4InvertRigid: mat4InvertRigid,
    mat3NormalFromMat4: mat3NormalFromMat4,
    mat4TransformPoint: mat4TransformPoint,
    mat4TransformDir: mat4TransformDir,
    mat3MulVec3: mat3MulVec3,

    getCameraBasis: getCameraBasis,
    worldDirToCameraView: worldDirToCameraView,
    worldToPlanetFixed: worldToPlanetFixed,
    planetFixedToWorld: planetFixedToWorld,
    projectWorldToScreen: projectWorldToScreen,
    raySphereIntersect: raySphereIntersect,
    evaluateRingAngle: evaluateRingAngle,
    evaluateShuttleState: evaluateShuttleState,
    computeCameraProjectionMatrix: computeCameraProjectionMatrix,

    computePlanetRingClearance: computePlanetRingClearance,
    computeCameraOrbitDeltaDeg: computeCameraOrbitDeltaDeg
  };
});
