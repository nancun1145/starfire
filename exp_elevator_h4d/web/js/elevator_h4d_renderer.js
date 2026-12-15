/**
 * Starfire Experiment H4d — 10-Segment Instanced Elevator (H4b Mode C)
 * + Per-Ring Adaptive Tier-B Structural Layer (H4c) WebGL2 Renderer.
 *
 * Subclasses unmodified `window.ElevatorH4bRenderer` (loaded after
 * `/exp_elevator_h4b/web/js/elevator_h4b_math.js`, `elevator_h4b_loader.js`,
 * `elevator_h4b_renderer.js`).
 *
 * Exposes `window.ElevatorH4dRenderer` and `window.ELEVATOR_H4D_BASELINE_STATE`.
 *
 * Key architectural invariants:
 * - Zero extra vertex attributes / zero extra instance VBO stride (remains 80 B/inst,
 *   100% compatible with unmodified `elevator_h4b_loader.js`).
 * - Per-ring weight packed into `aInstMeta.w = partGroup + (isHealthyRing ? effectiveWeight * 0.5 : 0.0)`.
 * - Shared `coupling_ring_struct_B_1024.png` bound ONCE per frame on Texture Unit 8
 *   (no collision with Texture Unit 7 `uLocalShadowMap`).
 * - Pure-JS FIPS 180-4 SHA-256 verification for both `coupling_ring.glb` (zero double download)
 *   and `coupling_ring_struct_B_1024.png` (rejects upload on mismatch, safe fallback to RingOff).
 * - Strict lazy prefetch: 0 B ring-texture download at Far Overview in `RingAuto` until
 *   any healthy ring reaches `diamFracH >= prefetchTriggerFrac (0.14)` or user forces `RingOn`.
 * - Strict bit-exact `RingOff` invariance (`max_rgb_diff = 0` vs H4b).
 * - Full zero-leak `dispose()` cleaning up `ringStructTexObj`, `fallbackRingTexObj`, and all parent handles.
 */
