/**
 * Starfire 05 H3b — Minimal P-Only WebGL2 Fore-Hub Material Bake Renderer
 *
 * Strictly derived from 04 H2 v2's H2CompareRenderer (commit d038e3a0a4):
 *   - Loads ONLY formal station_v1 + cowl_v1 (P) — ZERO H2B candidates (no R_manual / R_transfer / G_cleaned).
 *   - Preserves 04 v2's exact 3-pass render path & depth-stencil single-blend shuttle fade (legacyShuttleFade=false).
 *   - Adds strictly gated Fore-Hub Sample Zone layers (PID 101, 102, 22 non-emissive):
 *       * Tier A: All H3b layers OFF -> bit-identical to 04 P v2 (MAE = 0.0).
 *       * Tier B: uHubStructMap (object-space 4-band BVH AO, convex bevel, concave crease; light/view-independent).
 *       * Tier C: Tier B + uHubPaintMap (object-space transferable warm-gray ceramic + dry-brush from K sources).
 *       * Tier C0: uHubPaintMap only (ablation without B).
 *       * Deliberate Failure Counterexample: uHubFailMap (fixed sun_default direct/spec wrongly baked into hull).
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
  };

  // Exact 04 H2 v2 baseline parameters (verbatim)
  const BASELINE_STATE = {
    cameraId: 'camera_A',
    inspectView: 'spec',
    sunPreset: 'sun_default',
    habitat: 'land',
    cargoInstalled: false,
    f3Mode: 0,
    strokeStrength: 0.90,
    strokeScale: 0.026,
    normalStrength: 1.35,
    exposure: 1.00,
    diagMode: 0,          // 0=normal, 7=H3b sample-zone PID mask
    layerFilter: 'all',
    ringMode: 'full',
    legacyShuttleFade: false,
    // H3b independent additive toggles (all false => exact Tier A)
    enableB: false,
    enableC: false,
    failBakedSunSpec: false,
    hubBStrength: 1.0,
    hubCStrength: 1.0,
    timeSec: 3.5,
  };

  function makeDummyTex(gl, r, g, b, a) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([r, g, b, a]));
    gl.bindTexture(gl.TEXTURE_2D, null);
    return { tex, width: 1, height: 1, vramBytes: 4, isDummy: true };
  }

  async function loadAtlasTexture(gl, url, opts) {
    const resp = await fetch(url, { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${url}`);
    const blob = await resp.blob();
    const bitmap = await createImageBitmap(blob, { colorSpaceConversion: 'none' });
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, bitmap);
    const w = bitmap.width;
    const h = bitmap.height;
    bitmap.close();
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    const useMip = !!(opts && opts.mipmaps);
    let vramBytes = w * h * 4;
    if (useMip) {
      const maxLevel = (opts && typeof opts.maxLevel === 'number') ? opts.maxLevel : 3;
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, maxLevel);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      // Exact bytes for levels 0..maxLevel
      let mw = w, mh = h, total = 0;
      for (let lv = 0; lv <= maxLevel; lv++) {
        total += Math.max(1, mw) * Math.max(1, mh) * 4;
        mw >>= 1; mh >>= 1;
      }
      vramBytes = total;
    } else {
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    }
    gl.bindTexture(gl.TEXTURE_2D, null);
    return { tex, width: w, height: h, vramBytes, fileBytes: blob.size, isDummy: false };
  }

  class H3bHubRenderer {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.opts = opts || {};
      this.h3bShaderUrl = this.opts.h3bShaderUrl || './shaders/f3_h3b_hub.frag.glsl';
      this.v2ShaderBaseUrl = this.opts.v2ShaderBaseUrl || '../../exp_orbit_h2_compare/web/shaders';
      this.h1BaseUrl = this.opts.h1BaseUrl || '../../exp_orbit_station_h1';
      this.repoBaseUrl = this.opts.repoBaseUrl || '../..';
      this.h2aBaseUrl = this.opts.h2aBaseUrl || '../.pinned_inputs/exp_orbit_h2a';
      this.bakedBaseUrl = this.opts.bakedBaseUrl || '../assets/baked';

      const gl = canvas.getContext('webgl2', {
        antialias: true,
        alpha: false,
        depth: true,
        stencil: true,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) throw new Error('H3bHubRenderer: WebGL2 unavailable');
      this.gl = gl;
      this.M = global.H1StationMath;
      this.L = global.H2CompareLoader;
      if (!this.M || !this.L) throw new Error('H3bHubRenderer: Missing H1StationMath or H2CompareLoader');

      this.extDebug = gl.getExtension('WEBGL_debug_renderer_info');
      this.extTimer = gl.getExtension('EXT_disjoint_timer_query_webgl2');

      this.disposed = false;
      this.ready = false;
      this.spec = null;
      this.cowlLocalToStationMat = this.M.mat4FromTranslation([0.0, 0.0, 126.0]);

      this._programs = [];
      this._vaos = [];
      this._textures = [];
      this._fbos = [];
      this._meshAssets = {};
      this.bakedAssets = { structB: null, paintC: null, failSpec: null };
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

      // 2. Load & compile shaders (P-only F3 + H3b extension)
      const ts0 = performance.now();
      const fetchTxt = async (u) => {
        const r = await fetch(u, { cache: 'no-cache' });
        if (!r.ok) throw new Error(`Failed to fetch ${u}`);
        return r.text();
      };
      const [vertSrc, planetSrc, f3H3bSrc] = await Promise.all([
        fetchTxt(`${this.v2ShaderBaseUrl}/station_common.vert.glsl`),
        fetchTxt(`${this.v2ShaderBaseUrl}/planet_ray_sphere.frag.glsl`),
        fetchTxt(this.h3bShaderUrl),
      ]);

      const f3U = [
        'uModel', 'uNormalMat', 'uViewProj', 'uLightViewProj',
        'uBaseColor', 'uMetalRough', 'uNormalMap', 'uEmissive', 'uCheckerTex', 'uShadowMap', 'uBrushTex',
        'uHubStructMap', 'uHubPaintMap', 'uHubFailMap',
        'uHasEmissive', 'uHasShadowMap', 'uNormalStrength', 'uExposure', 'uObjectAlpha',
        'uBaseColorFactor', 'uMetallicFactor', 'uRoughnessFactor', 'uEmissiveFactor',
        'uDiagMode', 'uIsLegacyH1', 'uPartHighlight',
        'uStrokeStrength', 'uStrokeScale', 'uF3Mode', 'uObjectSpaceKind', 'uViewportSize',
        'uAllowSampleZone', 'uHubEnableB', 'uHubEnableC', 'uHubFailMode', 'uHubBStrength', 'uHubCStrength',
        'uCamPos', 'uSunDir', 'uSunColor', 'uSunIntensity',
        'uPlanetShineDir', 'uPlanetShineColor', 'uPlanetShineIntensity', 'uAmbientSpaceRgb',
      ];

      this.progF3 = this._link(vertSrc, f3H3bSrc, 'f3_h3b_hub', f3U);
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

      // 3. Load shared textures (identical to 04 v2)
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

      // 4. Load formal station_v1 meshes + P cowl_v1 ONLY (ZERO H2B candidates!)
      const tm0 = performance.now();
      const stMeshBase = `${this.h2aBaseUrl}/exchange/station_v1/assets/meshes`;
      const [hub, ringFull, shuttle, cargoPod, cowlP] = await Promise.all([
        this.L.loadGlb(gl, `${stMeshBase}/hub_fixed_body_formal.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/habitat_ring_formal.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/cargo_shuttle_formal.glb`),
        this.L.loadGlb(gl, `${stMeshBase}/cargo_pod_formal.glb`),
        this.L.loadGlb(gl, `${this.h2aBaseUrl}/exchange/cowl_v1/cowl.glb`),
      ]);
      this._meshAssets.hub = hub;
      this._meshAssets.ring_full = ringFull;
      this._meshAssets.shuttle = shuttle;
      this._meshAssets.cargo_pod = cargoPod;
      this._meshAssets.cowl_P = cowlP;
      this.initTimingMs.meshes = Number((performance.now() - tm0).toFixed(1));

      // 5. Load H3b Fore-Hub baked maps (graceful fallback to neutral 1x1 during pre-bake mask audit)
      const tb0 = performance.now();
      try {
        this.bakedAssets.structB = await loadAtlasTexture(gl, `${this.bakedBaseUrl}/hub_struct_B_1024.png`, { mipmaps: false });
      } catch (e) {
        this.bakedAssets.structB = makeDummyTex(gl, 255, 0, 0, 255);
      }
      try {
        this.bakedAssets.paintC = await loadAtlasTexture(gl, `${this.bakedBaseUrl}/hub_paint_C_1024.png`, { mipmaps: true, maxLevel: 3 });
      } catch (e) {
        this.bakedAssets.paintC = makeDummyTex(gl, 128, 128, 128, 128);
      }
      try {
        this.bakedAssets.failSpec = await loadAtlasTexture(gl, `${this.bakedBaseUrl}/hub_fail_baked_sun_spec_1024.png`, { mipmaps: false });
      } catch (e) {
        this.bakedAssets.failSpec = makeDummyTex(gl, 128, 128, 128, 255);
      }
      this._textures.push(this.bakedAssets.structB.tex, this.bakedAssets.paintC.tex, this.bakedAssets.failSpec.tex);
      this.initTimingMs.h3bBakedMaps = Number((performance.now() - tb0).toFixed(1));

      this.initTimingMs.total = Number((performance.now() - t0).toFixed(1));
      this.ready = true;
    }

    resetBaseline() {
      this.state = { ...BASELINE_STATE };
    }

    setState(patch) {
      Object.assign(this.state, patch || {});
    }

    setTier(tier) {
      if (tier === 'A') {
        this.setState({ enableB: false, enableC: false, failBakedSunSpec: false });
      } else if (tier === 'B') {
        this.setState({ enableB: true, enableC: false, failBakedSunSpec: false });
      } else if (tier === 'C') {
        this.setState({ enableB: true, enableC: true, failBakedSunSpec: false });
      } else if (tier === 'C0') {
        this.setState({ enableB: false, enableC: true, failBakedSunSpec: false });
      } else if (tier === 'FAIL') {
        this.setState({ enableB: false, enableC: false, failBakedSunSpec: true });
      }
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

    _getLighting() {
      const presets = this.spec.lighting.presets;
      const key = this.state.sunPreset === 'sun_relight_stress' ? 'sun_relight_stress' : 'sun_default';
      return presets[key] || presets.sun_default;
    }

    _collectRenderables(tSec) {
      const M = this.M;
      const idMat = M.mat4Identity();
      const ringAngle = M.evaluateRingAngle(this.spec, tSec);
      const ringMat = M.mat4FromRotationZ(ringAngle);
      const shuttleState = M.evaluateShuttleState(this.spec, tSec);
      const effShuttleAlpha = shuttleState.alpha;

      const lf = this.state.layerFilter || 'all';
      const items = [];
      if (lf === 'planetOnly') return { items, effShuttleAlpha: 0 };

      if (lf === 'all' || lf === 'fixedOnly') {
        items.push({ key: 'hub', asset: this._meshAssets.hub, model: idMat, alpha: 1.0, objSpaceKind: 0, isCowl: false, allowSampleZone: true });
        items.push({ key: 'cowl_P', asset: this._meshAssets.cowl_P, model: this.cowlLocalToStationMat, alpha: 1.0, objSpaceKind: 0, isCowl: true, allowSampleZone: true });
        if (this.state.cargoInstalled) {
          items.push({ key: 'cargo_pod', asset: this._meshAssets.cargo_pod, model: idMat, alpha: 1.0, objSpaceKind: 0, isCowl: false, allowSampleZone: false });
        }
      }
      if ((lf === 'all' || lf === 'ringOnly') && this.state.ringMode !== 'hidden') {
        items.push({ key: 'ring_full', asset: this._meshAssets.ring_full, model: ringMat, alpha: 1.0, objSpaceKind: 1, isCowl: false, allowSampleZone: false });
      }
      if ((lf === 'all' || lf === 'shuttleOnly') && effShuttleAlpha > 0.002) {
        items.push({ key: 'shuttle', asset: this._meshAssets.shuttle, model: shuttleState.modelMat, alpha: effShuttleAlpha, objSpaceKind: 0, isCowl: false, allowSampleZone: false });
      }
      return { items, effShuttleAlpha };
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
      let draws = 0, tris = 0;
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
      const light = this._getLighting();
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

      gl.uniform1f(locs.uExposure, this.state.exposure);
      gl.uniform1f(locs.uObjectAlpha, item.alpha);
      gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
      gl.uniform1f(locs.uHasShadowMap, 1.0);
      gl.uniform1i(locs.uDiagMode, this.state.diagMode | 0);
      gl.uniform1i(locs.uIsLegacyH1, 0);
      gl.uniform1f(locs.uPartHighlight, item.isCowl ? 1.0 : 0.0);

      gl.uniform1f(locs.uStrokeStrength, this.state.strokeStrength);
      gl.uniform1f(locs.uStrokeScale, this.state.strokeScale);
      gl.uniform1i(locs.uF3Mode, this.state.f3Mode | 0);
      gl.uniform1i(locs.uObjectSpaceKind, item.objSpaceKind | 0);
      gl.uniform2f(locs.uViewportSize, w, h);

      // Strictly gated H3b Fore-Hub uniforms
      gl.uniform1f(locs.uAllowSampleZone, item.allowSampleZone ? 1.0 : 0.0);
      gl.uniform1f(locs.uHubEnableB, this.state.enableB ? 1.0 : 0.0);
      gl.uniform1f(locs.uHubEnableC, this.state.enableC ? 1.0 : 0.0);
      gl.uniform1f(locs.uHubFailMode, this.state.failBakedSunSpec ? 1.0 : 0.0);
      gl.uniform1f(locs.uHubBStrength, this.state.hubBStrength);
      gl.uniform1f(locs.uHubCStrength, this.state.hubCStrength);

      gl.activeTexture(gl.TEXTURE4);
      gl.bindTexture(gl.TEXTURE_2D, this.checkerTexObj.tex);
      gl.uniform1i(locs.uCheckerTex, 4);

      gl.activeTexture(gl.TEXTURE5);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      gl.uniform1i(locs.uShadowMap, 5);

      gl.activeTexture(gl.TEXTURE6);
      gl.bindTexture(gl.TEXTURE_2D, this.brushTexObj.tex);
      gl.uniform1i(locs.uBrushTex, 6);

      gl.activeTexture(gl.TEXTURE7);
      gl.bindTexture(gl.TEXTURE_2D, this.bakedAssets.structB.tex);
      gl.uniform1i(locs.uHubStructMap, 7);

      gl.activeTexture(gl.TEXTURE8);
      gl.bindTexture(gl.TEXTURE_2D, this.bakedAssets.paintC.tex);
      gl.uniform1i(locs.uHubPaintMap, 8);

      gl.activeTexture(gl.TEXTURE9);
      gl.bindTexture(gl.TEXTURE_2D, this.bakedAssets.failSpec.tex);
      gl.uniform1i(locs.uHubFailMap, 9);

      let draws = 0, tris = 0;
      for (const p of asset.primitives) {
        const fullModel = this.L.mat4Mul(item.model, p.nodeMatrix);
        const normalMat = M.mat3NormalFromMat4(fullModel);
        gl.uniformMatrix4fv(locs.uModel, false, fullModel);
        gl.uniformMatrix3fv(locs.uNormalMat, false, normalMat);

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
        gl.uniform4fv(locs.uBaseColorFactor, p.baseColorFactor);
        gl.uniform1f(locs.uMetallicFactor, p.metallicFactor);
        gl.uniform1f(locs.uRoughnessFactor, p.roughnessFactor);
        gl.uniform3fv(locs.uEmissiveFactor, p.emissiveFactor);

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
      const globalLight = this._getLighting();
      const lightViewProj = buildLightViewProj(globalLight.sun_dir_world, M);

      let shadowDraws = 0, mainDraws = 0, totalTris = 0;
      let shuttleFadeMode = 'none';
      const isMaskPass = (this.state.diagMode | 0) === 6 || (this.state.diagMode | 0) === 7;
      const lf = this.state.layerFilter || 'all';
      const skipPlanet = isMaskPass || (lf !== 'all' && lf !== 'planetOnly');

      // Pass 0: Shadow Map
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
          if (item.alpha >= 0.45) shadowDraws += this._drawAssetShadow(item, lightViewProj);
        }
        gl.colorMask(true, true, true, true);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      }

      // Pass 1: Cached Planet + Analytic Depth Prepass
      gl.viewport(0, 0, w, h);
      gl.disable(gl.BLEND);
      gl.disable(gl.STENCIL_TEST);
      gl.stencilMask(0xFF);
      gl.clearStencil(0);
      gl.clearDepth(1.0);
      if (skipPlanet) {
        gl.clearColor(0.0, 0.0, 0.0, 1.0);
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

        gl.disable(gl.DEPTH_TEST);
        gl.disable(gl.CULL_FACE);
        gl.useProgram(this.progCopyTex.prog);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this._planetTex);
        gl.uniform1i(this.progCopyTex.locs.uTex, 0);
        gl.bindVertexArray(this.quadVao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        mainDraws++;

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

      // Pass 2: 3D Station Meshes (exact 04 v2 depth-stencil single-blend shuttle fade)
      if (items.length > 0) {
        gl.useProgram(this.progF3.prog);
        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LEQUAL);
        gl.enable(gl.CULL_FACE);
        gl.cullFace(gl.BACK);

        gl.disable(gl.BLEND);
        gl.depthMask(true);
        for (const item of items) {
          if (item.alpha >= 0.999) {
            if (item.key === 'shuttle') shuttleFadeMode = 'opaque';
            const r = this._drawAssetMain(this.progF3, item, camProj, lightViewProj, w, h);
            mainDraws += r.draws;
            totalTris += r.tris;
          }
        }

        const fadingItems = items.filter((item) => item.alpha > 0.002 && item.alpha < 0.999);
        if (fadingItems.length > 0) {
          if (this.state.legacyShuttleFade) {
            shuttleFadeMode = 'legacy_bug';
            gl.enable(gl.BLEND);
            gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
            gl.depthMask(false);
            for (const item of fadingItems) {
              const r = this._drawAssetMain(this.progF3, item, camProj, lightViewProj, w, h);
              mainDraws += r.draws;
              totalTris += r.tris;
            }
            gl.depthMask(true);
            gl.disable(gl.BLEND);
          } else {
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
            gl.useProgram(this.progF3.prog);
            for (const item of fadingItems) {
              const r = this._drawAssetMain(this.progF3, item, camProj, lightViewProj, w, h);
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
      let meshVaos = 0, meshBufs = 0, meshTex = 0, geomBytes = 0, baseTexVramBytes = 0;
      for (const k of Object.keys(this._meshAssets)) {
        const a = this._meshAssets[k];
        if (!a) continue;
        const h = a.handleCounts();
        meshVaos += h.vaos;
        meshBufs += h.buffers;
        meshTex += h.textures;
        geomBytes += a.geometryGpuBytes;
        baseTexVramBytes += a.textureVramBytes;
      }
      const structBBytes = (this.bakedAssets.structB && !this.bakedAssets.structB.isDummy) ? this.bakedAssets.structB.vramBytes : 0;
      const paintCBytes = (this.bakedAssets.paintC && !this.bakedAssets.paintC.isDummy) ? this.bakedAssets.paintC.vramBytes : 0;
      const failBytes = (this.bakedAssets.failSpec && !this.bakedAssets.failSpec.isDummy) ? this.bakedAssets.failSpec.vramBytes : 0;
      const totalHandles = this._programs.length + this._vaos.length + this._textures.length + this._fbos.length + meshVaos + meshBufs + meshTex;
      return {
        disposed: this.disposed,
        programs: this._programs.length,
        vaos: this._vaos.length + meshVaos,
        buffers: meshBufs,
        textures: this._textures.length + meshTex,
        fbos: this._fbos.length,
        totalHandles,
        geometryGpuMB: Number((geomBytes / (1024 * 1024)).toFixed(2)),
        baseMeshTextureVramMB: Number((baseTexVramBytes / (1024 * 1024)).toFixed(2)),
        h3bStructBVramMB: Number((structBBytes / (1024 * 1024)).toFixed(2)),
        h3bPaintCVramMB: Number((paintCBytes / (1024 * 1024)).toFixed(2)),
        h3bFailVramMB: Number((failBytes / (1024 * 1024)).toFixed(2)),
        h3bStructBFileBytes: (this.bakedAssets.structB && this.bakedAssets.structB.fileBytes) || 0,
        h3bPaintCFileBytes: (this.bakedAssets.paintC && this.bakedAssets.paintC.fileBytes) || 0,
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
      this.bakedAssets = { structB: null, paintC: null, failSpec: null };
    }
  }

  global.H3bHubRenderer = H3bHubRenderer;
  global.H3B_BASELINE_STATE = BASELINE_STATE;
})(window);
