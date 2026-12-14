/**
 * Starfire-I Orbital Station (Experiment 07 / H3)
 * Real-Time P Baseline Renderer (strict read-only reuse of H2A glb_pbr_loader.js,
 * H1 station_math.js, and unmodified H2A GLSL ES 3.00 shaders on frozen station_v1 GLBs).
 *
 * Adds clean layer isolation flags (planetOnly, layerFilter) needed to export exact
 * P silhouettes, planet-only plates, and paired P/O/K frame comparisons with 0 drift vs H2A.
 *
 * Exposes `window.H3RealtimePRenderer`.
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

  class H3RealtimePRenderer {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.opts = opts || {};
      this.stationV1Base = this.opts.stationV1Base || './inputs/station_v1';
      this.cowlV1Base = this.opts.cowlV1Base || './inputs/cowl_v1';
      this.h1BaseUrl = this.opts.h1BaseUrl || './inputs/h1_runtime';
      this.repoBaseUrl = this.opts.repoBaseUrl || './inputs/h1_runtime';

      const gl = canvas.getContext('webgl2', {
        antialias: true,
        alpha: true,
        premultipliedAlpha: true,
        depth: true,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) throw new Error('H3RealtimePRenderer: WebGL2 context unavailable');
      this.gl = gl;
      this.M = global.H1StationMath;
      this.L = global.H2AGlbLoader;
      if (!this.M || !this.L) throw new Error('H3RealtimePRenderer: Missing H1StationMath or H2AGlbLoader');

      this.disposed = false;
      this.ready = false;
      this.spec = null;
      this.cowlFit = null;
      this.cowlLocalToStationMat = this.M.mat4FromTranslation([0.0, 0.0, 126.0]);

      this._programs = [];
      this._vaos = [];
      this._textures = [];
      this._fbos = [];
      this._meshAssets = {};

      // Exact H2A BASELINE_STATE parity (exposure=1.00, f3, strokeStrength=0.90, strokeScale=0.026, normalStrength=1.35)
      this.state = {
        cameraId: 'camera_A',
        sunPreset: 'sun_default',
        habitat: 'land',
        cargoInstalled: false,
        shaderMode: 'f3',
        f3Mode: 0,
        strokeStrength: 0.90,
        strokeScale: 0.026,
        normalStrength: 1.35,
        diagMode: 0,
        fixedOnly: false,
        planetOnly: false,
        layerFilter: 'all', // 'all' | 'fixed' | 'ring' | 'shuttle' | 'cargo_pod'
        transparentBg: false,
        forceShuttleOpaque: false,
        hideShuttle: false,
        hideRing: false,
        bugCamBWrongLight: false,
        exposure: 1.00,
        timeSec: 3.5,
      };

      this.lastDrawStats = {
        drawCalls: 0,
        trianglesDrawn: 0,
        instancesDrawn: 0,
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
        if (info && info.name) locs[info.name] = gl.getUniformLocation(prog, info.name);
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
      if (st !== gl.FRAMEBUFFER_COMPLETE) throw new Error(`Shadow FBO incomplete: 0x${st.toString(16)}`);
      this._fbos.push(fbo);
      this.shadowFbo = fbo;
    }

    async init() {
      const t0 = performance.now();
      const gl = this.gl;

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
        this._fetchJson(`${this.cowlV1Base}/fit.json`),
        this._fetchText(`${this.stationV1Base}/shaders/station_common.vert.glsl`),
        this._fetchText(`${this.stationV1Base}/shaders/neutral_pbr.frag.glsl`),
        this._fetchText(`${this.stationV1Base}/shaders/f1_station_painterly.frag.glsl`),
        this._fetchText(`${this.stationV1Base}/shaders/f3_station_brushstroke.frag.glsl`),
        this._fetchText(`${this.stationV1Base}/shaders/planet_ray_sphere.frag.glsl`),
      ]);
      this.spec = spec;
      this.cowlFit = cowlFit;
      if (cowlFit && cowlFit.transform && Array.isArray(cowlFit.transform.local_to_station_mat4_col_major)) {
        this.cowlLocalToStationMat = new Float32Array(cowlFit.transform.local_to_station_mat4_col_major);
      }

      const tShader = performance.now();
      this.progNeutral = this._createProgram(commonVert, neutralFrag, 'neutral_pbr');
      this.progF1 = this._createProgram(commonVert, f1Frag, 'f1_painterly');
      this.progF3 = this._createProgram(commonVert, f3Frag, 'f3_brushstroke');
      this.progPlanet = this._createProgram(QUAD_VERT, planetFrag, 'planet_ray_sphere');
      this.progPlanetDepth = this._createProgram(QUAD_VERT, PLANET_DEPTH_FRAG, 'planet_depth');
      this.progShadow = this._createProgram(SHADOW_VERT, SHADOW_FRAG, 'shadow_depth');
      this.progCopyTex = this._createProgram(QUAD_VERT, COPY_TEX_FRAG, 'copy_planet_tex');
      this.loadTimingsMs.shaderCompileMs = +(performance.now() - tShader).toFixed(2);

      this.quadVao = gl.createVertexArray();
      this._vaos.push(this.quadVao);
      this._initShadowMap(2048);

      const tTex = performance.now();
      const [brushTex, checkerTex, planetLand, planetOcean] = await Promise.all([
        this.L.loadExternalTexture(gl, `${this.stationV1Base}/assets/textures/f3_impasto_brush_512.png`, { flipY: false, mipmaps: true, clamp: false }),
        this.L.loadExternalTexture(gl, `${this.stationV1Base}/assets/textures/diag_uv_checker_1024.png`, { flipY: false, mipmaps: true, clamp: false }),
        this.L.loadExternalTexture(gl, `${this.repoBaseUrl}/assets/maps/planet_albedo_land.webp`, { flipY: false, mipmaps: true, clamp: false }).catch(() => null),
        this.L.loadExternalTexture(gl, `${this.repoBaseUrl}/assets/maps/planet_albedo_ocean.webp`, { flipY: false, mipmaps: true, clamp: false }).catch(() => null),
      ]);
      this.brushTexObj = brushTex;
      this.checkerTexObj = checkerTex;
      this.planetLandObj = planetLand;
      this.planetOceanObj = planetOcean;
      [brushTex, checkerTex, planetLand, planetOcean].forEach((o) => { if (o && o.tex) this._textures.push(o.tex); });
      this.loadTimingsMs.externalTexturesMs = +(performance.now() - tTex).toFixed(2);

      const tMesh = performance.now();
      const meshUrls = {
        hub: `${this.stationV1Base}/assets/meshes/hub_fixed_body_formal.glb`,
        cowl_v1: `${this.stationV1Base}/assets/meshes/cowl_replaceable_v1.glb`,
        ring_full: `${this.stationV1Base}/assets/meshes/habitat_ring_formal.glb`,
        shuttle: `${this.stationV1Base}/assets/meshes/cargo_shuttle_formal.glb`,
        cargo_pod: `${this.stationV1Base}/assets/meshes/cargo_pod_formal.glb`,
      };
      const entries = Object.entries(meshUrls);
      const loaded = await Promise.all(entries.map(([, u]) => this.L.loadGlb(gl, u)));
      entries.forEach(([k], i) => { this._meshAssets[k] = loaded[i]; });
      this.loadTimingsMs.meshesMs = +(performance.now() - tMesh).toFixed(2);
      this.loadTimingsMs.totalInitMs = +(performance.now() - t0).toFixed(2);
      this.ready = true;
      return this.getTelemetry();
    }

    setState(partial) {
      if (partial && typeof partial === 'object') Object.assign(this.state, partial);
      return Object.assign({}, this.state);
    }

    resize(w, h) {
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
    }

    _getLightingForPart(isStationaryPart) {
      const presets = this.spec.lighting.presets;
      let presetKey = this.state.sunPreset === 'sun_relight_stress' ? 'sun_relight_stress' : 'sun_default';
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
      if (this.state.hideShuttle || this.state.fixedOnly) effShuttleAlpha = 0.0;

      const lf = this.state.layerFilter || 'all';
      const items = [];
      if (lf === 'all' || lf === 'fixed') {
        items.push({ key: 'hub', asset: this._meshAssets.hub, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
        items.push({ key: 'cowl_v1', asset: this._meshAssets.cowl_v1, model: this.cowlLocalToStationMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
      }
      if ((lf === 'all' || lf === 'fixed' || lf === 'cargo_pod') && this.state.cargoInstalled) {
        items.push({ key: 'cargo_pod', asset: this._meshAssets.cargo_pod, model: idMat, alpha: 1.0, stationary: true, objSpaceKind: 0 });
      }
      if ((lf === 'all' || lf === 'ring') && !this.state.fixedOnly && !this.state.hideRing) {
        items.push({ key: 'ring_full', asset: this._meshAssets.ring_full, model: ringMat, alpha: 1.0, stationary: false, objSpaceKind: 1 });
      }
      if ((lf === 'all' || lf === 'shuttle') && effShuttleAlpha > 0.002) {
        items.push({ key: 'shuttle', asset: this._meshAssets.shuttle, model: effShuttleMat, alpha: effShuttleAlpha, stationary: false, objSpaceKind: 0 });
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

      const effExposure = this.state.fixedOnly ? 1.12 : this.state.exposure;
      gl.uniform1f(locs.uExposure, effExposure);
      gl.uniform1f(locs.uObjectAlpha, item.alpha);
      gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
      gl.uniform1f(locs.uHasShadowMap, 1.0);
      gl.uniform1i(locs.uDiagMode, this.state.diagMode | 0);
      gl.uniform1i(locs.uIsLegacyH1, 0);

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

      const camSpec = this.state.cameraId === 'camera_B' ? this.spec.cameras.camera_B : this.spec.cameras.camera_A;
      const camProj = M.computeCameraProjectionMatrix(camSpec, aspect, this.spec);
      const vfovDeg = typeof camSpec.vertical_fov_deg === 'number' ? camSpec.vertical_fov_deg : this.spec.cameras.vertical_fov_deg;
      const tanHalfFov = Math.tan(vfovDeg * DEG2RAD * 0.5);

      const { items, ringAngle, effShuttleAlpha, effShuttleZ } = this._collectRenderables(tSec);
      const globalLight = this._getLightingForPart(false);
      const fixedLight = this._getLightingForPart(true);
      const shadowSunDir = (this.state.bugCamBWrongLight && this.state.cameraId === 'camera_B')
        ? fixedLight.sun_dir_world
        : globalLight.sun_dir_world;
      const lightViewProj = buildLightViewProj(shadowSunDir, M);

      let totalDraws = 0;
      let totalTris = 0;

      // Pass 0: Shadow map
      if (!this.state.planetOnly) {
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
        for (let i = 0; i < items.length; i++) {
          if (items[i].alpha >= 0.45) {
            this._drawAssetShadow(items[i].asset, items[i].model, lightViewProj);
            totalDraws += items[i].asset.primitives.length;
          }
        }
        gl.colorMask(true, true, true, true);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      }

      // Pass 1: Planet + Space (or transparent / fixedOnly clean dark backdrop)
      gl.viewport(0, 0, w, h);
      gl.disable(gl.BLEND);
      gl.clearDepth(1.0);
      if (this.state.transparentBg) {
        gl.clearColor(0.0, 0.0, 0.0, 0.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      } else if (this.state.fixedOnly) {
        gl.clearColor(0.015, 0.020, 0.030, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      } else {
        gl.clearColor(0.008, 0.015, 0.036, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

        const pl = this.spec.planet;
        const isOcean = this.state.habitat === 'ocean';
        const pCol = isOcean ? pl.ocean_mode_color_constraints : pl.land_mode_color_constraints;
        const albedoObj = isOcean ? this.planetOceanObj : this.planetLandObj;
        const rotY = pl.rot_y_fixed_rad;
        const planetKey = `${w}x${h}|${this.state.cameraId}|${this.state.sunPreset}|${this.state.habitat}|${rotY.toFixed(6)}`;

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

        if (!this.state.planetOnly) {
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
      }

      if (!this.state.planetOnly) {
        const progObj = this.state.shaderMode === 'neutral'
          ? this.progNeutral
          : (this.state.shaderMode === 'f1' ? this.progF1 : this.progF3);

        gl.useProgram(progObj.prog);
        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LEQUAL);
        gl.enable(gl.CULL_FACE);
        gl.cullFace(gl.BACK);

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
      }

      this.lastDrawStats = {
        drawCalls: totalDraws,
        trianglesDrawn: totalTris,
        instancesDrawn: this.state.planetOnly ? 0 : items.length,
        shuttleAlpha: +effShuttleAlpha.toFixed(4),
        shuttleZ: +effShuttleZ.toFixed(3),
        ringAngleDeg: +((ringAngle * 180.0 / Math.PI) % 360.0).toFixed(2),
      };
    }

    getTelemetry() {
      let liveBuffers = 0;
      let liveVaos = this._vaos.length;
      let liveTextures = this._textures.length;
      let meshBytes = 0;
      let geomGpuBytes = 0;
      let texVramBytes = 0;
      for (const a of Object.values(this._meshAssets)) {
        if (a && a.primitives) {
          meshBytes += a.byteLength || 0;
          geomGpuBytes += a.geometryGpuBytes || 0;
          texVramBytes += a.textureVramBytes || 0;
          liveVaos += a.primitives.length;
          for (const p of a.primitives) liveBuffers += p.vbos.length + 1;
          liveTextures += a.embeddedImageCount + 4;
        }
      }
      return {
        ready: this.ready,
        disposed: this.disposed,
        canvas: { width: this.canvas.width, height: this.canvas.height },
        rendererInfo: this.rendererInfo,
        loadTimingsMs: this.loadTimingsMs,
        lastDrawStats: this.lastDrawStats,
        assetsSummary: {
          meshFileBytes: meshBytes,
          geometryGpuBytes: geomGpuBytes,
          textureVramBytes: texVramBytes,
        },
        gpuResources: {
          livePrograms: this._programs.length,
          liveBuffers,
          liveVaos,
          liveTextures,
          liveFbos: this._fbos.length,
          totalLive: this._programs.length + liveBuffers + liveVaos + liveTextures + this._fbos.length,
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

  global.H3RealtimePRenderer = H3RealtimePRenderer;
})(window);
