/*
 * Module 2 — Independent RGBA PIXI.SimpleMesh 2D Cloth/Sail Deform Engine
 * Isolated experiment on branch exp/tech-frontier-lab (strictly read-only Style E assets).
 *
 * Exposes window.TechLabM2:
 *   - mount(target, options) -> Promise<M2Controller>
 *   - Convenience singleton forwarding methods (bound to the latest mounted instance):
 *     setWind(0..1), setMeshDeform(bool), setWireframe(bool), setTime(t),
 *     setPlaying(bool), renderOnce(), getStats(), destroy()
 */
(function (global) {
  'use strict';

  const SCENE_W = 1344;
  const SCENE_H = 756;

  // Read-only prop geometry from assets/scenes_e/bronze_land_cinema_exp/props/props_meta.json
  const SHIP_META = {
    width: 413,
    height: 507,
    sceneRect: [834, 155, 413, 507],
    pivotLocalPx: [243.18, 445.0],
    pivotScenePx: [1077.18, 600.0],
    // Exact 4x8 quad mesh (5x9 = 45 vertices, 64 triangles)
    cols: 4,
    rows: 8,
    // Columns aligned to ship landmarks:
    //   i=0: left edge/sternpost, i=1: left sail belly, i=2: central mast (x=173.5),
    //   i=3: right yardarm tip (x=305.6), i=4: right edge/bowpost
    uCols: [0.00, 0.22, 0.42, 0.74, 1.00],
    // Rows aligned strictly above/below hull boundary:
    //   j=0..3 (y=0..155): masthead, upper stays, furled sail folds, sail hem
    //   j=4    (y=231):    lower shrouds (above sternpost top y=238; col 0 & 4 locked 0.0)
    //   j=5..8 (y=297..507): solid wooden hull (strictly weight = 0.00)
    vRows: [0.000, 0.145, 0.225, 0.305, 0.455, 0.585, 0.725, 0.875, 1.000],
    // Strict Rigid-vs-Cloth Weight Matrix [row][col]
    // 0.00 = rigid wooden hull (only solid-body bob + roll), 1.00 = peak cloth/sail billowing
    weightGrid: [
      [0.72, 0.86, 0.78, 0.88, 0.55], // j=0 (y=0.0)   masthead top
      [0.88, 0.96, 0.86, 0.96, 0.68], // j=1 (y=73.5)  upper stays / yardarm upper
      [0.95, 1.00, 0.94, 1.00, 0.74], // j=2 (y=114.1) furled canvas sail peak folds
      [0.64, 0.82, 0.68, 0.84, 0.42], // j=3 (y=154.6) sail hem / upper rigging
      [0.00, 0.22, 0.18, 0.26, 0.00], // j=4 (y=230.7) mid rigging (stern & bow corners locked 0.0)
      [0.00, 0.00, 0.00, 0.00, 0.00], // j=5 (y=296.6) RIGID HULL gunwale
      [0.00, 0.00, 0.00, 0.00, 0.00], // j=6 (y=367.6) RIGID HULL mid-deck
      [0.00, 0.00, 0.00, 0.00, 0.00], // j=7 (y=443.6) RIGID HULL lower / keel pivot
      [0.00, 0.00, 0.00, 0.00, 0.00]  // j=8 (y=507.0) RIGID HULL keel bottom
    ],
    hullBoundaryRow: 5,
    mastheadLocalPx: [173.5, 34.0]
  };

  const DOCK_META = {
    sceneRect: [810, 520, 200, 160]
  };

  function loadImageTexture(url) {
    return new Promise(function (resolve, reject) {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = function () {
        const tex = PIXI.Texture.from(img);
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
        resolve(tex);
      };
      img.onerror = function (err) {
        reject(new Error('Failed to load texture: ' + url));
      };
      img.src = url;
    });
  }

  // Procedural Bronze-Age woven silk masthead pennant texture (crimson-ochre + gold meander + swallowtail)
  function createPennantTexture() {
    const W = 192;
    const H = 56;
    const canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d');

    ctx.clearRect(0, 0, W, H);

    // Swallowtail tapered silhouette
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(4, 5);
    ctx.quadraticCurveTo(W * 0.45, 7, W - 4, 11);
    ctx.lineTo(W - 34, H * 0.5);
    ctx.lineTo(W - 4, H - 11);
    ctx.quadraticCurveTo(W * 0.45, H - 7, 4, H - 5);
    ctx.closePath();
    ctx.clip();

    // Rich crimson-terracotta Aegean linen gradient
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0.0, '#7B1E19');
    grad.addColorStop(0.32, '#B63326');
    grad.addColorStop(0.70, '#99271F');
    grad.addColorStop(1.0, '#6B1813');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // Subtle vertical cloth shading bands
    for (let x = 0; x < W; x += 14) {
      const shade = ctx.createLinearGradient(x, 0, x + 14, 0);
      shade.addColorStop(0, 'rgba(255,220,165,0.08)');
      shade.addColorStop(0.5, 'rgba(25,8,6,0.14)');
      shade.addColorStop(1, 'rgba(255,220,165,0.06)');
      ctx.fillStyle = shade;
      ctx.fillRect(x, 0, 14, H);
    }

    // Woven gold ochre trim stripes along top & bottom hems
    ctx.fillStyle = '#E5B454';
    ctx.fillRect(4, 9, W - 10, 3.2);
    ctx.fillRect(4, H - 12.2, W - 10, 3.2);

    ctx.fillStyle = '#53140E';
    ctx.fillRect(4, 12.5, W - 10, 1.5);
    ctx.fillRect(4, H - 14.0, W - 10, 1.5);

    // Bronze-Age spiral/sun emblem near hoist
    ctx.strokeStyle = '#F0C76B';
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    ctx.arc(36, H * 0.5, 9.5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(36, H * 0.5, 4.2, 0, Math.PI * 2);
    ctx.fillStyle = '#F5D687';
    ctx.fill();
    for (let k = 0; k < 8; k++) {
      const a = (k / 8) * Math.PI * 2;
      ctx.beginPath();
      ctx.moveTo(36 + Math.cos(a) * 10.5, H * 0.5 + Math.sin(a) * 10.5);
      ctx.lineTo(36 + Math.cos(a) * 14.2, H * 0.5 + Math.sin(a) * 14.2);
      ctx.stroke();
    }

    // Geometric Bronze-Age chevron stripes down the fly
    ctx.strokeStyle = 'rgba(240, 199, 107, 0.72)';
    ctx.lineWidth = 1.8;
    for (let cx = 64; cx < W - 40; cx += 18) {
      ctx.beginPath();
      ctx.moveTo(cx, 17);
      ctx.lineTo(cx + 8, H * 0.5);
      ctx.lineTo(cx, H - 17);
      ctx.stroke();
    }

    // Linen fabric weave micro-grain
    ctx.fillStyle = 'rgba(255, 240, 210, 0.06)';
    for (let y = 0; y < H; y += 3) {
      ctx.fillRect(0, y, W, 1);
    }

    // Dark leather halyard lashing sleeve at hoist (x=0..10)
    ctx.fillStyle = '#4A2C1A';
    ctx.fillRect(0, 0, 9, H);
    ctx.fillStyle = '#8C5B35';
    for (let ly = 8; ly < H - 6; ly += 10) {
      ctx.fillRect(1, ly, 7, 3);
    }

    ctx.restore();

    // Soft dark outline along swallowtail silhouette
    ctx.strokeStyle = 'rgba(32, 12, 8, 0.85)';
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(4, 5);
    ctx.quadraticCurveTo(W * 0.45, 7, W - 4, 11);
    ctx.lineTo(W - 34, H * 0.5);
    ctx.lineTo(W - 4, H - 11);
    ctx.quadraticCurveTo(W * 0.45, H - 7, 4, H - 5);
    ctx.closePath();
    ctx.stroke();

    const tex = PIXI.Texture.from(canvas);
    tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    return tex;
  }

  // Color ramp from weight 0.0 (cobalt blue rigid) -> 0.5 (golden amber) -> 1.0 (flame crimson cloth)
  function weightToHex(w) {
    const t = Math.max(0, Math.min(1, w));
    let r, g, b;
    if (t <= 0.001) {
      // Crisp rigid hull cobalt blue
      return 0x2E9BFF;
    } else if (t < 0.55) {
      const k = t / 0.55;
      r = Math.round(46 + (255 - 46) * k);
      g = Math.round(155 + (182 - 155) * k);
      b = Math.round(255 + (32 - 255) * k);
    } else {
      const k = (t - 0.55) / 0.45;
      r = 255;
      g = Math.round(182 + (46 - 182) * k);
      b = Math.round(32 + (42 - 32) * k);
    }
    return (r << 16) | (g << 8) | b;
  }

  // Reusable Ship + Pennant SimpleMesh Rig Builder (usable by both Module 2 and Module 3)
  function createShipMeshRig(shipTexture, pennantTexture) {
    const cols = SHIP_META.cols;
    const rows = SHIP_META.rows;
    const numColsV = cols + 1; // 5
    const numRowsV = rows + 1; // 9
    const numVerts = numColsV * numRowsV; // 45
    const numTris = cols * rows * 2; // 64

    const pivotX = SHIP_META.pivotLocalPx[0];
    const pivotY = SHIP_META.pivotLocalPx[1];
    const shipW = SHIP_META.width;
    const shipH = SHIP_META.height;

    const restVerts = new Float32Array(numVerts * 2);
    const curVerts = new Float32Array(numVerts * 2);
    const uvs = new Float32Array(numVerts * 2);
    const weights = new Float32Array(numVerts);

    let rigidVertices = 0;
    let clothVertices = 0;

    for (let j = 0; j < numRowsV; j++) {
      const v = SHIP_META.vRows[j];
      for (let i = 0; i < numColsV; i++) {
        const u = SHIP_META.uCols[i];
        const idx = j * numColsV + i;
        const lx = u * shipW - pivotX;
        const ly = v * shipH - pivotY;
        restVerts[idx * 2] = lx;
        restVerts[idx * 2 + 1] = ly;
        curVerts[idx * 2] = lx;
        curVerts[idx * 2 + 1] = ly;
        uvs[idx * 2] = u;
        uvs[idx * 2 + 1] = v;

        const w = SHIP_META.weightGrid[j][i];
        weights[idx] = w;
        if (w <= 0.0) rigidVertices++;
        else clothVertices++;
      }
    }

    const indices = new Uint16Array(numTris * 3);
    let ptr = 0;
    for (let j = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++) {
        const i00 = j * numColsV + i;
        const i10 = i00 + 1;
        const i01 = i00 + numColsV;
        const i11 = i01 + 1;
        indices[ptr++] = i00;
        indices[ptr++] = i10;
        indices[ptr++] = i11;
        indices[ptr++] = i00;
        indices[ptr++] = i11;
        indices[ptr++] = i01;
      }
    }

    const shipMesh = new PIXI.SimpleMesh(
      shipTexture,
      curVerts,
      uvs,
      indices,
      PIXI.DRAW_MODES.TRIANGLES
    );
    shipMesh.autoUpdate = true;

    // Companion masthead silk pennant SimpleMesh (8x2 quads = 9x3 = 27 verts, 32 tris)
    // Stays 100% inside ship sceneRect [834, 155, 413, 507]!
    const pCols = 8;
    const pRows = 2;
    const pNumColsV = pCols + 1; // 9
    const pNumRowsV = pRows + 1; // 3
    const pVertsCount = pNumColsV * pNumRowsV; // 27
    const pTrisCount = pCols * pRows * 2; // 32
    const pLen = 118;
    const pH = 30;

    const pCurVerts = new Float32Array(pVertsCount * 2);
    const pUvs = new Float32Array(pVertsCount * 2);
    const pWeights = new Float32Array(pVertsCount);
    const pIndices = new Uint16Array(pTrisCount * 3);

    for (let j = 0; j < pNumRowsV; j++) {
      const v = j / pRows;
      for (let i = 0; i < pNumColsV; i++) {
        const u = i / pCols;
        const idx = j * pNumColsV + i;
        pUvs[idx * 2] = u;
        pUvs[idx * 2 + 1] = v;
        pWeights[idx] = Math.pow(u, 1.12);
      }
    }
    let pPtr = 0;
    for (let j = 0; j < pRows; j++) {
      for (let i = 0; i < pCols; i++) {
        const i00 = j * pNumColsV + i;
        const i10 = i00 + 1;
        const i01 = i00 + pNumColsV;
        const i11 = i01 + 1;
        pIndices[pPtr++] = i00;
        pIndices[pPtr++] = i10;
        pIndices[pPtr++] = i11;
        pIndices[pPtr++] = i00;
        pIndices[pPtr++] = i11;
        pIndices[pPtr++] = i01;
      }
    }

    const pennantMesh = new PIXI.SimpleMesh(
      pennantTexture,
      pCurVerts,
      pUvs,
      pIndices,
      PIXI.DRAW_MODES.TRIANGLES
    );
    pennantMesh.autoUpdate = true;

    const container = new PIXI.Container();
    container.position.set(SHIP_META.pivotScenePx[0], SHIP_META.pivotScenePx[1]);
    // Pennant sits neatly at masthead behind/beside mast finial
    container.addChild(pennantMesh);
    container.addChild(shipMesh);

    const mastAnchorRestX = SHIP_META.mastheadLocalPx[0] - pivotX;
    const mastAnchorRestY = SHIP_META.mastheadLocalPx[1] - pivotY;

    function updatePose(t, windStrength, enableMeshDeform) {
      const wind = Math.max(0, Math.min(1, windStrength));
      let bobPx = 0;
      let rollDeg = 0;
      let maxClothDispPx = 0;

      if (enableMeshDeform) {
        // Separated solid-body buoyancy on wooden hull around keel pivot
        const bobAmp = 1.8 + wind * 1.7; // 1.8px calm -> 3.5px gale
        const rollAmp = 0.45 + wind * 0.65; // 0.45 deg calm -> 1.10 deg gale
        bobPx = Math.sin(t * 1.35 + 0.8) * bobAmp + Math.sin(t * 2.45 + 0.2) * (0.35 * wind);
        rollDeg = Math.sin(t * 1.05 + 0.35) * rollAmp + Math.cos(t * 2.1) * (0.14 * wind);
      }

      container.position.set(SHIP_META.pivotScenePx[0], SHIP_META.pivotScenePx[1] + bobPx);
      container.rotation = (rollDeg * Math.PI) / 180.0;

      // Primary angular velocity tuned so at wind=1.0, deltaT=1.75s spans exactly 3*pi (opposite peak!)
      const omega1 = 3.2 + wind * 2.1878;
      const omega2 = 6.2 + wind * 4.55;
      const omega3 = 10.4 + wind * 6.2;
      const gust = 0.80 + 0.20 * Math.sin(t * 1.2 + 0.4);

      const verts = shipMesh.vertices;
      for (let j = 0; j < numRowsV; j++) {
        const v = SHIP_META.vRows[j];
        for (let i = 0; i < numColsV; i++) {
          const u = SHIP_META.uCols[i];
          const idx = j * numColsV + i;
          const rx = restVerts[idx * 2];
          const ry = restVerts[idx * 2 + 1];
          const w = weights[idx];

          let dx = 0;
          let dy = 0;

          if (enableMeshDeform && w > 0.0 && wind > 0.0001) {
            const ph1 = t * omega1 - u * 6.0 + v * 3.6;
            const ph2 = t * omega2 - u * 11.8 - v * 4.8;
            const ph3 = t * omega3 + u * 15.0 + v * 8.4;

            // Extra billowing canvas puff on row j=2 (furled sail pockets)
            const sailPocketBoost = (j === 2) ? 1.25 : (j === 1 ? 1.08 : 1.0);
            const meanLeanX = wind * wind * 7.2 * w;
            const waveX = (Math.sin(ph1) * 10.4 + Math.sin(ph2) * 4.1 + Math.sin(ph3) * 1.5) * wind * gust * w * sailPocketBoost;
            const waveY = (Math.cos(ph1 * 0.94 + 0.5) * 7.8 + Math.sin(ph2 + 1.0) * 3.1 + Math.cos(ph3) * 1.1) * wind * gust * w * sailPocketBoost;

            dx = meanLeanX + waveX;
            dy = waveY;

            // Keep top masthead safely inside sceneRect top edge (y >= 4px local)
            if (j === 0 && ry + dy < -pivotY + 6.0) {
              dy = (-pivotY + 6.0) - ry;
            }

            const mag = Math.hypot(dx, dy);
            if (mag > maxClothDispPx) maxClothDispPx = mag;
          }

          verts[idx * 2] = rx + dx;
          verts[idx * 2 + 1] = ry + dy;
        }
      }
      shipMesh.geometry.getBuffer('aVertexPosition').update();

      // Compute exact displaced masthead point (interpolated along col i=2 between j=0 and j=1)
      const mastV0 = 0 * numColsV + 2;
      const mastV1 = 1 * numColsV + 2;
      const mastFrac = (SHIP_META.mastheadLocalPx[1] / shipH) / SHIP_META.vRows[1];
      const mastDispX = (verts[mastV0 * 2] - restVerts[mastV0 * 2]) * (1 - mastFrac) +
                        (verts[mastV1 * 2] - restVerts[mastV1 * 2]) * mastFrac;
      const mastDispY = (verts[mastV0 * 2 + 1] - restVerts[mastV0 * 2 + 1]) * (1 - mastFrac) +
                        (verts[mastV1 * 2 + 1] - restVerts[mastV1 * 2 + 1]) * mastFrac;
      const pinX = mastAnchorRestX + mastDispX;
      const pinY = mastAnchorRestY + mastDispY;

      // Update companion masthead silk pennant (always anchored to live masthead, strictly inside sceneRect!)
      const pVerts = pennantMesh.vertices;
      const pScaleX = enableMeshDeform ? (0.64 + 0.36 * wind) : 0.72;
      const minLocalY = -pivotY + 8.0; // guarantees scene y >= 159 even under max roll + bob
      for (let j = 0; j < pNumRowsV; j++) {
        const v = j / pRows;
        for (let i = 0; i < pNumColsV; i++) {
          const u = i / pCols;
          const idx = j * pNumColsV + i;
          const pw = pWeights[idx];

          // Base rest pennant hanging from masthead
          let px = pinX + u * pLen * pScaleX;
          let py = pinY + (v - 0.5) * pH * (1.0 - 0.22 * u);

          if (enableMeshDeform) {
            // Calm gravity droop vs Gale taut whipping cloth waves
            const droopY = (1.0 - wind) * 26.0 * Math.pow(u, 1.35);
            const pPh1 = t * omega1 - u * 7.2 + v * 1.4;
            const pPh2 = t * (omega2 * 1.15) - u * 14.5 - v * 2.3;
            const pPh3 = t * (omega3 * 1.1) - u * 21.0 + v * 3.1;

            const flutterY = (Math.sin(pPh1) * 10.5 + Math.sin(pPh2) * 4.0 + Math.cos(pPh3) * 1.5) * wind * pw;
            const flutterX = (Math.cos(pPh1) * 3.2 - Math.abs(Math.sin(pPh1)) * 4.0) * wind * pw;
            const liftY = -wind * 2.5 * pw;

            px += flutterX;
            py += droopY + liftY + flutterY;
            if (py < minLocalY) py = minLocalY;

            const pMag = Math.hypot(flutterX, flutterY);
            if (pMag > maxClothDispPx) maxClothDispPx = pMag;
          } else {
            py += 16.0 * Math.pow(u, 1.35);
          }

          pVerts[idx * 2] = px;
          pVerts[idx * 2 + 1] = py;
        }
      }
      pennantMesh.geometry.getBuffer('aVertexPosition').update();

      return {
        bobPx: Number(bobPx.toFixed(3)),
        rollDeg: Number(rollDeg.toFixed(3)),
        maxClothDispPx: Number(maxClothDispPx.toFixed(2))
      };
    }

    function drawWireframe(gfx) {
      gfx.clear();
      const verts = shipMesh.vertices;

      // 1. Draw all 64 triangle edges of the 4x8 ship mesh colored by average vertex cloth weight
      for (let tIdx = 0; tIdx < numTris; tIdx++) {
        const a = indices[tIdx * 3];
        const b = indices[tIdx * 3 + 1];
        const c = indices[tIdx * 3 + 2];
        const pairs = [[a, b], [b, c], [c, a]];
        for (let e = 0; e < 3; e++) {
          const i0 = pairs[e][0];
          const i1 = pairs[e][1];
          const isDiag = (e === 2 && (tIdx % 2 === 0)) || (e === 0 && (tIdx % 2 === 1));
          const wAvg = 0.5 * (weights[i0] + weights[i1]);
          const col = weightToHex(wAvg);
          const alpha = isDiag ? 0.42 : 0.90;
          const width = isDiag ? 1.0 : 1.75;
          gfx.lineStyle(width, col, alpha);
          gfx.moveTo(verts[i0 * 2], verts[i0 * 2 + 1]);
          gfx.lineTo(verts[i1 * 2], verts[i1 * 2 + 1]);
        }
      }

      // 2. Highlight rigid-vs-cloth hull boundary row (j=5, y=297) with crisp cyan-white dashed line
      const hbRow = SHIP_META.hullBoundaryRow;
      gfx.lineStyle(2.4, 0x7DF9FF, 0.95);
      for (let i = 0; i < cols; i++) {
        const i0 = hbRow * numColsV + i;
        const i1 = i0 + 1;
        gfx.moveTo(verts[i0 * 2], verts[i0 * 2 + 1]);
        gfx.lineTo(verts[i1 * 2], verts[i1 * 2 + 1]);
      }

      // 3. Draw 45 vertex nodes with dark outline + weight color fill
      for (let idx = 0; idx < numVerts; idx++) {
        const vx = verts[idx * 2];
        const vy = verts[idx * 2 + 1];
        const w = weights[idx];
        const col = weightToHex(w);
        const radius = w <= 0.0 ? 3.5 : (3.5 + w * 1.4);
        gfx.lineStyle(1.4, 0x0B111C, 0.95);
        gfx.beginFill(col, 0.98);
        gfx.drawCircle(vx, vy, radius);
        gfx.endFill();
      }

      // 4. Draw companion masthead pennant 8x2 mesh wireframe
      const pVerts = pennantMesh.vertices;
      for (let tIdx = 0; tIdx < pTrisCount; tIdx++) {
        const a = pIndices[tIdx * 3];
        const b = pIndices[tIdx * 3 + 1];
        const c = pIndices[tIdx * 3 + 2];
        const pairs = [[a, b], [b, c], [c, a]];
        for (let e = 0; e < 3; e++) {
          const i0 = pairs[e][0];
          const i1 = pairs[e][1];
          const wAvg = 0.5 * (pWeights[i0] + pWeights[i1]);
          gfx.lineStyle(1.15, weightToHex(wAvg), 0.72);
          gfx.moveTo(pVerts[i0 * 2], pVerts[i0 * 2 + 1]);
          gfx.lineTo(pVerts[i1 * 2], pVerts[i1 * 2 + 1]);
        }
      }
      for (let idx = 0; idx < pVertsCount; idx++) {
        const w = pWeights[idx];
        gfx.lineStyle(1.0, 0x0B111C, 0.9);
        gfx.beginFill(weightToHex(w), 0.95);
        gfx.drawCircle(pVerts[idx * 2], pVerts[idx * 2 + 1], 2.5);
        gfx.endFill();
      }
    }

    return {
      container,
      shipMesh,
      pennantMesh,
      restVerts,
      weights,
      indices,
      meta: {
        cols,
        rows,
        vertices: numVerts,
        triangles: numTris,
        rigidVertices,
        clothVertices,
        pennantCols: pCols,
        pennantRows: pRows,
        pennantVertices: pVertsCount,
        pennantTriangles: pTrisCount
      },
      updatePose,
      drawWireframe
    };
  }

  // Latest active instance for direct window.TechLabM2.* API calls
  let activeInstance = null;

  async function mount(target, options) {
    const opts = Object.assign({
      assetsBase: '../../assets/scenes_e/bronze_land_cinema_exp',
      wind: 0.5,
      enableMeshDeform: true,
      showWireframe: false,
      autoPlay: false,
      preserveDrawingBuffer: true
    }, options || {});

    const hostEl = typeof target === 'string' ? document.querySelector(target) : target;
    if (!hostEl) throw new Error('TechLabM2.mount: target container not found');

    const app = new PIXI.Application({
      width: SCENE_W,
      height: SCENE_H,
      antialias: true,
      backgroundColor: 0x0d151d,
      resolution: 1,
      autoStart: false,
      preserveDrawingBuffer: !!opts.preserveDrawingBuffer
    });

    hostEl.innerHTML = '';
    hostEl.appendChild(app.view);
    app.view.style.width = '100%';
    app.view.style.height = 'auto';
    app.view.style.display = 'block';

    const baseUrl = opts.assetsBase.replace(/\/$/, '');
    const [baseTex, shipTex, dockTex] = await Promise.all([
      loadImageTexture(baseUrl + '/l3_river_clean/base.webp'),
      loadImageTexture(baseUrl + '/props/prop_l3_ship.webp'),
      loadImageTexture(baseUrl + '/props/prop_l3_dock_occluder.webp')
    ]);
    const pennantTex = createPennantTexture();

    // Layer 0: Clean untouched static river harbor background (1344x756)
    const baseSprite = new PIXI.Sprite(baseTex);
    baseSprite.position.set(0, 0);
    app.stage.addChild(baseSprite);

    // Layer 1: Independent 4x8 SimpleMesh ship + companion silk masthead pennant
    const rig = createShipMeshRig(shipTex, pennantTex);
    app.stage.addChild(rig.container);

    // Layer 2: Wireframe weight overlay (inside ship container so it tracks rigid bob + roll)
    const wireframeGfx = new PIXI.Graphics();
    wireframeGfx.visible = !!opts.showWireframe;
    rig.container.addChild(wireframeGfx);

    // Layer 3: Foreground wooden dock + mooring bollard occluder strictly in front of ship left hull
    const dockSprite = new PIXI.Sprite(dockTex);
    dockSprite.position.set(DOCK_META.sceneRect[0], DOCK_META.sceneRect[1]);
    app.stage.addChild(dockSprite);

    const state = {
      wind: Math.max(0, Math.min(1, opts.wind)),
      enableMeshDeform: !!opts.enableMeshDeform,
      showWireframe: !!opts.showWireframe,
      time: 0.0,
      playing: !!opts.autoPlay,
      rafId: null,
      lastFrameTs: 0,
      lastPose: { bobPx: 0, rollDeg: 0, maxClothDispPx: 0 },
      destroyed: false
    };

    const gl = app.renderer.gl;
    const webglVersion = gl ? gl.getParameter(gl.VERSION) : 'unknown';

    function renderOnce() {
      if (state.destroyed) return;
      state.lastPose = rig.updatePose(state.time, state.wind, state.enableMeshDeform);
      wireframeGfx.visible = state.showWireframe;
      if (state.showWireframe) {
        rig.drawWireframe(wireframeGfx);
      } else {
        wireframeGfx.clear();
      }
      app.renderer.render(app.stage);
    }

    function tickLoop(ts) {
      if (state.destroyed || !state.playing) return;
      if (state.lastFrameTs > 0) {
        const dt = Math.min(0.05, (ts - state.lastFrameTs) * 0.001);
        state.time += dt;
      }
      state.lastFrameTs = ts;
      renderOnce();
      state.rafId = requestAnimationFrame(tickLoop);
    }

    const controller = {
      app: app,
      rig: rig,
      setWind: function (val) {
        state.wind = Math.max(0, Math.min(1, Number(val) || 0));
        renderOnce();
        return controller;
      },
      setMeshDeform: function (enabled) {
        state.enableMeshDeform = !!enabled;
        renderOnce();
        return controller;
      },
      setWireframe: function (visible) {
        state.showWireframe = !!visible;
        renderOnce();
        return controller;
      },
      setTime: function (t) {
        state.playing = false;
        if (state.rafId) {
          cancelAnimationFrame(state.rafId);
          state.rafId = null;
        }
        state.time = Number(t) || 0;
        renderOnce();
        return controller;
      },
      setPlaying: function (playing) {
        state.playing = !!playing;
        if (state.playing && !state.rafId) {
          state.lastFrameTs = 0;
          state.rafId = requestAnimationFrame(tickLoop);
        } else if (!state.playing && state.rafId) {
          cancelAnimationFrame(state.rafId);
          state.rafId = null;
        }
        return controller;
      },
      renderOnce: renderOnce,
      getStats: function () {
        return {
          module: 'M2_SimpleMesh_ClothDeform',
          resolution: [SCENE_W, SCENE_H],
          cols: rig.meta.cols,
          rows: rig.meta.rows,
          vertices: rig.meta.vertices,
          triangles: rig.meta.triangles,
          rigidVertices: rig.meta.rigidVertices,
          clothVertices: rig.meta.clothVertices,
          pennantCols: rig.meta.pennantCols,
          pennantRows: rig.meta.pennantRows,
          pennantVertices: rig.meta.pennantVertices,
          pennantTriangles: rig.meta.pennantTriangles,
          hullBoundaryLocalY: Number((SHIP_META.vRows[SHIP_META.hullBoundaryRow] * SHIP_META.height).toFixed(1)),
          shipSceneRect: SHIP_META.sceneRect.slice(),
          dockSceneRect: DOCK_META.sceneRect.slice(),
          wind: state.wind,
          enableMeshDeform: state.enableMeshDeform,
          showWireframe: state.showWireframe,
          time: Number(state.time.toFixed(4)),
          bobPx: state.lastPose.bobPx,
          rollDeg: state.lastPose.rollDeg,
          maxClothDispPx: state.lastPose.maxClothDispPx,
          webglVersion: webglVersion
        };
      },
      destroy: function () {
        if (state.destroyed) return;
        state.destroyed = true;
        if (state.rafId) cancelAnimationFrame(state.rafId);
        pennantTex.destroy(true);
        app.destroy(true, { children: true, texture: true, baseTexture: true });
        if (activeInstance === controller) activeInstance = null;
      }
    };

    activeInstance = controller;
    renderOnce();
    if (state.playing) {
      state.rafId = requestAnimationFrame(tickLoop);
    }
    return controller;
  }

  function callActive(method, args) {
    if (!activeInstance) {
      throw new Error('TechLabM2: no mounted instance. Call TechLabM2.mount(target, options) first.');
    }
    return activeInstance[method].apply(activeInstance, args);
  }

  global.TechLabM2 = {
    SHIP_META: SHIP_META,
    DOCK_META: DOCK_META,
    createPennantTexture: createPennantTexture,
    createShipMeshRig: createShipMeshRig,
    mount: mount,
    getInstance: function () { return activeInstance; },
    setWind: function (w) { return callActive('setWind', [w]); },
    setMeshDeform: function (b) { return callActive('setMeshDeform', [b]); },
    setWireframe: function (b) { return callActive('setWireframe', [b]); },
    setTime: function (t) { return callActive('setTime', [t]); },
    setPlaying: function (b) { return callActive('setPlaying', [b]); },
    renderOnce: function () { return callActive('renderOnce', []); },
    getStats: function () { return callActive('getStats', []); },
    destroy: function () { return callActive('destroy', []); }
  };
})(window);
