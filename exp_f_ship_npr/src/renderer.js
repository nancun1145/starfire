// WebGL2 Engine & Multi-Mode NPR Ship Renderer for exp_f_ship_npr.
// Supports F0 (T7 off/on with dynamic projected scissor Kuwahara), F1 painterly,
// F3 object-space impasto brushstrokes, diagnostics, A/B split, 2x2 synced quad,
// landmark projection with 24-bit depth occlusion, lossless readback, and GPU/CPU benchmarking.

import { loadGlbAsset } from './glb_loader.js';
import { createImpastoBrushTexture } from './brush_texture.js';
import {
  LOCKED_SEED,
  MODES,
  getCamera,
  evaluateTimeline,
  computeShipMatrices,
  projectWorldPoint,
} from './camera_timeline.js';

const SHADER_FILES = [
  'ship_common.vert.glsl',
  'fullscreen.vert.glsl',
  'f0_t7.frag.glsl',
  'f1_painterly.frag.glsl',
  'f3_brushstroke.frag.glsl',
  'mask_depth.frag.glsl',
  'f0_tensor.frag.glsl',
  'f0_kuwahara.frag.glsl',
  'composite.frag.glsl',
];

const QUAD_LAYOUT_MODES = ['f0_off', 'f0_on', 'f1', 'f3'];

const F3_MODE_MAP = {
  f3: 0,
  f3_stroke: 1,
  f3_screen: 2,
  f3_screen_stroke: 3,
};

const SOFTWARE_RENDERER_RE =
  /swiftshader|llvmpipe|softpipe|lavapipe|software|basic render|mesa offscreen/i;

function clamp(x, lo, hi) {
  return x < lo ? lo : x > hi ? hi : x;
}

function summarizeNumbers(values) {
  if (!values || values.length === 0) {
    return { count: 0, min: null, median: null, p95: null, max: null, mean: null };
  }
  const sorted = Float64Array.from(values).sort();
  const n = sorted.length;
  let sum = 0;
  for (let i = 0; i < n; i++) sum += sorted[i];

  const pct = (p) => {
    if (n === 1) return sorted[0];
    const idx = p * (n - 1);
    const lo = Math.floor(idx);
    const hi = Math.min(n - 1, Math.ceil(idx));
    const frac = idx - lo;
    return sorted[lo] * (1 - frac) + sorted[hi] * frac;
  };

  return {
    count: n,
    min: sorted[0],
    median: pct(0.5),
    p95: pct(0.95),
    max: sorted[n - 1],
    mean: sum / n,
  };
}

function compileShader(gl, type, source, name) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(shader) || 'Unknown compile error';
    gl.deleteShader(shader);
    throw new Error(`Shader compile error (${name}):\n${log}`);
  }
  return shader;
}

function linkProgram(gl, vertSrc, fragSrc, vertName, fragName) {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vertSrc, vertName);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fragSrc, fragName);
  const program = gl.createProgram();
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  gl.deleteShader(vs);
  gl.deleteShader(fs);

  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    const log = gl.getProgramInfoLog(program) || 'Unknown link error';
    gl.deleteProgram(program);
    throw new Error(`Program link error (${vertName} + ${fragName}):\n${log}`);
  }

  // Introspect active uniform types so int/float/bool setters never trigger GL_INVALID_OPERATION
  const uniforms = new Map();
  const activeCount = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < activeCount; i++) {
    const info = gl.getActiveUniform(program, i);
    if (!info) continue;
    const baseName = info.name.replace(/\[0\]$/, '');
    const loc = gl.getUniformLocation(program, baseName);
    if (loc !== null) {
      uniforms.set(baseName, { loc, type: info.type, size: info.size });
    }
  }

  return { program, uniforms, name: `${vertName}+${fragName}` };
}

function setScalar(gl, progObj, name, value) {
  const u = progObj.uniforms.get(name);
  if (!u) return;
  if (u.type === gl.FLOAT) {
    gl.uniform1f(u.loc, Number(value));
  } else if (u.type === gl.UNSIGNED_INT) {
    gl.uniform1ui(u.loc, value >>> 0);
  } else {
    gl.uniform1i(u.loc, typeof value === 'boolean' ? (value ? 1 : 0) : value | 0);
  }
}

function setVec2(gl, progObj, name, a, b) {
  const u = progObj.uniforms.get(name);
  if (!u) return;
  if (Array.isArray(a) || ArrayBuffer.isView(a)) {
    gl.uniform2f(u.loc, a[0], a[1]);
  } else {
    gl.uniform2f(u.loc, a, b);
  }
}

function setVec3(gl, progObj, name, v) {
  const u = progObj.uniforms.get(name);
  if (!u) return;
  gl.uniform3f(u.loc, v[0], v[1], v[2]);
}

function setMat3(gl, progObj, name, m) {
  const u = progObj.uniforms.get(name);
  if (!u) return;
  gl.uniformMatrix3fv(u.loc, false, m);
}

function setMat4(gl, progObj, name, m) {
  const u = progObj.uniforms.get(name);
  if (!u) return;
  gl.uniformMatrix4fv(u.loc, false, m);
}

function createColorTex(gl, width, height, filter = gl.NEAREST) {
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(
    gl.TEXTURE_2D,
    0,
    gl.RGBA8,
    width,
    height,
    0,
    gl.RGBA,
    gl.UNSIGNED_BYTE,
    null
  );
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
  gl.bindTexture(gl.TEXTURE_2D, null);
  return tex;
}

function assertFboComplete(gl, label) {
  const status = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
  if (status !== gl.FRAMEBUFFER_COMPLETE) {
    throw new Error(`Framebuffer incomplete (${label}): 0x${status.toString(16)}`);
  }
}

async function loadImageTexture(url, gl) {
  const resp = await fetch(url);
  if (!resp.ok) {
    throw new Error(`Failed to fetch background texture ${url}: HTTP ${resp.status}`);
  }
  const blob = await resp.blob();
  const fileBytes = blob.size;

  let source;
  let width;
  let height;
  let closeFn = () => {};

  if (typeof createImageBitmap === 'function') {
    try {
      const bmp = await createImageBitmap(blob, {
        colorSpaceConversion: 'none',
        premultiplyAlpha: 'none',
        imageOrientation: 'none',
      });
      source = bmp;
      width = bmp.width;
      height = bmp.height;
      closeFn = () => bmp.close();
    } catch (_e) {
      const bmp = await createImageBitmap(blob);
      source = bmp;
      width = bmp.width;
      height = bmp.height;
      closeFn = () => bmp.close();
    }
  } else {
    const objUrl = URL.createObjectURL(blob);
    try {
      const img = await new Promise((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = () => reject(new Error(`Failed to decode image ${url}`));
        el.src = objUrl;
      });
      source = img;
      width = img.naturalWidth || img.width;
      height = img.naturalHeight || img.height;
    } finally {
      URL.revokeObjectURL(objUrl);
    }
  }

  const texture = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, texture);
  // composite.frag.glsl samples vec2(uv.x, 1.0 - uv.y), matching UNPACK_FLIP_Y_WEBGL = false
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, source);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.bindTexture(gl.TEXTURE_2D, null);
  closeFn();

  return {
    texture,
    width,
    height,
    fileBytes,
    vramBytes: width * height * 4,
  };
}

function nextAnimationFrame() {
  return new Promise((resolve) => requestAnimationFrame(resolve));
}

export class ShipNPRRenderer {
  constructor(canvasOrGl, options = {}) {
    if (!canvasOrGl) {
      throw new Error('ShipNPRRenderer requires a canvas or WebGL2RenderingContext');
    }

    if (typeof WebGL2RenderingContext !== 'undefined' && canvasOrGl instanceof WebGL2RenderingContext) {
      this.gl = canvasOrGl;
      this.canvas = canvasOrGl.canvas;
    } else {
      this.canvas = canvasOrGl;
      const gl = this.canvas.getContext('webgl2', {
        alpha: true,
        premultipliedAlpha: true,
        antialias: false,
        depth: false,
        stencil: false,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      });
      if (!gl) {
        throw new Error('WebGL2 context unavailable');
      }
      this.gl = gl;
    }

    this.baseUrl = (options.baseUrl || '.').replace(/\/$/, '');
    this.width = Math.max(1, Math.round(options.width || this.canvas.width || 1344));
    this.height = Math.max(1, Math.round(options.height || this.canvas.height || 756));

    const gl = this.gl;
    this.extDebugInfo = gl.getExtension('WEBGL_debug_renderer_info');
    this.extTimerQuery = gl.getExtension('EXT_disjoint_timer_query_webgl2');
    this.extAniso =
      gl.getExtension('EXT_texture_filter_anisotropic') ||
      gl.getExtension('MOZ_EXT_texture_filter_anisotropic') ||
      gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');

    this.maxTextureSize = gl.getParameter(gl.MAX_TEXTURE_SIZE) || 4096;
    this.maxSamples = gl.getParameter(gl.MAX_SAMPLES) || 0;
    this.msaaSamples = this.maxSamples >= 4 ? 4 : Math.max(0, this.maxSamples);

    this.initialized = false;
    this.disposed = false;

    this.programs = {};
    this.fullscreenVao = null;
    this.glb = null;
    this.bgAsset = null;
    this.brushTex = null;
    this.brushSize = 512;
    this.brushVramBytes = 0;

    this.fbos = null;
    this.quadFbos = null;

    // GPU timer query state
    this._pendingQueries = [];
    this._gpuTimerCapture = null;
    this.lastGpuTimings = null;

    this.lastTelemetry = null;
  }

