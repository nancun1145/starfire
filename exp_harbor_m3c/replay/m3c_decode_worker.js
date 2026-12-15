/*
 * Starfire M3c — Off-Main-Thread Lossless Decode Worker (Mode D / D+)
 * Responsibilities:
 *   1. Fetch & unpack M3PK v1 lossless packs (with in-flight request coalescing,
 *      bounded MAX_PACK_BUFFERS = 3, shared end-pose slice retention to eliminate
 *      duplicate static_shared re-fetches, and automatic 404 loose-PNG fallback).
 *   2. Decode PNGs via createImageBitmap() + OffscreenCanvas (2D for opaque/RG16/mask,
 *      WebGL2 UNPACK_PREMULTIPLY_ALPHA_WEBGL=false for straight-alpha color layers).
 *   3. Precompute RG16 depth array & AA fringe depth fill (zFill) off main thread.
 *   4. Return decoded TypedArray buffers via zero-copy Transferables, tagged with
 *      { jobId, epoch, cam, frame, kind } so stale/cancelled jobs never pollute main thread.
 */
"use strict";

const DEPTH_STEP_M = 0.003;
const DEPTH_INF = 1e6;
const MAX_PACK_BUFFERS = 3;

let runtimeBase = "";
let packBase = "";
let PACK_IDX = null;
let minEpoch = 0;
let lruSeq = 0;

// Bounded 3-pack buffer cache (same cap as M3b Mode C — no cache inflation!)
const packBufferCache = new Map();       // packId -> { payload, entries, totalBytes, lastUsedSeq }
const inFlightPacks = new Map();         // packId -> Promise
const failedPacks = new Set();           // packIds that failed -> auto fallback to loose PNGs
const packFetchHistory = new Map();      // packId -> count
// Retain tiny compressed PNG slices of shared stationary end-poses (~350 KB total)
// extracted once from *_static_shared.m3pack so evicting the 2 MiB static pack NEVER forces re-fetching it!
const sharedEndPoseSlices = new Map();   // rel -> Uint8Array

const inFlightLoose = new Map();         // rel -> Promise<{blob, bytes}>
let injectedDelayRule = null;            // { cam, frame, delayMs }

// Reusable OffscreenCanvases initialized once on worker thread
let off2d = null;
let ctx2d = null;
let offGl = null;
let rGl = null;
let rTex = null;
let rFbo = null;

function ensureOffscreen2D(w, h) {
  if (!off2d) {
    off2d = new OffscreenCanvas(w, h);
    ctx2d = off2d.getContext("2d", { willReadFrequently: true });
  } else if (off2d.width !== w || off2d.height !== h) {
    off2d.width = w;
    off2d.height = h;
  }
  return ctx2d;
}

function ensureOffscreenGl() {
  if (rGl) return true;
  try {
    offGl = new OffscreenCanvas(2, 2);
    rGl = offGl.getContext("webgl2", { premultipliedAlpha: false, preserveDrawingBuffer: false });
    if (!rGl) return false;
    rTex = rGl.createTexture();
    rFbo = rGl.createFramebuffer();
    return true;
  } catch (_) {
    rGl = null;
    return false;
  }
}

function getPackBufBytes() {
  let s = 0;
  for (const v of packBufferCache.values()) s += v.totalBytes;
  for (const u of sharedEndPoseSlices.values()) s += u.byteLength;
  return s;
}

function evictOldPacks(keepPackId) {
  let evicted = 0;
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
    evicted += 1;
  }
  return evicted;
}

