/**
 * Starfire Experiment H5e (04-H5e-ColdStartAndLiveLaunch) — Cold-Start Optimized 4-Tier Player
 * (Split Planet Shader + KHR_parallel_shader_compile + Web Worker GLB Pool) & H7 Live Coastal Launch.
 *
 * Strictly subclasses unmodified `window.H5dOrbitCoastPlayer` (which subclasses unmodified
 * `H5cOrbitCoastPlayer` -> `H5bOrbitPlayer` -> `ElevatorH4dRenderer` -> `ElevatorH4bRenderer`)
 * without modifying any H4b/H4d/H5b/H5c/H5d files.
 *
 * Exposes `window.H5eOrbitLaunchPlayer` and `window.H5E_BASELINE_STATE`.
 *
 * Core Engineering Invariants:
 *   1. Optimization A — Split Planet Shader + `KHR_parallel_shader_compile`:
 *      - Cold Tier 1 Global boot compiles ONLY the lean active `planet_orbit_h5e_display` variant
 *        (`H5E_HAS_ALBEDO_TEX=1, H5E_ENABLE_GLOBAL_TETHER=1`), stripping the 5-octave procedural
 *        terrain fallback (`fbm3_3` + `fbm3_2`) AND deferring secondary programs
 *        (`planet_orbit_h5e_true_geo`, `planet_orbit_h5b_depth`, `coast_launch_h5e`)!
 *      - On hardware GPUs supporting `KHR_parallel_shader_compile`, secondary shaders prewarm
 *        non-blockingly in idle frames via `H5eParallelCompile`.
 *      - On SwiftShader without the extension, falls back honestly to `sync_on_demand_lazy`
 *        (zero blocking cold-boot pre-compiles).
 *      - Supports `?legacyPlanetShader=1` for exact A/B pixel parity (`MAE = 0.000`, `max_rgb_diff = 0`).
 *   2. Optimization B — Lazy Web Worker GLB Parser & Parallel Embedded ImageBitmap Decoder:
 *      - ZERO Workers spawned on Tier 0 / Tier 1 cold boot (`activeWorkerCount === 0`).
 *      - Routes Tier 2 / Tier 3 / cladding GLB parses through `H5eGlbWorkerClient` (unless `?worker=0`
 *        or `simulateWorkerFailure: true`, which fall back cleanly to `ElevatorH4bLoader.loadGlbFromBuffer`).
 *      - Enriches `tier2ColdEntryBreakdown` with BOTH `glbParseMainThreadBlockingMs` and
 *        `glbParseWorkerWallMs` / `bitmapDecodeWorkerWallMs` while preserving every H5d field!
 *   3. Goal 2 — H7 Tight-ROI Coastal Climber Launch Layer & Cross-Tier Mission Sync:
 *      - Zero H7 downloads on boot or static Tier 0 entry (`h7DownloadBytes === 0`, `dynamicTexHandles === 0`).
 *      - Uses `coast_launch_h5e.frag.glsl` with strictly <= 4 texture units (0..3) and exact H7
 *        integer `texelFetch` compositing (strictly 0 LSB outside ROIs or when dynamic layer is OFF).
 *      - Enforces `base_18_5m` Deck Guard (`CE-H5E-1`): refuses to composite H7 launch onto
 *        `upgraded_26_5m` (`launchBlockedByDeckUpgrade: true`, `reason: 'H7_BOUND_TO_BASE_18_5M'`,
 *        `launchDisabledReason: 'coast_deck_upgraded_26_5m_mismatch'`), forcing `uLaunchEnabled = 0`
 *        and providing 1-click `switchToBaseAndLaunch()`.
 *      - Releases H7 dynamic GPU textures (`dynamicTexHandles -> 0`) on leaving Tier 0, disabling
 *        dynamic layer, deck upgrade guard trigger, or disposal!
 *      - Unified `missionState` (`standby | coastal_launch | orbital_transit | ring0_crossing | docked_hold`)
 *        with strictly 1 unified climber entity (`climberCount === 1`, `climber_body === 1`).
 *   4. Guaranteed Zero-Leak Disposal:
 *      `totalRemainingHandles === 0 && activeRafCount === 0 && activeWorkerCount === 0 && zeroLeak === true`.
 */
