/**
 * Starfire 06 H2 Compare — Upgraded WebGL2 Real-PBR glTF 2.0 Loader
 *
 * Builds directly on 03 H2A's glb_pbr_loader.js with 3 critical upgrades for 06:
 *   1. Traverses gltf.nodes hierarchy (matrix / TRS) so per-primitive nodeMatrix is always applied.
 *   2. Safe constant-attribute fallback when COLOR_0 is absent (e.g. G_cleaned.glb).
 *   3. Supports strict same-mesh external PBR texture override sets (`loadMaterialOverrideSet`),
 *      guaranteeing R_manual and R_transfer reuse P's EXACT uploaded VAO/VBO/IBO/UV0!
 */
(function (global) {
  'use strict';

  const GLB_MAGIC = 0x46546c67;
  const CHUNK_JSON = 0x4e4f534a;
  const CHUNK_BIN = 0x004e4942;

  const COMPONENT_BYTES = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
  const TYPE_COMPONENTS = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT2: 4, MAT3: 9, MAT4: 16 };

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
    return new Float32Array([
      (1 - (yy + zz)) * sx, (xy + wz) * sx, (xz - wy) * sx, 0,
      (xy - wz) * sy, (1 - (xx + zz)) * sy, (yz + wx) * sy, 0,
      (xz + wy) * sz, (yz - wx) * sz, (1 - (xx + yy)) * sz, 0,
      tx, ty, tz, 1,
    ]);
  }

  function parseGlbChunks(arrayBuffer) {
    if (!(arrayBuffer instanceof ArrayBuffer) || arrayBuffer.byteLength < 28) {
      throw new Error('H2CompareLoader: Invalid or truncated GLB buffer');
    }
    const dv = new DataView(arrayBuffer);
    if (dv.getUint32(0, true) !== GLB_MAGIC || dv.getUint32(4, true) !== 2) {
      throw new Error('H2CompareLoader: Invalid GLB header');
    }
    const totalLength = dv.getUint32(8, true);
    let gltf = null;
    let binBytes = null;
    let offset = 12;
    while (offset + 8 <= totalLength) {
      const chunkLen = dv.getUint32(offset, true);
      const chunkType = dv.getUint32(offset + 4, true);
      const dataStart = offset + 8;
      if (chunkType === CHUNK_JSON) {
        gltf = JSON.parse(new TextDecoder('utf-8').decode(new Uint8Array(arrayBuffer, dataStart, chunkLen)));
      } else if (chunkType === CHUNK_BIN) {
        binBytes = new Uint8Array(arrayBuffer, dataStart, chunkLen);
      }
      offset = dataStart + chunkLen;
    }
    if (!gltf || !binBytes) throw new Error('H2CompareLoader: Missing JSON or BIN chunk');
    return { gltf, binBytes, byteLength: arrayBuffer.byteLength };
  }

  function getAccessorSlice(gltf, binBytes, accIdx) {
    const acc = gltf.accessors[accIdx];
    const bv = gltf.bufferViews[acc.bufferView];
    const compBytes = COMPONENT_BYTES[acc.componentType];
    const numComps = TYPE_COMPONENTS[acc.type];
    const elemBytes = compBytes * numComps;
    const stride = bv.byteStride || 0;
    const start = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    const byteLength = stride > 0
      ? (acc.count > 0 ? (acc.count - 1) * stride + elemBytes : 0)
      : acc.count * elemBytes;
    const data = new Uint8Array(binBytes.buffer, binBytes.byteOffset + start, byteLength);
    return {
      accessor: acc,
      data,
      numComps,
      stride,
      componentType: acc.componentType,
      normalized: Boolean(acc.normalized),
      count: acc.count,
    };
  }

  function createSolidTexture(gl, r, g, b, a) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([r, g, b, a]));
    gl.bindTexture(gl.TEXTURE_2D, null);
    return { tex, width: 1, height: 1, vramBytes: 4 };
  }

  async function decodeImageBlobToTexture(gl, blob, opts) {
    const flipY = !!(opts && opts.flipY);
    const genMip = opts && opts.mipmaps !== undefined ? !!opts.mipmaps : true;
    const clamp = !!(opts && opts.clamp);
    let source = null;
    let width = 1;
    let height = 1;
    let isBitmap = false;

    if (typeof createImageBitmap === 'function') {
      try {
        source = await createImageBitmap(blob, {
          imageOrientation: flipY ? 'flipY' : 'none',
          premultiplyAlpha: 'none',
          colorSpaceConversion: 'none',
        });
        width = source.width;
        height = source.height;
        isBitmap = true;
      } catch (_) {
        source = null;
      }
    }
    if (!source) {
      const objUrl = URL.createObjectURL(blob);
      try {
        source = await new Promise((resolve, reject) => {
          const img = new Image();
          img.onload = () => resolve(img);
          img.onerror = reject;
          img.src = objUrl;
        });
        width = source.naturalWidth || source.width || 1;
        height = source.naturalHeight || source.height || 1;
      } finally {
        URL.revokeObjectURL(objUrl);
      }
    }

    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, isBitmap ? false : flipY);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, clamp ? gl.CLAMP_TO_EDGE : gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, clamp ? gl.CLAMP_TO_EDGE : gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    // Raw RGBA8 upload (no browser colorSpaceConversion); shaders decode sRGB on baseColor/emissive only!
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    if (genMip && (width & (width - 1)) === 0 && (height & (height - 1)) === 0) {
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      const extAniso = gl.getExtension('EXT_texture_filter_anisotropic') || gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
      if (extAniso) {
        const maxA = gl.getParameter(extAniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 4;
        gl.texParameterf(gl.TEXTURE_2D, extAniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, maxA));
      }
    } else {
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    }
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.bindTexture(gl.TEXTURE_2D, null);
    if (isBitmap && typeof source.close === 'function') source.close();

    const mipFactor = genMip ? 1.334 : 1.0;
    return { tex, width, height, vramBytes: Math.round(width * height * 4 * mipFactor) };
  }

  async function loadExternalTexture(gl, url, opts) {
    const resp = await fetch(url, { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`H2CompareLoader: Failed to fetch texture ${url} (HTTP ${resp.status})`);
    const blob = await resp.blob();
    const res = await decodeImageBlobToTexture(gl, blob, opts);
    res.byteLength = blob.size || 0;
    res.url = url;
    return res;
  }

  /**
   * Load an external per-material texture override bundle for strict same-mesh R comparison.
   * spec = { mat_cowl_ceramic: { baseColor, metalRough, normal }, mat_cowl_graphite: { ... } }
   */
  async function loadMaterialOverrideSet(gl, spec) {
    const byMaterial = {};
    const ownedTextures = [];
    let textureVramBytes = 0;
    let diskBytes = 0;
    for (const matName of Object.keys(spec)) {
      const m = spec[matName];
      const entry = {};
      if (m.baseColor) {
        const t = await loadExternalTexture(gl, m.baseColor, { flipY: false, mipmaps: true, clamp: false });
        entry.baseColorTex = t.tex;
        ownedTextures.push(t.tex);
        textureVramBytes += t.vramBytes;
        diskBytes += t.byteLength;
      }
      if (m.metalRough) {
        const t = await loadExternalTexture(gl, m.metalRough, { flipY: false, mipmaps: true, clamp: false });
        entry.metalRoughTex = t.tex;
        ownedTextures.push(t.tex);
        textureVramBytes += t.vramBytes;
        diskBytes += t.byteLength;
      }
      if (m.normal) {
        const t = await loadExternalTexture(gl, m.normal, { flipY: false, mipmaps: true, clamp: false });
        entry.normalTex = t.tex;
        ownedTextures.push(t.tex);
        textureVramBytes += t.vramBytes;
        diskBytes += t.byteLength;
      }
      if (m.emissive) {
        const t = await loadExternalTexture(gl, m.emissive, { flipY: false, mipmaps: true, clamp: false });
        entry.emissiveTex = t.tex;
        ownedTextures.push(t.tex);
        textureVramBytes += t.vramBytes;
        diskBytes += t.byteLength;
      }
      byMaterial[matName] = entry;
    }
    let disposed = false;
    return {
      byMaterial,
      ownedTextures,
      textureVramBytes,
      diskBytes,
      textureCount: ownedTextures.length,
      dispose() {
        if (disposed) return;
        disposed = true;
        for (const t of ownedTextures) gl.deleteTexture(t);
        ownedTextures.length = 0;
      },
    };
  }

  async function loadGlbFromBuffer(gl, arrayBuffer, url) {
    const { gltf, binBytes, byteLength } = parseGlbChunks(arrayBuffer);

    const ownedTextures = [];
    const embeddedTextures = [];
    let textureVramBytes = 0;

    const gltfImages = gltf.images || [];
    for (let i = 0; i < gltfImages.length; i++) {
      const imgDef = gltfImages[i];
      if (imgDef.bufferView !== undefined) {
        const bv = gltf.bufferViews[imgDef.bufferView];
        const slice = new Uint8Array(binBytes.buffer, binBytes.byteOffset + (bv.byteOffset || 0), bv.byteLength);
        const blob = new Blob([slice], { type: imgDef.mimeType || 'image/png' });
        const texObj = await decodeImageBlobToTexture(gl, blob, { flipY: false, mipmaps: true, clamp: false });
        texObj.name = imgDef.name || `img_${i}`;
        embeddedTextures.push(texObj);
        ownedTextures.push(texObj.tex);
        textureVramBytes += texObj.vramBytes;
      } else {
        embeddedTextures.push(null);
      }
    }

    const fallbackWhite = createSolidTexture(gl, 255, 255, 255, 255);
    const fallbackMR = createSolidTexture(gl, 255, 184, 15, 255);
    const fallbackNorm = createSolidTexture(gl, 128, 128, 255, 255);
    const fallbackBlack = createSolidTexture(gl, 0, 0, 0, 255);
    ownedTextures.push(fallbackWhite.tex, fallbackMR.tex, fallbackNorm.tex, fallbackBlack.tex);
    textureVramBytes += 16;

    const getGltfTex = (texInfo, fallbackObj) => {
      if (!texInfo || texInfo.index === undefined) return { tex: fallbackObj.tex, present: false };
      const tDef = gltf.textures && gltf.textures[texInfo.index];
      if (!tDef || tDef.source === undefined) return { tex: fallbackObj.tex, present: false };
      const imgObj = embeddedTextures[tDef.source];
      if (!imgObj || !imgObj.tex) return { tex: fallbackObj.tex, present: false };
      return { tex: imgObj.tex, present: true, name: imgObj.name };
    };

    // Traverse glTF node hierarchy so node matrices/TRS are NEVER silently dropped!
    const nodes = gltf.nodes || [];
    const parentOf = new Array(nodes.length).fill(-1);
    for (let i = 0; i < nodes.length; i++) {
      for (const ch of (nodes[i].children || [])) parentOf[ch] = i;
    }
    const worldMats = new Array(nodes.length);
    const evalNode = (ni) => {
      if (worldMats[ni]) return worldMats[ni];
      const n = nodes[ni];
      const local = n.matrix ? new Float32Array(n.matrix) : mat4FromTRS(n.translation, n.rotation, n.scale);
      worldMats[ni] = parentOf[ni] >= 0 ? mat4Mul(evalNode(parentOf[ni]), local) : local;
      return worldMats[ni];
    };
    for (let i = 0; i < nodes.length; i++) evalNode(i);

    const meshInstances = [];
    if (nodes.length > 0) {
      for (let i = 0; i < nodes.length; i++) {
        if (nodes[i].mesh !== undefined) {
          meshInstances.push({ meshIdx: nodes[i].mesh, nodeMatrix: worldMats[i], nodeName: nodes[i].name || `node_${i}` });
        }
      }
    }
    if (meshInstances.length === 0 && gltf.meshes) {
      for (let mi = 0; mi < gltf.meshes.length; mi++) {
        meshInstances.push({ meshIdx: mi, nodeMatrix: mat4Identity(), nodeName: gltf.meshes[mi].name || `mesh_${mi}` });
      }
    }

    const primitives = [];
    let totalVertices = 0;
    let totalTriangles = 0;
    let geometryGpuBytes = 0;
    const boundsMin = [Infinity, Infinity, Infinity];
    const boundsMax = [-Infinity, -Infinity, -Infinity];
    let hasFormalPbr = false;

    for (const inst of meshInstances) {
      const meshDef = gltf.meshes[inst.meshIdx];
      const primDefs = meshDef.primitives || [];
      for (let pi = 0; pi < primDefs.length; pi++) {
        const pdef = primDefs[pi];
        const attrs = pdef.attributes || {};
        const posSlice = getAccessorSlice(gltf, binBytes, attrs.POSITION);
        const idxSlice = getAccessorSlice(gltf, binBytes, pdef.indices);

        const pAcc = posSlice.accessor;
        if (Array.isArray(pAcc.min) && Array.isArray(pAcc.max)) {
          for (let k = 0; k < 3; k++) {
            boundsMin[k] = Math.min(boundsMin[k], Number(pAcc.min[k]));
            boundsMax[k] = Math.max(boundsMax[k], Number(pAcc.max[k]));
          }
        }

        const vao = gl.createVertexArray();
        gl.bindVertexArray(vao);
        const vbos = [];

        const bindAttr = (loc, name, comps, fallback4) => {
          const accIdx = attrs[name];
          if (accIdx === undefined) {
            gl.disableVertexAttribArray(loc);
            if (comps === 4) gl.vertexAttrib4fv(loc, fallback4);
            else if (comps === 3) gl.vertexAttrib3fv(loc, fallback4.slice(0, 3));
            else if (comps === 2) gl.vertexAttrib2fv(loc, fallback4.slice(0, 2));
            else gl.vertexAttrib1f(loc, fallback4[0]);
            return false;
          }
          const sl = name === 'POSITION' ? posSlice : getAccessorSlice(gltf, binBytes, accIdx);
          const vbo = gl.createBuffer();
          vbos.push(vbo);
          gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
          gl.bufferData(gl.ARRAY_BUFFER, sl.data, gl.STATIC_DRAW);
          geometryGpuBytes += sl.data.byteLength;
          const isNorm = sl.normalized || (name === 'COLOR_0' && sl.componentType !== 5126);
          gl.enableVertexAttribArray(loc);
          gl.vertexAttribPointer(loc, sl.numComps, sl.componentType, isNorm, sl.stride, 0);
          return true;
        };

        bindAttr(0, 'POSITION', 3, [0, 0, 0, 1]);
        bindAttr(1, 'NORMAL', 3, [0, 0, 1, 0]);
        const hasTangent = bindAttr(2, 'TANGENT', 4, [1, 0, 0, 1]);
        const hasUv0 = bindAttr(3, 'TEXCOORD_0', 2, [0, 0, 0, 0]);
        const hasColor0 = bindAttr(4, 'COLOR_0', 4, [1, 1, 1, 1]);
        const hasPartId = bindAttr(5, '_PART_ID', 1, [0, 0, 0, 0]);

        gl.bindBuffer(gl.ARRAY_BUFFER, null);
        const ib = gl.createBuffer();
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idxSlice.data, gl.STATIC_DRAW);
        geometryGpuBytes += idxSlice.data.byteLength;
        gl.bindVertexArray(null);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);

        const matDef = (pdef.material !== undefined && gltf.materials) ? (gltf.materials[pdef.material] || {}) : {};
        const pbr = matDef.pbrMetallicRoughness || {};
        const bc = getGltfTex(pbr.baseColorTexture, fallbackWhite);
        const mr = getGltfTex(pbr.metallicRoughnessTexture, fallbackMR);
        const nm = getGltfTex(matDef.normalTexture, fallbackNorm);
        const em = getGltfTex(matDef.emissiveTexture, fallbackBlack);
        if (bc.present || mr.present || nm.present) hasFormalPbr = true;

        primitives.push({
          vao,
          vbos,
          indexBuffer: ib,
          indexCount: idxSlice.count,
          indexType: idxSlice.componentType,
          vertexCount: posSlice.count,
          triangleCount: Math.floor(idxSlice.count / 3),
          materialName: matDef.name || `mat_${pi}`,
          nodeMatrix: inst.nodeMatrix,
          nodeName: inst.nodeName,
          baseColorTex: bc.tex,
          hasBaseColorTex: bc.present,
          metalRoughTex: mr.tex,
          hasMetalRoughTex: mr.present,
          normalTex: nm.tex,
          hasNormalTex: nm.present,
          emissiveTex: em.tex,
          hasEmissiveTex: em.present,
          baseColorFactor: pbr.baseColorFactor || [1, 1, 1, 1],
          metallicFactor: pbr.metallicFactor !== undefined ? pbr.metallicFactor : 1.0,
          roughnessFactor: pbr.roughnessFactor !== undefined ? pbr.roughnessFactor : 1.0,
          emissiveFactor: matDef.emissiveFactor || [0, 0, 0],
          hasTangent,
          hasUv0,
          hasColor0,
          hasPartId,
        });

        totalVertices += posSlice.count;
        totalTriangles += Math.floor(idxSlice.count / 3);
      }
    }

    let disposed = false;
    return {
      url: url || '',
      byteLength,
      geometryGpuBytes,
      textureVramBytes,
      gpuBytes: geometryGpuBytes + textureVramBytes,
      vertexCount: totalVertices,
      triangleCount: totalTriangles,
      primitiveCount: primitives.length,
      embeddedImageCount: embeddedTextures.filter(Boolean).length,
      isLegacyH1: !hasFormalPbr,
      primitives,
      bounds: { min: boundsMin, max: boundsMax },
      handleCounts() {
        if (disposed) return { vaos: 0, buffers: 0, textures: 0 };
        let bufs = 0;
        for (const p of primitives) bufs += p.vbos.length + 1;
        return { vaos: primitives.length, buffers: bufs, textures: ownedTextures.length };
      },
      dispose() {
        if (disposed) return;
        disposed = true;
        for (const p of primitives) {
          gl.deleteVertexArray(p.vao);
          for (const b of p.vbos) gl.deleteBuffer(b);
          gl.deleteBuffer(p.indexBuffer);
        }
        for (const t of ownedTextures) gl.deleteTexture(t);
        primitives.length = 0;
        ownedTextures.length = 0;
      },
    };
  }

  async function loadGlb(gl, url) {
    const resp = await fetch(url, { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`H2CompareLoader: Failed to fetch GLB ${url} (HTTP ${resp.status})`);
    const buf = await resp.arrayBuffer();
    return loadGlbFromBuffer(gl, buf, url);
  }

  global.H2CompareLoader = {
    loadGlb,
    loadGlbFromBuffer,
    loadExternalTexture,
    loadMaterialOverrideSet,
    mat4Identity,
    mat4Mul,
  };
})(window);
