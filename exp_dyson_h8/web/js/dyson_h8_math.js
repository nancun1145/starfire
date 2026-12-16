/**
 * Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Deterministic Orbital Mechanics,
 * Dense 2-Band 8,192-Instance VBO Layout, Single-Sector `gl.bufferSubData` Packing & Camera Math.
 *
 * UMD module exposing `window.DysonH8Math` (browser) and `module.exports` (Node unit tests).
 *
 * Dense 2-Band Instance VBO Contract (`MAX_INSTANCES = 8192`, `STRIDE = 48 B = 12 floats`):
 *   - Total pre-allocated VBO: `8,192 * 48 B = 393,216 B` (allocated ONCE, never rebuilt!).
 *   - Band 1 (Base-512 ring, slots `[0 .. 6143]`):
 *       Sector `s` (`0..11`) owns `[s*512 .. s*512 + 511]` (`512` slots = `24,576 B`).
 *   - Band 2 (Expansion ring, slots `[6144 .. 8191]`):
 *       Sector `s` (`0..7`)  owns `171` slots (`8,208 B`), starting at `6144 + s*171`.
 *       Sector `s` (`8..11`) owns `170` slots (`8,160 B`), starting at `7512 + (s-8)*170`.
 *       Exact total: `6,144 + 8*171 + 4*170 = 6,144 + 2,048 = 8,192` slots (`393,216 B`).
 *   - Scale Tiers (zero VBO/VAO rebuilds!):
 *       `S1_512`  -> Sector 0 active (`512` instances submitted from offset 0)
 *       `S2_2048` -> Sectors 0..3 active (`2,048` instances submitted from offset 0)
 *       `S3_8192` -> All 12 sectors active across Band 1 + Band 2 (`8,192` instances from offset 0)
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.DysonH8Math = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var DEG2RAD = Math.PI / 180.0;
  var TWO_PI = Math.PI * 2.0;

  var NUM_SECTORS = 12;
  var BASE_PER_SECTOR = 512;
  var BASE_RING_SLOTS = NUM_SECTORS * BASE_PER_SECTOR; // 6144
  var EXP_RING_SLOTS = 2048;
  var MAX_INSTANCES = BASE_RING_SLOTS + EXP_RING_SLOTS; // 8192
  var INSTANCE_FLOATS = 12;
  var INSTANCE_STRIDE_BYTES = INSTANCE_FLOATS * 4; // 48 B
  var TOTAL_VBO_BYTES = MAX_INSTANCES * INSTANCE_STRIDE_BYTES; // 393,216 B

  var R_STAR = 1.0;
  var R_SWARM = 3.2;

  var SCALE_TIERS = Object.freeze({
    S1_512: Object.freeze({
      id: 'S1_512',
      labelZh: 'S1 · 单扇区 512',
      labelEn: 'S1 · 1 Sector (512)',
      activeSectors: 1,
      instanceCount: 512,
      includeExpansion: false,
      sectorDensity: 512.0 / 683.0,
    }),
    S2_2048: Object.freeze({
      id: 'S2_2048',
      labelZh: 'S2 · 4 扇区 2,048',
      labelEn: 'S2 · 4 Sectors (2,048)',
      activeSectors: 4,
      instanceCount: 2048,
      includeExpansion: false,
      sectorDensity: 512.0 / 683.0,
    }),
    S3_8192: Object.freeze({
      id: 'S3_8192',
      labelZh: 'S3 · 12 扇区 8,192',
      labelEn: 'S3 · 12 Sectors (8,192)',
      activeSectors: 12,
      instanceCount: 8192,
      includeExpansion: true,
      sectorDensity: 1.0,
    }),
  });

  // 12 harmonious multi-inclination orbital belts strictly aligned with h8_dyson_sector_spec.json:
  //   - swarm_radius_range: [3.02, 3.38] (R_swarm = 3.20)
  //   - inclination_deg_range: [-34.0, +34.0] (base belts in [-29.0, +29.0] + <=4.1 deg lane spread)
  //   - 30 deg ascending-node spacing (0, 30, 60, ..., 330 deg)
  // Sector 0 is the near-equatorial hero belt skimmed closely by View C (Dist = 1.2 @ R = 3.2).
  var RAW_SECTORS = [
    { id: 0,  name: 'Sector 00 · 赤道主轨', incDeg:   6.0, ascDeg:   0.0, rBase: 3.20, dir:  1, speed: 0.165 },
    { id: 1,  name: 'Sector 01 · 北斜轨 A', incDeg:  22.0, ascDeg:  30.0, rBase: 3.26, dir:  1, speed: 0.152 },
    { id: 2,  name: 'Sector 02 · 南斜轨 B', incDeg: -20.0, ascDeg:  60.0, rBase: 3.14, dir: -1, speed: 0.172 },
    { id: 3,  name: 'Sector 03 · 高倾轨 C', incDeg:  29.0, ascDeg:  90.0, rBase: 3.30, dir:  1, speed: 0.146 },
    { id: 4,  name: 'Sector 04 · 高倾轨 D', incDeg: -28.0, ascDeg: 120.0, rBase: 3.09, dir:  1, speed: 0.178 },
    { id: 5,  name: 'Sector 05 · 低倾轨 E', incDeg:  14.0, ascDeg: 150.0, rBase: 3.24, dir: -1, speed: 0.158 },
    { id: 6,  name: 'Sector 06 · 低倾轨 F', incDeg: -13.0, ascDeg: 180.0, rBase: 3.16, dir:  1, speed: 0.169 },
    { id: 7,  name: 'Sector 07 · 中倾轨 G', incDeg:  26.0, ascDeg: 210.0, rBase: 3.32, dir: -1, speed: 0.143 },
    { id: 8,  name: 'Sector 08 · 中倾轨 H', incDeg: -26.0, ascDeg: 240.0, rBase: 3.11, dir:  1, speed: 0.175 },
    { id: 9,  name: 'Sector 09 · 斜冠轨 I', incDeg:  18.0, ascDeg: 270.0, rBase: 3.28, dir: -1, speed: 0.149 },
    { id: 10, name: 'Sector 10 · 斜冠轨 J', incDeg: -24.0, ascDeg: 300.0, rBase: 3.07, dir:  1, speed: 0.181 },
    { id: 11, name: 'Sector 11 · 补环轨 K', incDeg:  -8.0, ascDeg: 330.0, rBase: 3.22, dir:  1, speed: 0.160 },
  ];

  var SECTOR_DEFS = Object.freeze(RAW_SECTORS.map(function (s) {
    return Object.freeze({
      id: s.id,
      name: s.name,
      incDeg: s.incDeg,
      incRad: s.incDeg * DEG2RAD,
      ascDeg: s.ascDeg,
      ascRad: s.ascDeg * DEG2RAD,
      rBase: s.rBase,
      dir: s.dir,
      angularSpeedRadS: s.speed * s.dir,
      bandHalfWidth: 0.245,
    });
  }));

  // Exact 3 camera viewpoints matching H8 visual readability contract:
  //   View A (Dist=14.0, fov=38°): entire R=3.2 Dyson shell + Star centered cleanly
  //   View B (Dist=5.5,  fov=42°): 4 intersecting inclined belts + progressive construction
  //   View C (Dist=1.2 from Sector 0 ring at R=3.2, fov=46°): close-up hero fly-by
  var CAMERA_PRESETS = Object.freeze({
    view_a_far: Object.freeze({
      id: 'view_a_far',
      labelZh: 'View A · 远景星系 (Dist=14.0)',
      labelEn: 'View A · Far System (Dist=14.0)',
      eye: [0.0, 4.95, 13.095705], // |eye| = 14.000
      target: [0.0, 0.0, 0.0],
      up: [0.0, 1.0, 0.0],
      fovDeg: 38.0,
      near: 0.20,
      far: 80.0,
      autoLod: 'LOD2_FAR_BAND',
      nominalDist: 14.0,
    }),
    view_b_mid: Object.freeze({
      id: 'view_b_mid',
      labelZh: 'View B · 中景多扇区 (Dist=5.5)',
      labelEn: 'View B · Mid Sectors (Dist=5.5)',
      eye: [3.65, 2.35, 3.377129], // |eye| = 5.500
      target: [0.55, 0.12, 0.30],
      up: [0.0, 1.0, 0.0],
      fovDeg: 42.0,
      near: 0.08,
      far: 60.0,
      autoLod: 'LOD1_MID_INSTANCED',
      nominalDist: 5.5,
    }),
    view_c_hero: Object.freeze({
      id: 'view_c_hero',
      labelZh: 'View C · 扇区0近景掠飞 (Dist=1.2)',
      labelEn: 'View C · Sector 0 Hero Fly-By (Dist=1.2)',
      // Sector 0 passes through P_ring = [3.20, 0.0, 0.0]; |eye - P_ring| = 1.2000 (inside R_swarm=3.2 for 3/4 sunlit hero sails!)
      eye: [2.46, 0.24, 0.913674],
      target: [1.86, 0.05, -0.98],
      up: [0.0, 1.0, 0.0],
      fovDeg: 46.0,
      near: 0.02,
      far: 50.0,
      autoLod: 'LOD0_HERO_INSTANCED',
      nominalDist: 1.2,
    }),
  });

  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296.0;
    };
  }

  function normalizeScaleTier(raw) {
    var s = String(raw || '').trim().toUpperCase();
    if (s === 'S1_512' || s === 'S1' || s === '512') return 'S1_512';
    if (s === 'S2_2048' || s === 'S2' || s === '2048') return 'S2_2048';
    return 'S3_8192';
  }

  function normalizeViewId(raw) {
    var s = String(raw || '').trim().toLowerCase();
    if (s === 'view_b_mid' || s === 'view_b' || s === 'b' || s === 'mid') return 'view_b_mid';
    if (s === 'view_c_hero' || s === 'view_c' || s === 'c' || s === 'hero') return 'view_c_hero';
    return 'view_a_far';
  }

  /**
   * Return exact non-overlapping byte ranges inside the single 393,216 B instance VBO
   * for Sector `sectorIdx` (0..11).
   */
  function getSectorByteRanges(sectorIdx, scaleTierId) {
    var s = Math.max(0, Math.min(NUM_SECTORS - 1, sectorIdx | 0));
    var baseStartIdx = s * BASE_PER_SECTOR;
    var baseCount = BASE_PER_SECTOR;
    var baseOffsetBytes = baseStartIdx * INSTANCE_STRIDE_BYTES;
    var baseBytes = baseCount * INSTANCE_STRIDE_BYTES; // 24,576 B

    var expCount = s < 8 ? 171 : 170;
    var expStartIdx = s < 8
      ? (BASE_RING_SLOTS + s * 171)
      : (BASE_RING_SLOTS + 8 * 171 + (s - 8) * 170);
    var expOffsetBytes = expStartIdx * INSTANCE_STRIDE_BYTES;
    var expBytes = expCount * INSTANCE_STRIDE_BYTES; // 8,208 B or 8,160 B

    var tier = scaleTierId ? SCALE_TIERS[normalizeScaleTier(scaleTierId)] : SCALE_TIERS.S3_8192;
    var includeExp = Boolean(tier && tier.includeExpansion);

    return {
      sectorIdx: s,
      baseStartIdx: baseStartIdx,
      baseCount: baseCount,
      baseOffsetBytes: baseOffsetBytes,
      baseBytes: baseBytes,
      expStartIdx: expStartIdx,
      expCount: expCount,
      expOffsetBytes: expOffsetBytes,
      expBytes: expBytes,
      totalSlots: baseCount + expCount,
      totalBytes: baseBytes + expBytes,
      tierActiveBytes: includeExp ? (baseBytes + expBytes) : baseBytes,
      includeExpansion: includeExp,
    };
  }

  // Deterministic precomputed orbital seeds for all 12 sectors (Band 1 + Band 2)
  var _sectorSlotTemplates = null;

  function buildSectorSlotTemplates() {
    if (_sectorSlotTemplates) return _sectorSlotTemplates;
    _sectorSlotTemplates = new Array(NUM_SECTORS);

    for (var s = 0; s < NUM_SECTORS; s++) {
      var def = SECTOR_DEFS[s];
      var ranges = getSectorByteRanges(s, 'S3_8192');
      var rng = mulberry32(0x5f3759df ^ ((s + 1) * 2654435761));

      function makeRingSlots(count, isExpansion) {
        var arr = new Array(count);
        var numLanes = 4;
        for (var i = 0; i < count; i++) {
          var lane = i % numLanes; // 0..3
          var laneNorm = (lane / (numLanes - 1)) * 2.0 - 1.0; // -1, -0.333, +0.333, +1
          var alongIdx = Math.floor(i / numLanes);
          var perLane = Math.ceil(count / numLanes);

          // Evenly distribute collectors along the orbital ring with subtle staggered lane offsets
          var basePhase = ((alongIdx + (lane * 0.25) + (isExpansion ? 0.5 : 0.0)) / perLane) * TWO_PI;
          var phaseJitter = (rng() - 0.5) * (TWO_PI / Math.max(16, perLane)) * 0.42;
          var phase0Rad = (basePhase + phaseJitter + TWO_PI) % TWO_PI;

          // Match LOD 2 ribbon half-width (~3.8 deg inclination spread + subtle radial stagger)
          var incSpreadDeg = laneNorm * 3.80 + (rng() - 0.5) * 0.55;
          var incDegClamped = Math.max(-34.0, Math.min(34.0, def.incDeg + incSpreadDeg));
          var incRad = incDegClamped * DEG2RAD;
          var ascRad = def.ascRad + (rng() - 0.5) * 0.60 * DEG2RAD;

          // Subtle radial layering prevents coplanar Z-fighting between adjacent collectors
          var rLayer = ((lane % 2 === 0) ? -0.022 : 0.022) + (isExpansion ? 0.011 : -0.011);
          var radius = Math.max(3.02, Math.min(3.38, def.rBase + rLayer + (rng() - 0.5) * 0.018));

          // Keplerian differential angular velocity: omega ~ r^(-1.5)
          var keplerRatio = Math.pow(R_SWARM / radius, 1.5);
          var angSpeed = def.angularSpeedRadS * keplerRatio;

          // Industrial collector scale: crisp wingspan ~0.10-0.13 units
          var scale = 0.050 + rng() * 0.014;
          var tiltRollRad = (rng() - 0.5) * 0.16;
          var seedHash = rng();
          var orderFrac = phase0Rad / TWO_PI;

          arr[i] = {
            radius: radius,
            incRad: incRad,
            ascRad: ascRad,
            phase0Rad: phase0Rad,
            angSpeed: angSpeed,
            scale: scale,
            tiltRollRad: tiltRollRad,
            seedHash: seedHash,
            orderFrac: orderFrac,
          };
        }
        return arr;
      }

      _sectorSlotTemplates[s] = {
        baseSlots: makeRingSlots(ranges.baseCount, false),
        expSlots: makeRingSlots(ranges.expCount, true),
      };
    }

    return _sectorSlotTemplates;
  }

  function evalProgressiveInstanceBuild(sectorBuildProgress, orderFrac) {
    var bp = Math.max(0.0, Math.min(1.0, Number(sectorBuildProgress) || 0.0));
    if (bp <= 0.0001) return 0.0;
    if (bp >= 0.9999) return 1.0;
    var raw = (bp * 1.15 - orderFrac * 0.92) / 0.23;
    if (raw <= 0.0) return 0.0;
    if (raw >= 1.0) return 1.0;
    return raw;
  }

  /**
   * Pack ONLY Sector `sectorIdx`'s instance slices into `outFloat32` (full 8,192-slot staging array)
   * and return exact subarrays & byte offsets for targeted `gl.bufferSubData` upload!
   *
   * `sectorState`: `{ buildProgress: 0..1, coatingVariant: 0|1, activeBase: bool, activeExp: bool }`.
   */
  function packSectorInstances(sectorIdx, sectorState, outFloat32) {
    var templates = buildSectorSlotTemplates();
    var ranges = getSectorByteRanges(sectorIdx, 'S3_8192');
    var tpl = templates[ranges.sectorIdx];
    var st = sectorState || {};

    var buildP = Math.max(0.0, Math.min(1.0, st.buildProgress !== undefined ? Number(st.buildProgress) : 1.0));
    var coating = (st.coatingVariant === 1 || st.coatingVariant === 'ceramic') ? 1.0 : 0.0;
    var activeBase = st.activeBase !== false;
    var activeExp = Boolean(st.activeExp);

    function writeSlots(slots, startSlotIdx, isActive) {
      var activeF = isActive ? 1.0 : 0.0;
      for (var i = 0; i < slots.length; i++) {
        var sl = slots[i];
        var baseF = (startSlotIdx + i) * INSTANCE_FLOATS;
        var instBuild = isActive ? evalProgressiveInstanceBuild(buildP, sl.orderFrac) : 0.0;

        // aInstOrbit0
        outFloat32[baseF + 0] = sl.radius;
        outFloat32[baseF + 1] = sl.incRad;
        outFloat32[baseF + 2] = sl.ascRad;
        outFloat32[baseF + 3] = sl.phase0Rad;

        // aInstOrbit1
        outFloat32[baseF + 4] = sl.angSpeed;
        outFloat32[baseF + 5] = sl.scale;
        outFloat32[baseF + 6] = sl.tiltRollRad;
        outFloat32[baseF + 7] = ranges.sectorIdx;

        // aInstMeta
        outFloat32[baseF + 8] = instBuild;
        outFloat32[baseF + 9] = coating;
        outFloat32[baseF + 10] = (instBuild > 0.001) ? activeF : 0.0;
        outFloat32[baseF + 11] = sl.seedHash;
      }
    }

    writeSlots(tpl.baseSlots, ranges.baseStartIdx, activeBase);
    writeSlots(tpl.expSlots, ranges.expStartIdx, activeExp);

    return {
      ranges: ranges,
      baseSlice: outFloat32.subarray(
        ranges.baseStartIdx * INSTANCE_FLOATS,
        (ranges.baseStartIdx + ranges.baseCount) * INSTANCE_FLOATS
      ),
      expSlice: outFloat32.subarray(
        ranges.expStartIdx * INSTANCE_FLOATS,
        (ranges.expStartIdx + ranges.expCount) * INSTANCE_FLOATS
      ),
    };
  }

  /**
   * Exact Keplerian world position matching `evalOrbitPos` in GLSL bit-for-bit.
   */
  function evalOrbitPos(r, incRad, ascRad, thetaRad) {
    var ct = Math.cos(thetaRad);
    var st = Math.sin(thetaRad);
    var ci = Math.cos(incRad);
    var si = Math.sin(incRad);
    var ca = Math.cos(ascRad);
    var sa = Math.sin(ascRad);

    var x1 = r * ct;
    var z0 = r * st;
    var y1 = -z0 * si;
    var z1 = z0 * ci;

    return [
      x1 * ca + z1 * sa,
      y1,
      -x1 * sa + z1 * ca,
    ];
  }

  // -------------------------------------------------------------------------
  // Vector & Column-Major Mat4 Camera Math
  // -------------------------------------------------------------------------

  function vec3Sub(a, b) {
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  }

  function vec3Add(a, b) {
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  }

  function vec3Scale(a, s) {
    return [a[0] * s, a[1] * s, a[2] * s];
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

  function vec3Len(a) {
    return Math.hypot(a[0], a[1], a[2]);
  }

  function vec3Norm(a) {
    var l = vec3Len(a);
    if (l < 1e-12) return [0, 0, 1];
    return [a[0] / l, a[1] / l, a[2] / l];
  }

  function mat4Mul(a, b) {
    var out = new Float32Array(16);
    for (var c = 0; c < 4; c++) {
      var off = c * 4;
      var b0 = b[off], b1 = b[off + 1], b2 = b[off + 2], b3 = b[off + 3];
      for (var r = 0; r < 4; r++) {
        out[off + r] =
          a[0 * 4 + r] * b0 +
          a[1 * 4 + r] * b1 +
          a[2 * 4 + r] * b2 +
          a[3 * 4 + r] * b3;
      }
    }
    return out;
  }

  function buildLookAt(eye, target, upHint) {
    var fwd = vec3Norm(vec3Sub(target, eye));
    var right = vec3Norm(vec3Cross(fwd, upHint || [0, 1, 0]));
    var up = vec3Norm(vec3Cross(right, fwd));

    var m = new Float32Array(16);
    m[0] = right[0];  m[4] = right[1];  m[8]  = right[2];  m[12] = -vec3Dot(right, eye);
    m[1] = up[0];     m[5] = up[1];     m[9]  = up[2];     m[13] = -vec3Dot(up, eye);
    m[2] = -fwd[0];   m[6] = -fwd[1];   m[10] = -fwd[2];   m[14] =  vec3Dot(fwd, eye);
    m[3] = 0;         m[7] = 0;         m[11] = 0;         m[15] = 1;

    return { view: m, right: right, up: up, fwd: fwd };
  }

  function buildPerspective(fovDeg, aspect, near, far) {
    var tanHalf = Math.tan(fovDeg * DEG2RAD * 0.5);
    var f = 1.0 / Math.max(tanHalf, 1e-6);
    var nf = 1.0 / (near - far);
    var m = new Float32Array(16);
    m[0] = f / Math.max(aspect, 1e-4);
    m[5] = f;
    m[10] = (far + near) * nf;
    m[11] = -1.0;
    m[14] = 2.0 * far * near * nf;
    return { proj: m, tanHalfFov: tanHalf };
  }

  /**
   * Evaluate exact camera matrices for `viewId`, applying optional interactive orbit/zoom override.
   */
  function evalCameraSpec(viewId, orbitOverride, aspect) {
    var preset = CAMERA_PRESETS[normalizeViewId(viewId)] || CAMERA_PRESETS.view_a_far;
    var eye = preset.eye.slice();
    var target = preset.target.slice();
    var up = preset.up.slice();

    if (orbitOverride && orbitOverride.active) {
      var rel = vec3Sub(eye, target);
      var r0 = Math.max(0.25, vec3Len(rel));
      var r = Math.max(0.45, Math.min(36.0, r0 * (orbitOverride.zoomScale || 1.0)));
      var theta = Math.atan2(rel[0], rel[2]) + (orbitOverride.yawRad || 0.0);
      var phi = Math.asin(Math.max(-0.98, Math.min(0.98, rel[1] / r0))) + (orbitOverride.pitchRad || 0.0);
      phi = Math.max(-1.42, Math.min(1.42, phi));
      var cp = Math.cos(phi);
      eye = [
        target[0] + r * cp * Math.sin(theta),
        target[1] + r * Math.sin(phi),
        target[2] + r * cp * Math.cos(theta),
      ];
    }

    var la = buildLookAt(eye, target, up);
    var pr = buildPerspective(preset.fovDeg, aspect || (16.0 / 9.0), preset.near, preset.far);
    var viewProj = mat4Mul(pr.proj, la.view);

    return {
      viewId: preset.id,
      eye: new Float32Array(eye),
      target: new Float32Array(target),
      right: new Float32Array(la.right),
      up: new Float32Array(la.up),
      fwd: new Float32Array(la.fwd),
      fovDeg: preset.fovDeg,
      tanHalfFov: pr.tanHalfFov,
      near: preset.near,
      far: preset.far,
      view: la.view,
      proj: pr.proj,
      viewProj: viewProj,
      distToOrigin: vec3Len(eye),
      distToTarget: vec3Len(vec3Sub(eye, target)),
      autoLod: preset.autoLod,
    };
  }

  return {
    DEG2RAD: DEG2RAD,
    TWO_PI: TWO_PI,
    NUM_SECTORS: NUM_SECTORS,
    BASE_PER_SECTOR: BASE_PER_SECTOR,
    BASE_RING_SLOTS: BASE_RING_SLOTS,
    EXP_RING_SLOTS: EXP_RING_SLOTS,
    MAX_INSTANCES: MAX_INSTANCES,
    INSTANCE_FLOATS: INSTANCE_FLOATS,
    INSTANCE_STRIDE_BYTES: INSTANCE_STRIDE_BYTES,
    TOTAL_VBO_BYTES: TOTAL_VBO_BYTES,
    R_STAR: R_STAR,
    R_SWARM: R_SWARM,
    SCALE_TIERS: SCALE_TIERS,
    SECTOR_DEFS: SECTOR_DEFS,
    CAMERA_PRESETS: CAMERA_PRESETS,
    mulberry32: mulberry32,
    normalizeScaleTier: normalizeScaleTier,
    normalizeViewId: normalizeViewId,
    getSectorByteRanges: getSectorByteRanges,
    buildSectorSlotTemplates: buildSectorSlotTemplates,
    evalProgressiveInstanceBuild: evalProgressiveInstanceBuild,
    packSectorInstances: packSectorInstances,
    evalOrbitPos: evalOrbitPos,
    evalCameraSpec: evalCameraSpec,
    vec3Sub: vec3Sub,
    vec3Add: vec3Add,
    vec3Scale: vec3Scale,
    vec3Dot: vec3Dot,
    vec3Cross: vec3Cross,
    vec3Len: vec3Len,
    vec3Norm: vec3Norm,
    mat4Mul: mat4Mul,
  };
});
