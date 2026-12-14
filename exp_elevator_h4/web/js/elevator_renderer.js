/**
 * Starfire Experiment H4 (T8) — Orbital Space Elevator WebGL2 Real-3D Renderer
 *
 * Key engineering invariants:
 * - Strict lazy/on-demand prototype GPU cache (prototypeCache: Map<protoId, GlbAsset>).
 *   Baseline init loads ONLY the 7 active baseline prototypes; never preloads
 *   cladding_ochre_service_v1 or ce_coupling_ring_shrunk_bore.
 * - Zero resource retention on restore: when a prototype's live reference count drops to 0
 *   (and releaseUnusedPrototypes === true), asset.dispose() is called immediately and the
 *   cache entry is deleted.
 * - Exact assembly diffing on structural/kinematic state changes: tracks rebuiltNodeIds,
 *   addedNodeIds, removedNodeIds, unchangedNodeIds, reusedPrototypeIds,
 *   newlyDownloadedPrototypes, downloadDeltaBytes, releasedPrototypeIds, and opTimeMs.
 * - Real 3D 2048x2048 depth shadow map dynamically fitted to all active segments (including
 *   Change-1 seg_2 up to y=+96m), recomputed whenever sun, assembly, or climber t changes.
 * - Cached 3D ray-sphere planet background FBO + analytic planet depth prepass (so the
 *   continuous tether descends behind the planetary limb with exact 3D depth occlusion).
 * - Identical exposure (1.08), lighting uniforms, and shadow map across f1 / f3 / f3_closeup_auto.
 * - Single-trip playback policy [0, 10.0]s with arrived hold [9.2, 10.0]s and ZERO end-frame teleport.
 * - Exact 3D ray-AABB picking (pickAtScreen) against live world-transformed GLB bounds.
 * - Full zero-leak dispose() and 1x1 gl.readPixels synchronous benchmarkSync().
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

  const BASELINE_STATE = {
    numSegments: 2,
    claddingOverrides: {},
    startY: -28.0,
    targetStopY: 28.0,
    t: 0.0,
    playing: false,
    ceShrunkRingBore: false,
    ceMisalignedRail: false,
    releaseUnusedPrototypes: true,

    camera: 'cam_hero_oblique',
    shadingMode: 'f3', // 'clay' | 'f1' | 'f3' | 'f3_closeup_auto'
    sunPreset: 'sun_default', // 'sun_default' | 'sun_relight_stress'
    diagMode: 0, // 0=normal, 1=uv_checker, 2=swap_mr, 3=normal_off, 4=uniform_clay, 5=solid_replace, 6=part_mask
    exposure: 1.08,
    normalStrength: 1.25,
    strokeStrength: 0.72,
    strokeScaleOverride: null,
    f3Mode: 0, // 0=object_space, 1=isolated_stroke_debug, 2=screen_locked_ce
    highlightPartId: null,
    faultHighlightEnabled: true,
  };

  function cloneCladdingOverrides(obj) {
    const out = {};
    if (!obj || typeof obj !== 'object') return out;
    for (const k of Object.keys(obj)) {
      if (obj[k]) out[k] = String(obj[k]);
    }
    return out;
  }

  function claddingOverridesEqual(a, b) {
    const ka = Object.keys(a || {});
    const kb = Object.keys(b || {});
    if (ka.length !== kb.length) return false;
    for (let i = 0; i < ka.length; i++) {
      const k = ka[i];
      if (a[k] !== b[k]) return false;
    }
    return true;
  }

  function mat4AlmostEqual(a, b, eps) {
    if (!a || !b || a.length !== 16 || b.length !== 16) return false;
    const tol = eps || 1e-5;
    for (let i = 0; i < 16; i++) {
      if (Math.abs(a[i] - b[i]) > tol) return false;
    }
    return true;
  }

  /**
   * General 4x4 column-major matrix inversion for exact ray-AABB picking on arbitrary
   * rigid, tilted, or scaled instance transforms.
   */
  function mat4Invert(m) {
    const out = new Float32Array(16);
    const a00 = m[0], a01 = m[1], a02 = m[2], a03 = m[3];
    const a10 = m[4], a11 = m[5], a12 = m[6], a13 = m[7];
    const a20 = m[8], a21 = m[9], a22 = m[10], a23 = m[11];
    const a30 = m[12], a31 = m[13], a32 = m[14], a33 = m[15];

    const b00 = a00 * a11 - a01 * a10;
    const b01 = a00 * a12 - a02 * a10;
    const b02 = a00 * a13 - a03 * a10;
    const b03 = a01 * a12 - a02 * a11;
    const b04 = a01 * a13 - a03 * a11;
    const b05 = a02 * a13 - a03 * a12;
    const b06 = a20 * a31 - a21 * a30;
    const b07 = a20 * a32 - a22 * a30;
    const b08 = a20 * a33 - a23 * a30;
    const b09 = a21 * a32 - a22 * a31;
    const b10 = a21 * a33 - a23 * a31;
    const b11 = a22 * a33 - a23 * a32;

    let det = b00 * b11 - b01 * b10 + b02 * b09 + b03 * b08 - b04 * b07 + b05 * b06;
    if (Math.abs(det) < 1e-12) return null;
    det = 1.0 / det;

    out[0] = (a11 * b11 - a12 * b10 + a13 * b09) * det;
    out[1] = (a02 * b10 - a01 * b11 - a03 * b09) * det;
    out[2] = (a31 * b05 - a32 * b04 + a33 * b03) * det;
    out[3] = (a22 * b04 - a21 * b05 - a23 * b03) * det;
    out[4] = (a12 * b08 - a10 * b11 - a13 * b07) * det;
    out[5] = (a00 * b11 - a02 * b08 + a03 * b07) * det;
    out[6] = (a32 * b02 - a30 * b05 - a33 * b01) * det;
    out[7] = (a20 * b05 - a22 * b02 + a23 * b01) * det;
    out[8] = (a10 * b10 - a11 * b08 + a13 * b06) * det;
    out[9] = (a01 * b08 - a00 * b10 - a03 * b06) * det;
    out[10] = (a30 * b04 - a31 * b02 + a33 * b00) * det;
    out[11] = (a21 * b02 - a20 * b04 - a23 * b00) * det;
    out[12] = (a11 * b07 - a10 * b09 - a12 * b06) * det;
    out[13] = (a00 * b09 - a01 * b07 + a02 * b06) * det;
    out[14] = (a31 * b01 - a30 * b03 - a32 * b00) * det;
    out[15] = (a20 * b03 - a21 * b01 + a22 * b00) * det;
    return out;
  }

  /**
   * Slab intersection test for ray P(t) = ro + t * rd against axis-aligned box [bmin, bmax].
   * Returns hit distance t >= 0 or null if no intersection.
   */
  function rayAabbSlab(ro, rd, bmin, bmax) {
    let tmin = -Infinity;
    let tmax = Infinity;
    for (let k = 0; k < 3; k++) {
      const o = ro[k];
      const d = rd[k];
      const mn = bmin[k];
      const mx = bmax[k];
      if (Math.abs(d) < 1e-12) {
        if (o < mn || o > mx) return null;
      } else {
        const inv = 1.0 / d;
        let t1 = (mn - o) * inv;
        let t2 = (mx - o) * inv;
        if (t1 > t2) {
          const tmp = t1;
          t1 = t2;
          t2 = tmp;
        }
        if (t1 > tmin) tmin = t1;
        if (t2 < tmax) tmax = t2;
        if (tmin > tmax) return null;
      }
    }
    if (tmax < 0.0) return null;
    return tmin >= 0.0 ? tmin : tmax;
  }

  function getPartGroupId(inst) {
    if (!inst) return 1;
    if (inst.isTether) return 0;
    if (inst.isSegmentCore) return 1;
    if (inst.isCladding) return 2;
    if (inst.isRing) return 3;
    if (inst.isClimber) {
      if (inst.climberPart === 'roller') return 5;
      if (inst.climberPart === 'brake') return 6;
      return 4;
    }
    return 1;
  }

  function getPartGroupName(groupId) {
    switch (groupId) {
      case 0: return 'tether';
      case 1: return 'segment_core';
      case 2: return 'cladding';
      case 3: return 'ring';
      case 4: return 'climber_body';
      case 5: return 'climber_roller';
      case 6: return 'climber_brake';
      default: return 'unknown';
    }
  }

  function normalizeShadingMode(mode) {
    if (mode === 'clay' || mode === 'neutral') return 'clay';
    if (mode === 'f1') return 'f1';
    if (mode === 'f3_closeup_auto') return 'f3_closeup_auto';
    return 'f3';
  }

  function clampNum(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  class ElevatorRenderer {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.opts = opts || {};
      this.specUrl = this.opts.specUrl || '../elevator_spec.json';
      this.shaderBaseUrl = this.opts.shaderBaseUrl || './shaders';
      this.assetBaseUrl = this.opts.assetBaseUrl || '..';

      const gl = canvas.getContext('webgl2', {
        antialias: true,
        alpha: false,
        depth: true,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) {
        throw new Error('ElevatorRenderer: WebGL2 context unavailable');
      }
      this.gl = gl;
      this.M = global.ElevatorMath;
      this.L = global.ElevatorLoader;
      if (!this.M || !this.L) {
        throw new Error('ElevatorRenderer: Missing ElevatorMath or ElevatorLoader');
      }

      this.extDebug = gl.getExtension('WEBGL_debug_renderer_info');
      this.extTimer = gl.getExtension('EXT_disjoint_timer_query_webgl2');

      this.ready = false;
      this.disposed = false;
      this.spec = null;

      // Strict lazy/on-demand prototype GPU cache: Map<protoId, GlbAsset>
      this.prototypeCache = new Map();
      this._pendingLoads = new Map();

      // Owned WebGL resources for exact handle accounting & zero-leak dispose()
      this._programs = [];
      this._vaos = [];
      this._ownedTextures = [];
      this._sharedTexObjs = [];
      this._fbos = [];
      this._rbos = [];

      // Shadow map & planet FBO state
      this.shadowSize = 2048;
      this.shadowDepthTex = null;
      this.shadowFbo = null;
      this._shadowDirty = true;
      this._lastShadowKey = '';
      this._lastLightViewProj = this.M.mat4Identity();

      this._planetFbo = null;
      this._planetTex = null;
      this._planetFboW = 0;
      this._planetFboH = 0;
      this._planetCacheKey = '';

      // Assembly & playback state
      this.state = this._createBaselineStateCopy();
      this.assembly = null;
      this.tripController = null;
      this._assemblyVersion = 0;
      this._currentEval = null;
      this._currentInstances = [];
      this._lastCamProj = null;
      this.lastChangeDiff = null;
      this.lastFrameTelemetry = null;
      this.initTimingMs = {};

      // Interactive camera orbit/zoom override on top of active preset
      this._orbitOverride = {
        active: false,
        dYawRad: 0.0,
        dPitchRad: 0.0,
        zoomScale: 1.0,
      };
      this._customCameraOverride = null;

      // rAF loop tracking
      this._rafId = 0;
      this._activeRafCount = 0;
      this._lastRafTs = 0;
      this._onFrameCallbacks = new Set();

      // Serialization lock for async setState calls
      this._stateOpSeq = 0;
      this._stateQueue = Promise.resolve();
    }

    _createBaselineStateCopy() {
      return {
        ...BASELINE_STATE,
        claddingOverrides: {},
      };
    }

    _resolveAssetUrl(relPath) {
      if (!relPath) return '';
      if (/^(https?:)?\/\//.test(relPath) || relPath.startsWith('../') || relPath.startsWith('/')) {
        return relPath;
      }
      const clean = relPath.startsWith('./') ? relPath.slice(2) : relPath;
      return `${this.assetBaseUrl.replace(/\/+$/, '')}/${clean}`;
    }

    _compileShader(type, src, label) {
      const gl = this.gl;
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        const log = gl.getShaderInfoLog(sh) || 'unknown compile error';
        gl.deleteShader(sh);
        throw new Error(`Shader compile failed (${label}): ${log}`);
      }
      return sh;
    }

    _linkProgram(vsSrc, fsSrc, label, uniformNames) {
      const gl = this.gl;
      const vs = this._compileShader(gl.VERTEX_SHADER, vsSrc, label + '.vert');
      const fs = this._compileShader(gl.FRAGMENT_SHADER, fsSrc, label + '.frag');
      const prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        const log = gl.getProgramInfoLog(prog) || 'unknown link error';
        gl.deleteProgram(prog);
        throw new Error(`Program link failed (${label}): ${log}`);
      }
      const locs = {};
      for (let i = 0; i < uniformNames.length; i++) {
        const name = uniformNames[i];
        locs[name] = gl.getUniformLocation(prog, name);
      }
      this._programs.push(prog);
      return { prog, locs, label };
    }

    async _fetchText(url) {
      const resp = await fetch(url, { cache: 'no-cache' });
      if (!resp.ok) {
        throw new Error(`ElevatorRenderer: Failed to fetch ${url} (HTTP ${resp.status})`);
      }
      return resp.text();
    }

    async init() {
      if (this.disposed) throw new Error('ElevatorRenderer: Cannot init disposed renderer');
      const t0 = performance.now();
      const gl = this.gl;

      // 1. Load elevator_spec.json
      const specResp = await fetch(this.specUrl, { cache: 'no-cache' });
      if (!specResp.ok) {
        throw new Error(`ElevatorRenderer: Failed to load spec ${this.specUrl} (HTTP ${specResp.status})`);
      }
      this.spec = await specResp.json();

      // 2. Load and compile shaders
      const ts0 = performance.now();
      const [vertSrc, planetSrc, claySrc, f1Src, f3Src] = await Promise.all([
        this._fetchText(`${this.shaderBaseUrl}/elevator_common.vert.glsl`),
        this._fetchText(`${this.shaderBaseUrl}/planet_ray_sphere.frag.glsl`),
        this._fetchText(`${this.shaderBaseUrl}/clay_neutral.frag.glsl`),
        this._fetchText(`${this.shaderBaseUrl}/f1_elevator_painterly.frag.glsl`),
        this._fetchText(`${this.shaderBaseUrl}/f3_elevator_brushstroke.frag.glsl`),
      ]);

      const clayUniforms = [
        'uModel', 'uNormalMat', 'uViewProj', 'uLightViewProj',
        'uShadowMap', 'uHasShadowMap', 'uExposure', 'uObjectAlpha',
        'uDiagMode', 'uPartHighlight', 'uPartGroup', 'uFaultHighlight',
        'uCamPos', 'uSunDir', 'uSunColor', 'uSunIntensity',
        'uPlanetShineDir', 'uPlanetShineColor', 'uPlanetShineIntensity', 'uAmbientSpaceRgb',
      ];

      const f1Uniforms = [
        'uModel', 'uNormalMat', 'uViewProj', 'uLightViewProj',
        'uBaseColor', 'uMetalRough', 'uNormalMap', 'uEmissive', 'uCheckerTex', 'uShadowMap',
        'uHasEmissive', 'uHasShadowMap', 'uNormalStrength', 'uExposure', 'uObjectAlpha',
        'uBaseColorFactor', 'uMetallicFactor', 'uRoughnessFactor', 'uEmissiveFactor',
        'uDiagMode', 'uPartHighlight', 'uPartGroup', 'uFaultHighlight',
        'uCamPos', 'uSunDir', 'uSunColor', 'uSunIntensity',
        'uPlanetShineDir', 'uPlanetShineColor', 'uPlanetShineIntensity', 'uAmbientSpaceRgb',
      ];

      const f3Uniforms = f1Uniforms.concat([
        'uBrushTex', 'uStrokeStrength', 'uStrokeScale',
        'uF3Mode', 'uCloseupAutoFade', 'uViewportSize',
      ]);

      this.progClay = this._linkProgram(vertSrc, claySrc, 'clay_neutral', clayUniforms);
      this.progF1 = this._linkProgram(vertSrc, f1Src, 'f1_elevator_painterly', f1Uniforms);
      this.progF3 = this._linkProgram(vertSrc, f3Src, 'f3_elevator_brushstroke', f3Uniforms);
      this.progShadow = this._linkProgram(SHADOW_VERT, SHADOW_FRAG, 'shadow_depth', ['uLightViewProj', 'uModel']);
      this.progCopyTex = this._linkProgram(QUAD_VERT, COPY_TEX_FRAG, 'copy_tex', ['uTex']);
      this.progPlanetDepth = this._linkProgram(QUAD_VERT, PLANET_DEPTH_FRAG, 'planet_depth', [
        'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
        'uAspect', 'uTanHalfFov', 'uPlanetCenter', 'uPlanetRadius', 'uViewProj',
      ]);
      this.progPlanet = this._linkProgram(QUAD_VERT, planetSrc, 'planet_ray_sphere', [
        'uAlbedoTex', 'uHasAlbedo',
        'uCamPos', 'uCamRight', 'uCamUp', 'uCamFwd',
        'uAspect', 'uTanHalfFov', 'uResolution',
        'uPlanetCenter', 'uPlanetRadius', 'uTime', 'uRotY', 'uTilt',
        'uSunDirWorld', 'uIsOcean', 'uCityIntensity',
        'uAtmoHaloRgb', 'uRimRgb', 'uNightCityTint',
      ]);

      this.quadVao = gl.createVertexArray();
      this._vaos.push(this.quadVao);

      // 3. Create 2048x2048 depth-only shadow map FBO
      this.shadowDepthTex = gl.createTexture();
      this._ownedTextures.push(this.shadowDepthTex);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      gl.texImage2D(
        gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24,
        this.shadowSize, this.shadowSize, 0,
        gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null
      );
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.bindTexture(gl.TEXTURE_2D, null);

      this.shadowFbo = gl.createFramebuffer();
      this._fbos.push(this.shadowFbo);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowFbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, this.shadowDepthTex, 0);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
      const fbStatus = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      if (fbStatus !== gl.FRAMEBUFFER_COMPLETE) {
        throw new Error(`ElevatorRenderer: Shadow FBO incomplete (0x${fbStatus.toString(16)})`);
      }
      this.initTimingMs.shaders = Number((performance.now() - ts0).toFixed(1));

      // 4. Load shared textures (planet albedo, F3 impasto brush, diagnostic UV checker)
      const tt0 = performance.now();
      const planetAlbedoUrl = this._resolveAssetUrl(
        (this.spec.planet && this.spec.planet.albedo_land_local_url) || './assets/textures/planet_albedo_land.webp'
      );
      const brushUrl = this._resolveAssetUrl('./assets/textures/f3_impasto_brush_512.png');
      const checkerUrl = this._resolveAssetUrl('./assets/textures/diag_uv_checker_1024.png');

      const [planetLandObj, brushTexObj, checkerTexObj] = await Promise.all([
        this.L.loadExternalTexture(gl, planetAlbedoUrl, { flipY: false, mipmaps: true, clamp: true }),
        this.L.loadExternalTexture(gl, brushUrl, { flipY: false, mipmaps: true, clamp: false }),
        this.L.loadExternalTexture(gl, checkerUrl, { flipY: false, mipmaps: true, clamp: false }),
      ]);
      this.planetLandObj = planetLandObj;
      this.brushTexObj = brushTexObj;
      this.checkerTexObj = checkerTexObj;
      this._sharedTexObjs = [planetLandObj, brushTexObj, checkerTexObj];
      this.initTimingMs.sharedTextures = Number((performance.now() - tt0).toFixed(1));

      // 5. Build baseline assembly and STRICTLY lazy-load ONLY the 7 baseline prototypes
      const tm0 = performance.now();
      await this._syncAssemblyAndCache(false);
      this.initTimingMs.baselinePrototypes = Number((performance.now() - tm0).toFixed(1));

      this.ready = true;
      this.renderFrame(this.state.t);
      this.initTimingMs.total = Number((performance.now() - t0).toFixed(1));
      return this.lastFrameTelemetry;
    }

    onFrame(cb) {
      if (typeof cb === 'function') this._onFrameCallbacks.add(cb);
      return () => this._onFrameCallbacks.delete(cb);
    }

    _notifyFrame(telemetry) {
      for (const cb of this._onFrameCallbacks) {
        try {
          cb(telemetry);
        } catch (err) {
          console.error('ElevatorRenderer onFrame listener error:', err);
        }
      }
    }

    getState() {
      return {
        ...this.state,
        claddingOverrides: cloneCladdingOverrides(this.state.claddingOverrides),
        orbitActive: this._orbitOverride.active,
      };
    }

    _buildAssemblyConfigFromState() {
      return {
        numSegments: this.state.numSegments,
        claddingOverrides: cloneCladdingOverrides(this.state.claddingOverrides),
        startY: this.state.startY,
        targetStopY: this.state.targetStopY,
        ceShrunkRingBore: this.state.ceShrunkRingBore,
        ceMisalignedRail: this.state.ceMisalignedRail,
        tSec: this.state.t,
      };
    }

    async _ensurePrototypeLoaded(protoId, glbUrl) {
      if (this.prototypeCache.has(protoId)) {
        return { asset: this.prototypeCache.get(protoId), downloaded: false };
      }
      if (this._pendingLoads.has(protoId)) {
        const asset = await this._pendingLoads.get(protoId);
        return { asset, downloaded: false };
      }
      const resolvedUrl = this._resolveAssetUrl(glbUrl);
      const loadPromise = this.L.loadGlb(this.gl, resolvedUrl).then((asset) => {
        this._pendingLoads.delete(protoId);
        if (this.disposed) {
          asset.dispose();
          return null;
        }
        this.prototypeCache.set(protoId, asset);
        return asset;
      }, (err) => {
        this._pendingLoads.delete(protoId);
        throw err;
      });
      this._pendingLoads.set(protoId, loadPromise);
      const asset = await loadPromise;
      return { asset, downloaded: true };
    }

    /**
     * Rebuilds the assembly from current state, diffs old vs new instances,
     * lazily fetches only missing prototypes, and immediately disposes any
     * zero-reference prototypes when releaseUnusedPrototypes is enabled.
     */
    async _syncAssemblyAndCache(preserveTimeInController) {
      const tOp0 = performance.now();
      const oldInstances = this._currentInstances ? this._currentInstances.slice() : [];
      const oldById = new Map();
      for (let i = 0; i < oldInstances.length; i++) {
        oldById.set(oldInstances[i].id, oldInstances[i]);
      }

      const cfg = this._buildAssemblyConfigFromState();
      const newAssembly = this.M.buildAssembly(this.spec, cfg);
      const evalT = clampNum(this.state.t, 0.0, newAssembly.trip.duration_s);
      const newEval = this.M.evaluateAssemblyAt(newAssembly, evalT);
      const newInstances = newEval.instances;
      const newById = new Map();
      for (let i = 0; i < newInstances.length; i++) {
        newById.set(newInstances[i].id, newInstances[i]);
      }

      // Compute exact node diff (comparing id, prototype, modelMat)
      const addedNodeIds = [];
      const removedNodeIds = [];
      const modifiedNodeIds = [];
      const unchangedNodeIds = [];

      for (let i = 0; i < newInstances.length; i++) {
        const n = newInstances[i];
        const o = oldById.get(n.id);
        if (!o) {
          addedNodeIds.push(n.id);
        } else if (o.prototype !== n.prototype || !mat4AlmostEqual(o.modelMat, n.modelMat, 1e-5)) {
          modifiedNodeIds.push(n.id);
        } else {
          unchangedNodeIds.push(n.id);
        }
      }

      for (let i = 0; i < oldInstances.length; i++) {
        const o = oldInstances[i];
        if (!newById.has(o.id)) {
          removedNodeIds.push(o.id);
        }
      }

      const rebuiltNodeIds = modifiedNodeIds.concat(addedNodeIds);

      // Collect unique prototypes required by new assembly and ref counts
      const neededProtoUrls = new Map();
      const refCounts = new Map();
      for (let i = 0; i < newInstances.length; i++) {
        const inst = newInstances[i];
        refCounts.set(inst.prototype, (refCounts.get(inst.prototype) || 0) + 1);
        if (!neededProtoUrls.has(inst.prototype)) {
          neededProtoUrls.set(inst.prototype, inst.glbFile);
        }
      }

      const preExistingCacheIds = new Set(this.prototypeCache.keys());
      const reusedPrototypeIds = [];
      const addedOrModifiedReusedPrototypeIds = [];
      const toDownload = [];

      for (const [protoId, glbFile] of neededProtoUrls.entries()) {
        if (preExistingCacheIds.has(protoId)) {
          reusedPrototypeIds.push(protoId);
        } else {
          toDownload.push({ protoId, glbFile });
        }
      }

      const rebuiltSet = new Set(rebuiltNodeIds);
      const addedReusedSet = new Set();
      for (let i = 0; i < newInstances.length; i++) {
        const inst = newInstances[i];
        if (rebuiltSet.has(inst.id) && preExistingCacheIds.has(inst.prototype)) {
          addedReusedSet.add(inst.prototype);
        }
      }
      for (const pid of addedReusedSet) addedOrModifiedReusedPrototypeIds.push(pid);

      // Lazily fetch missing prototypes in parallel
      const newlyDownloadedPrototypes = [];
      let downloadDeltaBytes = 0;
      if (toDownload.length > 0) {
        const loaded = await Promise.all(
          toDownload.map((item) => this._ensurePrototypeLoaded(item.protoId, item.glbFile))
        );
        for (let i = 0; i < loaded.length; i++) {
          const res = loaded[i];
          if (res && res.asset) {
            newlyDownloadedPrototypes.push(toDownload[i].protoId);
            downloadDeltaBytes += res.asset.byteLength || 0;
          }
        }
      }

      if (this.disposed) return null;

      // Zero resource retention: immediately dispose and purge any 0-reference prototypes
      const releasedPrototypeIds = [];
      let releasedGpuBytes = 0;
      if (this.state.releaseUnusedPrototypes) {
        for (const [protoId, asset] of Array.from(this.prototypeCache.entries())) {
          if (!refCounts.has(protoId) || refCounts.get(protoId) === 0) {
            releasedGpuBytes += asset.gpuBytes || 0;
            asset.dispose();
            this.prototypeCache.delete(protoId);
            releasedPrototypeIds.push(protoId);
          }
        }
      }

      this.assembly = newAssembly;
      this._assemblyVersion++;
      this._currentEval = newEval;
      this._currentInstances = newInstances;
      this.state.t = newEval.t;

      if (!this.tripController) {
        this.tripController = this.M.createTripController(newAssembly.trip, {
          initialT: evalT,
          playing: this.state.playing,
        });
      } else {
        this.tripController.setProfile(newAssembly.trip, {
          preserveTime: preserveTimeInController !== false,
          autoplay: this.state.playing,
        });
        this.tripController.scrubTo(evalT);
        if (this.state.playing) {
          this.tripController.play();
        } else {
          this.tripController.pause();
        }
      }

      this._shadowDirty = true;

      const opTimeMs = Number((performance.now() - tOp0).toFixed(3));
      this.lastChangeDiff = {
        assemblyVersion: this._assemblyVersion,
        rebuiltNodeIds,
        modifiedNodeIds,
        addedNodeIds,
        removedNodeIds,
        unchangedNodeIds,
        reusedPrototypeIds,
        addedOrModifiedReusedPrototypeIds,
        newlyDownloadedPrototypes,
        downloadDeltaBytes,
        releasedPrototypeIds,
        releasedGpuBytes,
        livePrototypeCount: this.prototypeCache.size,
        liveInstanceCount: newInstances.length,
        opTimeMs,
      };

      return this.lastChangeDiff;
    }

    async setState(patch) {
      if (this.disposed) throw new Error('ElevatorRenderer: Cannot setState on disposed renderer');
      const op = this._stateQueue.then(() => this._applyStateInternal(patch || {}));
      this._stateQueue = op.catch(() => {});
      return op;
    }

    async applyState(patch) {
      return this.setState(patch);
    }

    async _applyStateInternal(patch) {
      if (this.disposed) return null;
      const prev = this.state;

      // Track whether structural/kinematic assembly needs rebuilding (D-principle: inspection never mutates build state!)
      let assemblyDirty = false;
      let timeExplicitlyPatched = false;

      if (typeof patch.numSegments === 'number' && isFinite(patch.numSegments)) {
        const ns = Math.max(1, Math.floor(patch.numSegments));
        if (ns !== prev.numSegments) {
          this.state.numSegments = ns;
          assemblyDirty = true;
        }
      }

      if (patch.claddingOverrides && typeof patch.claddingOverrides === 'object') {
        const nextClad = cloneCladdingOverrides(patch.claddingOverrides);
        if (!claddingOverridesEqual(nextClad, prev.claddingOverrides)) {
          this.state.claddingOverrides = nextClad;
          assemblyDirty = true;
        }
      }

      if (typeof patch.startY === 'number' && isFinite(patch.startY)) {
        if (Math.abs(patch.startY - prev.startY) > 1e-9) {
          this.state.startY = patch.startY;
          assemblyDirty = true;
        }
      }

      if (typeof patch.targetStopY === 'number' && isFinite(patch.targetStopY)) {
        if (Math.abs(patch.targetStopY - prev.targetStopY) > 1e-9) {
          this.state.targetStopY = patch.targetStopY;
          assemblyDirty = true;
        }
      }

      if (typeof patch.ceShrunkRingBore === 'boolean') {
        if (patch.ceShrunkRingBore !== prev.ceShrunkRingBore) {
          this.state.ceShrunkRingBore = patch.ceShrunkRingBore;
          assemblyDirty = true;
        }
      }

      if (typeof patch.ceMisalignedRail === 'boolean') {
        if (patch.ceMisalignedRail !== prev.ceMisalignedRail) {
          this.state.ceMisalignedRail = patch.ceMisalignedRail;
          assemblyDirty = true;
        }
      }

      if (typeof patch.releaseUnusedPrototypes === 'boolean') {
        if (patch.releaseUnusedPrototypes !== prev.releaseUnusedPrototypes) {
          this.state.releaseUnusedPrototypes = patch.releaseUnusedPrototypes;
          if (patch.releaseUnusedPrototypes) assemblyDirty = true;
        }
      }

      // Time (t or alias timeSec)
      const nextT = (typeof patch.t === 'number' && isFinite(patch.t))
        ? patch.t
        : ((typeof patch.timeSec === 'number' && isFinite(patch.timeSec)) ? patch.timeSec : null);
      if (nextT !== null) {
        const dur = this.assembly ? this.assembly.trip.duration_s : 10.0;
        this.state.t = clampNum(nextT, 0.0, dur);
        timeExplicitlyPatched = true;
        if (this.tripController) {
          this.tripController.scrubTo(this.state.t);
        }
      }

      // Camera preset (camera or alias cameraId)
      const nextCam = patch.camera || patch.cameraId;
      if (typeof nextCam === 'string' && nextCam.length > 0) {
        this.state.camera = nextCam;
        this.resetCameraOrbit();
      }

      // Shading mode (shadingMode or aliases mode / shaderMode)
      const nextMode = patch.shadingMode || patch.shaderMode || patch.mode;
      if (typeof nextMode === 'string' && nextMode.length > 0) {
        this.state.shadingMode = normalizeShadingMode(nextMode);
      }

      // Lighting preset
      if (typeof patch.sunPreset === 'string' && patch.sunPreset.length > 0) {
        if (patch.sunPreset !== prev.sunPreset) {
          this.state.sunPreset = patch.sunPreset;
          this._shadowDirty = true;
        }
      }

      if (typeof patch.diagMode === 'number' && isFinite(patch.diagMode)) {
        this.state.diagMode = patch.diagMode | 0;
      }

      if (typeof patch.exposure === 'number' && isFinite(patch.exposure)) {
        this.state.exposure = patch.exposure;
      }

      if (typeof patch.normalStrength === 'number' && isFinite(patch.normalStrength)) {
        this.state.normalStrength = patch.normalStrength;
      }

      if (typeof patch.strokeStrength === 'number' && isFinite(patch.strokeStrength)) {
        this.state.strokeStrength = patch.strokeStrength;
      }

      if (patch.strokeScaleOverride !== undefined) {
        this.state.strokeScaleOverride = (typeof patch.strokeScaleOverride === 'number' && patch.strokeScaleOverride > 0)
          ? patch.strokeScaleOverride
          : null;
      }

      if (typeof patch.f3Mode === 'number' && isFinite(patch.f3Mode)) {
        this.state.f3Mode = patch.f3Mode | 0;
      }

      if (patch.highlightPartId !== undefined) {
        this.state.highlightPartId = patch.highlightPartId ? String(patch.highlightPartId) : null;
      }

      if (typeof patch.faultHighlightEnabled === 'boolean') {
        this.state.faultHighlightEnabled = patch.faultHighlightEnabled;
      }

      // Width/height resize convenience
      if (typeof patch.width === 'number' && typeof patch.height === 'number') {
        this.resize(patch.width | 0, patch.height | 0);
      }

      if (assemblyDirty || !this.assembly) {
        await this._syncAssemblyAndCache(!timeExplicitlyPatched);
      }

      if (typeof patch.playing === 'boolean') {
        if (patch.playing) {
          this._startPlaybackLoop();
        } else {
          this._stopPlaybackLoop();
        }
      }

      if (this.disposed) return null;
      if (patch._skipRender) {
        return this.lastFrameTelemetry;
      }
      return this.renderFrame(this.state.t);
    }

    async resetBaseline() {
      if (this.disposed) throw new Error('ElevatorRenderer: Cannot resetBaseline on disposed renderer');
      const op = this._stateQueue.then(async () => {
        this._stopPlaybackLoop();
        this.resetCameraOrbit();
        this.state = this._createBaselineStateCopy();
        this._shadowDirty = true;
        await this._syncAssemblyAndCache(false);
        if (this.disposed) return null;
        return this.renderFrame(0.0);
      });
      this._stateQueue = op.catch(() => {});
      return op;
    }

    resize(w, h) {
      const nw = Math.max(1, Math.floor(w));
      const nh = Math.max(1, Math.floor(h));
      if (this.canvas.width !== nw || this.canvas.height !== nh) {
        this.canvas.width = nw;
        this.canvas.height = nh;
      }
    }

    // -----------------------------------------------------------------------
    // Playback Controls (Single-Trip Policy — ZERO End-Frame Teleport)
    // -----------------------------------------------------------------------

    _startPlaybackLoop() {
      if (this.disposed || !this.tripController) return;
      const st = this.tripController.play();
      this.state.playing = st.playing;
      if (!st.playing) {
        // Already at t = 10.0 arrival hold: never wrap or teleport to 0!
        this._stopPlaybackLoop();
        return;
      }
      if (!this._rafId) {
        this._lastRafTs = 0;
        this._activeRafCount = 1;
        this._rafId = global.requestAnimationFrame((ts) => this._rafTick(ts));
      }
    }

    _stopPlaybackLoop() {
      if (this._rafId) {
        global.cancelAnimationFrame(this._rafId);
        this._rafId = 0;
      }
      this._activeRafCount = 0;
      this._lastRafTs = 0;
      this.state.playing = false;
      if (this.tripController) {
        this.tripController.pause();
      }
    }

    _rafTick(ts) {
      if (this.disposed || !this.state.playing || !this.tripController) {
        this._rafId = 0;
        this._activeRafCount = 0;
        return;
      }
      let dt = 0.0;
      if (this._lastRafTs > 0) {
        dt = Math.min(0.1, Math.max(0.0, (ts - this._lastRafTs) / 1000.0));
      }
      this._lastRafTs = ts;

      const ev = this.tripController.step(dt);
      const st = this.tripController.getState();
      this.state.t = ev.t;
      this.state.playing = st.playing;

      this.renderFrame(this.state.t);

      if (this.state.playing && !this.disposed) {
        this._rafId = global.requestAnimationFrame((nextTs) => this._rafTick(nextTs));
      } else {
        this._rafId = 0;
        this._activeRafCount = 0;
      }
    }

    play() {
      if (this.disposed || !this.ready) return this.lastFrameTelemetry;
      this._startPlaybackLoop();
      return this.renderFrame(this.state.t);
    }

    pause() {
      this._stopPlaybackLoop();
      if (this.ready && !this.disposed) {
        return this.renderFrame(this.state.t);
      }
      return this.lastFrameTelemetry;
    }

    scrubTo(tSec) {
      if (this.disposed || !this.ready) return null;
      const dur = this.assembly ? this.assembly.trip.duration_s : 10.0;
      const clamped = clampNum(typeof tSec === 'number' && isFinite(tSec) ? tSec : 0.0, 0.0, dur);
      this.state.t = clamped;
      if (this.tripController) {
        this.tripController.scrubTo(clamped);
      }
      return this.renderFrame(clamped);
    }

    resetTrip(opts) {
      if (this.disposed || !this.ready) return null;
      const autoplay = Boolean(opts && opts.autoplay);
      this._stopPlaybackLoop();
      this.state.t = 0.0;
      if (this.tripController) {
        this.tripController.resetTrip({ autoplay });
      }
      const tel = this.renderFrame(0.0);
      if (autoplay) {
        this._startPlaybackLoop();
      }
      return tel;
    }

    // -----------------------------------------------------------------------
    // Interactive Camera Orbit / Zoom Override
    // -----------------------------------------------------------------------

    resetCameraOrbit() {
      this._orbitOverride.active = false;
      this._orbitOverride.dYawRad = 0.0;
      this._orbitOverride.dPitchRad = 0.0;
      this._orbitOverride.zoomScale = 1.0;
      this._customCameraOverride = null;
    }

    orbitBy(dxPx, dyPx) {
      if (this.disposed || !this.ready) return null;
      this._orbitOverride.active = true;
      this._orbitOverride.dYawRad -= dxPx * 0.0065;
      this._orbitOverride.dPitchRad = clampNum(this._orbitOverride.dPitchRad + dyPx * 0.0055, -1.35, 1.35);
      return this.renderFrame(this.state.t);
    }

    zoomBy(wheelDeltaY) {
      if (this.disposed || !this.ready) return null;
      this._orbitOverride.active = true;
      const factor = Math.exp(wheelDeltaY * 0.0012);
      this._orbitOverride.zoomScale = clampNum(this._orbitOverride.zoomScale * factor, 0.25, 3.5);
      return this.renderFrame(this.state.t);
    }

    setCameraOverride(camSpec) {
      this._customCameraOverride = camSpec ? { ...camSpec } : null;
      if (this.ready && !this.disposed) {
        return this.renderFrame(this.state.t);
      }
      return null;
    }

    _resolveActiveCamera(climberY) {
      if (this._customCameraOverride) {
        return this._customCameraOverride;
      }
      const presets = (this.spec && this.spec.cameras && this.spec.cameras.presets) || {};
      const basePreset = presets[this.state.camera] || presets.cam_hero_oblique;
      const resolved = this.M.resolveCameraForClimber(basePreset, climberY);

      if (!this._orbitOverride.active) {
        return resolved;
      }

      const eye = resolved.position_world_m || [112.0, 34.0, 172.0];
      const target = resolved.target_world_m || [0.0, 14.0, 0.0];
      const rel = this.M.vec3Sub(eye, target);
      const r0 = Math.max(1e-3, this.M.vec3Len(rel));
      const baseYaw = Math.atan2(rel[0], rel[2]);
      const basePitch = Math.asin(clampNum(rel[1] / r0, -0.999, 0.999));

      const r = r0 * this._orbitOverride.zoomScale;
      const yaw = baseYaw + this._orbitOverride.dYawRad;
      const pitch = clampNum(basePitch + this._orbitOverride.dPitchRad, -1.48, 1.48);
      const cosP = Math.cos(pitch);
      const newEye = [
        target[0] + r * cosP * Math.sin(yaw),
        target[1] + r * Math.sin(pitch),
        target[2] + r * cosP * Math.cos(yaw),
      ];

      return {
        ...resolved,
        position_world_m: newEye,
        target_world_m: [target[0], target[1], target[2]],
      };
    }

    _getActiveLighting() {
      const presets = (this.spec && this.spec.lighting && this.spec.lighting.presets) || {};
      const key = this.state.sunPreset === 'sun_relight_stress' ? 'sun_relight_stress' : 'sun_default';
      return presets[key] || presets.sun_default;
    }

    /**
     * Dynamically fits directional shadow frustum to all active elevator segments
     * (covering seg_0..seg_N including Change-1 seg_2 up to y=+96m and CE2 tilted seg_1).
     */
    _computeDynamicLightViewProj(sunDirWorld) {
      const M = this.M;
      const boundsY = (this.assembly && this.assembly.railBoundsY) ? this.assembly.railBoundsY : [-48.0, 48.0];
      const minY = boundsY[0] - 8.0;
      const maxY = boundsY[1] + 8.0;
      const centerY = 0.5 * (minY + maxY);
      const extXZ = 18.0;

      const L = M.vec3Normalize(sunDirWorld || [0.780146, 0.340064, 0.525098]);
      const target = [0.0, centerY, 0.0];
      const distance = 240.0;
      const up = Math.abs(L[1]) < 0.92 ? [0.0, 1.0, 0.0] : [0.0, 0.0, 1.0];
      const eye = M.vec3Add(target, M.vec3Scale(L, distance));
      const basis = M.getCameraBasis({ eye, target, up });

      let minLx = Infinity, maxLx = -Infinity;
      let minLy = Infinity, maxLy = -Infinity;
      let minLz = Infinity, maxLz = -Infinity;

      const xs = [-extXZ, extXZ];
      const ys = [minY, maxY];
      const zs = [-extXZ, extXZ];
      for (let ix = 0; ix < 2; ix++) {
        for (let iy = 0; iy < 2; iy++) {
          for (let iz = 0; iz < 2; iz++) {
            const rel = M.vec3Sub([xs[ix], ys[iy], zs[iz]], eye);
            const lx = M.vec3Dot(rel, basis.right);
            const ly = M.vec3Dot(rel, basis.upOrtho);
            const lz = M.vec3Dot(rel, basis.forward);
            if (lx < minLx) minLx = lx;
            if (lx > maxLx) maxLx = lx;
            if (ly < minLy) minLy = ly;
            if (ly > maxLy) maxLy = ly;
            if (lz < minLz) minLz = lz;
            if (lz > maxLz) maxLz = lz;
          }
        }
      }

      const padXY = 5.0;
      const padZ = 24.0;
      const near = Math.max(8.0, minLz - padZ);
      const far = Math.max(near + 60.0, maxLz + padZ);

      const res = M.buildLightViewProj(L, {
        target,
        left: minLx - padXY,
        right: maxLx + padXY,
        bottom: minLy - padXY,
        top: maxLy + padXY,
        distance,
        near,
        far,
        up,
      });
      return res.viewProj;
    }

    _drawShadowPass(instances, lightViewProj) {
      const gl = this.gl;
      const locs = this.progShadow.locs;
      let draws = 0;

      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowFbo);
      gl.viewport(0, 0, this.shadowSize, this.shadowSize);
      gl.colorMask(false, false, false, false);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.enable(gl.CULL_FACE);
      gl.cullFace(gl.BACK);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(2.0, 4.0);
      gl.clearDepth(1.0);
      gl.clear(gl.DEPTH_BUFFER_BIT);

      gl.useProgram(this.progShadow.prog);
      gl.uniformMatrix4fv(locs.uLightViewProj, false, lightViewProj);

      for (let i = 0; i < instances.length; i++) {
        const inst = instances[i];
        const asset = this.prototypeCache.get(inst.prototype);
        if (!asset) continue;
        for (let pi = 0; pi < asset.primitives.length; pi++) {
          const p = asset.primitives[pi];
          const fullModel = this.L.mat4Mul(inst.modelMat, p.nodeMatrix);
          gl.uniformMatrix4fv(locs.uModel, false, fullModel);
          if (p.doubleSided) {
            gl.disable(gl.CULL_FACE);
          } else {
            gl.enable(gl.CULL_FACE);
            gl.cullFace(gl.BACK);
          }
          gl.bindVertexArray(p.vao);
          if (p.indexBuffer && p.indexCount > 0) {
            gl.drawElements(p.mode !== undefined ? p.mode : gl.TRIANGLES, p.indexCount, p.indexType, 0);
          } else {
            gl.drawArrays(p.mode !== undefined ? p.mode : gl.TRIANGLES, 0, p.vertexCount);
          }
          draws++;
        }
      }

      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindVertexArray(null);
      gl.colorMask(true, true, true, true);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return draws;
    }

    _ensurePlanetFbo(w, h) {
      const gl = this.gl;
      if (this._planetFbo && this._planetFboW === w && this._planetFboH === h) {
        return;
      }
      if (this._planetFbo) {
        gl.deleteFramebuffer(this._planetFbo);
        this._fbos = this._fbos.filter((f) => f !== this._planetFbo);
        this._planetFbo = null;
      }
      if (this._planetTex) {
        gl.deleteTexture(this._planetTex);
        this._ownedTextures = this._ownedTextures.filter((t) => t !== this._planetTex);
        this._planetTex = null;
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
      this._ownedTextures.push(pt);
      this._fbos.push(pf);
    }

    _drawPlanetBackgroundAndDepth(camProj, light, w, h) {
      const gl = this.gl;
      const pl = this.spec.planet;
      const pCol = pl.land_mode_color_constraints;
      const aspect = camProj.aspect;
      const tanHalfFov = Math.tan(camProj.vfovDeg * DEG2RAD * 0.5);
      const eye = camProj.basis.eye;
      const tgt = camProj.basis.target;
      const sun = light.sun_dir_world;

      const planetKey = [
        w, h,
        eye[0].toFixed(4), eye[1].toFixed(4), eye[2].toFixed(4),
        tgt[0].toFixed(4), tgt[1].toFixed(4), tgt[2].toFixed(4),
        camProj.vfovDeg.toFixed(4),
        sun[0].toFixed(5), sun[1].toFixed(5), sun[2].toFixed(5),
      ].join('|');

      this._ensurePlanetFbo(w, h);
      let draws = 0;

      if (this._planetCacheKey !== planetKey) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, this._planetFbo);
        gl.viewport(0, 0, w, h);
        gl.disable(gl.DEPTH_TEST);
        gl.disable(gl.CULL_FACE);
        gl.disable(gl.BLEND);

        gl.useProgram(this.progPlanet.prog);
        const L = this.progPlanet.locs;
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this.planetLandObj.tex);
        if (L.uAlbedoTex !== null) gl.uniform1i(L.uAlbedoTex, 0);
        if (L.uHasAlbedo !== null) gl.uniform1f(L.uHasAlbedo, 1.0);
        if (L.uCamPos !== null) gl.uniform3fv(L.uCamPos, eye);
        if (L.uCamRight !== null) gl.uniform3fv(L.uCamRight, camProj.basis.right);
        if (L.uCamUp !== null) gl.uniform3fv(L.uCamUp, camProj.basis.upOrtho);
        if (L.uCamFwd !== null) gl.uniform3fv(L.uCamFwd, camProj.basis.forward);
        if (L.uAspect !== null) gl.uniform1f(L.uAspect, aspect);
        if (L.uTanHalfFov !== null) gl.uniform1f(L.uTanHalfFov, tanHalfFov);
        if (L.uResolution !== null) gl.uniform2f(L.uResolution, w, h);
        if (L.uPlanetCenter !== null) gl.uniform3fv(L.uPlanetCenter, pl.center_world_m);
        if (L.uPlanetRadius !== null) gl.uniform1f(L.uPlanetRadius, pl.radius_world_m);
        if (L.uTime !== null) gl.uniform1f(L.uTime, 0.0);
        if (L.uRotY !== null) gl.uniform1f(L.uRotY, pl.rot_y_fixed_rad);
        if (L.uTilt !== null) gl.uniform1f(L.uTilt, pl.axial_tilt_rad);
        if (L.uSunDirWorld !== null) gl.uniform3fv(L.uSunDirWorld, sun);
        if (L.uIsOcean !== null) gl.uniform1f(L.uIsOcean, 0.0);
        if (L.uCityIntensity !== null) gl.uniform1f(L.uCityIntensity, 1.15);
        if (L.uAtmoHaloRgb !== null) gl.uniform3fv(L.uAtmoHaloRgb, pCol.atmo_halo_rgb);
        if (L.uRimRgb !== null) gl.uniform3fv(L.uRimRgb, pCol.rim_rgb);
        if (L.uNightCityTint !== null) gl.uniform3fv(L.uNightCityTint, pCol.night_city_tint_rgb);

        gl.bindVertexArray(this.quadVao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        this._planetCacheKey = planetKey;
        draws++;
      }

      // Copy cached planet background onto default framebuffer
      gl.viewport(0, 0, w, h);
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);
      gl.useProgram(this.progCopyTex.prog);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this._planetTex);
      if (this.progCopyTex.locs.uTex !== null) gl.uniform1i(this.progCopyTex.locs.uTex, 0);
      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      draws++;

      // Analytic 3D planet depth prepass (occludes tether below atmospheric entry y=-128m)
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.ALWAYS);
      gl.colorMask(false, false, false, false);
      gl.useProgram(this.progPlanetDepth.prog);
      const pd = this.progPlanetDepth.locs;
      if (pd.uCamPos !== null) gl.uniform3fv(pd.uCamPos, eye);
      if (pd.uCamRight !== null) gl.uniform3fv(pd.uCamRight, camProj.basis.right);
      if (pd.uCamUp !== null) gl.uniform3fv(pd.uCamUp, camProj.basis.upOrtho);
      if (pd.uCamFwd !== null) gl.uniform3fv(pd.uCamFwd, camProj.basis.forward);
      if (pd.uAspect !== null) gl.uniform1f(pd.uAspect, aspect);
      if (pd.uTanHalfFov !== null) gl.uniform1f(pd.uTanHalfFov, tanHalfFov);
      if (pd.uPlanetCenter !== null) gl.uniform3fv(pd.uPlanetCenter, pl.center_world_m);
      if (pd.uPlanetRadius !== null) gl.uniform1f(pd.uPlanetRadius, pl.radius_world_m);
      if (pd.uViewProj !== null) gl.uniformMatrix4fv(pd.uViewProj, false, camProj.viewProj);
      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.colorMask(true, true, true, true);
      gl.bindVertexArray(null);
      draws++;

      return draws;
    }

    _selectActiveProgram() {
      const mode = this.state.shadingMode;
      if (mode === 'clay') return { progObj: this.progClay, isClay: true, isF3: false, closeupAutoFade: 0.0 };
      if (mode === 'f1') return { progObj: this.progF1, isClay: false, isF3: false, closeupAutoFade: 0.0 };
      if (mode === 'f3_closeup_auto') return { progObj: this.progF3, isClay: false, isF3: true, closeupAutoFade: 1.0 };
      return { progObj: this.progF3, isClay: false, isF3: true, closeupAutoFade: 0.0 };
    }

    _drawMainPass(instances, camProj, light, lightViewProj, w, h) {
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

      // Frame-constant uniforms (identical exposure, lighting, and shadow map across F1 / F3 / F3_closeup_auto)
      if (locs.uViewProj !== null) gl.uniformMatrix4fv(locs.uViewProj, false, camProj.viewProj);
      if (locs.uLightViewProj !== null) gl.uniformMatrix4fv(locs.uLightViewProj, false, lightViewProj);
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
      if (locs.uHasShadowMap !== null) gl.uniform1f(locs.uHasShadowMap, 1.0);
      if (locs.uDiagMode !== null) gl.uniform1i(locs.uDiagMode, this.state.diagMode | 0);

      if (!isClay) {
        if (locs.uNormalStrength !== null) gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
        gl.activeTexture(gl.TEXTURE4);
        gl.bindTexture(gl.TEXTURE_2D, this.checkerTexObj.tex);
        if (locs.uCheckerTex !== null) gl.uniform1i(locs.uCheckerTex, 4);
      }

      gl.activeTexture(gl.TEXTURE5);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      if (locs.uShadowMap !== null) gl.uniform1i(locs.uShadowMap, 5);

      if (isF3) {
        gl.activeTexture(gl.TEXTURE6);
        gl.bindTexture(gl.TEXTURE_2D, this.brushTexObj.tex);
        if (locs.uBrushTex !== null) gl.uniform1i(locs.uBrushTex, 6);
        if (locs.uStrokeStrength !== null) gl.uniform1f(locs.uStrokeStrength, this.state.strokeStrength);
        if (locs.uF3Mode !== null) gl.uniform1i(locs.uF3Mode, this.state.f3Mode | 0);
        if (locs.uCloseupAutoFade !== null) gl.uniform1f(locs.uCloseupAutoFade, closeupAutoFade);
        if (locs.uViewportSize !== null) gl.uniform2f(locs.uViewportSize, w, h);
      }

      const hlTarget = this.state.highlightPartId;
      const diagMode = this.state.diagMode | 0;
      let draws = 0;
      let tris = 0;

      for (let i = 0; i < instances.length; i++) {
        const inst = instances[i];
        const asset = this.prototypeCache.get(inst.prototype);
        if (!asset) continue;

        const partGroup = getPartGroupId(inst);
        const groupName = getPartGroupName(partGroup);
        let isHighlighted = false;
        if (hlTarget) {
          isHighlighted = (
            inst.id === hlTarget ||
            inst.prototype === hlTarget ||
            inst.segmentId === hlTarget ||
            groupName === hlTarget ||
            (hlTarget === 'climber' && inst.isClimber)
          );
        } else if (diagMode === 6) {
          isHighlighted = Boolean(inst.isClimber);
        }
        const faultVal = (inst.faultInjected && this.state.faultHighlightEnabled) ? 1.0 : 0.0;

        if (locs.uPartGroup !== null && locs.uPartGroup !== undefined) {
          gl.uniform1i(locs.uPartGroup, partGroup);
        }
        if (locs.uPartHighlight !== null && locs.uPartHighlight !== undefined) {
          gl.uniform1f(locs.uPartHighlight, isHighlighted ? 1.0 : 0.0);
        }
        if (locs.uFaultHighlight !== null && locs.uFaultHighlight !== undefined) {
          gl.uniform1f(locs.uFaultHighlight, faultVal);
        }

        if (isF3 && locs.uStrokeScale !== null && locs.uStrokeScale !== undefined) {
          const strokeScale = (typeof this.state.strokeScaleOverride === 'number' && this.state.strokeScaleOverride > 0)
            ? this.state.strokeScaleOverride
            : (inst.isClimber ? 0.36 : 0.18);
          gl.uniform1f(locs.uStrokeScale, strokeScale);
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
            gl.activeTexture(gl.TEXTURE0);
            gl.bindTexture(gl.TEXTURE_2D, p.baseColorTex);
            if (locs.uBaseColor !== null) gl.uniform1i(locs.uBaseColor, 0);

            gl.activeTexture(gl.TEXTURE1);
            gl.bindTexture(gl.TEXTURE_2D, p.metalRoughTex);
            if (locs.uMetalRough !== null) gl.uniform1i(locs.uMetalRough, 1);

            gl.activeTexture(gl.TEXTURE2);
            gl.bindTexture(gl.TEXTURE_2D, p.normalTex);
            if (locs.uNormalMap !== null) gl.uniform1i(locs.uNormalMap, 2);

            gl.activeTexture(gl.TEXTURE3);
            gl.bindTexture(gl.TEXTURE_2D, p.emissiveTex);
            if (locs.uEmissive !== null) gl.uniform1i(locs.uEmissive, 3);

            const hasEm = (p.hasEmissive !== undefined) ? p.hasEmissive : p.hasEmissiveTex;
            if (locs.uHasEmissive !== null) gl.uniform1f(locs.uHasEmissive, hasEm ? 1.0 : 0.0);
            if (locs.uBaseColorFactor !== null) gl.uniform4fv(locs.uBaseColorFactor, p.baseColorFactor);
            if (locs.uMetallicFactor !== null) gl.uniform1f(locs.uMetallicFactor, p.metallicFactor);
            if (locs.uRoughnessFactor !== null) gl.uniform1f(locs.uRoughnessFactor, p.roughnessFactor);
            if (locs.uEmissiveFactor !== null) gl.uniform3fv(locs.uEmissiveFactor, p.emissiveFactor);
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

      gl.bindVertexArray(null);
      return { draws, tris };
    }

    renderFrame(tOverride) {
      if (!this.ready || this.disposed || !this.assembly) return null;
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

      const camSpec = this._resolveActiveCamera(tripEval.y);
      const camProj = M.computeCameraProjectionMatrix(camSpec, aspect, this.spec);
      this._lastCamProj = camProj;

      const light = this._getActiveLighting();
      const diagMode = this.state.diagMode | 0;
      const isMaskPass = (diagMode === 6);

      // Pass 0: Real 3D Shadow Map (recomputed whenever sun, assembly, or climber t changes!)
      let shadowDraws = 0;
      const shadowKey = `${this.state.sunPreset}|${this._assemblyVersion}|${tSec.toFixed(5)}`;
      if (!isMaskPass && (this._shadowDirty || this._lastShadowKey !== shadowKey)) {
        this._lastLightViewProj = this._computeDynamicLightViewProj(light.sun_dir_world);
        shadowDraws = this._drawShadowPass(ev.instances, this._lastLightViewProj);
        this._lastShadowKey = shadowKey;
        this._shadowDirty = false;
      }

      // Pass 1: Clear + Cached Planet Ray-Sphere Background + Analytic Planet Depth Prepass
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

      // Pass 2: Main 3D Elevator Meshes
      const mainRes = this._drawMainPass(ev.instances, camProj, light, this._lastLightViewProj, w, h);

      const climberScreenPos = M.projectWorldToScreen(
        [0.0, tripEval.y, 0.0],
        camProj,
        w,
        h,
        camProj.vfovDeg
      );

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
        drawCalls: shadowDraws + planetDraws + mainRes.draws,
        shadowDraws,
        planetDraws,
        mainDraws: mainRes.draws,
        triangles: mainRes.tris,
        liveInstances: ev.instances.length,
        climberScreenPos,
        width: w,
        height: h,
        camera: this.state.camera,
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode,
      };

      this.lastFrameTelemetry = telemetry;
      this._notifyFrame(telemetry);
      return telemetry;
    }

    // -----------------------------------------------------------------------
    // Projection & Real 3D Ray-AABB Picking
    // -----------------------------------------------------------------------

    projectWorldPoint(worldPt) {
      if (!this.ready || this.disposed || !this._lastCamProj) return null;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);
      return this.M.projectWorldToScreen(worldPt, this._lastCamProj, w, h, this._lastCamProj.vfovDeg);
    }

    /**
     * Casts an exact 3D camera ray through screen pixel (sx, sy) (top-left origin)
     * and tests against every LIVE instance's world-transformed GLB bounding box
     * via inverse modelMat ray-AABB slab intersection.
     */
    pickAtScreen(sx, sy, opts) {
      if (!this.ready || this.disposed || !this._lastCamProj) {
        return { hit: false, instanceId: null, prototype: null, distanceM: Infinity, worldPoint: null, allHits: [] };
      }
      const M = this.M;
      const o = opts || {};
      const excludeSet = Array.isArray(o.excludeIds) ? new Set(o.excludeIds) : null;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);
      const camProj = this._lastCamProj;
      const basis = camProj.basis;

      const u = sx / w;
      const v = sy / h;
      const ndcX = u * 2.0 - 1.0;
      const ndcY = 1.0 - v * 2.0;
      const tanHalf = Math.tan(camProj.vfovDeg * DEG2RAD * 0.5);

      const rayOrigin = basis.eye;
      const rayDir = M.vec3Normalize(
        M.vec3Add(
          basis.forward,
          M.vec3Add(
            M.vec3Scale(basis.right, ndcX * camProj.aspect * tanHalf),
            M.vec3Scale(basis.upOrtho, ndcY * tanHalf)
          )
        )
      );

      const hits = [];
      const instances = this._currentInstances || [];
      for (let i = 0; i < instances.length; i++) {
        const inst = instances[i];
        if (excludeSet && excludeSet.has(inst.id)) continue;
        const asset = this.prototypeCache.get(inst.prototype);
        if (!asset || !asset.bounds || !asset.bounds.min || !asset.bounds.max) continue;

        const invM = mat4Invert(inst.modelMat);
        if (!invM) continue;

        // Transform world ray into instance local space WITHOUT normalizing localDir
        // so the returned parameter t equals exact world distance in meters!
        const localOrigin = M.mat4TransformPoint(invM, rayOrigin);
        const localDir = M.mat4TransformDir(invM, rayDir);

        const tHit = rayAabbSlab(localOrigin, localDir, asset.bounds.min, asset.bounds.max);
        if (tHit !== null && isFinite(tHit) && tHit >= 0.0) {
          const worldPoint = M.vec3Add(rayOrigin, M.vec3Scale(rayDir, tHit));
          hits.push({
            instanceId: inst.id,
            prototype: inst.prototype,
            partGroup: getPartGroupName(getPartGroupId(inst)),
            distanceM: Number(tHit.toFixed(6)),
            worldPoint,
          });
        }
      }

      if (hits.length === 0) {
        return {
          hit: false,
          instanceId: null,
          prototype: null,
          partGroup: null,
          distanceM: Infinity,
          worldPoint: null,
          allHits: [],
        };
      }

      hits.sort((a, b) => a.distanceM - b.distanceM);
      const best = hits[0];
      return {
        hit: true,
        instanceId: best.instanceId,
        prototype: best.prototype,
        partGroup: best.partGroup,
        distanceM: best.distanceM,
        worldPoint: best.worldPoint,
        allHits: hits,
      };
    }

    // -----------------------------------------------------------------------
    // GPU Handle Telemetry, Assembly Metrics & Synchronous Benchmarking
    // -----------------------------------------------------------------------

    getGpuHandleStats() {
      let meshVaos = 0;
      let meshBuffers = 0;
      let meshTextures = 0;
      let prototypeGpuBytes = 0;

      for (const asset of this.prototypeCache.values()) {
        if (!asset) continue;
        const h = asset.handleCounts();
        meshVaos += h.vaos;
        meshBuffers += h.buffers;
        meshTextures += h.textures;
        prototypeGpuBytes += asset.gpuBytes || 0;
      }

      let sharedTexCount = 0;
      let sharedTextureVramBytes = 0;
      for (let i = 0; i < this._sharedTexObjs.length; i++) {
        const st = this._sharedTexObjs[i];
        if (st && st.tex) {
          sharedTexCount++;
          sharedTextureVramBytes += st.vramBytes || 0;
        }
      }

      const vaos = this._vaos.length + meshVaos;
      const buffers = meshBuffers;
      const textures = this._ownedTextures.length + sharedTexCount + meshTextures;
      const programs = this._programs.length;
      const framebuffers = this._fbos.length;
      const renderbuffers = this._rbos.length;
      const totalHandles = vaos + buffers + textures + programs + framebuffers + renderbuffers;

      return {
        vaos,
        buffers,
        textures,
        programs,
        framebuffers,
        renderbuffers,
        totalHandles,
        livePrototypes: this.prototypeCache.size,
        livePrototypeIds: Array.from(this.prototypeCache.keys()).sort(),
        totalGpuBytes: prototypeGpuBytes + sharedTextureVramBytes,
        prototypeGpuBytes,
        sharedTextureVramBytes,
        liveInstanceCount: this._currentInstances ? this._currentInstances.length : 0,
        activeRafCount: this._activeRafCount,
        disposed: this.disposed,
      };
    }

    getTelemetryEnv() {
      const gl = this.gl;
      const rendererString = this.extDebug
        ? gl.getParameter(this.extDebug.UNMASKED_RENDERER_WEBGL)
        : gl.getParameter(gl.RENDERER);
      const vendorString = this.extDebug
        ? gl.getParameter(this.extDebug.UNMASKED_VENDOR_WEBGL)
        : gl.getParameter(gl.VENDOR);
      return {
        rendererString: String(rendererString || ''),
        vendorString: String(vendorString || ''),
        webglVersion: String(gl.getParameter(gl.VERSION) || ''),
        canvasWidth: this.canvas.width,
        canvasHeight: this.canvas.height,
        hasTimerQuery: Boolean(this.extTimer),
      };
    }

    getAssemblyMetrics() {
      const diff = this.lastChangeDiff || {
        assemblyVersion: this._assemblyVersion,
        rebuiltNodeIds: [],
        modifiedNodeIds: [],
        addedNodeIds: [],
        removedNodeIds: [],
        unchangedNodeIds: [],
        reusedPrototypeIds: [],
        addedOrModifiedReusedPrototypeIds: [],
        newlyDownloadedPrototypes: [],
        downloadDeltaBytes: 0,
        releasedPrototypeIds: [],
        releasedGpuBytes: 0,
        opTimeMs: 0,
      };
      const gpuHandles = this.getGpuHandleStats();
      const trip = this.assembly ? this.assembly.trip : null;

      return {
        state: this.getState(),
        config: this.assembly ? { ...this.assembly.config } : null,
        railBoundsY: this.assembly ? [...this.assembly.railBoundsY] : null,
        legalClimberBoundsY: this.assembly ? [...this.assembly.legalClimberBoundsY] : null,
        isStartLegal: this.assembly ? this.assembly.isStartLegal : true,
        isTargetLegal: this.assembly ? this.assembly.isTargetLegal : true,
        lastChangeDiff: { ...diff },
        rebuiltNodeIds: diff.rebuiltNodeIds.slice(),
        modifiedNodeIds: (diff.modifiedNodeIds || []).slice(),
        addedNodeIds: diff.addedNodeIds.slice(),
        removedNodeIds: diff.removedNodeIds.slice(),
        unchangedNodeIds: diff.unchangedNodeIds.slice(),
        reusedPrototypeIds: diff.reusedPrototypeIds.slice(),
        newlyDownloadedPrototypes: diff.newlyDownloadedPrototypes.slice(),
        downloadDeltaBytes: diff.downloadDeltaBytes,
        releasedPrototypeIds: (diff.releasedPrototypeIds || []).slice(),
        opTimeMs: diff.opTimeMs,
        drawCalls: this.lastFrameTelemetry ? this.lastFrameTelemetry.drawCalls : 0,
        triangles: this.lastFrameTelemetry ? this.lastFrameTelemetry.triangles : 0,
        liveInstances: this._currentInstances ? this._currentInstances.length : 0,
        liveInstanceIds: (this._currentInstances || []).map((inst) => inst.id),
        livePrototypes: gpuHandles.livePrototypes,
        livePrototypeIds: gpuHandles.livePrototypeIds,
        gpuHandles,
        joints: this.assembly ? this.assembly.joints.map((j) => ({ ...j })) : [],
        allJointsWithinTolerance: this.assembly
          ? this.assembly.joints.every((j) => j.withinTolerance)
          : true,
        docks: this.assembly ? this.assembly.docks.map((d) => ({ ...d })) : [],
        tripProfileSummary: trip ? {
          yStart: trip.yStart,
          yTarget: trip.yTarget,
          deltaY: trip.deltaY,
          distanceM: trip.distanceM,
          duration_s: trip.duration_s,
          fps: trip.fps,
          totalFrames: trip.totalFrames,
          tStart: trip.tStart,
          tStop: trip.tStop,
          vCruise: trip.vCruise,
          vMax: trip.vMax,
          aMax: trip.aMax,
          wheelRadiusM: trip.wheelRadiusM,
        } : null,
        lastFrame: this.lastFrameTelemetry ? { ...this.lastFrameTelemetry } : null,
        initTimingMs: { ...this.initTimingMs },
      };
    }

    benchmarkSync(opts) {
      if (!this.ready || this.disposed) {
        throw new Error('ElevatorRenderer: Cannot benchmark before init or after dispose');
      }
      const o = opts || {};
      const warmupFrames = (typeof o.warmupFrames === 'number' && o.warmupFrames >= 0) ? Math.floor(o.warmupFrames) : 3;
      const sampleFrames = (typeof o.sampleFrames === 'number' && o.sampleFrames >= 1) ? Math.floor(o.sampleFrames) : 20;
      const advanceTime = o.advanceTime !== false;

      if (typeof o.width === 'number' && typeof o.height === 'number' && o.width > 0 && o.height > 0) {
        this.resize(o.width, o.height);
      }

      const gl = this.gl;
      const px = new Uint8Array(4);
      const tOrig = this.state.t;
      const wasPlaying = this.state.playing;
      if (wasPlaying) this._stopPlaybackLoop();

      const dur = this.assembly ? this.assembly.trip.duration_s : 10.0;
      const sampleT = (idx, total) => {
        if (!advanceTime) return tOrig;
        const frac = total > 1 ? (idx / (total - 1)) : 0.0;
        return clampNum(0.5 + frac * Math.max(0.5, dur - 1.5), 0.0, dur);
      };

      for (let i = 0; i < warmupFrames; i++) {
        this.renderFrame(sampleT(i, Math.max(2, warmupFrames)));
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      }

      const samplesMs = [];
      for (let i = 0; i < sampleFrames; i++) {
        const f0 = performance.now();
        this.renderFrame(sampleT(i, sampleFrames));
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        samplesMs.push(Number((performance.now() - f0).toFixed(3)));
      }

      // Restore original timestamp cleanly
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
        width: this.canvas.width,
        height: this.canvas.height,
        drawCalls: this.lastFrameTelemetry ? this.lastFrameTelemetry.drawCalls : 0,
        triangles: this.lastFrameTelemetry ? this.lastFrameTelemetry.triangles : 0,
        rendererString: env.rendererString,
        vendorString: env.vendorString,
        webglVersion: env.webglVersion,
        syncMethod: '1x1 gl.readPixels barrier',
      };
    }

    dispose() {
      this._stopPlaybackLoop();
      if (!this.disposed) {
        this.disposed = true;
        this.ready = false;
        const gl = this.gl;

        for (const asset of this.prototypeCache.values()) {
          if (asset && typeof asset.dispose === 'function') {
            asset.dispose();
          }
        }
        this.prototypeCache.clear();
        this._pendingLoads.clear();

        for (let i = 0; i < this._sharedTexObjs.length; i++) {
          const st = this._sharedTexObjs[i];
          if (!st) continue;
          if (typeof st.dispose === 'function') {
            st.dispose();
          } else if (st.tex) {
            gl.deleteTexture(st.tex);
          }
        }
        this._sharedTexObjs = [];
        this.planetLandObj = null;
        this.brushTexObj = null;
        this.checkerTexObj = null;

        for (let i = 0; i < this._programs.length; i++) gl.deleteProgram(this._programs[i]);
        for (let i = 0; i < this._vaos.length; i++) gl.deleteVertexArray(this._vaos[i]);
        for (let i = 0; i < this._ownedTextures.length; i++) gl.deleteTexture(this._ownedTextures[i]);
        for (let i = 0; i < this._fbos.length; i++) gl.deleteFramebuffer(this._fbos[i]);
        for (let i = 0; i < this._rbos.length; i++) gl.deleteRenderbuffer(this._rbos[i]);

        this._programs = [];
        this._vaos = [];
        this._ownedTextures = [];
        this._fbos = [];
        this._rbos = [];

        this.shadowFbo = null;
        this.shadowDepthTex = null;
        this._planetFbo = null;
        this._planetTex = null;
        this.quadVao = null;
        this._currentInstances = [];
        this._currentEval = null;
        this._onFrameCallbacks.clear();
      }

      const after = this.getGpuHandleStats();
      return {
        remainingHandles: {
          vaos: after.vaos,
          buffers: after.buffers,
          textures: after.textures,
          programs: after.programs,
          framebuffers: after.framebuffers,
          renderbuffers: after.renderbuffers,
        },
        totalRemainingHandles: after.totalHandles,
        activeRafCount: this._activeRafCount,
      };
    }
  }

  global.ElevatorRenderer = ElevatorRenderer;
  global.ELEVATOR_BASELINE_STATE = BASELINE_STATE;
})(window);
