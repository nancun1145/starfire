#!/usr/bin/env python3
"""
Starfire WB2 Flagship — Comprehensive Automated QA Gate & 6-Board Auditor
=========================================================================

Reusable, data-driven, era-agnostic automated verification gate for the WB2
WebGL2 Cinema Engine (`wb2_cinema_engine.js`), M4 Spatial Soundscape Engine
(`soundscape_engine.js`), and compiled `wb2_manifest.json` asset packs.

Runs strictly in-process with the active Python interpreter (requires
`playwright`, `PIL`, `numpy`, `scipy`, `cv2`). Launches Headless Chromium with
ANGLE SwiftShader WebGL2 flags against an ephemeral `127.0.0.1:0` HTTP server.

CLI:
    python3 tools/wb2_pipeline/wb2_qa_gate.py \
        --page poc_wb2_bronze_flagship.html \
        --manifest assets/scenes_wb2/bronze_land/wb2_manifest.json \
        --out-dir <out_dir> [--raw-dir <raw_dir>]

Outputs:
    - <out_dir>/wb2_qa_report.json
    - <out_dir>/board_01_overview_and_m1_shadows.png
    - <out_dir>/board_02_walkers_300pct.png
    - <out_dir>/board_03_m2_rigid_cloth_200pct.png
    - <out_dir>/board_04_m3_water_reflection.png
    - <out_dir>/board_05_hd2k_sharpness_and_stages.png
    - <out_dir>/board_06_m4_audio_stress.png

Exit Codes:
    0 — ALL 6 mandatory acceptance gates PASSED
    1 — One or more acceptance gates FAILED
    2 — Fatal CLI / environment / configuration error
"""

from __future__ import annotations

import argparse
import base64
import datetime
import functools
import http.server
import json
import math
import os
import re
import socketserver
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt


SCHEMA_VERSION = "wb2-qa-2.0"
SPEED_OF_SOUND = 343.0
AUDIO_BUDGET_BYTES = 30 * 1024  # 30,720 bytes strict ceiling

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--mute-audio",
    "--use-fake-ui-for-media-stream",
]

AUDIO_EXT_RE = re.compile(r"\.(mp3|wav|ogg|oga|flac|m4a|aac|opus)(\?|$)", re.IGNORECASE)


# =============================================================================
# Pre-Load Browser Instrumentation (rAF Ticker + WebGL2 Context Audit)
# =============================================================================
AUDIT_INIT_JS = r"""
(() => {
  if (window.__qaAuditInstalled) return;
  window.__qaAuditInstalled = true;

  const rawRAF = window.requestAnimationFrame.bind(window);
  const rawCancelRAF = window.cancelAnimationFrame.bind(window);

  let nextRafSeq = 1;
  let inRafDepth = 0;
  const pendingRafs = new Map();
  let totalRafScheduled = 0;
  let totalRafExecuted = 0;

  const auditWindow = {
    active: false,
    startMs: 0,
    endMs: 0,
    totalCalls: 0,
    frames: new Map(),
  };

  window.requestAnimationFrame = function qaWrappedRAF(cb) {
    const seq = nextRafSeq++;
    const fromRaf = inRafDepth > 0;
    totalRafScheduled += 1;
    const wrapped = function qaRafTrampoline(ts) {
      pendingRafs.delete(id);
      totalRafExecuted += 1;
      if (auditWindow.active) {
        auditWindow.totalCalls += 1;
        const tsKey = (typeof ts === 'number' && isFinite(ts))
          ? ts.toFixed(2)
          : performance.now().toFixed(2);
        let bucket = auditWindow.frames.get(tsKey);
        if (!bucket) {
          bucket = { ts: ts, count: 0, chainCount: 0 };
          auditWindow.frames.set(tsKey, bucket);
        }
        bucket.count += 1;
        if (fromRaf) bucket.chainCount += 1;
      }
      inRafDepth += 1;
      try {
        return cb(ts);
      } finally {
        inRafDepth -= 1;
      }
    };
    const id = rawRAF(wrapped);
    pendingRafs.set(id, { seq, fromRaf, scheduledAt: performance.now() });
    return id;
  };

  window.cancelAnimationFrame = function qaWrappedCancelRAF(id) {
    pendingRafs.delete(id);
    return rawCancelRAF(id);
  };

  const glRecords = [];
  const ctxToRecord = new WeakMap();
  let nextGlId = 1;

  function trackContext(canvas, ctxType, ctx) {
    if (!ctx) return ctx;
    const t = String(ctxType || '').toLowerCase();
    if (t !== 'webgl2' && t !== 'webgl' && t !== 'experimental-webgl') return ctx;
    if (ctxToRecord.has(ctx)) return ctx;

    const rec = {
      id: nextGlId++,
      type: t,
      isWebGL2: t === 'webgl2',
      canvas: canvas || null,
      ctx: ctx,
      createdAt: performance.now(),
      explicitlyLost: false,
    };
    ctxToRecord.set(ctx, rec);
    glRecords.push(rec);

    try {
      if (canvas && typeof canvas.addEventListener === 'function') {
        canvas.addEventListener('webglcontextlost', () => { rec.explicitlyLost = true; });
        canvas.addEventListener('webglcontextrestored', () => { rec.explicitlyLost = false; });
      }
    } catch (_) {}

    try {
      const origGetExt = ctx.getExtension;
      if (typeof origGetExt === 'function') {
        ctx.getExtension = function qaGetExtension(name) {
          const ext = origGetExt.apply(this, arguments);
          if (ext && String(name) === 'WEBGL_lose_context' && typeof ext.loseContext === 'function' && !ext.__qaWrapped) {
            const origLose = ext.loseContext.bind(ext);
            ext.loseContext = function qaLoseContext() {
              rec.explicitlyLost = true;
              return origLose();
            };
            ext.__qaWrapped = true;
          }
          return ext;
        };
      }
    } catch (_) {}

    return ctx;
  }

  function wrapCanvasProto(proto) {
    if (!proto || !proto.getContext || proto.__qaGlWrapped) return;
    const origGetContext = proto.getContext;
    proto.getContext = function qaGetContext(type) {
      const ctx = origGetContext.apply(this, arguments);
      return trackContext(this, type, ctx);
    };
    proto.__qaGlWrapped = true;
  }

  if (typeof HTMLCanvasElement !== 'undefined') wrapCanvasProto(HTMLCanvasElement.prototype);
  if (typeof OffscreenCanvas !== 'undefined') wrapCanvasProto(OffscreenCanvas.prototype);

  function computeActiveRafLoops(counts) {
    if (!counts || counts.length === 0) return 0;
    if (counts.length <= 2) return Math.max(...counts);
    const maxC = Math.max(...counts);
    for (let k = maxC; k >= 1; k--) {
      let n = 0;
      for (let i = 0; i < counts.length; i++) {
        if (counts[i] >= k) n++;
      }
      if (n >= 2) return k;
    }
    return 0;
  }

  function collectWebGLStats() {
    const details = [];
    let activeAll = 0;
    let activeGl2 = 0;
    let totalNonProbe = 0;
    let probesIgnored = 0;
    let detachedUnlost = 0;

    for (const rec of glRecords) {
      let isLost = rec.explicitlyLost;
      try {
        if (typeof rec.ctx.isContextLost === 'function' && rec.ctx.isContextLost()) {
          isLost = true;
        }
      } catch (_) {}
      const isConnected = rec.canvas ? Boolean(rec.canvas.isConnected) : false;
      const w = rec.canvas ? Number(rec.canvas.width || 0) : 0;
      const h = rec.canvas ? Number(rec.canvas.height || 0) : 0;
      const isProbe = (!isConnected && w <= 4 && h <= 4);
      if (isProbe) {
        probesIgnored += 1;
      } else {
        totalNonProbe += 1;
        if (!isLost) {
          activeAll += 1;
          if (rec.isWebGL2) activeGl2 += 1;
          if (!isConnected) detachedUnlost += 1;
        }
      }
      details.push({
        id: rec.id,
        type: rec.type,
        isWebGL2: rec.isWebGL2,
        width: w,
        height: h,
        isConnected,
        isLost,
        isProbe,
      });
    }
    return {
      totalWebGLContextsCreated: totalNonProbe,
      probeWebGLContextsIgnored: probesIgnored,
      activeWebGLContexts: activeAll,
      activeWebGL2Contexts: activeGl2,
      detachedUnlostWebGLContexts: detachedUnlost,
      contexts: details,
    };
  }

  window.__qaAudit = {
    rawRAF,
    flushFrames: (n = 2) => new Promise((resolve) => {
      let left = Math.max(1, Number(n) || 1);
      function step() {
        left -= 1;
        if (left <= 0) resolve();
        else rawRAF(step);
      }
      rawRAF(step);
    }),
    startWindow: () => {
      auditWindow.frames.clear();
      auditWindow.totalCalls = 0;
      auditWindow.startMs = performance.now();
      auditWindow.endMs = 0;
      auditWindow.active = true;
    },
    endWindow: () => {
      auditWindow.endMs = performance.now();
      auditWindow.active = false;
      const elapsedMs = Math.max(1, auditWindow.endMs - auditWindow.startMs);
      const counts = [];
      for (const b of auditWindow.frames.values()) {
        counts.push(b.count);
      }
      const activeRafLoops = computeActiveRafLoops(counts);
      const maxRafCallbacksPerFrame = counts.length ? Math.max(...counts) : 0;
      const rafCallsPerSecond = (auditWindow.totalCalls / elapsedMs) * 1000.0;
      const gl = collectWebGLStats();
      return {
        windowElapsedMs: Number(elapsedMs.toFixed(2)),
        rafFramesObserved: counts.length,
        rafTotalCallsInWindow: auditWindow.totalCalls,
        activeRafLoops,
        maxRafCallbacksPerFrame,
        rafCallsPerSecond: Number(rafCallsPerSecond.toFixed(2)),
        pendingRafCount: pendingRafs.size,
        totalRafScheduledSession: totalRafScheduled,
        totalRafExecutedSession: totalRafExecuted,
        perFrameCountsSample: counts.slice(0, 24),
        ...gl,
      };
    },
    getWebGLSnapshot: () => collectWebGLStats(),
  };
})();
"""


# =============================================================================
# Ephemeral Local Static HTTP Server (127.0.0.1:0)
# =============================================================================
class _QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".wasm": "application/wasm",
        ".webp": "image/webp",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".svg": "image/svg+xml",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".woff2": "font/woff2",
    }

    def do_GET(self) -> None:
        # Avoid spurious 404 on browser's automatic /favicon.ico probe when repo has none
        if self.path.split("?", 1)[0] == "/favicon.ico":
            fpath = Path(self.directory) / "favicon.ico"
            if not fpath.is_file():
                self.send_response(204)
                self.end_headers()
                return
        super().do_GET()

    def log_message(self, format: str, *args: Any) -> None:
        return


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_ephemeral_server(serve_dir: Path) -> Tuple[_ThreadingHTTPServer, int]:
    directory = str(serve_dir.resolve())
    if not os.path.isdir(directory):
        raise FileNotFoundError(f"Serve directory not found: {directory}")
    handler = functools.partial(_QuietStaticHandler, directory=directory)
    server = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    return server, port


# =============================================================================
# Core Image, Alignment, Geometry & Acoustic Signal Math
# =============================================================================
def to_luma_709(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float64)
    return 0.2126 * f[:, :, 0] + 0.7152 * f[:, :, 1] + 0.0722 * f[:, :, 2]


def to_gray_bt601(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float64)
    return 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]


def lap_var4(rgb_or_gray: np.ndarray) -> float:
    """4-neighbor discrete Laplacian variance on Rec.709 luminance (0..255 float64)."""
    gray = to_luma_709(rgb_or_gray) if rgb_or_gray.ndim == 3 else rgb_or_gray.astype(np.float64)
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    lap = cv2.Laplacian(gray, cv2.CV_64F, ksize=1)
    inner = lap[1:-1, 1:-1]
    return float(np.var(inner)) if inner.size else 0.0


def box_blur(gray: np.ndarray, passes: int = 1) -> np.ndarray:
    out = gray.astype(np.float64, copy=True)
    for _ in range(max(0, passes)):
        out = cv2.blur(out, (3, 3), borderType=cv2.BORDER_REPLICATE)
    return out


def sobel_mag(gray: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3, borderType=cv2.BORDER_REPLICATE)
    gy = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3, borderType=cv2.BORDER_REPLICATE)
    return np.hypot(gx, gy)


