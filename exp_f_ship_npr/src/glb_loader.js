// Minimal, spec-compliant GLB (glTF 2.0 binary) loader for WebGL2.
// Preserves CPU-side mesh arrays for landmark projection/occlusion and exact VRAM telemetry.

const GLB_MAGIC = 0x46546c67; // 'glTF' little-endian
const CHUNK_JSON = 0x4e4f534a; // 'JSON'
const CHUNK_BIN = 0x004e4942; // 'BIN\0'

const COMPONENT_SIZES = {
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
};

function readAccessor(gltf, arrayBuffer, binByteOffset, accessorIndex) {
  const acc = gltf.accessors[accessorIndex];
  if (!acc) {
    throw new Error(`GLB missing accessor index ${accessorIndex}`);
  }
  const bv = gltf.bufferViews[acc.bufferView];
  if (!bv) {
    throw new Error(`GLB missing bufferView ${acc.bufferView} for accessor ${accessorIndex}`);
  }

  const compType = acc.componentType;
  const compSize = COMPONENT_SIZES[compType];
  const numComps = TYPE_COMPONENTS[acc.type];
  if (!compSize || !numComps) {
    throw new Error(`Unsupported accessor type=${acc.type} componentType=${compType}`);
  }

  const count = acc.count;
  const elemBytes = compSize * numComps;
  const stride = bv.byteStride && bv.byteStride > 0 ? bv.byteStride : elemBytes;
  const startOffset = binByteOffset + (bv.byteOffset || 0) + (acc.byteOffset || 0);
  const totalElems = count * numComps;

  let out;
  if (compType === 5126) {
    out = new Float32Array(totalElems);
  } else if (compType === 5123) {
    out = new Uint16Array(totalElems);
  } else if (compType === 5125) {
    out = new Uint32Array(totalElems);
  } else if (compType === 5121) {
    out = new Uint8Array(totalElems);
  } else {
    throw new Error(`Unsupported glTF componentType ${compType}`);
  }

  // Fast path: tightly packed & properly aligned in ArrayBuffer
  if (stride === elemBytes && startOffset % compSize === 0) {
    if (compType === 5126) {
      out.set(new Float32Array(arrayBuffer, startOffset, totalElems));
    } else if (compType === 5123) {
      out.set(new Uint16Array(arrayBuffer, startOffset, totalElems));
    } else if (compType === 5125) {
      out.set(new Uint32Array(arrayBuffer, startOffset, totalElems));
    } else if (compType === 5121) {
      out.set(new Uint8Array(arrayBuffer, startOffset, totalElems));
    }
    return { data: out, componentType: compType, count, numComps };
  }

  // General path: de-interleave strided or unaligned bufferView
  const dv = new DataView(arrayBuffer);
  let dst = 0;
  for (let i = 0; i < count; i++) {
    const base = startOffset + i * stride;
    for (let c = 0; c < numComps; c++) {
      const off = base + c * compSize;
      if (compType === 5126) {
        out[dst++] = dv.getFloat32(off, true);
      } else if (compType === 5123) {
        out[dst++] = dv.getUint16(off, true);
      } else if (compType === 5125) {
        out[dst++] = dv.getUint32(off, true);
      } else if (compType === 5121) {
        out[dst++] = dv.getUint8(off);
      }
    }
  }
  return { data: out, componentType: compType, count, numComps };
}

function computeMipmappedRgba8Bytes(width, height) {
  let total = 0;
  let w = Math.max(1, width | 0);
  let h = Math.max(1, height | 0);
  while (true) {
    total += w * h * 4;
    if (w === 1 && h === 1) break;
    w = Math.max(1, w >> 1);
    h = Math.max(1, h >> 1);
  }
  return total;
}

