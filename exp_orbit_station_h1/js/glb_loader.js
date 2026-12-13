/**
 * Starfire-I Orbital Ring Logistics Station (Experiment H1)
 * Zero-Dependency Pure WebGL2 Binary glTF 2.0 (.glb) Mesh Loader
 *
 * Exposes `window.H1GlbLoader`:
 *   - `async loadGlb(gl, url)` -> {
 *       url, byteLength, gpuBytes, triangleCount, vertexCount,
 *       vao, indexBuffer, vertexBuffers, indexCount, indexType,
 *       bounds: { min, max }, dispose()
 *     }
 *   - `loadGlbFromBuffer(gl, arrayBuffer, url)` (synchronous GPU upload helper)
 *
 * Fixed Vertex Attribute Layout:
 *   loc 0: POSITION   (VEC3 FLOAT)
 *   loc 1: NORMAL     (VEC3 FLOAT)
 *   loc 2: COLOR_0    (VEC4 FLOAT, RGB sRGB albedo, A = material tag)
 *   loc 3: TEXCOORD_0 (VEC2 FLOAT, u = local panel coord, v = part/layer ID)
 */
(function (global) {
  'use strict';

  const GLB_MAGIC = 0x46546c67;      // 'glTF'
  const CHUNK_JSON = 0x4e4f534a;     // 'JSON'
  const CHUNK_BIN = 0x004e4942;      // 'BIN\0'

  const COMPONENT_BYTES = {
    5120: 1, // BYTE
    5121: 1, // UNSIGNED_BYTE
    5122: 2, // SHORT
    5123: 2, // UNSIGNED_SHORT
    5125: 4, // UNSIGNED_INT
    5126: 4, // FLOAT
  };

  const TYPE_COMPONENTS = {
    SCALAR: 1,
    VEC2: 2,
    VEC3: 3,
    VEC4: 4,
    MAT2: 4,
    MAT3: 9,
    MAT4: 16,
  };

  /**
   * Parse GLB 2.0 header, JSON chunk, and BIN chunk view.
   * @param {ArrayBuffer} arrayBuffer
   * @returns {{ gltf: Object, binBytes: Uint8Array, byteLength: number }}
   */
  function parseGlbChunks(arrayBuffer) {
    if (!(arrayBuffer instanceof ArrayBuffer) || arrayBuffer.byteLength < 28) {
      throw new Error('H1GlbLoader: Invalid or truncated GLB ArrayBuffer');
    }
    const dv = new DataView(arrayBuffer);
    const magic = dv.getUint32(0, true);
    const version = dv.getUint32(4, true);
    const totalLength = dv.getUint32(8, true);

    if (magic !== GLB_MAGIC) {
      throw new Error(`H1GlbLoader: Invalid GLB magic 0x${magic.toString(16)}`);
    }
    if (version !== 2) {
      throw new Error(`H1GlbLoader: Unsupported glTF version ${version} (expected 2)`);
    }
    if (totalLength > arrayBuffer.byteLength) {
      throw new Error(`H1GlbLoader: GLB length ${totalLength} exceeds buffer size ${arrayBuffer.byteLength}`);
    }

    let gltf = null;
    let binBytes = null;
    let offset = 12;

    while (offset + 8 <= totalLength) {
      const chunkLen = dv.getUint32(offset, true);
      const chunkType = dv.getUint32(offset + 4, true);
      const dataStart = offset + 8;
      if (dataStart + chunkLen > totalLength) {
        throw new Error(`H1GlbLoader: Chunk at offset ${offset} exceeds GLB bounds`);
      }
      if (chunkType === CHUNK_JSON) {
        const jsonView = new Uint8Array(arrayBuffer, dataStart, chunkLen);
        gltf = JSON.parse(new TextDecoder('utf-8').decode(jsonView));
      } else if (chunkType === CHUNK_BIN) {
        binBytes = new Uint8Array(arrayBuffer, dataStart, chunkLen);
      }
      offset = dataStart + chunkLen;
    }

    if (!gltf || !binBytes) {
      throw new Error('H1GlbLoader: Missing required JSON or BIN chunk in GLB');
    }
    return { gltf, binBytes, byteLength: arrayBuffer.byteLength };
  }

  /**
   * Extract tightly scoped Uint8Array view & metadata for a glTF accessor.
   */
  function getAccessorSlice(gltf, binBytes, accessorIndex) {
    const acc = gltf.accessors[accessorIndex];
    if (!acc) {
      throw new Error(`H1GlbLoader: Missing accessor[${accessorIndex}]`);
    }
    const bv = gltf.bufferViews[acc.bufferView];
    if (!bv) {
      throw new Error(`H1GlbLoader: Missing bufferView[${acc.bufferView}]`);
    }

    const compBytes = COMPONENT_BYTES[acc.componentType];
    const numComps = TYPE_COMPONENTS[acc.type];
    if (!compBytes || !numComps) {
      throw new Error(`H1GlbLoader: Unsupported accessor type=${acc.type} componentType=${acc.componentType}`);
    }

    const elemBytes = compBytes * numComps;
    const stride = bv.byteStride || 0;
    const bvOffset = bv.byteOffset || 0;
    const accOffset = acc.byteOffset || 0;
    const start = bvOffset + accOffset;
    const byteLength = stride > 0
      ? (acc.count > 0 ? (acc.count - 1) * stride + elemBytes : 0)
      : acc.count * elemBytes;

    if (start < 0 || start + byteLength > binBytes.byteLength) {
      throw new Error(`H1GlbLoader: Accessor[${accessorIndex}] slice [${start}, ${start + byteLength}) out of BIN bounds (${binBytes.byteLength})`);
    }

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

  /**
   * Compute or clone exact 3D AABB bounds from POSITION accessor.
   */
  function resolveBounds(posSlice) {
    const acc = posSlice.accessor;
    if (
      Array.isArray(acc.min) && acc.min.length === 3 &&
      Array.isArray(acc.max) && acc.max.length === 3 &&
      acc.min.every(Number.isFinite) && acc.max.every(Number.isFinite)
    ) {
      return {
        min: [Number(acc.min[0]), Number(acc.min[1]), Number(acc.min[2])],
        max: [Number(acc.max[0]), Number(acc.max[1]), Number(acc.max[2])],
      };
    }

    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    const dv = new DataView(posSlice.data.buffer, posSlice.data.byteOffset, posSlice.data.byteLength);
    const step = posSlice.stride > 0 ? posSlice.stride : 12;
    for (let i = 0; i < posSlice.count; i++) {
      const off = i * step;
      const x = dv.getFloat32(off, true);
      const y = dv.getFloat32(off + 4, true);
      const z = dv.getFloat32(off + 8, true);
      if (x < min[0]) min[0] = x;
      if (y < min[1]) min[1] = y;
      if (z < min[2]) min[2] = z;
      if (x > max[0]) max[0] = x;
      if (y > max[1]) max[1] = y;
      if (z > max[2]) max[2] = z;
    }
    return { min, max };
  }

  /**
   * Parse an already-fetched GLB ArrayBuffer and upload to WebGL2 VAO/buffers.
   * @param {WebGL2RenderingContext} gl
   * @param {ArrayBuffer} arrayBuffer
   * @param {string} [url='']
   */
  function loadGlbFromBuffer(gl, arrayBuffer, url) {
    if (!gl) {
      throw new Error('H1GlbLoader: WebGL2RenderingContext is required');
    }
    const { gltf, binBytes, byteLength } = parseGlbChunks(arrayBuffer);

    const meshDef = gltf.meshes && gltf.meshes[0];
    const prim = meshDef && meshDef.primitives && meshDef.primitives[0];
    if (!prim || !prim.attributes || prim.attributes.POSITION === undefined) {
      throw new Error(`H1GlbLoader: Missing primary mesh primitive or POSITION attribute in ${url || 'buffer'}`);
    }
    if (prim.indices === undefined) {
      throw new Error(`H1GlbLoader: Missing indices accessor in ${url || 'buffer'}`);
    }

    const posSlice = getAccessorSlice(gltf, binBytes, prim.attributes.POSITION);
    const idxSlice = getAccessorSlice(gltf, binBytes, prim.indices);
    if (idxSlice.componentType !== 5123 && idxSlice.componentType !== 5125) {
      throw new Error(`H1GlbLoader: Unsupported index componentType ${idxSlice.componentType} (expected UNSIGNED_SHORT 5123 or UNSIGNED_INT 5125)`);
    }

    const bounds = resolveBounds(posSlice);
    const vertexBuffers = [];
    let vao = null;
    let indexBuffer = null;
    let gpuBytes = 0;

    try {
      vao = gl.createVertexArray();
      if (!vao) throw new Error('H1GlbLoader: Failed to allocate WebGLVertexArrayObject');
      gl.bindVertexArray(vao);

      const bindAttribute = (loc, attrName, fallbackComps, fallbackVal) => {
        const accIdx = prim.attributes[attrName];
        if (accIdx === undefined) {
          gl.disableVertexAttribArray(loc);
          if (fallbackVal) {
            if (fallbackComps === 4) gl.vertexAttrib4fv(loc, fallbackVal);
            else if (fallbackComps === 3) gl.vertexAttrib3fv(loc, fallbackVal);
            else if (fallbackComps === 2) gl.vertexAttrib2fv(loc, fallbackVal);
          }
          return;
        }
        const slice = attrName === 'POSITION' ? posSlice : getAccessorSlice(gltf, binBytes, accIdx);
        const vbo = gl.createBuffer();
        if (!vbo) throw new Error(`H1GlbLoader: Failed to allocate VBO for ${attrName}`);
        vertexBuffers.push(vbo);

        gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
        gl.bufferData(gl.ARRAY_BUFFER, slice.data, gl.STATIC_DRAW);
        gpuBytes += slice.data.byteLength;

        const isNormalized = slice.normalized || (attrName === 'COLOR_0' && slice.componentType !== 5126);
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, slice.numComps, slice.componentType, isNormalized, slice.stride, 0);
      };

      bindAttribute(0, 'POSITION', 3, null);
      bindAttribute(1, 'NORMAL', 3, [0, 0, 1]);
      bindAttribute(2, 'COLOR_0', 4, [0.867, 0.843, 0.784, 0.1]);
      bindAttribute(3, 'TEXCOORD_0', 2, [0, 0]);

      // Unbind ARRAY_BUFFER cleanly; keep ELEMENT_ARRAY_BUFFER bound inside VAO state
      gl.bindBuffer(gl.ARRAY_BUFFER, null);

      indexBuffer = gl.createBuffer();
      if (!indexBuffer) throw new Error('H1GlbLoader: Failed to allocate ELEMENT_ARRAY_BUFFER');
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idxSlice.data, gl.STATIC_DRAW);
      gpuBytes += idxSlice.data.byteLength;

      // Unbind VAO BEFORE unbinding ELEMENT_ARRAY_BUFFER so VAO retains indexBuffer binding
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
    } catch (err) {
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
      if (vao) gl.deleteVertexArray(vao);
      for (let i = 0; i < vertexBuffers.length; i++) {
        gl.deleteBuffer(vertexBuffers[i]);
      }
      if (indexBuffer) gl.deleteBuffer(indexBuffer);
      throw err;
    }

    let disposed = false;
    const meshObj = {
      url: url || '',
      byteLength,
      gpuBytes,
      triangleCount: Math.floor(idxSlice.count / 3),
      vertexCount: posSlice.count,
      vao,
      indexBuffer,
      vertexBuffers,
      indexCount: idxSlice.count,
      indexType: idxSlice.componentType,
      bounds,
      dispose() {
        if (disposed) return;
        disposed = true;
        gl.bindVertexArray(null);
        if (meshObj.vao) {
          gl.deleteVertexArray(meshObj.vao);
          meshObj.vao = null;
        }
        for (let i = 0; i < meshObj.vertexBuffers.length; i++) {
          if (meshObj.vertexBuffers[i]) {
            gl.deleteBuffer(meshObj.vertexBuffers[i]);
          }
        }
        meshObj.vertexBuffers.length = 0;
        if (meshObj.indexBuffer) {
          gl.deleteBuffer(meshObj.indexBuffer);
          meshObj.indexBuffer = null;
        }
      },
    };

    return meshObj;
  }

  /**
   * Fetch a binary GLB 2.0 asset from `url` and upload it into WebGL2.
   * @param {WebGL2RenderingContext} gl
   * @param {string} url
   */
  async function loadGlb(gl, url) {
    const resp = await fetch(url);
    if (!resp.ok) {
      throw new Error(`H1GlbLoader: Failed to fetch ${url} (HTTP ${resp.status})`);
    }
    const arrayBuffer = await resp.arrayBuffer();
    return loadGlbFromBuffer(gl, arrayBuffer, url);
  }

  global.H1GlbLoader = {
    loadGlb,
    loadGlbFromBuffer,
    parseGlbChunks,
  };
})(typeof window !== 'undefined' ? window : globalThis);
