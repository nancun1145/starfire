#!/usr/bin/env python3
"""
Starfire Module 6 — Reusable Automated Visual Regression QA Harness
===================================================================

Single-command visual regression and runtime integrity auditor designed for
Starfire WebGL2 / PixiJS / Canvas scenes (e.g. exp_tech_lab/tech_frontier_poc.html,
poc_style_e_cinema_exp.html, and custom HTML fixtures).

Dual-Python Environment Support
-------------------------------
This harness transparently handles split Python environments (for example,
`/usr/bin/python3` having Pillow + NumPy while `/opt/pyenv/shims/python3` has
Playwright) as well as unified environments where all packages share one Python:
- Invoking with `/usr/bin/python3 exp_tech_lab/qa_verify_harness.py ...` runs
  image analysis natively and delegates browser capture to the Playwright Python
  via an internal worker mode (`--_playwright-worker`) only when needed.
- Invoking with `/opt/pyenv/shims/python3 exp_tech_lab/qa_verify_harness.py ...`
  automatically forwards orchestration to the Pillow/NumPy Python while keeping
  itself as the Playwright worker.
- In a unified environment (`playwright` + `PIL` + `numpy`), everything executes
  in-process with zero subprocess overhead.

Five Configurable Automated QA Checks
-------------------------------------
1. Check 1 (`--check-bg-rigidity`)  : 10x Background Rigidity Diff (mean <= 0.01)
2. Check 2 (`--check-char-luma`)    : Character-to-Ground Rec.709 Luminance Ratio (-18%..+15%)
3. Check 3 (`--check-ocean-warm`)   : Aquatic / Ocean Zero-Warm-Color Redline (warm_pct == 0.0000%)
4. Check 4 (`--check-runtime`)      : Zero Console/Page/HTTP Errors & Single-Active WebGL2/rAF Ticker Audit
5. Check 5 (`--out-dir`)            : Automated 200% Nearest-Neighbor Zoom QA Board & Machine-Readable JSON Report

Exit Codes
----------
  0 — All enabled QA checks PASSED
  1 — One or more enabled QA checks FAILED
  2 — Configuration, environment, or fatal execution error
"""

from __future__ import annotations

import argparse
import copy
import datetime
import functools
import http.server
import importlib.util
import json
import math
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


SCHEMA_VERSION = "1.0"

DEFAULT_CONFIG: Dict[str, Any] = {
    "target": {
        "url": None,
        "serveDir": None,
        "page": None,
        "viewport": {"width": 1280, "height": 720},
        "deviceScaleFactor": 1.0,
        "screenshotSelector": None,
        "waitUntil": "load",
        "waitReadyExpr": None,
        "waitReadyTimeoutMs": 30000,
        "screenshotTimeoutMs": 120000,
        "settleMs": 500,
        "postEvalDelayMs": 100,
        "evalAfterLoad": None,
        "evalSetup": None,
        "browserArgs": [
            "--enable-unsafe-swiftshader",
            "--enable-webgl",
            "--ignore-gpu-blocklist",
        ],
    },
    "offline": {
        "frameA": None,
        "frameB": None,
        "extraFrames": [],
        "oceanFrame": None,
    },
    "checks": {
        "bgRigidity": {
            "enabled": False,
            "evalBeforeA": None,
            "evalBeforeB": None,
            "extraFrameEvals": [],
            "deltaMs": 400,
            "excludeRects": [],
            "includeRects": [],
            "maxMean": 0.01,
            "maxPeak": None,
            "diffAmplify": 10.0,
        },
        "charLuma": {
            "enabled": False,
            "frame": "frameA",
            "minDeltaPct": -18.0,
            "maxDeltaPct": 15.0,
            "ignoreNearWhite": False,
            "ignoreNearBlack": False,
            "whiteThreshold": 250,
            "blackThreshold": 5,
            "pairs": [],
        },
        "oceanWarm": {
            "enabled": False,
            "frame": "auto",
            "oceanUrl": None,
            "oceanEval": None,
            "oceanWaitMs": 350,
            "oceanRect": None,
            "excludeRects": [],
            "rRatio": 1.15,
            "rDiffMin": 18.0,
            "rMin": 40.0,
            "maxWarmPct": 0.0,
        },
        "runtime": {
            "enabled": False,
            "auditWindowMs": 800,
            "maxConsoleErrors": 0,
            "maxPageErrors": 0,
            "maxHttpErrors": 0,
            "maxRequestFailed": 0,
            "maxTickers": 1,
            "minTickers": 0,
            "maxWebGLContexts": 1,
            "requireWebGL2": False,
            "ignoreHttpUrlPatterns": [],
            "ignoreRequestFailedPatterns": [],
        },
        "board": {
            "enabled": True,
            "zoomFactor": 2,
            "zoomRois": [],
            "boardWidth": 1800,
        },
    },
    "outDir": "./qa_output",
}


# =============================================================================
# Pre-load Browser Instrumentation Script (Check 4: WebGL2 + rAF Ticker Audit)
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
    frames: new Map(), // frameTsKey -> { ts, count, chainCount }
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

  // WebGL / WebGL2 Context Tracker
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
        canvas.addEventListener('webglcontextlost', () => {
          rec.explicitlyLost = true;
        });
        canvas.addEventListener('webglcontextrestored', () => {
          rec.explicitlyLost = false;
        });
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
    // Find largest k such that at least 2 animation frames had >= k concurrent rAF callbacks.
    // This catches steady or alternating multi-ticker leaks while ignoring a 1-frame UI blip.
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
      // Feature-detection scratch canvases (e.g. PixiJS isWebGLSupported) are unattached and <=4x4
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
      const chainCounts = [];
      for (const b of auditWindow.frames.values()) {
        counts.push(b.count);
        chainCounts.push(b.chainCount);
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
# Dual-Python Auto-Discovery Helpers
# =============================================================================
def _has_modules(modules: Sequence[str]) -> bool:
    for m in modules:
        if importlib.util.find_spec(m) is None:
            return False
    return True


def _find_python_with(
    modules: Sequence[str],
    preferred: Optional[str] = None,
    env_var: Optional[str] = None,
) -> Optional[str]:
    candidates: List[str] = []
    if preferred:
        candidates.append(preferred)
    if env_var and os.environ.get(env_var):
        candidates.append(os.environ[env_var])
    candidates.append(sys.executable)
    candidates.extend([
        "/usr/bin/python3",
        "/opt/pyenv/shims/python3",
        shutil.which("python3") or "",
        "/usr/local/bin/python3",
    ])

    seen: set[str] = set()
    import_stmt = "import " + ", ".join(modules)
    for cand in candidates:
        if not cand:
            continue
        norm = os.path.abspath(cand)
        if norm in seen or not os.path.isfile(norm):
            continue
        seen.add(norm)
        if os.path.samefile(norm, sys.executable):
            if _has_modules(modules):
                return norm
            continue
        try:
            res = subprocess.run(
                [norm, "-c", import_stmt],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=12,
            )
            if res.returncode == 0:
                return norm
        except Exception:
            continue
    return None


# =============================================================================
# Quiet Ephemeral Static HTTP Server (for --serve-dir)
# =============================================================================
class _QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".wasm": "application/wasm",
        ".ktx2": "image/ktx2",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".glb": "model/gltf-binary",
        ".gltf": "model/gltf+json",
        ".woff2": "font/woff2",
        ".mp3": "audio/mpeg",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
    }

    def log_message(self, format: str, *args: Any) -> None:
        return


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _start_ephemeral_server(serve_dir: str) -> Tuple[_ThreadingHTTPServer, int]:
    directory = os.path.abspath(serve_dir)
    if not os.path.isdir(directory):
        raise FileNotFoundError(f"--serve-dir does not exist or is not a directory: {directory}")
    handler = functools.partial(_QuietStaticHandler, directory=directory)
    server = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    return server, port


# =============================================================================
# Playwright Capture Worker (runs in-process OR via --_playwright-worker)
# =============================================================================
def _eval_js_snippet(page: Any, code: str) -> Any:
    """Evaluate either a single JS expression or multi-statement/async JS snippet."""
    return page.evaluate(
        """async (src) => {
            const AsyncFn = Object.getPrototypeOf(async function () {}).constructor;
            const trimmed = String(src || '').trim();
            if (!trimmed) return null;
            const looksLikeStmt = /[;\\n]/.test(trimmed) || /^\\s*(const|let|var|if|for|while|return|try)\\b/.test(trimmed);
            if (!looksLikeStmt) {
                try {
                    const exprFn = new AsyncFn('return (' + trimmed + ');');
                    return await exprFn();
                } catch (_) {
                    // Fallback to statement body
                }
            }
            const bodyFn = new AsyncFn(trimmed);
            return await bodyFn();
        }""",
        code,
    )


def _flush_compositor(page: Any, delay_ms: int = 80, frames: int = 2) -> None:
    if delay_ms > 0:
        page.wait_for_timeout(delay_ms)
    try:
        page.evaluate(
            "(n) => window.__qaAudit ? window.__qaAudit.flushFrames(n) : Promise.resolve()",
            int(frames),
        )
    except Exception:
        pass


def _take_screenshot(page: Any, out_path: str, selector: Optional[str], timeout_ms: int = 120000) -> None:
    if selector:
        loc = page.locator(selector).first
        loc.wait_for(state="visible", timeout=min(30000, timeout_ms))
        box = loc.bounding_box(timeout=min(20000, timeout_ms))
        if box and box["width"] > 0 and box["height"] > 0:
            vp = page.viewport_size or {"width": int(box["x"] + box["width"]), "height": int(box["y"] + box["height"])}
            cx = max(0.0, float(box["x"]))
            cy = max(0.0, float(box["y"]))
            cw = min(float(vp["width"]) - cx, float(box["width"]))
            ch = min(float(vp["height"]) - cy, float(box["height"]))
            if cw > 0 and ch > 0:
                page.screenshot(
                    path=out_path,
                    clip={"x": cx, "y": cy, "width": cw, "height": ch},
                    animations="allow",
                    timeout=timeout_ms,
                )
                return
    page.screenshot(path=out_path, full_page=False, animations="allow", timeout=timeout_ms)


