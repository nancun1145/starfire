/**
 * Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Deterministic 4-Band H8b
 * Orbital Mechanics, 12 Longitude Sectors, Dense 2-Band 8,192-Instance VBO Layout (393,216 B),
 * Single-Sector `gl.bufferSubData` Packing & H8b Shot 1 / Shot 2 Aligned Camera Math.
 *
 * UMD module exposing `window.DysonH9Math` (browser) and `module.exports` (Node unit tests).
 *
 * Exact H8b 4-Band Orbital Geometry (`h8b_dyson_spec.json`):
 *   - Band 0 (`Band_A_Eq`)      : r = 3.20, inc =   0.0°, asc =   0.0°, phaseOff =   0.0°, omega = +0.056 rad/s
 *   - Band 1 (`Band_B_IncP24`)  : r = 3.06, inc = +24.0°, asc = +28.0°, phaseOff = +15.0°, omega = +0.066 rad/s
 *   - Band 2 (`Band_C_IncM28`)  : r = 3.36, inc = -28.0°, asc = -58.0°, phaseOff = -12.0°, omega = -0.048 rad/s
 *   - Band 3 (`Band_D_PolarP52`): r = 3.16, inc = +52.0°, asc = +72.0°, phaseOff =  +7.5°, omega = +0.039 rad/s
 *
 * 12 Longitude Sectors (`s = 0..11`, each `30°` arc `[s*30°, (s+1)*30°]` with `4.5°` inter-sector gap):
 *   - Dense 2-Band Instance VBO Contract (`MAX_INSTANCES = 8192`, `STRIDE = 48 B = 12 floats`, `393,216 B`):
 *     - Band 1 (Base slots `0..6143`): Sector `s` owns `512` slots (`24,576 B` = `128` hex sails x 4 bands,
 *       arranged in 2 upper + 2 lower staggered rows flanking each band's twin ceramic guide rails).
 *     - Band 2 (Expansion slots `6144..8191`): Sector `0..7` owns `171` slots (`8,208 B`),
 *       Sector `8..11` owns `170` slots (`8,160 B`), adding outer flank rows cleanly across all 4 bands.
 *     - Exact total: `6,144 + 8*171 + 4*170 = 8,192` slots (`393,216 B`, allocated ONCE, zero rebuilds!).
 *   - Per-Instance 48 B (`12 floats`) packing:
 *     - `aInstOrbit0` (vec4): `radius`, `bandId (0..3)`, `latOffset`, `phase0Rad`
 *     - `aInstOrbit1` (vec4): `angularSpeedRadS`, `scale`, `tiltRollRad`, `sectorId (0..11)`
 *     - `aInstMeta`   (vec4): `buildStage [0..1]`, `coatingVariant [0|1]`, `activeFlag [0|1]`, `seedHash`
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.DysonH9Math = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var DEG2RAD = Math.PI / 180.0;
  var TWO_PI = Math.PI * 2.0;

  var NUM_BANDS = 4;
  var NUM_SECTORS = 12;
  var BASE_PER_SECTOR = 512;
  var BASE_PER_BAND_PER_SECTOR = BASE_PER_SECTOR / NUM_BANDS; // 128
  var BASE_RING_SLOTS = NUM_SECTORS * BASE_PER_SECTOR; // 6144
  var EXP_RING_SLOTS = 2048;
  var MAX_INSTANCES = BASE_RING_SLOTS + EXP_RING_SLOTS; // 8192
  var INSTANCE_FLOATS = 12;
  var INSTANCE_STRIDE_BYTES = INSTANCE_FLOATS * 4; // 48 B
  var TOTAL_VBO_BYTES = MAX_INSTANCES * INSTANCE_STRIDE_BYTES; // 393,216 B

  var R_STAR = 1.0;
  var R_SWARM = 3.2;

  var SECTOR_ARC_DEG = 30.0;
  var SECTOR_GAP_DEG = 4.5; // crisp inter-sector engineering gap showing twin guide rails
  var SECTOR_USABLE_DEG = SECTOR_ARC_DEG - SECTOR_GAP_DEG; // 25.5 deg

  // Style E Palette Anchors strictly aligned with h8b_dyson_spec.json
  var STYLE_E_PALETTE = Object.freeze({
    boneWhiteCeramicSrgb: Object.freeze([0.87, 0.84, 0.77]),     // #ded6c4
    ochreGoldSailSrgb: Object.freeze([0.86, 0.58, 0.16]),        // #db9429
    darkTrussGraphiteSrgb: Object.freeze([0.22, 0.24, 0.29]),    // #383d4a
    steelTrussBlueSrgb: Object.freeze([0.22, 0.31, 0.44]),       // #384e70
    hexRimCobaltSrgb: Object.freeze([0.133, 0.220, 0.361]),      // #22385c
    solarCoreSrgb: Object.freeze([1.00, 0.91, 0.68]),            // #ffe8ad
    solarCoronaAmberSrgb: Object.freeze([0.96, 0.52, 0.14]),     // #f58524
    cosmicShadowCobaltSrgb: Object.freeze([0.06, 0.13, 0.27]),   // #0f2145
    ceramicRadiatorCoatSrgb: Object.freeze([0.847, 0.867, 0.898]), // #d8dde5
  });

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

  // Exact 4 H8b Orbital Bands from h8b_dyson_spec.json with clean distinct ascending nodes
  // so all 4 rings cross gracefully like H8b Shot 1 and slash across View C like H8b Shot 2.
  var RAW_BANDS = [
    {
      id: 0,
      name: 'Band_A_Eq',
      labelZh: '主赤道巨构轨 A (0°)',
      rBase: 3.20,
      incDeg: 0.0,
      ascDeg: 0.0,
      phaseOffDeg: 0.0,
      angularSpeedRadS: 0.01875, // exact h8b_dyson_spec.json: 0.075 rad / 4.0 s
      bandHalfWidth: 0.235,
    },
    {
      id: 1,
      name: 'Band_B_IncP24',
      labelZh: '北斜交错轨 B (+24°)',
      rBase: 3.06,
      incDeg: 24.0,
      ascDeg: 28.0,
      phaseOffDeg: 15.0,
      angularSpeedRadS: 0.0220, // exact h8b_dyson_spec.json: 0.088 rad / 4.0 s
      bandHalfWidth: 0.225,
    },
    {
      id: 2,
      name: 'Band_C_IncM28',
      labelZh: '南斜逆向轨 C (-28°)',
      rBase: 3.36,
      incDeg: -28.0,
      ascDeg: -58.0,
      phaseOffDeg: -12.0,
      angularSpeedRadS: -0.0160, // exact h8b_dyson_spec.json: 0.064 rad / 4.0 s (retrograde)
      bandHalfWidth: 0.235,
    },
    {
      id: 3,
      name: 'Band_D_PolarP52',
      labelZh: '高倾极冠轨 D (+52°)',
      rBase: 3.16,
      incDeg: 52.0,
      ascDeg: 72.0,
      phaseOffDeg: 7.5,
      angularSpeedRadS: 0.0130, // exact h8b_dyson_spec.json: 0.052 rad / 4.0 s
      bandHalfWidth: 0.225,
    },
  ];

  function evalBandNormal(incRad, ascRad) {
    var ci = Math.cos(incRad);
    var si = Math.sin(incRad);
    var ca = Math.cos(ascRad);
    var sa = Math.sin(ascRad);
    return [sa * si, ci, ca * si];
  }

  var ORBITAL_BANDS = Object.freeze(RAW_BANDS.map(function (b) {
    var incRad = b.incDeg * DEG2RAD;
    var ascRad = b.ascDeg * DEG2RAD;
    var phaseOffRad = b.phaseOffDeg * DEG2RAD;
    var planeNormal = evalBandNormal(incRad, ascRad);
    return Object.freeze({
      id: b.id,
      name: b.name,
      labelZh: b.labelZh,
      radius: b.rBase,
      rBase: b.rBase,
      incDeg: b.incDeg,
      incRad: incRad,
      ascDeg: b.ascDeg,
      ascRad: ascRad,
      phaseOffDeg: b.phaseOffDeg,
      phaseOffRad: phaseOffRad,
      angularSpeedRadS: b.angularSpeedRadS,
      bandHalfWidth: b.bandHalfWidth,
      planeNormal: Object.freeze(planeNormal),
    });
  }));

  // 12 Longitude Sectors (s = 0..11, each 30° longitude spanning all 4 orbital bands)
  var SECTOR_NAMES_ZH = [
    '扇区 00 · 英雄穹顶主拱 (0°–30°)',
    '扇区 01 · 东升帆阵 (30°–60°)',
    '扇区 02 · 前弧集热阵 (60°–90°)',
    '扇区 03 · 扩建示范区 (90°–120°)',
    '扇区 04 · 西前帆阵 (120°–150°)',
    '扇区 05 · 西赤道翼 (150°–180°)',
    '扇区 06 · 远背帆阵 A (180°–210°)',
    '扇区 07 · 远背帆阵 B (210°–240°)',
    '扇区 08 · 远背帆阵 C (240°–270°)',
    '扇区 09 · 北后集热翼 (270°–300°)',
    '扇区 10 · 东后回环阵 (300°–330°)',
    '扇区 11 · 穹顶合龙翼 (330°–360°)',
  ];

  var SECTOR_DEFS = Object.freeze((function () {
    var arr = [];
    for (var s = 0; s < NUM_SECTORS; s++) {
      var lonStartDeg = s * SECTOR_ARC_DEG;
      var lonEndDeg = (s + 1) * SECTOR_ARC_DEG;
      var lonCenterDeg = lonStartDeg + SECTOR_ARC_DEG * 0.5;
      arr.push(Object.freeze({
        id: s,
        name: SECTOR_NAMES_ZH[s],
        lonStartDeg: lonStartDeg,
        lonEndDeg: lonEndDeg,
        lonCenterDeg: lonCenterDeg,
        lonStartRad: lonStartDeg * DEG2RAD,
        lonEndRad: lonEndDeg * DEG2RAD,
        gapDeg: SECTOR_GAP_DEG,
        usableDeg: SECTOR_USABLE_DEG,
        isHeroSector: s === 0,
        rBase: R_SWARM,
      }));
    }
    return arr;
  })());

  // Exact 3 Camera Viewpoints aligned to H8b Shot 1 & H8b Shot 2:
  //   - View A (Dist = 10.50, fov = 38°): H8b Shot 1 Rule-of-Thirds (Star @ ~41% X, ~50% Y,
  //     generous Prussian-blue negative space on right third, Hero Sector 0 cathedral arch on
  //     lower-right foreground equatorial curve, tall +52° polar ring spanning top-to-bottom).
  //   - View B (Dist = 6.20, fov = 42°): Mid-range framing Sectors 0..3 (0°..120°) across all 4
  //     orbital bands with blazing Star left-of-center for S1->S2->Sector 3 build->S3 & Sector 0 ceramic swap.
  //   - View C (Dist ~ 1.22 from Hero Sector 0 arch @ R = 3.20, fov = 46°): H8b Shot 2 Monumental
  //     Upward-Diagonal Framing (blazing Star limb entering lower-left, giant bone-white ceramic
  //     cathedral arch sweeping top-center -> upper-right -> lower-right, bold dark-cobalt-rimmed
  //     burnished copper-gold hex sails marching diagonally across foreground, distant inclined bands
  //     slashing across Prussian-blue deep space behind).
  var CAMERA_PRESETS = Object.freeze({
    view_a_far: Object.freeze({
      id: 'view_a_far',
      labelZh: 'View A · 远景星系 (H8b 镜1构图, Dist=10.5)',
      labelEn: 'View A · Far System (H8b Shot 1, Dist=10.5)',
      eye: Object.freeze([0.75, 3.10, 10.004374]), // |eye| = 10.500
      target: Object.freeze([1.05, 0.02, 0.0]),
      up: Object.freeze([0.0, 1.0, 0.0]),
      fovDeg: 38.0,
      near: 0.20,
      far: 80.0,
      autoLod: 'LOD2_FAR_BAND',
      nominalDist: 10.5,
    }),
    view_b_mid: Object.freeze({
      id: 'view_b_mid',
      labelZh: 'View B · 中景多扇区 (Dist=6.2)',
      labelEn: 'View B · Mid Sectors (Dist=6.2)',
      eye: Object.freeze([1.85, 2.35, 5.430930]), // |eye| = 6.200
      target: Object.freeze([0.62, -0.05, 0.45]),
      up: Object.freeze([0.0, 1.0, 0.0]),
      fovDeg: 42.0,
      near: 0.08,
      far: 60.0,
      autoLod: 'LOD1_MID_INSTANCED',
      nominalDist: 6.2,
    }),
    view_c_hero: Object.freeze({
      id: 'view_c_hero',
      labelZh: 'View C · 英雄穹顶近景 (H8b 镜2仰拍, Dist=1.2)',
      labelEn: 'View C · Hero Cathedral Arch (H8b Shot 2, Dist=1.2)',
      eye: Object.freeze([3.08, -0.52, 1.94]), // |eye - P_hero(15°)| = 1.227
      target: Object.freeze([1.85, 0.42, -0.65]),
      up: Object.freeze([-0.14, 0.99, 0.0]),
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

  // Deterministic precomputed orbital slot templates for all 12 longitude sectors across all 4 H8b bands
  var _sectorSlotTemplates = null;

  function buildSectorSlotTemplates() {
    if (_sectorSlotTemplates) return _sectorSlotTemplates;
    _sectorSlotTemplates = new Array(NUM_SECTORS);

    var halfGapDeg = SECTOR_GAP_DEG * 0.5; // 2.25 deg margin each end of the 30 deg sector

    for (var s = 0; s < NUM_SECTORS; s++) {
      var ranges = getSectorByteRanges(s, 'S3_8192');
      var rng = mulberry32(0x9e3779b9 ^ ((s + 1) * 2654435761));
      var secStartDeg = s * SECTOR_ARC_DEG + halfGapDeg;

      // Band 1 Base Slots: 512 per sector = 128 hex sails per orbital band x 4 bands.
      // Arranged cleanly in 2 upper + 2 lower staggered honeycomb rows flanking each band's
      // twin ceramic guide rails across 2 concentric radial banks (inner + outer, 16 cols x 4 rows x 2).
      var baseSlots = new Array(ranges.baseCount);
      var bCursor = 0;

      var rowLatsStd = [-0.168, -0.092, 0.092, 0.168];
      var rowLatsHero = [-0.178, -0.098, 0.098, 0.178];
      var colsPerRow = 16;

      for (var b = 0; b < NUM_BANDS; b++) {
        var band = ORBITAL_BANDS[b];
        var isHeroBank = (s === 0 && b === 0);
        var rowLats = isHeroBank ? rowLatsHero : rowLatsStd;

        for (var radLayer = 0; radLayer < 2; radLayer++) {
          var rOffset = isHeroBank
            ? (radLayer === 0 ? -0.082 : 0.098)
            : (radLayer === 0 ? -0.036 : 0.036);
          var baseScale = isHeroBank
            ? (radLayer === 0 ? 0.0445 : 0.0405)
            : 0.0405;

          for (var rIdx = 0; rIdx < 4; rIdx++) {
            var isOuterRow = (rIdx === 0 || rIdx === 3);
            var staggerCols = (isOuterRow ? 0.5 : 0.0) + (radLayer === 1 ? 0.25 : 0.0);

            for (var c = 0; c < colsPerRow; c++) {
              // Keep all columns strictly inside usable 25.5 deg sector arc
              var uFrac = (c + 0.35 + staggerCols * 0.5) / (colsPerRow + 0.4);
              uFrac = Math.max(0.015, Math.min(0.985, uFrac));
              var thetaDeg = secStartDeg + uFrac * SECTOR_USABLE_DEG + band.phaseOffDeg;
              var phase0Rad = ((thetaDeg * DEG2RAD) % TWO_PI + TWO_PI) % TWO_PI;

              var latOffset = rowLats[rIdx];
              var radius = band.rBase + rOffset;
              var scale = baseScale * (0.97 + rng() * 0.06);
              var tiltRollRad = 0.0; // crisp architectural flat-top hex alignment parallel to guide rails!
              var seedHash = rng();
              var orderFrac = uFrac;

              baseSlots[bCursor++] = {
                radius: radius,
                bandId: b,
                latOffset: latOffset,
                phase0Rad: phase0Rad,
                angSpeed: band.angularSpeedRadS,
                scale: scale,
                tiltRollRad: tiltRollRad,
                seedHash: seedHash,
                orderFrac: orderFrac,
              };
            }
          }
        }
      }

      // Band 2 Expansion Slots: 171 (s < 8) or 170 (s >= 8), split evenly across all 4 bands,
      // adding crisp outer-flank staggered hex rows (lat = +/-0.242) when S3_8192 is active.
      var expSlots = new Array(ranges.expCount);
      var eCursor = 0;
      var perBandExp = s < 8 ? [43, 43, 43, 42] : [43, 43, 42, 42];

      for (var eb = 0; eb < NUM_BANDS; eb++) {
        var eBand = ORBITAL_BANDS[eb];
        var eCount = perBandExp[eb];
        var halfUpper = Math.ceil(eCount / 2);
        var halfLower = eCount - halfUpper;

        for (var ei = 0; ei < eCount; ei++) {
          var isUpper = ei < halfUpper;
          var idxSide = isUpper ? ei : (ei - halfUpper);
          var sideTotal = isUpper ? halfUpper : halfLower;
          var euFrac = (idxSide + 0.5) / Math.max(1, sideTotal);
          euFrac = Math.max(0.02, Math.min(0.98, euFrac));

          var eThetaDeg = secStartDeg + euFrac * SECTOR_USABLE_DEG + eBand.phaseOffDeg;
          var ePhase0Rad = ((eThetaDeg * DEG2RAD) % TWO_PI + TWO_PI) % TWO_PI;

          var isHeroExp = (s === 0 && eb === 0);
          var eLat = (isUpper ? 1.0 : -1.0) * (isHeroExp ? 0.252 : 0.238);
          var eRad = eBand.rBase + (isHeroExp ? 0.028 : ((ei % 2 === 0) ? -0.018 : 0.018));
          var eScale = (isHeroExp ? 0.036 : 0.034) * (0.96 + rng() * 0.08);

          expSlots[eCursor++] = {
            radius: eRad,
            bandId: eb,
            latOffset: eLat,
            phase0Rad: ePhase0Rad,
            angSpeed: eBand.angularSpeedRadS,
            scale: eScale,
            tiltRollRad: 0.0,
            seedHash: rng(),
            orderFrac: euFrac,
          };
        }
      }

      _sectorSlotTemplates[s] = {
        baseSlots: baseSlots,
        expSlots: expSlots,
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
   * and return exact subarrays & byte offsets for targeted `gl.bufferSubData` upload.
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

        // aInstOrbit0: (radius, bandId, latOffset, phase0Rad)
        outFloat32[baseF + 0] = sl.radius;
        outFloat32[baseF + 1] = sl.bandId;
        outFloat32[baseF + 2] = sl.latOffset;
        outFloat32[baseF + 3] = sl.phase0Rad;

        // aInstOrbit1: (angSpeed, scale, tiltRollRad, sectorId)
        outFloat32[baseF + 4] = sl.angSpeed;
        outFloat32[baseF + 5] = sl.scale;
        outFloat32[baseF + 6] = sl.tiltRollRad;
        outFloat32[baseF + 7] = ranges.sectorIdx;

        // aInstMeta: (buildStage, coatingVariant, activeFlag, seedHash)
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
   * Exact orbital world position matching GLSL `evalOrbitPos` bit-for-bit, with optional
   * parallel lateral offset `latOffset` along the orbital plane normal `N_b`.
   */
  function evalOrbitPos(r, incRad, ascRad, thetaRad, latOffset) {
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

    var px = x1 * ca + z1 * sa;
    var py = y1;
    var pz = -x1 * sa + z1 * ca;

    if (latOffset) {
      px += (sa * si) * latOffset;
      py += ci * latOffset;
      pz += (ca * si) * latOffset;
    }

    return [px, py, pz];
  }

  /**
   * Evaluate exact unit tangent vector along Band orbit at `thetaRad`.
   */
  function evalOrbitTangent(incRad, ascRad, thetaRad) {
    var ct = Math.cos(thetaRad);
    var st = Math.sin(thetaRad);
    var ci = Math.cos(incRad);
    var si = Math.sin(incRad);
    var ca = Math.cos(ascRad);
    var sa = Math.sin(ascRad);

    var dx1 = -st;
    var dz0 = ct;
    var dy1 = -dz0 * si;
    var dz1 = dz0 * ci;

    return vec3Norm([
      dx1 * ca + dz1 * sa,
      dy1,
      -dx1 * sa + dz1 * ca,
    ]);
  }

  /**
   * Column-major 3x3 rigid orbital rotation matrix for Band `bandIdx` at time `tSec`.
   * Rotates any static vertex on Band `bandIdx` around axis `-N_b` by `angSpeed * tSec`,
   * matching `theta -> theta + angSpeed * tSec` bit-for-bit across Guide Rings, Hero Cathedral
   * Arch, Instanced Hex Sails, LOD 2 Band Shell, and Power Beams.
   */
  function evalBandRotMat3(bandIdx, tSec, outArr, outOffset) {
    var b = ORBITAL_BANDS[Math.max(0, Math.min(NUM_BANDS - 1, bandIdx | 0))];
    var ang = b.angularSpeedRadS * (Number(tSec) || 0.0);
    // Axis = -planeNormal
    var ax = -b.planeNormal[0];
    var ay = -b.planeNormal[1];
    var az = -b.planeNormal[2];
    var c = Math.cos(ang);
    var s = Math.sin(ang);
    var t = 1.0 - c;

    var out = outArr || new Float32Array(9);
    var off = outOffset || 0;

    // Column 0
    out[off + 0] = t * ax * ax + c;
    out[off + 1] = t * ax * ay + s * az;
    out[off + 2] = t * ax * az - s * ay;
    // Column 1
    out[off + 3] = t * ax * ay - s * az;
    out[off + 4] = t * ay * ay + c;
    out[off + 5] = t * ay * az + s * ax;
    // Column 2
    out[off + 6] = t * ax * az + s * ay;
    out[off + 7] = t * ay * az - s * ax;
    out[off + 8] = t * az * az + c;

    return out;
  }

  function evalAllBandRotMat3Flat(tSec, outFloat36) {
    var out = outFloat36 || new Float32Array(NUM_BANDS * 9);
    for (var b = 0; b < NUM_BANDS; b++) {
      evalBandRotMat3(b, tSec, out, b * 9);
    }
    return out;
  }

  function evalBandParamsFlat() {
    var out = new Float32Array(NUM_BANDS * 4);
    for (var b = 0; b < NUM_BANDS; b++) {
      var band = ORBITAL_BANDS[b];
      out[b * 4 + 0] = band.incRad;
      out[b * 4 + 1] = band.ascRad;
      out[b * 4 + 2] = band.rBase;
      out[b * 4 + 3] = band.angularSpeedRadS;
    }
    return out;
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
    var eye = [preset.eye[0], preset.eye[1], preset.eye[2]];
    var target = [preset.target[0], preset.target[1], preset.target[2]];
    var up = [preset.up[0], preset.up[1], preset.up[2]];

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
      up = [0.0, 1.0, 0.0];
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
    NUM_BANDS: NUM_BANDS,
    NUM_SECTORS: NUM_SECTORS,
    BASE_PER_SECTOR: BASE_PER_SECTOR,
    BASE_PER_BAND_PER_SECTOR: BASE_PER_BAND_PER_SECTOR,
    BASE_RING_SLOTS: BASE_RING_SLOTS,
    EXP_RING_SLOTS: EXP_RING_SLOTS,
    MAX_INSTANCES: MAX_INSTANCES,
    INSTANCE_FLOATS: INSTANCE_FLOATS,
    INSTANCE_STRIDE_BYTES: INSTANCE_STRIDE_BYTES,
    TOTAL_VBO_BYTES: TOTAL_VBO_BYTES,
    R_STAR: R_STAR,
    R_SWARM: R_SWARM,
    SECTOR_ARC_DEG: SECTOR_ARC_DEG,
    SECTOR_GAP_DEG: SECTOR_GAP_DEG,
    SECTOR_USABLE_DEG: SECTOR_USABLE_DEG,
    STYLE_E_PALETTE: STYLE_E_PALETTE,
    SCALE_TIERS: SCALE_TIERS,
    ORBITAL_BANDS: ORBITAL_BANDS,
    BAND_DEFS: ORBITAL_BANDS,
    SECTOR_DEFS: SECTOR_DEFS,
    CAMERA_PRESETS: CAMERA_PRESETS,
    mulberry32: mulberry32,
    normalizeScaleTier: normalizeScaleTier,
    normalizeViewId: normalizeViewId,
    getSectorByteRanges: getSectorByteRanges,
    buildSectorSlotTemplates: buildSectorSlotTemplates,
    evalProgressiveInstanceBuild: evalProgressiveInstanceBuild,
    packSectorInstances: packSectorInstances,
    evalBandNormal: evalBandNormal,
    evalOrbitPos: evalOrbitPos,
    evalOrbitTangent: evalOrbitTangent,
    evalBandRotMat3: evalBandRotMat3,
    evalAllBandRotMat3Flat: evalAllBandRotMat3Flat,
    evalBandParamsFlat: evalBandParamsFlat,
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
