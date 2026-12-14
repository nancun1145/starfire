/**
 * Starfire-I Orbital Station (Experiment H2A)
 * Formal Real-3D WebGL2 Parametric Station Renderer with:
 *   - Real 2048x2048 dynamic world-sun directional shadow map (both Camera A & Camera B)
 *   - True embedded PBR textures (sRGB baseColor/emissive vs Linear normal/metallicRoughness)
 *   - Real-time shader switching: Neutral PBR | F1 Painterly | F1 + Selective F3 Object-Space Impasto
 *   - Proof-of-path texture diagnostics: UV Checker, Metallic/Roughness Swap, Normal Map OFF, Legacy H1
 *   - Replaceable cowl_v1 mount at [0, 0, 126.0]m (fit.json matrix), live cowl swap & restore
 *   - Single 15-deg modular ring segment preview inside full station, LOD0/LOD1 toggle, hide ring,
 *     fixed-only locked-exposure mode, forced-opaque shuttle bore check, and bugCamBWrongLight failure proof
 *   - Full GPU resource tracking & zero-leak dispose()
 *
 * Exposes `window.H2AStationRenderer`.
 */
(function (global) {
  'use strict';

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

  const PLANET_DEPTH_FRAG = `#version 300 es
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
  vec3 rayDir = normalize(uCamFwd + uCamRight * (ndc.x * uAspect * uTanHalfFov) + uCamUp * (ndc.y * uTanHalfFov));
  vec3 oc = uCamPos - uPlanetCenter;
  float b = dot(oc, rayDir);
  float c = dot(oc, oc) - uPlanetRadius * uPlanetRadius;
  float disc = b * b - c;
  if (disc < 0.0) { gl_FragDepth = 1.0; fragColor = vec4(0.0); return; }
  float tHit = -b - sqrt(disc);
  if (tHit <= 0.0) { gl_FragDepth = 1.0; fragColor = vec4(0.0); return; }
  vec3 hitPos = uCamPos + rayDir * tHit;
  vec4 clip = uViewProj * vec4(hitPos, 1.0);
  gl_FragDepth = clamp((clip.z / clip.w) * 0.5 + 0.5, 0.0, 1.0);
  fragColor = vec4(0.0);
}
`;

  const SHADOW_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
uniform mat4 uLightViewProj;
uniform mat4 uModel;
void main() {
  gl_Position = uLightViewProj * uModel * vec4(aPos, 1.0);
}
`;

  const SHADOW_FRAG = `#version 300 es
precision highp float;
void main() {}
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

  function mat4Ortho(l, r, b, t, n, f) {
    const out = new Float32Array(16);
    const rl = 1.0 / (r - l);
    const tb = 1.0 / (t - b);
    const fn = 1.0 / (f - n);
    out[0] = 2.0 * rl;
    out[5] = 2.0 * tb;
    out[10] = -2.0 * fn;
    out[12] = -(r + l) * rl;
    out[13] = -(t + b) * tb;
    out[14] = -(f + n) * fn;
    out[15] = 1.0;
    return out;
  }

  function buildLightViewProj(sunDirWorld, M) {
    const L = M.vec3Normalize(sunDirWorld);
    const eye = [L[0] * 480.0, L[1] * 480.0, L[2] * 480.0];
    const target = [0.0, 0.0, 0.0];
    const up = Math.abs(L[1]) > 0.92 ? [0.0, 0.0, 1.0] : [0.0, 1.0, 0.0];
    const view = M.mat4LookAt(eye, target, up);
    const proj = mat4Ortho(-260.0, 260.0, -260.0, 260.0, 80.0, 960.0);
    return M.mat4Mul(proj, view);
  }

  // Camera inspection presets (ONLY used when inspectView !== 'spec' for zoomed detail checks)
  const INSPECT_CAMERAS = {
    ring_segment: {
      position_world_m: [48.0, 96.0, 152.0],
      target_world_m: [112.0, 52.0, 2.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 32.0,
      near_m: 4.0,
      far_m: 4000.0,
    },
    fore_hub: {
      position_world_m: [62.0, 56.0, 230.0],
      target_world_m: [0.0, 0.0, 118.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 32.0,
      near_m: 4.0,
      far_m: 4000.0,
    },
    bore_entry: {
      position_world_m: [-34.0, 14.0, 214.0],
      target_world_m: [0.0, 0.0, 134.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 34.0,
      near_m: 2.0,
      far_m: 4000.0,
    },
    ochre_panel: {
      position_world_m: [-30.0, 145.0, 165.0],
      target_world_m: [58.0, 112.0, 6.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 28.0,
      near_m: 4.0,
      far_m: 4000.0,
    },
  };

  class H2AStationRenderer {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.opts = opts || {};
      this.baseUrl = this.opts.baseUrl || '.';
      this.h1BaseUrl = this.opts.h1BaseUrl || '../exp_orbit_station_h1';
      this.repoBaseUrl = this.opts.repoBaseUrl || '..';

      const gl = canvas.getContext('webgl2', {
        antialias: true,
        alpha: false,
        depth: true,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) throw new Error('H2AStationRenderer: WebGL2 context unavailable');
      this.gl = gl;
      this.M = global.H1StationMath;
      this.L = global.H2AGlbLoader;
      if (!this.M || !this.L) throw new Error('H2AStationRenderer: Missing H1StationMath or H2AGlbLoader');

      this.disposed = false;
      this.ready = false;
      this.spec = null;
      this.cowlFit = null;
      this.cowlLocalToStationMat = this.M.mat4FromTranslation([0.0, 0.0, 126.0]);

      // Tracked GPU resources for zero-leak audit
      this._programs = [];
      this._vaos = [];
      this._textures = [];
      this._fbos = [];
      this._meshAssets = {};
      this._customCowlAsset = null;

      // Render state
      this.state = {
        cameraId: 'camera_A',         // 'camera_A' | 'camera_B'
        inspectView: 'spec',          // 'spec' | 'ring_segment' | 'fore_hub' | 'bore_entry' | 'ochre_panel'
        sunPreset: 'sun_default',     // 'sun_default' | 'sun_relight_stress'
        habitat: 'land',              // 'land' | 'ocean'
        cargoInstalled: false,        // cargo_pod_01
        shaderMode: 'f3',             // 'neutral' | 'f1' | 'f3'
        f3Mode: 0,                    // 0=object_space, 1=isolated_stroke, 2=screen_locked_ce
        strokeStrength: 0.72,
        strokeScale: 0.044,
        normalStrength: 1.0,
        diagMode: 0,                  // 0=normal, 1=uv_checker, 2=swap_mr, 3=normal_off
        legacyH1Mode: false,          // load & display H1 vertex-tag GLBs via legacy path
        ringMode: 'full',             // 'full' | 'lod1' | 'single_segment' | 'hidden'
        cowlMode: 'cowl_v1',          // 'cowl_v1' | 'cowl_alt' | 'custom' | 'hidden'
        fixedOnly: false,             // excludes sky/planet, ring & shuttle, locks exposure
        forceShuttleOpaque: false,    // forces shuttle alpha=1.0 across bore entry 6.5..9.1s
        hideShuttle: false,
        bugCamBWrongLight: false,     // intentional failure test: locks fixed layer in Cam B to sun_default
        exposure: 1.12,
        timeSec: 3.5,
      };

      this.lastDrawStats = {
        drawCalls: 0,
        trianglesDrawn: 0,
        instancesDrawn: 0,
        activeShader: 'f3',
        shuttleAlpha: 1.0,
        shuttleZ: 0.0,
        ringAngleDeg: 0.0,
      };
      this.loadTimingsMs = {};
      this.rendererInfo = this._queryGlInfo();
    }

    _queryGlInfo() {
      const gl = this.gl;
      let unmaskedRenderer = gl.getParameter(gl.RENDERER) || 'unknown';
      let unmaskedVendor = gl.getParameter(gl.VENDOR) || 'unknown';
      const dbg = gl.getExtension('WEBGL_debug_renderer_info');
      if (dbg) {
        unmaskedRenderer = gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || unmaskedRenderer;
        unmaskedVendor = gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || unmaskedVendor;
      }
      return {
        version: gl.getParameter(gl.VERSION),
        glslVersion: gl.getParameter(gl.SHADING_LANGUAGE_VERSION),
        vendor: unmaskedVendor,
        renderer: unmaskedRenderer,
        maxTextureSize: gl.getParameter(gl.MAX_TEXTURE_SIZE),
      };
    }

    _compileShader(type, src, label) {
      const gl = this.gl;
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        const log = gl.getShaderInfoLog(sh) || 'unknown compile error';
        gl.deleteShader(sh);
        throw new Error(`Shader compile error (${label}): ${log}`);
      }
      return sh;
    }

    _createProgram(vsSrc, fsSrc, label) {
      const gl = this.gl;
      const vs = this._compileShader(gl.VERTEX_SHADER, vsSrc, `${label}.vert`);
      const fs = this._compileShader(gl.FRAGMENT_SHADER, fsSrc, `${label}.frag`);
      const prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        const log = gl.getProgramInfoLog(prog) || 'unknown link error';
        gl.deleteProgram(prog);
        throw new Error(`Program link error (${label}): ${log}`);
      }
      this._programs.push(prog);
      const locs = {};
      const nUniforms = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
      for (let i = 0; i < nUniforms; i++) {
        const info = gl.getActiveUniform(prog, i);
        if (info && info.name) {
          locs[info.name] = gl.getUniformLocation(prog, info.name);
        }
      }
      return { prog, locs, label };
    }

    async _fetchText(url) {
      const resp = await fetch(url, { cache: 'no-cache' });
      if (!resp.ok) throw new Error(`Failed to fetch ${url} (HTTP ${resp.status})`);
      return resp.text();
    }

    async _fetchJson(url) {
      const resp = await fetch(url, { cache: 'no-cache' });
      if (!resp.ok) throw new Error(`Failed to fetch ${url} (HTTP ${resp.status})`);
      return resp.json();
    }

    _initShadowMap(size) {
      const gl = this.gl;
      this.shadowSize = size || 2048;
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, this.shadowSize, this.shadowSize, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.bindTexture(gl.TEXTURE_2D, null);
      this._textures.push(tex);
      this.shadowDepthTex = tex;

      const fbo = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, tex, 0);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
      const st = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      if (st !== gl.FRAMEBUFFER_COMPLETE) {
        throw new Error(`Shadow FBO incomplete: 0x${st.toString(16)}`);
      }
      this._fbos.push(fbo);
      this.shadowFbo = fbo;
    }

    async init() {
      const t0 = performance.now();
      const gl = this.gl;

      // 1. Load specs & shaders in parallel
      const [
        spec,
        cowlFit,
        commonVert,
        neutralFrag,
        f1Frag,
        f3Frag,
        planetFrag,
      ] = await Promise.all([
        this._fetchJson(`${this.h1BaseUrl}/station_spec.json`),
        this._fetchJson(`${this.baseUrl}/exchange/cowl_v1/fit.json`),
        this._fetchText(`${this.baseUrl}/shaders/station_common.vert.glsl`),
        this._fetchText(`${this.baseUrl}/shaders/neutral_pbr.frag.glsl`),
        this._fetchText(`${this.baseUrl}/shaders/f1_station_painterly.frag.glsl`),
        this._fetchText(`${this.baseUrl}/shaders/f3_station_brushstroke.frag.glsl`),
        this._fetchText(`${this.baseUrl}/shaders/planet_ray_sphere.frag.glsl`),
      ]);
      this.spec = spec;
      this.cowlFit = cowlFit;
      if (cowlFit && cowlFit.transform && Array.isArray(cowlFit.transform.local_to_station_mat4_col_major)) {
        this.cowlLocalToStationMat = new Float32Array(cowlFit.transform.local_to_station_mat4_col_major);
      }

      // 2. Compile programs
      const tShader = performance.now();
      this.progNeutral = this._createProgram(commonVert, neutralFrag, 'neutral_pbr');
      this.progF1 = this._createProgram(commonVert, f1Frag, 'f1_painterly');
      this.progF3 = this._createProgram(commonVert, f3Frag, 'f3_brushstroke');
      this.progPlanet = this._createProgram(QUAD_VERT, planetFrag, 'planet_ray_sphere');
      this.progPlanetDepth = this._createProgram(QUAD_VERT, PLANET_DEPTH_FRAG, 'planet_depth');
      this.progShadow = this._createProgram(SHADOW_VERT, SHADOW_FRAG, 'shadow_depth');
      this.progCopyTex = this._createProgram(QUAD_VERT, COPY_TEX_FRAG, 'copy_planet_tex');
      this.loadTimingsMs.shaderCompileMs = +(performance.now() - tShader).toFixed(2);

      // Empty VAO for fullscreen triangle-strip quads
      this.quadVao = gl.createVertexArray();
      this._vaos.push(this.quadVao);

      // Shadow map FBO (2048x2048)
      this._initShadowMap(2048);

      // 3. Load external textures (F3 impasto brush, UV checker, planet land/ocean albedos)
      const tTex = performance.now();
      const [brushTex, checkerTex, planetLand, planetOcean] = await Promise.all([
        this.L.loadExternalTexture(gl, `${this.baseUrl}/assets/textures/f3_impasto_brush_512.png`, { flipY: false, mipmaps: true, clamp: false }),
        this.L.loadExternalTexture(gl, `${this.baseUrl}/assets/textures/diag_uv_checker_1024.png`, { flipY: false, mipmaps: true, clamp: false }),
        this.L.loadExternalTexture(gl, `${this.repoBaseUrl}/assets/maps/planet_albedo_land.webp`, { flipY: false, mipmaps: true, clamp: false }).catch(() => null),
        this.L.loadExternalTexture(gl, `${this.repoBaseUrl}/assets/maps/planet_albedo_ocean.webp`, { flipY: false, mipmaps: true, clamp: false }).catch(() => null),
      ]);
      this.brushTexObj = brushTex;
      this.checkerTexObj = checkerTex;
      this.planetLandObj = planetLand;
      this.planetOceanObj = planetOcean;
      [brushTex, checkerTex, planetLand, planetOcean].forEach((o) => {
        if (o && o.tex) this._textures.push(o.tex);
      });
      this.loadTimingsMs.externalTexturesMs = +(performance.now() - tTex).toFixed(2);

      // 4. Load formal station GLBs + modular single-segment prototype + legacy H1 GLBs
      const tMesh = performance.now();
      const meshUrls = {
        hub: `${this.baseUrl}/assets/meshes/hub_fixed_body_formal.glb`,
        cowl_v1: `${this.baseUrl}/assets/meshes/cowl_replaceable_v1.glb`,
        cowl_alt: `${this.baseUrl}/assets/meshes/cowl_alt_test.glb`,
        ring_full: `${this.baseUrl}/assets/meshes/habitat_ring_formal.glb`,
        ring_lod1: `${this.baseUrl}/assets/meshes/habitat_ring_lod1.glb`,
        ring_single: `${this.baseUrl}/assets/ring_segment_test/ring_single_segment_in_station.glb`,
        shuttle: `${this.baseUrl}/assets/meshes/cargo_shuttle_formal.glb`,
        cargo_pod: `${this.baseUrl}/assets/meshes/cargo_pod_formal.glb`,
        // Read-only H1 legacy GLBs for direct loader & geometry comparison
        h1_fixed: `${this.h1BaseUrl}/assets/meshes/fixed_occluder_proxy.glb`,
        h1_ring: `${this.h1BaseUrl}/assets/meshes/habitat_ring_dynamic.glb`,
        h1_shuttle: `${this.h1BaseUrl}/assets/meshes/cargo_shuttle_01.glb`,
        h1_pod: `${this.h1BaseUrl}/assets/meshes/cargo_pod_01.glb`,
      };
      const entries = Object.entries(meshUrls);
      const loaded = await Promise.all(entries.map(([, u]) => this.L.loadGlb(gl, u)));
      entries.forEach(([k], i) => {
        this._meshAssets[k] = loaded[i];
      });
      this.loadTimingsMs.meshesMs = +(performance.now() - tMesh).toFixed(2);
      this.loadTimingsMs.totalInitMs = +(performance.now() - t0).toFixed(2);
      this.ready = true;
      return this.getTelemetry();
    }

    async loadCustomCowlBuffer(arrayBuffer, label) {
      if (this.disposed) return null;
      const asset = await this.L.loadGlbFromBuffer(this.gl, arrayBuffer, label || 'custom_cowl.glb');
      if (this._customCowlAsset) {
        this._customCowlAsset.dispose();
      }
      this._customCowlAsset = asset;
      this.state.cowlMode = 'custom';
      return {
        name: label || 'custom_cowl.glb',
        triangles: asset.triangleCount,
        vertices: asset.vertexCount,
        primitives: asset.primitiveCount,
      };
    }

    setState(partial) {
      if (!partial || typeof partial !== 'object') return this.getState();
      Object.assign(this.state, partial);
      return this.getState();
    }

    getState() {
      return Object.assign({}, this.state);
    }

    resize(w, h) {
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
    }

    _getActiveCameraSpec() {
      if (this.state.inspectView && this.state.inspectView !== 'spec' && INSPECT_CAMERAS[this.state.inspectView]) {
        return INSPECT_CAMERAS[this.state.inspectView];
      }
      const cams = this.spec.cameras;
      return this.state.cameraId === 'camera_B' ? cams.camera_B : cams.camera_A;
    }

    _getLightingForPart(isStationaryPart) {
      const presets = this.spec.lighting.presets;
      let presetKey = this.state.sunPreset === 'sun_relight_stress' ? 'sun_relight_stress' : 'sun_default';
      // Deliberate failure injection: reproduce H1's Camera B relight freeze bug on stationary surfaces!
      if (this.state.bugCamBWrongLight && isStationaryPart && this.state.cameraId === 'camera_B') {
        presetKey = 'sun_default';
      }
      return presets[presetKey] || presets.sun_default;
    }

    _collectRenderables(tSec) {
      const M = this.M;
      const idMat = M.mat4Identity();
      const ringAngle = M.evaluateRingAngle(this.spec, tSec);
      const ringMat = M.mat4FromRotationZ(ringAngle);
      const shuttleState = M.evaluateShuttleState(this.spec, tSec);

      // Forced-opaque bore inspection keeps shuttle alpha=1.0 across t = 0..9.15s (and freezes at t=9.1s pose if t in (9.1, 9.2])
      let effShuttleAlpha = shuttleState.alpha;
      let effShuttleMat = shuttleState.modelMat;
      let effShuttleZ = shuttleState.pos[2];
      if (this.state.forceShuttleOpaque) {
        if (tSec > 9.1 && tSec <= 9.25) {
          const st91 = M.evaluateShuttleState(this.spec, 9.1);
          effShuttleMat = st91.modelMat;
          effShuttleZ = st91.pos[2];
        }
        effShuttleAlpha = (tSec <= 9.25) ? 1.0 : 0.0;
      }
      if (this.state.hideShuttle || this.state.fixedOnly) {
        effShuttleAlpha = 0.0;
      }

      const items = [];
      if (this.state.legacyH1Mode) {
        items.push({ key: 'h1_fixed', asset: this._meshAssets.h1_fixed, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        if (this.state.cargoInstalled) {
          items.push({ key: 'h1_pod', asset: this._meshAssets.h1_pod, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        }
        if (!this.state.fixedOnly && this.state.ringMode !== 'hidden') {
          items.push({ key: 'h1_ring', asset: this._meshAssets.h1_ring, model: ringMat, alpha: 1.0, stationary: false, objSpaceKind: 1 });
        }
        if (effShuttleAlpha > 0.002) {
          items.push({ key: 'h1_shuttle', asset: this._meshAssets.h1_shuttle, model: effShuttleMat, alpha: effShuttleAlpha, stationary: false, objSpaceKind: 0 });
        }
      } else {
        // Stationary formal hub body (z=-195..+157.4m without outer cowl)
        items.push({ key: 'hub', asset: this._meshAssets.hub, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });

        // Replaceable outer cowl mounted via authoritative fit.json matrix [0, 0, 126.0]
        if (this.state.cowlMode === 'cowl_v1') {
          items.push({ key: 'cowl_v1', asset: this._meshAssets.cowl_v1, model: this.cowlLocalToStationMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        } else if (this.state.cowlMode === 'cowl_alt') {
          items.push({ key: 'cowl_alt', asset: this._meshAssets.cowl_alt, model: this.cowlLocalToStationMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        } else if (this.state.cowlMode === 'custom' && this._customCowlAsset) {
          items.push({ key: 'cowl_custom', asset: this._customCowlAsset, model: this.cowlLocalToStationMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        }

        // Independent side cargo_pod_01
        if (this.state.cargoInstalled) {
          items.push({ key: 'cargo_pod', asset: this._meshAssets.cargo_pod, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        }

        // Rotating habitat ring (full / LOD1 / single 15-deg prototype / hidden)
        if (!this.state.fixedOnly && this.state.ringMode !== 'hidden') {
          const ringKey = this.state.ringMode === 'lod1'
            ? 'ring_lod1'
            : (this.state.ringMode === 'single_segment' ? 'ring_single' : 'ring_full');
          items.push({ key: ringKey, asset: this._meshAssets[ringKey], model: ringMat, alpha: 1.0, stationary: false, objSpaceKind: 1 });
        }

        // Cargo shuttle
        if (effShuttleAlpha > 0.002) {
          items.push({ key: 'shuttle', asset: this._meshAssets.shuttle, model: effShuttleMat, alpha: effShuttleAlpha, stationary: false, objSpaceKind: 0 });
        }
      }

      return { items, ringAngle, shuttleState, effShuttleAlpha, effShuttleZ };
    }

    _drawAssetShadow(asset, modelMat, lightViewProj) {
      const gl = this.gl;
      const locs = this.progShadow.locs;
      gl.uniformMatrix4fv(locs.uLightViewProj, false, lightViewProj);
      gl.uniformMatrix4fv(locs.uModel, false, modelMat);
      for (let i = 0; i < asset.primitives.length; i++) {
        const p = asset.primitives[i];
        gl.bindVertexArray(p.vao);
        gl.drawElements(gl.TRIANGLES, p.indexCount, p.indexType, 0);
      }
      gl.bindVertexArray(null);
    }

    _drawAssetMain(progObj, item, camProj, lightViewProj, w, h) {
      const gl = this.gl;
      const M = this.M;
      const locs = progObj.locs;
      const asset = item.asset;
      const light = this._getLightingForPart(item.stationary);
      const isOcean = this.state.habitat === 'ocean';
      const planetBounceRgb = isOcean
        ? this.spec.planet.ocean_mode_color_constraints.planet_shine_bounce_rgb
        : this.spec.planet.land_mode_color_constraints.planet_shine_bounce_rgb;

      const normalMat = M.mat3NormalFromMat4(item.model);
      gl.uniformMatrix4fv(locs.uModel, false, item.model);
      gl.uniformMatrix3fv(locs.uNormalMat, false, normalMat);
      gl.uniformMatrix4fv(locs.uViewProj, false, camProj.viewProj);
      gl.uniformMatrix4fv(locs.uLightViewProj, false, lightViewProj);

      gl.uniform3fv(locs.uCamPos, camProj.basis.eye);
      gl.uniform3fv(locs.uSunDir, light.sun_dir_world);
      gl.uniform3fv(locs.uSunColor, light.sun_color_linear);
      gl.uniform1f(locs.uSunIntensity, light.sun_intensity);
      gl.uniform3fv(locs.uPlanetShineDir, light.planet_shine_dir_world);
      gl.uniform3fv(locs.uPlanetShineColor, planetBounceRgb);
      gl.uniform1f(locs.uPlanetShineIntensity, light.planet_shine_intensity);
      gl.uniform3fv(locs.uAmbientSpaceRgb, light.ambient_space_rgb);

      // Lock exposure strictly when fixedOnly=true so automated relight diffs are exposure-invariant
      const effExposure = this.state.fixedOnly ? 1.12 : this.state.exposure;
      gl.uniform1f(locs.uExposure, effExposure);
      gl.uniform1f(locs.uObjectAlpha, item.alpha);
      gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
      gl.uniform1f(locs.uHasShadowMap, 1.0);
      gl.uniform1i(locs.uDiagMode, this.state.diagMode | 0);
      gl.uniform1i(locs.uIsLegacyH1, asset.isLegacyH1 ? 1 : 0);

      if (locs.uStrokeStrength !== undefined) gl.uniform1f(locs.uStrokeStrength, this.state.strokeStrength);
      if (locs.uStrokeScale !== undefined) gl.uniform1f(locs.uStrokeScale, this.state.strokeScale);
      if (locs.uF3Mode !== undefined) gl.uniform1i(locs.uF3Mode, this.state.f3Mode | 0);
      if (locs.uObjectSpaceKind !== undefined) gl.uniform1i(locs.uObjectSpaceKind, item.objSpaceKind | 0);
      if (locs.uViewportSize !== undefined) gl.uniform2f(locs.uViewportSize, w, h);

      // Bind shared textures: unit 4 = checker, unit 5 = shadowMap, unit 6 = F3 brush
      gl.activeTexture(gl.TEXTURE4);
      gl.bindTexture(gl.TEXTURE_2D, this.checkerTexObj.tex);
      if (locs.uCheckerTex !== undefined) gl.uniform1i(locs.uCheckerTex, 4);

      gl.activeTexture(gl.TEXTURE5);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      if (locs.uShadowMap !== undefined) gl.uniform1i(locs.uShadowMap, 5);

      if (locs.uBrushTex !== undefined && this.brushTexObj) {
        gl.activeTexture(gl.TEXTURE6);
        gl.bindTexture(gl.TEXTURE_2D, this.brushTexObj.tex);
        gl.uniform1i(locs.uBrushTex, 6);
      }

      let draws = 0;
      let tris = 0;
      for (let i = 0; i < asset.primitives.length; i++) {
        const p = asset.primitives[i];
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, p.baseColorTex);
        gl.uniform1i(locs.uBaseColor, 0);

        gl.activeTexture(gl.TEXTURE1);
        gl.bindTexture(gl.TEXTURE_2D, p.metalRoughTex);
        gl.uniform1i(locs.uMetalRough, 1);

        gl.activeTexture(gl.TEXTURE2);
        gl.bindTexture(gl.TEXTURE_2D, p.normalTex);
        gl.uniform1i(locs.uNormalMap, 2);

        gl.activeTexture(gl.TEXTURE3);
        gl.bindTexture(gl.TEXTURE_2D, p.emissiveTex);
        gl.uniform1i(locs.uEmissive, 3);

        gl.uniform1f(locs.uHasEmissive, p.hasEmissiveTex ? 1.0 : 0.0);
        if (locs.uBaseColorFactor !== undefined) gl.uniform4fv(locs.uBaseColorFactor, p.baseColorFactor);
        if (locs.uMetallicFactor !== undefined) gl.uniform1f(locs.uMetallicFactor, p.metallicFactor);
        if (locs.uRoughnessFactor !== undefined) gl.uniform1f(locs.uRoughnessFactor, p.roughnessFactor);
        if (locs.uEmissiveFactor !== undefined) gl.uniform3fv(locs.uEmissiveFactor, p.emissiveFactor);

        gl.bindVertexArray(p.vao);
        gl.drawElements(gl.TRIANGLES, p.indexCount, p.indexType, 0);
        draws++;
        tris += p.triangleCount;
      }
      gl.bindVertexArray(null);
      return { draws, tris };
    }

    render(tSecOverride) {
      if (!this.ready || this.disposed) return;
      const gl = this.gl;
      const M = this.M;
      const tSec = (typeof tSecOverride === 'number' && isFinite(tSecOverride)) ? tSecOverride : this.state.timeSec;
      this.state.timeSec = tSec;

      const w = this.canvas.width;
      const h = this.canvas.height;
      const aspect = w / Math.max(1, h);

      const camSpec = this._getActiveCameraSpec();
      const camProj = M.computeCameraProjectionMatrix(camSpec, aspect, this.spec);
      const vfovDeg = typeof camSpec.vertical_fov_deg === 'number' ? camSpec.vertical_fov_deg : this.spec.cameras.vertical_fov_deg;
      const tanHalfFov = Math.tan(vfovDeg * DEG2RAD * 0.5);

      const { items, ringAngle, effShuttleAlpha, effShuttleZ } = this._collectRenderables(tSec);

      // Compute active world-space shadow projection from world sun direction
      const globalLight = this._getLightingForPart(false);
      const fixedLight = this._getLightingForPart(true);
      // If bugCamBWrongLight is active on Cam B, shadow map follows fixedLight so fixed shadows freeze too
      const shadowSunDir = (this.state.bugCamBWrongLight && this.state.cameraId === 'camera_B')
        ? fixedLight.sun_dir_world
        : globalLight.sun_dir_world;
      const lightViewProj = buildLightViewProj(shadowSunDir, M);

      // ---------------------------------------------------------------------
      // Pass 0: Real 2048x2048 Directional Shadow Map
      // ---------------------------------------------------------------------
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowFbo);
      gl.viewport(0, 0, this.shadowSize, this.shadowSize);
      gl.colorMask(false, false, false, false);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.enable(gl.CULL_FACE);
      gl.cullFace(gl.BACK);
      gl.clearDepth(1.0);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.progShadow.prog);

      let totalDraws = 0;
      let totalTris = 0;
      for (let i = 0; i < items.length; i++) {
        if (items[i].alpha >= 0.45) {
          this._drawAssetShadow(items[i].asset, items[i].model, lightViewProj);
          totalDraws += items[i].asset.primitives.length;
        }
      }
      gl.colorMask(true, true, true, true);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);

      // ---------------------------------------------------------------------
      // Pass 1: Background Planet & Deep Space (+ Analytic Planet Depth Prepass)
      // ---------------------------------------------------------------------
      gl.viewport(0, 0, w, h);
      gl.disable(gl.BLEND);
      gl.clearDepth(1.0);
      if (this.state.fixedOnly) {
        // Locked clean dark backdrop excluding sky/planet so relight diffs test ONLY fixed surface lighting!
        gl.clearColor(0.015, 0.020, 0.030, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      } else {
        gl.clearColor(0.008, 0.015, 0.036, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

        const pl = this.spec.planet;
        const isOcean = this.state.habitat === 'ocean';
        const pCol = isOcean ? pl.ocean_mode_color_constraints : pl.land_mode_color_constraints;
        const albedoObj = isOcean ? this.planetOceanObj : this.planetLandObj;
        // Inherit exact H1 hero-loop planet orientation (rot_y_fixed_rad = 0.16, uTime = 0)
        // for seamless 10.0s loop continuity (zero 20-deg planet snap at 9.9667s -> 0s) and exact H1 parity!
        const rotY = pl.rot_y_fixed_rad;
        const planetKey = `${w}x${h}|${this.state.inspectView}|${this.state.cameraId}|${this.state.sunPreset}|${this.state.habitat}|${rotY.toFixed(6)}`;

        if (!this._planetFbo || this._planetFboW !== w || this._planetFboH !== h) {
          if (this._planetFbo) {
            gl.deleteFramebuffer(this._planetFbo);
            this._fbos = this._fbos.filter((f) => f !== this._planetFbo);
          }
          if (this._planetTex) {
            gl.deleteTexture(this._planetTex);
            this._textures = this._textures.filter((t) => t !== this._planetTex);
          }
          const pt = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, pt);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          gl.bindTexture(gl.TEXTURE_2D, null);
          const pf = gl.createFramebuffer();
          gl.bindFramebuffer(gl.FRAMEBUFFER, pf);
          gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, pt, 0);
          gl.bindFramebuffer(gl.FRAMEBUFFER, null);
          this._planetTex = pt;
          this._planetFbo = pf;
          this._planetFboW = w;
          this._planetFboH = h;
          this._planetCacheKey = '';
          this._textures.push(pt);
          this._fbos.push(pf);
        }

        if (this._planetCacheKey !== planetKey) {
          gl.bindFramebuffer(gl.FRAMEBUFFER, this._planetFbo);
          gl.viewport(0, 0, w, h);
          gl.disable(gl.DEPTH_TEST);
          gl.depthMask(false);
          gl.disable(gl.CULL_FACE);
          gl.useProgram(this.progPlanet.prog);
          const plocs = this.progPlanet.locs;
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, albedoObj ? albedoObj.tex : this.checkerTexObj.tex);
          gl.uniform1i(plocs.uAlbedoTex, 0);
          gl.uniform1f(plocs.uHasAlbedo, albedoObj ? 1.0 : 0.0);
          gl.uniform3fv(plocs.uCamPos, camProj.basis.eye);
          gl.uniform3fv(plocs.uCamRight, camProj.basis.right);
          gl.uniform3fv(plocs.uCamUp, camProj.basis.upOrtho);
          gl.uniform3fv(plocs.uCamFwd, camProj.basis.forward);
          gl.uniform1f(plocs.uAspect, aspect);
          gl.uniform1f(plocs.uTanHalfFov, tanHalfFov);
          gl.uniform2f(plocs.uResolution, w, h);
          gl.uniform3fv(plocs.uPlanetCenter, pl.center_world_m);
          gl.uniform1f(plocs.uPlanetRadius, pl.radius_world_m);
          gl.uniform1f(plocs.uTime, 0.0);
          gl.uniform1f(plocs.uRotY, rotY);
          gl.uniform1f(plocs.uTilt, pl.axial_tilt_rad);
          gl.uniform3fv(plocs.uSunDirWorld, globalLight.sun_dir_world);
          gl.uniform1f(plocs.uIsOcean, isOcean ? 1.0 : 0.0);
          gl.uniform1f(plocs.uCityIntensity, 1.15);
          gl.uniform3fv(plocs.uAtmoHaloRgb, pCol.atmo_halo_rgb);
          gl.uniform3fv(plocs.uRimRgb, pCol.rim_rgb);
          gl.uniform3fv(plocs.uNightCityTint, pCol.night_city_tint_rgb);
          gl.bindVertexArray(this.quadVao);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          gl.bindFramebuffer(gl.FRAMEBUFFER, null);
          this._planetCacheKey = planetKey;
          totalDraws++;
        }

        // MSAA-safe fullscreen copy of cached planet + starfield color to default framebuffer
        gl.viewport(0, 0, w, h);
        gl.disable(gl.DEPTH_TEST);
        gl.depthMask(false);
        gl.disable(gl.CULL_FACE);
        gl.useProgram(this.progCopyTex.prog);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this._planetTex);
        gl.uniform1i(this.progCopyTex.locs.uTex, 0);
        gl.bindVertexArray(this.quadVao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        totalDraws++;

        // 1b. Analytic planet depth prepass (strict metric 3D occlusion!)
        gl.colorMask(false, false, false, false);
        gl.enable(gl.DEPTH_TEST);
        gl.depthMask(true);
        gl.depthFunc(gl.ALWAYS);
        gl.disable(gl.CULL_FACE);
        gl.useProgram(this.progPlanetDepth.prog);
        const dlocs = this.progPlanetDepth.locs;
        gl.uniform3fv(dlocs.uCamPos, camProj.basis.eye);
        gl.uniform3fv(dlocs.uCamRight, camProj.basis.right);
        gl.uniform3fv(dlocs.uCamUp, camProj.basis.upOrtho);
        gl.uniform3fv(dlocs.uCamFwd, camProj.basis.forward);
        gl.uniform1f(dlocs.uAspect, aspect);
        gl.uniform1f(dlocs.uTanHalfFov, tanHalfFov);
        gl.uniform3fv(dlocs.uPlanetCenter, pl.center_world_m);
        gl.uniform1f(dlocs.uPlanetRadius, pl.radius_world_m);
        gl.uniformMatrix4fv(dlocs.uViewProj, false, camProj.viewProj);
        gl.bindVertexArray(this.quadVao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        gl.bindVertexArray(null);
        gl.colorMask(true, true, true, true);
        totalDraws++;
      }

      // ---------------------------------------------------------------------
      // Pass 2: Real 3D Station Meshes (Neutral PBR | F1 | F1+Selective F3)
      // ---------------------------------------------------------------------
      const progObj = this.state.shaderMode === 'neutral'
        ? this.progNeutral
        : (this.state.shaderMode === 'f1' ? this.progF1 : this.progF3);

      gl.useProgram(progObj.prog);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.enable(gl.CULL_FACE);
      gl.cullFace(gl.BACK);

      // Draw opaque objects first, then fading shuttle (if 0 < alpha < 0.999)
      const opaqueItems = items.filter((it) => it.alpha >= 0.999);
      const fadeItems = items.filter((it) => it.alpha > 0.002 && it.alpha < 0.999);

      gl.disable(gl.BLEND);
      gl.depthMask(true);
      for (let i = 0; i < opaqueItems.length; i++) {
        const res = this._drawAssetMain(progObj, opaqueItems[i], camProj, lightViewProj, w, h);
        totalDraws += res.draws;
        totalTris += res.tris;
      }

      if (fadeItems.length > 0) {
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        for (let i = 0; i < fadeItems.length; i++) {
          const res = this._drawAssetMain(progObj, fadeItems[i], camProj, lightViewProj, w, h);
          totalDraws += res.draws;
          totalTris += res.tris;
        }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }

      this.lastDrawStats = {
        drawCalls: totalDraws,
        trianglesDrawn: totalTris,
        instancesDrawn: items.length,
        activeShader: this.state.shaderMode,
        shuttleAlpha: +effShuttleAlpha.toFixed(4),
        shuttleZ: +effShuttleZ.toFixed(3),
        ringAngleDeg: +((ringAngle * 180.0 / Math.PI) % 360.0).toFixed(2),
      };
    }

    getTelemetry() {
      let meshBytes = 0;
      let meshGeomGpuBytes = 0;
      let meshTexVramBytes = 0;
      let totalVerts = 0;
      let totalTris = 0;
      let activeMeshCount = 0;
      const meshBreakdown = {};
      const formalKeys = ['hub', 'cowl_v1', 'cowl_alt', 'ring_full', 'ring_lod1', 'ring_single', 'shuttle', 'cargo_pod'];
      for (const [k, a] of Object.entries(this._meshAssets)) {
        if (!a) continue;
        meshBreakdown[k] = {
          bytes: a.byteLength,
          vertices: a.vertexCount,
          triangles: a.triangleCount,
          primitives: a.primitiveCount,
          embeddedImages: a.embeddedImageCount,
          geometryGpuBytes: a.geometryGpuBytes,
          textureVramBytes: a.textureVramBytes,
          isLegacyH1: a.isLegacyH1,
        };
        if (formalKeys.includes(k)) {
          meshBytes += a.byteLength;
          meshGeomGpuBytes += a.geometryGpuBytes;
          meshTexVramBytes += a.textureVramBytes;
          totalVerts += a.vertexCount;
          totalTris += a.triangleCount;
          activeMeshCount++;
        }
      }
      let extTexVram = 0;
      let extTexBytes = 0;
      [this.brushTexObj, this.checkerTexObj, this.planetLandObj, this.planetOceanObj].forEach((o) => {
        if (o) {
          extTexVram += o.vramBytes || 0;
          extTexBytes += o.byteLength || 0;
        }
      });
      const shadowVram = this.shadowSize ? this.shadowSize * this.shadowSize * 4 : 0;

      // Live WebGL handle count
      let liveBuffers = 0;
      let liveVaos = this._vaos.length;
      let liveTextures = this._textures.length;
      for (const a of Object.values(this._meshAssets)) {
        if (a && a.primitives && a.primitives.length > 0) {
          liveVaos += a.primitives.length;
          for (const p of a.primitives) liveBuffers += p.vbos.length + 1;
          liveTextures += a.embeddedImageCount + 4;
        }
      }
      if (this._customCowlAsset && this._customCowlAsset.primitives.length > 0) {
        liveVaos += this._customCowlAsset.primitives.length;
        for (const p of this._customCowlAsset.primitives) liveBuffers += p.vbos.length + 1;
        liveTextures += this._customCowlAsset.embeddedImageCount + 4;
      }
      const livePrograms = this._programs.length;
      const liveFbos = this._fbos.length;

      return {
        ready: this.ready,
        disposed: this.disposed,
        canvas: { width: this.canvas.width, height: this.canvas.height },
        rendererInfo: this.rendererInfo,
        loadTimingsMs: this.loadTimingsMs,
        lastDrawStats: this.lastDrawStats,
        formalAssetsSummary: {
          loadedMeshCount: activeMeshCount,
          totalFileBytes: meshBytes + extTexBytes,
          geometryGpuBytes: meshGeomGpuBytes,
          textureVramBytes: meshTexVramBytes + extTexVram + shadowVram,
          estimatedTotalGpuBytes: meshGeomGpuBytes + meshTexVramBytes + extTexVram + shadowVram,
          estimationBasis: 'VBO/IBO exact byteLength + decoded RGBA8 mipmap chain (w*h*4*1.334) + 2048x2048 DEPTH24 shadow map (16 MiB); note that embedded PNGs shared across separate GLBs are decoded per-GLB in this viewer (unpooled upper bound).',
          totalVerticesLoaded: totalVerts,
          totalTrianglesLoaded: totalTris,
        },
        meshBreakdown,
        gpuResources: {
          livePrograms,
          liveBuffers,
          liveVaos,
          liveTextures,
          liveFbos,
          totalLive: livePrograms + liveBuffers + liveVaos + liveTextures + liveFbos,
        },
      };
    }

    dispose() {
      if (this.disposed) return;
      this.disposed = true;
      this.ready = false;
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindVertexArray(null);
      gl.useProgram(null);

      for (const a of Object.values(this._meshAssets)) {
        if (a && typeof a.dispose === 'function') a.dispose();
      }
      this._meshAssets = {};
      if (this._customCowlAsset) {
        this._customCowlAsset.dispose();
        this._customCowlAsset = null;
      }
      for (const p of this._programs) gl.deleteProgram(p);
      for (const v of this._vaos) gl.deleteVertexArray(v);
      for (const t of this._textures) gl.deleteTexture(t);
      for (const f of this._fbos) gl.deleteFramebuffer(f);
      this._programs.length = 0;
      this._vaos.length = 0;
      this._textures.length = 0;
      this._fbos.length = 0;
      this._planetFbo = null;
      this._planetTex = null;
      this._planetCacheKey = '';
    }
  }

  global.H2AStationRenderer = H2AStationRenderer;
})(window);
