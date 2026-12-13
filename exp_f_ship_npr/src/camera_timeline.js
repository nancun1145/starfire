// Locked world coordinate system, exact Harbor Review C 29 mm camera math,
// and deterministic 10-second motion + local lamp sweep timeline.
// World coordinates: Z-up right-handed meters (+X right, +Y forward into river, +Z up, water Z = 0).

export const LOCKED_SEED = 1337;
export const TIMELINE_DURATION = 10.0;
export const SCENES = ['neutral_stress', 'harbor_cruise', 'harbor_stress'];
export const MODES = ['f0_off', 'f0_on', 'f1', 'f3'];
export const DIAG_MODES = [
  'f3_stroke',
  'f3_screen',
  'f3_screen_stroke',
  'mask',
  'depth',
  'bg_only',
];

function clamp(x, lo, hi) {
  return x < lo ? lo : x > hi ? hi : x;
}

function ss(edge0, edge1, x) {
  const t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
  return t * t * (3.0 - 2.0 * t);
}

function normalize3(v) {
  const len = Math.hypot(v[0], v[1], v[2]);
  if (len <= 1e-12) return [0.0, 0.0, 1.0];
  return [v[0] / len, v[1] / len, v[2] / len];
}

function cross3(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}

function dot3(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

// Column-major 4x4 matrix multiply: out = A * B
function mulMat4(A, B) {
  const out = new Float32Array(16);
  for (let col = 0; col < 4; col++) {
    const b0 = B[col * 4 + 0];
    const b1 = B[col * 4 + 1];
    const b2 = B[col * 4 + 2];
    const b3 = B[col * 4 + 3];
    out[col * 4 + 0] = A[0] * b0 + A[4] * b1 + A[8] * b2 + A[12] * b3;
    out[col * 4 + 1] = A[1] * b0 + A[5] * b1 + A[9] * b2 + A[13] * b3;
    out[col * 4 + 2] = A[2] * b0 + A[6] * b1 + A[10] * b2 + A[14] * b3;
    out[col * 4 + 3] = A[3] * b0 + A[7] * b1 + A[11] * b2 + A[15] * b3;
  }
  return out;
}

// Right-handed OpenGL lookAt (camera looks down -Z_cam, +X_cam right, +Y_cam up)
function makeLookAt(eye, target, up) {
  const fwd = normalize3([target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]]);
  const right = normalize3(cross3(fwd, up));
  const camUp = cross3(right, fwd);
  const zAxis = [-fwd[0], -fwd[1], -fwd[2]];

  return new Float32Array([
    // Column 0
    right[0],
    camUp[0],
    zAxis[0],
    0.0,
    // Column 1
    right[1],
    camUp[1],
    zAxis[1],
    0.0,
    // Column 2
    right[2],
    camUp[2],
    zAxis[2],
    0.0,
    // Column 3
    -dot3(right, eye),
    -dot3(camUp, eye),
    -dot3(zAxis, eye),
    1.0,
  ]);
}

// Standard OpenGL perspective matrix (NDC Z in [-1, +1])
function makePerspective(vfovRad, aspect, near, far) {
  const f = 1.0 / Math.tan(vfovRad * 0.5);
  const invRange = 1.0 / (near - far);
  return new Float32Array([
    // Column 0
    f / aspect,
    0.0,
    0.0,
    0.0,
    // Column 1
    0.0,
    f,
    0.0,
    0.0,
    // Column 2
    0.0,
    0.0,
    (far + near) * invRange,
    -1.0,
    // Column 3
    0.0,
    0.0,
    2.0 * far * near * invRange,
    0.0,
  ]);
}

// Fixed world sun & hemisphere ambient (empirically verified Harbor C base.webp lighting).
// Identical across all modes and scenes; NEVER rotated with the ship.
const SUN_DIR = normalize3([0.67, -0.35, 0.68]);
const SUN_COLOR = [1.0, 0.87, 0.66];
const SUN_INTENSITY = 2.00;
const SKY_COLOR = [0.64, 0.72, 0.76];
const GROUND_COLOR = [0.34, 0.44, 0.39];
const AMB_INTENSITY = 0.88;
const EXPOSURE = 1.05;

const LAMP_COLOR = [1.0, 0.50, 0.14];
const LAMP_RADIUS = 6.2;

