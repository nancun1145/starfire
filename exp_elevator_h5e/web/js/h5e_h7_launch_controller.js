/**
 * Starfire Experiment H5e (Goal 2) — H7 Tight-ROI Coastal Climber Launch Controller.
 *
 * Exposes `window.H5eH7LaunchController` (and CommonJS `module.exports`).
 *
 * Strict Engineering Invariants:
 *   1. ZERO downloads & ZERO WebGL2 textures on boot or static Tier 0 entry
 *      (`h7DownloadBytes === 0`, `dynamicTexHandles === 0`, `activeTextureUnitsUsed === 1`).
 *   2. On-demand zero-copy loading directly from read-only `/exp_elevator_h7/deliverables/roi_layers/`:
 *        - Shot 1 (`coast_establishing`): `624,458 B` ROI PNGs + `58,666 B` manifest (81 climber, 43 shadow, 36 refl)
 *        - Shot 2 (`coast_waterline_upward`): `1,005,077 B` ROI PNGs + `47,460 B` manifest (66 climber, 41 shadow, 0 refl)
 *      NEVER downloads ANY orbital GLBs (`orbitalGlbDownloadBytes === 0`)!
 *   3. Reusable GPU pool of AT MOST 3 WebGL2 textures (`_reflTex`, `_shadowTex`, `_climberTex`),
 *      uploaded with `UNPACK_FLIP_Y_WEBGL = false`, `UNPACK_PREMULTIPLY_ALPHA_WEBGL = false`,
 *      `NEAREST`, `CLAMP_TO_EDGE` for exact integer `texelFetch` matching H7 Python compositor!
 *   4. `releaseDynamicGpuResources()` immediately calls `gl.deleteTexture` on all 3 textures and
 *      closes every cached `ImageBitmap` (`dynamicTexHandles -> 0`, `dynamicVramBytes -> 0`) when
 *      dynamic layer is disabled, playback resets/stops, user leaves Tier 0, or `dispose()` runs!
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H5eH7LaunchController = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  var DEFAULT_H7_PREFIX = '/exp_elevator_h7';
  var DEFAULT_SHOT_MANIFESTS = Object.freeze({
    coast_establishing: {
      h7ShotKey: 'shot1',
      manifestUrl: '/exp_elevator_h7/deliverables/roi_layers/shot1/roi_manifest.json',
      expectedRoiBytes: 624458,
      expectedManifestBytes: 58666,
    },
    coast_waterline_upward: {
      h7ShotKey: 'shot2',
      manifestUrl: '/exp_elevator_h7/deliverables/roi_layers/shot2/roi_manifest.json',
      expectedRoiBytes: 1005077,
      expectedManifestBytes: 47460,
    },
  });

  var KEYFRAMES = Object.freeze([0, 15, 36, 42, 56, 75]);

  function normalizeShotId(raw) {
    var s = String(raw || '').trim().toLowerCase();
    if (s === 'coast_waterline_upward' || s === 'shot2' || s === '2' || s === 'upward' || s === 'waterline') {
      return 'coast_waterline_upward';
    }
    return 'coast_establishing';
  }

  function clampInt(v, lo, hi) {
    var n = Math.floor(Number(v) || 0);
    if (n < lo) return lo;
    if (n > hi) return hi;
    return n;
  }

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function joinH7Url(prefix, relFile) {
    var f = String(relFile || '').trim();
    if (/^(https?:|\/)/i.test(f)) return f;
    return prefix.replace(/\/+$/, '') + '/' + f.replace(/^\/+/, '');
  }

  class H5eH7LaunchController {
    constructor(gl, opts) {
      var o = opts || {};
      this.gl = gl || null;
      this.disposed = false;
      this.h7MountPrefix = (o.h7MountPrefix || DEFAULT_H7_PREFIX).replace(/\/+$/, '');

      this.shotConfigs = {
        coast_establishing: Object.assign({}, DEFAULT_SHOT_MANIFESTS.coast_establishing),
        coast_waterline_upward: Object.assign({}, DEFAULT_SHOT_MANIFESTS.coast_waterline_upward),
      };

      // Playback state (strictly idle & OFF on boot -> 0 downloads, 0 GPU handles!)
      this.fps = 24;
      this.frameCount = 96;
      this.durationS = 4.0;
      this.refWidth = 1280;
      this.refHeight = 720;

      this.activeShotId = 'coast_establishing';
      this.currentFrame = 0;
      this.playTimeS = 0.0;
      this.playing = false;
      this.dynamicLayerEnabled = false;
      this.launchPlayCount = 0;
      this.loop = false;

      // Lazy caches (compressed Blobs kept across replays for 0-byte reuse; Bitmaps freed on GPU release!)
      this._manifests = new Map();       // shotId -> parsed roi_manifest.json
      this._shotLoadPromises = new Map();
      this._loadedShots = new Set();
      this._blobCache = new Map();       // relFile -> Blob
      this._decodedBitmaps = new Map();  // relFile -> ImageBitmap

      // Download byte accounting
      this.h7ManifestBytes = 0;
      this.h7RoiPngBytes = 0;
      this.h7DownloadBytes = 0;
      this.h7LoadedPngCount = 0;

      // Reusable pool of AT MOST 3 WebGL2 textures (created lazily on first dynamic upload!)
      this._reflTex = null;
      this._shadowTex = null;
      this._climberTex = null;
      this._reflVramBytes = 0;
      this._shadowVramBytes = 0;
      this._climberVramBytes = 0;

      // Active GPU slot state for shader binding
      this._boundShotId = null;
      this._boundFrame = -1;
      this._hasRefl = false;
      this._reflBbox = [0, 0, 0, 0];
      this._hasShadow = false;
      this._shadowBbox = [0, 0, 0, 0];
      this._hasClimber = false;
      this._climberBbox = [0, 0, 0, 0];

      this._lastUploadMs = 0;
      this._uploadToken = 0;
    }

    applySpecContract(contract) {
      if (!contract || typeof contract !== 'object') return;
      if (typeof contract.read_only_mount_prefix === 'string' && contract.read_only_mount_prefix) {
        this.h7MountPrefix = contract.read_only_mount_prefix.replace(/\/+$/, '');
      }
      if (typeof contract.fps === 'number' && contract.fps > 0) this.fps = contract.fps;
      if (typeof contract.frameCount === 'number' && contract.frameCount > 0) this.frameCount = contract.frameCount;
      if (typeof contract.duration_s === 'number' && contract.duration_s > 0) this.durationS = contract.duration_s;
      if (Array.isArray(contract.resolution) && contract.resolution.length >= 2) {
        this.refWidth = contract.resolution[0] | 0;
        this.refHeight = contract.resolution[1] | 0;
      }
      if (contract.shots && typeof contract.shots === 'object') {
        var keys = ['coast_establishing', 'coast_waterline_upward'];
        for (var i = 0; i < keys.length; i++) {
          var k = keys[i];
          var s = contract.shots[k];
          if (s && typeof s === 'object') {
            if (typeof s.manifest_url === 'string' && s.manifest_url) {
              this.shotConfigs[k].manifestUrl = s.manifest_url;
            }
            if (typeof s.roi_total_bytes === 'number') {
              this.shotConfigs[k].expectedRoiBytes = s.roi_total_bytes;
            }
            if (typeof s.manifest_bytes === 'number') {
              this.shotConfigs[k].expectedManifestBytes = s.manifest_bytes;
            }
          }
        }
      }
    }

    _createRoiTexture() {
      var gl = this.gl;
      var tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      // 1x1 transparent placeholder until ROI uploaded
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
      gl.bindTexture(gl.TEXTURE_2D, null);
      return tex;
    }

    _ensurePoolTextures() {
      if (this.disposed || !this.gl) return;
      if (!this._reflTex) {
        this._reflTex = this._createRoiTexture();
        this._reflVramBytes = 4;
      }
      if (!this._shadowTex) {
        this._shadowTex = this._createRoiTexture();
        this._shadowVramBytes = 4;
      }
      if (!this._climberTex) {
        this._climberTex = this._createRoiTexture();
        this._climberVramBytes = 4;
      }
    }

    getDynamicTexHandleCount() {
      var count = 0;
      if (this._reflTex) count++;
      if (this._shadowTex) count++;
      if (this._climberTex) count++;
      return count;
    }

    getDynamicVramBytes() {
      return (this._reflTex ? this._reflVramBytes : 0) +
        (this._shadowTex ? this._shadowVramBytes : 0) +
        (this._climberTex ? this._climberVramBytes : 0);
    }

    isShotLoaded(shotId) {
      return this._loadedShots.has(normalizeShotId(shotId));
    }

    getFrameRecord(shotId, frameIdx) {
      var sid = normalizeShotId(shotId || this.activeShotId);
      var mf = this._manifests.get(sid);
      if (!mf || !Array.isArray(mf.frames) || mf.frames.length === 0) return null;
      var idx = clampInt(frameIdx !== undefined ? frameIdx : this.currentFrame, 0, mf.frames.length - 1);
      return mf.frames[idx] || null;
    }

    getKinematics(shotId, frameIdx) {
      var rec = this.getFrameRecord(shotId, frameIdx);
      var fIdx = clampInt(frameIdx !== undefined ? frameIdx : this.currentFrame, 0, this.frameCount - 1);
      if (rec) {
        return {
          frame: rec.frame,
          t_s: Number(rec.t_s || 0),
          y_center_m: Number(rec.y_center_m || 0),
          v_m_s: Number(rec.v_m_s || 0),
          phase: String(rec.phase || 'parked_clamped'),
        };
      }
      return {
        frame: fIdx,
        t_s: round3(fIdx / Math.max(1, this.fps)),
        y_center_m: 15.0,
        v_m_s: 0.0,
        phase: 'parked_clamped',
      };
    }

    /**
     * Strictly on-demand loader for one shot's H7 `roi_manifest.json` + all active tight-ROI PNGs.
     * Downloads ONLY the requested shot (zero orbital GLBs, zero unneeded shots).
     */
    async ensureShotLoaded(shotId, opts) {
      if (this.disposed) {
        return { loaded: false, reused: false, shotId: normalizeShotId(shotId), downloadDeltaBytes: 0 };
      }
      var sid = normalizeShotId(shotId || this.activeShotId);
      if (this._loadedShots.has(sid)) {
        return { loaded: true, reused: true, shotId: sid, downloadDeltaBytes: 0 };
      }
      if (this._shotLoadPromises.has(sid)) {
        return this._shotLoadPromises.get(sid);
      }

      var self = this;
      var cfg = this.shotConfigs[sid] || DEFAULT_SHOT_MANIFESTS.coast_establishing;
      var o = opts || {};
      var batchSize = (typeof o.concurrency === 'number' && o.concurrency >= 1) ? Math.floor(o.concurrency) : 12;

      var task = (async function () {
        var bytesBefore = self.h7DownloadBytes;

        // 1. Fetch roi_manifest.json
        var mfResp = await fetch(cfg.manifestUrl, { cache: 'no-store' });
        if (!mfResp.ok) {
          throw new Error('H5eH7LaunchController: Failed to fetch H7 manifest ' + cfg.manifestUrl + ' (HTTP ' + mfResp.status + ')');
        }
        var mfBuf = await mfResp.arrayBuffer();
        if (self.disposed) {
          return { loaded: false, reused: false, shotId: sid, downloadDeltaBytes: 0 };
        }
        var mfText = new TextDecoder('utf-8').decode(new Uint8Array(mfBuf));
        var manifest = JSON.parse(mfText);
        self._manifests.set(sid, manifest);
        self.h7ManifestBytes += mfBuf.byteLength;
        self.h7DownloadBytes = self.h7ManifestBytes + self.h7RoiPngBytes;

        if (Array.isArray(manifest.resolution) && manifest.resolution.length >= 2) {
          self.refWidth = manifest.resolution[0] | 0;
          self.refHeight = manifest.resolution[1] | 0;
        }
        if (typeof manifest.fps === 'number' && manifest.fps > 0) {
          self.fps = manifest.fps;
        }
        if (typeof manifest.frames_rendered === 'number' && manifest.frames_rendered > 0) {
          self.frameCount = manifest.frames_rendered;
          self.durationS = round3(self.frameCount / self.fps);
        }

        // 2. Collect unique active ROI PNG file paths for this shot ONLY
        var fileSet = new Set();
        var frames = Array.isArray(manifest.frames) ? manifest.frames : [];
        for (var i = 0; i < frames.length; i++) {
          var fr = frames[i];
          if (!fr) continue;
          if (fr.refl_roi && fr.refl_roi.file) fileSet.add(fr.refl_roi.file);
          if (fr.shadow_roi && fr.shadow_roi.file) fileSet.add(fr.shadow_roi.file);
          if (fr.climber_roi && fr.climber_roi.file) fileSet.add(fr.climber_roi.file);
        }

        var filesToFetch = [];
        fileSet.forEach(function (relPath) {
          if (!self._blobCache.has(relPath)) filesToFetch.push(relPath);
        });

        // 3. Fetch ROI PNGs in bounded concurrent batches
        var cursor = 0;
        async function workerLoop() {
          while (cursor < filesToFetch.length && !self.disposed) {
            var myIdx = cursor++;
            var relPath = filesToFetch[myIdx];
            var url = joinH7Url(self.h7MountPrefix, relPath);
            var resp = await fetch(url, { cache: 'no-store' });
            if (!resp.ok) {
              throw new Error('H5eH7LaunchController: Failed to fetch H7 ROI ' + url + ' (HTTP ' + resp.status + ')');
            }
            var ab = await resp.arrayBuffer();
            if (self.disposed) return;
            var blob = new Blob([ab], { type: 'image/png' });
            self._blobCache.set(relPath, blob);
            self.h7RoiPngBytes += ab.byteLength;
            self.h7DownloadBytes = self.h7ManifestBytes + self.h7RoiPngBytes;
            self.h7LoadedPngCount++;
          }
        }

        var runners = [];
        var nRunners = Math.min(batchSize, Math.max(1, filesToFetch.length));
        for (var r = 0; r < nRunners; r++) {
          runners.push(workerLoop());
        }
        await Promise.all(runners);

        if (self.disposed) {
          return { loaded: false, reused: false, shotId: sid, downloadDeltaBytes: 0 };
        }

        self._loadedShots.add(sid);
        return {
          loaded: true,
          reused: false,
          shotId: sid,
          downloadDeltaBytes: self.h7DownloadBytes - bytesBefore,
          manifestBytes: mfBuf.byteLength,
          roiFilesLoaded: filesToFetch.length,
        };
      })().finally(function () {
        if (self._shotLoadPromises.get(sid) === task) {
          self._shotLoadPromises.delete(sid);
        }
      });

      this._shotLoadPromises.set(sid, task);
      return task;
    }

    async _getDecodedBitmap(relPath) {
      if (!relPath || this.disposed) return null;
      if (this._decodedBitmaps.has(relPath)) {
        return this._decodedBitmaps.get(relPath);
      }
      var blob = this._blobCache.get(relPath);
      if (!blob) return null;

      var source = null;
      if (typeof createImageBitmap === 'function') {
        try {
          source = await createImageBitmap(blob, {
            imageOrientation: 'none',
            premultiplyAlpha: 'none',
            colorSpaceConversion: 'none',
          });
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
        } finally {
          URL.revokeObjectURL(objUrl);
        }
      }
      if (this.disposed) {
        if (source && typeof source.close === 'function') {
          try { source.close(); } catch (_) {}
        }
        return null;
      }
      this._decodedBitmaps.set(relPath, source);
      return source;
    }

    _uploadOneLayerTex(tex, source) {
      var gl = this.gl;
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      gl.bindTexture(gl.TEXTURE_2D, null);
      var w = source.width || source.naturalWidth || 1;
      var h = source.height || source.naturalHeight || 1;
      return w * h * 4;
    }

    /**
     * Ensure shot ROI data is loaded and upload the exact tight-ROI textures for `(shotId, frameIdx)`
     * into the 3-texture reusable pool (strictly <= 3 WebGL2 textures!).
     */
    async uploadFrameToGpu(shotId, frameIdx) {
      if (this.disposed || !this.gl) return null;
      var sid = normalizeShotId(shotId || this.activeShotId);
      var fIdx = clampInt(frameIdx !== undefined ? frameIdx : this.currentFrame, 0, this.frameCount - 1);
      this.activeShotId = sid;
      this.currentFrame = fIdx;

      if (!this._loadedShots.has(sid)) {
        await this.ensureShotLoaded(sid);
        if (this.disposed) return null;
      }

      // Already uploaded and pool intact?
      if (
        this._boundShotId === sid &&
        this._boundFrame === fIdx &&
        this._reflTex && this._shadowTex && this._climberTex
      ) {
        return this.getFrameRecord(sid, fIdx);
      }

      var myTok = ++this._uploadToken;
      var rec = this.getFrameRecord(sid, fIdx);
      if (!rec) return null;

      var t0 = performance.now();
      var [reflBmp, shadowBmp, climberBmp] = await Promise.all([
        rec.refl_roi && rec.refl_roi.file ? this._getDecodedBitmap(rec.refl_roi.file) : Promise.resolve(null),
        rec.shadow_roi && rec.shadow_roi.file ? this._getDecodedBitmap(rec.shadow_roi.file) : Promise.resolve(null),
        rec.climber_roi && rec.climber_roi.file ? this._getDecodedBitmap(rec.climber_roi.file) : Promise.resolve(null),
      ]);

      if (this.disposed || myTok !== this._uploadToken || !this.dynamicLayerEnabled) {
        return rec;
      }

      this._ensurePoolTextures();

      if (reflBmp && rec.refl_roi && Array.isArray(rec.refl_roi.bbox_xywh)) {
        this._reflVramBytes = this._uploadOneLayerTex(this._reflTex, reflBmp);
        this._hasRefl = true;
        this._reflBbox = rec.refl_roi.bbox_xywh.slice(0, 4);
      } else {
        this._hasRefl = false;
        this._reflBbox = [0, 0, 0, 0];
      }

      if (shadowBmp && rec.shadow_roi && Array.isArray(rec.shadow_roi.bbox_xywh)) {
        this._shadowVramBytes = this._uploadOneLayerTex(this._shadowTex, shadowBmp);
        this._hasShadow = true;
        this._shadowBbox = rec.shadow_roi.bbox_xywh.slice(0, 4);
      } else {
        this._hasShadow = false;
        this._shadowBbox = [0, 0, 0, 0];
      }

      if (climberBmp && rec.climber_roi && Array.isArray(rec.climber_roi.bbox_xywh)) {
        this._climberVramBytes = this._uploadOneLayerTex(this._climberTex, climberBmp);
        this._hasClimber = true;
        this._climberBbox = rec.climber_roi.bbox_xywh.slice(0, 4);
      } else {
        this._hasClimber = false;
        this._climberBbox = [0, 0, 0, 0];
      }

      this._boundShotId = sid;
      this._boundFrame = fIdx;
      this._lastUploadMs = round3(performance.now() - t0);
      return rec;
    }

    /**
     * Pre-decode the next frame's ROI PNGs opportunistically during live 24fps playback
     * (does not block or upload until needed).
     */
    prefetchNextFrameBitmaps(shotId, frameIdx) {
      if (this.disposed || !this.dynamicLayerEnabled) return;
      var sid = normalizeShotId(shotId || this.activeShotId);
      var nextF = clampInt(frameIdx + 1, 0, this.frameCount - 1);
      var rec = this.getFrameRecord(sid, nextF);
      if (!rec) return;
      if (rec.refl_roi && rec.refl_roi.file) this._getDecodedBitmap(rec.refl_roi.file).catch(function () {});
      if (rec.shadow_roi && rec.shadow_roi.file) this._getDecodedBitmap(rec.shadow_roi.file).catch(function () {});
      if (rec.climber_roi && rec.climber_roi.file) this._getDecodedBitmap(rec.climber_roi.file).catch(function () {});
    }

    /**
     * Synchronous step driven by player's unified rAF loop during active coastal launch playback.
     * Returns `{ frameChanged, finished, currentFrame }`.
     */
    stepPlayback(dtSec, shotId) {
      if (!this.playing || !this.dynamicLayerEnabled || this.disposed) {
        return { frameChanged: false, finished: false, currentFrame: this.currentFrame };
      }
      var dt = Math.min(0.1, Math.max(0.0, Number(dtSec) || 0));
      this.playTimeS += dt;

      var finished = false;
      if (this.playTimeS >= this.durationS) {
        if (this.loop) {
          this.playTimeS = this.playTimeS % this.durationS;
        } else {
          this.playTimeS = this.durationS;
          this.playing = false;
          finished = true;
        }
      }

      var nextFrame = clampInt(Math.floor(this.playTimeS * this.fps), 0, this.frameCount - 1);
      var frameChanged = (nextFrame !== this.currentFrame || this._boundFrame !== nextFrame);
      this.currentFrame = nextFrame;

      if (frameChanged && shotId) {
        this.activeShotId = normalizeShotId(shotId);
      }
      return { frameChanged: frameChanged, finished: finished, currentFrame: nextFrame };
    }

    /**
     * Bind the 3 H7 ROI textures to WebGL2 texture units 1, 2, 3 and return uniform values
     * for `coast_launch_h5e.frag.glsl` (total active texture units <= 4!).
     */
    bindForDraw(fallbackTex) {
      var gl = this.gl;
      var active = Boolean(
        this.dynamicLayerEnabled &&
        this._reflTex && this._shadowTex && this._climberTex &&
        this._boundFrame >= 0
      );

      var reflT = (active && this._reflTex) ? this._reflTex : fallbackTex;
      var shadowT = (active && this._shadowTex) ? this._shadowTex : fallbackTex;
      var climberT = (active && this._climberTex) ? this._climberTex : fallbackTex;

      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, reflT || null);
      gl.activeTexture(gl.TEXTURE2);
      gl.bindTexture(gl.TEXTURE_2D, shadowT || null);
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, climberT || null);
      gl.activeTexture(gl.TEXTURE0);

      return {
        launchEnabled: active ? 1 : 0,
        refWidth: this.refWidth,
        refHeight: this.refHeight,
        hasRefl: (active && this._hasRefl) ? 1 : 0,
        reflBbox: this._reflBbox,
        hasShadow: (active && this._hasShadow) ? 1 : 0,
        shadowBbox: this._shadowBbox,
        hasClimber: (active && this._hasClimber) ? 1 : 0,
        climberBbox: this._climberBbox,
        activeTextureUnitsUsed: active ? 4 : 1,
      };
    }

    /**
     * Immediately free all 3 dynamic WebGL2 textures & close all decoded ImageBitmaps
     * (`dynamicTexHandles -> 0`, `dynamicVramBytes -> 0`).
     * Retains compressed PNG Blobs in `_blobCache` so re-launching incurs 0 B extra download!
     */
    releaseDynamicGpuResources() {
      this._uploadToken++;
      var gl = this.gl;
      var freedHandles = 0;

      if (gl) {
        if (this._reflTex) {
          try { gl.deleteTexture(this._reflTex); } catch (_) {}
          this._reflTex = null;
          freedHandles++;
        }
        if (this._shadowTex) {
          try { gl.deleteTexture(this._shadowTex); } catch (_) {}
          this._shadowTex = null;
          freedHandles++;
        }
        if (this._climberTex) {
          try { gl.deleteTexture(this._climberTex); } catch (_) {}
          this._climberTex = null;
          freedHandles++;
        }
      } else {
        this._reflTex = null;
        this._shadowTex = null;
        this._climberTex = null;
      }

      this._reflVramBytes = 0;
      this._shadowVramBytes = 0;
      this._climberVramBytes = 0;
      this._boundShotId = null;
      this._boundFrame = -1;
      this._hasRefl = false;
      this._hasShadow = false;
      this._hasClimber = false;
      this._reflBbox = [0, 0, 0, 0];
      this._shadowBbox = [0, 0, 0, 0];
      this._climberBbox = [0, 0, 0, 0];

      var closedBitmaps = 0;
      for (var bmp of this._decodedBitmaps.values()) {
        if (bmp && typeof bmp.close === 'function') {
          try {
            bmp.close();
            closedBitmaps++;
          } catch (_) {}
        }
      }
      this._decodedBitmaps.clear();

      return {
        freedHandles: freedHandles,
        closedBitmaps: closedBitmaps,
        dynamicTexHandles: 0,
        dynamicVramBytes: 0,
      };
    }

    getTelemetry(shotIdOverride) {
      var sid = normalizeShotId(shotIdOverride || this.activeShotId);
      var kin = this.getKinematics(sid, this.currentFrame);
      var activeHandles = this.getDynamicTexHandleCount();
      var activeUnits = (this.dynamicLayerEnabled && activeHandles > 0) ? 4 : 1;
      return {
        h7MountPrefix: this.h7MountPrefix,
        h7DownloadBytes: this.h7DownloadBytes,
        h7ManifestBytes: this.h7ManifestBytes,
        h7RoiPngBytes: this.h7RoiPngBytes,
        h7LoadedPngCount: this.h7LoadedPngCount,
        h7LoadedShots: Array.from(this._loadedShots).sort(),
        dynamicTexHandles: activeHandles,
        dynamicVramBytes: this.getDynamicVramBytes(),
        launchPlayCount: this.launchPlayCount,
        activeShotId: sid,
        currentFrame: this.currentFrame,
        frameCount: this.frameCount,
        fps: this.fps,
        durationS: this.durationS,
        playTimeS: round3(this.playTimeS),
        playing: Boolean(this.playing),
        dynamicLayerEnabled: Boolean(this.dynamicLayerEnabled),
        kinematics: kin,
        activeTextureUnitsUsed: activeUnits,
        maxTextureUnitsBudget: 16,
        activeLayers: {
          hasRefl: Boolean(this.dynamicLayerEnabled && this._hasRefl),
          hasShadow: Boolean(this.dynamicLayerEnabled && this._hasShadow),
          hasClimber: Boolean(this.dynamicLayerEnabled && this._hasClimber),
          reflBbox: this._reflBbox.slice(),
          shadowBbox: this._shadowBbox.slice(),
          climberBbox: this._climberBbox.slice(),
        },
        lastUploadMs: this._lastUploadMs,
      };
    }

    dispose() {
      if (this.disposed) {
        return { freedHandles: 0, dynamicTexHandles: 0 };
      }
      this.disposed = true;
      this.playing = false;
      this.dynamicLayerEnabled = false;
      var res = this.releaseDynamicGpuResources();
      this._blobCache.clear();
      this._manifests.clear();
      this._loadedShots.clear();
      this._shotLoadPromises.clear();
      this.gl = null;
      return res;
    }
  }

  H5eH7LaunchController.KEYFRAMES = KEYFRAMES;
  H5eH7LaunchController.DEFAULT_SHOT_MANIFESTS = DEFAULT_SHOT_MANIFESTS;
  return H5eH7LaunchController;
});
