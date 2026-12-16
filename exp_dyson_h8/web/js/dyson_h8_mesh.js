/**
 * Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Procedural Style E Industrial
 * Dyson Collector Meshes (LOD 0 Hero, LOD 1 Mid, LOD 2 Far Band Shell & Power Beams).
 *
 * UMD module exposing `window.DysonH8Mesh` (browser) and `module.exports` (Node unit tests).
 *
 * Exact Geometry Budget:
 *   - `buildCollectorLod0Mesh()`  : 200 tris (faceted octagonal solar sail wings + bone-white
 *                                   ceramic spine/truss/wingtip rails + central bronze core/manifolds + rear radiator)
 *   - `buildCollectorLod1Mesh()`  : 28 tris  (~7.1x lighter faceted hexagonal collector + spine)
 *   - `buildFarLod2BandShellMesh()`: 1,920 tris total across all 12 sectors (2 concentric ribbon
 *                                   layers x 40 angular segments -> ~853x fewer tris than 8,192 LOD 0!)
 *   - `buildPowerBeamMesh()`      : 144 tris total (12 sectors x 6 restrained warm-gold conduits)
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.DysonH8Mesh = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  var COLLECTOR_VERTEX_FLOATS = 9; // pos(3) + normal(3) + uv(2) + partId(1)
  var COLLECTOR_VERTEX_BYTES = COLLECTOR_VERTEX_FLOATS * 4; // 36 B

  var BAND_VERTEX_FLOATS = 11; // pos(3) + normal(3) + meta0(2) + meta1(3)
  var BAND_VERTEX_BYTES = BAND_VERTEX_FLOATS * 4; // 44 B

  var BEAM_VERTEX_FLOATS = 8; // pos(3) + uv(2) + meta(3)
  var BEAM_VERTEX_BYTES = BEAM_VERTEX_FLOATS * 4; // 32 B

  function crossNorm(a, b, c) {
    var ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
    var vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    var nx = uy * vz - uz * vy;
    var ny = uz * vx - ux * vz;
    var nz = ux * vy - uy * vx;
    var len = Math.hypot(nx, ny, nz) || 1.0;
    return [nx / len, ny / len, nz / len];
  }

  function createCollectorBuilder() {
    var verts = [];
    var indices = [];

    function pushVert(p, n, uv, partId) {
      var idx = verts.length / COLLECTOR_VERTEX_FLOATS;
      verts.push(p[0], p[1], p[2], n[0], n[1], n[2], uv[0], uv[1], partId);
      return idx;
    }

    function addTri(a, b, c, uvA, uvB, uvC, partId, normalOverride) {
      var n = normalOverride || crossNorm(a, b, c);
      var i0 = pushVert(a, n, uvA || [a[0] * 0.5 + 0.5, a[1] * 0.5 + 0.5], partId);
      var i1 = pushVert(b, n, uvB || [b[0] * 0.5 + 0.5, b[1] * 0.5 + 0.5], partId);
      var i2 = pushVert(c, n, uvC || [c[0] * 0.5 + 0.5, c[1] * 0.5 + 0.5], partId);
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

    function addBox(x0, x1, y0, y1, z0, z1, partFront, partBack, partSide) {
      var pF = partFront;
      var pB = partBack !== undefined ? partBack : partFront;
      var pS = partSide !== undefined ? partSide : partFront;
      // +Z front (facing Star)
      addQuad([x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1], pF, [0, 0, 1]);
      // -Z back (facing deep space)
      addQuad([x1, y0, z0], [x0, y0, z0], [x0, y1, z0], [x1, y1, z0], pB, [0, 0, -1]);
      // +X right
      addQuad([x1, y0, z1], [x1, y0, z0], [x1, y1, z0], [x1, y1, z1], pS, [1, 0, 0]);
      // -X left
      addQuad([x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0], pS, [-1, 0, 0]);
      // +Y top
      addQuad([x0, y1, z1], [x1, y1, z1], [x1, y1, z0], [x0, y1, z0], pS, [0, 1, 0]);
      // -Y bottom
      addQuad([x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1], pS, [0, -1, 0]);
    }

    function addExtrudedPoly(poly2d, zBack, zFront, cantSignX, cantSlopeZ, partFront, partBack, partRim) {
      var nPts = poly2d.length;
      // Compute polygon centroid for clean fan triangulation
      var cx = 0, cy = 0;
      for (var i = 0; i < nPts; i++) {
        cx += poly2d[i][0];
        cy += poly2d[i][1];
      }
      cx /= nPts;
      cy /= nPts;

      function frontPt(pt) {
        var dx = Math.abs(pt[0]) - 0.18;
        return [pt[0], pt[1], zFront + Math.max(0.0, dx) * cantSlopeZ];
      }
      function backPt(pt) {
        var dx = Math.abs(pt[0]) - 0.18;
        return [pt[0], pt[1], zBack + Math.max(0.0, dx) * cantSlopeZ];
      }

      var cF = frontPt([cx, cy]);
      var cB = backPt([cx, cy]);

      for (var k = 0; k < nPts; k++) {
        var p0 = poly2d[k];
        var p1 = poly2d[(k + 1) % nPts];
        var f0 = frontPt(p0);
        var f1 = frontPt(p1);
        var b0 = backPt(p0);
        var b1 = backPt(p1);

        // Front solar sail face (+Z facing Star)
        addTri(cF, f0, f1, null, null, null, partFront);
        // Back radiator face (-Z facing deep space, reverse winding)
        addTri(cB, b1, b0, null, null, null, partBack);
        // Chamfered ceramic edge rim
        addQuad(f0, b0, b1, f1, partRim);
      }
    }

    function build(name) {
      var vertices = new Float32Array(verts);
      var idxArr = new Uint16Array(indices);
      return {
        name: name,
        vertices: vertices,
        indices: idxArr,
        vertexCount: vertices.length / COLLECTOR_VERTEX_FLOATS,
        indexCount: idxArr.length,
        triangleCount: idxArr.length / 3,
        strideBytes: COLLECTOR_VERTEX_BYTES,
      };
    }

    return {
      addTri: addTri,
      addQuad: addQuad,
      addBox: addBox,
      addExtrudedPoly: addExtrudedPoly,
      build: build,
    };
  }

  /**
   * LOD 0 Hero Dyson Collector (~204 triangles):
   *   - Left & right faceted octagonal solar collector wings (subtle concave cant toward Star)
   *   - Bone-white ceramic central structural spine, dual cross-truss wing spars & relay masts
   *   - Central warm-bronze octagonal thermal power concentrator drum + rear radiator collar
   *   - Deep cool-slate radiator backplates on -Z space-facing side
   */
  function buildCollectorLod0Mesh() {
    var b = createCollectorBuilder();

    // 1. Right (+X) and Left (-X) chamfered octagonal collector wings (partId: front=1 sail, back=3 radiator, rim=0 ceramic)
    var rightWing = [
      [0.20, -0.44],
      [0.86, -0.58],
      [1.06, -0.34],
      [1.06,  0.34],
      [0.86,  0.58],
      [0.20,  0.44],
    ];
    // Mirror CCW for left wing
    var leftWing = [
      [-0.20,  0.44],
      [-0.86,  0.58],
      [-1.06,  0.34],
      [-1.06, -0.34],
      [-0.86, -0.58],
      [-0.20, -0.44],
    ];
    // Subtle +0.06 concave cant toward Star so left/right wings catch dramatic directional highlights!
    b.addExtrudedPoly(rightWing, -0.042, 0.042, 1, 0.065, 1.0, 3.0, 0.0);
    b.addExtrudedPoly(leftWing, -0.042, 0.042, -1, 0.065, 1.0, 3.0, 0.0);

    // 2. Bone-white ceramic central structural spine + upper/lower docking masts (partId = 0)
    b.addBox(-0.14, 0.14, -0.72, 0.72, -0.085, 0.075, 0.0, 0.0, 0.0);
    // Upper & lower cross-truss wing spars bridging both solar wings
    b.addBox(-0.96, 0.96,  0.22, 0.30, -0.062, 0.068, 0.0, 0.0, 0.0);
    b.addBox(-0.96, 0.96, -0.30, -0.22, -0.062, 0.068, 0.0, 0.0, 0.0);
    // Top & bottom equatorial relay collar lugs
    b.addBox(-0.07, 0.07,  0.72, 0.88, -0.055, 0.055, 0.0, 0.0, 0.0);
    b.addBox(-0.07, 0.07, -0.88, -0.72, -0.055, 0.055, 0.0, 0.0, 0.0);

    // 3. Central warm-bronze octagonal thermal power concentrator drum (+Z star-facing, partId = 2)
    var octPts = [];
    var rOct = 0.23;
    for (var i = 0; i < 8; i++) {
      var ang = (i + 0.5) * (Math.PI / 4.0);
      octPts.push([Math.cos(ang) * rOct, Math.sin(ang) * rOct]);
    }
    b.addExtrudedPoly(octPts, 0.060, 0.165, 0, 0.0, 2.0, 2.0, 2.0);
    // Flanking warm-bronze thermal intake manifolds (+Y / -Y of central core, partId = 2)
    b.addBox(-0.11, 0.11,  0.25, 0.44,  0.045, 0.125, 2.0, 2.0, 2.0);
    b.addBox(-0.11, 0.11, -0.44, -0.25, 0.045, 0.125, 2.0, 2.0, 2.0);

    // 4. Bone-white ceramic outer wingtip stabilizer rails (crisp architectural edge silhouette in View C, partId = 0)
    b.addBox( 1.03,  1.10, -0.36, 0.36, -0.055, 0.115, 0.0, 0.0, 0.0);
    b.addBox(-1.10, -1.03, -0.36, 0.36, -0.055, 0.115, 0.0, 0.0, 0.0);

    // 5. Rear cool-slate radiator heat-sink fin block (-Z deep-space side, partId = 3)
    b.addBox(-0.18, 0.18, -0.34, 0.34, -0.155, -0.082, 3.0, 3.0, 3.0);

    return b.build('dyson_collector_lod0_hero');
  }

  /**
   * LOD 1 Mid-Range Dyson Collector (28 triangles, ~7x lighter than LOD 0!):
   *   - Preserves exact wingspan, octagonal silhouette, sunlit front vs cool-slate back,
   *     bone-white ceramic spine bar, and central bronze power hub.
   */
  function buildCollectorLod1Mesh() {
    var b = createCollectorBuilder();

    // Faceted hexagonal front solar sail (+Z, partId = 1, 4 tris)
    var fL  = [-1.05,  0.00, 0.06];
    var fTL = [-0.62,  0.54, 0.05];
    var fTR = [ 0.62,  0.54, 0.05];
    var fR  = [ 1.05,  0.00, 0.06];
    var fBR = [ 0.62, -0.54, 0.05];
    var fBL = [-0.62, -0.54, 0.05];
    b.addTri(fTL, fL,  fBL, null, null, null, 1.0, [0, 0, 1]);
    b.addTri(fTL, fBL, fBR, null, null, null, 1.0, [0, 0, 1]);
    b.addTri(fTL, fBR, fTR, null, null, null, 1.0, [0, 0, 1]);
    b.addTri(fTR, fBR, fR,  null, null, null, 1.0, [0, 0, 1]);

    // Faceted hexagonal rear cool-slate radiator back (-Z, partId = 3, 4 tris)
    var bL  = [-1.05,  0.00, -0.04];
    var bTL = [-0.62,  0.54, -0.04];
    var bTR = [ 0.62,  0.54, -0.04];
    var bR  = [ 1.05,  0.00, -0.04];
    var bBR = [ 0.62, -0.54, -0.04];
    var bBL = [-0.62, -0.54, -0.04];
    b.addTri(bTL, bBL, bL,  null, null, null, 3.0, [0, 0, -1]);
    b.addTri(bTL, bBR, bBL, null, null, null, 3.0, [0, 0, -1]);
    b.addTri(bTL, bTR, bBR, null, null, null, 3.0, [0, 0, -1]);
    b.addTri(bTR, bR,  bBR, null, null, null, 3.0, [0, 0, -1]);

    // Bone-white ceramic structural spine bar (partId = 0, 12 tris)
    b.addBox(-0.14, 0.14, -0.74, 0.74, -0.08, 0.08, 0.0, 0.0, 0.0);

    // Central warm-bronze power concentrator pyramid on +Z (partId = 2, 4 tris) + rear radiator fin (partId = 3, 4 tris)
    var apexF = [0.0, 0.0, 0.18];
    var c0 = [ 0.22,  0.00, 0.07];
    var c1 = [ 0.00,  0.22, 0.07];
    var c2 = [-0.22,  0.00, 0.07];
    var c3 = [ 0.00, -0.22, 0.07];
    b.addTri(c0, c1, apexF, null, null, null, 2.0);
    b.addTri(c1, c2, apexF, null, null, null, 2.0);
    b.addTri(c2, c3, apexF, null, null, null, 2.0);
    b.addTri(c3, c0, apexF, null, null, null, 2.0);

    var apexB = [0.0, 0.0, -0.15];
    var r0 = [ 0.20,  0.00, -0.07];
    var r1 = [ 0.00,  0.20, -0.07];
    var r2 = [-0.20,  0.00, -0.07];
    var r3 = [ 0.00, -0.20, -0.07];
    b.addTri(r1, r0, apexB, null, null, null, 3.0);
    b.addTri(r2, r1, apexB, null, null, null, 3.0);
    b.addTri(r3, r2, apexB, null, null, null, 3.0);
    b.addTri(r0, r3, apexB, null, null, null, 3.0);

    return b.build('dyson_collector_lod1_mid');
  }

  /**
   * LOD 2 Far-Field Merged Multi-Band Dyson Shell (1,920 triangles total across 12 sectors):
   *   - 12 sectors x 2 slightly offset concentric orbital ribbon layers x 40 angular segments x 2 tris.
   *   - Vertex stride = 44 B (11 floats):
   *       loc 0: aPos (vec3)
   *       loc 1: aNormal (vec3, strictly inward toward Star [0,0,0])
   *       loc 2: aBandMeta0 (vec2: angleRad, acrossV [-1..+1])
   *       loc 3: aBandMeta1 (vec3: sectorId, angularSpeedRadS, bandLayer [0|1])
   */
  function buildFarLod2BandShellMesh(sectorDefsArg) {
    var M = root.DysonH8Math;
    var sectorDefs = sectorDefsArg || (M && M.SECTOR_DEFS);
    if (!sectorDefs || sectorDefs.length === 0) {
      throw new Error('DysonH8Mesh.buildFarLod2BandShellMesh: sectorDefs required');
    }

    var TWO_PI = Math.PI * 2.0;
    var angularSegs = 40;
    var verts = [];
    var indices = [];
    var vCursor = 0;

    function evalPos(r, inc, asc, theta) {
      var ct = Math.cos(theta), st = Math.sin(theta);
      var ci = Math.cos(inc), si = Math.sin(inc);
      var ca = Math.cos(asc), sa = Math.sin(asc);
      var x1 = r * ct;
      var z0 = r * st;
      var y1 = -z0 * si;
      var z1 = z0 * ci;
      return [x1 * ca + z1 * sa, y1, -x1 * sa + z1 * ca];
    }

    function evalOrbitalNormal(inc, asc) {
      // Plane normal of rotated XZ plane = rotateY(asc) * rotateX(inc) * (0, 1, 0)
      var ci = Math.cos(inc), si = Math.sin(inc);
      var ca = Math.cos(asc), sa = Math.sin(asc);
      // rotateX(inc) * (0,1,0) = (0, cos(inc), sin(inc))
      var x1 = 0.0;
      var y1 = ci;
      var z1 = si;
      return [x1 * ca + z1 * sa, y1, -x1 * sa + z1 * ca];
    }

    for (var s = 0; s < sectorDefs.length; s++) {
      var def = sectorDefs[s];
      var planeN = evalOrbitalNormal(def.incRad, def.ascRad);
      var halfW = def.bandHalfWidth || 0.245;

      // 2 concentric ribbon layers give authentic multi-lane 3D shell volume
      for (var layer = 0; layer < 2; layer++) {
        var rLayer = def.rBase + (layer === 0 ? -0.024 : 0.024);
        var wLayer = halfW * (layer === 0 ? 1.0 : 0.78);
        var baseVert = vCursor;

        for (var seg = 0; seg <= angularSegs; seg++) {
          var frac = seg / angularSegs;
          var theta = frac * TWO_PI;
          var center = evalPos(rLayer, def.incRad, def.ascRad, theta);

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
              theta, acrossV,
              def.id, def.angularSpeedRadS, layer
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
      name: 'dyson_far_lod2_band_shell',
      vertices: vertices,
      indices: idxArr,
      vertexCount: vertices.length / BAND_VERTEX_FLOATS,
      indexCount: idxArr.length,
      triangleCount: idxArr.length / 3,
      strideBytes: BAND_VERTEX_BYTES,
    };
  }

  /**
   * Restrained Warm-Gold Industrial Energy Transmission Beams (144 triangles total, 1 draw call):
   *   - 12 sectors x 6 thin crisp filaments connecting orbital relay nodes along the inner shell.
   *   - Vertex stride = 32 B (8 floats):
   *       loc 0: aPos (vec3)
   *       loc 1: aBeamUv (vec2: u [0..1], v [-1..+1])
   *       loc 2: aBeamMeta (vec3: sectorId, phaseOffset, angularSpeedRadS)
   */
  function buildPowerBeamMesh(sectorDefsArg) {
    var M = root.DysonH8Math;
    var sectorDefs = sectorDefsArg || (M && M.SECTOR_DEFS);
    if (!sectorDefs || sectorDefs.length === 0) {
      throw new Error('DysonH8Mesh.buildPowerBeamMesh: sectorDefs required');
    }

    var TWO_PI = Math.PI * 2.0;
    var beamsPerSector = 6;
    var verts = [];
    var indices = [];
    var vCursor = 0;

    function evalPos(r, inc, asc, theta) {
      var ct = Math.cos(theta), st = Math.sin(theta);
      var ci = Math.cos(inc), si = Math.sin(inc);
      var ca = Math.cos(asc), sa = Math.sin(asc);
      var x1 = r * ct;
      var z0 = r * st;
      var y1 = -z0 * si;
      var z1 = z0 * ci;
      return [x1 * ca + z1 * sa, y1, -x1 * sa + z1 * ca];
    }

    for (var s = 0; s < sectorDefs.length; s++) {
      var def = sectorDefs[s];
      for (var bIdx = 0; bIdx < beamsPerSector; bIdx++) {
        var t0 = ((bIdx + 0.15) / beamsPerSector) * TWO_PI;
        var t1 = t0 + (TWO_PI / beamsPerSector) * 0.72;
        var p0 = evalPos(def.rBase - 0.08, def.incRad, def.ascRad, t0);
        // Alternate chordal collector-to-collector relay links and inner collector concentrator links
        var p1 = (bIdx % 2 === 0)
          ? evalPos(def.rBase - 0.08, def.incRad, def.ascRad, t1)
          : evalPos(1.88, def.incRad * 0.65, def.ascRad, t0 + 0.35);

        // Compute ribbon side vector perpendicular to beam direction and radial vector
        var dx = p1[0] - p0[0], dy = p1[1] - p0[1], dz = p1[2] - p0[2];
        var mx = (p0[0] + p1[0]) * 0.5, my = (p0[1] + p1[1]) * 0.5, mz = (p0[2] + p1[2]) * 0.5;
        var sx = dy * mz - dz * my;
        var sy = dz * mx - dx * mz;
        var sz = dx * my - dy * mx;
        var slen = Math.hypot(sx, sy, sz) || 1.0;
        var halfW = 0.011;
        sx = (sx / slen) * halfW;
        sy = (sy / slen) * halfW;
        sz = (sz / slen) * halfW;

        var phaseOff = (s * 0.13 + bIdx * 0.17) % 1.0;
        var base = vCursor;

        verts.push(p0[0] - sx, p0[1] - sy, p0[2] - sz, 0.0, -1.0, def.id, phaseOff, def.angularSpeedRadS);
        verts.push(p0[0] + sx, p0[1] + sy, p0[2] + sz, 0.0,  1.0, def.id, phaseOff, def.angularSpeedRadS);
        verts.push(p1[0] - sx, p1[1] - sy, p1[2] - sz, 1.0, -1.0, def.id, phaseOff, def.angularSpeedRadS);
        verts.push(p1[0] + sx, p1[1] + sy, p1[2] + sz, 1.0,  1.0, def.id, phaseOff, def.angularSpeedRadS);
        vCursor += 4;

        indices.push(base, base + 2, base + 1, base + 1, base + 2, base + 3);
      }
    }

    var vertices = new Float32Array(verts);
    var idxArr = new Uint16Array(indices);
    return {
      name: 'dyson_power_beams',
      vertices: vertices,
      indices: idxArr,
      vertexCount: vertices.length / BEAM_VERTEX_FLOATS,
      indexCount: idxArr.length,
      triangleCount: idxArr.length / 3,
      strideBytes: BEAM_VERTEX_BYTES,
    };
  }

  return {
    COLLECTOR_VERTEX_FLOATS: COLLECTOR_VERTEX_FLOATS,
    COLLECTOR_VERTEX_BYTES: COLLECTOR_VERTEX_BYTES,
    BAND_VERTEX_FLOATS: BAND_VERTEX_FLOATS,
    BAND_VERTEX_BYTES: BAND_VERTEX_BYTES,
    BEAM_VERTEX_FLOATS: BEAM_VERTEX_FLOATS,
    BEAM_VERTEX_BYTES: BEAM_VERTEX_BYTES,
    buildCollectorLod0Mesh: buildCollectorLod0Mesh,
    buildCollectorLod1Mesh: buildCollectorLod1Mesh,
    buildFarLod2BandShellMesh: buildFarLod2BandShellMesh,
    buildPowerBeamMesh: buildPowerBeamMesh,
  };
});
