/**
 * Starfire Experiment H5e (Optimization A) — Non-Blocking `KHR_parallel_shader_compile`
 * Two-Phase Shader Compilation & Idle Prewarm Queue.
 *
 * Exposes `window.H5eParallelCompile` (and CommonJS `module.exports`).
 *
 * Engineering Invariants:
 *   1. Probes `gl.getExtension('KHR_parallel_shader_compile')` (`COMPLETION_STATUS_KHR = 0x91B1`).
 *   2. When supported:
 *        - Phase 1 (`beginAsyncProgram`): calls `compileShader` + `attachShader` + `linkProgram`
 *          WITHOUT querying `COMPILE_STATUS` or `LINK_STATUS` synchronously (zero main-thread stall).
 *        - Phase 2 (`pollPending`): polls `getProgramParameter(prog, COMPLETION_STATUS_KHR)` across
 *          idle frames and finalizes uniforms + deletes shader objects once complete.
 *        - On-demand (`finalizeSync`): if a program is needed before idle completion, finalizes it
 *          immediately without recompiling.
 *   3. When NOT supported (e.g., SwiftShader software WebGL2):
 *        - Honestly reports `parallelCompileSupported: false`, `parallelCompileUsed: false`,
 *          `fallbackMode: 'sync_on_demand_lazy'`.
 *        - NEVER speculatively compiles unused secondary shaders synchronously during cold boot;
 *          compiles them lazily only on first actual use.
 *   4. Zero handle leaks: `dispose()` cancels all timers/rAF callbacks and deletes every pending
 *      WebGLShader and WebGLProgram handle (plus any ready programs not handed off to a parent owner).
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H5eParallelCompile = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  class H5eParallelCompile {
    constructor(gl, opts) {
      var o = opts || {};
      this.gl = gl || null;
      this.disposed = false;
      this._disableParallel = Boolean(o.disableParallelCompile);
      this._onProgramFinalized = typeof o.onProgramFinalized === 'function' ? o.onProgramFinalized : null;
      this._parentOwnsFinalized = Boolean(this._onProgramFinalized);

      this.ext = null;
      if (this.gl && !this._disableParallel) {
        try {
          this.ext = this.gl.getExtension('KHR_parallel_shader_compile') || null;
        } catch (_) {
          this.ext = null;
        }
      }

      this.supported = Boolean(this.ext);
      this.completionStatusEnum = this.ext ? this.ext.COMPLETION_STATUS_KHR : null;
      this.completionStatusHex = this.completionStatusEnum !== null
        ? ('0x' + this.completionStatusEnum.toString(16).toUpperCase())
        : null;

      this._pending = new Map();
      this._ready = new Map();
      this._deferredSpecs = new Map();
      this._timings = [];

      this._parallelCompileUsed = false;
      this._prewarmScheduled = false;
      this._prewarmCompletedInIdle = false;
      this._prewarmTargetIds = [];
      this._prewarmQueue = [];
      this._idleHandle = 0;
      this._idleKind = null; // 'ric' | 'timeout' | 'raf'
      this._pollHandle = 0;
      this._pollKind = null;
      this._asyncSubmittedCount = 0;
      this._syncFinalizedCount = 0;
      this._idleFinalizedCount = 0;
    }

    _clearTimers() {
      if (this._idleHandle) {
        try {
          if (this._idleKind === 'ric' && typeof root.cancelIdleCallback === 'function') {
            root.cancelIdleCallback(this._idleHandle);
          } else if (this._idleKind === 'raf' && typeof root.cancelAnimationFrame === 'function') {
            root.cancelAnimationFrame(this._idleHandle);
          } else {
            clearTimeout(this._idleHandle);
          }
        } catch (_) {}
        this._idleHandle = 0;
        this._idleKind = null;
      }
      if (this._pollHandle) {
        try {
          if (this._pollKind === 'raf' && typeof root.cancelAnimationFrame === 'function') {
            root.cancelAnimationFrame(this._pollHandle);
          } else {
            clearTimeout(this._pollHandle);
          }
        } catch (_) {}
        this._pollHandle = 0;
        this._pollKind = null;
      }
    }

    _deletePendingEntryHandles(entry) {
      if (!entry || !this.gl) return;
      var gl = this.gl;
      if (entry.vs) {
        try { gl.deleteShader(entry.vs); } catch (_) {}
        entry.vs = null;
      }
      if (entry.fs) {
        try { gl.deleteShader(entry.fs); } catch (_) {}
        entry.fs = null;
      }
      if (entry.prog) {
        try { gl.deleteProgram(entry.prog); } catch (_) {}
        entry.prog = null;
      }
    }

    /**
     * Phase 1: Submit shader compile & program link without querying COMPILE_STATUS or LINK_STATUS.
     */
    beginAsyncProgram(id, vsSrc, fsSrc, uniformNames, opts) {
      if (this.disposed || !this.gl) {
        return { state: 'disposed', id: id, program: null };
      }
      if (this._ready.has(id)) {
        return { state: 'ready', id: id, program: this._ready.get(id) };
      }
      if (this._pending.has(id)) {
        return { state: 'pending', id: id, program: null };
      }

      var o = opts || {};
      var gl = this.gl;
      var t0 = performance.now();
      var vs = gl.createShader(gl.VERTEX_SHADER);
      gl.shaderSource(vs, vsSrc);
      gl.compileShader(vs);

      var fs = gl.createShader(gl.FRAGMENT_SHADER);
      gl.shaderSource(fs, fsSrc);
      gl.compileShader(fs);

      var prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      var submitMs = round3(performance.now() - t0);

      var entry = {
        id: id,
        vsSrc: vsSrc,
        fsSrc: fsSrc,
        uniformNames: Array.isArray(uniformNames) ? uniformNames.slice() : [],
        vs: vs,
        fs: fs,
        prog: prog,
        submittedAtMs: t0,
        submitBlockingMs: submitMs,
        isPrewarm: Boolean(o.isPrewarm),
        onReady: typeof o.onReady === 'function' ? o.onReady : null,
      };

      this._pending.set(id, entry);
      this._deferredSpecs.delete(id);
      this._asyncSubmittedCount++;
      if (this.supported) {
        this._parallelCompileUsed = true;
      }

      return {
        state: 'pending',
        id: id,
        submitBlockingMs: submitMs,
        program: null,
      };
    }

    _finalizeEntry(entry, finalizedByIdle) {
      var gl = this.gl;
      var tFin0 = performance.now();
      var prog = entry.prog;
      var vs = entry.vs;
      var fs = entry.fs;

      var linkOk = false;
      var errMsg = null;
      try {
        linkOk = Boolean(gl.getProgramParameter(prog, gl.LINK_STATUS));
        if (!linkOk) {
          var pLog = gl.getProgramInfoLog(prog) || '';
          var vsOk = vs ? Boolean(gl.getShaderParameter(vs, gl.COMPILE_STATUS)) : true;
          var fsOk = fs ? Boolean(gl.getShaderParameter(fs, gl.COMPILE_STATUS)) : true;
          var vLog = (!vsOk && vs) ? (' [vert: ' + (gl.getShaderInfoLog(vs) || '') + ']') : '';
          var fLog = (!fsOk && fs) ? (' [frag: ' + (gl.getShaderInfoLog(fs) || '') + ']') : '';
          errMsg = 'Program link failed (' + entry.id + '): ' + pLog + vLog + fLog;
        }
      } finally {
        if (vs) {
          try { gl.deleteShader(vs); } catch (_) {}
          entry.vs = null;
        }
        if (fs) {
          try { gl.deleteShader(fs); } catch (_) {}
          entry.fs = null;
        }
        this._pending.delete(entry.id);
      }

      if (!linkOk) {
        try { gl.deleteProgram(prog); } catch (_) {}
        entry.prog = null;
        throw new Error(errMsg || ('Program link failed (' + entry.id + ')'));
      }

      var locs = {};
      for (var i = 0; i < entry.uniformNames.length; i++) {
        var name = entry.uniformNames[i];
        locs[name] = gl.getUniformLocation(prog, name);
      }

      var tFin1 = performance.now();
      var finalizeBlockingMs = round3(tFin1 - tFin0);
      var wallSinceSubmitMs = round3(tFin1 - entry.submittedAtMs);
      var mainThreadBlockingMs = round3(entry.submitBlockingMs + finalizeBlockingMs);

      var progObj = {
        prog: prog,
        locs: locs,
        label: entry.id,
        asyncCompiled: Boolean(this.supported && finalizedByIdle),
        finalizedByIdle: Boolean(finalizedByIdle),
        submitBlockingMs: entry.submitBlockingMs,
        finalizeBlockingMs: finalizeBlockingMs,
        compileAndLinkMs: mainThreadBlockingMs,
        wallSinceSubmitMs: wallSinceSubmitMs,
        vertChars: entry.vsSrc ? entry.vsSrc.length : 0,
        fragChars: entry.fsSrc ? entry.fsSrc.length : 0,
        atMs: round2(tFin1),
      };

      entry.prog = null;
      this._ready.set(entry.id, progObj);
      if (finalizedByIdle) this._idleFinalizedCount++;
      else this._syncFinalizedCount++;

      this._timings.push({
        label: entry.id,
        compileAndLinkMs: mainThreadBlockingMs,
        submitBlockingMs: entry.submitBlockingMs,
        finalizeBlockingMs: finalizeBlockingMs,
        wallSinceSubmitMs: wallSinceSubmitMs,
        asyncCompiled: progObj.asyncCompiled,
        finalizedByIdle: progObj.finalizedByIdle,
        vertChars: progObj.vertChars,
        fragChars: progObj.fragChars,
        atMs: progObj.atMs,
      });

      if (this._onProgramFinalized) {
        this._onProgramFinalized(progObj, entry);
      }
      if (entry.onReady) {
        try { entry.onReady(progObj); } catch (_) {}
      }

      this._checkPrewarmCompletion();
      return progObj;
    }

    _checkPrewarmCompletion() {
      if (!this._prewarmScheduled || this._prewarmTargetIds.length === 0) return;
      if (this._prewarmQueue.length > 0) return;
      for (var i = 0; i < this._prewarmTargetIds.length; i++) {
        if (!this._ready.has(this._prewarmTargetIds[i])) return;
      }
      this._prewarmCompletedInIdle = Boolean(this.supported && this._idleFinalizedCount > 0);
    }

    /**
     * Phase 2: Non-blocking poll of all pending programs via COMPLETION_STATUS_KHR.
     * Never blocks main thread when KHR_parallel_shader_compile is active.
     */
    pollPending() {
      if (this.disposed || !this.gl || this._pending.size === 0) {
        return { completedIds: [], remainingPendingCount: this._pending.size };
      }

      var completedIds = [];
      var entries = Array.from(this._pending.values());
      for (var i = 0; i < entries.length; i++) {
        var entry = entries[i];
        if (!this._pending.has(entry.id)) continue;

        var done = false;
        if (this.supported && this.ext) {
          try {
            done = Boolean(this.gl.getProgramParameter(entry.prog, this.ext.COMPLETION_STATUS_KHR));
          } catch (_) {
            done = true;
          }
        } else {
          // Without KHR_parallel_shader_compile we only finalize via explicit finalizeSync()
          done = false;
        }

        if (done) {
          this._finalizeEntry(entry, true);
          completedIds.push(entry.id);
        }
      }

      return {
        completedIds: completedIds,
        remainingPendingCount: this._pending.size,
      };
    }

    /**
     * Synchronously obtain a program:
     *   - Returns immediately if already finalized in `_ready`.
     *   - Finalizes an already-submitted `_pending` program without recompiling.
     *   - Otherwise compiles + links synchronously from `fallbackSpec` or a registered deferred spec.
     */
    finalizeSync(id, fallbackSpec) {
      if (this.disposed || !this.gl) {
        throw new Error('H5eParallelCompile.finalizeSync: compiler disposed or no WebGL2 context');
      }
      if (this._ready.has(id)) {
        return this._ready.get(id);
      }
      if (this._pending.has(id)) {
        return this._finalizeEntry(this._pending.get(id), false);
      }

      var spec = fallbackSpec || this._deferredSpecs.get(id) || null;
      if (!spec || !spec.vsSrc || !spec.fsSrc) {
        throw new Error('H5eParallelCompile.finalizeSync: missing shader sources for "' + id + '"');
      }

      this.beginAsyncProgram(id, spec.vsSrc, spec.fsSrc, spec.uniformNames || [], {
        isPrewarm: false,
        onReady: spec.onReady,
      });
      var entry = this._pending.get(id);
      return this._finalizeEntry(entry, false);
    }

    registerDeferredSpec(id, spec) {
      if (this.disposed || !spec) return;
      if (this._ready.has(id) || this._pending.has(id)) return;
      this._deferredSpecs.set(id, {
        id: id,
        vsSrc: spec.vsSrc,
        fsSrc: spec.fsSrc,
        uniformNames: Array.isArray(spec.uniformNames) ? spec.uniformNames.slice() : [],
        onReady: typeof spec.onReady === 'function' ? spec.onReady : null,
      });
    }

    getProgram(id) {
      return this._ready.get(id) || null;
    }

    hasProgram(id) {
      return this._ready.has(id);
    }

    getPendingHandleCount() {
      return this._pending.size;
    }

    getOwnedProgramCount() {
      var pendingProgs = this._pending.size;
      var readyProgs = this._parentOwnsFinalized ? 0 : this._ready.size;
      return pendingProgs + readyProgs;
    }

    /**
     * Schedule secondary shaders for background idle prewarm ONLY when
     * `KHR_parallel_shader_compile` is supported.
     *
     * On software backends without the extension (e.g. SwiftShader), records specs
     * for lazy on-demand compilation (`sync_on_demand_lazy`) so cold boot pays 0 ms!
     */
    scheduleIdlePrewarm(specs) {
      if (this.disposed || !Array.isArray(specs) || specs.length === 0) {
        return {
          scheduled: false,
          parallelCompileSupported: this.supported,
          fallbackMode: this.supported ? 'khr_parallel_idle_prewarm' : 'sync_on_demand_lazy',
        };
      }

      for (var i = 0; i < specs.length; i++) {
        var sp = specs[i];
        if (!sp || !sp.id || !sp.vsSrc || !sp.fsSrc) continue;
        if (this._ready.has(sp.id) || this._pending.has(sp.id)) continue;
        this.registerDeferredSpec(sp.id, sp);
        if (this._prewarmTargetIds.indexOf(sp.id) === -1) {
          this._prewarmTargetIds.push(sp.id);
        }
        if (this.supported) {
          this._prewarmQueue.push(sp);
        }
      }

      if (!this.supported) {
        return {
          scheduled: false,
          parallelCompileSupported: false,
          deferredIds: this._prewarmTargetIds.slice(),
          fallbackMode: 'sync_on_demand_lazy',
        };
      }

      this._prewarmScheduled = true;
      this._kickIdleSubmit();
      return {
        scheduled: true,
        parallelCompileSupported: true,
        queuedIds: this._prewarmQueue.map(function (s) { return s.id; }),
        fallbackMode: 'khr_parallel_idle_prewarm',
      };
    }

    _kickIdleSubmit() {
      if (this.disposed || this._idleHandle || this._prewarmQueue.length === 0) return;
      var self = this;
      var runBatch = function () {
        self._idleHandle = 0;
        self._idleKind = null;
        if (self.disposed) return;
        // Submit 1 shader per idle slice to keep main-thread work tiny
        var next = self._prewarmQueue.shift();
        if (next && !self._ready.has(next.id) && !self._pending.has(next.id)) {
          try {
            self.beginAsyncProgram(next.id, next.vsSrc, next.fsSrc, next.uniformNames, {
              isPrewarm: true,
              onReady: next.onReady,
            });
          } catch (_) {}
        }
        self._kickPollLoop();
        if (self._prewarmQueue.length > 0 && !self.disposed) {
          self._kickIdleSubmit();
        }
      };

      if (typeof root.requestIdleCallback === 'function') {
        this._idleKind = 'ric';
        this._idleHandle = root.requestIdleCallback(runBatch, { timeout: 120 });
      } else {
        this._idleKind = 'timeout';
        this._idleHandle = setTimeout(runBatch, 32);
      }
    }

    _kickPollLoop() {
      if (this.disposed || this._pollHandle || this._pending.size === 0 || !this.supported) return;
      var self = this;
      var step = function () {
        self._pollHandle = 0;
        self._pollKind = null;
        if (self.disposed) return;
        try {
          self.pollPending();
        } catch (_) {}
        if (self._pending.size > 0 && !self.disposed) {
          self._kickPollLoop();
        }
      };

      if (typeof root.requestAnimationFrame === 'function') {
        this._pollKind = 'raf';
        this._pollHandle = root.requestAnimationFrame(step);
      } else {
        this._pollKind = 'timeout';
        this._pollHandle = setTimeout(step, 16);
      }
    }

    getDiagnostics() {
      return {
        extensionName: 'KHR_parallel_shader_compile',
        supported: this.supported,
        parallelCompileSupported: this.supported,
        parallelCompileUsed: Boolean(this._parallelCompileUsed),
        completionStatusEnum: this.completionStatusEnum,
        completionStatusHex: this.completionStatusHex,
        fallbackMode: this.supported ? 'khr_parallel_idle_prewarm' : 'sync_on_demand_lazy',
        prewarmScheduled: Boolean(this._prewarmScheduled),
        prewarmCompletedInIdle: Boolean(this._prewarmCompletedInIdle),
        asyncSubmittedCount: this._asyncSubmittedCount,
        idleFinalizedCount: this._idleFinalizedCount,
        syncFinalizedCount: this._syncFinalizedCount,
        pendingCount: this._pending.size,
        readyCount: this._ready.size,
        deferredCount: this._deferredSpecs.size,
        pendingIds: Array.from(this._pending.keys()),
        readyIds: Array.from(this._ready.keys()),
        deferredIds: Array.from(this._deferredSpecs.keys()),
        timings: this._timings.map(function (t) { return Object.assign({}, t); }),
      };
    }

    dispose() {
      if (this.disposed) return { deletedPendingPrograms: 0, deletedReadyPrograms: 0 };
      this.disposed = true;
      this._clearTimers();

      var deletedPending = 0;
      for (var entry of this._pending.values()) {
        this._deletePendingEntryHandles(entry);
        deletedPending++;
      }
      this._pending.clear();

      var deletedReady = 0;
      if (!this._parentOwnsFinalized && this.gl) {
        for (var readyObj of this._ready.values()) {
          if (readyObj && readyObj.prog) {
            try { this.gl.deleteProgram(readyObj.prog); } catch (_) {}
            deletedReady++;
          }
        }
      }
      this._ready.clear();
      this._deferredSpecs.clear();
      this._prewarmQueue.length = 0;
      this.gl = null;
      this.ext = null;

      return {
        deletedPendingPrograms: deletedPending,
        deletedReadyPrograms: deletedReady,
      };
    }
  }

  return H5eParallelCompile;
});
