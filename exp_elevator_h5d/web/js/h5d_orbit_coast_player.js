/**
 * Starfire Experiment H5d (04-H5d-CoastSwapAndStateSync) — 4-Tier Coast Swap, Cross-Tier State Sync
 * & Non-Invasive Stage-2 Profiler Player.
 *
 * Strictly subclasses unmodified `window.H5cOrbitCoastPlayer` (which subclasses unmodified
 * `window.H5bOrbitPlayer` -> `window.ElevatorH4dRenderer` -> `window.ElevatorH4bRenderer`)
 * without modifying any H4b/H4d/H5b/H5c files.
 *
 * Exposes `window.H5dOrbitCoastPlayer`, `window.H5D_BASELINE_STATE`, and `window.H5D_DEFAULT_H6B_PACKS`.
 *
 * Core Engineering Invariants:
 *   1. Zero-Copy H6b Hot-Swap Default (`Tier C 720p` default, 1-click `Tier B 720p`, lazy `1080p` hero on Shot 1):
 *      - Cold Tier 1 Global boot downloads ONLY `planet_albedo_land.webp` (141,356 B), 0 GLBs,
 *        0 H6b PNGs, 0 H4c ring tex, 1 draw.
 *      - State-aware variant cache keyed by `${coastQualityTier}:${coastShot}:${effectiveDeckState}:${effectiveRes}`.
 *      - `1080p` hero applies ONLY to `coast_establishing` at `base_18_5m`; when unchecked, `1080p`
 *        download bytes remain strictly `0 B`.
 *      - Unchecking `1080p` (or calling `release1080pTextures()`) immediately calls `gl.deleteTexture(...)`
 *        on every loaded `*:1080p` Coast texture, drops VRAM & handle counts, and increments `released1080pTexCount`.
 *      - Visiting Tier 0 Coast and toggling C<->B, Shot 1<->2, base<->upgraded, or 720p<->1080p while on
 *        Tier 0/1 strictly preserves `orbitalGlbDownloadBytes === 0`, `livePrototypes === 0`, `ringStructLoaded === false`.
 *      - Faithful sRGB pass-through via unmodified `/exp_elevator_h5c/web/shaders/coast_plate_h5c.frag.glsl`
 *        (`MAE = 0.000`, `max_rgb_diff = 0` at 1280x720).
 *   2. Unified Cross-4-Tier `facilityBuildState`:
 *      - `{ coastDeckState: 'base_18_5m' | 'upgraded_26_5m', orbitCladdingState: 'default_ceramic' | 'seg5_ochre_upgrade' }`.
 *      - Changing `orbitCladdingState` on Tier 0/1 stores the state & updates HUD without downloading
 *        `cladding_ochre_service_v1.glb` (`orbitalGlbDownloadBytes === 0`); entering Tier 2/3 applies it on demand!
 *      - Atomic hold-previous-frame + monotonic `navigationToken` guard + `CE-H5D-1` (`ceStaleLoadHijack`)
 *        across Coast variant/deck/tier switches under slow-net (`?delay_ms=900`).
 *      - Never resets `trip_h4b_seg0_to_seg1_local56m` or duplicates `climber_body` (`=== 1`).
 *   3. Non-Invasive `KHR_parallel_shader_compile` Detection & Cold Stage-2 4-Phase Profiler:
 *      - Detects `KHR_parallel_shader_compile` (`COMPLETION_STATUS_KHR`) on init.
 *      - Wraps first cold `_ensureTier2Resources` entry to separate `networkFetchMs`, `glbParseMs`,
 *        `shaderCompileMs`, `textureUploadMs`, and `otherSetupMs`, restoring ALL hooks unconditionally in `finally`.
 *   4. Guaranteed Zero-Leak Disposal (`totalRemainingHandles === 0`, `activeRafCount === 0`, `zeroLeak === true`).
 */