def phase_corr_shift(ref: np.ndarray, mov: np.ndarray) -> Tuple[float, float, float]:
    h, w = ref.shape
    if h < 16 or w < 16:
        return 0.0, 0.0, 0.0
    win = np.hanning(h)[:, None] * np.hanning(w)[None, :]
    a = (ref.astype(np.float64) - float(ref.mean())) * win
    b = (mov.astype(np.float64) - float(mov.mean())) * win
    fa = np.fft.rfft2(a)
    fb = np.fft.rfft2(b)
    cps = fa * np.conj(fb)
    corr = np.fft.irfft2(cps / np.maximum(np.abs(cps), 1e-12), s=(h, w))
    iy, ix = np.unravel_index(int(np.argmax(corr)), corr.shape)
    peak = float(corr[iy, ix])

    def _parabola(vm: float, v0: float, vp: float) -> float:
        d = vm - 2.0 * v0 + vp
        return 0.0 if abs(d) < 1e-12 else float(np.clip(0.5 * (vm - vp) / d, -0.5, 0.5))

    sy = _parabola(corr[(iy - 1) % h, ix], corr[iy, ix], corr[(iy + 1) % h, ix])
    sx = _parabola(corr[iy, (ix - 1) % w], corr[iy, ix], corr[iy, (ix + 1) % w])
    dy = float(iy if iy <= h // 2 else iy - h) + sy
    dx = float(ix if ix <= w // 2 else ix - w) + sx
    return -dx, -dy, peak


def chebyshev_dist_to_mask(mask: np.ndarray, max_r: int = 28) -> np.ndarray:
    dist = np.full(mask.shape, float(max_r + 1), dtype=np.float32)
    cur_u8 = mask.astype(np.uint8, copy=True)
    dist[cur_u8 > 0] = 0.0
    kernel = np.ones((3, 3), dtype=np.uint8)
    for r in range(1, max_r + 1):
        nxt_u8 = cv2.dilate(cur_u8, kernel, iterations=1)
        newly = (nxt_u8 > 0) & (cur_u8 == 0)
        dist[newly] = float(r)
        cur_u8 = nxt_u8
        if not newly.any():
            break
    return dist


def object_id_boundary(oid: np.ndarray, class_ids: Optional[Sequence[int]] = None) -> np.ndarray:
    if class_ids is not None:
        m = np.isin(oid, list(class_ids))
        edge = (
            (m != np.roll(m, 1, axis=1))
            | (m != np.roll(m, -1, axis=1))
            | (m != np.roll(m, 1, axis=0))
            | (m != np.roll(m, -1, axis=0))
        ) & m
    else:
        edge = (oid != np.roll(oid, 1, axis=1)) | (oid != np.roll(oid, 1, axis=0))
    edge[0, :] = False
    edge[-1, :] = False
    edge[:, 0] = False
    edge[:, -1] = False
    return edge


def count_interior_holes(binary_mask: np.ndarray) -> Tuple[int, int, np.ndarray]:
    """Count connected 4-neighbor non-mask components strictly enclosed inside binary_mask."""
    non_water = (~binary_mask.astype(bool)).astype(np.uint8)
    n_labels, labels = cv2.connectedComponents(non_water, connectivity=4)
    if n_labels <= 1:
        return 0, 0, np.zeros_like(binary_mask, dtype=bool)
    border_labels = set(np.unique(labels[0, :]).tolist())
    border_labels.update(np.unique(labels[-1, :]).tolist())
    border_labels.update(np.unique(labels[:, 0]).tolist())
    border_labels.update(np.unique(labels[:, -1]).tolist())
    border_labels.add(0)
    hole_ids = [lid for lid in range(1, n_labels) if lid not in border_labels]
    if not hole_ids:
        return 0, 0, np.zeros_like(binary_mask, dtype=bool)
    holes_mask = np.isin(labels, hole_ids)
    return len(hole_ids), int(holes_mask.sum()), holes_mask


def build_diff_heatmap_lut() -> np.ndarray:
    """256-entry perceptual obsidian (#0b0f17 at 0) -> indigo -> magenta -> fire-red -> amber -> white LUT."""
    stops = [
        (0, (11, 15, 23)),
        (1, (26, 38, 88)),
        (12, (68, 86, 210)),
        (36, (168, 48, 224)),
        (88, (235, 38, 72)),
        (165, (255, 138, 28)),
        (225, (255, 226, 92)),
        (255, (255, 255, 255)),
    ]
    lut = np.zeros((256, 3), dtype=np.uint8)
    for idx in range(len(stops) - 1):
        i0, c0 = stops[idx]
        i1, c1 = stops[idx + 1]
        span = max(1, i1 - i0)
        for i in range(i0, i1 + 1):
            t = (i - i0) / span
            lut[i] = [int(round(c0[ch] * (1.0 - t) + c1[ch] * t)) for ch in range(3)]
    return lut


def magma_lut() -> np.ndarray:
    stops = np.array([
        [0.00, 9, 12, 22],
        [0.20, 28, 20, 66],
        [0.42, 98, 34, 114],
        [0.64, 188, 62, 92],
        [0.82, 240, 142, 58],
        [1.00, 253, 236, 152],
    ], dtype=np.float64)
    x = np.linspace(0.0, 1.0, 256)
    lut = np.zeros((256, 3), dtype=np.uint8)
    for c in range(3):
        lut[:, c] = np.clip(np.interp(x, stops[:, 0], stops[:, c + 1]), 0, 255).astype(np.uint8)
    return lut


def render_diff_heatmap(abs_diff_rgb: np.ndarray, amplify: float = 10.0) -> np.ndarray:
    lut = build_diff_heatmap_lut()
    scalar = abs_diff_rgb.max(axis=2)
    idx = np.clip(np.round(scalar * amplify), 0, 255).astype(np.uint8)
    return lut[idx]


def welch_psd(sig: np.ndarray, sr: int, nfft: int = 4096) -> Tuple[np.ndarray, np.ndarray]:
    hop = nfft // 2
    win = np.hanning(nfft).astype(np.float64)
    win_norm = float(np.sum(win ** 2))
    if len(sig) < nfft:
        pad = np.zeros(nfft, dtype=np.float64)
        pad[: len(sig)] = sig
        frames = [pad]
    else:
        frames = [sig[i : i + nfft] for i in range(0, len(sig) - nfft + 1, hop)]
    acc = np.zeros(nfft // 2 + 1, dtype=np.float64)
    for fr in frames:
        spec = np.fft.rfft(fr.astype(np.float64) * win)
        acc += (np.abs(spec) ** 2) / win_norm
    psd = acc / max(1, len(frames))
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    return freqs, psd


def band_energies(freqs: np.ndarray, psd: np.ndarray) -> Tuple[Dict[str, float], Dict[str, float]]:
    bands = {"sub": (20.0, 120.0), "low": (120.0, 500.0), "mid": (500.0, 2000.0), "high": (2000.0, 12000.0)}
    out_rms: Dict[str, float] = {}
    out_db: Dict[str, float] = {}
    denom = max(1.0, (len(freqs) - 1) * 2.0)
    for name, (f0, f1) in bands.items():
        mask = (freqs >= f0) & (freqs < f1)
        power = float(np.sum(psd[mask]) * 2.0 / denom)
        b_rms = math.sqrt(max(1e-14, power))
        out_rms[name] = round(b_rms, 6)
        out_db[name] = round(20.0 * math.log10(max(1e-7, b_rms)), 2)
    return out_rms, out_db


def rms_envelope(sig: np.ndarray, sr: int, win_ms: float = 10.0, hop_ms: float = 2.0) -> Tuple[np.ndarray, np.ndarray]:
    w = max(16, int(sr * win_ms / 1000.0))
    h = max(8, int(sr * hop_ms / 1000.0))
    n = max(1, (len(sig) - w) // h)
    t = np.arange(n, dtype=np.float64) * (h / sr)
    sq = sig.astype(np.float64) ** 2
    cs = np.concatenate([[0.0], np.cumsum(sq)])
    idx = np.arange(n) * h
    env = np.sqrt(np.maximum(0.0, (cs[idx + w] - cs[idx]) / w))
    return t, env


def compute_stft_db(
    sig: np.ndarray, sr: int, nfft: int = 2048, hop: int = 256, max_hz: float = 4500.0
) -> Tuple[np.ndarray, np.ndarray]:
    win = np.hanning(nfft).astype(np.float64)
    n_frames = max(1, 1 + (len(sig) - nfft) // hop)
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    max_bin = int(np.searchsorted(freqs, max_hz))
    spec = np.zeros((max_bin, n_frames), dtype=np.float64)
    for k in range(n_frames):
        fr = sig[k * hop : k * hop + nfft]
        if len(fr) < nfft:
            tmp = np.zeros(nfft, dtype=np.float64)
            tmp[: len(fr)] = fr
            fr = tmp
        mag = np.abs(np.fft.rfft(fr * win))[:max_bin] / (nfft * 0.25)
        spec[:, k] = 20.0 * np.log10(np.maximum(mag, 1e-6))
    return freqs[:max_bin], spec


def decode_b64_f32(b64_str: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(b64_str), dtype=np.float32).copy()


# =============================================================================
# Coordinate Mapping & Asset Helper Functions
# =============================================================================
def load_rgb(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)


def load_rgba(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"), dtype=np.uint8)


def load_oid(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)[:, :, 0].astype(np.int32)


def logical_to_viewport_transform(
    logical_w: int, logical_h: int, canvas_rect: Dict[str, float]
) -> Tuple[float, float, float]:
    """Return (scale, off_x, off_y) mapping logical scene px -> viewport px."""
    rx = float(canvas_rect.get("x", 0.0))
    ry = float(canvas_rect.get("y", 0.0))
    rw = float(canvas_rect.get("width", logical_w))
    rh = float(canvas_rect.get("height", logical_h))
    sc = min(rw / max(logical_w, 1), rh / max(logical_h, 1))
    off_x = rx + (rw - logical_w * sc) * 0.5
    off_y = ry + (rh - logical_h * sc) * 0.5
    return sc, off_x, off_y


def map_logical_rect_to_vp(
    rect_xywh: Sequence[float],
    logical_w: int,
    logical_h: int,
    vp_w: int,
    vp_h: int,
    canvas_rect: Dict[str, float],
    pad_logical: float = 0.0,
) -> Tuple[int, int, int, int]:
    sc, ox, oy = logical_to_viewport_transform(logical_w, logical_h, canvas_rect)
    x0 = int(math.floor(ox + (float(rect_xywh[0]) - pad_logical) * sc))
    y0 = int(math.floor(oy + (float(rect_xywh[1]) - pad_logical) * sc))
    x1 = int(math.ceil(ox + (float(rect_xywh[0]) + float(rect_xywh[2]) + pad_logical) * sc))
    y1 = int(math.ceil(oy + (float(rect_xywh[1]) + float(rect_xywh[3]) + pad_logical) * sc))
    x0 = max(0, min(vp_w - 1, x0))
    y0 = max(0, min(vp_h - 1, y0))
    x1 = max(x0 + 1, min(vp_w, x1))
    y1 = max(y0 + 1, min(vp_h, y1))
    return x0, y0, x1, y1


def map_logical_array_to_vp(
    arr: np.ndarray,
    vp_w: int,
    vp_h: int,
    canvas_rect: Dict[str, float],
    nearest: bool = True,
    fill_val: int = 0,
) -> np.ndarray:
    lh, lw = arr.shape[:2]
    sc, ox, oy = logical_to_viewport_transform(lw, lh, canvas_rect)
    dw = max(1, int(round(lw * sc)))
    dh = max(1, int(round(lh * sc)))
    interp = cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR
    resized = cv2.resize(arr, (dw, dh), interpolation=interp)
    ix = int(round(ox))
    iy = int(round(oy))
    if ix == 0 and iy == 0 and dw == vp_w and dh == vp_h:
        return resized
    out_shape = (vp_h, vp_w) if arr.ndim == 2 else (vp_h, vp_w, arr.shape[2])
    out = np.full(out_shape, fill_val, dtype=arr.dtype)
    sx0, sy0 = max(0, -ix), max(0, -iy)
    dx0, dy0 = max(0, ix), max(0, iy)
    cw = min(dw - sx0, vp_w - dx0)
    ch = min(dh - sy0, vp_h - dy0)
    if cw > 0 and ch > 0:
        out[dy0 : dy0 + ch, dx0 : dx0 + cw] = resized[sy0 : sy0 + ch, sx0 : sx0 + cw]
    return out


def find_best_interior_pixel(oid: np.ndarray, preferred_ids: Sequence[int]) -> Optional[Tuple[int, int, int]]:
    """Find the deepest interior (lx, ly, id) pixel for the first present landmark ID."""
    for target_id in preferred_ids:
        m = oid == int(target_id)
        if int(m.sum()) >= 60:
            dist = distance_transform_edt(m)
            iy, ix = np.unravel_index(int(np.argmax(dist)), dist.shape)
            return int(ix), int(iy), int(target_id)
    # Fallback: any non-sky, non-terrain, non-water object ID
    for uid in sorted(int(v) for v in np.unique(oid) if int(v) >= 5):
        m = oid == uid
        if int(m.sum()) >= 60:
            dist = distance_transform_edt(m)
            iy, ix = np.unravel_index(int(np.argmax(dist)), dist.shape)
            return int(ix), int(iy), uid
    return None


def load_actor_sheets_info(manifest: Dict[str, Any], manifest_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Load all actor sheet metadata and RGBA sheets referenced by manifest.actors."""
    out: Dict[str, Dict[str, Any]] = {}
    for sheet_key, acfg in (manifest.get("actors") or {}).items():
        meta_path = manifest_dir / acfg["meta"]
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        img_rel = acfg.get("image2k") or acfg.get("image")
        img_path = manifest_dir / img_rel if img_rel else None
        rgba = load_rgba(img_path) if (img_path and img_path.is_file()) else None
        cols = max(1, int(meta.get("cols", 6)))
        rows = max(1, int(meta.get("rows", 2)))
        fw = int(meta.get("frameWidth", (rgba.shape[1] // cols) if rgba is not None else 128))
        fh = int(meta.get("frameHeight", (rgba.shape[0] // rows) if rgba is not None else 128))
        anchor_raw = meta.get("anchor")
        if isinstance(anchor_raw, (list, tuple)) and len(anchor_raw) >= 2:
            anchor_uv = [float(anchor_raw[0]) / max(fw, 1), float(anchor_raw[1]) / max(fh, 1)]
        else:
            anchor_uv = [0.5, 0.94]
        walk_frames = [int(v) for v in meta.get("walkFrames", list(range(cols)))]
        idle_frames = [int(v) for v in meta.get("idleFrames", [walk_frames[0] if walk_frames else 0])]
        out[sheet_key] = {
            "meta": meta,
            "rgba": rgba,
            "cols": cols,
            "rows": rows,
            "fw": fw,
            "fh": fh,
            "anchorUv": anchor_uv,
            "walkFrames": walk_frames,
            "idleFrames": idle_frames,
            "variants": meta.get("variants"),
        }
    return out


def resolve_variant_row(sheet_info: Dict[str, Any], variant_val: Any) -> int:
    rows = max(1, int(sheet_info.get("rows", 1)))
    if variant_val is None:
        return 0
    if isinstance(variant_val, (int, float)):
        return max(0, min(rows - 1, int(round(variant_val))))
    key = str(variant_val)
    variants = sheet_info.get("variants")
    if isinstance(variants, list) and key in variants:
        return max(0, min(rows - 1, variants.index(key)))
    if isinstance(variants, dict) and key in variants:
        v = variants[key]
        idx = int(v.get("row", 0)) if isinstance(v, dict) else int(v)
        return max(0, min(rows - 1, idx))
    try:
        return max(0, min(rows - 1, int(round(float(key)))))
    except Exception:
        return 0


def nearest_route_point(route_points: List[Dict[str, Any]], px: float, py: float) -> Tuple[int, Dict[str, Any]]:
    best_i = 0
    best_d2 = float("inf")
    for i, pt in enumerate(route_points):
        rx, ry = float(pt["px"][0]), float(pt["px"][1])
        d2 = (rx - px) ** 2 + (ry - py) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best_i = i
    return best_i, route_points[best_i]


# =============================================================================
# Static Compiled Asset & Path Auditors (Gates 2, 4, 5, 6)
# =============================================================================
def audit_compiled_sky_shadow_leak(
    manifest: Dict[str, Any], manifest_dir: Path, logical_w: int, logical_h: int
) -> Dict[str, Any]:
    """Verify every shadow channel (AM R/G/B + PM R/G/B) is strictly 255 on all sky (oid==0) pixels."""
    l2a = manifest.get("l2", {}).get("assets", {})
    l3a = manifest.get("l3", {}).get("assets", {})

    pairs = []
    l2_oid_p = manifest_dir / l2a["objectId"]
    l2_oid = load_oid(l2_oid_p)
    for tag, key in [
        ("l2_s2_shadows_am", "s2ShadowsAm"),
        ("l2_s2_shadows_pm", "s2ShadowsPm"),
        ("l2_s0_shadows_am", "s0ShadowsAm"),
        ("l2_s0_shadows_pm", "s0ShadowsPm"),
    ]:
        if l2a.get(key):
            p = manifest_dir / l2a[key]
            if p.is_file():
                pairs.append((tag, p, l2_oid))

    l3_oid_p = manifest_dir / l3a["objectId"]
    l3_oid = load_oid(l3_oid_p)
    for tag, key in [("l3_shadows_am", "shadowsAm"), ("l3_shadows_pm", "shadowsPm")]:
        if l3a.get(key):
            p = manifest_dir / l3a[key]
            if p.is_file():
                pairs.append((tag, p, l3_oid))

    max_leak = 0
    details: Dict[str, Any] = {}
    for tag, sh_path, oid_map in pairs:
        sh = load_rgb(sh_path)
        if sh.shape[:2] != oid_map.shape[:2]:
            sh = cv2.resize(sh, (oid_map.shape[1], oid_map.shape[0]), interpolation=cv2.INTER_NEAREST)
        is_sky = oid_map == 0
        ch_leaks = {}
        for ci, cname in enumerate(("R", "G", "B")):
            leak = int(255 - int(sh[:, :, ci][is_sky].min())) if np.any(is_sky) else 0
            ch_leaks[cname] = leak
            max_leak = max(max_leak, leak)
        details[tag] = {
            "file": str(sh_path.name),
            "skyPixels": int(is_sky.sum()),
            "channelLeakU8": ch_leaks,
            "maxLeakU8": max(ch_leaks.values()) if ch_leaks else 0,
        }
    return {
        "maxSkyLeakageU8": max_leak,
        "passed": max_leak == 0 and len(details) >= 4,
        "maps": details,
    }


def audit_water_masks_zero_holes(manifest: Dict[str, Any], manifest_dir: Path) -> Dict[str, Any]:
    """Verify compiled L2 and L3 water_mask.webp both have strictly 0 interior holes."""
    results: Dict[str, Any] = {}
    total_holes = 0
    for layer_key in ("l2", "l3"):
        wm_rel = manifest.get(layer_key, {}).get("assets", {}).get("waterMask")
        if not wm_rel:
            results[layer_key] = {"missing": True, "interiorHoles": -1, "passed": False}
            total_holes += 1
            continue
        wm_path = manifest_dir / wm_rel
        wm = load_rgb(wm_path)
        w_bin = wm[:, :, 0] >= 128
        n_holes, hole_px, _ = count_interior_holes(w_bin)
        total_holes += n_holes
        results[layer_key] = {
            "file": str(wm_path.name),
            "resolution": [int(wm.shape[1]), int(wm.shape[0])],
            "waterPixels": int(w_bin.sum()),
            "waterCoveragePct": round(float(w_bin.mean() * 100.0), 2),
            "interiorHoles": int(n_holes),
            "interiorHolePixels": int(hole_px),
            "passed": n_holes == 0 and int(w_bin.sum()) > 1000,
        }
    return {
        "totalInteriorHoles": int(total_holes),
        "l2": results.get("l2", {}),
        "l3": results.get("l3", {}),
        "passed": all(r.get("passed", False) for r in results.values()),
    }


def audit_walk_paths_static(manifest: Dict[str, Any], manifest_dir: Path) -> Dict[str, Any]:
    """Verify L2 & L3 3D walk paths: 0 cliff/water points, 0 hazard collisions, L3 route clearances."""
    out: Dict[str, Any] = {}
    all_ok = True

    for layer_key in ("l2", "l3"):
        lcfg = manifest.get(layer_key, {})
        wp_rel = lcfg.get("walkPathsFile")
        oid_rel = lcfg.get("assets", {}).get("objectId")
        wp_path = manifest_dir / wp_rel
        wp_data = json.loads(wp_path.read_text(encoding="utf-8"))
        oid_map = load_oid(manifest_dir / oid_rel)
        lh, lw = oid_map.shape[:2]

        routes = wp_data.get("routes") or []
        val = wp_data.get("validation") or {}
        raycast_misses = int(val.get("raycastMisses", 0))
        hazard_violations = int(val.get("hazardViolations", 0))
        water_points = 0
        cliff_points = 0
        total_points = 0
        route_summaries = []

        for r in routes:
            pts = r.get("points") or []
            occ_id = int(r.get("occluderId", 0))
            r_hz = 0
            r_water = 0
            r_cliff = 0
            for p in pts:
                total_points += 1
                if p.get("hazardClearanceM") is not None and float(p["hazardClearanceM"]) < 0.0:
                    r_hz += 1
                if p.get("normalZ") is not None and float(p["normalZ"]) < 0.50:
                    r_cliff += 1
                px_x = int(np.clip(round(float(p["px"][0])), 0, lw - 1))
                px_y = int(np.clip(round(float(p["px"][1])), 0, lh - 1))
                sid = int(oid_map[px_y, px_x])
                if sid == 0:
                    r_cliff += 1
                if sid == 2 and occ_id == 0:
                    r_water += 1
            hazard_violations = max(hazard_violations, r_hz)
            water_points += r_water
            cliff_points += r_cliff
            route_summaries.append({
                "id": r.get("id"),
                "points": len(pts),
                "minHazardClearanceM": r.get("minHazardClearanceM"),
                "hazardViolations": r_hz,
                "waterPoints": r_water,
                "cliffPoints": r_cliff,
            })

        # Compute adjacent L3 route clearances (both 2D Euclidean, horizontal dx at overlapping y, & 3D world)
        pair_checks = []
        if layer_key == "l3":
            route_by_id = {r["id"]: r for r in routes}
            target_pairs = [
                ("dockMain", "dockUpper", 28.0, 1.4),
                ("farQuay", "farQuayJetty", 22.0, 1.3),
            ]
            # Also include any pairs from JSON validation if custom
            for p_entry in (val.get("pairClearances") or []):
                ra_id, rb_id = p_entry.get("routeA"), p_entry.get("routeB")
                if not any(t[0] == ra_id and t[1] == rb_id for t in target_pairs):
                    target_pairs.append((
                        ra_id,
                        rb_id,
                        float(p_entry.get("requiredScreenPx", 20.0)),
                        float(p_entry.get("requiredWorld3dM", 1.0)),
                    ))

            for ra_id, rb_id, req_px, req_3d in target_pairs:
                ra = route_by_id.get(ra_id)
                rb = route_by_id.get(rb_id)
                if not ra or not rb or not ra.get("points") or not rb.get("points"):
                    pair_checks.append({
                        "routeA": ra_id,
                        "routeB": rb_id,
                        "missing": True,
                        "passed": False,
                    })
                    all_ok = False
                    continue
                pa_px = np.array([p["px"] for p in ra["points"]], dtype=np.float64)
                pb_px = np.array([p["px"] for p in rb["points"]], dtype=np.float64)
                d_px = np.hypot(pa_px[:, None, 0] - pb_px[None, :, 0], pa_px[:, None, 1] - pb_px[None, :, 1])
                min_px = float(d_px.min())

                # Horizontal clearance at overlapping screen Y (|dy| <= 24px)
                dy_mat = np.abs(pa_px[:, None, 1] - pb_px[None, :, 1])
                dx_mat = np.abs(pa_px[:, None, 0] - pb_px[None, :, 0])
                overlap = dy_mat <= 24.0
                min_horiz_px = float(dx_mat[overlap].min()) if np.any(overlap) else min_px

                min_3d = None
                if "world" in ra["points"][0] and "world" in rb["points"][0]:
                    pa_3d = np.array([p["world"] for p in ra["points"]], dtype=np.float64)
                    pb_3d = np.array([p["world"] for p in rb["points"]], dtype=np.float64)
                    d_3d = np.linalg.norm(pa_3d[:, None, :] - pb_3d[None, :, :], axis=-1)
                    min_3d = float(d_3d.min())

                ok_p = (min_px >= req_px) and (min_3d is None or min_3d >= req_3d)
                if not ok_p:
                    all_ok = False
                pair_checks.append({
                    "routeA": ra_id,
                    "routeB": rb_id,
                    "minScreenPx": round(min_px, 2),
                    "minHorizPxAtSameY": round(min_horiz_px, 2),
                    "requiredScreenPx": req_px,
                    "minWorld3dM": round(min_3d, 3) if min_3d is not None else None,
                    "requiredWorld3dM": req_3d,
                    "passed": ok_p,
                })

        layer_ok = (
            len(routes) > 0
            and raycast_misses == 0
            and hazard_violations == 0
            and water_points == 0
            and cliff_points == 0
            and all(pc.get("passed", False) for pc in pair_checks)
        )
        if not layer_ok:
            all_ok = False
        out[layer_key] = {
            "routeCount": len(routes),
            "totalPoints": total_points,
            "raycastMisses": raycast_misses,
            "hazardViolations": hazard_violations,
            "waterPoints": water_points,
            "cliffPoints": cliff_points,
            "pairClearances": pair_checks,
            "routes": route_summaries,
            "passed": layer_ok,
        }

    out["passed"] = all_ok
    return out


def compute_native_2k_lapvar_ratio(manifest: Dict[str, Any], manifest_dir: Path) -> Dict[str, Any]:
    """Compute native compiled 2.7K asset vs bilinear-upscaled 756p LapVar4 ratio on L2 architectural zones."""
    l2 = manifest.get("l2", {})
    l2a = l2.get("assets", {})
    base_1x_p = manifest_dir / l2a["s0Base"]
    base_2k_p = manifest_dir / l2a["s0Base2k"]
    if not (base_1x_p.is_file() and base_2k_p.is_file()):
        return {"available": False, "ratio": 0.0}

    b1 = load_rgb(base_1x_p)
    b2 = load_rgb(base_2k_p)
    h2, w2 = b2.shape[:2]

    # Composite S2 zones onto base in both 1x and 2K for architectural fidelity measurement
    comp_1x = b1.astype(np.float32)
    comp_2k = b2.astype(np.float32)
    for z in sorted(l2.get("zones") or [], key=lambda item: int(item.get("zOrder", 1))):
        s2 = (z.get("stages") or {}).get("2")
        if not s2 or not s2.get("albedo") or not s2.get("albedo2k"):
            continue
        x, y, rw, rh = [int(v) for v in s2["rect"]]
        p1 = manifest_dir / s2["albedo"]
        p2 = manifest_dir / s2["albedo2k"]
        if p1.is_file():
            z1 = load_rgba(p1).astype(np.float32)
            a1 = z1[:, :, 3:4] / 255.0
            comp_1x[y : y + rh, x : x + rw] = z1[:, :, :3] * a1 + comp_1x[y : y + rh, x : x + rw] * (1.0 - a1)
        if p2.is_file():
            z2 = load_rgba(p2).astype(np.float32)
            a2 = z2[:, :, 3:4] / 255.0
            comp_2k[y * 2 : (y + rh) * 2, x * 2 : (x + rw) * 2] = (
                z2[:, :, :3] * a2 + comp_2k[y * 2 : (y + rh) * 2, x * 2 : (x + rw) * 2] * (1.0 - a2)
            )

    comp_1x_u8 = np.clip(np.rint(comp_1x), 0, 255).astype(np.uint8)
    comp_2k_u8 = np.clip(np.rint(comp_2k), 0, 255).astype(np.uint8)
    bilin_2k = cv2.resize(comp_1x_u8, (w2, h2), interpolation=cv2.INTER_LINEAR)

    # Center architectural ROI (25%..75% X, 28%..78% Y)
    x0, x1 = int(w2 * 0.25), int(w2 * 0.75)
    y0, y1 = int(h2 * 0.28), int(h2 * 0.78)
    lv_2k = lap_var4(comp_2k_u8[y0:y1, x0:x1])
    lv_bilin = lap_var4(bilin_2k[y0:y1, x0:x1])
    ratio = lv_2k / max(lv_bilin, 1e-9)
    return {
        "available": True,
        "lapVar4_2k": round(lv_2k, 2),
        "lapVar4_bilinear756": round(lv_bilin, 2),
        "ratio": round(ratio, 3),
    }


def evaluate_landmark_alignment(
    painting_rgb: np.ndarray,
    oid_map: np.ndarray,
    landmarks: List[Dict[str, Any]],
    whitebox_rgb: Optional[np.ndarray] = None,
    max_error_px: float = 4.0,
) -> Dict[str, Any]:
    """Evaluate 0-AA Object-ID contour alignment error against rendered painting (+ optional whitebox shift)."""
    lh, lw = oid_map.shape[:2]
    if painting_rgb.shape[:2] != (lh, lw):
        painting_rgb = cv2.resize(painting_rgb, (lw, lh), interpolation=cv2.INTER_LANCZOS4)

    gen_gray = box_blur(to_gray_bt601(painting_rgb), passes=2)
    gen_grad = sobel_mag(gen_gray)

    wb_grad = None
    global_shift = None
    if whitebox_rgb is not None:
        if whitebox_rgb.shape[:2] != (lh, lw):
            whitebox_rgb = cv2.resize(whitebox_rgb, (lw, lh), interpolation=cv2.INTER_LANCZOS4)
        wb_grad = sobel_mag(box_blur(to_gray_bt601(whitebox_rgb), passes=1))
        gx, gy, gpk = phase_corr_shift(wb_grad, gen_grad)
        global_shift = {"dx": round(gx, 2), "dy": round(gy, 2), "mag": round(math.hypot(gx, gy), 2), "peak": round(gpk, 4)}

    results: List[Dict[str, Any]] = []
    all_passed = True
    for lm in landmarks:
        name = lm["name"]
        ids = [int(v) for v in lm["objectIds"]]
        mask = np.isin(oid_map, ids)
        px_count = int(mask.sum())
        if px_count < 40:
            results.append({"name": name, "objectIds": ids, "pixelCount": px_count, "skipped": True, "passed": True})
            continue

        edge = object_id_boundary(oid_map, ids)
        ys, xs = np.where(mask)
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        pad = 28
        rx0, ry0 = max(0, x0 - pad), max(0, y0 - pad)
        rx1, ry1 = min(lw, x1 + pad + 1), min(lh, y1 + pad + 1)

        roi_gen_grad = gen_grad[ry0:ry1, rx0:rx1]
        roi_strong = roi_gen_grad >= float(np.percentile(roi_gen_grad, 86))
        roi_dist = chebyshev_dist_to_mask(roi_strong, max_r=28)
        edge_roi = edge[ry0:ry1, rx0:rx1]
        dists = roi_dist[edge_roi]

        med_d = float(np.median(dists)) if dists.size else 0.0
        mean_d = float(np.mean(dists)) if dists.size else 0.0
        r4 = float((dists <= 4.0).mean() * 100.0) if dists.size else 100.0
        r8 = float((dists <= 8.0).mean() * 100.0) if dists.size else 100.0

        local_shift = None
        if wb_grad is not None:
            lx, ly, lpk = phase_corr_shift(wb_grad[ry0:ry1, rx0:rx1], roi_gen_grad)
            local_shift = {"dx": round(lx, 2), "dy": round(ly, 2), "mag": round(math.hypot(lx, ly), 2), "peak": round(lpk, 4)}

        passed = med_d <= max_error_px
        if not passed:
            all_passed = False

        results.append({
            "name": name,
            "objectIds": ids,
            "pixelCount": px_count,
            "bbox": [x0, y0, x1, y1],
            "medianEdgeDistPx": round(med_d, 2),
            "meanEdgeDistPx": round(mean_d, 2),
            "recallWithin4pxPct": round(r4, 1),
            "recallWithin8pxPct": round(r8, 1),
            "localShift": local_shift,
            "passed": passed,
        })

    return {
        "maxErrorPxGate": max_error_px,
        "globalShift": global_shift,
        "landmarks": results,
        "passed": all_passed,
    }


# =============================================================================
# Actor Silhouette & Adjacent Route Ground Luminance (Gate 6 Night-Rain Porters)
# =============================================================================
def measure_porter_luminance_balance(
    frame_rgb: np.ndarray,
    actor_diag: Dict[str, Any],
    spawn_cfg: Dict[str, Any],
    sheet_info: Dict[str, Any],
    route_points: List[Dict[str, Any]],
    l3_oid: np.ndarray,
    logical_w: int,
    logical_h: int,
    canvas_rect: Dict[str, float],
) -> Dict[str, Any]:
    """
    Measure Rec.709 mean luminance of a porter's unoccluded sprite pixels vs
    the immediately adjacent walkable surface along the porter's 3D route.
    """
    vp_h, vp_w = frame_rgb.shape[:2]
    sc, ox, oy = logical_to_viewport_transform(logical_w, logical_h, canvas_rect)
    px_x, px_y = float(actor_diag["px"][0]), float(actor_diag["px"][1])
    frame_idx = int(actor_diag.get("frame", 0))

    r_idx, r_pt = nearest_route_point(route_points, px_x, px_y)
    persp_scale = float(r_pt.get("perspectiveScale", 1.0))
    base_h = float(spawn_cfg.get("baseHeightPx", 46.0))
    px_h = base_h * persp_scale
    px_w = px_h * (sheet_info["fw"] / max(sheet_info["fh"], 1))
    anch_x, anch_y = sheet_info["anchorUv"]

    # Logical bounding box of the actor quad
    lx0 = px_x - anch_x * px_w
    ly0 = px_y - anch_y * px_h
    vx0, vy0, vx1, vy1 = map_logical_rect_to_vp([lx0, ly0, px_w, px_h], logical_w, logical_h, vp_w, vp_h, canvas_rect)
    bw, bh = max(1, vx1 - vx0), max(1, vy1 - vy0)

    oid_vp = map_logical_array_to_vp(l3_oid, vp_w, vp_h, canvas_rect, nearest=True, fill_val=0)
    occ_ids = [int(v) for v in (spawn_cfg.get("occluderObjectIds") or [])]

    # Build exact sprite alpha silhouette from the loaded sheet
    char_mask_local = np.zeros((bh, bw), dtype=bool)
    rgba = sheet_info.get("rgba")
    if rgba is not None:
        cols = sheet_info["cols"]
        rows = sheet_info["rows"]
        cell_w = rgba.shape[1] // cols
        cell_h = rgba.shape[0] // rows
        col_i = max(0, min(cols - 1, frame_idx))
        row_i = resolve_variant_row(sheet_info, spawn_cfg.get("variant"))
        cell_a = rgba[row_i * cell_h : (row_i + 1) * cell_h, col_i * cell_w : (col_i + 1) * cell_w, 3]
        # Exclude very bottom foot shadow zone (keep v in [0.06, 0.90])
        cell_a_body = cell_a.copy()
        cell_a_body[int(cell_h * 0.90) :, :] = 0
        # Check both unflipped and horizontally flipped masks against rendered frame edge energy
        m_a = cv2.resize(cell_a_body, (bw, bh), interpolation=cv2.INTER_LINEAR) >= 165
        m_b = m_a[:, ::-1]
        # Use union-intersection safety: pick orientation with stronger contrast vs border or intersection fallback
        patch_y = to_luma_709(frame_rgb[vy0:vy1, vx0:vx1])
        bg_med = float(np.median(patch_y[~(m_a | m_b)])) if np.any(~(m_a | m_b)) else float(np.median(patch_y))
        score_a = float(np.mean(np.abs(patch_y[m_a] - bg_med))) if np.any(m_a) else -1.0
        score_b = float(np.mean(np.abs(patch_y[m_b] - bg_med))) if np.any(m_b) else -1.0
        char_mask_local = m_a if score_a >= score_b else m_b
    else:
        # Geometric torso fallback if sheet missing
        char_mask_local[int(bh * 0.12) : int(bh * 0.85), int(bw * 0.25) : int(bw * 0.75)] = True

    if occ_ids:
        sub_oid = oid_vp[vy0:vy1, vx0:vx1]
        char_mask_local &= ~np.isin(sub_oid, occ_ids)

    char_mask_full = np.zeros((vp_h, vp_w), dtype=bool)
    char_mask_full[vy0:vy1, vx0:vx1] = char_mask_local

    # Sample adjacent walkable ground strictly along the porter's 3D route (24..72 logical px away from feet!)
    # Exclude ONLY the dilated character alpha silhouette (not the empty transparent margins of the sprite quad!)
    gnd_mask_full = np.zeros((vp_h, vp_w), dtype=bool)
    actor_excl = cv2.dilate(char_mask_full.astype(np.uint8), np.ones((15, 15), np.uint8), iterations=1) > 0

    # Candidate route points around the porter's foot position
    gnd_boxes: List[Tuple[int, int, int, int]] = []
    for step_dir in (-1, 1):
        for off in range(1, len(route_points)):
            j = r_idx + step_dir * off
            if j < 0 or j >= len(route_points):
                break
            qx, qy = float(route_points[j]["px"][0]), float(route_points[j]["px"][1])
            dist = math.hypot(qx - px_x, qy - px_y)
            if 24.0 <= dist <= 72.0:
                gx0, gy0, gx1, gy1 = map_logical_rect_to_vp(
                    [qx - 16.0, qy - 8.0, 32.0, 16.0], logical_w, logical_h, vp_w, vp_h, canvas_rect
                )
                gnd_mask_full[gy0:gy1, gx0:gx1] = True
                gnd_boxes.append((gx0, gy0, gx1, gy1))
                break

    # Exclude actor silhouette, water (ID=2), sky (ID=0), fire braziers (ID=12), ship (16,17,18), lantern (19)
    invalid_gnd_ids = [0, 2, 12, 16, 17, 18, 19]
    gnd_mask_full &= (~actor_excl) & (~np.isin(oid_vp, invalid_gnd_ids))

    # Fallback if route ends near edge: sample directly left/right of feet on walkable IDs
    if int(gnd_mask_full.sum()) < 80:
        for dx_sign in (-1.0, 1.0):
            gx0, gy0, gx1, gy1 = map_logical_rect_to_vp(
                [px_x + dx_sign * max(px_w * 0.45, 28.0) - 16.0, px_y - 8.0, 32.0, 16.0],
                logical_w, logical_h, vp_w, vp_h, canvas_rect,
            )
            gnd_mask_full[gy0:gy1, gx0:gx1] = True
            gnd_boxes.append((gx0, gy0, gx1, gy1))
        gnd_mask_full &= (~actor_excl) & (~np.isin(oid_vp, invalid_gnd_ids))

    luma = to_luma_709(frame_rgb)
    c_cnt = int(char_mask_full.sum())
    g_cnt = int(gnd_mask_full.sum())
    if c_cnt < 10 or g_cnt < 10:
        return {
            "actorId": actor_diag.get("id"),
            "routeId": spawn_cfg.get("routeId"),
            "charPixels": c_cnt,
            "groundPixels": g_cnt,
            "charLuma": None,
            "groundLuma": None,
            "relDeltaPct": None,
            "passed": False,
            "charRectVp": [vx0, vy0, vx1, vy1],
            "groundRectsVp": [list(b) for b in gnd_boxes],
        }

    char_luma = float(luma[char_mask_full].mean())
    gnd_luma = float(luma[gnd_mask_full].mean())
    rel_delta = (char_luma - gnd_luma) / max(gnd_luma, 1e-3) * 100.0
    passed = -18.0 <= rel_delta <= 15.0

    # Compute union ground bbox for clean board annotation
    gys, gxs = np.where(gnd_mask_full)
    g_bbox = [int(gxs.min()), int(gys.min()), int(gxs.max()), int(gys.max())]

    return {
        "actorId": actor_diag.get("id"),
        "routeId": spawn_cfg.get("routeId"),
        "paused": bool(actor_diag.get("paused", False)),
        "frame": frame_idx,
        "logicalFootPx": [round(px_x, 1), round(px_y, 1)],
        "charPixels": c_cnt,
        "groundPixels": g_cnt,
        "charLuma": round(char_luma, 3),
        "groundLuma": round(gnd_luma, 3),
        "relDeltaPct": round(rel_delta, 2),
        "targetRangePct": [-18.0, 15.0],
        "passed": passed,
        "charRectVp": [vx0, vy0, vx1, vy1],
        "groundBboxVp": g_bbox,
        "groundRectsVp": [list(b) for b in gnd_boxes],
    }


# =============================================================================
# Playwright Live & Offline Execution Pipeline (Gates 1 - 6)
# =============================================================================
def _flush_and_shot(page: Any, out_path: Path, render_now: bool = True) -> np.ndarray:
    if render_now:
        page.evaluate("() => { if (window.__wb2Lab) window.__wb2Lab.renderNow(); }")
    page.evaluate("() => window.__qaAudit ? window.__qaAudit.flushFrames(2) : Promise.resolve()")
    page.screenshot(path=str(out_path), full_page=False, animations="allow", timeout=120000)
    return load_rgb(out_path)


def _set_range_value(page: Any, selector: str, value: float) -> None:
    page.evaluate(
        """([sel, val]) => {
            const el = document.querySelector(sel);
            if (!el) throw new Error('Missing range element: ' + sel);
            el.value = String(val);
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        [selector, float(value)],
    )


def run_browser_qa_session(
    url: str,
    manifest: Dict[str, Any],
    manifest_dir: Path,
    actor_sheets: Dict[str, Dict[str, Any]],
    l2_oid: np.ndarray,
    l3_oid: np.ndarray,
    l3_walk_data: Dict[str, Any],
    frames_dir: Path,
    viewport_w: int = 1280,
    viewport_h: int = 720,
) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright

    logical_w, logical_h = [int(v) for v in manifest.get("logicalResolution", [1344, 756])]
    console_errors: List[Dict[str, Any]] = []
    console_warnings: List[Dict[str, Any]] = []
    page_errors: List[str] = []
    http_errors: List[Dict[str, Any]] = []
    request_failed: List[Dict[str, Any]] = []
    external_audio_requests: List[str] = []
    load_console_warnings: List[Dict[str, Any]] = []

    data: Dict[str, Any] = {
        "frames": {},
        "gate1": {},
        "gate2": {},
        "gate3": {},
        "gate4": {},
        "gate5": {},
        "gate6": {},
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        context = browser.new_context(
            viewport={"width": viewport_w, "height": viewport_h},
            device_scale_factor=1.0,
        )
        page = context.new_page()
        page.add_init_script(AUDIT_INIT_JS)

        is_boot_phase = [True]

        def on_console(msg: Any) -> None:
            mtype = msg.type
            if mtype == "error":
                loc = msg.location or {}
                console_errors.append({"text": msg.text, "url": loc.get("url", ""), "line": loc.get("lineNumber")})
            elif mtype == "warning":
                entry = {"text": msg.text}
                console_warnings.append(entry)
                if is_boot_phase[0]:
                    load_console_warnings.append(entry)

        def on_pageerror(err: Any) -> None:
            page_errors.append(str(err))

        def on_request(req: Any) -> None:
            if AUDIO_EXT_RE.search(req.url):
                external_audio_requests.append(req.url)

        def on_response(resp: Any) -> None:
            if resp.status >= 400:
                if resp.url.endswith("/favicon.ico"):
                    return
                http_errors.append({"url": resp.url, "status": resp.status, "statusText": resp.status_text})

        def on_requestfailed(req: Any) -> None:
            if req.url.endswith("/favicon.ico"):
                return
            request_failed.append({"url": req.url, "method": req.method, "failure": str(req.failure)})

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("request", on_request)
        page.on("response", on_response)
        page.on("requestfailed", on_requestfailed)

        # =====================================================================
        # GATE 1: Initial Load, Zero-Overflow HUD, 800ms rAF Audit, Click ALL Controls
        # =====================================================================
        print("[QA] Gate 1: Loading flagship page & running 800ms rAF + HUD + controls audit...")
        page.goto(url, wait_until="load", timeout=60000)
        page.wait_for_function("() => Boolean(window.__wb2Lab && window.__wb2Lab.isReady())", timeout=60000)
        page.wait_for_timeout(450)
        is_boot_phase[0] = False

        # Capture initial full-HUD 1280x720 screenshot
        p_hud_init = frames_dir / "g1_hud_initial.png"
        _flush_and_shot(page, p_hud_init, render_now=False)
        data["frames"]["hudInitial"] = str(p_hud_init)

        # HUD Zero-Overflow Check directly in DOM (1280x720)
        hud_overflow = page.evaluate("""() => {
            const hud = document.getElementById('hudPanel');
            const hudScrollH = hud ? hud.scrollHeight : 0;
            const hudClientH = hud ? hud.clientHeight : 0;
            const docScrollH = document.documentElement.scrollHeight;
            const innerH = window.innerHeight;
            const innerW = window.innerWidth;
            const labCheck = window.__wb2Lab && window.__wb2Lab.getHudOverflow ? window.__wb2Lab.getHudOverflow() : null;
            return {
                viewport: [innerW, innerH],
                hudScrollH,
                hudClientH,
                hudOverflowY: Math.max(0, hudScrollH - hudClientH),
                docScrollH,
                innerH,
                docOverflowY: Math.max(0, docScrollH - innerH),
                ok: (hudScrollH <= hudClientH) && (docScrollH <= innerH),
                labCheck,
            };
        }""")

        # Steady-state live 800ms rAF & WebGL2 audit BEFORE touching controls or freezing
        page.evaluate("() => window.__qaAudit && window.__qaAudit.startWindow()")
        page.wait_for_timeout(800)
        raf_audit = page.evaluate("() => window.__qaAudit ? window.__qaAudit.endWindow() : {}") or {}
        init_diag = page.evaluate("() => window.__wb2Lab.getDiagnostics()")

        # Click EVERY interactive UI control in the HUD
        controls_log: List[Dict[str, Any]] = []

        def record_ctrl(name: str, ok: bool, detail: str = "") -> None:
            controls_log.append({"control": name, "passed": bool(ok), "detail": detail})

        # 1a. Live hd2k Layer L2 -> L3 transition, then test 756p switch before bulk HUD sweep so SwiftShader stays snappy
        page.click("#btnLayerL3", timeout=45000)
        page.wait_for_function("() => window.__wb2Lab.getState().layer === 'L3' && !window.__wb2Lab.getState().transitioning", timeout=35000)
        st = page.evaluate("() => window.__wb2Lab.getState()")
        record_ctrl("layer_L3", st["layer"] == "L3", f"layer={st['layer']}")

        # 1b. Resolution 2.7K -> 756p (keeps remaining 30+ live UI clicks responsive under software SwiftShader)
        page.click("#btnRes756", timeout=45000)
        page.wait_for_timeout(80)
        st = page.evaluate("() => window.__wb2Lab.getState()")
        record_ctrl("res_sd756", st["resMode"] == "sd756", f"resMode={st['resMode']}")

        page.click("#btnLayerL2", timeout=45000)
        page.wait_for_function("() => window.__wb2Lab.getState().layer === 'L2' && !window.__wb2Lab.getState().transitioning", timeout=35000)
        st = page.evaluate("() => window.__wb2Lab.getState()")
        record_ctrl("layer_L2", st["layer"] == "L2", f"layer={st['layer']}")

        page.click("#btnRes2k", timeout=45000)
        page.wait_for_timeout(80)
        st = page.evaluate("() => window.__wb2Lab.getState()")
        record_ctrl("res_hd2k", st["resMode"] == "hd2k", f"resMode={st['resMode']}")
        # Use 756p during remaining rapid UI button clicks (we freeze & restore hd2k right after Gate 1 clicks)
        page.evaluate("() => window.__wb2Lab.setResMode('sd756')")
        page.wait_for_timeout(60)

        # 1c. Stage 0 / 1 / 2 + ALL zone mini pills
        for s_val in (0, 1, 2):
            page.click(f'button[data-all-stage="{s_val}"]')
            page.wait_for_timeout(50)
            zs = page.evaluate("() => window.__wb2Lab.getState().zoneStages")
            vals = list(zs.values())
            if s_val == 0:
                ok_s = all(v == 0 for v in vals)
            elif s_val == 1:
                ok_s = any(v == 1 for v in vals) and all(v <= 1 for v in vals)
            else:
                ok_s = all(v == 2 for v in vals)
            record_ctrl(f"all_stage_{s_val}", ok_s, f"zoneStages={zs}")

        zone_ids = page.evaluate("() => Array.from(document.querySelectorAll('#zoneMiniGrid button.zone-pill')).map(b => b.dataset.zoneId)")
        for zid in zone_ids:
            before_s = page.evaluate("(id) => window.__wb2Lab.getState().zoneStages[id]", zid)
            page.click(f'#zoneMiniGrid button.zone-pill[data-zone-id="{zid}"]')
            page.wait_for_timeout(40)
            after_s = page.evaluate("(id) => window.__wb2Lab.getState().zoneStages[id]", zid)
            record_ctrl(f"zone_pill_{zid}", after_s != before_s, f"{before_s}->{after_s}")
        # Restore all stages to 2
        page.click('button[data-all-stage="2"]')
        page.wait_for_timeout(60)

        # 1d. Time presets + slider (also verify clock never formats :60)
        preset_hours = page.evaluate("() => Array.from(document.querySelectorAll('#timePresets button[data-hour]')).map(b => b.dataset.hour)")
        for ph in preset_hours:
            page.click(f'#timePresets button[data-hour="{ph}"]')
            page.wait_for_timeout(35)
            h_res = page.evaluate("() => ({ h: window.__wb2Lab.getState().hour, txt: document.getElementById('hourVal').textContent })")
            ok_h = abs(float(h_res["h"]) - float(ph)) < 0.05 and (":60" not in h_res["txt"])
            record_ctrl(f"time_preset_{ph}", ok_h, f"hour={h_res['h']} label={h_res['txt']}")

        _set_range_value(page, "#hourSlider", 14.25)
        page.wait_for_timeout(40)
        h_sl = page.evaluate("() => ({ h: window.__wb2Lab.getState().hour, txt: document.getElementById('hourVal').textContent })")
        record_ctrl("hour_slider", abs(float(h_sl["h"]) - 14.25) < 0.1 and h_sl["txt"] == "14:15", f"hour={h_sl['h']} label={h_sl['txt']}")

        # 1e. Dynamic Shadow toggle OFF -> ON
        page.click("#btnShadows")
        page.wait_for_timeout(35)
        sh_off = page.evaluate("() => window.__wb2Lab.getState().shadowsEnabled")
        page.click("#btnShadows")
        page.wait_for_timeout(35)
        sh_on = page.evaluate("() => window.__wb2Lab.getState().shadowsEnabled")
        record_ctrl("shadows_toggle", (sh_off is False) and (sh_on is True), f"off={sh_off}, on={sh_on}")

        # 1f. Object-ID toggle + REAL canvas click on landmark hotzone (verify readout != 'undefined')
        page.click("#btnOidOverlay")
        page.wait_for_timeout(50)
        oid_on = page.evaluate("() => window.__wb2Lab.getState().objectIdOverlay")
        hot_pick = find_best_interior_pixel(l2_oid, [9, 10, 8, 13, 6, 7])
        canvas_box = page.evaluate("() => { const c = document.querySelector('#stageMount canvas'); const r = c.getBoundingClientRect(); return {x:r.x, y:r.y, width:r.width, height:r.height}; }")
        hotzone_text = ""
        hotzone_id_picked = 0
        if hot_pick is not None:
            hlx, hly, expect_oid = hot_pick
            sc_h, ox_h, oy_h = logical_to_viewport_transform(logical_w, logical_h, canvas_box)
            cx_click = ox_h + (hlx + 0.5) * sc_h
            cy_click = oy_h + (hly + 0.5) * sc_h
            page.mouse.move(cx_click, cy_click)
            page.mouse.click(cx_click, cy_click)
            page.wait_for_timeout(80)
            hz_info = page.evaluate("() => ({ txt: document.getElementById('hotzoneReadout').textContent, selId: window.__wb2Lab.getState().selectedId })")
            hotzone_text = str(hz_info["txt"] or "")
            hotzone_id_picked = int(hz_info["selId"] or 0)
            # Click again to deselect cleanly, then clear hoverId via sky corner
            page.mouse.click(cx_click, cy_click)
            page.mouse.move(1, 1)
            page.evaluate("() => { window.__wb2Lab.hoverCanvasUV(0.01, 0.01); if (window.__wb2Lab.getState().selectedId !== 0) window.__wb2Lab.clickCanvasUV(0.01, 0.01); }")
            page.wait_for_timeout(40)
        hotzone_ok = (
            oid_on is True
            and hotzone_id_picked > 0
            and "[ID " in hotzone_text
            and ("undefined" not in hotzone_text.lower())
            and ("nan" not in hotzone_text.lower())
        )
        record_ctrl("oid_overlay_and_hotzone_click", hotzone_ok, f"pickedId={hotzone_id_picked} text={hotzone_text!r}")
        page.click("#btnOidOverlay")
        page.wait_for_timeout(40)
        oid_off = page.evaluate("() => window.__wb2Lab.getState().objectIdOverlay")
        record_ctrl("oid_overlay_off", oid_off is False, f"oid={oid_off}")

        # 1g. Walk Paths toggle ON -> OFF
        page.click("#btnWalkPaths")
        page.wait_for_timeout(40)
        wp_on = page.evaluate("() => window.__wb2Lab.getState().walkPathsOverlay")
        page.click("#btnWalkPaths")
        page.wait_for_timeout(40)
        wp_off = page.evaluate("() => window.__wb2Lab.getState().walkPathsOverlay")
        record_ctrl("walk_paths_toggle", (wp_on is True) and (wp_off is False), f"on={wp_on}, off={wp_off}")

        # 1h. All 5 Weathers + Wind slider + Lightning button
        for w_name in ("rain", "storm", "snow", "autumn", "clear"):
            page.click(f'#weatherBtns button[data-weather="{w_name}"]')
            page.wait_for_timeout(35)
            cur_w = page.evaluate("() => window.__wb2Lab.getState().weather")
            record_ctrl(f"weather_{w_name}", cur_w == w_name, f"weather={cur_w}")

        _set_range_value(page, "#windSlider", 0.85)
        page.wait_for_timeout(35)
        cur_wind = page.evaluate("() => window.__wb2Lab.getState().wind")
        record_ctrl("wind_slider", abs(float(cur_wind) - 0.85) < 0.02, f"wind={cur_wind}")

        page.click("#btnLightning")
        lt_val = page.evaluate("() => window.__wb2Lab.getState().lightningFlash")
        record_ctrl("btn_lightning", float(lt_val) > 0.05, f"lightningFlash={lt_val}")

        # 1i. Ceremonies
        for ev_name in ("raid", "festival", "wonder", "none"):
            page.click(f'#eventBtns button[data-event="{ev_name}"]')
            page.wait_for_timeout(40)
            cur_ev = page.evaluate("() => window.__wb2Lab.getState().event")
            record_ctrl(f"ceremony_{ev_name}", cur_ev == ev_name, f"event={cur_ev}")

        # 1j. M3 Reflection toggle + RT scale buttons (0.50x / 0.75x / 1.00x) + GPU Bench button
        page.click("#btnReflToggle")
        page.wait_for_timeout(40)
        rf_off = page.evaluate("() => window.__wb2Lab.getState().reflectionEnabled")
        page.click("#btnReflToggle")
        page.wait_for_timeout(40)
        rf_on = page.evaluate("() => window.__wb2Lab.getState().reflectionEnabled")
        record_ctrl("refl_toggle", (rf_off is False) and (rf_on is True), f"off={rf_off}, on={rf_on}")

        for sc_val in ("0.5", "1.0", "0.75"):
            page.click(f'button[data-refl-scale="{sc_val}"]')
            page.wait_for_timeout(40)
            cur_sc = page.evaluate("() => window.__wb2Lab.getState().reflectionScale")
            record_ctrl(f"refl_scale_{sc_val}", abs(float(cur_sc) - float(sc_val)) < 0.02, f"scale={cur_sc}")

        page.click("#btnReflBench")
        page.wait_for_timeout(80)
        bench_ui = page.evaluate("""() => ({
            txt: document.getElementById('reflBenchReadout').textContent,
            diagRefl: window.__wb2Lab.getDiagnostics().reflection,
        })""")
        bench_ok = (
            "MB" in str(bench_ui["txt"])
            and "ms" in str(bench_ui["txt"])
            and "NaN" not in str(bench_ui["txt"])
            and "undefined" not in str(bench_ui["txt"]).lower()
        )
        record_ctrl("refl_bench_btn", bench_ok, f"readout={bench_ui['txt']!r}")

        # 1k. M4 Audio mute/unmute button + live auto-suspend check (also used for Gate 5!)
        audio_init_st = page.evaluate("() => window.__wb2Lab.getAudioEngine() ? window.__wb2Lab.getAudioEngine().getState() : null")
        page.click("#btnAudioMute")
        page.wait_for_timeout(180)
        audio_unmuted_st = page.evaluate("() => window.__wb2Lab.getAudioEngine() ? window.__wb2Lab.getAudioEngine().getState() : null")
        _set_range_value(page, "#volSlider", 0.64)
        page.wait_for_timeout(40)
        vol_txt = page.evaluate("() => document.getElementById('volVal').textContent")
        page.click("#btnAudioMute")
        page.wait_for_timeout(240)
        audio_suspended_st = page.evaluate("() => window.__wb2Lab.getAudioEngine() ? window.__wb2Lab.getAudioEngine().getState() : null")

        audio_btn_ok = (
            audio_unmuted_st is not None
            and audio_unmuted_st.get("muted") is False
            and audio_unmuted_st.get("contextState") == "running"
            and audio_suspended_st is not None
            and audio_suspended_st.get("muted") is True
            and audio_suspended_st.get("contextState") == "suspended"
        )
        record_ctrl("audio_mute_unmute_suspend", audio_btn_ok,
                    f"unmuted={audio_unmuted_st and audio_unmuted_st.get('contextState')}, afterMute220ms={audio_suspended_st and audio_suspended_st.get('contextState')}")
        record_ctrl("audio_vol_slider", vol_txt == "64%", f"volVal={vol_txt}")

        # 1l. Reset Camera + HUD Collapse / Expand
        page.click("#btnResetCam")
        page.click("#btnHudCollapse")
        page.wait_for_timeout(40)
        hud_col_ok = page.evaluate("() => document.body.classList.contains('hud-collapsed')")
        page.click("#hudExpandBtn")
        page.wait_for_timeout(40)
        hud_exp_ok = page.evaluate("() => !document.body.classList.contains('hud-collapsed')")
        record_ctrl("hud_collapse_expand_reset", bool(hud_col_ok and hud_exp_ok), f"collapsed={hud_col_ok}, expanded={hud_exp_ok}")

        data["gate1"] = {
            "hudOverflow": hud_overflow,
            "rafAudit": raf_audit,
            "initDiagnostics": init_diag,
            "controls": controls_log,
            "hotzoneReadout": hotzone_text,
            "hotzonePickedId": hotzone_id_picked,
            "audioInitState": audio_init_st,
            "audioUnmutedState": audio_unmuted_st,
            "audioSuspendedState": audio_suspended_st,
        }

        # =====================================================================
        # SWITCH TO PURE UNOBSTRUCTED 1280x720 CANVAS MODE FOR SCENE GATES 2-6
        # =====================================================================
        page.mouse.move(1, 1)
        page.evaluate("""() => {
            window.__wb2Lab.setHudCollapsed(true);
            const b = document.getElementById('canvasBadge');
            const e = document.getElementById('hudExpandBtn');
            if (b) b.style.visibility = 'hidden';
            if (e) e.style.visibility = 'hidden';
            window.__wb2Lab.setCaptureFreeze(true);
            window.__wb2Lab.resetCamera();
            window.__wb2Lab.setLayer('L2', true);
            window.__wb2Lab.hoverCanvasUV(0.01, 0.01);
            if (window.__wb2Lab.getState().selectedId !== 0) window.__wb2Lab.clickCanvasUV(0.01, 0.01);
            window.__wb2Lab.setResMode('hd2k');
            window.__wb2Lab.setAllStages(2, { instant: true });
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.setEvent('none', { instant: true });
            window.__wb2Lab.setWind(0.45);
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setDofEnabled(true);
            window.__wb2Lab.setObjectIdOverlay(false);
            window.__wb2Lab.setWalkPathsOverlay(false);
            window.__wb2Lab.setRigidityTestMode(false);
            window.__wb2Lab.clearAnimPhase();
            window.__wb2Lab.stepFrames(2, 0.25); // ensure any Gate 1 lightning flash decayed to 0
            window.__wb2Lab.renderNow();
        }""")
        page.wait_for_timeout(80)
        pure_canvas_rect = page.evaluate(
            "() => { const c = document.querySelector('#stageMount canvas'); const r = c.getBoundingClientRect(); return {x:r.x, y:r.y, width:r.width, height:r.height}; }"
        )
        data["pureCanvasRect"] = pure_canvas_rect

        # =====================================================================
        # GATE 2: M1 v2 Sun Sweep, Live Sky Leakage, Alignment & Walkers + Idle Pause
        # =====================================================================
        print("[QA] Gate 2: Capturing L2 6-frame sun sweep, sky shadow diff, alignment & walker pause audit...")
        sun_hours = [
            ("0615", 6.25),
            ("0930", 9.5),
            ("1230", 12.5),
            ("1530", 15.5),
            ("1815", 18.25),
        ]
        sun_sweep_info: Dict[str, Any] = {}
        page.evaluate("() => { window.__wb2Lab.setAnimPhase(0.5); window.__wb2Lab.setShadowsEnabled(true); }")
        for label, hr in sun_hours:
            page.evaluate("(h) => { window.__wb2Lab.setHour(h); window.__wb2Lab.renderNow(); }", hr)
            diag_sun = page.evaluate("() => window.__wb2Lab.getDiagnostics().sun")
            fp = frames_dir / f"g2_l2_sun_{label}.png"
            _flush_and_shot(page, fp, render_now=False)
            data["frames"][f"l2Sun_{label}"] = str(fp)
            sun_sweep_info[label] = diag_sun

        # Live sky leakage check at 09:30 (shadows ON vs OFF, same frozen animPhase)
        page.evaluate("""() => {
            window.__wb2Lab.setHour(9.5);
            window.__wb2Lab.setDofEnabled(false);
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.renderNow();
        }""")
        p_sh_on = frames_dir / "g2_l2_0930_sh_on.png"
        _flush_and_shot(page, p_sh_on, render_now=False)
        page.evaluate("() => { window.__wb2Lab.setShadowsEnabled(false); window.__wb2Lab.renderNow(); }")
        p_sh_off = frames_dir / "g2_l2_0930_sh_off.png"
        _flush_and_shot(page, p_sh_off, render_now=False)
        data["frames"]["l2_0930_shOn"] = str(p_sh_on)
        data["frames"]["l2_0930_shOff"] = str(p_sh_off)

        # Neutral L2 S2 capture for Object-ID contour alignment
        page.evaluate("""() => {
            window.__wb2Lab.setHour(12.5);
            window.__wb2Lab.setShadowsEnabled(false);
            window.__wb2Lab.setDofEnabled(false);
            window.__wb2Lab.renderNow();
        }""")
        p_l2_align = frames_dir / "g2_l2_align_ref.png"
        _flush_and_shot(page, p_l2_align, render_now=False)
        data["frames"]["l2AlignRef"] = str(p_l2_align)

        # Live Actor Idle Pause Audit (L2 + L3) & Walker 300% Crops
        page.evaluate("""() => {
            window.__wb2Lab.clearAnimPhase();
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setDofEnabled(true);
            window.__wb2Lab.setHour(11.0);
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.setAllStages(2, { instant: true });
        }""")

        pause_audit: Dict[str, Any] = {
            "pausedObservations": 0,
            "movingObservations": 0,
            "idleFrameViolations": [],
            "pauseDriftViolations": [],
            "l2ActorsSnapshot": [],
            "l3ActorsSnapshot": [],
            "pausedExample": None,
        }

        for layer_name in ("L2", "L3"):
            page.evaluate("(ly) => { window.__wb2Lab.setLayer(ly, true); window.__wb2Lab.renderNow(); }", layer_name)
            spawns_list = manifest.get(layer_name.lower(), {}).get("actorSpawns") or []
            spawn_by_id = {sp.get("id", f"actor_{i}"): sp for i, sp in enumerate(spawns_list)}
            prev_paused_pos: Dict[str, Tuple[float, float]] = {}

            # Capture daylight walk-paths overlay frame once + clean walker frame once
            best_frame_captured = False
            paused_crop_captured = False
            for step_i in range(65):
                page.evaluate("() => window.__wb2Lab.stepFrames(1, 0.25, true)")
                act_list = page.evaluate("() => window.__wb2Lab.getDiagnostics().actors.active") or []
                vis_actors = [a for a in act_list if a.get("visible") and a.get("px")]

                for a in vis_actors:
                    aid = a["id"]
                    sp = spawn_by_id.get(aid, {})
                    s_info = actor_sheets.get(sp.get("sheet", ""), {})
                    idle_frames = s_info.get("idleFrames", [0])
                    is_paused = bool(a.get("paused"))
                    fr = int(a.get("frame", -1))
                    ax, ay = float(a["px"][0]), float(a["px"][1])

                    if is_paused:
                        pause_audit["pausedObservations"] += 1
                        if fr not in idle_frames:
                            pause_audit["idleFrameViolations"].append({
                                "layer": layer_name, "step": step_i, "actorId": aid,
                                "frame": fr, "idleFrames": idle_frames,
                            })
                        if aid in prev_paused_pos:
                            px0, py0 = prev_paused_pos[aid]
                            drift = math.hypot(ax - px0, ay - py0)
                            if drift > 0.15:
                                pause_audit["pauseDriftViolations"].append({
                                    "layer": layer_name, "step": step_i, "actorId": aid, "driftPx": round(drift, 3),
                                })
                        prev_paused_pos[aid] = (ax, ay)
                        prefer_crop = (sp.get("routeId") in ("dockMain", "dockUpper", "bridgeRoad"))
                        already_preferred = bool((pause_audit.get("pausedExample") or {}).get("preferred"))
                        if ((not paused_crop_captured) or (prefer_crop and not already_preferred)) and layer_name == "L3" and 120 < ax < logical_w - 120 and 120 < ay < logical_h - 80:
                            page.evaluate("() => window.__wb2Lab.renderNow()")
                            fp_p = frames_dir / "g2_l3_walker_paused.png"
                            _flush_and_shot(page, fp_p, render_now=False)
                            data["frames"]["l3WalkerPaused"] = str(fp_p)
                            pause_audit["pausedExample"] = {
                                "layer": layer_name, "actorId": aid, "role": a.get("role"),
                                "routeId": sp.get("routeId"), "frame": fr, "idleFrames": idle_frames,
                                "px": [ax, ay], "preferred": prefer_crop,
                            }
                            paused_crop_captured = True
                    else:
                        pause_audit["movingObservations"] += 1
                        prev_paused_pos.pop(aid, None)

                # Capture clean daylight walkers + walk-paths overlay around step 8 when actors are nicely distributed
                if (not best_frame_captured) and step_i >= 8 and len(vis_actors) >= 2:
                    page.evaluate("() => window.__wb2Lab.renderNow()")
                    fp_w = frames_dir / f"g2_{layer_name.lower()}_walkers.png"
                    _flush_and_shot(page, fp_w, render_now=False)
                    data["frames"][f"{layer_name.lower()}Walkers"] = str(fp_w)
                    pause_audit[f"{layer_name.lower()}ActorsSnapshot"] = vis_actors

                    page.evaluate("() => { window.__wb2Lab.setWalkPathsOverlay(true); window.__wb2Lab.renderNow(); }")
                    fp_wp = frames_dir / f"g2_{layer_name.lower()}_walkpaths.png"
                    _flush_and_shot(page, fp_wp, render_now=False)
                    data["frames"][f"{layer_name.lower()}WalkPaths"] = str(fp_wp)
                    page.evaluate("() => window.__wb2Lab.setWalkPathsOverlay(false)")
                    best_frame_captured = True

        data["gate2"] = {
            "sunSweep": sun_sweep_info,
            "pauseAudit": pause_audit,
        }

        # =====================================================================
        # GATE 3: M2 v2 Rigid Hardwood + Pure Cloth (10x Exterior Diff === 0.0)
        # =====================================================================
        print("[QA] Gate 3: Capturing L3 M2 v2 rigidity & multi-phase gale cloth frames...")
        page.evaluate("""() => {
            window.__wb2Lab.setLayer('L3', true);
            window.__wb2Lab.setResMode('hd2k');
            window.__wb2Lab.setHour(12.5);
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.setEvent('none', { instant: true });
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setReflectionEnabled(true);
            window.__wb2Lab.setWind(1.0);
            window.__wb2Lab.setRigidityTestMode(true);
            window.__wb2Lab.setAnimPhase(0.0);
            window.__wb2Lab.renderNow();
        }""")
        ship_diag_a = page.evaluate("() => window.__wb2Lab.getDiagnostics().shipRig")

        m2_phases = [("000", 0.0), ("055", 0.55), ("115", 1.15), ("175", 1.75)]
        m2_phase_diags: Dict[str, Any] = {}
        for ptag, pval in m2_phases:
            page.evaluate("(ph) => { window.__wb2Lab.setAnimPhase(ph); window.__wb2Lab.renderNow(); }", pval)
            m2_phase_diags[ptag] = page.evaluate("() => window.__wb2Lab.getDiagnostics().shipRig")
            fp_m2 = frames_dir / f"g3_m2_phase_{ptag}.png"
            _flush_and_shot(page, fp_m2, render_now=False)
            data["frames"][f"m2Phase_{ptag}"] = str(fp_m2)

        # Also capture neutral L3 alignment reference (shadows OFF, reflection OFF, rigid phase 0.0)
        page.evaluate("""() => {
            window.__wb2Lab.setAnimPhase(0.0);
            window.__wb2Lab.setShadowsEnabled(false);
            window.__wb2Lab.setReflectionEnabled(false);
            window.__wb2Lab.renderNow();
        }""")
        p_l3_align = frames_dir / "g2_l3_align_ref.png"
        _flush_and_shot(page, p_l3_align, render_now=False)
        data["frames"]["l3AlignRef"] = str(p_l3_align)

        page.evaluate("""() => {
            window.__wb2Lab.setRigidityTestMode(false);
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setReflectionEnabled(true);
            window.__wb2Lab.setWind(0.45);
            window.__wb2Lab.clearAnimPhase();
        }""")
        data["gate3"] = {
            "shipRigDiagA": ship_diag_a,
            "phaseDiags": m2_phase_diags,
        }

        # =====================================================================
        # GATE 4: M3 v2 GPU Real-Time Water Reflection + Lightning Z-Order + Bench
        # =====================================================================
        print("[QA] Gate 4: Capturing L3 M3 water reflections (Noon/Dusk/Night/Storm+Lightning) & GPU bench...")
        page.evaluate("""() => {
            window.__wb2Lab.setLayer('L3', true);
            window.__wb2Lab.setResMode('hd2k');
            window.__wb2Lab.setEvent('none', { instant: true });
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setDofEnabled(true);
            window.__wb2Lab.setReflectionScale(0.75);
            window.__wb2Lab.setAnimPhase(0.8);
            window.__wb2Lab.stepFrames(2, 0.25); // decay any lightning
        }""")

        m3_scenes = [
            ("noon", 12.5, "clear", 0.45),
            ("dusk", 18.25, "clear", 0.50),
            ("night", 22.5, "clear", 0.40),
        ]
        for stag, hr, wt, wd in m3_scenes:
            page.evaluate(
                "([h, w, wd]) => { window.__wb2Lab.setHour(h); window.__wb2Lab.setWeather(w, true); window.__wb2Lab.setWind(wd); window.__wb2Lab.setAnimPhase(0.8); }",
                [hr, wt, wd],
            )
            page.evaluate("() => { window.__wb2Lab.setReflectionEnabled(false); window.__wb2Lab.renderNow(); }")
            fp_off = frames_dir / f"g4_l3_{stag}_refl_off.png"
            _flush_and_shot(page, fp_off, render_now=False)
            data["frames"][f"m3_{stag}_off"] = str(fp_off)

            page.evaluate("() => { window.__wb2Lab.setReflectionEnabled(true); window.__wb2Lab.renderNow(); }")
            fp_on = frames_dir / f"g4_l3_{stag}_refl_on.png"
            _flush_and_shot(page, fp_on, render_now=False)
            data["frames"][f"m3_{stag}_on"] = str(fp_on)

        # Storm + Lightning (decay flash in 'clear' first so storm auto-timer cannot fire during OFF capture!)
        page.evaluate("""() => {
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.stepFrames(2, 0.25);
            window.__wb2Lab.setHour(22.5);
            window.__wb2Lab.setWeather('storm', true);
            window.__wb2Lab.setWind(0.85);
            window.__wb2Lab.setAnimPhase(1.2);
            window.__wb2Lab.setReflectionEnabled(true);
            window.__wb2Lab.renderNow();
        }""")
        fp_storm_nolt = frames_dir / "g4_l3_storm_no_lightning.png"
        _flush_and_shot(page, fp_storm_nolt, render_now=False)
        data["frames"]["m3_storm_noLt"] = str(fp_storm_nolt)

        # Trigger lightning at x=0.52 (directly behind bridge/ship sky) at the EXACT same frozen raindrop timestamp!
        # (triggerLightning sets _lightningFlash=0.70 & builds bolt tree immediately, isolating pure lightning Z-order diff)
        lt_peak_state = page.evaluate("""() => {
            window.__wb2Lab.triggerLightning(0.70, 0.52);
            window.__wb2Lab.renderNow();
            return window.__wb2Lab.getState();
        }""")
        fp_storm_lt_on = frames_dir / "g4_l3_storm_lt_refl_on.png"
        _flush_and_shot(page, fp_storm_lt_on, render_now=False)
        data["frames"]["m3_storm_on"] = str(fp_storm_lt_on)

        page.evaluate("() => { window.__wb2Lab.setReflectionEnabled(false); window.__wb2Lab.renderNow(); }")
        fp_storm_lt_off = frames_dir / "g4_l3_storm_lt_refl_off.png"
        _flush_and_shot(page, fp_storm_lt_off, render_now=False)
        data["frames"]["m3_storm_off"] = str(fp_storm_lt_off)

        # Run paired GPU reflection benchmark (6 paired ON/OFF frames at logical 1344x756 + 0.75x RT)
        page.evaluate("""() => {
            window.__wb2Lab.setResMode('sd756');
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.setHour(12.5);
            window.__wb2Lab.setReflectionEnabled(true);
            window.__wb2Lab.setReflectionScale(0.75);
            window.__wb2Lab.clearAnimPhase();
        }""")
        refl_bench = page.evaluate("() => window.__wb2Lab.runReflectionBenchmark(6)")
        data["gate4"] = {
            "lightningPeakFlash": float(lt_peak_state.get("lightningFlash", 0.0)),
            "benchmark": refl_bench,
        }

        # =====================================================================
        # GATE 6: LapVar4 (zoom 1x & 2x), DoF Symmetry, Stage Cleanup, Night-Rain Porters
        # =====================================================================
        print("[QA] Gate 6: Running 2.7K sharpness, DoF symmetry, stage cleanup & Night-Rain porter checks...")
        # Compute architectural focusUV from L2 Object-ID (acropolis + wonder + bridge)
        arch_mask = np.isin(l2_oid, [8, 9, 10, 11])
        if np.any(arch_mask):
            ays, axs = np.where(arch_mask)
            focus_u = float(np.clip(np.median(axs) / logical_w, 0.32, 0.68))
            focus_v = float(np.clip(np.median(ays) / logical_h, 0.32, 0.68))
        else:
            focus_u, focus_v = 0.50, 0.48

        page.evaluate("""() => {
            window.__wb2Lab.setLayer('L2', true);
            window.__wb2Lab.setAllStages(2, { instant: true });
            window.__wb2Lab.setHour(12.5);
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.setEvent('none', { instant: true });
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setDofEnabled(true);
            window.__wb2Lab.setAnimPhase(0.5);
            window.__wb2Lab.resetCamera();
        }""")

        # zoom=1.0 hd2k vs sd756 (DoF ON) + DoF OFF
        page.evaluate("() => { window.__wb2Lab.setResMode('hd2k'); window.__wb2Lab.setDofEnabled(true); window.__wb2Lab.renderNow(); }")
        fp_z1_2k = frames_dir / "g6_l2_z1_hd2k_dof_on.png"
        _flush_and_shot(page, fp_z1_2k, render_now=False)
        data["frames"]["z1_hd2k_dofOn"] = str(fp_z1_2k)

        page.evaluate("() => { window.__wb2Lab.setDofEnabled(false); window.__wb2Lab.renderNow(); }")
        fp_z1_2k_nodof = frames_dir / "g6_l2_z1_hd2k_dof_off.png"
        _flush_and_shot(page, fp_z1_2k_nodof, render_now=False)
        data["frames"]["z1_hd2k_dofOff"] = str(fp_z1_2k_nodof)

        page.evaluate("() => { window.__wb2Lab.setResMode('sd756'); window.__wb2Lab.setDofEnabled(true); window.__wb2Lab.renderNow(); }")
        fp_z1_756 = frames_dir / "g6_l2_z1_sd756_dof_on.png"
        _flush_and_shot(page, fp_z1_756, render_now=False)
        data["frames"]["z1_sd756_dofOn"] = str(fp_z1_756)

        # zoom=2.0 hd2k vs sd756 focused on architecture
        page.evaluate(
            "([u, v]) => { window.__wb2Lab.setDofEnabled(false); window.__wb2Lab.setCameraZoom(2.0, [u, v]); window.__wb2Lab.setResMode('hd2k'); window.__wb2Lab.renderNow(); }",
            [focus_u, focus_v],
        )
        fp_z2_2k = frames_dir / "g6_l2_z2_hd2k.png"
        _flush_and_shot(page, fp_z2_2k, render_now=False)
        data["frames"]["z2_hd2k"] = str(fp_z2_2k)

        page.evaluate("() => { window.__wb2Lab.setResMode('sd756'); window.__wb2Lab.renderNow(); }")
        fp_z2_756 = frames_dir / "g6_l2_z2_sd756.png"
        _flush_and_shot(page, fp_z2_756, render_now=False)
        data["frames"]["z2_sd756"] = str(fp_z2_756)

        # Stage Regression A: center=2, wonder_bronze=1 (rooftop fire suppression)
        page.evaluate("""() => {
            window.__wb2Lab.resetCamera();
            window.__wb2Lab.setResMode('hd2k');
            window.__wb2Lab.setDofEnabled(true);
            window.__wb2Lab.clearAnimPhase();
            window.__wb2Lab.setHour(22.4);
            window.__wb2Lab.setWeather('clear', true);
            window.__wb2Lab.setEvent('none', { instant: true });
            window.__wb2Lab.setAllStages(0, { instant: true });
            window.__wb2Lab.setZoneStage('center', 2, { instant: true });
            window.__wb2Lab.setZoneStage('wonder_bronze', 1, { instant: true });
            window.__wb2Lab.stepFrames(30, 0.05);
            window.__wb2Lab.renderNow();
        }""")
        roof_sup_state = page.evaluate("() => ({ st: window.__wb2Lab.getState(), diag: window.__wb2Lab.getDiagnostics() })")
        fp_c2w1 = frames_dir / "g6_l2_center2_wonder1.png"
        _flush_and_shot(page, fp_c2w1, render_now=False)
        data["frames"]["l2_center2_wonder1"] = str(fp_c2w1)

        # Stage Regression B: allStages=2 -> trigger sparks -> allStages=0 + stepFrames(1, 1/60) -> visibleSparks === 0
        spark_drop_res = page.evaluate("""() => {
            window.__wb2Lab.setAllStages(2, { instant: true });
            window.__wb2Lab.setHour(22.4);
            window.__wb2Lab.setWeather('clear', true);
            for (let i = 0; i < 60; i++) {
                window.__wb2Lab.stepFrames(5, 0.05);
                if (window.__wb2Lab.getState().visibleSparks >= 4) break;
            }
            const beforeSparks = window.__wb2Lab.getState().visibleSparks;
            window.__wb2Lab.setAllStages(0, { instant: true });
            window.__wb2Lab.stepFrames(1, 1.0 / 60.0);
            const afterState = window.__wb2Lab.getState();
            const afterDiag = window.__wb2Lab.getDiagnostics();
            return {
                sparksBeforeDrop: beforeSparks,
                sparksAfterDropState: afterState.visibleSparks,
                sparksAfterDropDiag: afterDiag.visibleSparks,
            };
        }""")
        fp_s0_clean = frames_dir / "g6_l2_s0_clean.png"
        _flush_and_shot(page, fp_s0_clean, render_now=False)
        data["frames"]["l2_s0_clean"] = str(fp_s0_clean)

        # L3 Night-Rain (22.4h) Dual Porter Luminance Balance (dockMain & dockUpper)
        page.evaluate("""() => {
            window.__wb2Lab.setLayer('L3', true);
            window.__wb2Lab.setResMode('hd2k');
            window.__wb2Lab.setHour(22.4);
            window.__wb2Lab.setWeather('rain', true);
            window.__wb2Lab.setWind(0.45);
            window.__wb2Lab.setEvent('none', { instant: true });
            window.__wb2Lab.setShadowsEnabled(true);
            window.__wb2Lab.setReflectionEnabled(true);
            window.__wb2Lab.setDofEnabled(true);
            window.__wb2Lab.clearAnimPhase();
            window.__wb2Lab.renderNow();
        }""")

        l3_spawns = manifest.get("l3", {}).get("actorSpawns") or []
        l3_spawn_by_id = {sp.get("id", f"actor_{i}"): sp for i, sp in enumerate(l3_spawns)}
        porter_captures: Dict[str, Dict[str, Any]] = {}

        def _is_good_pos(px: Sequence[float]) -> bool:
            return (90.0 <= float(px[0]) <= logical_w - 90.0) and (140.0 <= float(px[1]) <= logical_h - 60.0)

        # Search up to 120 steps (18s) with skipRender=true to capture each porter cleanly paused (preferred) or clearly visible
        fallback_porters: Dict[str, Dict[str, Any]] = {}
        for step_i in range(120):
            page.evaluate("() => window.__wb2Lab.stepFrames(1, 0.15, true)")
            act_list = page.evaluate("() => window.__wb2Lab.getDiagnostics().actors.active") or []
            for a in act_list:
                if not a.get("visible") or not a.get("px"):
                    continue
                sp = l3_spawn_by_id.get(a["id"], {})
                rid = sp.get("routeId", "")
                if rid not in ("dockMain", "dockUpper"):
                    continue
                if not _is_good_pos(a["px"]):
                    continue
                if rid not in fallback_porters:
                    page.evaluate("() => window.__wb2Lab.renderNow()")
                    fp_fb = frames_dir / f"g6_l3_nightrain_{rid}_fb.png"
                    _flush_and_shot(page, fp_fb, render_now=False)
                    fallback_porters[rid] = {"framePath": str(fp_fb), "actorDiag": a, "spawnCfg": sp}
                if a.get("paused") and rid not in porter_captures:
                    page.evaluate("() => window.__wb2Lab.renderNow()")
                    fp_p = frames_dir / f"g6_l3_nightrain_{rid}.png"
                    _flush_and_shot(page, fp_p, render_now=False)
                    porter_captures[rid] = {"framePath": str(fp_p), "actorDiag": a, "spawnCfg": sp}
            if "dockMain" in porter_captures and "dockUpper" in porter_captures:
                break

        for rid in ("dockMain", "dockUpper"):
            if rid not in porter_captures and rid in fallback_porters:
                porter_captures[rid] = fallback_porters[rid]
            if rid in porter_captures:
                data["frames"][f"nightRain_{rid}"] = porter_captures[rid]["framePath"]

        data["gate6"] = {
            "focusUV": [round(focus_u, 4), round(focus_v, 4)],
            "roofSuppressionState": roof_sup_state,
            "sparkDropResult": spark_drop_res,
            "porterCaptures": porter_captures,
        }

        # =====================================================================
        # GATE 5: M4 v2 OfflineAudioContext Stress, 515m Thunder Delay & Weather Aliases
        # =====================================================================
        print("[QA] Gate 5: Running M4 v2 OfflineAudioContext stress test, 515m thunder delay & aliases...")
        m4_offline = page.evaluate("""async () => {
            const S = window.StarfireSoundscape;
            if (!S) return { error: 'window.StarfireSoundscape missing' };

            function f32ToB64(arr) {
                const u8 = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength);
                let s = '';
                const step = 0x8000;
                for (let i = 0; i < u8.length; i += step) {
                    s += String.fromCharCode.apply(null, u8.subarray(i, i + step));
                }
                return btoa(s);
            }

            async function renderScenario(durSec, sr, opts, fn) {
                const ctx = new OfflineAudioContext(2, Math.floor(durSec * sr), sr);
                const eng = new S(Object.assign({ ctx, seed: 20260417 }, opts));
                let evRes = null;
                if (fn) evRes = fn(eng, ctx);
                const buf = await ctx.startRendering();
                const L = buf.getChannelData(0), R = buf.getChannelData(1);
                let peak = 0, sq = 0, clipped = 0;
                for (let i = 0; i < L.length; i++) {
                    const aL = Math.abs(L[i]), aR = Math.abs(R[i]);
                    const mx = aL > aR ? aL : aR;
                    if (mx > peak) peak = mx;
                    if (aL >= 0.999) clipped++;
                    if (aR >= 0.999) clipped++;
                    const m = 0.5 * (L[i] + R[i]);
                    sq += m * m;
                }
                return {
                    sampleRate: sr,
                    durationSec: durSec,
                    peak,
                    rms: Math.sqrt(sq / L.length),
                    clippingSamples: clipped,
                    leftB64: f32ToB64(L),
                    rightB64: f32ToB64(R),
                    state: eng.getState(),
                    metrics: eng.getMetrics(),
                    eventResult: evRes,
                };
            }

            // 1. Extreme concurrent stress: L2 + storm + 275m thunder + raid horn + wonder chime at vol=1.0
            const stress = await renderScenario(4.5, 44100, {
                layer: 'L2', weather: 'storm', masterVolume: 1.0, ambientEnabled: true, autoEvents: true
            }, (eng) => {
                const lt = eng.triggerLightning(275, -0.35, 0.10);
                const horn = eng.playRaidHorn(0.75);
                const chime = eng.playWonderChime(0.88);
                return { lt, horn, chime };
            });

            // 2. 515m physical thunder delay (515 / 343 = 1.501458s)
            const thunder515 = await renderScenario(5.5, 44100, {
                layer: 'L1', weather: 'clear', masterVolume: 0.78, ambientEnabled: false, autoEvents: false
            }, (eng) => eng.triggerLightning(515, -0.55, 0.0));

            // 3. Weather alias normalization check (all 8 strings)
            const aliasPairs = [
                ['clear', 'clear'],
                ['rain', 'drizzle'],
                ['drizzle', 'drizzle'],
                ['storm', 'thunderstorm'],
                ['thunderstorm', 'thunderstorm'],
                ['snow', 'blizzard'],
                ['blizzard', 'blizzard'],
                ['autumn', 'autumn'],
            ];
            const aliasResults = aliasPairs.map(([inp, exp]) => ({
                input: inp,
                expected: exp,
                normalized: S.normalizeWeather(inp),
                ok: S.normalizeWeather(inp) === exp,
            }));

            // 4. All 5 canonical weather spectral snapshots (2.5s each for board visualization)
            const weathers = {};
            for (const w of ['clear', 'drizzle', 'thunderstorm', 'blizzard', 'autumn']) {
                weathers[w] = await renderScenario(2.5, 44100, {
                    layer: 'L1', weather: w, masterVolume: 0.78, ambientEnabled: true, autoEvents: false
                }, null);
            }

            return {
                version: S.VERSION,
                stress,
                thunder515,
                aliasResults,
                weathers,
            };
        }""")
        data["gate5"]["offline"] = m4_offline

        browser.close()

    data["runtimeErrors"] = {
        "consoleErrors": console_errors,
        "consoleWarnings": console_warnings,
        "loadConsoleWarnings": load_console_warnings,
        "pageErrors": page_errors,
        "httpErrors": http_errors,
        "requestFailed": request_failed,
        "externalAudioRequests": external_audio_requests,
    }
    return data


# =============================================================================
# Quantitative Gate Evaluation (Gates 1 - 6)
# =============================================================================
def evaluate_all_gates(
    session: Dict[str, Any],
    manifest: Dict[str, Any],
    manifest_dir: Path,
    repo_root: Path,
    raw_dir: Optional[Path],
    actor_sheets: Dict[str, Dict[str, Any]],
    l2_oid: np.ndarray,
    l3_oid: np.ndarray,
    l3_walk_data: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Compute every quantitative metric across Gates 1-6 and return (report_gates, visual_extras)."""
    logical_w, logical_h = [int(v) for v in manifest.get("logicalResolution", [1344, 756])]
    canvas_rect = session["pureCanvasRect"]
    frames = session["frames"]
    errs = session["runtimeErrors"]
    visual_extras: Dict[str, Any] = {}

    # -------------------------------------------------------------------------
    # GATE 1 — Runtime, Interactive Controls & Zero-Overflow HUD (1280x720)
    # -------------------------------------------------------------------------
    g1_raw = session["gate1"]
    hud_ov = g1_raw["hudOverflow"]
    raf = g1_raw["rafAudit"]
    ctrls = g1_raw["controls"]
    failed_ctrls = [c for c in ctrls if not c["passed"]]

    g1_checks = {
        "hudZeroOverflow": bool(hud_ov.get("ok", False)),
        "singleActiveRafLoop": int(raf.get("activeRafLoops", -1)) == 1,
        "singleActiveWebGL2": int(raf.get("activeWebGL2Contexts", 0)) == 1 and int(raf.get("activeWebGLContexts", 0)) == 1,
        "zeroConsoleErrors": len(errs["consoleErrors"]) == 0,
        "zeroPageErrors": len(errs["pageErrors"]) == 0,
        "zeroHttpErrors": len(errs["httpErrors"]) == 0,
        "zeroRequestFailed": len(errs["requestFailed"]) == 0,
        "allInteractiveControlsPassed": len(failed_ctrls) == 0 and len(ctrls) >= 20,
    }
    gate1_report = {
        "name": "Gate 1 — Runtime, Interactive Controls & Zero-Overflow HUD (1280x720)",
        "passed": all(g1_checks.values()),
        "checks": g1_checks,
        "hudOverflow": hud_ov,
        "rafAudit": {
            "activeRafLoops": int(raf.get("activeRafLoops", 0)),
            "maxRafCallbacksPerFrame": int(raf.get("maxRafCallbacksPerFrame", 0)),
            "rafFramesObserved": int(raf.get("rafFramesObserved", 0)),
            "rafCallsPerSecond": float(raf.get("rafCallsPerSecond", 0.0)),
            "activeWebGLContexts": int(raf.get("activeWebGLContexts", 0)),
            "activeWebGL2Contexts": int(raf.get("activeWebGL2Contexts", 0)),
            "renderer": g1_raw.get("initDiagnostics", {}).get("renderer", ""),
        },
        "errors": {
            "consoleErrors": len(errs["consoleErrors"]),
            "consoleWarningsInfo": len(errs["consoleWarnings"]),
            "pageErrors": len(errs["pageErrors"]),
            "httpErrors": len(errs["httpErrors"]),
            "requestFailed": len(errs["requestFailed"]),
            "details": {
                "consoleErrors": errs["consoleErrors"][:10],
                "pageErrors": errs["pageErrors"][:10],
                "httpErrors": errs["httpErrors"][:10],
                "requestFailed": errs["requestFailed"][:10],
            },
        },
        "controlsTested": len(ctrls),
        "controlsPassed": sum(1 for c in ctrls if c["passed"]),
        "failedControls": failed_ctrls,
        "hotzoneClick": {
            "pickedId": g1_raw.get("hotzonePickedId", 0),
            "readout": g1_raw.get("hotzoneReadout", ""),
        },
    }

    # -------------------------------------------------------------------------
    # GATE 2 — M1 v2 Quality Gate (6-Frame Sun Shadows, Sky Leak, 200% Align, 300% Walkers)
    # -------------------------------------------------------------------------
    g2_raw = session["gate2"]
    sun_sweep = g2_raw["sunSweep"]
    sun_0930 = sun_sweep.get("0930", {})
    non_zero_0930 = int(sun_0930.get("nonZeroChannels", -1))
    all_sun_le2 = all(int(v.get("nonZeroChannels", 99)) <= 2 for v in sun_sweep.values())

    # Visible sun sweep motion check (06:15 vs 18:15 on non-sky pixels)
    img_0615 = load_rgb(Path(frames["l2Sun_0615"]))
    img_1815 = load_rgb(Path(frames["l2Sun_1815"]))
    vp_h, vp_w = img_0615.shape[:2]
    l2_oid_vp = map_logical_array_to_vp(l2_oid, vp_w, vp_h, canvas_rect, nearest=True, fill_val=0)
    non_sky_l2 = l2_oid_vp != 0
    sun_sweep_diff = float(np.abs(img_0615.astype(np.float32) - img_1815.astype(np.float32))[non_sky_l2].mean()) if np.any(non_sky_l2) else 0.0

    # Compiled sky shadow leakage (0/255 across all 6 channels)
    compiled_sky_leak = audit_compiled_sky_shadow_leak(manifest, manifest_dir, logical_w, logical_h)

    # Live rendered sky diff (09:30 shadows ON vs OFF, eroded 2px from sky boundary to avoid 1344->1280 edge mix)
    img_sh_on = load_rgb(Path(frames["l2_0930_shOn"]))
    img_sh_off = load_rgb(Path(frames["l2_0930_shOff"]))
    sky_vp_raw = (l2_oid_vp == 0).astype(np.uint8)
    sky_vp_eroded = cv2.erode(sky_vp_raw, np.ones((5, 5), np.uint8), iterations=1) > 0
    sh_diff_map = np.abs(img_sh_on.astype(np.int16) - img_sh_off.astype(np.int16))
    live_sky_leak_max = int(sh_diff_map[sky_vp_eroded].max()) if np.any(sky_vp_eroded) else 0
    live_sky_leak_mean = float(sh_diff_map[sky_vp_eroded].mean()) if np.any(sky_vp_eroded) else 0.0
    live_nonsky_diff_mean = float(sh_diff_map[non_sky_l2].mean()) if np.any(non_sky_l2) else 0.0

    # 200% Landmark Object-ID Edge Alignment (L2 + L3)
    wb_l2_rgb = load_rgb(raw_dir / "wb_l2_s2.png") if (raw_dir and (raw_dir / "wb_l2_s2.png").is_file()) else None
    wb_l3_rgb = None
    if raw_dir:
        for cand in ("wb_l3_composite_ref.png", "wb_l3_clean.png"):
            if (raw_dir / cand).is_file():
                wb_l3_rgb = load_rgb(raw_dir / cand)
                break

    l2_align_rgb = load_rgb(Path(frames["l2AlignRef"]))
    l3_align_rgb = load_rgb(Path(frames["l3AlignRef"]))

    l2_align = evaluate_landmark_alignment(
        l2_align_rgb,
        l2_oid,
        [
            {"name": "L2_wonder_temple", "objectIds": [9]},
            {"name": "L2_bridge_parapet_braziers", "objectIds": [10, 11, 12]},
        ],
        whitebox_rgb=wb_l2_rgb,
        max_error_px=4.0,
    )
    l3_align = evaluate_landmark_alignment(
        l3_align_rgb,
        l3_oid,
        [
            {"name": "L3_bridge_parapet_braziers", "objectIds": [11, 12]},
            {"name": "L3_dock_pier_fg", "objectIds": [15]},
            {"name": "L3_ship_rigid", "objectIds": [16]},
        ],
        whitebox_rgb=wb_l3_rgb,
        max_error_px=4.0,
    )
    all_landmarks = l2_align["landmarks"] + l3_align["landmarks"]
    align_ok = bool(l2_align["passed"] and l3_align["passed"])

    # Walk paths static validation + live pause idleFrames check
    walk_static = audit_walk_paths_static(manifest, manifest_dir)
    p_aud = g2_raw["pauseAudit"]
    pause_ok = (
        len(p_aud["idleFrameViolations"]) == 0
        and len(p_aud["pauseDriftViolations"]) == 0
        and int(p_aud["pausedObservations"]) > 0
        and int(p_aud["movingObservations"]) > 0
    )

    g2_checks = {
        "sun0930Strictly2Channels": (non_zero_0930 == 2) and all_sun_le2,
        "sunSweepVisibleMotion": sun_sweep_diff > 5.0,
        "compiledSkyShadowLeak0": bool(compiled_sky_leak["passed"]),
        "liveSkyShadowLeakLE1": live_sky_leak_max <= 1,
        "landmarkAlignmentLE4px": align_ok,
        "walkPathsZeroViolationsAndClearances": bool(walk_static["passed"]),
        "livePauseIdleFramesStrict": pause_ok,
    }
    gate2_report = {
        "name": "Gate 2 — M1 v2 Quality Gate (6-Frame Shadows, Sky Leak, Alignment, Walkers)",
        "passed": all(g2_checks.values()),
        "checks": g2_checks,
        "sunSweep": {
            "0930NonZeroChannels": non_zero_0930,
            "allHoursLE2Channels": all_sun_le2,
            "0615vs1815MeanDiff": round(sun_sweep_diff, 3),
            "perHour": sun_sweep,
        },
        "skyLeakage": {
            "compiled": compiled_sky_leak,
            "live0930SkyMaxDiff": live_sky_leak_max,
            "live0930SkyMeanDiff": round(live_sky_leak_mean, 5),
            "live0930NonSkyMeanDiff": round(live_nonsky_diff_mean, 3),
        },
        "alignment": {
            "maxErrorPxGate": 4.0,
            "l2": l2_align,
            "l3": l3_align,
            "allLandmarksPassed": align_ok,
        },
        "walkPathsStatic": walk_static,
        "liveActorPauseAudit": {
            "pausedObservations": p_aud["pausedObservations"],
            "movingObservations": p_aud["movingObservations"],
            "idleFrameViolationsCount": len(p_aud["idleFrameViolations"]),
            "pauseDriftViolationsCount": len(p_aud["pauseDriftViolations"]),
            "idleFrameViolations": p_aud["idleFrameViolations"][:10],
            "pauseDriftViolations": p_aud["pauseDriftViolations"][:10],
            "pausedExample": p_aud.get("pausedExample"),
        },
    }
    visual_extras["l2Align"] = l2_align
    visual_extras["l3Align"] = l3_align

    # -------------------------------------------------------------------------
    # GATE 3 — M2 v2 Rigid Hardwood + Pure Cloth Gate
    # -------------------------------------------------------------------------
    g3_raw = session["gate3"]
    ship_rig = g3_raw.get("shipRigDiagA") or {}
    sb = ship_rig.get("shipBounds") or {"x": 0, "y": 0, "w": 0, "h": 0}
    # Fallback union bounds from manifest props if engine shipBounds is empty
    if sb.get("w", 0) <= 0:
        l3p = manifest.get("l3", {}).get("props", {})
        rects = [l3p[k]["rect"] for k in ("shipRigid", "shipCloth", "shipPennant") if k in l3p and "rect" in l3p[k]]
        if rects:
            mx0 = min(r[0] for r in rects)
            my0 = min(r[1] for r in rects)
            mx1 = max(r[0] + r[2] for r in rects)
            my1 = max(r[1] + r[3] for r in rects)
            sb = {"x": mx0, "y": my0, "w": mx1 - mx0, "h": my1 - my0}

    m2_a = load_rgb(Path(frames["m2Phase_000"]))
    m2_b = load_rgb(Path(frames["m2Phase_175"]))
    m2_h, m2_w = m2_a.shape[:2]

    excl_x0, excl_y0, excl_x1, excl_y1 = map_logical_rect_to_vp(
        [sb["x"], sb["y"], sb["w"], sb["h"]], logical_w, logical_h, m2_w, m2_h, canvas_rect, pad_logical=12.0
    )
    ext_mask = np.ones((m2_h, m2_w), dtype=bool)
    ext_mask[excl_y0:excl_y1, excl_x0:excl_x1] = False
    int_mask = ~ext_mask

    m2_abs_diff = np.abs(m2_a.astype(np.float32) - m2_b.astype(np.float32))
    ext_diffs = m2_abs_diff[ext_mask]
    int_diffs = m2_abs_diff[int_mask]

    ext_mean = float(ext_diffs.mean()) if ext_diffs.size else 999.0
    ext_max = int(round(float(ext_diffs.max()))) if ext_diffs.size else 999
    ext_changed_px = int(np.any(m2_abs_diff > 0.0, axis=2)[ext_mask].sum())

    int_changed_px = int(np.any(m2_abs_diff > 0.0, axis=2)[int_mask].sum())
    int_max = int(round(float(int_diffs.max()))) if int_diffs.size else 0
    int_mean = float(int_diffs.mean()) if int_diffs.size else 0.0

    g3_checks = {
        "exteriorMeanAbsDiffStrictlyZero": ext_mean == 0.0,
        "exteriorMaxAbsDiffStrictlyZero": ext_max == 0,
        "changedBgPixelsStrictlyZero": ext_changed_px == 0,
        "interiorClothMovesSignificantly": (int_changed_px > 1000) and (int_max > 20),
        "rigidIsSpriteAndClothSimpleMesh": bool(
            ship_rig.get("rigidIsSprite", False)
            and ship_rig.get("clothIsSimpleMesh", False)
            and ship_rig.get("pennantIsSimpleMesh", False)
        ),
    }
    gate3_report = {
        "name": "Gate 3 — M2 v2 Rigid Hardwood + Pure Cloth Gate",
        "passed": all(g3_checks.values()),
        "checks": g3_checks,
        "shipBoundsLogical": sb,
        "excludeRectVp": [excl_x0, excl_y0, excl_x1 - excl_x0, excl_y1 - excl_y0],
        "exteriorMeanAbsDiff": round(ext_mean, 6),
        "exteriorMaxAbsDiff": ext_max,
        "changedBgPixels": ext_changed_px,
        "auditedBgPixels": int(ext_mask.sum()),
        "interiorChangedPx": int_changed_px,
        "interiorMaxDiff": int_max,
        "interiorMeanDiff": round(int_mean, 3),
        "shipRig": ship_rig,
    }
    visual_extras["m2AbsDiff"] = m2_abs_diff
    visual_extras["m2ExclRectVp"] = (excl_x0, excl_y0, excl_x1, excl_y1)

    # -------------------------------------------------------------------------
    # GATE 4 — M3 v2 GPU Real-Time Water Reflection Gate
    # -------------------------------------------------------------------------
    g4_raw = session["gate4"]
    water_holes = audit_water_masks_zero_holes(manifest, manifest_dir)

    l3a = manifest.get("l3", {}).get("assets", {})
    l3_wm_raw = load_rgb(manifest_dir / l3a["waterMask"])[:, :, 0]
    l3_wm_vp = map_logical_array_to_vp(l3_wm_raw, vp_w, vp_h, canvas_rect, nearest=False, fill_val=0)
    l3_oid_vp = map_logical_array_to_vp(l3_oid, vp_w, vp_h, canvas_rect, nearest=True, fill_val=0)

    # Dock FG occluder alpha mask
    dock_fg_path = manifest_dir / l3a["dockFgOccluder"] if l3a.get("dockFgOccluder") else None
    if dock_fg_path and dock_fg_path.is_file():
        dock_fg_a = load_rgba(dock_fg_path)[:, :, 3]
        dock_fg_vp = map_logical_array_to_vp(dock_fg_a, vp_w, vp_h, canvas_rect, nearest=False, fill_val=0)
        dock_fg_solid = cv2.erode((dock_fg_vp >= 245).astype(np.uint8), np.ones((7, 7), np.uint8), iterations=1) > 0
    else:
        dock_fg_solid = cv2.erode((l3_oid_vp == 15).astype(np.uint8), np.ones((7, 7), np.uint8), iterations=1) > 0

    # Strict non-water interior mask (water_mask.r == 0 eroded 3px clear of RGSS/DoF 1.8px support kernel)
    non_water_strict = cv2.erode((l3_wm_vp == 0).astype(np.uint8), np.ones((7, 7), np.uint8), iterations=1) > 0
    water_interior = cv2.erode((l3_wm_vp >= 200).astype(np.uint8), np.ones((5, 5), np.uint8), iterations=1) > 0

    m3_time_metrics: Dict[str, Any] = {}
    max_nonwater_leak_all = 0
    max_dockfg_leak_all = 0
    noon_diff_rgb = None
    for stag in ("noon", "dusk", "night", "storm"):
        im_off = load_rgb(Path(frames[f"m3_{stag}_off"]))
        im_on = load_rgb(Path(frames[f"m3_{stag}_on"]))
        ad = np.abs(im_on.astype(np.float32) - im_off.astype(np.float32))
        if stag == "noon":
            noon_diff_rgb = ad
        nw_max = int(round(float(ad[non_water_strict].max()))) if np.any(non_water_strict) else 0
        df_max = int(round(float(ad[dock_fg_solid].max()))) if np.any(dock_fg_solid) else 0
        w_mean = float(ad[water_interior].mean()) if np.any(water_interior) else 0.0
        w_max = int(round(float(ad[water_interior].max()))) if np.any(water_interior) else 0
        max_nonwater_leak_all = max(max_nonwater_leak_all, nw_max)
        max_dockfg_leak_all = max(max_dockfg_leak_all, df_max)
        m3_time_metrics[stag] = {
            "nonWaterMaxDiffU8": nw_max,
            "dockFgMaxDiffU8": df_max,
            "waterMeanDiff": round(w_mean, 3),
            "waterMaxDiffU8": w_max,
        }

    noon_water_mean = float(m3_time_metrics["noon"]["waterMeanDiff"])
    max_water_mean = max(float(v["waterMeanDiff"]) for v in m3_time_metrics.values())

    # Night Bay Overexposure Cap (22:30 Night Reflection ON, left river bay water region)
    im_night_on = load_rgb(Path(frames["m3_night_on"]))
    night_luma = to_luma_709(im_night_on)
    left_bay_mask = (l3_wm_vp >= 128) & (np.arange(vp_w)[None, :] < int(vp_w * 0.55))
    if not np.any(left_bay_mask):
        left_bay_mask = l3_wm_vp >= 128
    bay_lumas = night_luma[left_bay_mask]
    p99_bay_luma = float(np.percentile(bay_lumas, 99.0)) if bay_lumas.size else 0.0
    overexposed_bay_pct = float((bay_lumas > 230.0).mean() * 100.0) if bay_lumas.size else 0.0
    mean_bay_luma = float(bay_lumas.mean()) if bay_lumas.size else 0.0

    # Lightning Z-order check (Storm Lightning ON vs OFF on opaque bridge & ship pixels where skyMask == 0)
    im_st_nolt = load_rgb(Path(frames["m3_storm_noLt"]))
    im_st_lt = load_rgb(Path(frames["m3_storm_on"]))
    lt_diff = np.abs(im_st_lt.astype(np.float32) - im_st_nolt.astype(np.float32))
    lt_diff_maxch = lt_diff.max(axis=2)

    sky_mask_path = manifest_dir / l3a["skyMask"] if l3a.get("skyMask") else None
    if sky_mask_path and sky_mask_path.is_file():
        l3_sky_a = load_rgb(sky_mask_path)[:, :, 0]
        l3_sky_vp = map_logical_array_to_vp(l3_sky_a, vp_w, vp_h, canvas_rect, nearest=False, fill_val=0)
        is_sky_l3 = l3_sky_vp >= 128
        non_sky_l3 = cv2.erode((l3_sky_vp == 0).astype(np.uint8), np.ones((5, 5), np.uint8), iterations=1) > 0
    else:
        is_sky_l3 = l3_oid_vp == 0
        non_sky_l3 = cv2.erode((l3_oid_vp != 0).astype(np.uint8), np.ones((5, 5), np.uint8), iterations=1) > 0

    # Bridge body (10), bridge parapet (11), rigid ship hull/mast (16)
    bridge_ship_opaque = non_sky_l3 & np.isin(l3_oid_vp, [10, 11, 16])
    bolt_over_opaque_px = int((lt_diff_maxch[bridge_ship_opaque] > 90.0).sum()) if np.any(bridge_ship_opaque) else 0
    max_opaque_lt_diff = float(lt_diff_maxch[bridge_ship_opaque].max()) if np.any(bridge_ship_opaque) else 0.0
    sky_lt_max_diff = float(lt_diff_maxch[is_sky_l3].max()) if np.any(is_sky_l3) else 0.0

    # Benchmark check
    bench = g4_raw.get("benchmark") or {}
    vram_rt_mb = float((bench.get("vram") or {}).get("reflectRtMB", -1.0))
    overhead_ms = bench.get("overheadMedianMs")
    bench_valid = (
        math.isfinite(vram_rt_mb) and vram_rt_mb > 0.0
        and overhead_ms is not None and math.isfinite(float(overhead_ms)) and float(overhead_ms) > 0.0
    )

    # Lantern prop-local anchor & static-pedestal sanity check (prevents global-UV offset / swinging stone pedestal!)
    lantern_cfg = (manifest.get("l3", {}).get("props") or {}).get("lantern") or {}
    lantern_ok = True
    lantern_audit: Dict[str, Any] = {"present": bool(lantern_cfg)}
    if lantern_cfg and lantern_cfg.get("albedo"):
        l_spr_path = manifest_dir / lantern_cfg["albedo"]
        if l_spr_path.is_file():
            l_rgba = np.array(Image.open(l_spr_path).convert("RGBA"))
            lh_s, lw_s = l_rgba.shape[:2]
            luv = lantern_cfg.get("lightAnchorUV") or [0.5, 0.5]
            lx_p = int(np.clip(round(float(luv[0]) * (lw_s - 1)), 0, lw_s - 1))
            ly_p = int(np.clip(round(float(luv[1]) * (lh_s - 1)), 0, lh_s - 1))
            l_alpha = int(l_rgba[ly_p, lx_p, 3])
            sw_amp = float(lantern_cfg.get("swingAmpRad", 0.0))
            lantern_ok = (l_alpha >= 180) and (abs(sw_amp) <= 0.001)
            lantern_audit.update({
                "lightAnchorUV": luv,
                "anchorPixelAlpha": l_alpha,
                "swingAmpRad": sw_amp,
                "passed": lantern_ok,
            })

    g4_checks = {
        "waterMaskZeroInteriorHoles": bool(water_holes["passed"]),
        "nonWaterAndDockFgZeroLeak": (max_nonwater_leak_all == 0) and (max_dockfg_leak_all == 0),
        "waterHasRealReflectionSignal": (noon_water_mean > 2.0) or (max_water_mean > 2.0),
        "nightBayOverexposureControlled": (overexposed_bay_pct < 1.0) and (p99_bay_luma < 225.0),
        "lightningZOrderBehindBridgeAndShip": (bolt_over_opaque_px == 0) and (sky_lt_max_diff > 50.0),
        "reflectionBenchmarkFinitePositive": bench_valid,
        "lanternAnchorAlignedAndPostStatic": lantern_ok,
    }
    gate4_report = {
        "name": "Gate 4 — M3 v2 GPU Real-Time Water Reflection Gate",
        "passed": all(g4_checks.values()),
        "checks": g4_checks,
        "lanternAudit": lantern_audit,
        "waterMaskHoles": water_holes,
        "reflectionDiffByTime": m3_time_metrics,
        "maxNonWaterLeakU8": max_nonwater_leak_all,
        "maxDockFgLeakU8": max_dockfg_leak_all,
        "nightBayBrightness": {
            "bayPixels": int(left_bay_mask.sum()),
            "meanBayLuma": round(mean_bay_luma, 2),
            "p99BayLuma": round(p99_bay_luma, 2),
            "overexposedBayPct": round(overexposed_bay_pct, 4),
            "gates": {"p99Max": 225.0, "overexposedMaxPct": 1.0},
        },
        "lightningZOrder": {
            "peakFlash": g4_raw.get("lightningPeakFlash", 0.0),
            "skyMaxDiffU8": round(sky_lt_max_diff, 1),
            "bridgeShipOpaquePixels": int(bridge_ship_opaque.sum()),
            "bridgeShipMaxDiffU8": round(max_opaque_lt_diff, 1),
            "solidStreakOverOpaquePx": bolt_over_opaque_px,
        },
        "benchmark": bench,
    }
    visual_extras["m3NoonDiff"] = noon_diff_rgb
    visual_extras["m3WaterMaskVp"] = l3_wm_vp
    visual_extras["m3LtDiff"] = lt_diff
    visual_extras["m3BridgeShipMask"] = bridge_ship_opaque

    # -------------------------------------------------------------------------
    # GATE 5 — M4 v2 Procedural Audio Gate
    # -------------------------------------------------------------------------
    audio_js_path = repo_root / "js/audio/soundscape_engine.js"
    audio_bytes = audio_js_path.stat().st_size if audio_js_path.is_file() else 999999
    m4_off = session["gate5"].get("offline") or {}
    stress = m4_off.get("stress") or {}
    th515 = m4_off.get("thunder515") or {}
    aliases = m4_off.get("aliasResults") or []

    stress_l = decode_b64_f32(stress["leftB64"]) if stress.get("leftB64") else np.zeros(1024, dtype=np.float32)
    stress_r = decode_b64_f32(stress["rightB64"]) if stress.get("rightB64") else np.zeros(1024, dtype=np.float32)
    stress_m = 0.5 * (stress_l + stress_r)
    stress_sr = int(stress.get("sampleRate", 44100))
    stress_peak = float(max(np.max(np.abs(stress_l)), np.max(np.abs(stress_r)))) if stress_l.size else 9.9
    stress_clipped = int(np.sum(np.abs(stress_l) >= 0.999) + np.sum(np.abs(stress_r) >= 0.999))

    th_l = decode_b64_f32(th515["leftB64"]) if th515.get("leftB64") else np.zeros(1024, dtype=np.float32)
    th_r = decode_b64_f32(th515["rightB64"]) if th515.get("rightB64") else np.zeros(1024, dtype=np.float32)
    th_m = 0.5 * (th_l + th_r)
    th_sr = int(th515.get("sampleRate", 44100))
    expected_delay = 515.0 / SPEED_OF_SOUND
    t_env, env_l = rms_envelope(th_l, th_sr, win_ms=10.0, hop_ms=2.0)
    _, env_r = rms_envelope(th_r, th_sr, win_ms=10.0, hop_ms=2.0)
    env_max = np.maximum(env_l, env_r)
    gap_slice = th_m[int(th_sr * 0.06) : int(th_sr * 1.45)]
    gap_rms = float(np.sqrt(np.mean(gap_slice.astype(np.float64) ** 2))) if gap_slice.size else 1.0
    post_mask = t_env >= 0.06
    post_env = env_max[post_mask]
    onset_sec = float(t_env[post_mask][int(np.argmax(post_env >= 0.15 * float(np.max(post_env))))]) if post_env.size and float(np.max(post_env)) > 0 else 0.0
    onset_err = abs(onset_sec - expected_delay)

    # Spectral bands for the 5 canonical weathers
    weather_bands: Dict[str, Any] = {}
    for w_name, w_sc in (m4_off.get("weathers") or {}).items():
        wl = decode_b64_f32(w_sc["leftB64"])
        wr = decode_b64_f32(w_sc["rightB64"])
        wm_sig = 0.5 * (wl + wr)
        wsr = int(w_sc.get("sampleRate", 44100))
        wf, wpsd = welch_psd(wm_sig[int(wsr * 0.2) :], wsr, 4096)
        b_rms, b_db = band_energies(wf, wpsd)
        weather_bands[w_name] = {"rms": round(float(w_sc["rms"]), 4), "peak": round(float(w_sc["peak"]), 4), "bandRms": b_rms, "bandDb": b_db}

    audio_susp_st = g1_raw.get("audioSuspendedState") or {}
    g5_checks = {
        "scriptSizeUnder30KB": audio_bytes < AUDIO_BUDGET_BYTES,
        "zeroExternalAudioRequests": len(errs["externalAudioRequests"]) == 0,
        "zeroConsoleWarningsOnLoad": len(errs["loadConsoleWarnings"]) == 0,
        "stressTestPeakLE099AndZeroClip": (stress_peak <= 0.99) and (stress_clipped == 0) and (float(stress.get("rms", 0)) > 0.02),
        "thunder515mPhysicalDelay": (onset_err < 0.08) and (gap_rms < 1e-4),
        "all5WeatherAliasesMapped": len(aliases) == 8 and all(a.get("ok") for a in aliases),
        "liveMuteAutoSuspended": audio_susp_st.get("contextState") == "suspended",
    }
    gate5_report = {
        "name": "Gate 5 — M4 v2 Procedural Audio Gate",
        "passed": all(g5_checks.values()),
        "checks": g5_checks,
        "scriptBytes": audio_bytes,
        "scriptKB": round(audio_bytes / 1024.0, 2),
        "budgetBytes": AUDIO_BUDGET_BYTES,
        "externalAudioRequests": errs["externalAudioRequests"],
        "loadConsoleWarnings": errs["loadConsoleWarnings"],
        "stressTest": {
            "peak": round(stress_peak, 5),
            "rms": round(float(stress.get("rms", 0.0)), 4),
            "clippingSamples": stress_clipped,
        },
        "thunder515m": {
            "expectedDelaySec": round(expected_delay, 4),
            "measuredOnsetSec": round(onset_sec, 4),
            "onsetErrorSec": round(onset_err, 4),
            "gapRms": round(gap_rms, 7),
            "peak": round(float(th515.get("peak", 0.0)), 5),
            "clippingSamples": int(th515.get("clippingSamples", 0)),
        },
        "weatherAliases": aliases,
        "weatherBands": weather_bands,
        "liveMuteStateAfter220ms": audio_susp_st,
    }
    visual_extras["audioData"] = {
        "stressL": stress_l, "stressR": stress_r, "stressM": stress_m, "stressSr": stress_sr,
        "thL": th_l, "thR": th_r, "thM": th_m, "thSr": th_sr,
        "tEnv": t_env, "envL": env_l, "envR": env_r,
    }

    # -------------------------------------------------------------------------
    # GATE 6 — Image Quality (LapVar4), DoF Symmetry, Stage Cleanup & Night-Rain Porters
    # -------------------------------------------------------------------------
    g6_raw = session["gate6"]
    im_z1_2k = load_rgb(Path(frames["z1_hd2k_dofOn"]))
    im_z1_756 = load_rgb(Path(frames["z1_sd756_dofOn"]))
    im_z1_nodof = load_rgb(Path(frames["z1_hd2k_dofOff"]))
    im_z2_2k = load_rgb(Path(frames["z2_hd2k"]))
    im_z2_756 = load_rgb(Path(frames["z2_sd756"]))

    # Zoom=1.0 center mid-ground ROI (u in 0.22..0.78, v in 0.26..0.78)
    z1_x0, z1_x1 = int(vp_w * 0.22), int(vp_w * 0.78)
    z1_y0, z1_y1 = int(vp_h * 0.26), int(vp_h * 0.78)
    lv_z1_2k = lap_var4(im_z1_2k[z1_y0:z1_y1, z1_x0:z1_x1])
    lv_z1_756 = lap_var4(im_z1_756[z1_y0:z1_y1, z1_x0:z1_x1])
    ratio_z1 = lv_z1_2k / max(lv_z1_756, 1e-9)

    # Top & Bottom DoF Symmetry (y in 0.02..0.12 vs y in 0.88..0.98, plus mid in-focus band 0.35..0.65)
    t_y0, t_y1 = int(vp_h * 0.02), int(vp_h * 0.12)
    b_y0, b_y1 = int(vp_h * 0.88), int(vp_h * 0.98)
    m_y0, m_y1 = int(vp_h * 0.35), int(vp_h * 0.65)
    dof_top_on = lap_var4(im_z1_2k[t_y0:t_y1, :])
    dof_top_off = lap_var4(im_z1_nodof[t_y0:t_y1, :])
    dof_bot_on = lap_var4(im_z1_2k[b_y0:b_y1, :])
    dof_bot_off = lap_var4(im_z1_nodof[b_y0:b_y1, :])
    dof_top_ratio = dof_top_on / max(dof_top_off, 1e-9)
    dof_bot_ratio = dof_bot_on / max(dof_bot_off, 1e-9)
    dof_top_diff = float(np.abs(im_z1_2k[t_y0:t_y1, :].astype(np.float32) - im_z1_nodof[t_y0:t_y1, :].astype(np.float32)).mean())
    dof_bot_diff = float(np.abs(im_z1_2k[b_y0:b_y1, :].astype(np.float32) - im_z1_nodof[b_y0:b_y1, :].astype(np.float32)).mean())
    dof_mid_max = int(np.abs(im_z1_2k[m_y0:m_y1, :].astype(np.int16) - im_z1_nodof[m_y0:m_y1, :].astype(np.int16)).max())
    dof_symmetric_ok = (dof_top_ratio < 1.0) and (dof_bot_ratio < 0.95) and (dof_top_diff > 0.01) and (dof_bot_diff > 0.05) and (dof_mid_max <= 1)

    # Zoom=2.0 architectural ROI (center 10%..90% X, 15%..85% Y)
    z2_x0, z2_x1 = int(vp_w * 0.10), int(vp_w * 0.90)
    z2_y0, z2_y1 = int(vp_h * 0.15), int(vp_h * 0.85)
    lv_z2_2k = lap_var4(im_z2_2k[z2_y0:z2_y1, z2_x0:z2_x1])
    lv_z2_756 = lap_var4(im_z2_756[z2_y0:z2_y1, z2_x0:z2_x1])
    ratio_z2 = lv_z2_2k / max(lv_z2_756, 1e-9)

    # Native compiled 2K vs bilinear-756p LapVar4
    native_2k_lap = compute_native_2k_lapvar_ratio(manifest, manifest_dir)

    # Stage Regression A: center=2, wonder_bronze=1 rooftop fire suppression
    rs_pack = g6_raw.get("roofSuppressionState") or {}
    rs_st = rs_pack.get("st") or {}
    rs_stages = rs_st.get("zoneStages") or {}
    zones_list = manifest.get("l2", {}).get("zones") or []
    wonder_zone = next((z for z in zones_list if z.get("id") == "wonder_bronze" or z.get("isWonder")), None)
    center_zone = next((z for z in zones_list if z.get("id") == "center"), None)
    sup_target = wonder_zone.get("suppressesRoofFireOfZone") if wonder_zone else None

    im_c2w1 = load_rgb(Path(frames["l2_center2_wonder1"]))
    center_s2_fx = ((center_zone or {}).get("stages") or {}).get("2", {}).get("fx", {})
    center_braziers = center_s2_fx.get("braziers") or []
    center_furnaces = center_s2_fx.get("furnaces") or []

    roof_rois_vp: List[Tuple[int, int, int, int]] = []
    if center_braziers:
        for bz in center_braziers:
            bu = float(bz["u"]) if isinstance(bz, dict) else float(bz[0])
            bv = float(bz["v"]) if isinstance(bz, dict) else float(bz[1])
            roof_rois_vp.append(map_logical_rect_to_vp(
                [bu * logical_w - 14, bv * logical_h - 14, 28, 28], logical_w, logical_h, vp_w, vp_h, canvas_rect
            ))
    elif wonder_zone and ((wonder_zone.get("stages") or {}).get("1") or {}).get("rect"):
        wr = wonder_zone["stages"]["1"]["rect"]
        roof_rois_vp.append(map_logical_rect_to_vp(
            [wr[0], wr[1], wr[2], wr[3] * 0.65], logical_w, logical_h, vp_w, vp_h, canvas_rect
        ))

    fireball_px = 0
    for (rx0, ry0, rx1, ry1) in roof_rois_vp:
        sub = im_c2w1[ry0:ry1, rx0:rx1].astype(np.int16)
        fb = (sub[:, :, 0] > 220) & (sub[:, :, 1] > 100) & ((sub[:, :, 0] - sub[:, :, 2]) > 110)
        fireball_px += int(fb.sum())

    c2w1_sparks = int(rs_st.get("visibleSparks", 0))
    roof_sparks_ok = (c2w1_sparks == 0) if len(center_furnaces) == 0 else True
    roof_sup_ok = (
        rs_stages.get("center") == 2
        and rs_stages.get("wonder_bronze") == 1
        and sup_target == "center"
        and roof_sparks_ok
        and fireball_px == 0
    )

    # Stage Regression B: allStages=2 -> 0 visibleSparks === 0
    sd_res = g6_raw.get("sparkDropResult") or {}
    sparks_after = int(sd_res.get("sparksAfterDropState", -1))
    sparks_drop_ok = sparks_after == 0 and int(sd_res.get("sparksAfterDropDiag", -1)) == 0

    # L3 Night-Rain (22.4h) Dual Porter Luminance Balance
    l3_routes_by_id = {r["id"]: r.get("points") or [] for r in (l3_walk_data.get("routes") or [])}
    porter_metrics: Dict[str, Any] = {}
    for rid in ("dockMain", "dockUpper"):
        pcap = (g6_raw.get("porterCaptures") or {}).get(rid)
        if not pcap or not Path(pcap["framePath"]).is_file():
            porter_metrics[rid] = {"missing": True, "passed": False}
            continue
        p_rgb = load_rgb(Path(pcap["framePath"]))
        sp_cfg = pcap["spawnCfg"]
        s_info = actor_sheets.get(sp_cfg.get("sheet", ""), {})
        r_pts = l3_routes_by_id.get(rid, [])
        porter_metrics[rid] = measure_porter_luminance_balance(
            p_rgb, pcap["actorDiag"], sp_cfg, s_info, r_pts, l3_oid, logical_w, logical_h, canvas_rect
        )

    porters_ok = (
        porter_metrics.get("dockMain", {}).get("passed", False)
        and porter_metrics.get("dockUpper", {}).get("passed", False)
    )

    g6_checks = {
        "zoom1LapVar4RatioLE135": ratio_z1 <= 1.35,
        "zoom2LapVar4RatioGE40": ratio_z2 >= 4.0,
        "dofTopAndBottomActiveSymmetric": dof_symmetric_ok,
        "center2Wonder1RoofFireSuppressed": roof_sup_ok,
        "stage2ToStage0ZeroSparks": sparks_drop_ok,
        "nightRainDualPorterLuminanceBalanced": porters_ok,
    }
    gate6_report = {
        "name": "Gate 6 — 2.7K Sharpness, DoF Symmetry, Stage Cleanup & Night-Rain Porters",
        "passed": all(g6_checks.values()),
        "checks": g6_checks,
        "sharpnessLapVar4": {
            "zoom1_hd2k": round(lv_z1_2k, 2),
            "zoom1_sd756": round(lv_z1_756, 2),
            "zoom1_ratio": round(ratio_z1, 3),
            "zoom1_gateMax": 1.35,
            "zoom2_hd2k": round(lv_z2_2k, 2),
            "zoom2_sd756": round(lv_z2_756, 2),
            "zoom2_ratio": round(ratio_z2, 3),
            "zoom2_gateMin": 4.0,
            "zoom2_focusUV": g6_raw.get("focusUV"),
            "native2kVsBilinear756": native_2k_lap,
        },
        "dofSymmetry": {
            "topBandLapRatio": round(dof_top_ratio, 4),
            "botBandLapRatio": round(dof_bot_ratio, 4),
            "topBandMeanAbsDiff": round(dof_top_diff, 3),
            "botBandMeanAbsDiff": round(dof_bot_diff, 3),
            "midBandMaxAbsDiff": dof_mid_max,
            "passed": dof_symmetric_ok,
        },
        "stageRegression": {
            "center2Wonder1": {
                "zoneStages": rs_stages,
                "suppressesRoofFireOfZone": sup_target,
                "visibleSparks": c2w1_sparks,
                "rooftopFireballPixels": fireball_px,
                "roofRoisVp": [list(r) for r in roof_rois_vp],
                "passed": roof_sup_ok,
            },
            "allStages2To0SparkPrune": {
                **sd_res,
                "passed": sparks_drop_ok,
            },
        },
        "nightRainPorters22_4h": porter_metrics,
    }

    gates = {
        "gate1_runtime_hud_controls": gate1_report,
        "gate2_m1_shadows_align_walkers": gate2_report,
        "gate3_m2_rigid_cloth": gate3_report,
        "gate4_m3_water_reflection": gate4_report,
        "gate5_m4_audio_stress": gate5_report,
        "gate6_iq_dof_stages_porters": gate6_report,
    }
    return gates, visual_extras


# =============================================================================
# Shared Board Drawing Primitives (Dark Cinema QA Theme)
# =============================================================================
BG_CANVAS = (11, 15, 23)
BG_CARD = (18, 24, 36)
BG_HEADER = (15, 20, 31)
BORDER = (44, 54, 72)
GRID_COL = (29, 39, 57)
TEXT_PRI = (238, 244, 252)
TEXT_MUTED = (142, 156, 178)
PASS_BG = (20, 68, 42)
PASS_FG = (106, 234, 150)
PASS_BD = (46, 168, 92)
FAIL_BG = (96, 22, 28)
FAIL_FG = (255, 134, 134)
FAIL_BD = (238, 76, 76)
ACCENT_GOLD = (240, 190, 96)
ACCENT_CYAN = (84, 206, 248)
ACCENT_VIOLET = (178, 134, 248)


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        cands = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    else:
        cands = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    for fp in cands:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def draw_pill(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    font: Any,
    passed: Optional[bool],
    pad_x: int = 10,
    pad_y: int = 4,
) -> Tuple[int, int]:
    bg, fg, bd = (PASS_BG, PASS_FG, PASS_BD) if passed is True else ((FAIL_BG, FAIL_FG, FAIL_BD) if passed is False else ((34, 42, 56), TEXT_PRI, BORDER))
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    w, h = tw + pad_x * 2, th + pad_y * 2
    draw.rounded_rectangle([x, y, x + w, y + h], radius=6, fill=bg, outline=bd, width=1)
    draw.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=font, fill=fg)
    return w, h


def fit_img(img: Image.Image, max_w: int, max_h: int) -> Image.Image:
    iw, ih = img.size
    sc = min(max_w / max(iw, 1), max_h / max(ih, 1))
    return img.resize((max(1, int(round(iw * sc))), max(1, int(round(ih * sc)))), Image.Resampling.LANCZOS)


def nearest_crop_zoom(
    img_rgb: np.ndarray, cx: int, cy: int, out_w: int, out_h: int, zoom: int
) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """Extract an exact integer-zoom NEAREST crop centered at (cx, cy) without any resampling blur."""
    h, w = img_rgb.shape[:2]
    src_w = max(8, out_w // zoom)
    src_h = max(8, out_h // zoom)
    x0 = int(np.clip(cx - src_w // 2, 0, max(0, w - src_w)))
    y0 = int(np.clip(cy - src_h // 2, 0, max(0, h - src_h)))
    x1 = min(w, x0 + src_w)
    y1 = min(h, y0 + src_h)
    patch = img_rgb[y0:y1, x0:x1]
    zoomed = Image.fromarray(patch, mode="RGB").resize((patch.shape[1] * zoom, patch.shape[0] * zoom), Image.Resampling.NEAREST)
    return zoomed, (x0, y0, x1, y1)


def draw_board_header(
    draw: ImageDraw.ImageDraw,
    board_w: int,
    title: str,
    subtitle: str,
    passed: bool,
    chips: List[Tuple[str, Optional[bool]]],
) -> int:
    f_h1 = load_font(23, bold=True)
    f_sub = load_font(13, bold=False)
    f_badge = load_font(13, bold=True)
    f_chip = load_font(11, bold=True, mono=True)
    hdr_h = 112
    draw.rectangle([0, 0, board_w, hdr_h], fill=BG_HEADER)
    draw.line([0, hdr_h, board_w, hdr_h], fill=PASS_BD if passed else FAIL_BD, width=2)
    pw, _ = draw_pill(draw, (22, 16), " PASS " if passed else " FAIL ", f_badge, passed, pad_x=12, pad_y=6)
    draw.text((22 + pw + 16, 14), title, font=f_h1, fill=ACCENT_GOLD)
    draw.text((22 + pw + 16, 44), subtitle, font=f_sub, fill=TEXT_MUTED)
    cx = 22
    cy = 74
    for c_txt, c_ok in chips:
        cw, _ = draw_pill(draw, (cx, cy), c_txt, f_chip, c_ok, pad_x=8, pad_y=4)
        cx += cw + 8
        if cx > board_w - 180:
            break
    return hdr_h


# =============================================================================
# 6 Publication-Grade QA Visual Boards
# =============================================================================
def render_board_01_overview_and_m1_shadows(
    out_path: Path,
    gates: Dict[str, Any],
    frames: Dict[str, str],
    l2_oid: np.ndarray,
    l3_oid: np.ndarray,
    visual_extras: Dict[str, Any],
) -> None:
    g1 = gates["gate1_runtime_hud_controls"]
    g2 = gates["gate2_m1_shadows_align_walkers"]
    board_w = 1920
    margin = 22
    gap = 14
    f_sec = load_font(15, bold=True)
    f_lbl = load_font(12, bold=True)
    f_mono = load_font(11, bold=False, mono=True)

    # Row heights: Row1 (HUD + Telemetry) 360px, Row2 (5 sun frames) 265px, Row3 (4x 200% align crops) 320px
    r1_h, r2_h, r3_h = 370, 268, 325
    board_h = 112 + margin + 28 + r1_h + gap + 28 + r2_h + gap + 28 + r3_h + margin
    board = Image.new("RGB", (board_w, board_h), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    ov_ok = bool(g1["passed"] and g2["passed"])
    hud = g1["hudOverflow"]
    raf = g1["rafAudit"]
    sky = g2["skyLeakage"]
    chips = [
        (f"HUD 1280x720 ovf={hud['hudOverflowY']}/{hud['docOverflowY']}px", hud["ok"]),
        (f"rAF={raf['activeRafLoops']} GL2={raf['activeWebGL2Contexts']} err=0", g1["checks"]["singleActiveRafLoop"] and g1["checks"]["zeroConsoleErrors"]),
        (f"Controls {g1['controlsPassed']}/{g1['controlsTested']}", g1["checks"]["allInteractiveControlsPassed"]),
        (f"09:30 ch={g2['sunSweep']['0930NonZeroChannels']}", g2["checks"]["sun0930Strictly2Channels"]),
        (f"SkyLeak comp={sky['compiled']['maxSkyLeakageU8']}/255 live={sky['live0930SkyMaxDiff']}/255", g2["checks"]["compiledSkyShadowLeak0"] and g2["checks"]["liveSkyShadowLeakLE1"]),
        ("Align <=4.0px", g2["checks"]["landmarkAlignmentLE4px"]),
    ]
    y = draw_board_header(
        draw, board_w,
        "BOARD 01 · GATE 1 RUNTIME/HUD & GATE 2 M1 v2 6-FRAME SHADOWS + 200% ALIGNMENT",
        "1280x720 Zero-Overflow HUD, Single rAF/WebGL2, 5-Timepoint Sun Sweep, 0/255 Sky Shadow Leak, 200% Object-ID Contour Overlay",
        ov_ok, chips,
    ) + margin

    # Row 1: Initial 1280x720 HUD + Control/Sky Diagnostics Card
    draw.text((margin, y), "1. INITIAL 1280x720 ZERO-OVERFLOW HUD & RUNTIME / SKY LEAKAGE SUMMARY", font=f_sec, fill=ACCENT_CYAN)
    y += 26
    hud_w = 620
    draw.rounded_rectangle([margin, y, margin + hud_w, y + r1_h], radius=10, fill=BG_CARD, outline=PASS_BD if g1["passed"] else FAIL_BD, width=2)
    hud_im = fit_img(Image.open(frames["hudInitial"]).convert("RGB"), hud_w - 16, r1_h - 38)
    board.paste(hud_im, (margin + (hud_w - hud_im.width) // 2, y + 8))
    draw.text((margin + 12, y + r1_h - 24), f"Initial Load 1280x720 | hudScrollH={hud['hudScrollH']}<={hud['hudClientH']} | docScrollH={hud['docScrollH']}<={hud['innerH']}", font=f_mono, fill=PASS_FG if hud["ok"] else FAIL_FG)

    card_x = margin + hud_w + gap
    card_w = board_w - margin - card_x
    draw.rounded_rectangle([card_x, y, card_x + card_w, y + r1_h], radius=10, fill=BG_CARD, outline=BORDER, width=1)
    lines = [
        ("GATE 1 — RUNTIME & INTERACTIVE CONTROLS", ACCENT_GOLD, True),
        (f"  rAF Loops: {raf['activeRafLoops']} (peak/frame={raf['maxRafCallbacksPerFrame']}, {raf['rafCallsPerSecond']:.1f} calls/s) | WebGL2: {raf['activeWebGL2Contexts']} | Renderer: {str(raf.get('renderer',''))[:42]}", TEXT_PRI, False),
        (f"  Errors: console={g1['errors']['consoleErrors']}  page={g1['errors']['pageErrors']}  http={g1['errors']['httpErrors']}  reqFail={g1['errors']['requestFailed']}", PASS_FG if g1["checks"]["zeroConsoleErrors"] else FAIL_FG, False),
        (f"  Interactive Controls Clicked: {g1['controlsPassed']}/{g1['controlsTested']} PASSED  |  Hotzone Click: ID={g1['hotzoneClick']['pickedId']} ({g1['hotzoneClick'].get('key') or 'verified'})", PASS_FG if g1["checks"]["allInteractiveControlsPassed"] else FAIL_FG, False),
        ("", TEXT_MUTED, False),
        ("GATE 2 — M1 v2 SHADOWS & SKY LEAKAGE AUDIT", ACCENT_GOLD, True),
        (f"  Compiled Shadow Maps (oid==0 sky check): maxSkyLeakage = {sky['compiled']['maxSkyLeakageU8']}/255 ({'PASS' if sky['compiled']['passed'] else 'FAIL'})", PASS_FG if sky["compiled"]["passed"] else FAIL_FG, False),
        (f"  Live 09:30 Shadows ON vs OFF: skyMaxDiff={sky['live0930SkyMaxDiff']}/255 (mean={sky['live0930SkyMeanDiff']:.4f}) | nonSkyMeanDiff={sky['live0930NonSkyMeanDiff']:.2f}", PASS_FG if g2["checks"]["liveSkyShadowLeakLE1"] else FAIL_FG, False),
        (f"  09:30 Sun Channel Blend: nonZeroChannels={g2['sunSweep']['0930NonZeroChannels']} (strictly 2 adjacent keyframes, zero triple-shadow!)", PASS_FG if g2["checks"]["sun0930Strictly2Channels"] else FAIL_FG, False),
        (f"  06:15 -> 18:15 Sun Sweep Non-Sky Diff: {g2['sunSweep']['0615vs1815MeanDiff']:.2f}/255", TEXT_PRI, False),
        ("", TEXT_MUTED, False),
        ("LANDMARK ALIGNMENT (0-AA OBJECT-ID CONTOURS vs RENDERED PAINTING, <= 4.0px GATE)", ACCENT_CYAN, True),
    ]
    for lm in (g2["alignment"]["l2"]["landmarks"] + g2["alignment"]["l3"]["landmarks"]):
        if lm.get("skipped"):
            continue
        sh_txt = f" | shift=({lm['localShift']['dx']:+.1f},{lm['localShift']['dy']:+.1f})" if lm.get("localShift") else ""
        lines.append((
            f"  {lm['name']:28s} Med={lm['medianEdgeDistPx']:4.2f}px  Mean={lm['meanEdgeDistPx']:4.2f}px  <=4px={lm['recallWithin4pxPct']:5.1f}%{sh_txt}  [{'PASS' if lm['passed'] else 'FAIL'}]",
            PASS_FG if lm["passed"] else FAIL_FG,
            False,
        ))
    ly = y + 14
    for txt, col, is_hd in lines:
        if txt:
            draw.text((card_x + 16, ly), txt, font=f_lbl if is_hd else f_mono, fill=col)
        ly += 21 if is_hd else 19

    y += r1_h + gap

    # Row 2: 5-Timepoint L2 Sun Shadow Sweep
    draw.text((margin, y), "2. L2 6-FRAME SUN SHADOW SWEEP (06:15 -> 09:30 -> 12:30 -> 15:30 -> 18:15)", font=f_sec, fill=ACCENT_GOLD)
    y += 26
    sun_list = [("0615", "06:15 Dawn"), ("0930", "09:30 Morning"), ("1230", "12:30 Noon"), ("1530", "15:30 Afternoon"), ("1815", "18:15 Dusk")]
    col_w = (board_w - margin * 2 - gap * 4) // 5
    for idx, (sk, title) in enumerate(sun_list):
        px = margin + idx * (col_w + gap)
        sinfo = g2["sunSweep"]["perHour"].get(sk, {})
        nz = sinfo.get("nonZeroChannels", "?")
        is_0930 = sk == "0930"
        bd = PASS_BD if (is_0930 and nz == 2) else BORDER
        draw.rounded_rectangle([px, y, px + col_w, y + r2_h], radius=8, fill=BG_CARD, outline=bd, width=2 if is_0930 else 1)
        im = fit_img(Image.open(frames[f"l2Sun_{sk}"]).convert("RGB"), col_w - 12, r2_h - 56)
        board.paste(im, (px + (col_w - im.width) // 2, y + 28))
        draw.text((px + 10, y + 7), title, font=f_lbl, fill=ACCENT_GOLD if is_0930 else TEXT_PRI)
        draw.text((px + 10, y + r2_h - 24), f"ch={nz} az={sinfo.get('azimuthDeg','?')} el={sinfo.get('elevationDeg','?')}", font=f_mono, fill=PASS_FG if nz in (1, 2) else FAIL_FG)

    y += r2_h + gap

    # Row 3: 4x 200% NEAREST Object-ID Alignment Overlays on Key Landmarks
    draw.text((margin, y), "3. 200% NEAREST OBJECT-ID ALIGNMENT OVERLAYS (1px ZERO-AA CONTOUR ON RENDERED PAINTING)", font=f_sec, fill=ACCENT_CYAN)
    y += 26
    l2_rgb = cv2.resize(load_rgb(Path(frames["l2AlignRef"])), (l2_oid.shape[1], l2_oid.shape[0]), interpolation=cv2.INTER_LANCZOS4)
    l3_rgb = cv2.resize(load_rgb(Path(frames["l3AlignRef"])), (l3_oid.shape[1], l3_oid.shape[0]), interpolation=cv2.INTER_LANCZOS4)

    crop_items = []
    for lm in g2["alignment"]["l2"]["landmarks"]:
        if not lm.get("skipped"):
            crop_items.append((l2_rgb, l2_oid, lm, (255, 224, 64)))
    for lm in g2["alignment"]["l3"]["landmarks"]:
        if not lm.get("skipped"):
            crop_items.append((l3_rgb, l3_oid, lm, (72, 240, 255)))
    crop_items = crop_items[:4]

    n_c = max(1, len(crop_items))
    cw = (board_w - margin * 2 - gap * (n_c - 1)) // n_c
    for idx, (src_rgb, oid_m, lm, contour_col) in enumerate(crop_items):
        px = margin + idx * (cw + gap)
        ov = src_rgb.copy()
        edge = object_id_boundary(oid_m, lm["objectIds"])
        ov[edge] = contour_col
        bx0, by0, bx1, by1 = lm["bbox"]
        zimg, _ = nearest_crop_zoom(ov, (bx0 + bx1) // 2, (by0 + by1) // 2, cw - 20, r3_h - 68, zoom=2)
        draw.rounded_rectangle([px, y, px + cw, y + r3_h], radius=8, fill=BG_CARD, outline=PASS_BD if lm["passed"] else FAIL_BD, width=2)
        draw.text((px + 10, y + 8), f"{lm['name']} (200% NEAREST)", font=f_lbl, fill=TEXT_PRI)
        draw_pill(draw, (px + cw - 72, y + 5), "PASS" if lm["passed"] else "FAIL", f_mono, lm["passed"], pad_x=8, pad_y=2)
        board.paste(zimg, (px + (cw - zimg.width) // 2, y + 32))
        draw.text((px + 10, y + r3_h - 24), f"Med={lm['medianEdgeDistPx']:.2f}px (<=4.0) | Mean={lm['meanEdgeDistPx']:.2f}px | <=4px={lm['recallWithin4pxPct']:.1f}%", font=f_mono, fill=PASS_FG if lm["passed"] else FAIL_FG)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


def render_board_02_walkers_300pct(
    out_path: Path,
    gates: Dict[str, Any],
    frames: Dict[str, str],
    session: Dict[str, Any],
    manifest: Dict[str, Any],
) -> None:
    g2 = gates["gate2_m1_shadows_align_walkers"]
    wk = g2["walkPathsStatic"]
    pa = g2["liveActorPauseAudit"]
    canvas_rect = session["pureCanvasRect"]
    logical_w, logical_h = [int(v) for v in manifest.get("logicalResolution", [1344, 756])]

    board_w = 1920
    margin = 22
    gap = 14
    f_sec = load_font(15, bold=True)
    f_lbl = load_font(12, bold=True)
    f_mono = load_font(11, bold=False, mono=True)

    r1_h, r2_h = 395, 365
    board_h = 112 + margin + 26 + r1_h + gap + 26 + r2_h + margin
    board = Image.new("RGB", (board_w, board_h), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    l3_pcs = wk.get("l3", {}).get("pairClearances") or []
    pc_chips = [
        (f"{pc['routeA']}<->{pc['routeB']} {pc.get('minScreenPx','?')}px/{pc.get('minWorld3dM','?')}m", pc.get("passed"))
        for pc in l3_pcs[:2]
    ]
    chips = [
        (f"L2 Paths viol={wk['l2']['hazardViolations']}/{wk['l2']['waterPoints']}/{wk['l2']['cliffPoints']}", wk["l2"]["passed"]),
        (f"L3 Paths viol={wk['l3']['hazardViolations']}/{wk['l3']['waterPoints']}/{wk['l3']['cliffPoints']}", wk["l3"]["passed"]),
        (f"IdlePause {pa['pausedObservations']} obs, viol={pa['idleFrameViolationsCount']}", g2["checks"]["livePauseIdleFramesStrict"]),
    ] + pc_chips

    y = draw_board_header(
        draw, board_w,
        "BOARD 02 · 3D WALK PATHS, 300% NEAREST WALKERS & ZERO-WALKING-IN-PLACE AUDIT",
        "L2 & L3 3D Raycast Walk Paths, Adjacent Route Clearances, Parapet Occlusion & Live Idle-Frame Pause Verification",
        bool(g2["checks"]["walkPathsZeroViolationsAndClearances"] and g2["checks"]["livePauseIdleFramesStrict"]),
        chips,
    ) + margin

    # Row 1: L2 & L3 3D Walk Paths Overlays
    draw.text((margin, y), "1. L2 & L3 3D PROJECTED WALK PATHS OVERLAY (0 CLIFF/WATER POINTS, 0 HAZARD COLLISIONS)", font=f_sec, fill=ACCENT_GOLD)
    y += 26
    half_w = (board_w - margin * 2 - gap) // 2
    for idx, (lk, title) in enumerate([("l2WalkPaths", "L2 Valley 3D Walk Paths"), ("l3WalkPaths", "L3 River Harbor 3D Walk Paths")]):
        px = margin + idx * (half_w + gap)
        draw.rounded_rectangle([px, y, px + half_w, y + r1_h], radius=8, fill=BG_CARD, outline=BORDER, width=1)
        if lk in frames and os.path.isfile(frames[lk]):
            im = fit_img(Image.open(frames[lk]).convert("RGB"), half_w - 16, r1_h - 46)
            board.paste(im, (px + (half_w - im.width) // 2, y + 28))
        draw.text((px + 12, y + 7), title, font=f_lbl, fill=TEXT_PRI)
        ws = wk["l2" if idx == 0 else "l3"]
        draw.text((px + 12, y + r1_h - 20), f"routes={ws['routeCount']} pts={ws['totalPoints']} misses={ws['raycastMisses']} hzViol={ws['hazardViolations']} water={ws['waterPoints']} cliff={ws['cliffPoints']}", font=f_mono, fill=PASS_FG if ws["passed"] else FAIL_FG)

    y += r1_h + gap

    # Row 2: 4x 300% NEAREST Walker/Porter Crops (L2 road/bridge + L3 dock/parapet + Paused Idle Check)
    draw.text((margin, y), "2. 300% NEAREST-NEIGHBOR WALKER & PORTER CROPS (ROADS / DOCKS / PARAPET OCCLUSION / IDLE PAUSE)", font=f_sec, fill=ACCENT_CYAN)
    y += 26

    crops: List[Tuple[str, str, np.ndarray, int, int, bool]] = []
    if "l2Walkers" in frames and os.path.isfile(frames["l2Walkers"]):
        im_l2w = load_rgb(Path(frames["l2Walkers"]))
        sc, ox, oy = logical_to_viewport_transform(logical_w, logical_h, canvas_rect)
        for a in (session["gate2"]["pauseAudit"].get("l2ActorsSnapshot") or [])[:1]:
            if a.get("px"):
                vx = int(round(ox + float(a["px"][0]) * sc))
                vy = int(round(oy + (float(a["px"][1]) - 14.0) * sc))
                crops.append((f"L2 Walker: {a['id']}", f"role={a.get('role')} frame={a.get('frame')} paused={a.get('paused')}", im_l2w, vx, vy, True))

    if "l3Walkers" in frames and os.path.isfile(frames["l3Walkers"]):
        im_l3w = load_rgb(Path(frames["l3Walkers"]))
        sc, ox, oy = logical_to_viewport_transform(logical_w, logical_h, canvas_rect)
        for a in (session["gate2"]["pauseAudit"].get("l3ActorsSnapshot") or [])[:2]:
            if a.get("px"):
                vx = int(round(ox + float(a["px"][0]) * sc))
                vy = int(round(oy + (float(a["px"][1]) - 22.0) * sc))
                crops.append((f"L3 Actor: {a['id']}", f"role={a.get('role')} frame={a.get('frame')} paused={a.get('paused')}", im_l3w, vx, vy, True))

    if "l3WalkerPaused" in frames and os.path.isfile(frames["l3WalkerPaused"]) and pa.get("pausedExample"):
        pex = pa["pausedExample"]
        im_p = load_rgb(Path(frames["l3WalkerPaused"]))
        sc, ox, oy = logical_to_viewport_transform(logical_w, logical_h, canvas_rect)
        vx = int(round(ox + float(pex["px"][0]) * sc))
        vy = int(round(oy + (float(pex["px"][1]) - 22.0) * sc))
        crops.append((
            f"IDLE PAUSE PROOF: {pex['actorId']}",
            f"paused=True frame={pex['frame']} in idleFrames={pex['idleFrames']} drift=0px",
            im_p, vx, vy, g2["checks"]["livePauseIdleFramesStrict"],
        ))

    if not crops and "l3Walkers" in frames:
        im_l3w = load_rgb(Path(frames["l3Walkers"]))
        crops.append(("L3 Harbor Center (300%)", "No visible actor snapshot found", im_l3w, im_l3w.shape[1] // 2, im_l3w.shape[0] // 2, False))

    nc = len(crops)
    cw = (board_w - margin * 2 - gap * (nc - 1)) // nc
    for idx, (ctitle, csub, src_rgb, vx, vy, cok) in enumerate(crops):
        px = margin + idx * (cw + gap)
        zimg, _ = nearest_crop_zoom(src_rgb, vx, vy, cw - 20, r2_h - 68, zoom=3)
        draw.rounded_rectangle([px, y, px + cw, y + r2_h], radius=8, fill=BG_CARD, outline=PASS_BD if cok else FAIL_BD, width=2)
        draw.text((px + 10, y + 8), f"{ctitle} (300% NEAREST)", font=f_lbl, fill=TEXT_PRI)
        board.paste(zimg, (px + (cw - zimg.width) // 2, y + 32))
        draw.text((px + 10, y + r2_h - 24), csub[:64], font=f_mono, fill=PASS_FG if cok else FAIL_FG)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


def render_board_03_m2_rigid_cloth_200pct(
    out_path: Path,
    gates: Dict[str, Any],
    frames: Dict[str, str],
    visual_extras: Dict[str, Any],
) -> None:
    g3 = gates["gate3_m2_rigid_cloth"]
    ex0, ey0, ex1, ey1 = visual_extras["m2ExclRectVp"]
    diff_rgb = visual_extras["m2AbsDiff"]

    board_w = 1920
    margin = 22
    gap = 14
    f_sec = load_font(15, bold=True)
    f_lbl = load_font(12, bold=True)
    f_mono = load_font(11, bold=False, mono=True)

    r1_h, r2_h = 375, 420
    board_h = 112 + margin + 26 + r1_h + gap + 26 + r2_h + margin
    board = Image.new("RGB", (board_w, board_h), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    chips = [
        (f"ExtMean={g3['exteriorMeanAbsDiff']:.6f} (==0)", g3["checks"]["exteriorMeanAbsDiffStrictlyZero"]),
        (f"ExtMax={g3['exteriorMaxAbsDiff']} (==0)", g3["checks"]["exteriorMaxAbsDiffStrictlyZero"]),
        (f"ChangedBG={g3['changedBgPixels']}px", g3["checks"]["changedBgPixelsStrictlyZero"]),
        (f"ClothMove={g3['interiorChangedPx']}px max={g3['interiorMaxDiff']}", g3["checks"]["interiorClothMovesSignificantly"]),
        ("Rigid=Sprite Cloth/Pennant=SimpleMesh", g3["checks"]["rigidIsSpriteAndClothSimpleMesh"]),
    ]
    y = draw_board_header(
        draw, board_w,
        "BOARD 03 · GATE 3 M2 v2 RIGID HARDWOOD SHIP + PURE CLOTH SAIL & PENNANT (200%)",
        "L3 Rigidity Test Mode (wind=1.0, phase 0.0 vs 1.75): 10x Exterior Background Diff Heatmap + 4-Phase 200% NEAREST Ship Rig Crops",
        g3["passed"], chips,
    ) + margin

    # Row 1: Frame A (0.0), Frame B (1.75), 10x Exterior Diff Heatmap
    draw.text((margin, y), "1. FULL-FRAME COMPARISON & 10x EXTERIOR BACKGROUND DIFF HEATMAP (CYAN = SHIP UNION + 12px MARGIN)", font=f_sec, fill=ACCENT_GOLD)
    y += 26
    heat = render_diff_heatmap(diff_rgb, amplify=10.0)
    heat_im = Image.fromarray(heat, mode="RGB")
    hdraw = ImageDraw.Draw(heat_im)
    hdraw.rectangle([ex0, ey0, ex1 - 1, ey1 - 1], outline=(56, 189, 248), width=3)
    hdraw.text((max(4, ex0 + 4), max(4, ey0 - 16)), "SHIP UNION + 12px (EXCL)", fill=(125, 211, 252))

    panels = [
        ("FRAME A · animPhase=0.00 (wind=1.0)", Image.open(frames["m2Phase_000"]).convert("RGB"), "rigidityTestMode=true (bob=0, roll=0)", None),
        ("FRAME B · animPhase=1.75 (wind=1.0)", Image.open(frames["m2Phase_175"]).convert("RGB"), f"interiorChanged={g3['interiorChangedPx']}px, max={g3['interiorMaxDiff']}/255", None),
        ("10x EXTERIOR BACKGROUND DIFF", heat_im, f"extMean={g3['exteriorMeanAbsDiff']:.6f} | extMax={g3['exteriorMaxAbsDiff']} | changedBG={g3['changedBgPixels']}px", g3["passed"]),
    ]
    c3w = (board_w - margin * 2 - gap * 2) // 3
    for idx, (ptitle, pim, psub, pok) in enumerate(panels):
        px = margin + idx * (c3w + gap)
        bd = BORDER if pok is None else (PASS_BD if pok else FAIL_BD)
        draw.rounded_rectangle([px, y, px + c3w, y + r1_h], radius=8, fill=BG_CARD, outline=bd, width=2 if pok is not None else 1)
        draw.text((px + 10, y + 8), ptitle, font=f_lbl, fill=TEXT_PRI)
        rim = fit_img(pim, c3w - 16, r1_h - 56)
        board.paste(rim, (px + (c3w - rim.width) // 2, y + 30))
        draw.text((px + 10, y + r1_h - 22), psub, font=f_mono, fill=PASS_FG if pok is True else (FAIL_FG if pok is False else TEXT_MUTED))

    y += r1_h + gap

    # Row 2: 4x 200% NEAREST Gale Phases centered on Ship Mast / Yardarm / Sail / Pennant
    draw.text((margin, y), "2. 200% NEAREST MULTI-PHASE GALE CROPS (RAZOR-STRAIGHT RIGID MAST/YARDARM + PURE CLOTH + ANTI-TWIST PENNANT)", font=f_sec, fill=ACCENT_CYAN)
    y += 26
    cx = (ex0 + ex1) // 2
    # Focus slightly upper-center of ship bounds so pennant + mast + yardarm + sail are all prominent
    cy = int(ey0 + (ey1 - ey0) * 0.44)
    c4w = (board_w - margin * 2 - gap * 3) // 4
    for idx, (ptag, plbl) in enumerate([("000", "t = 0.00 rad"), ("055", "t = 0.55 rad"), ("115", "t = 1.15 rad"), ("175", "t = 1.75 rad")]):
        px = margin + idx * (c4w + gap)
        im_ph = load_rgb(Path(frames[f"m2Phase_{ptag}"]))
        zimg, _ = nearest_crop_zoom(im_ph, cx, cy, c4w - 16, r2_h - 62, zoom=2)
        draw.rounded_rectangle([px, y, px + c4w, y + r2_h], radius=8, fill=BG_CARD, outline=BORDER, width=1)
        draw.text((px + 10, y + 8), f"Gale Phase {plbl} (200% NEAREST)", font=f_lbl, fill=ACCENT_GOLD)
        board.paste(zimg, (px + (c4w - zimg.width) // 2, y + 32))
        draw.text((px + 10, y + r2_h - 22), "Mast/yard rigid | cloth billowing | zero pennant twist", font=f_mono, fill=TEXT_MUTED)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


def render_board_04_m3_water_reflection(
    out_path: Path,
    gates: Dict[str, Any],
    frames: Dict[str, str],
    visual_extras: Dict[str, Any],
) -> None:
    g4 = gates["gate4_m3_water_reflection"]
    board_w = 1920
    margin = 22
    gap = 14
    f_sec = load_font(15, bold=True)
    f_lbl = load_font(12, bold=True)
    f_mono = load_font(11, bold=False, mono=True)

    r1_h, r2_h, r3_h = 262, 262, 340
    board_h = 112 + margin + 26 + r1_h + gap + r2_h + gap + 26 + r3_h + margin
    board = Image.new("RGB", (board_w, board_h), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    nb = g4["nightBayBrightness"]
    lz = g4["lightningZOrder"]
    bm = g4["benchmark"]
    chips = [
        (f"WaterHoles={g4['waterMaskHoles']['totalInteriorHoles']} (==0)", g4["checks"]["waterMaskZeroInteriorHoles"]),
        (f"NonWater/DockLeak={g4['maxNonWaterLeakU8']}/{g4['maxDockFgLeakU8']}/255", g4["checks"]["nonWaterAndDockFgZeroLeak"]),
        (f"NoonWaterDiff={g4['reflectionDiffByTime']['noon']['waterMeanDiff']:.2f}", g4["checks"]["waterHasRealReflectionSignal"]),
        (f"NightBay p99={nb['p99BayLuma']:.1f} >230={nb['overexposedBayPct']:.2f}%", g4["checks"]["nightBayOverexposureControlled"]),
        (f"LtZOrder opaqueStreaks={lz['solidStreakOverOpaquePx']}", g4["checks"]["lightningZOrderBehindBridgeAndShip"]),
        (f"RT={bm.get('vram',{}).get('reflectRtMB','?')}MB Δ={bm.get('overheadMedianMs','?')}ms", g4["checks"]["reflectionBenchmarkFinitePositive"]),
    ]
    y = draw_board_header(
        draw, board_w,
        "BOARD 04 · GATE 4 M3 v2 GPU REAL-TIME WATER REFLECTION & Z-ORDER GATE",
        "Noon / Dusk / Night / Storm+Lightning Reflection OFF vs ON, 0-Hole Water Mask, 0/255 Dock/Bridge Leakage, Night Bay Cap & Lightning Z-Order",
        g4["passed"], chips,
    ) + margin

    draw.text((margin, y), "1. L3 REFLECTION OFF (TOP) vs REFLECTION ON (BOTTOM) ACROSS 4 LIGHTING REGIMES", font=f_sec, fill=ACCENT_GOLD)
    y += 26
    c4w = (board_w - margin * 2 - gap * 3) // 4
    regimes = [("noon", "Noon 12:30"), ("dusk", "Dusk 18:15"), ("night", "Night 22:30"), ("storm", "Storm + Lightning 0.03s")]
    for row_i, mode in enumerate(("off", "on")):
        ry = y + row_i * (r1_h + gap)
        for idx, (rk, rtitle) in enumerate(regimes):
            px = margin + idx * (c4w + gap)
            draw.rounded_rectangle([px, ry, px + c4w, ry + r1_h], radius=8, fill=BG_CARD, outline=ACCENT_CYAN if mode == "on" else BORDER, width=1)
            im = fit_img(Image.open(frames[f"m3_{rk}_{mode}"]).convert("RGB"), c4w - 14, r1_h - 48)
            board.paste(im, (px + (c4w - im.width) // 2, ry + 26))
            draw.text((px + 10, ry + 6), f"{rtitle} · REFL {mode.upper()}", font=f_lbl, fill=ACCENT_CYAN if mode == "on" else TEXT_MUTED)
            rm = g4["reflectionDiffByTime"][rk]
            sub = f"waterMeanDiff={rm['waterMeanDiff']:.2f} | nonWaterLeak={rm['nonWaterMaxDiffU8']}/255" if mode == "on" else "Reference (reflection disabled)"
            draw.text((px + 10, ry + r1_h - 19), sub, font=f_mono, fill=PASS_FG if (mode == "on" and rm["nonWaterMaxDiffU8"] == 0) else TEXT_MUTED)

    y += r1_h + gap + r2_h + gap

    # Row 3: Water Mask 0-Hole, 10x Dock/Bridge Leakage Heatmap, Storm Lightning Z-Order Diff
    draw.text((margin, y), "2. M3 DIAGNOSTICS: WATER MASK (0 HOLES), 10x DOCK/BRIDGE LEAKAGE HEATMAP & LIGHTNING Z-ORDER PROOF", font=f_sec, fill=ACCENT_CYAN)
    y += 26
    c3w = (board_w - margin * 2 - gap * 2) // 3

    wm_vp = visual_extras["m3WaterMaskVp"]
    wm_vis = np.zeros((wm_vp.shape[0], wm_vp.shape[1], 3), dtype=np.uint8)
    wm_vis[wm_vp >= 128] = (42, 184, 228)
    wm_vis[wm_vp < 128] = (18, 22, 32)
    wm_im = Image.fromarray(wm_vis, mode="RGB")

    leak_heat = Image.fromarray(render_diff_heatmap(visual_extras["m3NoonDiff"], amplify=10.0), mode="RGB")
    lt_heat = Image.fromarray(render_diff_heatmap(visual_extras["m3LtDiff"], amplify=3.0), mode="RGB")

    diag_cards = [
        ("L3 WATER MASK (0 INTERIOR HOLES)", wm_im,
         f"L2 holes={g4['waterMaskHoles']['l2'].get('interiorHoles')} | L3 holes={g4['waterMaskHoles']['l3'].get('interiorHoles')} | cov={g4['waterMaskHoles']['l3'].get('waterCoveragePct')}%",
         g4["checks"]["waterMaskZeroInteriorHoles"]),
        ("10x NOON REFL ON-OFF LEAKAGE HEATMAP", leak_heat,
         f"nonWaterMax={g4['maxNonWaterLeakU8']}/255 | dockFgMax={g4['maxDockFgLeakU8']}/255 | waterMean={g4['reflectionDiffByTime']['noon']['waterMeanDiff']:.2f}",
         g4["checks"]["nonWaterAndDockFgZeroLeak"]),
        ("3x STORM LIGHTNING Z-ORDER DIFF (BEHIND BRIDGE/SHIP)", lt_heat,
         f"skyMax={lz['skyMaxDiffU8']:.0f} | bridge/shipMax={lz['bridgeShipMaxDiffU8']:.0f} | streaks>90={lz['solidStreakOverOpaquePx']} | nightBay p99={nb['p99BayLuma']:.1f}",
         g4["checks"]["lightningZOrderBehindBridgeAndShip"] and g4["checks"]["nightBayOverexposureControlled"]),
    ]
    for idx, (dtitle, dim, dsub, dok) in enumerate(diag_cards):
        px = margin + idx * (c3w + gap)
        draw.rounded_rectangle([px, y, px + c3w, y + r3_h], radius=8, fill=BG_CARD, outline=PASS_BD if dok else FAIL_BD, width=2)
        draw.text((px + 10, y + 8), dtitle, font=f_lbl, fill=TEXT_PRI)
        rim = fit_img(dim, c3w - 16, r3_h - 54)
        board.paste(rim, (px + (c3w - rim.width) // 2, y + 30))
        draw.text((px + 10, y + r3_h - 21), dsub[:82], font=f_mono, fill=PASS_FG if dok else FAIL_FG)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


def render_board_05_hd2k_sharpness_and_stages(
    out_path: Path,
    gates: Dict[str, Any],
    frames: Dict[str, str],
) -> None:
    g6 = gates["gate6_iq_dof_stages_porters"]
    sh = g6["sharpnessLapVar4"]
    dof = g6["dofSymmetry"]
    sr = g6["stageRegression"]
    pr = g6["nightRainPorters22_4h"]

    board_w = 1920
    margin = 22
    gap = 14
    f_sec = load_font(15, bold=True)
    f_lbl = load_font(12, bold=True)
    f_mono = load_font(11, bold=False, mono=True)

    r1_h, r2_h = 370, 395
    board_h = 112 + margin + 26 + r1_h + gap + 26 + r2_h + margin
    board = Image.new("RGB", (board_w, board_h), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    dm_d = pr.get("dockMain", {}).get("relDeltaPct")
    du_d = pr.get("dockUpper", {}).get("relDeltaPct")
    chips = [
        (f"z1 LapRatio={sh['zoom1_ratio']:.2f}x (<=1.35)", g6["checks"]["zoom1LapVar4RatioLE135"]),
        (f"z2 LapRatio={sh['zoom2_ratio']:.2f}x (>=4.0)", g6["checks"]["zoom2LapVar4RatioGE40"]),
        (f"Native 2K/756={sh['native2kVsBilinear756'].get('ratio',0):.2f}x", True),
        (f"DoF top={dof['topBandLapRatio']:.3f} bot={dof['botBandLapRatio']:.3f}", g6["checks"]["dofTopAndBottomActiveSymmetric"]),
        (f"C2/W1 fire={sr['center2Wonder1']['rooftopFireballPixels']}px", g6["checks"]["center2Wonder1RoofFireSuppressed"]),
        (f"S2->S0 sparks={sr['allStages2To0SparkPrune'].get('sparksAfterDropState')}", g6["checks"]["stage2ToStage0ZeroSparks"]),
        (f"Porters {dm_d}% / {du_d}%", g6["checks"]["nightRainDualPorterLuminanceBalanced"]),
    ]
    y = draw_board_header(
        draw, board_w,
        "BOARD 05 · GATE 6 2.7K SHARPNESS (LapVar4), DoF SYMMETRY, STAGES & NIGHT-RAIN PORTERS",
        "200% NEAREST hd2k vs sd756 at zoom=1.0 & zoom=2.0, Top/Bot Tilt-Shift DoF, Center=2/Wonder=1 Roof Cleanup & L3 22.4h Dual Porter Luminance",
        g6["passed"], chips,
    ) + margin

    # Row 1: 4x 200% NEAREST Sharpness Crops (z1 sd756, z1 hd2k, z2 sd756, z2 hd2k)
    draw.text((margin, y), "1. 200% NEAREST hd2k vs sd756 SHARPNESS AT zoom=1.0 (RGSS ANTI-ALIAS) & zoom=2.0 (NATIVE 2.7K DETAIL)", font=f_sec, fill=ACCENT_GOLD)
    y += 26
    c4w = (board_w - margin * 2 - gap * 3) // 4
    sharp_cards = [
        ("zoom=1.0 · sd756 (200% NEAREST)", frames["z1_sd756_dofOn"], f"LapVar4 = {sh['zoom1_sd756']:.1f}", None),
        ("zoom=1.0 · hd2k (200% NEAREST)", frames["z1_hd2k_dofOn"], f"LapVar4 = {sh['zoom1_hd2k']:.1f} | ratio={sh['zoom1_ratio']:.2f}x (<=1.35)", g6["checks"]["zoom1LapVar4RatioLE135"]),
        ("zoom=2.0 · sd756 (200% NEAREST)", frames["z2_sd756"], f"LapVar4 = {sh['zoom2_sd756']:.1f}", None),
        ("zoom=2.0 · hd2k (200% NEAREST)", frames["z2_hd2k"], f"LapVar4 = {sh['zoom2_hd2k']:.1f} | ratio={sh['zoom2_ratio']:.2f}x (>=4.0)", g6["checks"]["zoom2LapVar4RatioGE40"]),
    ]
    for idx, (stitle, fpath, ssub, sok) in enumerate(sharp_cards):
        px = margin + idx * (c4w + gap)
        im_s = load_rgb(Path(fpath))
        zimg, _ = nearest_crop_zoom(im_s, im_s.shape[1] // 2, im_s.shape[0] // 2, c4w - 16, r1_h - 62, zoom=2)
        bd = BORDER if sok is None else (PASS_BD if sok else FAIL_BD)
        draw.rounded_rectangle([px, y, px + c4w, y + r1_h], radius=8, fill=BG_CARD, outline=bd, width=2 if sok is not None else 1)
        draw.text((px + 10, y + 8), stitle, font=f_lbl, fill=TEXT_PRI)
        board.paste(zimg, (px + (c4w - zimg.width) // 2, y + 32))
        draw.text((px + 10, y + r1_h - 22), ssub, font=f_mono, fill=PASS_FG if sok is True else (FAIL_FG if sok is False else TEXT_MUTED))

    y += r1_h + gap

    # Row 2: Stage Cleanup (center=2/wonder=1 + S0 clean) + Dual Night-Rain Porter Luminance 300% Crops
    draw.text((margin, y), "2. STAGE REGRESSION CLEANUP & L3 NIGHT-RAIN (22.4h) DUAL PORTER LUMINANCE BALANCE [-18%, +15%]", font=f_sec, fill=ACCENT_CYAN)
    y += 26

    # Card 1: Center=2 / Wonder=1 night rooftop crop
    c2w1_info = sr["center2Wonder1"]
    im_c2w1 = load_rgb(Path(frames["l2_center2_wonder1"]))
    rois = c2w1_info.get("roofRoisVp") or []
    if rois:
        rx0, ry0, rx1, ry1 = rois[0]
        rcx, rcy = (rx0 + rx1) // 2, (ry0 + ry1) // 2
    else:
        rcx, rcy = im_c2w1.shape[1] // 2, int(im_c2w1.shape[0] * 0.38)
    z_c2w1, _ = nearest_crop_zoom(im_c2w1, rcx, rcy, c4w - 16, r2_h - 64, zoom=2)

    # Card 2: allStages=0 clean + DoF summary overlay
    im_s0 = fit_img(Image.open(frames["l2_s0_clean"]).convert("RGB"), c4w - 16, r2_h - 64)

    row2_cards: List[Tuple[str, Image.Image, str, bool]] = [
        ("Center=2, Wonder=1 (Night 200%)", z_c2w1,
         f"fireballs={c2w1_info['rooftopFireballPixels']}px sparks={c2w1_info['visibleSparks']} sup={c2w1_info['suppressesRoofFireOfZone']}",
         c2w1_info["passed"]),
        ("S2->S0 Spark Prune & DoF Bands", im_s0,
         f"sparks {sr['allStages2To0SparkPrune'].get('sparksBeforeDrop')}->{sr['allStages2To0SparkPrune'].get('sparksAfterDropState')} | DoF top={dof['topBandLapRatio']:.2f} bot={dof['botBandLapRatio']:.2f}",
         g6["checks"]["stage2ToStage0ZeroSparks"] and g6["checks"]["dofTopAndBottomActiveSymmetric"]),
    ]

    # Cards 3 & 4: dockMain & dockUpper 300% NEAREST Night-Rain 22.4h Porter Crops
    for rid, rtitle in [("dockMain", "L3 22.4h Rain · dockMain Porter"), ("dockUpper", "L3 22.4h Rain · dockUpper Porter")]:
        pm = pr.get(rid, {})
        fkey = f"nightRain_{rid}"
        if fkey in frames and os.path.isfile(frames[fkey]) and pm.get("charRectVp"):
            im_p = load_rgb(Path(frames[fkey]))
            cx0, cy0, cx1, cy1 = pm["charRectVp"]
            z_p, (dx0, dy0, _, _) = nearest_crop_zoom(im_p, (cx0 + cx1) // 2, (cy0 + cy1) // 2, c4w - 16, r2_h - 64, zoom=3)
            zdraw = ImageDraw.Draw(z_p)
            # Draw CHAR green box and GND cyan box in 3x zoomed coordinates
            bcol = PASS_FG if pm["passed"] else FAIL_FG
            zdraw.rectangle([(cx0 - dx0) * 3, (cy0 - dy0) * 3, (cx1 - dx0) * 3, (cy1 - dy0) * 3], outline=bcol, width=2)
            for (gx0, gy0, gx1, gy1) in (pm.get("groundRectsVp") or []):
                zdraw.rectangle([(gx0 - dx0) * 3, (gy0 - dy0) * 3, (gx1 - dx0) * 3, (gy1 - dy0) * 3], outline=ACCENT_CYAN, width=2)
            if pm.get("charLuma") is not None and pm.get("groundLuma") is not None and pm.get("relDeltaPct") is not None:
                sub = f"Y={pm['charLuma']:.1f} vs gnd={pm['groundLuma']:.1f} | Δ={pm['relDeltaPct']:+.1f}% ([-18,+15])"
            else:
                sub = f"Insufficient ROI px: char={pm.get('charPixels', 0)} gnd={pm.get('groundPixels', 0)}"
            row2_cards.append((f"{rtitle} (300%)", z_p, sub, bool(pm["passed"])))
        else:
            blank = Image.new("RGB", (c4w - 16, r2_h - 64), (24, 18, 22))
            row2_cards.append((f"{rtitle} (MISSING)", blank, "Porter capture unavailable", False))

    for idx, (ctitle, cim, csub, cok) in enumerate(row2_cards):
        px = margin + idx * (c4w + gap)
        draw.rounded_rectangle([px, y, px + c4w, y + r2_h], radius=8, fill=BG_CARD, outline=PASS_BD if cok else FAIL_BD, width=2)
        draw.text((px + 10, y + 8), ctitle, font=f_lbl, fill=TEXT_PRI)
        draw_pill(draw, (px + c4w - 64, y + 5), "PASS" if cok else "FAIL", f_mono, cok, pad_x=7, pad_y=2)
        board.paste(cim, (px + (c4w - cim.width) // 2, y + 32))
        draw.text((px + 10, y + r2_h - 22), csub[:62], font=f_mono, fill=PASS_FG if cok else FAIL_FG)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


def render_board_06_m4_audio_stress(
    out_path: Path,
    gates: Dict[str, Any],
    visual_extras: Dict[str, Any],
) -> None:
    g5 = gates["gate5_m4_audio_stress"]
    ad = visual_extras["audioData"]
    st = g5["stressTest"]
    th = g5["thunder515m"]

    W, H = 1920, 1140
    margin = 22
    gap = 18
    f_h2 = load_font(16, bold=True)
    f_sm = load_font(12, bold=False)
    f_smb = load_font(12, bold=True)
    f_mono = load_font(11, bold=False, mono=True)

    board = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    chips = [
        (f"Size={g5['scriptKB']:.2f}KB/<30KB", g5["checks"]["scriptSizeUnder30KB"]),
        (f"ExtAudioReq={len(g5['externalAudioRequests'])}", g5["checks"]["zeroExternalAudioRequests"]),
        (f"LoadWarn={len(g5['loadConsoleWarnings'])}", g5["checks"]["zeroConsoleWarningsOnLoad"]),
        (f"StressPeak={st['peak']:.4f} Clip={st['clippingSamples']}", g5["checks"]["stressTestPeakLE099AndZeroClip"]),
        (f"515m Onset={th['measuredOnsetSec']:.3f}s (err={th['onsetErrorSec']*1000:.1f}ms)", g5["checks"]["thunder515mPhysicalDelay"]),
        ("5 Weather Aliases", g5["checks"]["all5WeatherAliasesMapped"]),
        (f"Mute->Suspended={g5['liveMuteStateAfter220ms'].get('contextState')}", g5["checks"]["liveMuteAutoSuspended"]),
    ]
    top = draw_board_header(
        draw, W,
        "BOARD 06 · GATE 5 M4 v2 PROCEDURAL AUDIO STRESS, SPECTROGRAM & 515m THUNDER DELAY",
        "Chromium OfflineAudioContext PCM Verification: Extreme Concurrent Stress (L2+Storm+275m Thunder+Horn+Chime@1.0) & 515m Speed-of-Sound Delay",
        g5["passed"], chips,
    ) + margin

    col_w = (W - margin * 2 - gap) // 2
    row_h = (H - top - margin - gap) // 2
    boxes = [
        (margin, top, margin + col_w, top + row_h),
        (margin + col_w + gap, top, W - margin, top + row_h),
        (margin, top + row_h + gap, margin + col_w, H - margin),
        (margin + col_w + gap, top + row_h + gap, W - margin, H - margin),
    ]
    for bx in boxes:
        draw.rounded_rectangle(bx, radius=10, fill=BG_CARD, outline=BORDER, width=2)

    # Panel 1: Extreme Concurrent Stress Stereo PCM Waveform
    x0, y0, x1, y1 = boxes[0]
    draw.text((x0 + 18, y0 + 12), "1. Extreme Concurrent Stress Test — Stereo PCM Waveform (vol=1.0)", font=f_h2, fill=TEXT_PRI)
    draw.text((x0 + 18, y0 + 34), f"L2 + Storm + 275m Thunder + Raid Horn + Wonder Chime | Peak={st['peak']:.5f} (<=0.99) | Clipped={st['clippingSamples']} | RMS={st['rms']:.4f}", font=f_sm, fill=PASS_FG if g5["checks"]["stressTestPeakLE099AndZeroClip"] else FAIL_FG)
    px0, py0, px1, py1 = x0 + 58, y0 + 62, x1 - 20, y1 - 44
    draw.rectangle([px0, py0, px1, py1], fill=(12, 16, 26), outline=BORDER, width=1)
    mid_y = (py0 + py1) * 0.5
    amp_h = (py1 - py0) * 0.45

    # Redline ceiling markers at +/-0.99 and soft-clip knee at +/-0.94
    for lv, col, lbl in [(0.99, FAIL_FG, "+0.99"), (-0.99, FAIL_FG, "-0.99"), (0.94, ACCENT_GOLD, "+0.94"), (-0.94, ACCENT_GOLD, "-0.94"), (0.0, (56, 70, 94), " 0.00")]:
        gy = mid_y - lv * amp_h
        draw.line([px0, gy, px1, gy], fill=col, width=1)
        draw.text((x0 + 10, gy - 6), lbl, font=f_mono, fill=col if lv != 0 else TEXT_MUTED)

    sl, sr_arr, s_sr = ad["stressL"], ad["stressR"], ad["stressSr"]
    cols = max(1, int(px1 - px0))
    spp = max(1, len(sl) // cols)
    for c in range(cols):
        i0, i1 = c * spp, min(len(sl), (c + 1) * spp)
        if i1 <= i0:
            continue
        p_hi = float(np.max(sl[i0:i1]))
        p_lo = float(np.min(sl[i0:i1]))
        r_hi = float(np.max(sr_arr[i0:i1]))
        r_lo = float(np.min(sr_arr[i0:i1]))
        cx = px0 + c
        draw.line([cx, mid_y - p_hi * amp_h, cx, mid_y - p_lo * amp_h], fill=(64, 188, 236), width=1)
        draw.line([cx, mid_y - r_hi * amp_h, cx, mid_y - r_lo * amp_h], fill=(238, 174, 72), width=1)
    dur_s = len(sl) / max(s_sr, 1)
    for sec in range(0, int(math.ceil(dur_s)) + 1):
        gx = px0 + min(1.0, sec / max(dur_s, 1e-6)) * (px1 - px0)
        draw.text((gx - 8, py1 + 6), f"{sec:.0f}s", font=f_mono, fill=TEXT_MUTED)

    # Panel 2: Extreme Concurrent Stress STFT Spectrogram
    x0, y0, x1, y1 = boxes[1]
    draw.text((x0 + 18, y0 + 12), "2. Extreme Concurrent Stress Test — STFT Spectrogram (0 - 4500 Hz)", font=f_h2, fill=TEXT_PRI)
    draw.text((x0 + 18, y0 + 34), "Broadband Storm + Thunder Crack (0.90s) + 92.5Hz Horn Formants + Dmaj9 Chime Harmonics (Zero Hard-Clip Aliases)", font=f_sm, fill=TEXT_MUTED)
    sx0, sy0, sx1, sy1 = x0 + 62, y0 + 62, x1 - 20, y1 - 44
    _, stft_db = compute_stft_db(ad["stressM"], s_sr, nfft=2048, hop=256, max_hz=4500.0)
    lut = magma_lut()
    norm = np.clip((stft_db - (-72.0)) / 60.0, 0.0, 1.0)
    spec_rgb = lut[(norm[::-1, :] * 255.0).astype(np.uint8)]
    spec_im = Image.fromarray(spec_rgb, mode="RGB").resize((sx1 - sx0, sy1 - sy0), Image.Resampling.BILINEAR)
    board.paste(spec_im, (sx0, sy0))
    draw.rectangle([sx0, sy0, sx1, sy1], outline=BORDER, width=1)
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        hz = int(round(4500.0 * (1.0 - frac)))
        draw.text((x0 + 10, sy0 + frac * (sy1 - sy0 - 12)), f"{hz:4d}Hz", font=f_mono, fill=TEXT_MUTED)
    for sec in range(0, int(math.ceil(dur_s)) + 1):
        gx = sx0 + min(1.0, sec / max(dur_s, 1e-6)) * (sx1 - sx0)
        draw.text((gx - 8, sy1 + 6), f"{sec:.0f}s", font=f_mono, fill=TEXT_MUTED)

    # Panel 3: 515m Thunder Physical Speed-of-Sound Delay Waveform & Envelope
    x0, y0, x1, y1 = boxes[2]
    draw.text((x0 + 18, y0 + 12), "3. 515m Thunder Physical Speed-of-Sound Delay Envelope (c = 343 m/s)", font=f_h2, fill=TEXT_PRI)
    draw.text((x0 + 18, y0 + 34), f"Expected={th['expectedDelaySec']:.4f}s | Onset={th['measuredOnsetSec']:.4f}s (err={th['onsetErrorSec']*1000:.1f}ms < 80ms) | GapRMS={th['gapRms']:.6f} (<1e-4)", font=f_sm, fill=PASS_FG if g5["checks"]["thunder515mPhysicalDelay"] else FAIL_FG)
    tx0, ty0, tx1, ty1 = x0 + 58, y0 + 62, x1 - 20, y1 - 44
    draw.rectangle([tx0, ty0, tx1, ty1], fill=(12, 16, 26), outline=BORDER, width=1)
    t_max = 5.2

    def tx(sec: float) -> float:
        return tx0 + max(0.0, min(1.0, sec / t_max)) * (tx1 - tx0)

    t_mid = (ty0 + ty1) * 0.5
    t_amp = (ty1 - ty0) * 0.44
    draw.rectangle([tx(0.0), ty0 + 1, tx(th["expectedDelaySec"]), ty1 - 1], fill=(22, 26, 42))
    for sec in [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]:
        gx = tx(sec)
        draw.line([gx, ty0, gx, ty1], fill=GRID_COL, width=1)
        draw.text((gx - 10, ty1 + 6), f"{sec:.1f}s", font=f_mono, fill=TEXT_MUTED)
    draw.line([tx0, t_mid, tx1, t_mid], fill=(50, 64, 88), width=1)
    draw.text((x0 + 12, ty0 + 10), "+L Ch", font=f_mono, fill=ACCENT_CYAN)
    draw.text((x0 + 12, ty1 - 22), "-R Ch", font=f_mono, fill=ACCENT_GOLD)

    tl, tr, t_sr = ad["thL"], ad["thR"], ad["thSr"]
    tcols = max(1, int(tx1 - tx0))
    ntot = int(min(len(tl), t_max * t_sr))
    tspp = max(1, ntot // tcols)
    for c in range(tcols):
        i0, i1 = c * tspp, min(ntot, (c + 1) * tspp)
        if i1 <= i0:
            continue
        pl = float(np.max(np.abs(tl[i0:i1])))
        pr_v = float(np.max(np.abs(tr[i0:i1])))
        cx = tx0 + c
        if pl > 0.002:
            draw.line([cx, t_mid - pl * t_amp, cx, t_mid], fill=(52, 165, 210), width=1)
        if pr_v > 0.002:
            draw.line([cx, t_mid, cx, t_mid + pr_v * t_amp], fill=(215, 152, 62), width=1)

    t_env, env_l, env_r = ad["tEnv"], ad["envL"], ad["envR"]
    pts_l = [(tx(float(tt)), t_mid - float(ev) * t_amp * 1.45) for tt, ev in zip(t_env, env_l) if tt <= t_max]
    pts_r = [(tx(float(tt)), t_mid + float(ev) * t_amp * 1.45) for tt, ev in zip(t_env, env_r) if tt <= t_max]
    if len(pts_l) > 2:
        draw.line(pts_l, fill=ACCENT_CYAN, width=2)
        draw.line(pts_r, fill=ACCENT_GOLD, width=2)

    on_x = tx(th["measuredOnsetSec"])
    draw.line([on_x, ty0, on_x, ty1], fill=FAIL_FG, width=2)
    draw.text((tx(0.05), ty0 + 8), "t=0.00s Flash", font=f_smb, fill=ACCENT_GOLD)
    draw.text((tx(0.26), ty0 + 30), "515m / 343 m/s = 1.5015s gap (<1e-4)", font=f_mono, fill=ACCENT_GOLD)
    draw.text((on_x + 6, ty0 + 8), f"Onset {th['measuredOnsetSec']:.3f}s", font=f_smb, fill=FAIL_FG)

    # Panel 4: All 5 Weather Spectral Band Bars + Aliases & Live Suspend Matrix
    x0, y0, x1, y1 = boxes[3]
    draw.text((x0 + 18, y0 + 12), "4. 5-Weather Spectral Band Energy & Aliases / Live Suspend Audit", font=f_h2, fill=TEXT_PRI)
    draw.text((x0 + 18, y0 + 34), "Clear / Drizzle(rain) / Thunderstorm(storm) / Blizzard(snow) / Autumn — Zero External Audio Files", font=f_sm, fill=TEXT_MUTED)
    bx0, by0, bx1, by1 = x0 + 58, y0 + 62, x1 - 20, y1 - 118
    draw.rectangle([bx0, by0, bx1, by1], fill=(12, 16, 26), outline=BORDER, width=1)

    b_keys = [("sub", "SUB 20-120"), ("low", "LOW 120-500"), ("mid", "MID 500-2k"), ("high", "HIGH 2k-12k")]
    w_specs = [
        ("clear", (130, 170, 210)),
        ("drizzle", ACCENT_CYAN),
        ("thunderstorm", FAIL_FG),
        ("blizzard", ACCENT_VIOLET),
        ("autumn", ACCENT_GOLD),
    ]
    b_db_min, b_db_max = -66.0, -8.0

    def by_fn(db: float) -> float:
        return by1 - (max(b_db_min, min(b_db_max, db)) - b_db_min) / (b_db_max - b_db_min) * (by1 - by0)

    for dbt in [-60, -50, -40, -30, -20, -10]:
        gy = by_fn(dbt)
        draw.line([bx0, gy, bx1, gy], fill=GRID_COL, width=1)
        draw.text((x0 + 10, gy - 6), f"{dbt:3d}dB", font=f_mono, fill=TEXT_MUTED)

    gw = (bx1 - bx0) / len(b_keys)
    bw = (gw - 32) / len(w_specs)
    wb = g5.get("weatherBands") or {}
    for bi, (bk, blbl) in enumerate(b_keys):
        gx0 = bx0 + bi * gw + 16
        for wi, (wk, wcol) in enumerate(w_specs):
            db_v = float(wb.get(wk, {}).get("bandDb", {}).get(bk, -66.0))
            rx0 = gx0 + wi * bw + 2
            rx1 = rx0 + bw - 4
            ry0 = min(by1 - 3, by_fn(db_v))
            draw.rounded_rectangle([rx0, ry0, rx1, by1 - 1], radius=2, fill=wcol)
        draw.text((gx0 + 14, by1 + 6), blbl, font=f_mono, fill=TEXT_PRI)

    # Legend + Alias & Suspend Matrix at bottom of Panel 4
    ly = by1 + 28
    for wi, (wk, wcol) in enumerate(w_specs):
        lx = x0 + 20 + wi * 174
        draw.rectangle([lx, ly + 2, lx + 11, ly + 13], fill=wcol)
        draw.text((lx + 16, ly), wk, font=f_mono, fill=TEXT_PRI)

    al_ok = g5["checks"]["all5WeatherAliasesMapped"]
    al_items = [f"{a['input']}->{a['normalized']}" for a in (g5.get("weatherAliases") or [])]
    line1 = " | ".join(al_items[:4])
    line2 = " | ".join(al_items[4:])
    draw.text((x0 + 20, ly + 22), f"Aliases ({'PASS' if al_ok else 'FAIL'}): {line1}", font=f_mono, fill=PASS_FG if al_ok else FAIL_FG)
    if line2:
        draw.text((x0 + 20, ly + 36), f"  {line2}", font=f_mono, fill=PASS_FG if al_ok else FAIL_FG)
    sus = g5.get("liveMuteStateAfter220ms") or {}
    draw.text(
        (x0 + 20, ly + (50 if line2 else 42)),
        f"Live Auto-Suspend (>220ms mute): state={sus.get('contextState')} voices={sus.get('activeVoices')} | Size={g5['scriptBytes']:,}B ({g5['scriptKB']:.2f}KB<30KB)",
        font=f_mono,
        fill=PASS_FG if g5["checks"]["liveMuteAutoSuspended"] else FAIL_FG,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


# =============================================================================
# Summary Printer & Main CLI Entry Point
# =============================================================================
def print_summary_table(report: Dict[str, Any]) -> None:
    print("\n" + "=" * 88)
    print(f"  STARFIRE WB2 AUTOMATED QA GATE REPORT  |  OVERALL: {'PASS' if report['overallPass'] else 'FAIL'}")
    print("=" * 88)
    for gkey, gval in report["gates"].items():
        status = "PASS" if gval["passed"] else "FAIL"
        print(f"\n[{status}] {gval['name']}")
        for ck, ok in gval["checks"].items():
            print(f"    [{'PASS' if ok else 'FAIL'}] {ck}")
    print("\nKey Quantitative Measurements:")
    g1 = report["gates"]["gate1_runtime_hud_controls"]
    g2 = report["gates"]["gate2_m1_shadows_align_walkers"]
    g3 = report["gates"]["gate3_m2_rigid_cloth"]
    g4 = report["gates"]["gate4_m3_water_reflection"]
    g5 = report["gates"]["gate5_m4_audio_stress"]
    g6 = report["gates"]["gate6_iq_dof_stages_porters"]
    print(f"  Gate 1 | HUD={g1['hudOverflow']['hudScrollH']}/{g1['hudOverflow']['hudClientH']}px doc={g1['hudOverflow']['docScrollH']}/{g1['hudOverflow']['innerH']}px | rAF={g1['rafAudit']['activeRafLoops']} GL2={g1['rafAudit']['activeWebGL2Contexts']} | controls={g1['controlsPassed']}/{g1['controlsTested']} | errs={g1['errors']['consoleErrors']}/{g1['errors']['pageErrors']}/{g1['errors']['httpErrors']}/{g1['errors']['requestFailed']}")
    print(f"  Gate 2 | 09:30 ch={g2['sunSweep']['0930NonZeroChannels']} | skyLeak comp={g2['skyLeakage']['compiled']['maxSkyLeakageU8']}/255 live={g2['skyLeakage']['live0930SkyMaxDiff']}/255 | alignOK={g2['alignment']['allLandmarksPassed']} | pauseObs={g2['liveActorPauseAudit']['pausedObservations']} viol={g2['liveActorPauseAudit']['idleFrameViolationsCount']}")
    print(f"  Gate 3 | extMean={g3['exteriorMeanAbsDiff']:.6f} extMax={g3['exteriorMaxAbsDiff']} changedBG={g3['changedBgPixels']}px | intChanged={g3['interiorChangedPx']}px intMax={g3['interiorMaxDiff']}")
    print(f"  Gate 4 | waterHoles={g4['waterMaskHoles']['totalInteriorHoles']} | nonWaterLeak={g4['maxNonWaterLeakU8']}/255 dockFgLeak={g4['maxDockFgLeakU8']}/255 | noonWaterDiff={g4['reflectionDiffByTime']['noon']['waterMeanDiff']} | nightBay p99={g4['nightBayBrightness']['p99BayLuma']} (>230={g4['nightBayBrightness']['overexposedBayPct']}%) | ltOpaqueStreaks={g4['lightningZOrder']['solidStreakOverOpaquePx']}")
    print(f"  Gate 5 | audioSize={g5['scriptBytes']}B ({g5['scriptKB']}KB) | stressPeak={g5['stressTest']['peak']} clip={g5['stressTest']['clippingSamples']} | 515mOnset={g5['thunder515m']['measuredOnsetSec']}s (err={g5['thunder515m']['onsetErrorSec']}s, gapRMS={g5['thunder515m']['gapRms']}) | muteState={g5['liveMuteStateAfter220ms'].get('contextState')}")
    print(f"  Gate 6 | LapVar4 z1={g6['sharpnessLapVar4']['zoom1_ratio']}x (<=1.35) z2={g6['sharpnessLapVar4']['zoom2_ratio']}x (>=4.0) native2K={g6['sharpnessLapVar4']['native2kVsBilinear756'].get('ratio')}x | DoF top={g6['dofSymmetry']['topBandLapRatio']} bot={g6['dofSymmetry']['botBandLapRatio']} | C2/W1 fire={g6['stageRegression']['center2Wonder1']['rooftopFireballPixels']}px | S2->S0 sparks={g6['stageRegression']['allStages2To0SparkPrune'].get('sparksAfterDropState')} | Porters dockMain={g6['nightRainPorters22_4h'].get('dockMain',{}).get('relDeltaPct')}% dockUpper={g6['nightRainPorters22_4h'].get('dockUpper',{}).get('relDeltaPct')}%")
    print("=" * 88 + "\n")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="wb2_qa_gate.py",
        description="Starfire WB2 Flagship Automated 6-Gate QA Verification & 6-Board Renderer",
    )
    ap.add_argument("--page", required=True, help="Relative or absolute path to WB2 HTML page (e.g. poc_wb2_bronze_flagship.html)")
    ap.add_argument("--manifest", required=True, help="Relative or absolute path to compiled wb2_manifest.json")
    ap.add_argument("--out-dir", required=True, help="Output directory for wb2_qa_report.json and 6 QA PNG boards")
    ap.add_argument("--raw-dir", default=None, help="Optional Blender raw AOV directory (for extra whitebox shift verification)")
    ap.add_argument("--repo-root", default=None, help="Repository root to serve over local HTTP (defaults to parent of tools/wb2_pipeline)")
    ap.add_argument("--viewport", default="1280x720", help="Browser viewport WxH (default 1280x720)")
    ap.add_argument("--keep-frames", action="store_true", help="Keep raw intermediate PNG captures under <out_dir>/frames/")
    return ap.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    t_start = time.time()
    args = parse_args(argv)

    repo_root = Path(args.repo_root).resolve() if args.repo_root else Path(__file__).resolve().parents[2]
    page_path = Path(args.page)
    if not page_path.is_absolute():
        cand = repo_root / page_path
        page_path = cand.resolve() if cand.is_file() else page_path.resolve()
    manifest_path = Path(args.manifest)
    if not manifest_path.is_absolute():
        cand = repo_root / manifest_path
        manifest_path = cand.resolve() if cand.is_file() else manifest_path.resolve()

    if not page_path.is_file():
        print(f"[ERROR] Page not found: {page_path}", file=sys.stderr)
        return 2
    if not manifest_path.is_file():
        print(f"[ERROR] Manifest not found: {manifest_path}", file=sys.stderr)
        return 2

    raw_dir = Path(args.raw_dir).resolve() if args.raw_dir else None
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    m_vp = re.match(r"^(\d+)x(\d+)$", str(args.viewport).strip().lower())
    if not m_vp:
        print(f"[ERROR] Invalid --viewport format: {args.viewport!r} (expected WxH)", file=sys.stderr)
        return 2
    vp_w, vp_h = int(m_vp.group(1)), int(m_vp.group(2))

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_dir = manifest_path.parent

    # Load core static asset maps once
    l2_oid = load_oid(manifest_dir / manifest["l2"]["assets"]["objectId"])
    l3_oid = load_oid(manifest_dir / manifest["l3"]["assets"]["objectId"])
    l3_walk_data = json.loads((manifest_dir / manifest["l3"]["walkPathsFile"]).read_text(encoding="utf-8"))
    actor_sheets = load_actor_sheets_info(manifest, manifest_dir)

    # Start ephemeral local HTTP server on repo_root
    server, port = start_ephemeral_server(repo_root)
    rel_page = page_path.relative_to(repo_root).as_posix()
    rel_manifest = "./" + manifest_path.relative_to(repo_root).as_posix()
    target_url = f"http://127.0.0.1:{port}/{quote(rel_page, safe='/')}?manifest={quote(rel_manifest, safe='./-_')}"
    print(f"[QA] Serving {repo_root} on 127.0.0.1:{port}")
    print(f"[QA] Target URL: {target_url}")

    tmp_ctx = None
    if args.keep_frames:
        frames_dir = out_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="wb2_qa_frames_")
        frames_dir = Path(tmp_ctx.name)

    try:
        session = run_browser_qa_session(
            url=target_url,
            manifest=manifest,
            manifest_dir=manifest_dir,
            actor_sheets=actor_sheets,
            l2_oid=l2_oid,
            l3_oid=l3_oid,
            l3_walk_data=l3_walk_data,
            frames_dir=frames_dir,
            viewport_w=vp_w,
            viewport_h=vp_h,
        )

        gates, visual_extras = evaluate_all_gates(
            session=session,
            manifest=manifest,
            manifest_dir=manifest_dir,
            repo_root=repo_root,
            raw_dir=raw_dir,
            actor_sheets=actor_sheets,
            l2_oid=l2_oid,
            l3_oid=l3_oid,
            l3_walk_data=l3_walk_data,
        )

        # Render all 6 publication-grade visual QA boards
        print("[QA] Rendering 6 publication-grade visual QA boards...")
        b1 = out_dir / "board_01_overview_and_m1_shadows.png"
        b2 = out_dir / "board_02_walkers_300pct.png"
        b3 = out_dir / "board_03_m2_rigid_cloth_200pct.png"
        b4 = out_dir / "board_04_m3_water_reflection.png"
        b5 = out_dir / "board_05_hd2k_sharpness_and_stages.png"
        b6 = out_dir / "board_06_m4_audio_stress.png"

        render_board_01_overview_and_m1_shadows(b1, gates, session["frames"], l2_oid, l3_oid, visual_extras)
        render_board_02_walkers_300pct(b2, gates, session["frames"], session, manifest)
        render_board_03_m2_rigid_cloth_200pct(b3, gates, session["frames"], visual_extras)
        render_board_04_m3_water_reflection(b4, gates, session["frames"], visual_extras)
        render_board_05_hd2k_sharpness_and_stages(b5, gates, session["frames"])
        render_board_06_m4_audio_stress(b6, gates, visual_extras)

        overall_pass = all(g["passed"] for g in gates.values())
        report = {
            "schemaVersion": SCHEMA_VERSION,
            "timestampUtc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsedSec": round(time.time() - t_start, 2),
            "pythonExecutable": sys.executable,
            "target": {
                "page": rel_page,
                "manifest": rel_manifest,
                "rawDir": str(raw_dir) if raw_dir else None,
                "viewport": [vp_w, vp_h],
            },
            "overallPass": overall_pass,
            "gatesSummary": {k: bool(v["passed"]) for k, v in gates.items()},
            "gates": gates,
            "boards": {
                "board_01_overview_and_m1_shadows": str(b1),
                "board_02_walkers_300pct": str(b2),
                "board_03_m2_rigid_cloth_200pct": str(b3),
                "board_04_m3_water_reflection": str(b4),
                "board_05_hd2k_sharpness_and_stages": str(b5),
                "board_06_m4_audio_stress": str(b6),
            },
        }

        report_path = out_dir / "wb2_qa_report.json"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[QA] Report written -> {report_path}")
        print_summary_table(report)
        return 0 if overall_pass else 1
    finally:
        server.shutdown()
        server.server_close()
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
