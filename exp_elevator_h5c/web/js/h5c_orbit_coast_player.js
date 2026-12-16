/**
 * Starfire Experiment H5c (04-H5c-GpuBenchAndCoast) — 4-Tier Multi-Scale Orbit & Coast Player.
 *
 * Strictly subclasses unmodified `window.H5bOrbitPlayer` (which subclasses unmodified
 * `window.ElevatorH4dRenderer` -> `window.ElevatorH4bRenderer`) without modifying any H4b/H4d/H5b files.
 *
 * Exposes `window.H5cOrbitCoastPlayer` and `window.H5C_BASELINE_STATE`.
 *
 * Core Engineering Invariants:
 *   1. 4-Tier Navigation (`tier0_coast` | `tier1_global` | `tier2_approach` | `tier3_local`):
 *      - Cold Tier 1 Global boot downloads ONLY `planet_albedo_land.webp` (141,356 B),
 *        0 GLBs, 0 H6 coast PNGs, 1 draw.
 *      - Entering Tier 0 Coast from Tier 1 downloads ONLY the requested H6 coast PNG on demand
 *        and NEVER downloads ANY orbital GLBs (`orbitalGlbDownloadBytes === 0`,
 *        `livePrototypes === 0`, `ringStructLoaded === false`).
 *   2. Swappable Coast Asset-Pack & Anchor Contract (`h5c_gpu_coast_spec.json` + `setCoastAssetPack`):
 *      - H6 unmarked 720p plates are verified via SHA-256 (`crypto.subtle.digest` with pure-JS fallback)
 *        and uploaded as tracked RGBA WebGL2 textures (`LINEAR` + `CLAMP_TO_EDGE`, faithful sRGB pass-through).
 *      - Missing URL (404) or SHA-256 mismatch degrades cleanly to procedural coastal-sky/sea fallback
 *        (`uFallbackMode = 1`) with 0 uncaught errors and recovers cleanly to `"ready"` when cleared.
 *   3. Exact Float64 Global Anchor Projection (`projectGlobalAnchorToScreen`, `hitTestGlobalAnchor`):
 *      - Projects `anchor_eq_coast_01` (`[0, 0, 0]` Rp) through the exact Tier 1 camera basis & FOV
 *        used by `planet_orbit_h5b.frag.glsl` so clicking the equatorial pinpoint glint jumps to Tier 0 Coast.
 *   4. Atomic Hold-Previous-Frame + Monotonic `navigationToken` Guard + `CE-H5C-1` across ALL 4 Tiers:
 *      - Zero black frames during slow-net transitions (`T1->T0`, `T0->T3`, `T1->T3`, etc.).
 *      - Stale loads are cleanly aborted unless `ceStaleLoadHijack` (`CE-H5C-1`) is enabled.
 *   5. Decoupled Transport Clock (`trip_h4b_seg0_to_seg1_local56m`) Across All 4 Tiers:
 *      - Visiting Tier 0 Coast NEVER resets `t`, NEVER mutates `transportTaskId`, NEVER duplicates
 *        `climber_body` (`=== 1`), and advances `localT` live while `transportPlaying === true`.
 *   6. Shader Compile Timing Capture & Zero-Leak Cleanup (`totalRemainingHandles === 0, zeroLeak === true`).
 */
