/**
 * Starfire Experiment H5e (Optimization B) — Off-Main-Thread Web Worker GLB Parser
 * & Parallel Embedded PBR ImageBitmap Decoder.
 *
 * Runs strictly inside a Dedicated Worker (no DOM / WebGL access):
 *   1. Receives `{ id, url, buffer }` (zero-copy Transferable `ArrayBuffer`).
 *   2. Parses glTF 2.0 binary (GLB) header, JSON chunk (`TextDecoder` + `JSON.parse`), and BIN chunk.
 *   3. Traverses glTF node hierarchy (`matrix` or TRS) to compute exact per-node `worldMats` & AABB.
 *   4. Slices every primitive's vertex attribute buffers (locations 0..5) and index buffer into
 *      standalone zero-copy transferable `ArrayBuffer`s matching `ElevatorH4bLoader` byte-for-byte.
 *   5. Decodes ALL embedded PBR images IN PARALLEL via `Promise.all(createImageBitmap(blob, {
 *        imageOrientation: 'none', premultiplyAlpha: 'none', colorSpaceConversion: 'none'
 *      }))` (with raw transferable `ArrayBuffer` + `mimeType` fallback if unavailable in Worker).
 *   6. Transfers all geometry `ArrayBuffer`s + decoded `ImageBitmap`s back via `self.postMessage`
 *      alongside `workerParseMs`, `workerImageDecodeMs`, `workerTotalMs`, `transferredBytes`,
 *      and `transferredBitmaps`.
 */
'use strict';

var GLB_MAGIC = 0x46546c67;
var CHUNK_JSON = 0x4e4f534a;
var CHUNK_BIN = 0x004e4942;

var GL_REPEAT = 10497;
var GL_TRIANGLES = 4;
var GL_FLOAT = 5126;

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

var ATTR_DEFS = [
  { loc: 0, name: 'POSITION', comps: 3, fallback: [0, 0, 0, 1] },
  { loc: 1, name: 'NORMAL', comps: 3, fallback: [0, 0, 1, 0] },
  { loc: 2, name: 'TANGENT', comps: 4, fallback: [1, 0, 0, 1] },
  { loc: 3, name: 'TEXCOORD_0', comps: 2, fallback: [0, 0, 0, 0] },
  { loc: 4, name: 'COLOR_0', comps: 4, fallback: [1, 1, 1, 1] },
  { loc: 5, name: '_PART_ID', comps: 1, fallback: [0, 0, 0, 0] },
];

function round3(v) {
  return Number((Number(v) || 0).toFixed(3));
}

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
    throw new Error('h5e_glb_worker: Invalid or truncated GLB buffer');
  }
  var dv = new DataView(arrayBuffer);
  if (dv.getUint32(0, true) !== GLB_MAGIC || dv.getUint32(4, true) !== 2) {
    throw new Error('h5e_glb_worker: Invalid GLB header (expected glTF 2.0 binary)');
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
      throw new Error('h5e_glb_worker: Truncated GLB chunk');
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
    throw new Error('h5e_glb_worker: Missing JSON or BIN chunk in GLB');
  }
  return { gltf: gltf, binBytes: binBytes, byteLength: arrayBuffer.byteLength };
}

function sliceAccessorBuffer(gltf, binBytes, accIdx) {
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
  var absStart = binBytes.byteOffset + start;
  var copyBuf = binBytes.buffer.slice(absStart, absStart + byteLength);
  return {
    accessor: acc,
    buffer: copyBuf,
    byteLength: copyBuf.byteLength,
    numComps: numComps,
    stride: stride,
    componentType: acc.componentType,
    normalized: Boolean(acc.normalized),
    count: acc.count,
  };
}

