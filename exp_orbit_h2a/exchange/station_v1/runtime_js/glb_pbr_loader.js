/**
 * Starfire-I Orbital Station (Experiment H2A)
 * Formal Multi-Primitive glTF 2.0 (.glb) Loader with Real UV0, NORMAL, TANGENT, _PART_ID,
 * Embedded PNG PBR Textures (sRGB baseColor/emissive vs Linear normal/metallicRoughness),
 * Diagnostic Texture Overrides (UV Checker, Metallic/Roughness Swap, Normal Map Toggle),
 * AND Legacy H1 Vertex-Tag GLB Compatibility Mode.
 *
 * Exposes `window.H2AGlbLoader`:
 *   - `async loadGlb(gl, url)`
 *   - `async loadGlbFromBuffer(gl, arrayBuffer, url)`
 *   - `async loadExternalTexture(gl, url, opts)`
 *
 * Vertex Attribute Layout (fixed across all H2A shaders):
 *   loc 0: POSITION   (VEC3 FLOAT)
 *   loc 1: NORMAL     (VEC3 FLOAT)
 *   loc 2: TANGENT    (VEC4 FLOAT, xyz = unit tangent, w = ±1 bitangent handedness)
 *   loc 3: TEXCOORD_0 (VEC2 FLOAT)
 *   loc 4: COLOR_0    (VEC4 FLOAT)
 *   loc 5: _PART_ID   (FLOAT scalar)
 */
(function (global) {
  'use strict';

  const GLB_MAGIC = 0x46546c67;
  const CHUNK_JSON = 0x4e4f534a;
  const CHUNK_BIN = 0x004e4942;

  const COMPONENT_BYTES = {
    5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4,
  };
  const TYPE_COMPONENTS = {
    SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT2: 4, MAT3: 9, MAT4: 16,
  };

  function parseGlbChunks(arrayBuffer) {
    if (!(arrayBuffer instanceof ArrayBuffer) || arrayBuffer.byteLength < 28) {
      throw new Error('H2AGlbLoader: Invalid or truncated GLB buffer');
    }
    const dv = new DataView(arrayBuffer);
    const magic = dv.getUint32(0, true);
    const version = dv.getUint32(4, true);
    const totalLength = dv.getUint32(8, true);
    if (magic !== GLB_MAGIC || version !== 2 || totalLength > arrayBuffer.byteLength) {
      throw new Error(`H2AGlbLoader: Invalid GLB header (magic=0x${magic.toString(16)}, ver=${version})`);
    }
    let gltf = null;
    let binBytes = null;
    let offset = 12;
    while (offset + 8 <= totalLength) {
      const chunkLen = dv.getUint32(offset, true);
      const chunkType = dv.getUint32(offset + 4, true);
      const dataStart = offset + 8;
      if (dataStart + chunkLen > totalLength) {
        throw new Error('H2AGlbLoader: Chunk exceeds GLB bounds');
      }
      if (chunkType === CHUNK_JSON) {
        gltf = JSON.parse(new TextDecoder('utf-8').decode(new Uint8Array(arrayBuffer, dataStart, chunkLen)));
      } else if (chunkType === CHUNK_BIN) {
        binBytes = new Uint8Array(arrayBuffer, dataStart, chunkLen);
      }
      offset = dataStart + chunkLen;
    }
    if (!gltf || !binBytes) {
      throw new Error('H2AGlbLoader: Missing JSON or BIN chunk');
    }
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
    return {
      tex,
      width,
      height,
      vramBytes: Math.round(width * height * 4 * mipFactor),
    };
  }

  async function loadExternalTexture(gl, url, opts) {
    const resp = await fetch(url, { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`H2AGlbLoader: Failed to fetch texture ${url} (HTTP ${resp.status})`);
    const blob = await resp.blob();
    const res = await decodeImageBlobToTexture(gl, blob, opts);
    res.byteLength = blob.size || 0;
    res.url = url;
    return res;
  }

  async function loadGlbFromBuffer(gl, arrayBuffer, url) {
    const { gltf, binBytes, byteLength } = parseGlbChunks(arrayBuffer);

    const ownedTextures = [];
    const embeddedTextures = [];
    let textureVramBytes = 0;

    // Decode all embedded PNG/JPEG PBR textures from GLB bufferViews (preserving exact raw bytes: no colorSpaceConversion!)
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

    // Default fallback 1x1 PBR textures (white baseColor, linear rough=0.72/metal=0.05, flat tangent normal, black emissive)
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

    const primitives = [];
    let totalVertices = 0;
    let totalTriangles = 0;
    let geometryGpuBytes = 0;
    const boundsMin = [Infinity, Infinity, Infinity];
    const boundsMax = [-Infinity, -Infinity, -Infinity];
    let hasFormalPbr = false;

    const meshes = gltf.meshes || [];
    for (let mi = 0; mi < meshes.length; mi++) {
      const primDefs = meshes[mi].primitives || [];
      for (let pi = 0; pi < primDefs.length; pi++) {
        const pdef = primDefs[pi];
        const attrs = pdef.attributes || {};
        const posSlice = getAccessorSlice(gltf, binBytes, attrs.POSITION);
        const idxSlice = getAccessorSlice(gltf, binBytes, pdef.indices);

        // Update AABB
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
        bindAttr(4, 'COLOR_0', 4, [1, 1, 1, 1]);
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
          hasPartId,
        });

        totalVertices += posSlice.count;
        totalTriangles += Math.floor(idxSlice.count / 3);
      }
    }

    let disposed = false;
    const assetObj = {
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
      extras: gltf.extras || null,
      dispose() {
        if (disposed) return;
        disposed = true;
        gl.bindVertexArray(null);
        for (let i = 0; i < primitives.length; i++) {
          const p = primitives[i];
          if (p.vao) gl.deleteVertexArray(p.vao);
          for (let j = 0; j < p.vbos.length; j++) gl.deleteBuffer(p.vbos[j]);
          if (p.indexBuffer) gl.deleteBuffer(p.indexBuffer);
        }
        for (let i = 0; i < ownedTextures.length; i++) {
          if (ownedTextures[i]) gl.deleteTexture(ownedTextures[i]);
        }
        primitives.length = 0;
        ownedTextures.length = 0;
      },
    };
    return assetObj;
  }

  async function loadGlb(gl, url) {
    const resp = await fetch(url, { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`H2AGlbLoader: Failed to fetch ${url} (HTTP ${resp.status})`);
    const arrayBuffer = await resp.arrayBuffer();
    return loadGlbFromBuffer(gl, arrayBuffer, url);
  }

  global.H2AGlbLoader = {
    loadGlb,
    loadGlbFromBuffer,
    loadExternalTexture,
    parseGlbChunks,
  };
})(window);