def run_playwright_capture(job: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute Playwright navigation, runtime/ticker audit, and frame captures.
    Uses ONLY stdlib + playwright so it runs inside /opt/pyenv/shims/python3.
    """
    from playwright.sync_api import sync_playwright

    target = job["target"]
    checks = job["checks"]
    out_dir = Path(job["outDir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    url = target["url"]
    vp = target.get("viewport") or {"width": 1280, "height": 720}
    dpr = float(target.get("deviceScaleFactor", 1.0))
    selector = target.get("screenshotSelector")
    wait_until = target.get("waitUntil", "load")
    wait_ready_expr = target.get("waitReadyExpr")
    wait_ready_timeout = int(target.get("waitReadyTimeoutMs", 30000))
    screenshot_timeout = int(target.get("screenshotTimeoutMs", 120000))
    settle_ms = int(target.get("settleMs", 500))
    post_eval_delay_ms = int(target.get("postEvalDelayMs", 100))
    eval_after_load = target.get("evalAfterLoad")
    eval_setup = target.get("evalSetup")
    browser_args = list(target.get("browserArgs") or [])

    console_errors: List[Dict[str, Any]] = []
    console_warnings: List[Dict[str, Any]] = []
    page_errors: List[str] = []
    http_errors: List[Dict[str, Any]] = []
    request_failed: List[Dict[str, Any]] = []

    runtime_cfg = checks.get("runtime", {})
    bg_cfg = checks.get("bgRigidity", {})
    ocean_cfg = checks.get("oceanWarm", {})

    ignore_http_re = [re.compile(p) for p in (runtime_cfg.get("ignoreHttpUrlPatterns") or [])]
    ignore_reqfail_re = [re.compile(p) for p in (runtime_cfg.get("ignoreRequestFailedPatterns") or [])]

    captured_frames: Dict[str, str] = {}
    extra_frames: List[Dict[str, str]] = []
    runtime_audit: Dict[str, Any] = {}
    post_capture_webgl: Dict[str, Any] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=browser_args)
        context = browser.new_context(
            viewport={"width": int(vp["width"]), "height": int(vp["height"])},
            device_scale_factor=dpr,
        )
        page = context.new_page()
        page.add_init_script(AUDIT_INIT_JS)

        def on_console(msg: Any) -> None:
            mtype = msg.type
            if mtype == "error":
                loc = msg.location or {}
                console_errors.append({
                    "text": msg.text,
                    "url": loc.get("url", ""),
                    "lineNumber": loc.get("lineNumber", None),
                })
            elif mtype == "warning":
                console_warnings.append({"text": msg.text})

        def on_pageerror(err: Any) -> None:
            page_errors.append(str(err))

        def on_response(resp: Any) -> None:
            if resp.status >= 400:
                rurl = resp.url
                if any(rx.search(rurl) for rx in ignore_http_re):
                    return
                http_errors.append({
                    "url": rurl,
                    "status": resp.status,
                    "statusText": resp.status_text,
                })

        def on_requestfailed(req: Any) -> None:
            rurl = req.url
            if any(rx.search(rurl) for rx in ignore_reqfail_re):
                return
            failure = req.failure
            fail_str = failure if isinstance(failure, str) else str(failure)
            request_failed.append({
                "url": rurl,
                "method": req.method,
                "failure": fail_str,
            })

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("response", on_response)
        page.on("requestfailed", on_requestfailed)

        # 1. Navigate to target URL
        page.goto(url, wait_until=wait_until, timeout=max(30000, wait_ready_timeout))

        # 2. Wait for optional page ready expression
        if wait_ready_expr:
            page.wait_for_function(
                f"() => Boolean({wait_ready_expr})",
                timeout=wait_ready_timeout,
            )

        if settle_ms > 0:
            page.wait_for_timeout(settle_ms)

        if eval_after_load:
            _eval_js_snippet(page, eval_after_load)
            _flush_compositor(page, post_eval_delay_ms, 2)

        # 3. Check 4 steady-state Runtime / WebGL2 / rAF Ticker Audit
        #    Run BEFORE evalSetup so any capture-freeze hook doesn't hide live ticker behavior!
        if runtime_cfg.get("enabled"):
            audit_ms = max(200, int(runtime_cfg.get("auditWindowMs", 800)))
            page.evaluate("() => window.__qaAudit && window.__qaAudit.startWindow()")
            page.wait_for_timeout(audit_ms)
            runtime_audit = page.evaluate("() => window.__qaAudit ? window.__qaAudit.endWindow() : {}") or {}

        # 4. Optional scene setup (e.g. collapse HUD, enter deterministic mode)
        if eval_setup:
            _eval_js_snippet(page, eval_setup)
            _flush_compositor(page, post_eval_delay_ms, 2)

        # 5. Capture Frame A
        eval_before_a = bg_cfg.get("evalBeforeA")
        if eval_before_a:
            _eval_js_snippet(page, eval_before_a)
            _flush_compositor(page, post_eval_delay_ms, 2)
        else:
            _flush_compositor(page, 0, 2)

        frame_a_path = str(out_dir / "frame_a.png")
        _take_screenshot(page, frame_a_path, selector, screenshot_timeout)
        captured_frames["frameA"] = frame_a_path

        # 6. Capture Frame B (+ optional extra frames) if Check 1 is enabled
        if bg_cfg.get("enabled"):
            delta_ms = int(bg_cfg.get("deltaMs", 400))
            if delta_ms > 0:
                page.wait_for_timeout(delta_ms)
            eval_before_b = bg_cfg.get("evalBeforeB")
            if eval_before_b:
                _eval_js_snippet(page, eval_before_b)
                _flush_compositor(page, post_eval_delay_ms, 2)
            else:
                _flush_compositor(page, 0, 2)

            frame_b_path = str(out_dir / "frame_b.png")
            _take_screenshot(page, frame_b_path, selector, screenshot_timeout)
            captured_frames["frameB"] = frame_b_path

            for idx, extra_eval in enumerate(bg_cfg.get("extraFrameEvals") or []):
                if delta_ms > 0:
                    page.wait_for_timeout(delta_ms)
                if extra_eval:
                    _eval_js_snippet(page, extra_eval)
                _flush_compositor(page, post_eval_delay_ms, 2)
                ef_path = str(out_dir / f"frame_extra_{idx + 1}.png")
                _take_screenshot(page, ef_path, selector, screenshot_timeout)
                extra_frames.append({"label": f"frameExtra{idx + 1}", "path": ef_path})

        # Capture post-Frame-B WebGL snapshot on primary page
        try:
            post_capture_webgl = page.evaluate(
                "() => window.__qaAudit ? window.__qaAudit.getWebGLSnapshot() : {}"
            ) or {}
        except Exception:
            post_capture_webgl = {}

        # 7. Capture dedicated Ocean frame if Check 3 configures oceanUrl or oceanEval
        if ocean_cfg.get("enabled"):
            ocean_url = ocean_cfg.get("oceanUrl")
            ocean_eval = ocean_cfg.get("oceanEval")
            ocean_wait_ms = int(ocean_cfg.get("oceanWaitMs", 350))
            if ocean_url:
                page.goto(ocean_url, wait_until=wait_until, timeout=max(30000, wait_ready_timeout))
                if wait_ready_expr:
                    page.wait_for_function(
                        f"() => Boolean({wait_ready_expr})",
                        timeout=wait_ready_timeout,
                    )
                if ocean_wait_ms > 0:
                    page.wait_for_timeout(ocean_wait_ms)
                if ocean_eval:
                    _eval_js_snippet(page, ocean_eval)
                _flush_compositor(page, post_eval_delay_ms, 2)
                ocean_path = str(out_dir / "frame_ocean.png")
                _take_screenshot(page, ocean_path, selector, screenshot_timeout)
                captured_frames["oceanFrame"] = ocean_path
            elif ocean_eval:
                _eval_js_snippet(page, ocean_eval)
                if ocean_wait_ms > 0:
                    page.wait_for_timeout(ocean_wait_ms)
                _flush_compositor(page, post_eval_delay_ms, 2)
                ocean_path = str(out_dir / "frame_ocean.png")
                _take_screenshot(page, ocean_path, selector, screenshot_timeout)
                captured_frames["oceanFrame"] = ocean_path

        browser.close()

    return {
        "capturedFrames": captured_frames,
        "extraFrames": extra_frames,
        "runtimeAudit": runtime_audit,
        "postCaptureWebGL": post_capture_webgl,
        "errors": {
            "consoleErrors": console_errors,
            "consoleWarningsCount": len(console_warnings),
            "pageErrors": page_errors,
            "httpErrors": http_errors,
            "requestFailed": request_failed,
        },
    }


# =============================================================================
# Geometry & Config Helpers
# =============================================================================
def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _parse_rect_csv(s: str) -> List[float]:
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 4:
        raise ValueError(f"Expected 4 comma-separated values (x,y,w,h), got: {s!r}")
    return [float(p) for p in parts]


def resolve_rect(rect: Any, img_w: int, img_h: int) -> Tuple[int, int, int, int]:
    """
    Resolve normalized [x,y,w,h] (all values <= 1.0) or pixel [x,y,w,h] (any > 1.0),
    or dict {x, y, w, h, coords?: "norm"|"px"}, to clamped integer (x0, y0, x1, y1).
    """
    coords_mode = None
    if isinstance(rect, dict):
        x = float(rect["x"])
        y = float(rect["y"])
        w = float(rect["w"])
        h = float(rect["h"])
        coords_mode = rect.get("coords")
    elif isinstance(rect, (list, tuple)) and len(rect) == 4:
        x, y, w, h = [float(v) for v in rect]
    else:
        raise ValueError(f"Invalid rect format: {rect!r}")

    if coords_mode == "norm":
        is_norm = True
    elif coords_mode == "px":
        is_norm = False
    else:
        is_norm = (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0 and max(x + w, y + h) <= 1.0001)

    if is_norm:
        x0 = int(round(x * img_w))
        y0 = int(round(y * img_h))
        x1 = int(round((x + w) * img_w))
        y1 = int(round((y + h) * img_h))
    else:
        x0 = int(round(x))
        y0 = int(round(y))
        x1 = int(round(x + w))
        y1 = int(round(y + h))

    x0 = max(0, min(img_w - 1, x0))
    y0 = max(0, min(img_h - 1, y0))
    x1 = max(x0 + 1, min(img_w, x1))
    y1 = max(y0 + 1, min(img_h, y1))
    return (x0, y0, x1, y1)


# =============================================================================
# Check 1 — 10x Background Rigidity Diff
# =============================================================================
def _build_diff_heatmap_lut() -> "Any":
    import numpy as np

    # 256-entry perceptual dark-obsidian -> indigo -> magenta -> fire-red -> amber -> white LUT
    # Index 0 is deep obsidian (#0b0f17) so 0-diff pixels look unmistakably clean,
    # while even a 1-level diff amplified 10x (index 10) glows clearly violet-blue!
    stops = [
        (0,   (11,  15,  23)),
        (1,   (26,  38,  88)),
        (12,  (68,  86, 210)),
        (36,  (168, 48, 224)),
        (88,  (235, 38,  72)),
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


def run_check_bg_rigidity(
    frame_a_path: str,
    frame_b_path: str,
    extra_frames: List[Dict[str, str]],
    cfg: Dict[str, Any],
    out_dir: Path,
) -> Tuple[Dict[str, Any], "Any", "Any"]:
    import numpy as np
    from PIL import Image, ImageDraw

    img_a = Image.open(frame_a_path).convert("RGB")
    img_b = Image.open(frame_b_path).convert("RGB")
    if img_a.size != img_b.size:
        raise ValueError(f"Frame size mismatch: frameA={img_a.size} vs frameB={img_b.size}")

    w, h = img_a.size
    arr_a = np.asarray(img_a, dtype=np.float32)

    include_rects_raw = cfg.get("includeRects") or []
    exclude_rects_raw = cfg.get("excludeRects") or []

    if include_rects_raw:
        bg_mask = np.zeros((h, w), dtype=bool)
        resolved_includes = []
        for r in include_rects_raw:
            x0, y0, x1, y1 = resolve_rect(r, w, h)
            bg_mask[y0:y1, x0:x1] = True
            resolved_includes.append([x0, y0, x1 - x0, y1 - y0])
    else:
        bg_mask = np.ones((h, w), dtype=bool)
        resolved_includes = []

    resolved_excludes: List[Tuple[int, int, int, int, str]] = []
    for idx, r in enumerate(exclude_rects_raw):
        x0, y0, x1, y1 = resolve_rect(r, w, h)
        bg_mask[y0:y1, x0:x1] = False
        label = r.get("label", f"FG#{idx + 1}") if isinstance(r, dict) else f"FG#{idx + 1}"
        resolved_excludes.append((x0, y0, x1, y1, label))

    bg_px_count = int(bg_mask.sum())
    if bg_px_count == 0:
        raise ValueError("Background rigidity mask has 0 pixels remaining after excludeRects!")

    comparisons: List[Tuple[str, str]] = [("frameA_vs_frameB", frame_b_path)]
    for ef in extra_frames:
        comparisons.append((f"frameA_vs_{ef['label']}", ef["path"]))

    pair_results: List[Dict[str, Any]] = []
    worst_pair_idx = 0
    worst_mean = -1.0
    worst_abs_diff = None

    for idx, (pair_label, other_path) in enumerate(comparisons):
        img_other = Image.open(other_path).convert("RGB")
        if img_other.size != (w, h):
            raise ValueError(f"Frame size mismatch: frameA={(w, h)} vs {pair_label}={img_other.size}")
        arr_other = np.asarray(img_other, dtype=np.float32)
        abs_diff = np.abs(arr_a - arr_other)  # (H, W, 3) in [0, 255]

        bg_diffs = abs_diff[bg_mask]  # (N_bg, 3)
        mean_abs_diff = float(bg_diffs.mean())
        max_abs_diff = float(bg_diffs.max())
        p99_abs_diff = float(np.percentile(bg_diffs, 99.0))
        changed_px = int(np.any(abs_diff > 0.0, axis=2)[bg_mask].sum())
        changed_px_pct = (changed_px / bg_px_count) * 100.0
        full_frame_mean = float(abs_diff.mean())
        full_frame_max = float(abs_diff.max())

        # Locate peak background diff coordinate for zoomed inspection
        bg_max_map = abs_diff.max(axis=2) * bg_mask.astype(np.float32)
        peak_flat = int(np.argmax(bg_max_map))
        peak_y, peak_x = divmod(peak_flat, w)

        pair_results.append({
            "pair": pair_label,
            "meanAbsDiff": round(mean_abs_diff, 6),
            "maxAbsDiff": round(max_abs_diff, 4),
            "p99AbsDiff": round(p99_abs_diff, 6),
            "changedBgPixels": changed_px,
            "changedBgPct": round(changed_px_pct, 6),
            "fullFrameMeanAbsDiff": round(full_frame_mean, 6),
            "fullFrameMaxAbsDiff": round(full_frame_max, 4),
            "peakBgCoord": [int(peak_x), int(peak_y)],
        })
        if mean_abs_diff > worst_mean:
            worst_mean = mean_abs_diff
            worst_pair_idx = idx
            worst_abs_diff = abs_diff

    worst = pair_results[worst_pair_idx]
    max_mean_thr = float(cfg.get("maxMean", 0.01))
    max_peak_thr = cfg.get("maxPeak")
    amplify = float(cfg.get("diffAmplify", 10.0))

    passed_mean = worst["meanAbsDiff"] <= max_mean_thr
    passed_peak = True if max_peak_thr is None else (worst["maxAbsDiff"] <= float(max_peak_thr))
    passed = bool(passed_mean and passed_peak)

    # Render 10x amplified heatmap (worst pair)
    lut = _build_diff_heatmap_lut()
    scalar_diff = worst_abs_diff.max(axis=2)  # (H, W), max across R/G/B so 1-ch jitter stands out
    amp_idx = np.clip(np.round(scalar_diff * amplify), 0, 255).astype(np.uint8)
    heat_rgb = lut[amp_idx]  # (H, W, 3)

    # Dim excluded foreground zones slightly so audited background pops clearly
    if resolved_excludes:
        fg_mask = ~bg_mask
        heat_rgb = heat_rgb.copy()
        heat_rgb[fg_mask] = (heat_rgb[fg_mask].astype(np.float32) * 0.52 + np.array([12, 24, 34], dtype=np.float32) * 0.48).astype(np.uint8)

    heat_img = Image.fromarray(heat_rgb, mode="RGB")
    draw = ImageDraw.Draw(heat_img)
    for (x0, y0, x1, y1, label) in resolved_excludes:
        draw.rectangle([x0, y0, x1 - 1, y1 - 1], outline=(56, 189, 248), width=2)
        tag = f"EXCL: {label}"
        tx = min(max(x0 + 3, 2), max(2, w - 110))
        ty = max(y0 - 15, 2) if y0 >= 17 else min(y0 + 3, max(2, h - 16))
        draw.rectangle([tx - 2, ty - 1, tx + len(tag) * 6 + 4, ty + 12], fill=(10, 22, 34))
        draw.text((tx, ty), tag, fill=(125, 211, 252))

    diff_path = str(out_dir / "bg_diff_10x.png")
    heat_img.save(diff_path)

    result = {
        "enabled": True,
        "passed": passed,
        "thresholds": {
            "maxMean": max_mean_thr,
            "maxPeak": float(max_peak_thr) if max_peak_thr is not None else None,
            "diffAmplify": amplify,
        },
        "metrics": {
            "meanAbsDiff": worst["meanAbsDiff"],
            "maxAbsDiff": worst["maxAbsDiff"],
            "p99AbsDiff": worst["p99AbsDiff"],
            "changedBgPixels": worst["changedBgPixels"],
            "changedBgPct": worst["changedBgPct"],
            "auditedBgPixels": bg_px_count,
            "totalImagePixels": w * h,
            "fullFrameMeanAbsDiff": worst["fullFrameMeanAbsDiff"],
            "fullFrameMaxAbsDiff": worst["fullFrameMaxAbsDiff"],
            "peakBgCoord": worst["peakBgCoord"],
            "worstPair": worst["pair"],
        },
        "pairs": pair_results,
        "excludeRectsPx": [[x0, y0, x1 - x0, y1 - y0] for (x0, y0, x1, y1, _) in resolved_excludes],
        "includeRectsPx": resolved_includes,
        "artifacts": {
            "diffHeatmap10x": diff_path,
        },
    }
    return result, heat_img, bg_mask


# =============================================================================
# Check 2 — Character-to-Ground Luminance Ratio (Rec.709)
# =============================================================================
def _compute_roi_luma(
    arr_rgba: "Any",
    rect_px: Tuple[int, int, int, int],
    ignore_near_white: bool = False,
    ignore_near_black: bool = False,
    white_thr: int = 250,
    black_thr: int = 5,
    bg_color_key: Optional[Sequence[int]] = None,
    bg_key_tol: int = 8,
) -> Tuple[Optional[float], int, int]:
    import numpy as np

    x0, y0, x1, y1 = rect_px
    patch = arr_rgba[y0:y1, x0:x1]  # (ph, pw, 4) uint8
    total = int(patch.shape[0] * patch.shape[1])
    if total == 0:
        return None, 0, 0

    rgb = patch[:, :, :3].astype(np.float64)
    alpha = patch[:, :, 3]
    valid = alpha >= 16

    if ignore_near_white:
        near_w = (rgb[:, :, 0] >= white_thr) & (rgb[:, :, 1] >= white_thr) & (rgb[:, :, 2] >= white_thr)
        valid &= ~near_w
    if ignore_near_black:
        near_b = (rgb[:, :, 0] <= black_thr) & (rgb[:, :, 1] <= black_thr) & (rgb[:, :, 2] <= black_thr)
        valid &= ~near_b
    if bg_color_key is not None and len(bg_color_key) == 3:
        key = np.array(bg_color_key, dtype=np.float64).reshape(1, 1, 3)
        near_key = np.max(np.abs(rgb - key), axis=2) <= float(bg_key_tol)
        valid &= ~near_key

    valid_count = int(valid.sum())
    if valid_count == 0:
        return None, 0, total

    # Rec.709 Luminance (0..255 scale; relative delta is scale-invariant)
    y_luma = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    return float(y_luma[valid].mean()), valid_count, total


def run_check_char_luma(
    frames_map: Dict[str, str],
    cfg: Dict[str, Any],
) -> Dict[str, Any]:
    import numpy as np
    from PIL import Image

    pairs_cfg = cfg.get("pairs") or []
    global_min = float(cfg.get("minDeltaPct", -18.0))
    global_max = float(cfg.get("maxDeltaPct", 15.0))
    default_frame_key = cfg.get("frame", "frameA")

    if not pairs_cfg:
        return {
            "enabled": True,
            "passed": False,
            "failureReason": "No charLuma pairs configured (provide --char-luma-pair or checks.charLuma.pairs).",
            "thresholds": {"minDeltaPct": global_min, "maxDeltaPct": global_max},
            "pairs": [],
            "summary": {"totalPairs": 0, "passedPairs": 0, "minRelDeltaPct": None, "maxRelDeltaPct": None},
        }

    loaded_rgba: Dict[str, Any] = {}
    pair_results: List[Dict[str, Any]] = []
    all_passed = True
    deltas: List[float] = []

    for idx, pair in enumerate(pairs_cfg):
        name = pair.get("name") or f"pair_{idx + 1}"
        fkey = pair.get("frame") or default_frame_key
        fpath = frames_map.get(fkey) or frames_map.get("frameA")
        if not fpath or not os.path.isfile(fpath):
            raise FileNotFoundError(f"Frame {fkey!r} not available for charLuma pair {name!r}")

        if fkey not in loaded_rgba:
            loaded_rgba[fkey] = np.asarray(Image.open(fpath).convert("RGBA"), dtype=np.uint8)
        arr = loaded_rgba[fkey]
        h, w = arr.shape[:2]

        char_px = resolve_rect(pair["charRect"], w, h)
        ground_px = resolve_rect(pair["groundRect"], w, h)

        ignore_white = bool(pair.get("ignoreNearWhite", cfg.get("ignoreNearWhite", False)))
        ignore_black = bool(pair.get("ignoreNearBlack", cfg.get("ignoreNearBlack", False)))
        white_thr = int(pair.get("whiteThreshold", cfg.get("whiteThreshold", 250)))
        black_thr = int(pair.get("blackThreshold", cfg.get("blackThreshold", 5)))
        bg_key = pair.get("bgColorKey")
        bg_key_tol = int(pair.get("bgKeyTol", 8))

        p_min = float(pair.get("minDeltaPct", global_min))
        p_max = float(pair.get("maxDeltaPct", global_max))

        char_luma, char_valid, char_total = _compute_roi_luma(
            arr, char_px, ignore_white, ignore_black, white_thr, black_thr, bg_key, bg_key_tol
        )
        ground_luma, ground_valid, ground_total = _compute_roi_luma(
            arr, ground_px, False, False, white_thr, black_thr, None, 0
        )

        if char_luma is None or ground_luma is None:
            pair_passed = False
            rel_delta = None
            reason = "Empty ROI after pixel masking"
        else:
            rel_delta = (char_luma - ground_luma) / max(ground_luma, 1e-3) * 100.0
            pair_passed = bool(p_min <= rel_delta <= p_max)
            deltas.append(rel_delta)
            reason = None if pair_passed else f"relDeltaPct {rel_delta:+.2f}% outside [{p_min:+.1f}%, {p_max:+.1f}%]"

        if not pair_passed:
            all_passed = False

        pair_results.append({
            "name": name,
            "frame": fkey,
            "passed": pair_passed,
            "charRectPx": [char_px[0], char_px[1], char_px[2] - char_px[0], char_px[3] - char_px[1]],
            "groundRectPx": [ground_px[0], ground_px[1], ground_px[2] - ground_px[0], ground_px[3] - ground_px[1]],
            "charLuma": round(char_luma, 4) if char_luma is not None else None,
            "groundLuma": round(ground_luma, 4) if ground_luma is not None else None,
            "relDeltaPct": round(rel_delta, 4) if rel_delta is not None else None,
            "charValidPixels": char_valid,
            "charTotalPixels": char_total,
            "groundValidPixels": ground_valid,
            "groundTotalPixels": ground_total,
            "thresholds": {"minDeltaPct": p_min, "maxDeltaPct": p_max},
            "failureReason": reason,
        })

    passed_count = sum(1 for pr in pair_results if pr["passed"])
    return {
        "enabled": True,
        "passed": all_passed,
        "thresholds": {"minDeltaPct": global_min, "maxDeltaPct": global_max},
        "pairs": pair_results,
        "summary": {
            "totalPairs": len(pair_results),
            "passedPairs": passed_count,
            "minRelDeltaPct": round(min(deltas), 4) if deltas else None,
            "maxRelDeltaPct": round(max(deltas), 4) if deltas else None,
        },
    }


# =============================================================================
# Check 3 — Aquatic / Ocean Scene Zero-Warm-Color Redline
# =============================================================================
def run_check_ocean_warm(
    ocean_frame_path: str,
    cfg: Dict[str, Any],
    out_dir: Path,
) -> Tuple[Dict[str, Any], "Any"]:
    import numpy as np
    from PIL import Image, ImageDraw

    img = Image.open(ocean_frame_path).convert("RGB")
    w, h = img.size
    arr = np.asarray(img, dtype=np.float32)

    ocean_rect_raw = cfg.get("oceanRect")
    exclude_raw = cfg.get("excludeRects") or []

    if ocean_rect_raw is not None:
        scan_mask = np.zeros((h, w), dtype=bool)
        ox0, oy0, ox1, oy1 = resolve_rect(ocean_rect_raw, w, h)
        scan_mask[oy0:oy1, ox0:ox1] = True
        resolved_ocean_rect = [ox0, oy0, ox1 - ox0, oy1 - oy0]
    else:
        scan_mask = np.ones((h, w), dtype=bool)
        resolved_ocean_rect = [0, 0, w, h]

    resolved_excludes = []
    for r in exclude_raw:
        x0, y0, x1, y1 = resolve_rect(r, w, h)
        scan_mask[y0:y1, x0:x1] = False
        resolved_excludes.append([x0, y0, x1 - x0, y1 - y0])

    total_pixels = int(scan_mask.sum())
    if total_pixels == 0:
        raise ValueError("Ocean warm scan mask has 0 pixels!")

    r_ratio = float(cfg.get("rRatio", 1.15))
    r_diff_min = float(cfg.get("rDiffMin", 18.0))
    r_min = float(cfg.get("rMin", 40.0))
    max_warm_pct = float(cfg.get("maxWarmPct", 0.0))

    R = arr[:, :, 0]
    G = arr[:, :, 1]
    B = arr[:, :, 2]
    max_gb = np.maximum(G, B)

    warm_mask = scan_mask & (R > max_gb * r_ratio) & ((R - max_gb) >= r_diff_min) & (R >= r_min)
    warm_pixels = int(warm_mask.sum())
    warm_pct = (warm_pixels / total_pixels) * 100.0

    # Informational Starfire magenta-fringe diagnostic
    magenta_mask = scan_mask & (R >= 140.0) & (B >= 140.0) & (G <= np.minimum(R, B) * 0.55)
    magenta_pixels = int(magenta_mask.sum())

    passed = (warm_pixels == 0) if max_warm_pct <= 0.0 else (warm_pct <= max_warm_pct)

    sample_offenders: List[Dict[str, Any]] = []
    hotspot_bbox: Optional[List[int]] = None
    overlay_path: Optional[str] = None
    overlay_img = img.copy()

    if warm_pixels > 0:
        ys, xs = np.nonzero(warm_mask)
        hotspot_bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]
        step = max(1, len(xs) // 10)
        for i in range(0, len(xs), step):
            if len(sample_offenders) >= 10:
                break
            px_x, px_y = int(xs[i]), int(ys[i])
            rgb_vals = [int(arr[px_y, px_x, c]) for c in range(3)]
            sample_offenders.append({"x": px_x, "y": px_y, "rgb": rgb_vals})

        # Build neon-red contamination highlight overlay for visual inspection
        gray = (0.2126 * R + 0.7152 * G + 0.0722 * B) * 0.45
        vis = np.stack([gray, gray, gray], axis=2).astype(np.uint8)
        vis[warm_mask] = np.array([255, 42, 42], dtype=np.uint8)
        overlay_img = Image.fromarray(vis, mode="RGB")
        draw = ImageDraw.Draw(overlay_img)
        # Circle first hotspot center so even a single 1x1 offending pixel is unmistakably visible!
        cx, cy = int(xs[0]), int(ys[0])
        rad = max(14, min(w, h) // 30)
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(255, 68, 68), width=3)
        bx, by, bw, bh = hotspot_bbox
        draw.rectangle([max(0, bx - 3), max(0, by - 3), min(w - 1, bx + bw + 2), min(h - 1, by + bh + 2)], outline=(255, 190, 50), width=2)
        overlay_path = str(out_dir / "ocean_warm_overlay.png")
        overlay_img.save(overlay_path)

    result = {
        "enabled": True,
        "passed": bool(passed),
        "sourceFrame": ocean_frame_path,
        "thresholds": {
            "rRatio": r_ratio,
            "rDiffMin": r_diff_min,
            "rMin": r_min,
            "maxWarmPct": max_warm_pct,
        },
        "metrics": {
            "warmPixels": warm_pixels,
            "totalPixels": total_pixels,
            "warmPct": round(warm_pct, 6),
            "warmPctFormatted": f"{warm_pct:.4f}%",
            "magentaPixelsInfo": magenta_pixels,
            "hotspotBboxPx": hotspot_bbox,
            "sampleOffendingPixels": sample_offenders,
        },
        "oceanRectPx": resolved_ocean_rect,
        "excludeRectsPx": resolved_excludes,
        "artifacts": {
            "warmOverlay": overlay_path,
        },
    }
    return result, overlay_img


# =============================================================================
# Check 4 — Runtime Errors & Single-Active WebGL2 / rAF Ticker Audit
# =============================================================================
def evaluate_check_runtime(
    capture_result: Dict[str, Any],
    cfg: Dict[str, Any],
) -> Dict[str, Any]:
    errors = capture_result.get("errors") or {}
    audit = capture_result.get("runtimeAudit") or {}
    post_gl = capture_result.get("postCaptureWebGL") or {}

    console_errors = errors.get("consoleErrors") or []
    page_errors = errors.get("pageErrors") or []
    http_errors = errors.get("httpErrors") or []
    request_failed = errors.get("requestFailed") or []

    active_raf_loops = int(audit.get("activeRafLoops", 0))
    active_webgl = int(audit.get("activeWebGLContexts", post_gl.get("activeWebGLContexts", 0)))
    active_webgl2 = int(audit.get("activeWebGL2Contexts", post_gl.get("activeWebGL2Contexts", 0)))
    total_webgl_created = int(audit.get("totalWebGLContextsCreated", post_gl.get("totalWebGLContextsCreated", 0)))

    max_console = int(cfg.get("maxConsoleErrors", 0))
    max_page = int(cfg.get("maxPageErrors", 0))
    max_http = int(cfg.get("maxHttpErrors", 0))
    max_reqfail = int(cfg.get("maxRequestFailed", 0))
    max_tickers = int(cfg.get("maxTickers", 1))
    min_tickers = int(cfg.get("minTickers", 0))
    max_webgl = int(cfg.get("maxWebGLContexts", 1))
    req_webgl2 = bool(cfg.get("requireWebGL2", False))

    failures: List[str] = []
    if len(console_errors) > max_console:
        failures.append(f"consoleErrors={len(console_errors)} > {max_console}")
    if len(page_errors) > max_page:
        failures.append(f"pageErrors={len(page_errors)} > {max_page}")
    if len(http_errors) > max_http:
        failures.append(f"httpErrors={len(http_errors)} > {max_http}")
    if len(request_failed) > max_reqfail:
        failures.append(f"requestFailed={len(request_failed)} > {max_reqfail}")
    if active_raf_loops > max_tickers:
        failures.append(f"activeRafLoops={active_raf_loops} > maxTickers({max_tickers})")
    if active_raf_loops < min_tickers:
        failures.append(f"activeRafLoops={active_raf_loops} < minTickers({min_tickers})")
    if active_webgl > max_webgl:
        failures.append(f"activeWebGLContexts={active_webgl} > maxWebGLContexts({max_webgl})")
    if req_webgl2 and active_webgl2 < 1:
        failures.append(f"requireWebGL2=true but activeWebGL2Contexts={active_webgl2}")

    return {
        "enabled": True,
        "passed": len(failures) == 0,
        "failureReasons": failures,
        "thresholds": {
            "maxConsoleErrors": max_console,
            "maxPageErrors": max_page,
            "maxHttpErrors": max_http,
            "maxRequestFailed": max_reqfail,
            "minTickers": min_tickers,
            "maxTickers": max_tickers,
            "maxWebGLContexts": max_webgl,
            "requireWebGL2": req_webgl2,
        },
        "metrics": {
            "consoleErrors": len(console_errors),
            "consoleWarningsInfo": int(errors.get("consoleWarningsCount", 0)),
            "pageErrors": len(page_errors),
            "httpErrors": len(http_errors),
            "requestFailed": len(request_failed),
            "activeRafLoops": active_raf_loops,
            "maxRafCallbacksPerFrame": int(audit.get("maxRafCallbacksPerFrame", 0)),
            "rafCallsPerSecond": float(audit.get("rafCallsPerSecond", 0.0)),
            "rafFramesObserved": int(audit.get("rafFramesObserved", 0)),
            "windowElapsedMs": float(audit.get("windowElapsedMs", 0.0)),
            "activeWebGLContexts": active_webgl,
            "activeWebGL2Contexts": active_webgl2,
            "totalWebGLContextsCreated": total_webgl_created,
            "probeWebGLContextsIgnored": int(audit.get("probeWebGLContextsIgnored", 0)),
            "detachedUnlostWebGLContexts": int(audit.get("detachedUnlostWebGLContexts", 0)),
            "perFrameCountsSample": audit.get("perFrameCountsSample", []),
        },
        "errors": {
            "consoleErrors": console_errors[:20],
            "pageErrors": page_errors[:20],
            "httpErrors": http_errors[:20],
            "requestFailed": request_failed[:20],
        },
        "webglContextsDetail": audit.get("contexts", post_gl.get("contexts", [])),
    }


# =============================================================================
# Check 5 — Automated 200% Nearest-Neighbor Zoom Comparison Board
# =============================================================================
def _load_font(size: int, bold: bool = False, mono: bool = False) -> "Any":
    from PIL import ImageFont

    if mono:
        candidates = [
            "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
    for fp in candidates:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _draw_pill(
    draw: "Any",
    xy: Tuple[int, int],
    text: str,
    font: "Any",
    bg: Tuple[int, int, int],
    fg: Tuple[int, int, int],
    pad_x: int = 10,
    pad_y: int = 4,
    radius: int = 6,
    border: Optional[Tuple[int, int, int]] = None,
) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x, y = xy
    w = tw + pad_x * 2
    h = th + pad_y * 2
    draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=bg, outline=border, width=1 if border else 0)
    draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, font=font, fill=fg)
    return (w, h)


def _fit_resize_aspect(img: "Any", max_w: int, max_h: int) -> "Any":
    from PIL import Image

    iw, ih = img.size
    scale = min(max_w / max(iw, 1), max_h / max(ih, 1))
    nw = max(1, int(round(iw * scale)))
    nh = max(1, int(round(ih * scale)))
    return img.resize((nw, nh), Image.Resampling.LANCZOS)


def build_qa_regression_board(
    report: Dict[str, Any],
    frames_map: Dict[str, str],
    bg_diff_img: Optional["Any"],
    ocean_vis_img: Optional["Any"],
    board_cfg: Dict[str, Any],
    out_dir: Path,
    bg_mask: Optional["Any"] = None,
) -> Tuple[str, List[Dict[str, Any]]]:
    import numpy as np
    from PIL import Image, ImageDraw

    # Color Theme
    BG_CANVAS = (13, 17, 23)
    BG_CARD = (22, 27, 34)
    BG_HEADER = (18, 23, 30)
    BORDER = (48, 54, 61)
    TEXT_PRI = (240, 246, 252)
    TEXT_MUTED = (139, 148, 158)
    PASS_BG = (24, 78, 42)
    PASS_FG = (110, 231, 142)
    PASS_BD = (46, 160, 67)
    FAIL_BG = (112, 24, 28)
    FAIL_FG = (255, 146, 142)
    FAIL_BD = (248, 81, 73)
    SKIP_BG = (42, 48, 56)
    SKIP_FG = (158, 167, 178)
    ACCENT_GOLD = (234, 188, 102)
    ACCENT_CYAN = (88, 196, 246)

    f_title = _load_font(22, bold=True)
    f_sec = _load_font(15, bold=True)
    f_badge_lg = _load_font(20, bold=True)
    f_badge = _load_font(12, bold=True)
    f_body = _load_font(13, bold=False)
    f_mono = _load_font(12, bold=False, mono=True)
    f_mono_b = _load_font(12, bold=True, mono=True)

    board_w = int(board_cfg.get("boardWidth", 1800))
    margin = 24
    gap = 16
    content_w = board_w - margin * 2
    zoom_factor = max(2, int(board_cfg.get("zoomFactor", 2)))

    checks = report["checks"]
    overall_pass = report["overallPass"]

    frame_a_img = Image.open(frames_map["frameA"]).convert("RGB")
    fw, fh = frame_a_img.size
    frame_b_img = Image.open(frames_map["frameB"]).convert("RGB") if "frameB" in frames_map and os.path.isfile(frames_map["frameB"]) else None
    ocean_path = frames_map.get("oceanFrame")
    ocean_img_raw = Image.open(ocean_path).convert("RGB") if ocean_path and os.path.isfile(ocean_path) else None

    # -------------------------------------------------------------------------
    # Build Zoom ROI list (configured + auto charLuma + auto ocean fail + smart fallback)
    # -------------------------------------------------------------------------
    zoom_specs: List[Dict[str, Any]] = []
    for idx, z in enumerate(board_cfg.get("zoomRois") or []):
        fkey = z.get("frame", "frameA")
        src_img = frame_a_img
        if fkey == "frameB" and frame_b_img is not None:
            src_img = frame_b_img
        elif fkey == "oceanFrame" and ocean_img_raw is not None:
            src_img = ocean_img_raw
        x0, y0, x1, y1 = resolve_rect(z["rect"], src_img.width, src_img.height)
        zoom_specs.append({
            "label": z.get("label") or f"Zoom ROI #{idx + 1}",
            "frame": fkey,
            "rectPx": (x0, y0, x1, y1),
            "zoom": int(z.get("zoom", zoom_factor)),
            "kind": z.get("kind", "roi"),
            "compareDiff": bool(z.get("compareDiff", bg_diff_img is not None)),
            "badgeText": z.get("badgeText"),
            "badgePass": z.get("badgePass"),
            "overlayBoxes": [],
        })

    # Add automatic 200% context crops for each charLuma pair
    if checks["char_luma"].get("enabled"):
        for pr in checks["char_luma"].get("pairs") or []:
            cx, cy, cw, ch = pr["charRectPx"]
            gx, gy, gw, gh = pr["groundRectPx"]
            pad = 24
            ux0 = max(0, min(cx, gx) - pad)
            uy0 = max(0, min(cy, gy) - pad)
            ux1 = min(fw, max(cx + cw, gx + gw) + pad)
            uy1 = min(fh, max(cy + ch, gy + gh) + pad)
            delta_str = f"{pr['relDeltaPct']:+.1f}%" if pr["relDeltaPct"] is not None else "N/A"
            zoom_specs.append({
                "label": f"Luma: {pr['name']}",
                "frame": pr.get("frame", "frameA"),
                "rectPx": (ux0, uy0, ux1, uy1),
                "zoom": zoom_factor,
                "kind": "char_luma",
                "compareDiff": False,
                "badgeText": f"{'PASS' if pr['passed'] else 'FAIL'} {delta_str}",
                "badgePass": pr["passed"],
                "subMetric": f"charY={pr['charLuma']} vs gndY={pr['groundLuma']} (target {pr['thresholds']['minDeltaPct']:+.0f}%..{pr['thresholds']['maxDeltaPct']:+.0f}%)",
                "overlayBoxes": [
                    ((cx, cy, cx + cw, cy + ch), (82, 232, 130) if pr["passed"] else (248, 81, 73), "CHAR"),
                    ((gx, gy, gx + gw, gy + gh), (56, 189, 248), "GND"),
                ],
            })

    # If Check 3 failed, auto-add 200% zoom crop centered on warm contamination hotspot
    if checks["ocean_warm"].get("enabled") and not checks["ocean_warm"].get("passed"):
        m = checks["ocean_warm"]["metrics"]
        if m.get("sampleOffendingPixels"):
            ox = m["sampleOffendingPixels"][0]["x"]
            oy = m["sampleOffendingPixels"][0]["y"]
            src_o = ocean_vis_img if ocean_vis_img is not None else (ocean_img_raw or frame_a_img)
            half_w, half_h = min(90, src_o.width // 4), min(65, src_o.height // 4)
            rx0 = max(0, ox - half_w)
            ry0 = max(0, oy - half_h)
            rx1 = min(src_o.width, rx0 + half_w * 2)
            ry1 = min(src_o.height, ry0 + half_h * 2)
            zoom_specs.append({
                "label": "Ocean Warm Leak Hotspot",
                "frame": "oceanVis",
                "rectPx": (rx0, ry0, rx1, ry1),
                "zoom": zoom_factor,
                "kind": "ocean_fail",
                "compareDiff": False,
                "badgeText": f"FAIL warm={m['warmPctFormatted']} ({m['warmPixels']}px)",
                "badgePass": False,
                "subMetric": f"First offending px ({ox},{oy}) RGB={m['sampleOffendingPixels'][0]['rgb']}",
                "overlayBoxes": [],
            })

    # Smart default 200% zoom crops if none were added yet
    if not zoom_specs:
        half_w, half_h = min(110, fw // 5), min(80, fh // 5)
        if checks["bg_rigidity"].get("enabled"):
            # Crop 1: worst background diff peak (or upper-left background if zero diff)
            px, py = checks["bg_rigidity"]["metrics"].get("peakBgCoord", [fw // 4, fh // 4])
            if checks["bg_rigidity"]["metrics"]["maxAbsDiff"] == 0:
                px, py = fw // 4, fh // 3
            rx0 = max(0, min(fw - half_w * 2, px - half_w))
            ry0 = max(0, min(fh - half_h * 2, py - half_h))
            bg_pass = checks["bg_rigidity"]["passed"]
            zoom_specs.append({
                "label": "Background Rigidity Audit Crop",
                "frame": "frameA",
                "rectPx": (rx0, ry0, min(fw, rx0 + half_w * 2), min(fh, ry0 + half_h * 2)),
                "zoom": zoom_factor,
                "kind": "bg_peak",
                "compareDiff": True,
                "badgeText": f"{'PASS' if bg_pass else 'FAIL'} mean={checks['bg_rigidity']['metrics']['meanAbsDiff']:.4f}",
                "badgePass": bg_pass,
                "overlayBoxes": [],
            })
            # Crop 2: first excluded foreground boundary seam if present
            excls = checks["bg_rigidity"].get("excludeRectsPx") or []
            if excls:
                ex, ey, ew, eh = excls[0]
                cx, cy = ex + ew // 2, ey + eh // 2
                rx0 = max(0, min(fw - half_w * 2, cx - half_w))
                ry0 = max(0, min(fh - half_h * 2, cy - half_h))
                zoom_specs.append({
                    "label": "Foreground Exclusion Seam",
                    "frame": "frameA",
                    "rectPx": (rx0, ry0, min(fw, rx0 + half_w * 2), min(fh, ry0 + half_h * 2)),
                    "zoom": zoom_factor,
                    "kind": "fg_seam",
                    "compareDiff": True,
                    "badgeText": "200% FG/BG SEAM",
                    "badgePass": bg_pass,
                    "overlayBoxes": [],
                })
        # Always have at least center scene crop
        cx0 = max(0, fw // 2 - half_w)
        cy0 = max(0, fh // 2 - half_h)
        zoom_specs.append({
            "label": "Center Scene Detail",
            "frame": "frameA",
            "rectPx": (cx0, cy0, min(fw, cx0 + half_w * 2), min(fh, cy0 + half_h * 2)),
            "zoom": zoom_factor,
            "kind": "center",
            "compareDiff": bg_diff_img is not None,
            "badgeText": "200% NEAREST",
            "badgePass": overall_pass,
            "overlayBoxes": [],
        })

    # Enrich zoom ROI specs with local diff/luma metrics if missing badge
    arr_a_f = np.asarray(frame_a_img, dtype=np.float32)
    arr_b_f = np.asarray(frame_b_img, dtype=np.float32) if frame_b_img is not None else None
    zoom_report_list: List[Dict[str, Any]] = []
    for zs in zoom_specs:
        x0, y0, x1, y1 = zs["rectPx"]
        local_luma = float((0.2126 * arr_a_f[y0:y1, x0:x1, 0] + 0.7152 * arr_a_f[y0:y1, x0:x1, 1] + 0.0722 * arr_a_f[y0:y1, x0:x1, 2]).mean())
        local_diff = None
        local_bg_diff = None
        if arr_b_f is not None and zs["frame"] == "frameA":
            patch_diff = np.abs(arr_a_f[y0:y1, x0:x1] - arr_b_f[y0:y1, x0:x1])
            local_diff = float(patch_diff.mean())
            if bg_mask is not None:
                sub_mask = bg_mask[y0:y1, x0:x1]
                if int(sub_mask.sum()) > 0:
                    local_bg_diff = float(patch_diff[sub_mask].mean())
        zs["localLuma"] = round(local_luma, 2)
        zs["localMeanDiff"] = round(local_diff, 4) if local_diff is not None else None
        zs["localBgMeanDiff"] = round(local_bg_diff, 4) if local_bg_diff is not None else None
        if zs.get("badgeText") is None:
            if checks["bg_rigidity"].get("enabled") and local_bg_diff is not None:
                ok = local_bg_diff <= checks["bg_rigidity"]["thresholds"]["maxMean"]
                zs["badgeText"] = f"bgDiff={local_bg_diff:.4f}"
                zs["badgePass"] = ok if zs.get("badgePass") is None else zs["badgePass"]
            elif checks["bg_rigidity"].get("enabled") and local_diff is not None:
                # 100% inside excludeRects (foreground motion zone, no audited BG pixels)
                zs["badgeText"] = f"FG EXCL ({local_diff:.2f})"
                zs["badgePass"] = None
            else:
                zs["badgeText"] = f"Y={local_luma:.1f}"
                zs["badgePass"] = True if zs.get("badgePass") is None else zs["badgePass"]
        zoom_report_list.append({
            "label": zs["label"],
            "frame": zs["frame"],
            "rectPx": [x0, y0, x1 - x0, y1 - y0],
            "zoomFactor": zs["zoom"],
            "localLuma": zs["localLuma"],
            "localMeanDiff": zs["localMeanDiff"],
            "localBgMeanDiff": zs["localBgMeanDiff"],
            "badgeText": zs["badgeText"],
        })

    # -------------------------------------------------------------------------
    # Build Annotated Frame A overview image
    # -------------------------------------------------------------------------
    frame_a_annot = frame_a_img.copy()
    adraw = ImageDraw.Draw(frame_a_annot)
    roi_palette = [(250, 204, 21), (56, 189, 248), (192, 132, 252), (52, 211, 153), (251, 146, 60)]
    for idx, zs in enumerate(zoom_specs):
        if zs["frame"] != "frameA":
            continue
        x0, y0, x1, y1 = zs["rectPx"]
        col = roi_palette[idx % len(roi_palette)]
        adraw.rectangle([x0, y0, x1 - 1, y1 - 1], outline=col, width=2)
        tag = f"Z{idx + 1}"
        adraw.rectangle([x0, max(0, y0 - 15), x0 + 24, max(14, y0)], fill=col)
        adraw.text((x0 + 3, max(1, y0 - 14)), tag, fill=(10, 14, 20))

    # -------------------------------------------------------------------------
    # Section 2 Panels (Full-Frame Comparison Row)
    # -------------------------------------------------------------------------
    main_panels: List[Tuple[str, str, "Any", Optional[bool]]] = [
        ("FRAME A (Reference + Zoom ROIs)", f"{fw}x{fh}", frame_a_annot, None),
    ]
    if frame_b_img is not None:
        main_panels.append(("FRAME B (Post-Step / Animation)", f"{frame_b_img.width}x{frame_b_img.height}", frame_b_img, None))
    if bg_diff_img is not None:
        m = checks["bg_rigidity"]["metrics"]
        amp = checks["bg_rigidity"]["thresholds"]["diffAmplify"]
        main_panels.append((
            f"{amp:g}x BACKGROUND RIGIDITY DIFF",
            f"mean={m['meanAbsDiff']:.4f} (<= {checks['bg_rigidity']['thresholds']['maxMean']})  max={m['maxAbsDiff']:.1f}  changed={m['changedBgPixels']}px",
            bg_diff_img,
            checks["bg_rigidity"]["passed"],
        ))
    if checks["ocean_warm"].get("enabled"):
        om = checks["ocean_warm"]["metrics"]
        show_separate_ocean = (
            ("oceanFrame" in frames_map)
            or (not checks["ocean_warm"]["passed"])
            or (len(main_panels) <= 2)
        )
        if show_separate_ocean:
            oimg = ocean_vis_img if (not checks["ocean_warm"]["passed"] and ocean_vis_img is not None) else (ocean_img_raw or frame_a_img)
            main_panels.append((
                "OCEAN ZERO-WARM REDLINE SCAN",
                f"warm={om['warmPctFormatted']} ({om['warmPixels']}px)  magenta_info={om['magentaPixelsInfo']}px",
                oimg,
                checks["ocean_warm"]["passed"],
            ))

    n_main = len(main_panels)
    main_col_w = (content_w - gap * (n_main - 1)) // n_main
    main_img_max_h = 330
    main_img_h = 0
    resized_main: List[Tuple[str, str, "Any", Optional[bool]]] = []
    for title, sub, pimg, ppass in main_panels:
        rimg = _fit_resize_aspect(pimg, main_col_w - 16, main_img_max_h)
        main_img_h = max(main_img_h, rimg.height)
        resized_main.append((title, sub, rimg, ppass))
    main_row_h = main_img_h + 62

    # -------------------------------------------------------------------------
    # Section 3 Layout: 200% Nearest-Neighbor Zoom Cards Grid
    # -------------------------------------------------------------------------
    n_zoom = len(zoom_specs)
    zoom_cols = 2 if n_zoom <= 2 else 3
    zoom_col_w = (content_w - gap * (zoom_cols - 1)) // zoom_cols
    zoom_inner_w = zoom_col_w - 20
    zoom_max_h = 260

    rendered_zoom_cards: List[Tuple[Dict[str, Any], "Any"]] = []
    for idx, zs in enumerate(zoom_specs):
        fkey = zs["frame"]
        if fkey == "oceanVis" and ocean_vis_img is not None:
            src_img = ocean_vis_img
        elif fkey == "oceanFrame" and ocean_img_raw is not None:
            src_img = ocean_img_raw
        elif fkey == "frameB" and frame_b_img is not None:
            src_img = frame_b_img
        else:
            src_img = frame_a_img

        x0, y0, x1, y1 = zs["rectPx"]
        zf = zs["zoom"]
        cw, ch = x1 - x0, y1 - y0

        # Keep true zf*100% nearest-neighbor magnification! If the crop zoomed by zf exceeds
        # card inner bounds, center-window the crop so pixels remain crisp exact 200% NEAREST.
        want_pair = bool(zs.get("compareDiff") and bg_diff_img is not None and fkey == "frameA")
        slot_max_w = (zoom_inner_w - 8) // 2 if want_pair else zoom_inner_w
        max_src_w = max(16, slot_max_w // zf)
        max_src_h = max(16, zoom_max_h // zf)

        cx_mid, cy_mid = (x0 + x1) // 2, (y0 + y1) // 2
        if cw > max_src_w:
            dx0 = max(0, min(src_img.width - max_src_w, cx_mid - max_src_w // 2))
            dx1 = dx0 + max_src_w
        else:
            dx0, dx1 = x0, x1
        if ch > max_src_h:
            dy0 = max(0, min(src_img.height - max_src_h, cy_mid - max_src_h // 2))
            dy1 = dy0 + max_src_h
        else:
            dy0, dy1 = y0, y1

        crop_a = src_img.crop((dx0, dy0, dx1, dy1))
        zoomed_a = crop_a.resize((crop_a.width * zf, crop_a.height * zf), Image.Resampling.NEAREST)

        # Draw char/ground ROI overlay boxes directly in zoomed pixel space so lines stay 1-2px crisp
        if zs.get("overlayBoxes"):
            zdraw = ImageDraw.Draw(zoomed_a)
            for (bx0, by0, bx1, by1), bcol, blabel in zs["overlayBoxes"]:
                zx0 = max(0, (bx0 - dx0) * zf)
                zy0 = max(0, (by0 - dy0) * zf)
                zx1 = min(zoomed_a.width - 1, (bx1 - dx0) * zf)
                zy1 = min(zoomed_a.height - 1, (by1 - dy0) * zf)
                if zx1 > zx0 and zy1 > zy0:
                    zdraw.rectangle([zx0, zy0, zx1, zy1], outline=bcol, width=2)
                    zdraw.rectangle([zx0, zy0, min(zoomed_a.width - 1, zx0 + len(blabel) * 7 + 6), min(zoomed_a.height - 1, zy0 + 14)], fill=bcol)
                    zdraw.text((zx0 + 3, zy0 + 1), blabel, fill=(10, 14, 20))

        if want_pair:
            crop_d = bg_diff_img.crop((dx0, dy0, dx1, dy1))
            zoomed_d = crop_d.resize((crop_d.width * zf, crop_d.height * zf), Image.Resampling.NEAREST)
            combined = Image.new("RGB", (zoomed_a.width + 8 + zoomed_d.width, zoomed_a.height), BG_CARD)
            combined.paste(zoomed_a, (0, 0))
            combined.paste(zoomed_d, (zoomed_a.width + 8, 0))
            cdraw = ImageDraw.Draw(combined)
            cdraw.rectangle([0, 0, zoomed_a.width - 1, zoomed_a.height - 1], outline=BORDER, width=1)
            cdraw.rectangle([zoomed_a.width + 8, 0, combined.width - 1, zoomed_a.height - 1], outline=BORDER, width=1)
            cdraw.rectangle([4, 4, 88, 20], fill=(10, 14, 20))
            cdraw.text((8, 6), f"A {zf * 100}%", fill=TEXT_PRI)
            cdraw.rectangle([zoomed_a.width + 12, 4, zoomed_a.width + 116, 20], fill=(10, 14, 20))
            cdraw.text((zoomed_a.width + 16, 6), f"10x DIFF {zf * 100}%", fill=ACCENT_GOLD)
            preview = combined
        else:
            preview = zoomed_a
            pdraw = ImageDraw.Draw(preview)
            pdraw.rectangle([0, 0, preview.width - 1, preview.height - 1], outline=BORDER, width=1)

        zs["displayCropPx"] = (dx0, dy0, dx1, dy1)
        rendered_zoom_cards.append((zs, preview))

    zoom_rows = math.ceil(len(rendered_zoom_cards) / zoom_cols) if rendered_zoom_cards else 0
    zoom_row_heights: List[int] = []
    for r in range(zoom_rows):
        row_items = rendered_zoom_cards[r * zoom_cols : (r + 1) * zoom_cols]
        max_ph = max(it[1].height for it in row_items)
        zoom_row_heights.append(max_ph + 76)

    # -------------------------------------------------------------------------
    # Footer Runtime Diagnostics Height
    # -------------------------------------------------------------------------
    rt = checks["runtime"]
    rt_err_lines: List[str] = []
    if rt.get("enabled"):
        for ce in (rt.get("errors", {}).get("consoleErrors") or [])[:2]:
            rt_err_lines.append(f"[CONSOLE ERR] {ce.get('text', '')[:140]}")
        for pe in (rt.get("errors", {}).get("pageErrors") or [])[:2]:
            rt_err_lines.append(f"[PAGE ERR] {str(pe)[:140]}")
        for he in (rt.get("errors", {}).get("httpErrors") or [])[:2]:
            rt_err_lines.append(f"[HTTP {he.get('status')}] {he.get('url', '')[:130]}")
        for rf in (rt.get("errors", {}).get("requestFailed") or [])[:2]:
            rt_err_lines.append(f"[REQ FAIL] {rf.get('failure')} — {rf.get('url', '')[:120]}")
        for fr in (rt.get("failureReasons") or [])[:2]:
            if not any(fr in line for line in rt_err_lines):
                rt_err_lines.append(f"[AUDIT FAIL] {fr}")
    footer_h = 68 + len(rt_err_lines[:4]) * 19

    banner_h = 136
    sec_hdr_h = 30
    total_h = (
        margin
        + banner_h
        + gap
        + sec_hdr_h + main_row_h
        + (gap + sec_hdr_h + sum(zoom_row_heights) + gap * max(0, zoom_rows - 1) if zoom_rows else 0)
        + gap
        + footer_h
        + margin
    )

    board = Image.new("RGB", (board_w, total_h), BG_CANVAS)
    draw = ImageDraw.Draw(board)

    # -------------------------------------------------------------------------
    # Draw Section 1: Executive Status Banner
    # -------------------------------------------------------------------------
    y = margin
    draw.rounded_rectangle([margin, y, board_w - margin, y + banner_h], radius=12, fill=BG_HEADER, outline=PASS_BD if overall_pass else FAIL_BD, width=2)

    status_txt = "  PASS  " if overall_pass else "  FAIL  "
    pill_w, _ = _draw_pill(
        draw,
        (margin + 18, y + 18),
        status_txt,
        f_badge_lg,
        PASS_BG if overall_pass else FAIL_BG,
        PASS_FG if overall_pass else FAIL_FG,
        pad_x=14,
        pad_y=8,
        radius=8,
        border=PASS_BD if overall_pass else FAIL_BD,
    )

    title_x = margin + 18 + pill_w + 18
    draw.text((title_x, y + 16), "STARFIRE AUTOMATED VISUAL REGRESSION QA BOARD", font=f_title, fill=TEXT_PRI)
    target_desc = report["target"].get("url") or "offline-image-mode"
    if len(target_desc) > 105:
        target_desc = "..." + target_desc[-102:]
    meta_line = f"Target: {target_desc}   |   Frame: {fw}x{fh}   |   UTC: {report['timestampUtc']}"
    draw.text((title_x, y + 46), meta_line, font=f_body, fill=TEXT_MUTED)

    # Metric Status Chips across Banner Bottom
    chip_y = y + 82
    chip_x = margin + 18

    def _chip_colors(enabled: bool, passed: Optional[bool]) -> Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
        if not enabled:
            return SKIP_BG, SKIP_FG, BORDER
        return (PASS_BG, PASS_FG, PASS_BD) if passed else (FAIL_BG, FAIL_FG, FAIL_BD)

    c1 = checks["bg_rigidity"]
    c1_txt = f"C1 BG Rigidity: {'PASS' if c1.get('passed') else 'FAIL'} mean={c1['metrics']['meanAbsDiff']:.4f} (<={c1['thresholds']['maxMean']})" if c1.get("enabled") else "C1 BG Rigidity: SKIP"
    w1, _ = _draw_pill(draw, (chip_x, chip_y), c1_txt, f_badge, *_chip_colors(c1.get("enabled", False), c1.get("passed"))[:2], pad_x=10, pad_y=6, border=_chip_colors(c1.get("enabled", False), c1.get("passed"))[2])
    chip_x += w1 + 10

    c2 = checks["char_luma"]
    if c2.get("enabled"):
        s2 = c2.get("summary", {})
        rng_s = f"[{s2['minRelDeltaPct']:+.1f}%..{s2['maxRelDeltaPct']:+.1f}%]" if s2.get("minRelDeltaPct") is not None else "no-pairs"
        c2_txt = f"C2 Char Luma: {'PASS' if c2.get('passed') else 'FAIL'} {s2.get('passedPairs', 0)}/{s2.get('totalPairs', 0)} {rng_s}"
    else:
        c2_txt = "C2 Char Luma: SKIP"
    w2, _ = _draw_pill(draw, (chip_x, chip_y), c2_txt, f_badge, *_chip_colors(c2.get("enabled", False), c2.get("passed"))[:2], pad_x=10, pad_y=6, border=_chip_colors(c2.get("enabled", False), c2.get("passed"))[2])
    chip_x += w2 + 10

    c3 = checks["ocean_warm"]
    c3_txt = f"C3 Ocean Purity: {'PASS' if c3.get('passed') else 'FAIL'} warm={c3['metrics']['warmPctFormatted']} ({c3['metrics']['warmPixels']}px)" if c3.get("enabled") else "C3 Ocean Purity: SKIP"
    w3, _ = _draw_pill(draw, (chip_x, chip_y), c3_txt, f_badge, *_chip_colors(c3.get("enabled", False), c3.get("passed"))[:2], pad_x=10, pad_y=6, border=_chip_colors(c3.get("enabled", False), c3.get("passed"))[2])
    chip_x += w3 + 10

    c4 = checks["runtime"]
    if c4.get("enabled"):
        m4 = c4["metrics"]
        tot_err = m4["consoleErrors"] + m4["pageErrors"] + m4["httpErrors"] + m4["requestFailed"]
        c4_txt = f"C4 Runtime/RAF: {'PASS' if c4.get('passed') else 'FAIL'} err={tot_err} rAF={m4['activeRafLoops']}/{c4['thresholds']['maxTickers']} GL2={m4['activeWebGL2Contexts']}"
    else:
        c4_txt = "C4 Runtime/RAF: SKIP"
    w4, _ = _draw_pill(draw, (chip_x, chip_y), c4_txt, f_badge, *_chip_colors(c4.get("enabled", False), c4.get("passed"))[:2], pad_x=10, pad_y=6, border=_chip_colors(c4.get("enabled", False), c4.get("passed"))[2])
    chip_x += w4 + 10

    c5_txt = f"C5 Board: {zoom_factor * 100}% ({len(rendered_zoom_cards)} ROIs)"
    _draw_pill(draw, (chip_x, chip_y), c5_txt, f_badge, PASS_BG, PASS_FG, pad_x=10, pad_y=6, border=PASS_BD)

    y += banner_h + gap

    # -------------------------------------------------------------------------
    # Draw Section 2: Full-Frame Comparison Strip
    # -------------------------------------------------------------------------
    draw.text((margin, y + 4), "FULL-FRAME COMPARISON & 10x BACKGROUND DIFF HEATMAP", font=f_sec, fill=ACCENT_GOLD)
    y += sec_hdr_h

    for idx, (title, sub, rimg, ppass) in enumerate(resized_main):
        px = margin + idx * (main_col_w + gap)
        bd = BORDER if ppass is None else (PASS_BD if ppass else FAIL_BD)
        draw.rounded_rectangle([px, y, px + main_col_w, y + main_row_h], radius=10, fill=BG_CARD, outline=bd, width=1 if ppass is None else 2)
        draw.text((px + 12, y + 10), title, font=f_badge, fill=TEXT_PRI)
        if ppass is not None:
            btxt = "PASS" if ppass else "FAIL"
            _draw_pill(draw, (px + main_col_w - 58, y + 7), btxt, f_badge, PASS_BG if ppass else FAIL_BG, PASS_FG if ppass else FAIL_FG, pad_x=8, pad_y=2, border=bd)
        ix = px + (main_col_w - rimg.width) // 2
        iy = y + 32 + (main_img_h - rimg.height) // 2
        board.paste(rimg, (ix, iy))
        draw.rectangle([ix, iy, ix + rimg.width - 1, iy + rimg.height - 1], outline=BORDER, width=1)
        draw.text((px + 12, y + main_row_h - 22), sub[:88], font=f_mono, fill=TEXT_MUTED)

    y += main_row_h + gap

    # -------------------------------------------------------------------------
    # Draw Section 3: 200% Nearest-Neighbor Zoomed Crops
    # -------------------------------------------------------------------------
    if rendered_zoom_cards:
        draw.text((margin, y + 4), f"{zoom_factor * 100}% NEAREST-NEIGHBOR ZOOM INSPECTION CROPS (PIXEL-EXACT, ZERO BLUR)", font=f_sec, fill=ACCENT_CYAN)
        y += sec_hdr_h

        for r in range(zoom_rows):
            rh = zoom_row_heights[r]
            row_items = rendered_zoom_cards[r * zoom_cols : (r + 1) * zoom_cols]
            for c_idx, (zs, preview) in enumerate(row_items):
                global_idx = r * zoom_cols + c_idx
                cx = margin + c_idx * (zoom_col_w + gap)
                zpass = zs.get("badgePass")
                bd = BORDER if zpass is None else (PASS_BD if zpass else FAIL_BD)
                draw.rounded_rectangle([cx, y, cx + zoom_col_w, y + rh], radius=10, fill=BG_CARD, outline=bd, width=1 if zpass is None else 2)

                label_str = f"Z{global_idx + 1}  {zs['label']}"
                if len(label_str) > 36:
                    label_str = label_str[:33] + "..."
                draw.text((cx + 12, y + 11), label_str, font=f_badge, fill=TEXT_PRI)

                btxt = str(zs.get("badgeText") or f"{zs['zoom'] * 100}%")
                tb = draw.textbbox((0, 0), btxt, font=f_badge)
                bw_est = (tb[2] - tb[0]) + 18
                p_bg = PASS_BG if zpass is True else (FAIL_BG if zpass is False else SKIP_BG)
                p_fg = PASS_FG if zpass is True else (FAIL_FG if zpass is False else TEXT_PRI)
                p_bd = PASS_BD if zpass is True else (FAIL_BD if zpass is False else BORDER)
                _draw_pill(draw, (cx + zoom_col_w - bw_est - 10, y + 7), btxt, f_badge, p_bg, p_fg, pad_x=8, pad_y=3, border=p_bd)

                img_area_h = rh - 76
                ix = cx + (zoom_col_w - preview.width) // 2
                iy = y + 36 + (img_area_h - preview.height) // 2
                board.paste(preview, (ix, iy))

                dx0, dy0, dx1, dy1 = zs["displayCropPx"]
                sub = zs.get("subMetric") or (
                    f"crop=({dx0},{dy0})-({dx1},{dy1}) {zs['zoom'] * 100}% NEAREST  |  meanY={zs['localLuma']}"
                    + (f"  localDiff={zs['localMeanDiff']}" if zs["localMeanDiff"] is not None else "")
                )
                draw.text((cx + 12, y + rh - 26), sub[:82], font=f_mono, fill=TEXT_MUTED)

            y += rh + gap

    # -------------------------------------------------------------------------
    # Draw Section 4: Runtime & Ticker Audit Footer
    # -------------------------------------------------------------------------
    f_bd = BORDER if not rt.get("enabled") else (PASS_BD if rt.get("passed") else FAIL_BD)
    draw.rounded_rectangle([margin, y, board_w - margin, y + footer_h], radius=10, fill=BG_HEADER, outline=f_bd, width=1 if not rt.get("enabled") else 2)
    draw.text((margin + 14, y + 10), "RUNTIME INTEGRITY & SINGLE-ACTIVE WEBGL2 TICKER AUDIT", font=f_badge, fill=ACCENT_GOLD)

    if rt.get("enabled"):
        m4 = rt["metrics"]
        summary_line = (
            f"ConsoleErr={m4['consoleErrors']}  PageErr={m4['pageErrors']}  HTTP>=400={m4['httpErrors']}  "
            f"ReqFail={m4['requestFailed']}   |   ActiveRafLoops={m4['activeRafLoops']} (max={rt['thresholds']['maxTickers']}, "
            f"peak/frame={m4['maxRafCallbacksPerFrame']}, {m4['rafCallsPerSecond']:.1f} calls/s over {m4['rafFramesObserved']} frames)   |   "
            f"WebGL2={m4['activeWebGL2Contexts']} (activeGL={m4['activeWebGLContexts']}/{rt['thresholds']['maxWebGLContexts']}, "
            f"created={m4['totalWebGLContextsCreated']})"
        )
        draw.text((margin + 14, y + 34), summary_line, font=f_mono_b, fill=PASS_FG if rt["passed"] else FAIL_FG)
        for e_idx, eline in enumerate(rt_err_lines[:4]):
            draw.text((margin + 14, y + 56 + e_idx * 19), eline, font=f_mono, fill=FAIL_FG)
    else:
        draw.text((margin + 14, y + 34), "Runtime/Ticker check not enabled (--check-runtime to enable browser console/HTTP/WebGL2/rAF audit).", font=f_mono, fill=TEXT_MUTED)

    board_path = str(out_dir / "qa_regression_board.png")
    board.save(board_path)
    return board_path, zoom_report_list


# =============================================================================
# CLI Parser & Config Merger
# =============================================================================
def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="qa_verify_harness.py",
        description="Starfire Reusable Automated Visual Regression & Runtime QA Harness (Checks 1-5).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    # Internal worker mode (used automatically when splitting PIL/numpy vs Playwright Pythons)
    p.add_argument("--_playwright-worker", dest="_playwright_worker", default=None, help=argparse.SUPPRESS)

    # Config & Target
    p.add_argument("--config", default=None, help="Path to JSON QA config file (CLI flags override JSON values).")
    p.add_argument("--url", default=None, help="Full target URL to audit (e.g. http://127.0.0.1:8765/exp_tech_lab/tech_frontier_poc.html).")
    p.add_argument("--serve-dir", default=None, help="Start an ephemeral 127.0.0.1 static HTTP server for this directory.")
    p.add_argument("--page", default=None, help="Relative HTML path (with optional query) under --serve-dir.")
    p.add_argument("--viewport", default=None, help="Viewport size WxH (e.g. 1280x720).")
    p.add_argument("--device-scale-factor", type=float, default=None, help="Browser deviceScaleFactor.")
    p.add_argument("--screenshot-selector", default=None, help="Optional CSS selector to screenshot instead of full viewport.")
    p.add_argument("--wait-ready-expr", default=None, help="JS expression polled until truthy before auditing/capturing.")
    p.add_argument("--wait-ready-timeout-ms", type=int, default=None, help="Timeout in ms for --wait-ready-expr.")
    p.add_argument("--screenshot-timeout-ms", type=int, default=None, help="Timeout in ms for Playwright screenshot capture (default 120000).")
    p.add_argument("--settle-ms", type=int, default=None, help="Wait ms after page load/ready before runtime audit.")
    p.add_argument("--eval-after-load", default=None, help="JS evaluated once after load/ready BEFORE runtime audit.")
    p.add_argument("--eval-setup", default=None, help="JS evaluated once AFTER runtime audit and BEFORE Frame A capture.")
    p.add_argument("--browser-arg", action="append", default=None, help="Extra Chromium launch arg (repeatable).")

    # Offline analysis mode (optional — skips Playwright)
    p.add_argument("--offline-frame-a", default=None, help="Offline mode: path to existing Frame A PNG.")
    p.add_argument("--offline-frame-b", default=None, help="Offline mode: path to existing Frame B PNG.")
    p.add_argument("--offline-ocean-frame", default=None, help="Offline mode: path to existing Ocean frame PNG.")

    # Check toggles
    p.add_argument("--check-all", action="store_true", help="Enable Checks 1, 2, 3, 4, and 5.")
    p.add_argument("--check-bg-rigidity", dest="check_bg_rigidity", action="store_true", default=None, help="Enable Check 1: 10x Background Rigidity Diff.")
    p.add_argument("--no-check-bg-rigidity", dest="check_bg_rigidity", action="store_false", help="Disable Check 1.")
    p.add_argument("--check-char-luma", dest="check_char_luma", action="store_true", default=None, help="Enable Check 2: Character-to-Ground Luminance Ratio.")
    p.add_argument("--no-check-char-luma", dest="check_char_luma", action="store_false", help="Disable Check 2.")
    p.add_argument("--check-ocean-warm", dest="check_ocean_warm", action="store_true", default=None, help="Enable Check 3: Aquatic/Ocean Zero-Warm-Color Redline.")
    p.add_argument("--no-check-ocean-warm", dest="check_ocean_warm", action="store_false", help="Disable Check 3.")
    p.add_argument("--check-runtime", dest="check_runtime", action="store_true", default=None, help="Enable Check 4: Zero Console/Page/HTTP Errors & Single-Active WebGL2 Ticker Audit.")
    p.add_argument("--no-check-runtime", dest="check_runtime", action="store_false", help="Disable Check 4.")

    # Check 1 options
    p.add_argument("--eval-before-a", default=None, help="JS hook evaluated before capturing Frame A.")
    p.add_argument("--eval-before-b", default=None, help="JS hook evaluated before capturing Frame B.")
    p.add_argument("--delta-ms", type=int, default=None, help="Wait ms between Frame A and Frame B.")
    p.add_argument("--exclude-rect", action="append", default=None, help="Foreground exclusion rect x,y,w,h (norm 0-1 or px; repeatable).")
    p.add_argument("--include-rect", action="append", default=None, help="Optional background include rect x,y,w,h (repeatable).")
    p.add_argument("--bg-max-mean", type=float, default=None, help="Check 1 pass threshold for background mean_abs_diff (0-255 scale).")
    p.add_argument("--bg-max-peak", type=float, default=None, help="Optional Check 1 pass threshold for background max_abs_diff.")
    p.add_argument("--diff-amplify", type=float, default=None, help="Visual diff amplification multiplier (default 10.0).")

    # Check 2 options
    p.add_argument(
        "--char-luma-pair",
        action="append",
        default=None,
        help="Check 2 ROI pair: NAME:cx,cy,cw,ch:gx,gy,gw,gh (norm or px; repeatable).",
    )
    p.add_argument("--char-luma-min", type=float, default=None, help="Check 2 min relDeltaPct (default -18.0).")
    p.add_argument("--char-luma-max", type=float, default=None, help="Check 2 max relDeltaPct (default +15.0).")
    p.add_argument("--char-luma-frame", default=None, help="Frame key for Check 2 (frameA|frameB|oceanFrame).")
    p.add_argument("--char-ignore-white", action="store_true", default=None, help="Mask near-white pixels (>=250) inside charRect.")

    # Check 3 options
    p.add_argument("--ocean-url", default=None, help="Optional separate URL for Ocean/Aquatic scene capture.")
    p.add_argument("--ocean-eval", default=None, help="Optional JS hook to switch current page into Ocean/Aquatic mode.")
    p.add_argument("--ocean-wait-ms", type=int, default=None, help="Wait ms after --ocean-eval before capturing ocean frame.")
    p.add_argument("--ocean-rect", default=None, help="Optional scan rect x,y,w,h for Check 3.")
    p.add_argument("--ocean-exclude-rect", action="append", default=None, help="Optional exclude rect x,y,w,h for Check 3 (repeatable).")
    p.add_argument("--warm-r-ratio", type=float, default=None, help="Check 3 R > max(G,B) * ratio threshold (default 1.15).")
    p.add_argument("--warm-r-diff", type=float, default=None, help="Check 3 R - max(G,B) >= diff threshold (default 18.0).")
    p.add_argument("--warm-r-min", type=float, default=None, help="Check 3 R >= min threshold (default 40.0).")
    p.add_argument("--ocean-max-warm-pct", type=float, default=None, help="Check 3 max allowed warm_pct (default 0.0).")

    # Check 4 options
    p.add_argument("--runtime-window-ms", type=int, default=None, help="Check 4 steady-state rAF/WebGL audit window in ms (default 800).")
    p.add_argument("--max-tickers", type=int, default=None, help="Check 4 max active rAF loops (default 1).")
    p.add_argument("--min-tickers", type=int, default=None, help="Check 4 min active rAF loops (default 0).")
    p.add_argument("--max-webgl-contexts", type=int, default=None, help="Check 4 max active WebGL/WebGL2 contexts (default 1).")
    p.add_argument("--require-webgl2", action="store_true", default=None, help="Check 4 require at least 1 active WebGL2 context.")
    p.add_argument("--ignore-http-pattern", action="append", default=None, help="Regex for HTTP >=400 URLs to ignore (repeatable).")

    # Check 5 output & zoom board options
    p.add_argument("--out-dir", default=None, help="Output directory for qa_regression_board.png, qa_report.json, and captures.")
    p.add_argument("--zoom-roi", action="append", default=None, help="200%% zoom ROI spec: LABEL:x,y,w,h (norm or px; repeatable).")
    p.add_argument("--zoom-factor", type=int, default=None, help="Nearest-neighbor zoom factor (default 2 = 200%%).")
    p.add_argument("--no-board", action="store_true", help="Skip generating qa_regression_board.png (still writes qa_report.json).")

    # Environment overrides
    p.add_argument("--playwright-python", default=None, help="Explicit path to Python interpreter with playwright installed.")
    p.add_argument("--image-python", default=None, help="Explicit path to Python interpreter with PIL and numpy installed.")
    p.add_argument("--quiet", action="store_true", help="Print only compact JSON summary to stdout.")
    return p


def _build_effective_config(args: argparse.Namespace) -> Dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if args.config:
        with open(args.config, "r", encoding="utf-8") as fh:
            user_cfg = json.load(fh)
        cfg = _deep_merge(cfg, user_cfg)

    t = cfg["target"]
    off = cfg["offline"]
    c = cfg["checks"]

    if args.url is not None:
        t["url"] = args.url
    if args.serve_dir is not None:
        t["serveDir"] = args.serve_dir
    if args.page is not None:
        t["page"] = args.page
    if args.viewport is not None:
        m = re.match(r"^\s*(\d+)\s*[xX]\s*(\d+)\s*$", args.viewport)
        if not m:
            raise ValueError(f"Invalid --viewport format (expected WxH): {args.viewport!r}")
        t["viewport"] = {"width": int(m.group(1)), "height": int(m.group(2))}
    if args.device_scale_factor is not None:
        t["deviceScaleFactor"] = args.device_scale_factor
    if args.screenshot_selector is not None:
        t["screenshotSelector"] = args.screenshot_selector
    if args.wait_ready_expr is not None:
        t["waitReadyExpr"] = args.wait_ready_expr
    if args.wait_ready_timeout_ms is not None:
        t["waitReadyTimeoutMs"] = args.wait_ready_timeout_ms
    if args.screenshot_timeout_ms is not None:
        t["screenshotTimeoutMs"] = args.screenshot_timeout_ms
    if args.settle_ms is not None:
        t["settleMs"] = args.settle_ms
    if args.eval_after_load is not None:
        t["evalAfterLoad"] = args.eval_after_load
    if args.eval_setup is not None:
        t["evalSetup"] = args.eval_setup
    if args.browser_arg:
        t["browserArgs"] = list(t.get("browserArgs") or []) + list(args.browser_arg)

    if args.offline_frame_a is not None:
        off["frameA"] = args.offline_frame_a
    if args.offline_frame_b is not None:
        off["frameB"] = args.offline_frame_b
    if args.offline_ocean_frame is not None:
        off["oceanFrame"] = args.offline_ocean_frame

    if args.check_all:
        c["bgRigidity"]["enabled"] = True
        c["charLuma"]["enabled"] = True
        c["oceanWarm"]["enabled"] = True
        c["runtime"]["enabled"] = True
        c["board"]["enabled"] = True

    if args.check_bg_rigidity is not None:
        c["bgRigidity"]["enabled"] = args.check_bg_rigidity
    if args.check_char_luma is not None:
        c["charLuma"]["enabled"] = args.check_char_luma
    if args.check_ocean_warm is not None:
        c["oceanWarm"]["enabled"] = args.check_ocean_warm
    if args.check_runtime is not None:
        c["runtime"]["enabled"] = args.check_runtime

    # Check 1 CLI overrides
    if args.eval_before_a is not None:
        c["bgRigidity"]["evalBeforeA"] = args.eval_before_a
    if args.eval_before_b is not None:
        c["bgRigidity"]["evalBeforeB"] = args.eval_before_b
    if args.delta_ms is not None:
        c["bgRigidity"]["deltaMs"] = args.delta_ms
    if args.exclude_rect:
        c["bgRigidity"]["excludeRects"] = list(c["bgRigidity"].get("excludeRects") or []) + [
            _parse_rect_csv(r) for r in args.exclude_rect
        ]
    if args.include_rect:
        c["bgRigidity"]["includeRects"] = list(c["bgRigidity"].get("includeRects") or []) + [
            _parse_rect_csv(r) for r in args.include_rect
        ]
    if args.bg_max_mean is not None:
        c["bgRigidity"]["maxMean"] = args.bg_max_mean
    if args.bg_max_peak is not None:
        c["bgRigidity"]["maxPeak"] = args.bg_max_peak
    if args.diff_amplify is not None:
        c["bgRigidity"]["diffAmplify"] = args.diff_amplify

    # Check 2 CLI overrides
    if args.char_luma_pair:
        parsed_pairs = []
        for spec in args.char_luma_pair:
            parts = spec.split(":")
            if len(parts) != 3:
                raise ValueError(f"Invalid --char-luma-pair (expected NAME:cx,cy,cw,ch:gx,gy,gw,gh): {spec!r}")
            parsed_pairs.append({
                "name": parts[0].strip(),
                "charRect": _parse_rect_csv(parts[1]),
                "groundRect": _parse_rect_csv(parts[2]),
            })
        c["charLuma"]["pairs"] = list(c["charLuma"].get("pairs") or []) + parsed_pairs
    if args.char_luma_min is not None:
        c["charLuma"]["minDeltaPct"] = args.char_luma_min
    if args.char_luma_max is not None:
        c["charLuma"]["maxDeltaPct"] = args.char_luma_max
    if args.char_luma_frame is not None:
        c["charLuma"]["frame"] = args.char_luma_frame
    if args.char_ignore_white is not None:
        c["charLuma"]["ignoreNearWhite"] = args.char_ignore_white

    # Check 3 CLI overrides
    if args.ocean_url is not None:
        c["oceanWarm"]["oceanUrl"] = args.ocean_url
    if args.ocean_eval is not None:
        c["oceanWarm"]["oceanEval"] = args.ocean_eval
    if args.ocean_wait_ms is not None:
        c["oceanWarm"]["oceanWaitMs"] = args.ocean_wait_ms
    if args.ocean_rect is not None:
        c["oceanWarm"]["oceanRect"] = _parse_rect_csv(args.ocean_rect)
    if args.ocean_exclude_rect:
        c["oceanWarm"]["excludeRects"] = list(c["oceanWarm"].get("excludeRects") or []) + [
            _parse_rect_csv(r) for r in args.ocean_exclude_rect
        ]
    if args.warm_r_ratio is not None:
        c["oceanWarm"]["rRatio"] = args.warm_r_ratio
    if args.warm_r_diff is not None:
        c["oceanWarm"]["rDiffMin"] = args.warm_r_diff
    if args.warm_r_min is not None:
        c["oceanWarm"]["rMin"] = args.warm_r_min
    if args.ocean_max_warm_pct is not None:
        c["oceanWarm"]["maxWarmPct"] = args.ocean_max_warm_pct

    # Check 4 CLI overrides
    if args.runtime_window_ms is not None:
        c["runtime"]["auditWindowMs"] = args.runtime_window_ms
    if args.max_tickers is not None:
        c["runtime"]["maxTickers"] = args.max_tickers
    if args.min_tickers is not None:
        c["runtime"]["minTickers"] = args.min_tickers
    if args.max_webgl_contexts is not None:
        c["runtime"]["maxWebGLContexts"] = args.max_webgl_contexts
    if args.require_webgl2 is not None:
        c["runtime"]["requireWebGL2"] = args.require_webgl2
    if args.ignore_http_pattern:
        c["runtime"]["ignoreHttpUrlPatterns"] = list(c["runtime"].get("ignoreHttpUrlPatterns") or []) + list(args.ignore_http_pattern)

    # Check 5 CLI overrides
    if args.out_dir is not None:
        cfg["outDir"] = args.out_dir
    if args.zoom_roi:
        parsed_zooms = []
        for spec in args.zoom_roi:
            if ":" not in spec:
                raise ValueError(f"Invalid --zoom-roi (expected LABEL:x,y,w,h): {spec!r}")
            lbl, rcsv = spec.rsplit(":", 1)
            parsed_zooms.append({"label": lbl.strip(), "rect": _parse_rect_csv(rcsv)})
        c["board"]["zoomRois"] = list(c["board"].get("zoomRois") or []) + parsed_zooms
    if args.zoom_factor is not None:
        c["board"]["zoomFactor"] = args.zoom_factor
    if args.no_board:
        c["board"]["enabled"] = False

    return cfg


# =============================================================================
# Main Orchestrator
# =============================================================================
def _run_playwright_worker_cli(job_path: str) -> int:
    with open(job_path, "r", encoding="utf-8") as fh:
        job = json.load(fh)
    result = run_playwright_capture(job)
    out_meta = job["resultPath"]
    with open(out_meta, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    return 0


def _print_console_report(report: Dict[str, Any]) -> None:
    status = "PASS" if report["overallPass"] else "FAIL"
    print(f"\n{'=' * 74}")
    print(f"  STARFIRE QA VERIFY HARNESS  —  OVERALL: [{status}]  (exit={report['exitCode']})")
    print(f"{'=' * 74}")
    print(f"  Target     : {report['target'].get('url') or 'offline'}")
    print(f"  Report JSON: {report['artifacts']['reportJson']}")
    if report["artifacts"].get("boardPng"):
        print(f"  QA Board   : {report['artifacts']['boardPng']}")
    print(f"{'-' * 74}")
    ch = report["checks"]

    if ch["bg_rigidity"]["enabled"]:
        m = ch["bg_rigidity"]["metrics"]
        t = ch["bg_rigidity"]["thresholds"]
        st = "PASS" if ch["bg_rigidity"]["passed"] else "FAIL"
        print(f"  [Check 1 | {st}] 10x BG Rigidity : mean={m['meanAbsDiff']:.6f} (<= {t['maxMean']}) | max={m['maxAbsDiff']:.2f} | changedBgPx={m['changedBgPixels']}")

    if ch["char_luma"]["enabled"]:
        st = "PASS" if ch["char_luma"]["passed"] else "FAIL"
        s = ch["char_luma"]["summary"]
        print(f"  [Check 2 | {st}] Char/Gnd Luma   : {s['passedPairs']}/{s['totalPairs']} pairs passed (range {s['minRelDeltaPct']}..{s['maxRelDeltaPct']}%)")
        for pr in ch["char_luma"]["pairs"]:
            pst = "PASS" if pr["passed"] else "FAIL"
            dstr = f"{pr['relDeltaPct']:+.2f}%" if pr["relDeltaPct"] is not None else "N/A"
            print(f"      - {pr['name']}: [{pst}] charY={pr['charLuma']} gndY={pr['groundLuma']} delta={dstr}")

    if ch["ocean_warm"]["enabled"]:
        m = ch["ocean_warm"]["metrics"]
        st = "PASS" if ch["ocean_warm"]["passed"] else "FAIL"
        print(f"  [Check 3 | {st}] Ocean Zero-Warm : warm={m['warmPctFormatted']} ({m['warmPixels']}/{m['totalPixels']} px) | magenta_info={m['magentaPixelsInfo']} px")

    if ch["runtime"]["enabled"]:
        m = ch["runtime"]["metrics"]
        st = "PASS" if ch["runtime"]["passed"] else "FAIL"
        print(
            f"  [Check 4 | {st}] Runtime & Ticker: consoleErr={m['consoleErrors']} pageErr={m['pageErrors']} "
            f"httpErr={m['httpErrors']} reqFail={m['requestFailed']} | activeRafLoops={m['activeRafLoops']} "
            f"(max={ch['runtime']['thresholds']['maxTickers']}) | GL2={m['activeWebGL2Contexts']} activeGL={m['activeWebGLContexts']}"
        )
        for reason in ch["runtime"].get("failureReasons") or []:
            print(f"      ! {reason}")

    if ch["board"]["enabled"]:
        st = "PASS" if ch["board"]["passed"] else "FAIL"
        print(f"  [Check 5 | {st}] Zoom QA Board   : {len(ch['board'].get('zoomRois') or [])} crops @ {ch['board'].get('zoomFactor', 2) * 100}% nearest-neighbor")
    print(f"{'=' * 74}\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    # 1. Internal Playwright worker mode (runs in Playwright Python, zero PIL/numpy needed)
    if args._playwright_worker:
        return _run_playwright_worker_cli(args._playwright_worker)

    # 2. Ensure main analysis process runs in a Python with PIL + numpy
    if not _has_modules(["PIL", "numpy"]):
        img_py = _find_python_with(["PIL", "numpy"], preferred=args.image_python, env_var="QA_IMAGE_PYTHON")
        if not img_py:
            print(
                "ERROR: Could not locate a Python interpreter with PIL (Pillow) and numpy installed. "
                "Specify --image-python or install pillow & numpy.",
                file=sys.stderr,
            )
            return 2
        forwarded = list(sys.argv[1:] if argv is None else argv)
        if _has_modules(["playwright"]) and "--playwright-python" not in forwarded:
            forwarded = ["--playwright-python", os.path.abspath(sys.executable)] + forwarded
        proc = subprocess.run([img_py, os.path.abspath(__file__), *forwarded])
        return proc.returncode

    # 3. Parse & merge config
    try:
        cfg = _build_effective_config(args)
    except Exception as exc:
        print(f"ERROR: Configuration error: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(os.path.abspath(cfg["outDir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    offline_mode = bool(cfg["offline"].get("frameA"))
    checks_cfg = cfg["checks"]
    target_cfg = cfg["target"]

    # Validate target or offline sources
    server: Optional[_ThreadingHTTPServer] = None
    pw_py_used: Optional[str] = None
    unified_process = False

    try:
        if not offline_mode:
            if target_cfg.get("serveDir"):
                server, port = _start_ephemeral_server(target_cfg["serveDir"])
                rel_page = (target_cfg.get("page") or "").lstrip("/")
                if not target_cfg.get("url"):
                    target_cfg["url"] = f"http://127.0.0.1:{port}/{rel_page}"
                # Resolve relative oceanUrl under serveDir as well
                oc_url = checks_cfg["oceanWarm"].get("oceanUrl")
                if oc_url and not re.match(r"^https?://", oc_url):
                    checks_cfg["oceanWarm"]["oceanUrl"] = f"http://127.0.0.1:{port}/{oc_url.lstrip('/')}"
            if not target_cfg.get("url"):
                print(
                    "ERROR: Provide --url, or (--serve-dir + --page), or --config, or --offline-frame-a.",
                    file=sys.stderr,
                )
                return 2

            # Run Playwright capture either in-process (unified env) or via Playwright Python worker
            job = {
                "target": target_cfg,
                "checks": checks_cfg,
                "outDir": str(out_dir),
            }
            if _has_modules(["playwright"]):
                pw_py_used = os.path.abspath(sys.executable)
                unified_process = True
                capture_res = run_playwright_capture(job)
            else:
                pw_py_used = _find_python_with(
                    ["playwright"],
                    preferred=args.playwright_python,
                    env_var="QA_PLAYWRIGHT_PYTHON",
                )
                if not pw_py_used:
                    print(
                        "ERROR: Could not locate a Python interpreter with playwright installed. "
                        "Specify --playwright-python or QA_PLAYWRIGHT_PYTHON.",
                        file=sys.stderr,
                    )
                    return 2
                with tempfile.TemporaryDirectory(prefix="qa_pw_job_") as tmpd:
                    job_path = os.path.join(tmpd, "job.json")
                    res_path = os.path.join(tmpd, "result.json")
                    job["resultPath"] = res_path
                    with open(job_path, "w", encoding="utf-8") as fh:
                        json.dump(job, fh, indent=2)
                    proc = subprocess.run(
                        [pw_py_used, os.path.abspath(__file__), "--_playwright-worker", job_path],
                        capture_output=True,
                        text=True,
                    )
                    if proc.returncode != 0:
                        print("ERROR: Playwright capture worker failed:", file=sys.stderr)
                        if proc.stdout:
                            print(proc.stdout, file=sys.stderr)
                        if proc.stderr:
                            print(proc.stderr, file=sys.stderr)
                        return 2
                    with open(res_path, "r", encoding="utf-8") as fh:
                        capture_res = json.load(fh)
        else:
            # Offline image analysis mode
            frames = {"frameA": os.path.abspath(cfg["offline"]["frameA"])}
            if cfg["offline"].get("frameB"):
                frames["frameB"] = os.path.abspath(cfg["offline"]["frameB"])
            if cfg["offline"].get("oceanFrame"):
                frames["oceanFrame"] = os.path.abspath(cfg["offline"]["oceanFrame"])
            capture_res = {
                "capturedFrames": frames,
                "extraFrames": cfg["offline"].get("extraFrames") or [],
                "runtimeAudit": {},
                "postCaptureWebGL": {},
                "errors": {},
            }
            if checks_cfg["runtime"].get("enabled"):
                print("WARNING: Check 4 (--check-runtime) requires live Playwright capture; disabling in offline mode.", file=sys.stderr)
                checks_cfg["runtime"]["enabled"] = False
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()

    frames_map: Dict[str, str] = capture_res["capturedFrames"]
    extra_frames: List[Dict[str, str]] = capture_res.get("extraFrames") or []

    # -------------------------------------------------------------------------
    # Execute Checks 1-4 Analysis
    # -------------------------------------------------------------------------
    bg_diff_img = None
    bg_mask = None
    ocean_vis_img = None

    if checks_cfg["bgRigidity"].get("enabled"):
        if "frameB" not in frames_map:
            print("ERROR: Check 1 (--check-bg-rigidity) requires Frame B (--offline-frame-b or live capture).", file=sys.stderr)
            return 2
        check1_res, bg_diff_img, bg_mask = run_check_bg_rigidity(
            frames_map["frameA"],
            frames_map["frameB"],
            extra_frames,
            checks_cfg["bgRigidity"],
            out_dir,
        )
    else:
        check1_res = {"enabled": False, "passed": None}

    if checks_cfg["charLuma"].get("enabled"):
        check2_res = run_check_char_luma(frames_map, checks_cfg["charLuma"])
    else:
        check2_res = {"enabled": False, "passed": None}

    if checks_cfg["oceanWarm"].get("enabled"):
        ocean_frame_key = checks_cfg["oceanWarm"].get("frame", "auto")
        if ocean_frame_key == "auto":
            ocean_target = frames_map.get("oceanFrame") or frames_map["frameA"]
        else:
            ocean_target = frames_map.get(ocean_frame_key) or frames_map["frameA"]
        check3_res, ocean_vis_img = run_check_ocean_warm(ocean_target, checks_cfg["oceanWarm"], out_dir)
    else:
        check3_res = {"enabled": False, "passed": None}

    if checks_cfg["runtime"].get("enabled"):
        check4_res = evaluate_check_runtime(capture_res, checks_cfg["runtime"])
    else:
        check4_res = {"enabled": False, "passed": None}

    enabled_checks: List[str] = []
    check_statuses: List[bool] = []
    for cname, cres in [
        ("bg_rigidity", check1_res),
        ("char_luma", check2_res),
        ("ocean_warm", check3_res),
        ("runtime", check4_res),
    ]:
        if cres.get("enabled"):
            enabled_checks.append(cname)
            check_statuses.append(bool(cres["passed"]))

    board_enabled = bool(checks_cfg["board"].get("enabled", True))
    if board_enabled:
        enabled_checks.append("board")

    overall_pass = all(check_statuses) if check_statuses else True
    exit_code = 0 if overall_pass else 1

    report_path = str(out_dir / "qa_report.json")
    report: Dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "timestampUtc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overallPass": overall_pass,
        "exitCode": exit_code,
        "target": {
            "url": target_cfg.get("url"),
            "viewport": target_cfg.get("viewport"),
            "deviceScaleFactor": target_cfg.get("deviceScaleFactor"),
            "screenshotSelector": target_cfg.get("screenshotSelector"),
            "offlineMode": offline_mode,
        },
        "environment": {
            "analysisPython": os.path.abspath(sys.executable),
            "playwrightPython": pw_py_used,
            "unifiedProcess": unified_process,
        },
        "enabledChecks": enabled_checks,
        "checks": {
            "bg_rigidity": check1_res,
            "char_luma": check2_res,
            "ocean_warm": check3_res,
            "runtime": check4_res,
            "board": {"enabled": board_enabled, "passed": True if board_enabled else None},
        },
        "artifacts": {
            "reportJson": report_path,
            "boardPng": None,
            "frameA": frames_map.get("frameA"),
            "frameB": frames_map.get("frameB"),
            "bgDiff10x": check1_res.get("artifacts", {}).get("diffHeatmap10x") if check1_res.get("enabled") else None,
            "oceanFrame": frames_map.get("oceanFrame"),
            "oceanWarmOverlay": check3_res.get("artifacts", {}).get("warmOverlay") if check3_res.get("enabled") else None,
        },
    }

    # -------------------------------------------------------------------------
    # Check 5: Build 200% Zoom QA Board & Write Machine-Readable JSON Report
    # -------------------------------------------------------------------------
    if board_enabled:
        board_path, zoom_list = build_qa_regression_board(
            report,
            frames_map,
            bg_diff_img,
            ocean_vis_img,
            checks_cfg["board"],
            out_dir,
            bg_mask=bg_mask,
        )
        report["artifacts"]["boardPng"] = board_path
        report["checks"]["board"] = {
            "enabled": True,
            "passed": True,
            "boardPath": board_path,
            "zoomFactor": int(checks_cfg["board"].get("zoomFactor", 2)),
            "zoomRois": zoom_list,
        }

    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    if args.quiet:
        print(json.dumps({
            "overallPass": overall_pass,
            "exitCode": exit_code,
            "reportJson": report_path,
            "boardPng": report["artifacts"]["boardPng"],
        }))
    else:
        _print_console_report(report)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