async function loadM3Pack(packId, stats) {
  if (packBufferCache.has(packId)) {
    const hit = packBufferCache.get(packId);
    hit.lastUsedSeq = ++lruSeq;
    return hit;
  }
  if (inFlightPacks.has(packId)) {
    stats.inFlightPackCoalesced += 1;
    return inFlightPacks.get(packId);
  }
  const pMeta = PACK_IDX && PACK_IDX.packs[packId];
  if (!pMeta) throw new Error("Unknown pack: " + packId);

  const p = (async () => {
    const url = packBase + pMeta.file;
    const tF0 = performance.now();
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`HTTP ${resp.status} for pack ${packId}`);
    const buf = await resp.arrayBuffer();
    const tF1 = performance.now();

    const u8 = new Uint8Array(buf);
    if (u8.byteLength < 8 || u8[0] !== 77 || u8[1] !== 51 || u8[2] !== 80 || u8[3] !== 75) {
      throw new Error("Invalid M3PK magic in " + packId);
    }
    const dv = new DataView(buf);
    const hdrLen = dv.getUint32(4, true);
    if (8 + hdrLen > u8.byteLength) throw new Error("Truncated M3PK header in " + packId);
    const hdr = JSON.parse(new TextDecoder("utf-8").decode(u8.subarray(8, 8 + hdrLen)));
    const payload = u8.subarray(8 + hdrLen);
    const entries = new Map();
    for (const e of hdr.entries) entries.set(e.rel, { offset: e.offset, bytes: e.bytes });
    const tU1 = performance.now();

    // If this is a static_shared pack, copy out the tiny compressed PNG slices of
    // stationary dynamic end-poses (ship f092, crate f136) so evicting the 2 MiB static pack
    // never forces a duplicate HTTP fetch later in the clip!
    if (packId.endsWith("_static_shared")) {
      for (const [rel, em] of entries.entries()) {
        if (rel.includes("/ship_") || rel.includes("/crate_")) {
          if (!sharedEndPoseSlices.has(rel)) {
            sharedEndPoseSlices.set(rel, payload.slice(em.offset, em.offset + em.bytes));
          }
        }
      }
    }

    const prevCnt = packFetchHistory.get(packId) || 0;
    packFetchHistory.set(packId, prevCnt + 1);
    stats.packEvents.push({
      packId,
      bytes: u8.byteLength,
      fetchMs: Number((tF1 - tF0).toFixed(2)),
      unpackMs: Number((tU1 - tF1).toFixed(3)),
      isDuplicate: prevCnt > 0,
    });

    const entry = { payload, entries, totalBytes: u8.byteLength, lastUsedSeq: ++lruSeq };
    packBufferCache.set(packId, entry);
    stats.packEvictions += evictOldPacks(packId);
    return entry;
  })();

  inFlightPacks.set(packId, p);
  try { return await p; } finally { inFlightPacks.delete(packId); }
}

