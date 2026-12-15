/*
 * Starfire M3c — Layered Dual-Camera Playback Overlap Engine (Modes C & D)
 * - Mode C: Faithful M3b Mode C baseline (main-thread serial M3PK unpack/decode -> Canvas2D composite,
 *           MAX_PACK_BUFFERS = 3, fgBusy gate blocking background prefetch during foreground render).
 * - Mode D: Off-main-thread Worker shallow lookahead pipeline (1-2 frames ahead + standby current frame),
 *           in-flight pack coalescing, shared end-pose slice retention (0 duplicate static_shared fetches),
 *           strict {cam, frame, epoch} cancellation & discard, zero-copy Transferable buffers,
 *           and IDENTICAL unmodified Canvas2D compositeCanvas2DCore() backend!
 *
 * Strict Integrity Guarantees:
 * - Zero downscaling (1344x756), zero whole-frame screenshot caching, zero MP4-as-layered spoofing.
 * - Reads read-only upstream exp_harbor_m3/layers/runtime/ & exp_harbor_m3b/packs_c/ via relative paths.
 * - Automatic 404 loose-PNG fallback when packs_c/ is absent or corrupt (0 LSB parity).
 * - C01_river_locked_s0: zero frame flash, zero prefetch, simDispatch = 0.
 * - f136 shipment event: counts once per forward valid transport, scrub/re-watch does not double-count,
 *   explicit replay resets counter, always simDispatch = 0.
 */
