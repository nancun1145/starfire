/**
 * Starfire-I Orbital Station (Experiment 07 / H3)
 * WebGL2 Independent Multi-Layer Depth-Sorted Premultiplied-Alpha Compositor for Offline O & K.
 *
 * Composites:
 *   - Background Planet (live WebGL2 canvas from exact project planet shader, or clean dark fixedOnly backdrop)
 *   - Static Fixed Aft + Core (full-canvas RGBA + 16-bit RG metric depth)
 *   - Static Fixed Cowl (full-canvas RGBA + 16-bit RG metric depth)
 *   - Dynamic Rotating Ring (tight-bbox RGBA WebP + shared 8-bit metric depth)
 *   - Dynamic Cargo Shuttle (tight-bbox RGBA WebP + shared 8-bit metric depth + spec opacity / forced opaque)
 *
 * Performs exact per-pixel far-to-near metric depth sorting & Porter-Duff Premultiplied Alpha Over in 1 pass,
 * plus tracks all WebGL2 handles for zero-leak dispose().
 *
 * Exposes `window.H3LayeredCompositorGL`.
 */
(function (global) {
  'use strict';

  const VERT_SRC = `#version 300 es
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
  vUv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5); // top-left (0,0) -> bottom-right (1,1) matching 2D image coords
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

  const FRAG_SRC = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBgTex;
uniform sampler2D uAftColor;
uniform sampler2D uAftDepth16;
uniform sampler2D uCowlColor;
uniform sampler2D uCowlDepth16;
uniform sampler2D uRingColor;
uniform sampler2D uRingDepth8;
uniform sampler2D uShuttleColor;
uniform sampler2D uShuttleDepth8;
uniform sampler2D uRepSingleTex;

uniform vec4 uRingBboxNorm;    // (x0, y0, w, h) in [0,1]
uniform vec4 uShuttleBboxNorm; // (x0, y0, w, h) in [0,1]
uniform vec2 uDepthRange;      // (minM, maxM)
uniform float uUseBgTex;
uniform float uShowAft;
uniform float uShowCowl;
uniform float uShowRing;
uniform float uShowShuttle;
uniform float uShuttleOpacity;
uniform float uRepSingleMode;  // 1.0 = draw single representative RGBA layer over bg (for 8-state rep frame)
uniform vec3 uClearColor;

float decodeDepth16(vec3 rg, float alpha) {
  if (alpha <= 0.004) return 1.0e9;
  float u16 = floor(rg.r * 255.0 + 0.5) * 256.0 + floor(rg.g * 255.0 + 0.5);
  if (u16 >= 65534.5) return 1.0e9;
  return mix(uDepthRange.x, uDepthRange.y, u16 / 65534.0);
}

float decodeDepth8(float v, float alpha) {
  if (alpha <= 0.004) return 1.0e9;
  float u8 = floor(v * 255.0 + 0.5);
  if (u8 >= 254.5) return 1.0e9;
  return mix(uDepthRange.x, uDepthRange.y, u8 / 254.0);
}

vec4 sampleCropped(sampler2D tex, vec2 uv, vec4 bbox) {
  if (uv.x < bbox.x || uv.x > bbox.x + bbox.z || uv.y < bbox.y || uv.y > bbox.y + bbox.w) {
    return vec4(0.0);
  }
  vec2 localUv = (uv - bbox.xy) / max(bbox.zw, vec2(1e-5));
  return texture(tex, localUv);
}

void main() {
  // HTML canvas uploaded with UNPACK_FLIP_Y_WEBGL=false has top-left at UV (0,0), matching vUv directly!
  vec3 bg = (uUseBgTex > 0.5)
    ? texture(uBgTex, vUv).rgb
    : uClearColor;

  if (uRepSingleMode > 0.5) {
    vec4 rep = texture(uRepSingleTex, vUv);
    vec3 comp = rep.rgb * rep.a + bg * (1.0 - rep.a);
    fragColor = vec4(comp, 1.0);
    return;
  }

  // Sample 4 independent layers: 0=aft, 1=cowl, 2=ring, 3=shuttle
  vec4 c0 = (uShowAft > 0.5) ? texture(uAftColor, vUv) : vec4(0.0);
  float d0 = (uShowAft > 0.5) ? decodeDepth16(texture(uAftDepth16, vUv).rgb, c0.a) : 1.0e9;

  vec4 c1 = (uShowCowl > 0.5) ? texture(uCowlColor, vUv) : vec4(0.0);
  float d1 = (uShowCowl > 0.5) ? decodeDepth16(texture(uCowlDepth16, vUv).rgb, c1.a) : 1.0e9;

  vec4 c2 = (uShowRing > 0.5) ? sampleCropped(uRingColor, vUv, uRingBboxNorm) : vec4(0.0);
  float d2 = (uShowRing > 0.5) ? decodeDepth8(sampleCropped(uRingDepth8, vUv, uRingBboxNorm).r, c2.a) : 1.0e9;

  vec4 c3 = (uShowShuttle > 0.5 && uShuttleOpacity > 0.002)
    ? sampleCropped(uShuttleColor, vUv, uShuttleBboxNorm) : vec4(0.0);
  c3.a *= clamp(uShuttleOpacity, 0.0, 1.0);
  float d3 = (c3.a > 0.002) ? decodeDepth8(sampleCropped(uShuttleDepth8, vUv, uShuttleBboxNorm).r, c3.a) : 1.0e9;

  // Convert straight RGBA to premultiplied display sRGB
  vec4 cols[4];
  float depths[4];
  cols[0] = vec4(c0.rgb * c0.a, c0.a); depths[0] = d0;
  cols[1] = vec4(c1.rgb * c1.a, c1.a); depths[1] = d1;
  cols[2] = vec4(c2.rgb * c2.a, c2.a); depths[2] = d2;
  cols[3] = vec4(c3.rgb * c3.a, c3.a); depths[3] = d3;

  // 4-element sorting network: descending depth (FAR -> NEAR) for exact back-to-front Porter-Duff Over
  for (int i = 0; i < 3; i++) {
    for (int j = i + 1; j < 4; j++) {
      if (depths[i] < depths[j]) {
        float td = depths[i]; depths[i] = depths[j]; depths[j] = td;
        vec4 tc = cols[i]; cols[i] = cols[j]; cols[j] = tc;
      }
    }
  }

  vec3 outRgb = bg;
  for (int k = 0; k < 4; k++) {
    outRgb = cols[k].rgb + outRgb * (1.0 - cols[k].a);
  }
  fragColor = vec4(clamp(outRgb, 0.0, 1.0), 1.0);
}
`;

  function loadImageBitmap(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error(`Failed to load image: ${url}`));
      img.src = url;
    });
  }

  class H3LayeredCompositorGL {
    constructor(canvas, baseUrl) {
      this.canvas = canvas;
      this.baseUrl = baseUrl || './web_layers';
      const gl = canvas.getContext('webgl2', {
        antialias: false,
        alpha: false,
        depth: false,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) throw new Error('H3LayeredCompositorGL: WebGL2 unavailable');
      this.gl = gl;
      this.disposed = false;
      this.ready = false;
      this.manifest = null;

      this._programs = [];
      this._vaos = [];
      this._textures = [];
      this._imgCache = new Map();
      this._maxCacheEntries = 90;
      this._currentRingKey = '';
      this._currentShuttleKey = '';
      this._currentRepKey = '';

      this._initProgram();
    }

    _compile(type, src) {
      const gl = this.gl;
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        const log = gl.getShaderInfoLog(sh);
        gl.deleteShader(sh);
        throw new Error(`H3Compositor shader error: ${log}`);
      }
      return sh;
    }

    _createTex(nearest) {
      const gl = this.gl;
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
      const f = nearest ? gl.NEAREST : gl.LINEAR;
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, f);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, f);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.bindTexture(gl.TEXTURE_2D, null);
      this._textures.push(t);
      return t;
    }

    _uploadImage(tex, img) {
      const gl = this.gl;
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.bindTexture(gl.TEXTURE_2D, null);
    }

    _initProgram() {
      const gl = this.gl;
      const vs = this._compile(gl.VERTEX_SHADER, VERT_SRC);
      const fs = this._compile(gl.FRAGMENT_SHADER, FRAG_SRC);
      const prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        throw new Error(`H3Compositor link error: ${gl.getProgramInfoLog(prog)}`);
      }
      this._programs.push(prog);
      this.prog = prog;
      this.locs = {};
      const n = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
      for (let i = 0; i < n; i++) {
        const u = gl.getActiveUniform(prog, i);
        if (u && u.name) this.locs[u.name] = gl.getUniformLocation(prog, u.name);
      }
      this.vao = gl.createVertexArray();
      this._vaos.push(this.vao);

      // Persistent texture slots
      this.texBg = this._createTex(false);
      this.texAftO = this._createTex(false);
      this.texCowlO = this._createTex(false);
      this.texAftK = this._createTex(false);
      this.texCowlK = this._createTex(false);
      this.texAftD16 = this._createTex(true);
      this.texCowlD16 = this._createTex(true);
      this.texRingCol = this._createTex(false);
      this.texRingD8 = this._createTex(true);
      this.texShuttleCol = this._createTex(false);
      this.texShuttleD8 = this._createTex(true);
      this.texRepSingle = this._createTex(false);
    }

    async _getCachedImage(url) {
      if (this._imgCache.has(url)) {
        const img = this._imgCache.get(url);
        this._imgCache.delete(url);
        this._imgCache.set(url, img);
        return img;
      }
      const img = await loadImageBitmap(url);
      this._imgCache.set(url, img);
      if (this._imgCache.size > this._maxCacheEntries) {
        const oldestKey = this._imgCache.keys().next().value;
        this._imgCache.delete(oldestKey);
      }
      return img;
    }

    async init() {
      const resp = await fetch(`${this.baseUrl}/layers_manifest.json`, { cache: 'no-cache' });
      if (!resp.ok) throw new Error(`Failed to fetch layers_manifest.json (${resp.status})`);
      this.manifest = await resp.json();

      this.ringFrameSet = new Set(this.manifest.ring_frame_indices || []);
      this.shuttleFrameSet = new Set(this.manifest.shuttle_frame_indices || []);

      // Load static layers once (lossless PNGs + 16-bit metric depths)
      const [aftO, cowlO, aftK, cowlK, aftD, cowlD] = await Promise.all([
        loadImageBitmap(`${this.baseUrl}/o/static/fixed_aft_rgba.png`),
        loadImageBitmap(`${this.baseUrl}/o/static/fixed_cowl_rgba.png`),
        loadImageBitmap(`${this.baseUrl}/k/static/fixed_aft_rgba.png`),
        loadImageBitmap(`${this.baseUrl}/k/static/fixed_cowl_rgba.png`),
        loadImageBitmap(`${this.baseUrl}/shared_depth/static_fixed_aft_depth16.png`),
        loadImageBitmap(`${this.baseUrl}/shared_depth/static_fixed_cowl_depth16.png`),
      ]);
      this._uploadImage(this.texAftO, aftO);
      this._uploadImage(this.texCowlO, cowlO);
      this._uploadImage(this.texAftK, aftK);
      this._uploadImage(this.texCowlK, cowlK);
      this._uploadImage(this.texAftD16, aftD);
      this._uploadImage(this.texCowlD16, cowlD);

      this.ready = true;
      return this.manifest;
    }

    resize(w, h) {
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
    }

    async prepareFrame(mode, frameIdx, repSingleUrl) {
      if (!this.ready || this.disposed) return;
      const fi = ((frameIdx % 300) + 300) % 300;
      const fStr = String(fi).padStart(4, '0');

      if (repSingleUrl) {
        if (this._currentRepKey !== repSingleUrl) {
          const img = await this._getCachedImage(`${this.baseUrl}/${repSingleUrl}`);
          this._uploadImage(this.texRepSingle, img);
          this._currentRepKey = repSingleUrl;
        }
        return;
      }

      const mDir = mode === 'k' ? 'k' : 'o';
      const promises = [];

      if (this.ringFrameSet.has(fi)) {
        const rk = `${mDir}|${fStr}`;
        if (this._currentRingKey !== rk) {
          promises.push(
            Promise.all([
              this._getCachedImage(`${this.baseUrl}/${mDir}/ring/ring_${fStr}.webp`),
              this._getCachedImage(`${this.baseUrl}/shared_depth/ring/ring_${fStr}.png`),
            ]).then(([col, dep]) => {
              if (!this.disposed) {
                this._uploadImage(this.texRingCol, col);
                this._uploadImage(this.texRingD8, dep);
                this._currentRingKey = rk;
              }
            })
          );
        }
      }

      if (this.shuttleFrameSet.has(fi)) {
        const sk = `${mDir}|${fStr}`;
        if (this._currentShuttleKey !== sk) {
          promises.push(
            Promise.all([
              this._getCachedImage(`${this.baseUrl}/${mDir}/shuttle/shuttle_${fStr}.webp`),
              this._getCachedImage(`${this.baseUrl}/shared_depth/shuttle/shuttle_${fStr}.png`),
            ]).then(([col, dep]) => {
              if (!this.disposed) {
                this._uploadImage(this.texShuttleCol, col);
                this._uploadImage(this.texShuttleD8, dep);
                this._currentShuttleKey = sk;
              }
            })
          );
        }
      }

      if (promises.length > 0) await Promise.all(promises);
    }

    render(opts) {
      if (!this.ready || this.disposed) return;
      const gl = this.gl;
      const w = this.canvas.width;
      const h = this.canvas.height;
      const m = this.manifest;
      const nw = m.canvas_native[0];
      const nh = m.canvas_native[1];

      if (opts.bgSourceCanvas && opts.useBg) {
        gl.bindTexture(gl.TEXTURE_2D, this.texBg);
        gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, opts.bgSourceCanvas);
        gl.bindTexture(gl.TEXTURE_2D, null);
      }

      gl.viewport(0, 0, w, h);
      gl.disable(gl.BLEND);
      gl.useProgram(this.prog);

      const useK = opts.mode === 'k';
      const bind = (unit, tex, name) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, tex);
        if (this.locs[name] !== undefined) gl.uniform1i(this.locs[name], unit);
      };
      bind(0, this.texBg, 'uBgTex');
      bind(1, useK ? this.texAftK : this.texAftO, 'uAftColor');
      bind(2, this.texAftD16, 'uAftDepth16');
      bind(3, useK ? this.texCowlK : this.texCowlO, 'uCowlColor');
      bind(4, this.texCowlD16, 'uCowlDepth16');
      bind(5, this.texRingCol, 'uRingColor');
      bind(6, this.texRingD8, 'uRingDepth8');
      bind(7, this.texShuttleCol, 'uShuttleColor');
      bind(8, this.texShuttleD8, 'uShuttleDepth8');
      bind(9, this.texRepSingle, 'uRepSingleTex');

      const rb = m.ring_bbox;
      const sb = m.shuttle_bbox;
      gl.uniform4f(this.locs.uRingBboxNorm, rb[0] / nw, rb[1] / nh, (rb[2] - rb[0]) / nw, (rb[3] - rb[1]) / nh);
      gl.uniform4f(this.locs.uShuttleBboxNorm, sb[0] / nw, sb[1] / nh, (sb[2] - sb[0]) / nw, (sb[3] - sb[1]) / nh);
      gl.uniform2f(this.locs.uDepthRange, m.depth_range_m[0], m.depth_range_m[1]);

      gl.uniform1f(this.locs.uUseBgTex, opts.useBg ? 1.0 : 0.0);
      gl.uniform1f(this.locs.uShowAft, opts.showAft ? 1.0 : 0.0);
      gl.uniform1f(this.locs.uShowCowl, opts.showCowl ? 1.0 : 0.0);
      gl.uniform1f(this.locs.uShowRing, (opts.showRing && this.ringFrameSet.has(opts.frameIdx % 300)) ? 1.0 : 0.0);
      gl.uniform1f(this.locs.uShowShuttle, (opts.showShuttle && this.shuttleFrameSet.has(opts.frameIdx % 300)) ? 1.0 : 0.0);
      gl.uniform1f(this.locs.uShuttleOpacity, opts.shuttleOpacity);
      gl.uniform1f(this.locs.uRepSingleMode, opts.repSingleMode ? 1.0 : 0.0);
      const cc = opts.clearColor || [0.015, 0.020, 0.030];
      gl.uniform3f(this.locs.uClearColor, cc[0], cc[1], cc[2]);

      gl.bindVertexArray(this.vao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);
    }

    getGpuResourceCounts() {
      return {
        livePrograms: this._programs.length,
        liveVaos: this._vaos.length,
        liveTextures: this._textures.length,
        totalLive: this._programs.length + this._vaos.length + this._textures.length,
      };
    }

    dispose() {
      if (this.disposed) return;
      this.disposed = true;
      this.ready = false;
      const gl = this.gl;
      gl.bindVertexArray(null);
      gl.useProgram(null);
      for (const p of this._programs) gl.deleteProgram(p);
      for (const v of this._vaos) gl.deleteVertexArray(v);
      for (const t of this._textures) gl.deleteTexture(t);
      this._programs.length = 0;
      this._vaos.length = 0;
      this._textures.length = 0;
      this._imgCache.clear();
    }
  }

  global.H3LayeredCompositorGL = H3LayeredCompositorGL;
})(window);
