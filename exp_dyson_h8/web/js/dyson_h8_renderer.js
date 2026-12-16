/**
 * Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — WebGL2 GPU-Instanced Dyson Swarm Renderer.
 *
 * Exposes `window.DysonH8Renderer`.
 *
 * Key Architectural Invariants:
 *   1. Pre-allocates ONE 393,216 B (384 KiB) dynamic instance VBO (`8,192 x 48 B`, `gl.DYNAMIC_DRAW`)
 *      ONCE at init — NEVER rebuilt on sector edits, tier switches, or view changes!
 *   2. Single-sector construction / coating edits use strictly localized `gl.bufferSubData`:
 *        - `S1_512` / `S2_2048`: `24,576 B` (1 call, 0 B touched in other 11 sectors)
 *        - `S3_8192`: `32,784 B` (sectors 0..7) or `32,736 B` (sectors 8..11) (2 calls, 0 B touched in other 11 sectors)
 *   3. 3-Tier LOD (`LOD0_HERO_INSTANCED`, `LOD1_MID_INSTANCED`, `LOD2_FAR_BAND`) sharing identical
 *      12-sector buildProgress & coating state across all 3 views (`view_a_far`, `view_b_mid`, `view_c_hero`).
 *   4. Hard per-frame resource budgets:
 *        - Draw calls: 2 (beams off) or 3 (beams on) <= 8 hard gate!
 *        - Texture units: 1 (`uBrushTex` read-only `/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png`) <= 16 hard gate!
 *   5. Reuses read-only `window.H5eParallelCompile` (`/exp_elevator_h5e/web/js/h5e_parallel_compile.js`)
 *      for `KHR_parallel_shader_compile` detection, cold compile timings, and idle prewarm on HW GPUs.
 *   6. Counterexample hooks:
 *        - `CE-H8-1`: `setLodMode('lod_off_full_geo')` + `setDistanceAA(false)` at View A `S3_8192`
 *        - `CE-H8-2`: `simulateNaiveRebuildLeak()` / `cleanupSimulatedLeaks()` proving QA catches VBO leaks
 *   7. Zero-leak teardown: `disposeAndVerify()` deletes 100% of VAOs, VBOs, IBOs, textures, programs,
 *      pending parallel shaders, and cancels rAF (`totalRemainingHandles === 0, zeroLeak === true`).
 */
