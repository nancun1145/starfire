/**
 * Starfire Experiment H5b — Multi-Scale Real-Time WebGL2 Orbit-to-Elevator Player.
 *
 * Subclasses unmodified `window.ElevatorH4dRenderer` (loaded after unmodified H4b + H4d scripts).
 * Exposes `window.H5bOrbitPlayer` and `window.H5B_BASELINE_STATE`.
 *
 * Core Engineering Invariants:
 *   1. True 4-Step Progressive On-Demand Loading (ZERO eager GLB / shadow / H4c download on Global L0):
 *      - Stage 1 (Boot / Global L0): ONLY `quadVao`, `progOrbitPlanet`, `progOrbitPlanetDepth`,
 *        and `planet_albedo_land.webp` (141,356 B). 0 GLBs, 0 shadow FBOs, 0 H4c ring texture.
 *      - Stage 2 (Tier 2 Approach): Compiles H4b/H4d mesh & shadow programs, creates global/local
 *        shadow FBOs + `instanceVbo`, loads `f3_impasto_brush_512.png`, `diag_uv_checker_1024.png`,
 *        and ONLY the 4 tower GLBs (`tether_core`, `standard_segment_core`, `cladding_bone_ceramic_v1`,
 *        `coupling_ring` with SHA-256 verification).
 *      - Stage 3 (Tier 3 Local): Loads ONLY the 3 climber GLBs (`climber_body`, `climber_roller_wheel`,
 *        `climber_brake_pad`). Does NOT eagerly download `coupling_ring_struct_B_1024.png`.
 *      - Stage 4 (Tier 3 Close-Up): Delegates strictly to unmodified H4d `RingAuto` (`diamFracH >= 0.14`)
 *        lazy prefetch on Texture Unit 8.
 *   2. Atomic Tier Navigation with Hold-Previous-Valid-Frame & Monotonic `navigationToken`:
 *      - Never clears or flashes a black frame while fetching a new tier under slow networks.
 *      - Discards stale loads cleanly when a newer navigation supersedes them (unless diagnostic
 *        counterexample `ceStaleLoadHijack` is intentionally enabled for CE-H5B-1 verification).
 *   3. Decoupled Facility, Camera & Transport Clock:
 *      - Manual tier jumps NEVER reset `this.state.t` (`trip_h4b_seg0_to_seg1_local56m`).
 *      - Transport clock can run continuously even while viewing Tier 1 or Tier 2.
 *   4. Zero Float32 Jitter Across 5 Orders of Magnitude:
 *      - Float64-derived O(1) normalized uniforms drive both Global L0 (`R = 1.0 Rp`) and
 *        Mid-Orbit physical `R = 6,378 km @ h = 842 km` planet backdrop & depth prepass.
 *   5. Zero-Leak Disposal:
 *      - `dispose()` frees every H5b + inherited H4d/H4b WebGL handle and cancels rAF (`0` remaining).
 */
