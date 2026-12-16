/**
 * Starfire Experiment H5e (Optimization B) — Lazy Web Worker GLB Pool Client &
 * Exact `ElevatorH4bLoader`-Compatible WebGL2 Asset Uploader.
 *
 * Exposes `window.H5eGlbWorkerClient` (and CommonJS `module.exports`).
 *
 * Engineering Invariants:
 *   1. ZERO Workers spawned during Tier 0 / Tier 1 cold boot (`activeWorkerCount === 0` until
 *      the first GLB parse is requested on Tier 2 / Tier 3!).
 *   2. Zero-copy Transferable `ArrayBuffer` sent to Worker; zero-copy geometry `ArrayBuffer`s +
 *      `ImageBitmap`s transferred back to main thread for fast WebGL2 buffer/texture upload.
 *   3. Produces an `assetObj` 100% API-identical to `ElevatorH4bLoader.loadGlbFromBuffer`
 *      (`primitives`, `bounds`, `attrBindings`, `material`, flat aliases, `setupInstancedVaos`,
 *      `handleCounts`, `dispose`).
 *   4. Measures BOTH `mainThreadBlockingMs` (main-thread postMessage prep + WebGL2 uploads) AND
 *      `workerBackgroundWallMs` / `bitmapDecodeWorkerWallMs` (off-main-thread Worker work).
 *   5. Supports `?worker=0` or `simulateWorkerFailure: true` for clean A/B benchmarking and
 *      graceful fallback to `ElevatorH4bLoader.loadGlbFromBuffer` (`workerFallbackUsed = true`).
 *   6. `dispose()` calls `worker.terminate()` on every pooled worker (`activeWorkerCount === 0`).
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H5eGlbWorkerClient = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function resolveWrapMode(gl, wrapVal) {
    if (typeof wrapVal === 'number') return wrapVal;
    return gl.REPEAT;
  }

  async function uploadBitmapOrRawToTexture(gl, imgPayload) {
    var source = null;
    var width = 1;
    var height = 1;
    var isBitmap = false;
    var wrapS = resolveWrapMode(gl, imgPayload.wrapS);
    var wrapT = resolveWrapMode(gl, imgPayload.wrapT);

    if (imgPayload.kind === 'bitmap' && imgPayload.bitmap) {
      source = imgPayload.bitmap;
      width = source.width || imgPayload.width || 1;
      height = source.height || imgPayload.height || 1;
      isBitmap = true;
    } else if (imgPayload.rawBuffer) {
      var blob = new Blob([imgPayload.rawBuffer], { type: imgPayload.mimeType || 'image/png' });
      if (typeof createImageBitmap === 'function') {
        try {
          source = await createImageBitmap(blob, {
            imageOrientation: 'none',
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
    }

    var tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapS);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrapT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);

    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);

    var extAniso =
      gl.getExtension('EXT_texture_filter_anisotropic') ||
      gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
    if (extAniso) {
      var maxA = gl.getParameter(extAniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 4;
      gl.texParameterf(gl.TEXTURE_2D, extAniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, maxA));
    }

    gl.bindTexture(gl.TEXTURE_2D, null);
    if (isBitmap && source && typeof source.close === 'function') {
      try { source.close(); } catch (_) {}
    }

    var vramBytes = Math.round(width * height * 4 * 1.334);
    var disposed = false;
    return {
      tex: tex,
      width: width,
      height: height,
      byteLength: imgPayload.byteLength || 0,
      vramBytes: vramBytes,
      name: imgPayload.name || 'img',
      dispose: function () {
        if (disposed) return;
        disposed = true;
        gl.deleteTexture(tex);
      },
    };
  }

  /**
   * Upload a Worker-parsed GLB payload into WebGL2 buffers/textures/VAOs, producing an `assetObj`
   * 100% API-identical to `ElevatorH4bLoader.loadGlbFromBuffer`.
   */
  async function uploadWorkerParsedGlb(gl, payload, url) {
    var loader = root.ElevatorH4bLoader;
    if (!loader) {
      throw new Error('H5eGlbWorkerClient.uploadWorkerParsedGlb: window.ElevatorH4bLoader is required');
    }

    var ownedTextures = [];
    var embeddedTextures = [];
    var textureVramBytes = 0;

    var imgPayloads = payload.images || [];
    for (var i = 0; i < imgPayloads.length; i++) {
      var ip = imgPayloads[i];
      if (ip) {
        var texObj = await uploadBitmapOrRawToTexture(gl, ip);
        embeddedTextures.push(texObj);
        ownedTextures.push(texObj.tex);
        textureVramBytes += texObj.vramBytes;
      } else {
        embeddedTextures.push(null);
      }
    }

    var fallbackWhite = loader.createSolidTexture(gl, 255, 255, 255, 255);
    var fallbackMR = loader.createSolidTexture(gl, 255, 184, 15, 255);
    var fallbackNorm = loader.createSolidTexture(gl, 128, 128, 255, 255);
    var fallbackBlack = loader.createSolidTexture(gl, 0, 0, 0, 255);
    ownedTextures.push(fallbackWhite.tex, fallbackMR.tex, fallbackNorm.tex, fallbackBlack.tex);
    textureVramBytes += 16;

    function resolveTex(srcIdx, fallbackObj) {
      if (typeof srcIdx !== 'number' || srcIdx < 0) {
        return { tex: fallbackObj.tex, present: false };
      }
      var imgObj = embeddedTextures[srcIdx];
      if (!imgObj || !imgObj.tex) {
        return { tex: fallbackObj.tex, present: false };
      }
      return { tex: imgObj.tex, present: true, name: imgObj.name };
    }

    var primitives = [];
    var geometryGpuBytes = 0;
    var pPayloads = payload.primitives || [];

    for (var pi = 0; pi < pPayloads.length; pi++) {
      var pp = pPayloads[pi];
      var vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      var vbos = [];
      var attrBindings = [];
      var hasTangent = false;
      var hasUv0 = false;
      var hasColor0 = false;
      var hasPartId = false;

      for (var ai = 0; ai < pp.attrs.length; ai++) {
        var ap = pp.attrs[ai];
        if (!ap.present || !ap.buffer) {
          gl.disableVertexAttribArray(ap.loc);
          gl.vertexAttribDivisor(ap.loc, 0);
          if (ap.size === 4) gl.vertexAttrib4fv(ap.loc, ap.fallback);
          else if (ap.size === 3) gl.vertexAttrib3fv(ap.loc, ap.fallback.slice(0, 3));
          else if (ap.size === 2) gl.vertexAttrib2fv(ap.loc, ap.fallback.slice(0, 2));
          else gl.vertexAttrib1f(ap.loc, ap.fallback[0]);
          attrBindings.push({
            loc: ap.loc,
            name: ap.name,
            present: false,
            vbo: null,
            size: ap.size,
            type: gl.FLOAT,
            normalized: false,
            stride: 0,
            offset: 0,
            fallback: ap.fallback.slice(0, 4),
          });
        } else {
          var vbo = gl.createBuffer();
          vbos.push(vbo);
          gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
          gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(ap.buffer), gl.STATIC_DRAW);
          geometryGpuBytes += ap.byteLength;
          gl.enableVertexAttribArray(ap.loc);
          gl.vertexAttribPointer(ap.loc, ap.size, ap.type, Boolean(ap.normalized), ap.stride, 0);
          gl.vertexAttribDivisor(ap.loc, 0);
          attrBindings.push({
            loc: ap.loc,
            name: ap.name,
            present: true,
            vbo: vbo,
            size: ap.size,
            type: ap.type,
            normalized: Boolean(ap.normalized),
            stride: ap.stride,
            offset: 0,
            fallback: ap.fallback.slice(0, 4),
          });
          if (ap.name === 'TANGENT') hasTangent = true;
          else if (ap.name === 'TEXCOORD_0') hasUv0 = true;
          else if (ap.name === 'COLOR_0') hasColor0 = true;
          else if (ap.name === '_PART_ID') hasPartId = true;
        }
      }

      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      var ib = null;
      var indexCount = 0;
      var indexType = 0;
      if (pp.indices && pp.indices.present && pp.indices.buffer) {
        ib = gl.createBuffer();
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint8Array(pp.indices.buffer), gl.STATIC_DRAW);
        geometryGpuBytes += pp.indices.byteLength;
        indexCount = pp.indices.count;
        indexType = pp.indices.componentType;
      }
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);

      var m = pp.material || {};
      var bc = resolveTex(m.baseColorSource, fallbackWhite);
      var mr = resolveTex(m.metalRoughSource, fallbackMR);
      var nm = resolveTex(m.normalSource, fallbackNorm);
      var em = resolveTex(m.emissiveSource, fallbackBlack);

      var baseColorFactor = m.baseColorFactor ? m.baseColorFactor.slice(0, 4) : [1, 1, 1, 1];
      var metallicFactor = m.metallicFactor !== undefined ? Number(m.metallicFactor) : 1.0;
      var roughnessFactor = m.roughnessFactor !== undefined ? Number(m.roughnessFactor) : 1.0;
      var emissiveFactor = m.emissiveFactor ? m.emissiveFactor.slice(0, 3) : [0, 0, 0];
      var doubleSided = Boolean(m.doubleSided);
      var hasEmissiveFactor = emissiveFactor[0] > 0 || emissiveFactor[1] > 0 || emissiveFactor[2] > 0;
      var hasEmissive = Boolean(em.present || hasEmissiveFactor);
      var emissiveTex = em.present ? em.tex : (hasEmissiveFactor ? fallbackWhite.tex : fallbackBlack.tex);
      var materialName = m.name || ('mat_' + pi);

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

      var nodeMatrix = (pp.nodeMatrix instanceof Float32Array)
        ? pp.nodeMatrix
        : new Float32Array(pp.nodeMatrix || loader.mat4Identity());

      var primObj = {
        vao: vao,
        vaoInstanced: null,
        instanceBuffer: null,
        instancedVaos: [],
        _instancedVaoMap: new Map(),
        _disposed: false,
        attrBindings: attrBindings,
        vbos: vbos,
        indexBuffer: ib,
        indexCount: indexCount,
        indexType: indexType,
        mode: pp.mode !== undefined ? pp.mode : gl.TRIANGLES,
        vertexCount: pp.vertexCount,
        triangleCount: pp.triangleCount,
        nodeMatrix: nodeMatrix,
        nodeName: pp.nodeName || ('node_' + pi),
        materialName: materialName,
        material: materialObj,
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
      };

      primObj.getInstancedVao = (function (pRef) {
        return function (instanceVbo, glOverride) {
          return loader.setupInstancedVao(glOverride || gl, pRef, instanceVbo);
        };
      })(primObj);

      primitives.push(primObj);
    }

    var embeddedImageCount = 0;
    for (var ei = 0; ei < embeddedTextures.length; ei++) {
      if (embeddedTextures[ei]) embeddedImageCount++;
    }

    var disposed = false;
    var assetObj = {
      url: url || payload.url || '',
      extras: payload.extras || null,
      byteLength: payload.byteLength || 0,
      geometryGpuBytes: geometryGpuBytes,
      textureVramBytes: textureVramBytes,
      gpuBytes: geometryGpuBytes + textureVramBytes,
      vertexCount: payload.vertexCount || 0,
      triangleCount: payload.triangleCount || 0,
      primitiveCount: primitives.length,
      embeddedImageCount: embeddedImageCount,
      primitives: primitives,
      bounds: {
        min: payload.bounds && payload.bounds.min ? payload.bounds.min.slice(0, 3) : [0, 0, 0],
        max: payload.bounds && payload.bounds.max ? payload.bounds.max.slice(0, 3) : [0, 0, 0],
      },
      decodedByWorker: true,
      setupInstancedVaos: function (instanceVbo, glOverride) {
        return loader.setupAssetInstancedVaos(glOverride || gl, assetObj, instanceVbo);
      },
      handleCounts: function () {
        if (disposed) {
          return { vaos: 0, baseVaos: 0, instancedVaos: 0, buffers: 0, textures: 0 };
        }
        var bufs = 0;
        var instVaoCount = 0;
        for (var k = 0; k < primitives.length; k++) {
          bufs += primitives[k].vbos.length + (primitives[k].indexBuffer ? 1 : 0);
          instVaoCount += primitives[k].instancedVaos ? primitives[k].instancedVaos.length : 0;
        }
        return {
          vaos: primitives.length + instVaoCount,
          baseVaos: primitives.length,
          instancedVaos: instVaoCount,
          buffers: bufs,
          textures: ownedTextures.length,
        };
      },
      dispose: function () {
        if (disposed) return;
        disposed = true;
        for (var k = 0; k < primitives.length; k++) {
          var p = primitives[k];
          p._disposed = true;
          gl.deleteVertexArray(p.vao);
          if (p.instancedVaos) {
            for (var iv = 0; iv < p.instancedVaos.length; iv++) {
              gl.deleteVertexArray(p.instancedVaos[iv]);
            }
            p.instancedVaos.length = 0;
          }
          if (p._instancedVaoMap) {
            p._instancedVaoMap.clear();
          }
          p.vaoInstanced = null;
          p.instanceBuffer = null;
          for (var b = 0; b < p.vbos.length; b++) {
            gl.deleteBuffer(p.vbos[b]);
          }
          if (p.indexBuffer) {
            gl.deleteBuffer(p.indexBuffer);
          }
        }
        for (var t = 0; t < ownedTextures.length; t++) {
          gl.deleteTexture(ownedTextures[t]);
        }
        primitives.length = 0;
        ownedTextures.length = 0;
      },
    };
    return assetObj;
  }

  class H5eGlbWorkerClient {
    constructor(opts) {
      var o = opts || {};
      var hc = (typeof navigator !== 'undefined' && typeof navigator.hardwareConcurrency === 'number')
        ? navigator.hardwareConcurrency
        : 2;
      this.workerUrl = o.workerUrl || '/exp_elevator_h5e/web/js/h5e_glb_worker.js';
      this.poolSize = (typeof o.poolSize === 'number' && o.poolSize >= 1)
        ? Math.min(8, Math.floor(o.poolSize))
        : Math.min(4, Math.max(2, hc));
      this.enabled = o.enabled !== false;
      this.simulateWorkerFailure = Boolean(o.simulateWorkerFailure);
      this.disposed = false;

      // Lazy pool: ZERO workers spawned until first GLB parse!
      this._workers = [];
      this._rrCursor = 0;
      this._nextReqId = 1;
      this._pending = new Map();

      this.stats = {
        workerEnabled: this.enabled,
        workerUsed: false,
        workerDecodeUsed: false,
        workerFallbackUsed: false,
        workerFallbackReason: this.enabled ? null : 'disabled_via_query_or_option',
        workerPoolSize: this.poolSize,
        workerDecodedAssetCount: 0,
        syncFallbackAssetCount: 0,
        totalMainThreadBlockingMs: 0,
        totalWorkerWallMs: 0,
        totalWorkerParseMs: 0,
        totalBitmapDecodeWorkerWallMs: 0,
        totalTransferredBytes: 0,
        totalTransferredBitmaps: 0,
        perAsset: [],
      };
    }

    getActiveWorkerCount() {
      return this._workers.length;
    }

    _ensurePool() {
      if (this.disposed) {
        throw new Error('H5eGlbWorkerClient: Cannot spawn worker pool after dispose');
      }
      if (this._workers.length > 0) return;
      if (typeof Worker !== 'function') {
        throw new Error('Web Worker API unavailable');
      }

      var self = this;
      for (var i = 0; i < this.poolSize; i++) {
        var w = new Worker(this.workerUrl);
        w.onmessage = function (ev) {
          var msg = ev && ev.data ? ev.data : {};
          var pending = self._pending.get(msg.id);
          if (!pending) return;
          self._pending.delete(msg.id);
          if (msg.ok) {
            pending.resolve(msg.payload);
          } else {
            pending.reject(new Error(msg.error || 'GLB Worker parse failed'));
          }
        };
        w.onerror = function (errEvt) {
          var errMsg = (errEvt && errEvt.message) ? errEvt.message : 'Worker runtime error';
          for (var entry of Array.from(self._pending.entries())) {
            if (entry[1].worker === w) {
              self._pending.delete(entry[0]);
              entry[1].reject(new Error(errMsg));
            }
          }
        };
        this._workers.push(w);
      }
    }

    _parseBufferInWorker(arrayBuffer, url) {
      this._ensurePool();
      var worker = this._workers[this._rrCursor % this._workers.length];
      this._rrCursor++;
      var id = this._nextReqId++;
      var self = this;

      return new Promise(function (resolve, reject) {
        self._pending.set(id, { resolve: resolve, reject: reject, worker: worker });
        // Zero-copy Transferable ArrayBuffer!
        worker.postMessage({ id: id, url: url || '', buffer: arrayBuffer }, [arrayBuffer]);
      });
    }

    async _fallbackSyncLoad(gl, arrayBuffer, url, reason) {
      var loader = root.ElevatorH4bLoader;
      if (!loader || typeof loader.loadGlbFromBuffer !== 'function') {
        throw new Error('H5eGlbWorkerClient: ElevatorH4bLoader.loadGlbFromBuffer unavailable for fallback');
      }
      var buf = arrayBuffer;
      if (!buf || buf.byteLength === 0) {
        // Buffer was already detached before a runtime worker failure; re-fetch cleanly
        var resp = await fetch(url, { cache: 'no-store' });
        if (!resp.ok) {
          throw new Error('H5eGlbWorkerClient fallback fetch failed for ' + url + ' (HTTP ' + resp.status + ')');
        }
        buf = await resp.arrayBuffer();
      }
      var t0 = performance.now();
      var asset = await loader.loadGlbFromBuffer(gl, buf, url);
      var mainMs = round3(performance.now() - t0);

      this.stats.workerFallbackUsed = true;
      this.stats.workerFallbackReason = reason || 'sync_fallback';
      this.stats.syncFallbackAssetCount++;
      this.stats.totalMainThreadBlockingMs = round3(this.stats.totalMainThreadBlockingMs + mainMs);
      var row = {
        url: url || '',
        bytes: asset ? (asset.byteLength || 0) : 0,
        workerUsed: false,
        fallbackReason: this.stats.workerFallbackReason,
        mainThreadBlockingMs: mainMs,
        workerWallMs: 0,
        workerParseMs: 0,
        bitmapDecodeWorkerWallMs: 0,
        transferredBytes: 0,
        transferredBitmaps: 0,
      };
      this.stats.perAsset.push(row);

      return { asset: asset, stats: row };
    }

    async loadGlbFromBuffer(gl, arrayBuffer, url, opts) {
      var o = opts || {};
      var useSyncOnly = (
        this.disposed ||
        !this.enabled ||
        this.simulateWorkerFailure ||
        Boolean(o.forceSyncFallback) ||
        typeof Worker !== 'function'
      );

      if (useSyncOnly) {
        var reason = !this.enabled
          ? 'disabled_via_worker_0'
          : (this.simulateWorkerFailure
            ? 'simulated_worker_failure'
            : (typeof Worker !== 'function' ? 'worker_api_unavailable' : 'force_sync_fallback'));
        return this._fallbackSyncLoad(gl, arrayBuffer, url, reason);
      }

      var origByteLen = arrayBuffer ? arrayBuffer.byteLength : 0;
      var tPrep0 = performance.now();
      var workerPromise = null;
      var prepMs = 0;

      try {
        workerPromise = this._parseBufferInWorker(arrayBuffer, url);
        prepMs = performance.now() - tPrep0;
      } catch (spawnErr) {
        return this._fallbackSyncLoad(
          gl,
          arrayBuffer,
          url,
          'worker_spawn_error: ' + String(spawnErr && spawnErr.message ? spawnErr.message : spawnErr)
        );
      }

      var payload = null;
      try {
        payload = await workerPromise;
      } catch (rtErr) {
        if (this.disposed) return { asset: null, stats: null };
        return this._fallbackSyncLoad(
          gl,
          null,
          url,
          'worker_runtime_error: ' + String(rtErr && rtErr.message ? rtErr.message : rtErr)
        );
      }

      if (this.disposed) {
        // Close any transferred ImageBitmaps cleanly if disposed mid-flight
        var imgs = (payload && payload.images) || [];
        for (var i = 0; i < imgs.length; i++) {
          if (imgs[i] && imgs[i].bitmap && typeof imgs[i].bitmap.close === 'function') {
            try { imgs[i].bitmap.close(); } catch (_) {}
          }
        }
        return { asset: null, stats: null };
      }

      var tUp0 = performance.now();
      var asset = await uploadWorkerParsedGlb(gl, payload, url);
      var uploadMs = performance.now() - tUp0;
      var mainThreadBlockingMs = round3(prepMs + uploadMs);

      var workerWallMs = round3(payload.workerTotalMs || 0);
      var workerParseMs = round3(payload.workerParseMs || 0);
      var bitmapDecodeMs = round3(payload.workerImageDecodeMs || 0);
      var transferredBytes = (payload.transferredBytes || 0) + origByteLen;
      var transferredBitmaps = payload.transferredBitmaps || 0;

      this.stats.workerUsed = true;
      this.stats.workerDecodeUsed = true;
      this.stats.workerDecodedAssetCount++;
      this.stats.totalMainThreadBlockingMs = round3(this.stats.totalMainThreadBlockingMs + mainThreadBlockingMs);
      this.stats.totalWorkerWallMs = round3(this.stats.totalWorkerWallMs + workerWallMs);
      this.stats.totalWorkerParseMs = round3(this.stats.totalWorkerParseMs + workerParseMs);
      this.stats.totalBitmapDecodeWorkerWallMs = round3(this.stats.totalBitmapDecodeWorkerWallMs + bitmapDecodeMs);
      this.stats.totalTransferredBytes += transferredBytes;
      this.stats.totalTransferredBitmaps += transferredBitmaps;

      var row = {
        url: url || '',
        bytes: origByteLen,
        workerUsed: true,
        fallbackReason: null,
        mainThreadBlockingMs: mainThreadBlockingMs,
        workerWallMs: workerWallMs,
        workerParseMs: workerParseMs,
        bitmapDecodeWorkerWallMs: bitmapDecodeMs,
        transferredBytes: transferredBytes,
        transferredBitmaps: transferredBitmaps,
      };
      this.stats.perAsset.push(row);

      return { asset: asset, stats: row };
    }

    getTelemetry() {
      return {
        workerEnabled: Boolean(this.enabled),
        workerUsed: Boolean(this.stats.workerUsed),
        workerDecodeUsed: Boolean(this.stats.workerDecodeUsed),
        workerFallbackUsed: Boolean(this.stats.workerFallbackUsed),
        workerFallbackReason: this.stats.workerFallbackReason,
        workerPoolSize: this.poolSize,
        activeWorkerCount: this._workers.length,
        workerDecodedAssetCount: this.stats.workerDecodedAssetCount,
        syncFallbackAssetCount: this.stats.syncFallbackAssetCount,
        glbParseMainThreadBlockingMs: this.stats.totalMainThreadBlockingMs,
        glbParseWorkerWallMs: this.stats.totalWorkerWallMs,
        glbParseWorkerCpuParseMs: this.stats.totalWorkerParseMs,
        bitmapDecodeWorkerWallMs: this.stats.totalBitmapDecodeWorkerWallMs,
        workerTransferredBytes: this.stats.totalTransferredBytes,
        workerTransferredBitmaps: this.stats.totalTransferredBitmaps,
        perAsset: this.stats.perAsset.map(function (r) { return Object.assign({}, r); }),
      };
    }

    dispose() {
      if (this.disposed) {
        return { terminatedWorkers: 0, activeWorkerCount: 0 };
      }
      this.disposed = true;
      for (var entry of this._pending.values()) {
        try { entry.reject(new Error('H5eGlbWorkerClient disposed')); } catch (_) {}
      }
      this._pending.clear();

      var terminated = 0;
      for (var i = 0; i < this._workers.length; i++) {
        try {
          this._workers[i].terminate();
          terminated++;
        } catch (_) {}
      }
      this._workers.length = 0;
      return {
        terminatedWorkers: terminated,
        activeWorkerCount: 0,
      };
    }
  }

  H5eGlbWorkerClient.uploadWorkerParsedGlb = uploadWorkerParsedGlb;
  return H5eGlbWorkerClient;
});