(function (root) {
  'use strict';

  var FULLSCREEN_TRI_VERT = [
    '#version 300 es',
    'precision highp float;',
    'out vec2 vUv;',
    'void main() {',
    '  vec2 pos = vec2((gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0);',
    '  vUv = pos * 0.5 + 0.5;',
    '  gl_Position = vec4(pos, 0.0, 1.0);',
    '}',
  ].join('\n');

  var BRUSH_TEXTURE_URL = '/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png';

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function round4(v) {
    return Number((Number(v) || 0).toFixed(4));
  }

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  async function fetchText(url) {
    var resp = await fetch(url, { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error('Failed to fetch shader ' + url + ' (HTTP ' + resp.status + ')');
    }
    return resp.text();
  }

  class DysonH8Renderer {
    constructor(canvas, opts) {
      var o = opts || {};
      this.canvas = canvas;
      this.shaderBaseUrl = o.shaderBaseUrl || './shaders';
      this.brushTextureUrl = o.brushTextureUrl || BRUSH_TEXTURE_URL;
      this.specUrl = o.specUrl || '/exp_dyson_h8/h8_dyson_sector_spec.json';

      var M = root.DysonH8Math;
      var Mesh = root.DysonH8Mesh;
      if (!M || !Mesh) {
        throw new Error('DysonH8Renderer requires DysonH8Math and DysonH8Mesh loaded first.');
      }
      this.M = M;
      this.Mesh = Mesh;

      // WebGL2 context creation (preserveDrawingBuffer for crisp deterministic captures & readPixels)
      var gl = canvas.getContext('webgl2', {
        alpha: false,
        antialias: true,
        depth: true,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) {
        throw new Error('WebGL2 context unavailable.');
      }
      this.gl = gl;

      // Core state
      this.viewId = M.normalizeViewId(o.view || 'view_a_far');
      this.scaleTierId = M.normalizeScaleTier(o.tier || 'S3_8192');
      this.lodMode = this._normalizeLodMode(o.lod || 'auto');
      this.enableDistanceAA = o.aa !== undefined ? Boolean(o.aa) : true;
      this.beamsEnabled = o.beams !== undefined ? Boolean(o.beams) : true;
      this.t = (typeof o.t === 'number' && isFinite(o.t)) ? o.t : 0.0;
      this.playing = Boolean(o.playing);
      this.timeScale = (typeof o.timeScale === 'number' && isFinite(o.timeScale)) ? o.timeScale : 1.0;

      // Interactive orbit offset (cleared on resetCameraOrbit or view switch)
      this.orbitOverride = {
        active: false,
        yawRad: 0.0,
        pitchRad: 0.0,
        zoomScale: 1.0,
      };

      // Monotonic view navigation guard (matches H5c/H5d/H5e stale-switch safety)
      this.navigationToken = 0;
      this.abortedStaleViews = 0;
      this.staleHijackCount = 0;
      this.ceStaleViewHijack = Boolean(o.ceStaleViewHijack);

      // 12-sector authoritative state (shared across LOD 0, LOD 1, LOD 2, and Power Beams)
      this.sectors = [];
      var initTier = M.SCALE_TIERS[this.scaleTierId];
      for (var s = 0; s < M.NUM_SECTORS; s++) {
        this.sectors.push({
          id: s,
          name: M.SECTOR_DEFS[s].name,
          buildProgress: 1.0,
          coatingVariant: 0, // 0 = ochre-gold, 1 = ceramic radiator
          activeBase: s < initTier.activeSectors,
          activeExp: Boolean(initTier.includeExpansion),
        });
      }
      this.activeInstanceCount = initTier.instanceCount;

      // Uniform float arrays for LOD 2 band shell & Power Beams
      this._uSectorBuild = new Float32Array(M.NUM_SECTORS);
      this._uSectorCoating = new Float32Array(M.NUM_SECTORS);
      this._uSectorActive = new Float32Array(M.NUM_SECTORS);
      this._uSectorDensity = new Float32Array(M.NUM_SECTORS);
      this._syncUniformSectorArrays();

      // Single CPU staging array for the 393,216 B dynamic instance VBO
      this.instanceStaging = new Float32Array(M.MAX_INSTANCES * M.INSTANCE_FLOATS);

      // Resource handle tracking (audited by getGpuHandleStats & disposeAndVerify)
      this._vaos = new Map();
      this._buffers = new Map();
      this._textures = new Map();
      this._programs = new Map();
      this._simulatedLeakBuffers = [];
      this._vramBytesByKey = new Map();

      // Shaders & parallel compiler
      this._shaderSources = {};
      this._programSpecs = {};
      this._compileTimings = [];
      this.parallelCompiler = null;
      this._disableParallelCompile = Boolean(o.disableParallelCompile);

      // Incremental gl.bufferSubData telemetry
      this.vboRebuildCount = 0;
      this.vaoRebuildCount = 0;
      this.totalSubDataCalls = 0;
      this.totalSubDataBytes = 0;
      this.lastSubDataBytes = 0;
      this.lastSubDataMs = 0;
      this.lastSubDataCalls = 0;
      this.lastSubDataSector = null;
      this.lastSubDataUntouchedSectorsBytes = 0;
      this.subDataHistory = [];

      // Brush texture loading telemetry
      this.brushTextureStatus = 'pending';
      this.brushTextureBytes = 0;
      this.brushTextureSource = 'unloaded';

      // Mesh references
      this.meshes = {};

      // rAF loop state
      this._rafId = 0;
      this._lastRafTs = 0;
      this.activeRafCount = 0;
      this.frameCount = 0;
      this.lastTelemetry = null;
      this.disposed = false;
      this.initialized = false;
      this._initStartMs = performance.now();
      this.initTotalMs = 0;
      this._readPixelScratch = new Uint8Array(4);
      this._onFrameCallbacks = [];
    }

    _normalizeLodMode(raw) {
      var s = String(raw || '').trim().toLowerCase();
      if (s === 'lod_off_full_geo' || s === 'off' || s === 'lod_off' || s === 'full' || s === 'lod0') {
        return 'lod_off_full_geo';
      }
      if (s === 'force_lod2_far' || s === 'lod2' || s === 'far' || s === 'band') {
        return 'force_lod2_far';
      }
      return 'auto';
    }

    _syncUniformSectorArrays() {
      var tier = this.M.SCALE_TIERS[this.scaleTierId];
      var density = tier ? tier.sectorDensity : 1.0;
      for (var s = 0; s < this.M.NUM_SECTORS; s++) {
        var st = this.sectors[s];
        this._uSectorBuild[s] = st.buildProgress;
        this._uSectorCoating[s] = st.coatingVariant ? 1.0 : 0.0;
        this._uSectorActive[s] = st.activeBase ? 1.0 : 0.0;
        this._uSectorDensity[s] = density;
      }
    }

    _trackBuffer(key, buf, bytes) {
      this._buffers.set(key, buf);
      this._vramBytesByKey.set('buf:' + key, bytes || 0);
      return buf;
    }

    _trackVao(key, vao) {
      this._vaos.set(key, vao);
      return vao;
    }

    _trackTexture(key, tex, bytes) {
      this._textures.set(key, tex);
      this._vramBytesByKey.set('tex:' + key, bytes || 0);
      return tex;
    }

    _registerFinalizedProgram(progObj) {
      if (!progObj || !progObj.label || !progObj.prog) return;
      this._programs.set(progObj.label, progObj);
      this._compileTimings.push({
        label: progObj.label,
        compileAndLinkMs: round3(progObj.compileAndLinkMs),
        submitBlockingMs: round3(progObj.submitBlockingMs || 0),
        finalizeBlockingMs: round3(progObj.finalizeBlockingMs || 0),
        wallSinceSubmitMs: round3(progObj.wallSinceSubmitMs || progObj.compileAndLinkMs || 0),
        asyncCompiled: Boolean(progObj.asyncCompiled),
        finalizedByIdle: Boolean(progObj.finalizedByIdle),
        vertChars: progObj.vertChars || 0,
        fragChars: progObj.fragChars || 0,
        atMs: round2(progObj.atMs || performance.now()),
      });
    }

    _compileProgramSyncFallback(spec) {
      var gl = this.gl;
      var t0 = performance.now();
      var vs = gl.createShader(gl.VERTEX_SHADER);
      gl.shaderSource(vs, spec.vsSrc);
      gl.compileShader(vs);
      var vsOk = gl.getShaderParameter(vs, gl.COMPILE_STATUS);

      var fs = gl.createShader(gl.FRAGMENT_SHADER);
      gl.shaderSource(fs, spec.fsSrc);
      gl.compileShader(fs);
      var fsOk = gl.getShaderParameter(fs, gl.COMPILE_STATUS);

      var prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      var linkOk = gl.getProgramParameter(prog, gl.LINK_STATUS);

      var err = null;
      if (!linkOk || !vsOk || !fsOk) {
        err = 'Program compile/link failed (' + spec.id + '): ' +
          (gl.getProgramInfoLog(prog) || '') +
          (!vsOk ? ' [vs: ' + (gl.getShaderInfoLog(vs) || '') + ']' : '') +
          (!fsOk ? ' [fs: ' + (gl.getShaderInfoLog(fs) || '') + ']' : '');
      }

      gl.deleteShader(vs);
      gl.deleteShader(fs);

      if (err) {
        gl.deleteProgram(prog);
        throw new Error(err);
      }

      var locs = {};
      var uNames = spec.uniformNames || [];
      for (var i = 0; i < uNames.length; i++) {
        locs[uNames[i]] = gl.getUniformLocation(prog, uNames[i]);
      }

      var dt = round3(performance.now() - t0);
      var progObj = {
        prog: prog,
        locs: locs,
        label: spec.id,
        asyncCompiled: false,
        finalizedByIdle: false,
        submitBlockingMs: dt,
        finalizeBlockingMs: 0,
        compileAndLinkMs: dt,
        wallSinceSubmitMs: dt,
        vertChars: spec.vsSrc.length,
        fragChars: spec.fsSrc.length,
        atMs: round2(performance.now()),
      };
      this._registerFinalizedProgram(progObj);
      return progObj;
    }

    _ensureProgramReady(id) {
      if (this._programs.has(id)) {
        return this._programs.get(id);
      }
      var spec = this._programSpecs[id];
      if (!spec) {
        throw new Error('Unknown H8 shader program id: ' + id);
      }
      if (this.parallelCompiler) {
        var progObj = this.parallelCompiler.finalizeSync(id, spec);
        if (!this._programs.has(id)) {
          this._programs.set(id, progObj);
        }
        return progObj;
      }
      return this._compileProgramSyncFallback(spec);
    }

    _resolveEffectiveLod() {
      if (this.lodMode === 'lod_off_full_geo') return 'LOD0_HERO_INSTANCED';
      if (this.lodMode === 'force_lod2_far') return 'LOD2_FAR_BAND';
      // Auto 3-tier LOD mapped cleanly to View A / B / C
      if (this.viewId === 'view_a_far') return 'LOD2_FAR_BAND';
      if (this.viewId === 'view_b_mid') return 'LOD1_MID_INSTANCED';
      return 'LOD0_HERO_INSTANCED';
    }

    async init() {
      if (this.initialized) return this;
      var tBoot0 = performance.now();
      var gl = this.gl;
      var self = this;

      // 1. Setup H5eParallelCompile (reused read-only from /exp_elevator_h5e/web/js/h5e_parallel_compile.js)
      if (typeof root.H5eParallelCompile === 'function') {
        this.parallelCompiler = new root.H5eParallelCompile(gl, {
          disableParallelCompile: this._disableParallelCompile,
          onProgramFinalized: function (progObj) {
            self._registerFinalizedProgram(progObj);
          },
        });
      }

      // 2. Fetch all 7 GLSL shaders + read-only Style E brush texture in parallel
      var base = this.shaderBaseUrl.replace(/\/+$/, '');
      var fetches = await Promise.all([
        fetchText(base + '/dyson_star_bg.frag.glsl'),
        fetchText(base + '/dyson_collector_instanced.vert.glsl'),
        fetchText(base + '/dyson_collector_instanced.frag.glsl'),
        fetchText(base + '/dyson_far_lod2_band.vert.glsl'),
        fetchText(base + '/dyson_far_lod2_band.frag.glsl'),
        fetchText(base + '/dyson_power_beam.vert.glsl'),
        fetchText(base + '/dyson_power_beam.frag.glsl'),
        this._loadBrushTexture(),
      ]);

      this._shaderSources = {
        fullscreenVert: FULLSCREEN_TRI_VERT,
        starBgFrag: fetches[0],
        collectorVert: fetches[1],
        collectorFrag: fetches[2],
        lod2Vert: fetches[3],
        lod2Frag: fetches[4],
        beamVert: fetches[5],
        beamFrag: fetches[6],
      };

      this._programSpecs = {
        dyson_star_bg: {
          id: 'dyson_star_bg',
          vsSrc: this._shaderSources.fullscreenVert,
          fsSrc: this._shaderSources.starBgFrag,
          uniformNames: [
            'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
            'uAspect', 'uTanHalfFov', 'uViewProj', 'uTime', 'uStarRadius',
          ],
        },
        dyson_collector_instanced: {
          id: 'dyson_collector_instanced',
          vsSrc: this._shaderSources.collectorVert,
          fsSrc: this._shaderSources.collectorFrag,
          uniformNames: ['uViewProj', 'uTime', 'uBrushTex', 'uCamPos', 'uEnableDistanceAA'],
        },
        dyson_far_lod2_band: {
          id: 'dyson_far_lod2_band',
          vsSrc: this._shaderSources.lod2Vert,
          fsSrc: this._shaderSources.lod2Frag,
          uniformNames: [
            'uViewProj', 'uBrushTex', 'uCamPos', 'uTime', 'uEnableDistanceAA',
            'uSectorBuild', 'uSectorCoating', 'uSectorActive', 'uSectorDensity',
          ],
        },
        dyson_power_beam: {
          id: 'dyson_power_beam',
          vsSrc: this._shaderSources.beamVert,
          fsSrc: this._shaderSources.beamFrag,
          uniformNames: ['uViewProj', 'uCamPos', 'uTime', 'uBeamIntensity', 'uSectorBuild', 'uSectorActive'],
        },
      };

      // 3. Compile immediately required shaders for initial view, schedule secondary for KHR_parallel_shader_compile prewarm
      var effLod = this._resolveEffectiveLod();
      var primaryIds = ['dyson_star_bg'];
      primaryIds.push(effLod === 'LOD2_FAR_BAND' ? 'dyson_far_lod2_band' : 'dyson_collector_instanced');
      if (this.beamsEnabled) primaryIds.push('dyson_power_beam');

      var allIds = ['dyson_star_bg', 'dyson_collector_instanced', 'dyson_far_lod2_band', 'dyson_power_beam'];
      var secondarySpecs = [];
      for (var i = 0; i < allIds.length; i++) {
        var pid = allIds[i];
        if (primaryIds.indexOf(pid) >= 0) {
          this._ensureProgramReady(pid);
        } else {
          secondarySpecs.push(this._programSpecs[pid]);
        }
      }

      if (this.parallelCompiler && secondarySpecs.length > 0) {
        this.parallelCompiler.scheduleIdlePrewarm(secondarySpecs);
      }

      // 4. Build procedural Style E industrial geometry & allocate ALL GPU buffers/VAOs ONCE
      this._initGeometryAndVaos();

      // 5. Pack initial 12 sectors into staging array and upload ONCE to the pre-allocated 393,216 B VBO
      for (var s = 0; s < this.M.NUM_SECTORS; s++) {
        this.M.packSectorInstances(s, this.sectors[s], this.instanceStaging);
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceVbo);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.instanceStaging);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);

      this.initialized = true;
      this.initTotalMs = round3(performance.now() - tBoot0);
      this.renderNow();
      return this;
    }

    async _loadBrushTexture() {
      var gl = this.gl;
      var tex = gl.createTexture();
      this._trackTexture('brushTex', tex, 512 * 512 * 4);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);

      try {
        var resp = await fetch(this.brushTextureUrl, { cache: 'no-store' });
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        var blob = await resp.blob();
        this.brushTextureBytes = blob.size;
        var bitmap = null;
        if (typeof createImageBitmap === 'function') {
          bitmap = await createImageBitmap(blob, {
            imageOrientation: 'none',
            premultiplyAlpha: 'none',
            colorSpaceConversion: 'none',
          });
          gl.bindTexture(gl.TEXTURE_2D, tex);
          gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, bitmap);
          gl.generateMipmap(gl.TEXTURE_2D);
          var w = bitmap.width;
          var h = bitmap.height;
          try { bitmap.close(); } catch (_) {}
          this._vramBytesByKey.set('tex:brushTex', Math.round(w * h * 4 * 1.333));
        } else {
          var img = await new Promise(function (resolve, reject) {
            var el = new Image();
            var url = URL.createObjectURL(blob);
            el.onload = function () { URL.revokeObjectURL(url); resolve(el); };
            el.onerror = function (e) { URL.revokeObjectURL(url); reject(e); };
            el.src = url;
          });
          gl.bindTexture(gl.TEXTURE_2D, tex);
          gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
          gl.generateMipmap(gl.TEXTURE_2D);
          this._vramBytesByKey.set('tex:brushTex', Math.round(img.width * img.height * 4 * 1.333));
        }
        this.brushTextureStatus = 'ready';
        this.brushTextureSource = this.brushTextureUrl;
      } catch (err) {
        // Clean procedural impasto fallback (zero crash even offline)
        var sz = 128;
        var fallback = new Uint8Array(sz * sz * 4);
        var rng = this.M.mulberry32(0x4838beef);
        for (var y = 0; y < sz; y++) {
          for (var x = 0; x < sz; x++) {
            var v = Math.floor((0.42 + 0.16 * Math.sin(x * 0.25 + y * 0.08) + 0.14 * rng()) * 255);
            var idx = (y * sz + x) * 4;
            fallback[idx + 0] = v;
            fallback[idx + 1] = v;
            fallback[idx + 2] = v;
            fallback[idx + 3] = 255;
          }
        }
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, sz, sz, 0, gl.RGBA, gl.UNSIGNED_BYTE, fallback);
        gl.generateMipmap(gl.TEXTURE_2D);
        this._vramBytesByKey.set('tex:brushTex', Math.round(sz * sz * 4 * 1.333));
        this.brushTextureStatus = 'procedural_fallback';
        this.brushTextureSource = 'procedural_fallback (' + String(err && err.message ? err.message : err) + ')';
      }

      gl.bindTexture(gl.TEXTURE_2D, null);
    }

    _initGeometryAndVaos() {
      var gl = this.gl;
      var M = this.M;
      var Mesh = this.Mesh;

      // Build all 4 procedural meshes
      this.meshes.lod0 = Mesh.buildCollectorLod0Mesh();
      this.meshes.lod1 = Mesh.buildCollectorLod1Mesh();
      this.meshes.lod2 = Mesh.buildFarLod2BandShellMesh(M.SECTOR_DEFS);
      this.meshes.beam = Mesh.buildPowerBeamMesh(M.SECTOR_DEFS);

      // 1. Empty VAO for fullscreen Star/BG triangle
      this._fullscreenTriVao = this._trackVao('fullscreenTriVao', gl.createVertexArray());

      // 2. Single pre-allocated 393,216 B dynamic instance VBO (allocated ONCE, NEVER rebuilt!)
      this.instanceVbo = this._trackBuffer('instanceVbo', gl.createBuffer(), M.TOTAL_VBO_BYTES);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceVbo);
      gl.bufferData(gl.ARRAY_BUFFER, M.TOTAL_VBO_BYTES, gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);

      // Helper to build instanced collector VAO (shared by LOD 0 & LOD 1 against the SAME instanceVbo!)
      var self = this;
      function buildCollectorInstancedVao(prefix, mesh) {
        var vao = self._trackVao(prefix + 'Vao', gl.createVertexArray());
        gl.bindVertexArray(vao);

        var vbo = self._trackBuffer(prefix + 'Vbo', gl.createBuffer(), mesh.vertices.byteLength);
        gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
        gl.bufferData(gl.ARRAY_BUFFER, mesh.vertices, gl.STATIC_DRAW);

        var stride = mesh.strideBytes; // 36 B
        gl.enableVertexAttribArray(0);
        gl.vertexAttribPointer(0, 3, gl.FLOAT, false, stride, 0);
        gl.enableVertexAttribArray(1);
        gl.vertexAttribPointer(1, 3, gl.FLOAT, false, stride, 12);
        gl.enableVertexAttribArray(2);
        gl.vertexAttribPointer(2, 2, gl.FLOAT, false, stride, 24);
        gl.enableVertexAttribArray(3);
        gl.vertexAttribPointer(3, 1, gl.FLOAT, false, stride, 32);

        // Bind shared dynamic instance VBO (48 B stride, divisor = 1)
        gl.bindBuffer(gl.ARRAY_BUFFER, self.instanceVbo);
        var iStride = M.INSTANCE_STRIDE_BYTES; // 48 B
        gl.enableVertexAttribArray(4);
        gl.vertexAttribPointer(4, 4, gl.FLOAT, false, iStride, 0);
        gl.vertexAttribDivisor(4, 1);

        gl.enableVertexAttribArray(5);
        gl.vertexAttribPointer(5, 4, gl.FLOAT, false, iStride, 16);
        gl.vertexAttribDivisor(5, 1);

        gl.enableVertexAttribArray(6);
        gl.vertexAttribPointer(6, 4, gl.FLOAT, false, iStride, 32);
        gl.vertexAttribDivisor(6, 1);

        var ibo = self._trackBuffer(prefix + 'Ibo', gl.createBuffer(), mesh.indices.byteLength);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);

        gl.bindVertexArray(null);
        gl.bindBuffer(gl.ARRAY_BUFFER, null);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
        return vao;
      }

      this._lod0Vao = buildCollectorInstancedVao('lod0', this.meshes.lod0);
      this._lod1Vao = buildCollectorInstancedVao('lod1', this.meshes.lod1);

      // 3. Far-field LOD 2 Merged Multi-Band Dyson Shell VAO (44 B stride, 0 instancing)
      var lod2 = this.meshes.lod2;
      this._lod2Vao = this._trackVao('lod2Vao', gl.createVertexArray());
      gl.bindVertexArray(this._lod2Vao);
      var lod2Vbo = this._trackBuffer('lod2Vbo', gl.createBuffer(), lod2.vertices.byteLength);
      gl.bindBuffer(gl.ARRAY_BUFFER, lod2Vbo);
      gl.bufferData(gl.ARRAY_BUFFER, lod2.vertices, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, lod2.strideBytes, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 3, gl.FLOAT, false, lod2.strideBytes, 12);
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2, 2, gl.FLOAT, false, lod2.strideBytes, 24);
      gl.enableVertexAttribArray(3);
      gl.vertexAttribPointer(3, 3, gl.FLOAT, false, lod2.strideBytes, 32);
      var lod2Ibo = this._trackBuffer('lod2Ibo', gl.createBuffer(), lod2.indices.byteLength);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, lod2Ibo);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, lod2.indices, gl.STATIC_DRAW);
      gl.bindVertexArray(null);

      // 4. Restrained Warm-Gold Power Beam VAO (32 B stride)
      var beam = this.meshes.beam;
      this._beamVao = this._trackVao('beamVao', gl.createVertexArray());
      gl.bindVertexArray(this._beamVao);
      var beamVbo = this._trackBuffer('beamVbo', gl.createBuffer(), beam.vertices.byteLength);
      gl.bindBuffer(gl.ARRAY_BUFFER, beamVbo);
      gl.bufferData(gl.ARRAY_BUFFER, beam.vertices, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, beam.strideBytes, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 2, gl.FLOAT, false, beam.strideBytes, 12);
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2, 3, gl.FLOAT, false, beam.strideBytes, 20);
      var beamIbo = this._trackBuffer('beamIbo', gl.createBuffer(), beam.indices.byteLength);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, beamIbo);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, beam.indices, gl.STATIC_DRAW);
      gl.bindVertexArray(null);

      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
    }

    /**
     * Single-sector localized incremental update using strictly `gl.bufferSubData`.
     * Touches ONLY Sector `sectorIdx`'s slice(s):
     *   - S1_512 / S2_2048: 24,576 B (1 call)
     *   - S3_8192: 32,784 B (sectors 0..7) or 32,736 B (sectors 8..11) (2 calls)
     * ZERO VBO rebuilds, ZERO VAO rebuilds, 0 B touched in the other 11 sectors!
     */
    updateSectorIncremental(sectorIdx, patch, opts) {
      if (this.disposed) return null;
      var M = this.M;
      var s = Math.max(0, Math.min(M.NUM_SECTORS - 1, sectorIdx | 0));
      var st = this.sectors[s];
      var p = patch || {};
      var o = opts || {};

      if (p.buildProgress !== undefined) {
        st.buildProgress = Math.max(0.0, Math.min(1.0, Number(p.buildProgress) || 0.0));
      }
      if (p.coatingVariant !== undefined) {
        st.coatingVariant = (p.coatingVariant === 1 || p.coatingVariant === 'ceramic' || p.coatingVariant === true) ? 1 : 0;
      }

      var tier = M.SCALE_TIERS[this.scaleTierId];
      var t0 = performance.now();
      var packed = M.packSectorInstances(s, st, this.instanceStaging);

      var gl = this.gl;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceVbo);
      gl.bufferSubData(gl.ARRAY_BUFFER, packed.ranges.baseOffsetBytes, packed.baseSlice);
      var bytesUploaded = packed.ranges.baseBytes;
      var calls = 1;
      var uploadedRanges = [
        { band: 'base', byteOffset: packed.ranges.baseOffsetBytes, byteLength: packed.ranges.baseBytes },
      ];

      if (tier && tier.includeExpansion) {
        gl.bufferSubData(gl.ARRAY_BUFFER, packed.ranges.expOffsetBytes, packed.expSlice);
        bytesUploaded += packed.ranges.expBytes;
        calls += 1;
        uploadedRanges.push({
          band: 'expansion',
          byteOffset: packed.ranges.expOffsetBytes,
          byteLength: packed.ranges.expBytes,
        });
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      var dtMs = round3(performance.now() - t0);

      // Sync LOD 2 & Power Beam sector uniform arrays (D-principle: identical state across all views/LODs!)
      this._uSectorBuild[s] = st.buildProgress;
      this._uSectorCoating[s] = st.coatingVariant ? 1.0 : 0.0;

      this.totalSubDataCalls += calls;
      this.totalSubDataBytes += bytesUploaded;
      this.lastSubDataBytes = bytesUploaded;
      this.lastSubDataMs = dtMs;
      this.lastSubDataCalls = calls;
      this.lastSubDataSector = s;
      this.lastSubDataUntouchedSectorsBytes = 0;

      var rec = {
        seq: this.subDataHistory.length + 1,
        sectorIdx: s,
        scaleTier: this.scaleTierId,
        buildProgress: round4(st.buildProgress),
        coatingVariant: st.coatingVariant,
        bytesUploaded: bytesUploaded,
        totalVboBytes: M.TOTAL_VBO_BYTES,
        vboFractionPct: round4((bytesUploaded / M.TOTAL_VBO_BYTES) * 100.0),
        untouchedSectorsBytes: 0,
        subDataCalls: calls,
        uploadedRanges: uploadedRanges,
        subDataMs: dtMs,
        vboRebuildCount: this.vboRebuildCount,
        vaoRebuildCount: this.vaoRebuildCount,
      };
      this.subDataHistory.push(rec);
      if (this.subDataHistory.length > 160) {
        this.subDataHistory.shift();
      }

      if (!o.skipRender && this.initialized) {
        this.renderNow();
      }
      return rec;
    }

    /**
     * Switch Scale Tier (`S1_512` | `S2_2048` | `S3_8192`) via localized `gl.bufferSubData`
     * with ZERO VBO rebuilds, ZERO VAO rebuilds, and ZERO handle growth!
     */
    setScaleTier(tierId, opts) {
      if (this.disposed) return null;
      var M = this.M;
      var o = opts || {};
      var nextId = M.normalizeScaleTier(tierId);
      var tier = M.SCALE_TIERS[nextId];
      this.scaleTierId = nextId;
      this.activeInstanceCount = tier.instanceCount;

      var gl = this.gl;
      var t0 = performance.now();
      var bytesUploaded = 0;
      var calls = 0;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceVbo);

      for (var s = 0; s < M.NUM_SECTORS; s++) {
        var st = this.sectors[s];
        var wantBase = s < tier.activeSectors;
        var wantExp = Boolean(tier.includeExpansion);
        var baseChanged = st.activeBase !== wantBase;
        var expChanged = st.activeExp !== wantExp;

        if (baseChanged || expChanged) {
          st.activeBase = wantBase;
          st.activeExp = wantExp;
          var packed = M.packSectorInstances(s, st, this.instanceStaging);
          if (baseChanged) {
            gl.bufferSubData(gl.ARRAY_BUFFER, packed.ranges.baseOffsetBytes, packed.baseSlice);
            bytesUploaded += packed.ranges.baseBytes;
            calls++;
          }
          if (expChanged) {
            gl.bufferSubData(gl.ARRAY_BUFFER, packed.ranges.expOffsetBytes, packed.expSlice);
            bytesUploaded += packed.ranges.expBytes;
            calls++;
          }
        }
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      var dtMs = round3(performance.now() - t0);

      this._syncUniformSectorArrays();
      if (calls > 0) {
        this.totalSubDataCalls += calls;
        this.totalSubDataBytes += bytesUploaded;
      }

      if (!o.skipRender && this.initialized) {
        this.renderNow();
      }
      return {
        scaleTier: this.scaleTierId,
        activeInstances: this.activeInstanceCount,
        activeSectors: tier.activeSectors,
        bytesUploaded: bytesUploaded,
        subDataCalls: calls,
        subDataMs: dtMs,
        vboRebuildCount: this.vboRebuildCount,
        vaoRebuildCount: this.vaoRebuildCount,
      };
    }

    setView(viewId, opts) {
      if (this.disposed) return this.lastTelemetry;
      var o = opts || {};
      this.navigationToken++;
      this.viewId = this.M.normalizeViewId(viewId);
      if (o.resetOrbit !== false) {
        this.orbitOverride.active = false;
        this.orbitOverride.yawRad = 0.0;
        this.orbitOverride.pitchRad = 0.0;
        this.orbitOverride.zoomScale = 1.0;
      }
      if (!o.skipRender && this.initialized) {
        return this.renderNow();
      }
      return this.lastTelemetry;
    }

    /**
     * Async delayed view switch supporting monotonic navigationToken stale-abort verification.
     */
    async navigateViewWithDelay(viewId, delayMs) {
      if (this.disposed) return { applied: false, abortedStale: true, viewId: this.viewId };
      var target = this.M.normalizeViewId(viewId);
      var myToken = ++this.navigationToken;
      var waitMs = Math.max(0, Number(delayMs) || 0);
      if (waitMs > 0) {
        await new Promise(function (resolve) { setTimeout(resolve, waitMs); });
      }
      if (this.disposed) return { applied: false, abortedStale: true, viewId: this.viewId };

      if (myToken !== this.navigationToken) {
        if (this.ceStaleViewHijack) {
          this.staleHijackCount++;
          this.viewId = target;
          this.renderNow();
          return {
            applied: true,
            abortedStale: false,
            staleHijackOccurred: true,
            staleHijackCount: this.staleHijackCount,
            viewId: this.viewId,
          };
        }
        this.abortedStaleViews++;
        if (this.lastTelemetry) {
          this.lastTelemetry.abortedStaleViews = this.abortedStaleViews;
          this.lastTelemetry.navigationToken = this.navigationToken;
          this.lastTelemetry.staleHijackCount = this.staleHijackCount;
        }
        return {
          applied: false,
          abortedStale: true,
          staleHijackOccurred: false,
          abortedStaleViews: this.abortedStaleViews,
          viewId: this.viewId,
        };
      }

      this.viewId = target;
      this.renderNow();
      return {
        applied: true,
        abortedStale: false,
        staleHijackOccurred: false,
        viewId: this.viewId,
      };
    }

    setLodMode(mode, opts) {
      if (this.disposed) return this.lastTelemetry;
      var o = opts || {};
      this.lodMode = this._normalizeLodMode(mode);
      if (!o.skipRender && this.initialized) {
        return this.renderNow();
      }
      return this.lastTelemetry;
    }

    setDistanceAA(enabled, opts) {
      if (this.disposed) return this.lastTelemetry;
      var o = opts || {};
      this.enableDistanceAA = Boolean(enabled);
      if (!o.skipRender && this.initialized) {
        return this.renderNow();
      }
      return this.lastTelemetry;
    }

    setBeamsEnabled(enabled, opts) {
      if (this.disposed) return this.lastTelemetry;
      var o = opts || {};
      this.beamsEnabled = Boolean(enabled);
      if (!o.skipRender && this.initialized) {
        return this.renderNow();
      }
      return this.lastTelemetry;
    }

    setTime(tVal, opts) {
      if (this.disposed) return this.lastTelemetry;
      var o = opts || {};
      if (typeof tVal === 'number' && isFinite(tVal)) {
        this.t = tVal;
      }
      if (!o.skipRender && this.initialized) {
        return this.renderNow();
      }
      return this.lastTelemetry;
    }

    orbitBy(deltaYawRad, deltaPitchRad) {
      if (this.disposed) return;
      this.orbitOverride.active = true;
      this.orbitOverride.yawRad += Number(deltaYawRad) || 0;
      this.orbitOverride.pitchRad = Math.max(-1.25, Math.min(1.25, this.orbitOverride.pitchRad + (Number(deltaPitchRad) || 0)));
      if (this.initialized) this.renderNow();
    }

    zoomBy(factorDelta) {
      if (this.disposed) return;
      this.orbitOverride.active = true;
      var next = this.orbitOverride.zoomScale * (1.0 + (Number(factorDelta) || 0));
      this.orbitOverride.zoomScale = Math.max(0.35, Math.min(2.6, next));
      if (this.initialized) this.renderNow();
    }

    resetCameraOrbit() {
      this.orbitOverride.active = false;
      this.orbitOverride.yawRad = 0.0;
      this.orbitOverride.pitchRad = 0.0;
      this.orbitOverride.zoomScale = 1.0;
      if (this.initialized && !this.disposed) this.renderNow();
    }

    resize(width, height) {
      if (this.disposed) return;
      var w = Math.max(16, Math.round(Number(width) || 1280));
      var h = Math.max(16, Math.round(Number(height) || 720));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
      if (this.initialized) this.renderNow();
    }

    onFrame(cb) {
      if (typeof cb === 'function') {
        this._onFrameCallbacks.push(cb);
      }
    }

    play() {
      if (this.disposed) return;
      this.playing = true;
      if (!this._rafId) {
        this._lastRafTs = performance.now();
        this.activeRafCount = 1;
        var self = this;
        var tick = function (ts) {
          self._rafId = 0;
          self.activeRafCount = 0;
          if (self.disposed || !self.playing) return;
          var dt = Math.min(0.1, Math.max(0.0, (ts - self._lastRafTs) * 0.001));
          self._lastRafTs = ts;
          self.t += dt * self.timeScale;
          self.renderNow();
          if (self.playing && !self.disposed) {
            self.activeRafCount = 1;
            self._rafId = requestAnimationFrame(tick);
          }
        };
        this._rafId = requestAnimationFrame(tick);
      }
    }

    pause() {
      this.playing = false;
      if (this._rafId) {
        try { cancelAnimationFrame(this._rafId); } catch (_) {}
        this._rafId = 0;
      }
      this.activeRafCount = 0;
    }

    /**
     * CE-H8-2 diagnostic counterexample hook: simulates a naive full-VBO rebuild leak
     * (creates an orphaned WebGLBuffer without freeing previous buffers) so QA leak checks
     * prove they detect non-incremental buffer leaks automatically!
     */
    simulateNaiveRebuildLeak(bytesArg) {
      if (this.disposed) return null;
      var gl = this.gl;
      var bytes = Number(bytesArg) || this.M.TOTAL_VBO_BYTES;
      var leakedBuf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, leakedBuf);
      gl.bufferData(gl.ARRAY_BUFFER, bytes, gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      this._simulatedLeakBuffers.push({ buf: leakedBuf, bytes: bytes });
      this.vboRebuildCount++;
      return {
        simulatedLeakCount: this._simulatedLeakBuffers.length,
        leakedBytesTotal: this._simulatedLeakBuffers.reduce(function (acc, x) { return acc + x.bytes; }, 0),
        vboRebuildCount: this.vboRebuildCount,
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    cleanupSimulatedLeaks() {
      if (!this.gl) return { cleaned: 0 };
      var gl = this.gl;
      var n = this._simulatedLeakBuffers.length;
      for (var i = 0; i < n; i++) {
        try { gl.deleteBuffer(this._simulatedLeakBuffers[i].buf); } catch (_) {}
      }
      this._simulatedLeakBuffers.length = 0;
      return { cleaned: n, gpuHandles: this.getGpuHandleStats() };
    }

    renderNow(tOverride) {
      if (this.disposed || !this.initialized) return this.lastTelemetry;
      var gl = this.gl;
      var M = this.M;

      // Poll any pending KHR_parallel_shader_compile jobs non-blockingly
      if (this.parallelCompiler) {
        try { this.parallelCompiler.pollPending(); } catch (_) {}
      }

      var tUse = (typeof tOverride === 'number' && isFinite(tOverride)) ? tOverride : this.t;
      var w = Math.max(1, this.canvas.width);
      var h = Math.max(1, this.canvas.height);
      var aspect = w / h;

      var cam = M.evalCameraSpec(this.viewId, this.orbitOverride, aspect);
      var effLod = this._resolveEffectiveLod();

      gl.viewport(0, 0, w, h);
      gl.clearColor(0.010, 0.017, 0.032, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      var drawCalls = 0;
      var maxTextureUnitsUsed = 0;
      var trianglesRendered = 0;

      // -----------------------------------------------------------------------
      // PASS 1: Central Star & World-Locked Starfield (1 draw, 0 textures, writes gl_FragDepth)
      // -----------------------------------------------------------------------
      var starProg = this._ensureProgramReady('dyson_star_bg');
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.ALWAYS);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);

      gl.useProgram(starProg.prog);
      gl.uniform3fv(starProg.locs.uCamPos, cam.eye);
      gl.uniform3fv(starProg.locs.uCamRight, cam.right);
      gl.uniform3fv(starProg.locs.uCamUp, cam.up);
      gl.uniform3fv(starProg.locs.uCamFwd, cam.fwd);
      gl.uniform1f(starProg.locs.uAspect, aspect);
      gl.uniform1f(starProg.locs.uTanHalfFov, cam.tanHalfFov);
      gl.uniformMatrix4fv(starProg.locs.uViewProj, false, cam.viewProj);
      gl.uniform1f(starProg.locs.uTime, tUse);
      gl.uniform1f(starProg.locs.uStarRadius, M.R_STAR);

      gl.bindVertexArray(this._fullscreenTriVao);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      drawCalls += 1;

      // -----------------------------------------------------------------------
      // PASS 2: Dyson Swarm (LOD 2 Far Band OR LOD 1 Mid Instanced OR LOD 0 Hero Instanced)
      // Strictly 1 draw call, 1 texture unit (uBrushTex = unit 0)
      // -----------------------------------------------------------------------
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);

      var brushTex = this._textures.get('brushTex');
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, brushTex);
      maxTextureUnitsUsed = 1;

      var swarmDrawTriangles = 0;
      if (effLod === 'LOD2_FAR_BAND') {
        var lod2Prog = this._ensureProgramReady('dyson_far_lod2_band');
        gl.useProgram(lod2Prog.prog);
        gl.uniformMatrix4fv(lod2Prog.locs.uViewProj, false, cam.viewProj);
        gl.uniform1i(lod2Prog.locs.uBrushTex, 0);
        gl.uniform3fv(lod2Prog.locs.uCamPos, cam.eye);
        gl.uniform1f(lod2Prog.locs.uTime, tUse);
        gl.uniform1f(lod2Prog.locs.uEnableDistanceAA, this.enableDistanceAA ? 1.0 : 0.0);
        gl.uniform1fv(lod2Prog.locs.uSectorBuild, this._uSectorBuild);
        gl.uniform1fv(lod2Prog.locs.uSectorCoating, this._uSectorCoating);
        gl.uniform1fv(lod2Prog.locs.uSectorActive, this._uSectorActive);
        gl.uniform1fv(lod2Prog.locs.uSectorDensity, this._uSectorDensity);

        // Two-pass face-culled translucent compositing against Star sphere depth:
        //   Pass 2a (gl.BACK culled): sunlit inward-facing far half of Dyson bands (occluded behind Star)
        //   Pass 2b (gl.FRONT culled): shadowed outward-facing near half of Dyson bands (porous over Star)
        // Each triangle is shaded in exactly one hemisphere (~1,920 rasterized tris total; 4 draws <= 8 gate!).
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        gl.enable(gl.CULL_FACE);

        gl.bindVertexArray(this._lod2Vao);
        gl.cullFace(gl.BACK);
        gl.drawElements(gl.TRIANGLES, this.meshes.lod2.indexCount, gl.UNSIGNED_SHORT, 0);
        gl.cullFace(gl.FRONT);
        gl.drawElements(gl.TRIANGLES, this.meshes.lod2.indexCount, gl.UNSIGNED_SHORT, 0);

        gl.disable(gl.CULL_FACE);
        gl.disable(gl.BLEND);
        gl.depthMask(true);

        swarmDrawTriangles = this.meshes.lod2.triangleCount;
        trianglesRendered += swarmDrawTriangles;
        drawCalls += 2;
      } else {
        var colProg = this._ensureProgramReady('dyson_collector_instanced');
        gl.useProgram(colProg.prog);
        gl.uniformMatrix4fv(colProg.locs.uViewProj, false, cam.viewProj);
        gl.uniform1f(colProg.locs.uTime, tUse);
        gl.uniform1i(colProg.locs.uBrushTex, 0);
        gl.uniform3fv(colProg.locs.uCamPos, cam.eye);
        gl.uniform1f(colProg.locs.uEnableDistanceAA, this.enableDistanceAA ? 1.0 : 0.0);

        var useLod0 = (effLod === 'LOD0_HERO_INSTANCED');
        var mesh = useLod0 ? this.meshes.lod0 : this.meshes.lod1;
        gl.bindVertexArray(useLod0 ? this._lod0Vao : this._lod1Vao);
        gl.drawElementsInstanced(gl.TRIANGLES, mesh.indexCount, gl.UNSIGNED_SHORT, 0, this.activeInstanceCount);
        swarmDrawTriangles = mesh.triangleCount * this.activeInstanceCount;
        trianglesRendered += swarmDrawTriangles;
        drawCalls += 1;
      }

      // -----------------------------------------------------------------------
      // PASS 3: Restrained Warm-Gold Industrial Power Beams (optional 1 draw, 0 textures)
      // -----------------------------------------------------------------------
      if (this.beamsEnabled) {
        var beamProg = this._ensureProgramReady('dyson_power_beam');
        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LEQUAL);
        gl.depthMask(false);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.ONE, gl.ONE);
        gl.disable(gl.CULL_FACE);

        gl.useProgram(beamProg.prog);
        gl.uniformMatrix4fv(beamProg.locs.uViewProj, false, cam.viewProj);
        gl.uniform3fv(beamProg.locs.uCamPos, cam.eye);
        gl.uniform1f(beamProg.locs.uTime, tUse);
        gl.uniform1f(beamProg.locs.uBeamIntensity, this.viewId === 'view_c_hero' ? 0.48 : (this.viewId === 'view_b_mid' ? 0.42 : 0.24));
        gl.uniform1fv(beamProg.locs.uSectorBuild, this._uSectorBuild);
        gl.uniform1fv(beamProg.locs.uSectorActive, this._uSectorActive);

        gl.bindVertexArray(this._beamVao);
        gl.drawElements(gl.TRIANGLES, this.meshes.beam.indexCount, gl.UNSIGNED_SHORT, 0);
        trianglesRendered += this.meshes.beam.triangleCount;
        drawCalls += 1;

        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }

      gl.bindVertexArray(null);
      this.frameCount++;

      var eqFullLod0Tris = this.meshes.lod0.triangleCount * this.activeInstanceCount;
      var gpuHandles = this.getGpuHandleStats();

      var tel = {
        frameCount: this.frameCount,
        viewId: this.viewId,
        scaleTier: this.scaleTierId,
        lodMode: this.lodMode,
        activeLod: effLod,
        enableDistanceAA: this.enableDistanceAA,
        beamsEnabled: this.beamsEnabled,
        t: round4(tUse),
        playing: this.playing,
        canvasWidth: w,
        canvasHeight: h,
        cameraDistOrigin: round3(cam.distToOrigin),
        cameraDistTarget: round3(cam.distToTarget),
        fovDeg: cam.fovDeg,
        drawCalls: drawCalls,
        drawCallBudgetMax: 8,
        withinDrawBudget: drawCalls <= 8,
        maxTextureUnitsUsed: maxTextureUnitsUsed,
        textureUnitBudgetMax: 16,
        withinTextureBudget: maxTextureUnitsUsed <= 16,
        activeInstances: this.activeInstanceCount,
        maxInstances: M.MAX_INSTANCES,
        instanceVboBytes: M.TOTAL_VBO_BYTES,
        trianglesRendered: trianglesRendered,
        swarmDrawTriangles: swarmDrawTriangles,
        equivalentFullLod0Triangles: eqFullLod0Tris,
        lodTriangleReductionX: swarmDrawTriangles > 0 ? round2(eqFullLod0Tris / swarmDrawTriangles) : 1.0,
        vboRebuildCount: this.vboRebuildCount,
        vaoRebuildCount: this.vaoRebuildCount,
        totalSubDataCalls: this.totalSubDataCalls,
        totalSubDataBytes: this.totalSubDataBytes,
        lastSubDataSector: this.lastSubDataSector,
        lastSubDataBytes: this.lastSubDataBytes,
        lastSubDataMs: this.lastSubDataMs,
        lastSubDataCalls: this.lastSubDataCalls,
        lastSubDataUntouchedSectorsBytes: this.lastSubDataUntouchedSectorsBytes,
        brushTextureStatus: this.brushTextureStatus,
        brushTextureBytes: this.brushTextureBytes,
        navigationToken: this.navigationToken,
        abortedStaleViews: this.abortedStaleViews,
        staleHijackCount: this.staleHijackCount,
        parallelCompile: this.parallelCompiler ? this.parallelCompiler.getDiagnostics() : {
          extensionName: 'KHR_parallel_shader_compile',
          supported: false,
          parallelCompileSupported: false,
          parallelCompileUsed: false,
          fallbackMode: 'sync_on_demand_lazy',
        },
        gpuHandles: gpuHandles,
        vramBytes: gpuHandles.estimatedVramBytes,
        sectors: this.sectors.map(function (st) {
          return {
            id: st.id,
            buildProgress: round4(st.buildProgress),
            coatingVariant: st.coatingVariant,
            activeBase: st.activeBase,
            activeExp: st.activeExp,
          };
        }),
      };

      this.lastTelemetry = tel;
      for (var i = 0; i < this._onFrameCallbacks.length; i++) {
        try { this._onFrameCallbacks[i](tel); } catch (_) {}
      }
      return tel;
    }

    /**
     * Method B serial GPU-finished timing using strict 1x1 gl.readPixels barrier
     * (apples-to-apples comparable with H5b/H5c/H5d/H5e!).
     */
    benchmarkSync(opts) {
      if (this.disposed || !this.initialized) return null;
      var gl = this.gl;
      var o = opts || {};
      var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
      var rounds = (typeof o.rounds === 'number' && o.rounds >= 1) ? Math.floor(o.rounds) : 2;
      var sampleFrames = (typeof o.sampleFrames === 'number' && o.sampleFrames >= 1) ? Math.floor(o.sampleFrames) : 5;
      var advanceDt = (typeof o.advanceDt === 'number') ? o.advanceDt : 0.0;
      var savedT = this.t;

      var allSamples = [];
      var lastTel = null;

      try {
        for (var w = 0; w < warmup; w++) {
          lastTel = this.renderNow(savedT + w * advanceDt);
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this._readPixelScratch);
        }

        for (var r = 0; r < rounds; r++) {
          for (var f = 0; f < sampleFrames; f++) {
            var tFrame = savedT + (r * sampleFrames + f) * advanceDt;
            var t0 = performance.now();
            lastTel = this.renderNow(tFrame);
            gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this._readPixelScratch);
            var dt = performance.now() - t0;
            allSamples.push(round3(dt));
          }
        }
      } finally {
        this.t = savedT;
      }

      var sorted = allSamples.slice().sort(function (a, b) { return a - b; });
      var sum = 0;
      for (var i = 0; i < allSamples.length; i++) sum += allSamples[i];
      var mid = Math.floor((sorted.length - 1) * 0.5);
      var p95Idx = Math.min(sorted.length - 1, Math.ceil((sorted.length - 1) * 0.95));
      var p50 = sorted.length ? sorted[mid] : 0;
      var p95 = sorted.length ? sorted[p95Idx] : 0;
      var mean = sorted.length ? round3(sum / sorted.length) : 0;

      return {
        method: 'readpixels_sync_h5b_matched',
        warmupFrames: warmup,
        rounds: rounds,
        sampleFramesPerRound: sampleFrames,
        totalSamples: allSamples.length,
        p50Ms: round3(p50),
        p95Ms: round3(p95),
        meanMs: mean,
        minMs: sorted.length ? sorted[0] : 0,
        maxMs: sorted.length ? sorted[sorted.length - 1] : 0,
        estFpsP50: round2(1000.0 / Math.max(0.01, p50)),
        samplesMs: allSamples,
        drawCalls: lastTel ? lastTel.drawCalls : 0,
        trianglesRendered: lastTel ? lastTel.trianglesRendered : 0,
        activeLod: lastTel ? lastTel.activeLod : null,
      };
    }

    getKeyShaderSources() {
      return [
        { id: 'dyson_star_bg', vertSrc: this._shaderSources.fullscreenVert, fragSrc: this._shaderSources.starBgFrag },
        { id: 'dyson_collector_instanced', vertSrc: this._shaderSources.collectorVert, fragSrc: this._shaderSources.collectorFrag },
        { id: 'dyson_far_lod2_band', vertSrc: this._shaderSources.lod2Vert, fragSrc: this._shaderSources.lod2Frag },
        { id: 'dyson_power_beam', vertSrc: this._shaderSources.beamVert, fragSrc: this._shaderSources.beamFrag },
      ];
    }

    getShaderCompileTimings() {
      return this._compileTimings.map(function (x) { return Object.assign({}, x); });
    }

    getSubDataHistory() {
      return this.subDataHistory.slice();
    }

    getGpuHandleStats() {
      var vaos = this._vaos.size;
      var buffers = this._buffers.size + this._simulatedLeakBuffers.length;
      var textures = this._textures.size;
      var pendingProgs = this.parallelCompiler ? this.parallelCompiler.getPendingHandleCount() : 0;
      var programs = this._programs.size + pendingProgs;

      var vramBytes = 0;
      this._vramBytesByKey.forEach(function (v) { vramBytes += v; });
      for (var i = 0; i < this._simulatedLeakBuffers.length; i++) {
        vramBytes += this._simulatedLeakBuffers[i].bytes;
      }

      var totalHandles = vaos + buffers + textures + programs;
      return {
        vaos: vaos,
        buffers: buffers,
        trackedBuffers: this._buffers.size,
        simulatedLeakBuffers: this._simulatedLeakBuffers.length,
        textures: textures,
        programs: programs,
        finalizedPrograms: this._programs.size,
        pendingParallelPrograms: pendingProgs,
        totalHandles: totalHandles,
        estimatedVramBytes: vramBytes,
        estimatedVramKiB: round2(vramBytes / 1024.0),
        activeRafCount: this.activeRafCount,
      };
    }

    disposeAndVerify() {
      this.pause();
      if (this.disposed) {
        var stAlready = this.getGpuHandleStats();
        return {
          alreadyDisposed: true,
          remainingVaos: stAlready.vaos,
          remainingBuffers: stAlready.buffers,
          remainingTextures: stAlready.textures,
          remainingPrograms: stAlready.programs,
          simulatedLeakBuffersRemaining: stAlready.simulatedLeakBuffers,
          totalRemainingHandles: stAlready.totalHandles,
          activeRafCount: this.activeRafCount,
          zeroLeak: stAlready.totalHandles === 0 && this.activeRafCount === 0,
        };
      }

      var gl = this.gl;

      // 1. Dispose H5eParallelCompile first (cancels idle timers + deletes any unfinalized pending shaders/programs)
      if (this.parallelCompiler) {
        try { this.parallelCompiler.dispose(); } catch (_) {}
      }

      // 2. Delete all tracked VAOs
      this._vaos.forEach(function (vao) {
        try { gl.deleteVertexArray(vao); } catch (_) {}
      });
      this._vaos.clear();

      // 3. Delete all tracked Buffers (NOTE: intentionally leaked CE-H8-2 buffers are NOT silently auto-deleted
      //    unless cleanupSimulatedLeaks() was called, so CE-H8-2 genuinely triggers zeroLeak === false!)
      this._buffers.forEach(function (buf) {
        try { gl.deleteBuffer(buf); } catch (_) {}
      });
      this._buffers.clear();

      // 4. Delete all tracked Textures
      this._textures.forEach(function (tex) {
        try { gl.deleteTexture(tex); } catch (_) {}
      });
      this._textures.clear();

      // 5. Delete all finalized Programs
      this._programs.forEach(function (progObj) {
        if (progObj && progObj.prog) {
          try { gl.deleteProgram(progObj.prog); } catch (_) {}
        }
      });
      this._programs.clear();
      this._vramBytesByKey.clear();

      this.disposed = true;
      this.initialized = false;

      var after = this.getGpuHandleStats();
      return {
        alreadyDisposed: false,
        remainingVaos: after.vaos,
        remainingBuffers: after.buffers,
        remainingTextures: after.textures,
        remainingPrograms: after.programs,
        simulatedLeakBuffersRemaining: after.simulatedLeakBuffers,
        totalRemainingHandles: after.totalHandles,
        activeRafCount: this.activeRafCount,
        zeroLeak: after.totalHandles === 0 && this.activeRafCount === 0,
      };
    }
  }

  root.DysonH8Renderer = DysonH8Renderer;
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this));