(function (global) {
  'use strict';

  if (!global.ElevatorH4dRenderer) {
    throw new Error('H5bOrbitPlayer: window.ElevatorH4dRenderer must be loaded first');
  }
  if (!global.H5bOrbitMath) {
    throw new Error('H5bOrbitPlayer: window.H5bOrbitMath must be loaded first');
  }

  const OM = global.H5bOrbitMath;
  const DEG2RAD = Math.PI / 180.0;

  const QUAD_VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  const vec2 pos[4] = vec2[4](
    vec2(-1.0, -1.0),
    vec2( 1.0, -1.0),
    vec2(-1.0,  1.0),
    vec2( 1.0,  1.0)
  );
  vec2 p = pos[gl_VertexID];
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

  const ORBIT_PLANET_DEPTH_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec3 uOcNorm;
uniform float uCNorm;
uniform float uPlanetRadius;
uniform mat4 uViewProj;
void main() {
  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rayDir = normalize(
    uCamFwd +
    uCamRight * (ndc.x * uAspect * uTanHalfFov) +
    uCamUp * (ndc.y * uTanHalfFov)
  );
  float b = dot(uOcNorm, rayDir);
  float disc = b * b - uCNorm;
  if (disc < 0.0) {
    gl_FragDepth = 1.0;
    fragColor = vec4(0.0);
    return;
  }
  float tHitRp = -b - sqrt(max(disc, 0.0));
  if (tHitRp <= 0.0) {
    gl_FragDepth = 1.0;
    fragColor = vec4(0.0);
    return;
  }
  vec3 hitPos = uCamPos + rayDir * (tHitRp * uPlanetRadius);
  vec4 clip = uViewProj * vec4(hitPos, 1.0);
  gl_FragDepth = (clip.w <= 0.0) ? 1.0 : clamp((clip.z / clip.w) * 0.5 + 0.5, 0.0, 1.0);
  fragColor = vec4(0.0);
}
`;

  const COPY_TEX_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform sampler2D uTex;
void main() {
  fragColor = texture(uTex, vUv);
}
`;

  const PLANET_DEPTH_H4B_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform vec3 uCamPos;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamFwd;
uniform float uAspect;
uniform float uTanHalfFov;
uniform vec3 uPlanetCenter;
uniform float uPlanetRadius;
uniform mat4 uViewProj;
void main() {
  vec2 ndc = vUv * 2.0 - 1.0;
  vec3 rayDir = normalize(
    uCamFwd +
    uCamRight * (ndc.x * uAspect * uTanHalfFov) +
    uCamUp * (ndc.y * uTanHalfFov)
  );
  vec3 oc = uCamPos - uPlanetCenter;
  float b = dot(oc, rayDir);
  float c = dot(oc, oc) - uPlanetRadius * uPlanetRadius;
  float disc = b * b - c;
  if (disc < 0.0) {
    gl_FragDepth = 1.0;
    fragColor = vec4(0.0);
    return;
  }
  float tHit = -b - sqrt(disc);
  if (tHit <= 0.0) {
    gl_FragDepth = 1.0;
    fragColor = vec4(0.0);
    return;
  }
  vec3 hitPos = uCamPos + rayDir * tHit;
  vec4 clip = uViewProj * vec4(hitPos, 1.0);
  gl_FragDepth = clamp((clip.z / clip.w) * 0.5 + 0.5, 0.0, 1.0);
  fragColor = vec4(0.0);
}
`;

  const TOWER_PROTOTYPE_IDS = Object.freeze([
    'tether_core',
    'standard_segment_core',
    'cladding_bone_ceramic_v1',
    'coupling_ring',
  ]);

  const CLIMBER_PROTOTYPE_IDS = Object.freeze([
    'climber_body',
    'climber_roller_wheel',
    'climber_brake_pad',
  ]);

  const CLIMBER_PROTO_SET = new Set(CLIMBER_PROTOTYPE_IDS);

  const H5B_BASELINE_STATE = Object.freeze({
    mode: 'manual_tier',            // 'manual_tier' | 'auto_demo'
    activeTier: 'tier1_global',     // 'tier1_global' | 'tier2_approach' | 'tier3_local'
    tier1U: 0.0,                    // [0, 1] along Global L0 arc
    tier2U: OM.tier2UForPreset('key_1800m'), // [0, 1] along Mid Approach (default D = 1800 m)
    tier2Preset: 'key_1800m',       // 'start_2400m' | 'key_1800m' | 'end_841m' | 'custom'
    demoT: 0.0,                     // [0.0, 14.2]
    demoPlaying: false,
    transportPlaying: false,        // decoupled local climber clock this.state.t in [0, 10]
    displayMode: 'display_enhanced', // 'display_enhanced' | 'true_geometric'
    simulatedSlowDelayMs: 0,
    ceStaleLoadHijack: false,
    orbitAtmoGainOverride: null,
  });

  function clampNum(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function normalizeTier(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (s === 'tier2_approach' || s === 'tier2' || s === '2' || s === 'approach' || s === 'mid') {
      return 'tier2_approach';
    }
    if (s === 'tier3_local' || s === 'tier3' || s === '3' || s === 'local' || s === 'h4d') {
      return 'tier3_local';
    }
    return 'tier1_global';
  }

  function normalizeDisplayMode(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (s === 'true_geometric' || s === 'true' || s === 'geometric' || s === '0' || s === 'false') {
      return 'true_geometric';
    }
    return 'display_enhanced';
  }

  function normalizePlayMode(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (s === 'auto_demo' || s === 'demo' || s === 'auto') return 'auto_demo';
    return 'manual_tier';
  }

  function tierIndexOf(tier) {
    if (tier === 'tier2_approach') return 2;
    if (tier === 'tier3_local') return 3;
    return 1;
  }

  class H5bOrbitPlayer extends global.ElevatorH4dRenderer {
    constructor(canvas, opts) {
      const o = opts || {};
      super(canvas, {
        h4dSpecUrl: o.h4dSpecUrl || '/exp_elevator_h4d/elevator_h4d_spec.json',
        shaderBaseUrl: o.shaderBaseUrl || '/exp_elevator_h4b/web/shaders',
        h4dShaderBaseUrl: o.h4dShaderBaseUrl || '/exp_elevator_h4d/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '/exp_elevator_h4b',
        ringStructUrl: o.ringStructUrl || '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
      });

      this.h5bSpecUrl = o.h5bSpecUrl || '../h5b_orbit_player_spec.json';
      this.h5bShaderBaseUrl = o.h5bShaderBaseUrl || './shaders';
      this.h5bSpec = null;
      this.h5bSpecLoaded = false;

      // H5b-specific multi-scale shaders (tracked in this._programs via _linkProgram)
      this.progOrbitPlanet = null;
      this.progOrbitPlanetDepth = null;

      // Precomputed planet orientation matrices (column-major Float32Array(9))
      this._eqPlanetBasis = OM.buildEquatorialPlanetBasis();
      this._h4bLocalBasis = OM.buildH4bLocalBasis(0.22, 0.16);

      // Facility & task identifiers (decoupled from active tier!)
      this.facilityId = 'sf_orbital_elevator_eq01';
      this.childTerminalId = 'sf_orbital_elevator_10seg';
      this.transportTaskId = 'trip_h4b_seg0_to_seg1_local56m';

      // H5b runtime state (decoupled from H4d local transport state)
      this.h5bState = { ...H5B_BASELINE_STATE };
      this.state.simulatedSlowDelayMs = 0;

      // Progressive 4-stage loading ledger & idempotency promises
      this.loadedStages = {
        tier1_global: false,
        tier2_approach: false,
        tier3_local: false,
        tier3_ring_struct: false,
      };
      this._tier2Promise = null;
      this._tier3Promise = null;
      this._activeFetchDelayMs = 0;

      // Atomic navigation guard (Hold-Previous-Valid-Frame + monotonic token)
      this._navToken = 0;
      this.pendingLoadState = {
        active: false,
        targetTier: null,
        heldTier: 'tier1_global',
        token: 0,
        startedAtMs: 0,
      };
      this._onNavStatusCallbacks = new Set();
      this._suppressBaseNotify = false;

      // Tier 2 cached shadow key
      this._lastTier2ShadowKey = '';
      this._lastTier2TetherMetrics = null;
      this._lastTier1TetherOverlay = null;
      this._lastH5bTelemetry = null;
      this._lastNavigationResult = null;
      this._demoCutLoadInFlight = false;

      // Exact per-stage byte & event accounting
      this.loadingLedger = {
        stages: {
          tier1_global: {
            loaded: false,
            downloadBytes: 0,
            vramBytes: 0,
            uploadMs: 0,
            loadedFiles: [],
            timestampMs: 0,
          },
          tier2_approach: {
            loaded: false,
            downloadBytes: 0,
            vramBytes: 0,
            uploadMs: 0,
            loadedFiles: [],
            timestampMs: 0,
          },
          tier3_local: {
            loaded: false,
            downloadBytes: 0,
            vramBytes: 0,
            uploadMs: 0,
            loadedFiles: [],
            timestampMs: 0,
          },
          tier3_ring_struct: {
            loaded: false,
            downloadBytes: 0,
            vramBytes: 0,
            uploadMs: 0,
            loadedFiles: [],
            timestampMs: 0,
          },
        },
        abortedStaleSwitches: 0,
        staleHijackOccurred: false,
        staleHijackCount: 0,
        events: [],
      };
    }

    onNavStatus(cb) {
      if (typeof cb === 'function') this._onNavStatusCallbacks.add(cb);
      return () => this._onNavStatusCallbacks.delete(cb);
    }

    _notifyNavStatus() {
      const snap = { ...this.pendingLoadState };
      for (const cb of this._onNavStatusCallbacks) {
        try {
          cb(snap);
        } catch (err) {
          console.error('H5bOrbitPlayer onNavStatus error:', err);
        }
      }
    }

    _notifyFrame(telemetry) {
      if (this._suppressBaseNotify) return;
      super._notifyFrame(telemetry);
    }

    _withDelayQuery(url, delayMsOverride) {
      const ms = (typeof delayMsOverride === 'number' && isFinite(delayMsOverride) && delayMsOverride > 0)
        ? Math.round(delayMsOverride)
        : Math.round(
          (this._activeFetchDelayMs > 0 ? this._activeFetchDelayMs : 0) ||
          this.h5bState.simulatedSlowDelayMs ||
          this.state.simulatedSlowDelayMs ||
          0
        );
      if (ms <= 0) return url;
      const sep = url.includes('?') ? '&' : '?';
      return `${url}${sep}delay_ms=${ms}`;
    }

    _recordEvent(type, details) {
      this.loadingLedger.events.push({
        type,
        atMs: Number(performance.now().toFixed(2)),
        ...(details || {}),
      });
      if (this.loadingLedger.events.length > 200) {
        this.loadingLedger.events.shift();
      }
    }

    // -----------------------------------------------------------------------
    // Stage 1: Minimal Global L0 Boot (ONLY planet_albedo_land.webp = 141 KB!)
    // -----------------------------------------------------------------------

    async init(initOpts) {
      if (this.disposed) throw new Error('H5bOrbitPlayer: Cannot init disposed player');
      const o = initOpts || {};
      const t0 = performance.now();
      const gl = this.gl;

      // 1. Fetch H5b spec (optional non-fatal fallback if absent), H4d spec, and H4b spec
      const baseHref = (global.location && global.location.href) ? global.location.href : 'http://127.0.0.1/';
      try {
        this._h4dSpecResolvedUrl = new URL(this.h4dSpecUrl, baseHref).href;
      } catch (_) {
        this._h4dSpecResolvedUrl = null;
      }

      const [h5bSpecResult, h4dResp] = await Promise.all([
        fetch(this.h5bSpecUrl, { cache: 'no-cache' })
          .then((r) => (r.ok ? r.json() : null))
          .catch(() => null),
        fetch(this.h4dSpecUrl, { cache: 'no-cache' }),
      ]);

      if (h5bSpecResult && typeof h5bSpecResult === 'object') {
        this.h5bSpec = h5bSpecResult;
        this.h5bSpecLoaded = true;
        this._applyH5bSpec(h5bSpecResult);
      }

      if (!h4dResp.ok) {
        throw new Error(`H5bOrbitPlayer: Failed to load H4d spec ${this.h4dSpecUrl} (HTTP ${h4dResp.status})`);
      }
      this.h4dSpec = await h4dResp.json();
      this._applyH4dPolicyFromOverlay(this.h4dSpec);

      if (this.h4dSpec && typeof this.h4dSpec.base_spec_rel_path === 'string' && this.h4dSpec.base_spec_rel_path.length > 0) {
        if (this._h4dSpecResolvedUrl && typeof URL === 'function') {
          this.specUrl = new URL(this.h4dSpec.base_spec_rel_path, this._h4dSpecResolvedUrl).href;
        } else {
          this.specUrl = '/exp_elevator_h4b/elevator_h4b_spec.json';
        }
      } else {
        this.specUrl = '/exp_elevator_h4b/elevator_h4b_spec.json';
      }

      try {
        this._specResolvedUrl = new URL(this.specUrl, baseHref).href;
      } catch (_) {
        this._specResolvedUrl = null;
      }

      const h4bResp = await fetch(this.specUrl, { cache: 'no-cache' });
      if (!h4bResp.ok) {
        throw new Error(`H5bOrbitPlayer: Failed to load H4b spec ${this.specUrl} (HTTP ${h4bResp.status})`);
      }
      this.spec = await h4bResp.json();
      this._h4dConfigSynced = false;
      this._syncH4dConfigFromSpec();

      // Sync shadow cascade config from spec (will only allocate FBOs in Stage 2)
      const lsc = this.spec
        && this.spec.render_modes
        && this.spec.render_modes.C_instanced_local_shadow
        && this.spec.render_modes.C_instanced_local_shadow.local_shadow_cascade;
      if (lsc) {
        if (typeof lsc.resolution === 'number' && lsc.resolution > 0) this.localShadowSize = lsc.resolution | 0;
        if (typeof lsc.half_extent_m === 'number' && lsc.half_extent_m > 0) this.localShadowHalfExtentM = lsc.half_extent_m;
      }

      // Sync planet orientation bases from H4b & H5b specs
      const pl = this.spec && this.spec.planet;
      if (pl && typeof pl.axial_tilt_rad === 'number' && typeof pl.rot_y_fixed_rad === 'number') {
        this._h4bLocalBasis = OM.buildH4bLocalBasis(pl.axial_tilt_rad, pl.rot_y_fixed_rad);
      }

      // 2. Build CPU-only 10-segment assembly & decoupled trip controller (ZERO network fetches!)
      const cfg = this._buildAssemblyConfigFromState();
      this.assembly = this.M.buildAssembly(this.spec, cfg);
      this._assemblyVersion = 1;
      const evalT = clampNum(this.state.t, 0.0, this.assembly.trip.duration_s);
      this._currentEval = this.M.evaluateAssemblyAt(this.assembly, evalT);
      this._currentInstances = this._currentEval.instances;
      this.tripController = this.M.createTripController(this.assembly.trip, {
        initialT: evalT,
        playing: false,
      });

      // 3. Stage 1 GPU Init: ONLY quadVao + progOrbitPlanet + progOrbitPlanetDepth + planet_albedo_land.webp
      const ts1 = performance.now();
      const orbitPlanetFragUrl = `${this.h5bShaderBaseUrl}/planet_orbit_h5b.frag.glsl`;
      const specTex = (this.spec && this.spec.textures) || {};
      const planetAlbedoUrl = this._resolveAssetUrl(
        specTex.planet_albedo_land
        || (this.spec.planet && this.spec.planet.albedo_land_local_url)
        || '../exp_elevator_h4/assets/textures/planet_albedo_land.webp'
      );

      const [orbitPlanetSrc, planetLandObj] = await Promise.all([
        super._fetchText(orbitPlanetFragUrl),
        this.L.loadExternalTexture(gl, planetAlbedoUrl, {
          flipY: false,
          mipmaps: true,
          wrapS: 'REPEAT',
          wrapT: 'CLAMP_TO_EDGE',
        }),
      ]);

      if (this.disposed) {
        if (planetLandObj && typeof planetLandObj.dispose === 'function') planetLandObj.dispose();
        return null;
      }

      this.quadVao = gl.createVertexArray();
      this._vaos.push(this.quadVao);

      this.progOrbitPlanet = this._linkProgram(QUAD_VERT, orbitPlanetSrc, 'planet_orbit_h5b', [
        'uAlbedoTex', 'uHasAlbedo',
        'uCamRight', 'uCamUp', 'uCamFwd',
        'uAspect', 'uTanHalfFov', 'uResolution',
        'uOcNorm', 'uCNorm', 'uUpPlanet',
        'uSinAh', 'uCosAh', 'uAlphaH', 'uScaleHalo',
        'uWorldToPlanetMat',
        'uSunDirWorld', 'uAtmoHaloRgb', 'uRimRgb', 'uNightCityTint',
        'uCityIntensity', 'uCloudOpacity', 'uDesatAmount', 'uHorizonAtmoGain', 'uTime',
        'uDrawGlobalTether', 'uTetherP0Px', 'uTetherP1Px',
        'uTetherSMinMax', 'uTetherDMinMax', 'uTetherPxWidth', 'uSunOnRight',
        'uGlint0', 'uGlint1', 'uGlint2',
      ]);

      this.progOrbitPlanetDepth = this._linkProgram(QUAD_VERT, ORBIT_PLANET_DEPTH_FRAG, 'planet_orbit_h5b_depth', [
        'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
        'uAspect', 'uTanHalfFov',
        'uOcNorm', 'uCNorm', 'uPlanetRadius', 'uViewProj',
      ]);

      this.planetLandObj = planetLandObj;
      this._sharedTexObjs = [planetLandObj];

      const stage1UploadMs = Number((performance.now() - ts1).toFixed(2));
      const albedoBytes = planetLandObj.byteLength || 141356;
      this.loadedStages.tier1_global = true;
      this.loadingLedger.stages.tier1_global = {
        loaded: true,
        downloadBytes: albedoBytes,
        vramBytes: planetLandObj.vramBytes || 0,
        uploadMs: stage1UploadMs,
        loadedFiles: [
          { id: 'planet_albedo_land', url: planetAlbedoUrl, bytes: albedoBytes },
        ],
        timestampMs: Number(performance.now().toFixed(2)),
      };
      this._recordEvent('stage_loaded', {
        stage: 'tier1_global',
        downloadBytes: albedoBytes,
        uploadMs: stage1UploadMs,
      });

      this.initTimingMs.stage1GlobalL0 = stage1UploadMs;
      this.initTimingMs.total = Number((performance.now() - t0).toFixed(2));

      this.h5bState.activeTier = 'tier1_global';
      this.ready = true;

      // Always render initial Global L0 frame immediately (ZERO black frame)
      this.renderNow();

      // Optional cold-start jump directly to Tier 2 or Tier 3 if requested
      if (o.initialTier && normalizeTier(o.initialTier) !== 'tier1_global') {
        await this.navigateToTier(normalizeTier(o.initialTier));
      }

      return this.getH5bTelemetry();
    }

    _applyH5bSpec(spec) {
      if (!spec || typeof spec !== 'object') return;
      const fm = spec.facility_and_task || spec.facility_mapping || {};
      if (typeof fm.facility_id === 'string' && fm.facility_id) this.facilityId = fm.facility_id;
      const termId = fm.terminal_id || fm.child_orbital_terminal_id;
      if (typeof termId === 'string' && termId) {
        this.childTerminalId = termId;
      }
      if (typeof fm.transport_task_id === 'string' && fm.transport_task_id) {
        this.transportTaskId = fm.transport_task_id;
      }

      const gs = (spec.scale_separation && spec.scale_separation.test_physical_layout)
        || (spec.scale_separation_contract && spec.scale_separation_contract.global_physical_schematic)
        || spec.global_physical_schematic
        || null;
      if (gs) {
        const spinAxis = Array.isArray(gs.spin_axis_unit_sf) ? gs.spin_axis_unit_sf : OM.DEFAULT_SPIN_AXIS_SF;
        const anchorLon = (typeof gs.equator_anchor_lon_deg === 'number') ? gs.equator_anchor_lon_deg : 0.0;
        this._eqPlanetBasis = OM.buildEquatorialPlanetBasis([0.0, 1.0, 0.0], spinAxis, anchorLon);
      }
    }

    // -----------------------------------------------------------------------
    // Stage 2 & Stage 3 On-Demand Progressive Loaders (Idempotent & Serialized)
    // -----------------------------------------------------------------------

    async _loadPrototypeWithOptionalDelay(protoId, glbUrl, delayMs) {
      if (this.prototypeCache.has(protoId)) {
        return { asset: this.prototypeCache.get(protoId), downloaded: false, bytes: 0, url: null };
      }
      if (this._pendingLoads.has(protoId)) {
        const existing = await this._pendingLoads.get(protoId);
        return { asset: existing, downloaded: false, bytes: 0, url: null };
      }

      const cleanUrl = this._resolveAssetUrl(glbUrl);
      const fetchUrl = this._withDelayQuery(cleanUrl, delayMs);

      const loadPromise = (async () => {
        const resp = await fetch(fetchUrl, { cache: 'no-store' });
        if (!resp.ok) {
          throw new Error(`H5bOrbitPlayer: Failed to fetch GLB ${fetchUrl} (HTTP ${resp.status})`);
        }
        const buf = await resp.arrayBuffer();
        if (this.disposed) return null;

        if (protoId === 'coupling_ring') {
          const shaFn = global.__h4dSha256Hex;
          const actual = (typeof shaFn === 'function') ? shaFn(new Uint8Array(buf)) : null;
          const expected = this._expectedProtoSha256;
          this.ringPrototypeHashAudit = {
            prototypeId: 'coupling_ring',
            url: cleanUrl,
            expected,
            actual,
            match: Boolean(actual && actual === expected),
            bytes: buf.byteLength,
          };
        }

        const asset = await this.L.loadGlbFromBuffer(this.gl, buf, cleanUrl);
        if (this.disposed) {
          asset.dispose();
          return null;
        }
        this._ensureInstanceVboCapacity(256);
        this.L.setupAssetInstancedVaos(this.gl, asset, this.instanceVbo);
        this.prototypeCache.set(protoId, asset);
        return asset;
      })().finally(() => {
        this._pendingLoads.delete(protoId);
      });

      this._pendingLoads.set(protoId, loadPromise);
      const asset = await loadPromise;
      return {
        asset,
        downloaded: Boolean(asset),
        bytes: asset ? (asset.byteLength || 0) : 0,
        url: fetchUrl,
      };
    }

    async _ensurePrototypeLoaded(protoId, glbUrl) {
      const res = await this._loadPrototypeWithOptionalDelay(protoId, glbUrl, this._activeFetchDelayMs);
      return { asset: res.asset, downloaded: res.downloaded };
    }

    /**
     * Stage 2 Loader: Compiles H4b/H4d mesh & shadow shaders, creates shadow FBOs + instanceVbo,
     * loads `f3_impasto_brush_512.png` + `diag_uv_checker_1024.png`, and fetches ONLY the 4 tower GLBs.
     */
    async _ensureTier2Resources(delayMs) {
      if (this.disposed) return { reused: false, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
      if (this.loadedStages.tier2_approach) {
        return { reused: true, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
      }
      if (this._tier2Promise) {
        return this._tier2Promise;
      }

      const effDelay = (typeof delayMs === 'number' && delayMs > 0)
        ? delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      const loadTask = (async () => {
        const t0 = performance.now();
        const gl = this.gl;

        // 1. Fetch & compile H4b + H4d mesh, shadow, copy, and H4b planet programs
        const [
          vertSrc,
          shadowVertSrc,
          shadowFragSrc,
          planetH4bSrc,
          claySrc,
          f1Src,
          f3Src,
        ] = await Promise.all([
          this._fetchText(`${this.shaderBaseUrl}/elevator_h4b_common.vert.glsl`),
          this._fetchText(`${this.shaderBaseUrl}/elevator_h4b_shadow.vert.glsl`),
          this._fetchText(`${this.shaderBaseUrl}/elevator_h4b_shadow.frag.glsl`),
          this._fetchText(`${this.shaderBaseUrl}/planet_ray_sphere.frag.glsl`),
          this._fetchText(`${this.shaderBaseUrl}/clay_neutral.frag.glsl`),
          this._fetchText(`${this.shaderBaseUrl}/f1_elevator_painterly.frag.glsl`),
          this._fetchText(`${this.shaderBaseUrl}/f3_elevator_brushstroke.frag.glsl`),
        ]);
        if (this.disposed) return { reused: false, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };

        const commonMainUniforms = [
          'uUseInstancing',
          'uModel', 'uNormalMat',
          'uPartHighlight', 'uFaultHighlight', 'uStrokeScale', 'uPartGroup',
          'uViewProj', 'uLightViewProj', 'uLocalLightViewProj',
          'uShadowMap', 'uHasShadowMap', 'uShadowTexelSize',
          'uLocalShadowMap', 'uHasLocalShadowMap', 'uLocalShadowWeight', 'uLocalShadowTexelSize',
          'uExposure', 'uObjectAlpha', 'uDiagMode',
          'uCamPos', 'uSunDir', 'uSunColor', 'uSunIntensity',
          'uPlanetShineDir', 'uPlanetShineColor', 'uPlanetShineIntensity', 'uAmbientSpaceRgb',
        ];
        const pbrUniforms = commonMainUniforms.concat([
          'uBaseColor', 'uMetalRough', 'uNormalMap', 'uEmissive', 'uCheckerTex',
          'uHasEmissive', 'uNormalStrength',
          'uBaseColorFactor', 'uMetallicFactor', 'uRoughnessFactor', 'uEmissiveFactor',
        ]);
        const f3Uniforms = pbrUniforms.concat([
          'uBrushTex', 'uStrokeStrength',
          'uF3Mode', 'uCloseupAutoFade', 'uViewportSize',
        ]);

        this.progClay = this._linkProgram(vertSrc, claySrc, 'clay_neutral', commonMainUniforms);
        this.progF1 = this._linkProgram(vertSrc, f1Src, 'f1_elevator_painterly', pbrUniforms);
        this.progF3 = this._linkProgram(vertSrc, f3Src, 'f3_elevator_brushstroke', f3Uniforms);
        this.progShadow = this._linkProgram(
          shadowVertSrc,
          shadowFragSrc,
          'elevator_h4b_shadow',
          ['uUseInstancing', 'uLightViewProj', 'uModel']
        );
        this.progCopyTex = this._linkProgram(QUAD_VERT, COPY_TEX_FRAG, 'copy_tex', ['uTex']);
        this.progPlanetDepth = this._linkProgram(QUAD_VERT, PLANET_DEPTH_H4B_FRAG, 'planet_depth', [
          'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
          'uAspect', 'uTanHalfFov', 'uPlanetCenter', 'uPlanetRadius', 'uViewProj',
        ]);
        this.progPlanet = this._linkProgram(QUAD_VERT, planetH4bSrc, 'planet_ray_sphere', [
          'uAlbedoTex', 'uHasAlbedo',
          'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
          'uAspect', 'uTanHalfFov', 'uResolution',
          'uPlanetCenter', 'uPlanetRadius', 'uTime', 'uRotY', 'uTilt',
          'uSunDirWorld', 'uIsOcean', 'uCityIntensity',
          'uAtmoHaloRgb', 'uRimRgb', 'uNightCityTint',
        ]);

        // 2. Allocate dynamic instance VBO, Global & Local 2048^2 shadow FBOs, and fallback ring texture
        this._ensureInstanceVboCapacity(256);

        const globalTarget = this._createDepthTarget(this.shadowSize, 'Global Shadow');
        this.shadowDepthTex = globalTarget.tex;
        this.shadowFbo = globalTarget.fbo;

        const localTarget = this._createDepthTarget(this.localShadowSize, 'Local Shadow');
        this.localShadowDepthTex = localTarget.tex;
        this.localShadowFbo = localTarget.fbo;

        gl.bindFramebuffer(gl.FRAMEBUFFER, this.localShadowFbo);
        gl.viewport(0, 0, this.localShadowSize, this.localShadowSize);
        gl.clearDepth(1.0);
        gl.clear(gl.DEPTH_BUFFER_BIT);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);

        this._ensureFallbackRingTex();

        // 3. Load shared mesh textures + ONLY the active tower GLBs (4 baseline tower prototypes)
        const specTex = (this.spec && this.spec.textures) || {};
        const brushCleanUrl = this._resolveAssetUrl(
          specTex.f3_impasto_brush_512 || '../exp_elevator_h4/assets/textures/f3_impasto_brush_512.png'
        );
        const checkerCleanUrl = this._resolveAssetUrl(
          specTex.diag_uv_checker_1024 || '../exp_elevator_h4/assets/textures/diag_uv_checker_1024.png'
        );
        const brushUrl = this._withDelayQuery(brushCleanUrl, effDelay);
        const checkerUrl = this._withDelayQuery(checkerCleanUrl, effDelay);

        // Determine active tower prototypes from staticInstances (default: 4 tower GLBs)
        const towerProtoUrls = new Map();
        const staticInsts = (this.assembly && this.assembly.staticInstances) || [];
        for (let i = 0; i < staticInsts.length; i++) {
          const inst = staticInsts[i];
          if (!towerProtoUrls.has(inst.prototype)) {
            towerProtoUrls.set(inst.prototype, inst.glbFile);
          }
        }
        // Guarantee canonical 4 tower prototypes if assembly ever changed
        for (let i = 0; i < TOWER_PROTOTYPE_IDS.length; i++) {
          const pid = TOWER_PROTOTYPE_IDS[i];
          if (!towerProtoUrls.has(pid)) {
            towerProtoUrls.set(pid, `../exp_elevator_h4/assets/meshes/${pid}.glb`);
          }
        }

        const protoEntries = Array.from(towerProtoUrls.entries());

        const [brushTexObj, checkerTexObj, ...protoResults] = await Promise.all([
          this.L.loadExternalTexture(gl, brushUrl, { flipY: false, mipmaps: true, clamp: false }),
          this.L.loadExternalTexture(gl, checkerUrl, { flipY: false, mipmaps: true, clamp: false }),
          ...protoEntries.map(([pid, glbPath]) => this._loadPrototypeWithOptionalDelay(pid, glbPath, effDelay)),
        ]);

        if (this.disposed) {
          if (brushTexObj && brushTexObj.dispose) brushTexObj.dispose();
          if (checkerTexObj && checkerTexObj.dispose) checkerTexObj.dispose();
          return { reused: false, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
        }

        this.brushTexObj = brushTexObj;
        this.checkerTexObj = checkerTexObj;
        this._sharedTexObjs.push(brushTexObj, checkerTexObj);

        const loadedFiles = [
          { id: 'f3_impasto_brush_512', url: brushCleanUrl, bytes: brushTexObj.byteLength || 0 },
          { id: 'diag_uv_checker_1024', url: checkerCleanUrl, bytes: checkerTexObj.byteLength || 0 },
        ];
        let stageDownloadBytes = (brushTexObj.byteLength || 0) + (checkerTexObj.byteLength || 0);
        let stageVramBytes = (brushTexObj.vramBytes || 0) + (checkerTexObj.vramBytes || 0);

        for (let i = 0; i < protoResults.length; i++) {
          const pr = protoResults[i];
          const pid = protoEntries[i][0];
          if (pr && pr.asset) {
            if (pr.downloaded) {
              stageDownloadBytes += pr.bytes;
              loadedFiles.push({ id: pid, url: pr.asset.url, bytes: pr.bytes });
            }
            stageVramBytes += pr.asset.gpuBytes || 0;
          }
        }

        const uploadMs = Number((performance.now() - t0).toFixed(2));
        this.loadedStages.tier2_approach = true;
        this._shadowDirty = true;
        this._localShadowDirty = true;
        this._lastTier2ShadowKey = '';

        this.loadingLedger.stages.tier2_approach = {
          loaded: true,
          downloadBytes: stageDownloadBytes,
          vramBytes: stageVramBytes,
          uploadMs,
          loadedFiles,
          timestampMs: Number(performance.now().toFixed(2)),
        };
        this._recordEvent('stage_loaded', {
          stage: 'tier2_approach',
          downloadBytes: stageDownloadBytes,
          uploadMs,
          fileCount: loadedFiles.length,
        });

        return {
          reused: false,
          downloadDeltaBytes: stageDownloadBytes,
          uploadMs,
          newlyLoadedFiles: loadedFiles,
        };
      })().finally(() => {
        if (this._tier2Promise === loadTask) {
          this._tier2Promise = null;
        }
      });

      this._tier2Promise = loadTask;
      return loadTask;
    }

    /**
     * Stage 3 Loader: Ensures Stage 2 is ready, then fetches ONLY the 3 climber GLBs.
     * Does NOT eagerly download `coupling_ring_struct_B_1024.png` (left to H4d RingAuto!).
     */
    async _ensureTier3Resources(delayMs) {
      if (this.disposed) return { reused: false, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
      const effDelay = (typeof delayMs === 'number' && delayMs > 0)
        ? delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      const t2Res = await this._ensureTier2Resources(effDelay);
      if (this.disposed) return { reused: false, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };

      if (this.loadedStages.tier3_local) {
        return {
          reused: Boolean(t2Res.reused),
          downloadDeltaBytes: t2Res.downloadDeltaBytes || 0,
          uploadMs: t2Res.uploadMs || 0,
          newlyLoadedFiles: t2Res.newlyLoadedFiles || [],
        };
      }
      if (this._tier3Promise) {
        return this._tier3Promise;
      }

      const loadTask = (async () => {
        const t0 = performance.now();

        const climberProtoUrls = new Map();
        const curInsts = (this._currentEval && this._currentEval.climberInstances) || [];
        for (let i = 0; i < curInsts.length; i++) {
          const inst = curInsts[i];
          if (!climberProtoUrls.has(inst.prototype)) {
            climberProtoUrls.set(inst.prototype, inst.glbFile);
          }
        }
        for (let i = 0; i < CLIMBER_PROTOTYPE_IDS.length; i++) {
          const pid = CLIMBER_PROTOTYPE_IDS[i];
          if (!climberProtoUrls.has(pid)) {
            climberProtoUrls.set(pid, `../exp_elevator_h4/assets/meshes/${pid}.glb`);
          }
        }

        const entries = Array.from(climberProtoUrls.entries());
        const results = await Promise.all(
          entries.map(([pid, glbPath]) => this._loadPrototypeWithOptionalDelay(pid, glbPath, effDelay))
        );

        if (this.disposed) return { reused: false, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };

        let stageDownloadBytes = 0;
        let stageVramBytes = 0;
        const loadedFiles = [];
        for (let i = 0; i < results.length; i++) {
          const pr = results[i];
          const pid = entries[i][0];
          if (pr && pr.asset) {
            if (pr.downloaded) {
              stageDownloadBytes += pr.bytes;
              loadedFiles.push({ id: pid, url: pr.asset.url, bytes: pr.bytes });
            }
            stageVramBytes += pr.asset.gpuBytes || 0;
          }
        }

        const uploadMs = Number((performance.now() - t0).toFixed(2));
        this.loadedStages.tier3_local = true;
        this._shadowDirty = true;
        this._localShadowDirty = true;

        this.loadingLedger.stages.tier3_local = {
          loaded: true,
          downloadBytes: stageDownloadBytes,
          vramBytes: stageVramBytes,
          uploadMs,
          loadedFiles,
          timestampMs: Number(performance.now().toFixed(2)),
        };
        this._recordEvent('stage_loaded', {
          stage: 'tier3_local',
          downloadBytes: stageDownloadBytes,
          uploadMs,
          fileCount: loadedFiles.length,
        });

        return {
          reused: false,
          downloadDeltaBytes: (t2Res.downloadDeltaBytes || 0) + stageDownloadBytes,
          stage3DownloadBytes: stageDownloadBytes,
          uploadMs: Number(((t2Res.uploadMs || 0) + uploadMs).toFixed(2)),
          newlyLoadedFiles: (t2Res.newlyLoadedFiles || []).concat(loadedFiles),
        };
      })().finally(() => {
        if (this._tier3Promise === loadTask) {
          this._tier3Promise = null;
        }
      });

      this._tier3Promise = loadTask;
      return loadTask;
    }

    /**
     * Override `_syncAssemblyAndCache` so modifying assembly options (e.g. seg_5 Ochre swap)
     * in Tier 1 or Tier 2 NEVER accidentally prefetches unvisited Tier 2/3 prototypes!
     */
    async _syncAssemblyAndCache(preserveTimeInController) {
      if (!this.loadedStages.tier2_approach) {
        // Stage 2 not yet loaded: rebuild CPU assembly only (0 GLB downloads)
        const cfg = this._buildAssemblyConfigFromState();
        const newAssembly = this.M.buildAssembly(this.spec, cfg);
        const evalT = clampNum(this.state.t, 0.0, newAssembly.trip.duration_s);
        const newEval = this.M.evaluateAssemblyAt(newAssembly, evalT);
        this.assembly = newAssembly;
        this._assemblyVersion++;
        this._currentEval = newEval;
        this._currentInstances = newEval.instances;
        this.state.t = newEval.t;
        if (this.tripController) {
          this.tripController.setProfile(newAssembly.trip, {
            preserveTime: preserveTimeInController !== false,
            autoplay: this.h5bState.transportPlaying,
          });
          this.tripController.scrubTo(evalT);
        }
        return this.lastChangeDiff;
      }

      if (!this.loadedStages.tier3_local) {
        // Stage 2 loaded, Stage 3 NOT loaded: only fetch missing tower prototypes (never climber GLBs!)
        const cfg = this._buildAssemblyConfigFromState();
        const newAssembly = this.M.buildAssembly(this.spec, cfg);
        const evalT = clampNum(this.state.t, 0.0, newAssembly.trip.duration_s);
        const newEval = this.M.evaluateAssemblyAt(newAssembly, evalT);

        const neededTower = new Map();
        const towerRefCounts = new Map();
        for (let i = 0; i < newAssembly.staticInstances.length; i++) {
          const inst = newAssembly.staticInstances[i];
          towerRefCounts.set(inst.prototype, (towerRefCounts.get(inst.prototype) || 0) + 1);
          if (!this.prototypeCache.has(inst.prototype) && !neededTower.has(inst.prototype)) {
            neededTower.set(inst.prototype, inst.glbFile);
          }
        }
        if (neededTower.size > 0) {
          await Promise.all(
            Array.from(neededTower.entries()).map(([pid, glb]) =>
              this._loadPrototypeWithOptionalDelay(pid, glb, this._activeFetchDelayMs)
            )
          );
        }
        if (this.disposed) return null;

        if (this.state.releaseUnusedPrototypes) {
          for (const [pid, asset] of Array.from(this.prototypeCache.entries())) {
            if (!CLIMBER_PROTO_SET.has(pid) && (!towerRefCounts.has(pid) || towerRefCounts.get(pid) === 0)) {
              asset.dispose();
              this.prototypeCache.delete(pid);
            }
          }
        }

        this.assembly = newAssembly;
        this._assemblyVersion++;
        this._currentEval = newEval;
        this._currentInstances = newEval.instances;
        this.state.t = newEval.t;
        if (this.tripController) {
          this.tripController.setProfile(newAssembly.trip, {
            preserveTime: preserveTimeInController !== false,
            autoplay: this.h5bState.transportPlaying,
          });
          this.tripController.scrubTo(evalT);
        }
        this._shadowDirty = true;
        this._lastTier2ShadowKey = '';
        return this.lastChangeDiff;
      }

      return super._syncAssemblyAndCache(preserveTimeInController);
    }

    // -----------------------------------------------------------------------
    // Atomic Tier Navigation (Hold-Previous-Valid-Frame + navigationToken)
    // -----------------------------------------------------------------------

    async navigateToTier(targetTier, opts) {
      if (this.disposed) {
        throw new Error('H5bOrbitPlayer: Cannot navigateToTier on disposed player');
      }
      const o = opts || {};
      const target = normalizeTier(targetTier);
      const myToken = ++this._navToken;
      const tStart = performance.now();
      const heldTier = this.h5bState.activeTier;
      const delayMs = (typeof o.delayMs === 'number' && isFinite(o.delayMs) && o.delayMs >= 0)
        ? o.delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      const alreadyLoaded = (
        target === 'tier1_global' ||
        (target === 'tier2_approach' && this.loadedStages.tier2_approach) ||
        (target === 'tier3_local' && this.loadedStages.tier3_local)
      );

      if (!alreadyLoaded) {
        // Hold previous valid frame on canvas while target tier assets download & upload
        this.pendingLoadState = {
          active: true,
          targetTier: target,
          heldTier,
          token: myToken,
          startedAtMs: tStart,
        };
        this._recordEvent('nav_hold_start', {
          token: myToken,
          heldTier,
          targetTier: target,
          delayMs,
        });
        this._notifyNavStatus();
      } else {
        // Superseding any in-flight slow load when switching back to an already-loaded tier!
        if (this.pendingLoadState.active) {
          this.pendingLoadState = {
            active: false,
            targetTier: null,
            heldTier: target,
            token: myToken,
            startedAtMs: 0,
          };
          this._notifyNavStatus();
        }
      }

      let loadRes = { reused: true, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
      try {
        if (target === 'tier2_approach') {
          loadRes = await this._ensureTier2Resources(delayMs);
        } else if (target === 'tier3_local') {
          loadRes = await this._ensureTier3Resources(delayMs);
        }
      } catch (err) {
        if (myToken === this._navToken) {
          this.pendingLoadState = {
            active: false,
            targetTier: null,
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
        // Healthy monotonic token guard: discard stale switch cleanly!
        this.loadingLedger.abortedStaleSwitches++;
        const abortResult = {
          switched: false,
          abortedStale: true,
          staleHijack: false,
          requestedTier: target,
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

      // Atomic tier switch (or deliberate CE-H5B-1 stale hijack when ceStaleLoadHijack === true)
      const isHijack = (!isCurrent && Boolean(this.h5bState.ceStaleLoadHijack));
      const prevTier = this.h5bState.activeTier;
      if (prevTier !== target && !o.keepOrbit) {
        this.resetCameraOrbit();
      }
      this.h5bState.activeTier = target;

      if (isCurrent || this.pendingLoadState.token === myToken) {
        this.pendingLoadState = {
          active: false,
          targetTier: null,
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

      // Render first valid frame of target tier atomically (NEVER resets decoupled this.state.t!)
      const tel = this.renderNow();
      const firstValidFrameWaitMs = Number((performance.now() - tStart).toFixed(2));

      const navResult = {
        switched: true,
        abortedStale: false,
        staleHijack: isHijack,
        previousTier: prevTier,
        requestedTier: target,
        activeTier: this.h5bState.activeTier,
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
        reused: navResult.reused,
        downloadDeltaBytes: navResult.downloadDeltaBytes,
        firstValidFrameWaitMs,
      });
      this._lastNavigationResult = navResult;
      return navResult;
    }

    // -----------------------------------------------------------------------
    // Unified State Setter (H5b + H4d/H4b)
    // -----------------------------------------------------------------------

    async setH5bState(patch) {
      if (this.disposed) throw new Error('H5bOrbitPlayer: Cannot setH5bState on disposed player');
      const p = { ...(patch || {}) };

      if (typeof p.mode === 'string' && /^(manual_tier|manual|auto_demo|auto|demo)$/i.test(p.mode)) {
        this.h5bState.mode = normalizePlayMode(p.mode);
        delete p.mode;
      }

      if (typeof p.displayMode === 'string' || typeof p.display === 'string') {
        this.h5bState.displayMode = normalizeDisplayMode(p.displayMode || p.display);
      }

      if (typeof p.simulatedSlowDelayMs === 'number' && isFinite(p.simulatedSlowDelayMs)) {
        const ms = Math.max(0, Math.round(p.simulatedSlowDelayMs));
        this.h5bState.simulatedSlowDelayMs = ms;
        this.state.simulatedSlowDelayMs = ms;
      } else if (typeof p.slowDelayMs === 'number' && isFinite(p.slowDelayMs)) {
        const ms = Math.max(0, Math.round(p.slowDelayMs));
        this.h5bState.simulatedSlowDelayMs = ms;
        this.state.simulatedSlowDelayMs = ms;
      }

      if (typeof p.ceStaleLoadHijack === 'boolean') {
        this.h5bState.ceStaleLoadHijack = p.ceStaleLoadHijack;
      } else if (typeof p.ceHijack === 'boolean') {
        this.h5bState.ceStaleLoadHijack = p.ceHijack;
      }

      if (p.orbitAtmoGainOverride !== undefined || p.atmoGain !== undefined) {
        const rawG = p.orbitAtmoGainOverride !== undefined ? p.orbitAtmoGainOverride : p.atmoGain;
        this.h5bState.orbitAtmoGainOverride = (typeof rawG === 'number' && isFinite(rawG) && rawG > 0)
          ? clampNum(rawG, 0.25, 3.0)
          : null;
      }

      if (typeof p.tier1U === 'number' && isFinite(p.tier1U)) {
        this.h5bState.tier1U = clampNum(p.tier1U, 0.0, 1.0);
      }

      if (typeof p.tier2Preset === 'string' && p.tier2Preset.length > 0) {
        this.h5bState.tier2Preset = p.tier2Preset;
        this.h5bState.tier2U = OM.tier2UForPreset(p.tier2Preset);
      }
      if (typeof p.tier2U === 'number' && isFinite(p.tier2U)) {
        this.h5bState.tier2U = clampNum(p.tier2U, 0.0, 1.0);
        if (!p.tier2Preset) {
          this.h5bState.tier2Preset = 'custom';
        }
      }

      // Decoupled local transport clock time (tLocal or t)
      const rawTLocal = (typeof p.tLocal === 'number' && isFinite(p.tLocal))
        ? p.tLocal
        : ((typeof p.t === 'number' && isFinite(p.t)) ? p.t : null);
      if (rawTLocal !== null) {
        const dur = this.assembly ? this.assembly.trip.duration_s : 10.0;
        this.state.t = clampNum(rawTLocal, 0.0, dur);
        if (this.tripController) this.tripController.scrubTo(this.state.t);
      }

      // Auto-demo timeline scrubber
      let targetTierFromDemo = null;
      if (typeof p.demoT === 'number' && isFinite(p.demoT)) {
        this.h5bState.demoT = clampNum(p.demoT, 0.0, OM.AUTO_DEMO_DURATION_S);
        if (this.h5bState.mode === 'auto_demo' || p.applyDemoMapping !== false) {
          const m = OM.evalAutoDemoMapping(this.h5bState.demoT);
          targetTierFromDemo = m.tier;
          if (m.tier === 'tier1_global') {
            this.h5bState.tier1U = m.tierU;
          } else if (m.tier === 'tier2_approach') {
            this.h5bState.tier2U = m.tierU;
            this.h5bState.tier2Preset = 'custom';
          }
          if (rawTLocal === null) {
            this.state.t = m.localT;
            if (this.tripController) this.tripController.scrubTo(m.localT);
          }
        }
      }

      if (typeof p.demoPlaying === 'boolean') {
        this.h5bState.demoPlaying = p.demoPlaying;
        if (p.demoPlaying) {
          this.h5bState.mode = 'auto_demo';
        }
      }

      if (typeof p.transportPlaying === 'boolean') {
        this.h5bState.transportPlaying = p.transportPlaying;
        this.state.playing = p.transportPlaying;
        if (this.tripController) {
          if (p.transportPlaying) this.tripController.play();
          else this.tripController.pause();
        }
      }

      // Forward H4d/H4b-specific fields cleanly (skip rendering until navigation settles)
      const h4dKeys = [
        'numSegments', 'segments', 'segs', 'claddingOverrides', 'startY', 'targetStopY',
        'renderMode', 'frustumCulling', 'cull', 'camera', 'cameraId',
        'shadingMode', 'shaderMode', 'shading', 'sunPreset', 'sun',
        'diagMode', 'diag', 'exposure', 'normalStrength', 'strokeStrength',
        'ringStructMode', 'ringMode', 'ringStructStrength', 'strength',
        'ceRingGlobalCoupling', 'ceD1', 'simulateProtoHashMismatch', 'simulateMissingRingTex',
        'ceInstancingBleed', 'ceShrunkRingBore', 'ceMisalignedRail', 'ceMisalignedJointIndex',
        'width', 'height',
      ];
      const h4dPatch = {};
      let hasH4dPatch = false;
      for (let i = 0; i < h4dKeys.length; i++) {
        const k = h4dKeys[i];
        if (p[k] !== undefined) {
          h4dPatch[k] = p[k];
          hasH4dPatch = true;
        }
      }
      if (hasH4dPatch) {
        h4dPatch._skipRender = true;
        await super.setState(h4dPatch);
      }

      // Resolve requested tier (explicit tier takes priority over demo mapping)
      const explicitTier = p.activeTier !== undefined ? p.activeTier : p.tier;
      const requestedTier = explicitTier ? normalizeTier(explicitTier) : targetTierFromDemo;

      if (requestedTier && requestedTier !== this.h5bState.activeTier) {
        await this.navigateToTier(requestedTier, { keepOrbit: Boolean(p.keepOrbit) });
      } else {
        this.renderNow();
      }

      this._syncUnifiedRafState();
      return this.getH5bTelemetry();
    }

    // -----------------------------------------------------------------------
    // Unified Decoupled Playback Loop (Demo Route + Independent Transport Clock)
    // -----------------------------------------------------------------------

    _syncUnifiedRafState() {
      const needRaf = Boolean(!this.disposed && (this.h5bState.demoPlaying || this.h5bState.transportPlaying));
      if (needRaf && !this._rafId) {
        this._lastRafTs = 0;
        this._activeRafCount = 1;
        this._rafId = global.requestAnimationFrame((ts) => this._h5bRafTick(ts));
      } else if (!needRaf && this._rafId) {
        global.cancelAnimationFrame(this._rafId);
        this._rafId = 0;
        this._activeRafCount = 0;
        this._lastRafTs = 0;
      }
    }

    _startPlaybackLoop() {
      if (this.disposed || !this.tripController) return;
      const st = this.tripController.play();
      this.state.playing = st.playing;
      this.h5bState.transportPlaying = st.playing;
      this._syncUnifiedRafState();
    }

    _stopPlaybackLoop() {
      this.state.playing = false;
      this.h5bState.transportPlaying = false;
      this.h5bState.demoPlaying = false;
      if (this.tripController) {
        this.tripController.pause();
      }
      this._syncUnifiedRafState();
    }

    playDemo() {
      if (this.disposed || !this.ready) return this.getH5bTelemetry();
      this.h5bState.mode = 'auto_demo';
      if (this.h5bState.demoT >= OM.AUTO_DEMO_DURATION_S - 1e-4) {
        this.h5bState.demoT = 0.0;
      }
      this.h5bState.demoPlaying = true;
      const m = OM.evalAutoDemoMapping(this.h5bState.demoT);
      if (m.tier !== this.h5bState.activeTier && !this._demoCutLoadInFlight) {
        this._triggerDemoCutLoad(m.tier);
      }
      this._syncUnifiedRafState();
      return this.renderNow();
    }

    pauseDemo() {
      this.h5bState.demoPlaying = false;
      this._syncUnifiedRafState();
      return this.renderNow();
    }

    resetDemo(opts) {
      this.h5bState.demoPlaying = false;
      this.h5bState.mode = 'auto_demo';
      this.h5bState.demoT = 0.0;
      this.h5bState.tier1U = 0.0;
      this.h5bState.tier2U = 0.0;
      this.state.t = 1.0;
      if (this.tripController) this.tripController.scrubTo(1.0);
      this.h5bState.activeTier = 'tier1_global';
      this.resetCameraOrbit();
      if (opts && opts.autoplay) {
        this.h5bState.demoPlaying = true;
      }
      this._syncUnifiedRafState();
      return this.renderNow();
    }

    playTransport() {
      if (this.disposed || !this.ready) return this.getH5bTelemetry();
      if (this.state.t >= 9.999) {
        this.state.t = 0.0;
        if (this.tripController) this.tripController.scrubTo(0.0);
      }
      if (this.tripController) this.tripController.play();
      this.state.playing = true;
      this.h5bState.transportPlaying = true;
      this._syncUnifiedRafState();
      return this.renderNow();
    }

    pauseTransport() {
      if (this.tripController) this.tripController.pause();
      this.state.playing = false;
      this.h5bState.transportPlaying = false;
      this._syncUnifiedRafState();
      return this.renderNow();
    }

    resetTransport(opts) {
      const autoplay = Boolean(opts && opts.autoplay);
      this.state.t = 0.0;
      if (this.tripController) this.tripController.resetTrip({ autoplay });
      this.state.playing = autoplay;
      this.h5bState.transportPlaying = autoplay;
      this._syncUnifiedRafState();
      return this.renderNow();
    }

    _triggerDemoCutLoad(targetTier) {
      if (this._demoCutLoadInFlight || this.disposed) return;
      this._demoCutLoadInFlight = true;
      this.navigateToTier(targetTier).catch((err) => {
        console.error('H5bOrbitPlayer demo cut load failed:', err);
      }).finally(() => {
        this._demoCutLoadInFlight = false;
      });
    }

    _h5bRafTick(ts) {
      if (this.disposed || (!this.h5bState.demoPlaying && !this.h5bState.transportPlaying)) {
        this._rafId = 0;
        this._activeRafCount = 0;
        this._lastRafTs = 0;
        return;
      }

      let dt = 0.0;
      if (this._lastRafTs > 0) {
        dt = Math.min(0.1, Math.max(0.0, (ts - this._lastRafTs) / 1000.0));
      }
      this._lastRafTs = ts;

      if (this.h5bState.demoPlaying) {
        // Hold demoT cleanly at cut boundary while waiting for slow-net tier load
        if (!this.pendingLoadState.active) {
          const nextDemoT = Math.min(OM.AUTO_DEMO_DURATION_S, this.h5bState.demoT + dt);
          const m = OM.evalAutoDemoMapping(nextDemoT);
          if (m.tier !== this.h5bState.activeTier) {
            const readyNow = (
              m.tier === 'tier1_global' ||
              (m.tier === 'tier2_approach' && this.loadedStages.tier2_approach) ||
              (m.tier === 'tier3_local' && this.loadedStages.tier3_local)
            );
            if (readyNow) {
              this.h5bState.demoT = nextDemoT;
              this.h5bState.activeTier = m.tier;
              this.resetCameraOrbit();
              if (m.tier === 'tier1_global') this.h5bState.tier1U = m.tierU;
              else if (m.tier === 'tier2_approach') {
                this.h5bState.tier2U = m.tierU;
                this.h5bState.tier2Preset = 'custom';
              }
              this.state.t = m.localT;
              if (this.tripController) this.tripController.scrubTo(m.localT);
            } else {
              // Hold previous valid frame at cut boundary until target tier finishes loading
              this._triggerDemoCutLoad(m.tier);
            }
          } else {
            this.h5bState.demoT = nextDemoT;
            if (m.tier === 'tier1_global') this.h5bState.tier1U = m.tierU;
            else if (m.tier === 'tier2_approach') {
              this.h5bState.tier2U = m.tierU;
              this.h5bState.tier2Preset = 'custom';
            }
            this.state.t = m.localT;
            if (this.tripController) this.tripController.scrubTo(m.localT);
          }

          if (this.h5bState.demoT >= OM.AUTO_DEMO_DURATION_S - 1e-9) {
            this.h5bState.demoT = OM.AUTO_DEMO_DURATION_S;
            this.h5bState.demoPlaying = false;
          }
        }
      } else if (this.h5bState.transportPlaying && this.tripController) {
        const ev = this.tripController.step(dt);
        const st = this.tripController.getState();
        this.state.t = ev.t;
        this.state.playing = st.playing;
        this.h5bState.transportPlaying = st.playing;
      }

      this.renderNow();

      if (!this.disposed && (this.h5bState.demoPlaying || this.h5bState.transportPlaying)) {
        this._rafId = global.requestAnimationFrame((nextTs) => this._h5bRafTick(nextTs));
      } else {
        this._rafId = 0;
        this._activeRafCount = 0;
        this._lastRafTs = 0;
      }
    }

    // -----------------------------------------------------------------------
    // Multi-Scale Rendering (Tier 1 Global L0, Tier 2 Approach, Tier 3 H4d)
    // -----------------------------------------------------------------------

    _drawOrbitPlanetQuad(camVecs, rel, worldToPlanetMat, light, opts, w, h) {
      const gl = this.gl;
      const o = opts || {};
      const pl = this.spec && this.spec.planet;
      const pCol = (pl && pl.land_mode_color_constraints) || {
        atmo_halo_rgb: [0.24, 0.62, 1.0],
        rim_rgb: [0.28, 0.68, 1.0],
        night_city_tint_rgb: [1.0, 0.78, 0.36],
      };

      const L = this.progOrbitPlanet.locs;
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);
      gl.useProgram(this.progOrbitPlanet.prog);

      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.planetLandObj.tex);
      if (L.uAlbedoTex !== null) gl.uniform1i(L.uAlbedoTex, 0);
      if (L.uHasAlbedo !== null) gl.uniform1f(L.uHasAlbedo, 1.0);

      if (L.uCamRight !== null) gl.uniform3fv(L.uCamRight, camVecs.right);
      if (L.uCamUp !== null) gl.uniform3fv(L.uCamUp, camVecs.cup);
      if (L.uCamFwd !== null) gl.uniform3fv(L.uCamFwd, camVecs.fwd);
      if (L.uAspect !== null) gl.uniform1f(L.uAspect, w / h);
      if (L.uTanHalfFov !== null) gl.uniform1f(L.uTanHalfFov, camVecs.tanHalfFov);
      if (L.uResolution !== null) gl.uniform2f(L.uResolution, w, h);

      if (L.uOcNorm !== null) gl.uniform3fv(L.uOcNorm, rel.ocNormF32);
      if (L.uCNorm !== null) gl.uniform1f(L.uCNorm, rel.cNorm);
      if (L.uUpPlanet !== null) gl.uniform3fv(L.uUpPlanet, rel.upPlanetF32);
      if (L.uSinAh !== null) gl.uniform1f(L.uSinAh, rel.sinAh);
      if (L.uCosAh !== null) gl.uniform1f(L.uCosAh, rel.cosAh);
      if (L.uAlphaH !== null) gl.uniform1f(L.uAlphaH, rel.alphaH);
      if (L.uScaleHalo !== null) gl.uniform1f(L.uScaleHalo, rel.scaleHalo);
      if (L.uWorldToPlanetMat !== null) gl.uniformMatrix3fv(L.uWorldToPlanetMat, false, worldToPlanetMat);

      if (L.uSunDirWorld !== null) gl.uniform3fv(L.uSunDirWorld, light.sun_dir_world);
      if (L.uAtmoHaloRgb !== null) gl.uniform3fv(L.uAtmoHaloRgb, pCol.atmo_halo_rgb);
      if (L.uRimRgb !== null) gl.uniform3fv(L.uRimRgb, pCol.rim_rgb);
      if (L.uNightCityTint !== null) gl.uniform3fv(L.uNightCityTint, pCol.night_city_tint_rgb);
      if (L.uCityIntensity !== null) gl.uniform1f(L.uCityIntensity, o.cityIntensity !== undefined ? o.cityIntensity : 0.95);
      if (L.uCloudOpacity !== null) gl.uniform1f(L.uCloudOpacity, o.cloudOpacity !== undefined ? o.cloudOpacity : 0.62);
      if (L.uDesatAmount !== null) gl.uniform1f(L.uDesatAmount, o.desatAmount !== undefined ? o.desatAmount : 0.18);
      if (L.uHorizonAtmoGain !== null) gl.uniform1f(L.uHorizonAtmoGain, o.horizonAtmoGain !== undefined ? o.horizonAtmoGain : 1.0);
      if (L.uTime !== null) gl.uniform1f(L.uTime, o.uTime || 0.0);

      const ov = o.tetherOverlay || null;
      const drawTether = Boolean(ov && ov.drawGlobalTether > 0.5);
      if (L.uDrawGlobalTether !== null) gl.uniform1f(L.uDrawGlobalTether, drawTether ? 1.0 : 0.0);
      if (drawTether) {
        if (L.uTetherP0Px !== null) gl.uniform2fv(L.uTetherP0Px, ov.p0Px);
        if (L.uTetherP1Px !== null) gl.uniform2fv(L.uTetherP1Px, ov.p1Px);
        if (L.uTetherSMinMax !== null) gl.uniform2fv(L.uTetherSMinMax, ov.sMinMax);
        if (L.uTetherDMinMax !== null) gl.uniform2fv(L.uTetherDMinMax, ov.dMinMax);
        if (L.uTetherPxWidth !== null) gl.uniform1f(L.uTetherPxWidth, ov.tetherPxWidth);
        if (L.uSunOnRight !== null) gl.uniform1f(L.uSunOnRight, ov.sunOnRight);
        if (L.uGlint0 !== null) gl.uniform4fv(L.uGlint0, ov.glints[0]);
        if (L.uGlint1 !== null) gl.uniform4fv(L.uGlint1, ov.glints[1]);
        if (L.uGlint2 !== null) gl.uniform4fv(L.uGlint2, ov.glints[2]);
      } else {
        if (L.uTetherPxWidth !== null) gl.uniform1f(L.uTetherPxWidth, 0.0);
      }

      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);
      return 1;
    }

    _drawOrbitPlanetDepthPrepass(camProj, rel, w, h) {
      const gl = this.gl;
      const pd = this.progOrbitPlanetDepth.locs;
      const tanHalfFov = Math.tan(camProj.vfovDeg * DEG2RAD * 0.5);

      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.ALWAYS);
      gl.colorMask(false, false, false, false);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);

      gl.useProgram(this.progOrbitPlanetDepth.prog);
      if (pd.uCamPos !== null) gl.uniform3fv(pd.uCamPos, camProj.basis.eye);
      if (pd.uCamRight !== null) gl.uniform3fv(pd.uCamRight, camProj.basis.right);
      if (pd.uCamUp !== null) gl.uniform3fv(pd.uCamUp, camProj.basis.upOrtho);
      if (pd.uCamFwd !== null) gl.uniform3fv(pd.uCamFwd, camProj.basis.forward);
      if (pd.uAspect !== null) gl.uniform1f(pd.uAspect, w / h);
      if (pd.uTanHalfFov !== null) gl.uniform1f(pd.uTanHalfFov, tanHalfFov);
      if (pd.uOcNorm !== null) gl.uniform3fv(pd.uOcNorm, rel.ocNormF32);
      if (pd.uCNorm !== null) gl.uniform1f(pd.uCNorm, rel.cNorm);
      if (pd.uPlanetRadius !== null) gl.uniform1f(pd.uPlanetRadius, rel.planetRadius);
      if (pd.uViewProj !== null) gl.uniformMatrix4fv(pd.uViewProj, false, camProj.viewProj);

      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);
      gl.colorMask(true, true, true, true);
      return 1;
    }

    _renderTier1GlobalFrame(tSec) {
      const gl = this.gl;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);
      const light = this._getActiveLighting();
      const displayEnhanced = (this.h5bState.displayMode !== 'true_geometric');

      const baseCam = OM.evalTier1GlobalCamera(this.h5bState.tier1U);
      const camSpec = OM.applyOrbitToCameraSpec(baseCam, this._orbitOverride);
      const camVecs = OM.extractCameraVectors(camSpec);

      const rel = OM.computeRelativePlanetUniforms(
        camVecs.pos,
        OM.TIER1_PLANET_CENTER_RP,
        OM.TIER1_PLANET_RADIUS_RP
      );
      const tetherOverlay = OM.computeGlobalTetherOverlayUniforms(
        camSpec,
        w,
        h,
        displayEnhanced,
        light.sun_dir_world
      );
      this._lastTier1TetherOverlay = tetherOverlay;

      const atmoGain = (typeof this.h5bState.orbitAtmoGainOverride === 'number')
        ? this.h5bState.orbitAtmoGainOverride
        : 1.0;

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.007, 0.013, 0.030, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      const planetDraws = this._drawOrbitPlanetQuad(
        camVecs,
        rel,
        this._eqPlanetBasis,
        light,
        {
          cityIntensity: 0.95,
          cloudOpacity: 0.62,
          desatAmount: 0.18,
          horizonAtmoGain: atmoGain,
          uTime: this.h5bState.mode === 'auto_demo' ? this.h5bState.demoT : 0.0,
          tetherOverlay,
        },
        w,
        h
      );

      // Keep decoupled local transport kinematics live even on Global L0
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
        drawCalls: planetDraws,
        mainDraws: 0,
        globalShadowDraws: 0,
        shadowDraws: 0,
        localShadowDraws: 0,
        planetDraws,
        triangles: 2,
        instanceBufferBytes: 0,
        mainInstanceBufferBytes: 0,
        globalShadowTexelCm: 0,
        localShadowTexelCm: 0,
        localShadowWeight: 0,
        localShadowActive: false,
        localShadowCasterCount: 0,
        camDistToClimber: Number((rel.camDistRp * OM.PLANET_R_EQ_M).toFixed(1)),
        cameraStage: 'tier1_global_l0',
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
        camera: 'tier1_global_l0',
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode: this.state.diagMode | 0,
      }, {
        camPos: camVecs.pos,
        camTgt: camVecs.tgt,
        fovDeg: camVecs.fovDeg,
        distRp: Number(rel.camDistRp.toFixed(4)),
        altKm: Number(((rel.camDistRp - 1.0) * OM.PLANET_R_EQ_KM).toFixed(1)),
        alphaHDeg: Number((rel.alphaH * 180.0 / Math.PI).toFixed(3)),
        tetherPxWidth: tetherOverlay.tetherPxWidth,
        tetherOverlayNodes: tetherOverlay.nodes,
        tetherScaleXZ: 1.0,
        trueTetherPx: 1.7e-5,
        effectiveTetherPx: tetherOverlay.tetherPxWidth,
      });
    }

    _renderTier2ApproachFrame(tSec) {
      const gl = this.gl;
      const M = this.M;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);
      const aspect = w / h;
      const light = this._getActiveLighting();
      const diagMode = this.state.diagMode | 0;
      const isMaskPass = (diagMode === 6 || diagMode === 7);
      const displayEnhanced = (this.h5bState.displayMode !== 'true_geometric');

      const baseCam = OM.evalTier2ApproachCamera(this.h5bState.tier2U);
      const camSpec = OM.applyOrbitToCameraSpec(baseCam, this._orbitOverride);
      const camProj = M.computeCameraProjectionMatrix(camSpec, aspect, this.spec);
      this._lastCamProj = camProj;

      const camVecs = {
        pos: camProj.basis.eye,
        tgt: camProj.basis.target,
        fwd: camProj.basis.forward,
        right: camProj.basis.right,
        cup: camProj.basis.upOrtho,
        fovDeg: camProj.vfovDeg,
        tanHalfFov: Math.tan(camProj.vfovDeg * DEG2RAD * 0.5),
      };

      // Float64 physical R = 6,378,000 m planet @ h = 842,000 m directly below -Y!
      const rel = OM.computeRelativePlanetUniforms(
        camProj.basis.eye,
        OM.TIER2_PLANET_CENTER_M,
        OM.TIER2_PLANET_RADIUS_M
      );

      // Deterministic 4-prototype 30-instance 10-segment tower (1 tether + 10 cores + 10 claddings + 9 rings)
      const tetherMetrics = OM.computeTier2TetherMetrics(
        camProj.basis.eye,
        camProj.vfovDeg,
        h,
        displayEnhanced
      );
      this._lastTier2TetherMetrics = tetherMetrics;

      const staticInsts = this.assembly.staticInstances;
      const towerInstances = new Array(staticInsts.length);
      for (let i = 0; i < staticInsts.length; i++) {
        const inst = staticInsts[i];
        if (inst.isTether) {
          const sx = tetherMetrics.scaleXZ;
          // Extend single tether_0 instance along Y by 3.0x ([-2700, +2700] m) so both ends
          // remain cleanly off-screen at D = 2,400 m while preserving exact 30 instances!
          const mTether = new Float32Array([
            sx,  0.0, 0.0, 0.0,
            0.0, 3.0, 0.0, 0.0,
            0.0, 0.0, sx,  0.0,
            0.0, 0.0, 0.0, 1.0,
          ]);
          towerInstances[i] = {
            ...inst,
            modelMat: mTether,
            normalMat: M.mat3NormalFromMat4(mTether),
          };
        } else {
          towerInstances[i] = inst;
        }
      }
      this._currentInstances = towerInstances;

      const useInstancing = (this.state.renderMode !== 'A_legacy');
      const bleedCladdingProto = this._resolveCeBleedCladdingProto(towerInstances);
      const vis = this._evaluateFrustumVisibility(towerInstances, camProj.viewProj);
      const mainSubmittedInstances = this.state.frustumCulling ? vis.visibleInstances : towerInstances;

      // Pass 0a: Global 2048x2048 Shadow Map over the 30 tower instances (10 instanced draws when dirty)
      let globalShadowDraws = 0;
      let globalShadowUploadBytes = 0;
      const tier2ShadowKey = `tier2|${this.state.sunPreset}|${this._assemblyVersion}|${useInstancing ? 1 : 0}|${bleedCladdingProto || ''}|${tetherMetrics.scaleXZ.toFixed(3)}`;
      if (!isMaskPass && (this._shadowDirty || this._lastTier2ShadowKey !== tier2ShadowKey)) {
        this._lastGlobalShadowInfo = this._computeDynamicGlobalShadow(light.sun_dir_world);
        this._lastLightViewProj = this._lastGlobalShadowInfo.viewProj;
        const gsRes = this._drawShadowPass(
          this.shadowFbo,
          this.shadowSize,
          towerInstances,
          this._lastLightViewProj,
          useInstancing,
          bleedCladdingProto
        );
        globalShadowDraws = gsRes.draws;
        globalShadowUploadBytes = gsRes.uploadedBytes;
        this._lastTier2ShadowKey = tier2ShadowKey;
        this._lastShadowKey = ''; // Force Tier 3 shadow refresh when switching to Tier 3
        this._shadowDirty = false;
      }

      // Pass 0b: Local near-climber shadow cascade = 0 draws in Tier 2 (D >= 840.7 m >> 180 m)
      const localLightViewProj = M.mat4Identity();
      const localShadowTexelCm = (2.0 * this.localShadowHalfExtentM * 100.0) / this.localShadowSize;

      // Pass 1: Physical 6,378 km @ h = 842 km Planet Backdrop + Analytic Float64-Derived Depth Prepass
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
        const atmoGain = (typeof this.h5bState.orbitAtmoGainOverride === 'number')
          ? this.h5bState.orbitAtmoGainOverride
          : 1.65;
        planetDraws += this._drawOrbitPlanetQuad(
          camVecs,
          rel,
          this._h4bLocalBasis,
          light,
          {
            cityIntensity: 0.80,
            cloudOpacity: 0.68,
            desatAmount: 0.24,
            horizonAtmoGain: atmoGain,
            uTime: this.h5bState.mode === 'auto_demo' ? this.h5bState.demoT : 0.0,
            tetherOverlay: null,
          },
          w,
          h
        );
        planetDraws += this._drawOrbitPlanetDepthPrepass(camProj, rel, w, h);
      }

      // Pass 2: Main 3D Tower Pass (exact H4b Mode C F3 instanced shading; 0 B ring texture prefetch in Tier 2)
      const ringAudit = this.getRingStructAudit();
      const tier2RingEval = {
        ringWeightById: new Map(),
        ringTexReady: false,
        audit: ringAudit,
      };
      const mainRes = this._drawMainPass(
        mainSubmittedInstances,
        camProj,
        light,
        this._lastLightViewProj,
        localLightViewProj,
        false,
        0.0,
        useInstancing,
        bleedCladdingProto,
        w,
        h,
        tier2RingEval
      );

      const tripEval = this.assembly.trip.evaluate(tSec);
      const camDistToClimber = M.vec3Dist(camProj.basis.eye, [0.0, tripEval.y, 0.0]);
      const mainInstanceBufferBytes = useInstancing
        ? (mainSubmittedInstances.length * this.L.INSTANCE_STRIDE_BYTES)
        : 0;
      const instanceBufferBytes = useInstancing
        ? (mainRes.uploadedBytes + globalShadowUploadBytes)
        : 0;
      const globalShadowTexelCm = this._lastGlobalShadowInfo
        ? Number(this._lastGlobalShadowInfo.texelSizeCm.toFixed(4))
        : 24.7;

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
        totalInstances: vis.totalInstances,
        liveInstances: vis.totalInstances,
        visibleInstances: vis.visibleCount,
        culledInstances: vis.culledCount,
        submittedMainInstances: mainSubmittedInstances.length,
        visibleSegmentIds: vis.visibleSegmentIds,
        visibleSegmentCount: vis.visibleSegmentCount,
        drawCalls: globalShadowDraws + planetDraws + mainRes.draws,
        mainDraws: mainRes.draws,
        globalShadowDraws,
        shadowDraws: globalShadowDraws,
        localShadowDraws: 0,
        planetDraws,
        triangles: mainRes.tris,
        instanceBufferBytes,
        mainInstanceBufferBytes,
        globalShadowTexelCm,
        localShadowTexelCm: Number(localShadowTexelCm.toFixed(6)),
        localShadowWeight: 0.0,
        localShadowActive: false,
        localShadowCasterCount: 0,
        camDistToClimber: Number(camDistToClimber.toFixed(3)),
        cameraStage: 'tier2_mid_approach',
        batchSummary: mainRes.batchSummary,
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
        camera: 'tier2_approach',
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode,
      }, {
        camPos: Array.from(camProj.basis.eye),
        camTgt: Array.from(camProj.basis.target),
        fovDeg: camProj.vfovDeg,
        radiusXzM: Number(tetherMetrics.rXzM.toFixed(2)),
        distRp: Number(rel.camDistRp.toFixed(6)),
        altKm: OM.LEO_ALT_KM,
        alphaHDeg: Number((rel.alphaH * 180.0 / Math.PI).toFixed(3)),
        tetherScaleXZ: Number(tetherMetrics.scaleXZ.toFixed(4)),
        trueTetherPx: Number(tetherMetrics.trueTetherPx.toFixed(4)),
        effectiveTetherPx: Number(tetherMetrics.effectiveTetherPx.toFixed(4)),
        tetherEnhanced: tetherMetrics.enhanced,
      });
    }

    _renderTier3LocalFrame(tSec) {
      // Strictly delegate to unmodified ElevatorH4dRenderer.renderFrame!
      this._suppressBaseNotify = true;
      let baseTel = null;
      try {
        baseTel = super.renderFrame(tSec);
      } finally {
        this._suppressBaseNotify = false;
      }
      if (!baseTel) return null;

      // Sync Stage 4 RingAuto download telemetry if H4d loaded coupling_ring_struct_B_1024.png
      this._syncStage4LedgerFromH4d();

      const camEye = this._lastCamProj ? Array.from(this._lastCamProj.basis.eye) : [0, 0, 0];
      const camTgt = this._lastCamProj ? Array.from(this._lastCamProj.basis.target) : [0, 0, 0];
      const fovDeg = this._lastCamProj ? this._lastCamProj.vfovDeg : 41.3;

      return this._assembleH5bTelemetry(baseTel, {
        camPos: camEye,
        camTgt,
        fovDeg,
        radiusXzM: Number(Math.hypot(camEye[0], camEye[2]).toFixed(2)),
        altKm: OM.LEO_ALT_KM,
        tetherScaleXZ: 1.0,
      });
    }

    _syncStage4LedgerFromH4d() {
      const audit = this.getRingStructAudit();
      const loaded = Boolean(audit && audit.ringStructLoaded);
      this.loadedStages.tier3_ring_struct = loaded;
      const st4 = this.loadingLedger.stages.tier3_ring_struct;
      if (loaded && !st4.loaded) {
        this.loadingLedger.stages.tier3_ring_struct = {
          loaded: true,
          downloadBytes: audit.ringStructDownloadBytes || 0,
          vramBytes: audit.ringStructVramBytes || 0,
          uploadMs: 0,
          loadedFiles: [
            {
              id: 'coupling_ring_struct_B_1024',
              url: (audit.texHashAudit && audit.texHashAudit.url) || this.ringStructUrl,
              bytes: audit.ringStructDownloadBytes || 0,
            },
          ],
          timestampMs: Number(performance.now().toFixed(2)),
        };
        this._recordEvent('stage_loaded', {
          stage: 'tier3_ring_struct',
          downloadBytes: audit.ringStructDownloadBytes || 0,
        });
      } else if (!loaded && st4.loaded) {
        this.loadingLedger.stages.tier3_ring_struct = {
          loaded: false,
          downloadBytes: 0,
          vramBytes: 0,
          uploadMs: 0,
          loadedFiles: [],
          timestampMs: 0,
        };
      }
    }

    _assembleH5bTelemetry(baseTel, extra) {
      this._syncStage4LedgerFromH4d();
      const activeTier = this.h5bState.activeTier;
      const gpuHandles = this.getGpuHandleStats();

      const tel = {
        ...baseTel,
        ...(extra || {}),
        activeTier,
        tierIndex: tierIndexOf(activeTier),
        mode: this.h5bState.mode,
        displayMode: this.h5bState.displayMode,
        tier1U: Number(this.h5bState.tier1U.toFixed(5)),
        tier2U: Number(this.h5bState.tier2U.toFixed(5)),
        tier2Preset: this.h5bState.tier2Preset,
        demoT: Number(this.h5bState.demoT.toFixed(4)),
        demoDurationS: OM.AUTO_DEMO_DURATION_S,
        demoPlaying: this.h5bState.demoPlaying,
        transportPlaying: this.h5bState.transportPlaying,
        orbitActive: this._orbitOverride.active,
        simulatedSlowDelayMs: this.h5bState.simulatedSlowDelayMs,
        ceStaleLoadHijack: this.h5bState.ceStaleLoadHijack,
        facilityId: this.facilityId,
        childTerminalId: this.childTerminalId,
        transportTaskId: this.transportTaskId,
        localTripDistanceM: 56.0,
        localTerminalSpanM: 480.0,
        localTripFractionOf480m: Number((56.0 / 480.0).toFixed(6)),
        h5bSpecLoaded: this.h5bSpecLoaded,
        loadedStages: { ...this.loadedStages },
        pendingLoadState: { ...this.pendingLoadState },
        navToken: this._navToken,
        abortedStaleSwitches: this.loadingLedger.abortedStaleSwitches,
        staleHijackOccurred: this.loadingLedger.staleHijackOccurred,
        gpuHandles,
      };

      this._lastH5bTelemetry = tel;
      this.lastFrameTelemetry = tel;
      this._notifyFrame(tel);
      return tel;
    }

    renderFrame(tOverride) {
      if (!this.ready || this.disposed || !this.assembly) return null;

      const dur = this.assembly.trip.duration_s;
      const tSec = (typeof tOverride === 'number' && isFinite(tOverride))
        ? clampNum(tOverride, 0.0, dur)
        : clampNum(this.state.t, 0.0, dur);
      this.state.t = tSec;
      if (this.tripController) {
        this.tripController.scrubTo(tSec);
      }

      const tier = this.h5bState.activeTier;
      if (tier === 'tier3_local' && this.loadedStages.tier3_local) {
        return this._renderTier3LocalFrame(tSec);
      }
      if (tier === 'tier2_approach' && this.loadedStages.tier2_approach) {
        return this._renderTier2ApproachFrame(tSec);
      }
      return this._renderTier1GlobalFrame(tSec);
    }

    renderNow() {
      return this.renderFrame(this.state.t);
    }

    // -----------------------------------------------------------------------
    // Telemetry, Loading Report, Ring Wait, Benchmark & Zero-Leak Disposal
    // -----------------------------------------------------------------------

    getH5bTelemetry() {
      this._syncStage4LedgerFromH4d();
      if (!this._lastH5bTelemetry && this.ready && !this.disposed) {
        return this.renderNow();
      }
      if (!this._lastH5bTelemetry) return null;
      return {
        ...this._lastH5bTelemetry,
        loadedStages: { ...this.loadedStages },
        pendingLoadState: { ...this.pendingLoadState },
        navToken: this._navToken,
        abortedStaleSwitches: this.loadingLedger.abortedStaleSwitches,
        staleHijackOccurred: this.loadingLedger.staleHijackOccurred,
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    getLoadingReport() {
      this._syncStage4LedgerFromH4d();
      const s = this.loadingLedger.stages;
      const totalDownloadBytes =
        (s.tier1_global.downloadBytes || 0) +
        (s.tier2_approach.downloadBytes || 0) +
        (s.tier3_local.downloadBytes || 0) +
        (s.tier3_ring_struct.downloadBytes || 0);
      const totalVramBytes =
        (s.tier1_global.vramBytes || 0) +
        (s.tier2_approach.vramBytes || 0) +
        (s.tier3_local.vramBytes || 0) +
        (s.tier3_ring_struct.vramBytes || 0);

      return {
        activeTier: this.h5bState.activeTier,
        loadedStages: { ...this.loadedStages },
        stages: {
          tier1_global: { ...s.tier1_global, loadedFiles: s.tier1_global.loadedFiles.slice() },
          tier2_approach: { ...s.tier2_approach, loadedFiles: s.tier2_approach.loadedFiles.slice() },
          tier3_local: { ...s.tier3_local, loadedFiles: s.tier3_local.loadedFiles.slice() },
          tier3_ring_struct: { ...s.tier3_ring_struct, loadedFiles: s.tier3_ring_struct.loadedFiles.slice() },
        },
        initialBootDownloadBytes: s.tier1_global.downloadBytes || 0,
        totalDownloadBytes,
        totalVramBytes,
        navToken: this._navToken,
        pendingLoadState: { ...this.pendingLoadState },
        abortedStaleSwitches: this.loadingLedger.abortedStaleSwitches,
        staleHijackOccurred: this.loadingLedger.staleHijackOccurred,
        staleHijackCount: this.loadingLedger.staleHijackCount,
        lastNavigationResult: this._lastNavigationResult ? { ...this._lastNavigationResult, telemetry: undefined } : null,
        events: this.loadingLedger.events.slice(),
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    getGpuHandleStats() {
      const stats = super.getGpuHandleStats();
      return {
        ...stats,
        loadedStages: { ...this.loadedStages },
        activeTier: this.h5bState.activeTier,
      };
    }

    async waitForRingStructReady(timeoutMs) {
      if (this.disposed) return this.getRingStructAudit();
      if (this.h5bState.activeTier !== 'tier3_local' || !this.loadedStages.tier3_local) {
        this._syncStage4LedgerFromH4d();
        return this.getRingStructAudit();
      }
      const audit = await super.waitForRingStructReady(timeoutMs);
      this._syncStage4LedgerFromH4d();
      return audit;
    }

    benchmarkSync(opts) {
      if (!this.ready || this.disposed) {
        throw new Error('H5bOrbitPlayer: Cannot benchmark before init or after dispose');
      }
      const o = opts || {};
      const tier = this.h5bState.activeTier;
      if (tier === 'tier3_local' && this.loadedStages.tier3_local) {
        const res = super.benchmarkSync(o);
        return { ...res, activeTier: 'tier3_local' };
      }

      const warmupFrames = (typeof o.warmupFrames === 'number' && o.warmupFrames >= 0) ? Math.floor(o.warmupFrames) : 3;
      const sampleFrames = (typeof o.sampleFrames === 'number' && o.sampleFrames >= 1) ? Math.floor(o.sampleFrames) : 20;
      const advanceTime = o.advanceTime !== false;

      if (typeof o.width === 'number' && typeof o.height === 'number' && o.width > 0 && o.height > 0) {
        this.resize(o.width, o.height);
      }

      const gl = this.gl;
      const px = new Uint8Array(4);
      const origU1 = this.h5bState.tier1U;
      const origU2 = this.h5bState.tier2U;
      const wasDemoPlaying = this.h5bState.demoPlaying;
      const wasTransportPlaying = this.h5bState.transportPlaying;
      this.h5bState.demoPlaying = false;
      this.h5bState.transportPlaying = false;
      this._syncUnifiedRafState();

      const setSampleU = (idx, total) => {
        if (!advanceTime) return;
        const frac = total > 1 ? (idx / (total - 1)) : 0.0;
        if (tier === 'tier1_global') this.h5bState.tier1U = frac;
        else if (tier === 'tier2_approach') this.h5bState.tier2U = frac;
      };

      for (let i = 0; i < warmupFrames; i++) {
        setSampleU(i, Math.max(2, warmupFrames));
        this.renderNow();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      }

      const samplesMs = [];
      let totalDrawsSum = 0;
      let mainDrawsSum = 0;
      let gShadDrawsSum = 0;
      for (let i = 0; i < sampleFrames; i++) {
        setSampleU(i, sampleFrames);
        const f0 = performance.now();
        const tel = this.renderNow();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        samplesMs.push(Number((performance.now() - f0).toFixed(3)));
        if (tel) {
          totalDrawsSum += tel.drawCalls;
          mainDrawsSum += tel.mainDraws;
          gShadDrawsSum += tel.globalShadowDraws;
        }
      }

      this.h5bState.tier1U = origU1;
      this.h5bState.tier2U = origU2;
      this.renderNow();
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
        advanceTime,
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

    dispose() {
      this._navToken++;
      this.h5bState.demoPlaying = false;
      this.h5bState.transportPlaying = false;
      this.pendingLoadState = {
        active: false,
        targetTier: null,
        heldTier: this.h5bState.activeTier,
        token: this._navToken,
        startedAtMs: 0,
      };
      this._tier2Promise = null;
      this._tier3Promise = null;
      this._onNavStatusCallbacks.clear();
      this.progOrbitPlanet = null;
      this.progOrbitPlanetDepth = null;
      this._lastH5bTelemetry = null;
      // Note: progOrbitPlanet & progOrbitPlanetDepth are registered in this._programs
      // and deleted cleanly by super.dispose() -> ElevatorH4bRenderer.dispose().
      return super.dispose();
    }

    disposeAndVerify() {
      const before = this.getGpuHandleStats();
      const disposeRes = this.dispose();
      const after = this.getGpuHandleStats();
      return {
        before,
        after,
        remainingHandles: disposeRes.remainingHandles,
        totalRemainingHandles: disposeRes.totalRemainingHandles,
        activeRafCount: disposeRes.activeRafCount,
        zeroLeak: disposeRes.totalRemainingHandles === 0 && disposeRes.activeRafCount === 0,
      };
    }
  }

  global.H5bOrbitPlayer = H5bOrbitPlayer;
  global.H5B_BASELINE_STATE = H5B_BASELINE_STATE;
})(window);