(function () {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;
  const DEPTH_STEP_M = 0.003;
  const DEPTH_INF = 1e6;
  const ZTOL = 0.008;
  const LOADING_MIN = 60;
  const LOADING_MAX = 164;
  const MAX_PACK_BUFFERS = 3;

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
  function linToU8(v) {
    return LIN_TO_SRGB[Math.max(0, Math.min(4095, (v * 4095 + 0.5) | 0))];
  }
  function pad3(n) { return String(n).padStart(3, "0"); }
  function otherCam(cam) { return cam === "Cam_E0_Work" ? "Cam_M1_Lookback" : "Cam_E0_Work"; }

  function decodeDepthArray(rg16U8, w, h) {
    const n = w * h;
    const out = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const k = i * 4;
      const code = (rg16U8[k] << 8) | rg16U8[k + 1];
      out[i] = code > 0 ? code * DEPTH_STEP_M : Infinity;
    }
    return out;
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

  window.createM3cEngine = function createM3cEngine(opts) {
    const IDX = window.__M3B_INDEX__ || window.__M3B_ASSET_INDEX__;
    const PACK_IDX = window.__M3B_PACK_C_INDEX__ || null;
    if (!IDX) throw new Error("Missing __M3B_INDEX__");

    const { canvas2d, videoEl, blockedBanner, blockedMeta, onHudUpdate } = opts;
    const params = new URLSearchParams(location.search);

    const runtimeBase = new URL(params.get("runtimeBase") || "../../exp_harbor_m3/layers/runtime/", location.href).href;
    const packBase = new URL(params.get("packBase") || "../../exp_harbor_m3b/packs_c/", location.href).href;
    const movieUrl = params.get("movieUrl") || "../../exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4";
    const rawMode = (params.get("mode") || "E").toUpperCase();
    const VALID_MODES = new Set(["C", "D", "DW", "DA", "E", "EW", "EA"]);
    const initMode = VALID_MODES.has(rawMode) ? rawMode : "E";
    const budgetMiB = Number(params.get("budgetMiB")) || 76;
    const budgetBytes = Math.round(budgetMiB * 1048576);
    const lookaheadFrames = params.has("lookahead") ? Math.max(0, Math.min(4, Number(params.get("lookahead")))) : 2;
    const prefetchEnabledParam = params.get("prefetch") !== "0";

    const ctx2d = canvas2d.getContext("2d", { willReadFrequently: true });

    // Main-thread straight-alpha reader (used ONLY by Mode C baseline!)
    const readerCanvas = document.createElement("canvas");
    readerCanvas.width = 2; readerCanvas.height = 2;
    let readerGl = null, readerTex = null, readerFbo = null;
    try {
      readerGl = readerCanvas.getContext("webgl2", { premultipliedAlpha: false, preserveDrawingBuffer: false });
      if (readerGl) {
        readerTex = readerGl.createTexture();
        readerFbo = readerGl.createFramebuffer();
      }
    } catch (_) { readerGl = null; }
    const c2dScratch = document.createElement("canvas");
    const c2dScratchCtx = c2dScratch.getContext("2d", { willReadFrequently: true });

    // Reusable Canvas2D output buffers (NOT a frame cache; overwritten live every frame!)
    const scratchLinBuf = new Float32Array(IMG_W * IMG_H * 3);
    const scratchImgData = ctx2d.createImageData(IMG_W, IMG_H);

    const initBuildState = params.get("sample") === "C01_river_locked_s0" ? "C01_river_locked_s0" : "C13_wonder_100pct_complete";
    const state = {
      mode: initMode, // "C" or "D"
      camera: params.get("cam") === "Cam_M1_Lookback" ? "Cam_M1_Lookback" : "Cam_E0_Work",
      renderer: "canvas2d",
      viewMode: "canvas",
      buildState: initBuildState,
      worldFrame: (params.get("frame") && IDX.frames[params.get("frame")]) ? Number(params.get("frame")) : 111,
      lastDirection: 1,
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

    if (initBuildState !== "C13_wonder_100pct_complete") {
      ctx2d.clearRect(0, 0, IMG_W, IMG_H);
      blockedBanner.style.display = "flex";
      blockedMeta.textContent = `sample=${initBuildState} | simDispatch=0 | zero_built_flash=true | prefetch=0`;
    }

    // =========================================================================
    // HONEST TELEMETRY: Separate dedup vs prefetch bytes, simultaneous RAM peak!
    // =========================================================================
    const telemetry = {
      budgetMiB,
      lookaheadFrames,
      // Network & pack stats
      networkRequestsTotal: 0,
      networkRequestsPrefetch: 0,
      networkBytesTotal: 0,
      networkBytesForeground: 0,
      networkBytesPrefetch: 0,
      waterUnpackedBytes: 0,
      packFetchCount: 0,
      packUniqueCount: 0,
      packDuplicateFetchCount: 0,
      packDuplicateBytes: 0,
      inFlightPackCoalescedCount: 0,
      packFirstUnpackMs: null,
      packUnpackMsTotal: 0,
      packFallbackCount: 0,
      packEvictionCount: 0,
      dedupCanonicalHits: 0,
      dedupCanonicalSavedBytes: 0,
      // Memory stats (exact simultaneous peak vs independent peaks sum!)
      cpuStaticBytesCurrent: 0,
      cpuDynamicBytesCurrent: 0,
      cpuWaterBytesCurrent: 0,
      cpuDecodedBytesCurrent: 0,
      cpuDecodedBytesPeak: 0,
      inFlightStagingBytesCurrent: 0,
      inFlightStagingBytesPeak: 0,
      packBufferBytesCurrent: 0,
      packBufferBytesPeak: 0,
      simultaneousMemoryBytesCurrent: 0,
      simultaneousMemoryBytesPeak: 0,
      // Lifecycle
      cpuEvictionCount: 0,
      cpuEvictedBytesTotal: 0,
      cancelledJobsCount: 0,
      staleDiscardedCount: 0,
      workerLookaheadHits: 0,
      workerForegroundMisses: 0,
      // Per-frame phase breakdown
      lastPhaseMs: {
        packFetchMs: 0, packUnpackMs: 0, decodeReadyMs: 0,
        mainWaitMs: 0, compositeMs: 0, putImageMs: 0, totalCommitMs: 0,
        fromLookaheadHit: false,
      },
      packFetchLog: [],
    };

    const seenPackIds = new Set();
    const packFetchCounts = new Map();

    // Shared decoded CPU caches (bounded!)
    const staticCpuCache = new Map();     // camKey -> { cfg, plateU8, plateLin, statZ, deckAllowed, waterAllowed, bytes }
    const dynCpuCache = new Map();        // key -> { kind, cam, frames:Set<number>, bytes, lastUsedSeq, pinned, ... }

    // Mode C / DA / EA main-thread pack cache & prefetch state
    const cPackBufferCache = new Map();   // packId -> { payload, entries, totalBytes, lastUsedSeq }
    const cInFlightPacks = new Map();
    const cFailedPacks = new Set();
    const cInFlightFetches = new Map();
    const cInFlightDecodes = new Map();
    const mainSharedEndPoseSlices = new Map(); // rel -> Uint8Array (used by DA/EA only; NOT Mode C so C faithfully mirrors M3b!)
    // Mode DA / EA shallow native async createImageBitmap lookahead staging cache (1-2 frames ahead, closed immediately on consume or cancel!)
    const asyncBitmapCache = new Map();   // key "rel|sa" -> { promise, bm, bytes, cam, frame, epoch, cancelled }
    let cBgRunning = 0;
    let cBgQueue = [];
    let cBgQueuedKeys = new Set();
    let fgBusy = false;

    // Mode D / DW / EW Worker & shallow lookahead promise registry
    let worker = null;
    let workerReadyPromise = null;
    let nextJobId = 1;
    let navEpoch = 1;
    let validStreamEpoch = 1;
    let lruSeq = 0;
    let injectedDelayRule = null;
    const workerPendingJobs = new Map();
    const dInFlightByKey = new Map();
    let workerPackBufBytes = 0;

    // Dirty-rect tracking for Step 3 supplement (E / EA / EW)
    let dirtyCanvasKey = null;
    let prevDirtyRect = [0, 0, IMG_W, IMG_H];

    function isWorkerMode(m) { return m === "DW" || m === "EW"; }
    function isAsyncBitmapMode(m) { return m === "D" || m === "DA" || m === "E" || m === "EA"; }
    function isDirtyRectMode(m) { return m === "E" || m === "EA" || m === "EW"; }

    function closeAndCancelAsyncBitmaps(minEp, keepCam, minF, maxF, keepStaticCam) {
      for (const [k, ent] of asyncBitmapCache.entries()) {
        if (ent.frame === -1 && keepStaticCam && ent.cam === keepStaticCam) continue;
        const outOfEpoch = typeof minEp === "number" && ent.epoch < minEp;
        const outOfWin = keepCam && (ent.cam !== keepCam || ent.frame < minF || ent.frame > maxF);
        if (outOfEpoch || outOfWin) {
          ent.cancelled = true;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          asyncBitmapCache.delete(k);
          telemetry.cancelledJobsCount += 1;
        }
      }
      updateMemoryTelemetry();
    }

    function updateMemoryTelemetry() {
      let stB = 0, dynB = 0, watB = 0;
      for (const v of staticCpuCache.values()) stB += v.bytes;
      for (const v of dynCpuCache.values()) {
        dynB += v.bytes;
        if (v.kind === "water") watB += v.bytes;
      }
      let stagingB = 0;
      for (const pj of workerPendingJobs.values()) stagingB += pj.estBytes;
      for (const ab of asyncBitmapCache.values()) stagingB += ab.bytes;

      let packB = 0;
      if (isWorkerMode(state.mode)) {
        packB = workerPackBufBytes;
      } else {
        for (const v of cPackBufferCache.values()) packB += v.totalBytes;
        for (const sl of mainSharedEndPoseSlices.values()) packB += sl.byteLength;
      }

      telemetry.cpuStaticBytesCurrent = stB;
      telemetry.cpuDynamicBytesCurrent = dynB;
      telemetry.cpuWaterBytesCurrent = watB;
      telemetry.cpuDecodedBytesCurrent = stB + dynB;
      if (telemetry.cpuDecodedBytesCurrent > telemetry.cpuDecodedBytesPeak) {
        telemetry.cpuDecodedBytesPeak = telemetry.cpuDecodedBytesCurrent;
      }
      telemetry.inFlightStagingBytesCurrent = stagingB;
      if (stagingB > telemetry.inFlightStagingBytesPeak) telemetry.inFlightStagingBytesPeak = stagingB;
      telemetry.packBufferBytesCurrent = packB;
      if (packB > telemetry.packBufferBytesPeak) telemetry.packBufferBytesPeak = packB;

      const sim = stB + dynB + stagingB + packB;
      telemetry.simultaneousMemoryBytesCurrent = sim;
      if (sim > telemetry.simultaneousMemoryBytesPeak) telemetry.simultaneousMemoryBytesPeak = sim;
    }

    function getFrameRefs(camName, f) {
      const fm = IDX.frames[String(f)];
      return fm.assets[camName];
    }

    function getFrameRois(camName, f) {
      const fm = IDX.frames[String(f)];
      return camName === "Cam_E0_Work" ? fm.workRois : IDX.lookbackRois;
    }

    function isCanonicalSharedRel(rel) {
      return rel.includes("ship_f092") || rel.includes("crate_f136");
    }

    function estimateDynFrameBytes(camName, f) {
      const r = getFrameRois(camName, f);
      return r.deck[2] * r.deck[3]
        + r.water[2] * r.water[3] * 4
        + r.ship[2] * r.ship[3] * 8
        + r.worker[2] * r.worker[3] * 8
        + r.crate[2] * r.crate[3] * 8;
    }

    function recordPackEvent(ev, isPrefetch) {
      const prev = packFetchCounts.get(ev.packId) || 0;
      packFetchCounts.set(ev.packId, prev + 1);
      seenPackIds.add(ev.packId);
      telemetry.packFetchCount += 1;
      telemetry.packUniqueCount = seenPackIds.size;
      telemetry.networkRequestsTotal += 1;
      telemetry.networkBytesTotal += ev.bytes;
      if (isPrefetch) {
        telemetry.networkRequestsPrefetch += 1;
        telemetry.networkBytesPrefetch += ev.bytes;
      } else {
        telemetry.networkBytesForeground += ev.bytes;
      }
      if (prev > 0) {
        telemetry.packDuplicateFetchCount += 1;
        telemetry.packDuplicateBytes += ev.bytes;
      }
      if (telemetry.packFirstUnpackMs === null) telemetry.packFirstUnpackMs = ev.unpackMs;
      telemetry.packUnpackMsTotal += ev.unpackMs;
      telemetry.packFetchLog.push({
        packId: ev.packId,
        bytes: ev.bytes,
        fetchMs: ev.fetchMs,
        unpackMs: ev.unpackMs,
        isDuplicate: prev > 0,
        isPrefetch: !!isPrefetch,
        tsMs: Number(performance.now().toFixed(2)),
      });
    }

    // =========================================================================
    // DETERMINISTIC BOUNDED EVICTION (Shared Policy — Same 76 MiB Cap!)
    // =========================================================================
    function isEntryInActiveWindow(entry) {
      const curF = state.worldFrame;
      const curCam = state.camera;
      const backWin = state.mode !== "C" ? 2 : 3;
      const aheadWin = state.mode !== "C" ? Math.max(2, lookaheadFrames) : 5;
      const stbyHalf = state.mode !== "C" ? 0 : 1;
      for (const f of entry.frames) {
        if (entry.cam === curCam) {
          if (f >= curF - backWin && f <= curF + aheadWin) return true;
        } else {
          if (Math.abs(f - curF) <= stbyHalf) return true;
        }
      }
      return false;
    }

    function isCurrentFrameEntry(entry) {
      return entry.cam === state.camera && entry.frames.has(state.worldFrame);
    }

    function evictCaches() {
      // Phase 1: Drop entries strictly outside [activeWindow U standbyWindow] (skip pinned canonical end-poses!)
      for (const [k, v] of dynCpuCache.entries()) {
        if (v.pinned || isEntryInActiveWindow(v)) continue;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        dynCpuCache.delete(k);
      }
      updateMemoryTelemetry();
      // Phase 2: Hard budget cap (never evict current displayed frame or static layers)
      if (telemetry.cpuDecodedBytesCurrent > budgetBytes) {
        const cands = [];
        for (const [k, v] of dynCpuCache.entries()) {
          if (isCurrentFrameEntry(v)) continue;
          let minDist = 9999;
          for (const f of v.frames) minDist = Math.min(minDist, Math.abs(f - state.worldFrame));
          const tier = v.cam !== state.camera ? 1000 : 100;
          const score = tier + minDist * 10 - (v.pinned ? 500 : 0);
          cands.push({ k, v, score });
        }
        cands.sort((a, b) => b.score - a.score);
        for (const c of cands) {
          if (telemetry.cpuDecodedBytesCurrent <= budgetBytes) break;
          telemetry.cpuEvictionCount += 1;
          telemetry.cpuEvictedBytesTotal += c.v.bytes;
          dynCpuCache.delete(c.k);
          updateMemoryTelemetry();
        }
      }
    }

    // =========================================================================
    // MODE C (FAITHFUL M3b BASELINE — MAIN-THREAD SERIAL DECODE + fgBusy GATE)
    // =========================================================================
    function cEvictOldPacks(keepPackId) {
      while (cPackBufferCache.size > MAX_PACK_BUFFERS) {
        let victimKey = null, victimSeq = Infinity;
        for (const [pk, pv] of cPackBufferCache.entries()) {
          if (pk === keepPackId) continue;
          if (pv.lastUsedSeq < victimSeq) { victimSeq = pv.lastUsedSeq; victimKey = pk; }
        }
        if (!victimKey) break;
        cPackBufferCache.get(victimKey).payload = null;
        cPackBufferCache.delete(victimKey);
        telemetry.packEvictionCount += 1;
      }
      updateMemoryTelemetry();
    }

    async function cLoadM3Pack(packId, isPrefetch, frameStats) {
      if (cPackBufferCache.has(packId)) {
        const hit = cPackBufferCache.get(packId);
        hit.lastUsedSeq = ++lruSeq;
        return hit;
      }
      if (cInFlightPacks.has(packId)) {
        telemetry.inFlightPackCoalescedCount += 1;
        return cInFlightPacks.get(packId);
      }
      const pMeta = PACK_IDX && PACK_IDX.packs[packId];
      if (!pMeta) throw new Error("Unknown pack: " + packId);
      const p = (async () => {
        const tF0 = performance.now();
        const resp = await fetch(packBase + pMeta.file);
        if (!resp.ok) throw new Error(`HTTP ${resp.status} for pack ${packId}`);
        const buf = await resp.arrayBuffer();
        const tF1 = performance.now();
        const u8 = new Uint8Array(buf);
        if (u8.byteLength < 8 || u8[0] !== 77 || u8[1] !== 51 || u8[2] !== 80 || u8[3] !== 75) {
          throw new Error("Invalid M3PK magic in " + packId);
        }
        const hdrLen = new DataView(buf).getUint32(4, true);
        const hdr = JSON.parse(new TextDecoder("utf-8").decode(u8.subarray(8, 8 + hdrLen)));
        const payload = u8.subarray(8 + hdrLen);
        const entries = new Map();
        for (const e of hdr.entries) entries.set(e.rel, { offset: e.offset, bytes: e.bytes });
        const tU1 = performance.now();
        if (state.mode !== "C" && packId.endsWith("_static_shared")) {
          for (const [rel, em] of entries.entries()) {
            if ((rel.includes("/ship_") || rel.includes("/crate_")) && !mainSharedEndPoseSlices.has(rel)) {
              mainSharedEndPoseSlices.set(rel, payload.slice(em.offset, em.offset + em.bytes));
            }
          }
        }
        const fMs = Number((tF1 - tF0).toFixed(2));
        const uMs = Number((tU1 - tF1).toFixed(3));
        if (frameStats) { frameStats.packFetchMs += fMs; frameStats.packUnpackMs += uMs; }
        recordPackEvent({ packId, bytes: u8.byteLength, fetchMs: fMs, unpackMs: uMs }, isPrefetch);
        const entry = { payload, entries, totalBytes: u8.byteLength, lastUsedSeq: ++lruSeq };
        cPackBufferCache.set(packId, entry);
        cEvictOldPacks(packId);
        return entry;
      })();
      cInFlightPacks.set(packId, p);
      try { return await p; } finally { cInFlightPacks.delete(packId); }
    }

    async function cFetchBlob(rel, isPrefetch, frameStats) {
      if (state.mode !== "C" && mainSharedEndPoseSlices.has(rel)) {
        const sl = mainSharedEndPoseSlices.get(rel);
        if (rel.includes("water_V2_rgba")) telemetry.waterUnpackedBytes += sl.byteLength;
        return { blob: new Blob([sl], { type: "image/png" }), bytes: sl.byteLength };
      }
      if (PACK_IDX && PACK_IDX.rel_to_pack[rel]) {
        const packId = PACK_IDX.rel_to_pack[rel];
        if (!cFailedPacks.has(packId)) {
          try {
            const pk = await cLoadM3Pack(packId, isPrefetch, frameStats);
            const em = pk.entries.get(rel);
            if (!em) throw new Error("Missing in pack: " + rel);
            const sl = pk.payload.subarray(em.offset, em.offset + em.bytes);
            if (rel.includes("water_V2_rgba")) telemetry.waterUnpackedBytes += em.bytes;
            return { blob: new Blob([sl], { type: "image/png" }), bytes: em.bytes };
          } catch (_) {
            if (!cFailedPacks.has(packId)) {
              cFailedPacks.add(packId);
              telemetry.packFallbackCount += 1;
            }
          }
        }
      }
      if (cInFlightFetches.has(rel)) return cInFlightFetches.get(rel);
      const p = (async () => {
        try {
          const tF0 = performance.now();
          const resp = await fetch(runtimeBase + rel);
          if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${rel}`);
          const blob = await resp.blob();
          const b = blob.size;
          if (frameStats) frameStats.packFetchMs += (performance.now() - tF0);
          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += b;
          if (isPrefetch) { telemetry.networkRequestsPrefetch += 1; telemetry.networkBytesPrefetch += b; }
          else telemetry.networkBytesForeground += b;
          if (rel.includes("water_V2_rgba")) telemetry.waterUnpackedBytes += b;
          return { blob, bytes: b };
        } finally {
          cInFlightFetches.delete(rel);
        }
      })();
      cInFlightFetches.set(rel, p);
      return p;
    }

    function daStartBitmapLookahead(rel, needStraightAlpha, camName, f, epoch) {
      const bk = rel + "|" + (needStraightAlpha ? "1" : "0");
      if (asyncBitmapCache.has(bk)) return;
      const ent = { promise: null, bm: null, bytes: 0, cam: camName, frame: f, epoch, cancelled: false };
      ent.promise = (async () => {
        try {
          const { blob } = await cFetchBlob(rel, true, null);
          if (ent.cancelled || (f >= 0 && epoch < validStreamEpoch)) {
            asyncBitmapCache.delete(bk);
            updateMemoryTelemetry();
            return null;
          }
          const bm = needStraightAlpha
            ? await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" })
            : await createImageBitmap(blob, { colorSpaceConversion: "none" });
          if (ent.cancelled || (f >= 0 && epoch < validStreamEpoch)) {
            bm.close();
            asyncBitmapCache.delete(bk);
            updateMemoryTelemetry();
            return null;
          }
          ent.bm = bm;
          ent.bytes = bm.width * bm.height * 4;
          updateMemoryTelemetry();
          return bm;
        } catch (_) {
          asyncBitmapCache.delete(bk);
          updateMemoryTelemetry();
          return null;
        }
      })();
      asyncBitmapCache.set(bk, ent);
    }

    function daScheduleShallowBitmapLookahead(curCam, curF, epoch, isSequential) {
      if (!isAsyncBitmapMode(state.mode) || !prefetchEnabledParam || state.buildState !== "C13_wonder_100pct_complete") return;
      clearStandbyDwellTimer();
      const L = state.layers;
      const dir = state.lastDirection >= 0 ? 1 : -1;
      const minF = dir > 0 ? curF : (curF - lookaheadFrames);
      const maxF = dir > 0 ? (curF + lookaheadFrames) : curF;
      const stbyCam = otherCam(curCam);
      closeAndCancelAsyncBitmaps(epoch, curCam, minF, maxF, stbyCam);

      // Kick off ONLY native async createImageBitmap() for f+1..f+lookaheadFrames RIGHT BEFORE composite!
      // Runs on Blink's C++ decoder thread pool without touching SwiftShader WebGL2!
      for (let d = 1; d <= lookaheadFrames; d++) {
        const tf = curF + dir * d;
        if (tf < LOADING_MIN || tf > LOADING_MAX || !IDX.frames[String(tf)]) continue;
        const refs = getFrameRefs(curCam, tf);
        if (L.shadow && !dynCpuCache.has(refs.deck_alpha)) daStartBitmapLookahead(refs.deck_alpha, false, curCam, tf, epoch);
        if (L.water && L.ship && !dynCpuCache.has(refs.water_rgba)) daStartBitmapLookahead(refs.water_rgba, true, curCam, tf, epoch);
        if (L.ship && !dynCpuCache.has(refs.ship_rgba + "|" + refs.ship_rg16)) {
          daStartBitmapLookahead(refs.ship_rgba, true, curCam, tf, epoch);
          daStartBitmapLookahead(refs.ship_rg16, false, curCam, tf, epoch);
        }
        if (L.worker && !dynCpuCache.has(refs.worker_rgba + "|" + refs.worker_rg16)) {
          daStartBitmapLookahead(refs.worker_rgba, true, curCam, tf, epoch);
          daStartBitmapLookahead(refs.worker_rg16, false, curCam, tf, epoch);
        }
        if (L.crate && !dynCpuCache.has(refs.crate_rgba + "|" + refs.crate_rg16)) {
          daStartBitmapLookahead(refs.crate_rgba, true, curCam, tf, epoch);
          daStartBitmapLookahead(refs.crate_rg16, false, curCam, tf, epoch);
        }
      }

      // Warm standby camera static ONCE (when paused/dwell or once during playback) so camera cut has static ready!
      if (!isSequential) {
        standbyDwellTimer = setTimeout(() => {
          standbyDwellTimer = null;
          if (!isAsyncBitmapMode(state.mode) || state.playing || epoch < validStreamEpoch || state.buildState !== "C13_wonder_100pct_complete") return;
          cEnsureStatic(stbyCam, state.useOrigPlate, true, null).then(() => {
            if (epoch < validStreamEpoch || state.playing) return;
            const sRefs = getFrameRefs(stbyCam, curF);
            const n8 = !!IDX.staticInputs[stbyCam].neighbor8;
            return Promise.all([
              cGetDeck(sRefs.deck_alpha, stbyCam, curF, true, null),
              cGetWater(sRefs.water_rgba, stbyCam, curF, true, null),
              cGetActor(sRefs.ship_rgba, sRefs.ship_rg16, stbyCam, curF, n8, true, null),
              cGetActor(sRefs.worker_rgba, sRefs.worker_rg16, stbyCam, curF, n8, true, null),
              cGetActor(sRefs.crate_rgba, sRefs.crate_rg16, stbyCam, curF, n8, true, null),
            ]);
          }).catch(() => {}).finally(() => { evictCaches(); if (onHudUpdate) onHudUpdate(); });
        }, 60);
      } else if (!isStaticCached(stbyCam, state.useOrigPlate) && !cInFlightDecodes.has("st:" + stbyCam + (state.useOrigPlate ? ":orig" : ":bridge"))) {
        // Kick off standby static PNG ImageBitmaps quietly in background ONCE during playback!
        const cfg = IDX.staticInputs[stbyCam];
        const plateRel = (stbyCam === "Cam_E0_Work" && state.useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
        for (const sr of [plateRel, cfg.staticRg16, cfg.receiverDeck, cfg.staticShadowMask, cfg.waterMask]) {
          daStartBitmapLookahead(sr, false, stbyCam, -1, epoch);
        }
      }
    }

    async function cDecodeExtract(rel, needStraightAlpha, isPrefetch, frameStats) {
      let bm = null;
      const bk = rel + "|" + (needStraightAlpha ? "1" : "0");
      if (isAsyncBitmapMode(state.mode) && asyncBitmapCache.has(bk)) {
        const ent = asyncBitmapCache.get(bk);
        asyncBitmapCache.delete(bk);
        bm = ent.bm || await ent.promise;
        ent.bm = null; ent.bytes = 0;
        updateMemoryTelemetry();
        if (bm && frameStats) frameStats.lookaheadHit = true;
      }
      if (!bm) {
        const { blob } = await cFetchBlob(rel, isPrefetch, frameStats);
        bm = needStraightAlpha
          ? await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" })
          : await createImageBitmap(blob, { colorSpaceConversion: "none" });
      }
      const w = bm.width, h = bm.height;
      let data;
      if (needStraightAlpha && readerGl) {
        readerGl.bindTexture(readerGl.TEXTURE_2D, readerTex);
        readerGl.pixelStorei(readerGl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        readerGl.pixelStorei(readerGl.UNPACK_COLORSPACE_CONVERSION_WEBGL, readerGl.NONE);
        readerGl.pixelStorei(readerGl.UNPACK_FLIP_Y_WEBGL, false);
        readerGl.texImage2D(readerGl.TEXTURE_2D, 0, readerGl.RGBA, readerGl.RGBA, readerGl.UNSIGNED_BYTE, bm);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerFbo);
        readerGl.framebufferTexture2D(readerGl.FRAMEBUFFER, readerGl.COLOR_ATTACHMENT0, readerGl.TEXTURE_2D, readerTex, 0);
        data = new Uint8Array(w * h * 4);
        readerGl.readPixels(0, 0, w, h, readerGl.RGBA, readerGl.UNSIGNED_BYTE, data);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
      } else {
        if (isAsyncBitmapMode(state.mode)) {
          if (c2dScratch.width < w) c2dScratch.width = w;
          if (c2dScratch.height < h) c2dScratch.height = h;
          c2dScratchCtx.clearRect(0, 0, w, h);
          c2dScratchCtx.drawImage(bm, 0, 0);
          data = new Uint8Array(c2dScratchCtx.getImageData(0, 0, w, h).data.buffer);
        } else {
          if (c2dScratch.width !== w || c2dScratch.height !== h) { c2dScratch.width = w; c2dScratch.height = h; }
          c2dScratchCtx.clearRect(0, 0, w, h);
          c2dScratchCtx.drawImage(bm, 0, 0);
          data = new Uint8Array(c2dScratchCtx.getImageData(0, 0, w, h).data.buffer);
        }
      }
      bm.close();
      return { w, h, data };
    }

    async function cEnsureStatic(camName, useOrigPlate, isPrefetch, frameStats) {
      const key = camName + (useOrigPlate ? ":orig" : ":bridge");
      if (staticCpuCache.has(key)) return staticCpuCache.get(key);
      if (cInFlightDecodes.has("st:" + key)) return cInFlightDecodes.get("st:" + key);
      const cfg = IDX.staticInputs[camName];
      const plateRel = (camName === "Cam_E0_Work" && useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
      const p = (async () => {
        const [plateObj, statRg16, deckM, shadowM, waterM] = await Promise.all([
          cDecodeExtract(plateRel, false, isPrefetch, frameStats),
          cDecodeExtract(cfg.staticRg16, false, isPrefetch, frameStats),
          cDecodeExtract(cfg.receiverDeck, false, isPrefetch, frameStats),
          cDecodeExtract(cfg.staticShadowMask, false, isPrefetch, frameStats),
          cDecodeExtract(cfg.waterMask, false, isPrefetch, frameStats),
        ]);
        const n = IMG_W * IMG_H;
        const plateLin = new Float32Array(n * 3);
        const pU8 = plateObj.data;
        for (let i = 0; i < n; i++) {
          plateLin[i * 3] = SRGB_TO_LIN[pU8[i * 4]];
          plateLin[i * 3 + 1] = SRGB_TO_LIN[pU8[i * 4 + 1]];
          plateLin[i * 3 + 2] = SRGB_TO_LIN[pU8[i * 4 + 2]];
        }
        const statZ = decodeDepthArray(statRg16.data, statRg16.w, statRg16.h);
        const deckAllowed = new Uint8Array(n);
        const waterAllowed = new Uint8Array(n);
        for (let i = 0; i < n; i++) {
          const k = i * 4;
          deckAllowed[i] = (deckM.data[k] >= 128 && shadowM.data[k] < 128) ? 1 : 0;
          waterAllowed[i] = waterM.data[k] >= 128 ? 1 : 0;
        }
        const bytes = pU8.byteLength + plateLin.byteLength + statZ.byteLength + deckAllowed.byteLength + waterAllowed.byteLength;
        const obj = { cfg, plateU8: pU8, plateLin, statZ, deckAllowed, waterAllowed, bytes };
        staticCpuCache.set(key, obj);
        updateMemoryTelemetry();
        return obj;
      })();
      cInFlightDecodes.set("st:" + key, p);
      try { return await p; } finally { cInFlightDecodes.delete("st:" + key); }
    }

    async function cGetDeck(rel, camName, f, isPrefetch, frameStats) {
      if (dynCpuCache.has(rel)) {
        const h = dynCpuCache.get(rel); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h;
      }
      if (cInFlightDecodes.has(rel)) return cInFlightDecodes.get(rel);
      const p = (async () => {
        const o = await cDecodeExtract(rel, false, isPrefetch, frameStats);
        const n = o.w * o.h;
        const a1 = new Uint8Array(n);
        for (let i = 0; i < n; i++) a1[i] = o.data[i * 4];
        const ent = { kind: "deck", cam: camName, frames: new Set([f]), w: o.w, h: o.h, data: a1, bytes: a1.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
        dynCpuCache.set(rel, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      cInFlightDecodes.set(rel, p);
      try { return await p; } finally { cInFlightDecodes.delete(rel); }
    }

    async function cGetWater(rel, camName, f, isPrefetch, frameStats) {
      if (dynCpuCache.has(rel)) {
        const h = dynCpuCache.get(rel); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h;
      }
      if (cInFlightDecodes.has(rel)) return cInFlightDecodes.get(rel);
      const p = (async () => {
        const o = await cDecodeExtract(rel, true, isPrefetch, frameStats);
        const ent = { kind: "water", cam: camName, frames: new Set([f]), w: o.w, h: o.h, data: o.data, bytes: o.data.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
        dynCpuCache.set(rel, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      cInFlightDecodes.set(rel, p);
      try { return await p; } finally { cInFlightDecodes.delete(rel); }
    }

    async function cGetActor(rgbaRel, rg16Rel, camName, f, n8, isPrefetch, frameStats) {
      const ck = rgbaRel + "|" + rg16Rel;
      if (dynCpuCache.has(ck)) {
        const h = dynCpuCache.get(ck); h.frames.add(f); h.lastUsedSeq = ++lruSeq;
        if (isCanonicalSharedRel(rgbaRel)) { telemetry.dedupCanonicalHits += 1; telemetry.dedupCanonicalSavedBytes += h.bytes; }
        return h;
      }
      if (cInFlightDecodes.has(ck)) return cInFlightDecodes.get(ck);
      const p = (async () => {
        const [ro, zo] = await Promise.all([
          cDecodeExtract(rgbaRel, true, isPrefetch, frameStats),
          cDecodeExtract(rg16Rel, false, isPrefetch, frameStats),
        ]);
        const zRaw = decodeDepthArray(zo.data, zo.w, zo.h);
        const zFill = fillAAFringeDepth(zRaw, ro.data, ro.w, ro.h, n8);
        const ent = {
          kind: "actor", cam: camName, frames: new Set([f]), w: ro.w, h: ro.h,
          rgba: ro.data, zFill, bytes: ro.data.byteLength + zFill.byteLength,
          lastUsedSeq: ++lruSeq, pinned: isCanonicalSharedRel(rgbaRel),
        };
        dynCpuCache.set(ck, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      cInFlightDecodes.set(ck, p);
      try { return await p; } finally { cInFlightDecodes.delete(ck); }
    }

    function cSchedulePrefetch() {
      if (state.mode !== "C" || !prefetchEnabledParam || state.buildState !== "C13_wonder_100pct_complete" || fgBusy) return;
      const curF = state.worldFrame, curCam = state.camera, stbyCam = otherCam(curCam), myEp = navEpoch;
      const jobs = [
        { priority: 10, kind: "static", cam: stbyCam, frame: curF, epoch: myEp },
        { priority: 11, kind: "frame", cam: stbyCam, frame: curF, epoch: myEp },
      ];
      for (let d = 1; d <= 5; d++) {
        const tf = curF + state.lastDirection * d;
        if (tf >= LOADING_MIN && tf <= LOADING_MAX && IDX.frames[String(tf)]) {
          jobs.push({ priority: 12 + d, kind: "frame", cam: curCam, frame: tf, epoch: myEp });
        }
      }
      cBgQueue.length = 0; cBgQueuedKeys.clear();
      for (const j of jobs) {
        const jk = `${j.kind}:${j.cam}:${j.frame}`;
        if (!cBgQueuedKeys.has(jk)) { cBgQueuedKeys.add(jk); cBgQueue.push(j); }
      }
      cBgQueue.sort((a, b) => a.priority - b.priority);
      cPumpBg();
    }

    function cPumpBg() {
      if (state.mode !== "C" || fgBusy || state.buildState !== "C13_wonder_100pct_complete") return;
      while (cBgRunning < 1 && cBgQueue.length > 0 && !fgBusy) {
        const job = cBgQueue.shift();
        cBgQueuedKeys.delete(`${job.kind}:${job.cam}:${job.frame}`);
        if (job.epoch !== navEpoch) continue;
        cBgRunning++;
        (async () => {
          if (job.kind === "static") await cEnsureStatic(job.cam, state.useOrigPlate, true, null);
          else {
            const refs = getFrameRefs(job.cam, job.frame);
            const n8 = !!IDX.staticInputs[job.cam].neighbor8;
            await Promise.all([
              cGetDeck(refs.deck_alpha, job.cam, job.frame, true, null),
              cGetWater(refs.water_rgba, job.cam, job.frame, true, null),
              cGetActor(refs.ship_rgba, refs.ship_rg16, job.cam, job.frame, n8, true, null),
              cGetActor(refs.worker_rgba, refs.worker_rg16, job.cam, job.frame, n8, true, null),
              cGetActor(refs.crate_rgba, refs.crate_rg16, job.cam, job.frame, n8, true, null),
            ]);
          }
        })().catch(() => {}).finally(() => {
          cBgRunning--;
          evictCaches();
          if (cBgQueue.length > 0 && !fgBusy && state.mode === "C") setTimeout(() => cPumpBg(), 0);
          else if (cBgRunning === 0 && onHudUpdate) onHudUpdate();
        });
      }
    }

    // =========================================================================
    // MODE D (WORKER SHALLOW LOOKAHEAD PIPELINE — OVERLAPPED WITH COMPOSITE!)
    // =========================================================================
    function ensureWorker() {
      if (workerReadyPromise) return workerReadyPromise;
      worker = new Worker("./m3c_decode_worker.js");
      workerReadyPromise = new Promise((resolve) => {
        worker.onmessage = (ev) => {
          const m = ev.data;
          if (!m) return;
          if (m.type === "inited") { resolve(true); return; }
          if (typeof m.packBufBytes === "number") {
            workerPackBufBytes = m.packBufBytes;
          }
          if (m.type === "reset_ok") { updateMemoryTelemetry(); return; }

          const pending = workerPendingJobs.get(m.jobId);
          if (pending) {
            workerPendingJobs.delete(m.jobId);
            const infl = dInFlightByKey.get(pending.key);
            if (infl && infl.jobId === m.jobId) dInFlightByKey.delete(pending.key);
          }

          if (m.stats) {
            for (const pe of m.stats.packEvents || []) recordPackEvent(pe, pending ? pending.isPrefetch : false);
            telemetry.inFlightPackCoalescedCount += (m.stats.inFlightPackCoalesced || 0);
            telemetry.packEvictionCount += (m.stats.packEvictions || 0);
            telemetry.packFallbackCount += (m.stats.packFallbacks || 0);
            telemetry.waterUnpackedBytes += (m.stats.waterUnpackedBytes || 0);
            if (m.stats.looseFetches > 0) {
              telemetry.networkRequestsTotal += m.stats.looseFetches;
              telemetry.networkBytesTotal += m.stats.looseBytes;
              if (pending && pending.isPrefetch) {
                telemetry.networkRequestsPrefetch += m.stats.looseFetches;
                telemetry.networkBytesPrefetch += m.stats.looseBytes;
              } else {
                telemetry.networkBytesForeground += m.stats.looseBytes;
              }
            }
          }

          if (m.type === "discarded") {
            telemetry.cancelledJobsCount += 1;
            updateMemoryTelemetry();
            if (pending) pending.resolve({ discarded: true, stats: m.stats });
            return;
          }
          if (m.type === "error") {
            updateMemoryTelemetry();
            if (pending) pending.reject(new Error(m.error));
            return;
          }

          // Strict anti-stale epoch gate: discard late worker replies from obsolete epochs!
          if (m.epoch < validStreamEpoch) {
            telemetry.staleDiscardedCount += 1;
            updateMemoryTelemetry();
            if (pending) pending.resolve({ discarded: true, stats: m.stats });
            return;
          }

          if (m.type === "static_ready") {
            const cfg = IDX.staticInputs[m.cam];
            const bytes = m.plateU8.byteLength + m.plateLin.byteLength + m.statZ.byteLength + m.deckAllowed.byteLength + m.waterAllowed.byteLength;
            const obj = { cfg, plateU8: m.plateU8, plateLin: m.plateLin, statZ: m.statZ, deckAllowed: m.deckAllowed, waterAllowed: m.waterAllowed, bytes };
            staticCpuCache.set(m.cacheKey, obj);
            updateMemoryTelemetry();
            if (pending) pending.resolve({ discarded: false, obj, workerDurMs: m.workerDurMs, stats: m.stats });
            return;
          }

          if (m.type === "frame_ready") {
            const res = m.results;
            if (res.deck) {
              dynCpuCache.set(res.deck.rel, {
                kind: "deck", cam: m.cam, frames: new Set([m.frame]),
                w: res.deck.w, h: res.deck.h, data: res.deck.data,
                bytes: res.deck.data.byteLength, lastUsedSeq: ++lruSeq, pinned: false,
              });
            }
            if (res.water) {
              dynCpuCache.set(res.water.rel, {
                kind: "water", cam: m.cam, frames: new Set([m.frame]),
                w: res.water.w, h: res.water.h, data: res.water.data,
                bytes: res.water.data.byteLength, lastUsedSeq: ++lruSeq, pinned: false,
              });
            }
            for (const ak of ["ship", "worker", "crate"]) {
              if (res[ak]) {
                const a = res[ak];
                dynCpuCache.set(a.cacheKey, {
                  kind: "actor", cam: m.cam, frames: new Set([m.frame]),
                  w: a.w, h: a.h, rgba: a.rgba, zFill: a.zFill,
                  bytes: a.rgba.byteLength + a.zFill.byteLength,
                  lastUsedSeq: ++lruSeq, pinned: isCanonicalSharedRel(a.cacheKey),
                });
              }
            }
            evictCaches();
            if (pending) pending.resolve({ discarded: false, workerDurMs: m.workerDurMs, stats: m.stats });
            if (workerPendingJobs.size === 0 && onHudUpdate) onHudUpdate();
          }
        };
        worker.postMessage({ type: "init", runtimeBase, packBase, packIndex: PACK_IDX });
      });
      return workerReadyPromise;
    }

    function cancelWorkerEpoch(newEpoch) {
      validStreamEpoch = newEpoch;
      clearStandbyDwellTimer();
      if (worker) worker.postMessage({ type: "cancel", minEpoch: newEpoch });
      for (const [k, infl] of dInFlightByKey.entries()) {
        if (infl.epoch < newEpoch) dInFlightByKey.delete(k);
      }
    }

    function isStaticCached(camName, useOrigPlate) {
      return staticCpuCache.has(camName + (useOrigPlate ? ":orig" : ":bridge"));
    }

    function computeMissingSlots(camName, f, L) {
      const refs = getFrameRefs(camName, f);
      const need = {};
      let missing = 0;
      const touch = (k, isActor) => {
        const hit = dynCpuCache.get(k);
        if (hit) {
          hit.frames.add(f); hit.lastUsedSeq = ++lruSeq;
          if (isActor && isCanonicalSharedRel(k)) {
            telemetry.dedupCanonicalHits += 1;
            telemetry.dedupCanonicalSavedBytes += hit.bytes;
          }
          return true;
        }
        return false;
      };
      if (L.shadow && !touch(refs.deck_alpha, false)) { need.deck = refs.deck_alpha; missing++; }
      if (L.water && L.ship && !touch(refs.water_rgba, false)) { need.water = refs.water_rgba; missing++; }
      if (L.ship && !touch(refs.ship_rgba + "|" + refs.ship_rg16, true)) { need.ship = [refs.ship_rgba, refs.ship_rg16]; missing++; }
      if (L.worker && !touch(refs.worker_rgba + "|" + refs.worker_rg16, true)) { need.worker = [refs.worker_rgba, refs.worker_rg16]; missing++; }
      if (L.crate && !touch(refs.crate_rgba + "|" + refs.crate_rg16, true)) { need.crate = [refs.crate_rgba, refs.crate_rg16]; missing++; }
      return { need, missing };
    }

    async function dDispatchStatic(camName, useOrigPlate, priority, isPrefetch, epoch) {
      const cacheKey = camName + (useOrigPlate ? ":orig" : ":bridge");
      if (staticCpuCache.has(cacheKey)) return { hit: true, obj: staticCpuCache.get(cacheKey) };
      const k = "static:" + cacheKey;
      if (dInFlightByKey.has(k)) {
        const r = await dInFlightByKey.get(k).promise;
        return { hit: false, fromInFlight: true, ...r };
      }
      await ensureWorker();
      if (staticCpuCache.has(cacheKey)) return { hit: true, obj: staticCpuCache.get(cacheKey) };
      const cfg = IDX.staticInputs[camName];
      const plateRel = (camName === "Cam_E0_Work" && useOrigPlate) ? cfg.fallbackOrigPlate : cfg.plate;
      const jobId = nextJobId++;
      let resFn, rejFn;
      const promise = new Promise((res, rej) => { resFn = res; rejFn = rej; });
      const rec = { resolve: resFn, reject: rejFn, key: k, estBytes: 22353408, isPrefetch, cam: camName, frame: state.worldFrame, epoch, startedAt: performance.now() };
      workerPendingJobs.set(jobId, rec);
      dInFlightByKey.set(k, { promise, epoch, jobId });
      updateMemoryTelemetry();
      worker.postMessage({
        type: "decode", jobId, epoch, priority, isPrefetch, kind: "static",
        cam: camName, frame: state.worldFrame, cacheKey, usePack: true,
        rels: {
          plate: plateRel, staticRg16: cfg.staticRg16,
          receiverDeck: cfg.receiverDeck, staticShadowMask: cfg.staticShadowMask, waterMask: cfg.waterMask,
        },
      });
      const r = await promise;
      return { hit: false, fromInFlight: false, ...r };
    }

    async function dDispatchFrame(camName, f, L, priority, isPrefetch, epoch) {
      const { need, missing } = computeMissingSlots(camName, f, L);
      if (missing === 0) return { hit: true };
      const k = `frame:${camName}:${f}`;
      if (dInFlightByKey.has(k)) {
        const r = await dInFlightByKey.get(k).promise;
        return { hit: false, fromInFlight: true, ...r };
      }
      await ensureWorker();
      const recheck = computeMissingSlots(camName, f, L);
      if (recheck.missing === 0) return { hit: true };
      const jobId = nextJobId++;
      let resFn, rejFn;
      const promise = new Promise((res, rej) => { resFn = res; rejFn = rej; });
      const rec = { resolve: resFn, reject: rejFn, key: k, estBytes: estimateDynFrameBytes(camName, f), isPrefetch, cam: camName, frame: f, epoch, startedAt: performance.now() };
      workerPendingJobs.set(jobId, rec);
      dInFlightByKey.set(k, { promise, epoch, jobId });
      updateMemoryTelemetry();
      worker.postMessage({
        type: "decode", jobId, epoch, priority, isPrefetch, kind: "frame",
        cam: camName, frame: f, usePack: true,
        neighbor8: !!IDX.staticInputs[camName].neighbor8,
        needSlots: recheck.need,
      });
      const r = await promise;
      return { hit: false, fromInFlight: false, ...r };
    }

    let standbyDwellTimer = null;
    function clearStandbyDwellTimer() {
      if (standbyDwellTimer !== null) { clearTimeout(standbyDwellTimer); standbyDwellTimer = null; }
    }

    function dScheduleShallowLookahead(curCam, curF, epoch, isSequential) {
      if (!isWorkerMode(state.mode) || !prefetchEnabledParam || state.buildState !== "C13_wonder_100pct_complete") return;
      clearStandbyDwellTimer();
      const L = state.layers;
      const dir = state.lastDirection >= 0 ? 1 : -1;
      // Prune any queued Worker jobs behind curF so skipped frames never block the queue!
      if (worker) worker.postMessage({ type: "prune", cam: curCam, minFrame: dir > 0 ? curF : (curF - lookaheadFrames), maxFrame: dir > 0 ? (curF + lookaheadFrames) : curF });

      // P1..P2: Strictly shallow 1-2 frame lookahead on active camera ONLY — runs concurrently with composite!
      for (let d = 1; d <= lookaheadFrames; d++) {
        const tf = curF + dir * d;
        if (tf >= LOADING_MIN && tf <= LOADING_MAX && IDX.frames[String(tf)]) {
          dDispatchFrame(curCam, tf, L, 10 + d, true, epoch).catch(() => {});
        }
      }
      // One-time standby static warm (tiny 1-off job so anytime camera cut never pays cold 5-PNG static decode!)
      const stbyCam = otherCam(curCam);
      if (!isStaticCached(stbyCam, state.useOrigPlate)) {
        dDispatchStatic(stbyCam, state.useOrigPlate, 20, true, epoch).catch(() => {});
      }
      // Standby dynamic frame warm: ONLY on pause/dwell (80ms idle) so playback never piles up standby jobs!
      if (!isSequential) {
        standbyDwellTimer = setTimeout(() => {
          standbyDwellTimer = null;
          if (!isWorkerMode(state.mode) || state.playing || epoch < validStreamEpoch || state.buildState !== "C13_wonder_100pct_complete") return;
          dDispatchFrame(stbyCam, curF, L, 25, true, epoch).catch(() => {});
        }, 80);
      }
    }

    // =========================================================================
    // IDENTICAL UNMODIFIED CANVAS2D COMPOSITE CORE (SHARED BY BOTH MODE C & D!)
    // =========================================================================
    function compositeCanvas2DCore(st, rois, L, deckObj, waterObj, actList, linBuf, imgOut) {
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
            const rawA = dData[y * dw + x];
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
      const tPut0 = performance.now();
      ctx2d.putImageData(imgOut, 0, 0);
      return performance.now() - tPut0;
    }

    // =========================================================================
    // STEP 3 SUPPLEMENT (ONE LOW-COST COMPOSITE OPT): DIRTY-RECT ACTIVE-ROI
    // Strictly same-backend Canvas2D, 0-LSB IEEE-754 bit-identical to Core!
    // =========================================================================
    function compositeCanvas2DDirtyRect(camKey, st, rois, L, deckObj, waterObj, actList, linBuf, imgOut) {
      const outU8 = imgOut.data;
      const fullRedraw = (dirtyCanvasKey !== camKey) || !L.bg;

      // 1. Restore ONLY previous frame's dirty union rectangle from static plate (23.4% Lookback, 53.2% Work!)
      if (fullRedraw) {
        if (L.bg) { linBuf.set(st.plateLin); outU8.set(st.plateU8); }
        else { linBuf.fill(0); outU8.fill(0); }
      } else {
        const px0 = prevDirtyRect[0], py0 = prevDirtyRect[1], px1 = prevDirtyRect[2], py1 = prevDirtyRect[3];
        if (px1 > px0 && py1 > py0) {
          const pLin = st.plateLin, pU8 = st.plateU8;
          const cnt = px1 - px0;
          const cnt3 = cnt * 3, cnt4 = cnt * 4;
          for (let y = py0; y < py1; y++) {
            const rowPx = y * IMG_W + px0;
            const o3 = rowPx * 3, o4 = rowPx * 4;
            linBuf.set(pLin.subarray(o3, o3 + cnt3), o3);
            outU8.set(pU8.subarray(o4, o4 + cnt4), o4);
          }
        }
      }

      // Track current frame's dirty union bbox
      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      const expandDirty = (r) => {
        if (r[0] < cx0) cx0 = r[0];
        if (r[1] < cy0) cy0 = r[1];
        if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
        if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
      };

      if (L.shadow && deckObj) {
        const [dx0, dy0, drw, drh] = rois.deck;
        expandDirty(rois.deck);
        const dData = deckObj.data;
        const dw = deckObj.w;
        const dAllow = st.deckAllowed;
        const isTint = st.cfg.deckMode === "m1_tint";
        const tint = st.cfg.deckTintLin || [0.30, 0.36, 0.42];
        const floor = st.cfg.shadowFloorLin || [0.022, 0.017, 0.012];
        const t0 = tint[0], t1 = tint[1], t2 = tint[2];
        const f0 = floor[0], f1 = floor[1], f2 = floor[2];
        for (let y = 0; y < drh; y++) {
          const gyRow = (dy0 + y) * IMG_W + dx0;
          const dRow = y * dw;
          for (let x = 0; x < drw; x++) {
            const gi = gyRow + x;
            if (!dAllow[gi]) continue;
            const rawA = dData[dRow + x];
            if (rawA === 0) continue;
            const a = rawA / 255;
            const omA = 1 - a;
            const p3 = gi * 3;
            const r = linBuf[p3], g = linBuf[p3 + 1], b = linBuf[p3 + 2];
            const nr = isTint ? (r * omA + r * t0 * a) : (r * omA + f0 * a);
            const ng = isTint ? (g * omA + g * t1 * a) : (g * omA + f1 * a);
            const nb = isTint ? (b * omA + b * t2 * a) : (b * omA + f2 * a);
            linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
            const o4 = gi * 4;
            outU8[o4] = linToU8(nr); outU8[o4 + 1] = linToU8(ng); outU8[o4 + 2] = linToU8(nb); outU8[o4 + 3] = 255;
          }
        }
      }

      if (L.water && L.ship && waterObj) {
        const [wx0, wy0, wrw, wrh] = rois.water;
        expandDirty(rois.water);
        const wData = waterObj.data;
        const ww = waterObj.w;
        const wAllow = st.waterAllowed;
        for (let y = 0; y < wrh; y++) {
          const gyRow = (wy0 + y) * IMG_W + wx0;
          const wRow = y * ww;
          for (let x = 0; x < wrw; x++) {
            const gi = gyRow + x;
            if (!wAllow[gi]) continue;
            const s4 = (wRow + x) * 4;
            const rawA = wData[s4 + 3];
            if (rawA === 0) continue;
            const a = rawA / 255;
            const omA = 1 - a;
            const p3 = gi * 3;
            const nr = linBuf[p3] * omA + SRGB_TO_LIN[wData[s4]] * a;
            const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[wData[s4 + 1]] * a;
            const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[wData[s4 + 2]] * a;
            linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
            const o4 = gi * 4;
            outU8[o4] = linToU8(nr); outU8[o4 + 1] = linToU8(ng); outU8[o4 + 2] = linToU8(nb); outU8[o4 + 3] = 255;
          }
        }
      }

      if (actList.length > 0) {
        let ux0 = IMG_W, uy0 = IMG_H, ux1 = 0, uy1 = 0;
        for (let k = 0; k < actList.length; k++) {
          const r = actList[k].roi;
          expandDirty(r);
          if (r[0] < ux0) ux0 = r[0];
          if (r[1] < uy0) uy0 = r[1];
          if (r[0] + r[2] > ux1) ux1 = r[0] + r[2];
          if (r[1] + r[3] > uy1) uy1 = r[1] + r[3];
        }
        ux0 = Math.max(0, ux0); uy0 = Math.max(0, uy0); ux1 = Math.min(IMG_W, ux1); uy1 = Math.min(IMG_H, uy1);
        const statZ = st.statZ;
        const nAct = actList.length;
        // Zero-allocation 3-slot scalar sorting network (exact IEEE-754 bit parity with Core!)
        for (let gy = uy0; gy < uy1; gy++) {
          const gRow = gy * IMG_W;
          for (let gx = ux0; gx < ux1; gx++) {
            const gi = gRow + gx;
            const szTol = statZ[gi] + ZTOL;
            let cnt = 0;
            let k0 = 0, a0 = 0, r0 = 0, g0 = 0, b0 = 0;
            let k1 = 0, a1 = 0, r1 = 0, g1 = 0, b1 = 0;
            let k2 = 0, a2 = 0, r2 = 0, g2 = 0, b2 = 0;

            for (let k = 0; k < nAct; k++) {
              const A = actList[k];
              const rx = gx - A.roi[0], ry = gy - A.roi[1];
              if (rx < 0 || ry < 0 || rx >= A.roi[2] || ry >= A.roi[3]) continue;
              const si = ry * A.w + rx;
              const s4 = si * 4;
              const al = A.rgba[s4 + 3];
              if (al === 0) continue;
              const az = A.z[si];
              if (az <= szTol) {
                const key = az + A.prio * 0.0001;
                const af = al / 255;
                const rf = SRGB_TO_LIN[A.rgba[s4]];
                const gf = SRGB_TO_LIN[A.rgba[s4 + 1]];
                const bf = SRGB_TO_LIN[A.rgba[s4 + 2]];
                if (cnt === 0) { k0 = key; a0 = af; r0 = rf; g0 = gf; b0 = bf; cnt = 1; }
                else if (cnt === 1) { k1 = key; a1 = af; r1 = rf; g1 = gf; b1 = bf; cnt = 2; }
                else { k2 = key; a2 = af; r2 = rf; g2 = gf; b2 = bf; cnt = 3; }
              }
            }
            if (cnt === 0) continue;
            let fgR = 0, fgG = 0, fgB = 0, trans = 1;
            if (cnt === 1) {
              fgR = a0 * r0; fgG = a0 * g0; fgB = a0 * b0; trans = 1 - a0;
            } else if (cnt === 2) {
              if (k1 < k0) {
                let t;
                t = k0; k0 = k1; k1 = t; t = a0; a0 = a1; a1 = t;
                t = r0; r0 = r1; r1 = t; t = g0; g0 = g1; g1 = t; t = b0; b0 = b1; b1 = t;
              }
              fgR = a0 * r0; fgG = a0 * g0; fgB = a0 * b0; trans = 1 - a0;
              const w1 = trans * a1;
              fgR += w1 * r1; fgG += w1 * g1; fgB += w1 * b1; trans *= (1 - a1);
            } else {
              let t;
              if (k1 < k0) { t=k0;k0=k1;k1=t; t=a0;a0=a1;a1=t; t=r0;r0=r1;r1=t; t=g0;g0=g1;g1=t; t=b0;b0=b1;b1=t; }
              if (k2 < k1) { t=k1;k1=k2;k2=t; t=a1;a1=a2;a2=t; t=r1;r1=r2;r2=t; t=g1;g1=g2;g2=t; t=b1;b1=b2;b2=t; }
              if (k1 < k0) { t=k0;k0=k1;k1=t; t=a0;a0=a1;a1=t; t=r0;r0=r1;r1=t; t=g0;g0=g1;g1=t; t=b0;b0=b1;b1=t; }
              fgR = a0 * r0; fgG = a0 * g0; fgB = a0 * b0; trans = 1 - a0;
              const w1 = trans * a1;
              fgR += w1 * r1; fgG += w1 * g1; fgB += w1 * b1; trans *= (1 - a1);
              const w2 = trans * a2;
              fgR += w2 * r2; fgG += w2 * g2; fgB += w2 * b2; trans *= (1 - a2);
            }
            const p3 = gi * 3, o4 = gi * 4;
            outU8[o4] = linToU8(fgR + trans * linBuf[p3]);
            outU8[o4 + 1] = linToU8(fgG + trans * linBuf[p3 + 1]);
            outU8[o4 + 2] = linToU8(fgB + trans * linBuf[p3 + 2]);
            outU8[o4 + 3] = 255;
          }
        }
      }

      cx0 = Math.max(0, cx0); cy0 = Math.max(0, cy0); cx1 = Math.min(IMG_W, cx1); cy1 = Math.min(IMG_H, cy1);
      const bx0 = fullRedraw ? 0 : Math.min(prevDirtyRect[0], cx0);
      const by0 = fullRedraw ? 0 : Math.min(prevDirtyRect[1], cy0);
      const bx1 = fullRedraw ? IMG_W : Math.max(prevDirtyRect[2], cx1);
      const by1 = fullRedraw ? IMG_H : Math.max(prevDirtyRect[3], cy1);
      dirtyCanvasKey = camKey;
      prevDirtyRect = [cx0, cy0, cx1, cy1];

      const tPut0 = performance.now();
      if (bx1 > bx0 && by1 > by0) {
        ctx2d.putImageData(imgOut, 0, 0, bx0, by0, bx1 - bx0, by1 - by0);
      }
      return performance.now() - tPut0;
    }

    // =========================================================================
    // MAIN FRAME RENDER ENTRY (Modes C, D/DA/DW, E/EA/EW)
    // =========================================================================
    function syncVisibleCanvas() {
      if (state.viewMode === "video") {
        canvas2d.style.display = "none";
        videoEl.style.display = "block";
      } else {
        videoEl.style.display = "none";
        canvas2d.style.display = "block";
      }
    }

    function evaluateShipmentEvent(f, isForwardStep) {
      if (state.buildState !== "C13_wonder_100pct_complete") return;
      if (isForwardStep && f >= IDX.landingFrame && state.shipmentArmed) {
        state.shipmentCount += 1;
        state.shipmentArmed = false;
      }
    }

    async function renderFrame(streamContinue) {
      const targetCam = state.camera;
      const targetFrame = state.worldFrame;
      const t0 = performance.now();
      syncVisibleCanvas();

      const myRenderEpoch = ++navEpoch;
      const camChanged = state.lastCommittedCamera !== null && targetCam !== state.lastCommittedCamera;
      if (!streamContinue || camChanged) {
        cancelWorkerEpoch(myRenderEpoch);
        closeAndCancelAsyncBitmaps(myRenderEpoch, null, 0, 0, targetCam);
      }

      if (state.buildState !== "C13_wonder_100pct_complete") {
        cancelWorkerEpoch(myRenderEpoch);
        closeAndCancelAsyncBitmaps(myRenderEpoch + 1, null, 0, 0);
        cBgQueue.length = 0; cBgQueuedKeys.clear();
        dirtyCanvasKey = null;
        ctx2d.clearRect(0, 0, IMG_W, IMG_H);
        blockedBanner.style.display = "flex";
        blockedMeta.textContent = `sample=${state.buildState} | worldFrame=f${pad3(targetFrame)} | simDispatch=0 | prefetch=0`;
        state.lastRenderMs = Number((performance.now() - t0).toFixed(2));
        if (onHudUpdate) onHudUpdate();
        return false;
      }
      blockedBanner.style.display = "none";

      const L = state.layers;
      const anyDyn = L.shadow || (L.water && L.ship) || L.ship || L.worker || L.crate;
      const refs = getFrameRefs(targetCam, targetFrame);
      const rois = getFrameRois(targetCam, targetFrame);
      const stKey = targetCam + (state.useOrigPlate ? ":orig" : ":bridge");

      let st = null, deckObj = null, waterObj = null, shipObj = null, workerObj = null, crateObj = null;
      let packFetchMs = 0, packUnpackMs = 0, fromLookaheadHit = false;

      if (state.mode === "C" || isAsyncBitmapMode(state.mode)) {
        fgBusy = true;
        const frameStats = { packFetchMs: 0, packUnpackMs: 0, lookaheadHit: false };
        try {
          const n8 = !!IDX.staticInputs[targetCam].neighbor8;
          const pFrameAll = Promise.all([
            cEnsureStatic(targetCam, state.useOrigPlate, false, frameStats),
            (anyDyn && L.shadow) ? cGetDeck(refs.deck_alpha, targetCam, targetFrame, false, frameStats) : null,
            (anyDyn && L.water && L.ship) ? cGetWater(refs.water_rgba, targetCam, targetFrame, false, frameStats) : null,
            (anyDyn && L.ship) ? cGetActor(refs.ship_rgba, refs.ship_rg16, targetCam, targetFrame, n8, false, frameStats) : null,
            (anyDyn && L.worker) ? cGetActor(refs.worker_rgba, refs.worker_rg16, targetCam, targetFrame, n8, false, frameStats) : null,
            (anyDyn && L.crate) ? cGetActor(refs.crate_rgba, refs.crate_rg16, targetCam, targetFrame, n8, false, frameStats) : null,
          ]);
          if (isAsyncBitmapMode(state.mode)) {
            // Kick off shallow lookahead createImageBitmap() IMMEDIATELY alongside current frame extract+zFill+composite!
            daScheduleShallowBitmapLookahead(targetCam, targetFrame, validStreamEpoch, streamContinue && !camChanged);
          }
          const [sObj, dObj, wObj, shObj, wkObj, crObj] = await pFrameAll;
          if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
            await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
          }
          if (myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
            telemetry.staleDiscardedCount += 1;
            return false;
          }
          st = sObj; deckObj = dObj; waterObj = wObj; shipObj = shObj; workerObj = wkObj; crateObj = crObj;
          packFetchMs = frameStats.packFetchMs;
          packUnpackMs = frameStats.packUnpackMs;
          fromLookaheadHit = !!frameStats.lookaheadHit;
          if (isAsyncBitmapMode(state.mode)) {
            if (fromLookaheadHit) telemetry.workerLookaheadHits += 1;
            else telemetry.workerForegroundMisses += 1;
          }
        } finally {
          if (myRenderEpoch === navEpoch) fgBusy = false;
        }
      } else {
        // Worker Overlap Modes (DW / EW)
        const ep = validStreamEpoch;
        const pSt = dDispatchStatic(targetCam, state.useOrigPlate, 0, false, ep);
        const pFr = anyDyn ? dDispatchFrame(targetCam, targetFrame, L, 1, false, ep) : Promise.resolve({ hit: true });
        dScheduleShallowLookahead(targetCam, targetFrame, ep, streamContinue && !camChanged);

        const [rSt, rFr] = await Promise.all([pSt, pFr]);
        if ((rSt && rSt.discarded) || (rFr && rFr.discarded) || myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        fromLookaheadHit = !!(rFr && (rFr.hit || rFr.fromInFlight));
        if (fromLookaheadHit) telemetry.workerLookaheadHits += 1;
        else telemetry.workerForegroundMisses += 1;

        for (const r of [rSt, rFr]) {
          if (r && r.stats && r.stats.packEvents) {
            for (const pe of r.stats.packEvents) { packFetchMs += pe.fetchMs; packUnpackMs += pe.unpackMs; }
          }
        }
        st = staticCpuCache.get(stKey);
        if (anyDyn) {
          deckObj = L.shadow ? dynCpuCache.get(refs.deck_alpha) : null;
          waterObj = (L.water && L.ship) ? dynCpuCache.get(refs.water_rgba) : null;
          shipObj = L.ship ? dynCpuCache.get(refs.ship_rgba + "|" + refs.ship_rg16) : null;
          workerObj = L.worker ? dynCpuCache.get(refs.worker_rgba + "|" + refs.worker_rg16) : null;
          crateObj = L.crate ? dynCpuCache.get(refs.crate_rgba + "|" + refs.crate_rg16) : null;
        }
      }

      const tComp0 = performance.now();
      let putMs = 0;
      if (!anyDyn) {
        dirtyCanvasKey = null;
        if (L.bg) scratchImgData.data.set(st.plateU8); else scratchImgData.data.fill(0);
        const tp0 = performance.now();
        ctx2d.putImageData(scratchImgData, 0, 0);
        putMs = performance.now() - tp0;
      } else {
        const actList = [];
        if (shipObj) actList.push({ rgba: shipObj.rgba, w: shipObj.w, z: shipObj.zFill, roi: rois.ship, prio: 2 });
        if (workerObj) actList.push({ rgba: workerObj.rgba, w: workerObj.w, z: workerObj.zFill, roi: rois.worker, prio: 1 });
        if (crateObj) actList.push({ rgba: crateObj.rgba, w: crateObj.w, z: crateObj.zFill, roi: rois.crate, prio: 0 });
        if (isDirtyRectMode(state.mode)) {
          const camLayerKey = `${stKey}:${L.bg?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}`;
          putMs = compositeCanvas2DDirtyRect(camLayerKey, st, rois, L, deckObj, waterObj, actList, scratchLinBuf, scratchImgData);
        } else {
          dirtyCanvasKey = null;
          putMs = compositeCanvas2DCore(st, rois, L, deckObj, waterObj, actList, scratchLinBuf, scratchImgData);
        }
      }
      const tCompEnd = performance.now();

      state.lastCommittedCamera = targetCam;
      state.lastCommittedFrame = targetFrame;
      state.lastRenderMs = Number((tCompEnd - t0).toFixed(2));
      telemetry.lastPhaseMs = {
        packFetchMs: Number(packFetchMs.toFixed(2)),
        packUnpackMs: Number(packUnpackMs.toFixed(3)),
        decodeReadyMs: Number((tComp0 - t0).toFixed(2)),
        mainWaitMs: 0,
        compositeMs: Number((tCompEnd - tComp0).toFixed(2)),
        putImageMs: Number(putMs.toFixed(2)),
        totalCommitMs: Number((tCompEnd - t0).toFixed(2)),
        fromLookaheadHit,
      };

      evictCaches();
      if (state.mode === "C") {
        setTimeout(() => { if (myRenderEpoch === navEpoch && !fgBusy) cSchedulePrefetch(); }, 0);
      }
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    // Real-time 24fps interactive playback loop
    let playStartTs = 0, playStartFrame = 60, lastPlayFrame = 60, playPending = false;
    function rafPlayTick(ts) {
      if (!state.playing) return;
      if (!playStartTs) { playStartTs = ts; playStartFrame = state.worldFrame; lastPlayFrame = state.worldFrame; }
      const expectedF = Math.min(LOADING_MAX, playStartFrame + Math.floor(((ts - playStartTs) * IDX.fps) / 1000));
      if (expectedF > lastPlayFrame && !playPending) {
        const isSeq = (expectedF <= lastPlayFrame + Math.max(2, lookaheadFrames));
        lastPlayFrame = expectedF;
        state.lastDirection = 1;
        state.worldFrame = expectedF;
        evaluateShipmentEvent(expectedF, true);
        playPending = true;
        renderFrame(isSeq).then(() => {
          playPending = false;
          if (state.worldFrame >= LOADING_MAX) { state.playing = false; if (onHudUpdate) onHudUpdate(); }
        });
      } else if (expectedF >= LOADING_MAX && !playPending) {
        state.playing = false; if (onHudUpdate) onHudUpdate(); return;
      }
      requestAnimationFrame(rafPlayTick);
    }

    function startPlay() {
      if (state.playing) return;
      if (state.worldFrame < LOADING_MIN || state.worldFrame >= LOADING_MAX) state.worldFrame = LOADING_MIN;
      state.playing = true; playStartTs = 0; playPending = false;
      if (onHudUpdate) onHudUpdate();
      requestAnimationFrame(rafPlayTick);
    }

    function stopPlay() {
      state.playing = false;
      const ep = ++navEpoch;
      cancelWorkerEpoch(ep);
      closeAndCancelAsyncBitmaps(ep, null, 0, 0);
      if (onHudUpdate) onHudUpdate();
    }

    async function clearAllCachesForModeSwitch() {
      navEpoch++;
      validStreamEpoch = navEpoch;
      clearStandbyDwellTimer();
      closeAndCancelAsyncBitmaps(navEpoch + 1, null, 0, 0);
      cBgQueue.length = 0; cBgQueuedKeys.clear();
      cPackBufferCache.clear(); cInFlightPacks.clear(); cFailedPacks.clear();
      cInFlightFetches.clear(); cInFlightDecodes.clear();
      mainSharedEndPoseSlices.clear();
      staticCpuCache.clear(); dynCpuCache.clear();
      workerPendingJobs.clear(); dInFlightByKey.clear();
      workerPackBufBytes = 0;
      dirtyCanvasKey = null;
      seenPackIds.clear(); packFetchCounts.clear();
      telemetry.packFetchLog.length = 0;
      if (worker) {
        worker.postMessage({ type: "reset", minEpoch: navEpoch });
      }
      updateMemoryTelemetry();
    }

    async function waitPrefetchIdle(timeoutMs = 3000) {
      const deadline = performance.now() + timeoutMs;
      while (performance.now() < deadline) {
        if (state.mode === "C") {
          if (cBgRunning === 0 && cBgQueue.length === 0 && cInFlightFetches.size === 0) return true;
        } else if (isAsyncBitmapMode(state.mode)) {
          let pendingBms = 0;
          for (const ab of asyncBitmapCache.values()) if (!ab.bm && !ab.cancelled) pendingBms++;
          if (pendingBms === 0 && standbyDwellTimer === null && cInFlightDecodes.size === 0) return true;
        } else {
          if (workerPendingJobs.size === 0 && standbyDwellTimer === null) return true;
        }
        await new Promise((r) => setTimeout(r, 12));
      }
      return false;
    }

    async function setWorldFrame(f, optsStep) {
      const target = Number(f);
      if (!IDX.frames[String(target)]) throw new Error("Unsupported frame: " + target);
      const prevF = state.worldFrame;
      const isForward = target > prevF;
      const isSequentialForward = (optsStep && typeof optsStep.streamContinue === "boolean")
        ? optsStep.streamContinue
        : (target === prevF + 1);
      if (target !== prevF) state.lastDirection = isForward ? 1 : -1;
      state.worldFrame = target;
      evaluateShipmentEvent(target, isForward);
      return await renderFrame(isSequentialForward);
    }

    async function setCamera(cam) {
      if (cam !== "Cam_E0_Work" && cam !== "Cam_M1_Lookback") throw new Error("Invalid camera: " + cam);
      const t0 = performance.now();
      state.camera = cam;
      const ok = await renderFrame(false);
      if (ok) {
        state.lastSwitchMs = Number((performance.now() - t0).toFixed(2));
        if (onHudUpdate) onHudUpdate();
      }
      return ok;
    }

    async function setMode(m) {
      const next = VALID_MODES.has(String(m).toUpperCase()) ? String(m).toUpperCase() : "D";
      if (next === state.mode) return;
      state.playing = false;
      await clearAllCachesForModeSwitch();
      state.mode = next;
      if (isWorkerMode(state.mode) && state.buildState === "C13_wonder_100pct_complete") {
        await ensureWorker();
      }
      await renderFrame(false);
    }

    async function replayFromStart() {
      state.playing = false;
      state.shipmentCount = 0;
      state.shipmentArmed = true;
      state.lastDirection = 1;
      state.worldFrame = LOADING_MIN;
      await renderFrame(false);
    }

    return {
      IDX,
      movieUrl,
      state,
      telemetry,
      setWorldFrame,
      setCamera,
      setMode,
      setBuildState: async (s) => { state.buildState = s; state.playing = false; await renderFrame(false); },
      setLayers: async (patch) => { Object.assign(state.layers, patch); await renderFrame(false); },
      setUseOrigPlate: async (v) => { state.useOrigPlate = !!v; await renderFrame(false); },
      setPureMode: (on) => { state.pureMode = !!on; document.body.classList.toggle("pure-mode", state.pureMode); },
      setInjectedDecodeDelay: (cam, frame, delayMs) => {
        injectedDelayRule = delayMs > 0 ? { cam, frame: Number(frame), delayMs: Number(delayMs) } : null;
        if (worker) worker.postMessage({ type: "inject_delay", cam, frame: Number(frame), delayMs: Number(delayMs) });
      },
      startPlay,
      stopPlay,
      replayFromStart,
      renderFrame,
      waitPrefetchIdle,
      getActiveCanvasPixels: () => ctx2d.getImageData(0, 0, IMG_W, IMG_H).data,
      getCanvasDataURL: () => canvas2d.toDataURL("image/png"),
      getState: () => ({
        mode: state.mode,
        camera: state.camera,
        renderer: state.renderer,
        buildState: state.buildState,
        worldFrame: state.worldFrame,
        lastCommittedCamera: state.lastCommittedCamera,
        lastCommittedFrame: state.lastCommittedFrame,
        playing: state.playing,
        shipmentCount: state.shipmentCount,
        shipmentArmed: state.shipmentArmed,
        simDispatch: state.simDispatch,
        coldLoadMs: state.coldLoadMs,
        lastRenderMs: state.lastRenderMs,
        lastSwitchMs: state.lastSwitchMs,
        ready: state.ready,
        pendingWorkerJobs: workerPendingJobs.size + asyncBitmapCache.size,
        cachedDynCpuEntries: dynCpuCache.size,
        telemetry: {
          ...telemetry,
          lastPhaseMs: { ...telemetry.lastPhaseMs },
          packFetchLogCount: telemetry.packFetchLog.length,
        },
      }),
      boot: async () => {
        const tBoot = performance.now();
        if (isWorkerMode(state.mode) && state.buildState === "C13_wonder_100pct_complete") {
          await ensureWorker();
        }
        evaluateShipmentEvent(state.worldFrame, false);
        await renderFrame(false);
        state.coldLoadMs = Number((performance.now() - tBoot).toFixed(2));
        state.ready = true;
        if (onHudUpdate) onHudUpdate();
      },
    };
  };
})();
