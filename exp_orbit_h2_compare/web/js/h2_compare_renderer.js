/**
 * Starfire 06 H2 Compare — Unified Real-3D WebGL2 Comparison Renderer
 *
 * Directly reuses 03 H2A's 3-pass real-3D pipeline (2048x2048 world-sun shadow map,
 * cached ray-sphere planet FBO + analytic depth prepass, formal PBR meshes + F1/F3 NPR)
 * while adding full 06 comparison capabilities:
 *   - Identical-station swapping across P, R_manual (same P mesh!), R_transfer (same P mesh!),
 *     G_cleaned (8,448-tri Hunyuan shell), and hidden cowl
 *   - All PBR read/write probes: UV checker, M/R swap, Normal OFF, H1 Legacy read mode,
 *     Uniform Clay (shape isolation), Solid Crimson replacement proof, and Depth-Tested Part Mask
 *   - Separate layer inspection (all | fixedOnly | ringOnly | shuttleOnly | planetOnly | cowlOnly)
 *   - 3 deliberate failure counterexamples: bugCamBWrongLight, bugCowlDoubleTranslate, bugOchreStaticFreeze
 *   - Exact resource handle tracking & zero-leak dispose() + 1x1 readPixels synchronous benchmarking
 */
(function (global) {
  'use strict';

  const DEG2RAD = Math.PI / 180.0;

  const QUAD_VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  const vec2 pos[4] = vec2[4](vec2(-1.0,-1.0), vec2(1.0,-1.0), vec2(-1.0,1.0), vec2(1.0,1.0));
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

  const INSPECT_CAMERAS = {
    fore_hub: {
      position_world_m: [62.0, 56.0, 230.0],
      target_world_m: [0.0, 0.0, 118.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 32.0,
      near_m: 4.0,
      far_m: 4000.0,
    },
    cowl_hero: {
      position_world_m: [-44.0, 22.0, 208.0],
      target_world_m: [0.0, 0.0, 142.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 36.0,
      near_m: 2.0,
      far_m: 4000.0,
    },
    cowl_side_rear: {
      position_world_m: [-62.0, 20.0, 82.0],
      target_world_m: [0.0, 0.0, 134.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 36.0,
      near_m: 2.0,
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
    ring_segment: {
      position_world_m: [48.0, 96.0, 152.0],
      target_world_m: [112.0, 52.0, 2.0],
      up_world: [0.0, 1.0, 0.0],
      vertical_fov_deg: 32.0,
      near_m: 4.0,
      far_m: 4000.0,
    },
  };

  // Exact H2A 03->07 baseline parameters (preserved verbatim for paired comparison!)
  const BASELINE_STATE = {
    cameraId: 'camera_A',
    inspectView: 'spec',       // 'spec' | 'fore_hub' | 'cowl_hero' | 'cowl_side_rear' | 'bore_entry' | 'ochre_panel' | 'ring_segment'
    sunPreset: 'sun_default',  // 'sun_default' | 'sun_relight_stress'
    habitat: 'land',           // 'land' | 'ocean'
    cargoInstalled: false,
    cowlCandidate: 'P',        // 'P' | 'R_manual' | 'R_transfer' | 'G_cleaned' | 'hidden'
    shaderMode: 'f3',          // 'neutral' | 'f1' | 'f3'
    f3Mode: 0,                 // 0=object_space, 1=isolated_stroke, 2=screen_locked_ce
    strokeStrength: 0.90,
    strokeScale: 0.026,
    normalStrength: 1.35,
    exposure: 1.00,
    diagMode: 0,               // 0=normal, 1=uv_checker, 2=swap_mr, 3=normal_off, 4=uniform_clay, 5=solid_replace, 6=part_mask
    clayScope: 'all',          // 'all' | 'cowl'
    layerFilter: 'all',        // 'all' | 'fixedOnly' | 'ringOnly' | 'shuttleOnly' | 'planetOnly' | 'cowlOnly'
    ringMode: 'full',          // 'full' | 'lod1' | 'hidden'
    forceShuttleOpaque: false,
    legacyShuttleFade: false,       // true = preserved old depthMask(false) bug as failure counterexample
    hideShuttleMainOnly: false,     // diagnostic: keep shuttle shadow in Pass 0, hide shuttle in Pass 2 for exact whole-blend reference
    forceH1LegacyOnCowl: false,
    bugCamBWrongLight: false,
    bugCowlDoubleTranslate: false,
    bugOchreStaticFreeze: false,
    timeSec: 0.0,
  };

  class H2CompareRenderer {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.opts = opts || {};
      this.shaderBaseUrl = this.opts.shaderBaseUrl || './shaders';
      this.h1BaseUrl = this.opts.h1BaseUrl || '../../exp_orbit_station_h1';
      this.repoBaseUrl = this.opts.repoBaseUrl || '../..';
      this.h2aBaseUrl = this.opts.h2aBaseUrl || '/_ref_h2a';
      this.h2bBaseUrl = this.opts.h2bBaseUrl || '/_ref_h2b';

      const gl = canvas.getContext('webgl2', {
        antialias: true,
        alpha: false,
        depth: true,
        stencil: true,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) throw new Error('H2CompareRenderer: WebGL2 unavailable');
      this.gl = gl;
      this.M = global.H1StationMath;
      this.L = global.H2CompareLoader;
      if (!this.M || !this.L) throw new Error('H2CompareRenderer: Missing H1StationMath or H2CompareLoader');

      this.extDebug = gl.getExtension('WEBGL_debug_renderer_info');
      this.extTimer = gl.getExtension('EXT_disjoint_timer_query_webgl2');

      this.disposed = false;
      this.ready = false;
      this.spec = null;
      this.cowlLocalToStationMat = this.M.mat4FromTranslation([0.0, 0.0, 126.0]);
      this.cowlDoubleTranslateMat = this.M.mat4FromTranslation([0.0, 0.0, 252.0]);

      this._programs = [];
      this._vaos = [];
      this._textures = [];
      this._fbos = [];
      this._meshAssets = {};
      this._overrideSets = {};
      this.availability = { P: false, R_manual: false, R_transfer: false, G_cleaned: false };
      this.initTimingMs = {};
      this.lastFrameStats = { draws: 0, tris: 0, shadowDraws: 0, mainDraws: 0 };

      this.state = { ...BASELINE_STATE };
    }

    _compile(type, src, label) {
      const gl = this.gl;
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        const log = gl.getShaderInfoLog(sh);
        gl.deleteShader(sh);
        throw new Error(`Shader compile failed (${label}): ${log}`);
      }
      return sh;
    }

    _link(vsSrc, fsSrc, label, uniformNames) {
      const gl = this.gl;
      const vs = this._compile(gl.VERTEX_SHADER, vsSrc, label + '.vert');
      const fs = this._compile(gl.FRAGMENT_SHADER, fsSrc, label + '.frag');
      const prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        const log = gl.getProgramInfoLog(prog);
        gl.deleteProgram(prog);
        throw new Error(`Program link failed (${label}): ${log}`);
      }
      const locs = {};
      for (const name of uniformNames) locs[name] = gl.getUniformLocation(prog, name);
      this._programs.push(prog);
      return { prog, locs };
    }

    async init() {
      const t0 = performance.now();
      const gl = this.gl;

      // 1. Load H1 exact station_spec.json
      const specResp = await fetch(`${this.h1BaseUrl}/station_spec.json`, { cache: 'no-cache' });
      this.spec = await specResp.json();

      // 2. Load & compile shaders
      const ts0 = performance.now();
      const fetchTxt = async (u) => {
        const r = await fetch(u, { cache: 'no-cache' });
        if (!r.ok) throw new Error(`Failed to fetch ${u}`);
        return r.text();
      };
      const [vertSrc, planetSrc, neutralSrc, f1Src, f3Src] = await Promise.all([
        fetchTxt(`${this.shaderBaseUrl}/station_common.vert.glsl`),
        fetchTxt(`${this.shaderBaseUrl}/planet_ray_sphere.frag.glsl`),
        fetchTxt(`${this.shaderBaseUrl}/neutral_pbr.frag.glsl`),
        fetchTxt(`${this.shaderBaseUrl}/f1_station_painterly.frag.glsl`),
        fetchTxt(`${this.shaderBaseUrl}/f3_station_brushstroke.frag.glsl`),
      ]);

      const commonU = [
        'uModel', 'uNormalMat', 'uViewProj', 'uLightViewProj',
        'uBaseColor', 'uMetalRough', 'uNormalMap', 'uEmissive', 'uCheckerTex', 'uShadowMap',
        'uHasEmissive', 'uHasShadowMap', 'uNormalStrength', 'uExposure', 'uObjectAlpha',
        'uBaseColorFactor', 'uMetallicFactor', 'uRoughnessFactor', 'uEmissiveFactor',
        'uDiagMode', 'uIsLegacyH1', 'uPartHighlight',
        'uCamPos', 'uSunDir', 'uSunColor', 'uSunIntensity',
        'uPlanetShineDir', 'uPlanetShineColor', 'uPlanetShineIntensity', 'uAmbientSpaceRgb',
      ];
      const f3U = commonU.concat(['uBrushTex', 'uStrokeStrength', 'uStrokeScale', 'uF3Mode', 'uObjectSpaceKind', 'uViewportSize']);

      this.progNeutral = this._link(vertSrc, neutralSrc, 'neutral_pbr', commonU);
      this.progF1 = this._link(vertSrc, f1Src, 'f1_painterly', commonU);
      this.progF3 = this._link(vertSrc, f3Src, 'f3_brushstroke', f3U);
      this.progShadow = this._link(SHADOW_VERT, SHADOW_FRAG, 'shadow_depth', ['uLightViewProj', 'uModel']);
      this.progShuttleDepth = this._link(vertSrc, SHADOW_FRAG, 'shuttle_depth_prepass', ['uViewProj', 'uModel']);
      this.progCopyTex = this._link(QUAD_VERT, COPY_TEX_FRAG, 'copy_tex', ['uTex']);
      this.progPlanetDepth = this._link(QUAD_VERT, PLANET_DEPTH_FRAG, 'planet_depth', [
        'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd', 'uAspect', 'uTanHalfFov', 'uPlanetCenter', 'uPlanetRadius', 'uViewProj',
      ]);
      this.progPlanet = this._link(QUAD_VERT, planetSrc, 'planet_ray_sphere', [
        'uAlbedoTex', 'uHasAlbedo', 'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd', 'uAspect', 'uTanHalfFov', 'uResolution',
        'uPlanetCenter', 'uPlanetRadius', 'uTime', 'uRotY', 'uTilt', 'uSunDirWorld', 'uIsOcean', 'uCityIntensity',
        'uAtmoHaloRgb', 'uRimRgb', 'uNightCityTint',
      ]);
      this.quadVao = gl.createVertexArray();
      this._vaos.push(this.quadVao);

      // Shadow map FBO (2048x2048 DEPTH_COMPONENT24)
      this.shadowSize = 2048;
      this.shadowDepthTex = gl.createTexture();
      this._textures.push(this.shadowDepthTex);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, this.shadowSize, this.shadowSize, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      this.shadowFbo = gl.createFramebuffer();
      this._fbos.push(this.shadowFbo);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowFbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, this.shadowDepthTex, 0);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      this.initTimingMs.shaders = Number((performance.now() - ts0).toFixed(1));

      // 3. Load shared textures (planet + checker + F3 brush)
      const tt0 = performance.now();
      const stTexBase = `${this.h2aBaseUrl}/exchange/station_v1/assets/textures`;
      const [pLand, pOcean, checker, brush] = await Promise.all([
        this.L.loadExternalTexture(gl, `${this.repoBaseUrl}/assets/maps/planet_albedo_land.webp`, { flipY: false, mipmaps: true, clamp: true }),
        this.L.loadExternalTexture(gl, `${this.repoBaseUrl}/assets/maps/planet_albedo_ocean.webp`, { flipY: false, mipmaps: true, clamp: true }),
        this.L.loadExternalTexture(gl, `${stTexBase}/diag_uv_checker_1024.png`, { flipY: false, mipmaps: true, clamp: false }),
        this.L.loadExternalTexture(gl, `${stTexBase}/f3_impasto_brush_512.png`, { flipY: false, mipmaps: true, clamp: false }),
      ]);
      this.planetLandObj = pLand;
      this.planetOceanObj = pOcean;
      this.checkerTexObj = checker;
      this.brushTexObj = brush;
      this._textures.push(pLand.tex, pOcean.tex, checker.tex, brush.tex);
      this.initTimingMs.sharedTextures = Number((performance.now() - tt0).toFixed(1));

      // 4. Load formal 03 station_v1 meshes + P cowl_v1
      const tm0 = performance.now();
      const stMeshBase = `${this.h2aBaseUrl}/exchange/station_v1/assets/meshes`;
      const [hub, ringFull, ringLod1, shuttle, cargoPod, cowlP] = await Promise.all([
        this.L.loadGlb(gl, `${stMeshBase}/hub_fixed_body_formal.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/habitat_ring_formal.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/habitat_ring_lod1.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/cargo_shuttle_formal.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/cargo_pod_formal.glb`),
        this.L.loadGlb(gl, `${this.h2aBaseUrl}/exchange/cowl_v1/cowl.glb`),
      ]);
      this._meshAssets.hub = hub;
      this._meshAssets.ring_full = ringFull;
      this._meshAssets.ring_lod1 = ringLod1;
      this._meshAssets.shuttle = shuttle;
      this._meshAssets.cargo_pod = cargoPod;
      this._meshAssets.cowl_P = cowlP;
      this.availability.P = true;

      // 5. Load 04 candidates_v1:
      //    - R_manual: STRICT same-mesh texture override set on cowl_P!
      //    - R_transfer (internal-only): STRICT same-mesh texture override set on cowl_P!
      //    - G_cleaned (internal-only): standalone 8,448-tri cleaned Hunyuan shell GLB
      const h2bCand = `${this.h2bBaseUrl}/exchange/candidates_v1`;
      try {
        this._overrideSets.R_manual = await this.L.loadMaterialOverrideSet(gl, {
          mat_cowl_ceramic: {
            baseColor: `${h2bCand}/r_manual_textures/r_manual_ceramic_baseColor.png`,
            metalRough: `${h2bCand}/r_manual_textures/r_manual_ceramic_metallicRoughness.png`,
            normal: `${h2bCand}/r_manual_textures/r_manual_ceramic_normal.png`,
          },
          mat_cowl_graphite: {
            baseColor: `${h2bCand}/r_manual_textures/r_manual_graphite_baseColor.png`,
            metalRough: `${h2bCand}/r_manual_textures/r_manual_graphite_metallicRoughness.png`,
            normal: `${h2bCand}/r_manual_textures/r_manual_graphite_normal.png`,
          },
        });
        this.availability.R_manual = true;
      } catch (e) {
        console.warn('R_manual textures unavailable:', e.message);
      }

      try {
        this._overrideSets.R_transfer = await this.L.loadMaterialOverrideSet(gl, {
          mat_cowl_ceramic: {
            baseColor: `${h2bCand}/r_transfer_textures/r_transfer_ceramic_baseColor.png`,
            metalRough: `${h2bCand}/r_transfer_textures/r_transfer_ceramic_metallicRoughness.png`,
            normal: `${h2bCand}/r_transfer_textures/r_transfer_ceramic_normal.png`,
          },
          mat_cowl_graphite: {
            baseColor: `${h2bCand}/r_transfer_textures/r_transfer_graphite_baseColor.png`,
            metalRough: `${h2bCand}/r_transfer_textures/r_transfer_graphite_metallicRoughness.png`,
            normal: `${h2bCand}/r_transfer_textures/r_transfer_graphite_normal.png`,
          },
        });
        this.availability.R_transfer = true;
      } catch (e) {
        console.warn('R_transfer internal-only textures unavailable:', e.message);
      }

      try {
        this._meshAssets.cowl_G = await this.L.loadGlb(gl, `${h2bCand}/G_cleaned.glb`);
        this.availability.G_cleaned = true;
      } catch (e) {
        console.warn('G_cleaned internal-only GLB unavailable:', e.message);
      }

      this.initTimingMs.meshesAndCandidates = Number((performance.now() - tm0).toFixed(1));
      this.initTimingMs.total = Number((performance.now() - t0).toFixed(1));
      this.ready = true;
    }

    resetBaseline() {
      this.state = { ...BASELINE_STATE };
    }

    setState(patch) {
      Object.assign(this.state, patch || {});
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
      return this.state.cameraId === 'camera_B' ? this.spec.cameras.camera_B : this.spec.cameras.camera_A;
    }

    _getLightingForPart(isStationaryPart) {
      const presets = this.spec.lighting.presets;
      let key = this.state.sunPreset === 'sun_relight_stress' ? 'sun_relight_stress' : 'sun_default';
      if (this.state.bugCamBWrongLight && isStationaryPart && this.state.cameraId === 'camera_B') {
        key = 'sun_default';
      }
      return presets[key] || presets.sun_default;
    }

    _collectRenderables(tSec) {
      const M = this.M;
      const idMat = M.mat4Identity();
      const ringAngle = this.state.bugOchreStaticFreeze ? 0.0 : M.evaluateRingAngle(this.spec, tSec);
      const ringMat = M.mat4FromRotationZ(ringAngle);
      const shuttleState = M.evaluateShuttleState(this.spec, tSec);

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

      const lf = this.state.layerFilter || 'all';
      const items = [];
      if (lf === 'planetOnly') {
        return { items, ringAngle, shuttleState, effShuttleAlpha: 0, effShuttleZ };
      }

      const cowlMat = this.state.bugCowlDoubleTranslate ? this.cowlDoubleTranslateMat : this.cowlLocalToStationMat;
      const pushCowl = () => {
        const c = this.state.cowlCandidate;
        if (c === 'hidden') return;
        if (c === 'G_cleaned' && this._meshAssets.cowl_G) {
          items.push({ key: 'cowl_G', asset: this._meshAssets.cowl_G, model: cowlMat, alpha: 1.0, stationary: true, objSpaceKind: 0, isCowl: true, overrides: null });
        } else if (c === 'R_manual' && this._overrideSets.R_manual) {
          items.push({ key: 'cowl_R_manual', asset: this._meshAssets.cowl_P, model: cowlMat, alpha: 1.0, stationary: true, objSpaceKind: 0, isCowl: true, overrides: this._overrideSets.R_manual.byMaterial });
        } else if (c === 'R_transfer' && this._overrideSets.R_transfer) {
          items.push({ key: 'cowl_R_transfer', asset: this._meshAssets.cowl_P, model: cowlMat, alpha: 1.0, stationary: true, objSpaceKind: 0, isCowl: true, overrides: this._overrideSets.R_transfer.byMaterial });
        } else if (this._meshAssets.cowl_P) {
          items.push({ key: 'cowl_P', asset: this._meshAssets.cowl_P, model: cowlMat, alpha: 1.0, stationary: true, objSpaceKind: 0, isCowl: true, overrides: null });
        }
      };

      if (lf === 'cowlOnly') {
        pushCowl();
        return { items, ringAngle, shuttleState, effShuttleAlpha: 0, effShuttleZ };
      }

      if (lf === 'all' || lf === 'fixedOnly') {
        items.push({ key: 'hub', asset: this._meshAssets.hub, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0, isCowl: false, overrides: null });
        pushCowl();
        if (this.state.cargoInstalled) {
          items.push({ key: 'cargo_pod', asset: this._meshAssets.cargo_pod, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0, isCowl: false, overrides: null });
        }
      }

      if ((lf === 'all' || lf === 'ringOnly') && this.state.ringMode !== 'hidden') {
        const ringKey = this.state.ringMode === 'lod1' ? 'ring_lod1' : 'ring_full';
        items.push({ key: ringKey, asset: this._meshAssets[ringKey], model: ringMat, alpha: 1.0, stationary: false, objSpaceKind: 1, isCowl: false, overrides: null });
      }

      if ((lf === 'all' || lf === 'shuttleOnly') && effShuttleAlpha > 0.002) {
        items.push({ key: 'shuttle', asset: this._meshAssets.shuttle, model: effShuttleMat, alpha: effShuttleAlpha, stationary: false, objSpaceKind: 0, isCowl: false, overrides: null });
      }

      return { items, ringAngle, shuttleState, effShuttleAlpha, effShuttleZ };
    }

    _drawAssetShadow(item, lightViewProj) {
      const gl = this.gl;
      const locs = this.progShadow.locs;
      gl.uniformMatrix4fv(locs.uLightViewProj, false, lightViewProj);
      let draws = 0;
      for (const p of item.asset.primitives) {
        const fullModel = this.L.mat4Mul(item.model, p.nodeMatrix);
        gl.uniformMatrix4fv(locs.uModel, false, fullModel);
        gl.bindVertexArray(p.vao);
        gl.drawElements(gl.TRIANGLES, p.indexCount, p.indexType, 0);
        draws++;
      }
      gl.bindVertexArray(null);
      return draws;
    }

    _drawAssetDepthPrepass(item, camProj) {
      const gl = this.gl;
      const locs = this.progShuttleDepth.locs;
      gl.uniformMatrix4fv(locs.uViewProj, false, camProj.viewProj);
      let draws = 0;
      let tris = 0;
      for (const p of item.asset.primitives) {
        const fullModel = this.L.mat4Mul(item.model, p.nodeMatrix);
        gl.uniformMatrix4fv(locs.uModel, false, fullModel);
        gl.bindVertexArray(p.vao);
        gl.drawElements(gl.TRIANGLES, p.indexCount, p.indexType, 0);
        draws++;
        tris += p.triangleCount;
      }
      gl.bindVertexArray(null);
      return { draws, tris };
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

      const effExposure = this.state.layerFilter === 'fixedOnly' ? 1.12 : this.state.exposure;
      gl.uniform1f(locs.uExposure, effExposure);
      gl.uniform1f(locs.uObjectAlpha, item.alpha);
      gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
      gl.uniform1f(locs.uHasShadowMap, 1.0);

      let effDiag = this.state.diagMode | 0;
      if (effDiag === 4 && this.state.clayScope === 'cowl' && !item.isCowl) {
        effDiag = 0;
      }
      gl.uniform1i(locs.uDiagMode, effDiag);
      const useLegacy = asset.isLegacyH1 || (item.isCowl && this.state.forceH1LegacyOnCowl);
      gl.uniform1i(locs.uIsLegacyH1, useLegacy ? 1 : 0);
      if (locs.uPartHighlight !== undefined) gl.uniform1f(locs.uPartHighlight, item.isCowl ? 1.0 : 0.0);

      if (locs.uStrokeStrength !== undefined) gl.uniform1f(locs.uStrokeStrength, this.state.strokeStrength);
      if (locs.uStrokeScale !== undefined) gl.uniform1f(locs.uStrokeScale, this.state.strokeScale);
      if (locs.uF3Mode !== undefined) gl.uniform1i(locs.uF3Mode, this.state.f3Mode | 0);
      if (locs.uObjectSpaceKind !== undefined) gl.uniform1i(locs.uObjectSpaceKind, item.objSpaceKind | 0);
      if (locs.uViewportSize !== undefined) gl.uniform2f(locs.uViewportSize, w, h);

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
      for (const p of asset.primitives) {
        const fullModel = this.L.mat4Mul(item.model, p.nodeMatrix);
        const normalMat = M.mat3NormalFromMat4(fullModel);
        gl.uniformMatrix4fv(locs.uModel, false, fullModel);
        gl.uniformMatrix3fv(locs.uNormalMat, false, normalMat);

        const ov = item.overrides && item.overrides[p.materialName];
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, (ov && ov.baseColorTex) ? ov.baseColorTex : p.baseColorTex);
        gl.uniform1i(locs.uBaseColor, 0);

        gl.activeTexture(gl.TEXTURE1);
        gl.bindTexture(gl.TEXTURE_2D, (ov && ov.metalRoughTex) ? ov.metalRoughTex : p.metalRoughTex);
        gl.uniform1i(locs.uMetalRough, 1);

        gl.activeTexture(gl.TEXTURE2);
        gl.bindTexture(gl.TEXTURE_2D, (ov && ov.normalTex) ? ov.normalTex : p.normalTex);
        gl.uniform1i(locs.uNormalMap, 2);

        gl.activeTexture(gl.TEXTURE3);
        gl.bindTexture(gl.TEXTURE_2D, (ov && ov.emissiveTex) ? ov.emissiveTex : p.emissiveTex);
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

      const { items, effShuttleAlpha } = this._collectRenderables(tSec);
      const globalLight = this._getLightingForPart(false);
      const fixedLight = this._getLightingForPart(true);
      const shadowSunDir = (this.state.bugCamBWrongLight && this.state.cameraId === 'camera_B')
        ? fixedLight.sun_dir_world
        : globalLight.sun_dir_world;
      const lightViewProj = buildLightViewProj(shadowSunDir, M);

      let shadowDraws = 0;
      let mainDraws = 0;
      let totalTris = 0;
      let shuttlePrepassDraws = 0;
      let shuttlePrepassTris = 0;
      let shuttleFadeMode = 'none';

      const isMaskPass = (this.state.diagMode | 0) === 6;
      const lf = this.state.layerFilter || 'all';
      const skipPlanet = isMaskPass || (lf !== 'all' && lf !== 'planetOnly');

      // Pass 0: Directional Shadow Map (skip in mask/planetOnly pass for speed)
      if (!isMaskPass && items.length > 0) {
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
        for (const item of items) {
          if (item.alpha >= 0.45) {
            shadowDraws += this._drawAssetShadow(item, lightViewProj);
          }
        }
        gl.colorMask(true, true, true, true);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      }

      // Pass 1: Background Planet + Analytic Depth Prepass (or clean dark/black backdrop for isolation/mask)
      gl.viewport(0, 0, w, h);
      gl.disable(gl.BLEND);
      gl.disable(gl.STENCIL_TEST);
      gl.stencilMask(0xFF);
      gl.clearStencil(0);
      gl.clearDepth(1.0);
      if (skipPlanet) {
        if (isMaskPass || lf === 'cowlOnly') {
          gl.clearColor(0.0, 0.0, 0.0, 1.0);
        } else {
          gl.clearColor(0.015, 0.020, 0.030, 1.0);
        }
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
      } else {
        gl.clearColor(0.008, 0.015, 0.036, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);

        const pl = this.spec.planet;
        const isOcean = this.state.habitat === 'ocean';
        const pCol = isOcean ? pl.ocean_mode_color_constraints : pl.land_mode_color_constraints;
        const albedoObj = isOcean ? this.planetOceanObj : this.planetLandObj;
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
          gl.disable(gl.CULL_FACE);
          gl.useProgram(this.progPlanet.prog);
          const L = this.progPlanet.locs;
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, albedoObj.tex);
          gl.uniform1i(L.uAlbedoTex, 0);
          gl.uniform1f(L.uHasAlbedo, 1.0);
          gl.uniform3fv(L.uCamPos, camProj.basis.eye);
          gl.uniform3fv(L.uCamRight, camProj.basis.right);
          gl.uniform3fv(L.uCamUp, camProj.basis.upOrtho);
          gl.uniform3fv(L.uCamFwd, camProj.basis.forward);
          gl.uniform1f(L.uAspect, aspect);
          gl.uniform1f(L.uTanHalfFov, tanHalfFov);
          gl.uniform2f(L.uResolution, w, h);
          gl.uniform3fv(L.uPlanetCenter, pl.center_world_m);
          gl.uniform1f(L.uPlanetRadius, pl.radius_world_m);
          gl.uniform1f(L.uTime, 0.0);
          gl.uniform1f(L.uRotY, rotY);
          gl.uniform1f(L.uTilt, pl.axial_tilt_rad);
          gl.uniform3fv(L.uSunDirWorld, globalLight.sun_dir_world);
          gl.uniform1f(L.uIsOcean, isOcean ? 1.0 : 0.0);
          gl.uniform1f(L.uCityIntensity, 1.15);
          gl.uniform3fv(L.uAtmoHaloRgb, pCol.atmo_halo_rgb);
          gl.uniform3fv(L.uRimRgb, pCol.rim_rgb);
          gl.uniform3fv(L.uNightCityTint, pCol.night_city_tint_rgb);
          gl.bindVertexArray(this.quadVao);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          gl.bindFramebuffer(gl.FRAMEBUFFER, null);
          this._planetCacheKey = planetKey;
          mainDraws++;
        }

        // Copy cached planet texture via fullscreen quad (WebGL2 MSAA-safe)
        gl.disable(gl.DEPTH_TEST);
        gl.disable(gl.CULL_FACE);
        gl.useProgram(this.progCopyTex.prog);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this._planetTex);
        gl.uniform1i(this.progCopyTex.locs.uTex, 0);
        gl.bindVertexArray(this.quadVao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        mainDraws++;

        // Analytic planet depth prepass
        if (items.length > 0) {
          gl.enable(gl.DEPTH_TEST);
          gl.depthMask(true);
          gl.depthFunc(gl.ALWAYS);
          gl.colorMask(false, false, false, false);
          gl.useProgram(this.progPlanetDepth.prog);
          const pd = this.progPlanetDepth.locs;
          gl.uniform3fv(pd.uCamPos, camProj.basis.eye);
          gl.uniform3fv(pd.uCamRight, camProj.basis.right);
          gl.uniform3fv(pd.uCamUp, camProj.basis.upOrtho);
          gl.uniform3fv(pd.uCamFwd, camProj.basis.forward);
          gl.uniform1f(pd.uAspect, aspect);
          gl.uniform1f(pd.uTanHalfFov, tanHalfFov);
          gl.uniform3fv(pd.uPlanetCenter, pl.center_world_m);
          gl.uniform1f(pd.uPlanetRadius, pl.radius_world_m);
          gl.uniformMatrix4fv(pd.uViewProj, false, camProj.viewProj);
          gl.bindVertexArray(this.quadVao);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          gl.colorMask(true, true, true, true);
          mainDraws++;
        }
      }

      // Pass 2: 3D Station Meshes
      if (items.length > 0) {
        const progObj = this.state.shaderMode === 'neutral'
          ? this.progNeutral
          : (this.state.shaderMode === 'f1' ? this.progF1 : this.progF3);

        gl.useProgram(progObj.prog);
        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LEQUAL);
        gl.enable(gl.CULL_FACE);
        gl.cullFace(gl.BACK);

        // Opaque first
        gl.disable(gl.BLEND);
        gl.depthMask(true);
        for (const item of items) {
          if (this.state.hideShuttleMainOnly && item.key === 'shuttle') continue;
          if (item.alpha >= 0.999) {
            if (item.key === 'shuttle') shuttleFadeMode = 'opaque';
            const r = this._drawAssetMain(progObj, item, camProj, lightViewProj, w, h);
            mainDraws += r.draws;
            totalTris += r.tris;
          }
        }

        // Fading shuttle second (0.002 < alpha < 0.999)
        const fadingItems = [];
        for (const item of items) {
          if (this.state.hideShuttleMainOnly && item.key === 'shuttle') continue;
          if (item.alpha > 0.002 && item.alpha < 0.999) fadingItems.push(item);
        }

        if (fadingItems.length > 0) {
          if (this.state.legacyShuttleFade) {
            // Preserved old broken implementation (failure counterexample):
            // disabling depth writes exposes interior octagonal hoops over closer hull & double-blends
            shuttleFadeMode = 'legacy_bug';
            gl.enable(gl.BLEND);
            gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
            gl.depthMask(false);
            for (const item of fadingItems) {
              const r = this._drawAssetMain(progObj, item, camProj, lightViewProj, w, h);
              mainDraws += r.draws;
              totalTris += r.tris;
            }
            gl.depthMask(true);
            gl.disable(gl.BLEND);
          } else {
            // FIXED: Shuttle-only Depth + Stencil Prepass -> Equal-Depth Single-Blend Pass
            // 1) Depth prepass (LESS) against station/planet depth writes ONLY closest visible outer shuttle surface
            //    and marks stencil=1 on pixels/MSAA samples where shuttle beats station occlusion.
            // 2) Equal-depth color pass (EQUAL) with stencil (EQUAL 1 -> ZERO) blends ONCE per pixel/sample,
            //    preventing internal cross-sections and eliminating coplanar double-blending while keeping MSAA.
            shuttleFadeMode = 'fixed_depth_stencil';
            gl.disable(gl.BLEND);
            gl.colorMask(false, false, false, false);
            gl.enable(gl.DEPTH_TEST);
            gl.depthMask(true);
            gl.depthFunc(gl.LESS);
            gl.enable(gl.STENCIL_TEST);
            gl.stencilMask(0xFF);
            gl.stencilFunc(gl.ALWAYS, 1, 0xFF);
            gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
            gl.useProgram(this.progShuttleDepth.prog);
            for (const item of fadingItems) {
              const rp = this._drawAssetDepthPrepass(item, camProj);
              shuttlePrepassDraws += rp.draws;
              shuttlePrepassTris += rp.tris;
              mainDraws += rp.draws;
              totalTris += rp.tris;
            }

            gl.colorMask(true, true, true, true);
            gl.enable(gl.BLEND);
            gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
            gl.depthMask(false);
            gl.depthFunc(gl.EQUAL);
            gl.stencilMask(0xFF);
            gl.stencilFunc(gl.EQUAL, 1, 0xFF);
            gl.stencilOp(gl.KEEP, gl.KEEP, gl.ZERO);
            gl.useProgram(progObj.prog);
            for (const item of fadingItems) {
              const r = this._drawAssetMain(progObj, item, camProj, lightViewProj, w, h);
              mainDraws += r.draws;
              totalTris += r.tris;
            }

            gl.disable(gl.STENCIL_TEST);
            gl.depthFunc(gl.LEQUAL);
            gl.depthMask(true);
            gl.disable(gl.BLEND);
          }
        }
      }

      this.lastFrameStats = {
        draws: shadowDraws + mainDraws,
        shadowDraws,
        mainDraws,
        shuttlePrepassDraws,
        shuttlePrepassTris,
        shuttleFadeMode,
        effShuttleAlpha: Number((effShuttleAlpha || 0).toFixed(6)),
        tris: totalTris,
        width: w,
        height: h,
      };
    }

    getTelemetryEnv() {
      const gl = this.gl;
      return {
        renderer: this.extDebug ? gl.getParameter(this.extDebug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
        vendor: this.extDebug ? gl.getParameter(this.extDebug.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR),
        webglVersion: gl.getParameter(gl.VERSION),
        canvasWidth: this.canvas.width,
        canvasHeight: this.canvas.height,
        hasTimerQuery: !!this.extTimer,
        userAgent: navigator.userAgent,
      };
    }

    benchmarkSync(frames = 20, advanceTime = true) {
      const gl = this.gl;
      const px = new Uint8Array(4);
      const tOrig = this.state.timeSec;
      // Warmup 3 frames
      for (let i = 0; i < 3; i++) {
        this.render(advanceTime ? ((tOrig + i * 0.1) % 10.0) : tOrig);
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      }
      const times = [];
      const tStart = performance.now();
      for (let i = 0; i < frames; i++) {
        const f0 = performance.now();
        this.render(advanceTime ? ((tOrig + i * (1.0 / 30.0)) % 10.0) : tOrig);
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        times.push(performance.now() - f0);
      }
      const totalMs = performance.now() - tStart;
      this.state.timeSec = tOrig;
      const sorted = [...times].sort((a, b) => a - b);
      const q = (p) => sorted[Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)))];
      const mean = times.reduce((a, b) => a + b, 0) / times.length;
      return {
        ...this.getTelemetryEnv(),
        frames,
        sampleDurationMs: Number(totalMs.toFixed(2)),
        syncMethod: '1x1 gl.readPixels barrier',
        p50Ms: Number(q(0.50).toFixed(2)),
        p95Ms: Number(q(0.95).toFixed(2)),
        meanMs: Number(mean.toFixed(2)),
        minMs: Number(sorted[0].toFixed(2)),
        maxMs: Number(sorted[sorted.length - 1].toFixed(2)),
        estFpsP50: Number((1000.0 / Math.max(0.01, q(0.50))).toFixed(2)),
        lastFrameStats: { ...this.lastFrameStats },
      };
    }

    getResourceStats() {
      let meshVaos = 0, meshBufs = 0, meshTex = 0, geomBytes = 0, texVramBytes = 0;
      for (const k of Object.keys(this._meshAssets)) {
        const a = this._meshAssets[k];
        if (!a) continue;
        const h = a.handleCounts();
        meshVaos += h.vaos;
        meshBufs += h.buffers;
        meshTex += h.textures;
        geomBytes += a.geometryGpuBytes;
        texVramBytes += a.textureVramBytes;
      }
      let ovTex = 0;
      for (const k of Object.keys(this._overrideSets)) {
        const o = this._overrideSets[k];
        if (!o) continue;
        ovTex += o.ownedTextures.length;
        texVramBytes += o.textureVramBytes;
      }
      const totalHandles = this._programs.length + this._vaos.length + this._textures.length + this._fbos.length + meshVaos + meshBufs + meshTex + ovTex;
      return {
        disposed: this.disposed,
        programs: this._programs.length,
        vaos: this._vaos.length + meshVaos,
        buffers: meshBufs,
        textures: this._textures.length + meshTex + ovTex,
        fbos: this._fbos.length,
        totalHandles,
        geometryGpuMB: Number((geomBytes / (1024 * 1024)).toFixed(2)),
        textureVramMB: Number((texVramBytes / (1024 * 1024)).toFixed(2)),
      };
    }

    dispose() {
      if (this.disposed) return;
      this.disposed = true;
      const gl = this.gl;
      for (const k of Object.keys(this._meshAssets)) {
        if (this._meshAssets[k]) this._meshAssets[k].dispose();
      }
      this._meshAssets = {};
      for (const k of Object.keys(this._overrideSets)) {
        if (this._overrideSets[k]) this._overrideSets[k].dispose();
      }
      this._overrideSets = {};
      for (const p of this._programs) gl.deleteProgram(p);
      for (const v of this._vaos) gl.deleteVertexArray(v);
      for (const t of this._textures) gl.deleteTexture(t);
      for (const f of this._fbos) gl.deleteFramebuffer(f);
      this._programs = [];
      this._vaos = [];
      this._textures = [];
      this._fbos = [];
      this._planetFbo = null;
      this._planetTex = null;
    }
  }

  global.H2CompareRenderer = H2CompareRenderer;
  global.H2_COMPARE_BASELINE_STATE = BASELINE_STATE;
})(window);
