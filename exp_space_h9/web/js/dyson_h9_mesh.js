/**
 * Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Monumental Style E Procedural
 * Meshes aligned to H8b Shot 1 & H8b Shot 2 Golden Benchmarks.
 *
 * UMD module exposing `window.DysonH9Mesh` (browser) and `module.exports` (Node unit tests).
 *
 * Exact Geometry Budget:
 *   - `buildHexSailLod0Mesh()`      : 156 tris per instance — true regular flat-top hexagon with
 *       beveled dark-cobalt/graphite outer frame rim (partId=0), recessed burnished copper-gold
 *       hexagonal sail face (partId=1), slender dark-slate mounting tripod struts + central bronze
 *       collector node (partId=2), and rear cool-cobalt-slate radiator collar (partId=3).
 *   - `buildHexSailLod1Mesh()`      : 28 tris per instance — crisp regular hexagon with beveled
 *       cobalt rim + copper-gold center + rear radiator backing + bronze hub.
 *   - `buildGuideRingAndTrussMesh()`: ~4,600 tris TOTAL in 1 SINGLE draw call covering:
 *       (a) continuous twin slender bone-white ceramic guide rails + periodic sector bulkhead collars
 *           along ALL 4 H8b orbital bands (Band_A..D), tagged with sectorId [0..11] & orderFrac [0..1];
 *       (b) Hero Sector 0 (Band_A_Eq, 0°..30°) monumental sculpted bone-white ceramic cathedral ring
 *           arch with ribbed girder blocks, recessed warm-gold energy focusing drum cylinders, and
 *           clamped-thickness dark-steel-blue triangular space-frame truss cage!
 *   - `buildFarLod2HexBandMesh()`   : 1,536 tris total across all 4 H8b orbital bands (2 radial layers
 *       x 96 angular segments x 2 tris -> 832x swarm reduction / >200x full-scene reduction vs 8,192 LOD 0!).
 *   - `buildPowerBeamMesh()`        : 96 tris total (4 bands x 12 sectors x 1 restrained warm-gold filament).
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.DysonH9Mesh = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  var HEX_VERTEX_FLOATS = 9;   // pos(3) + normal(3) + uv(2) + partId(1)
  var HEX_VERTEX_BYTES = HEX_VERTEX_FLOATS * 4; // 36 B

  var RING_VERTEX_FLOATS = 12; // pos(3) + normal(3) + uv(2) + ringMeta(4: bandId, sectorId, orderFrac, partId)
  var RING_VERTEX_BYTES = RING_VERTEX_FLOATS * 4; // 48 B

  var BAND_VERTEX_FLOATS = 11; // pos(3) + normal(3) + bandMeta0(2: thetaInBand, acrossV) + bandMeta1(3: bandId, angSpeed, bandLayer)
  var BAND_VERTEX_BYTES = BAND_VERTEX_FLOATS * 4; // 44 B

  var BEAM_VERTEX_FLOATS = 9;  // pos(3) + beamUv(2) + beamMeta(4: sectorId, phaseOffset, bandId, orderFrac)
  var BEAM_VERTEX_BYTES = BEAM_VERTEX_FLOATS * 4; // 36 B

  var DEG2RAD = Math.PI / 180.0;
  var TWO_PI = Math.PI * 2.0;

  function crossNorm(a, b, c) {
    var ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
    var vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    var nx = uy * vz - uz * vy;
    var ny = uz * vx - ux * vz;
    var nz = ux * vy - uy * vx;
    var len = Math.hypot(nx, ny, nz) || 1.0;
    return [nx / len, ny / len, nz / len];
  }

  function vSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function vAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function vScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
  function vDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vCross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0],
    ];
  }
  function vNorm(a) {
    var l = Math.hypot(a[0], a[1], a[2]) || 1.0;
    return [a[0] / l, a[1] / l, a[2] / l];
  }

  function evalBandOrbitPos(band, r, thetaRad, latOffset) {
    var ct = Math.cos(thetaRad), st = Math.sin(thetaRad);
    var ci = Math.cos(band.incRad), si = Math.sin(band.incRad);
    var ca = Math.cos(band.ascRad), sa = Math.sin(band.ascRad);
    var x1 = r * ct;
    var z0 = r * st;
    var y1 = -z0 * si;
    var z1 = z0 * ci;
    var px = x1 * ca + z1 * sa;
    var py = y1;
    var pz = -x1 * sa + z1 * ca;
    if (latOffset) {
      px += band.planeNormal[0] * latOffset;
      py += band.planeNormal[1] * latOffset;
      pz += band.planeNormal[2] * latOffset;
    }
    return [px, py, pz];
  }

  function evalBandRadialOut(band, thetaRad) {
    var p = evalBandOrbitPos(band, 1.0, thetaRad, 0.0);
    return vNorm(p);
  }

  function evalBandTangent(band, thetaRad) {
    var ct = Math.cos(thetaRad), st = Math.sin(thetaRad);
    var ci = Math.cos(band.incRad), si = Math.sin(band.incRad);
    var ca = Math.cos(band.ascRad), sa = Math.sin(band.ascRad);
    var dx1 = -st;
    var dz0 = ct;
    var dy1 = -dz0 * si;
    var dz1 = dz0 * ci;
    return vNorm([dx1 * ca + dz1 * sa, dy1, -dx1 * sa + dz1 * ca]);
  }

  // ---------------------------------------------------------------------------
  // Hex Sail Builder (36 B stride: pos(3) + normal(3) + uv(2) + partId(1))
  // ---------------------------------------------------------------------------
  function createHexBuilder() {
    var verts = [];
    var indices = [];

    function pushVert(p, n, uv, partId) {
      var idx = verts.length / HEX_VERTEX_FLOATS;
      verts.push(p[0], p[1], p[2], n[0], n[1], n[2], uv[0], uv[1], partId);
      return idx;
    }

    function addTri(a, b, c, partId, normalOverride) {
      var n = normalOverride || crossNorm(a, b, c);
      var i0 = pushVert(a, n, [a[0] * 0.5 + 0.5, a[1] * 0.5 + 0.5], partId);
      var i1 = pushVert(b, n, [b[0] * 0.5 + 0.5, b[1] * 0.5 + 0.5], partId);
      var i2 = pushVert(c, n, [c[0] * 0.5 + 0.5, c[1] * 0.5 + 0.5], partId);
      indices.push(i0, i1, i2);
    }

    function addQuad(a, b, c, d, partId, normalOverride) {
      var n = normalOverride || crossNorm(a, b, c);
      var i0 = pushVert(a, n, [a[0] * 0.5 + 0.5, a[1] * 0.5 + 0.5], partId);
      var i1 = pushVert(b, n, [b[0] * 0.5 + 0.5, b[1] * 0.5 + 0.5], partId);
      var i2 = pushVert(c, n, [c[0] * 0.5 + 0.5, c[1] * 0.5 + 0.5], partId);
      var i3 = pushVert(d, n, [d[0] * 0.5 + 0.5, d[1] * 0.5 + 0.5], partId);
      indices.push(i0, i1, i2, i0, i2, i3);
    }

    // Slender triangular-prism strut between p0 and p1 (6 tris per strut)
    function addPrismStrut(p0, p1, radius, partId) {
      var axis = vSub(p1, p0);
      var len = Math.hypot(axis[0], axis[1], axis[2]);
      if (len < 1e-6) return;
      var dir = [axis[0] / len, axis[1] / len, axis[2] / len];
      var ref = Math.abs(dir[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
      var u = vNorm(vCross(dir, ref));
      var v = vNorm(vCross(dir, u));

      var ring0 = [];
      var ring1 = [];
      for (var k = 0; k < 3; k++) {
        var ang = (k / 3.0) * TWO_PI;
        var off = vAdd(vScale(u, Math.cos(ang) * radius), vScale(v, Math.sin(ang) * radius));
        ring0.push(vAdd(p0, off));
        ring1.push(vAdd(p1, off));
      }
      for (var j = 0; j < 3; j++) {
        var jn = (j + 1) % 3;
        addQuad(ring0[j], ring0[jn], ring1[jn], ring1[j], partId);
      }
    }

    function build(name) {
      var vertices = new Float32Array(verts);
      var idxArr = new Uint16Array(indices);
      return {
        name: name,
        vertices: vertices,
        indices: idxArr,
        vertexCount: vertices.length / HEX_VERTEX_FLOATS,
        indexCount: idxArr.length,
        triangleCount: idxArr.length / 3,
        strideBytes: HEX_VERTEX_BYTES,
      };
    }

    return {
      addTri: addTri,
      addQuad: addQuad,
      addPrismStrut: addPrismStrut,
      build: build,
    };
  }

  function hexRingPts(radius, zVal) {
    var pts = [];
    // Flat-top / flat-bottom regular hexagon: angles 0°, 60°, 120°, 180°, 240°, 300°
    for (var k = 0; k < 6; k++) {
      var ang = (k * 60.0) * DEG2RAD;
      pts.push([Math.cos(ang) * radius, Math.sin(ang) * radius, zVal]);
    }
    return pts;
  }

  /**
   * LOD 0 Hero Regular Hexagonal Solar Sail (exact 156 triangles per instance):
   *   - partId 0 (60 tris): Bold 3D beveled dark-cobalt/graphite hexagonal outer frame rim
   *   - partId 1 (30 tris): Recessed warm burnished copper-gold hexagonal sail face (front + rear collector bay)
   *   - partId 2 (48 tris): Central bronze hexagonal collector node + 3 slender dark-slate mounting tripod struts
   *                         + 3 rear structural brace ribs
   *   - partId 3 (18 tris): Rear cool-cobalt-slate thermal radiator collar & hub
   */
  function buildHexSailLod0Mesh() {
    var b = createHexBuilder();

    var rOutF = hexRingPts(1.00,  0.055);
    var rMidF = hexRingPts(0.91,  0.105);
    var rInTop = hexRingPts(0.80, 0.105);
    var rInRec = hexRingPts(0.80, 0.042);
    var rMidSailF = hexRingPts(0.42, 0.052);
    var rOutB = hexRingPts(1.00, -0.068);
    var rInRimB = hexRingPts(0.80, -0.105);
    var rHubB = hexRingPts(0.24, -0.098);
    var rRadB = hexRingPts(0.24, -0.175);
    var rNodeBase = hexRingPts(0.15, 0.052);
    var rNodeTop  = hexRingPts(0.11, 0.105);

    var centerF = [0.0, 0.0, 0.058];
    var centerNodeTop = [0.0, 0.0, 0.108];
    var centerRadB = [0.0, 0.0, -0.180];

    for (var k = 0; k < 6; k++) {
      var kn = (k + 1) % 6;

      // 1. partId = 0: Bold 3D beveled dark-cobalt hexagonal outer frame rim (10 tris/edge = 60 tris)
      b.addQuad(rOutF[k], rOutF[kn], rMidF[kn], rMidF[k], 0.0);       // outer front bevel (2)
      b.addQuad(rMidF[k], rMidF[kn], rInTop[kn], rInTop[k], 0.0);     // front rim flat (2)
      b.addQuad(rInTop[k], rInTop[kn], rInRec[kn], rInRec[k], 0.0);   // recessed inner bevel wall (2)
      b.addQuad(rOutB[k], rOutB[kn], rOutF[kn], rOutF[k], 0.0);       // outer hex perimeter wall (2)
      b.addQuad(rInRimB[k], rInRimB[kn], rOutB[kn], rOutB[k], 0.0);   // rear beveled cobalt rim (2)

      // 2. partId = 1: Recessed warm burnished copper-gold hexagonal solar sail face (5 tris/edge = 30 tris)
      // Front sunlit faceted hex face (3 tris/edge = 18 tris)
      b.addTri(centerF, rMidSailF[k], rMidSailF[kn], 1.0);
      b.addQuad(rMidSailF[k], rInRec[k], rInRec[kn], rMidSailF[kn], 1.0);
      // Rear outer-facing recessed burnished copper hex panel (2 tris/edge = 12 tris, reverse CCW for -Z)
      b.addQuad(rHubB[kn], rInRimB[kn], rInRimB[k], rHubB[k], 1.0, [0.0, 0.0, -1.0]);

      // 3. partId = 2: Central front bronze hexagonal collector node (3 tris/edge = 18 tris)
      b.addTri(centerNodeTop, rNodeTop[k], rNodeTop[kn], 2.0, [0.0, 0.0, 1.0]);
      b.addQuad(rNodeBase[k], rNodeBase[kn], rNodeTop[kn], rNodeTop[k], 2.0);

      // 4. partId = 3: Rear cool-cobalt-slate radiator collar & heatsink block (3 tris/edge = 18 tris)
      b.addTri(centerRadB, rRadB[kn], rRadB[k], 3.0, [0.0, 0.0, -1.0]);
      b.addQuad(rHubB[k], rRadB[k], rRadB[kn], rHubB[kn], 3.0);
    }

    // 5. partId = 2: 3 slender dark-slate mounting tripod struts + 3 rear tie struts (30 tris)
    // Creates the iconic H8b Shot 2 triangular truss mounting tripod behind every foreground hex sail!
    var mountApex = [0.0, 0.0, -0.58];
    for (var s = 0; s < 3; s++) {
      var vk = s * 2 + 1; // vertices 1 (60°), 3 (180°), 5 (300°)
      var anchor = [rOutB[vk][0] * 0.84, rOutB[vk][1] * 0.84, -0.085];
      // Main tripod leg from hex rim to truss mount apex (6 tris x 3 = 18 tris)
      b.addPrismStrut(anchor, mountApex, 0.036, 2.0);
      // Rear radial structural brace rib from rim to radiator collar (4 tris? Use 2-face rib or prism = 4 tris -> 12 tris)
      var vkOpp = (vk + 1) % 6;
      var ribOuter = [rOutB[vkOpp][0] * 0.82, rOutB[vkOpp][1] * 0.82, -0.095];
      var ribInner = [rHubB[vkOpp][0] * 0.96, rHubB[vkOpp][1] * 0.96, -0.115];
      var dir = vNorm(vSub(ribOuter, ribInner));
      var side = vScale([-dir[1], dir[0], 0.0], 0.034);
      var a0 = vAdd(ribInner, side), a1 = vSub(ribInner, side);
      var b0 = vAdd(ribOuter, side), b1 = vSub(ribOuter, side);
      var c0 = [ribInner[0], ribInner[1], ribInner[2] - 0.045];
      var c1 = [ribOuter[0], ribOuter[1], ribOuter[2] - 0.035];
      b.addQuad(a0, b0, c1, c0, 2.0);
      b.addQuad(c0, c1, b1, a1, 2.0);
    }

    return b.build('dyson_h9_hex_sail_lod0');
  }

  /**
   * LOD 1 Mid-Range Regular Hexagonal Solar Sail (exact 28 triangles per instance):
   *   - Preserves crisp regular 6-sided silhouette, bold dark-cobalt beveled rim,
   *     recessed burnished copper-gold center face, bronze hub, and rear radiator backing.
   */
  function buildHexSailLod1Mesh() {
    var b = createHexBuilder();

    var rOutF = hexRingPts(1.00,  0.045);
    var rInF  = hexRingPts(0.78,  0.040);
    var rInB  = hexRingPts(0.78, -0.045);

    // Front bold dark-cobalt hexagonal rim (6 quads = 12 tris, partId = 0)
    for (var k = 0; k < 6; k++) {
      var kn = (k + 1) % 6;
      b.addQuad(rOutF[k], rOutF[kn], rInF[kn], rInF[k], 0.0, [0.0, 0.0, 1.0]);
    }

    // Front copper-gold hexagonal sail face (4 tris, partId = 1)
    b.addTri(rInF[0], rInF[1], rInF[2], 1.0, [0.0, 0.0, 1.0]);
    b.addTri(rInF[0], rInF[2], rInF[3], 1.0, [0.0, 0.0, 1.0]);
    b.addTri(rInF[0], rInF[3], rInF[4], 1.0, [0.0, 0.0, 1.0]);
    b.addTri(rInF[0], rInF[4], rInF[5], 1.0, [0.0, 0.0, 1.0]);

    // Rear burnished copper-gold face (4 tris, partId = 1, -Z normal)
    b.addTri(rInB[0], rInB[2], rInB[1], 1.0, [0.0, 0.0, -1.0]);
    b.addTri(rInB[0], rInB[3], rInB[2], 1.0, [0.0, 0.0, -1.0]);
    b.addTri(rInB[0], rInB[4], rInB[3], 1.0, [0.0, 0.0, -1.0]);
    b.addTri(rInB[0], rInB[5], rInB[4], 1.0, [0.0, 0.0, -1.0]);

    // Central front bronze node pyramid (4 tris, partId = 2)
    var apexF = [0.0, 0.0, 0.14];
    var nf0 = [ 0.18,  0.00, 0.045];
    var nf1 = [ 0.00,  0.18, 0.045];
    var nf2 = [-0.18,  0.00, 0.045];
    var nf3 = [ 0.00, -0.18, 0.045];
    b.addTri(nf0, nf1, apexF, 2.0);
    b.addTri(nf1, nf2, apexF, 2.0);
    b.addTri(nf2, nf3, apexF, 2.0);
    b.addTri(nf3, nf0, apexF, 2.0);

    // Rear cool-cobalt-slate radiator pyramid hub (4 tris, partId = 3)
    var apexB = [0.0, 0.0, -0.16];
    var nb0 = [ 0.24,  0.00, -0.05];
    var nb1 = [ 0.00,  0.24, -0.05];
    var nb2 = [-0.24,  0.00, -0.05];
    var nb3 = [ 0.00, -0.24, -0.05];
    b.addTri(nb1, nb0, apexB, 3.0);
    b.addTri(nb2, nb1, apexB, 3.0);
    b.addTri(nb3, nb2, apexB, 3.0);
    b.addTri(nb0, nb3, apexB, 3.0);

    return b.build('dyson_h9_hex_sail_lod1');
  }

  // ---------------------------------------------------------------------------
  // Guide Rings & Hero Sector 0 Cathedral Megastructure Arch (1 SINGLE Draw Call!)
  // Stride = 48 B: pos(3) + normal(3) + uv(2) + meta(4: bandId, sectorId, orderFrac, partId)
  //   partId: 0 = bone-white ceramic, 1 = dark-steel-blue truss, 2 = gold energy drum, 3 = dark bulkhead trim
  // ---------------------------------------------------------------------------
  function buildGuideRingAndTrussMesh(bandDefsArg) {
    var M = root.DysonH9Math;
    var bands = bandDefsArg || (M && M.ORBITAL_BANDS);
    if (!bands || bands.length === 0) {
      throw new Error('DysonH9Mesh.buildGuideRingAndTrussMesh: bandDefs required');
    }

    var verts = [];
    var indices = [];

    function pushVert(p, n, uv, bandId, sectorId, orderFrac, partId) {
      var idx = verts.length / RING_VERTEX_FLOATS;
      verts.push(
        p[0], p[1], p[2],
        n[0], n[1], n[2],
        uv[0], uv[1],
        bandId, sectorId, orderFrac, partId
      );
      return idx;
    }

    function addQuad(a, b, c, d, uv0, uv1, uv2, uv3, bandId, sectorId, orderFrac, partId, normalOverride) {
      var n = normalOverride || crossNorm(a, b, c);
      var i0 = pushVert(a, n, uv0, bandId, sectorId, orderFrac, partId);
      var i1 = pushVert(b, n, uv1, bandId, sectorId, orderFrac, partId);
      var i2 = pushVert(c, n, uv2, bandId, sectorId, orderFrac, partId);
      var i3 = pushVert(d, n, uv3, bandId, sectorId, orderFrac, partId);
      indices.push(i0, i1, i2, i0, i2, i3);
    }

    function addTri(a, b, c, uv0, uv1, uv2, bandId, sectorId, orderFrac, partId, normalOverride) {
      var n = normalOverride || crossNorm(a, b, c);
      var i0 = pushVert(a, n, uv0, bandId, sectorId, orderFrac, partId);
      var i1 = pushVert(b, n, uv1, bandId, sectorId, orderFrac, partId);
      var i2 = pushVert(c, n, uv2, bandId, sectorId, orderFrac, partId);
      indices.push(i0, i1, i2);
    }

    // Oriented box in local basis (center, rightT, upN, outR) with half-extents (ht, hn, hr)
    function addOrientedBox(center, rightT, upN, outR, ht, hn, hr, bandId, sectorId, orderFrac, partId) {
      function pt(st, sn, sr) {
        return [
          center[0] + rightT[0] * (st * ht) + upN[0] * (sn * hn) + outR[0] * (sr * hr),
          center[1] + rightT[1] * (st * ht) + upN[1] * (sn * hn) + outR[1] * (sr * hr),
          center[2] + rightT[2] * (st * ht) + upN[2] * (sn * hn) + outR[2] * (sr * hr),
        ];
      }
      var p000 = pt(-1, -1, -1), p100 = pt( 1, -1, -1), p110 = pt( 1,  1, -1), p010 = pt(-1,  1, -1);
      var p001 = pt(-1, -1,  1), p101 = pt( 1, -1,  1), p111 = pt( 1,  1,  1), p011 = pt(-1,  1,  1);
      var nOut = outR;
      var nIn  = vScale(outR, -1.0);
      var nUp  = upN;
      var nDn  = vScale(upN, -1.0);
      var nRgt = rightT;
      var nLft = vScale(rightT, -1.0);
      var u0 = [0, 0], u1 = [1, 0], u2 = [1, 1], u3 = [0, 1];

      addQuad(p001, p101, p111, p011, u0, u1, u2, u3, bandId, sectorId, orderFrac, partId, nOut);
      addQuad(p100, p000, p010, p110, u0, u1, u2, u3, bandId, sectorId, orderFrac, partId, nIn);
      addQuad(p011, p111, p110, p010, u0, u1, u2, u3, bandId, sectorId, orderFrac, partId, nUp);
      addQuad(p000, p100, p101, p001, u0, u1, u2, u3, bandId, sectorId, orderFrac, partId, nDn);
      addQuad(p101, p100, p110, p111, u0, u1, u2, u3, bandId, sectorId, orderFrac, partId, nRgt);
      addQuad(p000, p001, p011, p010, u0, u1, u2, u3, bandId, sectorId, orderFrac, partId, nLft);
    }

    // Clamped-thickness 3-sided prism strut between world p0 & p1 (6 tris, zero dropout!)
    function addStrut(p0, p1, radius, bandId, sectorId, orderFrac, partId) {
      var axis = vSub(p1, p0);
      var len = Math.hypot(axis[0], axis[1], axis[2]);
      if (len < 1e-5) return;
      var dir = [axis[0] / len, axis[1] / len, axis[2] / len];
      var ref = Math.abs(dir[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
      var u = vNorm(vCross(dir, ref));
      var v = vNorm(vCross(dir, u));
      var rClamped = Math.max(0.0065, radius);

      var ring0 = [];
      var ring1 = [];
      for (var k = 0; k < 3; k++) {
        var ang = (k / 3.0) * TWO_PI;
        var off = vAdd(vScale(u, Math.cos(ang) * rClamped), vScale(v, Math.sin(ang) * rClamped));
        ring0.push(vAdd(p0, off));
        ring1.push(vAdd(p1, off));
      }
      for (var j = 0; j < 3; j++) {
        var jn = (j + 1) % 3;
        addQuad(
          ring0[j], ring0[jn], ring1[jn], ring1[j],
          [0.0, j / 3.0], [0.0, (j + 1) / 3.0], [len * 3.0, (j + 1) / 3.0], [len * 3.0, j / 3.0],
          bandId, sectorId, orderFrac, partId
        );
      }
    }

    // Sweep a 3-sided prism rail along a sector arc (segCount segments, 6 tris per segment)
    function addArcRail(band, rRail, latOffset, railRadius, sectorId, thetaStartRad, thetaEndRad, segCount, partId) {
      var planeN = band.planeNormal;
      var prevRing = null;
      var prevFrac = 0.0;

      for (var i = 0; i <= segCount; i++) {
        var frac = i / segCount;
        var th = thetaStartRad + (thetaEndRad - thetaStartRad) * frac;
        var center = evalBandOrbitPos(band, rRail, th, latOffset);
        var radOut = evalBandRadialOut(band, th);

        var ring = [];
        for (var k = 0; k < 3; k++) {
          var ang = (k / 3.0) * TWO_PI + 0.5236;
          var ca = Math.cos(ang) * railRadius;
          var sa = Math.sin(ang) * railRadius;
          ring.push([
            center[0] + radOut[0] * ca + planeN[0] * sa,
            center[1] + radOut[1] * ca + planeN[1] * sa,
            center[2] + radOut[2] * ca + planeN[2] * sa,
          ]);
        }

        if (prevRing) {
          var midFrac = (prevFrac + frac) * 0.5;
          for (var j = 0; j < 3; j++) {
            var jn = (j + 1) % 3;
            addQuad(
              prevRing[j], prevRing[jn], ring[jn], ring[j],
              [prevFrac * 4.0, j / 3.0], [prevFrac * 4.0, (j + 1) / 3.0],
              [frac * 4.0, (j + 1) / 3.0], [frac * 4.0, j / 3.0],
              band.id, sectorId, midFrac, partId
            );
          }
        }
        prevRing = ring;
        prevFrac = frac;
      }
    }

    // 8-sided cylindrical energy focusing drum along axisDir (28 tris)
    function addCylinderDrum(center, axisDir, radA, radB, halfLen, cylRad, bandId, sectorId, orderFrac, partId) {
      var sides = 8;
      var pNeg = vSub(center, vScale(axisDir, halfLen));
      var pPos = vAdd(center, vScale(axisDir, halfLen));
      var ringNeg = [];
      var ringPos = [];
      for (var k = 0; k < sides; k++) {
        var ang = (k / sides) * TWO_PI;
        var off = vAdd(vScale(radA, Math.cos(ang) * cylRad), vScale(radB, Math.sin(ang) * cylRad));
        ringNeg.push(vAdd(pNeg, off));
        ringPos.push(vAdd(pPos, off));
      }
      for (var j = 0; j < sides; j++) {
        var jn = (j + 1) % sides;
        addQuad(
          ringNeg[j], ringNeg[jn], ringPos[jn], ringPos[j],
          [j / sides, 0.0], [(j + 1) / sides, 0.0], [(j + 1) / sides, 1.0], [j / sides, 1.0],
          bandId, sectorId, orderFrac, partId
        );
        // End caps (4 tris/end via fan? 8 tris/end -> 16+16=32, or only outer visible cap = 8 tris -> 24 tris!)
        addTri(pPos, ringPos[j], ringPos[jn], [0.5, 0.5], [1, 0], [0, 1], bandId, sectorId, orderFrac, partId, axisDir);
      }
    }

    // -------------------------------------------------------------------------
    // PART A: Continuous Twin Slender Bone-White Ceramic Guide Rails + Sector
    //         Bulkhead Collars along ALL 4 H8b Orbital Bands (12 sectors each)
    // -------------------------------------------------------------------------
    var numSectors = 12;
    for (var b = 0; b < bands.length; b++) {
      var band = bands[b];
      var planeN = band.planeNormal;

      for (var s = 0; s < numSectors; s++) {
        var thStart = (s * 30.0 + band.phaseOffDeg) * DEG2RAD;
        var thEnd = ((s + 1) * 30.0 + band.phaseOffDeg) * DEG2RAD;
        var isHero = (b === 0 && s === 0);

        // Twin continuous slender bone-white ceramic guide rails flanking the centerline
        var segs = isHero ? 8 : 3;
        var railR = isHero ? 0.014 : 0.0115;
        addArcRail(band, band.rBase,  0.036, railR, s, thStart, thEnd, segs, 0.0);
        addArcRail(band, band.rBase, -0.036, railR, s, thStart, thEnd, segs, 0.0);

        // Periodic sector bulkhead collar sleeves flanking each inter-sector engineering gap
        if (!isHero) {
          var thCollar = thStart + 2.4 * DEG2RAD;
          var cPos = evalBandOrbitPos(band, band.rBase, thCollar, 0.0);
          var cTan = evalBandTangent(band, thCollar);
          var cOut = evalBandRadialOut(band, thCollar);
          // Ceramic collar sleeve (12 tris)
          addOrientedBox(cPos, cTan, planeN, cOut, 0.034, 0.062, 0.028, band.id, s, 0.06, 0.0);
        }
      }
    }

    // -------------------------------------------------------------------------
    // PART B: Hero Sector 0 Monumental Sculpted Cathedral Megastructure Arch
    //         (Band 0 / Band_A_Eq, R = 3.20, theta = 0°..30°, sectorId = 0)
    //         Matches H8b Shot 1 (lower-right foreground arch) & H8b Shot 2!
    // -------------------------------------------------------------------------
    var heroBand = bands[0];
    var heroN = heroBand.planeNormal; // [0, 1, 0]
    var heroStartRad = 0.8 * DEG2RAD;
    var heroEndRad = 29.2 * DEG2RAD;
    var numBays = 10;

    // 1. Continuous heavy bone-white ceramic upper & lower cathedral arch spines (partId = 0)
    addArcRail(heroBand, heroBand.rBase + 0.035,  0.145, 0.044, 0, heroStartRad, heroEndRad, 12, 0.0);
    addArcRail(heroBand, heroBand.rBase + 0.035, -0.145, 0.044, 0, heroStartRad, heroEndRad, 12, 0.0);
    // Central recessed ceramic rib spine
    addArcRail(heroBand, heroBand.rBase + 0.068,  0.000, 0.052, 0, heroStartRad, heroEndRad, 12, 0.0);

    // 2. 10 Sculpted Ribbed Bone-White Ceramic Cathedral Arch Pilasters + Warm-Gold Energy Drums
    for (var bay = 0; bay < numBays; bay++) {
      var fBay = (bay + 0.5) / numBays;
      var thBay = heroStartRad + (heroEndRad - heroStartRad) * fBay;
      var bTan = evalBandTangent(heroBand, thBay);
      var bOut = evalBandRadialOut(heroBand, thBay);

      // Massive sculpted ribbed bone-white ceramic cathedral pilaster arch block (partId = 0)
      var pilasterPos = evalBandOrbitPos(heroBand, heroBand.rBase + 0.042, thBay, 0.0);
      addOrientedBox(pilasterPos, bTan, heroN, bOut, 0.046, 0.195, 0.072, 0, 0, fBay, 0.0);

      // Upper & lower stepped ceramic cornice flanges framing the archway bay
      var capTop = evalBandOrbitPos(heroBand, heroBand.rBase + 0.052, thBay,  0.175);
      var capBot = evalBandOrbitPos(heroBand, heroBand.rBase + 0.052, thBay, -0.175);
      addOrientedBox(capTop, bTan, heroN, bOut, 0.064, 0.032, 0.088, 0, 0, fBay, 0.0);
      addOrientedBox(capBot, bTan, heroN, bOut, 0.064, 0.032, 0.088, 0, 0, fBay, 0.0);

      // Warm-gold cylindrical energy focusing drum nested in the bay recess between pilasters (partId = 2)
      if (bay < numBays - 1) {
        var fDrum = (bay + 1.0) / numBays;
        var thDrum = heroStartRad + (heroEndRad - heroStartRad) * fDrum;
        var dTan = evalBandTangent(heroBand, thDrum);
        var dOut = evalBandRadialOut(heroBand, thDrum);
        var drumCenter = evalBandOrbitPos(heroBand, heroBand.rBase - 0.005, thDrum, 0.0);
        // Oriented radially inward/outward like the glowing golden barrels in H8b Shot 2!
        addCylinderDrum(drumCenter, vScale(dOut, -1.0), dTan, heroN, 0.082, 0.046, 0, 0, fDrum, 2.0);
      }
    }

    // 3. Monumental Dark-Steel-Blue Triangular Space-Frame Truss Superstructure (partId = 1)
    //    Wraps the bone-white ceramic cathedral arch with crisp clamped-thickness corner chords
    //    and triangular diagonal truss struts (H8b Shot 1 & Shot 2 signature architecture!).
    var rTrussIn  = heroBand.rBase - 0.105;
    var rTrussOut = heroBand.rBase + 0.155;
    var latTruss = 0.228;

    // 4 main longitudinal outer/inner corner steel-blue truss chords
    addArcRail(heroBand, rTrussIn,   latTruss, 0.011, 0, heroStartRad, heroEndRad, 12, 1.0);
    addArcRail(heroBand, rTrussIn,  -latTruss, 0.011, 0, heroStartRad, heroEndRad, 12, 1.0);
    addArcRail(heroBand, rTrussOut,  latTruss, 0.011, 0, heroStartRad, heroEndRad, 12, 1.0);
    addArcRail(heroBand, rTrussOut, -latTruss, 0.011, 0, heroStartRad, heroEndRad, 12, 1.0);

    // 2 inner foreground hex-sail mounting stringer rails (aligning directly behind foreground hex rows!)
    addArcRail(heroBand, heroBand.rBase - 0.118,  0.105, 0.009, 0, heroStartRad, heroEndRad, 12, 1.0);
    addArcRail(heroBand, heroBand.rBase - 0.118, -0.105, 0.009, 0, heroStartRad, heroEndRad, 12, 1.0);

    // Triangular cross-frames & diagonal space-frame bracing struts along the 10 cathedral bays
    var trussBays = 10;
    for (var tb = 0; tb < trussBays; tb++) {
      var f0 = tb / trussBays;
      var f1 = (tb + 1) / trussBays;
      var fMid = (f0 + f1) * 0.5;
      var th0 = heroStartRad + (heroEndRad - heroStartRad) * f0;
      var th1 = heroStartRad + (heroEndRad - heroStartRad) * f1;

      var inTop0  = evalBandOrbitPos(heroBand, rTrussIn,  th0,  latTruss);
      var inBot0  = evalBandOrbitPos(heroBand, rTrussIn,  th0, -latTruss);
      var outTop0 = evalBandOrbitPos(heroBand, rTrussOut, th0,  latTruss);
      var outBot0 = evalBandOrbitPos(heroBand, rTrussOut, th0, -latTruss);

      var inTop1  = evalBandOrbitPos(heroBand, rTrussIn,  th1,  latTruss);
      var inBot1  = evalBandOrbitPos(heroBand, rTrussIn,  th1, -latTruss);
      var outTop1 = evalBandOrbitPos(heroBand, rTrussOut, th1,  latTruss);
      var outBot1 = evalBandOrbitPos(heroBand, rTrussOut, th1, -latTruss);

      // Transverse cross-ring frame struts at station th0
      addStrut(inTop0, outTop0, 0.0085, 0, 0, f0, 1.0);
      addStrut(inBot0, outBot0, 0.0085, 0, 0, f0, 1.0);
      addStrut(outTop0, outBot0, 0.0085, 0, 0, f0, 1.0);
      addStrut(inTop0, inBot0, 0.0075, 0, 0, f0, 1.0);

      // Alternating Warren-truss diagonals on top, bottom, inner, and outer faces!
      if (tb % 2 === 0) {
        addStrut(inTop0, outTop1, 0.0075, 0, 0, fMid, 1.0);
        addStrut(inBot0, outBot1, 0.0075, 0, 0, fMid, 1.0);
        addStrut(outTop0, outBot1, 0.0075, 0, 0, fMid, 1.0);
        addStrut(inTop0, inBot1, 0.0070, 0, 0, fMid, 1.0);
      } else {
        addStrut(outTop0, inTop1, 0.0075, 0, 0, fMid, 1.0);
        addStrut(outBot0, inBot1, 0.0075, 0, 0, fMid, 1.0);
        addStrut(outBot0, outTop1, 0.0075, 0, 0, fMid, 1.0);
        addStrut(inBot0, inTop1, 0.0070, 0, 0, fMid, 1.0);
      }
    }

    var vertices = new Float32Array(verts);
    var idxArr = new Uint16Array(indices);
    return {
      name: 'dyson_h9_guide_rings_and_hero_truss',
      vertices: vertices,
      indices: idxArr,
      vertexCount: vertices.length / RING_VERTEX_FLOATS,
      indexCount: idxArr.length,
      triangleCount: idxArr.length / 3,
      strideBytes: RING_VERTEX_BYTES,
    };
  }

  /**
   * LOD 2 Far-Field 4-Band Hex Ribbon Shell (exact 1,536 triangles across all 4 H8b bands):
   *   - 4 H8b orbital bands x 2 concentric radial layers x 96 angular segments x 2 tris = 1,536 tris.
   *   - Vertex stride = 44 B (11 floats):
   *       loc 0: aPos       (vec3)
   *       loc 1: aNormal    (vec3, strictly inward toward Star [0,0,0])
   *       loc 2: aBandMeta0 (vec2: thetaInBand [0..2PI], acrossV [-1..+1])
   *       loc 3: aBandMeta1 (vec3: bandId [0..3], angularSpeedRadS, bandLayer [0|1])
   */
  function buildFarLod2HexBandMesh(bandDefsArg) {
    var M = root.DysonH9Math;
    var bands = bandDefsArg || (M && M.ORBITAL_BANDS);
    if (!bands || bands.length === 0) {
      throw new Error('DysonH9Mesh.buildFarLod2HexBandMesh: bandDefs required');
    }

    var angularSegs = 96; // exact multiple of 12 sectors (8 segs per 30° sector)
    var verts = [];
    var indices = [];
    var vCursor = 0;

    for (var b = 0; b < bands.length; b++) {
      var band = bands[b];
      var planeN = band.planeNormal;
      var halfW = band.bandHalfWidth || 0.235;

      for (var layer = 0; layer < 2; layer++) {
        var rLayer = band.rBase + (layer === 0 ? -0.036 : 0.036);
        var wLayer = halfW * (layer === 0 ? 1.0 : 0.94);
        var baseVert = vCursor;

        for (var seg = 0; seg <= angularSegs; seg++) {
          var frac = seg / angularSegs;
          var thetaInBand = frac * TWO_PI; // 0..2PI aligned with Sector 0..11!
          var thetaWorld = thetaInBand + band.phaseOffRad;
          var center = evalBandOrbitPos(band, rLayer, thetaWorld, 0.0);

          for (var side = 0; side < 2; side++) {
            var acrossV = side === 0 ? -1.0 : 1.0;
            var px = center[0] + planeN[0] * (acrossV * wLayer);
            var py = center[1] + planeN[1] * (acrossV * wLayer);
            var pz = center[2] + planeN[2] * (acrossV * wLayer);

            // Inward star-facing normal
            var len = Math.hypot(px, py, pz) || 1.0;
            var nx = -px / len;
            var ny = -py / len;
            var nz = -pz / len;

            verts.push(
              px, py, pz,
              nx, ny, nz,
              thetaInBand, acrossV,
              band.id, band.angularSpeedRadS, layer
            );
            vCursor++;
          }
        }

        for (var q = 0; q < angularSegs; q++) {
          var i0 = baseVert + q * 2;
          var i1 = i0 + 1;
          var i2 = i0 + 2;
          var i3 = i0 + 3;
          indices.push(i0, i2, i1, i1, i2, i3);
        }
      }
    }

    var vertices = new Float32Array(verts);
    var idxArr = new Uint16Array(indices);
    return {
      name: 'dyson_h9_lod2_hex_band',
      vertices: vertices,
      indices: idxArr,
      vertexCount: vertices.length / BAND_VERTEX_FLOATS,
      indexCount: idxArr.length,
      triangleCount: idxArr.length / 3,
      strideBytes: BAND_VERTEX_BYTES,
    };
  }

  /**
   * Restrained Warm-Gold Industrial Energy Transmission Beams (exact 96 triangles, 1 draw call, 0 tex):
   *   - 4 H8b orbital bands x 12 longitude sectors x 1 thin filament (halfW = 0.009).
   *   - Vertex stride = 36 B (9 floats):
   *       loc 0: aPos      (vec3)
   *       loc 1: aBeamUv   (vec2: u [0..1], v [-1..+1])
   *       loc 2: aBeamMeta (vec4: sectorId [0..11], phaseOffset, bandId [0..3], orderFrac)
   */
  function buildPowerBeamMesh(bandDefsArg) {
    var M = root.DysonH9Math;
    var bands = bandDefsArg || (M && M.ORBITAL_BANDS);
    if (!bands || bands.length === 0) {
      throw new Error('DysonH9Mesh.buildPowerBeamMesh: bandDefs required');
    }

    var verts = [];
    var indices = [];
    var vCursor = 0;
    var halfW = 0.009;

    for (var b = 0; b < bands.length; b++) {
      var band = bands[b];
      for (var s = 0; s < 12; s++) {
        var t0 = (s * 30.0 + 3.0 + band.phaseOffDeg) * DEG2RAD;
        var t1 = (s * 30.0 + 27.0 + band.phaseOffDeg) * DEG2RAD;
        var p0 = evalBandOrbitPos(band, band.rBase - 0.14, t0, 0.0);
        // Alternate chordal relay links along sector inner edge and inward collector relay links
        var p1 = ((s + b) % 3 === 0)
          ? evalBandOrbitPos(band, 1.92, (t0 + t1) * 0.5, 0.0)
          : evalBandOrbitPos(band, band.rBase - 0.14, t1, 0.0);

        var dx = p1[0] - p0[0], dy = p1[1] - p0[1], dz = p1[2] - p0[2];
        var mx = (p0[0] + p1[0]) * 0.5, my = (p0[1] + p1[1]) * 0.5, mz = (p0[2] + p1[2]) * 0.5;
        var sx = dy * mz - dz * my;
        var sy = dz * mx - dx * mz;
        var sz = dx * my - dy * mx;
        var slen = Math.hypot(sx, sy, sz) || 1.0;
        sx = (sx / slen) * halfW;
        sy = (sy / slen) * halfW;
        sz = (sz / slen) * halfW;

        var phaseOff = (s * 0.13 + b * 0.27) % 1.0;
        var base = vCursor;

        verts.push(p0[0] - sx, p0[1] - sy, p0[2] - sz, 0.0, -1.0, s, phaseOff, band.id, 0.15);
        verts.push(p0[0] + sx, p0[1] + sy, p0[2] + sz, 0.0,  1.0, s, phaseOff, band.id, 0.15);
        verts.push(p1[0] - sx, p1[1] - sy, p1[2] - sz, 1.0, -1.0, s, phaseOff, band.id, 0.85);
        verts.push(p1[0] + sx, p1[1] + sy, p1[2] + sz, 1.0,  1.0, s, phaseOff, band.id, 0.85);
        vCursor += 4;

        indices.push(base, base + 2, base + 1, base + 1, base + 2, base + 3);
      }
    }

    var vertices = new Float32Array(verts);
    var idxArr = new Uint16Array(indices);
    return {
      name: 'dyson_h9_power_beams',
      vertices: vertices,
      indices: idxArr,
      vertexCount: vertices.length / BEAM_VERTEX_FLOATS,
      indexCount: idxArr.length,
      triangleCount: idxArr.length / 3,
      strideBytes: BEAM_VERTEX_BYTES,
    };
  }

  return {
    HEX_VERTEX_FLOATS: HEX_VERTEX_FLOATS,
    HEX_VERTEX_BYTES: HEX_VERTEX_BYTES,
    RING_VERTEX_FLOATS: RING_VERTEX_FLOATS,
    RING_VERTEX_BYTES: RING_VERTEX_BYTES,
    BAND_VERTEX_FLOATS: BAND_VERTEX_FLOATS,
    BAND_VERTEX_BYTES: BAND_VERTEX_BYTES,
    BEAM_VERTEX_FLOATS: BEAM_VERTEX_FLOATS,
    BEAM_VERTEX_BYTES: BEAM_VERTEX_BYTES,
    // Primary H9 builders
    buildHexSailLod0Mesh: buildHexSailLod0Mesh,
    buildHexSailLod1Mesh: buildHexSailLod1Mesh,
    buildGuideRingAndTrussMesh: buildGuideRingAndTrussMesh,
    buildFarLod2HexBandMesh: buildFarLod2HexBandMesh,
    buildPowerBeamMesh: buildPowerBeamMesh,
    // Compatibility aliases
    buildCollectorLod0Mesh: buildHexSailLod0Mesh,
    buildCollectorLod1Mesh: buildHexSailLod1Mesh,
    buildFarLod2BandShellMesh: buildFarLod2HexBandMesh,
  };
});