async function getPngBlob(rel, usePack, stats) {
  if (usePack && sharedEndPoseSlices.has(rel)) {
    const sl = sharedEndPoseSlices.get(rel);
    if (rel.includes("water_V2_rgba")) stats.waterUnpackedBytes += sl.byteLength;
    return { blob: new Blob([sl], { type: "image/png" }), bytes: sl.byteLength };
  }
  if (usePack && PACK_IDX && PACK_IDX.rel_to_pack[rel]) {
    const packId = PACK_IDX.rel_to_pack[rel];
    if (!failedPacks.has(packId)) {
      try {
        const pk = await loadM3Pack(packId, stats);
        const em = pk.entries.get(rel);
        if (!em) throw new Error("Missing entry in pack: " + rel);
        const sl = pk.payload.subarray(em.offset, em.offset + em.bytes);
        if (rel.includes("water_V2_rgba")) stats.waterUnpackedBytes += em.bytes;
        return { blob: new Blob([sl], { type: "image/png" }), bytes: em.bytes };
      } catch (_) {
        if (!failedPacks.has(packId)) {
          failedPacks.add(packId);
          stats.packFallbacks += 1;
        }
      }
    }
  }
  // Loose PNG fallback (coalesced in-flight)
  if (inFlightLoose.has(rel)) return inFlightLoose.get(rel);
  const p = (async () => {
    try {
      const tF0 = performance.now();
      const resp = await fetch(runtimeBase + rel);
      if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${rel}`);
      const blob = await resp.blob();
      const b = blob.size;
      stats.looseFetches += 1;
      stats.looseBytes += b;
      stats.looseFetchMs += (performance.now() - tF0);
      if (rel.includes("water_V2_rgba")) stats.waterUnpackedBytes += b;
      return { blob, bytes: b };
    } finally {
      inFlightLoose.delete(rel);
    }
  })();
  inFlightLoose.set(rel, p);
  return p;
}

async function decodeAndExtract(rel, needStraightAlpha, usePack, stats) {
  const { blob } = await getPngBlob(rel, usePack, stats);
  const tD0 = performance.now();
  const bm = needStraightAlpha
    ? await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" })
    : await createImageBitmap(blob, { colorSpaceConversion: "none" });
  const w = bm.width, h = bm.height;
  stats.bitmapMs += (performance.now() - tD0);

  const tE0 = performance.now();
  let data;
  if (needStraightAlpha && ensureOffscreenGl()) {
    rGl.bindTexture(rGl.TEXTURE_2D, rTex);
    rGl.pixelStorei(rGl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    rGl.pixelStorei(rGl.UNPACK_COLORSPACE_CONVERSION_WEBGL, rGl.NONE);
    rGl.pixelStorei(rGl.UNPACK_FLIP_Y_WEBGL, false);
    rGl.texImage2D(rGl.TEXTURE_2D, 0, rGl.RGBA, rGl.RGBA, rGl.UNSIGNED_BYTE, bm);
    rGl.bindFramebuffer(rGl.FRAMEBUFFER, rFbo);
    rGl.framebufferTexture2D(rGl.FRAMEBUFFER, rGl.COLOR_ATTACHMENT0, rGl.TEXTURE_2D, rTex, 0);
    data = new Uint8Array(w * h * 4);
    rGl.readPixels(0, 0, w, h, rGl.RGBA, rGl.UNSIGNED_BYTE, data);
    rGl.bindFramebuffer(rGl.FRAMEBUFFER, null);
    stats.readPixelsMs += (performance.now() - tE0);
  } else {
    const c = ensureOffscreen2D(w, h);
    c.clearRect(0, 0, w, h);
    c.drawImage(bm, 0, 0);
    data = new Uint8Array(c.getImageData(0, 0, w, h).data.buffer);
    stats.extract2dMs += (performance.now() - tE0);
  }
  bm.close();
  return { w, h, data };
}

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

// sRGB -> Linear LUT (exact match to main thread)
const SRGB_TO_LIN = new Float32Array(256);
for (let i = 0; i < 256; i++) {
  const s = i / 255;
  SRGB_TO_LIN[i] = s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

// Priority job queue (shallow!)
const jobQueue = [];
let processing = false;

function enqueueJob(job) {
  jobQueue.push(job);
  jobQueue.sort((a, b) => a.priority - b.priority);
  if (!processing) processNext();
}

async function processNext() {
  if (processing) return;
  processing = true;
  try {
    while (jobQueue.length > 0) {
      const job = jobQueue.shift();
      if (job.epoch < minEpoch) {
        self.postMessage({ type: "discarded", jobId: job.jobId, epoch: job.epoch, cam: job.cam, frame: job.frame });
        continue;
      }
      await runJob(job);
    }
  } finally {
    processing = false;
  }
}

async function runJob(job) {
  const tJob0 = performance.now();
  const stats = {
    packEvents: [],
    inFlightPackCoalesced: 0,
    packEvictions: 0,
    packFallbacks: 0,
    looseFetches: 0,
    looseBytes: 0,
    looseFetchMs: 0,
    waterUnpackedBytes: 0,
    bitmapMs: 0,
    readPixelsMs: 0,
    extract2dMs: 0,
    zFillMs: 0,
  };
  try {
    if (injectedDelayRule && injectedDelayRule.cam === job.cam && injectedDelayRule.frame === job.frame && injectedDelayRule.delayMs > 0) {
      await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
    }
    if (job.epoch < minEpoch) {
      self.postMessage({ type: "discarded", jobId: job.jobId, epoch: job.epoch, cam: job.cam, frame: job.frame });
      return;
    }

    const usePack = !!job.usePack;
    if (job.kind === "static") {
      const r = job.rels;
      const [plateObj, statRg16, deckM, shadowM, waterM] = await Promise.all([
        decodeAndExtract(r.plate, false, usePack, stats),
        decodeAndExtract(r.staticRg16, false, usePack, stats),
        decodeAndExtract(r.receiverDeck, false, usePack, stats),
        decodeAndExtract(r.staticShadowMask, false, usePack, stats),
        decodeAndExtract(r.waterMask, false, usePack, stats),
      ]);
      if (job.epoch < minEpoch) {
        self.postMessage({ type: "discarded", jobId: job.jobId, epoch: job.epoch, cam: job.cam, frame: job.frame });
        return;
      }
      const n = plateObj.w * plateObj.h;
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
      const transfers = [pU8.buffer, plateLin.buffer, statZ.buffer, deckAllowed.buffer, waterAllowed.buffer];
      self.postMessage({
        type: "static_ready",
        jobId: job.jobId,
        epoch: job.epoch,
        cam: job.cam,
        cacheKey: job.cacheKey,
        isPrefetch: job.isPrefetch,
        plateU8: pU8,
        plateLin,
        statZ,
        deckAllowed,
        waterAllowed,
        workerDurMs: Number((performance.now() - tJob0).toFixed(2)),
        packBufBytes: getPackBufBytes(),
        stats,
      }, transfers);
      return;
    }

    // Dynamic frame job — only decode slots NOT already cached on main thread!
    const need = job.needSlots; // { deck?:rel, water?:rel, ship?:[rgbaRel, rg16Rel], worker?:..., crate?:... }
    const n8 = !!job.neighbor8;
    const tasks = [];
    const results = {};
    const transfers = [];

    if (need.deck) {
      tasks.push(decodeAndExtract(need.deck, false, usePack, stats).then((o) => {
        const n = o.w * o.h;
        const a1 = new Uint8Array(n);
        for (let i = 0; i < n; i++) a1[i] = o.data[i * 4];
        results.deck = { rel: need.deck, w: o.w, h: o.h, data: a1 };
        transfers.push(a1.buffer);
      }));
    }
    if (need.water) {
      tasks.push(decodeAndExtract(need.water, true, usePack, stats).then((o) => {
        results.water = { rel: need.water, w: o.w, h: o.h, data: o.data };
        transfers.push(o.data.buffer);
      }));
    }
    for (const actorKey of ["ship", "worker", "crate"]) {
      if (need[actorKey]) {
        const [rgbaRel, rg16Rel] = need[actorKey];
        tasks.push(Promise.all([
          decodeAndExtract(rgbaRel, true, usePack, stats),
          decodeAndExtract(rg16Rel, false, usePack, stats),
        ]).then(([rgbaObj, rg16Obj]) => {
          const tZ0 = performance.now();
          const zRaw = decodeDepthArray(rg16Obj.data, rg16Obj.w, rg16Obj.h);
          const zFill = fillAAFringeDepth(zRaw, rgbaObj.data, rgbaObj.w, rgbaObj.h, n8);
          stats.zFillMs += (performance.now() - tZ0);
          results[actorKey] = {
            cacheKey: rgbaRel + "|" + rg16Rel,
            w: rgbaObj.w,
            h: rgbaObj.h,
            rgba: rgbaObj.data,
            zFill,
          };
          transfers.push(rgbaObj.data.buffer, zFill.buffer);
        }));
      }
    }

    await Promise.all(tasks);
    if (job.epoch < minEpoch) {
      self.postMessage({ type: "discarded", jobId: job.jobId, epoch: job.epoch, cam: job.cam, frame: job.frame });
      return;
    }

    self.postMessage({
      type: "frame_ready",
      jobId: job.jobId,
      epoch: job.epoch,
      cam: job.cam,
      frame: job.frame,
      isPrefetch: job.isPrefetch,
      results,
      workerDurMs: Number((performance.now() - tJob0).toFixed(2)),
      packBufBytes: getPackBufBytes(),
      stats,
    }, transfers);
  } catch (err) {
    self.postMessage({
      type: "error",
      jobId: job.jobId,
      epoch: job.epoch,
      cam: job.cam,
      frame: job.frame,
      error: String(err),
      packBufBytes: getPackBufBytes(),
      stats,
    });
  }
}

self.onmessage = (ev) => {
  const m = ev.data;
  if (!m || !m.type) return;
  if (m.type === "init") {
    runtimeBase = m.runtimeBase;
    packBase = m.packBase;
    PACK_IDX = m.packIndex;
    ensureOffscreenGl();
    self.postMessage({ type: "inited", glReady: !!rGl });
    return;
  }
  if (m.type === "reset") {
    minEpoch = m.minEpoch || (minEpoch + 1);
    jobQueue.length = 0;
    packBufferCache.clear();
    inFlightPacks.clear();
    failedPacks.clear();
    packFetchHistory.clear();
    sharedEndPoseSlices.clear();
    inFlightLoose.clear();
    self.postMessage({ type: "reset_ok", packBufBytes: 0 });
    return;
  }
  if (m.type === "cancel") {
    if (typeof m.minEpoch === "number" && m.minEpoch > minEpoch) minEpoch = m.minEpoch;
    // Drop queued jobs older than minEpoch immediately
    for (let i = jobQueue.length - 1; i >= 0; i--) {
      if (jobQueue[i].epoch < minEpoch) {
        const drop = jobQueue.splice(i, 1)[0];
        self.postMessage({ type: "discarded", jobId: drop.jobId, epoch: drop.epoch, cam: drop.cam, frame: drop.frame });
      }
    }
    return;
  }
  if (m.type === "prune") {
    for (let i = jobQueue.length - 1; i >= 0; i--) {
      const j = jobQueue[i];
      if (j.kind === "frame" && j.cam === m.cam && (j.frame < m.minFrame || j.frame > m.maxFrame)) {
        const drop = jobQueue.splice(i, 1)[0];
        self.postMessage({ type: "discarded", jobId: drop.jobId, epoch: drop.epoch, cam: drop.cam, frame: drop.frame });
      }
    }
    return;
  }
  if (m.type === "inject_delay") {
    injectedDelayRule = m.delayMs > 0 ? { cam: m.cam, frame: Number(m.frame), delayMs: Number(m.delayMs) } : null;
    return;
  }
  if (m.type === "decode") {
    enqueueJob(m);
  }
};