async function decodeEmbeddedImagesParallel(gltf, binBytes) {
  var tImg0 = performance.now();
  var imageWrapOpts = {};
  var gltfTextures = gltf.textures || [];
  var gltfSamplers = gltf.samplers || [];
  for (var ti = 0; ti < gltfTextures.length; ti++) {
    var td = gltfTextures[ti];
    if (td && td.source !== undefined && td.sampler !== undefined && gltfSamplers[td.sampler]) {
      var smp = gltfSamplers[td.sampler];
      imageWrapOpts[td.source] = {
        wrapS: smp.wrapS !== undefined ? smp.wrapS : GL_REPEAT,
        wrapT: smp.wrapT !== undefined ? smp.wrapT : GL_REPEAT,
      };
    }
  }

  var gltfImages = gltf.images || [];
  var tasks = [];
  for (var i = 0; i < gltfImages.length; i++) {
    (function (imgIdx, imgDef) {
      if (!imgDef || imgDef.bufferView === undefined) {
        tasks.push(Promise.resolve(null));
        return;
      }
      var bv = gltf.bufferViews[imgDef.bufferView];
      var absStart = binBytes.byteOffset + (bv.byteOffset || 0);
      var byteLen = bv.byteLength;
      var mimeType = imgDef.mimeType || 'image/png';
      var wOpt = imageWrapOpts[imgIdx] || {};
      var wrapS = wOpt.wrapS !== undefined ? wOpt.wrapS : GL_REPEAT;
      var wrapT = wOpt.wrapT !== undefined ? wOpt.wrapT : GL_REPEAT;
      var name = imgDef.name || ('img_' + imgIdx);

      var sliceView = new Uint8Array(binBytes.buffer, absStart, byteLen);
      var task = (async function () {
        if (typeof createImageBitmap === 'function') {
          try {
            var blob = new Blob([sliceView], { type: mimeType });
            var bitmap = await createImageBitmap(blob, {
              imageOrientation: 'none',
              premultiplyAlpha: 'none',
              colorSpaceConversion: 'none',
            });
            return {
              kind: 'bitmap',
              bitmap: bitmap,
              width: bitmap.width,
              height: bitmap.height,
              byteLength: byteLen,
              mimeType: mimeType,
              wrapS: wrapS,
              wrapT: wrapT,
              name: name,
            };
          } catch (_) {
            // Fall through to raw buffer transfer fallback
          }
        }
        var rawBuf = binBytes.buffer.slice(absStart, absStart + byteLen);
        return {
          kind: 'raw',
          rawBuffer: rawBuf,
          byteLength: rawBuf.byteLength,
          mimeType: mimeType,
          wrapS: wrapS,
          wrapT: wrapT,
          name: name,
        };
      })();
      tasks.push(task);
    })(i, gltfImages[i]);
  }

  var decodedImages = await Promise.all(tasks);
  var workerImageDecodeMs = round3(performance.now() - tImg0);
  return { decodedImages: decodedImages, workerImageDecodeMs: workerImageDecodeMs };
}

function getTexSourceIndex(gltf, texInfo) {
  if (!texInfo || texInfo.index === undefined) return -1;
  var tDef = gltf.textures && gltf.textures[texInfo.index];
  if (!tDef || tDef.source === undefined) return -1;
  return tDef.source;
}