async function decodeEmbeddedImage(binBytes, bufferView, mimeType) {
  const offset = bufferView.byteOffset || 0;
  const length = bufferView.byteLength;
  const slice = binBytes.subarray(offset, offset + length);
  const blob = new Blob([slice], { type: mimeType || 'image/jpeg' });

  if (typeof createImageBitmap === 'function') {
    try {
      const bmp = await createImageBitmap(blob, {
        colorSpaceConversion: 'none',
        premultiplyAlpha: 'none',
        imageOrientation: 'none',
      });
      return {
        source: bmp,
        width: bmp.width,
        height: bmp.height,
        compressedBytes: length,
        close: () => bmp.close(),
      };
    } catch (_e1) {
      try {
        const bmp = await createImageBitmap(blob);
        return {
          source: bmp,
          width: bmp.width,
          height: bmp.height,
          compressedBytes: length,
          close: () => bmp.close(),
        };
      } catch (_e2) {
        // Fallback below
      }
    }
  }

  const objectUrl = URL.createObjectURL(blob);
  try {
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error(`Failed to decode embedded GLB image (${mimeType})`));
      el.src = objectUrl;
    });
    return {
      source: img,
      width: img.naturalWidth || img.width,
      height: img.naturalHeight || img.height,
      compressedBytes: length,
      close: () => {},
    };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

function uploadTexture2D(gl, decoded, anisoExt, maxAniso) {
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, decoded.source);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);

  if (anisoExt && maxAniso > 1.0) {
    gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8.0, maxAniso));
  }
  gl.bindTexture(gl.TEXTURE_2D, null);

  return {
    texture: tex,
    width: decoded.width,
    height: decoded.height,
    compressedBytes: decoded.compressedBytes,
    vramBytes: computeMipmappedRgba8Bytes(decoded.width, decoded.height),
  };
}

function createSolidTexture(gl, rgba) {
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.texImage2D(
    gl.TEXTURE_2D,
    0,
    gl.RGBA8,
    1,
    1,
    0,
    gl.RGBA,
    gl.UNSIGNED_BYTE,
    new Uint8Array(rgba)
  );
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.bindTexture(gl.TEXTURE_2D, null);
  return { texture: tex, width: 1, height: 1, compressedBytes: 0, vramBytes: 4 };
}

function resolveMaterialImageIndex(gltf, texInfo, fallbackImageIndex) {
  if (texInfo && typeof texInfo.index === 'number') {
    const texDef = gltf.textures && gltf.textures[texInfo.index];
    if (texDef && typeof texDef.source === 'number') {
      return texDef.source;
    }
  }
  return fallbackImageIndex;
}