(function (global) {
  'use strict';

  if (!global.ElevatorH4bRenderer) {
    throw new Error('ElevatorH4dRenderer: window.ElevatorH4bRenderer must be loaded first');
  }

  const PINNED_COUPLING_RING_PROTO_SHA256 =
    '6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65';
  const PINNED_RING_STRUCT_TEX_SHA256 =
    '112873dd1d7ab0f0a3846ed50958971b631d6a077c147757871857b75d0a6d99';

  const DEFAULT_RING_STRUCT_URL = '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png';
  const MISSING_RING_TEST_URL = '/exp_elevator_h4c/assets/baked/__missing_ring_struct_test__.png';

  const DEFAULT_RING_AUTO_POLICY = Object.freeze({
    prefetchTriggerFrac: 0.14,
    fadeStartFrac: 0.28,
    fadeFullFrac: 0.62,
  });

  const DEFAULT_CAM_MULTIRING_OBLIQUE = Object.freeze({
    id: 'cam_multiring_oblique',
    role: 'Single-frame multi-ring oblique upward verification camera framing ALL 9 rings simultaneously in 16:9 with 3 distinct RingAuto regimes',
    position_world_m: [15.0, -30.0, 21.0],
    target_world_m: [0.0, 29.0, 0.0],
    up_world: [0.0, 1.0, 0.0],
    vertical_fov_deg: 41.0,
    near_m: 1.0,
    far_m: 20000.0,
    follow_climber: false,
  });

  const BASE_H4B_STATE = global.ELEVATOR_H4B_BASELINE_STATE || {};

  const H4D_BASELINE_STATE = {
    ...BASE_H4B_STATE,
    numSegments: 10,
    renderMode: 'C_instanced_local_shadow',
    frustumCulling: true,
    ringStructMode: 'RingAuto', // 'RingOff' | 'RingOn' | 'RingAuto'
    ringStructStrength: 1.0,
    ceRingGlobalCoupling: false,
    simulateProtoHashMismatch: false,
    simulateMissingRingTex: false,
    camera: 'cam_scale_tracking_10s',
    shadingMode: 'f3',
    t: 0.0,
    playing: false,
    claddingOverrides: {},
  };

  // =========================================================================
  // Self-Contained Synchronous Pure-JS SHA-256 (FIPS 180-4)
  // Always works reliably without crypto.subtle (HTTP, headless, non-secure origins)
  // =========================================================================
  const SHA256_K = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
  ]);

  function sha256Hex(input) {
    const bytes = input instanceof Uint8Array
      ? input
      : (input instanceof ArrayBuffer ? new Uint8Array(input) : new Uint8Array(input.buffer, input.byteOffset, input.byteLength));
    const len = bytes.length;
    const totalLen = (((len + 9 + 63) >> 6) << 6);
    const padded = new Uint8Array(totalLen);
    padded.set(bytes, 0);
    padded[len] = 0x80;
    const bitLenHi = Math.floor(len / 0x20000000) >>> 0;
    const bitLenLo = (len << 3) >>> 0;
    const dv = new DataView(padded.buffer);
    dv.setUint32(totalLen - 8, bitLenHi, false);
    dv.setUint32(totalLen - 4, bitLenLo, false);

    let h0 = 0x6a09e667, h1 = 0xbb67ae85, h2 = 0x3c6ef372, h3 = 0xa54ff53a;
    let h4 = 0x510e527f, h5 = 0x9b05688c, h6 = 0x1f83d9ab, h7 = 0x5be0cd19;
    const w = new Uint32Array(64);

    for (let off = 0; off < totalLen; off += 64) {
      for (let i = 0; i < 16; i++) w[i] = dv.getUint32(off + i * 4, false);
      for (let i = 16; i < 64; i++) {
        const w15 = w[i - 15], w2 = w[i - 2];
        const s0 = ((w15 >>> 7) | (w15 << 25)) ^ ((w15 >>> 18) | (w15 << 14)) ^ (w15 >>> 3);
        const s1 = ((w2 >>> 17) | (w2 << 15)) ^ ((w2 >>> 19) | (w2 << 13)) ^ (w2 >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
      }
      let a = h0, b = h1, c = h2, d = h3, e = h4, f = h5, g = h6, h = h7;
      for (let i = 0; i < 64; i++) {
        const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
        const ch = (e & f) ^ (~e & g);
        const t1 = (h + S1 + ch + SHA256_K[i] + w[i]) >>> 0;
        const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const t2 = (S0 + maj) >>> 0;
        h = g; g = f; f = e; e = (d + t1) >>> 0;
        d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0;
      h4 = (h4 + e) >>> 0; h5 = (h5 + f) >>> 0; h6 = (h6 + g) >>> 0; h7 = (h7 + h) >>> 0;
    }

    const words = [h0, h1, h2, h3, h4, h5, h6, h7];
    let hex = '';
    for (let i = 0; i < 8; i++) {
      hex += (words[i] >>> 0).toString(16).padStart(8, '0');
    }
    return hex;
  }

  function clampNum(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function quintic01(u) {
    const x = clampNum(u, 0.0, 1.0);
    return x * x * x * (10.0 + x * (-15.0 + 6.0 * x));
  }

  function normalizeRingStructMode(mode) {
    const s = String(mode || '').trim().toLowerCase();
    if (s === 'ringoff' || s === 'off' || s === 'a' || s === '0' || s === 'false') return 'RingOff';
    if (s === 'ringon' || s === 'on' || s === 'b' || s === '1' || s === 'true') return 'RingOn';
    return 'RingAuto';
  }

  function mat4AlmostEqual(a, b, eps) {
    if (!a || !b || a.length !== 16 || b.length !== 16) return false;
    const tol = eps || 1e-5;
    for (let i = 0; i < 16; i++) {
      if (Math.abs(a[i] - b[i]) > tol) return false;
    }
    return true;
  }

  function parseRingIndex(id) {
    const m = /ring_(\d+)/i.exec(String(id || ''));
    return m ? parseInt(m[1], 10) : 9999;
  }

  class ElevatorH4dRenderer extends global.ElevatorH4bRenderer {
    constructor(canvas, opts) {
      const o = opts || {};
      const h4dSpecUrl = o.h4dSpecUrl || o.specUrl || '../elevator_h4d_spec.json';
      super(canvas, {
        specUrl: h4dSpecUrl,
        shaderBaseUrl: o.shaderBaseUrl || o.h4bShaderBaseUrl || '/exp_elevator_h4b/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '..',
      });

      this.h4dSpecUrl = h4dSpecUrl;
      this.h4dSpec = null;
      this._h4dSpecResolvedUrl = null;
      this.h4dShaderBaseUrl = o.h4dShaderBaseUrl || './shaders';
      this._explicitRingStructUrl = o.ringStructUrl || null;
      this.ringStructUrl = o.ringStructUrl || DEFAULT_RING_STRUCT_URL;
      this.missingRingTexTestUrl = o.missingRingTexTestUrl || MISSING_RING_TEST_URL;

      this._expectedProtoSha256 = PINNED_COUPLING_RING_PROTO_SHA256;
      this._expectedTexSha256 = PINNED_RING_STRUCT_TEX_SHA256;
      this.ringAutoPolicy = { ...DEFAULT_RING_AUTO_POLICY };
      this._h4dConfigSynced = false;

      // Single shared Tier-B ring structural texture + 1x1 neutral fallback texture for unit 8
      this.ringStructTexObj = null;
      this.fallbackRingTexObj = null;
      this._ringStructLoadPromise = null;
      this._ringStructLoadToken = 0;
      this._ringStructDownloadBytes = 0;
      this._ringStructStatus = 'idle_not_loaded';

      // Pinned SHA-256 verification audits
      this.ringPrototypeHashAudit = {
        prototypeId: 'coupling_ring',
        expected: this._expectedProtoSha256,
        actual: null,
        match: false,
        bytes: 0,
        url: null,
      };
      this.ringTexHashAudit = {
        expected: this._expectedTexSha256,
        actual: null,
        match: false,
        bytes: 0,
        url: null,
        status: 'not_loaded',
      };

      // Stable per-WebGLTexture handle IDs for sharing audit
      this._texHandleIds = new WeakMap();
      this._nextTexHandleId = 1;

      // Latest per-ring projection & weight audit state
      this._lastPerRingTable = [];
      this._lastRingStructAudit = null;
      this._lastMaxHealthyRingDiamFrac = 0.0;
      this._lastHasHealthyRing = false;
      this._lastEffectiveLocalWeight = 0.0;
    }

    _createBaselineStateCopy() {
      return {
        ...H4D_BASELINE_STATE,
        claddingOverrides: {},
      };
    }

    /**
     * Loads `elevator_h4d_spec.json` first. When it specifies `base_spec_rel_path`
     * (e.g. `../exp_elevator_h4b/elevator_h4b_spec.json`), resolves and delegates the base
     * geometry/camera/lighting/planet spec to `super.init()` while overlaying H4d's
     * `ring_material_group`, `cameras_extra`, and pinned SHA-256 contracts cleanly.
     */
    async init() {
      if (this.disposed) throw new Error('ElevatorH4dRenderer: Cannot init disposed renderer');

      const baseHref = (global.location && global.location.href) ? global.location.href : 'http://127.0.0.1/';
      try {
        this._h4dSpecResolvedUrl = new URL(this.h4dSpecUrl, baseHref).href;
      } catch (_) {
        this._h4dSpecResolvedUrl = null;
      }

      const h4dResp = await fetch(this.h4dSpecUrl, { cache: 'no-cache' });
      if (!h4dResp.ok) {
        throw new Error(`ElevatorH4dRenderer: Failed to load H4d spec ${this.h4dSpecUrl} (HTTP ${h4dResp.status})`);
      }
      this.h4dSpec = await h4dResp.json();
      this._applyH4dPolicyFromOverlay(this.h4dSpec);

      if (this.h4dSpec && typeof this.h4dSpec.base_spec_rel_path === 'string' && this.h4dSpec.base_spec_rel_path.length > 0) {
        const rel = this.h4dSpec.base_spec_rel_path;
        if (this._h4dSpecResolvedUrl && typeof URL === 'function') {
          this.specUrl = new URL(rel, this._h4dSpecResolvedUrl).href;
        } else {
          this.specUrl = '/exp_elevator_h4b/elevator_h4b_spec.json';
        }
      } else {
        this.specUrl = this.h4dSpecUrl;
      }

      this._h4dConfigSynced = false;
      return super.init();
    }

    _getTexHandleId(tex) {
      if (!tex) return 0;
      let id = this._texHandleIds.get(tex);
      if (!id) {
        id = this._nextTexHandleId++;
        this._texHandleIds.set(tex, id);
      }
      return id;
    }

    _ensureFallbackRingTex() {
      if (!this.fallbackRingTexObj && !this.disposed) {
        // Alpha = 0 neutral fallback so Texture Unit 8 is always bound to a valid 2D texture
        this.fallbackRingTexObj = this.L.createSolidTexture(this.gl, 255, 0, 0, 0);
      }
      return this.fallbackRingTexObj;
    }

    /**
     * Redirects the 3 H4d-extended shaders during super.init() to avoid wasted HTTP fetches
     * and double shader compilation, while loading all unchanged H4b shaders (shadow, planet, clay)
     * directly from `/exp_elevator_h4b/web/shaders/`.
     */
    async _fetchText(url) {
      const s = String(url || '');
      if (s.endsWith('/elevator_h4b_common.vert.glsl')) {
        return super._fetchText(`${this.h4dShaderBaseUrl}/elevator_h4d_common.vert.glsl`);
      }
      if (s.endsWith('/f1_elevator_painterly.frag.glsl')) {
        return super._fetchText(`${this.h4dShaderBaseUrl}/f1_elevator_h4d_ring.frag.glsl`);
      }
      if (s.endsWith('/f3_elevator_brushstroke.frag.glsl')) {
        return super._fetchText(`${this.h4dShaderBaseUrl}/f3_elevator_h4d_ring.frag.glsl`);
      }
      return super._fetchText(url);
    }

    _linkProgram(vsSrc, fsSrc, label, uniformNames) {
      let names = uniformNames;
      if (label === 'clay_neutral') {
        names = uniformNames.concat(['uRingStructWeight']);
      } else if (label === 'f1_elevator_painterly' || label === 'f3_elevator_brushstroke') {
        names = uniformNames.concat([
          'uRingStructWeight',
          'uRingStructMap',
          'uRingStructReady',
          'uRingStructStrength',
        ]);
      }
      return super._linkProgram(vsSrc, fsSrc, label, names);
    }

    _applyH4dPolicyFromOverlay(srcSpec) {
      if (!srcSpec || typeof srcSpec !== 'object') return;
      const rs =
        srcSpec.ring_material_group ||
        srcSpec.ring_struct_layer ||
        srcSpec.ring_structural_layer ||
        srcSpec.h4c_ring_struct ||
        srcSpec.ring_struct ||
        null;

      if (rs && typeof rs === 'object') {
        const pol = rs.auto_weight_policy || rs.auto_policy || rs.ring_auto || rs.adaptive_policy || rs.lod_policy || rs;
        const pref = pol.prefetch_trigger_frac ?? pol.prefetch_diam_frac ?? pol.prefetch_frac ?? pol.prefetchTriggerFrac;
        const fStart = pol.fade_start_frac ?? pol.fade_start_diam_frac ?? pol.fadeStartFrac ?? pol.start_diam_frac;
        const fFull = pol.fade_full_frac ?? pol.fade_full_diam_frac ?? pol.fadeFullFrac ?? pol.full_diam_frac;

        if (typeof pref === 'number' && isFinite(pref) && pref > 0) {
          this.ringAutoPolicy.prefetchTriggerFrac = pref;
        }
        if (typeof fStart === 'number' && isFinite(fStart) && fStart > 0) {
          this.ringAutoPolicy.fadeStartFrac = fStart;
        }
        if (typeof fFull === 'number' && isFinite(fFull) && fFull > this.ringAutoPolicy.fadeStartFrac) {
          this.ringAutoPolicy.fadeFullFrac = fFull;
        }

        const specProtoSha = rs.pinned_prototype_sha256 || rs.pinned_proto_sha256 || rs.coupling_ring_sha256 || rs.proto_sha256
          || (rs.pinned_inputs && rs.pinned_inputs.coupling_ring_glb && rs.pinned_inputs.coupling_ring_glb.sha256);
        if (typeof specProtoSha === 'string' && specProtoSha.length === 64) {
          this._expectedProtoSha256 = specProtoSha.toLowerCase();
          this.ringPrototypeHashAudit.expected = this._expectedProtoSha256;
          if (this.ringPrototypeHashAudit.actual) {
            this.ringPrototypeHashAudit.match = (this.ringPrototypeHashAudit.actual === this._expectedProtoSha256);
          }
        }

        const specTexSha = rs.pinned_texture_sha256 || rs.texture_sha256 || rs.struct_map_sha256 || rs.tex_sha256
          || (rs.pinned_inputs && rs.pinned_inputs.coupling_ring_struct_B_1024 && rs.pinned_inputs.coupling_ring_struct_B_1024.sha256);
        if (typeof specTexSha === 'string' && specTexSha.length === 64) {
          this._expectedTexSha256 = specTexSha.toLowerCase();
          this.ringTexHashAudit.expected = this._expectedTexSha256;
        }

        if (!this._explicitRingStructUrl) {
          const specUrl =
            rs.texture_url ||
            rs.struct_map_url ||
            rs.baked_texture_url ||
            rs.url ||
            (srcSpec.textures && srcSpec.textures.coupling_ring_struct_B_1024);
          if (typeof specUrl === 'string' && specUrl.length > 0) {
            this.ringStructUrl = this._resolveAssetUrl(specUrl);
          }
        }
      } else if (!this._explicitRingStructUrl && srcSpec.textures && srcSpec.textures.coupling_ring_struct_B_1024) {
        this.ringStructUrl = this._resolveAssetUrl(srcSpec.textures.coupling_ring_struct_B_1024);
      }
    }

    _syncH4dConfigFromSpec() {
      if (this._h4dConfigSynced || !this.spec) return;
      this._h4dConfigSynced = true;

      // Overlay H4d spec metadata onto merged base spec so cameras_extra & ring_material_group are unified
      const overlay = this.h4dSpec || this.spec;
      if (overlay && overlay !== this.spec) {
        if (overlay.cameras_extra) this.spec.cameras_extra = overlay.cameras_extra;
        if (overlay.ring_material_group) this.spec.ring_material_group = overlay.ring_material_group;
        if (overlay.geometry_shadow_group) this.spec.geometry_shadow_group = overlay.geometry_shadow_group;
        if (overlay.control_groups_independence_contract) {
          this.spec.control_groups_independence_contract = overlay.control_groups_independence_contract;
        }
        if (overlay.evaluation_keyframes) this.spec.evaluation_keyframes = overlay.evaluation_keyframes;
        if (overlay.fallback_guards) this.spec.fallback_guards = overlay.fallback_guards;
        if (overlay.counterexample) this.spec.h4d_counterexample = overlay.counterexample;
      }

      // 1. Merge custom extra cameras (e.g. cam_multiring_oblique) from spec.cameras_extra
      if (!this.spec.cameras) this.spec.cameras = {};
      if (!this.spec.cameras.presets) this.spec.cameras.presets = {};
      const extra = (overlay && overlay.cameras_extra) || this.spec.cameras_extra;
      if (extra) {
        if (Array.isArray(extra)) {
          for (let i = 0; i < extra.length; i++) {
            const item = extra[i];
            if (item && item.id) {
              this.spec.cameras.presets[item.id] = { ...item };
            }
          }
        } else if (typeof extra === 'object') {
          const srcObj = (extra.presets && typeof extra.presets === 'object') ? extra.presets : extra;
          const keys = Object.keys(srcObj);
          for (let i = 0; i < keys.length; i++) {
            const k = keys[i];
            const v = srcObj[k];
            if (v && typeof v === 'object' && (v.position_world_m || v.eye)) {
              this.spec.cameras.presets[k] = { id: k, ...v };
            }
          }
        }
      }
      if (!this.spec.cameras.presets.cam_multiring_oblique) {
        this.spec.cameras.presets.cam_multiring_oblique = { ...DEFAULT_CAM_MULTIRING_OBLIQUE };
      }

      // 2. Parse ring structural layer policy, URL & pinned SHA-256 hashes
      this._applyH4dPolicyFromOverlay(this.spec);
      if (overlay && overlay !== this.spec) {
        this._applyH4dPolicyFromOverlay(overlay);
      }
    }

    /**
     * Override prototype loading for `coupling_ring`: fetches raw GLB ArrayBuffer ONCE,
     * computes synchronous pure-JS SHA-256 against pinned hash, records audit, and passes
     * the ArrayBuffer directly to `loadGlbFromBuffer` (ZERO double download!).
     */
    async _ensurePrototypeLoaded(protoId, glbUrl) {
      if (protoId !== 'coupling_ring') {
        return super._ensurePrototypeLoaded(protoId, glbUrl);
      }
      if (this.prototypeCache.has(protoId)) {
        return { asset: this.prototypeCache.get(protoId), downloaded: false };
      }
      if (this._pendingLoads.has(protoId)) {
        const asset = await this._pendingLoads.get(protoId);
        return { asset, downloaded: false };
      }

      if (this.spec && !this._h4dConfigSynced) {
        this._syncH4dConfigFromSpec();
      }

      const resolvedUrl = this._resolveAssetUrl(glbUrl);
      const loadPromise = (async () => {
        const resp = await fetch(resolvedUrl, { cache: 'no-store' });
        if (!resp.ok) {
          throw new Error(`ElevatorH4dRenderer: Failed to fetch GLB ${resolvedUrl} (HTTP ${resp.status})`);
        }
        const buf = await resp.arrayBuffer();
        const actual = sha256Hex(new Uint8Array(buf));
        const expected = this._expectedProtoSha256;
        this.ringPrototypeHashAudit = {
          prototypeId: 'coupling_ring',
          url: resolvedUrl,
          expected,
          actual,
          match: actual === expected,
          bytes: buf.byteLength,
        };

        const asset = await this.L.loadGlbFromBuffer(this.gl, buf, resolvedUrl);
        this._pendingLoads.delete(protoId);
        if (this.disposed) {
          asset.dispose();
          return null;
        }
        this._ensureInstanceVboCapacity(256);
        this.L.setupAssetInstancedVaos(this.gl, asset, this.instanceVbo);
        this.prototypeCache.set(protoId, asset);
        return asset;
      })().catch((err) => {
        this._pendingLoads.delete(protoId);
        throw err;
      });

      this._pendingLoads.set(protoId, loadPromise);
      const asset = await loadPromise;
      return { asset, downloaded: true };
    }

    async _syncAssemblyAndCache(preserveTimeInController) {
      const diff = await super._syncAssemblyAndCache(preserveTimeInController);
      if (this.disposed) return diff;

      // If no healthy coupling_ring instances remain (e.g. numSegments <= 1) and releaseUnusedPrototypes is true,
      // dispose the shared ring structural texture cleanly so zero unused VRAM is retained.
      if (this.state.releaseUnusedPrototypes && this.ringStructTexObj) {
        const instances = this._currentInstances || [];
        let healthyRingCount = 0;
        for (let i = 0; i < instances.length; i++) {
          const inst = instances[i];
          if (inst.isRing && inst.prototype === 'coupling_ring' && !inst.faultInjected) {
            healthyRingCount++;
          }
        }
        if (healthyRingCount === 0) {
          this.releaseRingStructTexture('released_no_rings');
        }
      }
      return diff;
    }

    _isEffectiveProtoHashValid() {
      return Boolean(
        this.ringPrototypeHashAudit &&
        this.ringPrototypeHashAudit.match &&
        !this.state.simulateProtoHashMismatch
      );
    }

    _shouldTriggerRingTexLoad(hasHealthyRingOverride, maxDiamFracOverride, localShadowWeightOverride) {
      if (this.disposed || this.ringStructTexObj || this._ringStructLoadPromise) return false;
      if (this._ringStructStatus === 'fallback_missing' || this._ringStructStatus === 'fallback_tex_hash_mismatch') {
        return false;
      }
      if (!this._isEffectiveProtoHashValid()) return false;

      const mode = this.state.ringStructMode;
      if (mode === 'RingOff') return false;

      const hasHealthyRing = hasHealthyRingOverride !== undefined ? hasHealthyRingOverride : this._lastHasHealthyRing;
      if (!hasHealthyRing) return false;

      if (mode === 'RingOn') return true;

      // RingAuto: strictly lazy until a healthy ring enters prefetch threshold (or CE-D1 global coupling triggers)
      const maxDiam = maxDiamFracOverride !== undefined ? maxDiamFracOverride : this._lastMaxHealthyRingDiamFrac;
      const localW = localShadowWeightOverride !== undefined ? localShadowWeightOverride : this._lastEffectiveLocalWeight;
      if (maxDiam >= this.ringAutoPolicy.prefetchTriggerFrac) return true;
      if (this.state.ceRingGlobalCoupling && localW > 0.01) return true;
      return false;
    }

    async _uploadRingStructBlob(blob, sourceUrl, byteLength) {
      const gl = this.gl;
      let source = null;
      let width = 1;
      let height = 1;
      let isBitmap = false;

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
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      gl.generateMipmap(gl.TEXTURE_2D);

      // Exact H4c RING_STRUCT_SPEC.md sampler settings:
      // WRAP_S = REPEAT (360° seamless octagon), WRAP_T = CLAMP_TO_EDGE (zero Band 0 <-> Band 7 bleed)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);

      const extAniso =
        gl.getExtension('EXT_texture_filter_anisotropic') ||
        gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
      if (extAniso) {
        const maxA = gl.getParameter(extAniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 4;
        gl.texParameterf(gl.TEXTURE_2D, extAniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, maxA));
      }

      gl.bindTexture(gl.TEXTURE_2D, null);
      if (isBitmap && typeof source.close === 'function') {
        source.close();
      }

      const vramBytes = Math.floor((width * height * 4 * 4) / 3);
      let disposed = false;
      return {
        tex,
        width,
        height,
        byteLength: byteLength || blob.size || 0,
        vramBytes,
        sourceUrl,
        dispose: () => {
          if (disposed) return;
          disposed = true;
          gl.deleteTexture(tex);
        },
      };
    }

    _requestRingStructTextureLoad() {
      if (this.disposed) return Promise.resolve(null);
      if (this.ringStructTexObj && this.ringStructTexObj.tex && !this.state.simulateMissingRingTex) {
        return Promise.resolve(this.ringStructTexObj);
      }
      if (this._ringStructLoadPromise) {
        return this._ringStructLoadPromise;
      }

      const token = ++this._ringStructLoadToken;
      const isSimMissing = Boolean(this.state.simulateMissingRingTex);
      const targetUrl = isSimMissing ? this.missingRingTexTestUrl : this.ringStructUrl;
      this._ringStructStatus = 'loading';

      const loadPromise = (async () => {
        try {
          const resp = await fetch(targetUrl, { cache: 'no-store' });
          if (token !== this._ringStructLoadToken || this.disposed) return null;

          if (!resp.ok) {
            this._ringStructStatus = 'fallback_missing';
            this._ringStructDownloadBytes = 0;
            this.ringTexHashAudit = {
              expected: this._expectedTexSha256,
              actual: null,
              match: false,
              bytes: 0,
              url: targetUrl,
              httpStatus: resp.status,
              status: 'fallback_missing',
            };
            return null;
          }

          const buf = await resp.arrayBuffer();
          if (token !== this._ringStructLoadToken || this.disposed) return null;

          const bytes = new Uint8Array(buf);
          const actualHash = sha256Hex(bytes);
          const match = (actualHash === this._expectedTexSha256);

          this.ringTexHashAudit = {
            expected: this._expectedTexSha256,
            actual: actualHash,
            match,
            bytes: bytes.byteLength,
            url: targetUrl,
            httpStatus: resp.status,
            status: match ? 'verified' : 'fallback_tex_hash_mismatch',
          };

          if (!match) {
            this._ringStructStatus = 'fallback_tex_hash_mismatch';
            this._ringStructDownloadBytes = 0;
            return null;
          }

          const blob = new Blob([bytes], { type: 'image/png' });
          const texObj = await this._uploadRingStructBlob(blob, targetUrl, bytes.byteLength);
          if (token !== this._ringStructLoadToken || this.disposed) {
            texObj.dispose();
            return null;
          }

          this.ringStructTexObj = texObj;
          this._ringStructDownloadBytes = bytes.byteLength;
          this._ringStructStatus = 'ready';
          return texObj;
        } catch (_) {
          if (token !== this._ringStructLoadToken || this.disposed) return null;
          this._ringStructStatus = 'fallback_missing';
          this._ringStructDownloadBytes = 0;
          this.ringTexHashAudit = {
            expected: this._expectedTexSha256,
            actual: null,
            match: false,
            bytes: 0,
            url: targetUrl,
            httpStatus: 0,
            status: 'fallback_missing',
          };
          return null;
        } finally {
          if (this._ringStructLoadPromise === loadPromise) {
            this._ringStructLoadPromise = null;
          }
          if (this.ready && !this.disposed && token === this._ringStructLoadToken) {
            this.renderFrame(this.state.t);
          }
        }
      })();

      this._ringStructLoadPromise = loadPromise;
      return loadPromise;
    }

    releaseRingStructTexture(nextStatus) {
      this._ringStructLoadToken++;
      this._ringStructLoadPromise = null;
      if (this.ringStructTexObj) {
        if (typeof this.ringStructTexObj.dispose === 'function') {
          this.ringStructTexObj.dispose();
        } else if (this.ringStructTexObj.tex) {
          this.gl.deleteTexture(this.ringStructTexObj.tex);
        }
        this.ringStructTexObj = null;
      }
      this._ringStructDownloadBytes = 0;
      this._ringStructStatus = nextStatus || 'idle_not_loaded';
      this.ringTexHashAudit = {
        expected: this._expectedTexSha256,
        actual: null,
        match: false,
        bytes: 0,
        url: null,
        status: 'not_loaded',
      };
    }

    async waitForRingStructReady(timeoutMs) {
      if (this.disposed) return this.getRingStructAudit();
      const limit = (typeof timeoutMs === 'number' && timeoutMs > 0) ? timeoutMs : 10000;

      if (!this.ringStructTexObj && !this._ringStructLoadPromise && this._shouldTriggerRingTexLoad()) {
        this._requestRingStructTextureLoad();
      }

      if (this._ringStructLoadPromise) {
        let timerId = 0;
        try {
          await Promise.race([
            this._ringStructLoadPromise,
            new Promise((resolve) => { timerId = setTimeout(resolve, limit); }),
          ]);
        } finally {
          if (timerId) clearTimeout(timerId);
        }
      }

      if (this.ready && !this.disposed) {
        this.renderFrame(this.state.t);
      }
      return this.getRingStructAudit();
    }

    async _applyStateInternal(patch) {
      if (this.disposed) return null;
      const p = { ...(patch || {}) };

      if (p.numSegments === undefined && p.segments === undefined && typeof p.segs === 'number' && isFinite(p.segs)) {
        p.numSegments = p.segs;
      }
      if (p.sunPreset === undefined && typeof p.sun === 'string' && p.sun.length > 0) {
        p.sunPreset = p.sun;
      }
      if (p.frustumCulling === undefined && typeof p.cull === 'boolean') {
        p.frustumCulling = p.cull;
      }
      if (p.diagMode === undefined && typeof p.diag === 'number' && isFinite(p.diag)) {
        p.diagMode = p.diag;
      }

      const rawRingMode = p.ringStructMode !== undefined ? p.ringStructMode : p.ringMode;
      if (typeof rawRingMode === 'string' && rawRingMode.length > 0) {
        this.state.ringStructMode = normalizeRingStructMode(rawRingMode);
      }

      const rawStrength = p.ringStructStrength !== undefined ? p.ringStructStrength : p.strength;
      if (typeof rawStrength === 'number' && isFinite(rawStrength)) {
        this.state.ringStructStrength = clampNum(rawStrength, 0.0, 1.5);
      }

      const rawCeD1 = p.ceRingGlobalCoupling !== undefined ? p.ceRingGlobalCoupling : p.ceD1;
      if (typeof rawCeD1 === 'boolean') {
        this.state.ceRingGlobalCoupling = rawCeD1;
      }

      if (typeof p.simulateProtoHashMismatch === 'boolean') {
        this.state.simulateProtoHashMismatch = p.simulateProtoHashMismatch;
      }

      if (typeof p.simulateMissingRingTex === 'boolean') {
        if (p.simulateMissingRingTex !== this.state.simulateMissingRingTex) {
          this.state.simulateMissingRingTex = p.simulateMissingRingTex;
          // Reset loaded/failed texture state so 404 fallback test or recovery runs cleanly
          this.releaseRingStructTexture('idle_not_loaded');
        }
      }

      return super._applyStateInternal(p);
    }

    async resetBaseline() {
      if (this.disposed) throw new Error('ElevatorH4dRenderer: Cannot resetBaseline on disposed renderer');
      await this._stateQueue;
      if (
        this.state.simulateMissingRingTex ||
        this._ringStructStatus === 'fallback_missing' ||
        this._ringStructStatus === 'fallback_tex_hash_mismatch'
      ) {
        this.releaseRingStructTexture('idle_not_loaded');
      }
      return super.resetBaseline();
    }

    _resolveActiveCamera(tSec, tripEval) {
      if (this.spec && !this._h4dConfigSynced) {
        this._syncH4dConfigFromSpec();
      }
      return super._resolveActiveCamera(tSec, tripEval);
    }

    /**
     * Evaluates per-ring projected screen diameter fraction and effective Tier-B weight
     * independently for every coupling_ring instance (`ring_0 .. ring_8`), triggering
     * lazy prefetch ONLY when needed.
     */
    _evaluatePerRingWeights(instances, camProj, localShadowWeight, visibleIdSet) {
      const M = this.M;
      const tanHalf = Math.tan(camProj.vfovDeg * Math.PI / 360.0);
      const canvasH = Math.max(1, this.canvas.height);
      const fadeStartFrac = this.ringAutoPolicy.fadeStartFrac;
      const fadeFullFrac = this.ringAutoPolicy.fadeFullFrac;
      const fadeSpan = Math.max(fadeFullFrac - fadeStartFrac, 1e-5);
      const mode = this.state.ringStructMode;
      const protoHashValid = this._isEffectiveProtoHashValid();
      const ceGlobal = Boolean(this.state.ceRingGlobalCoupling);

      // First pass: measure projected screen diameter of every ring instance
      const ringRows = [];
      let maxHealthyRingDiamFrac = 0.0;
      let hasHealthyRing = false;

      for (let i = 0; i < instances.length; i++) {
        const inst = instances[i];
        if (!inst.isRing) continue;
        const isHealthyRing = (inst.prototype === 'coupling_ring') && !inst.faultInjected;
        const worldY = inst.modelMat[13];
        const distM = M.vec3Dist(camProj.basis.eye, [0.0, worldY, 0.0]);
        const diamFracH = 12.4 / Math.max(distM * tanHalf, 1e-4);
        const projectedOuterPx = diamFracH * canvasH;
        const naturalAutoWeight = quintic01((diamFracH - fadeStartFrac) / fadeSpan);
        const visibleInFrustum = visibleIdSet ? visibleIdSet.has(inst.id) : true;

        if (isHealthyRing) {
          hasHealthyRing = true;
          if (diamFracH > maxHealthyRingDiamFrac) {
            maxHealthyRingDiamFrac = diamFracH;
          }
        }

        ringRows.push({
          id: inst.id,
          prototype: inst.prototype,
          isHealthyRing,
          worldY: Number(worldY.toFixed(3)),
          visibleInFrustum,
          distM: Number(distM.toFixed(3)),
          diamFracH: Number(diamFracH.toFixed(6)),
          projectedOuterPx: Number(projectedOuterPx.toFixed(2)),
          naturalAutoWeight: Number(naturalAutoWeight.toFixed(6)),
          effectiveWeight: 0.0,
          texHandleId: 0,
        });
      }

      ringRows.sort((a, b) => parseRingIndex(a.id) - parseRingIndex(b.id));

      this._lastMaxHealthyRingDiamFrac = maxHealthyRingDiamFrac;
      this._lastHasHealthyRing = hasHealthyRing;
      this._lastEffectiveLocalWeight = localShadowWeight;

      // Lazy prefetch / load trigger (NEVER triggers at Far Overview when maxDiamFrac < 0.14 in RingAuto!)
      if (this._shouldTriggerRingTexLoad(hasHealthyRing, maxHealthyRingDiamFrac, localShadowWeight)) {
        this._requestRingStructTextureLoad();
      }

      const texLoaded = Boolean(this.ringStructTexObj && this.ringStructTexObj.tex && this._ringStructStatus === 'ready');
      const texReady = Boolean(texLoaded && protoHashValid);
      const sharedTexHandleId = texLoaded ? this._getTexHandleId(this.ringStructTexObj.tex) : 0;

      const ringWeightById = new Map();
      const activeTexHandles = new Set();
      let activeRingCount = 0;

      for (let i = 0; i < ringRows.length; i++) {
        const row = ringRows[i];
        let effW = 0.0;
        if (row.isHealthyRing && protoHashValid && texReady && mode !== 'RingOff') {
          if (mode === 'RingOn') {
            effW = 1.0;
          } else if (ceGlobal) {
            // CE-D1 counterexample: wrongly couples ALL rings to climber-to-camera localShadowWeight
            effW = clampNum(localShadowWeight, 0.0, 1.0);
          } else {
            effW = row.naturalAutoWeight;
          }
        }
        row.effectiveWeight = Number(effW.toFixed(6));
        if (effW > 0.0005 && sharedTexHandleId > 0) {
          row.texHandleId = sharedTexHandleId;
          activeTexHandles.add(sharedTexHandleId);
          activeRingCount++;
        } else {
          row.texHandleId = 0;
        }
        ringWeightById.set(row.id, effW);
      }

      let effectiveStatus = this._ringStructStatus;
      if (!protoHashValid) {
        effectiveStatus = 'fallback_proto_hash_mismatch';
      } else if (mode === 'RingOff') {
        effectiveStatus = texLoaded ? 'ready_disabled_ringoff' : 'idle_ringoff';
      } else if (texReady) {
        effectiveStatus = 'ready';
      }

      const uniqueRingTexHandlesAcrossActiveRings = activeTexHandles.size;
      const allActiveRingsShareSingleTexture = activeRingCount === 0
        ? true
        : (uniqueRingTexHandlesAcrossActiveRings === 1);

      const audit = {
        ringStructMode: mode,
        ringStructStrength: this.state.ringStructStrength,
        ringStructStatus: effectiveStatus,
        ringStructLoaded: texLoaded,
        ringStructReady: Boolean(texReady && mode !== 'RingOff'),
        ringStructDownloadBytes: this._ringStructDownloadBytes,
        ringStructVramBytes: texLoaded ? (this.ringStructTexObj.vramBytes || 0) : 0,
        ringStructTexHandleId: sharedTexHandleId,
        activeRingCount,
        maxHealthyRingDiamFrac: Number(maxHealthyRingDiamFrac.toFixed(6)),
        uniqueRingTexHandlesAcrossActiveRings,
        allActiveRingsShareSingleTexture,
        protoHashAudit: {
          ...this.ringPrototypeHashAudit,
          simulatedMismatch: Boolean(this.state.simulateProtoHashMismatch),
          effectiveMatch: protoHashValid,
        },
        texHashAudit: {
          ...this.ringTexHashAudit,
          simulatedMissing: Boolean(this.state.simulateMissingRingTex),
        },
        ceRingGlobalCoupling: ceGlobal,
        policy: { ...this.ringAutoPolicy },
        perRingTable: ringRows,
      };

      this._lastPerRingTable = ringRows;
      this._lastRingStructAudit = audit;
      return {
        ringWeightById,
        ringTexReady: Boolean(texReady && mode !== 'RingOff'),
        audit,
      };
    }

    getRingStructAudit() {
      if (this._lastRingStructAudit) {
        return {
          ...this._lastRingStructAudit,
          protoHashAudit: { ...this._lastRingStructAudit.protoHashAudit },
          texHashAudit: { ...this._lastRingStructAudit.texHashAudit },
          policy: { ...this._lastRingStructAudit.policy },
          perRingTable: this._lastRingStructAudit.perRingTable.map((r) => ({ ...r })),
        };
      }
      const protoHashValid = this._isEffectiveProtoHashValid();
      const texLoaded = Boolean(this.ringStructTexObj && this.ringStructTexObj.tex && this._ringStructStatus === 'ready');
      return {
        ringStructMode: this.state.ringStructMode,
        ringStructStrength: this.state.ringStructStrength,
        ringStructStatus: !protoHashValid ? 'fallback_proto_hash_mismatch' : this._ringStructStatus,
        ringStructLoaded: texLoaded,
        ringStructReady: Boolean(texLoaded && protoHashValid && this.state.ringStructMode !== 'RingOff'),
        ringStructDownloadBytes: this._ringStructDownloadBytes,
        ringStructVramBytes: texLoaded ? (this.ringStructTexObj.vramBytes || 0) : 0,
        ringStructTexHandleId: texLoaded ? this._getTexHandleId(this.ringStructTexObj.tex) : 0,
        activeRingCount: 0,
        maxHealthyRingDiamFrac: 0.0,
        uniqueRingTexHandlesAcrossActiveRings: 0,
        allActiveRingsShareSingleTexture: true,
        protoHashAudit: {
          ...this.ringPrototypeHashAudit,
          simulatedMismatch: Boolean(this.state.simulateProtoHashMismatch),
          effectiveMatch: protoHashValid,
        },
        texHashAudit: {
          ...this.ringTexHashAudit,
          simulatedMissing: Boolean(this.state.simulateMissingRingTex),
        },
        ceRingGlobalCoupling: Boolean(this.state.ceRingGlobalCoupling),
        policy: { ...this.ringAutoPolicy },
        perRingTable: [],
      };
    }

    _drawMainPass(
      instances,
      camProj,
      light,
      globalLightViewProj,
      localLightViewProj,
      localShadowActive,
      localShadowWeight,
      useInstancing,
      bleedCladdingProto,
      w,
      h,
      ringEval
    ) {
      const gl = this.gl;
      const M = this.M;
      const { progObj, isClay, isF3, closeupAutoFade } = this._selectActiveProgram();
      const locs = progObj.locs;
      const pl = this.spec.planet;
      const planetBounceRgb = (pl && pl.land_mode_color_constraints && pl.land_mode_color_constraints.planet_shine_bounce_rgb)
        || light.planet_shine_color_linear;

      gl.useProgram(progObj.prog);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(true);
      gl.enable(gl.CULL_FACE);
      gl.cullFace(gl.BACK);
      gl.disable(gl.BLEND);

      // Frame-constant uniforms (exact H4b parity)
      if (locs.uUseInstancing !== null) gl.uniform1i(locs.uUseInstancing, useInstancing ? 1 : 0);
      if (locs.uViewProj !== null) gl.uniformMatrix4fv(locs.uViewProj, false, camProj.viewProj);
      if (locs.uLightViewProj !== null) gl.uniformMatrix4fv(locs.uLightViewProj, false, globalLightViewProj);
      if (locs.uLocalLightViewProj !== null) gl.uniformMatrix4fv(locs.uLocalLightViewProj, false, localLightViewProj);
      if (locs.uCamPos !== null) gl.uniform3fv(locs.uCamPos, camProj.basis.eye);
      if (locs.uSunDir !== null) gl.uniform3fv(locs.uSunDir, light.sun_dir_world);
      if (locs.uSunColor !== null) gl.uniform3fv(locs.uSunColor, light.sun_color_linear);
      if (locs.uSunIntensity !== null) gl.uniform1f(locs.uSunIntensity, light.sun_intensity);
      if (locs.uPlanetShineDir !== null) gl.uniform3fv(locs.uPlanetShineDir, light.planet_shine_dir_world);
      if (locs.uPlanetShineColor !== null) gl.uniform3fv(locs.uPlanetShineColor, planetBounceRgb);
      if (locs.uPlanetShineIntensity !== null) gl.uniform1f(locs.uPlanetShineIntensity, light.planet_shine_intensity);
      if (locs.uAmbientSpaceRgb !== null) gl.uniform3fv(locs.uAmbientSpaceRgb, light.ambient_space_rgb);

      if (locs.uExposure !== null) gl.uniform1f(locs.uExposure, this.state.exposure);
      if (locs.uObjectAlpha !== null) gl.uniform1f(locs.uObjectAlpha, 1.0);
      if (locs.uDiagMode !== null) gl.uniform1i(locs.uDiagMode, this.state.diagMode | 0);

      if (!isClay) {
        if (locs.uNormalStrength !== null) gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
        gl.activeTexture(gl.TEXTURE4);
        gl.bindTexture(gl.TEXTURE_2D, this.checkerTexObj.tex);
        if (locs.uCheckerTex !== null) gl.uniform1i(locs.uCheckerTex, 4);
      }

      // Global shadow cascade (unit 5)
      gl.activeTexture(gl.TEXTURE5);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      if (locs.uShadowMap !== null) gl.uniform1i(locs.uShadowMap, 5);
      if (locs.uHasShadowMap !== null) gl.uniform1f(locs.uHasShadowMap, 1.0);
      if (locs.uShadowTexelSize !== null) gl.uniform1f(locs.uShadowTexelSize, 1.0 / this.shadowSize);

      // Local near-climber shadow cascade (unit 7)
      gl.activeTexture(gl.TEXTURE7);
      gl.bindTexture(gl.TEXTURE_2D, this.localShadowDepthTex);
      if (locs.uLocalShadowMap !== null) gl.uniform1i(locs.uLocalShadowMap, 7);
      if (locs.uHasLocalShadowMap !== null) gl.uniform1f(locs.uHasLocalShadowMap, localShadowActive ? 1.0 : 0.0);
      if (locs.uLocalShadowWeight !== null) gl.uniform1f(locs.uLocalShadowWeight, localShadowActive ? localShadowWeight : 0.0);
      if (locs.uLocalShadowTexelSize !== null) gl.uniform1f(locs.uLocalShadowTexelSize, 1.0 / this.localShadowSize);

      if (isF3) {
        gl.activeTexture(gl.TEXTURE6);
        gl.bindTexture(gl.TEXTURE_2D, this.brushTexObj.tex);
        if (locs.uBrushTex !== null) gl.uniform1i(locs.uBrushTex, 6);
        if (locs.uStrokeStrength !== null) gl.uniform1f(locs.uStrokeStrength, this.state.strokeStrength);
        if (locs.uF3Mode !== null) gl.uniform1i(locs.uF3Mode, this.state.f3Mode | 0);
        if (locs.uCloseupAutoFade !== null) gl.uniform1f(locs.uCloseupAutoFade, closeupAutoFade);
        if (locs.uViewportSize !== null) gl.uniform2f(locs.uViewportSize, w, h);
      }

      // H4d shared coupling_ring Tier-B structural map bound ONCE per frame on Texture Unit 8!
      const ringTexReady = Boolean(!isClay && ringEval && ringEval.ringTexReady && this.ringStructTexObj && this.ringStructTexObj.tex);
      const ringWeightById = ringEval ? ringEval.ringWeightById : null;
      if (!isClay) {
        const fbTexObj = this._ensureFallbackRingTex();
        gl.activeTexture(gl.TEXTURE8);
        gl.bindTexture(
          gl.TEXTURE_2D,
          ringTexReady ? this.ringStructTexObj.tex : fbTexObj.tex
        );
        if (locs.uRingStructMap !== null && locs.uRingStructMap !== undefined) {
          gl.uniform1i(locs.uRingStructMap, 8);
        }
        if (locs.uRingStructReady !== null && locs.uRingStructReady !== undefined) {
          gl.uniform1f(locs.uRingStructReady, ringTexReady ? 1.0 : 0.0);
        }
        if (locs.uRingStructStrength !== null && locs.uRingStructStrength !== undefined) {
          gl.uniform1f(locs.uRingStructStrength, this.state.ringStructStrength);
        }
      }

      const hlTarget = this.state.highlightPartId;
      const diagMode = this.state.diagMode | 0;
      let draws = 0;
      let tris = 0;
      let uploadedBytes = 0;
      const prototypeInstanceCounts = {};
      let claddingBatchPrototypes = [];

      if (!useInstancing) {
        // Mode A: Legacy per-instance draw submission (uUseInstancing = 0)
        const claddingProtoSet = new Set();
        for (let i = 0; i < instances.length; i++) {
          const inst = instances[i];
          const asset = this.prototypeCache.get(inst.prototype);
          if (!asset) continue;

          prototypeInstanceCounts[inst.prototype] = (prototypeInstanceCounts[inst.prototype] || 0) + 1;
          if (inst.isCladding) claddingProtoSet.add(inst.prototype);

          const meta = this._computeInstanceMeta(inst, hlTarget, diagMode);
          const isHealthyRing = inst.isRing && inst.prototype === 'coupling_ring' && !inst.faultInjected;
          const ringW = (isHealthyRing && ringWeightById) ? (ringWeightById.get(inst.id) || 0.0) : 0.0;

          if (locs.uPartGroup !== null && locs.uPartGroup !== undefined) {
            gl.uniform1i(locs.uPartGroup, meta.partGroup);
          }
          if (locs.uRingStructWeight !== null && locs.uRingStructWeight !== undefined) {
            gl.uniform1f(locs.uRingStructWeight, ringW);
          }
          if (locs.uPartHighlight !== null && locs.uPartHighlight !== undefined) {
            gl.uniform1f(locs.uPartHighlight, meta.partHighlight);
          }
          if (locs.uFaultHighlight !== null && locs.uFaultHighlight !== undefined) {
            gl.uniform1f(locs.uFaultHighlight, meta.faultHighlight);
          }
          if (locs.uStrokeScale !== null && locs.uStrokeScale !== undefined) {
            gl.uniform1f(locs.uStrokeScale, meta.strokeScale);
          }

          for (let pi = 0; pi < asset.primitives.length; pi++) {
            const p = asset.primitives[pi];
            const fullModel = this.L.mat4Mul(inst.modelMat, p.nodeMatrix);
            const normalMat = M.mat3NormalFromMat4(fullModel);

            if (locs.uModel !== null) gl.uniformMatrix4fv(locs.uModel, false, fullModel);
            if (locs.uNormalMat !== null) gl.uniformMatrix3fv(locs.uNormalMat, false, normalMat);

            if (p.doubleSided) {
              gl.disable(gl.CULL_FACE);
            } else {
              gl.enable(gl.CULL_FACE);
              gl.cullFace(gl.BACK);
            }

            if (!isClay) {
              this._bindPrimitiveMaterial(p, locs);
            }

            gl.bindVertexArray(p.vao);
            if (p.indexBuffer && p.indexCount > 0) {
              gl.drawElements(p.mode !== undefined ? p.mode : gl.TRIANGLES, p.indexCount, p.indexType, 0);
            } else {
              gl.drawArrays(p.mode !== undefined ? p.mode : gl.TRIANGLES, 0, p.vertexCount);
            }
            draws++;
            tris += p.triangleCount;
          }
        }
        claddingBatchPrototypes = Array.from(claddingProtoSet).sort();
      } else {
        // Mode B / C: Hardware-instanced submission grouped strictly by (prototypeId, primitive)
        const grouped = this._groupInstancesByPrototype(instances, bleedCladdingProto);
        claddingBatchPrototypes = grouped.claddingBatchPrototypes;
        const strideFloats = this.L.INSTANCE_STRIDE_FLOATS;
        const strideBytes = this.L.INSTANCE_STRIDE_BYTES;

        for (const [protoId, instList] of grouped.batches.entries()) {
          const asset = this.prototypeCache.get(protoId);
          if (!asset || instList.length === 0) continue;
          const count = instList.length;
          prototypeInstanceCounts[protoId] = count;
          this._ensureInstanceVboCapacity(count);

          const metas = new Array(count);
          const packedPartGroups = new Float32Array(count);
          for (let k = 0; k < count; k++) {
            const inst = instList[k];
            const mk = this._computeInstanceMeta(inst, hlTarget, diagMode);
            metas[k] = mk;
            const isHealthyRing = inst.isRing && inst.prototype === 'coupling_ring' && !inst.faultInjected;
            const ringW = (isHealthyRing && ringWeightById) ? (ringWeightById.get(inst.id) || 0.0) : 0.0;
            packedPartGroups[k] = mk.partGroup + (isHealthyRing ? ringW * 0.5 : 0.0);
          }

          let lastNodeMat = null;
          for (let pi = 0; pi < asset.primitives.length; pi++) {
            const p = asset.primitives[pi];
            if (!lastNodeMat || !mat4AlmostEqual(lastNodeMat, p.nodeMatrix, 1e-7)) {
              for (let k = 0; k < count; k++) {
                const fullModel = this.L.mat4Mul(instList[k].modelMat, p.nodeMatrix);
                const mk = metas[k];
                this.L.packInstanceRecord(
                  this._instanceStaging,
                  k,
                  fullModel,
                  mk.partHighlight,
                  mk.faultHighlight,
                  mk.strokeScale,
                  packedPartGroups[k]
                );
              }
              const sub = this._instanceStaging.subarray(0, count * strideFloats);
              gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceVbo);
              gl.bufferSubData(gl.ARRAY_BUFFER, 0, sub);
              gl.bindBuffer(gl.ARRAY_BUFFER, null);
              uploadedBytes += count * strideBytes;
              lastNodeMat = p.nodeMatrix;
            }

            if (p.doubleSided) {
              gl.disable(gl.CULL_FACE);
            } else {
              gl.enable(gl.CULL_FACE);
              gl.cullFace(gl.BACK);
            }

            if (!isClay) {
              this._bindPrimitiveMaterial(p, locs);
            }

            const vaoInst = p.getInstancedVao(this.instanceVbo, gl);
            gl.bindVertexArray(vaoInst);
            if (p.indexBuffer && p.indexCount > 0) {
              gl.drawElementsInstanced(
                p.mode !== undefined ? p.mode : gl.TRIANGLES,
                p.indexCount,
                p.indexType,
                0,
                count
              );
            } else {
              gl.drawArraysInstanced(
                p.mode !== undefined ? p.mode : gl.TRIANGLES,
                0,
                p.vertexCount,
                count
              );
            }
            draws++;
            tris += p.triangleCount * count;
          }
        }
      }

      gl.bindVertexArray(null);
      return {
        draws,
        tris,
        uploadedBytes,
        batchSummary: {
          mainBatchCount: draws,
          prototypeInstanceCounts,
          claddingBatchPrototypes,
          ceInstancingBleedActive: Boolean(bleedCladdingProto),
        },
      };
    }

    renderFrame(tOverride) {
      if (!this.ready || this.disposed || !this.assembly) return null;
      if (this.spec && !this._h4dConfigSynced) {
        this._syncH4dConfigFromSpec();
      }

      const gl = this.gl;
      const M = this.M;

      const dur = this.assembly.trip.duration_s;
      const tSec = (typeof tOverride === 'number' && isFinite(tOverride))
        ? clampNum(tOverride, 0.0, dur)
        : clampNum(this.state.t, 0.0, dur);
      this.state.t = tSec;
      if (this.tripController) {
        this.tripController.scrubTo(tSec);
      }

      const ev = M.evaluateAssemblyAt(this.assembly, tSec);
      this._currentEval = ev;
      this._currentInstances = ev.instances;
      const tripEval = ev.tripEval;

      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);
      const aspect = w / h;

      const camSpec = this._resolveActiveCamera(tSec, tripEval);
      const camProj = M.computeCameraProjectionMatrix(camSpec, aspect, this.spec);
      this._lastCamProj = camProj;

      const light = this._getActiveLighting();
      const diagMode = this.state.diagMode | 0;
      const isMaskPass = (diagMode === 6 || diagMode === 7);

      const useInstancing = (this.state.renderMode !== 'A_legacy');
      const isModeC = (this.state.renderMode === 'C_instanced_local_shadow');
      const bleedCladdingProto = this._resolveCeBleedCladdingProto(ev.instances);

      // Evaluate frustum visibility (always computed for exact telemetry; applied to main pass when frustumCulling=true)
      const vis = this._evaluateFrustumVisibility(ev.instances, camProj.viewProj);
      const mainSubmittedInstances = this.state.frustumCulling ? vis.visibleInstances : ev.instances;
      const visibleIdSet = new Set();
      for (let i = 0; i < vis.visibleInstances.length; i++) {
        visibleIdSet.add(vis.visibleInstances[i].id);
      }

      // Pass 0a: Global 2048x2048 Shadow Map
      let globalShadowDraws = 0;
      let globalShadowUploadBytes = 0;
      const shadowKey = `${this.state.sunPreset}|${this._assemblyVersion}|${useInstancing ? 1 : 0}|${bleedCladdingProto || ''}|${tSec.toFixed(5)}`;
      if (!isMaskPass && (this._shadowDirty || this._lastShadowKey !== shadowKey)) {
        this._lastGlobalShadowInfo = this._computeDynamicGlobalShadow(light.sun_dir_world);
        this._lastLightViewProj = this._lastGlobalShadowInfo.viewProj;
        const gsRes = this._drawShadowPass(
          this.shadowFbo,
          this.shadowSize,
          ev.instances,
          this._lastLightViewProj,
          useInstancing,
          bleedCladdingProto
        );
        globalShadowDraws = gsRes.draws;
        globalShadowUploadBytes = gsRes.uploadedBytes;
        this._lastShadowKey = shadowKey;
        this._shadowDirty = false;
      }

      // Pass 0b: Mode C Texel-Snapped 2048x2048 Near-Climber Local Shadow Cascade
      const camDistToClimber = M.vec3Dist(camProj.basis.eye, [0.0, tripEval.y, 0.0]);
      const naturalLocalWeight = M.computeLocalShadowWeight(camDistToClimber, this.spec);
      const effectiveLocalWeight = isModeC
        ? (this.state.forceLocalShadowWeight !== null ? this.state.forceLocalShadowWeight : naturalLocalWeight)
        : 0.0;
      const localShadowActive = Boolean(isModeC && effectiveLocalWeight > 0.001 && !isMaskPass);

      let localShadowDraws = 0;
      let localShadowUploadBytes = 0;
      let localShadowCasterCount = 0;
      let localLightViewProj = M.mat4Identity();
      let localShadowTexelCm = (2.0 * this.localShadowHalfExtentM * 100.0) / this.localShadowSize;

      if (localShadowActive) {
        const localShadow = M.buildTexelSnappedLocalShadow(
          light.sun_dir_world,
          [0.0, tripEval.y, 0.0],
          this.localShadowHalfExtentM,
          this.localShadowSize,
          this.localShadowDepthHalfM
        );
        this._lastLocalShadowInfo = localShadow;
        localLightViewProj = localShadow.viewProj;
        localShadowTexelCm = localShadow.texelSizeCm;

        const yLo = tripEval.y - 38.0;
        const yHi = tripEval.y + 38.0;
        const localCasters = [];
        for (let i = 0; i < ev.instances.length; i++) {
          const wAabb = vis.worldAabbs[i];
          if (wAabb.max[1] >= yLo && wAabb.min[1] <= yHi) {
            localCasters.push(ev.instances[i]);
          }
        }
        localShadowCasterCount = localCasters.length;

        const localKey = [
          this.state.sunPreset,
          this._assemblyVersion,
          bleedCladdingProto || '',
          localShadow.snappedFocus[0].toFixed(4),
          localShadow.snappedFocus[1].toFixed(4),
          localShadow.snappedFocus[2].toFixed(4),
          tSec.toFixed(5),
        ].join('|');

        if (this._localShadowDirty || this._lastLocalShadowKey !== localKey) {
          const lsRes = this._drawShadowPass(
            this.localShadowFbo,
            this.localShadowSize,
            localCasters,
            localLightViewProj,
            true,
            bleedCladdingProto
          );
          localShadowDraws = lsRes.draws;
          localShadowUploadBytes = lsRes.uploadedBytes;
          this._lastLocalShadowKey = localKey;
          this._localShadowDirty = false;
        }
      }

      // Evaluate independent per-ring projected screen diameters, weights, and lazy prefetch
      const ringEval = this._evaluatePerRingWeights(ev.instances, camProj, effectiveLocalWeight, visibleIdSet);

      // Pass 1: Clear + Cached Planet Background & Analytic Depth Prepass (skipped on mask passes diagMode 6 / 7)
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.disable(gl.BLEND);
      gl.clearDepth(1.0);

      let planetDraws = 0;
      if (isMaskPass) {
        gl.clearColor(0.0, 0.0, 0.0, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      } else {
        gl.clearColor(0.008, 0.015, 0.036, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        planetDraws = this._drawPlanetBackgroundAndDepth(camProj, light, w, h);
      }

      // Pass 2: Main 3D Elevator Meshes with Per-Ring Tier-B Structural Layer
      const mainRes = this._drawMainPass(
        mainSubmittedInstances,
        camProj,
        light,
        this._lastLightViewProj,
        localLightViewProj,
        localShadowActive,
        effectiveLocalWeight,
        useInstancing,
        bleedCladdingProto,
        w,
        h,
        ringEval
      );

      const climberScreenPos = M.projectWorldToScreen(
        [0.0, tripEval.y, 0.0],
        camProj,
        w,
        h,
        camProj.vfovDeg
      );
      const climberScreenMetrics = M.computeClimberScreenMetrics(tripEval.y, camProj, w, h);

      const mainInstanceBufferBytes = useInstancing
        ? (mainSubmittedInstances.length * this.L.INSTANCE_STRIDE_BYTES)
        : 0;
      const instanceBufferBytes = useInstancing
        ? (mainRes.uploadedBytes + globalShadowUploadBytes + localShadowUploadBytes)
        : 0;

      const globalShadowTexelCm = this._lastGlobalShadowInfo
        ? Number(this._lastGlobalShadowInfo.texelSizeCm.toFixed(4))
        : 24.7;

      const audit = ringEval.audit;
      const telemetry = {
        t: tripEval.t,
        y: tripEval.y,
        v: tripEval.v,
        a: tripEval.a,
        s: tripEval.s,
        wheelRadRight: tripEval.wheelRadRight,
        wheelRadLeft: tripEval.wheelRadLeft,
        brakeClamp: tripEval.brakeClamp,
        brakeGapM: tripEval.brakeGapM,
        brakePadInnerZ: tripEval.brakePadInnerZ,
        phase: tripEval.phase,
        playing: this.state.playing,
        atStart: tripEval.atStart,
        atEnd: tripEval.atEnd,
        isHoldingTarget: tripEval.isHoldingTarget,

        numSegments: this.state.numSegments,
        renderMode: this.state.renderMode,
        frustumCulling: this.state.frustumCulling,

        totalInstances: vis.totalInstances,
        liveInstances: vis.totalInstances,
        visibleInstances: vis.visibleCount,
        culledInstances: vis.culledCount,
        submittedMainInstances: mainSubmittedInstances.length,
        visibleSegmentIds: vis.visibleSegmentIds,
        visibleSegmentCount: vis.visibleSegmentCount,

        drawCalls: globalShadowDraws + localShadowDraws + planetDraws + mainRes.draws,
        mainDraws: mainRes.draws,
        globalShadowDraws,
        shadowDraws: globalShadowDraws,
        localShadowDraws,
        planetDraws,
        triangles: mainRes.tris,

        instanceBufferBytes,
        mainInstanceBufferBytes,
        globalShadowTexelCm,
        localShadowTexelCm: Number(localShadowTexelCm.toFixed(6)),
        localShadowWeight: Number(effectiveLocalWeight.toFixed(6)),
        localShadowActive,
        localShadowCasterCount,
        camDistToClimber: Number(camDistToClimber.toFixed(3)),
        cameraStage: camSpec.stage || 'fixed_preset',

        climberScreenPos,
        climberScreenMetrics,
        batchSummary: mainRes.batchSummary,

        // H4d Ring Structural Layer live telemetry
        ringStructMode: audit.ringStructMode,
        ringStructStrength: audit.ringStructStrength,
        ringStructStatus: audit.ringStructStatus,
        ringStructLoaded: audit.ringStructLoaded,
        ringStructReady: audit.ringStructReady,
        ringStructDownloadBytes: audit.ringStructDownloadBytes,
        ringStructVramBytes: audit.ringStructVramBytes,
        ringStructTexHandleId: audit.ringStructTexHandleId,
        uniqueRingTexHandlesAcrossActiveRings: audit.uniqueRingTexHandlesAcrossActiveRings,
        allActiveRingsShareSingleTexture: audit.allActiveRingsShareSingleTexture,
        protoHashAudit: audit.protoHashAudit,
        texHashAudit: audit.texHashAudit,
        ceRingGlobalCoupling: audit.ceRingGlobalCoupling,
        perRingTable: audit.perRingTable,
        ringStructAudit: audit,

        width: w,
        height: h,
        camera: this.state.camera,
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode,
        ceInstancingBleed: this.state.ceInstancingBleed,
        ceShrunkRingBore: this.state.ceShrunkRingBore,
        ceMisalignedRail: this.state.ceMisalignedRail,
        ceMisalignedJointIndex: this.state.ceMisalignedJointIndex,
      };

      this.lastFrameTelemetry = telemetry;
      this._notifyFrame(telemetry);
      return telemetry;
    }

    getGpuHandleStats() {
      const base = super.getGpuHandleStats();
      let extraTextures = 0;
      let extraVramBytes = 0;
      if (this.ringStructTexObj && this.ringStructTexObj.tex) {
        extraTextures++;
        extraVramBytes += this.ringStructTexObj.vramBytes || 0;
      }
      if (this.fallbackRingTexObj && this.fallbackRingTexObj.tex) {
        extraTextures++;
        extraVramBytes += this.fallbackRingTexObj.vramBytes || 0;
      }
      return {
        ...base,
        textures: base.textures + extraTextures,
        totalHandles: base.totalHandles + extraTextures,
        totalGpuBytes: base.totalGpuBytes + extraVramBytes,
        sharedTextureVramBytes: base.sharedTextureVramBytes + extraVramBytes,
        ringStructLoaded: Boolean(this.ringStructTexObj && this.ringStructTexObj.tex),
        ringStructVramBytes: (this.ringStructTexObj && this.ringStructTexObj.tex) ? (this.ringStructTexObj.vramBytes || 0) : 0,
        ringStructTexHandleId: (this.ringStructTexObj && this.ringStructTexObj.tex) ? this._getTexHandleId(this.ringStructTexObj.tex) : 0,
      };
    }

    getAssemblyMetrics() {
      const base = super.getAssemblyMetrics();
      return {
        ...base,
        ringStructAudit: this.getRingStructAudit(),
      };
    }

    /**
     * Synchronous GPU-barrier benchmark with support for:
     *   - `forceShadowRedraw` (boolean, default false): forces both global & local shadows to redraw every frame
     *   - `tRange` (`[tStart, tEnd]`, or `tStart`/`tEnd`): custom motion window (e.g. `[3.6, 5.8]`)
     *   - `advanceTime` (boolean, default true): fixed-t benchmark when false
     */
    benchmarkSync(opts) {
      if (!this.ready || this.disposed) {
        throw new Error('ElevatorH4dRenderer: Cannot benchmark before init or after dispose');
      }
      const o = opts || {};
      const warmupFrames = (typeof o.warmupFrames === 'number' && o.warmupFrames >= 0) ? Math.floor(o.warmupFrames) : 3;
      const sampleFrames = (typeof o.sampleFrames === 'number' && o.sampleFrames >= 1) ? Math.floor(o.sampleFrames) : 20;
      const advanceTime = o.advanceTime !== false;
      const forceShadowRedraw = Boolean(o.forceShadowRedraw);

      if (typeof o.width === 'number' && typeof o.height === 'number' && o.width > 0 && o.height > 0) {
        this.resize(o.width, o.height);
      }

      const gl = this.gl;
      const px = new Uint8Array(4);
      const tOrig = this.state.t;
      const wasPlaying = this.state.playing;
      if (wasPlaying) this._stopPlaybackLoop();

      const dur = this.assembly ? this.assembly.trip.duration_s : 10.0;
      let tStart = 0.5;
      let tEnd = Math.max(0.5, dur - 1.0);
      if (Array.isArray(o.tRange) && o.tRange.length >= 2 && isFinite(o.tRange[0]) && isFinite(o.tRange[1])) {
        tStart = clampNum(o.tRange[0], 0.0, dur);
        tEnd = clampNum(o.tRange[1], 0.0, dur);
      } else {
        if (typeof o.tStart === 'number' && isFinite(o.tStart)) tStart = clampNum(o.tStart, 0.0, dur);
        if (typeof o.tEnd === 'number' && isFinite(o.tEnd)) tEnd = clampNum(o.tEnd, 0.0, dur);
      }
      const fixedT = (typeof o.t === 'number' && isFinite(o.t)) ? clampNum(o.t, 0.0, dur) : tOrig;

      const sampleT = (idx, total) => {
        if (!advanceTime) return fixedT;
        const frac = total > 1 ? (idx / (total - 1)) : 0.0;
        return clampNum(tStart + frac * (tEnd - tStart), 0.0, dur);
      };

      for (let i = 0; i < warmupFrames; i++) {
        if (forceShadowRedraw) {
          this._shadowDirty = true;
          this._localShadowDirty = true;
        }
        this.renderFrame(sampleT(i, Math.max(2, warmupFrames)));
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      }

      const samplesMs = [];
      let totalDrawsSum = 0;
      let mainDrawsSum = 0;
      let gShadDrawsSum = 0;
      let lShadDrawsSum = 0;
      for (let i = 0; i < sampleFrames; i++) {
        if (forceShadowRedraw) {
          this._shadowDirty = true;
          this._localShadowDirty = true;
        }
        const f0 = performance.now();
        const tel = this.renderFrame(sampleT(i, sampleFrames));
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        samplesMs.push(Number((performance.now() - f0).toFixed(3)));
        if (tel) {
          totalDrawsSum += tel.drawCalls;
          mainDrawsSum += tel.mainDraws;
          gShadDrawsSum += tel.globalShadowDraws;
          lShadDrawsSum += tel.localShadowDraws;
        }
      }

      this.renderFrame(tOrig);
      if (wasPlaying) this._startPlaybackLoop();

      const sorted = samplesMs.slice().sort((a, b) => a - b);
      const mid = sorted.length >> 1;
      const medianMs = (sorted.length % 2 === 1)
        ? sorted[mid]
        : Number(((sorted[mid - 1] + sorted[mid]) * 0.5).toFixed(3));
      const p95Idx = Math.min(sorted.length - 1, Math.floor(0.95 * (sorted.length - 1)));
      const p95Ms = sorted[p95Idx];
      const minMs = sorted[0];
      const maxMs = sorted[sorted.length - 1];
      const meanMs = Number((samplesMs.reduce((acc, v) => acc + v, 0) / samplesMs.length).toFixed(3));
      const env = this.getTelemetryEnv();
      const audit = this.getRingStructAudit();

      return {
        medianMs,
        p95Ms,
        minMs,
        maxMs,
        meanMs,
        estFpsMedian: Number((1000.0 / Math.max(0.01, medianMs)).toFixed(2)),
        samplesMs,
        warmupFrames,
        sampleFrames,
        advanceTime,
        forceShadowRedraw,
        tRange: advanceTime ? [tStart, tEnd] : [fixedT, fixedT],
        width: this.canvas.width,
        height: this.canvas.height,
        renderMode: this.state.renderMode,
        numSegments: this.state.numSegments,
        frustumCulling: this.state.frustumCulling,
        ringStructMode: this.state.ringStructMode,
        ringStructStrength: this.state.ringStructStrength,
        ringStructReady: audit.ringStructReady,
        avgTotalDraws: Number((totalDrawsSum / sampleFrames).toFixed(2)),
        avgMainDraws: Number((mainDrawsSum / sampleFrames).toFixed(2)),
        avgGlobalShadowDraws: Number((gShadDrawsSum / sampleFrames).toFixed(2)),
        avgLocalShadowDraws: Number((lShadDrawsSum / sampleFrames).toFixed(2)),
        drawCalls: this.lastFrameTelemetry ? this.lastFrameTelemetry.drawCalls : 0,
        mainDraws: this.lastFrameTelemetry ? this.lastFrameTelemetry.mainDraws : 0,
        triangles: this.lastFrameTelemetry ? this.lastFrameTelemetry.triangles : 0,
        rendererString: env.rendererString,
        vendorString: env.vendorString,
        webglVersion: env.webglVersion,
        syncMethod: '1x1 gl.readPixels barrier',
      };
    }

    dispose() {
      this.releaseRingStructTexture('disposed');
      if (this.fallbackRingTexObj) {
        if (typeof this.fallbackRingTexObj.dispose === 'function') {
          this.fallbackRingTexObj.dispose();
        } else if (this.fallbackRingTexObj.tex) {
          this.gl.deleteTexture(this.fallbackRingTexObj.tex);
        }
        this.fallbackRingTexObj = null;
      }
      this._lastPerRingTable = [];
      this._lastRingStructAudit = null;
      return super.dispose();
    }
  }

  global.ElevatorH4dRenderer = ElevatorH4dRenderer;
  global.ELEVATOR_H4D_BASELINE_STATE = H4D_BASELINE_STATE;
  global.__h4dSha256Hex = sha256Hex;
})(window);