async function parseGlbPayloadInWorker(arrayBuffer, url) {
  var tAll0 = performance.now();
  var tParse0 = performance.now();

  var parsed = parseGlbChunks(arrayBuffer);
  var gltf = parsed.gltf;
  var binBytes = parsed.binBytes;
  var byteLength = parsed.byteLength;

  // Kick off parallel embedded image decoding IMMEDIATELY while CPU slices geometry buffers!
  var imageDecodePromise = decodeEmbeddedImagesParallel(gltf, binBytes);

  // Node hierarchy traversal (identical to ElevatorH4bLoader)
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

  var transferables = [];
  var transferredBytes = 0;
  var primitives = [];
  var totalVertices = 0;
  var totalTriangles = 0;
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
      var posSlice = sliceAccessorBuffer(gltf, binBytes, attrs.POSITION);
      var hasIndices = pdef.indices !== undefined;
      var idxSlice = hasIndices ? sliceAccessorBuffer(gltf, binBytes, pdef.indices) : null;

      var pAcc = posSlice.accessor;
      if (Array.isArray(pAcc.min) && Array.isArray(pAcc.max) && pAcc.min.length >= 3 && pAcc.max.length >= 3) {
        expandBoundsWithAabb(boundsMin, boundsMax, pAcc.min, pAcc.max, inst.nodeMatrix);
        hasBounds = true;
      }

      var attrPayloads = [];
      for (var ai = 0; ai < ATTR_DEFS.length; ai++) {
        var ad = ATTR_DEFS[ai];
        var accIdx = attrs[ad.name];
        if (accIdx === undefined) {
          attrPayloads.push({
            loc: ad.loc,
            name: ad.name,
            present: false,
            buffer: null,
            byteLength: 0,
            size: ad.comps,
            type: GL_FLOAT,
            normalized: false,
            stride: 0,
            fallback: ad.fallback.slice(0, 4),
          });
        } else {
          var sl = ad.name === 'POSITION' ? posSlice : sliceAccessorBuffer(gltf, binBytes, accIdx);
          var isNorm = sl.normalized || (ad.name === 'COLOR_0' && sl.componentType !== GL_FLOAT);
          transferables.push(sl.buffer);
          transferredBytes += sl.byteLength;
          attrPayloads.push({
            loc: ad.loc,
            name: ad.name,
            present: true,
            buffer: sl.buffer,
            byteLength: sl.byteLength,
            size: sl.numComps,
            type: sl.componentType,
            normalized: isNorm,
            stride: sl.stride,
            fallback: ad.fallback.slice(0, 4),
          });
        }
      }

      var indexPayload = null;
      if (hasIndices && idxSlice) {
        transferables.push(idxSlice.buffer);
        transferredBytes += idxSlice.byteLength;
        indexPayload = {
          present: true,
          buffer: idxSlice.buffer,
          byteLength: idxSlice.byteLength,
          count: idxSlice.count,
          componentType: idxSlice.componentType,
        };
      }

      var matDef = (pdef.material !== undefined && gltf.materials) ? (gltf.materials[pdef.material] || {}) : {};
      var pbr = matDef.pbrMetallicRoughness || {};
      var baseColorFactor = pbr.baseColorFactor ? pbr.baseColorFactor.slice(0, 4) : [1, 1, 1, 1];
      var metallicFactor = pbr.metallicFactor !== undefined ? Number(pbr.metallicFactor) : 1.0;
      var roughnessFactor = pbr.roughnessFactor !== undefined ? Number(pbr.roughnessFactor) : 1.0;
      var emissiveFactor = matDef.emissiveFactor ? matDef.emissiveFactor.slice(0, 3) : [0, 0, 0];

      var indexCount = hasIndices && idxSlice ? idxSlice.count : 0;
      var triCount = hasIndices ? Math.floor(indexCount / 3) : Math.floor(posSlice.count / 3);

      // Clone nodeMatrix into its own transferable Float32Array
      var nmCopy = new Float32Array(inst.nodeMatrix);
      transferables.push(nmCopy.buffer);
      transferredBytes += nmCopy.byteLength;

      primitives.push({
        attrs: attrPayloads,
        indices: indexPayload,
        mode: pdef.mode !== undefined ? pdef.mode : GL_TRIANGLES,
        vertexCount: posSlice.count,
        triangleCount: triCount,
        nodeMatrix: nmCopy,
        nodeName: inst.nodeName,
        material: {
          name: matDef.name || ('mat_' + pi),
          baseColorSource: getTexSourceIndex(gltf, pbr.baseColorTexture),
          metalRoughSource: getTexSourceIndex(gltf, pbr.metallicRoughnessTexture),
          normalSource: getTexSourceIndex(gltf, matDef.normalTexture),
          emissiveSource: getTexSourceIndex(gltf, matDef.emissiveTexture),
          baseColorFactor: baseColorFactor,
          metallicFactor: metallicFactor,
          roughnessFactor: roughnessFactor,
          emissiveFactor: emissiveFactor,
          doubleSided: Boolean(matDef.doubleSided),
        },
      });

      totalVertices += posSlice.count;
      totalTriangles += triCount;
    }
  }

  if (!hasBounds) {
    boundsMin = [0, 0, 0];
    boundsMax = [0, 0, 0];
  }

  var workerParseMs = round3(performance.now() - tParse0);
  var imgRes = await imageDecodePromise;
  var decodedImages = imgRes.decodedImages;
  var transferredBitmaps = 0;

  for (var di = 0; di < decodedImages.length; di++) {
    var img = decodedImages[di];
    if (!img) continue;
    if (img.kind === 'bitmap' && img.bitmap) {
      transferables.push(img.bitmap);
      transferredBitmaps++;
    } else if (img.kind === 'raw' && img.rawBuffer) {
      transferables.push(img.rawBuffer);
      transferredBytes += img.rawBuffer.byteLength;
    }
  }

  var workerTotalMs = round3(performance.now() - tAll0);

  return {
    payload: {
      url: url || '',
      extras: gltf.extras || null,
      byteLength: byteLength,
      vertexCount: totalVertices,
      triangleCount: totalTriangles,
      bounds: { min: boundsMin, max: boundsMax },
      images: decodedImages,
      primitives: primitives,
      workerParseMs: workerParseMs,
      workerImageDecodeMs: imgRes.workerImageDecodeMs,
      workerTotalMs: workerTotalMs,
      transferredBytes: transferredBytes,
      transferredBitmaps: transferredBitmaps,
    },
    transferables: transferables,
  };
}

if (typeof self !== 'undefined' && typeof self.postMessage === 'function') {
  self.onmessage = async function (ev) {
    var data = ev && ev.data ? ev.data : {};
    var id = data.id;
    try {
      var res = await parseGlbPayloadInWorker(data.buffer, data.url);
      self.postMessage(
        {
          id: id,
          ok: true,
          payload: res.payload,
        },
        res.transferables
      );
    } catch (err) {
      self.postMessage({
        id: id,
        ok: false,
        error: String(err && err.message ? err.message : err),
      });
    }
  };
}