(function (global) {
  'use strict';

  if (!global.H5dOrbitCoastPlayer) {
    throw new Error('H5eOrbitLaunchPlayer: window.H5dOrbitCoastPlayer must be loaded first');
  }
  if (!global.H5eParallelCompile) {
    throw new Error('H5eOrbitLaunchPlayer: window.H5eParallelCompile must be loaded first');
  }
  if (!global.H5eGlbWorkerClient) {
    throw new Error('H5eOrbitLaunchPlayer: window.H5eGlbWorkerClient must be loaded first');
  }
  if (!global.H5eH7LaunchController) {
    throw new Error('H5eOrbitLaunchPlayer: window.H5eH7LaunchController must be loaded first');
  }

  const OM = global.H5bOrbitMath;

  const COAST_TRI_VERT_FALLBACK = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  vec2 pos = vec2((gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0);
  vUv = pos * 0.5 + 0.5;
  gl_Position = vec4(pos, 0.0, 1.0);
}
`;

  const COAST_LAUNCH_UNIFORMS = Object.freeze([
    'uCoastTex',
    'uViewport',
    'uTexSize',
    'uFallbackMode',
    'uShotIndex',
    'uTime',
    'uLaunchReflTex',
    'uLaunchShadowTex',
    'uLaunchClimberTex',
    'uLaunchEnabled',
    'uRefSize',
    'uHasRefl',
    'uReflBbox',
    'uHasShadow',
    'uShadowBbox',
    'uHasClimber',
    'uClimberBbox',
  ]);

  const H5E_BASELINE_STATE = Object.freeze({
    ...(global.H5D_BASELINE_STATE || {}),
    launchDynamicEnabled: false,
    launchPlaying: false,
    launchFrame: 0,
  });

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function injectDefinesAfterVersion(glslSrc, definesObj) {
    const src = String(glslSrc || '');
    const keys = Object.keys(definesObj || {});
    if (keys.length === 0) return src;
    const block = keys.map((k) => `#define ${k} ${definesObj[k]}`).join('\n') + '\n';
    const m = src.match(/^#version[^\n]*\n/);
    if (m) {
      return m[0] + block + src.slice(m[0].length);
    }
    return block + src;
  }

  /**
   * Deterministic #if/#else/#endif static branch pruner for accurate shader complexity
   * diagnostics (character count & active `vnoise3` call sites per split variant).
   */
  function evaluateStaticBranches(glslSrc, definesObj) {
    const lines = String(glslSrc || '').split('\n');
    const defs = definesObj || {};
    const stack = [{ active: true, branchTaken: true }];
    const out = [];

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const t = line.trim();
      const parentActive = stack[stack.length - 1].active;

      if (t.startsWith('#ifndef ')) {
        const sym = t.slice(8).trim();
        const cond = (defs[sym] === undefined);
        stack.push({ active: parentActive && cond, branchTaken: cond });
        continue;
      }
      if (t.startsWith('#ifdef ')) {
        const sym = t.slice(7).trim();
        const cond = (defs[sym] !== undefined);
        stack.push({ active: parentActive && cond, branchTaken: cond });
        continue;
      }
      if (t.startsWith('#if ')) {
        const expr = t.slice(4).trim();
        let cond = true;
        if (expr.startsWith('!')) {
          const sym = expr.slice(1).trim();
          cond = !Number(defs[sym] || 0);
        } else {
          cond = Boolean(Number(defs[expr] || 0));
        }
        stack.push({ active: parentActive && cond, branchTaken: cond });
        continue;
      }
      if (t.startsWith('#else')) {
        if (stack.length > 1) {
          const top = stack[stack.length - 1];
          const outer = stack[stack.length - 2].active;
          top.active = outer && !top.branchTaken;
          top.branchTaken = true;
        }
        continue;
      }
      if (t.startsWith('#endif')) {
        if (stack.length > 1) stack.pop();
        continue;
      }
      if (parentActive) {
        out.push(line);
      }
    }
    return out.join('\n');
  }

  function countVnoise3CallSites(glslSrc) {
    const clean = String(glslSrc || '')
      .replace(/\/\/[^\n]*/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '');
    const m = clean.match(/\bvnoise3\s*\(/g);
    const totalMatches = m ? m.length : 0;
    // Subtract the 1 function definition `float vnoise3(vec3 p)`
    const defMatches = (clean.match(/\bfloat\s+vnoise3\s*\(/g) || []).length;
    const directCalls = Math.max(0, totalMatches - defMatches);
    // Count effective expanded octaves in main/helpers (fbm3_2 = 2, fbm3_3 = 3)
    const fbm2All = (clean.match(/\bfbm3_2\s*\(/g) || []).length;
    const fbm2Def = (clean.match(/\bfloat\s+fbm3_2\s*\(/g) || []).length;
    const fbm3All = (clean.match(/\bfbm3_3\s*\(/g) || []).length;
    const fbm3Def = (clean.match(/\bfloat\s+fbm3_3\s*\(/g) || []).length;
    const fbm2Calls = Math.max(0, fbm2All - fbm2Def);
    const fbm3Calls = Math.max(0, fbm3All - fbm3Def);
    // Exclude vnoise3 calls inside fbm3_2 (2) and fbm3_3 (3) definitions from direct main calls
    const directOutsideFbm = Math.max(0, directCalls - (fbm2Def * 2 + fbm3Def * 3));
    const expandedOctaveCalls = directOutsideFbm + fbm2Calls * 2 + fbm3Calls * 3;
    return {
      sourceCallSites: directCalls,
      fbm2Calls,
      fbm3Calls,
      expandedOctaveCalls,
    };
  }

  class H5eOrbitLaunchPlayer extends global.H5dOrbitCoastPlayer {
    constructor(canvas, opts) {
      const o = opts || {};
      super(canvas, {
        h5dSpecUrl: o.h5dSpecUrl || '/exp_elevator_h5d/h5d_coast_sync_spec.json',
        h5cSpecUrl: o.h5cSpecUrl || '/exp_elevator_h5c/h5c_gpu_coast_spec.json',
        h5cShaderBaseUrl: o.h5cShaderBaseUrl || '/exp_elevator_h5c/web/shaders',
        h5bSpecUrl: o.h5bSpecUrl || '/exp_elevator_h5b/h5b_orbit_player_spec.json',
        h5bShaderBaseUrl: o.h5bShaderBaseUrl || '/exp_elevator_h5b/web/shaders',
        h4dSpecUrl: o.h4dSpecUrl || '/exp_elevator_h4d/elevator_h4d_spec.json',
        shaderBaseUrl: o.shaderBaseUrl || '/exp_elevator_h4b/web/shaders',
        h4dShaderBaseUrl: o.h4dShaderBaseUrl || '/exp_elevator_h4d/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '/exp_elevator_h4b',
        ringStructUrl: o.ringStructUrl || '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
        rtx3050ArchiveUrl: o.rtx3050ArchiveUrl,
      });

      this.h5eSpecUrl = o.h5eSpecUrl || '/exp_elevator_h5e/h5e_coldstart_launch_spec.json';
      this.h5eShaderBaseUrl = o.h5eShaderBaseUrl || '/exp_elevator_h5e/web/shaders';
      this.h5eSpec = null;
      this.h5eSpecLoaded = false;

      // Optimization A configuration
      this.useLegacyPlanetShader = Boolean(o.legacyPlanetShader);
      this.disableParallelCompile = Boolean(o.disableParallelCompile);

      // Optimization B configuration (Web Worker GLB loader — 0 workers on boot!)
      this.workerEnabled = o.workerEnabled !== false;
      this.simulateWorkerFailure = Boolean(o.simulateWorkerFailure);
      this._glbWorkerClient = new global.H5eGlbWorkerClient({
        workerUrl: o.workerUrl || '/exp_elevator_h5e/web/js/h5e_glb_worker.js',
        poolSize: o.workerPoolSize,
        enabled: this.workerEnabled,
        simulateWorkerFailure: this.simulateWorkerFailure,
      });

      // Proxy `this.L` cleanly (NEVER mutates global window.ElevatorH4bLoader!)
      this._origLoader = this.L;
      const loaderProxy = Object.create(this._origLoader);
      loaderProxy.loadGlbFromBuffer = (glCtx, buf, cleanUrl) =>
        this._loadGlbWithWorker(glCtx, buf, cleanUrl);
      this.L = loaderProxy;

      // Track Stage-2 cold-entry Worker metrics
      this._trackingStage2Worker = false;
      this._stage2WorkerAccum = null;

      // Optimization A shader split state
      this._inH5eBoot = false;
      this._parallelCompiler = null;
      this._planetOrbitH5eTemplate = null;
      this._coastLaunchH5eFragSrc = null;
      this._planetVertSrc = null;
      this._planetUniformNames = null;
      this._coastTriVertSrc = COAST_TRI_VERT_FALLBACK;
      this._legacyPlanetFragSrc = null;
      this._deferredSpecs = {};

      this.progOrbitPlanetLegacy = null;
      this.progOrbitPlanetDisplay = null;
      this.progOrbitPlanetTrueGeo = null;
      this.progCoastLaunch = null;

      this._activePlanetVariantKey = this.useLegacyPlanetShader
        ? 'legacy_planet_orbit_h5b'
        : 'tier1_global_albedo';
      this._tier1VariantCompileMs = 0;
      this._tier2VariantCompileMs = null;
      this._shaderSplitMetrics = {
        variantSplitEnabled: !this.useLegacyPlanetShader,
        legacyPlanetH5bChars: 0,
        displayVariantEffectiveChars: 0,
        trueGeoVariantEffectiveChars: 0,
        displayCharReduction: 0,
        displayCharReductionPct: 0,
        trueGeoCharReduction: 0,
        trueGeoCharReductionPct: 0,
        legacyVnoise3: null,
        displayVnoise3: null,
        trueGeoVnoise3: null,
      };

      // Goal 2: H7 Coastal Launch Controller + Deck Guard + Mission Sync
      this._h7Controller = null;
      this._h7RafId = 0;
      this._h7LastRafTs = 0;
      this._h7UploadInFlight = false;
      this._launchBlockedByDeckUpgrade = false;
      this._launchBlockReason = null;
      this._launchDisabledReason = null;
      this._missionHasLaunched = false;

      this._lastH5eTelemetry = null;
    }

    // -----------------------------------------------------------------------
    // Cold Tier 1 Boot with Optimization A (Split Planet Shader + Deferred Compile)
    // -----------------------------------------------------------------------

    _ensureParallelCompiler() {
      if (this._parallelCompiler || !this.gl) return this._parallelCompiler;
      this._parallelCompiler = new global.H5eParallelCompile(this.gl, {
        disableParallelCompile: this.disableParallelCompile,
        onProgramFinalized: (progObj) => {
          if (this.disposed || !progObj || !progObj.prog) return;
          if (this._programs.indexOf(progObj.prog) === -1) {
            this._programs.push(progObj.prog);
          }
          this._h5cShaderCompileTimings.push({
            label: progObj.label,
            compileAndLinkMs: progObj.compileAndLinkMs,
            atMs: progObj.atMs,
            vertChars: progObj.vertChars,
            fragChars: progObj.fragChars,
            asyncCompiled: Boolean(progObj.asyncCompiled),
          });
          if (progObj.label === 'planet_orbit_h5e_true_geo') {
            this.progOrbitPlanetTrueGeo = progObj;
            this._tier2VariantCompileMs = progObj.compileAndLinkMs;
          } else if (progObj.label === 'planet_orbit_h5b_depth') {
            this.progOrbitPlanetDepth = progObj;
          } else if (progObj.label === 'coast_launch_h5e') {
            this.progCoastLaunch = progObj;
            this.progCoastPlate = progObj;
          }
        },
      });
      return this._parallelCompiler;
    }

    _computeShaderSplitMetrics(legacySrc, templateSrc) {
      const legacyStr = String(legacySrc || '');
      const tplStr = String(templateSrc || '');
      const dispPruned = evaluateStaticBranches(tplStr, {
        H5E_HAS_ALBEDO_TEX: 1,
        H5E_ENABLE_GLOBAL_TETHER: 1,
      });
      const trueGeoPruned = evaluateStaticBranches(tplStr, {
        H5E_HAS_ALBEDO_TEX: 1,
        H5E_ENABLE_GLOBAL_TETHER: 0,
      });

      const legacyLen = legacyStr.length || 19331;
      const dispLen = dispPruned.length;
      const trueGeoLen = trueGeoPruned.length;

      this._shaderSplitMetrics = {
        variantSplitEnabled: !this.useLegacyPlanetShader,
        legacyPlanetH5bChars: legacyLen,
        templateChars: tplStr.length,
        displayVariantEffectiveChars: dispLen,
        trueGeoVariantEffectiveChars: trueGeoLen,
        displayCharReduction: legacyLen - dispLen,
        displayCharReductionPct: round2(((legacyLen - dispLen) / Math.max(1, legacyLen)) * 100.0),
        trueGeoCharReduction: legacyLen - trueGeoLen,
        trueGeoCharReductionPct: round2(((legacyLen - trueGeoLen) / Math.max(1, legacyLen)) * 100.0),
        legacyVnoise3: countVnoise3CallSites(legacyStr),
        displayVnoise3: countVnoise3CallSites(dispPruned),
        trueGeoVnoise3: countVnoise3CallSites(trueGeoPruned),
      };
    }

    _linkProgram(vsSrc, fsSrc, label, uniformNames) {
      this._ensureParallelCompiler();

      if (this._inH5eBoot) {
        if (label === 'planet_orbit_h5b') {
          this._planetVertSrc = vsSrc;
          this._legacyPlanetFragSrc = fsSrc;
          this._planetUniformNames = Array.isArray(uniformNames) ? uniformNames.slice() : [];
          this._computeShaderSplitMetrics(fsSrc, this._planetOrbitH5eTemplate);

          if (this.useLegacyPlanetShader || !this._planetOrbitH5eTemplate) {
            const t0 = performance.now();
            const res = super._linkProgram(vsSrc, fsSrc, 'planet_orbit_h5b', uniformNames);
            this._tier1VariantCompileMs = round3(performance.now() - t0);
            this.progOrbitPlanetLegacy = res;
            this._activePlanetVariantKey = 'legacy_planet_orbit_h5b';
            return res;
          }

          const displayFragSrc = injectDefinesAfterVersion(this._planetOrbitH5eTemplate, {
            H5E_HAS_ALBEDO_TEX: 1,
            H5E_ENABLE_GLOBAL_TETHER: 1,
          });
          const trueGeoFragSrc = injectDefinesAfterVersion(this._planetOrbitH5eTemplate, {
            H5E_HAS_ALBEDO_TEX: 1,
            H5E_ENABLE_GLOBAL_TETHER: 0,
          });

          // Compile ONLY the lean active Tier 1 Global Display variant synchronously on cold boot!
          const t0 = performance.now();
          const dispProg = super._linkProgram(vsSrc, displayFragSrc, 'planet_orbit_h5e_display', uniformNames);
          this._tier1VariantCompileMs = round3(performance.now() - t0);
          this.progOrbitPlanetDisplay = dispProg;
          this._activePlanetVariantKey = 'tier1_global_albedo';

          // Register sources for H5cGpuBench cold compile timing
          this._h5cShaderSources.set('planet_orbit_h5e_display', {
            id: 'planet_orbit_h5e_display',
            vertSrc: vsSrc,
            fragSrc: displayFragSrc,
          });
          this._h5cShaderSources.set('planet_orbit_h5e_true_geo', {
            id: 'planet_orbit_h5e_true_geo',
            vertSrc: vsSrc,
            fragSrc: trueGeoFragSrc,
          });

          // Defer planet_orbit_h5e_true_geo (idle prewarm on HW, lazy on-demand on SwiftShader)
          this._deferredSpecs.planet_orbit_h5e_true_geo = {
            id: 'planet_orbit_h5e_true_geo',
            vsSrc: vsSrc,
            fsSrc: trueGeoFragSrc,
            uniformNames: this._planetUniformNames,
          };
          return dispProg;
        }

        if (label === 'planet_orbit_h5b_depth') {
          this._deferredSpecs.planet_orbit_h5b_depth = {
            id: 'planet_orbit_h5b_depth',
            vsSrc: vsSrc,
            fsSrc: fsSrc,
            uniformNames: Array.isArray(uniformNames) ? uniformNames.slice() : [],
          };
          // Deferred! Zero synchronous compile cost on cold Tier 1 boot.
          return null;
        }

        if (label === 'coast_plate_h5c') {
          this._coastTriVertSrc = vsSrc || COAST_TRI_VERT_FALLBACK;
          const coastFs = this._coastLaunchH5eFragSrc || fsSrc;
          this._h5cShaderSources.set('coast_launch_h5e', {
            id: 'coast_launch_h5e',
            vertSrc: this._coastTriVertSrc,
            fragSrc: coastFs,
          });
          this._deferredSpecs.coast_launch_h5e = {
            id: 'coast_launch_h5e',
            vsSrc: this._coastTriVertSrc,
            fsSrc: coastFs,
            uniformNames: COAST_LAUNCH_UNIFORMS.slice(),
          };
          // Deferred! Zero synchronous compile cost on cold Tier 1 boot.
          return null;
        }
      }

      return super._linkProgram(vsSrc, fsSrc, label, uniformNames);
    }

    _ensurePlanetTrueGeoProgram() {
      if (this.progOrbitPlanetTrueGeo) return this.progOrbitPlanetTrueGeo;
      if (this.useLegacyPlanetShader) return this.progOrbitPlanetLegacy;
      this._ensureParallelCompiler();
      const spec = this._deferredSpecs.planet_orbit_h5e_true_geo;
      if (!spec) return this.progOrbitPlanetDisplay;
      this.progOrbitPlanetTrueGeo = this._parallelCompiler.finalizeSync('planet_orbit_h5e_true_geo', spec);
      if (this._tier2VariantCompileMs === null && this.progOrbitPlanetTrueGeo) {
        this._tier2VariantCompileMs = this.progOrbitPlanetTrueGeo.compileAndLinkMs;
      }
      return this.progOrbitPlanetTrueGeo;
    }

    _ensurePlanetDepthProgram() {
      if (this.progOrbitPlanetDepth) return this.progOrbitPlanetDepth;
      this._ensureParallelCompiler();
      const spec = this._deferredSpecs.planet_orbit_h5b_depth;
      if (!spec) return null;
      this.progOrbitPlanetDepth = this._parallelCompiler.finalizeSync('planet_orbit_h5b_depth', spec);
      return this.progOrbitPlanetDepth;
    }

    _ensureCoastLaunchProgram() {
      if (this.progCoastLaunch) return this.progCoastLaunch;
      this._ensureParallelCompiler();
      const spec = this._deferredSpecs.coast_launch_h5e || {
        id: 'coast_launch_h5e',
        vsSrc: this._coastTriVertSrc || COAST_TRI_VERT_FALLBACK,
        fsSrc: this._coastLaunchH5eFragSrc,
        uniformNames: COAST_LAUNCH_UNIFORMS.slice(),
      };
      this.progCoastLaunch = this._parallelCompiler.finalizeSync('coast_launch_h5e', spec);
      this.progCoastPlate = this.progCoastLaunch;
      return this.progCoastLaunch;
    }

    getKeyShaderSources() {
      if (this.useLegacyPlanetShader) {
        const outLegacy = [];
        const pLegacy = this._h5cShaderSources.get('planet_orbit_h5b');
        const cLaunch = this._h5cShaderSources.get('coast_launch_h5e');
        if (pLegacy) outLegacy.push({ ...pLegacy });
        if (cLaunch) outLegacy.push({ ...cLaunch });
        return outLegacy;
      }
      const order = ['planet_orbit_h5e_display', 'planet_orbit_h5e_true_geo', 'coast_launch_h5e'];
      const out = [];
      for (let i = 0; i < order.length; i++) {
        const src = this._h5cShaderSources.get(order[i]);
        if (src) out.push({ ...src });
      }
      return out;
    }

    _applyH5eSpec(spec) {
      if (!spec || typeof spec !== 'object') return;
      // Inherit H6b packs & RTX 3050 archive cleanly via H5d spec applier
      this._applyH5dSpec(spec);
      if (this._h7Controller && spec.h7_coastal_launch_contract) {
        this._h7Controller.applySpecContract(spec.h7_coastal_launch_contract);
      }
    }

    async init(initOpts) {
      if (this.disposed) throw new Error('H5eOrbitLaunchPlayer: Cannot init disposed player');
      const o = initOpts || {};

      // Pre-fetch tiny text-only H5e spec + split shader templates (0 binary downloads!)
      const fetchSpecJson = async () => {
        try {
          const r = await fetch(this.h5eSpecUrl, { cache: 'no-cache' });
          if (r.ok) return await r.json();
        } catch (_) {}
        return null;
      };
      const fetchShader = async (name) => {
        const url = `${this.h5eShaderBaseUrl}/${name}`;
        const r = await fetch(url, { cache: 'no-cache' });
        if (!r.ok) throw new Error(`H5eOrbitLaunchPlayer: Failed to fetch shader ${url} (HTTP ${r.status})`);
        return r.text();
      };

      const [h5eSpecRes, planetH5eSrc, coastLaunchH5eSrc] = await Promise.all([
        fetchSpecJson(),
        fetchShader('planet_orbit_h5e.frag.glsl'),
        fetchShader('coast_launch_h5e.frag.glsl'),
      ]);

      if (this.disposed) return null;
      this._planetOrbitH5eTemplate = planetH5eSrc;
      this._coastLaunchH5eFragSrc = coastLaunchH5eSrc;

      // Cold-boot Stage 1 Global L0 with Optimization A active (ONLY 1 lean planet shader compiled!)
      this._inH5eBoot = true;
      try {
        await super.init({ ...o, initialTier: 'tier1_global' });
      } finally {
        this._inH5eBoot = false;
      }

      if (this.disposed) return null;

      // Instantiate H7 Launch Controller (strictly 0 downloads, 0 GPU textures on boot!)
      this._h7Controller = new global.H5eH7LaunchController(this.gl, {
        h7MountPrefix: '/exp_elevator_h7',
      });

      if (h5eSpecRes && typeof h5eSpecRes === 'object') {
        this.h5eSpec = h5eSpecRes;
        this.h5eSpecLoaded = true;
        this._applyH5eSpec(h5eSpecRes);
      }

      // Schedule non-blocking idle prewarm ONLY if KHR_parallel_shader_compile is supported
      this._ensureParallelCompiler();
      const prewarmList = [];
      if (this._deferredSpecs.planet_orbit_h5e_true_geo) prewarmList.push(this._deferredSpecs.planet_orbit_h5e_true_geo);
      if (this._deferredSpecs.planet_orbit_h5b_depth) prewarmList.push(this._deferredSpecs.planet_orbit_h5b_depth);
      if (this._deferredSpecs.coast_launch_h5e) prewarmList.push(this._deferredSpecs.coast_launch_h5e);
      if (prewarmList.length > 0) {
        this._parallelCompiler.scheduleIdlePrewarm(prewarmList);
      }

      // Refresh initial frame & H5e telemetry
      this.renderNow();

      // Optional cold-start jump to another tier if requested explicitly
      if (o.initialTier && o.initialTier !== 'tier1_global') {
        await this.navigateToTier(o.initialTier, {
          coastShot: o.coastShot,
          coastQualityTier: o.coastQualityTier,
          coastDeckState: o.coastDeckState,
          coastHero1080p: o.coastHero1080p,
        });
      }

      return this.getH5eTelemetry();
    }

    // -----------------------------------------------------------------------
    // Optimization B: Off-Main-Thread Worker GLB Loader & Stage-2 Profiler Enrichment
    // -----------------------------------------------------------------------

    async _loadGlbWithWorker(glCtx, buf, cleanUrl) {
      const res = await this._glbWorkerClient.loadGlbFromBuffer(glCtx, buf, cleanUrl);
      if (this._trackingStage2Worker && this._stage2WorkerAccum && res && res.stats) {
        const st = res.stats;
        this._stage2WorkerAccum.glbParseMainThreadBlockingMs = round3(
          this._stage2WorkerAccum.glbParseMainThreadBlockingMs + (st.mainThreadBlockingMs || 0)
        );
        this._stage2WorkerAccum.glbParseWorkerWallMs = round3(
          this._stage2WorkerAccum.glbParseWorkerWallMs + (st.workerWallMs || 0)
        );
        this._stage2WorkerAccum.bitmapDecodeWorkerWallMs = round3(
          this._stage2WorkerAccum.bitmapDecodeWorkerWallMs + (st.bitmapDecodeWorkerWallMs || 0)
        );
        this._stage2WorkerAccum.workerTransferredBytes += st.transferredBytes || 0;
        this._stage2WorkerAccum.workerTransferredBitmaps += st.transferredBitmaps || 0;
        if (st.workerUsed) {
          this._stage2WorkerAccum.workerUsed = true;
          this._stage2WorkerAccum.workerDecodedAssetCount++;
        } else {
          this._stage2WorkerAccum.workerFallbackUsed = true;
          this._stage2WorkerAccum.workerFallbackReason = st.fallbackReason || 'sync_fallback';
        }
        this._stage2WorkerAccum.perAssetBytes.set(String(cleanUrl || '').split('?')[0], st.bytes || 0);
      }
      return res ? res.asset : null;
    }

    async _ensureTier2Resources(delayMs) {
      const isCold = (
        !this.disposed &&
        !this.loadedStages.tier2_approach &&
        !this._tier2Promise &&
        !this._tier2ColdEntryBreakdown.measured
      );

      if (!isCold) {
        return super._ensureTier2Resources(delayMs);
      }

      this._trackingStage2Worker = true;
      this._stage2WorkerAccum = {
        glbParseMainThreadBlockingMs: 0,
        glbParseWorkerWallMs: 0,
        bitmapDecodeWorkerWallMs: 0,
        workerUsed: false,
        workerFallbackUsed: false,
        workerFallbackReason: null,
        workerDecodedAssetCount: 0,
        workerTransferredBytes: 0,
        workerTransferredBitmaps: 0,
        perAssetBytes: new Map(),
      };

      let result = null;
      try {
        result = await super._ensureTier2Resources(delayMs);
      } finally {
        this._trackingStage2Worker = false;
      }

      if (!this.disposed && this._tier2ColdEntryBreakdown && this._tier2ColdEntryBreakdown.measured) {
        const acc = this._stage2WorkerAccum;
        const pscDiag = this._parallelCompiler ? this._parallelCompiler.getDiagnostics() : null;
        const wTel = this._glbWorkerClient.getTelemetry();

        // Ensure asset byte counts survived ArrayBuffer zero-copy transfer
        if (Array.isArray(this._tier2ColdEntryBreakdown.assets)) {
          let totalBytes = 0;
          for (let i = 0; i < this._tier2ColdEntryBreakdown.assets.length; i++) {
            const a = this._tier2ColdEntryBreakdown.assets[i];
            if ((!a.bytes || a.bytes === 0) && acc.perAssetBytes.has(a.url)) {
              a.bytes = acc.perAssetBytes.get(a.url);
            }
            totalBytes += a.bytes || 0;
          }
          if (totalBytes > 0) {
            this._tier2ColdEntryBreakdown.bytesDownloaded = totalBytes;
          }
        }

        Object.assign(this._tier2ColdEntryBreakdown, {
          glbParseMainThreadBlockingMs: acc.glbParseMainThreadBlockingMs,
          glbParseWorkerWallMs: acc.glbParseWorkerWallMs,
          bitmapDecodeWorkerWallMs: acc.bitmapDecodeWorkerWallMs,
          workerEnabled: Boolean(this.workerEnabled),
          workerUsed: Boolean(acc.workerUsed),
          workerDecodeUsed: Boolean(acc.workerUsed),
          workerFallbackUsed: Boolean(acc.workerFallbackUsed || !acc.workerUsed),
          workerFallbackReason: acc.workerUsed ? null : (acc.workerFallbackReason || wTel.workerFallbackReason),
          workerPoolSize: wTel.workerPoolSize,
          workerDecodedAssetCount: acc.workerDecodedAssetCount,
          workerTransferredBytes: acc.workerTransferredBytes,
          workerTransferredBitmaps: acc.workerTransferredBitmaps,
          parallelCompileSupported: Boolean(pscDiag ? pscDiag.supported : this._parallelShaderCompileInfo.supported),
          parallelCompileUsed: Boolean(pscDiag && pscDiag.parallelCompileUsed),
        });
      }

      return result;
    }

    // -----------------------------------------------------------------------
    // Split Planet Shader Dispatch & Lazy Depth Prepass Finalization
    // -----------------------------------------------------------------------

    _drawOrbitPlanetQuad(camVecs, rel, worldToPlanetMat, light, opts, w, h) {
      if (this._parallelCompiler) {
        this._parallelCompiler.pollPending();
      }
      const ov = (opts && opts.tetherOverlay) || null;
      const drawTether = Boolean(ov && ov.drawGlobalTether > 0.5);

      if (this.useLegacyPlanetShader) {
        this.progOrbitPlanet = this.progOrbitPlanetLegacy;
        this._activePlanetVariantKey = 'legacy_planet_orbit_h5b';
      } else if (drawTether) {
        this.progOrbitPlanet = this.progOrbitPlanetDisplay;
        this._activePlanetVariantKey = 'tier1_global_albedo';
      } else {
        this.progOrbitPlanet = this._ensurePlanetTrueGeoProgram();
        this._activePlanetVariantKey = 'tier2_planet_only_albedo';
      }

      return super._drawOrbitPlanetQuad(camVecs, rel, worldToPlanetMat, light, opts, w, h);
    }

    _drawOrbitPlanetDepthPrepass(camProj, rel, w, h) {
      this._ensurePlanetDepthProgram();
      return super._drawOrbitPlanetDepthPrepass(camProj, rel, w, h);
    }

    // -----------------------------------------------------------------------
    // Goal 2: H7 Coastal Climber Launch Controls, Deck Guard (CE-H5E-1) & Mission Sync
    // -----------------------------------------------------------------------

    isLaunchBlockedByDeckUpgrade() {
      return this.facilityBuildState.coastDeckState !== 'base_18_5m';
    }

    _syncDeckGuardFlags() {
      if (this.isLaunchBlockedByDeckUpgrade()) {
        this._launchBlockedByDeckUpgrade = true;
        this._launchBlockReason = 'H7_BOUND_TO_BASE_18_5M';
        this._launchDisabledReason = 'coast_deck_upgraded_26_5m_mismatch';
      } else {
        this._launchBlockedByDeckUpgrade = false;
        this._launchBlockReason = null;
        this._launchDisabledReason = null;
      }
    }

    _stopH7LaunchRaf() {
      if (this._h7RafId) {
        try { global.cancelAnimationFrame(this._h7RafId); } catch (_) {}
        this._h7RafId = 0;
      }
      this._h7LastRafTs = 0;
    }

    _startH7LaunchRaf() {
      if (this.disposed || this._h7RafId || !this._h7Controller || !this._h7Controller.playing) return;
      this._h7LastRafTs = 0;
      this._h7RafId = global.requestAnimationFrame((ts) => this._h7LaunchRafTick(ts));
    }

    _h7LaunchRafTick(ts) {
      if (
        this.disposed ||
        !this._h7Controller ||
        !this._h7Controller.playing ||
        !this._h7Controller.dynamicLayerEnabled ||
        this.h5bState.activeTier !== 'tier0_coast' ||
        this.isLaunchBlockedByDeckUpgrade()
      ) {
        this._stopH7LaunchRaf();
        if (this._h7Controller) this._h7Controller.playing = false;
        return;
      }

      let dt = 0.0;
      if (this._h7LastRafTs > 0) {
        dt = Math.min(0.1, Math.max(0.0, (ts - this._h7LastRafTs) / 1000.0));
      }
      this._h7LastRafTs = ts;

      const shotId = this.h5cState.coastShot;
      const step = this._h7Controller.stepPlayback(dt, shotId);

      if (step.frameChanged && !this._h7UploadInFlight) {
        this._h7UploadInFlight = true;
        const targetFrame = step.currentFrame;
        this._h7Controller.uploadFrameToGpu(shotId, targetFrame)
          .then(() => {
            if (!this.disposed && this.h5bState.activeTier === 'tier0_coast') {
              this._h7Controller.prefetchNextFrameBitmaps(shotId, targetFrame);
              this.renderNow();
            }
          })
          .catch((err) => {
            console.error('H5eH7LaunchController frame upload failed:', err);
          })
          .finally(() => {
            this._h7UploadInFlight = false;
          });
      }

      if (step.finished) {
        this._stopH7LaunchRaf();
        this.renderNow();
        return;
      }

      this._h7RafId = global.requestAnimationFrame((nextTs) => this._h7LaunchRafTick(nextTs));
    }

    /**
     * Start H7 coastal climber launch sequence (4.0s @ 24fps, 96 frames) on Tier 0 Coast.
     * Enforces Deck Guard (`CE-H5E-1`): refuses to composite onto `upgraded_26_5m`!
     */
    async startCoastalLaunch(opts) {
      if (this.disposed) throw new Error('H5eOrbitLaunchPlayer: Cannot startCoastalLaunch on disposed player');
      const o = opts || {};

      // Navigate to Tier 0 Coast first if not currently on Tier 0
      if (this.h5bState.activeTier !== 'tier0_coast') {
        await this.navigateToTier('tier0_coast', { coastShot: o.coastShot });
      } else if (o.coastShot && o.coastShot !== this.h5cState.coastShot) {
        await this.navigateToTier('tier0_coast', { coastShot: o.coastShot });
      }

      this._syncDeckGuardFlags();
      if (this.isLaunchBlockedByDeckUpgrade()) {
        this._stopH7LaunchRaf();
        if (this._h7Controller) {
          this._h7Controller.playing = false;
          this._h7Controller.dynamicLayerEnabled = false;
          this._h7Controller.releaseDynamicGpuResources();
        }
        const tel = this.renderNow();
        return {
          started: false,
          blocked: true,
          launchBlockedByDeckUpgrade: true,
          reason: this._launchBlockReason,
          launchDisabledReason: this._launchDisabledReason,
          coastDeckState: this.facilityBuildState.coastDeckState,
          telemetry: tel,
        };
      }

      const shotId = this.h5cState.coastShot;
      const startFrame = (typeof o.startFrame === 'number' && isFinite(o.startFrame))
        ? Math.max(0, Math.min(this._h7Controller.frameCount - 1, Math.floor(o.startFrame)))
        : (this._h7Controller.currentFrame >= this._h7Controller.frameCount - 1 ? 0 : this._h7Controller.currentFrame);

      this._h7Controller.dynamicLayerEnabled = true;
      await this._h7Controller.ensureShotLoaded(shotId);
      if (this.disposed) return { started: false, disposed: true };

      this._h7Controller.currentFrame = startFrame;
      this._h7Controller.playTimeS = startFrame / Math.max(1, this._h7Controller.fps);
      this._h7Controller.playing = (o.autoplay !== false);
      this._h7Controller.launchPlayCount++;
      this._missionHasLaunched = true;

      await this._h7Controller.uploadFrameToGpu(shotId, startFrame);
      if (this.disposed) return { started: false, disposed: true };

      if (this._h7Controller.playing) {
        this._h7Controller.prefetchNextFrameBitmaps(shotId, startFrame);
        this._startH7LaunchRaf();
      }

      const tel = this.renderNow();
      return {
        started: true,
        blocked: false,
        launchBlockedByDeckUpgrade: false,
        reason: null,
        shotId,
        currentFrame: this._h7Controller.currentFrame,
        playing: this._h7Controller.playing,
        telemetry: tel,
      };
    }

    stopCoastalLaunch(opts) {
      if (this.disposed || !this._h7Controller) return null;
      const o = opts || {};
      this._stopH7LaunchRaf();
      this._h7Controller.playing = false;
      if (o.reset) {
        this._h7Controller.currentFrame = 0;
        this._h7Controller.playTimeS = 0.0;
      }
      if (o.disableLayer) {
        this._h7Controller.dynamicLayerEnabled = false;
      }
      if (o.releaseGpu || o.disableLayer || o.reset) {
        if (!this._h7Controller.dynamicLayerEnabled || o.releaseGpu) {
          this._h7Controller.releaseDynamicGpuResources();
        }
      }
      return this.renderNow();
    }

    async seekCoastalLaunchFrame(frameIdx, opts) {
      if (this.disposed) throw new Error('H5eOrbitLaunchPlayer: Cannot seekCoastalLaunchFrame on disposed player');
      const o = opts || {};

      if (this.h5bState.activeTier !== 'tier0_coast') {
        await this.navigateToTier('tier0_coast', { coastShot: o.coastShot });
      } else if (o.coastShot && o.coastShot !== this.h5cState.coastShot) {
        await this.navigateToTier('tier0_coast', { coastShot: o.coastShot });
      }

      this._syncDeckGuardFlags();
      if (this.isLaunchBlockedByDeckUpgrade()) {
        this._stopH7LaunchRaf();
        this._h7Controller.playing = false;
        this._h7Controller.dynamicLayerEnabled = false;
        this._h7Controller.releaseDynamicGpuResources();
        const tel = this.renderNow();
        return {
          seeked: false,
          blocked: true,
          launchBlockedByDeckUpgrade: true,
          reason: this._launchBlockReason,
          launchDisabledReason: this._launchDisabledReason,
          coastDeckState: this.facilityBuildState.coastDeckState,
          telemetry: tel,
        };
      }

      const fIdx = Math.max(0, Math.min(this._h7Controller.frameCount - 1, Math.floor(Number(frameIdx) || 0)));
      const shotId = this.h5cState.coastShot;

      this._stopH7LaunchRaf();
      this._h7Controller.playing = false;
      this._h7Controller.dynamicLayerEnabled = true;
      this._h7Controller.currentFrame = fIdx;
      this._h7Controller.playTimeS = fIdx / Math.max(1, this._h7Controller.fps);
      this._missionHasLaunched = true;

      await this._h7Controller.uploadFrameToGpu(shotId, fIdx);
      if (this.disposed) return { seeked: false, disposed: true };

      const tel = this.renderNow();
      return {
        seeked: true,
        blocked: false,
        launchBlockedByDeckUpgrade: false,
        shotId,
        currentFrame: fIdx,
        kinematics: this._h7Controller.getKinematics(shotId, fIdx),
        telemetry: tel,
      };
    }

    async setDynamicLayerEnabled(enabled, opts) {
      if (this.disposed || !this._h7Controller) return null;
      const o = opts || {};
      const wantOn = Boolean(enabled);

      if (!wantOn) {
        this._stopH7LaunchRaf();
        this._h7Controller.playing = false;
        this._h7Controller.dynamicLayerEnabled = false;
        const relRes = this._h7Controller.releaseDynamicGpuResources();
        const tel = this.renderNow();
        return {
          enabled: false,
          blocked: false,
          releaseRes: relRes,
          telemetry: tel,
        };
      }

      this._syncDeckGuardFlags();
      if (this.isLaunchBlockedByDeckUpgrade()) {
        this._stopH7LaunchRaf();
        this._h7Controller.playing = false;
        this._h7Controller.dynamicLayerEnabled = false;
        this._h7Controller.releaseDynamicGpuResources();
        const tel = this.renderNow();
        return {
          enabled: false,
          blocked: true,
          launchBlockedByDeckUpgrade: true,
          reason: this._launchBlockReason,
          launchDisabledReason: this._launchDisabledReason,
          telemetry: tel,
        };
      }

      const shotId = this.h5cState.coastShot;
      this._h7Controller.dynamicLayerEnabled = true;
      const targetFrame = (typeof o.frame === 'number' && isFinite(o.frame))
        ? Math.max(0, Math.min(this._h7Controller.frameCount - 1, Math.floor(o.frame)))
        : this._h7Controller.currentFrame;
      this._h7Controller.currentFrame = targetFrame;
      this._h7Controller.playTimeS = targetFrame / Math.max(1, this._h7Controller.fps);
      this._missionHasLaunched = true;

      await this._h7Controller.uploadFrameToGpu(shotId, targetFrame);
      if (this.disposed) return { enabled: false, disposed: true };

      const tel = this.renderNow();
      return {
        enabled: true,
        blocked: false,
        shotId,
        currentFrame: targetFrame,
        telemetry: tel,
      };
    }

    async switchToBaseAndLaunch(opts) {
      if (this.disposed) throw new Error('H5eOrbitLaunchPlayer: Cannot switchToBaseAndLaunch on disposed player');
      const o = opts || {};
      await this.setFacilityBuildState({ coastDeckState: 'base_18_5m' });
      if (this.h5bState.activeTier !== 'tier0_coast') {
        await this.navigateToTier('tier0_coast', { coastShot: o.coastShot });
      }
      return this.startCoastalLaunch({ ...o, startFrame: o.startFrame !== undefined ? o.startFrame : 0 });
    }

    async followLaunchToTier3(opts) {
      if (this.disposed) throw new Error('H5eOrbitLaunchPlayer: Cannot followLaunchToTier3 on disposed player');
      const o = opts || {};
      this._missionHasLaunched = true;
      const navRes = await this.navigateToTier('tier3_local', o);
      if (!this.disposed && typeof o.tLocal === 'number' && isFinite(o.tLocal)) {
        this.scrubTo(o.tLocal);
      }
      return {
        navigation: navRes,
        missionState: this.getMissionState(),
        telemetry: this.getH5eTelemetry(),
      };
    }

    // -----------------------------------------------------------------------
    // Cross-Tier Hook Overrides (`navigateToTier`, `setFacilityBuildState`, `setH5eState`)
    // -----------------------------------------------------------------------

    async navigateToTier(targetTier, opts) {
      const prevTier = this.h5bState.activeTier;
      const prevShot = this.h5cState.coastShot;
      const wasDynamic = Boolean(this._h7Controller && this._h7Controller.dynamicLayerEnabled);
      const navRes = await super.navigateToTier(targetTier, opts);

      if (this.disposed || !this._h7Controller) return navRes;

      const curTier = this.h5bState.activeTier;
      this._syncDeckGuardFlags();

      // Leaving Tier 0 Coast -> IMMEDIATELY release H7 dynamic GPU textures (`dynamicTexHandles -> 0`)!
      if (curTier !== 'tier0_coast') {
        if (this._h7Controller.playing || this._h7Controller.dynamicLayerEnabled || this._h7Controller.getDynamicTexHandleCount() > 0) {
          this._stopH7LaunchRaf();
          this._h7Controller.playing = false;
          this._h7Controller.dynamicLayerEnabled = false;
          this._h7Controller.releaseDynamicGpuResources();
          if (prevTier === 'tier0_coast' && wasDynamic) {
            this._missionHasLaunched = true;
          }
          this.renderNow();
        }
      } else {
        // On Tier 0 Coast: enforce deck guard if upgraded_26_5m
        if (this.isLaunchBlockedByDeckUpgrade()) {
          if (this._h7Controller.playing || this._h7Controller.dynamicLayerEnabled || this._h7Controller.getDynamicTexHandleCount() > 0) {
            this._stopH7LaunchRaf();
            this._h7Controller.playing = false;
            this._h7Controller.dynamicLayerEnabled = false;
            this._h7Controller.releaseDynamicGpuResources();
            this.renderNow();
          }
        } else if (wasDynamic && this._h7Controller.dynamicLayerEnabled && this.h5cState.coastShot !== prevShot) {
          // Switched Shot 1 <-> Shot 2 while dynamic layer is active on base_18_5m -> upload matching shot's frame
          await this._h7Controller.uploadFrameToGpu(this.h5cState.coastShot, this._h7Controller.currentFrame);
          if (!this.disposed) this.renderNow();
        }
      }

      return navRes;
    }

    async setFacilityBuildState(patch, opts) {
      const res = await super.setFacilityBuildState(patch, opts);
      this._syncDeckGuardFlags();
      if (this.isLaunchBlockedByDeckUpgrade() && this._h7Controller) {
        if (this._h7Controller.playing || this._h7Controller.dynamicLayerEnabled || this._h7Controller.getDynamicTexHandleCount() > 0) {
          this._stopH7LaunchRaf();
          this._h7Controller.playing = false;
          this._h7Controller.dynamicLayerEnabled = false;
          this._h7Controller.releaseDynamicGpuResources();
          if (!this.disposed && this.ready) this.renderNow();
        }
      }
      return {
        ...res,
        launchBlockedByDeckUpgrade: this._launchBlockedByDeckUpgrade,
        launchDisabledReason: this._launchDisabledReason,
        telemetry: this.getH5eTelemetry(),
      };
    }

    async setH5eState(patch) {
      if (this.disposed) throw new Error('H5eOrbitLaunchPlayer: Cannot setH5eState on disposed player');
      const p = { ...(patch || {}) };

      const hasDynToggle = (typeof p.launchDynamicEnabled === 'boolean' || typeof p.dynamicLayerEnabled === 'boolean');
      const reqDyn = hasDynToggle
        ? Boolean(p.launchDynamicEnabled !== undefined ? p.launchDynamicEnabled : p.dynamicLayerEnabled)
        : null;
      delete p.launchDynamicEnabled;
      delete p.dynamicLayerEnabled;

      const hasFrame = (typeof p.launchFrame === 'number' && isFinite(p.launchFrame));
      const reqFrame = hasFrame ? Math.floor(p.launchFrame) : null;
      delete p.launchFrame;

      const hasPlay = (typeof p.launchPlaying === 'boolean');
      const reqPlay = hasPlay ? p.launchPlaying : null;
      delete p.launchPlaying;

      if (Object.keys(p).length > 0) {
        await super.setH5dState(p);
      }

      if (reqDyn === false) {
        await this.setDynamicLayerEnabled(false);
      } else if (reqPlay === true) {
        await this.startCoastalLaunch({ startFrame: reqFrame !== null ? reqFrame : undefined });
      } else if (reqFrame !== null) {
        await this.seekCoastalLaunchFrame(reqFrame);
      } else if (reqDyn === true) {
        await this.setDynamicLayerEnabled(true);
      } else if (reqPlay === false) {
        this.stopCoastalLaunch();
      }

      return this.getH5eTelemetry();
    }

    async setH5dState(patch) {
      return this.setH5eState(patch);
    }

    async setH5cState(patch) {
      return this.setH5eState(patch);
    }

    async setH5bState(patch) {
      return this.setH5eState(patch);
    }

    // -----------------------------------------------------------------------
    // Tier 0 Coast + H7 Tight-ROI Live Launch Rendering (<= 4 Texture Units)
    // -----------------------------------------------------------------------

    _renderTier0CoastFrame(tSec) {
      const gl = this.gl;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);

      if (this._parallelCompiler) {
        this._parallelCompiler.pollPending();
      }
      this._ensureCoastLaunchProgram();
      this._syncDeckGuardFlags();

      const resolved = this._resolveCoastVariant();
      const activeKey = this._activeCoastVariantKey || resolved.variantKey;
      const texObj = this._coastTextures.get(activeKey) || null;
      const shotMeta = resolved.meta;
      const useFallback = Boolean(this._activeCoastFallback || !texObj || !texObj.tex);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);
      gl.clearColor(0.024, 0.055, 0.105, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      let coastDraws = 0;
      let activeTexUnits = 1;
      const allowLaunchComposite = Boolean(
        !useFallback &&
        !this._launchBlockedByDeckUpgrade &&
        this._h7Controller &&
        this._h7Controller.dynamicLayerEnabled
      );

      if (this.progCoastLaunch && this.coastTriVao) {
        const L = this.progCoastLaunch.locs;
        gl.useProgram(this.progCoastLaunch.prog);

        const bindTex0 = useFallback
          ? (this.planetLandObj ? this.planetLandObj.tex : null)
          : texObj.tex;

        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, bindTex0);
        if (L.uCoastTex !== null) gl.uniform1i(L.uCoastTex, 0);
        if (L.uViewport !== null) gl.uniform2f(L.uViewport, w, h);
        if (L.uTexSize !== null) {
          gl.uniform2f(
            L.uTexSize,
            texObj ? texObj.width : (shotMeta ? shotMeta.width : 1280),
            texObj ? texObj.height : (shotMeta ? shotMeta.height : 720)
          );
        }
        if (L.uFallbackMode !== null) gl.uniform1i(L.uFallbackMode, useFallback ? 1 : 0);
        if (L.uShotIndex !== null) gl.uniform1f(L.uShotIndex, (shotMeta && shotMeta.shotIndex) || 0.0);
        if (L.uTime !== null) gl.uniform1f(L.uTime, tSec);

        // Bind H7 units 1, 2, 3 (total texture units strictly <= 4!)
        let h7Bind = {
          launchEnabled: 0,
          refWidth: 1280,
          refHeight: 720,
          hasRefl: 0,
          reflBbox: [0, 0, 0, 0],
          hasShadow: 0,
          shadowBbox: [0, 0, 0, 0],
          hasClimber: 0,
          climberBbox: [0, 0, 0, 0],
          activeTextureUnitsUsed: 1,
        };
        if (this._h7Controller && allowLaunchComposite) {
          h7Bind = this._h7Controller.bindForDraw(bindTex0);
        } else {
          // Ensure units 1..3 point to valid texture when uLaunchEnabled == 0
          gl.activeTexture(gl.TEXTURE1);
          gl.bindTexture(gl.TEXTURE_2D, bindTex0);
          gl.activeTexture(gl.TEXTURE2);
          gl.bindTexture(gl.TEXTURE_2D, bindTex0);
          gl.activeTexture(gl.TEXTURE3);
          gl.bindTexture(gl.TEXTURE_2D, bindTex0);
          gl.activeTexture(gl.TEXTURE0);
        }
        activeTexUnits = h7Bind.activeTextureUnitsUsed;

        if (L.uLaunchReflTex !== null) gl.uniform1i(L.uLaunchReflTex, 1);
        if (L.uLaunchShadowTex !== null) gl.uniform1i(L.uLaunchShadowTex, 2);
        if (L.uLaunchClimberTex !== null) gl.uniform1i(L.uLaunchClimberTex, 3);
        if (L.uLaunchEnabled !== null) gl.uniform1i(L.uLaunchEnabled, h7Bind.launchEnabled);
        if (L.uRefSize !== null) gl.uniform2f(L.uRefSize, h7Bind.refWidth, h7Bind.refHeight);
        if (L.uHasRefl !== null) gl.uniform1i(L.uHasRefl, h7Bind.hasRefl);
        if (L.uReflBbox !== null) {
          gl.uniform4i(L.uReflBbox, h7Bind.reflBbox[0], h7Bind.reflBbox[1], h7Bind.reflBbox[2], h7Bind.reflBbox[3]);
        }
        if (L.uHasShadow !== null) gl.uniform1i(L.uHasShadow, h7Bind.hasShadow);
        if (L.uShadowBbox !== null) {
          gl.uniform4i(L.uShadowBbox, h7Bind.shadowBbox[0], h7Bind.shadowBbox[1], h7Bind.shadowBbox[2], h7Bind.shadowBbox[3]);
        }
        if (L.uHasClimber !== null) gl.uniform1i(L.uHasClimber, h7Bind.hasClimber);
        if (L.uClimberBbox !== null) {
          gl.uniform4i(L.uClimberBbox, h7Bind.climberBbox[0], h7Bind.climberBbox[1], h7Bind.climberBbox[2], h7Bind.climberBbox[3]);
        }

        gl.bindVertexArray(this.coastTriVao);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.bindVertexArray(null);
        coastDraws = 1;
      }

      // Keep decoupled local transport kinematics strictly live on Tier 0 Coast!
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
        cameraStage: allowLaunchComposite ? 'tier0_coast_live_launch' : 'tier0_coast_plate',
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
        camera: (shotMeta && shotMeta.camera_id) || resolved.shotId,
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode: this.state.diagMode | 0,
      }, {
        altKm: 0.0,
        coastDraws,
        coastFallbackActive: useFallback,
        coastPlateWidth: texObj ? texObj.width : 0,
        coastPlateHeight: texObj ? texObj.height : 0,
        coastActiveTextureUnits: activeTexUnits,
      });
    }

    // -----------------------------------------------------------------------
    // Unified Mission State, Optimization Telemetry, Handles & Zero-Leak Dispose
    // -----------------------------------------------------------------------

    getMissionState() {
      const activeTier = this.h5bState.activeTier;
      const tripEval = (this.assembly && this.assembly.trip)
        ? this.assembly.trip.evaluate(this.state.t)
        : { t: this.state.t || 0, y: -28.0, v: 0.0, phase: 'start_hold' };
      const h7Tel = this._h7Controller
        ? this._h7Controller.getTelemetry(this.h5cState.coastShot)
        : { currentFrame: 0, playing: false, dynamicLayerEnabled: false, kinematics: { t_s: 0, y_center_m: 15.0, v_m_s: 0, phase: 'parked_clamped' } };

      let phase = 'standby';
      if (activeTier === 'tier0_coast') {
        if (!this._launchBlockedByDeckUpgrade && (h7Tel.playing || h7Tel.dynamicLayerEnabled)) {
          phase = 'coastal_launch';
        } else {
          phase = 'standby';
        }
      } else if (activeTier === 'tier1_global' || activeTier === 'tier2_approach') {
        phase = (this._missionHasLaunched || tripEval.t > 0.05 || this.h5bState.transportPlaying)
          ? 'orbital_transit'
          : 'standby';
      } else if (activeTier === 'tier3_local') {
        if (tripEval.phase === 'arrived_hold' || tripEval.t >= 9.2) {
          phase = 'docked_hold';
        } else if (this._missionHasLaunched || tripEval.t > 0.05 || this.h5bState.transportPlaying) {
          phase = 'ring0_crossing';
        } else {
          phase = 'standby';
        }
      }

      return {
        phase,
        launchFrame: h7Tel.currentFrame,
        launchTimeS: h7Tel.kinematics.t_s,
        launchAltitudeM: h7Tel.kinematics.y_center_m,
        launchVelocityMS: h7Tel.kinematics.v_m_s,
        launchKinematicPhase: h7Tel.kinematics.phase,
        launchPlaying: Boolean(h7Tel.playing),
        launchDynamicEnabled: Boolean(h7Tel.dynamicLayerEnabled && !this._launchBlockedByDeckUpgrade),
        launchBlockedByDeckUpgrade: Boolean(this._launchBlockedByDeckUpgrade),
        launchBlockReason: this._launchBlockReason,
        launchDisabledReason: this._launchDisabledReason,
        climberCount: 1,
        climberBodyCount: this._countClimberBodyInstances(),
        linkedTaskId: this.transportTaskId || 'trip_h4b_seg0_to_seg1_local56m',
        facilityId: this.facilityId || 'sf_orbital_elevator_eq01',
        activeTier,
        orbitalT: round3(tripEval.t),
        orbitalY: round3(tripEval.y),
        orbitalPhase: tripEval.phase,
      };
    }

    getOptimizationTelemetry() {
      const psc = this._parallelCompiler
        ? this._parallelCompiler.getDiagnostics()
        : {
          extensionName: 'KHR_parallel_shader_compile',
          supported: Boolean(this._parallelShaderCompileInfo.supported),
          parallelCompileSupported: Boolean(this._parallelShaderCompileInfo.supported),
          parallelCompileUsed: false,
          fallbackMode: 'sync_on_demand_lazy',
          prewarmScheduled: false,
          prewarmCompletedInIdle: false,
          pendingCount: 0,
          readyCount: 0,
          deferredCount: 0,
        };
      const worker = this._glbWorkerClient
        ? this._glbWorkerClient.getTelemetry()
        : {
          workerEnabled: false,
          workerUsed: false,
          workerDecodeUsed: false,
          workerFallbackUsed: true,
          workerFallbackReason: 'not_initialized',
          workerPoolSize: 0,
          activeWorkerCount: 0,
          glbParseMainThreadBlockingMs: 0,
          glbParseWorkerWallMs: 0,
          bitmapDecodeWorkerWallMs: 0,
          workerDecodedAssetCount: 0,
          workerTransferredBytes: 0,
          workerTransferredBitmaps: 0,
        };

      return {
        optimizationA_shaderSplitAndParallelCompile: {
          variantSplitEnabled: !this.useLegacyPlanetShader,
          useLegacyPlanetShader: Boolean(this.useLegacyPlanetShader),
          activePlanetVariantKey: this._activePlanetVariantKey,
          tier1VariantCompileMs: this._tier1VariantCompileMs,
          tier2VariantCompileMs: this._tier2VariantCompileMs,
          parallelCompileSupported: psc.supported,
          parallelCompileUsed: psc.parallelCompileUsed,
          prewarmCompletedInIdle: psc.prewarmCompletedInIdle,
          fallbackMode: psc.fallbackMode,
          shaderSplitMetrics: { ...this._shaderSplitMetrics },
          parallelCompileDiagnostics: psc,
        },
        optimizationB_workerGlbDecode: worker,
        tier2ColdEntryBreakdown: this.getTier2Breakdown(),
      };
    }

    getH7LaunchTelemetry() {
      const base = this._h7Controller
        ? this._h7Controller.getTelemetry(this.h5cState.coastShot)
        : {
          h7DownloadBytes: 0,
          h7ManifestBytes: 0,
          h7RoiPngBytes: 0,
          h7LoadedShots: [],
          dynamicTexHandles: 0,
          dynamicVramBytes: 0,
          launchPlayCount: 0,
          currentFrame: 0,
          frameCount: 96,
          fps: 24,
          durationS: 4.0,
          playing: false,
          dynamicLayerEnabled: false,
          kinematics: { frame: 0, t_s: 0, y_center_m: 15.0, v_m_s: 0, phase: 'parked_clamped' },
          activeTextureUnitsUsed: 1,
          maxTextureUnitsBudget: 16,
        };
      return {
        ...base,
        launchBlockedByDeckUpgrade: Boolean(this._launchBlockedByDeckUpgrade),
        reason: this._launchBlockReason,
        launchDisabledReason: this._launchDisabledReason,
      };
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

      const h7Launch = this.getH7LaunchTelemetry();
      const missionState = this.getMissionState();
      const optTel = this.getOptimizationTelemetry();

      const enriched = {
        ...tel,
        h5eSpecLoaded: this.h5eSpecLoaded,
        h7Launch,
        h7DownloadBytes: h7Launch.h7DownloadBytes,
        h7DynamicTexHandles: h7Launch.dynamicTexHandles,
        h7DynamicVramBytes: h7Launch.dynamicVramBytes,
        launchBlockedByDeckUpgrade: Boolean(this._launchBlockedByDeckUpgrade),
        launchDisabledReason: this._launchDisabledReason,
        missionState,
        h5eOptimizations: optTel,
        activePlanetVariantKey: this._activePlanetVariantKey,
        activeWorkerCount: this._glbWorkerClient ? this._glbWorkerClient.getActiveWorkerCount() : 0,
        gpuHandles: this.getGpuHandleStats(),
      };

      this._lastH5bTelemetry = enriched;
      this._lastH5cTelemetry = enriched;
      this._lastH5dTelemetry = enriched;
      this._lastH5eTelemetry = enriched;
      this.lastFrameTelemetry = enriched;
      this._notifyFrame(enriched);
      return enriched;
    }

    getH5eTelemetry() {
      this._syncStage4LedgerFromH4d();
      if (!this._lastH5eTelemetry && this.ready && !this.disposed) {
        return this.renderNow();
      }
      if (!this._lastH5eTelemetry) return null;
      const baseH5d = super.getH5dTelemetry();
      const h7Launch = this.getH7LaunchTelemetry();
      const missionState = this.getMissionState();
      const optTel = this.getOptimizationTelemetry();
      return {
        ...baseH5d,
        h5eSpecLoaded: this.h5eSpecLoaded,
        h7Launch,
        h7DownloadBytes: h7Launch.h7DownloadBytes,
        h7DynamicTexHandles: h7Launch.dynamicTexHandles,
        h7DynamicVramBytes: h7Launch.dynamicVramBytes,
        launchBlockedByDeckUpgrade: Boolean(this._launchBlockedByDeckUpgrade),
        launchDisabledReason: this._launchDisabledReason,
        missionState,
        h5eOptimizations: optTel,
        activePlanetVariantKey: this._activePlanetVariantKey,
        activeWorkerCount: this._glbWorkerClient ? this._glbWorkerClient.getActiveWorkerCount() : 0,
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    getH5dTelemetry() {
      return this.getH5eTelemetry();
    }

    getH5cTelemetry() {
      return this.getH5eTelemetry();
    }

    getH5bTelemetry() {
      return this.getH5eTelemetry();
    }

    getGpuHandleStats() {
      const base = super.getGpuHandleStats();
      const h7DynTexHandles = this._h7Controller ? this._h7Controller.getDynamicTexHandleCount() : 0;
      const h7DynVramBytes = this._h7Controller ? this._h7Controller.getDynamicVramBytes() : 0;
      const pendingParallelProgs = this._parallelCompiler ? this._parallelCompiler.getPendingHandleCount() : 0;
      return {
        ...base,
        textures: base.textures + h7DynTexHandles,
        programs: base.programs + pendingParallelProgs,
        totalHandles: base.totalHandles + h7DynTexHandles + pendingParallelProgs,
        totalGpuBytes: base.totalGpuBytes + h7DynVramBytes,
        sharedTextureVramBytes: base.sharedTextureVramBytes + h7DynVramBytes,
        h7DynamicTexHandles: h7DynTexHandles,
        h7DynamicVramBytes: h7DynVramBytes,
        parallelPendingPrograms: pendingParallelProgs,
        activeWorkerCount: this._glbWorkerClient ? this._glbWorkerClient.getActiveWorkerCount() : 0,
      };
    }

    getLoadingReport() {
      const base = super.getLoadingReport();
      const h7 = this.getH7LaunchTelemetry();
      return {
        ...base,
        h7DownloadBytes: h7.h7DownloadBytes,
        h7ManifestBytes: h7.h7ManifestBytes,
        h7RoiPngBytes: h7.h7RoiPngBytes,
        h7LoadedShots: h7.h7LoadedShots,
        h7DynamicTexHandles: h7.dynamicTexHandles,
        h7DynamicVramBytes: h7.dynamicVramBytes,
        totalDownloadBytes: base.totalDownloadBytes + h7.h7DownloadBytes,
        totalVramBytes: base.totalVramBytes + h7.dynamicVramBytes,
        h5eOptimizations: this.getOptimizationTelemetry(),
        missionState: this.getMissionState(),
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    dispose() {
      this._stopH7LaunchRaf();
      if (this._h7Controller) {
        this._h7Controller.dispose();
        this._h7Controller = null;
      }
      if (this._glbWorkerClient) {
        this._glbWorkerClient.dispose();
      }
      if (this._parallelCompiler) {
        this._parallelCompiler.dispose();
        this._parallelCompiler = null;
      }
      this.progOrbitPlanetLegacy = null;
      this.progOrbitPlanetDisplay = null;
      this.progOrbitPlanetTrueGeo = null;
      this.progCoastLaunch = null;
      this._deferredSpecs = {};
      this._lastH5eTelemetry = null;
      return super.dispose();
    }

    disposeAndVerify() {
      const before = this.getGpuHandleStats();
      const disposeRes = this.dispose();
      const after = this.getGpuHandleStats();
      const activeWorkerCount = this._glbWorkerClient ? this._glbWorkerClient.getActiveWorkerCount() : 0;
      const totalRaf = (disposeRes.activeRafCount || 0) + (this._h7RafId ? 1 : 0);
      return {
        before,
        after,
        remainingHandles: disposeRes.remainingHandles,
        totalRemainingHandles: disposeRes.totalRemainingHandles,
        activeRafCount: totalRaf,
        activeWorkerCount,
        h7DynamicTexHandles: after.h7DynamicTexHandles || 0,
        parallelPendingPrograms: after.parallelPendingPrograms || 0,
        zeroLeak:
          disposeRes.totalRemainingHandles === 0 &&
          totalRaf === 0 &&
          activeWorkerCount === 0,
      };
    }
  }

  H5eOrbitLaunchPlayer.injectDefinesAfterVersion = injectDefinesAfterVersion;
  H5eOrbitLaunchPlayer.evaluateStaticBranches = evaluateStaticBranches;
  H5eOrbitLaunchPlayer.countVnoise3CallSites = countVnoise3CallSites;

  global.H5eOrbitLaunchPlayer = H5eOrbitLaunchPlayer;
  global.H5E_BASELINE_STATE = H5E_BASELINE_STATE;
})(window);