export function getCamera(sceneId, width, height) {
  const w = Math.max(1, width);
  const h = Math.max(1, height);
  const fPx = (29.0 / 36.0) * w;
  const vfovRad = 2.0 * Math.atan((h * 0.5) / fPx);
  const near = 0.5;
  const far = 200.0;

  if (sceneId === 'harbor_cruise' || sceneId === 'harbor_stress') {
    const camPos = [0.0, 0.0, 6.0];
    const pitchDown = (4.9 * Math.PI) / 180.0;
    const cp = Math.cos(pitchDown);
    const sp = Math.sin(pitchDown);
    const sx = (2.0 * fPx) / w;
    const sy = (2.0 * fPx) / h;
    const A = (far + near) / (far - near);
    const B = (-2.0 * far * near) / (far - near);

    // Exact Harbor Review C 29 mm projection matrix (column-major):
    //   dz = wz - 6.0
    //   D  = cp * wy - sp * dz = cp * wy - sp * wz + 6 * sp
    //   clip.x = sx * wx
    //   clip.y = sy * (sp * wy + cp * dz) = sy * sp * wy + sy * cp * wz - 6 * sy * cp
    //   clip.z = A * D + B = A * cp * wy - A * sp * wz + (6 * A * sp + B)
    //   clip.w = D = cp * wy - sp * wz + 6 * sp
    const viewProj = new Float32Array([
      // Column 0 (wx)
      sx,
      0.0,
      0.0,
      0.0,
      // Column 1 (wy)
      0.0,
      sy * sp,
      A * cp,
      cp,
      // Column 2 (wz)
      0.0,
      sy * cp,
      -A * sp,
      -sp,
      // Column 3 (1)
      0.0,
      -6.0 * sy * cp,
      6.0 * A * sp + B,
      6.0 * sp,
    ]);

    return {
      sceneId,
      width: w,
      height: h,
      fPx,
      vfovRad,
      near,
      far,
      camPos,
      pitchDownRad: pitchDown,
      viewProj,
      clipWaterline: true,
      waterDarken: true,
      hasBgTex: true,
      neutralColor: [0.34, 0.37, 0.40],
    };
  }

  // 'neutral_stress' (default): locked 29 mm perspective studio camera
  const camPos = [0.0, -21.0, 7.6];
  const target = [0.0, 0.0, 2.5];
  const worldUp = [0.0, 0.0, 1.0];
  const viewMat = makeLookAt(camPos, target, worldUp);
  const projMat = makePerspective(vfovRad, w / h, near, far);
  const viewProj = mulMat4(projMat, viewMat);

  return {
    sceneId: 'neutral_stress',
    width: w,
    height: h,
    fPx,
    vfovRad,
    near,
    far,
    camPos,
    target,
    viewMat,
    projMat,
    viewProj,
    clipWaterline: false,
    waterDarken: false,
    hasBgTex: false,
    neutralColor: [0.34, 0.37, 0.40],
  };
}

export function evaluateTimeline(sceneId, tSec) {
  const t = clamp(Number.isFinite(tSec) ? tSec : 0.0, 0.0, TIMELINE_DURATION);
  const s = clamp((t - 1.0) / 5.0, 0.0, 1.0);
  const e = s * s * (3.0 - 2.0 * s);

  let shipPos;
  let shipYawRad;
  const shipScale = 9.0;
  let shipDraft;

  if (sceneId === 'harbor_stress') {
    shipPos = [9.5 + (11.2 - 9.5) * e, 31.5 + (29.5 - 31.5) * e, 0.0];
    shipYawRad = ((-110.0 + 360.0 * s) * Math.PI) / 180.0;
    shipDraft = 0.36;
  } else if (sceneId === 'harbor_cruise') {
    // Quadratic Bezier P0=(3.0, 36.5), P1=(6.5, 32.5), P2=(8.2, 27.5)
    const om = 1.0 - e;
    const p0x = 3.0;
    const p0y = 36.5;
    const p1x = 6.5;
    const p1y = 32.5;
    const p2x = 8.2;
    const p2y = 27.5;
    const px = om * om * p0x + 2.0 * om * e * p1x + e * e * p2x;
    const py = om * om * p0y + 2.0 * om * e * p1y + e * e * p2y;
    const tx = 2.0 * om * (p1x - p0x) + 2.0 * e * (p2x - p1x);
    const ty = 2.0 * om * (p1y - p0y) + 2.0 * e * (p2y - p1y);
    shipPos = [px, py, 0.0];
    shipYawRad = Math.atan2(ty, tx);
    shipDraft = 0.36;
  } else {
    // 'neutral_stress'
    shipPos = [-2.4 + 4.8 * e, 0.0, 0.0];
    shipYawRad = ((35.0 + 360.0 * s) * Math.PI) / 180.0;
    shipDraft = 0.0;
  }

  // Local warm lamp sweep across t in (6.0, 9.0) while ship is completely still
  let lampIntensity = 0.0;
  let lampPos;
  if (t <= 6.0 || t >= 9.0) {
    lampIntensity = 0.0;
    lampPos = [shipPos[0] - 5.8, shipPos[1] - 4.8, 3.2];
  } else {
    const u = (t - 6.0) / 3.0;
    const env = ss(6.0, 6.25, t) * (1.0 - ss(8.75, 9.0, t));
    const sweep = -Math.cos(2.0 * Math.PI * u);
    lampPos = [shipPos[0] + sweep * 5.8, shipPos[1] - 4.8, 3.2];
    lampIntensity = 3.6 * env;
  }

  let phase;
  if (t < 1.0) {
    phase = 'still_start';
  } else if (t < 6.0) {
    phase = 'motion';
  } else if (t < 9.0) {
    phase = 'lamp_sweep';
  } else {
    phase = 'still_end';
  }

  return {
    sceneId,
    timeSec: t,
    phase,
    motionS: s,
    motionEase: e,
    shipPos,
    shipYawRad,
    shipYawDeg: (shipYawRad * 180.0) / Math.PI,
    shipScale,
    shipDraft,
    sunDir: SUN_DIR,
    sunColor: SUN_COLOR,
    sunIntensity: SUN_INTENSITY,
    skyColor: SKY_COLOR,
    groundColor: GROUND_COLOR,
    ambIntensity: AMB_INTENSITY,
    exposure: EXPOSURE,
    lampPos,
    lampColor: LAMP_COLOR,
    lampIntensity,
    lampRadius: LAMP_RADIUS,
  };
}

