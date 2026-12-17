/**
 * Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Zero-Edit H5e Coast Adapter
 * with Lossless Hot-Swap of H8b Fixed `H6b Shot 2 +8.0 m` Plate & H7 Live Climber Launch.
 *
 * Exposes `window.SpaceH9CoastAdapter`.
 *
 * Key Invariants:
 *   1. Strictly wraps unmodified read-only `window.H5eOrbitLaunchPlayer` (ZERO edits to
 *      exp_elevator_h4b/h4d/h5b/h5c/h5d/h5e and ZERO mutation of frozen `H5D_DEFAULT_H6B_PACKS`).
 *   2. Default mode `h6bFixMode = 'fixed_h8b'` hot-swaps Tier C Shot 2 +8.0 m (`upgraded_26_5m`)
 *      onto the H8b accepted fixed plate:
 *        `/exp_dyson_h8b/exchange/dyson_h8b_v1/media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png`
 *        (`1,744,808 B`, SHA-256 `b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2`).
 *   3. `setH6bShot2FixMode('fixed_h8b' | 'legacy_h6b')` cleanly evicts and `gl.deleteTexture()`s
 *      the cached texture entry for `C:coast_waterline_upward:upgraded_26_5m:720p` (ZERO handle leak),
 *      reloads and verifies SHA-256 of the selected plate, and re-renders.
 *   4. `disposeAndVerify()` tears down all H5e WebGL handles, H7 dynamic textures, parallel shader
 *      compiler queues, rAF loops, and Web Workers (`totalRemainingHandles === 0`, `activeRafCount === 0`,
 *      `activeWorkerCount === 0`, `zeroLeak === true`) without calling `loseContext()` so the shared
 *      `<canvas>` WebGL2 context remains cleanly reusable for Dyson H9.
 */