export async function loadGlbAsset(url, gl) {
  const resp = await fetch(url);
  if (!resp.ok) {
    throw new Error(`Failed to fetch GLB ${url}: HTTP ${resp.status}`);
  }
  const arrayBuffer = await resp.arrayBuffer();
  const fileBytes = arrayBuffer.byteLength;
  if (fileBytes < 20) {
    throw new Error(`GLB file too small (${fileBytes} bytes)`);
  }

  const dv = new DataView(arrayBuffer);
  const magic = dv.getUint32(0, true);
  if (magic !== GLB_MAGIC) {
    throw new Error(`Invalid GLB magic 0x${magic.toString(16)} (expected 0x${GLB_MAGIC.toString(16)})`);
  }
  const version = dv.getUint32(4, true);
  if (version !== 2) {
    throw new Error(`Unsupported GLB version ${version} (expected 2)`);
  }
  const totalLength = dv.getUint32(8, true);

  let gltf = null;
  let binByteOffset = -1;
  let binByteLength = 0;

  let cursor = 12;
  const maxEnd = Math.min(fileBytes, totalLength);
  while (cursor + 8 <= maxEnd) {
    const chunkLength = dv.getUint32(cursor, true);
    const chunkType = dv.getUint32(cursor + 4, true);
    const dataOffset = cursor + 8;
    if (chunkType === CHUNK_JSON) {
      const jsonBytes = new Uint8Array(arrayBuffer, dataOffset, chunkLength);
      const jsonText = new TextDecoder('utf-8').decode(jsonBytes);
      gltf = JSON.parse(jsonText);
    } else if (chunkType === CHUNK_BIN) {
      binByteOffset = dataOffset;
      binByteLength = chunkLength;
    }
    cursor = dataOffset + chunkLength;
  }

  if (!gltf || binByteOffset < 0) {
    throw new Error('GLB missing required JSON or BIN chunk');
  }

  const mesh = gltf.meshes && gltf.meshes[0];
  const prim = mesh && mesh.primitives && mesh.primitives[0];
  if (!prim || !prim.attributes) {
    throw new Error('GLB missing meshes[0].primitives[0]');
  }

  const posAcc = readAccessor(gltf, arrayBuffer, binByteOffset, prim.attributes.POSITION);
  const normAcc = readAccessor(gltf, arrayBuffer, binByteOffset, prim.attributes.NORMAL);
  const uvAcc = readAccessor(gltf, arrayBuffer, binByteOffset, prim.attributes.TEXCOORD_0);
  const idxAcc = readAccessor(gltf, arrayBuffer, binByteOffset, prim.indices);

  if (posAcc.componentType !== 5126 || posAcc.numComps !== 3) {
    throw new Error('GLB POSITION accessor must be FLOAT VEC3');
  }
  if (normAcc.componentType !== 5126 || normAcc.numComps !== 3) {
    throw new Error('GLB NORMAL accessor must be FLOAT VEC3');
  }
  if (uvAcc.componentType !== 5126 || uvAcc.numComps !== 2) {
    throw new Error('GLB TEXCOORD_0 accessor must be FLOAT VEC2');
  }

  let indices = idxAcc.data;
  let indexType = gl.UNSIGNED_SHORT;
  if (idxAcc.componentType === 5123) {
    indexType = gl.UNSIGNED_SHORT;
  } else if (idxAcc.componentType === 5125) {
    indexType = gl.UNSIGNED_INT;
  } else if (idxAcc.componentType === 5121) {
    // Promote UNSIGNED_BYTE indices to UNSIGNED_SHORT for uniform handling
    indices = new Uint16Array(idxAcc.data);
    indexType = gl.UNSIGNED_SHORT;
  } else {
    throw new Error(`Unsupported index componentType ${idxAcc.componentType}`);
  }

  const positions = posAcc.data;
  const normals = normAcc.data;
  const uvs = uvAcc.data;
  const vertexCount = posAcc.count;
  const indexCount = indices.length;
  const triangleCount = Math.floor(indexCount / 3);

  // Compute exact finite bounding box directly from positions
  const bboxMin = [Infinity, Infinity, Infinity];
  const bboxMax = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < positions.length; i += 3) {
    const x = positions[i];
    const y = positions[i + 1];
    const z = positions[i + 2];
    if (x < bboxMin[0]) bboxMin[0] = x;
    if (y < bboxMin[1]) bboxMin[1] = y;
    if (z < bboxMin[2]) bboxMin[2] = z;
    if (x > bboxMax[0]) bboxMax[0] = x;
    if (y > bboxMax[1]) bboxMax[1] = y;
    if (z > bboxMax[2]) bboxMax[2] = z;
  }

  // Build WebGL2 VAO: loc 0 = POSITION, loc 1 = NORMAL, loc 2 = TEXCOORD_0
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);

  const posBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
  gl.bufferData(gl.ARRAY_BUFFER, positions, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);

  const normBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
  gl.bufferData(gl.ARRAY_BUFFER, normals, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(1);
  gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);

  const uvBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, uvBuf);
  gl.bufferData(gl.ARRAY_BUFFER, uvs, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(2);
  gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 0, 0);

  const idxBuf = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);

  gl.bindVertexArray(null);
  gl.bindBuffer(gl.ARRAY_BUFFER, null);

  // Load all 3 embedded textures from materials[0]
  const mat = (gltf.materials && gltf.materials[prim.material ?? 0]) || {};
  const doubleSided = mat.doubleSided !== undefined ? Boolean(mat.doubleSided) : true;
  const pbr = mat.pbrMetallicRoughness || {};

  const baseColorImgIdx = resolveMaterialImageIndex(gltf, pbr.baseColorTexture, 1);
  const metalRoughImgIdx = resolveMaterialImageIndex(gltf, pbr.metallicRoughnessTexture, 2);
  const normalImgIdx = resolveMaterialImageIndex(gltf, mat.normalTexture, 0);

  const anisoExt =
    gl.getExtension('EXT_texture_filter_anisotropic') ||
    gl.getExtension('MOZ_EXT_texture_filter_anisotropic') ||
    gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
  const maxAniso = anisoExt ? gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT) : 1.0;

  const binBytes = new Uint8Array(arrayBuffer, binByteOffset, binByteLength);

  async function loadMatTexture(imgIdx, fallbackRgba) {
    const imgDef = gltf.images && gltf.images[imgIdx];
    if (!imgDef || typeof imgDef.bufferView !== 'number') {
      const solid = createSolidTexture(gl, fallbackRgba);
      return { ...solid, name: 'fallback', imageIndex: -1 };
    }
    const bv = gltf.bufferViews[imgDef.bufferView];
    const decoded = await decodeEmbeddedImage(binBytes, bv, imgDef.mimeType);
    try {
      const uploaded = uploadTexture2D(gl, decoded, anisoExt, maxAniso);
      return { ...uploaded, name: imgDef.name || `image_${imgIdx}`, imageIndex: imgIdx };
    } finally {
      decoded.close();
    }
  }

  const [baseColorRes, metalRoughRes, normalRes] = await Promise.all([
    loadMatTexture(baseColorImgIdx, [220, 220, 220, 255]),
    loadMatTexture(metalRoughImgIdx, [0, 220, 0, 255]),
    loadMatTexture(normalImgIdx, [128, 128, 255, 255]),
  ]);

  const geometryVramBytes =
    positions.byteLength + normals.byteLength + uvs.byteLength + indices.byteLength;
  const textureVramBytes =
    baseColorRes.vramBytes + metalRoughRes.vramBytes + normalRes.vramBytes;

  return {
    vao,
    buffers: {
      position: posBuf,
      normal: normBuf,
      uv: uvBuf,
      index: idxBuf,
    },
    textures: {
      baseColor: baseColorRes.texture,
      metalRough: metalRoughRes.texture,
      normal: normalRes.texture,
    },
    textureInfo: {
      baseColor: {
        name: baseColorRes.name,
        width: baseColorRes.width,
        height: baseColorRes.height,
        compressedBytes: baseColorRes.compressedBytes,
        vramBytes: baseColorRes.vramBytes,
      },
      metalRough: {
        name: metalRoughRes.name,
        width: metalRoughRes.width,
        height: metalRoughRes.height,
        compressedBytes: metalRoughRes.compressedBytes,
        vramBytes: metalRoughRes.vramBytes,
      },
      normal: {
        name: normalRes.name,
        width: normalRes.width,
        height: normalRes.height,
        compressedBytes: normalRes.compressedBytes,
        vramBytes: normalRes.vramBytes,
      },
    },
    indexCount,
    indexType,
    vertexCount,
    triangleCount,
    doubleSided,
    positions,
    normals,
    uvs,
    indices,
    bboxMin,
    bboxMax,
    fileBytes,
    geometryVramBytes,
    textureVramBytes,
    totalVramBytes: geometryVramBytes + textureVramBytes,
    anisotropyApplied: anisoExt ? Math.min(8.0, maxAniso) : 1.0,
    dispose() {
      gl.deleteVertexArray(vao);
      gl.deleteBuffer(posBuf);
      gl.deleteBuffer(normBuf);
      gl.deleteBuffer(uvBuf);
      gl.deleteBuffer(idxBuf);
      gl.deleteTexture(baseColorRes.texture);
      gl.deleteTexture(metalRoughRes.texture);
      gl.deleteTexture(normalRes.texture);
    },
  };
}