export function computeShipMatrices(pose) {
  const pos = pose.shipPos || pose.pos || [0.0, 0.0, 0.0];
  const yaw = pose.shipYawRad !== undefined ? pose.shipYawRad : pose.yawRad || 0.0;
  const scale = pose.shipScale !== undefined ? pose.shipScale : pose.scale || 9.0;
  const draft = pose.shipDraft !== undefined ? pose.shipDraft : pose.draft || 0.0;

  const dx = Math.cos(yaw);
  const dy = Math.sin(yaw);
  // Starboard vector: stbd = [sin(yaw), -cos(yaw)]
  const sx = dy;
  const sy = -dx;

  // glTF (Px, Py, Pz) -> world Z-up (wx, wy, wz):
  //   wx = pos.x + (dx * Px + sx * Pz) * scale
  //   wy = pos.y + (dy * Px + sy * Pz) * scale
  //   wz = pos.z + Py * scale - draft
  // Column-major 4x4 model matrix:
  const modelMat4 = new Float32Array([
    // Column 0 (multiplies Px)
    dx * scale,
    dy * scale,
    0.0,
    0.0,
    // Column 1 (multiplies Py)
    0.0,
    0.0,
    scale,
    0.0,
    // Column 2 (multiplies Pz)
    sx * scale,
    sy * scale,
    0.0,
    0.0,
    // Column 3 (translation)
    pos[0],
    pos[1],
    pos[2] - draft,
    1.0,
  ]);

  // Exact orthogonal right-handed rotation (det = +1) for normals:
  //   worldN = (dx * Nx + sx * Nz, dy * Nx + sy * Nz, Ny)
  const normalMat3 = new Float32Array([
    // Column 0 (multiplies Nx)
    dx,
    dy,
    0.0,
    // Column 1 (multiplies Ny)
    0.0,
    0.0,
    1.0,
    // Column 2 (multiplies Nz)
    sx,
    sy,
    0.0,
  ]);

  return { modelMat4, normalMat3 };
}

export function projectWorldPoint(worldPos, viewProj, width, height) {
  const wx = worldPos[0];
  const wy = worldPos[1];
  const wz = worldPos[2];

  const cx = viewProj[0] * wx + viewProj[4] * wy + viewProj[8] * wz + viewProj[12];
  const cy = viewProj[1] * wx + viewProj[5] * wy + viewProj[9] * wz + viewProj[13];
  const cz = viewProj[2] * wx + viewProj[6] * wy + viewProj[10] * wz + viewProj[14];
  const cw = viewProj[3] * wx + viewProj[7] * wy + viewProj[11] * wz + viewProj[15];

  if (cw <= 1e-6) {
    return {
      sx: NaN,
      sy: NaN,
      ndcX: NaN,
      ndcY: NaN,
      ndcZ: NaN,
      fragZ: NaN,
      clipW: cw,
      inBounds: false,
    };
  }

  const invW = 1.0 / cw;
  const ndcX = cx * invW;
  const ndcY = cy * invW;
  const ndcZ = cz * invW;
  const fragZ = ndcZ * 0.5 + 0.5;
  const sx = (ndcX * 0.5 + 0.5) * width;
  const sy = (1.0 - (ndcY * 0.5 + 0.5)) * height;
  const inBounds =
    cw > 0.0 &&
    ndcZ >= -1.0 &&
    ndcZ <= 1.0 &&
    sx >= 0.0 &&
    sx < width &&
    sy >= 0.0 &&
    sy < height;

  return { sx, sy, ndcX, ndcY, ndcZ, fragZ, clipW: cw, inBounds };
}
