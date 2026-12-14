/**
 * Starfire Experiment H4 (T8: Orbital Space Elevator)
 * Self-Contained WebGL2 Real-PBR glTF 2.0 (.glb) & External Texture Loader.
 *
 * Exposes window.ElevatorLoader (and module.exports under CommonJS):
 *   - loadGlb(gl, url)
 *   - loadGlbFromBuffer(gl, arrayBuffer, url)
 *   - loadExternalTexture(gl, url, opts)
 *   - createSolidTexture(gl, r, g, b, a)
 *   - mat4Identity()
 *   - mat4Mul(a, b)
 *
 * Vertex attribute locations (strictly matching elevator_common.vert.glsl):
 *   0 = POSITION   (VEC3)
 *   1 = NORMAL     (VEC3)
 *   2 = TANGENT    (VEC4)
 *   3 = TEXCOORD_0 (VEC2)
 *   4 = COLOR_0    (VEC4)
 *   5 = _PART_ID   (SCALAR)
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.ElevatorLoader = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  var GLB_MAGIC = 0x46546c67;
  var CHUNK_JSON = 0x4e4f534a;
  var CHUNK_BIN = 0x004e4942;

  var COMPONENT_BYTES = {
    5120: 1, // BYTE
    5121: 1, // UNSIGNED_BYTE
    5122: 2, // SHORT
    5123: 2, // UNSIGNED_SHORT
    5125: 4, // UNSIGNED_INT
    5126: 4, // FLOAT
  };

  var TYPE_COMPONENTS = {
    SCALAR: 1,
    VEC2: 2,
    VEC3: 3,
    VEC4: 4,
    MAT2: 4,
    MAT3: 9,
    MAT4: 16,
  };

  function mat4Identity() {
    return new Float32Array([
      1, 0, 0, 0,
      0, 1, 0, 0,
      0, 0, 1, 0,
      0, 0, 0, 1,
    ]);
  }

  function mat4Mul(a, b) {
    var o = new Float32Array(16);
    for (var c = 0; c < 4; c++) {
      var off = c * 4;
      var b0 = b[off];
      var b1 = b[off + 1];
      var b2 = b[off + 2];
      var b3 = b[off + 3];
      for (var r = 0; r < 4; r++) {
        o[off + r] =
          a[0 * 4 + r] * b0 +
          a[1 * 4 + r] * b1 +
          a[2 * 4 + r] * b2 +
          a[3 * 4 + r] * b3;
      }
    }
    return o;
  }

  function mat4FromTRS(t, q, s) {
    var tx = t ? t[0] : 0;
    var ty = t ? t[1] : 0;
    var tz = t ? t[2] : 0;
    var qx = q ? q[0] : 0;
    var qy = q ? q[1] : 0;
    var qz = q ? q[2] : 0;
    var qw = q ? q[3] : 1;
    var sx = s ? s[0] : 1;
    var sy = s ? s[1] : 1;
    var sz = s ? s[2] : 1;

    var x2 = qx + qx;
    var y2 = qy + qy;
    var z2 = qz + qz;
    var xx = qx * x2;
    var xy = qx * y2;
    var xz = qx * z2;
    var yy = qy * y2;
    var yz = qy * z2;
    var zz = qz * z2;
    var wx = qw * x2;
    var wy = qw * y2;
    var wz = qw * z2;

    return new Float32Array([
      (1 - (yy + zz)) * sx, (xy + wz) * sx, (xz - wy) * sx, 0,
      (xy - wz) * sy, (1 - (xx + zz)) * sy, (yz + wx) * sy, 0,
      (xz + wy) * sz, (yz - wx) * sz, (1 - (xx + yy)) * sz, 0,
      tx, ty, tz, 1,
    ]);
  }

  function expandBoundsWithAabb(boundsMin, boundsMax, minPt, maxPt, mat) {
    for (var ix = 0; ix < 2; ix++) {
      var x = ix === 0 ? Number(minPt[0]) : Number(maxPt[0]);
      for (var iy = 0; iy < 2; iy++) {
        var y = iy === 0 ? Number(minPt[1]) : Number(maxPt[1]);
        for (var iz = 0; iz < 2; iz++) {
          var z = iz === 0 ? Number(minPt[2]) : Number(maxPt[2]);
          var wx = mat[0] * x + mat[4] * y + mat[8] * z + mat[12];
          var wy = mat[1] * x + mat[5] * y + mat[9] * z + mat[13];
          var wz = mat[2] * x + mat[6] * y + mat[10] * z + mat[14];
          if (wx < boundsMin[0]) boundsMin[0] = wx;
          if (wy < boundsMin[1]) boundsMin[1] = wy;
          if (wz < boundsMin[2]) boundsMin[2] = wz;
          if (wx > boundsMax[0]) boundsMax[0] = wx;
          if (wy > boundsMax[1]) boundsMax[1] = wy;
          if (wz > boundsMax[2]) boundsMax[2] = wz;
        }
      }
    }
  }

  function parseGlbChunks(arrayBuffer) {
    if (!(arrayBuffer instanceof ArrayBuffer) || arrayBuffer.byteLength < 28) {
      throw new Error('ElevatorLoader: Invalid or truncated GLB buffer');
    }
    var dv = new DataView(arrayBuffer);
    if (dv.getUint32(0, true) !== GLB_MAGIC || dv.getUint32(4, true) !== 2) {
      throw new Error('ElevatorLoader: Invalid GLB header (expected glTF 2.0 binary)');
    }
    var totalLength = Math.min(dv.getUint32(8, true), arrayBuffer.byteLength);
    var gltf = null;
    var binBytes = null;
    var offset = 12;

    while (offset + 8 <= totalLength) {
      var chunkLen = dv.getUint32(offset, true);
      var chunkType = dv.getUint32(offset + 4, true);
      var dataStart = offset + 8;
      if (dataStart + chunkLen > arrayBuffer.byteLength) {
        throw new Error('ElevatorLoader: Truncated GLB chunk');
      }
      if (chunkType === CHUNK_JSON) {
        var jsonText = new TextDecoder('utf-8').decode(new Uint8Array(arrayBuffer, dataStart, chunkLen));
        gltf = JSON.parse(jsonText);
      } else if (chunkType === CHUNK_BIN) {
        binBytes = new Uint8Array(arrayBuffer, dataStart, chunkLen);
      }
      offset = dataStart + chunkLen;
    }

    if (!gltf || !binBytes) {
      throw new Error('ElevatorLoader: Missing JSON or BIN chunk in GLB');
    }
    return { gltf: gltf, binBytes: binBytes, byteLength: arrayBuffer.byteLength };
  }

  function getAccessorSlice(gltf, binBytes, accIdx) {
    var acc = gltf.accessors[accIdx];
    var bv = gltf.bufferViews[acc.bufferView];
    var compBytes = COMPONENT_BYTES[acc.componentType];
    var numComps = TYPE_COMPONENTS[acc.type];
    var elemBytes = compBytes * numComps;
    var stride = bv.byteStride || 0;
    var start = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    var byteLength = stride > 0
      ? (acc.count > 0 ? (acc.count - 1) * stride + elemBytes : 0)
      : acc.count * elemBytes;
    var data = new Uint8Array(binBytes.buffer, binBytes.byteOffset + start, byteLength);
    return {
      accessor: acc,
      data: data,
      numComps: numComps,
      stride: stride,
      componentType: acc.componentType,
      normalized: Boolean(acc.normalized),
      count: acc.count,
    };
  }

  function resolveWrapMode(gl, wrapVal, fallbackClamp) {
    if (typeof wrapVal === 'number') {
      return wrapVal;
    }
    if (typeof wrapVal === 'string') {
      var u = wrapVal.toUpperCase();
      if (u === 'CLAMP_TO_EDGE' || u === 'CLAMP') return gl.CLAMP_TO_EDGE;
      if (u === 'MIRRORED_REPEAT' || u === 'MIRRORED') return gl.MIRRORED_REPEAT;
      if (u === 'REPEAT') return gl.REPEAT;
    }
    return fallbackClamp ? gl.CLAMP_TO_EDGE : gl.REPEAT;
  }

  function createSolidTexture(gl, r, g, b, a) {
    var alpha = (a === undefined || a === null) ? 255 : a;
    var tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.RGBA,
      1,
      1,
      0,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      new Uint8Array([r & 255, g & 255, b & 255, alpha & 255])
    );
    gl.bindTexture(gl.TEXTURE_2D, null);

    var disposed = false;
    return {
      tex: tex,
      width: 1,
      height: 1,
      byteLength: 4,
      vramBytes: 4,
      dispose: function () {
        if (disposed) return;
        disposed = true;
        gl.deleteTexture(tex);
      },
    };
  }

  async function decodeImageBlobToTexture(gl, blob, opts) {
    var options = opts || {};
    var flipY = Boolean(options.flipY);
    var genMip = options.mipmaps !== undefined ? Boolean(options.mipmaps) : true;
    var fallbackClamp = Boolean(options.clamp);
    var wrapS = resolveWrapMode(gl, options.wrapS, fallbackClamp);
    var wrapT = resolveWrapMode(gl, options.wrapT, fallbackClamp);

    var source = null;
    var width = 1;
    var height = 1;
    var isBitmap = false;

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
      var objUrl = URL.createObjectURL(blob);
      try {
        source = await new Promise(function (resolve, reject) {
          var img = new Image();
          img.onload = function () { resolve(img); };
          img.onerror = reject;
          img.src = objUrl;
        });
        width = source.naturalWidth || source.width || 1;
        height = source.naturalHeight || source.height || 1;
      } finally {
        URL.revokeObjectURL(objUrl);
      }
    }

    var tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, isBitmap ? false : flipY);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapS);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrapT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);

    // Raw RGBA8 upload (no browser colorSpaceConversion); shaders decode sRGB on baseColor/emissive only.
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);

    if (genMip) {
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      var extAniso =
        gl.getExtension('EXT_texture_filter_anisotropic') ||
        gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
      if (extAniso) {
        var maxA = gl.getParameter(extAniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 4;
        gl.texParameterf(gl.TEXTURE_2D, extAniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, maxA));
      }
    } else {
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    }

    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.bindTexture(gl.TEXTURE_2D, null);
    if (isBitmap && typeof source.close === 'function') {
      source.close();
    }

    var mipFactor = genMip ? 1.334 : 1.0;
    var vramBytes = Math.round(width * height * 4 * mipFactor);
    var disposed = false;

    return {
      tex: tex,
      width: width,
      height: height,
      byteLength: blob.size || 0,
      vramBytes: vramBytes,
      dispose: function () {
        if (disposed) return;
        disposed = true;
        gl.deleteTexture(tex);
      },
    };
  }

  async function loadExternalTexture(gl, url, opts) {
    var resp = await fetch(url, { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error('ElevatorLoader: Failed to fetch texture ' + url + ' (HTTP ' + resp.status + ')');
    }
    var blob = await resp.blob();
    var res = await decodeImageBlobToTexture(gl, blob, opts);
    res.byteLength = blob.size || 0;
    res.url = url;
    return res;
  }

  async function loadGlbFromBuffer(gl, arrayBuffer, url) {
    var parsed = parseGlbChunks(arrayBuffer);
    var gltf = parsed.gltf;
    var binBytes = parsed.binBytes;
    var byteLength = parsed.byteLength;

    var ownedTextures = [];
    var embeddedTextures = [];
    var textureVramBytes = 0;

    // Collect preferred sampler wrap modes per image index if specified in gltf.textures/samplers
    var imageWrapOpts = {};
    var gltfTextures = gltf.textures || [];
    var gltfSamplers = gltf.samplers || [];
    for (var ti = 0; ti < gltfTextures.length; ti++) {
      var td = gltfTextures[ti];
      if (td && td.source !== undefined && td.sampler !== undefined && gltfSamplers[td.sampler]) {
        var smp = gltfSamplers[td.sampler];
        imageWrapOpts[td.source] = {
          wrapS: smp.wrapS !== undefined ? smp.wrapS : gl.REPEAT,
          wrapT: smp.wrapT !== undefined ? smp.wrapT : gl.REPEAT,
        };
      }
    }

    var gltfImages = gltf.images || [];
    for (var i = 0; i < gltfImages.length; i++) {
      var imgDef = gltfImages[i];
      if (imgDef.bufferView !== undefined) {
        var bv = gltf.bufferViews[imgDef.bufferView];
        var slice = new Uint8Array(binBytes.buffer, binBytes.byteOffset + (bv.byteOffset || 0), bv.byteLength);
        var blob = new Blob([slice], { type: imgDef.mimeType || 'image/png' });
        var wOpt = imageWrapOpts[i] || {};
        var texObj = await decodeImageBlobToTexture(gl, blob, {
          flipY: false,
          mipmaps: true,
          wrapS: wOpt.wrapS !== undefined ? wOpt.wrapS : gl.REPEAT,
          wrapT: wOpt.wrapT !== undefined ? wOpt.wrapT : gl.REPEAT,
        });
        texObj.name = imgDef.name || ('img_' + i);
        embeddedTextures.push(texObj);
        ownedTextures.push(texObj.tex);
        textureVramBytes += texObj.vramBytes;
      } else {
        embeddedTextures.push(null);
      }
    }

    var fallbackWhite = createSolidTexture(gl, 255, 255, 255, 255);
    var fallbackMR = createSolidTexture(gl, 255, 184, 15, 255);
    var fallbackNorm = createSolidTexture(gl, 128, 128, 255, 255);
    var fallbackBlack = createSolidTexture(gl, 0, 0, 0, 255);
    ownedTextures.push(fallbackWhite.tex, fallbackMR.tex, fallbackNorm.tex, fallbackBlack.tex);
    textureVramBytes += 16;

    function getGltfTex(texInfo, fallbackObj) {
      if (!texInfo || texInfo.index === undefined) {
        return { tex: fallbackObj.tex, present: false };
      }
      var tDef = gltf.textures && gltf.textures[texInfo.index];
      if (!tDef || tDef.source === undefined) {
        return { tex: fallbackObj.tex, present: false };
      }
      var imgObj = embeddedTextures[tDef.source];
      if (!imgObj || !imgObj.tex) {
        return { tex: fallbackObj.tex, present: false };
      }
      return { tex: imgObj.tex, present: true, name: imgObj.name };
    }

    // Traverse glTF node hierarchy so per-primitive nodeMatrix (matrix or TRS) is always preserved
    var nodes = gltf.nodes || [];
    var parentOf = new Array(nodes.length).fill(-1);
    for (var ni = 0; ni < nodes.length; ni++) {
      var children = nodes[ni].children || [];
      for (var ci = 0; ci < children.length; ci++) {
        parentOf[children[ci]] = ni;
      }
    }
    var worldMats = new Array(nodes.length);
    function evalNode(idx) {
      if (worldMats[idx]) return worldMats[idx];
      var n = nodes[idx];
      var local = n.matrix
        ? new Float32Array(n.matrix)
        : mat4FromTRS(n.translation, n.rotation, n.scale);
      worldMats[idx] = parentOf[idx] >= 0 ? mat4Mul(evalNode(parentOf[idx]), local) : local;
      return worldMats[idx];
    }
    for (var nj = 0; nj < nodes.length; nj++) {
      evalNode(nj);
    }

    var meshInstances = [];
    if (nodes.length > 0) {
      for (var nk = 0; nk < nodes.length; nk++) {
        if (nodes[nk].mesh !== undefined) {
          meshInstances.push({
            meshIdx: nodes[nk].mesh,
            nodeMatrix: worldMats[nk],
            nodeName: nodes[nk].name || ('node_' + nk),
          });
        }
      }
    }
    if (meshInstances.length === 0 && gltf.meshes) {
      for (var mi = 0; mi < gltf.meshes.length; mi++) {
        meshInstances.push({
          meshIdx: mi,
          nodeMatrix: mat4Identity(),
          nodeName: gltf.meshes[mi].name || ('mesh_' + mi),
        });
      }
    }

    var primitives = [];
    var totalVertices = 0;
    var totalTriangles = 0;
    var geometryGpuBytes = 0;
    var boundsMin = [Infinity, Infinity, Infinity];
    var boundsMax = [-Infinity, -Infinity, -Infinity];
    var hasBounds = false;

    for (var instIdx = 0; instIdx < meshInstances.length; instIdx++) {
      var inst = meshInstances[instIdx];
      var meshDef = gltf.meshes[inst.meshIdx];
      var primDefs = meshDef.primitives || [];

      for (var pi = 0; pi < primDefs.length; pi++) {
        var pdef = primDefs[pi];
        var attrs = pdef.attributes || {};
        var posSlice = getAccessorSlice(gltf, binBytes, attrs.POSITION);
        var hasIndices = pdef.indices !== undefined;
        var idxSlice = hasIndices ? getAccessorSlice(gltf, binBytes, pdef.indices) : null;

        var pAcc = posSlice.accessor;
        if (Array.isArray(pAcc.min) && Array.isArray(pAcc.max) && pAcc.min.length >= 3 && pAcc.max.length >= 3) {
          expandBoundsWithAabb(boundsMin, boundsMax, pAcc.min, pAcc.max, inst.nodeMatrix);
          hasBounds = true;
        }

        var vao = gl.createVertexArray();
        gl.bindVertexArray(vao);
        var vbos = [];

        function bindAttr(loc, name, comps, fallback4) {
          var accIdx = attrs[name];
          if (accIdx === undefined) {
            gl.disableVertexAttribArray(loc);
            if (comps === 4) gl.vertexAttrib4fv(loc, fallback4);
            else if (comps === 3) gl.vertexAttrib3fv(loc, fallback4.slice(0, 3));
            else if (comps === 2) gl.vertexAttrib2fv(loc, fallback4.slice(0, 2));
            else gl.vertexAttrib1f(loc, fallback4[0]);
            return false;
          }
          var sl = name === 'POSITION' ? posSlice : getAccessorSlice(gltf, binBytes, accIdx);
          var vbo = gl.createBuffer();
          vbos.push(vbo);
          gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
          gl.bufferData(gl.ARRAY_BUFFER, sl.data, gl.STATIC_DRAW);
          geometryGpuBytes += sl.data.byteLength;
          var isNorm = sl.normalized || (name === 'COLOR_0' && sl.componentType !== 5126);
          gl.enableVertexAttribArray(loc);
          gl.vertexAttribPointer(loc, sl.numComps, sl.componentType, isNorm, sl.stride, 0);
          return true;
        }

        bindAttr(0, 'POSITION', 3, [0, 0, 0, 1]);
        bindAttr(1, 'NORMAL', 3, [0, 0, 1, 0]);
        var hasTangent = bindAttr(2, 'TANGENT', 4, [1, 0, 0, 1]);
        var hasUv0 = bindAttr(3, 'TEXCOORD_0', 2, [0, 0, 0, 0]);
        var hasColor0 = bindAttr(4, 'COLOR_0', 4, [1, 1, 1, 1]);
        var hasPartId = bindAttr(5, '_PART_ID', 1, [0, 0, 0, 0]);

        gl.bindBuffer(gl.ARRAY_BUFFER, null);
        var ib = null;
        if (hasIndices) {
          ib = gl.createBuffer();
          gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
          gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idxSlice.data, gl.STATIC_DRAW);
          geometryGpuBytes += idxSlice.data.byteLength;
        }
        gl.bindVertexArray(null);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);

        var matDef = (pdef.material !== undefined && gltf.materials) ? (gltf.materials[pdef.material] || {}) : {};
        var pbr = matDef.pbrMetallicRoughness || {};
        var bc = getGltfTex(pbr.baseColorTexture, fallbackWhite);
        var mr = getGltfTex(pbr.metallicRoughnessTexture, fallbackMR);
        var nm = getGltfTex(matDef.normalTexture, fallbackNorm);
        var em = getGltfTex(matDef.emissiveTexture, fallbackBlack);

        var baseColorFactor = pbr.baseColorFactor ? pbr.baseColorFactor.slice(0, 4) : [1, 1, 1, 1];
        var metallicFactor = pbr.metallicFactor !== undefined ? Number(pbr.metallicFactor) : 1.0;
        var roughnessFactor = pbr.roughnessFactor !== undefined ? Number(pbr.roughnessFactor) : 1.0;
        var emissiveFactor = matDef.emissiveFactor ? matDef.emissiveFactor.slice(0, 3) : [0, 0, 0];
        var doubleSided = Boolean(matDef.doubleSided);
        var hasEmissiveFactor = emissiveFactor[0] > 0 || emissiveFactor[1] > 0 || emissiveFactor[2] > 0;
        var hasEmissive = Boolean(em.present || hasEmissiveFactor);
        var emissiveTex = em.present ? em.tex : (hasEmissiveFactor ? fallbackWhite.tex : fallbackBlack.tex);
        var materialName = matDef.name || ('mat_' + pi);

        var materialObj = {
          name: materialName,
          baseColorTex: bc.tex,
          hasBaseColorTex: bc.present,
          metalRoughTex: mr.tex,
          hasMetalRoughTex: mr.present,
          normalTex: nm.tex,
          hasNormalTex: nm.present,
          emissiveTex: emissiveTex,
          hasEmissive: hasEmissive,
          hasEmissiveTex: em.present,
          baseColorFactor: baseColorFactor,
          metallicFactor: metallicFactor,
          roughnessFactor: roughnessFactor,
          emissiveFactor: emissiveFactor,
          doubleSided: doubleSided,
        };

        var indexCount = hasIndices ? idxSlice.count : 0;
        var triCount = hasIndices ? Math.floor(indexCount / 3) : Math.floor(posSlice.count / 3);

        primitives.push({
          vao: vao,
          vbos: vbos,
          indexBuffer: ib,
          indexCount: indexCount,
          indexType: hasIndices ? idxSlice.componentType : 0,
          mode: pdef.mode !== undefined ? pdef.mode : gl.TRIANGLES,
          vertexCount: posSlice.count,
          triangleCount: triCount,
          nodeMatrix: inst.nodeMatrix,
          nodeName: inst.nodeName,
          materialName: materialName,
          material: materialObj,
          // Flat convenience aliases (backward-compatible with H2 renderer accessors)
          baseColorTex: bc.tex,
          hasBaseColorTex: bc.present,
          metalRoughTex: mr.tex,
          hasMetalRoughTex: mr.present,
          normalTex: nm.tex,
          hasNormalTex: nm.present,
          emissiveTex: emissiveTex,
          hasEmissive: hasEmissive,
          hasEmissiveTex: em.present,
          baseColorFactor: baseColorFactor,
          metallicFactor: metallicFactor,
          roughnessFactor: roughnessFactor,
          emissiveFactor: emissiveFactor,
          doubleSided: doubleSided,
          hasTangent: hasTangent,
          hasUv0: hasUv0,
          hasColor0: hasColor0,
          hasPartId: hasPartId,
        });

        totalVertices += posSlice.count;
        totalTriangles += triCount;
      }
    }

    if (!hasBounds) {
      boundsMin = [0, 0, 0];
      boundsMax = [0, 0, 0];
    }

    var embeddedImageCount = 0;
    for (var ei = 0; ei < embeddedTextures.length; ei++) {
      if (embeddedTextures[ei]) embeddedImageCount++;
    }

    var disposed = false;
    return {
      url: url || '',
      extras: gltf.extras || null,
      byteLength: byteLength,
      geometryGpuBytes: geometryGpuBytes,
      textureVramBytes: textureVramBytes,
      gpuBytes: geometryGpuBytes + textureVramBytes,
      vertexCount: totalVertices,
      triangleCount: totalTriangles,
      primitiveCount: primitives.length,
      embeddedImageCount: embeddedImageCount,
      primitives: primitives,
      bounds: { min: boundsMin, max: boundsMax },
      handleCounts: function () {
        if (disposed) {
          return { vaos: 0, buffers: 0, textures: 0 };
        }
        var bufs = 0;
        for (var k = 0; k < primitives.length; k++) {
          bufs += primitives[k].vbos.length + (primitives[k].indexBuffer ? 1 : 0);
        }
        return {
          vaos: primitives.length,
          buffers: bufs,
          textures: ownedTextures.length,
        };
      },
      dispose: function () {
        if (disposed) return;
        disposed = true;
        for (var k = 0; k < primitives.length; k++) {
          gl.deleteVertexArray(primitives[k].vao);
          for (var b = 0; b < primitives[k].vbos.length; b++) {
            gl.deleteBuffer(primitives[k].vbos[b]);
          }
          if (primitives[k].indexBuffer) {
            gl.deleteBuffer(primitives[k].indexBuffer);
          }
        }
        for (var t = 0; t < ownedTextures.length; t++) {
          gl.deleteTexture(ownedTextures[t]);
        }
        primitives.length = 0;
        ownedTextures.length = 0;
      },
    };
  }

  async function loadGlb(gl, url) {
    var resp = await fetch(url, { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error('ElevatorLoader: Failed to fetch GLB ' + url + ' (HTTP ' + resp.status + ')');
    }
    var buf = await resp.arrayBuffer();
    return loadGlbFromBuffer(gl, buf, url);
  }

  return {
    loadGlb: loadGlb,
    loadGlbFromBuffer: loadGlbFromBuffer,
    loadExternalTexture: loadExternalTexture,
    createSolidTexture: createSolidTexture,
    mat4Identity: mat4Identity,
    mat4Mul: mat4Mul,
  };
});