(function (global) {
  'use strict';

  if (!global.H5cOrbitCoastPlayer) {
    throw new Error('H5dOrbitCoastPlayer: window.H5cOrbitCoastPlayer must be loaded first');
  }
  if (!global.H5bOrbitMath) {
    throw new Error('H5dOrbitCoastPlayer: window.H5bOrbitMath must be loaded first');
  }

  const OM = global.H5bOrbitMath;

  const H6B_FRAMES_BASE = '/exp_elevator_h6b/exchange/elevator_h6b_v1/media/frames';
  const DEFAULT_RTX3050_ARCHIVE_URL =
    '/exp_gpu_bench_hw/h5c_gpu_bench_hardware_gpu_2026-12-16T04-20-50-660Z.json';
  const MISSING_H6B_COAST_TEST_URL =
    '/exp_elevator_h6b/exchange/elevator_h6b_v1/media/frames/__missing_h6b_coast_plate_test__.png';

  const DEFAULT_H6B_PACKS = Object.freeze({
    C: {
      tier: 'C',
      pack_id: 'h6b_coast_tierC_controlledF2_v1',
      grade: 'style_e_controlled_f2_final',
      grade_label: 'H6b C 档（Style E 受控局部 F2 · 默认）',
      grade_label_en: 'H6b Tier C (Style E Controlled Local F2 · Default)',
      swappable_contract: true,
      variants: {
        'coast_establishing:base_18_5m:720p': {
          shot_id: 'coast_establishing',
          deck_state: 'base_18_5m',
          resolution: '720p',
          label_zh: '海岸建立镜 (Shot 1 · 基准 18.5 m)',
          label_en: 'Shot 1 · Coast Establishing (Base 18.5 m · Tier C 720p)',
          camera_id: 'Cam_H6_Shot1_CoastEstablish',
          url: `${H6B_FRAMES_BASE}/h6b_shot1_tierC_controlledF2_720p.png`,
          bytes: 1727244,
          sha256: '4c20b2569432ff07df176607f8da29de2f13d29e6a8bc0d618921a8137eed7ac',
          width: 1280,
          height: 720,
          shotIndex: 0,
        },
        'coast_establishing:base_18_5m:1080p': {
          shot_id: 'coast_establishing',
          deck_state: 'base_18_5m',
          resolution: '1080p',
          label_zh: '海岸建立镜 (Shot 1 · 1080p 英雄清版)',
          label_en: 'Shot 1 · Coast Establishing (Base 18.5 m · Tier C 1080p Hero)',
          camera_id: 'Cam_H6_Shot1_CoastEstablish',
          url: `${H6B_FRAMES_BASE}/h6b_shot1_tierC_controlledF2_1080p.png`,
          bytes: 3351055,
          sha256: 'daa131201808e0f03a18134e80ecb5b7ecd872128a71a632ab46310eaa069abd',
          width: 1920,
          height: 1080,
          shotIndex: 0,
        },
        'coast_establishing:upgraded_26_5m:720p': {
          shot_id: 'coast_establishing',
          deck_state: 'upgraded_26_5m',
          resolution: '720p',
          label_zh: '海岸建立镜 (Shot 1 · 升位 +8.0 m -> 26.5 m)',
          label_en: 'Shot 1 · Coast Establishing (Deck +8.0 m -> 26.5 m · Tier C 720p)',
          camera_id: 'Cam_H6_Shot1_CoastEstablish',
          url: `${H6B_FRAMES_BASE}/h6b_shot1_tierC_localEdit_deckUp8m_720p.png`,
          bytes: 1722048,
          sha256: 'a5139874388370520e8183b2d05f2ca3dc8f67403ff1c8349f09b9027d9e8e4d',
          width: 1280,
          height: 720,
          shotIndex: 0,
        },
        'coast_waterline_upward:base_18_5m:720p': {
          shot_id: 'coast_waterline_upward',
          deck_state: 'base_18_5m',
          resolution: '720p',
          label_zh: '临水仰看镜 (Shot 2 · 基准 18.5 m)',
          label_en: 'Shot 2 · Waterline Upward (Base 18.5 m · Tier C 720p)',
          camera_id: 'Cam_H6_Shot2_LocalUpward',
          url: `${H6B_FRAMES_BASE}/h6b_shot2_tierC_controlledF2_720p.png`,
          bytes: 1742293,
          sha256: '561bb9b611ef0e5d42ae8f856c0cce44585892fea3cb06749f2b3a76bc75a505',
          width: 1280,
          height: 720,
          shotIndex: 1,
        },
        'coast_waterline_upward:upgraded_26_5m:720p': {
          shot_id: 'coast_waterline_upward',
          deck_state: 'upgraded_26_5m',
          resolution: '720p',
          label_zh: '临水仰看镜 (Shot 2 · 升位 +8.0 m -> 26.5 m)',
          label_en: 'Shot 2 · Waterline Upward (Deck +8.0 m -> 26.5 m · Tier C 720p)',
          camera_id: 'Cam_H6_Shot2_LocalUpward',
          url: `${H6B_FRAMES_BASE}/h6b_shot2_tierC_localEdit_deckUp8m_720p.png`,
          bytes: 1726787,
          sha256: 'ce204e605ea238d16174179d974b1549515129ea1357e4c7511b261a9e84ff64',
          width: 1280,
          height: 720,
          shotIndex: 1,
        },
      },
    },
    B: {
      tier: 'B',
      pack_id: 'h6b_coast_tierB_pure3d_f1_v1',
      grade: 'style_e_pure_3d_f1_deterministic',
      grade_label: 'H6b B 档（纯 3D + Style E F1 对照）',
      grade_label_en: 'H6b Tier B (Pure 3D + Style E F1 Deterministic Comparison)',
      swappable_contract: true,
      variants: {
        'coast_establishing:base_18_5m:720p': {
          shot_id: 'coast_establishing',
          deck_state: 'base_18_5m',
          resolution: '720p',
          label_zh: '海岸建立镜 (Shot 1 · 基准 18.5 m · B 档)',
          label_en: 'Shot 1 · Coast Establishing (Base 18.5 m · Tier B 720p)',
          camera_id: 'Cam_H6_Shot1_CoastEstablish',
          url: `${H6B_FRAMES_BASE}/h6b_shot1_tierB_unmarked_720p.png`,
          bytes: 1703869,
          sha256: '9c2c74de4e5d38ea24fe918aa7a3af2354d3d368d3ee2756385d86155bd00ec6',
          width: 1280,
          height: 720,
          shotIndex: 0,
        },
        'coast_establishing:base_18_5m:1080p': {
          shot_id: 'coast_establishing',
          deck_state: 'base_18_5m',
          resolution: '1080p',
          label_zh: '海岸建立镜 (Shot 1 · 1080p 英雄清版 · B 档)',
          label_en: 'Shot 1 · Coast Establishing (Base 18.5 m · Tier B 1080p Hero)',
          camera_id: 'Cam_H6_Shot1_CoastEstablish',
          url: `${H6B_FRAMES_BASE}/h6b_shot1_tierB_unmarked_1080p.png`,
          bytes: 3345838,
          sha256: '2c0d8c0a7d90137054fe1eb426d3269f4dfef765b757e4824599015bdc9a263f',
          width: 1920,
          height: 1080,
          shotIndex: 0,
        },
        'coast_establishing:upgraded_26_5m:720p': {
          shot_id: 'coast_establishing',
          deck_state: 'upgraded_26_5m',
          resolution: '720p',
          label_zh: '海岸建立镜 (Shot 1 · 升位 +8.0 m -> 26.5 m · B 档)',
          label_en: 'Shot 1 · Coast Establishing (Deck +8.0 m -> 26.5 m · Tier B 720p)',
          camera_id: 'Cam_H6_Shot1_CoastEstablish',
          url: `${H6B_FRAMES_BASE}/h6b_shot1_tierB_localEdit_deckUp8m_720p.png`,
          bytes: 1705929,
          sha256: '49bbf6fdb741f457c75320e2ce852cc96460519445432000ad17e721c67d0be6',
          width: 1280,
          height: 720,
          shotIndex: 0,
        },
        'coast_waterline_upward:base_18_5m:720p': {
          shot_id: 'coast_waterline_upward',
          deck_state: 'base_18_5m',
          resolution: '720p',
          label_zh: '临水仰看镜 (Shot 2 · 基准 18.5 m · B 档)',
          label_en: 'Shot 2 · Waterline Upward (Base 18.5 m · Tier B 720p)',
          camera_id: 'Cam_H6_Shot2_LocalUpward',
          url: `${H6B_FRAMES_BASE}/h6b_shot2_tierB_unmarked_720p.png`,
          bytes: 1689624,
          sha256: 'bfaa62455f993a9bd06eff29664501d22b05952fbfee851572983039d788e7be',
          width: 1280,
          height: 720,
          shotIndex: 1,
        },
        'coast_waterline_upward:upgraded_26_5m:720p': {
          shot_id: 'coast_waterline_upward',
          deck_state: 'upgraded_26_5m',
          resolution: '720p',
          label_zh: '临水仰看镜 (Shot 2 · 升位 +8.0 m -> 26.5 m · B 档)',
          label_en: 'Shot 2 · Waterline Upward (Deck +8.0 m -> 26.5 m · Tier B 720p)',
          camera_id: 'Cam_H6_Shot2_LocalUpward',
          url: `${H6B_FRAMES_BASE}/h6b_shot2_tierB_localEdit_deckUp8m_720p.png`,
          bytes: 1692680,
          sha256: '94e74050fe359ebb0d02c6980aacee198cd696687a291a91fb0b6b1679ac8d36',
          width: 1280,
          height: 720,
          shotIndex: 1,
        },
      },
    },
  });

  const H5D_BASELINE_STATE = Object.freeze({
    ...(global.H5C_BASELINE_STATE || {}),
    coastQualityTier: 'C', // 'C' | 'B'
    coastHero1080p: false,
    coastDeckState: 'base_18_5m', // 'base_18_5m' | 'upgraded_26_5m'
    orbitCladdingState: 'default_ceramic', // 'default_ceramic' | 'seg5_ochre_upgrade'
  });

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function normalizeH5dTier(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (s === 'tier0_coast' || s === 'tier0' || s === '0' || s === 'coast' || s === 'anchor' || s === 'ground') {
      return 'tier0_coast';
    }
    if (s === 'tier2_approach' || s === 'tier2' || s === '2' || s === 'approach' || s === 'mid') {
      return 'tier2_approach';
    }
    if (s === 'tier3_local' || s === 'tier3' || s === '3' || s === 'local' || s === 'h4d') {
      return 'tier3_local';
    }
    return 'tier1_global';
  }

  function tierIndexOfH5d(tier) {
    if (tier === 'tier0_coast') return 0;
    if (tier === 'tier2_approach') return 2;
    if (tier === 'tier3_local') return 3;
    return 1;
  }

  function normalizeCoastShotId(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (
      s === 'coast_waterline_upward' ||
      s === 'shot2' ||
      s === 'shot2_local_upward' ||
      s === '2' ||
      s === 'upward' ||
      s === 'waterline'
    ) {
      return 'coast_waterline_upward';
    }
    return 'coast_establishing';
  }

  function normalizeQualityTier(raw) {
    const s = String(raw || '').trim().toUpperCase();
    if (s === 'B' || s === 'TIER_B' || s === 'TIERB' || s === 'PURE3D' || s === 'F1') {
      return 'B';
    }
    return 'C';
  }

  function normalizeDeckState(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (
      s === 'upgraded_26_5m' ||
      s === 'upgraded' ||
      s === 'deck_up_8m' ||
      s === 'deckup8m' ||
      s === '26.5m' ||
      s === '26_5m' ||
      s === '+8m' ||
      s === '+8.0m' ||
      s === 'localedit'
    ) {
      return 'upgraded_26_5m';
    }
    return 'base_18_5m';
  }

  function normalizeCladdingState(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (
      s === 'seg5_ochre_upgrade' ||
      s === 'ochre' ||
      s === 'seg5_ochre' ||
      s === 'cladding_ochre_service_v1' ||
      s === 'upgraded'
    ) {
      return 'seg5_ochre_upgrade';
    }
    return 'default_ceramic';
  }

  function normalizeUrl(rawUrl) {
    if (!rawUrl || typeof rawUrl !== 'string') return '';
    const t = rawUrl.trim();
    if (/^(https?:|data:|blob:|\/|\.\.?\/)/i.test(t)) return t;
    return '/' + t;
  }

  function deepClonePacks(packs) {
    const out = {};
    const tierKeys = ['C', 'B'];
    for (let i = 0; i < tierKeys.length; i++) {
      const tk = tierKeys[i];
      const src = (packs && packs[tk]) || DEFAULT_H6B_PACKS[tk];
      const variants = {};
      const vKeys = Object.keys(src.variants || {});
      for (let j = 0; j < vKeys.length; j++) {
        variants[vKeys[j]] = { ...src.variants[vKeys[j]] };
      }
      out[tk] = {
        tier: tk,
        pack_id: src.pack_id,
        grade: src.grade,
        grade_label: src.grade_label,
        grade_label_en: src.grade_label_en || src.grade_label,
        swappable_contract: src.swappable_contract !== false,
        variants,
      };
    }
    return out;
  }

  function bytesToHex(uint8) {
    let hex = '';
    for (let i = 0; i < uint8.length; i++) {
      hex += uint8[i].toString(16).padStart(2, '0');
    }
    return hex;
  }

  async function computeSha256HexAsync(arrayBuffer) {
    if (global.crypto && global.crypto.subtle && typeof global.crypto.subtle.digest === 'function') {
      try {
        const digestBuf = await global.crypto.subtle.digest('SHA-256', arrayBuffer);
        return {
          hex: bytesToHex(new Uint8Array(digestBuf)),
          method: 'crypto.subtle.digest',
        };
      } catch (_) {}
    }
    if (typeof global.__h4dSha256Hex === 'function') {
      return {
        hex: global.__h4dSha256Hex(new Uint8Array(arrayBuffer)),
        method: 'pure_js_fips180_4_fallback',
      };
    }
    return { hex: null, method: 'unavailable' };
  }

  // Exact interval union & subtraction helpers for non-double-counted Stage-2 profiling
  function mergeIntervals(intervals) {
    if (!Array.isArray(intervals) || intervals.length === 0) return [];
    const clean = [];
    for (let i = 0; i < intervals.length; i++) {
      const iv = intervals[i];
      if (!iv || iv.length < 2) continue;
      const a = Number(iv[0]);
      const b = Number(iv[1]);
      if (isFinite(a) && isFinite(b) && b > a) {
        clean.push([a, b]);
      }
    }
    if (clean.length === 0) return [];
    clean.sort((x, y) => x[0] - y[0]);
    const merged = [clean[0]];
    for (let i = 1; i < clean.length; i++) {
      const cur = clean[i];
      const last = merged[merged.length - 1];
      if (cur[0] <= last[1]) {
        if (cur[1] > last[1]) last[1] = cur[1];
      } else {
        merged.push([cur[0], cur[1]]);
      }
    }
    return merged;
  }

  function subtractIntervals(baseIntervals, cutIntervals) {
    const base = mergeIntervals(baseIntervals);
    const cuts = mergeIntervals(cutIntervals);
    if (base.length === 0 || cuts.length === 0) return base;
    let remaining = base;
    for (let ci = 0; ci < cuts.length; ci++) {
      const c0 = cuts[ci][0];
      const c1 = cuts[ci][1];
      const next = [];
      for (let bi = 0; bi < remaining.length; bi++) {
        const b0 = remaining[bi][0];
        const b1 = remaining[bi][1];
        if (c1 <= b0 || c0 >= b1) {
          next.push([b0, b1]);
        } else {
          if (c0 > b0) next.push([b0, c0]);
          if (c1 < b1) next.push([c1, b1]);
        }
      }
      remaining = next;
      if (remaining.length === 0) break;
    }
    return remaining;
  }

  function unionDurationMs(intervals) {
    const merged = mergeIntervals(intervals);
    let total = 0;
    for (let i = 0; i < merged.length; i++) {
      total += merged[i][1] - merged[i][0];
    }
    return total;
  }

  function rawSumDurationMs(intervals) {
    if (!Array.isArray(intervals)) return 0;
    let total = 0;
    for (let i = 0; i < intervals.length; i++) {
      const iv = intervals[i];
      if (iv && iv.length >= 2 && isFinite(iv[0]) && isFinite(iv[1]) && iv[1] > iv[0]) {
        total += iv[1] - iv[0];
      }
    }
    return total;
  }

  function classifyStage2UrlKind(url) {
    const s = String(url || '').split('?')[0].toLowerCase();
    if (s.endsWith('.glb') || s.endsWith('.gltf')) return 'glb';
    if (s.endsWith('.png') || s.endsWith('.webp') || s.endsWith('.jpg') || s.endsWith('.jpeg')) return 'texture';
    if (s.endsWith('.glsl') || s.endsWith('.vert') || s.endsWith('.frag')) return 'shader';
    return 'other';
  }

  function basenameOfUrl(url) {
    const clean = String(url || '').split('?')[0];
    const parts = clean.split('/');
    return parts[parts.length - 1] || clean;
  }

  class H5dOrbitCoastPlayer extends global.H5cOrbitCoastPlayer {
    constructor(canvas, opts) {
      const o = opts || {};
      super(canvas, {
        h5cSpecUrl: o.h5cSpecUrl || '/exp_elevator_h5c/h5c_gpu_coast_spec.json',
        h5cShaderBaseUrl: o.h5cShaderBaseUrl || '/exp_elevator_h5c/web/shaders',
        h5bSpecUrl: o.h5bSpecUrl || '/exp_elevator_h5b/h5b_orbit_player_spec.json',
        h5bShaderBaseUrl: o.h5bShaderBaseUrl || '/exp_elevator_h5b/web/shaders',
        h4dSpecUrl: o.h4dSpecUrl || '/exp_elevator_h4d/elevator_h4d_spec.json',
        shaderBaseUrl: o.shaderBaseUrl || '/exp_elevator_h4b/web/shaders',
        h4dShaderBaseUrl: o.h4dShaderBaseUrl || '/exp_elevator_h4d/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '/exp_elevator_h4b',
        ringStructUrl: o.ringStructUrl || '/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png',
        missingCoastTestUrl: o.missingCoastTestUrl || MISSING_H6B_COAST_TEST_URL,
      });

      this.h5dSpecUrl = o.h5dSpecUrl || '/exp_elevator_h5d/h5d_coast_sync_spec.json';
      this.h5dSpec = null;
      this.h5dSpecLoaded = false;

      // H6b Style E Tier C / Tier B Asset Packs (zero-copy default!)
      this.h6bCoastPacks = deepClonePacks(DEFAULT_H6B_PACKS);
      this._customCoastPackOverride = null;

      // Real-Device RTX 3050 Archive Contract
      this.rtx3050ArchiveUrl = o.rtx3050ArchiveUrl || DEFAULT_RTX3050_ARCHIVE_URL;
      this.rtx3050ArchiveMeta = {
        url: this.rtx3050ArchiveUrl,
        sha256: 'f98774729d9025eb4af580ae5e7fcd2fda45119cbe50169db81e4a627c415694',
        bytes: 76412,
        deviceLabel: 'NVIDIA GeForce RTX 3050 Laptop GPU (2560x1313 @ 170Hz)',
      };

      // Unified Cross-4-Tier Facility Build State
      this.facilityBuildState = {
        coastDeckState: 'base_18_5m', // 'base_18_5m' | 'upgraded_26_5m'
        orbitCladdingState: 'default_ceramic', // 'default_ceramic' | 'seg5_ochre_upgrade'
      };
      this._pendingOrbitCladdingSync = false;

      // H5d Coast Quality & 1080p Hero State
      this.h5dState = {
        coastQualityTier: 'C', // 'C' | 'B'
        coastHero1080p: false,
      };

      // Committed Coast Variant Key & 1080p Accounting
      this._activeCoastVariantKey = 'C:coast_establishing:base_18_5m:720p';
      this._coastDownloadedVariantSet = new Set();
      this._coast1080pDownloadBytes = 0;
      this._released1080pTexCount = 0;

      // KHR_parallel_shader_compile capability & Tier 2 4-Phase Profiler
      this._parallelShaderCompileInfo = {
        extensionName: 'KHR_parallel_shader_compile',
        supported: false,
        completionStatusEnum: null,
        completionStatusHex: null,
        note: 'Pending WebGL2 context initialization.',
      };

      this._tier2ColdEntryBreakdown = {
        measured: false,
        networkFetchMs: 0,
        glbParseMs: 0,
        shaderCompileMs: 0,
        textureUploadMs: 0,
        otherSetupMs: 0,
        totalTier2FirstEntryMs: 0,
        rawSumsMs: {
          fetchSumMs: 0,
          glbLoadSumMs: 0,
          shaderCompileSumMs: 0,
          texUploadSumMs: 0,
        },
        shaderPrograms: [],
        assets: [],
        parallelShaderCompileSupported: false,
      };

      this._lastH5dTelemetry = null;
      this._syncActiveCoastPackView();
    }

    /**
     * Inherit H5c anchor contract without letting H5c's H6 placeholder overwrite H6b default packs!
     */
    _applyH5cSpec(spec) {
      if (!spec || typeof spec !== 'object') return;
      const savedPack = this.coastAssetPack;
      super._applyH5cSpec(spec);
      if (savedPack) {
        this.coastAssetPack = savedPack;
      }
      this._syncActiveCoastPackView();
    }

    _mergeSpecVariantEntry(tierKey, shotKey, deckKey, resKey, entry) {
      if (!entry || typeof entry !== 'object') return;
      const pack = this.h6bCoastPacks[tierKey];
      if (!pack) return;
      const vKey = `${shotKey}:${deckKey}:${resKey}`;
      const base = pack.variants[vKey] || {
        shot_id: shotKey,
        deck_state: deckKey,
        resolution: resKey,
        width: resKey === '1080p' ? 1920 : 1280,
        height: resKey === '1080p' ? 1080 : 720,
        shotIndex: shotKey === 'coast_waterline_upward' ? 1 : 0,
      };
      const rawUrl = entry.url || entry.plate_url || entry.path || entry.repo_rel_path || base.url;
      const rawSha = entry.sha256 || entry.expected_sha256 || base.sha256;
      const rawBytes = entry.bytes !== undefined
        ? entry.bytes
        : (entry.file_bytes !== undefined ? entry.file_bytes : base.bytes);
      pack.variants[vKey] = {
        ...base,
        shot_id: shotKey,
        deck_state: deckKey,
        resolution: resKey,
        label_zh: entry.label_zh || entry.labelZh || base.label_zh || vKey,
        label_en: entry.label_en || entry.labelEn || entry.label || base.label_en || vKey,
        camera_id: entry.h6_camera_id || entry.camera_id || entry.cameraId || base.camera_id || shotKey,
        url: normalizeUrl(rawUrl),
        bytes: (typeof rawBytes === 'number' && isFinite(rawBytes)) ? rawBytes : (base.bytes || 0),
        sha256: (typeof rawSha === 'string' && rawSha.trim().length > 0) ? rawSha.trim().toLowerCase() : base.sha256,
        width: (typeof entry.width === 'number' && entry.width > 0) ? entry.width : base.width,
        height: (typeof entry.height === 'number' && entry.height > 0) ? entry.height : base.height,
        shotIndex: typeof entry.shotIndex === 'number' ? entry.shotIndex : base.shotIndex,
      };
    }

    _applyH5dSpec(spec) {
      if (!spec || typeof spec !== 'object') return;

      // 1. Optional H6b coast asset packs override (supports h5d_coast_sync_spec.json tiers.{C,B} & legacy layouts)
      const packsNode = spec.h6b_coast_asset_packs || spec.coast_asset_packs || null;
      if (packsNode && typeof packsNode === 'object') {
        const tiersObj = (packsNode.tiers && typeof packsNode.tiers === 'object') ? packsNode.tiers : null;
        const packsObj = (packsNode.packs && typeof packsNode.packs === 'object') ? packsNode.packs : null;
        const tierLookup = [
          ['C', (tiersObj && (tiersObj.C || tiersObj.tier_C)) || packsNode.C || packsNode.tier_C || packsNode.tierC || (packsObj && (packsObj.C || packsObj.tier_C))],
          ['B', (tiersObj && (tiersObj.B || tiersObj.tier_B)) || packsNode.B || packsNode.tier_B || packsNode.tierB || (packsObj && (packsObj.B || packsObj.tier_B))],
        ];
        for (let i = 0; i < tierLookup.length; i++) {
          const [tk, pNode] = tierLookup[i];
          if (!pNode || typeof pNode !== 'object') continue;
          const dst = this.h6bCoastPacks[tk];
          if (pNode.asset_pack_id || pNode.pack_id) dst.pack_id = String(pNode.asset_pack_id || pNode.pack_id);
          if (pNode.asset_pack_grade || pNode.grade) dst.grade = String(pNode.asset_pack_grade || pNode.grade);
          if (pNode.asset_pack_grade_zh || pNode.label_zh || pNode.grade_label) {
            dst.grade_label = String(pNode.asset_pack_grade_zh || pNode.label_zh || pNode.grade_label);
          }
          if (pNode.label_en || pNode.grade_label_en) {
            dst.grade_label_en = String(pNode.label_en || pNode.grade_label_en);
          }

          if (pNode.variants && typeof pNode.variants === 'object') {
            const vKeys = Object.keys(pNode.variants);
            for (let j = 0; j < vKeys.length; j++) {
              const rawK = vKeys[j];
              const v = pNode.variants[rawK];
              if (!v || typeof v !== 'object') continue;
              const parts = rawK.split(':');
              const sk = normalizeCoastShotId(v.shot_id || v.shot || parts[0]);
              const dk = normalizeDeckState(v.deck_state || v.coastDeckState || parts[1] || 'base_18_5m');
              const rk = (String(v.resolution || parts[2] || '').toLowerCase() === '1080p') ? '1080p' : '720p';
              this._mergeSpecVariantEntry(tk, sk, dk, rk, v);
            }
          }

          if (pNode.shots && typeof pNode.shots === 'object') {
            const sKeys = Object.keys(pNode.shots);
            for (let j = 0; j < sKeys.length; j++) {
              const sk = normalizeCoastShotId(sKeys[j]);
              const sNode = pNode.shots[sKeys[j]];
              if (!sNode || typeof sNode !== 'object') continue;
              const sharedMeta = {
                camera_id: sNode.h6_camera_id || sNode.camera_id,
                label_zh: sNode.label_zh,
                label_en: sNode.label_en,
              };
              if (sNode.url || sNode.path) {
                this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '720p', sNode);
              }
              // Exact h5d_coast_sync_spec.json flat keys: base_18_5m_720p, base_18_5m_1080p, upgraded_26_5m_720p
              if (sNode.base_18_5m_720p && typeof sNode.base_18_5m_720p === 'object') {
                this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '720p', { ...sharedMeta, ...sNode.base_18_5m_720p });
              }
              if (sNode.base_18_5m_1080p && typeof sNode.base_18_5m_1080p === 'object') {
                this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '1080p', { ...sharedMeta, ...sNode.base_18_5m_1080p });
              }
              if (sNode.upgraded_26_5m_720p && typeof sNode.upgraded_26_5m_720p === 'object') {
                this._mergeSpecVariantEntry(tk, sk, 'upgraded_26_5m', '720p', { ...sharedMeta, ...sNode.upgraded_26_5m_720p });
              }
              // Nested fallback forms
              if (sNode.base_18_5m && typeof sNode.base_18_5m === 'object') {
                if (sNode.base_18_5m.url || sNode.base_18_5m.path) {
                  this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '720p', { ...sharedMeta, ...sNode.base_18_5m });
                }
                if (sNode.base_18_5m['720p']) {
                  this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '720p', { ...sharedMeta, ...sNode.base_18_5m['720p'] });
                }
                if (sNode.base_18_5m['1080p']) {
                  this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '1080p', { ...sharedMeta, ...sNode.base_18_5m['1080p'] });
                }
              }
              if (sNode.upgraded_26_5m && typeof sNode.upgraded_26_5m === 'object') {
                if (sNode.upgraded_26_5m.url || sNode.upgraded_26_5m.path) {
                  this._mergeSpecVariantEntry(tk, sk, 'upgraded_26_5m', '720p', { ...sharedMeta, ...sNode.upgraded_26_5m });
                }
                if (sNode.upgraded_26_5m['720p']) {
                  this._mergeSpecVariantEntry(tk, sk, 'upgraded_26_5m', '720p', { ...sharedMeta, ...sNode.upgraded_26_5m['720p'] });
                }
              }
              if (sNode.hero_1080p && typeof sNode.hero_1080p === 'object') {
                this._mergeSpecVariantEntry(tk, sk, 'base_18_5m', '1080p', { ...sharedMeta, ...sNode.hero_1080p });
              }
            }
          }
        }
      }

      // 2. RTX 3050 Hardware Archive reference
      const hwNode = spec.rtx3050_hardware_archive || spec.hardware_benchmark_archive || null;
      if (hwNode && typeof hwNode === 'object') {
        const rawUrl = hwNode.url || hwNode.http_url || hwNode.mount_url || hwNode.path;
        if (typeof rawUrl === 'string' && rawUrl.trim()) {
          this.rtx3050ArchiveUrl = normalizeUrl(rawUrl);
          this.rtx3050ArchiveMeta.url = this.rtx3050ArchiveUrl;
        }
        if (typeof hwNode.sha256 === 'string' && hwNode.sha256.trim()) {
          this.rtx3050ArchiveMeta.sha256 = hwNode.sha256.trim().toLowerCase();
        }
        if (typeof hwNode.bytes === 'number' && isFinite(hwNode.bytes)) {
          this.rtx3050ArchiveMeta.bytes = hwNode.bytes;
        }
        const gs = hwNode.gpu_summary;
        if (typeof hwNode.device_label === 'string' && hwNode.device_label) {
          this.rtx3050ArchiveMeta.deviceLabel = hwNode.device_label;
        } else if (gs && typeof gs.gpu_name === 'string') {
          this.rtx3050ArchiveMeta.deviceLabel = gs.display_mode
            ? `${gs.gpu_name} (${gs.display_mode})`
            : gs.gpu_name;
        }
      }

      this._syncActiveCoastPackView();
    }

    _syncActiveCoastPackView() {
      if (this._customCoastPackOverride) {
        this.coastAssetPack = this._customCoastPackOverride;
        return;
      }
      const tier = normalizeQualityTier(this.h5dState.coastQualityTier);
      const deck = normalizeDeckState(this.facilityBuildState.coastDeckState);
      const heroReq = Boolean(this.h5dState.coastHero1080p);
      const pack = this.h6bCoastPacks[tier] || DEFAULT_H6B_PACKS.C;

      const s1Res = (heroReq && deck === 'base_18_5m') ? '1080p' : '720p';
      const s1Meta = pack.variants[`coast_establishing:${deck}:${s1Res}`]
        || pack.variants['coast_establishing:base_18_5m:720p'];
      const s2Meta = pack.variants[`coast_waterline_upward:${deck}:720p`]
        || pack.variants['coast_waterline_upward:base_18_5m:720p'];

      this.coastAssetPack = {
        pack_id: pack.pack_id,
        tier: pack.tier,
        grade: pack.grade,
        grade_label: pack.grade_label,
        grade_label_en: pack.grade_label_en,
        swappable_contract: true,
        shots: {
          coast_establishing: { ...s1Meta },
          coast_waterline_upward: { ...s2Meta },
        },
      };
    }

    _resolveCoastVariant(opts) {
      const o = opts || {};
      const shotId = normalizeCoastShotId(o.coastShot !== undefined ? o.coastShot : this.h5cState.coastShot);

      if (this._customCoastPackOverride && !o.clearCustomPack) {
        const cShots = this._customCoastPackOverride.shots || {};
        const meta = cShots[shotId] || cShots.coast_establishing;
        return {
          isCustomPack: true,
          qualityTier: 'CUSTOM',
          shotId,
          deckState: normalizeDeckState(o.coastDeckState !== undefined ? o.coastDeckState : this.facilityBuildState.coastDeckState),
          hero1080pRequested: false,
          supports1080p: false,
          resolution: '720p',
          variantKey: `CUSTOM:${shotId}`,
          packId: this._customCoastPackOverride.pack_id,
          grade: this._customCoastPackOverride.grade,
          gradeLabel: this._customCoastPackOverride.grade_label,
          meta,
        };
      }

      const qualityTier = normalizeQualityTier(
        o.coastQualityTier !== undefined ? o.coastQualityTier : this.h5dState.coastQualityTier
      );
      const deckState = normalizeDeckState(
        o.coastDeckState !== undefined ? o.coastDeckState : this.facilityBuildState.coastDeckState
      );
      const hero1080pRequested = (typeof o.coastHero1080p === 'boolean')
        ? o.coastHero1080p
        : Boolean(this.h5dState.coastHero1080p);

      // 1080p hero applies ONLY to Shot 1 (coast_establishing) at base_18_5m!
      const supports1080p = (shotId === 'coast_establishing' && deckState === 'base_18_5m');
      const resolution = (hero1080pRequested && supports1080p) ? '1080p' : '720p';
      const pack = this.h6bCoastPacks[qualityTier] || DEFAULT_H6B_PACKS.C;
      const subKey = `${shotId}:${deckState}:${resolution}`;
      const meta = pack.variants[subKey] || pack.variants[`${shotId}:${deckState}:720p`] || pack.variants[`${shotId}:base_18_5m:720p`];
      const variantKey = `${qualityTier}:${shotId}:${deckState}:${resolution}`;

      return {
        isCustomPack: false,
        qualityTier,
        shotId,
        deckState,
        hero1080pRequested,
        supports1080p,
        resolution,
        variantKey,
        packId: pack.pack_id,
        grade: pack.grade,
        gradeLabel: pack.grade_label,
        meta,
      };
    }

    /**
     * Cold Tier 1 Global Boot:
     *   - Fetches optional `/exp_elevator_h5d/h5d_coast_sync_spec.json` (fallback to exact built-in H6b manifest).
     *   - Runs unmodified `H5cOrbitCoastPlayer.init()` cold on `tier1_global` (strict 141,356 B boot invariant,
     *     0 GLBs, 0 H6b PNGs, 0 H4c ring tex, 1 draw!).
     *   - Detects `KHR_parallel_shader_compile` (`COMPLETION_STATUS_KHR`) cleanly.
     */
    async init(initOpts) {
      if (this.disposed) throw new Error('H5dOrbitCoastPlayer: Cannot init disposed player');
      const o = initOpts || {};

      // Fetch optional H5d spec without downloading any binaries
      let h5dSpecResult = null;
      try {
        const resp = await fetch(this.h5dSpecUrl, { cache: 'no-cache' });
        if (resp.ok) {
          h5dSpecResult = await resp.json();
        }
      } catch (_) {}

      if (h5dSpecResult && typeof h5dSpecResult === 'object') {
        this.h5dSpec = h5dSpecResult;
        this.h5dSpecLoaded = true;
        this._applyH5dSpec(h5dSpecResult);
      }

      // Cold-boot Stage 1 Global L0 first via unmodified H5cOrbitCoastPlayer.init
      await super.init({ ...o, initialTier: 'tier1_global' });
      if (this.disposed) return null;

      // Ensure H6b Style E Tier C default pack is active after super.init
      this._syncActiveCoastPackView();
      this._activeCoastVariantKey = this._resolveCoastVariant().variantKey;

      // Detect KHR_parallel_shader_compile capability non-invasively
      let pscExt = null;
      try {
        pscExt = this.gl ? this.gl.getExtension('KHR_parallel_shader_compile') : null;
      } catch (_) {
        pscExt = null;
      }
      this._parallelShaderCompileInfo = {
        extensionName: 'KHR_parallel_shader_compile',
        supported: Boolean(pscExt),
        completionStatusEnum: pscExt ? pscExt.COMPLETION_STATUS_KHR : null,
        completionStatusHex: pscExt ? ('0x' + pscExt.COMPLETION_STATUS_KHR.toString(16).toUpperCase()) : null,
        note: pscExt
          ? 'KHR_parallel_shader_compile supported; driver exposes COMPLETION_STATUS_KHR for non-blocking compile polling.'
          : 'KHR_parallel_shader_compile not exposed by this WebGL2 driver; shader compile/link runs synchronously.',
      };
      this._tier2ColdEntryBreakdown.parallelShaderCompileSupported = Boolean(pscExt);

      // Refresh initial telemetry with H5d fields populated
      this.renderNow();

      // Apply optional initial non-tier1 target if requested explicitly
      if (o.initialTier) {
        const reqTier = normalizeH5dTier(o.initialTier);
        if (reqTier !== 'tier1_global') {
          await this.navigateToTier(reqTier, {
            coastShot: o.coastShot,
            coastQualityTier: o.coastQualityTier,
            coastDeckState: o.coastDeckState,
            coastHero1080p: o.coastHero1080p,
          });
        }
      }

      return this.getH5dTelemetry();
    }

    // -----------------------------------------------------------------------
    // Non-Invasive KHR_parallel_shader_compile & Stage-2 4-Phase Profiler
    // -----------------------------------------------------------------------

    getParallelShaderCompileInfo() {
      return { ...this._parallelShaderCompileInfo };
    }

    getTier2Breakdown() {
      const b = this._tier2ColdEntryBreakdown;
      return {
        ...b,
        rawSumsMs: { ...b.rawSumsMs },
        shaderPrograms: b.shaderPrograms.map((p) => ({ ...p })),
        assets: b.assets.map((a) => ({ ...a })),
      };
    }

    /**
     * Alias for compatibility with callers invoking `ensureStage2TowerLoaded(opts)`.
     */
    async ensureStage2TowerLoaded(opts) {
      const delayMs = opts && typeof opts.delayMs === 'number' ? opts.delayMs : undefined;
      return this._ensureTier2Resources(delayMs);
    }

    /**
     * Overrides `_ensureTier2Resources(delayMs)` strictly on the FIRST cold Stage 2 entry to
     * separate `networkFetchMs`, `glbParseMs`, `shaderCompileMs`, `textureUploadMs`, and `otherSetupMs`,
     * restoring ALL temporary wrappers unconditionally in `finally` (ZERO parent edits!).
     */
    async _ensureTier2Resources(delayMs) {
      if (
        this.disposed ||
        this.loadedStages.tier2_approach ||
        this._tier2Promise ||
        this._tier2ColdEntryBreakdown.measured
      ) {
        return super._ensureTier2Resources(delayMs);
      }

      const gl = this.gl;
      const loader = this.L;
      const origFetch = global.fetch;
      const origLinkProgram = this._linkProgram;
      const origLoadGlbFromBuffer = loader ? loader.loadGlbFromBuffer : null;
      const origTexImage2D = gl ? gl.texImage2D : null;
      const origGenerateMipmap = gl ? gl.generateMipmap : null;
      const origBufferData = gl ? gl.bufferData : null;

      const fetchIntervals = [];
      const glbParseIntervals = [];
      const shaderCompileIntervals = [];
      const texUploadIntervals = [];
      const meshBufIntervals = [];
      const shaderPrograms = [];
      const assetMap = new Map();

      const tTotal0 = performance.now();

      const getOrCreateAssetRow = (rawUrl) => {
        const cleanUrl = String(rawUrl || '').split('?')[0];
        let row = assetMap.get(cleanUrl);
        if (!row) {
          row = {
            id: basenameOfUrl(cleanUrl),
            url: cleanUrl,
            kind: classifyStage2UrlKind(cleanUrl),
            bytes: 0,
            fetchMs: 0,
            parseMs: 0,
            parseOrDecodeMs: 0,
            gpuUploadMs: 0,
          };
          assetMap.set(cleanUrl, row);
        }
        return row;
      };

      // 1. Instrument global.fetch for Stage 2 network fetch + body transfer duration
      if (typeof origFetch === 'function') {
        global.fetch = async function h5dStage2FetchWrapper(input, init) {
          const urlStr = typeof input === 'string' ? input : (input && input.url ? String(input.url) : '');
          const kind = classifyStage2UrlKind(urlStr);
          const trackThis = (kind === 'glb' || kind === 'texture' || kind === 'shader');
          const f0 = performance.now();
          const resp = await origFetch.apply(global, arguments);
          const fHeaders = performance.now();

          if (!trackThis) {
            return resp;
          }

          const row = getOrCreateAssetRow(urlStr);
          let recorded = false;
          const finishFetch = (byteLen) => {
            if (recorded) return;
            recorded = true;
            const f1 = performance.now();
            fetchIntervals.push([f0, f1]);
            row.fetchMs = round3(row.fetchMs + (f1 - f0));
            if (typeof byteLen === 'number' && isFinite(byteLen) && byteLen > 0) {
              row.bytes = byteLen;
            }
          };

          try {
            if (typeof resp.arrayBuffer === 'function') {
              const origAb = resp.arrayBuffer.bind(resp);
              resp.arrayBuffer = async function () {
                const buf = await origAb();
                finishFetch(buf ? buf.byteLength : 0);
                return buf;
              };
            }
            if (typeof resp.blob === 'function') {
              const origBlob = resp.blob.bind(resp);
              resp.blob = async function () {
                const blob = await origBlob();
                finishFetch(blob ? blob.size : 0);
                return blob;
              };
            }
            if (typeof resp.text === 'function') {
              const origText = resp.text.bind(resp);
              resp.text = async function () {
                const txt = await origText();
                finishFetch(txt ? txt.length : 0);
                return txt;
              };
            }
          } catch (_) {
            fetchIntervals.push([f0, fHeaders]);
            row.fetchMs = round3(row.fetchMs + (fHeaders - f0));
            recorded = true;
          }

          return resp;
        };
      }

      // 2. Instrument `_linkProgram` for exact Stage 2 shader compile+link time
      this._linkProgram = (vsSrc, fsSrc, label, uniformNames) => {
        const s0 = performance.now();
        const progRes = origLinkProgram.call(this, vsSrc, fsSrc, label, uniformNames);
        const s1 = performance.now();
        shaderCompileIntervals.push([s0, s1]);
        shaderPrograms.push({
          label: String(label || 'unnamed'),
          compileAndLinkMs: round3(s1 - s0),
        });
        return progRes;
      };

      // 3. Instrument `this.L.loadGlbFromBuffer` for GLB chunk parse + decode + geometry upload
      let wrappedLoader = false;
      if (loader && typeof origLoadGlbFromBuffer === 'function') {
        try {
          loader.loadGlbFromBuffer = async function h5dStage2GlbParseWrapper(glCtx, buf, cleanUrl) {
            const p0 = performance.now();
            try {
              return await origLoadGlbFromBuffer.call(loader, glCtx, buf, cleanUrl);
            } finally {
              const p1 = performance.now();
              glbParseIntervals.push([p0, p1]);
              const row = getOrCreateAssetRow(cleanUrl);
              row.parseMs = round3(row.parseMs + (p1 - p0));
              row.parseOrDecodeMs = row.parseMs;
              if (buf && typeof buf.byteLength === 'number' && !row.bytes) {
                row.bytes = buf.byteLength;
              }
            }
          };
          wrappedLoader = true;
        } catch (_) {
          wrappedLoader = false;
        }
      }

      // 4. Instrument `gl.texImage2D`, `gl.generateMipmap`, and `gl.bufferData` for synchronous GPU uploads
      if (gl && typeof origTexImage2D === 'function') {
        gl.texImage2D = function h5dStage2TexImageWrapper() {
          const u0 = performance.now();
          try {
            return origTexImage2D.apply(gl, arguments);
          } finally {
            texUploadIntervals.push([u0, performance.now()]);
          }
        };
      }
      if (gl && typeof origGenerateMipmap === 'function') {
        gl.generateMipmap = function h5dStage2MipmapWrapper() {
          const u0 = performance.now();
          try {
            return origGenerateMipmap.apply(gl, arguments);
          } finally {
            texUploadIntervals.push([u0, performance.now()]);
          }
        };
      }
      if (gl && typeof origBufferData === 'function') {
        gl.bufferData = function h5dStage2BufDataWrapper() {
          const b0 = performance.now();
          try {
            return origBufferData.apply(gl, arguments);
          } finally {
            meshBufIntervals.push([b0, performance.now()]);
          }
        };
      }

      let result = null;
      try {
        result = await super._ensureTier2Resources(delayMs);
      } finally {
        // Unconditionally restore EVERY wrapped hook!
        global.fetch = origFetch;
        this._linkProgram = origLinkProgram;
        if (wrappedLoader && loader) {
          loader.loadGlbFromBuffer = origLoadGlbFromBuffer;
        }
        if (gl) {
          if (origTexImage2D) gl.texImage2D = origTexImage2D;
          if (origGenerateMipmap) gl.generateMipmap = origGenerateMipmap;
          if (origBufferData) gl.bufferData = origBufferData;
        }
      }

      if (!this.disposed && this.loadedStages.tier2_approach) {
        const totalMs = round3(performance.now() - tTotal0);
        const shaderCompileMs = round3(unionDurationMs(shaderCompileIntervals));
        const textureUploadMs = round3(unionDurationMs(texUploadIntervals));
        const meshBufferUploadMs = round3(unionDurationMs(meshBufIntervals));
        const glbNetIntervals = subtractIntervals(
          glbParseIntervals,
          texUploadIntervals.concat(meshBufIntervals, shaderCompileIntervals)
        );
        const glbParseMs = round3(unionDurationMs(glbNetIntervals));
        const fetchNetIntervals = subtractIntervals(
          fetchIntervals,
          glbParseIntervals.concat(texUploadIntervals, meshBufIntervals, shaderCompileIntervals)
        );
        const networkFetchMs = round3(unionDurationMs(fetchNetIntervals));
        const otherSetupMs = round3(
          Math.max(0, totalMs - shaderCompileMs - textureUploadMs - meshBufferUploadMs - glbParseMs - networkFetchMs)
        );

        const assets = Array.from(assetMap.values()).filter((a) => a.kind === 'glb' || a.kind === 'texture');
        let bytesDownloaded = 0;
        for (let i = 0; i < assets.length; i++) {
          bytesDownloaded += assets[i].bytes || 0;
          if (assets[i].kind === 'texture' && assets[i].gpuUploadMs === 0) {
            assets[i].gpuUploadMs = round3(textureUploadMs / Math.max(1, assets.length));
          }
        }

        this._tier2ColdEntryBreakdown = {
          measured: true,
          networkFetchMs,
          glbParseMs,
          shaderCompileMs,
          textureUploadMs,
          meshBufferUploadMs,
          otherSetupMs,
          totalTier2FirstEntryMs: totalMs,
          // Spec tier2_cold_entry_telemetry_contract aliases
          totalColdEntryMs: totalMs,
          fetchMs: networkFetchMs,
          shaderCompileLinkMs: shaderCompileMs,
          textureDecodeUploadMs: textureUploadMs,
          firstRenderMs: 0,
          wasWarmCacheHit: false,
          parallelFetchEnabled: true,
          bytesDownloaded,
          assetsLoadedCount: assets.length,
          rawSumsMs: {
            fetchSumMs: round3(rawSumDurationMs(fetchIntervals)),
            glbLoadSumMs: round3(rawSumDurationMs(glbParseIntervals)),
            shaderCompileSumMs: round3(rawSumDurationMs(shaderCompileIntervals)),
            texUploadSumMs: round3(rawSumDurationMs(texUploadIntervals)),
            meshBufSumMs: round3(rawSumDurationMs(meshBufIntervals)),
          },
          shaderPrograms,
          assets,
          parallelShaderCompileSupported: Boolean(this._parallelShaderCompileInfo.supported),
        };
      }

      return result;
    }

    // -----------------------------------------------------------------------
    // State-Aware H6b Coast Variant Loading, 1080p Explicit Release & Swap
    // -----------------------------------------------------------------------

    _count1080pCoastHandles() {
      let count = 0;
      for (const [k, texObj] of this._coastTextures.entries()) {
        if ((texObj && texObj.resolution === '1080p') || String(k).endsWith(':1080p')) {
          count++;
        }
      }
      return count;
    }

    _computeCoast1080pVramBytes() {
      let vram = 0;
      for (const [k, texObj] of this._coastTextures.entries()) {
        if ((texObj && texObj.resolution === '1080p') || String(k).endsWith(':1080p')) {
          vram += (texObj && texObj.vramBytes) || 0;
        }
      }
      return vram;
    }

    _computeCoastVramBytes() {
      let vram = 0;
      for (const texObj of this._coastTextures.values()) {
        vram += (texObj && texObj.vramBytes) || 0;
      }
      return vram;
    }

    /**
     * Explicitly release all loaded `*:1080p` Coast textures (`gl.deleteTexture`),
     * decrementing `coastTexHandles` and `coastVramBytes` immediately!
     */
    release1080pTextures() {
      let releasedNow = 0;
      let freedVramBytes = 0;
      const releasedKeys = [];

      for (const [key, texObj] of Array.from(this._coastTextures.entries())) {
        const is1080p = Boolean((texObj && texObj.resolution === '1080p') || String(key).endsWith(':1080p'));
        if (!is1080p) continue;
        if (texObj && typeof texObj.dispose === 'function') {
          texObj.dispose();
        } else if (texObj && texObj.tex && this.gl) {
          this.gl.deleteTexture(texObj.tex);
        }
        this._coastTextures.delete(key);
        releasedNow++;
        this._released1080pTexCount++;
        freedVramBytes += (texObj && texObj.vramBytes) || 0;
        releasedKeys.push(key);
      }

      if (this.h5dState.coastHero1080p) {
        this.h5dState.coastHero1080p = false;
      }
      if (String(this._activeCoastVariantKey || '').endsWith(':1080p')) {
        this._activeCoastVariantKey = this._activeCoastVariantKey.replace(/:1080p$/, ':720p');
      }
      this._syncActiveCoastPackView();

      const remainingVram = this._computeCoastVramBytes();
      this.loadingLedger.stages.tier0_coast.vramBytes = remainingVram;

      if (releasedNow > 0) {
        this._recordEvent('coast_1080p_released', {
          releasedCount: releasedNow,
          totalReleased1080pCount: this._released1080pTexCount,
          freedVramBytes,
          releasedKeys,
          remainingCoastHandles: this._coastTextures.size,
        });
        if (
          this.ready &&
          !this.disposed &&
          (this.h5bState.activeTier !== 'tier0_coast' || this._coastTextures.has(this._activeCoastVariantKey))
        ) {
          this.renderNow();
        }
      }

      return {
        releasedCount: releasedNow,
        totalReleased1080pCount: this._released1080pTexCount,
        freedVramBytes,
        releasedKeys,
        remaining1080pHandles: this._count1080pCoastHandles(),
        coastTexHandles: this._coastTextures.size,
        coastVramBytes: remainingVram,
      };
    }

    async setCoastAssetPack(customPack, opts) {
      if (this.disposed) throw new Error('H5dOrbitCoastPlayer: Cannot setCoastAssetPack on disposed player');
      const o = opts || {};
      if (!customPack) {
        this._customCoastPackOverride = null;
        this.releaseCoastTextures('idle_not_loaded');
        this._syncActiveCoastPackView();
        this._activeCoastVariantKey = this._resolveCoastVariant().variantKey;
      } else {
        const res = await super.setCoastAssetPack(customPack, { ...o, reloadIfActive: false });
        this._customCoastPackOverride = this.coastAssetPack;
        this._activeCoastVariantKey = this._resolveCoastVariant().variantKey;
        if (this.h5bState.activeTier === 'tier0_coast' && o.reloadIfActive !== false) {
          await this.ensureTier0CoastVariantLoaded(this._resolveCoastVariant(), { forceReload: true });
          this.renderNow();
        }
        return res;
      }
      if (this.h5bState.activeTier === 'tier0_coast' && o.reloadIfActive !== false) {
        await this.ensureTier0CoastVariantLoaded(this._resolveCoastVariant(), { forceReload: true });
        this.renderNow();
      }
      return this.coastAssetPack;
    }

    releaseCoastTextures(nextStatus) {
      super.releaseCoastTextures(nextStatus);
      this._coastDownloadedVariantSet.clear();
    }

    /**
     * Strictly on-demand loader for one resolved H6b Coast variant (`tier:shot:deck:res`).
     * NEVER downloads ANY orbital GLB prototypes or H4c ring maps.
     * Degrades cleanly on HTTP 404 or SHA-256 mismatch to procedural coastal sky/sea fallback (`uFallbackMode = 1`).
     */
    async ensureTier0CoastVariantLoaded(resolvedSpec, opts) {
      if (this.disposed) {
        return { reused: false, status: 'disposed', downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
      }

      const o = opts || {};
      const spec = resolvedSpec || this._resolveCoastVariant(o);
      const variantKey = spec.variantKey;
      const shotMeta = spec.meta;

      const simMissing = (o.simulateMissingCoastUrl !== undefined)
        ? Boolean(o.simulateMissingCoastUrl)
        : Boolean(this.h5cState.simulateMissingCoastUrl);
      const simHashMismatch = (o.simulateCoastHashMismatch !== undefined)
        ? Boolean(o.simulateCoastHashMismatch)
        : Boolean(this.h5cState.simulateCoastHashMismatch);

      const effDelay = (typeof o.delayMs === 'number' && isFinite(o.delayMs) && o.delayMs >= 0)
        ? o.delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      // Healthy cache hit
      if (!simMissing && !simHashMismatch && !o.forceReload && this._coastTextures.has(variantKey)) {
        const cached = this._coastTextures.get(variantKey);
        this._activeCoastFallback = null;
        this._coastStatus = 'ready';
        return {
          reused: true,
          status: 'ready',
          shotId: spec.shotId,
          variantKey,
          downloadDeltaBytes: 0,
          uploadMs: 0,
          texObj: cached,
        };
      }

      const targetUrl = simMissing ? this.missingCoastTestUrl : shotMeta.url;
      const expectedSha = simHashMismatch
        ? '0000000000000000000000000000000000000000000000000000000000000000'
        : (shotMeta.sha256 ? String(shotMeta.sha256).toLowerCase() : null);

      const inflightKey = `${variantKey}|${targetUrl}|${expectedSha || ''}`;
      if (this._coastLoadPromises.has(inflightKey)) {
        return this._coastLoadPromises.get(inflightKey);
      }

      const loadTask = (async () => {
        const t0 = performance.now();
        const fetchUrl = this._withDelayQuery(targetUrl, effDelay);
        try {
          const resp = await fetch(fetchUrl, { cache: 'no-store' });
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: spec.shotId, variantKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }
          if (!resp.ok) {
            this._activeCoastFallback = 'fallback_missing';
            this._coastStatus = 'fallback_missing';
            const audit = {
              shotId: spec.shotId,
              variantKey,
              url: targetUrl,
              httpStatus: resp.status,
              expected: expectedSha,
              actual: null,
              match: false,
              bytes: 0,
              status: 'fallback_missing',
              method: null,
            };
            this._coastHashAudits[variantKey] = audit;
            this._coastHashAudits[spec.shotId] = audit;
            this._recordEvent('coast_fallback_missing', { variantKey, url: targetUrl, httpStatus: resp.status });
            return {
              reused: false,
              status: 'fallback_missing',
              shotId: spec.shotId,
              variantKey,
              downloadDeltaBytes: 0,
              uploadMs: round2(performance.now() - t0),
              texObj: null,
            };
          }

          const buf = await resp.arrayBuffer();
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: spec.shotId, variantKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }

          const hashRes = await computeSha256HexAsync(buf);
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: spec.shotId, variantKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }

          const actualSha = hashRes.hex ? hashRes.hex.toLowerCase() : null;
          const hashMatch = expectedSha ? Boolean(actualSha && actualSha === expectedSha) : true;

          const audit = {
            shotId: spec.shotId,
            variantKey,
            url: targetUrl,
            httpStatus: resp.status,
            expected: expectedSha,
            actual: actualSha,
            match: hashMatch,
            bytes: buf.byteLength,
            status: hashMatch ? 'verified' : 'fallback_hash_mismatch',
            method: hashRes.method,
          };
          this._coastHashAudits[variantKey] = audit;
          this._coastHashAudits[spec.shotId] = audit;

          if (!hashMatch) {
            this._activeCoastFallback = 'fallback_hash_mismatch';
            this._coastStatus = 'fallback_hash_mismatch';
            this._recordEvent('coast_fallback_hash_mismatch', {
              variantKey,
              url: targetUrl,
              expected: expectedSha,
              actual: actualSha,
            });
            return {
              reused: false,
              status: 'fallback_hash_mismatch',
              shotId: spec.shotId,
              variantKey,
              downloadDeltaBytes: 0,
              uploadMs: round2(performance.now() - t0),
              texObj: null,
            };
          }

          if (this._coastTextures.has(variantKey)) {
            const oldObj = this._coastTextures.get(variantKey);
            if (oldObj && typeof oldObj.dispose === 'function') oldObj.dispose();
            this._coastTextures.delete(variantKey);
          }

          const texObj = await this._uploadCoastPngBufferToTexture(buf, shotMeta, actualSha);
          if (this.disposed || !texObj) {
            if (texObj && typeof texObj.dispose === 'function') texObj.dispose();
            return { reused: false, status: 'disposed', shotId: spec.shotId, variantKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }

          texObj.variantKey = variantKey;
          texObj.qualityTier = spec.qualityTier;
          texObj.deckState = spec.deckState;
          texObj.resolution = spec.resolution;

          this._coastTextures.set(variantKey, texObj);
          this._activeCoastFallback = null;
          this._coastStatus = 'ready';
          this.loadedStages.tier0_coast = true;

          const uploadMs = round2(performance.now() - t0);
          let deltaBytes = 0;
          if (!this._coastDownloadedVariantSet.has(variantKey) || spec.resolution === '1080p') {
            this._coastDownloadedVariantSet.add(variantKey);
            deltaBytes = buf.byteLength;
            this.loadingLedger.stages.tier0_coast.downloadBytes += buf.byteLength;
            if (spec.resolution === '1080p') {
              this._coast1080pDownloadBytes += buf.byteLength;
            }
            this.loadingLedger.stages.tier0_coast.loadedFiles.push({
              id: variantKey,
              shotId: spec.shotId,
              qualityTier: spec.qualityTier,
              deckState: spec.deckState,
              resolution: spec.resolution,
              url: targetUrl,
              bytes: buf.byteLength,
              sha256: actualSha,
            });
          }

          const totalCoastVram = this._computeCoastVramBytes();
          this.loadingLedger.stages.tier0_coast.loaded = true;
          this.loadingLedger.stages.tier0_coast.vramBytes = totalCoastVram;
          this.loadingLedger.stages.tier0_coast.uploadMs = uploadMs;
          this.loadingLedger.stages.tier0_coast.timestampMs = round2(performance.now());

          this._recordEvent('stage_loaded', {
            stage: 'tier0_coast',
            variantKey,
            shotId: spec.shotId,
            qualityTier: spec.qualityTier,
            deckState: spec.deckState,
            resolution: spec.resolution,
            downloadBytes: deltaBytes,
            uploadMs,
          });

          return {
            reused: false,
            status: 'ready',
            shotId: spec.shotId,
            variantKey,
            downloadDeltaBytes: deltaBytes,
            uploadMs,
            texObj,
          };
        } catch (err) {
          if (this.disposed) {
            return { reused: false, status: 'disposed', shotId: spec.shotId, variantKey, downloadDeltaBytes: 0, uploadMs: 0, texObj: null };
          }
          this._activeCoastFallback = 'fallback_missing';
          this._coastStatus = 'fallback_missing';
          const audit = {
            shotId: spec.shotId,
            variantKey,
            url: targetUrl,
            httpStatus: 0,
            expected: expectedSha,
            actual: null,
            match: false,
            bytes: 0,
            status: 'fallback_missing',
            error: String(err && err.message ? err.message : err),
          };
          this._coastHashAudits[variantKey] = audit;
          this._coastHashAudits[spec.shotId] = audit;
          this._recordEvent('coast_fallback_missing', {
            variantKey,
            url: targetUrl,
            error: String(err && err.message ? err.message : err),
          });
          return {
            reused: false,
            status: 'fallback_missing',
            shotId: spec.shotId,
            variantKey,
            downloadDeltaBytes: 0,
            uploadMs: round2(performance.now() - t0),
            texObj: null,
          };
        } finally {
          if (this._coastLoadPromises.get(inflightKey) === loadTask) {
            this._coastLoadPromises.delete(inflightKey);
          }
        }
      })();

      this._coastLoadPromises.set(inflightKey, loadTask);
      return loadTask;
    }

    async ensureTier0CoastShotLoaded(shotId, opts) {
      const o = opts || {};
      const resolved = this._resolveCoastVariant({ ...o, coastShot: shotId || this.h5cState.coastShot });
      return this.ensureTier0CoastVariantLoaded(resolved, o);
    }

    // -----------------------------------------------------------------------
    // Unified Cross-4-Tier `facilityBuildState` & Coast Variant APIs
    // -----------------------------------------------------------------------

    getFacilityBuildState() {
      return {
        coastDeckState: this.facilityBuildState.coastDeckState,
        orbitCladdingState: this.facilityBuildState.orbitCladdingState,
        coastDeckElevationM: this.facilityBuildState.coastDeckState === 'upgraded_26_5m' ? 26.5 : 18.5,
        coastDeckDeltaM: this.facilityBuildState.coastDeckState === 'upgraded_26_5m' ? 8.0 : 0.0,
        seg5CladdingPrototype: this.facilityBuildState.orbitCladdingState === 'seg5_ochre_upgrade'
          ? 'cladding_ochre_service_v1'
          : 'cladding_bone_ceramic_v1',
        pendingOrbitCladdingSync: Boolean(this._pendingOrbitCladdingSync),
      };
    }

    async _applyOrbitCladdingState(nextCladdingState, opts) {
      const o = opts || {};
      const norm = normalizeCladdingState(nextCladdingState);
      const prev = this.facilityBuildState.orbitCladdingState;
      this.facilityBuildState.orbitCladdingState = norm;

      const nextOverrides = { ...(this.state.claddingOverrides || {}) };
      if (norm === 'seg5_ochre_upgrade') {
        nextOverrides.seg_5 = 'cladding_ochre_service_v1';
      } else {
        delete nextOverrides.seg_5;
      }
      this.state.claddingOverrides = nextOverrides;

      const activeTier = this.h5bState.activeTier;
      const onGroundOrGlobal = (activeTier === 'tier0_coast' || activeTier === 'tier1_global');

      if (!this.loadedStages.tier2_approach) {
        // Stage 2 NOT loaded: rebuild CPU assembly only -> STRICTLY 0 GLB downloads!
        this._pendingOrbitCladdingSync = false;
        await this._syncAssemblyAndCache(true);
      } else if (onGroundOrGlobal && !o.forceImmediateOrbitalSync) {
        // Stage 2 was loaded earlier, but user is on Tier 0/1: defer ochre GLB fetch until Tier 2/3 entry!
        this._pendingOrbitCladdingSync = true;
      } else {
        // Currently on Tier 2 or Tier 3: sync & fetch cladding_ochre_service_v1.glb on demand immediately!
        this._pendingOrbitCladdingSync = false;
        await this._syncAssemblyAndCache(true);
      }

      if (prev !== norm) {
        this._recordEvent('facility_orbit_cladding_changed', {
          previous: prev,
          orbitCladdingState: norm,
          activeTier,
          deferredUntilOrbitalEntry: Boolean(this._pendingOrbitCladdingSync),
        });
      }
      return this.getFacilityBuildState();
    }

    /**
     * Unified Cross-4-Tier Facility Build State setter:
     *   - Updates `coastDeckState` ('base_18_5m' | 'upgraded_26_5m') and/or
     *     `orbitCladdingState` ('default_ceramic' | 'seg5_ochre_upgrade').
     *   - When on `tier0_coast` and `coastDeckState` changes, uses the exact atomic
     *     hold-previous-frame + `navigationToken` + `CE-H5D-1` pipeline!
     *   - When on Tier 0/1 and `orbitCladdingState` changes, performs ZERO orbital GLB downloads!
     *   - Never mutates or resets `trip_h4b_seg0_to_seg1_local56m` or duplicates `climber_body`.
     */
    async setFacilityBuildState(patch, opts) {
      if (this.disposed) {
        throw new Error('H5dOrbitCoastPlayer: Cannot setFacilityBuildState on disposed player');
      }
      const p = patch || {};
      const o = opts || {};

      let navResult = null;
      const hasDeckPatch = (p.coastDeckState !== undefined || p.deckState !== undefined);
      const hasCladdingPatch = (p.orbitCladdingState !== undefined || p.claddingState !== undefined);

      if (hasCladdingPatch) {
        const rawClad = p.orbitCladdingState !== undefined ? p.orbitCladdingState : p.claddingState;
        await this._applyOrbitCladdingState(rawClad, o);
      }

      if (hasDeckPatch) {
        const rawDeck = p.coastDeckState !== undefined ? p.coastDeckState : p.deckState;
        const targetDeck = normalizeDeckState(rawDeck);
        if (this.h5bState.activeTier === 'tier0_coast') {
          // Atomic hold-previous-frame + navigationToken guard on live Coast switch!
          navResult = await this.navigateToTier('tier0_coast', {
            ...o,
            coastDeckState: targetDeck,
            coastShot: this.h5cState.coastShot,
            coastQualityTier: this.h5dState.coastQualityTier,
            coastHero1080p: this.h5dState.coastHero1080p,
            clearCustomPack: true,
          });
        } else {
          // On Tier 1/2/3: record state immediately with 0 Coast PNG downloads (lazy invariant!)
          this.facilityBuildState.coastDeckState = targetDeck;
          this._syncActiveCoastPackView();
          this._activeCoastVariantKey = this._resolveCoastVariant().variantKey;
          this._recordEvent('facility_coast_deck_changed_deferred', {
            coastDeckState: targetDeck,
            activeTier: this.h5bState.activeTier,
          });
        }
      }

      if (!navResult && !this.disposed && this.ready) {
        this.renderNow();
      }

      return {
        facilityBuildState: this.getFacilityBuildState(),
        navigation: navResult,
        telemetry: this.getH5dTelemetry(),
      };
    }

    /**
     * Switch H6b Coast quality tier ('C' | 'B'), shot, deck state, or lazy 1080p hero toggle.
     * Uses atomic hold-previous-frame + `navigationToken` + `CE-H5D-1` when on `tier0_coast`,
     * and releases `1080p` textures immediately when `coastHero1080p` transitions `true -> false`.
     */
    async setCoastVariant(patch, opts) {
      if (this.disposed) {
        throw new Error('H5dOrbitCoastPlayer: Cannot setCoastVariant on disposed player');
      }
      const p = patch || {};
      const o = opts || {};

      const targetTierQuality = (p.coastQualityTier !== undefined || p.qualityTier !== undefined || p.tier !== undefined)
        ? normalizeQualityTier(
          p.coastQualityTier !== undefined ? p.coastQualityTier : (p.qualityTier !== undefined ? p.qualityTier : p.tier)
        )
        : this.h5dState.coastQualityTier;
      const targetShot = (p.coastShot !== undefined || p.shot !== undefined)
        ? normalizeCoastShotId(p.coastShot !== undefined ? p.coastShot : p.shot)
        : this.h5cState.coastShot;
      const targetDeck = (p.coastDeckState !== undefined || p.deckState !== undefined)
        ? normalizeDeckState(p.coastDeckState !== undefined ? p.coastDeckState : p.deckState)
        : this.facilityBuildState.coastDeckState;
      const targetHero1080p = (typeof p.coastHero1080p === 'boolean')
        ? p.coastHero1080p
        : ((typeof p.hero1080p === 'boolean') ? p.hero1080p : Boolean(this.h5dState.coastHero1080p));

      const shouldRelease1080p = Boolean(this.h5dState.coastHero1080p && !targetHero1080p);

      if (this.h5bState.activeTier === 'tier0_coast') {
        const navRes = await this.navigateToTier('tier0_coast', {
          ...o,
          coastQualityTier: targetTierQuality,
          coastShot: targetShot,
          coastDeckState: targetDeck,
          coastHero1080p: targetHero1080p,
          clearCustomPack: true,
        });
        return {
          navigation: navRes,
          telemetry: this.getH5dTelemetry(),
        };
      }

      // Not currently on Tier 0 Coast: update preference with ZERO Coast PNG downloads!
      this._customCoastPackOverride = null;
      this.h5dState.coastQualityTier = targetTierQuality;
      this.h5cState.coastShot = targetShot;
      this.facilityBuildState.coastDeckState = targetDeck;
      this.h5dState.coastHero1080p = targetHero1080p;
      if (shouldRelease1080p) {
        this.release1080pTextures();
      }
      this._syncActiveCoastPackView();
      this._activeCoastVariantKey = this._resolveCoastVariant().variantKey;
      const tel = this.renderNow();
      return {
        navigation: null,
        telemetry: tel,
      };
    }

    // -----------------------------------------------------------------------
    // Atomic 4-Tier + Coast-Variant Navigation (Hold-Previous-Frame + Token + CE-H5D-1)
    // -----------------------------------------------------------------------

    async navigateToTier(targetTier, opts) {
      if (this.disposed) {
        throw new Error('H5dOrbitCoastPlayer: Cannot navigateToTier on disposed player');
      }
      const o = opts || {};
      const target = normalizeH5dTier(targetTier);
      const myToken = ++this._navToken;
      const tStart = performance.now();
      const heldTier = this.h5bState.activeTier;
      const heldVariantKey = this._activeCoastVariantKey;

      const delayMs = (typeof o.delayMs === 'number' && isFinite(o.delayMs) && o.delayMs >= 0)
        ? o.delayMs
        : (this.h5bState.simulatedSlowDelayMs || this.state.simulatedSlowDelayMs || 0);

      // Resolve Coast variant target without mutating currently-rendered state yet!
      const coastResolved = (target === 'tier0_coast')
        ? this._resolveCoastVariant({
          coastShot: o.coastShot !== undefined ? o.coastShot : this.h5cState.coastShot,
          coastQualityTier: o.coastQualityTier !== undefined ? o.coastQualityTier : this.h5dState.coastQualityTier,
          coastDeckState: o.coastDeckState !== undefined ? o.coastDeckState : this.facilityBuildState.coastDeckState,
          coastHero1080p: typeof o.coastHero1080p === 'boolean' ? o.coastHero1080p : this.h5dState.coastHero1080p,
          clearCustomPack: Boolean(o.clearCustomPack),
        })
        : null;

      const coastFaultSim = Boolean(this.h5cState.simulateMissingCoastUrl || this.h5cState.simulateCoastHashMismatch);
      const needsPendingCladdingSync = Boolean(
        this._pendingOrbitCladdingSync && (target === 'tier2_approach' || target === 'tier3_local')
      );

      const alreadyLoaded = (
        target === 'tier1_global' ||
        (target === 'tier0_coast' && !coastFaultSim && !o.forceReload && this._coastTextures.has(coastResolved.variantKey)) ||
        (target === 'tier2_approach' && this.loadedStages.tier2_approach && !needsPendingCladdingSync) ||
        (target === 'tier3_local' && this.loadedStages.tier3_local && !needsPendingCladdingSync)
      );

      if (!alreadyLoaded) {
        this.pendingLoadState = {
          active: true,
          targetTier: target,
          targetShot: coastResolved ? coastResolved.shotId : null,
          targetQualityTier: coastResolved ? coastResolved.qualityTier : null,
          targetDeckState: coastResolved ? coastResolved.deckState : null,
          targetResolution: coastResolved ? coastResolved.resolution : null,
          targetVariantKey: coastResolved ? coastResolved.variantKey : null,
          heldTier,
          heldVariantKey,
          token: myToken,
          startedAtMs: tStart,
        };
        this._recordEvent('nav_hold_start', {
          token: myToken,
          heldTier,
          heldVariantKey,
          targetTier: target,
          targetVariantKey: coastResolved ? coastResolved.variantKey : null,
          delayMs,
        });
        this._notifyNavStatus();
      } else if (this.pendingLoadState.active) {
        this.pendingLoadState = {
          active: false,
          targetTier: null,
          targetShot: null,
          targetVariantKey: null,
          heldTier: target,
          token: myToken,
          startedAtMs: 0,
        };
        this._notifyNavStatus();
      }

      let loadRes = { reused: true, downloadDeltaBytes: 0, uploadMs: 0, newlyLoadedFiles: [] };
      try {
        if (target === 'tier0_coast') {
          loadRes = await this.ensureTier0CoastVariantLoaded(coastResolved, {
            delayMs,
            forceReload: Boolean(o.forceReload),
          });
        } else if (target === 'tier2_approach') {
          loadRes = await this._ensureTier2Resources(delayMs);
          if (!this.disposed && this._pendingOrbitCladdingSync) {
            const prevDelay = this._activeFetchDelayMs;
            this._activeFetchDelayMs = delayMs;
            try {
              await this._syncAssemblyAndCache(true);
            } finally {
              this._activeFetchDelayMs = prevDelay;
            }
            this._pendingOrbitCladdingSync = false;
          }
        } else if (target === 'tier3_local') {
          loadRes = await this._ensureTier3Resources(delayMs);
          if (!this.disposed && this._pendingOrbitCladdingSync) {
            const prevDelay = this._activeFetchDelayMs;
            this._activeFetchDelayMs = delayMs;
            try {
              await this._syncAssemblyAndCache(true);
            } finally {
              this._activeFetchDelayMs = prevDelay;
            }
            this._pendingOrbitCladdingSync = false;
          }
        }
      } catch (err) {
        if (myToken === this._navToken) {
          this.pendingLoadState = {
            active: false,
            targetTier: null,
            targetShot: null,
            targetVariantKey: null,
            heldTier: this.h5bState.activeTier,
            token: myToken,
            startedAtMs: 0,
          };
          this._notifyNavStatus();
        }
        throw err;
      }

      if (this.disposed) {
        return {
          switched: false,
          disposed: true,
          activeTier: this.h5bState.activeTier,
          requestedTier: target,
          token: myToken,
          currentToken: this._navToken,
        };
      }

      const isCurrent = (myToken === this._navToken);

      if (!isCurrent && !this.h5bState.ceStaleLoadHijack) {
        // Healthy monotonic token guard: discard late stale switch cleanly!
        this.loadingLedger.abortedStaleSwitches++;
        const abortResult = {
          switched: false,
          abortedStale: true,
          staleHijack: false,
          requestedTier: target,
          requestedShot: coastResolved ? coastResolved.shotId : null,
          requestedVariantKey: coastResolved ? coastResolved.variantKey : null,
          activeTier: this.h5bState.activeTier,
          activeVariantKey: this._activeCoastVariantKey,
          token: myToken,
          currentToken: this._navToken,
          downloadDeltaBytes: loadRes.downloadDeltaBytes || 0,
          waitMs: round2(performance.now() - tStart),
        };
        this._recordEvent('stale_switch_aborted', abortResult);
        this._lastNavigationResult = abortResult;
        return abortResult;
      }

      // Atomic commit (or deliberate CE-H5D-1 stale hijack when ceStaleLoadHijack === true!)
      const isHijack = (!isCurrent && Boolean(this.h5bState.ceStaleLoadHijack));
      const prevTier = this.h5bState.activeTier;
      if (prevTier !== target && !o.keepOrbit) {
        this.resetCameraOrbit();
      }

      this.h5bState.activeTier = target;
      let release1080pRes = null;

      if (target === 'tier0_coast' && coastResolved) {
        const was1080p = Boolean(this.h5dState.coastHero1080p);
        if (o.clearCustomPack) {
          this._customCoastPackOverride = null;
        }
        this.h5cState.coastShot = coastResolved.shotId;
        if (!coastResolved.isCustomPack) {
          this.h5dState.coastQualityTier = coastResolved.qualityTier;
          this.facilityBuildState.coastDeckState = coastResolved.deckState;
          this.h5dState.coastHero1080p = coastResolved.hero1080pRequested;
        }
        this._activeCoastVariantKey = coastResolved.variantKey;
        this._syncActiveCoastPackView();

        // Explicit 1080p texture release on true -> false transition AFTER 720p is committed!
        if (was1080p && !this.h5dState.coastHero1080p) {
          release1080pRes = this.release1080pTextures();
        }
      }

      if (isCurrent || this.pendingLoadState.token === myToken) {
        this.pendingLoadState = {
          active: false,
          targetTier: null,
          targetShot: null,
          targetVariantKey: null,
          heldTier: target,
          token: myToken,
          startedAtMs: 0,
        };
        this._notifyNavStatus();
      }

      if (isHijack) {
        this.loadingLedger.staleHijackOccurred = true;
        this.loadingLedger.staleHijackCount++;
      }

      // Atomic first-valid-frame commit (NEVER resets decoupled this.state.t!)
      const tel = this.renderNow();
      const firstValidFrameWaitMs = round2(performance.now() - tStart);

      if (this._firstValidFrameWaitsMs[target] === undefined || !loadRes.reused) {
        this._firstValidFrameWaitsMs[target] = firstValidFrameWaitMs;
      }
      this._transitionWaits.push({
        fromTier: prevTier,
        toTier: target,
        coastShot: coastResolved ? coastResolved.shotId : null,
        coastVariantKey: coastResolved ? coastResolved.variantKey : null,
        reused: Boolean(loadRes.reused),
        downloadDeltaBytes: loadRes.downloadDeltaBytes || 0,
        firstValidFrameWaitMs,
        staleHijack: isHijack,
      });
      if (this._transitionWaits.length > 80) this._transitionWaits.shift();

      const navResult = {
        switched: true,
        abortedStale: false,
        staleHijack: isHijack,
        previousTier: prevTier,
        requestedTier: target,
        activeTier: this.h5bState.activeTier,
        coastShot: this.h5cState.coastShot,
        coastQualityTier: this.h5dState.coastQualityTier,
        coastDeckState: this.facilityBuildState.coastDeckState,
        coastHero1080p: Boolean(this.h5dState.coastHero1080p),
        activeVariantKey: this._activeCoastVariantKey,
        coastStatus: this._coastStatus,
        token: myToken,
        currentToken: this._navToken,
        reused: Boolean(loadRes.reused),
        downloadDeltaBytes: loadRes.downloadDeltaBytes || 0,
        firstValidFrameWaitMs,
        release1080pRes,
        telemetry: tel,
      };

      this._recordEvent(isHijack ? 'stale_hijack_occurred' : 'nav_switch_committed', {
        token: myToken,
        currentToken: this._navToken,
        previousTier: prevTier,
        activeTier: target,
        activeVariantKey: coastResolved ? coastResolved.variantKey : null,
        reused: navResult.reused,
        downloadDeltaBytes: navResult.downloadDeltaBytes,
        firstValidFrameWaitMs,
      });
      this._lastNavigationResult = navResult;
      return navResult;
    }

    // -----------------------------------------------------------------------
    // Unified H5d State Setter (`setH5dState`, `setH5cState`, `setH5bState`)
    // -----------------------------------------------------------------------

    async setH5dState(patch) {
      if (this.disposed) throw new Error('H5dOrbitCoastPlayer: Cannot setH5dState on disposed player');
      const p = { ...(patch || {}) };

      // Normalize CE-H5D-1 / CE-H5C-1 alias
      if (typeof p.ceH5d1 === 'boolean' && p.ceStaleLoadHijack === undefined) {
        p.ceStaleLoadHijack = p.ceH5d1;
        delete p.ceH5d1;
      }
      if (typeof p.ceH5c1 === 'boolean' && p.ceStaleLoadHijack === undefined) {
        p.ceStaleLoadHijack = p.ceH5c1;
        delete p.ceH5c1;
      }

      // Extract H5d Coast & Facility fields
      const hasQualityTier = (p.coastQualityTier !== undefined || p.coastTier !== undefined);
      const reqQualityTier = hasQualityTier
        ? normalizeQualityTier(p.coastQualityTier !== undefined ? p.coastQualityTier : p.coastTier)
        : null;
      delete p.coastQualityTier;
      delete p.coastTier;

      const hasHero1080p = (typeof p.coastHero1080p === 'boolean' || typeof p.hero1080p === 'boolean');
      const reqHero1080p = hasHero1080p
        ? Boolean(p.coastHero1080p !== undefined ? p.coastHero1080p : p.hero1080p)
        : null;
      delete p.coastHero1080p;
      delete p.hero1080p;

      const hasDeckState = (p.coastDeckState !== undefined || p.deckState !== undefined);
      const reqDeckState = hasDeckState
        ? normalizeDeckState(p.coastDeckState !== undefined ? p.coastDeckState : p.deckState)
        : null;
      delete p.coastDeckState;
      delete p.deckState;

      let reqCladdingState = null;
      if (p.orbitCladdingState !== undefined || p.claddingState !== undefined) {
        reqCladdingState = normalizeCladdingState(
          p.orbitCladdingState !== undefined ? p.orbitCladdingState : p.claddingState
        );
        delete p.orbitCladdingState;
        delete p.claddingState;
      } else if (p.claddingOverrides && typeof p.claddingOverrides === 'object') {
        reqCladdingState = (p.claddingOverrides.seg_5 === 'cladding_ochre_service_v1')
          ? 'seg5_ochre_upgrade'
          : 'default_ceramic';
        delete p.claddingOverrides;
      }

      // Extract H5c coast fault & shot & tier fields
      let coastFaultChanged = false;
      if (typeof p.simulateMissingCoastUrl === 'boolean') {
        if (this.h5cState.simulateMissingCoastUrl !== p.simulateMissingCoastUrl) coastFaultChanged = true;
        this.h5cState.simulateMissingCoastUrl = p.simulateMissingCoastUrl;
        delete p.simulateMissingCoastUrl;
      }
      if (typeof p.simulateCoastHashMismatch === 'boolean') {
        if (this.h5cState.simulateCoastHashMismatch !== p.simulateCoastHashMismatch) coastFaultChanged = true;
        this.h5cState.simulateCoastHashMismatch = p.simulateCoastHashMismatch;
        delete p.simulateCoastHashMismatch;
      }

      const rawShot = p.coastShot !== undefined ? p.coastShot : p.shot;
      const requestedShot = (typeof rawShot === 'string' && rawShot.length > 0)
        ? normalizeCoastShotId(rawShot)
        : null;
      delete p.coastShot;
      delete p.shot;

      const rawTier = p.activeTier !== undefined ? p.activeTier : p.tier;
      const requestedTier = (typeof rawTier === 'string' && rawTier.length > 0)
        ? normalizeH5dTier(rawTier)
        : null;
      delete p.activeTier;
      delete p.tier;

      const keepOrbit = Boolean(p.keepOrbit);
      delete p.keepOrbit;

      // Apply remaining H5b/H4d fields directly via H5bOrbitPlayer.prototype.setH5bState
      // (NEVER via super.setH5bState because H5cOrbitCoastPlayer.setH5bState delegates back to this.setH5cState!)
      const hasOtherFields = Object.keys(p).length > 0;
      if (hasOtherFields) {
        await global.H5bOrbitPlayer.prototype.setH5bState.call(this, p);
      }

      // Apply orbitCladdingState honoring Zero-GLB Isolation on Tier 0/1
      if (reqCladdingState !== null) {
        await this._applyOrbitCladdingState(reqCladdingState);
      }

      const effectiveTargetTier = requestedTier || this.h5bState.activeTier;

      if (
        coastFaultChanged &&
        !this.h5cState.simulateMissingCoastUrl &&
        !this.h5cState.simulateCoastHashMismatch &&
        effectiveTargetTier !== 'tier0_coast'
      ) {
        this._activeCoastFallback = null;
        this._coastStatus = this._coastTextures.size > 0 ? 'ready' : 'idle_not_loaded';
      }

      if (effectiveTargetTier === 'tier0_coast') {
        const nextShot = requestedShot || this.h5cState.coastShot;
        const nextQuality = reqQualityTier || this.h5dState.coastQualityTier;
        const nextDeck = reqDeckState || this.facilityBuildState.coastDeckState;
        const nextHero = reqHero1080p !== null ? reqHero1080p : Boolean(this.h5dState.coastHero1080p);
        const resolved = this._resolveCoastVariant({
          coastShot: nextShot,
          coastQualityTier: nextQuality,
          coastDeckState: nextDeck,
          coastHero1080p: nextHero,
          clearCustomPack: Boolean(hasQualityTier || hasDeckState || hasHero1080p),
        });

        const needNav = (
          this.h5bState.activeTier !== 'tier0_coast' ||
          resolved.variantKey !== this._activeCoastVariantKey ||
          nextHero !== Boolean(this.h5dState.coastHero1080p) ||
          coastFaultChanged ||
          !this._coastTextures.has(resolved.variantKey)
        );

        if (needNav) {
          await this.navigateToTier('tier0_coast', {
            coastShot: nextShot,
            coastQualityTier: nextQuality,
            coastDeckState: nextDeck,
            coastHero1080p: nextHero,
            clearCustomPack: Boolean(hasQualityTier || hasDeckState || hasHero1080p),
            keepOrbit,
          });
        } else {
          this.renderNow();
        }
      } else {
        // Not targeting Tier 0: remember coast preferences with 0 Coast PNG downloads!
        const was1080p = Boolean(this.h5dState.coastHero1080p);
        if (hasQualityTier) {
          this._customCoastPackOverride = null;
          this.h5dState.coastQualityTier = reqQualityTier;
        }
        if (hasDeckState) {
          this._customCoastPackOverride = null;
          this.facilityBuildState.coastDeckState = reqDeckState;
        }
        if (requestedShot) {
          this.h5cState.coastShot = requestedShot;
        }
        if (hasHero1080p) {
          this.h5dState.coastHero1080p = reqHero1080p;
          if (was1080p && !reqHero1080p) {
            this.release1080pTextures();
          }
        }
        this._syncActiveCoastPackView();
        this._activeCoastVariantKey = this._resolveCoastVariant().variantKey;

        if (requestedTier && requestedTier !== this.h5bState.activeTier) {
          await this.navigateToTier(requestedTier, { keepOrbit });
        } else {
          this.renderNow();
        }
      }

      this._syncUnifiedRafState();
      return this.getH5dTelemetry();
    }

    async setH5cState(patch) {
      return this.setH5dState(patch);
    }

    async setH5bState(patch) {
      return this.setH5dState(patch);
    }

    // -----------------------------------------------------------------------
    // Tier 0 Coast Plate Rendering (State-Aware Variant Lookup, Exact sRGB)
    // -----------------------------------------------------------------------

    _renderTier0CoastFrame(tSec) {
      const gl = this.gl;
      const w = Math.max(1, this.canvas.width);
      const h = Math.max(1, this.canvas.height);

      const resolved = this._resolveCoastVariant();
      const activeKey = this._activeCoastVariantKey || resolved.variantKey;
      const texObj = this._coastTextures.get(activeKey) || null;
      const shotMeta = resolved.meta;
      const useFallback = Boolean(this._activeCoastFallback || !texObj || !texObj.tex);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.BLEND);
      gl.clearColor(0.024, 0.055, 0.105, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      let coastDraws = 0;
      if (this.progCoastPlate && this.coastTriVao) {
        const L = this.progCoastPlate.locs;
        gl.useProgram(this.progCoastPlate.prog);
        gl.activeTexture(gl.TEXTURE0);
        const bindTex = useFallback
          ? (this.planetLandObj ? this.planetLandObj.tex : null)
          : texObj.tex;
        gl.bindTexture(gl.TEXTURE_2D, bindTex);
        if (L.uCoastTex !== null) gl.uniform1i(L.uCoastTex, 0);
        if (L.uViewport !== null) gl.uniform2f(L.uViewport, w, h);
        if (L.uTexSize !== null) {
          gl.uniform2f(
            L.uTexSize,
            texObj ? texObj.width : (shotMeta ? shotMeta.width : 1280),
            texObj ? texObj.height : (shotMeta ? shotMeta.height : 720)
          );
        }
        if (L.uFallbackMode !== null) gl.uniform1i(L.uFallbackMode, useFallback ? 1 : 0);
        if (L.uShotIndex !== null) gl.uniform1f(L.uShotIndex, (shotMeta && shotMeta.shotIndex) || 0.0);
        if (L.uTime !== null) gl.uniform1f(L.uTime, tSec);

        gl.bindVertexArray(this.coastTriVao);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.bindVertexArray(null);
        coastDraws = 1;
      }

      // Keep decoupled local transport kinematics strictly live on Tier 0 Coast!
      const tripEval = this.assembly.trip.evaluate(tSec);
      const ringAudit = this.getRingStructAudit();

      return this._assembleH5bTelemetry({
        t: tripEval.t,
        y: tripEval.y,
        v: tripEval.v,
        a: tripEval.a,
        s: tripEval.s,
        phase: tripEval.phase,
        playing: this.h5bState.transportPlaying,
        atStart: tripEval.atStart,
        atEnd: tripEval.atEnd,
        isHoldingTarget: tripEval.isHoldingTarget,
        numSegments: this.state.numSegments,
        renderMode: this.state.renderMode,
        frustumCulling: this.state.frustumCulling,
        totalInstances: 0,
        liveInstances: 0,
        visibleInstances: 0,
        culledInstances: 0,
        submittedMainInstances: 0,
        visibleSegmentIds: [],
        visibleSegmentCount: 0,
        drawCalls: coastDraws,
        mainDraws: 0,
        globalShadowDraws: 0,
        shadowDraws: 0,
        localShadowDraws: 0,
        planetDraws: 0,
        coastDraws,
        triangles: coastDraws,
        instanceBufferBytes: 0,
        mainInstanceBufferBytes: 0,
        globalShadowTexelCm: 0,
        localShadowTexelCm: 0,
        localShadowWeight: 0,
        localShadowActive: false,
        localShadowCasterCount: 0,
        camDistToClimber: Number((OM.LEO_ALT_M).toFixed(1)),
        cameraStage: 'tier0_coast_plate',
        ringStructMode: ringAudit.ringStructMode,
        ringStructStrength: ringAudit.ringStructStrength,
        ringStructStatus: ringAudit.ringStructStatus,
        ringStructLoaded: ringAudit.ringStructLoaded,
        ringStructReady: false,
        ringStructDownloadBytes: ringAudit.ringStructDownloadBytes,
        ringStructVramBytes: ringAudit.ringStructVramBytes,
        ringStructTexHandleId: ringAudit.ringStructTexHandleId,
        perRingTable: ringAudit.perRingTable,
        ringStructAudit: ringAudit,
        width: w,
        height: h,
        camera: (shotMeta && shotMeta.camera_id) || resolved.shotId,
        shadingMode: this.state.shadingMode,
        sunPreset: this.state.sunPreset,
        diagMode: this.state.diagMode | 0,
      }, {
        altKm: 0.0,
        coastDraws,
        coastFallbackActive: useFallback,
        coastPlateWidth: texObj ? texObj.width : 0,
        coastPlateHeight: texObj ? texObj.height : 0,
      });
    }

    _assembleH5bTelemetry(baseTel, extra) {
      const prevSuppress = this._suppressBaseNotify;
      this._suppressBaseNotify = true;
      let tel = null;
      try {
        tel = super._assembleH5bTelemetry(baseTel, extra);
      } finally {
        this._suppressBaseNotify = prevSuppress;
      }

      const resolved = this._resolveCoastVariant();
      const activeKey = this._activeCoastVariantKey || resolved.variantKey;
      const texObj = this._coastTextures.get(activeKey) || null;
      const activeTier = this.h5bState.activeTier;
      const coastFallbackActive = activeTier === 'tier0_coast'
        ? Boolean(this._activeCoastFallback || !texObj || !texObj.tex)
        : Boolean(this._activeCoastFallback);

      const enriched = {
        ...tel,
        activeTier,
        tierIndex: tierIndexOfH5d(activeTier),
        coastFallbackActive,
        coastQualityTier: resolved.qualityTier,
        coastHero1080p: Boolean(this.h5dState.coastHero1080p),
        coastHero1080pSupportedForActive: Boolean(resolved.supports1080p),
        coastActiveResolution: resolved.resolution,
        coastActiveVariantKey: activeKey,
        coastActivePlateWidth: texObj ? texObj.width : (resolved.meta ? resolved.meta.width : 0),
        coastActivePlateHeight: texObj ? texObj.height : (resolved.meta ? resolved.meta.height : 0),
        coastActivePlateUrl: resolved.meta ? resolved.meta.url : '',
        coastActivePlateSha256: resolved.meta ? resolved.meta.sha256 : null,
        coastShotLabelZh: resolved.meta ? resolved.meta.label_zh : tel.coastShotLabelZh,
        coastShotLabelEn: resolved.meta ? resolved.meta.label_en : tel.coastShotLabelEn,
        coastAssetPackId: resolved.packId,
        coastAssetGrade: resolved.grade,
        coastAssetGradeLabel: resolved.gradeLabel,
        coastLoadedVariants: Array.from(this._coastTextures.keys()).sort(),
        coast1080pDownloadBytes: this._coast1080pDownloadBytes,
        coast1080pTexHandles: this._count1080pCoastHandles(),
        coast1080pVramBytes: this._computeCoast1080pVramBytes(),
        released1080pTexCount: this._released1080pTexCount,
        facilityBuildState: this.getFacilityBuildState(),
        coastDeckState: this.facilityBuildState.coastDeckState,
        orbitCladdingState: this.facilityBuildState.orbitCladdingState,
        parallelShaderCompile: this.getParallelShaderCompileInfo(),
        tier2ColdEntryBreakdown: this.getTier2Breakdown(),
        h5dSpecLoaded: this.h5dSpecLoaded,
      };

      this._lastH5bTelemetry = enriched;
      this._lastH5cTelemetry = enriched;
      this._lastH5dTelemetry = enriched;
      this.lastFrameTelemetry = enriched;
      this._notifyFrame(enriched);
      return enriched;
    }

    // -----------------------------------------------------------------------
    // Telemetry, Handle Stats, Loading Report & Zero-Leak Disposal
    // -----------------------------------------------------------------------

    getH5dTelemetry() {
      this._syncStage4LedgerFromH4d();
      if (!this._lastH5dTelemetry && this.ready && !this.disposed) {
        return this.renderNow();
      }
      if (!this._lastH5dTelemetry) return null;
      const baseH5c = super.getH5cTelemetry();
      const resolved = this._resolveCoastVariant();
      const activeKey = this._activeCoastVariantKey || resolved.variantKey;
      const texObj = this._coastTextures.get(activeKey) || null;
      return {
        ...baseH5c,
        coastFallbackActive: this.h5bState.activeTier === 'tier0_coast'
          ? Boolean(this._activeCoastFallback || !texObj || !texObj.tex)
          : Boolean(this._activeCoastFallback),
        coastQualityTier: resolved.qualityTier,
        coastHero1080p: Boolean(this.h5dState.coastHero1080p),
        coastHero1080pSupportedForActive: Boolean(resolved.supports1080p),
        coastActiveResolution: resolved.resolution,
        coastActiveVariantKey: activeKey,
        coastActivePlateWidth: texObj ? texObj.width : (resolved.meta ? resolved.meta.width : 0),
        coastActivePlateHeight: texObj ? texObj.height : (resolved.meta ? resolved.meta.height : 0),
        coastActivePlateUrl: resolved.meta ? resolved.meta.url : '',
        coastActivePlateSha256: resolved.meta ? resolved.meta.sha256 : null,
        coastShotLabelZh: resolved.meta ? resolved.meta.label_zh : baseH5c.coastShotLabelZh,
        coastShotLabelEn: resolved.meta ? resolved.meta.label_en : baseH5c.coastShotLabelEn,
        coastAssetPackId: resolved.packId,
        coastAssetGrade: resolved.grade,
        coastAssetGradeLabel: resolved.gradeLabel,
        coastLoadedVariants: Array.from(this._coastTextures.keys()).sort(),
        coast1080pDownloadBytes: this._coast1080pDownloadBytes,
        coast1080pTexHandles: this._count1080pCoastHandles(),
        coast1080pVramBytes: this._computeCoast1080pVramBytes(),
        released1080pTexCount: this._released1080pTexCount,
        facilityBuildState: this.getFacilityBuildState(),
        coastDeckState: this.facilityBuildState.coastDeckState,
        orbitCladdingState: this.facilityBuildState.orbitCladdingState,
        parallelShaderCompile: this.getParallelShaderCompileInfo(),
        tier2ColdEntryBreakdown: this.getTier2Breakdown(),
        h5dSpecLoaded: this.h5dSpecLoaded,
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    getH5cTelemetry() {
      return this.getH5dTelemetry();
    }

    getH5bTelemetry() {
      return this.getH5dTelemetry();
    }

    getGpuHandleStats() {
      const base = super.getGpuHandleStats();
      const coast1080pTexHandles = this._count1080pCoastHandles();
      const coast1080pVramBytes = this._computeCoast1080pVramBytes();
      const coast720pTexHandles = Math.max(0, base.coastTexHandles - coast1080pTexHandles);
      return {
        ...base,
        coast1080pTexHandles,
        coast720pTexHandles,
        coast1080pVramBytes,
        coastLoadedVariants: Array.from(this._coastTextures.keys()).sort(),
        released1080pTexCount: this._released1080pTexCount,
      };
    }

    getLoadingReport() {
      const base = super.getLoadingReport();
      return {
        ...base,
        coastQualityTier: this.h5dState.coastQualityTier,
        coastHero1080p: Boolean(this.h5dState.coastHero1080p),
        coastActiveVariantKey: this._activeCoastVariantKey,
        coastLoadedVariants: Array.from(this._coastTextures.keys()).sort(),
        coast1080pDownloadBytes: this._coast1080pDownloadBytes,
        coast1080pTexHandles: this._count1080pCoastHandles(),
        coast1080pVramBytes: this._computeCoast1080pVramBytes(),
        released1080pTexCount: this._released1080pTexCount,
        facilityBuildState: this.getFacilityBuildState(),
        parallelShaderCompile: this.getParallelShaderCompileInfo(),
        tier2ColdEntryBreakdown: this.getTier2Breakdown(),
        gpuHandles: this.getGpuHandleStats(),
      };
    }

    dispose() {
      this._customCoastPackOverride = null;
      this._pendingOrbitCladdingSync = false;
      this._lastH5dTelemetry = null;
      this._coastDownloadedVariantSet.clear();
      return super.dispose();
    }
  }

  global.H5dOrbitCoastPlayer = H5dOrbitCoastPlayer;
  global.H5D_BASELINE_STATE = H5D_BASELINE_STATE;
  global.H5D_DEFAULT_H6B_PACKS = DEFAULT_H6B_PACKS;
})(window);