(function (global) {
  'use strict';

  if (!global.H5bOrbitPlayer) {
    throw new Error('H5cOrbitCoastPlayer: window.H5bOrbitPlayer must be loaded first');
  }
  if (!global.H5bOrbitMath) {
    throw new Error('H5cOrbitCoastPlayer: window.H5bOrbitMath must be loaded first');
  }

  const OM = global.H5bOrbitMath;

  // Fullscreen triangle vertex shader using gl_VertexID (3 vertices -> 1 triangle covering NDC [-1, 1]^2)
  const COAST_TRI_VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  vec2 p = vec2(
    (gl_VertexID == 1) ? 3.0 : -1.0,
    (gl_VertexID == 2) ? 3.0 : -1.0
  );
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

  const MISSING_COAST_TEST_URL =
    '/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/__missing_coast_plate_test__.png';

  const DEFAULT_COAST_ASSET_PACK = Object.freeze({
    pack_id: 'h6_coast_unmarked_720p_v1',
    grade: 'placeholder_swappable_for_h6b',
    grade_label: 'H6 Placeholder (Swappable for H6b)',
    swappable_contract: true,
    shots: {
      coast_establishing: {
        shot_id: 'coast_establishing',
        label_zh: '海岸建立镜',
        label_en: 'Shot 1 · Coast Establishing',
        camera_id: 'Cam_H6_Shot1_CoastEstablish',
        url: '/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot1_final_unmarked_720p.png',
        bytes: 1683140,
        sha256: '659b0c4e838efb629a7cbc3499a337697e455152fe4f37896daecabea6f00298',
        width: 1280,
        height: 720,
        shotIndex: 0,
      },
      coast_waterline_upward: {
        shot_id: 'coast_waterline_upward',
        label_zh: '临水仰看镜',
        label_en: 'Shot 2 · Waterline Upward',
        camera_id: 'Cam_H6_Shot2_LocalUpward',
        url: '/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot2_final_unmarked_720p.png',
        bytes: 1627766,
        sha256: 'b0d9853786255fbd07855b77b5a5a7c50efe30fdb072da1366bcb21167813e78',
        width: 1280,
        height: 720,
        shotIndex: 1,
      },
    },
  });

  const DEFAULT_COAST_ANCHOR_CONTRACT = Object.freeze({
    facility_id: 'sf_orbital_elevator_eq01',
    anchor_id: 'anchor_eq_coast_01',
    terminal_id: 'sf_orbital_elevator_10seg',
    transport_task_id: 'trip_h4b_seg0_to_seg1_local56m',
    verified_uv: [0.5, 0.5],
    verified_pixel: [512, 256],
    world_pos_rp: [0.0, 0.0, 0.0],
    zenith_axis: '+Y (exact radial zenith away from planet center)',
    seaward_axis: '+Z/+X (turquoise equatorial bay & open ocean)',
    inland_axis: '-X/-Z (continental headland cliffs & causeway approach)',
    leo_altitude_km: 842.0,
    leo_invisibility_honesty_note:
      'At 842 km LEO altitude, the 480 m H4b 10-segment terminal subtends 0.0327° (0.53 px total at 720p; 0.05 px/segment) — strictly invisible as structural detail from the coastal ground anchor.',
  });

  const H5C_BASELINE_STATE = Object.freeze({
    ...(global.H5B_BASELINE_STATE || {}),
    activeTier: 'tier1_global', // 'tier0_coast' | 'tier1_global' | 'tier2_approach' | 'tier3_local'
    coastShot: 'coast_establishing', // 'coast_establishing' | 'coast_waterline_upward'
    simulateMissingCoastUrl: false,
    simulateCoastHashMismatch: false,
  });

  function normalizeH5cTier(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (
      s === 'tier0_coast' ||
      s === 'tier0' ||
      s === '0' ||
      s === 'coast' ||
      s === 'anchor' ||
      s === 'ground'
    ) {
      return 'tier0_coast';
    }
    if (s === 'tier2_approach' || s === 'tier2' || s === '2' || s === 'approach' || s === 'mid') {
      return 'tier2_approach';
    }
    if (s === 'tier3_local' || s === 'tier3' || s === '3' || s === 'local' || s === 'h4d') {
      return 'tier3_local';
    }
    return 'tier1_global';
  }

  function tierIndexOfH5c(tier) {
    if (tier === 'tier0_coast') return 0;
    if (tier === 'tier2_approach') return 2;
    if (tier === 'tier3_local') return 3;
    return 1;
  }

  function normalizeCoastShotId(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (
      s === 'coast_waterline_upward' ||
      s === 'shot2' ||
      s === 'shot2_local_upward' ||
      s === '2' ||
      s === 'upward' ||
      s === 'waterline'
    ) {
      return 'coast_waterline_upward';
    }
    return 'coast_establishing';
  }

  function normalizePackUrl(rawUrl) {
    if (!rawUrl || typeof rawUrl !== 'string') return '';
    const trimmed = rawUrl.trim();
    if (/^(https?:|data:|blob:|\/|\.\.?\/)/i.test(trimmed)) return trimmed;
    return '/' + trimmed;
  }

  function cloneCoastPack(pack) {
    const src = pack || DEFAULT_COAST_ASSET_PACK;
    const outShots = {};
    const defShots = DEFAULT_COAST_ASSET_PACK.shots;
    const keys = Object.keys(defShots);
    for (let i = 0; i < keys.length; i++) {
      outShots[keys[i]] = { ...defShots[keys[i]] };
    }

    if (src.shots && Array.isArray(src.shots)) {
      for (let i = 0; i < src.shots.length; i++) {
        const entry = src.shots[i];
        if (!entry || typeof entry !== 'object') continue;
        const shotKey = normalizeCoastShotId(entry.shot_id || entry.id || (i === 1 ? 'shot2' : 'shot1'));
        const base = outShots[shotKey] || { shot_id: shotKey, shotIndex: i };
        outShots[shotKey] = mergeShotEntry(base, entry, shotKey);
      }
    } else if (src.shots && typeof src.shots === 'object') {
      const skeys = Object.keys(src.shots);
      for (let i = 0; i < skeys.length; i++) {
        const k = skeys[i];
        const entry = src.shots[k];
        if (!entry || typeof entry !== 'object') continue;
        const shotKey = normalizeCoastShotId(entry.shot_id || entry.id || k);
        const base = outShots[shotKey] || { shot_id: shotKey, shotIndex: shotKey === 'coast_waterline_upward' ? 1 : 0 };
        outShots[shotKey] = mergeShotEntry(base, entry, shotKey);
      }
    }

    return {
      pack_id: String(src.asset_pack_id || src.pack_id || src.id || DEFAULT_COAST_ASSET_PACK.pack_id),
      grade: String(src.asset_pack_grade || src.grade || src.asset_grade || DEFAULT_COAST_ASSET_PACK.grade),
      grade_label: String(
        src.asset_pack_grade_zh ||
        src.grade_label ||
        src.gradeLabel ||
        DEFAULT_COAST_ASSET_PACK.grade_label
      ),
      swappable_contract: src.swappable_contract !== false,
      shots: outShots,
    };
  }

  function mergeShotEntry(base, entry, shotKey) {
    const rawUrl = entry.url || entry.plate_url || entry.path || entry.repo_rel_path || base.url;
    const rawSha = entry.sha256 || entry.expected_sha256 || base.sha256;
    const rawBytes = entry.bytes !== undefined ? entry.bytes : (entry.file_bytes !== undefined ? entry.file_bytes : base.bytes);
    return {
      ...base,
      shot_id: shotKey,
      label_zh: entry.label_zh || entry.labelZh || base.label_zh || shotKey,
      label_en: entry.label_en || entry.labelEn || entry.label || base.label_en || shotKey,
      camera_id: entry.h6_camera_id || entry.camera_id || entry.cameraId || base.camera_id || shotKey,
      url: normalizePackUrl(rawUrl),
      bytes: typeof rawBytes === 'number' && isFinite(rawBytes) ? rawBytes : (base.bytes || 0),
      sha256: typeof rawSha === 'string' && rawSha.trim().length > 0 ? rawSha.trim().toLowerCase() : null,
      width: typeof entry.width === 'number' && entry.width > 0 ? entry.width : (base.width || 1280),
      height: typeof entry.height === 'number' && entry.height > 0 ? entry.height : (base.height || 720),
      shotIndex: typeof entry.shotIndex === 'number' ? entry.shotIndex : (shotKey === 'coast_waterline_upward' ? 1 : 0),
    };
  }

  function bytesToHex(uint8) {
    let hex = '';
    for (let i = 0; i < uint8.length; i++) {
      hex += uint8[i].toString(16).padStart(2, '0');
    }
    return hex;
  }

  async function computeSha256HexAsync(arrayBuffer) {
    if (
      global.crypto &&
      global.crypto.subtle &&
      typeof global.crypto.subtle.digest === 'function'
    ) {
      try {
        const digestBuf = await global.crypto.subtle.digest('SHA-256', arrayBuffer);
        return {
          hex: bytesToHex(new Uint8Array(digestBuf)),
          method: 'crypto.subtle.digest',
        };
      } catch (_) {
        // Fall through to synchronous pure-JS SHA-256 on non-secure origins
      }
    }
    if (typeof global.__h4dSha256Hex === 'function') {
      return {
        hex: global.__h4dSha256Hex(new Uint8Array(arrayBuffer)),
        method: 'pure_js_fips180_4_fallback',
      };
    }
    return { hex: null, method: 'unavailable' };
  }

  class H5cOrbitCoastPlayer extends global.H5bOrbitPlayer {
    constructor(canvas, opts) {
      const o = opts || {};
      super(canvas, {
        h5bSpecUrl: o.h5bSpecUrl || '/exp_elevator_h5b/h5b_orbit_player_spec.json',
        h5bShaderBaseUrl: o.h5bShaderBaseUrl || '/exp_elevator_h5b/web/shaders',
        h4dSpecUrl: o.h4dSpecUrl || '/exp_elevator_h4d/elevator_h4d_spec.json',
        shaderBaseUrl: o.shaderBaseUrl || '/exp_elevator_h4b/web/shaders',
        h4dShaderBaseUrl: o.h4dShaderBaseUrl || '/exp_elevator_h4d/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '/exp_elevator_h4b',
        ringStructUrl: o.ringStructUrl || '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
      });

      this.h5cSpecUrl = o.h5cSpecUrl || '../h5c_gpu_coast_spec.json';
      this.h5cShaderBaseUrl = o.h5cShaderBaseUrl || './shaders';
      this.h5cSpec = null;
      this.h5cSpecLoaded = false;

      // Swappable Coast Asset-Pack & Anchor Contract
      this.coastAssetPack = cloneCoastPack(o.coastAssetPack || DEFAULT_COAST_ASSET_PACK);
      this.coastAnchorContract = { ...DEFAULT_COAST_ANCHOR_CONTRACT };
      this.missingCoastTestUrl = o.missingCoastTestUrl || MISSING_COAST_TEST_URL;

      // H5c runtime state (extends H5b decoupled state)
      this.h5cState = {
        coastShot: 'coast_establishing',
        simulateMissingCoastUrl: false,
        simulateCoastHashMismatch: false,
      };

      // Tier 0 Coast WebGL2 pipeline & tracked on-demand textures
      this.progCoastPlate = null;
      this.coastTriVao = null;
      this._coastTextures = new Map(); // shotId -> { tex, width, height, byteLength, vramBytes, url, sha256, dispose }
      this._coastLoadPromises = new Map(); // cacheKey -> Promise
      this._coastStatus = 'idle_not_loaded'; // 'idle_not_loaded' | 'ready' | 'fallback_missing' | 'fallback_hash_mismatch'
      this._activeCoastFallback = null; // null | 'fallback_missing' | 'fallback_hash_mismatch'
      this._coastHashAudits = {};
      this._coastDownloadedShotSet = new Set();

      // Shader compile/link timing capture & key source cache (for H5cGpuBench)
      this._h5cShaderCompileTimings = [];
      this._h5cShaderSources = new Map();

      // Progressive stage & first-valid-frame wait tracking
      this.loadedStages.tier0_coast = false;
      this.loadingLedger.stages.tier0_coast = {
        loaded: false,
        downloadBytes: 0,
        vramBytes: 0,
        uploadMs: 0,
        loadedFiles: [],
        timestampMs: 0,
      };
      this._firstValidFrameWaitsMs = {};
      this._transitionWaits = [];
      this._lastH5cTelemetry = null;
    }

    /**
     * Override `_linkProgram` to capture exact compile + link wall timings for
     * `coast_plate_h5c`, `planet_orbit_h5b`, and all inherited H5b/H4d/H4b programs.
     */
    _linkProgram(vsSrc, fsSrc, label, uniformNames) {
      if (!this._h5cShaderCompileTimings) this._h5cShaderCompileTimings = [];
      if (!this._h5cShaderSources) this._h5cShaderSources = new Map();
      const t0 = performance.now();
      const res = super._linkProgram(vsSrc, fsSrc, label, uniformNames);
      const elapsedMs = Number((performance.now() - t0).toFixed(3));
      this._h5cShaderCompileTimings.push({
        label: String(label || 'unnamed'),
        compileAndLinkMs: elapsedMs,
        atMs: Number(performance.now().toFixed(2)),
        vertChars: vsSrc ? vsSrc.length : 0,
        fragChars: fsSrc ? fsSrc.length : 0,
      });
      if (label === 'planet_orbit_h5b' || label === 'coast_plate_h5c') {
        this._h5cShaderSources.set(label, {
          id: label,
          vertSrc: vsSrc,
          fragSrc: fsSrc,
        });
      }
      return res;
    }

    getShaderCompileTimings() {
      return this._h5cShaderCompileTimings.map((item) => ({ ...item }));
    }

    getKeyShaderSources() {
      const order = ['planet_orbit_h5b', 'coast_plate_h5c'];
      const out = [];
      for (let i = 0; i < order.length; i++) {
        const src = this._h5cShaderSources.get(order[i]);
        if (src) out.push({ ...src });
      }
      return out;
    }

    _applyH5cSpec(spec) {
      if (!spec || typeof spec !== 'object') return;
      if (spec.coast_asset_pack && typeof spec.coast_asset_pack === 'object') {
        this.coastAssetPack = cloneCoastPack(spec.coast_asset_pack);
      }
      const ac = spec.coast_anchor_contract || spec.anchor_contract || null;
      if (ac && typeof ac === 'object') {
        this.coastAnchorContract = {
          ...this.coastAnchorContract,
          ...ac,
          world_pos_rp: Array.isArray(ac.tier1_anchor_world_rp)
            ? ac.tier1_anchor_world_rp.slice(0, 3)
            : (Array.isArray(ac.world_pos_rp) ? ac.world_pos_rp.slice(0, 3) : this.coastAnchorContract.world_pos_rp),
          leo_invisibility_honesty_note: (ac.ground_visibility_truth && typeof ac.ground_visibility_truth.summary === 'string')
            ? ac.ground_visibility_truth.summary
            : (ac.leo_invisibility_honesty_note || this.coastAnchorContract.leo_invisibility_honesty_note),
        };
        if (typeof ac.facility_id === 'string' && ac.facility_id) this.facilityId = ac.facility_id;
        if (typeof ac.terminal_id === 'string' && ac.terminal_id) this.childTerminalId = ac.terminal_id;
        if (typeof ac.transport_task_id === 'string' && ac.transport_task_id) {
          this.transportTaskId = ac.transport_task_id;
        }
      }
    }

    /**
     * Cold Tier 1 Global Boot:
     *   - Loads optional `h5c_gpu_coast_spec.json` + tiny `coast_plate_h5c.frag.glsl` shader.
     *   - Delegates Stage 1 Global L0 boot to unmodified `H5bOrbitPlayer.init()` (ONLY 141,356 B
     *     `planet_albedo_land.webp`, 0 GLBs, 0 H6 coast PNGs, 1 draw!).
     *   - Compiles & links `coast_plate_h5c` + allocates `coastTriVao` (tracked & disposed cleanly).
     */
    async init(initOpts) {
      if (this.disposed) throw new Error('H5cOrbitCoastPlayer: Cannot init disposed player');
      const o = initOpts || {};
      const tBoot0 = performance.now();

      // Fetch optional H5c spec (fallback to /exp_elevator_h5c/h5c_gpu_coast_spec.json if relative 404s)
      const fetchSpec = async () => {
        try {
          const r1 = await fetch(this.h5cSpecUrl, { cache: 'no-cache' });
          if (r1.ok) return await r1.json();
        } catch (_) {}
        if (this.h5cSpecUrl !== '/exp_elevator_h5c/h5c_gpu_coast_spec.json') {
          try {
            const r2 = await fetch('/exp_elevator_h5c/h5c_gpu_coast_spec.json', { cache: 'no-cache' });
            if (r2.ok) return await r2.json();
          } catch (_) {}
        }
        return null;
      };

      const coastFragUrl = `${this.h5cShaderBaseUrl}/coast_plate_h5c.frag.glsl`;
      const [h5cSpecResult, coastFragSrc] = await Promise.all([
        fetchSpec(),
        super._fetchText(coastFragUrl),
      ]);

      if (h5cSpecResult && typeof h5cSpecResult === 'object') {
        this.h5cSpec = h5cSpecResult;
        this.h5cSpecLoaded = true;
        this._applyH5cSpec(h5cSpecResult);
      }

      // Always cold-boot Stage 1 Global L0 first (strict 141,356 B boot invariant)
      await super.init({ ...o, initialTier: 'tier1_global' });
      if (this.disposed) return null;

      // Compile Tier 0 Coast fullscreen-triangle shader & allocate tracked VAO (0 H6 PNG downloads!)
      const gl = this.gl;
      this.coastTriVao = gl.createVertexArray();
      this._vaos.push(this.coastTriVao);

      this.progCoastPlate = this._linkProgram(COAST_TRI_VERT, coastFragSrc, 'coast_plate_h5c', [
        'uCoastTex',
        'uViewport',
        'uTexSize',
        'uFallbackMode',
        'uShotIndex',
        'uTime',
      ]);

      const bootWaitMs = Number((performance.now() - tBoot0).toFixed(2));
      this._firstValidFrameWaitsMs.tier1_global = bootWaitMs;
      this.initTimingMs.h5cTotal = bootWaitMs;

      // Refresh initial telemetry so H5c fields & anchor projection are populated immediately
      this.renderNow();

      // Optional cold-start jump to another tier if requested explicitly
      if (o.initialTier) {
        const reqTier = normalizeH5cTier(o.initialTier);
        if (reqTier !== 'tier1_global') {
          await this.navigateToTier(reqTier, { coastShot: o.coastShot });
        }
      }

      return this.getH5cTelemetry();
    }

    // -----------------------------------------------------------------------
    // Swappable Coast Asset-Pack & Strictly On-Demand Tier 0 Coast Loading
    // -----------------------------------------------------------------------

    async setCoastAssetPack(customPack, opts) {
      if (this.disposed) throw new Error('H5cOrbitCoastPlayer: Cannot setCoastAssetPack on disposed player');
      const o = opts || {};
      this.coastAssetPack = cloneCoastPack(customPack);
      this.releaseCoastTextures('idle_not_loaded');
      this._recordEvent('coast_asset_pack_swapped', {
        packId: this.coastAssetPack.pack_id,
        grade: this.coastAssetPack.grade,
      });

      if (this.h5bState.activeTier === 'tier0_coast' && o.reloadIfActive !== false) {
        await this.ensureTier0CoastShotLoaded(this.h5cState.coastShot, { forceReload: true });
        this.renderNow();
      }
      return cloneCoastPack(this.coastAssetPack);
    }

    releaseCoastTextures(nextStatus) {
      for (const texObj of this._coastTextures.values()) {
        if (texObj && typeof texObj.dispose === 'function') {
          texObj.dispose();
        } else if (texObj && texObj.tex) {
          this.gl.deleteTexture(texObj.tex);
        }
      }
      this._coastTextures.clear();
      this._coastLoadPromises.clear();
      this._coastDownloadedShotSet.clear();
      this._coastHashAudits = {};
      this._activeCoastFallback = null;
      this._coastStatus = nextStatus || 'idle_not_loaded';
      this.loadedStages.tier0_coast = false;
      this.loadingLedger.stages.tier0_coast = {
        loaded: false,
        downloadBytes: 0,
        vramBytes: 0,
        uploadMs: 0,
        loadedFiles: [],
        timestampMs: 0,
      };
    }

    async _uploadCoastPngBufferToTexture(arrayBuffer, shotMeta, actualSha256) {
      const gl = this.gl;
      const blob = new Blob([arrayBuffer], { type: 'image/png' });
      let source = null;
      let width = shotMeta.width || 1280;
      let height = shotMeta.height || 720;
      let isBitmap = false;

      if (typeof createImageBitmap === 'function') {
        try {
          // imageOrientation: 'flipY' yields identical top-up UV orientation to UNPACK_FLIP_Y_WEBGL=true
          // while avoiding Chromium's "UNPACK_FLIP_Y_WEBGL is ignored for ImageBitmap" console warning.
          source = await createImageBitmap(blob, {
            imageOrientation: 'flipY',
            premultiplyAlpha: 'none',
            colorSpaceConversion: 'none',
          });
          width = source.width || width;
          height = source.height || height;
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
          width = source.naturalWidth || source.width || width;
          height = source.naturalHeight || source.height || height;
        } finally {
          URL.revokeObjectURL(objUrl);
        }
      }

      if (this.disposed) {
        if (isBitmap && typeof source.close === 'function') source.close();
        return null;
      }

      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, isBitmap ? false : true);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      // Faithful sRGB pass-through: raw RGBA8 upload with zero color-space conversion
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.bindTexture(gl.TEXTURE_2D, null);

      if (isBitmap && typeof source.close === 'function') {
        source.close();
      }

      const vramBytes = width * height * 4;
      let disposed = false;
      return {
        tex,
        width,
        height,
        byteLength: arrayBuffer.byteLength,
        vramBytes,
        url: shotMeta.url,
        sha256: actualSha256,
        shotId: shotMeta.shot_id,
        dispose: () => {
          if (disposed) return;
          disposed = true;
          gl.deleteTexture(tex);
        },
      };
    }

    /**
     * Strictly on-demand loader for a single Tier 0 Coast shot PNG.
     * NEVER downloads any orbital GLB prototypes or H4c ring maps.
     * Never throws uncaught errors on HTTP 404 or SHA-256 mismatch — degrades safely to procedural fallback.
     */
    async ensureTier0CoastShotLoaded(shotId, opts) {
      if (this.disposed) {
        return { reused: false, status: 'disposed', downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
      }

      const o = opts || {};
      const shotKey = normalizeCoastShotId(shotId || this.h5cState.coastShot);
      const shotMeta = (this.coastAssetPack && this.coastAssetPack.shots && this.coastAssetPack.shots[shotKey])
        || DEFAULT_COAST_ASSET_PACK.shots[shotKey];

      const simMissing = (o.simulateMissingCoastUrl !== undefined)
        ? Boolean(o.simulateMissingCoastUrl)
        : Boolean(this.h5cState.simulateMissingCoastUrl);
      const simHashMismatch = (o.simulateCoastHashMismatch !== undefined)
        ? Boolean(o.simulateCoastHashMismatch)
        : Boolean(this.h5cState.simulateCoastHashMismatch);

      const effDelay = (typeof o.delayMs === 'number' && isFinite(o.delayMs) && o.delayMs >= 0)
        ? o.delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      // Healthy cache hit (no simulated fault active)
      if (!simMissing && !simHashMismatch && !o.forceReload && this._coastTextures.has(shotKey)) {
        const cached = this._coastTextures.get(shotKey);
        this._activeCoastFallback = null;
        this._coastStatus = 'ready';
        return {
          reused: true,
          status: 'ready',
          shotId: shotKey,
          downloadDeltaBytes: 0,
          uploadMs: 0,
          texObj: cached,
        };
      }

      const targetUrl = simMissing ? this.missingCoastTestUrl : shotMeta.url;
      const expectedSha = simHashMismatch
        ? '0000000000000000000000000000000000000000000000000000000000000000'
        : (shotMeta.sha256 ? String(shotMeta.sha256).toLowerCase() : null);

      const inflightKey = `${shotKey}|${targetUrl}|${expectedSha || ''}`;
      if (this._coastLoadPromises.has(inflightKey)) {
        return this._coastLoadPromises.get(inflightKey);
      }

      const loadTask = (async () => {
        const t0 = performance.now();
        const fetchUrl = this._withDelayQuery(targetUrl, effDelay);
        try {
          const resp = await fetch(fetchUrl, { cache: 'no-store' });
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: shotKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }
          if (!resp.ok) {
            this._activeCoastFallback = 'fallback_missing';
            this._coastStatus = 'fallback_missing';
            this._coastHashAudits[shotKey] = {
              shotId: shotKey,
              url: targetUrl,
              httpStatus: resp.status,
              expected: expectedSha,
              actual: null,
              match: false,
              bytes: 0,
              status: 'fallback_missing',
              method: null,
            };
            this._recordEvent('coast_fallback_missing', { shotId: shotKey, url: targetUrl, httpStatus: resp.status });
            return {
              reused: false,
              status: 'fallback_missing',
              shotId: shotKey,
              downloadDeltaBytes: 0,
              uploadMs: Number((performance.now() - t0).toFixed(2)),
              texObj: null,
            };
          }

          const buf = await resp.arrayBuffer();
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: shotKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }

          const hashRes = await computeSha256HexAsync(buf);
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: shotKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }

          const actualSha = hashRes.hex ? hashRes.hex.toLowerCase() : null;
          const hashMatch = expectedSha ? Boolean(actualSha && actualSha === expectedSha) : true;

          this._coastHashAudits[shotKey] = {
            shotId: shotKey,
            url: targetUrl,
            httpStatus: resp.status,
            expected: expectedSha,
            actual: actualSha,
            match: hashMatch,
            bytes: buf.byteLength,
            status: hashMatch ? 'verified' : 'fallback_hash_mismatch',
            method: hashRes.method,
          };

          if (!hashMatch) {
            this._activeCoastFallback = 'fallback_hash_mismatch';
            this._coastStatus = 'fallback_hash_mismatch';
            this._recordEvent('coast_fallback_hash_mismatch', {
              shotId: shotKey,
              url: targetUrl,
              expected: expectedSha,
              actual: actualSha,
            });
            return {
              reused: false,
              status: 'fallback_hash_mismatch',
              shotId: shotKey,
              downloadDeltaBytes: 0,
              uploadMs: Number((performance.now() - t0).toFixed(2)),
              texObj: null,
            };
          }

          // Dispose old texture for this shot if force-reloading
          if (this._coastTextures.has(shotKey)) {
            const oldObj = this._coastTextures.get(shotKey);
            if (oldObj && typeof oldObj.dispose === 'function') oldObj.dispose();
            this._coastTextures.delete(shotKey);
          }

          const texObj = await this._uploadCoastPngBufferToTexture(buf, shotMeta, actualSha);
          if (this.disposed || !texObj) {
            if (texObj && typeof texObj.dispose === 'function') texObj.dispose();
            return { reused: false, status: 'disposed', shotId: shotKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }

          this._coastTextures.set(shotKey, texObj);
          this._activeCoastFallback = null;
          this._coastStatus = 'ready';
          this.loadedStages.tier0_coast = true;

          const uploadMs = Number((performance.now() - t0).toFixed(2));
          let deltaBytes = 0;
          if (!this._coastDownloadedShotSet.has(shotKey)) {
            this._coastDownloadedShotSet.add(shotKey);
            deltaBytes = buf.byteLength;
            this.loadingLedger.stages.tier0_coast.downloadBytes += buf.byteLength;
            this.loadingLedger.stages.tier0_coast.loadedFiles.push({
              id: shotKey,
              url: targetUrl,
              bytes: buf.byteLength,
              sha256: actualSha,
            });
          }

          let totalCoastVram = 0;
          for (const t of this._coastTextures.values()) {
            totalCoastVram += t.vramBytes || 0;
          }
          this.loadingLedger.stages.tier0_coast.loaded = true;
          this.loadingLedger.stages.tier0_coast.vramBytes = totalCoastVram;
          this.loadingLedger.stages.tier0_coast.uploadMs = uploadMs;
          this.loadingLedger.stages.tier0_coast.timestampMs = Number(performance.now().toFixed(2));

          this._recordEvent('stage_loaded', {
            stage: 'tier0_coast',
            shotId: shotKey,
            downloadBytes: deltaBytes,
            uploadMs,
          });

          return {
            reused: false,
            status: 'ready',
            shotId: shotKey,
            downloadDeltaBytes: deltaBytes,
            uploadMs,
            texObj,
          };
        } catch (err) {
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: shotKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }
          this._activeCoastFallback = 'fallback_missing';
          this._coastStatus = 'fallback_missing';
          this._coastHashAudits[shotKey] = {
            shotId: shotKey,
            url: targetUrl,
            httpStatus: 0,
            expected: expectedSha,
            actual: null,
            match: false,
            bytes: 0,
            status: 'fallback_missing',
            error: String(err && err.message ? err.message : err),
          };
          this._recordEvent('coast_fallback_missing', {
            shotId: shotKey,
            url: targetUrl,
            error: String(err && err.message ? err.message : err),
          });
          return {
            reused: false,
            status: 'fallback_missing',
            shotId: shotKey,
            downloadDeltaBytes: 0,
            uploadMs: Number((performance.now() - t0).toFixed(2)),
            texObj: null,
          };
        } finally {
          if (this._coastLoadPromises.get(inflightKey) === loadTask) {
            this._coastLoadPromises.delete(inflightKey);
          }
        }
      })();

      this._coastLoadPromises.set(inflightKey, loadTask);
      return loadTask;
    }

    // -----------------------------------------------------------------------
    // Exact Float64 Global Anchor Projection & Hit Testing (Tier 1 -> Tier 0)
    // -----------------------------------------------------------------------

    projectGlobalAnchorToScreen() {
      const w = Math.max(1, this.canvas ? this.canvas.width : 1280);
      const h = Math.max(1, this.canvas ? this.canvas.height : 720);
      const baseCam = OM.evalTier1GlobalCamera(this.h5bState.tier1U);
      const camSpec = OM.applyOrbitToCameraSpec(baseCam, this._orbitOverride);
      const cam = OM.extractCameraVectors(camSpec);

      const anchorWorldRp = Array.isArray(this.coastAnchorContract.world_pos_rp)
        ? this.coastAnchorContract.world_pos_rp
        : [0.0, OM.Y_ANCHOR_RP, 0.0];
      const pr = OM.projectPointFloat64(anchorWorldRp, camSpec, w, h);

      // Exact float64 ray-sphere occlusion check matching H5bOrbitMath.computeGlobalTetherOverlayUniforms
      const pos = cam.pos;
      const ocX = pos[0];
      const ocY = pos[1] + 1.0;
      const ocZ = pos[2];
      const cSphere = ocX * ocX + ocY * ocY + ocZ * ocZ - 1.0;
      let occluded = false;
      if (pr.inFront && pr.dist3d > 1e-6) {
        const dx = (anchorWorldRp[0] - pos[0]) / pr.dist3d;
        const dy = (anchorWorldRp[1] - pos[1]) / pr.dist3d;
        const dz = (anchorWorldRp[2] - pos[2]) / pr.dist3d;
        const bSphere = ocX * dx + ocY * dy + ocZ * dz;
        const disc = bSphere * bSphere - cSphere;
        if (disc >= 0.0) {
          const tHit = -bSphere - Math.sqrt(disc);
          if (pos[1] < -0.02 && tHit > 0.0 && tHit + 0.02 < pr.dist3d) {
            occluded = true;
          }
        }
      }

      const inBounds = Boolean(
        pr.inFront &&
        pr.z > 0.05 &&
        pr.sx >= 0.0 && pr.sx <= w &&
        pr.sy >= 0.0 && pr.sy <= h &&
        !occluded
      );
      const visible = Boolean(this.h5bState.activeTier === 'tier1_global' && inBounds);

      return {
        anchorId: this.coastAnchorContract.anchor_id || 'anchor_eq_coast_01',
        facilityId: this.facilityId,
        worldPosRp: [anchorWorldRp[0], anchorWorldRp[1], anchorWorldRp[2]],
        xPx: Number(pr.sx.toFixed(3)),
        yPx: Number(pr.sy.toFixed(3)),
        normX: Number((pr.sx / w).toFixed(6)),
        normY: Number((pr.sy / h).toFixed(6)),
        canvasWidth: w,
        canvasHeight: h,
        zRp: Number(pr.z.toFixed(6)),
        distRp: Number(pr.dist3d.toFixed(6)),
        inFront: Boolean(pr.inFront),
        occluded,
        inBounds,
        visible,
        activeTier: this.h5bState.activeTier,
      };
    }

    hitTestGlobalAnchor(canvasX, canvasY, radiusPx) {
      const r = (typeof radiusPx === 'number' && isFinite(radiusPx) && radiusPx > 0) ? radiusPx : 28.0;
      const proj = this.projectGlobalAnchorToScreen();
      const dx = Number(canvasX) - proj.xPx;
      const dy = Number(canvasY) - proj.yPx;
      const distPx = Math.hypot(dx, dy);
      return {
        hit: Boolean(proj.visible && distPx <= r),
        distPx: Number(distPx.toFixed(3)),
        radiusPx: r,
        projection: proj,
      };
    }

    // -----------------------------------------------------------------------
    // Atomic 4-Tier Navigation (Hold-Previous-Frame + navigationToken + CE-H5C-1)
    // -----------------------------------------------------------------------

    async navigateToTier(targetTier, opts) {
      if (this.disposed) {
        throw new Error('H5cOrbitCoastPlayer: Cannot navigateToTier on disposed player');
      }
      const o = opts || {};
      const target = normalizeH5cTier(targetTier);
      const myToken = ++this._navToken;
      const tStart = performance.now();
      const heldTier = this.h5bState.activeTier;
      const delayMs = (typeof o.delayMs === 'number' && isFinite(o.delayMs) && o.delayMs >= 0)
        ? o.delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      const requestedShot = (target === 'tier0_coast')
        ? normalizeCoastShotId(o.coastShot || this.h5cState.coastShot)
        : this.h5cState.coastShot;

      const coastFaultSim = Boolean(this.h5cState.simulateMissingCoastUrl || this.h5cState.simulateCoastHashMismatch);
      const alreadyLoaded = (
        target === 'tier1_global' ||
        (target === 'tier0_coast' && !coastFaultSim && !o.forceReload && this._coastTextures.has(requestedShot)) ||
        (target === 'tier2_approach' && this.loadedStages.tier2_approach) ||
        (target === 'tier3_local' && this.loadedStages.tier3_local)
      );

      if (!alreadyLoaded) {
        // Hold previous valid frame on canvas while target tier assets download & upload
        this.pendingLoadState = {
          active: true,
          targetTier: target,
          targetShot: target === 'tier0_coast' ? requestedShot : null,
          heldTier,
          token: myToken,
          startedAtMs: tStart,
        };
        this._recordEvent('nav_hold_start', {
          token: myToken,
          heldTier,
          targetTier: target,
          targetShot: target === 'tier0_coast' ? requestedShot : null,
          delayMs,
        });
        this._notifyNavStatus();
      } else if (this.pendingLoadState.active) {
        this.pendingLoadState = {
          active: false,
          targetTier: null,
          targetShot: null,
          heldTier: target,
          token: myToken,
          startedAtMs: 0,
        };
        this._notifyNavStatus();
      }

      let loadRes = { reused: true, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
      try {
        if (target === 'tier0_coast') {
          loadRes = await this.ensureTier0CoastShotLoaded(requestedShot, {
            delayMs,
            forceReload: Boolean(o.forceReload),
          });
        } else if (target === 'tier2_approach') {
          loadRes = await this._ensureTier2Resources(delayMs);
        } else if (target === 'tier3_local') {
          loadRes = await this._ensureTier3Resources(delayMs);
        }
      } catch (err) {
        if (myToken === this._navToken) {
          this.pendingLoadState = {
            active: false,
            targetTier: null,
            targetShot: null,
            heldTier: this.h5bState.activeTier,
            token: myToken,
            startedAtMs: 0,
          };
          this._notifyNavStatus();
        }
        throw err;
      }

      if (this.disposed) {
        return {
          switched: false,
          disposed: true,
          activeTier: this.h5bState.activeTier,
          requestedTier: target,
          token: myToken,
          currentToken: this._navToken,
        };
      }

      const isCurrent = (myToken === this._navToken);

      if (!isCurrent && !this.h5bState.ceStaleLoadHijack) {
        // Healthy monotonic token guard: discard late stale switch cleanly!
        this.loadingLedger.abortedStaleSwitches++;
        const abortResult = {
          switched: false,
          abortedStale: true,
          staleHijack: false,
          requestedTier: target,
          requestedShot: target === 'tier0_coast' ? requestedShot : null,
          activeTier: this.h5bState.activeTier,
          token: myToken,
          currentToken: this._navToken,
          downloadDeltaBytes: loadRes.downloadDeltaBytes || 0,
          waitMs: Number((performance.now() - tStart).toFixed(2)),
        };
        this._recordEvent('stale_switch_aborted', abortResult);
        this._lastNavigationResult = abortResult;
        return abortResult;
      }

      // Atomic tier switch (or deliberate CE-H5C-1 stale hijack when ceStaleLoadHijack === true)
      const isHijack = (!isCurrent && Boolean(this.h5bState.ceStaleLoadHijack));
      const prevTier = this.h5bState.activeTier;
      if (prevTier !== target && !o.keepOrbit) {
        this.resetCameraOrbit();
      }
      this.h5bState.activeTier = target;
      if (target === 'tier0_coast') {
        this.h5cState.coastShot = requestedShot;
      }

      if (isCurrent || this.pendingLoadState.token === myToken) {
        this.pendingLoadState = {
          active: false,
          targetTier: null,
          targetShot: null,
          heldTier: target,
          token: myToken,
          startedAtMs: 0,
        };
        this._notifyNavStatus();
      }

      if (isHijack) {
        this.loadingLedger.staleHijackOccurred = true;
        this.loadingLedger.staleHijackCount++;
      }

      // Atomic first-valid-frame commit (NEVER resets decoupled this.state.t!)
      const tel = this.renderNow();
      const firstValidFrameWaitMs = Number((performance.now() - tStart).toFixed(2));

      if (this._firstValidFrameWaitsMs[target] === undefined || !loadRes.reused) {
        this._firstValidFrameWaitsMs[target] = firstValidFrameWaitMs;
      }
      this._transitionWaits.push({
        fromTier: prevTier,
        toTier: target,
        coastShot: target === 'tier0_coast' ? requestedShot : null,
        reused: Boolean(loadRes.reused),
        downloadDeltaBytes: loadRes.downloadDeltaBytes || 0,
        firstValidFrameWaitMs,
        staleHijack: isHijack,
      });
      if (this._transitionWaits.length > 80) this._transitionWaits.shift();

      const navResult = {
        switched: true,
        abortedStale: false,
        staleHijack: isHijack,
        previousTier: prevTier,
        requestedTier: target,
        activeTier: this.h5bState.activeTier,
        coastShot: this.h5cState.coastShot,
        coastStatus: this._coastStatus,
        token: myToken,
        currentToken: this._navToken,
        reused: Boolean(loadRes.reused),
        downloadDeltaBytes: loadRes.downloadDeltaBytes || 0,
        firstValidFrameWaitMs,
        telemetry: tel,
      };

      this._recordEvent(isHijack ? 'stale_hijack_occurred' : 'nav_switch_committed', {
        token: myToken,
        currentToken: this._navToken,
        previousTier: prevTier,
        activeTier: target,
        coastShot: target === 'tier0_coast' ? requestedShot : null,
        reused: navResult.reused,
        downloadDeltaBytes: navResult.downloadDeltaBytes,
        firstValidFrameWaitMs,
      });
      this._lastNavigationResult = navResult;
      return navResult;
    }

    // -----------------------------------------------------------------------
    // Unified 4-Tier State Setter (`setH5cState` & `setH5bState`)
    // -----------------------------------------------------------------------

    async setH5cState(patch) {
      if (this.disposed) throw new Error('H5cOrbitCoastPlayer: Cannot setH5cState on disposed player');
      const p = { ...(patch || {}) };

      // Extract H5c-specific fields before forwarding remaining fields to H5b/H4d
      let coastFaultChanged = false;
      if (typeof p.simulateMissingCoastUrl === 'boolean') {
        if (this.h5cState.simulateMissingCoastUrl !== p.simulateMissingCoastUrl) coastFaultChanged = true;
        this.h5cState.simulateMissingCoastUrl = p.simulateMissingCoastUrl;
        delete p.simulateMissingCoastUrl;
      }
      if (typeof p.simulateCoastHashMismatch === 'boolean') {
        if (this.h5cState.simulateCoastHashMismatch !== p.simulateCoastHashMismatch) coastFaultChanged = true;
        this.h5cState.simulateCoastHashMismatch = p.simulateCoastHashMismatch;
        delete p.simulateCoastHashMismatch;
      }
      if (typeof p.ceH5c1 === 'boolean' && p.ceStaleLoadHijack === undefined) {
        p.ceStaleLoadHijack = p.ceH5c1;
        delete p.ceH5c1;
      }

      const rawShot = p.coastShot !== undefined ? p.coastShot : p.shot;
      const requestedShot = (typeof rawShot === 'string' && rawShot.length > 0)
        ? normalizeCoastShotId(rawShot)
        : null;
      delete p.coastShot;
      delete p.shot;

      const rawTier = p.activeTier !== undefined ? p.activeTier : p.tier;
      const requestedTier = (typeof rawTier === 'string' && rawTier.length > 0)
        ? normalizeH5cTier(rawTier)
        : null;
      delete p.activeTier;
      delete p.tier;

      // Apply non-tier H5b/H4d fields cleanly (preserving current activeTier while applying)
      const keepOrbit = Boolean(p.keepOrbit);
      delete p.keepOrbit;

      const hasOtherFields = Object.keys(p).length > 0;
      if (hasOtherFields) {
        // Apply via H5b's setter WITHOUT passing activeTier (so H5b never clobbers tier0_coast!)
        await super.setH5bState(p);
      }

      // Now resolve target tier & coast shot cleanly
      const effectiveTargetTier = requestedTier || this.h5bState.activeTier;

      if (
        coastFaultChanged &&
        !this.h5cState.simulateMissingCoastUrl &&
        !this.h5cState.simulateCoastHashMismatch &&
        effectiveTargetTier !== 'tier0_coast'
      ) {
        this._activeCoastFallback = null;
        this._coastStatus = this._coastTextures.size > 0 ? 'ready' : 'idle_not_loaded';
      }

      if (effectiveTargetTier === 'tier0_coast') {
        const targetShot = requestedShot || this.h5cState.coastShot;
        const needNav = (
          this.h5bState.activeTier !== 'tier0_coast' ||
          targetShot !== this.h5cState.coastShot ||
          coastFaultChanged ||
          !this._coastTextures.has(targetShot)
        );
        if (needNav) {
          await this.navigateToTier('tier0_coast', {
            coastShot: targetShot,
            keepOrbit,
          });
        } else {
          this.renderNow();
        }
      } else {
        // Remember requested shot preference even while on another tier (does NOT download it!)
        if (requestedShot) {
          this.h5cState.coastShot = requestedShot;
        }
        if (requestedTier && requestedTier !== this.h5bState.activeTier) {
          await this.navigateToTier(requestedTier, { keepOrbit });
        } else if (!hasOtherFields) {
          this.renderNow();
        }
      }

      this._syncUnifiedRafState();
      return this.getH5cTelemetry();
    }

    async setH5bState(patch) {
      return this.setH5cState(patch);
    }

    // Prevent invisible 3D orbit drags while viewing static 2D Tier 0 coast plate
    orbitBy(dxPx, dyPx) {
      if (this.disposed || !this.ready) return null;
      if (this.h5bState.activeTier === 'tier0_coast') {
        return this.renderNow();
      }
      return super.orbitBy(dxPx, dyPx);
    }

    zoomBy(wheelDeltaY) {
      if (this.disposed || !this.ready) return null;
      if (this.h5bState.activeTier === 'tier0_coast') {
        return this.renderNow();
      }
      return super.zoomBy(wheelDeltaY);
    }

    // -----------------------------------------------------------------------
    // Tier 0 Coast Plate Rendering & Unified 4-Tier Frame Dispatch
    // -----------------------------------------------------------------------

    _countClimberBodyInstances() {
      const insts = (this._currentEval && this._currentEval.instances) || [];
      let count = 0;
      for (let i = 0; i < insts.length; i++) {
        if (insts[i] && insts[i].prototype === 'climber_body') count++;
      }
      return count;
    }

    getOrbitalGlbDownloadBytes() {
      const s2 = (this.loadingLedger.stages.tier2_approach && this.loadingLedger.stages.tier2_approach.loadedFiles) || [];
      const s3 = (this.loadingLedger.stages.tier3_local && this.loadingLedger.stages.tier3_local.loadedFiles) || [];
      let sum = 0;
      const seen = new Set();
      const addFiles = (arr) => {
        for (let i = 0; i < arr.length; i++) {
          const f = arr[i];
          if (!f || !f.url) continue;
          if (/\.glb(\?|$)/i.test(f.url) && !seen.has(f.id)) {
            seen.add(f.id);
            sum += f.bytes || 0;
          }
        }
      };
      addFiles(s2);
      addFiles(s3);
      // Include any dynamically swapped prototypes (e.g., ochre cladding) loaded into prototypeCache
      for (const [pid, asset] of this.prototypeCache.entries()) {
        if (asset && !seen.has(pid)) {
          seen.add(pid);
          sum += asset.byteLength || 0;
        }
      }
      return sum;
    }

    _renderTier0CoastFrame(tSec) {
      const gl = this.gl;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);
      const shotKey = this.h5cState.coastShot;
      const shotMeta = (this.coastAssetPack && this.coastAssetPack.shots && this.coastAssetPack.shots[shotKey])
        || DEFAULT_COAST_ASSET_PACK.shots[shotKey];

      const texObj = this._coastTextures.get(shotKey) || null;
      const useFallback = Boolean(this._activeCoastFallback || !texObj || !texObj.tex);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);
      gl.clearColor(0.024, 0.055, 0.105, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      let coastDraws = 0;
      if (this.progCoastPlate && this.coastTriVao) {
        const L = this.progCoastPlate.locs;
        gl.useProgram(this.progCoastPlate.prog);
        gl.activeTexture(gl.TEXTURE0);
        const bindTex = useFallback
          ? (this.planetLandObj ? this.planetLandObj.tex : null)
          : texObj.tex;
        gl.bindTexture(gl.TEXTURE_2D, bindTex);
        if (L.uCoastTex !== null) gl.uniform1i(L.uCoastTex, 0);
        if (L.uViewport !== null) gl.uniform2f(L.uViewport, w, h);
        if (L.uTexSize !== null) {
          gl.uniform2f(
            L.uTexSize,
            texObj ? texObj.width : (shotMeta.width || 1280),
            texObj ? texObj.height : (shotMeta.height || 720)
          );
        }
        if (L.uFallbackMode !== null) gl.uniform1i(L.uFallbackMode, useFallback ? 1 : 0);
        if (L.uShotIndex !== null) gl.uniform1f(L.uShotIndex, shotMeta.shotIndex || 0.0);
        if (L.uTime !== null) gl.uniform1f(L.uTime, tSec);

        gl.bindVertexArray(this.coastTriVao);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.bindVertexArray(null);
        coastDraws = 1;
      }

      // Keep decoupled local transport kinematics strictly live even on Tier 0 Coast!
      const tripEval = this.assembly.trip.evaluate(tSec);
      const ringAudit = this.getRingStructAudit();

      return this._assembleH5bTelemetry({
        t: tripEval.t,
        y: tripEval.y,
        v: tripEval.v,
        a: tripEval.a,
        s: tripEval.s,
        phase: tripEval.phase,
        playing: this.h5bState.transportPlaying,
        atStart: tripEval.atStart,
        atEnd: tripEval.atEnd,
        isHoldingTarget: tripEval.isHoldingTarget,
        numSegments: this.state.numSegments,
        renderMode: this.state.renderMode,
        frustumCulling: this.state.frustumCulling,
        totalInstances: 0,
        liveInstances: 0,
        visibleInstances: 0,
        culledInstances: 0,
        submittedMainInstances: 0,
        visibleSegmentIds: [],
        visibleSegmentCount: 0,
        drawCalls: coastDraws,
        mainDraws: 0,
        globalShadowDraws: 0,
        shadowDraws: 0,
        localShadowDraws: 0,
        planetDraws: 0,
        coastDraws,
        triangles: coastDraws,
        instanceBufferBytes: 0,
        mainInstanceBufferBytes: 0,
        globalShadowTexelCm: 0,
        localShadowTexelCm: 0,
        localShadowWeight: 0,
        localShadowActive: false,
        localShadowCasterCount: 0,
        camDistToClimber: Number((OM.LEO_ALT_M).toFixed(1)),
        cameraStage: 'tier0_coast_plate',
        ringStructMode: ringAudit.ringStructMode,
        ringStructStrength: ringAudit.ringStructStrength,
        ringStructStatus: ringAudit.ringStructStatus,
        ringStructLoaded: ringAudit.ringStructLoaded,
        ringStructReady: false,
        ringStructDownloadBytes: ringAudit.ringStructDownloadBytes,
        ringStructVramBytes: ringAudit.ringStructVramBytes,
        ringStructTexHandleId: ringAudit.ringStructTexHandleId,
        perRingTable: ringAudit.perRingTable,
        ringStructAudit: ringAudit,
        width: w,
        height: h,
        camera: shotMeta.camera_id || shotKey,
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode: this.state.diagMode | 0,
      }, {
        altKm: 0.0,
        coastDraws,
        coastFallbackActive: useFallback,
        coastPlateWidth: texObj ? texObj.width : 0,
        coastPlateHeight: texObj ? texObj.height : 0,
      });
    }

    _assembleH5bTelemetry(baseTel, extra) {
      const prevSuppress = this._suppressBaseNotify;
      this._suppressBaseNotify = true;
      let tel = null;
      try {
        tel = super._assembleH5bTelemetry(baseTel, extra);
      } finally {
        this._suppressBaseNotify = prevSuppress;
      }

      const activeTier = this.h5bState.activeTier;
      const shotKey = this.h5cState.coastShot;
      const shotMeta = (this.coastAssetPack && this.coastAssetPack.shots && this.coastAssetPack.shots[shotKey])
        || DEFAULT_COAST_ASSET_PACK.shots[shotKey];
      const texObj = this._coastTextures.get(shotKey) || null;
      const coastFallbackActive = activeTier === 'tier0_coast'
        ? Boolean(this._activeCoastFallback || !texObj || !texObj.tex)
        : Boolean(this._activeCoastFallback);

      let coastVramBytes = 0;
      for (const t of this._coastTextures.values()) {
        coastVramBytes += t.vramBytes || 0;
      }

      const enriched = {
        ...tel,
        activeTier,
        tierIndex: tierIndexOfH5c(activeTier),
        coastDraws: activeTier === 'tier0_coast' ? (baseTel.coastDraws || 1) : 0,
        coastShot: shotKey,
        coastShotLabelZh: shotMeta.label_zh,
        coastShotLabelEn: shotMeta.label_en,
        coastStatus: this._coastStatus,
        coastFallbackActive,
        coastDownloadBytes: this.loadingLedger.stages.tier0_coast.downloadBytes || 0,
        coastVramBytes,
        coastLoadedShots: Array.from(this._coastTextures.keys()).sort(),
        coastTexHandles: this._coastTextures.size,
        coastAssetPackId: this.coastAssetPack.pack_id,
        coastAssetGrade: this.coastAssetPack.grade,
        coastAssetGradeLabel: this.coastAssetPack.grade_label,
        coastSwappableContract: Boolean(this.coastAssetPack.swappable_contract),
        coastAnchorContract: { ...this.coastAnchorContract },
        coastHashAudits: { ...this._coastHashAudits },
        simulateMissingCoastUrl: Boolean(this.h5cState.simulateMissingCoastUrl),
        simulateCoastHashMismatch: Boolean(this.h5cState.simulateCoastHashMismatch),
        orbitalGlbDownloadBytes: this.getOrbitalGlbDownloadBytes(),
        climberBodyCount: this._countClimberBodyInstances(),
        globalAnchorProjection: this.projectGlobalAnchorToScreen(),
        h5cSpecLoaded: this.h5cSpecLoaded,
        shaderCompileTimings: this.getShaderCompileTimings(),
      };

      this._lastH5bTelemetry = enriched;
      this._lastH5cTelemetry = enriched;
      this.lastFrameTelemetry = enriched;
      this._notifyFrame(enriched);
      return enriched;
    }

    renderFrame(tOverride) {
      if (!this.ready || this.disposed || !this.assembly) return null;
      if (this.h5bState.activeTier === 'tier0_coast') {
        const dur = this.assembly.trip.duration_s;
        const tSec = (typeof tOverride === 'number' && isFinite(tOverride))
          ? Math.min(dur, Math.max(0.0, tOverride))
          : Math.min(dur, Math.max(0.0, this.state.t));
        this.state.t = tSec;
        if (this.tripController) this.tripController.scrubTo(tSec);
        return this._renderTier0CoastFrame(tSec);
      }
      return super.renderFrame(tOverride);
    }

    // -----------------------------------------------------------------------
    // Telemetry, Loading Report, Handle Stats, Sync Benchmark & Disposal
    // -----------------------------------------------------------------------

    getH5cTelemetry() {
      this._syncStage4LedgerFromH4d();
      if (!this._lastH5cTelemetry && this.ready && !this.disposed) {
        return this.renderNow();
      }
      if (!this._lastH5cTelemetry) return null;
      let coastVramBytes = 0;
      for (const t of this._coastTextures.values()) {
        coastVramBytes += t.vramBytes || 0;
      }
      return {
        ...this._lastH5cTelemetry,
        activeTier: this.h5bState.activeTier,
        tierIndex: tierIndexOfH5c(this.h5bState.activeTier),
        coastShot: this.h5cState.coastShot,
        coastStatus: this._coastStatus,
        coastDownloadBytes: this.loadingLedger.stages.tier0_coast.downloadBytes || 0,
        coastVramBytes,
        coastLoadedShots: Array.from(this._coastTextures.keys()).sort(),
        coastTexHandles: this._coastTextures.size,
        orbitalGlbDownloadBytes: this.getOrbitalGlbDownloadBytes(),
        climberBodyCount: this._countClimberBodyInstances(),
        loadedStages: { ...this.loadedStages },
        pendingLoadState: { ...this.pendingLoadState },
        navToken: this._navToken,
        abortedStaleSwitches: this.loadingLedger.abortedStaleSwitches,
        staleHijackOccurred: this.loadingLedger.staleHijackOccurred,
        globalAnchorProjection: this.disposed ? null : this.projectGlobalAnchorToScreen(),
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    getH5bTelemetry() {
      return this.getH5cTelemetry();
    }

    getGpuHandleStats() {
      const base = super.getGpuHandleStats();
      let coastTexHandles = 0;
      let coastVramBytes = 0;
      for (const texObj of this._coastTextures.values()) {
        if (texObj && texObj.tex) {
          coastTexHandles++;
          coastVramBytes += texObj.vramBytes || 0;
        }
      }
      return {
        ...base,
        textures: base.textures + coastTexHandles,
        totalHandles: base.totalHandles + coastTexHandles,
        totalGpuBytes: base.totalGpuBytes + coastVramBytes,
        sharedTextureVramBytes: base.sharedTextureVramBytes + coastVramBytes,
        coastTexHandles,
        coastVramBytes,
        coastLoadedShots: Array.from(this._coastTextures.keys()).sort(),
        orbitalGlbLivePrototypes: base.livePrototypes,
        activeTier: this.h5bState.activeTier,
        loadedStages: { ...this.loadedStages },
      };
    }

    getLoadingReport() {
      const base = super.getLoadingReport();
      const st0 = this.loadingLedger.stages.tier0_coast;
      let coastVramBytes = 0;
      for (const texObj of this._coastTextures.values()) {
        coastVramBytes += texObj.vramBytes || 0;
      }
      const coastDownloadBytes = st0.downloadBytes || 0;
      return {
        ...base,
        activeTier: this.h5bState.activeTier,
        loadedStages: { ...this.loadedStages },
        stages: {
          tier0_coast: { ...st0, vramBytes: coastVramBytes, loadedFiles: st0.loadedFiles.slice() },
          ...base.stages,
        },
        coastDownloadBytes,
        coastVramBytes,
        coastLoadedShots: Array.from(this._coastTextures.keys()).sort(),
        coastTexHandles: this._coastTextures.size,
        coastStatus: this._coastStatus,
        coastHashAudits: { ...this._coastHashAudits },
        coastAssetPackId: this.coastAssetPack.pack_id,
        coastAssetGrade: this.coastAssetPack.grade,
        orbitalGlbDownloadBytes: this.getOrbitalGlbDownloadBytes(),
        initialBootDownloadBytes: base.initialBootDownloadBytes,
        totalDownloadBytes: base.totalDownloadBytes + coastDownloadBytes,
        totalVramBytes: base.totalVramBytes + coastVramBytes,
        firstValidFrameWaitsMs: { ...this._firstValidFrameWaitsMs },
        transitionHistory: this._transitionWaits.slice(),
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    benchmarkSync(opts) {
      if (!this.ready || this.disposed) {
        throw new Error('H5cOrbitCoastPlayer: Cannot benchmark before init or after dispose');
      }
      const o = opts || {};
      const tier = this.h5bState.activeTier;

      if (tier === 'tier0_coast' || (tier === 'tier2_approach' && o.forceShadowRedraw)) {
        const warmupFrames = (typeof o.warmupFrames === 'number' && o.warmupFrames >= 0) ? Math.floor(o.warmupFrames) : 2;
        const sampleFrames = (typeof o.sampleFrames === 'number' && o.sampleFrames >= 1) ? Math.floor(o.sampleFrames) : 5;
        const forceShadowRedraw = Boolean(o.forceShadowRedraw);
        if (typeof o.width === 'number' && typeof o.height === 'number' && o.width > 0 && o.height > 0) {
          this.resize(o.width, o.height);
        }

        const gl = this.gl;
        const px = new Uint8Array(4);
        const wasDemoPlaying = this.h5bState.demoPlaying;
        const wasTransportPlaying = this.h5bState.transportPlaying;
        this.h5bState.demoPlaying = false;
        this.h5bState.transportPlaying = false;
        this._syncUnifiedRafState();

        for (let i = 0; i < warmupFrames; i++) {
          if (forceShadowRedraw && tier === 'tier2_approach') {
            this._shadowDirty = true;
            this._lastTier2ShadowKey = '';
          }
          this.renderNow();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        }

        const samplesMs = [];
        let totalDrawsSum = 0;
        let mainDrawsSum = 0;
        let gShadDrawsSum = 0;
        for (let i = 0; i < sampleFrames; i++) {
          if (forceShadowRedraw && tier === 'tier2_approach') {
            this._shadowDirty = true;
            this._lastTier2ShadowKey = '';
          }
          const f0 = performance.now();
          const tel = this.renderNow();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
          samplesMs.push(Number((performance.now() - f0).toFixed(3)));
          if (tel) {
            totalDrawsSum += tel.drawCalls || 0;
            mainDrawsSum += tel.mainDraws || 0;
            gShadDrawsSum += tel.globalShadowDraws || 0;
          }
        }

        this.h5bState.demoPlaying = wasDemoPlaying;
        this.h5bState.transportPlaying = wasTransportPlaying;
        this._syncUnifiedRafState();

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

        return {
          activeTier: tier,
          medianMs,
          p95Ms,
          minMs,
          maxMs,
          meanMs,
          estFpsMedian: Number((1000.0 / Math.max(0.01, medianMs)).toFixed(2)),
          samplesMs,
          warmupFrames,
          sampleFrames,
          forceShadowRedraw,
          width: this.canvas.width,
          height: this.canvas.height,
          avgTotalDraws: Number((totalDrawsSum / sampleFrames).toFixed(2)),
          avgMainDraws: Number((mainDrawsSum / sampleFrames).toFixed(2)),
          avgGlobalShadowDraws: Number((gShadDrawsSum / sampleFrames).toFixed(2)),
          avgLocalShadowDraws: 0,
          rendererString: env.rendererString,
          vendorString: env.vendorString,
          webglVersion: env.webglVersion,
          syncMethod: '1x1 gl.readPixels barrier',
        };
      }

      return super.benchmarkSync(opts);
    }

    dispose() {
      this.releaseCoastTextures('disposed');
      this.progCoastPlate = null;
      this.coastTriVao = null;
      this._lastH5cTelemetry = null;
      this._h5cShaderSources.clear();
      // Note: progCoastPlate (in this._programs) and coastTriVao (in this._vaos)
      // are cleanly deleted by super.dispose() -> ElevatorH4bRenderer.dispose().
      return super.dispose();
    }
  }

  global.H5cOrbitCoastPlayer = H5cOrbitCoastPlayer;
  global.H5C_BASELINE_STATE = H5C_BASELINE_STATE;
  global.H5C_DEFAULT_COAST_ASSET_PACK = DEFAULT_COAST_ASSET_PACK;
  global.H5C_DEFAULT_COAST_ANCHOR_CONTRACT = DEFAULT_COAST_ANCHOR_CONTRACT;
})(window);