  async init(options = {}) {
    if (this.initialized) return this;
    if (options.baseUrl) {
      this.baseUrl = options.baseUrl.replace(/\/$/, '');
    }

    const gl = this.gl;
    const base = this.baseUrl;

    const shaderPromise = Promise.all(
      SHADER_FILES.map(async (file) => {
        const resp = await fetch(`${base}/shaders/${file}`);
        if (!resp.ok) {
          throw new Error(`Failed to load shader ${file}: HTTP ${resp.status}`);
        }
        return [file, await resp.text()];
      })
    );

    const [shaderPairs, glb, bgAsset] = await Promise.all([
      shaderPromise,
      loadGlbAsset(`${base}/assets/hero_ship_lod.glb`, gl),
      loadImageTexture(`${base}/assets/l3_river_clean_base.webp`, gl),
    ]);

    const src = Object.fromEntries(shaderPairs);

    this.programs = {
      progF0: linkProgram(gl, src['ship_common.vert.glsl'], src['f0_t7.frag.glsl'], 'ship_common.vert', 'f0_t7.frag'),
      progF1: linkProgram(gl, src['ship_common.vert.glsl'], src['f1_painterly.frag.glsl'], 'ship_common.vert', 'f1_painterly.frag'),
      progF3: linkProgram(gl, src['ship_common.vert.glsl'], src['f3_brushstroke.frag.glsl'], 'ship_common.vert', 'f3_brushstroke.frag'),
      progMask: linkProgram(gl, src['ship_common.vert.glsl'], src['mask_depth.frag.glsl'], 'ship_common.vert', 'mask_depth.frag'),
      progTensor: linkProgram(gl, src['fullscreen.vert.glsl'], src['f0_tensor.frag.glsl'], 'fullscreen.vert', 'f0_tensor.frag'),
      progKuw: linkProgram(gl, src['fullscreen.vert.glsl'], src['f0_kuwahara.frag.glsl'], 'fullscreen.vert', 'f0_kuwahara.frag'),
      progComp: linkProgram(gl, src['fullscreen.vert.glsl'], src['composite.frag.glsl'], 'fullscreen.vert', 'composite.frag'),
    };

    this.fullscreenVao = gl.createVertexArray();
    this.glb = glb;
    this.bgAsset = bgAsset;

    const brushRes = createImpastoBrushTexture(gl, LOCKED_SEED, 512);
    if (brushRes && brushRes.texture) {
      this.brushTex = brushRes.texture;
      this.brushSize = brushRes.size || 512;
      this.brushVramBytes = brushRes.byteLength || Math.round(512 * 512 * 4 * (4 / 3));
    } else {
      this.brushTex = brushRes;
      this.brushSize = 512;
      this.brushVramBytes = Math.round(512 * 512 * 4 * (4 / 3));
    }

    this.resize(this.width, this.height);
    this.initialized = true;
    return this;
  }

  _createPassFbos(width, height, includeDepth = true) {
    const gl = this.gl;
    const samples = this.msaaSamples;

    // 1. MSAA FBO (4x RGBA8 + DEPTH_COMPONENT24)
    const msaaFbo = gl.createFramebuffer();
    const msaaColorRb = gl.createRenderbuffer();
    const msaaDepthRb = gl.createRenderbuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, msaaFbo);

