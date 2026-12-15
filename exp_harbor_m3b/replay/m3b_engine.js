/**
 * Starfire M3b Playback Engine — Mode A (M3 baseline policy) vs Mode B (Sliding-Window Cache,
 * Canonical Pose Sharing, Bounded Priority Queue, Cross-Camera Standby Window, & Epoch Cancellation).
 *
 * Strictly lossless: consumes exact M3 raw PNG layers from exp_harbor_m3/layers/runtime/ with zero
 * whole-frame composited screenshot caching, zero downscaling, and zero visual alteration.
 */
(() => {
  "use strict";

  const IDX = window.__M3B_INDEX__;
  const IMG_W = IDX.width, IMG_H = IDX.height;
  const DEPTH_STEP = IDX.depthStepM, ZTOL = IDX.zTolM;
  const LOADING_MIN = IDX.loadingSegment[0], LOADING_MAX = IDX.loadingSegment[1];

  // Exact IEC 61966-2-1 LUTs (identical to M3 Canvas2D baseline -> 0 LSB diff!)
  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const s = i / 255;
    SRGB_TO_LIN[i] = s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  }
  const LIN_TO_SRGB = new Uint8Array(4096);
  for (let i = 0; i < 4096; i++) {
    const x = i / 4095;
    const s = x <= 0.0031308 ? x * 12.92 : 1.055 * Math.pow(x, 1 / 2.4) - 0.055;
    LIN_TO_SRGB[i] = Math.max(0, Math.min(255, Math.round(s * 255)));
  }
  const linToU8 = (x) => LIN_TO_SRGB[Math.max(0, Math.min(4095, (x * 4095 + 0.5) | 0))];

  function otherCam(c) { return c === "Cam_E0_Work" ? "Cam_M1_Lookback" : "Cam_E0_Work"; }
  function pad3(n) { return String(n).padStart(3, "0"); }

  function decodeDepthArray(rg16Data, w, h) {
    const n = w * h;
    const z = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const k = i * 4;
      const u16 = (rg16Data[k] << 8) | rg16Data[k + 1];
      z[i] = u16 > 0 ? u16 * DEPTH_STEP : Infinity;
    }
    return z;
  }

  function fillAAFringeDepth(zIn, rgbaData, w, h, neighbor8) {
    const z = new Float32Array(zIn);
    const tmp = new Float32Array(w * h);
    for (let pass = 0; pass < 2; pass++) {
      let changed = false;
      tmp.set(z);
      for (let y = 0; y < h; y++) {
        const row = y * w;
        for (let x = 0; x < w; x++) {
          const i = row + x;
          if (rgbaData[i * 4 + 3] === 0 || Number.isFinite(z[i])) continue;
          let best = Infinity;
          if (x > 0 && z[i - 1] < best) best = z[i - 1];
          if (x + 1 < w && z[i + 1] < best) best = z[i + 1];
          if (y > 0 && z[i - w] < best) best = z[i - w];
          if (y + 1 < h && z[i + w] < best) best = z[i + w];
          if (neighbor8) {
            if (x > 0 && y > 0 && z[i - w - 1] < best) best = z[i - w - 1];
            if (x + 1 < w && y > 0 && z[i - w + 1] < best) best = z[i - w + 1];
            if (x > 0 && y + 1 < h && z[i + w - 1] < best) best = z[i + w - 1];
            if (x + 1 < w && y + 1 < h && z[i + w + 1] < best) best = z[i + w + 1];
          }
          if (Number.isFinite(best)) { tmp[i] = best; changed = true; }
        }
      }
      z.set(tmp);
      if (!changed) break;
    }
    return z;
  }

  // WebGL2 shaders (identical to M3 -> exact <=1 LSB / 0 LSB parity!)
  const VS_SRC = `#version 300 es
  precision highp float;
  const vec2 POS[3] = vec2[3](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
  void main() { gl_Position = vec4(POS[gl_VertexID], 0.0, 1.0); }`;

  const FS_SRC = `#version 300 es
  precision highp float;
  precision highp int;
  out vec4 fragColor;
  uniform sampler2D uPlate, uStaticRg16, uDeckMask, uShadowMask, uWaterMask;
  uniform sampler2D uDeckAlpha, uWaterRgba, uShipRgba, uShipRg16, uWorkerRgba, uWorkerRg16, uCrateRgba, uCrateRg16;
  uniform ivec2 uRes;
  uniform ivec4 uDeckRoi, uWaterRoi, uShipRoi, uWorkerRoi, uCrateRoi;
  uniform int uEnableBg, uEnableDeck, uEnableWater, uEnableShip, uEnableWorker, uEnableCrate;
  uniform int uDeckMode, uNeighbor8;
  uniform vec3 uDeckTint, uShadowFloor;
  float srgbToLinCh(float s) { return s <= 0.04045 ? (s / 12.92) : pow((s + 0.055) / 1.055, 2.4); }
  vec3 srgbToLin(vec3 c) { return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b)); }
  float linToSrgbCh(float x) {
    float c = clamp(x, 0.0, 1.0);
    return c <= 0.0031308 ? (c * 12.92) : (1.055 * pow(max(c, 1e-12), 1.0 / 2.4) - 0.055);
  }
  vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }
  float decodeZ(sampler2D rg16Tex, ivec2 q) {
    vec4 t = texelFetch(rg16Tex, q, 0);
    float u16 = floor(t.r * 255.0 + 0.5) * 256.0 + floor(t.g * 255.0 + 0.5);
    return u16 > 0.5 ? (u16 * 0.003) : 1e9;
  }
  float pass1Z(sampler2D rgbaTex, sampler2D rg16Tex, ivec2 q, ivec2 sz, bool n8) {
    float z0 = decodeZ(rg16Tex, q);
    if (z0 < 1e8) return z0;
    if (texelFetch(rgbaTex, q, 0).a <= 0.0) return 1e9;
    float best = 1e9;
    for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
      if ((dx == 0 && dy == 0) || (!n8 && dx != 0 && dy != 0)) continue;
      ivec2 nb = q + ivec2(dx, dy);
      if (nb.x >= 0 && nb.y >= 0 && nb.x < sz.x && nb.y < sz.y) best = min(best, decodeZ(rg16Tex, nb));
    }
    return best;
  }
  float filled2PassZ(sampler2D rgbaTex, sampler2D rg16Tex, ivec2 q, ivec2 sz, bool n8) {
    float z1 = pass1Z(rgbaTex, rg16Tex, q, sz, n8);
    if (z1 < 1e8) return z1;
    if (texelFetch(rgbaTex, q, 0).a <= 0.0) return 1e9;
    float best = 1e9;
    for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
      if ((dx == 0 && dy == 0) || (!n8 && dx != 0 && dy != 0)) continue;
      ivec2 nb = q + ivec2(dx, dy);
      if (nb.x >= 0 && nb.y >= 0 && nb.x < sz.x && nb.y < sz.y) best = min(best, pass1Z(rgbaTex, rg16Tex, nb, sz, n8));
    }
    return best;
  }
  void sampleActor(int en, sampler2D rT, sampler2D zT, ivec4 roi, ivec2 p, float sZ, float prio, bool n8, out float oK, out vec4 oC) {
    oK = 1e9; oC = vec4(0.0);
    if (en == 0) return;
    ivec2 rp = p - roi.xy;
    if (rp.x < 0 || rp.y < 0 || rp.x >= roi.z || rp.y >= roi.w) return;
    vec4 raw = texelFetch(rT, rp, 0);
    if (raw.a <= 0.0) return;
    float az = filled2PassZ(rT, zT, rp, roi.zw, n8);
    if (az <= sZ + 0.008) { oK = az + prio * 0.0001; oC = vec4(srgbToLin(raw.rgb), raw.a); }
  }
  void main() {
    ivec2 p = ivec2(int(gl_FragCoord.x), uRes.y - 1 - int(gl_FragCoord.y));
    vec3 plateSrgb = (uEnableBg != 0) ? texelFetch(uPlate, p, 0).rgb : vec3(0.0);
    if (uEnableDeck == 0 && (uEnableWater == 0 || uEnableShip == 0) && uEnableShip == 0 && uEnableWorker == 0 && uEnableCrate == 0) {
      fragColor = vec4(plateSrgb, 1.0); return;
    }
    bool touched = false;
    vec3 col = srgbToLin(plateSrgb);
    if (uEnableDeck != 0) {
      ivec2 dp = p - uDeckRoi.xy;
      if (dp.x >= 0 && dp.y >= 0 && dp.x < uDeckRoi.z && dp.y < uDeckRoi.w) {
        if (texelFetch(uDeckMask, p, 0).r > 0.5 && texelFetch(uShadowMask, p, 0).r <= 0.5) {
          float a = texelFetch(uDeckAlpha, dp, 0).r;
          if (a > 0.0) { col = col * (1.0 - a) + ((uDeckMode == 1) ? (col * uDeckTint) : uShadowFloor) * a; touched = true; }
        }
      }
    }
    if (uEnableWater != 0 && uEnableShip != 0) {
      ivec2 wp = p - uWaterRoi.xy;
      if (wp.x >= 0 && wp.y >= 0 && wp.x < uWaterRoi.z && wp.y < uWaterRoi.w) {
        if (texelFetch(uWaterMask, p, 0).r > 0.5) {
          vec4 wr = texelFetch(uWaterRgba, wp, 0);
          if (wr.a > 0.0) { col = col * (1.0 - wr.a) + srgbToLin(wr.rgb) * wr.a; touched = true; }
        }
      }
    }
    float sZ = decodeZ(uStaticRg16, p);
    bool n8 = (uNeighbor8 != 0);
    float k0, k1, k2; vec4 c0, c1, c2;
    sampleActor(uEnableShip, uShipRgba, uShipRg16, uShipRoi, p, sZ, 2.0, n8, k0, c0);
    sampleActor(uEnableWorker, uWorkerRgba, uWorkerRg16, uWorkerRoi, p, sZ, 1.0, n8, k1, c1);
    sampleActor(uEnableCrate, uCrateRgba, uCrateRg16, uCrateRoi, p, sZ, 0.0, n8, k2, c2);
    if (c0.a > 0.0 || c1.a > 0.0 || c2.a > 0.0) {
      touched = true; float kt; vec4 ct;
      if (k0 > k1) { kt = k0; k0 = k1; k1 = kt; ct = c0; c0 = c1; c1 = ct; }
      if (k1 > k2) { kt = k1; k1 = k2; k2 = kt; ct = c1; c1 = c2; c2 = ct; }
      if (k0 > k1) { kt = k0; k0 = k1; k1 = kt; ct = c0; c0 = c1; c1 = ct; }
      vec3 fg = vec3(0.0); float tr = 1.0;
      if (c0.a > 0.0) { fg += (tr * c0.a) * c0.rgb; tr *= (1.0 - c0.a); }
      if (c1.a > 0.0) { fg += (tr * c1.a) * c1.rgb; tr *= (1.0 - c1.a); }
      if (c2.a > 0.0) { fg += (tr * c2.a) * c2.rgb; tr *= (1.0 - c2.a); }
      col = fg + tr * col;
    }
    fragColor = touched ? vec4(linToSrgb(col), 1.0) : vec4(plateSrgb, 1.0);
  }`;

  window.createM3bEngine = function createM3bEngine(opts) {
    const { canvas2d, canvasGl, blockedBanner, blockedMeta, onHudUpdate } = opts;
    const params = new URLSearchParams(location.search);

    const runtimeBase = (params.get("runtimeBase") || IDX.upstream_m3_runtime_rel_default).replace(/\/?$/, "/");
    const packBase = (params.get("packBase") || "../packs_c/").replace(/\/?$/, "/");
    const PACK_IDX = window.__M3B_PACK_C_INDEX__ || null;
    const movieUrl = params.get("movieUrl") || IDX.upstream_m3_movie_rel_default;
    const rawMode = (params.get("mode") || "C").toUpperCase();
    const initMode = (rawMode === "A" || rawMode === "B" || rawMode === "C") ? rawMode : "C";
    const budgetMiB = Number(params.get("budgetMiB")) || 76;
    const budgetBytes = Math.round(budgetMiB * 1048576);
    const activeBackWin = Number(params.get("winBack")) || 3;
    const activeAheadWin = Number(params.get("winAhead")) || 5;
    const standbyHalfWin = params.has("standbyWin") ? Number(params.get("standbyWin")) : 1;
    const maxBgConcurrency = Number(params.get("maxConc")) || 1;
    const prefetchEnabledParam = params.get("prefetch") !== "0";
    const forceNoGl = params.get("forceNoWebGL2") === "1";

    const ctx2d = canvas2d.getContext("2d", { willReadFrequently: true });
    const gl = forceNoGl ? null : canvasGl.getContext("webgl2", {
      antialias: false, alpha: false, depth: false, stencil: false,
      premultipliedAlpha: false, preserveDrawingBuffer: true,
    });

    // Helper straight-alpha pixel extractor (ONLY used for semi-transparent color RGBA PNGs in Mode B, or all PNGs in Mode A!)
    const readerCanvas = document.createElement("canvas");
    const readerGl = readerCanvas.getContext("webgl2", { premultipliedAlpha: false })
                  || readerCanvas.getContext("webgl", { premultipliedAlpha: false });
    let readerTex = null, readerFbo = null;
    if (readerGl) {
      readerTex = readerGl.createTexture();
      readerFbo = readerGl.createFramebuffer();
    }
    const fast2dC = document.createElement("canvas");
    const fast2dCtx = fast2dC.getContext("2d", { willReadFrequently: true });

    // Pre-allocated scratch buffers for Mode B Canvas2D (reused across frames; NOT whole-frame composited caching!)
    const scratchLinBuf = new Float32Array(IMG_W * IMG_H * 3);
    const scratchImgData = ctx2d.createImageData(IMG_W, IMG_H);

    // WebGL2 program setup
    let glProg = null, glVao = null, glLocs = {}, dummyTex = null;
    const glInfo = { vendor: "N/A", renderer: "N/A", fallbackReason: null };
    const webgl2Available = (() => {
      if (!gl) { glInfo.fallbackReason = forceNoGl ? "forced_webgl2_unavailable_test" : "webgl2_context_unavailable"; return false; }
      const dbg = gl.getExtension("WEBGL_debug_renderer_info");
      glInfo.vendor = dbg ? (gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || "unknown") : (gl.getParameter(gl.VENDOR) || "unknown");
      glInfo.renderer = dbg ? (gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || "unknown") : (gl.getParameter(gl.RENDERER) || "unknown");
      try {
        const comp = (t, src) => {
          const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s);
          if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
          return s;
        };
        glProg = gl.createProgram();
        gl.attachShader(glProg, comp(gl.VERTEX_SHADER, VS_SRC));
        gl.attachShader(glProg, comp(gl.FRAGMENT_SHADER, FS_SRC));
        gl.linkProgram(glProg);
        if (!gl.getProgramParameter(glProg, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(glProg));
        glVao = gl.createVertexArray();
        for (const u of [
          "uPlate","uStaticRg16","uDeckMask","uShadowMask","uWaterMask",
          "uDeckAlpha","uWaterRgba","uShipRgba","uShipRg16","uWorkerRgba","uWorkerRg16","uCrateRgba","uCrateRg16",
          "uRes","uDeckRoi","uWaterRoi","uShipRoi","uWorkerRoi","uCrateRoi",
          "uEnableBg","uEnableDeck","uEnableWater","uEnableShip","uEnableWorker","uEnableCrate",
          "uDeckMode","uNeighbor8","uDeckTint","uShadowFloor",
        ]) glLocs[u] = gl.getUniformLocation(glProg, u);
        dummyTex = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, dummyTex);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
        return true;
      } catch (e) {
        glInfo.fallbackReason = String(e); glProg = null; return false;
      }
    })();

    const initBuildState = params.get("sample") === "C01_river_locked_s0" ? "C01_river_locked_s0" : "C13_wonder_100pct_complete";
    const reqRenderer = params.get("renderer");
    const state = {
      mode: initMode, // "A" or "B"
      camera: params.get("cam") === "Cam_M1_Lookback" ? "Cam_M1_Lookback" : "Cam_E0_Work",
      renderer: (reqRenderer === "webgl2" && webgl2Available) ? "webgl2" : "canvas2d",
      viewMode: "canvas", // "canvas" or "video"
      buildState: initBuildState,
      worldFrame: (params.get("frame") && IDX.frames[params.get("frame")]) ? Number(params.get("frame")) : 111,
      lastDirection: 1, // +1 forward, -1 backward scrub
      playing: false,
      shipmentCount: 0,
      shipmentArmed: true,
      simDispatch: 0,
      useOrigPlate: false,
      layers: { bg: true, shadow: true, water: true, ship: true, worker: true, crate: true },
      pureMode: false,
      ready: false,
      coldLoadMs: 0,
      lastRenderMs: 0,
      lastSwitchMs: 0,
      lastCommittedCamera: null,
      lastCommittedFrame: null,
    };

    // Immediate zero-flash block if C01 requested on boot (ZERO fetches, ZERO prefetches!)
    if (initBuildState !== "C13_wonder_100pct_complete") {
      ctx2d.clearRect(0, 0, IMG_W, IMG_H);
      blockedBanner.style.display = "flex";
      blockedMeta.textContent = `sample=${initBuildState} | simDispatch=0 | zero_built_flash=true | prefetch=0`;
    }

    // =========================================================================
    // FULL HONEST TELEMETRY (separating foreground vs prefetch, disk vs CPU vs GPU!)
    // =========================================================================
    const telemetry = {
      budgetMiB,
      windowSpec: { activeBack: activeBackWin, activeAhead: activeAheadWin, standbyHalf: standbyHalfWin, maxBgConc: maxBgConcurrency },
      networkRequestsTotal: 0,
      networkRequestsPrefetch: 0,
      networkBytesTotal: 0,
      networkBytesPrefetch: 0,
      networkBytesByCam: { Cam_E0_Work: 0, Cam_M1_Lookback: 0 },
      networkBytesWaterV2: 0,
      cpuDecodedBytesCurrent: 0,
      cpuDecodedBytesPeak: 0,
      cpuStaticBytesCurrent: 0,
      cpuDynamicBytesCurrent: 0,
      cpuWaterBytesCurrent: 0,
      gpuTextureBytesCurrent: 0,
      gpuTextureBytesPeak: 0,
      gpuUploadCount: 0,
      gpuUploadMsTotal: 0,
      cpuEvictionCount: 0,
      cpuEvictedBytesTotal: 0,
      gpuEvictionCount: 0,
      gpuEvictedBytesTotal: 0,
      abortedRequestsCount: 0,
      staleDiscardedCount: 0,
      bitmapClosedCount: 0,
      decodeMsTotal: 0,
      compositeMsTotal: 0,
      compositeFrameCount: 0,
      lastPhaseMs: { fetchMs: 0, decodeMs: 0, compositeMs: 0, gpuUploadMs: 0, totalMs: 0 },
      lastSwitchMs: 0,
      packFetchCount: 0,
      packBytesFetched: 0,
      packFirstUnpackMs: null,
      packUnpackMsTotal: 0,
      packBufferBytesCurrent: 0,
      packBufferBytesPeak: 0,
      packFallbackCount: 0,
      packEvictionCount: 0,
    };

    // =========================================================================
    // CACHES & IN-FLIGHT LIFECYCLE TABLES
    // =========================================================================
    // Mode A caches (unbounded, exact M3 policy)
    const modeABlobCache = new Map();       // rel -> Promise<{blob, bytes}>
    const modeACpuRgbaCache = new Map();    // rel -> {w, h, data}
    const modeAStaticCpu = {};              // key -> static obj
    const modeAGpuTexCache = new Map();     // rel -> {tex, w, h, bytes}

    // Mode B/C caches (bounded sliding window, canonical asset sharing, deterministic eviction)
    // Static: camKey -> { cfg, plateU8, plateLin, statZ, deckAllowed, waterAllowed, bytes }
    const modeBStaticCpu = new Map();
    const modeBStaticGpu = new Map();       // camKey -> { plate, statRg16, deckMask, shadowMask, waterMask, bytes }
    const modeBDynCpu = new Map();
    const modeBDynGpu = new Map();          // rel -> { cam, frames:Set<number>, tex, w, h, bytes, lastUsedSeq, pinned }

    // Mode C bounded random-access lossless pack cache (max 3 packs in RAM = ~5-12 MiB; auto-evicts oldest non-active GOP!)
    const MAX_PACK_BUFFERS = 3;
    const packBufferCache = new Map();      // packId -> { payload: Uint8Array, entries: Map<rel, {offset, bytes}>, totalBytes, lastUsedSeq }
    const inFlightPacks = new Map();        // packId -> Promise
    const failedPacks = new Set();          // packIds that failed fetch/magic -> automatic loose PNG fallback!

    // In-flight deduplication & AbortController tracking
    const inFlightFetches = new Map();      // key -> { promise, controller, isPrefetch, cam, refFrames:Set<number> }
    const inFlightDecodes = new Map();      // cacheKey -> Promise

    // Deterministic synthetic delay injector for Playwright stale-decode anti-overwrite test
    let injectedDelayRule = null;           // { cam, frame, delayMs }

    let navEpoch = 0;
    let lruSeq = 0;
    let bgRunning = 0;
    let bgQueue = [];                       // Array<{ priority, cam, frame, kind, epoch }>
    let bgQueuedKeys = new Set();

    function recalcPackBytes() {
      let pb = 0;
      for (const v of packBufferCache.values()) pb += v.totalBytes;
      telemetry.packBufferBytesCurrent = pb;
      if (pb > telemetry.packBufferBytesPeak) telemetry.packBufferBytesPeak = pb;
    }

    function evictOldPacks(keepPackId) {
      while (packBufferCache.size > MAX_PACK_BUFFERS) {
        let victimKey = null, victimSeq = Infinity;
        for (const [pk, pv] of packBufferCache.entries()) {
          if (pk === keepPackId) continue;
          if (pv.lastUsedSeq < victimSeq) { victimSeq = pv.lastUsedSeq; victimKey = pk; }
        }
        if (!victimKey) break;
        const v = packBufferCache.get(victimKey);
        v.payload = null;
        packBufferCache.delete(victimKey);
        telemetry.packEvictionCount += 1;
      }
      recalcPackBytes();
    }

    function recalcCpuBytes() {
      let stB = 0, dynB = 0, watB = 0;
      if (state.mode === "A") {
        for (const v of modeACpuRgbaCache.values()) dynB += v.data.byteLength;
        for (const v of Object.values(modeAStaticCpu)) stB += v.derivedBytes;
        for (const [k, v] of modeACpuRgbaCache.entries()) {
          if (k.includes("water_V2_rgba")) watB += v.data.byteLength;
        }
      } else {
        for (const v of modeBStaticCpu.values()) stB += v.bytes;
        for (const v of modeBDynCpu.values()) {
          dynB += v.bytes;
          if (v.kind === "water") watB += v.bytes;
        }
      }
      telemetry.cpuStaticBytesCurrent = stB;
      telemetry.cpuDynamicBytesCurrent = dynB;
      telemetry.cpuWaterBytesCurrent = watB;
      telemetry.cpuDecodedBytesCurrent = stB + dynB;
      if (telemetry.cpuDecodedBytesCurrent > telemetry.cpuDecodedBytesPeak) {
        telemetry.cpuDecodedBytesPeak = telemetry.cpuDecodedBytesCurrent;
      }
    }

    function recalcGpuBytes() {
      let tot = 0;
      if (state.mode === "A") {
        for (const v of modeAGpuTexCache.values()) tot += v.bytes;
      } else {
        for (const v of modeBStaticGpu.values()) tot += v.bytes;
        for (const v of modeBDynGpu.values()) tot += v.bytes;
      }
      telemetry.gpuTextureBytesCurrent = tot;
      if (tot > telemetry.gpuTextureBytesPeak) telemetry.gpuTextureBytesPeak = tot;
    }

    function clearAllCachesForModeSwitch() {
      // Abort all pending work
      navEpoch++;
      for (const item of inFlightFetches.values()) { try { item.controller.abort(); } catch (_) {} }
      inFlightFetches.clear();
      inFlightDecodes.clear();
      inFlightPacks.clear();
      packBufferCache.clear();
      failedPacks.clear();
      bgQueue.length = 0;
      bgQueuedKeys.clear();
      // Free WebGL textures cleanly
      if (gl) {
        for (const v of modeAGpuTexCache.values()) gl.deleteTexture(v.tex);
        for (const v of modeBStaticGpu.values()) {
          for (const tk of ["plate", "statRg16", "deckMask", "shadowMask", "waterMask"]) if (v[tk]) gl.deleteTexture(v[tk].tex);
        }
        for (const v of modeBDynGpu.values()) gl.deleteTexture(v.tex);
      }
      modeABlobCache.clear();
      modeACpuRgbaCache.clear();
      for (const k of Object.keys(modeAStaticCpu)) delete modeAStaticCpu[k];
      modeAGpuTexCache.clear();
      modeBStaticCpu.clear();
      modeBStaticGpu.clear();
      modeBDynCpu.clear();
      modeBDynGpu.clear();
      recalcPackBytes();
      recalcCpuBytes();
      recalcGpuBytes();
    }

    // =========================================================================
    // NETWORK FETCH + IMAGE DECODING (Mode A vs Mode B vs Mode C M3PK)
    // =========================================================================
    function fullUrl(rel) { return runtimeBase + rel; }

    async function loadM3Pack(packId, camTag, isPrefetch) {
      if (packBufferCache.has(packId)) {
        const hit = packBufferCache.get(packId);
        hit.lastUsedSeq = ++lruSeq;
        return hit;
      }
      if (inFlightPacks.has(packId)) return inFlightPacks.get(packId);
      const pMeta = PACK_IDX && PACK_IDX.packs[packId];
      if (!pMeta) throw new Error("Unknown pack: " + packId);

      const p = (async () => {
        const url = packBase + pMeta.file;
        const resp = await fetch(url);
        if (!resp.ok) throw new Error(`HTTP ${resp.status} for pack ${packId}`);
        const buf = await resp.arrayBuffer();
        const tUnp0 = performance.now();
        const u8 = new Uint8Array(buf);
        if (u8.byteLength < 8 || u8[0] !== 77 || u8[1] !== 51 || u8[2] !== 80 || u8[3] !== 75) {
          throw new Error("Invalid M3PK magic in " + packId);
        }
        const dv = new DataView(buf);
        const hdrLen = dv.getUint32(4, true);
        if (8 + hdrLen > u8.byteLength) throw new Error("Truncated M3PK header in " + packId);
        const hdrText = new TextDecoder("utf-8").decode(u8.subarray(8, 8 + hdrLen));
        const hdr = JSON.parse(hdrText);
        const payload = u8.subarray(8 + hdrLen);
        const entries = new Map();
        for (const e of hdr.entries) entries.set(e.rel, { offset: e.offset, bytes: e.bytes });
        const unpMs = performance.now() - tUnp0;
        if (telemetry.packFirstUnpackMs === null) telemetry.packFirstUnpackMs = Number(unpMs.toFixed(3));
        telemetry.packUnpackMsTotal += unpMs;
        telemetry.packFetchCount += 1;
        telemetry.packBytesFetched += u8.byteLength;
        telemetry.networkRequestsTotal += 1;
        telemetry.networkBytesTotal += u8.byteLength;
        if (isPrefetch) {
          telemetry.networkRequestsPrefetch += 1;
          telemetry.networkBytesPrefetch += u8.byteLength;
        }
        if (camTag && telemetry.networkBytesByCam[camTag] !== undefined) telemetry.networkBytesByCam[camTag] += u8.byteLength;
        const entry = { payload, entries, totalBytes: u8.byteLength, lastUsedSeq: ++lruSeq };
        packBufferCache.set(packId, entry);
        evictOldPacks(packId);
        return entry;
      })();

      inFlightPacks.set(packId, p);
      try { return await p; } finally { inFlightPacks.delete(packId); }
    }

    async function fetchBlob(rel, camTag, isPrefetch, signalExternal) {
      if (state.mode === "A") {
        if (modeABlobCache.has(rel)) return modeABlobCache.get(rel);
        const p = (async () => {
          const resp = await fetch(fullUrl(rel));
          if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${rel}`);
          const blob = await resp.blob();
          const b = blob.size;
          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += b;
          if (camTag && telemetry.networkBytesByCam[camTag] !== undefined) telemetry.networkBytesByCam[camTag] += b;
          if (rel.includes("water_V2_rgba")) telemetry.networkBytesWaterV2 += b;
          return { blob, bytes: b };
        })();
        modeABlobCache.set(rel, p);
        return p;
      }

      // Mode C: Random-access M3PK slice with automatic transparent fallback to loose M3 PNG on any failure!
      if (state.mode === "C" && PACK_IDX && PACK_IDX.rel_to_pack[rel]) {
        const packId = PACK_IDX.rel_to_pack[rel];
        if (!failedPacks.has(packId)) {
          try {
            const pk = await loadM3Pack(packId, camTag, isPrefetch);
            const em = pk.entries.get(rel);
            if (!em) throw new Error("Entry missing in pack: " + rel);
            const slice = pk.payload.subarray(em.offset, em.offset + em.bytes);
            if (rel.includes("water_V2_rgba")) telemetry.networkBytesWaterV2 += em.bytes;
            return { blob: new Blob([slice], { type: "image/png" }), bytes: em.bytes };
          } catch (_) {
            if (!failedPacks.has(packId)) {
              failedPacks.add(packId);
              telemetry.packFallbackCount += 1;
            }
            // Fall through cleanly to loose M3 PNG fetch!
          }
        }
      }

      // Mode B (and Mode C fallback): deduplicate concurrent in-flight fetches; never pin Blobs permanently in RAM!
      const existing = inFlightFetches.get(rel);
      if (existing) {
        if (!isPrefetch) existing.isPrefetch = false; // promote to foreground so eviction/abort won't kill it
        return existing.promise;
      }
      const controller = new AbortController();
      if (signalExternal) {
        if (signalExternal.aborted) controller.abort();
        else signalExternal.addEventListener("abort", () => { if (entry.isPrefetch) controller.abort(); }, { once: true });
      }
      const entry = { controller, isPrefetch: !!isPrefetch, cam: camTag, promise: null };
      entry.promise = (async () => {
        try {
          const resp = await fetch(fullUrl(rel), { signal: controller.signal });
          if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${rel}`);
          const blob = await resp.blob();
          const b = blob.size;
          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += b;
          if (entry.isPrefetch) {
            telemetry.networkRequestsPrefetch += 1;
            telemetry.networkBytesPrefetch += b;
          }
          if (camTag && telemetry.networkBytesByCam[camTag] !== undefined) telemetry.networkBytesByCam[camTag] += b;
          if (rel.includes("water_V2_rgba")) telemetry.networkBytesWaterV2 += b;
          return { blob, bytes: b };
        } catch (err) {
          if (err && err.name === "AbortError") telemetry.abortedRequestsCount += 1;
          throw err;
        } finally {
          inFlightFetches.delete(rel);
        }
      })();
      inFlightFetches.set(rel, entry);
      return entry.promise;
    }

    async function decodeBlobToImgOrBitmap(blob, needStraightAlpha) {
      // Use createImageBitmap for off-main-thread decode + explicit .close() reclamation!
      // For straight-alpha color layers, pass premultiplyAlpha:'none' & colorSpaceConversion:'none' (verified 0 LSB vs Image!)
      if (typeof createImageBitmap === "function") {
        try {
          const bm = needStraightAlpha
            ? await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" })
            : await createImageBitmap(blob, { colorSpaceConversion: "none" });
          return { src: bm, w: bm.width, h: bm.height, isBitmap: true };
        } catch (_) {
          // Fallback to HTMLImageElement if options unsupported
        }
      }
      const objUrl = URL.createObjectURL(blob);
      const img = await new Promise((resolve, reject) => {
        const im = new Image();
        im.onload = () => { URL.revokeObjectURL(objUrl); resolve(im); };
        im.onerror = () => { URL.revokeObjectURL(objUrl); reject(new Error("Image decode error")); };
        im.src = objUrl;
      });
      return { src: img, w: img.naturalWidth, h: img.naturalHeight, isBitmap: false };
    }

    function releaseDecodedSource(dec) {
      if (dec && dec.isBitmap && dec.src && typeof dec.src.close === "function") {
        dec.src.close();
        telemetry.bitmapClosedCount += 1;
      }
    }

    function extractPixels(dec, needStraightAlpha) {
      const { src, w, h } = dec;
      if (needStraightAlpha && readerGl) {
        readerGl.bindTexture(readerGl.TEXTURE_2D, readerTex);
        readerGl.pixelStorei(readerGl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        readerGl.pixelStorei(readerGl.UNPACK_FLIP_Y_WEBGL, false);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MIN_FILTER, readerGl.NEAREST);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MAG_FILTER, readerGl.NEAREST);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_WRAP_S, readerGl.CLAMP_TO_EDGE);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_WRAP_T, readerGl.CLAMP_TO_EDGE);
        readerGl.texImage2D(readerGl.TEXTURE_2D, 0, readerGl.RGBA, readerGl.RGBA, readerGl.UNSIGNED_BYTE, src);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerFbo);
        readerGl.framebufferTexture2D(readerGl.FRAMEBUFFER, readerGl.COLOR_ATTACHMENT0, readerGl.TEXTURE_2D, readerTex, 0);
        const data = new Uint8Array(w * h * 4);
        readerGl.readPixels(0, 0, w, h, readerGl.RGBA, readerGl.UNSIGNED_BYTE, data);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
        return data;
      }
      // Fast 2D canvas path for 100% opaque or binary-alpha (A in {0,255} with R=G=0 at A=0) PNGs -> 0 LSB exact!
      fast2dC.width = w; fast2dC.height = h;
      fast2dCtx.clearRect(0, 0, w, h);
      fast2dCtx.drawImage(src, 0, 0);
      return new Uint8Array(fast2dCtx.getImageData(0, 0, w, h).data.buffer);
    }

    function uploadGpuTexture(dec) {
      const t0 = performance.now();
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, dec.src);
      const upMs = performance.now() - t0;
      telemetry.gpuUploadMsTotal += upMs;
      telemetry.gpuUploadCount += 1;
      return { tex, w: dec.w, h: dec.h, bytes: dec.w * dec.h * 4, upMs };
    }

    // =========================================================================
    // MODE A LOADERS (exact unmodified M3 behavior for apples-to-apples toggle!)
    // =========================================================================
    async function modeAGetCpuRgba(rel, camTag) {
      if (modeACpuRgbaCache.has(rel)) return modeACpuRgbaCache.get(rel);
      const { blob } = await fetchBlob(rel, camTag, false);
      const tDec = performance.now();
      const objUrl = URL.createObjectURL(blob);
      const img = await new Promise((res, rej) => {
        const im = new Image();
        im.onload = () => { URL.revokeObjectURL(objUrl); res(im); };
        im.onerror = () => { URL.revokeObjectURL(objUrl); rej(new Error("img err")); };
        im.src = objUrl;
      });
      const data = extractPixels({ src: img, w: img.naturalWidth, h: img.naturalHeight, isBitmap: false }, true);
      telemetry.decodeMsTotal += (performance.now() - tDec);
      const entry = { w: img.naturalWidth, h: img.naturalHeight, data };
      modeACpuRgbaCache.set(rel, entry);
      recalcCpuBytes();
      return entry;
    }

    async function modeAEnsureStaticCpu(camName, useOrigPlate) {
      const key = camName + (useOrigPlate ? ":orig" : ":bridge");
      if (modeAStaticCpu[key]) return modeAStaticCpu[key];
      const cfg = IDX.staticInputs[camName];
      const plateRel = (camName === "Cam_E0_Work" && useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
      const [plate, rg16, deckM, shM, watM] = await Promise.all([
        modeAGetCpuRgba(plateRel, camName),
        modeAGetCpuRgba(cfg.staticRg16, camName),
        modeAGetCpuRgba(cfg.receiverDeck, camName),
        modeAGetCpuRgba(cfg.staticShadowMask, camName),
        modeAGetCpuRgba(cfg.waterMask, camName),
      ]);
      const n = IMG_W * IMG_H;
      const plateLin = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) {
        plateLin[i * 3] = SRGB_TO_LIN[plate.data[i * 4]];
        plateLin[i * 3 + 1] = SRGB_TO_LIN[plate.data[i * 4 + 1]];
        plateLin[i * 3 + 2] = SRGB_TO_LIN[plate.data[i * 4 + 2]];
      }
      const statZ = decodeDepthArray(rg16.data, IMG_W, IMG_H);
      const deckAllowed = new Uint8Array(n);
      const waterAllowed = new Uint8Array(n);
      for (let i = 0; i < n; i++) {
        deckAllowed[i] = (deckM.data[i * 4] > 127 && shM.data[i * 4] <= 127) ? 1 : 0;
        waterAllowed[i] = watM.data[i * 4] > 127 ? 1 : 0;
      }
      const derivedBytes = plateLin.byteLength + statZ.byteLength + deckAllowed.byteLength + waterAllowed.byteLength;
      modeAStaticCpu[key] = { cfg, plateU8: plate.data, plateLin, statZ, deckAllowed, waterAllowed, derivedBytes };
      recalcCpuBytes();
      return modeAStaticCpu[key];
    }

    async function modeAGetGpuTex(rel, camTag) {
      if (modeAGpuTexCache.has(rel)) return modeAGpuTexCache.get(rel);
      const { blob } = await fetchBlob(rel, camTag, false);
      const dec = await decodeBlobToImgOrBitmap(blob, true);
      const texObj = uploadGpuTexture(dec);
      releaseDecodedSource(dec);
      modeAGpuTexCache.set(rel, texObj);
      recalcGpuBytes();
      return texObj;
    }

    // =========================================================================
    // MODE B LOADERS (Compact Static Reclamation + Decode-Once Actor Z + LRU Eviction!)
    // =========================================================================
    function getFrameRefs(camName, f) {
      const fm = IDX.frames[String(f)];
      return fm.assets[camName];
    }

    function isAssetPinnedEndPose(rel) {
      const meta = IDX.asset_catalog[rel];
      return !!(meta && meta.is_pinned_endpose);
    }

    function assetDistance(cam, framesSet) {
      let best = 9999;
      for (const ff of framesSet) {
        const d = Math.abs(ff - state.worldFrame);
        if (d < best) best = d;
      }
      return best;
    }

    function isInsideActiveWindow(f) {
      const lo = state.lastDirection >= 0 ? (state.worldFrame - activeBackWin) : (state.worldFrame - activeAheadWin);
      const hi = state.lastDirection >= 0 ? (state.worldFrame + activeAheadWin) : (state.worldFrame + activeBackWin);
      return f >= lo && f <= hi;
    }

    function isInsideStandbyWindow(f) {
      return Math.abs(f - state.worldFrame) <= standbyHalfWin;
    }

    function anyFrameInWindow(cam, framesSet) {
      if (cam === state.camera) {
        for (const ff of framesSet) if (isInsideActiveWindow(ff)) return true;
        return false;
      }
      for (const ff of framesSet) if (isInsideStandbyWindow(ff)) return true;
      return false;
    }

    function isCurrentDisplayAsset(cam, framesSet) {
      return cam === state.camera && framesSet.has(state.worldFrame);
    }

    function evictModeBCaches() {
      if (state.mode === "A") return;

      // 1. CPU Cache Deterministic Eviction:
      //    Phase 1: Evict ALL out-of-window non-pinned dynamic assets (inactive cam first, then active cam)
      const dynEntries = Array.from(modeBDynCpu.entries());
      for (const [k, v] of dynEntries) {
        if (isCurrentDisplayAsset(v.cam, v.frames)) continue;
        if (v.pinned) continue; // pinned end-poses survive Phase 1 if within budget
        if (!anyFrameInWindow(v.cam, v.frames)) {
          modeBDynCpu.delete(k);
          v.data = null; v.rgba = null; v.zFill = null;
          telemetry.cpuEvictionCount += 1;
          telemetry.cpuEvictedBytesTotal += v.bytes;
        }
      }
      recalcCpuBytes();

      //    Phase 2: Hard budget enforcement (evict standby non-current -> pinned non-current -> farthest active non-current)
      if (telemetry.cpuDecodedBytesCurrent > budgetBytes) {
        const candidates = Array.from(modeBDynCpu.entries())
          .filter(([, v]) => !isCurrentDisplayAsset(v.cam, v.frames))
          .map(([k, v]) => {
            const isInactive = v.cam !== state.camera;
            const dist = assetDistance(v.cam, v.frames);
            // Higher score = evict earlier:
            // Tier 4 (4000+): inactive non-current non-pinned
            // Tier 3 (3000+): inactive non-current pinned
            // Tier 2 (2000+): active non-current behind-playhead
            // Tier 1 (1000+): active non-current ahead-of-playhead
            let tier = 1000;
            if (isInactive && !v.pinned) tier = 4000;
            else if (isInactive && v.pinned) tier = 3000;
            else if (!isInactive) {
              const isBehind = state.lastDirection >= 0
                ? Math.max(...v.frames) < state.worldFrame
                : Math.min(...v.frames) > state.worldFrame;
              tier = isBehind ? 2000 : 1000;
            }
            return { k, v, score: tier + dist * 10 - (v.pinned ? 500 : 0) };
          })
          .sort((a, b) => b.score - a.score);

        for (const item of candidates) {
          if (telemetry.cpuDecodedBytesCurrent <= budgetBytes) break;
          modeBDynCpu.delete(item.k);
          item.v.data = null; item.v.rgba = null; item.v.zFill = null;
          telemetry.cpuEvictionCount += 1;
          telemetry.cpuEvictedBytesTotal += item.v.bytes;
          recalcCpuBytes();
        }
      }

      // 2. GPU Texture Deterministic Eviction (explicit gl.deleteTexture!)
      if (gl && modeBDynGpu.size > 0) {
        for (const [k, v] of Array.from(modeBDynGpu.entries())) {
          if (isCurrentDisplayAsset(v.cam, v.frames)) continue;
          if (v.pinned) continue;
          if (!anyFrameInWindow(v.cam, v.frames)) {
            gl.deleteTexture(v.tex);
            modeBDynGpu.delete(k);
            telemetry.gpuEvictionCount += 1;
            telemetry.gpuEvictedBytesTotal += v.bytes;
          }
        }
        recalcGpuBytes();
        if (telemetry.gpuTextureBytesCurrent > budgetBytes) {
          const gCand = Array.from(modeBDynGpu.entries())
            .filter(([, v]) => !isCurrentDisplayAsset(v.cam, v.frames))
            .map(([k, v]) => ({ k, v, score: (v.cam !== state.camera ? 4000 : 1000) + assetDistance(v.cam, v.frames) * 10 - (v.pinned ? 500 : 0) }))
            .sort((a, b) => b.score - a.score);
          for (const item of gCand) {
            if (telemetry.gpuTextureBytesCurrent <= budgetBytes) break;
            gl.deleteTexture(item.v.tex);
            modeBDynGpu.delete(item.k);
            telemetry.gpuEvictionCount += 1;
            telemetry.gpuEvictedBytesTotal += item.v.bytes;
            recalcGpuBytes();
          }
        }
      }
    }

    async function modeBEnsureStaticCpu(camName, useOrigPlate, isPrefetch) {
      const key = camName + (useOrigPlate ? ":orig" : ":bridge");
      if (modeBStaticCpu.has(key)) return modeBStaticCpu.get(key);
      const inflKey = "staticCpu:" + key;
      if (inFlightDecodes.has(inflKey)) return inFlightDecodes.get(inflKey);

      const p = (async () => {
        const cfg = IDX.staticInputs[camName];
        const plateRel = (camName === "Cam_E0_Work" && useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
        const rels = [plateRel, cfg.staticRg16, cfg.receiverDeck, cfg.staticShadowMask, cfg.waterMask];
        const blobs = await Promise.all(rels.map((r) => fetchBlob(r, camName, isPrefetch)));
        const tDec = performance.now();
        // All 5 static PNGs verified min_alpha=255 (100% opaque!) -> fast off-main-thread bitmap + 2D extract (0 LSB!)
        const decs = await Promise.all(blobs.map(({ blob }) => decodeBlobToImgOrBitmap(blob, false)));
        const plateU8 = extractPixels(decs[0], false); releaseDecodedSource(decs[0]);
        const rg16U8 = extractPixels(decs[1], false);  releaseDecodedSource(decs[1]);
        const deckU8 = extractPixels(decs[2], false);  releaseDecodedSource(decs[2]);
        const shU8 = extractPixels(decs[3], false);    releaseDecodedSource(decs[3]);
        const watU8 = extractPixels(decs[4], false);   releaseDecodedSource(decs[4]);

        const n = IMG_W * IMG_H;
        const plateLin = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) {
          plateLin[i * 3] = SRGB_TO_LIN[plateU8[i * 4]];
          plateLin[i * 3 + 1] = SRGB_TO_LIN[plateU8[i * 4 + 1]];
          plateLin[i * 3 + 2] = SRGB_TO_LIN[plateU8[i * 4 + 2]];
        }
        const statZ = decodeDepthArray(rg16U8, IMG_W, IMG_H);
        const deckAllowed = new Uint8Array(n);
        const waterAllowed = new Uint8Array(n);
        for (let i = 0; i < n; i++) {
          deckAllowed[i] = (deckU8[i * 4] > 127 && shU8[i * 4] <= 127) ? 1 : 0;
          waterAllowed[i] = watU8[i * 4] > 127 ? 1 : 0;
        }
        // Transient rg16U8, deckU8, shU8, watU8 (15.50 MiB!) immediately become GC-reclaimable!
        telemetry.decodeMsTotal += (performance.now() - tDec);
        const bytes = plateU8.byteLength + plateLin.byteLength + statZ.byteLength + deckAllowed.byteLength + waterAllowed.byteLength;
        const entry = { cfg, plateU8, plateLin, statZ, deckAllowed, waterAllowed, bytes };
        modeBStaticCpu.set(key, entry);
        recalcCpuBytes();
        return entry;
      })();

      inFlightDecodes.set(inflKey, p);
      try { return await p; } finally { inFlightDecodes.delete(inflKey); }
    }

    async function modeBEnsureStaticGpu(camName, useOrigPlate, isPrefetch) {
      const key = camName + (useOrigPlate ? ":orig" : ":bridge");
      if (modeBStaticGpu.has(key)) return modeBStaticGpu.get(key);
      const inflKey = "staticGpu:" + key;
      if (inFlightDecodes.has(inflKey)) return inFlightDecodes.get(inflKey);

      const p = (async () => {
        const cfg = IDX.staticInputs[camName];
        const plateRel = (camName === "Cam_E0_Work" && useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
        const rels = [plateRel, cfg.staticRg16, cfg.receiverDeck, cfg.staticShadowMask, cfg.waterMask];
        const blobs = await Promise.all(rels.map((r) => fetchBlob(r, camName, isPrefetch)));
        const decs = await Promise.all(blobs.map(({ blob }) => decodeBlobToImgOrBitmap(blob, false)));
        const plate = uploadGpuTexture(decs[0]);      releaseDecodedSource(decs[0]);
        const statRg16 = uploadGpuTexture(decs[1]);   releaseDecodedSource(decs[1]);
        const deckMask = uploadGpuTexture(decs[2]);   releaseDecodedSource(decs[2]);
        const shadowMask = uploadGpuTexture(decs[3]); releaseDecodedSource(decs[3]);
        const waterMask = uploadGpuTexture(decs[4]);  releaseDecodedSource(decs[4]);
        const bytes = plate.bytes + statRg16.bytes + deckMask.bytes + shadowMask.bytes + waterMask.bytes;
        const entry = { cfg, plate, statRg16, deckMask, shadowMask, waterMask, bytes };
        modeBStaticGpu.set(key, entry);
        recalcGpuBytes();
        return entry;
      })();

      inFlightDecodes.set(inflKey, p);
      try { return await p; } finally { inFlightDecodes.delete(inflKey); }
    }

    async function modeBGetDeckAlphaCpu(rel, camName, f, isPrefetch) {
      const hit = modeBDynCpu.get(rel);
      if (hit) { hit.frames.add(f); hit.lastUsedSeq = ++lruSeq; return hit; }
      const inflKey = "cpu:" + rel;
      if (inFlightDecodes.has(inflKey)) {
        const r = await inFlightDecodes.get(inflKey);
        r.frames.add(f); r.lastUsedSeq = ++lruSeq; return r;
      }
      const p = (async () => {
        const { blob } = await fetchBlob(rel, camName, isPrefetch);
        const tDec = performance.now();
        const dec = await decodeBlobToImgOrBitmap(blob, false);
        const rgba = extractPixels(dec, false);
        releaseDecodedSource(dec);
        // Compact 1-channel Uint8Array (75% smaller than 4-byte RGBA!)
        const n = dec.w * dec.h;
        const alpha1 = new Uint8Array(n);
        for (let i = 0; i < n; i++) alpha1[i] = rgba[i * 4];
        telemetry.decodeMsTotal += (performance.now() - tDec);
        const entry = {
          kind: "deck", cam: camName, frames: new Set([f]), w: dec.w, h: dec.h,
          data: alpha1, bytes: alpha1.byteLength, lastUsedSeq: ++lruSeq, pinned: false,
        };
        modeBDynCpu.set(rel, entry);
        recalcCpuBytes();
        return entry;
      })();
      inFlightDecodes.set(inflKey, p);
      try { return await p; } finally { inFlightDecodes.delete(inflKey); }
    }

    async function modeBGetWaterCpu(rel, camName, f, isPrefetch) {
      const hit = modeBDynCpu.get(rel);
      if (hit) { hit.frames.add(f); hit.lastUsedSeq = ++lruSeq; return hit; }
      const inflKey = "cpu:" + rel;
      if (inFlightDecodes.has(inflKey)) {
        const r = await inFlightDecodes.get(inflKey);
        r.frames.add(f); r.lastUsedSeq = ++lruSeq; return r;
      }
      const p = (async () => {
        const { blob } = await fetchBlob(rel, camName, isPrefetch);
        const tDec = performance.now();
        const dec = await decodeBlobToImgOrBitmap(blob, true);
        const rgba = extractPixels(dec, true); // exact straight alpha!
        releaseDecodedSource(dec);
        telemetry.decodeMsTotal += (performance.now() - tDec);
        const entry = {
          kind: "water", cam: camName, frames: new Set([f]), w: dec.w, h: dec.h,
          data: rgba, bytes: rgba.byteLength, lastUsedSeq: ++lruSeq, pinned: false,
        };
        modeBDynCpu.set(rel, entry);
        recalcCpuBytes();
        return entry;
      })();
      inFlightDecodes.set(inflKey, p);
      try { return await p; } finally { inFlightDecodes.delete(inflKey); }
    }

    async function modeBGetActorCpu(rgbaRel, rg16Rel, camName, f, neighbor8, isPrefetch) {
      const key = rgbaRel + "|" + rg16Rel;
      const hit = modeBDynCpu.get(key);
      if (hit) { hit.frames.add(f); hit.lastUsedSeq = ++lruSeq; return hit; }
      const inflKey = "cpu:" + key;
      if (inFlightDecodes.has(inflKey)) {
        const r = await inFlightDecodes.get(inflKey);
        r.frames.add(f); r.lastUsedSeq = ++lruSeq; return r;
      }
      const p = (async () => {
        const [bRgba, bRg16] = await Promise.all([
          fetchBlob(rgbaRel, camName, isPrefetch),
          fetchBlob(rg16Rel, camName, isPrefetch),
        ]);
        const tDec = performance.now();
        const [dRgba, dRg16] = await Promise.all([
          decodeBlobToImgOrBitmap(bRgba.blob, true),
          decodeBlobToImgOrBitmap(bRg16.blob, false), // verified binary/opaque RG16!
        ]);
        const rgba = extractPixels(dRgba, true);  releaseDecodedSource(dRgba);
        const rg16 = extractPixels(dRg16, false); releaseDecodedSource(dRg16);
        // Decode RG16 & run 2-pass fillAAFringeDepth ONCE on decode; drop raw rg16 RGBA immediately!
        // Unchanging ship f092 & crate f136 are NEVER re-decoded on warm frames!
        const zRaw = decodeDepthArray(rg16, dRg16.w, dRg16.h);
        const zFill = fillAAFringeDepth(zRaw, rgba, dRgba.w, dRgba.h, neighbor8);
        telemetry.decodeMsTotal += (performance.now() - tDec);
        const pinned = isAssetPinnedEndPose(rgbaRel);
        const entry = {
          kind: "actor", cam: camName, frames: new Set([f]), w: dRgba.w, h: dRgba.h,
          rgba, zFill, bytes: rgba.byteLength + zFill.byteLength, lastUsedSeq: ++lruSeq, pinned,
        };
        modeBDynCpu.set(key, entry);
        recalcCpuBytes();
        return entry;
      })();
      inFlightDecodes.set(inflKey, p);
      try { return await p; } finally { inFlightDecodes.delete(inflKey); }
    }

    async function modeBGetDynGpuTex(rel, camName, f, needStraightAlpha, isPrefetch) {
      const hit = modeBDynGpu.get(rel);
      if (hit) { hit.frames.add(f); hit.lastUsedSeq = ++lruSeq; return hit; }
      const inflKey = "gpu:" + rel;
      if (inFlightDecodes.has(inflKey)) {
        const r = await inFlightDecodes.get(inflKey);
        r.frames.add(f); r.lastUsedSeq = ++lruSeq; return r;
      }
      const p = (async () => {
        const { blob } = await fetchBlob(rel, camName, isPrefetch);
        const dec = await decodeBlobToImgOrBitmap(blob, needStraightAlpha);
        const texObj = uploadGpuTexture(dec);
        releaseDecodedSource(dec);
        const entry = {
          cam: camName, frames: new Set([f]), tex: texObj.tex, w: texObj.w, h: texObj.h,
          bytes: texObj.bytes, lastUsedSeq: ++lruSeq, pinned: isAssetPinnedEndPose(rel),
        };
        modeBDynGpu.set(rel, entry);
        recalcGpuBytes();
        return entry;
      })();
      inFlightDecodes.set(inflKey, p);
      try { return await p; } finally { inFlightDecodes.delete(inflKey); }
    }

    // =========================================================================
    // BOUNDED PRIORITY PREFETCH SCHEDULER (Mode B ONLY; strictly disabled on C01!)
    // =========================================================================
    let fgBusy = false;

    function collectWantedRelsForCurrentWindow() {
      const wanted = new Set();
      const curF = state.worldFrame;
      const curCam = state.camera;
      const stbyCam = otherCam(curCam);
      const addStatic = (cam) => {
        const cfg = IDX.staticInputs[cam];
        wanted.add((cam === "Cam_E0_Work" && state.useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate);
        wanted.add(cfg.staticRg16); wanted.add(cfg.receiverDeck);
        wanted.add(cfg.staticShadowMask); wanted.add(cfg.waterMask);
      };
      const addFrame = (cam, f) => {
        if (!IDX.frames[String(f)]) return;
        const refs = getFrameRefs(cam, f);
        for (const r of Object.values(refs)) wanted.add(r);
      };
      addStatic(curCam);
      addFrame(curCam, curF);
      const dir = state.lastDirection >= 0 ? 1 : -1;
      for (let d = 1; d <= activeAheadWin; d++) addFrame(curCam, curF + dir * d);
      for (let d = 1; d <= activeBackWin; d++) addFrame(curCam, curF - dir * d);
      if (standbyHalfWin >= 0) {
        addStatic(stbyCam);
        for (let d = -standbyHalfWin; d <= standbyHalfWin; d++) addFrame(stbyCam, curF + d);
      }
      return wanted;
    }

    function abortObsoletePrefetches(forceAll = false) {
      const wanted = forceAll ? null : collectWantedRelsForCurrentWindow();
      for (const [rel, entry] of inFlightFetches.entries()) {
        if (entry.isPrefetch && (forceAll || !wanted.has(rel))) {
          try { entry.controller.abort(); } catch (_) {}
        }
      }
      bgQueue.length = 0;
      bgQueuedKeys.clear();
    }

    function isJobAlreadyCached(job) {
      const isGl = state.renderer === "webgl2" && webgl2Available;
      if (job.kind === "static") {
        const key = job.cam + (state.useOrigPlate ? ":orig" : ":bridge");
        return isGl ? modeBStaticGpu.has(key) : modeBStaticCpu.has(key);
      }
      const refs = getFrameRefs(job.cam, job.frame);
      if (isGl) {
        return modeBDynGpu.has(refs.deck_alpha) && modeBDynGpu.has(refs.water_rgba)
          && modeBDynGpu.has(refs.ship_rgba) && modeBDynGpu.has(refs.ship_rg16)
          && modeBDynGpu.has(refs.worker_rgba) && modeBDynGpu.has(refs.worker_rg16)
          && modeBDynGpu.has(refs.crate_rgba) && modeBDynGpu.has(refs.crate_rg16);
      }
      return modeBDynCpu.has(refs.deck_alpha) && modeBDynCpu.has(refs.water_rgba)
        && modeBDynCpu.has(refs.ship_rgba + "|" + refs.ship_rg16)
        && modeBDynCpu.has(refs.worker_rgba + "|" + refs.worker_rg16)
        && modeBDynCpu.has(refs.crate_rgba + "|" + refs.crate_rg16);
    }

    function schedulePrefetchWindow() {
      if (state.mode === "A" || !prefetchEnabledParam || state.buildState !== "C13_wonder_100pct_complete") return;
      if (state.viewMode !== "canvas" || fgBusy) return;
      const curF = state.worldFrame;
      const curCam = state.camera;
      const stbyCam = otherCam(curCam);
      const myEpoch = navEpoch;
      const dir = state.lastDirection >= 0 ? 1 : -1;

      const jobs = [];
      // P1: Standby static (one-time) + standby current frame (enables instant anytime cut!)
      if (standbyHalfWin >= 0) {
        jobs.push({ priority: 10, kind: "static", cam: stbyCam, frame: curF, epoch: myEpoch });
        jobs.push({ priority: 11, kind: "frame", cam: stbyCam, frame: curF, epoch: myEpoch });
      }
      // P2: Active camera immediate forward lookahead (+1, +2 prioritized before standby +/-1!)
      for (let d = 1; d <= activeAheadWin; d++) {
        const tf = curF + dir * d;
        if (tf >= LOADING_MIN && tf <= LOADING_MAX && IDX.frames[String(tf)]) {
          jobs.push({ priority: d <= 2 ? (12 + d) : (22 + d), kind: "frame", cam: curCam, frame: tf, epoch: myEpoch });
        }
      }
      // P3: Standby camera +/-1 neighbors
      for (let d = 1; d <= standbyHalfWin; d++) {
        if (IDX.frames[String(curF + d)]) jobs.push({ priority: 16 + d, kind: "frame", cam: stbyCam, frame: curF + d, epoch: myEpoch });
        if (IDX.frames[String(curF - d)]) jobs.push({ priority: 19 + d, kind: "frame", cam: stbyCam, frame: curF - d, epoch: myEpoch });
      }
      // P4: Active camera trailing window
      for (let d = 1; d <= activeBackWin; d++) {
        const tf = curF - dir * d;
        if (tf >= LOADING_MIN && tf <= LOADING_MAX && IDX.frames[String(tf)]) {
          jobs.push({ priority: 30 + d, kind: "frame", cam: curCam, frame: tf, epoch: myEpoch });
        }
      }

      bgQueue.length = 0;
      bgQueuedKeys.clear();
      for (const j of jobs) {
        if (isJobAlreadyCached(j)) continue;
        const jk = `${j.kind}:${j.cam}:${j.frame}`;
        if (!bgQueuedKeys.has(jk)) { bgQueuedKeys.add(jk); bgQueue.push(j); }
      }
      bgQueue.sort((a, b) => a.priority - b.priority);
      pumpBgQueue();
    }

    function pumpBgQueue() {
      if (state.mode === "A" || state.buildState !== "C13_wonder_100pct_complete" || fgBusy) return;
      while (bgRunning < maxBgConcurrency && bgQueue.length > 0 && !fgBusy) {
        const job = bgQueue.shift();
        bgQueuedKeys.delete(`${job.kind}:${job.cam}:${job.frame}`);
        if (job.epoch !== navEpoch || isJobAlreadyCached(job)) continue;
        bgRunning++;
        runBgJob(job).catch(() => {}).finally(() => {
          bgRunning--;
          evictModeBCaches();
          if (bgQueue.length > 0 && !fgBusy && state.buildState === "C13_wonder_100pct_complete") {
            setTimeout(() => pumpBgQueue(), 0);
          } else if (bgRunning === 0 && onHudUpdate) {
            onHudUpdate();
          }
        });
      }
    }

    async function runBgJob(job) {
      if (job.epoch !== navEpoch || fgBusy || state.buildState !== "C13_wonder_100pct_complete") return;
      const isGl = state.renderer === "webgl2" && webgl2Available;
      if (job.kind === "static") {
        if (isGl) await modeBEnsureStaticGpu(job.cam, state.useOrigPlate, true);
        else await modeBEnsureStaticCpu(job.cam, state.useOrigPlate, true);
        return;
      }
      const refs = getFrameRefs(job.cam, job.frame);
      const n8 = !!IDX.staticInputs[job.cam].neighbor8;
      if (isGl) {
        await Promise.all([
          modeBGetDynGpuTex(refs.deck_alpha, job.cam, job.frame, false, true),
          modeBGetDynGpuTex(refs.water_rgba, job.cam, job.frame, true, true),
          modeBGetDynGpuTex(refs.ship_rgba, job.cam, job.frame, true, true),
          modeBGetDynGpuTex(refs.ship_rg16, job.cam, job.frame, false, true),
          modeBGetDynGpuTex(refs.worker_rgba, job.cam, job.frame, true, true),
          modeBGetDynGpuTex(refs.worker_rg16, job.cam, job.frame, false, true),
          modeBGetDynGpuTex(refs.crate_rgba, job.cam, job.frame, true, true),
          modeBGetDynGpuTex(refs.crate_rg16, job.cam, job.frame, false, true),
        ]);
      } else {
        await Promise.all([
          modeBGetDeckAlphaCpu(refs.deck_alpha, job.cam, job.frame, true),
          modeBGetWaterCpu(refs.water_rgba, job.cam, job.frame, true),
          modeBGetActorCpu(refs.ship_rgba, refs.ship_rg16, job.cam, job.frame, n8, true),
          modeBGetActorCpu(refs.worker_rgba, refs.worker_rg16, job.cam, job.frame, n8, true),
          modeBGetActorCpu(refs.crate_rgba, refs.crate_rg16, job.cam, job.frame, n8, true),
        ]);
      }
    }

    // =========================================================================
    // RENDERERS (Canvas2D & WebGL2) — STRICT EPOCH GUARD AGAINST STALE OVERWRITE
    // =========================================================================
    function syncVisibleCanvas() {
      const videoEl = opts.videoEl;
      if (state.viewMode === "video") {
        canvas2d.style.display = "none";
        canvasGl.style.display = "none";
        videoEl.style.display = "block";
      } else {
        videoEl.style.display = "none";
        canvas2d.style.display = state.renderer === "canvas2d" ? "block" : "none";
        canvasGl.style.display = state.renderer === "webgl2" ? "block" : "none";
      }
    }

    async function maybeInjectDelay(camName, f) {
      if (injectedDelayRule && injectedDelayRule.cam === camName && injectedDelayRule.frame === f && injectedDelayRule.delayMs > 0) {
        const ms = injectedDelayRule.delayMs;
        await new Promise((r) => setTimeout(r, ms));
      }
    }

    function compositeCanvas2DCore(st, rois, L, deckObj, deckIs1Ch, waterObj, actList, linBuf, imgOut) {
      const outU8 = imgOut.data;
      if (L.bg) { linBuf.set(st.plateLin); outU8.set(st.plateU8); } else { linBuf.fill(0); outU8.fill(0); }

      if (L.shadow && deckObj) {
        const [dx0, dy0, drw, drh] = rois.deck;
        const dData = deckObj.data;
        const dw = deckObj.w;
        const isTint = st.cfg.deckMode === "m1_tint";
        const tint = st.cfg.deckTintLin || [0.30, 0.36, 0.42];
        const floor = st.cfg.shadowFloorLin || [0.022, 0.017, 0.012];
        for (let y = 0; y < drh; y++) {
          const gy = dy0 + y;
          for (let x = 0; x < drw; x++) {
            const gx = dx0 + x, gi = gy * IMG_W + gx;
            if (!st.deckAllowed[gi]) continue;
            const rawA = deckIs1Ch ? dData[y * dw + x] : dData[(y * dw + x) * 4];
            if (rawA === 0) continue;
            const a = rawA / 255;
            const p3 = gi * 3;
            const r = linBuf[p3], g = linBuf[p3 + 1], b = linBuf[p3 + 2];
            const nr = isTint ? (r * (1 - a) + r * tint[0] * a) : (r * (1 - a) + floor[0] * a);
            const ng = isTint ? (g * (1 - a) + g * tint[1] * a) : (g * (1 - a) + floor[1] * a);
            const nb = isTint ? (b * (1 - a) + b * tint[2] * a) : (b * (1 - a) + floor[2] * a);
            linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
            const o4 = gi * 4;
            outU8[o4] = linToU8(nr); outU8[o4 + 1] = linToU8(ng); outU8[o4 + 2] = linToU8(nb); outU8[o4 + 3] = 255;
          }
        }
      }

      if (L.water && L.ship && waterObj) {
        const [wx0, wy0, wrw, wrh] = rois.water;
        const wData = waterObj.data;
        const ww = waterObj.w;
        for (let y = 0; y < wrh; y++) {
          const gy = wy0 + y;
          for (let x = 0; x < wrw; x++) {
            const gx = wx0 + x, gi = gy * IMG_W + gx;
            if (!st.waterAllowed[gi]) continue;
            const s4 = (y * ww + x) * 4;
            const rawA = wData[s4 + 3];
            if (rawA === 0) continue;
            const a = rawA / 255;
            const p3 = gi * 3;
            const nr = linBuf[p3] * (1 - a) + SRGB_TO_LIN[wData[s4]] * a;
            const ng = linBuf[p3 + 1] * (1 - a) + SRGB_TO_LIN[wData[s4 + 1]] * a;
            const nb = linBuf[p3 + 2] * (1 - a) + SRGB_TO_LIN[wData[s4 + 2]] * a;
            linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
            const o4 = gi * 4;
            outU8[o4] = linToU8(nr); outU8[o4 + 1] = linToU8(ng); outU8[o4 + 2] = linToU8(nb); outU8[o4 + 3] = 255;
          }
        }
      }

      if (actList.length > 0) {
        let ux0 = IMG_W, uy0 = IMG_H, ux1 = 0, uy1 = 0;
        for (const a of actList) {
          ux0 = Math.min(ux0, a.roi[0]); uy0 = Math.min(uy0, a.roi[1]);
          ux1 = Math.max(ux1, a.roi[0] + a.roi[2]); uy1 = Math.max(uy1, a.roi[1] + a.roi[3]);
        }
        ux0 = Math.max(0, ux0); uy0 = Math.max(0, uy0); ux1 = Math.min(IMG_W, ux1); uy1 = Math.min(IMG_H, uy1);
        const slots = [];
        for (let gy = uy0; gy < uy1; gy++) {
          for (let gx = ux0; gx < ux1; gx++) {
            const gi = gy * IMG_W + gx;
            const sz = st.statZ[gi];
            slots.length = 0;
            for (let k = 0; k < actList.length; k++) {
              const A = actList[k];
              const rx = gx - A.roi[0], ry = gy - A.roi[1];
              if (rx < 0 || ry < 0 || rx >= A.roi[2] || ry >= A.roi[3]) continue;
              const si = ry * A.w + rx;
              const al = A.rgba[si * 4 + 3];
              if (al === 0) continue;
              const az = A.z[si];
              if (az <= sz + ZTOL) {
                slots.push({
                  key: az + A.prio * 0.0001,
                  a: al / 255,
                  r: SRGB_TO_LIN[A.rgba[si * 4]],
                  g: SRGB_TO_LIN[A.rgba[si * 4 + 1]],
                  b: SRGB_TO_LIN[A.rgba[si * 4 + 2]],
                });
              }
            }
            if (slots.length === 0) continue;
            if (slots.length > 1) slots.sort((u, v) => u.key - v.key);
            let fgR = 0, fgG = 0, fgB = 0, trans = 1;
            for (let s = 0; s < slots.length; s++) {
              const sl = slots[s], w = trans * sl.a;
              fgR += w * sl.r; fgG += w * sl.g; fgB += w * sl.b;
              trans *= (1 - sl.a);
            }
            const p3 = gi * 3, o4 = gi * 4;
            outU8[o4] = linToU8(fgR + trans * linBuf[p3]);
            outU8[o4 + 1] = linToU8(fgG + trans * linBuf[p3 + 1]);
            outU8[o4 + 2] = linToU8(fgB + trans * linBuf[p3 + 2]);
            outU8[o4 + 3] = 255;
          }
        }
      }
      ctx2d.putImageData(imgOut, 0, 0);
    }

    async function renderCanvas2D(camName, f, myEpoch) {
      const L = state.layers;
      const anyDyn = L.shadow || (L.water && L.ship) || L.ship || L.worker || L.crate;
      const fm = IDX.frames[String(f)];
      const rois = camName === "Cam_E0_Work" ? fm.workRois : IDX.lookbackRois;
      const refs = getFrameRefs(camName, f);
      const tLoad0 = performance.now();

      if (state.mode === "A") {
        // Exact M3 Mode A waterfall: static first, then dynamic!
        const st = await modeAEnsureStaticCpu(camName, state.useOrigPlate);
        await maybeInjectDelay(camName, f);
        if (myEpoch !== navEpoch || camName !== state.camera || f !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1; return false;
        }
        const imgOut = ctx2d.createImageData(IMG_W, IMG_H);
        if (!anyDyn) {
          if (L.bg) imgOut.data.set(st.plateU8); else imgOut.data.fill(0);
          ctx2d.putImageData(imgOut, 0, 0);
          return true;
        }
        const reqs = [];
        if (L.shadow) reqs.push(["deck", refs.deck_alpha]);
        if (L.water && L.ship) reqs.push(["water", refs.water_rgba]);
        if (L.ship) { reqs.push(["shipRgba", refs.ship_rgba]); reqs.push(["shipRg16", refs.ship_rg16]); }
        if (L.worker) { reqs.push(["workerRgba", refs.worker_rgba]); reqs.push(["workerRg16", refs.worker_rg16]); }
        if (L.crate) { reqs.push(["crateRgba", refs.crate_rgba]); reqs.push(["crateRg16", refs.crate_rg16]); }
        const loaded = await Promise.all(reqs.map(([, rel]) => modeAGetCpuRgba(rel, camName)));
        if (myEpoch !== navEpoch || camName !== state.camera || f !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1; return false;
        }
        const aMap = {};
        reqs.forEach(([k], i) => { aMap[k] = loaded[i]; });
        const tComp0 = performance.now();
        const n8 = !!st.cfg.neighbor8;
        const actList = [];
        for (const [en, kr, kz, roi, prio] of [
          [L.ship, "shipRgba", "shipRg16", rois.ship, 2],
          [L.worker, "workerRgba", "workerRg16", rois.worker, 1],
          [L.crate, "crateRgba", "crateRg16", rois.crate, 0],
        ]) {
          if (en && aMap[kr] && aMap[kz]) {
            const zRaw = decodeDepthArray(aMap[kz].data, aMap[kz].w, aMap[kz].h);
            const zFill = fillAAFringeDepth(zRaw, aMap[kr].data, aMap[kr].w, aMap[kr].h, n8);
            actList.push({ rgba: aMap[kr].data, w: aMap[kr].w, z: zFill, roi, prio });
          }
        }
        const linBuf = new Float32Array(IMG_W * IMG_H * 3);
        compositeCanvas2DCore(st, rois, L, aMap.deck, false, aMap.water, actList, linBuf, imgOut);
        const compMs = performance.now() - tComp0;
        telemetry.compositeMsTotal += compMs; telemetry.compositeFrameCount += 1;
        telemetry.lastPhaseMs = { fetchMs: 0, decodeMs: Number((tComp0 - tLoad0).toFixed(2)), compositeMs: Number(compMs.toFixed(2)), gpuUploadMs: 0, totalMs: Number((performance.now() - tLoad0).toFixed(2)) };
        return true;
      }

      // Mode B: Single-wave parallel fetch & decode of static + dynamic simultaneously!
      const n8 = !!IDX.staticInputs[camName].neighbor8;
      const pStatic = modeBEnsureStaticCpu(camName, state.useOrigPlate, false);
      const pDeck = (anyDyn && L.shadow) ? modeBGetDeckAlphaCpu(refs.deck_alpha, camName, f, false) : Promise.resolve(null);
      const pWater = (anyDyn && L.water && L.ship) ? modeBGetWaterCpu(refs.water_rgba, camName, f, false) : Promise.resolve(null);
      const pShip = (anyDyn && L.ship) ? modeBGetActorCpu(refs.ship_rgba, refs.ship_rg16, camName, f, n8, false) : Promise.resolve(null);
      const pWorker = (anyDyn && L.worker) ? modeBGetActorCpu(refs.worker_rgba, refs.worker_rg16, camName, f, n8, false) : Promise.resolve(null);
      const pCrate = (anyDyn && L.crate) ? modeBGetActorCpu(refs.crate_rgba, refs.crate_rg16, camName, f, n8, false) : Promise.resolve(null);

      const [st, deckObj, waterObj, shipObj, workerObj, crateObj] = await Promise.all([
        pStatic, pDeck, pWater, pShip, pWorker, pCrate,
      ]);
      await maybeInjectDelay(camName, f);

      // STRICT anti-stale-overwrite gate!
      if (myEpoch !== navEpoch || camName !== state.camera || f !== state.worldFrame) {
        telemetry.staleDiscardedCount += 1;
        return false;
      }

      const tComp0 = performance.now();
      if (!anyDyn) {
        if (L.bg) scratchImgData.data.set(st.plateU8); else scratchImgData.data.fill(0);
        ctx2d.putImageData(scratchImgData, 0, 0);
      } else {
        const actList = [];
        if (shipObj) actList.push({ rgba: shipObj.rgba, w: shipObj.w, z: shipObj.zFill, roi: rois.ship, prio: 2 });
        if (workerObj) actList.push({ rgba: workerObj.rgba, w: workerObj.w, z: workerObj.zFill, roi: rois.worker, prio: 1 });
        if (crateObj) actList.push({ rgba: crateObj.rgba, w: crateObj.w, z: crateObj.zFill, roi: rois.crate, prio: 0 });
        compositeCanvas2DCore(st, rois, L, deckObj, true, waterObj, actList, scratchLinBuf, scratchImgData);
      }
      const compMs = performance.now() - tComp0;
      telemetry.compositeMsTotal += compMs; telemetry.compositeFrameCount += 1;
      telemetry.lastPhaseMs = { fetchMs: 0, decodeMs: Number((tComp0 - tLoad0).toFixed(2)), compositeMs: Number(compMs.toFixed(2)), gpuUploadMs: 0, totalMs: Number((performance.now() - tLoad0).toFixed(2)) };
      return true;
    }

    async function renderWebGL2(camName, f, myEpoch) {
      if (!webgl2Available || !glProg) {
        state.renderer = "canvas2d"; syncVisibleCanvas();
        return renderCanvas2D(camName, f, myEpoch);
      }
      const L = state.layers;
      const cfg = IDX.staticInputs[camName];
      const fm = IDX.frames[String(f)];
      const rois = camName === "Cam_E0_Work" ? fm.workRois : IDX.lookbackRois;
      const refs = getFrameRefs(camName, f);
      const tLoad0 = performance.now();
      let texMap = {};

      if (state.mode === "A") {
        const plateRel = (camName === "Cam_E0_Work" && state.useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
        const reqs = [
          ["plate", plateRel], ["statRg16", cfg.staticRg16], ["deckMask", cfg.receiverDeck],
          ["shadowMask", cfg.staticShadowMask], ["waterMask", cfg.waterMask],
        ];
        if (L.shadow) reqs.push(["deck", refs.deck_alpha]);
        if (L.water && L.ship) reqs.push(["water", refs.water_rgba]);
        if (L.ship) { reqs.push(["shipRgba", refs.ship_rgba]); reqs.push(["shipRg16", refs.ship_rg16]); }
        if (L.worker) { reqs.push(["workerRgba", refs.worker_rgba]); reqs.push(["workerRg16", refs.worker_rg16]); }
        if (L.crate) { reqs.push(["crateRgba", refs.crate_rgba]); reqs.push(["crateRg16", refs.crate_rg16]); }
        const loaded = await Promise.all(reqs.map(([, r]) => modeAGetGpuTex(r, camName)));
        reqs.forEach(([k], i) => { texMap[k] = loaded[i].tex; });
      } else {
        const pSt = modeBEnsureStaticGpu(camName, state.useOrigPlate, false);
        const dynReqs = [];
        if (L.shadow) dynReqs.push(["deck", refs.deck_alpha, false]);
        if (L.water && L.ship) dynReqs.push(["water", refs.water_rgba, true]);
        if (L.ship) { dynReqs.push(["shipRgba", refs.ship_rgba, true]); dynReqs.push(["shipRg16", refs.ship_rg16, false]); }
        if (L.worker) { dynReqs.push(["workerRgba", refs.worker_rgba, true]); dynReqs.push(["workerRg16", refs.worker_rg16, false]); }
        if (L.crate) { dynReqs.push(["crateRgba", refs.crate_rgba, true]); dynReqs.push(["crateRg16", refs.crate_rg16, false]); }
        const [stGpu, ...dynTex] = await Promise.all([
          pSt, ...dynReqs.map(([, r, sa]) => modeBGetDynGpuTex(r, camName, f, sa, false)),
        ]);
        texMap = {
          plate: stGpu.plate.tex, statRg16: stGpu.statRg16.tex, deckMask: stGpu.deckMask.tex,
          shadowMask: stGpu.shadowMask.tex, waterMask: stGpu.waterMask.tex,
        };
        dynReqs.forEach(([k], i) => { texMap[k] = dynTex[i].tex; });
      }

      await maybeInjectDelay(camName, f);
      if (myEpoch !== navEpoch || camName !== state.camera || f !== state.worldFrame) {
        telemetry.staleDiscardedCount += 1;
        return false;
      }

      const tDraw0 = performance.now();
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(glProg);
      gl.bindVertexArray(glVao);
      const bind = (u, name, tx) => { gl.activeTexture(gl.TEXTURE0 + u); gl.bindTexture(gl.TEXTURE_2D, tx || dummyTex); gl.uniform1i(glLocs[name], u); };
      bind(0, "uPlate", texMap.plate); bind(1, "uStaticRg16", texMap.statRg16);
      bind(2, "uDeckMask", texMap.deckMask); bind(3, "uShadowMask", texMap.shadowMask); bind(4, "uWaterMask", texMap.waterMask);
      bind(5, "uDeckAlpha", texMap.deck); bind(6, "uWaterRgba", texMap.water);
      bind(7, "uShipRgba", texMap.shipRgba); bind(8, "uShipRg16", texMap.shipRg16);
      bind(9, "uWorkerRgba", texMap.workerRgba); bind(10, "uWorkerRg16", texMap.workerRg16);
      bind(11, "uCrateRgba", texMap.crateRgba); bind(12, "uCrateRg16", texMap.crateRg16);
      gl.uniform2i(glLocs.uRes, IMG_W, IMG_H);
      gl.uniform4iv(glLocs.uDeckRoi, rois.deck); gl.uniform4iv(glLocs.uWaterRoi, rois.water);
      gl.uniform4iv(glLocs.uShipRoi, rois.ship); gl.uniform4iv(glLocs.uWorkerRoi, rois.worker); gl.uniform4iv(glLocs.uCrateRoi, rois.crate);
      gl.uniform1i(glLocs.uEnableBg, L.bg ? 1 : 0);
      gl.uniform1i(glLocs.uEnableDeck, (L.shadow && texMap.deck) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableWater, (L.water && L.ship && texMap.water) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableShip, (L.ship && texMap.shipRgba) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableWorker, (L.worker && texMap.workerRgba) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableCrate, (L.crate && texMap.crateRgba) ? 1 : 0);
      gl.uniform1i(glLocs.uDeckMode, cfg.deckMode === "m1_tint" ? 1 : 0);
      gl.uniform1i(glLocs.uNeighbor8, cfg.neighbor8 ? 1 : 0);
      gl.uniform3fv(glLocs.uDeckTint, cfg.deckTintLin || [0.30, 0.36, 0.42]);
      gl.uniform3fv(glLocs.uShadowFloor, cfg.shadowFloorLin || [0.022, 0.017, 0.012]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.flush();
      const drawMs = performance.now() - tDraw0;
      telemetry.compositeMsTotal += drawMs; telemetry.compositeFrameCount += 1;
      telemetry.lastPhaseMs = { fetchMs: 0, decodeMs: Number((tDraw0 - tLoad0).toFixed(2)), compositeMs: Number(drawMs.toFixed(2)), gpuUploadMs: 0, totalMs: Number((performance.now() - tLoad0).toFixed(2)) };
      return true;
    }

    function evaluateShipmentEvent(f) {
      if (state.buildState !== "C13_wonder_100pct_complete") return;
      if (f >= IDX.landingFrame && state.shipmentArmed) {
        state.shipmentCount += 1;
        state.shipmentArmed = false;
      }
    }

    async function renderFrame() {
      const myEpoch = ++navEpoch;
      const targetCam = state.camera;
      const targetFrame = state.worldFrame;
      const t0 = performance.now();
      syncVisibleCanvas();

      if (state.buildState !== "C13_wonder_100pct_complete") {
        abortObsoletePrefetches(true);
        ctx2d.clearRect(0, 0, IMG_W, IMG_H);
        if (gl) { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); }
        blockedBanner.style.display = "flex";
        blockedMeta.textContent = `sample=${state.buildState} | worldFrame=f${pad3(targetFrame)} | simDispatch=0 | prefetch=0`;
        state.lastRenderMs = performance.now() - t0;
        if (onHudUpdate) onHudUpdate();
        return false;
      }
      blockedBanner.style.display = "none";

      // Abort ONLY stale prefetches outside the new [activeWindow U standbyWindow]!
      if (state.mode !== "A") abortObsoletePrefetches(false);

      let committed = false;
      fgBusy = true;
      try {
        committed = state.renderer === "webgl2"
          ? await renderWebGL2(targetCam, targetFrame, myEpoch)
          : await renderCanvas2D(targetCam, targetFrame, myEpoch);
      } catch (err) {
        if (err && err.name === "AbortError") {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        throw err;
      } finally {
        if (myEpoch === navEpoch) fgBusy = false;
      }
      if (!committed || myEpoch !== navEpoch) return false;

      state.lastCommittedCamera = targetCam;
      state.lastCommittedFrame = targetFrame;
      state.lastRenderMs = Number((performance.now() - t0).toFixed(2));

      if (state.mode !== "A") {
        evictModeBCaches();
        // Schedule background cross-camera standby + lookahead AFTER foreground frame is committed!
        setTimeout(() => { if (myEpoch === navEpoch && !fgBusy) schedulePrefetchWindow(); }, 0);
      }
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    // Real-time 24fps playback loop tracking dropped frames honestly!
    let playStartTs = 0, playStartFrame = 60, lastPlayFrame = 60;
    const playStats = { framesAttempted: 0, framesRendered: 0, framesDropped: 0, frameMs: [], active: false };
    let playPending = false;

    function rafPlayTick(ts) {
      if (!state.playing) { playStats.active = false; return; }
      if (!playStartTs) { playStartTs = ts; playStartFrame = state.worldFrame; lastPlayFrame = state.worldFrame; }
      const expectedF = Math.min(LOADING_MAX, playStartFrame + Math.floor(((ts - playStartTs) * IDX.fps) / 1000));
      if (expectedF > lastPlayFrame && !playPending) {
        const skipped = expectedF - lastPlayFrame - 1;
        if (skipped > 0) playStats.framesDropped += skipped;
        playStats.framesAttempted += (expectedF - lastPlayFrame);
        lastPlayFrame = expectedF;
        state.lastDirection = 1;
        state.worldFrame = expectedF;
        evaluateShipmentEvent(expectedF);
        playPending = true;
        const tf0 = performance.now();
        renderFrame().then((ok) => {
          playPending = false;
          if (ok) {
            playStats.framesRendered += 1;
            playStats.frameMs.push(performance.now() - tf0);
          }
          if (state.worldFrame >= LOADING_MAX) {
            state.playing = false; playStats.active = false;
            if (onHudUpdate) onHudUpdate();
          }
        });
      } else if (expectedF >= LOADING_MAX && !playPending) {
        state.playing = false; playStats.active = false;
        if (onHudUpdate) onHudUpdate();
        return;
      }
      requestAnimationFrame(rafPlayTick);
    }

    function startPlay() {
      if (state.playing) return;
      if (state.worldFrame < LOADING_MIN || state.worldFrame >= LOADING_MAX) state.worldFrame = LOADING_MIN;
      state.playing = true;
      playStartTs = 0; playPending = false;
      playStats.framesAttempted = 0; playStats.framesRendered = 0; playStats.framesDropped = 0; playStats.frameMs = []; playStats.active = true;
      if (onHudUpdate) onHudUpdate();
      requestAnimationFrame(rafPlayTick);
    }
    function stopPlay() { state.playing = false; playStats.active = false; if (onHudUpdate) onHudUpdate(); }

    const _fencePx = new Uint8Array(4);
    function syncGpuFence() {
      if (state.renderer === "webgl2" && gl) gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, _fencePx);
    }

    function getActiveCanvasPixels() {
      if (state.renderer === "webgl2" && gl) {
        const buf = new Uint8Array(IMG_W * IMG_H * 4);
        gl.readPixels(0, 0, IMG_W, IMG_H, gl.RGBA, gl.UNSIGNED_BYTE, buf);
        const out = new Uint8Array(IMG_W * IMG_H * 4);
        const rowB = IMG_W * 4;
        for (let y = 0; y < IMG_H; y++) out.set(buf.subarray((IMG_H - 1 - y) * rowB, (IMG_H - y) * rowB), y * rowB);
        return out;
      }
      return ctx2d.getImageData(0, 0, IMG_W, IMG_H).data;
    }

    async function waitPrefetchIdle(timeoutMs = 5000) {
      const deadline = performance.now() + timeoutMs;
      while (performance.now() < deadline) {
        if (bgRunning === 0 && bgQueue.length === 0 && inFlightFetches.size === 0) return true;
        await new Promise((r) => setTimeout(r, 15));
      }
      return false;
    }

    async function setWorldFrame(f) {
      const target = Number(f);
      if (!IDX.frames[String(target)]) throw new Error("Unsupported frame: " + target);
      if (target !== state.worldFrame) state.lastDirection = target > state.worldFrame ? 1 : -1;
      state.worldFrame = target;
      evaluateShipmentEvent(target);
      return await renderFrame();
    }

    async function setCamera(cam) {
      if (cam !== "Cam_E0_Work" && cam !== "Cam_M1_Lookback") throw new Error("Invalid camera: " + cam);
      const t0 = performance.now();
      state.camera = cam;
      const ok = await renderFrame();
      if (ok) {
        state.lastSwitchMs = Number((performance.now() - t0).toFixed(2));
        if (onHudUpdate) onHudUpdate();
      }
      return ok;
    }

    async function setMode(m) {
      const next = (m === "A" || m === "C") ? m : "B";
      if (next === state.mode) return;
      stopPlay();
      clearAllCachesForModeSwitch();
      state.mode = next;
      await renderFrame();
    }

    async function setRenderer(eng) {
      state.renderer = (eng === "webgl2" && webgl2Available) ? "webgl2" : "canvas2d";
      await renderFrame();
    }

    async function replayFromStart() {
      stopPlay();
      state.shipmentCount = 0;
      state.shipmentArmed = true;
      state.lastDirection = 1;
      state.worldFrame = LOADING_MIN;
      await renderFrame();
    }

    return {
      IDX,
      movieUrl,
      state,
      telemetry,
      glInfo,
      webgl2Available,
      playStats,
      setWorldFrame,
      setCamera,
      setMode,
      setRenderer,
      setUseOrigPlate: async (v) => { state.useOrigPlate = !!v; await renderFrame(); },
      setBuildState: async (s) => { state.buildState = s; stopPlay(); await renderFrame(); },
      setLayers: async (patch) => { Object.assign(state.layers, patch); await renderFrame(); },
      setPureMode: (on) => { state.pureMode = !!on; document.body.classList.toggle("pure-mode", state.pureMode); },
      setInjectedDecodeDelay: (cam, frame, delayMs) => {
        injectedDelayRule = delayMs > 0 ? { cam, frame: Number(frame), delayMs: Number(delayMs) } : null;
      },
      startPlay,
      stopPlay,
      replayFromStart,
      renderFrame,
      syncGpuFence,
      waitPrefetchIdle,
      getActiveCanvasPixels,
      getCanvasDataURL: () => (state.renderer === "webgl2" ? canvasGl : canvas2d).toDataURL("image/png"),
      getState: () => ({
        mode: state.mode,
        camera: state.camera,
        renderer: state.renderer,
        webgl2Available,
        buildState: state.buildState,
        worldFrame: state.worldFrame,
        lastCommittedCamera: state.lastCommittedCamera,
        lastCommittedFrame: state.lastCommittedFrame,
        playing: state.playing,
        shipmentCount: state.shipmentCount,
        shipmentArmed: state.shipmentArmed,
        simDispatch: state.simDispatch,
        useOrigPlate: state.useOrigPlate,
        layers: { ...state.layers },
        coldLoadMs: state.coldLoadMs,
        lastRenderMs: state.lastRenderMs,
        lastSwitchMs: state.lastSwitchMs,
        ready: state.ready,
        bgQueueLen: bgQueue.length,
        bgRunning,
        cachedDynCpuEntries: state.mode === "A" ? modeACpuRgbaCache.size : modeBDynCpu.size,
        cachedDynGpuEntries: state.mode === "A" ? modeAGpuTexCache.size : modeBDynGpu.size,
        glInfo: { ...glInfo },
        playStats: {
          framesAttempted: playStats.framesAttempted,
          framesRendered: playStats.framesRendered,
          framesDropped: playStats.framesDropped,
          frameMsCount: playStats.frameMs.length,
        },
        telemetry: {
          ...telemetry,
          networkBytesByCam: { ...telemetry.networkBytesByCam },
          lastPhaseMs: { ...telemetry.lastPhaseMs },
        },
      }),
      compareActiveWithImageUrl: async (refUrl) => {
        const resp = await fetch(refUrl);
        if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${refUrl}`);
        const blob = await resp.blob();
        const dec = await decodeBlobToImgOrBitmap(blob, false);
        const ref = extractPixels(dec, false);
        releaseDecodedSource(dec);
        const cur = getActiveCanvasPixels();
        let maxR = 0, maxG = 0, maxB = 0, exact0 = 0, eq1 = 0, gt1 = 0;
        const n = IMG_W * IMG_H;
        for (let i = 0; i < n; i++) {
          const k = i * 4;
          const dr = Math.abs(cur[k] - ref[k]), dg = Math.abs(cur[k + 1] - ref[k + 1]), db = Math.abs(cur[k + 2] - ref[k + 2]);
          if (dr > maxR) maxR = dr; if (dg > maxG) maxG = dg; if (db > maxB) maxB = db;
          const dm = Math.max(dr, dg, db);
          if (dm === 0) exact0++; else if (dm === 1) eq1++; else gt1++;
        }
        return { total_px: n, exact0_px: exact0, eq1_px: eq1, gt1_px: gt1, max_abs_rgb: [maxR, maxG, maxB] };
      },
      boot: async () => {
        const tBoot = performance.now();
        evaluateShipmentEvent(state.worldFrame);
        await renderFrame();
        state.coldLoadMs = Number((performance.now() - tBoot).toFixed(2));
        state.ready = true;
        if (onHudUpdate) onHudUpdate();
      },
    };
  };
})();