(function (root) {
  'use strict';

  var SHOT2_DECKUP8M_VARIANT_KEY = 'coast_waterline_upward:upgraded_26_5m:720p';
  var SHOT2_DECKUP8M_CACHE_KEY = 'C:coast_waterline_upward:upgraded_26_5m:720p';

  var H6B_SHOT2_VARIANTS = Object.freeze({
    fixed_h8b: Object.freeze({
      mode: 'fixed_h8b',
      shot_id: 'coast_waterline_upward',
      deck_state: 'upgraded_26_5m',
      resolution: '720p',
      label_zh: '临水仰看镜 (Shot 2 · 升位 +8.0 m · H8b 修复定稿)',
      label_en: 'Shot 2 · Waterline Upward (Deck +8.0 m -> 26.5 m · H8b Fixed Tier C 720p)',
      camera_id: 'Cam_H6_Shot2_LocalUpward',
      url: '/exp_dyson_h8b/exchange/dyson_h8b_v1/media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png',
      bytes: 1744808,
      sha256: 'b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2',
      width: 1280,
      height: 720,
      shotIndex: 1,
    }),
    legacy_h6b: Object.freeze({
      mode: 'legacy_h6b',
      shot_id: 'coast_waterline_upward',
      deck_state: 'upgraded_26_5m',
      resolution: '720p',
      label_zh: '临水仰看镜 (Shot 2 · 升位 +8.0 m · H6b 旧瑕疵件)',
      label_en: 'Shot 2 · Waterline Upward (Deck +8.0 m -> 26.5 m · Legacy H6b Tier C 720p)',
      camera_id: 'Cam_H6_Shot2_LocalUpward',
      url: '/exp_elevator_h6b/exchange/elevator_h6b_v1/media/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png',
      bytes: 1726787,
      sha256: 'ce204e605ea238d16174179d974b1549515129ea1357e4c7511b261a9e84ff64',
      width: 1280,
      height: 720,
      shotIndex: 1,
    }),
  });

  var PRESET_DEFS = Object.freeze({
    shot2_deckUp8m_fixed: Object.freeze({
      id: 'shot2_deckUp8m_fixed',
      labelZh: 'Shot 2 · +8.0m 升位 (H8b 修复定稿)',
      coastShot: 'coast_waterline_upward',
      deckState: 'upgraded_26_5m',
      fixMode: 'fixed_h8b',
      launchEnabled: false,
    }),
    shot2_deckUp8m_legacy: Object.freeze({
      id: 'shot2_deckUp8m_legacy',
      labelZh: 'Shot 2 · +8.0m 升位 (H6b 旧瑕疵件)',
      coastShot: 'coast_waterline_upward',
      deckState: 'upgraded_26_5m',
      fixMode: 'legacy_h6b',
      launchEnabled: false,
    }),
    shot2_base: Object.freeze({
      id: 'shot2_base',
      labelZh: 'Shot 2 · 基准 18.5m',
      coastShot: 'coast_waterline_upward',
      deckState: 'base_18_5m',
      fixMode: null,
      launchEnabled: false,
    }),
    shot1_base: Object.freeze({
      id: 'shot1_base',
      labelZh: 'Shot 1 · 海岸建立镜 18.5m',
      coastShot: 'coast_establishing',
      deckState: 'base_18_5m',
      fixMode: null,
      launchEnabled: false,
    }),
    shot2_h7_launch: Object.freeze({
      id: 'shot2_h7_launch',
      labelZh: 'Shot 2 · H7 攀爬器实时发射',
      coastShot: 'coast_waterline_upward',
      deckState: 'base_18_5m',
      fixMode: null,
      launchEnabled: true,
      defaultFrame: 12,
    }),
  });

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function normalizeFixMode(raw) {
    var s = String(raw || '').trim().toLowerCase();
    if (s === 'legacy_h6b' || s === 'legacy' || s === 'h6b' || s === 'old' || s === 'defect') {
      return 'legacy_h6b';
    }
    return 'fixed_h8b';
  }

  function normalizePreset(raw) {
    var s = String(raw || '').trim();
    if (PRESET_DEFS[s]) return s;
    var low = s.toLowerCase();
    if (low === 'shot2_deckup8m_legacy' || low === 'legacy') return 'shot2_deckUp8m_legacy';
    if (low === 'shot2_base' || low === 'base2') return 'shot2_base';
    if (low === 'shot1_base' || low === 'shot1' || low === 'base1') return 'shot1_base';
    if (low === 'shot2_h7_launch' || low === 'h7_launch' || low === 'launch') return 'shot2_h7_launch';
    return 'shot2_deckUp8m_fixed';
  }

  class SpaceH9CoastAdapter {
    constructor(canvas, opts) {
      var o = opts || {};
      this.canvas = canvas;
      this.opts = o;
      this.player = null;
      this.gl = null;
      this.h6bFixMode = normalizeFixMode(o.h6bFixMode || 'fixed_h8b');
      this.activePreset = normalizePreset(
        o.initialPreset || (this.h6bFixMode === 'legacy_h6b' ? 'shot2_deckUp8m_legacy' : 'shot2_deckUp8m_fixed')
      );
      this.initialized = false;
      this.disposed = false;
      this._h6bToggleCount = 0;
      this._evictedTexCount = 0;
      this._readPixelScratch = new Uint8Array(4);
      this._lastTelemetry = null;
      this._onFrameCallbacks = [];
    }

    onFrame(cb) {
      if (typeof cb === 'function') {
        this._onFrameCallbacks.push(cb);
      }
    }

    _notifyFrame(tel) {
      for (var i = 0; i < this._onFrameCallbacks.length; i++) {
        try { this._onFrameCallbacks[i](tel); } catch (_) {}
      }
    }

    /**
     * Patch ONLY this player instance's `h6bCoastPacks.C.variants` (never mutates global frozen packs)
     * and evict any stale GPU texture cached under `C:coast_waterline_upward:upgraded_26_5m:720p`.
     */
    _applyShot2PatchAndEvictCache(mode) {
      var p = this.player;
      if (!p || !p.h6bCoastPacks || !p.h6bCoastPacks.C || !p.h6bCoastPacks.C.variants) {
        return { evicted: false };
      }
      var target = H6B_SHOT2_VARIANTS[mode] || H6B_SHOT2_VARIANTS.fixed_h8b;
      p.h6bCoastPacks.C.variants[SHOT2_DECKUP8M_VARIANT_KEY] = Object.assign({}, target);

      var evicted = false;
      if (p._coastTextures && p._coastTextures.has(SHOT2_DECKUP8M_CACHE_KEY)) {
        var oldObj = p._coastTextures.get(SHOT2_DECKUP8M_CACHE_KEY);
        if (oldObj && typeof oldObj.dispose === 'function') {
          oldObj.dispose();
        } else if (oldObj && oldObj.tex && p.gl) {
          try { p.gl.deleteTexture(oldObj.tex); } catch (_) {}
        }
        p._coastTextures.delete(SHOT2_DECKUP8M_CACHE_KEY);
        evicted = true;
        this._evictedTexCount++;
      }

      if (p._coastDownloadedVariantSet) {
        p._coastDownloadedVariantSet.delete(SHOT2_DECKUP8M_CACHE_KEY);
      }
      if (p._coastHashAudits) {
        delete p._coastHashAudits[SHOT2_DECKUP8M_CACHE_KEY];
      }

      if (typeof p._syncActiveCoastPackView === 'function') {
        p._syncActiveCoastPackView();
      }
      if (
        typeof p._computeCoastVramBytes === 'function' &&
        p.loadingLedger &&
        p.loadingLedger.stages &&
        p.loadingLedger.stages.tier0_coast
      ) {
        p.loadingLedger.stages.tier0_coast.vramBytes = p._computeCoastVramBytes();
      }

      return { evicted: evicted, url: target.url, sha256: target.sha256, bytes: target.bytes };
    }

    async init() {
      if (this.initialized) return this.getTelemetry();
      if (this.disposed) throw new Error('SpaceH9CoastAdapter: cannot init disposed adapter');
      if (typeof root.H5eOrbitLaunchPlayer !== 'function') {
        throw new Error('SpaceH9CoastAdapter: window.H5eOrbitLaunchPlayer is not loaded');
      }

      var o = this.opts || {};
      var player = new root.H5eOrbitLaunchPlayer(this.canvas, {
        h5eSpecUrl: o.h5eSpecUrl || '/exp_elevator_h5e/h5e_coldstart_launch_spec.json',
        h5eShaderBaseUrl: o.h5eShaderBaseUrl || '/exp_elevator_h5e/web/shaders',
        workerUrl: o.workerUrl || '/exp_elevator_h5e/web/js/h5e_glb_worker.js',
        workerEnabled: o.workerEnabled !== false,
        disableParallelCompile: Boolean(o.disableParallelCompile),
        h5dSpecUrl: o.h5dSpecUrl || '/exp_elevator_h5d/h5d_coast_sync_spec.json',
        h5cSpecUrl: o.h5cSpecUrl || '/exp_elevator_h5c/h5c_gpu_coast_spec.json',
        h5cShaderBaseUrl: o.h5cShaderBaseUrl || '/exp_elevator_h5c/web/shaders',
        h5bSpecUrl: o.h5bSpecUrl || '/exp_elevator_h5b/h5b_orbit_player_spec.json',
        h5bShaderBaseUrl: o.h5bShaderBaseUrl || '/exp_elevator_h5b/web/shaders',
        h4dSpecUrl: o.h4dSpecUrl || '/exp_elevator_h4d/elevator_h4d_spec.json',
        shaderBaseUrl: o.h4bShaderBaseUrl || '/exp_elevator_h4b/web/shaders',
        h4dShaderBaseUrl: o.h4dShaderBaseUrl || '/exp_elevator_h4d/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '/exp_elevator_h4b',
        ringStructUrl: o.ringStructUrl || '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
      });
      this.player = player;

      // Cold-boot Stage 1 (downloads ONLY 141 KB planet albedo, 0 coast PNGs, 0 GLBs, 0 H7 ROI)
      await player.init({ initialTier: 'tier1_global' });
      if (this.disposed) return null;
      this.gl = player.gl;

      // Ensure H7 mount prefix matches serve.py mount
      if (player._h7Controller && o.h7MountPrefix) {
        player._h7Controller.h7MountPrefix = String(o.h7MountPrefix).replace(/\/+$/, '');
      }

      // Apply H6b Shot 2 +8.0m fix override BEFORE loading any coast plate!
      this._applyShot2PatchAndEvictCache(this.h6bFixMode);

      this.initialized = true;

      // Navigate cleanly into the requested Coast preset (default: shot2_deckUp8m_fixed)
      await this.setCoastPreset(this.activePreset, {
        frameIdx: o.initialLaunchFrame,
        autoplay: Boolean(o.autoplayLaunch),
      });

      var self = this;
      if (typeof player.onFrame === 'function') {
        player.onFrame(function () {
          if (!self.disposed && self.initialized) {
            self._notifyFrame(self.getTelemetry());
          }
        });
      }

      return this.getTelemetry();
    }

    async setH6bShot2FixMode(mode, opts) {
      if (this.disposed || !this.player) return null;
      var o = opts || {};
      var nextMode = normalizeFixMode(mode);
      var changed = (nextMode !== this.h6bFixMode);
      this.h6bFixMode = nextMode;
      if (changed) this._h6bToggleCount++;

      var patchInfo = this._applyShot2PatchAndEvictCache(nextMode);

      var p = this.player;
      var isViewingShot2Up8m = (
        p.h5bState &&
        p.h5bState.activeTier === 'tier0_coast' &&
        p.h5cState &&
        p.h5cState.coastShot === 'coast_waterline_upward' &&
        p.facilityBuildState &&
        p.facilityBuildState.coastDeckState === 'upgraded_26_5m'
      );

      if (isViewingShot2Up8m || o.forceNavigate) {
        this.activePreset = nextMode === 'legacy_h6b' ? 'shot2_deckUp8m_legacy' : 'shot2_deckUp8m_fixed';
        if (p._h7Controller && (p._h7Controller.dynamicLayerEnabled || p._h7Controller.playing)) {
          await p.setDynamicLayerEnabled(false);
        }
        await p.navigateToTier('tier0_coast', {
          coastShot: 'coast_waterline_upward',
          coastQualityTier: 'C',
          coastDeckState: 'upgraded_26_5m',
          coastHero1080p: false,
          forceReload: true,
        });
        if (!this.disposed) {
          p.renderNow();
        }
      }

      var tel = this.getTelemetry();
      this._notifyFrame(tel);
      return {
        h6bFixMode: this.h6bFixMode,
        evictedPreviousTex: patchInfo.evicted,
        toggleCount: this._h6bToggleCount,
        evictedTexCount: this._evictedTexCount,
        telemetry: tel,
      };
    }

    async setCoastPreset(presetId, opts) {
      if (this.disposed || !this.player) return null;
      var o = opts || {};
      var norm = normalizePreset(presetId);
      var def = PRESET_DEFS[norm] || PRESET_DEFS.shot2_deckUp8m_fixed;
      var p = this.player;

      this.activePreset = def.id;

      // Sync fix mode if preset specifies fixed vs legacy explicitly
      if (def.fixMode && def.fixMode !== this.h6bFixMode) {
        this.h6bFixMode = def.fixMode;
        this._h6bToggleCount++;
        this._applyShot2PatchAndEvictCache(this.h6bFixMode);
      } else if (def.deckState === 'upgraded_26_5m' && def.coastShot === 'coast_waterline_upward') {
        // Ensure active fixMode matches our variant entry before navigating
        var wantEntry = H6B_SHOT2_VARIANTS[this.h6bFixMode];
        var curEntry = p.h6bCoastPacks && p.h6bCoastPacks.C && p.h6bCoastPacks.C.variants[SHOT2_DECKUP8M_VARIANT_KEY];
        if (!curEntry || curEntry.url !== wantEntry.url) {
          this._applyShot2PatchAndEvictCache(this.h6bFixMode);
        }
      }

      // Disable H7 launch cleanly before switching to a static preset (frees <=3 dynamic ROI textures!)
      if (!def.launchEnabled && p._h7Controller) {
        if (p._h7Controller.playing || p._h7Controller.dynamicLayerEnabled || p._h7Controller.getDynamicTexHandleCount() > 0) {
          await p.setDynamicLayerEnabled(false);
        }
      }

      await p.navigateToTier('tier0_coast', {
        coastShot: def.coastShot,
        coastQualityTier: 'C',
        coastDeckState: def.deckState,
        coastHero1080p: false,
        forceReload: Boolean(o.forceReload),
      });
      if (this.disposed) return null;

      if (def.launchEnabled) {
        var fIdx = (typeof o.frameIdx === 'number' && isFinite(o.frameIdx))
          ? Math.max(0, Math.min(95, Math.floor(o.frameIdx)))
          : (def.defaultFrame !== undefined ? def.defaultFrame : 12);
        if (o.autoplay) {
          await p.startCoastalLaunch({ coastShot: def.coastShot, startFrame: fIdx, autoplay: true });
        } else {
          await p.seekCoastalLaunchFrame(fIdx, { coastShot: def.coastShot });
        }
      } else {
        p.renderNow();
      }

      var tel = this.getTelemetry();
      this._notifyFrame(tel);
      return tel;
    }

    async setH7LaunchEnabled(enabled, opts) {
      if (this.disposed || !this.player) return null;
      var o = opts || {};
      var p = this.player;
      var wantOn = Boolean(enabled);

      if (!wantOn) {
        var resOff = await p.setDynamicLayerEnabled(false);
        if (this.activePreset === 'shot2_h7_launch') {
          this.activePreset = 'shot2_base';
        }
        var telOff = this.getTelemetry();
        this._notifyFrame(telOff);
        return { enabled: false, result: resOff, telemetry: telOff };
      }

      // H7 tight-ROI masks bind to base_18_5m; switch deck cleanly if caller requests autoSwitchBase
      if (p.facilityBuildState && p.facilityBuildState.coastDeckState !== 'base_18_5m') {
        if (o.autoSwitchBase !== false) {
          await p.navigateToTier('tier0_coast', {
            coastShot: o.coastShot || p.h5cState.coastShot || 'coast_waterline_upward',
            coastQualityTier: 'C',
            coastDeckState: 'base_18_5m',
            coastHero1080p: false,
          });
        }
      }

      var frameIdx = (typeof o.frameIdx === 'number' && isFinite(o.frameIdx))
        ? Math.max(0, Math.min(95, Math.floor(o.frameIdx)))
        : 12;

      var resOn = o.autoplay
        ? await p.startCoastalLaunch({ coastShot: p.h5cState.coastShot, startFrame: frameIdx, autoplay: true })
        : await p.seekCoastalLaunchFrame(frameIdx, { coastShot: p.h5cState.coastShot });

      if (resOn && !resOn.blocked) {
        this.activePreset = 'shot2_h7_launch';
      }
      var telOn = this.getTelemetry();
      this._notifyFrame(telOn);
      return { enabled: Boolean(resOn && !resOn.blocked), result: resOn, telemetry: telOn };
    }

    async setH7LaunchFrame(frameIdx) {
      if (this.disposed || !this.player) return null;
      var p = this.player;
      var f = Math.max(0, Math.min(95, Math.floor(Number(frameIdx) || 0)));
      if (p.facilityBuildState && p.facilityBuildState.coastDeckState !== 'base_18_5m') {
        await p.navigateToTier('tier0_coast', {
          coastShot: p.h5cState.coastShot || 'coast_waterline_upward',
          coastQualityTier: 'C',
          coastDeckState: 'base_18_5m',
          coastHero1080p: false,
        });
      }
      var res = await p.seekCoastalLaunchFrame(f, { coastShot: p.h5cState.coastShot });
      if (res && !res.blocked) {
        this.activePreset = 'shot2_h7_launch';
      }
      var tel = this.getTelemetry();
      this._notifyFrame(tel);
      return tel;
    }

    async setH7LaunchPlaying(playing) {
      if (this.disposed || !this.player) return null;
      var p = this.player;
      if (playing) {
        if (p.facilityBuildState && p.facilityBuildState.coastDeckState !== 'base_18_5m') {
          await p.navigateToTier('tier0_coast', {
            coastShot: p.h5cState.coastShot || 'coast_waterline_upward',
            coastQualityTier: 'C',
            coastDeckState: 'base_18_5m',
            coastHero1080p: false,
          });
        }
        await p.startCoastalLaunch({ coastShot: p.h5cState.coastShot, autoplay: true });
        this.activePreset = 'shot2_h7_launch';
      } else {
        p.stopCoastalLaunch({ reset: false, disableLayer: false, releaseGpu: false });
      }
      var tel = this.getTelemetry();
      this._notifyFrame(tel);
      return tel;
    }

    resize(w, h) {
      if (this.disposed || !this.player) return;
      var nw = Math.max(16, Math.round(Number(w) || 1280));
      var nh = Math.max(16, Math.round(Number(h) || 720));
      if (this.canvas.width !== nw || this.canvas.height !== nh) {
        this.canvas.width = nw;
        this.canvas.height = nh;
      }
      if (typeof this.player.resize === 'function') {
        this.player.resize(nw, nh);
      } else if (this.initialized) {
        this.renderNow();
      }
    }

    renderNow() {
      if (this.disposed || !this.player || !this.initialized) return this._lastTelemetry;
      this.player.renderNow();
      var tel = this.getTelemetry();
      this._lastTelemetry = tel;
      return tel;
    }

    getGpuHandleStats() {
      if (!this.player) {
        return {
          vaos: 0,
          buffers: 0,
          textures: 0,
          programs: 0,
          totalHandles: 0,
          estimatedVramBytes: 0,
          estimatedVramKiB: 0,
          activeRafCount: 0,
          activeWorkerCount: 0,
        };
      }
      var raw = this.player.getGpuHandleStats();
      var vramBytes = raw.totalGpuBytes || raw.sharedTextureVramBytes || 0;
      return Object.assign({}, raw, {
        estimatedVramBytes: vramBytes,
        estimatedVramKiB: round2(vramBytes / 1024.0),
        activeRafCount: (this.player._h7RafId ? 1 : 0) + (this.player._rafId ? 1 : 0),
        activeWorkerCount: raw.activeWorkerCount || 0,
      });
    }

    getTelemetry() {
      if (!this.player) return this._lastTelemetry;
      var p = this.player;
      var raw = p.getH5eTelemetry ? p.getH5eTelemetry() : null;
      var resolved = typeof p._resolveCoastVariant === 'function' ? p._resolveCoastVariant() : null;
      var variantKey = (resolved && resolved.variantKey) || p._activeCoastVariantKey || '';
      var meta = (resolved && resolved.meta) || null;
      var audit = (p._coastHashAudits && (p._coastHashAudits[variantKey] || p._coastHashAudits[p.h5cState && p.h5cState.coastShot])) || null;
      var h7 = (raw && raw.h7Launch) || (p.getH7LaunchTelemetry ? p.getH7LaunchTelemetry() : null) || {};
      var gpuHandles = this.getGpuHandleStats();
      var draws = (raw && typeof raw.drawCalls === 'number') ? raw.drawCalls : 1;
      var activeTexUnits = (raw && typeof raw.coastActiveTextureUnits === 'number')
        ? raw.coastActiveTextureUnits
        : (h7.activeTextureUnitsUsed || (h7.dynamicLayerEnabled ? 4 : 1));
      var facility = p.getFacilityBuildState ? p.getFacilityBuildState() : {
        coastDeckState: 'upgraded_26_5m',
        orbitCladdingState: 'default_ceramic',
      };

      var tel = {
        sceneId: 'coast',
        activePreset: this.activePreset,
        h6bFixMode: this.h6bFixMode,
        h6bToggleCount: this._h6bToggleCount,
        evictedTexCount: this._evictedTexCount,
        activeTier: (p.h5bState && p.h5bState.activeTier) || 'tier0_coast',
        coastShot: (p.h5cState && p.h5cState.coastShot) || 'coast_waterline_upward',
        coastQualityTier: (p.h5dState && p.h5dState.coastQualityTier) || 'C',
        coastDeckState: facility.coastDeckState,
        coastStatus: p._coastStatus || (raw && raw.coastStatus) || 'ready',
        activeCoastVariantKey: variantKey,
        activePlateUrl: (meta && meta.url) || (audit && audit.url) || '',
        activePlateBytes: (audit && audit.bytes) || (meta && meta.bytes) || 0,
        activePlateExpectedSha256: (meta && meta.sha256) || (audit && audit.expected) || '',
        activePlateActualSha256: (audit && audit.actual) || '',
        activePlateHashVerified: Boolean(audit && audit.match),
        drawCalls: draws,
        drawCallBudgetMax: 8,
        withinDrawBudget: draws <= 8,
        maxTextureUnitsUsed: activeTexUnits,
        textureUnitBudgetMax: 16,
        withinTextureBudget: activeTexUnits <= 16,
        trianglesRendered: draws,
        activeLod: h7.dynamicLayerEnabled ? 'H5E_COAST_H7_LAUNCH' : 'H5E_COAST_PLATE',
        h7Launch: h7,
        facilityBuildState: facility,
        gpuHandles: gpuHandles,
        vramBytes: gpuHandles.estimatedVramBytes,
        activeWorkerCount: gpuHandles.activeWorkerCount,
        canvasWidth: this.canvas.width,
        canvasHeight: this.canvas.height,
        rawH5eTelemetry: raw,
      };

      this._lastTelemetry = tel;
      return tel;
    }

    /**
     * Strict 1x1 gl.readPixels synchronous GPU-finished timing matching H5b/H5c/H8 Method B.
     */
    benchmarkSync(opts) {
      if (this.disposed || !this.player || !this.initialized) return null;
      var gl = this.player.gl;
      var o = opts || {};
      var warmup = (typeof o.warmup === 'number' && o.warmup >= 0) ? Math.floor(o.warmup) : 2;
      var rounds = (typeof o.rounds === 'number' && o.rounds >= 1) ? Math.floor(o.rounds) : 2;
      var sampleFrames = (typeof o.sampleFrames === 'number' && o.sampleFrames >= 1) ? Math.floor(o.sampleFrames) : 5;

      var allSamples = [];
      var lastTel = null;

      for (var w = 0; w < warmup; w++) {
        lastTel = this.renderNow();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this._readPixelScratch);
      }

      for (var r = 0; r < rounds; r++) {
        for (var f = 0; f < sampleFrames; f++) {
          var t0 = performance.now();
          lastTel = this.renderNow();
          gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this._readPixelScratch);
          var dt = performance.now() - t0;
          allSamples.push(round3(dt));
        }
      }

      var sorted = allSamples.slice().sort(function (a, b) { return a - b; });
      var sum = 0;
      for (var i = 0; i < allSamples.length; i++) sum += allSamples[i];
      var mid = Math.floor((sorted.length - 1) * 0.5);
      var p95Idx = Math.min(sorted.length - 1, Math.ceil((sorted.length - 1) * 0.95));
      var p50 = sorted.length ? sorted[mid] : 0;
      var p95 = sorted.length ? sorted[p95Idx] : 0;

      return {
        method: 'readpixels_sync_h5b_matched',
        warmupFrames: warmup,
        rounds: rounds,
        sampleFramesPerRound: sampleFrames,
        totalSamples: allSamples.length,
        p50Ms: round3(p50),
        p95Ms: round3(p95),
        meanMs: sorted.length ? round3(sum / sorted.length) : 0,
        minMs: sorted.length ? sorted[0] : 0,
        maxMs: sorted.length ? sorted[sorted.length - 1] : 0,
        estFpsP50: round2(1000.0 / Math.max(0.01, p50)),
        samplesMs: allSamples,
        drawCalls: lastTel ? lastTel.drawCalls : 1,
        maxTextureUnitsUsed: lastTel ? lastTel.maxTextureUnitsUsed : 1,
        trianglesRendered: lastTel ? lastTel.trianglesRendered : 1,
        activeLod: lastTel ? lastTel.activeLod : 'H5E_COAST_PLATE',
      };
    }

    disposeAndVerify() {
      if (this.disposed) {
        return {
          alreadyDisposed: true,
          sceneId: 'coast',
          totalRemainingHandles: 0,
          activeRafCount: 0,
          activeWorkerCount: 0,
          zeroLeak: true,
        };
      }

      var res = null;
      if (this.player) {
        try {
          res = this.player.disposeAndVerify();
        } catch (err) {
          res = {
            error: String(err && err.message ? err.message : err),
            totalRemainingHandles: -1,
            activeRafCount: 0,
            activeWorkerCount: 0,
            zeroLeak: false,
          };
        }
      }

      this.disposed = true;
      this.initialized = false;
      this.player = null;
      this.gl = null;
      this._onFrameCallbacks.length = 0;

      if (!res) {
        return {
          alreadyDisposed: false,
          sceneId: 'coast',
          totalRemainingHandles: 0,
          activeRafCount: 0,
          activeWorkerCount: 0,
          zeroLeak: true,
        };
      }

      return Object.assign({ sceneId: 'coast' }, res, {
        zeroLeak: Boolean(
          res.totalRemainingHandles === 0 &&
          (res.activeRafCount || 0) === 0 &&
          (res.activeWorkerCount || 0) === 0
        ),
      });
    }
  }

  SpaceH9CoastAdapter.H6B_SHOT2_VARIANTS = H6B_SHOT2_VARIANTS;
  SpaceH9CoastAdapter.PRESET_DEFS = PRESET_DEFS;
  SpaceH9CoastAdapter.SHOT2_DECKUP8M_VARIANT_KEY = SHOT2_DECKUP8M_VARIANT_KEY;
  SpaceH9CoastAdapter.SHOT2_DECKUP8M_CACHE_KEY = SHOT2_DECKUP8M_CACHE_KEY;

  root.SpaceH9CoastAdapter = SpaceH9CoastAdapter;
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this));