    gl.bindRenderbuffer(gl.RENDERBUFFER, msaaColorRb);
    if (samples > 1) {
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, gl.RGBA8, width, height);
    } else {
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA8, width, height);
    }
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, msaaColorRb);

    gl.bindRenderbuffer(gl.RENDERBUFFER, msaaDepthRb);
    if (samples > 1) {
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, gl.DEPTH_COMPONENT24, width, height);
    } else {
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, width, height);
    }
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, msaaDepthRb);
    assertFboComplete(gl, `msaaFbo(${width}x${height})`);

    // 2. Single-sampled shipRawFbo (resolve target)
    const shipRawTex = createColorTex(gl, width, height, gl.NEAREST);
    const shipRawFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, shipRawFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, shipRawTex, 0);
    assertFboComplete(gl, `shipRawFbo(${width}x${height})`);

    // 3. Structure tensor FBO
    const tensorTex = createColorTex(gl, width, height, gl.NEAREST);
    const tensorFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, tensorFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tensorTex, 0);
    assertFboComplete(gl, `tensorFbo(${width}x${height})`);

    // 4. Kuwahara output FBO
    const shipKuwTex = createColorTex(gl, width, height, gl.NEAREST);
    const shipKuwFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, shipKuwFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, shipKuwTex, 0);
    assertFboComplete(gl, `shipKuwFbo(${width}x${height})`);

    // 5. Secondary RGBA8 FBO for A/B split preservation and 2x2 quad compositing/blitting
    const shipAltTex = createColorTex(gl, width, height, gl.NEAREST);
    const shipAltFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, shipAltFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, shipAltTex, 0);
    assertFboComplete(gl, `shipAltFbo(${width}x${height})`);

    // 6. Single-sampled depth packing FBO (exact non-MSAA 24-bit depth for occlusion)
    let depthFbo = null;
    let depthTex = null;
    let depthRb = null;
    if (includeDepth) {
      depthTex = createColorTex(gl, width, height, gl.NEAREST);
      depthRb = gl.createRenderbuffer();
      depthFbo = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, depthFbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, depthTex, 0);
      gl.bindRenderbuffer(gl.RENDERBUFFER, depthRb);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, width, height);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depthRb);
      assertFboComplete(gl, `depthFbo(${width}x${height})`);
    }

    gl.bindRenderbuffer(gl.RENDERBUFFER, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    return {
      width,
      height,
      msaaFbo,
      msaaColorRb,
      msaaDepthRb,
      shipRawFbo,
      shipRawTex,
      tensorFbo,
      tensorTex,
      shipKuwFbo,
      shipKuwTex,
      shipAltFbo,
      shipAltTex,
      depthFbo,
      depthTex,
      depthRb,
      // Lazily allocated only when t7OriginalDiag === true
      noMsaaFbo: null,
      noMsaaTex: null,
      noMsaaDepthRb: null,
    };
  }

  _ensureNoMsaaFbo(fbos) {
    if (fbos.noMsaaFbo) return fbos.noMsaaFbo;
    const gl = this.gl;
    const { width, height } = fbos;
    const tex = createColorTex(gl, width, height, gl.NEAREST);
    const depthRb = gl.createRenderbuffer();
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    gl.bindRenderbuffer(gl.RENDERBUFFER, depthRb);
    gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, width, height);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depthRb);
    assertFboComplete(gl, `noMsaaFbo(${width}x${height})`);
    gl.bindRenderbuffer(gl.RENDERBUFFER, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    fbos.noMsaaFbo = fbo;
    fbos.noMsaaTex = tex;
    fbos.noMsaaDepthRb = depthRb;
    return fbo;
  }

  _destroyPassFbos(fbos) {
    if (!fbos) return;
    const gl = this.gl;
    gl.deleteFramebuffer(fbos.msaaFbo);
    gl.deleteRenderbuffer(fbos.msaaColorRb);
    gl.deleteRenderbuffer(fbos.msaaDepthRb);
    gl.deleteFramebuffer(fbos.shipRawFbo);
    gl.deleteTexture(fbos.shipRawTex);
    gl.deleteFramebuffer(fbos.tensorFbo);
    gl.deleteTexture(fbos.tensorTex);
    gl.deleteFramebuffer(fbos.shipKuwFbo);
    gl.deleteTexture(fbos.shipKuwTex);
    gl.deleteFramebuffer(fbos.shipAltFbo);
    gl.deleteTexture(fbos.shipAltTex);
    if (fbos.depthFbo) gl.deleteFramebuffer(fbos.depthFbo);
    if (fbos.depthTex) gl.deleteTexture(fbos.depthTex);
    if (fbos.depthRb) gl.deleteRenderbuffer(fbos.depthRb);
    if (fbos.noMsaaFbo) gl.deleteFramebuffer(fbos.noMsaaFbo);
    if (fbos.noMsaaTex) gl.deleteTexture(fbos.noMsaaTex);
    if (fbos.noMsaaDepthRb) gl.deleteRenderbuffer(fbos.noMsaaDepthRb);
  }

  resize(width, height) {
    const w = Math.max(1, Math.min(this.maxTextureSize, Math.round(width)));
    const h = Math.max(1, Math.min(this.maxTextureSize, Math.round(height)));
    this.width = w;
    this.height = h;
    if (this.canvas && (this.canvas.width !== w || this.canvas.height !== h)) {
      this.canvas.width = w;
      this.canvas.height = h;
    }

    if (!this.fbos || this.fbos.width !== w || this.fbos.height !== h) {
      this._destroyPassFbos(this.fbos);
      this.fbos = this._createPassFbos(w, h, true);
      if (this.quadFbos) {
        this._destroyPassFbos(this.quadFbos);
        this.quadFbos = null;
      }
    }
  }

  _ensureQuadFbos() {
    const qW = Math.max(1, Math.floor(this.width / 2));
    const qH = Math.max(1, Math.floor(this.height / 2));
    if (!this.quadFbos || this.quadFbos.width !== qW || this.quadFbos.height !== qH) {
      this._destroyPassFbos(this.quadFbos);
      this.quadFbos = this._createPassFbos(qW, qH, true);
    }
    return this.quadFbos;
  }

  _computeVramBreakdown(width = this.width, height = this.height) {
    const px = width * height;
    const samples = Math.max(1, this.msaaSamples);
    const geometryVramBytes = this.glb ? this.glb.geometryVramBytes : 0;
    const pbrTextureVramBytes = this.glb ? this.glb.textureVramBytes : 0;
    const bgTextureVramBytes = this.bgAsset ? this.bgAsset.vramBytes : 0;
    const brushTextureVramBytes = this.brushVramBytes || 0;

    // Shared ship target: MSAA RGBA8 + DEPTH24 (32-bit aligned) + resolved shipRaw RGBA8
    const msaaColorBytes = px * 4 * samples;
    const msaaDepthBytes = px * 4 * samples;
    const shipRawBytes = px * 4;
    const commonShipFboBytes = msaaColorBytes + msaaDepthBytes + shipRawBytes;

    // Mode-specific extra GPU memory
    const f0OnExtraFboBytes = px * 4 * 2; // tensorTex + shipKuwTex
    const depthFboBytes = px * 4 * 2; // depthTex + depthRb

    const sharedBaseBytes =
      geometryVramBytes + pbrTextureVramBytes + bgTextureVramBytes + commonShipFboBytes;

    return {
      width,
      height,
      msaaSamples: samples,
      geometryVramBytes,
      pbrTextureVramBytes,
      bgTextureVramBytes,
      brushTextureVramBytes,
      commonShipFboBytes,
      f0OnExtraFboBytes,
      depthFboBytes,
      sharedBaseBytes,
      byMode: {
        f0_off: {
          totalBytes: sharedBaseBytes,
          extraBytes: 0,
        },
        f0_on: {
          totalBytes: sharedBaseBytes + f0OnExtraFboBytes,
          extraBytes: f0OnExtraFboBytes,
        },
        f1: {
          totalBytes: sharedBaseBytes,
          extraBytes: 0,
        },
        f3: {
          totalBytes: sharedBaseBytes + brushTextureVramBytes,
          extraBytes: brushTextureVramBytes,
        },
      },
    };
  }

  _estimateVramForMode(mode, width = this.width, height = this.height) {
    const br = this._computeVramBreakdown(width, height);
    if (mode === 'f0_on') return br.byMode.f0_on.totalBytes;
    if (mode && mode.startsWith('f3')) return br.byMode.f3.totalBytes;
    if (mode === 'depth') return br.sharedBaseBytes + br.depthFboBytes;
    return br.sharedBaseBytes;
  }

  _extraVramForMode(mode, width = this.width, height = this.height) {
    const br = this._computeVramBreakdown(width, height);
    if (mode === 'f0_on') return br.byMode.f0_on.extraBytes;
    if (mode && mode.startsWith('f3')) return br.byMode.f3.extraBytes;
    if (mode === 'depth') return br.depthFboBytes;
    return 0;
  }

  computeProjectedShipRect(modelMat4, viewProj, width, height, kuwRadius = 4.5, t7FixedCropDiag = false) {
    const bMin = this.glb.bboxMin;
    const bMax = this.glb.bboxMax;

    let minSx = Infinity;
    let maxSx = -Infinity;
    let minSy = Infinity;
    let maxSy = -Infinity;
    let anyBehind = false;

    for (let ix = 0; ix < 2; ix++) {
      const ox = ix === 0 ? bMin[0] : bMax[0];
      for (let iy = 0; iy < 2; iy++) {
        const oy = iy === 0 ? bMin[1] : bMax[1];
        for (let iz = 0; iz < 2; iz++) {
          const oz = iz === 0 ? bMin[2] : bMax[2];
          const wx = modelMat4[0] * ox + modelMat4[4] * oy + modelMat4[8] * oz + modelMat4[12];
          const wy = modelMat4[1] * ox + modelMat4[5] * oy + modelMat4[9] * oz + modelMat4[13];
          const wz = modelMat4[2] * ox + modelMat4[6] * oy + modelMat4[10] * oz + modelMat4[14];
          const p = projectWorldPoint([wx, wy, wz], viewProj, width, height);
          if (!Number.isFinite(p.sx) || !Number.isFinite(p.sy) || p.clipW <= 1e-4) {
            anyBehind = true;
            continue;
          }
          if (p.sx < minSx) minSx = p.sx;
          if (p.sx > maxSx) maxSx = p.sx;
          if (p.sy < minSy) minSy = p.sy;
          if (p.sy > maxSy) maxSy = p.sy;
        }
      }
    }

    let shipBboxPx;
    if (anyBehind || !Number.isFinite(minSx)) {
      shipBboxPx = { x: 0, y: 0, width, height };
    } else {
      const cMinX = clamp(minSx, 0, width);
      const cMaxX = clamp(maxSx, 0, width);
      const cMinY = clamp(minSy, 0, height);
      const cMaxY = clamp(maxSy, 0, height);
      shipBboxPx = {
        x: cMinX,
        y: cMinY,
        width: Math.max(0, cMaxX - cMinX),
        height: Math.max(0, cMaxY - cMinY),
      };
    }

    let scissorRectGl;
    if (t7FixedCropDiag) {
      // Deliberate verbatim reproduction of original T7 hardcoded crop [0.15, 0.05, 0.70, 0.90] + pad=14
      const pad = 14;
      const x0 = Math.max(0, Math.floor(0.15 * width) - pad);
      const x1 = Math.min(width, Math.ceil((0.15 + 0.70) * width) + pad);
      const y0 = Math.max(0, Math.floor(0.05 * height) - pad);
      const y1 = Math.min(height, Math.ceil((0.05 + 0.90) * height) + pad);
      scissorRectGl = {
        x: x0,
        y: y0,
        width: Math.max(0, x1 - x0),
        height: Math.max(0, y1 - y0),
      };
    } else if (shipBboxPx.width <= 0 || shipBboxPx.height <= 0) {
      scissorRectGl = { x: 0, y: 0, width: 0, height: 0 };
    } else {
      const pad = Math.ceil(kuwRadius * 2.0) + 6;
      const glMinX = Math.floor(shipBboxPx.x);
      const glMaxX = Math.ceil(shipBboxPx.x + shipBboxPx.width);
      // Convert screen top-down [y, y + h] to WebGL bottom-up [height - (y + h), height - y]
      const glMinY = Math.floor(height - (shipBboxPx.y + shipBboxPx.height));
      const glMaxY = Math.ceil(height - shipBboxPx.y);

      const x0 = Math.max(0, glMinX - pad);
      const x1 = Math.min(width, glMaxX + pad);
      const y0 = Math.max(0, glMinY - pad);
      const y1 = Math.min(height, glMaxY + pad);
      scissorRectGl = {
        x: x0,
        y: y0,
        width: Math.max(0, x1 - x0),
        height: Math.max(0, y1 - y0),
      };
    }

    return { shipBboxPx, scissorRectGl };
  }

  _beginPassTimer(passList, passName) {
    if (!this.extTimerQuery || !passList) return null;
    const gl = this.gl;
    const q = gl.createQuery();
    if (!q) return null;
    gl.beginQuery(this.extTimerQuery.TIME_ELAPSED_EXT, q);
    passList.push({ name: passName, query: q });
    return q;
  }

  _endPassTimer(q) {
    if (!this.extTimerQuery || !q) return;
    this.gl.endQuery(this.extTimerQuery.TIME_ELAPSED_EXT);
  }

  pollGpuTimers() {
    if (!this.extTimerQuery || this._pendingQueries.length === 0) return;
    const gl = this.gl;
    const ext = this.extTimerQuery;
    const disjoint = Boolean(gl.getParameter(ext.GPU_DISJOINT_EXT));

    if (disjoint) {
      for (const bundle of this._pendingQueries) {
        for (const item of bundle.queries) gl.deleteQuery(item.query);
      }
      this._pendingQueries.length = 0;
      return;
    }

    while (this._pendingQueries.length > 0) {
      const bundle = this._pendingQueries[0];
      let allReady = true;
      for (const item of bundle.queries) {
        if (!gl.getQueryParameter(item.query, gl.QUERY_RESULT_AVAILABLE)) {
          allReady = false;
          break;
        }
      }
      if (!allReady) break;

      this._pendingQueries.shift();
      const passes = {};
      let totalMs = 0.0;
      for (const item of bundle.queries) {
        const ns = gl.getQueryParameter(item.query, gl.QUERY_RESULT) || 0;
        const ms = ns / 1e6;
        passes[item.name] = (passes[item.name] || 0) + ms;
        totalMs += ms;
        gl.deleteQuery(item.query);
      }

      const result = { mode: bundle.mode, totalMs, passes };
      this.lastGpuTimings = result;
      if (this._gpuTimerCapture) {
        this._gpuTimerCapture.push(result);
      }
    }

    // Prevent unbounded growth if a buggy driver never marks queries available
    while (this._pendingQueries.length > 24) {
      const stale = this._pendingQueries.shift();
      for (const item of stale.queries) gl.deleteQuery(item.query);
    }
  }

  _bindCommonShipUniforms(progObj, cam, pose, matrices, opts, passW, passH) {
    const gl = this.gl;
    setMat4(gl, progObj, 'uModel', matrices.modelMat4);
    setMat3(gl, progObj, 'uNormalMat', matrices.normalMat3);
    setMat4(gl, progObj, 'uViewProj', cam.viewProj);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.glb.textures.baseColor);
    setScalar(gl, progObj, 'uBaseColor', 0);

    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.glb.textures.metalRough);
    setScalar(gl, progObj, 'uMetalRough', 1);

    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, this.glb.textures.normal);
    setScalar(gl, progObj, 'uNormalMap', 2);

    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D, this.brushTex);
    setScalar(gl, progObj, 'uBrushTex', 3);

    setVec3(gl, progObj, 'uCamPos', cam.camPos);
    setScalar(gl, progObj, 'uClipWaterline', cam.clipWaterline ? 1.0 : 0.0);
    setScalar(gl, progObj, 'uWaterDarken', cam.waterDarken ? 1.0 : 0.0);
    setScalar(gl, progObj, 'uNormalStrength', opts.normalStrength ?? 0.60);
    setScalar(gl, progObj, 'uExposure', pose.exposure);

    setVec3(gl, progObj, 'uSunDir', pose.sunDir);
    setVec3(gl, progObj, 'uSunColor', pose.sunColor);
    setScalar(gl, progObj, 'uSunIntensity', pose.sunIntensity);
    setVec3(gl, progObj, 'uSkyColor', pose.skyColor);
    setVec3(gl, progObj, 'uGroundColor', pose.groundColor);
    setScalar(gl, progObj, 'uAmbIntensity', pose.ambIntensity);

    setVec3(gl, progObj, 'uLampPos', pose.lampPos);
    setVec3(gl, progObj, 'uLampColor', pose.lampColor);
    setScalar(gl, progObj, 'uLampIntensity', pose.lampIntensity);
    setScalar(gl, progObj, 'uLampRadius', pose.lampRadius);

    setScalar(gl, progObj, 'uStrokeStrength', opts.strokeStrength ?? 1.0);
    setVec2(gl, progObj, 'uStrokeScale', opts.strokeScale || [3.6, 5.8]);
    setVec2(gl, progObj, 'uViewportSize', passW, passH);
  }

  // Renders the ship (and optional Kuwahara post-pass) into fbos, returning the ship RGBA texture to composite.
  _renderShipToTexture(fbos, mode, cam, pose, matrices, opts, passTimers, kuwScale = 1.0) {
    const gl = this.gl;
    const w = fbos.width;
    const h = fbos.height;
    let drawCalls = 0;

    const kuwRadius = Math.max(0.5, (opts.kuwRadius ?? 4.5) * kuwScale);
    const kuwMix = opts.kuwMix ?? 0.80;
    const t7OriginalDiag = Boolean(opts.t7OriginalDiag);
    const t7FixedCropDiag = Boolean(opts.t7FixedCropDiag) || t7OriginalDiag;
    const straightAlphaDiag = Boolean(opts.straightAlphaDiag) || t7OriginalDiag;
    const fixMat2SR = t7OriginalDiag ? false : Boolean(opts.fixMat2SR);

    const { shipBboxPx, scissorRectGl } = this.computeProjectedShipRect(
      matrices.modelMat4,
      cam.viewProj,
      w,
      h,
      kuwRadius,
      t7FixedCropDiag
    );

    gl.disable(gl.SCISSOR_TEST);
    gl.disable(gl.BLEND);
    gl.disable(gl.CULL_FACE);
    gl.colorMask(true, true, true, true);

    if (mode === 'bg_only') {
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.shipRawFbo);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      return {
        shipTex: fbos.shipRawTex,
        drawCalls: 0,
        shipBboxPx,
        scissorRectGl: null,
        forceShipOnly: false,
      };
    }

    if (mode === 'depth') {
      const qShip = this._beginPassTimer(passTimers, 'ship');
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.depthFbo);
      gl.viewport(0, 0, w, h);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      gl.depthMask(true);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      const prog = this.programs.progMask;
      gl.useProgram(prog.program);
      setMat4(gl, prog, 'uModel', matrices.modelMat4);
      setMat3(gl, prog, 'uNormalMat', matrices.normalMat3);
      setMat4(gl, prog, 'uViewProj', cam.viewProj);
      setScalar(gl, prog, 'uClipWaterline', cam.clipWaterline ? 1.0 : 0.0);
      setScalar(gl, prog, 'uMaskMode', 1);

      gl.bindVertexArray(this.glb.vao);
      gl.drawElements(gl.TRIANGLES, this.glb.indexCount, this.glb.indexType, 0);
      gl.bindVertexArray(null);
      drawCalls += 1;
      this._endPassTimer(qShip);

      return {
        shipTex: fbos.depthTex,
        drawCalls,
        shipBboxPx,
        scissorRectGl: null,
        forceShipOnly: true,
      };
    }

    // Choose ship shader program
    let prog;
    let f3ModeVal = 0;
    let isMask = false;
    if (mode === 'mask') {
      prog = this.programs.progMask;
      isMask = true;
    } else if (mode === 'f1') {
      prog = this.programs.progF1;
    } else if (mode in F3_MODE_MAP) {
      prog = this.programs.progF3;
      f3ModeVal = F3_MODE_MAP[mode];
    } else {
      // 'f0_off' or 'f0_on'
      prog = this.programs.progF0;
    }

    // Pass 1: Render ship into 4x MSAA FBO (or single-sampled noMsaaFbo for verbatim T7 diagnostic)
    const qShip = this._beginPassTimer(passTimers, 'ship');
    const useNoMsaa = t7OriginalDiag;
    const renderTargetFbo = useNoMsaa ? this._ensureNoMsaaFbo(fbos) : fbos.msaaFbo;

    gl.bindFramebuffer(gl.FRAMEBUFFER, renderTargetFbo);
    gl.viewport(0, 0, w, h);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LESS);
    gl.depthMask(true);
    gl.clearColor(0.0, 0.0, 0.0, 0.0);
    gl.clearDepth(1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    gl.useProgram(prog.program);
    if (isMask) {
      setMat4(gl, prog, 'uModel', matrices.modelMat4);
      setMat3(gl, prog, 'uNormalMat', matrices.normalMat3);
      setMat4(gl, prog, 'uViewProj', cam.viewProj);
      setScalar(gl, prog, 'uClipWaterline', cam.clipWaterline ? 1.0 : 0.0);
      setScalar(gl, prog, 'uMaskMode', 0);
    } else {
      this._bindCommonShipUniforms(prog, cam, pose, matrices, opts, w, h);
      if (prog === this.programs.progF3) {
        setScalar(gl, prog, 'uF3Mode', f3ModeVal);
      }
    }

    gl.bindVertexArray(this.glb.vao);
    gl.drawElements(gl.TRIANGLES, this.glb.indexCount, this.glb.indexType, 0);
    gl.bindVertexArray(null);
    drawCalls += 1;

    let resolvedShipTex;
    if (useNoMsaa) {
      resolvedShipTex = fbos.noMsaaTex;
    } else {
      // Resolve MSAA color renderbuffer to single-sampled shipRawTex
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fbos.msaaFbo);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, fbos.shipRawFbo);
      gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
      resolvedShipTex = fbos.shipRawTex;
    }
    this._endPassTimer(qShip);

    if (mode !== 'f0_on') {
      return {
        shipTex: resolvedShipTex,
        drawCalls,
        shipBboxPx,
        scissorRectGl: null,
        forceShipOnly: isMask,
      };
    }

    // F0 ON: Structure Tensor + Anisotropic Kuwahara restricted to dynamic projected scissor rect
    // Clear both intermediate FBOs to strict (0,0,0,0) with SCISSOR_TEST disabled for zero-diff background
    gl.disable(gl.DEPTH_TEST);
    gl.depthMask(false);
    gl.disable(gl.SCISSOR_TEST);
    gl.viewport(0, 0, w, h);
    gl.clearColor(0.0, 0.0, 0.0, 0.0);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.tensorFbo);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.shipKuwFbo);
    gl.clear(gl.COLOR_BUFFER_BIT);

    if (scissorRectGl.width > 0 && scissorRectGl.height > 0) {
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(scissorRectGl.x, scissorRectGl.y, scissorRectGl.width, scissorRectGl.height);
      gl.bindVertexArray(this.fullscreenVao);

      // Pass 2: Structure Tensor
      const qTensor = this._beginPassTimer(passTimers, 'tensor');
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.tensorFbo);
      const pTensor = this.programs.progTensor;
      gl.useProgram(pTensor.program);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, resolvedShipTex);
      setScalar(gl, pTensor, 'uShipFbo', 0);
      setVec2(gl, pTensor, 'uTexel', 1.0 / w, 1.0 / h);
      setScalar(gl, pTensor, 'uT7OriginalMode', t7OriginalDiag ? 1 : 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      drawCalls += 1;
      this._endPassTimer(qTensor);

      // Pass 3: Anisotropic Kuwahara
      const qKuw = this._beginPassTimer(passTimers, 'kuwahara');
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.shipKuwFbo);
      const pKuw = this.programs.progKuw;
      gl.useProgram(pKuw.program);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, resolvedShipTex);
      setScalar(gl, pKuw, 'uShipFbo', 0);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, fbos.tensorTex);
      setScalar(gl, pKuw, 'uTensorFbo', 1);
      setVec2(gl, pKuw, 'uTexel', 1.0 / w, 1.0 / h);
      setScalar(gl, pKuw, 'uRadius', kuwRadius);
      setScalar(gl, pKuw, 'uMixWeight', kuwMix);
      setScalar(gl, pKuw, 'uBristleStrength', opts.bristleStrength ?? 1.0);
      setScalar(gl, pKuw, 'uFixMat2SR', fixMat2SR ? 1 : 0);
      setScalar(gl, pKuw, 'uPremultOutput', straightAlphaDiag ? 0 : 1);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      drawCalls += 1;
      this._endPassTimer(qKuw);

      gl.bindVertexArray(null);
      gl.disable(gl.SCISSOR_TEST);
    }

    return {
      shipTex: fbos.shipKuwTex,
      drawCalls,
      shipBboxPx,
      scissorRectGl,
      forceShipOnly: false,
    };
  }

  _compositeToTarget(targetFbo, vpW, vpH, shipTex, cam, opts, forceShipOnly, scissorOpt, passTimers) {
    const gl = this.gl;
    const t7OriginalDiag = Boolean(opts.t7OriginalDiag);
    const straightAlphaDiag = Boolean(opts.straightAlphaDiag) || t7OriginalDiag;
    const shipOnly = forceShipOnly || Boolean(opts.shipOnly);

    const qComp = this._beginPassTimer(passTimers, 'composite');
    gl.bindFramebuffer(gl.FRAMEBUFFER, targetFbo);
    gl.viewport(0, 0, vpW, vpH);
    gl.disable(gl.DEPTH_TEST);
    gl.depthMask(false);
    gl.disable(gl.CULL_FACE);
    gl.disable(gl.BLEND);

    if (scissorOpt) {
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(scissorOpt.x, scissorOpt.y, scissorOpt.width, scissorOpt.height);
    } else {
      gl.disable(gl.SCISSOR_TEST);
    }

    const pComp = this.programs.progComp;
    gl.useProgram(pComp.program);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.bgAsset.texture);
    setScalar(gl, pComp, 'uBgTex', 0);

    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, shipTex);
    setScalar(gl, pComp, 'uShipTex', 1);

    setScalar(gl, pComp, 'uHasBgTex', cam.hasBgTex ? 1 : 0);
    setVec3(gl, pComp, 'uNeutralColor', opts.neutralColor || cam.neutralColor);
    setScalar(gl, pComp, 'uPremultBlend', straightAlphaDiag ? 0 : 1);
    setScalar(gl, pComp, 'uShipOnly', shipOnly ? 1 : 0);
    setVec2(gl, pComp, 'uViewportSize', vpW, vpH);

    gl.bindVertexArray(this.fullscreenVao);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindVertexArray(null);

    if (scissorOpt) {
      gl.disable(gl.SCISSOR_TEST);
    }
    this._endPassTimer(qComp);
    return 1;
  }

  renderFrame(opts = {}) {
    if (!this.initialized) {
      throw new Error('ShipNPRRenderer.init() must complete before renderFrame()');
    }

    this.pollGpuTimers();

    const gl = this.gl;
    const scene = opts.scene || 'harbor_cruise';
    const mode = opts.mode || 'f3';
    const viewLayout = opts.viewLayout || 'single';
    const timeSec = Number.isFinite(opts.timeSec) ? opts.timeSec : 0.0;

    const w = this.width;
    const h = this.height;
    const pose = evaluateTimeline(scene, timeSec);
    const matrices = computeShipMatrices(pose);

    const recordTimers =
      Boolean(this.extTimerQuery) && opts.enableGpuTimer !== false && viewLayout === 'single';
    const passTimers = recordTimers ? [] : null;

    let totalDrawCalls = 0;
    let shipBboxPx = null;
    let scissorRectGl = null;
    let vramBytesEstimate = 0;

    if (viewLayout === 'quad') {
      const qFbos = this._ensureQuadFbos();
      const qW = qFbos.width;
      const qH = qFbos.height;
      const qCam = getCamera(scene, qW, qH);
      const kuwScale = qW / Math.max(1, w);

      // Clear full canvas first in case of odd dimensions
      gl.disable(gl.SCISSOR_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.0, 0.0, 0.0, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      // Exact match to index.html quadOverlay labels:
      // TL: f0_off, TR: f0_on, BL: f1, BR: f3
      const quads = [
        { mode: QUAD_LAYOUT_MODES[0], dstX0: 0, dstY0: h - qH, dstX1: qW, dstY1: h },
        { mode: QUAD_LAYOUT_MODES[1], dstX0: qW, dstY0: h - qH, dstX1: w, dstY1: h },
        { mode: QUAD_LAYOUT_MODES[2], dstX0: 0, dstY0: 0, dstX1: qW, dstY1: h - qH },
        { mode: QUAD_LAYOUT_MODES[3], dstX0: qW, dstY0: 0, dstX1: w, dstY1: h - qH },
      ];

      for (const q of quads) {
        const res = this._renderShipToTexture(
          qFbos,
          q.mode,
          qCam,
          pose,
          matrices,
          opts,
          null,
          kuwScale
        );
        totalDrawCalls += res.drawCalls;
        totalDrawCalls += this._compositeToTarget(
          qFbos.shipAltFbo,
          qW,
          qH,
          res.shipTex,
          qCam,
          opts,
          res.forceShipOnly,
          null,
          null
        );

        gl.disable(gl.SCISSOR_TEST);
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, qFbos.shipAltFbo);
        gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
        gl.blitFramebuffer(
          0,
          0,
          qW,
          qH,
          q.dstX0,
          q.dstY0,
          q.dstX1,
          q.dstY1,
          gl.COLOR_BUFFER_BIT,
          gl.NEAREST
        );

        if (q.mode === 'f0_on') {
          scissorRectGl = res.scissorRectGl;
        }
      }
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);

      const fullCam = getCamera(scene, w, h);
      const rectInfo = this.computeProjectedShipRect(
        matrices.modelMat4,
        fullCam.viewProj,
        w,
        h,
        opts.kuwRadius ?? 4.5,
        Boolean(opts.t7FixedCropDiag) || Boolean(opts.t7OriginalDiag)
      );
      shipBboxPx = rectInfo.shipBboxPx;
      vramBytesEstimate =
        this._computeVramBreakdown(w, h).sharedBaseBytes +
        this._computeVramBreakdown(qW, qH).f0OnExtraFboBytes +
        this.brushVramBytes;
    } else if (viewLayout === 'split') {
      const cam = getCamera(scene, w, h);
      const modeA = opts.modeA || 'f0_off';
      const modeB = opts.modeB || 'f3';
      const splitPos = clamp(Number.isFinite(opts.splitPos) ? opts.splitPos : 0.5, 0.0, 1.0);
      const splitX = Math.round(splitPos * w);

      // Render left half (modeA)
      if (splitX > 0) {
        const resA = this._renderShipToTexture(this.fbos, modeA, cam, pose, matrices, opts, null, 1.0);
        totalDrawCalls += resA.drawCalls;
        shipBboxPx = resA.shipBboxPx;
        if (resA.scissorRectGl) scissorRectGl = resA.scissorRectGl;
        totalDrawCalls += this._compositeToTarget(
          null,
          w,
          h,
          resA.shipTex,
          cam,
          opts,
          resA.forceShipOnly,
          { x: 0, y: 0, width: splitX, height: h },
          null
        );
      }

      // Render right half (modeB)
      if (splitX < w) {
        const resB = this._renderShipToTexture(this.fbos, modeB, cam, pose, matrices, opts, null, 1.0);
        totalDrawCalls += resB.drawCalls;
        shipBboxPx = resB.shipBboxPx;
        if (resB.scissorRectGl) scissorRectGl = resB.scissorRectGl;
        totalDrawCalls += this._compositeToTarget(
          null,
          w,
          h,
          resB.shipTex,
          cam,
          opts,
          resB.forceShipOnly,
          { x: splitX, y: 0, width: w - splitX, height: h },
          null
        );
      }

      vramBytesEstimate = Math.max(
        this._estimateVramForMode(modeA, w, h),
        this._estimateVramForMode(modeB, w, h)
      );
    } else {
      // Single-view standard render
      const cam = getCamera(scene, w, h);
      const res = this._renderShipToTexture(this.fbos, mode, cam, pose, matrices, opts, passTimers, 1.0);
      totalDrawCalls += res.drawCalls;
      shipBboxPx = res.shipBboxPx;
      scissorRectGl = res.scissorRectGl;
      totalDrawCalls += this._compositeToTarget(
        null,
        w,
        h,
        res.shipTex,
        cam,
        opts,
        res.forceShipOnly,
        null,
        passTimers
      );
      vramBytesEstimate = this._estimateVramForMode(mode, w, h);
    }

    if (passTimers && passTimers.length > 0) {
      this._pendingQueries.push({ mode, queries: passTimers });
    }

    const gpuMs =
      this.lastGpuTimings && this.lastGpuTimings.mode === mode
        ? this.lastGpuTimings.totalMs
        : this.lastGpuTimings
          ? this.lastGpuTimings.totalMs
          : null;

    const telemetry = {
      scene,
      mode,
      viewLayout,
      timeSec: pose.timeSec,
      phase: pose.phase,
      width: w,
      height: h,
      drawCalls: totalDrawCalls,
      shipBboxPx,
      scissorRectGl,
      vramBytesEstimate,
      extraVramBytes: this._extraVramForMode(mode, w, h),
      gpuTimeMs: gpuMs,
      gpuPassesMs: this.lastGpuTimings ? { ...this.lastGpuTimings.passes } : null,
      pose,
    };
    this.lastTelemetry = telemetry;
    return telemetry;
  }

  projectLandmarks(landmarks, scene, timeSec, opts = {}) {
    if (!this.initialized || !this.glb) return [];
    const list = Array.isArray(landmarks) ? landmarks : landmarks?.landmarks || [];
    if (list.length === 0) return [];

    const checkOcclusion = opts.checkOcclusion !== false;
    const depthTolerance = opts.depthTolerance ?? 0.0008;
    const w = this.width;
    const h = this.height;

    const cam = getCamera(scene, w, h);
    const pose = evaluateTimeline(scene, timeSec);
    const { modelMat4, normalMat3 } = computeShipMatrices(pose);

    const posArr = this.glb.positions;
    const normArr = this.glb.normals;
    const idxArr = this.glb.indices;
    const maxTris = this.glb.triangleCount;
    const camPos = cam.camPos;

    const xformPos = (ox, oy, oz) => [
      modelMat4[0] * ox + modelMat4[4] * oy + modelMat4[8] * oz + modelMat4[12],
      modelMat4[1] * ox + modelMat4[5] * oy + modelMat4[9] * oz + modelMat4[13],
      modelMat4[2] * ox + modelMat4[6] * oy + modelMat4[10] * oz + modelMat4[14],
    ];

    const xformNorm = (nx, ny, nz) => {
      const wx = normalMat3[0] * nx + normalMat3[3] * ny + normalMat3[6] * nz;
      const wy = normalMat3[1] * nx + normalMat3[4] * ny + normalMat3[7] * nz;
      const wz = normalMat3[2] * nx + normalMat3[5] * ny + normalMat3[8] * nz;
      const len = Math.hypot(wx, wy, wz);
      return len > 1e-12 ? [wx / len, wy / len, wz / len] : [0.0, 0.0, 1.0];
    };

    // Pass 1: Evaluate all landmark 3D positions, normals, projections, and tight pixel bounds on CPU
    const out = new Array(list.length);
    const queryCoords = new Array(list.length);
    let minIx = w;
    let maxIx = -1;
    let minIy = h;
    let maxIy = -1;

    for (let k = 0; k < list.length; k++) {
      const lm = list[k];
      const ti = lm.triIdx | 0;
      const bary = lm.bary || [1 / 3, 1 / 3, 1 / 3];
      const b0 = bary[0];
      const b1 = bary[1];
      const b2 = bary[2];

      let objPos;
      let objFaceNorm;
      let objSmoothNorm;
      let v0;
      let v1;
      let v2;

      if (ti >= 0 && ti < maxTris) {
        const i0 = idxArr[3 * ti];
        const i1 = idxArr[3 * ti + 1];
        const i2 = idxArr[3 * ti + 2];

        v0 = [posArr[3 * i0], posArr[3 * i0 + 1], posArr[3 * i0 + 2]];
        v1 = [posArr[3 * i1], posArr[3 * i1 + 1], posArr[3 * i1 + 2]];
        v2 = [posArr[3 * i2], posArr[3 * i2 + 1], posArr[3 * i2 + 2]];

        objPos = [
          b0 * v0[0] + b1 * v1[0] + b2 * v2[0],
          b0 * v0[1] + b1 * v1[1] + b2 * v2[1],
          b0 * v0[2] + b1 * v1[2] + b2 * v2[2],
        ];

        const e1x = v1[0] - v0[0];
        const e1y = v1[1] - v0[1];
        const e1z = v1[2] - v0[2];
        const e2x = v2[0] - v0[0];
        const e2y = v2[1] - v0[1];
        const e2z = v2[2] - v0[2];
        const fnx = e1y * e2z - e1z * e2y;
        const fny = e1z * e2x - e1x * e2z;
        const fnz = e1x * e2y - e1y * e2x;
        const fnLen = Math.hypot(fnx, fny, fnz);
        objFaceNorm = fnLen > 1e-12 ? [fnx / fnLen, fny / fnLen, fnz / fnLen] : [0, 1, 0];

        const snx = b0 * normArr[3 * i0] + b1 * normArr[3 * i1] + b2 * normArr[3 * i2];
        const sny = b0 * normArr[3 * i0 + 1] + b1 * normArr[3 * i1 + 1] + b2 * normArr[3 * i2 + 1];
        const snz = b0 * normArr[3 * i0 + 2] + b1 * normArr[3 * i1 + 2] + b2 * normArr[3 * i2 + 2];
        const snLen = Math.hypot(snx, sny, snz);
        objSmoothNorm = snLen > 1e-12 ? [snx / snLen, sny / snLen, snz / snLen] : objFaceNorm;
      } else {
        objPos = lm.objPos || [0, 0, 0];
        objFaceNorm = lm.faceNormal || lm.objNormal || [0, 1, 0];
        objSmoothNorm = lm.objNormal || objFaceNorm;
        v0 = objPos;
        v1 = objPos;
        v2 = objPos;
      }

      const worldPos = xformPos(objPos[0], objPos[1], objPos[2]);
      const worldFaceNorm = xformNorm(objFaceNorm[0], objFaceNorm[1], objFaceNorm[2]);
      const worldSmoothNorm = xformNorm(objSmoothNorm[0], objSmoothNorm[1], objSmoothNorm[2]);

      const vx = camPos[0] - worldPos[0];
      const vy = camPos[1] - worldPos[1];
      const vz = camPos[2] - worldPos[2];
      const vLen = Math.hypot(vx, vy, vz);
      const viewDir = vLen > 1e-12 ? [vx / vLen, vy / vLen, vz / vLen] : [0, -1, 0];
      const ndv =
        worldFaceNorm[0] * viewDir[0] +
        worldFaceNorm[1] * viewDir[1] +
        worldFaceNorm[2] * viewDir[2];
      const ndvSmooth =
        worldSmoothNorm[0] * viewDir[0] +
        worldSmoothNorm[1] * viewDir[1] +
        worldSmoothNorm[2] * viewDir[2];

      const proj = projectWorldPoint(worldPos, cam.viewProj, w, h);
      const s0 = projectWorldPoint(xformPos(v0[0], v0[1], v0[2]), cam.viewProj, w, h);
      const s1 = projectWorldPoint(xformPos(v1[0], v1[1], v1[2]), cam.viewProj, w, h);
      const s2 = projectWorldPoint(xformPos(v2[0], v2[1], v2[2]), cam.viewProj, w, h);

      let triAreaPx = 0.0;
      if (Number.isFinite(s0.sx) && Number.isFinite(s1.sx) && Number.isFinite(s2.sx)) {
        triAreaPx =
          0.5 *
          Math.abs((s1.sx - s0.sx) * (s2.sy - s0.sy) - (s2.sx - s0.sx) * (s1.sy - s0.sy));
      }

      const clippedWaterline = Boolean(cam.clipWaterline && worldPos[2] < 0.0);
      let qCoord = null;
      if (checkOcclusion && proj.inBounds && !clippedWaterline) {
        const ix = Math.floor(proj.sx);
        const iy = Math.floor(h - proj.sy);
        if (ix >= 0 && ix < w && iy >= 0 && iy < h) {
          qCoord = [ix, iy];
          if (ix < minIx) minIx = ix;
          if (ix > maxIx) maxIx = ix;
          if (iy < minIy) minIy = iy;
          if (iy > maxIy) maxIy = iy;
        }
      }
      queryCoords[k] = qCoord;

      out[k] = {
        id: lm.id,
        category: lm.category,
        label: lm.label,
        triIdx: ti,
        bary: [b0, b1, b2],
        objPos,
        worldPos,
        worldFaceNorm,
        worldSmoothNorm,
        sx: proj.sx,
        sy: proj.sy,
        ndcZ: proj.ndcZ,
        expectedFragZ: proj.fragZ,
        clipW: proj.clipW,
        inBounds: proj.inBounds,
        clippedWaterline,
        ndv,
        ndvSmooth,
        triAreaPx,
        vertsScreen: [
          [s0.sx, s0.sy],
          [s1.sx, s1.sy],
          [s2.sx, s2.sy],
        ],
        renderedDepth: null,
        depthDiff: null,
        hasDepthHit: false,
        occluded: !proj.inBounds || clippedWaterline,
        visible: proj.inBounds && !clippedWaterline,
      };
    }

    // Pass 2: Render single-sampled 24-bit depth once & read back only the tight landmark bounding box
    if (checkOcclusion && maxIx >= minIx && maxIy >= minIy) {
      const gl = this.gl;
      gl.disable(gl.SCISSOR_TEST);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbos.depthFbo);
      gl.viewport(0, 0, w, h);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      gl.depthMask(true);
      gl.colorMask(true, true, true, true);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      const prog = this.programs.progMask;
      gl.useProgram(prog.program);
      setMat4(gl, prog, 'uModel', modelMat4);
      setMat3(gl, prog, 'uNormalMat', normalMat3);
      setMat4(gl, prog, 'uViewProj', cam.viewProj);
      setScalar(gl, prog, 'uClipWaterline', cam.clipWaterline ? 1.0 : 0.0);
      setScalar(gl, prog, 'uMaskMode', 1);

      gl.bindVertexArray(this.glb.vao);
      gl.drawElements(gl.TRIANGLES, this.glb.indexCount, this.glb.indexType, 0);
      gl.bindVertexArray(null);

      const readW = maxIx - minIx + 1;
      const readH = maxIy - minIy + 1;
      const neededBytes = readW * readH * 4;
      if (!this._depthReadBuf || this._depthReadBuf.length < neededBytes) {
        this._depthReadBuf = new Uint8Array(neededBytes);
      }
      gl.readPixels(minIx, minIy, readW, readH, gl.RGBA, gl.UNSIGNED_BYTE, this._depthReadBuf);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);

      const depthBuf = this._depthReadBuf;
      for (let k = 0; k < list.length; k++) {
        const qCoord = queryCoords[k];
        if (!qCoord) continue;
        const entry = out[k];
        const off = ((qCoord[1] - minIy) * readW + (qCoord[0] - minIx)) * 4;
        const r = depthBuf[off];
        const g = depthBuf[off + 1];
        const b = depthBuf[off + 2];
        const a = depthBuf[off + 3];
        if (a > 0) {
          const renderedDepth = ((r << 16) | (g << 8) | b) / 16777215.0;
          const occluded = !(entry.expectedFragZ <= renderedDepth + depthTolerance);
          entry.renderedDepth = renderedDepth;
          entry.depthDiff = entry.expectedFragZ - renderedDepth;
          entry.hasDepthHit = true;
          entry.occluded = occluded;
          entry.visible = !occluded;
        } else {
          entry.renderedDepth = 1.0;
          entry.depthDiff = null;
          entry.hasDepthHit = false;
          entry.occluded = true;
          entry.visible = false;
        }
      }
    }

    return out;
  }

  readCanvasRGBA() {
    const gl = this.gl;
    const w = this.width;
    const h = this.height;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const raw = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, raw);

    // Flip Y so row 0 corresponds to top of screen
    const flipped = new Uint8Array(w * h * 4);
    const rowBytes = w * 4;
    for (let y = 0; y < h; y++) {
      const srcOff = (h - 1 - y) * rowBytes;
      const dstOff = y * rowBytes;
      flipped.set(raw.subarray(srcOff, srcOff + rowBytes), dstOff);
    }
    return flipped;
  }

  async _runSingleBenchmark(width, height, mode, cfg) {
    const gl = this.gl;
    const scene = cfg.scene || 'harbor_cruise';
    const warmupFrames = cfg.warmupFrames ?? 20;
    const rounds = cfg.rounds ?? 3;
    const measureFrames = cfg.measureFrames ?? 90;
    const useRaf = cfg.useRaf !== false;
    const syncFinish = Boolean(cfg.syncFinish || cfg.glFinish);
    const baseOpts = {
      scene,
      mode,
      viewLayout: 'single',
      kuwRadius: cfg.kuwRadius ?? 4.5,
      kuwMix: cfg.kuwMix ?? 0.80,
      strokeStrength: cfg.strokeStrength ?? 1.0,
      strokeScale: cfg.strokeScale || [3.6, 5.8],
      normalStrength: cfg.normalStrength ?? 0.60,
      fixMat2SR: Boolean(cfg.fixMat2SR),
      t7FixedCropDiag: Boolean(cfg.t7FixedCropDiag),
      straightAlphaDiag: Boolean(cfg.straightAlphaDiag),
      t7OriginalDiag: Boolean(cfg.t7OriginalDiag),
      shipOnly: false,
      enableGpuTimer: true,
    };

    this.resize(width, height);

    // Warmup frames (discard timings)
    for (let i = 0; i < warmupFrames; i++) {
      const t = 0.5 + (i / Math.max(1, warmupFrames - 1)) * 9.0;
      this.renderFrame({ ...baseOpts, timeSec: t, enableGpuTimer: false });
      if (syncFinish) gl.finish();
      if (useRaf) await nextAnimationFrame();
    }
    if (this.extTimerQuery) {
      gl.finish();
      this.pollGpuTimers();
    }

    const allCpuMs = [];
    const allRafMs = [];
    const allGpuMs = [];
    const passBuckets = { ship: [], tensor: [], kuwahara: [], composite: [] };
    const shipWidths = [];
    const scissorAreas = [];
    const roundsSummary = [];
    let drawCalls = 0;

    for (let r = 0; r < rounds; r++) {
      if (typeof cfg.onProgress === 'function') {
        cfg.onProgress({ width, height, mode, round: r + 1, rounds, scene });
      }

      const roundCpu = [];
      const roundRaf = [];
      const roundGpuCaptured = [];
      this._gpuTimerCapture = roundGpuCaptured;

      let prevRafTs = useRaf ? await nextAnimationFrame() : performance.now();

      for (let f = 0; f < measureFrames; f++) {
        const t = 0.5 + (f / Math.max(1, measureFrames - 1)) * 9.0;
        const t0 = performance.now();
        const tel = this.renderFrame({ ...baseOpts, timeSec: t });
        if (syncFinish) gl.finish();
        const t1 = performance.now();

        const cpuDt = t1 - t0;
        roundCpu.push(cpuDt);
        allCpuMs.push(cpuDt);

        drawCalls = tel.drawCalls;
        if (tel.shipBboxPx && Number.isFinite(tel.shipBboxPx.width)) {
          shipWidths.push(tel.shipBboxPx.width);
        }
        if (tel.scissorRectGl && Number.isFinite(tel.scissorRectGl.width)) {
          scissorAreas.push(tel.scissorRectGl.width * tel.scissorRectGl.height);
        }

        if (useRaf) {
          const nowTs = await nextAnimationFrame();
          const rafDt = nowTs - prevRafTs;
          prevRafTs = nowTs;
          roundRaf.push(rafDt);
          allRafMs.push(rafDt);
        }
      }

      // Drain remaining GPU timer queries for this round
      if (this.extTimerQuery) {
        gl.flush();
        for (let wait = 0; wait < 6 && this._pendingQueries.length > 0; wait++) {
          this.pollGpuTimers();
          if (this._pendingQueries.length > 0) {
            await nextAnimationFrame();
          }
        }
        this.pollGpuTimers();
      }
      this._gpuTimerCapture = null;

      const roundGpuVals = [];
      for (const g of roundGpuCaptured) {
        if (g.mode !== mode) continue;
        roundGpuVals.push(g.totalMs);
        allGpuMs.push(g.totalMs);
        for (const pName of Object.keys(passBuckets)) {
          if (Number.isFinite(g.passes[pName])) {
            passBuckets[pName].push(g.passes[pName]);
          }
        }
      }

      roundsSummary.push({
        round: r + 1,
        cpu: summarizeNumbers(roundCpu),
        raf: summarizeNumbers(roundRaf),
        gpu: summarizeNumbers(roundGpuVals),
      });
    }

    const cpuStats = summarizeNumbers(allCpuMs);
    const rafStats = summarizeNumbers(allRafMs);
    const gpuStats = summarizeNumbers(allGpuMs);
    const shipWidthStats = summarizeNumbers(shipWidths);
    const scissorStats = summarizeNumbers(scissorAreas);

    const gpuPassesMedianMs = {};
    for (const [k, arr] of Object.entries(passBuckets)) {
      gpuPassesMedianMs[k] = arr.length > 0 ? summarizeNumbers(arr).median : null;
    }

    const primaryStats = syncFinish || !useRaf ? cpuStats : rafStats;
    const env = this.getEnvironmentInfo();
    const vramBr = this._computeVramBreakdown(width, height);
    const extraVramBytes = this._extraVramForMode(mode, width, height);
    const vramBytesEstimate = this._estimateVramForMode(mode, width, height);
    const loadedBytes = (this.glb ? this.glb.fileBytes : 0) + (this.bgAsset ? this.bgAsset.fileBytes : 0);

    return {
      resolution: `${width}x${height}`,
      width,
      height,
      mode,
      scene,
      rounds,
      warmupFrames,
      measureFrames,
      syncFinish,
      // Primary summary metrics (compatible with app.js benchmark table and QA scripts)
      medianMs: primaryStats.median,
      p95Ms: primaryStats.p95,
      minMs: primaryStats.min,
      maxMs: primaryStats.max,
      meanMs: primaryStats.mean,
      // Explicit separated CPU, RAF, and GPU timing stats
      cpuMedianMs: cpuStats.median,
      cpuP95Ms: cpuStats.p95,
      cpuMinMs: cpuStats.min,
      cpuMaxMs: cpuStats.max,
      rafMedianMs: rafStats.median,
      rafP95Ms: rafStats.p95,
      rafMinMs: rafStats.min,
      rafMaxMs: rafStats.max,
      gpuMedianMs: gpuStats.median,
      gpuP95Ms: gpuStats.p95,
      gpuMinMs: gpuStats.min,
      gpuMaxMs: gpuStats.max,
      gpuPassesMedianMs,
      roundsSummary,
      drawCalls,
      shipWidthPx: shipWidthStats.median,
      shipWidthPxStats: shipWidthStats,
      scissorAreaPxStats: {
        ...scissorStats,
        pctOfViewport:
          scissorStats.median !== null && width * height > 0
            ? (scissorStats.median * 100.0) / (width * height)
            : null,
      },
      loadedBytes,
      baseVramBytes: vramBr.sharedBaseBytes,
      extraVramBytes,
      vramBytesEstimate,
      isSoftwareRenderer: env.isSoftwareRenderer,
    };
  }

  async runBenchmark(cfg = {}) {
    if (!this.initialized) {
      throw new Error('ShipNPRRenderer.init() must complete before runBenchmark()');
    }

    const isMulti = Array.isArray(cfg.resolutions) || Array.isArray(cfg.modes);
    const resolutions = Array.isArray(cfg.resolutions)
      ? cfg.resolutions
      : [[cfg.width || this.width, cfg.height || this.height]];
    const modes = Array.isArray(cfg.modes)
      ? cfg.modes
      : [cfg.mode || MODES[0]];

    const prevW = this.width;
    const prevH = this.height;
    const results = [];

    try {
      for (const resPair of resolutions) {
        const w = Array.isArray(resPair) ? resPair[0] : resPair.width;
        const h = Array.isArray(resPair) ? resPair[1] : resPair.height;
        for (const mode of modes) {
          const entry = await this._runSingleBenchmark(w, h, mode, cfg);
          results.push(entry);
        }
      }
    } finally {
      if (cfg.restoreSize !== false) {
        this.resize(prevW, prevH);
      }
    }

    const env = this.getEnvironmentInfo();
    if (!isMulti && results.length === 1) {
      return {
        ...results[0],
        results,
        environment: env,
      };
    }

    return {
      results,
      environment: env,
      config: {
        scene: cfg.scene || 'harbor_cruise',
        resolutions,
        modes,
        rounds: cfg.rounds ?? 3,
        warmupFrames: cfg.warmupFrames ?? 20,
        measureFrames: cfg.measureFrames ?? 90,
        syncFinish: Boolean(cfg.syncFinish || cfg.glFinish),
      },
    };
  }

  getEnvironmentInfo() {
    const gl = this.gl;
    const glVendor = gl.getParameter(gl.VENDOR) || '';
    const glRenderer = gl.getParameter(gl.RENDERER) || '';
    const unmaskedVendor = this.extDebugInfo
      ? gl.getParameter(this.extDebugInfo.UNMASKED_VENDOR_WEBGL) || glVendor
      : glVendor;
    const unmaskedRenderer = this.extDebugInfo
      ? gl.getParameter(this.extDebugInfo.UNMASKED_RENDERER_WEBGL) || glRenderer
      : glRenderer;
    const isSoftwareRenderer = SOFTWARE_RENDERER_RE.test(`${unmaskedRenderer} ${glRenderer}`);

    const glbFileBytes = this.glb ? this.glb.fileBytes : 0;
    const bgFileBytes = this.bgAsset ? this.bgAsset.fileBytes : 0;

    return {
      userAgent: typeof navigator !== 'undefined' ? navigator.userAgent : '',
      vendor: unmaskedVendor,
      renderer: unmaskedRenderer,
      unmaskedVendor,
      unmaskedRenderer,
      glVendor,
      glRenderer,
      glVersion: gl.getParameter(gl.VERSION) || '',
      shadingLanguageVersion: gl.getParameter(gl.SHADING_LANGUAGE_VERSION) || '',
      isSoftwareRenderer,
      isSoftware: isSoftwareRenderer,
      maxTextureSize: this.maxTextureSize,
      maxSamples: this.maxSamples,
      msaaSamples: this.msaaSamples,
      hasTimerQuery: Boolean(this.extTimerQuery),
      hasGpuTimer: Boolean(this.extTimerQuery),
      hasAniso: Boolean(this.extAniso),
      anisotropyApplied: this.glb ? this.glb.anisotropyApplied : 1.0,
      width: this.width,
      height: this.height,
      assetStats: this.glb
        ? {
            glbFileBytes,
            bgFileBytes,
            totalLoadedBytes: glbFileBytes + bgFileBytes,
            triangleCount: this.glb.triangleCount,
            vertexCount: this.glb.vertexCount,
            indexCount: this.glb.indexCount,
            geometryVramBytes: this.glb.geometryVramBytes,
            textureVramBytes: this.glb.textureVramBytes,
            bboxMin: this.glb.bboxMin,
            bboxMax: this.glb.bboxMax,
            textures: this.glb.textureInfo,
            bgWidth: this.bgAsset ? this.bgAsset.width : 0,
            bgHeight: this.bgAsset ? this.bgAsset.height : 0,
            brushSize: this.brushSize,
            brushVramBytes: this.brushVramBytes,
          }
        : null,
      vramBreakdown: this._computeVramBreakdown(this.width, this.height),
    };
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    const gl = this.gl;

    for (const bundle of this._pendingQueries) {
      for (const item of bundle.queries) gl.deleteQuery(item.query);
    }
    this._pendingQueries.length = 0;

    this._destroyPassFbos(this.fbos);
    this.fbos = null;
    this._destroyPassFbos(this.quadFbos);
    this.quadFbos = null;

    if (this.fullscreenVao) {
      gl.deleteVertexArray(this.fullscreenVao);
      this.fullscreenVao = null;
    }
    for (const p of Object.values(this.programs)) {
      if (p && p.program) gl.deleteProgram(p.program);
    }
    this.programs = {};

    if (this.glb) {
      this.glb.dispose();
      this.glb = null;
    }
    if (this.bgAsset && this.bgAsset.texture) {
      gl.deleteTexture(this.bgAsset.texture);
      this.bgAsset = null;
    }
    if (this.brushTex) {
      gl.deleteTexture(this.brushTex);
      this.brushTex = null;
    }
    this.initialized = false;
  }
}
