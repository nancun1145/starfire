/**
 * Starfire 04 H2B: Full WebGL2 glTF 2.0 Real-PBR GLB Loader
 *
 * Key contrast vs H1 legacy js/glb_loader.js:
 *   - Reads REAL POSITION (0), NORMAL (1), TANGENT (2), TEXCOORD_0 (3), COLOR_0 (4).
 *   - Parses node hierarchy transforms & assigns explicit per-primitive partId / names.
 *   - Samples REAL embedded or external PBR textures with strict colorspace decode:
 *       * baseColorTexture         -> gl.SRGB8_ALPHA8 (sRGB -> linear on sample)
 *       * emissiveTexture          -> gl.SRGB8_ALPHA8 (sRGB -> linear on sample)
 *       * metallicRoughnessTexture -> gl.RGBA8        (linear: G = roughness, B = metallic)
 *       * normalTexture            -> gl.RGBA8        (linear tangent-space normal)
 *   - Preserves COLOR_0.a & TEXCOORD_0.y attributes so H1 Legacy Read Mode can run side-by-side!
 */

(function () {
  'use strict';

  const COMP_SIZES = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
  const TYPE_COUNTS = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };

  function mat4Identity() {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  function mat4Mul(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        o[c * 4 + r] =
          a[0 * 4 + r] * b[c * 4 + 0] +
          a[1 * 4 + r] * b[c * 4 + 1] +
          a[2 * 4 + r] * b[c * 4 + 2] +
          a[3 * 4 + r] * b[c * 4 + 3];
      }
    }
    return o;
  }

  function mat4FromTRS(t, q, s) {
    const [tx, ty, tz] = t || [0, 0, 0];
    const [qx, qy, qz, qw] = q || [0, 0, 0, 1];
    const [sx, sy, sz] = s || [1, 1, 1];
    const x2 = qx + qx, y2 = qy + qy, z2 = qz + qz;
    const xx = qx * x2, xy = qx * y2, xz = qx * z2;
    const yy = qy * y2, yz = qy * z2, zz = qz * z2;
    const wx = qw * x2, wy = qw * y2, wz = qw * z2;
    const m = new Float32Array(16);
    m[0] = (1 - (yy + zz)) * sx;
    m[1] = (xy + wz) * sx;
    m[2] = (xz - wy) * sx;
    m[3] = 0;
    m[4] = (xy - wz) * sy;
    m[5] = (1 - (xx + zz)) * sy;
    m[6] = (yz + wx) * sy;
    m[7] = 0;
    m[8] = (xz + wy) * sz;
    m[9] = (yz - wx) * sz;
    m[10] = (1 - (xx + yy)) * sz;
    m[11] = 0;
    m[12] = tx;
    m[13] = ty;
    m[14] = tz;
    m[15] = 1;
    return m;
  }

  function readAccessorAsFloat32(json, binBuf, accIndex, targetComps, defaultFill) {
    const acc = json.accessors[accIndex];
    const bv = json.bufferViews[acc.bufferView];
    const srcComps = TYPE_COUNTS[acc.type];
    const compSize = COMP_SIZES[acc.componentType];
    const stride = bv.byteStride || srcComps * compSize;
    const baseOff = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    const dv = new DataView(binBuf.buffer, binBuf.byteOffset, binBuf.byteLength);
    const out = new Float32Array(acc.count * targetComps);
    const norm = !!acc.normalized;

    for (let i = 0; i < acc.count; i++) {
      const rowOff = baseOff + i * stride;
      for (let c = 0; c < targetComps; c++) {
        if (c < srcComps) {
          const o = rowOff + c * compSize;
          let v = 0;
          if (acc.componentType === 5126) v = dv.getFloat32(o, true);
          else if (acc.componentType === 5121) {
            v = dv.getUint8(o);
            if (norm) v /= 255.0;
          } else if (acc.componentType === 5123) {
            v = dv.getUint16(o, true);
            if (norm) v /= 65535.0;
          } else if (acc.componentType === 5120) {
            v = dv.getInt8(o);
            if (norm) v = Math.max(-1.0, v / 127.0);
          } else if (acc.componentType === 5122) {
            v = dv.getInt16(o, true);
            if (norm) v = Math.max(-1.0, v / 32767.0);
          }
          out[i * targetComps + c] = v;
        } else {
          out[i * targetComps + c] = defaultFill[c];
        }
      }
    }
    return { data: out, count: acc.count };
  }

  function readIndices(json, binBuf, accIndex) {
    const acc = json.accessors[accIndex];
    const bv = json.bufferViews[acc.bufferView];
    const baseOff = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    const dv = new DataView(binBuf.buffer, binBuf.byteOffset, binBuf.byteLength);
    if (acc.componentType === 5125) {
      const out = new Uint32Array(acc.count);
      for (let i = 0; i < acc.count; i++) out[i] = dv.getUint32(baseOff + i * 4, true);
      return { data: out, glType: 5125, count: acc.count };
    } else if (acc.componentType === 5123) {
      const out = new Uint16Array(acc.count);
      for (let i = 0; i < acc.count; i++) out[i] = dv.getUint16(baseOff + i * 2, true);
      return { data: out, glType: 5123, count: acc.count };
    } else {
      const out = new Uint16Array(acc.count);
      for (let i = 0; i < acc.count; i++) out[i] = dv.getUint8(baseOff + i);
      return { data: out, glType: 5123, count: acc.count };
    }
  }

  function createSolidTexture(gl, rgbaBytes, isSrgb) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    const internalFmt = isSrgb ? gl.SRGB8_ALPHA8 : gl.RGBA8;
    gl.texImage2D(gl.TEXTURE_2D, 0, internalFmt, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(rgbaBytes));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    return tex;
  }

  async function decodeImageFromBytes(bytes, mimeType) {
    const blob = new Blob([bytes], { type: mimeType || 'image/png' });
    if (typeof createImageBitmap === 'function') {
      return await createImageBitmap(blob, { colorSpaceConversion: 'none' });
    }
    const url = URL.createObjectURL(blob);
    try {
      const img = new Image();
      img.decoding = 'async';
      img.src = url;
      await img.decode();
      return img;
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  async function loadImageUrlToTexture(gl, url, isSrgb) {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`Failed to fetch texture ${url}: HTTP ${resp.status}`);
    const blob = await resp.blob();
    const bmp = await createImageBitmap(blob, { colorSpaceConversion: 'none' });
    const tex = uploadBitmapToTexture(gl, bmp, isSrgb);
    const dims = [bmp.width, bmp.height];
    if (bmp.close) bmp.close();
    return { tex, dims };
  }

  function uploadBitmapToTexture(gl, bmp, isSrgb) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    // glTF UV origin (0,0) is top-left of image -> UNPACK_FLIP_Y_WEBGL MUST be false!
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    const internalFmt = isSrgb ? gl.SRGB8_ALPHA8 : gl.RGBA8;
    gl.texImage2D(gl.TEXTURE_2D, 0, internalFmt, gl.RGBA, gl.UNSIGNED_BYTE, bmp);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    return tex;
  }

  function createCheckerboardTexture(gl, size = 512, tiles = 16) {
    const data = new Uint8Array(size * size * 4);
    const tilePx = size / tiles;
    for (let y = 0; y < size; y++) {
      const ty = Math.floor(y / tilePx);
      for (let x = 0; x < size; x++) {
        const tx = Math.floor(x / tilePx);
        const odd = (tx + ty) & 1;
        let r, g, b;
        if (odd) {
          // Vivid UV-indexed color tile (U -> red/cyan gradient, V -> green/gold)
          r = Math.round(40 + (x / size) * 200);
          g = Math.round(215 - (y / size) * 140);
          b = Math.round(230 - (x / size) * 150);
        } else {
          r = 28;
          g = 32;
          b = 42;
        }
        // Thin grid lines & U/V seam marker
        const lx = x % tilePx;
        const ly = y % tilePx;
        if (lx < 1.5 || ly < 1.5) {
          r = 248; g = 246; b = 235;
        }
        const i = (y * size + x) * 4;
        data[i] = r; data[i + 1] = g; data[i + 2] = b; data[i + 3] = 255;
      }
    }
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.SRGB8_ALPHA8, size, size, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    return tex;
  }

  function createDefaults(gl) {
    return {
      whiteSrgb: createSolidTexture(gl, [255, 255, 255, 255], true),
      blackSrgb: createSolidTexture(gl, [0, 0, 0, 255], true),
      mrDefaultLin: createSolidTexture(gl, [255, 255, 255, 255], false), // R=1, G=1 (roughness), B=1 (metallic)
      flatNormalLin: createSolidTexture(gl, [128, 128, 255, 255], false), // (0, 0, +1) tangent normal
      checkerboardSrgb: createCheckerboardTexture(gl, 512, 16),
    };
  }

  async function loadGlbPbr(gl, url, defaults, overrideTextures = null) {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`Failed to fetch GLB ${url}: HTTP ${resp.status}`);
    const arrayBuf = await resp.arrayBuffer();
    const dv = new DataView(arrayBuf);
    const magic = dv.getUint32(0, true);
    if (magic !== 0x46546C67) throw new Error(`Invalid GLB magic in ${url}`);

    const jsonLen = dv.getUint32(12, true);
    const jsonBytes = new Uint8Array(arrayBuf, 20, jsonLen);
    const json = JSON.parse(new TextDecoder('utf-8').decode(jsonBytes));

    const binOff = 20 + jsonLen;
    let binBuf = new Uint8Array(0);
    if (binOff + 8 <= arrayBuf.byteLength) {
      const binLen = dv.getUint32(binOff, true);
      binBuf = new Uint8Array(arrayBuf, binOff + 8, binLen);
    }

    // Decode all glTF images once, remembering their decoded bitmaps so we can upload
    // each texture with exact colorspace (SRGB8_ALPHA8 for baseColor/emissive, RGBA8 linear for MR/normal)
    const rawImages = [];
    const baseDir = url.substring(0, url.lastIndexOf('/') + 1);
    for (let i = 0; i < (json.images || []).length; i++) {
      const imgDef = json.images[i];
      if (imgDef.bufferView !== undefined) {
        const bv = json.bufferViews[imgDef.bufferView];
        const slice = new Uint8Array(binBuf.buffer, binBuf.byteOffset + (bv.byteOffset || 0), bv.byteLength);
        const bmp = await decodeImageFromBytes(slice, imgDef.mimeType || 'image/png');
        rawImages.push({ bmp, width: bmp.width, height: bmp.height, name: imgDef.name || `img_${i}` });
      } else if (imgDef.uri) {
        const imgUrl = imgDef.uri.startsWith('data:') || imgDef.uri.startsWith('http') ? imgDef.uri : (baseDir + imgDef.uri);
        const r = await fetch(imgUrl);
        const blob = await r.blob();
        const bmp = await createImageBitmap(blob, { colorSpaceConversion: 'none' });
        rawImages.push({ bmp, width: bmp.width, height: bmp.height, name: imgDef.name || imgDef.uri });
      } else {
        rawImages.push(null);
      }
    }

    const uploadedTexCache = new Map();
    function getGlTex(texIdx, isSrgb) {
      if (texIdx === undefined || texIdx === null) return null;
      const key = `${texIdx}_${isSrgb ? 'srgb' : 'lin'}`;
      if (uploadedTexCache.has(key)) return uploadedTexCache.get(key);
      const texDef = (json.textures || [])[texIdx];
      if (!texDef || texDef.source === undefined) return null;
      const imgObj = rawImages[texDef.source];
      if (!imgObj || !imgObj.bmp) return null;
      const glTex = uploadBitmapToTexture(gl, imgObj.bmp, isSrgb);
      const entry = { tex: glTex, width: imgObj.width, height: imgObj.height, colorspace: isSrgb ? 'SRGB8_ALPHA8' : 'RGBA8_LINEAR', name: imgObj.name };
      uploadedTexCache.set(key, entry);
      return entry;
    }

    // Optional external texture overrides (for Phase-2 Group R: exact P mesh + swapped PBR maps)
    const extOv = {};
    const extOvByMat = {};
    const uploadedOvTextures = [];
    async function loadOvGroup(ovObj) {
      const res = {};
      if (ovObj.baseColor) { res.baseColor = await loadImageUrlToTexture(gl, ovObj.baseColor, true); uploadedOvTextures.push(res.baseColor.tex); }
      if (ovObj.emissive) { res.emissive = await loadImageUrlToTexture(gl, ovObj.emissive, true); uploadedOvTextures.push(res.emissive.tex); }
      if (ovObj.metallicRoughness) { res.metallicRoughness = await loadImageUrlToTexture(gl, ovObj.metallicRoughness, false); uploadedOvTextures.push(res.metallicRoughness.tex); }
      if (ovObj.normal) { res.normal = await loadImageUrlToTexture(gl, ovObj.normal, false); uploadedOvTextures.push(res.normal.tex); }
      return res;
    }
    if (overrideTextures) {
      if (overrideTextures.byMaterial) {
        for (const [mName, ovDef] of Object.entries(overrideTextures.byMaterial)) {
          extOvByMat[mName] = await loadOvGroup(ovDef);
        }
      } else {
        Object.assign(extOv, await loadOvGroup(overrideTextures));
      }
    }

    // Build material table
    const materials = (json.materials || [{}]).map((m, mi) => {
      const mName = m.name || `mat_${mi}`;
      const mOv = extOvByMat[mName] || extOv;
      const pbr = m.pbrMetallicRoughness || {};
      const bcTex = mOv.baseColor ? { tex: mOv.baseColor.tex, width: mOv.baseColor.dims[0], height: mOv.baseColor.dims[1], colorspace: 'SRGB8_ALPHA8' } : getGlTex(pbr.baseColorTexture?.index, true);
      const mrTex = mOv.metallicRoughness ? { tex: mOv.metallicRoughness.tex, width: mOv.metallicRoughness.dims[0], height: mOv.metallicRoughness.dims[1], colorspace: 'RGBA8_LINEAR' } : getGlTex(pbr.metallicRoughnessTexture?.index, false);
      const nrmTex = mOv.normal ? { tex: mOv.normal.tex, width: mOv.normal.dims[0], height: mOv.normal.dims[1], colorspace: 'RGBA8_LINEAR' } : getGlTex(m.normalTexture?.index, false);
      const emTex = mOv.emissive ? { tex: mOv.emissive.tex, width: mOv.emissive.dims[0], height: mOv.emissive.dims[1], colorspace: 'SRGB8_ALPHA8' } : getGlTex(m.emissiveTexture?.index, true);

      return {
        name: mName,
        baseColorFactor: pbr.baseColorFactor || [1, 1, 1, 1],
        metallicFactor: pbr.metallicFactor !== undefined ? pbr.metallicFactor : 1.0,
        roughnessFactor: pbr.roughnessFactor !== undefined ? pbr.roughnessFactor : 1.0,
        normalScale: m.normalTexture?.scale !== undefined ? m.normalTexture.scale : 1.0,
        emissiveFactor: m.emissiveFactor || [0, 0, 0],
        doubleSided: !!m.doubleSided,
        hasBaseColorTex: !!bcTex,
        hasMRTex: !!mrTex,
        hasNormalTex: !!nrmTex,
        hasEmissiveTex: !!emTex,
        baseColorTex: bcTex ? bcTex.tex : defaults.whiteSrgb,
        mrTex: mrTex ? mrTex.tex : defaults.mrDefaultLin,
        normalTex: nrmTex ? nrmTex.tex : defaults.flatNormalLin,
        emissiveTex: emTex ? emTex.tex : defaults.blackSrgb,
        textureMeta: {
          baseColor: bcTex ? `${bcTex.width}x${bcTex.height} ${bcTex.colorspace}` : 'none',
          metallicRoughness: mrTex ? `${mrTex.width}x${mrTex.height} ${mrTex.colorspace}` : 'none',
          normal: nrmTex ? `${nrmTex.width}x${nrmTex.height} ${nrmTex.colorspace}` : 'none',
          emissive: emTex ? `${emTex.width}x${emTex.height} ${emTex.colorspace}` : 'none',
        },
      };
    });

    // Release temporary bitmaps
    for (const img of rawImages) {
      if (img && img.bmp && img.bmp.close) img.bmp.close();
    }

    // Compute world matrices for node hierarchy
    const nodes = json.nodes || [];
    const worldMats = new Array(nodes.length);
    const parentOf = new Array(nodes.length).fill(-1);
    for (let i = 0; i < nodes.length; i++) {
      for (const ch of nodes[i].children || []) parentOf[ch] = i;
    }
    function evalNodeMat(ni) {
      if (worldMats[ni]) return worldMats[ni];
      const n = nodes[ni];
      const local = n.matrix ? new Float32Array(n.matrix) : mat4FromTRS(n.translation, n.rotation, n.scale);
      worldMats[ni] = parentOf[ni] >= 0 ? mat4Mul(evalNodeMat(parentOf[ni]), local) : local;
      return worldMats[ni];
    }
    for (let i = 0; i < nodes.length; i++) evalNodeMat(i);

    const drawItems = [];
    let totalTris = 0;
    let totalVerts = 0;
    const partNames = [];

    function pushMeshPrimitives(meshIdx, nodeMat, nodeName) {
      const mesh = json.meshes[meshIdx];
      (mesh.primitives || []).forEach((prim, pi) => {
        const attrs = prim.attributes || {};
        if (attrs.POSITION === undefined) return;
        const pos = readAccessorAsFloat32(json, binBuf, attrs.POSITION, 3, [0, 0, 0]);
        const nVerts = pos.count;
        const nrm = attrs.NORMAL !== undefined
          ? readAccessorAsFloat32(json, binBuf, attrs.NORMAL, 3, [0, 0, 1])
          : { data: new Float32Array(nVerts * 3) };
        const hasTangent = attrs.TANGENT !== undefined;
        const tan = hasTangent
          ? readAccessorAsFloat32(json, binBuf, attrs.TANGENT, 4, [1, 0, 0, 1])
          : { data: new Float32Array(nVerts * 4) };
        if (!hasTangent) {
          for (let i = 0; i < nVerts; i++) { tan.data[i * 4] = 1; tan.data[i * 4 + 3] = 1; }
        }
        const hasUv0 = attrs.TEXCOORD_0 !== undefined;
        const uv0 = hasUv0
          ? readAccessorAsFloat32(json, binBuf, attrs.TEXCOORD_0, 2, [0, 0])
          : { data: new Float32Array(nVerts * 2) };
        const hasColor0 = attrs.COLOR_0 !== undefined;
        const col0 = hasColor0
          ? readAccessorAsFloat32(json, binBuf, attrs.COLOR_0, 4, [1, 1, 1, 1])
          : { data: new Float32Array(nVerts * 4).fill(1.0) };

        const vao = gl.createVertexArray();
        gl.bindVertexArray(vao);

        function bindAttr(loc, arr, comps) {
          const buf = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buf);
          gl.bufferData(gl.ARRAY_BUFFER, arr, gl.STATIC_DRAW);
          gl.enableVertexAttribArray(loc);
          gl.vertexAttribPointer(loc, comps, gl.FLOAT, false, 0, 0);
          return buf;
        }
        const bufs = [
          bindAttr(0, pos.data, 3),
          bindAttr(1, nrm.data, 3),
          bindAttr(2, tan.data, 4),
          bindAttr(3, uv0.data, 2),
          bindAttr(4, col0.data, 4),
        ];

        let idxBuf = null, idxCount = 0, idxType = 0;
        if (prim.indices !== undefined) {
          const idx = readIndices(json, binBuf, prim.indices);
          idxBuf = gl.createBuffer();
          gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuf);
          gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx.data, gl.STATIC_DRAW);
          idxCount = idx.count;
          idxType = idx.glType;
          totalTris += Math.floor(idxCount / 3);
        } else {
          idxCount = nVerts;
          totalTris += Math.floor(nVerts / 3);
        }
        totalVerts += nVerts;
        gl.bindVertexArray(null);

        const mat = materials[prim.material !== undefined ? prim.material : 0] || materials[0];
        const partId = meshIdx * 100 + pi;
        const pName = `${nodeName || mesh.name || 'mesh_' + meshIdx}#${pi}`;
        partNames.push(pName);

        drawItems.push({
          vao,
          bufs,
          idxBuf,
          indexed: prim.indices !== undefined,
          count: idxCount,
          idxType,
          nodeMatrix: nodeMat,
          material: mat,
          hasTangent,
          hasUv0,
          hasColor0,
          partId,
          partName: pName,
        });
      });
    }

    if (nodes.length > 0) {
      for (let i = 0; i < nodes.length; i++) {
        if (nodes[i].mesh !== undefined) {
          pushMeshPrimitives(nodes[i].mesh, worldMats[i], nodes[i].name || `node_${i}`);
        }
      }
    } else if (json.meshes) {
      for (let m = 0; m < json.meshes.length; m++) {
        pushMeshPrimitives(m, mat4Identity(), json.meshes[m].name || `mesh_${m}`);
      }
    }

    return {
      url,
      bytes: arrayBuf.byteLength,
      extras: json.asset?.extras || {},
      drawItems,
      materials,
      diagnostics: {
        bytes: arrayBuf.byteLength,
        triangles: totalTris,
        vertices: totalVerts,
        parts: partNames,
        hasTangent: drawItems.some(d => d.hasTangent),
        hasUv0: drawItems.some(d => d.hasUv0),
        hasColor0: drawItems.some(d => d.hasColor0),
        materials: materials.map(m => ({
          name: m.name,
          hasBaseColorTex: m.hasBaseColorTex,
          hasMRTex: m.hasMRTex,
          hasNormalTex: m.hasNormalTex,
          hasEmissiveTex: m.hasEmissiveTex,
          textureMeta: m.textureMeta,
        })),
      },
      dispose() {
        for (const item of drawItems) {
          gl.deleteVertexArray(item.vao);
          for (const b of item.bufs) gl.deleteBuffer(b);
          if (item.idxBuf) gl.deleteBuffer(item.idxBuf);
        }
        for (const entry of uploadedTexCache.values()) gl.deleteTexture(entry.tex);
        for (const t of uploadedOvTextures) gl.deleteTexture(t);
      },
    };
  }

  window.H2BGlbPbrLoader = {
    createDefaults,
    loadGlbPbr,
    mat4Identity,
    mat4Mul,
    mat4FromTRS,
  };
})();
